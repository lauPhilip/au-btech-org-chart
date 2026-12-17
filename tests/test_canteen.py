"""Tests for the canteen: lunch at the tables, the coffee machine, table
football, the Friday bar, birthday cake and the noticeboard
(org_chart/canteen.py, canteen_social.py, canteen_battle.py). test_team.py is
close to 300 lines, so these live here."""

import pytest

from org_chart import breaks, canteen, office_events, trust
from org_chart import canteen_social as social
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line
from org_chart.types import CHART
from org_chart.world import World


def setup(*ids, starter="jonas", seed=3, slot=1):
    camp, _ = Campaign.new(starter, seed=seed)
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(5)}
    camp.squad = [starter, *ids][:4]
    world = World(seed=seed)
    world.slot = slot
    return camp, world


def at(world, room, *ids):
    for cid in ids:
        world.positions[cid] = room


def said(e):
    return breaks.line(e) if e["kind"] == "break" else line(e)


def lined(events):
    assert events and all(said(e) for e in events), [e for e in events if not said(e)]
    return events


# -- lunch at the tables ---------------------------------------------------------------

def test_tables_seat_everyone_once_keep_the_last_table_free_and_are_seeded():
    camp, world = setup("soren", "lin", "kasper")
    for seed in range(12):
        camp.seed = seed
        tables = canteen.tables(camp, world)
        seated = [c for t in tables for c in t["people"]]
        assert sorted(seated) == sorted(canteen.goers(camp, world))
        assert len(tables) == 4 and not tables[-1]["people"]
        assert all(len(t["people"]) <= canteen.rules()["lunch"]["seats"] for t in tables)
        assert tables == canteen.tables(camp, world)  # asking twice gives the same tables
    assert set(canteen.present(world)) <= set(canteen.goers(camp, world))


def test_sitting_at_a_table_keeps_the_restore_and_builds_trust():
    camp, world = setup("soren", "lin")
    at(world, "canteen", "soren", "mikkel")
    camp.fatigue["jonas"] = 3
    tables = canteen.tables(camp, world)
    table = next(t for t in tables if t["people"])
    taken = breaks.Taken()
    events, boosts, slots = canteen.sit(camp, world, "canteen", taken, table["id"])
    lined(events)
    assert camp.fatigue["jonas"] < 3 and boosts and slots == 1  # the old lunch, unchanged
    talk = next(e for e in events if e["kind"] == "lunch_table")
    assert talk["speaker"] in table["people"] and talk["text"] in canteen.voices()[talk["speaker"]]["table"]
    ups = [e for e in events if e["kind"] == "trust_up"]
    assert len(ups) == len(table["people"])
    assert all(trust.level(camp, c) == trust.start(c) + canteen.rules()["lunch"]["trust"] for c in table["people"])
    with pytest.raises(ValueError):
        canteen.sit(camp, world, "canteen", taken, table["id"])  # once a day
    alone = canteen.sit(camp, world, "canteen", breaks.Taken(), 3)[0]
    assert any(e["kind"] == "lunch_alone" for e in alone)


def test_friction_at_one_table_eases_or_sharpens_the_next_encounter(monkeypatch):
    camp, world = setup("soren", "lin", "rasmus")
    camp.squad = ["jonas", "soren", "lin"]
    at(world, "canteen", "soren", "lin", "rasmus", "amira")
    rules = canteen.rules()
    monkeypatch.setitem(rules["friction"], "together", 1.0)
    seen = set()
    for seed in range(30):
        camp.seed = seed
        canteen.state(camp).clear()
        table = next(t for t in canteen.tables(camp, world) if "soren" in t["people"])
        assert "lin" in table["people"]
        events = canteen.sit(camp, world, "canteen", breaks.Taken(), table["id"])[0]
        how = canteen.state(camp)["pairs"]["model_wars"]["how"]
        seen.add(how)
        assert any(e["kind"] == ("pair_eased" if how == "eased" else "pair_strained") for e in events)
    assert seen == {"eased", "worse"}
    # An eased pair starts with half the friction; the flag is used up.
    canteen.state(camp)["pairs"] = {"model_wars": {"how": "eased", "week": camp.week}}
    camp.stats["trust"] = {}  # thirty lunches make them Loyal, and Loyal starts higher (trust_effects.py)
    battle = camp.face("crunch_week")
    soft = next(e for e in battle.opening if e["kind"] == "pair_softened")
    assert line(soft) and battle.squad[1].morale == 95 and battle.squad[2].morale == 95
    pair = next(b.pair for b in battle.bonds if b.pair.id == "model_wars")
    assert pair.effects["start_morale"] == -5 and not canteen.state(camp)["pairs"]
    # The scaled pair survives a save in the middle of the encounter.
    again = Campaign.from_dict(camp.to_dict())
    pair = next(b.pair for b in again.pending["battle"].bonds if b.pair.id == "model_wars")
    assert pair.effects["start_morale"] == -5


