"""Render aggregate-only benchmark evidence as JSON, Markdown and local HTML."""

import html
import json
from statistics import median

from .measure import METRICS


ARMS = {"A": "Claude Code baseline", "B": "Claude Code + LAST7 Smart Guard"}
LIMITS = (
    "Quality requires the independent acceptance suite to pass. Session and protocol failures "
    "remain visible, even when the candidate passes.",
    "Arm summaries include every available observation, including failed attempts. "
    "Paired deltas use only pairs with two valid completions and two passing candidates.",
    "Each metric shows its own sample size, median, minimum and maximum. Missing values are unknown.",
    "Provider estimates can differ from charges. Cache read and write counts are separate. "
    "Cache warmth can carry across fresh sessions.",
    "AB and BA results show whether both orders contributed verified pairs. An unbalanced "
    "set of verified pairs leaves the pooled comparison inconclusive for order effects.",
    "Provider totals include any advisory context processed by the model. There is no separate "
    "provider token count for that context. Hook time is summed child-process time within the "
    "session, and hook context bytes describe emitted content.",
    "A pilot checks feasibility. These comparisons do not establish a causal or general "
    "efficiency gain or quality equivalence.",
)


def compact_stats(values):
    samples = [value for value in values if value is not None]
    if not samples:
        return {"n": 0, "median": None, "min": None, "max": None}
    return {"n": len(samples), "median": median(samples), "min": min(samples), "max": max(samples)}


def paired_deltas(pairs):
    return {
        key: compact_stats(pair["B"]["metrics"][key] - pair["A"]["metrics"][key] for pair in pairs
                           if all(pair[arm]["metrics"][key] is not None for arm in ARMS))
        for key in METRICS
    }


def summarize(directory):
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    trials = []
    for trial in plan["schedule"]:
        path = directory / trial["id"] / "result.json"
        result = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        trials.append({**trial, "status": result.get("status", "pending"),
                       "started_utc": result.get("started_utc"),
                       "exit_code": result.get("exit_code"),
                       "provider_setup_confirmed": result.get("provider_setup_confirmed"),
                       "guard_setup_confirmed": result.get("guard_setup_confirmed"),
                       "provider_checks": result.get("provider_checks"),
                       "provider_builtin_plugins": result.get("provider_builtin_plugins"),
                       "acceptance": result.get("acceptance", {"status": "unknown"}),
                       "metrics": {key: result.get("metrics", {}).get(key) for key in METRICS}})

    comparisons = {}
    for challenge in plan["challenges"]:
        selected = [trial for trial in trials if trial["challenge"] == challenge]
        by_arm = {}
        pairs = {}
        for trial in selected:
            pairs.setdefault(trial["pair"], {})[trial["arm"]] = trial
        for arm in ARMS:
            group = [trial for trial in selected if trial["arm"] == arm]
            by_arm[arm] = {
                "scheduled": len(group),
                "attempted": sum(trial["status"] != "pending" for trial in group),
                "completed": sum(trial["status"] == "complete" for trial in group),
                "acceptance_passed": sum(trial["acceptance"]["status"] == "passed" for trial in group),
                "acceptance_failed": sum(trial["acceptance"]["status"] in
                                         {"failed", "invalid_deliverable"} for trial in group),
                "quality_verified": sum(verified(trial) for trial in group),
                "metrics": {key: compact_stats(trial["metrics"][key] for trial in group)
                            for key in METRICS},
            }
        matched = [pair for pair in pairs.values()
                   if all(verified(pair[arm]) for arm in ARMS)
                   and pair["A"]["provider_builtin_plugins"] == pair["B"]["provider_builtin_plugins"]]
        orders = {}
        for order in ("AB", "BA"):
            scheduled = [pair for pair in pairs.values() if "".join(pair) == order]
            verified_pairs = [pair for pair in matched if "".join(pair) == order]
            orders[order] = {"scheduled_pairs": len(scheduled), "matched_pass_pairs": len(verified_pairs),
                             "delta_B_minus_A": paired_deltas(verified_pairs)}
        counts = [stats["matched_pass_pairs"] for stats in orders.values()]
        comparisons[challenge] = {
            "arms": by_arm,
            "matched_pass_pairs": len(matched),
            "verified_order_balanced": counts[0] == counts[1] and counts[0] > 0,
            "by_order": orders,
            "delta_B_minus_A": paired_deltas(matched),
        }
    return {
        "protocol": {key: value for key, value in plan.items() if key != "schedule"},
        "arms": ARMS,
        "comparisons": comparisons,
        "trials": trials,
        "limitations": list(LIMITS),
    }


def verified(trial):
    return (trial["status"] == "complete" and trial["acceptance"]["status"] == "passed"
            and trial["provider_setup_confirmed"] is True and trial["guard_setup_confirmed"] is True)


def stats_text(stats):
    if not stats["n"]:
        return "unknown (n=0)"
    return f"{stats['median']:.6g} [{stats['min']:.6g}, {stats['max']:.6g}] (n={stats['n']})"


def table(headers, rows, as_html):
    if as_html:
        def line(tag, row):
            return "<tr>" + "".join(f"<{tag}>{html.escape(str(item))}</{tag}>" for item in row) + "</tr>"

        return ('<div class="table"><table><thead>' + line("th", headers) + "</thead><tbody>"
                + "".join(line("td", row) for row in rows) + "</tbody></table></div>")
    return "\n".join("| " + " | ".join(str(item) for item in row) + " |"
                     for row in (headers, ["---"] * len(headers), *rows))


