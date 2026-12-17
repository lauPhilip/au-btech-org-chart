"""The training bridge: outcomes, small tasks and workshops in the browser.

The functions here take and return JSON strings like ``play.py`` and read the
campaign session it holds. The same handlers are registered as ``play.do``
actions, so the browser can call them through the bridge it already has:

    game.do({action: "outcome", effects: [...], source: "scene:pitch"})
    game.do({action: "queued"})      start the fight an outcome queued

Effects are applied by ``org_chart/outcomes.py``: morale goes into the same
boosts a good conversation gives (``effects.py``), matchups into the notebook
and values onto the colleague's card. See docs/training.md.
"""

from __future__ import annotations

import json

from org_chart import outcomes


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


ACTIONS = {"outcome": _outcome, "queued": _queued}


# -- direct calls --------------------------------------------------------------------

def apply_outcome(request: str) -> str:
    """``{effects, source?, title?}``: the same as ``play.do`` with action "outcome"."""
    req = json.loads(request or "{}")
    return _play().do(json.dumps({**req, "action": "outcome"}))
