import ast
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import requests

BASE_DIR = Path(__file__).resolve().parent
ACTIVITY_LOG = BASE_DIR / "mantis_activity.log"
KB_FILE = BASE_DIR / "mantis_knowledge_base.json"
SCREEN_HASH_FILE = BASE_DIR / "mantis_last_screen.json"


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data) -> None:
    try:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def _log_activity(event: str) -> None:
    try:
        line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {event}\n"
        with ACTIVITY_LOG.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def _ask_llm(system_msg: str, user_msg: str, max_tokens: int = 1400) -> str:
    try:
        import config
        groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
        if groq_key:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-20b",
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_msg[:12000]},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                },
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        pass
    return "LLM API unavailable right now; check GROQ_API_KEY or Ollama."


# ---------------------------------------------------------------------------
# 5. Advanced Coding Assistant
# ---------------------------------------------------------------------------
def analyze_python_code(file_or_path: str) -> str:
    p = Path(file_or_path.strip().strip("\"'"))
    if not p.exists():
        p = BASE_DIR / file_or_path.strip()
    if not p.exists() or not p.is_file():
        return f"Code file '{file_or_path}' not found."
    src = p.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return f"Syntax error in {p.name} at line {exc.lineno}: {exc.msg}"

    assigned: set[str] = set()
    loaded: set[str] = set()
    funcs = 0
    classes = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            funcs += 1
        elif isinstance(node, ast.ClassDef):
            classes += 1
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                assigned.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
    unused = sorted(v for v in (assigned - loaded) if not v.startswith("_"))
    return (
        f"Code quality for {p.name}: {len(src.splitlines())} lines, "
        f"{classes} class(es), {funcs} function(s). "
        f"Unused variables: {', '.join(unused[:10]) if unused else 'None'}."
    )


def analyze_github_repo(repo_slug: str) -> str:
    clean = repo_slug.strip().replace("https://github.com/", "").strip("/")
    if "/" not in clean:
        return "Provide a GitHub repo as 'owner/repo' or full URL."
    try:
        r = requests.get(f"https://api.github.com/repos/{clean}", timeout=6)
        if r.status_code != 200:
            return f"GitHub repo '{clean}' not found (HTTP {r.status_code})."
        d = r.json()
        return (
            f"GitHub: {d.get('full_name')} | Language: {d.get('language')} | "
            f"Stars: {d.get('stargazers_count')} | Forks: {d.get('forks_count')} | "
            f"Open issues: {d.get('open_issues_count')}\n"
            f"Description: {d.get('description') or 'None'}"
        )
    except Exception as exc:
        return f"Could not analyze GitHub repo: {exc}"


def explain_project_architecture(folder_path: str = "") -> str:
    root = Path(folder_path.strip()) if folder_path.strip() else BASE_DIR
    if not root.exists():
        return f"Project folder '{root}' not found."
    files = [
        str(p.relative_to(root))
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and "venv" not in p.parts
    ][:40]
    return f"Project architecture ({root.name}, {len(files)} files shown):\n- " + "\n- ".join(files)


def generate_code_deliverable(kind: str, topic: str) -> str:
    prompts = {
        "c": f"Write a complete, clean C program for: {topic}",
        "cpp": f"Write a complete, clean C++ program for: {topic}",
        "react": f"Write a clean React functional component for: {topic}",
        "api": f"Write a clean Python FastAPI backend API for: {topic}",
        "sql": f"Write clean SQL queries / schema for: {topic}",
        "tests": f"Write pytest unit tests for: {topic}",
        "readme": f"Write a clean README.md for a project about: {topic}",
        "html": f"Write clean HTML, CSS, and JavaScript for: {topic}",
    }
    return _ask_llm("You are an expert software engineer. Return clean, working code/text.", prompts.get(kind, topic))


