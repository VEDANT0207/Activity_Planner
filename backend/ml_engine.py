import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, List, Optional, Tuple
import numpy as np
from sklearn.linear_model import Ridge, LogisticRegression
from sqlalchemy.orm import Session

from models import (
    Task, Category, FocusSession, ScheduleBlock,
    User, TaskActivityLog, DailyRoutine, RoutineLog
)


def get_user_today(tz_name: Optional[str] = "Asia/Kolkata") -> date:
    """Returns today's calendar date in the user's IANA timezone (safe on UTC cloud servers)."""
    try:
        if tz_name:
            return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        pass
    return date.today()


def derive_deadline_state(due_date: date, workflow_status: str, today_override: Optional[date] = None) -> str:
    """Separates workflow status from derived deadline condition."""
    if workflow_status == "Completed":
        return "Completed"
    if workflow_status == "Cancelled":
        return "Cancelled"
    today = today_override or date.today()
    delta = (due_date - today).days
    if delta < 0:
        return "Overdue"
    if delta == 0:
        return "Due Today"
    if delta == 1:
        return "Due Tomorrow"
    return "Upcoming"


def predict_slippage_risk(db: Session, user_id: int, task: Task) -> Tuple[int, str]:
    """
    ML Delay-Risk Classifier:
    Uses scikit-learn LogisticRegression when sufficient task history exists (>= 8 tasks),
    otherwise uses a calibrated heuristic risk model based on postpone_count, size, and deadline proximity.
    Returns (risk_score_0_to_100, risk_level).
    """
    today = date.today()
    days_left = (task.due_date - today).days
    prio_num = {"Low": 1, "Medium": 2, "High": 3}.get(task.priority, 2)
    est_mins = float(task.estimated_minutes or 60)
    postpones = float(task.postpone_count or 0)

    # Try ML model on user's historical tasks
    history = db.query(Task).filter(
        Task.user_id == user_id,
        Task.workflow_status == "Completed",
        Task.completed_at.isnot(None)
    ).all()

    if len(history) >= 8:
        X, y = [], []
        for h in history:
            h_prio = {"Low": 1, "Medium": 2, "High": 3}.get(h.priority, 2)
            h_est = float(h.estimated_minutes or 60)
            h_post = float(h.postpone_count or 0)
            slipped = 1 if (h.completed_at.date() > h.due_date or h_post > 0) else 0
            X.append([h_prio, h_est / 60.0, h_post])
            y.append(slipped)

        if len(set(y)) > 1:
            try:
                clf = LogisticRegression(random_state=42)
                clf.fit(np.array(X), np.array(y))
                prob = float(clf.predict_proba(np.array([[prio_num, est_mins / 60.0, postpones]]))[0][1])
                # Adjust for current urgency
                if days_left < 0:
                    prob = min(0.98, prob + 0.35)
                elif days_left == 0:
                    prob = min(0.95, prob + 0.15)
                score = int(round(prob * 100))
                level = "High" if score >= 65 else ("Medium" if score >= 35 else "Low")
                return score, level
            except Exception:
                pass

    # Calibrated cold-start risk model
    raw = 15.0
    raw += min(45.0, postpones * 20.0)
    if days_left < 0:
        raw += 40.0
    elif days_left == 0:
        raw += 20.0
    elif days_left == 1:
        raw += 10.0
    if est_mins >= 120:
        raw += 12.0
    if prio_num == 3 and days_left <= 1:
        raw += 8.0

    score = int(min(98, max(5, round(raw))))
    level = "High" if score >= 65 else ("Medium" if score >= 35 else "Low")
    return score, level


