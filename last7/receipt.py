"""Intelligence Receipt: measured facts about a mission, with limitations.

Only observed values are reported. Absent data is stated as absent. Receipts
never include repository paths, file names, commands, objective text,
session identifiers or raw usage history, and are only ever written when the
user passes an explicit output path.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from . import __version__, mission as mission_mod, store, usage, waste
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


def collect(root: Path, m: Optional[dict], now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    start = m["started_t"] if m else 0
    end = m.get("finished_t", now) if m else now
    events = [e for e in store.all_events(root) if start <= e["t"] <= end]
    by_sid = {}
    for e in events:
        by_sid.setdefault(e["sid"], []).append(e)
    findings = [f for evs in by_sid.values() for f in waste.analyze(evs)]
    tot = waste.totals(events)

    readings = [s for s in usage.samples(root) if start <= s["t"] <= end]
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

    return {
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
                       "confirmed_repeated_failures": sum(1 for f in findings if f["level"] == "confirmed"),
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


def to_markdown(d: dict, detailed: bool = False) -> str:
    u, o = d["usage"], d["operations"]
    prog = d["objectives"]["progress"]
    L = [f"# LAST7 Intelligence Receipt{' (local report)' if detailed else ''}", ""]
    L.append(f"**Mission:** {d['title'] or 'none (all recorded events)'}"
             + (f" [{d['status']}]" if d["status"] else ""))
    L.append(f"**Duration:** {_fmt_dur(d['duration_s'])} | **Generated:** {d['generated_at']} | LAST7 v{__version__}")
    L += ["", "## Verified objectives"]
    if prog is None:
        L.append("- No mission: nothing verified.")
    elif not prog["total"]:
        L.append("- No objectives defined: progress not calculable.")
    else:
        L.append(f"- **{prog['verified']}/{prog['total']} verified** ({prog['automatic']} automatic evidence, "
                 f"{prog['manual']} manual confirmation); {prog['failed']} failed, {prog['unverified']} unverified")
        for it in d["objectives"]["items"]:
            L.append(f"  - #{it['n']} {it['type']}: {it['status']} ({it['evidence']})"
                     + (f" - {it['detail']}" if detailed and it["detail"] else ""))
    if d["tests"] and (d["tests"]["run"] or d["tests"]["not_run"]):
        t = d["tests"]
        L.append(f"- Test evidence: {t['run']} run ({t['passed']} passed, {t['failed']} failed), {t['not_run']} not run")
    L += ["", "## Observed usage"]
    if not u["readings"]:
        L.append("- No usage readings.")
    else:
        L.append(f"- {u['readings']} reading(s), {u['first_reading_at']} to {u['last_reading_at']}")
        L += [_pct_line("5-hour window", u["five_hour"]), _pct_line("7-day window", u["seven_day"])]
        if u["context_peak_pct"] is not None:
            L.append(f"- Peak context utilization: {u['context_peak_pct']:.0f}%")
        if u["session_cost_usd_observed"] is not None:
            L.append(f"- Session cost change (client-side estimate, not a bill): ~${u['session_cost_usd_observed']:.2f}")
    L += ["", "## Operations (from hooks)",
          f"- Tool calls: {o['tool_calls']} | failed (confirmed): {o['failed_calls']} | subagent starts: {o['subagent_starts']}",
          f"- Confirmed repeated failures: {o['confirmed_repeated_failures']} | "
          f"suspected waste patterns: {o['suspected_waste_patterns']} "
          f"(~{o['excess_repeated_executions']} extra repeated executions)"]
    if detailed:
        for f in o["findings"]:
            L.append(f"  - {f['level']}: {f['kind']} x{f['count']}")
    L += ["", "## Recovery"]
    L += [f"- Checkpoint: {c}" for c in d["checkpoints"]] or ["- No checkpoints created during this mission."]
    L += [f"- {r}" for r in d["recovery"]]
    L += ["", "## Measurement limitations"] + [f"- {x}" for x in d["limitations"]]
    return "\n".join(L) + "\n"


def to_json(d: dict) -> str:
    return json.dumps(d, indent=2, ensure_ascii=False) + "\n"


def to_svg(d: dict) -> str:
    """Self-contained SVG: static text only, every value escaped, no scripts or external refs."""
    prog = d["objectives"]["progress"]
    u, o = d["usage"], d["operations"]
    def pct(w):
        return "n/a" if not w["available"] else f"{w['first_pct']:.0f}% to {w['last_pct']:.0f}%"
    rows = [
        ("Mission", d["title"] or "none"),
        ("Duration", _fmt_dur(d["duration_s"])),
        ("Objectives verified", "n/a" if not prog or not prog["total"]
         else f"{prog['verified']}/{prog['total']} ({prog['automatic']} auto, {prog['manual']} manual)"),
        ("5h window (account-wide)", pct(u["five_hour"])),
        ("7d window (account-wide)", pct(u["seven_day"])),
        ("Failed calls (confirmed)", str(o["failed_calls"])),
        ("Suspected waste patterns", str(o["suspected_waste_patterns"])),
        ("Tokens saved", "not measured (no baseline)"),
    ]
    def t(x, **attrs):
        return escape(sanitize(str(x)), {'"': "&quot;"})
    body = [f'<text x="24" y="40" font-size="20" font-weight="700" fill="#111">LAST7 Intelligence Receipt</text>',
            f'<text x="24" y="60" font-size="11" fill="#555">{t("Measured, not estimated. v" + __version__ + " | " + d["generated_at"])}</text>']
    y = 96
    for k, v in rows:
        body.append(f'<text x="24" y="{y}" font-size="13" fill="#555">{t(k)}</text>')
        body.append(f'<text x="250" y="{y}" font-size="13" fill="#111">{t(v[:60])}</text>')
        y += 26
    body.append(f'<text x="24" y="{y + 8}" font-size="10" fill="#777">{t("Percentages are account-wide and not attributed to one mission.")}</text>')
    h = y + 28
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="560" height="{h}" viewBox="0 0 560 {h}" '
            'role="img" aria-label="LAST7 Intelligence Receipt" font-family="Menlo, Consolas, monospace">'
            '<title>LAST7 Intelligence Receipt</title>'
            f'<rect width="560" height="{h}" rx="10" fill="#fafafa" stroke="#ccc"/>'
            + "".join(body) + "</svg>\n")
