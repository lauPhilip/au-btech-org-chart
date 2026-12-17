"""Breaks in the canteen for the campaign session in ``play.py``.

``org_chart/breaks.py`` decides what a break does to tiredness; this module
keeps the per-day and per-week limits in the session's extras (so they travel
with the save), gives the squad its morale for the next encounter through the
same boosts a good conversation gives (``effects.py``), and moves the office
clock on by the slots the break costs (``world_play.advance``).
"""

from __future__ import annotations

from org_chart import breaks
from world_play import advance


def taken(s) -> breaks.Taken:
    return breaks.Taken.from_dict(s.extras.breaks)


def view(s) -> list[dict]:
    """The two breaks and why either cannot be taken now, for the map."""
    return breaks.options(s.camp, s.world, s.here, taken(s))


def take(s, kind: str) -> tuple[list[dict], list[dict]]:
    """Take a break; returns (break events, the world's events while it lasted)."""
    done = taken(s)
    events, boosts, slots = breaks.take(s.camp, s.world, s.here, done, kind)
    s.extras.breaks = done.to_dict()
    for cid, amount in boosts.items():  # a top-up for the next encounter, never a stack
        s.extras.boosts[cid] = max(s.extras.boosts.get(cid, 0), amount)
    world_events = []
    for _ in range(slots):
        world_events += advance(s)
    return events, world_events
