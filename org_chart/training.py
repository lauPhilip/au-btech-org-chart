"""Workshops, mentoring, the AGM rehearsal and calling the AGM early.

A workshop at the meeting room whiteboard is a practice fight against a
problem type the squad has already faced, at reduced strength. It gives
experience at a reduced rate, tires the squad like a fight and costs half a
day of the office clock, but it spends no week, is not in the history and
never moves readiness. When a Lead and a less senior colleague of the same
discipline are in the workshop squad, the Lead mentors them: the junior
gains extra experience.

Once the boardroom is open, the AGM rehearsal reveals the board's agenda
(the three problem types the AGM will bring, from ``Campaign.agm_types``)
and runs one mock round against the first of them, once a week, on the
same terms as a workshop. A team that is ready before week 13 can call the
AGM early: every unused week adds readiness, which the board sees.

Pure and seeded: practice fights draw their seed from the campaign seed and
a counter, never from ``Campaign.rng``, so practising does not change any
real encounter. The session moves the office clock. All numbers are in
``content/training.yaml`` under ``workshops``, ``rehearsal`` and ``early_agm``.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from . import fatigue, outcomes, quarter_log, readiness, stories
from .battle import Battle
from .content import RANK_LEVELS
from .types import ProblemType

if TYPE_CHECKING:
    from .campaign import Campaign

KINDS = {"mentored", "practice_over", "agenda"}


def rules(key: str) -> dict:
    return outcomes.rules()[key]


def _say(kind: str, text: str, **fields) -> dict:
    return {"kind": kind, **fields, "text": text}


def _week_count(camp: "Campaign", key: str) -> int:
    done = outcomes.state(camp).get(key) or {}
    return int(done.get(str(camp.week), 0))


def _busy(camp: "Campaign") -> str:
    if camp.result or not camp.weeks_left:
        return rules("workshops")["why"]["over"]
    if camp.talk or camp.pending or outcomes.state(camp).get("practice"):
        return rules("workshops")["why"]["busy"]
    return ""


# -- workshops ---------------------------------------------------------------------

def workshop_why(camp: "Campaign", ptype: str | None = None) -> str:
    """Why a workshop cannot be held now, or "" when it can."""
    r = rules("workshops")
    if why := _busy(camp):
        return why
    if not camp.faced_types():
        return r["why"]["nothing"]
    if ptype and ptype not in camp.faced_types():
        return r["why"]["unknown"]
    if _week_count(camp, "workshops") >= int(r["per_week"]):
        return r["why"]["week"]
    return ""


def mentors(camp: "Campaign", ids: list[str] | None = None) -> list[tuple[str, str]]:
    """(lead, junior) pairs in the squad: same discipline, the lead a Lead and
    the junior of a lower rank."""
    ids = ids if ids is not None else list(camp.squad)
    people = camp.spec.content.colleagues
    lead_at = RANK_LEVELS["lead"]
    out = []
    for lead in ids:
        if camp.level(lead) < lead_at:
            continue
        for junior in ids:
            if junior != lead and camp.level(junior) < lead_at and \
                    people[junior].discipline == people[lead].discipline:
                out.append((lead, junior))
    return out


def _practice(camp: "Campaign", kind: str, problem_id: str, scale: float, extra: dict) -> Battle:
    t = outcomes.state(camp)
    n = int(t.get("practices", 0))
    seed = random.Random(f"{camp.seed}:practice:{n}").randrange(2**31)
    battle = Battle.start(camp.spec.content, camp.squad_levels(), [problem_id], seed=seed,
                          scale=scale, tired=fatigue.tired_map(camp))
    stories.prepare(camp, battle)
    t["practices"] = n + 1
    t["practice"] = {"kind": kind, "problem": problem_id, "squad": list(camp.squad), **extra}
    return battle


def start_workshop(camp: "Campaign", ptype: str) -> Battle:
    """A practice fight against a problem type already faced."""
    if why := workshop_why(camp, ptype):
        raise ValueError(why)
    problem = camp.spec.content.problem_for_type(ProblemType(ptype))
    return _practice(camp, "workshop", problem.id, float(rules("workshops")["scale"]),
                     {"type": ptype})


# -- the AGM rehearsal ---------------------------------------------------------------

def rehearsal_why(camp: "Campaign") -> str:
    r = rules("rehearsal")
    if camp.spec.agm_room not in camp.unlocked:
        return r["why"]["locked"]
    if why := _busy(camp):
        return why
    if _week_count(camp, "rehearsals") >= int(r["per_week"]):
        return r["why"]["week"]
    return ""


def agenda(camp: "Campaign") -> list[dict]:
    """The board's agenda: the problem types the AGM will bring, in order."""
    return [{"id": t.value, "label": t.label,
             "problem": camp.spec.content.problem_for_type(t).name} for t in camp.agm_types()]


