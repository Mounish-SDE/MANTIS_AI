import csv
import json
import os
import re
import statistics
import subprocess
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PREFS_FILE = BASE_DIR / "mantis_preferences.json"
PROJECTS_FILE = BASE_DIR / "mantis_projects.json"
PLANS_FILE = BASE_DIR / "mantis_plans.json"
STUDY_DIR = Path.home() / "Documents" / "MANTIS_Study"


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


def create_execution_plan(objective: str) -> str:
    clean = objective.strip()
    steps = [
        f"1. Clarify requirements & target folder for: {clean}",
        "2. Check existing files, dependencies, and tools",
        "3. Execute core build / implementation steps",
        "4. Run verification & syntax/runtime tests",
        "5. Summarize results and log completion",
    ]
    try:
        from pro_capabilities import _ask_llm
        ai_plan = _ask_llm(
            "Break this objective into 5-7 concrete, numbered execution steps with tool choices.",
            clean,
            max_tokens=600,
        )
        if ai_plan and "unavailable" not in ai_plan.lower():
            steps = [ln.strip() for ln in ai_plan.splitlines() if ln.strip()]
    except Exception:
        pass

    plans = _load_json(PLANS_FILE, [])
    plans.append({
        "objective": clean,
        "steps": steps,
        "status": "planned",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    _save_json(PLANS_FILE, plans[-20:])
    return f"Execution Plan for '{clean}':\n" + "\n".join(steps)


def resume_last_plan() -> str:
    plans = _load_json(PLANS_FILE, [])
    if not plans:
        return "No saved execution plans to resume."
    last = plans[-1]
    return f"Last plan ({last['created_at']}, status: {last['status']}) — {last['objective']}:\n" + "\n".join(last["steps"][:8])


def remember_preference(key: str, value: str) -> str:
    prefs = _load_json(PREFS_FILE, {})
    prefs[key.strip().lower()] = value.strip()
    _save_json(PREFS_FILE, prefs)
    return f"Saved preference: {key.strip()} = {value.strip()}."


def recall_preferences(query: str = "") -> str:
    prefs = _load_json(PREFS_FILE, {})
    if not prefs:
        return "No saved preferences yet."
    q = query.strip().lower()
    items = [(k, v) for k, v in prefs.items() if not q or q in k or q in v.lower()]
    if not items:
        return f"No preferences matching '{query}'."
    return "Saved preferences:\n" + "\n".join(f"- {k}: {v}" for k, v in items)


def track_project(name: str, status: str = "active", path_str: str = "") -> str:
    projs = _load_json(PROJECTS_FILE, {})
    key = name.strip().lower()
    entry = projs.get(key, {"name": name.strip(), "milestones": []})
    entry["status"] = status.strip()
    if path_str.strip():
        entry["path"] = path_str.strip()
    entry["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    projs[key] = entry
    _save_json(PROJECTS_FILE, projs)
    return f"Tracked project '{name.strip()}' (status: {status.strip()})."


def list_projects() -> str:
    projs = _load_json(PROJECTS_FILE, {})
    if not projs:
        return "No tracked projects yet."
    return "Tracked projects:\n" + "\n".join(
        f"- {v['name']} [{v.get('status', 'active')}] (updated {v.get('updated_at', '')})"
        for v in projs.values()
    )


def analyze_dataset(file_query: str) -> str:
    from file_and_pdf_intelligence import _resolve_file

    fp = _resolve_file(file_query)
    if not fp:
        return f"Dataset '{file_query}' not found."

    ext = fp.suffix.lower()
    rows: list[list] = []
    headers: list[str] = []
    if ext == ".csv":
        with fp.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            reader = list(csv.reader(f))
            if not reader:
                return f"'{fp.name}' is empty."
            headers = reader[0]
            rows = reader[1:]
    elif ext in {".xlsx", ".xlsm"}:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            if not all_rows:
                return f"'{fp.name}' is empty."
            headers = [str(h or f"col_{i}") for i, h in enumerate(all_rows[0])]
            rows = [list(r) for r in all_rows[1:]]
        except ImportError:
            return "Install 'openpyxl' to analyze Excel datasets."
    else:
        return f"Unsupported dataset format '{ext}'. Use .csv or .xlsx."

    missing = sum(1 for r in rows for c in r if c is None or str(c).strip() == "")
    dup_count = len(rows) - len({tuple(str(c) for c in r) for r in rows})
    num_summaries = []
    for col_idx, col_name in enumerate(headers):
        vals = []
        for r in rows:
            if col_idx < len(r) and r[col_idx] not in (None, ""):
                try:
                    vals.append(float(r[col_idx]))
                except (ValueError, TypeError):
                    pass
        if len(vals) >= 2:
            num_summaries.append(
                f"- {col_name}: min={min(vals):.2f}, max={max(vals):.2f}, mean={statistics.mean(vals):.2f}"
            )

    out = [
        f"Dataset Analysis ({fp.name}):",
        f"- Rows: {len(rows)} | Columns: {len(headers)} ({', '.join(headers[:8])})",
        f"- Missing cells: {missing} | Duplicate rows: {dup_count}",
    ]
    if num_summaries:
        out.append("Numeric columns:")
        out.extend(num_summaries[:6])
    return "\n".join(out)


def run_security_audit() -> str:
    import psutil

    conns = []
    try:
        for c in psutil.net_connections(kind="inet"):
            if c.status == "ESTABLISHED" and c.raddr and c.raddr.ip not in ("127.0.0.1", "::1"):
                conns.append(f"{c.raddr.ip}:{c.raddr.port}")
    except Exception:
        pass

    dl = Path.home() / "Downloads"
    suspicious = []
    if dl.exists():
        for p in dl.iterdir():
            if p.is_file() and p.suffix.lower() in {".exe", ".bat", ".ps1", ".vbs", ".msi"}:
                suspicious.append(p.name)

    fw_status = "Unknown"
    if os.name == "nt":
        try:
            out = subprocess.check_output(["netsh", "advfirewall", "show", "allprofiles", "state"], text=True, timeout=4)
            states = re.findall(r"State\s+(\w+)", out, flags=re.IGNORECASE)
            if states:
                fw_status = ", ".join(states[:3])
        except Exception:
            pass

    return (
        f"Defensive Security Audit ({datetime.now().strftime('%Y-%m-%d %H:%M')}):\n"
        f"- Windows Firewall profiles: {fw_status}\n"
        f"- Active external connections: {len(conns)}\n"
        f"- Executable/script files in Downloads ({len(suspicious)}): {', '.join(suspicious[:6]) if suspicious else 'None'}"
    )


def generate_study_material(kind: str, topic: str) -> str:
    from pro_capabilities import _ask_llm

    prompts = {
        "flashcards": f"Create 8 concise Q&A flashcards for: {topic}",
        "formula sheet": f"Create a clean formula sheet for: {topic}",
        "mock exam": f"Create a 10-question mock exam (with answer key) for: {topic}",
        "coding challenge": f"Create 3 DSA coding challenges with hints for: {topic}",
    }
    content = _ask_llm("You are an expert tutor. Use clean plain text.", prompts.get(kind, topic))
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", topic.strip())[:30] or "study"
    out_file = STUDY_DIR / f"{kind.replace(' ', '_')}_{slug}.txt"
    out_file.write_text(content, encoding="utf-8")
    return f"Saved {kind} to '{out_file}'.\n\n{content[:700]}"


def scan_temp_cleanup() -> str:
    dirs = [Path(os.environ.get("TEMP", "/tmp")), Path.home() / "Downloads"]
    total_bytes = 0
    installers = []
    for d in dirs:
        if not d.exists():
            continue
        for item in d.iterdir():
            try:
                if item.is_file():
                    sz = item.stat().st_size
                    if d == dirs[0]:
                        total_bytes += sz
                    elif item.suffix.lower() in {".exe", ".msi", ".zip"} and sz > 5 * 1024 * 1024:
                        installers.append((sz / (1024 * 1024), item.name))
            except OSError:
                pass
    installers.sort(reverse=True)
    inst_mb = sum(x[0] for x in installers)
    return (
        f"Safe Cleanup Scan:\n"
        f"- Temp folder reclaimable: {total_bytes / (1024 * 1024):.1f} MB\n"
        f"- Large installers/archives in Downloads: {inst_mb:.1f} MB ({len(installers)} files)\n"
        f"- Top items: {', '.join(f'{n} ({mb:.0f} MB)' for mb, n in installers[:5]) or 'None'}"
    )


def analyze_own_failures() -> str:
    crash_log = BASE_DIR / "mantis_crash.log"
    if not crash_log.exists():
        return "No mantis_crash.log found; 0 recorded failures."
    lines = crash_log.read_text(encoding="utf-8", errors="ignore").splitlines()
    errors = [ln.strip() for ln in lines if "Error" in ln or "Exception" in ln or "[CMD ERROR]" in ln]
    if not errors:
        return "Self-diagnostics: 0 errors in mantis_crash.log."
    return f"Self-diagnostics found {len(errors)} error line(s) in mantis_crash.log. Latest: {errors[-1][:160]}"


def handle_level4_command(command: str) -> str | None:
    low = (command or "").lower().strip(" .!?")

    m_plan = re.match(r"^(?:create|make)\s+(?:an?\s+)?execution\s+plan\s+(?:for|to)\s+(.+)$", low)
    if m_plan:
        return create_execution_plan(m_plan.group(1))
    if low in {"resume last plan", "resume interrupted workflow", "last execution plan"}:
        return resume_last_plan()

    m_pref = re.match(r"^remember\s+preference\s+([^=:]+?)\s*(?:=|is|as)\s*(.+)$", command, flags=re.IGNORECASE)
    if m_pref:
        return remember_preference(m_pref.group(1), m_pref.group(2))
    if low in {"recall preferences", "show preferences", "my preferences"}:
        return recall_preferences()
    m_proj = re.match(r"^track\s+project\s+(.+?)(?:\s+as\s+(active|completed|paused))?$", low)
    if m_proj:
        return track_project(m_proj.group(1), m_proj.group(2) or "active")
    if low in {"list tracked projects", "show tracked projects", "my projects"}:
        return list_projects()

    m_data = re.match(r"^analyze\s+(?:dataset|csv|excel|spreadsheet)\s+(.+)$", low)
    if m_data:
        return analyze_dataset(m_data.group(1))

    if any(p in low for p in ("security audit", "security report", "check firewall", "suspicious processes", "cybersecurity check")):
        return run_security_audit()

    m_study = re.match(r"^(?:create|generate)\s+(flashcards|formula\s+sheet|mock\s+exam|coding\s+challenge)s?\s+(?:for|on|about)\s+(.+)$", low)
    if m_study:
        return generate_study_material(m_study.group(1), m_study.group(2))

    if any(p in low for p in ("scan temp files", "cleanup scan", "recommend cleanup", "reclaimable storage")):
        return scan_temp_cleanup()
    if any(p in low for p in ("analyze failed tasks", "self diagnostics", "analyze your errors")):
        return analyze_own_failures()

    return None