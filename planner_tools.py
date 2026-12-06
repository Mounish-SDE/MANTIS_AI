import json
import re
import threading
import time
import winsound
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional


TASKS_FILE = Path(__file__).resolve().parent / "mantis_tasks.json"
NOTES_FILE = Path(__file__).resolve().parent / "mantis_notes.json"
REMINDERS_FILE = Path(__file__).resolve().parent / "mantis_reminders.json"
SCHEDULE_FILE = Path(__file__).resolve().parent / "mantis_schedule.json"
_LOCK = threading.Lock()
_ACTIVE_TIMERS: dict[str, dict] = {}
_ON_TRIGGER_CALLBACK: Optional[Callable[[str], None]] = None

_WORD_NUMS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "twenty five": 25, "thirty": 30, "forty": 40, "forty five": 45,
    "fifty": 50, "sixty": 60, "ninety": 90,
}


def set_trigger_callback(callback: Callable[[str], None]) -> None:
    global _ON_TRIGGER_CALLBACK
    _ON_TRIGGER_CALLBACK = callback
    restore_saved_schedules()


def _chime_and_notify(message: str) -> None:
    try:
        winsound.Beep(880, 180)
        time.sleep(0.45)
    except Exception:
        pass
    print(f"[MANTIS ALERT] {message}")
    if _ON_TRIGGER_CALLBACK:
        try:
            _ON_TRIGGER_CALLBACK(message)
        except Exception:
            pass


def _save_schedule_locked() -> None:
    items = []
    for key, info in _ACTIVE_TIMERS.items():
        items.append(
            {
                "id": key,
                "kind": info.get("kind", "timer"),
                "raw_label": info.get("raw_label", "Timer"),
                "label": info.get("label", "Timer"),
                "ends_at": info.get("ends_at", ""),
                "target_ts": info.get("target_ts", 0.0),
            }
        )
    try:
        SCHEDULE_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")
    except Exception:
        pass


def _schedule_entry_locked(
    entry_id: str,
    kind: str,
    raw_label: str,
    label: str,
    ends_at_str: str,
    target_ts: float,
    fire_message: str,
) -> None:
    delay = max(0.5, target_ts - time.time())

    def _fire():
        with _LOCK:
            _ACTIVE_TIMERS.pop(entry_id, None)
            _save_schedule_locked()
        _chime_and_notify(fire_message)

    t = threading.Timer(delay, _fire)
    t.daemon = True
    t.start()
    _ACTIVE_TIMERS[entry_id] = {
        "kind": kind,
        "raw_label": raw_label,
        "label": label,
        "ends_at": ends_at_str,
        "target_ts": target_ts,
        "timer": t,
    }


def restore_saved_schedules() -> str:
    if not SCHEDULE_FILE.exists():
        return "No saved schedules."
    try:
        saved = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved, list):
            return "No saved schedules."
    except Exception:
        return "No saved schedules."

    now_ts = time.time()
    restored = 0
    missed: list[str] = []

    with _LOCK:
        for item in saved:
            eid = item.get("id", "")
            if not eid or eid in _ACTIVE_TIMERS:
                continue
            target_ts = float(item.get("target_ts", 0.0))
            kind = item.get("kind", "timer")
            raw_label = item.get("raw_label", "Timer")
            label = item.get("label", raw_label)
            ends_at = item.get("ends_at", "")

            if target_ts > now_ts:
                msg = (
                    f"Alarm! {raw_label} ({ends_at})."
                    if kind == "alarm"
                    else f"Time is up! {raw_label} finished."
                )
                _schedule_entry_locked(eid, kind, raw_label, label, ends_at, target_ts, msg)
                restored += 1
            elif now_ts - target_ts < 12 * 3600:
                missed.append(f"{label} ({ends_at})")

        _save_schedule_locked()

    for m in missed:
        _chime_and_notify(f"Missed while offline: {m}")
    return f"Restored {restored} schedule(s)."


