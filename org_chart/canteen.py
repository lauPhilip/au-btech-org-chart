"""The canteen: lunch at the tables and the coffee machine.

Lunch keeps the restore of ``breaks.py`` (tiredness, a little morale, once a
day, one slot of the clock) and adds the tables: who sits where comes from the
world, the player picks a table, and sitting with people builds trust, brings
a line of table talk and now and then a story beat. Two people with friction
at one table may get on better or worse next encounter (``canteen_battle.py``).
The coffee machine breaks with the office event; an Engineering colleague can
fix it, or the player can leave it and the squad is grumpier until Friday.
The noticeboard, table football, the Friday bar and birthdays are in
``canteen_social.py``.

Pure and seeded: every roll uses its own stream from the seed and the time,
never the world's or the campaign's dice. Changes to the quarter go through
``outcomes.apply``, trust included (docs/trust.md).
State lives in ``camp.training["canteen"]`` so it travels with the save.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources

import yaml

from . import breaks, office_events, outcomes, stories
from . import trust as trust_rules
from .approach import clock
from .relationships import load_pairs
from .types import Discipline

KINDS = {"lunch_table", "lunch_alone", "pair_eased", "pair_strained", "coffee_fixed", "coffee_left",
         "coffee_called", "coffee_grabbed"}


def _read(name: str) -> dict:
    return yaml.safe_load(resources.files("org_chart").joinpath("content", name).read_text("utf-8"))


@lru_cache(maxsize=1)
def rules() -> dict:
    return _read("canteen.yaml")


@lru_cache(maxsize=1)
def voices() -> dict:
    return _read("canteen_voices.yaml")["colleagues"]


def state(camp) -> dict:
    """The canteen's state, created on first use (older saves have none)."""
    return camp.training.setdefault("canteen", {})


def say(kind: str, key: str = "", **fields) -> dict:
    text = rules()["lines"][key or kind].format(**fields)
    return {"kind": kind, **fields, "text": text}


def day_key(world) -> str:
    return f"{world.week}:{world.day}"


def present(world) -> list[str]:
    """Colleagues in the canteen now, in roster order."""
    return [c for c in world.who_is_in(rules()["room"]) if c in world.site.routines]


# -- trust and the outcomes contract ----------------------------------------------------

def trust_level(camp, who: str) -> int:
    """How much ``who`` trusts the player, -100 to 100 (docs/trust.md)."""
    return trust_rules.level(camp, who)


def trust(who: str, amount: int, why: str) -> dict:
    """A trust effect for the outcomes contract; ``why`` finishes the trust line."""
    return {"kind": "trust", "who": who, "amount": int(amount), "why": why}


def apply(camp, effects: list[dict], ctx: dict | None = None) -> list[dict]:
    """Apply effects through ``outcomes.apply``, marked as coming from the canteen."""
    return outcomes.apply(camp, effects, {"source": "scene:canteen", **(ctx or {})}) if effects else []


# -- lunch at the tables ------------------------------------------------------------------

def goers(camp, world) -> list[str]:
    """Who is at lunch: everyone in the canteen, and a few from the team who came over."""
    here = present(world)
    r = rules()["lunch"]["extra"]
    rng = random.Random(f"{camp.seed}:lunch:{clock(world)[0]}")
    extra = [c for c in camp.roster if c not in here and rng.random() < r["chance"]]
    return here + extra[: int(r["most"])]


def frictions() -> list:
    return [p for p in load_pairs().values() if p.kind == "friction" and len(p.members) == 2]


def tables(camp, world) -> list[dict]:
    """The lunch tables: who sits at each. Seeded by the slot, so asking twice
    gives the same tables. The last table is kept free."""
    r = rules()["lunch"]
    people = goers(camp, world)
    rng = random.Random(f"{camp.seed}:tables:{clock(world)[0]}")
    rng.shuffle(people)
    groups = []
    for pair in frictions():
        a, b = pair.members
        if a in people and b in people and rng.random() < rules()["friction"]["together"]:
            groups.append([a, b])
    taken = {c for g in groups for c in g}
    groups += [[c] for c in people if c not in taken]
    seats = [[] for _ in range(int(r["tables"]) - 1)]
    for group in groups:
        free = [t for t in seats if len(t) + len(group) <= int(r["seats"])] or seats
        least = min(len(t) for t in free)
        rng.choice([t for t in free if len(t) == least]).extend(group)
    seats.append([])
    return [{"id": i, "name": r["names"][i], "people": list(t)} for i, t in enumerate(seats)]


def _table_line(camp, world, people: list[str]) -> dict:
    if not people:
        return say("lunch_alone", "table_empty")
    rng = random.Random(f"{camp.seed}:tabletalk:{clock(world)[0]}")
    speaker = rng.choice(people)
    text = rng.choice(voices()[speaker]["table"])
    return {"kind": "lunch_table", "who": camp._name(speaker), "speaker": speaker, "text": text}


