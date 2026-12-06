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
