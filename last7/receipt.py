"""Intelligence Receipt: measured facts about a mission, with limitations.

Only observed values are reported. Absent data is stated as absent. Receipts
never include repository paths, file names, commands, objective text,
session identifiers or raw usage history, and are only ever written when the
user passes an explicit output path.
"""
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from . import __version__, checkpoint, mission as mission_mod, store, usage, waste
from .handoff import clean
from .privacy import sanitize

SCHEMA = "last7.receipt"
SCHEMA_VERSION = "1.0"


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe(root: Path, text: str, limit: int = 100) -> str:
    return clean(str(text).replace(str(root), "<project>"), limit)


def _window_delta(readings: list, name: str) -> dict:
    """Readings were fresh when measured; absent windows are skipped, never zero."""
    pts = [(r["t"], r[name]["used_pct"], r[name].get("resets_at")) for r in readings
           if isinstance(r.get(name), dict) and r[name].get("used_pct") is not None]
    if not pts:
        return {"available": False, "note": "no reading (rate_limits absent or statusline not installed)"}
    first, last = pts[0], pts[-1]
    out = {"available": True, "first_pct": first[1], "last_pct": last[1],
           "first_at": _iso(first[0]), "last_at": _iso(last[0]), "readings": len(pts)}
    if len(pts) < 2:
        out["delta_pct"], out["note"] = None, "single reading; no change can be computed"
    elif first[2] != last[2]:
        out["delta_pct"], out["note"] = None, "window reset during the mission; no change computed"
    else:
        out["delta_pct"] = round(last[1] - first[1], 2)
        out["note"] = "account-wide change between two readings; not attributed to this mission"
    return out


def collect(root: Path, m: Optional[dict], now: Optional[float] = None, *, for_html: bool = False) -> dict:
    now = time.time() if now is None else now
    data = summarize(root, m, store.all_events(root), usage.samples(root), now, for_html=for_html)
    try:
        valid, _ = checkpoint.list_all(root)
        data["available_checkpoints"] = len(valid)
    except checkpoint.CheckpointError:
        data["available_checkpoints"] = None
    return data


