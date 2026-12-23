from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, BigInteger, String, Text, Date, DateTime, Time, Boolean,
    ForeignKey, Enum, Index
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), nullable=False, unique=True, index=True)
    email = Column(String(100), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    streak_count = Column(Integer, nullable=False, default=0)
    last_active_date = Column(Date, nullable=True)
    daily_capacity_minutes = Column(Integer, nullable=False, default=480)  # 8 hours default
    theme_preference = Column(String(10), nullable=False, default='light')  # 'light' | 'dark'
    timezone = Column(String(64), nullable=False, default='Asia/Kolkata')
    sleep_start = Column(String(5), nullable=False, default='23:00')
    sleep_end = Column(String(5), nullable=False, default='07:00')
    commute_before_mins = Column(Integer, nullable=False, default=60)
    commute_after_mins = Column(Integer, nullable=False, default=60)
    block_campus_gaps = Column(Boolean, nullable=False, default=True)
    daily_digest_enabled = Column(Boolean, nullable=False, default=True)
    daily_digest_time = Column(String(5), nullable=False, default='07:00')
    quiet_hours_start = Column(String(5), nullable=True, default='23:00')
    quiet_hours_end = Column(String(5), nullable=True, default='06:30')
    created_at = Column(DateTime, default=datetime.utcnow)

    categories = relationship('Category', back_populates='user', cascade='all, delete-orphan')
    tasks = relationship('Task', back_populates='user', cascade='all, delete-orphan')
    focus_sessions = relationship('FocusSession', back_populates='user', cascade='all, delete-orphan')
    schedule_blocks = relationship('ScheduleBlock', back_populates='user', cascade='all, delete-orphan')
    routines = relationship('DailyRoutine', back_populates='user', cascade='all, delete-orphan')
    weekly_commitments = relationship('WeeklyCommitment', back_populates='user', cascade='all, delete-orphan')
    day_exceptions = relationship('DayException', back_populates='user', cascade='all, delete-orphan')
    telegram_account = relationship('TelegramAccount', back_populates='user', uselist=False, cascade='all, delete-orphan')
    telegram_link_tokens = relationship('TelegramLinkToken', back_populates='user', cascade='all, delete-orphan')
    notification_jobs = relationship('NotificationJob', back_populates='user', cascade='all, delete-orphan')
    conversation_messages = relationship('ConversationMessage', back_populates='user', cascade='all, delete-orphan')


class Category(Base):
    __tablename__ = 'categories'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    name = Column(String(50), nullable=False)
    color_code = Column(String(7), nullable=False, default='#6366f1')
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship('User', back_populates='categories')
    tasks = relationship('Task', back_populates='category')


class Task(Base):
    __tablename__ = 'tasks'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    category_id = Column(Integer, ForeignKey('categories.id', ondelete='SET NULL'), nullable=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(Enum('Low', 'Medium', 'High', name='task_priority_enum'), nullable=False, default='Medium')
    task_domain = Column(Enum('study', 'personal', name='task_domain_enum'), nullable=False, default='study')
    due_date = Column(Date, nullable=False)
    scheduled_time = Column(Time, nullable=True)
    estimated_minutes = Column(Integer, nullable=False, default=60)
    actual_minutes = Column(Integer, nullable=False, default=0)
    workflow_status = Column(
        Enum('Pending', 'In Progress', 'Completed', 'Cancelled', name='workflow_status_enum'),
        nullable=False,
        default='Pending'
    )
    remarks = Column(Text, nullable=True)
    reported_via = Column(Enum('web', 'telegram', name='task_reported_via_enum'), nullable=False, default='web')
    postpone_count = Column(Integer, nullable=False, default=0)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship('User', back_populates='tasks')
    category = relationship('Category', back_populates='tasks')
    subtasks = relationship('Subtask', back_populates='task', cascade='all, delete-orphan')
    focus_sessions = relationship('FocusSession', back_populates='task', cascade='all, delete-orphan')
    schedule_blocks = relationship('ScheduleBlock', back_populates='task', cascade='all, delete-orphan')
    activity_logs = relationship('TaskActivityLog', back_populates='task', cascade='all, delete-orphan')

    __table_args__ = (
        Index('idx_tasks_user_workflow', 'user_id', 'workflow_status'),
        Index('idx_tasks_user_due', 'user_id', 'due_date'),
    )


class Subtask(Base):
    __tablename__ = 'subtasks'

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)
    title = Column(String(200), nullable=False)
    estimated_minutes = Column(Integer, nullable=False, default=15)
    is_completed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    task = relationship('Task', back_populates='subtasks')


class FocusSession(Base):
    __tablename__ = 'focus_sessions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    task_id = Column(Integer, ForeignKey('tasks.id', ondelete='SET NULL'), nullable=True)
    routine_id = Column(Integer, ForeignKey('daily_routines.id', ondelete='SET NULL'), nullable=True)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, nullable=False, default=0)
    status = Column(
        Enum('active', 'paused', 'completed', 'interrupted', name='focus_status_enum'),
        nullable=False,
        default='active'
    )

    user = relationship('User', back_populates='focus_sessions')
    task = relationship('Task', back_populates='focus_sessions')


