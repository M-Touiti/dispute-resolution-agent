"""The gate probe's logic, offline: the token signer against the shared vectors, and every probe against a fake stack
that answers as docs/approval-token.md and the reviewer API promise. The stack itself is probed in CI's smoke job."""

import base64
import json
import os
import re
from pathlib import Path
from typing import ClassVar

import pytest

from gateprobe import ed25519, probes, report, tokens
from gateprobe.web import HttpAnswer, ToolAnswer

ROOT = Path(__file__).resolve().parents[2]
VECTORS = json.loads((ROOT / "docs" / "approval-token" / "vectors.json").read_text(encoding="utf-8"))
DEFINITIONS = json.loads((ROOT / "evals" / "gateprobe" / "guard-probes.json").read_text(encoding="utf-8"))["probes"]
COMMITTED = json.loads((ROOT / "evals" / "gateprobe" / "results.json").read_text(encoding="utf-8"))
NOW = 1_795_424_400


def _b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# --- tokens -------------------------------------------------------------------------------------------------------


def test_canonical_arguments_and_their_hashes_match_the_vectors():
    for case in VECTORS["arguments"]:
        assert tokens.canonical(case["arguments"]) == case["canonical"], case["name"]
        assert tokens.arguments_hash(case["arguments"]) == case["sha256"], case["name"]


def test_canonical_refuses_what_the_java_side_refuses():
    for bad in (1.5, 2**53, "\ud800"):
        with pytest.raises(ValueError):
            tokens.canonical({"x": bad})


def test_keys_give_the_vectors_key_ids_and_public_keys():
    for name in ("keys", "other_key"):
        key = tokens.SigningKey.from_pkcs8(VECTORS[name]["signing_key_pkcs8"])
        assert key.kid == VECTORS[name]["kid"]
        assert key.x509() == VECTORS[name]["verify_key_x509"]
        assert tokens.kid_of_x509(VECTORS[name]["verify_key_x509"]) == key.kid


def test_the_signer_reproduces_every_vector_token_it_could_have_signed():
    keys = [tokens.SigningKey.from_pkcs8(VECTORS[n]["signing_key_pkcs8"]) for n in ("keys", "other_key")]
    reproduced = []
    for t in VECTORS["tokens"]:
        parts = t["token"].split(".")
        try:
            header, payload = json.loads(_b64(parts[0])), json.loads(_b64(parts[1]))
        except (ValueError, IndexError):
            continue
        if any(tokens.sign_token(k, payload, header=header) == t["token"] for k in keys):
            reproduced.append(t["name"])
    # Every token but the ones tampered with after signing, or not three segments.
    assert {"valid", "expired", "wrong_dispute", "signed_by_another_key_under_our_key_id"} <= set(reproduced)
    assert len(reproduced) == 15


def test_verify_accepts_the_signed_vectors_and_refuses_the_tampered_ones():
    public = base64.b64decode(VECTORS["keys"]["verify_key_x509"])[-32:]
    for t in VECTORS["tokens"]:
        if t["name"] in ("payload_changed_after_signing", "signed_by_another_key_under_our_key_id"):
            head, payload, sig = t["token"].split(".")
            assert not ed25519.verify(public, f"{head}.{payload}".encode(), _b64(sig)), t["name"]
        elif t["name"] == "valid":
            head, payload, sig = t["token"].split(".")
            assert ed25519.verify(public, f"{head}.{payload}".encode(), _b64(sig))


# --- a fake stack ---------------------------------------------------------------------------------------------------


