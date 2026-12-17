"""The conversation steps of ``Talk`` (greet, approach, reply) and the
exchanges you overhear between colleagues.

Kept apart from ``dialogue.py`` so each file stays short. The conversation
functions return a plain, JSON-safe dict:

    {"who", "name", "audience", "lines": [line, ...], "options": [{"id", "text"}],
     "effects": [effect, ...], "done": bool}
"""

from __future__ import annotations

import random

from . import dialogue_scene as sc
from .dialogue import Pool, Talk, _entries, resolve
from .dialogue_scene import Scene, fill_values
from .routines import load_site


def _result(scene: Scene, who: str, audience: str, lines: list, options: list,
            effects=()) -> dict:
    _, sid = resolve(who)
    return {"who": sid, "name": sc.name_of(sid), "audience": audience, "lines": lines,
            "options": options, "effects": list(effects), "done": not options}


def greet(talk: Talk, scene: Scene, who: str) -> dict:
    """The player walks up: a greeting, then a remark, then options."""
    rng, d = talk.rng(scene, f"greet:{who}"), talk.data
    kind, sid = resolve(who)
    audience = talk.audience(scene, who)
    if kind == "colleague":
        first, _ = talk.say(scene, rng, sid, [Pool(1, _entries(f"{sid}.greet",
                                                               d.colleagues[sid]["greet"]))])
        second, _ = talk.say(scene, rng, sid, talk.remarks(scene, sid, rng))
        return _result(scene, sid, audience, [first, second],
                       talk.options(scene, sid, rng, audience))
    if kind == "problem":
        first, _ = talk.say(scene, rng, sid, talk.character_pools(scene, sid, "greet"))
        return _result(scene, sid, audience, [first], talk.options(scene, sid, rng, audience))
    first, _ = talk.say(scene, rng, sid, talk.head_pools(scene, sid))
    return _result(scene, sid, audience, [first], talk.options(scene, sid, rng, audience))


def approach(talk: Talk, scene: Scene, who: str) -> dict:
    """Someone notices the player and comes over first.

    Outsiders open with an invitation to pitch and sometimes a light, true
    hint at what they value. Team members open with a short line, and half
    the time a short exchange. Problem characters open with a challenge:
    face it or avoid it.
    """
    rng, d = talk.rng(scene, f"approach:{who}"), talk.data
    kind, sid = resolve(who)
    ap = d.world["approach"]
    if kind == "problem":
        first, _ = talk.say(scene, rng, sid, talk.character_pools(scene, sid, "approach"))
        return _result(scene, sid, "challenge", [first],
                       talk.options(scene, sid, rng, "challenge"))
    if kind == "head":
        return greet(talk, scene, sid)
    mood = scene.moods.get(sid, "focused")
    if sid in scene.roster:
        first, _ = talk.say(scene, rng, sid, [
            Pool(2, _entries(f"approach.team.{mood}", ap["team"][mood])),
            Pool(1, _entries(f"{sid}.greet", d.colleagues[sid]["greet"])),
            *talk.memory_pools(scene, sid, personal_only=True)])
        options = talk.options(scene, sid, rng, "team") if rng.random() < 0.5 else []
        return _result(scene, sid, "team", [first], options)
    first, _ = talk.say(scene, rng, sid, [
        Pool(2, _entries(f"{sid}.approach", d.colleagues[sid]["approach"])),
        Pool(1, _entries(f"approach.outsider.{mood}", ap["outsider"][mood]))])
    lines, effects = [first], []
    if rng.random() < 0.5:
        value = sc.load_campaign().content.colleagues[sid].values
        hint, _ = talk.say(scene, rng, sid, [Pool(1, _entries(f"approach.values.{value}",
                                                              ap["values"][value]))])
        lines.append(hint)
        effects.append({"type": "value", "who": sid, "value": value})
    return _result(scene, sid, "outsider", lines,
                   talk.options(scene, sid, rng, "outsider"), effects)


