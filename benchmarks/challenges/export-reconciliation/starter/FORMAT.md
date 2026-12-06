# Daily export reconciliation contract

reconcile(ledger, export_rows) compares a mapping of account IDs to balances
in integer cents against an iterable of CSV-style row dictionaries. Return a
mapping of account IDs to exported cents minus ledger cents. Omit zero
differences. An account present on only one side has a zero balance on the
other. Both inputs are read-only and the export iterable can be single-pass.

## Legacy rows

Rows without a format field, or with format "legacy", use "account" and
"amount_cents". Account is a nonempty string and is used exactly as supplied.
Amount is an ASCII signed base-10 integer string with no whitespace. Every
legacy row counts, including identical rows, because these rows have no
transaction ID. Extra fields are ignored.

## Vendor v2 rows

Rows with format "v2" require nonempty "transaction_id" and "account_id"
strings. Strip surrounding whitespace from both before comparison or lookup.
Amount is a nonnegative decimal string in dollars, with digits before the
decimal point and zero, one or two fractional digits (if a point appears, at
least one digit must follow it). Use ASCII digits and exact cents. Status is
one of "posted", "reversed", and "pending". Posted adds the amount, reversed
subtracts it, and pending contributes zero.

A normalized transaction ID can appear more than once. Ignore a replay when
its normalized account, amount in cents, and status match the earlier row.
Raise ValueError for conflicts, including conflicts involving pending rows.
Transaction IDs are global across accounts. Extra fields are ignored.

Raise ValueError for missing or invalid required row fields, unsupported
formats, invalid amounts or unknown statuses. Validate pending rows too.
