"""Personalities: how each colleague works and how they take the way you talk.

``content/personalities.yaml`` gives every colleague two or three work-style
traits, the pitch intensity they like, and one small battle quirk. A trait
says how a tone of voice lands (warm, direct, curious or joking) as a trust
change, so being blunt with Mette earns respect while being blunt with Freja
makes her withdraw. The quirk hooks are called from ``relationships.py`` at
the same fixed points as the pairs, and never roll dice, so the battle's
seeded generator is untouched. See docs/personalities.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from .types import ProblemType

if TYPE_CHECKING:
    from .battle import Battle, Colleague
    from .content import Move

QUIRK_EFFECTS = {"power", "risky_only", "below", "settled", "first_move", "from_turn",
                 "against", "misfire", "undercut", "start_morale"}
INTENSITIES = ("low", "medium", "high")


@dataclass(frozen=True)
class Personality:
    id: str
    traits: tuple[str, ...]
    pitch: str
    quirk: dict

    @property
    def labels(self) -> list[str]:
        return [rules()["traits"][t]["label"] for t in self.traits]


@lru_cache(maxsize=1)
def rules() -> dict:
    text = resources.files("org_chart").joinpath("content", "personalities.yaml").read_text("utf-8")
    return yaml.safe_load(text)


@lru_cache(maxsize=1)
def load() -> dict[str, Personality]:
    data = rules()
    out = {cid: Personality(cid, tuple(p["traits"]), p["pitch"], dict(p["quirk"]))
           for cid, p in data["colleagues"].items()}
    validate(out)
    return out


def validate(people: dict[str, Personality]) -> None:
    from .content import load as load_content
    data, known = rules(), load_content().colleagues
    if set(people) != set(known):
        raise ValueError("personalities.yaml must cover every colleague exactly once")
    for t, trait in data["traits"].items():
        if set(trait["tones"]) != set(data["tones"]):
            raise ValueError(f"trait {t}: needs a trust change for every tone")
        if trait["hurt"] not in ("withdraws", "bristles") or trait["pitch"] not in INTENSITIES:
            raise ValueError(f"trait {t}: hurt is withdraws or bristles, pitch low/medium/high")
    for p in people.values():
        if not 2 <= len(p.traits) <= 3 or any(t not in data["traits"] for t in p.traits):
            raise ValueError(f"{p.id}: two or three known traits")
        if p.pitch not in INTENSITIES:
            raise ValueError(f"{p.id}: pitch is one of {INTENSITIES}")
        fx = p.quirk.get("effects", {})
        if not p.quirk.get("name") or not p.quirk.get("text") or set(fx) - QUIRK_EFFECTS:
            raise ValueError(f"{p.id}: a quirk has a name, a text and known effects")
        if not {"power", "misfire", "undercut", "start_morale"} & set(fx):
            raise ValueError(f"{p.id}: a quirk needs power, misfire, undercut or start_morale")
        for t in fx.get("against", []):
            ProblemType(t)


def of(cid: str) -> Personality:
    return load()[cid]


# -- tone ---------------------------------------------------------------------------

def tone_delta(cid: str, tone: str, warm: bool) -> int:
    """The trust change a tone of voice earns with ``cid``. ``warm`` is whether
    they trust the player at least Warm (some jokes only land then)."""
    if tone not in rules()["tones"]:
        raise ValueError(f"unknown tone {tone!r}")
    total = 0
    for t in of(cid).traits:
        v = rules()["traits"][t]["tones"][tone]
        total += int(v["warm_plus"] if warm else v["otherwise"]) if isinstance(v, dict) else int(v)
    return total


def reaction(cid: str, delta: int) -> str:
    """How their face shows it: pleased, calm, or worried / annoyed when it lands badly."""
    if delta >= 3:
        return "pleased"
    if delta > -2:
        return "calm"
    hurts = [rules()["traits"][t]["hurt"] for t in of(cid).traits]
    top = max(("withdraws", "bristles"), key=lambda h: (hurts.count(h), h == hurts[0]))
    return "worried" if top == "withdraws" else "annoyed"  # a tie goes by their first trait


# -- battle quirks (called from relationships.py) -----------------------------------

def _fx(cid: str) -> dict:
    p = load().get(cid)
    return p.quirk.get("effects", {}) if p else {}


def _settled(battle: "Battle", who: "Colleague") -> bool:
    for e in reversed(battle.log):
        if e["kind"] in ("move", "misfire", "swap", "wait"):
            return e["kind"] in ("move", "misfire") and e.get("who") == who.name
    return False


def power(battle: "Battle", who: "Colleague", move: "Move") -> float:
    """The extra a colleague's own quirk puts on one of their moves (0.0 = none)."""
    fx = _fx(who.spec.id)
    if "power" not in fx:
        return 0.0
    checks = (("risky_only", lambda: move.risky), ("below", lambda: who.morale < fx["below"]),
              ("settled", lambda: _settled(battle, who)),
              ("first_move", lambda: sum(who.used.values()) == 1),
              ("from_turn", lambda: battle.turn >= fx["from_turn"]),
              ("against", lambda: battle.problem.type.value in fx["against"]))
    if all(test() for key, test in checks if key in fx):
        return float(fx["power"])
    return 0.0


def factor(battle: "Battle", kind: str) -> float:
    """A multiplier (misfire, undercut) from the colleague on the floor."""
    who = battle.current
    return 1.0 if who.fainted else float(_fx(who.spec.id).get(kind, 1.0))


def start(battle: "Battle") -> list[dict]:
    """Start-of-encounter quirks: someone who starts with more morale."""
    events = []
    for c in battle.squad:
        up = int(_fx(c.spec.id).get("start_morale", 0))
        if up and c.change_morale(up):
            events.append({"kind": "quirk", "who": c.name, "quirk": of(c.spec.id).quirk["name"],
                           "text": f"{c.name}: {of(c.spec.id).quirk['name'].lower()} (+{up} morale)."})
    return events


def card(camp, cid: str) -> dict:
    """``person`` and ``trust`` for a colleague's Team card."""
    from . import trust, trust_effects
    leaving = cid in trust_effects.warned(camp)  # asked for a word about leaving
    return {"person": view(cid), "trust": trust.view(camp).get(cid), "leaving": leaving}


def view(cid: str) -> dict:
    """For Team cards: traits, the quirk and what pitch they like."""
    p = of(cid)
    return {"traits": p.labels, "quirk": {"name": p.quirk["name"], "text": p.quirk["text"]},
            "pitch": p.pitch}
