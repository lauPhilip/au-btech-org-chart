"""Tests for training between encounters: the outcomes contract
(org_chart/outcomes.py) and its browser bridge (web/training.py). The other
test files are close to 300 lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

from org_chart import outcomes
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line
from org_chart.lines import line as battle_line
from org_chart.types import CHART, Discipline, ProblemType

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402


def team(*ids, starter="mette", seed=1):
    camp, _ = Campaign.new(starter, seed=seed)
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(5)}
    camp.squad = [starter, *ids][:4]
    return camp


def do(**req):
    return json.loads(play.do(json.dumps(req)))


def play_out(battle):
    while not battle.result:
        if not battle.current.can_act:
            ok = [i for i in range(len(battle.squad)) if battle.can_swap_to(i)]
            battle.act(swap=ok[0]) if ok else battle.act()
            continue
        battle.act(move=max(battle.available_moves(), key=lambda m: m.power).id)
    return battle


# -- the contract ------------------------------------------------------------------

def test_every_effect_applies_and_says_so():
    camp = team("kasper", "lin")
    ctx = {"boosts": {}, "notebook": {}, "values": {}, "source": "test", "title": "testing"}
    before = camp.roster["kasper"]["xp"]
    events = outcomes.apply(camp, [
        {"kind": "xp", "who": "kasper", "amount": 12},
        {"kind": "morale", "who": "squad", "amount": 10},
        {"kind": "fatigue", "who": "lin", "amount": 1},
        {"kind": "readiness", "amount": 3, "why": "the chatbot stayed offline"},
        {"kind": "matchup", "discipline": "compliance", "type": "shadow_ai"},
        {"kind": "story", "who": "kasper", "step": "progress"},
        {"kind": "reveal_value", "who": "lin"},
        {"kind": "lesson", "id": "govern_before_ship"},
        {"kind": "fight", "problem": "shadow_chatbot", "scale": 0.6},
    ], ctx)
    assert camp.roster["kasper"]["xp"] == before + 12
    assert ctx["boosts"] == {"mette": 10, "kasper": 10, "lin": 10}
    assert camp.fatigue["lin"] == 1 and camp.readiness == 13
    assert ctx["notebook"] == {"compliance|shadow_ai": 2.0}
    assert ctx["values"] == {"lin": "growth"}
    assert camp.stories["kasper"]["stage"] == "progress"
    assert outcomes.queued(camp)["problem"] == "shadow_chatbot"
    kinds = [e["kind"] for e in events]
    for kind in ("xp", "boosted", "wearied", "readiness", "matchup", "story_progress",
                 "value_revealed", "lesson", "fight_queued"):
        assert kind in kinds
    assert all(line(e) for e in events), [e for e in events if not line(e)]
    book = camp.stats["quarter"]
    assert book["lessons"][0]["id"] == "govern_before_ship"
    assert book["outcomes"][-1]["source"] == "test"


def test_bad_effects_change_nothing():
    camp = team("kasper")
    for bad in ([{"kind": "teleport"}], [{"kind": "xp", "who": "kasper"}],
                [{"kind": "xp", "who": "nobody", "amount": 5}],
                [{"kind": "readiness", "amount": 50}],
                [{"kind": "xp", "who": "kasper", "amount": 5}, {"kind": "lesson", "id": "nope"}],
                [{"kind": "fight", "problem": "shadow_chatbot", "scale": 3}],
                [{"kind": "story", "who": "kasper", "step": "sideways"}]):
        with pytest.raises(ValueError):
            outcomes.apply(camp, bad)
    assert camp.roster["kasper"]["xp"] == camp.spec.xp_for(5) and camp.readiness == 10


def test_only_true_matchups_reach_the_notebook():
    camp = team()
    for d in Discipline:
        for t in ProblemType:
            wrong = 1.0 if CHART[d][t] != 1.0 else 2.0
            assert not outcomes.apply(camp, [{"kind": "matchup", "discipline": d.value,
                                              "type": t.value, "effectiveness": wrong}])
    assert not camp.training.get("notebook")


def test_story_done_and_lessons_once():
    camp = team("kasper")
    camp.roster["kasper"]["xp"] = camp.spec.xp_for(8)
    events = outcomes.apply(camp, [{"kind": "story", "who": "kasper", "step": "done"}])
    assert events[0]["kind"] == "story_done" and camp.stories["kasper"].get("lead")
    assert not outcomes.apply(camp, [{"kind": "story", "who": "kasper", "step": "done"}])
    fx = [{"kind": "lesson", "id": "own_lesson", "text": "Scenes may bring their own."}]
    assert outcomes.apply(camp, fx) and not outcomes.apply(camp, fx)
    assert "picked up 1 lesson" in outcomes.debrief(camp)[0]


def test_a_queued_fight_is_a_real_encounter_at_its_own_strength():
    camp = team("priya", "nadia", "birgitte", starter="mette")
    camp.unlocked.append("data_corner")
    outcomes.apply(camp, [{"kind": "fight", "problem": "shadow_chatbot", "scale": 0.6}])
    battle = outcomes.start_queued(camp)
    full = camp.spec.content.problems["shadow_chatbot"].scepticism
    assert battle.scepticism == round(full * 0.6)
    assert outcomes.queued(camp) is None
    play_out(battle)
    events = camp.finish_encounter(battle)
    assert camp.week == 1 and any(e["kind"] == "debrief" for e in events)
    with pytest.raises(ValueError):
        outcomes.start_queued(camp)


def test_training_rides_in_the_save_and_old_saves_load():
    camp = team("kasper")
    outcomes.apply(camp, [{"kind": "fight", "problem": "crunch_week"}])
    data = json.loads(json.dumps(camp.to_dict()))
    assert Campaign.from_dict(data).training["queued"]["problem"] == "crunch_week"
    del data["training"]
    assert Campaign.from_dict(data).training == {}


def test_every_outcome_kind_has_a_line():
    for kind in outcomes.KINDS:
        assert battle_line({"kind": kind, "text": "Something changed."})


# -- the bridge --------------------------------------------------------------------

def test_the_bridge_applies_outcomes_to_the_session():
    play.new(json.dumps({"starter": "nadia", "seed": 3}))
    out = do(action="outcome", source="scene:test", effects=[
        {"kind": "morale", "who": "nadia", "amount": 8},
        {"kind": "matchup", "discipline": "people", "type": "burnout_wave"},
        {"kind": "fight", "problem": "crunch_week", "scale": 0.5}])
    assert not out.get("error") and out["applied"] == 3 and all(out["lines"])
    s = play._s
    assert s.extras.boosts["nadia"] == 8 and s.notebook["people|burnout_wave"] == 2.0
    assert out["state"]["training"]["queued"]["problem"] == "crunch_week"
    assert out["save"]["campaign"]["training"]["queued"]
    out = do(action="queued")
    assert out["state"]["battle"] and not out["state"]["training"]["queued"]
    assert do(action="outcome", effects=[{"kind": "nope"}])["error"]
    import training
    assert json.loads(training.apply_outcome(json.dumps({"effects": []})))["error"]
