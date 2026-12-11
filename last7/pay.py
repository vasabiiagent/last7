"""Optional $5 (5 USDT, BNB Smart Chain) payment: direct, user-initiated, read-only on-chain verification. No server, account, key or wallet access.

LAST7 is free and complete without this module; no engine code imports it. One verification = a few read-only JSON-RPC calls made only when the user
presses Verify (no polling, no telemetry). A CONFIRMED result means an on-chain transfer of the configured token to the configured address of at least the
required amount, with enough confirmations, was observed. It is NOT proof of who sent it: a public transaction hash can be submitted by anyone, and no
signed receipt is ever produced. Token symbols are never trusted: the log's emitting contract address must equal the configured contract.
"""
import json
import os
import re
import ssl
import sys
import time
import urllib.request
from pathlib import Path

CHAIN_ID = 56
CONTRACT = "0x55d398326f99059fF775485246999027B3197955"   # Binance-Peg BSC-USD (USDT) on BNB Smart Chain; symbol/decimals checked independently via RPC (evidence/mission-15-2)
DECIMALS = 18
REQUIRED = 5 * 10 ** DECIMALS
CONFIRMATIONS = 15
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"   # keccak256("Transfer(address,address,uint256)")
RPCS = ("https://bsc-dataseed.binance.org", "https://bsc-dataseed1.defibit.io")
EXPLORER = "https://bscscan.com"
_HASH = re.compile(r"0x[0-9a-fA-F]{64}")


class Unavailable(Exception):
    pass


def receiver():
    """(address, state): 'enabled' only when the maintainer has BOTH configured the public address and explicitly confirmed that exact string in
    `USDT_BEP20_RECEIVER_CONFIRMED` (after checking it in their own wallet). 'unconfirmed' / 'missing' keep payment disabled."""
    from . import funding
    cfg = funding.load(Path(__file__).resolve().parent / "support_config.json")
    a = cfg.get("USDT_BEP20_ADDRESS")
    if not funding.valid_bep20(a):
        return None, "missing"
    return (a, "enabled") if cfg.get("USDT_BEP20_RECEIVER_CONFIRMED") == a else (a, "unconfirmed")


def recipient():
    a, st = receiver()
    return a if st == "enabled" else None


def _ctx():
    ctx = ssl.create_default_context()
    if not ssl.get_default_verify_paths().cafile or not os.path.exists(ssl.get_default_verify_paths().cafile):   # python.org macOS builds ship no CA bundle
        for f in (os.environ.get("SSL_CERT_FILE", ""), "/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if f and os.path.exists(f):
                ctx.load_verify_locations(f)
                break
    return ctx   # certificate verification is never disabled


def rpc(method, params, rpcs=RPCS, timeout=8):
    last = "no endpoint"
    for url in rpcs:
        try:
            req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                         {"content-type": "application/json", "user-agent": "last7-verify"})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                d = json.loads(r.read(1 << 20))
            if "error" in d:
                last = "rpc error"
                continue
            return d.get("result")
        except (OSError, ValueError):
            last = "endpoint unreachable"
    raise Unavailable(last)


