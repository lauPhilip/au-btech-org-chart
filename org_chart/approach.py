"""Who notices the player on the map and comes over, and who goes looking.

The browser decides who is close enough to notice the player's token; this
module decides who may then come over (at most once a day each, with a short
pause between visits, never a department head, never someone who said "not
now" until their wait is over) and, now and then, sends one character with a
reason to find the player. It is pure: no I/O beyond reading its rules, and
its only dice are seeded by the world's seed and the time and place, so the
same seed and the same walk give the same visits. Like ``World.tick`` it
returns event dicts, and ``line`` gives each one a written line.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources

import yaml

from . import trust
from .routines import path

KINDS = {"approached", "seeking", "gave_up"}


@dataclass(frozen=True)
class Rules:
    cooldown_slots: int
    per_day: int
    seek_chance: float
    seek_stride: int
    give_up: int
    reasons: dict
    lines: dict
    effects: dict = field(default_factory=dict)
    first_quiet_slots: int = 0


@lru_cache(maxsize=1)
def load_rules() -> Rules:
    text = resources.files("org_chart").joinpath("content", "approach.yaml").read_text("utf-8")
    raw = yaml.safe_load(text)
    return Rules(raw["cooldown_slots"], raw["per_day"], raw["seek_chance"], raw["seek_stride"],
                 raw["give_up"], raw["reasons"], raw["lines"], raw.get("effects", {}),
                 raw.get("first_quiet_slots", 0))


def clock(world) -> tuple[int, int]:
    """The world's time as (slot number, day number), counted from the start."""
    days, slots = len(world.site.days), len(world.site.slots)
    day = (world.week - 1) * days + world.day
    return day * slots + world.slot, day


def _won(camp, pid: str) -> bool:
    return any(h["problem"] == pid and h["result"] == "won" for h in camp.history)


def modes(camp, world) -> dict[str, str]:
    """Everyone who could come over right now, by how they would come:
    recruit (not on the team yet), recruited, or challenge (a problem)."""
    if camp.result or not camp.weeks_left:
        return {}
    out = {}
    for cid in world.site.routines:
        if cid in camp.spec.content.colleagues and trust.band(camp, cid)["id"] == "cold":
            continue  # someone Cold towards you keeps their distance (trust.py)
        if cid in camp.roster:
            out[cid] = "recruited"
        elif camp.can_meet(cid):
            out[cid] = "recruit"
    for rid, room in world.roamers.items():
        problem = world.site.roamers[rid].problem
        if room and camp.spec.problem_rooms.get(problem) in camp.unlocked and not _won(camp, problem):
            out[rid] = "challenge"
    return out


