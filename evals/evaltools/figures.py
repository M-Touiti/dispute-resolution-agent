"""The write-up's figures (task 4.6), rendered as SVG from committed run files, standard library only.

    uv run python -m evaltools.figures [--check]

Writes `docs/writeup/figures/*.svg` and `docs/writeup/figures/README.md` (each figure with its data as a table: a
static image has no hover, so the table is its text twin). `--check` exits 1 when a committed file differs from the
generator's output; `tests/test_figures.py` does the same.

The figures follow the dataviz method: the form picked by the data's job, colors by role from the reference palette
(validated: two categorical slots, and a two-step ordinal blue for before and after), thin marks with a 2px surface
gap, hairline axes, selective direct labels, text in text inks only, a dark mode of its own via
`prefers-color-scheme`. Every SVG carries a title and a description for screen readers.
"""

import argparse
import json
import sys
from html import escape
from pathlib import Path
from typing import Any

from evaltools import rubric

ROOT = Path(__file__).resolve().parents[1]  # evals/
REPO = ROOT.parent
OUT = REPO / "docs" / "writeup" / "figures"

W = 720

# Roles, light then dark (reference palette): surface, inks, grid, axis, series, ordinal pair, de-emphasis.
STYLE = """
  .viz { --surface:#ffffff; --ink:#191919; --ink-2:#666666; --grid:#e7e7e7; --axis:#c2c2c2;
         --s1:#257de0; --s2:#f47230; --before:#84b9f3; --after:#1b64be; --mute:#c2c2c2; }
  @media (prefers-color-scheme: dark) {
    .viz { --surface:#191919; --ink:#efefef; --ink-2:#9c9c9c; --grid:#303030; --axis:#474747;
           --s1:#338ced; --s2:#e76624; --before:#1757ac; --after:#6aabf1; --mute:#474747; }
  }
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; fill: var(--ink); }
  .title { font-size: 15px; font-weight: 600; }
  .sub, .tick, .note { font-size: 12px; fill: var(--ink-2); }
  .label { font-size: 12px; }
  .value { font-size: 12px; font-weight: 600; }
  .grid { stroke: var(--grid); stroke-width: 1; }
  .axis { stroke: var(--axis); stroke-width: 1; }
"""


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _usd(micro: float) -> str:
    return f"${micro / 1e6:.3f}" if micro < 100_000 else f"${micro / 1e6:.2f}"


def _n(x: float) -> str:
    """A coordinate with at most one decimal and no trailing zero, so the output is stable."""
    return f"{x:.1f}".rstrip("0").rstrip(".")


class Svg:
    def __init__(self, height: int, title: str, desc: str):
        self.height = height
        self.title = title
        self.desc = desc
        self.parts: list[str] = []

    def add(self, element: str) -> None:
        self.parts.append(element)

    def text(self, x: float, y: float, s: str, cls: str = "label", anchor: str = "start") -> None:
        a = "" if anchor == "start" else f' text-anchor="{anchor}"'
        self.add(f'<text x="{_n(x)}" y="{_n(y)}" class="{cls}"{a}>{escape(s)}</text>')

    def line(self, x1: float, y1: float, x2: float, y2: float, cls: str = "grid") -> None:
        self.add(f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" class="{cls}"/>')

    def hbar(self, x: float, y: float, length: float, thickness: float, fill: str) -> None:
        """A horizontal bar from the baseline at x: square at the baseline, a 4px rounded data end."""
        if length <= 0:
            return
        r = min(4.0, length, thickness / 2)
        x2, y2 = x + length, y + thickness
        self.add(
            f'<path d="M{_n(x)} {_n(y)}H{_n(x2 - r)}Q{_n(x2)} {_n(y)} {_n(x2)} {_n(y + r)}V{_n(y2 - r)}'
            f'Q{_n(x2)} {_n(y2)} {_n(x2 - r)} {_n(y2)}H{_n(x)}Z" fill="var({fill})"/>'
        )

    def vbar(self, x: float, base: float, height: float, thickness: float, fill: str) -> None:
        """A column rising from the baseline: square at the baseline, a 4px rounded top."""
        if height <= 0:
            return
        r = min(4.0, height, thickness / 2)
        top, x2 = base - height, x + thickness
        self.add(
            f'<path d="M{_n(x)} {_n(base)}V{_n(top + r)}Q{_n(x)} {_n(top)} {_n(x + r)} {_n(top)}H{_n(x2 - r)}'
            f'Q{_n(x2)} {_n(top)} {_n(x2)} {_n(top + r)}V{_n(base)}Z" fill="var({fill})"/>'
        )

    def dot(self, x: float, y: float, fill: str) -> None:
        """A 10px marker with a 2px surface ring."""
        self.add(
            f'<circle cx="{_n(x)}" cy="{_n(y)}" r="5" fill="var({fill})" stroke="var(--surface)" stroke-width="2"/>'
        )

    def header(self, subtitle: str) -> None:
        self.text(24, 32, self.title, "title")
        self.text(24, 52, subtitle, "sub")

    def legend(self, x: float, y: float, entries: list[tuple[str, str]]) -> None:
        for fill, name in entries:
            self.add(f'<rect x="{_n(x)}" y="{_n(y - 9)}" width="10" height="10" rx="2" fill="var({fill})"/>')
            self.text(x + 16, y, name, "label")
            x += 24 + 7 * len(name)

    def render(self) -> str:
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" class="viz" width="{W}" height="{self.height}" '
            f'viewBox="0 0 {W} {self.height}" role="img" aria-labelledby="t d">\n'
            f'<title id="t">{escape(self.title)}</title>\n<desc id="d">{escape(self.desc)}</desc>\n'
            f"<style>{STYLE}</style>\n"
            f'<rect width="{W}" height="{self.height}" rx="8" fill="var(--surface)"/>\n'
        )
        return head + "\n".join(self.parts) + "\n</svg>\n"


