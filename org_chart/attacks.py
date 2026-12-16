"""How problems hit back. Kept apart from the battle loop so new problem
effects can be added in one place."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import relationships
from .content import Attack
from .types import Discipline, ProblemType, vulnerability

if TYPE_CHECKING:
    from .battle import Battle

BACKLOG_STEP = 6
CREDIBILITY_STEP = 0.2
MIN_CREDIBILITY = 0.5
OUTAGE_TURNS = 2


def choose(battle: "Battle") -> Attack:
    """Pick this turn's attack: a timed special when it is due, else a plain one."""
    attacks = battle.problem.attacks
    due = [a for a in attacks if a.every > 1 and battle.turn % a.every == 0]
    if due:
        return due[0]
    plain = [a for a in attacks if a.every == 1]
    return battle.rng.choice(plain) if plain else attacks[0]


def respond(battle: "Battle") -> list[dict]:
    """The problem's reply to the player's action."""
    target = battle.current
    attack = choose(battle)
    events: list[dict] = []

    if not target.can_act:
        # Nobody to hit this turn: the problem still applies squad-wide effects.
        events += _effect(battle, attack)
        battle.burnout_guard = False
        return events

    power = attack.power + (battle.backlog if attack.effect == "backlog" else 0)
    damage = power * vulnerability(target.discipline, battle.problem.type)
    if attack.effect == "leak" and _leak_exposed(battle):
        damage *= 2
    if battle.shield:
        damage /= 2
        battle.shield = False
    damage = round(damage * battle.rng.uniform(0.9, 1.1))
    lost = -target.change_morale(-damage)
    events.append({"kind": "attack", "problem": battle.problem.name,
                   "attack": attack.name, "who": target.name, "morale": lost,
                   "weak": vulnerability(target.discipline, battle.problem.type) > 1})
    events += _effect(battle, attack)
    battle.burnout_guard = False
    return events


def _leak_exposed(battle: "Battle") -> bool:
    return (battle.current.discipline == Discipline.DATA_AI
            and not battle.has(Discipline.COMPLIANCE))


def _effect(battle: "Battle", attack: Attack) -> list[dict]:
    effect = attack.effect
    if effect == "undercut":
        step = CREDIBILITY_STEP * relationships.factor(battle, "undercut")
        battle.credibility = max(MIN_CREDIBILITY, round(battle.credibility - step, 2))
        return [{"kind": "undercut", "credibility": battle.credibility}]
    if effect == "outage":
        battle.current.out_turns = OUTAGE_TURNS
        return [{"kind": "outage", "who": battle.current.name, "turns": OUTAGE_TURNS}]
    if effect == "freeze":
        moves = [battle.content.moves[m] for m in battle.current.moves]
        strongest = max(moves, key=lambda m: m.power)
        if strongest.power and battle.frozen_move != strongest.id:
            battle.frozen_move = strongest.id
            return [{"kind": "freeze", "move": strongest.name}]
        return []
    if effect == "backlog":
        battle.backlog += BACKLOG_STEP
        return [{"kind": "backlog", "backlog": battle.backlog}]
    if effect == "burnout":
        if battle.burnout_guard:
            return [{"kind": "burnout_blocked"}]
        for c in battle.squad:
            if not c.fainted:
                c.burnout = True
        return [{"kind": "burnout"}]
    return []


def agm_types(avoided: list[ProblemType], rounds: int, rng) -> list[ProblemType]:
    """The AGM throws back the problem types you avoided on the way up.

    If you avoided fewer types than there are rounds, the rest are drawn at
    random from the types you did face.
    """
    picked = list(dict.fromkeys(avoided))[:rounds]
    rest = [t for t in ProblemType if t not in picked]
    rng.shuffle(rest)
    return picked + rest[: rounds - len(picked)]
