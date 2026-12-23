"""
Telegram Bot Polling Runner (Local Development Mode)
----------------------------------------------------
Runs clean async long-polling inside FastAPI's lifespan when
TELEGRAM_BOT_TOKEN is configured and TELEGRAM_MODE == 'polling'.
Zero external tunnel required on localhost.
"""

import asyncio
from typing import Optional

from config import Config
from database import SessionLocal
from integrations.telegram.sender import TelegramSender
from integrations.telegram.handlers import handle_telegram_update

_POLL_TASK: Optional[asyncio.Task] = None
_STOP_EVENT: Optional[asyncio.Event] = None
_DISCOVERED_BOT_USERNAME: str = ""


def get_bot_username() -> str:
    return _DISCOVERED_BOT_USERNAME or Config.TELEGRAM_BOT_USERNAME


async def _poll_loop(sender: TelegramSender, stop_event: asyncio.Event) -> None:
    global _DISCOVERED_BOT_USERNAME
    me = await sender.get_me()
    if me and me.get("username"):
        _DISCOVERED_BOT_USERNAME = me["username"]
        print(f"[Telegram] Connected cleanly as @{_DISCOVERED_BOT_USERNAME} (polling mode)")
    else:
        print("[Telegram] Warning: could not verify bot token via getMe.")

    await sender.delete_webhook(drop_pending_updates=False)
    offset: Optional[int] = None

    while not stop_event.is_set():
        try:
            updates = await sender.get_updates(offset=offset, timeout=20)
            for upd in updates:
                uid = upd.get("update_id")
                if uid is not None:
                    offset = int(uid) + 1
                db = SessionLocal()
                try:
                    await handle_telegram_update(db, sender, upd)
                finally:
                    db.close()
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[Telegram] Polling loop error: {type(e).__name__}: {e}")
            await asyncio.sleep(3)


async def start_telegram_bot() -> None:
    global _POLL_TASK, _STOP_EVENT, _DISCOVERED_BOT_USERNAME
    if not Config.TELEGRAM_BOT_TOKEN or Config.TELEGRAM_MODE == "off":
        print("[Telegram] Bot token not configured — Telegram polling inactive.")
        return

    sender = TelegramSender(Config.TELEGRAM_BOT_TOKEN)
    if Config.TELEGRAM_MODE == "webhook":
        me = await sender.get_me()
        if me and me.get("username"):
            _DISCOVERED_BOT_USERNAME = me["username"]
        print(f"[Telegram] Running in webhook mode (@{get_bot_username() or 'bot'}).")
        return

    if _POLL_TASK and not _POLL_TASK.done():
        return
    _STOP_EVENT = asyncio.Event()
    _POLL_TASK = asyncio.create_task(_poll_loop(sender, _STOP_EVENT))


async def stop_telegram_bot() -> None:
    global _POLL_TASK, _STOP_EVENT
    if _STOP_EVENT:
        _STOP_EVENT.set()
    if _POLL_TASK and not _POLL_TASK.done():
        _POLL_TASK.cancel()
        try:
            await _POLL_TASK
        except asyncio.CancelledError:
            pass
    _POLL_TASK = None
