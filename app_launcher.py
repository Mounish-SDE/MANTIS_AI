import ctypes
import os
import re
import shutil
import subprocess
import webbrowser
from pathlib import Path

import pyautogui


KEYEVENTF_KEYUP = 0x0002
VK_CODES = {
    "mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
    "play_pause": 0xB3,
}

APP_ALIASES = {
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "word": "winword.exe",
    "microsoft word": "winword.exe",
    "excel": "excel.exe",
    "microsoft excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "microsoft powerpoint": "powerpnt.exe",
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "whatsapp": "whatsapp:",
    "spotify": "spotify:",
    "telegram": "tg:",
    "settings": "ms-settings:",
}

WEBSITE_SHORTCUTS = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "linkedin": "https://www.linkedin.com",
    "leetcode": "https://leetcode.com",
    "geeksforgeeks": "https://www.geeksforgeeks.org",
}


def _press_vk(vk_code: int, times: int = 1) -> None:
    for _ in range(max(1, times)):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def media_control(action: str, steps: int = 3) -> str:
    act = (action or "").strip().lower()
    if act in ("up", "volume up", "louder", "increase volume"):
        _press_vk(VK_CODES["volume_up"], steps)
        return "Turned volume up."
    if act in ("down", "volume down", "quieter", "decrease volume"):
        _press_vk(VK_CODES["volume_down"], steps)
        return "Turned volume down."
    if act in ("mute", "unmute"):
        _press_vk(VK_CODES["mute"], 1)
        return "Toggled mute."
    if act in ("play", "pause", "play_pause", "resume"):
        _press_vk(VK_CODES["play_pause"], 1)
        return "Toggled play/pause."
    if act in ("next", "skip", "next track"):
        _press_vk(VK_CODES["next"], 1)
        return "Skipped to next track."
    if act in ("previous", "prev", "back", "previous track"):
        _press_vk(VK_CODES["previous"], 1)
        return "Went to previous track."
    if act == "stop":
        _press_vk(VK_CODES["stop"], 1)
        return "Stopped media playback."
    return f"Unknown media action '{action}'."


def _find_start_menu_shortcut(app_name: str) -> Path | None:
    query = app_name.strip().lower()
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    best_match = None
    for root in roots:
        if not root.exists():
            continue
        for item in root.rglob("*.lnk"):
            stem = item.stem.lower()
            if stem == query:
                return item
            if query in stem and best_match is None:
                best_match = item
    return best_match


def _launch_safe_exe(target: str) -> bool:
    exe = shutil.which(target) or shutil.which(f"{target}.exe")
    if exe:
        subprocess.Popen([exe], shell=False)
        return True
    return False


def open_application(app_name: str) -> str:
    clean = (app_name or "").strip()
    if not clean:
        return "Please tell me which application to open."

    low = clean.lower()

    # 1. Check website shortcuts first if explicitly a web name
    if low in WEBSITE_SHORTCUTS:
        webbrowser.open(WEBSITE_SHORTCUTS[low])
        return f"Opened {clean} in your browser."

    # 2. Check Start Menu shortcuts (.lnk)
    shortcut = _find_start_menu_shortcut(low)
    if shortcut:
        try:
            os.startfile(str(shortcut))
            return f"Opened {shortcut.stem}."
        except Exception as e:
            return f"Found {shortcut.stem}, but could not open it: {e}"

    # 3. Check built-in Windows aliases / protocols (no shell=True)
    alias = APP_ALIASES.get(low)
    if alias:
        try:
            if alias.endswith(":"):
                os.startfile(alias)
            elif not _launch_safe_exe(alias):
                os.startfile(alias)
            return f"Opened {clean}."
        except Exception as e:
            return f"Could not open {clean}: {e}"

    # 4. Safe PATH executable lookup only (rejects shell metacharacters)
    if re.fullmatch(r"[A-Za-z0-9._-]+", clean) and _launch_safe_exe(clean):
        return f"Opened {clean}."

    return f"Could not find an installed application named '{clean}'."


def snap_window(direction: str) -> str:
    d = (direction or "").strip().lower()
    if d in ("left", "right", "up", "down"):
        pyautogui.hotkey("win", d)
        return f"Snapped active window {d}."
    if d in ("next desktop", "right desktop"):
        pyautogui.hotkey("ctrl", "win", "right")
        return "Switched to next virtual desktop."
    if d in ("previous desktop", "left desktop"):
        pyautogui.hotkey("ctrl", "win", "left")
        return "Switched to previous virtual desktop."
    return f"Unknown window direction '{direction}'."