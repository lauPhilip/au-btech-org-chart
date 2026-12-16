# Working on Org Chart

## Contribution rules

- At most 2 files per commit.
- At most 7 commits per pull request.
- No file over 300 lines. If a file would pass 300, refactor or split it into new modules.
- Extend an existing test file before creating a new one. Create a new test file only when the existing one would pass 300 lines.
- Everything in the game is in English.

## Architecture

- `org_chart/types.py` holds the disciplines, problem types and the type chart. It must match the concept book.
- `org_chart/content/*.yaml` holds all game data. Keep game data out of Python.
- `org_chart/battle.py` is the player side of an encounter, and `org_chart/attacks.py` is how problems hit back. Both are pure, seeded and free of I/O, and every turn returns a list of event dicts.
- `org_chart/lines.py` holds the written fallback line for every event kind. A new event kind needs a line, and `test_every_event_has_a_line` checks this.
- Front ends (the terminal in `cli.py`, and later the browser) only read events and call `Battle.act`.

## Costs

No paid APIs. Live AI lines come only from Cloudflare Workers AI on the free plan, behind the written fallback lines.

## Balance

After changing a move's power or a problem's strength, run `pytest`. The balance test expects a squad that covers the problem to win at least 18 of 20 seeded games, and a squad that does not to lose at least 18 of 20.
