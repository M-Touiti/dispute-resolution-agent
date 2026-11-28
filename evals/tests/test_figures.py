"""The write-up's figures (task 4.6): committed files equal the generator's output, and the data they draw is what
the committed run files say."""

import xml.etree.ElementTree as ET

from evaltools import figures


def test_the_committed_figures_are_the_generators_output():
    for name, text in figures.outputs().items():
        path = figures.OUT / name
        assert path.exists(), f"{name} is missing: run `uv run python -m evaltools.figures`"
        assert path.read_text(encoding="utf-8") == text, f"{name} is stale: run `uv run python -m evaltools.figures`"


def test_every_figure_is_well_formed_svg_with_a_title_and_a_description():
    for name, text in figures.outputs().items():
        if not name.endswith(".svg"):
            continue
        root = ET.fromstring(text)
        ns = {"s": "http://www.w3.org/2000/svg"}
        assert root.get("role") == "img", name
        assert root.find("s:title", ns).text, name
        assert root.find("s:desc", ns).text, name
        assert "prefers-color-scheme: dark" in root.find("s:style", ns).text, name


def test_the_figures_draw_the_numbers_of_the_run_files():
    cost = figures.cost_data()
    assert len(cost["costs"]) == 160
    assert sum(cost["costs"]) == cost["summary"]["total"]
    assert [r["correct"] for r in figures.effort_data()] == [44, 44, 44]
    rubric = {r["criterion"]: r for r in figures.rubric_data()}
    assert rubric["evidence_check_complete"]["reported"] == [160, 160]
    assert [r["calibrated"] for r in rubric.values()] == [False, True, False]
    guard = {r["source"]: r for r in figures.guard_data()}
    assert guard["reported run"]["refused"] == guard["counterfactual"]["refused"] == 0
    assert guard["gate probe"]["refused"] + guard["gate probe"]["passed_wrong"] == guard["gate probe"]["decisions"]
    assert [(r["replicas"], r["offered_per_second"]) for r in figures.load_data()] == [
        (1, 5),
        (1, 20),
        (3, 20),
        (3, 30),
    ]


def test_check_reports_a_stale_figure(tmp_path, monkeypatch):
    monkeypatch.setattr(figures, "OUT", tmp_path)
    assert figures.main([]) == 0
    assert figures.main(["--check"]) == 0
    (tmp_path / "guard.svg").write_text("stale", encoding="utf-8")
    assert figures.main(["--check"]) == 1
