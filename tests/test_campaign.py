"""Tests for the campaign layer: recruiting, time, experience, heads, the AGM
and save games. tests/test_core.py covers the battle itself."""

import dataclasses
import json

import pytest

from org_chart import ProblemType
from org_chart.campaign import Campaign
from org_chart.campaign_content import load_campaign, validate_campaign
from org_chart.campaign_lines import line, lines

P = ProblemType


def new(starter="mette", seed=1):
    return Campaign.new(starter, seed=seed)[0]


def value_of(camp, cid):
    return camp.spec.content.colleagues[cid].values


def recruit(camp, cid):
    """Meet a colleague and pitch the right value. Returns the pitch events."""
    camp.meet(cid)
    return camp.pitch(value_of(camp, cid))


def play_out(battle, move=None):
    """Play the strongest move each turn, or one fixed move, until it ends."""
    while not battle.result:
        moves = battle.available_moves()
        pick = move if move in [m.id for m in moves] else max(moves, key=lambda m: m.power).id
        battle.act(move=pick)
    return battle


def kinds(events):
    return [e["kind"] for e in events]


def test_campaign_content_loads_and_checks():
    spec = load_campaign()
    assert set(spec.rooms) == {"reception", "open_office", "sales_floor", "factory_floor",
                               "finance_office", "server_room", "data_corner",
                               "meeting_room", "boardroom"}
    assert spec.level_for(0) == 1 and spec.level_for(spec.levels[5]) == 5
    broken = dataclasses.replace(spec, head_rooms={"cto": "canteen"})
    with pytest.raises(ValueError):
        validate_campaign(broken)


def test_start_with_one_starter():
    camp, events = Campaign.new("nadia", seed=3)
    assert camp.squad == ["nadia"] and camp.level("nadia") == camp.spec.starter_level
    assert camp.weeks_left == camp.spec.quarter_weeks and kinds(events) == ["start"]
    with pytest.raises(ValueError):
        Campaign.new("kasper")


def test_right_pitch_recruits():
    camp = new()
    events = recruit(camp, "nadia")
    assert kinds(events) == ["pitch", "recruited", "joined_squad"]
    assert camp.squad == ["mette", "nadia"] and camp.talk is None
    assert camp.level("nadia") == camp.spec.join_level(0)


def test_wrong_pitch_gives_a_hint_about_the_real_value():
    camp = new()
    camp.meet("lin")  # Lin values growth
    events = camp.pitch("pay")
    hint = events[-1]
    assert hint["kind"] == "hint" and hint["left"] == 2
    assert hint["hint"] == camp.spec.hints["growth"][0]
    assert "next step" in line(hint)
    assert camp.pitch("growth")[1]["kind"] == "recruited"


def test_three_misses_means_not_now_until_a_later_week():
    camp = new()
    camp.meet("freja")
    events = [e for v in ("purpose", "pay", "growth") for e in camp.pitch(v)]
    assert kinds(events)[-1] == "not_now" and "freja" not in camp.roster
    assert not camp.can_meet("freja")
    with pytest.raises(ValueError):
        camp.meet("freja")
    camp.week += camp.spec.not_now_weeks  # time passes in encounters
    assert camp.can_meet("freja")
    recruit(camp, "freja")
    assert "freja" in camp.roster


def test_recruiting_needs_an_open_room_and_one_talk_at_a_time():
    camp = new()
    with pytest.raises(ValueError):
        camp.meet("kasper")  # the data corner is locked
    camp.meet("nadia")
    with pytest.raises(ValueError):
        camp.visit("reception")
    with pytest.raises(ValueError):
        camp.pitch("bribes")


def test_join_level_grows_with_heads_beaten():
    camp = new()
    camp.heads_beaten = ["plant_manager", "cto"]
    camp.unlocked.append("sales_floor")
    recruit(camp, "amira")
    assert camp.level("amira") == camp.spec.join_levels[2]


