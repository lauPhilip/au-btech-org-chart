"""Save and restore a battle in progress.

Kept apart from ``battle.py`` so the battle loop stays short. A saved battle
is plain JSON: the colleagues' state, the phase, every status and the random
generator's state, so a restored battle plays on exactly as the original
would have for the same actions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .battle import Battle
    from .content import Content

# Plain battle fields that are copied as they are.
FIELDS = ("seed", "scale", "phase", "scepticism", "turn", "active", "credibility",
          "frozen_move", "backlog", "safeguard", "burnout_guard", "shield", "result")


def to_dict(battle: "Battle") -> dict:
    version, internal, gauss = battle.rng.getstate()
    return {
        **{key: getattr(battle, key) for key in FIELDS},
        "phases": [p.id for p in battle.phases],
        "squad": [{"id": c.spec.id, "level": c.level, "morale": c.morale,
                   "out_turns": c.out_turns, "burnout": c.burnout, "used": dict(c.used)}
                  for c in battle.squad],
        "rng": [version, list(internal), gauss],
        "log": [dict(e) for e in battle.log],
        "opening": [dict(e) for e in battle.opening],
    }


def from_dict(cls: type, content: "Content", data: dict) -> "Battle":
    squad = [(c["id"], int(c["level"])) for c in data["squad"]]
    battle = cls.start(content, squad, list(data["phases"]), seed=data["seed"],
                       scale=data["scale"])
    for member, saved in zip(battle.squad, data["squad"]):
        member.morale, member.out_turns = saved["morale"], saved["out_turns"]
        member.burnout, member.used = saved["burnout"], dict(saved["used"])
    for key in FIELDS:
        setattr(battle, key, data[key])
    version, internal, gauss = data["rng"]
    battle.rng.setstate((version, tuple(internal), gauss))
    battle.log = [dict(e) for e in data["log"]]
    battle.opening = [dict(e) for e in data.get("opening", battle.opening)]
    return battle
