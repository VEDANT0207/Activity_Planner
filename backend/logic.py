from datetime import date, datetime, timedelta
import re
from database import get_connection

def check_and_update_overdue(user_id):
    """Audits active tasks and sets past-due tasks to 'Overdue'."""
    today = date.today().strftime('%Y-%m-%d')
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE tasks 
                SET status = 'Overdue' 
                WHERE user_id = %s 
                  AND due_date < %s 
                  AND status NOT IN ('Completed', 'Overdue')
            """, (user_id, today))
        conn.close()
    except Exception as e:
        print(f"Error checking overdue tasks: {e}")

def calculate_task_score(task):
    """
    Computes heuristic recommendation score for an active task.
    Score = (W_p * Priority) + (W_u * Urgency) - (W_d * Duration_Penalty)
    """
    # 1. Priority scoring
    p_weights = {'High': 10, 'Medium': 5, 'Low': 2}
    p_score = p_weights.get(task.get('priority'), 5)

    # 2. Urgency scoring based on deadline proximity
    today = date.today()
    due_date = task.get('due_date')
    if isinstance(due_date, str):
        due_date = datetime.strptime(due_date, '%Y-%m-%d').date()

    delta_days = (due_date - today).days

    if delta_days < 0 or task.get('status') == 'Overdue':
        urgency_score = 22
        urgency_badge = "Overdue"
        reason = "Immediate attention required: Task is past deadline!"
    elif delta_days == 0:
        urgency_score = 16
        urgency_badge = "Due Today"
        reason = "High urgency: Must be wrapped up today."
    elif delta_days == 1:
        urgency_score = 11
        urgency_badge = "Due Tomorrow"
        reason = "Approaching deadline: Great to tackle ahead of time."
    elif delta_days <= 3:
        urgency_score = 6
        urgency_badge = f"Due in {delta_days} days"
        reason = "Upcoming deadline."
    else:
        urgency_score = 2
        urgency_badge = f"Due on {due_date.strftime('%b %d')}"
        reason = "Longer-term task."

    # 3. Duration Penalty (encourages quick wins for short tasks)
    est_hours = float(task.get('estimated_hours', 1.0))
    duration_penalty = 1.2 * est_hours

    # Composite formula
    total_score = (1.0 * p_score) + (1.2 * urgency_score) - duration_penalty
    return {
        'score': round(total_score, 1),
        'urgency_badge': urgency_badge,
        'reason': reason
    }

def get_recommended_next_task(user_id):
    """Finds the highest-ranked incomplete task for the user."""
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT t.*, c.name AS category_name, c.color_code AS category_color
                FROM tasks t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s AND t.status IN ('Pending', 'In Progress', 'Overdue')
            """, (user_id,))
            tasks = cursor.fetchall()
        conn.close()

        if not tasks:
            return None

        scored_tasks = []
        for t in tasks:
            eval_res = calculate_task_score(t)
            t['recommendation_score'] = eval_res['score']
            t['urgency_badge'] = eval_res['urgency_badge']
            t['recommendation_reason'] = eval_res['reason']
            scored_tasks.append(t)

        scored_tasks.sort(key=lambda x: x['recommendation_score'], reverse=True)
        return scored_tasks[0]
    except Exception as e:
        print(f"Error getting recommended task: {e}")
        return None

