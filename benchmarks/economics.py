"""Aggregate every valid matched pair into one economic evidence report (offline; reads recorded results only).

Inputs: suite directories (result-*.json + plan.json) and evidence files with a "pairs" list.
Output: per-kind sample size, per-pair deltas, mean/range, failed or mismatched sessions, cache effects, limits.
Historical summaries are observational and cannot enter the validated set.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

from . import live

ARMS = {"recovery": ("A1", "A2"), "advisory": ("N", "L")}
LIMITS = ["Few pairs, one model and client version, small synthetic repos: results do not generalize.",
          "Cost is the client-reported API-equivalent estimate, not a bill; cache pricing is folded into it.",
          "Execution order and model nondeterminism add variance; reverse-order pairs reduce but do not remove it.",
          "Pairs with a failed acceptance or protocol mismatch are listed and excluded from deltas."]


def pct(a, b):
    return None if not a or b is None else round((b - a) / a * 100, 2)


def difference(base, opt):
    return None if base is None or opt is None else opt - base


def suite_pair(d: Path):
    plan = json.loads((d / "plan.json").read_text())
    kind = "recovery" if "last7_overhead" in plan else "advisory"
    base, opt = ARMS[kind]
    order = plan.get("order")
    row = {"kind": kind, "id": plan.get("pair_id", d.name), "scenario": plan.get("scenario"),
           "order": ",".join(order) if isinstance(order, list) else None, "valid": False}
    got = {}
    for arm in (base, opt):
        path = d / f"result-{arm}.json"
        if path.exists():
            try:
                got[arm] = json.loads(path.read_text())
                if not isinstance(got[arm], dict):
                    raise ValueError("invalid result object")
            except (OSError, ValueError):
                return {**row, "reason": f"{arm}: unreadable attempt record"}
    if len(got) < 2:
        started = [a for a in (base, opt) if (d / f"attempt-{a}.json").exists() and a not in got]
        reason = "incomplete pair" if not started else "incomplete pair with unfinished attempt: " + ", ".join(started)
        return {**row, "reason": reason}
    b, o = got[base], got[opt]
    row["both_accepted"] = b.get("accepted") is True and o.get("accepted") is True
    statuses = {a: got[a].get("status", "historical") for a in (base, opt)}
    row["attempt_status"] = statuses
    if plan.get("schema") != live.SCHEMA:
        row["reason"] = "historical protocol evidence insufficient for validation"
        row["historical"] = True
    else:
        invalid = [a for a in (base, opt) if not live.validate_attempt(d, plan, a, got[a])]
        if invalid or b.get("attempt_id") == o.get("attempt_id"):
            row["reason"] = "invalid or duplicated attempt: " + ", ".join(invalid or (base, opt))
            return row
        row["valid"] = True

    bt, ot = b.get("tokens") or {}, o.get("tokens") or {}
    row.update(cost_change_pct=pct(b.get("est_cost_usd"), o.get("est_cost_usd")),
               wall_change_pct=pct(b.get("wall_seconds"), o.get("wall_seconds")),
               repeated_ops_delta=difference(b.get("repeated_operations"), o.get("repeated_operations")),
               tool_calls_delta=difference(b.get("tool_calls"), o.get("tool_calls")),
               output_tokens_change_pct=pct(bt.get("output_tokens"), ot.get("output_tokens")),
               cache_read_delta=difference(bt.get("cache_read_input_tokens"), ot.get("cache_read_input_tokens")),
               cache_write_delta=difference(bt.get("cache_creation_input_tokens"), ot.get("cache_creation_input_tokens")))
    if kind == "recovery":
        row["last7_overhead"] = plan["last7_overhead"]
    else:
        row["advisories_in_L"] = o.get("advisories")
    return row


def evidence_pairs(archive):
    out = []
    for r in archive["pairs"]:
        if "base" in r:
            r = {**r, "cost_change_pct": pct(r["base"]["est_cost_usd"], r["last7"]["est_cost_usd"]),
                 "wall_change_pct": pct(r["base"]["wall_seconds"], r["last7"]["wall_seconds"]),
                 "output_tokens_change_pct": pct(r["base"]["output_tokens"], r["last7"]["output_tokens"]),
                 "tool_calls_delta": r["last7"]["tool_calls"] - r["base"]["tool_calls"]}
        elif "repeated_operations_avoided" in r:
            r = {**r, "repeated_ops_delta": -r["repeated_operations_avoided"]}
        out.append({**r, "recorded_valid": r.get("valid"), "valid": False, "historical": True,
                    "reason": r.get("reason", "historical protocol evidence insufficient for validation")})
    return out


def summarize(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {"n": len(vals), "mean": round(statistics.mean(vals), 2), "min": min(vals), "max": max(vals),
            "stdev": round(statistics.stdev(vals), 2) if len(vals) > 1 else None}


def summary(rows, eligible):
    return {
        "pairs_total": len(rows),
        "pairs_valid_accepted": sum(r["valid"] and r.get("both_accepted", False) for r in rows),
        "pairs_in_summary": len(eligible),
        "excluded": [{"id": r["id"], "why": r.get("reason") or "acceptance failed"}
                     for r in rows if r not in eligible],
        **{key: summarize([r.get(key) for r in eligible]) for key in
           ("cost_change_pct", "wall_change_pct", "output_tokens_change_pct",
            "repeated_ops_delta", "cache_read_delta", "cache_write_delta")},
        "improved_cost": sum(1 for r in eligible if (r.get("cost_change_pct") or 0) < 0),
        "worsened_cost": sum(1 for r in eligible if (r.get("cost_change_pct") or 0) > 0),
        "claim": "descriptive only; no general savings claim",
    }


def build(suites, evidence):
    archives = [json.loads(p.read_text()) for p in evidence]
    rows = [r for archive in archives for r in evidence_pairs(archive)] + [suite_pair(d) for d in suites]
    known = set()
    for row in rows:
        key = (row["kind"], row["id"])
        if key in known:
            row.update(valid=False, duplicate=True, reason="duplicate pair identifier")
        known.add(key)
    report = {"pairs": rows, "by_kind": {}, "historical_by_kind": {}, "limits": LIMITS,
              "excluded_other": [r for archive in archives for r in archive.get("excluded_other", [])],
              "isolated_ab_invalid_arms": [r for archive in archives for r in archive.get("isolated_ab_invalid_arms", [])]}
    for kind in ARMS:
        eligible = [r for r in rows if r["kind"] == kind]
        report["by_kind"][kind] = summary(eligible, [r for r in eligible if r["valid"] and r.get("both_accepted")])
        historical = [r for r in eligible if r.get("historical")]
        report["historical_by_kind"][kind] = summary(historical, [
            r for r in historical if r.get("recorded_valid", True) is not False and not r.get("duplicate")
            and r.get("both_accepted") and r.get("cost_change_pct") is not None
        ])
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite", type=Path, action="append", default=[])
    ap.add_argument("--evidence", type=Path, action="append", default=[])
    a = ap.parse_args(argv)
    print(json.dumps(build(a.suite, a.evidence), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
