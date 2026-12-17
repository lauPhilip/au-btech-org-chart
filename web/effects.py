"""What the player learns and is given: the notebook filled in from battles,
and what a conversation hands back (see docs/dialogue.md).

``web/talk.py`` returns effects as plain data and never changes the game.
The map sends the ones that belong to the campaign session here: a morale
boost for the next encounter, a type-chart cell for the notebook, or a value
the player now knows a colleague cares about. Recruiting, facing and
avoiding are ordinary ``play.py`` actions, so the map calls those directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from org_chart import trust
from org_chart.approach import load_rules
from org_chart.types import CHART, Discipline, ProblemType


@dataclass
class Extras:
    boosts: dict = field(default_factory=dict)  # colleague id -> morale for the next encounter
    values: dict = field(default_factory=dict)  # colleague id -> the value the player heard
    intro: str = ""  # the guided first encounter: "", "done" or "skipped" (web/intro.py)
    breaks: dict = field(default_factory=dict)  # canteen breaks taken (web/canteen.py)

    def to_dict(self) -> dict:
        return {"boosts": dict(self.boosts), "values": dict(self.values), "intro": self.intro,
                "breaks": dict(self.breaks)}

    @classmethod
    def from_dict(cls, data: dict | None) -> "Extras":
        data = data or {}
        return cls(dict(data.get("boosts", {})), dict(data.get("values", {})),
                   str(data.get("intro", "")), dict(data.get("breaks", {})))


def apply(s, effects: list[dict]) -> list[str]:
    """Apply effects to the session ``s``; returns a short line for each."""
    lines, said = [], load_rules().effects
    names = s.camp.spec.content.colleagues
    for fx in effects:
        kind = fx.get("type")
        if kind == "morale" and fx.get("who") in s.camp.roster:
            who, amount = fx["who"], int(fx.get("amount", 0))
            s.extras.boosts[who] = s.extras.boosts.get(who, 0) + amount
            s.morale[who] = min(100, s.morale.get(who, 100) + amount)
            # A tired colleague starts encounters with less morale (fatigue.py):
            # the chat takes off as much tiredness as the boost is worth.
            per = int(s.camp.spec.fatigue["morale_per_point"]) or 1
            if s.camp.fatigue.get(who):
                s.camp.fatigue[who] = max(0, s.camp.fatigue[who] - max(1, amount // per))
            lines.append(said["morale"].format(who=names[who].name))
        elif kind == "matchup":
            d, t = Discipline(fx["discipline"]), ProblemType(fx["problem_type"])
            if CHART[d][t] == fx["effectiveness"]:  # only true facts go in the notebook
                s.notebook[f"{d.value}|{t.value}"] = fx["effectiveness"]
                lines.append(said["matchup"].format(discipline=d.label, problem_type=t.label))
        elif kind == "trust" and fx.get("who") in names:  # how a tone landed (dialogue_tone.py)
            lines += [e["text"] for e in trust.change(s.camp, fx["who"], int(fx["amount"]), fx["why"])]
        elif kind == "value" and fx.get("who") in names:
            s.extras.values[fx["who"]] = fx["value"]
            lines.append(said["value"].format(who=names[fx["who"]].name, value=fx["value"]))
    return lines


def boost(s, battle) -> None:
    """Give the squad the morale they were promised for this encounter."""
    for c in battle.squad:
        amount = s.extras.boosts.pop(c.spec.id, 0)
        if amount:
            c.change_morale(amount)


def learn(s, battle, events: list[dict], ptype: str) -> None:
    """Fill the notebook from what the player saw: how hard each move landed,
    and which colleagues a problem hit harder."""
    content = battle.content
    by_move = {m.name: m.discipline.value for m in content.moves.values()}
    by_name = {c.spec.name: c.discipline.value for c in battle.squad}
    for e in events:
        if e["kind"] == "move" and e["damage"]:
            s.notebook[f"{by_move[e['move']]}|{ptype}"] = e["effectiveness"]
        elif e["kind"] == "attack" and e.get("weak"):
            s.notebook[f"{by_name[e['who']]}|{ptype}"] = 0.5
        elif e["kind"] == "phase":
            ptype = e["type"]
