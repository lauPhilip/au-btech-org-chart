"""Trust: how much each colleague trusts the project lead.

Trust runs from -100 to 100 and starts where ``content/trust.yaml`` puts each
colleague, which follows their personality. Anything between encounters that
treats a person well or badly (a tone in conversation, a long spell on the
bench, a promise kept in a task, lunch together) calls ``change``:

    events = trust.change(camp, "kasper", 5, "you asked how the model was going")

Every change is clamped, returns events with a written line, and is recorded
in the quarter log for the debrief. The values live in
``camp.stats["trust"]`` (colleague id -> trust), so they travel with the save
as plain JSON and an older save simply starts everyone at their start value.
A colleague is "met" once they have a stored value; ``meet`` stores one.
Pure and free of dice. See docs/trust.md.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import quarter_log

if TYPE_CHECKING:
    from .campaign import Campaign

LOW, HIGH = -100, 100
KINDS = {"trust_up", "trust_down", "trust_band"}


@lru_cache(maxsize=1)
def rules() -> dict:
    text = resources.files("org_chart").joinpath("content", "trust.yaml").read_text("utf-8")
    data = yaml.safe_load(text)
    froms = [b["from"] for b in data["bands"]]
    if froms != sorted(froms) or froms[0] != LOW:
        raise ValueError("trust bands must start at -100 and rise")
    if any(not LOW <= int(v) <= HIGH for v in data["start"].values()):
        raise ValueError("trust start values are between -100 and 100")
    return data


def _book(camp: "Campaign") -> dict:
    return camp.stats.setdefault("trust", {})


def _known(camp: "Campaign", who: str) -> None:
    if who not in camp.spec.content.colleagues:
        raise ValueError(f"unknown colleague {who!r}")


def start(who: str) -> int:
    return int(rules()["start"].get(who, 0))


def level(camp: "Campaign", who: str) -> int:
    """Trust from -100 to 100; a colleague never met is at their start value."""
    _known(camp, who)
    return int(_book(camp).get(who, start(who)))


def band(camp: "Campaign", who: str) -> dict:
    value = level(camp, who)
    return [b for b in rules()["bands"] if value >= b["from"]][-1]


def label(camp: "Campaign", who: str) -> str:
    """Cold, Wary, Neutral, Warm or Loyal."""
    return band(camp, who)["label"]


def at_least(camp: "Campaign", who: str, band_id: str) -> bool:
    """True if ``who`` is in band ``band_id`` or a warmer one."""
    ids = [b["id"] for b in rules()["bands"]]
    return ids.index(band(camp, who)["id"]) >= ids.index(band_id)


def meet(camp: "Campaign", who: str) -> None:
    """Remember that the player has met ``who``, at their start value."""
    _known(camp, who)
    _book(camp).setdefault(who, start(who))


def met(camp: "Campaign") -> list[str]:
    """Everyone the player has met or recruited, in roster order first."""
    return list(dict.fromkeys([*camp.roster, *_book(camp)]))


def _say(kind: str, **fields) -> dict:
    return {"kind": kind, **fields, "text": rules()["lines"][kind].format(**fields)}


def change(camp: "Campaign", who: str, amount: int, why: str) -> list[dict]:
    """Move ``who``'s trust by ``amount`` (clamped to the limit and to -100..100).
    ``why`` finishes the sentence "... trusts you a little more: <why>"."""
    _known(camp, who)
    limit = int(rules()["limit"])
    amount = max(-limit, min(limit, int(amount)))
    before_band, before = band(camp, who), level(camp, who)
    after = max(LOW, min(HIGH, before + amount))
    _book(camp)[who] = after
    if after == before:
        return []
    name = camp.spec.content.colleagues[who].name
    moved = after - before
    events = [_say("trust_up" if moved > 0 else "trust_down", who=name, id=who,
                   amount=f"{moved:+d}", why=why, level=after)]
    now = band(camp, who)
    if now["id"] != before_band["id"]:
        events.append(_say("trust_band", who=name, id=who, label=now["label"], band=now["id"]))
    book = quarter_log.log(camp).setdefault("trust", [])
    book.append({"who": who, "amount": moved, "why": why, "week": camp.week, "level": after})
    return events


def view(camp: "Campaign") -> dict:
    """``state.trust`` for the browser: every recruited and met colleague."""
    out = {}
    for cid in met(camp):
        b = band(camp, cid)
        out[cid] = {"level": level(camp, cid), "label": b["label"], "band": b["id"],
                    "meaning": b["meaning"], "recruited": cid in camp.roster}
    return out


def debrief(camp: "Campaign") -> list[str]:
    """A closing line about who the player brought closer and who drifted."""
    moves = quarter_log.log(camp).get("trust", [])
    if not moves:
        return []
    names = camp.spec.content.colleagues
    net: dict[str, int] = {}
    for m in moves:
        net[m["who"]] = net.get(m["who"], 0) + m["amount"]
    best = max(net, key=lambda c: (net[c], c))
    worst = min(net, key=lambda c: (net[c], c))
    out = []
    if net[best] > 0:
        out.append(f"{names[best].name} ends the quarter trusting you most ({label(camp, best)}).")
    if net[worst] < 0:
        out.append(f"{names[worst].name} drifted furthest ({label(camp, worst)}). "
                   "People are not interchangeable: how you treat them carries over.")
    return out
