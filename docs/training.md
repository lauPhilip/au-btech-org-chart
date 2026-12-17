# Training between encounters

Between encounters the player can do small things that still matter: answer a colleague who comes over with a work dilemma, sit at a desk PC and deal with an inbox or a spreadsheet, run a workshop at the meeting room whiteboard, rehearse in the boardroom or present to the company. All of these end the same way. They hand a list of effects, written as plain data, to one function, `org_chart/outcomes.py` `apply`, which changes the quarter, returns an event with a written line for each change and records the outcome in the quarter log for the debrief. This page is the contract for anyone who builds something that should change the quarter.

## The outcomes contract

```python
from org_chart import outcomes
events = outcomes.apply(camp, effects, ctx)
```

`effects` is a list of dicts. Each has a `kind` and the fields in the table. `ctx` is optional: it may carry `source` (a short id such as `task:kasper_chatbot` or `scene:pitch_town_hall`, kept in the quarter log), `title` (used as the reason for a readiness change that gives none), and the session's `boosts`, `notebook` and `values` dicts. Without those three the campaign keeps its own copies in `camp.training`. All effects are checked before any is applied, so a list with one bad effect changes nothing and raises `ValueError`.

| Effect | What it does | Event it returns |
| --- | --- | --- |
| `{"kind": "xp", "who", "amount"}` | experience for one colleague on the team, or `"who": "squad"`; may level them up or promote them | `xp`, and `level_up` or `promoted` |
| `{"kind": "morale", "who", "amount"}` | morale for the next encounter through the same boost a good conversation gives, `who` one colleague or `"squad"`, banked up to 30 | `boosted` or `dampened` |
| `{"kind": "fatigue", "who", "amount"}` | tiredness up (positive) or down (negative), at most 2 either way | `wearied` or `breather` |
| `{"kind": "readiness", "amount", "why"}` | moves the product's readiness by at most 10; `why` finishes the sentence "The product is 42% ready (+2: ...)" | `readiness` |
| `{"kind": "matchup", "discipline", "type"}` | writes the true cell of the type chart into the notebook; with `effectiveness` given and wrong, nothing happens | `matchup` |
| `{"kind": "story", "who", "step"}` | moves a colleague's personal story to `progress` or completes it with `done` (and its reward) | `story_progress` or `story_done` |
| `{"kind": "fight", "problem", "scale"}` | queues a real encounter with that problem at `scale` times its usual strength (0.3 to 1.2) | `fight_queued` |
| `{"kind": "reveal_value", "who"}` | the player now knows what that colleague cares about | `value_revealed` |
| `{"kind": "lesson", "id"}` | records a lesson for the debrief, once per quarter; the id is one of `lessons` in `training.yaml` or a task id, or the effect carries its own `text` | `lesson` |

Every event the module adds carries its written line as `text`, and `org_chart/lines.py` maps each kind to `"{text}"`, so `campaign_lines.line(event)` always gives a sentence. The lines live in `org_chart/content/training.yaml` under `lines`, with the limits under `outcomes`.

A queued fight is waiting in `camp.training["queued"]`. Start it with `outcomes.start_queued(camp)`, which returns a `Battle` like `Campaign.face` does and costs a week, gives experience and moves readiness like any encounter. Finish it with `camp.finish_encounter(battle)`.

## The browser bridge

`web/training.py` registers its handlers as actions of the campaign bridge, so the browser calls them with the `game.do` it already has, and every reply has the usual `state`, `events`, `lines` and `save`:

```js
game.do({ action: "outcome", source: "scene:town_hall", title: "the town hall talk",
          effects: [{ kind: "morale", who: "squad", amount: 10 },
                    { kind: "lesson", id: "promise_less" }] });
game.do({ action: "queued" });   // start the fight an outcome queued
```

`state.training.queued` is `null` or `{problem, name, scale}`; when it is set the front end should offer to face it straight away. Morale goes into `extras.boosts` (given to the squad when the next encounter starts), matchups into the notebook and values onto the colleague's card on the map. The outcome action is refused while a recruiting talk or an encounter is going on. `training.apply_outcome(json)` does the same for code that imports the module directly.

At the end of the quarter the final screen's debrief gets one line about the lessons picked up between encounters (`outcomes.debrief`).