def predict_task_duration(db: Session, user_id: int, estimated_minutes: int, category_id: Optional[int], priority: str) -> Dict:
    """
    ML Duration Predictor:
    Uses scikit-learn Ridge Regression trained on completed tasks with logged actual_minutes > 0.
    Falls back to category-level bias or user's input on cold start.
    """
    completed_with_actual = db.query(Task).filter(
        Task.user_id == user_id,
        Task.workflow_status == "Completed",
        Task.actual_minutes > 0
    ).all()

    if len(completed_with_actual) >= 5:
        X, y = [], []
        for t in completed_with_actual:
            t_prio = {"Low": 1, "Medium": 2, "High": 3}.get(t.priority, 2)
            t_cat = float(t.category_id or 0)
            X.append([float(t.estimated_minutes), t_prio, t_cat])
            y.append(float(t.actual_minutes))
        try:
            reg = Ridge(alpha=1.0)
            reg.fit(np.array(X), np.array(y))
            p_num = {"Low": 1, "Medium": 2, "High": 3}.get(priority, 2)
            pred = float(reg.predict(np.array([[float(estimated_minutes), p_num, float(category_id or 0)]]))[0])
            pred = int(max(10, min(1440, round(pred))))
            bias_pct = int(round(((pred - estimated_minutes) / max(1, estimated_minutes)) * 100))
            return {
                "predicted_minutes": pred,
                "bias_pct": bias_pct,
                "model_source": "ml_ridge",
                "sample_size": len(completed_with_actual)
            }
        except Exception:
            pass

    # Category average fallback
    if len(completed_with_actual) >= 1 and category_id:
        cat_tasks = [t for t in completed_with_actual if t.category_id == category_id]
        if cat_tasks:
            ratios = [t.actual_minutes / max(1, t.estimated_minutes) for t in cat_tasks]
            avg_ratio = float(np.mean(ratios))
            pred = int(max(10, round(estimated_minutes * avg_ratio)))
            bias_pct = int(round((avg_ratio - 1.0) * 100))
            return {
                "predicted_minutes": pred,
                "bias_pct": bias_pct,
                "model_source": "category_ratio",
                "sample_size": len(cat_tasks)
            }

    return {
        "predicted_minutes": estimated_minutes,
        "bias_pct": 0,
        "model_source": "baseline",
        "sample_size": len(completed_with_actual)
    }


def calculate_task_score(task: Task, risk_score: int = 0) -> Dict:
    """
    Preserves SmartDay 1.0 heuristic baseline:
      Score = (1.0 * Priority) + (1.2 * Urgency) - (0.5 * Duration_Penalty) + ML_Risk_Boost
    """
    p_weights = {"High": 10, "Medium": 5, "Low": 2}
    p_score = p_weights.get(task.priority, 5)

    today = date.today()
    delta_days = (task.due_date - today).days

    if delta_days < 0:
        urgency_score = 20
        reason = "Past its due date — clearing this protects your momentum."
    elif delta_days == 0:
        urgency_score = 15
        reason = "Due today — high urgency to finish on schedule."
    elif delta_days == 1:
        urgency_score = 10
        reason = "Due tomorrow — tackling it early prevents crunch."
    elif delta_days <= 3:
        urgency_score = 5
        reason = f"Due in {delta_days} days — steady progress keeps your week calm."
    else:
        urgency_score = 1
        reason = "Upcoming work — good candidate when today's urgent items are clear."

    est_hours = (task.estimated_minutes or 60) / 60.0
    duration_penalty = 1.5 * est_hours
    risk_boost = (risk_score / 100.0) * 4.0  # Gentle boost for high-slippage tasks

    total_score = (1.0 * p_score) + (1.2 * urgency_score) - (0.5 * duration_penalty) + risk_boost
    return {
        "score": round(total_score, 1),
        "reason": reason
    }


