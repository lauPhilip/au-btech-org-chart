"""Tests for personal stories (stories.py) and mid-quarter shocks (shocks.py):
conditions, rewards, scheduling, effects, recovery and save games. The other
test files are near their size limit, so these live here."""

import json

import pytest

from org_chart import shocks, stories
from org_chart.campaign import Campaign
from org_chart.campaign_content import load_campaign
from org_chart.campaign_lines import line
from org_chart.debrief import summary


def team(*ids, starter="mette", seed=1):
    """A campaign with these colleagues recruited and in the squad."""
    camp = Campaign.new(starter, seed=seed)[0]
    camp.unlocked = list(camp.spec.rooms)
    for cid in ids:
        if cid not in camp.roster:
            camp.roster[cid] = {"xp": camp.spec.xp_for(6)}
    camp.squad = [starter, *[c for c in ids if c != starter]][:4]
    return camp


def fight(camp, problem="legacy_erp", result="won", used=None, head=None, misfire=False,
          safeguard=None):
    """Start an encounter, pretend it went as described and finish it."""
    battle = camp.challenge(head) if head else camp.face(problem)
    for c in battle.squad:
        c.used = dict((used or {}).get(c.spec.id, {}))
    if misfire:
        battle.log.append({"kind": "misfire", "who": "x", "move": "x", "victim": "x", "morale": 1})
    if safeguard is not None:
        battle.safeguard = safeguard
    battle.result = result
    return camp.finish_encounter(battle)


def kinds(events):
    return [e["kind"] for e in events]


# -- stories -----------------------------------------------------------------------

def test_every_colleague_has_a_valid_story():
    all_ = stories.load_stories()
    assert len(all_) == 12
    spec = load_campaign()
    for bad in ({"wins": True}, {"member": "bob"}, {"problem_type": "chaos"},
                {"streak": "kept_away", "fatigue_below": 3}):
        with pytest.raises(ValueError):
            stories.validate(bad, spec, "test")


def test_kaspers_model_needs_governance_and_no_misfire():
    camp = team("kasper")
    events = fight(camp, used={"kasper": {"auto_summarise": 1}}, safeguard=False)
    assert "story_progress" in kinds(events)
    assert stories.stage(camp, "kasper") == "progress"
    fight(camp, used={"kasper": {"auto_summarise": 1}}, safeguard=True, misfire=True)
    assert stories.stage(camp, "kasper") == "progress"
    events = fight(camp, used={"kasper": {"auto_summarise": 1}}, safeguard=True)
    assert "story_done" in kinds(events) and stories.stage(camp, "kasper") == "done"


def test_pairs_problems_heads_and_moves():
    camp = team("lin", "soren", "amira")
    fight(camp, "rival_pitch", used={"amira": {"discount": 1}})
    assert stories.stage(camp, "amira") != "done"  # discounted
    assert stories.stage(camp, "lin") == "progress"  # together, but without Lin's model
    fight(camp, "rival_pitch", used={"lin": {"cash_flow": 2}})
    assert stories.stage(camp, "lin") == "progress"  # her model, but not on the forecast
    fight(camp, "quarterly_forecast", used={"lin": {"cash_flow": 2}})
    assert stories.stage(camp, "lin") == "done"  # the forecast, Cash Flow twice, with Søren
    fight(camp, "rival_pitch", used={"amira": {"pitch": 2}})
    assert stories.stage(camp, "amira") == "done"
    camp = team("birgitte")
    fight(camp, "surprise_audit", used={"birgitte": {"contract_review": 2}})
    assert stories.stage(camp, "birgitte") == "progress"
    fight(camp, "surprise_audit", used={"birgitte": {"contract_review": 3}})
    assert stories.stage(camp, "birgitte") == "done"
    lost = team("rasmus")
    fight(lost, "late_granulate", result="lost")
    assert stories.stage(lost, "rasmus") == "progress"
    fight(lost, "late_granulate")
    assert stories.stage(lost, "rasmus") == "done"


