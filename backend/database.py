import pymysql
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker, Session
from config import Config
from models import Base, Category

DATABASE_URL = Config.get_database_url()

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency yielding a SQLAlchemy session."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_mysql_database():
    """Creates the target MySQL database if it does not exist yet."""
    if not DATABASE_URL.startswith("mysql+pymysql://"):
        return
    conn = pymysql.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        autocommit=True
    )
    with conn.cursor() as cursor:
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
        )
    conn.close()


def _migrate_v1_columns():
    """
    Safely upgrades existing v1.0 tables (users, tasks) to SmartDay 2.0 columns
    without losing any existing user accounts, categories, or tasks.
    """
    inspector = inspect(engine)
    tables = inspector.get_table_names()

    with engine.begin() as conn:
        if 'users' in tables:
            user_cols = {c['name'] for c in inspector.get_columns('users')}
            if 'daily_capacity_minutes' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN daily_capacity_minutes INT NOT NULL DEFAULT 480"))
            if 'theme_preference' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN theme_preference VARCHAR(10) NOT NULL DEFAULT 'light'"))
            if 'timezone' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata'"))
            if 'sleep_start' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN sleep_start VARCHAR(5) NOT NULL DEFAULT '23:00'"))
            if 'sleep_end' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN sleep_end VARCHAR(5) NOT NULL DEFAULT '07:00'"))
            if 'commute_before_mins' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN commute_before_mins INT NOT NULL DEFAULT 60"))
            if 'commute_after_mins' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN commute_after_mins INT NOT NULL DEFAULT 60"))
            if 'block_campus_gaps' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN block_campus_gaps BOOLEAN NOT NULL DEFAULT TRUE"))
            if 'daily_digest_enabled' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN daily_digest_enabled BOOLEAN NOT NULL DEFAULT TRUE"))
            if 'daily_digest_time' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN daily_digest_time VARCHAR(5) NOT NULL DEFAULT '07:00'"))
            if 'quiet_hours_start' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN quiet_hours_start VARCHAR(5) NULL DEFAULT '23:00'"))
            if 'quiet_hours_end' not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN quiet_hours_end VARCHAR(5) NULL DEFAULT '06:30'"))

        is_mysql = DATABASE_URL.startswith("mysql+pymysql://")

        if 'tasks' in tables:
            task_cols = {c['name'] for c in inspector.get_columns('tasks')}
            if 'estimated_minutes' not in task_cols:
                conn.execute(text("ALTER TABLE tasks ADD COLUMN estimated_minutes INT NOT NULL DEFAULT 60"))
                if 'estimated_hours' in task_cols:
                    conn.execute(text("UPDATE tasks SET estimated_minutes = GREATEST(15, ROUND(estimated_hours * 60))"))

            if 'actual_minutes' not in task_cols:
                conn.execute(text("ALTER TABLE tasks ADD COLUMN actual_minutes INT NOT NULL DEFAULT 0"))

            if 'postpone_count' not in task_cols:
                conn.execute(text("ALTER TABLE tasks ADD COLUMN postpone_count INT NOT NULL DEFAULT 0"))

            if 'scheduled_time' not in task_cols:
                conn.execute(text("ALTER TABLE tasks ADD COLUMN scheduled_time TIME NULL"))
            if 'task_domain' not in task_cols:
                col_def = "ENUM('study', 'personal') NOT NULL DEFAULT 'study'" if is_mysql else "VARCHAR(16) NOT NULL DEFAULT 'study'"
                conn.execute(text(f"ALTER TABLE tasks ADD COLUMN task_domain {col_def}"))
            if 'remarks' not in task_cols:
                conn.execute(text("ALTER TABLE tasks ADD COLUMN remarks TEXT NULL"))
            if 'reported_via' not in task_cols:
                col_def = "ENUM('web', 'telegram') NOT NULL DEFAULT 'web'" if is_mysql else "VARCHAR(16) NOT NULL DEFAULT 'web'"
                conn.execute(text(f"ALTER TABLE tasks ADD COLUMN reported_via {col_def}"))
            if 'workflow_status' not in task_cols:
                conn.execute(text(
                    "ALTER TABLE tasks ADD COLUMN workflow_status "
                    "ENUM('Pending', 'In Progress', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Pending'"
                ))
                if 'status' in task_cols:
                    conn.execute(text("""
                        UPDATE tasks SET workflow_status = CASE
                            WHEN status = 'Completed' THEN 'Completed'
                            WHEN status = 'In Progress' THEN 'In Progress'
                            ELSE 'Pending'
                        END
                    """))

        if 'daily_routines' in tables:
            dr_cols = {c['name'] for c in inspector.get_columns('daily_routines')}
            if 'is_study' not in dr_cols:
                conn.execute(text("ALTER TABLE daily_routines ADD COLUMN is_study BOOLEAN NOT NULL DEFAULT TRUE"))
            if 'scheduled_time' not in dr_cols:
                conn.execute(text("ALTER TABLE daily_routines ADD COLUMN scheduled_time TIME NULL"))
            if 'followup_time' not in dr_cols:
                conn.execute(text("ALTER TABLE daily_routines ADD COLUMN followup_time TIME NULL"))
            if 'followup_enabled' not in dr_cols:
                conn.execute(text("ALTER TABLE daily_routines ADD COLUMN followup_enabled BOOLEAN NOT NULL DEFAULT TRUE"))
            if 'followup_policy' not in dr_cols:
                col_def = "ENUM('none', 'once', 'gentle_twice') NOT NULL DEFAULT 'gentle_twice'" if is_mysql else "VARCHAR(16) NOT NULL DEFAULT 'gentle_twice'"
                conn.execute(text(f"ALTER TABLE daily_routines ADD COLUMN followup_policy {col_def}"))

        if 'routine_logs' in tables:
            rl_cols = {c['name'] for c in inspector.get_columns('routine_logs')}
            if 'status' not in rl_cols:
                col_def = "ENUM('pending', 'completed', 'partial', 'skipped', 'missed') NOT NULL DEFAULT 'completed'" if is_mysql else "VARCHAR(16) NOT NULL DEFAULT 'completed'"
                conn.execute(text(f"ALTER TABLE routine_logs ADD COLUMN status {col_def}"))
                conn.execute(text("UPDATE routine_logs SET status = CASE WHEN is_completed THEN 'completed' ELSE 'pending' END"))
            if 'remarks' not in rl_cols:
                conn.execute(text("ALTER TABLE routine_logs ADD COLUMN remarks TEXT NULL"))
            if 'completed_at' not in rl_cols:
                conn.execute(text("ALTER TABLE routine_logs ADD COLUMN completed_at DATETIME NULL"))
            if 'reported_via' not in rl_cols:
                col_def = "ENUM('web', 'telegram') NOT NULL DEFAULT 'web'" if is_mysql else "VARCHAR(16) NOT NULL DEFAULT 'web'"
                conn.execute(text(f"ALTER TABLE routine_logs ADD COLUMN reported_via {col_def}"))

        if 'focus_sessions' in tables:
            fs_cols = {c['name'] for c in inspector.get_columns('focus_sessions')}
            if 'routine_id' not in fs_cols:
                conn.execute(text("ALTER TABLE focus_sessions ADD COLUMN routine_id INT NULL"))

        if 'schedule_blocks' in tables:
            sb_cols = {c['name'] for c in inspector.get_columns('schedule_blocks')}
            if 'routine_id' not in sb_cols:
                conn.execute(text("ALTER TABLE schedule_blocks ADD COLUMN routine_id INT NULL"))
                if DATABASE_URL.startswith("mysql+pymysql://"):
                    conn.execute(text(
                        "ALTER TABLE schedule_blocks MODIFY COLUMN block_type "
                        "ENUM('task', 'routine', 'break') NOT NULL DEFAULT 'task'"
                    ))


def init_db() -> bool:
    """Initializes the relational SQL database, migrates v1 columns, and creates new tables."""
    try:
        _ensure_mysql_database()
        _migrate_v1_columns()
        Base.metadata.create_all(bind=engine)
        print("[DB] Relational SQL database initialized and migrated successfully.")
        return True
    except Exception as e:
        print(f"[DB] Initialization error: {e}")
        return False


def seed_default_categories(db: Session, user_id: int):
    """Creates friendly default categories for a newly registered user."""
    defaults = [
        ("Work", "#6366f1"),      # Indigo
        ("Study", "#8b5cf6"),     # Violet
        ("Personal", "#10b981"),  # Emerald
        ("Urgent", "#ef4444"),    # Rose
    ]
    for name, color in defaults:
        db.add(Category(user_id=user_id, name=name, color_code=color))
    db.commit()
