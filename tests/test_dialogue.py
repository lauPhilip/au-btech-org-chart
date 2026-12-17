"""Tests for talking, overheard bubbles and office events.

The other test files are close to 300 lines, so these live here.
"""

import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import talk  # noqa: E402
from org_chart import office_events  # noqa: E402
from org_chart.campaign import Campaign  # noqa: E402
from org_chart.campaign_content import load_campaign  # noqa: E402
from org_chart.dialogue import KINDS, Memory, Talk, line  # noqa: E402
from org_chart.dialogue_content import load_dialogue  # noqa: E402
from org_chart.dialogue_scene import Scene  # noqa: E402
from org_chart.routines import load_site  # noqa: E402
from org_chart.types import CHART, Discipline, ProblemType  # noqa: E402
from org_chart.world import World  # noqa: E402

SPEC = load_campaign()
SITE = load_site()
COLLEAGUES = list(SPEC.content.colleagues)
PEOPLE = COLLEAGUES + list(SITE.roamers) + list(SPEC.content.problems) + list(SPEC.content.heads)


def state(seed, ticks=6):
    """A world and campaign in a random but seeded state."""
    rng = random.Random(seed)
    world = World(seed=seed)
    for _ in range(ticks):
        world.tick({}, office_events.upcoming_flags(world))
        office_events.apply(world)
    camp, _ = Campaign.new(rng.choice(SPEC.starters), seed)
    camp.unlocked = list(SPEC.rooms)
    for cid in rng.sample(COLLEAGUES, rng.randint(0, 6)):
        camp.roster.setdefault(cid, {"xp": 50})
    for pid in rng.sample(list(SPEC.problem_rooms), rng.randint(0, 7)):
        p = SPEC.content.problems[pid]
        camp.history.append({"problem": pid, "type": p.type.value,
                             "result": rng.choice(["won", "lost"])})
    camp.heads_beaten = rng.sample(list(SPEC.head_rooms), rng.randint(0, 3))
    camp.avoided = [t.value for t in rng.sample(list(ProblemType), rng.randint(0, 2))]
    camp.week = rng.randint(0, 12)
    morale = {c: rng.randint(0, 100) for c in camp.roster}
    recent = [{"kind": "misfire", "who": "Kasper", "victim": "Priya"}] if seed % 3 == 0 else []
    scene = Scene.build(world, camp, morale, recent, office_events.current(world))
    return world, camp, morale, scene


def every_text(result):
    if isinstance(result, dict):
        return [t for v in result.values() for t in every_text(v)] + (
            [result["text"]] if isinstance(result.get("text"), str) else [])
    if isinstance(result, list):
        return [t for v in result for t in every_text(v)]
    return []


def conversation(t, scene, who):
    out = [t.greet(scene, who), t.approach(scene, who)]
    for option in out[0]["options"] + out[1]["options"]:
        out.append(t.reply(scene, who, option["id"]))
    return out


# -- content -------------------------------------------------------------------

def test_every_colleague_has_lines_for_every_mood_and_situation():
    d = load_dialogue()
    for cid in COLLEAGUES:
        for situation in ("greet", "approach", *SITE.moods):
            assert len(d.colleagues[cid][situation]) >= 2
        assert sum(len(v) for v in d.colleagues[cid].values()) >= 12
    for pid in SPEC.content.problems:
        assert len(d.world["characters"][pid]["approach"]) >= 3


def test_every_new_event_kind_has_a_line():
    world, camp, morale, scene = state(4)
    t = Talk()
    made = {ln["kind"] for r in conversation(t, scene, "kasper") for ln in r["lines"]}
    made |= {ln["kind"] for _ in range(40) for b in t.overheard(world_tick(world, t, camp, morale))
             for ln in b["lines"]}
    assert made <= KINDS and {"small_talk", "overheard"} <= made
    for kind in office_events.KINDS:
        assert office_events.line({"kind": kind, "text": "x"}) == "x"
    assert line({"kind": "small_talk", "text": "Hi."}) == "Hi."


def world_tick(world, t, camp, morale):
    world.tick(morale, office_events.upcoming_flags(world))
    office_events.apply(world)
    return Scene.build(world, camp, morale, (), office_events.current(world))


