# Fyvio Unified - Movie & Series Streaming Platform

One service that runs the Fyvio React frontend, the FastAPI backend and the Telegram bot, ready to deploy on Render.

## Architecture

- **Frontend**: React + Vite + Tailwind (built into static files)
- **Backend**: FastAPI, which also serves the built frontend from the same origin
- **Telegram**: Pyrofork bot + streaming of files from your channel(s)
- **Database**: MongoDB (motor)
- **Accounts**: Firebase Auth (sign-up) + server-side login protected by **Google reCAPTCHA v2**
- **Deployment**: one Docker image (Node builds the frontend, Python runs everything)

The app is started with `python -m backend`. That one command connects the database, starts the Telegram client(s) and then the web server. Do **not** start it with `uvicorn ...` directly: the database and the Telegram client would never be started and the API would fail.

## Login with Google reCAPTCHA v2

`/login` shows the "I'm not a robot" checkbox. The browser sends the email, the password and the reCAPTCHA token to `POST /api/auth/login`. The server then:

1. verifies the token with Google (`siteverify`) - **before** looking at the password;
2. checks the email/password with Firebase Auth;
3. sets a signed, HttpOnly session cookie.

A reCAPTCHA token can be used only once, so every login attempt needs a fresh tick. The server refuses logins (HTTP 503) if the reCAPTCHA or Firebase settings are missing, rather than letting them through.

Other auth routes: `GET /api/auth/me` (who is signed in), `POST /api/auth/logout`, `GET /api/auth/config` (public reCAPTCHA site key). To protect a backend route, add `dependencies=[Depends(require_login)]` to it (from `backend/fastapi/auth.py`).

**The whole site needs a login.** Every page except `/login` sends a visitor who is not signed in to the login page (and brings them back to the page they wanted afterwards), and the data API (`/api/tvshows`, `/api/movies`, `/api/id`, `/api/similar`, `/api/search`) answers `401` without a session. Signed-in visitors have a **Logout** button (top bar on a computer, the menu on a phone). If a session ends while a page is open, the visitor is sent to the login page.

Two things to know:
- The **Sign up** tab on the login page is still open, so anyone can create an account and get in. If the site should be private, switch sign-up off in the Firebase console (Authentication, Settings) and add your users there yourself.
- The download and player links (`/dl/...`) stay open on purpose: the Player button hands the link to an external video app (MX Player, VLC), which cannot send the login cookie. A link only works if you have it.

### Create the reCAPTCHA keys

1. Open <https://www.google.com/recaptcha/admin> and create a site.
2. Choose **reCAPTCHA v2** → **"I'm not a robot" Checkbox**.
3. Add your domain (e.g. `your-service.onrender.com`; add `localhost` for local testing).
4. Copy the **site key** into `RECAPTCHA_SITE_KEY` and the **secret key** into `RECAPTCHA_SECRET_KEY`. The secret key belongs only in environment variables.

For local testing Google publishes keys that always pass; they are listed in `config.env.example`.

## Deploy to Render

The repository includes a Blueprint (`render.yaml`) that creates a Docker web service.

1. Push the repository to GitHub (make sure no `.env` / `config.env` is committed - see below).
2. In Render choose **New + → Blueprint**, select the repo and apply it. Render asks for the values marked `sync: false`.
3. Set the environment variables:

