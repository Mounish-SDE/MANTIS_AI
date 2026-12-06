import re
from html.parser import HTMLParser
from pathlib import Path

import ollama
import requests


BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}
API_HEADERS = {
    "User-Agent": "MANTIS-Desktop-Assistant/1.0 (local-windows-app)",
    "Accept": "application/json",
}
MODEL_NAME = "qwen2.5:3b"


class _CleanTextParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header"}

    def __init__(self):
        super().__init__()
        self._skip_depth = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in self.SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag.lower() in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self.chunks.append(text)

    def get_text(self) -> str:
        joined = " ".join(self.chunks)
        return re.sub(r"\s+", " ", joined).strip()


def _resolve_file(file_path: str) -> Path:
    cleaned = file_path.strip().strip('"').strip("'")
    p = Path(cleaned).expanduser()
    if p.exists():
        return p
    for folder in ("Downloads", "Documents", "Desktop"):
        candidate = Path.home() / folder / cleaned
        if candidate.exists():
            return candidate
    return p


def web_search(query: str, max_results: int = 5) -> str:
    query = (query or "").strip()
    if not query:
        return "Please provide a search query."

    # 1. Primary: ddgs (DuckDuckGo Search)
    try:
        from ddgs import DDGS

        results = list(DDGS().text(query, max_results=max_results))
        if results:
            lines = [f"Search results for '{query}':"]
            for i, r in enumerate(results, 1):
                title = (r.get("title") or "Result").strip()
                snippet = re.sub(r"\s+", " ", (r.get("body") or "")).strip()
                url = (r.get("href") or "").strip()
                lines.append(f"{i}. {title} — {snippet} ({url})")
            return "\n".join(lines)
    except Exception:
        pass

    # 2. Fallback: Wikipedia Search API
    try:
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "format": "json",
                "srlimit": max_results,
            },
            headers=API_HEADERS,
            timeout=10,
        )
        if resp.status_code == 200 and "json" in resp.headers.get("Content-Type", "").lower():
            data = resp.json()
            hits = data.get("query", {}).get("search", [])
            if hits:
                lines = [f"Wikipedia results for '{query}':"]
                for i, h in enumerate(hits, 1):
                    clean_snip = re.sub(r"<[^>]+>", "", h.get("snippet", ""))
                    title = h.get("title", "")
                    wiki_url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                    lines.append(f"{i}. {title} — {clean_snip} ({wiki_url})")
                return "\n".join(lines)
    except Exception as e:
        return f"Web search failed: {e}"

    return f"No web results found for '{query}'."


def fetch_webpage(url: str, max_chars: int = 5000) -> str:
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=12)
        resp.raise_for_status()
        parser = _CleanTextParser()
        parser.feed(resp.text)
        text = parser.get_text()
        if not text:
            return "Page loaded, but no readable text was found."
        return text[:max_chars]
    except Exception as e:
        return f"Could not fetch webpage: {e}"


def _ask_llm(prompt: str) -> str:
    resp = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        keep_alive="15m",
        options={"temperature": 0.2, "num_predict": 220, "num_ctx": 2048},
    )
    return resp["message"]["content"].strip()


def summarize_webpage(url: str, question: str = "") -> str:
    text = fetch_webpage(url, max_chars=4500)
    if text.startswith("Could not fetch") or text.startswith("Page loaded, but"):
        return text

    task = (
        f"Answer this question using the webpage text: {question}"
        if question
        else "Summarize the key points of this webpage clearly in 4-5 concise bullet points."
    )
    return _ask_llm(f"{task}\n\nWebpage content:\n{text}")


def read_pdf(file_path: str, max_pages: int = 10) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "pypdf is not installed. Run: pip install pypdf"

    path = _resolve_file(file_path)
    if not path.exists():
        return f"PDF file not found: {file_path}"

    try:
        reader = PdfReader(str(path))
        total_pages = len(reader.pages)
        pages_to_read = min(total_pages, max_pages)
        chunks = []
        for idx in range(pages_to_read):
            page_text = reader.pages[idx].extract_text() or ""
            if page_text.strip():
                chunks.append(f"[Page {idx + 1}] {page_text.strip()}")
        if not chunks:
            return f"'{path.name}' has {total_pages} page(s), but no extractable text (it may be a scanned image PDF)."
        return "\n\n".join(chunks)[:6000]
    except Exception as e:
        return f"Could not read PDF: {e}"


def summarize_pdf(file_path: str, question: str = "") -> str:
    text = read_pdf(file_path, max_pages=10)
    if text.startswith(("pypdf is not installed", "PDF file not found", "Could not read PDF")) or "no extractable text" in text:
        return text

    task = (
        f"Answer this question based on the PDF text: {question}"
        if question
        else "Summarize this PDF clearly in 4-5 concise bullet points."
    )
    return _ask_llm(f"{task}\n\nPDF content:\n{text[:4500]}")


def research_topic(topic: str) -> str:
    search_output = web_search(topic, max_results=4)
    if search_output.startswith(("Please provide", "Web search failed", "No web results")):
        return search_output

    summary = _ask_llm(
        f"Using ONLY these search results, give a clear, accurate 3-4 sentence answer about '{topic}'.\n\n{search_output}"
    )
    return f"{summary}\n\nSources:\n{search_output}"