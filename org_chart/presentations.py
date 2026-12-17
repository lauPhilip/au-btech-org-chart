"""Presentations: a short talk at the lectern, in rounds of argument cards.

In the meeting room the player presents to colleagues (once a week) with one
colleague from the squad; at the AGM the opening presentation to the board
comes before the battle. Each round offers two or three argument cards, and
the audience mood (-2 to +2) moves by how well the chosen card fits this
audience. Cards can need a discipline in the squad, and some look at how the
quarter has gone. Named people interrupt with a hard question.

Like the battle, this is pure and seeded: the same seed, squad and choices
always give the same talk, and every step returns a list of event dicts with
a written line (``line``). All data is in ``content/presentations.yaml``.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from .campaign import Campaign


@lru_cache(maxsize=1)
def spec() -> dict:
    path = resources.files("org_chart").joinpath("content", "presentations.yaml")
    data = yaml.safe_load(path.read_text("utf-8"))
    for cid, card in data["cards"].items():
        card["id"] = cid
    return data


def clamp(value: int, low: int = -2, high: int = 2) -> int:
    return max(low, min(high, int(value)))


# -- fit ----------------------------------------------------------------------

def context(camp: "Campaign") -> dict:
    """What the audience can see of the quarter: the squad's disciplines, the
    product's readiness and how many problem types you walked away from."""
    names = camp.spec.content.colleagues
    ctx = {"disciplines": sorted({names[c].discipline.value for c in camp.squad}),
           "readiness": int(camp.readiness), "avoided": len(set(camp.avoided))}
    from . import product, product_debrief
    if product.active(camp):  # the product's qualities, for the cards that need a brief
        ctx.update(brief=True, weak=len(product.weak_spots(camp)), words=product_debrief.words(camp))
    return ctx


def unlocked(item: dict, ctx: dict) -> bool:
    if item.get("needs") == "brief":  # a card about the product (product.py)
        return bool(ctx.get("brief"))
    return not item.get("needs") or item["needs"] in ctx["disciplines"]


def context_fit(kind: str | None, ctx: dict) -> int:
    rules = spec()["context"]
    if kind == "readiness":
        steps = sorted(rules["readiness"], key=lambda b: b["from"])
        return [b for b in steps if b["from"] <= ctx["readiness"]][-1]["fit"]
    if kind == "product":  # readiness, and the board catches any quality it values that is weak
        return context_fit("readiness", ctx) + int(rules["product"]["weak"]) * min(1, ctx.get("weak", 0))
    if kind == "avoided":
        a = rules["avoided"]
        return a["clean"] if not ctx["avoided"] else a["each"] * ctx["avoided"]
    return 0


def fit(item: dict, audience: str, ctx: dict) -> int:
    """How well a card or an answer lands with ``audience``, from -2 to +2."""
    likes = spec()["audiences"][audience]["likes"]
    raw = likes.get(item.get("tag"), 0) * int(item.get("power", 1))
    return clamp(raw + context_fit(item.get("context"), ctx))


# -- the talk -------------------------------------------------------------------

@dataclass
class Talk:
    topic: str
    presenter: str  # a colleague id from the squad
    seed: int
    mood: int = 0
    round: int = 0
    ask_at: list = field(default_factory=list)  # rounds followed by a question
    questions: list = field(default_factory=list)  # question ids, in order
    question: int | None = None  # index into questions while one is waiting
    asked: int = 0
    played: list = field(default_factory=list)  # card ids
    done: bool = False

    @property
    def audience(self) -> str:
        return spec()["topics"][self.topic]["audience"]

    @property
    def stages(self) -> list[str]:
        return spec()["audiences"][self.audience]["stages"]

    def rng(self, what: str) -> random.Random:
        return random.Random(f"{self.seed}:present:{self.topic}:{what}")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Talk":
        return cls(**data)


