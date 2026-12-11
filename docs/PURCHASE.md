# Early Believer Edition (optional, $5 one-time): how it works

**Status: prepared, NOT live.** No payment provider is connected, so checkout is closed, the landing page hides the purchase button, and no receipt can verify. Nothing here has been simulated as production evidence.

## Promises
Every LAST7 capability is free forever (MIT). The Early Believer Edition is a receipt and a local badge and changes **no** capability. No account, no signup, no key, no trial, no subscription, no recurring charge, no countdown, no scarcity. Payment never touches LAST7 functionality: no engine module imports `last7/believer.py`, and a failed or absent purchase changes nothing. LAST7 never collects payment credentials.

## Flow (to be activated by the maintainer)
1. Guest checkout hosted by an approved payment provider (hosted payment page; card data never reaches LAST7 or this site).
2. The maintainer's checkout service receives the provider's server-to-server confirmation (webhook with signature verification, or a retrieve-by-id call using the provider's secret key). **Only a server-side-confirmed payment issues a receipt.**
3. The service signs `last7-believer-v1|early-believer|<order id>|<YYYY-MM-DD>` with an Ed25519 key and returns `{"v":1,"product":"early-believer","order":..,"issued":..,"sig":hex}`. The receipt holds no name, email or payment data.
4. The buyer saves it and runs `last7 believer add receipt.json`. LAST7 verifies the signature locally with the vetted `cryptography` package (optional extra: `pip install "last7[believer]"`; no custom cryptography) against `believer_public_key` in `last7/support_config.json`, re-verifies it on every use, and shows the badge in `last7 believer` / `last7 value`.
5. `site/checkout.json` `checkout_url` (https only) reveals the purchase button on the landing page; `null` keeps it hidden.

## Blockers (exact)
- No approved payment provider account with guest checkout and server-side confirmation is connected (the repository only contains a voluntary crypto-address page, `site/support/`, which cannot confirm payments).
- No issuing key pair exists: `believer_public_key` is not set, so every receipt is rejected by design. The signing key must be generated and held only by the maintainer's service.
- The checkout service (webhook handler + signer) is not built or hosted.
Nothing in this repository activates live payments; that requires explicit maintainer approval.

## Privacy
The badge file stays on your machine (`~/.config/last7/believer.json`). LAST7 sends nothing anywhere. `last7 value` shows at most one optional invitation after demonstrated value (10+ retained optimized operations, all originals intact), only on an interactive terminal, never into model-facing output, with permanent dismissal (`last7 value --dismiss-invite`) and none when a receipt is installed.
