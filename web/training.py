"""The training bridge: outcomes, small tasks and workshops in the browser.

The functions here take and return JSON strings like ``play.py`` and read the
campaign session it holds. The same handlers are registered as ``play.do``
actions, so the browser can call them through the bridge it already has:

    game.do({action: "outcome", effects: [...], source: "scene:pitch"})
    game.do({action: "queued"})      start the fight an outcome queued
    game.do({action: "task", id})    open a small task (or {room, screens} for a seeded pick)
    game.do({action: "choose", id, choice})   make the choice; costs one clock slot

Effects are applied by ``org_chart/outcomes.py``: morale goes into the same
boosts a good conversation gives (``effects.py``), matchups into the notebook
and values onto the colleague's card. See docs/training.md.
"""

from __future__ import annotations

import json

import random

from org_chart import outcomes, tasks
from world_play import advance, end_of_week


def _play():
    import play  # play.py imports this module, so import it when called
    return play


def ctx(s, req: dict) -> dict:
    """What an outcome may change in the session, and where it came from."""
    return {"boosts": s.extras.boosts, "notebook": s.notebook, "values": s.extras.values,
            "source": str(req.get("source", "")), "title": str(req.get("title", ""))}


def view(s) -> dict:
    """The training state the map needs: a fight that is waiting."""
    q = outcomes.queued(s.camp)
    if not q:
        return {"queued": None}
    p = s.camp.spec.content.problems[q["problem"]]
    return {"queued": {"problem": p.id, "name": p.name, "scale": q["scale"]}}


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


ACTIONS = {"outcome": _outcome, "queued": _queued, "task": _task, "choose": _choose}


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
