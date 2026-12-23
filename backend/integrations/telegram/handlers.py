"""
Telegram Bot Update Handlers (Phase 2)
------------------------------------
Handles incoming messages and inline button callbacks with:
- Idempotent update processing via ConversationMessage.telegram_update_id
- Strict private-chat-only enforcement (groups/channels rejected)
- Per-sender sliding-window rate limiting
- Strict Telegram numeric user_id authentication & ownership isolation
- Interactive inline button actions for Tasks and Fixed Daily Routines
"""

import html
import time
from collections import defaultdict, deque
from datetime import datetime, date
from typing import Any, Deque, Dict, Optional
from sqlalchemy.orm import Session

from models import (
    User, Task, TaskActivityLog, DailyRoutine, RoutineLog, ConversationMessage
)
from ml_engine import get_user_today, get_workload_summary, update_user_streak_on_complete
from integrations.telegram.account_linking import (
    consume_link_token_for_telegram,
    resolve_user_by_telegram_id,
    unlink_telegram_account,
)
from integrations.telegram.keyboards import (
    task_action_keyboard,
    routine_action_keyboard,
    clear_keyboard,
)
from integrations.telegram.sender import TelegramSender

# In-memory sliding-window rate limiter per Telegram user ID (25 reqs / 60s)
_RATE_BUCKETS: Dict[int, Deque[float]] = defaultdict(deque)
_RATE_LIMIT_COUNT = 25
_RATE_LIMIT_WINDOW = 60.0


def _is_rate_limited(telegram_user_id: int) -> bool:
    now = time.monotonic()
    bucket = _RATE_BUCKETS[telegram_user_id]
    while bucket and (now - bucket[0]) > _RATE_LIMIT_WINDOW:
        bucket.popleft()
    if len(bucket) >= _RATE_LIMIT_COUNT:
        return True
    bucket.append(now)
    return False


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def _log_message(
    db: Session,
    *,
    user_id: Optional[int],
    telegram_user_id: int,
    direction: str,
    text: str,
    telegram_update_id: Optional[int] = None,
    telegram_message_id: Optional[int] = None,
    parsed_intent: Optional[str] = None,
    processing_status: str = "ok",
) -> None:
    try:
        db.add(ConversationMessage(
            user_id=user_id,
            telegram_user_id=telegram_user_id,
            telegram_update_id=telegram_update_id,
            telegram_message_id=telegram_message_id,
            direction=direction,
            message_text=text[:4000],
            parsed_intent=parsed_intent,
            processing_status=processing_status,
        ))
        db.commit()
    except Exception:
        db.rollback()


async def _reply(
    sender: TelegramSender,
    db: Session,
    *,
    chat_id: int,
    telegram_user_id: int,
    user_id: Optional[int],
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
    parsed_intent: Optional[str] = None,
) -> None:
    await sender.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)
    _log_message(
        db,
        user_id=user_id,
        telegram_user_id=telegram_user_id,
        direction="out",
        text=text,
        parsed_intent=parsed_intent,
    )


async def handle_telegram_update(db: Session, sender: TelegramSender, update: Dict[str, Any]) -> Dict[str, Any]:
    """Entry point for both Polling and Webhook Telegram updates."""
    update_id = update.get("update_id")
    if update_id is not None:
        already = db.query(ConversationMessage.id).filter(
            ConversationMessage.telegram_update_id == int(update_id)
        ).first()
        if already:
            return {"status": "duplicate_ignored", "update_id": update_id}

    if "callback_query" in update:
        return await _handle_callback(db, sender, update["callback_query"], update_id)

    if "message" in update:
        return await _handle_message(db, sender, update["message"], update_id)

    return {"status": "ignored_unsupported_update"}


