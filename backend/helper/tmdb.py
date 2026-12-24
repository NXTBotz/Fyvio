"""A small client for TMDB's v3 REST API (https://developer.themoviedb.org/reference).

This replaces the `themoviedb` package: its constructor argument was renamed between
1.x and 2.x, which broke installs that left the version open. The REST API is
stable and httpx is already a dependency.

TMDB_API may be either credential TMDB gives out:
  * the v3 "API Key" (32 hex characters)       -> sent as the `api_key` parameter
  * the "API Read Access Token" (a long 'eyJ...') -> sent as a Bearer token

Errors are TMDBError subclasses whose messages never contain the key. Rate limits
(429) and temporary server errors are retried a couple of times.
"""
import asyncio

import httpx

from backend.config import Telegram
from backend.logger import LOGGER

API = "https://api.themoviedb.org/3"
TIMEOUT = 15
RETRIES = 2            # extra attempts after the first one
RETRY_STATUS = {429, 500, 502, 503, 504}
FIRST_WAIT = 0.5       # seconds before the first retry; times 3 for each one after
MAX_WAIT = 5           # longest "Retry-After" that is honoured, in seconds

_sleep = asyncio.sleep  # a name of our own so tests can skip the waiting


class TMDBError(Exception):
    """TMDB could not give an answer."""


class TMDBNotConfigured(TMDBError):
    """TMDB_API is empty."""


class TMDBAuthError(TMDBError):
    """TMDB rejected the key."""


class TMDBNotFound(TMDBError):
    """TMDB has nothing under that id."""


def _retry_wait(response, default: float) -> float:
    try:
        return min(float(response.headers.get("Retry-After", "")), MAX_WAIT)
    except (TypeError, ValueError):
        return default


def _problem(status: int, response, path: str) -> TMDBError:
    if status == 401:
        return TMDBAuthError(
            "TMDB rejected TMDB_API (HTTP 401): use the 'API Key' or the 'API Read Access Token' "
            "from https://www.themoviedb.org/settings/api"
        )
    if status == 404:
        return TMDBNotFound(f"TMDB has nothing at {path}")
    try:
        message = response.json().get("status_message") or ""
    except Exception:
        message = ""
    return TMDBError(f"TMDB answered HTTP {status}" + (f": {message}" if message else ""))


async def _get(path: str, **params):
    key = (Telegram.TMDB_API or "").strip()
    if not key:
        raise TMDBNotConfigured("TMDB_API is empty")

    headers = {"Accept": "application/json"}
    query = {name: value for name, value in params.items() if value is not None}
    query.setdefault("language", "en-US")
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    else:
        query["api_key"] = key

    wait = FIRST_WAIT
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers) as client:
        for attempt in range(RETRIES + 1):
            last = attempt == RETRIES
            try:
                response = await client.get(f"{API}{path}", params=query)
            except httpx.TransportError as e:  # timeout, connection refused, DNS ...
                if last:
                    raise TMDBError(f"could not reach TMDB ({type(e).__name__})") from None
                await _sleep(wait)
                wait *= 3
                continue

            status = response.status_code
            if status == 200:
                try:
                    return response.json()
                except ValueError:
                    raise TMDBError("TMDB sent a reply that is not JSON") from None
            if status in RETRY_STATUS and not last:
                await _sleep(_retry_wait(response, wait))
                wait *= 3
                continue
            raise _problem(status, response, path)


async def search_movie(query: str, year=None) -> list:
    return (await _get("/search/movie", query=query, year=year)).get("results") or []


async def search_tv(query: str, year=None) -> list:
    return (await _get("/search/tv", query=query, first_air_date_year=year)).get("results") or []


async def movie(movie_id) -> dict:
    return await _get(f"/movie/{int(movie_id)}")


async def tv(tv_id) -> dict:
    return await _get(f"/tv/{int(tv_id)}")


async def episode(tv_id, season, episode_number) -> dict:
    return await _get(f"/tv/{int(tv_id)}/season/{int(season)}/episode/{int(episode_number)}")


async def check_key() -> bool:
    """Log whether TMDB_API works (used once at start-up). Never raises."""
    if not (Telegram.TMDB_API or "").strip():
        LOGGER.warning("TMDB_API is not set: new files cannot be added until it is. "
                       "Get a free key at https://www.themoviedb.org/settings/api")
        return False
    try:
        await _get("/configuration")
    except Exception as e:
        LOGGER.error(f"TMDB check failed: {e}")
        return False
    LOGGER.info("TMDB key accepted")
    return True
