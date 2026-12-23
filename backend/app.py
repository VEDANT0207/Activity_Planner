import os
from contextlib import asynccontextmanager
from datetime import date, datetime, time as dt_time
from zoneinfo import ZoneInfo
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Response, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from config import Config
from database import get_db, init_db, seed_default_categories
from models import (
    User, Category, Task, Subtask, FocusSession,
    ScheduleBlock, TaskActivityLog, DailyRoutine, RoutineLog,
    WeeklyCommitment, DayException
)
from schemas import (
    UserRegister, UserLogin, UserPreferencesUpdate, CategoryCreate,
    TaskCreate, TaskUpdate, QuickAddRequest, SubtaskCreate, SubtaskToggle,
    FocusStartRequest, FocusStopRequest, PlannerGenerateRequest,
    AIBreakdownRequest, AIBrainDumpRequest, AIBulkApproveTasksRequest,
    RoutineCreate, RoutineUpdate, RoutineLogToggle, AIAnalyzeInstructionsRequest,
    ScheduleProfileUpdate, WeeklyCommitmentCreate, WeeklyCommitmentBulkCreate,
    DayExceptionCreate, TimetableTextImportRequest, TimetableFileImportRequest,
    NotificationPreferencesUpdate
)
from integrations.telegram.account_linking import (
    generate_link_token, get_telegram_status, unlink_telegram_account
)
from integrations.telegram.webhook import router as telegram_webhook_router
from integrations.telegram.bot import (
    start_telegram_bot, stop_telegram_bot, get_bot_username
)
from auth import (
    hash_password, verify_password, set_session_cookie,
    clear_session_cookie, get_current_user
)
from ml_engine import (
    derive_deadline_state, predict_slippage_risk, predict_task_duration,
    get_recommended_next_task, get_workload_summary, update_user_streak_on_complete,
    generate_daily_plan, get_analytics_summary, parse_natural_language_task,
    get_activity_tracker_data, get_user_today, detect_task_domain, calculate_day_availability
)
from ai_assistant import (
    generate_task_breakdown, parse_brain_dump,
    analyze_task_instructions, parse_timetable_input
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await start_telegram_bot()
    try:
        yield
    finally:
        await stop_telegram_bot()


app = FastAPI(
    title="SmartDay 2.0 API",
    description="Personal Productivity Intelligence Platform — FastAPI + Relational SQL + AI/ML",
    version="2.0.0",
    lifespan=lifespan
)

# Mount static assets
if os.path.isdir(Config.STATIC_DIR):
    app.mount("/static", StaticFiles(directory=Config.STATIC_DIR), name="static")

app.include_router(telegram_webhook_router)


def _serialize_task(db: Session, user_id: int, t: Task) -> dict:
    risk_score, risk_level = predict_slippage_risk(db, user_id, t)
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description or "",
        "priority": t.priority,
        "task_domain": getattr(t, "task_domain", "study") or "study",
        "due_date": t.due_date.isoformat(),
        "scheduled_time": t.scheduled_time.strftime("%H:%M") if t.scheduled_time else None,
        "estimated_minutes": t.estimated_minutes,
        "actual_minutes": t.actual_minutes or 0,
        "workflow_status": t.workflow_status,
        "deadline_state": derive_deadline_state(t.due_date, t.workflow_status),
        "postpone_count": t.postpone_count or 0,
        "category_id": t.category_id,
        "category_name": t.category.name if t.category else None,
        "category_color": t.category.color_code if t.category else None,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "subtasks_total": len(t.subtasks),
        "subtasks_done": sum(1 for s in t.subtasks if s.is_completed),
        "remarks": getattr(t, "remarks", None) or "",
        "reported_via": getattr(t, "reported_via", "web") or "web",
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def _serialize_user(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "streak_count": u.streak_count,
        "daily_capacity_minutes": u.daily_capacity_minutes,
        "theme_preference": u.theme_preference,
        "timezone": getattr(u, "timezone", "Asia/Kolkata"),
    }


# -------------------------------------------------------------
# HEALTH & FRONTEND ENTRYPOINT
# -------------------------------------------------------------
@app.get("/api/v1/health")
def health_check():
    return {"status": "ok", "service": "SmartDay 2.0 FastAPI"}


@app.get("/", include_in_schema=False)
def serve_spa():
    index_path = os.path.join(Config.FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "SmartDay 2.0 API is running. Visit /docs for API documentation."}


# -------------------------------------------------------------
# AUTH ROUTES
# -------------------------------------------------------------
@app.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, response: Response, db: Session = Depends(get_db)):
    username = payload.username.strip()
    email = payload.email.strip().lower()

    existing = db.query(User).filter((User.username == username) | (User.email == email)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username or email already exists.")

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(payload.password)
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    seed_default_categories(db, user.id)
    set_session_cookie(response, user.id)
    return {"user": _serialize_user(user)}


@app.post("/api/v1/auth/login")
def login(payload: UserLogin, response: Response, db: Session = Depends(get_db)):
    ident = payload.username_or_email.strip()
    user = db.query(User).filter(
        (User.username == ident) | (User.email == ident.lower())
    ).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")

    set_session_cookie(response, user.id)
    return {"user": _serialize_user(user)}


@app.post("/api/v1/auth/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"message": "Logged out"}


@app.get("/api/v1/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {"user": _serialize_user(current_user)}


@app.patch("/api/v1/auth/preferences")
def update_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.theme_preference is not None:
        current_user.theme_preference = payload.theme_preference
    if payload.daily_capacity_minutes is not None:
        current_user.daily_capacity_minutes = payload.daily_capacity_minutes
    if payload.timezone is not None:
        try:
            ZoneInfo(payload.timezone)
            current_user.timezone = payload.timezone
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid IANA timezone string")
    db.commit()
    db.refresh(current_user)
    return {"user": _serialize_user(current_user)}


# -------------------------------------------------------------
# OVERVIEW ROUTE
# -------------------------------------------------------------
@app.get("/api/v1/overview")
def get_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = get_user_today(getattr(current_user, "timezone", "Asia/Kolkata"))
    active_tasks = db.query(Task).filter(
        Task.user_id == current_user.id,
        Task.workflow_status.in_(["Pending", "In Progress"])
    ).order_by(Task.due_date.asc()).all()

    overdue_count = sum(1 for t in active_tasks if t.due_date < today)
    due_today_count = sum(1 for t in active_tasks if t.due_date == today)
    today_all = [_serialize_task(db, current_user.id, t) for t in active_tasks if t.due_date <= today]
    today_list = today_all[:8]

    recommended = get_recommended_next_task(db, current_user.id)
    workload = get_workload_summary(db, current_user)
    analytics = get_analytics_summary(db, current_user.id)

    # Fixed Daily Routines for Today
    routines_today = _get_routines_with_today_status(db, current_user.id, today, active_only=True)

    # 3-3-3 Rule Breakdown (1 Deep Work, 3 Quick Tasks, + overflow count)
    deep_work = recommended
    quick_candidates = [t for t in today_all if not deep_work or t["id"] != deep_work["id"]]
    quick_tasks = quick_candidates[:3]
    extra_today_count = max(0, len(quick_candidates) - 3)

    return {
        "kpis": {
            "active_tasks": len(active_tasks),
            "due_today": due_today_count,
            "overdue": overdue_count,
            "streak_count": current_user.streak_count,
            "today_focus_minutes": analytics["today_focus_minutes"],
        },
        "recommended_task": recommended,
        "workload": workload,
        "today_tasks": today_list,
        "routines_today": routines_today,
        "three_three_three": {
            "deep_work": deep_work,
            "quick_tasks": quick_tasks,
            "extra_today_count": extra_today_count
        },
        "weekly_trend": analytics["weekly_trend"],
    }


def _get_routines_with_today_status(db: Session, user_id: int, target_date: date, active_only: bool = False):
    q = db.query(DailyRoutine).filter(DailyRoutine.user_id == user_id)
    if active_only:
        q = q.filter(DailyRoutine.is_active == True)
    routines = q.order_by(DailyRoutine.id.asc()).all()

    logs = db.query(RoutineLog).filter(
        RoutineLog.user_id == user_id,
        RoutineLog.log_date == target_date
    ).all()
    log_map = {l.routine_id: l for l in logs}

    out = []
    for r in routines:
        log = log_map.get(r.id)
        log_status = getattr(log, "status", None) if log else None
        if not log_status:
            log_status = "completed" if (log and log.is_completed) else "pending"
        out.append({
            "id": r.id,
            "title": r.title,
            "default_minutes": r.default_minutes,
            "is_study": getattr(r, "is_study", True),
            "scheduled_time": r.scheduled_time.strftime("%H:%M") if getattr(r, "scheduled_time", None) else None,
            "followup_time": r.followup_time.strftime("%H:%M") if getattr(r, "followup_time", None) else None,
            "followup_enabled": bool(getattr(r, "followup_enabled", True)),
            "followup_policy": getattr(r, "followup_policy", "gentle_twice") or "gentle_twice",
            "category_id": r.category_id,
            "category_name": r.category.name if r.category else None,
            "category_color": r.category.color_code if r.category else None,
            "is_active": r.is_active,
            "is_completed_today": bool(log and log.is_completed),
            "status_today": log_status,
            "remarks_today": (getattr(log, "remarks", None) or "") if log else "",
            "reported_via_today": (getattr(log, "reported_via", "web") or "web") if log else "web",
            "actual_minutes_today": log.actual_minutes if log else r.default_minutes,
        })
    return out


# -------------------------------------------------------------
# CATEGORIES ROUTES
# -------------------------------------------------------------
@app.get("/api/v1/categories")
def list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cats = db.query(Category).filter(Category.user_id == current_user.id).order_by(Category.name.asc()).all()
    return {
        "categories": [
            {"id": c.id, "name": c.name, "color_code": c.color_code}
            for c in cats
        ]
    }


@app.post("/api/v1/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cat = Category(user_id=current_user.id, name=payload.name.strip(), color_code=payload.color_code)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"category": {"id": cat.id, "name": cat.name, "color_code": cat.color_code}}


# -------------------------------------------------------------
# TASKS & SUBTASKS ROUTES
# -------------------------------------------------------------
@app.get("/api/v1/tasks")
def list_tasks(
    filter_type: str = Query("active", pattern="^(active|today|overdue|high|completed|all)$"),
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Task).filter(Task.user_id == current_user.id)
    today = date.today()

    if filter_type == "active":
        query = query.filter(Task.workflow_status.in_(["Pending", "In Progress"]))
    elif filter_type == "today":
        query = query.filter(Task.workflow_status.in_(["Pending", "In Progress"]), Task.due_date == today)
    elif filter_type == "overdue":
        query = query.filter(Task.workflow_status.in_(["Pending", "In Progress"]), Task.due_date < today)
    elif filter_type == "high":
        query = query.filter(Task.workflow_status.in_(["Pending", "In Progress"]), Task.priority == "High")
    elif filter_type == "completed":
        query = query.filter(Task.workflow_status == "Completed")

    if category_id is not None:
        query = query.filter(Task.category_id == category_id)
    if search:
        like_str = f"%{search.strip()}%"
        query = query.filter((Task.title.ilike(like_str)) | (Task.description.ilike(like_str)))

    tasks = query.order_by(Task.due_date.asc(), Task.id.desc()).all()
    return {"tasks": [_serialize_task(db, current_user.id, t) for t in tasks]}


@app.post("/api/v1/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cat_name = None
    if payload.category_id:
        cat = db.query(Category).filter(Category.id == payload.category_id, Category.user_id == current_user.id).first()
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found")
        cat_name = cat.name

    sched_t = None
    if payload.scheduled_time:
        try:
            sched_t = datetime.strptime(payload.scheduled_time.strip(), "%H:%M").time()
        except ValueError:
            pass

    domain = payload.task_domain or detect_task_domain(payload.title, cat_name)

    task = Task(
        user_id=current_user.id,
        category_id=payload.category_id,
        title=payload.title.strip(),
        description=(payload.description or "").strip(),
        priority=payload.priority,
        task_domain=domain,
        due_date=payload.due_date,
        scheduled_time=sched_t,
        estimated_minutes=payload.estimated_minutes,
        remarks=(payload.remarks.strip() if payload.remarks else None),
        reported_via="web",
        workflow_status="Pending"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    db.add(TaskActivityLog(user_id=current_user.id, task_id=task.id, action="created", details=f"Due {task.due_date}"))
    db.commit()

    ml_prediction = predict_task_duration(db, current_user.id, task.estimated_minutes, task.category_id, task.priority)
    return {"task": _serialize_task(db, current_user.id, task), "ml_duration_prediction": ml_prediction}


@app.post("/api/v1/tasks/quick-add", status_code=status.HTTP_201_CREATED)
def quick_add_task(
    payload: QuickAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    parsed = parse_natural_language_task(payload.quick_text, db, current_user.id)
    domain = detect_task_domain(parsed["title"], parsed.get("category_name"))
    task = Task(
        user_id=current_user.id,
        category_id=parsed["category_id"],
        title=parsed["title"],
        description="",
        priority=parsed["priority"],
        task_domain=domain,
        due_date=parsed["due_date"],
        estimated_minutes=parsed["estimated_minutes"],
        workflow_status="Pending"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    db.add(TaskActivityLog(user_id=current_user.id, task_id=task.id, action="created", details="Quick-add"))
    db.commit()
    return {"task": _serialize_task(db, current_user.id, task), "parsed": parsed}


@app.patch("/api/v1/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if payload.title is not None:
        task.title = payload.title.strip()
    if payload.description is not None:
        task.description = payload.description.strip()
    if payload.priority is not None:
        task.priority = payload.priority
    if payload.task_domain is not None:
        task.task_domain = payload.task_domain
    if payload.remarks is not None:
        task.remarks = payload.remarks.strip() or None
    if payload.estimated_minutes is not None:
        task.estimated_minutes = payload.estimated_minutes
    if payload.scheduled_time is not None:
        if payload.scheduled_time == "":
            task.scheduled_time = None
        else:
            try:
                task.scheduled_time = datetime.strptime(payload.scheduled_time.strip(), "%H:%M").time()
            except ValueError:
                pass
    if payload.category_id is not None:
        task.category_id = payload.category_id if payload.category_id > 0 else None

    if payload.due_date is not None and payload.due_date != task.due_date:
        if payload.due_date > task.due_date:
            task.postpone_count = (task.postpone_count or 0) + 1
            db.add(TaskActivityLog(
                user_id=current_user.id,
                task_id=task.id,
                action="postponed",
                details=f"Moved from {task.due_date} to {payload.due_date}"
            ))
        task.due_date = payload.due_date

    if payload.workflow_status is not None and payload.workflow_status != task.workflow_status:
        task.workflow_status = payload.workflow_status
        if payload.workflow_status == "Completed":
            task.completed_at = datetime.utcnow()
            update_user_streak_on_complete(db, current_user)
            db.add(TaskActivityLog(user_id=current_user.id, task_id=task.id, action="completed", details="Marked completed"))
        else:
            task.completed_at = None
            db.add(TaskActivityLog(user_id=current_user.id, task_id=task.id, action="status_changed", details=payload.workflow_status))

    db.commit()
    db.refresh(task)
    return {"task": _serialize_task(db, current_user.id, task), "streak_count": current_user.streak_count}


@app.delete("/api/v1/tasks/{task_id}")
def delete_task(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
    return {"message": "Task deleted"}


# --- Subtasks ---
@app.get("/api/v1/tasks/{task_id}/subtasks")
def get_subtasks(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "subtasks": [
            {"id": s.id, "task_id": s.task_id, "title": s.title, "estimated_minutes": s.estimated_minutes, "is_completed": s.is_completed}
            for s in task.subtasks
        ]
    }


@app.post("/api/v1/tasks/{task_id}/subtasks", status_code=status.HTTP_201_CREATED)
def add_subtask(
    task_id: int,
    payload: SubtaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    sub = Subtask(task_id=task.id, title=payload.title.strip(), estimated_minutes=payload.estimated_minutes)
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return {"subtask": {"id": sub.id, "task_id": sub.task_id, "title": sub.title, "estimated_minutes": sub.estimated_minutes, "is_completed": sub.is_completed}}


@app.patch("/api/v1/subtasks/{subtask_id}")
def toggle_subtask(
    subtask_id: int,
    payload: SubtaskToggle,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sub = db.query(Subtask).join(Task).filter(Subtask.id == subtask_id, Task.user_id == current_user.id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subtask not found")
    sub.is_completed = payload.is_completed
    db.commit()
    return {"subtask": {"id": sub.id, "is_completed": sub.is_completed}}


# -------------------------------------------------------------
# PLANNER / AUTO-TIMEBLOCKING ROUTES
# -------------------------------------------------------------
@app.get("/api/v1/planner/day")
def get_planner_day(
    plan_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    target_date = plan_date or date.today()
    blocks = db.query(ScheduleBlock).filter(
        ScheduleBlock.user_id == current_user.id,
        ScheduleBlock.block_date == target_date
    ).order_by(ScheduleBlock.start_time.asc()).all()

    return {
        "plan_date": target_date.isoformat(),
        "capacity_minutes": current_user.daily_capacity_minutes,
        "blocks": [
            {
                "id": b.id,
                "task_id": b.task_id,
                "block_date": b.block_date.isoformat(),
                "start_time": b.start_time.strftime("%H:%M"),
                "end_time": b.end_time.strftime("%H:%M"),
                "title": b.title,
                "block_type": b.block_type,
                "is_completed": b.is_completed,
            }
            for b in blocks
        ]
    }


@app.post("/api/v1/planner/generate")
def generate_planner_day(
    payload: PlannerGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    target_date = payload.plan_date or date.today()
    res = generate_daily_plan(db, current_user, target_date, payload.start_hour)
    return {"plan_date": target_date.isoformat(), **res}


# -------------------------------------------------------------
# FIXED DAILY ROUTINES ROUTES (3-3-3 MAINTENANCE)
# -------------------------------------------------------------
@app.get("/api/v1/routines")
def list_routines(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = get_user_today(getattr(current_user, "timezone", "Asia/Kolkata"))
    return {"routines": _get_routines_with_today_status(db, current_user.id, today, active_only=False)}


@app.post("/api/v1/routines", status_code=status.HTTP_201_CREATED)
def create_routine(
    payload: RoutineCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sched_t = datetime.strptime(payload.scheduled_time, "%H:%M").time() if payload.scheduled_time else None
    fol_t = datetime.strptime(payload.followup_time, "%H:%M").time() if payload.followup_time else None
    r = DailyRoutine(
        user_id=current_user.id,
        category_id=payload.category_id,
        title=payload.title.strip(),
        default_minutes=payload.default_minutes,
        is_study=payload.is_study,
        scheduled_time=sched_t,
        followup_time=fol_t,
        followup_enabled=payload.followup_enabled,
        followup_policy=payload.followup_policy,
        is_active=True
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return {
        "routine": {
            "id": r.id,
            "title": r.title,
            "default_minutes": r.default_minutes,
            "is_study": r.is_study,
            "scheduled_time": r.scheduled_time.strftime("%H:%M") if r.scheduled_time else None,
            "followup_time": r.followup_time.strftime("%H:%M") if r.followup_time else None,
            "followup_enabled": r.followup_enabled,
            "followup_policy": r.followup_policy,
            "is_active": r.is_active,
        }
    }


@app.patch("/api/v1/routines/{routine_id}")
def update_routine(
    routine_id: int,
    payload: RoutineUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    r = db.query(DailyRoutine).filter(DailyRoutine.id == routine_id, DailyRoutine.user_id == current_user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Routine not found")
    if payload.title is not None:
        r.title = payload.title.strip()
    if payload.default_minutes is not None:
        r.default_minutes = payload.default_minutes
    if payload.is_study is not None:
        r.is_study = payload.is_study
    if payload.category_id is not None:
        r.category_id = payload.category_id if payload.category_id > 0 else None
    if payload.scheduled_time is not None:
        r.scheduled_time = datetime.strptime(payload.scheduled_time, "%H:%M").time() if payload.scheduled_time else None
    if payload.followup_time is not None:
        r.followup_time = datetime.strptime(payload.followup_time, "%H:%M").time() if payload.followup_time else None
    if payload.followup_enabled is not None:
        r.followup_enabled = payload.followup_enabled
    if payload.followup_policy is not None:
        r.followup_policy = payload.followup_policy
    if payload.is_active is not None:
        r.is_active = payload.is_active
    db.commit()
    return {"message": "Routine updated"}


@app.delete("/api/v1/routines/{routine_id}")
def delete_routine(routine_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(DailyRoutine).filter(DailyRoutine.id == routine_id, DailyRoutine.user_id == current_user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Routine not found")
    db.delete(r)
    db.commit()
    return {"message": "Routine deleted"}


@app.post("/api/v1/routines/{routine_id}/log")
def toggle_routine_log(
    routine_id: int,
    payload: RoutineLogToggle,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    r = db.query(DailyRoutine).filter(DailyRoutine.id == routine_id, DailyRoutine.user_id == current_user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Routine not found")

    target_date = payload.log_date or get_user_today(getattr(current_user, "timezone", "Asia/Kolkata"))
    mins = payload.actual_minutes if payload.actual_minutes is not None else r.default_minutes

    if payload.status is not None:
        derived_status = payload.status
        is_completed = derived_status in ("completed", "partial")
    else:
        is_completed = payload.is_completed
        derived_status = "completed" if is_completed else "pending"

    now_utc = datetime.utcnow()
    log = db.query(RoutineLog).filter(
        RoutineLog.routine_id == r.id,
        RoutineLog.log_date == target_date
    ).first()

    if log:
        log.is_completed = is_completed
        log.status = derived_status
        log.actual_minutes = mins
        if payload.remarks is not None:
            log.remarks = payload.remarks.strip() or None
        if is_completed:
            log.completed_at = now_utc
        log.reported_via = "web"
    else:
        log = RoutineLog(
            user_id=current_user.id,
            routine_id=r.id,
            log_date=target_date,
            is_completed=is_completed,
            status=derived_status,
            actual_minutes=mins,
            remarks=(payload.remarks.strip() or None) if payload.remarks is not None else None,
            completed_at=now_utc if is_completed else None,
            reported_via="web",
        )
        db.add(log)

    if is_completed:
        update_user_streak_on_complete(db, current_user)

    db.commit()
    return {
        "routine_id": r.id,
        "log_date": target_date.isoformat(),
        "is_completed": log.is_completed,
        "status": log.status,
        "remarks": log.remarks or "",
        "actual_minutes": log.actual_minutes,
        "streak_count": current_user.streak_count
    }


# -------------------------------------------------------------
# FOCUS SESSION ROUTES
# -------------------------------------------------------------
@app.post("/api/v1/focus/start", status_code=status.HTTP_201_CREATED)
def start_focus(
    payload: FocusStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.task_id:
        task = db.query(Task).filter(Task.id == payload.task_id, Task.user_id == current_user.id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        if task.workflow_status == "Pending":
            task.workflow_status = "In Progress"

    if payload.routine_id:
        routine = db.query(DailyRoutine).filter(DailyRoutine.id == payload.routine_id, DailyRoutine.user_id == current_user.id).first()
        if not routine:
            raise HTTPException(status_code=404, detail="Routine not found")

    sess = FocusSession(
        user_id=current_user.id,
        task_id=payload.task_id,
        routine_id=payload.routine_id,
        started_at=datetime.utcnow(),
        duration_minutes=0,
        status="active"
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return {"session_id": sess.id, "started_at": sess.started_at.isoformat()}


@app.post("/api/v1/focus/{session_id}/stop")
def stop_focus(
    session_id: int,
    payload: FocusStopRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sess = db.query(FocusSession).filter(
        FocusSession.id == session_id,
        FocusSession.user_id == current_user.id
    ).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Focus session not found")

    sess.ended_at = datetime.utcnow()
    sess.duration_minutes = payload.duration_minutes
    sess.status = payload.status

    if sess.task_id:
        task = db.query(Task).filter(Task.id == sess.task_id, Task.user_id == current_user.id).first()
        if task:
            task.actual_minutes = (task.actual_minutes or 0) + payload.duration_minutes
            if payload.mark_task_done:
                task.workflow_status = "Completed"
                task.completed_at = datetime.utcnow()
                update_user_streak_on_complete(db, current_user)
                db.add(TaskActivityLog(user_id=current_user.id, task_id=task.id, action="completed", details=f"Completed via Focus ({payload.duration_minutes}m)"))

    if sess.routine_id:
        today = get_user_today(getattr(current_user, "timezone", "Asia/Kolkata"))
        r_log = db.query(RoutineLog).filter(
            RoutineLog.routine_id == sess.routine_id,
            RoutineLog.log_date == today
        ).first()
        if r_log:
            r_log.actual_minutes = (r_log.actual_minutes or 0) + payload.duration_minutes
            r_log.is_completed = True
        else:
            db.add(RoutineLog(
                user_id=current_user.id,
                routine_id=sess.routine_id,
                log_date=today,
                is_completed=True,
                actual_minutes=max(1, payload.duration_minutes)
            ))
        update_user_streak_on_complete(db, current_user)

    db.commit()
    return {"message": "Focus session saved", "duration_minutes": sess.duration_minutes, "streak_count": current_user.streak_count}


@app.get("/api/v1/focus/summary")
def focus_summary(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    sessions = db.query(FocusSession).filter(
        FocusSession.user_id == current_user.id
    ).order_by(FocusSession.started_at.desc()).limit(20).all()

    today_mins = sum(s.duration_minutes for s in sessions if s.started_at.date() == today)
    completed_cnt = sum(1 for s in sessions if s.started_at.date() == today and s.status == "completed")
    return {
        "today_focus_minutes": today_mins,
        "today_sessions_completed": completed_cnt,
        "recent_sessions": [
            {
                "id": s.id,
                "task_id": s.task_id,
                "task_title": s.task.title if s.task else "Free Focus",
                "duration_minutes": s.duration_minutes,
                "status": s.status,
                "started_at": s.started_at.isoformat()
            }
            for s in sessions[:8]
        ]
    }


# -------------------------------------------------------------
# ANALYTICS & ML PREDICTION ROUTES
# -------------------------------------------------------------
@app.get("/api/v1/analytics/overview")
def analytics_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_analytics_summary(db, current_user.id)


@app.get("/api/v1/analytics/activity")
def analytics_activity(
    period: str = Query("30d", pattern="^(7d|30d|1y)$"),
    activity_key: str = Query("all_fixed"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return get_activity_tracker_data(db, current_user.id, period, activity_key)


@app.post("/api/v1/ml/predict-duration")
def ml_predict_duration(
    estimated_minutes: int = Query(60, ge=5, le=1440),
    category_id: Optional[int] = None,
    priority: str = Query("Medium", pattern="^(Low|Medium|High)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return predict_task_duration(db, current_user.id, estimated_minutes, category_id, priority)


# -------------------------------------------------------------
# AI STUDIO ROUTES (PROPOSE -> USER CONFIRMS)
# -------------------------------------------------------------
@app.post("/api/v1/ai/breakdown")
def ai_breakdown(
    payload: AIBreakdownRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    title = payload.title or ""
    description = payload.description or ""
    est_mins = payload.estimated_minutes or 60

    if payload.task_id:
        task = db.query(Task).filter(Task.id == payload.task_id, Task.user_id == current_user.id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        title = task.title
        description = task.description or ""
        est_mins = task.estimated_minutes

    if not title:
        raise HTTPException(status_code=400, detail="Provide either task_id or title")

    result = generate_task_breakdown(title, description, est_mins)
    return {"task_id": payload.task_id, "task_title": title, **result}


@app.post("/api/v1/ai/brain-dump")
def ai_brain_dump(payload: AIBrainDumpRequest, current_user: User = Depends(get_current_user)):
    return parse_brain_dump(payload.text)


@app.post("/api/v1/ai/analyze-instructions")
def ai_analyze_instructions(payload: AIAnalyzeInstructionsRequest, current_user: User = Depends(get_current_user)):
    return analyze_task_instructions(payload.title or "", payload.instructions)


# -------------------------------------------------------------
# LIFE SCHEDULE, TIMETABLE & FUTURE-DATE AVAILABILITY ROUTES
# -------------------------------------------------------------
@app.get("/api/v1/schedule/profile")
def get_schedule_profile(current_user: User = Depends(get_current_user)):
    return {
        "sleep_start": getattr(current_user, "sleep_start", "23:00"),
        "sleep_end": getattr(current_user, "sleep_end", "07:00"),
        "commute_before_mins": getattr(current_user, "commute_before_mins", 60),
        "commute_after_mins": getattr(current_user, "commute_after_mins", 60),
        "block_campus_gaps": getattr(current_user, "block_campus_gaps", True),
    }


@app.patch("/api/v1/schedule/profile")
def update_schedule_profile(
    payload: ScheduleProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.sleep_start is not None:
        current_user.sleep_start = payload.sleep_start
    if payload.sleep_end is not None:
        current_user.sleep_end = payload.sleep_end
    if payload.commute_before_mins is not None:
        current_user.commute_before_mins = payload.commute_before_mins
    if payload.commute_after_mins is not None:
        current_user.commute_after_mins = payload.commute_after_mins
    if payload.block_campus_gaps is not None:
        current_user.block_campus_gaps = payload.block_campus_gaps
    db.commit()
    return {"message": "Schedule profile updated"}


@app.get("/api/v1/schedule/commitments")
def list_commitments(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(WeeklyCommitment).filter(
        WeeklyCommitment.user_id == current_user.id
    ).order_by(WeeklyCommitment.day_of_week.asc(), WeeklyCommitment.start_time.asc()).all()
    return {
        "commitments": [
            {
                "id": c.id,
                "day_of_week": c.day_of_week,
                "title": c.title,
                "commitment_type": c.commitment_type,
                "start_time": c.start_time.strftime("%H:%M"),
                "end_time": c.end_time.strftime("%H:%M"),
                "is_active": c.is_active
            }
            for c in items
        ]
    }


@app.post("/api/v1/schedule/commitments", status_code=status.HTTP_201_CREATED)
def add_commitments_bulk(
    payload: WeeklyCommitmentBulkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    created = []
    for c in payload.commitments:
        st = datetime.strptime(c.start_time, "%H:%M").time()
        et = datetime.strptime(c.end_time, "%H:%M").time()
        if et <= st:
            continue
        item = WeeklyCommitment(
            user_id=current_user.id,
            day_of_week=c.day_of_week,
            title=c.title.strip(),
            commitment_type=c.commitment_type,
            start_time=st,
            end_time=et,
            is_active=True
        )
        db.add(item)
        created.append(item)
    db.commit()
    return {"created_count": len(created)}


# -------------------------------------------------------------
# TELEGRAM ACCOUNT LINKING & NOTIFICATION PREFERENCES (PHASE 1)
# -------------------------------------------------------------
@app.get("/api/v1/telegram/status")
def telegram_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = get_telegram_status(db, current_user)
    data["bot_configured"] = bool(Config.TELEGRAM_BOT_TOKEN)
    data["bot_username"] = get_bot_username()
    data["bot_mode"] = Config.TELEGRAM_MODE
    return data


@app.post("/api/v1/telegram/link-token")
def telegram_create_link_token(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return generate_link_token(db, current_user.id, ttl_minutes=10)


@app.delete("/api/v1/telegram/unlink")
def telegram_unlink(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    unlinked = unlink_telegram_account(db, current_user.id)
    return {"unlinked": unlinked, "message": "Telegram account unlinked." if unlinked else "No active Telegram link found."}


@app.patch("/api/v1/notifications/preferences")
def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.daily_digest_enabled is not None:
        current_user.daily_digest_enabled = payload.daily_digest_enabled
    if payload.daily_digest_time is not None:
        current_user.daily_digest_time = payload.daily_digest_time
    if payload.quiet_hours_start is not None:
        current_user.quiet_hours_start = payload.quiet_hours_start or None
    if payload.quiet_hours_end is not None:
        current_user.quiet_hours_end = payload.quiet_hours_end or None
    db.commit()
    return get_telegram_status(db, current_user)


@app.delete("/api/v1/schedule/commitments/{cid}")
def delete_commitment(cid: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(WeeklyCommitment).filter(WeeklyCommitment.id == cid, WeeklyCommitment.user_id == current_user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    db.delete(c)
    db.commit()
    return {"message": "Commitment deleted"}


@app.get("/api/v1/schedule/exceptions")
def list_exceptions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(DayException).filter(
        DayException.user_id == current_user.id
    ).order_by(DayException.event_date.asc()).all()
    return {
        "exceptions": [
            {
                "id": e.id,
                "event_date": e.event_date.isoformat(),
                "title": e.title,
                "start_time": e.start_time.strftime("%H:%M") if e.start_time else None,
                "end_time": e.end_time.strftime("%H:%M") if e.end_time else None,
                "is_day_off": e.is_day_off
            }
            for e in items
        ]
    }


@app.post("/api/v1/schedule/exceptions", status_code=status.HTTP_201_CREATED)
def create_exception(
    payload: DayExceptionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    st = datetime.strptime(payload.start_time, "%H:%M").time() if payload.start_time else None
    et = datetime.strptime(payload.end_time, "%H:%M").time() if payload.end_time else None
    ex = DayException(
        user_id=current_user.id,
        event_date=payload.event_date,
        title=payload.title.strip(),
        start_time=st,
        end_time=et,
        is_day_off=payload.is_day_off
    )
    db.add(ex)
    db.commit()
    db.refresh(ex)
    return {"exception": {"id": ex.id, "event_date": ex.event_date.isoformat(), "title": ex.title}}


@app.delete("/api/v1/schedule/exceptions/{eid}")
def delete_exception(eid: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ex = db.query(DayException).filter(DayException.id == eid, DayException.user_id == current_user.id).first()
    if not ex:
        raise HTTPException(status_code=404, detail="Exception not found")
    db.delete(ex)
    db.commit()
    return {"message": "Exception deleted"}


@app.get("/api/v1/schedule/availability")
def get_availability(
    target_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    d = target_date or get_user_today(getattr(current_user, "timezone", "Asia/Kolkata"))
    return calculate_day_availability(db, current_user, d)


@app.post("/api/v1/schedule/import-text")
def import_timetable_text(
    payload: TimetableTextImportRequest,
    current_user: User = Depends(get_current_user)
):
    return parse_timetable_input(raw_text=payload.text)


@app.post("/api/v1/schedule/import-file")
def import_timetable_file(
    payload: TimetableFileImportRequest,
    current_user: User = Depends(get_current_user)
):
    return parse_timetable_input(b64_data=payload.content_base64, mime_type=payload.mime_type)


@app.post("/api/v1/ai/approve-tasks", status_code=status.HTTP_201_CREATED)
def ai_approve_tasks(
    payload: AIBulkApproveTasksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    created = []
    for item in payload.tasks:
        t = Task(
            user_id=current_user.id,
            category_id=item.category_id,
            title=item.title.strip(),
            description=(item.description or "").strip(),
            priority=item.priority,
            due_date=item.due_date,
            estimated_minutes=item.estimated_minutes,
            workflow_status="Pending"
        )
        db.add(t)
        db.flush()
        db.add(TaskActivityLog(user_id=current_user.id, task_id=t.id, action="created", details="Approved from AI Studio"))
        created.append(t)

    db.commit()
    return {"created_count": len(created)}


# -------------------------------------------------------------
# TELEGRAM ACCOUNT LINKING & NOTIFICATION PREFERENCES (PHASE 1)
# -------------------------------------------------------------
@app.get("/api/v1/telegram/status")
def telegram_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = get_telegram_status(db, current_user)
    data["bot_configured"] = bool(Config.TELEGRAM_BOT_TOKEN)
    data["bot_username"] = get_bot_username()
    data["bot_mode"] = Config.TELEGRAM_MODE
    return data


@app.post("/api/v1/telegram/link-token")
def telegram_create_link_token(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return generate_link_token(db, current_user.id, ttl_minutes=10)


@app.delete("/api/v1/telegram/unlink")
def telegram_unlink(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    unlinked = unlink_telegram_account(db, current_user.id)
    return {"unlinked": unlinked, "message": "Telegram account unlinked." if unlinked else "No active Telegram link found."}


@app.patch("/api/v1/notifications/preferences")
def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.daily_digest_enabled is not None:
        current_user.daily_digest_enabled = payload.daily_digest_enabled
    if payload.daily_digest_time is not None:
        current_user.daily_digest_time = payload.daily_digest_time
    if payload.quiet_hours_start is not None:
        current_user.quiet_hours_start = payload.quiet_hours_start or None
    if payload.quiet_hours_end is not None:
        current_user.quiet_hours_end = payload.quiet_hours_end or None
    db.commit()
    return get_telegram_status(db, current_user)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=5000, reload=True)
