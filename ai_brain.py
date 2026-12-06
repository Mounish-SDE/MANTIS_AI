from datetime import datetime
from typing import Callable, Dict, List, Set
import ollama


SYSTEM_PROMPT = """You are MANTIS, an intelligent, calm personal AI assistant on Windows 11.
- Keep responses concise and natural for spoken output.
- Use the provided tools whenever the user asks to perform an action.
- Never claim an action succeeded unless a tool ran."""


# Tools whose return message can be spoken directly without a second LLM call
INSTANT_ACTION_TOOLS: Set[str] = {
    "open_application",
    "open_website",
    "search_web",
    "open_folder",
    "play_youtube",
    "pause_or_resume_music",
    "next_song",
    "stop_music",
    "increase_volume",
    "decrease_volume",
    "toggle_mute",
}


class AIBrain:
    """Manages LLM reasoning, conversation history, and fast tool calling via Ollama."""

    def __init__(self, model: str = "qwen2.5:3b", tools: List[Callable] | None = None):
        self.model = model
        self.tools: Dict[str, Callable] = {}
        if tools:
            for fn in tools:
                self.tools[fn.__name__] = fn

        self.messages: List[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def register_tools(self, tools: List[Callable]) -> None:
        """Registers a list of Python functions as callable AI tools."""
        for fn in tools:
            self.tools[fn.__name__] = fn

    @staticmethod
    def _msg_role(msg) -> str:
        if isinstance(msg, dict):
            return msg.get("role", "")
        return getattr(msg, "role", "")

    def _trim_history(self, max_messages: int = 8) -> None:
        """Keeps history compact and aligned to complete user turns."""
        if len(self.messages) <= max_messages + 1:
            return
        tail = self.messages[-max_messages:]
        start = 0
        while start < len(tail) and self._msg_role(tail[start]) != "user":
            start += 1
        self.messages = [self.messages[0]] + (tail[start:] if start < len(tail) else [])

    def think(self, user_text: str, max_steps: int = 4) -> str:
        """Processes a user request, runs any needed tools, and returns MANTIS's reply."""
        self.messages.append({"role": "user", "content": user_text})
        self._trim_history()

        available_tools = list(self.tools.values()) if self.tools else None

        for _ in range(max_steps):
            response = ollama.chat(
                model=self.model,
                messages=self.messages,
                tools=available_tools,
                keep_alive="15m",
                options={
                    "temperature": 0.1,
                    "num_predict": 100,
                    "num_ctx": 2048,
                },
            )

            assistant_msg = response.message
            self.messages.append(assistant_msg)

            # If the AI didn't request any tools, return its text answer
            if not assistant_msg.tool_calls:
                return (assistant_msg.content or "").strip()

            results = []
            all_instant = True

            for tool_call in assistant_msg.tool_calls:
                fn_name = tool_call.function.name
                fn_args = tool_call.function.arguments or {}
                print(f"[AI Brain] Calling tool: {fn_name}({fn_args})")

                if fn_name not in INSTANT_ACTION_TOOLS:
                    all_instant = False

                if fn_name in self.tools:
                    try:
                        result = self.tools[fn_name](**fn_args)
                    except Exception as exc:
                        result = f"Error running {fn_name}: {exc}"
                        all_instant = False
                else:
                    result = f"Unknown tool: {fn_name}"
                    all_instant = False

                result_str = str(result)
                results.append(result_str)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_name": fn_name,
                        "content": result_str,
                    }
                )

            # Skip the second LLM call for simple action confirmations
            if all_instant and results:
                reply = " ".join(results)
                self.messages.append({"role": "assistant", "content": reply})
                return reply

        return "Done."


# --- Quick standalone test ---
def get_current_time() -> str:
    """Returns the current local time."""
    return datetime.now().strftime("%I:%M %p")


if __name__ == "__main__":
    brain = AIBrain(tools=[get_current_time])
    print("Test:", brain.think("What time is it?"))