def summarize(root: Path, m: Optional[dict], events: list, readings: list, now: float,
              *, for_html: bool = False) -> dict:
    start = m["started_t"] if m else 0
    end = m.get("finished_t", now) if m else now
    events = [e for e in events if start <= e["t"] <= end]
    by_sid = {}
    for e in events:
        by_sid.setdefault(e["sid"], []).append(e)
    findings = [f for evs in by_sid.values() for f in waste.analyze(evs)]
    tot = waste.totals(events)
    by_kind = Counter(e.get("kind") for e in events if e["ev"] in ("tool", "fail"))
    kinds = ("read", "write", "exec", "search")

    readings = [s for s in readings if start <= s["t"] <= end]
    for snap in ((m or {}).get("usage_start"), (m or {}).get("usage_end")):
        if snap and snap.get("fresh") and not any(r["t"] == snap["t"] for r in readings):
            readings.append(snap)
    readings.sort(key=lambda r: r["t"])
    cost, cost_note = None, None
    per = {}
    for r in readings:
        if r.get("cost_usd") is not None:
            per.setdefault(r["sid"], []).append(r["cost_usd"])
    deltas = [v[-1] - v[0] for v in per.values() if len(v) >= 2 and v[-1] >= v[0]]
    if deltas:
        cost = round(sum(deltas), 4)
    elif per:
        cost_note = "only one cost reading per session; no change computed"
    ctx = [r["context_pct"] for r in readings if r.get("context_pct") is not None]
    usage_block = {
        "readings": len(readings),
        "first_reading_at": _iso(readings[0]["t"]) if readings else None,
        "last_reading_at": _iso(readings[-1]["t"]) if readings else None,
        "five_hour": _window_delta(readings, "five_hour"),
        "seven_day": _window_delta(readings, "seven_day"),
        "context_peak_pct": max(ctx) if ctx else None,
        "session_cost_usd_observed": cost, "session_cost_note": cost_note,
        "latest_session_duration_ms": readings[-1].get("session_duration_ms") if readings else None,
        "latest_session_cost_usd_estimate": readings[-1].get("cost_usd") if readings else None,
    }

    objs, prog, tests = [], None, {"run": 0, "passed": 0, "failed": 0, "not_run": 0}
    if m:
        prog = mission_mod.progress(m)
        for o in m["objectives"]:
            r = o.get("result") or {}
            objs.append({"n": o["id"], "type": o["type"], "status": r.get("status", "unverified"),
                         "evidence": r.get("evidence", "none"), "detail": _safe(root, r.get("detail", ""), 120)})
            if o["type"] == "test":
                st = r.get("status")
                tests["run" if r.get("exit_code") is not None else "not_run"] += 1
                tests["passed"] += st == "verified"
                tests["failed"] += st == "failed" and r.get("exit_code") is not None

    limits = [
        "Tokens saved: not measured. No baseline exists for this mission.",
        "Rate-limit percentages are account-wide; they are not attributed to this mission.",
        "Context tokens/percentages describe the current context window, not cumulative usage.",
        "Events exist only for sessions where LAST7 hooks were installed and enabled.",
    ]
    if not readings:
        limits.append("No usage readings: statusline not installed, or rate_limits absent "
                      "(claude.ai subscribers only, after the first API response).")
    if not m:
        limits.append("No mission defined: all locally recorded events are summarized and no "
                      "objectives were verified.")
    elif not m["objectives"]:
        limits.append("Mission has no objectives: progress is not calculable.")
    if not tot["tool_calls"]:
        limits.append("No tool events recorded in this period.")

    result = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION,
        "generator": {"name": "last7", "version": __version__},
        "generated_at": _iso(now),
        "scope": "mission" if m else "all-recorded-events",
        "title": _safe(root, m["title"]) if m else None,
        "status": ("finished" if m and m.get("finished_at") else "active") if m else None,
        "started_at": m["started_at"] if m else (_iso(events[0]["t"]) if events else None),
        "duration_s": int((end - start) if m else (events[-1]["t"] - events[0]["t"] if events else 0)),
        "usage": usage_block,
        "operations": {**tot,
                       "by_kind": {**{k: by_kind[k] for k in kinds},
                                   "other": sum(n for k, n in by_kind.items() if k not in kinds)},
                       "confirmed_repeated_failures": sum(1 for f in findings if f["level"] == "confirmed"),
                       "suspected_repeat_patterns": sum(
                           f["level"] == "suspected" and f["kind"] in ("repeated_read", "repeated_operation")
                           for f in findings),
                       "suspected_waste_patterns": sum(1 for f in findings if f["level"] == "suspected"),
                       "excess_repeated_executions": waste.excess_repeats(findings),
                       "findings": [{"kind": f["kind"], "level": f["level"], "count": f["count"]}
                                    for f in findings][:20]},
        "objectives": {"progress": prog, "items": objs},
        "tests": tests if m else None,
        "checkpoints": list((m or {}).get("checkpoints", [])),
        "recovery": ["Run `last7 resume` (newest checkpoint) and `git status`; LAST7 never restores code."],
        "limitations": limits,
    }
    if for_html:
        result["usage_at_capture"] = _usage_at_capture(readings, now)
    return result


def _usage_at_capture(readings: list, now: float) -> dict:
    """Provide report freshness metadata without changing the receipt schema."""
    out = {}
    for key in ("five_hour", "seven_day"):
        sample = next((r for r in reversed(readings) if (r.get(key) or {}).get("used_pct") is not None), None)
        if sample:
            window = sample[key]
            reset = window.get("resets_at")
            try:
                reset_at = _iso(reset) if reset is not None else None
            except (ValueError, OverflowError, OSError):
                reset_at = None
            out[key] = {"stale": usage.window_state(window, sample["t"], now) == "stale",
                        "reset_at": reset_at}
    context_samples = [r for r in readings if r.get("context_pct") is not None]
    if context_samples:
        peak = max(reversed(context_samples), key=lambda r: r["context_pct"])
        out["context"] = {"at": _iso(peak["t"]), "stale": now - peak["t"] > usage.STALE_AFTER_S}
    if readings:
        out["latest"] = {"stale": now - readings[-1]["t"] > usage.STALE_AFTER_S}
    return out


def _fmt_dur(s: int) -> str:
    h, rem = divmod(int(s), 3600)
    mi, sec = divmod(rem, 60)
    return (f"{h}h " if h else "") + (f"{mi}m " if h or mi else "") + f"{sec}s"


def _pct_line(label: str, w: dict) -> str:
    if not w["available"]:
        return f"- {label}: no reading"
    if w["delta_pct"] is None:
        return f"- {label}: {w['first_pct']:.0f}% -> {w['last_pct']:.0f}% ({w['note']})"
    return f"- {label}: {w['first_pct']:.0f}% -> {w['last_pct']:.0f}% ({w['delta_pct']:+g} pts, account-wide)"


