"""Read-only dashboard over locally retained measurements."""
import shutil
import time

from . import checkpoint, guard, mission, receipt, store, ui, usage, waste
from .handoff import clean
from .receipt import _iso


def collect(root) -> dict:
    sample = usage.latest(root)
    events = store.all_events(root)
    sessions = {}
    for event in events:
        sessions.setdefault(event["sid"], []).append(event)
    findings = [finding for records in sessions.values() for finding in waste.analyze(records)]
    state = store.runtime_dir(root, "state")
    advisories = 0
    if state.is_dir():
        for path in state.glob("*.json"):
            seen = store.read_json(path, {}).get("alerted")
            if isinstance(seen, dict):
                advisories += len(seen)
    active = mission.active(root) or mission.latest_finished(root)
    try:
        checkpoints, _ = checkpoint.list_all(root)
        checkpoint_count = len(checkpoints)
    except checkpoint.CheckpointError:
        checkpoint_count = None
    return {"guard": guard.configuration(root)["state"], "sample": sample,
            "operations": waste.totals(events), "repeats": waste.excess_repeats(findings),
            "advisories": advisories, "intervention": guard.intervention_summary(root),
            "objectives": mission.progress(active) if active else None,
            "checkpoints": checkpoint_count}


def _intervention_line(data: dict) -> str:
    i = data.get("intervention") or {"mode": "advisory", "loops": 0,
                                     "evidence": {"observed": {"denied": 0}}}
    return (f"Intervention: {'ACTIVE' if i['mode'] == 'active' else 'advisory'} / "
            f"loops {i['loops']} / denied {i['evidence']['observed']['denied']}")


def lines(data: dict, now: float | None = None, *, plain: bool = False) -> list:
    now = time.time() if now is None else now
    sample = data["sample"] or {}
    model = clean(sample.get("model") or "", 40)
    out = [f"LAST7 v{ui.__version__}", f"Guard (on disk): {data['guard']}",
           _intervention_line(data),
           "Agent/provider: " + ("Claude Code / " + (model or "model unknown") if sample else
                                  "unknown (no statusline reading)")]
    for label, key in (("5-hour quota", "five_hour"), ("Weekly quota", "seven_day")):
        window = sample.get(key) or {}
        state = usage.window_state(window, sample.get("t", 0), now)
        value = window.get("used_pct")
        reading = ("unknown" if value is None else
                   f"{value:g}% used / {max(0, 100 - value):g}% remaining"
                   + (" [stale]" if state == "stale" else " [measured]"))
        if value is not None and state == "fresh" and not plain:
            reading = ui.meter(value) + " " + reading
        out.append(f"{label} (account): {reading}")
        if window.get("resets_at") is not None:
            try:
                out.append(f"  Resets: {_iso(window['resets_at'])}")
            except (ValueError, OverflowError, OSError):
                pass
    age = now - sample.get("t", now)
    stale = " / stale" if age > usage.STALE_AFTER_S else ""
    context = sample.get("context_pct")
    cost = sample.get("cost_usd")
    out += [
        "Context utilization: " + ("unknown" if context is None else f"{context:g}% [measured{stale}]"),
        "Session cost: " + ("unknown" if cost is None else f"${cost:.4f} [estimated{stale}]"),
    ]
    ops = data["operations"]
    out += [f"Observed tool operations: {ops['tool_calls']}",
            f"Repeated operations (detector): {data['repeats']}",
            f"Failed operations (confirmed): {ops['failed_calls']}",
            f"Advisory events (retained): {data['advisories']}"]
    objectives = data["objectives"]
    progress = "not measured"
    if objectives and objectives["total"]:
        progress = f"{objectives['verified']}/{objectives['total']}"
        if not plain:
            progress = ui.meter(100 * objectives["verified"] / objectives["total"]) + " " + progress
    out += [f"Verified mission objectives: {progress}",
            "Checkpoints: " + ("unknown" if data["checkpoints"] is None else str(data["checkpoints"]))]
    if not ops["tool_calls"]:
        out.append("No tool operations recorded; coverage is unknown.")
    return out


