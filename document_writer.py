import re
import subprocess
import time
from pathlib import Path

import ollama
import pyautogui
import pygetwindow as gw
from docx import Document

from config import OLLAMA_MODEL


def _get_notepad_window():
    for win in gw.getAllWindows():
        if win.title and "notepad" in win.title.lower():
            return win
    return None


def _ensure_notepad_active() -> None:
    """Opens Notepad if needed and brings it to the front."""
    win = _get_notepad_window()
    if not win:
        subprocess.Popen(["notepad.exe"])
        time.sleep(1.2)
        win = _get_notepad_window()
    if win:
        try:
            if win.isMinimized:
                win.restore()
            win.activate()
            time.sleep(0.3)
        except Exception:
            pass


def _generate_text(topic: str) -> str:
    """Uses local Ollama to write clean text for Notepad or Word."""
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=[
            {
                "role": "system",
                "content": "Write clear, well-structured plain text without markdown symbols like ** or ##.",
            },
            {"role": "user", "content": topic},
        ],
        keep_alive="10m",
        options={"temperature": 0.4, "num_predict": 350},
    )
    return (response.message.content or "").strip()


def write_in_notepad(content_or_prompt: str, generate_with_ai: bool = False) -> str:
    """Types text directly into Windows Notepad."""
    text_to_type = _generate_text(content_or_prompt) if generate_with_ai else content_or_prompt.strip()
    if not text_to_type:
        return "Nothing to type in Notepad."

    _ensure_notepad_active()
    for line in text_to_type.splitlines():
        pyautogui.write(line, interval=0.01)
        pyautogui.press("enter")

    return "Typed the content into Notepad."


def create_word_document(topic: str, filename: str = "") -> str:
    """Creates a formatted Microsoft Word (.docx) file in Documents and opens it."""
    docs_dir = Path.home() / "Documents"
    docs_dir.mkdir(parents=True, exist_ok=True)

    if not filename.strip():
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", topic.lower()).strip("_")[:30] or "mantis_document"
        filename = f"{slug}.docx"
    elif not filename.lower().endswith(".docx"):
        filename += ".docx"

    save_path = docs_dir / filename
    body = _generate_text(f"Write a clear, well-structured document about: {topic}")

    doc = Document()
    doc.add_heading(topic.strip().title(), level=1)
    for paragraph in body.split("\n\n"):
        clean_p = paragraph.strip()
        if clean_p:
            doc.add_paragraph(clean_p)

    doc.save(str(save_path))
    subprocess.Popen(["cmd", "/c", "start", "", str(save_path)])
    return f"Created and opened Word document: {save_path.name}"