async def _handle_message(
    db: Session,
    sender: TelegramSender,
    msg: Dict[str, Any],
    update_id: Optional[int],
) -> Dict[str, Any]:
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_type = chat.get("type", "")
    chat_id = chat.get("id")
    tg_user_id = from_user.get("id")

    if not chat_id or not tg_user_id:
        return {"status": "ignored_malformed"}

    tg_user_id = int(tg_user_id)
    chat_id = int(chat_id)

    # Strict private-chat-only policy
    if chat_type != "private":
        await sender.send_message(
            chat_id,
            "🔒 For your privacy, SmartDay only works in private 1-on-1 chats.",
        )
        return {"status": "rejected_non_private"}

    if _is_rate_limited(tg_user_id):
        await sender.send_message(chat_id, "⏳ Too many messages in a short window. Please wait a few seconds.")
        return {"status": "rate_limited"}

    raw_text = (msg.get("text") or "").strip()
    if not raw_text:
        await sender.send_message(chat_id, "📝 Please send text messages or commands like /today or /pending.")
        return {"status": "ignored_non_text"}

    linked_user = resolve_user_by_telegram_id(db, tg_user_id)
    cmd = raw_text.split()[0].lower() if raw_text.startswith("/") else ""
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]

    _log_message(
        db,
        user_id=linked_user.id if linked_user else None,
        telegram_user_id=tg_user_id,
        telegram_update_id=int(update_id) if update_id is not None else None,
        telegram_message_id=msg.get("message_id"),
        direction="in",
        text=raw_text,
        parsed_intent=cmd or ("link_token" if raw_text.startswith("SD-") else "text"),
    )

    # --- Pre-link Commands (/start, /help, /link or raw SD-... token) ---
    if cmd == "/start":
        if linked_user:
            await _reply(
                sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=linked_user.id,
                text=(
                    f"👋 Welcome back, <b>{_esc(linked_user.username)}</b>!\n\n"
                    "Try:\n"
                    "• /today — Today's schedule, study budget & quick buttons\n"
                    "• /pending — Pending & overdue tasks\n"
                    "• /routines — Check/complete today's Fixed Daily tasks\n"
                    "• /status — Connection & streak info\n"
                    "• /unlink — Unlink this Telegram chat"
                ),
                parsed_intent="/start",
            )
        else:
            await _reply(
                sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=None,
                text=(
                    "👋 <b>Welcome to SmartDay 2.0!</b>\n\n"
                    "To connect your personal planner securely:\n"
                    "1. Sign in to the SmartDay web dashboard\n"
                    "2. Open <b>Telegram Agent</b> in the sidebar\n"
                    "3. Click <b>Generate 10-Min Link Token</b>\n"
                    "4. Paste the <code>/link SD-...</code> command here."
                ),
                parsed_intent="/start",
            )
        return {"status": "ok", "command": "/start"}

    if cmd == "/link" or (not linked_user and raw_text.startswith("SD-")):
        ok, link_msg, newly_linked = consume_link_token_for_telegram(
            db,
            raw_token=raw_text,
            telegram_user_id=tg_user_id,
            telegram_username=from_user.get("username"),
            telegram_first_name=from_user.get("first_name"),
        )
        if ok and newly_linked:
            await _reply(
                sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=newly_linked.id,
                text=(
                    f"✅ <b>Linked!</b> Welcome, <b>{_esc(newly_linked.username)}</b>.\n\n"
                    "Send /today to see today's tasks and routines, or /help for commands."
                ),
                parsed_intent="/link",
            )
        else:
            await _reply(
                sender, db, chat_id=chat_id, telegram_user_id=tg_user_id,
                user_id=linked_user.id if linked_user else None,
                text=f"❌ {_esc(link_msg)}",
                parsed_intent="/link_failed",
            )
        return {"status": "ok", "linked": ok}

    if cmd == "/help":
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id,
            user_id=linked_user.id if linked_user else None,
            text=(
                "<b>SmartDay Bot Commands</b>\n"
                "• /today — Today's tasks, routines & study capacity\n"
                "• /pending — Active & overdue tasks\n"
                "• /routines — Interactive Fixed Daily checklist\n"
                "• /status — Linked account & streak\n"
                "• /link &lt;token&gt; — Link your SmartDay account\n"
                "• /unlink — Disconnect this Telegram account"
            ),
            parsed_intent="/help",
        )
        return {"status": "ok", "command": "/help"}

    # --- Strict Authentication Gate for All User Data Commands ---
    if not linked_user:
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=None,
            text=(
                "🔒 Your Telegram account is not linked to SmartDay yet.\n"
                "Generate a 10-minute token in SmartDay → <b>Telegram Agent</b>, then send <code>/link SD-...</code> here."
            ),
            parsed_intent="unauthenticated",
        )
        return {"status": "unauthenticated"}

    # --- Authenticated Commands ---
    if cmd == "/unlink":
        unlink_telegram_account(db, linked_user.id)
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=linked_user.id,
            text="🔌 Your Telegram account has been unlinked from SmartDay. Send /link &lt;new_token&gt; anytime to reconnect.",
            parsed_intent="/unlink",
        )
        return {"status": "ok", "command": "/unlink"}

    if cmd == "/status":
        tz = getattr(linked_user, "timezone", "Asia/Kolkata")
        digest_str = getattr(linked_user, "daily_digest_time", "07:00") if getattr(linked_user, "daily_digest_enabled", True) else "Disabled"
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=linked_user.id,
            text=(
                f"👤 <b>Account:</b> {_esc(linked_user.username)}\n"
                f"🔥 <b>Streak:</b> {linked_user.streak_count} day(s)\n"
                f"🕒 <b>Timezone:</b> {_esc(tz)}\n"
                f"☀️ <b>Daily Digest:</b> {_esc(digest_str)}"
            ),
            parsed_intent="/status",
        )
        return {"status": "ok", "command": "/status"}

    if cmd == "/today":
        return await _send_today_summary(db, sender, linked_user, chat_id, tg_user_id)

    if cmd == "/pending":
        return await _send_pending_tasks(db, sender, linked_user, chat_id, tg_user_id)

    if cmd == "/routines":
        return await _send_interactive_routines(db, sender, linked_user, chat_id, tg_user_id)

    # Free-text guidance until Phase 3 NLP/LLM engine lands
    await _reply(
        sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=linked_user.id,
        text=(
            "💬 Connected as <b>" + _esc(linked_user.username) + "</b>.\n"
            "Right now you can use /today, /pending, /routines, or /status.\n"
            "Natural-language task updates & remarks arrive next!"
        ),
        parsed_intent="fallback_text",
    )
    return {"status": "ok", "intent": "fallback_text"}


