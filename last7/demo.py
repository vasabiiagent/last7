"""Bundled synthetic fixture. Renderers receive in-memory records only."""
from pathlib import Path

from . import dashboard, receipt, usage, waste

NOW = 1_800_000_000


def run() -> tuple:
    sample = usage.parse_statusline(
        {"session_id": "demo", "model": {"display_name": "Example model"},
         "rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": NOW + 7200},
                         "seven_day": {"used_percentage": 18, "resets_at": NOW + 259200}},
         "context_window": {"used_percentage": 32}, "cost": {"total_cost_usd": 0.21, "total_duration_ms": 600000}}, NOW)
    events = [{"ev": "tool", "sid": sample["sid"], "scope": "", "kind": "read",
               "tool": "Read", "fp": "demo", "tgt": "demo", "ver": "1", "t": NOW - 400 + i * 15}
              for i in range(5)]
    events.append({"ev": "fail", "sid": sample["sid"], "scope": "", "kind": "exec",
                   "tool": "Bash", "fp": "demo-fail", "t": NOW - 200})
    mission = {"title": "Synthetic mission", "started_t": NOW - 600, "finished_t": NOW,
               "started_at": receipt._iso(NOW - 600), "finished_at": receipt._iso(NOW),
               "objectives": [{"id": 1, "type": "manual",
                               "result": {"status": "verified", "evidence": "manual"}},
                              {"id": 2, "type": "file",
                               "result": {"status": "unverified", "evidence": "none"}}]}
    earlier = {**sample, "t": NOW - 500, "cost_usd": 0.03}
    data = receipt.summarize(Path(), mission, events, [earlier, sample], NOW)
    findings = waste.analyze(events)
    frame = dashboard.lines(
        {"guard": "example configuration", "sample": sample,
         "operations": data["operations"], "repeats": waste.excess_repeats(findings),
         "advisories": 1, "objectives": data["objectives"]["progress"], "checkpoints": 0},
        NOW, plain=True)
    sections = ["DEMO DATA / LIVE DASHBOARD\n" + "\n".join(frame),
                "DEMO DATA / ADVISORY\n" + waste.describe(findings[0]),
                "DEMO DATA / MISSION REPORT\n" + receipt.to_markdown(data, detailed=True, local_report=True),
                "DEMO DATA / INTELLIGENCE RECEIPT\n" + "\n".join(
                    f"{label}: {value}" for label, value in receipt.receipt_rows(data))]
    return sections, receipt.to_svg(data, demo=True)
