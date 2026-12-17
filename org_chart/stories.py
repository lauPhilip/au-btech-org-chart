"""Personal stories: every colleague wants one thing from the quarter.

A story has three beats. The colleague mentions it when you talk to them on
the team (``talk_line``), a progress beat comes when a looser condition
holds, and the story completes when its condition holds. Conditions are
small, generic checks on the encounter that just ended or streaks over weeks,
all written in ``content/stories.yaml``. Completing a story unlocks the
colleague's Lead move early (from level 7, see the YAML) or a level, a line at
the AGM and a note in the debrief. The checks never touch a random generator.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

from . import quarter_log
from .content import RANK_LEVELS, ColleagueSpec
from .types import Discipline, ProblemType

if TYPE_CHECKING:
    from .battle import Battle
    from .campaign import Campaign

KINDS = {"story_progress", "story_done", "story_agm"}
STAGES = ("active", "progress", "done")
CHECKS = {"won", "member", "members", "move_discipline", "move", "times", "no_move", "problem",
          "problem_type", "head", "no_misfire", "no_faint", "safeguard", "discipline",
          "discipline_any", "fought", "mode"}
STREAKS = {"kept_away": {"streak", "member", "rooms", "modes", "weeks"},
           "rested": {"streak", "fatigue_below", "weeks"}}
LEAD = RANK_LEVELS["lead"]


@dataclass(frozen=True)
class Story:
    id: str
    goal: str
    ask: str
    how: str
    progress: tuple
    complete: tuple
    beats: dict
    talk: dict
    agm: str
    debrief: str

    @property
    def streak(self) -> dict | None:
        return next((c for c in self.complete + self.progress if "streak" in c), None)


@lru_cache(maxsize=1)
def _rules() -> dict:
    path = resources.files("org_chart").joinpath("content", "stories.yaml")
    return yaml.safe_load(path.read_text("utf-8"))["reward"]


@lru_cache(maxsize=1)
def load_stories() -> dict[str, Story]:
    from .campaign_content import load_campaign
    path = resources.files("org_chart").joinpath("content", "stories.yaml")
    raw = yaml.safe_load(path.read_text("utf-8"))["stories"]
    out = {cid: Story(cid, s["goal"], s["ask"], s["how"], tuple(s["progress"]),
                      tuple(s["complete"]), dict(s["beats"]), dict(s["talk"]), s["agm"],
                      s["debrief"]) for cid, s in raw.items()}
    for story in out.values():
        for cond in story.progress + story.complete:
            validate(cond, load_campaign(), story.id)
        if set(story.talk) != set(STAGES) or set(story.beats) != {"intro", "progress", "done"}:
            raise ValueError(f"story {story.id}: needs talk lines and beats for every stage")
    if set(out) != set(load_campaign().content.colleagues):
        raise ValueError("every colleague needs a story")
    return out


def validate(cond: dict, spec, where: str) -> None:
    """Raise ``ValueError`` if a condition names a check or thing that does not exist."""
    c = spec.content
    allowed = STREAKS.get(cond.get("streak"), set()) if "streak" in cond else CHECKS
    if not cond or set(cond) - allowed:
        raise ValueError(f"{where}: bad condition {cond}")
    ids = [cond[k] for k in ("member",) if k in cond] + list(cond.get("members", []))
    known = [(ids, c.colleagues), ([cond[k] for k in ("move", "no_move") if k in cond], c.moves),
             ([cond["problem"]] if "problem" in cond else [], c.problems),
             ([cond["head"]] if "head" in cond else [], c.heads),
             (cond.get("rooms", []), spec.rooms)]
    for names, table in known:
        if any(n not in table for n in names):
            raise ValueError(f"{where}: unknown name in {cond}")
    discs = [cond[k] for k in ("move_discipline", "discipline") if k in cond]
    [Discipline(d) for d in discs + list(cond.get("discipline_any", []))]
    if "problem_type" in cond:
        ProblemType(cond["problem_type"])
    if cond.get("mode", "problem") not in ("problem", "head"):
        raise ValueError(f"{where}: mode is problem or head in {cond}")


# -- checking an encounter ---------------------------------------------------------

def matches(cond: dict, battle: "Battle", mode: str, key: str) -> bool:
    """True if every check in ``cond`` holds for the encounter just fought."""
    squad = {c.spec.id: c for c in battle.squad}
    reached = battle.phases[: battle.phase + 1]
    log = battle.log
    member = squad.get(cond.get("member", ""))
    used = member.used if member else {}
    moves = battle.content.moves
    tests = {
        "won": lambda v: (battle.result == "won") == v,
        "fought": lambda v: True,
        "mode": lambda v: mode == v,
        "member": lambda v: v in squad,
        "members": lambda v: all(m in squad for m in v),
        "move_discipline": lambda v: any(moves[m].discipline.value == v for m in used
                                         if m != "coffee_break"),
        "move": lambda v: used.get(v, 0) >= int(cond.get("times", 1)),
        "times": lambda v: True,
        "no_move": lambda v: not any(c.used.get(v) for c in battle.squad),
        "problem": lambda v: any(p.id == v for p in reached),
        "problem_type": lambda v: any(p.type.value == v for p in reached),
        "head": lambda v: mode == "head" and key == v,
        "no_misfire": lambda v: not any(e["kind"] == "misfire" for e in log),
        "no_faint": lambda v: not any(e["kind"] == "faint" for e in log),
        "safeguard": lambda v: battle.safeguard == v,
        "discipline": lambda v: any(c.discipline.value == v for c in battle.squad),
        "discipline_any": lambda v: any(c.discipline.value in v for c in battle.squad),
    }
    return all(tests[k](v) for k, v in cond.items())


def _breaks(cond: dict, camp: "Campaign", battle: "Battle", mode: str, key: str) -> bool:
    """True if this encounter breaks the streak in ``cond``."""
    if cond["streak"] == "rested":
        return any(v >= int(cond["fatigue_below"]) for v in camp.fatigue.values())
    if cond["member"] not in {c.spec.id for c in battle.squad}:
        return False
    rooms = camp.spec.head_rooms if mode == "head" else camp.spec.problem_rooms
    return mode in cond.get("modes", []) or rooms.get(key) in cond.get("rooms", [])


def _counts(cond: dict, camp: "Campaign", battle: "Battle", weeks_before: int) -> int:
    """Weeks this encounter adds to a streak: only weeks the member worked count."""
    if cond["streak"] == "kept_away" and cond["member"] not in {c.spec.id for c in battle.squad}:
        return 0
    return camp.week - weeks_before


def _holds(cond: dict, weeks: int, battle, mode, key, half: bool = False) -> bool:
    if "streak" in cond:
        need = int(cond["weeks"])
        return weeks >= (max(1, need // 2) if half else need)
    return matches(cond, battle, mode, key)


# -- the campaign hooks ------------------------------------------------------------

def after_encounter(camp: "Campaign", battle: "Battle", mode: str, key: str,
                    weeks_before: int) -> list[dict]:
    """Move every story on after an encounter. Call after tiredness is counted."""
    events: list[dict] = []
    for cid, story in load_stories().items():
        if cid not in camp.roster:
            continue
        st = camp.stories.setdefault(cid, {"stage": "active", "run": 0})
        if st["stage"] == "done":
            continue
        streak = story.streak
        if streak:
            st["run"] = 0 if _breaks(streak, camp, battle, mode, key) else (
                st.get("run", 0) + _counts(streak, camp, battle, weeks_before))
        weeks = st.get("run", 0)
        if any(_holds(c, weeks, battle, mode, key) for c in story.complete):
            events += _complete(camp, cid, story)
        elif st["stage"] == "active" and any(_holds(c, weeks, battle, mode, key, half=True)
                                             for c in story.progress):
            st["stage"] = "progress"
            events.append({"kind": "story_progress", "who": camp._name(cid),
                           "text": story.beats["progress"]})
    return events


def _complete(camp: "Campaign", cid: str, story: Story) -> list[dict]:
    st = camp.stories[cid]
    st["stage"], st["week"] = "done", camp.week
    quarter_log.log(camp).setdefault("stories", []).append({"who": cid, "week": camp.week})
    spec = camp.spec.content.colleagues[cid]
    level = camp.level(cid)
    if int(_rules()["lead_early_from"]) <= level < LEAD:
        st["lead"] = True
        move = camp.spec.content.moves[spec.moves["lead"]].name
        reward = f"{spec.name} unlocks the Lead move {move} early."
        extra = []
    else:
        nxt = camp.spec.levels.get(level + 1)
        reward = f"{spec.name} grows into the role."
        extra = camp._gain_xp(cid, nxt - camp.roster[cid]["xp"]) if nxt else []
    return [{"kind": "story_done", "who": spec.name, "reward": reward,
             "text": f"{story.beats['done']} {reward}"}] + extra


class _EarlyLead(ColleagueSpec):
    """A colleague who has their Lead move before level 10."""

    def moves_at(self, level: int) -> list[str]:
        known = super().moves_at(level)
        lead = self.moves["lead"]
        return known if lead in known else known[:-1] + [lead, known[-1]]


def prepare(camp: "Campaign", battle: "Battle") -> None:
    """Give colleagues whose story is done their Lead move in this battle."""
    for c in battle.squad:
        if camp.stories.get(c.spec.id, {}).get("lead") and c.level < LEAD:
            c.spec = _EarlyLead(**{f.name: getattr(c.spec, f.name) for f in fields(c.spec)})


def agm_lines(camp: "Campaign", battle: "Battle") -> list[dict]:
    """A line at the AGM for everyone in the squad whose story came true."""
    done = load_stories()
    return [{"kind": "story_agm", "who": c.name, "text": done[c.spec.id].agm}
            for c in battle.squad if camp.stories.get(c.spec.id, {}).get("stage") == "done"]


# -- reading -----------------------------------------------------------------------

def stage(camp: "Campaign", cid: str) -> str:
    return camp.stories.get(cid, {}).get("stage", "active")


def view(camp: "Campaign") -> dict:
    """One line and the progress for each story on the team, for the Team screen."""
    out = {}
    for cid, story in load_stories().items():
        if cid not in camp.roster:
            continue
        st = camp.stories.get(cid, {"stage": "active"})
        at = STAGES.index(st["stage"]) + 1
        item = {"goal": story.goal, "how": story.how, "stage": st["stage"], "beat": at,
                "beats": len(STAGES), "lead_early": bool(st.get("lead"))}
        if story.streak and st["stage"] != "done":
            need = int(story.streak["weeks"])
            item["weeks"], item["weeks_needed"] = min(need, st.get("run", 0)), need
        out[cid] = item
    return out


def talk_line(camp: "Campaign", cid: str) -> tuple[str, str] | None:
    """(key, line) for a team member to say about their story right now."""
    story = load_stories().get(cid)
    if not story or cid not in camp.roster:
        return None
    now = stage(camp, cid)
    return f"story.{cid}.{now}", story.talk[now][0]


def debrief(camp: "Campaign") -> list[str]:
    """A closing line for the stories that came true this quarter."""
    stories = load_stories()
    done = [cid for cid in camp.roster if stage(camp, cid) == "done" and cid in stories]
    told = [cid for cid in camp.roster if cid in stories]
    out = [stories[cid].debrief for cid in done]
    if told:
        out.append(f"{len(done)} of {len(told)} personal stories on the team came true.")
    return out
