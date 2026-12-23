import os
from urllib.parse import quote_plus

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load environment variables from .env with safe fallback
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE_DIR, '.env'))
except ImportError:
    env_path = os.path.join(BASE_DIR, '.env')
    if os.path.exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    os.environ.setdefault(k.strip(), v.strip())


class Config:
    APP_NAME = "SmartDay 2.0"
    SECRET_KEY = os.getenv('SECRET_KEY', 'smartday-2-secret-key-2026-change-in-prod')

    # Relational SQL Configuration (MySQL 8 by default, or custom DATABASE_URL e.g. PostgreSQL)
    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = int(os.getenv('DB_PORT', 3306))
    DB_USER = os.getenv('DB_USER', 'root')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_NAME = os.getenv('DB_NAME', 'task_manager_db')

    @classmethod
    def get_database_url(cls) -> str:
        explicit_url = os.getenv('DATABASE_URL', '').strip()
        if explicit_url:
            return explicit_url
        pwd_encoded = quote_plus(cls.DB_PASSWORD) if cls.DB_PASSWORD else ''
        auth = f"{cls.DB_USER}:{pwd_encoded}" if pwd_encoded else cls.DB_USER
        return f"mysql+pymysql://{auth}@{cls.DB_HOST}:{cls.DB_PORT}/{cls.DB_NAME}?charset=utf8mb4"

    # Optional LLM Providers (Graceful offline fallback if unset)
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
    GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite').strip()
    GROQ_API_KEY = os.getenv('GROQ_API_KEY', '').strip()

    # Telegram Bot Integration (Official Bot API)
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    TELEGRAM_MODE = os.getenv('TELEGRAM_MODE', 'polling').strip().lower()  # polling | webhook | off
    TELEGRAM_WEBHOOK_SECRET = os.getenv('TELEGRAM_WEBHOOK_SECRET', '').strip()
    TELEGRAM_BOT_USERNAME = os.getenv('TELEGRAM_BOT_USERNAME', '').strip().lstrip('@')

    # Frontend Paths
    FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, '..', 'frontend'))
    STATIC_DIR = os.path.join(FRONTEND_DIR, 'static')
