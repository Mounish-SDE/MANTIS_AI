import ctypes
import hashlib
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

import psutil


SETTINGS_URIS = {
    "settings": "ms-settings:",
    "wifi": "ms-settings:network-wifi",
    "wi-fi": "ms-settings:network-wifi",
    "bluetooth": "ms-settings:bluetooth",
    "display": "ms-settings:display",
    "brightness": "ms-settings:display",
    "sound": "ms-settings:sound",
    "audio": "ms-settings:sound",
    "battery": "ms-settings:batterysaver",
    "power": "ms-settings:powersleep",
    "storage": "ms-settings:storagesense",
    "apps": "ms-settings:appsfeatures",
    "updates": "ms-settings:windowsupdate",
    "windows update": "ms-settings:windowsupdate",
    "privacy": "ms-settings:privacy",
}

DOWNLOAD_CATEGORIES = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xlsx", ".xls", ".csv", ".ppt", ".pptx", ".md"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"},
    "Audio": {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".msix"},
    "Code": {".py", ".java", ".js", ".ts", ".html", ".css", ".json", ".xml", ".c", ".cpp"},
}


def _resolve_folder(folder_path: str, default_subfolder: str = "Downloads") -> Path:
    if folder_path and folder_path.strip():
        cleaned = folder_path.strip().strip('"').strip("'")
        low = cleaned.lower()
        home = Path.home()
        if low in ("downloads", "download"):
            return home / "Downloads"
        if low in ("documents", "docs"):
            return home / "Documents"
        if low == "desktop":
            return home / "Desktop"
        if low in ("pictures", "screenshots"):
            return home / "Pictures"
        return Path(cleaned).expanduser()
    return Path.home() / default_subfolder


def get_brightness() -> str:
    try:
        import screen_brightness_control as sbc

        current = sbc.get_brightness(display=0)
        if isinstance(current, list):
            current = current[0]
        return f"Screen brightness is currently {current}%."
    except Exception as e:
        return f"Could not read screen brightness: {e}"


def set_brightness(level: int) -> str:
    try:
        import screen_brightness_control as sbc

        level = max(0, min(100, int(level)))
        sbc.set_brightness(level, display=0)
        return f"Screen brightness set to {level}%."
    except Exception as e:
        return f"Could not set brightness: {e}"


def open_windows_setting(setting_name: str) -> str:
    key = (setting_name or "settings").strip().lower()
    if "task manager" in key or "taskmgr" in key:
        try:
            subprocess.Popen(["taskmgr.exe"])
            return "Opened Task Manager."
        except Exception as e:
            return f"Could not open Task Manager: {e}"

    uri = SETTINGS_URIS.get(key)
    if not uri:
        for k, v in SETTINGS_URIS.items():
            if k in key:
                uri = v
                break
    if not uri:
        uri = "ms-settings:"

    try:
        os.startfile(uri)
        return f"Opened Windows {setting_name} settings."
    except Exception as e:
        return f"Could not open settings: {e}"


def power_action(action: str, confirm: bool = False) -> str:
    act = (action or "").strip().lower()
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return "Laptop locked."

    if act not in ("sleep", "restart", "shutdown"):
        return f"Unknown power action '{action}'. Supported: lock, sleep, restart, shutdown."

    if not confirm:
        return f"Please confirm before I {act} your laptop."

    try:
        if act == "sleep":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return "Putting laptop to sleep."
        if act == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "5"])
            return "Restarting laptop in 5 seconds."
        if act == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "5"])
            return "Shutting down laptop in 5 seconds."
    except Exception as e:
        return f"Power action failed: {e}"
    return "Done."


def get_detailed_system_report() -> str:
    cpu = psutil.cpu_percent(interval=0.3)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    battery = psutil.sensors_battery()

    mem_used_gb = mem.used / (1024 ** 3)
    mem_total_gb = mem.total / (1024 ** 3)
    disk_free_gb = disk.free / (1024 ** 3)
    disk_total_gb = disk.total / (1024 ** 3)

    bat_text = "N/A"
    if battery is not None:
        plug = "charging" if battery.power_plugged else "on battery"
        bat_text = f"{battery.percent}% ({plug})"

    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            name = p.info["name"]
            rss = p.info["memory_info"].rss if p.info["memory_info"] else 0
            if name:
                procs.append((rss, name))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    procs.sort(reverse=True)
    top_names = []
    seen = set()
    for rss, name in procs:
        if name.lower() not in seen:
            seen.add(name.lower())
            top_names.append(f"{name} ({rss / (1024 ** 2):.0f} MB)")
        if len(top_names) >= 5:
            break

    return (
        f"CPU: {cpu:.0f}% | RAM: {mem.percent:.0f}% ({mem_used_gb:.1f}/{mem_total_gb:.1f} GB) | "
        f"Disk C: {disk_free_gb:.1f} GB free of {disk_total_gb:.1f} GB | Battery: {bat_text}. "
        f"Top RAM apps: {', '.join(top_names)}."
    )


