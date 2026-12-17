"""World time for the campaign session in ``play.py``.

The campaign counts weeks and the world counts slots (four a day, five days a
week). Walking on the map never moves the world: the office clock in the
browser (``web/clock.js``) asks for one slot at a time with the ``advance``
action while the player is on the map, so people come and go on their own
time, whatever room the player is in. The clock never ends the week: at
Friday evening it stops until an encounter or a department head spends the
week, and ``catch_up`` then moves the world to Monday morning of the
campaign's new week, so the two clocks always show the same week.
"""

from __future__ import annotations

import play_state as view
from org_chart import office_events
from org_chart.world import World
from org_chart.world_lines import line as world_line


def flags(s) -> list[str]:
    """Campaign facts the roaming colleagues react to."""
    camp, out = s.camp, []
    if not view._won(camp, "surprise_audit"):
        out.append("audit_week")
    if camp.avoided:
        out.append("backlog")
    if "finance_office" in camp.unlocked and not view._won(camp, "quarterly_forecast"):
        out.append("budget_meeting")
    return out


def tick(s) -> list[dict]:
    """One slot of the world, with the office's own events (cake, fire drills)."""
    events = s.world.tick(s.morale, flags(s) + office_events.upcoming_flags(s.world))
    return events + office_events.apply(s.world)


def catch_up(s) -> list[dict]:
    """Move the world to Monday morning of the campaign's current week."""
    events = []
    while s.world.week < s.camp.week + 1:
        events += tick(s)
    return events


def end_of_week(world: World) -> bool:
    return (world.day == len(world.site.days) - 1
            and world.slot == len(world.site.slots) - 1)


def advance(s) -> list[dict]:
    """The office clock moves the world on one slot, unless it is Friday
    evening. Whoever is looking for the player walks one room nearer, and
    someone may set off to look; their dice are seeded by the seed, the slot
    and the room the player is in."""
    if end_of_week(s.world):
        return []
    events = tick(s)
    events += s.approach.after_slot(s.camp, s.world, s.here, s.morale)
    # The arrival line belongs to walking in, not to the clock: a slot only
    # updates who is here now.
    s.room_lines = [world_line(e) for e in s.world.encounter(s.here)["events"] if e["kind"] != "walked_in"]
    return events


def clock(s) -> dict:
    """What the browser's clock needs: where in the day the world is, and
    whether the week has run out of slots."""
    world = s.world
    return {"slot": world.slot, "slots": len(world.site.slots), "day": world.day,
            "days": len(world.site.days), "stopped": end_of_week(world)}
