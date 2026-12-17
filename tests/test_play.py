"""Tests for the browser bridges: the pass action, the campaign session in
web/play.py and the chatty opener. The other test files are close to 300
lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import bridge  # noqa: E402
import play  # noqa: E402
from org_chart.campaign import Campaign  # noqa: E402
from org_chart.campaign_lines import line  # noqa: E402
from org_chart.types import CHART, Discipline, ProblemType  # noqa: E402


def do(**req):
    return json.loads(play.do(json.dumps(req)))


def new(starter="mette", seed=1):
    return json.loads(play.new(json.dumps({"starter": starter, "seed": seed})))


# -- the battle bridge ------------------------------------------------------------

def test_bridge_offers_wait_only_when_nobody_can_act():
    bridge.start(json.dumps({"squad": [{"id": "jonas", "level": 1}],
                             "problem": "legacy_erp", "seed": 2}))
    assert not bridge.state()["can_wait"]
    bridge._battle.current.out_turns = 2
    state = bridge.state()
    assert state["can_wait"] and not any(m["available"] for m in state["moves"])
    stuck = json.loads(bridge.act(json.dumps({"move": "root_cause"})))
    assert stuck["error"]
    out = json.loads(bridge.act(json.dumps({"wait": True})))
    assert any(e["kind"] == "wait" for e in out["events"])


def test_bridge_gives_the_chart_column_and_what_a_turn_showed():
    out = json.loads(bridge.start(json.dumps({"squad": [{"id": "mette", "level": 1}],
                                              "problem": "surprise_audit", "seed": 1})))
    chart = out["state"]["problem"]["chart"]
    assert chart["compliance"] == 2.0 and chart["sales"] == 0.5 and len(chart) == 7
    turn = json.loads(bridge.act(json.dumps({"move": "audit_trail"})))
    assert turn["learned"].get("compliance|audit") == 2.0
    for key, value in turn["learned"].items():
        disc, ptype = key.split("|")
        assert CHART[Discipline(disc)][ProblemType(ptype)] == value


# -- recruiting ------------------------------------------------------------------

def test_a_chatty_colleague_opens_with_a_hint():
    camp, _ = Campaign.new("mette", seed=1)
    events = camp.meet("nadia", chatty=True)
    opener = [e for e in events if e["kind"] == "opener"]
    values = camp.spec.content.colleagues["nadia"].values
    assert opener and opener[0]["hint"] == camp.spec.hints[values][-1]
    assert "chatty" in line(opener[0])
    quiet, _ = Campaign.new("mette", seed=1)
    assert not any(e["kind"] == "opener" for e in quiet.meet("nadia"))


def test_one_week_left_reads_well():
    assert line({"kind": "time", "week": 12, "left": 1}).endswith("One week to the trade fair.")


# -- the campaign session --------------------------------------------------------

def test_new_game_starts_in_an_open_room():
    out = new()
    state = out["state"]
    assert state["header"]["week"] == 1 and state["header"]["left"] == 13
    assert state["room"]["id"] == "reception"
    assert [c["id"] for c in state["header"]["squad"]] == ["mette"]
    assert out["save"]["version"] == play.SAVE_VERSION


def test_walking_into_a_room_never_moves_the_world():
    new()
    before = play._s.world.to_dict()
    for room in ["open_office", "canteen", "factory_floor", "canteen", "reception"]:
        out = do(action="visit", room=room)
        assert out["state"]["room"]["id"] == room and not out["bubbles"]
    assert play._s.world.to_dict() == before


def test_the_office_clock_moves_the_world_one_slot():
    new()
    out = do(action="advance")
    assert (play._s.world.day, play._s.world.slot) == (0, 1)
    assert out["state"]["clock"] == {"slot": 1, "slots": 4, "day": 0, "days": 5, "stopped": False}
    assert out["state"]["room"]["id"] == "reception"


def test_the_clock_stops_at_friday_evening_and_never_ends_the_week():
    new()
    for _ in range(40):
        out = do(action="advance")
    world = play._s.world
    assert (world.week, world.day, world.slot) == (1, 4, 3) and out["state"]["clock"]["stopped"]
    assert play._s.camp.week == 0 and out["state"]["header"]["week"] == 1
    do(action="face", problem="surprise_audit")
    assert "finish" in do(action="advance")["error"]


def test_locked_rooms_and_unknown_actions_are_errors_not_crashes():
    new()
    assert "locked" in do(action="visit", room="boardroom")["error"]
    assert do(action="dance")["error"]


def test_an_encounter_moves_both_clocks_to_the_same_week():
    new()
    out = do(action="face", problem="surprise_audit")
    assert out["state"]["battle"]["state"]["problem"]["id"] == "surprise_audit"
    battle = play._s.camp.pending["battle"]
    while not battle.result:
        moves = [m for m in battle.available_moves()]
        out = do(action="act", move=moves[0].id) if battle.current.can_act \
            else do(action="act", wait=True)
    assert out["result"] in ("won", "lost") and out["state"]["battle"] is None
    assert play._s.world.week == play._s.camp.week + 1 == 2
    assert play._s.world.slot == 0 and play._s.world.day == 0
    assert any(e["kind"] == "debrief" for e in out["events"])


def test_the_notebook_only_holds_what_was_seen():
    new()
    do(action="face", problem="surprise_audit")
    do(action="act", move="audit_trail")
    cells = play._s.notebook
    assert cells.get("compliance|audit") == 2.0
    view = do(action="act", move="audit_trail")["state"]["squad"]["notebook"]
    assert set(view["cells"]) <= set(cells) and view["total"] == 49


def test_talking_and_pitching():
    new()
    play._s.world.positions["nadia"] = "reception"
    assert "not here" in do(action="talk", who="freja")["error"]
    out = do(action="talk", who="nadia")
    assert out["state"]["talk"]["name"] == "Nadia"
    out = do(action="pitch", value="pay")
    assert out["reply"] == {"kind": "recruit_reply", "speaker": "nadia",
                            "value": "pay", "outcome": "maybe"}
    out = do(action="pitch", value="purpose")
    assert out["reply"]["outcome"] == "yes" and out["state"]["talk"] is None
    assert "nadia" in out["state"]["squad"]["squad"]


def test_save_and_continue_give_the_same_game():
    new(seed=4)
    do(action="visit", room="open_office")
    do(action="advance")
    saved = do(action="visit", room="canteen")
    first = do(action="advance")["state"]
    out = json.loads(play.load(json.dumps(saved["save"])))
    assert not out.get("error")
    again = do(action="advance")["state"]
    assert again == first


def test_a_bad_save_is_refused():
    assert json.loads(play.load(json.dumps({"version": 0})))["error"]


@pytest.mark.parametrize("seed", [1, 2])
def test_flags_follow_the_campaign(seed):
    new(seed=seed)
    assert "audit_week" in play.flags(play._s)
    do(action="avoid", problem="surprise_audit")
    assert "backlog" in play.flags(play._s)


def test_the_catalog_lists_every_room_and_starter():
    cat = json.loads(play.catalog())
    assert len(cat["rooms"]) == 10 and len(cat["starters"]) == 4
    assert {r["opens"] for r in cat["rooms"]} >= {"start", "cto"}
    # The title screen's badges say what each starter is strong against, from the chart.
    strong = {c["id"]: [t["id"] for t in c["strong"]] for c in cat["starters"]}
    assert strong["mette"] == ["audit", "shadow_ai"] and strong["jonas"] == ["tech_debt"]


def test_a_battle_survives_a_reload():
    new(seed=3)
    do(action="face", problem="surprise_audit")
    saved = do(action="act", move="audit_trail")["save"]
    battle = play._s.camp.pending["battle"]
    expected = do(action="act", move="audit_trail")["turn"]["events"]
    out = json.loads(play.load(json.dumps(saved)))
    assert out["state"]["battle"]["state"]["turn"] == 1
    assert out["state"]["battle"]["context"]["title"] == "Ingrid, external auditor"
    assert play._s.camp.pending["battle"] is not battle
    assert do(action="act", move="audit_trail")["turn"]["events"] == expected


def test_a_reload_cannot_dodge_the_week():
    new(seed=3)
    do(action="face", problem="surprise_audit")
    saved = do(action="act", move="audit_trail")["save"]
    play.load(json.dumps(saved))
    assert "finish the encounter" in do(action="face", problem="crunch_week")["error"]
    battle = play._s.camp.pending["battle"]
    while not battle.result:
        out = do(action="act", move=battle.available_moves()[0].id) \
            if battle.current.can_act else do(action="act", wait=True)
    assert play._s.camp.week == 1 and out["state"]["battle"] is None


def test_odd_lines_read_well():
    from org_chart.lines import line as battle_line
    self_hit = {"kind": "misfire", "who": "Kasper", "move": "Forecast",
                "victim": "Kasper", "morale": 28}
    assert "backfired on them" in battle_line(self_hit)
    assert battle_line({"kind": "heal", "who": "Nadia", "morale": 0}) == \
        "Nadia is already fully rested."
    assert line({"kind": "time", "week": 13, "left": 0}) == "Week 13 is done."


def test_walking_past_a_solved_problem_is_not_held_against_you():
    camp, _ = Campaign.new("mette", seed=2)
    camp.history.append({"problem": "surprise_audit", "type": "audit", "result": "won"})
    events = camp.avoid("surprise_audit")
    assert camp.avoided == [] and "solved it before" in line(events[0])


def test_a_head_fight_starts_with_a_full_bar():
    new()
    play._s.camp.unlocked.append("sales_floor")
    problem = do(action="challenge", head="sales_director")["state"]["battle"]["state"]["problem"]
    assert problem["scepticism"] == problem["max"] < 450


def test_the_screens_show_pairs_tiredness_and_readiness():
    new("jonas")
    play._s.camp.roster["rasmus"] = {"xp": 35}
    play._s.camp.fatigue["jonas"] = 2
    out = do(action="squad", ids=["jonas", "rasmus"])
    sq, hd = out["state"]["squad"], out["state"]["header"]
    assert [p["id"] for p in sq["pairs"]] == ["shop_floor"]
    jonas = next(c for c in sq["roster"] if c["id"] == "jonas")
    assert jonas["fatigue"]["label"] == "Tired" and jonas["fatigue"]["morale"] < 100
    assert 0 <= hd["readiness"]["value"] <= 100 and hd["readiness"]["label"]
    out = do(action="face", problem="late_granulate")
    opening = out["state"]["battle"]["state"]["opening"]
    assert [e["kind"] for e in opening] == ["tired_start", "pair"] and all(e["text"] for e in opening)


def test_the_product_in_the_browser_brief_features_customers_and_a_reload():
    out = new("jonas", seed=4)
    assert out["state"]["product"]["spots"] == ["product_board"] and out["state"]["header"]["product"] is None
    out = do(action="brief", brief="heath")
    p, hd = out["state"]["product"], out["state"]["header"]["product"]
    assert p["brief"]["name"] == "Heath Collection" and "product_sketch" in p["spots"] and hd["value"] == p["value"]
    slot = play._s.world.slot
    out = do(action="feature", id="safety_connectors")
    assert not out.get("error") and play._s.world.slot == slot + 2  # half a day of the office clock
    assert next(f for f in out["state"]["product"]["features"] if f["id"] == "safety_connectors")["on"]
    # Every risk line has the same risk as data, for the short line on the cards.
    for f in [*out["state"]["product"]["features"], *out["state"]["product"]["briefs"]]:
        assert len(f["risk_parts"]) == len(f["risks"])
        assert all({"kind", "label", "pct"} <= set(r) or {"kind", "title", "times"} <= set(r) for r in f["risk_parts"])
    assert do(action="feature", id="recycled_plastic")["error"].startswith("Needs")
    play._s.camp.week = 4
    from org_chart import product
    product.after_time(play._s.camp)
    out = do(action="decide", index=1)
    assert any("Product decision" in text for text in out["lines"]) and not out["state"]["product"]["decision"]
    back = json.loads(play.load(json.dumps(out["save"])))
    assert back["state"]["product"]["features"] == out["state"]["product"]["features"]
