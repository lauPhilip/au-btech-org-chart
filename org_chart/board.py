"""The board at the AGM: an opening line and a line before each round.

The AGM is an ordinary multi-phase battle; the board's lines come from
``content/board.yaml`` and remember the quarter (what the player walked away
from and when, what they beat, what they never met, readiness, the lessons
picked up and, once a brief is picked, the product's qualities). ``opening``
is added to the AGM's opening events by the campaign; ``turn`` adds a line
after a round is solved, before the next one, to a turn the browser bridge
returns. Lines are ``agm_comment`` events with
their written line as ``text``; the pick is seeded and never touches the
battle's generator.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import product, product_debrief, quarter_log
from .types import ProblemType

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign


@lru_cache(maxsize=1)
def lines() -> dict:
    return yaml.safe_load(resources.files("org_chart").joinpath("content", "board.yaml").read_text("utf-8"))


def _say(rng: random.Random, pool: list[str], n: int, **values) -> dict:
    text = rng.choice(pool).format(**values)
    return {"kind": "agm_comment", "round": n, "text": text[:1].upper() + text[1:]}


def opening(camp: "Campaign", battle: "Battle") -> list[dict]:
    """How the board opens: readiness, and a lesson the team picked up."""
    rng, data = random.Random(f"{camp.seed}:board:open"), lines()["opening"]
    ready = camp.readiness
    band = "ready_low" if ready < 40 else "ready_high" if ready >= 75 else "ready_mid"
    out = [_say(rng, data[band], 0, ready=ready, rest=100 - ready)]
    if product.active(camp):  # the product card on the table, and a valued quality that is weak
        words = product_debrief.words(camp)
        out.append(_say(rng, data["product"], 0, **words))
        if product.weak_spots(camp):
            out.append(_say(rng, data["weak"], 0, **words))
    learned = quarter_log.log(camp).get("lessons", [])
    if learned:
        out.append(_say(rng, data["lessons"], 0, lesson=learned[-1]["text"]))
    return out + [round_line(camp, battle, 0)]


def round_line(camp: "Campaign", battle: "Battle", n: int) -> dict:
    """The line before round ``n``: dodged, beaten or never met."""
    rng, data = random.Random(f"{camp.seed}:board:{n}"), lines()["rounds"]
    t = battle.phases[n].type
    book = quarter_log.log(camp)
    dodged = [a["week"] for a in book["avoided"] if a["type"] == t.value and not a.get("solved")]
    won = [h for h in book["encounters"] if t.value in h.get("types", ()) and h["result"] == "won"]
    word = ProblemType(t).label
    if dodged and not won:
        return _say(rng, data["dodged"], n, type=word, week=dodged[0] + 1)
    if won:
        return _say(rng, data["beaten"], n, type=word, week=won[0]["week"])
    return _say(rng, data["unmet"], n, type=word)


def turn(camp: "Campaign", mode: dict | None, battle: "Battle", out: dict) -> dict:
    """Add the board's lines to a turn of the AGM that moved to a new round."""
    if not mode or mode.get("mode") != "agm" or out.get("error"):
        return out
    events, said = [], []
    for e, text in zip(out["events"], out["lines"]):
        events.append(e)
        said.append(text)
        if e["kind"] == "phase":
            n = battle.phase
            rng = random.Random(f"{camp.seed}:board:after:{n}")
            for x in (_say(rng, lines()["rounds"]["after"], n), round_line(camp, battle, n)):
                events.append(x)
                said.append(x["text"])
    return {**out, "events": events, "lines": said}
