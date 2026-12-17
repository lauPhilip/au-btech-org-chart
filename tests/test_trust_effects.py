"""Tests for what trust does and what moves it outside conversations
(org_chart/trust_effects.py). tests/test_trust.py would pass 300 lines."""

import json
import sys
from pathlib import Path

from org_chart import approach, conversations, tasks, trust, trust_effects
from org_chart.battle import Battle
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line
from org_chart.world import World

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import convos  # noqa: E402
import play  # noqa: E402
import talk  # noqa: E402

R = trust_effects.rules()


def team(*ids, seed=1):
    camp, _ = Campaign.new("mette", seed=seed)
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(8)}
    camp.squad = ["mette", *ids][:4]
    return camp


def fight(camp, problem="surprise_audit", win=True):
    battle = camp.face(problem)
    battle.scepticism = 1 if win else battle.scepticism
    while not battle.result:
        if win:
            battle.act(move=max(battle.available_moves(), key=lambda m: m.power).id)
        else:
            for c in battle.squad:
                c.morale = 0
            battle.act(move=battle.available_moves()[0].id) if battle.current.can_act else battle.act()
    return camp.finish_encounter(battle)


def test_picked_for_a_win_and_left_on_the_bench_move_trust():
    camp = team("kasper", "freja", "soren", "priya")  # Priya is on the bench
    camp.week = R["bench_weeks"]
    events = fight(camp)
    assert trust.level(camp, "mette") == trust.start("mette") + R["picked"]
    assert trust.level(camp, "priya") == trust.start("priya") + R["benched"]
    assert any("weeks on the bench" in line(e) for e in events)


def test_a_loyal_colleague_starts_higher_and_backs_you_at_the_agm():
    camp = team("kasper")
    camp.stats["trust"] = {"kasper": 80}
    camp.fatigue["kasper"] = 2
    battle = camp.face("surprise_audit")
    kasper = next(c for c in battle.squad if c.spec.id == "kasper")
    plain = Battle.start(camp.spec.content, [("kasper", 8)], "surprise_audit", tired={"kasper": 12})
    assert kasper.morale == plain.squad[0].morale + R["loyal_morale"]
    assert any(e["kind"] == "loyal_start" and line(e) for e in battle.opening)
    camp.pending = None
    assert trust_effects.agm_scale(camp) == R["loyal_agm"]
    camp.unlocked.append(camp.spec.agm_room)
    agm = camp.agm()
    assert any(e["kind"] == "loyal_agm" and "backs you" in line(e) for e in agm.log)


def test_a_good_call_on_a_task_is_a_promise_kept():
    camp = team("kasper")
    tid = next(k for k, t in tasks.load_tasks().items() if t["who"] == "kasper")
    tasks.start(camp, tid, present=list(camp.roster))
    good = next(c["id"] for c in tasks.load_tasks()[tid]["choices"] if c.get("good"))
    tasks.choose(camp, tid, good)
    assert trust.level(camp, "kasper") >= trust.start("kasper") + R["task_good"]


def test_someone_cold_keeps_their_distance():
    camp = team("kasper")
    world = World(seed=1)
    assert "kasper" in approach.modes(camp, world)
    camp.stats["trust"] = {"kasper": -80}
    assert "kasper" not in approach.modes(camp, world)


def test_very_low_trust_in_a_bad_quarter_ends_in_notice_after_a_warning():
    camp = team("kasper", "freja", "soren")
    camp.week = R["notice_from_week"]
    camp.stats["trust"] = {"freja": -90}
    events = fight(camp, win=False)
    assert any(e["kind"] == "notice_warning" and "Freja" in line(e) for e in events)
    assert trust_effects.warned(camp) == ["freja"] and "freja" in camp.roster
    # The warning conversation is offered to her, and only to her.
    assert conversations.available(camp, "freja", {"notice_warning"}, "focused") == "staying_on"
    events = fight(camp, win=False)
    assert any(e["kind"] == "handed_notice" for e in events)
    assert "freja" not in camp.roster and "freja" not in camp.squad and camp.squad


