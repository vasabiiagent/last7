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


TRON_TO = "TKQSYggt9xt3aR7qZogEbavr9vsQ9hCVsb"
TTX = "cd" * 32
TRON_OTHER = "a1" * 20


def tlog(addr=None, to=None, amount=5_000_000):
    return {"address": addr or pay.tron_hex(pay.TRON_USDT)[2:], "topics": [pay.TRANSFER[2:], "0" * 24 + "11" * 20, "0" * 24 + (to or pay.tron_hex(TRON_TO))[2:]] if False else
            [pay.TRANSFER[2:], "0" * 24 + "11" * 20, "0" * 24 + ((to or pay.tron_hex(TRON_TO))[-40:])], "data": "%064x" % amount}


def tron(info="default", genesis=pay.TRON_GENESIS, result="SUCCESS", logs=None, txid=TTX):
    inf = ({"id": txid, "blockNumber": 80000000, "receipt": {"result": result}, "log": [tlog()] if logs is None else logs} if info == "default" else info)

    def call(path, body=None):
        if path == "/wallet/getblockbynum":
            return {"blockID": genesis}
        if path == "/walletsolidity/gettransactioninfobyid":
            return inf
        raise AssertionError(path)
    return call


class Pay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)

    def v(self, call, tx=TX, to=TO):
        return pay.verify(tx, "BEP20", call=call, to=to, now=1_800_000_000)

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
        self.assertEqual(pay.verify(TX, "BEP20", call=chain(), to="")["state"], "DISABLED")

    def test_storage_failure_never_changes_the_result(self):
        with mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": "/proc/definitely/not/writable"}):
            self.assertEqual(self.v(chain())["state"], "CONFIRMED")

    def test_configuration_is_exact(self):
        self.assertEqual(pay.CONTRACT, "0x55d398326f99059fF775485246999027B3197955")
        self.assertEqual((pay.CHAIN_ID, pay.DECIMALS, pay.REQUIRED), (56, 18, 5000000000000000000))
        self.assertEqual(pay.receiver("BEP20"), (TO, "unconfirmed"))   # shipped: BEP20 address configured but NOT enabled until the maintainer confirms it
        self.assertIsNone(pay.recipient("BEP20"))
        self.assertEqual(pay.verify(TX, "BEP20", call=chain())["state"], "DISABLED")
        self.assertEqual(pay.receiver("TRC20"), (TRON_TO, "enabled"))  # owner-provided and confirmed in Mission 15.4
        ev = json.loads((Path(__file__).resolve().parent.parent / "benchmarks/evidence/mission-15-2/token-contract-check.json").read_text())
        for u in pay.RPCS:
            self.assertEqual((ev[u]["chainId"], ev[u]["symbol"], ev[u]["decimals"]), ("0x38", "USDT", 18))   # independent read-only check, two endpoints

    def test_verification_never_disables_certificate_checks(self):
        src = Path(pay.__file__).read_text()
        self.assertNotRegex(src, r"CERT_NONE|check_hostname\s*=\s*False|_create_unverified_context")


