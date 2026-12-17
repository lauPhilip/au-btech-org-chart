"""Save and restore a campaign, including a battle in progress.

Kept apart from ``campaign.py`` so the campaign stays short. A save is plain
JSON. Fields added after the first release (tiredness, readiness, the
debrief counts, stories, shocks, training and the product) are optional, so older saves still load.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from . import canteen_battle, stories
from .battle import Battle

if TYPE_CHECKING:
    from .campaign import Campaign
    from .campaign_content import CampaignSpec

# Fields copied as they are, and the ones older saves may not have.
FIELDS = ("roster", "squad", "week", "location", "unlocked", "heads_beaten",
          "history", "avoided", "not_now", "talk", "result")
NEWER = ("fatigue", "readiness", "stats", "stories", "shocks", "training", "product")


def to_dict(camp: "Campaign") -> dict:
    version, internal, gauss = camp.rng.getstate()
    pending = None
    if camp.pending:
        pending = {"mode": camp.pending["mode"], "id": camp.pending["id"],
                   "battle": camp.pending["battle"].to_dict()}
    return {
        "seed": camp.seed, "rng": [version, list(internal), gauss],
        "roster": {k: dict(v) for k, v in camp.roster.items()},
        "squad": list(camp.squad), "week": camp.week, "location": camp.location,
        "unlocked": list(camp.unlocked), "heads_beaten": list(camp.heads_beaten),
        "history": [dict(h) for h in camp.history], "avoided": list(camp.avoided),
        "not_now": dict(camp.not_now), "talk": dict(camp.talk) if camp.talk else None,
        "result": camp.result, "pending": pending,
        "fatigue": dict(camp.fatigue), "readiness": camp.readiness,
        "stats": {k: dict(v) if isinstance(v, dict) else v for k, v in camp.stats.items()},
        "stories": copy.deepcopy(camp.stories), "shocks": copy.deepcopy(camp.shocks),
        "training": copy.deepcopy(camp.training), "product": copy.deepcopy(camp.product),
    }


def from_dict(cls: type, data: dict, spec: "CampaignSpec") -> "Campaign":
    camp = cls(spec, data["seed"])
    version, internal, gauss = data["rng"]
    camp.rng.setstate((version, tuple(internal), gauss))
    for key in FIELDS:
        setattr(camp, key, data[key])
    camp.readiness = int(data.get("readiness", spec.readiness["start"]))
    camp.fatigue = dict(data.get("fatigue") or {})
    camp.stats = dict(data.get("stats") or {})
    camp.stories = copy.deepcopy(data.get("stories") or {})  # older saves have none
    camp.shocks = copy.deepcopy(data.get("shocks") or {})
    camp.training = copy.deepcopy(data.get("training") or {})  # tasks and workshops
    camp.product = copy.deepcopy(data.get("product") or {})  # no brief: one readiness number
    if data.get("pending"):  # older saves have no battle in them
        saved = data["pending"]
        battle = Battle.from_dict(camp.spec.content, saved["battle"])
        stories.prepare(camp, battle)
        canteen_battle.restore(battle)  # friction eased at lunch
        camp.pending = {"mode": saved["mode"], "id": saved["id"], "battle": battle}
    return camp
