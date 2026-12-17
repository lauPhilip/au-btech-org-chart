"""Tests for how the team holds up across a quarter: pairs of colleagues who
help or hinder each other, tiredness and rotation, and the product's readiness
for the fair. tests/test_campaign.py is near its size limit, so these live here."""

import json

import pytest

from org_chart import Battle, load
from org_chart.campaign import Campaign
from org_chart.campaign_lines import debrief, line
from org_chart.relationships import Pair, bonds_for, load_pairs, validate


def start(squad, problem, seed=1, **kw):
    return Battle.start(load(), [(c, 6) for c in squad], problem, seed=seed, **kw)


def play_out(battle):
    while not battle.result:
        if not battle.current.can_act:
            ok = [i for i in range(len(battle.squad)) if battle.can_swap_to(i)]
            battle.act(swap=ok[0]) if ok else battle.act()
            continue
        battle.act(move=max(battle.available_moves(), key=lambda m: m.power).id)
    return battle


def pair_names(battle):
    return [e["pair"] for e in battle.opening if e["kind"] == "pair"]


# -- relationships ------------------------------------------------------------

def test_pairs_load_and_stay_small():
    pairs = load_pairs()
    assert 6 <= len(pairs) <= 8
    assert {p.kind for p in pairs.values()} == {"synergy", "friction"}
    for p in pairs.values():
        assert abs(p.effects.get("power", 0)) <= 0.15 and p.effect


def test_bad_pairs_are_refused():
    with pytest.raises(ValueError):
        validate({"x": Pair("x", "X", "synergy", ("nobody",), "e")})
    with pytest.raises(ValueError):
        validate({"x": Pair("x", "X", "rivals", ("jonas",), "e")})
    with pytest.raises(ValueError):
        validate({"x": Pair("x", "X", "synergy", ("jonas",), "e", {"speed": 2})})


def test_pairs_need_everyone_in_the_squad():
    disc = {c: s.discipline for c, s in load().colleagues.items()}
    assert [b.pair.id for b in bonds_for(["kasper", "priya"], disc)] == ["clean_data"]
    assert not bonds_for(["kasper", "jonas"], disc)
    gov = bonds_for(["mette", "kasper", "priya"], disc)
    assert {b.pair.id for b in gov} == {"clean_data", "governance"}
    assert not bonds_for(["nadia"], disc)  # the open door needs someone else
    assert [b.pair.id for b in bonds_for(["nadia", "jonas"], disc)] == ["open_door"]


def test_a_pair_announces_itself_with_a_line():
    battle = start(["kasper", "priya"], "legacy_erp")
    assert pair_names(battle) == ["Clean data"]
    text = line(battle.opening[0])
    assert text.startswith("Kasper and Priya work well together:")
    friction = start(["soren", "lin"], "quarterly_forecast")
    assert "rub each other up the wrong way" in line(friction.opening[0])
    assert all(c.morale == 90 for c in friction.squad)


def test_clean_data_makes_ai_misfire_less():
    def misfire_rate(partner):
        first = [start(["kasper", partner], "legacy_erp", seed=s).act(move="auto_summarise")[0]
                 for s in range(300)]
        return sum(e["kind"] == "misfire" for e in first) / len(first)
    with_priya, without = misfire_rate("priya"), misfire_rate("freja")
    assert 0.25 < without < 0.42 and 0.1 < with_priya < 0.23


def test_shop_floor_hits_harder_only_where_it_counts():
    pair = start(["jonas", "rasmus"], "late_granulate", seed=3)
    alone = start(["jonas", "freja"], "late_granulate", seed=3)
    assert pair.act(move="root_cause")[0]["damage"] > alone.act(move="root_cause")[0]["damage"]
    audit_pair = start(["jonas", "rasmus"], "surprise_audit", seed=3)
    audit_alone = start(["jonas", "freja"], "surprise_audit", seed=3)
    assert (audit_pair.act(move="root_cause")[0]["damage"]
            == audit_alone.act(move="root_cause")[0]["damage"])


def test_double_act_halves_undercuts():
    pair = start(["amira", "mikkel"], "rival_pitch", seed=2)
    alone = start(["amira", "lin"], "rival_pitch", seed=2)
    for b in (pair, alone):
        while not any(e["kind"] == "undercut" for e in b.log):
            b.act(move="coffee_break" if b.current.used.get("coffee_break", 0) < 2 else "pitch")
    assert 1 - pair.credibility == pytest.approx((1 - alone.credibility) / 2)


