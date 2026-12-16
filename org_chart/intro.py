"""The guided first encounter: its script and its practice round.

The script and the numbers are in ``content/intro.yaml``. This module only
picks the right line for the player's starter and builds the practice
round: the guide (and the starter, if that is someone else) against a
softened version of the intro's problem. The practice round is an ordinary
``Battle`` that the campaign never sees, so it spends no weeks, moves no
readiness and tires nobody. Like the rest of the engine it is pure and seeded.
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from importlib import resources

import yaml

from .battle import Battle
from .content import Content
from .types import CHART


@lru_cache(maxsize=1)
def load_intro() -> dict:
    text = resources.files("org_chart").joinpath("content", "intro.yaml").read_text("utf-8")
    raw = yaml.safe_load(text)
    for key in ("guide", "room", "problem", "level", "scale", "attack_scale", "seed", "steps"):
        if key not in raw:
            raise ValueError(f"intro.yaml is missing {key!r}")
    for sid, step in raw["steps"].items():
        if not step.get("text"):
            raise ValueError(f"intro step {sid!r} has no text")
    return raw


def script(content: Content, starter: str, weeks: int, lost: bool = False) -> dict:
    """Every step's line for a player who started with ``starter``."""
    raw = load_intro()
    guide = content.colleagues[raw["guide"]]
    slots = {"guide": guide.name, "starter": content.colleagues[starter].name, "weeks": weeks}
    steps = {}
    for sid, step in raw["steps"].items():
        text = step["text"]
        if starter == raw["guide"] and step.get("self"):
            text = step["self"]
        if lost and step.get("lost"):
            text = step["lost"]
        steps[sid] = text.format(**slots)
    return {"guide": {"id": guide.id, "name": guide.name, "portrait": guide.portrait,
                      "role": guide.role, "discipline": guide.discipline.value},
            "room": raw["room"], "problem": raw["problem"], "steps": steps}


def squad(starter: str) -> list[tuple[str, int]]:
    """The guide first, so the strong matchup is on the floor, then the starter."""
    raw = load_intro()
    out = [(raw["guide"], int(raw["level"]))]
    if starter != raw["guide"]:
        out.append((starter, int(raw["level"])))
    return out


def practice(content: Content, starter: str) -> Battle:
    """The practice round: softened scepticism and softened attacks."""
    raw = load_intro()
    battle = Battle.start(content, squad(starter), raw["problem"], seed=int(raw["seed"]),
                          scale=float(raw["scale"]))
    soft = float(raw["attack_scale"])
    problem = battle.phases[0]
    attacks = tuple(replace(a, power=max(1, round(a.power * soft))) for a in problem.attacks)
    battle.phases[0] = replace(problem, attacks=attacks)
    return battle


def taught(content: Content) -> dict:
    """The type-chart cell the guide explains before the first move, as the
    notebook writes it: {"discipline|type": effectiveness}."""
    raw = load_intro()
    d = content.colleagues[raw["guide"]].discipline
    t = content.problems[raw["problem"]].type
    return {f"{d.value}|{t.value}": CHART[d][t]}
