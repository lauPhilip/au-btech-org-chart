"""Tests for the type chart, the content files and the battle engine."""

import random

import pytest

from org_chart import Battle, CHART, Discipline, ProblemType, effectiveness, load
from org_chart.attacks import agm_types
from org_chart.content import validate
from org_chart.lines import line, lines

D, P = Discipline, ProblemType


# -- type chart --------------------------------------------------------------

def test_chart_matches_concept_book():
    assert effectiveness(D.COMPLIANCE, P.AUDIT) == 2.0
    assert effectiveness(D.SALES, P.AUDIT) == 0.5
    assert effectiveness(D.DATA_AI, P.SHADOW_AI) == 0.5
    assert effectiveness(D.PEOPLE, P.BURNOUT_WAVE) == 2.0
    assert effectiveness(D.OPERATIONS, P.AUDIT) == 1.0


def test_every_problem_has_an_answer():
    for ptype in ProblemType:
        assert any(CHART[d][ptype] == 2.0 for d in Discipline), ptype


def test_every_discipline_wins_and_struggles_somewhere():
    for d in Discipline:
        values = CHART[d].values()
        assert 2.0 in values and 0.5 in values, d


# -- content -----------------------------------------------------------------

def test_content_loads_twelve_colleagues():
    content = load()
    assert len(content.colleagues) == 12
    assert {c.discipline for c in content.colleagues.values()} == set(Discipline)


def test_moves_unlock_by_rank():
    mette = load().colleagues["mette"]
    assert mette.moves_at(1) == ["audit_trail", "coffee_break"]
    assert mette.moves_at(5) == ["audit_trail", "risk_register", "coffee_break"]
    assert mette.rank_for(10) == "lead"


def test_validate_catches_unknown_phase():
    content = load()
    bad = content.heads["cto"].__class__(id="x", name="X", place="Y", phases=("nope",))
    broken = content.__class__(content.moves, content.colleagues, content.problems,
                               {"x": bad}, content.agm_rounds)
    with pytest.raises(ValueError):
        validate(broken)


# -- battle --------------------------------------------------------------------

def audit(squad, seed=1):
    return Battle.start(load(), squad, "surprise_audit", seed=seed)


def test_same_seed_same_encounter():
    def play(seed):
        b = audit([("kasper", 6), ("amira", 5)], seed)
        while not b.result:
            b.act(move=b.available_moves()[0].id)
        return b.log
    assert play(3) == play(3)


def test_strong_discipline_hits_harder():
    strong = audit([("mette", 1)]).act(move="audit_trail")[0]
    weak = audit([("amira", 1)]).act(move="pitch")[0]
    assert strong["damage"] > 2 * weak["damage"] * 0.9


def test_compliance_prevents_misfires():
    for seed in range(30):
        b = audit([("kasper", 6), ("mette", 1)], seed)
        assert all(e["kind"] != "misfire" for e in b.act(move="forecast"))


def test_ai_without_governance_misfires_sometimes():
    kinds = [audit([("kasper", 6), ("jonas", 1)], s).act(move="forecast")[0]["kind"]
             for s in range(60)]
    assert 5 < kinds.count("misfire") < 40


def test_model_audit_switches_on_safeguard():
    b = audit([("priya", 10)])
    assert not b.safeguard
    b.act(move="model_audit")
    assert b.safeguard


def test_coffee_break_runs_out():
    b = audit([("mette", 9)])
    b.act(move="coffee_break")
    b.act(move="coffee_break")
    assert "coffee_break" not in [m.id for m in b.available_moves()]
    with pytest.raises(ValueError):
        b.act(move="coffee_break")


def test_right_discipline_wins_and_wrong_one_loses():
    def play(squad, seed):
        b = audit(squad, seed)
        while not b.result:
            b.act(move=max(b.available_moves(), key=lambda m: m.power).id)
        return b.result
    covered = [("mette", 6), ("jonas", 6), ("lin", 6)]
    uncovered = [("amira", 6), ("mikkel", 6), ("jonas", 6)]
    assert sum(play(covered, s) == "won" for s in range(20)) >= 18
    assert sum(play(uncovered, s) == "lost" for s in range(20)) >= 18


def test_weak_colleague_takes_more_damage():
    hit_weak = [e for e in audit([("amira", 1)]).act(move="coffee_break")
                if e["kind"] == "attack"][0]
    assert hit_weak["weak"]


def test_freeze_locks_and_finance_thaws():
    b = Battle.start(load(), [("soren", 10)], "quarterly_forecast", seed=2)
    b.turn = 3  # the freeze comes every fourth turn
    b.act(move="coffee_break")
    assert b.frozen_move == "capital_plan"
    assert "capital_plan" not in [m.id for m in b.available_moves()]
    events = b.act(move="business_case")
    assert any(e["kind"] == "thaw" for e in events)
    assert b.frozen_move is None


def test_backlog_grows_until_operations_clears_it():
    b = Battle.start(load(), [("rasmus", 5)], "late_granulate", seed=4)
    b.act(move="coffee_break")
    b.act(move="coffee_break")
    assert b.backlog == 12
    b.act(move="kanban")
    assert b.backlog == 6  # cleared, then the next attack adds one step


