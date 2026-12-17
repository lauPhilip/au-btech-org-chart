"""Small tasks: short work dilemmas between encounters.

A colleague comes over with a question, or the player sits at a desk PC and
finds an email, a spreadsheet, a chat, a diff or a schedule waiting. Each
task has two or three choices; each choice has a reply and effects that go
through the outcomes contract (``outcomes.py``), so a task can give
experience, morale, tiredness, readiness, a notebook cell, a step in a
story, a lesson, or a fight that comes to a head. The colleague the task is
about gains experience, more for a good choice, and every task records the
line it teaches. A task may have an "ask" choice that appears only when
someone of a given discipline is in the room or the squad ("ask Mette first").

The tasks are in ``content/tasks_*.yaml``. Picking one is seeded and never
repeats a task until the others that fit have been seen. Pure and free of
I/O beyond reading its YAML; the session moves the office clock.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources
from types import SimpleNamespace
from typing import TYPE_CHECKING

import yaml

from . import outcomes, trust
from .types import Discipline

if TYPE_CHECKING:
    from .campaign import Campaign

# What each desk screen needs; "none" is a conversation in the dialogue panel.
SCREENS = {"none": (), "inbox": ("from", "subject", "body"),
           "sheet": ("title", "columns", "rows", "suspicious"), "chat": ("channel", "messages"),
           "code": ("file", "diff"), "board": ("jobs", "slots")}
FIELDS = {"who", "where", "screen", "title", "hook", "setup", "choices", "teaches", "ask"}


def rules() -> dict:
    return outcomes.rules()["tasks"]


@lru_cache(maxsize=1)
def load_tasks() -> dict[str, dict]:
    """Every task by id, from all ``tasks_*.yaml`` files, checked."""
    from .campaign_content import load_campaign
    out: dict[str, dict] = {}
    folder = resources.files("org_chart").joinpath("content")
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("tasks_") and entry.name.endswith(".yaml"):
            for tid, task in yaml.safe_load(entry.read_text("utf-8"))["tasks"].items():
                if tid in out:
                    raise ValueError(f"task {tid} is written twice")
                out[tid] = task
    spec = load_campaign()
    for tid, task in out.items():
        validate(tid, task, spec)
    return out


def validate(tid: str, t: dict, spec) -> None:
    """Raise ``ValueError`` if a task is incomplete or names something unknown."""
    where = f"task {tid}"
    screen = t.get("screen")
    if screen not in SCREENS:
        raise ValueError(f"{where}: screen is one of {sorted(SCREENS)}")
    if bad := set(t) - FIELDS - {screen}:
        raise ValueError(f"{where}: unknown fields {sorted(bad)}")
    if t.get("who") not in spec.content.colleagues:
        raise ValueError(f"{where}: unknown colleague {t.get('who')!r}")
    if t.get("where") != "any" and t.get("where") not in spec.rooms:
        raise ValueError(f"{where}: unknown room {t.get('where')!r}")
    if not all(t.get(k) for k in ("title", "hook", "setup", "teaches")):
        raise ValueError(f"{where}: needs a title, a hook, setup lines and what it teaches")
    if screen != "none" and not all(k in (t.get(screen) or {}) for k in SCREENS[screen]):
        raise ValueError(f"{where}: the {screen} screen needs {SCREENS[screen]}")
    choices = t.get("choices") or []
    if not 2 <= len(choices) <= 3 or len({c["id"] for c in choices}) != len(choices):
        raise ValueError(f"{where}: needs two or three choices with different ids")
    camp = SimpleNamespace(spec=spec)
    for c in choices + ([t["ask"]] if t.get("ask") else []):
        if not c.get("text") or not c.get("reply"):
            raise ValueError(f"{where}: every choice needs a text and a reply")
        outcomes.check(camp, c.get("effects") or [])
    if t.get("ask"):
        Discipline(t["ask"]["discipline"])
    if not any(c.get("good") for c in choices):
        raise ValueError(f"{where}: at least one choice should be the thoughtful one")


# -- picking -----------------------------------------------------------------------

def seen(camp: "Campaign") -> list[str]:
    return outcomes.state(camp).setdefault("seen", [])


def available(camp: "Campaign", room: str, who: str | None = None,
              screens: tuple[str, ...] | None = None) -> list[str]:
    """Tasks that fit this room, optionally for one colleague or some screens."""
    out = []
    for tid, t in load_tasks().items():
        if t["where"] not in ("any", room) or (who and t["who"] != who):
            continue
        if screens is not None and t["screen"] not in screens:
            continue
        out.append(tid)
    return out


def pick(camp: "Campaign", ids: list[str], salt: str = "") -> str | None:
    """A seeded pick among ``ids``, never one seen more often than another."""
    if not ids:
        return None
    count = {tid: seen(camp).count(tid) for tid in ids}
    least = sorted(tid for tid in ids if count[tid] == min(count.values()))
    rng = random.Random(f"{camp.seed}:task:{salt}:{len(seen(camp))}")
    return rng.choice(least)


def helper(camp: "Campaign", task: dict, present) -> str | None:
    """Who answers a task's "ask" choice: a team member of its discipline who
    is in the room or the squad, other than the colleague who asked."""
    ask = task.get("ask")
    if not ask:
        return None
    near = [c for c in dict.fromkeys([*present, *camp.squad])
            if c in camp.roster and c != task["who"]]
    return next((c for c in near
                 if camp.spec.content.colleagues[c].discipline.value == ask["discipline"]), None)


# -- doing a task -------------------------------------------------------------------

def _capped(camp: "Campaign", effects: list[dict]) -> list[dict]:
    """Tasks are small: what they add to readiness is capped each week (a setback
    is never capped). Keeps the product's readiness about encounters."""
    used = outcomes.state(camp).setdefault("task_readiness", {})
    left = int(rules()["readiness_per_week"]) - used.get(str(camp.week), 0)
    out = []
    for fx in effects:
        if fx["kind"] == "readiness" and fx["amount"] > 0:
            fx = {**fx, "amount": max(0, min(left, int(fx["amount"])))}
            left -= fx["amount"]
            used[str(camp.week)] = used.get(str(camp.week), 0) + fx["amount"]
            if not fx["amount"]:
                continue
        out.append(fx)
    return out


