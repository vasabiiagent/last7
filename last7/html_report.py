"""Static analytical report over locally recorded evidence."""

from html import escape

from . import __version__, receipt, waste

_STYLE = """
:root {
  color-scheme: dark;
  --bg:#0e1014; --panel:#171a20; --line:#30353e; --text:#f6f4f1;
  --muted:#b3b8c2; --orange:#fb923c; --soft:#251d18; --green:#86e5b3;
}
* { box-sizing:border-box; }
html { scroll-padding-top:1rem; }
body {
  margin:0; color:var(--text); background:var(--bg);
  font: .9375rem/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  overflow-wrap:anywhere;
}
.shell { max-width:88rem; margin-inline:auto; padding-inline:clamp(1rem, 3.5vw, 3.5rem); }
.top { background:#13151a; border-bottom:1px solid var(--line); }
.top .shell { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:.75rem 2rem; padding-block:1rem; }
.brand { display:inline-flex; align-items:center; gap:.65rem; font-weight:800; letter-spacing:.09em; }
.mark { padding:.34rem .45rem; border-radius:.45rem; background:var(--orange); color:#1b1009; font:800 1rem ui-monospace,monospace; }
nav { display:flex; flex-wrap:wrap; gap:.45rem 1.35rem; }
a { color:var(--muted); text-decoration:none; }
a:hover, a:focus-visible { color:var(--orange); text-decoration:underline; }
main { padding-block:1.55rem 2.5rem; }
.hero {
  display:flex; align-items:end; justify-content:space-between; flex-wrap:wrap; gap:1rem 2rem;
  padding:clamp(1.1rem, 3vw, 2rem); margin-bottom:1.45rem;
  background:linear-gradient(112deg,#211b19,#171a20 72%); border:1px solid #45372d;
  border-top:2px solid var(--orange); border-radius:.8rem;
}
.hero p { margin:.3rem 0 0; }
.kicker, .card h3 { font-weight:750; font-size:.72rem; text-transform:uppercase; letter-spacing:.1em; }
.kicker { color:var(--orange); }
h1 { margin:.25rem 0 0; font-size:clamp(1.9rem, 4vw, 3.25rem); letter-spacing:-.045em; line-height:1.08; }
h2 { margin:0; font-size:1.13rem; letter-spacing:-.015em; }
h3, p, figure { margin:0; }
.meta, small, .muted, time { color:var(--muted); }
small, .meta { font-size:.79rem; }
.pill { display:inline-block; padding:.15rem .5rem; border:1px solid #5b4332; border-radius:.4rem; color:#ffc397; background:var(--soft); font-size:.72rem; font-weight:700; }
.pill.stale { background:#4d2d18; color:#ffca9d; }
.section-head { display:flex; align-items:baseline; flex-wrap:wrap; gap:.2rem .75rem; margin-bottom:.65rem; }
.metrics, .analysis, .outcomes { display:grid; gap:.8rem; }
.metrics { grid-template-columns:repeat(4,minmax(0,1fr)); }
.analysis { grid-template-columns:minmax(0, 1.45fr) minmax(0, 1fr); margin-top:1rem; }
.outcomes { grid-template-columns:repeat(2,minmax(0,1fr)); margin-top:.8rem; }
.card { min-width:0; padding:1rem; border:1px solid var(--line); border-radius:.7rem; background:var(--panel); }
.card h3 { color:var(--muted); }
.metric-head { display:flex; align-items:start; justify-content:space-between; flex-wrap:wrap; gap:.25rem; }
.value { display:block; font-size:clamp(1.45rem, 2.6vw, 2.2rem); font-weight:760; line-height:1.25; letter-spacing:-.045em; font-variant-numeric:tabular-nums; margin:.4rem 0; }
.value span { font-size:.8rem; color:var(--muted); letter-spacing:0; font-weight:500; }
.bar { display:block; width:100%; height:.45rem; margin:.65rem 0; border-radius:1rem; overflow:hidden; }
.track { fill:#353a43; } .fill { fill:var(--orange); }
.dim-bar .fill { fill:#a68d79; }
.card time { white-space:normal; }
.stats { display:flex; flex-wrap:wrap; gap:.6rem 1.6rem; margin:.8rem 0 1rem; }
.stat b { display:block; font-size:1.4rem; line-height:1.05; font-variant-numeric:tabular-nums; }
.chart { display:grid; grid-template-columns:minmax(4rem, auto) minmax(0,1fr) auto; align-items:center; gap:.25rem .75rem; }
.chart .bar { margin:0; }
.chart figcaption { grid-column:1/-1; margin-bottom:.3rem; }
.chart strong { text-align:right; font-variant-numeric:tabular-nums; }
.advisories { display:grid; gap:.6rem; margin-top:.75rem; }
.advisory { border:1px solid var(--line); border-left:3px solid var(--orange); border-radius:.45rem; padding:.55rem .65rem; background:#1d1c20; }
.advisory p, .outcomes p { margin-top:.3rem; }
.verified { color:var(--green); }
details, .limits { margin-top:.8rem; }
summary { cursor:pointer; font-weight:700; }
details ul, .limits ul { padding-left:1.15rem; margin:.5rem 0 0; }
details li + li, .limits li + li { margin-top:.25rem; }
code { color:#ffc397; font-size:.85em; }
footer { margin-top:1rem; color:var(--muted); font-size:.79rem; }
@media (max-width:64rem) {
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media (max-width:44rem) {
  .analysis, .outcomes { grid-template-columns:1fr; }
  .top .shell { align-items:flex-start; }
}
@media (max-width:31rem) {
  .metrics { grid-template-columns:1fr; }
}
@media print {
  :root { color-scheme:light; --bg:#fff; --panel:#fff; --line:#aaa; --text:#151515; --muted:#404040; --orange:#9a3412; --soft:#fff7ed; --green:#17623d; }
  .top,.advisory,.hero { background:#fff; } .pill,.pill.stale,code { color:#72310d; background:white; }
  .mark { color:white; } .card { break-inside:avoid; }
}
"""


