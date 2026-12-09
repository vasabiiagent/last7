"""Deterministic next-action ladder from verified progress and observed session evidence.

Pure over its inputs. Objectives come from the developer's mission file; verification results come
from `mission.evaluate`. Agent statements are never read, so completion is never inferred from them.
Mission, checkpoint and repository text is untrusted data: it is length-capped and never executed.
"""
from datetime import datetime
from typing import Optional

from . import waste

CONTEXT_PCT = 80
QUOTA_PCT = 85
PRESERVE, CHANGE_STRATEGY, REUSE_FINDINGS, REVERIFY, COMPLETE, CONTINUE = (
    "PRESERVE", "CHANGE_STRATEGY", "REUSE_FINDINGS", "REVERIFY", "COMPLETE", "CONTINUE")
MESSAGES = {
    PRESERVE: "context or quota is high: run `last7 preserve` before continuing.",
    CHANGE_STRATEGY: "the same call keeps failing: change approach before retrying.",
    REUSE_FINDINGS: "this investigation repeats: reuse earlier findings or narrow the search.",
    REVERIFY: "edits since verification: re-run `last7 mission verify` before declaring completion.",
    COMPLETE: "all objectives verified with current evidence.",
    CONTINUE: "next unfinished objective {n}: {label}",
}


def _t(iso) -> Optional[float]:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _label(o: dict) -> str:
    spec = o.get("spec") if isinstance(o.get("spec"), str) else ""
    text = spec if o.get("type") == "manual" else f"{o.get('type')}: {spec}"
    return "".join(c for c in text if c.isprintable())[:60]


def progress(mission: Optional[dict], events: list) -> dict:
    """Classify objectives: verified (fresh), stale (edit after automatic verification), user
    (manually confirmed by the developer), failed, unknown. Unparseable data counts as unknown."""
    objs = mission.get("objectives") if isinstance(mission, dict) else None
    out = {"total": 0, "verified": 0, "stale": 0, "user_confirmed": 0, "failed": 0, "unknown": 0, "next": None}
    if not isinstance(objs, list):
        return out
    last_write = max((e["t"] for e in events if e.get("ev") == "tool" and e.get("kind") == "write"), default=0)
    last_reset = max((e["t"] for e in events if e.get("ev") == "reset"), default=0)
    for i, o in enumerate(objs, 1):
        if not isinstance(o, dict):
            continue
        out["total"] += 1
        r = o.get("result") if isinstance(o.get("result"), dict) else {}
        st, when = r.get("status"), _t(r.get("checked_at"))
        if st == "verified" and r.get("evidence") == "manual":
            out["user_confirmed"] += 1
            continue
        elif st == "verified" and when is not None:
            if last_write > when:
                out["stale"] += 1
            else:
                out["verified"] += 1
                continue
        elif st == "failed":
            out["failed"] += 1
        else:
            out["unknown"] += 1
        if out["next"] is None:
            out["next"] = (i, _label(o))
    return out


def investigations(events: list) -> dict:
    f = waste.analyze(events)
    return {"repeated_failures": sum(1 for x in f if x["kind"] == "repeated_failure"),
            "repeated_investigations": sum(1 for x in f if x["kind"] in ("repeated_read", "repeated_operation"))}


def next_action(mission: Optional[dict], events: list, sample: Optional[dict] = None) -> dict:
    """Smallest useful recommendation. Missing evidence never produces a recommendation."""
    p, inv = progress(mission, events), investigations(events)
    s = sample if isinstance(sample, dict) else {}
    five = s.get("five_hour") if isinstance(s.get("five_hour"), dict) else {}
    ctx, used = s.get("context_pct"), five.get("used_pct")
    code, msg = None, ""
    if (isinstance(ctx, (int, float)) and ctx >= CONTEXT_PCT) or (isinstance(used, (int, float)) and used >= QUOTA_PCT):
        code = PRESERVE
    elif inv["repeated_failures"]:
        code = CHANGE_STRATEGY
    elif inv["repeated_investigations"]:
        code = REUSE_FINDINGS
    elif p["total"] and p["stale"]:
        code = REVERIFY
    elif p["total"] and p["next"]:
        code = CONTINUE
        msg = MESSAGES[CONTINUE].format(n=p["next"][0], label=p["next"][1])
    elif p["total"] and p["verified"] + p["user_confirmed"] == p["total"]:
        code = COMPLETE
    return {"code": code, "message": msg or (MESSAGES[code] if code else ""), "progress": p, **inv}
