from fastapi import APIRouter, Response

from backend.config import Telegram

router = APIRouter(prefix="/api", tags=["site"])


@router.get("/config")
async def site_config(response: Response):
    """Public, non-secret values the website needs at runtime.

    `bot_username` is read from the running Telegram bot, so the website can
    build its t.me links without anyone configuring the username.
    """
    # Not cached: it is empty until the bot has finished starting.
    response.headers["Cache-Control"] = "no-store"
    return {"bot_username": Telegram.BOT_USERNAME or None}