def start_rehearsal(camp: "Campaign") -> tuple[Battle, list[dict]]:
    """Reveal the agenda and start one mock round against its first item."""
    if why := rehearsal_why(camp):
        raise ValueError(why)
    items = agenda(camp)
    outcomes.state(camp)["agenda_seen"] = True
    text = rules("rehearsal")["agenda"].format(items=_join([i["label"] for i in items]),
                                              first=items[0]["label"])
    battle = _practice(camp, "rehearsal", camp.spec.content.problem_for_type(
        ProblemType(items[0]["id"])).id, float(rules("rehearsal")["scale"]), {"type": items[0]["id"]})
    return battle, [_say("agenda", text, items=[i["id"] for i in items])]


# -- after a practice fight -------------------------------------------------------------

def finish_practice(camp: "Campaign", battle: Battle) -> list[dict]:
    """Experience at the practice rate, mentoring, and tiredness like a fight.
    No week, no readiness, no history, no stories."""
    t = outcomes.state(camp)
    practice = t.get("practice")
    if not practice or not battle.result:
        raise ValueError("there is no finished practice fight")
    kind = practice["kind"]
    r = rules("workshops" if kind == "workshop" else "rehearsal")
    won = battle.result == "won"
    label = ProblemType(practice["type"]).label
    events = [_say("practice_over", r["over"]["won" if won else "lost"].format(type=label),
                   result=battle.result)]
    reward = int(r["xp_won" if won else "xp_lost"])
    for member in battle.squad:
        if member.used:
            events += camp._gain_xp(member.spec.id, reward)
    m = rules("workshops")["mentoring"]
    for lead, junior in mentors(camp, [c.spec.id for c in battle.squad]):
        text = m["line"].format(lead=camp._name(lead), junior=camp._name(junior))
        events.append(_say("mentored", text, lead=camp._name(lead), who=camp._name(junior)))
        events += camp._gain_xp(junior, int(m["xp"]))
    events += fatigue.after_encounter(camp, battle, 0)
    key = "workshops" if kind == "workshop" else "rehearsals"
    count = t.setdefault(key, {})
    count[str(camp.week)] = count.get(str(camp.week), 0) + 1
    quarter_log.log(camp).setdefault("practice", []).append(
        {"kind": kind, "type": practice["type"], "week": camp.week, "result": battle.result,
         "squad": [c.spec.id for c in battle.squad]})
    t["practice"] = None
    return events


def drop_practice(camp: "Campaign") -> None:
    """Forget a practice fight that was never finished, at no cost."""
    outcomes.state(camp)["practice"] = None


def forfeit_practice(camp: "Campaign") -> list[dict]:
    """A practice fight cut short by a reload: it counts as one of the week's
    sessions, with no experience, no tiredness and no clock time."""
    t = outcomes.state(camp)
    practice = t.get("practice")
    if not practice:
        return []
    t["practice"] = None
    key = "workshops" if practice["kind"] == "workshop" else "rehearsals"
    count = t.setdefault(key, {})
    count[str(camp.week)] = count.get(str(camp.week), 0) + 1
    kind = "workshop" if practice["kind"] == "workshop" else "rehearsal"
    return [_say("forfeit", rules("workshops")["forfeit"].format(kind=kind))]


# -- calling the AGM early ---------------------------------------------------------------

def early_bonus(camp: "Campaign") -> int:
    r = rules("early_agm")
    return min(int(r["max"]), int(r["per_week"]) * camp.weeks_left)


def early_why(camp: "Campaign") -> str:
    r = rules("early_agm")
    if camp.spec.agm_room not in camp.unlocked:
        return r["why"]["locked"]
    if not camp.weeks_left:
        return r["why"]["due"]
    return _busy(camp)


def call_early(camp: "Campaign") -> None:
    """Mark that the player is calling the AGM now. The bonus is given by
    ``early_readiness`` when the AGM actually starts, in the same week."""
    if why := early_why(camp):
        raise ValueError(why)
    outcomes.state(camp)["early"] = {"week": camp.week}


def early_readiness(camp: "Campaign") -> list[dict]:
    """Call just before the AGM starts: the unused weeks' readiness, once."""
    t = outcomes.state(camp)
    early = t.get("early")
    if not early or early.get("given") or early["week"] != camp.week or not camp.weeks_left:
        return []
    weeks, bonus = camp.weeks_left, early_bonus(camp)
    early.update(given=True, weeks=weeks, bonus=bonus)
    return readiness.change(camp, bonus, "early")


def _join(items: list[str]) -> str:
    return items[0] if len(items) < 2 else f"{', '.join(items[:-1])} and {items[-1]}"
