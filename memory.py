import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from config import FAVORITE_PLAYLIST, MEMORY_FILE


class MemoryManager:
    """Stores persistent conversation history, user preferences, and long-term facts in JSON."""

    def __init__(self, file_path: Path = MEMORY_FILE):
        self.file_path = Path(file_path)
        self.data = {
            "preferences": {
                "favorite_playlist": FAVORITE_PLAYLIST,
                "projects_dir": str(Path.home() / "Documents" / "MANTIS_Projects"),
                "files_dir": str(Path.home() / "Documents" / "MANTIS_Files"),
            },
            "facts": {},
            "history": [],
        }
        self._load()

    def _load(self) -> None:
        if self.file_path.exists():
            try:
                loaded = json.loads(self.file_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data["preferences"].update(loaded.get("preferences", {}))
                    if isinstance(loaded.get("facts"), dict):
                        self.data["facts"].update(loaded["facts"])
                    self.data["history"] = loaded.get("history", [])
            except Exception:
                pass

    def _save(self) -> None:
        self.file_path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def save_turn(self, role: str, content: str, max_stored: int = 80) -> None:
        """Saves a user or assistant message to persistent history."""
        if not content:
            return
        self.data["history"].append(
            {
                "role": role,
                "content": content,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            }
        )
        if len(self.data["history"]) > max_stored:
            self.data["history"] = self.data["history"][-max_stored:]
        self._save()

    def get_recent_history(self, limit: int = 6) -> List[Dict[str, str]]:
        """Returns the most recent turns formatted for AIBrain."""
        recent = self.data["history"][-limit:]
        return [{"role": item["role"], "content": item["content"]} for item in recent]

    def set_preference(self, key: str, value: str) -> str:
        """Saves a user preference."""
        self.data["preferences"][key] = value
        self._save()
        return f"Saved preference '{key}'."

    def get_preference(self, key: str, default: str = "") -> str:
        """Retrieves a saved user preference."""
        return str(self.data["preferences"].get(key, default))

    def remember_fact(self, key: str, value: str) -> str:
        """Stores a long-term fact about the user, projects, or workflow."""
        clean_k = (key or "").strip().lower().replace(" ", "_")
        clean_v = (value or "").strip()
        if not clean_k or not clean_v:
            return "Both key and value are required."
        self.data["facts"][clean_k] = {
            "value": clean_v,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._save()
        return f"Remembered '{clean_k}': {clean_v}"

    def recall_facts(self, query: str = "") -> str:
        """Searches stored long-term facts, or lists all saved facts if query is empty."""
        facts = self.data.get("facts", {})
        if not facts:
            return "No long-term facts saved yet."
        q = (query or "").strip().lower()
        lines = []
        for k, entry in facts.items():
            val = entry.get("value", "") if isinstance(entry, dict) else str(entry)
            if not q or q in k.lower() or q in val.lower():
                lines.append(f"- {k}: {val}")
        return "\n".join(lines) if lines else f"No saved facts matching '{query}'."

    def forget_fact(self, key: str) -> str:
        """Removes a stored fact by key."""
        clean_k = (key or "").strip().lower().replace(" ", "_")
        if clean_k in self.data.get("facts", {}):
            self.data["facts"].pop(clean_k, None)
            self._save()
            return f"Forgot '{clean_k}'."
        return f"No saved fact named '{key}'."

    def get_context_summary(self) -> str:
        """Returns a compact summary of preferences and facts for AgentCore."""
        parts = []
        prefs = self.data.get("preferences", {})
        if prefs:
            parts.append("Preferences: " + ", ".join(f"{k}={v}" for k, v in prefs.items()))
        facts = self.data.get("facts", {})
        if facts:
            fact_items = [
                f"{k}={v.get('value', '') if isinstance(v, dict) else v}"
                for k, v in list(facts.items())[:15]
            ]
            parts.append("User Facts: " + "; ".join(fact_items))
        return "\n".join(parts)


def memory_action(action: str, key: str = "", value: str = "") -> str:
    """
    Reads or updates MANTIS long-term memory.
    action: 'remember', 'recall', or 'forget'.
    """
    mem = MemoryManager()
    act = (action or "").lower().strip()
    if act == "remember":
        return mem.remember_fact(key, value)
    if act == "recall":
        return mem.recall_facts(key)
    if act == "forget":
        return mem.forget_fact(key)
    return f"Unknown memory action '{action}'."


if __name__ == "__main__":
    mem = MemoryManager()
    print(mem.remember_fact("assistant_project", "MANTIS AI on Windows 11"))
    print("Context:\n" + mem.get_context_summary())