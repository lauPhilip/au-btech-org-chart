# Dialogue, overheard bubbles and office events

This is the guide for wiring the talking side of the office into the walkable map. All lines are written by hand in YAML, picked by seeded code, and always shown as written text. Nothing here needs a paid service, and nothing here changes the world or the campaign unless the front end chooses to apply an effect.

## Where things live

The lines are in `org_chart/content/`. `dialogue_colleagues.yaml` holds each colleague's openers and small talk by mood, `dialogue_shared.yaml` holds remarks about rooms, times, days, quarter pressure, reactions to recent events and rumours, `dialogue_relations.yaml` holds who gets on with whom and the two-line exchanges you overhear, `dialogue_world.yaml` holds the problem characters, the department heads, the reply options and their effects, and `office_events.yaml` holds the small events that keep the office lively. Every file is checked when it loads, so a line that names an unknown room, mood or template slot fails the tests instead of showing a stray brace in the game.

The code is split the same way. `dialogue_content.py` loads and checks the files, `dialogue_scene.py` takes a read-only snapshot of the world and campaign, `dialogue.py` picks lines, `dialogue_talk.py` runs the conversation steps and the overheard bubbles, and `office_events.py` schedules and runs office events. `web/talk.py` is the JSON bridge for the browser.

## Randomness that does not leak

Talking uses its own seeded stream, built from the game seed, the word "talk" and a call counter. It never touches `World.rng` or `Campaign.rng`, so a player who chats with everyone sees exactly the same world as one who talks to nobody. A small memory remembers the last thirty lines said anywhere and each speaker's own last four, so nobody repeats themselves while there is anything else to say. The memory is returned as `memory` on every bridge reply; keep it with the save and hand it back with `talk.restore(memory)` after loading. Overheard bubbles use a stream keyed on the slot, so asking twice in the same slot gives the same bubbles. Office events use a stream keyed on the week, so the same seed always gives the same week of cake.

## The bridge: web/talk.py

Every function takes one JSON string and returns one, like `play.py`. Register it in `web/python.js` next to `play`:

```js
const talk = caller(py.pyimport("talk"));   // after "import talk" in runPython
talk("approach", { who: "kasper" });
talk("reply", { who: "kasper", option: "how" });
talk("overheard", {});
talk("office", {});
```

By default the bridge reads the session that `play.py` holds, so the map does not need to pass any state. A request can instead carry `save` (the `save` object `play.py` returns), which is what the tests do. A request can also carry `recent`, a list of recent battle events, so that colleagues can react to a misfire. `who` is a colleague id (`kasper`), a roamer id (`ingrid`, `rival_rep`), a problem id (`legacy_erp`) or a head id (`cto`). The Python functions also accept `who` and `option` as extra arguments, as in `approach(state_json, "kasper")`.

| Function | When the map calls it | What it returns |
| --- | --- | --- |
| `approach` | a character notices the player and walks over first | opener lines, options, effects |
| `greet` | the player walks up to someone and presses Talk | a greeting, a remark, options |
| `reply` | the player picks an option | the answer, effects, the options left, `done` |
| `overheard` | after each slot of the office clock | `bubbles`: up to two exchanges across the site |
| `office` | after each slot of the office clock, or for a noticeboard | `now`, `today` and this `week`'s events |
| `restore` / `memory` | after loading, or when saving | the talk memory |

A conversation result looks like this:

```json
{"who": "kasper", "name": "Kasper", "audience": "outsider",
 "lines": [{"kind": "small_talk", "speaker": "kasper", "name": "Kasper",
            "text": "Oi! Over here. I've got something you'll want to see.",
            "key": "kasper.approach.1",
            "voice": {"kind": "small_talk", "speaker": "kasper", "mood": "confident"}}],
 "options": [{"id": "join", "text": "Have you got a minute? I'm putting a team together."},
             {"id": "news", "text": "Any news?"}, {"id": "leave", "text": "See you later."}],
 "effects": [], "done": false, "memory": {"...": "..."}}
```

Show each line's `text` in the dialogue panel or a bubble, and show `options` as buttons. When `done` is true or `options` is empty, close the panel. Overheard bubbles come as `{"room", "where", "key", "lines": [first, reply]}`; show the first line over the first speaker and the reply a moment later over the second.

## Who opens, and how

When the map's noticing mechanic brings someone over, call `approach`. A colleague who has not joined yet opens with an invitation to talk about the project, chosen from their own openers and from shared ones for their mood, and half the time adds a light hint about what they value, which is always their real value from `colleagues.yaml`. The options are Join, Any news? and See you later. A team member opens with a short line, and half the time offers a short exchange; with no options the panel can just show the line as a bubble. A problem character (Ingrid, the Brickworks Nord rep, or any problem id) opens with a challenge and offers Face it and Avoid it. A department head just greets.

When the player walks up and presses Talk, call `greet` instead. Colleagues answer with a personal greeting and then one remark, weighted towards fresh news (a head just won over, a problem beaten or lost, a problem avoided, a new recruit, someone burnt out, a misfire), their mood, a current office event and the people they get on or bicker with, and away from plainer remarks about the room, the time of day, the day of the week and how close the trade fair is.

The options for a team member are always "How are you holding up?" plus two of "What do you make of the next problem?", "How is everyone getting on?" and "Any news?", then "See you later." After a reply, the option just used is dropped from the list.

