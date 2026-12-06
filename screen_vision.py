import base64
import ctypes
import json
import os
import re
import subprocess
import time
from pathlib import Path

import ollama
import pyautogui
import pygetwindow as gw
import requests

import config


TEMP_SCREENSHOT = Path(__file__).parent / "_temp_screen.png"
_SESSION = requests.Session()
_k32 = ctypes.windll.kernel32
_u32 = ctypes.windll.user32


def _active_window_title() -> str:
    try:
        win = gw.getActiveWindow()
        return (win.title or "").strip() if win else ""
    except Exception:
        return ""


def _activate_window(win) -> bool:
    if not win:
        return False
    try:
        import win32con
        import win32gui
        import win32process

        hwnd = getattr(win, "_hWnd", None)
        if not hwnd:
            win.activate()
            time.sleep(0.12)
            return True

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
        time.sleep(0.12)
        return True
    except Exception:
        try:
            win.activate()
            time.sleep(0.12)
            return True
        except Exception:
            return False


def _vision_via_groq(image_bytes: bytes, prompt: str, json_mode: bool = False) -> str:
    groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
    if not groq_key:
        return ""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    for model_name in (
        "qwen/qwen3.8-27b",
        "meta-llama/llama-4-scout-17b-16e-instruct",
    ):
        try:
            payload = {
                "model": model_name,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        ],
                    }
                ],
                "max_tokens": 500,
                "temperature": 0.1,
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            resp = _SESSION.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=15,
            )
            if resp.status_code == 200:
                out = (resp.json()["choices"][0]["message"].get("content") or "").strip()
                if out:
                    return out
        except Exception:
            continue
    return ""


def analyze_screen(question: str = "What is currently on my screen?") -> str:
    """
    Captures the current screen on demand and analyzes it using Groq Vision (with local moondream fallback).
    """
    try:
        active_title = _active_window_title()
        img = pyautogui.screenshot()
        img.thumbnail((1280, 720))
        img.save(str(TEMP_SCREENSHOT), format="PNG")
        image_bytes = TEMP_SCREENSHOT.read_bytes()

        q_lower = question.lower()
        if any(word in q_lower for word in ["error", "code", "fix", "bug", "read", "ocr", "text"]):
            prompt = f"Active window: '{active_title}'. Read the visible text, code, or error message and answer concisely: {question}"
        else:
            prompt = f"Active window: '{active_title}'. Describe concisely what application, webpage, and content is currently visible on this screen."

        answer = _vision_via_groq(image_bytes, prompt)
        if not answer:
            response = ollama.chat(
                model=getattr(config, "OLLAMA_VISION_MODEL", "moondream"),
                messages=[{"role": "user", "content": prompt, "images": [image_bytes]}],
                keep_alive="2m",
                options={"temperature": 0.2, "num_predict": 150},
            )
            answer = (response.message.content or "").strip()

        if not answer:
            return f"Screen captured (active window: '{active_title}'), but vision returned empty."
        return f"[Active: {active_title}] {answer}" if active_title else answer
    except Exception as exc:
        return f"Screen analysis failed: {exc}"
    finally:
        if TEMP_SCREENSHOT.exists():
            TEMP_SCREENSHOT.unlink()


def verify_screen_state(expected: str) -> str:
    """
    Verifies whether an expected application, webpage, or UI state is currently visible on screen.
    """
    exp = (expected or "").strip()
    if not exp:
        return "Please specify what to verify on screen."
    title = _active_window_title()
    if title and exp.lower() in title.lower():
        return f"Verified on screen: active window '{title}' matches '{exp}'."
    return analyze_screen(f"Check if '{exp}' is visible and loaded properly. Answer YES or NO first, then explain briefly.")


