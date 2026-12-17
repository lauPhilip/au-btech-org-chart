"""How colleagues get on: pairs that help or hinder when they share a squad.

The pairs live in ``content/relationships.yaml``. Each pair has effect kinds
that the battle asks about at a few fixed points (a move's power, the misfire
chance, an undercut, the end of a turn and the start of the encounter), so a
new pair needs only YAML. Nothing here rolls dice: the battle's own seeded
generator is untouched.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import personalities
from .types import Discipline, ProblemType

if TYPE_CHECKING:
    from .battle import Battle, Colleague
    from .content import Move

KINDS = ("synergy", "friction")
EFFECTS = {"power", "against", "discipline", "members_only", "misfire", "safeguard",
           "undercut", "regen", "below", "start_morale"}


@dataclass(frozen=True)
class Pair:
    id: str
    name: str
    kind: str
    members: tuple[str, ...]
    effect: str
    effects: dict = field(default_factory=dict)
    partner: str | dict | None = None  # None, "any" or {"discipline": ...}

    def people(self, ids: list[str], disciplines: dict[str, Discipline]) -> list[str]:
        """The colleagues in ``ids`` this pair brings together, or [] if it
        does not apply to that squad."""
        if not all(m in ids for m in self.members):
            return []
        if self.partner is None:
            return list(self.members)
        others = [c for c in ids if c not in self.members]
        if isinstance(self.partner, dict):
            want = Discipline(self.partner["discipline"])
            others = [c for c in others if disciplines[c] == want]
        return list(self.members) + others if others else []


@dataclass(frozen=True)
class Bond:
    """A pair that applies in one encounter, with the people it joins."""
    pair: Pair
    people: tuple[str, ...]


def _read() -> dict:
    path = resources.files("org_chart").joinpath("content", "relationships.yaml")
    return yaml.safe_load(path.read_text("utf-8")) or {}


@lru_cache(maxsize=1)
def load_pairs() -> dict[str, Pair]:
    pairs = {pid: Pair(pid, p["name"], p["kind"], tuple(p["members"]), p["effect"],
                       dict(p.get("effects") or {}), p.get("partner"))
             for pid, p in _read().items()}
    validate(pairs)
    return pairs


def validate(pairs: dict[str, Pair]) -> None:
    from .content import load
    known = load().colleagues
    for p in pairs.values():
        if p.kind not in KINDS:
            raise ValueError(f"pair {p.id}: kind must be one of {KINDS}")
        if not p.members or any(m not in known for m in p.members):
            raise ValueError(f"pair {p.id}: unknown members {p.members}")
        if bad := set(p.effects) - EFFECTS:
            raise ValueError(f"pair {p.id}: unknown effects {sorted(bad)}")
        for t in p.effects.get("against", []):
            ProblemType(t)
        if "discipline" in p.effects:
            Discipline(p.effects["discipline"])
        if p.partner not in (None, "any") and not isinstance(p.partner, dict):
            raise ValueError(f"pair {p.id}: partner is 'any' or a discipline")


def bonds_for(ids: list[str], disciplines: dict[str, Discipline]) -> list[Bond]:
    """Every pair that applies to a squad of colleague ids."""
    out = []
    for pair in load_pairs().values():
        people = pair.people(ids, disciplines)
        if people:
            out.append(Bond(pair, tuple(people)))
    return out


def names(people: list[str]) -> str:
    return people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]


# -- hooks the battle calls ------------------------------------------------------

def _live(battle: "Battle", bond: Bond) -> bool:
    """A pair works while its named members, and one partner if it needs
    one, still have morale left."""
    alive = {c.spec.id for c in battle.squad if not c.fainted}
    partners = [p for p in bond.people if p not in bond.pair.members]
    return (all(m in alive for m in bond.pair.members)
            and (bond.pair.partner is None or any(p in alive for p in partners)))


def start(battle: "Battle") -> list[dict]:
    """Opening events for every pair, and the start-of-encounter effects."""
    events = []
    names_by_id = {c.spec.id: c for c in battle.squad}
    for bond in battle.bonds:
        fx, pair = bond.pair.effects, bond.pair
        if fx.get("safeguard"):
            battle.safeguard = True
        for pid in bond.people:
            if "start_morale" in fx:
                names_by_id[pid].change_morale(int(fx["start_morale"]))
        who = [names_by_id[p].name for p in bond.people]
        label = (f"{who[0]} and the squad" if pair.partner == "any" else names(who))
        events.append({"kind": "pair", "pair": pair.name, "who": label,
                       "friction": pair.kind == "friction", "effect": pair.effect})
    return events + personalities.start(battle)  # and each colleague's own quirk


def power(battle: "Battle", who: "Colleague", move: "Move") -> float:
    """The multiplier pairs put on one move's damage."""
    total = 1.0
    for bond in battle.bonds:
        fx = bond.pair.effects
        if "power" not in fx or not _live(battle, bond):
            continue
        if "against" in fx and battle.problem.type.value not in fx["against"]:
            continue
        if "discipline" in fx and move.discipline.value != fx["discipline"]:
            continue
        if fx.get("members_only") and who.spec.id not in bond.people:
            continue
        total += float(fx["power"])
    return total + personalities.power(battle, who, move)


def factor(battle: "Battle", kind: str) -> float:
    """The product of one multiplier kind (misfire, undercut) over live pairs."""
    total = 1.0
    for bond in battle.bonds:
        if kind in bond.pair.effects and _live(battle, bond):
            total *= float(bond.pair.effects[kind])
    return total * personalities.factor(battle, kind)


def end_turn(battle: "Battle") -> list[dict]:
    events = []
    for bond in battle.bonds:
        fx = bond.pair.effects
        if "regen" not in fx or not _live(battle, bond):
            continue
        low = [c for c in battle.squad if not c.fainted and c.morale < fx.get("below", 101)]
        if not low:
            continue
        target = min(low, key=lambda c: c.morale)
        gain = target.change_morale(int(fx["regen"]))
        if gain:
            helper = battle.content.colleagues[bond.pair.members[0]].name
            events.append({"kind": "regen", "who": target.name, "helper": helper,
                           "morale": gain})
    return events
