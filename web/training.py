"""The training bridge: outcomes, small tasks and workshops in the browser.

The functions here take and return JSON strings like ``play.py`` and read the
campaign session it holds. The same handlers are registered as ``play.do``
actions, so the browser can call them through the bridge it already has:

    game.do({action: "outcome", effects: [...], source: "scene:pitch"})
    game.do({action: "queued"})      start the fight an outcome queued
    game.do({action: "task", id})    open a small task (or {room, screens} for a seeded pick)
    game.do({action: "choose", id, choice})   make the choice; costs one clock slot
    game.do({action: "workshop", type})   a practice fight at the whiteboard
    game.do({action: "rehearse"})    the AGM agenda and a mock round
    game.do({action: "practice_act", move|swap})   one turn of a practice fight
    game.do({action: "agm_early"})   call the AGM before week 13 (then "agm")

Effects are applied by ``org_chart/outcomes.py``: morale goes into the same
boosts a good conversation gives (``effects.py``), matchups into the notebook
and values onto the colleague's card. See docs/training.md.
"""

from __future__ import annotations

import json

import random

import bridge
import effects
from org_chart import outcomes, tasks, training
from org_chart.types import ProblemType
from world_play import advance, end_of_week

_practice = None  # the practice fight in progress; never saved, like the intro's


def _play():
    import play  # play.py imports this module, so import it when called
    return play


def ctx(s, req: dict) -> dict:
    """What an outcome may change in the session, and where it came from."""
    return {"boosts": s.extras.boosts, "notebook": s.notebook, "values": s.extras.values,
            "source": str(req.get("source", "")), "title": str(req.get("title", ""))}


def view(s) -> dict:
    """The training state the map needs: a fight that is waiting, workshops,
    the rehearsal and calling the AGM early."""
    camp, q = s.camp, outcomes.queued(s.camp)
    queued = None
    if q:
        p = camp.spec.content.problems[q["problem"]]
        queued = {"problem": p.id, "name": p.name, "scale": q["scale"]}
    late = _late(s, "workshops")
    types = [{"id": t, "label": ProblemType(t).label, "why": training.workshop_why(camp, t) or late}
             for t in camp.faced_types()]
    pairs = [f"{camp._name(a)} can mentor {camp._name(b)}" for a, b in training.mentors(camp)]
    t = outcomes.state(camp)
    return {"queued": queued,
            "workshop": {"why": training.workshop_why(camp) or late, "types": types, "mentors": pairs,
                         "cost": "half a day", "blurb": outcomes.rules()["workshops"]["blurb"]},
            "rehearsal": {"why": training.rehearsal_why(camp) or _late(s, "rehearsal"),
                          "agenda": training.agenda(camp) if t.get("agenda_seen") else None,
                          "blurb": outcomes.rules()["rehearsal"]["blurb"],
                          "hidden": outcomes.rules()["rehearsal"]["hidden"]},
            "early": {"why": training.early_why(camp), "weeks": camp.weeks_left,
                      "bonus": training.early_bonus(camp),
                      "confirm": outcomes.rules()["early_agm"]["confirm"].format(
                          weeks=f"{camp.weeks_left} week{'' if camp.weeks_left == 1 else 's'}",
                          bonus=training.early_bonus(camp))}}


def _late(s, key: str) -> str:
    """Why there is not enough of today left for a practice fight, or ""."""
    r, world = outcomes.rules()[key], s.world
    if s.here != r["room"]:
        return r["why"]["room"]
    if end_of_week(world) or world.slot + int(r["slots"]) > len(world.site.slots):
        return r["why"]["time"]
    return ""


# -- actions (registered in play.ACTIONS) ------------------------------------------

def _outcome(s, req: dict) -> str:
    """Apply a list of effects; the reply's ``events`` and ``lines`` say what happened."""
    if s.camp.talk or s.camp.pending:
        raise ValueError("finish what you are doing first")
    events = outcomes.apply(s.camp, list(req.get("effects") or []), ctx(s, req))
    return _play()._reply(s, events, applied=len(events))


def _queued(s, req: dict) -> str:
    """Start the fight an outcome queued, as a real encounter."""
    play = _play()
    battle = outcomes.start_queued(s.camp)
    p = s.camp.spec.content.problems[s.camp.pending["id"]]
    return play._start(s, battle, {"mode": "problem", "title": p.name,
                                   "place": s.world.site.rooms[s.here].name})


def _present(s) -> list[str]:
    return [c for c in s.world.who_is_in(s.here) if c in s.camp.roster]


def _task(s, req: dict) -> str:
    """Open a small task: ``id``, or a seeded pick for ``room`` (default: here)
    among ``screens`` (default: every desk screen, not conversations)."""
    if end_of_week(s.world):
        raise ValueError(tasks.rules()["busy"])
    tid = req.get("id")
    if not tid:
        room = req.get("room") or s.here
        screens = tuple(req.get("screens") or [k for k in tasks.SCREENS if k != "none"])
        tid = tasks.pick(s.camp, tasks.available(s.camp, room, screens=screens), room)
        if not tid:
            raise ValueError(tasks.rules()["none"])
    view = tasks.start(s.camp, tid, _present(s))
    return _play()._reply(s, task=view)


