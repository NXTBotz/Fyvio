"""The owner's /set command: one TMDB link that new files are matched to.

    /set https://www.themoviedb.org/tv/1396      (or: /set tv 1396)
    /set https://www.themoviedb.org/movie/603    (or: /set movie 603)
    /set show                                    what is set now
    /set                                         clear it

While a link is set, every new file is added to that title: with a series link
the file name only has to give the episode number, with a movie link the name
does not matter. The link is checked with TMDB
before it is accepted, and kept in the database so a restart does not lose it.
"""
import re

from backend.config import Telegram
from backend.logger import LOGGER
from backend import db
from backend.helper import tmdb
from backend.helper.pyro import extract_tmdb_ref

SETTING_KEY = "default_tmdb_link"   # document _id in the deploy_config collection
USAGE = (
    "Use one of:\n"
    "/set https://www.themoviedb.org/tv/1396\n"
    "/set https://www.themoviedb.org/movie/603\n"
    "/set tv 1396   or   /set movie 603\n"
    "/set show   (what is set now)\n"
    "/set   (on its own: clear it)"
)


def canonical(kind: str, tmdb_id) -> str:
    return f"https://www.themoviedb.org/{kind}/{int(tmdb_id)}"


def parse(args: list):
    """What the owner typed after /set.

    Returns ("clear",), ("show",), ("set", kind, id) or ("bad", reason).
    """
    args = [a.strip() for a in args if a.strip()]
    if not args:
        return ("clear",)
    if len(args) == 1:
        if args[0].lower() in ("show", "status"):
            return ("show",)
        ref = extract_tmdb_ref(args[0])
        if ref and "themoviedb.org" in args[0].lower():
            return ("set", ref[0], int(ref[1]))
        return ("bad", "That is not a TMDB link (it should look like https://www.themoviedb.org/tv/1396).")
    if len(args) == 2 and args[0].lower() in ("tv", "movie") and re.fullmatch(r"[0-9]+", args[1]):
        return ("set", args[0].lower(), int(args[1]))
    return ("bad", "Too many or unclear words after /set.")


def _kind_label(kind: str) -> str:
    return "series" if kind == "tv" else "movie"


def _year(details: dict) -> str:
    match = re.match(r"(\d{4})", str(details.get("first_air_date") or details.get("release_date") or ""))
    return match.group(1) if match else ""


async def load() -> None:
    """At start-up: take the saved link from the database (a saved clear beats USE_DEFAULT_ID). Never raises."""
    try:
        saved = await db.get_setting(SETTING_KEY)
    except Exception as e:
        LOGGER.warning(f"Could not read the saved /set link: {type(e).__name__}: {e}")
        return
    if saved is None:
        return                                   # never used /set: keep USE_DEFAULT_ID from the environment
    if saved == "":
        Telegram.USE_DEFAULT_ID = None
        return
    if extract_tmdb_ref(str(saved)):
        Telegram.USE_DEFAULT_ID = str(saved)
        LOGGER.info(f"Default TMDB link restored: {saved}")
    else:
        LOGGER.warning("The saved /set link is not a TMDB link: ignoring it")


async def handle(args: list) -> str:
    """Carry out /set and return the reply text. Never raises."""
    try:
        action = parse(args)
        if action[0] == "bad":
            return f"{action[1]}\n\n{USAGE}"
        if action[0] == "show":
            current = Telegram.USE_DEFAULT_ID
            return f"Default TMDB link: {current}" if current else "No default is set: files are matched by their names."
        if action[0] == "clear":
            return await _clear()
        return await _set(action[1], action[2])
    except Exception as e:  # the owner always gets an answer
        LOGGER.error(f"/set failed: {type(e).__name__}: {e}", exc_info=True)
        return f"An error occurred: {type(e).__name__}: {e}"


async def _save(value: str) -> str:
    """Keep the choice across restarts. Returns a note for the reply ('' when it worked)."""
    try:
        await db.set_setting(SETTING_KEY, value)
        return ""
    except Exception as e:
        LOGGER.warning(f"Could not save the /set link: {type(e).__name__}: {e}")
        return "\n⚠️ It could not be saved, so it will be forgotten when the bot restarts."


async def _clear() -> str:
    previous = Telegram.USE_DEFAULT_ID
    Telegram.USE_DEFAULT_ID = None
    note = await _save("")
    if previous:
        return f"Removed the default (it was {previous}). New files are matched by their names.{note}"
    return f"No default was set. New files are matched by their names.{note}"


async def _set(kind: str, tmdb_id: int) -> str:
    link = canonical(kind, tmdb_id)
    # Ask TMDB first: a typo'd id or a wrong key should be noticed now, not after a batch is uploaded.
    problem = ""
    try:
        details = await (tmdb.tv(tmdb_id) if kind == "tv" else tmdb.movie(tmdb_id))
    except tmdb.TMDBNotFound:
        return f"TMDB has no {_kind_label(kind)} with id {tmdb_id}, so nothing was changed. Check the link."
    except Exception as e:
        details, problem = {}, str(e) or type(e).__name__
    name = details.get("name") or details.get("title") or ""

    Telegram.USE_DEFAULT_ID = link
    note = await _save(link)
    shown = f"{name} ({_year(details)})".replace(" ()", "") if name else link
    reply = (
        f"✅ Default set: {shown}\n{link}\n"
        "Every new file is added to it"
        f"{' (the name needs an episode number, e.g. S01E05, E05 or 05)' if kind == 'tv' else ''}. "
        "Send /set on its own when you are done."
    )
    if problem:
        reply += f"\n⚠️ TMDB could not confirm it right now ({problem}), but it is saved."
    return reply + note
