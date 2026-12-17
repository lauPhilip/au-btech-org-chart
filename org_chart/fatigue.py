"""Tiredness and rotation across the quarter.

Everyone who goes into an encounter gets more tired, and more so if they
carried the fight or ran out of morale. Everyone on the bench rests for each
week the encounter takes. Tired colleagues start the next encounter with less
morale. All the numbers are in ``campaign.yaml`` under ``fatigue``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .relationships import names

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign


def points(camp: "Campaign", cid: str) -> int:
    return int(camp.fatigue.get(cid, 0))


def label(camp: "Campaign", pts: int) -> str:
    labels = camp.spec.fatigue["labels"]
    return labels[max(int(k) for k in labels if int(k) <= pts)]


def penalty(camp: "Campaign", pts: int) -> int:
    """Starting morale a colleague with ``pts`` tiredness loses."""
    t = camp.spec.fatigue
    return min(pts, int(t["max"])) * int(t["morale_per_point"])


def tired_map(camp: "Campaign") -> dict[str, int]:
    """Morale to take off each squad member before an encounter."""
    return {cid: penalty(camp, points(camp, cid)) for cid in camp.squad
            if points(camp, cid)}


def note_start(camp: "Campaign", battle: "Battle") -> None:
    """Count who started tired and which pairs worked, and note how tired the
    most tired squad member is going in, for the final debrief."""
    stats = camp.stats
    stats["going_in"] = max((points(camp, c.spec.id) for c in battle.squad), default=0)
    stats["tired_starts"] = stats.get("tired_starts", 0) + sum(
        1 for e in battle.opening if e["kind"] == "tired_start")
    pairs = stats.setdefault("pairs", {})
    for bond in battle.bonds:
        pairs[bond.pair.id] = pairs.get(bond.pair.id, 0) + 1


def after_encounter(camp: "Campaign", battle: "Battle", weeks: int) -> list[dict]:
    """Make the squad more tired and rest the bench. Returns events."""
    t, before = camp.spec.fatigue, dict(camp.fatigue)
    fought = {c.spec.id: c for c in battle.squad}
    change = {cid: 0 for cid in camp.roster}
    for cid, c in fought.items():
        change[cid] += int(t["per_encounter"])
        if sum(c.used.values()) >= int(t["busy_turns"]):
            change[cid] += int(t["busy"])
        if c.fainted:
            change[cid] += int(t["fainted"])
        change[cid] = min(change[cid], int(t.get("max_gain", change[cid])))
    for cid in camp.roster:
        if cid not in fought:
            change[cid] -= int(t["rest_per_week"]) * weeks
    events = []
    for c in fought.values():
        for mid, n in c.used.items():
            target = t.get("rest_moves", {}).get(mid)
            if not target:
                continue
            for _ in range(n):
                if target == "squad":
                    for cid in fought:
                        change[cid] -= 1
                else:
                    worst = max(fought, key=lambda cid: (before.get(cid, 0) + change[cid]))
                    change[worst] -= 1
            events.append({"kind": "eased", "who": c.name,
                           "move": camp.spec.content.moves[mid].name})
    if battle.result == "won" and any(p.type.value in t.get("solved_rest", [])
                                      for p in battle.phases):
        for cid in camp.roster:
            change[cid] -= 1
        events.append({"kind": "team_breathes"})
    top, tired_at = int(t["max"]), int(t["tired_at"])
    for cid, d in change.items():
        camp.fatigue[cid] = max(0, min(top, before.get(cid, 0) + d))
    camp.stats["peak"] = max([camp.stats.get("peak", 0), *camp.fatigue.values()])
    name = camp._name
    tired = [name(c) for c in fought if before.get(c, 0) < tired_at <= camp.fatigue[c]]
    rested = [name(c) for c in camp.roster
              if c not in fought and before.get(c, 0) > 0 and not camp.fatigue[c]]
    if tired:
        events.append({"kind": "tired", "who": names(tired), "many": len(tired) > 1})
    if rested:
        events.append({"kind": "rested", "who": names(rested), "many": len(rested) > 1})
    return events
