"""Load the game's content files into plain dataclasses.

All game data lives in YAML under ``org_chart/content`` so a teacher can add
colleagues or problems without touching Python.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources

import yaml

from .types import Discipline, ProblemType

RANKS = ("junior", "specialist", "lead")
RANK_LEVELS = {"junior": 1, "specialist": 5, "lead": 10}


@dataclass(frozen=True)
class Move:
    id: str
    name: str
    discipline: Discipline
    power: int
    risky: bool = False
    uses: int = 0
    effects: dict = field(default_factory=dict)
    text: str = ""


@dataclass(frozen=True)
class ColleagueSpec:
    id: str
    name: str
    discipline: Discipline
    role: str
    quirk: str
    values: str
    moves: dict[str, str]
    portrait: str = ""

    def rank_for(self, level: int) -> str:
        rank = "junior"
        for name in RANKS:
            if level >= RANK_LEVELS[name]:
                rank = name
        return rank

    def moves_at(self, level: int) -> list[str]:
        """Move ids known at ``level``, plus the shared Coffee Break."""
        known = [self.moves[r] for r in RANKS if level >= RANK_LEVELS[r]]
        return known + ["coffee_break"]


@dataclass(frozen=True)
class Attack:
    name: str
    power: int
    effect: str = ""
    every: int = 1


@dataclass(frozen=True)
class ProblemSpec:
    id: str
    name: str
    type: ProblemType
    scepticism: int
    attacks: tuple[Attack, ...]
    portrait: str = ""
    scene: str = ""


@dataclass(frozen=True)
class HeadSpec:
    id: str
    name: str
    place: str
    phases: tuple[str, ...]
    portrait: str = ""


@dataclass(frozen=True)
class Content:
    moves: dict[str, Move]
    colleagues: dict[str, ColleagueSpec]
    problems: dict[str, ProblemSpec]
    heads: dict[str, HeadSpec]
    agm_rounds: int

    def problem_for_type(self, ptype: ProblemType) -> ProblemSpec:
        return next(p for p in self.problems.values() if p.type == ptype)


def _read(name: str) -> dict:
    text = resources.files("org_chart").joinpath("content", name).read_text("utf-8")
    return yaml.safe_load(text)


def _moves(raw: dict) -> dict[str, Move]:
    return {
        mid: Move(
            id=mid,
            name=m["name"],
            discipline=Discipline(m["discipline"]),
            power=int(m["power"]),
            risky=bool(m.get("risky", False)),
            uses=int(m.get("uses", 0)),
            effects=dict(m.get("effects") or {}),
            text=m.get("text", ""),
        )
        for mid, m in raw.items()
    }


def _colleagues(raw: dict) -> dict[str, ColleagueSpec]:
    return {
        cid: ColleagueSpec(
            id=cid,
            name=c["name"],
            discipline=Discipline(c["discipline"]),
            role=c["role"],
            quirk=c["quirk"],
            values=c["values"],
            moves=dict(c["moves"]),
            portrait=c.get("portrait", ""),
        )
        for cid, c in raw.items()
    }


def _problems(raw: dict) -> dict[str, ProblemSpec]:
    return {
        pid: ProblemSpec(
            id=pid,
            name=p["name"],
            type=ProblemType(p["type"]),
            scepticism=int(p["scepticism"]),
            attacks=tuple(Attack(**a) for a in p["attacks"]),
            portrait=p.get("portrait", ""),
            scene=p.get("scene", ""),
        )
        for pid, p in raw.items()
    }


@lru_cache(maxsize=1)
def load() -> Content:
    """Load and cross-check every content file. Cached after the first call."""
    raw_p = _read("problems.yaml")
    content = Content(
        moves=_moves(_read("moves.yaml")),
        colleagues=_colleagues(_read("colleagues.yaml")),
        problems=_problems(raw_p["problems"]),
        heads={
            hid: HeadSpec(id=hid, name=h["name"], place=h["place"],
                          phases=tuple(h["phases"]), portrait=h.get("portrait", ""))
            for hid, h in raw_p["heads"].items()
        },
        agm_rounds=int(raw_p["agm"]["rounds"]),
    )
    validate(content)
    return content


def validate(content: Content) -> None:
    """Raise ``ValueError`` if content files point at things that do not exist."""
    for c in content.colleagues.values():
        for rank in RANKS:
            if c.moves.get(rank) not in content.moves:
                raise ValueError(f"{c.id}: unknown {rank} move {c.moves.get(rank)!r}")
    for h in content.heads.values():
        for phase in h.phases:
            if phase not in content.problems:
                raise ValueError(f"{h.id}: unknown phase {phase!r}")
    covered = {p.type for p in content.problems.values()}
    missing = set(ProblemType) - covered
    if missing:
        raise ValueError(f"no problem for types: {sorted(t.value for t in missing)}")
