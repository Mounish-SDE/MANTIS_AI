import base64
import os
import re
from email.message import EmailMessage
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
CREDS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token.json"


def _github_headers() -> dict[str, str]:
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if not tok:
        try:
            import config
            tok = getattr(config, "GITHUB_TOKEN", "").strip()
        except Exception:
            pass
    hdrs = {"Accept": "application/vnd.github+json"}
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    return hdrs


def list_github_issues(repo_slug: str) -> str:
    clean = repo_slug.strip().replace("https://github.com/", "").strip("/")
    if "/" not in clean:
        return "Provide a GitHub repo as 'owner/repo'."
    try:
        r = requests.get(f"https://api.github.com/repos/{clean}/issues", headers=_github_headers(), params={"per_page": 5}, timeout=6)
        if r.status_code != 200:
            return f"GitHub API returned HTTP {r.status_code} for '{clean}'."
        issues = r.json()
        if not issues:
            return f"No open issues in {clean}."
        lines = [f"Open issues in {clean}:"]
        for it in issues:
            lines.append(f"- #{it.get('number')}: {it.get('title')}")
        return "\n".join(lines)
    except Exception as exc:
        return f"GitHub check failed: {exc}"


def _get_google_service(api_name: str, version: str, scopes: list[str]):
    if not CREDS_FILE.exists():
        return None, "Google OAuth not configured yet: place 'credentials.json' in MANTIS_AI to enable Gmail/Calendar."
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        return None, "Install 'google-api-python-client google-auth-oauthlib' to use Gmail/Calendar."

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_FILE), scopes)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build(api_name, version, credentials=creds), ""


def search_gmail(query: str = "is:unread") -> str:
    svc, err = _get_google_service("gmail", "v1", ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.compose"])
    if err:
        return err
    res = svc.users().messages().list(userId="me", q=query, maxResults=5).execute()
    msgs = res.get("messages", [])
    if not msgs:
        return f"No emails matching '{query}'."
    lines = [f"Gmail results ({query}):"]
    for m in msgs:
        detail = svc.users().messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject"]).execute()
        hdrs = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
        lines.append(f"- {hdrs.get('Subject', '(no subject)')} — {hdrs.get('From', '')}")
    return "\n".join(lines)


def create_gmail_draft(to_addr: str, subject: str, body: str) -> str:
    svc, err = _get_google_service("gmail", "v1", ["https://www.googleapis.com/auth/gmail.compose"])
    if err:
        return err
    msg = EmailMessage()
    msg.set_content(body)
    msg["To"] = to_addr
    msg["Subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    svc.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    return f"Saved Gmail draft to '{to_addr}' (not sent—open Gmail to review and send)."


def list_google_calendar() -> str:
    svc, err = _get_google_service("calendar", "v3", ["https://www.googleapis.com/auth/calendar.readonly"])
    if err:
        return err
    from datetime import datetime, timezone
    now_iso = datetime.now(timezone.utc).isoformat()
    res = svc.events().list(calendarId="primary", timeMin=now_iso, maxResults=5, singleEvents=True, orderBy="startTime").execute()
    items = res.get("items", [])
    if not items:
        return "No upcoming Google Calendar events."
    lines = ["Upcoming Google Calendar events:"]
    for ev in items:
        start = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date", "")
        lines.append(f"- {ev.get('summary', '(untitled)')} ({start})")
    return "\n".join(lines)


def handle_cloud_command(command: str) -> str | None:
    low = (command or "").lower().strip(" .!?")

    m_gh = re.match(r"^(?:list|show|track)\s+(?:github\s+)?issues\s+(?:in|for)\s+(.+)$", low)
    if m_gh:
        return list_github_issues(m_gh.group(1))
    if re.match(r"^create\s+github\s+issue\b", low):
        return "Approval required: confirm the repo, title, and GITHUB_TOKEN before creating a GitHub issue."
    m_gm = re.match(r"^(?:search|check|read)\s+(?:my\s+)?(?:gmail|emails?)(?:\s+for\s+(.+))?$", low)
    if m_gm:
        return search_gmail(m_gm.group(1) or "is:unread")
    if low in {"check google calendar", "upcoming calendar events", "my google calendar", "show google calendar"}:
        return list_google_calendar()
    return None