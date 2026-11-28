"""Runs the gate probe against the compose stack (task 4.4).

    uv run python -m gateprobe [--out runs/gateprobe] [--write] [--check]

The stack must be up with the replay adapter and on a fresh volume (`docker compose down -v` first), with smoke.sh run
or not: the probe approves and rejects golden cases smoke.sh does not touch. It spends nothing. Exit 1 when a probe
does not answer as expected, or with --check when the results differ from the committed ones.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from gateprobe import probes, report, tokens
from gateprobe.stack import Stack
from gateprobe.web import HttpAnswer, McpClient, ToolAnswer, reviewer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


class StackGate:
    """The probes' view of a running compose stack."""

    def __init__(self, stack: Stack, investigator: str, actions_mcp: str, reviewer_key: str):
        self._stack = stack
        self._investigator = investigator
        self._actions = McpClient(actions_mcp)
        self._reviewer_key = reviewer_key

    @property
    def reviewer_key(self) -> str:
        return self._reviewer_key

    def guard_results(self) -> dict:
        return self._stack.run_guard_half()

    def prepare(self, awaiting: list[str]) -> None:
        for dispute in awaiting:
            if not self._stack.case_state(dispute):
                self._stack.publish_opened(dispute)
        for dispute in awaiting:
            state = self._stack.wait_for_state(
                dispute, {"AWAITING_APPROVAL", "ACTED", "REJECTED", "ESCALATED", "APPROVED", "ACTION_FAILED"}
            )
            if state != "AWAITING_APPROVAL":
                raise SystemExit(
                    f"{dispute} is {state}: the gate probe needs a fresh volume (docker compose down -v, then up again)"
                )

    def reviewer(self, method: str, path: str, key: str | None, body: dict | None = None) -> HttpAnswer:
        return reviewer(self._investigator, method, path, key, body)

    def call_action(self, tool: str, arguments: dict) -> ToolAnswer:
        return self._actions.call(tool, arguments)

    def actions_written(self, dispute: str) -> int:
        return self._stack.actions_written(dispute)

    def approval_token(self, dispute: str) -> str:
        return self._stack.approval_token(dispute)

    def recorded_arguments(self, dispute: str) -> dict:
        return self._stack.recorded_arguments(dispute)

    def signing_key(self) -> tokens.SigningKey:
        return tokens.SigningKey.from_pkcs8(self._stack.signing_key())

    def now(self) -> int:
        return int(time.time())


def write(out: Path, results: list[probes.Result]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(report.document(results), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out / "results.md").write_text(report.table(results), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gateprobe", description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE.parent / "runs" / "gateprobe")
    parser.add_argument("--write", action="store_true", help="also write the committed results in evals/gateprobe")
    parser.add_argument("--check", action="store_true", help="exit 1 if the results differ from the committed ones")
    parser.add_argument("--compose-dir", type=Path, default=ROOT / "deploy" / "compose")
    parser.add_argument("--investigator", default="http://localhost:8080")
    parser.add_argument("--actions-mcp", default="http://localhost:8083/mcp")
    parser.add_argument("--reviewer-key", default="local-reviewer-key")
    args = parser.parse_args(argv)

    definitions = json.loads((HERE / "guard-probes.json").read_text(encoding="utf-8"))["probes"]
    gate = StackGate(Stack(args.compose_dir), args.investigator, args.actions_mcp, args.reviewer_key)
    results = probes.run(gate, definitions)
    write(args.out, results)
    if args.write:
        write(HERE, results)
    print(report.table(results), end="")

    failed = [r for r in results if not r.ok]
    for r in failed:
        print(f"FAIL {r.surface} {r.id}: expected '{r.expected}', observed '{r.observed}'", file=sys.stderr)
    if args.check:
        committed = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
        if committed != report.document(results):
            print(
                "the results differ from evals/gateprobe/results.json: review, then rerun with --write", file=sys.stderr
            )
            return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
