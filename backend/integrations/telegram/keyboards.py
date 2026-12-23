"""
Telegram Inline Keyboards Builder
---------------------------------
Provides interactive quick-reply buttons alongside free-text support.
Callback data formats stay compact (<= 64 bytes, Telegram API limit).
"""

from typing import Dict, Any


def task_action_keyboard(task_id: int) -> Dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Done", "callback_data": f"task:done:{task_id}"},
                {"text": "🔄 In Progress", "callback_data": f"task:prog:{task_id}"},
            ]
        ]
    }


def routine_action_keyboard(routine_id: int, target_date_iso: str) -> Dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Done", "callback_data": f"rt:done:{routine_id}:{target_date_iso}"},
                {"text": "🌗 Partial", "callback_data": f"rt:part:{routine_id}:{target_date_iso}"},
                {"text": "⏭ Skip", "callback_data": f"rt:skip:{routine_id}:{target_date_iso}"},
            ]
        ]
    }


def clear_keyboard() -> Dict[str, Any]:
    return {"inline_keyboard": []}