def test_people_acting_first_blocks_burnout():
    b = Battle.start(load(), [("nadia", 1), ("jonas", 1)], "crunch_week", seed=5)
    b.turn = 1  # the wave comes every second turn
    events = b.act(move="one_to_one")
    assert any(e["kind"] == "burnout_blocked" for e in events)
    assert not any(c.burnout for c in b.squad)


def test_burnout_spreads_without_people():
    b = Battle.start(load(), [("jonas", 1), ("freja", 1)], "crunch_week", seed=5)
    b.turn = 1
    events = b.act(move="root_cause")
    assert any(e["kind"] == "burnout" for e in events)
    assert all(c.burnout for c in b.squad)
    assert any(e["kind"] == "burnout_tick" for e in events)


def test_outage_forces_a_swap():
    b = Battle.start(load(), [("jonas", 1), ("freja", 1)], "legacy_erp", seed=6)
    b.turn = 2  # the outage comes every third turn
    events = b.act(move="root_cause")
    assert any(e["kind"] == "outage" for e in events)
    assert b.current.name == "Freja"


def test_head_fight_moves_through_phases():
    b = Battle.start(load(), [("amira", 10), ("lin", 10)], ["rival_pitch",
                     "quarterly_forecast"], seed=8)
    while b.phase == 0 and not b.result:
        b.act(move="key_account")
    assert b.problem.name == "The quarterly forecast"
    assert b.scepticism == b.problem.scepticism


def test_losing_ends_the_encounter():
    b = audit([("amira", 1)], seed=9)
    while not b.result:
        b.act(move="coffee_break") if b.turn % 3 else b.act(move="pitch")
        if b.turn > 200:
            break
    assert b.result in {"won", "lost"}
    with pytest.raises(RuntimeError):
        b.act(move="pitch")


def test_invalid_actions_are_refused():
    b = audit([("mette", 1), ("kasper", 1)])
    with pytest.raises(ValueError):
        b.act(move="fine_tune")
    with pytest.raises(ValueError):
        b.act(swap=0)
    with pytest.raises(ValueError):
        b.act()


def test_agm_throws_back_avoided_types():
    picked = agm_types([P.SHADOW_AI, P.AUDIT], 3, random.Random(1))
    assert picked[:2] == [P.SHADOW_AI, P.AUDIT]
    assert len(set(picked)) == 3


# -- written lines -------------------------------------------------------------

def test_every_event_has_a_line():
    b = audit([("kasper", 6), ("amira", 5), ("nadia", 5)], seed=11)
    while not b.result and b.turn < 60:
        b.act(move=b.available_moves()[0].id)
    assert all(line(e) for e in b.log), [e for e in b.log if not line(e)]
    assert lines(b.log)


def test_scale_shrinks_every_phase():
    b = Battle.start(load(), [("amira", 10)], ["rival_pitch", "quarterly_forecast"],
                     seed=1, scale=0.5)
    assert b.scepticism == round(load().problems["rival_pitch"].scepticism * 0.5)
    b.scepticism = 1
    b.act(move="key_account")
    assert b.scepticism == round(b.problem.scepticism * 0.5)


def test_a_frozen_only_move_stays_usable():
    b = Battle.start(load(), [("soren", 1)], "quarterly_forecast", seed=3)
    b.current.used["coffee_break"] = 2
    b.frozen_move = "business_case"
    assert [m.id for m in b.available_moves()] == ["business_case"]
    b.act(move="business_case")


def test_turn_passes_when_nobody_can_act():
    b = Battle.start(load(), [("jonas", 1)], "legacy_erp", seed=2)
    b.current.out_turns = 2
    with pytest.raises(ValueError):
        b.act(move="root_cause")
    assert any(e["kind"] == "wait" for e in b.act())


def test_a_saved_battle_plays_on_the_same_way():
    import json

    def turns(b, n):
        out = []
        for _ in range(n):
            if b.result:
                break
            moves = b.available_moves()
            out.append(b.act(move=moves[b.turn % len(moves)].id) if b.current.can_act
                       else b.act())
        return out
    for seed in range(5):
        b = Battle.start(load(), [("kasper", 6), ("amira", 6), ("soren", 6)],
                         ["rival_pitch", "quarterly_forecast"], seed=seed, scale=0.6)
        turns(b, 4)
        copy = Battle.from_dict(load(), json.loads(json.dumps(b.to_dict())))
        assert copy.to_dict() == b.to_dict()
        assert turns(copy, 40) == turns(b, 40)
        assert copy.log == b.log


def test_heads_can_have_their_own_scale():
    from org_chart.campaign import Campaign
    from org_chart.campaign_content import load_campaign
    spec = load_campaign()
    assert spec.scale_for("head", "plant_manager") == spec.scale["head"]
    assert spec.scale_for("head", "sales_director") == spec.scale["sales_director"]
    assert spec.scale_for("problem", "surprise_audit") == 1.0
    camp, _ = Campaign.new("amira", seed=1)
    camp.unlocked.append("sales_floor")
    battle = camp.challenge("sales_director")
    assert battle.scale == spec.scale["sales_director"]
    from dataclasses import replace
    from org_chart.campaign_content import validate_campaign
    with pytest.raises(ValueError):
        validate_campaign(replace(spec, scale={"nobody": 0.5}))
