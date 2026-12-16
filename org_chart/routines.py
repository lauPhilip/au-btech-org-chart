"""The company site and how colleagues decide where to go next.

Every colleague is a small agent: a daily routine plus a few personality
drives, all read from ``content/site.yaml``. This module loads that file,
finds paths on the map and turns drives into weighted targets. It is pure
and has no randomness of its own; ``world.py`` owns the seeded generator.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources

import yaml

from .content import load as load_content

DRIVE_KINDS = {"linger", "avoid", "on_flag", "seek_lowest_morale", "shadow"}


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    at: str
    next: tuple[str, ...]
    scene: str = ""
    scenes: dict = field(default_factory=dict)

    def scene_at(self, slot: str) -> str:
        return self.scenes.get(slot, self.scene)


@dataclass(frozen=True)
class Drive:
    kind: str
    weight: float = 0.0
    rooms: tuple[str, ...] = ()
    flag: str = ""
    discipline: str = ""
    unless: str = ""
    below: int = 0


@dataclass(frozen=True)
class Routine:
    id: str
    name: str
    discipline: str
    home: str
    plan: dict
    drives: tuple[Drive, ...] = ()
    temper: dict = field(default_factory=dict)

    @property
    def avoids(self) -> tuple[str, ...]:
        return tuple(r for d in self.drives if d.kind == "avoid" for r in d.rooms)


@dataclass(frozen=True)
class Roamer:
    id: str
    name: str
    problem: str
    rooms: dict
    flag: str = ""
    chance: float = 0.0
    visitor: bool = False
    portrait: str = ""


@dataclass(frozen=True)
class Mood:
    id: str
    base: float
    recruit_bonus: float = 0.0
    rooms: dict = field(default_factory=dict)
    slots: dict = field(default_factory=dict)
    driven: float = 1.0
    low_morale: float = 1.0


@dataclass(frozen=True)
class Site:
    rooms: dict
    slots: tuple[str, ...]
    days: tuple[str, ...]
    routines: dict
    roamers: dict
    moods: dict
    stride: int = 2
    routine_weight: float = 3.0
    wander_weight: float = 1.0
    low_morale: int = 40
    mood_stickiness: float = 1.0


# -- loading -------------------------------------------------------------------

def _drive(raw: dict) -> Drive:
    raw = dict(raw)
    raw["rooms"] = tuple(raw.get("rooms", ()))
    return Drive(**raw)


def parse(raw: dict) -> Site:
    """Build a ``Site`` from the parsed YAML and check it against the content."""
    colleagues = load_content().colleagues
    site = Site(
        rooms={rid: Room(id=rid, name=r["name"], at=r["at"], next=tuple(r["next"]),
                         scene=r.get("scene", ""), scenes=dict(r.get("scenes") or {}))
               for rid, r in raw["rooms"].items()},
        slots=tuple(raw["slots"]),
        days=tuple(raw["days"]),
        routines={cid: Routine(id=cid, name=colleagues[cid].name,
                               discipline=colleagues[cid].discipline.value,
                               home=c["home"], plan=dict(c["routine"]),
                               drives=tuple(_drive(d) for d in c.get("drives", ())),
                               temper=dict(c.get("temper") or {}))
                  for cid, c in raw["colleagues"].items()},
        roamers={rid: Roamer(id=rid, **r) for rid, r in raw.get("roamers", {}).items()},
        moods={mid: Mood(id=mid, **m) for mid, m in raw["moods"].items()},
        stride=int(raw.get("stride", 2)),
        routine_weight=float(raw.get("routine_weight", 3)),
        wander_weight=float(raw.get("wander_weight", 1)),
        low_morale=int(raw.get("low_morale", 40)),
        mood_stickiness=float(raw.get("mood_stickiness", 1)),
    )
    validate(site)
    return site


@lru_cache(maxsize=1)
def load_site() -> Site:
    text = resources.files("org_chart").joinpath("content", "site.yaml").read_text("utf-8")
    return parse(yaml.safe_load(text))


def validate(site: Site) -> None:
    """Raise ``ValueError`` if the site points at rooms or problems that do not exist."""
    rooms = site.rooms
    for room in rooms.values():
        for other in room.next:
            if other not in rooms or room.id not in rooms[other].next:
                raise ValueError(f"{room.id} -> {other} is not a two-way door")
    for r in site.routines.values():
        used = [r.home, *r.plan.values(), *(x for d in r.drives for x in d.rooms)]
        if bad := [x for x in used if x not in rooms]:
            raise ValueError(f"{r.id}: unknown rooms {bad}")
        if set(r.plan) != set(site.slots):
            raise ValueError(f"{r.id}: the routine needs every slot")
        if kinds := {d.kind for d in r.drives} - DRIVE_KINDS:
            raise ValueError(f"{r.id}: unknown drives {sorted(kinds)}")
        if any(x in r.avoids for x in (r.home, *r.plan.values())):
            raise ValueError(f"{r.id}: the routine walks into a room they avoid")
    problems = load_content().problems
    for m in site.roamers.values():
        if m.problem not in problems:
            raise ValueError(f"{m.id}: unknown problem {m.problem!r}")
        if bad := [x for x in m.rooms.values() if x not in rooms]:
            raise ValueError(f"{m.id}: unknown rooms {bad}")


# -- the map -------------------------------------------------------------------

def distances(site: Site, start: str, avoid=()) -> dict[str, int]:
    """Steps from ``start`` to every reachable room, not passing through ``avoid``."""
    seen, queue = {start: 0}, deque([start])
    while queue:
        here = queue.popleft()
        for nxt in site.rooms[here].next:
            if nxt not in seen and nxt not in avoid:
                seen[nxt] = seen[here] + 1
                queue.append(nxt)
    return seen


def path(site: Site, start: str, goal: str, avoid=()) -> list[str]:
    """Shortest walk from ``start`` to ``goal``, around ``avoid`` if there is a way."""
    for blocked in (set(avoid) - {start, goal}, set()):
        back, queue = {start: None}, deque([start])
        while queue:
            here = queue.popleft()
            if here == goal:
                walk = [goal]
                while back[walk[-1]] is not None:
                    walk.append(back[walk[-1]])
                return walk[::-1]
            for nxt in site.rooms[here].next:
                if nxt not in back and nxt not in blocked:
                    back[nxt] = here
                    queue.append(nxt)
    raise ValueError(f"no way from {start} to {goal}")


def step_toward(site: Site, start: str, goal: str, avoid=()) -> str:
    walk = path(site, start, goal, avoid)
    return walk[min(site.stride, len(walk) - 1)]


def nearest(site: Site, start: str, rooms, avoid=()) -> str | None:
    dist = distances(site, start, avoid)
    reachable = [r for r in rooms if r in dist]
    return min(reachable, key=lambda r: dist[r]) if reachable else None


# -- drives --------------------------------------------------------------------

def drive_options(site: Site, who: Routine, positions: dict, morale: dict,
                  flags: set) -> list[tuple[str, float, dict | None]]:
    """Every room a colleague's drives pull toward: (room, weight, reason)."""
    here, options = positions[who.id], []
    for d in who.drives:
        if d.kind == "linger":
            target = here if here in d.rooms else nearest(site, here, d.rooms, who.avoids)
            if target:
                options.append((target, d.weight, None))
        elif d.kind == "on_flag" and d.flag in flags:
            target = nearest(site, here, d.rooms, who.avoids)
            if target:
                options.append((target, d.weight, {"drive": d.kind, "flag": d.flag}))
        elif d.kind == "seek_lowest_morale":
            low = [(morale[c], i, c) for i, c in enumerate(site.routines)
                   if c != who.id and c in morale and morale[c] < d.below]
            if low:
                target = min(low)[2]
                options.append((positions[target], d.weight,
                                {"drive": d.kind, "target": target}))
        elif d.kind == "shadow":
            target = _unsupervised(site, who, positions, d)
            if target:
                options.append((positions[target], d.weight,
                                {"drive": d.kind, "target": target}))
    return options


def _unsupervised(site: Site, who: Routine, positions: dict, d: Drive) -> str | None:
    """The nearest colleague of ``d.discipline`` with nobody else of ``d.unless`` there.

    The shadowing colleague does not count as supervision, so once they arrive
    they stay rather than walk off and come straight back.
    """
    dist = distances(site, positions[who.id], who.avoids)
    found = []
    for i, (cid, r) in enumerate(site.routines.items()):
        room = positions[cid]
        if r.discipline != d.discipline or room not in dist:
            continue
        watched = any(site.routines[o].discipline == d.unless and positions[o] == room
                      for o in site.routines if o not in (cid, who.id))
        if not watched:
            found.append((dist[room], i, cid))
    return min(found)[2] if found else None
