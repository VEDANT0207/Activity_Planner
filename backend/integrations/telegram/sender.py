"""
Official Telegram Bot API Async Sender & Poller Client
----------------------------------------------------
Uses httpx against https://api.telegram.org/bot<TOKEN>/.
Handles rate-limiting (429 retry_after), timeouts, and clean error reporting
without ever logging the bot token.
"""

import asyncio
from typing import Any, Dict, List, Optional
import httpx


class TelegramSender:
    def __init__(self, token: str):
        self.token = (token or "").strip()
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    @property
    def is_configured(self) -> bool:
        return bool(self.token)

    async def _post(self, method: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None
        url = f"{self.base_url}/{method}"
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(url, json=payload or {})
                data = resp.json()
                if resp.status_code == 429 and attempt == 0:
                    retry_after = min(5, int(data.get("parameters", {}).get("retry_after", 2)))
                    await asyncio.sleep(retry_after)
                    continue
                if not data.get("ok"):
                    print(f"[Telegram] API {method} returned ok=false: {data.get('description')}")
                    return None
                return data.get("result")
            except httpx.TimeoutException:
                if method != "getUpdates":
                    print(f"[Telegram] Timeout calling {method}")
                return None
            except Exception as e:
                print(f"[Telegram] Error calling {method}: {type(e).__name__}")
                return None
        return None

    async def get_me(self) -> Optional[Dict[str, Any]]:
        return await self._post("getMe", timeout=10.0)

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: str = "HTML",
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self._post("sendMessage", payload)

    async def answer_callback_query(self, callback_query_id: str, text: Optional[str] = None, show_alert: bool = False) -> None:
        payload: Dict[str, Any] = {"callback_query_id": callback_query_id, "show_alert": show_alert}
        if text:
            payload["text"] = text[:180]
        await self._post("answerCallbackQuery", payload)

    async def edit_message_reply_markup(self, chat_id: int, message_id: int, reply_markup: Optional[Dict[str, Any]] = None) -> None:
        payload: Dict[str, Any] = {"chat_id": chat_id, "message_id": message_id}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        await self._post("editMessageReplyMarkup", payload)

    async def get_updates(self, offset: Optional[int] = None, timeout: int = 25) -> List[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        res = await self._post("getUpdates", payload, timeout=float(timeout + 8))
        return res if isinstance(res, list) else []

    async def delete_webhook(self, drop_pending_updates: bool = False) -> bool:
        res = await self._post("deleteWebhook", {"drop_pending_updates": drop_pending_updates})
        return res is not None

    async def set_webhook(self, url: str, secret_token: Optional[str] = None) -> bool:
        payload: Dict[str, Any] = {"url": url, "allowed_updates": ["message", "callback_query"]}
        if secret_token:
            payload["secret_token"] = secret_token
        res = await self._post("setWebhook", payload)
        return res is not None
