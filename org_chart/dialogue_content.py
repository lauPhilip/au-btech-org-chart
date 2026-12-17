"""Load the dialogue and office-event files and check them against the game.

The lines live in ``content/dialogue_*.yaml`` and ``content/office_events.yaml``;
the colleagues' own lines are split over ``dialogue_colleagues*.yaml``.
This module reads them once, checks that every colleague, problem, room, slot
and mood they name exists, and that every template only uses known slots, so
a line can never show a stray ``{brace}`` in the game.
"""

from __future__ import annotations

import string
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources

import yaml

from .campaign_content import VALUES
from .content import Content, load
from .routines import Site, load_site
from .types import Discipline

# Every slot a template may use. dialogue_scene.fill() always provides all of them.
SLOTS = {"me", "other", "room", "where", "problem", "head", "weeks", "day", "slot",
         "who", "discipline", "a", "b"}
AUDIENCES = {"team", "outsider", "anyone", "character", "challenge", "everyone"}


@dataclass(frozen=True)
class Dialogue:
    colleagues: dict
    shared: dict
    relations: dict
    world: dict
    office: dict
    memory: dict = field(default_factory=lambda: {"anyone": {}})  # dialogue_memory.yaml

    @property
    def words(self) -> dict:
        return self.shared["words"]

    def pairs_of(self, cid: str) -> dict:
        """Partner id -> pair entry for every relationship ``cid`` is in."""
        out = {}
        for key, pair in self.relations["pairs"].items():
            a, b = key.split("+")
            if cid in (a, b):
                out[b if cid == a else a] = pair
        return out

    def pair(self, a: str, b: str) -> dict | None:
        pairs = self.relations["pairs"]
        return pairs.get(f"{a}+{b}") or pairs.get(f"{b}+{a}")


def _read(name: str) -> dict:
    path = resources.files("org_chart").joinpath("content", name)
    return yaml.safe_load(path.read_text("utf-8"))


def _read_all(prefix: str) -> dict:
    """Merge every ``<prefix>*.yaml`` file; a key may only appear in one of them."""
    out: dict = {}
    folder = resources.files("org_chart").joinpath("content")
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        if path.name.startswith(prefix) and path.name.endswith(".yaml"):
            part = yaml.safe_load(path.read_text("utf-8")) or {}
            _need(not set(part) & set(out), f"{path.name}: {sorted(set(part) & set(out))} twice")
            out.update(part)
    return out


@lru_cache(maxsize=1)
def load_dialogue() -> Dialogue:
    data = Dialogue(colleagues=_read_all("dialogue_colleagues"),
                    shared=_read("dialogue_shared.yaml"),
                    relations=_read("dialogue_relations.yaml"),
                    world=_read("dialogue_world.yaml"),
                    office=_read("office_events.yaml"),
                    memory=_read("dialogue_memory.yaml"))
    validate(data, load(), load_site())
    return data


# -- checks ----------------------------------------------------------------------

