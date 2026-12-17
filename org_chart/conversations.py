"""Short branching conversations: two or three exchanges at a moment that matters.

Each conversation lives in ``content/conversations_*.yaml``. It belongs to one
team member, is offered when any of its ``when`` conditions holds (a memory
condition from dialogue_memory.py, a mood or a trust band), and happens at
most once a quarter. The player opens it with a toned line, the colleague
answers, and every choice is said in a tone: it moves trust by the
colleague's personality, and a choice that ends the conversation applies its
effects through ``outcomes.apply``, so a talk can change trust, a story, the
notebook, readiness or let a fight come to a head. The state lives in
``camp.training["convos"]`` and travels with the save. See docs/conversations.md.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import outcomes, personalities, trust

if TYPE_CHECKING:
    from .campaign import Campaign

MOODS = ("focused", "chatty", "busy", "stressed")


@lru_cache(maxsize=1)
def load() -> dict:
    out: dict = {}
    folder = resources.files("org_chart").joinpath("content")
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        if path.name.startswith("conversations_") and path.name.endswith(".yaml"):
            part = yaml.safe_load(path.read_text("utf-8")) or {}
            if set(part) & set(out):
                raise ValueError(f"{path.name}: {sorted(set(part) & set(out))} twice")
            out.update(part)
    validate(out)
    return out


def known_conditions() -> set[str]:
    from .dialogue_content import load_dialogue
    from .dialogue_memory import conditions
    events = load_dialogue().office["events"]
    return conditions(events) | {f"mood_{m}" for m in MOODS} | {"notice_warning"}


def validate(convos: dict) -> None:
    tones, known = personalities.rules()["tones"], known_conditions()
    for cid, c in convos.items():
        if c["who"] not in personalities.load() and c["who"] != "any":
            raise ValueError(f"{cid}: unknown colleague {c['who']!r}")
        if not c["when"] or set(c["when"]) - known:
            raise ValueError(f"{cid}: unknown conditions {sorted(set(c['when']) - known)}")
        if c["open"]["tone"] not in tones or c["start"] not in c["nodes"]:
            raise ValueError(f"{cid}: needs an opening tone and a start node")
        reached = {c["start"]}
        for name, node in c["nodes"].items():
            if not node.get("say") or not node.get("choices"):
                raise ValueError(f"{cid}.{name}: a node says something and offers choices")
            for ch in node["choices"]:
                if ch["tone"] not in tones or ("to" in ch) == ("reply" in ch):
                    raise ValueError(f"{cid}.{name}: a choice has a tone and either to or reply")
                if "to" in ch and ch["to"] not in c["nodes"]:
                    raise ValueError(f"{cid}.{name}: no node {ch['to']!r}")
                reached.add(ch.get("to", name))
        if reached != set(c["nodes"]):
            raise ValueError(f"{cid}: nodes nobody reaches {sorted(set(c['nodes']) - reached)}")


def state(camp: "Campaign") -> dict:
    """The conversation state in ``camp.training`` (older saves have none)."""
    return outcomes.state(camp).setdefault("convos", {"done": [], "now": None})


def available(camp: "Campaign", cid: str, held: set[str], mood: str) -> str | None:
    """The conversation ``cid`` would start now, or None. ``held`` is what
    dialogue_memory.py says holds for them; ``mood`` their mood."""
    if cid not in camp.roster or camp.result or camp.talk or camp.pending:
        return None
    now = held | {f"mood_{mood}"}
    done = state(camp)["done"]
    for key, c in load().items():
        if c["who"] in (cid, "any") and _done_key(key, cid) not in done and now & set(c["when"]):
            return key
    return None


def _done_key(key: str, cid: str) -> str:
    """A conversation written for anyone can happen once with each colleague."""
    return f"{key}@{cid}" if load()[key]["who"] == "any" else key


def _labels() -> dict:
    return personalities.rules()["tone_labels"]


def node_view(camp: "Campaign", key: str, node: str) -> dict:
    c, labels = load()[key], _labels()
    n = c["nodes"][node]
    who = (state(camp)["now"] or {}).get("who") or c["who"]
    return {"id": key, "who": who, "node": node, "say": list(n["say"]),
            "choices": [{"index": i, "text": ch["text"], "tone": ch["tone"], "tone_label": labels[ch["tone"]]}
                        for i, ch in enumerate(n["choices"])]}


def opener(key: str, who: str = "") -> dict:
    """The option that starts it, for the dialogue panel."""
    c = load()[key]
    return {"id": f"convo:{key}" + (f"@{who}" if c["who"] == "any" else ""), "text": c["open"]["text"], "tone": c["open"]["tone"],
            "tone_label": _labels()[c["open"]["tone"]], "topic": "convo"}


def start(camp: "Campaign", key: str, who: str | None = None) -> dict:
    """Begin conversation ``key`` (with ``who`` for one written for anyone):
    the colleague's first lines and choices."""
    if key not in load():
        raise ValueError(f"no conversation called {key!r}")
    c = load()[key]
    cid = who if c["who"] == "any" else c["who"]
    if _done_key(key, cid) in state(camp)["done"]:
        raise ValueError("you have had that conversation this quarter")
    if cid not in camp.roster:
        raise ValueError("they are not on the team")
    state(camp)["now"] = {"id": key, "node": c["start"], "who": cid}
    out = node_view(camp, key, c["start"])
    out["reaction"] = personalities.reaction(cid, _delta(camp, cid, c["open"]["tone"]))
    return out


