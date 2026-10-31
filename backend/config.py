import os

# Base directory
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load environment variables from .env with fallback if python-dotenv is not installed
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
    SECRET_KEY = os.getenv('SECRET_KEY', 'smart-task-manager-secret-key-2026')
    
    # MySQL Database Configuration
    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = int(os.getenv('DB_PORT', 3306))
    DB_USER = os.getenv('DB_USER', 'root')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')  # Set your MySQL root password if any
    DB_NAME = os.getenv('DB_NAME', 'task_manager_db')

    # Path to separate Frontend folders
    FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, '..', 'frontend'))
    TEMPLATE_DIR = os.path.join(FRONTEND_DIR, 'templates')
    STATIC_DIR = os.path.join(FRONTEND_DIR, 'static')
