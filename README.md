# SmartDay 2.0 — Personal Productivity Intelligence Platform

A modern, full-stack personal productivity platform built with **FastAPI**, **SQLAlchemy (Relational SQL / MySQL 8)**, **Scikit-Learn ML**, and a **Light/Dark Tailwind SPA** with animated planner & idea-constellation visuals.

---

## 🌟 Key Features

1. **Unified `Tasks & Planner` Workspace:** Switch seamlessly between **List**, **Drag-and-Drop Kanban Board**, and **Day Plan** (auto-timeblocking timeline with 15m recharge breaks + capacity overflow tray).
2. **Smart Task Dialog + Instruction Analyzer:** Create tasks with **Title, Date, Time, Duration, Priority, Category, Schedule Type**, and paste **Instructions / Smart Notes** below to auto-extract priority, duration, and subtasks.
3. **3-3-3 Rule & Fixed Daily Tasks:** Maintain recurring daily tasks that reset cleanly every morning, support **adjustable daily minutes**, and link directly to an **automatic Pomodoro timer**.
4. **⚡ Natural Language Quick-Capture Omnibar:** Type `"Review ML notes tomorrow !High #Study ~45m"` and press Enter.
5. **🤖 Personal ML Engine (`scikit-learn`):**
   * **Duration Predictor (`Ridge`):** Learns from your logged Focus sessions to detect estimation bias.
   * **Delay-Risk Classifier (`LogisticRegression`):** Flags tasks with high slippage risk before they go overdue.
6. **📊 7D / 30D / 1Y Activity & Time Explorer (Insights):** Searchable, frequency-sorted dropdown to track total hours, consistency %, fixed-vs-task balance, and strongest weekdays.
7. **✨ AI Studio:** Brain-Dump multi-task extractor and Magic Task Breakdown (supports Gemini / Groq API keys with smart offline fallback).
8. **Timezone-Aware Dates:** Stores each user's IANA timezone (`zoneinfo`) so streaks and "Today" stay accurate even on UTC cloud servers.

---

## 📂 Project Structure

```text
smart-daily-task-manager/
│
├── backend/
│   ├── app.py                  # FastAPI entrypoint & /api/v1/... routes
│   ├── auth.py                 # Signed session cookies & password hashing
│   ├── config.py               # Environment & SQLAlchemy DB configuration
│   ├── database.py             # SQLAlchemy engine, auto-migration & seeding
│   ├── models.py               # Relational SQL models (User, Task, Subtask, DailyRoutine, etc.)
│   ├── schemas.py              # Pydantic v2 request/response schemas
│   ├── ml_engine.py            # Scikit-learn predictors, planner, analytics & 7D/30D/1Y tracker
│   ├── ai_assistant.py         # Hybrid LLM + deterministic instruction/brain-dump analyzer
│   ├── schema.sql              # MySQL 8 DDL reference
│   ├── requirements.txt        # Python dependencies
│   └── .env.example            # Environment template
│
├── frontend/
│   ├── index.html              # Modern Light/Dark Tailwind SPA
│   └── static/
│       ├── css/app.css         # Custom animations & studio styling
│       └── js/
│           ├── app.js          # SPA client connecting to /api/v1/...
│           └── creativity-bg.js # Animated idea-constellation background canvas
│
├── run.bat                     # 1-Click Windows launcher
├── USER_GUIDE.txt              # Step-by-step setup guide
└── README.md
```

---

## 🚀 Quick Start

1. **Configure MySQL in `backend/.env`** (copy from `backend/.env.example` if missing):
   ```env
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   DB_NAME=task_manager_db
   ```
2. **Install dependencies & run:**
   ```bash
   pip install -r backend/requirements.txt
   cd backend
   python -m uvicorn app:app --host 127.0.0.1 --port 5000 --reload
   ```
   *(Or simply double-click `run.bat` on Windows.)*
3. **Open in Browser:**
   * **App:** `http://127.0.0.1:5000`
   * **FastAPI Docs:** `http://127.0.0.1:5000/docs`