def _time(value: str | None) -> str:
    if not value:
        return "Unavailable"
    safe = escape(value)
    label = escape(value.replace("T", " ").removesuffix("Z") + " UTC")
    return f'<time datetime="{safe}">{label}</time>'


def _bar(percent: float, *, muted: bool = False) -> str:
    value = max(0, min(100, percent))
    css = "bar dim-bar" if muted else "bar"
    return (f'<svg class="{css}" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">'
            '<rect class="track" width="100" height="8"/>'
            f'<rect class="fill" width="{value:.4f}" height="8"/></svg>')


def _metric(label: str, value: str, note: str, *, badge: str = "", stale: bool = False,
            percent: float | None = None) -> str:
    status = (f'<span class="pill{" stale" if stale else ""}">{escape(badge)}</span>' if badge else "")
    return (f'<article class="card"><div class="metric-head"><h3>{escape(label)}</h3>{status}</div>'
            f'<strong class="value">{value}</strong>'
            + (_bar(percent, muted=stale) if percent is not None else "")
            + f'<small>{note}</small></article>')


def _capacity(label: str, window: dict, capture: dict) -> str:
    if not window["available"]:
        return _metric(label, "Unavailable", "No account reading for this period.")
    percent = window["last_pct"]
    stale = capture.get("stale", False)
    return _metric(label, f'{percent:g}% <span>used at capture</span>',
                   f'Recorded {_time(window["last_at"])}',
                   badge="Historical / stale" if stale else "Historical", stale=stale, percent=percent)


