"""The product panel of the end-of-quarter debrief (``debrief.py``).

What the product looked like over the quarter: the five qualities week by
week, the features and the risks they carried, the decisions and who made
them, and the customers. ``panel`` returns the same shape as the other
panels: ``data`` for the chart, ``metrics`` for the sentence and ``list`` for
the text alternative. The sentences live in ``content/debrief.yaml``.

A feature's risk travels as words (``risk_lines``) and as data
(``risk_parts``), here for the debrief and in ``web/product.py`` for the
whiteboard, so both show the same short risk line (web/words.js riskLine).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import product, product_events, shocks
from .types import ProblemType

if TYPE_CHECKING:
    from .campaign import Campaign


def panel(camp: "Campaign") -> dict:
    data, events = product.spec(), product_events.spec()
    q, w = camp.product["q"], product.weights(camp)
    log = [{"week": wk, **vals} for wk, vals in camp.product.get("log", [])]
    features = [{"name": data["features"][f]["name"], "on": f in camp.product["features"],
                 "risks": risk_lines(data["features"][f].get("risk")),
                 "risk_parts": risk_parts(data["features"][f].get("risk"))}
                for f in [*camp.product["features"], *camp.product.get("cut", [])]]
    decided = []
    for d in camp.product.get("decided", []):
        spec = events["decisions"][d["id"]]
        decided.append({"title": spec["title"], "choice": spec["options"][d["choice"]]["label"],
                        "default": d["default"], "teaches": spec["teaches"]})
    visits = [{"name": events["visitors"][v["id"]]["name"], "result": v["result"],
               "who": camp._name(v["who"]) if v["who"] else ""} for v in camp.product.get("visits", [])]
    ranked = sorted(product.QUALITIES, key=lambda k: q[k])
    key = max(product.QUALITIES, key=lambda k: w[k])
    m = {"brief": product.brief(camp)["name"], "best": product.label(ranked[-1]).lower(), "best_value": q[ranked[-1]],
         "worst": product.label(ranked[0]).lower(), "worst_value": q[ranked[0]],
         "key": product.label(key).lower(), "key_value": q[key], "weak": len(product.weak_spots(camp)),
         "features": len(camp.product["features"]), "cut": len(camp.product.get("cut", [])),
         "decided": len(decided), "defaulted": sum(1 for d in decided if d["default"]),
         "visits_good": sum(1 for v in visits if v["result"] == "good"),
         "visits_missed": sum(1 for v in visits if v["result"] == "left")}
    listed = "; ".join(f"{product.label(k)} {q[k]} (the board's weight {round(w[k] * 100)}%)" for k in product.QUALITIES)
    listed += ". Features: " + (", ".join(f["name"] for f in features if f["on"]) or "none")
    listed += ". Decisions: " + ("; ".join(f"{d['title']}: {d['choice']}" for d in decided) or "none")
    return {"data": {"weeks": camp.spec.quarter_weeks, "log": log, "labels": {k: product.label(k) for k in product.QUALITIES},
                     "weights": {k: round(w[k] * 100) for k in product.QUALITIES}, "features": features,
                     "decisions": decided, "visits": visits, "brief": m["brief"]},
            "metrics": m, "list": listed}


def words(camp: "Campaign") -> dict:
    """What the board and the presentation cards say about the product, for
    {placeholders} in presentations.yaml and board.yaml."""
    q, w = camp.product["q"], product.weights(camp)
    ranked = sorted(product.QUALITIES, key=lambda k: q[k])
    key = max(product.QUALITIES, key=lambda k: w[k])
    b = product.brief(camp)
    risky = [data["name"] for f in camp.product.get("features", [])
             if (data := product.spec()["features"][f]).get("risk")]
    feature_risk = (f"{risky[0]} is our biggest bet. It invites trouble, and here is who owns that risk."
                    if risky else "We kept the product simple on purpose, so the risks are the brief's own. Here they are.")
    return {"brief": b["name"], "short": b["short"], "best": product.label(ranked[-1]), "best_value": q[ranked[-1]],
            "worst": product.label(ranked[0]), "worst_value": q[ranked[0]], "key": product.label(key).lower(),
            "key_value": q[key], "feature_risk": feature_risk}


def risk_lines(risk: dict | None) -> list[str]:
    """A feature's or brief's risk in plain words, in full."""
    out, titles = [], {k: v["title"] for k, v in shocks.load_shocks()["shocks"].items()}
    for t, x in ((risk or {}).get("types") or {}).items():
        out.append(f"{ProblemType(t).label} problems hit {round((float(x) - 1) * 100)}% harder")
    for sid, x in ((risk or {}).get("shocks") or {}).items():
        out.append(f"\u201c{titles[sid]}\u201d is {x:g} times as likely")
    return out


def risk_parts(risk: dict | None) -> list[dict]:
    """The same risk as data, for the one-line summary (web/words.js riskLine)."""
    titles = {k: v["title"] for k, v in shocks.load_shocks()["shocks"].items()}
    return ([{"kind": "type", "label": ProblemType(t).label, "pct": round((float(x) - 1) * 100)}
             for t, x in ((risk or {}).get("types") or {}).items()]
            + [{"kind": "shock", "title": titles[sid], "times": float(x)}
               for sid, x in ((risk or {}).get("shocks") or {}).items()])