def render(summary, *, as_html=False):
    sections = []

    def heading(text, level=2):
        sections.append(f"<h{level}>{html.escape(text)}</h{level}>" if as_html else "#" * level + " " + text)

    def paragraph(text):
        sections.append(f"<p>{html.escape(text)}</p>" if as_html else text)

    heading("LAST7 · Economic efficiency benchmark", 1)
    protocol = summary["protocol"]
    if protocol["mode"] == "synthetic":
        paragraph("SYNTHETIC DRY RUN — fixture measurements only. No live Claude sessions or efficiency evidence.")
    elif all(row["status"] == "pending" for row in summary["trials"]):
        paragraph("PREPARED PROTOCOL — no live attempts recorded.")
    else:
        paragraph("LIVE EXPERIMENT — provider estimates and independent acceptance outcomes.")
    paragraph(f"Claude Code {protocol['claude_code_version'] or 'fixture'} · {protocol['model']} · "
              f"{protocol['effort']} effort · {protocol['platform']} · Python {protocol['python']}.")
    paragraph(f"Per-session limits are {protocol['max_turns']} turns, "
              f"${protocol['estimated_budget_usd_per_run']:g} in estimated API-equivalent usage "
              f"and {protocol['timeout_seconds']} seconds.")
    paragraph("Both arms start in fresh workspaces from the same fixture and fixed prompt. "
              "Sessions use the same restricted file tools and limits. "
              "Independent acceptance checks run after each session.")
    for name, result in summary["comparisons"].items():
        heading(name)
        rows = []
        for arm, counts in result["arms"].items():
            rows.append([ARMS[arm], counts["scheduled"], counts["attempted"], counts["completed"],
                         counts["acceptance_passed"], counts["acceptance_failed"],
                         counts["quality_verified"]])
        sections.append(table(["Arm", "Scheduled", "Attempted", "Valid sessions", "Acceptance pass",
                               "Acceptance fail", "Verified pass"], rows, as_html))
        outcome = ("Verified pairs are balanced by order." if result["verified_order_balanced"]
                   else "The comparison is inconclusive for order effects.")
        paragraph(f"{result['matched_pass_pairs']} matched verified pairs. {outcome} "
                  "Cells show median [min, max] and sample size.")
        sections.append(table(["Execution order", "Scheduled pairs", "Verified pairs",
                               "Paired estimated cost B − A (USD)"], [
            [order, counts["scheduled_pairs"], counts["matched_pass_pairs"],
             stats_text(counts["delta_B_minus_A"]["estimated_cost_usd"])]
            for order, counts in result["by_order"].items()
        ], as_html))
        sections.append(table(["Metric", "A · Baseline", "B · Smart Guard", "Paired B − A"], [
            [label, stats_text(result["arms"]["A"]["metrics"][key]),
             stats_text(result["arms"]["B"]["metrics"][key]),
             stats_text(result["delta_B_minus_A"][key])]
            for key, label in METRICS.items()
        ], as_html))
    heading("All scheduled trials")
    sections.append(table(["Trial", "Started (UTC)", "Session", "Acceptance", "Provider checks failed"], [
        [trial["id"], trial["started_utc"] or "—", trial["status"], trial["acceptance"]["status"],
         ", ".join(key for key, passed in (trial["provider_checks"] or {}).items() if not passed) or "—"]
        for trial in summary["trials"]
    ], as_html))
    heading("Interpretation and limitations")
    for limitation in summary["limitations"]:
        paragraph(limitation)
    content = "\n\n".join(sections)
    if not as_html:
        return content + "\n"
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>LAST7 · Economic efficiency benchmark</title>
<style>
:root{color-scheme:dark;--bg:#0e1014;--panel:#171a20;--line:#30353e;--text:#f6f4f1;
--muted:#b3b8c2;--orange:#fb923c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:1rem/1.55 system-ui,sans-serif}
header{border-bottom:1px solid var(--line);background:#13151a;padding:1rem max(1.25rem,calc((100vw - 72rem)/2))}
.mark{display:inline-block;background:var(--orange);color:#1b1009;border-radius:.45rem;
padding:.25rem .4rem;font:800 1rem ui-monospace,monospace}
main{max-width:74.5rem;margin:auto;padding:1.75rem 1.25rem 3rem}
h1{font-size:clamp(1.75rem,4vw,2.7rem);line-height:1.12;margin:0 0 1.1rem}h2{margin:2rem 0 .75rem}
h1+p{background:#251d18;color:#ffc397;border-left:3px solid var(--orange);padding:.75rem 1rem}
p{max-width:80ch;color:var(--muted)}.table{overflow:auto;border:1px solid var(--line);border-radius:.5rem;
margin:1rem 0}table{border-collapse:collapse;width:100%;background:var(--panel);text-align:left}
th,td{padding:.55rem .8rem;border-bottom:1px solid var(--line);white-space:nowrap}th{color:#ffc397}
td{font-variant-numeric:tabular-nums}tr:last-child td{border-bottom:0}
</style></head><body><header><span class="mark">&lt;/7</span> <strong>LAST7</strong></header>
<main>""" + content + "</main></body></html>\n"


def export(directory, output):
    summary = summarize(directory)
    output.mkdir(parents=True, exist_ok=True)
    (output / "efficiency.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                                           encoding="utf-8")
    (output / "efficiency.md").write_text(render(summary), encoding="utf-8")
    (output / "efficiency.html").write_text(render(summary, as_html=True), encoding="utf-8")