def test_freja_needs_quiet_weeks_or_the_erp_fixed_properly():
    camp = team("freja")
    fight(camp, head="plant_manager", used={"freja": {"automated_tests": 3}})
    assert stories.stage(camp, "freja") == "active"  # a head fight is a meeting
    fight(camp, "legacy_erp", used={"freja": {"automated_tests": 1}})
    assert stories.stage(camp, "freja") == "progress"
    fight(camp, "legacy_erp", used={"freja": {"automated_tests": 2}}, misfire=True)
    assert stories.stage(camp, "freja") == "progress"
    fight(camp, "legacy_erp", used={"freja": {"automated_tests": 2}})
    assert stories.stage(camp, "freja") == "done"


def test_streaks_count_weeks_and_reset():
    camp = team("nadia", "freja")
    fight(camp, "crunch_week")
    assert stories.stage(camp, "nadia") == "active"
    fight(camp, "crunch_week")
    assert stories.stage(camp, "nadia") == "progress"
    camp.fatigue["freja"] = 3  # someone exhausted: the month starts again
    fight(camp, "crunch_week")
    assert camp.stories["nadia"]["run"] == 0
    camp.fatigue = {}
    for _ in range(4):
        fight(camp, "crunch_week")
    assert stories.stage(camp, "nadia") == "done"
    # Freja's weeks only count while she works, and a head fight resets them.
    bench = team("freja")
    bench.squad = ["mette"]
    fight(bench, "crunch_week")
    assert bench.stories["freja"]["run"] == 0
    bench.squad = ["mette", "freja"]
    fight(bench, "crunch_week")
    fight(bench, head="plant_manager", result="lost")
    assert bench.stories["freja"]["run"] == 0


def test_rewards_lead_early_or_a_level():
    camp = team("rasmus", "jonas")
    camp.roster["rasmus"]["xp"] = camp.spec.levels[8]
    camp.roster["jonas"]["xp"] = camp.spec.levels[5]
    events = fight(camp, "late_granulate", used={"jonas": {"root_cause": 1}})
    done = [e for e in events if e["kind"] == "story_done"]
    assert done and "Lean Line" in done[0]["reward"] and camp.stories["rasmus"]["lead"]
    battle = camp.face("late_granulate")
    assert "lean_line" in battle.squad[1].moves and battle.squad[1].level == 8
    saved = Campaign.from_dict(json.loads(json.dumps(camp.to_dict())))
    assert "lean_line" in saved.pending["battle"].squad[1].moves
    battle.result = "won"
    camp.finish_encounter(battle)
    for level in (4, 10):  # too junior for Lead, or already Lead: a level instead
        low = team("rasmus")
        low.roster["rasmus"]["xp"] = low.spec.levels[level]
        events = fight(low, "late_granulate")
        assert low.level("rasmus") == level + 1 and "level_up" in kinds(events)
        assert not low.stories["rasmus"].get("lead")


def test_agm_lines_and_debrief():
    camp = team("rasmus")
    fight(camp, "late_granulate")
    camp.week = camp.spec.quarter_weeks
    battle = camp.agm()
    said = [e for e in battle.opening if e["kind"] == "story_agm"]
    assert said and all(line(e) for e in said)
    assert any("Rasmus" in t for t in stories.debrief(camp))
    view = stories.view(camp)
    assert view["rasmus"]["stage"] == "done" and view["rasmus"]["beat"] == 3


# -- shocks ----------------------------------------------------------------------

def test_schedule_is_seeded_and_spaced():
    for seed in range(40):
        weeks = shocks.schedule(seed)
        assert weeks == shocks.schedule(seed) and 2 <= len(weeks) <= 3
        assert all(4 <= w <= 11 for w in weeks)
        assert all(b - a >= 2 for a, b in zip(weeks, weeks[1:]))
    assert len({tuple(shocks.schedule(s)) for s in range(40)}) > 5


def run_to(camp, week):
    events = []
    while camp.week < week:
        events += fight(camp, "crunch_week")
    return events


def test_shocks_hit_deterministically_and_announce():
    runs = []
    for _ in range(2):
        camp = team("nadia", "freja", "lin", seed=7)
        runs.append([e for e in run_to(camp, 12) if e["kind"] in shocks.KINDS])
    assert runs[0] == runs[1] and runs[0]
    hits = [e for e in runs[0] if e["kind"] == "shock"]
    assert len(hits) == len(shocks.schedule(7))
    assert all(e["respond"] and e["teaches"] and line(e).startswith("News:") for e in hits)