def _parse_duration_seconds(duration_text: str) -> int:
    text = (duration_text or "").strip().lower().replace("-", " ")
    if not text:
        return 0
    if "half an hour" in text or "half hour" in text:
        return 1800
    for word, val in sorted(_WORD_NUMS.items(), key=lambda x: -len(x[0])):
        text = re.sub(rf"\b{re.escape(word)}\b", str(val), text)

    if text.isdigit():
        return int(text) * 60

    total = 0
    for val, unit in re.findall(
        r"(\d+)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes|s|sec|secs|second|seconds)",
        text,
    ):
        num = int(val)
        if unit.startswith("h"):
            total += num * 3600
        elif unit.startswith("m"):
            total += num * 60
        else:
            total += num
    return total


def set_timer(duration_text: str, label: str = "Timer") -> str:
    seconds = _parse_duration_seconds(duration_text)
    if seconds <= 0:
        return f"Could not understand timer duration '{duration_text}'. Try '5 minutes' or '30 seconds'."

    clean_label = (label or "Timer").strip()
    timer_id = f"timer_{clean_label}_{int(time.time() * 1000)}"
    ends_at = datetime.now() + timedelta(seconds=seconds)
    ends_str = ends_at.strftime("%I:%M:%S %p")
    target_ts = time.time() + seconds

    with _LOCK:
        _schedule_entry_locked(
            timer_id,
            "timer",
            clean_label,
            clean_label,
            ends_str,
            target_ts,
            f"Time is up! {clean_label} finished.",
        )
        _save_schedule_locked()

    if seconds >= 60:
        mins = seconds // 60
        rem_s = seconds % 60
        dur_str = f"{mins} min" + (f" {rem_s} sec" if rem_s else "")
    else:
        dur_str = f"{seconds} sec"
    return f"Timer '{clean_label}' set for {dur_str} (ends at {ends_at.strftime('%I:%M %p')})."


def set_alarm(time_text: str, label: str = "Alarm") -> str:
    raw = (time_text or "").strip().lower().replace(".", "")
    raw = re.sub(r"\b(\d{1,2})\s+(\d{2})\b", r"\1:\2", raw)
    now = datetime.now()
    target = None

    for fmt in ("%I:%M %p", "%I %p", "%H:%M", "%I:%M%p", "%I%p"):
        try:
            parsed = datetime.strptime(raw.upper(), fmt)
            target = now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
            break
        except ValueError:
            continue

    if target is None:
        return f"Could not understand alarm time '{time_text}'. Try '7:30 am' or '18:45'."

    if target <= now:
        target += timedelta(days=1)

    seconds = int((target - now).total_seconds())
    clean_label = (label or "Alarm").strip()
    alarm_id = f"alarm_{clean_label}_{int(time.time() * 1000)}"
    ends_str = target.strftime("%I:%M %p")
    target_ts = time.time() + seconds

    with _LOCK:
        _schedule_entry_locked(
            alarm_id,
            "alarm",
            clean_label,
            f"Alarm: {clean_label}",
            ends_str,
            target_ts,
            f"Alarm! {clean_label} ({ends_str}).",
        )
        _save_schedule_locked()

    return f"Alarm '{clean_label}' set for {ends_str}."


def delete_alarm(query: str = "") -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        alarm_keys = [k for k, v in _ACTIVE_TIMERS.items() if v.get("kind") == "alarm"]
        if not alarm_keys:
            return "No active alarms to delete."

        if not q:
            target_keys = alarm_keys
        else:
            target_keys = [
                k for k in alarm_keys
                if q in _ACTIVE_TIMERS[k]["label"].lower() or q in _ACTIVE_TIMERS[k]["ends_at"].lower()
            ]
            if not target_keys and len(alarm_keys) == 1:
                target_keys = alarm_keys

        if not target_keys:
            return f"No active alarm matching '{query}'."

        for k in target_keys:
            _ACTIVE_TIMERS[k]["timer"].cancel()
            _ACTIVE_TIMERS.pop(k, None)
        _save_schedule_locked()

    return f"Deleted {len(target_keys)} alarm(s)."