def get_recommended_next_task(db: Session, user_id: int) -> Optional[Dict]:
    active_tasks = db.query(Task).filter(
        Task.user_id == user_id,
        Task.workflow_status.in_(["Pending", "In Progress"])
    ).all()

    if not active_tasks:
        return None

    best_item = None
    best_score = -9999.0

    for t in active_tasks:
        risk_score, risk_level = predict_slippage_risk(db, user_id, t)
        eval_res = calculate_task_score(t, risk_score)
        if eval_res["score"] > best_score:
            best_score = eval_res["score"]
            best_item = {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "priority": t.priority,
                "due_date": t.due_date.isoformat(),
                "estimated_minutes": t.estimated_minutes,
                "workflow_status": t.workflow_status,
                "deadline_state": derive_deadline_state(t.due_date, t.workflow_status),
                "category_id": t.category_id,
                "category_name": t.category.name if t.category else None,
                "category_color": t.category.color_code if t.category else None,
                "recommendation_score": eval_res["score"],
                "reason": eval_res["reason"],
                "risk_score": risk_score,
                "risk_level": risk_level,
            }

    return best_item


def get_workload_summary(db: Session, user: User) -> Dict:
    today = get_user_today(getattr(user, "timezone", "Asia/Kolkata"))
    today_tasks = db.query(Task).filter(
        Task.user_id == user.id,
        Task.due_date == today,
        Task.workflow_status.in_(["Pending", "In Progress"])
    ).all()

    planned_minutes = sum(t.estimated_minutes for t in today_tasks)
    capacity_minutes = user.daily_capacity_minutes or 480
    pct = min(100, int(round((planned_minutes / max(1, capacity_minutes)) * 100)))

    if planned_minutes > capacity_minutes:
        status_level = "overload"
        message = f"You've planned {round(planned_minutes / 60, 1)}h against a {round(capacity_minutes / 60, 1)}h capacity. Consider moving a low-priority task."
    elif pct > 75:
        status_level = "heavy"
        message = f"Full day ahead: {round(planned_minutes / 60, 1)}h / {round(capacity_minutes / 60, 1)}h planned ({len(today_tasks)} tasks)."
    else:
        status_level = "optimal"
        message = f"Balanced day: {round(planned_minutes / 60, 1)}h / {round(capacity_minutes / 60, 1)}h planned ({len(today_tasks)} tasks)."

    return {
        "planned_minutes": planned_minutes,
        "capacity_minutes": capacity_minutes,
        "planned_hours": round(planned_minutes / 60, 1),
        "capacity_hours": round(capacity_minutes / 60, 1),
        "percentage": pct,
        "status_level": status_level,
        "task_count": len(today_tasks),
        "message": message
    }


def update_user_streak_on_complete(db: Session, user: User):
    today = get_user_today(getattr(user, "timezone", "Asia/Kolkata"))
    yesterday = today - timedelta(days=1)

    if user.last_active_date == today:
        return
    elif user.last_active_date == yesterday:
        user.streak_count += 1
    else:
        user.streak_count = 1
    user.last_active_date = today
    db.commit()


