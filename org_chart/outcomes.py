"""Outcomes: what a task, a workshop or a scene does to the quarter.

Everything that happens between encounters hands its result to ``apply`` as
a list of effect dicts written as data, so small tasks, workshops, the AGM
rehearsal and the desk and presentation scenes all change the quarter the
same way. Each effect returns at least one event with a written line, and
every outcome is recorded in the quarter log for the debrief.

    apply(camp, [{"kind": "xp", "who": "kasper", "amount": 12},
                 {"kind": "lesson", "id": "govern_before_ship"}],
          {"source": "task:kasper_chatbot"})

The kinds are listed in ``EFFECTS`` with the fields each needs; see
docs/training.md. ``ctx`` may carry the session's ``boosts`` (colleague id ->
morale for the next encounter), ``notebook`` ("discipline|type" -> how hard
it lands) and ``values`` (colleague id -> what they care about); without
them the campaign keeps its own in ``camp.training``. Pure and free of dice:
the same effects on the same campaign give the same events. All effects are
checked before any is applied, so a bad list changes nothing.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import product, quarter_log, readiness, stories, trust
from .relationships import names
from .types import CHART, Discipline, ProblemType

if TYPE_CHECKING:
    from .campaign import Campaign

# Every effect kind and the fields it must have.
EFFECTS = {"xp": ("who", "amount"), "morale": ("who", "amount"), "fatigue": ("who", "amount"),
           "readiness": ("amount",), "matchup": ("discipline", "type"), "story": ("who", "step"),
           "fight": ("problem",), "reveal_value": ("who",), "lesson": ("id",),
           "trust": ("who", "amount", "why"), "product": ("quality", "amount")}
# Event kinds this module adds; each carries its written line as ``text``.
KINDS = {"boosted", "dampened", "wearied", "breather", "matchup", "fight_queued", "value_revealed",
         "lesson"} | trust.KINDS
STEPS = ("progress", "done")


@lru_cache(maxsize=1)
def rules() -> dict:
    text = resources.files("org_chart").joinpath("content", "training.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def state(camp: "Campaign") -> dict:
    """The campaign's training state, created on first use (older saves have none)."""
    return camp.training


def _say(kind: str, **fields) -> dict:
    return {"kind": kind, **fields, "text": rules()["lines"][kind].format(**fields)}


def _people(camp: "Campaign", who: str) -> list[str]:
    """Colleague ids an effect reaches: one on the team, or the whole squad."""
    if who == "squad":
        return list(camp.squad)
    return [who] if who in camp.roster else []


def lesson_text(lid: str, given: str = "") -> str:
    """The text of a lesson: from training.yaml, from a task, or carried by the effect."""
    known = rules()["lessons"].get(lid)
    if known:
        return known
    if given:
        return given
    try:
        from .tasks import load_tasks
        task = load_tasks().get(lid)
    except ImportError:
        task = None
    if task:
        return task["teaches"]
    raise ValueError(f"unknown lesson {lid!r}")


# -- checking --------------------------------------------------------------------

def check(camp: "Campaign", effects: list[dict]) -> None:
    """Raise ``ValueError`` if any effect is malformed or names something unknown."""
    limits, c = rules()["outcomes"], camp.spec.content
    for fx in effects:
        kind = fx.get("kind") if isinstance(fx, dict) else None
        if kind not in EFFECTS:
            raise ValueError(f"unknown outcome kind {kind!r}")
        if missing := [f for f in EFFECTS[kind] if f not in fx]:
            raise ValueError(f"{kind}: missing {', '.join(missing)}")
        who = fx.get("who")
        if who is not None and who != "squad" and who not in c.colleagues:
            raise ValueError(f"{kind}: unknown colleague {who!r}")
        if who == "squad" and kind in ("story", "reveal_value"):
            raise ValueError(f"{kind}: needs one colleague, not the squad")
        cap = {"xp": "xp_limit", "readiness": "readiness_limit", "fatigue": "fatigue_limit",
               "morale": "morale_cap", "product": "product_limit"}.get(kind)
        if cap and abs(int(fx["amount"])) > int(limits[cap]):
            raise ValueError(f"{kind}: {fx['amount']} is more than {limits[cap]}")
        if kind == "trust" and abs(int(fx["amount"])) > int(trust.rules()["limit"]):
            raise ValueError(f"trust: {fx['amount']} is more than {trust.rules()['limit']}")
        if kind == "xp" and int(fx["amount"]) < 0:
            raise ValueError("xp: experience is never taken away")
        if kind == "matchup":
            Discipline(fx["discipline"]), ProblemType(fx["type"])
        if kind == "story" and fx["step"] not in STEPS:
            raise ValueError(f"story: step is one of {STEPS}")
        if kind == "fight":
            if fx["problem"] not in c.problems:
                raise ValueError(f"fight: unknown problem {fx['problem']!r}")
            low, high = limits["scale_range"]
            if not low <= float(fx.get("scale", 1)) <= high:
                raise ValueError(f"fight: scale must be between {low} and {high}")
        if kind == "product" and fx["quality"] not in product.QUALITIES:
            raise ValueError(f"product: unknown quality {fx['quality']!r}")
        if kind == "lesson":
            lesson_text(fx["id"], fx.get("text", ""))


# -- applying --------------------------------------------------------------------

def apply(camp: "Campaign", effects: list[dict], ctx: dict | None = None) -> list[dict]:
    """Apply ``effects`` to the campaign; returns the events, each with a line."""
    ctx = ctx or {}
    check(camp, effects)
    if camp.result:
        raise RuntimeError(f"the quarter is over: {camp.result}")
    t = state(camp)
    pools = {k: ctx[k] if k in ctx else t.setdefault(k, {}) for k in ("boosts", "notebook", "values")}
    events: list[dict] = []
    for fx in effects:
        events += HANDLERS[fx["kind"]](camp, fx, pools, ctx)
    quarter_log.outcome(camp, ctx.get("source", ""), [fx["kind"] for fx in effects])
    return events