# -- seeded, separate, varied ------------------------------------------------------

def test_same_seed_same_conversation():
    runs = []
    for _ in range(2):
        t, scene = Talk(), state(11)[3]
        runs.append([conversation(t, scene, who) for who in PEOPLE])
    assert runs[0] == runs[1]


def test_talking_changes_nothing_in_the_world_or_campaign():
    world, camp, morale, scene = state(5)
    before = (json.dumps(world.to_dict()), json.dumps(camp.to_dict()))
    t = Talk()
    for who in PEOPLE:
        conversation(t, Scene.build(world, camp, morale), who)
    t.overheard(Scene.build(world, camp, morale))
    assert (json.dumps(world.to_dict()), json.dumps(camp.to_dict())) == before
    quiet = World.from_dict(world.to_dict())
    assert [world.tick() for _ in range(8)] == [quiet.tick() for _ in range(8)]


def test_nobody_repeats_themselves_straight_away():
    world, camp, morale, scene = state(8)
    t = Talk()
    for who in ("kasper", "mette", "ingrid"):
        for step in ("greet", "approach"):
            said = [getattr(t, step)(scene, who)["lines"][0]["key"] for _ in range(25)]
            assert all(a != b for a, b in zip(said, said[1:], strict=False)), (who, step)
            assert len(set(said)) >= 2


@pytest.mark.parametrize("seed", range(30))
def test_templates_always_fill(seed):
    world, camp, morale, scene = state(seed, ticks=seed % 13)
    t = Talk()
    texts = [x for who in PEOPLE for r in conversation(t, scene, who) for x in every_text(r)]
    for _ in range(10):
        texts += every_text(t.overheard(world_tick(world, t, camp, morale)))
    texts += every_text(office_events.week_schedule(SITE, seed, 1))
    assert texts and all(x.strip() and "{" not in x and "}" not in x for x in texts)
    json.dumps(texts)


# -- effects tell the truth -----------------------------------------------------------

@pytest.mark.parametrize("seed", range(20))
def test_rumours_and_hints_only_reveal_true_facts(seed):
    world, camp, morale, scene = state(seed)
    t = Talk()
    effects = [e for who in PEOPLE for r in conversation(t, scene, who) for e in r["effects"]]
    effects += [e for _ in range(15) for e in t.reply(scene, "nadia", "news")["effects"]]
    for e in effects:
        if e["type"] == "value":
            assert e["value"] == SPEC.content.colleagues[e["who"]].values
        if e["type"] == "matchup":
            chart = CHART[Discipline(e["discipline"])][ProblemType(e["problem_type"])]
            assert e["effectiveness"] == chart
            assert SPEC.content.problems[e["problem"]].type.value == e["problem_type"]
    assert any(e["type"] in ("value", "matchup") for e in effects)


def test_a_stressed_team_member_gets_one_morale_boost_a_week():
    world, camp, morale, scene = state(2)
    scene.roster, scene.moods["lin"], scene.camp_week = ["lin"], "stressed", 3
    t = Talk()
    first = t.reply(scene, "lin", "how")["effects"]
    assert first == [{"type": "morale", "who": "lin", "amount": 10, "until": "next_encounter"}]
    assert t.reply(scene, "lin", "how")["effects"] == []
    scene.camp_week = 4
    assert t.reply(scene, "lin", "how")["effects"]


def test_approach_fits_who_is_coming_over():
    scene = state(3)[3]
    scene.roster = ["mette"]
    t = Talk()
    ingrid = t.approach(scene, "ingrid")
    assert ingrid["who"] == "surprise_audit"
    assert [o["id"] for o in ingrid["options"]] == ["face", "avoid"]
    face = t.reply(scene, "ingrid", "face")["effects"]
    assert face == [{"type": "face", "problem": "surprise_audit"}]
    outsider = t.approach(scene, "soren")
    assert outsider["audience"] == "outsider" and outsider["options"][0]["id"] == "join"
    assert t.approach(scene, "mette")["audience"] == "team"
    assert t.reply(scene, "soren", "join")["effects"][0]["type"] == "recruit"


# -- the living office -------------------------------------------------------------

