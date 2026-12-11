"""Optional Early Believer badge: shown only when this machine holds a local record of a CONFIRMED on-chain 5 USDT transfer (see pay.py).

The badge is a label, nothing more: it unlocks nothing and removes nothing, and it is not verified purchaser identity (a public transaction hash can be
submitted by anyone). No signed receipts exist. No engine code imports this module, so no failure here can affect LAST7 functionality.
"""
from . import pay


def badge_line():
    r = pay.records()
    if not r:
        return None
    k = sorted(r, key=lambda x: r[x].get("recorded_utc", ""))[0]
    net, _, tx = k.rpartition(":")
    return f"[ LAST7 · EARLY BELIEVER · on-chain transfer confirmed ({net or 'BEP20'}) · {tx[:8]}…{tx[-6:]} ]"


def run(argv) -> int:
    import sys
    act = (argv + [None])[0]
    if act in (None, "status"):
        b = badge_line()
        print((b + "\nA local note that a public transfer was seen; not proof of who sent it.") if b else
              "No payment recorded. LAST7 is fully functional without one: every feature is free. Optional: `last7 buy`.")
        return 0
    if act == "remove":
        try:
            pay._file().unlink()
        except OSError:
            pass
        print("local payment record removed")
        return 0
    print("usage: last7 believer [status | remove]", file=sys.stderr)
    return 2
