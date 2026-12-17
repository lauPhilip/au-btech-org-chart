"""Talking with a tone: options that fit the person and the moment.

For a team member, ``options`` offers up to three topics (a check-in written
for the situation they are in, the next problem, the team, the news), each in
a different tone of voice (warm, direct, curious, joking) with a small tag, in
the player's own words from ``content/dialogue_tones.yaml``. An option id is
``<topic>~<tone>``. ``reply`` answers it: the colleague first reacts to the
tone with a line from ``dialogue_tones_replies.yaml``, and their face shows
it (``reaction``: pleased, calm, worried or annoyed); then, unless it landed
badly, they answer the topic as before. The trust change comes from their
traits (personalities.py) and is returned as a ``trust`` effect, at most once
per colleague per slot of the office clock, for the front end to apply.
Like the rest of the dialogue, this reads a Scene and changes nothing.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import yaml

from . import dialogue_memory as dm
from . import dialogue_scene as sc
from . import personalities
from .dialogue import Pool, _entries, resolve
from .dialogue_talk import reply as base_reply

TOPICS = ("how", "problem", "team", "news")
SILENT_AT = -3  # a tone this bad and they give no answer at all


def _read(name: str) -> dict:
    return yaml.safe_load(resources.files("org_chart").joinpath("content", name).read_text("utf-8"))


@lru_cache(maxsize=1)
def load() -> dict:
    data = {"player": _read("dialogue_tones.yaml"), "replies": _read("dialogue_tones_replies.yaml")}
    tones, people = personalities.rules()["tones"], personalities.load()
    player = data["player"]
    for topic in TOPICS:
        for sit, lines in player["player"][topic].items():
            if topic == "how" and sit not in player["situations"] or topic != "how" and sit != "default":
                raise ValueError(f"dialogue_tones: unknown situation {topic}.{sit}")
            if set(lines) != set(tones) or not all(lines.values()):
                raise ValueError(f"dialogue_tones: {topic}.{sit} needs lines for every tone")
    if set(player["situations"]) != set(player["player"]["how"]):
        raise ValueError("dialogue_tones: every situation needs check-in lines")
    if set(data["replies"]) != set(people):
        raise ValueError("dialogue_tones_replies: one entry per colleague")
    for cid, by_tone in data["replies"].items():
        if set(by_tone) != set(tones):
            raise ValueError(f"dialogue_tones_replies: {cid} needs every tone")
    return data


def warm(scene, cid: str) -> bool:
    return scene.trust.get(cid, "neutral") in ("warm", "loyal")


def situation(scene, cid: str, talk) -> str:
    """The most pressing thing about ``cid`` right now, for the check-in."""
    held = {f.name: f for f in dm.facts(scene, cid, talk.data.words, sc.name_of)}
    held.pop("story_progress", None) if scene.stories.get(cid) != "progress" else None
    shock = next((n for n in held if n.startswith("shock_")), None)
    for sit in load()["player"]["situations"]:
        if sit == "shock" and shock:
            return "shock"
        if sit in held:
            return sit
        if sit == scene.moods.get(cid):
            return sit
    return "focused"


def _values(scene, cid: str, rng, talk) -> dict:
    values = sc.fill_values(scene, cid, rng, data=talk.data)
    for f in dm.facts(scene, cid, talk.data.words, sc.name_of):
        values.update(f.values)
    return {**values, "name": sc.name_of(cid)}


def options(talk, scene, cid: str, rng, audience: str, skip=()) -> list[dict]:
    """Up to three topics in different tones, then See you later. Outsiders get
    Join, the news in one tone, and See you later."""
    player, tones = load()["player"]["player"], list(personalities.rules()["tones"])
    labels = personalities.rules()["tone_labels"]
    used = {o.split("~")[0] for o in skip}
    values = _values(scene, cid, rng, talk)
    if audience == "outsider":
        topics = [t for t in ("news",) if t not in used]
    else:
        topics = [t for t in TOPICS if t not in used]
        topics = topics[:1] + sorted(rng.sample(topics[1:], min(2, len(topics) - 1)), key=topics.index)
        if scene.trust.get(cid) == "cold":  # someone Cold gives you one thing to say, then the door
            topics = topics[:1]
    rng.shuffle(tones)
    out = [{"id": "join", "text": talk.data.world["options"]["join"]["ask"]}] if (
        audience == "outsider" and "join" not in skip) else []
    for topic, tone in zip(topics, tones):
        sit = situation(scene, cid, talk) if topic == "how" else "default"
        text = rng.choice(player[topic][sit][tone])
        out.append({"id": f"{topic}~{tone}", "text": sc.fill(text, values), "tone": tone,
                    "tone_label": labels[tone], "topic": topic})
    return out + [{"id": "leave", "text": talk.data.world["options"]["leave"]["ask"]}]


def reply(talk, scene, who: str, option: str) -> dict:
    """React to the tone, then answer the topic unless it landed badly."""
    topic, tone = option.split("~", 1)
    _, cid = resolve(who)
    if topic not in TOPICS or tone not in personalities.rules()["tones"]:
        raise ValueError(f"unknown option {option!r}")
    rng = talk.rng(scene, f"tone:{cid}:{option}")
    is_warm = warm(scene, cid)
    delta = personalities.tone_delta(cid, tone, is_warm)
    face = personalities.reaction(cid, delta)
    pool = load()["replies"][cid][tone]
    if isinstance(pool, dict):
        pool = pool["warm_plus" if is_warm else "otherwise"]
    said, _ = talk.say(scene, rng, cid, [Pool(1, _entries(f"{cid}.tone.{tone}", pool))])
    said["reaction"] = face
    effects = []
    if delta and talk.memory.facts.get(f"toned:{cid}") != scene.tick:
        talk.memory.facts[f"toned:{cid}"] = scene.tick
        why = load()["player"]["why"]["up" if delta > 0 else "down"][tone]
        effects.append({"type": "trust", "who": cid, "amount": delta, "why": why})
    audience = talk.audience(scene, cid)
    if delta <= SILENT_AT:  # they withdraw or bristle: no answer, and nothing more to say
        return {"who": cid, "name": sc.name_of(cid), "audience": audience, "lines": [said],
                "options": [o for o in options(talk, scene, cid, rng, audience, (option,))
                            if o["id"] == "leave"], "effects": effects, "done": False,
                "reaction": face, "tone": tone}
    out = base_reply(talk, scene, cid, topic)
    if topic == "how" and face != "pleased":  # a check-in only lifts morale if it landed
        out["effects"] = [e for e in out["effects"] if e.get("type") != "morale"]
    out["options"] = options(talk, scene, cid, rng, audience, (option, topic))
    if topic == "how" and scene.trust.get(cid) == "loyal" and face != "worried" and face != "annoyed":
        tip = _tip(talk, scene, cid, rng)  # a Loyal colleague tells you something extra
        if tip:
            out["lines"].append(tip[0])
            out["effects"].append(tip[1])
    return {**out, "lines": [said, *out["lines"]], "effects": effects + out["effects"],
            "reaction": face, "tone": tone}


def _tip(talk, scene, cid: str, rng):
    """One true hint about the next problem, from someone who would back you."""
    problem = sc.next_problem(scene)
    strong = sc.matchups(problem) if problem else []
    if not strong:
        return None
    disc = rng.choice(strong)
    values = {"discipline": sc.label(disc), "problem": talk.data.words["problems"][problem], "name": sc.name_of(cid)}
    pool = Pool(1, _entries("tone.loyal_tip", load()["player"]["loyal_tip"]), values)
    said, _ = talk.say(scene, rng, cid, [pool], {**sc.fill_values(scene, cid, rng, data=talk.data), **values})
    return said, sc.matchup_effect(disc, problem)