def test_squad_holds_four_and_the_rest_wait_on_the_bench():
    camp = new()
    for cid in ("nadia", "birgitte", "lin"):
        recruit(camp, cid)
    events = recruit(camp, "freja")
    assert kinds(events)[-1] == "benched" and len(camp.squad) == 4
    camp.set_squad(["freja", "mette"])
    assert camp.squad == ["freja", "mette"]
    with pytest.raises(ValueError):
        camp.set_squad(["freja", "mette", "nadia", "lin", "birgitte"])
    with pytest.raises(ValueError):
        camp.set_squad(["kasper"])
    with pytest.raises(ValueError):
        camp.set_squad(["mette", "mette"])


def test_actions_cost_weeks_and_the_quarter_runs_out():
    camp = new()
    camp.visit("open_office")
    assert camp.week == 0  # walking is free
    recruit(camp, "lin")
    assert camp.week == camp.spec.costs["meet"]  # recruiting is free
    camp.week = 12
    events = camp.finish_encounter(play_out(camp.face("crunch_week")))
    assert {"kind": "quarter_over"} in events and camp.weeks_left == 0
    with pytest.raises(ValueError):
        camp.face("crunch_week")
    with pytest.raises(ValueError):
        camp.meet("nadia")
    assert camp.agm()  # time is up, so the board calls the AGM


def test_head_fights_cost_more_time():
    camp = new()
    camp.finish_encounter(play_out(camp.challenge("plant_manager")))
    assert camp.week == camp.spec.costs["head"]


def test_xp_goes_to_those_who_acted_and_promotes_at_five():
    camp = new()
    recruit(camp, "nadia")
    camp.roster["mette"]["xp"] = camp.spec.levels[5] - 1
    battle = camp.face("surprise_audit")
    battle.act(move="audit_trail")  # only Mette acts before the audit is called off
    battle.result = "won"
    events = camp.finish_encounter(battle)
    who_gained = {e["who"] for e in events if e["kind"] == "xp"}
    assert who_gained == {"Mette"}
    promo = [e for e in events if e["kind"] == "promoted"]
    assert promo == [{"kind": "promoted", "who": "Mette", "rank": "Specialist",
                      "move": "Risk Register"}]
    assert camp.level("mette") >= 5


def test_promotion_to_lead_at_ten():
    camp = new()
    camp.roster["mette"]["xp"] = camp.spec.levels[10] - 1
    events = camp._gain_xp("mette", 1)
    assert kinds(events) == ["xp", "level_up", "promoted"]
    assert events[-1]["rank"] == "Lead" and events[-1]["move"] == "Policy as Code"


def test_finish_checks_the_battle():
    camp = new()
    battle = camp.face("surprise_audit")
    with pytest.raises(ValueError):
        camp.finish_encounter(battle)  # not over yet
    with pytest.raises(ValueError):
        camp.face("crunch_week")  # one encounter at a time
    play_out(battle)
    camp.finish_encounter(battle)
    with pytest.raises(ValueError):
        camp.finish_encounter(battle)  # already scored
    assert camp.history[0]["type"] == "audit"


def strong_squad(camp, ids, level=10):
    for cid in ids:
        camp.roster.setdefault(cid, {})["xp"] = camp.spec.levels[level]
    camp.set_squad(ids)


def test_beating_a_head_opens_the_next_rooms():
    camp = new()
    assert "server_room" not in camp.unlocked
    strong_squad(camp, ["rasmus", "jonas", "lin", "nadia"])
    events = camp.finish_encounter(play_out(camp.challenge("plant_manager")))
    assert "head_beaten" in kinds(events)
    assert {"server_room", "data_corner"} <= set(camp.unlocked)
    assert [e["room"] for e in events if e["kind"] == "unlocked"] == ["Server room",
                                                                     "Data corner"]
    with pytest.raises(ValueError):
        camp.challenge("plant_manager")


def test_heads_wait_behind_locked_rooms():
    camp = new()
    with pytest.raises(ValueError):
        camp.challenge("cto")
    with pytest.raises(ValueError):
        camp.agm()  # the boardroom is locked and there is time left


