"""Recruiting in your own words: pitch lines instead of value labels.

``content/pitches.yaml`` has a line for every discipline, value and
intensity. When the player sits down to win someone over, ``options`` offers
four lines, one per value, each at an intensity drawn on a seeded stream, in
a shuffled order. A pitch id is ``<value>:<intensity>`` (``growth:medium``),
and ``recruit.py`` still decides on the value, so its rules and tests hold:
the right value wins, unless the intensity is two steps from what the
colleague's personality likes (personalities.yaml), when it misses with a
line of its own. Pure; the draw never touches the campaign's generator.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources

import yaml

from . import personalities
from .campaign_content import VALUES

LEVELS = ("low", "medium", "high")


@lru_cache(maxsize=1)
def rules() -> dict:
    text = resources.files("org_chart").joinpath("content", "pitches.yaml").read_text("utf-8")
    data = yaml.safe_load(text)
    from .types import Discipline
    for d in Discipline:
        for v in VALUES:
            if set(data["pitches"][d.value][v]) != set(LEVELS):
                raise ValueError(f"pitches: {d.value}.{v} needs a low, medium and high line")
    return data


def parse(pitch: str) -> tuple[str, str | None]:
    """('growth', 'medium') from 'growth:medium'; a bare value has no intensity."""
    value, _, level = str(pitch).partition(":")
    if value not in VALUES or (level and level not in LEVELS):
        raise ValueError(f"pitch one of {VALUES}, optionally with :low, :medium or :high")
    return value, level or None


def distance(cid: str, level: str | None) -> int:
    """How many steps a pitch's intensity is from what ``cid`` likes (0 to 2)."""
    if level is None:
        return 0
    return abs(LEVELS.index(level) - LEVELS.index(personalities.of(cid).pitch))


def text(camp, cid: str, value: str, level: str) -> str:
    spec = camp.spec.content.colleagues[cid]
    line = rules()["pitches"][spec.discipline.value][value][level]
    return line.format(name=spec.name)


def options(camp, cid: str, tried=()) -> list[dict]:
    """Four pitch lines, one per value, shuffled. A value already tried and
    wrong stays greyed out; a value that missed only on intensity comes back
    at another intensity."""
    talk = camp.talk or {}
    rng = random.Random(f"{camp.seed}:pitch:{cid}:{camp.week}:{talk.get('misses', 0)}")
    labels, true = rules()["intensities"], camp.spec.content.colleagues[cid].values
    tried_values = {parse(t)[0] for t in tried}
    out = []
    for value in VALUES:
        used = {parse(t)[1] for t in tried if parse(t)[0] == value}
        levels = [lv for lv in LEVELS if lv not in used] or list(LEVELS)
        level = rng.choice(levels)
        wrong = value in tried_values and value != true
        out.append({"id": f"{value}:{level}", "value": value, "intensity": level,
                    "label": labels[level], "text": text(camp, cid, value, level), "disabled": wrong})
    rng.shuffle(out)
    return out
