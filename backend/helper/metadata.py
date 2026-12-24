"""Look up movie / series details for a file that was posted in AUTH_CHANNEL.

The details come from TMDB (backend/helper/tmdb.py, needs TMDB_API). A TMDB link
set with `/set`, or written in the file name, pins the title; otherwise the title
is searched.
"""
import asyncio
import re

import PTN

from backend.config import Telegram
from backend.helper import tmdb
from backend.helper.episodes import parse_episode
from backend.helper.pyro import extract_tmdb_ref, normalize_languages
from backend.logger import LOGGER

# Files forwarded to the channel in bulk must not hit TMDB all at once.
_LOOKUPS = asyncio.Semaphore(2)


def _tmdb_number(value):
    """A numeric TMDB id from `/set` or the filename, else None."""
    return int(value) if value and re.fullmatch(r"[0-9]+", str(value)) else None


def _year_of(value) -> int:
    """Year of a 'YYYY-MM-DD' string (or a date), or 0 when there is none."""
    if not value:
        return 0
    year = getattr(value, "year", None)
    if year is None:
        found = re.match(r"(\d{4})", str(value))
        year = found.group(1) if found else 0
    return int(year)


def _names(items) -> list:
    return [item["name"] for item in items or [] if isinstance(item, dict) and item.get("name")]


def _tmdb_failure(e) -> str:
    return str(e) if isinstance(e, tmdb.TMDBError) else f"{type(e).__name__}: {e}"


def _tmdb_image(path, size: str) -> str:
    return f"https://image.tmdb.org/t/p/{size}{path}" if path else ""


UNKNOWN_QUALITY = "Unknown"
QUALITY_PEEK_TIMEOUT = 60  # seconds allowed to look inside a file for its resolution


async def _quality_from_media(media) -> str:
    """Resolution label for a file whose name does not say (the database needs one).

    In order: the height Telegram reports for a video, a look at the first megabyte
    of the file (backend/helper/mediainfo.py), else "Unknown". Never raises.
    """
    try:
        from backend.helper.mediainfo import get_media_quality, quality_from_height

        height = getattr(media, "height", None)
        if isinstance(height, int) and height > 0:
            return quality_from_height(height)
        if media is not None:
            found = await asyncio.wait_for(get_media_quality(media), QUALITY_PEEK_TIMEOUT)
            if found:
                return found
    except Exception as e:
        LOGGER.warning(f"Could not work out the resolution of the file: {type(e).__name__}: {e}")
    return UNKNOWN_QUALITY


def choose_title(caption, file_name, file_id, use_caption: bool) -> str:
    """The text used to look the media up.

    USE_CAPTION=True   -> the caption; the file name if there is no caption.
    USE_CAPTION=False  -> the file name. Only when the file has no name at all
                          (common for videos sent as "video") the caption is used,
                          then the file id, rather than a meaningless id alone.
    """
    caption = (caption or "").replace("\n", "\\n").strip()
    if use_caption and caption:
        return caption
    if file_name:
        return file_name
    return caption or file_id


# --------------------------------------------------------------------------
# Series
# --------------------------------------------------------------------------
async def _tv_from_tmdb(title, season, episode, year, default_id, strict=False):
    """Series details from TMDB, or None if TMDB has nothing / cannot be reached."""
    try:
        details, tv_id = None, _tmdb_number(default_id)
        if tv_id is not None:
            try:
                details = await tmdb.tv(tv_id)
            except tmdb.TMDBNotFound:
                if strict:  # /set: never put the file under another title
                    return None
                LOGGER.warning(f"TMDB id {tv_id} is not a TV show; searching by title instead")
        if details is None:
            if not title:
                return None
            results = await tmdb.search_tv(title, year)
            if not results and year:  # the year in a file name is often wrong
                results = await tmdb.search_tv(title)
            if not results:
                LOGGER.warning(f"TMDB has no TV result for '{title}'")
                return None
            tv_id = results[0]["id"]
            details = await tmdb.tv(tv_id)

        try:
            ep = await tmdb.episode(tv_id, season, episode)
        except Exception as e:  # the show is known, only this episode is not
            LOGGER.warning(f"TMDB has no details for '{title}' S{season}E{episode}: {_tmdb_failure(e)}")
            ep = {}

        return {
            "tmdb_id": details["id"],
            "title": details.get("name") or title,
            "year": _year_of(details.get("first_air_date")),
            "rate": details.get("vote_average") or 0,
            "description": details.get("overview") or "",
            "total_seasons": details.get("number_of_seasons") or 0,
            "total_episodes": details.get("number_of_episodes") or 0,
            "poster": _tmdb_image(details.get("poster_path"), "w500"),
            "backdrop": _tmdb_image(details.get("backdrop_path"), "original"),
            "status": details.get("status") or "Unknown",
            "genres": _names(details.get("genres")),
            "episode_title": ep.get("name") or f"S{season}E{episode}",
            "episode_backdrop": _tmdb_image(ep.get("still_path"), "original"),
        }
    except Exception as e:
        LOGGER.warning(f"TMDB lookup failed for '{title}' S{season}E{episode}: {_tmdb_failure(e)}")
        return None


async def fetch_tv_metadata(title: str, season: int, episode: int, year=None, quality=None,
                            default_id=None, languages=None, rip=None, strict=False) -> dict:
    try:
        data = await _tv_from_tmdb(title, season, episode, year, default_id, strict)
        if not data:
            LOGGER.warning(f"No metadata found for '{title}' S{season}E{episode}")
            return None

        LOGGER.info(f"Metadata fetched for {data['title']} S{season}E{episode}")
        return {
            **data,
            "media_type": "tv",
            "season_number": season,
            "episode_number": episode,
            "quality": quality,
            "languages": languages or ["hi"],
            "rip": rip or "Blu-ray",
        }
    except Exception as e:
        LOGGER.error(f"Error fetching TV metadata for '{title}' S{season}E{episode}: {e}", exc_info=True)
        return None