def test_agm_draws_avoided_types_first():
    camp = new()
    camp.avoid("crunch_week")
    camp.avoid("surprise_audit")
    assert camp.agm_types()[:2] == [P.BURNOUT_WAVE, P.AUDIT]
    assert len(set(camp.agm_types())) == 3


def test_beating_an_avoided_problem_later_takes_it_off_the_list():
    camp = new()
    camp.avoid("surprise_audit")
    strong_squad(camp, ["mette"])
    camp.finish_encounter(play_out(camp.face("surprise_audit")))
    assert P.AUDIT not in camp.agm_types()


def test_agm_ends_the_quarter():
    camp = new()
    camp.week = camp.spec.quarter_weeks
    strong_squad(camp, ["mette", "nadia", "rasmus", "jonas"], level=12)
    battle = play_out(camp.agm())
    assert [p.type for p in battle.phases] == camp.agm_types()
    events = camp.finish_encounter(battle)
    assert camp.result == battle.result and events[0]["kind"] in {"agm_won", "agm_lost"}
    with pytest.raises(RuntimeError):
        camp.visit("reception")


def a_few_weeks(seed):
    camp = new(seed=seed)
    events = recruit(camp, "nadia") + camp.visit("meeting_room")
    events += camp.finish_encounter(play_out(camp.face("surprise_audit")))
    events += camp.avoid("crunch_week")
    camp.meet("lin")
    return camp, events + camp.pitch("pay")  # still talking to Lin


def test_save_and_load_round_trip():
    camp, _ = a_few_weeks(4)
    saved = json.loads(json.dumps(camp.to_dict()))
    loaded = Campaign.from_dict(saved)
    assert loaded.to_dict() == camp.to_dict()
    assert loaded.pitch("growth")[1]["kind"] == "recruited"  # the talk survived
    assert loaded.agm_types() == camp.agm_types()
    camp.pitch("growth")
    a, b = loaded.face("crunch_week"), camp.face("crunch_week")
    assert a.seed == b.seed  # the random state survived too


def test_same_seed_same_campaign():
    first, second = a_few_weeks(7), a_few_weeks(7)
    assert first[1] == second[1] and first[0].to_dict() == second[0].to_dict()
    assert first[0].rng.random() == second[0].rng.random()
    assert a_few_weeks(8)[0].rng.random() != first[0].rng.random()


def test_every_campaign_event_has_a_line():
    camp, events = Campaign.new("mette", seed=5)
    events += recruit(camp, "nadia") + camp.visit("meeting_room") + camp.meet("lin")
    events += [e for v in ("pay", "purpose", "flexibility") for e in camp.pitch(v)]
    for cid in ("birgitte", "freja", "rasmus"):
        events += recruit(camp, cid)
    events += camp.avoid("crunch_week")
    strong_squad(camp, ["rasmus", "jonas", "nadia", "mette"])
    events += camp.set_squad(["rasmus", "jonas", "nadia", "mette"])
    camp.roster["nadia"]["xp"] = camp.spec.levels[10] - 1
    battle = play_out(camp.challenge("plant_manager"))
    events += battle.log + camp.finish_encounter(battle)
    camp.week = camp.spec.quarter_weeks - 1
    events += camp.finish_encounter(play_out(camp.face("surprise_audit")))
    events += camp.finish_encounter(play_out(camp.agm()))
    expected = {"start", "visit", "problem_here", "meet", "pitch", "hint", "not_now",
                "recruited", "joined_squad", "benched", "squad", "avoided", "time",
                "quarter_over", "xp", "level_up", "promoted", "debrief",
                "head_beaten", "unlocked"}
    assert expected <= set(kinds(events)), expected - set(kinds(events))
    assert {"agm_won", "agm_lost"} & set(kinds(events))
    assert all(line(e) for e in events), [e for e in events if not line(e)]
    assert lines(events)
