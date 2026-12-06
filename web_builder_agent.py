import os
import re
import socket
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

import config

PROJECTS_DIR = Path.home() / "Documents" / "MANTIS_Projects"
_GROQ_SESSION = requests.Session()
_ACTIVE_SERVERS: dict[str, int] = {}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "website").lower()).strip("-")
    return slug[:40] or f"site-{datetime.now().strftime('%H%M%S')}"


def _strip_code_fences(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _call_groq(prompt: str, max_tokens: int = 4096) -> str:
    groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
    if not groq_key:
        return ""
    for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
        try:
            resp = _GROQ_SESSION.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                    "reasoning_effort": "low",
                },
                timeout=35,
            )
            if resp.status_code == 200:
                out = _strip_code_fences(resp.json()["choices"][0]["message"].get("content") or "")
                if out:
                    return out
        except Exception:
            continue
    return ""


def _start_local_server(project_dir: Path) -> str:
    key = str(project_dir)
    if key in _ACTIVE_SERVERS:
        return f"http://127.0.0.1:{_ACTIVE_SERVERS[key]}/"

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    py_exe = Path(sys.executable)
    pythonw = py_exe.with_name("pythonw.exe")
    runner = str(pythonw if pythonw.exists() else py_exe)

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        [runner, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(project_dir)],
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _ACTIVE_SERVERS[key] = port

    import time
    for _ in range(15):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                break
        except OSError:
            time.sleep(0.1)

    return f"http://127.0.0.1:{port}/"


def _deploy_to_netlify(zip_path: Path) -> str | None:
    token = getattr(config, "NETLIFY_TOKEN", os.environ.get("NETLIFY_TOKEN", "")).strip()
    if not token:
        return None
    try:
        with open(zip_path, "rb") as f:
            resp = requests.post(
                "https://api.netlify.com/api/v1/sites",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/zip",
                },
                data=f.read(),
                timeout=30,
            )
        if resp.status_code in (200, 201):
            data = resp.json()
            return data.get("ssl_url") or data.get("url")
    except Exception:
        pass
    return None


def build_website(request_text: str) -> str:
    groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
    if not groq_key:
        return "GROQ_API_KEY is missing in config.py."

    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = _slugify(
        re.sub(r"\b(build|create|make|develop|website|web app|site|a|an|for)\b", "", request_text, flags=re.IGNORECASE)
    )
    project_dir = PROJECTS_DIR / f"{slug}-{datetime.now().strftime('%H%M%S')}"
    project_dir.mkdir(parents=True, exist_ok=True)

    html_prompt = (
        f"You are a senior frontend engineer. Build ONLY the complete `index.html` for a fully functional, real-world web application: {request_text}.\n"
        "Requirements:\n"
        "- Include <link rel=\"stylesheet\" href=\"styles.css\"> and <script src=\"app.js\" defer></script>.\n"
        "- Include full UI containers with clear semantic IDs and classes for all real features (navigation/sidebar, search bar, main interactive feed/content, create/upload modal with <input type=\"file\" accept=\"image/*\">, detail/story modal, user profile view, notifications/saved items, and responsive mobile bottom bar).\n"
        "- Use crisp inline SVG icons for UI buttons.\n"
        "- Return ONLY raw HTML starting with <!DOCTYPE html>. No markdown fences, no explanations."
    )
    html_code = _call_groq(html_prompt, max_tokens=4096)
    if "<html" not in html_code.lower():
        return "Could not generate index.html. Please try again."
    if "styles.css" not in html_code:
        html_code = html_code.replace("</head>", '  <link rel="stylesheet" href="styles.css">\n</head>', 1)
    if "app.js" not in html_code:
        html_code = html_code.replace("</body>", '  <script src="app.js" defer></script>\n</body>', 1)

    css_prompt = (
        f"You are a senior UI/CSS designer. Write ONLY the complete `styles.css` for this application: {request_text}.\n"
        "Here is the exact `index.html` it must style:\n"
        f"{html_code}\n\n"
        "Requirements:\n"
        "- Polished, authentic, modern design (clean typography, spacing, borders, dark/light contrast, smooth hover & heart animations, gradient story rings if social app, sticky sidebar/header, responsive mobile layout).\n"
        "- Style every single ID, class, modal, form, button, grid, and hidden state (`.hidden { display: none !important; }`) used in `index.html`.\n"
        "- Return ONLY raw CSS. No markdown fences, no explanations."
    )
    js_prompt = (
        f"You are a senior JavaScript engineer. Write ONLY the complete, bug-free `app.js` so this application works like a real product: {request_text}.\n"
        "Here is the exact `index.html` it must control:\n"
        f"{html_code}\n\n"
        "Requirements:\n"
        "- Populate rich initial sample data using real photography URLs (`https://picsum.photos/seed/<unique_word>/800/800` for posts and `https://picsum.photos/seed/<user>/150/150` for avatars — NEVER gray placeholder boxes).\n"
        "- Implement EVERY interactive feature end-to-end: navigation tabs/views, search/filtering, creating new posts/items (reading real uploaded images with `FileReader` + URL fallback), likes/double-tap heart, live comments, bookmarking/saving, follow/unfollow, story/detail modals, profile editing, and full `localStorage` persistence.\n"
        "- Guard all DOM queries safely (`?.`) so zero console errors occur.\n"
        "- Return ONLY raw JavaScript. No markdown fences, no explanations."
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_css = pool.submit(_call_groq, css_prompt, 4096)
        f_js = pool.submit(_call_groq, js_prompt, 6000)
        css_code = f_css.result()
        js_code = f_js.result()

    files = {"index.html": html_code, "styles.css": css_code, "app.js": js_code}
    created_names = []
    for fname, content in files.items():
        if content:
            (project_dir / fname).write_text(content, encoding="utf-8")
            created_names.append(fname)

    zip_path = PROJECTS_DIR / f"{project_dir.name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in created_names:
            zf.write(project_dir / fname, arcname=fname)

    local_url = _start_local_server(project_dir)
    live_url = _deploy_to_netlify(zip_path)

    try:
        os.startfile(live_url or local_url)
    except Exception:
        pass

    lines = [
        f"Website built: {project_dir.name}",
        f"Files ({', '.join(created_names)}): {project_dir}",
        f"Deploy ZIP: {zip_path}",
        f"Local Preview Link: {local_url}",
    ]
    if live_url:
        lines.append(f"Live Public Link: {live_url}")
    else:
        lines.append("Deploy tip: Drag the ZIP to https://app.netlify.com/drop (or add NETLIFY_TOKEN in config.py for automatic public links).")

    return "\n".join(lines)