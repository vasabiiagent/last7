"""On-chain payment verification against offline fixtures (no network, no real transfers) and the local payment page server."""
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from last7 import pay

TO = "0xDCb31ba2AE43CFc365E05619067b684482cf00Fd"
TX = "0x" + "ab" * 32
OTHER_TOKEN = "0x" + "11" * 20


def pad(a):
    return "0x" + "0" * 24 + a[2:].lower()


def log(token=pay.CONTRACT, to=TO, amount=5 * 10 ** 18, removed=False):
    return {"address": token.lower(), "topics": [pay.TRANSFER, pad("0x" + "22" * 20), pad(to)], "data": hex(amount), "removed": removed}


def chain(receipt="default", chain_id=56, head=1000, block=900, status="0x1", logs=None):
    rc = {"status": status, "blockNumber": hex(block), "logs": [log()] if logs is None else logs} if receipt == "default" else receipt

    def call(m, p):
        return {"eth_chainId": hex(chain_id), "eth_getTransactionReceipt": rc, "eth_blockNumber": hex(head)}[m]
    return call


class Pay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)

    def v(self, call, tx=TX, to=TO):
        return pay.verify(tx, call=call, to=to, now=1_800_000_000)

    def test_confirmed_records_locally_and_states_what_it_is_not(self):
        r = self.v(chain())
        self.assertEqual(r["state"], "CONFIRMED"); self.assertEqual(r["confirmations"], 101)
        self.assertIn("not verified purchaser identity", r["reason"])
        self.assertTrue(pay.confirmed()); self.assertNotIn("sig", json.dumps(pay.records()))   # no signed receipt exists

    def test_duplicate_transaction_is_deduplicated_locally(self):
        self.v(chain())
        self.assertEqual(self.v(chain())["state"], "DUPLICATE")
        self.assertEqual(self.v(chain(), tx=TX.upper().replace("0X", "0x"))["state"], "DUPLICATE")   # case-insensitive

    def test_wrong_network_rejected(self):
        r = self.v(chain(chain_id=1)); self.assertEqual(r["state"], "INVALID"); self.assertIn("wrong network", r["reason"]); self.assertFalse(pay.confirmed())

    def test_wrong_token_contract_rejected_even_if_it_looks_like_usdt(self):
        r = self.v(chain(logs=[log(token=OTHER_TOKEN)]))
        self.assertEqual(r["state"], "INVALID"); self.assertIn("different contract", r["reason"])

    def test_wrong_recipient_rejected(self):
        r = self.v(chain(logs=[log(to="0x" + "33" * 20)])); self.assertEqual(r["state"], "INVALID"); self.assertIn("no transfer", r["reason"])

    def test_insufficient_amount_rejected_and_split_transfers_add_up(self):
        r = self.v(chain(logs=[log(amount=5 * 10 ** 18 - 1)])); self.assertEqual(r["state"], "INVALID"); self.assertIn("insufficient", r["reason"])
        self.assertEqual(self.v(chain(logs=[log(amount=3 * 10 ** 18), log(amount=2 * 10 ** 18)]), tx="0x" + "cd" * 32)["state"], "CONFIRMED")

    def test_removed_log_and_failed_tx_rejected(self):
        self.assertEqual(self.v(chain(logs=[log(removed=True)]))["state"], "INVALID")
        self.assertEqual(self.v(chain(status="0x0"))["state"], "INVALID")

    def test_unmined_and_too_few_confirmations_are_pending_and_not_recorded(self):
        self.assertEqual(self.v(chain(receipt=None))["state"], "PENDING")
        r = self.v(chain(head=905)); self.assertEqual((r["state"], r["confirmations"]), ("PENDING", 6)); self.assertFalse(pay.confirmed())

    def test_rpc_failures_are_unavailable_and_change_nothing(self):
        def down(m, p): raise pay.Unavailable("endpoint unreachable")
        r = self.v(down); self.assertEqual(r["state"], "UNAVAILABLE"); self.assertFalse(pay.confirmed())
        self.assertEqual(self.v(lambda m, p: "garbage")["state"], "UNAVAILABLE")
        self.assertEqual(self.v(lambda m, p: {"status": "0x1", "logs": [log()]} if m == "eth_getTransactionReceipt" else hex(56) if m == "eth_chainId" else None)["state"], "UNAVAILABLE")   # receipt without a block number

    def test_malformed_hash_and_disabled_without_address(self):
        for bad in ("", "0x12", "ab" * 32, "0x" + "zz" * 32, None):
            self.assertEqual(self.v(chain(), tx=bad)["state"], "INVALID")
        self.assertEqual(pay.verify(TX, call=chain(), to="")["state"], "DISABLED")

    def test_storage_failure_never_changes_the_result(self):
        with mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": "/proc/definitely/not/writable"}):
            self.assertEqual(self.v(chain())["state"], "CONFIRMED")

    def test_configuration_is_exact(self):
        self.assertEqual(pay.CONTRACT, "0x55d398326f99059fF775485246999027B3197955")
        self.assertEqual((pay.CHAIN_ID, pay.DECIMALS, pay.REQUIRED), (56, 18, 5000000000000000000))
        self.assertEqual(pay.receiver(), (TO, "unconfirmed"))   # shipped: address configured but NOT enabled until the maintainer confirms it
        self.assertIsNone(pay.recipient())
        self.assertEqual(pay.verify(TX, call=chain())["state"], "DISABLED")
        ev = json.loads((Path(__file__).resolve().parent.parent / "benchmarks/evidence/mission-15-2/token-contract-check.json").read_text())
        for u in pay.RPCS:
            self.assertEqual((ev[u]["chainId"], ev[u]["symbol"], ev[u]["decimals"]), ("0x38", "USDT", 18))   # independent read-only check, two endpoints

    def test_verification_never_disables_certificate_checks(self):
        src = Path(pay.__file__).read_text()
        self.assertNotRegex(src, r"CERT_NONE|check_hostname\s*=\s*False|_create_unverified_context")


