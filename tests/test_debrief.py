"""Tests for the end-of-quarter debrief: what the quarter log records, the
numbers the debrief computes from it, how sentences are chosen and that old
saves still load. The other test files are close to 300 lines, so these live
here."""

import json
import sys
from pathlib import Path

import pytest

from org_chart import shocks
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line
from org_chart.debrief import summary
from org_chart.debrief_words import choose, matches, questions, words

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))


def play_out(battle, tally=None):
    while not battle.result:
        if not battle.current.can_act:
            ok = [i for i in range(len(battle.squad)) if battle.can_swap_to(i)]
            battle.act(swap=ok[0]) if ok else battle.act()
            continue
        battle.act(move=max(battle.available_moves(), key=lambda m: m.power).id)
    if tally is not None:  # count what happened straight from the battle log
        hits = [e["effectiveness"] for e in battle.log if e["kind"] == "move" and e["damage"]]
        tally["strong"] += sum(1 for x in hits if x > 1)
        tally["weak"] += sum(1 for x in hits if x < 1)
        tally["misfires"] += sum(1 for e in battle.log if e["kind"] == "misfire")
        tally["moves"] += sum(sum(c.used.values()) for c in battle.squad)
        tally["seats"] += len(battle.squad)
        tally["fights"] += 1
    return battle


def bot(seed=1, starter="mette", dodge=(), tally=None):
    """Play a whole quarter: recruit everyone who is free, rotate the most
    rested four in, take on the heads when there is time, then the AGM."""
    camp, events = Campaign.new(starter, seed=seed)
    for pid in dodge:
        events += camp.avoid(pid)
    turn = 0
    while camp.weeks_left:
        for cid in list(camp.spec.colleague_rooms):
            if camp.can_meet(cid):
                events += camp.meet(cid)
                events += camp.pitch(camp.spec.content.colleagues[cid].values)
        free = [c for c in camp.roster if c not in shocks.sick(camp)]  # nobody off sick
        events += camp.set_squad(sorted(free, key=lambda c: (camp.fatigue.get(c, 0), c))[:4])
        heads = [h for h, r in camp.spec.head_rooms.items()
                 if r in camp.unlocked and h not in camp.heads_beaten]
        if heads and camp.weeks_left >= 2 and turn % 2:
            battle = play_out(camp.challenge(heads[0]), tally)
        else:
            open_ = [p for p, r in camp.spec.problem_rooms.items()
                     if r in camp.unlocked and p not in dodge]
            battle = play_out(camp.face(open_[turn % len(open_)]), tally)
        events += battle.log + camp.finish_encounter(battle)
        turn += 1
    battle = play_out(camp.agm(), tally)
    events += battle.log + camp.finish_encounter(battle)
    return camp, events


def panel(report, key):
    return next(p for p in report["panels"] if p["id"] == key)


# -- numbers from simulated quarters ---------------------------------------------

@pytest.mark.parametrize("seed", [1, 2, 3])
def test_debrief_numbers_match_the_quarter(seed):
    tally = dict.fromkeys(("strong", "weak", "misfires", "moves", "seats", "fights"), 0)
    camp, _ = bot(seed, tally=tally)
    report = summary(camp)
    cov = panel(report, "coverage")
    assert cov["metrics"]["moves"] == tally["moves"] == sum(d["uses"] for d in cov["data"])
    assert cov["metrics"]["strong"] == tally["strong"] and cov["metrics"]["weak"] == tally["weak"]
    assert panel(report, "governance")["metrics"]["misfires"] == tally["misfires"]
    assert panel(report, "governance")["metrics"]["misfires_with"] == 0  # governance stops them
    rot = panel(report, "rotation")
    assert sum(r["encounters"] for r in rot["data"]) == tally["seats"]
    assert rot["metrics"]["encounters"] == tally["fights"]
    assert report["encounters"] == tally["fights"] - 1  # the AGM is not counted
    ready = panel(report, "readiness")
    assert ready["data"][0] == {"week": 0, "value": camp.spec.readiness["start"]}
    assert ready["data"][-1]["value"] == camp.readiness == ready["metrics"]["end"]
    weeks = [p["week"] for p in ready["data"]]
    assert weeks == sorted(weeks) and len(ready["data"]) <= len(camp.stats["quarter"]["readiness"]) + 1
    assert report["result"] == camp.result and report["weeks"] == camp.spec.quarter_weeks
    assert report["recruits"] == len(camp.roster) - 1
    hits = sum(1 for p in camp.stats["quarter"]["pitches"] if p["hit"])
    assert hits == report["recruits"] and report["pitches"] >= hits
    assert all(p["sentence"] and p["alt"] and p["title"] for p in report["panels"])
    assert 2 <= len(report["questions"]) <= 3