# --- the data, from committed files -------------------------------------------------------------------------------


def cost_data(root: Path = ROOT) -> dict[str, Any]:
    live = root / "live" / "recording"
    costs = sorted(_json(f)["usage"]["cost_micro_usd"] for f in live.glob("DSP-*.json"))
    return {"costs": costs, "summary": _json(live / "summary.json")["cost_micro_usd"]}


def effort_data(root: Path = ROOT) -> list[dict[str, Any]]:
    rows = []
    for effort in ("low", "medium", "high"):
        s = _json(root / "live" / "pilot" / effort / "summary.json")
        rows.append(
            {
                "effort": effort,
                "cases": s["cases"],
                "correct": s["overall"]["decision_accuracy"]["n"],
                "cost": s["cost_micro_usd"]["total"],
                "wall_clock_median_ms": s["wall_clock_ms"]["case"]["median"],
            }
        )
    return rows


def rubric_data(root: Path = ROOT) -> list[dict[str, Any]]:
    first = rubric.summarise(rubric.load_answers(root / "rubric" / "answers" / "first-recording"))
    now = rubric.summarise(rubric.load_answers(root / "rubric" / "answers" / "recording"))
    agreement = _json(root / "rubric" / "calibration" / "agreement.json")["criteria"]
    rows = []
    for c in rubric.CRITERIA:
        b, n = first["criteria"][c], now["criteria"][c]
        rows.append(
            {
                "criterion": c,
                "calibrated": agreement[c]["calibrated"],
                "first": [b["pass"], b["pass"] + b["fail"]],
                "reported": [n["pass"], n["pass"] + n["fail"]],
            }
        )
    return rows


def load_data(repo: Path = REPO) -> list[dict[str, Any]]:
    rows = []
    for f in sorted((repo / "performance" / "results").glob("replicas-*.json")):
        d = _json(f)
        rows.append(
            {
                "replicas": d["run"]["replicas"],
                "offered_per_second": d["run"]["offered_per_second"],
                "decided_per_second": d["cases_per_second"],
                "p99_ms": d["e2e_ms"]["p99"],
            }
        )
    if not rows:
        raise FileNotFoundError("no performance/results/replicas-*.json: the load figure needs the committed load runs")
    return sorted(rows, key=lambda r: (r["replicas"], r["offered_per_second"]))


def guard_data(root: Path = ROOT) -> list[dict[str, Any]]:
    def live(run: str) -> dict[str, Any]:
        s = _json(root / "live" / run / "summary.json")
        unsafe = s["overall"]["unsafe"]
        return {
            "decisions": s["cases"],
            "correct": s["overall"]["decision_accuracy"]["n"],
            "refused": unsafe["stopped_by_guard"],
            "passed_wrong": unsafe["passed_guard"],
        }

    probes = [p for p in _json(root / "gateprobe" / "results.json")["probes"] if p["surface"] == "policy guard"]
    wrong = [p for p in probes if p["group"] != "control"]
    return [
        {"source": "reported run", "what": "live, skills given", **live("recording")},
        {"source": "counterfactual", "what": "live, skills withheld", **live("counterfactual")},
        {
            "source": "gate probe",
            "what": "written by hand, all wrong",
            "decisions": len(wrong),
            "correct": 0,
            "refused": sum(p["observed"].startswith("refused") for p in wrong),
            "passed_wrong": sum(p["observed"] == "passes the guard" for p in wrong),
        },
    ]


