"""Tests for workshops, mentoring, the AGM rehearsal and calling the AGM early
(org_chart/training.py, web/training.py). test_training.py is close to 300
lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

from org_chart import outcomes, training
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402


def team(*ids, starter="mette", seed=1, level=5):
    camp, _ = Campaign.new(starter, seed=seed)
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(level)}
    camp.squad = [starter, *ids][:4]
    return camp


def play_out(battle):
    while not battle.result:
        if not battle.current.can_act:
            ok = [i for i in range(len(battle.squad)) if battle.can_swap_to(i)]
            battle.act(swap=ok[0]) if ok else battle.act()
            continue
        battle.act(move=max(battle.available_moves(), key=lambda m: m.power).id)
    return battle


def faced(camp, problem="surprise_audit", result="won"):
    p = camp.spec.content.problems[problem]
    camp.history.append({"problem": p.id, "type": p.type.value, "result": result})


def test_a_workshop_practises_a_faced_type_without_spending_the_quarter():
    camp = team("birgitte", "jonas")
    with pytest.raises(ValueError, match="Face a problem first"):
        training.start_workshop(camp, "audit")
    faced(camp)
    with pytest.raises(ValueError):
        training.start_workshop(camp, "tech_debt")
    rng, ready, xp = camp.rng.getstate(), camp.readiness, camp.roster["birgitte"]["xp"]
    battle = training.start_workshop(camp, "audit")
    full = camp.spec.content.problems["surprise_audit"].scepticism
    assert battle.scepticism == round(full * 0.6)
    with pytest.raises(ValueError):
        training.start_workshop(camp, "audit")  # one at a time
    events = training.finish_practice(camp, play_out(battle))
    assert camp.rng.getstate() == rng and camp.readiness == ready and camp.week == 0
    assert len(camp.history) == 1 and not camp.stories.get("mette", {}).get("stage") == "done"
    rate = outcomes.rules()["workshops"]["xp_" + battle.result]
    assert camp.roster["birgitte"]["xp"] - xp in (0, rate)
    assert max(camp.fatigue.values()) >= 1
    assert events[0]["kind"] == "practice_over" and all(line(e) for e in events)
    assert camp.stats["quarter"]["practice"][0]["type"] == "audit"


def test_workshops_are_limited_each_week_and_seeded():
    a, b = team("birgitte"), team("birgitte")
    for camp in (a, b):
        faced(camp)
    one, two = training.start_workshop(a, "audit"), training.start_workshop(b, "audit")
    assert one.seed == two.seed
    for camp in (a,):
        training.finish_practice(camp, play_out(one))
        training.finish_practice(camp, play_out(training.start_workshop(camp, "audit")))
        assert "plenty" in training.workshop_why(camp)
        camp.week += 1
        assert not training.workshop_why(camp)


def test_a_lead_mentors_a_junior_of_the_same_discipline():
    camp = team("birgitte", "jonas")
    camp.roster["mette"]["xp"] = camp.spec.xp_for(10)
    assert training.mentors(camp) == [("mette", "birgitte")]
    faced(camp)
    before = camp.roster["birgitte"]["xp"]
    events = training.finish_practice(camp, play_out(training.start_workshop(camp, "audit")))
    mentored = [e for e in events if e["kind"] == "mentored"]
    assert len(mentored) == 1 and "Mette" in mentored[0]["text"]
    assert camp.roster["birgitte"]["xp"] - before >= outcomes.rules()["workshops"]["mentoring"]["xp"]


def test_the_rehearsal_reveals_the_agenda_once_a_week():
    camp = team("birgitte", "jonas", "amira")
    assert "boardroom" in training.rehearsal_why(camp)
    camp.unlocked.append(camp.spec.agm_room)
    battle, events = training.start_rehearsal(camp)
    types = [t.value for t in camp.agm_types()]
    assert events[0]["items"] == types and battle.problem.type.value == types[0]
    training.finish_practice(camp, play_out(battle))
    assert "one rehearsal a week" in training.rehearsal_why(camp)
    assert camp.readiness == 10 and camp.week == 0


def test_calling_the_agm_early_adds_readiness_for_unused_weeks():
    camp = team("birgitte")
    with pytest.raises(ValueError):
        training.call_early(camp)
    camp.unlocked.append(camp.spec.agm_room)
    camp.week = 9
    r = outcomes.rules()["early_agm"]
    assert training.early_bonus(camp) == min(r["max"], r["per_week"] * 4)
    training.call_early(camp)
    events = training.early_readiness(camp)
    assert events[0]["kind"] == "readiness" and camp.readiness == 10 + training.early_bonus(camp)
    assert "ready early" in line(events[0])
    assert not training.early_readiness(camp)  # only once
    camp.week = 13
    assert "due" in training.early_why(camp) or "over" in training.early_why(camp)


def test_every_training_event_has_a_line():
    for kind in training.KINDS:
        assert line({"kind": kind, "text": "Something happened."})


# -- the bridge ------------------------------------------------------------------

def do(**req):
    return json.loads(play.do(json.dumps(req)))


def test_the_bridge_runs_a_workshop_and_an_early_agm():
    play.new(json.dumps({"starter": "mette", "seed": 5}))
    s = play._s
    faced(s.camp)
    out = do(action="workshop", type="audit")
    assert "meeting room" in out["error"]
    s.here = "meeting_room"
    view = do(action="visit", room="meeting_room")["state"]["training"]
    assert view["workshop"]["types"][0]["id"] == "audit" and not view["workshop"]["why"]
    out = do(action="workshop", type="audit")
    assert out["practice"]["context"]["mode"] == "practice"
    slot = s.world.slot
    import training as bridge_training
    battle = bridge_training._practice
    while True:
        move = max(battle.available_moves(), key=lambda m: m.power).id if battle.current.can_act else None
        out = do(action="practice_act", move=move) if move else do(action="practice_act")
        if out.get("result") or out.get("error"):
            break
    assert out["result"] and s.world.slot == slot + 2 and s.camp.week == 0
    assert do(action="practice_act")["error"]
    s.camp.unlocked.append("boardroom")
    s.camp.week = 10
    s.here = "boardroom"
    assert do(action="agm_early").get("error") is None
    out = do(action="agm")
    assert out["state"]["battle"] and out["events"][0]["kind"] == "readiness"
    assert s.camp.readiness >= 10 + 9


def test_tasks_add_little_readiness_each_week_but_setbacks_count_in_full():
    from org_chart import tasks
    camp = team("kasper", "amira", "rasmus")
    cap = outcomes.rules()["tasks"]["readiness_per_week"]
    for tid, choice in (("kasper_chatbot", "check"), ("amira_friday", "check"), ("rasmus_guard", "faster")):
        tasks.start(camp, tid)
        tasks.choose(camp, tid, choice)
    assert camp.readiness == 10 + cap
    tasks.start(camp, "rasmus_schedule")
    tasks.choose(camp, "rasmus_schedule", "no_service")
    assert camp.readiness == 10 + cap - 2
    camp.week += 1
    tasks.start(camp, "kasper_validation")
    tasks.choose(camp, "kasper_validation", "speed")
    assert camp.readiness == 10 + cap


# -- scenes cut short by a reload, and the AGM remembering the opening ---------------

def test_a_practice_fight_or_a_talk_cut_short_by_a_reload_is_forfeited():
    import present
    from org_chart import presentations as P
    play.new(json.dumps({"starter": "mette", "seed": 5}))
    s = play._s
    faced(s.camp)
    s.here = "meeting_room"
    assert do(action="workshop", type="audit")["practice"]
    saved = play.save_data(s)
    out = json.loads(play.load(json.dumps(saved)))  # the page was reloaded mid-fight
    assert [e["kind"] for e in out["events"]] == ["forfeit"] and out["lines"][0]
    t = outcomes.state(play._s.camp)
    assert not t.get("practice") and t["workshops"][str(play._s.camp.week)] == 1  # it counts, with no experience
    assert do(action="workshop", type="audit")["practice"]  # the second of the week is still there
    # A meeting-room talk: every step carries the save, and a reload uses up the week's talk.
    play.new(json.dumps({"starter": "mette", "seed": 6}))
    out = json.loads(present.start(json.dumps({"audience": "colleagues"})))
    assert out["save"]["campaign"]["stats"]["presenting"]["audience"] == "colleagues"
    out = json.loads(play.load(json.dumps(out["save"])))
    assert out["events"][0]["kind"] == "forfeit" and P.why_not(play._s.camp)
    assert present._talk is None and "presenting" not in play._s.camp.stats
    # The board's opening: counted as given, with no view either way.
    out = json.loads(present.start(json.dumps({"audience": "board"})))
    out = json.loads(play.load(json.dumps(out["save"])))
    assert play._s.camp.stats["agm_opening"]["scale"] == 1.0
    assert json.loads(present.options(json.dumps({"audience": "board"})))["given"]
    # A save with nothing going on loads with no forfeit.
    assert json.loads(play.load(json.dumps(out["save"])))["events"] == []


def test_the_agm_opening_log_states_the_presentation_modifier():
    camp = team("soren", "kasper")
    camp.week = camp.spec.quarter_weeks
    camp.stats["agm_opening"] = {"mood": 2, "scale": 0.92}
    battle = camp.agm()
    note = next(e for e in battle.opening if e["kind"] == "agm_remembered")
    assert "easier" in line(note) and "8%" in line(note) and note in battle.log
    camp2 = team("soren")
    camp2.week = camp2.spec.quarter_weeks
    assert not any(e["kind"] == "agm_remembered" for e in camp2.agm().opening)  # no opening, no line


def test_the_early_agm_prompt_counts_weeks_in_good_english():
    play.new(json.dumps({"starter": "mette", "seed": 2}))
    play._s.camp.week = play._s.camp.spec.quarter_weeks - 1
    early = do(action="visit", room="reception")["state"]["training"]["early"]
    assert "with 1 week to spare" in early["confirm"]
    play._s.camp.week = 3
    assert "weeks to spare" in do(action="visit", room="reception")["state"]["training"]["early"]["confirm"]
