import ctypes
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

import psutil
import pyautogui
import pygetwindow as gw


pyautogui.FAILSAFE = True


def list_open_windows() -> str:
    """Lists the titles of currently open visible windows."""
    titles = [w.title.strip() for w in gw.getAllWindows() if w.title and w.title.strip()]
    if not titles:
        return "No visible windows found."
    unique = list(dict.fromkeys(titles))
    return "Open windows:\n" + "\n".join(unique[:15])


def _find_window(title_query: str):
    """Finds the first window whose title contains title_query (case-insensitive)."""
    query = title_query.lower().strip()
    for win in gw.getAllWindows():
        if win.title and query in win.title.lower():
            return win
    return None


def switch_to_window(title_query: str) -> str:
    """Brings an open window matching title_query to the front."""
    win = _find_window(title_query)
    if not win:
        return f"Could not find an open window matching '{title_query}'."
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
        return f"Switched to '{win.title}'."
    except Exception as exc:
        return f"Could not switch to '{win.title}': {exc}"


def minimize_window(title_query: str) -> str:
    win = _find_window(title_query)
    if not win:
        return f"Could not find an open window matching '{title_query}'."
    win.minimize()
    return f"Minimized '{win.title}'."


def maximize_window(title_query: str) -> str:
    win = _find_window(title_query)
    if not win:
        return f"Could not find an open window matching '{title_query}'."
    win.maximize()
    return f"Maximized '{win.title}'."


def close_window(title_query: str) -> str:
    win = _find_window(title_query)
    if not win:
        return f"Could not find an open window matching '{title_query}'."
    title = win.title
    win.close()
    return f"Closed '{title}'."


def type_text(text: str) -> str:
    """Types text at the current cursor position."""
    pyautogui.write(text, interval=0.02)
    return "Typed the requested text."


def press_shortcut(keys: str) -> str:
    """Presses a keyboard shortcut such as 'ctrl+s', 'ctrl+c', 'ctrl+v', or 'alt+tab'."""
    parts = [k.strip().lower() for k in keys.split("+") if k.strip()]
    if not parts:
        return "No shortcut keys provided."
    pyautogui.hotkey(*parts)
    return f"Pressed shortcut {keys}."


def scroll_page(direction: str = "down", amount: int = 500) -> str:
    """Scrolls the active window 'up' or 'down'."""
    clicks = abs(int(amount))
    if direction.lower().strip() == "down":
        clicks = -clicks
    pyautogui.scroll(clicks)
    return f"Scrolled {direction}."


def _ensure_calculator_active() -> None:
    """Opens Windows Calculator if needed and brings it to the front."""
    win = _find_window("Calculator")
    if not win:
        subprocess.Popen(["calc.exe"])
        time.sleep(1.2)
        win = _find_window("Calculator")
    if win:
        try:
            if win.isMinimized:
                win.restore()
            win.activate()
            time.sleep(0.3)
        except Exception:
            pass