def _frictions(camp, world, seated: list[dict], mine: int) -> list[dict]:
    """Friction pairs sharing a table: a seeded roll, kinder if you sit with them."""
    f, out = rules()["friction"], []
    pairs = state(camp).setdefault("pairs", {})
    for pair in frictions():
        table = next((t for t in seated if all(m in t["people"] for m in pair.members)), None)
        if not table:
            continue
        rng = random.Random(f"{camp.seed}:friction:{pair.id}:{clock(world)[1]}")
        eased = rng.random() < (f["heal_with_you"] if table["id"] == mine else f["heal_without"])
        pairs[pair.id] = {"how": "eased" if eased else "worse", "week": camp.week}
        a, b = (camp._name(m) for m in pair.members)
        kind = "pair_eased" if eased else "pair_strained"
        out.append(say(kind, pair=pair.id, a=a, b=b))
    return out


def sit(camp, world, here: str, taken: breaks.Taken, table: int,
        ctx: dict | None = None) -> tuple[list[dict], dict, int]:
    """Have lunch at ``table``. Returns (events, morale boosts, clock slots) like
    ``breaks.take``, which this calls for the restore."""
    seated = tables(camp, world)  # before the restore changes anything
    if not 0 <= table < len(seated):
        raise ValueError(f"there is no table {table}")
    events, boosts, slots = breaks.take(camp, world, here, taken, "lunch", flat=broken(camp, world))
    people = seated[table]["people"]
    r = rules()["lunch"]
    events.append(_table_line(camp, world, people))
    effects = [trust(c, r["trust"], rules()["whys"]["lunch"]) for c in people]
    rng = random.Random(f"{camp.seed}:lunchstory:{clock(world)[1]}")
    for c in people:
        ready = c in camp.roster and stories.stage(camp, c) == "active" and c in stories.load_stories()
        if ready and rng.random() < float(r["story_chance"]):
            effects.append({"kind": "story", "who": c, "step": "progress"})
            break
    events += _frictions(camp, world, seated, table)
    events += apply(camp, effects, ctx)
    return events, boosts, slots


# -- the coffee machine ------------------------------------------------------------------------

def broken(camp, world) -> bool:
    """Broken while its office event is on, unless someone fixed it today."""
    now = office_events.current(world)
    return bool(now and now["id"] == rules()["coffee"]["event"]
                and state(camp).get("fixed") != day_key(world))


def fixers(camp, world) -> tuple[list[str], list[str]]:
    """Engineering colleagues who can fix it here (in the canteen or the squad),
    and recruited ones who can be called over."""
    eng = Discipline(rules()["coffee"]["fixer"])
    is_eng = {c for c, spec in camp.spec.content.colleagues.items() if spec.discipline == eng}
    here = [c for c in dict.fromkeys(present(world) + list(camp.squad)) if c in is_eng]
    call = [c for c in camp.roster if c in is_eng and c not in here]
    return here, call


def coffee_view(camp, world, here: str) -> dict:
    st, why = state(camp), rules()["why"]
    out = {"broken": broken(camp, world), "fixers": [], "call": [], "why": ""}
    if out["broken"]:
        out["fixers"], out["call"] = fixers(camp, world)
        out["left"] = st.get("left") == day_key(world)
        out["why"] = "" if out["fixers"] or out["call"] else why["broken_none"]
    elif st.get("grabbed") == clock(world)[0]:
        out["why"] = why["grabbed"]
    if here != rules()["room"]:
        out["why"] = why["room"]
    return out


def coffee(camp, world, here: str, choice: str, who: str = "",
           ctx: dict | None = None) -> tuple[list[dict], int]:
    """Fix the broken machine (``who`` fixes it), leave it, or grab a coffee.
    Returns (events, clock slots it costs)."""
    view, st, c = coffee_view(camp, world, here), state(camp), rules()["coffee"]
    if here != rules()["room"]:
        raise ValueError(rules()["why"]["room"])
    if camp.talk or camp.pending:
        raise ValueError(rules()["why"]["busy"])
    if choice == "grab":
        if view["broken"] or view["why"]:
            raise ValueError(view["why"] or rules()["why"]["broken_none"])
        st["grabbed"] = clock(world)[0]
        rng = random.Random(f"{camp.seed}:coffee:{clock(world)[0]}")
        return [{"kind": "coffee_grabbed", "text": rng.choice(rules()["lines"]["coffee_grab"])}], 0
    if not view["broken"]:
        raise ValueError(rules()["why"]["fixed"])
    if choice == "leave":
        st["left"], st["grumpy"] = day_key(world), camp.week
        return [say("coffee_left")], 0
    if choice != "fix" or who not in view["fixers"] + view["call"]:
        raise ValueError(view["why"] or rules()["why"]["broken_none"])
    events = []
    if who in view["call"]:  # they walk over from wherever they are
        world.positions[who] = rules()["room"]
        events.append(say("coffee_called", who=camp._name(who)))
    st["fixed"], st["grumpy"] = day_key(world), -1
    events.append(say("coffee_fixed", who=camp._name(who)))
    effects = [{"kind": "morale", "who": "squad", "amount": int(c["fix"]["morale"])},
               trust(who, c["fix"]["trust"], rules()["whys"]["coffee"])]
    return events + apply(camp, effects, ctx), int(c["fix"]["slots"])


def line(event: dict) -> str:
    return event.get("text", "")

