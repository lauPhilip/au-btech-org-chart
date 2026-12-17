"""The presentation bridge: a talk at the lectern in the browser.

Like ``play.py``, every function takes one JSON string and returns one. It
reads the campaign session that ``play.py`` holds. A talk in progress lives
only here (leaving the lectern forfeits it); when it ends, the campaign is
scored with ``org_chart.presentations.finish`` and the outcome effects go
through ``org_chart.outcomes.apply``, and the reply carries the campaign's
new ``state`` and ``save`` like any ``play.py`` reply.

    present.options({"audience": "colleagues"})  -> topic, presenters, why not
    present.start({"audience": "board", "presenter": "soren"})
    present.play({"card": "admit_risk"})
    present.answer({"index": 0})
    present.abandon({})
"""

from __future__ import annotations

import json

import play
import training
from org_chart import outcomes
from org_chart import presentations as P
from org_chart.campaign_lines import line as camp_line
from org_chart.types import Discipline

_talk: P.Talk | None = None


def _session():
    if not play._s:
        raise ValueError("there is no quarter going on")
    return play._s


def _presenters(camp) -> list[dict]:
    names = camp.spec.content.colleagues
    return [{"id": c, "name": names[c].name, "portrait": names[c].portrait, "role": names[c].role,
             "discipline": {"id": names[c].discipline.value, "label": names[c].discipline.label}}
            for c in camp.squad]


def _topic(camp, audience: str) -> str:
    return "agm" if audience == "board" else P.topic_for(camp)


def _card(card: dict) -> dict:
    need = card.get("needs")
    return {"id": card["id"], "label": card["label"],
            "unlocked_by": "About the product" if need == "brief" else Discipline(need).label if need else "",
            "product": need == "brief"}  # a card about the product (product.py) needs a brief, not a discipline


def view(ctx: dict) -> dict:
    t, data = _talk, P.spec()
    aud = data["audiences"][t.audience]
    out = {"topic": t.topic, "title": data["topics"][t.topic]["title"], "audience": t.audience,
           "audience_name": aud["name"], "scene": aud["scene"], "presenter": t.presenter,
           "round": min(t.round, len(t.stages) - 1), "rounds": len(t.stages), "mood": t.mood,
           "stage": data["stage_names"][t.stages[min(t.round, len(t.stages) - 1)]],
           "cards": [_card(c) for c in P.offer(t, ctx)], "question": None, "done": t.done}
    if t.question is not None:
        q = P._question(t)
        out["question"] = {"speaker": q["speaker"], "role": q.get("role", ""), "portrait": q.get("portrait", ""),
                           "crop": q.get("crop", ""), "text": q["text"], "answers": [{"index": i, "text": a["text"]}
                                                          for i, a in enumerate(P.answers(t, ctx))]}
    if t.done:
        out["result"] = P.result(t)
    return out


def _lines(events: list[dict]) -> list[dict]:
    out = []
    for e in events:
        out.append({"kind": e["kind"], "text": P.line(e)})
        if "fit" in e:
            out.append({"kind": "react", "text": P.reaction(e["fit"]), "fit": e["fit"]})
    return out


def _apply(s, effects: list[dict]) -> list[dict]:
    """The outcome effects of a talk, through the outcomes contract (docs/training.md)."""
    title = P.spec()["topics"][_talk.topic]["title"]
    return outcomes.apply(s.camp, effects, training.ctx(s, {"source": f"scene:present_{_talk.topic}",
                                                             "title": f"the talk on {title[0].lower()}{title[1:]}"}))


def _reply(events: list[dict]) -> str:
    s = _session()
    ctx = P.context(s.camp)
    body = {"talk": view(ctx), "events": events, "lines": _lines(events)}
    if _talk.done:
        s.camp.stats.pop("presenting", None)
        done, effects = P.finish(s.camp, _talk)
        after = _apply(s, effects)
        body["outcome"] = {"events": done + after, "effects": effects,
                           "lines": [P.line(e) for e in done] + [camp_line(e) for e in after if camp_line(e)]}
    # Every step carries the save, so a reload knows a talk was going on (``forfeit``).
    body.update({k: v for k, v in json.loads(play._reply(s)).items() if k in ("state", "save")})
    return json.dumps(body)


def forfeit(s) -> list[dict]:
    """After loading a save: a talk that was going on is forfeited like walking
    away. A meeting-room talk uses up the week's talk; the board's opening
    counts as given, with no view either way."""
    global _talk
    _talk = None
    live = s.camp.stats.pop("presenting", None)
    if not live:
        return []
    lines = P.spec()["lines"]
    if live["audience"] == "board":
        s.camp.stats.setdefault("agm_opening", {"mood": 0, "scale": 1.0, "forfeit": True})
        return [{"kind": "forfeit", "text": lines["forfeit_board"]}]
    rec = P._record(s.camp)
    rec["weeks"] = sorted(set(rec["weeks"]) | {int(live["week"])})
    return [{"kind": "forfeit", "text": lines["forfeit"]}]


def _error(err: Exception) -> str:
    return json.dumps({"error": str(err)})


def options(request: str = "{}") -> str:
    """What the lectern offers now: the topic, who can present, and why not."""
    try:
        s = _session()
        audience = json.loads(request or "{}").get("audience", "colleagues")
        topic = _topic(s.camp, audience)
        why = "" if audience == "board" else P.why_not(s.camp)
        return json.dumps({"audience": audience, "topic": topic, "title": P.spec()["topics"][topic]["title"],
                           "audience_name": P.spec()["audiences"][audience]["name"],
                           "presenters": _presenters(s.camp), "why": why,
                           "given": "agm_opening" in s.camp.stats})
    except (ValueError, KeyError) as err:
        return _error(err)


def start(request: str) -> str:
    global _talk
    try:
        s = _session()
        req = json.loads(request)
        audience = req.get("audience", "colleagues")
        why = "" if audience == "board" else P.why_not(s.camp)
        if why:
            raise ValueError(why)
        who = req.get("presenter") or s.camp.squad[0]
        if who not in s.camp.squad:
            raise ValueError("pick someone from your squad to present with you")
        topic = _topic(s.camp, audience)
        seed = s.camp.seed * 1009 + s.camp.week
        _talk, events = P.start(topic, who, s.camp._name(who), P.context(s.camp), seed)
        s.camp.stats["presenting"] = {"audience": audience, "week": s.camp.week}
        return _reply(events)
    except (ValueError, KeyError, IndexError) as err:
        return _error(err)


def _step(fn) -> str:
    if not _talk or _talk.done:
        return _error(ValueError("there is no presentation going on"))
    try:
        return _reply(fn(_talk, P.context(_session().camp)))
    except (ValueError, KeyError) as err:
        return _error(err)


def play_card(request: str) -> str:
    card = json.loads(request)["card"]
    return _step(lambda t, ctx: P.play(t, card, ctx))


def answer(request: str) -> str:
    index = int(json.loads(request)["index"])
    return _step(lambda t, ctx: P.answer(t, index, ctx))


def abandon(request: str = "{}") -> str:
    """Leave the lectern: the talk is forfeited and nothing is scored."""
    global _talk
    if _talk and not _talk.done and _talk.audience == "colleagues" and play._s:
        rec = P._record(play._s.camp)  # the week's talk is used up
        rec["weeks"] = sorted(set(rec["weeks"]) | {play._s.camp.week})
    if play._s:
        play._s.camp.stats.pop("presenting", None)
    _talk = None
    return json.dumps({"ok": True})
