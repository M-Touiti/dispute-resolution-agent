"""The write-up's numbers (task 4.7): the generated block is current, and the prose states no dollar amount, ratio
or percentage the block does not hold."""

from evaltools import writeup


def test_the_numbers_block_is_the_generators_output():
    text = writeup.WRITEUP.read_text(encoding="utf-8")
    assert writeup.render(text, writeup.block()) == text, "stale: run `uv run python -m evaltools.writeup`"


def test_every_amount_ratio_and_percentage_in_the_prose_is_in_the_block():
    assert writeup.unbacked(writeup.WRITEUP.read_text(encoding="utf-8")) == []


def test_a_number_the_block_does_not_hold_is_reported():
    text = f"It cost $9.04 and $1.23, scored 160/160 and 7/8, rose 7% and 12%.\n\n{writeup.block()}\n"
    assert writeup.unbacked(text) == ["$1.23", "12%", "7/8"]


def test_render_replaces_only_the_block():
    text = f"before\n{writeup.BEGIN}\nold\n{writeup.END}\nafter\n"
    assert writeup.render(text, "NEW") == "before\nNEW\nafter\n"
