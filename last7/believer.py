"""Optional Early Believer badge: local verification of a signed purchase receipt. Never required, never networked.

LAST7 is free and complete without this module. A receipt is a small JSON file issued by the maintainer's checkout service AFTER the payment provider
confirmed the payment server-side; it carries an opaque order id and a date, no name, email or payment data. The signature is Ed25519 verified by the vetted
`cryptography` package (an OPTIONAL extra: `pip install last7[believer]`; LAST7 itself has zero runtime dependencies and never imports it outside this module) over a fixed string; the matching public key ships in support_config.json as `believer_public_key` (hex). While that key is not configured
(no approved payment infrastructure yet) no receipt can verify and nothing here ever pretends otherwise. No engine code imports this module, so no
failure here can affect LAST7 functionality.
"""
import json
import os
import re
from pathlib import Path

def _crypto():
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        return InvalidSignature, Ed25519PrivateKey, Ed25519PublicKey
    except ImportError:
        return None


def available() -> bool:
    return _crypto() is not None


def verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """Ed25519 verification by the vetted `cryptography` package (OpenSSL-backed). No custom cryptography: without the package, nothing verifies (fail closed)."""
    c = _crypto()
    if c is None or len(pub) != 32 or len(sig) != 64:
        return False
    try:
        c[2].from_public_bytes(pub).verify(sig, msg)
        return True
    except (c[0], ValueError, TypeError):
        return False


def sign(secret: bytes, msg: bytes) -> bytes:
    """For the maintainer's issuing service and tests only; the product never holds a secret key."""
    return _crypto()[1].from_private_bytes(secret).sign(msg)


def public_key(secret: bytes) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return _crypto()[1].from_private_bytes(secret).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


PRODUCT = "early-believer"
_ORDER = re.compile(r"[A-Za-z0-9_-]{6,80}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def message(receipt: dict) -> bytes:
    return f"last7-believer-v1|{receipt['product']}|{receipt['order']}|{receipt['issued']}".encode()


def configured_key():
    cfg = Path(__file__).resolve().parent / "support_config.json"
    try:
        v = json.loads(cfg.read_text(encoding="utf-8")).get("believer_public_key")
    except (OSError, ValueError):
        return None
    return bytes.fromhex(v) if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) else None


def check(receipt, key=None) -> dict:
    """{'valid': bool, 'reason': str}. Valid only with an exact schema, a configured issuing key and a good signature."""
    key = key if key is not None else configured_key()
    if not available():
        return {"valid": False, "reason": "the optional `cryptography` package is not installed, so receipts cannot be verified (pip install last7[believer])"}
    if key is None:
        return {"valid": False, "reason": "no issuing key is configured in this build, so no receipt can be verified (payment infrastructure not connected)"}
    try:
        ok = (isinstance(receipt, dict) and set(receipt) == {"v", "product", "order", "issued", "sig"} and receipt["v"] == 1 and receipt["product"] == PRODUCT
              and _ORDER.fullmatch(str(receipt["order"])) and _DATE.fullmatch(str(receipt["issued"])) and verify(key, message(receipt), bytes.fromhex(receipt["sig"])))
    except (ValueError, TypeError):
        ok = False
    return {"valid": bool(ok), "reason": "signature verified" if ok else "receipt malformed or signature invalid"}


def _file() -> Path:
    return Path(os.environ.get("LAST7_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".config", "last7")) / "believer.json"


def load():
    try:
        r = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return r if check(r)["valid"] else None   # a stored receipt is re-verified every time; never trusted by presence


def badge_line():
    r = load()
    return f"[ LAST7 · EARLY BELIEVER · order {r['order']} · {r['issued']} ]" if r else None


def run(argv) -> int:
    import sys
    act, arg = (argv + [None, None])[:2]
    if act in (None, "status"):
        b = badge_line()
        print(b or "No Early Believer receipt installed. LAST7 is fully functional without one; the badge changes nothing about what it can do.")
        return 0
    if act == "add" and arg:
        try:
            r = json.loads(Path(arg).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("error: receipt file unreadable", file=sys.stderr)
            return 2
        c = check(r)
        if not c["valid"]:
            print("receipt not accepted: " + c["reason"], file=sys.stderr)
            return 2
        try:
            f = _file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(r), encoding="utf-8")
        except OSError:
            print("could not save the receipt (LAST7 itself is unaffected)", file=sys.stderr)
            return 2
        print(badge_line())
        return 0
    if act == "remove":
        try:
            _file().unlink()
        except OSError:
            pass
        print("badge removed")
        return 0
    print("usage: last7 believer [status | add RECEIPT.json | remove]", file=sys.stderr)
    return 2
