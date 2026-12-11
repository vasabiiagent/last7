"""Mission 15.4 (dual network; originally 15.2): real-browser (headless Chrome) validation of the local payment page and the landing page: desktop + mobile rendering, QR decoded back to the
address with macOS Vision, and every UI state driven in the real DOM with the verify endpoint replaced by canned replies (no network, no transfers).

  python3 -m benchmarks.pay_browser_check OUT_DIR
"""
import json
import re
import urllib.request
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from last7 import pay

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SWIFT = '''import Foundation
import Vision
let url = URL(fileURLWithPath: CommandLine.arguments[1])
let req = VNDetectBarcodesRequest()
req.symbologies = [.qr]
try VNImageRequestHandler(url: url, options: [:]).perform([req])
for o in req.results ?? [] { print(o.payloadStringValue ?? "") }
'''


def chrome(*args):
    return subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", *args], capture_output=True, text=True, timeout=90)


def overflow(url, size):
    """scrollWidth vs innerWidth read from the real DOM (a variant page that writes them into <title>)."""
    import urllib.request
    html = urllib.request.urlopen(url).read().decode() if url.startswith("http") else Path(url[7:]).read_text()
    f = Path(tempfile.mkdtemp()) / "o.html"
    f.write_text(html.replace("</body>", "<script>document.title='W'+document.documentElement.scrollWidth+'/'+window.innerWidth</script></body>"))
    dom = chrome(f"--window-size={size}", "--dump-dom", "--virtual-time-budget=3000", f"file://{f}").stdout
    m = re.search(r"<title>W(\d+)/(\d+)</title>", dom)
    return {"scrollWidth": int(m.group(1)), "innerWidth": int(m.group(2)), "fits": int(m.group(1)) <= int(m.group(2))} if m else None


def narrow(html, width=360):
    """Headless Chrome cannot open a window narrower than 500 px: measure a real 360 px layout inside a same-origin iframe instead."""
    import html as H
    wrap = Path(tempfile.mkdtemp()) / "w.html"
    wrap.write_text(f'<body style="margin:0"><iframe id="f" style="border:0;width:{width}px;height:900px" srcdoc="{H.escape(html, quote=True)}"></iframe>'
                    '<script>onload=function(){setTimeout(function(){var d=document.getElementById("f").contentDocument.documentElement;document.title="N"+d.scrollWidth+"/"+d.clientWidth},500)}</script></body>')
    dom = chrome("--window-size=700,900", "--dump-dom", "--virtual-time-budget=4000", f"file://{wrap}").stdout
    m = re.search(r"<title>N(\d+)/(\d+)</title>", dom)
    return {"scrollWidth": int(m.group(1)), "clientWidth": int(m.group(2)), "fits": int(m.group(1)) <= int(m.group(2))} if m else None


def page_variant(base, extra_js="", personal_off=False):
    """The page as the local server serves it (real config), qrcode.js inlined so it can be opened as a file; optional script appended."""
    import urllib.request
    html = urllib.request.urlopen(base).read().decode()
    html = html.replace('<script src="/qrcode.js"></script>', f'<script>{(Path(pay.__file__).parent / "pay_qrcode.js").read_text()}</script>')
    f = Path(tempfile.mkdtemp()) / "p.html"
    f.write_text(html.replace("</body>", f"<script>{extra_js}</script></body>"))
    return f


def dom_of(f, size="1280,900"):
    return chrome(f"--window-size={size}", "--dump-dom", "--virtual-time-budget=4000", f"file://{f}").stdout


def attr(dom, id_, name):
    m = re.search(rf'id="{id_}"[^>]*?{name}="([^"]*)"', dom)
    return m.group(1) if m else None


def text_of(dom, id_):
    m = re.search(rf'id="{id_}"[^>]*>(.*?)</', dom, re.S)
    return re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else None


def decode(png, sw):
    return subprocess.run(["swift", str(sw), str(png)], capture_output=True, text=True, timeout=180).stdout.split()