def generate_daily_plan(db: Session, user: User, plan_date: date, start_hour: int = 9) -> Dict:
    """
    Deterministic Auto-Timeblocker:
    1. Reserves time for active Fixed Daily Routines first.
    2. Slots highest-scored active tasks into remaining daily capacity with 15m recharge breaks.
    3. Returns any tasks due on/before `plan_date` that didn't fit as `overflow_tasks`.
    """
    db.query(ScheduleBlock).filter(
        ScheduleBlock.user_id == user.id,
        ScheduleBlock.block_date == plan_date,
        ScheduleBlock.is_completed == False
    ).delete()
    db.commit()

    active_routines = db.query(DailyRoutine).filter(
        DailyRoutine.user_id == user.id,
        DailyRoutine.is_active == True
    ).all()

    candidates = db.query(Task).filter(
        Task.user_id == user.id,
        Task.workflow_status.in_(["Pending", "In Progress"])
    ).all()

    scored = []
    for t in candidates:
        risk_score, _ = predict_slippage_risk(db, user.id, t)
        s = calculate_task_score(t, risk_score)["score"]
        scored.append((s, t))
    scored.sort(key=lambda x: x[0], reverse=True)

    current_dt = datetime.combine(plan_date, time(hour=start_hour, minute=0))
    capacity_left = user.daily_capacity_minutes or 480
    consecutive_focus = 0
    created_blocks = []
    scheduled_task_ids = set()

    # 1. Schedule Fixed Daily Routines first
    for r in active_routines:
        dur = min(r.default_minutes or 30, 180)
        if dur > capacity_left:
            continue
        end_dt = current_dt + timedelta(minutes=dur)
        block = ScheduleBlock(
            user_id=user.id,
            routine_id=r.id,
            block_date=plan_date,
            start_time=current_dt.time(),
            end_time=end_dt.time(),
            title=f"Fixed: {r.title}",
            block_type="routine",
            is_completed=False
        )
        db.add(block)
        created_blocks.append(block)
        current_dt = end_dt
        capacity_left -= dur
        consecutive_focus += dur

        if consecutive_focus >= 60 and capacity_left >= 15:
            b_end_dt = current_dt + timedelta(minutes=15)
            brk = ScheduleBlock(
                user_id=user.id,
                block_date=plan_date,
                start_time=current_dt.time(),
                end_time=b_end_dt.time(),
                title="Recharge Break",
                block_type="break",
                is_completed=False
            )
            db.add(brk)
            created_blocks.append(brk)
            current_dt = b_end_dt
            consecutive_focus = 0

    # 1.5 Pin tasks that have an explicit scheduled_time on plan_date
    pinned_tasks = [t for _, t in scored if t.due_date == plan_date and t.scheduled_time is not None]
    for task in pinned_tasks:
        dur = min(task.estimated_minutes or 60, 180)
        start_dt = datetime.combine(plan_date, task.scheduled_time)
        end_dt = start_dt + timedelta(minutes=dur)
        block = ScheduleBlock(
            user_id=user.id,
            task_id=task.id,
            block_date=plan_date,
            start_time=start_dt.time(),
            end_time=end_dt.time(),
            title=f"📌 {task.title}",
            block_type="task",
            is_completed=False
        )
        db.add(block)
        created_blocks.append(block)
        scheduled_task_ids.add(task.id)
        capacity_left = max(0, capacity_left - dur)

    # 2. Schedule top-scored unpinned tasks
    for _, task in scored:
        if task.id in scheduled_task_ids:
            continue
        dur = min(task.estimated_minutes or 60, 180)
        if dur > capacity_left:
            continue

        end_dt = current_dt + timedelta(minutes=dur)
        block = ScheduleBlock(
            user_id=user.id,
            task_id=task.id,
            block_date=plan_date,
            start_time=current_dt.time(),
            end_time=end_dt.time(),
            title=task.title,
            block_type="task",
            is_completed=False
        )
        db.add(block)
        created_blocks.append(block)
        scheduled_task_ids.add(task.id)

        current_dt = end_dt
        capacity_left -= dur
        consecutive_focus += dur

        if consecutive_focus >= 60 and capacity_left >= 15:
            b_end_dt = current_dt + timedelta(minutes=15)
            brk = ScheduleBlock(
                user_id=user.id,
                block_date=plan_date,
                start_time=current_dt.time(),
                end_time=b_end_dt.time(),
                title="Recharge Break",
                block_type="break",
                is_completed=False
            )
            db.add(brk)
            created_blocks.append(brk)
            current_dt = b_end_dt
            consecutive_focus = 0

        if capacity_left < 15:
            break

    db.commit()

    # 3. Overflow tasks due today/overdue that didn't fit
    overflow = [
        {
            "id": t.id,
            "title": t.title,
            "priority": t.priority,
            "due_date": t.due_date.isoformat(),
            "estimated_minutes": t.estimated_minutes
        }
        for _, t in scored
        if t.id not in scheduled_task_ids and t.due_date <= plan_date
    ]

    blocks_out = sorted([
        {
            "id": b.id,
            "task_id": b.task_id,
            "routine_id": b.routine_id,
            "block_date": b.block_date.isoformat(),
            "start_time": b.start_time.strftime("%H:%M"),
            "end_time": b.end_time.strftime("%H:%M"),
            "title": b.title,
            "block_type": b.block_type,
            "is_completed": b.is_completed,
        }
        for b in created_blocks
    ], key=lambda x: x["start_time"])
    return {"blocks": blocks_out, "overflow_tasks": overflow}


