import json
import re
from datetime import date, timedelta
from typing import Dict, List
import httpx
from config import Config


def _call_llm_json(prompt: str) -> str | None:
    """Calls Gemini or Groq if an API key is configured; returns raw text or None."""
    if Config.GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={Config.GEMINI_API_KEY}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3}
            }
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print(f"[AI] Gemini fallback triggered: {e}")

    if Config.GROQ_API_KEY:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization": f"Bearer {Config.GROQ_API_KEY}"}
            payload = {
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.3
            }
            with httpx.Client(timeout=15.0) as client:
                res = client.post(url, headers=headers, json=payload)
                if res.status_code == 200:
                    return res.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[AI] Groq fallback triggered: {e}")

    return None


def generate_task_breakdown(title: str, description: str = "", estimated_minutes: int = 60) -> Dict:
    """
    Breaks a large or intimidating task into 3-5 concrete, bite-sized subtasks.
    Uses LLM if configured, otherwise uses smart deterministic decomposition.
    """
    prompt = (
        f"Break down this task into 3 to 5 concise, actionable subtasks with estimated minutes.\n"
        f"Task Title: {title}\n"
        f"Details: {description}\n"
        f"Total target minutes: {estimated_minutes}\n"
        f"Return strict JSON: {{\"subtasks\": [{{\"title\": \"...\", \"estimated_minutes\": 15}}]}}"
    )
    raw = _call_llm_json(prompt)
    if raw:
        try:
            parsed = json.loads(raw)
            subs = parsed.get("subtasks", [])
            if isinstance(subs, list) and len(subs) > 0:
                clean = [
                    {
                        "title": str(s.get("title", "Step")).strip()[:180],
                        "estimated_minutes": max(5, min(240, int(s.get("estimated_minutes", 15))))
                    }
                    for s in subs[:6]
                ]
                return {"subtasks": clean, "source": "llm"}
        except Exception:
            pass

    # Smart deterministic breakdown fallback
    per_step = max(10, min(45, estimated_minutes // 4 or 15))
    lower = title.lower()
    if any(k in lower for k in ["study", "exam", "notes", "ml", "revise", "read"]):
        steps = [
            f"Outline key concepts & syllabus for '{title[:40]}'",
            "Review core notes & highlight weak areas",
            "Solve 3-5 practice problems or examples",
            "Quick 10-min self-quiz & summary"
        ]
    elif any(k in lower for k in ["project", "build", "code", "app", "dbms", "api", "lab"]):
        steps = [
            f"Define requirements & setup workspace for '{title[:40]}'",
            "Implement core logic / primary deliverable",
            "Test edge cases & fix issues",
            "Final polish, cleanup & submission check"
        ]
    elif any(k in lower for k in ["slides", "presentation", "report", "doc", "write"]):
        steps = [
            "Draft section outline & key bullet points",
            "Write main content & add supporting visuals",
            "Review clarity, formatting & citations",
            "Final proofread & export"
        ]
    else:
        steps = [
            f"Gather materials & clarify first step for '{title[:40]}'",
            "Complete first 50% milestone",
            "Finish remaining work",
            "Review & mark complete"
        ]

    return {
        "subtasks": [{"title": s, "estimated_minutes": per_step} for s in steps],
        "source": "smart_heuristic"
    }


def parse_brain_dump(text: str) -> Dict:
    """
    Converts a messy multi-task brain dump into structured task proposals
    requiring user confirmation before saving.
    """
    today_str = date.today().isoformat()
    prompt = (
        f"Today is {today_str}. Extract individual actionable tasks from this brain dump.\n"
        f"Text: {text}\n"
        f"Return strict JSON: {{\"tasks\": [{{\"title\": \"...\", \"priority\": \"Low|Medium|High\", "
        f"\"due_date\": \"YYYY-MM-DD\", \"estimated_minutes\": 45, \"description\": \"\"}}]}}"
    )
    raw = _call_llm_json(prompt)
    if raw:
        try:
            parsed = json.loads(raw)
            tasks = parsed.get("tasks", [])
            if isinstance(tasks, list) and len(tasks) > 0:
                valid = []
                for t in tasks[:10]:
                    prio = t.get("priority", "Medium")
                    if prio not in ("Low", "Medium", "High"):
                        prio = "Medium"
                    d_str = t.get("due_date", today_str)
                    try:
                        date.fromisoformat(d_str)
                    except ValueError:
                        d_str = today_str
                    valid.append({
                        "title": str(t.get("title", "Untitled Task")).strip()[:150],
                        "priority": prio,
                        "due_date": d_str,
                        "estimated_minutes": max(10, min(480, int(t.get("estimated_minutes", 45)))),
                        "description": str(t.get("description", ""))[:300]
                    })
                return {"tasks": valid, "source": "llm"}
        except Exception:
            pass

    # Deterministic sentence/clause splitter fallback
    chunks = [c.strip() for c in re.split(r'[\n;]+|,\s*(?:and\s+)?|\band\b', text) if len(c.strip()) > 3]
    proposals = []
    for chunk in chunks[:8]:
        lower = chunk.lower()
        prio = "High" if any(w in lower for w in ["urgent", "asap", "important", "exam", "submit", "high"]) else (
            "Low" if any(w in lower for w in ["later", "maybe", "low", "optional"]) else "Medium"
        )
        d = date.today() + timedelta(days=1) if "tomorrow" in lower else date.today()
        mins = 45
        m_hr = re.search(r'(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b', lower)
        m_min = re.search(r'(\d+)\s*(?:minutes?|mins?|m)\b', lower)
        if m_hr:
            mins = max(10, min(480, int(round(float(m_hr.group(1)) * 60))))
        elif m_min:
            mins = max(10, min(480, int(m_min.group(1))))

        clean_title = re.sub(r'^(?:i\s+need\s+to|need\s+to|have\s+to|must|should)\s+', '', chunk, flags=re.IGNORECASE).strip()
        proposals.append({
            "title": clean_title[:150].capitalize(),
            "priority": prio,
            "due_date": d.isoformat(),
            "estimated_minutes": mins,
            "description": "Extracted from Brain Dump"
        })

    return {"tasks": proposals, "source": "smart_heuristic"}


def analyze_task_instructions(title: str, instructions: str) -> Dict:
    """
    Analyzes free-text task instructions/notes to extract:
      - suggested_priority (High/Medium/Low)
      - suggested_minutes (effort estimate)
      - suggested_category (Study/Work/Personal/Urgent or None)
      - action_steps (list of subtasks for further processing)
      - summary (concise 1-line insight)
    """
    prompt = (
        f"Analyze these task instructions and extract structured planning metadata.\n"
        f"Task Title: {title}\n"
        f"Instructions: {instructions}\n"
        f"Return strict JSON: {{\"suggested_priority\": \"Low|Medium|High\", \"suggested_minutes\": 60, "
        f"\"suggested_category\": \"Study|Work|Personal|Urgent|null\", "
        f"\"summary\": \"...\", \"action_steps\": [{{\"title\": \"...\", \"estimated_minutes\": 15}}]}}"
    )
    raw = _call_llm_json(prompt)
    if raw:
        try:
            parsed = json.loads(raw)
            prio = parsed.get("suggested_priority", "Medium")
            if prio not in ("Low", "Medium", "High"):
                prio = "Medium"
            mins = max(10, min(480, int(parsed.get("suggested_minutes", 60))))
            steps = [
                {
                    "title": str(s.get("title", "Step")).strip()[:180],
                    "estimated_minutes": max(5, min(240, int(s.get("estimated_minutes", 15))))
                }
                for s in (parsed.get("action_steps") or [])[:6]
            ]
            return {
                "suggested_priority": prio,
                "suggested_minutes": mins,
                "suggested_category": parsed.get("suggested_category"),
                "summary": str(parsed.get("summary", "Instructions analyzed."))[:220],
                "action_steps": steps,
                "source": "llm"
            }
        except Exception:
            pass

    # Deterministic smart instruction analyzer fallback
    lower = f"{title} {instructions}".lower()
    prio = "High" if any(w in lower for w in ["urgent", "asap", "deadline", "exam", "submit", "critical", "important"]) else (
        "Low" if any(w in lower for w in ["optional", "whenever", "low", "later"]) else "Medium"
    )

    cat = None
    if any(w in lower for w in ["study", "exam", "assignment", "lab", "notes", "ml", "dbms", "lecture"]):
        cat = "Study"
    elif any(w in lower for w in ["client", "meeting", "slides", "report", "project", "deploy", "code"]):
        cat = "Work"
    elif any(w in lower for w in ["gym", "doctor", "buy", "groceries", "call", "home"]):
        cat = "Personal"

    mins = 45
    m_hr = re.search(r'(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b', lower)
    m_min = re.search(r'(\d+)\s*(?:minutes?|mins?|m)\b', lower)
    if m_hr:
        mins = max(10, min(480, int(round(float(m_hr.group(1)) * 60))))
    elif m_min:
        mins = max(10, min(480, int(m_min.group(1))))

    # Extract bullet/numbered/sentence steps
    lines = [re.sub(r'^[\-\*\d\.\)\s]+', '', ln).strip() for ln in re.split(r'[\n;]+|\.\s+', instructions) if len(ln.strip()) > 4]
    if not lines:
        lines = generate_task_breakdown(title or "Task", instructions, mins)["subtasks"]
        steps = lines
    else:
        per_step = max(10, min(60, mins // max(1, len(lines[:5]))))
        steps = [{"title": l[:180], "estimated_minutes": per_step} for l in lines[:5]]
        if not m_hr and not m_min:
            mins = sum(s["estimated_minutes"] for s in steps)

    summary = f"Detected {len(steps)} action step(s) · Suggested {prio} priority (~{mins}m)" + (f" · #{cat}" if cat else "")
    return {
        "suggested_priority": prio,
        "suggested_minutes": mins,
        "suggested_category": cat,
        "summary": summary,
        "action_steps": steps,
        "source": "smart_heuristic"
    }
