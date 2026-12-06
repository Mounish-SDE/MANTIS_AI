import ctypes
import re

from app_launcher import media_control, open_application, snap_window
from office_generator import create_excel_sheet, create_pdf_guide, create_powerpoint
from planner_tools import (
    add_task,
    cancel_all_timers,
    change_alarm,
    complete_task,
    delete_alarm,
    delete_task,
    list_active_timers,
    list_tasks,
    set_alarm,
    set_timer,
)
from research_tools import research_topic, summarize_pdf, summarize_webpage
from spotify_control import open_or_focus_spotify, play_in_spotify, spotify_action
from system_power_tools import (
    find_duplicate_files,
    find_large_files,
    find_recent_files,
    get_brightness,
    get_detailed_system_report,
    open_windows_setting,
    organize_downloads,
    power_action,
    set_brightness,
)


def _confirm_organize_downloads() -> str:
    preview = organize_downloads(dry_run=True)
    low_p = (preview or "").lower()
    if not preview or "already" in low_p or "no files" in low_p or "nothing" in low_p:
        return preview
    snippet = preview if len(preview) <= 900 else preview[:900] + "\n..."
    MB_YESNO = 0x00000004
    MB_ICONQUESTION = 0x00000020
    MB_DEFBUTTON2 = 0x00000100
    MB_TOPMOST = 0x00040000
    res = ctypes.windll.user32.MessageBoxW(
        None,
        f"Proposed Downloads moves:\n\n{snippet}\n\nProceed with moving these files?",
        "MANTIS — Organize Downloads Preview",
        MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_TOPMOST,
    )
    if res == 6:
        return organize_downloads(dry_run=False)
    return "Cancelled organizing Downloads.\n" + preview


