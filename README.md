# Org Chart

A turn-based company game for the classroom. You are the new project lead at Klods & Co., a brick factory on the Jutland heath. You have one quarter to build a team and get a product to the spring trade fair.

**[Play it in your browser](https://lauphilip.github.io/au-btech-org-chart/)**. It works on laptops, iPads and projectors, with no install and no account.

![Walking the site, a colleague coming over to talk, and a moment of battle](docs/demo.gif)

## How it plays

You are the blue circle on a map of the site. Tap where you want to go or use the arrow keys, and colleagues who notice you come over to chat. The working day moves on by itself while you are on the map, a slot every 45 seconds or so, and people walk between rooms on their own schedule, wherever you are; the clock waits while you talk or fight, and only encounters use up weeks. Win them over, pick a squad of four, and face the problems a company throws at you: an audit, a server outage, a rival's cheaper pitch and more. Beat the three department heads to open the rest of the site, then convince the board at the AGM. A short guided first encounter shows you the ropes, and you can skip it.

Every colleague belongs to a discipline and every problem has a type, so a mixed team beats four stars from one department. Some colleagues work well together and some do not, people get tired if they never rest, and a meter at the top shows how ready the product is for the fair.

The product is yours to shape, in the rooms you already walk. At the whiteboard in the open office you pick one of three briefs: the Heath Collection, a premium wooden-look set; the Starter Bucket, a cheap first set; or Smart Bricks, a set with an app. Each brief values appeal, quality, cost, safety and compliance differently and invites different trouble. Features such as a premium gift box, recycled plastic or an app companion need the right people on the team and boost some qualities while risking harder problems and likelier shocks. Colleagues bring product decisions during the quarter (speed or another test round, a cheaper supplier without a safety certificate, a late feature for a big customer), customers turn up in reception with questions, and the sketches, the prototype and the box mock-up appear on the map as the product grows. The board judges the product quality by quality, weighted by the brief, and if it signs off you see how the product sold at the spring trade fair. The quarter debrief shows the qualities week by week, the features and their risks, and the decisions you made or let slide.

![The site map](docs/site-map.png)

## Run it yourself

```bash
pip install -e ".[dev]"
pytest              # the tests
org-chart           # one battle in the terminal
```

To run the browser version locally, run `web/build.sh` and serve the `_site` folder. The first visit downloads about 6 MB, mostly the Python engine. After that a service worker (`web/sw.js`) starts the game from the device, so it loads faster and also works offline; when a new version is deployed, players get a small "reload" notice instead of a swap in the middle of a game. Saves stay in the browser's local storage and are never touched by an update.

## How it is built

The game is plain Python that runs in the browser with Pyodide and is hosted free on GitHub Pages. All characters, moves and problems are YAML files in `org_chart/content`, so teachers can add their own. Characters can speak AI-written lines through an optional free Cloudflare Worker (see `worker/README.md`). Every line also has a written version, so the game works without it.

Made at Aarhus University, BTECH, alongside [Open Door](https://github.com/lauPhilip/au-btech-open-door). MIT licence.