def calculate_in_calculator(expression: str) -> str:
    """
    Focuses (or opens) Windows Calculator and performs spoken calculations
    including +, -, *, /, square, square root, cube, percentage, and clear.
    """
    expr = expression.lower().strip()
    _ensure_calculator_active()

    if expr in {"clear", "reset"}:
        pyautogui.press("escape")
        return "Cleared Calculator."

    # Square: "6 square", "square of 6", "6 squared"
    sq_match = re.match(r"^(?:(\d+(?:\.\d+)?)\s*(?:square|squared)|square\s+(?:of\s+)?(\d+(?:\.\d+)?))$", expr)
    if sq_match:
        num = sq_match.group(1) or sq_match.group(2)
        pyautogui.press("escape")
        pyautogui.write(num, interval=0.04)
        pyautogui.press("q")  # Windows Calculator shortcut for x^2
        return f"Calculated {num} squared in Calculator."

    # Square root: "square root of 16", "root 16"
    sqrt_match = re.match(r"^(?:square\s+root\s+(?:of\s+)?|root\s+(?:of\s+)?)(\d+(?:\.\d+)?)$", expr)
    if sqrt_match:
        num = sqrt_match.group(1)
        pyautogui.press("escape")
        pyautogui.write(num, interval=0.04)
        pyautogui.hotkey("shift", "2")  # '@' shortcut for sqrt(x)
        return f"Calculated square root of {num} in Calculator."

    # Cube: "5 cube", "cube of 5"
    cube_match = re.match(r"^(?:(\d+(?:\.\d+)?)\s*(?:cube|cubed)|cube\s+(?:of\s+)?(\d+(?:\.\d+)?))$", expr)
    if cube_match:
        num = cube_match.group(1) or cube_match.group(2)
        pyautogui.press("escape")
        pyautogui.write(f"{num}*{num}*{num}=", interval=0.04)
        return f"Calculated {num} cubed in Calculator."

    # Percentage: "20 percent of 150"
    pct_match = re.match(r"^(\d+(?:\.\d+)?)\s*(?:percent|%)\s+of\s+(\d+(?:\.\d+)?)$", expr)
    if pct_match:
        pct, total = pct_match.group(1), pct_match.group(2)
        pyautogui.press("escape")
        pyautogui.write(f"{total}*{pct}%=", interval=0.04)
        return f"Calculated {pct}% of {total} in Calculator."

    # Standard arithmetic words -> symbols
    replacements = [
        (r"\bmultiplied by\b", "*"),
        (r"\bdivided by\b", "/"),
        (r"\bdivide by\b", "/"),
        (r"\bplus\b", "+"),
        (r"\bminus\b", "-"),
        (r"\btimes\b", "*"),
        (r"\binto\b", "*"),
        (r"(?<=\d)\s*x\s*(?=\d)", "*"),
    ]
    for pattern, symbol in replacements:
        expr = re.sub(pattern, symbol, expr)

    clean_expr = re.sub(r"[^0-9+\-*/().%]", "", expr)
    if not clean_expr:
        return f"Could not understand the calculation '{expression}'."

    pyautogui.press("escape")
    pyautogui.write(clean_expr + "=", interval=0.04)
    return f"Performed {clean_expr} in Calculator."


def get_system_status() -> str:
    """Returns current CPU usage, memory usage, and battery status."""
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    used_gb = mem.used / (1024 ** 3)
    total_gb = mem.total / (1024 ** 3)

    battery = psutil.sensors_battery()
    if battery:
        plug_status = "plugged in" if battery.power_plugged else "on battery"
        bat_str = f"Battery is at {battery.percent:.0f}% ({plug_status})."
    else:
        bat_str = "Battery info unavailable."

    return (
        f"CPU usage is {cpu:.0f}%. "
        f"Memory usage is {mem.percent:.0f}% ({used_gb:.1f} of {total_gb:.1f} GB). "
        f"{bat_str}"
    )


def take_screenshot(filename: str = "") -> str:
    """Takes a screenshot and saves it to your Pictures folder."""
    screenshots_dir = Path.home() / "Pictures" / "Screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    if not filename.strip():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"mantis_screenshot_{stamp}.png"
    elif not filename.lower().endswith(".png"):
        filename += ".png"

    save_path = screenshots_dir / filename
    img = pyautogui.screenshot()
    img.save(str(save_path))
    return f"Screenshot saved to {save_path}"


def lock_computer() -> str:
    """Locks the Windows workstation immediately."""
    ctypes.windll.user32.LockWorkStation()
    return "Locked the computer."


def shutdown_computer() -> str:
    """Sensitive action: Shuts down Windows ONLY after explicit user confirmation."""
    print("\n[SECURITY CONFIRMATION] Are you sure you want to shut down your laptop?")
    confirm = input("Type YES to confirm shutdown (anything else cancels): ").strip()
    if confirm != "YES":
        return "Shutdown cancelled."
    subprocess.Popen(["shutdown", "/s", "/t", "5"])
    return "Shutting down the computer in 5 seconds."


if __name__ == "__main__":
    print(calculate_in_calculator("6 square"))