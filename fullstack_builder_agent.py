import json
import os
import re
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

import config

PROJECTS_DIR = Path.home() / "Documents" / "MANTIS_Projects"
_GROQ_SESSION = requests.Session()
_ALLOWED_PACKAGES = {"react", "react-dom", "next", "lucide-react", "@supabase/supabase-js"}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "fullstack-app").lower()).strip("-")
    return slug[:36] or f"app-{datetime.now().strftime('%H%M%S')}"


def _strip_fences(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned)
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
                    "temperature": 0.15,
                    "reasoning_effort": "low",
                },
                timeout=45,
            )
            if resp.status_code == 200:
                out = _strip_fences(resp.json()["choices"][0]["message"].get("content") or "")
                if out:
                    return out
        except Exception:
            continue
    return ""


def _parse_files(raw: str) -> dict[str, str]:
    pattern = re.compile(
        r"===FILE:\s*([A-Za-z0-9_.\-/]+)\s*===\s*(.*?)(?:===END_FILE===|(?====FILE:)|\Z)",
        re.DOTALL,
    )
    out: dict[str, str] = {}
    for rel_path, content in pattern.findall(raw):
        norm = rel_path.strip().lstrip("/").replace("\\", "/")
        if norm and ".." not in norm:
            cleaned = _strip_fences(content)
            cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*$", "", cleaned, flags=re.MULTILINE).strip()
            if cleaned:
                out[norm] = cleaned
    return out


def _find_disallowed_imports(all_files: dict[str, str]) -> list[str]:
    issues: list[str] = []
    import_re = re.compile(r"""(?:import|from)\s+['"]([^'"]+)['"]""")
    for path, content in all_files.items():
        if not path.endswith((".ts", ".tsx", ".js", ".jsx")):
            continue
        for mod in import_re.findall(content):
            if mod.startswith((".", "@/")):
                continue
            pkg_root = "/".join(mod.split("/")[:2]) if mod.startswith("@") else mod.split("/")[0]
            if pkg_root not in _ALLOWED_PACKAGES:
                issues.append(f"{path}: disallowed import '{mod}' (not in package.json)")
    return issues


