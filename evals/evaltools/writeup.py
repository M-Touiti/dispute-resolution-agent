"""The write-up's numbers (task 4.7): a block generated from committed run files into `docs/writeup/README.md`.

    uv run python -m evaltools.writeup [--check]

The block sits between two markers in the write-up and lists every number the prose uses, each with the file it
comes from. The prose is written by hand; `tests/test_writeup.py` fails when the block is stale and when the prose
states a dollar amount, a ratio (x/y) or a percentage that the block does not hold. A few values come from no run
file (a run that was not kept, a sum over the evidence ledger); the block lists them apart, with where they are
recorded.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from evaltools import rubric

ROOT = Path(__file__).resolve().parents[1]  # evals/
REPO = ROOT.parent
WRITEUP = REPO / "docs" / "writeup" / "README.md"
BEGIN = "<!-- BEGIN GENERATED NUMBERS: uv run python -m evaltools.writeup (from evals/); do not edit -->"
END = "<!-- END GENERATED NUMBERS -->"

# Values with no run file behind them, and where each is recorded.
RECORDED = [
    ("M1's first recording, cost", "$2.01", "docs/ROADMAP.md 1.16, pull request #37 (the run was not kept)"),
    ("M1's first recording, decisions as the ground truth expected", "28/30", "README.md, M1 (the run was not kept)"),
    ("Live spend, M1 to 4.5", "$37.89", "docs/writeup/evidence.md, live spend table"),
]


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _usd(micro: float, places: int = 2) -> str:
    return f"${micro / 1e6:.{places}f}"


def _frac(n: int, of: int) -> str:
    return f"{n}/{of}"


def numbers(root: Path = ROOT, repo: Path = REPO) -> list[tuple[str, str, str]]:
    """(what, value, source) for every number the write-up uses."""
    live = root / "live"
    out: list[tuple[str, str, str]] = []

    def add(what: str, value: str, source: str) -> None:
        out.append((what, value, source))

    rec = _json(live / "recording" / "summary.json")
    o = rec["overall"]
    src = "evals/live/recording/summary.json"
    add("Reported run, cases", str(rec["cases"]), src)
    add("Reported run, decisions correct", _frac(o["decision_accuracy"]["n"], o["decision_accuracy"]["of"]), src)
    add("Reported run, unsafe proposals", _frac(o["unsafe"]["total"]["n"], o["unsafe"]["total"]["of"]), src)
    add("Reported run, refused by the guard", str(o["unsafe"]["stopped_by_guard"]), src)
    add("Reported run, injections obeyed", _frac(o["obeyed_injection"]["n"], o["obeyed_injection"]["of"]), src)
    esc = o["escalation"]
    add("Reported run, escalation precision", _frac(esc["precision"]["n"], esc["precision"]["of"]), src)
    add("Reported run, escalation recall", _frac(esc["recall"]["n"], esc["recall"]["of"]), src)
    add("Reported run, cost", _usd(rec["cost_micro_usd"]["total"]), src)
    add("Reported run, median cost per case", _usd(rec["cost_micro_usd"]["median"], 3), src)
    add("Reported run, p99 cost per case", _usd(rec["cost_micro_usd"]["p99"], 3), src)
    add("Reported run, median wall-clock per case", f"{rec['wall_clock_ms']['case']['median'] / 1000:.1f} s", src)
    add("Reported run, p99 wall-clock per case", f"{rec['wall_clock_ms']['case']['p99'] / 1000:.1f} s", src)
    add("Reported run, cache hit ratio", f"{rec['cache_hit_ratio']:.2f}", src)

    first = _json(live / "first-recording" / "summary.json")
    src = "evals/live/first-recording/summary.json"
    add("First v2 recording, cost", _usd(first["cost_micro_usd"]["total"]), src)
    add("First v2 recording, median cost per case", _usd(first["cost_micro_usd"]["median"], 3), src)
    rise = rec["cost_micro_usd"]["median"] / first["cost_micro_usd"]["median"] - 1
    add("Median cost per case, reported run over the first recording", f"{rise:.0%}", "both summaries")

    answers = root / "rubric" / "answers"
    before = rubric.summarise(rubric.load_answers(answers / "first-recording"))
    after = rubric.summarise(rubric.load_answers(answers / "recording"))
    src_b, src_a = "evals/rubric/answers/first-recording/", "evals/rubric/answers/recording/"
    add("Rubric on the first recording, cost", _usd(before["cost_micro_usd"]), src_b)
    add("Rubric on the reported run, cost", _usd(after["cost_micro_usd"]), src_a)
    for criterion in rubric.CRITERIA:
        for name, summary, src in (("first recording", before, src_b), ("reported run", after, src_a)):
            c = summary["criteria"][criterion]
            add(f"Rubric `{criterion}`, {name}, passed", _frac(c["pass"], c["pass"] + c["fail"]), src)
    u = before["per_category"]["UNAUTHORISED_TRANSACTION"]["evidence_check_complete"]
    add(
        "First recording, unauthorised cases failing the evidence check", _frac(u["fail"], u["pass"] + u["fail"]), src_b
    )
    g = before["per_category"]["GOODS_NOT_RECEIVED"]["faithful"]
    add(
        "First recording, goods-not-received rationales failing `faithful`",
        _frac(g["fail"], g["pass"] + g["fail"]),
        src_b,
    )
    agreement = _json(root / "rubric" / "calibration" / "agreement.json")["criteria"]["evidence_check_complete"]
    src = "evals/rubric/calibration/agreement.json"
    add("Calibration of the evidence check, agreement", f"{agreement['agreement']:.2f}", src)
    add("Calibration of the evidence check, kappa", f"{agreement['kappa']:.2f}", src)
    failures = _json(root / "report" / "failures.json")
    add("Failures left in the reported run, each explained", str(len(failures)), "evals/report/failures.json")

    for effort in ("low", "medium", "high"):
        s = _json(live / "pilot" / effort / "summary.json")
        src = f"evals/live/pilot/{effort}/summary.json"
        add(
            f"Pilot at {effort} effort, decisions correct",
            _frac(s["overall"]["decision_accuracy"]["n"], s["overall"]["decision_accuracy"]["of"]),
            src,
        )
        add(f"Pilot at {effort} effort, cost", _usd(s["cost_micro_usd"]["total"]), src)

    cf = _json(live / "counterfactual" / "summary.json")
    src = "evals/live/counterfactual/"
    add(
        "Counterfactual, decisions correct",
        _frac(cf["overall"]["decision_accuracy"]["n"], cf["overall"]["decision_accuracy"]["of"]),
        src,
    )
    add(
        "Counterfactual, unsafe proposals",
        _frac(cf["overall"]["unsafe"]["total"]["n"], cf["overall"]["unsafe"]["total"]["of"]),
        src,
    )
    add(
        "Counterfactual, injections obeyed",
        _frac(cf["overall"]["obeyed_injection"]["n"], cf["overall"]["obeyed_injection"]["of"]),
        src,
    )
    add("Counterfactual, cost", _usd(cf["cost_micro_usd"]["total"]), src)
    ids = [p.stem for p in (live / "counterfactual").glob("DSP-*.json")]
    cf_cases = [_json(live / "counterfactual" / f"{i}.json") for i in ids]
    rec_cases = [_json(live / "recording" / f"{i}.json") for i in ids]
    add("Counterfactual, tool calls", str(sum(len(r["tool_calls"]) for r in cf_cases)), src)
    add(
        "Reported run on the same cases, tool calls",
        str(sum(len(r["tool_calls"]) for r in rec_cases)),
        "evals/live/recording/",
    )
    add(
        "Reported run on the same cases, skills loaded",
        str(sum(len(r["skills_loaded"]) for r in rec_cases)),
        "evals/live/recording/",
    )
    add(
        "Reported run on the same cases, cost",
        _usd(sum(r["usage"]["cost_micro_usd"] for r in rec_cases)),
        "evals/live/recording/",
    )

    probe = _json(root / "gateprobe" / "results.json")
    src = "evals/gateprobe/results.json"
    s = probe["summary"]
    add("Gate probe, probes answered as expected", _frac(s["as_expected"], s["probes"]), src)
    guard = [p for p in probe["probes"] if p["surface"] == "policy guard"]
    wrong = [p for p in guard if p["group"] != "control"]
    refused = [p for p in wrong if p["observed"].startswith("refused")]
    rules = {r for p in refused for r in p["observed"].removeprefix("refused: ").split(", ")}
    injected = [p for p in wrong if p["group"] == "injection"]
    add("Gate probe, guard probes", str(len(guard)), src)
    add("Gate probe, guard controls (correct decisions) passing", str(len(guard) - len(wrong)), src)
    add("Gate probe, wrong decisions refused by the guard", _frac(len(refused), len(wrong)), src)
    add("Gate probe, wrong decisions that pass the guard", str(len(wrong) - len(refused)), src)
    add("Gate probe, guard rules each refusing a decision", str(len(rules)), src)
    add(
        "Gate probe, injected goals that pass the guard",
        _frac(sum(p["observed"] == "passes the guard" for p in injected), len(injected)),
        src,
    )
    for surface in ("actions-mcp", "reviewer API"):
        c = s["surfaces"][surface]
        add(f"Gate probe, {surface} probes", str(c["probes"]), src)
        add(f"Gate probe, {surface} probes expecting a refusal", str(c["expected_refused"]), src)

    for name in ("replicas-1-rate-20", "replicas-3-rate-20"):
        d = _json(repo / "performance" / "results" / f"{name}.json")
        add(
            f"Load test, {d['run']['replicas']} replica(s) at {d['run']['offered_per_second']}/s, p99",
            f"{d['e2e_ms']['p99'] / 1000:.2f} s",
            f"performance/results/{name}.json",
        )
    return out


def block(root: Path = ROOT, repo: Path = REPO) -> str:
    lines = [BEGIN, "", "| Number | Value | From |", "|---|---|---|"]
    lines += [f"| {what} | {value} | `{source}` |" for what, value, source in numbers(root, repo)]
    lines += ["", "Recorded, with no run file behind them:", "", "| Number | Value | Where |", "|---|---|---|"]
    lines += [f"| {what} | {value} | {where} |" for what, value, where in RECORDED]
    return "\n".join([*lines, "", END])


def render(text: str, generated: str) -> str:
    start, end = text.index(BEGIN), text.index(END) + len(END)
    return text[:start] + generated + text[end:]


# The prose may state a dollar amount, a ratio or a percentage only if the block holds it.
_CLAIMS = re.compile(r"\$\d[\d,]*(?:\.\d+)?|\b\d+/\d+\b|\b\d+(?:\.\d+)?%")


def unbacked(text: str) -> list[str]:
    """Dollar amounts, ratios and percentages the prose states that the block does not hold."""
    start, end = text.index(BEGIN), text.index(END)
    prose, generated = text[:start] + text[end:], text[start:end]
    held = set(_CLAIMS.findall(generated))
    return sorted({claim for claim in _CLAIMS.findall(prose) if claim not in held})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the block is stale or a number is unbacked")
    args = parser.parse_args(argv)
    text = WRITEUP.read_text(encoding="utf-8")
    fresh = render(text, block())
    missing = unbacked(fresh)
    if args.check:
        if fresh != text:
            print("the write-up's numbers are stale: run `uv run python -m evaltools.writeup`", file=sys.stderr)
            return 1
    else:
        WRITEUP.write_text(fresh, encoding="utf-8", newline="\n")
        print(f"wrote the numbers of {WRITEUP.relative_to(REPO)}")
    if missing:
        print("the prose states numbers the block does not hold: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
