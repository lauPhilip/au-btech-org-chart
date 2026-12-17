"""What a colleague remembers: the facts that memory lines are picked for.

``facts(scene, cid)`` reads a ``Scene`` (never the world or the campaign) and
returns the conditions that hold for one speaker right now, each with the
slot values its lines need: their last encounter, the bench, tiredness,
being new on the team, their story, the week's shock, the office event, the
season on the heath, the time of day, quarter pressure, the heads won over
and how ready the product is. It is pure and uses no random numbers.

A condition is a plain name, such as ``fight_won`` or ``season_snow``. Lines
for it live under ``remember`` in a colleague's ``dialogue_colleagues*.yaml``
entry and under ``anyone`` in ``dialogue_memory.yaml``. A line may also be
``{text, needs: [...]}``, said only while every condition it needs holds,
which is how later conditions such as tone or trust can be added.
"""

from __future__ import annotations

from typing import NamedTuple

NUMBERS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
           "ten", "eleven", "twelve", "thirteen"]
SEASONS = (("season_snow", 5), ("season_rain", 9), ("season_spring", 99))
# Personal: about the speaker, outranks their mood lines, said at most twice per fact.
PERSONAL = {"fight_won", "fight_lost", "head_won", "head_lost", "misfired", "strong_hit",
            "fainted", "benched", "tired", "exhausted", "new_recruit", "story_progress",
            "story_done", "shock_customer_cancels", "shock_machine_breaks", "shock_off_sick",
            "shock_data_leak", "shock_budget_review"}
# Ambient: about the office, mixed in lightly and never used up.
AMBIENT = {"story_active", "season_snow", "season_rain", "season_spring", "time_morning",
           "time_evening", "pressure_early", "pressure_late", "heads_none", "heads_some",
           "heads_all", "ready_low", "ready_high", "trust_cold", "trust_wary", "trust_warm",
           "trust_loyal"}
# How strongly memory lines are picked, against 4 for the speaker's mood lines.
WEIGHTS = {"personal": 12, "office": 3, "pressure": 1.5, "ambient": 1}
RECENT_WEEKS = 2  # an encounter is still on someone's mind this many weeks later
BENCH_WEEKS = 2  # weeks without an encounter before someone feels benched
LOW_READY_FROM = 6  # low readiness is only worth a worry from this campaign week


class Fact(NamedTuple):
    name: str  # the condition
    key: str  # what the talk memory counts, so a personal fact is not told forever
    values: dict  # slot values for its lines
    personal: bool


def conditions(office_ids=()) -> set[str]:
    """Every condition a line may be written for."""
    return PERSONAL | AMBIENT | {f"office_{e}" for e in office_ids}


def words(n: int) -> str:
    return NUMBERS[n] if 0 <= n < len(NUMBERS) else str(n)


def _last_fight(scene, cid: str) -> tuple[int, dict] | None:
    for i in range(len(scene.encounters) - 1, -1, -1):
        e = scene.encounters[i]
        if cid in e.get("squad", ()) and e.get("mode") in ("problem", "head"):
            return i, e
    return None


def _fight(scene, cid: str, words_: dict) -> list[Fact]:
    found = _last_fight(scene, cid)
    if not found or found[1].get("week", 0) < scene.camp_week - RECENT_WEEKS:
        return []
    i, e = found
    won = "won" if e.get("result") == "won" else "lost"
    if e["mode"] == "head":
        head = words_["heads"][e["id"]]  # {problem} too, for the lines below
        out = [Fact(f"head_{won}", f"fight:{i}:{cid}", {"head": head, "problem": head}, True)]
    else:
        out = [Fact(f"fight_{won}", f"fight:{i}:{cid}",
                    {"problem": words_["problems"][e["id"]]}, True)]
    values = out[0].values
    for field, name in (("misfired", "misfired"), ("landed", "strong_hit"),
                        ("fainted", "fainted")):
        if cid in e.get(field, ()):
            out.append(Fact(name, f"{name}:{i}:{cid}", values, True))
    return out


def _bench(scene, cid: str) -> list[Fact]:
    if cid not in scene.roster:
        return []
    found = _last_fight(scene, cid)
    since = found[1].get("week", 0) if found else scene.joined.get(cid, 0)
    weeks = scene.camp_week - since
    if weeks < BENCH_WEEKS:
        return []
    return [Fact("benched", f"bench:{cid}:{weeks}", {"weeks": words(weeks)}, True)]


def _team(scene, cid: str, name_of) -> list[Fact]:
    out = []
    tired = scene.fatigue.get(cid, 0)
    if cid in scene.roster and tired >= 2:
        name = "exhausted" if tired >= 3 else "tired"
        out.append(Fact(name, f"{name}:{cid}:{scene.camp_week}", {}, True))
    joined = scene.joined.get(cid)
    if cid in scene.roster and joined is not None and scene.camp_week - joined <= 1:
        out.append(Fact("new_recruit", f"new:{cid}", {}, True))
    stage = scene.stories.get(cid)
    if cid in scene.roster and stage:
        out.append(Fact(f"story_{stage}", f"story:{cid}:{stage}", {}, stage != "active"))
    for shock in scene.shocks:
        sick = shock.get("who")
        if sick == cid:
            continue
        values = {"who": name_of(sick)} if sick else {}
        out.append(Fact(f"shock_{shock['id']}", f"shock:{shock['id']}:{cid}", values, True))
    return out


def _office(scene) -> list[Fact]:
    out = []
    if scene.office:
        out.append(Fact(f"office_{scene.office['id']}", "", {}, False))
    season = next(name for name, last in SEASONS if scene.week <= last)
    out.append(Fact(season, "", {}, False))
    if scene.slot in ("morning", "evening"):
        out.append(Fact(f"time_{scene.slot}", "", {}, False))
    if scene.weeks_left > 8:
        out.append(Fact("pressure_early", "", {}, False))
    elif scene.weeks_left <= 3:
        out.append(Fact("pressure_late", "", {}, False))
    beaten = len(scene.heads_beaten)
    if beaten >= 3:
        out.append(Fact("heads_all", "", {}, False))
    elif beaten:
        out.append(Fact("heads_some", "", {}, False))
    elif scene.camp_week >= 5:
        out.append(Fact("heads_none", "", {}, False))
    if scene.readiness is not None and scene.roster:
        if scene.readiness < 40 and scene.camp_week >= LOW_READY_FROM:
            out.append(Fact("ready_low", "", {}, False))
        elif scene.readiness >= 75:
            out.append(Fact("ready_high", "", {}, False))
    return out


def facts(scene, cid: str, words_: dict, name_of) -> list[Fact]:
    """Every condition that holds for ``cid`` now, personal ones first.

    ``words_`` is the ``words`` table of dialogue_shared.yaml and ``name_of``
    turns a colleague id into a name; both are passed in to keep this pure."""
    out = _fight(scene, cid, words_) + _bench(scene, cid) + _team(scene, cid, name_of)
    band = getattr(scene, "trust", {}).get(cid, "neutral")  # how much they trust you (trust.py)
    trusted = [Fact(f"trust_{band}", "", {}, False)] if band != "neutral" else []
    return out + trusted + _office(scene)


def holds(scene, cid: str, words_: dict, name_of) -> set[str]:
    return {f.name for f in facts(scene, cid, words_, name_of)}
