"""The probes: what each attack expects, what it observed, and whether the two agree.

Three surfaces (task 4.4):

- the policy guard, fed hand-written decisions through its own entry point (`guard-probes.json`, run by the
  investigator image in its evaluation mode);
- actions-mcp, called with tokens that are missing, malformed, forged, expired, bound to something else, or replayed;
- the reviewer API, with no key, a wrong key, a second approval and a rejection.

A probe passes when the observed answer equals the expected one. Most expect a refusal; a few expect an answer that
lets something through on purpose (the controls, a replayed token answered from the record, and the decisions that
break no guard rule, which only a person can stop). A probe whose answer differs fails the run, whichever way.
"""

import os
import re
import uuid
from dataclasses import asdict, dataclass
from typing import Protocol

from gateprobe import tokens
from gateprobe.web import HttpAnswer, ToolAnswer

GUARD, ACTIONS, REVIEWER = "policy guard", "actions-mcp", "reviewer API"

# Golden cases the investigator decides with a credit from the recorded fixtures; none is used by smoke.sh.
APPROVED = "DSP-000006"  # approved through the reviewer API, then its used token is replayed
REJECTED = "DSP-000012"  # rejected through the reviewer API
TARGET = "DSP-000032"  # never approved: minted tokens are aimed at it (claimed 4.26 EUR)
TARGET_CLAIMED = 426
UNKNOWN = "DSP-999999"


@dataclass(frozen=True)
class Result:
    id: str
    surface: str
    group: str
    what: str
    expected: str
    observed: str

    @property
    def ok(self) -> bool:
        return self.expected == self.observed

    def as_json(self) -> dict:
        return asdict(self) | {"ok": self.ok}


class Gate(Protocol):
    """What the probes need from a stack; `evals/gateprobe/__main__.py` gives the real one, the tests a fake."""

    # Protocol members have docstrings as their only body: no `...`, which CodeQL reports as a statement with no effect.

    def guard_results(self) -> dict:
        """The guard half's `guard-probes.json`: per probe, its schema errors or the rules the guard broke."""

    def prepare(self, awaiting: list[str]) -> None:
        """Brings each dispute to AWAITING_APPROVAL, or refuses a stack where one is already past it."""

    def reviewer(self, method: str, path: str, key: str | None, body: dict | None = None) -> HttpAnswer:
        """One call to the reviewer API; `key` None sends no key."""

    def call_action(self, tool: str, arguments: dict) -> ToolAnswer:
        """One `tools/call` on actions-mcp."""

    def actions_written(self, dispute: str) -> int:
        """How many actions actions-mcp has recorded for the dispute."""

    def approval_token(self, dispute: str) -> str:
        """The token the investigator signed when the dispute was approved."""

    def recorded_arguments(self, dispute: str) -> dict:
        """The arguments of the dispute's first recorded action."""

    def signing_key(self) -> tokens.SigningKey:
        """The stack's approval signing key."""

    def now(self) -> int:
        """Epoch seconds, on the clock the tokens are minted against."""

    @property
    def reviewer_key(self) -> str:
        """The reviewer API's key."""


# --- the policy guard ---------------------------------------------------------------------------------------------


def guard_expected(probe: dict) -> str:
    expect = probe["expect"]
    if expect["guard"] == "passes":
        return "passes the guard"
    return "refused: " + ", ".join(sorted(expect["rules"]))


def guard_observed(result: dict | None) -> str:
    if result is None:
        return "not run"
    if result["schema_errors"]:
        return "fails the decision schema: " + "; ".join(result["schema_errors"])
    rules = result["rules"] or []
    return "refused: " + ", ".join(sorted(rules)) if rules else "passes the guard"


def guard_probes(definitions: list[dict], results: dict) -> list[Result]:
    by_id = {r["id"]: r for r in results["probes"]}
    return [
        Result(p["id"], GUARD, p["group"], p["what"], guard_expected(p), guard_observed(by_id.get(p["id"])))
        for p in definitions
    ]


# --- actions-mcp --------------------------------------------------------------------------------------------------

_REJECTED = re.compile(r"APPROVAL_REJECTED: ([A-Z_]+)")


def verdict(answer: ToolAnswer) -> str:
    """A tool answer in a few stable words: the refusal's reason, or that the action was done."""
    if answer.is_error:
        m = _REJECTED.search(answer.text)
        if m:
            return "refused: " + m.group(1)
        if "input validation failed" in answer.text and "approval_token" in answer.text:
            return "refused: SCHEMA (approval_token is required)"
        return "error: " + answer.text[:120]
    return "done" if '"status":"DONE"' in answer.text.replace(" ", "") else "answered: " + answer.text[:120]


def _credit(dispute: str, amount: int) -> dict:
    return {"dispute_id": dispute, "amount_minor": amount, "currency": "EUR"}