def _fill(camp: "Campaign", text: str, task: dict, hid: str | None) -> str:
    return text.format(who=camp._name(task["who"]), helper=camp._name(hid) if hid else "")


def start(camp: "Campaign", tid: str, present=()) -> dict:
    """Open a task: what the panel or desk screen shows. Nothing changes yet."""
    if tid not in load_tasks():
        raise ValueError(f"unknown task {tid!r}")
    if camp.result or camp.talk or camp.pending:
        raise ValueError("finish what you are doing first")
    t = load_tasks()[tid]
    hid = helper(camp, t, present)
    outcomes.state(camp)["task"] = {"id": tid, "helper": hid}
    spec = camp.spec.content.colleagues[t["who"]]
    choices = [{"id": c["id"], "text": _fill(camp, c["text"], t, hid)} for c in t["choices"]]
    if hid:
        choices.insert(0, {"id": "ask", "text": _fill(camp, t["ask"]["text"], t, hid)})
    return {"id": tid, "who": t["who"], "name": spec.name, "role": spec.role,
            "portrait": spec.portrait, "discipline": spec.discipline.value,
            "title": t["title"], "hook": _fill(camp, t["hook"], t, hid),
            "setup": [_fill(camp, line, t, hid) for line in t["setup"]],
            "screen": t["screen"], "content": t.get(t["screen"]), "choices": choices,
            "helper": camp._name(hid) if hid else None}


def choose(camp: "Campaign", tid: str, choice: str, ctx: dict | None = None) -> tuple[list[dict], dict]:
    """Make a choice in the open task. Returns (events, result) where the
    result has the reply, what the task teaches and whether it was the good one."""
    active = outcomes.state(camp).get("task") or {}
    if active.get("id") != tid:
        raise ValueError("that task is not open")
    t, hid = load_tasks()[tid], active.get("helper")
    c = t["ask"] if choice == "ask" and hid else next((x for x in t["choices"] if x["id"] == choice), None)
    if c is None:
        raise ValueError(f"unknown choice {choice!r}")
    good = choice == "ask" or bool(c.get("good"))
    effects = _capped(camp, list(c.get("effects") or []))
    if t["who"] in camp.roster:
        effects.append({"kind": "xp", "who": t["who"], "amount": rules()["xp_good" if good else "xp"]})
    if good:  # a promise kept: they trust you a little more (trust_effects.py)
        effects.append({"kind": "trust", "who": t["who"], "amount": int(trust.rules()["effects"]["task_good"]),
                        "why": "you made a good call on their task"})
    effects.append({"kind": "lesson", "id": tid})
    events = outcomes.apply(camp, effects, {**(ctx or {}), "source": f"task:{tid}", "title": t["title"]})
    outcomes.state(camp)["task"] = None
    seen(camp).append(tid)
    return events, {"id": tid, "choice": choice, "good": good, "reply": _fill(camp, c["reply"], t, hid),
                    "teaches": t["teaches"]}