def run_project_tests() -> str:
    try:
        res = subprocess.run(
            ["python", "-m", "pytest", "-q"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = (res.stdout or res.stderr or "").strip()
        return out[:800] if out else f"pytest exited with code {res.returncode}."
    except Exception as exc:
        return f"Could not run tests: {exc}"


# ---------------------------------------------------------------------------
# 6. Screen Vision Extras
# ---------------------------------------------------------------------------
def detect_screen_changes() -> str:
    try:
        import pyautogui
        img = pyautogui.screenshot()
        digest = hashlib.sha256(img.tobytes()[:500000]).hexdigest()
        prev = _load_json(SCREEN_HASH_FILE, {})
        _save_json(SCREEN_HASH_FILE, {"hash": digest, "at": datetime.now().isoformat(timespec="seconds")})
        if not prev:
            return "Captured baseline screen state. Run again to detect changes."
        return "Screen changed since last check." if prev.get("hash") != digest else "No significant screen change detected."
    except Exception as exc:
        return f"Screen check unavailable: {exc}"


# ---------------------------------------------------------------------------
# 7. System Intelligence & Monitoring
# ---------------------------------------------------------------------------
def check_gpu_info() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader"],
            text=True,
            timeout=3,
        ).strip()
        if out:
            return f"GPU: {out}"
    except Exception:
        pass
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '"],
            text=True,
            timeout=4,
        ).strip()
        if out:
            return f"GPU: {out}"
    except Exception:
        pass
    return "GPU info unavailable."


def list_startup_apps() -> str:
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_StartupCommand | Select-Object -First 10 -ExpandProperty Name"],
            text=True,
            timeout=5,
        ).strip()
        return "Startup apps:\n" + "\n".join(f"- {ln.strip()}" for ln in out.splitlines() if ln.strip()) if out else "No startup apps listed."
    except Exception as exc:
        return f"Could not inspect startup apps: {exc}"


def generate_system_health_report() -> str:
    import psutil

    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\" if os.name == "nt" else "/")
    warnings = []
    if cpu > 85:
        warnings.append(f"High CPU ({cpu:.0f}%)")
    if ram.percent > 85:
        warnings.append(f"High RAM ({ram.percent:.0f}%)")
    if disk.free / (1024 ** 3) < 10.0:
        warnings.append(f"Low disk space ({disk.free / (1024 ** 3):.1f} GB free)")

    recs = "Close heavy background apps or clear temporary files." if warnings else "System health looks normal."
    report = (
        f"System Health Report ({datetime.now().strftime('%Y-%m-%d %H:%M')}):\n"
        f"- CPU: {cpu:.0f}%\n"
        f"- RAM: {ram.used / (1024 ** 3):.1f} / {ram.total / (1024 ** 3):.1f} GB ({ram.percent:.0f}%)\n"
        f"- Storage free: {disk.free / (1024 ** 3):.1f} GB\n"
        f"- Alerts: {', '.join(warnings) if warnings else 'None'}\n"
        f"- Recommendation: {recs}"
    )
    _log_activity(f"Health report: CPU={cpu:.0f}% RAM={ram.percent:.0f}%")
    return report


# ---------------------------------------------------------------------------
# 8. Productivity & Personal Management
# ---------------------------------------------------------------------------
def get_daily_summary() -> str:
    from planner_tools import list_active_timers, list_reminders, list_tasks, read_notes

    parts = [
        f"Daily Summary ({datetime.now().strftime('%A, %b %d')}):",
        list_tasks(include_done=False),
        list_reminders(),
        list_active_timers(),
        read_notes(),
    ]
    return "\n\n".join(parts)


def recommend_next_task() -> str:
    from planner_tools import _load_tasks
    pending = [t for t in _load_tasks() if not t.get("done")]
    if not pending:
        return "You have no pending tasks right now."
    return f"Recommended next task: '{pending[0]['title']}' ({len(pending)} pending total)."


# ---------------------------------------------------------------------------
# 9. Research Knowledge Base
# ---------------------------------------------------------------------------
def save_to_knowledge_base(topic: str, summary: str) -> str:
    kb = _load_json(KB_FILE, {})
    kb[topic.lower().strip()] = {"topic": topic.strip(), "summary": summary.strip(), "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M")}
    _save_json(KB_FILE, kb)
    return f"Saved '{topic}' to your research knowledge base."


def search_knowledge_base(query: str) -> str:
    kb = _load_json(KB_FILE, {})
    q = query.lower().strip()
    hits = [f"- {v['topic']}: {v['summary'][:200]}" for k, v in kb.items() if q in k or q in v.get("summary", "").lower()]
    return "Knowledge base matches:\n" + "\n".join(hits) if hits else f"No knowledge base entries matching '{query}'."