def handle_extended_command(text: str) -> str | None:
    raw = (text or "").strip()
    low = raw.lower()
    if not low:
        return None

    # --- 1. Spotify Controls ---
    if low in ("open spotify", "launch spotify", "focus spotify"):
        return open_or_focus_spotify()

    m_sp_play = re.match(r"^play\s+(.+?)\s+(?:on|in)\s+spotify$", low)
    if m_sp_play:
        return play_in_spotify(m_sp_play.group(1))

    if "spotify" in low:
        if any(k in low for k in ("pause", "resume", "play")):
            return spotify_action("pause")
        if any(k in low for k in ("next", "skip")):
            return spotify_action("next")
        if any(k in low for k in ("previous", "prev", "back")):
            return spotify_action("previous")

    # --- 2. Media & Window Tiling ---
    if any(k in low for k in ("volume up", "increase volume", "louder")):
        return media_control("volume_up", 4)
    if any(k in low for k in ("volume down", "decrease volume", "quieter")):
        return media_control("volume_down", 4)
    if low in ("mute", "unmute", "mute volume", "unmute volume"):
        return media_control("mute")
    if any(k in low for k in ("next track", "next song")):
        return media_control("next")
    if any(k in low for k in ("previous track", "previous song")):
        return media_control("previous")
    if "snap left" in low or "window left" in low:
        return snap_window("left")
    if "snap right" in low or "window right" in low:
        return snap_window("right")
    if "next desktop" in low:
        return snap_window("next desktop")
    if "previous desktop" in low:
        return snap_window("previous desktop")

    # --- 3. Brightness & System Power ---
    if "brightness" in low:
        nums = re.findall(r"\d+", low)
        if nums:
            return set_brightness(int(nums[0]))
        return get_brightness()

    if any(k in low for k in ("lock laptop", "lock computer", "lock screen")):
        return power_action("lock")
    if any(k in low for k in ("system report", "detailed status", "top ram", "disk space", "check ram", "check cpu")):
        return get_detailed_system_report()

    # --- 4. Windows Settings ---
    for setting_key in ("task manager", "wifi", "wi-fi", "bluetooth", "display", "windows update", "storage", "battery"):
        if f"open {setting_key}" in low or f"{setting_key} settings" in low:
            return open_windows_setting(setting_key)

    # --- 5. Smart File Tools ---
    if "organize downloads" in low or "clean downloads" in low:
        return _confirm_organize_downloads()
    if "large files" in low:
        return find_large_files("Downloads", min_mb=100)
    if "duplicate files" in low:
        return find_duplicate_files("Downloads")
    if "recent files" in low:
        return find_recent_files("Downloads", hours=24)

    # --- 6. Timers, Alarms & To-Do Tasks ---
    m_del_alarm = re.match(r"^(?:delete|remove|cancel)\s+(?:the\s+)?alarm(?:\s+(?:for|at)\s+)?(.*)$", low)
    if m_del_alarm:
        return delete_alarm(m_del_alarm.group(1).strip())

    m_chg_alarm = re.match(r"^(?:change|update|move)\s+(?:the\s+)?alarm\s+(?:to|for)\s+(.+)$", low)
    if m_chg_alarm:
        return change_alarm(m_chg_alarm.group(1).strip())

    m_timer = re.search(r"(?:set\s+)?timer\s+(?:for\s+)?(.+)", low)
    if m_timer:
        return set_timer(m_timer.group(1))
    m_alarm = re.search(r"(?:set\s+)?alarm\s+(?:for\s+|at\s+)?(.+)", low)
    if m_alarm:
        return set_alarm(m_alarm.group(1))
    if "list timers" in low or "active timers" in low or "show timers" in low or "list alarms" in low:
        return list_active_timers()
    if "cancel timers" in low or "stop timers" in low:
        return cancel_all_timers()

    m_add_task = re.search(r"^(?:add task|remind me to|add to do)\s+(.+)", low)
    if m_add_task:
        return add_task(raw[m_add_task.start(1):])
    if any(k in low for k in ("list tasks", "show tasks", "my tasks", "to do list", "todo list")):
        return list_tasks()
    m_done = re.search(r"^(?:complete task|finish task|mark done)\s+(.+)", low)
    if m_done:
        return complete_task(m_done.group(1))
    m_del = re.search(r"^(?:delete task|remove task)\s+(.+)", low)
    if m_del:
        return delete_task(m_del.group(1))

    # --- 7. Office & Study Material Generators ---
    m_excel = re.search(r"(?:create|make|generate)\s+(?:an?\s+)?(?:excel|spreadsheet)\s+(?:for|on|about)?\s*(.+)", low)
    if m_excel:
        return create_excel_sheet(raw[m_excel.start(1):])
    m_ppt = re.search(r"(?:create|make|generate)\s+(?:a\s+)?(?:powerpoint|presentation|ppt)\s+(?:for|on|about)?\s*(.+)", low)
    if m_ppt:
        return create_powerpoint(raw[m_ppt.start(1):])
    m_pdf = re.search(
        r"(?:create|make|generate)\s+(?:a\s+)?(?:pdf|study guide|notes|flashcards|exam questions)\s+(?:for|on|about)?\s*(.+)",
        low,
    )
    if m_pdf:
        mode = "questions" if "question" in low else ("flashcards" if "flashcard" in low else "notes")
        return create_pdf_guide(raw[m_pdf.start(1):], mode=mode)

    # --- 8. Research & Summarization ---
    m_sum_pdf = re.search(r"(?:summarize|read)\s+pdf\s+(.+)", low)
    if m_sum_pdf:
        return summarize_pdf(raw[m_sum_pdf.start(1):])
    m_url = re.search(r"(https?://\S+)", raw)
    if m_url and "summarize" in low:
        return summarize_webpage(m_url.group(1))
    m_res = re.search(r"^(?:research|search the web for|look up)\s+(.+)", low)
    if m_res:
        return research_topic(raw[m_res.start(1):])

    # --- 9. Universal App / Website Launcher (skip IDE/Paint/YouTube handled by main.py) ---
    m_open = re.match(r"^open\s+(.+)$", low)
    if m_open:
        target = m_open.group(1).strip()
        reserved = ("python", "pycharm", "java", "intellij", "paint", "youtube", "notepad", "word")
        if not any(r in target for r in reserved):
            return open_application(target)

    return None