"""Tests for trust (org_chart/trust.py), personalities and talking with a tone.
The neighbouring test files are close to 300 lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

from org_chart import outcomes, trust
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402


def camp_with(*ids, starter="mette", seed=1):
    camp, _ = Campaign.new(starter, seed=seed)
    for cid in ids:
        camp.roster[cid] = {"xp": camp.spec.xp_for(5)}
    camp.squad = [starter, *ids][:4]
    return camp


def do(**req):
    return json.loads(play.do(json.dumps(req)))


def test_everyone_starts_at_their_personality_value():
    camp = camp_with()
    for cid in camp.spec.content.colleagues:
        assert trust.level(camp, cid) == trust.start(cid)
        assert -100 <= trust.level(camp, cid) <= 100
    assert trust.label(camp, "soren") == "Neutral" and trust.start("soren") < 0
    with pytest.raises(ValueError):
        trust.level(camp, "nobody")


def test_bands_read_from_cold_to_loyal():
    camp = camp_with()
    for value, want in ((-100, "Cold"), (-51, "Cold"), (-50, "Wary"), (0, "Neutral"),
                        (15, "Warm"), (49, "Warm"), (50, "Loyal"), (100, "Loyal")):
        camp.stats["trust"] = {"kasper": value}
        assert trust.label(camp, "kasper") == want
    assert trust.at_least(camp, "kasper", "warm") and not trust.at_least(camp, "jonas", "loyal")


def test_a_change_is_clamped_has_a_line_and_is_logged():
    camp = camp_with("kasper")
    events = trust.change(camp, "kasper", 999, "you backed his model")
    limit = trust.rules()["limit"]
    assert trust.level(camp, "kasper") == trust.start("kasper") + limit
    assert events[0]["kind"] == "trust_up" and "Kasper" in events[0]["text"]
    assert "you backed his model" in line(events[0])
    assert all(line(e) for e in events)
    camp.stats["trust"]["kasper"] = 99
    trust.change(camp, "kasper", 5, "again")
    assert trust.level(camp, "kasper") == 100
    assert trust.change(camp, "kasper", 5, "nothing left to give") == []
    log = camp.stats["quarter"]["trust"]
    assert [m["amount"] for m in log] == [limit, 1]


def test_crossing_a_band_says_so():
    camp = camp_with("freja")
    camp.stats["trust"] = {"freja": 12}
    events = trust.change(camp, "freja", 5, "you sent a message, not an invite")
    assert [e["kind"] for e in events] == ["trust_up", "trust_band"]
    assert "Warm" in line(events[1])
    events = trust.change(camp, "freja", -20, "you were blunt")
    assert events[0]["kind"] == "trust_down" and events[0]["amount"] == "-20"


def test_met_and_view_cover_recruited_and_met_colleagues():
    camp = camp_with("kasper")
    assert trust.met(camp) == ["mette", "kasper"]
    trust.meet(camp, "soren")
    view = trust.view(camp)
    assert set(view) == {"mette", "kasper", "soren"}
    assert view["soren"] == {"level": trust.start("soren"), "label": "Neutral", "band": "neutral",
                             "meaning": view["soren"]["meaning"], "recruited": False}


def test_trust_is_an_outcome_kind():
    camp = camp_with("kasper", "priya")
    events = outcomes.apply(camp, [{"kind": "trust", "who": "kasper", "amount": 10,
                                    "why": "you kept your promise"}], {"source": "task:x"})
    assert events[0]["kind"] == "trust_up" and trust.level(camp, "kasper") == trust.start("kasper") + 10
    events = outcomes.apply(camp, [{"kind": "trust", "who": "squad", "amount": -3, "why": "crunch"}])
    assert {e["id"] for e in events} == {"mette", "kasper", "priya"}
    assert camp.stats["quarter"]["outcomes"][-1]["kinds"] == ["trust"]
    for bad in ({"kind": "trust", "who": "kasper", "amount": 99, "why": "x"},
                {"kind": "trust", "who": "kasper", "amount": 5},
                {"kind": "trust", "who": "nobody", "amount": 5, "why": "x"}):
        with pytest.raises(ValueError):
            outcomes.apply(camp, [bad])


def test_trust_survives_a_save_and_old_saves_load():
    camp = camp_with("kasper")
    trust.change(camp, "kasper", 20, "lunch together")
    again = Campaign.from_dict(json.loads(json.dumps(camp.to_dict())))
    assert trust.level(again, "kasper") == trust.level(camp, "kasper")
    old = camp.to_dict()
    old["stats"].pop("trust")
    older = Campaign.from_dict(old)
    assert trust.level(older, "kasper") == trust.start("kasper")


def test_recruiting_and_approaching_mark_someone_as_met():
    camp = camp_with()
    room = camp.spec.colleague_rooms["jonas"]
    if room not in camp.unlocked:
        camp.unlocked.append(room)
    camp.meet("jonas")
    assert "jonas" in trust.met(camp)


def test_the_play_snapshot_carries_trust():
    out = json.loads(play.new(json.dumps({"starter": "jonas", "seed": 3})))
    assert out["state"]["trust"]["jonas"]["label"] == trust.label(play._s.camp, "jonas")
    out = do(action="outcome", source="test", title="a test",
             effects=[{"kind": "trust", "who": "jonas", "amount": 7, "why": "a test"}])
    assert out["state"]["trust"]["jonas"]["level"] == trust.start("jonas") + 7
    assert any("trusts you" in text for text in out["lines"])


# -- personalities (org_chart/personalities.py) -------------------------------------

from org_chart import personalities as pers  # noqa: E402
from org_chart.battle import Battle  # noqa: E402
from org_chart.content import load as load_content  # noqa: E402
from org_chart.lines import line as battle_line  # noqa: E402


def test_every_colleague_has_two_or_three_traits_and_one_quirk():
    people = pers.load()
    assert set(people) == set(load_content().colleagues)
    for p in people.values():
        assert 2 <= len(p.traits) <= 3 and p.quirk["name"] and p.quirk["text"]
        assert p.pitch in pers.INTENSITIES
    assert people["kasper"].traits == ("bold", "impatient")
    assert people["freja"].traits == ("introverted", "focused")


def test_tones_land_differently_for_different_people():
    assert pers.tone_delta("mette", "direct", False) > 0  # blunt earns her respect
    freja = pers.tone_delta("freja", "direct", False)
    assert freja < 0 and pers.reaction("freja", freja) == "worried"  # she withdraws
    assert pers.tone_delta("soren", "joking", False) < 0 < pers.tone_delta("soren", "joking", True)
    assert pers.reaction("rasmus", pers.tone_delta("rasmus", "direct", False)) == "pleased"
    assert pers.reaction("kasper", -5) == "annoyed"
    with pytest.raises(ValueError):
        pers.tone_delta("mette", "sarcastic", False)


def _fight(squad, problem, seed=1):
    return Battle.start(load_content(), squad, problem, seed=seed)


def test_quirks_only_fire_when_their_condition_holds():
    b = _fight([("kasper", 5)], "shadow_chatbot")
    k, fine_move = b.current, b.content.moves["forecast"]
    assert pers.power(b, k, fine_move) == 0.0  # full morale
    k.morale = 30
    assert pers.power(b, k, fine_move) == pytest.approx(0.1)
    assert pers.power(b, k, b.content.moves["data_cleanup"]) == 0.0  # not risky
    m = _fight([("mette", 5)], "shadow_chatbot")
    assert pers.power(m, m.current, m.content.moves["audit_trail"]) == pytest.approx(0.1)
    m = _fight([("mette", 5)], "legacy_erp")
    assert pers.power(m, m.current, m.content.moves["audit_trail"]) == 0.0
    p = _fight([("priya", 5)], "shadow_chatbot")
    assert pers.factor(p, "misfire") == 0.5 and pers.factor(p, "undercut") == 1.0


def test_a_tired_amira_starts_a_little_higher_and_it_reads_well():
    b = Battle.start(load_content(), [("amira", 5)], "rival_pitch", seed=1, tired={"amira": 20})
    quirk = [e for e in b.opening if e["kind"] == "quirk"]
    assert b.squad[0].morale == 85 and quirk and battle_line(quirk[0]).startswith("Amira")
    fresh = Battle.start(load_content(), [("amira", 5)], "rival_pitch", seed=1)
    assert not [e for e in fresh.opening if e["kind"] == "quirk"]


def test_team_cards_carry_personality_and_trust():
    play.new(json.dumps({"starter": "jonas", "seed": 2}))
    sq = json.loads(play.do(json.dumps({"action": "advance"})))["state"]["squad"]
    card = sq["roster"][0]
    assert card["person"]["traits"] == ["Creative", "Easy-going"]
    assert card["trust"]["label"] == "Neutral" and card["person"]["quirk"]["name"]


# -- talking with a tone (org_chart/dialogue_tone.py) --------------------------------

import talk  # noqa: E402
from org_chart import dialogue_tone as tone  # noqa: E402


def _office(*team, seed=6):
    play.new(json.dumps({"starter": "mette", "seed": seed}))
    c = play._s.camp
    for cid in team:
        c.roster[cid] = {"xp": c.spec.xp_for(5)}
        play._s.world.positions[cid] = play._s.here
    c.squad = ["mette", *team][:4]
    play._s.world.positions["mette"] = play._s.here
    return c


def _say(who, option):
    return json.loads(talk.reply(who=who, option=option))


def test_team_options_come_in_different_tones_in_the_players_words():
    _office("freja", "kasper", "soren")
    for who in ("freja", "kasper", "soren", "mette"):
        opts = json.loads(talk.greet(who=who))["options"]
        toned = [o for o in opts if "~" in o["id"]]
        assert 1 <= len(toned) <= 3 and opts[-1]["id"] == "leave"
        assert len({o["tone"] for o in toned}) == len(toned)
        assert all(o["tone_label"] in ("Warm", "Direct", "Curious", "Joking") for o in toned)
        assert all("{" not in o["text"] for o in opts)


def test_every_player_line_fills_for_every_situation():
    data = tone.load()["player"]["player"]
    values = {"name": "Freja", "problem": "the audit", "head": "the CTO", "weeks": "three",
              "me": "", "other": "Kasper", "who": "Kasper", "room": "canteen", "where": "here",
              "day": "Monday", "slot": "morning", "discipline": "Finance", "a": "", "b": ""}
    for topic in data.values():
        for lines in topic.values():
            for pool in lines.values():
                for text in pool:
                    assert "{" not in text.format(**values)


def test_blunt_freja_withdraws_and_blunt_mette_respects_it():
    _office("freja")
    out = _say("freja", "how~direct")
    assert out["reaction"] == "worried" and len(out["lines"]) == 1
    assert [o["id"] for o in out["options"]] == ["leave"]
    assert out["effects"][0] == {"type": "trust", "who": "freja", "amount": -3, "why": "you were blunt"}
    out = _say("mette", "how~direct")
    assert out["reaction"] == "pleased" and len(out["lines"]) == 2
    assert out["effects"][0]["amount"] == 4


def test_a_joke_with_soren_lands_only_once_he_trusts_you():
    camp = _office("soren")
    assert _say("soren", "news~joking")["effects"][0]["amount"] < 0
    camp.stats["trust"]["soren"] = 30
    play._s.world.tick(play._s.morale)  # a new slot: trust can move again
    out = _say("soren", "news~joking")
    assert out["reaction"] == "pleased" and out["effects"][0]["amount"] > 0


def test_trust_moves_once_per_slot_and_the_effect_applies():
    camp = _office("kasper")
    first = _say("kasper", "how~direct")
    again = _say("kasper", "team~direct")
    assert first["effects"][0]["type"] == "trust"
    assert not [e for e in again["effects"] if e["type"] == "trust"]
    out = do(action="effects", effects=first["effects"])
    assert trust.level(camp, "kasper") == trust.start("kasper") + 5
    assert any("Kasper trusts you a little more" in n for n in out["notes"])


def test_the_check_in_fits_the_situation():
    camp = _office("kasper")
    play._s.world.moods["kasper"] = "stressed"
    from org_chart.dialogue import Talk
    from org_chart.dialogue_scene import Scene
    t = Talk()
    scene = Scene.build(play._s.world, camp)
    assert tone.situation(scene, "kasper", t) == "stressed"
    camp.fatigue["kasper"] = 3
    assert tone.situation(Scene.build(play._s.world, camp), "kasper", t) == "exhausted"
