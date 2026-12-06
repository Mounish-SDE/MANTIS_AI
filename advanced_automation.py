import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote_plus, urljoin

import psutil
import requests

BASE_DIR = Path(__file__).resolve().parent
WORKSPACES_FILE = BASE_DIR / "mantis_workspaces.json"
MACROS_FILE = BASE_DIR / "mantis_macros.json"
SHORTCUTS_FILE = BASE_DIR / "mantis_shortcuts.json"
APP_USAGE_FILE = BASE_DIR / "mantis_app_usage.json"
SAVED_SITES_FILE = BASE_DIR / "mantis_saved_sites.json"
INSTALLED_APPS_FILE = BASE_DIR / "mantis_installed_apps.json"
WATCHED_PAGES_FILE = BASE_DIR / "mantis_watched_pages.json"
REPORTS_DIR = Path.home() / "Documents" / "MANTIS_Reports"

_DEFAULT_WORKSPACES = {
    "coding environment": {
        "apps": ["vscode", "chrome", "terminal"],
        "dirs": [str(BASE_DIR)],
        "urls": ["https://github.com"],
    },
    "study": {
        "apps": ["chrome", "notepad"],
        "dirs": [str(Path.home() / "Documents")],
        "urls": ["https://www.wikipedia.org"],
    },
}

_APP_COMMANDS = {
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "explorer": "explorer.exe",
    "task manager": "taskmgr.exe",
    "spotify": "spotify:",
    "vscode": str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"),
    "vs code": str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"),
}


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


def _launch_single_app(name: str) -> str:
    key = name.strip().lower()
    usage = _load_json(APP_USAGE_FILE, {})
    usage[key] = usage.get(key, 0) + 1
    _save_json(APP_USAGE_FILE, usage)

    target = _APP_COMMANDS.get(key, key)
    try:
        if key in {"vscode", "vs code"} and not Path(target).exists():
            os.startfile("code")
        elif key == "terminal":
            try:
                os.startfile("wt.exe")
            except Exception:
                os.startfile("powershell.exe")
        else:
            os.startfile(target)
        return f"Opened {name.strip()}"
    except Exception:
        try:
            subprocess.Popen(target, shell=True)
            return f"Opened {name.strip()}"
        except Exception as exc:
            return f"Could not open {name.strip()}: {exc}"


# ---------------------------------------------------------------------------
# 1. Advanced Application Automation (20 capabilities)
# ---------------------------------------------------------------------------
def open_multiple_apps(app_names: list[str]) -> str:
    results = [_launch_single_app(a) for a in app_names if a.strip()]
    return "; ".join(results) if results else "No applications specified."


def start_workspace(name: str) -> str:
    ws_map = _load_json(WORKSPACES_FILE, dict(_DEFAULT_WORKSPACES))
    for k, v in _DEFAULT_WORKSPACES.items():
        ws_map.setdefault(k, v)
    ws_map["_last_used"] = name.lower().strip()
    _save_json(WORKSPACES_FILE, ws_map)

    cfg = ws_map.get(name.lower().strip())
    if not cfg:
        return f"Workspace '{name}' not found. Available: {', '.join(k for k in ws_map if not k.startswith('_'))}."

    done = []
    for app in cfg.get("apps", []):
        done.append(_launch_single_app(app))
    for d in cfg.get("dirs", []):
        try:
            os.startfile(d)
            done.append(f"Opened folder {Path(d).name}")
        except Exception:
            pass
    for u in cfg.get("urls", []):
        try:
            os.startfile(u)
        except Exception:
            pass
    return f"Started '{name}' workspace: " + ", ".join(done) + "."


def create_workspace(name: str, apps: list[str]) -> str:
    ws_map = _load_json(WORKSPACES_FILE, dict(_DEFAULT_WORKSPACES))
    ws_map[name.lower().strip()] = {"apps": [a.strip() for a in apps if a.strip()], "dirs": [], "urls": []}
    ws_map["_last_used"] = name.lower().strip()
    _save_json(WORKSPACES_FILE, ws_map)
    return f"Saved workspace '{name}' with: {', '.join(apps)}."