def texts(node) -> list[str]:
    """Every string inside a nested YAML value."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [t for v in node.values() for t in texts(v)]
    if isinstance(node, list):
        return [t for v in node for t in texts(v)]
    return []


def exchanges(d: Dialogue) -> list[list]:
    """The two-line exchanges written as plain [first line, reply] lists."""
    r = d.relations
    out = list(r["care"]) + list(r["generic"])
    out += [x for pool in r["rooms"].values() for x in pool]
    out += [x for ev in d.office["events"].values() for x in ev.get("overheard", ())]
    return out


def _slots(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _needs(node) -> set[str]:
    """Every condition named by a ``{text, needs}`` line inside a YAML value."""
    if isinstance(node, dict):
        return set(node.get("needs", ())) | {n for v in node.values() for n in _needs(v)}
    if isinstance(node, list):
        return {n for v in node for n in _needs(v)}
    return set()


def _remember(d: Dialogue, content: Content) -> None:
    """Lines that remember may only name conditions dialogue_memory.py knows."""
    from .dialogue_memory import conditions
    known = conditions(d.office["events"])
    pools = [d.memory["anyone"]] + [c.get("remember", {}) for c in d.colleagues.values()]
    for pool in pools:
        _need(set(pool) <= known, f"remember: unknown conditions {sorted(set(pool) - known)}")
    every = _needs([d.colleagues, d.shared, d.relations, d.world, d.memory])
    _need(every <= known, f"needs: unknown conditions {sorted(every - known)}")
    w = d.world
    for group in ("heads_won_over", "heads_again"):
        _need(set(w[group]) == set(content.heads), f"world: {group} for every head")


def validate(d: Dialogue, content: Content, site: Site) -> None:
    """Raise ``ValueError`` if a dialogue file names something that does not exist."""
    moods, rooms = set(site.moods), set(site.rooms)
    _need(set(d.colleagues) == set(content.colleagues), "dialogue: every colleague")
    for cid, lines in d.colleagues.items():
        for situation in ("greet", "approach", *moods):
            _need(bool(lines.get(situation)), f"{cid} needs {situation} lines")

    words = d.words
    _need(set(words["problems"]) == set(content.problems), "words: every problem")
    _need(set(words["heads"]) == set(content.heads), "words: every head")
    _need(set(words["rooms"]) == rooms, "words: every room")
    _need(set(d.shared["rooms"]) == rooms, "shared: a remark for every room")
    _need(set(d.shared["slots"]) == set(site.slots), "shared: every slot")
    _need(set(d.shared["days"]) == set(site.days), "shared: every day")
    _need(set(d.shared["rumours"]) >= set(VALUES) | {"strong", "weak", "nothing"},
          "shared: rumours for every value")

    for key, pair in d.relations["pairs"].items():
        a, b = key.split("+")
        _need({a, b} <= set(content.colleagues), f"pair {key}: unknown colleague")
        _need(set(pair["about"]) <= {a, b}, f"pair {key}: about the wrong people")
        for exchange in pair["overheard"]:
            speakers = [next(iter(x)) for x in exchange]
            _need(len(exchange) == 2 and set(speakers) <= {a, b}, f"pair {key}: bad exchange")
    for exchange in exchanges(d):
        _need(len(exchange) == 2, f"an exchange needs two lines: {exchange}")
    _need(set(d.relations["rooms"]) <= rooms, "relations: unknown room")

    w = d.world
    _need(set(w["characters"]) == set(content.problems), "world: every problem character")
    for pid, lines in w["characters"].items():
        for situation in ("greet", "approach", "hint", "taunt"):
            _need(bool(lines.get(situation)), f"{pid} needs {situation} lines")
    _need(set(w["heads"]) == set(content.heads), "world: every head")
    _need(all(o["to"] in AUDIENCES for o in w["options"].values()), "bad option audience")
    _need(set(w["replies"]["how"]) == moods, "replies: how for every mood")
    _need(set(w["voice_moods"]) == moods, "voice_moods: every mood")
    for group in ("outsider", "team"):
        _need(set(w["approach"][group]) == moods, f"approach {group}: every mood")
    _need(set(w["approach"]["values"]) == set(VALUES), "approach: every value")

    _remember(d, content)

    disciplines = {x.value for x in Discipline}
    for eid, ev in d.office["events"].items():
        _need(ev["room"] in rooms, f"{eid}: unknown room")
        _need(set(ev["when"]) <= set(site.slots), f"{eid}: unknown slot")
        _need(set(ev.get("days", site.days)) <= set(site.days), f"{eid}: unknown day")
        _need(ev.get("mood", "focused") in moods, f"{eid}: unknown mood")
        _need(set(ev.get("draws", {})) <= disciplines, f"{eid}: unknown discipline")
        _need(ev.get("about") in (None, "colleague"), f"{eid}: unknown about")

    for part in (d.colleagues, d.shared, d.relations, d.world, d.office, d.memory):
        for text in texts(part):
            bad = _slots(text) - SLOTS
            _need(not bad, f"unknown template slots {sorted(bad)} in {text!r}")
