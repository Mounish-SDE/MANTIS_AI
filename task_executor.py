import ctypes
import os
import subprocess
import urllib.parse
import webbrowser
from datetime import datetime
from typing import Callable, List

from browser_control import BrowserControl
from file_manager import (
    copy_item,
    create_folder,
    create_text_file,
    delete_file,
    move_item,
    open_file,
    read_text_file,
    rename_item,
    search_files,
)
from screen_vision import analyze_screen
from windows_control import (
    close_window,
    get_system_status,
    list_open_windows,
    lock_computer,
    maximize_window,
    minimize_window,
    press_shortcut,
    scroll_page,
    shutdown_computer,
    switch_to_window,
    take_screenshot,
    type_text,
)


browser = BrowserControl()
FAVORITE_PLAYLIST = "Top Telugu Hits Playlist"

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
KEYEVENTF_KEYUP = 0x0002

ALLOWED_APPS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "ms paint": ["mspaint.exe"],
    "microsoft paint": ["mspaint.exe"],
    "word": ["cmd", "/c", "start", "", "winword"],
    "vs code": ["cmd", "/c", "start", "", "code"],
    "visual studio code": ["cmd", "/c", "start", "", "code"],
    "chrome": ["cmd", "/c", "start", "", "chrome"],
    "google chrome": ["cmd", "/c", "start", "", "chrome"],
    "edge": ["cmd", "/c", "start", "", "msedge"],
    "microsoft edge": ["cmd", "/c", "start", "", "msedge"],
    "file explorer": ["explorer.exe"],
    "explorer": ["explorer.exe"],
    "settings": ["cmd", "/c", "start", "", "ms-settings:"],
}


def _press_media_key(vk_code: int, times: int = 1) -> None:
    user32 = ctypes.windll.user32
    for _ in range(times):
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def get_current_time() -> str:
    return datetime.now().strftime("%I:%M %p")


def get_current_date() -> str:
    return datetime.now().strftime("%A, %B %d, %Y")


def open_application(app_name: str) -> str:
    key = app_name.lower().strip()
    if key not in ALLOWED_APPS:
        supported = ", ".join(sorted(set(ALLOWED_APPS.keys())))
        return f"Application '{app_name}' is not approved. Supported: {supported}."
    try:
        subprocess.Popen(ALLOWED_APPS[key])
        return f"Opened {app_name}."
    except Exception as exc:
        return f"Failed to open {app_name}: {exc}"


def open_website(url: str) -> str:
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    webbrowser.open(target)
    return f"Opened {target}."


def search_web(query: str) -> str:
    encoded = urllib.parse.quote_plus(query.strip())
    webbrowser.open(f"https://www.google.com/search?q={encoded}")
    return f"Opened Google search for '{query}'."


def open_folder(folder_name: str) -> str:
    home = os.path.expanduser("~")
    folders = {
        "downloads": os.path.join(home, "Downloads"),
        "documents": os.path.join(home, "Documents"),
        "desktop": os.path.join(home, "Desktop"),
        "pictures": os.path.join(home, "Pictures"),
        "music": os.path.join(home, "Music"),
    }
    key = folder_name.lower().strip()
    if key not in folders:
        return f"Unknown folder '{folder_name}'."
    os.startfile(folders[key])
    return f"Opened your {key} folder."


def play_youtube(query: str) -> str:
    """Searches YouTube for a song, artist, video, or playlist and plays it."""
    if "favorite playlist" in query.lower():
        return browser.play_youtube(FAVORITE_PLAYLIST)
    return browser.play_youtube(query)


def pause_or_resume_music() -> str:
    return browser.pause_or_resume()


def next_song() -> str:
    return browser.next_video()


def stop_music() -> str:
    return browser.stop_playback()


def increase_volume(steps: int = 5) -> str:
    _press_media_key(VK_VOLUME_UP, max(1, min(int(steps), 20)))
    return "Increased the system volume."


def decrease_volume(steps: int = 5) -> str:
    _press_media_key(VK_VOLUME_DOWN, max(1, min(int(steps), 20)))
    return "Decreased the system volume."


