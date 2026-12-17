"""Tests for branching conversations (org_chart/conversations.py, web/convos.py)
and recruiting in your own words (org_chart/pitches.py). tests/test_trust.py
would pass 300 lines, so these live here."""

import json
import sys
from pathlib import Path

import pytest

from org_chart import conversations as cv
from org_chart import outcomes, trust
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))

import play  # noqa: E402
import talk  # noqa: E402

EVERYONE = ["jonas", "freja", "amira", "mikkel", "soren", "lin", "mette", "birgitte",
            "rasmus", "nadia", "kasper", "priya"]


def full_team(seed=1):
    camp, _ = Campaign.new("mette", seed=seed)
    for cid in EVERYONE:
        camp.roster.setdefault(cid, {"xp": camp.spec.xp_for(5)})
    camp.squad = ["mette", "kasper", "freja", "soren"]
    return camp


def test_every_colleague_has_a_conversation_with_two_or_three_exchanges():
    convos = cv.load()
    assert sorted({c["who"] for c in convos.values()} - {"any"}) == sorted(EVERYONE)
    for key, c in convos.items():
        depth = 1 + any("to" in ch for n in c["nodes"].values() for ch in n["choices"])
        assert depth >= 2, key
        assert all(2 <= len(n["choices"]) <= 3 for n in c["nodes"].values()), key


def test_every_ending_is_a_valid_outcome():
    camp = full_team()
    for key, c in cv.load().items():
        for node in c["nodes"].values():
            for ch in node["choices"]:
                outcomes.check(camp, [{**e, "who": "kasper"} if e.get("who") == "self" else e
                                      for e in ch.get("effects") or []])


def test_offered_by_state_and_only_once_a_quarter():
    camp = full_team()
    assert cv.available(camp, "kasper", set(), "focused") is None
    assert cv.available(camp, "kasper", {"misfired"}, "focused") == "kasper_shaky_model"
    assert cv.available(camp, "kasper", set(), "stressed") == "kasper_shaky_model"
    assert cv.available(camp, "freja", {"benched"}, "focused") == "freja_meeting_storm"
    cv.start(camp, "kasper_shaky_model")
    cv.abandon(camp)
    assert cv.available(camp, "kasper", set(), "stressed") is None
    with pytest.raises(ValueError):
        cv.start(camp, "kasper_shaky_model")


@pytest.mark.parametrize("key", sorted(cv.load()))
def test_every_path_plays_to_the_end(key):
    c = cv.load()[key]

    def paths(node, taken):
        for i, ch in enumerate(c["nodes"][node]["choices"]):
            yield from (paths(ch["to"], taken + [i]) if "to" in ch else [taken + [i]])
    for path in paths(c["start"], []):
        camp = full_team()
        first = cv.start(camp, key, "kasper")
        assert first["say"] and first["choices"][0]["tone_label"]
        for i in path:
            out = cv.pick(camp, i)
        assert out["end"] and out["reply"] and out["reaction"] in ("pleased", "calm", "worried", "annoyed")
        assert all(line(e) for e in out["events"])
        assert cv._done_key(key, "kasper") in cv.state(camp)["done"] and cv.state(camp)["now"] is None
        assert camp.stats["quarter"]["outcomes"][-1]["source"] == f"convo:{key}"


def test_kasper_admits_the_model_is_shaky_and_mette_is_brought_in():
    camp = full_team()
    cv.start(camp, "kasper_shaky_model")
    mid = cv.pick(camp, 0)  # "Jumpy how?"
    assert "drift" in " ".join(mid["say"]) and not mid["end"]
    before = camp.readiness
    end = cv.pick(camp, 0)  # bring Mette in
    assert camp.readiness == before + 2
    assert trust.level(camp, "mette") == trust.start("mette") + 3
    assert any(e["kind"] == "lesson" for e in end["events"])


def test_blunt_choices_move_trust_by_personality():
    camp = full_team()
    cv.start(camp, "freja_meeting_storm")
    end = cv.pick(camp, 0)  # direct: blunt with Freja (-3), but cancelling meetings (+6)
    assert trust.level(camp, "freja") == trust.start("freja") + 3
    assert end["reaction"] == "pleased"


