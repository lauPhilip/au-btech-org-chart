"""Written lines for every battle event.

These are the game's fallback voice. When live AI lines are added later, the
game will still show these whenever the AI is slow, over its daily allowance
or gives a bad answer, so the game never depends on a network call.
"""

from __future__ import annotations

EFFECT_WORDS = {2.0: " It landed hard.", 0.5: " It barely registered.", 1.0: ""}

TEMPLATES = {
    "swap": "{who} steps in.",
    "misfire": "{who}'s {move} misfired and hit {victim} (-{morale} morale). "
               "Nobody checked the output.",
    "heal": "{who} takes a breather (+{morale} morale).",
    "heal_squad": "The whole squad feels heard (+{morale} morale each).",
    "cleanse": "The squad shakes off the burnout.",
    "safeguard": "{move} puts governance in place. AI moves cannot misfire now.",
    "thaw": "The freeze is lifted. {move} is back on the table.",
    "backlog_cleared": "The backlog is cleared.",
    "credibility_restored": "Your squad's credibility is restored.",
    "solved": "{problem} is solved.",
    "phase": "Next up: {problem}.",
    "won": "Encounter won.",
    "lost": "The whole squad has run out of morale. Encounter lost.",
    "undercut": "Your pitch looks expensive now (credibility {credibility:.0%}).",
    "outage": "{who} is stuck in the outage for {turns} turns.",
    "freeze": "Budget freeze: {move} is locked until Finance answers it.",
    "backlog": "The backlog grows ({backlog} extra).",
    "burnout": "Burnout spreads through the squad.",
    "burnout_blocked": "People got there first. The burnout does not spread.",
    "burnout_tick": "{who} is burning out (-{morale} morale).",
    "faint": "{who} has had enough for today.",
    "wait": "Nobody is free to act this turn.",
    "tired_start": "{who} is still tired from last week and starts on {morale} morale.",
    "regen": "{helper} checks in on {who} (+{morale} morale).",
    # Stories and shocks (stories.py, shocks.py) carry their written line from YAML.
    "story_progress": "{text}",
    "story_done": "{text}",
    "story_agm": "{text}",
    "shock": "{text}",
    "shock_resolved": "{text}",
    "shock_over": "{text}",
    "shock_eased": "{text}",
    # Outcomes of tasks, workshops and scenes (outcomes.py, training.yaml).
    "boosted": "{text}",
    "dampened": "{text}",
    "wearied": "{text}",
    "breather": "{text}",
    "matchup": "{text}",
    "fight_queued": "{text}",
    "value_revealed": "{text}",
    "lesson": "{text}",
    # Workshops, mentoring and the AGM rehearsal (training.py).
    "mentored": "{text}",
    "practice_over": "{text}",
    "agenda": "{text}",
    # The AGM remembers the opening presentation; a scene lost to a reload is forfeited.
    "agm_remembered": "{text}",
    "forfeit": "{text}",
    # Personal quirks at the start of an encounter (personalities.py).
    "quirk": "{text}",
    # Trust (trust.py, trust.yaml).
    "trust_up": "{text}",
    "trust_down": "{text}",
    "trust_band": "{text}",
    # The board at the AGM (board.py, board.yaml).
    "agm_comment": "{text}",
    # What trust does (trust_effects.py).
    "loyal_start": "{text}",
    "loyal_agm": "{text}",
    "notice_warning": "{text}",
    "notice_withdrawn": "{text}",
    "handed_notice": "{text}",
    # The canteen (canteen.py, canteen_social.py, canteen_battle.py, canteen.yaml).
    **{kind: "{text}" for kind in (
        "lunch_table", "lunch_alone", "pair_eased", "pair_strained", "pair_softened", "pair_sharpened",
        "coffee_fixed", "coffee_left", "coffee_called", "coffee_grabbed", "coffee_grumpy",
        "football", "friday_week", "unhappy_hint", "drink", "birthday_cake", "birthday_missed")},
    # The product (product.py, product_events.py, product.yaml, product_events.yaml).
    **{kind: "{text}" for kind in (
        "product_brief", "product_feature", "product_cut", "product_milestone", "product_decision",
        "product_decided", "customer", "customer_met", "customer_left")},
}


def line(event: dict) -> str:
    """Turn one event into a sentence."""
    kind = event["kind"]
    if kind == "move":
        if not event["damage"]:
            return f"{event['who']} uses {event['move']}."
        return (f"{event['who']} uses {event['move']}: scepticism -{event['damage']}."
                + EFFECT_WORDS.get(event["effectiveness"], ""))
    if kind == "attack":
        weak = " Their discipline is weak against this." if event["weak"] else ""
        return (f"{event['problem']} uses {event['attack']}. "
                f"{event['who']} loses {event['morale']} morale.{weak}")
    if kind == "misfire" and event["victim"] == event["who"]:
        return (f"{event['who']}'s {event['move']} misfired and backfired on them "
                f"(-{event['morale']} morale). Nobody checked the output.")
    if kind == "heal" and not event["morale"]:
        return f"{event['who']} is already fully rested."
    if kind == "regen" and event["helper"] == event["who"]:
        return f"{event['who']} takes a moment to breathe (+{event['morale']} morale)."
    if kind == "pair":
        how = "rub each other up the wrong way" if event["friction"] else "work well together"
        return f"{event['who']} {how}: {event['effect']}."
    if kind == "swap" and event.get("forced"):
        return f"{event['who']} has to step in."
    template = TEMPLATES.get(kind)
    return template.format(**event) if template else ""


def lines(events: list[dict]) -> list[str]:
    return [text for text in (line(e) for e in events) if text]
