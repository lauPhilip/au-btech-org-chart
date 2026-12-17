"""Tests for the walkable map's data and the people who come over on it:
web/floorplan.json against the site's doors, the map's view of the world and
org_chart/approach.py. test_play.py is close to 300 lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402
from org_chart.approach import line as approach_line  # noqa: E402
from org_chart.campaign import Campaign  # noqa: E402


def do(**req):
    return json.loads(play.do(json.dumps(req)))


def new(starter="mette", seed=1):
    return json.loads(play.new(json.dumps({"starter": starter, "seed": seed})))


# -- the walkable map -----------------------------------------------------------

def test_the_floor_plan_has_a_door_for_every_pair_of_next_rooms():
    from org_chart.routines import load_site
    plan = json.loads((Path(__file__).resolve().parents[1] / "web" / "floorplan.json").read_text())
    site = load_site()
    assert set(plan["rooms"]) == set(site.rooms)
    doors = {frozenset(d[:2]) for d in plan["doors"]}
    nexts = {frozenset((a, b)) for a, r in site.rooms.items() for b in r.next}
    assert doors == nexts and len(doors) == len(plan["doors"])
    assert set(plan["problems"]) == set(Campaign.new("jonas")[0].spec.content.problems)


def test_the_map_shows_moods_ids_and_speech_bubbles():
    new()
    rooms = {r["id"]: r for r in do(action="visit", room="open_office")["state"]["map"]}
    people = [p for r in rooms.values() for p in r["people"]]
    assert people and all(p["mood"] in ("focused", "chatty", "busy", "stressed") for p in people)
    assert rooms["meeting_room"]["problem_ids"] == ["surprise_audit"]
    assert rooms["factory_floor"]["head_ids"] == ["plant_manager"]
    said = []
    for room in ["canteen", "reception", "open_office", "canteen", "factory_floor", "canteen"]:
        do(action="visit", room=room)
        said += do(action="advance")["bubbles"]
    assert said and all(b["id"] and b["text"] for b in said)


# -- who comes over, and who goes looking ----------------------------------------

def _walk(rooms, seed=3):
    new(seed=seed)
    out = []
    for room in rooms:  # walk somewhere, then let the office clock run one slot
        do(action="visit", room=room)
        out.append(do(action="advance"))
    return out


def test_heads_never_come_over_and_each_character_comes_once_a_day():
    from org_chart.approach import Approaches, modes
    new()
    camp, world = play._s.camp, play._s.world
    assert not set(modes(camp, world)) & set(camp.spec.content.heads)
    ap = Approaches(moved=True)  # past the quiet start (see the test below)
    world.positions["nadia"] = play._s.here
    first = ap.approach(camp, world, "nadia")[0]
    assert first["mode"] == "recruit" and approach_line(first)
    with pytest.raises(ValueError):
        ap.approach(camp, world, "nadia")  # once a day
    pause = ap.rules.cooldown_slots
    assert 2 <= pause < 4  # someone comes over every few clock slots, not in every one
    for _ in range(pause):
        assert "freja" not in ap.ready(camp, world)  # the pause after a visit
        world.tick()
    assert "freja" in ap.ready(camp, world) and "nadia" not in ap.ready(camp, world)
    for _ in range(5 - pause):
        world.tick()
    assert "nadia" in ap.ready(camp, world)  # a new day


def test_not_now_keeps_a_colleague_away_until_the_wait_is_over():
    from org_chart.approach import modes
    new()
    camp = play._s.camp
    camp.not_now["freja"] = camp.week + 2
    assert "freja" not in modes(camp, play._s.world)
    camp.not_now["freja"] = camp.week
    assert modes(camp, play._s.world)["freja"] == "recruit"


def test_seeking_is_seeded_by_the_walk_and_one_seeker_at_a_time():
    walk = ["open_office", "canteen", "reception", "open_office", "meeting_room",
            "open_office", "reception", "canteen", "factory_floor", "canteen"] * 2
    first = [(o["state"]["approach"], o["news"]) for o in _walk(walk)]
    again = [(o["state"]["approach"], o["news"]) for o in _walk(walk)]
    assert first == again
    seekers = [a["seeker"] for a, _ in first if a["seeker"]]
    assert seekers, "nobody went looking in twenty slots"
    assert all(not s["id"] in play._s.camp.spec.content.heads for s in seekers)


def test_a_seeker_walks_toward_the_player_and_then_comes_over():
    new(seed=5)
    s = play._s
    s.approach.seeker = {"id": "rasmus", "reason": "curious", "room": "factory_floor",
                         "since": 0}
    s.world.positions["rasmus"] = "factory_floor"
    rooms = []
    for _ in range(3):  # the player stands still; the seeker walks a room a slot
        state = do(action="advance")["state"]
        rooms.append(s.world.where("rasmus"))
        if rooms[-1] == "reception":
            break
    assert rooms[-1] == "reception" and rooms[0] == "open_office"
    assert "rasmus" in state["approach"]["ready"]
    out = do(action="approach", who="rasmus")
    assert out["approach"]["event"]["reason"] == "curious" and out["approach"]["line"]
    assert out["state"]["approach"]["seeker"] is None
    assert do(action="approach", who="kasper")["error"]


def test_every_approach_event_has_a_line():
    from org_chart.approach import KINDS, load_rules
    rules = load_rules()
    for mode in ("recruit", "recruited", "challenge"):
        assert approach_line({"kind": "approached", "who": "Lin", "mode": mode})
    for reason in rules.reasons:
        assert approach_line({"kind": "seeking", "who": "Lin", "reason": reason})
    assert approach_line({"kind": "gave_up", "who": "Lin"})
    assert KINDS == {"approached", "seeking", "gave_up"}


def test_a_new_quarter_starts_quietly_until_a_slot_passes_or_the_player_walks():
    state = new()["state"]
    here = state["here"]
    assert play._s.approach.rules.first_quiet_slots >= 1
    assert state["approach"]["ready"] == []  # nobody comes over on the very first step
    assert do(action="visit", room=here)["state"]["approach"]["ready"] == []  # standing still is not walking
    other = "open_office"
    ready = do(action="visit", room=other)["state"]["approach"]["ready"]
    assert ready and play._s.approach.moved
    saved = do(action="visit", room=here)["save"]
    assert saved["approach"]["moved"] is True
    new()
    assert do(action="advance")["state"]["approach"]["ready"]  # or a slot has passed


def test_the_room_panel_says_you_arrived_only_when_you_walk_in():
    state = new()["state"]
    assert any(t.startswith("You are now") for t in state["room"]["lines"])
    for _ in range(3):
        lines = do(action="advance")["state"]["room"]["lines"]
        assert lines and not any(t.startswith("You are now") for t in lines)
    lines = do(action="visit", room="open_office")["state"]["room"]["lines"]
    assert lines[0].startswith("You are now")


def test_the_arrival_line_always_names_the_room_you_are_in():
    """A save whose room moved without a walk (a reload, a crafted save, being
    sent back after an encounter) must not keep the old room's arrival line."""
    saved = new()["save"]
    assert saved["here"] == "reception"
    saved["here"] = "open_office"
    state = json.loads(play.load(json.dumps(saved)))["state"]
    assert state["room"]["name"] == "Open office"
    assert not any("reception" in t for t in state["room"]["lines"])
    lines = do(action="visit", room="reception")["state"]["room"]["lines"]
    assert lines[0] == "You are now at reception."
    play._s.here = "open_office"  # moved by anything but a walk
    lines = json.loads(play._reply(play._s))["state"]["room"]["lines"]
    assert lines and not any(t.startswith("You are now") for t in lines)


