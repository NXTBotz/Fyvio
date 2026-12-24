"""Post the bot's warnings and errors to a Telegram channel of their own (LOG_CHANNEL).

The channel is for the bot's messages to you and is kept apart from AUTH_CHANNEL,
which only holds files. Everything that is logged at LOG_CHANNEL_LEVEL (default
WARNING) or above is sent, plus a "Bot started" note. At shutdown whatever is still
waiting is sent, with no closing message.

How it behaves:
  * install() runs first thing and starts collecting, so problems found while the
    app boots are not lost; connect() starts sending once the bot is online.
  * Sending never blocks the app. Messages are batched (one flush every few
    seconds), identical ones are merged ("x3"), at most ~20 are sent a minute
    (Telegram's limit), and if Telegram refuses repeatedly the batch is dropped.
  * Tokens, passwords and keys are masked before anything leaves the server.
  * If the channel cannot be used (bot not an admin, wrong id ...) the app says
    why in its normal log and carries on without it. It never stops the bot.

Errors before the bot has connected to Telegram (a missing setting, MongoDB down)
cannot be sent: they are only in the normal log.
"""
import asyncio
import contextvars
import html
import logging
import os
import re
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait

from backend.config import Telegram

# This module's own problems go to the console / log.txt only, never to the channel.
_log = logging.getLogger("backend.log_channel")

MAX_MESSAGE = 3800     # Telegram's limit is 4096 characters
MAX_ENTRY = 1800       # characters of one log entry kept (the end, where a traceback says what failed)
MAX_PENDING = 300      # entries waiting to be sent; more than this are dropped and counted
FLUSH_EVERY = 5        # seconds between batches
SEND_GAP = 3.0         # seconds between two messages: about 20 a minute
FAIL_WAIT = 30         # seconds to wait after a failed send; doubles each time
MAX_FAIL_WAIT = 600
GIVE_UP_AFTER = 3      # failed attempts before a batch is dropped
MAX_FLOOD_WAIT = 60
STOP_TIMEOUT = 10      # seconds allowed for the final flush at shutdown

IST = timezone(timedelta(hours=5, minutes=30))
ICONS = {logging.DEBUG: "🐞", logging.INFO: "ℹ️", logging.WARNING: "⚠️", logging.ERROR: "🔴", logging.CRITICAL: "🔥"}
HINT = ("Add the bot to that channel as an admin who may post messages, and set LOG_CHANNEL to the "
        "channel id (like -1001234567890) or its @username.")

# True while this module is sending: whatever gets logged meanwhile is not queued again,
# otherwise a failing send would keep producing the very errors it is trying to report.
_SENDING = contextvars.ContextVar("log_channel_sending", default=False)


# ---------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------
def parse_channel(value):
    """LOG_CHANNEL -> an int id, an @username (without the @), or None when empty / unusable."""
    value = (str(value) if value is not None else "").strip()
    if not value:
        return None
    if re.fullmatch(r"-?[0-9]+", value):
        return int(value)
    value = re.sub(r"^(https?://)?(www\.)?t\.me/", "", value, flags=re.I).lstrip("@").strip("/")
    return value if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,}", value) else None


def parse_level(value) -> int:
    """LOG_CHANNEL_LEVEL -> a logging level. Unknown values mean WARNING."""
    text = str(value or "").strip().upper()
    if text == "WARN":
        text = "WARNING"
    level = logging.getLevelName(text) if text else None
    return level if isinstance(level, int) and level > 0 else logging.WARNING


