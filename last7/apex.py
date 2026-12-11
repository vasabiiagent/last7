"""LAST7 APEX: deterministic precision rules shared by the reducer, plus an advisory capacity/profile view.

Pure, stdlib only, no inference. Inputs are the output text, the command the model itself issued (authorized task context) and
statusline readings. It never changes a model, effort, permission or task; every uncertain case returns "keep everything / unchanged".
"""
import re
import shlex
from collections import Counter

RARE_CAP = 40            # exceptional records kept in one view
TERM_CAP = 20            # task-term lines kept in one view
TERM_MAX_SHARE = 0.03    # a term present in more than this share of lines selects nothing useful
DENSE_SHARE = 0.5        # omitted lines that are all-distinct shapes: the preview would hide real content
_VAR = re.compile(r"0x[0-9a-fA-F]+|\b[0-9a-f]{7,}\b|\d+")


def template(line):
    """Line shape with numbers and hashes erased: repeated progress lines share one, an exceptional record does not."""
    return _VAR.sub("#", line.strip())


def shapes(ls):
    return [template(l) if l.strip() else None for l in ls]


def rare_records(ls, keep, sh=None):
    """Lines whose shape occurs once in an output dominated by repeated shapes: exceptional records with no diagnostic keyword.
    Empty when the output is not mostly repetition (then nothing is 'exceptional') or the exceptions are too many to be exceptions."""
    sh = sh or shapes(ls)
    cnt = Counter(s for s in sh if s)
    total = sum(cnt.values())
    if not total or sum(c for c in cnt.values() if c >= 5) < 0.7 * total:
        return set()
    rare = [i for i, s in enumerate(sh) if s and cnt[s] == 1 and i not in keep]
    return set(rare) if len(rare) <= RARE_CAP else set()


def terms(command):
    """Selective tokens of the command the model issued (arguments, not flags or the program). Bounded; unparseable -> none."""
    if not isinstance(command, str) or len(command) > 2000:
        return []
    try:
        toks = shlex.split(command)
    except ValueError:
        return []
    out = []
    for t in toks[1:]:
        if t.startswith("-") or not 4 <= len(t) <= 80 or "\n" in t:
            continue
        for v in (t, t.rsplit("/", 1)[-1].split("::")[-1]):
            if len(v) >= 4 and v not in out:
                out.append(v)
    return out[:8]


def task_lines(ls, keep, tt):
    """Lines containing a selective command term (e.g. the test named in `pytest -k NAME`)."""
    found = set()
    for t in tt:
        hit = [i for i, l in enumerate(ls) if t in l]
        if 0 < len(hit) <= max(1, TERM_MAX_SHARE * len(ls)):
            found.update(i for i in hit if i not in keep)
    return found if len(found) <= TERM_CAP else set()


def dense(ls, keep, sh=None):
    """True when the lines a preview would hide are mostly distinct shapes: delivering them unchanged beats a recovery turn."""
    sh = sh or shapes(ls)
    omitted = [s for i, s in enumerate(sh) if s and i not in keep]
    return len(omitted) >= 20 and len(set(omitted)) > DENSE_SHARE * len(omitted)


# ---- advisory profile and capacity (never acts) ----

STANDARD, ADAPTIVE, SURVIVAL = "STANDARD", "ADAPTIVE", "SURVIVAL"
PROFILE_TEXT = {
    STANDARD: "no pressure measured: work normally.",
    ADAPTIVE: "pressure rising: prefer bounded reads and searches, reuse findings, finish the current task before starting another.",
    SURVIVAL: "a window or the context is nearly exhausted: run `last7 preserve` now and continue in a fresh session at a task boundary.",
}


def profile(rep, sample, th):
    """Profile from measured readings only. Unknown readings never raise or lower pressure on their own; the result is a recommendation."""
    reasons, level = [], 0
    s = sample if isinstance(sample, dict) else {}
    ctx = s.get("context_pct")
    if isinstance(ctx, (int, float)):
        if ctx >= th["context_critical"]:
            level, reasons = 2, reasons + [f"context {ctx:.0f}% >= {th['context_critical']:.0f}%"]
        elif ctx >= th["context_caution"]:
            level, reasons = max(level, 1), reasons + [f"context {ctx:.0f}% >= {th['context_caution']:.0f}%"]
    for key, w in rep.get("windows", {}).items():
        left, verdict = w["view"].get("remaining_pct"), w["forecast"].get("verdict")
        if w["view"].get("state") != "fresh":
            continue
        if left and left[1] <= th["quota_critical"]:
            level, reasons = 2, reasons + [f"{key} remaining <= {left[1]:.0f}% (upper bound)"]
        elif left and left[1] <= th["quota_caution"] or verdict == "AT_RISK":
            level, reasons = max(level, 1), reasons + [f"{key}: {'at risk before reset' if verdict == 'AT_RISK' else 'remaining low'}"]
    name = (STANDARD, ADAPTIVE, SURVIVAL)[level]
    return {"profile": name, "reasons": reasons or ["no measured pressure"], "advice": PROFILE_TEXT[name],
            "task_boundary": level >= 1 and "finish or checkpoint the current task, then start the next one in a fresh session" or None,
            "automatic_changes": "none: LAST7 never changes model, effort, permissions or task scope"}


def capacity(rep):
    """Three separated layers. measured = readings (quantized, account-wide); estimated = recent observed rate; projected = forecast
    from that rate with its assumption. Tokens are never converted to quota."""
    out = {}
    for key, w in rep.get("windows", {}).items():
        v, r, f = w["view"], w["rate"], w["forecast"]
        out[key] = {"measured": {k: v.get(k) for k in ("state", "used_pct", "remaining_pct", "seconds_to_reset") if k in v},
                    "estimated": {"rate_pts_per_hour": r.get("pts_per_hour") if isinstance(r, dict) else None, "basis": "recent account-wide readings"},
                    "projected": {k: f.get(k) for k in ("verdict", "hours_to_exhaustion_at_mean_rate", "hours_to_reset", "assumption") if k in f}}
    out["never"] = "token savings are not quota savings; no per-task quota cost is invented"
    return out
