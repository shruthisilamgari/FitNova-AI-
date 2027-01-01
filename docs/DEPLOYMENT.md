# Deployment

The three ways below run the same code. A normal server or Docker is the simplest for FitNova, because reminders and picture files need something that keeps running.

## Settings every deployment needs

| Setting | Value |
|---|---|
| `APP_ENV` | `production` |
| `APP_URL` | The public address, for example `https://fitnova.example`. It must be HTTPS: cameras, installing and notifications do not work without it |
| `SECRET_KEY` | A long random value. Create it once and keep a copy: the private journal cannot be read without it |
| `DATABASE_URL` | `postgresql+psycopg://user:password@host:5432/name` |

Every other setting is optional and explained in `.env.example`.

## Docker

```powershell
Copy-Item .env.example .env
```

Set `SECRET_KEY`, `POSTGRES_PASSWORD` and `APP_URL` in `.env`, then:

```powershell
docker compose up --build
```

The app listens on `127.0.0.1:8010`; put a web server with HTTPS, such as Caddy or nginx, in front. For reminders while the app is closed, add the `VAPID_*` keys and start with `docker compose --profile push up --build`.

*The compose file has been checked by Docker, but the image has not been built yet: Docker was not running on the computer FitNova was made on.*

## A normal server

```
pip install -r requirements.txt
cd backend
alembic upgrade head
python -m app.seed.loader
uvicorn app.main:app --host 127.0.0.1 --port 8010 --proxy-headers
python -m app.worker        # second process: reminders while the app is closed
```

`frontend/vendor` and `frontend/assets/fonts` are part of the project. Run `npm install` and `npm run vendor` only to update them.

## Vercel

`server.py`, `pyproject.toml` and `vercel.json` are ready, and the same entry point has been run in production mode on a computer, but no Vercel deployment has been tried yet.

1. Create a PostgreSQL database in the Vercel Marketplace (for example Neon) and use its **pooled** address as `DATABASE_URL`, starting with `postgresql+psycopg://`.
2. Nothing to run for the tables: each new Vercel instance applies any missing migrations through `server.py` and loads the library when it is empty or the tables changed. To reload a changed library without a table change, or to prepare the database ahead of time, run from your computer:

   ```powershell
   $env:DATABASE_URL = "postgresql+psycopg://..."; python scripts/dev.py setup
   ```

3. Set `APP_ENV`, `APP_URL`, `SECRET_KEY`, `DATABASE_URL`, `UPLOAD_STORE=database` and `CRON_SECRET` in the project settings, then deploy.

Good to know:

- **Pictures** must be kept in the database there, because the disk is not permanent. Uploads over 4.5 MB are refused by Vercel before they reach FitNova. FitNova makes photos smaller in the browser first, but video clips for the assistant can be too big. Vercel has a 20 MB option on paid plans.
- **Exercise videos** should not travel inside the app there. Put them in file storage (for example Vercel Blob with public access), set `VIDEO_BASE_URL` to its https address and list the files in `frontend/videos/videos.json`.
- **Reminders** (and the clean-up of old demo accounts) run on the schedule in `vercel.json`, every 15 minutes, so a reminder can come up to 15 minutes late.
- **Ollama** on your computer cannot be reached from Vercel. Use Gemini, Groq or OpenRouter.

## Outside services

| Service | Steps |
|---|---|
| **Gemini** | Create a key in [Google AI Studio](https://aistudio.google.com/) and set `GEMINI_API_KEY`. It covers chat, recipes, food photos and YouTube videos. Read Google's terms on data use: the free tier may use what is sent to improve their products |
| **Groq**, **OpenRouter** | Create a key and set `GROQ_API_KEY` or `OPENROUTER_API_KEY`. For food photos with OpenRouter, also name a vision model |
| **Ollama** | Install it and run `ollama pull llama3.2`. FitNova finds it by itself. For food photos, pull a vision model and set `OLLAMA_VISION_MODEL`. Without a graphics card, the first answer can take over a minute |
| **Email** | Set the four `SMTP_*` lines from any mail service |
| **Notifications** | Run `python scripts/make_vapid_keys.py`, copy its lines to `.env`, and keep the worker (or the Vercel schedule) running |
| **Stripe** | Create two monthly prices, set the four `STRIPE_*` lines, and add a webhook to `APP_URL/api/webhooks/stripe`. Begin with test keys; a plan changes only after Stripe's signed message arrives |
| **Google Health** | In Google Cloud, enable the Health API, create a web sign-in client with the redirect address `APP_URL/api/devices/google-health/callback`, and set the two `GOOGLE_HEALTH_*` lines. Google has to review the app before people outside your test list can connect |

## Before real members arrive

- Set up Stripe, or decide that plans are free. Without Stripe, anyone can switch to any plan at no cost, marked as test mode.
- Add the exercise videos you have the rights to. `python scripts/videos.py` lists what is missing and which videos still need their maker's permission. Those are hidden on the public app, but leave them out of a public code repository too. On your own server, let the web server in front of FitNova send the `/videos` folder itself if many people watch at once.
- Back up the database, and `SECRET_KEY` separately.
- Test one real payment, email, notification and watch connection. These were built from the official documentation and tested with stand-ins, not with live accounts.
- Have the privacy page, the rules for minors and the translations checked by people who know them.
