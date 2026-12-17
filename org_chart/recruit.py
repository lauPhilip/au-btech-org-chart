"""Winning colleagues over: a short negotiation of up to three pitches.

Every colleague values one thing: purpose, pay, flexibility or growth. A pitch
that names it wins them over. A wrong pitch earns a hint about what they do
care about, and after three misses they say "not now" for a couple of weeks.
A colleague in a chatty mood (see ``site.yaml``) opens with a free hint.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import quarter_log, trust
from .campaign_content import VALUES

if TYPE_CHECKING:
    from .campaign_content import CampaignSpec


class RecruitMixin:
    """Recruiting for ``Campaign``. Expects its fields and helpers."""

    spec: "CampaignSpec"

    def can_meet(self, cid: str) -> bool:
        return (cid in self.spec.colleague_rooms and cid not in self.roster
                and self.spec.colleague_rooms[cid] in self.unlocked
                and self.not_now.get(cid, 0) <= self.week)

    def meet(self, cid: str, chatty: bool = False) -> list[dict]:
        """Sit down with a colleague to win them over. A ``chatty`` colleague
        opens with the hint you would otherwise never hear."""
        self._check_open()
        if cid not in self.spec.content.colleagues:
            raise ValueError(f"unknown colleague {cid!r}")
        if cid in self.roster:
            raise ValueError(f"{self._name(cid)} is already on the team")
        self._need_room(self.spec.colleague_rooms[cid])
        if self.not_now.get(cid, 0) > self.week:
            raise ValueError(f"{self._name(cid)} said not now; try again in week "
                             f"{self.not_now[cid] + 1}")
        spec = self.spec.content.colleagues[cid]
        self.location = self.spec.colleague_rooms[cid]
        self.talk = {"who": cid, "misses": 0}
        trust.meet(self, cid)
        events = [{"kind": "meet", "who": spec.name, "role": spec.role,
                   "pitches": self.spec.pitches}]
        if chatty:
            events.append({"kind": "opener", "who": spec.name,
                           "hint": self.spec.hints[spec.values][-1]})
        return events + self._spend("meet")

    def pitch(self, value: str) -> list[dict]:
        """Pitch the project to the colleague you are talking to."""
        if self.result:
            raise RuntimeError(f"the quarter is over: {self.result}")
        if not self.talk:
            raise ValueError("you are not talking to anyone")
        if value not in VALUES:
            raise ValueError(f"pitch one of {VALUES}")
        cid = self.talk["who"]
        spec = self.spec.content.colleagues[cid]
        events = [{"kind": "pitch", "value": value, "who": spec.name}]
        quarter_log.pitch(self, cid, value, value == spec.values)
        if value == spec.values:
            self.talk = None
            return events + self._recruit(cid)
        misses = self.talk["misses"] = self.talk["misses"] + 1
        if misses >= self.spec.pitches:
            self.talk = None
            self.not_now[cid] = self.week + self.spec.not_now_weeks
            return events + [{"kind": "not_now", "who": spec.name}]
        hint = self.spec.hints[spec.values][misses - 1]
        return events + [{"kind": "hint", "who": spec.name, "hint": hint,
                          "left": self.spec.pitches - misses}]

    def _recruit(self, cid: str) -> list[dict]:
        level = self.spec.join_level(len(self.heads_beaten))
        self.roster[cid] = {"xp": self.spec.xp_for(level)}
        name = self._name(cid)
        events = [{"kind": "recruited", "who": name, "level": level}]
        if len(self.squad) < self.spec.max_squad:
            self.squad.append(cid)
            events.append({"kind": "joined_squad", "who": name})
        else:
            events.append({"kind": "benched", "who": name})
        return events