def to_markdown(d: dict, detailed: bool = False, *, local_report: bool = False) -> str:
    u, o = d["usage"], d["operations"]
    prog = d["objectives"]["progress"]
    L = ["# " + ("LAST7 Mission Report" if local_report else "LAST7 Intelligence Receipt"), ""]
    L += ["## Executive summary", ""]
    title = d["title"] or ("mission title withheld" if d["scope"] == "mission" else "none (all recorded events)")
    L.append(f"**Mission:** {title}"
             + (f" [{d['status']}]" if d["status"] else ""))
    duration = _fmt_dur(d["duration_s"]) if d["started_at"] else "unknown"
    if d["scope"] != "mission" and not d["duration_s"]:
        duration = "unknown"
    L.append(f"**Observed duration:** {duration} | **Generated:** {d['generated_at']} | LAST7 v{__version__}")
    outcomes = ["", "## Verified mission outcomes"]
    if prog is None:
        outcomes.append("- No mission: nothing verified.")
    elif not prog["total"]:
        outcomes.append("- No objectives defined: progress not calculable.")
    else:
        outcomes.append(f"- **{prog['verified']}/{prog['total']} verified** ({prog['automatic']} automatic evidence, "
                 f"{prog['manual']} manual confirmation); {prog['failed']} failed, {prog['unverified']} unverified")
        for it in d["objectives"]["items"]:
            outcomes.append(f"  - #{it['n']} {it['type']}: {it['status']} ({it['evidence']})"
                     + (f" - {it['detail']}" if detailed and it["detail"] else ""))
    if d["tests"] and (d["tests"]["run"] or d["tests"]["not_run"]):
        t = d["tests"]
        outcomes.append(f"- Test evidence: {t['run']} run ({t['passed']} passed, {t['failed']} failed), {t['not_run']} not run")
    L += ["", "## Observed AI resource usage"]
    if not u["readings"]:
        L.append("- No usage readings.")
    else:
        L.append(f"- {u['readings']} reading(s), {u['first_reading_at']} to {u['last_reading_at']}")
        L += [_pct_line("5-hour window", u["five_hour"]), _pct_line("7-day window", u["seven_day"])]
        peak = u["context_peak_pct"]
        L.append("- Peak context utilization: " + ("unknown" if peak is None else f"{peak:.0f}%"))
        if u["session_cost_usd_observed"] is not None:
            L.append(f"- Estimated session cost change: ~${u['session_cost_usd_observed']:.4f}")
        else:
            estimate = u["latest_session_cost_usd_estimate"]
            L.append("- Estimated session cost change: unknown")
            if estimate is not None:
                L.append(f"- Latest session estimate (cumulative): ~${estimate:.4f}")
    L += ["", "## Operation breakdown",
          f"- Tool calls: {o['tool_calls']} | failed (confirmed): {o['failed_calls']} | "
          f"subagent starts: {o['subagent_starts']}"]
    if detailed:
        labels = {"read": "reads", "write": "writes", "exec": "command", "search": "searches", "other": "other"}
        L.append("- " + ", ".join(f"{labels[k]}: {n}" for k, n in o["by_kind"].items()))
    L += ["", "## Waste detection findings",
          f"- Confirmed repeated failures: {o['confirmed_repeated_failures']} | "
          f"suspected waste patterns: {o['suspected_waste_patterns']} "
          f"(~{o['excess_repeated_executions']} extra repeated executions)"]
    if detailed:
        for f in o["findings"]:
            L.append(f"  - {f['level']}: {f['kind'].replace('_', ' ')} ({f['count']} observations)")
    L += outcomes
    L += ["", "## Recovery status"]
    if "available_checkpoints" in d:
        count = d["available_checkpoints"]
        L.append(f"- Project checkpoints available: {'unknown' if count is None else count}")
    if detailed:
        L += [f"- Checkpoint: {c}" for c in d["checkpoints"]]
    L += ["", "## Suggested next steps"]
    if o["suspected_waste_patterns"]:
        L.append("- Review recurring operations before changing your workflow.")
    if not u["readings"]:
        L.append("- Run `last7 settings` to check whether usage collection is configured.")
    if d.get("available_checkpoints"):
        L += [f"- {r}" for r in d["recovery"]]
    else:
        L.append("- Create a local recovery point with `last7 checkpoint`.")
    L += ["", "## Measurement limitations"] + [f"- {x}" for x in d["limitations"]]
    return "\n".join(L) + "\n"


def to_json(d: dict) -> str:
    return json.dumps(d, indent=2, ensure_ascii=False) + "\n"


def shareable(d: dict) -> dict:
    """Keep the existing receipt schema while removing project-identifying fields."""
    return {**d, "title": None, "checkpoints": [],
            "objectives": {**d["objectives"], "items": [
                {**item, "detail": ""} for item in d["objectives"]["items"]
            ]}}