# ---------------------------------------------------------------------------
# masking secrets
# ---------------------------------------------------------------------------
_PATTERNS = [
    (re.compile(r"(?i)\b(api_?key|access_?token|token|secret|password|passwd)=([^&\s\"'<>]+)"), r"\1=***"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{10,}"), r"\1***"),
    (re.compile(r"\b[0-9]{6,12}:[A-Za-z0-9_-]{30,}\b"), "***"),                        # Telegram bot tokens
    (re.compile(r"(?i)(mongodb(?:\+srv)?://[^:/@\s]+:)[^@\s]+@"), r"\1***@"),           # password in a MongoDB URI
]


def _known_secrets() -> list:
    values = [getattr(Telegram, name, "") for name in
              ("BOT_TOKEN", "API_HASH", "TMDB_API", "DATABASE", "RECAPTCHA_SECRET_KEY", "SESSION_SECRET")]
    values += [v for k, v in os.environ.items() if k.startswith("MULTI_TOKEN")]
    return sorted({v.strip() for v in values if isinstance(v, str) and len(v.strip()) >= 8}, key=len, reverse=True)


def redact(text: str) -> str:
    """Mask the configured secrets and anything shaped like a token, key or password."""
    for secret in _known_secrets():
        text = text.replace(secret, "***")
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


# ---------------------------------------------------------------------------
# turning log records into messages
# ---------------------------------------------------------------------------
class Entry:
    __slots__ = ("levelno", "where", "logger", "text", "time", "count")

    def __init__(self, record: logging.LogRecord):
        text = record.getMessage()
        if record.exc_info and record.exc_info[0] is not None:
            text += "\n" + logging.Formatter().formatException(record.exc_info)
        elif record.exc_text:
            text += "\n" + record.exc_text
        if record.stack_info:
            text += "\n" + record.stack_info
        self.levelno = record.levelno
        self.where = f"{record.filename}:{record.lineno}"
        self.logger = record.name
        self.text = redact(text).strip()
        self.time = record.created
        self.count = 1

    @property
    def key(self):
        return (self.levelno, self.where, self.text)


def render(entry: Entry, budget: int = MAX_ENTRY) -> str:
    """One entry as Telegram HTML, never longer than MAX_MESSAGE."""
    level = logging.getLevelName(entry.levelno)
    when = datetime.fromtimestamp(entry.time, IST).strftime("%d-%b %I:%M:%S %p")
    source = entry.where if entry.logger in ("backend.logger", "root") else f"{entry.logger} · {entry.where}"
    repeat = f" · ×{entry.count}" if entry.count > 1 else ""
    head = (f"{ICONS.get(entry.levelno, '•')} <b>{html.escape(level, quote=False)}</b> · {when} IST{repeat}\n"
            f"<code>{html.escape(source, quote=False)}</code>\n")
    raw = entry.text
    keep = min(len(raw), budget)
    while True:
        body = ("…" if keep < len(raw) else "") + raw[len(raw) - keep:]
        out = head + "<pre>" + html.escape(body, quote=False) + "</pre>"
        if len(out) <= MAX_MESSAGE or keep <= 20:
            return out[:MAX_MESSAGE]
        keep = keep * 2 // 3


def pack(entries: list, dropped: int = 0):
    """Join entries into one message. Returns (text, how many entries it holds, loudest level)."""
    parts, used, size, loudest = [], 0, 0, logging.NOTSET
    if dropped:
        note = f"⚠️ <i>{dropped} log line(s) were dropped because too many arrived at once.</i>"
        parts.append(note)
        size += len(note)
    for entry in entries:
        text = render(entry)
        if parts and size + len(text) + 2 > MAX_MESSAGE:
            break
        parts.append(text)
        size += len(text) + 2
        used += 1
        loudest = max(loudest, entry.levelno)
    return "\n\n".join(parts), used, loudest


# ---------------------------------------------------------------------------
# the handler and the sender
# ---------------------------------------------------------------------------
class _Handler(logging.Handler):
    def __init__(self, channel, level):
        super().__init__(level)
        self.channel = channel

    def emit(self, record):
        if _SENDING.get() or record.name == _log.name:
            return
        try:
            self.channel.add(record)
        except Exception:
            self.handleError(record)


class LogChannel:
    def __init__(self, chat_id, level=logging.WARNING, sleep=asyncio.sleep):
        self.chat_id = chat_id
        self.level = level
        self.bot = None
        self.handler = _Handler(self, level)
        self._sleep = sleep                       # replaced in tests so nothing really waits
        self._lock = threading.Lock()             # records can arrive from any thread
        self._pending = OrderedDict()
        self._dropped = 0
        self._task = None
        self._failures = 0
        self._attached = []

    # -- collecting ---------------------------------------------------------
    def add(self, record):
        entry = Entry(record)
        with self._lock:
            known = self._pending.get(entry.key)
            if known:
                known.count += 1
            elif len(self._pending) >= MAX_PENDING:
                self._dropped += 1
            else:
                self._pending[entry.key] = entry

    def _take(self):
        """Entries for the next message (removed from the queue) and the dropped count."""
        with self._lock:
            entries = list(self._pending.values())
            dropped, self._dropped = self._dropped, 0
        text, used, loudest = pack(entries, dropped)
        with self._lock:
            for entry in entries[:used]:
                self._pending.pop(entry.key, None)
        return text, used, loudest, dropped

    def pending(self) -> int:
        with self._lock:
            return len(self._pending)

    def attach(self):
        """Collect records from the root logger and from uvicorn's error log (which does not propagate)."""
        for name in ("", "uvicorn.error"):
            target = logging.getLogger(name)
            if self.handler not in target.handlers:
                target.addHandler(self.handler)
                self._attached.append(target)

    def detach(self):
        for target in self._attached:
            target.removeHandler(self.handler)
        self._attached = []

    # -- sending ------------------------------------------------------------
    async def _post(self, text, silent):
        await self.bot.send_message(self.chat_id, text, parse_mode=ParseMode.HTML,
                                    disable_web_page_preview=True, disable_notification=silent)

    async def _send(self, text, silent=True) -> bool:
        """Send one message, waiting out FloodWait. False if Telegram keeps refusing."""
        for attempt in range(GIVE_UP_AFTER):
            try:
                await self._post(text, silent)
                self._failures = 0
                return True
            except FloodWait as e:
                await self._sleep(min(int(getattr(e, "value", 5) or 5), MAX_FLOOD_WAIT) + 1)
            except Exception as e:  # (cancellation is not an Exception, so it still propagates)
                self._failures += 1
                _log.warning(f"Could not post to the log channel ({type(e).__name__}: {e})")
                if attempt + 1 < GIVE_UP_AFTER:
                    await self._sleep(min(FAIL_WAIT * 2 ** (self._failures - 1), MAX_FAIL_WAIT))
        return False

    async def flush(self, limit=None):
        """Send what is waiting, at most `limit` messages (None = everything)."""
        token = _SENDING.set(True)
        try:
            sent = 0
            while self.pending() or self._dropped:
                if limit is not None and sent >= limit:
                    break
                text, used, loudest, dropped = self._take()
                if not text:
                    break
                if not await self._send(text, silent=loudest < logging.ERROR):
                    _log.warning(f"Dropped {used} log entries: Telegram did not accept them")
                    with self._lock:
                        self._dropped += used + dropped
                    return False
                sent += 1
                if self.pending() or self._dropped:
                    await self._sleep(SEND_GAP)
            return True
        finally:
            _SENDING.reset(token)

    async def _run(self):
        while True:
            await self._sleep(FLUSH_EVERY)
            try:
                await self.flush()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # nothing here may stop the loop
                _log.warning(f"Log channel flush failed: {type(e).__name__}: {e}")

    # -- life cycle ---------------------------------------------------------
    async def connect(self, bot, note: str) -> bool:
        """Send the first message. On success start the background sender."""
        self.bot = bot
        token = _SENDING.set(True)
        try:
            await self._post(note, False)
        except Exception as e:
            _log.warning(f"Log channel disabled: could not post to {self.chat_id!r} "
                         f"({type(e).__name__}: {e}). {HINT}")
            self.detach()
            return False
        finally:
            _SENDING.reset(token)
        self._task = asyncio.ensure_future(self._run())
        return True

    async def close(self, note: str = ""):
        """Final flush, then a last note. Never raises."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        self.detach()
        if self.bot is None:
            return
        token = _SENDING.set(True)
        try:
            await asyncio.wait_for(self._finish(note), STOP_TIMEOUT)
        except asyncio.TimeoutError:
            _log.warning("Could not finish sending logs at shutdown: it took too long")
        except Exception as e:
            _log.warning(f"Could not finish sending logs at shutdown ({type(e).__name__}: {e})")
        finally:
            _SENDING.reset(token)

    async def _finish(self, note):
        await self.flush()
        if note:
            await self._send(note, silent=True)


# ---------------------------------------------------------------------------
# what the app calls
# ---------------------------------------------------------------------------
channel = None  # the LogChannel in use, or None


def is_log_channel(chat) -> bool:
    """True if `chat` (a pyrogram Chat) is the log channel. The file handler ignores it."""
    wanted = parse_channel(Telegram.LOG_CHANNEL)
    if wanted is None or chat is None:
        return False
    if isinstance(wanted, int):
        return getattr(chat, "id", None) == wanted
    return str(getattr(chat, "username", "") or "").lower() == wanted.lower()


def install() -> bool:
    """Start collecting records if LOG_CHANNEL is set and valid. Call once, as early as possible."""
    global channel
    if channel is not None:
        return True
    raw = (Telegram.LOG_CHANNEL or "").strip()
    if not raw:
        return False
    wanted = parse_channel(raw)
    if wanted is None:
        _log.warning("LOG_CHANNEL is not a channel id (like -1001234567890) or an @username: logs stay in log.txt only")
        return False
    if isinstance(wanted, int) and str(wanted) in {str(a).strip() for a in Telegram.AUTH_CHANNEL}:
        _log.warning("LOG_CHANNEL is the same channel as AUTH_CHANNEL. Use a separate channel for logs; "
                     "the log channel is switched off")
        return False
    channel = LogChannel(wanted, parse_level(Telegram.LOG_CHANNEL_LEVEL))
    channel.attach()
    return True


async def connect(bot, note: str) -> bool:
    """Go online: post `note` and start sending. Returns False (and logs why) if the channel is unusable."""
    global channel
    if channel is None:
        return False
    ok = await channel.connect(bot, note)
    if ok:
        _log.info(f"Log channel connected: {logging.getLevelName(channel.level)} and above are posted to it")
    else:
        channel = None
    return ok


async def close(note: str = "") -> None:
    global channel
    if channel is None:
        return
    current, channel = channel, None
    await current.close(note)
