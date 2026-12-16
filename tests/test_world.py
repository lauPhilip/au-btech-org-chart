"""Tests for the roaming world: the site map, routines, drives and saving.

Kept apart from test_core.py, which would pass 300 lines with these added.
"""

import json
from dataclasses import replace

import pytest

from org_chart.routines import distances, load_site, parse, path, validate
from org_chart.world import World
from org_chart.world_lines import KINDS, line, lines

SITE = load_site()
ROOMS = {"reception", "open_office", "sales_floor", "factory_floor", "finance_office",
         "server_room", "data_corner", "meeting_room", "boardroom"}


def run(world, ticks, morale=None, flags=()):
    events = []
    for _ in range(ticks):
        events += world.tick(morale, flags)
    return events


def share(world, ticks, test, morale=None, flags=()):
    """How often ``test(world)`` holds after a tick."""
    hits = 0
    for _ in range(ticks):
        world.tick(morale, flags)
        hits += bool(test(world))
    return hits / ticks


def without_drives(cid):
    routines = dict(SITE.routines)
    routines[cid] = replace(routines[cid], drives=())
    return replace(SITE, routines=routines)


# -- the site ------------------------------------------------------------------

def test_site_has_the_shared_room_ids():
    assert ROOMS <= set(SITE.rooms)
    assert SITE.rooms["open_office"].scene_at("evening") == "art/scenes/office-night.jpg"
    assert SITE.rooms["sales_floor"].scene == "art/scenes/trade-fair.jpg"


def test_every_colleague_has_a_routine():
    from org_chart import load
    assert set(SITE.routines) == set(load().colleagues)


def test_map_is_connected_and_two_way():
    assert set(distances(SITE, "reception")) == set(SITE.rooms)
    broken = dict(SITE.rooms)
    broken["boardroom"] = replace(broken["boardroom"], next=("meeting_room",))
    with pytest.raises(ValueError):
        validate(replace(SITE, rooms=broken))


def test_paths_go_around_avoided_rooms():
    walk = path(SITE, "sales_floor", "boardroom", avoid={"meeting_room"})
    assert "meeting_room" not in walk and walk[-1] == "boardroom"


def test_bad_site_data_is_refused():
    import yaml
    from importlib import resources
    raw = yaml.safe_load(resources.files("org_chart").joinpath(
        "content", "site.yaml").read_text("utf-8"))
    raw["colleagues"]["freja"]["routine"]["midday"] = "meeting_room"
    with pytest.raises(ValueError):
        parse(raw)


# -- the engine ----------------------------------------------------------------

def test_same_seed_same_day():
    assert run(World(seed=4), 40) == run(World(seed=4), 40)
    assert run(World(seed=4), 40) != run(World(seed=5), 40)


def test_clock_moves_through_slots_days_and_weeks():
    w = World(seed=1)
    assert w.time == {"week": 1, "day": "Monday", "slot": "morning"}
    run(w, 4 * 5)
    assert w.time == {"week": 2, "day": "Monday", "slot": "morning"}


def test_movement_follows_the_doors():
    w = World(seed=2)
    for _ in range(300):
        before = dict(w.positions)
        w.tick({"jonas": 10}, ["backlog", "visitors"])
        for cid, room in w.positions.items():
            assert distances(SITE, before[cid])[room] <= SITE.stride
    for e in run(w, 50):
        if e["kind"] == "moved" and e["id"] in SITE.routines:
            assert e["room"] != e["from"]


def test_kasper_lingers_in_server_room_and_data_corner():
    rate = share(World(seed=3), 400,
                 lambda w: w.where("kasper") in {"server_room", "data_corner"})
    assert rate > 0.75


def test_freja_never_enters_the_meeting_room():
    assert share(World(seed=3), 600, lambda w: w.where("freja") == "meeting_room") == 0


def test_nadia_drifts_toward_the_lowest_morale():
    def with_jonas(w):
        return w.where("nadia") == w.where("jonas")
    low = {"jonas": 20, "freja": 90, "mette": 95}
    driven = share(World(seed=6), 400, with_jonas, morale=low)
    calm = share(World(seed=6), 400, with_jonas)
    assert driven > calm + 0.2


def test_mette_shadows_unsupervised_data_and_ai():
    def beside_ai(w):
        return w.where("mette") in {w.where("kasper"), w.where("priya")}
    driven = share(World(seed=7), 400, beside_ai)
    calm = share(World(without_drives("mette"), seed=7), 400, beside_ai)
    assert driven > calm + 0.2


