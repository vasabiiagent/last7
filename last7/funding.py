"""Optional, voluntary funding configuration. Pure validation; no network, no wallet access.

Only syntax is checked here (format + checksum where one exists in hashlib). That a
syntactically valid address is controlled by the maintainer and on the right network
must be confirmed by the maintainer. Payment stays disabled until both addresses validate.
"""
import hashlib
import json
import re
from pathlib import Path

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
NETWORKS = {
    "USDT_BEP20_ADDRESS": {"network": "BNB Smart Chain (BEP20)", "token": "USDT (Binance-Peg, bridged)"},
    "USDT_TRC20_ADDRESS": {"network": "TRON (TRC20)", "token": "USDT (Tether-issued on TRON)"},
}


def valid_bep20(addr) -> bool:
    return isinstance(addr, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", addr) is not None \
        and int(addr, 16) != 0


def valid_trc20(addr) -> bool:
    if not isinstance(addr, str) or not re.fullmatch(rf"T[{B58}]{{33}}", addr):
        return False
    n = 0
    for c in addr:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes(25, "big")
    return raw[0] == 0x41 and hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] == raw[21:]


VALIDATORS = {"USDT_BEP20_ADDRESS": valid_bep20, "USDT_TRC20_ADDRESS": valid_trc20}


def status(config: dict) -> dict:
    """Per-network readiness. Funding is enabled only when EVERY configured address validates and both are set."""
    nets = {k: bool(v(config.get(k))) for k, v in VALIDATORS.items()}
    return {"networks": nets, "enabled": all(nets.values()),
            "missing": [k for k, ok in nets.items() if not ok]}


def load(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# --- Terminal support command and one-time hint (human-facing output only) ---
PAGE_URL = "https://vasabiiagent.github.io/last7/support/"
SUGGESTED_USDT = 15


def _state_file() -> Path:
    import os
    base = os.environ.get("LAST7_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".config", "last7")
    return Path(base) / "support.json"


def _state() -> dict:
    return load(_state_file())


def _save(state: dict) -> bool:
    try:
        path = _state_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
        return True
    except OSError:
        return False


def dismiss() -> bool:
    return _save({**_state(), "dismissed": True})


def hint_lines(stream=None) -> list:
    """One short optional message, shown at most once, only on an interactive terminal.

    Never shown for redirected/machine output, and never after dismissal."""
    import os
    import sys
    stream = sys.stdout if stream is None else stream
    if os.environ.get("LAST7_NO_SUPPORT_HINT") or os.environ.get("CI") \
            or not getattr(stream, "isatty", lambda: False)():
        return []
    state = _state()
    if state.get("dismissed") or state.get("hint_shown"):
        return []
    _save({**state, "hint_shown": True})
    return [f"LAST7 is free and MIT-licensed. Optional support (suggested {SUGGESTED_USDT} USDT): "
            "`last7 support`. Hide permanently: `last7 support --dismiss`."]


def support_text() -> str:
    cfg = load(Path(__file__).resolve().parent.parent / "site" / "support" / "config.json")
    lines = ["LAST7 is free and MIT-licensed. Support is voluntary and never unlocks features.",
             f"Suggested: {SUGGESTED_USDT} USDT (any amount; one-time).", f"Page with QR codes: {PAGE_URL}"]
    for key, meta in NETWORKS.items():
        addr = cfg.get(key)
        if VALIDATORS[key](addr):
            lines.append(f"  {meta['network']}: {addr}")
    lines.append("Verify the network and address on the page before sending. BEP20 and TRC20 are not interchangeable.")
    return "\n".join(lines)