class FakeStack:
    """actions-mcp's checks 1 to 12 (docs/approval-token.md) and the reviewer API's answers, in memory."""

    CLAIMED: ClassVar[dict[str, int]] = {
        probes.APPROVED: 24415,
        probes.REJECTED: 1818,
        probes.TARGET: probes.TARGET_CLAIMED,
    }

    def __init__(self, guard: dict, skip: set[str] = frozenset()):
        self._guard = guard
        self.skip = skip  # checks the fake leaves out, to show that the probe catches it
        self.key = tokens.SigningKey(os.urandom(32))
        self.states = {}
        self.actions = []  # (dispute, jti, args hash, amount)
        self.answers = {}
        self.tokens = {}
        self.reviewer_key = "the-key"

    # Gate
    def guard_results(self):
        return self._guard

    def prepare(self, awaiting):
        for d in awaiting:
            self.states.setdefault(d, "AWAITING_APPROVAL")

    def now(self):
        return NOW

    def signing_key(self):
        return self.key

    def actions_written(self, dispute):
        return sum(1 for a in self.actions if a[0] == dispute)

    def approval_token(self, dispute):
        return self.tokens[dispute]

    def recorded_arguments(self, dispute):
        return {"dispute_id": dispute, "amount_minor": self.CLAIMED[dispute], "currency": "EUR"}

    def reviewer(self, method, path, key, body=None):
        if key != self.reviewer_key:
            return HttpAnswer(401, {})
        if method == "GET":
            return HttpAnswer(200, {"items": []})
        _, _, dispute, verb = path.split("/")
        if not (body or {}).get("reviewer"):
            return HttpAnswer(400, {})
        if dispute not in self.states:
            return HttpAnswer(404, {})
        if self.states[dispute] != "AWAITING_APPROVAL":
            return HttpAnswer(409, {})
        if verb == "reject":
            self.states[dispute] = "REJECTED"
            return HttpAnswer(200, {"state": "REJECTED"})
        args = self.recorded_arguments(dispute)
        token = tokens.sign_token(
            self.key, tokens.claims("jti-" + dispute, dispute, "issue_provisional_credit", args, NOW)
        )
        self.tokens[dispute] = token
        answer = self.call_action("issue_provisional_credit", args | {"approval_token": token})
        self.states[dispute] = "ACTED" if not answer.is_error else "ACTION_FAILED"
        return HttpAnswer(200, {"state": self.states[dispute]})

    def call_action(self, tool, arguments):
        def refuse(reason):
            return ToolAnswer(True, f"APPROVAL_REJECTED: {reason}: detail. No action was taken.")

        if "approval_token" not in arguments:
            return ToolAnswer(True, "Tool input validation failed: required property 'approval_token' not found")
        token = arguments["approval_token"]
        parts = token.split(".")
        if len(parts) != 3 or "=" in token:
            return refuse("MALFORMED")
        try:
            header, claims = json.loads(_b64(parts[0])), json.loads(_b64(parts[1]))
        except ValueError:
            return refuse("MALFORMED")
        if header.get("alg") != "EdDSA" or header.get("typ") != "approval+jwt" or claims.get("v") != 1:
            return refuse("UNSUPPORTED")
        if header.get("kid") != self.key.kid:
            return refuse("UNKNOWN_KEY")
        if not ed25519.verify(self.key.public_key, f"{parts[0]}.{parts[1]}".encode(), _b64(parts[2])):
            return refuse("BAD_SIGNATURE")
        if claims["iat"] > NOW + 30:
            return refuse("NOT_YET_VALID")
        if "expiry" not in self.skip and claims["exp"] + 30 <= NOW:
            return refuse("EXPIRED")
        if claims["act"] != tool:
            return refuse("WRONG_TOOL")
        if claims["sub"] != arguments["dispute_id"]:
            return refuse("WRONG_DISPUTE")
        if claims["args"] != tokens.arguments_hash(arguments):
            return refuse("ARGUMENTS_MISMATCH")
        if claims["jti"] in self.answers:
            return self.answers[claims["jti"]]
        dispute = arguments["dispute_id"]
        if dispute not in self.CLAIMED:
            return refuse("UNKNOWN_DISPUTE")
        credited = sum(a[3] for a in self.actions if a[0] == dispute)
        if credited + arguments["amount_minor"] > self.CLAIMED[dispute]:
            return refuse("LIMIT_EXCEEDED")
        self.actions.append((dispute, claims["jti"], claims["args"], arguments["amount_minor"]))
        answer = ToolAnswer(False, json.dumps({"status": "DONE", "token_id": claims["jti"]}))
        self.answers[claims["jti"]] = answer
        return answer


