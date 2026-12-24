from pyrogram import Client

from backend.config import Telegram

# Main bot client. `plugins` makes Pyrogram import every module under
# backend/pyrofork/plugins when the client starts (path is resolved from the
# working directory, so the app must be started from the repository root:
# `python -m backend`).
StreamBot = Client(
    name="bot",
    api_id=Telegram.API_ID,
    api_hash=Telegram.API_HASH,
    bot_token=Telegram.BOT_TOKEN,
    plugins={"root": "backend.pyrofork.plugins"},
    sleep_threshold=20,
    workers=6,
    max_concurrent_transmissions=10,
)

# client index -> Client, and client index -> number of active streams.
# Filled in by backend.pyrofork.clients.initialize_clients().
multi_clients = {}
work_loads = {}
