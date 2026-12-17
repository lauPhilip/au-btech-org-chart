"""The product: a brief, five qualities and a few features with trade-offs.

At the start of the quarter the player picks a brief at the open office
whiteboard. From then on the product has five qualities from 0 to 100
(appeal, quality, cost, safety, compliance) and the campaign's single
``readiness`` number is their mean, weighted by what the brief's board and
customers value. ``readiness.py`` keeps its API: a change with no quality
moves every quality, a change for one quality moves only that one, and
solving or walking away from a problem moves the qualities its type touches.
Features add qualities and risk: problems of some types get harder and some
shocks get likelier. A quarter with no brief keeps the single number, so
older saves and the tests that never pick a brief play as before.

Pure and free of dice. The state lives in ``camp.product`` (plain JSON) and
all data in ``content/product.yaml``.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from .types import Discipline, ProblemType

if TYPE_CHECKING:
    from .campaign import Campaign

QUALITIES = ("appeal", "quality", "cost", "safety", "compliance")
KINDS = {"product_brief", "product_feature", "product_cut", "product_milestone"}


@lru_cache(maxsize=1)
def spec() -> dict:
    raw = yaml.safe_load(resources.files("org_chart").joinpath("content", "product.yaml").read_text("utf-8"))
    validate(raw)
    return raw


def validate(raw: dict) -> None:
    """Raise ``ValueError`` if the product file points at things that do not exist."""
    if tuple(raw["qualities"]) != QUALITIES:
        raise ValueError(f"product: the qualities are {QUALITIES}")
    if set(raw["types"]) != {t.value for t in ProblemType}:
        raise ValueError("product: every problem type needs its qualities")
    for t, share in raw["types"].items():
        if set(share) - set(QUALITIES) or abs(sum(share.values()) - 1) > 1e-6:
            raise ValueError(f"product: type {t} must share 1 between known qualities")
    for bid, b in raw["briefs"].items():
        if set(b["weights"]) != set(QUALITIES) or abs(sum(b["weights"].values()) - 1) > 1e-6:
            raise ValueError(f"brief {bid}: weights must cover every quality and add up to 1")
        if set(b["start"]) - set(QUALITIES) or set(b["features"]) - set(raw["features"]):
            raise ValueError(f"brief {bid}: unknown quality or feature")
        _check_risk(b.get("risk"), f"brief {bid}")
    for fid, f in raw["features"].items():
        [Discipline(d) for d in f["needs"]]
        if set(f["qualities"]) - set(QUALITIES):
            raise ValueError(f"feature {fid}: unknown quality")
        _check_risk(f.get("risk"), f"feature {fid}")


def _check_risk(risk: dict | None, where: str) -> None:
    for t in (risk or {}).get("types", {}):
        ProblemType(t)
    from .shocks import load_shocks
    if bad := set((risk or {}).get("shocks", {})) - set(load_shocks()["shocks"]):
        raise ValueError(f"{where}: unknown shocks {sorted(bad)}")


def label(q: str) -> str:
    return spec()["qualities"][q]["label"]


# -- reading the state ------------------------------------------------------------

def active(camp: "Campaign") -> bool:
    return bool(camp.product.get("brief"))


def brief(camp: "Campaign") -> dict | None:
    return spec()["briefs"].get(camp.product.get("brief", ""))


def qualities(camp: "Campaign") -> dict[str, int]:
    return dict(camp.product.get("q", {}))


def weights(camp: "Campaign") -> dict[str, float]:
    """What the board values: the brief's weights, shifted by customer visits."""
    b, shift = brief(camp), camp.product.get("values", {})
    raw = {q: max(0.02, b["weights"][q] + float(shift.get(q, 0))) for q in QUALITIES}
    total = sum(raw.values())
    return {q: raw[q] / total for q in QUALITIES}


def overall(camp: "Campaign") -> int:
    w, q = weights(camp), camp.product["q"]
    return int(round(sum(w[k] * q[k] for k in QUALITIES)))


