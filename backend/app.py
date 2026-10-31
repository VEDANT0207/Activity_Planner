import os
from datetime import date, datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config
from database import get_connection, init_db, seed_default_categories
from logic import (
    check_and_update_overdue,
    get_recommended_next_task,
    get_workload_summary,
    update_user_streak_on_complete,
    get_task_statistics,
    parse_natural_language_task
)

app = Flask(
    __name__,
    template_folder=Config.TEMPLATE_DIR,
    static_folder=Config.STATIC_DIR
)
app.config.from_object(Config)

# -------------------------------------------------------------
# AUTH DECORATOR
# -------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Context processor for navbar metrics (e.g. streak)
@app.context_processor
def inject_user():
    if 'user_id' in session:
        try:
            conn = get_connection()
            with conn.cursor() as cursor:
                cursor.execute("SELECT username, streak_count FROM users WHERE id = %s", (session['user_id'],))
                user = cursor.fetchone()
            conn.close()
            return {'current_user': user}
        except Exception:
            return {'current_user': None}
    return {'current_user': None}

# -------------------------------------------------------------
# AUTH ROUTES
# -------------------------------------------------------------
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash("All fields are required.", "danger")
            return render_template('register.html')

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template('register.html')

        try:
            conn = get_connection()
            with conn.cursor() as cursor:
                # Check duplicate username or email
                cursor.execute("SELECT id FROM users WHERE username = %s OR email = %s", (username, email))
                if cursor.fetchone():
                    flash("Username or email already exists.", "danger")
                    conn.close()
                    return render_template('register.html')

                pwd_hash = generate_password_hash(password)
                cursor.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                    (username, email, pwd_hash)
                )
                cursor.execute("SELECT LAST_INSERT_ID() AS id")
                user_id = cursor.fetchone()['id']

            conn.close()

            # Seed default categories for new user
            seed_default_categories(user_id)

            flash("Registration successful! Please log in.", "success")
            return redirect(url_for('login'))
        except Exception as e:
            flash(f"Error registering user: {e}", "danger")
            return render_template('register.html')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username_or_email = request.form.get('username_or_email', '').strip()
        password = request.form.get('password', '')

        if not username_or_email or not password:
            flash("Please enter both username/email and password.", "danger")
            return render_template('login.html')

        try:
            conn = get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM users WHERE username = %s OR email = %s",
                    (username_or_email, username_or_email.lower())
                )
                user = cursor.fetchone()
            conn.close()

            if user and check_password_hash(user['password_hash'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                flash(f"Welcome back, {user['username']}!", "success")
                return redirect(url_for('dashboard'))
            else:
                flash("Invalid credentials. Please try again.", "danger")
        except Exception as e:
            flash(f"Login error: {e}", "danger")

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for('login'))

# -------------------------------------------------------------
# DASHBOARD ROUTE
# -------------------------------------------------------------
@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']

    # Auto-update overdue tasks on load
    check_and_update_overdue(user_id)

    # 1. Fetch Smart Components
    recommended_task = get_recommended_next_task(user_id)
    workload = get_workload_summary(user_id)

    # 2. Filter logic for task list
    filter_type = request.args.get('filter', 'all')
    category_filter = request.args.get('category', '')
    today_str = date.today().strftime('%Y-%m-%d')

    query = """
        SELECT t.*, c.name AS category_name, c.color_code AS category_color
        FROM tasks t
        LEFT JOIN categories c ON t.category_id = c.id
        WHERE t.user_id = %s AND t.status != 'Completed'
    """
    params = [user_id]

    if filter_type == 'today':
        query += " AND t.due_date = %s"
        params.append(today_str)
    elif filter_type == 'overdue':
        query += " AND (t.status = 'Overdue' OR t.due_date < %s)"
        params.append(today_str)
    elif filter_type == 'high':
        query += " AND t.priority = 'High'"

    if category_filter:
        query += " AND t.category_id = %s"
        params.append(category_filter)

    query += " ORDER BY FIELD(t.status, 'Overdue', 'In Progress', 'Pending'), t.due_date ASC"

    conn = get_connection()
    with conn.cursor() as cursor:
        cursor.execute(query, tuple(params))
        active_tasks = cursor.fetchall()

        # Fetch categories for modals and filters
        cursor.execute("SELECT * FROM categories WHERE user_id = %s ORDER BY name ASC", (user_id,))
        categories = cursor.fetchall()

        # Fetch recent completed tasks for Kanban board
        cursor.execute("""
            SELECT t.*, c.name AS category_name, c.color_code AS category_color
            FROM tasks t
            LEFT JOIN categories c ON t.category_id = c.id
            WHERE t.user_id = %s AND t.status = 'Completed'
            ORDER BY t.completed_at DESC
            LIMIT 15
        """, (user_id,))
        recent_completed = cursor.fetchall()

        # Summary KPIs
        cursor.execute("""
            SELECT 
                COUNT(*) AS total_active,
                SUM(CASE WHEN due_date = %s AND status != 'Completed' THEN 1 ELSE 0 END) AS due_today,
                SUM(CASE WHEN status = 'Overdue' THEN 1 ELSE 0 END) AS overdue_count
            FROM tasks 
            WHERE user_id = %s AND status != 'Completed'
        """, (today_str, user_id))
        kpi = cursor.fetchone()
    conn.close()

    total_active = kpi['total_active'] if kpi and kpi['total_active'] else 0
    due_today = kpi['due_today'] if kpi and kpi['due_today'] else 0
    overdue_count = kpi['overdue_count'] if kpi and kpi['overdue_count'] else 0

    return render_template(
        'dashboard.html',
        tasks=active_tasks,
        completed_tasks=recent_completed,
        categories=categories,
        recommended_task=recommended_task,
        workload=workload,
        total_active=total_active,
        due_today=due_today,
        overdue_count=overdue_count,
        current_filter=filter_type,
        current_category=category_filter,
        today=today_str
    )

# -------------------------------------------------------------
# TASK CRUD ROUTES
# -------------------------------------------------------------
@app.route('/tasks/add', methods=['POST'])
@login_required
def add_task():
    user_id = session['user_id']
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    priority = request.form.get('priority', 'Medium')
    due_date = request.form.get('due_date', '')
    category_id = request.form.get('category_id') or None
    estimated_hours = request.form.get('estimated_hours', '1.0')

    if not title or not due_date:
        flash("Title and Due Date are mandatory.", "danger")
        return redirect(url_for('dashboard'))

    try:
        est_float = max(0.2, min(24.0, float(estimated_hours)))
    except ValueError:
        est_float = 1.0

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO tasks (user_id, category_id, title, description, priority, due_date, estimated_hours, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
            """, (user_id, category_id, title, description, priority, due_date, est_float))
        conn.close()
        flash("Task added successfully!", "success")
    except Exception as e:
        flash(f"Error adding task: {e}", "danger")

    return redirect(url_for('dashboard'))

@app.route('/tasks/quick-add', methods=['POST'])
@login_required
def quick_add_task():
    user_id = session['user_id']
    raw_text = request.form.get('quick_text') or ''
    if not raw_text and request.is_json:
        data = request.get_json() or {}
        raw_text = data.get('quick_text', '')

    raw_text = raw_text.strip()
    if not raw_text:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
            return jsonify({'success': False, 'message': 'Please enter a task description.'}), 400
        flash("Please enter a task description.", "warning")
        return redirect(url_for('dashboard'))

    parsed = parse_natural_language_task(raw_text, user_id)
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO tasks (user_id, category_id, title, description, priority, due_date, estimated_hours, status)
                VALUES (%s, %s, %s, '', %s, %s, %s, 'Pending')
            """, (user_id, parsed['category_id'], parsed['title'], parsed['priority'], parsed['due_date'], parsed['estimated_hours']))
            cursor.execute("SELECT LAST_INSERT_ID() AS id")
            new_id = cursor.fetchone()['id']
        conn.close()

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
            return jsonify({'success': True, 'task_id': new_id, 'parsed': parsed})

        flash(f"⚡ Added: '{parsed['title']}' ({parsed['priority']} Priority, due {parsed['due_date']})", "success")
    except Exception as e:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
            return jsonify({'success': False, 'message': str(e)}), 500
        flash(f"Error quick-adding task: {e}", "danger")

    return redirect(url_for('dashboard'))

@app.route('/tasks/edit/<int:task_id>', methods=['POST'])
@login_required
def edit_task(task_id):
    user_id = session['user_id']
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    priority = request.form.get('priority', 'Medium')
    due_date = request.form.get('due_date', '')
    category_id = request.form.get('category_id') or None
    status = request.form.get('status', 'Pending')
    estimated_hours = request.form.get('estimated_hours', '1.0')

    if not title or not due_date:
        flash("Title and Due Date are required.", "danger")
        return redirect(url_for('dashboard'))

    try:
        est_float = max(0.2, min(24.0, float(estimated_hours)))
    except ValueError:
        est_float = 1.0

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            completed_clause = ", completed_at = NOW()" if status == 'Completed' else ", completed_at = NULL"
            cursor.execute(f"""
                UPDATE tasks 
                SET title = %s, description = %s, priority = %s, due_date = %s, 
                    category_id = %s, status = %s, estimated_hours = %s {completed_clause}
                WHERE id = %s AND user_id = %s
            """, (title, description, priority, due_date, category_id, status, est_float, task_id, user_id))
        conn.close()

        if status == 'Completed':
            update_user_streak_on_complete(user_id)

        flash("Task updated successfully!", "success")
    except Exception as e:
        flash(f"Error updating task: {e}", "danger")

    return redirect(url_for('dashboard'))

@app.route('/tasks/delete/<int:task_id>', methods=['POST'])
@login_required
def delete_task(task_id):
    user_id = session['user_id']
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM tasks WHERE id = %s AND user_id = %s", (task_id, user_id))
        conn.close()
        flash("Task deleted.", "info")
    except Exception as e:
        flash(f"Error deleting task: {e}", "danger")
    return redirect(request.referrer or url_for('dashboard'))

@app.route('/tasks/complete/<int:task_id>', methods=['POST'])
@login_required
def complete_task(task_id):
    user_id = session['user_id']
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE tasks 
                SET status = 'Completed', completed_at = NOW() 
                WHERE id = %s AND user_id = %s
            """, (task_id, user_id))
        conn.close()
        update_user_streak_on_complete(user_id)
        flash("Task marked as completed! 🎉 Keep the momentum going!", "success")
    except Exception as e:
        flash(f"Error completing task: {e}", "danger")
    return redirect(request.referrer or url_for('dashboard'))

@app.route('/api/tasks/<int:task_id>/update-status', methods=['POST'])
@login_required
def api_update_task_status(task_id):
    user_id = session['user_id']
    data = request.get_json() or {}
    new_status = data.get('status')

    valid_statuses = ('Pending', 'In Progress', 'Completed', 'Overdue')
    if new_status not in valid_statuses:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            if new_status == 'Completed':
                cursor.execute("""
                    UPDATE tasks 
                    SET status = 'Completed', completed_at = NOW() 
                    WHERE id = %s AND user_id = %s
                """, (task_id, user_id))
            else:
                cursor.execute("""
                    UPDATE tasks 
                    SET status = %s, completed_at = NULL 
                    WHERE id = %s AND user_id = %s
                """, (new_status, task_id, user_id))
        conn.close()

        streak_count = 0
        if new_status == 'Completed':
            update_user_streak_on_complete(user_id)
            conn = get_connection()
            with conn.cursor() as cursor:
                cursor.execute("SELECT streak_count FROM users WHERE id = %s", (user_id,))
                u = cursor.fetchone()
                streak_count = u['streak_count'] if u else 0
            conn.close()

        return jsonify({
            'success': True,
            'task_id': task_id,
            'new_status': new_status,
            'streak_count': streak_count
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/tasks/carry-over/<int:task_id>', methods=['POST'])
@login_required
def carry_over_task(task_id):
    user_id = session['user_id']
    today_str = date.today().strftime('%Y-%m-%d')
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE tasks 
                SET due_date = %s, status = 'Pending' 
                WHERE id = %s AND user_id = %s
            """, (today_str, task_id, user_id))
        conn.close()
        flash("Task rescheduled for today!", "success")
    except Exception as e:
        flash(f"Error rolling over task: {e}", "danger")
    return redirect(url_for('dashboard'))