def _write_scaffold(project_dir: Path, app_name: str) -> None:
    pkg = {
        "name": app_name,
        "version": "0.1.0",
        "private": True,
        "scripts": {
            "dev": "next dev",
            "build": "next build",
            "start": "next start",
            "lint": "next lint",
        },
        "dependencies": {
            "@supabase/supabase-js": "^2.49.1",
            "lucide-react": "^0.475.0",
            "next": "^15.1.6",
            "react": "^19.0.0",
            "react-dom": "^19.0.0",
        },
        "devDependencies": {
            "@tailwindcss/postcss": "^4.0.0",
            "@types/node": "^22.0.0",
            "@types/react": "^19.0.0",
            "@types/react-dom": "^19.0.0",
            "tailwindcss": "^4.0.0",
            "typescript": "^5.7.3",
        },
    }
    tsconfig = {
        "compilerOptions": {
            "target": "ES2017",
            "lib": ["dom", "dom.iterable", "esnext"],
            "allowJs": True,
            "skipLibCheck": True,
            "strict": True,
            "noEmit": True,
            "esModuleInterop": True,
            "module": "esnext",
            "moduleResolution": "bundler",
            "resolveJsonModule": True,
            "isolatedModules": True,
            "jsx": "preserve",
            "incremental": True,
            "plugins": [{"name": "next"}],
            "paths": {"@/*": ["./src/*"]},
        },
        "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
        "exclude": ["node_modules"],
    }

    (project_dir / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    (project_dir / "tsconfig.json").write_text(json.dumps(tsconfig, indent=2), encoding="utf-8")
    (project_dir / "next.config.mjs").write_text(
        "/** @type {import('next').NextConfig} */\n"
        "const nextConfig = { images: { unoptimized: true } };\n"
        "export default nextConfig;\n",
        encoding="utf-8",
    )
    (project_dir / "postcss.config.mjs").write_text(
        "const config = { plugins: { '@tailwindcss/postcss': {} } };\nexport default config;\n",
        encoding="utf-8",
    )

    sb_url = getattr(config, "SUPABASE_URL", os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")).strip()
    sb_key = getattr(config, "SUPABASE_ANON_KEY", os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")).strip()
    (project_dir / ".env.local.example").write_text(
        "NEXT_PUBLIC_SUPABASE_URL=[https://your-project.supabase.co](https://your-project.supabase.co)\n"
        "NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key\n",
        encoding="utf-8",
    )
    if sb_url and sb_key:
        (project_dir / ".env.local").write_text(
            f"NEXT_PUBLIC_SUPABASE_URL={sb_url}\nNEXT_PUBLIC_SUPABASE_ANON_KEY={sb_key}\n",
            encoding="utf-8",
        )


def _run_cmd(cmd: str, cwd: Path, timeout: int = 180) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        shell=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def _find_free_port(start: int = 3000) -> int:
    for p in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return 3000


def build_fullstack_app(request_text: str) -> str:
    groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
    if not groq_key:
        return "GROQ_API_KEY is missing in config.py."
    if not shutil.which("npm"):
        return "Node.js / npm is not installed."

    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = _slugify(
        re.sub(
            r"\b(build|create|make|develop|full\s*stack|complete|website|web\s*app|app|with|supabase|nextjs|next\.js|a|an)\b",
            "",
            request_text,
            flags=re.IGNORECASE,
        )
    )
    project_dir = PROJECTS_DIR / f"{slug}-{datetime.now().strftime('%H%M%S')}"
    project_dir.mkdir(parents=True, exist_ok=True)
    _write_scaffold(project_dir, slug)

    pkg_rules = (
        "CRITICAL RULES:\n"
        "- Do NOT put markdown code fences (```ts, ```css, etc.) inside ===FILE: ...=== blocks.\n"
        "- ONLY import from: `react`, `next/*`, `lucide-react`, `@supabase/supabase-js`, or `@/*`.\n"
        "- NEVER import `next-auth`, `next-auth/react`, `axios`, `zod`, `clsx`, or any other npm package.\n"
    )

    # Stage 1: Database schema + core types & supabase client
    stage1_prompt = (
        f"You are a senior full-stack architect. Design the database and core files for: {request_text}.\n"
        f"{pkg_rules}"
        "Output ONLY these 4 files using ===FILE: path=== ... ===END_FILE===:\n"
        "1. ===FILE: supabase/schema.sql===\n"
        "Complete PostgreSQL schema with tables, foreign keys, indexes, RLS policies, and storage bucket setup.\n"
        "2. ===FILE: src/types/database.ts===\n"
        "Strict TypeScript interfaces matching all tables.\n"
        "3. ===FILE: src/lib/supabase.ts===\n"
        "Browser-safe Supabase client using NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY "
        "(never hardcode keys; export `supabase` and `isSupabaseConfigured` boolean).\n"
        "4. ===FILE: src/app/globals.css===\n"
        "Plain CSS starting with `@import \"tailwindcss\";` plus clean scrollbar & theme variables.\n"
    )

    # Stage 2: Layout, Auth, and Navigation Shell
    stage2_prompt = (
        f"You are a senior Next.js 15 + TypeScript + Tailwind engineer. Build the layout, auth modal/gate, and main app shell for: {request_text}.\n"
        f"{pkg_rules}"
        "Use `@/lib/supabase` (exports `supabase`, `isSupabaseConfigured`) for Supabase Auth (`signInWithPassword`, `signUp`, `resetPasswordForEmail`, `signOut`) — NEVER use `next-auth`.\n"
        "Output ONLY these files using ===FILE: path=== ... ===END_FILE===:\n"
        "1. ===FILE: src/app/layout.tsx===\n"
        "(Import `./globals.css`; export default RootLayout)\n"
        "2. ===FILE: src/components/AuthView.tsx===\n"
        "(Export `AuthView` component with Login, Register, Forgot Password via Supabase Auth + working local demo-mode fallback if `isSupabaseConfigured` is false)\n"
        "3. ===FILE: src/components/Sidebar.tsx===\n"
        "(Export `Sidebar` component: responsive desktop sidebar + mobile bottom bar with active tab state)\n"
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_call_groq, stage1_prompt, 5000)
        f2 = pool.submit(_call_groq, stage2_prompt, 5000)
        raw1, raw2 = f1.result(), f2.result()

    all_files: dict[str, str] = {}
    all_files.update(_parse_files(raw1))
    all_files.update(_parse_files(raw2))

    # Guarantee valid Tailwind v4 CSS in globals.css
    css_text = all_files.get("src/app/globals.css", "")
    if '@import "tailwindcss"' not in css_text and "@import 'tailwindcss'" not in css_text:
        css_text = '@import "tailwindcss";\n\n' + css_text
    all_files["src/app/globals.css"] = css_text

    # Stage 3: Split into 3 parallel calls (1 file per call) so none get truncated
    types_ref = all_files.get("src/types/database.ts", "")[:2200]
    shared_ctx = (
        f"Project: {request_text}\n{pkg_rules}"
        f"Available imports:\n"
        f"- `@/lib/supabase` (exports `supabase`, `isSupabaseConfigured`)\n"
        f"- `@/types/database`:\n{types_ref}\n"
    )

    p_feed = (
        f"{shared_ctx}\n"
        "Output ONLY this single file using ===FILE: src/components/FeedView.tsx=== ... ===END_FILE===:\n"
        "Export `FeedView` (`'use client';`): Stories strip + story viewer modal, feed posts with images/videos, "
        "like/unlike, comment, save, share, create post modal with image/video upload, and clean loading/empty states + local demo fallback when `!isSupabaseConfigured`."
    )
    p_views = (
        f"{shared_ctx}\n"
        "Output ONLY this single file using ===FILE: src/components/ExploreMessagesProfile.tsx=== ... ===END_FILE===:\n"
        "Export named components `ExploreView`, `MessagesView`, `NotificationsView`, and `ProfileView` (`'use client';`) "
        "with search, trending posts, follow/unfollow, bio edit, DMs, and notifications using Supabase + local demo fallback when `!isSupabaseConfigured`."
    )
    p_page = (
        f"{shared_ctx}\n"
        "Existing components to import:\n"
        "- `AuthView` from `@/components/AuthView`\n"
        "- `Sidebar` from `@/components/Sidebar`\n"
        "- `FeedView` from `@/components/FeedView`\n"
        "- `ExploreView, MessagesView, NotificationsView, ProfileView` from `@/components/ExploreMessagesProfile`\n\n"
        "Output ONLY this single file using ===FILE: src/app/page.tsx=== ... ===END_FILE===:\n"
        "Write a complete `'use client';` default export `HomePage` that renders `Sidebar`, switches cleanly between "
        "`FeedView`, `ExploreView`, `MessagesView`, `NotificationsView`, `ProfileView`, and `AuthView` (with session persistence & demo mode so `/` renders immediately with rich Instagram-style UI)."
    )

    with ThreadPoolExecutor(max_workers=3) as pool:
        r_feed = pool.submit(_call_groq, p_feed, 4500)
        r_views = pool.submit(_call_groq, p_views, 5500)
        r_page = pool.submit(_call_groq, p_page, 4000)
        all_files.update(_parse_files(r_feed.result()))
        all_files.update(_parse_files(r_views.result()))
        all_files.update(_parse_files(r_page.result()))

    # Guarantee src/app/page.tsx exists before proceeding
    if "src/app/page.tsx" not in all_files or not all_files["src/app/page.tsx"].strip():
        all_files.update(_parse_files(_call_groq(p_page, max_tokens=4000)))

    for rel_path, content in all_files.items():
        target = project_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    # Stage 4: npm install + import & TypeScript verification + auto-fix
    rc_npm, npm_out = _run_cmd("npm install --no-audit --no-fund", project_dir, timeout=240)
    if rc_npm != 0:
        return f"Project created at {project_dir}, but npm install failed:\n{npm_out[-400:]}"

    ts_status = "TypeScript check passed with 0 errors."
    for _ in range(2):
        disallowed = _find_disallowed_imports(all_files)
        rc_tsc, tsc_out = _run_cmd("npx tsc --noEmit", project_dir, timeout=90)
        if rc_tsc == 0 and not disallowed:
            ts_status = "TypeScript check passed with 0 errors."
            break
        err_summary = "\n".join(disallowed) + "\n" + tsc_out
        ts_status = f"TypeScript warnings:\n{err_summary[-400:]}"

        err_files = [
            f"===CURRENT {p}===\n{c[:3000]}"
            for p, c in all_files.items()
            if p in err_summary or Path(p).name in err_summary
        ]
        fix_prompt = (
            f"{pkg_rules}\n"
            "Fix ALL disallowed imports and TypeScript errors below. Output ONLY the corrected files using ===FILE: path=== ... ===END_FILE===:\n"
            f"ERRORS:\n{err_summary[:2500]}\n\n"
            + "\n\n".join(err_files[:4])
        )
        fixes = _parse_files(_call_groq(fix_prompt, max_tokens=6000))
        if not fixes:
            break
        all_files.update(fixes)
        for rel_path, content in fixes.items():
            target = project_dir / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    # Stage 5: Launch dev server
    port = _find_free_port(3000)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        f"npx next dev -p {port}",
        cwd=str(project_dir),
        shell=True,
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://localhost:{port}"
    for _ in range(25):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.3)

    try:
        os.startfile(url)
    except Exception:
        pass

    return (
        f"Full-stack Next.js + Supabase project built: {project_dir}\n"
        f"Files: {', '.join(sorted(all_files.keys()))}\n"
        f"{ts_status}\n"
        f"Database schema: {project_dir / 'supabase' / 'schema.sql'} (run in Supabase SQL Editor)\n"
        f"Live URL: {url}"
    )