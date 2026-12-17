"""Tests for presentations: the mood maths, cards a squad unlocks, the AGM
opening modifier, determinism and the browser bridge (web/present.py)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402
import present  # noqa: E402
from org_chart import presentations as P  # noqa: E402
from org_chart.campaign import Campaign  # noqa: E402

CTX = {"disciplines": ["sales"], "readiness": 50, "avoided": 0}


def run(topic, ctx, seed=1, pick=0):
    """Play a whole talk, always taking card or answer number ``pick``."""
    talk, events = P.start(topic, "amira", "Amira", ctx, seed)
    while not talk.done:
        if talk.question is not None:
            events += P.answer(talk, min(pick, len(P.answers(talk, ctx)) - 1), ctx)
        else:
            cards = P.offer(talk, ctx)
            events += P.play(talk, cards[min(pick, len(cards) - 1)]["id"], ctx)
    return talk, events


def test_fit_follows_the_audience_and_is_clamped():
    cards = P.spec()["cards"]
    assert P.fit(cards["admit_risk"], "board", CTX) == 1
    assert P.fit(cards["big_vision"], "board", CTX) == -2
    assert P.fit(cards["plain_agenda"], "colleagues", CTX) == 1
    assert P.fit(cards["plain_agenda"], "board", CTX) == 0
    strong = {**CTX, "disciplines": ["finance"]}
    assert P.fit(cards["cost_model"], "board", strong) == 2  # power 2, never above +2


def test_mood_stays_between_minus_two_and_two():
    talk, _ = P.start("agm", "amira", "Amira", CTX, 4)
    assert talk.mood == 0
    assert P._move(talk, 5) == 2 and talk.mood == 2
    assert P._move(talk, 1) == 0 and talk.mood == 2
    assert P._move(talk, -9) == -4 and talk.mood == -2


def test_the_quarter_colours_the_readiness_and_record_cards():
    cards = P.spec()["cards"]
    low, high = {**CTX, "readiness": 10}, {**CTX, "readiness": 80}
    assert P.fit(cards["readiness_chart"], "board", low) < P.fit(cards["readiness_chart"], "board", high)
    dodged = {**CTX, "avoided": 2}
    assert P.fit(cards["clean_record"], "board", CTX) == 2
    assert P.fit(cards["clean_record"], "board", dodged) == -1


def test_a_squad_discipline_unlocks_its_card():
    talk, _ = P.start("agm", "amira", "Amira", CTX, 2)
    talk.round = 1  # the case
    plain = [c["id"] for c in P.offer(talk, CTX)]
    assert "cost_model" not in plain and "prototype_demo" not in plain
    finance = {**CTX, "disciplines": ["finance", "sales"]}
    for seed in range(8):
        talk, _ = P.start("agm", "amira", "Amira", finance, seed)
        talk.round = 1
        offered = [c["id"] for c in P.offer(talk, finance)]
        assert "cost_model" in offered and 2 <= len(offered) <= 3


def test_answers_that_need_a_discipline_are_hidden_without_it():
    q = next(q for q in P.spec()["questions"] if q["id"] == "cto_data")
    talk = P.Talk("agm", "amira", 1, questions=["cto_data"], question=0)
    assert len(P.answers(talk, CTX)) == len(q["answers"]) - 1
    assert len(P.answers(talk, {**CTX, "disciplines": ["compliance"]})) == len(q["answers"])


def test_a_talk_is_deterministic_and_every_event_has_a_line():
    a, ea = run("agm", CTX, seed=7)
    b, eb = run("agm", CTX, seed=7)
    assert ea == eb and a.to_dict() == b.to_dict()
    assert P.Talk.from_dict(a.to_dict()) == a
    assert len(a.played) == len(a.stages) and a.asked == len(a.questions) == 2
    kinds = {e["kind"] for e in ea}
    assert {"present_start", "present_card", "present_question", "present_answer", "present_end"} <= kinds
    assert all(P.line(e) for e in ea)
    for fit in range(-2, 3):
        assert P.reaction(fit)


def test_only_offered_cards_can_be_played():
    talk, _ = P.start("fair_plan", "amira", "Amira", CTX, 1)
    with pytest.raises(ValueError):
        P.play(talk, "governance_plan", CTX)  # a risk card, and the talk is at its opening
    with pytest.raises(ValueError):
        P.answer(talk, 0, CTX)


def test_the_agm_opening_scales_the_agm():
    def agm_size(mood):
        camp, _ = Campaign.new("mette", 3)
        camp.week = camp.spec.quarter_weeks
        if mood is not None:
            talk = P.Talk("agm", "mette", 1, mood=mood, done=True)
            events, effects = P.finish(camp, talk)
            assert events[0]["kind"] == "agm_opening" and not effects and P.line(events[0])
        return camp.agm().scepticism
    plain, good, bad = agm_size(None), agm_size(2), agm_size(-2)
    assert good < plain < bad
    assert good == pytest.approx(plain * P.spec()["results"]["2"]["agm"], rel=0.02)


def test_a_meeting_room_talk_rewards_the_presenter_once_a_week():
    camp, _ = Campaign.new("mette", 3)
    talk = P.Talk("fair_plan", "mette", 1, mood=2, done=True)
    _, effects = P.finish(camp, talk)
    kinds = {e["kind"]: e for e in effects}
    assert kinds["xp"]["who"] == "mette" and kinds["xp"]["amount"] > 0 and kinds["readiness"]["amount"] > 0
    assert P.why_not(camp)
    camp.week += 1
    assert not P.why_not(camp)
    assert P.topic_for(camp) == P.topic_for(camp)
    assert P.agm_scale(camp) == 1.0


def test_the_bridge_runs_a_talk_and_hands_back_the_campaign():
    play.new(json.dumps({"starter": "mette", "seed": 2}))
    opts = json.loads(present.options(json.dumps({"audience": "colleagues"})))
    assert opts["presenters"][0]["id"] == "mette" and not opts["why"]
    xp = play._s.camp.roster["mette"]["xp"]
    r = json.loads(present.start(json.dumps({"audience": "colleagues", "presenter": "mette"})))
    while not r["talk"]["done"]:
        t = r["talk"]
        r = json.loads(present.answer(json.dumps({"index": 0})) if t["question"]
                       else present.play_card(json.dumps({"card": t["cards"][-1]["id"]})))
        assert not r.get("error") and r["lines"]
    assert r["state"] and r["save"] and r["outcome"]["lines"]
    assert play._s.camp.roster["mette"]["xp"] > xp
    again = json.loads(present.start(json.dumps({"audience": "colleagues"})))
    assert "already presented" in again["error"]
    board = json.loads(present.start(json.dumps({"audience": "board"})))
    assert board["talk"]["audience"] == "board" and board["talk"]["rounds"] == 4
    present.abandon("{}")
    assert json.loads(present.play_card(json.dumps({"card": "one_ask"})))["error"]


# -- the product at the AGM (product.py) ---------------------------------------------

def test_with_a_brief_the_board_hears_about_the_product():
    from org_chart import board, product
    from org_chart import product_events as PE
    from org_chart.battle import Battle
    camp, _ = Campaign.new("mette", seed=3)
    assert not any(c.get("needs") == "brief" for c in P.offer(P.start("agm", "mette", "Mette", P.context(camp), 3)[0], P.context(camp)))
    product.pick(camp, "smart")
    ctx = P.context(camp)
    talk, _ = P.start("agm", "mette", "Mette", ctx, seed=3)
    for stage in range(len(talk.stages)):
        offered = P.offer(talk, ctx)
        mine = [c for c in offered if c.get("needs") == "brief"]
        assert mine or talk.stages[talk.round] == "ask"  # open, case and risk offer a product card
        events = P.play(talk, (mine or offered)[0]["id"], ctx)
        assert "{" not in events[0]["says"]
        while talk.question is not None:
            P.answer(talk, 0, ctx)
    weak = P.context_fit("product", ctx)
    assert weak == P.context_fit("readiness", ctx) - 1  # Smart Bricks starts with weak spots
    battle = Battle.start(camp.spec.content, camp.squad_levels(), ["rival_pitch"], seed=1)
    said = " ".join(e["text"] for e in board.opening(camp, battle))
    assert "Smart Bricks" in said and "compliance" in said
    camp.result = "lost"
    assert PE.fair(camp) is None  # a product the board turned down misses the fair
