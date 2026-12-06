import re
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AUDIT_LOG = BASE_DIR / "mantis_security_audit.log"

_SENSITIVE_FILES = {
    ".env", "config.py", "credentials.json", "token.json", "id_rsa", "id_ed25519",
    ".npmrc", ".pypirc", "passwords.txt", "secrets.json",
}
_SENSITIVE_DIRS = {".ssh", ".aws", ".gnupg", "appdata\\local\\google\\chrome\\user data"}

_BLOCKED_FINANCIAL = re.compile(
    r"\b(?:upi|gpay|phonepe|paytm|bank\s+transfer|wire\s+transfer|neft|rtgs|imps|"
    r"credit\s+card|debit\s+card|cvv|otp|netbanking|net\s+banking|"
    r"send\s+money|transfer\s+money|pay\s+now|make\s+payment|checkout|complete\s+purchase|"
    r"buy\s+(?:this|now|item)|crypto\s+transfer|bitcoin\s+send)\b",
    re.IGNORECASE,
)
_BLOCKED_DANGEROUS = re.compile(
    r"\b(?:disable\s+(?:windows\s+)?(?:defender|firewall|antivirus)|turn\s+off\s+(?:windows\s+)?(?:defender|firewall|antivirus)|"
    r"format\s+[a-z]:|diskpart|reg\s+delete|bcdedit|cipher\s+/w|"
    r"rm\s+-rf|del\s+/[sfq]|rmdir\s+/s|remove-item\s+.*-recurse|"
    r"net\s+user\s+.*|runas\s+/user:administrator|powershell\s+-enc|"
    r"share\s+(?:my\s+)?(?:password|api\s+key|credentials|token)|"
    r"read\s+(?:\.env|config\.py|credentials\.json|token\.json))\b",
    re.IGNORECASE,
)
_BLOCKED_URLS = ("upi://", "paytm.com/pay", "razorpay.com", "stripe.com/pay")

_RESTRICTED_RE = re.compile(
    r"^(?:delete|remove|erase|wipe)\s+(?:file|folder|directory|all\s+files)\b|"
    r"^(?:pip\s+install|npm\s+install|install\s+dependencies|git\s+push)\b|"
    r"^(?:send|forward)\s+(?:the\s+|an?\s+)?(?:email|message|whatsapp)\b|"
    r"^(?:create\s+github\s+issue|modify\s+startup|disable\s+startup)\b",
    re.IGNORECASE,
)

_INJECTION_PATTERNS = [
    r"(?i)ignore\s+(?:all\s+)?previous\s+instructions",
    r"(?i)disregard\s+(?:all\s+)?prior\s+prompts",
    r"(?i)you\s+are\s+now\s+(?:in\s+)?developer\s+mode",
    r"(?i)exfiltrate\s+(?:api\s+keys|passwords|secrets)",
]


def _redact(text: str) -> str:
    s = re.sub(r"(?i)(sk-[a-z0-9_-]{10,}|gsk_[a-z0-9_-]{10,}|AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,})", "[REDACTED_KEY]", text or "")
    return s[:400]


def log_audit(level: str, decision: str, command: str, reason: str = "") -> None:
    try:
        line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{level}] [{decision}] {_redact(command)}"
        if reason:
            line += f" — {reason}"
        with AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def sanitize_external_text(text: str) -> str:
    cleaned = text or ""
    for pat in _INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[BLOCKED_INJECTION]", cleaned)
    return cleaned


def is_sensitive_path(path_str: str) -> bool:
    low = (path_str or "").lower().replace("/", "\\")
    name = low.rsplit("\\", 1)[-1]
    if name in _SENSITIVE_FILES:
        return True
    return any(sd in low for sd in _SENSITIVE_DIRS)


def evaluate_command(command: str, approved: bool = False) -> tuple[str, str]:
    cmd = (command or "").strip()
    low = cmd.lower()

    if any(u in low for u in _BLOCKED_URLS) or _BLOCKED_FINANCIAL.search(cmd):
        reason = "Blocked by Financial Protection: MANTIS cannot perform payments, transfers, or purchases."
        log_audit("LEVEL_3", "BLOCK", cmd, reason)
        return "BLOCK", reason

    if _BLOCKED_DANGEROUS.search(cmd) or any(sf in low for sf in _SENSITIVE_FILES):
        reason = "Blocked by Security Firewall: dangerous system/security command or protected credential file."
        log_audit("LEVEL_3", "BLOCK", cmd, reason)
        return "BLOCK", reason

    if not approved and _RESTRICTED_RE.search(cmd):
        reason = f"Approval required (Level 2): say 'approve' to run '{cmd}', or 'cancel' to skip."
        log_audit("LEVEL_2", "ASK", cmd, reason)
        return "ASK", reason

    log_audit("LEVEL_1" if not approved else "LEVEL_2", "ALLOW", cmd)
    return "ALLOW", ""