def restore_last_workspace() -> str:
    ws_map = _load_json(WORKSPACES_FILE, dict(_DEFAULT_WORKSPACES))
    last = ws_map.get("_last_used", "coding environment")
    return start_workspace(last)


def _enum_user_windows() -> list[tuple[int, str]]:
    import win32gui

    wins = []
    skip = {"mantis", "program manager", "windows input experience", "settings"}

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        if title and title.lower() not in skip and "mantis" not in title.lower():
            wins.append((hwnd, title))

    win32gui.EnumWindows(cb, None)
    return wins


def arrange_windows(layout: str = "grid") -> str:
    import win32con
    import win32gui

    wins = _enum_user_windows()[:4]
    if not wins:
        return "No application windows to arrange."

    sw = ctypes.windll.user32.GetSystemMetrics(0)
    sh = ctypes.windll.user32.GetSystemMetrics(1) - 48
    n = len(wins)

    for idx, (hwnd, _) in enumerate(wins):
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        if layout == "cascade":
            off = idx * 45
            win32gui.MoveWindow(hwnd, 80 + off, 60 + off, int(sw * 0.65), int(sh * 0.7), True)
        elif n == 1:
            win32gui.MoveWindow(hwnd, 0, 0, sw, sh, True)
        elif n == 2 or layout == "side_by_side":
            w = sw // 2
            win32gui.MoveWindow(hwnd, (idx % 2) * w, 0, w, sh, True)
        else:
            w, h = sw // 2, sh // 2
            win32gui.MoveWindow(hwnd, (idx % 2) * w, (idx // 2) * h, w, h, True)
    return f"Arranged {n} window(s) in {layout} layout."


def detect_active_app() -> str:
    import win32gui
    import win32process

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return "No active window detected."
    title = win32gui.GetWindowText(hwnd).strip()
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    proc_name = ""
    try:
        proc_name = psutil.Process(pid).name()
    except Exception:
        pass
    return f"Active app: {proc_name or 'Unknown'} — {title or 'Untitled'}."


def check_windows_responding() -> str:
    SMTO_ABORTIFHUNG = 0x0002
    hung = []
    errors = []
    for hwnd, title in _enum_user_windows():
        res = ctypes.c_ulong()
        ok = ctypes.windll.user32.SendMessageTimeoutW(hwnd, 0x0000, 0, 0, SMTO_ABORTIFHUNG, 500, ctypes.byref(res))
        if ok == 0:
            hung.append(title)
        if any(w in title.lower() for w in ("error", "not responding", "exception", "crash")):
            errors.append(title)
    parts = []
    parts.append("Hung windows: " + (", ".join(hung) if hung else "None"))
    if errors:
        parts.append("Error dialogs: " + ", ".join(errors))
    return " | ".join(parts)


def restart_app(app_name: str) -> str:
    key = app_name.strip().lower()
    exe_hint = _APP_COMMANDS.get(key, key)
    proc_target = Path(exe_hint).name.lower() if exe_hint.endswith(".exe") else f"{key}.exe"
    killed = 0
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] and p.info["name"].lower() == proc_target:
                p.terminate()
                killed += 1
        except Exception:
            pass
    time.sleep(0.6)
    launch_msg = _launch_single_app(app_name)
    return f"Restarted {app_name} (stopped {killed} process(es)). {launch_msg}"


def monitor_app_status(app_name: str = "") -> str:
    q = app_name.strip().lower()
    matches = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "status"]):
        try:
            nm = (p.info["name"] or "").lower()
            if q and q not in nm:
                continue
            mem_mb = (p.info["memory_info"].rss / (1024 * 1024)) if p.info["memory_info"] else 0.0
            matches.append((mem_mb, p.info["name"], p.info["pid"], p.info["status"]))
        except Exception:
            pass
    matches.sort(reverse=True)
    if not matches:
        return f"No running process found for '{app_name}'." if q else "No processes found."
    lines = [f"Process status ({'filter: ' + app_name if q else 'top 5 by RAM'}):"]
    for mem_mb, nm, pid, st in matches[:5]:
        lines.append(f"- {nm} (PID {pid}): {mem_mb:.0f} MB [{st}]")
    return "\n".join(lines)


