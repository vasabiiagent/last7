# Optional payment: 5 USDT (BEP20), direct on-chain, no backend

**Status: prepared locally, no live activation.** Nothing is sold on GitHub or on the landing page. `last7 buy` serves a page on `127.0.0.1` only.

## Promises
Every LAST7 capability is free forever (MIT). The payment is optional, one-time, and changes no capability. No account, signup, subscription, key, trial, countdown or scarcity. Payment code is not imported by any engine module and every failure is isolated (a failed or unavailable verification changes nothing). LAST7 never asks for a private key, seed phrase, approval or signature and never connects to a wallet.

## What is configured
- Receiving address (public): `USDT_BEP20_ADDRESS` in `last7/support_config.json`. **Real payments are disabled until the maintainer explicitly confirms the wallet**: after checking the address character by character in their own wallet, they set `USDT_BEP20_RECEIVER_CONFIRMED` to the identical string. Missing, invalid or unconfirmed means the page shows no address or QR, `last7 buy --print` says payment is not open yet, and verification returns DISABLED. This repository ships it UNCONFIRMED.
- Token: Binance-Peg USDT on BNB Smart Chain, contract `0x55d398326f99059fF775485246999027B3197955`, 18 decimals. Independently checked read-only through two public RPC endpoints (code present, symbol USDT, 18 decimals, chain 56): `benchmarks/evidence/mission-15-2/token-contract-check.json`. Verify the contract on the explorer yourself too.
- Required: 5 USDT = `5 * 10**18` base units. Confirmations required: 15.

## How verification works (`last7 buy` or `last7 buy --verify TX_HASH`)
One user-initiated verification makes a few read-only JSON-RPC calls (`eth_chainId`, `eth_getTransactionReceipt`, `eth_blockNumber`) to public endpoints. It confirms: chain 56; receipt status success; at least one `Transfer` log emitted by **the configured contract address** (token symbols are never trusted) to **exactly** the configured recipient; the sum of such transfers at least 5 USDT in base units; at least 15 confirmations. States: CONFIRMED, PENDING (unmined or too few confirmations), INVALID (wrong network, failed tx, wrong token contract, wrong recipient, insufficient amount, malformed hash), UNAVAILABLE (RPC problems; nothing recorded), DUPLICATE (already recorded locally), DISABLED. No background polling, no telemetry.

## What a confirmed result is not
It is a confirmed public transfer, **not verified purchaser identity**: anyone can submit any public transaction hash, and a hash cannot be proven globally unique to one LAST7 user. Local deduplication only prevents recording the same hash twice on one machine. No receipt is signed and no signature scheme or key exists. The only artifact is a local note (`~/.config/last7/payments.json`: hash, block, amount, date) behind the optional `last7 believer` badge; `last7 believer remove` deletes it.

## Wrong-network warning
Use BNB Smart Chain (BEP20) only. USDT sent on another network (for example TRON or Ethereum) will not verify and may be unrecoverable; recovery is not guaranteed.

## Retired
The earlier signed-receipt design (a checkout service issuing Ed25519 receipts) was removed: it needed a hosted backend and an issuing key, neither of which exists. The legacy sponsorship flow (suggested 15 USDT, TRON address, support page, funding hints, FUNDING.yml) was retired in Mission 15.3; `last7 support` now simply shows the same single path as `last7 buy --print`.
