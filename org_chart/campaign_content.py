"""Load ``content/campaign.yaml``: the site, recruiting, time and experience.

Kept apart from ``content.py`` so the campaign can grow without touching the
battle content. Every reference is checked against the battle content.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources

import yaml

from .content import Content, load
from .types import ProblemType

VALUES = ("purpose", "pay", "flexibility", "growth")


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    opens: str  # "start" or the id of the head that unlocks it


@dataclass(frozen=True)
class CampaignSpec:
    content: Content
    quarter_weeks: int
    max_squad: int
    costs: dict[str, int]
    starters: tuple[str, ...]
    starter_level: int
    join_levels: tuple[int, ...]
    xp: dict[str, int]
    levels: dict[int, int]
    not_now_weeks: int
    pitches: int
    hints: dict[str, tuple[str, ...]]
    rooms: dict[str, Room]
    colleague_rooms: dict[str, str]
    problem_rooms: dict[str, str]
    head_rooms: dict[str, str]
    agm_room: str
    scale: dict[str, float] = field(default_factory=dict)
    fatigue: dict = field(default_factory=dict)  # tuning for fatigue.py
    readiness: dict = field(default_factory=dict)  # tuning for readiness.py

    def level_for(self, xp: int) -> int:
        """The level a colleague with ``xp`` total experience has reached."""
        return max([1] + [lvl for lvl, need in self.levels.items() if xp >= need])

    def xp_for(self, level: int) -> int:
        """The total experience a colleague starting at ``level`` has."""
        return 0 if level <= 1 else self.levels[level]

    def join_level(self, heads_beaten: int) -> int:
        return self.join_levels[min(heads_beaten, len(self.join_levels) - 1)]

    def scale_for(self, mode: str, key: str = "") -> float:
        """How much an encounter's scepticism is scaled: a head's own scale
        if it has one, else the scale for its mode (head, agm), else 1."""
        return self.scale.get(key, self.scale.get(mode, 1.0))

    def start_rooms(self) -> list[str]:
        return [r.id for r in self.rooms.values() if r.opens == "start"]

    def opened_by(self, head_id: str) -> list[str]:
        return [r.id for r in self.rooms.values() if r.opens == head_id]


def _read() -> dict:
    path = resources.files("org_chart").joinpath("content", "campaign.yaml")
    return yaml.safe_load(path.read_text("utf-8"))


@lru_cache(maxsize=1)
def load_campaign() -> CampaignSpec:
    """Load and cross-check the campaign file. Cached after the first call."""
    raw = _read()
    spec = CampaignSpec(
        content=load(),
        quarter_weeks=int(raw["quarter_weeks"]),
        max_squad=int(raw["max_squad"]),
        costs={k: int(v) for k, v in raw["costs"].items()},
        starters=tuple(raw["starters"]),
        starter_level=int(raw["starter_level"]),
        join_levels=tuple(int(x) for x in raw["join_level_by_heads"]),
        xp={k: int(v) for k, v in raw["xp"].items()},
        levels={int(k): int(v) for k, v in raw["levels"].items()},
        not_now_weeks=int(raw["not_now_weeks"]),
        pitches=int(raw["pitches_per_talk"]),
        hints={k: tuple(v) for k, v in raw["hints"].items()},
        rooms={rid: Room(rid, r["name"], r["opens"]) for rid, r in raw["rooms"].items()},
        colleague_rooms=dict(raw["colleague_rooms"]),
        problem_rooms=dict(raw["problem_rooms"]),
        head_rooms=dict(raw["head_rooms"]),
        agm_room=raw["agm_room"],
        scale={k: float(v) for k, v in (raw.get("scale") or {}).items()},
        fatigue=dict(raw["fatigue"]),
        readiness=dict(raw["readiness"]),
    )
    validate_campaign(spec)
    return spec


def validate_campaign(spec: CampaignSpec) -> None:
    """Raise ``ValueError`` if the campaign file points at things that do not exist."""
    c = spec.content
    gates = {"start"} | set(c.heads)
    for room in spec.rooms.values():
        if room.opens not in gates:
            raise ValueError(f"room {room.id}: unknown opener {room.opens!r}")
    checks = [("colleague", spec.colleague_rooms, c.colleagues),
              ("problem", spec.problem_rooms, c.problems),
              ("head", spec.head_rooms, c.heads)]
    for label, placed, known in checks:
        for key, room in placed.items():
            if key not in known:
                raise ValueError(f"unknown {label} {key!r}")
            if room not in spec.rooms:
                raise ValueError(f"{label} {key}: unknown room {room!r}")
    if spec.agm_room not in spec.rooms:
        raise ValueError(f"unknown AGM room {spec.agm_room!r}")
    if set(spec.colleague_rooms) != set(c.colleagues):
        raise ValueError("every colleague needs a room")
    if any(s not in c.colleagues for s in spec.starters):
        raise ValueError("unknown starter")
    for col in c.colleagues.values():
        if col.values not in VALUES or len(spec.hints.get(col.values, ())) < spec.pitches:
            raise ValueError(f"{col.id}: value {col.values!r} needs a hint per pitch")
    if bad := set(spec.scale) - {"problem", "head", "agm"} - set(c.heads):
        raise ValueError(f"scale: unknown keys {sorted(bad)}")
    if bad := set(spec.fatigue.get("rest_moves", {})) - set(c.moves):
        raise ValueError(f"fatigue: unknown rest moves {sorted(bad)}")
    if set(spec.readiness["solved"]) != {t.value for t in ProblemType}:
        raise ValueError("readiness: every problem type needs a 'solved' amount")
    needs = list(spec.levels.values())
    if needs != sorted(needs) or spec.starter_level not in spec.levels:
        raise ValueError("levels must rise and include the starter level")
