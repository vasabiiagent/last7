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
TRON_API = "https://api.trongrid.io"                       # documented public TRON full/solidity node HTTP API (keyless, rate limited)
TRON_USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"            # official Tether USDT (TRC20); symbol/decimals/name checked independently (evidence/mission-15-4)
TRON_DECIMALS = 6
TRON_REQUIRED = 5 * 10 ** TRON_DECIMALS
TRON_GENESIS = "00000000000000001ebf88508a03865c71d452e25f4d51194196a1d22b6653dc"   # TRON mainnet block 0 id; any other id is another network
_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
_TRON_HASH = re.compile(r"[0-9a-fA-F]{64}")
NETWORKS = {   # order matters: the first is the default in the UI
    "TRC20": {"label": "TRON (TRC20)", "address_key": "USDT_TRC20_ADDRESS", "confirm_key": "USDT_TRC20_RECEIVER_CONFIRMED", "contract": TRON_USDT, "decimals": 6,
              "explorer_tx": "https://tronscan.org/#/transaction/{tx}", "explorer_addr": "https://tronscan.org/#/address/{a}", "finality": "solidified (final) on-chain receipt"},
    "BEP20": {"label": "BNB Smart Chain (BEP20)", "address_key": "USDT_BEP20_ADDRESS", "confirm_key": "USDT_BEP20_RECEIVER_CONFIRMED", "contract": CONTRACT, "decimals": 18,
              "explorer_tx": EXPLORER + "/tx/{tx}", "explorer_addr": EXPLORER + "/address/{a}", "finality": "15 confirmations"},
}


class Unavailable(Exception):
    pass


def tron_hex(addr):
    """Base58Check TRON address -> '41' + 20 bytes hex (checksum and 0x41 prefix verified), else None."""
    from . import funding
    if not funding.valid_trc20(addr):
        return None
    n = 0
    for c in addr:
        n = n * 58 + funding.B58.index(c)
    return n.to_bytes(25, "big")[:21].hex()


def receiver(network="TRC20"):
    """(address, state) for one network. 'enabled' only when the public address validates AND the maintainer has explicitly confirmed that exact string in the
    network's own `*_RECEIVER_CONFIRMED` key (after checking it in their own wallet). Each network has an independent gate."""
    from . import funding
    n = NETWORKS[network]
    cfg = funding.load(Path(__file__).resolve().parent / "support_config.json")
    a = cfg.get(n["address_key"])
    if not (funding.valid_trc20(a) if network == "TRC20" else funding.valid_bep20(a)):
        return None, "missing"
    return (a, "enabled") if cfg.get(n["confirm_key"]) == a else (a, "unconfirmed")


def receivers():
    return {n: receiver(n) for n in NETWORKS}


def recipient(network="TRC20"):
    a, st = receiver(network)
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


def _key(network, tx):
    return f"{network}:{tx.lower()}"


def _known(network, tx) -> bool:
    r = records()
    return _key(network, tx) in r or (network == "BEP20" and tx.lower() in r)   # older records had no network prefix and were BEP20


def _record(network, tx, info):
    try:
        f = _file(); f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({**records(), _key(network, tx): {**info, "network": network}}), encoding="utf-8")
    except OSError:
        pass   # a storage problem never changes the verification result or any LAST7 functionality


def _res(state, reason, **kw):
    return {"state": state, "reason": reason, **kw}