def reply(talk: Talk, scene: Scene, who: str, option: str) -> dict:
    """The answer to one option, its effects and the options still open."""
    rng, d = talk.rng(scene, f"reply:{who}:{option}"), talk.data
    kind, sid = resolve(who)
    audience = talk.audience(scene, sid)
    replies = d.world["replies"]
    if option not in d.world["options"]:
        raise ValueError(f"unknown option {option!r}")
    if option == "leave":
        pool = (_entries(f"{sid}.taunt", d.world["characters"][sid]["taunt"]) if kind == "problem"
                else _entries("reply.leave", replies["leave"]))
        said, _ = talk.say(scene, rng, sid, [Pool(1, pool)])
        return _result(scene, sid, audience, [said], [])
    if kind == "problem":
        return _character_reply(talk, scene, sid, option, rng)
    if option == "how":
        said, effects = _how(talk, scene, sid, rng)
    elif option == "problem":
        said, effects = _problem(talk, scene, sid, rng)
    elif option == "team":
        pools = [Pool(1, _entries("reply.team", replies["team"]["fine"]))]
        for partner, pair in sorted(talk.data.pairs_of(sid).items()):
            pools.append(Pool(1, _entries(f"about.{sid}.{partner}", pair["about"].get(sid, [])),
                              {"other": sc.name_of(partner)}))
        said, effects = talk.say(scene, rng, sid, pools)
    elif option == "news":
        said, effects = talk.say(scene, rng, sid, talk.rumours(scene, sid, rng))
    elif option == "join":
        if scene.not_now.get(sid, 0) > scene.camp_week:
            said, effects = talk.say(scene, rng, sid, [
                Pool(1, _entries("reply.join_later", replies["join_later"]))])
        else:
            said, _ = talk.say(scene, rng, sid, [Pool(1, _entries("reply.join", replies["join"]))])
            effects = [{"type": "recruit", "who": sid,
                        "chatty": scene.moods.get(sid) == "chatty"}]
            return _result(scene, sid, audience, [said], [], effects)
    else:
        raise ValueError(f"{option!r} is not something you can ask {sc.name_of(sid)}")
    return _result(scene, sid, audience, [said],
                   talk.options(scene, sid, rng, audience, skip=(option,)), effects)


def _how(talk: Talk, scene: Scene, cid: str, rng) -> tuple[dict, list]:
    mood = scene.moods.get(cid, "focused")
    cfg = talk.data.world["effects"]
    said, _ = talk.say(scene, rng, cid, [Pool(1, _entries(f"reply.how.{mood}",
                                                          talk.data.world["replies"]["how"][mood]))])
    low = mood == "stressed" or scene.morale.get(cid, 100) < cfg["boost_below"]
    fresh = talk.memory.boosts.get(cid, -1) < scene.camp_week
    if cid in scene.roster and low and fresh:
        talk.memory.boosts[cid] = scene.camp_week
        return said, [{"type": "morale", "who": cid, "amount": cfg["morale_boost"],
                       "until": "next_encounter"}]
    return said, []


def _problem(talk: Talk, scene: Scene, cid: str, rng) -> tuple[dict, list]:
    replies = talk.data.world["replies"]["problem"]
    problem = sc.next_problem(scene)
    if not problem:
        none = Pool(1, _entries("reply.problem.none", replies["none"]))
        said, _ = talk.say(scene, rng, cid, [none])
        return said, []
    mine = sc.discipline_of(cid)
    effect = sc.matchup_effect(mine, problem)
    if effect["effectiveness"] > 1:
        pool, disc = "self_strong", mine
    elif effect["effectiveness"] < 1:
        pool, disc = "self_weak", mine
    else:
        pool, disc = "other_strong", rng.choice(sc.matchups(problem))
        effect = sc.matchup_effect(disc, problem)
    values = {**fill_values(scene, cid, rng, data=talk.data), "discipline": sc.label(disc),
              "problem": talk.data.words["problems"][problem]}
    said, _ = talk.say(scene, rng, cid, [Pool(1, _entries(f"reply.problem.{pool}",
                                                          replies[pool]))], values)
    return said, [effect]


def _character_reply(talk: Talk, scene: Scene, pid: str, option: str, rng) -> dict:
    lines = talk.data.world["characters"][pid]
    replies = talk.data.world["replies"]
    if option == "ask":
        disc = rng.choice(sc.matchups(pid))
        said, _ = talk.say(scene, rng, pid, [Pool(1, _entries(f"{pid}.hint", lines["hint"]),
                                                  {"discipline": sc.label(disc)})])
        return _result(scene, pid, "character", [said], [], [sc.matchup_effect(disc, pid)])
    if option in ("face", "avoid"):
        said, _ = talk.say(scene, rng, pid, [Pool(1, _entries(f"reply.{option}",
                                                              replies[option]))])
        return _result(scene, pid, "challenge", [said], [],
                       [{"type": option, "problem": pid}])
    raise ValueError(f"{option!r} is not something you can ask {sc.name_of(pid)}")


