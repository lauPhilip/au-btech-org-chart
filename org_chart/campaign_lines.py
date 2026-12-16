"""Written lines for every campaign event.

Like ``lines.py`` for battles, these are the fallback voice the game shows
whenever live AI lines are slow, over their allowance or missing. Battle
events fall through to ``lines.line``, so a front end can read one stream.
"""

from __future__ import annotations

from . import lines as battle_lines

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
}


def line(event: dict) -> str:
    """Turn one campaign or battle event into a sentence."""
    kind = event["kind"]
    if kind == "pitch":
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
    if kind in ("visit", "unlocked"):
        event = {**event, "room": event["room"].lower()}
    template = TEMPLATES.get(kind)
    return template.format(**event) if template else battle_lines.line(event)


def lines(events: list[dict]) -> list[str]:
    return [text for text in (line(e) for e in events) if text]
