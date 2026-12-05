"""Sensitive-path rules and best-effort secret redaction."""
import re
from pathlib import Path

EXCLUDED_DIRS = {
    ".git", "node_modules", "venv", ".venv", "__pycache__", "build", "dist",
    "target", ".tox", ".mypy_cache", ".pytest_cache", ".idea", ".next",
    "site-packages", ".ssh", ".aws", ".gnupg", "secrets", ".secrets", ".last7",
}
SENSITIVE_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".token", ".crt", ".kdbx",
    ".ppk", ".p8", ".gpg", ".tfstate", ".tfvars",
)
SENSITIVE_NAMES = {
    ".npmrc", ".pypirc", ".netrc", ".htpasswd", ".git-credentials",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "kubeconfig",
}
BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".pdf", ".zip",
    ".gz", ".tar", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".exe", ".dll", ".so",
    ".dylib", ".bin", ".class", ".jar", ".pyc", ".pyo", ".o", ".a", ".woff",
    ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".mov", ".avi", ".sqlite", ".db",
}

_REDACTED = "[REDACTED]"
_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_\w{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}"),
]
_URL_CREDS = re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")
_KEY_VALUE = re.compile(
    r"(?i)\b([\w-]*(?:password|passwd|secret|token|api[_-]?key|apikey|auth)[\w-]*)"
    r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|\S+)"
)


def is_sensitive_path(rel_path: str) -> bool:
    """True if a project-relative path looks like it holds secrets."""
    parts = rel_path.replace("\\", "/").split("/")
    if any(p.lower() in EXCLUDED_DIRS for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return (
        name == ".env"
        or name.startswith(".env.")
        or name in SENSITIVE_NAMES
        or name.endswith(SENSITIVE_SUFFIXES)
        or name.startswith(("credential", "secret"))
        or name.startswith("id_rsa")
    )


def redact(text: str) -> str:
    """Best-effort removal of secrets and the home directory path."""
    for pattern in _PATTERNS:
        text = pattern.sub(_REDACTED, text)
    text = _URL_CREDS.sub(_REDACTED, text)
    text = _KEY_VALUE.sub(lambda m: f"{m.group(1)}{m.group(2)}{_REDACTED}", text)
    try:
        home = str(Path.home())
    except RuntimeError:
        home = ""
    if len(home) > 1:
        text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    return text


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def sanitize(text: str) -> str:
    """Strip terminal control characters (ANSI escapes, bidi overrides)."""
    return _CONTROL.sub("", str(text))


def scrub(text: str) -> str:
    """Redact secrets and strip control characters; keep layout."""
    return sanitize(redact(str(text)))