def get_analytics_summary(db: Session, user_id: int) -> Dict:
    all_tasks = db.query(Task).filter(Task.user_id == user_id).all()
    total = len(all_tasks)
    completed = [t for t in all_tasks if t.workflow_status == "Completed"]
    active = [t for t in all_tasks if t.workflow_status in ("Pending", "In Progress")]

    today = date.today()
    overdue_count = sum(1 for t in active if t.due_date < today)
    due_today_count = sum(1 for t in active if t.due_date == today)
    completion_rate = round((len(completed) / total) * 100, 1) if total > 0 else 0.0

    # Weekly completion (last 7 days)
    weekly_labels = []
    weekly_counts = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        weekly_labels.append(d.strftime("%a"))
        cnt = sum(1 for t in completed if t.completed_at and t.completed_at.date() == d)
        weekly_counts.append(cnt)

    # Category breakdown & focus hours
    categories = db.query(Category).filter(Category.user_id == user_id).all()
    cat_map = {c.id: {"name": c.name, "color": c.color_code, "count": 0, "actual_minutes": 0} for c in categories}
    cat_map[None] = {"name": "General", "color": "#64748b", "count": 0, "actual_minutes": 0}

    for t in all_tasks:
        key = t.category_id if t.category_id in cat_map else None
        cat_map[key]["count"] += 1
        cat_map[key]["actual_minutes"] += (t.actual_minutes or 0)

    # Focus sessions stats
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id).all()
    total_focus_minutes = sum(s.duration_minutes for s in sessions)
    today_focus_minutes = sum(s.duration_minutes for s in sessions if s.started_at.date() == today)

    # Estimation accuracy
    est_vs_act = [t for t in completed if t.actual_minutes > 0]
    if est_vs_act:
        avg_est = float(np.mean([t.estimated_minutes for t in est_vs_act]))
        avg_act = float(np.mean([t.actual_minutes for t in est_vs_act]))
        accuracy_bias_pct = int(round(((avg_act - avg_est) / max(1.0, avg_est)) * 100))
    else:
        accuracy_bias_pct = 0

    # Data-driven observations
    observations = []
    if len(est_vs_act) >= 2:
        if accuracy_bias_pct > 15:
            observations.append(f"Tasks take ~{accuracy_bias_pct}% longer than estimated (based on {len(est_vs_act)} logged tasks). Try adding buffer time.")
        elif accuracy_bias_pct < -15:
            observations.append(f"You finish tasks ~{abs(accuracy_bias_pct)}% faster than estimated — great pacing!")
        else:
            observations.append(f"Your time estimates are well calibrated (within {abs(accuracy_bias_pct)}% of actual focus time).")
    else:
        observations.append("Log at least 2 Focus Mode sessions to unlock personalized ML time-estimation accuracy.")

    postponed_tasks = [t for t in all_tasks if (t.postpone_count or 0) > 0]
    if postponed_tasks:
        observations.append(f"{len(postponed_tasks)} task(s) have been postponed at least once. Consider breaking large tasks into smaller subtasks.")

    if overdue_count > 0:
        observations.append(f"You have {overdue_count} overdue task(s). Use 'Plan My Day' to slot them cleanly without overloading today.")

    return {
        "total_tasks": total,
        "completed_count": len(completed),
        "active_count": len(active),
        "overdue_count": overdue_count,
        "due_today_count": due_today_count,
        "completion_rate": completion_rate,
        "total_focus_minutes": total_focus_minutes,
        "today_focus_minutes": today_focus_minutes,
        "sessions_completed": sum(1 for s in sessions if s.status == "completed"),
        "accuracy_bias_pct": accuracy_bias_pct,
        "weekly_trend": {"labels": weekly_labels, "counts": weekly_counts},
        "priority_counts": {
            "High": sum(1 for t in all_tasks if t.priority == "High"),
            "Medium": sum(1 for t in all_tasks if t.priority == "Medium"),
            "Low": sum(1 for t in all_tasks if t.priority == "Low"),
        },
        "status_counts": {
            "Pending": sum(1 for t in active if t.workflow_status == "Pending" and t.due_date >= today),
            "In Progress": sum(1 for t in active if t.workflow_status == "In Progress"),
            "Overdue": overdue_count,
            "Completed": len(completed),
        },
        "category_breakdown": [v for v in cat_map.values() if v["count"] > 0],
        "observations": observations
    }


