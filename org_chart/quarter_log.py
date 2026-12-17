"""What the end-of-quarter debrief needs, written down while the quarter is played.

The campaign calls three small hooks: after every encounter (the AGM too),
when the player walks away from a problem and when they pitch to a colleague.
Everything goes into ``camp.stats["quarter"]``, so it travels with the save
as plain JSON. A save from before the debrief has no log; ``debrief.py`` then
falls back to the campaign's history.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .types import Discipline

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign

KEYS = ("encounters", "avoided", "readiness", "pitches")


def log(camp: "Campaign") -> dict:
    """The quarter's log, created on first use. Older saves get an empty one."""
    book = camp.stats.setdefault("quarter", {})
    for key in KEYS:
        book.setdefault(key, [])
    return book


def _point(camp: "Campaign") -> None:
    """Note the product's readiness at this week."""
    log(camp)["readiness"].append([camp.week, camp.readiness])


def encounter(camp: "Campaign", battle: "Battle", mode: str, key: str) -> None:
    """Call once a finished encounter has been scored."""
    moves = camp.spec.content.moves
    disc: dict[str, int] = {}
    risky = 0
    for member in battle.squad:
        for mid, n in member.used.items():
            d = moves[mid].discipline.value
            disc[d] = disc.get(d, 0) + n
            risky += n if moves[mid].risky else 0
    hits = [e["effectiveness"] for e in battle.log if e["kind"] == "move" and e["damage"]]
    won_types = {h["type"] for h in camp.history if h["result"] == "won"}
    reached = [p.type.value for p in battle.phases[: battle.phase + 1]]
    entry = {
        "mode": mode, "id": key, "week": camp.week, "result": battle.result,
        "types": reached, "squad": [c.spec.id for c in battle.squad], "disc": disc,
        "strong": sum(1 for x in hits if x > 1), "weak": sum(1 for x in hits if x < 1),
        "even": sum(1 for x in hits if x == 1), "risky": risky,
        "misfires": sum(1 for e in battle.log if e["kind"] == "misfire"),
        "compliance": any(c.discipline == Discipline.COMPLIANCE for c in battle.squad),
        "governed": bool(battle.safeguard),
        "pairs": [b.pair.id for b in battle.bonds],
        "tired_starts": sum(1 for e in battle.opening if e["kind"] == "tired_start"),
        **_who(battle),
        "fatigue": max(camp.fatigue.values(), default=0), "readiness": camp.readiness,
        # The most tired squad member going in: Nadia's care can bring everyone
        # back to 0 by the end, so the level after hides who started tired.
        "fatigue_in": int(camp.stats.get("going_in", 0)),
    }
    if mode == "agm":  # which of the board's rounds were types the player dodged
        dodged = set(camp.avoided) - won_types
        entry["rounds"] = [p.type.value for p in battle.phases]
        entry["dodged_rounds"] = [t for t in entry["rounds"] if t in dodged]
    log(camp)["encounters"].append(entry)
    _point(camp)


def _who(battle: "Battle") -> dict:
    """Who misfired, landed a strong hit or ran out of morale, for lines that remember."""
    ids = {c.name: c.spec.id for c in battle.squad}

    def did(test) -> list[str]:
        return sorted({ids[e["who"]] for e in battle.log if e.get("who") in ids and test(e)})
    return {"misfired": did(lambda e: e["kind"] == "misfire"),
            "landed": did(lambda e: e["kind"] == "move" and e.get("effectiveness", 1) > 1
                          and e.get("damage")),
            "fainted": sorted(c.spec.id for c in battle.squad if c.fainted)}


def avoided(camp: "Campaign", problem_id: str, solved: bool) -> None:
    """Call when the player walks away from a problem."""
    problem = camp.spec.content.problems[problem_id]
    log(camp)["avoided"].append({"id": problem_id, "type": problem.type.value,
                                 "week": camp.week, "solved": solved})
    _point(camp)


def pitch(camp: "Campaign", cid: str, value: str, hit: bool) -> None:
    """Call for every pitch made to win a colleague over."""
    log(camp)["pitches"].append({"who": cid, "value": value, "hit": hit, "week": camp.week})


def outcome(camp: "Campaign", source: str, kinds: list[str]) -> None:
    """Call for every outcome applied between encounters (outcomes.py)."""
    log(camp).setdefault("outcomes", []).append({"source": source, "kinds": list(kinds),
                                                 "week": camp.week})