def _choose(s, req: dict) -> str:
    """Make a choice in the open task. It costs one slot of the office clock."""
    events, result = tasks.choose(s.camp, req["id"], req["choice"], ctx(s, req))
    world_events = advance(s)
    return _play()._reply(s, events, world_events, result=result)


def offer(s, who: str) -> dict | None:
    """A task a team member brings when they come over, or None. Seeded by the
    seed, the colleague and the slot, so asking twice gives the same answer."""
    camp, world = s.camp, s.world
    if who not in camp.roster or camp.result or camp.pending or camp.talk or end_of_week(world):
        return None
    now = (world.week, world.day, world.slot)
    if outcomes.state(camp).get("offered") == list(now):
        return None  # one task a slot
    if random.Random(f"{camp.seed}:offer:{who}:{now}").random() >= tasks.rules()["offer_chance"]:
        return None
    tid = tasks.pick(camp, tasks.available(camp, s.here, who=who, screens=("none",)), who)
    if not tid:
        return None
    outcomes.state(camp)["offered"] = list(now)
    t = tasks.load_tasks()[tid]
    return {"id": tid, "hook": t["hook"], "option": tasks.rules()["option"]}


# -- workshops, the rehearsal and the early AGM (org_chart/training.py) ---------------

def _begin(s, battle, events, title: str) -> str:
    global _practice
    _practice = battle
    bridge._battle = battle
    place = s.world.site.rooms[s.here].name + " · practice"
    return _play()._reply(s, events, practice={"state": bridge.state(), "known": dict(s.notebook),
                                               "context": {"mode": "practice", "title": title,
                                                           "place": place}})


def _fresh(s) -> None:
    """A practice fight with no battle behind it is charged like walking away."""
    if outcomes.state(s.camp).get("practice") and _practice is None:
        training.forfeit_practice(s.camp)


def forfeit(s) -> list[dict]:
    """After loading a save: a practice fight that was going on is forfeited
    (one of the week's sessions, no experience), never replayed for free."""
    global _practice
    _practice = None
    return training.forfeit_practice(s.camp)


def _workshop(s, req: dict) -> str:
    _fresh(s)
    if why := _late(s, "workshops"):
        raise ValueError(why)
    ptype = req["type"]
    battle = training.start_workshop(s.camp, ptype)
    return _begin(s, battle, [], f"Workshop: {ProblemType(ptype).label}")


def _rehearse(s, req: dict) -> str:
    _fresh(s)
    if why := _late(s, "rehearsal"):
        raise ValueError(why)
    battle, events = training.start_rehearsal(s.camp)
    return _begin(s, battle, events, "AGM rehearsal")


def _practice_act(s, req: dict) -> str:
    """One turn of a practice fight; at the end, experience, mentoring,
    tiredness and half a day of the office clock."""
    global _practice
    if _practice is None or _practice.result:
        raise ValueError("there is no practice fight going on")
    battle = bridge._battle = _practice
    ptype = battle.problem.type.value
    turn = json.loads(bridge.act(json.dumps({k: v for k, v in req.items() if k != "action"})))
    if turn.get("error"):
        raise ValueError(turn["error"])
    effects.learn(s, battle, turn["events"], ptype)
    if not battle.result:
        return _play()._reply(s, turn=turn)
    kind = outcomes.state(s.camp)["practice"]["kind"]
    events = training.finish_practice(s.camp, battle)
    _practice, bridge._battle = None, None
    world_events = []
    for _ in range(int(outcomes.rules()["workshops" if kind == "workshop" else "rehearsal"]["slots"])):
        world_events += advance(s)
    return _play()._reply(s, events, world_events, turn=turn, result=battle.result)


def _agm_early(s, req: dict) -> str:
    training.call_early(s.camp)
    return _play()._reply(s)


def _agm(s, req: dict) -> str:
    """The AGM, with the readiness for unused weeks if it was called early."""
    early = training.early_readiness(s.camp)
    out = json.loads(_play()._agm(s, req))
    if out.get("error"):
        return json.dumps(out)
    out["events"], out["lines"] = early + out["events"], [_line(e) for e in early] + out["lines"]
    return json.dumps(out)


def _line(event: dict) -> str:
    from org_chart.campaign_lines import line
    return line(event)


ACTIONS = {"outcome": _outcome, "queued": _queued, "task": _task, "choose": _choose,
           "workshop": _workshop, "rehearse": _rehearse, "practice_act": _practice_act,
           "agm_early": _agm_early, "agm": _agm}


# -- direct calls --------------------------------------------------------------------

def _call(action: str, request: str) -> str:
    req = json.loads(request or "{}")
    return _play().do(json.dumps({**req, "action": action}))


def apply_outcome(request: str) -> str:
    """``{effects, source?, title?}``: the same as ``play.do`` with action "outcome"."""
    return _call("outcome", request)


def start_task(request: str) -> str:
    """``{id}`` or ``{room, screens}``: the same as ``play.do`` with action "task"."""
    return _call("task", request)


def choose(request: str) -> str:
    """``{id, choice}``: the same as ``play.do`` with action "choose"."""
    return _call("choose", request)
