"""Static, self-contained local report."""

from html import escape

from . import receipt


def render(data: dict, detailed: bool) -> str:
    operations = data["operations"]
    values = (("Tool operations", operations["tool_calls"]),
              ("Confirmed failures", operations["failed_calls"]),
              ("Suspected repeat patterns", operations["suspected_repeat_patterns"]))
    maximum = max(n for _, n in values)
    chart = ""
    if maximum:
        bars = []
        for i, (label, n) in enumerate(values):
            y = 16 + i * 44
            bars.append(f'<text x="0" y="{y}">{label} ({n})</text>'
                        f'<rect x="0" y="{y + 6}" width="{300 * n / maximum:.1f}" height="12" rx="3"/>')
        chart = ('<figure><figcaption>Observed operations and detector findings</figcaption>'
                 '<svg viewBox="0 0 320 128" role="img" aria-label="Operation counts">'
                 + "".join(bars) + "</svg></figure>")
    sections = []
    for line in receipt.to_markdown(data, detailed, local_report=True).splitlines()[2:]:
        if line.startswith("## "):
            sections.append(f"<h2>{escape(line[3:])}</h2>")
        elif line:
            sections.append(f"<p>{escape(line.strip().removeprefix('- ').replace('**', ''))}</p>")
    return """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>LAST7 Mission Report</title>
<style>
:root { color-scheme: light dark; --surface:#fff; --text:#171717; --accent:#9a3412; --border:#d4d4d4; }
@media (prefers-color-scheme:dark) {
  :root { --surface:#101010; --text:#f5f5f5; --accent:#fb923c; --border:#525252; }
}
body { margin:0; color:var(--text); background:var(--surface); font:1rem/1.6 system-ui,sans-serif; }
main { max-width:50rem; margin:auto; padding:2rem clamp(1rem, 5vw, 3rem); overflow-wrap:anywhere; }
header { border-bottom:1px solid var(--border); }
h1 { margin:.25rem 0; line-height:1.15; }
h2 { margin:1.6rem 0 .4rem; font-size:1.15rem; }
p { margin:.3rem 0; }
strong { color:var(--accent); }
figure { margin:1.5rem 0; padding:1rem; border:1px solid var(--border); border-radius:.6rem; }
svg { display:block; margin-top:.5rem; width:min(100%,36rem); height:auto; font-size:12px; }
svg text { fill:var(--text); } svg rect { fill:var(--accent); }
</style>
<main><header><strong>LAST7</strong><h1>Mission report</h1><p>Make every token count.</p></header>
""" + chart + "\n".join(sections) + "\n</main></html>\n"
