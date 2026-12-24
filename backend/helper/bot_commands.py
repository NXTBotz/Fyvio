"""The bot's "/" command menu, published to Telegram automatically.

This does what BotFather's /setcommands does by hand, so nothing has to be set
up there. Everyone sees the public commands; the owner's chat also gets the
owner commands. Keep these lists in step with backend/pyrofork/plugins/start.py
(a test checks that every command with a handler is listed here, and vice versa).

Telegram's rules: a command is 1-32 characters of a-z, 0-9 and _ ; a description
is 1-256 characters; at most 100 commands per menu.
"""
from pyrogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from backend.logger import LOGGER

# (command, description)
PUBLIC_COMMANDS = [
    ("start", "Start the bot"),
]
OWNER_COMMANDS = [
    ("set", "Match new files to one TMDB link (/set alone clears)"),
    ("delete", "Delete a title from the site: /delete <site link>"),
    ("log", "Send the bot's log file"),
    ("restart", "Restart the bot"),
]

_owner_commands_set = False


def _as_commands(pairs):
    return [BotCommand(command, description) for command, description in pairs]


async def register_owner_commands(bot, owner_id) -> bool:
    """Give the owner's chat the full menu. Never raises; returns True on success.

    Telegram may refuse this until the owner has opened a chat with the bot, so
    it is retried whenever the owner sends /start (see ensure_owner_commands).
    """
    global _owner_commands_set
    if not owner_id:
        return False
    try:
        await bot.set_bot_commands(
            _as_commands(PUBLIC_COMMANDS + OWNER_COMMANDS),
            scope=BotCommandScopeChat(chat_id=owner_id),
        )
        _owner_commands_set = True
        LOGGER.info("Bot commands registered for the owner")
        return True
    except Exception as e:
        LOGGER.warning(
            f"Could not register the owner's bot commands yet ({e}). "
            "Send /start to the bot from the owner account and it will retry."
        )
        return False


async def ensure_owner_commands(bot, owner_id) -> None:
    """Retry the owner's menu if the start-up attempt did not go through."""
    if not _owner_commands_set:
        await register_owner_commands(bot, owner_id)


async def register_bot_commands(bot, owner_id=0) -> None:
    """Publish the menus. Called once at start-up; a failure never stops the bot."""
    try:
        await bot.set_bot_commands(_as_commands(PUBLIC_COMMANDS), scope=BotCommandScopeDefault())
        LOGGER.info("Bot commands registered for all users")
    except Exception as e:
        LOGGER.warning(f"Could not register the public bot commands: {e}")
    await register_owner_commands(bot, owner_id)