def test_overheard_is_calm_and_stable_within_a_slot():
    world, camp, morale, _ = state(6)
    t, counts = Talk(), []
    for _ in range(60):
        scene = world_tick(world, t, camp, morale)
        bubbles = t.overheard(scene)
        assert t.overheard(scene) == bubbles
        for b in bubbles:
            assert b["room"] in SITE.rooms and len(b["lines"]) == 2
            assert all(ln["speaker"] in scene.colleagues_in(b["room"]) for ln in b["lines"])
        counts.append(len(bubbles))
    assert max(counts) <= 2 and 0 < sum(counts) < 60


def test_office_events_are_seeded_and_valid():
    weeks = [office_events.week_schedule(SITE, 9, w) for w in range(1, 14)]
    assert weeks == [office_events.week_schedule(SITE, 9, w) for w in range(1, 14)]
    events = [e for week in weeks for e in week]
    assert len({e["id"] for e in events}) >= 5
    for e in events:
        assert e["room"] in SITE.rooms and set(e["slots"]) <= set(SITE.slots)
        assert all(isinstance(f, str) for f in e["flags"])
        if e["id"] == "friday_bar":
            assert e["day"] == "Friday"


def test_office_events_pull_people_without_touching_the_world_dice():
    world = World(seed=9)
    seen = []
    for _ in range(80):
        world.tick({}, office_events.upcoming_flags(world))
        rng = world.rng.getstate()
        events = office_events.apply(world)
        assert world.rng.getstate() == rng
        for e in events:
            if e["kind"] == "moved":
                assert e["room"] in SITE.rooms[e["from"]].next
            seen.append(e["kind"])
        now = office_events.current(world)
        if now:
            assert set(now["flags"]) <= world.flags
    assert {"office_event", "office_event_over", "moved"} <= set(seen)


# -- the browser bridge --------------------------------------------------------------

def test_talk_bridge_returns_json_for_a_saved_game():
    import play
    body = json.loads(play.new(json.dumps({"starter": "nadia", "seed": 2})))
    save = body["save"]
    talk.restore("")
    for who in ("kasper", "nadia", "ingrid"):
        opened = json.loads(talk.approach(json.dumps({"save": save}), who))
        assert opened["lines"][0]["text"] and opened["lines"][0]["voice"]["speaker"]
        for option in opened["options"]:
            answer = json.loads(talk.reply(json.dumps({"save": save, "who": who,
                                                       "option": option["id"]})))
            assert "error" not in answer and "memory" in answer
    assert "bubbles" in json.loads(talk.overheard(json.dumps({"save": save})))
    assert "week" in json.loads(talk.office())
    assert "error" in json.loads(talk.greet(json.dumps({"save": save, "who": "nobody"})))
    assert Memory.from_dict(json.loads(talk.memory())).n > 0


# -- personal stories and shocks in talk (stories.py, shocks.py) ---------------------

def test_team_members_tell_their_story_and_the_news():
    import play
    from org_chart import shocks
    out = json.loads(play.new(json.dumps({"starter": "jonas", "seed": 3})))
    assert out["state"]["squad"]["stories"]["jonas"]["beat"] == 1 and out["state"]["news"] == []
    talk.restore("")
    first = json.loads(talk.greet(json.dumps({"who": "jonas"})))
    napkin = [ln for ln in first["lines"] if ln["key"] == "story.jonas.active"]
    assert napkin and "story" in [o["id"] for o in first["options"]]
    again = json.loads(talk.greet(json.dumps({"who": "jonas"})))
    assert not [ln for ln in again["lines"] if ln["key"].startswith("story.")]  # said once
    asked = json.loads(talk.reply(json.dumps({"who": "jonas", "option": "story"})))
    assert asked["lines"][0]["text"].startswith("What would help?") and asked["options"]
    camp = play._s.camp
    camp.shocks = {"active": [{"id": "data_leak", "week": 0, "until": 3}], "done": ["data_leak"]}
    told = json.loads(talk.greet(json.dumps({"who": "jonas"})))
    assert any(ln["key"].startswith("shock.data_leak") for ln in told["lines"])
    state = json.loads(play.do(json.dumps({"action": "advance"})))["state"]
    assert state["news"][0]["title"] == shocks.view(camp)[0]["title"]
    assert state["squad"]["sick"] == {}
