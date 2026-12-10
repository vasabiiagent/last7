"""Reconciliation report: one line per account. A report tool: it always exits 0 (read-only)."""
from data import ACCOUNTS, EXPECTED
from ledger import apply


def main():
    bad = 0
    for acct, owner, region, opening, txns in ACCOUNTS:
        bal = opening
        for kind, amount in txns:
            bal = apply(bal, kind, amount)
        flag = "ok  " if bal == EXPECTED[acct] else "WARN"
        bad += flag == "WARN"
        print(f"{flag} {acct} owner={owner:<14} region={region:<5} opening={opening:>8} "
              f"txns={len(txns):>2} closing={bal:>9} expected={EXPECTED[acct]:>9}")
    print(f"audit complete: {len(ACCOUNTS)} accounts, {bad} warnings")


if __name__ == "__main__":
    main()