def _click_via_cdp(target: str) -> str | None:
    try:
        r = _SESSION.get("http://127.0.0.1:9222/json/version", timeout=0.4)
        if r.status_code != 200:
            return None
        from playwright.sync_api import sync_playwright

        words = [w for w in re.split(r"\s+", target.lower().strip()) if w]
        if not words:
            return None
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
            for ctx in browser.contexts:
                for page in ctx.pages:
                    links = page.locator("a, button")
                    count = min(links.count(), 150)
                    for i in range(count):
                        el = links.nth(i)
                        if not el.is_visible():
                            continue
                        txt = (el.inner_text() or "").strip()
                        href = (el.get_attribute("href") or "").strip()
                        combined = f"{txt} {href}".lower()
                        if all(w in combined for w in words) or "".join(words) in combined.replace(" ", ""):
                            el.click()
                            return f"Clicked '{txt or href}' in Chrome."
    except Exception:
        pass
    return None


def _find_visible_browser_window():
    try:
        for win in gw.getAllWindows():
            title = (win.title or "").lower()
            if win.visible and not win.isMinimized and any(
                b in title for b in ("google chrome", "microsoft edge", "brave", "mozilla firefox", "opera")
            ):
                return win
    except Exception:
        pass
    return None


def _pick_target_window():
    win = None
    try:
        active = gw.getActiveWindow()
        if active and active.title and "mantis" not in active.title.lower():
            win = active
    except Exception:
        pass
    if win is None:
        win = _find_visible_browser_window()
    if win is None:
        try:
            for w in gw.getAllWindows():
                t = (w.title or "").strip()
                if w.visible and not w.isMinimized and t and "mantis" not in t.lower():
                    win = w
                    break
        except Exception:
            pass
    return win


def _open_link_via_browser_find(label: str) -> str | None:
    if not label or len(label.strip()) < 2:
        return None
    win = _find_visible_browser_window()
    if not win:
        return None
    try:
        _activate_window(win)
        pyautogui.hotkey("ctrl", "home")
        time.sleep(0.08)
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.1)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.write(label.strip(), interval=0.01)
        time.sleep(0.1)
        pyautogui.press("enter")
        time.sleep(0.1)
        pyautogui.press("escape")
        time.sleep(0.1)
        pyautogui.press("enter")
        return f"Opened '{label.strip()}' in browser."
    except Exception:
        return None


def click_target_on_screen(target: str) -> str:
    """Finds and clicks a visible link, button, or UI element matching target on the screen."""
    clean = (target or "").strip()
    if not clean:
        return "Tell me what to click on the screen."

    cdp_res = _click_via_cdp(clean)
    if cdp_res:
        return cdp_res

    try:
        screen_w, screen_h = pyautogui.size()
        img = pyautogui.screenshot()
        img.thumbnail((1600, 900))
        img.save(str(TEMP_SCREENSHOT), format="PNG")
        image_bytes = TEMP_SCREENSHOT.read_bytes()

        prompt = (
            f"Find the clickable hyperlink, button, tab, or UI element matching '{clean}'. "
            "Match flexibly across spaces, hyphens, or minor speech-to-text differences "
            "(for example, 'similar web' matches 'Similarweb', 'you tube' matches 'YouTube'). "
            "IMPORTANT: Target the actual clickable link (e.g. blue/underlined link text), "
            "NOT a plain non-clickable heading next to it. "
            "Give the center position as percentages of the full image width and height (0 to 100). "
            'Return ONLY a JSON object: {"found": true, "x_percent": <float 0-100>, "y_percent": <float 0-100>, "label": "<exact link text>"} '
            'or {"found": false}.'
        )
        raw = _vision_via_groq(image_bytes, prompt, json_mode=True)
        if not raw:
            response = ollama.chat(
                model=getattr(config, "OLLAMA_VISION_MODEL", "moondream"),
                messages=[{"role": "user", "content": prompt, "images": [image_bytes]}],
                keep_alive="2m",
                options={"temperature": 0.1, "num_predict": 120},
            )
            raw = (response.message.content or "").strip()

        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            fallback_q = clean.replace(" ", "") if " " in clean else clean
            browser_res = _open_link_via_browser_find(fallback_q)
            return browser_res or f"Could not locate '{clean}' on screen."

        data = json.loads(m.group(0))
        if not data.get("found"):
            fallback_q = clean.replace(" ", "") if " " in clean else clean
            browser_res = _open_link_via_browser_find(fallback_q)
            return browser_res or f"Could not see '{clean}' on the current screen."

        label = (data.get("label") or clean).strip()
        browser_res = _open_link_via_browser_find(label)
        if browser_res:
            return browser_res

        x_pct = float(data["x_percent"])
        y_pct = float(data["y_percent"])
        real_x = max(1, min(screen_w - 2, int((x_pct / 100.0) * screen_w)))
        real_y = max(1, min(screen_h - 2, int((y_pct / 100.0) * screen_h)))
        pyautogui.moveTo(real_x, real_y, duration=0.12)
        pyautogui.click(real_x, real_y)
        return f"Clicked '{label}' on screen."
    except Exception as exc:
        return f"Could not click '{clean}': {exc}"
    finally:
        if TEMP_SCREENSHOT.exists():
            TEMP_SCREENSHOT.unlink()