def only(monkeypatch, sid):
    data = shocks.load_shocks()["shocks"]
    monkeypatch.setattr(shocks, "_eligible", lambda camp, s, shock: s == sid and s not in
                        camp.shocks.get("done", []))
    return data[sid]


def test_off_sick_blocks_the_squad_and_people_moves_help(monkeypatch):
    only(monkeypatch, "off_sick")
    camp = team("nadia", "freja", "lin")
    shocks._hit(camp, camp.week)
    who = next(iter(shocks.sick(camp)))
    assert who not in camp.squad and camp.squad
    with pytest.raises(ValueError):
        camp.set_squad([who])
    camp.set_squad(["nadia"] if who != "nadia" else ["mette"])
    first = "nadia" if who != "nadia" else "mette"
    events = fight(camp, "crunch_week", used={first: {"one_to_one": 1}} if first == "nadia" else {})
    if first == "nadia":
        assert "shock_eased" in kinds(events) and "shock_over" in kinds(events)
    else:
        fight(camp, "crunch_week")
    assert not shocks.sick(camp)
    camp.set_squad([who])


def test_customer_cancel_resolves_or_costs_readiness(monkeypatch):
    only(monkeypatch, "customer_cancels")
    camp = team("amira")
    shocks._hit(camp, camp.week)
    before = camp.readiness
    events = fight(camp, "rival_pitch")
    assert "shock_resolved" in kinds(events)
    assert camp.readiness - before == 8 + 4  # the win, then the customer back
    late = team("amira")
    late.readiness = 50
    shocks._hit(late, late.week)
    fight(late, "crunch_week", result="lost")
    events = fight(late, "crunch_week", result="lost")
    over = [e for e in events if e["kind"] == "shock_over"]
    assert over and "-8" in over[0]["text"] and not late.shocks["active"]
    book = late.stats["quarter"]  # the debrief sees the shock and the readiness it cost
    assert book["readiness"][-1] == [late.week, late.readiness]
    assert book["shocks"][-1]["end"] == "expired"
    points = [p["value"] for p in summary(late)["panels"][2]["data"]]
    assert points[-1] == late.readiness  # the debrief's readiness line shows the drop
    assert camp.stats["quarter"]["stories"] == [{"who": "amira", "week": camp.week}]


def test_a_broken_machine_makes_the_factory_harder(monkeypatch):
    only(monkeypatch, "machine_breaks")
    camp = team("rasmus")
    calm = camp.face("late_granulate").scepticism
    camp.pending = None
    shocks._hit(camp, camp.week)
    assert camp.face("late_granulate").scepticism > calm
    camp.pending = None
    assert shocks.scale(camp, ["legacy_erp"]) == 1.0
    fight(camp, "crunch_week", used={"rasmus": {"five_whys": 1}})
    assert not camp.shocks["active"] and camp.shocks["log"][0]["end"] == "resolved"


def test_shocks_need_their_room():
    camp = Campaign.new("mette", seed=1)[0]
    data = shocks.load_shocks()["shocks"]
    assert not shocks._eligible(camp, "customer_cancels", data["customer_cancels"])
    assert not shocks._eligible(camp, "off_sick", data["off_sick"])
    assert shocks._eligible(camp, "data_leak", data["data_leak"])


def test_saves_keep_stories_and_shocks_and_old_saves_load(monkeypatch):
    only(monkeypatch, "off_sick")
    camp = team("nadia", "freja", "lin")
    fight(camp, "crunch_week")
    shocks._hit(camp, camp.week)
    data = json.loads(json.dumps(camp.to_dict()))
    back = Campaign.from_dict(data)
    assert back.stories == camp.stories and back.shocks == camp.shocks
    for key in ("stories", "shocks"):
        data.pop(key)
    old = Campaign.from_dict(data)
    assert old.stories == {} and old.shocks == {} and not shocks.sick(old)


def test_every_new_event_kind_has_a_line():
    for kind in stories.KINDS | shocks.KINDS:
        assert line({"kind": kind, "text": "Something happened.", "who": "Ann"})
