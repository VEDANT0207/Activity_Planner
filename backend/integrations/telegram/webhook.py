"""
Telegram Webhook Endpoint Router (Production Mode)
--------------------------------------------------
Validates Telegram's X-Telegram-Bot-Api-Secret-Token header before processing.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from config import Config
from database import get_db
from integrations.telegram.sender import TelegramSender
from integrations.telegram.handlers import handle_telegram_update

router = APIRouter(prefix="/api/v1/webhooks", tags=["telegram"])


@router.post("/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    if not Config.TELEGRAM_BOT_TOKEN:
        raise HTTPException(status_code=503, detail="Telegram bot token not configured")

    if Config.TELEGRAM_WEBHOOK_SECRET:
        if x_telegram_bot_api_secret_token != Config.TELEGRAM_WEBHOOK_SECRET:
            raise HTTPException(status_code=401, detail="Invalid webhook secret token")

    try:
        update: Dict[str, Any] = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    sender = TelegramSender(Config.TELEGRAM_BOT_TOKEN)
    return await handle_telegram_update(db, sender, update)