def receipt_rows(d: dict, include_details: bool = False) -> list:
    prog = d["objectives"]["progress"]
    u, o = d["usage"], d["operations"]
    cost = u["session_cost_usd_observed"]
    duration = u.get("latest_session_duration_ms")
    cost_label = "Estimated cost change"
    if cost is None and u["latest_session_cost_usd_estimate"] is not None:
        cost = u["latest_session_cost_usd_estimate"]
        cost_label = "Latest session estimate"
    rows = [
        ("Session duration (latest)", _fmt_dur(duration / 1000) if duration is not None else "Unknown"),
        ("Observed tool operations", str(o["tool_calls"]) if o["tool_calls"] else "None recorded"),
        ("Confirmed failed operations", str(o["failed_calls"]) if o["tool_calls"] else "Unknown"),
        ("Suspected repeat patterns", str(o["suspected_repeat_patterns"]) if o["tool_calls"] else "Unknown"),
        ("Verified mission objectives", f"{prog['verified']} / {prog['total']}"
         if prog and prog["total"] else "Not measured"),
        (cost_label, f"USD {cost:.4f}" if cost is not None else "Unknown"),
    ]
    if include_details and d["title"]:
        rows.insert(0, ("Mission", d["title"]))
    return rows


def to_svg(d: dict, *, include_details: bool = False, demo: bool = False) -> str:
    """Render a static, self-contained receipt with no external references."""
    rows = receipt_rows(d)
    mission_title = d["title"] if include_details else None
    top = 178 if mission_title else 150
    height = top + 276
    title = "DEMO DATA / Intelligence Receipt" if demo else "Intelligence Receipt"
    badge = "DEMO DATA" if demo else "LOCAL EVIDENCE"

    def safe(value: str) -> str:
        # XML 1.0 excludes these code points even when escaped.
        return escape(sanitize(value).replace("\ufffe", "").replace("\uffff", "")
                      .encode("utf-8", "replace").decode())

    body = [
        f'<rect width="720" height="{height}" rx="22" fill="#101216"/>',
        '<rect x="28" y="27" width="48" height="38" rx="8" fill="#FB923C"/>',
        '<text x="52" y="53" text-anchor="middle" font-family="monospace" '
        'font-size="18" font-weight="800" fill="#1B1009">&lt;/7</text>',
        '<text x="88" y="53" font-size="21" font-weight="800" letter-spacing="2" fill="#F6F4F1">LAST7</text>',
        '<rect x="540" y="30" width="152" height="29" rx="6" fill="#2B211B" stroke="#58402F"/>',
        f'<text x="616" y="49" text-anchor="middle" font-size="12" font-weight="750" '
        f'letter-spacing="1.1" fill="#FFC397">{badge}</text>',
        '<text x="28" y="106" font-size="34" font-weight="750" fill="#F6F4F1">Intelligence receipt</text>',
        '<text x="30" y="129" font-size="14" fill="#B3B8C2">Make every token count.</text>',
    ]
    if mission_title:
        short = mission_title if len(mission_title) <= 68 else mission_title[:67] + "…"
        body.append(f'<svg x="30" y="140" width="660" height="24">'
                    f'<text y="17" font-size="15" fill="#FFC397">Mission · {safe(short)}</text></svg>')
    for i, (label, value) in enumerate(rows):
        x, y = 28 + (i % 3) * 224, top + (i // 3) * 100
        body.extend([
            f'<rect x="{x}" y="{y}" width="216" height="91" rx="10" fill="#191C22" stroke="#30353E"/>',
            f'<text x="{x + 14}" y="{y + 27}" font-size="13" fill="#B3B8C2">{safe(label)}</text>',
            f'<text x="{x + 14}" y="{y + 66}" font-size="24" font-weight="750" fill="#F6F4F1">{safe(value)}</text>',
        ])
    body.extend([
        f'<rect x="28" y="{height - 65}" width="664" height="1" fill="#30353E"/>',
        f'<text x="30" y="{height - 42}" font-size="13" fill="#B3B8C2">'
        'Observed records · Estimated cost · Tokens saved: unmeasured</text>',
        f'<text x="30" y="{height - 20}" font-size="12" font-family="monospace" fill="#FB923C">'
        'github.com/vasabiiagent/last7</text>',
    ])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="{height}" viewBox="0 0 720 {height}" '
            'role="img" aria-labelledby="receipt-title" font-family="system-ui,Segoe UI,sans-serif">'
            f'<title id="receipt-title">LAST7 {title}</title>' + "".join(body) + "</svg>\n")
