"""Read-only dashboard over locally retained measurements."""
import time

from . import checkpoint, guard, mission, store, ui, usage, waste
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
            "advisories": advisories, "objectives": mission.progress(active) if active else None,
            "checkpoints": checkpoint_count}


def lines(data: dict, now: float | None = None, *, plain: bool = False) -> list:
    now = time.time() if now is None else now
    sample = data["sample"] or {}
    model = clean(sample.get("model") or "", 40)
    out = [f"LAST7 v{ui.__version__}", f"Guard (on disk): {data['guard']}",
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
