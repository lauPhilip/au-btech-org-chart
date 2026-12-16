# Org Chart

Org Chart is a turn-based company game about building cross-functional teams. You are the new project lead at Klods & Co., a fictional brick maker on the Jutland heath. To get a product to the spring trade fair, you walk the site, win colleagues over, and take on the problems a real company throws at a project: a surprise audit, a legacy ERP that goes down mid-sprint, a rival's cheaper pitch, a budget freeze, a late granulate shipment, a crunch week and an unofficial chatbot nobody approved.

The game is built for teaching. It sits next to [Open Door](https://github.com/lauPhilip/au-btech-open-door) in the same illustrated world and is played by MSc engineering students in teams of three to five, or alone in the browser in about thirty minutes.

## What it teaches

Every colleague belongs to one of seven disciplines, and every problem belongs to one of seven types. The type chart decides how well a move lands. No discipline beats everything, so a squad of four that covers the chart beats four stars from the same department. The chart starts blank and fills in as players discover what works.

| Your discipline | Strong against | Weak against |
|---|---|---|
| Engineering | Tech debt | Rival pitch |
| Sales | Rival pitch | Audit |
| Finance | Rival pitch, Budget freeze | Tech debt, Burnout wave |
| Compliance | Audit, Shadow AI | Rival pitch |
| Operations | Supply crisis | Burnout wave |
| People | Burnout wave, Shadow AI | Budget freeze |
| Data & AI | Tech debt, Supply crisis | Audit, Shadow AI |

Data & AI moves hit hardest in the game, but each has a one-in-three chance to misfire on your own squad. With a Compliance colleague in the squad, or after Priya's Model Audit, the chance drops to zero. Players learn governance by losing to its absence.

## Play it

The engine is pure Python with one dependency. To try an encounter in the terminal:

```bash
pip install -e ".[dev]"
org-chart                                   # the surprise audit
org-chart --problem crunch_week --seed 7
org-chart --head cto --squad mette:6 kasper:6 nadia:5 jonas:5
```

## How it is built

The battle engine has no I/O. Each turn returns a list of events, and the terminal, the coming browser version and the AI voices all read the same events, so the numbers never depend on how the game is shown. Every encounter takes a seed and can be replayed exactly. All content (colleagues, moves, problems, department heads) lives in YAML under `org_chart/content`, so a teacher can add a ransomware problem for a security course without touching Python.

Live character lines will come from a small Cloudflare Worker on the free Workers AI plan. Every moment that can use AI already has a written line in `org_chart/lines.py`, which the game shows whenever the AI is slow, over its daily allowance or gives a bad answer. The game never costs money to run.

## Run the tests

```bash
pytest
```

The tests cover the type chart, the content files and the battle rules, and include a balance check: a squad that covers the problem should win, and one that does not should lose.

## Licence

MIT. Illustrations are made for this project in the style of Open Door.