# ---------------------------------------------------------------------------
# 10. Communication Assistance (Draft-Only; Approval Required to Send)
# ---------------------------------------------------------------------------
def draft_communication(kind: str, prompt_text: str) -> str:
    sys_msg = (
        "You are a concise, polished communication assistant. "
        "Return ONLY the ready-to-use draft or summary in clean plain text. "
        "Never claim to have sent, deleted, or forwarded any message."
    )
    return _ask_llm(sys_msg, f"Task ({kind}): {prompt_text}")


# ---------------------------------------------------------------------------
# Unified Router for Categories 5–10
# ---------------------------------------------------------------------------

APP_TIME_FILE = BASE_DIR / "mantis_app_time.json"
RECURRING_FILE = BASE_DIR / "mantis_recurring_reminders.json"
CALENDAR_FILE = BASE_DIR / "mantis_calendar.json"
PERF_BASELINE_FILE = BASE_DIR / "mantis_perf_baseline.json"


def create_git_commit(message: str = "Update via MANTIS") -> str:
    try:
        st = subprocess.check_output(["git", "status", "--short"], cwd=str(BASE_DIR), text=True, timeout=5).strip()
        if not st:
            return "Working tree is clean; nothing to commit."
        subprocess.check_call(["git", "add", "-A"], cwd=str(BASE_DIR), timeout=5)
        out = subprocess.check_output(["git", "commit", "-m", message.strip() or "Update via MANTIS"], cwd=str(BASE_DIR), text=True, timeout=8)
        return f"Created Git commit: {out.splitlines()[0]}"
    except Exception as exc:
        return f"Git commit failed: {exc}"


def debug_or_fix_file(mode: str, file_query: str) -> str:
    fp = Path(file_query.strip().strip("\"'"))
    if not fp.exists():
        fp = BASE_DIR / file_query.strip()
    if not fp.exists() or not fp.is_file():
        return f"File '{file_query}' not found."
    src = fp.read_text(encoding="utf-8", errors="ignore")
    if fp.suffix.lower() == ".py":
        try:
            ast.parse(src)
        except SyntaxError as exc:
            return f"SyntaxError in {fp.name} line {exc.lineno}: {exc.msg}"
    prompts = {
        "debug": f"Debug this code, list any bugs, and show exact fixes:\n\n{src}",
        "bugs": f"Identify potential bugs or edge cases in this code:\n\n{src}",
        "docs": f"Generate concise docstrings and documentation for this code:\n\n{src}",
    }
    return _ask_llm("You are a senior software engineer.", prompts.get(mode, prompts["debug"]))


def check_performance_changes() -> str:
    import psutil
    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory().percent
    prev = _load_json(PERF_BASELINE_FILE, {})
    _save_json(PERF_BASELINE_FILE, {"cpu": cpu, "ram": ram, "at": datetime.now().isoformat(timespec="seconds")})
    if not prev:
        return f"Saved performance baseline (CPU {cpu:.0f}%, RAM {ram:.0f}%)."
    return (
        f"Performance delta since {prev.get('at', 'last check')}: "
        f"CPU {cpu - prev.get('cpu', cpu):+.0f}% (now {cpu:.0f}%), "
        f"RAM {ram - prev.get('ram', ram):+.0f}% (now {ram:.0f}%)."
    )


def detect_app_crashes() -> str:
    crash_log = BASE_DIR / "mantis_crash.log"
    errs = []
    if crash_log.exists():
        lines = [ln for ln in crash_log.read_text(encoding="utf-8", errors="ignore").splitlines() if "ERROR" in ln or "Traceback" in ln]
        if lines:
            errs.append(f"mantis_crash.log has {len(lines)} error line(s); latest: {lines[-1][:120]}")
    return " | ".join(errs) if errs else "No recent application crashes logged."


def generate_weekly_report() -> str:
    from planner_tools import _load_tasks, list_reminders, read_notes
    tasks = _load_tasks()
    done = sum(1 for t in tasks if t.get("done"))
    pending = sum(1 for t in tasks if not t.get("done"))
    act_lines = len(ACTIVITY_LOG.read_text(encoding="utf-8", errors="ignore").splitlines()) if ACTIVITY_LOG.exists() else 0
    return (
        f"Weekly Productivity Report ({datetime.now().strftime('%Y-%m-%d')}):\n"
        f"- Tasks completed: {done} | Pending: {pending}\n"
        f"- System activity entries: {act_lines}\n"
        f"{list_reminders()}\n{read_notes()}"
    )


