# FitNova AI

*Feel Good. Move Bright. Live Better.*

A wellness web app for movement, food and small daily habits, for ages 10 and up. It works in a laptop or phone browser, can be installed where the browser supports it, keeps working offline, and speaks English, Hindi, Telugu, French and Spanish.

## Start it on this computer

You need Python 3.12 or newer, Node.js 22 or newer, and PostgreSQL **installed** (it does not have to be running; tested with version 18).

```powershell
python scripts/dev.py
```

Then open <http://localhost:8010>. The first start takes a few minutes: it creates a private Python environment, installs the packages, copies the browser libraries, starts its own PostgreSQL in `.pgdata` on port 5439 (your own PostgreSQL server is not touched), creates the tables, and loads the recipes and exercises. Later starts take seconds.

Choose **Explore the demo** on the first page to look around. The demo account holds sample data, says so on every page, and is deleted after one day.

| Command | What it does |
|---|---|
| `python scripts/dev.py setup` | Installs and prepares everything, without starting the server |
| `python scripts/dev.py serve` | Starts the server only |
| `python scripts/test.py` | Runs every test and check |
| `python scripts/videos.py` | Lists which exercises have a video. `add "<file>" <exercise>` puts a video in place |
| `python scripts/dev.py run app.worker` | Sends reminders while the app is closed (needs the `VAPID_*` keys) |
| `python scripts/dev_db.py stop` | Stops the private database |

## What works straight away, and what needs a key

Nothing below is imitated. Where a connection is missing, the app says so on the page and offers what it can do without it.

| Feature | Without configuration | To switch it on |
|---|---|---|
| Accounts, onboarding, planner, recipes, trackers, charts, challenges, vision board, offline use, five languages | Works | Nothing |
| 3D exercise videos | The Workout Library works in full: categories, search, filters, favourites, completed workouts, written steps and a movement drawing. Where a video is missing, the page says so and names the file to add | The video files: see [frontend/videos/README.md](frontend/videos/README.md) |
| AI companion | Answers from FitNova's own recipes, exercises and help pages, and says it is doing so | One of `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or [Ollama](https://ollama.com) with a model on this computer |
| AI recipes, translating your own recipes, video guides from a transcript | Off, with an explanation | Any of the above |
| Food photo scanner | A sample result, marked as a sample | `GEMINI_API_KEY`, or a vision model in `OPENROUTER_VISION_MODEL` or `OLLAMA_VISION_MODEL` |
| AI that watches a YouTube video or your clip | The video plays, and the matching library guide is offered | `GEMINI_API_KEY` |
| AI Workout Form Detective | Works: MediaPipe runs in the browser and pictures never leave the device. The pose model is downloaded from Google on first use | Nothing, but it needs a camera or a clip |
| Guardian approval and password reset by email | Guardian approval works through a link the member passes on. Reset links cannot be sent | `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` |
| Reminders | Appear while the app is open | `VAPID_*` keys (`python scripts/make_vapid_keys.py`) and the reminder worker, for reminders while the app is closed |
| Step counts from a watch | Typed in by hand | `GOOGLE_HEALTH_CLIENT_ID` and `GOOGLE_HEALTH_CLIENT_SECRET`. Apple Health and Health Connect cannot be read by any website; that needs a phone app |
| Payments | Plans switch in a clearly marked test mode. No card is asked for and nothing is called a payment | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and two price ids |

To add a key, copy `.env.example` to `.env`, fill in the line and restart. Keys stay on the server.

## Tests

`python scripts/test.py` runs the backend tests against real PostgreSQL in throwaway databases, the frontend tests in Node, and three checks: the migrations build exactly what the models describe, every address the pages call exists on the server, and all five languages are complete.

## Where things are

```
backend/app/        FastAPI: routers (addresses), services (rules, AI, plans), models, seed (recipes, exercises, help pages)
backend/alembic/    Database migrations
backend/mcp_server.py   FitNova's library as an MCP server for other AI tools
frontend/           The web app: js/pages, js/core, css, i18n (translations), sw.js (offline), no build step
frontend/videos/    Exercise videos, one folder for each category of the Workout Library
scripts/            Setup, tests, translations, videos, keys
docs/               Architecture, database, deployment, roadmap
```

- [Architecture](docs/ARCHITECTURE.md): how the parts fit, the safety rules, and why each library is there
- [Database](docs/DATABASE.md): every table and what it is for
- [Deployment](docs/DEPLOYMENT.md): Docker, a normal server, or Vercel, and each outside service step by step
- [Roadmap](docs/ROADMAP.md): what was built in each phase, and what is honestly not there yet

## Please note

FitNova gives general wellness information and is not medical advice. Nutrition values are estimates from [USDA FoodData Central](https://fdc.nal.usda.gov/). Before real members use it, have a lawyer check the privacy page and the rules for minors in your country, and have native speakers read the Hindi, Telugu, French and Spanish text: it was written with AI and has not been reviewed by a person.