# --------------------------------------------------------------------------
# Movies
# --------------------------------------------------------------------------
async def _movie_from_tmdb(title, year, default_id, strict=False):
    """Movie details from TMDB, or None if TMDB has nothing / cannot be reached."""
    try:
        details, movie_id = None, _tmdb_number(default_id)
        if movie_id is not None:
            try:
                details = await tmdb.movie(movie_id)
            except tmdb.TMDBNotFound:
                if strict:
                    return None
                LOGGER.warning(f"TMDB id {movie_id} is not a movie; searching by title instead")
        if details is None:
            if not title:
                return None
            results = await tmdb.search_movie(title, year)
            if not results and year:  # the year in a file name is often wrong
                results = await tmdb.search_movie(title)
            if not results:
                LOGGER.warning(f"TMDB has no movie result for '{title}'")
                return None
            details = await tmdb.movie(results[0]["id"])

        return {
            "tmdb_id": details["id"],
            "title": details.get("title") or title,
            "year": _year_of(details.get("release_date")),
            "rate": details.get("vote_average") or 0,
            "description": details.get("overview") or "",
            "poster": _tmdb_image(details.get("poster_path"), "w500"),
            "backdrop": _tmdb_image(details.get("backdrop_path"), "original"),
            "runtime": details.get("runtime") or 0,
            "genres": _names(details.get("genres")),
        }
    except Exception as e:
        LOGGER.warning(f"TMDB lookup failed for '{title}': {_tmdb_failure(e)}")
        return None


async def fetch_movie_metadata(title: str, year=None, quality=None, default_id=None,
                               languages=None, rip=None, strict=False) -> dict:
    try:
        data = await _movie_from_tmdb(title, year, default_id, strict)
        if not data:
            LOGGER.warning(f"No metadata found for '{title}' ({year})")
            return None

        LOGGER.info(f"Metadata fetched for '{data['title']}' ({data['year']})")
        return {
            **data,
            "media_type": "movie",
            "quality": quality,
            "languages": languages or ["hi"],
            "rip": rip or "Blu-ray",
        }
    except Exception as e:
        LOGGER.error(f"Unhandled error in fetch_movie_metadata for '{title}': {e}", exc_info=True)
        return None


# --------------------------------------------------------------------------
# Entry point used by the bot
# --------------------------------------------------------------------------
async def metadata(filename: str, media, raw_name: str = None) -> dict:
    """Details for one file. With /set active, the file goes to that TMDB title,
    whatever title its name carries. `raw_name` is the name before cleaning."""
    try:
        parsed = PTN.parse(filename)
        if "excess" in parsed and any("combined" in str(item).lower() for item in parsed["excess"]):
            LOGGER.info(f"Skipping {filename} due to 'combined' in excess")
            return None

        pinned = None
        if Telegram.USE_DEFAULT_ID:
            pinned = extract_tmdb_ref(Telegram.USE_DEFAULT_ID)
        kind = pinned[0] if pinned else None

        title = parsed.get("title")
        year = parsed.get("year")
        quality = parsed.get("resolution")
        languages = normalize_languages(parsed.get("language"))
        rip = parsed.get("quality")

        found = None
        if kind != "movie":  # a pinned movie takes every file, numbered or not
            found = parse_episode(raw_name or filename, pinned=kind == "tv")
        if found == "range":
            LOGGER.warning(f"Several episodes in one file are not supported: {filename}")
            return None

        season = episode = None
        if found:
            season, episode = found["season"], found["episode"]
            title = found["title"] or title
        elif kind != "movie":
            season, episode = parsed.get("season"), parsed.get("episode")
            if isinstance(season, list) or isinstance(episode, list):
                LOGGER.warning(f"Invalid format: Season/Episode is list — {filename}, parsed: {parsed}")
                return None
            if kind == "tv" or season or episode:
                LOGGER.warning(f"No episode number found in: {filename}")
                return None

        is_series = kind == "tv" or (kind is None and episode is not None)

        default_id = pinned[1] if pinned else None
        if not pinned:  # otherwise a TMDB link written in the file name
            ref = extract_tmdb_ref(filename)
            if ref and ref[0] == ("tv" if is_series else "movie"):
                default_id = ref[1]

        if not (title or default_id):
            LOGGER.info(f"No title parsed from: {filename} (parsed: {parsed})")
            return None

        title = title or ""
        async with _LOOKUPS:
            if is_series:
                LOGGER.info(f"Fetching TV metadata for: {title} S{season}E{episode}")
                result = await fetch_tv_metadata(title, season, episode, year, quality,
                                                 default_id, languages, rip, strict=bool(pinned))
            else:
                LOGGER.info(f"Fetching movie metadata for: {title} ({year})")
                result = await fetch_movie_metadata(title, year, quality, default_id,
                                                    languages, rip, strict=bool(pinned))
            if result and not result.get("quality"):  # no "1080p" in the file name
                result["quality"] = await _quality_from_media(media)
                LOGGER.info(f"No resolution in the file name of '{title}': using {result['quality']}")
            return result

    except Exception as e:
        LOGGER.error(f"Unhandled error while parsing metadata for {filename}: {e}")
        return None