def open_frequent_apps(top_n: int = 3) -> str:
    usage = _load_json(APP_USAGE_FILE, {})
    if not usage:
        return open_multiple_apps(["chrome", "notepad"])
    top = [k for k, _ in sorted(usage.items(), key=lambda x: -x[1])[:top_n]]
    return open_multiple_apps(top)


def auto_fill_form(values_text: str) -> str:
    import pyautogui

    fields = [v.strip() for v in re.split(r"[,;|]+", values_text) if v.strip()]
    if not fields:
        return "Provide values separated by commas, e.g. 'fill form John, john@example.com'."
    for idx, val in enumerate(fields):
        if "=" in val:
            val = val.split("=", 1)[1].strip()
        pyautogui.write(val, interval=0.01)
        if idx < len(fields) - 1:
            pyautogui.press("tab")
            time.sleep(0.05)
    return f"Filled {len(fields)} form field(s)."


def copy_between_apps(src_app: str, dst_app: str) -> str:
    import pyautogui
    from task_executor import window_action

    r1 = window_action("switch", src_app)
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "c")
    time.sleep(0.15)
    r2 = window_action("switch", dst_app)
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "v")
    return f"Copied data from {src_app} to {dst_app}. ({r1}; {r2})"


def save_macro(name: str, steps_text: str) -> str:
    macros = _load_json(MACROS_FILE, {})
    steps = [s.strip() for s in re.split(r"\s*(?:;|->|then)\s*", steps_text) if s.strip()]
    macros[name.lower().strip()] = steps
    _save_json(MACROS_FILE, macros)
    return f"Saved macro '{name}' with {len(steps)} step(s)."


def run_macro(name: str, fast_route_fn=None) -> str:
    macros = _load_json(MACROS_FILE, {})
    steps = macros.get(name.lower().strip())
    if not steps:
        return f"Macro '{name}' not found."
    out = []
    for s in steps:
        res = fast_route_fn(s, allow_multi=False) if fast_route_fn else None
        out.append(res or f"Executed: {s}")
    return "\n".join(out)


def save_shortcut(name: str, keys: str) -> str:
    sc = _load_json(SHORTCUTS_FILE, {})
    sc[name.lower().strip()] = [k.strip().lower() for k in re.split(r"[+\s]+", keys) if k.strip()]
    _save_json(SHORTCUTS_FILE, sc)
    return f"Saved shortcut '{name}' -> {'+'.join(sc[name.lower().strip()])}."


def run_shortcut(name: str) -> str:
    import pyautogui

    sc = _load_json(SHORTCUTS_FILE, {})
    keys = sc.get(name.lower().strip())
    if not keys:
        return f"Shortcut '{name}' not found."
    pyautogui.hotkey(*keys)
    return f"Triggered shortcut '{name}' ({'+'.join(keys)})."


def open_file_in_app(file_query: str, app_name: str) -> str:
    for root in (Path.home() / "Desktop", Path.home() / "Documents", Path.home() / "Downloads"):
        if not root.exists():
            continue
        for p in root.rglob(f"*{file_query}*"):
            if p.is_file():
                exe = _APP_COMMANDS.get(app_name.lower().strip(), app_name)
                try:
                    subprocess.Popen([exe, str(p)])
                    return f"Opened '{p.name}' in {app_name}."
                except Exception:
                    os.startfile(str(p))
                    return f"Opened '{p.name}'."
    return f"File matching '{file_query}' not found."