def _delta(camp, cid: str, tone: str) -> int:
    return personalities.tone_delta(cid, tone, trust.at_least(camp, cid, "warm"))


def pick(camp: "Campaign", index: int, ctx: dict | None = None) -> dict:
    """Make choice ``index`` in the conversation going on. Returns the next node,
    or ``{"end": True, "reply": [...]}`` with the events of its effects."""
    now = state(camp)["now"]
    if not now:
        raise ValueError("there is no conversation going on")
    c = load()[now["id"]]
    choices = c["nodes"][now["node"]]["choices"]
    if not 0 <= int(index) < len(choices):
        raise ValueError("there is no such choice")
    ch, cid = choices[int(index)], now.get("who") or c["who"]
    delta = _delta(camp, cid, ch["tone"])
    effects = [{**e, "who": cid} if e.get("who") == "self" else e for e in ch.get("effects") or []]
    from .dialogue_tone import load as tone_lines
    why = tone_lines()["player"]["why"]["up" if delta > 0 else "down"][ch["tone"]]
    tone_fx = [{"kind": "trust", "who": cid, "amount": delta, "why": why}] if delta else []
    if "to" in ch:
        events = outcomes.apply(camp, tone_fx, {**(ctx or {}), "source": f"convo:{now['id']}"}) if tone_fx else []
        now["node"] = ch["to"]
        out = node_view(camp, now["id"], ch["to"])
        return {**out, "said": ch["text"], "events": events, "reaction": personalities.reaction(cid, delta),
                "end": False}
    mine = sum(int(e["amount"]) for e in effects if e["kind"] == "trust" and e.get("who") == cid)
    events = outcomes.apply(camp, tone_fx + effects, {**(ctx or {}), "source": f"convo:{now['id']}"})
    key = now["id"]
    state(camp)["done"].append(_done_key(key, cid))
    state(camp)["now"] = None
    return {"id": key, "who": cid, "said": ch["text"], "reply": list(ch["reply"]),
            "events": events, "reaction": personalities.reaction(cid, delta + mine), "end": True}


def abandon(camp: "Campaign") -> None:
    """Walk away in the middle: it counts as had, and nothing else changes."""
    now = state(camp)["now"]
    if now:
        state(camp)["done"].append(_done_key(now["id"], now.get("who") or load()[now["id"]]["who"]))
        state(camp)["now"] = None
