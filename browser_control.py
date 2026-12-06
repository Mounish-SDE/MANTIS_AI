import ctypes
import os
import re
import urllib.parse

import requests
import win32con
import win32gui
import win32process
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright


KEYEVENTF_KEYUP = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3

_k32 = ctypes.windll.kernel32
_u32 = ctypes.windll.user32


def _press_vk(vk_code: int) -> None:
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


def _find_chrome_youtube_hwnd() -> int | None:
    found = None

    def enum_cb(hwnd, _):
        nonlocal found
        if found or not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        if "youtube" not in title.lower():
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if _get_exe_name(pid) == "chrome.exe":
            found = hwnd

    win32gui.EnumWindows(enum_cb, None)
    return found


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


class BrowserControl:
    """Controls YouTube directly inside the user's existing Google Chrome."""

    def __init__(self):
        self._playwright: Playwright | None = None
        self._cdp_browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._session = requests.Session()

    @property
    def page(self) -> Page | None:
        if self._page is not None and not self._page.is_closed():
            return self._page
        return None

    def has_youtube_open(self) -> bool:
        return self.page is not None or _find_chrome_youtube_hwnd() is not None

    def _reset_cdp(self) -> None:
        self._page = None
        self._context = None
        self._cdp_browser = None

    def _attach_cdp_page(self, create_if_missing: bool = False) -> Page | None:
        try:
            if self._playwright is None:
                self._playwright = sync_playwright().start()
            if self._cdp_browser is None or not self._cdp_browser.is_connected():
                self._cdp_browser = self._playwright.chromium.connect_over_cdp(
                    "http://127.0.0.1:9222", timeout=1000
                )
            contexts = self._cdp_browser.contexts
            if not contexts:
                return None
            self._context = contexts[0]

            for p in self._context.pages:
                if not p.is_closed() and "youtube.com/watch" in (p.url or ""):
                    self._page = p
                    return p
            for p in self._context.pages:
                if not p.is_closed() and "youtube.com" in (p.url or ""):
                    self._page = p
                    return p

            if create_if_missing:
                self._page = self._context.new_page()
                return self._page
        except Exception:
            self._reset_cdp()
        return None

    def _fast_resolve_youtube(self, query: str) -> tuple[str | None, str]:
        try:
            encoded = urllib.parse.quote_plus(query.strip())
            r = self._session.get(
                f"https://www.youtube.com/results?search_query={encoded}",
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                timeout=2.5,
            )
            if r.status_code == 200:
                m = re.search(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})"', r.text)
                if not m:
                    m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', r.text)
                if m:
                    vid = m.group(1)
                    title_m = re.search(
                        rf'"videoRenderer":\{{"videoId":"{re.escape(vid)}".*?"title":\{{"runs":\[\{{"text":"([^"]+)"',
                        r.text,
                    )
                    title = title_m.group(1) if title_m else query
                    return vid, title.split("|")[0].strip()
        except Exception:
            pass
        return None, query

    def open_url(self, url: str) -> str:
        target = url.strip()
        if not target.startswith(("http://", "https://")):
            target = "https://" + target
        os.startfile(target)
        return f"Opened {target}."

    def play_youtube(self, query: str) -> str:
        vid, short_title = self._fast_resolve_youtube(query)
        target_url = (
            f"https://www.youtube.com/watch?v={vid}&autoplay=1"
            if vid
            else f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query.strip())}"
        )

        page = self._attach_cdp_page(create_if_missing=True)
        if page is not None:
            try:
                page.bring_to_front()
                page.goto(target_url, wait_until="domcontentloaded", timeout=8000)
                if vid:
                    page.wait_for_selector("video", timeout=5000)
                    page.evaluate("document.querySelector('video')?.play().catch(()=>{})")
                return f"Playing {short_title} on YouTube."
            except Exception:
                self._reset_cdp()

        os.startfile(target_url)
        return f"Playing {short_title} on YouTube."

    def play_video_by_index(self, index: int = 1) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is None:
            return "Enable Chrome remote debugging to pick videos by number."
        try:
            page.bring_to_front()
            selector = "ytd-rich-item-renderer a#video-title-link, ytd-video-renderer a#video-title"
            videos = page.locator(selector)
            videos.first.wait_for(state="visible", timeout=5000)
            idx = max(0, min(index - 1, videos.count() - 1))
            chosen = videos.nth(idx)
            href = chosen.get_attribute("href")
            if href:
                page.goto(f"https://www.youtube.com{href}", wait_until="domcontentloaded", timeout=8000)
                page.wait_for_selector("video", timeout=5000)
                page.evaluate("document.querySelector('video')?.play().catch(()=>{})")
            return f"Playing video {index} on YouTube."
        except Exception as e:
            return f"Could not play video: {e}"

    def set_quality(self, target_quality: str) -> str:
        q = re.sub(r"\s+", "", (target_quality or "1080p").strip().lower())
        if q in ("4k", "2160", "2160p"):
            q = "2160p"
        elif q in ("1440", "1440p", "2k"):
            q = "1440p"
        elif q in ("1080", "1080p", "hd", "fullhd"):
            q = "1080p"
        elif q in ("720", "720p"):
            q = "720p"
        elif q in ("480", "480p"):
            q = "480p"
        elif q in ("360", "360p"):
            q = "360p"

        page = self._attach_cdp_page(create_if_missing=False)
        if page is None:
            return "Chrome debugging port 9222 is not open. Close all Chrome windows and launch Chrome with --remote-debugging-port=9222."

        try:
            page.bring_to_front()
            page.locator("video").first.hover(timeout=2000)
            page.wait_for_timeout(120)
            page.evaluate("document.querySelector('.ytp-settings-button')?.click()")
            page.wait_for_timeout(240)
            opened_quality = page.evaluate(
                """() => {
                    const items = Array.from(document.querySelectorAll('.ytp-menuitem'));
                    const qItem = items.find(el => (el.innerText || '').toLowerCase().includes('quality'));
                    if (qItem) { qItem.click(); return true; }
                    return false;
                }"""
            )
            if not opened_quality:
                return "Could not open YouTube quality menu."

            page.wait_for_timeout(260)
            picked = page.evaluate(
                """(target) => {
                    const items = Array.from(document.querySelectorAll('.ytp-quality-menu .ytp-menuitem, .ytp-menuitem'));
                    const match = items.find(el => (el.innerText || '').toLowerCase().includes(target));
                    if (match) { match.click(); return (match.innerText || '').trim().split('\\n')[0]; }
                    return null;
                }""",
                q,
            )
            if picked:
                return f"Changed quality to {picked}."
            return f"Quality {q} is not available for this video."
        except Exception as e:
            return f"Could not change quality: {e}"

    def set_subtitles(self, enable: bool | None = None) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is not None:
            try:
                status = page.evaluate(
                    """(want) => {
                        const btn = document.querySelector('.ytp-subtitles-button');
                        if (!btn) return 'none';
                        const pressed = btn.getAttribute('aria-pressed') === 'true';
                        if (want === null) { btn.click(); return pressed ? 'off' : 'on'; }
                        if (want && !pressed) { btn.click(); return 'on'; }
                        if (!want && pressed) { btn.click(); return 'off'; }
                        return pressed ? 'already_on' : 'already_off';
                    }""",
                    enable,
                )
                if status == "on":
                    return "Subtitles turned on."
                if status == "off":
                    return "Subtitles turned off."
                if status == "already_on":
                    return "Subtitles are already on."
                if status == "already_off":
                    return "Subtitles are already off."
            except Exception:
                pass

        hwnd = _find_chrome_youtube_hwnd()
        if hwnd:
            import pyautogui
            _focus_hwnd(hwnd)
            pyautogui.press("c")
            return "Toggled subtitles."
        return "No YouTube video is currently open."

    def pause_or_resume(self) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is not None:
            try:
                state = page.evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (!v) return null;
                        if (v.paused) { v.play().catch(()=>{}); return 'resumed'; }
                        v.pause();
                        return 'paused';
                    }"""
                )
                if state:
                    return "Paused the video." if state == "paused" else "Resumed playback."
            except Exception:
                pass

        _press_vk(VK_MEDIA_PLAY_PAUSE)
        return "Toggled playback."

    def next_video(self) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is not None:
            try:
                page.keyboard.press("Shift+N")
                return "Skipped to the next video."
            except Exception:
                pass
        _press_vk(VK_MEDIA_NEXT_TRACK)
        return "Skipped to the next video."

    def previous_video(self) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is not None:
            try:
                page.go_back(wait_until="domcontentloaded", timeout=6000)
                return "Went to the previous video."
            except Exception:
                pass
        _press_vk(VK_MEDIA_PREV_TRACK)
        return "Went to the previous video."

    def stop_playback(self) -> str:
        page = self._attach_cdp_page(create_if_missing=False)
        if page is not None:
            try:
                page.close()
                self._page = None
                return "Closed YouTube."
            except Exception:
                pass

        hwnd = _find_chrome_youtube_hwnd()
        if hwnd:
            import pyautogui
            _focus_hwnd(hwnd)
            pyautogui.hotkey("ctrl", "w")
            return "Closed YouTube tab."
        return "No YouTube video is currently playing."

    def close(self) -> None:
        self._reset_cdp()
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        finally:
            self._playwright = None