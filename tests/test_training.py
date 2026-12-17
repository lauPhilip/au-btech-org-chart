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


# -- small tasks (org_chart/tasks.py) ----------------------------------------------

from org_chart import tasks  # noqa: E402


def full_team(seed=1):
    camp = team(*[c for c in Campaign.new("mette")[0].spec.content.colleagues if c != "mette"], seed=seed)
    camp.unlocked = list(camp.spec.rooms)
    return camp


def test_there_are_enough_tasks_and_they_cover_the_office():
    book = tasks.load_tasks()
    assert len(book) >= 20
    assert {t["who"] for t in book.values()} == set(Campaign.new("mette")[0].spec.content.colleagues)
    assert {t["screen"] for t in book.values()} == set(tasks.SCREENS)
    fights = [c for t in book.values() for c in t["choices"]
              if any(fx["kind"] == "fight" for fx in c.get("effects", []))]
    assert len(fights) >= 4


@pytest.mark.parametrize("tid", sorted(tasks.load_tasks()))
def test_every_choice_of_every_task_applies_and_reads_well(tid):
    for choice in [c["id"] for c in tasks.load_tasks()[tid]["choices"]] + ["ask"]:
        camp = full_team()
        view = tasks.start(camp, tid, present=list(camp.roster))
        if choice == "ask" and not any(c["id"] == "ask" for c in view["choices"]):
            continue
        assert "{" not in " ".join(view["setup"] + [c["text"] for c in view["choices"]])
        before = camp.roster[view["who"]]["xp"]
        events, result = tasks.choose(camp, tid, choice)
        assert result["reply"] and "{" not in result["reply"] and result["teaches"]
        assert camp.roster[view["who"]]["xp"] > before
        assert all(line(e) for e in events)
        assert camp.stats["quarter"]["lessons"][-1]["id"] == tid
        with pytest.raises(ValueError):
            tasks.choose(camp, tid, choice)  # the task is closed


def test_tasks_never_repeat_until_the_others_are_seen():
    camp = full_team()
    ids = tasks.available(camp, "factory_floor")
    picked = []
    for _ in range(len(ids)):
        tid = tasks.pick(camp, ids, "factory_floor")
        tasks.start(camp, tid)
        tasks.choose(camp, tid, tasks.load_tasks()[tid]["choices"][0]["id"])
        picked.append(tid)
    assert sorted(picked) == sorted(ids)
    assert tasks.pick(camp, ids, "x") in ids


def test_ask_needs_the_right_colleague_near():
    camp = team("kasper", starter="jonas")
    assert not any(c["id"] == "ask" for c in tasks.start(camp, "kasper_chatbot")["choices"])
    camp.roster["mette"] = {"xp": 50}
    view = tasks.start(camp, "kasper_chatbot", present=["mette"])
    assert view["choices"][0]["id"] == "ask" and "Mette" in view["choices"][0]["text"]
    events, result = tasks.choose(camp, "kasper_chatbot", "ask")
    assert result["good"] and camp.stories["kasper"]["stage"] == "progress"


def test_a_careless_choice_queues_a_fight():
    camp = full_team()
    tasks.start(camp, "kasper_chatbot")
    tasks.choose(camp, "kasper_chatbot", "connect")
    assert outcomes.queued(camp)["problem"] == "shadow_chatbot"


def test_the_bridge_runs_a_task_and_costs_a_slot():
    play.new(json.dumps({"starter": "mette", "seed": 2}))
    s = play._s
    s.camp.roster["amira"] = {"xp": 50}
    slot = (s.world.day, s.world.slot)
    out = do(action="task", id="amira_friday")
    assert out["task"]["screen"] == "inbox" and len(out["task"]["choices"]) == 3
    out = do(action="choose", id="amira_friday", choice="check")
    assert out["result"]["good"] and any("ready" in x for x in out["lines"])
    assert (s.world.day, s.world.slot) != slot
    out = do(action="task", room="factory_floor")
    assert out["task"]["screen"] != "none"
    import training
    assert json.loads(training.choose(json.dumps({"id": out["task"]["id"], "choice": "nope"})))["error"]


def test_a_team_member_who_comes_over_may_bring_a_task():
    import talk
    play.new(json.dumps({"starter": "nadia", "seed": 1}))
    s = play._s
    offers = []
    for _ in range(12):
        s.camp.training.pop("offered", None)
        res = json.loads(talk.approach(json.dumps({"who": "nadia"})))
        offers += [o["id"] for o in res.get("options", []) if o["id"].startswith("task:")]
        do(action="advance")
    assert offers and all(tasks.load_tasks()[o.split(":")[1]]["who"] == "nadia" for o in offers)
    assert len(offers) < 12  # not every time
    from world_play import end_of_week
    while not end_of_week(s.world):
        do(action="advance")
    assert do(action="task", id="nadia_quiet")["error"]
