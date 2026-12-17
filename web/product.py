"""The product bridge: the brief, features, decisions and customers in the browser.

Like ``training.py``, these are ``play.do`` actions that read the session
``play.py`` holds, and ``view`` adds the product to every snapshot:

    game.do({action: "brief", brief: "heath"})     write the brief on the whiteboard
    game.do({action: "feature", id})               add a feature; costs office-clock time
    game.do({action: "cut", id})                   cut a feature
    game.do({action: "decide", index})             answer the product decision waiting
    game.do({action: "customer", who})             send someone to meet the customer

The engine is ``org_chart/product.py`` and ``product_events.py``.
"""

from __future__ import annotations

from org_chart import product as P
from org_chart import product_events as PE
from org_chart import shocks, trust
from org_chart.types import Discipline, ProblemType
from world_play import advance, catch_up

# Map things (web/floorplan.json, "product": ...) and when they show.
MILESTONE_SPOTS = ("product_sketch", "product_prototype", "product_box")


def _play():
    import play  # play.py imports this module, so import it when called
    return play


def _cost(f: dict) -> str:
    if f.get("weeks"):
        return f"{f['weeks']} week{'' if f['weeks'] == 1 else 's'}"
    return {2: "half a day", 4: "a whole day"}.get(int(f.get("slots", 0)), f"{f.get('slots', 0)} slots")


def risk_lines(risk: dict | None) -> list[str]:
    """A feature's or brief's risk in plain words."""
    out, titles = [], {k: v["title"] for k, v in shocks.load_shocks()["shocks"].items()}
    for t, x in ((risk or {}).get("types") or {}).items():
        out.append(f"{ProblemType(t).label} problems hit {round((float(x) - 1) * 100)}% harder")
    for sid, x in ((risk or {}).get("shocks") or {}).items():
        out.append(f"\u201c{titles[sid]}\u201d is {x:g} times as likely")
    return out


def risk_parts(risk: dict | None) -> list[dict]:
    """The same risk as data, for the one-line summary on the cards (web/words.js riskLine)."""
    titles = {k: v["title"] for k, v in shocks.load_shocks()["shocks"].items()}
    return ([{"kind": "type", "label": ProblemType(t).label, "pct": round((float(x) - 1) * 100)}
             for t, x in ((risk or {}).get("types") or {}).items()]
            + [{"kind": "shock", "title": titles[sid], "times": float(x)}
               for sid, x in ((risk or {}).get("shocks") or {}).items()])


def _brief(bid: str, b: dict) -> dict:
    return {"id": bid, "name": b["name"], "short": b["short"], "pitch": b["pitch"], "board": b["board"],
            "weights": {q: round(b["weights"][q] * 100) for q in P.QUALITIES},
            "features": [P.spec()["features"][f]["name"] for f in b["features"]],
            "risks": risk_lines(b.get("risk")), "risk_parts": risk_parts(b.get("risk"))}


def _feature(camp, fid: str) -> dict:
    f = P.spec()["features"][fid]
    return {"id": fid, "name": f["name"], "on": fid in camp.product.get("features", []),
            "cut": fid in camp.product.get("cut", []), "why": P.why_not(camp, fid), "cost": _cost(f),
            "needs": [Discipline(d).label for d in f["needs"]], "qualities": dict(f["qualities"]),
            "risks": risk_lines(f.get("risk")), "risk_parts": risk_parts(f.get("risk")), "teaches": f["teaches"]}


def qualities(camp) -> list[dict]:
    w, q = P.weights(camp), camp.product["q"]
    weak = P.weak_spots(camp)
    return [{"id": k, "label": P.label(k), "value": q[k], "weight": round(w[k] * 100), "weak": k in weak,
             "meaning": P.spec()["qualities"][k]["meaning"]} for k in P.QUALITIES]


def meter(s) -> dict | None:
    """The header's product meter: overall readiness and the five qualities."""
    camp = s.camp
    if not P.active(camp):
        return None
    return {"brief": P.brief(camp)["name"], "value": camp.readiness, "qualities": qualities(camp)}


def _team(camp) -> list[dict]:
    names, sick = camp.spec.content.colleagues, shocks.sick(camp)
    return [{"id": c, "name": names[c].name, "portrait": names[c].portrait, "trust": trust.label(camp, c),
             "discipline": {"id": names[c].discipline.value, "label": names[c].discipline.label}}
            for c in camp.roster if c not in sick]


def view(s) -> dict:
    """What the whiteboard, the product card and the milestone objects show."""
    camp = s.camp
    data = P.spec()
    out = {"brief": None, "briefs": [_brief(k, b) for k, b in data["briefs"].items()],
           "spots": ["product_board"], "decision": None, "customer": None}
    if not P.active(camp):
        return out
    stage = P.milestone(camp)
    b = P.brief(camp)
    out.update(brief=_brief(camp.product["brief"], b), qualities=qualities(camp), value=camp.readiness,
               features=[_feature(camp, f) for f in b["features"]], max_features=int(data["max_features"]),
               cut_rule=dict(data["cut"]), stage=stage,
               milestones=[{"id": m["id"], "name": m["name"], "text": m["text"], "reached": i <= stage}
                           for i, m in enumerate(data["milestones"])],
               risks=[r for f in camp.product.get("features", []) for r in risk_lines(data["features"][f].get("risk"))],
               decision=PE.decision(camp), team=_team(camp))
    out["spots"] += list(MILESTONE_SPOTS[: stage + 1])
    c = PE.customer(camp)
    if c:
        out["customer"] = c
        out["spots"].append("product_customer")
    return out


# -- actions ---------------------------------------------------------------------------

def _ctx(s, req: dict) -> dict:
    import training
    return training.ctx(s, req)


def _brief_action(s, req: dict) -> str:
    return _play()._reply(s, P.pick(s.camp, str(req["brief"])))


def _feature_action(s, req: dict) -> str:
    fid = str(req["id"])
    events = P.add(s.camp, fid)
    world = []
    f = P.spec()["features"][fid]
    for _ in range(int(f.get("slots", 0))):
        world += advance(s)  # the office clock moves on: the team spent the time on it
    if f.get("weeks"):
        world += catch_up(s)
    return _play()._reply(s, events, world)


def _cut_action(s, req: dict) -> str:
    return _play()._reply(s, P.cut(s.camp, str(req["id"])))


def _decide_action(s, req: dict) -> str:
    return _play()._reply(s, PE.decide(s.camp, int(req["index"]), ctx=_ctx(s, {"source": "decision"})))


def _customer_action(s, req: dict) -> str:
    who = str(req["who"])
    if who in shocks.sick(s.camp):
        raise ValueError(f"{s.camp._name(who)} is off sick")
    return _play()._reply(s, PE.meet(s.camp, who))


ACTIONS = {"brief": _brief_action, "feature": _feature_action, "cut": _cut_action,
           "decide": _decide_action, "customer": _customer_action}
