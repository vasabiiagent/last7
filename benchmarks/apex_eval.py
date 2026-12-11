"""Mission 14.3.5 deterministic offline evaluation of the reducer (no model, no network, no live session).

Measures, per fixture: delivered chars, whether engaged, whether each planted 'needle' (a line the task needs) is visible in the
delivered view, the chars the model would have to read to obtain a hidden needle (whole spill vs the exact omitted range), and
exact-recovery integrity. Fixtures are fixed and were written before the APEX change; needles are never tuned to the reducer.
This is a proxy: it does not measure model behaviour, provider tokens or quota.

  python3 -m benchmarks.apex_eval [--json]
"""
import json
import random
import re
import sys

from last7 import reduce

_OMIT = re.compile(r"\[\.\.\. (\d+) lines omitted(?: \(original lines (\d+)-(\d+)\))? \.\.\.\]")


def _noise(n, seed=1):
    r = random.Random(seed)
    return ["compiling module_%d ok in %dms" % (i, r.randint(1, 90)) for i in range(n)]


def _dense(n, seed=2):
    r = random.Random(seed)
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima".split()
    return ["%s: %s %s handled request %s for tenant %s" % (r.choice(words), r.choice(words), r.choice(words), r.randint(1000, 9999), r.choice(words)) for _ in range(n)]


def fixtures():
    out = []
    n = _noise(900)
    out.append(("small-output", "ls", "\n".join(n[:20]), []))
    n = _noise(900); n[450] = "stage two complete, checkpoint saved"
    out.append(("large-quiet-exception", "make all", "\n".join(n) + "\n900 modules built", ["checkpoint saved"]))
    n = _noise(900); n[400] = "FAILED tests/test_x.py::test_a - AssertionError: 3 != 4"
    out.append(("large-failing-test", "pytest -q", "\n".join(n) + "\n1 failed, 899 passed in 3.2s", ["AssertionError: 3 != 4"]))
    n = _noise(900); n[300] = "renamed billing_window to window_billing in schema"; n[600] = "migrated 14 rows of ledger_entries"
    out.append(("large-two-quiet-records", "make migrate", "\n".join(n), ["window_billing", "ledger_entries"]))
    n = _noise(900); n[500] = "compiled test_billing_window_edge fixture (3 cases)"
    out.append(("large-task-term", "pytest -k test_billing_window_edge", "\n".join(n) + "\ndone", ["test_billing_window_edge"]))
    d = _dense(400); target = d[210]
    out.append(("information-dense", "grep -rn handled logs/", "\n".join(d), [target]))
    return out


def evaluate(reducer=None):
    reducer = reducer or (lambda text, cmd: reduce.reduce(text, "REF", 0, command=cmd))
    rows = []
    for name, cmd, text, needles in fixtures():
        view = reducer(text, cmd)
        engaged = view is not None
        shown = view if engaged else text
        row = {"fixture": name, "chars": len(text), "delivered": len(shown), "engaged": engaged,
               "needles": len(needles), "needles_visible": sum(1 for x in needles if x in shown), "recovery_chars_needed": 0}
        if engaged:
            body = view.rsplit("\n[LAST7 reduced", 1)[0]
            ls = text.split("\n")
            for x in needles:
                if x in body:
                    continue
                idx = next((i for i, l in enumerate(ls) if x in l), None)
                rng = None
                for m in _OMIT.finditer(body):    # old format has no line range: whole spill must be read
                    if m.group(2) and int(m.group(2)) - 1 <= idx <= int(m.group(3)) - 1:
                        rng = sum(len(l) + 1 for l in ls[int(m.group(2)) - 1:int(m.group(3))])
                row["recovery_chars_needed"] += rng if rng is not None else len(text)
        rows.append(row)
    tot = lambda k: sum(r[k] for r in rows)  # noqa: E731
    return {"rows": rows, "total_chars": tot("chars"), "total_delivered": tot("delivered"), "needles": tot("needles"),
            "needles_visible": tot("needles_visible"), "recovery_chars_needed": tot("recovery_chars_needed"),
            "model_turns_for_hidden_needles": tot("needles") - tot("needles_visible")}


if __name__ == "__main__":
    res = evaluate()
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
    else:
        for r in res["rows"]:
            print("%-26s chars %6d delivered %6d engaged %-5s needles %d/%d recovery_chars %d" % (r["fixture"], r["chars"], r["delivered"], r["engaged"], r["needles_visible"], r["needles"], r["recovery_chars_needed"]))
        print({k: v for k, v in res.items() if k != "rows"})
