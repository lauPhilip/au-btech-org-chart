"""Tests for the colleagues' voices (docs/voices.md) and the lines that remember.

test_dialogue.py is close to 300 lines, so these live here.
"""

from importlib import resources

from org_chart.campaign_content import load_campaign
from org_chart.dialogue_content import load_dialogue
from org_chart.routines import load_site

SPEC = load_campaign()
SITE = load_site()
COLLEAGUES = list(SPEC.content.colleagues)
CONTENT = resources.files("org_chart").joinpath("content")


def test_every_colleague_has_a_full_voice():
    d = load_dialogue()
    for cid in COLLEAGUES:
        lines = d.colleagues[cid]
        assert len(lines["greet"]) >= 5 and len(lines["approach"]) >= 5, cid
        for mood in SITE.moods:
            assert len(lines[mood]) >= 6, (cid, mood)


def test_no_colleague_says_the_same_line_twice():
    d = load_dialogue()
    for cid in COLLEAGUES:
        said = [t for pool in d.colleagues[cid].values() if isinstance(pool, list) for t in pool]
        assert len(said) == len(set(said)), cid


def test_problem_characters_and_heads_have_variety():
    w = load_dialogue().world
    for pid, lines in w["characters"].items():
        assert len(lines["greet"]) >= 5 and len(lines["approach"]) >= 5, pid
        assert len(lines["hint"]) >= 3 and len(lines["taunt"]) >= 3, pid
    for hid, lines in w["heads"].items():
        assert len(lines if isinstance(lines, list) else lines["greet"]) >= 6, hid


def test_relationship_lines_cover_both_sides():
    for key, pair in load_dialogue().relations["pairs"].items():
        a, b = key.split("+")
        assert len(pair["about"][a]) >= 2 and len(pair["about"][b]) >= 2, key
        assert len(pair["overheard"]) >= 2, key


def test_dialogue_files_stay_short():
    for path in CONTENT.iterdir():
        if path.name.startswith("dialogue"):
            assert len(path.read_text("utf-8").splitlines()) <= 300, path.name