class Confirmation(unittest.TestCase):
    def test_unconfirmed_wallet_never_exposes_the_address_or_accepts_verification(self):
        srv = pay.make_server(0, rcv=(TO, "unconfirmed")); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            page = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode()
            self.assertNotIn(TO, page); self.assertIn('"enabled": false', page); self.assertIn("Payment opens soon", page)
            r = urllib.request.Request(f"http://127.0.0.1:{port}/api/verify", json.dumps({"tx": TX}).encode(), {"X-Last7": "1"})
            self.assertEqual(json.load(urllib.request.urlopen(r))["state"], "DISABLED")
        finally:
            srv.shutdown(); srv.server_close()

    def test_confirmation_must_equal_the_address_exactly(self):
        for conf, state in ((None, "unconfirmed"), (TO.lower(), "unconfirmed"), (TO, "enabled")):
            cfg = {"USDT_BEP20_ADDRESS": TO, **({"USDT_BEP20_RECEIVER_CONFIRMED": conf} if conf else {})}
            with mock.patch("last7.funding.load", return_value=cfg):
                self.assertEqual(pay.receiver(), (TO, state))
        with mock.patch("last7.funding.load", return_value={}):
            self.assertEqual(pay.receiver(), (None, "missing"))


class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)
        self.srv = pay.make_server(0, rcv=(TO, "enabled"), personal={"operations": 4, "original_bytes": 1234, "checked": 4, "failed": 0}); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def req(self, path, data=None, headers=None, host=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers={**(headers or {}), **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_page_assets_and_privacy(self):
        c, body = self.req("/")
        self.assertEqual(c, 200); t = body.decode()
        self.assertIn(TO, t); self.assertIn(pay.CONTRACT, t); self.assertNotIn("__CONFIG__", t)
        self.assertIn('"operations": 4', t)   # measured personal values are passed through, never computed savings
        self.assertNotRegex(t, r"<script[^>]+src=\"https?:|<link[^>]+href=\"https?:|@import|private key|seed phrase")
        c, js = self.req("/qrcode.js")
        self.assertEqual((c, js), (200, (Path(pay.__file__).parent / "pay_qrcode.js").read_bytes()))

    def test_verify_endpoint_requires_local_host_and_custom_header(self):
        body = json.dumps({"tx": "nope"}).encode()
        self.assertEqual(self.req("/api/verify", body)[0], 403)                                          # no X-Last7 header (cross-site form posts)
        self.assertEqual(self.req("/api/verify", body, {"X-Last7": "1"}, host="evil.example")[0], 403)   # DNS rebinding
        c, out = self.req("/api/verify", body, {"X-Last7": "1", "content-type": "application/json"})
        self.assertEqual((c, json.loads(out)["state"]), (200, "INVALID"))
        self.assertEqual(self.req("/nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
