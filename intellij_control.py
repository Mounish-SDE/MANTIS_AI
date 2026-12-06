from datetime import datetime
import glob
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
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

INSTANT_JAVA_SNIPPETS = {
    "n queens": '''import java.util.ArrayList;
import java.util.List;

public class Main {
    private static boolean isSafe(char[][] board, int row, int col) {
        for (int j = 0; j < col; j++) {
            if (board[row][j] == 'Q') return false;
        }
        for (int i = row, j = col; i >= 0 && j >= 0; i--, j--) {
            if (board[i][j] == 'Q') return false;
        }
        for (int i = row, j = col; i < board.length && j >= 0; i++, j--) {
            if (board[i][j] == 'Q') return false;
        }
        return true;
    }

    private static void solve(char[][] board, int col, List<List<String>> solutions) {
        if (col == board.length) {
            List<String> sol = new ArrayList<>();
            for (char[] row : board) sol.add(new String(row));
            solutions.add(sol);
            return;
        }
        for (int i = 0; i < board.length; i++) {
            if (isSafe(board, i, col)) {
                board[i][col] = 'Q';
                solve(board, col + 1, solutions);
                board[i][col] = '.';
            }
        }
    }

    public static void main(String[] args) {
        int n = 4;
        char[][] board = new char[n][n];
        for (int i = 0; i < n; i++) java.util.Arrays.fill(board[i], '.');
        List<List<String>> solutions = new ArrayList<>();
        solve(board, 0, solutions);
        for (int i = 0; i < solutions.size(); i++) {
            System.out.println("Solution " + (i + 1) + ":");
            for (String row : solutions.get(i)) System.out.println("  " + row);
        }
    }
}
''',
    "binary search": '''public class Main {
    public static int binarySearch(int[] arr, int target) {
        int low = 0, high = arr.length - 1;
        while (low <= high) {
            int mid = low + (high - low) / 2;
            if (arr[mid] == target) return mid;
            if (arr[mid] < target) low = mid + 1;
            else high = mid - 1;
        }
        return -1;
    }

    public static void main(String[] args) {
        int[] nums = {2, 5, 8, 12, 16, 23, 38, 56, 72};
        System.out.println("Index of 23: " + binarySearch(nums, 23));
    }
}
''',
    "bubble sort": '''import java.util.Arrays;

public class Main {
    public static void bubbleSort(int[] arr) {
        int n = arr.length;
        for (int i = 0; i < n; i++) {
            boolean swapped = false;
            for (int j = 0; j < n - i - 1; j++) {
                if (arr[j] > arr[j + 1]) {
                    int temp = arr[j];
                    arr[j] = arr[j + 1];
                    arr[j + 1] = temp;
                    swapped = true;
                }
            }
            if (!swapped) break;
        }
    }

    public static void main(String[] args) {
        int[] nums = {64, 34, 25, 12, 22, 11, 90};
        bubbleSort(nums);
        System.out.println(Arrays.toString(nums));
    }
}
''',
    "quick sort": '''import java.util.Arrays;

public class Main {
    public static void quickSort(int[] arr, int low, int high) {
        if (low < high) {
            int p = partition(arr, low, high);
            quickSort(arr, low, p - 1);
            quickSort(arr, p + 1, high);
        }
    }

    private static int partition(int[] arr, int low, int high) {
        int pivot = arr[high], i = low - 1;
        for (int j = low; j < high; j++) {
            if (arr[j] <= pivot) {
                i++;
                int tmp = arr[i]; arr[i] = arr[j]; arr[j] = tmp;
            }
        }
        int tmp = arr[i + 1]; arr[i + 1] = arr[high]; arr[high] = tmp;
        return i + 1;
    }

    public static void main(String[] args) {
        int[] nums = {33, 10, 55, 71, 29, 3, 18};
        quickSort(nums, 0, nums.length - 1);
        System.out.println(Arrays.toString(nums));
    }
}
''',
    "merge sort": '''import java.util.Arrays;

public class Main {
    public static void mergeSort(int[] arr, int l, int r) {
        if (l >= r) return;
        int m = l + (r - l) / 2;
        mergeSort(arr, l, m);
        mergeSort(arr, m + 1, r);
        merge(arr, l, m, r);
    }

    private static void merge(int[] arr, int l, int m, int r) {
        int[] temp = new int[r - l + 1];
        int i = l, j = m + 1, k = 0;
        while (i <= m && j <= r) temp[k++] = arr[i] <= arr[j] ? arr[i++] : arr[j++];
        while (i <= m) temp[k++] = arr[i++];
        while (j <= r) temp[k++] = arr[j++];
        System.arraycopy(temp, 0, arr, l, temp.length);
    }

    public static void main(String[] args) {
        int[] nums = {38, 27, 43, 3, 9, 82, 10};
        mergeSort(nums, 0, nums.length - 1);
        System.out.println(Arrays.toString(nums));
    }
}
''',
    "fibonacci": '''public class Main {
    public static void main(String[] args) {
        int n = 10, a = 0, b = 1;
        for (int i = 0; i < n; i++) {
            System.out.print(a + " ");
            int next = a + b;
            a = b;
            b = next;
        }
    }
}
''',
    "factorial": '''public class Main {
    public static long factorial(int n) {
        if (n < 0) throw new IllegalArgumentException("Negative number");
        long res = 1;
        for (int i = 2; i <= n; i++) res *= i;
        return res;
    }

    public static void main(String[] args) {
        System.out.println("5! = " + factorial(5));
    }
}
''',
    "prime": '''public class Main {
    public static boolean isPrime(int n) {
        if (n < 2) return false;
        for (int i = 2; i * i <= n; i++) {
            if (n % i == 0) return false;
        }
        return true;
    }

    public static void main(String[] args) {
        for (int i = 1; i <= 50; i++) {
            if (isPrime(i)) System.out.print(i + " ");
        }
    }
}
''',
    "palindrome": '''public class Main {
    public static boolean isPalindrome(String s) {
        String clean = s.replaceAll("[^a-zA-Z0-9]", "").toLowerCase();
        return clean.equals(new StringBuilder(clean).reverse().toString());
    }

    public static void main(String[] args) {
        System.out.println("madam -> " + isPalindrome("madam"));
        System.out.println("hello -> " + isPalindrome("hello"));
    }
}
''',
    "linear search": '''public class Main {
    public static int linearSearch(int[] arr, int target) {
        for (int i = 0; i < arr.length; i++) {
            if (arr[i] == target) return i;
        }
        return -1;
    }

    public static void main(String[] args) {
        System.out.println("Index: " + linearSearch(new int[]{10, 25, 30, 45}, 30));
    }
}
''',
    "hello world": '''public class Main {
    public static void main(String[] args) {
        System.out.println("Hello, World!");
    }
}
''',
}


