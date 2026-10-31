# Smart Daily Task Management System (SmartDay)

A full-stack, intelligent daily planning and productivity assistant built with **Python Flask**, **MySQL**, **Bootstrap 5**, and **JavaScript**.

---

## 🌟 Key Features

1. **User Authentication & Isolation:** Secure signup and login with salted password hashing (`werkzeug.security`).
2. **⚡ Natural Language Quick-Capture Omnibar:** Type tasks naturally like `"Submit project report tomorrow !High #Study ~2h"` and hit Enter to auto-extract priority, duration, category, and dates!
3. **📊 Interactive Kanban Board with Drag & Drop:** Buttery smooth `SortableJS` board to drag cards between `To Do`, `In Progress`, and `Completed` with live AJAX state updates.
4. **🎯 Pomodoro "Flow State" Focus Mode:** Built-in deep work timer (25m / 50m / 5m break) with synthesized audio chimes and celebratory confetti when you crush a task.
5. **🔥 Smart "Next Task" Recommendation:** A pure Python heuristic scoring algorithm that eliminates decision paralysis by calculating urgency, priority, and effort to tell you the single best task to work on next.
6. **⏱️ Daily Workload & Burnout Capacity Gauge:** Tracks total scheduled hours for today against a healthy 8-hour workday and warns you if you are overscheduled.
7. **🔥 Productivity Streak Counter:** Duolingo-style streak counter that increments when you complete tasks on time each day.
8. **Due-Date Auto-Audit:** Automatically checks deadlines upon dashboard load and marks overdue tasks in red.
9. **One-Click End-of-Day Carry Over:** Reschedule overdue or unfinished tasks to today with one click.
10. **Completed Tasks Archive:** Dedicated archive with timestamp tracking and one-click task restoration.
11. **Visual Analytics & Reports:** Interactive charts powered by **Chart.js** (Status doughnut, Priority bar chart, Category allocation).

---

## 📂 Project Structure

```text
smart-daily-task-manager/
│
├── backend/
│   ├── app.py                  # Flask entrypoint & routing logic
│   ├── config.py               # Database and separate frontend path linking
│   ├── database.py             # MySQL connector & auto-table creator
│   ├── logic.py                # Smart scoring engine, workload gauge & streak tracker
│   ├── requirements.txt        # Backend dependencies
│   ├── schema.sql              # MySQL DDL schema
│   ├── .env.example            # Environment template for database credentials
│   └── .env                    # Local secrets (Ignored in Git)
│
├── frontend/
│   ├── templates/              # Bootstrap 5 HTML templates
│   │   ├── base.html           # Navbar with streak pill, modals, alerts
│   │   ├── login.html          # Authentication login card
│   │   ├── register.html       # User registration card
│   │   ├── dashboard.html      # KPI cards, Hero Next Task, Workload gauge, task table
│   │   ├── completed.html      # Completed tasks archive & restore actions
│   │   └── reports.html        # Interactive Chart.js analytics dashboard
│   └── static/
│       ├── css/
│       │   └── style.css       # Clean, modern SaaS stylesheet
│       └── js/
│           ├── main.js         # Dynamic modal population, alert dismissal
│           └── reports.js      # Chart.js visualizations (Doughnut, Bar, Polar)
│
├── .gitignore                  # Prevents secrets, cache & virtual env from leaking
├── README.md                   # Setup guide
└── Smart_Daily_Task_Manager_Project_Documentation.docx  # Project Documentation file
```

---

## 🚀 Quick Setup Guide (For You or Your Friend)

### 1. Set Up the Environment
You can use Conda or standard Python venv:

**Using Conda:**
```bash
conda create -n planner_env python=3.10 -y
conda activate planner_env
pip install -r backend/requirements.txt
```

**Or Using standard Python venv:**
```bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Mac/Linux:
source venv/bin/activate
pip install -r backend/requirements.txt
```

### 2. Configure Database Credentials
1. In the `backend/` folder, make sure a `.env` file exists (you can copy `.env.example` to `.env` if not present).
2. Enter your MySQL password:
   ```env
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   DB_NAME=task_manager_db
   ```
   *(If your MySQL root user has no password, leave `DB_PASSWORD=` blank).*

### 3. Start the Application
Run the backend server:

```bash
cd backend
python app.py
```

> **Automatic DB Setup:** You do **not** need to manually run SQL files! `database.py` will automatically create the `task_manager_db` database and all required tables upon starting.

### 4. Open in Browser
Visit **[http://127.0.0.1:5000](http://127.0.0.1:5000)**:
1. Click **Register** to create an account.
2. Default categories (*Work*, *Study*, *Personal*, *Urgent*) are automatically created.
3. Start adding tasks and exploring the smart features!