# ---------------------------------------------------------------------------
# 2. Advanced Browser Automation (20 capabilities)
# ---------------------------------------------------------------------------
class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip_depth = 0
        self.in_td = False
        self.in_tr = False
        self.in_a = False
        self.cur_href = ""
        self.cur_a_text = []
        self.text_parts = []
        self.links = []
        self.tables = []
        self._cur_table = []
        self._cur_row = []
        self._cur_cell = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attr_map = dict(attrs)
        if t in {"script", "style", "noscript"}:
            self.skip_depth += 1
        elif t == "a" and "href" in attr_map:
            self.in_a = True
            self.cur_href = attr_map["href"]
            self.cur_a_text = []
        elif t == "table":
            self._cur_table = []
        elif t == "tr":
            self.in_tr = True
            self._cur_row = []
        elif t in {"td", "th"}:
            self.in_td = True
            self._cur_cell = []

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in {"script", "style", "noscript"} and self.skip_depth > 0:
            self.skip_depth -= 1
        elif t == "a" and self.in_a:
            self.in_a = False
            label = re.sub(r"\s+", " ", "".join(self.cur_a_text)).strip()
            if self.cur_href and not self.cur_href.startswith("#"):
                self.links.append((label or self.cur_href, self.cur_href))
        elif t in {"td", "th"} and self.in_td:
            self.in_td = False
            self._cur_row.append(re.sub(r"\s+", " ", "".join(self._cur_cell)).strip())
        elif t == "tr" and self.in_tr:
            self.in_tr = False
            if any(self._cur_row):
                self._cur_table.append(self._cur_row)
        elif t == "table" and self._cur_table:
            self.tables.append(self._cur_table)
            self._cur_table = []

    def handle_data(self, data):
        if self.skip_depth > 0:
            return
        if self.in_a:
            self.cur_a_text.append(data)
        if self.in_td:
            self._cur_cell.append(data)
        txt = data.strip()
        if txt:
            self.text_parts.append(txt)


def _fetch_parsed(url: str) -> tuple[str, _PageParser]:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
    r.raise_for_status()
    p = _PageParser()
    p.feed(r.text)
    return url, p


def search_multiple_websites(query: str, browser=None) -> str:
    q = quote_plus(query.strip())
    urls = [
        f"https://www.google.com/search?q={q}",
        f"https://en.wikipedia.org/w/index.php?search={q}",
        f"https://github.com/search?q={q}",
        f"https://www.youtube.com/results?search_query={q}",
    ]
    for u in urls:
        if browser:
            browser.open_url(u)
        else:
            os.startfile(u)
    return f"Opened multi-site search for '{query}' across Google, Wikipedia, GitHub, and YouTube."


def extract_webpage_info(url: str, mode: str = "summary") -> str:
    try:
        full_url, p = _fetch_parsed(url)
    except Exception as exc:
        return f"Could not fetch {url}: {exc}"

    if mode == "links":
        out = [f"Links from {full_url}:"]
        for lbl, href in p.links[:15]:
            out.append(f"- {lbl[:50]}: {urljoin(full_url, href)}")
        return "\n".join(out) if p.links else "No links found."

    if mode == "tables":
        if not p.tables:
            return f"No HTML tables found on {full_url}."
        out = [f"Extracted table from {full_url}:"]
        for row in p.tables[0][:10]:
            out.append(" | ".join(row))
        return "\n".join(out)

    full_text = re.sub(r"\s+", " ", " ".join(p.text_parts)).strip()
    if mode == "summary":
        sents = re.split(r"(?<=[.!?])\s+", full_text)
        return f"Summary of {full_url}:\n" + " ".join(sents[:5])[:900]
    return full_text[:1000]