def render(data: dict, now: float | None = None, *, plain: bool = False, stream=None,
           size=None, title: str = "Live dashboard") -> str:
    if plain or not ui.terminal_enabled(stream):
        return "\n".join(lines(data, now, plain=True))
    now = time.time() if now is None else now
    columns, height = size or shutil.get_terminal_size((80, 24))
    width = max(1, columns - 1)
    sample = data["sample"] or {}
    timestamp = sample.get("t", now)
    old = now - timestamp > usage.STALE_AFTER_S
    capacity = []
    for label, key in (("5-hour", "five_hour"), ("Weekly", "seven_day")):
        window = sample.get(key) or {}
        state = usage.window_state(window, timestamp, now)
        if state == "absent":
            capacity.append(f"{label}  No reading")
            continue
        value = window["used_pct"]
        if state == "stale":
            capacity.append(f"{label}  {value:g}% at capture [STALE]")
        else:
            capacity.append(f"{label}  {ui.meter(value)} {value:g}% used")
        if window.get("resets_at") is not None:
            try:
                capacity.append(f"  {'Reset at capture' if state == 'stale' else 'Reset'} {_iso(window['resets_at'])}")
            except (ValueError, OverflowError, OSError):
                pass
    context = sample.get("context_pct")
    cost = sample.get("cost_usd")
    stale = " [STALE]" if old else ""
    model = clean(sample.get("model") or "model unknown", 40).encode("ascii", "replace").decode()
    session = [
        ("Claude Code / " + model) if sample else "Waiting for a statusline reading",
        "Context  " + ("Unknown" if context is None else f"{context:g}%{stale}"),
        "Cost estimate  " + ("Unknown" if cost is None else f"${cost:.4f}{stale}"),
    ]
    ops = data["operations"]
    objectives = data["objectives"]
    progress = "Not measured"
    if objectives and objectives["total"]:
        verified, total = objectives["verified"], objectives["total"]
        progress = f"{ui.meter(100 * verified / total)} {verified}/{total}"
    checkpoints = data["checkpoints"]
    panels = [
        ("Account capacity", capacity + (["Read " + _iso(timestamp)] if sample else [])),
        ("Session", session),
        ("Observed activity", [
            f"Tool operations  {ops['tool_calls']} / Failed  {ops['failed_calls']}"
            if ops["tool_calls"] else "No operations recorded",
            f"Guard (on disk)  {data['guard']}",
            _intervention_line(data),
        ]),
        ("Advisories & recovery", [
            f"Advisories  {data['advisories']} / Extra repeats*  {data['repeats']}",
            f"Objectives  {progress}",
            f"Checkpoints  {'Unknown' if checkpoints is None else checkpoints}",
        ]),
    ]
    header = ui.heading(title, width, stream)
    footer = ui.wrap(["* Detector estimate   |   last7 report"], width)
    grid = ui.panel_grid(panels, width, stream)
    frame = "\n\n".join([header, grid, footer])
    if frame.count("\n") + 1 >= height:
        grid = ui.panel_grid(panels, width, stream, compact=True)
        frame = "\n".join([header, grid, footer])
    return frame


def render_report(data: dict, detailed: bool, stream=None, size=None,
                  title: str = "Mission report") -> str:
    columns, _ = size or shutil.get_terminal_size((80, 24))
    width = max(1, columns - 1)
    ops, usage_data = data["operations"], data["usage"]
    progress = data["objectives"]["progress"]
    capacity = []
    for label, key in (("5-hour", "five_hour"), ("Weekly", "seven_day")):
        window = usage_data[key]
        capacity.append(f"{label}  {ui.meter(window['last_pct'])} {window['last_pct']:g}% at capture"
                        if window["available"] else f"{label}  No reading")
    peak = usage_data["context_peak_pct"]
    cost = usage_data["session_cost_usd_observed"]
    if cost is not None:
        cost_line = f"Estimated cost change  ${cost:.4f}"
    else:
        estimate = usage_data["latest_session_cost_usd_estimate"]
        cost_line = f"Latest session estimate  ${estimate:.4f}" if estimate is not None else "Estimated cost  Unknown"
    count = data.get("available_checkpoints")
    panels = [
        ("Observed activity", [f"Tool operations  {ops['tool_calls']}",
                               f"Confirmed failures  {ops['failed_calls']}",
                               f"Subagent starts  {ops['subagent_starts']}"]),
        ("Recorded usage", capacity + [
            f"Peak context  {'Unknown' if peak is None else f'{peak:g}%'}", cost_line]),
        ("Advisories", [f"Suspected patterns  {ops['suspected_waste_patterns']}",
                        f"Confirmed repeated failures  {ops['confirmed_repeated_failures']}",
                        f"Extra repeats (detector)  {ops['excess_repeated_executions']}"]),
        ("Verification & recovery", [
            f"{progress['verified']}/{progress['total']} objectives verified"
            if progress and progress["total"] else "Objective progress not measured",
            f"Project checkpoints  {'Unknown' if count is None else count}",
        ]),
    ]
    name = (data["title"] or "All recorded events").encode("ascii", "replace").decode()
    scope = name + (f" [{data['status']}]" if data["status"] else "")
    parts = [ui.heading(title, width, stream),
             ui.wrap([scope, f"Generated {data['generated_at']}"], width),
             ui.panel_grid(panels, width, stream, compact=width < 60)]
    if detailed:
        out = ["Operation counts  " + " / ".join(
            f"{kind} {n}" for kind, n in ops["by_kind"].items())]
        if usage_data["last_reading_at"]:
            out.append("Latest usage capture  " + usage_data["last_reading_at"])
        if data["started_at"]:
            out.append("Observed duration  " + receipt._fmt_dur(data["duration_s"]))
        out.extend(f"Objective #{item['n']}  {item['type']} / {item['status']} ({item['evidence']})"
                   for item in data["objectives"]["items"])
        parts.append(ui.panel_grid([("Evidence", out)], width, stream, compact=True))
    parts.append(ui.wrap(["Quota is historical and account-wide. Tokens saved are not measured.",
                          "Export with last7 report --format markdown or last7 report --html --output report.html"],
                         width))
    return "\n\n".join(parts)