def schedule_app_launch(app_name: str, delay_text: str) -> str:
    import threading
    from planner_tools import _parse_duration_seconds
    secs = _parse_duration_seconds(delay_text)
    if secs <= 0:
        return f"Could not parse delay '{delay_text}'. Try 'in 5 minutes' or '30 seconds'."
    def _launch():
        try:
            from advanced_automation import _launch_single_app, open_any_installed_app
            if open_any_installed_app(app_name) is None:
                _launch_single_app(app_name)
        except Exception:
            pass
    t = threading.Timer(secs, _launch)
    t.daemon = True
    t.start()
    return f"Scheduled '{app_name}' to launch in {secs} second(s)."


def track_app_time(app_name: str = "", minutes: int = 1) -> str:
    data = _load_json(APP_TIME_FILE, {})
    if app_name.strip():
        key = app_name.strip().lower()
        data[key] = data.get(key, 0) + max(1, minutes)
        _save_json(APP_TIME_FILE, data)
    if not data:
        return "No application time tracked yet."
    lines = ["Tracked application time (minutes):"]
    for k, v in sorted(data.items(), key=lambda x: -x[1])[:10]:
        lines.append(f"- {k}: {v} min")
    return "\n".join(lines)


def add_recurring_reminder(text: str, cadence: str = "daily") -> str:
    items = _load_json(RECURRING_FILE, [])
    items.append({"text": text.strip(), "cadence": cadence.strip(), "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    _save_json(RECURRING_FILE, items)
    return f"Created {cadence} recurring reminder: '{text.strip()}'."


def create_calendar_event(title: str, when_text: str = "") -> str:
    events = _load_json(CALENDAR_FILE, [])
    events.append({"title": title.strip(), "when": when_text.strip() or "Today", "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    _save_json(CALENDAR_FILE, events)
    return f"Calendar event saved: '{title.strip()}' ({when_text.strip() or 'Today'})."


def extract_action_items_from_doc(doc_query: str) -> str:
    from file_and_pdf_intelligence import _resolve_file, read_document_text
    fp = _resolve_file(doc_query)
    if not fp:
        return f"Document '{doc_query}' not found."
    return _ask_llm("Extract a numbered list of concrete action items and deadlines from this document.", read_document_text(fp))

def handle_pro_command(command: str) -> str | None:
    low = (command or "").lower().strip(" .!?")

    if re.match(r"^(?:send|delete|forward)\s+(?:the\s+|an?\s+)?(?:email|message|whatsapp)\b", low):
        return "Approval required: I never send, delete, or forward messages automatically. Say 'draft email ...' or 'draft whatsapp message ...' first."

    m_ana = re.match(r"^(?:analyze\s+code\s+quality|detect\s+unused\s+variables|check\s+code)\s+(?:in\s+|for\s+)?(.+)$", low)
    if m_ana:
        return analyze_python_code(m_ana.group(1))
    m_gh = re.match(r"^analyze\s+github\s+(?:repo|repository)\s+(.+)$", low)
    if m_gh:
        return analyze_github_repo(m_gh.group(1))
    if low in {"explain project architecture", "explain entire project architecture", "project architecture"}:
        return explain_project_architecture()
    if low in {"run test cases", "run tests", "run pytest"}:
        return run_project_tests()
    if re.match(r"^(?:push\s+code\s+to\s+github|install\s+dependencies)\b", low):
        return "Permission required: confirm the exact package or git remote before I run install or push."
    m_gen_code = re.match(
        r"^(?:generate|create|write)\s+(?:a\s+|an\s+)?(c\+\+|cpp|c|react\s+component|backend\s+api|sql\s+quer(?:y|ies)|database\s+schema|unit\s+tests|readme)\s+(?:for|about|of)\s+(.+)$",
        low,
    )
    if m_gen_code:
        k = m_gen_code.group(1)
        kind = "cpp" if "++" in k or "cpp" in k else ("c" if k == "c" else ("react" if "react" in k else ("api" if "api" in k else ("sql" if "sql" in k or "schema" in k else ("tests" if "test" in k else "readme")))))
        return generate_code_deliverable(kind, m_gen_code.group(2))

    if low in {"detect screen changes", "did the screen change", "check screen changes"}:
        return detect_screen_changes()

    if any(p in low for p in ("gpu usage", "which gpu", "check gpu")):
        return check_gpu_info()
    if any(p in low for p in ("startup applications", "startup apps", "monitor startup")):
        return list_startup_apps()
    if any(p in low for p in ("system health report", "health report", "performance recommendations", "abnormal resource usage")):
        return generate_system_health_report()

    if low in {"daily summary", "generate daily summary", "my daily summary"}:
        return get_daily_summary()
    if low in {"recommend next task", "recommend the next task", "what should i do next"}:
        return recommend_next_task()
    m_sched = re.match(r"^(?:generate|create)\s+(?:a\s+)?(daily\s+schedule|study\s+plan|meeting\s+notes)\s*(?:for|about)?\s*(.*)$", low)
    if m_sched:
        return _ask_llm("Create a practical, concise plain-text schedule/plan.", f"Create a {m_sched.group(1)} for {m_sched.group(2) or 'today'}.")

    m_kb_save = re.match(r"^save\s+to\s+knowledge\s+base\s+([^:]+):\s*(.+)$", command, flags=re.IGNORECASE)
    if m_kb_save:
        return save_to_knowledge_base(m_kb_save.group(1), m_kb_save.group(2))
    m_kb_srch = re.match(r"^search\s+knowledge\s+base\s+(?:for\s+)?(.+)$", low)
    if m_kb_srch:
        return search_knowledge_base(m_kb_srch.group(1))
    m_intern = re.match(r"^find\s+internship\s+opportunities(?:\s+(?:for|in)\s+(.+))?$", low)
    if m_intern:
        q = quote_plus((m_intern.group(1) or "software engineering") + " internship 2026")
        os.startfile(f"https://www.google.com/search?q={q}")
        return f"Opened internship search for '{m_intern.group(1) or 'software engineering'}'."

    m_comm = re.match(
        r"^(draft\s+email|draft\s+whatsapp\s+message|generate\s+meeting\s+agenda|generate\s+application\s+letter|create\s+resume\s+content|prepare\s+interview\s+answers|draft\s+professional\s+introduction|prepare\s+follow-up\s+message|translate\s+message|rewrite\s+message|summarize\s+email|summarize\s+conversation|generate\s+professional\s+repl(?:y|ies)|extract\s+tasks\s+from\s+conversation|organize\s+messages\s+by\s+importance)\s*(?:about|for|to|:)?\s*(.+)$",
        command,
        flags=re.IGNORECASE,
    )
    if m_comm:
        return draft_communication(m_comm.group(1), m_comm.group(2))

    m_git_c = re.match(r"^(?:create\s+(?:a\s+)?git\s+commit|git\s+commit)(?:\s+(?:with\s+message\s+)?(.+))?$", low)
    if m_git_c:
        return create_git_commit(m_git_c.group(1) or "Update via MANTIS")
    m_dbg = re.match(r"^(debug|identify\s+potential\s+bugs\s+in|generate\s+documentation\s+for)\s+(.+)$", low)
    if m_dbg:
        op = "bugs" if "bugs" in m_dbg.group(1) else ("docs" if "documentation" in m_dbg.group(1) else "debug")
        return debug_or_fix_file(op, m_dbg.group(2))
    if low in {"detect system performance changes", "performance changes", "check performance changes"}:
        return check_performance_changes()
    if low in {"detect application crashes", "check application crashes", "any crashes"}:
        return detect_app_crashes()
    if low in {"generate weekly report", "weekly report", "my weekly report"}:
        return generate_weekly_report()
    m_sched_app = re.match(r"^schedule\s+(?:launching\s+|opening\s+)?(.+?)\s+in\s+(.+)$", low)
    if m_sched_app:
        return schedule_app_launch(m_sched_app.group(1), m_sched_app.group(2))
    if low in {"track time spent on applications", "app time report", "application time report"}:
        return track_app_time()
    m_rec_rem = re.match(r"^create\s+(?:a\s+)?(daily|weekly|monthly|recurring)\s+reminder\s+(?:to\s+|for\s+)?(.+)$", low)
    if m_rec_rem:
        return add_recurring_reminder(m_rec_rem.group(2), m_rec_rem.group(1))
    m_cal = re.match(r"^create\s+(?:a\s+)?calendar\s+event\s+(?:for\s+|named\s+)?(.+?)(?:\s+(?:at|on|for)\s+(.+))?$", low)
    if m_cal:
        return create_calendar_event(m_cal.group(1), m_cal.group(2) or "")
    m_act = re.match(r"^extract\s+action\s+items\s+from\s+(.+)$", low)
    if m_act:
        return extract_action_items_from_doc(m_act.group(1))

    return None