def _sync(camp: "Campaign") -> None:
    camp.readiness = overall(camp)
    camp.stats["readiness_peak"] = max(camp.stats.get("readiness_peak", 0), camp.readiness)
    book = camp.product.setdefault("log", [])
    point = [camp.week, dict(camp.product["q"])]
    if book and book[-1][0] == camp.week:
        book[-1] = point  # one point a week: the latest
    else:
        book.append(point)


def shift(camp: "Campaign", amounts: dict[str, float]) -> dict[str, int]:
    """Move qualities by ``amounts``; returns what actually moved."""
    q, moved = camp.product["q"], {}
    for k, amount in amounts.items():
        before = q[k]
        q[k] = max(0, min(100, before + int(round(amount))))
        if q[k] != before:
            moved[k] = q[k] - before
    _sync(camp)
    return moved


def everywhere(camp: "Campaign", amount: int) -> dict[str, int]:
    return shift(camp, {k: amount for k in QUALITIES})


def by_type(camp: "Campaign", ptype: str, amount: float) -> dict[str, int]:
    """A solved (positive) or avoided (negative) problem of type ``ptype``."""
    pool = float(spec()["pool"]) * amount
    return shift(camp, {k: pool * s for k, s in spec()["types"][ptype].items()})


def _say(kind: str, **fields) -> dict:
    return {"kind": kind, **fields, "text": spec()["lines"][kind.split("_")[1]].format(**fields)}


# -- the brief ------------------------------------------------------------------------

def pick(camp: "Campaign", brief_id: str) -> list[dict]:
    """Write the brief on the whiteboard. Once a quarter, while it runs."""
    if camp.result:
        raise RuntimeError(f"the quarter is over: {camp.result}")
    if active(camp):
        raise ValueError("the brief is already on the whiteboard")
    b = spec()["briefs"].get(brief_id)
    if not b:
        raise ValueError(f"unknown brief {brief_id!r}")
    start = int(camp.readiness)
    camp.product.update(brief=brief_id, features=[], cut=[], values={},
                        q={k: max(0, min(100, start + int(b["start"].get(k, 0)))) for k in QUALITIES})
    camp.product["picked_week"] = camp.week
    _sync(camp)
    return [_say("product_brief", brief=brief_id, name=b["name"], short=b["short"], board=b["board"])]


# -- features ---------------------------------------------------------------------------

def disciplines(camp: "Campaign") -> set[str]:
    return {camp.spec.content.colleagues[c].discipline.value for c in camp.roster}


def why_not(camp: "Campaign", fid: str) -> str:
    """Why feature ``fid`` cannot be added now, or ""."""
    f, have = spec()["features"][fid], camp.product.get("features", [])
    if not active(camp):
        return "Pick a brief first."
    if fid not in brief(camp)["features"]:
        return "That feature does not fit this brief."
    if fid in have:
        return "Already in the product."
    if fid in camp.product.get("cut", []):
        return "Cut earlier this quarter."
    if len(have) >= int(spec()["max_features"]):
        return f"The product already has {len(have)} features. Cut one first."
    missing = [Discipline(d).label for d in f["needs"] if d not in disciplines(camp)]
    if missing:
        return f"Needs {' and '.join(missing)} on the team."
    if f.get("weeks") and camp.weeks_left <= int(f["weeks"]):
        return "There is not enough of the quarter left."
    return ""


def add(camp: "Campaign", fid: str) -> list[dict]:
    """Add a feature. Spends its weeks here; the browser spends its clock slots."""
    camp._check_open(needs_time=True)
    if fid not in spec()["features"]:
        raise ValueError(f"unknown feature {fid!r}")
    if why := why_not(camp, fid):
        raise ValueError(why)
    f = spec()["features"][fid]
    camp.product["features"].append(fid)
    camp.product.setdefault("added", {})[fid] = camp.week
    from . import readiness
    events = [_say("product_feature", feature=fid, name=f["name"], teaches=f["teaches"])]
    events += readiness.change(camp, 0, "feature", f["name"], amounts=f["qualities"])
    return events + spend_weeks(camp, int(f.get("weeks", 0)))


