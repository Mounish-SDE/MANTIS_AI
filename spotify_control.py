import ctypes
import os
import subprocess
import time

import pyautogui
import win32con
import win32gui
import win32process

pyautogui.PAUSE = 0.02

KEYEVENTF_KEYUP = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
IDLE_TITLES = {"", "spotify", "spotify free", "spotify premium"}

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


def _set_clipboard(text: str) -> None:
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


def _press_vk(vk_code: int, times: int = 1) -> None:
    for _ in range(max(1, times)):
        _u32.keybd_event(vk_code, 0, 0, 0)
        _u32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def _get_exe_name(pid: int) -> str:
    handle = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        size = ctypes.c_uint(260)
        if _k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        _k32.CloseHandle(handle)
    return ""


def _find_spotify_hwnd() -> int | None:
    found = None

    def enum_cb(hwnd, _):
        nonlocal found
        if found or not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if _get_exe_name(pid) == "spotify.exe":
            found = hwnd

    win32gui.EnumWindows(enum_cb, None)
    return found


def _is_spotify_running() -> bool:
    return _find_spotify_hwnd() is not None


def _focus_hwnd(hwnd: int) -> None:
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
    except Exception:
        pass


def open_or_focus_spotify() -> str:
    hwnd = _find_spotify_hwnd()
    if hwnd:
        _focus_hwnd(hwnd)
        return "Focused Spotify."

    os.startfile("spotify:")
    for _ in range(35):
        time.sleep(0.15)
        hwnd = _find_spotify_hwnd()
        if hwnd:
            _focus_hwnd(hwnd)
            break
    return "Opened Spotify."


def close_spotify() -> str:
    if not _is_spotify_running():
        return "Spotify is not running."
    subprocess.run(["taskkill", "/F", "/IM", "Spotify.exe"], capture_output=True)
    return "Closed Spotify."


def _try_quick_play(hwnd: int | None, query: str, modal_wait: float, wait_results: float) -> None:
    if hwnd:
        _focus_hwnd(hwnd)
        time.sleep(0.10)
    _set_clipboard(query)
    pyautogui.hotkey("ctrl", "k")
    time.sleep(modal_wait)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("backspace")
    pyautogui.hotkey("ctrl", "v")
    time.sleep(wait_results)
    pyautogui.hotkey("shift", "enter")


def _wait_for_track(query: str, prev_title: str, timeout: float = 1.8) -> bool:
    tokens = [t.lower() for t in query.split() if len(t) > 2]
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = _find_spotify_hwnd()
        if hwnd:
            title = win32gui.GetWindowText(hwnd).strip()
            low = title.lower()
            if low not in IDLE_TITLES:
                if any(tok in low for tok in tokens) or title != prev_title:
                    return True
        time.sleep(0.15)
    return False


def play_in_spotify(song_query: str) -> str:
    query = (song_query or "").strip()
    if not query:
        _press_vk(VK_MEDIA_PLAY_PAUSE, 1)
        return "Toggled Spotify playback."

    hwnd = _find_spotify_hwnd()
    cold_start = hwnd is None
    if cold_start:
        os.startfile("spotify:")
        for _ in range(45):
            time.sleep(0.12)
            hwnd = _find_spotify_hwnd()
            if hwnd:
                break
        if hwnd:
            time.sleep(2.3)

    prev_title = win32gui.GetWindowText(hwnd).strip() if hwnd else ""
    _try_quick_play(
        hwnd,
        query,
        modal_wait=0.45 if cold_start else 0.22,
        wait_results=0.80 if cold_start else 0.65,
    )

    if not _wait_for_track(query, prev_title, timeout=1.8):
        hwnd = _find_spotify_hwnd() or hwnd
        _try_quick_play(hwnd, query, modal_wait=0.35, wait_results=0.85)

    return f"Playing {query} on Spotify."


def spotify_action(action: str) -> str:
    act = (action or "").strip().lower()
    if act in ("pause", "resume", "play", "play_pause"):
        _press_vk(VK_MEDIA_PLAY_PAUSE, 1)
        return "Toggled Spotify play/pause."
    if act in ("next", "skip"):
        _press_vk(VK_MEDIA_NEXT_TRACK, 1)
        return "Skipped to next song on Spotify."
    if act in ("previous", "prev", "back"):
        _press_vk(VK_MEDIA_PREV_TRACK, 1)
        return "Went to previous song on Spotify."
    if act in ("volume_up", "up", "louder"):
        _press_vk(VK_VOLUME_UP, 4)
        return "Increased volume."
    if act in ("volume_down", "down", "quieter"):
        _press_vk(VK_VOLUME_DOWN, 4)
        return "Decreased volume."
    if act in ("mute", "unmute"):
        _press_vk(VK_VOLUME_MUTE, 1)
        return "Toggled mute."
    return f"Unknown Spotify action '{action}'."