def tron(path, body=None, timeout=10):
    """One read-only HTTP call to the public TRON node API. No key, no retry; limits and failures are reported honestly."""
    import urllib.error
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(TRON_API + path, data, {"content-type": "application/json", "accept": "application/json", "user-agent": "last7-verify"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
            return json.loads(r.read(1 << 20))
    except urllib.error.HTTPError as e:
        raise Unavailable("rate limited by the public endpoint" if e.code in (429, 403) else f"endpoint returned HTTP {e.code}")
    except (OSError, ValueError):
        raise Unavailable("endpoint unreachable")


def _manual(network, tx):
    return NETWORKS[network]["explorer_tx"].format(tx=tx)


def _verify_trc20(tx, call, to, now):
    """TRON: solidified (final) receipt of the official USDT contract's Transfer to the exact recipient, at least 5,000,000 base units."""
    tx = (tx or "").strip()
    if not _TRON_HASH.fullmatch(tx):
        return _res("INVALID", "that is not a TRC20 transaction id (64 hex characters, no 0x)" + (" - it looks like a BEP20 hash: choose the BEP20 network" if _HASH.fullmatch(tx) else ""))
    tx = tx.lower()
    rcp, con = tron_hex(to), tron_hex(TRON_USDT)
    if not rcp or not con:
        return _res("DISABLED", "the configured TRON address failed its Base58Check integrity test; payment is disabled")
    if _known("TRC20", tx):
        return _res("DUPLICATE", "this transaction was already recorded on this machine; a public id is not proof of who sent it", tx=tx)
    try:
        if (call("/wallet/getblockbynum", {"num": 0}) or {}).get("blockID") != TRON_GENESIS:
            return _res("INVALID", "wrong network: the endpoint is not TRON mainnet")
        info = call("/walletsolidity/gettransactioninfobyid", {"value": tx})
        if not isinstance(info, dict):
            raise ValueError
        if not info:
            return _res("PENDING", "no solidified (final) receipt found: still pending, not yet final, or the id is from another network", tx=tx, manual_url=_manual("TRC20", tx))
        if str(info.get("id", "")).lower() != tx:
            return _res("UNAVAILABLE", "the endpoint answered for a different transaction; nothing was recorded")
        if (info.get("receipt") or {}).get("result") != "SUCCESS" or info.get("result") == "FAILED":
            return _res("INVALID", "the transaction did not succeed on-chain", tx=tx)
        paid, others = 0, False
        for lg in info.get("log") or []:
            t = [str(x).lower() for x in lg.get("topics") or []]
            if len(t) != 3 or t[0] != TRANSFER[2:] or t[2] != "0" * 24 + rcp[2:]:
                continue
            if str(lg.get("address", "")).lower() == con[2:]:
                paid += int(lg.get("data", "0") or "0", 16)
            else:
                others = True
        if not paid:
            return _res("INVALID", "a token with the same destination was sent by a different contract: not the official USDT" if others else
                        "no transfer of the official USDT contract to the receiving address in this transaction", tx=tx)
        if paid < TRON_REQUIRED:
            return _res("INVALID", f"insufficient amount: {paid / 10 ** TRON_DECIMALS:.6f} USDT received, 5 required", tx=tx)
        bn = int(info["blockNumber"])
    except Unavailable as e:
        return _res("UNAVAILABLE", f"could not verify automatically ({e}); nothing was recorded and LAST7 is unaffected. You can inspect the transaction yourself on the explorer: that is manual inspection, not automatic verification.",
                    manual_url=_manual("TRC20", tx))
    except (ValueError, TypeError, KeyError, AttributeError):
        return _res("UNAVAILABLE", "unexpected response from the endpoint; nothing was recorded", manual_url=_manual("TRC20", tx))
    info2 = {"block": bn, "amount_base_units": str(paid), "recorded_utc": time.strftime("%Y-%m-%d", time.gmtime(now if now is not None else time.time()))}
    _record("TRC20", tx, info2)
    return _res("CONFIRMED", "on-chain transfer confirmed in a solidified block. This is a local record of a public transfer, not verified purchaser identity.", tx=tx, **info2)


def _verify_bep20(tx, call, to, now):
    tx = (tx or "").strip()
    if not _HASH.fullmatch(tx):
        return _res("INVALID", "that is not a BEP20 transaction hash (0x followed by 64 hex characters)")
    tx = tx.lower()
    if _known("BEP20", tx):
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
    _record("BEP20", tx, info)
    return _res("CONFIRMED", "on-chain transfer confirmed. This is a local record of a public transfer, not verified purchaser identity.", tx=tx, confirmations=conf, **info)


def verify(tx, network="TRC20", call=None, to=None, now=None) -> dict:
    """state: CONFIRMED | PENDING | INVALID | UNAVAILABLE | DUPLICATE | DISABLED. Read-only, chain-specific; `call` is injectable for offline fixtures.
    A hash is only ever checked on the network it was submitted for: a transaction of the other network is rejected by format and by chain."""
    if network not in NETWORKS:
        return _res("INVALID", "unknown network")
    to = to if to is not None else recipient(network)
    if not to:
        return _res("DISABLED", f"{NETWORKS[network]['label']} payment is not enabled: the receiving wallet has not been confirmed by the maintainer")
    if network == "TRC20":
        return _verify_trc20(tx, call or tron, to, now)
    return _verify_bep20(tx, call or rpc, to, now)


def confirmed() -> bool:
    return bool(records())


def page_config(rcv=None, personal=None):
    rcv = rcv or receivers()
    nets = {}
    for n, meta in NETWORKS.items():
        a, st = rcv[n]
        nets[n] = {"label": meta["label"], "address": a if st == "enabled" else None, "state": st, "enabled": st == "enabled", "contract": meta["contract"],
                   "explorerTx": meta["explorer_tx"], "explorerAddr": meta["explorer_addr"], "finality": meta["finality"],
                   "hashHint": "64 hex characters" if n == "TRC20" else "0x followed by 64 hex characters",
                   "warning": f"Use {meta['label']} only. USDT sent on another network may be unrecoverable, and recovery is not guaranteed. Check the address and contract on the explorer before sending."}
    return {"default": "TRC20", "networks": nets, "personal": personal}


def make_server(port=0, rcv=None, personal=None):
    """Local-only page server bound to 127.0.0.1; one user-initiated verify call per click, no background activity.
    `rcv` ({network: (address, state)}) overrides the shipped configuration for tests only; the CLI never passes it."""
    import http.server
    rcv = rcv or receivers()
    assets = Path(__file__).resolve().parent
    page = (assets / "pay_page.html").read_text(encoding="utf-8").replace("__CONFIG__", json.dumps(page_config(rcv, personal)))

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
                return self._send(200, page, "text/html; charset=utf-8")
            if self.path == "/qrcode.js":
                return self._send(200, (assets / "pay_qrcode.js").read_bytes(), "application/javascript")
            self._send(404, "not found", "text/plain")

        def do_POST(self):
            if not self._ok() or self.path != "/api/verify" or self.headers.get("X-Last7") != "1":
                return self._send(403, "forbidden", "text/plain")
            try:
                n = int(self.headers.get("content-length", "0"))
                body = json.loads(self.rfile.read(min(n, 4096)))
                tx, net = body.get("tx", ""), body.get("network", "")
            except (ValueError, AttributeError):
                tx, net = "", ""
            a, st = rcv.get(net, (None, "missing"))
            self._send(200, json.dumps(verify(tx, net, to=a if st == "enabled" else "")), "application/json")   # the server's own address for that network, never the client's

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
    p = argparse.ArgumentParser(prog="last7 buy", description="Optional: pay 5 USDT (TRC20 or BEP20) once if LAST7 earns it. Every feature is free regardless.")
    p.add_argument("--no-open", action="store_true", help="do not launch a browser")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--print", dest="text", action="store_true", help="print the payment details and exit")
    p.add_argument("--verify", metavar="TX_HASH", help="verify a transaction once from the terminal (read-only)")
    p.add_argument("--network", choices=list(NETWORKS), default="TRC20", help="network of the transaction for --verify (default TRC20)")
    a = p.parse_args(argv)
    if a.verify:
        print(json.dumps(verify(a.verify, a.network), indent=1))
        return 0
    if a.text:
        lines = ["Every feature is free. Pay $5 only if LAST7 earns it."]
        for n, (addr, st) in receivers().items():
            if st == "enabled":
                lines.append(f"{NETWORKS[n]['label']}: send at least 5 USDT to {addr}\n  Token contract {NETWORKS[n]['contract']}\n  Use {n} only: funds sent on another network may be unrecoverable, and recovery is not guaranteed.")
        if len(lines) == 1:
            lines.append("Payment opens once the maintainer has confirmed a receiving wallet. Everything is free in the meantime.")
        else:
            lines.append("Then run `last7 buy` to verify the transaction (read-only, one check when you press Verify).")
        print("\n".join(lines))
        return 0
    return serve(a.port, not a.no_open)