def collect_multi_source(topic: str) -> list[str]:
    q = topic.strip()
    lines = []

    def _wiki():
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 3},
            headers={"User-Agent": "MANTIS-AI/1.0"},
            timeout=4,
        )
        out = []
        for h in r.json().get("query", {}).get("search", []):
            snip = re.sub(r"<[^>]+>", "", h.get("snippet", "")).strip()
            out.append(f"[Wikipedia: {h.get('title', '')}] {snip}")
        return out

    def _news():
        r = requests.get(
            "https://news.google.com/rss/search",
            params={"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
            timeout=4,
        )
        root = ET.fromstring(r.content)
        return [f"[News] {(it.findtext('title') or '').strip()}" for it in root.findall(".//item")[:4]]

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1, f2 = pool.submit(_wiki), pool.submit(_news)
        for f in (f1, f2):
            try:
                lines.extend(f.result(timeout=4.5))
            except Exception:
                pass
    return lines


def generate_research_report(topic: str) -> str:
    findings = collect_multi_source(topic)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", topic.strip()).strip("_")[:40] or "research"
    report_path = REPORTS_DIR / f"{slug}_report.txt"
    body = [
        f"# Research Report: {topic}",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "## Findings",
    ]
    body.extend(f"- {f}" for f in (findings or ["No live snippets returned."]))
    report_path.write_text("\n".join(body), encoding="utf-8")
    os.startfile(str(report_path))
    return f"Generated research report at '{report_path}'."


def organize_downloads_folder() -> str:
    dl = Path.home() / "Downloads"
    if not dl.exists():
        return "Downloads folder not found."
    cats = {
        "PDFs": {".pdf"},
        "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
        "Videos": {".mp4", ".mkv", ".avi", ".mov"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Documents": {".docx", ".doc", ".xlsx", ".pptx", ".txt", ".csv"},
        "Installers": {".exe", ".msi"},
        "Code": {".py", ".js", ".ts", ".html", ".css", ".java"},
    }
    moved = 0
    for item in dl.iterdir():
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        for folder_name, exts in cats.items():
            if ext in exts:
                dest_dir = dl / folder_name
                dest_dir.mkdir(exist_ok=True)
                dest = dest_dir / item.name
                if not dest.exists():
                    shutil.move(str(item), str(dest))
                    moved += 1
                break
    return f"Organized {moved} file(s) in Downloads."


def download_multiple_files(urls: list[str]) -> str:
    dl = Path.home() / "Downloads"
    dl.mkdir(exist_ok=True)

    def _dl(u: str) -> str:
        name = Path(u.split("?")[0]).name or f"file_{int(time.time())}.bin"
        r = requests.get(u, timeout=10)
        r.raise_for_status()
        (dl / name).write_bytes(r.content)
        return name

    ok = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(_dl, urls):
            ok.append(res)
    return f"Downloaded {len(ok)} file(s): {', '.join(ok)}."


def monitor_webpage(url: str) -> str:
    try:
        full_url, p = _fetch_parsed(url)
    except Exception as exc:
        return f"Could not check {url}: {exc}"
    digest = hashlib.sha256(" ".join(p.text_parts).encode("utf-8")).hexdigest()
    watched = _load_json(WATCHED_PAGES_FILE, {})
    prev = watched.get(full_url)
    watched[full_url] = {"hash": digest, "checked_at": datetime.now().isoformat(timespec="seconds")}
    _save_json(WATCHED_PAGES_FILE, watched)
    if prev is None:
        return f"Now monitoring {full_url} for changes."
    return f"Page changed since {prev['checked_at']}: {full_url}" if prev["hash"] != digest else f"No changes on {full_url}."


def save_website(url: str, title: str = "") -> str:
    sites = _load_json(SAVED_SITES_FILE, [])
    sites.append({"title": title or url, "url": url, "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    _save_json(SAVED_SITES_FILE, sites)
    return f"Saved website: {url}."


def list_saved_websites() -> str:
    sites = _load_json(SAVED_SITES_FILE, [])
    if not sites:
        return "No saved websites yet."
    return "Saved websites:\n" + "\n".join(f"{i}. {s['title']} ({s['url']})" for i, s in enumerate(sites[-10:], 1))


def take_webpage_screenshot() -> str:
    import pyautogui

    out_dir = Path.home() / "Pictures" / "Screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"webpage_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    pyautogui.screenshot(str(path))
    return f"Saved webpage screenshot to {path}."


# ---------------------------------------------------------------------------
# Unified Fast Router
# ---------------------------------------------------------------------------

def _get_installed_apps_map(refresh: bool = False) -> dict[str, str]:
    if not refresh and INSTALLED_APPS_FILE.exists():
        data = _load_json(INSTALLED_APPS_FILE, {})
        if isinstance(data, dict) and data:
            return data
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
            text=True,
            timeout=6,
        )
        items = json.loads(out)
        if isinstance(items, dict):
            items = [items]
        mapping = {str(x["Name"]).strip().lower(): str(x["AppID"]).strip() for x in items if x.get("Name") and x.get("AppID")}
        _save_json(INSTALLED_APPS_FILE, mapping)
        return mapping
    except Exception:
        return {}


def open_any_installed_app(app_name: str) -> str | None:
    q = (app_name or "").strip().lower()
    if not q or len(q) < 2 or "doesn't exist" in q or "doesnt exist" in q:
        return None
    apps = _get_installed_apps_map()
    app_id = apps.get(q)
    if not app_id:
        matches = [(k, v) for k, v in apps.items() if q in k]
        if matches:
            matches.sort(key=lambda x: len(x[0]))
            _, app_id = matches[0]
    if not app_id:
        return None
    try:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        return f"Opened {app_name.strip()}."
    except Exception:
        return None


def compare_two_urls(url1: str, url2: str) -> str:
    s1 = extract_webpage_info(url1, mode="summary")
    s2 = extract_webpage_info(url2, mode="summary")
    return f"{s1}\n\n---\n\n{s2}"

def handle_advanced_command(command: str, browser=None, fast_route_fn=None) -> str | None:
    low = (command or "").lower().strip(" .!?")

    # Workspaces
    m_ws = re.match(r"^(?:start|open|launch)\s+(?:my\s+)?(.+?)\s*(?:workspace|environment)$", low)
    if m_ws:
        return start_workspace(m_ws.group(1) if "environment" not in low else f"{m_ws.group(1)} environment")
    if low in {"start my coding environment", "open coding environment"}:
        return start_workspace("coding environment")
    if low in {"restore last workspace", "restore previous workspace", "restore workspace"}:
        return restore_last_workspace()
    m_mk_ws = re.match(r"^create\s+(?:a\s+)?workspace\s+(?:named\s+|called\s+)?(.+?)\s+with\s+(.+)$", low)
    if m_mk_ws:
        apps = [a.strip() for a in re.split(r"\s*,\s*|\s+and\s+", m_mk_ws.group(2)) if a.strip()]
        return create_workspace(m_mk_ws.group(1), apps)

    # Window arrangement & monitoring
    if any(p in low for p in ("arrange windows", "arrange application windows", "tile windows", "snap windows")):
        layout = "cascade" if "cascade" in low else ("side_by_side" if "side" in low else "grid")
        return arrange_windows(layout)
    if low in {"detect active application", "detect active app", "which app is active", "what app is active"}:
        return detect_active_app()
    if any(p in low for p in ("detect application errors", "check if applications are responding", "any app not responding", "detect hung apps")):
        return check_windows_responding()
    m_restart = re.match(r"^restart\s+(?:crashed\s+)?(?:app\s+|application\s+)?(.+)$", low)
    if m_restart and not any(w in low for w in ("laptop", "computer", "pc")):
        return restart_app(m_restart.group(1))
    m_mon = re.match(r"^(?:monitor|check)\s+(?:application\s+|process\s+)?status(?:\s+(?:of|for)\s+(.+))?$", low)
    if m_mon:
        return monitor_app_status(m_mon.group(1) or "")
    if low in {"manage running processes", "list running processes", "show running processes"}:
        return monitor_app_status("")
    if low in {"open frequently used apps", "open my frequent apps", "open frequently used applications"}:
        return open_frequent_apps()

    # Forms, macros, shortcuts, cross-app copy, file-in-app
    m_fill = re.match(r"^(?:auto\s*)?fill\s+(?:the\s+)?(?:online\s+)?form\s+(?:with\s+)?(.+)$", command, flags=re.IGNORECASE)
    if m_fill:
        return auto_fill_form(m_fill.group(1))
    m_copy = re.match(r"^copy\s+(?:data\s+)?from\s+(.+?)\s+to\s+(.+)$", low)
    if m_copy:
        return copy_between_apps(m_copy.group(1), m_copy.group(2))
    m_save_macro = re.match(r"^save\s+macro\s+(.+?)\s*:\s*(.+)$", command, flags=re.IGNORECASE)
    if m_save_macro:
        return save_macro(m_save_macro.group(1), m_save_macro.group(2))
    m_run_macro = re.match(r"^(?:run|execute)\s+macro\s+(.+)$", low)
    if m_run_macro:
        return run_macro(m_run_macro.group(1), fast_route_fn=fast_route_fn)
    m_open_in = re.match(r"^open\s+(?:file\s+)?(.+?)\s+in\s+(vscode|vs code|notepad|chrome|paint)$", low)
    if m_open_in:
        return open_file_in_app(m_open_in.group(1), m_open_in.group(2))

    # Browser Automation
    m_multi_s = re.match(r"^search\s+multiple\s+(?:websites|sites)\s+(?:for\s+)?(.+)$", low)
    if m_multi_s:
        return search_multiple_websites(m_multi_s.group(1), browser=browser)
    m_url_op = re.match(r"^(extract links|extract tables|summarize|extract info|monitor)\s+(?:from\s+|on\s+)?(https?://\S+|[a-z0-9.-]+\.[a-z]{2,}\S*)$", low)
    if m_url_op:
        op, url = m_url_op.group(1), m_url_op.group(2)
        if op == "monitor":
            return monitor_webpage(url)
        mode = {"extract links": "links", "extract tables": "tables", "summarize": "summary"}.get(op, "text")
        return extract_webpage_info(url, mode=mode)
    if low in {"organize downloaded files", "organize downloads", "sort downloads"}:
        return organize_downloads_folder()
    m_save_site = re.match(r"^save\s+(?:useful\s+)?website\s+(\S+)$", low)
    if m_save_site:
        return save_website(m_save_site.group(1))
    if low in {"show saved websites", "list saved websites", "saved websites"}:
        return list_saved_websites()
    if low in {"take webpage screenshot", "webpage screenshot", "screenshot webpage"}:
        return take_webpage_screenshot()
    m_rep = re.match(r"^(?:generate|create)\s+(?:a\s+)?research\s+report\s+(?:on|about|for)\s+(.+)$", low)
    if m_rep:
        return generate_research_report(m_rep.group(1))
    m_course = re.match(r"^find\s+(?:online\s+)?courses?\s+(?:on|for|about)\s+(.+)$", low)
    if m_course:
        q = quote_plus(m_course.group(1))
        for u in (f"https://www.coursera.org/search?query={q}", f"https://www.udemy.com/courses/search/?q={q}"):
            if browser:
                browser.open_url(u)
            else:
                os.startfile(u)
        return f"Opened online courses for '{m_course.group(1)}'."
    m_tut = re.match(r"^find\s+(?:programming\s+)?tutorials?\s+(?:on|for|about)\s+(.+)$", low)
    if m_tut:
        q = quote_plus(m_tut.group(1) + " programming tutorial")
        if browser:
            browser.open_url(f"https://www.google.com/search?q={q}")
        else:
            os.startfile(f"https://www.google.com/search?q={q}")
        return f"Searching tutorials for '{m_tut.group(1)}'."
    m_prod = re.match(r"^(?:search\s+and\s+compare|compare\s+specs\s+for|compare\s+products?)\s+(.+)$", low)
    if m_prod:
        q = quote_plus(m_prod.group(1))
        for u in (f"https://www.amazon.in/s?k={q}", f"https://www.flipkart.com/search?q={q}"):
            if browser:
                browser.open_url(u)
            else:
                os.startfile(u)
        return f"Opened product comparison tabs for '{m_prod.group(1)}'."

    m_sc_save = re.match(r"^save\s+shortcut\s+(.+?)\s*:\s*(.+)$", low)
    if m_sc_save:
        return save_shortcut(m_sc_save.group(1), m_sc_save.group(2))
    m_sc_run = re.match(r"^(?:run|trigger|press)\s+shortcut\s+(.+)$", low)
    if m_sc_run:
        return run_shortcut(m_sc_run.group(1))
    m_dl_multi = re.match(r"^download\s+files?\s+(.+)$", command, flags=re.IGNORECASE)
    if m_dl_multi:
        urls = re.findall(r"https?://\S+", m_dl_multi.group(1))
        if urls:
            return download_multiple_files(urls)
    m_cmp_urls = re.match(r"^compare\s+(https?://\S+|[a-z0-9.-]+\.[a-z]{2,}\S*)\s+(?:and|with)\s+(https?://\S+|[a-z0-9.-]+\.[a-z]{2,}\S*)$", low)
    if m_cmp_urls:
        return compare_two_urls(m_cmp_urls.group(1), m_cmp_urls.group(2))

    return None
