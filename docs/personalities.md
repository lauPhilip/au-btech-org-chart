# Personalities

Every colleague at Klods & Co. works in their own way, and the game now says so out loud. `org_chart/content/personalities.yaml` gives each of the twelve colleagues two or three work-style traits, the kind of recruiting pitch they like, and one small battle quirk. `org_chart/personalities.py` reads the file, checks it when it loads, and offers the hooks below. The traits are written to match `docs/voices.md`: read a character's entry there before changing their traits.

## Who is who

| Colleague | Traits | Likes a pitch that is | Quirk |
| --- | --- | --- | --- |
| Jonas | Creative, Easy-going | medium | Calm under pressure: under 40 morale his moves hit 10% harder |
| Freja | Introverted, Focused | low | Heads-down: in an audit, left on the floor without a swap, 10% harder |
| Amira | People-pleaser, Optimistic | high | Sunny start: starts every encounter 5 morale up, never above full |
| Mikkel | Showman, Impulsive | high | Big entrance: his first move of an encounter hits 15% harder |
| Søren | Sceptical, Loyal | low | Seen it before: 10% harder against rival pitches |
| Lin | Analytical, Defensive | medium | The model warms up: from turn four her moves hit 10% harder |
| Mette | Cautious, Principled | low | By the book: 10% harder against shadow AI |
| Birgitte | Careful, Principled | low | Reads the small print: an undercut costs 20% less while she is on the floor |
| Rasmus | Practical, Blunt | medium | Knows the line: 10% harder against supply crises |
| Nadia | Caring, Perceptive | medium | Reads the room: 10% harder against a burnout wave |
| Kasper | Bold, Impatient | high | Bold when cornered: under 40 morale his risky AI moves hit 10% harder |
| Priya | Meticulous, Dry | low | Checks the inputs: her own AI moves misfire half as often |

## Tone

The player can say things in four tones: warm, direct, curious and joking. Each trait gives a small trust change for each tone, and a colleague's reaction is the sum over their traits, so the same sentence lands differently with different people. Being direct with Mette earns respect (+4), while being direct with Freja makes her withdraw (-3). A tone can depend on trust: for a sceptical person a joke is written as `{warm_plus: 4, otherwise: -3}`, so joking with Søren only lands once he trusts you at least Warm.

```python
personalities.tone_delta("freja", "direct", warm=False)   # -> -3
personalities.reaction("freja", -3)                       # -> "worried"
```

`reaction` turns a change into how the colleague's face shows it: `pleased` for +3 or more, `calm` in between, and for -2 or worse either `worried` (most of their traits withdraw) or `annoyed` (most of them bristle). The dialogue panel uses it to tint the speaker's portrait.

## Battle quirks

A quirk is written as effects, like the pairs in `relationships.yaml`, and the battle asks about it at the same fixed points: a move's power, the misfire chance, an undercut and the start of the encounter. `relationships.py` adds the colleague's own quirk to whatever the pairs give, so `battle.py` is untouched and no dice are rolled. The conditions a power quirk may carry are `risky_only`, `below` (their own morale), `settled` (their last turn was a move, not a swap in), `first_move`, `from_turn` and `against`. A `start_morale` quirk adds a `quirk` event to the encounter's opening with a written line.

Each quirk is small on purpose. A bot that plays four hundred quarters (four starters, a hundred seeds each) wins the AGM 92 times with quirks and 92 times without, and wins 33.1% of its encounters against 32.0%, so they flavour a squad without deciding a quarter. Freja's quirk was first a general 10% bonus for staying on the floor; it tipped the CTO fight so often that it moved the AGM rate by eight points, so it now applies only in audits. The balance tests in `tests/test_core.py` still pass.

## On Team cards

Every roster entry in the play snapshot has `person` (`traits`, `quirk` with `name` and `text`, and `pitch`) and `trust` (see docs/trust.md). The Team card shows a small trust meter with its label, the traits as tags and the quirk in one line, drawn by `web/people.js`.

## Recruiting in your own words

Winning someone over no longer means pressing a value label. The recruiting panel offers four real pitch lines, one for each value, from `org_chart/content/pitches.yaml`, written for the colleague's discipline: for a data person, growth can sound like "You'd own the data pipeline from day one, and the model that runs on it." Every line comes at one of three intensities, shown as a small tag: Low-key, Measured or Big sell. `org_chart/pitches.py` draws the intensities on a seeded stream and shuffles the order, so the panel is the same after a reload.

The value still decides, so `recruit.py` keeps its rules, its hints and its tests, and a bare value such as `"growth"` still works. A pitch id is `<value>:<intensity>` (`growth:medium`). Intensity matters on top: each colleague likes a pitch that is low, medium or high (the table above), and the right value said two steps away from that taste misses. Søren, who likes a low-key pitch, hears "This product could secure the factory for a decade" and "likes the idea, but it sounds too good to be true"; Mikkel hears a modest line and finds it flat. That miss costs a pitch and 2 trust, and the same value comes back at another intensity. The right value at exactly the right intensity adds 3 trust as they join. A value that was tried and wrong stays greyed out, and someone who is Cold towards the player hears one pitch fewer.
