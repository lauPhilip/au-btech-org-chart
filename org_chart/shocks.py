"""Mid-quarter shocks: a customer cancels, a machine breaks, someone is off sick.

Two or three shocks hit each quarter between weeks 4 and 11. The weeks come
from the game seed alone, and which shock hits comes from the seed and the
week, among the shocks that fit the quarter so far, so the same seed and the
same play always give the same shocks. A shock is announced as an event when
the week changes, lasts a few weeks and ends early if an encounter answers
it. Nothing here touches the campaign's random generator, and no shock can
make the quarter unwinnable: penalties are small and a sick colleague only
ever leaves a team of three or more. All data is in ``content/shocks.yaml``.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import product, quarter_log, stories

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign

KINDS = {"shock", "shock_resolved", "shock_over", "shock_eased"}


@lru_cache(maxsize=1)
def load_shocks() -> dict:
    from .campaign_content import load_campaign
    path = resources.files("org_chart").joinpath("content", "shocks.yaml")
    raw = yaml.safe_load(path.read_text("utf-8"))
    spec = load_campaign()
    for sid, s in raw["shocks"].items():
        for cond in s["resolve"]:
            stories.validate(cond, spec, f"shock {sid}")
        if s["speaker"] not in spec.content.colleagues:
            raise ValueError(f"shock {sid}: unknown speaker")
        if (s.get("needs") or {}).get("room", "reception") not in spec.rooms:
            raise ValueError(f"shock {sid}: unknown room")
        bad = [p for p in (s.get("harder") or {}).get("problems", [])
               if p not in spec.content.problems]
        bad += [m for m in s.get("shorten_moves", []) if m not in spec.content.moves]
        if bad:
            raise ValueError(f"shock {sid}: unknown {bad}")
    return raw


def schedule(seed: int) -> list[int]:
    """The weeks shocks hit in a quarter with this seed."""
    rule = load_shocks()["schedule"]
    rng = random.Random(f"{seed}:shocks")
    low, high = rule["per_quarter"]
    count = rng.randint(int(low), int(high))
    weeks = range(int(rule["first_week"]), int(rule["last_week"]) + 1)
    while True:
        picked = sorted(rng.sample(weeks, count))
        if all(b - a >= int(rule["min_gap"]) for a, b in zip(picked, picked[1:])):
            return picked


def _text(camp: "Campaign", shock: dict, field: str, active: dict) -> str:
    who = camp._name(active["who"]) if active.get("who") else ""
    return shock.get(field, "").format(who=who, title=shock["title"])


def _ready(camp: "Campaign", amount: int) -> str:
    """Move readiness by ``amount`` (every product quality, with a brief) and say so."""
    from . import readiness
    before = camp.readiness
    readiness.change(camp, int(amount), "task", "a shock")
    change = camp.readiness - before
    if not change:
        return ""
    quarter_log.log(camp)["readiness"].append([camp.week, camp.readiness])  # for the debrief
    return f" Readiness {'+' if change > 0 else ''}{change}, now {camp.readiness}%."


def _eligible(camp: "Campaign", sid: str, shock: dict) -> bool:
    needs = shock.get("needs") or {}
    if sid in camp.shocks.get("done", []):
        return False
    if needs.get("room") and needs["room"] not in camp.unlocked:
        return False
    return len(camp.roster) >= int(needs.get("roster", 0))


def _hit(camp: "Campaign", week: int) -> list[dict]:
    data = load_shocks()["shocks"]
    rng = random.Random(f"{camp.seed}:shock:{week}")
    options = [sid for sid, s in data.items() if _eligible(camp, sid, s)]
    if not options:
        return []
    weights = [product.shock_weight(camp, sid) for sid in options]  # the brief and features
    sid = rng.choices(options, weights)[0] if any(w != 1 for w in weights) else rng.choice(options)
    shock = data[sid]
    active = {"id": sid, "week": week, "until": week + int(shock["weeks"])}
    if shock.get("sick"):
        active["who"] = rng.choice(sorted(camp.roster))
        camp.squad = [c for c in camp.squad if c != active["who"]] or [
            next(c for c in camp.roster if c != active["who"])]
    camp.shocks.setdefault("active", []).append(active)
    camp.shocks.setdefault("done", []).append(sid)
    return [{"kind": "shock", "id": sid, "title": shock["title"],
             "who": camp._name(shock["speaker"]), "speaker": shock["speaker"],
             "text": f"News: {_text(camp, shock, 'news', active)} {shock['respond']}",
             "respond": shock["respond"], "teaches": shock["teaches"]}]


def _end(camp: "Campaign", active: dict, how: str) -> list[dict]:
    shock = load_shocks()["shocks"][active["id"]]
    effect = shock["on_resolve" if how == "resolved" else "on_expire"] or {}
    tail = _ready(camp, effect.get("readiness", 0))
    camp.shocks["active"].remove(active)
    camp.shocks.setdefault("log", []).append({"id": active["id"], "end": how})
    quarter_log.log(camp).setdefault("shocks", []).append(
        {"id": active["id"], "week": active["week"], "ended": camp.week, "end": how})
    return [{"kind": f"shock_{'resolved' if how == 'resolved' else 'over'}", "id": active["id"],
             "title": shock["title"], "text": _text(camp, shock, how, active) + tail}]


def after_encounter(camp: "Campaign", battle: "Battle", mode: str, key: str,
                    weeks_before: int) -> list[dict]:
    """Answer, shorten or end the shocks in play, then let new ones hit."""
    data, events = load_shocks()["shocks"], []
    for active in list(camp.shocks.get("active", [])):
        shock = data[active["id"]]
        if active["week"] >= camp.week:
            continue
        if any(stories.matches(c, battle, mode, key) for c in shock["resolve"]):
            events += _end(camp, active, "resolved")
            continue
        used = {m for c in battle.squad for m in c.used}
        if used & set(shock.get("shorten_moves", [])):
            active["until"] -= 1
            events.append({"kind": "shock_eased", "id": active["id"],
                           "text": _text(camp, shock, "eased", active)})
    return events + tick(camp, weeks_before)


def tick(camp: "Campaign", weeks_before: int) -> list[dict]:
    """Weeks went by: shocks that ran out end, and new ones hit. Called after
    an encounter, and when weeks go on the product (product.py)."""
    events = []
    for active in list(camp.shocks.get("active", [])):
        if camp.week >= active["until"] or not camp.weeks_left:
            events += _end(camp, active, "expired")
    if camp.weeks_left:
        for week in schedule(camp.seed):
            if weeks_before < week <= camp.week:
                events += _hit(camp, week)
    return events


# -- what the campaign and the screens read ------------------------------------------

def sick(camp: "Campaign") -> dict[str, int]:
    """Colleague id -> weeks until they are back."""
    return {a["who"]: max(1, a["until"] - camp.week) for a in camp.shocks.get("active", [])
            if a.get("who")}


def check_squad(camp: "Campaign", ids: list[str]) -> None:
    off = [cid for cid in ids if cid in sick(camp)]
    if off:
        raise ValueError(f"{camp._name(off[0])} is off sick and cannot join the squad")


def scale(camp: "Campaign", phases: list[str]) -> float:
    """How much harder the shocks in play make an encounter with these phases."""
    out, data = 1.0, load_shocks()["shocks"]
    for active in camp.shocks.get("active", []):
        harder = data[active["id"]].get("harder") or {}
        if set(harder.get("problems", [])) & set(phases):
            out *= float(harder["scale"])
    return out


def view(camp: "Campaign") -> list[dict]:
    """The shocks in play, for the map's news strip and the header."""
    data, out = load_shocks()["shocks"], []
    for active in camp.shocks.get("active", []):
        shock = data[active["id"]]
        out.append({"id": active["id"], "title": shock["title"],
                    "text": _text(camp, shock, "news", active), "respond": shock["respond"],
                    "teaches": shock["teaches"], "speaker": shock["speaker"],
                    "who": active.get("who"), "weeks_left": max(1, active["until"] - camp.week)})
    return out


def talk_line(camp: "Campaign", cid: str) -> tuple[str, str] | None:
    """(key, line) for a team member to say about the newest shock in play."""
    active = camp.shocks.get("active", [])
    if not active or cid not in camp.roster or cid in sick(camp):
        return None
    now = active[-1]
    shock = load_shocks()["shocks"][now["id"]]
    if cid == shock["speaker"]:
        return f"shock.{now['id']}.{now['week']}.voice", _text(camp, shock, "voice", now)
    return (f"shock.{now['id']}.{now['week']}.mention",
            load_shocks()["mention"].format(title=shock["title"]))


def debrief(camp: "Campaign") -> list[str]:
    """What the shocks of the quarter taught, one line each."""
    data, out = load_shocks()["shocks"], []
    for item in camp.shocks.get("log", []):
        shock = data[item["id"]]
        done = "answered" if item["end"] == "resolved" else "rode out"
        out.append(f"{shock['title']}: you {done} it. {shock['teaches']}")
    return out
