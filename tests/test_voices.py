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


# -- lines that remember (dialogue_memory.py) ---------------------------------------

import random  # noqa: E402
import string  # noqa: E402

import pytest  # noqa: E402
from test_dialogue import every_text, state  # noqa: E402

from org_chart import dialogue_memory as dm  # noqa: E402
from org_chart.dialogue import Talk  # noqa: E402
from org_chart.dialogue_scene import name_of  # noqa: E402

WORDS = load_dialogue().words
# The slots a condition's own values fill; every other slot is the usual scene.
OWN = {"fight_won": {"problem"}, "fight_lost": {"problem"}, "misfired": {"problem"},
       "strong_hit": {"problem"}, "fainted": {"problem"}, "head_won": {"head"},
       "head_lost": {"head"}, "benched": {"weeks"}, "shock_off_sick": {"who"}}
LOOSE = {"me", "other", "room", "where", "day", "slot"}


def remembered(scene, cid, *, mode="problem", pid="surprise_audit", result="won", week=3,
               **extra):
    """Put ``cid`` on the team with one encounter behind them."""
    scene.roster = list(dict.fromkeys([*scene.roster, cid]))
    scene.camp_week = week
    scene.encounters = [{"mode": mode, "id": pid, "week": week, "result": result,
                         "squad": [cid], **extra}]
    return scene


def names(scene, cid):
    return dm.holds(scene, cid, WORDS, name_of)


def test_memory_conditions_hold_when_they_should():
    scene = remembered(state(1)[3], "kasper", misfired=["kasper"], landed=["kasper"])
    held = names(scene, "kasper")
    assert {"fight_won", "misfired", "strong_hit"} <= held and "fight_lost" not in held
    scene = remembered(state(1)[3], "jonas", mode="head", pid="cto", result="lost")
    assert "head_lost" in names(scene, "jonas")
    scene.camp_week = 9  # long ago now, and he has sat on the bench since
    fact = next(f for f in dm.facts(scene, "jonas", WORDS, name_of) if f.name == "benched")
    assert fact.values == {"weeks": "six"} and "head_lost" not in names(scene, "jonas")
    scene.fatigue, scene.joined = {"jonas": 3}, {"jonas": 8}
    assert {"exhausted", "new_recruit"} <= names(scene, "jonas")
    scene.shocks = [{"id": "off_sick", "who": "priya", "week": 8, "until": 10}]
    sick = next(f for f in dm.facts(scene, "jonas", WORDS, name_of) if f.name == "shock_off_sick")
    assert sick.values == {"who": "Priya"} and "shock_off_sick" not in names(scene, "priya")
    for week, season in ((2, "season_snow"), (7, "season_rain"), (12, "season_spring")):
        scene.week = week
        assert season in names(scene, "jonas")


def test_colleagues_bring_up_what_happened_to_them():
    t, said = Talk(), []
    scene = remembered(state(2)[3], "rasmus", pid="late_granulate")
    for _ in range(10):
        said += [ln["key"] for ln in t.greet(scene, "rasmus")["lines"]]
    assert any("fight_won" in k for k in said)
    assert sum(".fight_won" in k for k in said) <= 2  # told at most twice
    scene.camp_week, t = 6, Talk()
    text = " ".join(ln["text"] for _ in range(10) for ln in t.greet(scene, "rasmus")["lines"])
    assert "hree weeks" in text  # three weeks since the encounter in week three


def test_heads_and_problems_remember_the_player():
    t, scene = Talk(), state(3)[3]
    scene.heads_beaten = ["cto"]
    lines = load_dialogue().world["heads_won_over"]["cto"]
    assert all(t.greet(scene, "cto")["lines"][0]["text"] in lines for _ in range(5))
    scene.history = [{"problem": "legacy_erp", "type": "tech_debt", "result": "lost"}]
    keys = [t.approach(scene, "legacy_erp")["lines"][0]["key"] for _ in range(12)]
    assert any(".again." in k for k in keys)


def test_memory_lines_use_only_slots_their_condition_fills():
    d = load_dialogue()
    pools = [d.memory["anyone"]] + [c.get("remember", {}) for c in d.colleagues.values()]
    for pool in pools:
        for cond, lines in pool.items():
            for line in lines:
                text = line if isinstance(line, str) else line["text"]
                used = {n for _, n, _, _ in string.Formatter().parse(text) if n}
                assert used <= OWN.get(cond, set()) | LOOSE, (cond, text)


def test_every_colleague_remembers_their_last_fight_and_the_bench():
    for cid, lines in load_dialogue().colleagues.items():
        for cond in ("fight_won", "fight_lost", "benched", "new_recruit"):
            assert len(lines["remember"].get(cond, ())) >= 2, (cid, cond)


def busy_state(seed):
    """A random state with encounters, tiredness, stories and a shock behind it."""
    world, camp, morale, scene = state(seed, ticks=seed % 17)
    rng = random.Random(f"busy:{seed}")
    picks = rng.sample(COLLEAGUES, 4)
    scene.roster = list(dict.fromkeys(scene.roster + picks))
    for i in range(rng.randint(1, 4)):
        mode = rng.choice(["problem", "head"])
        key = rng.choice(list(SPEC.head_rooms if mode == "head" else SPEC.problem_rooms))
        squad = rng.sample(scene.roster, min(3, len(scene.roster)))
        scene.encounters.append({"mode": mode, "id": key, "week": i + 1, "squad": squad,
                                 "result": rng.choice(["won", "lost"]), "misfired": squad[:1],
                                 "landed": squad[1:2], "fainted": squad[2:]})
    scene.camp_week = rng.randint(1, 12)
    scene.fatigue = {c: rng.randint(0, 4) for c in scene.roster}
    scene.stories = {c: rng.choice(["active", "progress", "done"]) for c in scene.roster}
    scene.joined = {c: rng.randint(0, scene.camp_week) for c in picks}
    shock = rng.choice(["customer_cancels", "machine_breaks", "off_sick", "data_leak"])
    scene.shocks = [{"id": shock, "who": rng.choice(scene.roster), "week": 1, "until": 9}]
    scene.readiness = rng.randint(10, 95)
    return scene


@pytest.mark.parametrize("seed", range(25))
def test_memory_templates_always_fill(seed):
    scene, t = busy_state(seed), Talk()
    texts = []
    for cid in COLLEAGUES:
        for _ in range(3):
            texts += every_text(t.greet(scene, cid)) + every_text(t.approach(scene, cid))
    assert texts and all(x.strip() and "{" not in x and "}" not in x for x in texts)


def test_memory_lines_are_seeded():
    runs = [[Talk().greet(busy_state(4), c)["lines"] for c in COLLEAGUES] for _ in range(2)]
    assert runs[0] == runs[1]


def test_a_line_that_needs_conditions_waits_for_them():
    from org_chart.dialogue import _entries
    lines = ["plain", {"text": "tired winner", "needs": ["fight_won", "tired"]}]
    assert [t for _, t in _entries("x", lines, {"fight_won"})] == ["plain"]
    assert [t for _, t in _entries("x", lines, {"fight_won", "tired"})] == lines[:1] + ["tired winner"]
