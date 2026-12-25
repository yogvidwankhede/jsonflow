"""Post hoc: why the pilot's drop did not reappear. Exploratory, not part of the analysis plan.

The pilot's 120 refund items are asked again, free and with the schema, in the pilot's prompt
wording and in this run's wording, on the server settings of this run. The replies to the pilot's
wording put `eligible` first while its schema forces `refund_total` first, so one more arm
forces the reverse order.

    python -m jsonflow.pilot_check configs/v2.json
"""
import argparse
import json
import random
from pathlib import Path

from . import arms, config, reproduce, stats, tasks
from .client import client
from .experiment import scored

MODEL = "Qwen3-0.6B"  # the pilot's model
REFUND = tasks.TASKS["refund"]
PILOT_PROMPT = """Policy: an order is eligible for a refund only if it was delivered 30 days ago or less.
If eligible, refund_total is units times unit_price, otherwise 0.
Facts: {facts}
Reply with JSON only, with the keys refund_total and eligible."""
COMPARISONS = {"pilot wording: schema - free": ("pilot_free", "pilot_schema"),
               "pilot wording: flipped schema - schema": ("pilot_schema", "pilot_flipped"),
               "v2 wording: schema - free": ("v2_free", "v2_schema"),
               "free: pilot wording - v2 wording": ("v2_free", "pilot_free")}


def items():
    """The pilot's items: one generator seeded with 11, drawn in the same order."""
    r = random.Random(11)
    out = []
    for i in range(120):
        ticket, facts, answer = tasks.draw_refund(r)
        out.append({"id": i, "ticket": ticket, "facts": facts, "answer": answer})
    return out


def requests(facts):
    pilot = PILOT_PROMPT.format(facts=json.dumps(facts))
    return {"pilot_free": (pilot, None), "pilot_schema": (pilot, REFUND.answer_schema),
            "pilot_flipped": (pilot, arms.schema_flipped(REFUND, "", None)[1]),
            "v2_free": arms.request("free", REFUND, facts), "v2_schema": arms.request("schema", REFUND, facts)}


def summarize(rows):
    columns = {name: [r["arms"][name]["strict"] for r in rows] for name in rows[0]["arms"]}
    return {"n": len(rows), "strict": {name: sum(c) / len(c) for name, c in columns.items()},
            "comparisons": {label: stats.compare(columns[a], columns[b]) for label, (a, b) in COMPARISONS.items()}}


def run(url, settings):
    generate = client(url, settings["max_tokens"])
    rows = [{"id": item["id"], "arms": {name: scored(generate(*request), REFUND, item["answer"])
                                        for name, request in requests(item["facts"]).items()}}
            for item in items()]
    out = Path(settings["out"]) / "pilot_check"
    out.mkdir(parents=True, exist_ok=True)
    (out / "replies.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "summary.json").write_text(json.dumps(summarize(rows), indent=1) + "\n")
    print(json.dumps(summarize(rows), indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("config")
    p.add_argument("--port", type=int, default=30517)
    a = p.parse_args()
    settings = config.load(a.config)
    model = next(m for m in settings["models"] if m["name"] == MODEL)
    with reproduce.served(settings, model, a.port) as url:
        run(url, settings)


if __name__ == "__main__":
    main()
