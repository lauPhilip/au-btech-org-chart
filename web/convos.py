"""Branching conversations in the browser (org_chart/conversations.py).

``offer`` gives ``web/talk.py`` the option that opens a conversation when a
team member's state calls for one. The rest are ``play.do`` actions,
registered in ``play.ACTIONS``:

    game.do({action: "convo", id})            the colleague's first lines and choices
    game.do({action: "convo_pick", choice})   a choice: the next lines, or the end
    game.do({action: "convo_leave"})          walk away in the middle

Every reply has the usual state, events, lines and save, plus ``convo``.
"""

from __future__ import annotations

from org_chart import conversations, office_events, trust_effects
from org_chart import dialogue_memory as dm
from org_chart.dialogue_content import load_dialogue
from org_chart.dialogue_scene import Scene, name_of


def _play():
    import play
    return play


def _ctx(s, req: dict) -> dict:
    import training
    return training.ctx(s, req)


def offer(s, who: str) -> dict | None:
    """The opener for a conversation ``who`` would have now, or None."""
    camp = s.camp
    if who not in camp.roster:
        return None
    scene = Scene.build(s.world, camp, s.morale, (), office_events.current(s.world))
    held = dm.holds(scene, who, load_dialogue().words, name_of)
    held |= {"notice_warning"} if who in trust_effects.warned(camp) else set()
    key = conversations.available(camp, who, held, s.world.moods.get(who, "focused"))
    return conversations.opener(key, who) if key else None


def _person(s, cid: str) -> dict:
    import play_state
    return play_state.colleague(s.camp, cid)


def _start(s, req: dict) -> str:
    key, _, who = str(req["id"]).partition("@")  # "@who" for a conversation written for anyone
    out = conversations.start(s.camp, key, who or None)
    return _play()._reply(s, convo={**out, "person": _person(s, out["who"])})


def _pick(s, req: dict) -> str:
    out = conversations.pick(s.camp, int(req["choice"]), _ctx(s, req))
    return _play()._reply(s, out.pop("events"), convo={**out, "person": _person(s, out["who"])})


def _leave(s, req: dict) -> str:
    conversations.abandon(s.camp)
    return _play()._reply(s)


ACTIONS = {"convo": _start, "convo_pick": _pick, "convo_leave": _leave}
