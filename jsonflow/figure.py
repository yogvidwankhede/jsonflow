"""Strict accuracy by arm, one panel per model, drawn from summary.json as a static SVG."""
from . import arms, tasks

FREE, SCHEMA = "#eb6834", "#2a78d6"  # reply constrained by a schema, or not
ORDER = ("free", "schema", "schema_flipped", "free_field", "schema_field", "free_cot",
         "reason_then_format", "pipeline_free", "pipeline_schema")
LABEL, BAR, GAP, ROW, PANEL = 150, 270, 60, 20, 480


def constrained(arm):
    if arm.startswith("pipeline_"):
        return arm == "pipeline_schema"
    return arms.request(arm, tasks.TASKS["refund"], {}, "")[1] is not None


def text(x, y, body, anchor="start", size=12, fill="#333", weight="normal"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}">{body}</text>')


def svg(summary):
    models = summary["models"]
    seen = dict.fromkeys(a for m in models.values() for a in m["arms"])
    shown = sorted(seen, key=lambda a: ORDER.index(a) if a in ORDER else len(ORDER))
    height = 30 + len(shown) * ROW + 18
    rows = (len(models) + 1) // 2
    width, total = 2 * PANEL, 40 + rows * height
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {total}" width="{width}" height="{total}" '
           f'font-family="system-ui, sans-serif">',
           f'<rect width="{width}" height="{total}" fill="#ffffff"/>',
           text(16, 24, "Strict correct (%) by arm", size=15, weight="bold")]
    for x, colour, label in ((520, SCHEMA, "schema enforced"), (680, FREE, "no schema")):
        out += [f'<rect x="{x}" y="14" width="12" height="12" rx="2" fill="{colour}"/>', text(x + 18, 24, label)]
    for i, (name, model) in enumerate(models.items()):
        left, top = (i % 2) * PANEL, 40 + (i // 2) * height
        out.append(text(left + 16, top + 18, f"{name} (n = {model['n']})", weight="bold"))
        for j, arm in enumerate(a for a in shown if a in model["arms"]):
            y, rate = top + 30 + j * ROW, model["arms"][arm]["strict"]
            colour = SCHEMA if constrained(arm) else FREE
            out += [text(left + LABEL, y + 11, arm, "end"),
                    f'<rect class="bar" x="{left + LABEL + 8}" y="{y}" width="{BAR * rate:.1f}" height="14" '
                    f'rx="2" fill="{colour}"/>',
                    text(f"{left + LABEL + 14 + BAR * rate:.1f}", y + 11, f"{100 * rate:.0f}")]
    return "\n".join(out + ["</svg>"]) + "\n"
