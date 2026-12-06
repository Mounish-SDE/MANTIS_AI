from datetime import datetime
import glob
import os
import re
import subprocess
import sys
import threading
import time

import pyautogui
import pygetwindow as gw
import pyperclip
import requests

import config
from config import OLLAMA_MODEL

pyautogui.PAUSE = 0.02

_GROQ_SESSION = requests.Session()
_GROQ_KEY = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
if _GROQ_KEY:
    threading.Thread(
        target=lambda: _GROQ_SESSION.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {_GROQ_KEY}"},
            timeout=3,
        ),
        daemon=True,
    ).start()

INSTANT_SNIPPETS = {
    "n queens": '''from typing import List


def is_safe(board: List[List[int]], row: int, col: int, n: int) -> bool:
    for i in range(col):
        if board[row][i] == 1:
            return False
    for i, j in zip(range(row, -1, -1), range(col, -1, -1)):
        if board[i][j] == 1:
            return False
    for i, j in zip(range(row, n), range(col, -1, -1)):
        if board[i][j] == 1:
            return False
    return True


def solve_n_queens(board: List[List[int]], col: int, n: int, solutions: List[List[str]]) -> None:
    if col == n:
        solutions.append(["".join("Q" if cell == 1 else "." for cell in row) for row in board])
        return
    for i in range(n):
        if is_safe(board, i, col, n):
            board[i][col] = 1
            solve_n_queens(board, col + 1, n, solutions)
            board[i][col] = 0


def n_queens(n: int = 4) -> List[List[str]]:
    board = [[0] * n for _ in range(n)]
    solutions: List[List[str]] = []
    solve_n_queens(board, 0, n, solutions)
    return solutions


if __name__ == "__main__":
    for idx, sol in enumerate(n_queens(4), 1):
        print(f"Solution {idx}:")
        for row in sol:
            print(" ", row)
''',
    "binary search": '''from typing import List


def binary_search(arr: List[int], target: int) -> int:
    """Returns the index of target in a sorted list, or -1 if not found."""
    low, high = 0, len(arr) - 1
    while low <= high:
        mid = (low + high) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1


if __name__ == "__main__":
    nums = [2, 5, 8, 12, 16, 23, 38, 56, 72]
    print("Index of 23:", binary_search(nums, 23))
''',
    "bubble sort": '''from typing import List


def bubble_sort(arr: List[int]) -> List[int]:
    """Sorts a list in ascending order using optimized Bubble Sort."""
    data = arr.copy()
    n = len(data)
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            if data[j] > data[j + 1]:
                data[j], data[j + 1] = data[j + 1], data[j]
                swapped = True
        if not swapped:
            break
    return data


if __name__ == "__main__":
    print(bubble_sort([64, 34, 25, 12, 22, 11, 90]))
''',
    "quick sort": '''from typing import List


def quick_sort(arr: List[int]) -> List[int]:
    """Sorts a list using Divide-and-Conquer Quick Sort."""
    if len(arr) <= 1:
        return arr
    pivot = arr[len(arr) // 2]
    left = [x for x in arr if x < pivot]
    middle = [x for x in arr if x == pivot]
    right = [x for x in arr if x > pivot]
    return quick_sort(left) + middle + quick_sort(right)


if __name__ == "__main__":
    print(quick_sort([33, 10, 55, 71, 29, 3, 18]))
''',
    "merge sort": '''from typing import List


def merge_sort(arr: List[int]) -> List[int]:
    """Sorts a list using Merge Sort in O(n log n) time."""
    if len(arr) <= 1:
        return arr
    mid = len(arr) // 2
    left = merge_sort(arr[:mid])
    right = merge_sort(arr[mid:])
    result: List[int] = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    return result + left[i:] + right[j:]


if __name__ == "__main__":
    print(merge_sort([38, 27, 43, 3, 9, 82, 10]))
''',
    "fibonacci": '''from typing import List


def fibonacci(n: int) -> List[int]:
    """Generates the first n Fibonacci numbers."""
    if n <= 0:
        return []
    if n == 1:
        return [0]
    seq = [0, 1]
    while len(seq) < n:
        seq.append(seq[-1] + seq[-2])
    return seq


if __name__ == "__main__":
    print(fibonacci(10))
''',
    "factorial": '''def factorial(n: int) -> int:
    """Computes n! iteratively with validation."""
    if n < 0:
        raise ValueError("Factorial is undefined for negative numbers.")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result


if __name__ == "__main__":
    print("5! =", factorial(5))
''',
    "prime": '''def is_prime(n: int) -> bool:
    """Checks whether n is a prime number."""
    if n < 2:
        return False
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return False
    return True


if __name__ == "__main__":
    primes = [x for x in range(1, 50) if is_prime(x)]
    print("Primes:", primes)
''',
    "palindrome": '''def is_palindrome(text: str) -> bool:
    """Checks if text is a palindrome, ignoring spaces and case."""
    cleaned = "".join(ch.lower() for ch in text if ch.isalnum())
    return cleaned == cleaned[::-1]


if __name__ == "__main__":
    print("madam ->", is_palindrome("madam"))
    print("hello ->", is_palindrome("hello"))
''',
    "linear search": '''from typing import List


def linear_search(arr: List[int], target: int) -> int:
    """Returns the index of target in arr, or -1 if not found."""
    for idx, val in enumerate(arr):
        if val == target:
            return idx
    return -1


if __name__ == "__main__":
    print("Index:", linear_search([10, 25, 30, 45, 50], 30))
''',
}


def _find_pycharm_exe() -> str | None:
    patterns = [
        r"C:\Program Files\JetBrains\PyCharm*\bin\pycharm64.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\PyCharm*\bin\pycharm64.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\JetBrains\Toolbox\apps\PyCharm*\**\bin\pycharm64.exe"),
    ]
    for pat in patterns:
        matches = glob.glob(pat, recursive=True)
        if matches:
            return matches[0]
    return None