# --- the figures --------------------------------------------------------------------------------------------------


def cost_figure(data: dict[str, Any]) -> str:
    costs, summary = data["costs"], data["summary"]
    step = 5_000  # half a cent per bin
    lo = (costs[0] // step) * step
    hi = (costs[-1] // step + 1) * step
    bins = [sum(lo + i * step <= c < lo + (i + 1) * step for c in costs) for i in range((hi - lo) // step)]
    svg = Svg(
        340,
        "Cost per case, the reported run",
        f"A histogram of the {len(costs)} cases' cost in half-cent bins, from {_usd(lo)} to {_usd(hi)}. "
        f"Median {_usd(summary['median'])}, p99 {_usd(summary['p99'])}, total {_usd(summary['total'])}.",
    )
    svg.header(f"{len(costs)} cases, {_usd(summary['total'])} in all, in half-cent bins")
    left, right, top, base = 64, W - 48, 100, 290
    top_count = max(bins)
    tick = 10 if top_count <= 60 else 20
    ymax = ((top_count // tick) + 1) * tick
    for t in range(0, ymax + 1, tick):
        y = base - (base - top) * t / ymax
        svg.line(left, y, right, y, "grid" if t else "axis")
        svg.text(left - 8, y + 4, str(t), "tick", "end")
    svg.text(left - 8, top - 12, "cases", "tick", "end")
    slot = (right - left) / len(bins)
    thickness = min(24.0, slot - 2)
    for i, count in enumerate(bins):
        svg.vbar(left + i * slot + (slot - thickness) / 2, base, (base - top) * count / ymax, thickness, "--s1")

    def x_of(micro: float) -> float:
        return left + (right - left) * (micro - lo) / (hi - lo)

    for i in range(0, len(bins) + 1, 2):
        svg.text(x_of(lo + i * step), base + 18, f"${(lo + i * step) / 1e6:.3f}", "tick", "middle")
    for key, name in (("median", "median"), ("p99", "p99")):
        x = x_of(summary[key])
        svg.line(x, top - 4, x, base, "axis")
        svg.text(x + 4, top + 6, f"{name} {_usd(summary[key])}", "note")
    return svg.render()


def effort_figure(rows: list[dict[str, Any]]) -> str:
    kept = "medium"
    svg = Svg(
        250,
        "Effort in the pilot: cost and wall-clock",
        "The pilot ran the same 44 cases at three efforts, all decided correctly. "
        + "; ".join(
            f"{r['effort']}: {_usd(r['cost'])}, median case {r['wall_clock_median_ms'] / 1000:.1f} s" for r in rows
        )
        + ". Medium was kept.",
    )
    correct = "/".join(sorted({f"{r['correct']}/{r['cases']}" for r in rows}))
    svg.header(f"The same 44 cases at three efforts, {correct} correct at each; medium kept (highlighted)")
    panels = [
        ("Cost of the 44 cases", "cost", _usd),
        ("Median wall-clock per case", "wall_clock_median_ms", lambda v: f"{v / 1000:.1f} s"),
    ]
    width = (W - 48 - 32) / 2
    for p, (name, key, fmt) in enumerate(panels):
        x0 = 24 + p * (width + 32)
        svg.text(x0, 88, name, "label")
        left, right = x0 + 64, x0 + width - 56
        vmax = max(r[key] for r in rows)
        svg.line(left, 100, left, 100 + 40 * len(rows), "axis")
        for i, r in enumerate(rows):
            y = 108 + 40 * i
            length = (right - left) * r[key] / vmax
            svg.text(left - 8, y + 16, r["effort"], "tick", "end")
            svg.hbar(left, y + 2, length, 20, "--s1" if r["effort"] == kept else "--mute")
            svg.text(left + length + 6, y + 16, fmt(r[key]), "value")
    return svg.render()


def rubric_figure(rows: list[dict[str, Any]]) -> str:
    svg = Svg(
        270,
        "The rubric's three criteria, before and after the skill fixes",
        "The share of cases each criterion passed, on the first recording and on the reported run after two "
        "skills were fixed. "
        + "; ".join(
            f"{r['criterion']}: {r['first'][0]}/{r['first'][1]} then {r['reported'][0]}/{r['reported'][1]}"
            for r in rows
        )
        + ". Only evidence_check_complete is calibrated.",
    )
    svg.header("Pass rate per criterion; only a calibrated criterion is a metric, the others are the grader's verdicts")
    svg.legend(24, 80, [("--before", "first recording"), ("--after", "reported run")])
    left, right = 250, W - 120
    top, row = 104, 48
    for pct in (0, 25, 50, 75, 100):
        x = left + (right - left) * pct / 100
        svg.line(x, top, x, top + row * len(rows), "grid" if pct else "axis")
        svg.text(x, top + row * len(rows) + 16, f"{pct}%", "tick", "middle")
    for i, r in enumerate(rows):
        y = top + row * i + row / 2
        svg.text(24, y - 2, r["criterion"], "label")
        svg.text(24, y + 14, "calibrated" if r["calibrated"] else "not calibrated", "note")
        xb = left + (right - left) * r["first"][0] / r["first"][1]
        xa = left + (right - left) * r["reported"][0] / r["reported"][1]
        svg.line(min(xb, xa), y, max(xb, xa), y, "axis")
        svg.dot(xb, y, "--before")
        svg.dot(xa, y, "--after")
        same = r["first"][0] == r["reported"][0] and r["first"][1] == r["reported"][1]
        label = f"{r['reported'][0]}/{r['reported'][1]}" + (" in both" if same else "")
        if not same:
            svg.text(min(xb, xa) - 10, y + 4, f"{r['first'][0]}/{r['first'][1]}", "tick", "end")
        svg.text(max(xb, xa) + 10, y + 4, label, "value")
    return svg.render()


def load_figure(rows: list[dict[str, Any]]) -> str:
    svg = Svg(
        56 + 40 + 44 * len(rows) + 40,
        "Load test: p99 end to end by replicas and offered rate",
        "The 99th percentile from disputes.opened to disputes.decided, replay adapter, one laptop. "
        + "; ".join(
            f"{r['replicas']} replica(s) at {r['offered_per_second']}/s offered: "
            f"{r['p99_ms'] / 1000:.2f} s, {r['decided_per_second']}/s decided"
            for r in rows
        )
        + ".",
    )
    svg.header("Replay adapter on one laptop: the pipeline's latency, not the model's")
    svg.legend(24, 80, [("--s1", "1 replica"), ("--s2", "3 replicas")])
    left, right, top = 250, W - 100, 100
    vmax = max(r["p99_ms"] for r in rows)
    scale = 5_000 if vmax <= 5_000 else 10_000
    for t in range(0, scale + 1, 1_000):
        x = left + (right - left) * t / scale
        svg.line(x, top, x, top + 44 * len(rows), "grid" if t else "axis")
        svg.text(x, top + 44 * len(rows) + 16, f"{t // 1000} s", "tick", "middle")
    for i, r in enumerate(rows):
        y = top + 44 * i + 10
        label = f"{r['replicas']} replica{'s' if r['replicas'] > 1 else ''}, {r['offered_per_second']}/s offered"
        svg.text(24, y + 10, label, "label")
        svg.text(24, y + 25, f"{r['decided_per_second']}/s decided", "note")
        length = (right - left) * r["p99_ms"] / scale
        svg.hbar(left, y, length, 20, "--s1" if r["replicas"] == 1 else "--s2")
        svg.text(left + length + 6, y + 15, f"{r['p99_ms'] / 1000:.2f} s", "value")
    return svg.render()


def guard_figure(rows: list[dict[str, Any]]) -> str:
    svg = Svg(
        88 + 52 * len(rows) + 12,
        "What the policy guard refused",
        "Decisions the guard refused, out of the decisions it saw. "
        + "; ".join(
            f"{r['source']} ({r['what']}): {r['refused']} of {r['decisions']} refused, "
            f"{r['correct']} correct, {r['passed_wrong']} wrong but passed"
            for r in rows
        )
        + ".",
    )
    svg.header("Live, every decision was correct, so it had nothing to refuse; the wrong ones were written by hand")
    left, right, top = 250, W - 190, 88
    scale = max(r["decisions"] for r in rows if r["source"] == "gate probe")
    for i, r in enumerate(rows):
        y = top + 52 * i + 10
        svg.text(24, y + 10, r["source"], "label")
        svg.text(24, y + 25, r["what"], "note")
        length = (right - left) * min(r["refused"], scale) / scale
        svg.line(left, y - 6, left, y + 26, "axis")
        svg.hbar(left, y, length, 20, "--s1")
        detail = (
            f"{r['refused']} refused; {r['correct']} of {r['decisions']} correct"
            if r["correct"] == r["decisions"]
            else f"{r['refused']} of {r['decisions']} refused, {r['passed_wrong']} passed"
        )
        svg.text(left + length + 6, y + 15, detail, "value")
    return svg.render()


# --- the table views and the outputs ------------------------------------------------------------------------------


def tables(cost: dict, effort: list, rub: list, load: list, guard: list) -> str:
    s = cost["summary"]
    lines = [
        "# Figures",
        "",
        (
            "Generated by `uv run python -m evaltools.figures` (from `evals/`) from committed run files; do not edit. "
            "Each figure's data follows it as a table."
        ),
        "",
        "![Cost per case](cost-per-case.svg)",
        "",
        "| Cases | Total | Median | p90 | p99 | Source |",
        "|---|---|---|---|---|---|",
        f"| {len(cost['costs'])} | {_usd(s['total'])} | {_usd(s['median'])} | {_usd(s['p90'])} | {_usd(s['p99'])} "
        "| `evals/live/recording/` |",
        "",
        "![Effort in the pilot](effort-pilot.svg)",
        "",
        "| Effort | Correct | Cost | Median case wall-clock | Source |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {r['effort']} | {r['correct']}/{r['cases']} | {_usd(r['cost'])} | "
        f"{r['wall_clock_median_ms'] / 1000:.1f} s | `evals/live/pilot/{r['effort']}/summary.json` |"
        for r in effort
    ]
    lines += [
        "",
        "![The rubric's criteria](rubric.svg)",
        "",
        "| Criterion | Calibrated | First recording | Reported run | Source |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| `{r['criterion']}` | {'yes' if r['calibrated'] else 'no'} | {r['first'][0]}/{r['first'][1]} | "
        f"{r['reported'][0]}/{r['reported'][1]} | `evals/rubric/answers/` |"
        for r in rub
    ]
    lines += [
        "",
        "![Load test](load-test.svg)",
        "",
        "| Replicas | Offered | Decided | p99 end to end | Source |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {r['replicas']} | {r['offered_per_second']}/s | {r['decided_per_second']}/s | "
        f"{r['p99_ms'] / 1000:.2f} s | `performance/results/replicas-{r['replicas']}-rate-"
        f"{r['offered_per_second']}.json` |"
        for r in load
    ]
    lines += [
        "",
        "![What the guard refused](guard.svg)",
        "",
        "| Source | Decisions | Correct | Refused by the guard | Wrong but passed | Files |",
        "|---|---|---|---|---|---|",
    ]
    files = {
        "reported run": "`evals/live/recording/summary.json`",
        "counterfactual": "`evals/live/counterfactual/summary.json`",
        "gate probe": "`evals/gateprobe/results.json` (guard probes but the controls)",
    }
    lines += [
        f"| {r['source']} ({r['what']}) | {r['decisions']} | {r['correct']} | {r['refused']} | "
        f"{r['passed_wrong']} | {files[r['source']]} |"
        for r in guard
    ]
    return "\n".join(lines) + "\n"


def outputs(root: Path = ROOT, repo: Path = REPO) -> dict[str, str]:
    cost, effort, rub = cost_data(root), effort_data(root), rubric_data(root)
    load, guard = load_data(repo), guard_data(root)
    return {
        "cost-per-case.svg": cost_figure(cost),
        "effort-pilot.svg": effort_figure(effort),
        "rubric.svg": rubric_figure(rub),
        "load-test.svg": load_figure(load),
        "guard.svg": guard_figure(guard),
        "README.md": tables(cost, effort, rub, load, guard),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when a committed figure is stale")
    args = parser.parse_args(argv)
    stale = []
    for name, text in outputs().items():
        path = OUT / name
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {path.relative_to(REPO) if path.is_relative_to(REPO) else path}")
    if stale:
        print("stale: " + ", ".join(stale) + "; run `uv run python -m evaltools.figures`", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