def _metrics(data: dict) -> str:
    u = data["usage"]
    capture = data.get("usage_at_capture", {})
    cards = [_capacity(label, u[key], capture.get(key, {}))
             for label, key in (("5-hour capacity", "five_hour"), ("Weekly capacity", "seven_day"))]
    peak = u["context_peak_pct"]
    context = capture.get("context", {})
    age = context.get("stale", False)
    cards.append(_metric("Peak context utilization", f"{peak:g}%" if peak is not None else "Unavailable",
                         f'Recorded {_time(context.get("at"))}' if context else "Peak within the recorded period.",
                         badge="Stale reading" if age else "", stale=age, percent=peak))
    delta, estimate = u["session_cost_usd_observed"], u["latest_session_cost_usd_estimate"]
    old = capture.get("latest", {}).get("stale", False)
    if delta is not None:
        cost = f"${delta:.4f}"
        note = "Change across comparable session readings."
        if estimate is not None:
            note += f" Latest cumulative estimate ${estimate:.4f}"
            note += " (stale reading)." if old else "."
    elif estimate is not None:
        cost = f"${estimate:.4f}"
        note = f'Cumulative at {_time(u["last_reading_at"])}.'
    else:
        cost, note = "Unavailable", "No comparable cost readings or cumulative estimate."
    cards.append(_metric("Estimated session cost", cost, note,
                         badge="Recorded change" if delta is not None else ("Stale reading" if old and estimate is not None else ""),
                         stale=old and delta is None))
    return "".join(cards)


def _operations(ops: dict) -> str:
    total = ops["tool_calls"]
    counts = (("Tool operations", total), ("Confirmed failures", ops["failed_calls"]),
              ("Subagent starts", ops["subagent_starts"]))
    stats = "".join(f'<div class="stat"><b>{n}</b><small>{label}</small></div>' for label, n in counts)
    chart = '<p class="muted">No tool operations recorded.</p>'
    if total:
        labels = {"read": "Reads", "write": "Writes", "exec": "Commands", "search": "Searches", "other": "Other"}
        rows = "".join(f'<span>{labels[kind]}</span>{_bar(100 * n / total)}<strong>{n}</strong>'
                       for kind, n in ops["by_kind"].items())
        chart = ('<figure class="chart"><figcaption class="muted">Operations by type · share of tool operations</figcaption>'
                 + rows + '</figure>')
    return f'<section class="card" id="operations"><h2>Observed activity</h2><div class="stats">{stats}</div>{chart}</section>'


def _advisories(ops: dict, detailed: bool) -> str:
    findings = ops["findings"]
    if findings:
        cards = "".join(
            f'<article class="advisory"><h3>{escape(f["kind"].replace("_", " "))} · {escape(f["level"])}</h3>'
            f'<p>{escape(waste.describe(f))}</p></article>'
            for f in findings[:2 if detailed else 1])
    else:
        cards = '<p class="muted">No patterns detected in the retained records.</p>'
    return (
        '<section class="card" id="advisories"><h2>Detector advisories</h2>'
        f'<p class="muted">{ops["suspected_waste_patterns"]} suspected patterns · '
        f'{ops["confirmed_repeated_failures"]} confirmed repeated failures</p>'
        f'<div class="advisories">{cards}</div></section>'
    )


def _outcomes(data: dict) -> str:
    progress = data["objectives"]["progress"]
    if progress and progress["total"]:
        verified, total = progress["verified"], progress["total"]
        objectives = (f'<strong class="value verified">{verified}/{total} <span>verified</span></strong>'
                      + _bar(100 * verified / total)
                      + f'<p>{progress["automatic"]} automatic · {progress["manual"]} manual · '
                        f'{progress["failed"]} failed · {progress["unverified"]} unverified</p>')
    else:
        reason = "This mission has no objectives." if progress else "No mission is recorded for this report."
        objectives = f'<strong class="value">Unavailable</strong><p class="muted">{reason}</p>'
    count = data.get("available_checkpoints")
    if count is None:
        recovery = "Checkpoint availability couldn't be verified."
    elif count:
        recovery = "Run <code>last7 resume</code> to read the newest checkpoint."
    else:
        recovery = "Run <code>last7 checkpoint</code> to save a local recovery point."
    return (
        f'<section class="card" id="verification"><h2>Mission verification</h2>{objectives}</section>'
        '<section class="card" id="recovery"><h2>Recovery status</h2>'
        f'<strong class="value">{"Unknown" if count is None else count} <span>project checkpoints</span></strong>'
        f'<p>{recovery}</p></section>'
    )


