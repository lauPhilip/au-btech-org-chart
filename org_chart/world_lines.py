"""Written lines for every event of the roaming world.

Like ``lines.py`` for battles, these are the fallback voice: the game shows
them whenever a live AI line is slow, over its allowance or unusable.
"""

from __future__ import annotations

TEMPLATES = {
    "time": "Week {week}, {day} {slot}.",
    "moved": "{who} is now {where}.",
    "met": "{who} joins {together} {where}.",
    "appeared": "{who} has arrived {where}.",
    "left": "{who} has left the building.",
    "walked_in": "You are now {where}.",
    "empty_room": "Nobody is here right now.",
    "problem_here": "{who} is here. This could turn into an encounter.",
}

NOTICED = {
    "seek_lowest_morale": "{who} has noticed {target_name} has gone quiet, and goes to find them.",
    "shadow": "{who} spots {target_name} working with nobody checking, and heads over.",
    "on_flag": "{who} has a reason to be elsewhere and heads off.",
}

FLAGS = {
    "backlog": "{who} hears the backlog is growing and goes to see for themselves.",
    "visitors": "{who} hears there are visitors and goes to say hello.",
    "budget_meeting": "{who} has a budget meeting coming up and goes to check the books.",
    "audit_week": "{who} knows the auditor is in and goes to get the files ready.",
}

MOODS = {
    "focused": ("{who} settles into some focused work.", "{who} is here, focused on work."),
    "chatty": ("{who} is in a chatty mood.", "{who} is here and happy to chat."),
    "busy": ("{who} is suddenly very busy.", "{who} is here, but busy."),
    "stressed": ("{who} looks stressed.", "{who} is here and looks stressed."),
}

KINDS = set(TEMPLATES) | {"noticed", "mood_changed", "found"}


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def line(event: dict) -> str:
    """Turn one world event into a sentence."""
    kind = event["kind"]
    if kind == "noticed":
        template = FLAGS.get(event.get("flag", ""), NOTICED.get(event["drive"], ""))
        return template.format(**event)
    if kind in ("mood_changed", "found"):
        changed, found = MOODS.get(event["mood"], ("{who} is {mood}.", "{who} is here."))
        return (changed if kind == "mood_changed" else found).format(**event)
    if kind == "met":
        return TEMPLATES["met"].format(together=_names(event["others"]), **event)
    template = TEMPLATES.get(kind)
    return template.format(**event) if template else ""


def lines(events: list[dict]) -> list[str]:
    return [text for text in (line(e) for e in events) if text]