class Tron(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)

    def v(self, call, tx=TTX, to=TRON_TO):
        return pay.verify(tx, "TRC20", call=call, to=to, now=1_800_000_000)

    def test_base58check_and_contract_constants(self):
        self.assertEqual(pay.tron_hex(TRON_TO), "41677ed68f7b2a927f47015f54a09d7b0102ad4400")
        self.assertEqual(pay.tron_hex(pay.TRON_USDT), "41a614f803b6fd780986a42c78ec9c7f77e6ded13c")
        self.assertIsNone(pay.tron_hex(TRON_TO[:-1] + "x")); self.assertIsNone(pay.tron_hex("T" + "1" * 33)); self.assertIsNone(pay.tron_hex("0x" + "ab" * 20))
        self.assertEqual((pay.TRON_DECIMALS, pay.TRON_REQUIRED, pay.TRON_USDT), (6, 5_000_000, "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"))
        ev = json.loads((Path(__file__).resolve().parent.parent / "benchmarks/evidence/mission-15-4/tron-real-chain-check.json").read_text())["contract"]
        self.assertEqual((ev["symbol"], ev["decimals"], ev["genesis_blockID"]), ("USDT", 6, pay.TRON_GENESIS))

    def test_confirmed_then_duplicate_on_the_same_network_only(self):
        r = self.v(tron()); self.assertEqual(r["state"], "CONFIRMED"); self.assertIn("not verified purchaser identity", r["reason"])
        self.assertEqual(self.v(tron())["state"], "DUPLICATE")
        self.assertEqual(self.v(tron(), tx=TTX.upper())["state"], "DUPLICATE")
        self.assertIn("TRC20:" + TTX, pay.records())
        # same 64 hex digits on BEP20 are a different (network-specific) record
        self.assertEqual(pay.verify("0x" + TTX, "BEP20", call=chain(), to=TO, now=1)["state"], "CONFIRMED")

    def test_wrong_network_wrong_contract_wrong_recipient_amount(self):
        self.assertIn("wrong network", self.v(tron(genesis="00" * 32))["reason"])
        r = self.v(tron(logs=[tlog(addr=TRON_OTHER)])); self.assertEqual(r["state"], "INVALID"); self.assertIn("different contract", r["reason"])
        r = self.v(tron(logs=[tlog(to="41" + "33" * 20)])); self.assertEqual(r["state"], "INVALID"); self.assertIn("no transfer", r["reason"])
        r = self.v(tron(logs=[tlog(amount=4_999_999)])); self.assertEqual(r["state"], "INVALID"); self.assertIn("insufficient", r["reason"])
        self.assertEqual(self.v(tron(logs=[tlog(amount=3_000_000), tlog(amount=2_000_000)], txid="ef" * 32), tx="ef" * 32)["state"], "CONFIRMED")
        self.assertFalse(pay.records().get("TRC20:" + TTX))

    def test_failed_unsolidified_and_mismatched_responses(self):
        self.assertEqual(self.v(tron(result="OUT_OF_ENERGY"))["state"], "INVALID")
        self.assertEqual(self.v(tron(info={"id": TTX, "receipt": {"result": "SUCCESS"}, "result": "FAILED", "log": [tlog()]}))["state"], "INVALID")
        r = self.v(tron(info={})); self.assertEqual(r["state"], "PENDING"); self.assertIn("manual_url", r)
        self.assertEqual(self.v(tron(txid="99" * 32))["state"], "UNAVAILABLE")        # the endpoint answered for another transaction
        self.assertEqual(self.v(tron(info={"id": TTX, "receipt": {"result": "SUCCESS"}, "log": [tlog()]}))["state"], "UNAVAILABLE")   # no block number: malformed
        self.assertFalse(pay.confirmed())

    def test_rate_limits_and_outages_are_honest_and_point_to_manual_inspection(self):
        def limited(path, body=None): raise pay.Unavailable("rate limited by the public endpoint")
        r = self.v(limited); self.assertEqual(r["state"], "UNAVAILABLE")
        self.assertIn("rate limited", r["reason"]); self.assertIn("not automatic verification", r["reason"])
        self.assertEqual(r["manual_url"], "https://tronscan.org/#/transaction/" + TTX); self.assertFalse(pay.confirmed())

    def test_hash_formats_are_network_specific(self):
        for bad in ("0x" + TTX, TTX[:-1], "", None, "zz" * 32):
            self.assertEqual(self.v(tron(), tx=bad)["state"], "INVALID")
        self.assertIn("BEP20", self.v(tron(), tx="0x" + TTX)["reason"])                  # a BEP20-shaped hash is rejected with a hint, never sent to TRON
        self.assertEqual(pay.verify(TTX, "BEP20", call=chain(), to=TO)["state"], "INVALID")   # and a TRON id is rejected on BEP20
        self.assertEqual(pay.verify(TX, "NOPE")["state"], "INVALID")

    def test_invalid_configured_address_disables_tron(self):
        self.assertEqual(pay.verify(TTX, "TRC20", call=tron(), to="TNotARealAddress")["state"], "DISABLED")

    def test_no_keys_and_only_the_documented_endpoint(self):
        src = Path(pay.__file__).read_text()
        self.assertEqual(pay.TRON_API, "https://api.trongrid.io"); self.assertNotRegex(src, r"TRON-PRO-API-KEY|api[_-]?key\s*=")
        self.assertNotRegex(src, r"for _ in range\(.*retr|time\.sleep|while True")