async def _send_today_summary(
    db: Session,
    sender: TelegramSender,
    user: User,
    chat_id: int,
    tg_user_id: int,
) -> Dict[str, Any]:
    today = get_user_today(getattr(user, "timezone", "Asia/Kolkata"))
    workload = get_workload_summary(db, user)

    tasks = db.query(Task).filter(
        Task.user_id == user.id,
        Task.workflow_status.in_(["Pending", "In Progress"]),
        Task.due_date <= today,
    ).order_by(Task.due_date.asc(), Task.id.asc()).limit(6).all()

    routines = db.query(DailyRoutine).filter(
        DailyRoutine.user_id == user.id,
        DailyRoutine.is_active == True,
    ).order_by(DailyRoutine.id.asc()).all()
    logs = {
        l.routine_id: l
        for l in db.query(RoutineLog).filter(
            RoutineLog.user_id == user.id,
            RoutineLog.log_date == today,
        ).all()
    }

    lines = [
        f"📅 <b>Today ({today.isoformat()}) — {_esc(user.username)}</b>",
        f"📚 Study Budget: <b>{workload['planned_hours']}h / {workload['capacity_hours']}h</b> ({workload['percentage']}%)",
        "",
        "<b>Fixed Daily:</b>",
    ]
    if not routines:
        lines.append("• None configured yet.")
    else:
        for r in routines:
            lg = logs.get(r.id)
            done = bool(lg and lg.is_completed)
            st = getattr(lg, "status", None) or ("completed" if done else "pending")
            icon = "✅" if st == "completed" else ("🌗" if st == "partial" else ("⏭" if st == "skipped" else "⬜"))
            rem = f" — <i>{_esc(lg.remarks)}</i>" if (lg and getattr(lg, "remarks", None)) else ""
            lines.append(f"{icon} {_esc(r.title)} ({r.default_minutes}m){rem}")

    lines.append("")
    lines.append("<b>Priority Tasks Due:</b>")
    if not tasks:
        lines.append("✨ No active tasks due today!")
    else:
        for t in tasks:
            tag = "⚠️ Overdue" if t.due_date < today else t.priority
            time_str = f" @ {t.scheduled_time.strftime('%H:%M')}" if t.scheduled_time else ""
            lines.append(f"• {_esc(t.title)} [{tag}, {t.estimated_minutes}m{time_str}]")

    lines.append("\nTap /routines to check off daily habits cleanly.")
    await _reply(
        sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
        text="\n".join(lines),
        parsed_intent="/today",
    )
    return {"status": "ok", "command": "/today"}


