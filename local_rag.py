import json
import math
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAG_INDEX_FILE = BASE_DIR / "mantis_rag_index.json"

_SKIP_DIRS = {".git", "venv", ".venv", "__pycache__", "node_modules", "appdata"}
_SKIP_FILES = {".env", "config.py", "credentials.json", "token.json", "mantis_crash.log"}
_ALLOWED_EXTS = {".txt", ".md", ".py", ".csv", ".json", ".pdf", ".docx"}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]{2,}", (text or "").lower())


def _safe_read(path: Path) -> str:
    ext = path.suffix.lower()
    try:
        if ext in {".txt", ".md", ".py", ".csv", ".json"}:
            return path.read_text(encoding="utf-8", errors="ignore")[:8000]
        from file_and_pdf_intelligence import read_document_text
        return read_document_text(path)[:8000]
    except Exception:
        return ""


def build_local_index(roots: list[Path] | None = None, max_files: int = 250) -> str:
    scan_roots = roots or [Path.home() / "Documents", Path.home() / "Desktop"]
    docs = []
    for root in scan_roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d.lower() not in _SKIP_DIRS and not d.startswith(".")]
            for fn in filenames:
                if fn.lower() in _SKIP_FILES or fn.startswith("."):
                    continue
                p = Path(dirpath) / fn
                if p.suffix.lower() not in _ALLOWED_EXTS:
                    continue
                if p.stat().st_size > 2 * 1024 * 1024:
                    continue
                txt = _safe_read(p).strip()
                if not txt:
                    continue
                docs.append({
                    "path": str(p),
                    "name": p.name,
                    "snippet": txt[:600],
                    "tokens": dict(Counter(_tokenize(f"{p.name} {txt}")).most_common(80)),
                })
                if len(docs) >= max_files:
                    break
            if len(docs) >= max_files:
                break

    payload = {"built_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "docs": docs}
    RAG_INDEX_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return f"Indexed {len(docs)} local document(s) safely (skipped secrets, .env, venv, and .git)."


def search_local_rag(query: str, top_k: int = 5) -> str:
    if not RAG_INDEX_FILE.exists():
        build_local_index()
    try:
        data = json.loads(RAG_INDEX_FILE.read_text(encoding="utf-8"))
        docs = data.get("docs", [])
    except Exception:
        return "Local index could not be read. Say 'rebuild local index'."
    if not docs:
        return "No indexed documents found. Say 'rebuild local index'."

    q_tokens = _tokenize(query)
    if not q_tokens:
        return "Please provide search keywords."

    n_docs = len(docs)
    df: Counter = Counter()
    for d in docs:
        for tok in d.get("tokens", {}):
            df[tok] += 1

    scored = []
    for d in docs:
        tf = d.get("tokens", {})
        score = 0.0
        for qt in q_tokens:
            if qt in tf:
                idf = math.log((n_docs + 1) / (df[qt] + 1)) + 1.0
                score += tf[qt] * idf
        if score > 0:
            scored.append((score, d))

    scored.sort(key=lambda x: -x[0])
    if not scored:
        return f"No local documents matched '{query}'."

    lines = [f"Top local matches for '{query}':"]
    for _, d in scored[:top_k]:
        preview = re.sub(r"\s+", " ", d.get("snippet", "")).strip()[:140]
        lines.append(f"- {d['name']} ({d['path']}): {preview}...")
    return "\n".join(lines)


def handle_rag_command(command: str) -> str | None:
    low = (command or "").lower().strip(" .!?")
    if low in {"rebuild local index", "index my documents", "index local files", "update knowledge index"}:
        return build_local_index()
    m_rag = re.match(r"^(?:search\s+my\s+files\s+for|find\s+in\s+my\s+documents|rag\s+search)\s+(.+)$", low)
    if m_rag:
        return search_local_rag(m_rag.group(1))
    return None