"""The living company: colleagues and problem characters roaming the site.

A ``World`` keeps the time (week, day, slot), where everyone is and how they
feel. ``tick()`` moves the clock on one slot and returns event dicts, like a
battle turn. It is pure and seeded, with no I/O, and knows nothing about the
battle or the campaign: morale and campaign flags come in as plain arguments.
"""

from __future__ import annotations

import random

from .routines import Site, drive_options, load_site, step_toward

DEFAULT_MOOD = "focused"


class World:
    def __init__(self, site: Site | None = None, seed: int = 0) -> None:
        self.site = site or load_site()
        self.seed = seed
        self.rng = random.Random(seed)
        self.week, self.day, self.slot = 1, 0, 0
        self.positions = {cid: r.home for cid, r in self.site.routines.items()}
        self.moods = {cid: DEFAULT_MOOD for cid in self.site.routines}
        self.roamers: dict[str, str | None] = {rid: None for rid in self.site.roamers}
        self.visiting: dict[str, bool] = {}
        self.flags: set[str] = set()
        self._roll_day()

    # -- reading the state -------------------------------------------------

    @property
    def slot_name(self) -> str:
        return self.site.slots[self.slot]

    @property
    def time(self) -> dict:
        return {"week": self.week, "day": self.site.days[self.day], "slot": self.slot_name}

    def where(self, who: str) -> str | None:
        return self.positions.get(who) or self.roamers.get(who)

    def who_is_in(self, room: str) -> list[str]:
        """Colleagues in ``room`` in roster order, then any problem characters."""
        people = [c for c, r in self.positions.items() if r == room]
        return people + [m for m, r in self.roamers.items() if r == room]

    def scene(self, room: str) -> str:
        return self.site.rooms[room].scene_at(self.slot_name)

    def recruit_bonus(self, who: str) -> float:
        return self.site.moods[self.moods[who]].recruit_bonus

    def encounter(self, room: str) -> dict:
        """What the player finds on walking into ``room``. Reads only; no dice."""
        spec = self.site.rooms[room]
        events = [{"kind": "walked_in", "room": room, "name": spec.name, "where": spec.at}]
        people = []
        for cid in self.who_is_in(room):
            if cid in self.site.routines:
                name, mood = self.site.routines[cid].name, self.moods[cid]
                people.append({"id": cid, "name": name, "mood": mood,
                               "recruit_bonus": self.recruit_bonus(cid)})
                events.append({"kind": "found", "id": cid, "who": name, "mood": mood})
        problem = roamer = None
        for rid in self.who_is_in(room):
            if rid in self.site.roamers:
                roamer, problem = rid, self.site.roamers[rid].problem
                events.append({"kind": "problem_here", "id": rid, "problem": problem,
                               "who": self.site.roamers[rid].name})
                break
        if len(events) == 1:
            events.append({"kind": "empty_room", "where": spec.at})
        return {"room": room, "name": spec.name, "scene": self.scene(room),
                "people": people, "roamer": roamer, "problem": problem,
                "events": events}

    # -- moving the clock --------------------------------------------------

    def tick(self, morale: dict | None = None, flags=()) -> list[dict]:
        """Advance one slot. ``morale`` maps colleague ids to 0-100; ``flags``
        are campaign facts such as backlog, visitors, budget_meeting, audit_week."""
        morale = dict(morale or {})
        self._advance()
        events = [{"kind": "time", **self.time}]
        given = set(flags)
        events += self._move_roamers(given)
        self.flags = given | ({"visitors"} if self._visitors_in() else set())
        before = dict(self.positions)
        driven: set[str] = set()
        for cid in self.site.routines:
            events += self._move(cid, morale, driven)
        events += self._meetings(before)
        events += self._moods(morale, driven)
        return events

    def _advance(self) -> None:
        self.slot += 1
        if self.slot == len(self.site.slots):
            self.slot, self.day = 0, self.day + 1
            if self.day == len(self.site.days):
                self.day, self.week = 0, self.week + 1
            self._roll_day()

    def _roll_day(self) -> None:
        self.visiting = {rid: m.chance > 0 and self.rng.random() < m.chance
                         for rid, m in self.site.roamers.items()}

    def _visitors_in(self) -> bool:
        return any(r and self.site.roamers[m].visitor for m, r in self.roamers.items())

    def _move_roamers(self, flags: set) -> list[dict]:
        events = []
        for rid, m in self.site.roamers.items():
            here = (m.flag in flags if m.flag else False) or self.visiting.get(rid, False)
            room = m.rooms.get(self.slot_name) if here else None
            was = self.roamers[rid]
            self.roamers[rid] = room
            if room == was:
                continue
            kind = "appeared" if was is None else "left" if room is None else "moved"
            event = {"kind": kind, "id": rid, "who": m.name, "problem": m.problem}
            if room:
                event.update(room=room, where=self.site.rooms[room].at)
            events.append(event)
        return events

    def _move(self, cid: str, morale: dict, driven: set) -> list[dict]:
        site, who = self.site, self.site.routines[cid]
        here = self.positions[cid]
        options = [(who.plan[self.slot_name], site.routine_weight, None)]
        options += drive_options(site, who, self.positions, morale, self.flags)
        options = [o for o in options if o[0] not in who.avoids]
        options.append(("", site.wander_weight, None))
        target, reason = self._pick(options)
        if not target:
            doors = [r for r in site.rooms[here].next if r not in who.avoids]
            target = self.rng.choice(doors) if doors else here
        events = []
        if reason and target != here:
            driven.add(cid)
            events.append(self._noticed(cid, reason, target))
        step = step_toward(site, here, target, who.avoids)
        if step != here:
            self.positions[cid] = step
            events.append({"kind": "moved", "id": cid, "who": who.name, "from": here,
                           "room": step, "where": site.rooms[step].at})
        return events

    def _pick(self, options: list) -> tuple[str, dict | None]:
        roll = self.rng.random() * sum(w for _, w, _ in options)
        for room, weight, reason in options:
            roll -= weight
            if roll < 0:
                return room, reason
        return options[-1][0], options[-1][2]

    def _noticed(self, cid: str, reason: dict, target: str) -> dict:
        event = {"kind": "noticed", "id": cid, "who": self.site.routines[cid].name,
                 "room": target, "where": self.site.rooms[target].at, **reason}
        if "target" in reason:
            event["target_name"] = self.site.routines[reason["target"]].name
        return event

    def _meetings(self, before: dict) -> list[dict]:
        events = []
        for cid, room in self.positions.items():
            if room == before[cid]:
                continue
            others = [o for o in self.site.routines
                      if o != cid and self.positions[o] == room == before[o]]
            if others:
                events.append({"kind": "met", "id": cid, "who": self.site.routines[cid].name,
                               "others": [self.site.routines[o].name for o in others],
                               "room": room, "where": self.site.rooms[room].at})
        return events

    def _moods(self, morale: dict, driven: set) -> list[dict]:
        events = []
        for cid, who in self.site.routines.items():
            room, weights = self.positions[cid], []
            for mid, m in self.site.moods.items():
                w = m.base * m.rooms.get(room, 1) * m.slots.get(self.slot_name, 1)
                w *= who.temper.get(mid, 1) * (m.driven if cid in driven else 1)
                if morale.get(cid, 100) < self.site.low_morale:
                    w *= m.low_morale
                if mid == self.moods[cid]:
                    w *= self.site.mood_stickiness
                weights.append((mid, w, None))
            mood = self._pick(weights)[0]
            if mood != self.moods[cid]:
                self.moods[cid] = mood
                events.append({"kind": "mood_changed", "id": cid, "who": who.name,
                               "mood": mood})
        return events

    # -- saving ------------------------------------------------------------

    def to_dict(self) -> dict:
        version, internal, gauss = self.rng.getstate()
        return {"seed": self.seed, "week": self.week, "day": self.day, "slot": self.slot,
                "positions": dict(self.positions), "moods": dict(self.moods),
                "roamers": dict(self.roamers), "visiting": dict(self.visiting),
                "flags": sorted(self.flags), "rng": [version, list(internal), gauss]}

    @classmethod
    def from_dict(cls, data: dict, site: Site | None = None) -> "World":
        world = cls(site, data["seed"])
        world.week, world.day, world.slot = data["week"], data["day"], data["slot"]
        world.positions = dict(data["positions"])
        world.moods = dict(data["moods"])
        world.roamers = dict(data["roamers"])
        world.visiting = dict(data["visiting"])
        world.flags = set(data["flags"])
        version, internal, gauss = data["rng"]
        world.rng.setstate((version, tuple(internal), gauss))
        return world

