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
