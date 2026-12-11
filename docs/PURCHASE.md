# Optional payment: 5 USDT on TRON (TRC20) or BNB Smart Chain (BEP20), direct on-chain, no backend

Nothing is sold on GitHub or on the landing page. `last7 buy` serves a page on `127.0.0.1` only. No domain, hosting, database, signup or wallet connection.

## Promises
Every LAST7 capability is free forever (MIT). Payment is optional, one-time, and every capability is identical with or without it. No account, subscription, key, trial, countdown or scarcity. No engine module imports the payment code and every failure is isolated. LAST7 never asks for a private key, seed phrase, approval or signature.

## Networks and independent gates
| | TRC20 (default) | BEP20 (alternative) |
|---|---|---|
| Receiving address (public) | `TKQSYggt9xt3aR7qZogEbavr9vsQ9hCVsb` (owner-provided; Base58Check verified) | `0xDCb31ba2AE43CFc365E05619067b684482cf00Fd` |
| Token contract | `TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t` (official Tether USDT, 6 decimals) | `0x55d398326f99059fF775485246999027B3197955` (Binance-Peg USDT, 18 decimals) |
| Required | 5,000,000 base units | 5 × 10^18 base units |
| Finality | solidified (final) receipt | 15 confirmations |
| Gate in `last7/support_config.json` | `USDT_TRC20_RECEIVER_CONFIRMED` = the address: **set** (owner-confirmed, Mission 15.4) | `USDT_BEP20_RECEIVER_CONFIRMED` = the address: **set** (owner-confirmed, Mission 15.5) |

A network is enabled only when its address validates AND its own confirmation key equals the address exactly. A confirmation for one network never enables the other. A network whose gate is unset shows no address or QR and returns DISABLED on verification. Both gates are set in this release; the owner stated that both addresses belong to their wallet.
Both contracts were checked independently with read-only calls (symbol, decimals, name, code present): `benchmarks/evidence/mission-15-2/token-contract-check.json` (BSC, two RPC endpoints) and `benchmarks/evidence/mission-15-4/tron-real-chain-check.json` (TRON mainnet genesis block id and USDT contract). Confirm both contracts on the explorers yourself too.

## How verification works (`last7 buy`, or `last7 buy --verify TX --network TRC20|BEP20`)
One user-initiated check, no polling, no retries, no keys. A hash is checked only on the network it was submitted for; a hash of the other network's format is rejected before any request.
- **TRC20:** `getblockbynum 0` must equal TRON mainnet's genesis id; `walletsolidity/gettransactioninfobyid` must return a solidified receipt for that exact id with `receipt.result == SUCCESS`; a Transfer log emitted by the official USDT contract (address compared, never the symbol) to exactly the configured recipient; the sum at least 5,000,000 base units.
- **BEP20:** chain 56, successful receipt, Transfer log from the configured contract to the exact recipient, at least 5 × 10^18, at least 15 confirmations.
States: CONFIRMED, PENDING, INVALID (wrong network, failed transaction, wrong contract, wrong recipient, insufficient amount, malformed or cross-network hash), UNAVAILABLE (rate limit, outage, odd response; nothing is recorded), DUPLICATE (already recorded on this machine, per network), DISABLED.
When automatic verification is unavailable the page offers an explorer link for **manual inspection**, labelled as such: it is never treated as verification and records nothing.

## What a confirmed result is not
A confirmed public transfer, **not verified purchaser identity or globally unique payment ownership**: anyone can submit any public transaction hash. Local deduplication only prevents recording the same hash twice on one machine. No receipt is signed. The only artifact is a local note (`~/.config/last7/payments.json`: network, hash, block, amount, date) behind the optional `last7 believer` badge; `last7 believer remove` deletes it.

## Wrong-network warning
Use the network you chose only. USDT sent on another network will not verify and may be unrecoverable; recovery is not guaranteed.

## Validation status
Offline fixtures cover both engines (wrong network/contract/recipient, insufficient amount, failed and unsolidified transactions, rate limits, duplicates, cross-network hashes). The TRON engine was also run read-only against a real, confirmed third-party USDT transfer (positive, and negative with the wrong recipient): `mission-15-4/tron-real-chain-check.json`. The BEP20 engine was likewise run read-only against a real confirmed third-party USDT transfer on BNB Smart Chain (positive with that transfer's own recipient, negative with the configured address): `mission-15-4/bep20-real-chain-check.json`. **Tested verification is not payments received:** no payment to either configured address exists yet, so neither address has been validated with a real payment to it. Nothing here reports or implies that any payment was received.

## Retired
The signed-receipt design and the legacy sponsorship flow were removed (Missions 15.2 and 15.3).
