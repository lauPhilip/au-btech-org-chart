"""Talking to people: openers, small talk, short exchanges and rumours.

``Talk`` picks written lines from ``content/dialogue_*.yaml`` for a ``Scene``.
It uses its own seeded stream (seed, "talk", a call counter), never the
world's or the campaign's, and remembers recent lines so nobody repeats
themselves. Replies can carry small effects (a morale boost, a revealed
match-up, a hint at what a colleague values) as plain data; the campaign or
front end decides how to apply them. See docs/dialogue.md.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import NamedTuple

from . import dialogue_memory as dm
from . import dialogue_scene as sc
from .dialogue_content import Dialogue, load_dialogue
from .dialogue_scene import Scene, fill, fill_values
from .routines import load_site
from .types import STRONG, WEAK

RECENT = 30  # lines anyone said lately, avoided while there is a choice
LAST = 4  # each speaker's own last lines, never repeated if there is any choice
KINDS = {"small_talk", "overheard", "office_event", "office_event_over"}


def line(event: dict) -> str:
    """The written line for every event kind this module makes: it is the text."""
    return event.get("text", "")


@dataclass
class Memory:
    n: int = 0
    recent: list = field(default_factory=list)  # line keys, newest last
    last: dict = field(default_factory=dict)  # speaker -> their last few line keys
    facts: dict = field(default_factory=dict)  # fact key -> times mentioned
    boosts: dict = field(default_factory=dict)  # colleague -> campaign week of last boost
    heard: dict = field(default_factory=dict)  # the overheard bubbles of the last slot

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "Memory":
        return cls(**(data or {}))


class Pool(NamedTuple):
    weight: float
    entries: list  # (key, template)
    extra: dict = {}
    fact: str | None = None
    effects: tuple = ()


def _entries(prefix: str, lines: list, holds=frozenset()) -> list:
    """(key, template) for every line; a ``{text, needs}`` line only while ``holds``
    has every condition it needs (dialogue_memory.py)."""
    tagged = [(i, t) for i, t in enumerate(lines)
              if not (isinstance(t, dict) and "text" in t) or set(t.get("needs", ())) <= set(holds)]
    return [(f"{prefix}.{i}", t["text"] if isinstance(t, dict) and "text" in t else t)
            for i, t in tagged]


def resolve(who: str) -> tuple[str, str]:
    """('colleague' | 'problem' | 'head', id) for any character id or roamer id."""
    content, site = load_dialogue(), load_site()
    if who in content.colleagues:
        return "colleague", who
    if who in site.roamers:
        return "problem", site.roamers[who].problem
    if who in content.world["characters"]:
        return "problem", who
    if who in content.world["heads"]:
        return "head", who
    raise ValueError(f"nobody called {who!r} to talk to")


class Talk:
    def __init__(self, memory: Memory | None = None, data: Dialogue | None = None) -> None:
        self.memory = memory or Memory()
        self.data = data or load_dialogue()

    # -- picking -----------------------------------------------------------

    def rng(self, scene: Scene, tag: str) -> random.Random:
        self.memory.n += 1
        return random.Random(f"{scene.seed}:talk:{tag}:{self.memory.n}")

    def choose(self, rng: random.Random, pools: list[Pool], speaker: str) -> tuple:
        """Pick a pool by weight, then a line nobody has said lately."""
        recent, last = set(self.memory.recent), self.memory.last.get(speaker, [])
        fresh = [p._replace(entries=[e for e in p.entries if e[0] not in recent])
                 for p in pools if p.weight > 0]
        usable = [p for p in fresh if p.entries]
        for n in range(len(last), -1, -1):  # else avoid as many of their own last lines as we can
            if usable:
                break
            skip = set(last[len(last) - n:])
            usable = [q for q in (p._replace(entries=[e for e in p.entries if e[0] not in skip])
                                  for p in pools if p.weight > 0) if q.entries]
        roll = rng.random() * sum(p.weight for p in usable)
        pool = usable[-1]
        for p in usable:
            roll -= p.weight
            if roll < 0:
                pool = p
                break
        key, text = rng.choice(pool.entries)
        self.memory.recent = (self.memory.recent + [key])[-RECENT:]
        self.memory.last[speaker] = (last + [key])[-LAST:]
        if pool.fact:
            self.memory.facts[pool.fact] = self.memory.facts.get(pool.fact, 0) + 1
        return key, text, pool

    def say(self, scene: Scene, rng: random.Random, speaker: str, pools: list[Pool],
            values: dict | None = None) -> tuple[dict, list]:
        key, text, pool = self.choose(rng, pools, speaker)
        values = {**(values or fill_values(scene, speaker, rng, data=self.data)), **pool.extra}
        return self.line(scene, speaker, fill(text, values), key), list(pool.effects)

    def line(self, scene: Scene, speaker: str, text: str, key: str,
             kind: str = "small_talk") -> dict:
        kind_of, sid = resolve(speaker)
        voice = {"kind": kind, "speaker": sid}
        if kind_of == "colleague":
            voice["mood"] = self.data.world["voice_moods"][scene.moods.get(sid, "focused")]
        return {"kind": kind, "speaker": sid, "name": sc.name_of(sid), "text": text,
                "key": key, "voice": voice}

    # -- the pools ---------------------------------------------------------

    def remarks(self, scene: Scene, cid: str, rng: random.Random) -> list[Pool]:
        """Small talk for a colleague: mood, room, time, pressure, news, people."""
        d, mood = self.data, scene.moods.get(cid, "focused")
        room = scene.where(cid) or "reception"
        held = dm.holds(scene, cid, d.words, sc.name_of)
        pools = [Pool(4, _entries(f"{cid}.{mood}", d.colleagues[cid][mood], held)),
                 Pool(1.5, _entries(f"room.{room}", d.shared["rooms"][room])),
                 Pool(1, _entries(f"slot.{scene.slot}", d.shared["slots"][scene.slot])),
                 Pool(0.7, _entries(f"day.{scene.day}", d.shared["days"][scene.day]))]
        stage = ("early" if scene.weeks_left > 8 else "middle" if scene.weeks_left > 3
                 else "late")
        pools.append(Pool(2.5 if stage == "late" else 1,
                          _entries(f"pressure.{stage}", d.shared["pressure"][stage])))
        for key, pool, extra in sc.facts(scene):
            mine = f":{cid}" in key or extra.get("who") == sc.name_of(cid)  # not about themselves
            if self.memory.facts.get(key, 0) < 2 and not mine:
                lines = d.shared["reactions"][pool]
                pools.append(Pool(5, _entries(f"react.{pool}", lines), extra, key))
        pairs = d.pairs_of(cid)
        if pairs:
            partner = rng.choice(sorted(pairs))
            about = pairs[partner]["about"].get(cid, [])
            pools.append(Pool(2, _entries(f"about.{cid}.{partner}", about),
                              {"other": sc.name_of(partner)}))
        if scene.office:
            pools.append(self.office_pool(scene.office, 4))
        return pools + self.memory_pools(scene, cid)

    def memory_pools(self, scene: Scene, cid: str, personal_only: bool = False) -> list[Pool]:
        """Lines that remember: the speaker's own for a condition, else anyone's.
        Personal facts outrank mood lines and are told at most twice each."""
        d = self.data
        own, anyone = d.colleagues[cid].get("remember", {}), d.memory["anyone"]
        found = dm.facts(scene, cid, d.words, sc.name_of)
        holds = {f.name for f in found}
        pools = []
        for f in found:
            if f.personal and self.memory.facts.get(f.key, 0) >= 2:
                continue
            if personal_only and not f.personal:
                continue
            weight = (dm.WEIGHTS["personal"] if f.personal else
                      dm.WEIGHTS.get(f.name.split("_")[0], dm.WEIGHTS["ambient"]))
            mine = _entries(f"{cid}.remember.{f.name}", own.get(f.name, ()), holds)
            shared = [e for e in _entries(f"memory.{f.name}", anyone.get(f.name, ()), holds)
                      if sc.name_of(cid) not in e[1]]  # nobody talks about themselves
            fact = f.key or None
            if mine:
                pools.append(Pool(weight, mine, f.values, fact))
            if shared:
                pools.append(Pool(weight * (0.4 if mine else 0.8), shared, f.values, fact))
        return pools

    def character_pools(self, scene: Scene, pid: str, situation: str) -> list[Pool]:
        """A problem character's lines, and lines for meeting the player again."""
        lines = self.data.world["characters"][pid]
        pools = [Pool(1, _entries(f"{pid}.{situation}", lines[situation]))]
        met = any(h["problem"] == pid for h in scene.history) or sc.ptype(pid) in scene.avoided
        if met and lines.get("again"):
            pools.append(Pool(1.5, _entries(f"{pid}.again", lines["again"])))
        return pools

    def head_pools(self, scene: Scene, hid: str) -> list[Pool]:
        """A department head's lines, warmer once won over, wary after a loss."""
        w = self.data.world
        if hid in scene.heads_beaten:
            return [Pool(1, _entries(f"{hid}.won_over", w["heads_won_over"][hid]))]
        pools = [Pool(1, _entries(f"{hid}.head", w["heads"][hid]))]
        if any(e.get("mode") == "head" and e.get("id") == hid for e in scene.encounters):
            pools.append(Pool(1.5, _entries(f"{hid}.again", w["heads_again"][hid])))
        return pools

    def office_pool(self, event: dict, weight: float) -> Pool:
        return Pool(weight, _entries(f"office.{event['id']}", event["during"]),
                    {"who": event.get("who") or ""} if event.get("who") else {})

    def rumours(self, scene: Scene, cid: str, rng: random.Random) -> list[Pool]:
        """True hints: what an outsider values, or which discipline beats a problem."""
        d, rumours = self.data, self.data.shared["rumours"]
        spec = sc.load_campaign()
        pools = [Pool(0.5, _entries("rumour.nothing", rumours["nothing"]))]
        outsiders = [c for c in d.colleagues if c not in scene.roster and c != cid]
        if outsiders:
            who = rng.choice(outsiders)
            value = spec.content.colleagues[who].values
            pools.append(Pool(3, _entries(f"rumour.{value}", rumours[value]),
                              {"who": sc.name_of(who)},
                              effects=({"type": "value", "who": who, "value": value},)))
        problem = sc.next_problem(scene)
        if problem:
            for strength, weight, pool in ((STRONG, 2, "strong"), (WEAK, 1, "weak")):
                options = sc.matchups(problem, strength)
                if options:
                    disc = rng.choice(options)
                    pools.append(Pool(weight, _entries(f"rumour.{pool}", rumours[pool]),
                                      {"discipline": sc.label(disc),
                                       "problem": d.words["problems"][problem]},
                                      effects=(sc.matchup_effect(disc, problem),)))
        if scene.office:
            pools.append(self.office_pool(scene.office, 1.5))
        return pools

    # -- conversations -----------------------------------------------------

    def options(self, scene: Scene, who: str, rng: random.Random, audience: str,
                skip=()) -> list[dict]:
        if audience in ("team", "outsider"):  # in the player's words, with a tone (dialogue_tone.py)
            from .dialogue_tone import options
            return options(self, scene, who, rng, audience, skip)
        opts = self.data.world["options"]
        values = fill_values(scene, who, rng, data=self.data)
        ids = {"team": ["how", "problem", "team", "news"], "outsider": ["join", "news"],
               "character": ["ask"], "challenge": ["face", "avoid"]}.get(audience, [])
        ids = [i for i in ids if i not in skip]
        if audience == "team" and len(ids) > 3:
            ids = ids[:1] + sorted(rng.sample(ids[1:], 2), key=ids.index)
        if audience != "challenge":
            ids.append("leave")
        return [{"id": i, "text": fill(opts[i]["ask"], values)} for i in ids]

    def audience(self, scene: Scene, who: str) -> str:
        kind, _ = resolve(who)
        if kind == "colleague":
            return "team" if who in scene.roster else "outsider"
        return "character" if kind == "problem" else "head"

    def greet(self, scene: Scene, who: str) -> dict:
        """The player walks up to someone: an opener, small talk and options."""
        from .dialogue_talk import greet
        return greet(self, scene, who)

    def approach(self, scene: Scene, who: str) -> dict:
        """Someone notices the player and comes over to talk first."""
        from .dialogue_talk import approach
        return approach(self, scene, who)

    def reply(self, scene: Scene, who: str, option: str) -> dict:
        """The player picks an option; the answer, its effects and what is left."""
        from .dialogue_talk import reply
        from .dialogue_tone import reply as toned
        return (toned if "~" in option else reply)(self, scene, who, option)

    def overheard(self, scene: Scene) -> list[dict]:
        """Speech bubbles for colleagues sharing a room in this slot."""
        from .dialogue_talk import overheard
        return overheard(self, scene)
