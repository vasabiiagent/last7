# Sponsorship

**Status: live** at https://vasabiiagent.github.io/last7/support/ (both QR codes decoded to the configured addresses on the public page). `.github/FUNDING.yml` points the Sponsor button there. No transfers have been tested or verified by this repository. There are no sponsors; this page will never list fake ones.

LAST7 is MIT-licensed and free. No feature, hook or command asks for payment. Support is voluntary and one-time; "monthly" means choosing to pay again.

## How it works (static only)
`site/support/` is a static page: network picker, address, locally generated QR (vendored MIT `qrcode-generator` 1.4.4, no third-party requests), copy button, suggested amounts (5 / 15 / 29 / 49 / 99 USDT) and network warnings. No backend, database, wallet connection or transaction verification. It shows nothing payable unless **both** `USDT_BEP20_ADDRESS` (BNB Smart Chain, `0x…`) and `USDT_TRC20_ADDRESS` (TRON, `T…`) in `site/support/config.json` pass syntax checks. BEP20 and TRC20 USDT are different assets and not interchangeable.

## Activation (maintainer, after approving addresses)
1. Verify each address in your own wallet for the correct network and USDT, and send a small test transfer.
2. Put both addresses in `site/support/config.json`; run `python3 -c "from last7 import funding; print(funding.valid_bep20('0x…'), funding.valid_trc20('T…'))"` (checks syntax and TRON checksum, not ownership).
3. Scan each rendered QR with a wallet and confirm the address matches character for character.
4. Enable Pages (Settings → Pages → Source: GitHub Actions), run the `pages` workflow.
5. Add `.github/FUNDING.yml` with `custom: ["https://vasabiiagent.github.io/last7/support/"]`.
