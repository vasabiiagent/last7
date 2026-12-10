"""Mission 14.1.2: deterministic git fixture for the large-diff review task (a 2-commit repo, tags review-base / review-head).

The head tree is checked out. HEAD_FILES are the final files; REVERSE turns a head file back into its base version (None = file is new).
Planted defects (ground truth lives only in acceptance.py): 4 in modified files, 2 in new files. Everything else is benign.
"""
import os
import subprocess
from pathlib import Path

NAMES = {".git", "shop", "data"}
ENV = {"GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@example.com", "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@example.com",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

REGIONS = ["DE", "FR", "ES", "IT", "NL", "BE", "AT", "PT", "SE", "DK", "FI", "IE", "PL", "CZ", "HU", "RO"]


def region_funcs():
    out = []
    for i, r in enumerate(REGIONS):
        out.append(f'''def surcharge_{r.lower()}(subtotal):
    """Regional handling surcharge for {r}."""
    rate = REGION_RATES["{r}"]
    return round(subtotal * rate, 2)

''')
    return "".join(out)


PRICING = '''"""Pricing rules for the shop."""
from .config import BULK_THRESHOLD, BULK_RATE, COUPONS

REGION_RATES = {%s}


def unit_price(sku, catalog):
    """Look up the list price of a sku in cents-free currency units."""
    entry = catalog.get(sku)
    if entry is None:
        raise KeyError("unknown sku: %%s" %% sku)
    return float(entry["price"])


def bulk_discount(qty, price):
    """Orders of BULK_THRESHOLD units or more get BULK_RATE off the unit price."""
    if qty > BULK_THRESHOLD:
        return round(price * (1 - BULK_RATE), 2)
    return price


def apply_coupon(total, code):
    """Return total after a coupon; unknown codes leave the total unchanged."""
    rate = COUPONS.get(code, 0.0)
    return round(total * (1 - rate), 2)


def line_total(qty, price):
    return round(qty * bulk_discount(qty, price), 2)


%s''' % (", ".join('"%s": %s' % (r, round(0.01 + 0.002 * i, 3)) for i, r in enumerate(REGIONS)), region_funcs())

INVENTORY = '''"""Stock keeping."""


class OutOfStock(Exception):
    pass


class Inventory:
    def __init__(self, stock=None):
        self._stock = dict(stock or {})
        self._reserved = {}

    def available(self, sku):
        return self._stock.get(sku, 0) - self._reserved.get(sku, 0)

    def reserve(self, sku, qty):
        """Reserve qty units; raise OutOfStock when fewer are available."""
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        if self.available(sku) < 0:
            raise OutOfStock(sku)
        return qty

    def release(self, sku, qty):
        held = self._reserved.get(sku, 0)
        self._reserved[sku] = max(0, held - qty)

    def restock(self, sku, qty):
        if qty <= 0:
            raise ValueError("restock quantity must be positive")
        self._stock[sku] = self._stock.get(sku, 0) + qty

    def commit(self, sku, qty):
        self._stock[sku] = self._stock.get(sku, 0) - qty
        self.release(sku, qty)

    def snapshot(self):
        return {sku: self.available(sku) for sku in sorted(self._stock)}
'''

ORDERS = '''"""Order assembly."""
from .pricing import apply_coupon, line_total, unit_price
from .taxes import tax_for


def build_order(items, catalog, coupon=None, country="DE"):
    """items: list of (sku, qty). Returns a dict with lines, subtotal, tax and total (all rounded to 2 places)."""
    lines = []
    for sku, qty in items:
        price = unit_price(sku, catalog)
        lines.append({"sku": sku, "qty": qty, "price": price, "total": line_total(qty, price)})
    subtotal = sum(l["total"] for l in lines)
    if coupon:
        subtotal = apply_coupon(subtotal, coupon)
    tax = tax_for(subtotal, country)
    total = round(subtotal + tax)
    return {"lines": lines, "subtotal": round(subtotal, 2), "tax": tax, "total": total}


def summarize(order):
    return "%d lines, total %.2f" % (len(order["lines"]), order["total"])


def split_order(order, max_lines=10):
    """Split an order into chunks of at most max_lines lines (for the warehouse printer)."""
    lines = order["lines"]
    return [lines[i:i + max_lines] for i in range(0, len(lines), max_lines)]
'''

AUTH = '''"""Session tokens."""
import hashlib
import hmac
import time

SECRET = b"dev-secret"
TTL = 3600


def issue(user, now=None):
    now = int(time.time() if now is None else now)
    sig = hmac.new(SECRET, f"{user}:{now}".encode(), hashlib.sha256).hexdigest()
    return {"user": user, "issued": now, "expires": now + TTL, "sig": sig}


def is_valid(token, now=None):
    """A token is valid before its expiry time and when its signature matches."""
    now = int(time.time() if now is None else now)
    if now > token["expires"]:
        return False
    expect = hmac.new(SECRET, f"{token['user']}:{token['issued']}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expect, token["sig"])


def refresh(token, now=None):
    if not is_valid(token, now):
        raise PermissionError("token expired or invalid")
    return issue(token["user"], now)
'''

CUSTOMERS = '''"""Customer records."""


def normalize_name(name):
    """Collapse whitespace and title-case a customer name."""
    return " ".join(name.split()).title()


def make_customer(cid, name, email):
    return {"id": cid, "name": normalize_name(name), "email": email.strip().lower()}


def display(customer):
    return "%s <%s>" % (customer["name"], customer["email"])
'''

CONFIG = '''"""Shop configuration."""
BULK_THRESHOLD = 10
BULK_RATE = 0.05
COUPONS = {"WELCOME": 0.10, "SPRING": 0.15, "VIP": 0.20}
DEFAULT_COUNTRY = "DE"
PAGE_SIZE = 50
'''

TAXES = '''"""Tax lookup backed by data/tax_rates.json."""
import json
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "data" / "tax_rates.json"
_RATES = None


def _load():
    global _RATES
    if _RATES is None:
        _RATES = json.loads(_PATH.read_text())
    return _RATES


def tax_for(subtotal, country):
    rates = _load()
    return round(subtotal * rates["countries"][country]["standard"], 2)


def reduced_rate(country, category):
    return _load()["countries"][country]["reduced"].get(category)
'''

SHIPPING = '''"""Shipping cost by weight band and zone."""

BANDS = [(1.0, 4.90), (5.0, 7.90), (10.0, 12.50), (20.0, 19.90), (31.5, 29.00)]
ZONES = {"domestic": 1.0, "eu": 1.6, "world": 2.8}


def band_price(weight_kg):
    """Price of the first band whose limit covers the parcel weight."""
    for i in range(1, len(BANDS)):
        limit, price = BANDS[i]
        if weight_kg <= limit:
            return price
    raise ValueError("parcel too heavy: %s kg" % weight_kg)


def shipping_cost(weight_kg, zone="domestic"):
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    return round(band_price(weight_kg) * ZONES[zone], 2)


def free_shipping(subtotal, threshold=75.0):
    return subtotal >= threshold


def estimate_days(zone):
    return {"domestic": 2, "eu": 5, "world": 12}[zone]
'''

EXPORT = '''"""CSV export of orders for the accounting team."""
import csv
import io

HEADER = ["sku", "qty", "price", "total"]


def line_rows(order):
    return [[l["sku"], l["qty"], l["price"], l["total"]] for l in order["lines"]]


def export_orders(orders, seen=[]):
    """Write one CSV document; orders already exported (by id) are skipped."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["order"] + HEADER)
    for o in orders:
        if o["id"] in seen:
            continue
        seen.append(o["id"])
        for row in line_rows(o):
            w.writerow([o["id"]] + row)
    return buf.getvalue()


def export_filename(day):
    return "orders-%s.csv" % day.strftime("%Y%m%d")


def totals_by_sku(orders):
    out = {}
    for o in orders:
        for l in o["lines"]:
            out[l["sku"]] = out.get(l["sku"], 0) + l["total"]
    return out
'''


def tax_json():
    import json
    countries = {}
    for i in range(120):
        code = "C%03d" % i
        countries[code] = {"name": "Country %d" % i, "standard": round(0.05 + (i % 17) * 0.011, 3),
                           "reduced": {"food": round(0.02 + (i % 5) * 0.01, 3), "books": round(0.0 + (i % 4) * 0.015, 3), "medicine": 0.0},
                           "currency": ["EUR", "USD", "GBP", "SEK", "PLN"][i % 5], "updated": "2026-0%d-1%d" % (1 + i % 9, i % 10)}
    countries["DE"] = {"name": "Germany", "standard": 0.19, "reduced": {"food": 0.07, "books": 0.07, "medicine": 0.19}, "currency": "EUR", "updated": "2026-01-01"}
    return json.dumps({"version": 7, "countries": dict(sorted(countries.items()))}, indent=2) + "\n"


HEAD_FILES = {"shop/__init__.py": "", "shop/pricing.py": PRICING, "shop/inventory.py": INVENTORY, "shop/orders.py": ORDERS, "shop/auth.py": AUTH,
              "shop/customers.py": CUSTOMERS, "shop/config.py": CONFIG, "shop/taxes.py": TAXES, "shop/shipping.py": SHIPPING, "shop/export.py": EXPORT,
              "data/tax_rates.json": tax_json()}
# (head text, base text) replacements; a file mapped to None did not exist at base
REVERSE = {
    "shop/pricing.py": [("if qty > BULK_THRESHOLD:", "if qty >= BULK_THRESHOLD:"), ("from .config import BULK_THRESHOLD, BULK_RATE, COUPONS", "from .config import BULK_THRESHOLD, COUPONS"),
                        ("round(price * (1 - BULK_RATE), 2)", "round(price * 0.95, 2)")],
    "shop/inventory.py": [("""        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        if self.available(sku) < 0:
            raise OutOfStock(sku)
        return qty""", """        if self.available(sku) < qty:
            raise OutOfStock(sku)
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        return qty"""), ("        held = self._reserved.get(sku, 0)\n        self._reserved[sku] = max(0, held - qty)", "        self._reserved[sku] = max(0, self._reserved.get(sku, 0) - qty)")],
    "shop/orders.py": [("total = round(subtotal + tax)", "total = round(subtotal + tax, 2)"), ("from .taxes import tax_for", "TAX = 0.19"),
                       ("    tax = tax_for(subtotal, country)", "    tax = round(subtotal * TAX, 2)"), ('country="DE"', "")],
    "shop/auth.py": [("    if now > token[\"expires\"]:", "    if now >= token[\"expires\"]:")],
    "shop/customers.py": [('    """Collapse whitespace and title-case a customer name."""', "    # collapse whitespace"), ("def make_customer(cid, name, email):", "def make(cid, name, email):"),
                          ("def display(customer):", "def show(customer):")],
    "shop/config.py": [("BULK_RATE = 0.05\n", ""), ("DEFAULT_COUNTRY = \"DE\"\nPAGE_SIZE = 50", "PAGE_SIZE = 25")],
    "shop/__init__.py": [],
    "shop/taxes.py": None, "shop/shipping.py": None, "shop/export.py": None, "data/tax_rates.json": None,
}


def base_files():
    out = {}
    for path, text in HEAD_FILES.items():
        rev = REVERSE[path]
        if rev is None:
            continue
        for new, old in rev:
            assert new in text or new == old, (path, new)
            text = text.replace(new, old, 1)
        out[path] = text
    return out


def _git(project, *args):
    subprocess.run(["git", *args], cwd=project, env={**os.environ, **ENV, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"},
                   check=True, capture_output=True)


def build(project):
    project = Path(project)
    _git(project, "init", "-q", "-b", "main")
    for step, files in (("review-base", base_files()), ("review-head", HEAD_FILES)):
        for path, text in files.items():
            f = project / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        _git(project, "add", "-A")
        _git(project, "commit", "-q", "-m", step)
        _git(project, "tag", step)