@dataclass
class Approaches:
    rules: Rules = field(default_factory=load_rules)
    last_any: int = -1000
    days: dict = field(default_factory=dict)  # who -> [day, visits that day]
    seeker: dict | None = None  # id, reason, room, since
    moved: bool = False  # the player has walked into another room since the quarter began

    def walked(self, room: str) -> None:
        """The player walked into ``room``: the quiet start of the quarter is over."""
        self.moved = True

    def quiet(self, now: int) -> bool:
        """The first slots of a new quarter, until the player has walked to
        another room: nobody comes over or goes looking yet."""
        return not self.moved and now < self.rules.first_quiet_slots

    def may_approach(self, who: str, now: int, day: int, seeking: bool = False) -> bool:
        if self.quiet(now):
            return False
        seen = self.days.get(who)
        if seen and seen[0] == day and seen[1] >= self.rules.per_day:
            return False
        return seeking or now - self.last_any >= self.rules.cooldown_slots

    def ready(self, camp, world) -> list[str]:
        now, day = clock(world)
        seeker = self.seeker["id"] if self.seeker else None
        return [who for who in modes(camp, world)
                if self.may_approach(who, now, day, seeking=who == seeker)]

    def met(self, world, who: str) -> None:
        """The player went up to ``who`` and talked: they will not come over
        again today."""
        now, day = clock(world)
        self.days[who] = [day, self.rules.per_day]
        if self.seeker and self.seeker["id"] == who:
            self.seeker = None

    def approach(self, camp, world, who: str) -> list[dict]:
        """``who`` noticed the player and comes over."""
        now, day = clock(world)
        mode = modes(camp, world).get(who)
        seeking = bool(self.seeker and self.seeker["id"] == who)
        if not mode or not self.may_approach(who, now, day, seeking):
            raise ValueError("nobody is coming over right now")
        seen = self.days.get(who)
        self.days[who] = [day, (seen[1] + 1 if seen and seen[0] == day else 1)]
        self.last_any = now
        reason = self.seeker["reason"] if seeking else ""
        if seeking:
            self.seeker = None
        return [{"kind": "approached", "id": who, "who": _name(world, who), "mode": mode,
                 "reason": reason}]

    # -- seeking -----------------------------------------------------------

    def reasons(self, camp, world, morale: dict) -> list[tuple[str, str, float]]:
        r, out = self.rules.reasons, []
        low = {c for c in camp.roster if morale.get(c, 100) < r["check_in"]["below"]}
        for who, mode in modes(camp, world).items():
            if mode == "challenge":
                out.append((who, "hunting", r["hunting"]["weight"]))
            elif mode == "recruit":
                chatty = world.moods.get(who) == "chatty"
                out.append((who, "curious", r["curious"]["weight"] * (r["curious"]["chatty"] if chatty else 1)))
            elif morale.get(who, 100) < r["low_morale"]["below"]:
                out.append((who, "low_morale", r["low_morale"]["weight"]))
            elif low - {who} and camp.spec.content.colleagues[who].discipline.value == "people":
                out.append((who, "check_in", r["check_in"]["weight"]))
            else:
                out.append((who, "news", r["news"]["weight"]))
        return out

    def after_slot(self, camp, world, here: str, morale: dict | None = None) -> list[dict]:
        """Call once after each world slot: move the seeker on, or maybe send one."""
        now, day = clock(world)
        if self.seeker:
            return self._walk_seeker(camp, world, here, now)
        if now - self.last_any < self.rules.cooldown_slots:
            return []
        rng = random.Random(f"{world.seed}:{now}:{here}")
        if rng.random() >= self.rules.seek_chance:
            return []
        options = [(w, who, why) for who, why, w in self.reasons(camp, world, morale or {})
                   if w > 0 and self.may_approach(who, now, day, True) and _room(world, who) != here]
        if not options:
            return []
        roll = rng.random() * sum(w for w, _, _ in options)
        for weight, who, why in options:
            roll -= weight
            if roll < 0:
                break
        self.seeker = {"id": who, "reason": why, "room": _room(world, who), "since": now}
        return [{"kind": "seeking", "id": who, "who": _name(world, who), "reason": why}]

    def _walk_seeker(self, camp, world, here: str, now: int) -> list[dict]:
        s = self.seeker
        who, name = s["id"], _name(world, s["id"])
        if who not in modes(camp, world) or _room(world, who) is None:
            self.seeker = None
            return []
        if now - s["since"] > self.rules.give_up:
            self.seeker = None
            return [{"kind": "gave_up", "id": who, "who": name}]
        walk = path(world.site, s["room"], here)
        s["room"] = walk[min(self.rules.seek_stride, len(walk) - 1)]
        if who in world.positions:
            world.positions[who] = s["room"]
        else:
            world.roamers[who] = s["room"]
        return []

    def drop_seeker(self) -> None:
        self.seeker = None

    # -- saving ------------------------------------------------------------

    def to_dict(self) -> dict:
        return {"last_any": self.last_any, "days": dict(self.days),
                "seeker": dict(self.seeker) if self.seeker else None, "moved": self.moved}

    @classmethod
    def from_dict(cls, data: dict | None) -> "Approaches":
        data = data or {}
        return cls(last_any=data.get("last_any", -1000), days=dict(data.get("days", {})),
                   seeker=dict(data["seeker"]) if data.get("seeker") else None,
                   moved=bool(data.get("moved", False)))


def _room(world, who: str) -> str | None:
    return world.positions.get(who) or world.roamers.get(who)


def _name(world, who: str) -> str:
    if who in world.site.routines:
        return world.site.routines[who].name
    return world.site.roamers[who].name


def line(event: dict) -> str:
    lines = load_rules().lines
    kind = event["kind"]
    if kind == "approached":
        return lines["approached"][event["mode"]].format(**event)
    if kind == "seeking":
        return lines["seeking"][event["reason"]].format(**event)
    return lines[kind].format(**event) if kind in lines else ""
