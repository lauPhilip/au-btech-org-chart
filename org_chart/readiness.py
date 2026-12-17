"""How ready the product is for the spring trade fair, from 0 to 100.

Solving problems and winning department heads over move it on; walking away
from problems and losing encounters set it back. At the AGM the board looks
at it: the band it is in scales the AGM's scepticism. All the numbers are in
``campaign.yaml`` under ``readiness``.

Once a brief is picked (``product.py``) readiness is the brief-weighted mean
of five product qualities. A change with no qualities moves every quality by
the amount, so the overall number moves by about the same; ``amounts`` moves
only the qualities named; solving or walking away from a problem moves the
qualities its type touches. The readiness event then carries ``qualities``,
what moved. Without a brief, readiness is the single number it always was.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import product

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign


def _event(camp: "Campaign", before: int, why: str, what: str, moved: dict | None = None) -> list[dict]:
    if camp.readiness == before and not moved:
        return []
    event = {"kind": "readiness", "change": camp.readiness - before,
             "value": camp.readiness, "why": why, "what": what}
    if moved:
        event["qualities"] = moved
    return [event]


def change(camp: "Campaign", amount: int, why: str, what: str = "",
           amounts: dict | None = None) -> list[dict]:
    """Move readiness by ``amount``, or with a brief, the qualities in ``amounts``."""
    before = camp.readiness
    if product.active(camp):
        moved = product.shift(camp, amounts) if amounts else product.everywhere(camp, int(amount))
        return _event(camp, before, why, what, moved)
    spread = round(sum(int(v) for v in (amounts or {}).values()) / len(product.QUALITIES))
    camp.readiness = max(0, min(100, before + int(amount) + spread))
    camp.stats["readiness_peak"] = max(camp.stats.get("readiness_peak", 0), camp.readiness)
    return _event(camp, before, why, what)


def _typed(camp: "Campaign", ptype: str, amount: float, why: str, what: str) -> list[dict]:
    if not product.active(camp):
        return change(camp, round(amount), why, what)
    before = camp.readiness
    return _event(camp, before, why, what, product.by_type(camp, ptype, amount))


def after_encounter(camp: "Campaign", battle: "Battle", mode: str, key: str) -> list[dict]:
    """Call after the encounter is in the history."""
    r = camp.spec.readiness
    if battle.result != "won":
        return change(camp, r["lost"], "lost")
    if mode == "head":
        return change(camp, r["head_won"], "head", camp.spec.content.heads[key].name)
    problem = camp.spec.content.problems[key]
    wins = sum(1 for h in camp.history if h["problem"] == key and h["result"] == "won")
    amount = r["solved"][problem.type.value] * (r["repeat"] if wins > 1 else 1)
    return _typed(camp, problem.type.value, amount, "solved", problem.name)


def avoided(camp: "Campaign", name: str, ptype: str | None = None) -> list[dict]:
    amount = camp.spec.readiness["avoided"]
    if ptype:
        return _typed(camp, ptype, amount, "avoided", name)
    return change(camp, amount, "avoided", name)


def band(camp: "Campaign") -> dict:
    bands = sorted(camp.spec.readiness["bands"], key=lambda b: b["from"])
    return [b for b in bands if b["from"] <= camp.readiness][-1]


def agm_scale(camp: "Campaign") -> float:
    """How much the product scales the AGM: above 1 is harder. With a brief the
    board weighs the qualities by it, and pushes on any key quality still weak."""
    return float(band(camp)["agm"]) * product.agm_scale(camp)
