import base64
import json
import re
from datetime import date, timedelta
from typing import Dict, List, Optional
import httpx
from config import Config


def _call_llm_json(prompt: str) -> str | None:
    """Calls Gemini or Groq if an API key is configured; returns raw text or None."""
    if Config.GEMINI_API_KEY:
        models_to_try = []
        for m in [getattr(Config, "GEMINI_MODEL", "gemini-3.5-flash-lite"), "gemini-3.5-flash-lite", "gemini-flash-latest"]:
            if m and m not in models_to_try:
                models_to_try.append(m)
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3}
        }
        headers = {"x-goog-api-key": Config.GEMINI_API_KEY}
        for model_name in models_to_try:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                with httpx.Client(timeout=15.0) as client:
                    res = client.post(url, headers=headers, json=payload)
                    if res.status_code == 200:
                        data = res.json()
                        return data["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:
                print(f"[AI] Gemini ({model_name}) fallback triggered: {e}")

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


def _call_gemini_multimodal_json(prompt: str, b64_data: str, mime_type: str) -> Optional[str]:
    if not Config.GEMINI_API_KEY:
        return None
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={Config.GEMINI_API_KEY}"
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime_type, "data": b64_data}}
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}
        }
        with httpx.Client(timeout=30.0) as client:
            res = client.post(url, json=payload)
            if res.status_code == 200:
                return res.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        print(f"[AI] Multimodal Gemini error: {e}")
    return None


def _normalize_timetable_items(items: List[Dict]) -> List[Dict]:
    valid = []
    for item in items:
        try:
            dow = int(item.get("day_of_week", 0))
            if not (0 <= dow <= 6):
                continue
            st = str(item.get("start_time", "09:00")).strip()[:5]
            et = str(item.get("end_time", "10:00")).strip()[:5]
            if not re.match(r"^\d{2}:\d{2}$", st) or not re.match(r"^\d{2}:\d{2}$", et):
                continue
            ctype = str(item.get("commitment_type", "campus")).lower()
            if ctype not in ("campus", "exercise", "meal", "other"):
                ctype = "campus"
            valid.append({
                "day_of_week": dow,
                "title": str(item.get("title", "Class")).strip()[:140],
                "start_time": st,
                "end_time": et,
                "commitment_type": ctype
            })
        except Exception:
            continue
    return valid


def parse_timetable_input(
    raw_text: Optional[str] = None,
    b64_data: Optional[str] = None,
    mime_type: Optional[str] = None
) -> Dict:
    """
    Extracts weekly commitments from:
      - PDF / Photo (via Gemini 2.0 Flash Multimodal)
      - Plain text / CSV (via LLM or deterministic parser)
    """
    prompt = (
        "Extract the weekly schedule/timetable into strict JSON.\n"
        "day_of_week: 0=Monday, 1=Tuesday, 2=Wednesday, 3=Thursday, 4=Friday, 5=Saturday, 6=Sunday.\n"
        "commitment_type: 'campus' for classes/college/labs/office, 'exercise' for gym/sports, 'meal' for meals, 'other' otherwise.\n"
        "Times must be 24-hour HH:MM.\n"
        "Return strict JSON: {\"commitments\": [{\"day_of_week\": 0, \"title\": \"...\", \"start_time\": \"10:00\", \"end_time\": \"11:00\", \"commitment_type\": \"campus\"}]}"
    )

    if b64_data and mime_type:
        # Strip data URL prefix if present
        if "," in b64_data:
            b64_data = b64_data.split(",", 1)[1]

        # If it's a text/csv file uploaded as base64, decode and parse as text
        if mime_type.startswith("text/") or mime_type in ("application/csv", "application/vnd.ms-excel"):
            try:
                raw_text = base64.b64decode(b64_data).decode("utf-8", errors="ignore")
            except Exception:
                pass
        else:
            raw_json = _call_gemini_multimodal_json(prompt, b64_data, mime_type)
            if raw_json:
                try:
                    parsed = json.loads(raw_json)
                    items = _normalize_timetable_items(parsed.get("commitments", []))
                    return {"commitments": items, "source": "gemini_multimodal"}
                except Exception:
                    pass
            return {
                "commitments": [],
                "source": "needs_api_key",
                "message": "To extract timetables directly from PDF or Photo images, add GEMINI_API_KEY to backend/.env (or paste/upload CSV/text instead)."
            }

    if raw_text:
        llm_res = _call_llm_json(f"{prompt}\n\nSchedule Text:\n{raw_text}")
        if llm_res:
            try:
                parsed = json.loads(llm_res)
                items = _normalize_timetable_items(parsed.get("commitments", []))
                if items:
                    return {"commitments": items, "source": "llm"}
            except Exception:
                pass

        # Deterministic text/CSV timetable parser fallback
        day_map = {
            "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1,
            "wed": 2, "wednesday": 2, "thu": 3, "thur": 3, "thursday": 3,
            "fri": 4, "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6
        }
        extracted = []
        current_days = [0]
        for line in raw_text.splitlines():
            ln = line.strip()
            if not ln:
                continue
            lower = ln.lower()

            # Check for day range like Mon-Fri or single day
            if "mon-fri" in lower or "weekdays" in lower:
                current_days = [0, 1, 2, 3, 4]
            elif "daily" in lower or "everyday" in lower:
                current_days = [0, 1, 2, 3, 4, 5, 6]
            else:
                found_days = [idx for k, idx in day_map.items() if re.search(rf'\b{k}\b', lower)]
                if found_days:
                    current_days = list(dict.fromkeys(found_days))

            # Find time ranges like 10:00-11:00 or 10:00 to 16:00 or 10-11
            for m in re.finditer(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:-|to|–)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', lower):
                sh, sm, sap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
                eh, em, eap = int(m.group(4)), int(m.group(5) or 0), m.group(6)
                if sap == "pm" and sh < 12:
                    sh += 12
                if eap == "pm" and eh < 12:
                    eh += 12
                st = f"{sh:02d}:{sm:02d}"
                et = f"{eh:02d}:{em:02d}"
                # Title from surrounding text
                title_part = re.sub(r'\b(mon|monday|tue|tues|tuesday|wed|wednesday|thu|thur|thursday|fri|friday|sat|saturday|sun|sunday|mon-fri|weekdays|daily)\b', '', ln, flags=re.IGNORECASE)
                title_part = re.sub(r'\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*(?:-|to|–)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?', '', title_part, flags=re.IGNORECASE)
                title = re.sub(r'[:,\-\|]+', ' ', title_part).strip() or "Scheduled Class"
                ctype = "exercise" if any(w in lower for w in ("gym", "exercise", "workout", "run")) else (
                    "meal" if any(w in lower for w in ("lunch", "dinner", "breakfast")) else "campus"
                )
                for d_idx in current_days:
                    extracted.append({
                        "day_of_week": d_idx,
                        "title": title[:140],
                        "start_time": st,
                        "end_time": et,
                        "commitment_type": ctype
                    })

        return {"commitments": _normalize_timetable_items(extracted), "source": "smart_heuristic"}

    return {"commitments": [], "source": "empty"}
