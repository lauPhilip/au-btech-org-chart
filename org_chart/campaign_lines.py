"""Written lines for every campaign event.

Like ``lines.py`` for battles, these are the fallback voice the game shows
whenever live AI lines are slow, over their allowance or missing. Battle
events fall through to ``lines.line``, so a front end can read one stream.
"""

from __future__ import annotations

from . import lines as battle_lines
from .product import label as product_label

PITCH_WORDS = {
    "purpose": "what the product means for the people who use it",
    "pay": "the bonus if the product makes the fair",
    "flexibility": "working when and where suits them",
    "growth": "what they will learn and where it leads",
}

TEMPLATES = {
    "start": "Your first day at Klods & Co. {who} is with you. "
             "You have {weeks} weeks until the spring trade fair.",
    "visit": "You head to the {room}.",
    "problem_here": "{problem} is waiting here.",
    "squad": "Your squad: {names}.",
    "meet": "You sit down with {who}, {role}. You have {pitches} pitches.",
    "hint": "{who} {hint}. (Pitches left: {left}.)",
    "opener": "{who} is in a chatty mood and {hint}.",
    "not_now": "{who} says not now. Try again in a couple of weeks.",
    "pitch_tone": "{who} {reason}. (Pitches left: {left}.)",
    "recruited": "{who} is in! They join the team at level {level}.",
    "joined_squad": "{who} joins your squad.",
    "benched": "Your squad is full, so {who} waits on the bench for now.",
    "avoided": "You walk away from {problem}. The board will remember.",
    "time": "Week {week} is done. {left} weeks to the trade fair.",
    "quarter_over": "The quarter is over. The board calls the AGM.",
    "xp": "{who} gains {xp} experience.",
    "level_up": "{who} reaches level {level}.",
    "promoted": "{who} is promoted to {rank} and learns {move}.",
    "head_beaten": "{head} is won over.",
    "unlocked": "The {room} is open to you now.",
    "agm_won": "The board signs off. Your product is going to the spring trade fair!",
    "agm_lost": "The board is not convinced. The product misses the fair this year.",
    "eased": "{who}'s {move} took some of the tiredness off the squad.",
    "team_breathes": "With crunch week behind them, the whole team gets to breathe.",
}

READINESS_WHY = {
    "solved": "{what} is solved", "head": "{what} backs the product",
    "lost": "the encounter was lost", "avoided": "you walked away from {what}",
    "task": "{what}", "early": "the board likes a team that is ready early",
    "feature": "{what} was added", "cut": "{what} was cut",
}


def line(event: dict) -> str:
    """Turn one campaign or battle event into a sentence."""
    kind = event["kind"]
    if kind == "pitch":
        if event.get("text"):  # a pitch in your own words (pitches.py)
            return f"You: “{event['text']}”"
        return f"You pitch {PITCH_WORDS[event['value']]} to {event['who']}."
    if kind == "debrief":
        if event["result"] == "won":
            return f"Debrief: {event['problem']} is behind you."
        return f"Debrief: {event['problem']} got the better of you this time."
    if kind == "avoided" and event.get("solved"):
        return f"You leave {event['problem']} for another day. You have solved it before."
    if kind == "time" and event["left"] == 1:
        return f"Week {event['week']} is done. One week to the trade fair."
    if kind == "time" and not event["left"]:
        return f"Week {event['week']} is done."
    if kind == "readiness":
        what = event["what"]
        what = "the " + what[4:] if what.startswith("The ") else what
        why = READINESS_WHY[event["why"]].format(what=what)
        if event.get("qualities"):  # with a brief: the product qualities that moved (product.py)
            why += "; " + ", ".join(f"{product_label(q).lower()} {v:+d}" for q, v in event["qualities"].items())
        if not event["change"]:
            return f"The product holds at {event['value']}% ready ({why})."
        if event["change"] > 0:
            return (f"The product is {event['value']}% ready for the fair "
                    f"(+{event['change']}: {why}).")
        return f"The product slips to {event['value']}% ready ({event['change']}: {why})."
    if kind in ("tired", "rested"):
        verb = "are" if event["many"] else "is"
        if kind == "tired":
            return f"{event['who']} {verb} tired now. A week on the bench would help."
        return f"{event['who']} {verb} rested again after time on the bench."
    if kind in ("visit", "unlocked"):
        event = {**event, "room": event["room"].lower()}
    template = TEMPLATES.get(kind)
    return template.format(**event) if template else battle_lines.line(event)


def lines(events: list[dict]) -> list[str]:
    return [text for text in (line(e) for e in events) if text]


def debrief(camp) -> list[str]:
    """One closing line each for the pairs, the team's tiredness and the product."""
    from .readiness import band
    from .relationships import load_pairs
    out = []
    pairs = camp.stats.get("pairs", {})
    if pairs:
        top = max(pairs, key=lambda p: (pairs[p], p))
        pair = load_pairs()[top]
        times = "once" if pairs[top] == 1 else f"{pairs[top]} times"
        kind = "worked together" if pair.kind == "synergy" else "clashed"
        out.append(f"{pair.name} came up most: the pair {kind} {times} this quarter.")
    else:
        out.append("No pairs shared a squad this quarter. Some colleagues work better together.")
    peak, starts = camp.stats.get("peak", 0), camp.stats.get("tired_starts", 0)
    if not starts:
        out.append("Nobody went into an encounter tired. The rota worked.")
    else:
        word = camp.spec.fatigue["labels"][max(int(k) for k in camp.spec.fatigue["labels"]
                                               if int(k) <= peak)].lower()
        out.append(f"Colleagues started tired {starts} times, and at worst someone was {word}.")
    out.append(f"The product reached the AGM {camp.readiness}% ready: {band(camp)['meaning']}")
    return out