def test_someone_you_walked_up_to_does_not_come_over_again_that_day():
    new()
    play._s.approach.moved = True
    play._s.world.positions["nadia"] = play._s.here
    assert "nadia" in do(action="squad", ids=["mette"])["state"]["approach"]["ready"]
    out = do(action="approach", who="nadia", met=True)
    assert "nadia" not in out["state"]["approach"]["ready"]
    assert do(action="approach", who="nadia")["error"]


def test_conversation_effects_reach_the_session_and_the_next_encounter():
    new()
    s = play._s
    out = do(action="effects", effects=[
        {"type": "matchup", "discipline": "compliance", "problem_type": "audit", "effectiveness": 2.0},
        {"type": "matchup", "discipline": "sales", "problem_type": "audit", "effectiveness": 2.0},
        {"type": "value", "who": "freja", "value": "growth"},
        {"type": "morale", "who": "mette", "amount": 10}])
    assert s.notebook.get("compliance|audit") == 2.0 and "sales|audit" not in s.notebook
    assert len(out["notes"]) == 3 and s.extras.boosts == {"mette": 10}
    s.camp.fatigue["mette"] = 3
    do(action="effects", effects=[{"type": "morale", "who": "mette", "amount": 10}])
    assert s.camp.fatigue["mette"] < 3 and s.extras.boosts == {"mette": 20}
    s.world.positions["freja"] = s.here
    known = {p["id"]: p["known"] for p in do(action="visit", room="reception")["state"]["room"]["people"]}
    assert known.get("freja") in (None, "growth")
    do(action="face", problem="surprise_audit")
    assert s.extras.boosts == {}
    saved = json.loads(play.load(json.dumps(out["save"])))
    assert not saved.get("error") and play._s.extras.values == {"freja": "growth"}


