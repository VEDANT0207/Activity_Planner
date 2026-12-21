from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Text, Date, DateTime, Time, Boolean,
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
    created_at = Column(DateTime, default=datetime.utcnow)

    categories = relationship('Category', back_populates='user', cascade='all, delete-orphan')
    tasks = relationship('Task', back_populates='user', cascade='all, delete-orphan')
    focus_sessions = relationship('FocusSession', back_populates='user', cascade='all, delete-orphan')
    schedule_blocks = relationship('ScheduleBlock', back_populates='user', cascade='all, delete-orphan')
    routines = relationship('DailyRoutine', back_populates='user', cascade='all, delete-orphan')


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
    due_date = Column(Date, nullable=False)
    scheduled_time = Column(Time, nullable=True)
    estimated_minutes = Column(Integer, nullable=False, default=60)
    actual_minutes = Column(Integer, nullable=False, default=0)
    workflow_status = Column(
        Enum('Pending', 'In Progress', 'Completed', 'Cancelled', name='workflow_status_enum'),
        nullable=False,
        default='Pending'
    )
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
    actual_minutes = Column(Integer, nullable=False, default=30)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    routine = relationship('DailyRoutine', back_populates='logs')

    __table_args__ = (
        Index('idx_routine_log_unique_day', 'routine_id', 'log_date', unique=True),
    )
