import pymysql
import pymysql.cursors
from config import Config

def get_connection(include_db=True):
    """Establishes and returns a PyMySQL connection with dictionary cursor."""
    kwargs = {
        'host': Config.DB_HOST,
        'port': Config.DB_PORT,
        'user': Config.DB_USER,
        'password': Config.DB_PASSWORD,
        'cursorclass': pymysql.cursors.DictCursor,
        'autocommit': True
    }
    if include_db:
        kwargs['database'] = Config.DB_NAME
    return pymysql.connect(**kwargs)

def init_db():
    """Initializes the MySQL database and creates tables if they do not exist."""
    try:
        # First connect without database to ensure DB exists
        conn = get_connection(include_db=False)
        with conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
        conn.close()

        # Connect with database and create tables
        conn = get_connection(include_db=True)
        with conn.cursor() as cursor:
            # 1. Users Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(50) NOT NULL UNIQUE,
                    email VARCHAR(100) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    streak_count INT NOT NULL DEFAULT 0,
                    last_active_date DATE NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

            # 2. Categories Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS categories (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    name VARCHAR(50) NOT NULL,
                    color_code VARCHAR(7) DEFAULT '#0d6efd',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

            # 3. Tasks Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    category_id INT NULL,
                    title VARCHAR(150) NOT NULL,
                    description TEXT NULL,
                    priority ENUM('Low', 'Medium', 'High') NOT NULL DEFAULT 'Medium',
                    due_date DATE NOT NULL,
                    estimated_hours DECIMAL(3,1) NOT NULL DEFAULT 1.0,
                    status ENUM('Pending', 'In Progress', 'Completed', 'Overdue') NOT NULL DEFAULT 'Pending',
                    completed_at DATETIME NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
                    INDEX idx_user_status (user_id, status),
                    INDEX idx_user_due_date (user_id, due_date)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)
        conn.close()
        print("Database initialized successfully.")
        return True
    except Exception as e:
        print(f"Database initialization warning/error: {e}")
        return False

def seed_default_categories(user_id):
    """Creates standard default categories for a newly registered user."""
    default_categories = [
        ("Work", "#0d6efd"),      # Blue
        ("Study", "#6f42c1"),     # Purple
        ("Personal", "#198754"),  # Green
        ("Urgent", "#dc3545")     # Red
    ]
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            for name, color in default_categories:
                cursor.execute(
                    "INSERT INTO categories (user_id, name, color_code) VALUES (%s, %s, %s)",
                    (user_id, name, color)
                )
        conn.close()
    except Exception as e:
        print(f"Error seeding categories: {e}")
