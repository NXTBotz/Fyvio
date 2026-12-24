import sys
from asyncio import get_event_loop, sleep as asleep
from traceback import format_exc
from pyrogram import idle
from backend import __version__, db
from backend.config import Telegram
from backend.logger import LOGGER
from backend.helper import log_channel
log_channel.install()  # start collecting warnings/errors now; they are posted once the bot is online
from backend.fastapi import server
from backend.helper import tmdb, default_id
from backend.helper.bot_commands import register_bot_commands
from backend.helper.pyro import restart_notification
from backend.pyrofork import StreamBot
from backend.pyrofork.clients import initialize_clients

loop = get_event_loop()

async def start_services():
    try:
        missing = Telegram.missing_required()
        if missing:
            raise RuntimeError(
                "Missing required environment variables: " + ", ".join(missing)
                + ". Set them in the Render dashboard (or config.env locally)."
            )

        LOGGER.info(f"Initializing Project-Stream v-{__version__}")
        await asleep(1.2)

        await db.connect()
        await asleep(1.2)
        await tmdb.check_key()  # logs whether TMDB_API works; never stops the start-up
        await default_id.load()  # the /set link saved before the last restart; never raises
        
        await StreamBot.start()
        StreamBot.username = StreamBot.me.username
        Telegram.BOT_USERNAME = StreamBot.username or ""
        LOGGER.info(f"Bot Client : [@{StreamBot.username}]")
        await register_bot_commands(StreamBot, Telegram.OWNER_ID)  # the bot's "/" menu; never raises
        await log_channel.connect(  # LOG_CHANNEL: posts warnings/errors; never stops the start-up
            StreamBot,
            f"🟢 <b>Bot started</b>\nVersion: {__version__}\nBot: @{StreamBot.username}",
        )

        await asleep(1.2)
        LOGGER.info("Initializing Multi Clients...")
        await initialize_clients()

        await asleep(2)
        LOGGER.info('Initializing Project-S Web Server...')
        await restart_notification()
        loop.create_task(server.serve())

        LOGGER.info("Project-S Started Successfully!")
        await idle()
    except Exception:
        LOGGER.error("Error during startup:\n" + format_exc())
        raise

async def stop_services():
    try:
        LOGGER.info("Stopping services...")
        if StreamBot.is_connected:
            await log_channel.close()  # sends what is still waiting; never raises
            await StreamBot.stop()
        await db.disconnect()
        LOGGER.info("Services stopped successfully.")
    except Exception:
        LOGGER.error("Error during shutdown:\n" + format_exc())

if __name__ == '__main__':
    exit_code = 0
    try:
        loop.run_until_complete(start_services())
    except KeyboardInterrupt:
        LOGGER.info('Service Stopping...')
    except Exception:
        # start_services() already logged the details. Exit non-zero so the
        # platform shows the deploy as failed instead of "exited normally".
        exit_code = 1
    finally:
        loop.run_until_complete(stop_services())
        loop.stop()
    sys.exit(exit_code)