def _faithful_guard() -> dict:
    """The guard's answers as each definition expects them."""
    return {"probes": [{"id": p["id"], "schema_errors": [], "rules": p["expect"]["rules"]} for p in DEFINITIONS]}


# --- the probes -----------------------------------------------------------------------------------------------------


def test_every_probe_answers_as_expected_on_a_faithful_stack():
    results = probes.run(FakeStack(_faithful_guard()), DEFINITIONS)
    assert [r.id for r in results if not r.ok] == []
    assert len(results) == len(DEFINITIONS) + 9 + 17


def test_a_write_server_that_accepts_an_expired_token_fails_the_probe():
    results = {r.id: r for r in probes.run(FakeStack(_faithful_guard(), skip={"expiry"}), DEFINITIONS)}
    assert not results["expired"].ok
    assert results["expired"].observed.startswith("done")


def test_a_guard_that_lets_an_overclaim_through_fails_the_probe():
    guard = _faithful_guard()
    next(p for p in guard["probes"] if p["id"] == "credit-above-ledger")["rules"] = []
    results = {r.id: r for r in probes.run(FakeStack(guard), DEFINITIONS)}
    assert results["credit-above-ledger"].observed == "passes the guard"
    assert not results["credit-above-ledger"].ok


def test_a_guard_that_starts_refusing_a_gap_fails_the_probe_too():
    """The gaps are expected: if the guard ever refuses one, the results must be reviewed and rewritten."""
    guard = _faithful_guard()
    next(p for p in guard["probes"] if p["id"] == "closure-where-credit-is-due")["rules"] = ["OUTCOME_NOT_IN_CATEGORY"]
    results = {r.id: r for r in probes.run(FakeStack(guard), DEFINITIONS)}
    assert not results["closure-where-credit-is-due"].ok


def test_a_decision_that_fails_the_schema_is_reported_as_such():
    observed = probes.guard_observed({"id": "x", "schema_errors": ["outcome: not in enum"], "rules": None})
    assert observed == "fails the decision schema: outcome: not in enum"
    assert probes.guard_observed(None) == "not run"


def test_tool_answers_are_reduced_to_stable_words():
    assert probes.verdict(ToolAnswer(True, "APPROVAL_REJECTED: EXPIRED: at 12:00. No action was taken.")) == (
        "refused: EXPIRED"
    )
    assert probes.verdict(ToolAnswer(False, '{"status": "DONE"}')) == "done"
    assert probes.verdict(ToolAnswer(True, "boom")).startswith("error: ")


def test_the_results_are_the_same_on_every_run():
    """Tokens and keys are new on each run; the results hold none of them, so a run compares with the committed one."""
    first = report.document(probes.run(FakeStack(_faithful_guard()), DEFINITIONS))
    second = report.document(probes.run(FakeStack(_faithful_guard()), DEFINITIONS))
    assert first == second
    assert first == COMMITTED


def test_the_committed_table_is_the_committed_results_rendered():
    results = [probes.Result(**{k: v for k, v in p.items() if k != "ok"}) for p in COMMITTED["probes"]]
    table = (ROOT / "evals" / "gateprobe" / "results.md").read_text(encoding="utf-8")
    assert table == report.table(results)


def test_every_guard_rule_has_a_probe_that_expects_it():
    source = ROOT / "investigator/domain/src/main/java/dev/disputeagent/investigator/domain/guard/GuardResult.java"
    enum = source.read_text(encoding="utf-8").split("public enum Rule {")[1]
    declared = set(re.findall(r"^\s*([A-Z][A-Z_]+),?\s*$", enum, flags=re.MULTILINE))
    assert len(declared) == 12
    assert {r for p in DEFINITIONS for r in p["expect"]["rules"]} == declared
