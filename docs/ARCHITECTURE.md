# Architecture

```mermaid
flowchart LR
  subgraph Browser["Browser (laptop or phone)"]
    UI["Pages and app frame<br/>HTML, CSS, JavaScript modules"]
    SW["Service worker<br/>keeps the app opening offline"]
    IDB[("IndexedDB<br/>saved pages, waiting changes")]
    MP["MediaPipe pose model<br/>camera pictures stay here"]
  end
  subgraph Server["Server (Python, FastAPI)"]
    API["Addresses under /api<br/>sign-in, limits, checks"]
    SVC["Rules: ages, planner, nutrition,<br/>reviews, plans, reminders"]
    AI["AI layer<br/>safety, library search, providers"]
  end
  DB[("PostgreSQL")]
  EXT["Outside services, each optional:<br/>Gemini, Groq, OpenRouter, Ollama,<br/>email, Stripe, Google Health, Web Push"]
  UI <--> SW
  UI <--> IDB
  UI --> MP
  UI <-->|"HTTPS, sign-in cookie"| API
  API --> SVC --> DB
  API --> AI --> DB
  AI --> EXT
  SVC --> EXT
```

## One account, every device

Everything a member saves lives in PostgreSQL, so a laptop and a phone show the same account. Each browser also keeps the last pages it loaded in IndexedDB.

- **Offline:** a change is written to IndexedDB with its own key and time, shown as *Waiting*, and sent when the connection returns. The server remembers each key, so a change that was sent twice is saved once.
- **Failed changes** are listed under *See changes*, where the member can retry or discard them.
- **Signing out** removes what the browser saved, after a warning if something has not been sent yet.

## How the companion answers

1. **Safety first.** Words about self-harm, eating disorders, chest pain and similar get a fixed, checked reply with help lines, before any AI is asked.
2. **Library search.** `services/rag.py` ranks FitNova's recipes, exercises and help pages by matching words (BM25, a lexical search), also for questions in Hindi, Telugu, French and Spanish. No text is sent away for this step.
3. **The AI writes, if one is connected**, from those passages and the parts of the profile the member agreed to share. The answer links to what it used.
4. **Without an AI**, the member gets the matching library text in their language, labelled as such.

Providers are tried in the order of `AI_PROVIDER_ORDER`. A failed or refused request does not use up the member's daily count.

## The Workout Library and its videos

- `backend/app/seed/exercises.txt` describes all 98 exercises. `catalog.py` names the 13 categories (`AREAS`), the muscles and the equipment, and the pages build their filters from it.
- `services/videos.py` looks for `frontend/videos/<category>/<exercise>.mp4` (or `.webm`), with an optional picture beside it. A new file shows up within a few seconds. `videos.json` can point an exercise to another file, and `VIDEO_BASE_URL` to another server. It also names the maker of a video, and `"permission": false` keeps a borrowed video off the public app.
- `js/core/player.js` is the one player for the whole app: play, pause, replay, position, sound and full screen. It fetches only the start of a video until someone presses play. Without a video it shows a placeholder that names the missing file, and a file that fails shows a message with a retry button, so nobody meets a broken player.
- **Mark as completed** adds one row for the exercise and day. It works offline, counts in Progress Analytics, and an exercise already ticked in the plan on that day is not counted twice.

## Rules that protect members

| Rule | Where |
|---|---|
| Under 10: no account. 10 to 17: AI, uploads and photos only after a guardian approves, and never weight, calories or body features | `services/ages.py`, `deps.py` |
| No body-fat, health or "ideal body" guess from pictures | `services/ai/safety.py`, no such feature exists |
| The Form Detective works in the browser; only the finished notes are saved | `js/core/pose.js`, `js/pages/form.js` |
| Food scans show a range and ask the member to correct them before saving | `js/pages/scanner.js` |
| The private journal and Google tokens are encrypted with a key made from `SECRET_KEY` | `security.py` |
| Photos are made smaller in the browser, lose their location data, and only their owner can open them | `js/core/photo.js`, `services/storage.py` |
| Demo accounts, with their pictures, are deleted after a day | `services/cleanup.py` |
| YouTube videos are only embedded, never downloaded | `services/youtube.py` |

## Security

Passwords are hashed with Argon2. The sign-in cookie cannot be read by scripts. Every change needs a header that other websites cannot send. Sign-in, AI and uploads have rate limits. A strict content policy allows scripts from FitNova itself only. In production the server refuses to start without `SECRET_KEY`. Members can download or delete all of their data in Settings.

## Languages

English is the key: `t('Add to plan')` looks the sentence up in `frontend/i18n/<language>.json`. `python scripts/i18n.py check` finds every sentence in the code and the library and fails when one is missing. Only recipe names stay as they are. Recipes that members write or AI creates can be translated on request when an AI provider is connected.

## Why each library is there

You asked for FastAPI, Uvicorn, PostgreSQL, HTML, CSS, JavaScript, WebGL 2, MediaPipe, MCP, lexical search, IndexedDB and pytest. These were added:

| Library | Reason |
|---|---|
| SQLAlchemy, Alembic, psycopg | Safe database queries, and changes to the tables without losing data |
| pydantic-settings | Reads `.env` |
| argon2-cffi, cryptography | Password hashing; encryption of the journal and tokens |
| httpx | Calls to AI, Stripe and Google |
| Pillow, python-multipart | Checking, shrinking and cleaning uploaded pictures |
| pywebpush | Reminders while the app is closed |
| tzdata | Correct local time on every system |
| Baloo 2, Baloo Tammudu 2, Hind, Hind Guntur | Fonts that cover all three scripts, served by FitNova itself |

There is no frontend framework and no build step: the pages are small modules that the browser loads directly. That keeps the app quick on phones, and any developer can read what runs.

## Using the library from other AI tools (MCP)

`backend/mcp_server.py` offers four read-only tools: `search_knowledge`, `get_recipe`, `get_exercise` and `food_values`. It never touches member data. In your MCP client, use the project's own Python as the command and `backend/mcp_server.py` as the argument. That Python is in `.venv`; on Windows, when the project folder has a very long path, it is in a `fitnova-…` folder inside your temp folder instead.
