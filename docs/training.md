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
| `{"kind": "trust", "who", "amount", "why"}` | moves how much a colleague (or `"squad"`) trusts the player by at most 25 either way; `why` finishes "... trusts you a little more: <why>" (docs/trust.md) | `trust_up` or `trust_down`, and `trust_band` when the label changes |
| `{"kind": "product", "quality", "amount", "why"}` | moves one product quality (appeal, quality, cost, safety or compliance) by at most 16 once a brief is picked, and the brief-weighted readiness with it; without a brief it moves readiness by a fifth of the amount (org_chart/product.py) | `readiness`, carrying the `qualities` that moved |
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

`state.training.queued` is `null` or `{problem, name, scale}`; when it is set the front end offers to face it straight away or later; a fight left for later waits with a button in the banner under the map. Morale goes into `extras.boosts` (given to the squad when the next encounter starts), matchups into the notebook and values onto the colleague's card on the map. The outcome action is refused while a recruiting talk or an encounter is going on. `training.apply_outcome(json)` does the same for code that imports the module directly.

At the end of the quarter the final screen's debrief gets one line about the lessons picked up between encounters (`outcomes.debrief`).

## Small tasks

Small tasks are short work dilemmas, written in `org_chart/content/tasks_*.yaml` (every file adds to one list, split by theme so no file grows past 300 lines) and run by `org_chart/tasks.py`. There are twenty-four, two for each colleague: Kasper wanting to plug the chatbot into customer data, Lin rounding up the fair forecast, Rasmus skipping the guard check on press four, Amira promising samples by Friday, Freja's four meetings about one bug, Nadia noticing that Priya has gone quiet, Birgitte and the AI vendor's clause 9.4, Søren and the cheaper uncertified granulate, Priya's duplicate customer, Jonas's beautiful connector that six-year-olds cannot press together, Mikkel's AI-designed brick that was designed on a napkin, Mette's access review, and more.

A task looks like this, with every field but `ask` required:

```yaml
kasper_chatbot:
  who: kasper                 # the colleague it is about (and who gains experience)
  where: data_corner          # a room id, or any
  screen: none                # none | inbox | sheet | chat | code | board
  title: The chatbot and the customer database
  hook: "Got five minutes? ..." # what they say when they bring it
  setup: ["...", "..."]       # the lines that set it up; {who} is their name
  choices:                    # two or three; at least one is good: true
    - id: connect
      text: Go on then, connect it.
      reply: "..."            # what happens next
      effects:                # the outcomes contract
        - {kind: fight, problem: shadow_chatbot, scale: 0.6}
  ask:                        # optional: shown first when a team member of this
    discipline: compliance    # discipline is in the room or the squad; {helper} is their name
    text: "Let's ask {helper} to look at it with you ..."
    reply: "..."
    effects: [...]
  teaches: Put governance around an AI system before it meets customer data, not after.
```

A task with a screen carries the content for the desk UI under a key named after the screen. These are kept small on purpose:

| Screen | Fields |
| --- | --- |
| `inbox` | `from`, `subject`, `body` (a list of paragraphs); the choices are the possible replies |
| `sheet` | `title`, `columns`, `rows` (lists of strings), `suspicious` ([row, column], counted from 0, of the one cell that is wrong), optional `note` |
| `chat` | `channel`, `messages` (each `{who, text}` with an optional `time`) |
| `code` | `file`, `diff` (lines starting with `+`, `-` or a space), optional `note` |
| `board` | `jobs` (each `{id, name, hours}`), `slots` (each `{id, name, capacity}`), optional `note` |

Choosing applies the choice's effects, gives the colleague 6 experience (14 for a good choice or the ask choice; numbers in `training.yaml` under `tasks`), records the task's lesson for the debrief and costs one slot of the office clock. Picking a task is seeded and never repeats one until the others that fit have been seen.

The browser calls three actions through `game.do`:

```js
game.do({ action: "task", id: "kasper_chatbot" });         // open a known task
game.do({ action: "task", room: "data_corner" });          // a seeded desk task for this room
game.do({ action: "task", room: "data_corner", screens: ["sheet"] });  // only some screens
game.do({ action: "choose", id: "kasper_chatbot", choice: "check" });
```

`task` returns `task`: `{id, who, name, role, portrait, discipline, title, hook, setup, screen, content, choices: [{id, text}], helper}`, where `content` is the screen block above and `helper` names the colleague behind an `ask` choice. Nothing changes until `choose`, which returns `result`: `{id, choice, good, reply, teaches}`, the applied `events` with their `lines`, and the world's events for the slot that passed. If `state.training.queued` is set afterwards, offer to face it now (`game.do({action: "queued"})`) or later; the desk offers both. Both actions are refused on Friday evening, when the working week is over. `web/training.py` also has `start_task(json)` and `choose(json)` for code that imports it directly.

Conversation tasks (screen `none`) come to the player on the map. When a team member comes over, or the player walks up to one, `web/talk.py` may add their hook line and a `task:<id>` option (60 percent of the time, at most one task a slot, seeded by the seed, the colleague and the slot). `web/site.js` hands that option to `web/tasks.js`, which runs the task in the dialogue panel. Desk tasks are drawn by the desk scene; `screenLines(task)` in `web/tasks.js` gives a plain text version of any screen, for a fallback or a screen reader.