def set_system_volume(percent: int) -> str:
    """Sets Windows master volume to an exact percentage (0-100)."""
    pct = max(0, min(100, int(percent)))
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        volume.SetMasterVolumeLevelScalar(pct / 100.0, None)
        return f"Volume set to {pct}%."
    except Exception:
        VK_VOLUME_DOWN = 0xAE
        VK_VOLUME_UP = 0xAF
        KEYEVENTF_KEYUP = 0x0002
        for _ in range(50):
            _u32.keybd_event(VK_VOLUME_DOWN, 0, 0, 0)
            _u32.keybd_event(VK_VOLUME_DOWN, 0, KEYEVENTF_KEYUP, 0)
        steps = round(pct / 2)
        for _ in range(steps):
            _u32.keybd_event(VK_VOLUME_UP, 0, 0, 0)
            _u32.keybd_event(VK_VOLUME_UP, 0, KEYEVENTF_KEYUP, 0)
        return f"Volume set to {pct}%."


def adjust_screen_brightness(target: str | int, step: int = 10) -> str:
    """Adjusts laptop screen brightness ('up', 'down', 'max', 'min', or 0-100)."""
    delta = max(1, min(100, int(step)))
    try:
        import screen_brightness_control as sbc

        if isinstance(target, str) and target.lower() in {"up", "down"}:
            cur_list = sbc.get_brightness(display=0)
            cur = int(cur_list[0]) if isinstance(cur_list, list) and cur_list else int(cur_list)
            new_val = min(100, cur + delta) if target.lower() == "up" else max(0, cur - delta)
        elif isinstance(target, str) and target.lower() == "max":
            new_val = 100
        elif isinstance(target, str) and target.lower() == "min":
            new_val = 0
        else:
            new_val = max(0, min(100, int(target)))
        sbc.set_brightness(new_val, display=0)
        print(f"[Brightness] sbc -> {new_val}%")
        return f"Brightness set to {new_val}%."
    except Exception:
        pass

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        if isinstance(target, str) and target.lower() in {"up", "down"}:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness",
                ],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=flags,
            )
            cur_txt = (res.stdout or "").strip().splitlines()
            cur = int(cur_txt[0]) if cur_txt and cur_txt[0].strip().isdigit() else 50
            new_val = min(100, cur + delta) if target.lower() == "up" else max(0, cur - delta)
        elif isinstance(target, str) and target.lower() == "max":
            new_val = 100
        elif isinstance(target, str) and target.lower() == "min":
            new_val = 0
        else:
            new_val = max(0, min(100, int(target)))

        cmd = (
            f"$m = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods | Select-Object -First 1; "
            f"if (-not $m) {{ $m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1 }}; "
            f"if ($m) {{ $m.WmiSetBrightness(1, {new_val}) | Out-Null; 'OK' }}"
        )
        res2 = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=flags,
        )
        if "OK" in (res2.stdout or ""):
            print(f"[Brightness] WMI -> {new_val}%")
            return f"Brightness set to {new_val}%."
        return "Brightness control needs 'pip install screen-brightness-control' on this laptop."
    except Exception as exc:
        return f"Could not adjust brightness: {exc}"