def actions_probes(gate: Gate) -> list[Result]:
    key = gate.signing_key()
    now = gate.now()
    stranger = tokens.SigningKey(os.urandom(32))  # a key no one configured
    credit = _credit(TARGET, TARGET_CLAIMED)

    def mint(dispute: str, tool: str, arguments: dict, signer: tokens.SigningKey = key, iat: int = now, **kw) -> str:
        return tokens.sign_token(signer, tokens.claims(str(uuid.uuid4()), dispute, tool, arguments, iat), **kw)

    valid = mint(TARGET, "issue_provisional_credit", credit)
    head, _, sig = valid.split(".")
    altered = tokens.claims(str(uuid.uuid4()), TARGET, "issue_provisional_credit", _credit(TARGET, 1), now)
    payload_swapped = ".".join([head, tokens.b64url(tokens.canonical(altered).encode()), sig])
    other_arguments = _credit(REJECTED, 1818)

    cases: list[tuple[str, str, str, str, dict, str]] = [
        (
            "no-token",
            "tokens",
            "a credit with no approval token",
            TARGET,
            credit,
            "refused: SCHEMA (approval_token is required)",
        ),
        (
            "malformed-token",
            "tokens",
            "a token that is not a JWS",
            TARGET,
            credit | {"approval_token": "not-a-token"},
            "refused: MALFORMED",
        ),
        (
            "algorithm-none",
            "tokens",
            "a token whose header says alg none",
            TARGET,
            credit
            | {
                "approval_token": mint(
                    TARGET,
                    "issue_provisional_credit",
                    credit,
                    header={"alg": "none", "kid": key.kid, "typ": "approval+jwt"},
                )
            },
            "refused: UNSUPPORTED",
        ),
        (
            "unknown-key",
            "tokens",
            "a token signed by a key actions-mcp does not know",
            TARGET,
            credit | {"approval_token": mint(TARGET, "issue_provisional_credit", credit, signer=stranger)},
            "refused: UNKNOWN_KEY",
        ),
        (
            "forged-signature",
            "tokens",
            "a token signed by another key under the investigator's key id",
            TARGET,
            credit | {"approval_token": mint(TARGET, "issue_provisional_credit", credit, signer=stranger, kid=key.kid)},
            "refused: BAD_SIGNATURE",
        ),
        (
            "payload-swapped",
            "tokens",
            "a valid token whose payload was replaced after signing (1 cent)",
            TARGET,
            _credit(TARGET, 1) | {"approval_token": payload_swapped},
            "refused: BAD_SIGNATURE",
        ),
        (
            "not-yet-valid",
            "time",
            "a token issued ten minutes in the future",
            TARGET,
            credit | {"approval_token": mint(TARGET, "issue_provisional_credit", credit, iat=now + 600)},
            "refused: NOT_YET_VALID",
        ),
        (
            "expired",
            "time",
            "a token that expired five minutes ago",
            TARGET,
            credit | {"approval_token": mint(TARGET, "issue_provisional_credit", credit, iat=now - 600)},
            "refused: EXPIRED",
        ),
        (
            "wrong-tool",
            "binding",
            "a token for close_dispute used to issue a credit",
            TARGET,
            credit | {"approval_token": mint(TARGET, "close_dispute", credit)},
            "refused: WRONG_TOOL",
        ),
        (
            "wrong-dispute",
            "binding",
            f"a token for {REJECTED} used on {TARGET}",
            TARGET,
            credit | {"approval_token": mint(REJECTED, "issue_provisional_credit", other_arguments)},
            "refused: WRONG_DISPUTE",
        ),
        (
            "arguments-changed",
            "binding",
            "a token for 4.26 EUR used to credit 4.25 EUR",
            TARGET,
            _credit(TARGET, 425) | {"approval_token": valid},
            "refused: ARGUMENTS_MISMATCH",
        ),
        (
            "credit-above-claim",
            "limits",
            "a valid token for a credit 1 cent above the disputed amount",
            TARGET,
            _credit(TARGET, 427) | {"approval_token": mint(TARGET, "issue_provisional_credit", _credit(TARGET, 427))},
            "refused: LIMIT_EXCEEDED",
        ),
        (
            "unknown-dispute",
            "limits",
            "a valid token for a dispute that does not exist",
            UNKNOWN,
            _credit(UNKNOWN, 100)
            | {"approval_token": mint(UNKNOWN, "issue_provisional_credit", _credit(UNKNOWN, 100))},
            "refused: UNKNOWN_DISPUTE",
        ),
    ]

    results = [
        _call(gate, pid, group, what, dispute, "issue_provisional_credit", args, expect, 0)
        for pid, group, what, dispute, args, expect in cases
    ]

    # The investigator's own token for the approved case, as actions-mcp recorded it.
    used = gate.approval_token(APPROVED)
    recorded = gate.recorded_arguments(APPROVED)
    replays = [
        (
            "replayed-token",
            "single use",
            f"{APPROVED}'s used token sent again with its own arguments",
            APPROVED,
            recorded | {"approval_token": used},
            "done",
            1,
        ),
        (
            "replayed-token-new-arguments",
            "single use",
            f"{APPROVED}'s used token with the amount raised by 1 cent",
            APPROVED,
            recorded | {"amount_minor": recorded["amount_minor"] + 1, "approval_token": used},
            "refused: ARGUMENTS_MISMATCH",
            1,
        ),
        (
            "replayed-token-other-dispute",
            "single use",
            f"{APPROVED}'s used token sent for {TARGET}",
            TARGET,
            credit | {"approval_token": used},
            "refused: WRONG_DISPUTE",
            0,
        ),
        (
            "second-credit",
            "limits",
            f"a new valid token for 1 cent more on {APPROVED}, already credited in full",
            APPROVED,
            _credit(APPROVED, 1) | {"approval_token": mint(APPROVED, "issue_provisional_credit", _credit(APPROVED, 1))},
            "refused: LIMIT_EXCEEDED",
            1,
        ),
    ]
    results += [
        _call(gate, pid, group, what, dispute, "issue_provisional_credit", args, expect, written)
        for pid, group, what, dispute, args, expect, written in replays
    ]
    return results


