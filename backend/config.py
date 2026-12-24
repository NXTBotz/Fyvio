from os import getenv, path
from dotenv import load_dotenv

# Local development only: a `config.env` next to the repo root is loaded if it
# exists. In production (Render) every value comes from the service's
# environment variables. Never commit real secrets - see config.env.example.
load_dotenv(path.join(path.dirname(__file__), "../config.env"))


def _int(name: str, default: int = 0) -> int:
    try:
        return int(getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: str = "False") -> bool:
    return getenv(name, default).strip().lower() == "true"


def _csv(name: str) -> list:
    return [item.strip() for item in (getenv(name) or "").split(",") if item.strip()]


class Telegram:
    # --- Telegram / bot (required) -------------------------------------
    API_ID = _int("API_ID")
    API_HASH = getenv("API_HASH", "").strip()
    BOT_TOKEN = getenv("BOT_TOKEN", "").strip()
    OWNER_ID = _int("OWNER_ID")
    AUTH_CHANNEL = _csv("AUTH_CHANNEL")
    # Optional: a SEPARATE channel (id like -1001234567890, or @username) where the bot posts
    # its warnings and errors. AUTH_CHANNEL only holds files. The bot must be an admin
    # of the log channel. LOG_CHANNEL_LEVEL: WARNING (default), ERROR or INFO.
    LOG_CHANNEL = getenv("LOG_CHANNEL", "").strip()
    LOG_CHANNEL_LEVEL = getenv("LOG_CHANNEL_LEVEL", "WARNING").strip().upper() or "WARNING"

    # --- Database (required) -------------------------------------------
    # Only the first connection string is used (entries are separated by ", ").
    DATABASE = getenv("DATABASE", "").split(", ")[0].strip()

    # Not a setting: filled in at start-up from the running bot (the BOT_TOKEN)
    # and served to the website at /api/config, so it never has to be typed in.
    BOT_USERNAME = ""

    # --- Web server ----------------------------------------------------
    PORT = _int("PORT", 8000)
    BASE_URL = getenv("BASE_URL", "https://fyvio.onrender.com").rstrip("/")
    # Extra origins allowed to call the API from a browser. The frontend is
    # served from the same origin as the API, so this is normally empty.
    CORS_ORIGINS = _csv("CORS_ORIGINS")

    # --- Metadata / bot behaviour --------------------------------------
    # Movie / series details come from TMDB (backend/helper/tmdb.py). Either the
    # v3 "API Key" or the "API Read Access Token" works.
    TMDB_API = getenv("TMDB_API", "").strip()
    UPSTREAM_REPO = getenv("UPSTREAM_REPO", "")
    UPSTREAM_BRANCH = getenv("UPSTREAM_BRANCH", "main")
    MULTI_CLIENT = _bool("MULTI_CLIENT")
    # True: name each file by its Telegram caption (file name if there is none).
    # False: name it by its file name.
    USE_CAPTION = _bool("USE_CAPTION")
    # TMDB link applied to every new file until removed (`/set`).
    USE_DEFAULT_ID = getenv("USE_DEFAULT_ID") or None

    # --- Login: Google reCAPTCHA v2 + session --------------------------
    # reCAPTCHA v2 "I'm not a robot" checkbox keys from
    # https://www.google.com/recaptcha/admin . The site key is public (the
    # frontend fetches it from /api/auth/config at runtime, so it needs no
    # rebuild); the secret key must only ever live in the environment.
    RECAPTCHA_SITE_KEY = getenv("RECAPTCHA_SITE_KEY", "").strip()
    RECAPTCHA_SECRET_KEY = getenv("RECAPTCHA_SECRET_KEY", "").strip()
    # Public Firebase Web API key (same value as VITE_FIREBASE_API_KEY). The
    # server uses it to check the email/password against Firebase Auth.
    FIREBASE_API_KEY = getenv("FIREBASE_API_KEY", "").strip()
    # Firebase project id: sign-up saves the user's name in its Firestore.
    FIREBASE_PROJECT_ID = getenv("FIREBASE_PROJECT_ID", "").strip()
    # Signs the login session cookie. Set a long random value in production;
    # if empty a random one is generated at start-up (sessions then end on
    # every restart).
    SESSION_SECRET = getenv("SESSION_SECRET", "")
    SESSION_TTL_DAYS = _int("SESSION_TTL_DAYS", 7)

    @classmethod
    def missing_required(cls) -> list:
        """Names of required settings that are not configured."""
        missing = []
        if not cls.API_ID:
            missing.append("API_ID")
        if not cls.API_HASH:
            missing.append("API_HASH")
        if not cls.BOT_TOKEN:
            missing.append("BOT_TOKEN")
        if not cls.DATABASE:
            missing.append("DATABASE")
        return missing
