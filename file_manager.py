import ctypes
import ctypes.wintypes
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path


HOME = Path.home()

FRIENDLY_ROOTS = {
    "home": HOME,
    "desktop": HOME / "Desktop",
    "documents": HOME / "Documents",
    "downloads": HOME / "Downloads",
    "pictures": HOME / "Pictures",
    "music": HOME / "Music",
}

PROTECTED_PATHS = [
    Path("C:/Windows"),
    Path("C:/Program Files"),
    Path("C:/Program Files (x86)"),
]


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.wintypes.HWND),
        ("wFunc", ctypes.wintypes.UINT),
        ("pFrom", ctypes.wintypes.LPCWSTR),
        ("pTo", ctypes.wintypes.LPCWSTR),
        ("fFlags", ctypes.wintypes.WORD),
        ("fAnyOperationsAborted", ctypes.wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.wintypes.LPCWSTR),
    ]


def _confirm_gui(title: str, message: str) -> bool:
    MB_YESNO = 0x00000004
    MB_ICONWARNING = 0x00000030
    MB_DEFBUTTON2 = 0x00000100
    MB_TOPMOST = 0x00040000
    IDYES = 6
    res = ctypes.windll.user32.MessageBoxW(
        None,
        message,
        title,
        MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST,
    )
    return res == IDYES


def _move_to_recycle_bin(target: Path) -> bool:
    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    op = _SHFILEOPSTRUCTW(
        hwnd=None,
        wFunc=FO_DELETE,
        pFrom=str(target) + "\0\0",
        pTo=None,
        fFlags=FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT,
        fAnyOperationsAborted=False,
        hNameMappings=None,
        lpszProgressTitle=None,
    )
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return rc == 0 and not op.fAnyOperationsAborted


