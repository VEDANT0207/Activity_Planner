from datetime import date, time
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field


# --- Auth & User ---
class UserRegister(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=128)


class UserLogin(BaseModel):
    username_or_email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class UserPreferencesUpdate(BaseModel):
    theme_preference: Optional[str] = Field(None, pattern="^(light|dark)$")
    daily_capacity_minutes: Optional[int] = Field(None, ge=60, le=960)
    timezone: Optional[str] = Field(None, max_length=64)


# --- Categories ---
class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    color_code: str = Field(default="#6366f1", pattern="^#[0-9a-fA-F]{6}$")


# --- Tasks & Subtasks ---
class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = ""
    priority: str = Field(default="Medium", pattern="^(Low|Medium|High)$")
    task_domain: Optional[str] = Field(None, pattern="^(study|personal)$")
    due_date: date
    scheduled_time: Optional[str] = None
    estimated_minutes: int = Field(default=60, ge=5, le=1440)
    category_id: Optional[int] = None
    remarks: Optional[str] = Field(None, max_length=500)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = None
    priority: Optional[str] = Field(None, pattern="^(Low|Medium|High)$")
    task_domain: Optional[str] = Field(None, pattern="^(study|personal)$")
    due_date: Optional[date] = None
    scheduled_time: Optional[str] = None
    estimated_minutes: Optional[int] = Field(None, ge=5, le=1440)
    workflow_status: Optional[str] = Field(None, pattern="^(Pending|In Progress|Completed|Cancelled)$")
    category_id: Optional[int] = None
    remarks: Optional[str] = Field(None, max_length=500)


class QuickAddRequest(BaseModel):
    quick_text: str = Field(..., min_length=1, max_length=300)


class SubtaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    estimated_minutes: int = Field(default=15, ge=5, le=480)


class SubtaskToggle(BaseModel):
    is_completed: bool


# --- Focus Sessions ---
class FocusStartRequest(BaseModel):
    task_id: Optional[int] = None
    routine_id: Optional[int] = None


class FocusStopRequest(BaseModel):
    duration_minutes: int = Field(..., ge=0, le=480)
    status: str = Field(default="completed", pattern="^(completed|paused|interrupted)$")
    mark_task_done: bool = False


# --- Fixed Daily Routines (3-3-3 Maintenance) ---
class RoutineCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    default_minutes: int = Field(default=30, ge=5, le=480)
    is_study: bool = True
    category_id: Optional[int] = None
    scheduled_time: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")
    followup_time: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")
    followup_enabled: bool = True
    followup_policy: str = Field(default="gentle_twice", pattern="^(none|once|gentle_twice)$")


class RoutineUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    default_minutes: Optional[int] = Field(None, ge=5, le=480)
    is_study: Optional[bool] = None
    category_id: Optional[int] = None
    scheduled_time: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")
    followup_time: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")
    followup_enabled: Optional[bool] = None
    followup_policy: Optional[str] = Field(None, pattern="^(none|once|gentle_twice)$")
    is_active: Optional[bool] = None


class RoutineLogToggle(BaseModel):
    is_completed: bool = True
    status: Optional[str] = Field(None, pattern="^(pending|completed|partial|skipped|missed)$")
    actual_minutes: Optional[int] = Field(None, ge=0, le=600)
    remarks: Optional[str] = Field(None, max_length=500)
    log_date: Optional[date] = None


class NotificationPreferencesUpdate(BaseModel):
    daily_digest_enabled: Optional[bool] = None
    daily_digest_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    quiet_hours_start: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")
    quiet_hours_end: Optional[str] = Field(None, pattern=r"^(\d{2}:\d{2})?$")


# --- Planner ---
class PlannerGenerateRequest(BaseModel):
    plan_date: Optional[date] = None
    start_hour: int = Field(default=9, ge=5, le=20)


# --- AI Studio ---
class AIBreakdownRequest(BaseModel):
    task_id: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = ""
    estimated_minutes: Optional[int] = 60


class AIBrainDumpRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000)


class AIBulkApproveTasksRequest(BaseModel):
    tasks: List[TaskCreate]


class AIAnalyzeInstructionsRequest(BaseModel):
    title: Optional[str] = ""
    instructions: str = Field(..., min_length=3, max_length=3000)


# --- Life Schedule, Weekly Timetable & Exceptions ---
class ScheduleProfileUpdate(BaseModel):
    sleep_start: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    sleep_end: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    commute_before_mins: Optional[int] = Field(None, ge=0, le=240)
    commute_after_mins: Optional[int] = Field(None, ge=0, le=240)
    block_campus_gaps: Optional[bool] = None


class WeeklyCommitmentCreate(BaseModel):
    day_of_week: int = Field(..., ge=0, le=6)
    title: str = Field(..., min_length=1, max_length=150)
    commitment_type: str = Field(default="campus", pattern="^(campus|exercise|meal|other)$")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")


class WeeklyCommitmentBulkCreate(BaseModel):
    commitments: List[WeeklyCommitmentCreate]


class DayExceptionCreate(BaseModel):
    event_date: date
    title: str = Field(..., min_length=1, max_length=150)
    start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    is_day_off: bool = False


class TimetableTextImportRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=6000)


class TimetableFileImportRequest(BaseModel):
    filename: str
    mime_type: str
    content_base64: str