async def _send_pending_tasks(
    db: Session,
    sender: TelegramSender,
    user: User,
    chat_id: int,
    tg_user_id: int,
) -> Dict[str, Any]:
    tasks = db.query(Task).filter(
        Task.user_id == user.id,
        Task.workflow_status.in_(["Pending", "In Progress"]),
    ).order_by(Task.due_date.asc(), Task.id.desc()).limit(5).all()

    if not tasks:
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
            text="✨ All caught up! You have zero pending tasks.",
            parsed_intent="/pending",
        )
        return {"status": "ok", "command": "/pending"}

    await _reply(
        sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
        text=f"📋 <b>Your Top {len(tasks)} Active Tasks:</b>",
        parsed_intent="/pending",
    )
    for t in tasks:
        time_str = f" · ⏰ {t.scheduled_time.strftime('%H:%M')}" if t.scheduled_time else ""
        rem_str = f"\n💬 <i>{_esc(t.remarks)}</i>" if getattr(t, "remarks", None) else ""
        await sender.send_message(
            chat_id=chat_id,
            text=f"<b>{_esc(t.title)}</b>\n📅 {t.due_date.isoformat()} · {t.priority} · {t.estimated_minutes}m{time_str}{rem_str}",
            reply_markup=task_action_keyboard(t.id),
        )
    return {"status": "ok", "command": "/pending"}


async def _send_interactive_routines(
    db: Session,
    sender: TelegramSender,
    user: User,
    chat_id: int,
    tg_user_id: int,
) -> Dict[str, Any]:
    today = get_user_today(getattr(user, "timezone", "Asia/Kolkata"))
    routines = db.query(DailyRoutine).filter(
        DailyRoutine.user_id == user.id,
        DailyRoutine.is_active == True,
    ).order_by(DailyRoutine.id.asc()).all()

    if not routines:
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
            text="No active Fixed Daily tasks yet. Add them in SmartDay → Tasks & Planner → Fixed Daily.",
            parsed_intent="/routines",
        )
        return {"status": "ok", "command": "/routines"}

    logs = {
        l.routine_id: l
        for l in db.query(RoutineLog).filter(
            RoutineLog.user_id == user.id,
            RoutineLog.log_date == today,
        ).all()
    }
    today_iso = today.isoformat()
    await _reply(
        sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
        text=f"🔁 <b>Fixed Daily Checklist ({today_iso}):</b>",
        parsed_intent="/routines",
    )
    for r in routines:
        lg = logs.get(r.id)
        st = (getattr(lg, "status", None) if lg else None) or ("completed" if (lg and lg.is_completed) else "pending")
        rem = f"\n💬 <i>{_esc(lg.remarks)}</i>" if (lg and getattr(lg, "remarks", None)) else ""
        await sender.send_message(
            chat_id=chat_id,
            text=f"<b>{_esc(r.title)}</b> ({r.default_minutes}m) — Status: <b>{st.upper()}</b>{rem}",
            reply_markup=routine_action_keyboard(r.id, today_iso),
        )
    return {"status": "ok", "command": "/routines"}