## Effects

Effects are plain data. The dialogue never applies them, so `campaign.py` is untouched; the map or a later integration step decides what to do.

| Effect | Comes from | Suggested use |
| --- | --- | --- |
| `{"type": "morale", "who", "amount": 10, "until": "next_encounter"}` | "How are you holding up?" to a stressed team member or one below 70 morale, at most once per colleague per campaign week | add to that colleague's starting morale in the next encounter |
| `{"type": "matchup", "discipline", "problem", "problem_type", "effectiveness", "notebook_key"}` | "What do you make of...?", a rumour, or asking a problem character a question | write `effectiveness` into the notebook at `notebook_key` (the same `discipline\|type` key `play.py` uses) |
| `{"type": "value", "who", "value"}` | a rumour, or an outsider's approach | mark the value as known on that colleague's card, or pre-select it as a pitch |
| `{"type": "recruit", "who", "chatty"}` | Join | call `play.do({action: "talk", who})`, which opens the pitch (the colleague must be in the player's room) |
| `{"type": "face", "problem"}` and `{"type": "avoid", "problem"}` | Face it and Avoid it | call `play.do({action: "face", problem})` or `{action: "avoid", problem}` |

Every matchup and value effect is true by construction, and the tests check them against `types.CHART` and `colleagues.yaml`.

## Office events and the world

The world moves on only by the office clock: walking into a room never ticks it. `web/clock.js` calls `play.do({action: "advance"})` once per slot of active map time (`clock.slot_seconds` in `web/floorplan.json`, 45 seconds), paused while a conversation, an encounter or the introduction is open, and stopped at Friday evening until an encounter spends the week. `advance` lives in `web/world_play.py`; it ticks the world, runs office events, moves any seeker one room nearer and may send a new one, and its replies carry the usual `bubbles` and `news`. Cooldowns and the once-a-day rule in `approach.yaml` count these slots.

`World.tick` accepts flags but has no way to pull people to a room, so `office_events.py` wraps it rather than changing `world.py`. In `world_play.py`'s `tick`, the integration is two lines:

```python
events = s.world.tick(s.morale, flags(s) + office_events.upcoming_flags(s.world))
events += office_events.apply(s.world)
```

`upcoming_flags` gives the flags of the slot the tick is about to enter, so roamers and drives see them in that tick; the visitor tour raises `visitors`, which already sends Amira and Mikkel to the sales floor. `apply` then announces the event, moves a seeded share of colleagues one room nearer to it (by discipline for the server reboot and the delivery), sets the mood of those who arrive (chatty for cake, busy for a fire drill) and adds the flags to `world.flags`. It returns ordinary `moved` and `mood_changed` events, with `drawn_by` set to the event id, plus `office_event` and `office_event_over`, whose written line is their `text`. It uses its own generator and leaves `World.rng` alone. A future `pull` input on `World.tick` (a room and a share per discipline) would let the world fold this into its own move step; until then the wrapper is enough.

There are nine events: cake in the canteen, a fire drill that empties the building to reception, a visitor tour on the sales floor, a broken coffee machine, a server reboot, the Friday bar, a birthday in the open office, a town hall and a granulate delivery. A working day has a 60 percent chance of one, and no event happens twice in a week.

## Voicing lines with the live AI

Each line carries `voice`, the structured fields `voice.js` sends to the Worker: `kind`, `speaker` (a colleague id or a problem id, both already on the Worker's allow-list) and, for colleagues, `mood` mapped to the Worker's moods (focused to confident, chatty to warm, busy to impatient, stressed to tense). The written `text` is always the fallback. Today `voice()` returns the written line straight away for these kinds, because they are not in `LIVE_KINDS`, so it is safe to call it on every line.

To voice them live later, the Worker would need three new kinds in `worker/src/prompt.js` and `LIVE_KINDS`: `small_talk` (any colleague or problem character, optional mood: "Make a short remark to the project lead"), `overheard` (a colleague, "Say something short to a colleague in the room") and `office_event` (no speaker needed, or a narrator). Given the free plan's daily allowance, the written lines should stay the default for overheard bubbles, which are frequent, and live lines are best kept for conversations the player starts.

## Adding lines

Add a line to the right list in the YAML and run `pytest`. Templates may use `{me}`, `{other}`, `{room}`, `{where}`, `{problem}`, `{head}`, `{weeks}`, `{day}`, `{slot}`, `{who}` and `{discipline}`, and in exchanges `{a}` and `{b}`; anything else fails the load. A line that starts with a slot is capitalised automatically, so "{problem} is done?" reads "The audit is done?".

## The guided first encounter

A new game offers a two-minute introduction (`web/intro.js`). Its lines are in `org_chart/content/intro.yaml`, one per step, with a `self` version for when the guide is the player's own starter and a `lost` version for a lost practice round. `web/intro.py` is its bridge (`script`, `start`, `act`, `finish`). The practice round is a softened `Battle` that the campaign never sees, so it spends no week and moves no readiness; `finish` stores `done` or `skipped` as `extras.intro` in the save, and the browser also remembers it in localStorage so a later new game does not offer it again. The Menu can replay it. While it runs, nobody comes over on the map and the office clock waits.
