"""Tests for the product: the brief, the five qualities behind readiness,
features and their risks, decisions, customer visits, milestones, the AGM
and the trade fair. The other test files are close to 300 lines, so these
live here."""

import pytest

from org_chart import outcomes, product, readiness, shocks
from org_chart import product_events as PE
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line
from org_chart.types import effectiveness

Q = product.QUALITIES


def new(brief="heath", starter="mette", seed=1):
    camp, _ = Campaign.new(starter, seed=seed)
    events = product.pick(camp, brief) if brief else []
    return camp, events


def hire(camp, *ids):
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(6)}


def play(b):
    """Type-aware play: the strongest move against this problem, swaps for a better fit."""
    while not b.result:
        if not b.current.can_act:
            ok = [i for i in range(len(b.squad)) if b.can_swap_to(i)]
            b.act(swap=ok[0]) if ok else b.act()
            continue
        t = b.problem.type
        best = lambda c: max(b.content.moves[m].power * effectiveness(b.content.moves[m].discipline, t) for m in c.moves)
        alt = [i for i in range(len(b.squad)) if b.can_swap_to(i) and best(b.squad[i]) > best(b.current) * 1.6]
        if alt and b.current.morale > 0:
            b.act(swap=max(alt, key=lambda i: best(b.squad[i])))
            continue
        b.act(move=max(b.available_moves(), key=lambda m: m.power * effectiveness(m.discipline, t)).id)
    return b


# -- the brief and the qualities --------------------------------------------------------

def test_the_product_file_loads_and_every_brief_weighs_every_quality():
    data = product.spec()
    assert set(data["briefs"]) == {"heath", "starter", "smart"}
    for b in data["briefs"].values():
        assert set(b["weights"]) == set(Q) and abs(sum(b["weights"].values()) - 1) < 1e-9
        assert 3 <= len(b["features"]) <= 5
    assert PE.spec()["decisions"] and PE.spec()["visitors"]


def test_picking_a_brief_turns_readiness_into_weighted_qualities():
    camp, events = new("starter")
    assert events[0]["kind"] == "product_brief" and "Starter Bucket" in line(events[0])
    q, w = camp.product["q"], product.weights(camp)
    assert q["cost"] > q["appeal"]  # a cheap set starts cheap
    assert camp.readiness == round(sum(w[k] * q[k] for k in Q))
    with pytest.raises(ValueError):
        product.pick(camp, "smart")  # once a quarter
    with pytest.raises(ValueError):
        product.pick(Campaign.new("mette")[0], "nonsense")


def test_without_a_brief_readiness_is_one_number_as_before():
    camp, _ = new(None)
    assert not product.active(camp) and camp.product == {}
    readiness.change(camp, 5, "task", "x")
    assert camp.readiness == 15 and product.agm_scale(camp) == 1.0


def test_a_plain_change_moves_every_quality_and_a_named_one_moves_one():
    camp, _ = new()
    before, q0 = camp.readiness, dict(camp.product["q"])
    ev = readiness.change(camp, 4, "task", "a task")
    assert all(camp.product["q"][k] == min(100, max(0, q0[k] + 4)) for k in Q)
    assert ev[0]["value"] == camp.readiness and abs(camp.readiness - before - 4) <= 1
    ev = readiness.change(camp, 0, "task", "a box", amounts={"appeal": 10})
    assert ev[0]["qualities"] == {"appeal": 10} and "appeal +10" in line(ev[0])


def test_solving_raises_the_qualities_its_type_touches_and_avoiding_lowers_them():
    camp, _ = new("smart")
    hire(camp, "birgitte", "rasmus", "kasper")
    camp.set_squad(["mette", "birgitte", "kasper", "rasmus"])
    q0 = dict(camp.product["q"])
    events = camp.finish_encounter(play(camp.face("surprise_audit")))
    ready = next(e for e in events if e["kind"] == "readiness")
    assert set(ready["qualities"]) == {"compliance", "safety"} and camp.product["q"]["compliance"] > q0["compliance"]
    q1 = dict(camp.product["q"])
    events = camp.avoid("crunch_week")
    assert camp.product["q"]["quality"] < q1["quality"] and camp.product["q"]["appeal"] == q1["appeal"]


# -- features ---------------------------------------------------------------------------