async def _handle_callback(
    db: Session,
    sender: TelegramSender,
    cb: Dict[str, Any],
    update_id: Optional[int],
) -> Dict[str, Any]:
    cb_id = cb.get("id")
    from_user = cb.get("from") or {}
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    tg_user_id = from_user.get("id")
    chat_id = chat.get("id")
    chat_type = chat.get("type", "")
    data_str = cb.get("data") or ""

    if not cb_id or not tg_user_id or not chat_id or chat_type != "private":
        return {"status": "ignored_callback"}

    tg_user_id = int(tg_user_id)
    chat_id = int(chat_id)

    if _is_rate_limited(tg_user_id):
        await sender.answer_callback_query(cb_id, "Rate limited. Try in a moment.")
        return {"status": "rate_limited"}

    user = resolve_user_by_telegram_id(db, tg_user_id)
    if not user:
        await sender.answer_callback_query(cb_id, "Account not linked. Use /link first.", show_alert=True)
        return {"status": "unauthenticated"}

    _log_message(
        db,
        user_id=user.id,
        telegram_user_id=tg_user_id,
        telegram_update_id=int(update_id) if update_id is not None else None,
        telegram_message_id=msg.get("message_id"),
        direction="in",
        text=f"[button] {data_str}",
        parsed_intent="callback",
    )

    parts = data_str.split(":")
    if len(parts) >= 3 and parts[0] == "task":
        action = parts[1]
        try:
            task_id = int(parts[2])
        except ValueError:
            await sender.answer_callback_query(cb_id, "Invalid task button.")
            return {"status": "invalid_callback"}

        task = db.query(Task).filter(Task.id == task_id, Task.user_id == user.id).first()
        if not task:
            await sender.answer_callback_query(cb_id, "Task not found for your account.", show_alert=True)
            return {"status": "forbidden_or_missing"}

        if action == "done":
            task.workflow_status = "Completed"
            task.completed_at = datetime.utcnow()
            task.reported_via = "telegram"
            update_user_streak_on_complete(db, user)
            db.add(TaskActivityLog(user_id=user.id, task_id=task.id, action="completed", details="Completed via Telegram button"))
            db.commit()
            await sender.answer_callback_query(cb_id, f"✅ Marked '{task.title[:30]}' completed!")
            if msg.get("message_id"):
                await sender.edit_message_reply_markup(chat_id, int(msg["message_id"]), clear_keyboard())
            await _reply(
                sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
                text=f"✅ Marked <b>{_esc(task.title)}</b> as Completed! Streak: 🔥 {user.streak_count}",
                parsed_intent="task_done",
            )
            return {"status": "ok", "action": "task_done"}

        if action == "prog":
            task.workflow_status = "In Progress"
            task.reported_via = "telegram"
            db.add(TaskActivityLog(user_id=user.id, task_id=task.id, action="status_changed", details="In Progress via Telegram"))
            db.commit()
            await sender.answer_callback_query(cb_id, f"🔄 '{task.title[:30]}' set to In Progress")
            return {"status": "ok", "action": "task_prog"}

    if len(parts) == 4 and parts[0] == "rt":
        action = parts[1]
        try:
            routine_id = int(parts[2])
            target_date = date.fromisoformat(parts[3])
        except ValueError:
            await sender.answer_callback_query(cb_id, "Invalid routine button.")
            return {"status": "invalid_callback"}

        routine = db.query(DailyRoutine).filter(
            DailyRoutine.id == routine_id,
            DailyRoutine.user_id == user.id,
        ).first()
        if not routine:
            await sender.answer_callback_query(cb_id, "Routine not found for your account.", show_alert=True)
            return {"status": "forbidden_or_missing"}

        status_map = {"done": "completed", "part": "partial", "skip": "skipped"}
        new_status = status_map.get(action, "completed")
        is_comp = new_status in ("completed", "partial")
        now_utc = datetime.utcnow()

        log = db.query(RoutineLog).filter(
            RoutineLog.routine_id == routine.id,
            RoutineLog.log_date == target_date,
        ).first()
        if log:
            log.status = new_status
            log.is_completed = is_comp
            log.reported_via = "telegram"
            if is_comp:
                log.completed_at = now_utc
        else:
            db.add(RoutineLog(
                user_id=user.id,
                routine_id=routine.id,
                log_date=target_date,
                is_completed=is_comp,
                status=new_status,
                actual_minutes=routine.default_minutes if is_comp else 0,
                completed_at=now_utc if is_comp else None,
                reported_via="telegram",
            ))

        if is_comp:
            update_user_streak_on_complete(db, user)
        db.commit()

        label_map = {"completed": "✅ Completed", "partial": "🌗 Partial", "skipped": "⏭ Skipped"}
        await sender.answer_callback_query(cb_id, f"{label_map[new_status]}: {routine.title[:30]}")
        if msg.get("message_id"):
            await sender.edit_message_reply_markup(chat_id, int(msg["message_id"]), clear_keyboard())
        await _reply(
            sender, db, chat_id=chat_id, telegram_user_id=tg_user_id, user_id=user.id,
            text=f"{label_map[new_status]} — <b>{_esc(routine.title)}</b> ({target_date.isoformat()})",
            parsed_intent=f"routine_{new_status}",
        )
        return {"status": "ok", "action": f"routine_{new_status}"}

    await sender.answer_callback_query(cb_id, "Unsupported action.")
    return {"status": "unknown_callback"}