def test_the_map_offers_it_and_plays_it_through_play_do():
    play.new(json.dumps({"starter": "mette", "seed": 6}))
    s = play._s
    s.camp.roster["kasper"] = {"xp": s.camp.spec.xp_for(5)}
    s.world.positions["kasper"] = s.here
    s.world.moods["kasper"] = "stressed"
    opts = json.loads(talk.greet(who="kasper"))["options"]
    assert opts[0]["id"] == "convo:kasper_shaky_model" and opts[0]["tone_label"] == "Curious"
    assert len(opts) <= 6
    out = json.loads(play.do(json.dumps({"action": "convo", "id": "kasper_shaky_model"})))
    assert out["convo"]["person"]["name"] == "Kasper"
    out = json.loads(play.do(json.dumps({"action": "convo_pick", "choice": 0})))
    assert not out["convo"]["end"]
    saved = out["save"]
    play.load(json.dumps(saved))  # a reload in the middle keeps the conversation
    out = json.loads(play.do(json.dumps({"action": "convo_pick", "choice": 2})))
    assert out["convo"]["end"] and out["state"]["training"]["queued"]["problem"] == "shadow_chatbot"
    assert not json.loads(talk.greet(who="kasper"))["options"][0]["id"].startswith("convo:")


# -- recruiting in your own words (org_chart/pitches.py) ----------------------------

from org_chart import pitches  # noqa: E402


def sit_down(cid, seed=2):
    camp, _ = Campaign.new("mette", seed=seed)
    room = camp.spec.colleague_rooms[cid]
    if room not in camp.unlocked:
        camp.unlocked.append(room)
    camp.meet(cid)
    return camp


def test_pitch_lines_cover_every_value_shuffled_and_in_their_words():
    camp = sit_down("soren")
    opts = pitches.options(camp, "soren")
    assert sorted(o["value"] for o in opts) == sorted(["purpose", "pay", "flexibility", "growth"])
    assert all(o["label"] in ("Low-key", "Measured", "Big sell") and "{" not in o["text"] for o in opts)
    assert opts == pitches.options(camp, "soren")  # seeded: the same draw twice
    data = pitches.rules()["pitches"]["data_ai"]["growth"]["medium"]
    assert data == "You'd own the data pipeline from day one, and the model that runs on it."


def test_the_right_value_said_too_loudly_misses_a_cautious_person():
    camp = sit_down("soren")  # values purpose, likes a low-key pitch
    events = camp.pitch("purpose:high")
    assert camp.talk and any(e["kind"] == "pitch_tone" for e in events)
    assert "too good to be true" in line(events[-1]) and line(events[0]).startswith("You: “")
    assert trust.level(camp, "soren") == trust.start("soren") - 2
    opts = pitches.options(camp, "soren", ["purpose:high"])
    again = next(o for o in opts if o["value"] == "purpose")
    assert again["intensity"] != "high" and not again["disabled"]
    events = camp.pitch("purpose:low")
    assert any(e["kind"] == "recruited" for e in events) and "soren" in camp.roster
    assert trust.level(camp, "soren") == trust.start("soren") - 2 + 3  # pitched just right


def test_bare_values_still_recruit_and_wrong_values_grey_out():
    camp = sit_down("kasper")
    wrong = next(v for v in ("purpose", "pay", "flexibility", "growth")
                 if v != camp.spec.content.colleagues["kasper"].values)
    camp.pitch(f"{wrong}:medium")
    assert next(o for o in pitches.options(camp, "kasper", [f"{wrong}:medium"]) if o["value"] == wrong)["disabled"]
    assert any(e["kind"] == "recruited" for e in camp.pitch(camp.spec.content.colleagues["kasper"].values))
    with pytest.raises(ValueError):
        sit_down("jonas").pitch("growth:enormous")


def test_someone_cold_hears_one_pitch_fewer():
    camp, _ = Campaign.new("mette", seed=2)
    camp.stats["trust"] = {"lin": -60}
    camp.unlocked.append(camp.spec.colleague_rooms["lin"])
    camp.meet("lin")
    assert camp.talk["limit"] == camp.spec.pitches - 1
    wrong = [v for v in ("purpose", "pay", "flexibility", "growth") if v != camp.spec.content.colleagues["lin"].values]
    camp.pitch(wrong[0])
    events = camp.pitch(wrong[1])
    assert events[-1]["kind"] == "not_now"
