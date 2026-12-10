"""Mission 14.1.3: second, independent RTK-supported review workload (tags review-base / review-head), a different domain from diff-review.
Planted defects (ground truth only in acceptance.py): 3 in modified files, 2 in new files. Everything else is benign."""
import os
import subprocess
from pathlib import Path

NAMES = {".git", "ledger", "fixtures"}
ENV = {"GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@example.com", "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@example.com",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

ACCOUNTS = '''"""Account balances."""


class InsufficientFunds(Exception):
    pass


class Account:
    def __init__(self, owner, balance=0):
        self.owner = owner
        self.balance = balance
        self.history = []

    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("deposit must be positive")
        self.balance += amount
        self.history.append(("deposit", amount))

    def withdraw(self, amount):
        """Remove amount; a withdrawal larger than the balance is refused."""
        if amount <= 0:
            raise ValueError("withdrawal must be positive")
        if amount < self.balance:
            self.balance -= amount
            self.history.append(("withdraw", amount))
            return self.balance
        raise InsufficientFunds(self.owner)

    def statement(self):
        return list(self.history)
'''
TRANSFER = '''"""Transfers between accounts."""
from .accounts import InsufficientFunds


def transfer(src, dst, amount):
    """Move amount from src to dst atomically: either both balances change or neither."""
    src.withdraw(amount)
    if dst is src:
        raise ValueError("cannot transfer to the same account")
    dst.deposit(amount)
    return amount


def transfer_all(src, dst):
    return transfer(src, dst, src.balance)


def batch(pairs, amount):
    done = []
    for src, dst in pairs:
        try:
            done.append(transfer(src, dst, amount))
        except InsufficientFunds:
            done.append(None)
    return done
'''
FEES = '''"""Fee schedule."""
TIERS = [(0, 0.030), (1000, 0.020), (10000, 0.010)]


def fee_rate(amount):
    """Rate of the highest tier whose threshold the amount reaches."""
    rate = TIERS[0][1]
    for threshold, r in TIERS:
        if amount > threshold:
            rate = r
    return rate


def fee(amount):
    return round(amount * fee_rate(amount), 2)


def net(amount):
    return round(amount - fee(amount), 2)
'''
REPORT = '''"""Monthly reports."""
from collections import defaultdict


def totals_by_kind(history):
    out = defaultdict(int)
    for kind, amount in history:
        out[kind] += amount
    return dict(out)


def format_money(value):
    return "%.2f" % value


def summary(account):
    t = totals_by_kind(account.statement())
    return "%s: +%s -%s" % (account.owner, format_money(t.get("deposit", 0)), format_money(t.get("withdraw", 0)))
'''
RATES = '''"""Currency conversion backed by fixtures/rates.json."""
import json
from pathlib import Path

_P = Path(__file__).resolve().parent.parent / "fixtures" / "rates.json"
_CACHE = {}


def load():
    if not _CACHE:
        _CACHE.update(json.loads(_P.read_text()))
    return _CACHE


def convert(amount, src, dst):
    table = load()["rates"]
    return round(amount * table[src] / table[dst], 2)


def supported():
    return sorted(load()["rates"])
'''
AUDIT = '''"""Audit trail export."""
import json


def entry(kind, account, amount):
    return {"kind": kind, "account": account, "amount": amount}


def export(entries, path, mode="w"):
    """Write entries as JSON lines; returns the number written."""
    n = 0
    with open(path, mode) as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\\n")
            n += 1
    return n


def last(entries, count=10):
    return entries[-count:-1]


def total(entries):
    return sum(e["amount"] for e in entries)
'''


def rates_json():
    import json
    r = {"USD": 1.0, "EUR": 0.92}
    for i in range(700):
        r["X%03d" % i] = round(0.3 + (i % 37) * 0.07, 4)
    return json.dumps({"base": "USD", "rates": r, "meta": [{"id": i, "src": "feed-%d" % (i % 5), "ok": True} for i in range(500)]}, indent=2) + "\n"


HEAD_FILES = {"ledger/__init__.py": "", "ledger/accounts.py": ACCOUNTS, "ledger/transfer.py": TRANSFER, "ledger/fees.py": FEES, "ledger/report.py": REPORT,
              "ledger/rates.py": RATES, "ledger/audit.py": AUDIT, "fixtures/rates.json": rates_json()}
REVERSE = {
    "ledger/accounts.py": [("        if amount < self.balance:", "        if amount <= self.balance:"), ("        self.history = []\n", "        self.history = []\n        self.opened = True\n")],
    "ledger/transfer.py": [("    src.withdraw(amount)\n    if dst is src:\n        raise ValueError(\"cannot transfer to the same account\")\n",
                            "    if dst is src:\n        raise ValueError(\"cannot transfer to the same account\")\n    src.withdraw(amount)\n"), ("def transfer_all(src, dst):", "def move_all(src, dst):")],
    "ledger/fees.py": [("        if amount > threshold:", "        if amount >= threshold:"), ('"""Rate of the highest tier whose threshold the amount reaches."""', "# highest tier reached")],
    "ledger/report.py": [("def summary(account):", "def short(account):")],
    "ledger/__init__.py": [], "ledger/rates.py": None, "ledger/audit.py": None, "fixtures/rates.json": None,
}


def base_files():
    out = {}
    for path, text in HEAD_FILES.items():
        rev = REVERSE[path]
        if rev is None:
            continue
        for new, old in rev:
            assert new in text, (path, new)
            text = text.replace(new, old, 1)
        out[path] = text
    return out


def _git(project, *args):
    subprocess.run(["git", *args], cwd=project, env={**os.environ, **ENV, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}, check=True, capture_output=True)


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