def test_asking_them_to_stay_withdraws_the_notice():
    camp = team("kasper", "freja")
    camp.week = R["notice_from_week"]
    camp.stats["trust"] = {"freja": -90}
    fight(camp, win=False)
    conversations.start(camp, "staying_on", "freja")
    conversations.pick(camp, 0)
    conversations.pick(camp, 0)  # "Then you're in the squad for the next one"
    camp.stats["trust"]["freja"] = -40  # and a few good weeks
    events = fight(camp)
    assert any(e["kind"] == "notice_withdrawn" for e in events) and "freja" in camp.roster


def test_never_the_last_colleague_and_never_early():
    camp = team()
    camp.week = R["notice_from_week"]
    camp.stats["trust"] = {"mette": -100}
    assert not any(e["kind"] == "notice_warning" for e in fight(camp, win=False))
    early = team("kasper")
    early.stats["trust"] = {"kasper": -100}
    assert not any(e["kind"] == "notice_warning" for e in fight(early, win=False))


def test_the_map_offers_the_warning_conversation():
    play.new(json.dumps({"starter": "mette", "seed": 6}))
    s = play._s
    s.camp.roster["freja"] = {"xp": s.camp.spec.xp_for(5)}
    s.camp.stats["notice"] = {"freja": 3}
    assert convos.offer(s, "freja")["id"] == "convo:staying_on@freja"
    out = json.loads(play.do(json.dumps({"action": "convo", "id": "staying_on@freja"})))
    assert out["convo"]["who"] == "freja" and "notice" in out["convo"]["say"][0]


def test_someone_cold_gives_you_one_thing_to_say():
    play.new(json.dumps({"starter": "mette", "seed": 6}))
    s = play._s
    s.camp.roster["kasper"] = {"xp": s.camp.spec.xp_for(5)}
    s.world.positions["kasper"] = s.here
    s.camp.stats["trust"] = {"kasper": -80}
    opts = json.loads(talk.greet(who="kasper"))["options"]
    assert len([o for o in opts if "~" in o["id"]]) == 1


def test_a_loyal_check_in_comes_with_a_true_tip():
    play.new(json.dumps({"starter": "mette", "seed": 6}))
    s = play._s
    s.camp.roster["rasmus"] = {"xp": s.camp.spec.xp_for(5)}
    s.world.positions["rasmus"] = s.here
    s.camp.stats["trust"] = {"rasmus": 90}
    out = json.loads(talk.reply(who="rasmus", option="how~direct"))
    tips = [e for e in out["effects"] if e["type"] == "matchup"]
    assert tips and tips[0]["effectiveness"] == 2.0
    assert len(out["lines"]) == 3


# -- the board at the AGM (board.py) and overheard lines that remember ------------

from org_chart import board  # noqa: E402
from org_chart.dialogue_content import load_dialogue  # noqa: E402
from org_chart.dialogue_memory import conditions  # noqa: E402


def test_the_board_remembers_what_you_walked_away_from():
    camp = team("kasper", "rasmus", "soren")
    camp.unlocked = list(camp.spec.rooms)
    camp.avoid("legacy_erp")  # tech debt, in week 1
    camp.week = 12
    agm = camp.agm()
    said = [line(e) for e in agm.opening if e["kind"] == "agm_comment"]
    assert said and all(said) and "ready" in said[0]
    first = board.round_line(camp, agm, 0)
    if agm.phases[0].type.value == "tech_debt":
        assert "week 1" in first["text"]
    out = {"events": [{"kind": "phase", "problem": "x"}], "lines": ["Next up: x."]}
    agm.phase = 1
    turned = board.turn(camp, {"mode": "agm"}, agm, out)
    assert [e["kind"] for e in turned["events"]] == ["phase", "agm_comment", "agm_comment"]
    assert len(turned["lines"]) == 3 and all(turned["lines"])
    assert board.turn(camp, {"mode": "problem"}, agm, out) is out


def test_overheard_exchanges_can_remember_and_name_known_conditions():
    heard = load_dialogue().memory["heard"]
    assert set(heard) <= conditions(load_dialogue().office["events"])
    assert all(len(x) == 2 for pool in heard.values() for x in pool)
