"""Breaks in the canteen: lunch together, or a proper break.

The player can take the team to the canteen to eat or rest. Both go through
tiredness (``fatigue.py``): lunch takes a point off everyone it reaches (one
more when Nadia is in the canteen), a proper break clears it. Both also give
a little morale for the next encounter. Lunch costs one slot of the office
clock and can be had once a day; a proper break costs the rest of the day and
can be had once a week. The broken coffee machine makes lunch a flat one, with
no morale. All numbers and lines are in ``content/breaks.yaml``.

Pure and free of I/O beyond reading its rules: the session (``web/canteen.py``)
moves the clock and keeps the morale boost. No dice.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import yaml

from . import office_events
from .approach import clock

KINDS = ("lunch", "rest")


@lru_cache(maxsize=1)
def rules() -> dict:
    text = resources.files("org_chart").joinpath("content", "breaks.yaml").read_text("utf-8")
    return yaml.safe_load(text)


@dataclass
class Taken:
    """When the team last had lunch (a day number) and a proper break (a week)."""
    lunch: int = -1
    rest: int = -1

    def to_dict(self) -> dict:
        return {"lunch": self.lunch, "rest": self.rest}

    @classmethod
    def from_dict(cls, data: dict | None) -> "Taken":
        data = data or {}
        return cls(int(data.get("lunch", -1)), int(data.get("rest", -1)))


def _when(world, kind: str) -> int:
    return clock(world)[1] if rules()[kind]["per"] == "day" else world.week


def team(camp, world) -> list[str]:
    """Who comes along: the squad, and anyone on the team who is in the canteen."""
    here = [c for c in camp.roster if world.where(c) == rules()["room"]]
    return list(dict.fromkeys([*camp.squad, *here]))


def why_not(camp, world, here: str, taken: Taken, kind: str) -> str:
    """Why the break ``kind`` cannot be taken now, or "" when it can."""
    r, why = rules(), rules()["why"]
    if here != r["room"]:
        return why["room"]
    if camp.talk or camp.pending or camp.result or not camp.weeks_left:
        return why["busy"]
    if world.slot >= len(world.site.slots) - 1:
        return why["evening"]
    if not team(camp, world):
        return why["nobody"]
    if getattr(taken, kind) == _when(world, kind):
        return why[kind]
    return ""


def options(camp, world, here: str, taken: Taken) -> list[dict]:
    """The two breaks, for the canteen's spots on the map."""
    return [{"kind": k, "label": rules()[k]["label"], "cost": rules()[k]["cost"],
             "why": why_not(camp, world, here, taken, k)} for k in KINDS]


def _flat(world) -> bool:
    now = office_events.current(world)
    return bool(now and now["id"] == rules()["lunch"]["flat"]["event"])


def take(camp, world, here: str, taken: Taken, kind: str,
         flat: bool | None = None) -> tuple[list[dict], dict, int]:
    """Take a break now. Returns (events, morale boosts by colleague id, slots
    of the office clock it costs). The caller moves the clock on. ``flat`` says
    whether the coffee machine is broken (by default: while its event is on)."""
    if kind not in KINDS:
        raise ValueError(f"unknown break {kind!r}")
    reason = why_not(camp, world, here, taken, kind)
    if reason:
        raise ValueError(reason)
    r = rules()[kind]
    who = team(camp, world)
    variant, ease, boost = kind, r["ease"], int(r["boost"])
    if kind == "lunch":
        helper = r["helper"]["who"]
        if world.where(helper) == rules()["room"]:
            variant, ease = "lunch_helper", ease + int(r["helper"]["ease"])
        if _flat(world) if flat is None else flat:
            variant, boost = "lunch_flat", int(r["flat"]["boost"])
    eased = {}
    for cid in who:
        before = int(camp.fatigue.get(cid, 0))
        camp.fatigue[cid] = 0 if ease == "all" else max(0, before - int(ease))
        if before != camp.fatigue[cid]:
            eased[cid] = before - camp.fatigue[cid]
    setattr(taken, kind, _when(world, kind))
    slots = 1 if kind == "lunch" else len(world.site.slots) - 1 - world.slot
    helper_name = camp._name(r["helper"]["who"]) if kind == "lunch" else ""
    event = {"kind": "break", "break": kind, "variant": variant, "who": [camp._name(c) for c in who],
             "eased": eased, "boost": boost, "helper": helper_name}
    return [event], ({cid: boost for cid in who} if boost else {}), slots


def line(event: dict) -> str:
    return rules()["lines"][event["variant"]].format(**event)
