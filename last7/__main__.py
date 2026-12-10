import sys

_HOOK_FLAGS = {"--inject-context", "--observe-only", "--optimize", "--reduce", "--gateway"}


def _hook_fast(argv):
    """`guard hook [flags]` is the hot path: skip the CLI's import tree. Anything unusual falls back to the full CLI."""
    from . import guard
    flags = set(argv[2:])
    try:
        raw = sys.stdin.read(guard.MAX_STDIN)
    except (OSError, ValueError, UnicodeError):
        raw = ""
    out = guard.handle_hook(raw, inject="--inject-context" in flags, observe_only="--observe-only" in flags,
                            verify_reads="--optimize" in flags and "--observe-only" not in flags,
                            reduce="--reduce" in flags and "--observe-only" not in flags,
                            gateway="--gateway" in flags and "--observe-only" not in flags)
    if out:
        print(out)
    return 0


if sys.argv[1:3] == ["guard", "exec"]:
    from . import gateway
    sys.exit(gateway.main(sys.argv[3:]))
if sys.argv[1:3] == ["guard", "hook"] and set(sys.argv[3:]) <= _HOOK_FLAGS:
    sys.exit(_hook_fast(sys.argv[1:]))

from .cli import main

sys.exit(main())