def _find_intellij_exe() -> str | None:
    patterns = [
        r"C:\Program Files\JetBrains\IntelliJ IDEA*\bin\idea64.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\IntelliJ IDEA*\bin\idea64.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\JetBrains\Toolbox\apps\IDEA*\**\bin\idea64.exe"),
    ]
    for pat in patterns:
        matches = glob.glob(pat, recursive=True)
        if matches:
            return matches[0]
    return None


def get_intellij_window():
    for win in gw.getAllWindows():
        if win.title:
            t = win.title.lower()
            if ("intellij" in t or ".java" in t) and "visual studio" not in t and "chrome" not in t:
                return win
    return None


def open_or_focus_intellij() -> str:
    win = get_intellij_window()
    if not win:
        exe = _find_intellij_exe()
        if exe:
            subprocess.Popen([exe])
        else:
            subprocess.Popen(["cmd", "/c", "start", "", "idea64"])
        for _ in range(30):
            time.sleep(0.25)
            win = get_intellij_window()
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
            return "IntelliJ IDEA is ready."
        except Exception as exc:
            return f"Opened IntelliJ, though could not focus it: {exc}"
    return "Launched IntelliJ IDEA. Please wait for it to finish loading."


def close_intellij() -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open."
    win.close()
    return "Closed IntelliJ."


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


def close_java_file_in_intellij() -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "f4")
    return "Closed the current Java file in IntelliJ."


def _get_open_class_name(win) -> str:
    if win and win.title:
        matches = re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\.java", win.title)
        if matches:
            return matches[-1]
    return "Main"