To keep the product's readiness about encounters, what tasks add to readiness is capped at two points a campaign week (`readiness_per_week`); a setback from a careless choice is never capped.

## Workshops and mentoring

The whiteboard in the meeting room (`"train": "workshop"` on the thing in `web/floorplan.json`) opens a workshop panel (`web/train.js`). The player picks a problem type the squad has already faced, and the squad fights a practice round against that type's problem at 60 percent strength (`org_chart/training.py`, numbers in `training.yaml` under `workshops`). Everyone who acted gains 8 experience for a won workshop and 4 for a lost one, against 30 and 10 for a real encounter. Tiredness changes as after a fight, but the bench does not rest because no week passes. A workshop costs two slots of the office clock, can start no later than the afternoon, and there are at most two a week. It is not in the history, never moves readiness, never moves a personal story and draws its seed from the campaign seed and a counter, so practising never changes a real encounter. What the squad sees still goes into the notebook, because it is true. When a Lead and a less senior colleague of the same discipline are both in the workshop squad, the Lead mentors them: the junior gains 8 more experience and the result dialog says so.

## The AGM rehearsal and calling the AGM early

Once the boardroom is open, the board table offers a rehearsal, once a week on workshop terms (half a day, experience at the practice rate, tiredness, no readiness). It reveals the board's agenda, the three problem types `Campaign.agm_types` will bring in order, and runs one mock round against the first at half strength. After the first rehearsal the agenda stays on the board table's panel, kept up to date as the quarter changes it.

The same panel offers to call the AGM before week 13. A confirm step says what it is worth: three readiness for every unused week, at most fifteen (`early_agm`). Confirming marks the call (`agm_early`), and the readiness is added when the AGM actually starts in the same week, before the board's scepticism is set, so the presentation to the board still comes first. In the last week the board table simply calls the AGM as before.

The browser reaches all of this through `game.do`: `workshop` with a `type`, `rehearse`, `practice_act` with a `move` or `swap` for each turn of the practice fight (its last reply carries `result` and the events), `agm_early`, and `agm`. `state.training` carries `workshop` (`why`, `types` each with their own `why`, `mentors`, `blurb`), `rehearsal` (`why`, `agenda` once seen, `blurb`) and `early` (`why`, `weeks`, `bonus`, `confirm`). A practice fight is not saved. If the page is reloaded in the middle of one, loading the save forfeits it: it counts as one of the week's sessions, with no experience, no tiredness and no clock time. A presentation in progress is forfeited the same way (`web/present.py` `forfeit`): a meeting-room talk uses up the week's talk, and the board's opening counts as given with no view either way. Each forfeit has a written line in the reply to `load`.

## The canteen

The canteen has its own scenes (`web/canteen_scene.js`, `canteen_board.js`, `canteen_games.js`), run by `org_chart/canteen.py` and `canteen_social.py` and reached through `game.do` like everything else. Numbers and lines live in `content/canteen.yaml` and `content/canteen_voices.yaml`, and the state lives in `camp.training["canteen"]`, so it travels with the save. Every change goes through the outcomes contract above, trust included (docs/trust.md).

| Action | What it does | Cost |
| --- | --- | --- |
| `lunch_tables` | who sits at which of the four tables (the last is kept free) | none |
| `lunch_sit` with `table` | the old lunch restore, a line of table talk, trust with everyone at the table, sometimes a story beat, and the friction roll for a pair at one table | one slot, once a day |
| `coffee` with `choice` fix (and `who`), leave or grab | fix the broken machine (squad morale, trust with the fixer; a recruited engineer elsewhere walks over), leave it (the squad starts this week's encounter grumpy), or grab a coffee | fix one slot; grab once a slot |
| `football` with `partner`, `rival`, `score` | trust with your partner (more for each goal), a little with the rival, and a friction pair who play against each other get on better | one slot, once a day |
| `friday` | Friday evening only: up to four team members tell you their week, by trust band, with their story's latest beat; low trust gives an `unhappy_hint` event, marked `leaving` for anyone thinking of handing in their notice | none |
| `drink` with `who` | trust with one person at the Friday bar | once a week |
| `noticeboard` | this week's office events, shocks, true rumours, the Friday bar sign-up and job ads | none |
| `noted` with `who` | what someone says, once, about a birthday cake the player missed | none |

A friction pair who shared a table or a game carries a flag into the next encounter they share, read by `org_chart/canteen_battle.py`: their friction is halved, or made half as bad again, with an opening line in the battle log, and it survives a save in the middle of the fight. Birthday cake is checked after walking and after each slot of the clock (`web/canteen.py` `arrived`): be in the canteen on the day and the birthday colleague gains morale and trust; miss it and they notice, with a line for the next time you talk. `state.canteen` tells the map what the canteen offers right now.

## Balance

A simple bot that recruits everyone, rotates the most rested four in and always plays its strongest move won the AGM in 3 of 40 seeded quarters without training. The same bot with two workshops a week on the type it is about to face, the weekly rehearsal, three thoughtful tasks a week and the weekly proper break won 24 of 40; with workshops alone it won 13, with tasks alone 6, and choosing at random in the tasks (letting problems come to a head) won 3. Training helps, costs clock time and tiredness, and does not make the quarter safe.