def parse_natural_language_task(raw_text: str, db: Session, user_id: int) -> Dict:
    """Parses quick-add syntax: 'Finish ML notes tomorrow !High #Study ~90m' or '~1.5h'."""
    cleaned = raw_text.strip()
    priority = "Medium"
    estimated_minutes = 60
    due_date = date.today()
    category_id = None
    category_name = None

    # Priority
    prio_match = re.search(r"!(high|urgent|medium|med|low)\b", cleaned, re.IGNORECASE)
    if prio_match:
        p_val = prio_match.group(1).lower()
        priority = "High" if p_val in ("high", "urgent") else ("Low" if p_val == "low" else "Medium")
        cleaned = cleaned[:prio_match.start()] + cleaned[prio_match.end():]

    # Duration (~90m or ~1.5h)
    min_match = re.search(r"~(\d+)\s*m(?:in)?\b", cleaned, re.IGNORECASE)
    if min_match:
        estimated_minutes = max(5, min(1440, int(min_match.group(1))))
        cleaned = cleaned[:min_match.start()] + cleaned[min_match.end():]
    else:
        hr_match = re.search(r"~(\d+(?:\.\d+)?)\s*h?\b", cleaned, re.IGNORECASE)
        if hr_match:
            estimated_minutes = max(5, min(1440, int(round(float(hr_match.group(1)) * 60))))
            cleaned = cleaned[:hr_match.start()] + cleaned[hr_match.end():]

    # Category (#Study)
    cat_match = re.search(r"#([a-zA-Z0-9_\-]+)", cleaned)
    if cat_match:
        raw_cat = cat_match.group(1).strip()
        cleaned = cleaned[:cat_match.start()] + cleaned[cat_match.end():]
        existing = db.query(Category).filter(
            Category.user_id == user_id,
            Category.name.ilike(raw_cat)
        ).first()
        if existing:
            category_id = existing.id
            category_name = existing.name
        else:
            palette = ["#6366f1", "#8b5cf6", "#10b981", "#f59e0b", "#ec4899", "#0ea5e9"]
            new_cat = Category(
                user_id=user_id,
                name=raw_cat.capitalize(),
                color_code=palette[len(raw_cat) % len(palette)]
            )
            db.add(new_cat)
            db.commit()
            db.refresh(new_cat)
            category_id = new_cat.id
            category_name = new_cat.name

    # Due Date
    if re.search(r"\b(?:(?:on|by|due)\s+)?today\b", cleaned, re.IGNORECASE):
        due_date = date.today()
        cleaned = re.sub(r"\b(?:(?:on|by|due)\s+)?today\b", "", cleaned, flags=re.IGNORECASE)
    elif re.search(r"\b(?:(?:on|by|due)\s+)?tomorrow\b", cleaned, re.IGNORECASE):
        due_date = date.today() + timedelta(days=1)
        cleaned = re.sub(r"\b(?:(?:on|by|due)\s+)?tomorrow\b", "", cleaned, flags=re.IGNORECASE)
    elif re.search(r"\b(?:in|within)\s+(\d+)\s+days?\b", cleaned, re.IGNORECASE):
        m = re.search(r"\b(?:in|within)\s+(\d+)\s+days?\b", cleaned, re.IGNORECASE)
        due_date = date.today() + timedelta(days=int(m.group(1)))
        cleaned = cleaned[:m.start()] + cleaned[m.end():]
    else:
        weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        day_match = re.search(
            r"\b(?:(?:on|by|due)\s+)?(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            cleaned, re.IGNORECASE
        )
        if day_match:
            target_idx = weekdays.index(day_match.group(1).lower())
            days_ahead = (target_idx - date.today().weekday()) % 7 or 7
            due_date = date.today() + timedelta(days=days_ahead)
            cleaned = cleaned[:day_match.start()] + cleaned[day_match.end():]

    title = re.sub(r"\s+", " ", cleaned).strip(" ,.-") or "Quick Task"
    return {
        "title": title,
        "priority": priority,
        "due_date": due_date,
        "estimated_minutes": estimated_minutes,
        "category_id": category_id,
        "category_name": category_name,
    }


