"""The campaign: one quarter at Klods & Co. on the way to the spring trade fair.

You walk the site, win colleagues over, face problems in turn-based
encounters, beat the department heads to open the rest of the site and end
the quarter at the AGM. Like the battle, the campaign is pure and seeded, and
every action returns a list of event dicts. Battles are created here with
``Battle.start`` and handed back with ``finish_encounter``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import campaign_save, canteen_battle, fatigue, presentations, quarter_log, readiness, shocks, stories
from . import board, product, trust_effects
from .attacks import agm_types
from .battle import Battle
from .campaign_content import CampaignSpec, load_campaign
from .content import RANK_LEVELS
from .recruit import RecruitMixin
from .types import ProblemType


@dataclass
class Campaign(RecruitMixin):
    spec: CampaignSpec
    seed: int = 0
    rng: random.Random = field(init=False)
    roster: dict[str, dict] = field(default_factory=dict)  # id -> {"xp": n}
    squad: list[str] = field(default_factory=list)
    week: int = 0  # weeks spent
    location: str = ""
    unlocked: list[str] = field(default_factory=list)
    heads_beaten: list[str] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)  # every encounter fought
    avoided: list[str] = field(default_factory=list)  # problem type values
    not_now: dict[str, int] = field(default_factory=dict)  # id -> week free again
    talk: dict | None = None  # the negotiation in progress
    fatigue: dict[str, int] = field(default_factory=dict)  # id -> tiredness (fatigue.py)
    readiness: int = 0  # the product, 0 to 100 (readiness.py)
    stats: dict = field(default_factory=dict)  # counts for the final debrief
    stories: dict = field(default_factory=dict)  # id -> personal story state (stories.py)
    shocks: dict = field(default_factory=dict)  # active, done and log (shocks.py)
    training: dict = field(default_factory=dict)  # tasks, workshops, queued fight (outcomes.py)
    product: dict = field(default_factory=dict)  # brief, qualities, features (product.py)
    result: str | None = None
    pending: dict | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)

    @classmethod
    def new(cls, starter: str, seed: int = 0,
            spec: CampaignSpec | None = None) -> tuple["Campaign", list[dict]]:
        """Start a quarter with one starter colleague. Returns the campaign and
        its opening events."""
        spec = spec or load_campaign()
        if starter not in spec.starters:
            raise ValueError(f"{starter!r} is not a starter: pick from {spec.starters}")
        camp = cls(spec, seed)
        camp.unlocked = spec.start_rooms()
        camp.location = camp.unlocked[0]
        camp.roster[starter] = {"xp": spec.xp_for(spec.starter_level)}
        camp.squad = [starter]
        camp.readiness = int(spec.readiness["start"])
        who = spec.content.colleagues[starter]
        return camp, [{"kind": "start", "who": who.name, "weeks": spec.quarter_weeks}]

    # -- reading the state -------------------------------------------------

    @property
    def weeks_left(self) -> int:
        return max(0, self.spec.quarter_weeks - self.week)

    def level(self, cid: str) -> int:
        return self.spec.level_for(self.roster[cid]["xp"])

    def squad_levels(self) -> list[tuple[str, int]]:
        """The active squad in the form ``Battle.start`` takes."""
        return [(cid, self.level(cid)) for cid in self.squad]

    def faced_types(self) -> list[str]:
        return list(dict.fromkeys(h["type"] for h in self.history))

    def problems_here(self, room: str | None = None) -> list[str]:
        room = room or self.location
        return [p for p, r in self.spec.problem_rooms.items() if r == room]

    def _name(self, cid: str) -> str:
        return self.spec.content.colleagues[cid].name

    # -- guards and time ---------------------------------------------------

    def _check_open(self, needs_time: bool = True) -> None:
        if self.result:
            raise RuntimeError(f"the quarter is over: {self.result}")
        if self.talk:
            raise ValueError("finish the conversation first")
        if self.pending:
            raise ValueError("finish the encounter first")
        if needs_time and not self.weeks_left:
            raise ValueError("the quarter is over: only the AGM is left")

    def _spend(self, action: str) -> list[dict]:
        cost = self.spec.costs[action]
        if not cost:
            return []
        self.week = min(self.spec.quarter_weeks, self.week + cost)
        events = [{"kind": "time", "week": self.week, "left": self.weeks_left}]
        if not self.weeks_left:
            events.append({"kind": "quarter_over"})
        return events

    def _need_room(self, room: str) -> None:
        if room not in self.unlocked:
            raise ValueError(f"{self.spec.rooms[room].name} is still locked")

    # -- walking the site --------------------------------------------------

    def visit(self, room: str) -> list[dict]:
        """Walk to a room. Free, but the room must be open."""
        self._check_open(needs_time=False)
        if room not in self.spec.rooms:
            raise ValueError(f"unknown room {room!r}")
        self._need_room(room)
        self.location = room
        events = [{"kind": "visit", "room": self.spec.rooms[room].name}]
        for pid in self.problems_here(room):
            events.append({"kind": "problem_here",
                           "problem": self.spec.content.problems[pid].name})
        return events

    # -- the squad ---------------------------------------------------------

    def set_squad(self, ids: list[str]) -> list[dict]:
        """Choose who goes into encounters: one to four recruited colleagues."""
        self._check_open(needs_time=False)
        if not 1 <= len(ids) <= self.spec.max_squad or len(set(ids)) != len(ids):
            raise ValueError(f"a squad has one to {self.spec.max_squad} different colleagues")
        shocks.check_squad(self, ids)
        if any(cid not in self.roster for cid in ids):
            raise ValueError("only recruited colleagues can join the squad")
        self.squad = list(ids)
        return [{"kind": "squad", "names": ", ".join(self._name(c) for c in ids)}]

    # -- encounters ----------------------------------------------------------

    def face(self, problem_id: str) -> Battle:
        """Take on the problem in an open room. Hand the battle back with
        ``finish_encounter`` when it is over."""
        self._check_open()
        self._need_room(self.spec.problem_rooms[problem_id])
        return self._begin({"mode": "problem", "id": problem_id}, [problem_id])

    def avoid(self, problem_id: str) -> list[dict]:
        """Walk away from a problem. It costs no time, but the AGM remembers."""
        self._check_open(needs_time=False)
        self._need_room(self.spec.problem_rooms[problem_id])
        problem = self.spec.content.problems[problem_id]
        solved = any(h["problem"] == problem_id and h["result"] == "won" for h in self.history)
        if solved:
            # Already solved once: walking past it again is not held against you.
            quarter_log.avoided(self, problem_id, solved=True)
            return [{"kind": "avoided", "problem": problem.name, "solved": True}]
        self.avoided.append(problem.type.value)
        events = readiness.avoided(self, problem.name, problem.type.value)
        quarter_log.avoided(self, problem_id, solved=False)
        return [{"kind": "avoided", "problem": problem.name}] + events

    def challenge(self, head_id: str) -> Battle:
        """Take on a department head in their room."""
        self._check_open()
        if head_id in self.heads_beaten:
            raise ValueError(f"{head_id} is already won over")
        self._need_room(self.spec.head_rooms[head_id])
        phases = list(self.spec.content.heads[head_id].phases)
        return self._begin({"mode": "head", "id": head_id}, phases)

    def agm_types(self) -> list[ProblemType]:
        """The AGM's rounds: types you avoided and never beat come first, then
        types you never met, then the rest at random. Safe to call as a preview."""
        won = {h["type"] for h in self.history if h["result"] == "won"}
        avoided = [ProblemType(t) for t in dict.fromkeys(self.avoided) if t not in won]
        met = set(self.faced_types()) | {t.value for t in avoided}
        unmet = [t for t in ProblemType if t.value not in met]
        draw = random.Random(f"{self.seed}:agm")  # the same draw every time you ask
        draw.shuffle(unmet)
        return agm_types(avoided + unmet, self.spec.content.agm_rounds, draw)

    def agm(self) -> Battle:
        """The AGM: open once the boardroom is, or when the quarter runs out."""
        self._check_open(needs_time=False)
        if self.weeks_left and self.spec.agm_room not in self.unlocked:
            raise ValueError("the board will see you when the boardroom opens")
        types = self.agm_types()
        phases = [self.spec.content.problem_for_type(t).id for t in types]
        return self._begin({"mode": "agm", "id": "agm"}, phases)

    def _begin(self, pending: dict, phases: list[str]) -> Battle:
        # An outcome may queue a fight at its own strength (outcomes.py).
        scale = self.spec.scale_for(pending["mode"], pending["id"]) * float(pending.pop("scale", 1))
        if pending["mode"] == "agm":  # the board looks at how ready the product is
            scale *= readiness.agm_scale(self) * presentations.agm_scale(self) * trust_effects.agm_scale(self)
        scale *= shocks.scale(self, phases) * product.risk(self, phases, pending["mode"])  # shocks, brief, features
        battle = Battle.start(self.spec.content, self.squad_levels(), phases,
                              seed=self.rng.randrange(2**31), scale=scale,
                              tired=fatigue.tired_map(self))
        stories.prepare(self, battle)
        canteen_battle.prepare(self, battle)  # lunch tables and the coffee machine
        if pending["mode"] == "agm":  # colleagues whose story came true speak up
            battle.opening += (presentations.agm_lines(self) + stories.agm_lines(self, battle)
                               + board.opening(self, battle))
            battle.log = list(battle.opening)
        fatigue.note_start(self, battle)
        trust_effects.start(self, battle, pending["mode"])  # Loyal colleagues go in a little higher
        self.pending = {**pending, "battle": battle}
        return battle

    def finish_encounter(self, battle: Battle) -> list[dict]:
        """Score a finished battle: time, experience, promotions and unlocks."""
        if not self.pending or self.pending["battle"] is not battle:
            raise ValueError("this battle was not started by the campaign")
        if not battle.result:
            raise ValueError("the encounter is not over yet")
        mode, key = self.pending["mode"], self.pending["id"]
        self.pending = None
        won = battle.result == "won"
        if mode == "agm":
            self.result = "won" if won else "lost"
            quarter_log.encounter(self, battle, mode, key)
            return [{"kind": "agm_won" if won else "agm_lost"}]

        events: list[dict] = []
        for phase in battle.phases[: battle.phase + 1]:
            self.history.append({"problem": phase.id, "type": phase.type.value,
                                 "result": "won" if won or phase is not battle.problem
                                 else "lost"})
        name = (self.spec.content.heads[key].name if mode == "head"
                else self.spec.content.problems[key].name)
        events.append({"kind": "debrief", "problem": name, "result": battle.result})
        weeks_before = self.week
        events += self._spend(mode if mode == "head" else "encounter")
        events += fatigue.after_encounter(self, battle, self.week - weeks_before)
        events += readiness.after_encounter(self, battle, mode, key)
        reward = self.spec.xp[f"{mode}_{'won' if won else 'lost'}"]
        for member in battle.squad:
            if member.used:
                events += self._gain_xp(member.spec.id, reward)
        if mode == "head" and won:
            events += self._beat_head(key)
        events += stories.after_encounter(self, battle, mode, key, weeks_before)
        quarter_log.encounter(self, battle, mode, key)
        events += shocks.after_encounter(self, battle, mode, key, weeks_before)
        events += product.after_time(self)  # milestones, product decisions, customers
        return events + trust_effects.after_encounter(self, battle, mode)  # picked, benched, notice

    def _gain_xp(self, cid: str, amount: int) -> list[dict]:
        before = self.level(cid)
        self.roster[cid]["xp"] += amount
        after = self.level(cid)
        events = [{"kind": "xp", "who": self._name(cid), "xp": amount}]
        if after > before:
            events.append({"kind": "level_up", "who": self._name(cid), "level": after})
        spec = self.spec.content.colleagues[cid]
        for rank, at in RANK_LEVELS.items():
            if before < at <= after:
                move = self.spec.content.moves[spec.moves[rank]].name
                events.append({"kind": "promoted", "who": spec.name,
                               "rank": rank.capitalize(), "move": move})
        return events

    def _beat_head(self, head_id: str) -> list[dict]:
        self.heads_beaten.append(head_id)
        events = [{"kind": "head_beaten", "head": self.spec.content.heads[head_id].name}]
        for room in self.spec.opened_by(head_id):
            if room not in self.unlocked:
                self.unlocked.append(room)
                events.append({"kind": "unlocked", "room": self.spec.rooms[room].name})
        return events

    # -- save games ----------------------------------------------------------

    def to_dict(self) -> dict:
        """A JSON-safe snapshot, including a battle in progress."""
        return campaign_save.to_dict(self)

    @classmethod
    def from_dict(cls, data: dict, spec: CampaignSpec | None = None) -> "Campaign":
        return campaign_save.from_dict(cls, data, spec or load_campaign())
