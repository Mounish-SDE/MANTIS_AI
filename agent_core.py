import ctypes
import inspect
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, get_type_hints

import requests

import config
from memory import MemoryManager, memory_action
from planner_tools import add_task, list_tasks, set_alarm, set_timer
from screen_vision import verify_screen_state
from task_executor import (
    file_action,
    inspect_screen,
    keyboard_action,
    open_item,
    system_action,
    window_action,
)


LOG_FILE = Path(__file__).parent / "mantis_agent.log"
_SESSION = requests.Session()

RESTRICTED_ACTIONS = {
    ("file_action", "move"),
    ("file_action", "rename"),
    ("system_action", "shutdown"),
    ("system_action", "lock"),
    ("window_action", "close"),
}


def _log_step(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def _confirm_restricted(tool_name: str, args: dict) -> bool:
    MB_YESNO = 0x00000004
    MB_ICONWARNING = 0x00000030
    MB_DEFBUTTON2 = 0x00000100
    MB_TOPMOST = 0x00040000
    pretty = json.dumps(args, ensure_ascii=False)
    res = ctypes.windll.user32.MessageBoxW(
        None,
        f"MANTIS wants to run a restricted action:\n\nTool: {tool_name}\nArgs: {pretty}\n\nAllow this step?",
        "MANTIS — Permission Required",
        MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST,
    )
    return res == 6


def verify_local_url(url: str) -> str:
    """Checks HTTP status and runs a headless Playwright render & console-error check on a URL."""
    target = (url or "").strip()
    if not target.startswith(("http://", "https://")):
        target = "http://" + target
    try:
        r = _SESSION.get(target, timeout=5)
        m = re.search(r"<title>(.*?)</title>", r.text, re.IGNORECASE | re.DOTALL)
        title = m.group(1).strip() if m else "(no title)"
        base_msg = f"HTTP {r.status_code}, title='{title}', bytes={len(r.content)}"
    except Exception as exc:
        return f"Verification failed for {target}: {exc}"

    try:
        from playwright.sync_api import sync_playwright

        console_errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.on("pageerror", lambda err: console_errors.append(str(err)))
            page.goto(target, wait_until="domcontentloaded", timeout=8000)
            page.wait_for_timeout(800)
            text_len = len((page.inner_text("body") or "").strip())
            browser.close()
        return (
            f"Verified {target}: {base_msg}, rendered_chars={text_len}, "
            f"page_errors={len(console_errors)}"
            + (f" ({console_errors[0][:120]})" if console_errors else "")
        )
    except Exception:
        return f"Verified {target}: {base_msg}"


def _build_registry() -> dict[str, Callable]:
    from office_generator import create_excel_sheet, create_pdf_guide, create_powerpoint
    from research_tools import research_topic
    from web_builder_agent import build_website

    funcs = [
        file_action,
        open_item,
        window_action,
        system_action,
        keyboard_action,
        inspect_screen,
        verify_screen_state,
        memory_action,
        research_topic,
        create_excel_sheet,
        create_pdf_guide,
        create_powerpoint,
        build_website,
        verify_local_url,
        set_timer,
        set_alarm,
        add_task,
        list_tasks,
    ]
    return {fn.__name__: fn for fn in funcs}


def _to_openai_schema(fn: Callable) -> dict:
    sig = inspect.signature(fn)
    hints = get_type_hints(fn)
    props: dict[str, Any] = {}
    required: list[str] = []
    for name, param in sig.parameters.items():
        py_t = hints.get(name, str)
        j_t = "integer" if py_t is int else ("boolean" if py_t is bool else "string")
        props[name] = {"type": j_t, "description": f"Parameter {name}"}
        if param.default is inspect.Parameter.empty:
            required.append(name)
    return {
        "type": "function",
        "function": {
            "name": fn.__name__,
            "description": (inspect.getdoc(fn) or fn.__name__).strip(),
            "parameters": {
                "type": "object",
                "properties": props,
                "required": required,
            },
        },
    }


class AgentCore:
    """Central Plan -> Execute -> Verify -> Recover task execution engine."""

    def __init__(self, fallback_model: str = "qwen2.5:3b"):
        self.fallback_model = fallback_model
        self.tools = _build_registry()
        self.schemas = [_to_openai_schema(fn) for fn in self.tools.values()]

    def _permission_ok(self, fn_name: str, args: dict) -> bool:
        act = str(args.get("action", "")).lower().strip()
        if (fn_name, act) in RESTRICTED_ACTIONS or fn_name == "keyboard_action":
            return _confirm_restricted(fn_name, args)
        return True

    def _run_tool(self, fn_name: str, args: dict) -> str:
        if fn_name not in self.tools:
            return f"Error: Unknown tool '{fn_name}'."
        if not self._permission_ok(fn_name, args):
            _log_step(f"DENIED {fn_name}({args})")
            return f"Blocked by user: {fn_name}({args}) was not approved."
        try:
            res = str(self.tools[fn_name](**args))
            _log_step(f"OK {fn_name}({args}) -> {res[:220]}")
            return res
        except Exception as exc:
            err = f"Error running {fn_name}: {exc}"
            _log_step(f"ERR {fn_name}({args}) -> {err}")
            return err

    def run_task(self, user_goal: str, max_steps: int = 8) -> str:
        _log_step(f"GOAL: {user_goal}")
        groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
        if not groq_key:
            return self._fallback_ollama(user_goal)

        mem_ctx = MemoryManager().get_context_summary()
        ctx_block = f"\nUser Long-Term Context:\n{mem_ctx}\n" if mem_ctx else ""

        sys_prompt = (
            "You are MANTIS, an autonomous Windows 11 desktop task-execution engine.\n"
            f"{ctx_block}"
            "Follow Plan -> Execute -> Verify -> Recover:\n"
            "1. Break multi-step requests into tool calls and execute them in order.\n"
            "2. Use `memory_action('remember', key, value)` if the user asks you to remember something.\n"
            "3. After creating files or building a website, verify the result (`file_action('read', ...)`, `verify_local_url(...)`, or `verify_screen_state(...)`).\n"
            "4. If a tool returns an error, try an alternative approach before giving up.\n"
            "5. Never claim an action succeeded unless the tool output confirmed it.\n"
            "6. Report the final verified result concisely."
        )
        messages: list[dict] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_goal},
        ]

        for step in range(max_steps):
            try:
                resp = _SESSION.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": "openai/gpt-oss-120b",
                        "messages": messages,
                        "tools": self.schemas,
                        "tool_choice": "auto",
                        "max_tokens": 2048,
                        "temperature": 0.1,
                        "reasoning_effort": "low",
                    },
                    timeout=25,
                )
                if resp.status_code != 200:
                    _log_step(f"Groq HTTP {resp.status_code}: {resp.text[:200]}")
                    break
                msg = resp.json()["choices"][0]["message"]
                messages.append(msg)

                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    final_text = (msg.get("content") or "").strip() or "Task completed."
                    _log_step(f"DONE ({step + 1} steps): {final_text[:220]}")
                    return final_text

                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    raw_args = tc["function"].get("arguments") or "{}"
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    except Exception:
                        args = {}
                    out = self._run_tool(fn_name, args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": fn_name,
                            "content": out[:3000],
                        }
                    )
            except Exception as exc:
                _log_step(f"LOOP_ERR step {step}: {exc}")
                break

        return self._fallback_ollama(user_goal)

    def _fallback_ollama(self, user_goal: str) -> str:
        from ai_brain import AIBrain
        from task_executor import get_all_tools

        brain = AIBrain(model=self.fallback_model, tools=get_all_tools())
        return brain.think(user_goal, max_steps=6)