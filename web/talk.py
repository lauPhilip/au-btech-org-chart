"""The dialogue bridge: talking, overheard bubbles and office events in the browser.

Like ``play.py``, every function takes and returns JSON strings, so
``web/python.js`` can call it with the same helper:

    const talk = caller(py.pyimport("talk"));
    talk("approach", {who: "kasper"});
    talk("reply", {who: "kasper", option: "how"});

By default the functions read the campaign session that ``play.py`` holds.
A request may instead carry ``save`` (the ``save`` object ``play.py``
returns), which is how the tests and other front ends use it. Nothing here
changes the campaign or the world: talking has its own seeded stream and a
small memory (recent lines, morale boosts given), returned as ``memory`` on
every reply so it can be kept with the save and handed back with ``restore``.

Every line carries ``text`` (the written line, always safe to show) and
``voice`` (structured fields for ``voice.js``). See docs/dialogue.md.
"""

from __future__ import annotations

import json

from org_chart import office_events, shocks, stories
from org_chart.campaign import Campaign
from org_chart.dialogue import Memory, Talk
from org_chart.dialogue_scene import Scene
from org_chart.routines import load_site
from org_chart.world import World

_talk = Talk()


def _session():
    try:
        import play
    except ImportError:
        return None
    return play._s


def _parse(request: str | dict | None, who: str = "") -> dict:
    req = json.loads(request) if isinstance(request, str) and request else dict(request or {})
    if who:
        req["who"] = who
    if "memory" in req:
        _talk.memory = Memory.from_dict(req["memory"])
    return req


def _scene(req: dict) -> Scene:
    """Build a read-only scene from a save, or from play.py's session."""
    save = req.get("save")
    if save:
        world = World.from_dict(save["world"])
        camp = Campaign.from_dict(save["campaign"]) if save.get("campaign") else None
        morale = save.get("morale", {})
    else:
        s = _session()
        if s is None:
            raise ValueError("no game is running")
        world, camp, morale = s.world, s.camp, s.morale
    return Scene.build(world, camp, morale, req.get("recent", ()),
                       office_events.current(world))


def _camp(req: dict):
    save = req.get("save")
    if save:
        return Campaign.from_dict(save["campaign"]) if save.get("campaign") else None
    s = _session()
    return s.camp if s else None


def _beats(req: dict, scene: Scene, out: dict) -> dict:
    """A team member mentions their personal story and the shock in play, each
    once per stage, and offers to talk about their story (stories.py, shocks.py)."""
    camp, sid = _camp(req), out.get("who")
    if camp is None or out.get("audience") != "team" or sid not in camp.roster:
        return out
    for said in (stories.talk_line(camp, sid), shocks.talk_line(camp, sid)):
        if said and not _talk.memory.facts.get(said[0]):
            _talk.memory.facts[said[0]] = 1
            out["lines"].append(_talk.line(scene, sid, said[1], said[0]))
    story = stories.load_stories().get(sid)
    if story and out["options"]:
        out["options"].insert(-1, {"id": "story", "text": story.ask})
    return out


def _offer(req: dict, out: dict) -> dict:
    """A team member who comes over, or whom the player walks up to, may bring
    a small task (web/training.py):
    their hook line and a "task:<id>" option the map opens in the panel."""
    s = _session()
    if req.get("save") or s is None or out.get("audience") != "team":
        return out
    import convos
    import training
    talk_about = convos.offer(s, out["who"])  # a branching conversation (web/convos.py)
    if talk_about and not any(o["id"] == talk_about["id"] for o in out["options"]):
        toned = [o for o in out["options"] if "~" in o["id"]]
        out["options"] = [talk_about, *[o for o in out["options"] if not toned or o is not toned[-1]]]
    task = training.offer(s, out["who"])
    if task:
        out["lines"].append({"kind": "small_talk", "speaker": out["who"], "name": out.get("name", ""),
                             "text": task["hook"], "key": f"task.{task['id']}",
                             "voice": {"kind": "small_talk", "speaker": out["who"]}})
        out["options"] = [{"id": f"task:{task['id']}", "text": task["option"]},
                          *[o for o in out["options"] if o["id"] != "leave"],
                          {"id": "leave", "text": "Not now, sorry."}]
    return out


def _talked(req: dict, step) -> dict:
    scene = _scene(req)
    return _beats(req, scene, step(scene, req["who"]))


def _story(req: dict, scene: Scene) -> dict:
    """The answer to "How is ... going?": where their story stands."""
    camp, who = _camp(req), req["who"]
    said = stories.talk_line(camp, who) if camp else None
    if not said:
        raise ValueError(f"{who!r} has no story to tell yet")
    key, text = said
    if _talk.memory.facts.get(key) and stories.stage(camp, who) != "done":
        key, text = f"{key}.how", f"What would help? {stories.load_stories()[who].how}"
    _talk.memory.facts[key] = 1
    rng = _talk.rng(scene, f"story:{who}")
    return {"who": who, "name": camp._name(who), "audience": "team",
            "lines": [_talk.line(scene, who, text, key)],
            "options": _talk.options(scene, who, rng, "team"), "effects": [], "done": False}


def _answer(fn) -> str:
    try:
        body = fn()
    except (ValueError, KeyError, TypeError) as err:
        return json.dumps({"error": str(err)})
    return json.dumps({**body, "memory": _talk.memory.to_dict()})


# -- conversations ---------------------------------------------------------------

def approach(request: str = "", who: str = "") -> str:
    """Someone noticed the player and comes over first. ``who`` is a colleague
    id, a roamer id (ingrid, rival_rep), a problem id or a head id. Returns
    the opener lines, options (Face it / Avoid it for problem characters) and
    any effects."""
    req = _parse(request, who)
    return _answer(lambda: _offer(req, _talked(req, _talk.approach)))


def greet(request: str = "", who: str = "") -> str:
    """The player walks up to someone: a greeting, a remark and options."""
    req = _parse(request, who)
    return _answer(lambda: _offer(req, _talked(req, _talk.greet)))


def reply(request: str = "", who: str = "", option: str = "") -> str:
    """The player picked ``option``: the answer, effects and the options left."""
    req = _parse(request, who)
    if option:
        req["option"] = option
    if req.get("option") == "story":
        return _answer(lambda: _story(req, _scene(req)))
    return _answer(lambda: _talk.reply(_scene(req), req["who"], req["option"]))


# -- the living office -----------------------------------------------------------

def overheard(request: str = "") -> str:
    """Speech bubbles for this slot: ``{"bubbles": [{room, where, lines}]}``.
    The same slot always gives the same bubbles."""
    req = _parse(request)
    return _answer(lambda: {"bubbles": _talk.overheard(_scene(req))})


def office(request: str = "") -> str:
    """The office event happening now (or null) and this week's schedule."""
    req = _parse(request)

    def body() -> dict:
        scene = _scene(req)
        week = office_events.week_schedule(load_site(), scene.seed, scene.week)
        return {"now": scene.office, "week": week,
                "today": next((e for e in week if e["day"] == scene.day), None)}
    return _answer(body)


# -- memory ----------------------------------------------------------------------

def memory() -> str:
    return json.dumps(_talk.memory.to_dict())


def restore(request: str = "") -> str:
    """Hand back a ``memory`` from an earlier reply, e.g. after loading a save."""
    _talk.memory = Memory.from_dict(json.loads(request) if request else None)
    return memory()
