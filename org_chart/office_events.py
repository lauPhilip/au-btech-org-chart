"""Small office events that keep the site lively: cake, fire drills, a tour.

At most one event a working day and none twice in a week, drawn from
``content/office_events.yaml`` with its own seeded stream (seed, "office",
week), so the schedule never depends on the world's dice and the same seed
always gives the same week.

``World.tick`` takes flags but has no "pull people to a room" input, so
``apply`` is a thin wrapper to call right after each tick: it raises the
event's flags, draws a seeded share of colleagues one room nearer the event
and sets their mood. It returns event dicts like a tick does.

    world.tick(morale, flags + office_events.upcoming_flags(world))
    events += office_events.apply(world)
"""

from __future__ import annotations

import random

from .dialogue_content import SLOTS, load_dialogue
from .routines import path

KINDS = {"office_event", "office_event_over"}


def _spec() -> dict:
    return load_dialogue().office


def _fill(text: str, who: str | None) -> str:
    values = {**{k: "" for k in SLOTS}, "who": who or "", "a": "{a}", "b": "{b}"}
    return text.format(**values)


def day_event(site, seed: int, week: int, day: int) -> dict | None:
    """The event on ``day`` (0 = Monday) of ``week``, or None for a quiet day."""
    return week_plan(site, seed, week)[day]


def week_plan(site, seed: int, week: int) -> list:
    """One week of events, drawn together so no event happens twice a week."""
    spec, used, plan = _spec(), set(), []
    rng = random.Random(f"{seed}:office:{week}")
    for day_name in site.days:
        options = [(eid, ev) for eid, ev in spec["events"].items()
                   if day_name in ev.get("days", site.days) and eid not in used]
        if rng.random() >= spec["day_chance"] or not options:
            plan.append(None)
            continue
        roll = rng.random() * sum(ev["weight"] for _, ev in options)
        eid, ev = options[-1]
        for cand in options:
            roll -= cand[1]["weight"]
            if roll < 0:
                eid, ev = cand
                break
        used.add(eid)
        start = site.slots.index(rng.choice(ev["when"]))
        who = None
        if ev.get("about") == "colleague":
            who = site.routines[rng.choice(sorted(site.routines))].name
        plan.append(_event(site, eid, ev, week, day_name, start, who))
    return plan


def _event(site, eid: str, ev: dict, week: int, day_name: str, start: int, who) -> dict:
    return {"id": eid, "name": ev["name"], "room": ev["room"],
            "where": site.rooms[ev["room"]].at, "week": week, "day": day_name,
            "slots": list(site.slots[start:start + ev.get("lasts", 1)]), "who": who,
            "flags": list(ev.get("flags", ())), "start": _fill(ev["start"], who),
            "during": [_fill(t, who) for t in ev["during"]], "end": _fill(ev["end"], who),
            "overheard": [[_fill(t, who) for t in x] for x in ev.get("overheard", ())]}


def at(site, seed: int, week: int, day: int, slot: int) -> dict | None:
    event = day_event(site, seed, week, day)
    return event if event and site.slots[slot] in event["slots"] else None


def current(world) -> dict | None:
    """The event happening in the world's current slot, if any."""
    return at(world.site, world.seed, world.week, world.day, world.slot)


def week_schedule(site, seed: int, week: int) -> list[dict]:
    """Every event of one week, for a noticeboard or calendar."""
    return [e for d in range(len(site.days)) if (e := day_event(site, seed, week, d))]


def _next_time(world) -> tuple[int, int, int]:
    week, day, slot = world.week, world.day, world.slot + 1
    if slot == len(world.site.slots):
        slot, day = 0, day + 1
        if day == len(world.site.days):
            day, week = 0, week + 1
    return week, day, slot


def upcoming_flags(world) -> list[str]:
    """Flags for the slot the next ``tick`` moves into, to pass to that tick."""
    event = at(world.site, world.seed, *_next_time(world))
    return list(event["flags"]) if event else []


def apply(world) -> list[dict]:
    """Run the current office event on ``world`` after a tick. Changes only
    positions, moods and flags, and never uses the world's random generator."""
    site, events = world.site, []
    event = current(world)
    before = at(site, world.seed, world.week, world.day, world.slot - 1) if world.slot else None
    if before and (not event or event["id"] != before["id"]):
        events.append({"kind": "office_event_over", "id": before["id"], "name": before["name"],
                       "room": before["room"], "text": before["end"]})
    if not event:
        return events
    if site.slots[world.slot] == event["slots"][0]:
        events.append({"kind": "office_event", "id": event["id"], "name": event["name"],
                       "room": event["room"], "where": event["where"], "text": event["start"]})
    world.flags |= set(event["flags"])
    ev, room = _spec()["events"][event["id"]], event["room"]
    rng = random.Random(f"{world.seed}:office:pull:{world.week}:{world.day}:{world.slot}")
    for cid, r in site.routines.items():
        if rng.random() >= ev.get("draws", {}).get(r.discipline, ev["pull"]):
            continue
        avoid = () if ev.get("any_route") else r.avoids
        here = world.positions[cid]
        if room in avoid:
            continue
        if here != room:
            step = path(site, here, room, avoid)[1]
            world.positions[cid] = step
            events.append({"kind": "moved", "id": cid, "who": r.name, "from": here,
                           "room": step, "where": site.rooms[step].at, "drawn_by": event["id"]})
        mood = ev.get("mood")
        if mood and world.positions[cid] == room and world.moods[cid] != mood:
            world.moods[cid] = mood
            events.append({"kind": "mood_changed", "id": cid, "who": r.name, "mood": mood})
    return events


def line(event: dict) -> str:
    """The written line for office_event and office_event_over: its text."""
    return event.get("text", "")
