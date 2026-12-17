"""What trust does, and what moves it between conversations.

Trust (trust.py) is changed here by how the player uses people: picking
someone for an encounter that is won, leaving them on the bench for weeks, a
good call on their small task. It also matters back: a Loyal squad member
starts encounters a little higher and backs the player at the AGM, and in a
bad quarter someone whose trust has fallen very low asks for a word, and if
nothing changes by the next encounter, hands in their notice and leaves the
team (never the last colleague, never in the first weeks). The numbers are in
``content/trust.yaml`` under ``effects``. Pure and free of dice.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import quarter_log, trust

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign


def rules() -> dict:
    return trust.rules()["effects"]


def _say(kind: str, **fields) -> dict:
    return {"kind": kind, **fields, "text": trust.rules()["lines"][kind].format(**fields)}


def loyal(camp: "Campaign", ids) -> list[str]:
    return [c for c in ids if c in camp.roster and trust.band(camp, c)["id"] == "loyal"]


def start(camp: "Campaign", battle: "Battle", mode: str) -> None:
    """Loyal squad members go in a little higher, and back you at the AGM."""
    events = []
    for c in battle.squad:
        if c.spec.id in loyal(camp, [c.spec.id]):
            up = c.change_morale(int(rules()["loyal_morale"]))
            if up:
                events.append(_say("loyal_start", who=c.name, morale=up))
            if mode == "agm":
                events.append(_say("loyal_agm", who=c.name))
    battle.opening += events
    battle.log += events


def agm_scale(camp: "Campaign") -> float:
    return float(rules()["loyal_agm"]) if loyal(camp, camp.squad) else 1.0


def _benched_weeks(camp: "Campaign", cid: str) -> int:
    book = quarter_log.log(camp)
    fights = [e["week"] for e in book["encounters"] if cid in e.get("squad", ())]
    joined = [p["week"] for p in book["pitches"] if p["who"] == cid and p["hit"]]
    return camp.week - max(fights + joined + [0])


def after_encounter(camp: "Campaign", battle: "Battle", mode: str) -> list[dict]:
    """Call after a finished encounter (not the AGM) is logged."""
    r, events = rules(), []
    if battle.result == "won":
        for c in battle.squad:
            if c.used:
                events += trust.change(camp, c.spec.id, r["picked"], "you picked them and it paid off")
    for cid in list(camp.roster):
        if cid not in camp.squad and _benched_weeks(camp, cid) >= r["bench_weeks"]:
            weeks = _benched_weeks(camp, cid)
            events += trust.change(camp, cid, r["benched"], f"{weeks} weeks on the bench")
    return events + _notice(camp, battle)


def _notice(camp: "Campaign", battle: "Battle") -> list[dict]:
    r, warned = rules(), camp.stats.setdefault("notice", {})
    bad = battle.result != "won" or camp.readiness < r["bad_readiness"]
    events = []
    for cid in list(warned):
        if cid not in camp.roster:
            warned.pop(cid)
        elif trust.level(camp, cid) > r["notice_clear"]:
            warned.pop(cid)
            events.append(_say("notice_withdrawn", who=camp._name(cid), id=cid))
        elif camp.week > warned[cid] and len(camp.roster) > 1:
            warned.pop(cid)
            events.append(_say("handed_notice", who=camp._name(cid), id=cid))
            _leave(camp, cid)
    if bad and camp.week >= r["notice_from_week"] and len(camp.roster) > 1:
        low = [c for c in camp.roster if c not in warned and trust.level(camp, c) <= r["notice_at"]]
        if low:
            cid = min(low, key=lambda c: (trust.level(camp, c), c))
            warned[cid] = camp.week
            events.append(_say("notice_warning", who=camp._name(cid), id=cid))
    return events


def _leave(camp: "Campaign", cid: str) -> None:
    camp.roster.pop(cid, None)
    camp.squad = [c for c in camp.squad if c != cid] or [next(iter(camp.roster))]
    quarter_log.log(camp).setdefault("left", []).append({"who": cid, "week": camp.week})


def warned(camp: "Campaign") -> list[str]:
    """Colleagues thinking of leaving: the warning conversation is offered to them."""
    return [c for c in camp.stats.get("notice", {}) if c in camp.roster]