def cut(camp: "Campaign", fid: str) -> list[dict]:
    """Cut a feature: its qualities go, its risk goes, appeal drops a little
    more and everyone on the team gets a breather."""
    camp._check_open(needs_time=False)
    if fid not in camp.product.get("features", []):
        raise ValueError("that feature is not in the product")
    f, rule = spec()["features"][fid], spec()["cut"]
    camp.product["features"].remove(fid)
    camp.product["cut"].append(fid)
    back = {k: -v for k, v in f["qualities"].items()}
    back["appeal"] = back.get("appeal", 0) + int(rule["appeal"])
    for cid in camp.roster:
        camp.fatigue[cid] = max(0, int(camp.fatigue.get(cid, 0)) - int(rule["rest"]))
    from . import readiness
    return [_say("product_cut", feature=fid, name=f["name"])] + readiness.change(
        camp, 0, "cut", f["name"], amounts=back)


def spend_weeks(camp: "Campaign", weeks: int) -> list[dict]:
    """Weeks spent on the product: time passes and shocks still hit."""
    if not weeks:
        return []
    from . import shocks
    before = camp.week
    camp.week = min(camp.spec.quarter_weeks, camp.week + weeks)
    events = [{"kind": "time", "week": camp.week, "left": camp.weeks_left}]
    if not camp.weeks_left:
        events.append({"kind": "quarter_over"})
    return events + shocks.tick(camp, before) + after_time(camp)


# -- risk ------------------------------------------------------------------------------

def _risks(camp: "Campaign") -> list[dict]:
    if not active(camp):
        return []
    return [brief(camp).get("risk") or {}] + [spec()["features"][f].get("risk") or {}
                                             for f in camp.product.get("features", [])]


def risk(camp: "Campaign", phases: list[str], mode: str = "problem") -> float:
    """How much harder the product's risks make an encounter with these phases.
    Only problems feel it: heads and the board judge the product as it is."""
    if mode != "problem":
        return 1.0
    problems = camp.spec.content.problems
    types = {problems[p].type.value for p in phases if p in problems}
    out = 1.0
    for r in _risks(camp):
        for t, scale in (r.get("types") or {}).items():
            out *= float(scale) if t in types else 1.0
    return out


def shock_weight(camp: "Campaign", sid: str) -> float:
    out = 1.0
    for r in _risks(camp):
        out *= float((r.get("shocks") or {}).get(sid, 1))
    return out


# -- milestones and the AGM -----------------------------------------------------------

def milestone(camp: "Campaign") -> int:
    """The index of the latest milestone reached, or -1 with no brief."""
    if not active(camp):
        return -1
    reached = [i for i, m in enumerate(spec()["milestones"])
               if camp.week >= int(m["week"]) or camp.readiness >= int(m["ready"])]
    return max(max(reached, default=0), int(camp.product.get("stage", 0)))


def after_time(camp: "Campaign") -> list[dict]:
    """After an encounter or weeks spent: a new milestone, decisions, visitors."""
    if not active(camp):
        return []
    events, now = [], milestone(camp)
    while int(camp.product.get("stage", 0)) < now:
        camp.product["stage"] = int(camp.product.get("stage", 0)) + 1
        m = spec()["milestones"][camp.product["stage"]]
        events.append(_say("product_milestone", id=m["id"], name=m["name"], text=m["text"]))
    from . import product_events
    return events + product_events.after_time(camp)


def weak_spots(camp: "Campaign") -> list[str]:
    """Qualities the board values that are still weak."""
    if not active(camp):
        return []
    rule, w, q = spec()["agm"], weights(camp), camp.product["q"]
    return [k for k in QUALITIES if w[k] >= float(rule["key"]) and q[k] < int(rule["below"])]


def agm_scale(camp: "Campaign") -> float:
    return float(spec()["agm"]["scale"]) ** len(weak_spots(camp))