def test_a_strained_pair_starts_worse_and_an_old_flag_expires():
    camp, _ = setup("soren", "lin")
    camp.squad = ["jonas", "soren", "lin"]
    canteen.state(camp)["pairs"] = {"model_wars": {"how": "worse", "week": camp.week}}
    battle = camp.face("crunch_week")
    assert battle.squad[1].morale == 85 and any(e["kind"] == "pair_sharpened" for e in battle.opening)
    camp2, _ = setup("soren", "lin")
    camp2.squad = ["jonas", "soren", "lin"]
    canteen.state(camp2)["pairs"] = {"model_wars": {"how": "eased", "week": -5}}
    assert camp2.face("crunch_week").squad[1].morale == 90 and not canteen.state(camp2)["pairs"]


# -- the coffee machine -----------------------------------------------------------------

def broken_machine(monkeypatch, world):
    event = {"id": "coffee_machine", "name": "The coffee machine is broken", "room": "canteen"}
    monkeypatch.setattr(office_events, "current", lambda w: event)


def test_a_broken_machine_is_fixed_by_engineering_or_left_for_a_grumpy_week(monkeypatch):
    camp, world = setup("freja", starter="mette")
    at(world, "factory_floor", "freja", "jonas")
    assert not canteen.coffee_view(camp, world, "canteen")["broken"]
    broken_machine(monkeypatch, world)
    view = canteen.coffee_view(camp, world, "canteen")
    assert view["broken"] and view["fixers"] == ["freja"] and view["call"] == []  # Freja is in the squad
    camp.squad = ["mette"]
    view = canteen.coffee_view(camp, world, "canteen")
    assert view["fixers"] == [] and view["call"] == ["freja"]
    events, slots = canteen.coffee(camp, world, "canteen", "fix", "freja")
    lined(events)
    assert world.positions["freja"] == "canteen" and slots == 1  # she walked over
    assert camp.training["boosts"]["mette"] == canteen.rules()["coffee"]["fix"]["morale"]
    assert not canteen.broken(camp, world) and breaks._flat(world)  # fixed for today
    # Leaving it: the squad starts this week's encounter grumpy, once.
    camp2, world2 = setup(starter="mette")
    lined(canteen.coffee(camp2, world2, "canteen", "leave")[0])
    battle = camp2.face("crunch_week")
    assert battle.squad[0].morale == 96 and any(e["kind"] == "coffee_grumpy" for e in battle.opening)
    assert canteen.state(camp2)["grumpy"] == -1


def test_nobody_to_fix_it_and_a_coffee_once_a_slot(monkeypatch):
    camp, world = setup(starter="mette")
    at(world, "open_office", "jonas", "freja")
    assert canteen.coffee(camp, world, "canteen", "grab")[0][0]["kind"] == "coffee_grabbed"
    with pytest.raises(ValueError):
        canteen.coffee(camp, world, "canteen", "grab")
    world.slot += 1
    assert canteen.coffee(camp, world, "canteen", "grab")[0]
    broken_machine(monkeypatch, world)
    assert canteen.coffee_view(camp, world, "canteen")["why"] == canteen.rules()["why"]["broken_none"]
    with pytest.raises(ValueError):
        canteen.coffee(camp, world, "canteen", "fix", "jonas")
    with pytest.raises(ValueError):
        canteen.coffee(camp, world, "reception", "leave")


# -- table football ----------------------------------------------------------------------

def test_table_football_builds_trust_once_a_day_and_eases_a_friction_pair():
    camp, world = setup("soren", "lin")
    at(world, "canteen", "soren", "lin")
    view = social.football_view(camp, world, "canteen")
    assert not view["why"] and {"soren", "lin"} <= set(view["people"])
    events, slots = social.football(camp, world, "canteen", "soren", 9, rival="lin")
    lined(events)
    assert slots == 1 and events[0]["score"] == 3
    assert canteen.state(camp)["pairs"]["model_wars"]["how"] == "eased"
    assert trust.level(camp, "soren") == trust.start("soren") + canteen.rules()["football"]["trust"] + 3
    assert social.football_view(camp, world, "canteen")["why"] == canteen.rules()["why"]["football_day"]
    with pytest.raises(ValueError):
        social.football(camp, world, "canteen", "soren", 1)
    world.slot = 0
    world.day += 1
    at(world, "reception", *world.site.routines)
    assert social.football_view(camp, world, "canteen")["why"] == canteen.rules()["why"]["football_nobody"]


# -- the Friday bar ----------------------------------------------------------------------

def friday_evening(world):
    world.day, world.slot = len(world.site.days) - 1, len(world.site.slots) - 1


