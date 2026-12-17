"""The social side of the canteen: table football, the Friday bar, birthday
cake and the noticeboard.

Like ``canteen.py`` this is pure and seeded, keeps its state in
``camp.training["canteen"]`` and changes the quarter only through
``canteen.apply`` (the outcomes contract, trust included). The browser draws the scenes (web/canteen_scene.js).
"""

from __future__ import annotations

import random

from . import office_events, shocks, stories, trust_effects
from .approach import clock
from .canteen import apply, day_key, present, rules, say, state, trust, trust_level, voices
from .types import CHART, Discipline, ProblemType

KINDS = {"football", "friday_week", "unhappy_hint", "drink", "birthday_cake", "birthday_missed"}


def _why_here(camp, world, here: str) -> str:
    why = rules()["why"]
    if here != rules()["room"]:
        return why["room"]
    if camp.talk or camp.pending or camp.result:
        return why["busy"]
    return ""


# -- table football -------------------------------------------------------------------

def football_view(camp, world, here: str) -> dict:
    f, why = rules()["football"], rules()["why"]
    people = present(world)
    reason = _why_here(camp, world, here)
    if not reason and world.slot >= len(world.site.slots) - 1:
        reason = why["evening"]
    if not reason and state(camp).get("football") == clock(world)[1]:
        reason = why["football_day"]
    if not reason and not people:
        reason = why["football_nobody"]
    return {"why": reason, "people": people, "shots": int(f["shots"]), "seconds": int(f["seconds"])}


def football(camp, world, here: str, partner: str, score: int, rival: str = "",
             ctx: dict | None = None) -> tuple[list[dict], int]:
    """A game of table football with ``partner`` (and ``rival`` against you).
    ``score`` is the goals the player scored, 0 to the number of shots.
    Returns (events, clock slots)."""
    view, f = football_view(camp, world, here), rules()["football"]
    if view["why"]:
        raise ValueError(view["why"])
    if partner not in view["people"] or (rival and (rival not in view["people"] or rival == partner)):
        raise ValueError("pick someone who is in the canteen")
    score = max(0, min(int(f["shots"]), int(score)))
    state(camp)["football"] = clock(world)[1]
    verdict = rules()["lines"]["verdict"][min(score, len(rules()["lines"]["verdict"]) - 1)]
    who = camp._name(partner) + (f" against {camp._name(rival)}" if rival else "")
    events = [say("football", who=who, score=score, shots=int(f["shots"]), verdict=verdict)]
    effects = [trust(partner, int(f["trust"]) + score, rules()["whys"]["football"])]
    if rival:
        effects.append(trust(rival, f["rival_trust"], rules()["whys"]["football_rival"]))
        events += _ease(camp, partner, rival)
    return events + apply(camp, effects, ctx), int(f["slots"])


def _ease(camp, a: str, b: str) -> list[dict]:
    """Two colleagues with friction who played together get on better next time."""
    from .canteen import frictions
    for pair in frictions():
        if set(pair.members) == {a, b}:
            state(camp).setdefault("pairs", {})[pair.id] = {"how": "eased", "week": camp.week}
            names = [camp._name(m) for m in pair.members]
            return [say("pair_eased", pair=pair.id, a=names[0], b=names[1])]
    return []


# -- the Friday bar ----------------------------------------------------------------------

def _band(camp, cid: str) -> str:
    """How someone's week went, as far as they tell you: by how much they trust you."""
    f, level = rules()["friday"], trust_level(camp, cid)
    return "low" if level < int(f["low"]) else "good" if level >= int(f["high"]) else "fine"


def friday_why(camp, world, here: str) -> str:
    f, why = rules()["friday"], rules()["why"]
    if world.site.days[world.day] != f["day"] or world.slot_name != f["slot"]:
        return why["friday_not"]
    if reason := _why_here(camp, world, here):
        return reason
    if state(camp).get("friday") == world.week:
        return why["friday_done"]
    if not camp.roster:
        return why["friday_nobody"]
    return ""


def friday_people(camp, world) -> list[str]:
    """Who tells you about their week: team members in the canteen first, then
    a seeded few more from the team, at most ``most``."""
    here = [c for c in present(world) if c in camp.roster]
    rest = [c for c in camp.roster if c not in here]
    random.Random(f"{camp.seed}:friday:{world.week}").shuffle(rest)
    return (here + rest)[: int(rules()["friday"]["most"])]


def friday(camp, world, here: str) -> tuple[dict, list[dict]]:
    """Walk into the Friday bar. Returns the scene and its events, among them an
    ``unhappy_hint`` for anyone whose trust is low (for the trust module's notices)."""
    if why := friday_why(camp, world, here):
        raise ValueError(why)
    people, events = [], []
    all_stories = stories.load_stories()
    leaving = set(trust_effects.warned(camp))  # thinking of handing in their notice (docs/trust.md)
    for cid in friday_people(camp, world):
        band, v = _band(camp, cid), voices()[cid]
        lines = [v["week"][band]]
        stage = stories.stage(camp, cid)
        if cid in all_stories and stage in ("progress", "done"):
            lines.append(all_stories[cid].beats[stage])
        if band == "low":
            events.append({"kind": "unhappy_hint", "who": cid, "name": camp._name(cid), "text": v["unhappy"],
                           "leaving": cid in leaving})
            lines.append(v["unhappy"])
        events.append({"kind": "friday_week", "who": cid, "name": camp._name(cid), "text": lines[0]})
        note = rules()["lines"]["friday_leaving"].format(who=camp._name(cid)) if cid in leaving else ""
        people.append({"id": cid, "name": camp._name(cid), "band": band, "lines": lines, "note": note})
    return {"people": people, "week": world.week}, events