def test_features_need_disciplines_cost_appeal_when_cut_and_stop_at_three():
    camp, _ = new("heath")
    assert "Operations" in product.why_not(camp, "recycled_plastic")
    hire(camp, "rasmus", "jonas", "amira", "kasper")
    q0 = dict(camp.product["q"])
    events = product.add(camp, "recycled_plastic")
    assert events[0]["kind"] == "product_feature" and camp.product["q"]["appeal"] > q0["appeal"]
    product.add(camp, "safety_connectors")
    product.add(camp, "premium_box")
    assert "Cut one first" in product.why_not(camp, "ai_designed_sets")
    camp.fatigue["jonas"] = 3
    appeal = camp.product["q"]["appeal"]
    events = product.cut(camp, "premium_box")
    assert camp.product["q"]["appeal"] == appeal - 16 - 6 and camp.fatigue["jonas"] == 1
    assert "premium_box" in camp.product["cut"] and product.why_not(camp, "premium_box")
    assert all(line(e) for e in events)


def test_features_make_related_problems_harder_and_their_shocks_likelier():
    camp, _ = new("smart")
    hire(camp, "jonas", "kasper")
    base = product.risk(camp, ["shadow_chatbot"])
    product.add(camp, "app_companion")
    assert product.risk(camp, ["shadow_chatbot"]) > base and product.risk(camp, ["late_granulate"]) == 1.0
    assert product.risk(camp, ["shadow_chatbot"], "head") == product.risk(camp, ["shadow_chatbot"], "agm") == 1.0
    assert product.shock_weight(camp, "data_leak") == 9 and product.shock_weight(camp, "off_sick") == 1


def test_a_product_outcome_moves_one_quality_and_is_checked():
    camp, _ = new()
    q0 = camp.product["q"]["safety"]
    events = outcomes.apply(camp, [{"kind": "product", "quality": "safety", "amount": 6, "why": "tested"}])
    assert camp.product["q"]["safety"] == q0 + 6 and "tested" in line(events[0])
    for bad in ({"kind": "product", "quality": "speed", "amount": 2}, {"kind": "product", "quality": "cost", "amount": 40}):
        with pytest.raises(ValueError):
            outcomes.apply(camp, [bad])


# -- decisions, customers, milestones ----------------------------------------------------

def test_decisions_come_up_wait_for_you_and_are_made_for_you_if_left():
    camp, _ = new("heath")
    camp.week = 2
    events = product.after_time(camp)
    d = PE.decision(camp)
    assert d["id"] == "speed_or_test" and any(e["kind"] == "product_decision" for e in events)
    events = PE.decide(camp, 1)
    assert not PE.decision(camp) and any(e["kind"] == "lesson" for e in events)
    assert camp.product["decided"][0] == {"id": "speed_or_test", "week": 2, "choice": 1, "default": False}
    camp.week = 4
    product.after_time(camp)
    assert PE.decision(camp)["id"] == "cheaper_connectors"
    assert not PE.decision(camp)["options"][2]["open"] or "compliance" in product.disciplines(camp)
    camp.week = 6
    events = product.after_time(camp)
    assert camp.product["decided"][-1]["default"] and "Nobody decided" in line(events[0])


def test_smart_bricks_bring_the_childrens_data_decision():
    camp, _ = new("smart")
    camp.week = 3
    PE.decide(camp, 0) if product.after_time(camp) and PE.decision(camp)["id"] == "speed_or_test" else None
    product.after_time(camp)
    assert PE.decision(camp)["id"] == "kids_data"
    heath, _ = new("heath")
    assert "kids_data" not in [d for d in PE.spec()["decisions"] if PE._fits(heath, PE.spec()["decisions"][d].get("when"))]


def test_customers_visit_on_seeded_weeks_and_who_meets_them_matters():
    assert PE.visit_weeks(4) == PE.visit_weeks(4)
    camp, _ = new("starter", seed=4)
    hire(camp, "soren", "nadia")
    first = PE.visit_weeks(4)[0]
    camp.week = first
    events = product.after_time(camp)
    c = PE.customer(camp)
    assert c and any(e["kind"] == "customer" for e in events)
    good = [w for w in camp.roster if PE.score(camp, c["id"], w) >= 2]
    events = PE.meet(camp, good[0])
    assert events[0]["tier"] == "good" and camp.product["values"] and not PE.customer(camp)
    late, _ = new("starter", seed=4)
    late.week = first
    product.after_time(late)
    late.week = first + 2
    events = product.after_time(late)
    assert any(e["kind"] == "customer_left" for e in events) and all(line(e) for e in events)


def test_milestones_show_the_product_growing():
    camp, _ = new()
    assert product.milestone(camp) == 0
    camp.week = 4
    events = product.after_time(camp)
    assert product.milestone(camp) == 1 and events[0]["kind"] == "product_milestone"
    camp.week = 9
    assert [e["id"] for e in product.after_time(camp) if e["kind"] == "product_milestone"] == ["box"]


# -- the AGM, the fair and saves ------------------------------------------------------------