| Variable | Description | Required |
|----------|-------------|----------|
| `API_ID`, `API_HASH` | Telegram API credentials ([my.telegram.org](https://my.telegram.org)) | Yes |
| `BOT_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather) | Yes |
| `OWNER_ID` | Your Telegram user id (admin commands) | Yes |
| `AUTH_CHANNEL` | Channel id(s) holding your files, comma-separated | Yes |
| `LOG_CHANNEL` | A **separate** channel (id like `-1001234567890`, or `@username`) where the bot posts its warnings and errors. The bot must be an admin there. Must not be one of the `AUTH_CHANNEL` channels | No |
| `LOG_CHANNEL_LEVEL` | What goes to `LOG_CHANNEL`: `WARNING` (default: warnings and errors), `ERROR` (errors only) or `INFO` (also routine events) | No |
| `DATABASE` | MongoDB connection string | Yes |
| `TMDB_API` | TMDB credential: the "API Key" or the long "API Read Access Token" from https://www.themoviedb.org/settings/api. The only source of movie and series details, so without it new files cannot be added | Yes (for adding files) |
| `RECAPTCHA_SITE_KEY` | reCAPTCHA v2 site key (public) | For login |
| `RECAPTCHA_SECRET_KEY` | reCAPTCHA v2 secret key | For login |
| `FIREBASE_API_KEY` | Public Firebase web API key (`apiKey` in `frontend/src/firebase.jsx`) | For login |
| `SESSION_SECRET` | Long random string that signs the login cookie (the Blueprint generates one) | For login |
| `SESSION_TTL_DAYS` | Login lifetime, default 7 | No |
| `USE_CAPTION` | `True`: name each file by its Telegram caption (file name if it has none). `False` (default): name it by its file name | No |
| `MULTI_CLIENT` | Turns on by itself when `MULTI_TOKEN*` bots are configured | No |
| `MULTI_TOKEN1`, `MULTI_TOKEN2`, ... | Extra bot tokens for streaming | No |
| `CORS_ORIGINS` | Only if the frontend is hosted on another origin | No |
| `VITE_API_URL`, `VITE_API_KEY` | Optional link shortener used by the download/Telegram buttons. Leave empty for direct links | No |
| `VITE_SHORTNER_TIME` | Not used by the current code | No |

The site name (`Fyvio`) and the Telegram channel link (`https://t.me/NXTBots`) are written directly into `frontend/src/siteConfig.js`, so there is nothing to set in Render. To change either one, edit that file and redeploy. The browser-tab title in `frontend/index.html` also says "Fyvio" and is edited separately.

The bot's Telegram username needs no setting: the backend reads it from the running bot (`BOT_TOKEN`) at start-up and the website fetches it from `/api/config` to build its Telegram buttons. If the bot isn't running, the Telegram button is hidden.

All `VITE_*` values are baked into the public JavaScript at build time, so never put a secret in one, and redeploy after changing one.

Do **not** set `PORT` (Render provides it) or `VITE_BASE_URL` (the site and API share one origin).

A missing required variable stops the app at start-up with a log line listing what is missing.

Changing a `VITE_*` value needs a new build (redeploy); the other variables only need a restart.

### How the bot finds movie and series details

Post a video or document in a channel listed in `AUTH_CHANNEL` (the bot must be an admin there). The bot reads the title from the file name (or from the caption when `USE_CAPTION=True`) and then looks it up.

The details (title, year, rating, plot, poster, backdrop, genres, runtime and, for series, season and episode info) come from **TMDB**, searched by the parsed title and year. If TMDB has no match, the file is skipped and the bot replies "Not added check log". A TMDB link set with `/set` (or written in the file name) pins the title instead of searching.

The quality label on the site's buttons (`1080p`, `720p` ...) comes from the file name. If the name has no resolution, the bot uses the height Telegram reports for a video, or else reads the first megabyte of the file to find it, and if that fails the label is `Unknown`. A file is therefore never refused for a missing resolution.

At start-up the bot checks `TMDB_API` once and logs either `TMDB key accepted` or the exact reason it failed. Rate limits and short TMDB outages are retried automatically. Request URLs are kept out of the log on purpose, because TMDB's API Key travels in the URL.

**Bot command menu.** The bot publishes its "/" menu to Telegram by itself every time it starts, so nothing has to be set up in BotFather. Everyone sees `/start`; your own chat (`OWNER_ID`) also gets the owner commands below. If the owner menu is missing, send `/start` to the bot once from the owner account (Telegram can refuse it until a chat exists) and it is added; if it still doesn't show, restart the Telegram app, which caches menus. The lists live in `backend/helper/bot_commands.py`; add a command there when you add a handler.

Owner-only bot commands:
- `/set <TMDB link>` (or `/set tv 1396`, `/set movie 603`) matches every new file to that title until you clear it. The id is checked with TMDB first and the bot replies with the title it found. While a link is set, **every** new file goes to that title. For a series, the file name needs an episode number (`S01E05`, `E05`, `- 05` or just `05`); season 1 is used if none is given. The choice is saved in the database, so a restart does not forget it. `/set show` tells you what is set, and `/set` on its own clears it.
- `/delete <site link>`, `/log`, `/restart`.

### Log channel (optional)

Set `LOG_CHANNEL` and the bot posts its warnings and errors to that channel, so you can see problems without opening Render's logs. Files stay in `AUTH_CHANNEL`; the two must be different channels (if they match, the log channel is switched off and the log says why).

1. Create a private channel just for logs and add the bot as an **admin** who may post messages.
2. Set `LOG_CHANNEL` to its id (`-100...`) or `@username`, and optionally `LOG_CHANNEL_LEVEL` (`WARNING` by default, `ERROR` for errors only, `INFO` for more).
3. Restart. The channel gets a "Bot started" message; if it does not, the normal log says why (usually the bot is not an admin there).

What you get: each warning or error with its time (IST) and the file and line that raised it, tracebacks included, and a "Bot started" note on each start. Only batches containing an error make a sound. Identical messages are merged (`x3`), at most about 20 messages are sent a minute, and anything beyond that is dropped with a note, so a loop cannot flood the channel or get the bot rate-limited. Tokens, API keys and database passwords are masked before a message leaves the server. Sending never slows the bot down, and if Telegram refuses, the bot keeps working and the messages stay in `log.txt`.

Limits: problems that happen before the bot connects to Telegram (a missing setting, MongoDB down) cannot be posted; those are only in Render's logs. `/log` still sends the full `log.txt`.

### Secrets

Never commit `.env`, `config.env`, tokens or database passwords. `.gitignore` excludes them. If a secret was ever pushed to GitHub, treat it as compromised: rotate it (new bot token via @BotFather `/revoke`, new database password and TMDB key), because deleting the file does not remove it from the Git history.

## Docker (local)

```bash
docker build -t fyvio-unified .
docker run -p 8000:8000 --env-file config.env fyvio-unified
```

## Local development

```bash
cp config.env.example config.env     # fill in the values
pip install -r requirements.txt
cd frontend && npm install && cd ..

python -m backend                    # API + bot on http://localhost:8000
cd frontend && npm run dev           # site on http://localhost:5173 (proxies /api and /dl)
```

Run `python -m backend` from the repository root. `python validate.py` checks the project structure.

## API

- `GET /healthz` - liveness probe (used by Render)
- `GET /status` - uptime, bot username, workload
- `GET /api/movies`, `GET /api/tvshows` - sorted, paginated (`page`, `page_size` ≤ 100)
- `GET /api/search/` - search movies and series
- `GET /api/id/{tmdb_id}` - media details (with seasons/episodes for series)
- `GET /api/similar/` - similar media
- `GET /dl/{id}/{name}` - stream a file (supports `Range`)
- `GET /api/tvshows`, `/api/movies`, `/api/id/{tmdb_id}`, `/api/similar/`, `/api/search/` - library data, **login required** (401 otherwise)
- `GET /watch/{tmdb_id}` - redirects to the movie/series page
- `GET /is_member` - is a user a member of a chat (not authenticated)
- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`, `GET /api/auth/config`
- everything else serves the React app

## Project structure

```
fyvio-unified/
├── frontend/              # React app (builds to frontend/dist)
├── backend/
│   ├── __main__.py        # entry point: python -m backend
│   ├── config.py          # settings from environment variables
│   ├── fastapi/           # main.py (routes + static site), auth.py (login + reCAPTCHA)
│   ├── helper/            # database, metadata, streaming helpers
│   └── pyrofork/          # Telegram client (+ plugins/ bot commands)
├── Dockerfile             # builds frontend, then the Python image
├── render.yaml            # Render Blueprint
├── config.env.example     # template for local settings
└── requirements.txt
```

## Troubleshooting

- **Deploy fails right after start with "Missing required environment variables"** - set the listed variables in Render.
- **Login page says the captcha is not configured / login returns 503** - set `RECAPTCHA_SITE_KEY`, `RECAPTCHA_SECRET_KEY` and `FIREBASE_API_KEY`; check the domain is listed in the reCAPTCHA site settings.
- **Login returns 503 although all three keys are set** - check the Render logs for `Unexpected Firebase sign-in error`. Typical causes: the Email/Password provider is disabled in Firebase Authentication, or the Firebase API key is restricted to "HTTP referrers" in Google Cloud Console (the server calls Firebase, not the browser, so use "None" or an API restriction to "Identity Toolkit API" instead).
- **"Invalid email or password" for a correct password** - the account must exist in Firebase Auth with the Email/Password provider enabled, and `FIREBASE_API_KEY` must be that project's key.
- **Site shows `Frontend not built yet`** - the Docker build did not produce `/app/static`; check the build log of the frontend stage.
- **Streaming returns 503** - the Telegram client has not finished starting; check the logs.
- **Database errors at start** - check `DATABASE`, and that MongoDB Atlas allows connections from Render (Network Access).

## License

MIT