def test_open_door_gives_morale_back_and_has_a_line():
    b = play_out(start(["nadia", "mette", "kasper"], "shadow_chatbot", seed=1))
    regen = [e for e in b.log if e["kind"] == "regen"]
    assert regen and all(line(e) for e in regen)


def test_pairs_survive_a_reload():
    b = start(["soren", "lin"], "quarterly_forecast", seed=4, tired={"lin": 12})
    b.act(move="business_case")
    again = Battle.from_dict(load(), json.loads(json.dumps(b.to_dict())))
    assert again.opening == b.opening and [x.pair.id for x in again.bonds] == ["model_wars"]
    assert again.act(move="business_case") == b.act(move="business_case")


# -- tiredness ----------------------------------------------------------------

def quarter(starter="jonas", seed=1):
    return Campaign.new(starter, seed=seed)[0]


def recruit(camp, cid):
    camp.meet(cid)
    camp.pitch(camp.spec.content.colleagues[cid].values)


def test_fighting_tires_and_the_bench_rests():
    camp = quarter()
    for cid in ("freja", "lin", "mette"):
        recruit(camp, cid)
    camp.set_squad(["jonas", "mette"])
    events = camp.finish_encounter(play_out(camp.face("surprise_audit")))
    assert camp.fatigue["jonas"] >= 1 and camp.fatigue["mette"] >= 1
    assert camp.fatigue["lin"] == 0
    camp.fatigue["jonas"] = 3
    camp.set_squad(["mette", "lin"])
    events = camp.finish_encounter(play_out(camp.face("crunch_week")))
    assert camp.fatigue["jonas"] < 3
    assert all(line(e) for e in events)


def test_tired_colleagues_start_lower_and_say_so():
    camp = quarter()
    camp.fatigue["jonas"] = 2
    battle = camp.face("surprise_audit")
    per = camp.spec.fatigue["morale_per_point"]
    assert battle.squad[0].morale == 100 - 2 * per
    assert battle.opening[0]["kind"] == "tired_start" and line(battle.opening[0])


def test_tiredness_is_capped():
    camp = quarter()
    for _ in range(6):
        camp.finish_encounter(play_out(camp.face("surprise_audit")))
    assert camp.fatigue["jonas"] == camp.spec.fatigue["max"]


def test_one_encounter_tires_by_at_most_two():
    camp = quarter("amira")
    battle = play_out(camp.face("surprise_audit"))  # Sales alone against an audit
    amira = battle.squad[0]
    assert battle.result == "lost" and amira.fainted
    amira.used["pitch"] = camp.spec.fatigue["busy_turns"]  # and she carried the fight
    camp.finish_encounter(battle)  # 1 for the fight + 1 busy + 1 out, capped
    assert camp.fatigue["amira"] == camp.spec.fatigue["max_gain"] == 2
    assert camp.spec.fatigue["labels"][2] == "Tired"  # not Exhausted


def test_culture_reset_eases_tiredness():
    camp = quarter("nadia")
    camp.roster["nadia"]["xp"] = camp.spec.levels[10]
    camp.fatigue["nadia"] = 3
    battle = camp.face("crunch_week")
    while not battle.result:
        battle.act(move="culture_reset" if "culture_reset" in
                   [m.id for m in battle.available_moves()] else "one_to_one")
    events = camp.finish_encounter(battle)
    assert "eased" in [e["kind"] for e in events]
    assert camp.fatigue["nadia"] < 3


# -- readiness ----------------------------------------------------------------

def test_readiness_moves_with_the_quarter():
    camp = quarter("mette")
    camp.roster["mette"]["xp"] = camp.spec.levels[10]
    start_value = camp.readiness
    events = camp.avoid("crunch_week")
    assert camp.readiness == start_value + camp.spec.readiness["avoided"]
    events += camp.finish_encounter(play_out(camp.face("surprise_audit")))
    assert camp.readiness > start_value
    ups = [e for e in events if e["kind"] == "readiness"]
    assert len(ups) == 2 and all(line(e) for e in ups)
    assert "% ready" in line(ups[-1])


def test_readiness_scales_the_agm():
    camp = quarter()
    camp.week = camp.spec.quarter_weeks
    camp.readiness = 0
    low = camp.agm()
    camp.pending, camp.readiness = None, 100
    high = camp.agm()
    assert low.scale > high.scale


