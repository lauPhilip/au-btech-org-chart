"""The guided first encounter in the browser: the JSON bridge for web/intro.js.

Like ``play.py``, every function takes and returns JSON strings. It reads the
campaign session that ``play.py`` holds. The practice round is a ``Battle``
the campaign never sees (``org_chart/intro.py``): it runs through
``bridge.py`` like any other encounter, but ``Campaign.pending`` stays empty,
so no week is spent, readiness does not move and nobody gets tired. What the
player sees in it still goes into the notebook, because that is true.

    intro("script", {})        the lines, for the session's starter
    intro("start", {})         begin the practice round
    intro("act", {move: id})   one turn of it
    intro("finish", {how: "done"})   remember it was seen (or "skipped")
"""

from __future__ import annotations

import json

import bridge
import effects
import play
from org_chart import intro as rules

_battle = None
_lost = False


def _session():
    if not play._s:
        raise ValueError("start a quarter first")
    return play._s


def _starter(s) -> str:
    return next(iter(s.camp.roster))


def _script(s) -> dict:
    return rules.script(s.camp.spec.content, _starter(s), s.camp.spec.quarter_weeks, _lost)


def _wrap(fn):
    def call(request: str = "{}") -> str:
        try:
            return json.dumps(fn(json.loads(request or "{}")))
        except (ValueError, RuntimeError, KeyError) as err:
            return json.dumps({"error": str(err)})
    call.__name__ = fn.__name__
    call.__doc__ = fn.__doc__
    return call


@_wrap
def script(req: dict) -> dict:
    """Every line of the introduction, and whether this quarter has seen it."""
    s = _session()
    return _script(s) | {"seen": s.extras.intro}


@_wrap
def start(req: dict) -> dict:
    """Begin the practice round. Refused while a real encounter or talk is on."""
    global _battle, _lost
    s = _session()
    if s.camp.pending or s.camp.talk:
        raise ValueError("finish what you are doing first")
    _battle, _lost = rules.practice(s.camp.spec.content, _starter(s)), False
    bridge._battle = _battle
    known = dict(s.notebook) | rules.taught(s.camp.spec.content)
    return {"state": bridge.state(), "known": known,
            "context": {"mode": "practice", "title": "Practice round",
                        "place": s.world.site.rooms[_script(s)["room"]].name + " · practice"}}


@_wrap
def act(req: dict) -> dict:
    """One turn of the practice round."""
    global _lost
    s = _session()
    if not _battle or _battle.result:
        raise ValueError("there is no practice round going on")
    bridge._battle = _battle
    ptype = _battle.problem.type.value
    turn = json.loads(bridge.act(json.dumps(req)))
    if turn.get("error"):
        raise ValueError(turn["error"])
    effects.learn(s, _battle, turn["events"], ptype)
    _lost = _battle.result == "lost"
    return {"turn": turn, "result": _battle.result, "steps": _script(s)["steps"],
            "save": play.save_data(s)}


@_wrap
def finish(req: dict) -> dict:
    """The introduction is over, or was skipped: remember that in the save."""
    global _battle
    s = _session()
    how = req.get("how", "done")
    if how not in ("done", "skipped"):
        raise ValueError(f"unknown way to finish: {how!r}")
    s.extras.intro = how
    _battle = None
    if s.camp.pending:  # a real encounter owns the bridge again
        bridge._battle = s.camp.pending["battle"]
    return {"seen": how, "save": play.save_data(s)}
