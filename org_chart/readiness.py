"""How ready the product is for the spring trade fair, from 0 to 100.

Solving problems and winning department heads over move it on; walking away
from problems and losing encounters set it back. At the AGM the board looks
at it: the band it is in scales the AGM's scepticism. All the numbers are in
``campaign.yaml`` under ``readiness``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign


def change(camp: "Campaign", amount: int, why: str, what: str = "") -> list[dict]:
    before = camp.readiness
    camp.readiness = max(0, min(100, before + int(amount)))
    camp.stats["readiness_peak"] = max(camp.stats.get("readiness_peak", 0), camp.readiness)
    if camp.readiness == before:
        return []
    return [{"kind": "readiness", "change": camp.readiness - before,
             "value": camp.readiness, "why": why, "what": what}]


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
    return change(camp, round(amount), "solved", problem.name)


def avoided(camp: "Campaign", name: str) -> list[dict]:
    return change(camp, camp.spec.readiness["avoided"], "avoided", name)


def band(camp: "Campaign") -> dict:
    bands = sorted(camp.spec.readiness["bands"], key=lambda b: b["from"])
    return [b for b in bands if b["from"] <= camp.readiness][-1]


def agm_scale(camp: "Campaign") -> float:
    """How much the product's readiness scales the AGM: above 1 is harder."""
    return float(band(camp)["agm"])