def test_dodging_twice_names_scope_creep():
    camp = Campaign.new("mette", seed=1)[0]
    camp.unlocked.append("finance_office")
    camp.avoid("quarterly_forecast")
    camp.avoid("quarterly_forecast")
    probs = panel(summary(camp), "problems")
    assert probs["metrics"]["dodged"] == 2
    assert probs["sentence"] == ("You avoided the budget freeze twice. "
                                 "In a real project that is how scope creep starts.")
    assert next(r for r in probs["data"] if r["id"] == "budget_freeze")["dodged"] == 2


def test_the_agm_punishes_dodged_types():
    camp, _ = bot(1, dodge=("crunch_week",))
    probs = panel(summary(camp), "problems")
    burnout = next(r for r in probs["data"] if r["id"] == "burnout_wave")
    assert burnout["dodged"] == 1 and burnout["agm"] and burnout["punished"]
    assert probs["metrics"]["agm_dodged"] == 1
    assert probs["sentence"].startswith("The board came back to the burnout wave")


def test_a_solved_problem_walked_past_is_not_a_dodge():
    camp = Campaign.new("mette", seed=1)[0]
    camp.roster["mette"]["xp"] = camp.spec.levels[10]
    camp.finish_encounter(play_out(camp.face("surprise_audit")))
    camp.avoid("surprise_audit")
    assert panel(summary(camp), "problems")["metrics"]["dodged"] == 0
    assert camp.stats["quarter"]["avoided"][0]["solved"]


# -- sentences and questions -------------------------------------------------------

def test_thresholds_include_both_ends():
    assert matches({"used": {"max": 2}}, {"used": 2})
    assert not matches({"used": {"max": 2}}, {"used": 3})
    assert matches({"weak": {"min": 4}, "strong": {"max": 3}}, {"weak": 4, "strong": 3})
    assert not matches({"weak": {"min": 4}}, {})
    assert matches({"risky": 0}, {"risky": 0}) and not matches({"risky": 0}, {"risky": 1})
    assert matches(None, {})


def test_sentences_follow_the_thresholds():
    gov = words()["panels"]["governance"]
    base = {"risky": 4, "misfires": 0, "risky_with": 4, "misfires_with": 0,
            "risky_without": 0, "misfires_without": 0}
    assert choose(gov, {**base, "risky": 0}).startswith("You never used an AI move")
    assert choose(gov, {**base, "misfires": 2}).startswith("2 AI moves misfired")
    assert choose(gov, {**base, "misfires": 1}).startswith("One AI move misfired")
    assert choose(gov, base).startswith("Every AI move ran with Compliance")
    assert choose(gov, {**base, "risky_without": 3}).startswith("You used 3 AI moves without")
    cov = words()["panels"]["coverage"]
    one = {"moves": 10, "used": 1, "top": "Sales", "top_share": 100, "missing": "x",
           "strong": 0, "weak": 0, "even": 10}
    assert choose(cov, one).startswith("100% of your moves came from Sales")


def test_every_sentence_fills_in_and_ends_on_a_fallback():
    report = summary(bot(2)[0])
    for p in report["panels"]:
        bank = words()["panels"][p["id"]]
        assert not bank["sentences"][-1].get("when")
        for rule in bank["sentences"]:
            text = rule["text"].format(**p["metrics"])
            assert "real project" in text and "{" not in text
    for q in words()["questions"]:
        assert q["text"].endswith("?")