def find_large_files(folder_path: str = "Downloads", min_mb: int = 100, limit: int = 10) -> str:
    target = _resolve_folder(folder_path, "Downloads")
    if not target.exists():
        return f"Folder not found: {target}"

    min_bytes = max(1, int(min_mb)) * 1024 * 1024
    matches = []
    for root, _, files in os.walk(target):
        for fname in files:
            fpath = Path(root) / fname
            try:
                size = fpath.stat().st_size
                if size >= min_bytes:
                    matches.append((size, fpath))
            except OSError:
                continue

    if not matches:
        return f"No files larger than {min_mb} MB found in {target.name}."

    matches.sort(reverse=True, key=lambda x: x[0])
    lines = [f"Found {len(matches)} file(s) over {min_mb} MB in {target.name}:"]
    for size, fpath in matches[:limit]:
        lines.append(f"- {fpath.name} ({size / (1024 ** 2):.1f} MB)")
    return "\n".join(lines)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def find_duplicate_files(folder_path: str = "Downloads", limit: int = 10) -> str:
    target = _resolve_folder(folder_path, "Downloads")
    if not target.exists():
        return f"Folder not found: {target}"

    by_size: dict[int, list[Path]] = {}
    for root, _, files in os.walk(target):
        for fname in files:
            fpath = Path(root) / fname
            try:
                size = fpath.stat().st_size
                if size > 0:
                    by_size.setdefault(size, []).append(fpath)
            except OSError:
                continue

    by_hash: dict[str, list[Path]] = {}
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        for p in paths:
            try:
                digest = _sha256_file(p)
                by_hash.setdefault(digest, []).append(p)
            except OSError:
                continue

    dups = [paths for paths in by_hash.values() if len(paths) > 1]
    if not dups:
        return f"No duplicate files found in {target.name}."

    lines = [f"Found {len(dups)} duplicate group(s) in {target.name}:"]
    for group in dups[:limit]:
        names = ", ".join(p.name for p in group)
        lines.append(f"- {names}")
    return "\n".join(lines)


def find_recent_files(folder_path: str = "Downloads", hours: int = 24, limit: int = 10) -> str:
    target = _resolve_folder(folder_path, "Downloads")
    if not target.exists():
        return f"Folder not found: {target}"

    cutoff = time.time() - (max(1, int(hours)) * 3600)
    recent = []
    for root, _, files in os.walk(target):
        for fname in files:
            fpath = Path(root) / fname
            try:
                mtime = fpath.stat().st_mtime
                if mtime >= cutoff:
                    recent.append((mtime, fpath))
            except OSError:
                continue

    if not recent:
        return f"No files modified in the last {hours} hour(s) in {target.name}."

    recent.sort(reverse=True, key=lambda x: x[0])
    lines = [f"Recent files in {target.name} (last {hours}h):"]
    for _, fpath in recent[:limit]:
        lines.append(f"- {fpath.name}")
    return "\n".join(lines)


def organize_downloads(dry_run: bool = False) -> str:
    downloads = Path.home() / "Downloads"
    if not downloads.exists():
        return "Downloads folder not found."

    moved = 0
    summary: dict[str, int] = {}

    for item in downloads.iterdir():
        if item.is_dir():
            continue
        ext = item.suffix.lower()
        if ext in (".tmp", ".crdownload", ".part"):
            continue

        dest_cat = "Others"
        for category, extensions in DOWNLOAD_CATEGORIES.items():
            if ext in extensions:
                dest_cat = category
                break

        dest_dir = downloads / dest_cat
        dest_file = dest_dir / item.name
        if dest_file.exists():
            dest_file = dest_dir / f"{item.stem}_{int(time.time())}{item.suffix}"

        if not dry_run:
            dest_dir.mkdir(exist_ok=True)
            shutil.move(str(item), str(dest_file))

        moved += 1
        summary[dest_cat] = summary.get(dest_cat, 0) + 1

    if moved == 0:
        return "Downloads folder is already clean — no loose files to sort."

    prefix = "Would organize" if dry_run else "Organized"
    breakdown = ", ".join(f"{cat}: {cnt}" for cat, cnt in summary.items())
    return f"{prefix} {moved} file(s) in Downloads ({breakdown})."


def compress_to_zip(source_path: str, zip_path: str = "") -> str:
    src = Path(source_path).expanduser()
    if not src.exists():
        return f"Source not found: {source_path}"

    out_zip = Path(zip_path).expanduser() if zip_path else src.with_suffix(".zip")
    try:
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            if src.is_file():
                zf.write(src, arcname=src.name)
            else:
                for root, _, files in os.walk(src):
                    for fname in files:
                        fpath = Path(root) / fname
                        zf.write(fpath, arcname=fpath.relative_to(src.parent))
        return f"Created ZIP archive: {out_zip}"
    except Exception as e:
        return f"ZIP compression failed: {e}"


def extract_zip(zip_path: str, extract_to: str = "") -> str:
    zpath = Path(zip_path).expanduser()
    if not zpath.exists():
        return f"ZIP file not found: {zip_path}"

    dest = Path(extract_to).expanduser() if extract_to else zpath.with_suffix("")
    try:
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zpath, "r") as zf:
            zf.extractall(dest)
        return f"Extracted {zpath.name} to {dest}"
    except Exception as e:
        return f"ZIP extraction failed: {e}"