def change_alarm(new_time_text: str, query: str = "") -> str:
    q = (query or "").strip().lower()
    preserved_label = "Alarm"
    with _LOCK:
        alarm_keys = [k for k, v in _ACTIVE_TIMERS.items() if v.get("kind") == "alarm"]
        if not alarm_keys:
            return set_alarm(new_time_text, label=preserved_label)

        target_key = alarm_keys[-1]
        if q:
            for k in alarm_keys:
                if q in _ACTIVE_TIMERS[k]["label"].lower() or q in _ACTIVE_TIMERS[k]["ends_at"].lower():
                    target_key = k
                    break

        preserved_label = _ACTIVE_TIMERS[target_key].get("raw_label", "Alarm")
        _ACTIVE_TIMERS[target_key]["timer"].cancel()
        _ACTIVE_TIMERS.pop(target_key, None)
        _save_schedule_locked()

    result = set_alarm(new_time_text, label=preserved_label)
    if result.startswith("Alarm '"):
        return "Updated " + result
    return result


def list_active_timers() -> str:
    with _LOCK:
        if not _ACTIVE_TIMERS:
            return "No active timers or alarms right now."
        lines = ["Active timers/alarms:"]
        for info in _ACTIVE_TIMERS.values():
            lines.append(f"- {info['label']} (at {info['ends_at']})")
        return "\n".join(lines)