def start(topic: str, presenter: str, presenter_name: str, ctx: dict, seed: int = 0) -> tuple[Talk, list[dict]]:
    data = spec()
    if topic not in data["topics"]:
        raise ValueError(f"unknown topic {topic!r}")
    talk = Talk(topic, presenter, int(seed), mood=int(data["mood"]["start"]))
    aud = talk.audience
    pool = [q for q in data["questions"] if q["audience"] == aud and (ctx.get("brief") or not q.get("brief"))]
    n = min(int(data["audiences"][aud]["questions"]), len(pool), len(talk.stages) - 1)
    draw = talk.rng("questions")
    talk.questions = [q["id"] for q in draw.sample(pool, n)]
    talk.ask_at = sorted(draw.sample(range(1, len(talk.stages)), n))
    title = data["topics"][topic]["title"]
    return talk, [{"kind": "present_start", "title": title, "audience": aud,
                   "presenter": presenter_name, "mood": talk.mood}]


def offer(talk: Talk, ctx: dict) -> list[dict]:
    """The two or three cards for this round. Cards a squad discipline unlocks
    are always offered; the rest are drawn with the talk's seed."""
    if talk.done or talk.question is not None:
        return []
    stage = talk.stages[talk.round]
    cards = [c for c in spec()["cards"].values() if c["stage"] == stage]
    special = sorted((c for c in cards if c.get("needs") and unlocked(c, ctx)), key=lambda c: c["needs"] != "brief")[:2]
    plain = [c for c in cards if not c.get("needs")]
    draw = talk.rng(f"offer:{talk.round}")
    chosen = special + draw.sample(plain, max(0, min(len(plain), 3 - len(special))))
    draw.shuffle(chosen)
    return chosen


def _question(talk: Talk) -> dict:
    qid = talk.questions[talk.question]
    return next(q for q in spec()["questions"] if q["id"] == qid)


def answers(talk: Talk, ctx: dict) -> list[dict]:
    if talk.question is None:
        return []
    q = _question(talk)
    out = [a for a in q["answers"] if unlocked(a, ctx)]
    talk.rng(f"answers:{q['id']}").shuffle(out)
    return out


def _move(talk: Talk, amount: int) -> int:
    m = spec()["mood"]
    before = talk.mood
    talk.mood = clamp(talk.mood + amount, m["min"], m["max"])
    return talk.mood - before


def _next(talk: Talk) -> list[dict]:
    """After a card or an answer: a question, the next round, or the end."""
    if talk.question is None and talk.round in talk.ask_at and talk.asked < len(talk.questions):
        talk.question = talk.asked
        talk.asked += 1
        q = _question(talk)
        return [{"kind": "present_question", "speaker": q["speaker"], "role": q.get("role", ""),
                 "portrait": q.get("portrait", ""), "text": q["text"]}]
    talk.question = None
    talk.round += 1
    if talk.round < len(talk.stages):
        return []
    talk.done = True
    res = result(talk)
    return [{"kind": "present_end", "mood": talk.mood, "label": res["label"]}]


def play(talk: Talk, card_id: str, ctx: dict) -> list[dict]:
    """Play one argument card."""
    card = next((c for c in offer(talk, ctx) if c["id"] == card_id), None)
    if card is None:
        raise ValueError("that card is not on the table right now")
    f = fit(card, talk.audience, ctx)
    talk.played.append(card_id)
    moved = _move(talk, f)
    says = card["says"].format(**ctx["words"]) if card.get("needs") == "brief" else card["says"]
    events = [{"kind": "present_card", "card": card_id, "label": card["label"], "says": says,
               "fit": f, "change": moved, "mood": talk.mood}]
    return events + _next(talk)


