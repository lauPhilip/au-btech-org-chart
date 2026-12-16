"""A thin JSON bridge between the browser and the Org Chart engine.

The browser runs this module inside Pyodide. Every function takes and returns
JSON strings, so the JavaScript side never touches Python objects. The engine
itself is not changed: this module only reads ``Battle`` and calls
``Battle.act``.
"""

from __future__ import annotations

import json

from org_chart.battle import Battle
from org_chart.content import load
from org_chart.lines import line
from org_chart.types import CHART, Discipline

_battle: Battle | None = None


def _disc(d) -> dict:
    return {"id": d.value, "label": d.label}


def catalog() -> str:
    """Everything the squad picker needs: colleagues, problems and heads."""
    c = load()
    colleagues = [
        {"id": s.id, "name": s.name, "discipline": _disc(s.discipline),
         "role": s.role, "quirk": s.quirk, "portrait": s.portrait,
         "moves": {rank: c.moves[mid].name for rank, mid in s.moves.items()}}
        for s in c.colleagues.values()
    ]
    problems = [
        {"id": p.id, "name": p.name, "type": {"id": p.type.value, "label": p.type.label},
         "scepticism": p.scepticism, "portrait": p.portrait, "scene": p.scene}
        for p in c.problems.values()
    ]
    heads = [
        {"id": h.id, "name": h.name, "place": h.place, "portrait": h.portrait,
         "phases": list(h.phases)}
        for h in c.heads.values()
    ]
    return json.dumps({"colleagues": colleagues, "problems": problems, "heads": heads})


def state() -> dict:
    """The current encounter as plain data for the screen."""
    b = _battle
    p = b.problem
    moves = {m.id for m in b.available_moves()}
    cur = b.current
    # When nobody can act (an outage with the rest out of morale), the only
    # legal action is to pass: the screen shows a "Wait a turn" button.
    ready = cur.can_act
    can_wait = not b.result and not any(c.can_act for c in b.squad)
    return {
        "turn": b.turn,
        "result": b.result,
        "phase": b.phase,
        "phases": len(b.phases),
        "problem": {"id": p.id, "name": p.name,
                    "type": {"id": p.type.value, "label": p.type.label},
                    "portrait": p.portrait, "scene": p.scene,
                    # Heads and the AGM scale every phase, so the bar is full at the start.
                    "scepticism": b.scepticism, "max": b._full_scepticism(),
                    # The type chart's column for this problem. The screen
                    # shows a cell only once the player has seen it.
                    "chart": {d.value: CHART[d][p.type] for d in Discipline}},
        "active": b.active,
        # What happened before the first turn: pairs and tired colleagues.
        "opening": [{"kind": e["kind"], "text": line(e)} for e in b.opening],
        "can_wait": can_wait,
        "status": {"credibility": b.credibility, "backlog": b.backlog,
                   "safeguard": b.safeguard, "shield": b.shield,
                   "frozen": b.content.moves[b.frozen_move].name if b.frozen_move else None},
        "moves": [
            {"id": mid, "name": b.content.moves[mid].name,
             "discipline": _disc(b.content.moves[mid].discipline),
             "power": b.content.moves[mid].power,
             "risky": b.content.moves[mid].risky and not b.safeguard,
             "uses_left": (b.content.moves[mid].uses - cur.used.get(mid, 0))
             if b.content.moves[mid].uses else None,
             "frozen": mid == b.frozen_move,
             "available": mid in moves and ready}
            for mid in cur.moves
        ],
        "squad": [
            {"index": i, "id": c.spec.id, "name": c.name, "discipline": _disc(c.discipline),
             "role": c.spec.role, "portrait": c.spec.portrait, "level": c.level,
             "morale": c.morale, "fainted": c.fainted, "burnout": c.burnout,
             "out_turns": c.out_turns, "can_swap": b.can_swap_to(i)}
            for i, c in enumerate(b.squad)
        ],
    }


def start(request: str) -> str:
    """Start an encounter. ``request`` is JSON with squad, problem or head, seed."""
    global _battle
    req = json.loads(request)
    content = load()
    squad = [(m["id"], int(m["level"])) for m in req["squad"]]
    if req.get("head"):
        phases = list(content.heads[req["head"]].phases)
    else:
        phases = req["problem"]
    _battle = Battle.start(content, squad, phases, int(req.get("seed", 0)))
    return json.dumps({"state": state(), "events": [], "lines": []})


def act(request: str) -> str:
    """Play one turn. ``request`` is JSON with ``move``, ``swap`` or ``wait``.
    ``wait`` passes the turn, which the engine allows only when nobody can act."""
    req = json.loads(request)
    ptype = _battle.problem.type.value
    try:
        if req.get("wait"):
            events = _battle.act()
        else:
            events = _battle.act(move=req.get("move"), swap=req.get("swap"))
    except (ValueError, RuntimeError) as err:
        return json.dumps({"state": state(), "events": [], "lines": [], "error": str(err)})
    # One line per event, in order and possibly empty, so the browser can swap
    # in a live voice for any single event and fall back to this text.
    return json.dumps({"state": state(), "events": events,
                       "lines": [line(e) for e in events],
                       "learned": learned(_battle, events, ptype)})


def learned(battle: Battle, events: list[dict], ptype: str) -> dict:
    """The type-chart cells a turn showed the player, as "discipline|type":
    effectiveness. A move that did damage shows its own cell; a colleague hit
    harder than usual shows that their discipline is weak against the type."""
    by_move = {m.name: m.discipline.value for m in battle.content.moves.values()}
    by_name = {c.spec.name: c.discipline.value for c in battle.squad}
    cells = {}
    for e in events:
        if e["kind"] == "move" and e["damage"]:
            cells[f"{by_move[e['move']]}|{ptype}"] = e["effectiveness"]
        elif e["kind"] == "attack" and e.get("weak"):
            cells[f"{by_name[e['who']]}|{ptype}"] = 0.5
        elif e["kind"] == "phase":
            ptype = e["type"]
    return cells
