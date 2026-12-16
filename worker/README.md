# org-chart-voice

This folder holds the small Cloudflare Worker that gives Org Chart's characters a live voice. When Ingrid asks for one more document, when the Brickworks Nord rep mocks the squad you brought to the trade fair, or when Nadia answers your recruiting pitch, the browser can ask the Worker for a fresh line instead of showing the written one from `org_chart/lines.py`. The written line is always there underneath. If the Worker is slow, over its allowance, past the game's cap or gives an answer that fails its checks, the player simply sees the written line and the game carries on.

The Worker runs on a free Cloudflare account. It needs no paid plan, no paid add-ons and no card on file. It uses only the Workers Free plan (100,000 requests a day), the free Workers AI allowance of 10,000 Neurons a day, and, if you choose to turn it on, the free KV tier. It does not use Durable Objects, Queues, Logpush or any other paid feature. On the free plan, Workers AI calls fail once the daily Neurons are used rather than sending a bill, and the game treats that failure like any other: it falls back to the written line until the allowance resets at midnight UTC.

## How a line is made

The game is a static site on GitHub Pages, so it cannot hold a key. Instead `web/voice.js` posts a small JSON request to the Worker's `/line` endpoint. The request says who speaks, which moment it is and a few short facts from the engine, such as the attack's name, the colleague it hit and the morale lost. It never carries text the player typed. The Worker checks every field against an allow-list: the speaker must be one of the twelve colleagues or one of the problem characters (Ingrid, the Brickworks Nord team, the legacy ERP, the quarterly forecast, the late granulate, crunch week, the unofficial chatbot, the sales director, the plant manager, the CTO and the AGM board); the moment must be one of the live kinds; moves and attacks must be names from the game's YAML; moods come from a short list; and numbers must be small integers. Because the prompt is assembled in the Worker from these fields alone, the Worker cannot be turned into a free chatbot for anyone who finds its address.

The Worker then asks the model for one short sentence in character and checks the answer before sending it back. A line passes only if it is a single sentence of English, at most 25 words, free of links, markup and assistant talk, and contains no number except those the engine supplied. A line also has to arrive within two seconds. Anything else becomes `{"fallback": true}`.

The live moments are kept deliberately few, following the concept book. They are a rival mocking your squad (`rival_mock`) or undercutting your price (`undercut`), a colleague replying to your recruiting pitch (`recruit_reply`), the AGM board commenting (`agm_comment`), a problem's attack (`attack`), a Data & AI misfire (`misfire`), a problem conceding (`solved`), your squad celebrating (`won`) and a problem gloating (`lost`). Every other event uses its written line.

## The model and what the free Neurons buy

The Worker uses IBM's Granite 4.0 H Micro (`@cf/ibm-granite/granite-4.0-h-micro`). It is a small instruct model that follows a short system prompt well, it is the cheapest text model in the Workers AI catalogue, and unlike the Llama 3.1 8B and Llama 3.2 1B and 3B models it is not marked for deprecation. The model can be changed with the `MODEL` variable without touching the code.

| Item | Rough figure |
|---|---|
| Prompt per line | about 250 tokens in, at most 48 tokens out |
| Cost per line | well under one Neuron (about 0.4 in, 0.3 out) |
| Free allowance | 10,000 Neurons a day |
| Lines per day | roughly 10,000 short lines |
| Games per day at 12 lines each | several hundred |

These are estimates from Cloudflare's published per-token prices for the model. A whole class playing at once uses a small fraction of the allowance, and on a busy day the worst outcome is that the last games of the day use the written lines.

## Guardrails and the choice of counter

Each game gets a fixed number of live lines, twelve by default, keyed by a random session id that the browser keeps in `sessionStorage`. The counter lives in the Worker's memory, which costs nothing and needs no storage. It is best effort, because Cloudflare may run several copies of the Worker or restart one, so a game can occasionally get a few extra lines. That is acceptable here because the hard ceiling is the free daily Neuron allowance, which no amount of traffic can exceed.

If you want a stricter per-game count, you can bind a KV namespace as `VOICE_KV`. The Worker then also stores each session's count in KV for six hours. The catch is that free KV allows 1,000 writes a day, and every live line is one write, so with KV turned on the Worker can serve at most about a thousand live lines a day before KV refuses further writes. The Worker keeps going on its memory counter when that happens, so nothing breaks, but for most classes the memory counter alone is the better trade.

Browsers may only call the Worker from the origins in `ALLOWED_ORIGINS`, which defaults to `https://lauphilip.github.io`. With `ALLOW_LOCALHOST` set to `"true"`, any `http://localhost` or `http://127.0.0.1` port is also allowed for development. Request bodies over 2 KB are refused.

## Settings

All settings live in `wrangler.toml` under `[vars]`.

| Variable | Default | Meaning |
|---|---|---|
| `MODEL` | `@cf/ibm-granite/granite-4.0-h-micro` | Workers AI model id |
| `ALLOWED_ORIGINS` | `https://lauphilip.github.io` | Comma-separated origins that may call the Worker |
| `ALLOW_LOCALHOST` | `"true"` | Also allow localhost for development |
| `SESSION_CAP` | `"12"` | Live lines per game |
| `TIMEOUT_MS` | `"2000"` | How long to wait for the model |

## Deploying on a free account

You need Node.js 18 or newer and a free Cloudflare account. From this folder, run `npm install` to fetch Wrangler, then `npx wrangler login`, which opens a browser so you can authorise Wrangler for your account. Run `npx wrangler deploy`. Wrangler reads `wrangler.toml`, creates the Worker named `org-chart-voice`, binds Workers AI as `AI` through the `[ai]` section and prints the address, which looks like `https://org-chart-voice.<your-subdomain>.workers.dev`. The first time, Cloudflare may ask you to pick that `workers.dev` subdomain in the dashboard. Workers AI is available on the free plan without any further setup.

To check that it works, run `curl https://org-chart-voice.<your-subdomain>.workers.dev/health`, which should answer `{"ok":true}`. Finally, put the same address in `config.url` at the top of `web/voice.js` and publish the site. Until you do, `voice()` sees the placeholder address and returns the written lines without touching the network.

If you want the optional KV counter, run `npx wrangler kv namespace create VOICE_KV`, paste the id it prints into the commented `[[kv_namespaces]]` block in `wrangler.toml`, remove the comment marks and deploy again. For local development, `npx wrangler dev` runs the Worker on your machine; Workers AI calls still go to Cloudflare and count against the same free allowance.

## Using it from the game

The browser client is `web/voice.js`. Call `voice(event, fallback, context)` with an engine event, its written line and any extra context the front end knows, such as the squad's colleague ids for `rival_mock` or the value you appealed to for `recruit_reply`. It always resolves to a string, never throws, and gives up after 2.5 seconds. Call `newSession()` when a new game starts so the per-game cap starts again.

## Tests

The tests run with Node's built-in test runner and need neither Cloudflare nor any packages. Run `npm test` from this folder. They cover the answer checker, the prompt builder and its allow-lists, the session cap with and without KV, the CORS rules, the request handler with a mocked `env.AI`, and the browser client with a mocked `fetch`.
