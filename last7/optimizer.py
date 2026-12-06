"""OBSERVE -> OPTIMIZE -> EXECUTE: a pure, advisory-only decision engine.

``decide`` inspects one candidate tool request against the bounded, metadata-only
event ledger of the current session and returns a decision class. It never
reads file content, never calls a model, never blocks a tool, and returns
PROCEED whenever evidence is missing or ambiguous. An advisory is a message,
not a prevented operation.
"""
from typing import Optional

PROCEED = "PROCEED"
ADVISE = "ADVISE"
REUSE_SUGGESTED = "REUSE_SUGGESTED"
NARROW_SCOPE_SUGGESTED = "NARROW_SCOPE_SUGGESTED"
CHANGE_APPROACH_SUGGESTED = "CHANGE_APPROACH_SUGGESTED"

FAIL_REPEATS = 2        # identical failures (no edit between) before suggesting a new approach
OP_REPEATS = 2          # identical successful operations (no edit between) before advising
LARGE_READ_BYTES = 256 * 1024
MESSAGES = {
    REUSE_SUGGESTED: "this range of the file was already read this session and is unchanged on disk. "
                     "If it is still in your context, reuse it instead of re-reading.",
    NARROW_SCOPE_SUGGESTED: "this is a large file read without offset/limit. "
                            "Consider reading only the relevant range or searching first.",
    CHANGE_APPROACH_SUGGESTED: "this identical call already failed {n} times with no edit in between. "
                               "Change the approach or inspect the failure before retrying.",
    ADVISE: "this identical operation already ran {n} times with no edit in between. "
            "Confirm another run is needed.",
}


def _decision(kind: str, key: str, n: int = 0) -> dict:
    return {"decision": kind, "key": f"{kind}:{key}", "count": n,
            "message": MESSAGES.get(kind, "").format(n=n)}


def decide(events: list, cand: dict) -> dict:
    """events: oldest-first session ledger. cand: normalized candidate (see guard.build_candidate)."""
    kind, fp, scope = cand.get("kind"), cand.get("fp"), cand.get("scope") or ""
    if not fp or kind not in ("read", "exec", "search", "other"):
        return {"decision": PROCEED, "key": "", "count": 0, "message": ""}
    reads = []          # verified coverage of prior reads of this target and scope
    same_ok = same_fail = 0
    for e in events:
        ev = e.get("ev")
        if ev == "reset":                       # compaction / new session: context visibility unknown
            reads, same_ok, same_fail = [], 0, 0
            continue
        if ev == "tool" and e.get("kind") == "write":
            tgt = e.get("tgt")
            if not tgt or tgt == cand.get("tgt"):
                reads.clear()
            same_ok = same_fail = 0
        elif (e.get("scope") or "") != scope:    # agents never share read evidence
            continue
        elif ev == "tool" and e.get("kind") == "read" and cand.get("tgt") and e.get("tgt") == cand["tgt"]:
            reads.append(e)
        elif ev == "tool" and e.get("fp") == fp:
            same_ok += 1
        elif ev == "fail" and e.get("fp") == fp:
            same_fail += 1
    if kind == "read":
        proof, requested = cand.get("proof"), cand.get("requested")
        if proof and requested and requested[0] <= requested[1]:
            start, end = requested
            for read in reads:
                span = read.get("coverage")
                if (read.get("proof") == proof and isinstance(span, list) and len(span) == 2
                        and all(type(n) is int for n in span) and span[0] <= start <= end <= span[1]):
                    return _decision(REUSE_SUGGESTED, fp, len(reads))
        ver = cand.get("ver")
        if ver:
            size = ver.rpartition(":")[2]
            if cand.get("full") and size.isdigit() and int(size) >= LARGE_READ_BYTES:
                return _decision(NARROW_SCOPE_SUGGESTED, cand.get("tgt") or fp)
        return {"decision": PROCEED, "key": "", "count": 0, "message": ""}
    if same_fail >= FAIL_REPEATS:
        return _decision(CHANGE_APPROACH_SUGGESTED, fp, same_fail)
    if same_ok >= OP_REPEATS:
        return _decision(ADVISE, fp, same_ok)
    return {"decision": PROCEED, "key": "", "count": 0, "message": ""}


def advisory_outcomes(events: list) -> dict:
    """Classify each emitted advisory ('adv' event) by what the agent did next.

    ``emitted``: hook produced output (model receipt is NOT observable).
    ``repeated``: the very next operation in that scope had the same fingerprint.
    ``changed``: the next operation differed (an observed change, not proof of causation).
    ``unresolved``: no later operation yet.
    """
    out = {"emitted": 0, "repeated": 0, "changed": 0, "unresolved": 0}
    pending = {}
    for e in events:
        ev, scope = e.get("ev"), e.get("scope") or ""
        if ev == "adv":
            out["emitted"] += 1
            if scope in pending:
                out["unresolved"] += 1
            pending[scope] = e.get("fp")
        elif ev in ("tool", "fail") and scope in pending:
            key = "repeated" if e.get("fp") == pending.pop(scope) else "changed"
            out[key] += 1
        elif ev == "reset":
            out["unresolved"] += len(pending)
            pending.clear()
    out["unresolved"] += len(pending)
    return out