def _find_project_src_dir(win) -> Path | None:
    idea_root = Path.home() / "IdeaProjects"
    if not idea_root.exists():
        return None

    proj_name = ""
    if win and win.title:
        parts = re.split(r"\s+[–-]\s+", win.title.strip())
        if parts:
            proj_name = parts[0].strip()

    candidates = []
    if proj_name:
        candidates.append(idea_root / proj_name)
    for d in sorted(idea_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir() and d not in candidates:
            candidates.append(d)

    for proj in candidates:
        for sub in (proj / "src" / "main" / "java", proj / "src"):
            if sub.is_dir():
                return sub
    return None


def _strip_fences(code: str) -> str:
    code = (code or "").strip()
    code = re.sub(r"^```(?:java)?\s*", "", code, flags=re.IGNORECASE)
    code = re.sub(r"\s*```$", "", code)
    return code.strip()


def _call_groq_java(messages: list[dict]) -> str:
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


def _verify_java_code(code: str, class_name: str) -> str | None:
    javac = shutil.which("javac")
    if not javac:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            java_file = Path(tmp) / f"{class_name}.java"
            java_file.write_text(code, encoding="utf-8")
            proc = subprocess.run(
                [javac, str(java_file)],
                capture_output=True,
                text=True,
                timeout=3.5,
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "").strip()
                return err[-450:] if err else "Compilation error."
    except Exception:
        return None
    return None


def _generate_java_code(task_description: str, class_name: str) -> str:
    lower = task_description.lower().strip().replace("-", " ")
    if "queen" in lower:
        code = INSTANT_JAVA_SNIPPETS["n queens"].strip()
    else:
        code = None
        for key, snippet in INSTANT_JAVA_SNIPPETS.items():
            if key in lower:
                code = snippet.strip()
                break

    if not code:
        prompt = (
            f"Write clean, bug-free, complete Java code for: {task_description}. "
            f"Use 'public class {class_name}' with a public static void main(String[] args) method. "
            "Do NOT use Scanner(System.in) — use hardcoded sample test inputs and print clear output. "
            "Return ONLY raw Java code, no markdown ``` fences, no explanations."
        )
        messages = [{"role": "user", "content": prompt}]
        code = _call_groq_java(messages)

        if code:
            code = re.sub(r"\bpublic\s+class\s+[A-Za-z_][A-Za-z0-9_]*", f"public class {class_name}", code, count=1)
            err = _verify_java_code(code, class_name)
            if err:
                fix_messages = [
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": code},
                    {
                        "role": "user",
                        "content": f"javac failed with:\n{err}\nFix the error and return ONLY the corrected raw Java code.",
                    },
                ]
                fixed = _call_groq_java(fix_messages)
                if fixed:
                    code = fixed

        if not code:
            import ollama
            response = ollama.chat(
                model=OLLAMA_MODEL,
                messages=messages,
                keep_alive="15m",
                options={"temperature": 0.2, "num_predict": 400, "num_ctx": 1024},
            )
            code = _strip_fences(response.message.content or "")

    code = re.sub(r"\bpublic\s+class\s+[A-Za-z_][A-Za-z0-9_]*", f"public class {class_name}", code, count=1)
    return code.strip()


def new_java_file_in_intellij(class_name: str = "") -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open. Say 'open java compiler' first."

    clean = re.sub(r"\.java$", "", (class_name or "").strip(), flags=re.IGNORECASE)
    clean = re.sub(r"[^A-Za-z0-9_]", "", clean)
    if not clean:
        clean = f"Mantis_{datetime.now().strftime('%H%M%S')}"
    else:
        if clean[0].isdigit():
            clean = "C_" + clean
        clean = clean[0].upper() + clean[1:]

    src_dir = _find_project_src_dir(win)
    exe = _find_intellij_exe()
    if src_dir is not None:
        target_file = src_dir / f"{clean}.java"
        if not target_file.exists():
            target_file.write_text(
                f"public class {clean} {{\n    public static void main(String[] args) {{\n        \n    }}\n}}\n",
                encoding="utf-8",
            )
        if exe:
            subprocess.Popen([exe, str(target_file)])
            time.sleep(0.45)
            _focus_editor(win)
            return f"Created {clean}.java in IntelliJ."

    open_or_focus_intellij()
    pyautogui.hotkey("alt", "1")
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "alt", "insert")
    time.sleep(0.35)
    pyperclip.copy("Java Class")
    pyautogui.hotkey("ctrl", "v")
    pyautogui.press("enter")
    time.sleep(0.25)
    pyperclip.copy(clean)
    pyautogui.hotkey("ctrl", "v")
    pyautogui.press("enter")
    time.sleep(0.25)
    return f"Created {clean}.java in IntelliJ."


def clear_intellij_editor() -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("backspace")
    pyautogui.hotkey("ctrl", "s")
    return "Erased the code in IntelliJ."


def write_code_in_intellij(task_description: str) -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open. Say 'open java compiler' first."

    class_name = _get_open_class_name(win)
    code = _generate_java_code(task_description, class_name)
    if not code:
        return "Could not generate Java code for that request."

    _focus_editor(win)
    pyperclip.copy(code)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.08)
    pyautogui.hotkey("ctrl", "s")
    return f"Wrote Java code for {task_description} in {class_name}.java."


def run_code_in_intellij() -> str:
    win = get_intellij_window()
    if not win:
        return "IntelliJ is not open."
    _focus_editor(win)
    pyautogui.hotkey("ctrl", "shift", "f10")
    return "Executing the Java code in IntelliJ."