def test_old_saves_load_and_new_fields_round_trip():
    camp = quarter()
    camp.finish_encounter(play_out(camp.face("surprise_audit")))
    saved = json.loads(json.dumps(camp.to_dict()))
    assert Campaign.from_dict(saved).to_dict() == saved
    for key in ("fatigue", "readiness", "stats"):
        saved.pop(key)
    old = Campaign.from_dict(saved)
    assert old.readiness == camp.spec.readiness["start"] and old.fatigue == {}


def test_the_final_debrief_has_a_line_per_mechanic():
    camp = quarter()
    recruit(camp, "rasmus")
    camp.set_squad(["jonas", "rasmus"])
    camp.finish_encounter(play_out(camp.face("late_granulate")))
    out = debrief(camp)
    assert len(out) == 3 and "Shop-floor know-how" in out[0] and "% ready" in out[2]


# -- breaks in the canteen (org_chart/breaks.py, web/canteen.py) -----------------

def _session(starter="mette", seed=1):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
    import play
    out = json.loads(play.new(json.dumps({"starter": starter, "seed": seed})))
    return play, out


def _do(play, **req):
    return json.loads(play.do(json.dumps(req)))


def test_lunch_eases_tiredness_once_a_day_and_costs_a_slot():
    from org_chart.breaks import rules
    play, _ = _session()
    s = play._s
    assert _do(play, action="break", kind="lunch")["error"] == rules()["why"]["room"]
    _do(play, action="visit", room="canteen")
    s.world.positions["nadia"] = "reception"  # no helper this time
    s.camp.fatigue["mette"] = 3
    slot = s.world.slot
    out = _do(play, action="break", kind="lunch")
    assert out["notes"] == [rules()["lines"]["lunch"]]
    assert s.camp.fatigue["mette"] == 2 and s.world.slot == slot + 1
    assert s.extras.boosts["mette"] == rules()["lunch"]["boost"]
    assert out["state"]["breaks"][0]["why"] == rules()["why"]["lunch"]  # once a day
    assert _do(play, action="break", kind="lunch")["error"]
    assert out["save"]["extras"]["breaks"]["lunch"] >= 0


def test_nadia_in_the_canteen_makes_lunch_go_further_and_a_broken_machine_flattens_it(monkeypatch):
    from org_chart import breaks
    play, _ = _session()
    s = play._s
    _do(play, action="visit", room="canteen")
    s.world.positions["nadia"] = "canteen"
    s.camp.fatigue["mette"] = 3
    out = _do(play, action="break", kind="lunch")
    assert s.camp.fatigue["mette"] == 1 and "Nadia" in out["notes"][0]
    s.world.positions["nadia"] = "reception"
    monkeypatch.setattr(breaks, "_flat", lambda world: True)  # the coffee machine is broken
    events, boosts, _ = breaks.take(s.camp, s.world, "canteen", breaks.Taken(), "lunch")
    assert events[0]["variant"] == "lunch_flat" and not boosts
    assert breaks.take(s.camp, s.world, "canteen", breaks.Taken(), "rest")[1]  # rest needs no coffee


def test_a_proper_break_clears_tiredness_once_a_week_and_ends_the_day_but_not_the_week():
    from org_chart.breaks import rules
    play, _ = _session()
    s = play._s
    _do(play, action="visit", room="canteen")
    s.camp.fatigue["mette"] = 4
    week = s.world.week
    out = _do(play, action="break", kind="rest")
    assert out["notes"] == [rules()["lines"]["rest"]]
    assert s.camp.fatigue["mette"] == 0 and s.world.slot_name == "evening" and s.world.week == week
    assert s.camp.weeks_left == s.camp.spec.quarter_weeks  # breaks never use up weeks
    assert {b["kind"]: b["why"] for b in out["state"]["breaks"]}["rest"]
    while s.world.slot_name != "afternoon":
        _do(play, action="advance")
    assert _do(play, action="break", kind="rest")["error"] == rules()["why"]["rest"]
    assert not _do(play, action="break", kind="lunch").get("error")  # a new day: lunch again
    # The limits travel with the save, and an old save without them loads.
    saved = out["save"]
    assert play.load(json.dumps(saved)) and play._s.extras.breaks["rest"] == week
    saved["extras"].pop("breaks")
    assert "error" not in json.loads(play.load(json.dumps(saved)))