def _get_pycharm_window():
    for win in gw.getAllWindows():
        if win.title:
            t = win.title.lower()
            if "pycharm" in t and "visual studio" not in t and "chrome" not in t:
                return win
    return None


def open_or_focus_pycharm() -> str:
    win = _get_pycharm_window()
    if not win:
        exe = _find_pycharm_exe()
        if exe:
            subprocess.Popen([exe])
        else:
            subprocess.Popen(["cmd", "/c", "start", "", "pycharm64"])
        for _ in range(30):
            time.sleep(0.25)
            win = _get_pycharm_window()
            if win:
                break

    if win:
        try:
            if win.isMinimized:
                win.restore()
            win.activate()
            if not win.isMaximized:
                win.maximize()
            time.sleep(0.08)
            return "PyCharm is ready."
        except Exception as exc:
            return f"Opened PyCharm, though could not focus it: {exc}"
    return "Launched PyCharm. Please wait for it to finish loading."


def _focus_editor(win) -> None:
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
    except Exception:
        pass
    cx = win.left + int(win.width * 0.6)
    cy = win.top + int(win.height * 0.45)
    pyautogui.click(cx, cy)
    time.sleep(0.06)


def close_pycharm() -> str:
    """Closes the PyCharm window."""
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open."
    win.close()
    return "Closed PyCharm."


def close_python_file_in_pycharm() -> str:
    """Closes the currently open Python file tab inside PyCharm (Ctrl+F4)."""
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "f4")
    return "Closed the current Python file in PyCharm."


def _strip_fences(code: str) -> str:
    code = (code or "").strip()
    code = re.sub(r"^```(?:python)?\s*", "", code, flags=re.IGNORECASE)
    code = re.sub(r"\s*```$", "", code)
    return code.strip()


def _call_groq_code(messages: list[dict]) -> str:
    if not _GROQ_KEY:
        return ""
    for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
        try:
            resp = _GROQ_SESSION.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {_GROQ_KEY}", "Content-Type": "application/json"},
                json={
                    "model": model_name,
                    "messages": messages,
                    "max_tokens": 2048,
                    "temperature": 0.05,
                    "reasoning_effort": "low",
                },
                timeout=6,
            )
            if resp.status_code == 200:
                code = _strip_fences(resp.json()["choices"][0]["message"].get("content") or "")
                if code:
                    return code
        except Exception:
            continue
    return ""


def _verify_python_code(code: str) -> str | None:
    """Returns None if valid & runnable, or an error message if it fails."""
    try:
        compile(code, "<mantis_check>", "exec")
    except SyntaxError as exc:
        return f"SyntaxError: {exc}"

    if any(gui in code for gui in ("import tkinter", "import turtle", "import pygame", "from tkinter")):
        return None

    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            input="5\n10\n",
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            return err[-400:] if err else "Non-zero exit code."
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None
    return None


def _generate_python_code(task_description: str) -> str:
    lower = task_description.lower().strip()
    norm = lower.replace("-", " ")
    if "queen" in norm:
        return INSTANT_SNIPPETS["n queens"].strip()
    for key, snippet in INSTANT_SNIPPETS.items():
        if key in norm:
            return snippet.strip()

    prompt = (
        f"Write clean, bug-free, complete Python 3 code for: {task_description}. "
        "Do NOT use input() — use hardcoded sample test data inside if __name__ == '__main__': that prints clear output. "
        "Double-check all types (e.g. never pass ints to str.join). "
        "Return ONLY raw Python code, no markdown ``` fences, no explanations."
    )

    messages = [{"role": "user", "content": prompt}]
    code = _call_groq_code(messages)

    if code:
        err = _verify_python_code(code)
        if err:
            fix_messages = [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": code},
                {
                    "role": "user",
                    "content": f"Running that code gave this error:\n{err}\nFix the bug and return ONLY the corrected raw Python code.",
                },
            ]
            fixed = _call_groq_code(fix_messages)
            if fixed:
                return fixed
        return code

    import ollama
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=messages,
        keep_alive="15m",
        options={"temperature": 0.2, "num_predict": 400, "num_ctx": 1024},
    )
    return _strip_fences(response.message.content or "")


def new_python_file_in_pycharm(filename: str = "") -> str:
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open. Say 'open python compiler' first."
    open_or_focus_pycharm()

    name = filename.strip()
    if not name:
        name = f"mantis_{datetime.now().strftime('%H%M%S')}.py"
    elif not name.endswith(".py"):
        name += ".py"

    pyautogui.hotkey("ctrl", "alt", "insert")
    time.sleep(0.35)
    pyperclip.copy("Python File")
    pyautogui.hotkey("ctrl", "v")
    pyautogui.press("enter")
    time.sleep(0.25)
    pyperclip.copy(name)
    pyautogui.hotkey("ctrl", "v")
    pyautogui.press("enter")
    time.sleep(0.25)
    return f"Created {name} in PyCharm."


def clear_pycharm_editor() -> str:
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("backspace")
    pyautogui.hotkey("ctrl", "s")
    return "Erased the code in PyCharm."


def write_code_in_pycharm(task_description: str) -> str:
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open. Say 'open python compiler' first."

    code = _generate_python_code(task_description)
    if not code:
        return "Could not generate code for that request."

    _focus_editor(win)
    pyperclip.copy(code)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.08)
    pyautogui.hotkey("ctrl", "s")
    return f"Wrote Python code for {task_description}."


def run_code_in_pycharm() -> str:
    win = _get_pycharm_window()
    if not win:
        return "PyCharm is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "shift", "f10")
    return "Executing the code in PyCharm."