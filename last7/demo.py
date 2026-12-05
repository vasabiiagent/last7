"""Bundled synthetic fixture. Renderers receive in-memory records only."""
import shutil
from pathlib import Path

from . import dashboard, receipt, ui, usage, waste

NOW = 1_800_000_000


def fixture() -> tuple:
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
    data = receipt.summarize(Path(), mission, events, [earlier, sample], NOW, for_html=True)
    data["available_checkpoints"] = 0
    findings = waste.analyze(events)
    live = {"guard": "example configuration", "sample": sample,
            "operations": data["operations"], "repeats": waste.excess_repeats(findings),
            "advisories": 1, "objectives": data["objectives"]["progress"], "checkpoints": 0}
    return data, live, waste.describe(findings[0])


def run(records=None) -> tuple:
    data, live, advisory = fixture() if records is None else records
    heading = "DEMO DATA / "
    frame = dashboard.render(live, NOW, title="Demo live dashboard")
    rows = [f"{label}: {value}" for label, value in receipt.receipt_rows(data)]
    if ui.terminal_enabled():
        width = max(1, shutil.get_terminal_size((80, 24)).columns - 1)
        sections = [ui.paint(heading + "LIVE DASHBOARD", "brand") + "\n" + frame,
                    ui.panel_grid([(heading + "ADVISORY", [advisory])], width),
                    ui.paint(heading + "MISSION REPORT", "brand") + "\n" +
                    dashboard.render_report(data, False),
                    ui.panel_grid([(heading + "INTELLIGENCE RECEIPT", rows)], width)]
    else:
        sections = [heading + "LIVE DASHBOARD\n" + frame,
                    heading + "ADVISORY\n" + advisory,
                    heading + "MISSION REPORT\n" + receipt.to_markdown(
                        data, detailed=True, local_report=True),
                    heading + "INTELLIGENCE RECEIPT\n" + "\n".join(rows)]
    return sections, receipt.to_svg(data, demo=True)
