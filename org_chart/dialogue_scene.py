"""A read-only snapshot of the office for the dialogue system.

``Scene`` copies what talking needs from a ``World`` and, if there is one, a
``Campaign``: the time, who is where and how they feel, the team, what has
been beaten or avoided, and morale. Building a scene never touches either
object's random generator, so talking can never change what happens next.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import stories, trust
from .campaign_content import CampaignSpec, load_campaign
from .dialogue_content import Dialogue, load_dialogue
from .routines import load_site
from .types import CHART, STRONG, Discipline, ProblemType


@dataclass
class Scene:
    seed: int
    week: int
    day: str
    slot: str
    positions: dict
    moods: dict
    roamers: dict
    roster: list = field(default_factory=list)
    heads_beaten: list = field(default_factory=list)
    history: list = field(default_factory=list)
    avoided: list = field(default_factory=list)
    unlocked: list = field(default_factory=list)
    not_now: dict = field(default_factory=dict)
    camp_week: int = 0
    weeks_left: int = 13
    morale: dict = field(default_factory=dict)
    recent: list = field(default_factory=list)  # recent event dicts from the front end
    office: dict | None = None  # the office event happening now, if any
    # What colleagues remember (dialogue_memory.py), copied from the campaign.
    encounters: list = field(default_factory=list)  # quarter_log entries, oldest first
    fatigue: dict = field(default_factory=dict)
    stories: dict = field(default_factory=dict)  # id -> story stage
    shocks: list = field(default_factory=list)  # the shocks in play
    joined: dict = field(default_factory=dict)  # id -> campaign week they were won over
    readiness: int | None = None
    trust: dict = field(default_factory=dict)  # id -> trust band (trust.py)

    @classmethod
    def build(cls, world, camp=None, morale=None, recent=(), office=None) -> "Scene":
        spec = load_campaign()
        scene = cls(seed=world.seed, week=world.week, day=world.site.days[world.day],
                    slot=world.slot_name, positions=dict(world.positions),
                    moods=dict(world.moods), roamers=dict(world.roamers),
                    morale=dict(morale or {}), recent=list(recent), office=office,
                    unlocked=list(spec.rooms),
                    weeks_left=max(0, spec.quarter_weeks - world.week + 1))
        if camp is not None:
            scene.roster = list(camp.roster)
            scene.heads_beaten = list(camp.heads_beaten)
            scene.history = [dict(h) for h in camp.history]
            scene.avoided = list(camp.avoided)
            scene.unlocked = list(camp.unlocked)
            scene.not_now = dict(camp.not_now)
            scene.camp_week = camp.week
            scene.weeks_left = camp.weeks_left
            remember(scene, camp)
        return scene

    @property
    def tick(self) -> str:
        return f"{self.week}:{self.day}:{self.slot}"

    def where(self, who: str) -> str | None:
        return self.positions.get(who) or self.roamers.get(who)

    def colleagues_in(self, room: str) -> list[str]:
        return [c for c, r in self.positions.items() if r == room]


def remember(scene: Scene, camp) -> None:
    """Copy what memory lines need from the campaign, reading only."""
    book = camp.stats.get("quarter", {})
    scene.encounters = [dict(e) for e in book.get("encounters", ())]
    scene.fatigue = dict(camp.fatigue)
    scene.stories = {c: stories.stage(camp, c) for c in camp.roster}
    scene.shocks = [dict(a) for a in camp.shocks.get("active", ())]
    scene.joined = {p["who"]: p["week"] for p in book.get("pitches", ()) if p.get("hit")}
    scene.readiness = camp.readiness
    scene.trust = {c: trust.band(camp, c)["id"] for c in camp.spec.content.colleagues}


# -- what is true right now --------------------------------------------------

def won(scene: Scene, problem_id: str) -> bool:
    return any(h["problem"] == problem_id and h["result"] == "won" for h in scene.history)


def next_problem(scene: Scene, spec: CampaignSpec | None = None) -> str | None:
    """The first problem in an open room that has not been beaten yet."""
    spec = spec or load_campaign()
    left = [p for p in spec.problem_rooms if not won(scene, p)]
    open_ = [p for p in left if spec.problem_rooms[p] in scene.unlocked]
    return (open_ or left or [None])[0]


def head_order(spec: CampaignSpec | None = None) -> list[str]:
    spec = spec or load_campaign()
    return list(dict.fromkeys(r.opens for r in spec.rooms.values() if r.opens != "start"))


def next_head(scene: Scene) -> str:
    order = head_order()
    left = [h for h in order if h not in scene.heads_beaten]
    return (left or scene.heads_beaten[-1:] or order)[0]


def discipline_of(cid: str) -> str:
    return load_campaign().content.colleagues[cid].discipline.value


def name_of(cid: str) -> str:
    spec = load_campaign()
    if cid in spec.content.colleagues:
        return spec.content.colleagues[cid].name
    if cid in spec.content.problems:
        return spec.content.problems[cid].name
    return spec.content.heads[cid].name


def label(discipline: str) -> str:
    return Discipline(discipline).label


def ptype(problem_id: str) -> str:
    return load_campaign().content.problems[problem_id].type.value


def matchups(problem_id: str, strength: float = STRONG) -> list[str]:
    """Disciplines whose moves have ``strength`` against this problem's type."""
    t = ProblemType(ptype(problem_id))
    return [d.value for d in Discipline if CHART[d][t] == strength]