def get_workload_summary(user_id):
    """Calculates total hours scheduled for today vs 8-hour daily limit."""
    today = date.today().strftime('%Y-%m-%d')
    max_daily_hours = 8.0

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT SUM(estimated_hours) AS total_hours, COUNT(id) AS task_count
                FROM tasks
                WHERE user_id = %s 
                  AND due_date = %s 
                  AND status != 'Completed'
            """, (user_id, today))
            res = cursor.fetchone()
        conn.close()

        total_hours = float(res['total_hours']) if res and res['total_hours'] else 0.0
        task_count = int(res['task_count']) if res and res['task_count'] else 0
        percentage = min(round((total_hours / max_daily_hours) * 100), 100)

        if total_hours > max_daily_hours:
            status_color = "danger"
            is_overloaded = True
            message = f"Overload Alert: You have planned {total_hours} hrs of work (exceeds 8 hrs). Consider rescheduling non-urgent tasks."
        elif total_hours >= 6.0:
            status_color = "warning"
            is_overloaded = False
            message = f"Busy day ahead: {total_hours} hrs planned ({task_count} tasks)."
        else:
            status_color = "success"
            is_overloaded = False
            message = f"Comfortable workload: {total_hours} hrs planned ({task_count} tasks)."

        return {
            'planned_hours': total_hours,
            'max_hours': max_daily_hours,
            'percentage': percentage,
            'is_overloaded': is_overloaded,
            'status_color': status_color,
            'message': message,
            'task_count': task_count
        }
    except Exception as e:
        print(f"Error computing workload summary: {e}")
        return {
            'planned_hours': 0.0,
            'max_hours': 8.0,
            'percentage': 0,
            'is_overloaded': False,
            'status_color': 'success',
            'message': 'No tasks scheduled for today.',
            'task_count': 0
        }

def update_user_streak_on_complete(user_id):
    """Updates daily productivity streak when a task is completed on time."""
    today = date.today()
    yesterday = today - timedelta(days=1)

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT streak_count, last_active_date FROM users WHERE id = %s", (user_id,))
            user = cursor.fetchone()
            if not user:
                conn.close()
                return

            current_streak = user['streak_count']
            last_active = user['last_active_date']

            if last_active == today:
                # Already active today, streak is maintained
                new_streak = current_streak
            elif last_active == yesterday:
                # Consecutive day progress!
                new_streak = current_streak + 1
            else:
                # Streak reset or initial streak
                new_streak = 1

            cursor.execute("""
                UPDATE users 
                SET streak_count = %s, last_active_date = %s 
                WHERE id = %s
            """, (new_streak, today.strftime('%Y-%m-%d'), user_id))
        conn.close()
    except Exception as e:
        print(f"Error updating streak: {e}")

def get_task_statistics(user_id):
    """Computes detailed metrics and chart datasets for the Reports module."""
    stats = {
        'total': 0,
        'completed': 0,
        'pending': 0,
        'in_progress': 0,
        'overdue': 0,
        'completion_rate': 0.0,
        'priority_counts': {'High': 0, 'Medium': 0, 'Low': 0},
        'status_counts': {'Completed': 0, 'In Progress': 0, 'Pending': 0, 'Overdue': 0},
        'category_breakdown': []
    }

    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            # 1. Total & Status counts
            cursor.execute("""
                SELECT status, COUNT(*) AS cnt 
                FROM tasks 
                WHERE user_id = %s 
                GROUP BY status
            """, (user_id,))
            status_rows = cursor.fetchall()
            for r in status_rows:
                s = r['status']
                c = r['cnt']
                stats['total'] += c
                if s in stats['status_counts']:
                    stats['status_counts'][s] = c
                if s == 'Completed':
                    stats['completed'] = c
                elif s == 'Pending':
                    stats['pending'] = c
                elif s == 'In Progress':
                    stats['in_progress'] = c
                elif s == 'Overdue':
                    stats['overdue'] = c

            if stats['total'] > 0:
                stats['completion_rate'] = round((stats['completed'] / stats['total']) * 100, 1)

            # 2. Priority breakdown
            cursor.execute("""
                SELECT priority, COUNT(*) AS cnt 
                FROM tasks 
                WHERE user_id = %s 
                GROUP BY priority
            """, (user_id,))
            for r in cursor.fetchall():
                p = r['priority']
                if p in stats['priority_counts']:
                    stats['priority_counts'][p] = r['cnt']

            # 3. Category breakdown
            cursor.execute("""
                SELECT COALESCE(c.name, 'Uncategorized') AS category_name, 
                       COALESCE(c.color_code, '#6c757d') AS color_code, 
                       COUNT(t.id) AS task_count
                FROM tasks t
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = %s
                GROUP BY category_name, color_code
            """, (user_id,))
            stats['category_breakdown'] = cursor.fetchall()

        conn.close()
    except Exception as e:
        print(f"Error calculating stats: {e}")

    return stats

def parse_natural_language_task(raw_text, user_id):
    """
    Parses a natural language quick-add string into task attributes.
    Supports:
      - Priority: !high, !urgent, !medium, !med, !low
      - Effort/Duration: ~1.5h, ~2h, ~0.5
      - Category: #Study, #Work, #Fitness, etc.
      - Due Date: today, tomorrow, monday..sunday, in X days, YYYY-MM-DD
    """
    cleaned = raw_text.strip()
    priority = 'Medium'
    estimated_hours = 1.0
    due_date = date.today()
    category_id = None
    category_name = None

    # 1. Parse Priority: !high, !urgent, !medium, !med, !low
    prio_match = re.search(r'!(high|urgent|medium|med|low)\b', cleaned, re.IGNORECASE)
    if prio_match:
        p_val = prio_match.group(1).lower()
        if p_val in ('high', 'urgent'):
            priority = 'High'
        elif p_val in ('medium', 'med'):
            priority = 'Medium'
        elif p_val == 'low':
            priority = 'Low'
        cleaned = cleaned[:prio_match.start()] + cleaned[prio_match.end():]

    # 2. Parse Duration/Effort: ~2h, ~1.5, ~0.5h
    dur_match = re.search(r'~(\d+(?:\.\d+)?)\s*h?\b', cleaned, re.IGNORECASE)
    if dur_match:
        try:
            val = float(dur_match.group(1))
            estimated_hours = max(0.2, min(24.0, val))
        except ValueError:
            estimated_hours = 1.0
        cleaned = cleaned[:dur_match.start()] + cleaned[dur_match.end():]

    # 3. Parse Category: #Work, #Study, #Personal
    cat_match = re.search(r'#([a-zA-Z0-9_\-]+)', cleaned)
    if cat_match:
        raw_cat_name = cat_match.group(1).strip()
        cleaned = cleaned[:cat_match.start()] + cleaned[cat_match.end():]
        try:
            conn = get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id, name FROM categories WHERE user_id = %s AND LOWER(name) = %s",
                    (user_id, raw_cat_name.lower())
                )
                existing = cursor.fetchone()
                if existing:
                    category_id = existing['id']
                    category_name = existing['name']
                else:
                    # Auto-create the category for frictionless UX
                    default_colors = ['#0d6efd', '#6f42c1', '#198754', '#dc3545', '#fd7e14', '#20c997']
                    chosen_color = default_colors[len(raw_cat_name) % len(default_colors)]
                    cursor.execute(
                        "INSERT INTO categories (user_id, name, color_code) VALUES (%s, %s, %s)",
                        (user_id, raw_cat_name.capitalize(), chosen_color)
                    )
                    cursor.execute("SELECT LAST_INSERT_ID() AS id")
                    category_id = cursor.fetchone()['id']
                    category_name = raw_cat_name.capitalize()
            conn.close()
        except Exception as e:
            print(f"Error handling quick-add category: {e}")

    # 4. Parse Due Date
    # Today
    if re.search(r'\b(?:(?:on|by|at|due)\s+)?today\b', cleaned, re.IGNORECASE):
        due_date = date.today()
        cleaned = re.sub(r'\b(?:(?:on|by|at|due)\s+)?today\b', '', cleaned, flags=re.IGNORECASE)
    # Tomorrow
    elif re.search(r'\b(?:(?:on|by|at|due)\s+)?tomorrow\b', cleaned, re.IGNORECASE):
        due_date = date.today() + timedelta(days=1)
        cleaned = re.sub(r'\b(?:(?:on|by|at|due)\s+)?tomorrow\b', '', cleaned, flags=re.IGNORECASE)
    # In X days
    elif re.search(r'\b(?:(?:in|within)\s+)?(\d+)\s+days?\b', cleaned, re.IGNORECASE):
        m = re.search(r'\b(?:(?:in|within)\s+)?(\d+)\s+days?\b', cleaned, re.IGNORECASE)
        days_ahead = int(m.group(1))
        due_date = date.today() + timedelta(days=days_ahead)
        cleaned = cleaned[:m.start()] + cleaned[m.end():]
    # Day names: monday, tuesday, etc.
    else:
        weekdays = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
        day_match = re.search(r'\b(?:(?:on|by|at|due)\s+)?(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b', cleaned, re.IGNORECASE)
        if day_match:
            target_day = day_match.group(1).lower()
            target_idx = weekdays.index(target_day)
            current_idx = date.today().weekday()
            days_ahead = (target_idx - current_idx) % 7
            if days_ahead == 0:
                days_ahead = 7  # Next week's occurrence
            due_date = date.today() + timedelta(days=days_ahead)
            cleaned = cleaned[:day_match.start()] + cleaned[day_match.end():]
        else:
            # ISO format: YYYY-MM-DD
            iso_match = re.search(r'\b(?:(?:on|by|at|due)\s+)?(\d{4}-\d{2}-\d{2})\b', cleaned, re.IGNORECASE)
            if iso_match:
                try:
                    due_date = datetime.strptime(iso_match.group(1), '%Y-%m-%d').date()
                    cleaned = cleaned[:iso_match.start()] + cleaned[iso_match.end():]
                except ValueError:
                    pass

    # 5. Clean up title
    cleaned_title = re.sub(r'\s+', ' ', cleaned).strip(' ,.-')
    if not cleaned_title:
        cleaned_title = "Quick Task"

    return {
        'title': cleaned_title,
        'priority': priority,
        'due_date': due_date.strftime('%Y-%m-%d'),
        'estimated_hours': estimated_hours,
        'category_id': category_id,
        'category_name': category_name
    }