def main(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    trc, bep = "TKQSYggt9xt3aR7qZogEbavr9vsQ9hCVsb", "0xDCb31ba2AE43CFc365E05619067b684482cf00Fd"
    both = {"TRC20": (trc, "enabled"), "BEP20": (bep, "enabled")}
    mixed = {"TRC20": (trc, "enabled"), "BEP20": (bep, "unconfirmed")}
    personal = {"operations": 5, "original_bytes": 2855294, "checked": 5, "failed": 0}
    servers = {}
    for k, rcv in (("both", both), ("mixed", mixed)):
        srv = pay.make_server(0, rcv=rcv, personal=personal)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers[k] = (srv, f"http://127.0.0.1:{srv.server_address[1]}/")
    sw = Path(tempfile.mkdtemp()) / "qr.swift"; sw.write_text(SWIFT)
    res = {"addresses": {"TRC20": trc, "BEP20": bep}}
    base = servers["both"][1]
    # 1. QR decode in the real browser: default network, and after switching, desktop and mobile-width renders
    for name, size in (("desktop", "1280,2800"), ("mobile", "500,3800")):
        res[name] = {}
        for net, want in (("TRC20", trc), ("BEP20", bep)):
            f = page_variant(base, f'document.getElementById("net-{net}").click()')
            png = out / f"pay-{name}-{net}.png"
            chrome(f"--window-size={size}", f"--screenshot={png}", "--virtual-time-budget=4000", f"file://{f}")
            dom = dom_of(f, size)
            res[name][net] = {"screenshot": png.name, "qr_decodes_to": decode(png, sw), "qr_matches_address": want in decode(png, sw), "dom_qr_addr": attr(dom, "qr", "data-addr"),
                              "dom_address": text_of(dom, "addr"), "dom_contract": text_of(dom, "contract"), "dom_network": text_of(dom, "netname")}
    # 2. no stale content after switching TRC20 -> BEP20 -> typed hash -> TRC20 -> BEP20
    js = ('var $=function(i){return document.getElementById(i)};$("net-BEP20").click();$("tx").value="0x'+"ab"*32+'";$("tx").oninput();$("net-TRC20").click();$("net-BEP20").click();document.title="TX["+$("tx").value+"]";')
    dom = dom_of(page_variant(base, js))
    res["no_stale_after_switching"] = {"qr_addr_is_bep20": attr(dom, "qr", "data-addr") == bep, "address_is_bep20": text_of(dom, "addr") == bep, "tx_input_cleared": "<title>TX[]</title>" in dom,
                                       "txlink_hidden": bool(re.search(r'id="txlink"[^>]*hidden', dom)), "state_idle": 'data-s="IDLE"' in dom, "warning_names_bep20": "BNB Smart Chain (BEP20)" in (text_of(dom, "warn") or ""),
                                       "contract_is_bep20": text_of(dom, "contract") == pay.CONTRACT}
    # 3. network-specific gate: BEP20 unconfirmed shows no address/QR and a notice; TRC20 still works
    dom = dom_of(page_variant(servers["mixed"][1], 'document.getElementById("net-BEP20").click()'))
    res["bep20_unconfirmed"] = {"pay_block_hidden": 'id="pay" hidden' in dom, "notice_visible": bool(re.search(r'id="off"[^>]*class="off"(?![^>]*hidden)', dom)) and 'id="off" class="off" hidden' not in dom, "qr_empty": attr(dom, "qr", "data-addr") is None, "address_not_in_visible_dom": bep not in dom.split("<script")[0]}
    dom = dom_of(page_variant(servers["mixed"][1]))
    res["trc20_default_when_bep20_unconfirmed"] = {"qr_addr": attr(dom, "qr", "data-addr") == trc, "pay_block_visible": 'id="pay" hidden' not in dom}
    # 4. every UI state in the real DOM, per network, with the verify endpoint answered by canned replies
    states = {}
    for net in ("TRC20", "BEP20"):
        for st, reason in (("CONFIRMED", "ok"), ("PENDING", "waiting"), ("INVALID", "wrong network"), ("UNAVAILABLE", "rate limited"), ("DUPLICATE", "already recorded"), ("DISABLED", "off")):
            tx = ("ab" * 32) if net == "TRC20" else "0x" + "ab" * 32
            js = (f'window.fetch=function(u,o){{window.__body=o.body;return Promise.resolve({{json:function(){{return Promise.resolve({{state:"{st}",reason:"{reason}",manual_url:"{"https://tronscan.org/#/transaction/x" if st == "UNAVAILABLE" else ""}"}})}}}})}};'
                  f'document.getElementById("net-{net}").click();document.getElementById("tx").value="{tx}";document.getElementById("tx").oninput();document.getElementById("go").onclick();'
                  'setTimeout(function(){document.title=window.__body},50)')
            dom = dom_of(page_variant(base, js))
            m = re.search(r'<div id="state"[^>]*data-s="([A-Z]+)"', dom)
            body = re.search(r"<title>(.*?)</title>", dom, re.S)
            states[f"{net}:{st}"] = {"rendered": m.group(1) if m else None, "request_names_network": bool(body and f"&quot;network&quot;:&quot;{net}&quot;" in body.group(1).replace('"', "&quot;") or body and f'"network":"{net}"' in body.group(1)),
                                     "manual_link_labelled_not_automatic": (st != "UNAVAILABLE") or ('id="manual"' in dom and 'id="manual" hidden' not in dom)}
    res["states"] = states
    # 5. layout: no horizontal overflow at 360/500/1280 (real browser; 360 via iframe), landing too
    pg = urllib.request.urlopen(base).read().decode().replace('<script src="/qrcode.js"></script>', f'<script>{(Path(pay.__file__).parent / "pay_qrcode.js").read_text()}</script>')
    res["layout"] = {"pay_360": narrow(pg), "pay_1280": overflow("file://" + str(page_variant(base)), "1280,900"), "pay_500": overflow("file://" + str(page_variant(base)), "500,900")}
    land = Path(__file__).resolve().parent.parent / "site" / "index.html"
    res["layout"]["landing_360"] = narrow(land.read_text()); res["layout"]["landing_1280"] = overflow(f"file://{land}", "1280,900")
    png = out / "landing-desktop.png"; chrome("--window-size=1280,900", f"--screenshot={png}", "--virtual-time-budget=3000", f"file://{land}")
    for srv, _ in servers.values():
        srv.shutdown()
    (out / "browser-check.json").write_text(json.dumps(res, indent=1))
    ok = (all(res[w][n]["qr_matches_address"] and res[w][n]["dom_qr_addr"] == res["addresses"][n] and res[w][n]["dom_address"] == res["addresses"][n] for w in ("desktop", "mobile") for n in ("TRC20", "BEP20"))
          and all(res["no_stale_after_switching"].values()) and all(res["bep20_unconfirmed"].values()) and all(res["trc20_default_when_bep20_unconfirmed"].values())
          and all(v["rendered"] == k.split(":")[1] and v["manual_link_labelled_not_automatic"] for k, v in states.items()) and all(v["request_names_network"] for v in states.values())
          and all((v or {}).get("fits") for v in res["layout"].values()))
    print(json.dumps({"qr": {w: {n: res[w][n]["qr_matches_address"] for n in ("TRC20", "BEP20")} for w in ("desktop", "mobile")}, "no_stale": res["no_stale_after_switching"], "bep20_unconfirmed": res["bep20_unconfirmed"],
                      "states_ok": all(v["rendered"] == k.split(":")[1] for k, v in states.items()), "request_names_network": all(v["request_names_network"] for v in states.values()),
                      "layout": {k: (v or {}).get("fits") for k, v in res["layout"].items()}, "ALL_OK": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
