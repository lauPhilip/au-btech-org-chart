"""What happens to the product along the way: decisions, customer visits and the fair.

Decisions come up from their week on, one at a time, and a colleague brings
each one to the player; a decision left too long is made for you. Customers
visit reception now and then, on weeks drawn from the seed, and the player
picks who meets them. After the AGM the trade fair shows how the product
sold. Everything goes through ``outcomes.apply`` or ``readiness.change`` so
it is logged like any other outcome. Pure: the only dice are seeded from the
campaign's seed, never its generator. Data in ``content/product_events.yaml``.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import outcomes, product, readiness, trust
from .types import Discipline

if TYPE_CHECKING:
    from .campaign import Campaign

KINDS = {"product_decision", "product_decided", "customer", "customer_met", "customer_left"}


@lru_cache(maxsize=1)
def spec() -> dict:
    raw = yaml.safe_load(resources.files("org_chart").joinpath("content", "product_events.yaml").read_text("utf-8"))
    for vid, v in raw["visitors"].items():
        [Discipline(d) for d in v["good"]]
        if v["quality"] not in product.QUALITIES or v["values"] not in product.QUALITIES:
            raise ValueError(f"visitor {vid}: unknown quality")
    for did, d in raw["decisions"].items():
        if not 0 <= int(d["default"]) < len(d["options"]) or d["options"][d["default"]].get("needs"):
            raise ValueError(f"decision {did}: the default must be an option anyone can take")
    return raw


def _say(kind: str, key: str | None = None, **fields) -> dict:
    return {"kind": kind, **fields, "text": spec()["lines"][key or kind.replace("product_", "")].format(**fields)}


def _fits(camp: "Campaign", when: dict | None) -> bool:
    if not when:
        return True
    return (camp.product.get("brief") in when.get("brief", [])
            or bool(set(when.get("feature", [])) & set(camp.product.get("features", []))))


# -- decisions ----------------------------------------------------------------------

def decision(camp: "Campaign") -> dict | None:
    """The decision waiting for the player, with the options they can take."""
    waiting = camp.product.get("decision")
    if not waiting:
        return None
    d = spec()["decisions"][waiting["id"]]
    have = product.disciplines(camp)
    speaker = camp.spec.content.colleagues[d["speaker"]]
    return {"id": waiting["id"], "title": d["title"], "text": d["text"], "teaches": d["teaches"],
            "speaker": {"id": speaker.id, "name": speaker.name, "portrait": speaker.portrait,
                        "role": speaker.role, "discipline": speaker.discipline.value},
            "since": waiting["week"], "until": waiting["week"] + int(spec()["wait"]),
            "options": [{"index": i, "label": o["label"], "needs": Discipline(o["needs"]).label if o.get("needs") else "",
                         "open": not o.get("needs") or o["needs"] in have}
                        for i, o in enumerate(d["options"])]}


def decide(camp: "Campaign", index: int, *, ctx: dict | None = None, default: bool = False) -> list[dict]:
    view = decision(camp)
    if not view:
        raise ValueError("there is no product decision waiting")
    if not 0 <= index < len(view["options"]) or not view["options"][index]["open"]:
        raise ValueError("that option is not open to you")
    d = spec()["decisions"][view["id"]]
    option = d["options"][index]
    camp.product["decision"] = None
    camp.product.setdefault("decided", []).append(
        {"id": view["id"], "week": camp.week, "choice": index, "default": default})
    fx = list(option["effects"]) + [{"kind": "lesson", "id": f"product_{view['id']}", "text": d["teaches"]}]
    events = [_say("product_decided", "defaulted" if default else "decided",
                   id=view["id"], title=d["title"], choice=option["label"])]
    return events + outcomes.apply(camp, fx, {**(ctx or {}), "source": f"decision:{view['id']}",
                                              "title": d["title"]})


def _next_decision(camp: "Campaign") -> list[dict]:
    done = {x["id"] for x in camp.product.get("decided", [])}
    for did, d in spec()["decisions"].items():
        if did not in done and camp.week >= int(d["week"]) and _fits(camp, d.get("when")):
            camp.product["decision"] = {"id": did, "week": camp.week}
            who = camp.spec.content.colleagues[d["speaker"]].name
            return [_say("product_decision", id=did, title=d["title"], who=who, speaker=d["speaker"])]
    return []


# -- customer visits -------------------------------------------------------------------

def visit_weeks(seed: int) -> list[int]:
    rule = spec()["schedule"]
    rng = random.Random(f"{seed}:customers")
    low, high = rule["per_quarter"]
    count = rng.randint(int(low), int(high))
    weeks = range(int(rule["first"]), int(rule["last"]) + 1)
    while True:
        picked = sorted(rng.sample(weeks, count))
        if all(b - a >= int(rule["gap"]) for a, b in zip(picked, picked[1:])):
            return picked


def customer(camp: "Campaign") -> dict | None:
    """The customer waiting in reception, if any."""
    c = camp.product.get("customer")
    if not c:
        return None
    v = spec()["visitors"][c["id"]]
    return {"id": c["id"], "name": v["name"], "role": v["role"], "text": v["text"],
            "until": c["until"], "good": [Discipline(d).label for d in v["good"]],
            "quality": product.label(v["quality"])}


def score(camp: "Campaign", visitor: str, who: str) -> int:
    v = spec()["visitors"][visitor]
    points = 2 if camp.spec.content.colleagues[who].discipline.value in v["good"] else 0
    if trust.at_least(camp, who, "warm"):
        points += 1
    elif not trust.at_least(camp, who, "neutral"):
        points -= 1
    return points


def meet(camp: "Campaign", who: str) -> list[dict]:
    """Send ``who`` from the team to meet the customer in reception."""
    c = camp.product.get("customer")
    if not c:
        raise ValueError("nobody is waiting in reception")
    if who not in camp.roster:
        raise ValueError("only someone on your team can meet the customer")
    v = spec()["visitors"][c["id"]]
    points = score(camp, c["id"], who)
    tier = "good" if points >= 2 else "fair" if points == 1 else "poor"
    res = spec()["results"][tier]
    camp.product["customer"] = None
    camp.product.setdefault("visits", []).append({"id": c["id"], "week": camp.week, "who": who, "result": tier})
    if res["values"]:
        shift = camp.product.setdefault("values", {})
        shift[v["values"]] = round(float(shift.get(v["values"], 0)) + float(res["values"]), 3)
    amounts = {v["quality"]: int(res["amount"])} if res["amount"] else {}
    if res["appeal"]:
        amounts["appeal"] = amounts.get("appeal", 0) + int(res["appeal"])
    name, said = camp._name(who), spec()["lines"]["result"][tier].format(name=v["name"])
    events = [_say("customer_met", who=name, name=v["name"], result=said, tier=tier)]
    return events + readiness.change(camp, 0, "task", f"{name} met {v['name']}", amounts=amounts or {"appeal": 0})


def _visits(camp: "Campaign", weeks_before: int) -> list[dict]:
    events, c = [], camp.product.get("customer")
    if c and camp.week >= c["until"]:
        v = spec()["visitors"][c["id"]]
        camp.product["customer"] = None
        camp.product.setdefault("visits", []).append({"id": c["id"], "week": camp.week, "who": "", "result": "left"})
        events.append(_say("customer_left", name=v["name"]))
        events += readiness.change(camp, 0, "task", f"{v['name']} left unmet",
                                   amounts={"appeal": int(spec()["left"]["appeal"])})
    seen = {x["id"] for x in camp.product.get("visits", [])}
    for week in visit_weeks(camp.seed):
        if weeks_before < week <= camp.week and camp.weeks_left and not camp.product.get("customer"):
            pool = [vid for vid, v in spec()["visitors"].items() if vid not in seen and _fits(camp, v.get("when"))]
            if not pool:
                continue
            vid = random.Random(f"{camp.seed}:customer:{week}").choice(pool)
            v = spec()["visitors"][vid]
            camp.product["customer"] = {"id": vid, "week": camp.week, "until": camp.week + int(spec()["schedule"]["weeks"])}
            events.append(_say("customer", id=vid, name=v["name"], role_lower=v["role"][:1].lower() + v["role"][1:]))
    return events


def after_time(camp: "Campaign") -> list[dict]:
    """Called by ``product.after_time``: decisions that come up or run out, visitors."""
    events = []
    waiting = camp.product.get("decision")
    if waiting and camp.week >= waiting["week"] + int(spec()["wait"]):
        events += decide(camp, int(spec()["decisions"][waiting["id"]]["default"]), default=True)
    if not camp.product.get("decision") and camp.weeks_left:
        events += _next_decision(camp)
    before = int(camp.product.get("clock", camp.product.get("picked_week", 0)))
    camp.product["clock"] = camp.week
    return events + _visits(camp, before)


# -- the trade fair ---------------------------------------------------------------------

def fair(camp: "Campaign") -> dict | None:
    """How the product sold at the spring trade fair, once the board signed off
    at the AGM. A product the board turned down misses the fair: None."""
    if not product.active(camp) or camp.result != "won":
        return None
    rule, q = spec()["fair"], camp.product["q"]
    swing = random.Random(f"{camp.seed}:fair").uniform(-1, 1) * float(rule["swing"])
    points = camp.readiness + swing + float(rule["agm"])
    tier = [t for t in rule["tiers"] if points >= t["from"]][-1]["id"] if points >= 0 else "slow"
    remarks = []
    for r in rule["remarks"]:
        if r.get("feature") and r["feature"] not in camp.product.get("features", []):
            continue
        if ("below" in r and q[r["quality"]] < r["below"]) or ("at_least" in r and q[r["quality"]] >= r["at_least"]):
            remarks.append(r["text"])
    return {"tier": tier, "score": round(points), "headline": rule["lines"][camp.product["brief"]][tier],
            "remarks": remarks[:2], "brief": product.brief(camp)["name"]}
