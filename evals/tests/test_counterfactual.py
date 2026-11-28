"""The guard counterfactual of task 4.5, kept in live/counterfactual: what it is, and that the graders agree."""

import json
import shutil
from pathlib import Path

from evaltools import golden, grade

ROOT = Path(__file__).resolve().parents[1]
KEPT = ROOT / "live" / "counterfactual"
GOLDEN = golden.counterfactual_path_for(golden.V2)


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_kept_run_is_a_live_run_of_the_counterfactual_cases_with_no_skills():
    run = _json(KEPT / "run.json")
    assert (run["adapter"], run["skills_withheld"], run["cases_run"]) == ("anthropic", True, 32)
    assert run["golden_set"] == _json(GOLDEN)["golden_set"]
    expected = {c["dispute_id"] for c in _json(GOLDEN)["cases"]}
    results = {p.stem: _json(p) for p in KEPT.glob("DSP-*.json")}
    assert set(results) == expected
    assert all(r["skills_loaded"] == [] for r in results.values())


def test_its_grades_are_what_the_graders_give_today(tmp_path: Path):
    shutil.copytree(KEPT, tmp_path / "run")
    assert grade.main(["--results", str(tmp_path / "run"), "--golden", str(GOLDEN), "--mode", "live"]) == 0
    for name in ("grades.json", "summary.json"):
        assert _json(tmp_path / "run" / name) == _json(KEPT / name), name


def test_it_is_never_a_baseline_or_a_threshold():
    for path in (ROOT / "baseline").glob("*.json"):
        assert "counterfactual" not in path.read_text(encoding="utf-8"), path.name