def answer(talk: Talk, index: int, ctx: dict) -> list[dict]:
    """Answer the question that is waiting, by its place in ``answers``."""
    options = answers(talk, ctx)
    if not 0 <= index < len(options):
        raise ValueError("there is no question waiting for that answer")
    a = options[index]
    f = fit(a, talk.audience, ctx)
    moved = _move(talk, f)
    events = [{"kind": "present_answer", "text": a["text"], "fit": f, "change": moved, "mood": talk.mood}]
    talk.question = None
    talk.round += 1
    if talk.round >= len(talk.stages):
        talk.done = True
        events.append({"kind": "present_end", "mood": talk.mood, "label": result(talk)["label"]})
    return events


def result(talk: Talk) -> dict:
    return dict(spec()["results"][str(talk.mood)])


# -- the campaign -----------------------------------------------------------------

def _record(camp: "Campaign") -> dict:
    return camp.stats.setdefault("presentations", {"weeks": [], "given": 0})


def why_not(camp: "Campaign") -> str:
    """Why the meeting-room talk cannot be given now, or ""."""
    if camp.result:
        return "The quarter is over."
    if camp.talk or camp.pending:
        return "Finish what you are doing first."
    if camp.week in _record(camp)["weeks"]:
        return "You have already presented this week. Try again next week."
    return ""


def topic_for(camp: "Campaign") -> str:
    """This week's meeting-room topic, the same every time you ask."""
    topics = sorted(t for t, v in spec()["topics"].items() if v["audience"] == "colleagues")
    return random.Random(f"{camp.seed}:topic:{camp.week}").choice(topics)


def finish(camp: "Campaign", talk: Talk) -> tuple[list[dict], list[dict]]:
    """Score a finished talk. Returns (events, outcome effects). The meeting
    room hands back effects for ``outcomes.apply``; the AGM opening sets the
    board's modifier for the AGM battle (``agm_scale``)."""
    if not talk.done:
        raise ValueError("the presentation is not over yet")
    res, rec = result(talk), _record(camp)
    rec["given"] = rec.get("given", 0) + 1
    if talk.audience == "board":
        camp.stats["agm_opening"] = {"mood": talk.mood, "scale": float(res["agm"])}
        pct = round((1 - float(res["agm"])) * 100)
        how = "easier" if pct > 0 else "harder" if pct < 0 else "no easier and no harder"
        return [{"kind": "agm_opening", "mood": talk.mood, "scale": float(res["agm"]),
                 "how": how, "pct": f"{abs(pct)}%"}], []
    rec["weeks"] = sorted(set(rec["weeks"]) | {camp.week})
    effects = [{"kind": "xp", "who": talk.presenter, "amount": int(res["xp"])}]
    if res["morale"]:
        effects.append({"kind": "morale", "who": "squad", "amount": int(res["morale"])})
    if res["readiness"]:
        effects.append({"kind": "readiness", "amount": int(res["readiness"]), "why": spec()["lines"]["why"]})
    return [], effects


def agm_scale(camp: "Campaign") -> float:
    """How the opening presentation scales the AGM: 1.0 if none was given."""
    return float(camp.stats.get("agm_opening", {}).get("scale", 1.0))


def agm_lines(camp: "Campaign") -> list[dict]:
    """The AGM battle's opening line for how the opening presentation landed."""
    if "agm_opening" not in camp.stats:
        return []
    pct = round((1 - agm_scale(camp)) * 100)
    how = "easier" if pct > 0 else "harder" if pct < 0 else "no easier and no harder"
    text = spec()["lines"]["agm_remembered"].format(how=how, pct=f"{abs(pct)}%")
    return [{"kind": "agm_remembered", "pct": pct, "text": text.replace(" (0%)", "")}]


def line(event: dict) -> str:
    """The written line for a presentation event."""
    lines = spec()["lines"]
    kind = event["kind"]
    if kind == "present_end":
        return lines[kind].format(mood_word=lines["mood_word"][str(event["mood"])], **event)
    if kind == "agm_opening" and event["how"].startswith("no "):
        return lines[kind].format(**event).replace(" (0%)", "")
    return lines[kind].format(**event)


def reaction(fit_value: int) -> str:
    return spec()["lines"]["react"][str(clamp(fit_value))]