def drink(camp, world, here: str, who: str, ctx: dict | None = None) -> list[dict]:
    """Buy one person a drink: trust, and the bar is done for the week."""
    if why := friday_why(camp, world, here):
        raise ValueError(why)
    if who not in friday_people(camp, world):
        raise ValueError("they are not at the Friday bar")
    state(camp)["friday"] = world.week
    event = say("drink", who=camp._name(who), line=voices()[who]["drink"])
    return [event] + apply(camp, [trust(who, rules()["friday"]["drink_trust"], rules()["whys"]["drink"])], ctx)


# -- birthday cake ------------------------------------------------------------------------

def _birthday_today(world) -> dict | None:
    event = office_events.day_event(world.site, world.seed, world.week, world.day)
    if not event or event["id"] != rules()["birthday"]["event"]:
        return None
    if world.slot < world.site.slots.index(event["slots"][0]):
        return None
    by_name = {r.name: cid for cid, r in world.site.routines.items()}
    return {"who": by_name.get(event["who"]), "key": day_key(world)}


def birthday(camp, world, here: str, ctx: dict | None = None) -> list[dict]:
    """Check the day's birthday: cake if the player is in the canteen, and a
    missed cake noticed once the day is over. Call after walking and each slot."""
    b, st, events = rules()["birthday"], state(camp), []
    today = _birthday_today(world)
    last = st.get("birthday")
    if last and (not today or last["key"] != today["key"]):
        st["birthday"] = None
        if not last["done"] and last["who"]:
            who = last["who"]
            st.setdefault("missed", {})[who] = voices()[who]["missed"]
            events.append(say("birthday_missed", who=camp._name(who)))
            events += apply(camp, [trust(who, b["missed"], rules()["whys"]["missed"])], ctx)
    if not today or not today["who"]:
        return events
    if not st.get("birthday"):
        st["birthday"] = {"key": today["key"], "who": today["who"], "done": False}
    if here == rules()["room"] and not st["birthday"]["done"] and not camp.result:
        who = today["who"]
        st["birthday"]["done"] = True
        events.append(say("birthday_cake", who=camp._name(who)) | {"thanks": voices()[who]["cake"]})
        events += apply(camp, [{"kind": "morale", "who": who, "amount": int(b["morale"])},
                               trust(who, b["trust"], rules()["whys"]["cake"])], ctx)
    return events


def missed_line(camp, who: str, forget: bool = False) -> str:
    """What ``who`` says next time you meet, if you missed their cake."""
    missed = state(camp).get("missed") or {}
    return missed.pop(who, "") if forget else missed.get(who, "")


# -- the noticeboard ------------------------------------------------------------------------

def board(camp, world) -> dict:
    """What is pinned to the noticeboard this week: no clock cost."""
    t, r = rules()["board_text"], rules()["board"]
    rng = random.Random(f"{camp.seed}:board:{world.week}")
    week = [{"day": e["day"], "name": e["name"], "slot": e["slots"][0],
             "text": e["start"]} for e in office_events.week_schedule(world.site, world.seed, world.week)]
    strong = [(d, p) for d in Discipline for p in ProblemType if CHART[d][p] == 2.0]
    rumours = [rng.choice(t["rumour"]).format(discipline=d.label, type=p.label)
               for d, p in rng.sample(strong, min(int(r["rumours"]), len(strong)))]
    chance = rules()["signup_chance"]
    signup = []
    for cid in world.site.routines:
        level = trust_level(camp, cid)
        keen = chance.get(world.moods[cid], 0.5) + (0.3 if level >= rules()["friday"]["high"] else 0)
        if rng.random() < keen:
            signup.append(camp._name(cid))
    outsiders = [c for c in camp.spec.content.colleagues if c not in camp.roster]
    ads = []
    for cid in rng.sample(outsiders, min(int(r["ads"]), len(outsiders))):
        spec = camp.spec.content.colleagues[cid]
        room = camp.spec.rooms[camp.spec.colleague_rooms[cid]].name
        ads.append(t["ad"].format(discipline=spec.discipline.label, room=room,
                                  value=t["ad_value"][spec.values]))
    return {"title": t["title"], "labels": {k: t[k] for k in ("events", "news", "rumours", "signup", "ads")},
            "events": week, "quiet": t["quiet"], "news": [f"{n['title']}: {n['text']}" for n in shocks.view(camp)],
            "rumours": rumours, "signup": signup, "signup_none": t["signup_none"],
            "ads": ads, "ads_none": t["ads_none"], "week": world.week}