class Confirmation(unittest.TestCase):
    def test_gates_are_independent_and_exact(self):
        cfg0 = {"USDT_BEP20_ADDRESS": TO, "USDT_TRC20_ADDRESS": TRON_TO}
        cases = (({}, ("unconfirmed", "unconfirmed")), ({"USDT_TRC20_RECEIVER_CONFIRMED": TRON_TO}, ("enabled", "unconfirmed")),
                 ({"USDT_BEP20_RECEIVER_CONFIRMED": TO}, ("unconfirmed", "enabled")), ({"USDT_BEP20_RECEIVER_CONFIRMED": TO.lower(), "USDT_TRC20_RECEIVER_CONFIRMED": TRON_TO.lower()}, ("unconfirmed", "unconfirmed")),
                 ({"USDT_BEP20_RECEIVER_CONFIRMED": TRON_TO, "USDT_TRC20_RECEIVER_CONFIRMED": TO}, ("unconfirmed", "unconfirmed")))   # a confirmation for the other network's address never counts
        for extra, (t, b) in cases:
            with mock.patch("last7.funding.load", return_value={**cfg0, **extra}):
                self.assertEqual((pay.receiver("TRC20")[1], pay.receiver("BEP20")[1]), (t, b), extra)
        with mock.patch("last7.funding.load", return_value={"USDT_TRC20_ADDRESS": "T" + "1" * 33, "USDT_BEP20_ADDRESS": "0x12"}):
            self.assertEqual((pay.receiver("TRC20"), pay.receiver("BEP20")), ((None, "missing"), (None, "missing")))

    def test_unconfirmed_network_exposes_nothing_and_cannot_verify(self):
        rcv = {"TRC20": (TRON_TO, "enabled"), "BEP20": (TO, "unconfirmed")}
        srv = pay.make_server(0, rcv=rcv); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            page = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode()
            self.assertIn(TRON_TO, page); self.assertNotIn(TO, page); self.assertIn("This network opens soon", page)
            def post(net, tx):
                r = urllib.request.Request(f"http://127.0.0.1:{port}/api/verify", json.dumps({"tx": tx, "network": net}).encode(), {"X-Last7": "1"})
                return json.load(urllib.request.urlopen(r))
            self.assertEqual(post("BEP20", TX)["state"], "DISABLED")
            self.assertEqual(post("TRC20", TX)["state"], "INVALID")          # a BEP20 hash on the TRC20 path is rejected before any request
            self.assertEqual(post("XRP", TX)["state"], "INVALID")
        finally:
            srv.shutdown(); srv.server_close()


class Server(unittest.TestCase):
    RCV = {"TRC20": (TRON_TO, "enabled"), "BEP20": (TO, "enabled")}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)
        self.srv = pay.make_server(0, rcv=self.RCV, personal={"operations": 4, "original_bytes": 1234, "checked": 4, "failed": 0}); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def req(self, path, data=None, headers=None, host=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers={**(headers or {}), **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            e.close()
            return e.code, b""

    def test_page_config_assets_and_privacy(self):
        c, body = self.req("/")
        self.assertEqual(c, 200); t = body.decode()
        for needle in (TO, TRON_TO, pay.CONTRACT, pay.TRON_USDT, '"default": "TRC20"', '"operations": 4'):
            self.assertIn(needle, t)
        self.assertNotIn("__CONFIG__", t)
        self.assertLess(t.index('id="net-TRC20"'), t.index('id="net-BEP20"'))                  # TRC20 first and the default
        self.assertNotRegex(t, r"<script[^>]+src=\"https?:|<link[^>]+href=\"https?:|@import|private key|seed phrase|connect wallet")
        c, js = self.req("/qrcode.js")
        self.assertEqual((c, js), (200, (Path(pay.__file__).parent / "pay_qrcode.js").read_bytes()))

    def test_client_cannot_choose_the_address_or_cross_networks(self):
        body = json.dumps({"tx": "nope", "network": "TRC20", "address": "T" + "9" * 33, "to": TO}).encode()
        self.assertEqual(self.req("/api/verify", body)[0], 403)
        self.assertEqual(self.req("/api/verify", body, {"X-Last7": "1"}, host="evil.example")[0], 403)
        c, out = self.req("/api/verify", body, {"X-Last7": "1"})
        self.assertEqual((c, json.loads(out)["state"]), (200, "INVALID"))
        c, out = self.req("/api/verify", json.dumps({"tx": "0x" + "ab" * 32, "network": "TRC20"}).encode(), {"X-Last7": "1"})
        self.assertIn("BEP20", json.loads(out)["reason"])
        self.assertEqual(self.req("/nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
