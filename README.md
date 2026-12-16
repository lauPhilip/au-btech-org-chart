# Org Chart

A turn-based company game for the classroom. You are the new project lead at Klods & Co., a brick factory on the Jutland heath. You have one quarter to build a team and get a product to the spring trade fair.

**[Play it in your browser](https://lauphilip.github.io/au-btech-org-chart/)**. It works on laptops, iPads and projectors, with no install and no account.

![A battle against the external auditor](docs/demo.gif)

## How it plays

You are the blue circle on the map of the site. Tap a room or a person to walk there, or use the arrow keys. Colleagues who notice you come over to talk, and now and then someone comes looking for you. Talk them into joining and pick a squad of four. Every room you walk into moves the day on a little; only facing problems uses up weeks. Then take on what the company throws at you: a surprise audit, a server outage, a rival's cheaper pitch, a budget freeze, a late shipment, a crunch week and an unapproved chatbot. Beat the three department heads to open the rest of the site, then face the board at the AGM.

Every colleague belongs to one of seven disciplines, and every problem has a type. No discipline beats everything, so a mixed team wins where four stars from one department lose. Data & AI colleagues hit hardest but can misfire on your own team, unless someone from Compliance is with them.

![The site map](docs/site-map.png)

## Run it yourself

```bash
pip install -e ".[dev]"
pytest              # the tests
org-chart           # one battle in the terminal
```

To run the browser version locally, run `web/build.sh` and serve the `_site` folder.

## How it is built

The game is plain Python that runs in the browser with Pyodide and is hosted free on GitHub Pages. All characters, moves and problems are YAML files in `org_chart/content`, so teachers can add their own. Characters can speak AI-written lines through an optional free Cloudflare Worker (see `worker/README.md`). Every line also has a written version, so the game works without it.

Made at Aarhus University, BTECH, alongside [Open Door](https://github.com/lauPhilip/au-btech-open-door). MIT licence.