def test_the_board_pushes_on_a_valued_quality_that_is_weak():
    camp, _ = new("smart")
    camp.product["q"].update(compliance=10)
    product._sync(camp)
    assert "compliance" in product.weak_spots(camp)
    n = len(product.weak_spots(camp))
    assert readiness.agm_scale(camp) == pytest.approx(readiness.band(camp)["agm"] * product.spec()["agm"]["scale"] ** n)


def test_the_fair_is_seeded_and_reads_the_features():
    camp, _ = new("smart")
    assert PE.fair(camp) is None  # only after the AGM
    hire(camp, "jonas", "kasper")
    product.add(camp, "app_companion")
    camp.product["q"].update(compliance=20)
    camp.result = "won"
    f = PE.fair(camp)
    assert f == PE.fair(camp) and f["headline"].startswith("Smart Bricks")
    assert "Buyers liked the box but asked about the app's data." in f["remarks"]


def test_the_product_travels_with_the_save_and_old_saves_load():
    camp, _ = new("smart")
    hire(camp, "jonas", "kasper")
    product.add(camp, "app_companion")
    back = Campaign.from_dict(camp.to_dict())
    assert back.product == camp.product and back.readiness == camp.readiness
    old = camp.to_dict()
    del old["product"]
    assert Campaign.from_dict(old).product == {}


# -- balance -----------------------------------------------------------------------------

def sensible_quarter(seed, brief, starter):
    """Recruit, take problems in a planned order with a squad that fits each one,
    and run the product: helpful features, decisions that fit the brief, the
    right person for each customer."""
    camp, _ = new(brief, starter, seed)
    plan = ["surprise_audit", "late_granulate", "H:plant_manager", "shadow_chatbot", "legacy_erp",
            "H:cto", "rival_pitch", "quarterly_forecast", "H:sales_director", "crunch_week"]
    worth = lambda fx: sum(product.weights(camp)[k] * v for k, v in fx.items())
    i = 0
    while camp.weeks_left and i < 40:
        for cid in camp.spec.colleague_rooms:
            if camp.can_meet(cid):
                camp.meet(cid), camp.pitch(camp.spec.content.colleagues[cid].values)
        if d := PE.decision(camp):
            spec = PE.spec()["decisions"][d["id"]]["options"]
            score = lambda o: worth({f["quality"]: f["amount"] for f in spec[o["index"]]["effects"] if f["kind"] == "product"}) \
                - sum(1.5 * f["amount"] if f["kind"] == "fatigue" else 3 for f in spec[o["index"]]["effects"] if f["kind"] in ("fatigue", "fight"))
            PE.decide(camp, max((o for o in d["options"] if o["open"]), key=score)["index"])
        if c := PE.customer(camp):
            PE.meet(camp, max(camp.roster, key=lambda w: PE.score(camp, c["id"], w)))
        for f in product.brief(camp)["features"]:
            if len(camp.product["features"]) < 2 and not product.why_not(camp, f) \
                    and worth(product.spec()["features"][f]["qualities"]) > 0.5:
                product.add(camp, f)
        step = outcomes.queued(camp) and "queued" or plan[i % 10 if i < 10 else 2 + i % 7]
        i += step != "queued"
        head = step[2:] if step.startswith("H:") else None
        if head and (head in camp.heads_beaten or camp.spec.head_rooms[head] not in camp.unlocked or camp.weeks_left < 2):
            continue
        if not head and step != "queued" and camp.spec.problem_rooms[step] not in camp.unlocked:
            continue
        phases = (camp.spec.content.heads[head].phases if head else
                  [outcomes.queued(camp)["problem"] if step == "queued" else step])
        types = [camp.spec.content.problems[p].type for p in phases]
        fit = lambda cid: sum(effectiveness(camp.spec.content.colleagues[cid].discipline, t) for t in types) \
            + camp.level(cid) * 0.05 - camp.fatigue.get(cid, 0) * 0.2
        camp.set_squad(sorted([c for c in camp.roster if c not in shocks.sick(camp)], key=fit, reverse=True)[:4])
        b = outcomes.start_queued(camp) if step == "queued" else camp.challenge(head) if head else camp.face(step)
        camp.finish_encounter(play(b))
        i -= bool(head and head not in camp.heads_beaten)
    camp.finish_encounter(play(camp.agm()))
    return camp


@pytest.mark.parametrize("brief", ["heath", "starter", "smart"])
def test_every_brief_is_winnable_with_sensible_play(brief):
    quarters = [sensible_quarter(seed, brief, starter) for seed in range(4) for starter in ("jonas", "mette", "nadia")]
    assert sum(c.result == "won" for c in quarters) >= 6, brief
    assert all(c.product["decided"] for c in quarters)