def get_activity_tracker_data(db: Session, user_id: int, period: str = "30d", activity_key: str = "all_fixed") -> Dict:
    """
    7-day / 30-day / 1-year Activity Explorer:
    - Returns frequency-sorted list of activities (most frequent on top) for searchable dropdown.
    - Computes time-series hours/minutes, total hours, consistency %, fixed vs dynamic split, and best weekday.
    """
    today = date.today()
    days_count = 7 if period == "7d" else (365 if period == "1y" else 30)
    start_date = today - timedelta(days=days_count - 1)

    routines = db.query(DailyRoutine).filter(DailyRoutine.user_id == user_id).all()
    all_routine_logs = db.query(RoutineLog).filter(
        RoutineLog.user_id == user_id,
        RoutineLog.is_completed == True
    ).all()
    all_tasks = db.query(Task).filter(Task.user_id == user_id).all()
    categories = db.query(Category).filter(Category.user_id == user_id).all()

    # Build frequency-sorted activity options
    routine_freq = {}
    for l in all_routine_logs:
        routine_freq[l.routine_id] = routine_freq.get(l.routine_id, 0) + 1

    cat_freq = {}
    for t in all_tasks:
        if t.category_id and t.workflow_status == "Completed":
            cat_freq[t.category_id] = cat_freq.get(t.category_id, 0) + 1

    activity_options = [
        {"key": "all_fixed", "label": "All Fixed Daily Activities (Combined)", "group": "Summary", "count": len(all_routine_logs)},
        {"key": "all_combined", "label": "All Activities (Fixed + Tasks)", "group": "Summary", "count": len(all_routine_logs) + sum(1 for t in all_tasks if t.workflow_status == "Completed")},
    ]

    sorted_routines = sorted(routines, key=lambda r: routine_freq.get(r.id, 0), reverse=True)
    for r in sorted_routines:
        activity_options.append({
            "key": f"routine:{r.id}",
            "label": f"{r.title} (Fixed · {routine_freq.get(r.id, 0)} logs)",
            "group": "Fixed Daily",
            "count": routine_freq.get(r.id, 0)
        })

    sorted_cats = sorted(categories, key=lambda c: cat_freq.get(c.id, 0), reverse=True)
    for c in sorted_cats:
        activity_options.append({
            "key": f"category:{c.id}",
            "label": f"#{c.name} Tasks ({cat_freq.get(c.id, 0)} done)",
            "group": "Categories",
            "count": cat_freq.get(c.id, 0)
        })

    # Filter logs in the selected period
    period_r_logs = [l for l in all_routine_logs if l.log_date >= start_date]
    period_tasks = [
        t for t in all_tasks
        if t.workflow_status == "Completed" and t.completed_at and t.completed_at.date() >= start_date
    ]

    # Fixed vs Dynamic minutes in period
    fixed_mins_total = sum(l.actual_minutes for l in period_r_logs)
    dynamic_mins_total = sum((t.actual_minutes or t.estimated_minutes or 0) for t in period_tasks)
    combined_total = fixed_mins_total + dynamic_mins_total
    fixed_pct = round((fixed_mins_total / combined_total) * 100, 1) if combined_total > 0 else 0.0

    # Collect matching daily minutes for selected activity_key
    daily_minutes: Dict[date, int] = {}
    if activity_key == "all_fixed":
        for l in period_r_logs:
            daily_minutes[l.log_date] = daily_minutes.get(l.log_date, 0) + l.actual_minutes
    elif activity_key == "all_combined":
        for l in period_r_logs:
            daily_minutes[l.log_date] = daily_minutes.get(l.log_date, 0) + l.actual_minutes
        for t in period_tasks:
            d = t.completed_at.date()
            daily_minutes[d] = daily_minutes.get(d, 0) + (t.actual_minutes or t.estimated_minutes or 0)
    elif activity_key.startswith("routine:"):
        rid = int(activity_key.split(":")[1])
        for l in period_r_logs:
            if l.routine_id == rid:
                daily_minutes[l.log_date] = daily_minutes.get(l.log_date, 0) + l.actual_minutes
    elif activity_key.startswith("category:"):
        cid = int(activity_key.split(":")[1])
        cat_routine_ids = {r.id for r in routines if r.category_id == cid}
        for l in period_r_logs:
            if l.routine_id in cat_routine_ids:
                daily_minutes[l.log_date] = daily_minutes.get(l.log_date, 0) + l.actual_minutes
        for t in period_tasks:
            if t.category_id == cid:
                d = t.completed_at.date()
                daily_minutes[d] = daily_minutes.get(d, 0) + (t.actual_minutes or t.estimated_minutes or 0)

    # Build chart series (daily for 7d/30d, monthly for 1y)
    labels, hours_series = [], []
    if period == "1y":
        month_buckets: Dict[str, int] = {}
        for i in range(11, -1, -1):
            # Approximate month stepping
            m_date = (today.replace(day=1) - timedelta(days=i * 28)).replace(day=1)
            key = m_date.strftime("%b %y")
            if key not in month_buckets:
                month_buckets[key] = 0
        for d, mins in daily_minutes.items():
            key = d.strftime("%b %y")
            if key in month_buckets:
                month_buckets[key] += mins
        labels = list(month_buckets.keys())
        hours_series = [round(v / 60.0, 2) for v in month_buckets.values()]
    else:
        for i in range(days_count):
            d = start_date + timedelta(days=i)
            labels.append(d.strftime("%a") if period == "7d" else d.strftime("%d %b"))
            hours_series.append(round(daily_minutes.get(d, 0) / 60.0, 2))

    selected_total_mins = sum(daily_minutes.values())
    active_days = sum(1 for v in daily_minutes.values() if v > 0)
    consistency_pct = round((active_days / days_count) * 100, 1)
    weeks_in_period = max(1.0, days_count / 7.0)
    avg_hours_per_week = round((selected_total_mins / 60.0) / weeks_in_period, 1)

    # Strongest weekday pattern
    weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    weekday_totals = [0] * 7
    for d, mins in daily_minutes.items():
        if mins > 0:
            weekday_totals[d.weekday()] += 1
    max_wd = max(weekday_totals) if weekday_totals else 0
    best_weekdays = [weekday_names[i] for i, cnt in enumerate(weekday_totals) if cnt == max_wd and cnt > 0]
    best_weekday_str = ", ".join(best_weekdays) if best_weekdays else "No logs yet"

    return {
        "period": period,
        "activity_key": activity_key,
        "activities": activity_options,
        "series": {"labels": labels, "hours": hours_series},
        "metrics": {
            "total_minutes": selected_total_mins,
            "total_hours": round(selected_total_mins / 60.0, 1),
            "avg_hours_per_week": avg_hours_per_week,
            "active_days": active_days,
            "total_days": days_count,
            "consistency_pct": consistency_pct,
            "fixed_hours": round(fixed_mins_total / 60.0, 1),
            "dynamic_hours": round(dynamic_mins_total / 60.0, 1),
            "fixed_pct": fixed_pct,
            "best_weekdays": best_weekday_str,
        }
    }
