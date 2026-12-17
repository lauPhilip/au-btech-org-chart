"""The canteen for the campaign session in ``play.py``.

``org_chart/breaks.py`` decides what a break does to tiredness; this module
keeps the per-day and per-week limits in the session's extras (so they travel
with the save), gives the squad its morale for the next encounter through the
same boosts a good conversation gives (``effects.py``), and moves the office
clock on by the slots the break costs (``world_play.advance``).

It also runs the canteen's scenes (``org_chart/canteen.py`` and
``canteen_social.py``) as ``play.do`` actions, registered in ``play.ACTIONS``:

    game.do({action: "lunch_tables"})          who sits at which table
    game.do({action: "lunch_sit", table})       lunch at a table; one slot, once a day
    game.do({action: "coffee", choice, who})    fix (who), leave or grab
    game.do({action: "football", partner, rival, score})   one slot, once a day
    game.do({action: "friday"})                 the Friday bar: how everyone's week went
    game.do({action: "drink", who})             buy one person a drink, once a week
    game.do({action: "noticeboard"})            what is pinned up; no clock cost
    game.do({action: "noted", who})             hear what they say about a missed cake

``state.canteen`` (``snapshot``) says what the canteen offers right now.
Birthday cake is checked after walking and after each slot (``arrived``).
"""

from __future__ import annotations

import play_state as ps
import training
from world_play import advance, end_of_week

from org_chart import breaks, canteen
from org_chart import canteen_social as social
from org_chart.campaign_lines import line as camp_line


def taken(s) -> breaks.Taken:
    return breaks.Taken.from_dict(s.extras.breaks)


def view(s) -> list[dict]:
    """The two breaks and why either cannot be taken now, for the map."""
    return breaks.options(s.camp, s.world, s.here, taken(s))



def _boost(s, boosts: dict) -> None:
    for cid, amount in boosts.items():  # a top-up for the next encounter, never a stack
        s.extras.boosts[cid] = max(s.extras.boosts.get(cid, 0), amount)


def _slots(s, n: int) -> list[dict]:
    world_events = []
    for _ in range(n):
        world_events += advance(s)
    return world_events


def take(s, kind: str) -> tuple[list[dict], list[dict]]:
    """Take a break; returns (break events, the world's events while it lasted)."""
    done = taken(s)
    events, boosts, slots = breaks.take(s.camp, s.world, s.here, done, kind)
    s.extras.breaks = done.to_dict()
    _boost(s, boosts)
    return events, _slots(s, slots)


def said(event: dict) -> str:
    return breaks.line(event) if event["kind"] == "break" else camp_line(event)


def _person(s, cid: str) -> dict:
    return ps.colleague(s.camp, cid) | {"recruited": cid in s.camp.roster, "mood": s.world.moods[cid]}


def snapshot(s) -> dict:
    """What the canteen offers now, for the map and the scenes."""
    camp, world, here = s.camp, s.world, s.here
    football = social.football_view(camp, world, here)
    lunch = next(b for b in view(s) if b["kind"] == "lunch")
    st = canteen.state(camp)
    return {"here": here == canteen.rules()["room"], "lunch": {"why": lunch["why"], "cost": lunch["cost"]},
            "coffee": canteen.coffee_view(camp, world, here),
            "football": football | {"people": [_person(s, c) for c in football["people"]]},
            "friday": {"why": social.friday_why(camp, world, here),
                       "evening": world.site.days[world.day] == canteen.rules()["friday"]["day"]
                       and world.slot_name == canteen.rules()["friday"]["slot"]},
            "missed": sorted((st.get("missed") or {}).keys()), "birthday": st.get("birthday")}


def arrived(s) -> list[dict]:
    """Birthday cake: call after the player walks and after each slot."""
    if s.camp.result:
        return []
    return social.birthday(s.camp, s.world, s.here, training.ctx(s, {"source": "scene:birthday"}))


# -- actions (registered in play.ACTIONS) -------------------------------------------------

def _play():
    import play  # play.py imports this module, so import it when called
    return play


def _out(s, events, world_events=(), **extra) -> str:
    return _play()._reply(s, events, world_events, notes=[said(e) for e in events if said(e)], **extra)


def _ctx(s, source: str) -> dict:
    return training.ctx(s, {"source": f"scene:{source}"})


def _tables(s, req: dict) -> str:
    seated = canteen.tables(s.camp, s.world)
    pairs = [list(p.members) for p in canteen.frictions()]
    tables = [t | {"people": [_person(s, c) for c in t["people"]]} for t in seated]
    return _play()._reply(s, tables=tables, frictions=pairs)


def _sit(s, req: dict) -> str:
    done = taken(s)
    events, boosts, slots = canteen.sit(s.camp, s.world, s.here, done, int(req["table"]), _ctx(s, "lunch"))
    s.extras.breaks = done.to_dict()
    _boost(s, boosts)
    return _out(s, events, _slots(s, slots))


def _coffee(s, req: dict) -> str:
    if end_of_week(s.world) and req.get("choice") == "fix":
        raise ValueError(canteen.rules()["why"]["evening"])
    events, slots = canteen.coffee(s.camp, s.world, s.here, req.get("choice", ""), req.get("who", ""),
                                   _ctx(s, "coffee"))
    return _out(s, events, _slots(s, slots))


def _football(s, req: dict) -> str:
    events, slots = social.football(s.camp, s.world, s.here, req.get("partner", ""), int(req.get("score", 0)),
                                    req.get("rival", ""), _ctx(s, "football"))
    return _out(s, events, _slots(s, slots))


def _friday(s, req: dict) -> str:
    scene, events = social.friday(s.camp, s.world, s.here)
    scene["people"] = [p | _person(s, p["id"]) for p in scene["people"]]
    return _play()._reply(s, events, friday=scene)


def _drink(s, req: dict) -> str:
    return _out(s, social.drink(s.camp, s.world, s.here, req.get("who", ""), _ctx(s, "friday_bar")))


def _board(s, req: dict) -> str:
    return _play()._reply(s, board=social.board(s.camp, s.world))


def _noted(s, req: dict) -> str:
    return _play()._reply(s, said=social.missed_line(s.camp, req.get("who", ""), forget=True))


ACTIONS = {"lunch_tables": _tables, "lunch_sit": _sit, "coffee": _coffee, "football": _football,
           "friday": _friday, "drink": _drink, "noticeboard": _board, "noted": _noted}
