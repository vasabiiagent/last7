"""Mission 15.2: real-browser (headless Chrome) validation of the local payment page and the landing page: desktop + mobile rendering, QR decoded back to the
address with macOS Vision, and every UI state driven in the real DOM with the verify endpoint replaced by canned replies (no network, no transfers).

  python3 -m benchmarks.pay_browser_check OUT_DIR
"""
import json
import re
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


def main(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    addr = pay.receiver()[0]
    srv = pay.make_server(0, rcv=(addr, "enabled"), personal={"operations": 5, "original_bytes": 2855294, "checked": 5, "failed": 0})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    res = {"address": addr}
    sw = Path(tempfile.mkdtemp()) / "qr.swift"; sw.write_text(SWIFT)
    for name, size in (("desktop", "1280,2400"), ("mobile", "500,3400")):
        png = out / f"pay-{name}.png"
        chrome(f"--window-size={size}", f"--screenshot={png}", "--virtual-time-budget=4000", base)
        dec = subprocess.run(["swift", str(sw), str(png)], capture_output=True, text=True, timeout=180).stdout.split()
        dom = chrome(f"--window-size={size}", "--dump-dom", "--virtual-time-budget=4000", base).stdout
        res[name] = {"screenshot": png.name, "qr_decodes_to": dec, "qr_matches_address": res["address"] in dec, "dom_has_svg_qr": "<svg" in dom,
                     "dom_shows_address": res["address"] in dom, "dom_shows_contract": pay.CONTRACT in dom,
                     "no_horizontal_overflow": None}
        res[name]["no_horizontal_overflow"] = overflow(base, size)
    states = {}
    html = (Path(pay.__file__).parent / "pay_page.html").read_text()
    for s, reason in (("CONFIRMED", "ok"), ("PENDING", "6 of 15 confirmations"), ("INVALID", "wrong network"), ("UNAVAILABLE", "rpc down"), ("DUPLICATE", "already recorded"), ("DISABLED", "none")):
        t = html.replace("__CONFIG__", json.dumps({"address": addr, "state": "enabled", "personal": None, "contract": pay.CONTRACT, "required": "5", "network": "n", "chainId": 56, "confirmations": 15, "explorer": pay.EXPLORER, "enabled": True}))
        t = t.replace('<script src="/qrcode.js"></script>', f'<script>{(Path(pay.__file__).parent / "pay_qrcode.js").read_text()}</script>')
        t = t.replace("</body>", f'<script>window.fetch=function(){{return Promise.resolve({{json:function(){{return Promise.resolve({{state:"{s}",reason:"{reason}"}})}}}})}};'
                      f'document.getElementById("tx").value="0x{"ab" * 32}";document.getElementById("tx").oninput();document.getElementById("go").onclick();</script></body>')
        f = out / f"state-{s}.html"; f.write_text(t)
        dom = chrome("--dump-dom", "--virtual-time-budget=3000", f"file://{f.resolve()}").stdout
        m = re.search(r'<div id="state"[^>]*data-s="([A-Z]+)"[^>]*>(.*?)</div>', dom, re.S)
        states[s] = {"rendered": m.group(1) if m else None, "text": re.sub(r"<[^>]+>", " ", m.group(2)).strip() if m else None,
                     "explorer_link_shown": bool(re.search(r'id="txlink"[^>]*href="https://bscscan.com/tx/0xabab', dom)), "go_button_reenabled": 'id="go"' in dom and 'id="go" type="button" disabled' not in dom}
        f.unlink()
    res["states"] = states
    page = html.replace("__CONFIG__", json.dumps({"address": addr, "state": "enabled", "personal": None, "contract": pay.CONTRACT, "required": "5", "network": "n", "chainId": 56, "confirmations": 15, "explorer": pay.EXPLORER, "enabled": True}))
    page = page.replace('<script src="/qrcode.js"></script>', f'<script>{(Path(pay.__file__).parent / "pay_qrcode.js").read_text()}</script>')
    res["pay_360px"] = narrow(page)
    res["landing_360px"] = narrow((Path(__file__).resolve().parent.parent / "site" / "index.html").read_text())
    off = pay.make_server(0, rcv=(addr, "unconfirmed"))
    threading.Thread(target=off.serve_forever, daemon=True).start()
    dom = chrome("--window-size=1280,900", "--dump-dom", "--virtual-time-budget=4000", f"http://127.0.0.1:{off.server_address[1]}/").stdout
    res["unconfirmed_default"] = {"off_notice_visible": bool(re.search(r'id="off"[^>]*class="off"(?![^>]*hidden)|class="off"[^>]*id="off"(?![^>]*hidden)', dom)) and 'id="off" class="off"' in dom and 'id="off" class="off" hidden' not in dom,
                                  "pay_block_hidden": 'id="pay" hidden' in dom, "address_absent_from_dom_text": addr not in dom.split("<script")[0]}
    off.shutdown()
    land = Path(__file__).resolve().parent.parent / "site" / "index.html"
    for name, size in (("desktop", "1280,900"), ("mobile", "390,844")):
        png = out / f"landing-{name}.png"
        chrome(f"--window-size={size}", f"--screenshot={png}", "--virtual-time-budget=3000", f"file://{land}")
        res[f"landing_{name}"] = {"screenshot": png.name, "bytes": png.stat().st_size, "overflow": overflow(f"file://{land}", size)}
    srv.shutdown()
    (out / "browser-check.json").write_text(json.dumps(res, indent=1))
    ok = all(res[n]["qr_matches_address"] and res[n]["dom_has_svg_qr"] for n in ("desktop", "mobile")) and all((res[n]["no_horizontal_overflow"] or {}).get("fits") and (res["landing_" + n]["overflow"] or {}).get("fits") for n in ("desktop", "mobile")) and all((res[k] or {}).get("fits") for k in ("pay_360px", "landing_360px")) and all(res["unconfirmed_default"].values()) and all(v["rendered"] == k for k, v in states.items())
    print(json.dumps({"qr": {n: res[n]["qr_matches_address"] for n in ("desktop", "mobile")}, "overflow": {n: [res[n]["no_horizontal_overflow"], res["landing_" + n]["overflow"]] for n in ("desktop", "mobile")}, "narrow_360": [res["pay_360px"], res["landing_360px"]], "states": {k: v["rendered"] for k, v in states.items()}, "ALL_OK": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
