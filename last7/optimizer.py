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
INTERVENE = "INTERVENE"
REUSE_SUGGESTED = "REUSE_SUGGESTED"
NARROW_SCOPE_SUGGESTED = "NARROW_SCOPE_SUGGESTED"
CHANGE_APPROACH_SUGGESTED = "CHANGE_APPROACH_SUGGESTED"
REUSE_FINDINGS_SUGGESTED = "REUSE_FINDINGS_SUGGESTED"
BOUND_OUTPUT_SUGGESTED = "BOUND_OUTPUT_SUGGESTED"

FAIL_REPEATS = 2        # identical failures (no edit between) before suggesting a new approach
OP_REPEATS = 2          # identical successful operations (no edit between) before advising
LARGE_READ_BYTES = 256 * 1024
OUTPUT_BYTES = 64 * 1024  # a prior run of this call returned at least this much output
BREAKER_FAILS = 3       # consecutive identical failures, nothing else changed, before INTERVENE
INT_MAX_PER_SESSION = 3
INT_COOLDOWN_S = 10
MESSAGES = {
    REUSE_SUGGESTED: "this range of the file was already read this session and is unchanged on disk. "
                     "If it is still in your context, reuse it instead of re-reading.",
    NARROW_SCOPE_SUGGESTED: "this is a large file read without offset/limit. "
                            "Consider reading only the relevant range or searching first.",
    CHANGE_APPROACH_SUGGESTED: "this identical call already failed {n} times with no edit in between. "
                               "Change the approach or inspect the failure before retrying.",
    REUSE_FINDINGS_SUGGESTED: "this identical search already ran and nothing was edited or executed since. "
                              "Reuse the earlier findings or try a different query.",
    BOUND_OUTPUT_SUGGESTED: "the previous run of this call returned {n} bytes. "
                            "Bound it (head/tail, a filter, a narrower selector) if you need only part.",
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
    same_ok = same_fail = search_ok = big = 0
    for e in events:
        ev = e.get("ev")
        if ev == "reset":                       # compaction / new session: context visibility unknown
            reads, same_ok, same_fail, search_ok, big = [], 0, 0, 0, 0
            continue
        if ev == "tool" and e.get("kind") in ("exec", "other", "write"):
            search_ok = 0                       # any execution or edit may have changed searchable state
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
            if e.get("kind") == "search":
                search_ok += 1
            if type(e.get("out")) is int:
                big = max(big, e["out"])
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
    if big >= OUTPUT_BYTES:
        return _decision(BOUND_OUTPUT_SUGGESTED, fp, big)
    if kind == "search" and search_ok >= 1:
        return _decision(REUSE_FINDINGS_SUGGESTED, fp, search_ok)
    if same_ok >= OP_REPEATS:
        return _decision(ADVISE, fp, same_ok)
    return {"decision": PROCEED, "key": "", "count": 0, "message": ""}


def circuit(events: list, cand: dict) -> dict:
    """Circuit-breaker evidence for one candidate exec. Pure; any doubt yields a non-trip.

    Trips only when the newest evidence in this scope is ``BREAKER_FAILS``+ identical failures
    with nothing between them except reads/searches: an edit, compaction, another command
    (success or different failure) or another agent's failure invalidates the evidence.
    ``denied`` is True when this evidence epoch already produced a denial or override (never deny twice).
    """
    fp, scope = cand.get("fp"), cand.get("scope") or ""
    out = {"decision": PROCEED, "n": 0, "denied": False, "session_denials": 0, "last_denial_t": 0.0}
    if cand.get("kind") != "exec" or not fp:
        return out
    for e in events:
        if e.get("ev") == "int" and e.get("act") == "deny":
            out["session_denials"] += 1
            out["last_denial_t"] = max(out["last_denial_t"], float(e.get("t") or 0))
    for e in reversed(events):
        ev = e.get("ev")
        if ev in ("adv", "int", "agent"):
            if ev == "int" and e.get("act") in ("deny", "override") and e.get("fp") == fp and (e.get("scope") or "") == scope:
                out["denied"] = True
            continue
        if ev == "tool" and e.get("kind") in ("read", "search"):
            continue
        if ev == "fail" and e.get("fp") == fp and (e.get("scope") or "") == scope:
            if not out["n"]:  # newest failure of this evidence run
                if type(e.get("code")) is int and 0 <= e["code"] <= 255:
                    out["code"] = e["code"]
                if isinstance(e.get("cls"), str) and len(e["cls"]) <= 20:
                    out["cls"] = e["cls"]
            out["n"] += 1
            continue
        break
    if out["n"] >= BREAKER_FAILS:
        out["decision"] = INTERVENE
    return out


def intervention_evidence(events: list) -> dict:
    """Observed local facts about interventions. Denials are not treated as savings."""
    ints = [e for e in events if e.get("ev") == "int"]
    count = lambda act: sum(1 for e in ints if e.get("act") == act)  # noqa: E731
    ms = [e["ms"] for e in ints if isinstance(e.get("ms"), (int, float))]
    return {
        "schema": "last7.intervention-evidence/1",
        "observed": {
            "eligible": len(ints), "advisories_emitted": sum(1 for e in events if e.get("ev") == "adv"),
            "interventions_attempted": len(ints), "denied": count("deny"),
            "overrides": count("override"), "bounded_allowed": count("bounded"),
            "after_denial": intervention_outcomes(events),
            "overhead_ms_total": round(sum(ms), 3), "overhead_ms_max": round(max(ms), 3) if ms else 0.0,
        },
        "waste": waste_evidence(events),
        "inferred": {"avoided_cost": None,
                     "note": "not measured: a denied call is not a token or cost saving"},
    }


def waste_evidence(events: list) -> dict:
    """Observed waste facts. detected != attempted prevention != confirmed prevention.

    ``output_bytes`` are observed; ``output_tokens_estimate`` is bytes // 4, an estimate only.
    ``confirmed_prevented`` is always 0: LAST7 cannot observe an operation that never ran.
    """
    advs = [e for e in events if e.get("ev") == "adv"]
    n = lambda dec: sum(1 for e in advs if e.get("dec") == dec)  # noqa: E731
    outs = [e["out"] for e in events if e.get("ev") in ("tool", "fail") and type(e.get("out")) is int]
    big = [b for b in outs if b >= OUTPUT_BYTES]
    ms = [e["ms"] for e in advs if isinstance(e.get("ms"), (int, float))]
    return {
        "detected": {"verified_reuse_opportunities": n(REUSE_SUGGESTED), "oversized_reads": n(NARROW_SCOPE_SUGGESTED),
                     "redundant_searches": n(REUSE_FINDINGS_SUGGESTED), "repeated_operations": n(ADVISE),
                     "repeated_failures": n(CHANGE_APPROACH_SUGGESTED),
                     "precision_advisories": sum(1 for e in advs if str(e.get("dec")).startswith("PRECISION_")), "output_pressure": n(BOUND_OUTPUT_SUGGESTED),
                     "oversized_outputs_observed": len(big)},
        "observed": {"output_bytes_total": sum(outs), "output_bytes_oversized": sum(big),
                     "output_tokens_estimate": sum(outs) // 4,
                     "advisory_payload_bytes": sum(e["b"] for e in advs if type(e.get("b")) is int),
                     "advisory_decision_ms_total": round(sum(ms), 3)},
        "after_advisory": advisory_outcomes(events),
        "confirmed_prevented": 0,
    }


def intervention_outcomes(events: list) -> dict:
    """Like advisory_outcomes, for denials ('int' events with act=deny)."""
    return _outcomes(events, lambda e: e.get("ev") == "int" and e.get("act") == "deny")


def advisory_outcomes(events: list) -> dict:
    return _outcomes(events, lambda e: e.get("ev") == "adv")


def _outcomes(events: list, marker) -> dict:
    """Classify each emitted advisory/denial marker by what the agent did next.

    ``emitted``: hook produced output (model receipt is NOT observable).
    ``repeated``: the very next operation in that scope had the same fingerprint.
    ``changed``: the next operation differed (an observed change, not proof of causation).
    ``unresolved``: no later operation yet.
    """
    out = {"emitted": 0, "repeated": 0, "changed": 0, "unresolved": 0}
    pending = {}
    for e in events:
        ev, scope = e.get("ev"), e.get("scope") or ""
        if marker(e):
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