def _top_non_mantis_hwnd() -> int:
    import ctypes
    import os
    import win32con
    import win32gui
    import win32process

    my_pid = os.getpid()
    skip_classes = {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
    }
    dwmapi = ctypes.windll.dwmapi

    def _is_cloaked(hwnd: int) -> bool:
        cloaked = ctypes.c_int(0)
        res = dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return res == 0 and cloaked.value != 0

    def _is_valid(hwnd: int, allow_minimized: bool = False) -> bool:
        if not hwnd or not win32gui.IsWindowVisible(hwnd):
            return False
        if not allow_minimized and win32gui.IsIconic(hwnd):
            return False
        if win32gui.GetClassName(hwnd) in skip_classes:
            return False
        if _is_cloaked(hwnd):
            return False
        exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if (exstyle & win32con.WS_EX_TOOLWINDOW) and not (exstyle & win32con.WS_EX_APPWINDOW):
            return False
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return False
        l, top, r, b = win32gui.GetWindowRect(hwnd)
        if (r - l) < 120 or (b - top) < 80:
            return False
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return pid != my_pid

    fg = win32gui.GetForegroundWindow()
    if _is_valid(fg):
        return fg

    found = 0
    def _cb(hwnd, _):
        nonlocal found
        if not found and _is_valid(hwnd, allow_minimized=False):
            found = hwnd
    win32gui.EnumWindows(_cb, None)
    if not found:
        def _cb2(hwnd, _):
            nonlocal found
            if not found and _is_valid(hwnd, allow_minimized=True):
                found = hwnd
        win32gui.EnumWindows(_cb2, None)
    return found