def toggle_mute() -> str:
    _press_media_key(VK_VOLUME_MUTE, 1)
    return "Toggled system mute."


def open_item(item_type: str, target: str) -> str:
    """
    Opens an app, website, folder, or Google search.
    item_type: 'app', 'website', 'folder', or 'search'.
    """
    t = item_type.lower().strip()
    if t == "app":
        return open_application(target)
    if t == "website":
        return open_website(target)
    if t == "folder":
        return open_folder(target)
    if t == "search":
        return search_web(target)
    return f"Unknown item_type '{item_type}'."


def music_control(action: str) -> str:
    """
    Controls YouTube playback or system volume.
    action: 'pause', 'resume', 'next', 'stop', 'volume_up', 'volume_down', or 'mute'.
    """
    act = action.lower().strip()
    if act in {"pause", "resume"}:
        return pause_or_resume_music()
    if act == "next":
        return next_song()
    if act == "stop":
        return stop_music()
    if act == "volume_up":
        return increase_volume()
    if act == "volume_down":
        return decrease_volume()
    if act == "mute":
        return toggle_mute()
    return f"Unknown music action '{action}'."


def file_action(action: str, path: str, extra: str = "") -> str:
    """
    Performs file and folder operations.
    action: 'create_folder', 'create_file', 'read', 'rename', 'move', 'copy', 'search', 'open', or 'delete'.
    """
    act = action.lower().strip()
    if act == "create_folder":
        return create_folder(path)
    if act == "create_file":
        return create_text_file(path, extra)
    if act == "read":
        return read_text_file(path)
    if act == "rename":
        return rename_item(path, extra)
    if act == "move":
        return move_item(path, extra)
    if act == "copy":
        return copy_item(path, extra)
    if act == "search":
        return search_files(path, extra or "documents")
    if act == "open":
        return open_file(path)
    if act == "delete":
        return delete_file(path)
    return f"Unknown file action '{action}'."


def window_action(action: str, title_query: str = "") -> str:
    """
    Controls open Windows application windows.
    action: 'list', 'switch', 'minimize', 'maximize', or 'close'.
    """
    act = action.lower().strip()
    if act == "list":
        return list_open_windows()
    if act == "switch":
        return switch_to_window(title_query)
    if act == "minimize":
        return minimize_window(title_query)
    if act == "maximize":
        return maximize_window(title_query)
    if act == "close":
        return close_window(title_query)
    return f"Unknown window action '{action}'."


def system_action(action: str) -> str:
    """
    Runs Windows system actions and checks.
    action: 'screenshot', 'status' (CPU/RAM/battery), 'time', 'date', 'lock', or 'shutdown'.
    """
    act = action.lower().strip()
    if act == "screenshot":
        return take_screenshot()
    if act == "status":
        return get_system_status()
    if act == "time":
        return f"The current time is {get_current_time()}."
    if act == "date":
        return f"Today is {get_current_date()}."
    if act == "lock":
        return lock_computer()
    if act == "shutdown":
        return shutdown_computer()
    return f"Unknown system action '{action}'."


def keyboard_action(action: str, value: str) -> str:
    """
    Simulates keyboard or scrolling input.
    action: 'type', 'shortcut' (e.g. 'ctrl+s'), or 'scroll' ('up' or 'down').
    """
    act = action.lower().strip()
    if act == "type":
        return type_text(value)
    if act == "shortcut":
        return press_shortcut(value)
    if act == "scroll":
        return scroll_page(value)
    return f"Unknown keyboard action '{action}'."


def inspect_screen(question: str = "What is currently on my screen?") -> str:
    """Captures and analyzes what is currently visible on the user's screen."""
    return analyze_screen(question)


def get_all_tools() -> List[Callable]:
    """Returns 8 compact, fast tools covering all MANTIS capabilities."""
    return [
        play_youtube,
        open_item,
        music_control,
        file_action,
        window_action,
        system_action,
        keyboard_action,
        inspect_screen,
    ]


get_phase2_tools = get_all_tools


if __name__ == "__main__":
    print(f"Total registered tools: {len(get_all_tools())}")