def test_questions_fit_the_quarter():
    calm = {"problems": {"dodged": 0}, "governance": {"misfires": 0},
            "coverage": {"used": 6}, "rotation": {"tired_starts": 0}}
    rough = {"problems": {"dodged": 2}, "governance": {"misfires": 3},
             "coverage": {"used": 2}, "rotation": {"tired_starts": 4}}
    assert len(questions(calm)) == 3 and len(questions(rough)) == 3
    assert questions(rough)[0].startswith("Which problem did you walk away from")
    assert not any("walk away" in q for q in questions(calm))


# -- saves and lines -----------------------------------------------------------------

def test_the_log_rides_in_the_save_and_old_saves_load():
    camp, _ = bot(3)
    saved = json.loads(json.dumps(camp.to_dict()))
    assert Campaign.from_dict(saved).to_dict() == saved
    assert summary(Campaign.from_dict(saved)) == summary(camp)
    old = dict(saved, stats={k: v for k, v in saved["stats"].items() if k != "quarter"})
    report = summary(Campaign.from_dict(old))
    assert report["partial"] and report["result"] == camp.result
    assert panel(report, "problems")["metrics"]["faced"] >= 1
    older = {k: v for k, v in saved.items() if k not in ("stats", "fatigue", "readiness")}
    assert summary(Campaign.from_dict(older))["panels"]


def test_every_event_in_a_played_quarter_has_a_line():
    _, events = bot(1, dodge=("crunch_week",))
    missing = {e["kind"] for e in events if not line(e)}
    assert not missing, missing


def test_the_final_screen_carries_the_report():
    import play
    play.new(json.dumps({"starter": "mette", "seed": 1}))
    camp, _ = bot(1)
    play._s.camp = camp
    final = json.loads(play._reply(play._s))["state"]["final"]
    assert final["report"]["seed"] == 1 and len(final["report"]["panels"]) == 6


def test_the_final_screen_can_play_the_same_quarter_again():
    import play
    play.new(json.dumps({"starter": "nadia", "seed": 7}))
    camp, _ = bot(7, starter="nadia")
    play._s.camp = camp
    final = json.loads(play._reply(play._s))["state"]["final"]
    assert final["seed"] == 7 and final["starter"] == "nadia"


def test_the_tiredness_line_shows_who_went_in_tired():
    # Nadia's Culture Reset can bring the squad back to 0 by the end of an
    # encounter, so the line follows how tired the squad was going in.
    camp, _ = Campaign.new("nadia", seed=1)
    for _ in range(2):
        camp.fatigue["nadia"] = 3
        battle = camp.face("crunch_week")
        battle.squad[0].used = {"culture_reset": 5}
        battle.result = "won"
        camp.finish_encounter(battle)
    rotation = panel(summary(camp), "rotation")
    assert camp.fatigue["nadia"] == 0 and rotation["metrics"]["tired_starts"] == 2
    assert [p["fatigue"] for p in rotation["trail"]] == [3, 3]


def test_the_product_panel_shows_the_qualities_features_and_decisions():
    from org_chart import product
    from org_chart import product_events as PE
    camp, _ = Campaign.new("jonas", seed=2)
    assert "product" not in [p["id"] for p in summary(camp)["panels"]]  # no brief, no panel
    product.pick(camp, "heath")
    product.add(camp, "safety_connectors")
    camp.week = 2
    product.after_time(camp)
    PE.decide(camp, 0)
    p = panel(summary(camp), "product")
    assert [x["week"] for x in p["data"]["log"]] == sorted(x["week"] for x in p["data"]["log"])
    f = p["data"]["features"][0]
    assert (f["name"], f["on"]) == ("Safety-tested connectors", True)
    assert f["risk_parts"] == [{"kind": "type", "label": "Tech debt", "pct": f["risk_parts"][0]["pct"]}]
    assert f["risks"] == [f"Tech debt problems hit {f['risk_parts'][0]['pct']}% harder"]
    assert p["data"]["decisions"][0]["choice"] == "Send it to the factory now"
    assert "Heath Collection" in p["alt"] and "real product" in p["sentence"].lower()
