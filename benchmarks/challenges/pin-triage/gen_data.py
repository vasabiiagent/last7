"""Deterministic generator of starter/data.py (run once; the output is committed and frozen)."""
import random

r = random.Random(14353)
W = ("amber basalt cedar delta ember flint garnet harbor iris jasper kelp lumen marble nectar onyx prism quartz raven sable tundra umber velvet willow xenon yarrow zephyr "
     "ledger socket parser render cache queue shard batch trace probe relay codec token lease index merge patch stage").split()
BUG = {"pkg-0173": ("2.9.0", "2.10.0"), "pkg-0391": ("1.9.3", "1.10.1"), "pkg-0502": ("3.9.0", "3.12.0")}
ODD = {"pkg-0117": "Pkg-0117-Legacy.", "pkg-0233": "WEB-CLIENT-233.", "pkg-0204": "Edge-Proxy-204"}   # forms that appear in the inventory only
index, requests = {}, []
for i in range(1, 521):
    n = "pkg-%04d" % i
    if n in BUG:
        a, b = BUG[n]; index[n] = [a, b, "%s.0.0" % a.split(".")[0]]; requests.append((n, "^" + a.split(".")[0]))
    else:
        m = r.randint(1, 4); index[n] = ["%d.%d.%d" % (m, r.randint(0, 8), r.randint(0, 9)) for _ in range(r.randint(1, 3))]; requests.append((n, "^%d" % m))
aliases, inventory = {}, []
for i in range(1, 241):
    n = "pkg-%04d" % i
    a = (ODD[n] if n in ODD else "web-client-%d" % i)
    key = a.rstrip(".").lower()
    aliases[key] = n
    inventory.append((n, a, " ".join(r.choice(W) for _ in range(7))))
with open("starter/data.py", "w") as f:
    f.write('"""Package index and alias inventory (read-only)."""\nINDEX = %r\nREQUESTS = %r\nALIASES = %r\nINVENTORY = %r\n' % (index, requests, aliases, inventory))