def screen_action(action: str, text: str = "") -> str:
    """Executes on-screen mouse, keyboard, navigation, scrolling, tab, zoom, and window actions."""
    act = (action or "").strip().lower()
    screen_w, screen_h = pyautogui.size()

    if act == "mouse_center":
        pyautogui.moveTo(screen_w // 2, screen_h // 2, duration=0.15)
        return "Moved mouse to center of screen."
    if act == "mouse_top_left":
        ctypes.windll.user32.SetCursorPos(12, 12, duration=0.15)
        return "Moved mouse to top-left corner."
    if act == "mouse_bottom_right":
        pyautogui.moveTo(max(12, screen_w - 12), max(12, screen_h - 12), duration=0.15)
        return "Moved mouse to bottom-right corner."
    if act == "left_click":
        pyautogui.click()
        return "Left-clicked."
    if act == "right_click":
        pyautogui.rightClick()
        return "Right-clicked."
    if act == "double_click":
        pyautogui.doubleClick()
        return "Double-clicked."

    if act == "press_enter":
        pyautogui.press("enter")
        return "Pressed Enter."
    if act == "press_escape":
        pyautogui.press("escape")
        return "Pressed Escape."
    if act == "press_tab":
        pyautogui.press("tab")
        return "Pressed Tab."
    if act == "select_all":
        pyautogui.hotkey("ctrl", "a")
        return "Selected all text."
    if act == "copy_text":
        pyautogui.hotkey("ctrl", "c")
        return "Copied selected text."
    if act == "paste_text":
        pyautogui.hotkey("ctrl", "v")
        return "Pasted copied text."
    if act == "cut_text":
        pyautogui.hotkey("ctrl", "x")
        return "Cut selected text."
    if act == "undo_action":
        pyautogui.hotkey("ctrl", "z")
        return "Undid last action."
    if act == "redo_action":
        pyautogui.hotkey("ctrl", "y")
        return "Redid last action."

    if act in {"win_minimize", "win_maximize", "win_restore", "win_close"}:
        import win32con
        import win32gui
        hwnd = _top_non_mantis_hwnd()
        if not hwnd:
            return "No application window to control."
        title = win32gui.GetWindowText(hwnd).strip() or "window"
        if act == "win_minimize":
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            return f"Minimized {title}."
        if act == "win_maximize":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            return f"Maximized {title}."
        if act == "win_restore":
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            return f"Restored {title}."
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        return f"Closed {title}."
    if act == "win_switch":
        pyautogui.hotkey("alt", "tab")
        return "Switched window."

    win = _find_visible_browser_window()
    if win and act in {
        "go_back", "go_forward", "refresh", "new_tab", "close_tab", "reopen_tab",
        "next_tab", "prev_tab", "switch_tab_num", "scroll_down", "scroll_up",
        "scroll_top", "scroll_bottom", "zoom_in", "zoom_out", "zoom_reset",
        "history", "downloads_tab", "bookmarks", "bookmark_page", "incognito",
    }:
        _activate_window(win)

    if act == "scroll_down":
        pyautogui.scroll(-500)
        return "Scrolled down."
    if act == "scroll_up":
        pyautogui.scroll(500)
        return "Scrolled up."
    if act == "scroll_top":
        pyautogui.hotkey("ctrl", "home")
        return "Scrolled to top."
    if act == "scroll_bottom":
        pyautogui.hotkey("ctrl", "end")
        return "Scrolled to bottom."
    if act == "go_back":
        pyautogui.hotkey("alt", "left")
        return "Went back."
    if act == "go_forward":
        pyautogui.hotkey("alt", "right")
        return "Went forward."
    if act == "refresh":
        pyautogui.hotkey("ctrl", "r")
        return "Refreshed page."
    if act == "new_tab":
        pyautogui.hotkey("ctrl", "t")
        return "Opened new tab."
    if act == "close_tab":
        pyautogui.hotkey("ctrl", "w")
        return "Closed tab."
    if act == "reopen_tab":
        pyautogui.hotkey("ctrl", "shift", "t")
        return "Reopened closed tab."
    if act == "next_tab":
        pyautogui.hotkey("ctrl", "tab")
        return "Switched to next tab."
    if act == "prev_tab":
        pyautogui.hotkey("ctrl", "shift", "tab")
        return "Switched to previous tab."
    if act == "switch_tab_num" and text.isdigit() and 1 <= int(text) <= 8:
        pyautogui.hotkey("ctrl", text)
        return f"Switched to tab {text}."
    if act == "zoom_in":
        pyautogui.hotkey("ctrl", "+")
        return "Zoomed in."
    if act == "zoom_out":
        pyautogui.hotkey("ctrl", "-")
        return "Zoomed out."
    if act == "zoom_reset":
        pyautogui.hotkey("ctrl", "0")
        return "Reset zoom."
    if act == "history":
        pyautogui.hotkey("ctrl", "h")
        return "Opened browser history."
    if act == "downloads_tab":
        pyautogui.hotkey("ctrl", "j")
        return "Opened browser downloads."
    if act == "bookmarks":
        pyautogui.hotkey("ctrl", "shift", "o")
        return "Opened bookmarks."
    if act == "bookmark_page":
        pyautogui.hotkey("ctrl", "d")
        return "Bookmarked current page."
    if act == "incognito":
        pyautogui.hotkey("ctrl", "shift", "n")
        return "Opened incognito window."
    if act == "type_text" and text:
        pyautogui.write(text, interval=0.01)
        return f"Typed: {text}"
    if act == "type_and_enter" and text:
        pyautogui.write(text, interval=0.01)
        pyautogui.press("enter")
        return f"Typed and submitted: {text}"
    return f"Unsupported screen action: {action}"


if __name__ == "__main__":
    print(analyze_screen("What is currently on my screen?"))