# Fyvio

A movie and series streaming platform that turns the files in your Telegram channel into a website. 

## Architecture

- **Frontend**: React + Vite + Tailwind (built into static files)
- **Backend**: FastAPI, which also serves the built frontend from the same origin
- **Telegram**: Pyrofork bot + streaming of files from your channel(s)
- **Database**: MongoDB (motor)
- **Accounts**: Firebase Auth + server-side login protected by **Google reCAPTCHA v2**
- **Deployment**: one Docker image (Node builds the frontend, Python runs everything)

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `API_ID`, `API_HASH` | Telegram API credentials from [my.telegram.org](https://my.telegram.org) | Yes |
| `BOT_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather) | Yes |
| `OWNER_ID` | Your Telegram user id (admin commands) | Yes |
| `AUTH_CHANNEL` | Channel id(s) holding your files, comma-separated. The bot must be an admin | Yes |
| `LOG_CHANNEL` | A **separate** channel (`-100...` id or `@username`) for warnings and errors. The bot must be an admin | No |
| `LOG_CHANNEL_LEVEL` | `WARNING` (default), `ERROR` or `INFO` | No |
| `DATABASE` | MongoDB connection string | Yes |
| `TMDB_API` | TMDB "API Key" or "API Read Access Token" | Yes (for adding files) |
| `RECAPTCHA_SITE_KEY` | reCAPTCHA v2 site key (public) | For login |
| `RECAPTCHA_SECRET_KEY` | reCAPTCHA v2 secret key | For login |
| `FIREBASE_API_KEY` | Firebase web API key (`apiKey`) | For login |
| `FIREBASE_PROJECT_ID` | Firebase `projectId`, used to store user profiles in Firestore | For user profiles |
| `SESSION_SECRET` | Long random string that signs the login cookie (the Render Blueprint generates one) | For login |
| `SESSION_TTL_DAYS` | Login lifetime in days, default 7 | No |
| `USE_CAPTION` | `True`: name files by caption. `False` (default): by file name | No |
| `MULTI_CLIENT` | Turns on by itself when `MULTI_TOKEN*` bots are configured | No |
| `MULTI_TOKEN1`, `MULTI_TOKEN2`, ... | Extra bot tokens for streaming. Each bot must be an admin in every `AUTH_CHANNEL` | No |
| `CORS_ORIGINS` | Only if the frontend is hosted on another origin | No |

Do **not** set `PORT` on Render (it is provided automatically).

## Setup Guides

<details>
<summary><b>Create SESSION_SECRET</b></summary>

Run:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the output into `SESSION_SECRET`. Keep it private and unchanged: changing it logs everyone out.

</details>

<details>
<summary><b>Create Google reCAPTCHA v2 keys</b></summary>

1. Open <https://www.google.com/recaptcha/admin> and create a site.
2. Choose **reCAPTCHA v2** → **"I'm not a robot" Checkbox**.
3. Add your domain (e.g. `your-service.onrender.com`, plus `localhost` for local testing).
4. Copy the **site key** into `RECAPTCHA_SITE_KEY` and the **secret key** into `RECAPTCHA_SECRET_KEY`.

For local testing you can use Google's test keys listed in `config.env.example`. Never use them on a live site, because they accept everyone.

</details>

<details>
<summary><b>Firebase config and firebase.jsx</b></summary>

1. Open the [Firebase console](https://console.firebase.google.com) and create a project.
2. In **Project settings → General → Your apps**, add a **Web app**.
3. Go to **Authentication → Sign-in method** and enable **Email/Password**.
4. Copy the config shown for your web app into `frontend/src/firebase.jsx`, replacing the existing `firebaseConfig`:

```js
const firebaseConfig = {
  apiKey: "YOUR_API_KEY",
  authDomain: "your-project.firebaseapp.com",
  projectId: "your-project",
  storageBucket: "your-project.firebasestorage.app",
  messagingSenderId: "YOUR_SENDER_ID",
  appId: "YOUR_APP_ID",
  measurementId: "YOUR_MEASUREMENT_ID"
};
```

5. Set `FIREBASE_API_KEY` to the `apiKey` value and `FIREBASE_PROJECT_ID` to the `projectId` value. **The backend reads these variables, not `firebase.jsx`.**

Do not restrict the API key to "HTTP referrers", because the server is the one calling Firebase.

</details>

<details>
<summary><b>Firestore settings</b></summary>

**What is stored where**

| Data | Stored in |
|------|-----------|
| Email and password | Firebase Authentication (passwords are hashed by Firebase) |
| Email, first name, last name | Firestore, `Users/{uid}` |
| First name, last name | MongoDB |

Passwords are **never** written to Firestore or MongoDB.

**Setup**

1. In the Firebase console open **Firestore Database → Create database**. Keep the database id `(default)`.
2. Open the **Rules** tab, paste the rules below and click **Publish**:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /Users/{uid} {
      allow read, write: if request.auth != null && request.auth.uid == uid;
    }
  }
}
```

Each user can read and write only their own document.

**Private site?** Sign-up is open by default. To close it, go to **Authentication → Settings → User actions**, turn off account creation, and add users yourself.

</details>

<details>
<summary><b>Get a TMDB API key</b></summary>

1. Create an account at <https://www.themoviedb.org>.
2. Open <https://www.themoviedb.org/settings/api> and request an API key.
3. Copy the **API Key** or the **API Read Access Token** into `TMDB_API`.

At start-up the log shows `TMDB key accepted` or the reason it failed.

</details>

## Deploy to Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/NXTBotz/Fyvio)

1. Click the button and sign in to Render.
2. Fill in the environment variables. Leave any optional ones empty, including the `VITE_*` fields.
3. Apply the Blueprint and wait for the build.
4. Add your `onrender.com` domain to your reCAPTCHA site.

> The Blueprint uses Render's paid **starter** plan. Run only one instance.
> Forked the repo? Change the repo URL in the button to your fork.

## Deploy Locally

Requirements: Python 3.11, Node.js 22, MongoDB.

```bash
git clone https://github.com/NXTBotz/Fyvio.git
cd Fyvio
cp config.env.example config.env     # fill in the values
pip install -r requirements.txt
cd frontend && npm install && cd ..

python -m backend                    # terminal 1: API + bot on http://localhost:8000
cd frontend && npm run dev           # terminal 2: site on http://localhost:5173
```

**With Docker**

```bash
docker build -t fyvio .
docker run -p 8000:8000 --env-file config.env fyvio
```

Never commit `config.env`, tokens or passwords.

## Fyvio API

**Public**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/healthz` | Liveness probe |
| GET | `/status` | Uptime, bot username, workload |
| GET | `/api/config` | Bot username for the website |
| GET | `/dl/{id}/{name}` | Stream a file (supports `Range`) |
| GET | `/watch/{tmdb_id}` | Redirect to the movie or series page |
| GET | `/is_member` | Check if a user is a member of a chat |

**Library (login required)**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/movies` | Movies (`page`, `page_size` ≤ 100) |
| GET | `/api/tvshows` | Series (`page`, `page_size` ≤ 100) |
| GET | `/api/search/` | Search (`query`) |
| GET | `/api/id/{tmdb_id}` | Details, with seasons and episodes |
| GET | `/api/similar/` | Similar titles (`tmdb_id`, `media_type`) |

**Accounts**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/auth/config` | Public reCAPTCHA site key |
| POST | `/api/auth/register` | Sign up (reCAPTCHA required) |
| POST | `/api/auth/login` | Log in (reCAPTCHA required) |
| GET | `/api/auth/me` | Current user |
| PATCH | `/api/auth/profile` | Change name (login required) |
| POST | `/api/auth/password` | Change password (login required) |
| POST | `/api/auth/logout` | Log out |

`/dl/...` links need no login, so external players such as VLC and MX Player can open them. Anyone who has a link can use it.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| "Missing required environment variables" | Set the listed variables |
| Login returns 503 | Check `RECAPTCHA_SITE_KEY`, `RECAPTCHA_SECRET_KEY`, `FIREBASE_API_KEY` and that Email/Password sign-in is enabled |
| "Invalid email or password" for a correct password | `FIREBASE_API_KEY` must belong to the project that holds the account |
| "Profile was not saved" in the logs | Check `FIREBASE_PROJECT_ID`, that Firestore exists and that the rules are published |
| Captcha does not load or fails | Add your domain in the reCAPTCHA settings |
| `Frontend not built yet` | Check the frontend stage of the build log |
| Streaming returns 503 | The Telegram client is still starting; check the logs |
| Streaming fails only sometimes with multiple bots | Make every `MULTI_TOKEN` bot an admin in all `AUTH_CHANNEL` channels |
| Database errors at start | Check `DATABASE` and MongoDB Atlas **Network Access** |
| New files are not added | Check `TMDB_API` and that the bot is an admin in the channel |

## Special Thanks

- [educatedlucifer02/fyvio-unified](https://github.com/educatedlucifer02/fyvio-unified)
- [Pyrogram](https://github.com/pyrogram/pyrogram) and [Pyrofork](https://github.com/Mayuri-Chan/pyrofork)
- [FastAPI](https://fastapi.tiangolo.com)
- [React](https://react.dev), [Vite](https://vite.dev) and [Tailwind CSS](https://tailwindcss.com)
- [MongoDB](https://www.mongodb.com) and [Motor](https://github.com/mongodb/motor)
- [TMDB](https://www.themoviedb.org)
- [Firebase](https://firebase.google.com) and [Google reCAPTCHA](https://www.google.com/recaptcha)

*This product uses the TMDB API but is not endorsed or certified by TMDB.*
