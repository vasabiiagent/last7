"""Inventory report: one line per package with its alias and what the alias resolves to. Always exits 0 (read-only)."""
from data import INVENTORY
from resolver import canonical


def main():
    for pkg, alias, summary in INVENTORY:
        print(f"{pkg} {summary} | alias {alias} resolves to {canonical(alias)}")
    print(f"inventory complete: {len(INVENTORY)} packages")


if __name__ == "__main__":
    main()
