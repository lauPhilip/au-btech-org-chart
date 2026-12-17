# Trust

People at Klods & Co. are not interchangeable resources. Each colleague keeps a running sense of how much they trust the project lead, and that number changes with how the player treats them: the tone of a conversation, a long spell on the bench, being picked for a fight that matters, a promise kept in a small task, lunch together or being ignored. This page is the contract for anything that wants to read or move trust, including the canteen, the Friday bar and birthdays.

## The scale

Trust runs from -100 to 100. A colleague starts where `org_chart/content/trust.yaml` puts them, which follows their personality: Søren is sceptical and starts at -10, Amira is warm and starts at 15, and most people sit near zero. The number is grouped into five bands, which are what the player sees.

| Band | From | What it means |
| --- | --- | --- |
| Cold | -100 | keeps their distance and may decline to talk |
| Wary | -50 | is not sure about you yet |
| Neutral | -15 | takes you as they find you |
| Warm | 15 | likes working with you |
| Loyal | 50 | would go out on a limb for you |

## The contract

```python
from org_chart import trust

trust.level(camp, "kasper")        # -> int, -100..100 (the start value if never met)
trust.label(camp, "kasper")        # -> "Cold" | "Wary" | "Neutral" | "Warm" | "Loyal"
trust.at_least(camp, "kasper", "warm")
events = trust.change(camp, "kasper", 5, "you asked how the model was really going")
trust.meet(camp, "soren")          # the player has met Søren: show his trust from now on
trust.view(camp)                   # what the browser gets as state.trust
```

`change` clamps one change to the `limit` in `trust.yaml` (25) and the total to -100..100, and returns a list of events. A rise gives `trust_up`, a fall gives `trust_down`, and crossing into another band adds `trust_band`. Each event carries its written line as `text` (from `lines` in `trust.yaml`), so `campaign_lines.line(event)` always gives a sentence such as "Kasper trusts you a little more (+5): you asked how the model was really going." Write `why` so it finishes that sentence in lower case. A change that moves nothing returns an empty list. Every real change is recorded in the quarter log under `trust` with the colleague, the amount, the reason, the week and the new level, and the final debrief names who ended the quarter trusting the player most and who drifted furthest.

The values live in `camp.stats["trust"]` as a flat map from colleague id to number, so they travel with the save as plain JSON. A save from before trust existed has no map and everyone simply starts at their start value. A colleague is "met" once they have a stored value: recruiting talks, a colleague coming over on the map and the player walking up to someone all call `meet`, and any `change` stores a value too.

## As an outcome

Tasks, workshops, scenes and branching conversations change trust through the outcomes contract (docs/training.md), like everything else between encounters:

```python
outcomes.apply(camp, [{"kind": "trust", "who": "freja", "amount": -6,
                       "why": "you called a meeting about a one-line fix"}],
               {"source": "convo:freja_meetings"})
```

`who` is one colleague id, recruited or not, or `"squad"` for everyone in the active squad. `why` is required. An amount above the limit is refused before anything is applied. From the browser the same effect goes through the `outcome` action of `web/play.py`.

## What trust changes, and what changes it

Most trust moves in conversation: the tone of each thing the player says (docs/personalities.md), the endings of branching conversations (docs/conversations.md), lunch tables, coffee and the Friday bar in the canteen. `org_chart/trust_effects.py` adds the rest, with its numbers in `trust.yaml` under `effects`. Everyone in the squad who acted in a won encounter gains 2 ("you picked them and it paid off"). Anyone left out of an encounter after three weeks on the bench loses 2 ("four weeks on the bench"). A good call on a colleague's small task is a promise kept and gains 2.

Trust matters back. A Loyal squad member starts encounters 5 morale up (it shows when they are tired), backs the player in front of the board, which makes the AGM 3% easier, and adds a true tip about the next problem when asked how they are. Someone Cold keeps their distance: they never come over on the map, they give the player only one thing to say before See you later, and when the player tries to recruit them they hear one pitch fewer. A pitch at exactly the intensity they like adds 3 trust as they join, and one that is two steps off costs 2.

In a bad quarter (an encounter lost, or readiness under 35) from week three, the colleague with the lowest trust at or below -70 asks for a word: a `notice_warning` event, a "Thinking of leaving" tag on their Team card, and a warning conversation, `staying_on`, offered first when the player talks to them. Asking what would make them stay and meaning it can win 25 trust back. If their trust is still at or below -50 at the next encounter in a later week, they hand in their notice (`handed_notice`) and leave the team for the rest of the quarter; above -50 the notice is withdrawn. It never happens to the last colleague on the team. Each of these events has a written line in `trust.yaml`.

A bot that plays four hundred quarters without talking to anyone wins the AGM 92 times with these effects and 92 times without, since it never makes anyone Loyal or Cold. As bounds, the same bot with everyone Loyal from the start wins 121 times (35.5% of encounters against 33.1%), and with everyone at -75 it wins 86 times while about six colleagues a quarter hand in their notice.

## In the browser

Every snapshot of `web/play.py` carries `state.trust`, a map from colleague id to `{level, label, band, meaning, recruited}` for every recruited and met colleague. The Team cards and the dialogue panel read it to show a small meter and the band's label.