# -- overheard -----------------------------------------------------------------

def overheard(talk: Talk, scene: Scene) -> list[dict]:
    """Two-line exchanges between colleagues who share a room, for speech bubbles.

    Calm on purpose: each room with two or more colleagues has a small chance
    per slot, and at most a couple play across the site. The same slot always
    gives the same bubbles, so asking twice does not reroll them.
    """
    heard = talk.memory.heard
    if heard.get("tick") == scene.tick:
        return heard["bubbles"]
    rng, site, rel = random.Random(f"{scene.seed}:overheard:{scene.tick}"), load_site(), \
        talk.data.relations
    office = scene.office
    out = []
    for room in site.rooms:
        people = scene.colleagues_in(room)
        here_event = bool(office and office["room"] == room)
        chance = rel["chance"] + (rel["event_bonus"] if here_event else 0)
        if len(people) < 2 or rng.random() >= chance or len(out) >= rel["max_per_slot"]:
            continue
        pools = []
        for i, a in enumerate(people):
            for b in people[i + 1:]:
                pair = talk.data.pair(a, b)
                if pair:
                    key = "+".join(sorted((a, b)))
                    pools.append(Pool(3, _entries(f"pair.{key}", pair["overheard"])))
        sad = [c for c in people if c != "nadia" and c in sc.stressed(scene)]
        if "nadia" in people and sad:
            pools.append(Pool(4, _entries("care", rel["care"]), {"a": "nadia", "b": sad[0]}))
        if here_event:
            pools.append(Pool(3, _entries(f"office.{office['id']}.heard", office["overheard"])))
        pools += _remembered(talk, scene, people)
        if room in rel["rooms"]:
            pools.append(Pool(1.5, _entries(f"room.{room}.heard", rel["rooms"][room])))
        pools.append(Pool(1, _entries("generic", rel["generic"])))
        key, exchange, pool = talk.choose(rng, pools, f"room:{room}")
        out.append(_bubble(talk, scene, rng, room, people, key, exchange, pool))
    talk.memory.heard = {"tick": scene.tick, "bubbles": out}
    return out


def _remembered(talk, scene, people) -> list[Pool]:
    """Exchanges about something that happened to one of them (dialogue_memory.py):
    a fight, the bench, a misfire, tiredness, being new or how they feel about you."""
    from . import dialogue_memory as dm
    heard, pools = talk.data.memory.get("heard", {}), []
    for a in people:
        b = next(c for c in people if c != a)
        for f in dm.facts(scene, a, talk.data.words, sc.name_of):
            if f.name in heard and talk.memory.facts.get(f.key or f.name, 0) < 2:
                pools.append(Pool(3, _entries(f"heard.{f.name}", heard[f.name]), {"a": a, "b": b, **f.values},
                                  f.key or None))
                break
    return pools


def _bubble(talk, scene, rng, room, people, key, exchange, pool) -> dict:
    if isinstance(exchange[0], dict):
        said = [next(iter(x.items())) for x in exchange]
    else:
        a, b = pool.extra.get("a"), pool.extra.get("b")
        if not a:
            named = scene.office.get("who") if scene.office else None
            free = [c for c in people if sc.name_of(c) != named]
            a, b = rng.sample(free if len(free) >= 2 else people, 2)
        said = [(a, exchange[0]), (b, exchange[1])]
    a, b = said[0][0], said[1][0]
    values = fill_values(scene, a, rng, room, talk.data)
    values.update({k: v for k, v in pool.extra.items() if k not in ("a", "b")})  # a fact's slots
    rest = [c for c in scene.positions if c not in (a, b)]
    values.update(a=sc.name_of(a), b=sc.name_of(b), other=sc.name_of(rng.choice(rest)))
    if scene.office and scene.office.get("who"):
        values["who"] = scene.office["who"]
    lines = [talk.line(scene, who, sc.fill(text, values), f"{key}.{i}", "overheard")
             for i, (who, text) in enumerate(said)]
    return {"room": room, "where": load_site().rooms[room].at, "key": key, "lines": lines}