def _technical(data: dict, detailed: bool) -> str:
    u, ops = data["usage"], data["operations"]
    items = [f'{u["readings"]} usage readings · First {_time(u["first_reading_at"])} · Last {_time(u["last_reading_at"])}']
    for label, key in (("5-hour", "five_hour"), ("Weekly", "seven_day")):
        w = u[key]
        if w["available"]:
            reset_at = data.get("usage_at_capture", {}).get(key, {}).get("reset_at")
            change = f'{w["delta_pct"]:+g} percentage points · ' if w["delta_pct"] is not None else ""
            items.append(f'{label} · {w["first_pct"]:g}% to {w["last_pct"]:g}% · {change}{escape(w["note"])}'
                         + (f' · Reset scheduled at capture for {_time(reset_at)}' if reset_at else ""))
    items.append(f'{ops["excess_repeated_executions"]} extra repeated executions estimated by the detector.')
    if u["session_cost_note"]:
        items.append(escape(u["session_cost_note"]))
    if data["tests"]:
        t = data["tests"]
        items.append(f'Test objectives · {t["run"]} run · {t["passed"]} passed · {t["failed"]} failed · {t["not_run"]} not run')
    if detailed:
        items.extend(escape(f'Objective #{o["n"]} · {o["type"]} · {o["status"]} ({o["evidence"]})'
                            + (f' · {o["detail"]}' if o["detail"] else ""))
                     for o in data["objectives"]["items"])
        items.extend(escape(f'Detector · {f["kind"].replace("_", " ")} · {f["level"]} · {f["count"]} observations')
                     for f in ops["findings"])
        items.extend(f'Checkpoint · {escape(str(c))}' for c in data["checkpoints"])
    return '<details class="card" id="details"><summary>Technical details</summary><ul><li>' + '</li><li>'.join(items) + '</li></ul></details>'


def render(data: dict, detailed: bool, *, demo: bool = False) -> str:
    name = data["title"] or "All recorded events"
    scope = "DEMO DATA / SYNTHETIC FIXTURE" if demo else "LOCAL EVIDENCE"
    if data["status"]:
        scope += f' / {data["status"].upper()} MISSION'
    started_at = data["started_at"]
    duration = data["duration_s"]
    period = (f'Observed from {_time(started_at)} · {receipt._fmt_dur(duration)}'
              if started_at and (duration or data["scope"] == "mission") else "Observed duration unavailable")
    limits = "".join(f'<li>{escape(text)}</li>' for text in data["limitations"])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>LAST7 Mission Report</title>
<style>{_STYLE}</style>
</head>
<body>
<header class="top"><div class="shell">
<div class="brand"><span class="mark" aria-hidden="true">/7</span> LAST7</div>
<nav aria-label="Report sections"><a href="#usage">Usage</a><a href="#operations">Activity</a><a href="#advisories">Advisories</a><a href="#verification">Verification</a><a href="#recovery">Recovery</a><a href="#details">Details</a></nav>
</div></header>
<main class="shell">
<header class="hero"><div><p class="kicker">{escape(scope)}</p><h1>{escape(name)}</h1>
<p class="muted">Mission intelligence report</p></div>
<div class="meta"><div>Generated {_time(data["generated_at"])}</div><div>{period}</div></div></header>
<section id="usage"><div class="section-head"><h2>Recorded usage</h2>
<p class="muted">Account quotas are historical snapshots. Staleness is assessed at report generation.</p></div>
<div class="metrics">{_metrics(data)}</div></section>
<div class="analysis">{_operations(data["operations"])}{_advisories(data["operations"], detailed)}</div>
<div class="outcomes">{_outcomes(data)}</div>
{_technical(data, detailed)}
<section class="card limits"><h2>Measurement limitations</h2><ul class="muted">{limits}</ul></section>
<footer>LAST7 v{__version__} · Make every token count.</footer>
</main></body></html>
"""
