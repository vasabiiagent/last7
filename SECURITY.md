# Security Policy

## Supported versions

Only the latest published release receives fixes.

## Reporting a vulnerability

Please do not open a public issue with exploit details. Use GitHub's private
reporting: the repository's **Security** tab, then **Report a vulnerability**.
If that option is unavailable, open a public issue titled "Security contact
request" with no technical details and a maintainer will arrange a private channel.

Useful reports include: LAST7 version, OS, Python version, and minimal steps.
Expect an acknowledgement within a few days; this is a volunteer project and
there is no bounty.

## Threat model (what LAST7 defends)

- **Untrusted repository content.** Mission files, checkpoints, settings and
  event files are parsed as untrusted data. LAST7 never executes anything found
  in them. Test commands run only with explicit `--run-tests` authorization, only
  if the mission file's HMAC (key in `~/.last7/key`, outside the repo) verifies,
  without a shell, with output discarded.
- **Settings integrity.** `guard install` previews a diff, backs up, writes only
  project-local files, refuses symlinked or unparsable settings, and uninstall removes
  only entries whose command matches LAST7's own `guard hook|statusline`.
  A previous statusLine is restored only from a signed record.
- **Checkpoint trust.** Resume labels stored text as unsigned and untrusted. The loader restricts checkpoint files to bounded regular files. Matching branch and commit metadata leaves working-tree freshness unknown.
- **Data minimization.** Hook events hold salted fingerprints and coarse metadata,
  never prompts, source, tool output, credentials, file names or full commands.
- **Output safety.** Receipts and reports strip control characters, redact secret
  shapes and the home directory, omit repository paths, and escape SVG text.
  Nothing is written or sent unless you pass an explicit output path.
- **Availability.** Hooks and statusline always exit 0, are size-capped (1 MiB stdin),
  bounded in storage, ignore malformed input, and have a recursion guard.

## Out of scope / known limits

- Anyone who can already run code as your user can read `.last7/` and `~/.last7/key`.
- Secret redaction is best-effort pattern matching.
- Fingerprints are salted hashes; they are not a cryptographic privacy guarantee against
  someone who has both the salt and a guess of the target.
- `claude` is invoked once with `--version` by the installer to detect the version.
