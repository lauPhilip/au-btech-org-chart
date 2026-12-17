"""The campaign bridge: one quarter at Klods & Co. in the browser.

Like ``bridge.py`` for single encounters, every function takes and returns
JSON strings. A session holds the ``Campaign``, the roaming ``World`` and the
player's type-chart notebook. Battles run through ``bridge.py``, so the
encounter screen reads the same state in both modes.

Time lives in ``world_play.py``: walking into a room never moves the world.
The browser's office clock calls the ``advance`` action, one slot at a time,
and spending weeks (an encounter, a department head) moves the world to
Monday morning of the campaign's new week.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import bridge
import canteen
import convos
import effects
import play_state as view
import product as product_web
import training
from world_play import advance, catch_up, clock, flags  # noqa: F401 (flags is read by tests)
from org_chart import approach, board, breaks, outcomes, product_events, shocks, stories, trust
from org_chart.approach import Approaches
from org_chart.campaign import Campaign
from org_chart.campaign_lines import line as camp_line
from org_chart.world import World
from org_chart.world_lines import line as world_line

SAVE_VERSION = 1
NEWS_KINDS = {"noticed", "appeared", "left", "met", "office_event", "office_event_over"}


@dataclass
class Session:
    camp: Campaign
    world: World
    here: str
    notebook: dict = field(default_factory=dict)  # "discipline|type" -> effectiveness
    morale: dict = field(default_factory=dict)  # colleague id -> morale after the last fight
    tried: list = field(default_factory=list)  # pitches tried in the current talk
    said: list = field(default_factory=list)  # lines heard in the current talk
    room_lines: list = field(default_factory=list)
    mode: dict | None = None  # the encounter in progress: mode, id, title, portrait
    approach: Approaches = field(default_factory=Approaches)  # who comes over on the map
    extras: effects.Extras = field(default_factory=effects.Extras)  # what conversations gave


_s: Session | None = None


# -- output ----------------------------------------------------------------------

def save_data(s: Session) -> dict:
    return {"version": SAVE_VERSION, "campaign": s.camp.to_dict(), "world": s.world.to_dict(),
            "here": s.here, "notebook": dict(s.notebook), "morale": dict(s.morale),
            "tried": list(s.tried), "said": list(s.said), "room_lines": list(s.room_lines),
            "mode": dict(s.mode) if s.mode else None, "approach": s.approach.to_dict(), "extras": s.extras.to_dict()}


def snapshot(s: Session) -> dict:
    camp = s.camp
    out = {"header": view.header(s), "here": s.here, "room": view.room(s, s.here),
           "map": view.site_map(s), "talk": view.talk(s), "squad": view.squad(s),
           "final": view.final(s), "approach": view.approach(s),
           "clock": clock(s), "battle": None, "breaks": canteen.view(s), "canteen": canteen.snapshot(s),
           "news": shocks.view(camp), "training": training.view(s),  # shocks for the news strip
           "trust": trust.view(camp),  # per recruited and met colleague (docs/trust.md)
           "product": product_web.view(s)}  # the brief, qualities, features (web/product.py)
    out["header"]["product"] = product_web.meter(s)
    out["squad"].update(stories=stories.view(camp), sick=shocks.sick(camp))
    if out["final"]:
        out["final"]["fair"] = product_events.fair(camp)  # the trade fair after the AGM
        out["final"]["debrief"] += (stories.debrief(camp) + shocks.debrief(camp) + outcomes.debrief(camp)
                                    + trust.debrief(camp))
    if camp.pending:
        out["battle"] = {"state": bridge.state(), "context": dict(s.mode or {})}
    return out


def _reply(s: Session, events=(), world_events=(), **extra) -> str:
    news = [view.say(e) for e in world_events if e["kind"] in NEWS_KINDS | approach.KINDS]
    body = {"state": snapshot(s), "events": list(events),
            "lines": [camp_line(e) for e in events], "news": [n for n in news if n][-4:],
            "bubbles": view.bubbles(world_events),
            "save": save_data(s), **extra}
    return json.dumps(body)


def _error(err: Exception) -> str:
    body = {"error": str(err)}
    if _s:
        body.update(state=snapshot(_s), save=save_data(_s))
    return json.dumps(body)


# -- starting and loading ----------------------------------------------------

def catalog() -> str:
    camp, _ = Campaign.new("jonas")
    return json.dumps(view.catalog(camp.spec, World().site))


def new(request: str) -> str:
    """Start a quarter. ``request`` is JSON with ``starter`` and ``seed``."""
    global _s
    req = json.loads(request)
    seed = int(req.get("seed", 0))
    try:
        camp, events = Campaign.new(req["starter"], seed)
    except (ValueError, KeyError) as err:
        return _error(err)
    world = World(seed=seed)
    _s = Session(camp, world, camp.location)
    _s.room_lines = [world_line(e) for e in world.encounter(_s.here)["events"]]
    return _reply(_s, events)


def load(data: str) -> str:
    """Continue a saved quarter, back into the same turn of a battle in progress."""
    global _s
    try:
        raw = json.loads(data)
        if raw.get("version") != SAVE_VERSION:
            raise ValueError("this save is from another version of the game")
        camp, world = Campaign.from_dict(raw["campaign"]), World.from_dict(raw["world"])
        _s = Session(camp, world, raw["here"], dict(raw["notebook"]), dict(raw["morale"]),
                     list(raw["tried"]), list(raw["said"]), list(raw["room_lines"]),
                     raw.get("mode"), Approaches.from_dict(raw.get("approach")),
                     effects.Extras.from_dict(raw.get("extras")))
        if camp.pending:
            bridge._battle = camp.pending["battle"]
            _s.mode = _s.mode or {"mode": camp.pending["mode"], "title": "", "place": ""}
    except (ValueError, KeyError, TypeError) as err:
        return json.dumps({"error": f"The save could not be read: {err}"})
    import present  # present.py imports this module, so import it here
    return _reply(_s, training.forfeit(_s) + present.forfeit(_s))  # scenes cut short by a reload


# -- actions ---------------------------------------------------------------------

def do(request: str) -> str:
    """Play one action: visit, advance, talk, pitch, squad, face, avoid, challenge,
    agm or act (a battle turn)."""
    req = json.loads(request)
    action = req.get("action")
    handler = ACTIONS.get(action)
    if not _s or not handler:
        return json.dumps({"error": f"unknown action {action!r}"})
    try:
        return handler(_s, req)
    except (ValueError, RuntimeError, KeyError) as err:
        return _error(err)


def _visit(s: Session, req: dict) -> str:
    rid, camp = req["room"], s.camp
    if camp.talk or camp.pending or camp.result:
        raise ValueError("finish what you are doing first")
    events = camp.visit(rid) if rid in camp.spec.rooms else []
    if rid not in s.world.site.rooms:
        raise ValueError(f"unknown room {rid!r}")
    if rid != s.here:
        s.approach.walked(rid)
    s.here = rid  # walking moves only the player, never the world
    events += canteen.arrived(s)  # birthday cake in the canteen
    s.room_lines = [world_line(e) for e in s.world.encounter(rid)["events"]]
    return _reply(s, events)


def _advance(s: Session, req: dict) -> str:
    """The office clock: one slot of the world, never past Friday evening."""
    if s.camp.talk or s.camp.pending:
        raise ValueError("finish what you are doing first")
    world_events = advance(s)
    return _reply(s, canteen.arrived(s), world_events)


def _approach(s: Session, req: dict) -> str:
    """Someone noticed the player on the map and comes over."""
    if s.world.where(req["who"]) != s.here:
        raise ValueError("they are not in this room")
    if req["who"] in s.camp.spec.content.colleagues:
        trust.meet(s.camp, req["who"])  # met: trust shows on their card from now on
    if req.get("met"):  # the player walked up to them instead
        s.approach.met(s.world, req["who"])
        return _reply(s)
    event = s.approach.approach(s.camp, s.world, req["who"])[0]
    return _reply(s, approach={"event": event, "line": view.say(event)})


def _effects(s: Session, req: dict) -> str:
    """Apply what a conversation on the map handed back (web/effects.py)."""
    return _reply(s, notes=effects.apply(s, list(req["effects"])))


def _talk(s: Session, req: dict) -> str:
    cid = req["who"]
    if cid not in s.world.who_is_in(s.here):
        raise ValueError(f"{s.camp._name(cid)} is not here right now")
    chatty = s.world.recruit_bonus(cid) > 0
    events = s.camp.meet(cid, chatty=chatty)
    s.tried, s.said = [], [camp_line(e) for e in events]
    return _reply(s, events, catch_up(s))


def _pitch(s: Session, req: dict) -> str:
    cid = s.camp.talk["who"] if s.camp.talk else None
    events = s.camp.pitch(req["value"])
    s.tried.append(req["value"])
    s.said += [camp_line(e) for e in events]
    outcome = ("yes" if any(e["kind"] == "recruited" for e in events)
               else "no" if any(e["kind"] == "not_now" for e in events) else "maybe")
    reply = {"kind": "recruit_reply", "speaker": cid, "value": req["value"].split(":")[0], "outcome": outcome}
    return _reply(s, events, reply=reply)


def _squad(s: Session, req: dict) -> str:
    return _reply(s, s.camp.set_squad(list(req["ids"])))


def _avoid(s: Session, req: dict) -> str:
    return _reply(s, s.camp.avoid(req["problem"]))


def _start(s: Session, battle, mode: dict) -> str:
    bridge._battle = battle
    effects.boost(s, battle)
    s.mode = mode
    return _reply(s)


def _face(s: Session, req: dict) -> str:
    p = s.camp.spec.content.problems[req["problem"]]
    return _start(s, s.camp.face(p.id), {"mode": "problem", "title": p.name,
                                         "place": s.world.site.rooms[s.here].name})


def _challenge(s: Session, req: dict) -> str:
    h = s.camp.spec.content.heads[req["head"]]
    return _start(s, s.camp.challenge(h.id), {"mode": "head", "title": h.name,
                                              "portrait": h.portrait, "place": h.place})


def _agm(s: Session, req: dict) -> str:
    return _start(s, s.camp.agm(), {"mode": "agm", "title": "The AGM",
                                    "place": "The boardroom"})


def _act(s: Session, req: dict) -> str:
    pending = s.camp.pending
    if not pending:
        raise ValueError("there is no encounter going on")
    battle = pending["battle"]
    bridge._battle = battle
    ptype = battle.problem.type.value
    turn = board.turn(s.camp, s.mode, battle, json.loads(bridge.act(json.dumps(req))))  # the board speaks
    if turn.get("error"):
        raise ValueError(turn["error"])
    effects.learn(s, battle, turn["events"], ptype)
    extra = {"turn": turn}
    if not battle.result:
        return _reply(s, **extra)
    s.morale = {c.spec.id: c.morale for c in battle.squad}
    after = s.camp.finish_encounter(battle)
    s.mode = None
    world_events = catch_up(s)
    s.approach.drop_seeker()
    if s.here in s.camp.spec.rooms and s.here not in s.camp.unlocked:
        s.here = s.camp.location
    s.room_lines = [world_line(e) for e in s.world.encounter(s.here)["events"]]
    extra["result"] = battle.result
    return _reply(s, after, world_events, **extra)


def _break(s: Session, req: dict) -> str:
    """Lunch together or a proper break in the canteen (web/canteen.py)."""
    events, world_events = canteen.take(s, req.get("kind", ""))
    return _reply(s, world_events=world_events, notes=[breaks.line(e) for e in events], breaks=events)


ACTIONS = {"visit": _visit, "advance": _advance, "approach": _approach, "effects": _effects, "talk": _talk,
           "pitch": _pitch, "squad": _squad, "face": _face, "avoid": _avoid, "challenge": _challenge, "agm": _agm,
           "act": _act, "break": _break}
ACTIONS.update(training.ACTIONS)  # outcomes, tasks and workshops (web/training.py)
ACTIONS.update(convos.ACTIONS)  # branching conversations (web/convos.py)
ACTIONS.update(product_web.ACTIONS)  # the brief, features, decisions, customers (web/product.py)
ACTIONS.update(canteen.ACTIONS)  # lunch tables, coffee, football, the Friday bar (web/canteen.py)