def test_office_events_show_up_in_the_news():
    from org_chart import office_events
    new(seed=2)
    news, announced = [], []
    for room in ["open_office", "reception"] * 10:
        do(action="visit", room=room)
        news += do(action="advance")["news"]
        now = office_events.current(play._s.world)
        if now:
            announced.append(now)
    assert announced, "no office event in two and a half days"
    assert all(isinstance(n, str) and n for n in news)
    assert any(e["start"] in news for e in announced)


# -- the guided first encounter (web/intro.py) ------------------------------------

def _intro(name, **req):
    import intro
    return json.loads(getattr(intro, name)(json.dumps(req)))


@pytest.mark.parametrize("starter", ["mette", "jonas", "amira", "nadia"])
def test_the_introduction_reads_well_for_every_starter(starter):
    new(starter)
    s = _intro("script")
    assert s["guide"]["id"] == "mette" and s["room"] == "meeting_room" and not s["seen"]
    assert all(t and "{" not in t for t in s["steps"].values())
    picked_mette = "picked me" in s["steps"]["starter"]
    assert picked_mette == (starter == "mette")


@pytest.mark.parametrize("starter", ["mette", "amira"])
def test_the_practice_round_never_counts_against_the_quarter(starter):
    before = new(starter)["state"]
    start = _intro("start")
    assert start["known"]["compliance|audit"] == 2 and start["state"]["squad"][0]["id"] == "mette"
    assert start["state"]["problem"]["scepticism"] < 480
    out = {}
    for _ in range(30):
        move = next(m["id"] for m in out.get("turn", start)["state"]["moves"]
                    if m["available"] and m["id"] != "coffee_break")
        out = _intro("act", move=move)
        if out["result"]:
            break
    assert out["result"] == "won"
    camp = play._s.camp
    assert camp.week == 0 and not camp.history and not camp.pending and not camp.fatigue
    assert camp.readiness == before["header"]["readiness"]["value"]
    assert play._s.notebook["compliance|audit"] == 2  # what was seen is still learned
    assert _intro("act", move="audit_trail")["error"]
    done = _intro("finish", how="done")
    assert done["save"]["extras"]["intro"] == "done"
    state = json.loads(play.load(json.dumps(done["save"])))["state"]
    assert state["header"]["week"] == 1 and _intro("script")["seen"] == "done"


def test_the_practice_round_waits_for_a_real_encounter_and_can_be_skipped():
    new()
    do(action="visit", room="open_office")
    do(action="visit", room="meeting_room")
    do(action="face", problem="surprise_audit")
    assert _intro("start")["error"]
    assert _intro("finish", how="skipped")["save"]["extras"]["intro"] == "skipped"
    assert play._s.camp.pending and _intro("finish", how="later")["error"]