@app.route('/tasks/restore/<int:task_id>', methods=['POST'])
@login_required
def restore_task(task_id):
    user_id = session['user_id']
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE tasks 
                SET status = 'Pending', completed_at = NULL 
                WHERE id = %s AND user_id = %s
            """, (task_id, user_id))
        conn.close()
        flash("Task restored to active list.", "info")
    except Exception as e:
        flash(f"Error restoring task: {e}", "danger")
    return redirect(url_for('completed_tasks'))

# -------------------------------------------------------------
# COMPLETED TASKS ARCHIVE
# -------------------------------------------------------------
@app.route('/completed')
@login_required
def completed_tasks():
    user_id = session['user_id']
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT t.*, c.name AS category_name, c.color_code AS category_color
                FROM tasks t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s AND t.status = 'Completed'
                ORDER BY t.completed_at DESC
            """, (user_id,))
            completed = cursor.fetchall()
        conn.close()
    except Exception as e:
        completed = []
        flash(f"Error loading completed tasks: {e}", "danger")

    return render_template('completed.html', tasks=completed)

# -------------------------------------------------------------
# CATEGORIES MANAGEMENT
# -------------------------------------------------------------
@app.route('/categories/add', methods=['POST'])
@login_required
def add_category():
    user_id = session['user_id']
    name = request.form.get('name', '').strip()
    color_code = request.form.get('color_code', '#0d6efd')

    if not name:
        flash("Category name cannot be empty.", "danger")
        return redirect(url_for('dashboard'))

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO categories (user_id, name, color_code) VALUES (%s, %s, %s)",
                (user_id, name, color_code)
            )
        conn.close()
        flash(f"Category '{name}' created!", "success")
    except Exception as e:
        flash(f"Error adding category: {e}", "danger")

    return redirect(url_for('dashboard'))

# -------------------------------------------------------------
# REPORTS & ANALYTICS
# -------------------------------------------------------------
@app.route('/reports')
@login_required
def reports():
    user_id = session['user_id']
    check_and_update_overdue(user_id)
    stats = get_task_statistics(user_id)
    return render_template('reports.html', stats=stats)

@app.route('/api/reports-data')
@login_required
def api_reports_data():
    user_id = session['user_id']
    stats = get_task_statistics(user_id)
    return jsonify(stats)

# -------------------------------------------------------------
# APPLICATION ENTRYPOINT
# -------------------------------------------------------------
if __name__ == '__main__':
    # Automatically initialize MySQL database & schema on start
    init_db()
    print("Starting Smart Daily Task Management System at http://127.0.0.1:5000 ...")
    app.run(debug=True, port=5000)