@pytest.mark.parametrize("cid, flag, rooms", [
    ("rasmus", "backlog", {"factory_floor"}),
    ("soren", "budget_meeting", {"finance_office"}),
    ("amira", "visitors", {"reception", "sales_floor"}),
    ("mikkel", "visitors", {"reception", "sales_floor"}),
])
def test_flags_pull_colleagues_to_their_rooms(cid, flag, rooms):
    def there(w):
        return w.where(cid) in rooms
    flagged = share(World(seed=8), 400, there, flags=[flag])
    calm = share(World(without_drives(cid), seed=8), 400, there, flags=[flag])
    assert flagged > calm + 0.15


def test_ingrid_comes_in_audit_weeks_only():
    w = World(seed=9)
    assert share(w, 200, lambda w: w.where("ingrid")) == 0
    run(w, 3)  # to the next morning
    w.tick(flags=["audit_week"])
    assert w.where("ingrid") == "meeting_room"
    assert w.encounter("meeting_room")["problem"] == "surprise_audit"


def test_rival_rep_visits_reception_now_and_then():
    rate = share(World(seed=10), 800, lambda w: w.where("rival_rep") == "reception")
    assert 0.05 < rate < 0.4


def test_low_morale_makes_people_stressed():
    def stressed(w):
        return w.moods["jonas"] == "stressed"
    assert share(World(seed=11), 300, stressed, morale={"jonas": 10}) > \
        share(World(seed=11), 300, stressed) + 0.3


# -- encounters ----------------------------------------------------------------

def test_encounter_lists_people_and_their_mood():
    w = World(seed=12)
    w.positions["mikkel"], w.moods["mikkel"] = "canteen", "chatty"
    w.positions["jonas"], w.moods["jonas"] = "canteen", "busy"
    found = w.encounter("canteen")
    bonus = {p["id"]: p["recruit_bonus"] for p in found["people"]}
    assert bonus["mikkel"] > 0 > bonus["jonas"]
    assert found["problem"] is None and found["scene"] == ""


def test_empty_room_and_problem_room():
    w = World(seed=13)
    for cid in w.positions:
        w.positions[cid] = "canteen"
    assert [e["kind"] for e in w.encounter("boardroom")["events"]] == \
        ["walked_in", "empty_room"]
    w.roamers["rival_rep"] = "reception"
    found = w.encounter("reception")
    assert found["problem"] == "rival_pitch" and found["roamer"] == "rival_rep"


def test_encounter_reads_without_rolling_dice():
    w = World(seed=14)
    run(w, 5)
    state = w.to_dict()
    for room in SITE.rooms:
        w.encounter(room)
    assert w.to_dict() == state


# -- saving and lines ----------------------------------------------------------

def test_save_and_load_carries_on_the_same_way():
    w = World(seed=15)
    run(w, 13, {"jonas": 20}, ["visitors"])
    saved = json.loads(json.dumps(w.to_dict()))
    copy = World.from_dict(saved)
    assert copy.to_dict() == w.to_dict()
    assert run(copy, 30, {"jonas": 20}) == run(w, 30, {"jonas": 20})


def test_every_world_event_has_a_line():
    w = World(seed=16)
    events = run(w, 200, {"jonas": 10, "lin": 30},
                 ["backlog", "visitors", "budget_meeting", "audit_week"])
    for room in SITE.rooms:  # a morning in audit week: Ingrid is in
        events += w.encounter(room)["events"]
    events += run(w, 200)
    assert {e["kind"] for e in events} == KINDS
    assert all(line(e) for e in events), [e for e in events if not line(e)]
    assert len(lines(events)) == len(events)


def test_doors_match_the_site_illustration():
    drawn = {("reception", "open_office"), ("open_office", "finance_office"),
             ("open_office", "factory_floor"), ("factory_floor", "server_room"),
             ("factory_floor", "canteen"), ("server_room", "boardroom"),
             ("canteen", "boardroom")}
    shown = {r for pair in drawn for r in pair}
    doors = {tuple(sorted((a, b))) for a in shown for b in SITE.rooms[a].next if b in shown}
    assert doors == {tuple(sorted(d)) for d in drawn}


def test_open_rooms_connect_without_crossing_locked_ones():
    from org_chart.campaign_content import load_campaign
    camp = load_campaign()
    gates = ["start", "plant_manager", "cto", "sales_director"]
    for i in range(len(gates)):
        locked = {r.id for r in camp.rooms.values() if r.opens not in gates[: i + 1]}
        open_rooms = set(SITE.rooms) - locked
        assert set(distances(SITE, "reception", avoid=locked)) == open_rooms, gates[i]


def test_colleagues_live_where_the_campaign_looks_for_them():
    from org_chart.campaign_content import load_campaign
    rooms = load_campaign().colleague_rooms
    assert {cid: r.home for cid, r in SITE.routines.items()} == rooms
    for cid, routine in SITE.routines.items():
        assert rooms[cid] in routine.plan.values(), cid