def _xp(camp, fx, pools, ctx) -> list[dict]:
    out = []
    for cid in _people(camp, fx["who"]):
        out += camp._gain_xp(cid, int(fx["amount"]))
    return out


def _morale(camp, fx, pools, ctx) -> list[dict]:
    cap, amount = int(rules()["outcomes"]["morale_cap"]), int(fx["amount"])
    who = _people(camp, fx["who"])
    for cid in who:
        pools["boosts"][cid] = max(-cap, min(cap, pools["boosts"].get(cid, 0) + amount))
    if not who or not amount:
        return []
    kind = "boosted" if amount > 0 else "dampened"
    return [_say(kind, who=names([camp._name(c) for c in who]), amount=amount)]


def _fatigue(camp, fx, pools, ctx) -> list[dict]:
    top, amount = int(camp.spec.fatigue["max"]), int(fx["amount"])
    moved = []
    for cid in _people(camp, fx["who"]):
        before = int(camp.fatigue.get(cid, 0))
        camp.fatigue[cid] = max(0, min(top, before + amount))
        if camp.fatigue[cid] != before:
            moved.append(camp._name(cid))
    camp.stats["peak"] = max([camp.stats.get("peak", 0), *camp.fatigue.values()])
    if not moved:
        return []
    return [_say("wearied" if amount > 0 else "breather", who=names(moved), amount=amount)]


def _readiness(camp, fx, pools, ctx) -> list[dict]:
    why = fx.get("why") or ctx.get("title") or "a call made between encounters"
    return readiness.change(camp, int(fx["amount"]), "task", why)


def _product(camp, fx, pools, ctx) -> list[dict]:
    """One product quality (product.py); without a brief, a fifth of it on readiness."""
    why = fx.get("why") or ctx.get("title") or "a call made between encounters"
    return readiness.change(camp, 0, "task", why, amounts={fx["quality"]: int(fx["amount"])})


def _matchup(camp, fx, pools, ctx) -> list[dict]:
    d, t = Discipline(fx["discipline"]), ProblemType(fx["type"])
    value = CHART[d][t]
    if "effectiveness" in fx and float(fx["effectiveness"]) != value:
        return []  # only true facts go in the notebook
    pools["notebook"][f"{d.value}|{t.value}"] = value
    word = rules()["matchup_words"][str(value)]
    return [_say("matchup", discipline=d.label, type=t.label, word=word)]


def _story(camp, fx, pools, ctx) -> list[dict]:
    cid = fx["who"]
    story = stories.load_stories().get(cid)
    if cid not in camp.roster or not story or stories.stage(camp, cid) == "done":
        return []
    st = camp.stories.setdefault(cid, {"stage": "active", "run": 0})
    if fx["step"] == "done":
        return stories._complete(camp, cid, story)
    if st["stage"] != "active":
        return []
    st["stage"] = "progress"
    return [{"kind": "story_progress", "who": camp._name(cid), "text": story.beats["progress"]}]


def _fight(camp, fx, pools, ctx) -> list[dict]:
    problem = camp.spec.content.problems[fx["problem"]]
    state(camp)["queued"] = {"problem": problem.id, "scale": float(fx.get("scale", 1)),
                             "source": ctx.get("source", "")}
    return [_say("fight_queued", problem=problem.name)]


def _value(camp, fx, pools, ctx) -> list[dict]:
    spec = camp.spec.content.colleagues[fx["who"]]
    pools["values"][spec.id] = spec.values
    return [_say("value_revealed", who=spec.name, value=spec.values)]


def _lesson(camp, fx, pools, ctx) -> list[dict]:
    text = lesson_text(fx["id"], fx.get("text", ""))
    book = quarter_log.log(camp).setdefault("lessons", [])
    if any(x["id"] == fx["id"] for x in book):
        return []  # each lesson is learned once
    book.append({"id": fx["id"], "week": camp.week, "text": text, "source": ctx.get("source", "")})
    return [_say("lesson", text=text)]


def _trust(camp, fx, pools, ctx) -> list[dict]:
    who = list(camp.squad) if fx["who"] == "squad" else [fx["who"]]
    return [e for cid in who for e in trust.change(camp, cid, int(fx["amount"]), fx["why"])]


HANDLERS = {"xp": _xp, "morale": _morale, "fatigue": _fatigue, "readiness": _readiness,
            "matchup": _matchup, "story": _story, "fight": _fight, "reveal_value": _value,
            "lesson": _lesson, "trust": _trust, "product": _product}


# -- a queued fight ---------------------------------------------------------------

def queued(camp: "Campaign") -> dict | None:
    return state(camp).get("queued")


def start_queued(camp: "Campaign"):
    """Start the fight an outcome queued: a real encounter at its own strength.
    Hand it back with ``finish_encounter`` like any other."""
    q = queued(camp)
    if not q:
        raise ValueError("no fight is waiting")
    camp._check_open()
    battle = camp._begin({"mode": "problem", "id": q["problem"], "scale": q["scale"]}, [q["problem"]])
    state(camp)["queued"] = None
    return battle


def debrief(camp: "Campaign") -> list[str]:
    """A closing line for the lessons picked up between encounters."""
    book = quarter_log.log(camp).get("lessons", [])
    if not book:
        return []
    return [f"Between encounters the team picked up {len(book)} lesson"
            f"{'' if len(book) == 1 else 's'}. The last one: {book[-1]['text']}"]
