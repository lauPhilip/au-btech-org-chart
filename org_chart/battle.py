"""The turn-based encounter: your squad of colleagues against a problem.

The engine is pure Python with no I/O. Every turn returns a list of event
dicts; the terminal, the browser and the AI voices all read those events, so
the numbers never depend on how the game is shown. A seed makes every
encounter replayable.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import attacks, battle_save, relationships
from .content import ColleagueSpec, Content, Move, ProblemSpec
from .types import Discipline, effectiveness

MAX_MORALE = 100
MISFIRE_CHANCE = 1 / 3
BURNOUT_TICK = 10


@dataclass
class Colleague:
    spec: ColleagueSpec
    level: int = 1
    morale: int = MAX_MORALE
    out_turns: int = 0
    burnout: bool = False
    used: dict[str, int] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def discipline(self) -> Discipline:
        return self.spec.discipline

    @property
    def fainted(self) -> bool:
        return self.morale <= 0

    @property
    def can_act(self) -> bool:
        return not self.fainted and self.out_turns == 0

    @property
    def moves(self) -> list[str]:
        return self.spec.moves_at(self.level)

    def change_morale(self, amount: int) -> int:
        before = self.morale
        self.morale = max(0, min(MAX_MORALE, self.morale + amount))
        return self.morale - before


@dataclass
class Battle:
    content: Content
    squad: list[Colleague]
    phases: list[ProblemSpec]
    seed: int = 0
    scale: float = 1.0
    rng: random.Random = field(init=False)
    phase: int = 0
    scepticism: int = 0
    turn: int = 0
    active: int = 0
    credibility: float = 1.0
    frozen_move: str | None = None
    backlog: int = 0
    safeguard: bool = False
    burnout_guard: bool = False
    shield: bool = False
    result: str | None = None
    log: list[dict] = field(default_factory=list)
    bonds: list = field(default_factory=list)  # pairs that apply (relationships.py)
    opening: list[dict] = field(default_factory=list)  # events before the first turn

    def __post_init__(self) -> None:
        if not 1 <= len(self.squad) <= 4:
            raise ValueError("a squad has one to four colleagues")
        self.rng = random.Random(self.seed)
        self.scepticism = self._full_scepticism()
        self.safeguard = self.has(Discipline.COMPLIANCE)
        self.bonds = relationships.bonds_for([c.spec.id for c in self.squad],
                                             {c.spec.id: c.discipline for c in self.squad})

    @classmethod
    def start(cls, content: Content, squad: list[tuple[str, int]],
              problems: list[str] | str, seed: int = 0,
              scale: float = 1.0, tired: dict[str, int] | None = None) -> "Battle":
        """Start an encounter from colleague ids with levels and problem ids.
        ``scale`` shrinks or grows every phase's scepticism (heads, the AGM),
        and ``tired`` takes morale off tired colleagues before the first turn."""
        ids = [problems] if isinstance(problems, str) else list(problems)
        members = [Colleague(content.colleagues[cid], level) for cid, level in squad]
        battle = cls(content, members, [content.problems[p] for p in ids], seed, scale)
        events = []
        for c in battle.squad:
            if (tired or {}).get(c.spec.id):
                lost = -c.change_morale(-tired[c.spec.id])
                events.append({"kind": "tired_start", "who": c.name, "morale": c.morale,
                               "lost": lost})
        battle.opening = events + relationships.start(battle)
        battle.log = list(battle.opening)
        return battle

    def to_dict(self) -> dict:
        """A JSON-safe snapshot, so a battle in progress survives a reload."""
        return battle_save.to_dict(self)

    @classmethod
    def from_dict(cls, content: Content, data: dict) -> "Battle":
        return battle_save.from_dict(cls, content, data)

    # -- reading the state -------------------------------------------------

    @property
    def problem(self) -> ProblemSpec:
        return self.phases[self.phase]

    @property
    def current(self) -> Colleague:
        return self.squad[self.active]

    def has(self, discipline: Discipline) -> bool:
        return any(c.discipline == discipline and not c.fainted for c in self.squad)

    def _full_scepticism(self) -> int:
        return max(1, round(self.problem.scepticism * self.scale))

    def available_moves(self) -> list[Move]:
        moves = [m for m in (self.content.moves[i] for i in self.current.moves)
                 if not self._spent(m)]
        usable = [m for m in moves if m.id != self.frozen_move]
        # A colleague whose only move is frozen can still use it, so a
        # battle never stalls with no legal action.
        return usable or moves

    def _spent(self, move: Move) -> bool:
        return bool(move.uses) and self.current.used.get(move.id, 0) >= move.uses

    def can_swap_to(self, index: int) -> bool:
        return index != self.active and 0 <= index < len(self.squad) and self.squad[index].can_act

    # -- playing a turn ----------------------------------------------------

    def act(self, move: str | None = None, swap: int | None = None) -> list[dict]:
        """Play one turn: your action, then the problem's reply."""
        if self.result:
            raise RuntimeError(f"the encounter is over: {self.result}")
        events: list[dict] = []
        self.turn += 1
        if swap is not None:
            if not self.can_swap_to(swap):
                raise ValueError(f"cannot swap to colleague {swap}")
            self.active = swap
            events.append({"kind": "swap", "who": self.current.name})
        elif move is not None:
            if not self.current.can_act:
                raise ValueError(f"{self.current.name} cannot act this turn")
            events += self._use_move(move)
        elif not any(c.can_act for c in self.squad):
            events.append({"kind": "wait"})  # everyone is out: the turn passes
        else:
            raise ValueError("choose a move or a colleague to swap in")

        if self.scepticism <= 0:
            events += self._solve_phase()
        if not self.result:
            events += attacks.respond(self)
            events += self._end_turn()
        self.log += events
        return events

    def _use_move(self, move_id: str) -> list[dict]:
        if move_id not in self.current.moves:
            raise ValueError(f"{self.current.name} does not know {move_id}")
        if move_id == self.frozen_move and move_id not in [
                m.id for m in self.available_moves()]:
            raise ValueError(f"{move_id} is frozen")
        move = self.content.moves[move_id]
        if self._spent(move):
            raise ValueError(f"{move.name} has been used up this encounter")
        who = self.current
        who.used[move.id] = who.used.get(move.id, 0) + 1
        events: list[dict] = []
        chance = MISFIRE_CHANCE * relationships.factor(self, "misfire")
        if move.risky and not self.safeguard and self.rng.random() < chance:
            victim = self.rng.choice([c for c in self.squad if not c.fainted])
            lost = -victim.change_morale(-round(move.power * 0.4))
            return [{"kind": "misfire", "who": who.name, "move": move.name,
                     "victim": victim.name, "morale": lost}]
        if move.power:
            eff = effectiveness(move.discipline, self.problem.type)
            scale = (1 + 0.03 * who.level) * relationships.power(self, who, move)
            damage = round(move.power * eff * self.credibility * scale
                           * self.rng.uniform(0.9, 1.0))
            self.scepticism = max(0, self.scepticism - damage)
            events.append({"kind": "move", "who": who.name, "move": move.name,
                           "damage": damage, "effectiveness": eff,
                           "scepticism": self.scepticism})
        else:
            events.append({"kind": "move", "who": who.name, "move": move.name,
                           "damage": 0, "effectiveness": 1.0,
                           "scepticism": self.scepticism})
        if move.discipline == Discipline.FINANCE and self.frozen_move:
            events += self._thaw()
        events += self._apply_effects(move)
        return events

    def _apply_effects(self, move: Move) -> list[dict]:
        fx, events = move.effects, []
        if "heal" in fx:
            gain = self.current.change_morale(int(fx["heal"]))
            events.append({"kind": "heal", "who": self.current.name, "morale": gain})
        if "heal_squad" in fx:
            for c in self.squad:
                if not c.fainted:
                    c.change_morale(int(fx["heal_squad"]))
            events.append({"kind": "heal_squad", "morale": int(fx["heal_squad"])})
        if fx.get("cleanse") and any(c.burnout for c in self.squad):
            for c in self.squad:
                c.burnout = False
            events.append({"kind": "cleanse"})
        if fx.get("guard_burnout"):
            self.burnout_guard = True
        if fx.get("safeguard") and not self.safeguard:
            self.safeguard = True
            events.append({"kind": "safeguard", "move": move.name})
        if fx.get("thaw") and self.frozen_move:
            events += self._thaw()
        if fx.get("clear_backlog") and self.backlog:
            self.backlog = 0
            events.append({"kind": "backlog_cleared"})
        if fx.get("shield"):
            self.shield = True
        if fx.get("restore_credibility") and self.credibility < 1.0:
            self.credibility = 1.0
            events.append({"kind": "credibility_restored"})
        return events

    def _thaw(self) -> list[dict]:
        name = self.content.moves[self.frozen_move].name
        self.frozen_move = None
        return [{"kind": "thaw", "move": name}]

    def _solve_phase(self) -> list[dict]:
        events = [{"kind": "solved", "problem": self.problem.name}]
        if self.phase + 1 < len(self.phases):
            self.phase += 1
            self.scepticism = self._full_scepticism()
            self.backlog, self.frozen_move, self.credibility = 0, None, 1.0
            events.append({"kind": "phase", "problem": self.problem.name,
                           "type": self.problem.type.value})
        else:
            self.result = "won"
            events.append({"kind": "won"})
        return events

    def _end_turn(self) -> list[dict]:
        events: list[dict] = relationships.end_turn(self)
        for c in self.squad:
            if c.burnout and not c.fainted:
                lost = -c.change_morale(-BURNOUT_TICK)
                events.append({"kind": "burnout_tick", "who": c.name, "morale": lost})
            if c.out_turns:
                c.out_turns -= 1
        for c in self.squad:
            if c.fainted and not any(e.get("kind") == "faint" and e["who"] == c.name
                                     for e in self.log):
                events.append({"kind": "faint", "who": c.name})
        if all(c.fainted for c in self.squad):
            self.result = "lost"
            events.append({"kind": "lost"})
        elif not self.current.can_act:
            options = [i for i, c in enumerate(self.squad) if c.can_act]
            if options:
                self.active = options[0]
                events.append({"kind": "swap", "who": self.current.name, "forced": True})
            else:
                events.append({"kind": "wait"})
        return events
