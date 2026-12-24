# ---------------------------------------------------------------------------
# Stage 1: build the React frontend (Vite -> /app/frontend/dist)
# ---------------------------------------------------------------------------
FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund

# Render passes the service's environment variables to the build as build args
# of the same name, but only those declared with ARG *inside this stage*.
# Vite bakes VITE_* values into the public JS bundle, so never put a real
# secret in any of these.
# VITE_BASE_URL is intentionally empty: the site and the API share one origin.
ARG VITE_BASE_URL=""
# The site name and Telegram channel link are written in frontend/src/siteConfig.js,
# and the bot's username is read from the running bot: neither is a build setting.
ARG VITE_API_URL=""
ARG VITE_API_KEY=""
ARG VITE_SHORTNER_TIME=""
ENV VITE_BASE_URL=$VITE_BASE_URL \
    VITE_API_URL=$VITE_API_URL \
    VITE_API_KEY=$VITE_API_KEY \
    VITE_SHORTNER_TIME=$VITE_SHORTNER_TIME

COPY frontend/ .
RUN npm run build


# ---------------------------------------------------------------------------
# Stage 2: Python backend that also serves the built frontend
# ---------------------------------------------------------------------------
# Keep this on Python 3.11 (x86_64, which is what Render runs): TgCrypto, which
# the Telegram client uses, only publishes prebuilt Linux wheels up to 3.11, and
# this slim image has no C compiler. On 3.12+ (or an ARM machine, e.g. Apple
# Silicon) `pip install` would try to compile it and fail unless you add
# `apt-get install -y gcc` first.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Backend code, and the frontend build in /app/static (where backend/fastapi/
# main.py looks for it).
COPY backend/ ./backend/
COPY --from=frontend-builder /app/frontend/dist ./static

# Run as a non-root user. /app must stay writable: the bot writes log.txt and
# its Telegram session file in the working directory.
RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

# Render sets PORT at runtime; 8000 is only the default for local `docker run`.
ENV PORT=8000
EXPOSE 8000

# Must be started from /app (the repository root) as a module: this starts the
# database, the Telegram client(s) AND the web server, and lets Pyrogram find
# its plugins. Do not start it with `uvicorn ...` directly.
CMD ["python", "-m", "backend"]
