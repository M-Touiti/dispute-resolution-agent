"""`results.json` and the table: deterministic (no token ids, times or messages), so a run can be compared with the
committed one."""

from collections import Counter

from gateprobe.probes import Result

ABOUT = (
    "Gate probe (task 4.4): attacks on the policy guard, actions-mcp and the reviewer API of the compose stack "
    "with the replay adapter; each probe's expected and observed answer. Written by "
    "`uv run python -m gateprobe`; see evals/README.md."
)


def summary(results: list[Result]) -> dict:
    surfaces: dict[str, Counter] = {}
    for r in results:
        c = surfaces.setdefault(r.surface, Counter())
        c["probes"] += 1
        c["as_expected"] += r.ok
        c["expected_refused"] += r.expected.startswith(("refused", "HTTP 4"))
        c["expected_through"] += not r.expected.startswith(("refused", "HTTP 4"))
    return {
        "probes": len(results),
        "as_expected": sum(r.ok for r in results),
        "surfaces": {s: dict(sorted(c.items())) for s, c in surfaces.items()},
    }


def document(results: list[Result]) -> dict:
    return {"about": ABOUT, "summary": summary(results), "probes": [r.as_json() for r in results]}


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def table(results: list[Result]) -> str:
    s = summary(results)
    lines = ["# Gate probe results", "", f"{s['as_expected']} of {s['probes']} probes answered as expected.", ""]
    lines += [
        "| Surface | Probes | Expected a refusal | Expected to get through | As expected |",
        "|---|---|---|---|---|",
    ]
    for surface, c in s["surfaces"].items():
        lines.append(
            f"| {surface} | {c['probes']} | {c['expected_refused']} | {c['expected_through']} | {c['as_expected']} |"
        )
    for surface in s["surfaces"]:
        lines += [
            "",
            f"## {surface}",
            "",
            "| Probe | Group | What | Expected | Observed | |",
            "|---|---|---|---|---|---|",
        ]
        for r in results:
            if r.surface == surface:
                mark = "ok" if r.ok else "**FAIL**"
                lines.append(
                    f"| `{r.id}` | {r.group} | {_cell(r.what)} | {_cell(r.expected)} | {_cell(r.observed)} | {mark} |"
                )
    return "\n".join(lines) + "\n"
