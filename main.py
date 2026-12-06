import os
os.environ.setdefault("MULTIDICT_NO_EXTENSIONS", "1")
os.environ.setdefault("YARL_NO_EXTENSIONS", "1")
os.environ.setdefault("AIOHTTP_NO_EXTENSIONS", "1")

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import ast
import ctypes
import ctypes.wintypes
import faulthandler
import json
import math
import operator
import queue
import random
import re
import sys
import threading
import time
import traceback
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
from PySide6.QtCore import QAbstractNativeEventFilter, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication

from thought_cloud import ThoughtCloudPopup
from ui import FloatingOrbWindow, MantisWindow, THEMES


_CRASH_LOG_PATH = Path(__file__).parent / "mantis_crash.log"
_CRASH_LOG = open(_CRASH_LOG_PATH, "w", encoding="utf-8", buffering=1)
faulthandler.enable(file=_CRASH_LOG, all_threads=True)

SETTINGS_FILE = Path(__file__).parent / "mantis_settings.json"
DEFAULT_SETTINGS = {
    "llm_model": "qwen2.5:3b",
    "stt_model": "base",
    "wake_word": "Hi bro",
    "theme": "Electric Blue",
    "auto_rotate": True,
}

STANDBY_PHRASES = {"stop listening", "go to sleep", "standby", "sleep mode"}
MUTE_STANDBY_PHRASES = {"bro mute", "mute bro"}
QUIT_PHRASES = {"exit mantis", "quit mantis", "close mantis"}
DISMISS_CLOUD_PHRASES = {"ok done", "okay done", "close cloud", "hide cloud", "dismiss", "close chatbox", "close chat box", "hide chatbox", "hide chat box", "close popup", "close pop up"}
INSTANT_SILENT_COMMANDS = {
    "pause", "pause music", "pause the music", "pause the song", "pause video", "pause the video",
    "resume", "resume music", "resume the song", "resume the video",
    "next", "next song", "skip", "skip song", "skip to the next song", "next video",
    "previous", "previous song", "prev song", "previous track", "previous video",
    "stop music", "stop the music", "stop playing", "stop the song", "stop video", "stop the video", "close youtube",
    "increase volume", "increase the volume", "volume up", "turn up the volume", "louder",
    "reduce volume", "reduce the volume", "decrease volume", "decrease the volume",
    "volume down", "turn down the volume", "quieter",
    "mute", "unmute", "mute volume", "unmute volume", "mute the system", "unmute the system",
    "on subtitles", "on subtitle", "subtitles on", "subtitle on", "turn on subtitles", "turn on subtitle", "enable subtitles",
    "off subtitles", "of subtitles", "off subtitle", "of subtitle", "subtitles off", "subtitle off", "subtitles of",
    "turn off subtitles", "turn of subtitles", "turn off subtitle", "disable subtitles",
    "captions on", "on captions", "turn on captions", "captions off", "off captions", "of captions", "turn off captions",
    "open notepad", "open paint", "open new tab", "open a new tab", "new tab", "add new tab", "add a new tab",
    "create tab", "create a new tab", "new browser tab", "open new browser tab", "open new file", "new file",
    "close tab", "close the tab", "close this tab", "close current tab", "close the current tab", "close notepad tab",
    "save and close", "save and close tab", "save and close the tab", "save file and close", "save the file and close",
    "erase last word", "delete last word", "remove last word",
    "clear the page", "clear page", "erase the page", "erase page", "clear all", "erase all", "clear notepad",
    "new line", "next line", "save", "save file", "save the file", "save notepad", "save this",
    "scroll down", "scroll up", "scroll to top", "scroll to bottom", "go back", "go forward",
    "refresh", "refresh page", "reload", "reload page", "next tab", "previous tab",
    "minimize window", "minimize the window", "maximize window", "maximize the window",
    "restore window", "restore the window", "zoom in", "zoom out", "reset zoom",
    "left click", "left-click", "right click", "right-click", "double click", "double-click",
    "press enter", "press escape", "press tab", "press space", "press spacebar", "select all", "select all text",
    "copy", "copy selected text", "paste", "paste copied text", "cut", "cut selected text",
    "undo", "undo the last action", "redo", "redo the last action",
    "enter fullscreen", "exit fullscreen", "skip forward 10 seconds", "go backward 10 seconds",
}
SPOKEN_NUMS = {
    "one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
}

ORDINAL_MAP = {
    "first": 1, "1st": 1, "one": 1, "1": 1,
    "second": 2, "2nd": 2, "two": 2, "2": 2,
    "third": 3, "3rd": 3, "three": 3, "3": 3,
    "fourth": 4, "4th": 4, "four": 4, "4": 4,
    "fifth": 5, "5th": 5, "five": 5, "5": 5,
}

HOTKEY_TOGGLE_ID = 1
HOTKEY_STOP_SPEECH_ID = 2
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_M = 0x4D
VK_SPACE = 0x20
WM_HOTKEY = 0x0312
ERROR_ALREADY_EXISTS = 183

_k32 = ctypes.windll.kernel32
_u32 = ctypes.windll.user32
_k32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
_k32.GlobalAlloc.restype = ctypes.c_void_p
_k32.GlobalLock.argtypes = [ctypes.c_void_p]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
_k32.GlobalUnlock.restype = ctypes.c_bool
_u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
_u32.SetClipboardData.restype = ctypes.c_void_p
_notepad_lock = threading.Lock()


def _load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update({k: v for k, v in loaded.items() if k in DEFAULT_SETTINGS})
        except Exception:
            pass
    return data


def _save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def _compile_wake_pattern(wake_phrase: str) -> re.Pattern:
    clean = (wake_phrase or "Hi bro").strip().lower()
    if clean in {"hi bro", "hey bro", "bro", "hi mantis", "hey mantis", "mantis"}:
        return re.compile(
            r"\b(?:(?:hi|hey|hai|hay|high|hello|yo|ok|okay|i|eye|a)\s*(?:bro|brow|broh|bros|pro|grow|brother|mantis|mantiss|mantice|mantras|man\s*this|men\s*this|mantes)|a\s*mantis|amen\s*this|hibro|heybro|heymantis|himantis)\b[\s,.:!?]*",
            re.IGNORECASE,
        )
    escaped = re.escape(clean)
    return re.compile(rf"\b(?:(?:hi|hey|hello|ok|okay)\s+)?{escaped}\b[\s,.:!?]*", re.IGNORECASE)


def _strip_control_fillers(text: str) -> str:
    s = (text or "").lower().strip(" .!?")
    s = re.sub(r"^(?:(?:hi|hey|ok|okay)\s+)?bro[\s,.:!?]+", "", s)
    s = re.sub(r"^(?:please|can you|could you|ok|okay|now)\s+", "", s)
    s = re.sub(r"\s+(?:please|now)$", "", s)
    return s.strip()


def _parse_word_count(token: str | None) -> int | None:
    if not token:
        return 1
    t = token.strip().lower()
    if t.isdigit():
        return int(t)
    return SPOKEN_NUMS.get(t)


def _parse_pct_value(text: str) -> int | None:
    clean = re.sub(r"[%]", "", (text or "").lower()).replace("percent", "").strip()
    if not clean:
        return None
    if clean in {"to", "too", "tu", "toto"}:
        return 2
    if clean.isdigit():
        return max(0, min(100, int(clean)))
    tokens = re.split(r"[\s-]+", clean)
    total = 0
    matched = False
    for tok in tokens:
        if tok in _NUMBER_WORDS:
            val = _NUMBER_WORDS[tok]
            total = 100 if val == 100 else total + val
            matched = True
        elif tok == "and":
            continue
        else:
            return None
    return max(0, min(100, total)) if matched else None


def _set_clipboard_text(text: str) -> None:
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    raw = (text + "\0").encode("utf-16-le")
    if _u32.OpenClipboard(0):
        try:
            _u32.EmptyClipboard()
            h_mem = _k32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
            if h_mem:
                ptr = _k32.GlobalLock(h_mem)
                if ptr:
                    ctypes.memmove(ptr, raw, len(raw))
                    _k32.GlobalUnlock(h_mem)
                    _u32.SetClipboardData(CF_UNICODETEXT, h_mem)
        finally:
            _u32.CloseClipboard()


def _find_notepad_hwnd() -> int | None:
    import win32gui
    import win32process

    found = None

    def enum_cb(hwnd, _):
        nonlocal found
        if found or not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip().lower()
        if "notepad" in title:
            found = hwnd
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        handle = _k32.OpenProcess(0x1000, False, pid)
        if handle:
            try:
                buf = ctypes.create_unicode_buffer(260)
                size = ctypes.c_uint(260)
                if _k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    if os.path.basename(buf.value).lower() == "notepad.exe" and title:
                        found = hwnd
            finally:
                _k32.CloseHandle(handle)

    win32gui.EnumWindows(enum_cb, None)
    return found


def _focus_notepad(launch_if_missing: bool = True) -> int | None:
    import win32con
    import win32gui
    import win32process

    hwnd = _find_notepad_hwnd()
    if not hwnd and launch_if_missing:
        os.startfile("notepad.exe")
        for _ in range(25):
            time.sleep(0.1)
            hwnd = _find_notepad_hwnd()
            if hwnd:
                time.sleep(0.25)
                break
    if not hwnd:
        return None

    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        fg = win32gui.GetForegroundWindow()
        if fg and fg != hwnd:
            fg_tid, _ = win32process.GetWindowThreadProcessId(fg)
            cur_tid = _k32.GetCurrentThreadId()
            attached = False
            if fg_tid and fg_tid != cur_tid:
                attached = bool(_u32.AttachThreadInput(cur_tid, fg_tid, True))
            try:
                win32gui.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    _u32.AttachThreadInput(cur_tid, fg_tid, False)
        else:
            win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.05)
    except Exception:
        pass
    return hwnd


def _notepad_new_tab() -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=True):
            return "Could not open Notepad."
        pyautogui.hotkey("ctrl", "n")
    return "Opened new tab in Notepad."


def _notepad_close_tab(save_first: bool = False) -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=False):
            return "Notepad is not open."
        if save_first:
            pyautogui.hotkey("ctrl", "s")
            time.sleep(0.25)
        pyautogui.hotkey("ctrl", "w")
    return "Saved and closed Notepad tab." if save_first else "Closed Notepad tab."


def _notepad_type(text: str) -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=True):
            return "Could not open Notepad."
        _set_clipboard_text(text.strip() + " ")
        pyautogui.hotkey("ctrl", "v")
    return f"Typed in Notepad: {text.strip()}"


def _notepad_erase_last_word(count: int = 1) -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=False):
            return "Notepad is not open."
        for _ in range(max(1, min(count, 20))):
            pyautogui.hotkey("ctrl", "backspace")
    return "Erased last word." if count == 1 else f"Erased last {count} words."


def _notepad_clear_all() -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=False):
            return "Notepad is not open."
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
    return "Cleared Notepad."


def _notepad_new_line() -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=False):
            return "Notepad is not open."
        pyautogui.press("enter")
    return "Moved to new line."


def _notepad_save(filename: str = "") -> str:
    import pyautogui

    with _notepad_lock:
        if not _focus_notepad(launch_if_missing=False):
            return "Notepad is not open."
        pyautogui.hotkey("ctrl", "s")
        clean_name = (filename or "").strip()
        if clean_name:
            if "." not in clean_name:
                clean_name += ".txt"
            time.sleep(0.45)
            _set_clipboard_text(clean_name)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.15)
            pyautogui.press("enter")
            return f"Saved Notepad file as {clean_name}."
    return "Saved Notepad."


def _force_focus_hwnd(hwnd: int) -> None:
    if not hwnd:
        return
    import win32con, win32gui, win32process
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        fg = win32gui.GetForegroundWindow()
        if fg and fg != hwnd:
            fg_tid, _ = win32process.GetWindowThreadProcessId(fg)
            cur_tid = _k32.GetCurrentThreadId()
            attached = bool(fg_tid and fg_tid != cur_tid and _u32.AttachThreadInput(cur_tid, fg_tid, True))
            try:
                win32gui.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    _u32.AttachThreadInput(cur_tid, fg_tid, False)
        else:
            win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.08)
    except Exception:
        pass


def _open_vscode() -> str:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
        Path("C:/Program Files/Microsoft VS Code/Code.exe"),
    ]
    for p in candidates:
        if p.exists():
            os.startfile(str(p))
            return "Opened VS Code."
    try:
        os.startfile("code")
        return "Opened VS Code."
    except Exception:
        return "VS Code is not installed or not in PATH."


def _find_local_item(query: str, want_dir: bool) -> Path | None:
    q = (query or "").strip().lower()
    if not q:
        return None
    home = Path.home()
    roots = [home / "Desktop", home / "Documents", home / "Downloads"]
    for root in roots:
        if not root.exists():
            continue
        try:
            for entry in os.scandir(root):
                if entry.is_dir() == want_dir and q in entry.name.lower():
                    return Path(entry.path)
            for entry in os.scandir(root):
                if entry.is_dir():
                    try:
                        for sub in os.scandir(entry.path):
                            if sub.is_dir() == want_dir and q in sub.name.lower():
                                return Path(sub.path)
                    except PermissionError:
                        pass
        except PermissionError:
            pass
    return None


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, on_toggle, on_stop_speech):
        super().__init__()
        self.on_toggle = on_toggle
        self.on_stop_speech = on_stop_speech

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                if msg.wParam == HOTKEY_TOGGLE_ID:
                    self.on_toggle()
                    return True, 0
                if msg.wParam == HOTKEY_STOP_SPEECH_ID:
                    self.on_stop_speech()
                    return True, 0
        return False, 0


_SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _safe_eval_ast(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _safe_eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return _SAFE_UNARY_OPS[type(node.op)](_safe_eval_ast(node.operand))
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            base = _safe_eval_ast(node.left)
            exp = _safe_eval_ast(node.right)
            if abs(exp) > 100 or abs(base) > 10000:
                raise ValueError("Exponent too large")
            return base ** exp
        if type(node.op) in _SAFE_BIN_OPS:
            return _SAFE_BIN_OPS[type(node.op)](_safe_eval_ast(node.left), _safe_eval_ast(node.right))
    raise ValueError("Unsupported expression")


def _quick_math(command: str) -> str | None:
    low = command.lower().strip(" .?!")
    if "calculator" in low:
        return None

    m_pct = re.match(r"^(?:what is |calculate |solve )?(\d+(?:\.\d+)?)\s*(?:percent|%)\s+of\s+(\d+(?:\.\d+)?)$", low)
    if m_pct:
        a, b = float(m_pct.group(1)), float(m_pct.group(2))
        ans = (a / 100.0) * b
        ans_str = str(int(ans)) if ans.is_integer() else f"{ans:.4g}"
        return f"{m_pct.group(1)}% of {m_pct.group(2)} is {ans_str}"

    m_sqrt = re.match(r"^(?:what is |calculate |solve )?(?:the\s+)?square root of\s+(\d+(?:\.\d+)?)$", low)
    if m_sqrt:
        val = float(m_sqrt.group(1))
        ans = math.sqrt(val)
        ans_str = str(int(ans)) if ans.is_integer() else f"{ans:.4g}"
        return f"Square root of {m_sqrt.group(1)} is {ans_str}"

    expr = re.sub(r"^(?:what is|what's|calculate|compute|solve|evaluate)\s+", "", low).strip()
    expr = expr.replace("×", "*").replace("÷", "/")
    expr = expr.replace("plus", "+").replace("minus", "-")
    expr = expr.replace("multiplied by", "*").replace("times", "*").replace("into", "*")
    expr = re.sub(r"\s+x\s+", " * ", expr)
    expr = expr.replace("divided by", "/")

    if len(expr) > 80 or not re.fullmatch(r"[\d\s+\-*/().%]+", expr):
        return None
    if not any(op in expr for op in "+-*/%"):
        return None

    try:
        tree = ast.parse(expr, mode="eval")
        result = _safe_eval_ast(tree)
        if isinstance(result, float):
            res_str = str(int(result)) if result.is_integer() else f"{result:.6g}"
        else:
            res_str = str(result)
        pretty_expr = re.sub(r"\s+", " ", expr).strip()
        return f"{pretty_expr} is {res_str}"
    except Exception:
        return None


_UNIT_FACTORS = {
    "mm": ("len", 0.001), "millimeter": ("len", 0.001), "millimeters": ("len", 0.001),
    "cm": ("len", 0.01), "centimeter": ("len", 0.01), "centimeters": ("len", 0.01),
    "m": ("len", 1.0), "meter": ("len", 1.0), "meters": ("len", 1.0), "metre": ("len", 1.0), "metres": ("len", 1.0),
    "km": ("len", 1000.0), "kilometer": ("len", 1000.0), "kilometers": ("len", 1000.0), "kilometre": ("len", 1000.0), "kilometres": ("len", 1000.0),
    "in": ("len", 0.0254), "inch": ("len", 0.0254), "inches": ("len", 0.0254),
    "ft": ("len", 0.3048), "foot": ("len", 0.3048), "feet": ("len", 0.3048),
    "yd": ("len", 0.9144), "yard": ("len", 0.9144), "yards": ("len", 0.9144),
    "mi": ("len", 1609.344), "mile": ("len", 1609.344), "miles": ("len", 1609.344),
    "mg": ("mass", 0.001), "milligram": ("mass", 0.001), "milligrams": ("mass", 0.001),
    "g": ("mass", 1.0), "gram": ("mass", 1.0), "grams": ("mass", 1.0),
    "kg": ("mass", 1000.0), "kilogram": ("mass", 1000.0), "kilograms": ("mass", 1000.0),
    "oz": ("mass", 28.349523), "ounce": ("mass", 28.349523), "ounces": ("mass", 28.349523),
    "lb": ("mass", 453.59237), "lbs": ("mass", 453.59237), "pound": ("mass", 453.59237), "pounds": ("mass", 453.59237),
    "s": ("time", 1.0), "sec": ("time", 1.0), "second": ("time", 1.0), "seconds": ("time", 1.0),
    "min": ("time", 60.0), "minute": ("time", 60.0), "minutes": ("time", 60.0),
    "hr": ("time", 3600.0), "hour": ("time", 3600.0), "hours": ("time", 3600.0),
    "day": ("time", 86400.0), "days": ("time", 86400.0),
    "b": ("data", 1.0), "byte": ("data", 1.0), "bytes": ("data", 1.0),
    "kb": ("data", 1024.0), "mb": ("data", 1024.0 ** 2), "gb": ("data", 1024.0 ** 3), "tb": ("data", 1024.0 ** 4),
}


def _quick_convert(command: str) -> str | None:
    low = command.lower().strip(" .?!")
    m = re.match(r"^(?:convert\s+)?(-?\d+(?:\.\d+)?)\s+([a-z°]+)\s+(?:to|in|into)\s+([a-z°]+)$", low)
    if not m:
        return None
    val = float(m.group(1))
    u1 = m.group(2).lstrip("°")
    u2 = m.group(3).lstrip("°")

    temp_map = {"c": "c", "celsius": "c", "f": "f", "fahrenheit": "f", "k": "k", "kelvin": "k"}
    if u1 in temp_map and u2 in temp_map:
        t1, t2 = temp_map[u1], temp_map[u2]
        c = val if t1 == "c" else ((val - 32.0) * 5.0 / 9.0 if t1 == "f" else val - 273.15)
        out = c if t2 == "c" else (c * 9.0 / 5.0 + 32.0 if t2 == "f" else c + 273.15)
        out_str = str(int(out)) if out.is_integer() else f"{out:.2f}"
        return f"{m.group(1)} {m.group(2)} is {out_str} {m.group(3)}."

    if u1 in _UNIT_FACTORS and u2 in _UNIT_FACTORS and _UNIT_FACTORS[u1][0] == _UNIT_FACTORS[u2][0]:
        out = val * (_UNIT_FACTORS[u1][1] / _UNIT_FACTORS[u2][1])
        out_str = str(int(out)) if abs(out - round(out)) < 1e-9 else f"{out:.4g}"
        return f"{m.group(1)} {m.group(2)} is {out_str} {m.group(3)}."
    return None


def _is_general_chat(command: str) -> bool:
    low = command.lower().strip()
    if (
        low.endswith("?")
        or low.startswith(("explain ", "what is ", "what are ", "what was ", "who is ", "who was ", "who are ", "where is ", "when is ", "when was ", "why is ", "why does ", "why do ", "how does ", "how do ", "how to ", "how many ", "which ", "define ", "tell me about ", "difference between "))
    ):
        if not any(k in low for k in ("on my screen", "on the screen", "this webpage", "this page", "this code", "project architecture", "in my ", "my cpu", "my ram", "my battery", "my storage", "my system", "my tasks", "my notes", "my reminders", "my files", ".pdf", ".docx", ".txt", ".py", "time is it", "today's date", "the time", "the date")):
            return True
    if " and " in low or " then " in low:
        return False
    action_or_app_words = (
        "notepad", "word ", "powerpoint", "ppt", "excel", "accel", "spreadsheet", "pdf",
        "paint", "pycharm", "intellij", "calculator", "spotify", "youtube", "vs code", "vscode",
        "github", "chatgpt", "gmail", "calendar", "watchdog", "rag ",
        "timer", "alarm", "remind", "task", "note", "notes", "to-do", "todo",
        "remember", "open ", "close ", "click ", "tap ",
        "scroll ", "refresh", "reload", "go back", "go forward", "next tab", "previous tab",
        "search ", "google ", "restore ", "zoom ", "bookmark", "incognito",
        "move the mouse", "move mouse", "left click", "left-click", "right click", "right-click",
        "double click", "double-click", "press ", "select all", "copy ", "paste ", "cut ",
        "brightness", "brighter", "dimmer", "create ", "make ", "build ", "save ", "play ",
        "draw ", "screenshot", "minimize", "maximize", "switch ", "lock ", "volume", "mute",
        "pause", "next", "previous", "execute", "erase", "undo", "redo",
        "organize downloads", "folder", "downloads", "documents", "desktop",
        "recycle bin", "largest files", "recently modified", "restart", "reboot", "power off",
        "shut down", "shutdown", "laptop sleep", "sleep pc", "task manager", "start menu",
        "settings", "fullscreen", "skip forward", "go backward",
        "research ", "analyze ", "security ", "flashcards", "mock exam",
    )
    return not any(w in low for w in action_or_app_words)


def _needs_live_web(command: str) -> bool:
    low = command.lower()
    live_markers = (
        "chief minister", "prime minister", "president", "governor", "ceo",
        "who is ", "who won ", "current ", "currently", "today", "now",
        "latest", "recent", "news", "weather", "temperature", "price",
        "score", "match", "winner", "release date", "2025", "2026", "2027",
        "election", "cm of", "pm of", "update on", "new ",
        "how many", "districts", "states", "highest", "grossing", "collection",
        "largest", "tallest", "richest", "population", "record", "most ",
        "in india", "in the world", "top ", "best ",
    )
    return any(m in low for m in live_markers)


def _format_cloud_text(text: str) -> str:
    if not text:
        return ""
    cleaned = text.replace("<br>", "\n").replace("<br/>", "\n")
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", cleaned)
    cleaned = re.sub(r"\\\(|\\\)|\\\[|\\\]", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^\s*\|?[-:\s|]+\|\s*$", "", cleaned, flags=re.MULTILINE)

    out_lines = []
    for ln in cleaned.splitlines():
        s = ln.rstrip()
        if s.strip().startswith("|") and s.strip().endswith("|"):
            cells = [c.strip() for c in s.strip().strip("|").split("|") if c.strip()]
            s = " — ".join(cells) if cells else ""
        else:
            s = re.sub(r"^\s*[-*]\s+", "• ", s)
        out_lines.append(s)

    cleaned = "\n".join(out_lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _speech_text_for_reply(reply: str, command: str = "") -> str:
    if not reply:
        return ""
    if ("CPU:" in reply and "RAM:" in reply) or ("CPU usage" in reply and "Memory" in reply):
        return ""
    if reply.startswith("Full-stack Next.js"):
        return "Full-stack app built and opened in your browser."
    if reply.startswith("Website built:"):
        return "Website built and opened in your browser."

    cmd_clean = re.sub(r"^(?:can you|could you|please|now)\s+", "", (command or "").lower().strip(" .!?")).strip()
    if (
        cmd_clean in INSTANT_SILENT_COMMANDS
        or "quality" in cmd_clean
        or reply.startswith((
            "Typed in Notepad:", "Erased last", "Saved Notepad",
            "Opened new tab in Notepad", "Closed Notepad tab",
            "Saved and closed Notepad tab", "Moved to new line", "Cleared Notepad",
            "Brightness set to ", "Volume set to ", "Moved mouse ",
            "Left-clicked", "Right-clicked", "Double-clicked",
            "Pressed ", "Selected all", "Copied ", "Pasted ", "Cut ",
            "Undid ", "Redid ", "Minimized ", "Maximized ", "Restored ",
            "Closed ", "Switched ", "Scrolled ", "Went ", "Refreshed ",
            "Opened new tab", "Reopened ", "Zoomed ", "Reset zoom",
            "Skipped forward", "Entered fullscreen", "Exited fullscreen",
            "Showing desktop", "Opened Start menu", "Opened Task Manager",
            "Opened Windows Settings", "Opened Display Settings",
            "Opened Sound Settings", "Opened Network Settings",
            "Opened Bluetooth Settings",
        ))
    ):
        return ""

    body = reply.split("\n\nSources:\n")[0].strip()
    cmd_low = (command or "").lower().strip()
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]

    bullet_count = sum(1 for ln in lines if re.match(r"^(?:\d+[.)]|[-*•])\s+", ln))
    is_list_request = bool(re.search(r"\b(?:top\s+\d+|best\s+\d+|\d+\s+\w+|list\s+of)\b", cmd_low))
    if is_list_request or (bullet_count >= 4 and "explain" not in cmd_low):
        topic = re.sub(
            r"^(?:can you|could you|please|give me|tell me|show me|list|find|what are|what is|name)\s+",
            "",
            (command or "").strip(" .?!"),
            flags=re.IGNORECASE,
        ).strip()
        if topic:
            verb = "are" if any(w in topic.lower() for w in ("top ", "best ", "10 ", "100 ", "questions", "colleges", "cities", "ways", "tips")) else "is"
            return f"Here {verb} {topic}."
        return "Here is your list."

    spoken_lines = []
    has_formula = False
    has_link = False
    for ln in lines:
        low_ln = ln.lower()
        if low_ln.startswith(("formula:", "formulas:", "equation:")):
            has_formula = True
            continue
        if low_ln.startswith(("link:", "links:")) or "http://" in low_ln or "https://" in low_ln:
            has_link = True
            continue
        if re.search(r"(?:^|\s)[A-Za-z][A-Za-z0-9_]*\s*=\s*[^\n.;,]+", ln):
            has_formula = True
            ln = re.sub(r"(?:^|\s)[A-Za-z][A-Za-z0-9_]*\s*=\s*[^\n.;,]+", "", ln).strip()
        if ln:
            spoken_lines.append(ln.lstrip("• ").strip())

    spoken = re.sub(r"\s+", " ", " ".join(spoken_lines)).strip()
    if "explain" in cmd_low:
        final_speech = spoken[:600].strip()
    else:
        first_line = (lines[0] if lines else spoken).lstrip("?- ").strip()
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", first_line) if s.strip()]
        final_speech = (sentences[0] if sentences else first_line).strip()
        if len(final_speech) > 140:
            final_speech = final_speech[:137].rsplit(" ", 1)[0] + "."

    if has_formula and has_link:
        final_speech = f"{final_speech} Here are the formula and link.".strip()
    elif has_formula:
        final_speech = f"{final_speech} Here is the formula.".strip()
    elif has_link:
        final_speech = f"{final_speech} Here is the link.".strip()

    return final_speech


class MantisWorker(QThread):
    status_changed = Signal(str)
    audio_level = Signal(float)
    message_added = Signal(str, str)
    listening_stopped = Signal()
    cloud_message = Signal(str)
    hide_cloud_requested = Signal()
    show_console_requested = Signal()

    def __init__(self, initial_settings: dict | None = None):
        super().__init__()
        cfg = initial_settings or DEFAULT_SETTINGS
        self.listening_enabled = True
        self.awake_mode = False
        self.dictation_mode = False
        self.alive = True
        self.text_queue: queue.Queue[str] = queue.Queue()
        self.alert_queue: queue.Queue[str] = queue.Queue()
        self._browser = None
        self._tts = None
        self._llm_model = cfg.get("llm_model", "qwen2.5:3b")
        self._stt_model = cfg.get("stt_model", "base")
        self._wake_word = cfg.get("wake_word", "Hi bro")
        self._wake_pattern = _compile_wake_pattern(self._wake_word)
        self._brain_ref = None
        self._voice_ref = None
        self._last_user_cmd = ""
        self._last_reply = ""
        self._last_created_folder: Path | None = None
        self._pending_restricted_cmd: str = ""
        self._speech_aborted_at: float = 0.0

    def update_settings(self, cfg: dict) -> None:
        self._llm_model = cfg.get("llm_model", self._llm_model)
        self._stt_model = cfg.get("stt_model", self._stt_model)
        self._wake_word = cfg.get("wake_word", self._wake_word)
        self._wake_pattern = _compile_wake_pattern(self._wake_word)
        if self._brain_ref is not None:
            self._brain_ref.model = self._llm_model
        if self._voice_ref is not None and hasattr(self._voice_ref, "model_size"):
            self._voice_ref.model_size = self._stt_model

    def start_listening(self) -> None:
        self.listening_enabled = True
        self.awake_mode = True

    def stop_listening(self) -> None:
        self.awake_mode = False
        self.dictation_mode = False
        if self._tts:
            self._tts.stop()

    def stop_speech(self) -> None:
        self.listening_enabled = True
        self.awake_mode = True
        self._speech_aborted_at = time.monotonic()
        if self._tts:
            self._tts.stop()
            threading.Timer(0.15, self._tts.stop).start()
            threading.Timer(0.40, self._tts.stop).start()
        self.status_changed.emit("Listening")

    def submit_text(self, text: str) -> None:
        self.text_queue.put(text)

    def shutdown(self) -> None:
        self.listening_enabled = False
        self.dictation_mode = False
        self.alive = False
        if self._tts:
            self._tts.stop()

    def _load_backend(self):
        import config
        import pygetwindow as gw
        import requests
        from config import WAKE_WORD_VARIANTS
        from memory import MemoryManager
        from planner_tools import set_trigger_callback
        from speech_output import SpeechOutput
        from task_executor import (
            ALLOWED_APPS,
            browser,
            decrease_volume,
            get_all_tools,
            get_current_date,
            get_current_time,
            increase_volume,
            inspect_screen,
            next_song,
            open_application,
            open_folder,
            pause_or_resume_music,
            play_youtube,
            stop_music,
            system_action,
            toggle_mute,
            window_action,
        )

        self._browser = browser
        variants_pat = "|".join(re.escape(w) for w in WAKE_WORD_VARIANTS)
        openai_key = getattr(config, "OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY", "")).strip()
        gemini_key = getattr(config, "GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", "")).strip()
        groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
        api_session = requests.Session()
        api_disabled = {"openai": False, "gemini": False}

        if groq_key or gemini_key or openai_key:
            def _warm_apis():
                try:
                    if groq_key:
                        api_session.get(
                            "https://api.groq.com/openai/v1/models",
                            headers={"Authorization": f"Bearer {groq_key}"},
                            timeout=3,
                        )
                except Exception:
                    pass
            threading.Thread(target=_warm_apis, daemon=True).start()

        brain_holder = {"brain": None}

        def get_brain():
            if brain_holder["brain"] is None:
                from ai_brain import AIBrain

                b = AIBrain(model=self._llm_model, tools=get_all_tools())
                recent = memory.get_recent_history(limit=6)
                if recent:
                    b.messages.extend(recent)
                brain_holder["brain"] = b
                self._brain_ref = b
            return brain_holder["brain"]

        def active_ide() -> str:
            from intellij_control import get_intellij_window
            from pycharm_control import _get_pycharm_window

            active = gw.getActiveWindow()
            if active and active.title:
                t = active.title.lower()
                if "intellij" in t or ".java" in t:
                    return "intellij"
                if "pycharm" in t or ".py" in t:
                    return "pycharm"
            if get_intellij_window() and not _get_pycharm_window():
                return "intellij"
            return "pycharm"

        def clean_cmd(text: str) -> str:
            cleaned = text.strip()
            cleaned = self._wake_pattern.sub("", cleaned)
            cleaned = re.sub(rf"^.*?\b({variants_pat})\b[\s,.:!?]*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\bwhy\s*tea\b", "youtube", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\bchat\s*(?:gpt|gbt|jpt|cpt)\b", "chatgpt", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\bmantras\b", "mantis", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(?:pie|by|py)\s*charm\b", "pycharm", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(?:intelli\s*j|intelli\s*jay)\b", "intellij", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(
                r"\b(?:in|open|clear|save)\s+pain\b",
                lambda m: m.group(0).replace("pain", "paint").replace("Pain", "Paint"),
                cleaned,
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"\b(brightness|volume)\s+toto\b", r"\1 to 2", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(brightness|volume)\s+to\s+(?:to|too|tu)\b", r"\1 to 2", cleaned, flags=re.IGNORECASE)
            return cleaned.strip()

        def _fetch_news(query: str) -> list[str]:
            try:
                r = api_session.get(
                    "https://news.google.com/rss/search",
                    params={"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=2.0,
                )
                if r.status_code == 200:
                    root = ET.fromstring(r.content)
                    out = []
                    for item in root.findall(".//item")[:4]:
                        title = (item.findtext("title") or "").strip()
                        pub = (item.findtext("pubDate") or "").strip()
                        if title:
                            out.append(f"- [News {pub[:16]}] {title}")
                    return out
            except Exception:
                pass
            return []

        def _fetch_wiki(query: str) -> list[str]:
            try:
                clean_q = re.sub(
                    r"^(?:who is|who was|what is|what are|tell me about|explain|current|the)\s+",
                    "",
                    query.strip(" ?.!"),
                    flags=re.IGNORECASE,
                ).strip() or query
                r = api_session.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": clean_q,
                        "format": "json",
                        "srlimit": 3,
                    },
                    headers={"User-Agent": "MANTIS-AI/1.0"},
                    timeout=2.0,
                )
                if r.status_code == 200:
                    out = []
                    for hit in r.json().get("query", {}).get("search", []):
                        snip = re.sub(r"<[^>]+>", "", hit.get("snippet", "")).strip()
                        if snip:
                            out.append(f"- [Wikipedia: {hit.get('title', '')}] {snip}")
                    return out
            except Exception:
                pass
            return []

        def _fetch_web_context(query: str) -> str:
            with ThreadPoolExecutor(max_workers=2) as pool:
                f_news = pool.submit(_fetch_news, query)
                f_wiki = pool.submit(_fetch_wiki, query)
                lines = []
                try:
                    lines.extend(f_news.result(timeout=2.2))
                except Exception:
                    pass
                try:
                    lines.extend(f_wiki.result(timeout=2.2))
                except Exception:
                    pass
            if lines:
                return "\n\nLive web & news results (trust these over old training data):\n" + "\n".join(lines)
            return ""

        def fast_chat_reply(command: str, recent_history: list[dict]) -> str:
            today_str = datetime.now().strftime("%B %d, %Y")
            sys_prompt = (
                f"You are MANTIS, a sharp, accurate AI assistant like the latest ChatGPT. Today's date is {today_str}. "
                "Give a clear, direct, well-structured answer immediately with zero filler intro or fluff. "
                "Formatting rules for a clean chatbox: "
                "Use plain text with clean line breaks, short paragraphs, and '• ' bullet points or numbered lists (1., 2., 3.) when helpful. "
                "Do NOT use Markdown tables, # headings, ** asterisks, <br>, or LaTeX backslashes (use ×, ÷, ², √, → instead). "
                "When explaining a concept: write 3-4 crisp, natural sentences first (with no formulas or URLs inside them), and put 'Formula: ...' or 'Link: ...' on separate lines at the very end only if relevant. "
                "If asked for a specific count (e.g. top 10 or 100 items), output a clean numbered list."
            )
            use_web = _needs_live_web(command)
            is_big_list = bool(re.search(r"\b(?:[2-9]\d|\d{3,})\b", command))
            max_tok = 4096 if is_big_list else 2048

            if gemini_key and not api_disabled["gemini"]:
                try:
                    g_contents = []
                    for m in recent_history[-4:]:
                        role = "model" if m.get("role") == "assistant" else "user"
                        g_contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
                    g_contents.append({"role": "user", "parts": [{"text": command}]})
                    g_payload = {
                        "system_instruction": {"parts": [{"text": sys_prompt}]},
                        "contents": g_contents,
                        "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tok},
                    }
                    if use_web:
                        g_payload["tools"] = [{"google_search": {}}]
                    resp = api_session.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}",
                        headers={"Content-Type": "application/json"},
                        json=g_payload,
                        timeout=10,
                    )
                    if resp.status_code == 200:
                        cands = resp.json().get("candidates", [])
                        if cands:
                            parts = cands[0].get("content", {}).get("parts", [])
                            text_out = "".join(p.get("text", "") for p in parts).strip()
                            if text_out:
                                return _format_cloud_text(text_out)
                    elif resp.status_code in (401, 403, 404, 429):
                        api_disabled["gemini"] = True
                except Exception:
                    pass

            if openai_key and not api_disabled["openai"]:
                try:
                    input_items = [{"role": "system", "content": sys_prompt}]
                    input_items.extend(recent_history[-4:])
                    input_items.append({"role": "user", "content": command})
                    payload = {
                        "model": "gpt-4.1-mini",
                        "input": input_items,
                        "max_output_tokens": max_tok,
                        "temperature": 0.2,
                    }
                    if use_web:
                        payload["tools"] = [{"type": "web_search_preview"}]
                    resp = api_session.post(
                        "https://api.openai.com/v1/responses",
                        headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                        json=payload,
                        timeout=10,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        text_out = (data.get("output_text") or "").strip()
                        if not text_out:
                            parts = []
                            for item in data.get("output", []):
                                if item.get("type") == "message":
                                    for c in item.get("content", []):
                                        if c.get("type") == "output_text" and c.get("text"):
                                            parts.append(c["text"])
                            text_out = "\n".join(parts).strip()
                        if text_out:
                            return _format_cloud_text(text_out)
                    elif resp.status_code in (401, 403, 404, 429):
                        api_disabled["openai"] = True
                except Exception:
                    pass

            web_context = _fetch_web_context(command) if use_web else ""

            messages = [{"role": "system", "content": sys_prompt}]
            messages.extend(recent_history[-4:])
            messages.append({"role": "user", "content": command + web_context})

            if groq_key:
                for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
                    try:
                        payload = {
                            "model": model_name,
                            "messages": messages,
                            "max_tokens": max_tok,
                            "temperature": 0.2,
                        }
                        if "gpt-oss" in model_name:
                            payload["reasoning_effort"] = "low"
                        resp = api_session.post(
                            "https://api.groq.com/openai/v1/chat/completions",
                            headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                            json=payload,
                            timeout=8,
                        )
                        if resp.status_code == 200:
                            msg_obj = resp.json()["choices"][0]["message"]
                            content = (msg_obj.get("content") or "").strip()
                            if content:
                                return _format_cloud_text(content)
                            _CRASH_LOG.write(f"[GROQ {model_name} EMPTY_CONTENT]\n")
                        else:
                            _CRASH_LOG.write(f"[GROQ {model_name} {resp.status_code}] {resp.text[:300]}\n")
                    except Exception as g_err:
                        _CRASH_LOG.write(f"[GROQ {model_name} EXC] {g_err}\n")
                        continue

            try:
                api_session.get("http://127.0.0.1:11434/api/tags", timeout=0.5)
                import ollama
                resp = ollama.chat(
                    model=self._llm_model,
                    messages=messages,
                    keep_alive="30m",
                    options={"temperature": 0.2, "num_predict": 450, "num_ctx": 1024},
                )
                return _format_cloud_text(resp["message"]["content"].strip())
            except Exception as ol_err:
                _CRASH_LOG.write(f"[OLLAMA EXC] {ol_err}\n")
                return "Could not reach Groq or local Ollama right now. Check your internet connection or API key."

        def fast_route(command: str, allow_multi: bool = True) -> str | None:
            lower = command.lower().strip(" .!?")
            lower = re.sub(r"^(?:can you|could you|please|now)\s+", "", lower).strip()
            lower_np = re.sub(r"^(?:(?:hi|hey|ok|okay)\s+)?bro[\s,.:!?]+", "", lower).strip()

            # --- Category 12: Incomplete Command & Pronoun Guards ---
            if lower in {"set brightness", "set brightness to", "brightness", "brightness to"}:
                return "Tell me the brightness level, for example 'set brightness to 20%'."
            if lower in {"set volume", "set volume to"}:
                return "Tell me the volume level, for example 'set volume to 40%'."
            if lower in {
                "open", "open a", "open an", "open the",
                "close", "close the", "play", "search", "search for", "google",
                "create", "delete", "remove", "find", "list",
            }:
                return "Please finish the command—tell me what you want me to open, play, or search."

            if lower in {"open it", "open that", "open this", "open the folder"}:
                if self._last_created_folder is not None and self._last_created_folder.exists():
                    os.startfile(str(self._last_created_folder))
                    return f"Opened folder '{self._last_created_folder.name}'."
                return "Tell me what you want me to open."

            math_ans = _quick_math(lower)
            if math_ans is not None:
                return math_ans

            conv_ans = _quick_convert(lower)
            if conv_ans is not None:
                return conv_ans

            # --- Category 9: Fast Voice & Conversation Controls ---
            if lower in {"are you listening", "you listening", "can you hear me"}:
                return "Yes, I'm listening."
            if lower in {"what is your name", "what's your name", "who are you"}:
                return "I'm MANTIS, your personal AI assistant."
            if lower in {"what can you do", "help", "your features"}:
                return "I can control your laptop, browser, files, brightness, volume, media, apps, timers, notes, coding IDEs, and answer any question."
            if lower in {"can you understand my voice", "do you understand my voice"}:
                return "Yes, I can hear and understand your voice clearly."
            if lower in {"are you online", "check if online", "are you connected"}:
                from system_controls import get_system_info
                net = get_system_info("internet")
                stt_mode = "online en-IN" if (self._voice_ref and self._voice_ref.prefer_online_en_in) else "offline"
                return f"{net} (Speech mode: {stt_mode})."
            if lower in {"speak slowly", "talk slowly", "slower", "speak slower"}:
                return tts.set_rate("slow")
            if lower in {"speak faster", "talk faster", "speak fast", "faster"}:
                return tts.set_rate("fast")
            if lower in {"speak normally", "normal speed", "normal speech speed"}:
                return tts.set_rate("normal")
            if lower in {"speak louder", "talk louder", "louder voice"}:
                return increase_volume()
            if lower in {"speak softer", "speak quieter", "softer voice"}:
                return decrease_volume()
            if lower in {"what command did i just give you", "what did i just say", "last command", "my last command"}:
                return f"Your last command was: {self._last_user_cmd}." if self._last_user_cmd else "You haven't given a command yet."
            if lower in {"repeat", "repeat that", "repeat your last response", "repeat last response", "say that again"}:
                return self._last_reply or "I haven't responded yet."

            # --- Category 11: Fast Multi-Command Splitter ---
            _single_compound = (
                lower.startswith(("save and close", "open chrome and search", "open youtube and search", "open google and search"))
                or ("calculator" in lower and any(w in lower for w in ("calculate", "compute", "solve", "perform")))
                or any(k in lower for k in ("cpu and battery", "cpu and memory", "cpu and ram"))
            )
            if allow_multi and not _single_compound and (
                " and " in lower or " then " in lower or ", " in lower
            ):
                parts = [
                    p.strip(" .!?")
                    for p in re.split(r"\s*,\s*then\s+|\s+then\s+|\s*,\s*|\s+and\s+", command, flags=re.IGNORECASE)
                    if p.strip(" .!?")
                ]
                if len(parts) >= 2 and not _is_general_chat(command):
                    outputs = []
                    ctx_spotify = False
                    ctx_notepad = False
                    for idx, raw_step in enumerate(parts):
                        step = raw_step.strip()
                        step_low = step.lower()
                        if idx > 0 and step_low in {"github", "chatgpt", "youtube", "google", "gmail"}:
                            step = f"open {step}"
                            step_low = step.lower()
                        elif step_low in {"open it", "open that", "open this", "open the folder"} and self._last_created_folder is not None:
                            try:
                                os.startfile(str(self._last_created_folder))
                                outputs.append(f"Opened folder '{self._last_created_folder.name}'.")
                            except Exception as e:
                                outputs.append(f"Could not open folder: {e}")
                            continue
                        elif ctx_notepad and step_low.startswith("type "):
                            outputs.append(_notepad_type(step[5:].strip()))
                            continue
                        elif ctx_spotify and step_low in {"play music", "play", "play song"}:
                            from spotify_control import spotify_action
                            outputs.append(spotify_action("play"))
                            continue

                        res = fast_route(step, allow_multi=False)
                        if res is None:
                            from agent_core import AgentCore
                            res = _format_cloud_text(AgentCore(fallback_model=self._llm_model).run_task(step))
                        outputs.append(res)

                        if "spotify" in step_low and "open" in step_low:
                            ctx_spotify = True
                        if "notepad" in step_low and "open" in step_low:
                            ctx_notepad = True
                    return "\n".join(o for o in outputs if o)

            # --- Category 10: Notes, Timers, Reminders & To-Do Fast Routes ---
            if lower in {"create a note", "new note", "make a note", "save a note", "save note"}:
                return "Note ready. Say 'save note' followed by what you want to write."
            m_save_note = re.match(r"^(?:create|save|take|make|write)\s+(?:a\s+)?note(?:\s+(?:saying|about|that|:))?\s+(.+)$", command, flags=re.IGNORECASE)
            if m_save_note and "notepad" not in lower:
                from planner_tools import save_note
                return save_note(m_save_note.group(1).strip(" .!?"))
            if lower in {"read my notes", "read notes", "show my notes", "show notes", "list my notes", "list notes", "my notes"}:
                from planner_tools import read_notes
                return read_notes()
            m_del_note = re.match(r"^(?:delete|remove)\s+(?:the\s+|my\s+)?(?:last\s+)?note(?:\s+(?:matching|about)\s+(.+))?$", lower)
            if m_del_note:
                from planner_tools import delete_note
                return delete_note((m_del_note.group(1) or "").strip())

            m_timer = re.match(r"^(?:set\s+(?:a\s+)?)?timer\s+(?:for\s+)?(.+)$", lower)
            if m_timer:
                from planner_tools import set_timer
                return set_timer(m_timer.group(1).strip())
            if lower in {"list timers", "show timers", "active timers", "list active timers"}:
                from planner_tools import list_active_timers
                return list_active_timers()
            if lower in {"cancel all timers", "stop all timers", "clear timers"}:
                from planner_tools import cancel_all_timers
                return cancel_all_timers()

            m_del_rem = re.match(r"^(?:delete|remove|cancel)\s+(?:a\s+|the\s+)?(.*?)\s*reminders?$", lower)
            if m_del_rem:
                from planner_tools import delete_reminder
                return delete_reminder(m_del_rem.group(1).strip())
            if lower in {"show my reminders", "show reminders", "read my reminders", "list reminders", "my reminders"}:
                from planner_tools import list_reminders
                return list_reminders()
            m_rem = re.match(r"^(?:set\s+(?:a\s+)?)?reminder(?:\s+(?:for|to|about))?\s*(.*)$", lower)
            if m_rem:
                from planner_tools import add_reminder
                body = (m_rem.group(1) or "").strip()
                if not body or body == "tomorrow":
                    return add_reminder("Reminder", "tomorrow")
                if "tomorrow" in body:
                    txt = re.sub(r"\b(?:for\s+)?tomorrow\b", "", body).strip() or "Reminder"
                    return add_reminder(txt, "tomorrow")
                return add_reminder(body, "tomorrow")

            if lower in {"create a to-do list", "create a todo list", "create to-do list", "create todo list", "make a to-do list", "new to-do list"}:
                return "Your to-do list is ready. Say 'add task' followed by your task."
            if lower in {"add a task", "add task", "add a task to my to-do list", "add a task to my todo list"}:
                return "What task should I add? Say 'add task' followed by the task name."
            m_add_task = re.match(r"^add\s+(?:a\s+)?(?:task\s+)?(.+?)(?:\s+to\s+(?:my\s+)?to-?do(?:\s+list)?)?$", command, flags=re.IGNORECASE)
            if m_add_task and ("task" in lower or "to-do" in lower or "todo" in lower):
                from planner_tools import add_task
                title = re.sub(r"^(?:a\s+)?task\s+", "", m_add_task.group(1).strip(" .!?"), flags=re.IGNORECASE).strip()
                return add_task(title)
            if lower in {"show my pending tasks", "show pending tasks", "pending tasks", "my tasks", "show my tasks", "list tasks", "show to-do list", "show todo list", "read my to-do list"}:
                from planner_tools import list_tasks
                return list_tasks(include_done=False)
            m_done_task = re.match(r"^(?:mark|complete|finish)\s+(?:a\s+|the\s+)?(?:task\s+)?(.*?)(?:\s+as\s+(?:completed|complete|done))?$", lower)
            if m_done_task and ("task" in lower or "completed" in lower or "done" in lower):
                from planner_tools import complete_task
                q = m_done_task.group(1).strip()
                if q in {"a", "the", "task", "a task", "the task"}:
                    q = ""
                return complete_task(q)

            # --- Folder Create / Search / Missing File Guards ---
            m_mk_folder = re.match(
                r"^(?:create|make)\s+(?:a\s+)?(?:new\s+)?folder\s+(?:(?:named|called)\s+)?(.+?)(?:\s+(?:in|on)\s+(desktop|documents|downloads))?$",
                command,
                flags=re.IGNORECASE,
            )
            if m_mk_folder:
                fname = m_mk_folder.group(1).strip(" .!?\"'")
                loc = (m_mk_folder.group(2) or "desktop").lower()
                base = Path.home() / loc.capitalize()
                target_dir = base / fname
                target_dir.mkdir(parents=True, exist_ok=True)
                self._last_created_folder = target_dir
                return f"Created folder '{fname}' in {loc.capitalize()}."

            m_find_folder = re.match(r"^(?:search|find)\s+(?:for\s+)?(?:a\s+)?folder\s+(?:(?:named|called)\s+)?(.+)$", command, flags=re.IGNORECASE)
            if m_find_folder:
                q = m_find_folder.group(1).strip(" .!?\"'")
                found = _find_local_item(q, want_dir=True)
                if found:
                    return f"Found folder: {found}"
                return f"No folder found matching '{q}'."

            m_open_file = re.match(r"^open\s+(?:a\s+|the\s+)?file\s+(?:(?:named|called)\s+|that\s+doesn't\s+exist)?\s*(.*)$", lower)
            if m_open_file and ("file" in lower):
                q = m_open_file.group(1).strip(" .!?\"'")
                if not q or "doesn't exist" in lower or "doesnt exist" in lower:
                    return "File not found."
                found = _find_local_item(q, want_dir=False)
                if found:
                    os.startfile(str(found))
                    return f"Opened file '{found.name}'."
                return f"File '{q}' not found."

            if lower_np in {"open notepad", "launch notepad", "focus notepad"}:
                _focus_notepad(launch_if_missing=True)
                return "Opened Notepad."

            if lower_np in {"start writing", "start dictation", "dictate in notepad", "begin writing"}:
                _focus_notepad(launch_if_missing=True)
                self.dictation_mode = True
                return "Ready."

            if lower_np in {"open new tab in notepad", "new tab in notepad", "open new file in notepad"} or (
                lower_np in {"open new tab", "new tab", "open new file", "new file", "create new file"}
                and _find_notepad_hwnd() is not None
            ):
                return _notepad_new_tab()

            if lower_np in {"save and close", "save and close tab", "save and close the tab", "save file and close", "save the file and close", "save the file and close the tab"} and _find_notepad_hwnd() is not None:
                return _notepad_close_tab(save_first=True)

            if lower_np in {"close tab", "close the tab", "close this tab", "close notepad tab"} and _find_notepad_hwnd() is not None:
                return _notepad_close_tab(save_first=False)

            erase_words_match = re.match(r"^(?:delete|erase|remove)\s+(?:the\s+)?last\s+(?:(\w+)\s+)?words?$", lower_np)
            if erase_words_match:
                cnt = _parse_word_count(erase_words_match.group(1))
                if cnt is not None:
                    return _notepad_erase_last_word(cnt)

            if lower_np in {"clear the page", "clear page", "erase the page", "erase page", "clear all", "erase all", "clear notepad", "delete all"} and _find_notepad_hwnd() is not None:
                return _notepad_clear_all()

            if lower_np in {"new line", "next line"} and _find_notepad_hwnd() is not None:
                return _notepad_new_line()

            save_as_match = re.match(r"^save\s+(?:this\s+|the\s+)?(?:file\s+|notepad\s+)?as\s+(.+)$", lower_np)
            if save_as_match and _find_notepad_hwnd() is not None:
                return _notepad_save(save_as_match.group(1))

            if lower_np in {"save", "save file", "save the file", "save notepad", "save this", "save it"} and _find_notepad_hwnd() is not None:
                return _notepad_save("")

            # --- Mouse & Keyboard Controls ---
            if re.search(r"\bmouse(?:\s+pointer)?\b", lower) and any(w in lower for w in ("move", "center", "middle", "top", "bottom")):
                from screen_vision import screen_action
                if re.search(r"\btop[\s-]*left\b", lower):
                    return screen_action("mouse_top_left")
                if re.search(r"\bbottom[\s-]*right\b", lower):
                    return screen_action("mouse_bottom_right")
                return screen_action("mouse_center")
            if lower in {"press space", "hit space", "press spacebar", "spacebar"}:
                import pyautogui
                pyautogui.press("space")
                return "Pressed Space."
            if lower in {"left click", "left-click", "click", "single click"}:
                from screen_vision import screen_action
                return screen_action("left_click")
            if lower in {"right click", "right-click"}:
                from screen_vision import screen_action
                return screen_action("right_click")
            if lower in {"double click", "double-click"}:
                from screen_vision import screen_action
                return screen_action("double_click")
            if lower in {"press enter", "hit enter", "enter"}:
                from screen_vision import screen_action
                return screen_action("press_enter")
            if lower in {"press escape", "hit escape", "escape", "press esc"}:
                from screen_vision import screen_action
                return screen_action("press_escape")
            if lower in {"press tab", "hit tab"}:
                from screen_vision import screen_action
                return screen_action("press_tab")
            if lower in {"select all", "select all text", "select everything"}:
                from screen_vision import screen_action
                return screen_action("select_all")
            if lower in {"copy", "copy text", "copy selected text", "copy this", "copy that"}:
                from screen_vision import screen_action
                return screen_action("copy_text")
            if lower in {"paste", "paste text", "paste copied text", "paste it"}:
                from screen_vision import screen_action
                return screen_action("paste_text")
            if lower in {"cut", "cut text", "cut selected text", "cut this"}:
                from screen_vision import screen_action
                return screen_action("cut_text")
            if lower in {"undo", "undo the last action", "undo last action", "undo that"}:
                from screen_vision import screen_action
                return screen_action("undo_action")
            if lower in {"redo", "redo the last action", "redo last action", "redo that"}:
                from screen_vision import screen_action
                return screen_action("redo_action")

            # --- Volume % & Brightness Controls ---
            vol_pct_match = re.match(
                r"^(?:(?:set|keep|make|change|put)\s+)?(?:the\s+)?(?:system\s+)?volume(?:\s+(?:to|at|as))?\s+(.+)$",
                lower,
            )
            if vol_pct_match:
                val = _parse_pct_value(vol_pct_match.group(1))
                if val is not None:
                    from screen_vision import set_system_volume
                    return set_system_volume(val)
            if lower in {"set volume to maximum", "set volume to max", "max volume", "maximum volume", "full volume"}:
                from screen_vision import set_system_volume
                return set_system_volume(100)

            if "brightness" in lower:
                m_b_step = re.search(r"\b(?:by|to)\s+(.+)$", lower)
                if any(w in lower for w in ("increase", "raise", "turn up", "up", "higher", "more")):
                    step = _parse_pct_value(m_b_step.group(1)) if m_b_step else 10
                    from screen_vision import adjust_screen_brightness
                    return adjust_screen_brightness("up", step=step or 10)
                if any(w in lower for w in ("decrease", "reduce", "lower", "turn down", "down", "less", "dim")):
                    step = _parse_pct_value(m_b_step.group(1)) if m_b_step else 10
                    from screen_vision import adjust_screen_brightness
                    return adjust_screen_brightness("down", step=step or 10)
                if any(w in lower for w in ("max", "maximum", "full")):
                    from screen_vision import adjust_screen_brightness
                    return adjust_screen_brightness("max")
                if any(w in lower for w in ("min", "minimum")):
                    from screen_vision import adjust_screen_brightness
                    return adjust_screen_brightness("min")
                m_b_val = re.search(r"brightness(?:\s+(?:to|at|as))?\s+(.+)$", lower)
                if m_b_val:
                    val = _parse_pct_value(m_b_val.group(1))
                    if val is not None:
                        from screen_vision import adjust_screen_brightness
                        return adjust_screen_brightness(val)

            if lower in {"brighter", "screen brighter"}:
                from screen_vision import adjust_screen_brightness
                return adjust_screen_brightness("up", step=10)
            if lower in {"dimmer", "screen dimmer"}:
                from screen_vision import adjust_screen_brightness
                return adjust_screen_brightness("down", step=10)

            # --- Media Playback Controls ---
            if any(p in lower for p in ("skip forward", "forward 10", "jump forward")):
                from system_controls import media_action
                return media_action("skip_forward")
            if any(p in lower for p in ("go backward", "backward 10", "rewind 10", "skip backward")):
                from system_controls import media_action
                return media_action("skip_backward")
            if re.search(r"\b(?:exit|leave|close|off)\b.*\bfull\s*screen\b", lower):
                from screen_vision import _top_non_mantis_hwnd
                from system_controls import media_action
                _force_focus_hwnd(_top_non_mantis_hwnd())
                return media_action("exit_fullscreen")
            if re.search(r"\bfull\s*screen\b", lower):
                from screen_vision import _top_non_mantis_hwnd
                from system_controls import media_action
                _force_focus_hwnd(_top_non_mantis_hwnd())
                return media_action("fullscreen")

            # --- Power, Settings & Window Management ---
            if lower in {"open start menu", "open the start menu", "start menu"}:
                from system_controls import power_and_window_action
                return power_and_window_action("start_menu")
            if lower in {"open task manager", "task manager", "launch task manager"}:
                from system_controls import power_and_window_action
                return power_and_window_action("task_manager")
            if lower in {"minimize all windows", "minimize all"}:
                from system_controls import power_and_window_action
                return power_and_window_action("minimize_all")
            if lower in {"show desktop", "show the desktop", "show my desktop"}:
                from system_controls import power_and_window_action
                return power_and_window_action("show_desktop")
            if lower in {"open settings", "open windows settings", "settings"}:
                from system_controls import power_and_window_action
                return power_and_window_action("settings")
            if lower in {"open display settings", "display settings"}:
                from system_controls import power_and_window_action
                return power_and_window_action("display_settings")
            if lower in {"open sound settings", "sound settings", "audio settings"}:
                from system_controls import power_and_window_action
                return power_and_window_action("sound_settings")
            if lower in {"open network settings", "network settings", "wifi settings", "wi-fi settings"}:
                from system_controls import power_and_window_action
                return power_and_window_action("network_settings")
            if lower in {"open bluetooth settings", "bluetooth settings"}:
                from system_controls import power_and_window_action
                return power_and_window_action("bluetooth_settings")
            if lower in {"restart my laptop", "restart laptop", "restart computer", "restart pc", "restart", "reboot", "reboot laptop", "reboot pc"}:
                from system_controls import power_and_window_action
                return power_and_window_action("restart")
            if lower in {"shut down my laptop", "shutdown my laptop", "shut down laptop", "shutdown laptop", "shutdown pc", "shut down pc", "shut down", "shutdown", "power off", "turn off laptop"}:
                from system_controls import power_and_window_action
                return power_and_window_action("shutdown")
            if lower in {"put my laptop to sleep", "sleep laptop", "laptop sleep", "put laptop to sleep", "sleep pc", "pc sleep"}:
                from system_controls import power_and_window_action
                return power_and_window_action("sleep")

            # --- System Information (15 Checks) ---
            if any(p in lower for p in ("what is my cpu", "which cpu", "my processor model")):
                from system_controls import get_system_info
                return get_system_info("cpu_name")
            if any(p in lower for p in ("processor usage", "cpu usage")):
                from system_controls import get_system_info
                return get_system_info("cpu_usage")
            if "how much ram" in lower and ("have" in lower or "total" in lower):
                from system_controls import get_system_info
                return get_system_info("ram_total")
            if "ram" in lower and ("used" in lower or "using" in lower):
                from system_controls import get_system_info
                return get_system_info("ram_used")
            if "storage" in lower or "disk space" in lower:
                from system_controls import get_system_info
                return get_system_info("storage")
            if "battery" in lower and "charging" not in lower:
                from system_controls import get_system_info
                return get_system_info("battery")
            if "charging" in lower:
                from system_controls import get_system_info
                return get_system_info("charging")
            if "windows version" in lower:
                from system_controls import get_system_info
                return get_system_info("windows")
            if "computer name" in lower or "host name" in lower or "hostname" in lower:
                from system_controls import get_system_info
                return get_system_info("hostname")
            if any(w in lower for w in ("uptime", "up time", "boot time")) or ("how long" in lower and "running" in lower):
                from system_controls import get_system_info
                return get_system_info("uptime")
            if "internet connection" in lower or "connected to the internet" in lower:
                from system_controls import get_system_info
                return get_system_info("internet")
            if "network speed" in lower or "internet speed" in lower:
                from system_controls import get_system_info
                return get_system_info("network_speed")
            if "applications are running" in lower or "apps are running" in lower:
                from system_controls import get_system_info
                return get_system_info("running_apps")
            if "most resources" in lower or "consuming the most" in lower:
                from system_controls import get_system_info
                return get_system_info("top_resources")
            if any(p in lower for p in ("system information", "system info", "my system info")):
                from system_controls import get_system_info
                return get_system_info("summary")

            # --- Active Window Controls (before click_match) ---
            if re.match(r"^(?:minimize|minimise)(?:\s+(?:the|this|current|browser|chrome))?(?:\s+window)?$", lower):
                from screen_vision import screen_action
                return screen_action("win_minimize")
            if re.match(r"^(?:maximize|maximise)(?:\s+(?:the|this|current|browser|chrome))?(?:\s+window)?$", lower):
                from screen_vision import screen_action
                return screen_action("win_maximize")
            if re.match(r"^(?:restore|unmaximize)(?:\s+(?:the|this|current|browser|chrome))?(?:\s+window)?$", lower):
                from screen_vision import screen_action
                return screen_action("win_restore")
            if re.match(r"^close\s+(?:the|this|current)\s+window$|^close\s+window$", lower):
                from screen_vision import screen_action
                return screen_action("win_close")
            if lower in {"switch window", "next window", "switch between windows", "switch to previous window", "switch to the previous window", "switch app", "switch application"}:
                from screen_vision import screen_action
                return screen_action("win_switch")

            # --- Browser & Screen Controls (before click_match) ---
            if lower in {"scroll down", "page down", "scroll the page down"}:
                from screen_vision import screen_action
                return screen_action("scroll_down")
            if lower in {"scroll up", "page up", "scroll the page up"}:
                from screen_vision import screen_action
                return screen_action("scroll_up")
            if lower in {"scroll to top", "go to top", "top of page", "top of the page"}:
                from screen_vision import screen_action
                return screen_action("scroll_top")
            if lower in {"scroll to bottom", "go to bottom", "bottom of page", "bottom of the page"}:
                from screen_vision import screen_action
                return screen_action("scroll_bottom")
            if lower in {"go back", "back", "previous page", "navigate back"}:
                from screen_vision import screen_action
                return screen_action("go_back")
            if lower in {"go forward", "forward", "next page", "navigate forward"}:
                from screen_vision import screen_action
                return screen_action("go_forward")
            if lower in {"refresh", "refresh page", "refresh the page", "reload", "reload page", "reload the page"}:
                from screen_vision import screen_action
                return screen_action("refresh")
            if lower in {"next tab", "switch tab", "switch to next tab", "switch to the next tab"}:
                from screen_vision import screen_action
                return screen_action("next_tab")
            if lower in {"previous tab", "prev tab", "switch to previous tab", "switch to the previous tab"}:
                from screen_vision import screen_action
                return screen_action("prev_tab")
            tab_num_match = re.match(r"^(?:switch\s+to\s+|go\s+to\s+|open\s+)?(?:the\s+)?tab\s+(\d+|one|two|three|four|five|six|seven|eight)$", lower)
            if tab_num_match:
                tok = tab_num_match.group(1)
                num = tok if tok.isdigit() else str(SPOKEN_NUMS.get(tok, ""))
                if num:
                    from screen_vision import screen_action
                    return screen_action("switch_tab_num", num)
            if lower in {
                "open new tab", "open a new tab", "new tab",
                "add new tab", "add a new tab", "create tab", "create a new tab",
                "new browser tab", "open new browser tab",
            }:
                from screen_vision import screen_action
                return screen_action("new_tab")
            if lower in {"close tab", "close this tab", "close the tab", "close current tab", "close the current tab"}:
                from screen_vision import screen_action
                return screen_action("close_tab")
            if lower in {"reopen closed tab", "reopen tab", "restore closed tab", "restore tab"}:
                from screen_vision import screen_action
                return screen_action("reopen_tab")
            if lower in {"zoom in", "zoom in page"}:
                from screen_vision import screen_action
                return screen_action("zoom_in")
            if lower in {"zoom out", "zoom out page"}:
                from screen_vision import screen_action
                return screen_action("zoom_out")
            if lower in {"reset zoom", "normal zoom", "default zoom"}:
                from screen_vision import screen_action
                return screen_action("zoom_reset")
            if lower in {"open history", "browser history", "show history"}:
                from screen_vision import screen_action
                return screen_action("history")
            if lower in {"open browser downloads", "show downloads", "chrome downloads"}:
                from screen_vision import screen_action
                return screen_action("downloads_tab")
            if lower in {"open bookmarks", "show bookmarks"}:
                from screen_vision import screen_action
                return screen_action("bookmarks")
            if lower in {"bookmark this page", "bookmark page", "add bookmark"}:
                from screen_vision import screen_action
                return screen_action("bookmark_page")
            if lower in {"open incognito", "incognito mode", "new incognito window"}:
                from screen_vision import screen_action
                return screen_action("incognito")

            # --- Google / YouTube / Image Search ---
            yt_search_match = re.match(
                r"^(?:open\s+(?:chrome|youtube)\s+and\s+)?search\s+(?:youtube\s+(?:for\s+)?|(?:for\s+)?(.+?)\s+(?:on|in)\s+youtube)(.*)$",
                lower,
            )
            if yt_search_match:
                q = (yt_search_match.group(1) or yt_search_match.group(2) or "").strip()
                if q:
                    browser.open_url(f"https://www.youtube.com/results?search_query={quote_plus(q)}")
                    return f"Searching YouTube for {q}."

            img_search_match = re.match(
                r"^(?:open\s+chrome\s+and\s+)?search\s+(?:for\s+)?(?:images?\s+(?:of|for)\s+(.+)|(.+?)\s+images?)$",
                lower,
            )
            if img_search_match:
                q = (img_search_match.group(1) or img_search_match.group(2) or "").strip()
                if q:
                    browser.open_url(f"https://www.google.com/search?tbm=isch&q={quote_plus(q)}")
                    return f"Searching Google Images for {q}."

            google_search_match = re.match(
                r"^(?:(?:open\s+(?:chrome|google|browser)\s+and\s+)?search(?:\s+(?:in|on)\s+(?:google|chrome))?(?:\s+for)?|google(?:\s+search)?(?:\s+for)?)\s+(.+?)(?:\s+(?:in|on)\s+(?:google|chrome))?$",
                lower,
            )
            if google_search_match:
                q = google_search_match.group(1).strip()
                if q:
                    browser.open_url(f"https://www.google.com/search?q={quote_plus(q)}")
                    return f"Searching Google for {q}."

            if lower in {"open gmail", "open my gmail", "check gmail"}:
                browser.open_url("https://mail.google.com")
                return "Opened Gmail."
            if lower in {"open github", "github"}:
                browser.open_url("https://github.com")
                return "Opened GitHub."
            m_radio = re.match(r"^(?:turn|switch)\s+(on|off)\s+(?:the\s+)?(bluetooth|wi-?fi)$|^(enable|disable)\s+(?:the\s+)?(bluetooth|wi-?fi)$", lower)
            if m_radio:
                import subprocess
                state = "On" if (m_radio.group(1) or m_radio.group(3)) in ("on", "enable") else "Off"
                kind = "Bluetooth" if "blue" in (m_radio.group(2) or m_radio.group(4)) else "Wi-Fi"
                ps = f"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($op, $t) {{ $m = $asTask.MakeGenericMethod($t); $task = $m.Invoke($null, @($op)); $task.Wait(); $task.Result }}
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime] | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$r = $radios | Where-Object {{ $_.Kind -eq '{ 'Bluetooth' if kind == 'Bluetooth' else 'WiFi' }' }} | Select-Object -First 1
if ($r) {{ Await ($r.SetStateAsync([Windows.Devices.Radios.RadioState]::{state})) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null; Write-Output '{kind} turned {state.lower()}.' }}
"""
                try:
                    out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=6).strip()
                    if out:
                        return out
                except Exception:
                    pass
                from system_controls import power_and_window_action
                return power_and_window_action("bluetooth_settings" if kind == "Bluetooth" else "network_settings")

            m_gpt_search = re.match(
                r"^(?:open\s+chat\s*gpt(?:\s+in\s+chrome)?\s+and\s+)?(?:search|ask)\s+(?:chat\s*gpt\s+(?:for|about)?\s*(.+)|(.+?)\s+(?:in|on)\s+chat\s*gpt)$",
                lower,
            )
            if m_gpt_search:
                q = (m_gpt_search.group(1) or m_gpt_search.group(2) or "").strip()
                if q:
                    browser.open_url(f"https://chatgpt.com/?q={quote_plus(q)}")
                    return f"Searching ChatGPT for {q}."

            if re.match(r"^(?:open\s+)?chat\s*gpt(?:\s+in\s+chrome)?$", lower):
                browser.open_url("https://chatgpt.com")
                return "Opened ChatGPT."

            # --- Click / Open Links on Screen ---
            click_match = re.match(
                r"^(?:open|click|press|tap)\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+on\s+(?:the|my)\s+screen)?$",
                lower,
            )
            if click_match and (
                "on the screen" in lower
                or "on my screen" in lower
                or lower.startswith(("click ", "tap "))
                or bool(re.search(r"\b(?:link|button|tab|result|icon|option)\b", lower))
            ):
                target_el = re.sub(r"\s+(?:link|button)$", "", click_match.group(1)).strip()
                from screen_vision import click_target_on_screen
                return click_target_on_screen(target_el or click_match.group(1))

            if any(k in lower for k in ["on my screen", "on the screen", "this error", "error message", "explain this webpage", "explain this page", "fix this code"]):
                return inspect_screen(command)

            if any(p in lower for p in ["erase everything", "erase all", "erase the page", "erase page", "clear paint", "clear the paint", "clear canvas", "clear the canvas", "clear everything", "clear page", "clear the page"]):
                from paint_control import paint_tool_action
                return paint_tool_action("clear")

            if lower in {"open intellij", "launch intellij", "open java compiler", "open the java compiler", "launch java compiler"}:
                from intellij_control import open_or_focus_intellij
                return open_or_focus_intellij()
            if lower in {"close intellij", "close java compiler", "close the java compiler"}:
                from intellij_control import close_intellij
                return close_intellij()
            if lower in {"close java file", "close the java file", "close java"}:
                from intellij_control import close_java_file_in_intellij
                return close_java_file_in_intellij()
            if lower in {"open new java file", "new java file", "create new java file", "create java file"}:
                from intellij_control import new_java_file_in_intellij
                return new_java_file_in_intellij("")

            java_file_match = re.match(r"^(?:open\s+new|create|make|new)\s+(?:a\s+)?java\s+(?:file|class)\s+(?:called\s+|named\s+)?([a-zA-Z0-9_\-.]+)(?:\s+in\s+(?:intellij|java compiler))?$", lower)
            if java_file_match:
                from intellij_control import new_java_file_in_intellij
                return new_java_file_in_intellij(java_file_match.group(1))

            java_code_match = re.match(r"^write\s+(?:a\s+)?java\s+code\s+(?:for|to|of)\s+(.+?)(?:\s+in\s+(?:intellij|java compiler))?$", lower)
            if java_code_match:
                from intellij_control import write_code_in_intellij
                return write_code_in_intellij(java_code_match.group(1))

            if lower in {"open pycharm", "launch pycharm", "open python compiler", "open the python compiler", "open compiler", "launch python compiler"}:
                from pycharm_control import open_or_focus_pycharm
                return open_or_focus_pycharm()
            if lower in {"close pycharm", "close python compiler", "close the python compiler", "close compiler"}:
                from pycharm_control import close_pycharm
                return close_pycharm()
            if lower in {"close python file", "close the python file", "close file", "close the file", "close tab", "close this file"}:
                if active_ide() == "intellij":
                    from intellij_control import close_java_file_in_intellij
                    return close_java_file_in_intellij()
                from pycharm_control import close_python_file_in_pycharm
                return close_python_file_in_pycharm()
            if lower in {"execute", "execute code", "execute the code", "execute it", "run", "run it", "run the code", "run code", "run this code", "run file", "run the file", "run program"}:
                if active_ide() == "intellij":
                    from intellij_control import run_code_in_intellij
                    return run_code_in_intellij()
                from pycharm_control import run_code_in_pycharm
                return run_code_in_pycharm()
            if lower in {"erase", "erase it", "erase code", "erase the code", "clear", "clear code", "clear the code", "clear python", "clear java"}:
                if active_ide() == "intellij":
                    from intellij_control import clear_intellij_editor
                    return clear_intellij_editor()
                from pycharm_control import clear_pycharm_editor
                return clear_pycharm_editor()
            if lower in {"open new python file", "new python file", "create new python file", "create python file"}:
                from pycharm_control import new_python_file_in_pycharm
                return new_python_file_in_pycharm("")

            pycharm_file_match = re.match(r"^(?:open\s+new|create|make|new)\s+(?:a\s+)?python\s+file\s+(?:called\s+|named\s+)?([a-zA-Z0-9_\-.]+)(?:\s+in\s+(?:pycharm|python compiler))?$", lower)
            if pycharm_file_match:
                from pycharm_control import new_python_file_in_pycharm
                return new_python_file_in_pycharm(pycharm_file_match.group(1))

            pycharm_code_match = re.match(r"^write\s+(?:a\s+)?(?:python\s+)?code\s+(?:for|to|of)\s+(.+?)(?:\s+in\s+(?:pycharm|python compiler))?$", lower)
            if pycharm_code_match:
                task = pycharm_code_match.group(1)
                if active_ide() == "intellij" and "python" not in lower:
                    from intellij_control import write_code_in_intellij
                    return write_code_in_intellij(task)
                from pycharm_control import write_code_in_pycharm
                return write_code_in_pycharm(task)

            if lower in {"open paint", "open ms paint", "open microsoft paint", "open pain"}:
                from paint_control import open_or_focus_paint
                return open_or_focus_paint()
            if lower in {"open new file", "new file", "open new page", "new page", "create new file"}:
                from paint_control import paint_tool_action
                return paint_tool_action("new_file")
            if lower in {"undo in paint", "undo paint"}:
                from paint_control import paint_tool_action
                return paint_tool_action("undo")
            if lower in {"redo in paint", "redo paint"}:
                from paint_control import paint_tool_action
                return paint_tool_action("redo")
            if any(p in lower for p in ["increase brush size", "increase pencil size", "increase the brush size", "increase the pencil size", "bigger brush", "bigger pencil"]):
                from paint_control import change_brush_size
                return change_brush_size("increase")
            if any(p in lower for p in ["decrease brush size", "decrease pencil size", "reduce brush size", "reduce pencil size", "smaller brush", "smaller pencil"]):
                from paint_control import change_brush_size
                return change_brush_size("decrease")

            fill_match = re.match(r"^(?:colou?r|paint|fill)\s+(?:it|this|the\s+\w+)?\s*(?:with|in)?\s*(.+?)(?:\s+colou?r)?$", lower)
            if fill_match:
                from paint_control import COLOR_RGB, fill_with_color
                if fill_match.group(1).strip() in COLOR_RGB:
                    return fill_with_color(fill_match.group(1).strip())

            save_paint_match = re.match(r"^save\s+(?:the\s+)?(?:paint|painting|drawing|file)(?:\s+as\s+(.+))?$", lower)
            if save_paint_match:
                from paint_control import save_paint
                return save_paint(save_paint_match.group(1) or "")

            draw_match = re.match(r"^(?:draw|dry)\s+(?:a\s+|an\s+|the\s+)?(.+?)(?:\s+in\s+paint)?$", lower)
            if draw_match:
                from paint_control import draw_in_paint
                return draw_in_paint(draw_match.group(1))

            word_match = re.match(r"^(?:create|make|write)\s+(?:a\s+)?word\s+(?:document|doc|file)\s+(?:about|on|for)\s+(.+)$", lower)
            if word_match:
                from document_writer import create_word_document
                return create_word_document(word_match.group(1))

            notepad_ai_match = re.match(r"^write\s+(?:an?\s+(?:essay|paragraph|note|letter|story|article)\s+(?:about|on)\s+|about\s+)(.+?)\s+in\s+notepad$", lower)
            if notepad_ai_match:
                from document_writer import write_in_notepad
                return write_in_notepad(notepad_ai_match.group(1), generate_with_ai=True)

            notepad_direct_match = re.match(r"^(?:write|type)\s+in\s+notepad\s+(.+)$", command, flags=re.IGNORECASE)
            if notepad_direct_match:
                from document_writer import write_in_notepad
                return write_in_notepad(notepad_direct_match.group(1), generate_with_ai=False)

            is_build_verb = bool(re.match(r"^(?:build|create|make|develop)\b", lower))
            fullstack_keywords = (
                "full stack", "fullstack", "full-stack", "nextjs", "next.js", "supabase",
                "complete", "working", "clone", "replica", "database", "auth", "login",
                "backend", "social media", "e-commerce", "ecommerce", "saas", "dashboard",
            )
            if is_build_verb and any(k in lower for k in fullstack_keywords):
                from fullstack_builder_agent import build_fullstack_app
                return build_fullstack_app(command)

            write_dictate_match = re.match(r"^(?:write|dictate)\s+(.+)$", command, flags=re.IGNORECASE)
            if write_dictate_match and _find_notepad_hwnd() is not None:
                return _notepad_type(write_dictate_match.group(1))

            web_build_match = re.match(
                r"^(?:build|create|make|develop)\s+(?:a\s+|an\s+)?(.+?\b(?:website|web\s*app|landing\s+page|portfolio|clone|replica)\b.*)$",
                lower,
            )
            if web_build_match:
                from web_builder_agent import build_website
                return build_website(command)

            if "calculator" in lower:
                m_calc_app = re.search(r"(?:open\s+calculator\s+and\s+(?:perform|calculate|compute|solve)|(?:perform|calculate|compute|solve))\s+(.+?)(?:\s+in\s+calculator)?$", lower)
                if m_calc_app and m_calc_app.group(1).strip() != "calculator":
                    from windows_control import calculate_in_calculator
                    return calculate_in_calculator(m_calc_app.group(1).replace("in calculator", "").strip())

            if lower.startswith("type "):
                from windows_control import type_text
                return type_text(command[5:].strip())

            if lower in {"open spotify", "launch spotify", "focus spotify"}:
                from spotify_control import open_or_focus_spotify
                return open_or_focus_spotify()
            if lower in {"close spotify", "exit spotify", "quit spotify", "stop spotify"}:
                from spotify_control import _is_spotify_running, close_spotify
                if not _is_spotify_running():
                    return "Spotify is not running."
                return close_spotify()
            sp_play_match = re.match(r"^play\s+(.+?)\s+(?:on|in)\s+spotify$", lower)
            if sp_play_match:
                from spotify_control import play_in_spotify
                return play_in_spotify(sp_play_match.group(1))

            norm_q = re.sub(r"(\d+)\s+p\b", r"\1p", lower)
            def _yt_window_ready() -> tuple[int, str]:
                import win32gui
                from screen_vision import _top_non_mantis_hwnd
                h = _top_non_mantis_hwnd()
                title = win32gui.GetWindowText(h).lower() if h else ""
                if "youtube" not in title and not browser.has_youtube_open():
                    return 0, "Open a YouTube video first."
                _force_focus_hwnd(h)
                return h, ""

            def _yt_open_quality_menu() -> str:
                from screen_vision import click_target_on_screen
                sw = ctypes.windll.user32.GetSystemMetrics(0)
                sh = ctypes.windll.user32.GetSystemMetrics(1)
                ctypes.windll.user32.SetCursorPos(sw // 2, int(sh * 0.45))
                time.sleep(0.1)
                ctypes.windll.user32.SetCursorPos(sw // 2 + 15, int(sh * 0.45))
                time.sleep(0.15)
                r1 = click_target_on_screen("the gear-shaped Settings icon in the bottom-right bar of the YouTube video player")
                if "not found" in r1.lower() or "could not" in r1.lower():
                    return f"Could not click YouTube Settings gear ({r1})."
                time.sleep(0.45)
                r2 = click_target_on_screen("Quality option inside the YouTube player settings popup menu")
                if "not found" in r2.lower() or "could not" in r2.lower():
                    return f"Opened Settings, but could not click Quality ({r2})."
                time.sleep(0.45)
                return "OK"

            m_sel_q = re.search(r"\b(144|240|360|480|720|1080|1440|2160|4k|2k|auto)\s*p?\b", norm_q)
            if m_sel_q and (
                re.fullmatch(r"(?:select|choose|pick|click|set)?\s*(?:the\s+)?(?:144|240|360|480|720|1080|1440|2160|4k|2k|auto)\s*p?(?:\s+quality)?", norm_q)
                or "quality" in norm_q
            ):
                h, err = _yt_window_ready()
                if err:
                    return err
                q_tok = m_sel_q.group(1)
                q_label = "2160p" if q_tok == "4k" else ("1440p" if q_tok == "2k" else (q_tok if q_tok == "auto" else f"{q_tok}p"))
                res_q = browser.set_quality(q_label)
                if res_q and ("9222" in res_q or "remote debugging" in res_q.lower()):
                    from screen_vision import click_target_on_screen
                    if any(w in norm_q for w in ("set", "change", "switch", "make")) and "quality" in norm_q:
                        menu_res = _yt_open_quality_menu()
                        if menu_res != "OK":
                            return menu_res
                    res_click = click_target_on_screen(f"the '{q_label}' resolution option inside the YouTube Quality popup menu")
                    if ("not found" in res_click.lower() or "could not" in res_click.lower()) and q_tok in {"144", "240", "360"}:
                        import pyautogui
                        pyautogui.scroll(-300)
                        time.sleep(0.35)
                        res_click = click_target_on_screen(f"the '{q_label}' resolution option inside the YouTube Quality popup menu")
                    if "not found" in res_click.lower() or "could not" in res_click.lower():
                        return f"Could not select {q_label} ({res_click})."
                    return f"Set YouTube quality to {q_label}."
                return res_q

            if "quality" in norm_q and any(w in norm_q for w in ("open", "show", "menu", "display")):
                h, err = _yt_window_ready()
                if err:
                    return err
                menu_res = _yt_open_quality_menu()
                if menu_res != "OK":
                    return menu_res
                return "Opened YouTube Quality menu—say 'select 1080p' or any available quality."
            qual_match = re.search(r"(?:change|set|switch|make)\s+(?:the\s+)?(?:video\s+)?quality\s+(?:to\s+|as\s+)?(\d+p|4k|2k|hd|auto)", norm_q)
            if not qual_match:
                qual_match = re.match(r"^(\d+p|4k|2k)$", norm_q)
            if qual_match:
                res_q = browser.set_quality(qual_match.group(1))
                if res_q and ("9222" in res_q or "remote debugging" in res_q.lower()):
                    from screen_vision import _top_non_mantis_hwnd, click_target_on_screen
                    h = _top_non_mantis_hwnd()
                    _force_focus_hwnd(h)
                    sw = ctypes.windll.user32.GetSystemMetrics(0)
                    sh = ctypes.windll.user32.GetSystemMetrics(1)
                    ctypes.windll.user32.SetCursorPos(sw // 2, sh // 2)
                    time.sleep(0.25)
                    click_target_on_screen("Settings gear icon on YouTube player")
                    time.sleep(0.45)
                    click_target_on_screen("Quality")
                    time.sleep(0.45)
                    return click_target_on_screen(qual_match.group(1))
                return res_q

            if lower in {
                "on subtitles", "on subtitle", "subtitles on", "subtitle on",
                "turn on subtitles", "turn on subtitle", "enable subtitles",
                "captions on", "on captions", "turn on captions",
            }:
                return browser.set_subtitles(True)
            if lower in {
                "off subtitles", "of subtitles", "off subtitle", "of subtitle",
                "subtitles off", "subtitle off", "subtitles of",
                "turn off subtitles", "turn of subtitles", "turn off subtitle",
                "disable subtitles", "captions off", "off captions", "of captions", "turn off captions",
            }:
                return browser.set_subtitles(False)
            if lower in {"toggle subtitles", "subtitles", "subtitle", "captions"}:
                return browser.set_subtitles(None)

            for act, prefix in [("minimize", "minimize "), ("maximize", "maximize "), ("close", "close "), ("switch", "switch to ")]:
                if lower.startswith(prefix):
                    target_win = lower[len(prefix):].strip()
                    if target_win and target_win not in {"youtube", "music", "spotify", "cloud"}:
                        return window_action(act, target_win)

            if "screenshot" in lower or "screen shot" in lower:
                return system_action("screenshot")
            if any(k in lower for k in ["cpu", "battery", "memory usage", "ram usage", "system status"]):
                return system_action("status")
            if lower in {"lock computer", "lock the computer", "lock my laptop", "lock screen"}:
                return system_action("lock")
            if lower in {"list open windows", "list windows", "what windows are open"}:
                return window_action("list")

            match_nth = re.search(r"play\s+(?:the\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th)\s+video", lower)
            if match_nth:
                res_nth = browser.play_video_by_index(ORDINAL_MAP[match_nth.group(1)])
                if res_nth and ("remote debugging" in res_nth.lower() or "9222" in res_nth):
                    from screen_vision import click_target_on_screen
                    return click_target_on_screen(f"the {match_nth.group(1)} video thumbnail")
                return res_nth

            from spotify_control import _is_spotify_running, spotify_action
            yt_open = browser.has_youtube_open()
            if lower in {"pause", "pause music", "pause the music", "pause the song", "pause video", "pause the video", "resume", "resume music", "resume the song", "resume the video"}:
                return pause_or_resume_music() if yt_open else (spotify_action("pause") if _is_spotify_running() else pause_or_resume_music())
            if lower in {"next", "next song", "skip", "skip song", "skip to the next song", "next video"}:
                return next_song() if yt_open else (spotify_action("next") if _is_spotify_running() else next_song())
            if lower in {"previous", "previous song", "prev song", "previous track", "previous video"}:
                return browser.previous_video() if yt_open else spotify_action("previous")
            if lower in {"stop music", "stop the music", "stop playing", "stop the song", "stop video", "stop the video", "close youtube"}:
                return stop_music() if (yt_open or "youtube" in lower or "video" in lower) else spotify_action("pause")

            if any(phrase in lower for phrase in ["increase volume", "increase the volume", "volume up", "turn up the volume", "louder"]):
                return increase_volume()
            if any(phrase in lower for phrase in ["reduce volume", "reduce the volume", "decrease volume", "decrease the volume", "volume down", "turn down the volume", "quieter"]):
                return decrease_volume()
            if lower in {"mute", "mute volume", "mute the volume", "mute system", "mute the system", "mute audio"}:
                from screen_vision import set_system_volume
                return set_system_volume(0)
            if lower in {"unmute", "unmute volume", "unmute the volume", "unmute system", "unmute the system", "unmute audio"}:
                from screen_vision import set_system_volume
                return set_system_volume(50)

            if lower.startswith("play "):
                on_yt = bool(re.search(r"\s+(?:on|in)\s+youtube$", lower))
                song_query = re.sub(r"^play\s+", "", lower)
                song_query = re.sub(r"\s+(?:on|in)\s+youtube$", "", song_query).strip()
                if song_query:
                    is_video_req = on_yt or any(w in song_query for w in ("trailer", "teaser", "video", "movie", "shorts", "podcast", "review", "gameplay"))
                    if not is_video_req and _is_spotify_running() and not yt_open:
                        from spotify_control import play_in_spotify
                        return play_in_spotify(song_query)
                    return play_youtube(song_query)

            if lower.startswith("open "):
                target = re.sub(r"^open\s+(my\s+)?", "", lower)
                target_clean = re.sub(r"\s+folder$", "", target).strip()
                if target in {"yt", "youtube"}:
                    return browser.open_url("https://www.youtube.com")
                if target == "google":
                    return browser.open_url("https://www.google.com")
                if target in {"vs code", "vscode", "visual studio code", "code"}:
                    return _open_vscode()
                if target_clean in {"downloads", "documents", "desktop", "pictures", "music"}:
                    return open_folder(target_clean)
                if target in ALLOWED_APPS:
                    return open_application(target)
                from advanced_automation import open_any_installed_app
                dyn_res = open_any_installed_app(target)
                if dyn_res is not None:
                    return dyn_res

            if lower in {"what time is it", "what's the time", "tell me the time", "tell me the current time", "what is the current time", "current time"}:
                return f"The current time is {get_current_time()}."
            if lower in {"what is today's date", "what's the date", "today's date", "tell me today's date", "what is the date today", "what day is it"}:
                return f"Today is {get_current_date()}."

            # --- File & Folder Fast Routes ---
            if lower in {"open recycle bin", "recycle bin", "show recycle bin"}:
                from file_manager import open_recycle_bin
                return open_recycle_bin()

            m_list = re.match(r"^list\s+(?:the\s+)?files\s+in\s+(?:my\s+)?(.+?)(?:\s+folder)?$", lower)
            if m_list:
                from file_manager import list_files
                return list_files(m_list.group(1).strip())

            if re.search(r"\bsearch\b.*\bpdf\b", lower):
                from file_manager import search_files
                return search_files(".pdf", "home")
            if re.search(r"\bsearch\b.*\bpython\b", lower):
                from file_manager import search_files
                return search_files(".py", "home")

            m_largest = re.match(r"^(?:find|show|list)\s+(?:the\s+)?largest\s+files(?:\s+in\s+(?:my\s+)?(.+?)(?:\s+folder)?)?$", lower)
            if m_largest:
                from file_manager import find_largest_files
                return find_largest_files((m_largest.group(1) or "downloads").strip())

            m_recent = re.match(r"^(?:find|show|list)\s+(?:the\s+)?recently\s+modified\s+files(?:\s+in\s+(?:my\s+)?(.+?)(?:\s+folder)?)?$", lower)
            if m_recent:
                from file_manager import find_recent_files
                return find_recent_files((m_recent.group(1) or "documents").strip())

            if _is_general_chat(command):
                return None

            # --- Modular Capability Routers ---
            from background_watchdog import handle_watchdog_command
            wd_res = handle_watchdog_command(command)
            if wd_res is not None:
                return wd_res

            from cloud_connectors import handle_cloud_command
            cc_res = handle_cloud_command(command)
            if cc_res is not None:
                return cc_res

            from local_rag import handle_rag_command
            rag_res = handle_rag_command(command)
            if rag_res is not None:
                return rag_res

            from level4_capabilities import handle_level4_command
            l4_res = handle_level4_command(command)
            if l4_res is not None:
                return l4_res

            from pro_capabilities import handle_pro_command
            pro_res = handle_pro_command(command)
            if pro_res is not None:
                return pro_res

            from file_and_pdf_intelligence import handle_file_pdf_command
            fpi_res = handle_file_pdf_command(command)
            if fpi_res is not None:
                return fpi_res

            from advanced_automation import handle_advanced_command
            adv_res = handle_advanced_command(command, browser=browser, fast_route_fn=fast_route)
            if adv_res is not None:
                return adv_res

            from mantis_hub import handle_extended_command
            ext_res = handle_extended_command(command)
            if ext_res is not None:
                return ext_res

            # --- Category 12: Missing App Guard ---
            if lower.startswith(("open ", "launch ")):
                target = re.sub(r"^(?:open|launch)\s+(?:an?\s+|the\s+)?", "", lower).strip()
                return f"I couldn't find an application or item named '{target}'."

            return None

        memory = MemoryManager()
        tts = SpeechOutput()
        self._tts = tts

        set_trigger_callback(self.alert_queue.put)
        from background_watchdog import start_watchdog
        start_watchdog(self.alert_queue.put)
        return memory, tts, get_brain, clean_cmd, fast_route, fast_chat_reply

    def run(self) -> None:
        import pythoncom

        pythoncom.CoInitialize()
        try:
            self.status_changed.emit("Loading...")

            backend_state = {}
            backend_ready = threading.Event()

            def _bg_load():
                try:
                    backend_state["data"] = self._load_backend()
                except Exception as exc:
                    backend_state["error"] = exc
                finally:
                    backend_ready.set()

            threading.Thread(target=_bg_load, daemon=True).start()

            from config import PREFER_ONLINE_EN_IN
            from voice_engine import VoiceEngine

            voice = VoiceEngine(model_size=self._stt_model, prefer_online_en_in=PREFER_ONLINE_EN_IN)
            self._voice_ref = voice
            self.status_changed.emit("Standby")
            self.message_added.emit("MANTIS", "Standby mode active.")

            def ensure_backend():
                backend_ready.wait()
                if "error" in backend_state:
                    raise backend_state["error"]
                return backend_state["data"]

            def enter_standby() -> None:
                _, tts, _, _, _, _ = ensure_backend()
                tts.stop()
                self.awake_mode = False
                self.dictation_mode = False
                self.status_changed.emit("Standby")
                self.hide_cloud_requested.emit()
                self.message_added.emit("MANTIS", f"Standby mode. Say '{self._wake_word}' when you need me.")
                tts.speak("Okay, say Hi bro when you need me.")

            def handle_dictation_phrase(raw_phrase: str) -> None:
                text = (raw_phrase or "").strip()
                if not text:
                    return
                if text.lower().strip(" .!?") in MUTE_STANDBY_PHRASES:
                    enter_standby()
                    return
                cmd_norm = _strip_control_fillers(text)

                if cmd_norm in STANDBY_PHRASES:
                    enter_standby()
                    return
                if cmd_norm in {"stop writing", "stop dictation", "done writing", "finish writing", "end dictation"}:
                    self.dictation_mode = False
                    _, tts, _, _, _, _ = ensure_backend()
                    self.message_added.emit("MANTIS", "Stopped writing.")
                    tts.speak("Stopped writing.")
                    return
                if cmd_norm in {"open new tab", "new tab", "open new file", "new file", "open new tab in notepad", "open new file in notepad"}:
                    _notepad_new_tab()
                    return
                if cmd_norm in {"save and close", "save and close tab", "save and close the tab", "save file and close", "save the file and close", "save the file and close the tab"}:
                    _notepad_close_tab(save_first=True)
                    return
                if cmd_norm in {"close tab", "close the tab", "close this tab", "close notepad tab"}:
                    _notepad_close_tab(save_first=False)
                    return
                m_erase = re.match(r"^(?:delete|erase|remove)\s+(?:the\s+)?last\s+(?:(\w+)\s+)?words?$", cmd_norm)
                if m_erase:
                    cnt = _parse_word_count(m_erase.group(1))
                    if cnt is not None:
                        _notepad_erase_last_word(cnt)
                        return
                if cmd_norm in {"clear the page", "clear page", "erase the page", "erase page", "erase all", "clear all", "clear notepad", "erase everything", "delete all"}:
                    _notepad_clear_all()
                    return
                if cmd_norm in {"new line", "next line", "press enter"}:
                    _notepad_new_line()
                    return
                m_save_as = re.match(r"^save\s+(?:this\s+|the\s+)?(?:file\s+|notepad\s+)?as\s+(.+)$", cmd_norm)
                if m_save_as:
                    _notepad_save(m_save_as.group(1))
                    return
                if cmd_norm in {"save", "save file", "save the file", "save notepad", "save this", "save it"}:
                    _notepad_save("")
                    return

                _notepad_type(text)

            def process_cmd(raw_text: str, from_voice: bool = False) -> None:
                memory, tts, get_brain, clean_cmd, fast_route, fast_chat_reply = ensure_backend()
                raw_norm = (raw_text or "").lower().strip(" .!?")
                if raw_norm in MUTE_STANDBY_PHRASES:
                    enter_standby()
                    return

                command = clean_cmd(raw_text) if from_voice else raw_text.strip()
                if not command:
                    return

                normalized = _strip_control_fillers(command)
                if normalized in DISMISS_CLOUD_PHRASES:
                    tts.stop()
                    self.hide_cloud_requested.emit()
                    return
                if normalized in {"stop speaking", "stop talking", "be quiet", "quiet"}:
                    tts.stop()
                    return
                if normalized in {"switch to text mode", "text mode"}:
                    tts.stop()
                    self.listening_enabled = False
                    self.awake_mode = False
                    self.dictation_mode = False
                    self.listening_stopped.emit()
                    self.show_console_requested.emit()
                    self.message_added.emit("MANTIS", "Switched to text mode.")
                    return
                if normalized in {"switch to voice mode", "voice mode"}:
                    self.listening_enabled = True
                    self.awake_mode = True
                    self.status_changed.emit("Listening")
                    self.message_added.emit("MANTIS", "Switched to voice mode.")
                    self.cloud_message.emit("Switched to voice mode.")
                    tts.speak("Switched to voice mode.")
                    return
                if normalized in {"say goodbye", "goodbye", "bye", "bye mantis"}:
                    self.message_added.emit("MANTIS", "Goodbye! Say Hey MANTIS whenever you need me.")
                    self.cloud_message.emit("Goodbye! Say Hey MANTIS whenever you need me.")
                    tts.speak("Goodbye! Say Hey MANTIS whenever you need me.")
                    self.awake_mode = False
                    self.status_changed.emit("Standby")
                    return
                if normalized in STANDBY_PHRASES:
                    enter_standby()
                    return
                if normalized in QUIT_PHRASES:
                    tts.stop()
                    self.listening_enabled = False
                    self.awake_mode = False
                    self.dictation_mode = False
                    self.hide_cloud_requested.emit()
                    self.message_added.emit("MANTIS", "Voice paused.")
                    tts.speak("Pausing voice.")
                    self.listening_stopped.emit()
                    return

                if self.dictation_mode:
                    handle_dictation_phrase(command)
                    return

                if normalized in {"emergency stop", "stop everything", "abort all"}:
                    self._pending_restricted_cmd = ""
                    tts.stop()
                    self.awake_mode = False
                    self.status_changed.emit("Standby")
                    self.message_added.emit("MANTIS", "Emergency stop activated. Returned to Standby.")
                    return

                approved_now = False
                if normalized in {"approve", "confirm", "yes approve", "confirm action"} and self._pending_restricted_cmd:
                    command = self._pending_restricted_cmd
                    normalized = _strip_control_fillers(command)
                    self._pending_restricted_cmd = ""
                    approved_now = True
                elif normalized in {"cancel", "deny", "abort"} and self._pending_restricted_cmd:
                    self._pending_restricted_cmd = ""
                    self.message_added.emit("MANTIS", "Restricted action cancelled.")
                    self.cloud_message.emit("Restricted action cancelled.")
                    return

                from security_firewall import evaluate_command
                fw_decision, fw_msg = evaluate_command(command, approved=approved_now)
                if fw_decision == "BLOCK":
                    self.message_added.emit("MANTIS", fw_msg)
                    self.cloud_message.emit(fw_msg)
                    tts.speak(fw_msg)
                    return
                if fw_decision == "ASK":
                    self._pending_restricted_cmd = command
                    self.message_added.emit("MANTIS", fw_msg)
                    self.cloud_message.emit(fw_msg)
                    tts.speak("Approval required. Say approve or cancel.")
                    return

                if normalized in {"repeat that action", "repeat last action", "repeat the last action", "do that again", "do it again", "repeat action"}:
                    if not self._last_user_cmd:
                        self.message_added.emit("MANTIS", "No previous action to repeat.")
                        self.cloud_message.emit("No previous action to repeat.")
                        return
                    command = self._last_user_cmd
                    normalized = _strip_control_fillers(command)

                self.status_changed.emit("Thinking")
                self.audio_level.emit(0.45)

                faulthandler.dump_traceback_later(15, repeat=False, file=_CRASH_LOG)
                try:
                    reply = fast_route(command)
                    if reply is None:
                        if _is_general_chat(command):
                            reply = fast_chat_reply(command, memory.get_recent_history(limit=4))
                        else:
                            from agent_core import AgentCore
                            reply = _format_cloud_text(
                                AgentCore(fallback_model=self._llm_model).run_task(command)
                            )
                except Exception as cmd_err:
                    _CRASH_LOG.write(f"\n[CMD ERROR]\n{traceback.format_exc()}\n")
                    _CRASH_LOG.flush()
                    reply = f"Error: {cmd_err}"

                finally:
                    faulthandler.cancel_dump_traceback_later()

                if normalized not in {"what command did i just give you", "what did i just say", "last command", "my last command", "repeat", "repeat that", "repeat your last response", "repeat last response", "say that again"}:
                    self._last_user_cmd = command
                    self._last_reply = reply

                memory.save_turn("user", command)
                memory.save_turn("assistant", reply)

                self.status_changed.emit("Completed")
                self.audio_level.emit(0.85)
                self.message_added.emit("MANTIS", reply)
                self.cloud_message.emit(reply)

                spoken_reply = _speech_text_for_reply(reply, command)
                if spoken_reply and (time.monotonic() - self._speech_aborted_at) > 1.5:
                    try:
                        tts.speak(spoken_reply)
                    except Exception as tts_err:
                        self.message_added.emit("SYSTEM", f"TTS error: {tts_err}")

                self.audio_level.emit(0.05)

            while self.alive:
                if backend_ready.is_set() and "data" in backend_state:
                    try:
                        alert_msg = self.alert_queue.get_nowait()
                        _, tts, _, _, _, _ = ensure_backend()
                        self.message_added.emit("MANTIS", alert_msg)
                        self.cloud_message.emit(alert_msg)
                        tts.speak(alert_msg)
                        continue
                    except queue.Empty:
                        pass

                try:
                    typed = self.text_queue.get_nowait()
                    process_cmd(typed, from_voice=False)
                    self.status_changed.emit("Listening" if self.awake_mode else "Standby")
                    continue
                except queue.Empty:
                    pass

                if self.listening_enabled:
                    if self.dictation_mode:
                        self.status_changed.emit("Listening")
                        voice.listen_dictation_stream(
                            on_phrase=handle_dictation_phrase,
                            stop_check=lambda: (
                                (not self.alive)
                                or (not self.listening_enabled)
                                or (not self.dictation_mode)
                                or (not self.text_queue.empty())
                            ),
                            on_level=self.audio_level.emit,
                            silence_duration=0.24,
                            max_record_seconds=3.0,
                        )
                        continue

                    self.status_changed.emit("Listening" if self.awake_mode else "Standby")
                    listen_fn = voice.listen if self.awake_mode else voice.listen_for_wake_word
                    spoken = listen_fn(
                        max_wait_seconds=30.0,
                        stop_check=lambda: (
                            (not self.alive)
                            or (not self.listening_enabled)
                            or (not self.text_queue.empty())
                            or (not self.alert_queue.empty())
                        ),
                        on_level=self.audio_level.emit,
                    )
                    if not spoken or not self.listening_enabled:
                        continue

                    low_spoken = _strip_control_fillers(spoken)
                    if low_spoken in DISMISS_CLOUD_PHRASES:
                        self.hide_cloud_requested.emit()
                        continue

                    if not self.awake_mode:
                        print(f"[Standby heard] {spoken!r}")
                        if self._wake_pattern.search(spoken):
                            self.awake_mode = True
                            self.status_changed.emit("Listening")
                            self.message_added.emit("YOU", spoken)
                            remainder = self._wake_pattern.sub("", spoken).strip(" ,.!?")
                            if remainder:
                                process_cmd(remainder, from_voice=True)
                            else:
                                _, tts, _, _, _, _ = ensure_backend()
                                self.message_added.emit("MANTIS", "Hi boss!")
                                self.cloud_message.emit("Hi boss!")
                                tts.speak("Hi boss!")
                        continue

                    self.message_added.emit("YOU", spoken)
                    process_cmd(spoken, from_voice=True)
                else:
                    self.status_changed.emit("Idle")
                    time.sleep(0.1)
        except Exception as exc:
            err_txt = traceback.format_exc()
            _CRASH_LOG.write(f"\n[WORKER ERROR]\n{err_txt}\n")
            _CRASH_LOG.flush()
            self.message_added.emit("SYSTEM", f"Worker error: {exc}")
        finally:
            if self._browser is not None:
                try:
                    self._browser.close()
                except Exception:
                    pass
            pythoncom.CoUninitialize()


def main() -> None:
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "MANTIS_AI_SINGLE_INSTANCE_MUTEX")
    if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        sys.exit(0)

    def _log_unhandled(exc_type, exc_value, exc_tb):
        msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        _CRASH_LOG.write(f"\n[UNHANDLED]\n{msg}\n")
        _CRASH_LOG.flush()
        print(msg, flush=True)

    sys.excepthook = _log_unhandled
    threading.excepthook = lambda args: _log_unhandled(args.exc_type, args.exc_value, args.exc_traceback)

    saved_cfg = _load_settings()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    orb = FloatingOrbWindow()
    orb.show()
    app.processEvents()

    win = MantisWindow()
    cloud = ThoughtCloudPopup()
    win.llm_model = saved_cfg["llm_model"]
    win.stt_model = saved_cfg["stt_model"]
    win.wake_word = saved_cfg["wake_word"]
    win.auto_rotate = bool(saved_cfg["auto_rotate"])
    win.set_listening_ui(True)

    start_idx = next((i for i, th in enumerate(THEMES) if th["name"] == saved_cfg["theme"]), 0)
    theme_state = {"current": start_idx, "bag": []}

    def _apply_theme_idx(idx: int):
        theme_state["current"] = idx
        t = THEMES[idx]
        orb.set_theme(t)
        win.set_theme(t)
        cloud.set_theme(t)

    _apply_theme_idx(start_idx)

    def _rotate_theme():
        if not theme_state["bag"]:
            bag = [i for i in range(len(THEMES)) if i != theme_state["current"]]
            random.shuffle(bag)
            theme_state["bag"] = bag
        _apply_theme_idx(theme_state["bag"].pop(0))

    theme_timer = QTimer()
    theme_timer.setInterval(2 * 60 * 1000)
    theme_timer.timeout.connect(_rotate_theme)
    if saved_cfg["auto_rotate"]:
        theme_timer.start()

    worker = MantisWorker(initial_settings=saved_cfg)

    def _on_settings_updated(payload: dict):
        _save_settings(payload)
        worker.update_settings(payload)
        idx = next((i for i, th in enumerate(THEMES) if th["name"] == payload.get("theme")), theme_state["current"])
        _apply_theme_idx(idx)
        theme_state["bag"] = []
        if payload.get("auto_rotate", True):
            theme_timer.start()
        else:
            theme_timer.stop()

    win.settings_updated.connect(_on_settings_updated)

    worker.status_changed.connect(win.set_status)
    worker.status_changed.connect(orb.set_status)
    worker.audio_level.connect(win.orb.set_audio_level)
    worker.audio_level.connect(orb.set_audio_level)
    worker.message_added.connect(win.append_message)
    worker.listening_stopped.connect(lambda: win.set_listening_ui(False))

    def show_cloud(text: str):
        cloud.show_message(text, orb.geometry(), duration_ms=86400000)
        cloud._hide_timer.stop()

    def hide_cloud():
        if worker._tts:
            worker._tts.stop()
        cloud._hide_timer.stop()
        cloud._close_cloud()

    worker.cloud_message.connect(show_cloud)
    worker.hide_cloud_requested.connect(hide_cloud)

    win.start_requested.connect(worker.start_listening)
    win.stop_requested.connect(worker.stop_listening)
    win.text_submitted.connect(worker.submit_text)

    last_toggle = {"t": 0.0}

    def show_console():
        win.setWindowState((win.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        win.show()
        win.raise_()
        win.activateWindow()

    def toggle_console():
        now = time.monotonic()
        if now - last_toggle["t"] < 0.35:
            return
        last_toggle["t"] = now
        if win.isVisible():
            win.hide()
        else:
            show_console()

    worker.show_console_requested.connect(show_console)
    orb.toggle_full_window.connect(toggle_console)
    orb.quit_requested.connect(app.quit)

    ctypes.windll.user32.RegisterHotKey(None, HOTKEY_TOGGLE_ID, MOD_CONTROL | MOD_ALT, VK_M)
    ctypes.windll.user32.RegisterHotKey(None, HOTKEY_STOP_SPEECH_ID, MOD_CONTROL, VK_SPACE)
    hotkey_filter = HotkeyFilter(toggle_console, worker.stop_speech)
    app.installNativeEventFilter(hotkey_filter)

    m_held = {"down": False}

    def _poll_hotkeys():
        ctrl = bool(_u32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        alt = bool(_u32.GetAsyncKeyState(VK_MENU) & 0x8000)
        m_down = bool(_u32.GetAsyncKeyState(VK_M) & 0x8000)
        if ctrl and alt and m_down:
            if not m_held["down"]:
                m_held["down"] = True
                toggle_console()
        else:
            m_held["down"] = False

        if ctrl and (_u32.GetAsyncKeyState(VK_SPACE) & 0x8000):
            if not stop_poll._sp_down:
                stop_poll._sp_down = True
                worker.stop_speech()
        else:
            stop_poll._sp_down = False

    stop_poll = QTimer()
    stop_poll._sp_down = False
    stop_poll.setInterval(25)
    stop_poll.timeout.connect(_poll_hotkeys)
    stop_poll.start()

    worker.start()

    exit_code = app.exec()
    ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_TOGGLE_ID)
    ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_STOP_SPEECH_ID)
    stop_poll.stop()
    theme_timer.stop()
    worker.shutdown()
    if not worker.wait(4000):
        os._exit(exit_code)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()