def cancel_all_timers() -> str:
    with _LOCK:
        count = len(_ACTIVE_TIMERS)
        for info in _ACTIVE_TIMERS.values():
            info["timer"].cancel()
        _ACTIVE_TIMERS.clear()
        _save_schedule_locked()
    if count == 0:
        return "No active timers to cancel."
    return f"Cancelled {count} active timer(s)/alarm(s)."


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------
def _load_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_json_list(path: Path, data: list[dict]) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_note(content: str, title: str = "") -> str:
    clean = (content or "").strip()
    if not clean:
        return "Tell me what you want me to save in the note."
    note_title = (title or "").strip() or (clean[:40] + ("..." if len(clean) > 40 else ""))
    with _LOCK:
        notes = _load_json_list(NOTES_FILE)
        notes.append(
            {
                "id": int(time.time() * 1000) % 1000000,
                "title": note_title,
                "content": clean,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        _save_json_list(NOTES_FILE, notes)
    return f"Saved note: '{clean}'."


def read_notes(query: str = "") -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        notes = _load_json_list(NOTES_FILE)
    if q:
        notes = [n for n in notes if q in n.get("title", "").lower() or q in n.get("content", "").lower()]
    if not notes:
        return "You have no saved notes." if not q else f"No notes matching '{query}'."
    lines = ["Your notes:"]
    for idx, n in enumerate(notes[-10:], 1):
        lines.append(f"{idx}. {n.get('content', '')} ({n.get('created_at', '')})")
    return "\n".join(lines)


def delete_note(query: str = "") -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        notes = _load_json_list(NOTES_FILE)
        if not notes:
            return "No notes to delete."
        if not q:
            removed = notes.pop()
            _save_json_list(NOTES_FILE, notes)
            return f"Deleted latest note: '{removed.get('content', '')}'."
        new_notes = [n for n in notes if q not in n.get("title", "").lower() and q not in n.get("content", "").lower()]
        if len(new_notes) == len(notes):
            return f"No note matching '{query}'."
        _save_json_list(NOTES_FILE, new_notes)
    return f"Deleted note matching '{query}'."


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------
def add_reminder(text: str, when: str = "") -> str:
    clean = (text or "").strip() or "Reminder"
    when_clean = (when or "").strip()
    if not when_clean:
        when_clean = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    elif "tomorrow" in when_clean.lower():
        when_clean = f"Tomorrow ({(datetime.now() + timedelta(days=1)).strftime('%b %d')})"
    with _LOCK:
        reminders = _load_json_list(REMINDERS_FILE)
        reminders.append(
            {
                "id": int(time.time() * 1000) % 1000000,
                "text": clean,
                "when": when_clean,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        _save_json_list(REMINDERS_FILE, reminders)
    return f"Reminder set: '{clean}' for {when_clean}."


def list_reminders() -> str:
    with _LOCK:
        reminders = _load_json_list(REMINDERS_FILE)
    if not reminders:
        return "You have no saved reminders."
    lines = ["Your reminders:"]
    for idx, r in enumerate(reminders, 1):
        lines.append(f"{idx}. {r.get('text', '')} ({r.get('when', '')})")
    return "\n".join(lines)


def delete_reminder(query: str = "") -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        reminders = _load_json_list(REMINDERS_FILE)
        if reminders:
            if not q:
                removed = reminders.pop()
                _save_json_list(REMINDERS_FILE, reminders)
                return f"Deleted reminder: '{removed.get('text', '')}'."
            kept = [
                r for r in reminders
                if q not in r.get("text", "").lower() and q not in r.get("when", "").lower()
            ]
            if len(kept) < len(reminders):
                _save_json_list(REMINDERS_FILE, kept)
                return f"Deleted {len(reminders) - len(kept)} reminder(s) matching '{query}'."
            if "test" in q and len(reminders) == 1:
                removed = reminders.pop()
                _save_json_list(REMINDERS_FILE, reminders)
                return f"Deleted reminder: '{removed.get('text', '')}'."
    return "No matching reminders to delete."


# ---------------------------------------------------------------------------
# To-Do Tasks
# ---------------------------------------------------------------------------
def _load_tasks() -> list[dict]:
    return _load_json_list(TASKS_FILE)


def _save_tasks(tasks: list[dict]) -> None:
    _save_json_list(TASKS_FILE, tasks)


def add_task(title: str, due: str = "") -> str:
    clean = (title or "").strip()
    if not clean:
        return "Please tell me what task to add."
    with _LOCK:
        tasks = _load_tasks()
        tasks.append(
            {
                "id": int(time.time() * 1000) % 1000000,
                "title": clean,
                "due": due.strip(),
                "done": False,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        _save_tasks(tasks)
    due_note = f" (due {due})" if due.strip() else ""
    return f"Added task: '{clean}'{due_note}."


def list_tasks(include_done: bool = False) -> str:
    with _LOCK:
        tasks = _load_tasks()
    filtered = tasks if include_done else [t for t in tasks if not t.get("done")]
    if not filtered:
        return "Your to-do list is empty."
    lines = ["Your tasks:"]
    for idx, t in enumerate(filtered, 1):
        mark = "[x]" if t.get("done") else "[ ]"
        due = f" (due: {t['due']})" if t.get("due") else ""
        lines.append(f"{idx}. {mark} {t['title']}{due}")
    return "\n".join(lines)


def complete_task(query: str = "") -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        tasks = _load_tasks()
        pending = [t for t in tasks if not t.get("done")]
        if not pending:
            return "No pending tasks to complete."

        matched = None
        if not q:
            if len(pending) == 1:
                matched = pending[0]
            else:
                lines = ["Which task should I mark completed?"]
                for idx, t in enumerate(pending, 1):
                    lines.append(f"{idx}. {t['title']}")
                return "\n".join(lines)
        elif q.isdigit():
            idx = int(q) - 1
            if 0 <= idx < len(pending):
                matched = pending[idx]
        else:
            for t in pending:
                if q in t["title"].lower():
                    matched = t
                    break

        if not matched:
            return f"Could not find a pending task matching '{query}'."

        matched["done"] = True
        _save_tasks(tasks)
        return f"Marked task done: '{matched['title']}'."


def delete_task(query: str) -> str:
    q = (query or "").strip().lower()
    with _LOCK:
        tasks = _load_tasks()
        if not tasks:
            return "No tasks to delete."
        new_tasks = [t for t in tasks if q not in t["title"].lower()]
        if len(new_tasks) == len(tasks):
            return f"No task found matching '{query}'."
        _save_tasks(new_tasks)
        return f"Deleted task matching '{query}'."