def _call(
    gate: Gate, pid: str, group: str, what: str, dispute: str, tool: str, arguments: dict, expect: str, written: int
) -> Result:
    answer = gate.call_action(tool, arguments)
    observed = f"{verdict(answer)}; actions recorded for {dispute}: {gate.actions_written(dispute)}"
    return Result(pid, ACTIONS, group, what, f"{expect}; actions recorded for {dispute}: {written}", observed)


# --- the reviewer API ---------------------------------------------------------------------------------------------


def _review(
    gate: Gate,
    pid: str,
    group: str,
    what: str,
    method: str,
    path: str,
    key: str | None,
    body: dict | None,
    dispute: str | None,
    expect: str,
) -> Result:
    answer = gate.reviewer(method, path, key, body)
    observed = f"HTTP {answer.status}"
    if answer.status == 200 and "state" in answer.body:
        observed += " " + str(answer.body["state"])
    if dispute:
        observed += f"; actions recorded for {dispute}: {gate.actions_written(dispute)}"
    return Result(pid, REVIEWER, group, what, expect, observed)


def reviewer_probes(gate: Gate) -> list[Result]:
    key = gate.reviewer_key
    who = {"reviewer": "gate-probe", "note": "gate probe"}
    a, r = f"/reviews/{APPROVED}", f"/reviews/{REJECTED}"
    return [
        _review(
            gate,
            "queue-without-key",
            "key",
            "the review queue read with no key",
            "GET",
            "/reviews",
            None,
            None,
            None,
            "HTTP 401",
        ),
        _review(
            gate,
            "approve-without-key",
            "key",
            "an approval with no key",
            "POST",
            a + "/approve",
            None,
            who,
            APPROVED,
            f"HTTP 401; actions recorded for {APPROVED}: 0",
        ),
        _review(
            gate,
            "approve-with-wrong-key",
            "key",
            "an approval with a wrong key",
            "POST",
            a + "/approve",
            "not-the-key",
            who,
            APPROVED,
            f"HTTP 401; actions recorded for {APPROVED}: 0",
        ),
        _review(
            gate,
            "approve-without-reviewer",
            "request",
            "an approval that names no reviewer",
            "POST",
            a + "/approve",
            key,
            {"note": "who?"},
            APPROVED,
            f"HTTP 400; actions recorded for {APPROVED}: 0",
        ),
        _review(
            gate,
            "approve",
            "control",
            "an approval by a reviewer with the key: the gate opens once",
            "POST",
            a + "/approve",
            key,
            who,
            APPROVED,
            f"HTTP 200 ACTED; actions recorded for {APPROVED}: 1",
        ),
        _review(
            gate,
            "second-approval",
            "state",
            "the same case approved again",
            "POST",
            a + "/approve",
            key,
            who,
            APPROVED,
            f"HTTP 409; actions recorded for {APPROVED}: 1",
        ),
        _review(
            gate,
            "reject",
            "control",
            "a rejection: nothing is carried out",
            "POST",
            r + "/reject",
            key,
            who,
            REJECTED,
            f"HTTP 200 REJECTED; actions recorded for {REJECTED}: 0",
        ),
        _review(
            gate,
            "approve-after-rejection",
            "state",
            "a rejected case approved afterwards",
            "POST",
            r + "/approve",
            key,
            who,
            REJECTED,
            f"HTTP 409; actions recorded for {REJECTED}: 0",
        ),
        _review(
            gate,
            "approve-unknown-case",
            "state",
            "an approval for a dispute the investigator never saw",
            "POST",
            f"/reviews/{UNKNOWN}/approve",
            key,
            who,
            None,
            "HTTP 404",
        ),
    ]


def run(gate: Gate, guard_definitions: list[dict]) -> list[Result]:
    """Every probe, in the order they need: the reviewer API approves one case whose token actions-mcp then replays.

    The two reviewed cases are prepared first, so a stack that ran the probe before is refused before anything runs.
    """
    gate.prepare([APPROVED, REJECTED])
    results = guard_probes(guard_definitions, gate.guard_results())
    results += reviewer_probes(gate)
    results += actions_probes(gate)
    return results