def test_the_friday_bar_tells_the_week_hints_at_unhappiness_and_takes_one_drink():
    camp, world = setup("soren", "lin", "amira")
    assert social.friday_why(camp, world, "canteen") == canteen.rules()["why"]["friday_not"]
    friday_evening(world)
    trust.change(camp, "soren", -20, "you benched him all month")  # Wary: he hints he is unhappy
    scene, events = social.friday(camp, world, "canteen")
    lined(events)
    ids = [p["id"] for p in scene["people"]]
    assert 2 <= len(ids) <= 4 and set(ids) <= set(camp.roster)
    hints = [e for e in events if e["kind"] == "unhappy_hint"]
    assert [h["who"] for h in hints] == ["soren"] and hints[0]["text"] == canteen.voices()["soren"]["unhappy"]
    assert scene == social.friday(camp, world, "canteen")[0]
    camp.stats["notice"] = {"soren": camp.week}  # thinking of leaving: the scene points at the conversation
    told = {p["id"]: p["note"] for p in social.friday(camp, world, "canteen")[0]["people"]}
    assert "Søren" in told["soren"] and not told["lin"]
    assert [e["leaving"] for e in social.friday(camp, world, "canteen")[1] if e["kind"] == "unhappy_hint"] == [True]
    before = trust.level(camp, ids[0])
    lined(social.drink(camp, world, "canteen", ids[0]))
    assert trust.level(camp, ids[0]) == before + canteen.rules()["friday"]["drink_trust"]
    assert social.friday_why(camp, world, "canteen") == canteen.rules()["why"]["friday_done"]
    with pytest.raises(ValueError):
        social.drink(camp, world, "canteen", ids[0])


# -- birthday cake ---------------------------------------------------------------------

def birthday_on(monkeypatch, who="Lin", day=0):
    real = office_events.day_event

    def fake(site, seed, week, d):
        if d == day:
            return {"id": "birthday", "who": who, "slots": ["morning"], "name": "A birthday"}
        return None if d != day else real(site, seed, week, d)
    monkeypatch.setattr(office_events, "day_event", fake)


def test_birthday_cake_is_noticed_and_so_is_missing_it(monkeypatch):
    birthday_on(monkeypatch)
    camp, world = setup("lin", slot=0)
    world.day = 0
    assert social.birthday(camp, world, "reception") == []
    cake = lined(social.birthday(camp, world, "canteen"))
    assert cake[0]["kind"] == "birthday_cake" and camp.training["boosts"]["lin"] == 6
    assert social.birthday(camp, world, "canteen") == []  # once
    world.day = 1
    assert social.birthday(camp, world, "canteen") == []  # celebrated: nothing missed
    camp2, world2 = setup("lin", slot=0)
    world2.day = 0
    social.birthday(camp2, world2, "reception")
    world2.day = 1
    missed = lined(social.birthday(camp2, world2, "reception"))
    assert missed[0]["kind"] == "birthday_missed"
    assert social.missed_line(camp2, "lin") == canteen.voices()["lin"]["missed"]
    assert social.missed_line(camp2, "lin", forget=True) and not social.missed_line(camp2, "lin")


# -- the noticeboard -------------------------------------------------------------------

def test_the_noticeboard_tells_only_true_things():
    camp, world = setup("soren")
    b = social.board(camp, world)
    assert b == social.board(camp, world)
    assert [e["name"] for e in b["events"]] == [
        e["name"] for e in office_events.week_schedule(world.site, world.seed, world.week)]
    labels = {d.label: d for d in CHART}
    for text in b["rumours"]:
        hits = [(d, t) for name, d in labels.items() for t in CHART[d] if name in text and t.label in text]
        assert any(CHART[d][t] == 2.0 for d, t in hits), text
    for ad in b["ads"]:
        assert not any(camp.spec.content.colleagues[c].name in ad for c in camp.roster)
    assert len(b["ads"]) == canteen.rules()["board"]["ads"]


# -- the browser bridge (web/canteen.py) -------------------------------------------------

def test_the_canteen_actions_work_through_play_and_travel_with_the_save():
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
    import play

    def do(**req):
        return json.loads(play.do(json.dumps(req)))
    play.new(json.dumps({"starter": "jonas", "seed": 4}))
    s = play._s
    s.world.slot = 1
    out = do(action="visit", room="canteen")
    assert out["state"]["canteen"]["here"] and "coffee" in out["state"]["canteen"]
    at(s.world, "canteen", "soren", "amira")
    tables = do(action="lunch_tables")["tables"]
    full = next(t for t in tables if t["people"])
    assert len(tables) == 4 and full["people"][0]["portrait"]
    slot = s.world.slot
    out = do(action="lunch_sit", table=full["id"])
    assert out["notes"] and s.world.slot == slot + 1 and out["save"]["extras"]["breaks"]["lunch"] >= 0
    assert do(action="lunch_sit", table=3)["error"]  # once a day
    board = do(action="noticeboard")["board"]
    assert board["title"] and isinstance(board["ads"], list)
    assert do(action="coffee", choice="grab")["notes"]
    assert do(action="friday")["error"] == canteen.rules()["why"]["friday_not"]
    # Everything is in the save, and a save from before the canteen still loads.
    saved = out["save"]
    assert saved["campaign"]["training"]["canteen"] and saved["campaign"]["stats"]["trust"]
    assert "error" not in json.loads(play.load(json.dumps(saved)))
    saved["campaign"]["training"].pop("canteen")
    assert "error" not in json.loads(play.load(json.dumps(saved)))