def _fmt_size(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{int(val)} {unit}" if unit == "B" else f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"


def resolve_path(path_str: str) -> Path:
    """
    Resolves friendly paths like 'Documents/AI Projects/bot.py' or full paths
    into an absolute Windows Path.
    """
    cleaned = path_str.strip().strip('"').strip("'")
    if cleaned.startswith("~"):
        return Path(cleaned).expanduser().resolve()

    parts = Path(cleaned).parts
    if parts and parts[0].lower() in FRIENDLY_ROOTS:
        base = FRIENDLY_ROOTS[parts[0].lower()]
        return (base.joinpath(*parts[1:])).resolve()

    p = Path(cleaned)
    if not p.is_absolute():
        return (HOME / p).resolve()
    return p.resolve()


def _is_protected(path: Path) -> bool:
    """Prevents modifying or deleting critical Windows system directories."""
    for protected in PROTECTED_PATHS:
        try:
            if path == protected or protected in path.parents:
                return True
        except Exception:
            pass
    return False


def create_folder(folder_path: str) -> str:
    """Creates a new folder (and any missing parent folders). Example: 'Documents/AI Projects'."""
    target = resolve_path(folder_path)
    if _is_protected(target):
        return f"Blocked: Cannot create folders inside system directory {target}."
    target.mkdir(parents=True, exist_ok=True)
    return f"Created folder: {target}"


def create_text_file(file_path: str, content: str = "") -> str:
    """Creates a text or code file with the given content. Example: 'Documents/AI Projects/bot.py'."""
    target = resolve_path(file_path)
    if _is_protected(target):
        return f"Blocked: Cannot write inside system directory {target}."
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Created file: {target}"


def read_text_file(file_path: str, max_chars: int = 2000) -> str:
    """Reads and returns the text content of a file (up to max_chars)."""
    target = resolve_path(file_path)
    if not target.exists() or not target.is_file():
        return f"File not found: {target}"
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
        if len(text) > max_chars:
            return text[:max_chars] + "\n... [truncated]"
        return text
    except Exception as exc:
        return f"Could not read {target}: {exc}"


def rename_item(old_path: str, new_name: str) -> str:
    """Renames a file or folder. new_name should be just the new filename, not a full path."""
    source = resolve_path(old_path)
    if not source.exists():
        return f"Item not found: {source}"
    if _is_protected(source):
        return f"Blocked: Cannot rename system item {source}."
    destination = source.parent / new_name.strip()
    source.rename(destination)
    return f"Renamed '{source.name}' to '{destination.name}'."


def move_item(source_path: str, destination_folder: str) -> str:
    """Moves a file or folder into destination_folder."""
    source = resolve_path(source_path)
    dest_dir = resolve_path(destination_folder)
    if not source.exists():
        return f"Source not found: {source}"
    if _is_protected(source) or _is_protected(dest_dir):
        return "Blocked: Cannot move to or from a system directory."
    dest_dir.mkdir(parents=True, exist_ok=True)
    new_path = shutil.move(str(source), str(dest_dir / source.name))
    return f"Moved '{source.name}' to {new_path}."


def copy_item(source_path: str, destination_folder: str) -> str:
    """Copies a file into destination_folder."""
    source = resolve_path(source_path)
    dest_dir = resolve_path(destination_folder)
    if not source.exists():
        return f"Source not found: {source}"
    if _is_protected(dest_dir):
        return "Blocked: Cannot copy into a system directory."
    dest_dir.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        dest_path = dest_dir / source.name
        shutil.copytree(source, dest_path, dirs_exist_ok=True)
        return f"Copied folder '{source.name}' to {dest_path}."
    dest_path = shutil.copy2(str(source), str(dest_dir / source.name))
    return f"Copied '{source.name}' to {dest_path}."


def search_files(filename_query: str, search_in: str = "documents") -> str:
    """
    Searches for files matching filename_query (or extension like '.pdf', '.py')
    inside a folder ('documents', 'downloads', 'desktop', or 'home').
    """
    root = resolve_path(search_in)
    if not root.exists():
        return f"Search folder not found: {root}"

    q = filename_query.lower().strip()
    ext_aliases = {"pdf": ".pdf", "python": ".py", "word": ".docx", "excel": ".xlsx", "text": ".txt"}
    q_ext = ext_aliases.get(q, q if q.startswith(".") else "")

    matches = []
    for dirpath, _, filenames in os.walk(root):
        if any(skip in dirpath for skip in ("\\venv", "\\node_modules", "\\.git", "\\AppData", "\\.cache")):
            continue
        for name in filenames:
            low_name = name.lower()
            if (q_ext and low_name.endswith(q_ext)) or (not q_ext and q in low_name):
                matches.append(os.path.join(dirpath, name))
                if len(matches) >= 10:
                    return "Found matches:\n" + "\n".join(matches)

    if not matches:
        return f"No files matching '{filename_query}' found in {root}."
    return "Found matches:\n" + "\n".join(matches)


def list_files(folder_path: str = "downloads", limit: int = 20) -> str:
    """Lists files and subfolders in a folder."""
    target = resolve_path(folder_path)
    if not target.exists() or not target.is_dir():
        return f"Folder not found: {target}"
    entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    if not entries:
        return f"Folder is empty: {target}"
    lines = []
    for item in entries[:limit]:
        tag = "[DIR]" if item.is_dir() else _fmt_size(item.stat().st_size)
        lines.append(f"• {item.name} ({tag})")
    if len(entries) > limit:
        lines.append(f"... and {len(entries) - limit} more items.")
    return f"Files in {target.name}:\n" + "\n".join(lines)


def get_file_properties(file_path: str) -> str:
    """Returns size, type, created/modified timestamps, and full path of a file or folder."""
    target = resolve_path(file_path)
    if not target.exists():
        return f"Item not found: {target}"
    st = target.stat()
    kind = "Folder" if target.is_dir() else f"File ({target.suffix or 'no extension'})"
    created = datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %I:%M %p")
    modified = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %I:%M %p")
    return (
        f"Name: {target.name}\n"
        f"Type: {kind}\n"
        f"Size: {_fmt_size(st.st_size)}\n"
        f"Created: {created}\n"
        f"Modified: {modified}\n"
        f"Path: {target}"
    )


def find_largest_files(folder_path: str = "downloads", limit: int = 5) -> str:
    """Finds the largest files in a folder."""
    root = resolve_path(folder_path)
    if not root.exists():
        return f"Folder not found: {root}"
    files = []
    for dirpath, _, filenames in os.walk(root):
        if any(skip in dirpath for skip in ("\\venv", "\\node_modules", "\\.git", "\\AppData")):
            continue
        for name in filenames:
            p = Path(dirpath) / name
            try:
                files.append((p.stat().st_size, p))
            except Exception:
                pass
    if not files:
        return f"No files found in {root}."
    files.sort(key=lambda x: x[0], reverse=True)
    lines = [f"• {p.name} — {_fmt_size(sz)}" for sz, p in files[:limit]]
    return f"Largest files in {root.name}:\n" + "\n".join(lines)


def find_recent_files(folder_path: str = "documents", limit: int = 5) -> str:
    """Finds the most recently modified files in a folder."""
    root = resolve_path(folder_path)
    if not root.exists():
        return f"Folder not found: {root}"
    files = []
    for dirpath, _, filenames in os.walk(root):
        if any(skip in dirpath for skip in ("\\venv", "\\node_modules", "\\.git", "\\AppData")):
            continue
        for name in filenames:
            p = Path(dirpath) / name
            try:
                files.append((p.stat().st_mtime, p))
            except Exception:
                pass
    if not files:
        return f"No files found in {root}."
    files.sort(key=lambda x: x[0], reverse=True)
    lines = [
        f"• {p.name} ({datetime.fromtimestamp(mt).strftime('%b %d, %I:%M %p')})"
        for mt, p in files[:limit]
    ]
    return f"Recently modified files in {root.name}:\n" + "\n".join(lines)


def open_recycle_bin() -> str:
    """Opens the Windows Recycle Bin."""
    subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"])
    return "Opened Recycle Bin."


def open_file(file_path: str) -> str:
    """Opens a file or folder using its default Windows application."""
    target = resolve_path(file_path)
    if not target.exists():
        return f"Item not found: {target}"
    os.startfile(str(target))
    return f"Opened {target.name}."


def delete_file(file_path: str) -> str:
    """
    Sensitive action: Moves a file or folder to the Recycle Bin ONLY after GUI confirmation.
    """
    target = resolve_path(file_path)
    if not target.exists():
        return f"File not found: {target}"
    if _is_protected(target):
        return f"Blocked: Cannot delete system item {target}."

    confirmed = _confirm_gui(
        "MANTIS — Confirm Delete",
        f"Move this item to the Recycle Bin?\n\n{target}",
    )
    if not confirmed:
        return f"Deletion cancelled for {target.name}."

    if _move_to_recycle_bin(target):
        return f"Moved {target.name} to Recycle Bin."
    return f"Could not move {target.name} to Recycle Bin."


if __name__ == "__main__":
    print(create_folder("Documents/MANTIS_Test"))
    print(create_text_file("Documents/MANTIS_Test/hello.txt", "Hello from MANTIS!"))
    print("Read back:", read_text_file("Documents/MANTIS_Test/hello.txt"))
    print(search_files("hello.txt", "Documents/MANTIS_Test"))