def matchup_effect(discipline: str, problem_id: str) -> dict:
    t = ptype(problem_id)
    eff = CHART[Discipline(discipline)][ProblemType(t)]
    return {"type": "matchup", "discipline": discipline, "problem": problem_id,
            "problem_type": t, "effectiveness": eff, "notebook_key": f"{discipline}|{t}"}


def stressed(scene: Scene, threshold: int = 40) -> list[str]:
    """Colleagues who are stressed, or on the team with low morale."""
    low = [c for c in scene.roster if scene.morale.get(c, 100) < threshold]
    return list(dict.fromkeys(low + [c for c, m in scene.moods.items() if m == "stressed"]))


def facts(scene: Scene) -> list[tuple[str, str, dict]]:
    """Fresh things people may react to: (memory key, reaction pool, slot values)."""
    spec, out = load_campaign(), []
    words = load_dialogue().words
    if scene.history:
        last = scene.history[-1]
        pool = "problem_won" if last["result"] == "won" else "problem_lost"
        out.append((f"history:{len(scene.history)}", pool,
                    {"problem": words["problems"][last["problem"]]}))
    if scene.heads_beaten:
        head = scene.heads_beaten[-1]
        out.append((f"head:{head}", "head_beaten", {"head": words["heads"][head]}))
    if scene.avoided:
        pid = spec.content.problem_for_type(ProblemType(scene.avoided[-1])).id
        out.append((f"avoided:{len(scene.avoided)}", "avoided",
                    {"problem": words["problems"][pid]}))
    if len(scene.roster) > 1:
        cid = scene.roster[-1]
        out.append((f"recruited:{cid}", "recruited", {"who": name_of(cid)}))
    for cid in scene.roster:
        if scene.morale.get(cid, 100) < 40:
            out.append((f"burnt_out:{cid}:{scene.camp_week}", "burnt_out",
                        {"who": name_of(cid)}))
    for e in scene.recent:
        if e.get("kind") == "misfire" and e.get("victim"):
            out.append((f"misfire:{e['victim']}:{scene.camp_week}", "misfire",
                        {"who": e["victim"]}))
    return out


# -- filling templates ------------------------------------------------------

def fill_values(scene: Scene, speaker: str, rng: random.Random, room: str | None = None,
                data: Dialogue | None = None) -> dict:
    """A value for every template slot, so no line can show a leftover brace."""
    data = data or load_dialogue()
    room = room or scene.where(speaker) or "reception"
    near = [c for c in scene.colleagues_in(room) if c != speaker]
    others = near or [c for c in scene.positions if c != speaker]
    other = rng.choice(others)
    problem = next_problem(scene)
    discipline = (discipline_of(speaker) if speaker in scene.positions
                  else rng.choice([d.value for d in Discipline]))
    return {
        "me": name_of(speaker) if speaker in scene.positions else "",
        "other": name_of(other), "who": name_of(other),
        "room": data.words["rooms"][room], "where": load_site().rooms[room].at,
        "problem": data.words["problems"][problem] if problem else "the next problem",
        "head": data.words["heads"][next_head(scene)],
        "weeks": scene.weeks_left, "day": scene.day, "slot": scene.slot,
        "discipline": label(discipline), "a": "", "b": "",
    }


def fill(text: str, values: dict) -> str:
    """Fill a template and start the sentence with a capital letter."""
    out = text.format(**values)
    return out[:1].upper() + out[1:] if out else out
