"""The debrief's words: the sentence bank and reflection questions in
``content/debrief.yaml``, and how a sentence is chosen by thresholds."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import yaml

TIMES = {1: "once", 2: "twice"}


@lru_cache(maxsize=1)
def words() -> dict:
    text = resources.files("org_chart").joinpath("content/debrief.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def times(n: int) -> str:
    return TIMES.get(n, f"{n} times")


def type_word(type_id: str) -> str:
    return words()["type_words"][type_id]


def matches(when: dict | None, metrics: dict) -> bool:
    """True if every condition holds: {metric: {min, max}} or {metric: value}."""
    for key, rule in (when or {}).items():
        value = metrics.get(key)
        if isinstance(rule, dict):
            if value is None:
                return False
            if "min" in rule and value < rule["min"]:
                return False
            if "max" in rule and value > rule["max"]:
                return False
        elif value != rule:
            return False
    return True


def choose(panel: dict, metrics: dict) -> str:
    """The first sentence of a panel whose conditions match, filled in."""
    for rule in panel["sentences"]:
        if matches(rule.get("when"), metrics):
            return rule["text"].format(**metrics)
    raise ValueError("a panel needs a last sentence with no conditions")


def questions(metrics: dict[str, dict], limit: int = 3) -> list[str]:
    """Up to ``limit`` reflection questions that fit the quarter, in bank order."""
    out = []
    for q in words()["questions"]:
        when = q.get("when")
        if when:
            rule = {k: when[k] for k in ("min", "max") if k in when}
            if not matches({when["metric"]: rule}, metrics.get(when["panel"], {})):
                continue
        out.append(q["text"])
        if len(out) == limit:
            break
    return out