def _file() -> Path:
    return Path(os.environ.get("LAST7_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".config", "last7")) / "payments.json"


def records() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _record(tx, info):
    try:
        f = _file(); f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({**records(), tx.lower(): info}), encoding="utf-8")
    except OSError:
        pass   # a storage problem never changes the verification result or any LAST7 functionality


def _res(state, reason, **kw):
    return {"state": state, "reason": reason, **kw}


def verify(tx, call=rpc, to=None, now=None) -> dict:
    """state: CONFIRMED | PENDING | INVALID | UNAVAILABLE | DUPLICATE | DISABLED. Read-only; `call` is injectable for offline fixtures."""
    to = to if to is not None else recipient()
    if not to:
        return _res("DISABLED", "payment is not enabled: the receiving wallet has not been confirmed by the maintainer")
    tx = (tx or "").strip()
    if not _HASH.fullmatch(tx):
        return _res("INVALID", "that is not a transaction hash (0x followed by 64 hex characters)")
    tx = tx.lower()
    if tx in records():
        return _res("DUPLICATE", "this transaction was already recorded on this machine; a public hash is not proof of who sent it", tx=tx)
    try:
        chain = int(call("eth_chainId", []), 16)
        if chain != CHAIN_ID:
            return _res("INVALID", f"wrong network: the endpoint is chain {chain}, expected BNB Smart Chain ({CHAIN_ID})")
        rc = call("eth_getTransactionReceipt", [tx])
        if not rc:
            return _res("PENDING", "no mined receipt yet on BNB Smart Chain (still pending, or the hash is from another network)", tx=tx)
        if rc.get("status") != "0x1":
            return _res("INVALID", "the transaction failed on-chain", tx=tx)
        want, paid, others = to.lower(), 0, False
        for lg in rc.get("logs") or []:
            t = lg.get("topics") or []
            if len(t) != 3 or str(t[0]).lower() != TRANSFER or lg.get("removed"):
                continue
            if str(t[2]).lower() != "0x" + "0" * 24 + want[2:]:
                continue
            if str(lg.get("address", "")).lower() == CONTRACT.lower():
                paid += int(lg.get("data", "0x0"), 16)
            else:
                others = True
        if not paid:
            return _res("INVALID", "a token with the same destination was sent by a different contract: not the configured USDT" if others else
                        "no transfer of the configured USDT token to the receiving address in this transaction", tx=tx)
        if paid < REQUIRED:
            return _res("INVALID", f"insufficient amount: {paid / 10 ** DECIMALS:.6f} USDT received, 5 required", tx=tx)
        bn = int(rc["blockNumber"], 16)
        conf = int(call("eth_blockNumber", []), 16) - bn + 1
        if conf < CONFIRMATIONS:
            return _res("PENDING", f"{conf} of {CONFIRMATIONS} confirmations", tx=tx, confirmations=conf)
    except Unavailable as e:
        return _res("UNAVAILABLE", f"could not reach a public BNB Smart Chain RPC ({e}); nothing was recorded and LAST7 is unaffected")
    except (ValueError, TypeError, KeyError, AttributeError):
        return _res("UNAVAILABLE", "unexpected response from the RPC endpoint; nothing was recorded")
    info = {"block": bn, "amount_base_units": str(paid), "recorded_utc": time.strftime("%Y-%m-%d", time.gmtime(now if now is not None else time.time()))}
    _record(tx, info)
    return _res("CONFIRMED", "on-chain transfer confirmed. This is a local record of a public transfer, not verified purchaser identity.", tx=tx, confirmations=conf, **info)


def confirmed() -> bool:
    return bool(records())


def make_server(port=0, rcv=None, personal=None):
    """Local-only page server bound to 127.0.0.1; one user-initiated verify call per click, no background activity."""
    import http.server
    to, state = rcv if rcv is not None else receiver()
    state_enabled = state == "enabled"
    assets = Path(__file__).resolve().parent
    page = (assets / "pay_page.html").read_text(encoding="utf-8")
    cfg = {"address": to if state_enabled else None, "state": state, "contract": CONTRACT, "required": "5", "network": "BNB Smart Chain (BEP20)", "chainId": CHAIN_ID,
           "confirmations": CONFIRMATIONS, "explorer": EXPLORER, "enabled": state_enabled, "personal": personal}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _ok(self):
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")   # refuse DNS-rebinding hosts

        def _send(self, code, body, ctype):
            b = body if isinstance(body, bytes) else body.encode()
            self.send_response(code); self.send_header("content-type", ctype); self.send_header("content-length", str(len(b)))
            self.send_header("cache-control", "no-store"); self.send_header("content-security-policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'")
            self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            if not self._ok():
                return self._send(403, "forbidden", "text/plain")
            if self.path == "/":
                return self._send(200, page.replace("__CONFIG__", json.dumps(cfg)), "text/html; charset=utf-8")
            if self.path == "/qrcode.js":
                return self._send(200, (assets / "pay_qrcode.js").read_bytes(), "application/javascript")
            self._send(404, "not found", "text/plain")

        def do_POST(self):
            if not self._ok() or self.path != "/api/verify" or self.headers.get("X-Last7") != "1":
                return self._send(403, "forbidden", "text/plain")
            try:
                n = int(self.headers.get("content-length", "0"))
                tx = json.loads(self.rfile.read(min(n, 4096))).get("tx", "")
            except (ValueError, AttributeError):
                tx = ""
            self._send(200, json.dumps(verify(tx, to=to if state_enabled else "")), "application/json")

    return http.server.ThreadingHTTPServer(("127.0.0.1", port), H)


def _personal():
    """Measured local values only (see value.py), or None when there is nothing measured to show."""
    try:
        from . import value
        m = value.collect(Path.cwd())["measured"]
        n = m["optimized_operations_with_retained_original"]
        return {"operations": n, "original_bytes": m["original_bytes_retained"], "checked": m["recovery_integrity"]["checked"], "failed": m["recovery_integrity"]["failed"]} if n else None
    except Exception:  # noqa: BLE001 - optional display only
        return None


def serve(port=0, open_browser=True, stdout=None) -> int:
    import webbrowser
    out = stdout or sys.stdout
    srv = make_server(port, personal=_personal())
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"LAST7 is free and complete. Optional payment page (local only): {url}   Ctrl-C to close.", file=out)
    if open_browser and not webbrowser.open(url):
        print("Could not launch a browser; open the address above.", file=out)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def run(argv) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="last7 buy", description="Optional: pay 5 USDT (BEP20) once if LAST7 earns it. Every feature is free regardless.")
    p.add_argument("--no-open", action="store_true", help="do not launch a browser")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--print", dest="text", action="store_true", help="print the payment details and exit")
    p.add_argument("--verify", metavar="TX_HASH", help="verify a transaction once from the terminal (read-only)")
    a = p.parse_args(argv)
    if a.verify:
        print(json.dumps(verify(a.verify), indent=1))
        return 0
    if a.text:
        to = recipient()
        print("Every feature is free. Pay $5 only if LAST7 earns it.\n" + (f"Send at least 5 USDT on BNB Smart Chain (BEP20) to {to}\nToken contract {CONTRACT}\nUse BEP20 only: funds sent on another network may be unrecoverable, and recovery is not guaranteed.\nThen run `last7 buy` to verify the transaction hash." if to
              else "Payment opens once the maintainer has confirmed the receiving wallet. Everything is free in the meantime."))
        return 0
    return serve(a.port, not a.no_open)