class ScheduleBlock(Base):
    __tablename__ = 'schedule_blocks'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    task_id = Column(Integer, ForeignKey('tasks.id', ondelete='CASCADE'), nullable=True)
    routine_id = Column(Integer, ForeignKey('daily_routines.id', ondelete='CASCADE'), nullable=True)
    block_date = Column(Date, nullable=False, default=date.today)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    title = Column(String(150), nullable=False)
    block_type = Column(Enum('task', 'routine', 'break', name='block_type_enum'), nullable=False, default='task')
    is_completed = Column(Boolean, nullable=False, default=False)

    user = relationship('User', back_populates='schedule_blocks')
    task = relationship('Task', back_populates='schedule_blocks')


class TaskActivityLog(Base):
    __tablename__ = 'task_activity_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    task_id = Column(Integer, ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)
    action = Column(String(50), nullable=False)  # created, postponed, status_changed, completed
    details = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    task = relationship('Task', back_populates='activity_logs')


class DailyRoutine(Base):
    __tablename__ = 'daily_routines'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    category_id = Column(Integer, ForeignKey('categories.id', ondelete='SET NULL'), nullable=True)
    title = Column(String(150), nullable=False)
    default_minutes = Column(Integer, nullable=False, default=30)
    is_study = Column(Boolean, nullable=False, default=True)
    scheduled_time = Column(Time, nullable=True)
    followup_time = Column(Time, nullable=True)
    followup_enabled = Column(Boolean, nullable=False, default=True)
    followup_policy = Column(
        Enum('none', 'once', 'gentle_twice', name='followup_policy_enum'),
        nullable=False,
        default='gentle_twice'
    )
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship('User', back_populates='routines')
    category = relationship('Category')
    logs = relationship('RoutineLog', back_populates='routine', cascade='all, delete-orphan')


class RoutineLog(Base):
    __tablename__ = 'routine_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    routine_id = Column(Integer, ForeignKey('daily_routines.id', ondelete='CASCADE'), nullable=False)
    log_date = Column(Date, nullable=False, default=date.today)
    is_completed = Column(Boolean, nullable=False, default=True)
    status = Column(
        Enum('pending', 'completed', 'partial', 'skipped', 'missed', name='routine_status_enum'),
        nullable=False,
        default='completed'
    )
    actual_minutes = Column(Integer, nullable=False, default=30)
    remarks = Column(Text, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    reported_via = Column(Enum('web', 'telegram', name='routine_reported_via_enum'), nullable=False, default='web')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    routine = relationship('DailyRoutine', back_populates='logs')

    __table_args__ = (
        Index('idx_routine_log_unique_day', 'routine_id', 'log_date', unique=True),
    )


class WeeklyCommitment(Base):
    __tablename__ = 'weekly_commitments'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0=Mon .. 6=Sun
    title = Column(String(150), nullable=False)
    commitment_type = Column(
        Enum('campus', 'exercise', 'meal', 'other', name='commitment_type_enum'),
        nullable=False,
        default='campus'
    )
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)

    user = relationship('User', back_populates='weekly_commitments')

    __table_args__ = (
        Index('idx_weekly_user_day', 'user_id', 'day_of_week'),
    )


class DayException(Base):
    __tablename__ = 'day_exceptions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    event_date = Column(Date, nullable=False)
    title = Column(String(150), nullable=False)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    is_day_off = Column(Boolean, nullable=False, default=False)

    user = relationship('User', back_populates='day_exceptions')

    __table_args__ = (
        Index('idx_exception_user_date', 'user_id', 'event_date'),
    )


class TelegramAccount(Base):
    __tablename__ = 'telegram_accounts'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True)
    telegram_user_id = Column(BigInteger, nullable=False, unique=True, index=True)
    telegram_username = Column(String(100), nullable=True)
    telegram_first_name = Column(String(100), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    linked_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    unlinked_at = Column(DateTime, nullable=True)

    user = relationship('User', back_populates='telegram_account')


class TelegramLinkToken(Base):
    __tablename__ = 'telegram_link_tokens'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship('User', back_populates='telegram_link_tokens')


class NotificationJob(Base):
    __tablename__ = 'notification_jobs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    target_type = Column(
        Enum(
            'digest', 'task_reminder', 'routine_reminder',
            'routine_followup', 'routine_gentle_nudge',
            name='notif_target_type_enum'
        ),
        nullable=False
    )
    task_id = Column(Integer, ForeignKey('tasks.id', ondelete='CASCADE'), nullable=True)
    routine_id = Column(Integer, ForeignKey('daily_routines.id', ondelete='CASCADE'), nullable=True)
    target_date = Column(Date, nullable=False)
    scheduled_at_utc = Column(DateTime, nullable=False, index=True)
    status = Column(
        Enum('pending', 'sent', 'cancelled', 'failed', name='notif_status_enum'),
        nullable=False,
        default='pending'
    )
    idempotency_key = Column(String(120), nullable=False, unique=True, index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    last_error = Column(String(255), nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship('User', back_populates='notification_jobs')

    __table_args__ = (
        Index('idx_notif_user_status_sched', 'user_id', 'status', 'scheduled_at_utc'),
    )


class ConversationMessage(Base):
    __tablename__ = 'conversation_messages'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    telegram_user_id = Column(BigInteger, nullable=False, index=True)
    telegram_update_id = Column(BigInteger, nullable=True, unique=True)
    telegram_message_id = Column(BigInteger, nullable=True)
    direction = Column(Enum('in', 'out', name='msg_direction_enum'), nullable=False)
    message_text = Column(Text, nullable=False)
    parsed_intent = Column(String(64), nullable=True)
    processing_status = Column(String(32), nullable=False, default='ok')
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship('User', back_populates='conversation_messages')
