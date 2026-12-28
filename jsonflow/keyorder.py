"""Does the order of keys in a schema change accuracy? Plan: docs/preregistration_key_order.md.

    python -m jsonflow.keyorder run configs/key_order.json [--models NAME ...]
    python -m jsonflow.keyorder analyze results/key_order

Rerunning continues where an interrupted run stopped.
"""
import argparse
import json
import random
from pathlib import Path

from . import arms, reproduce, tasks
from .client import client
from .experiment import read_rows, scored
from .validate import last_json

DECISION = {"refund": "eligible", "credit": "eligible", "warranty": "covered", "priority": "priority"}
WORDINGS = ("comma", "and")
ORDERS = ("dependent_first", "decision_first")  # the order in which the prompt names the keys
MODES = ("free", "decision_first", "dependent_first")
DISCOVERY = "Qwen3-0.6B"


def cells():
    return [f"{w}/{o}/{m}" for w in WORDINGS for o in ORDERS for m in MODES]


def names(task, order):
    decision = DECISION[task.name]
    dependent = next(k for k in task.answer_schema["properties"] if k != decision)
    return [decision, dependent] if order == "decision_first" else [dependent, decision]


def request(task, facts, wording, order, mode):
    """(prompt, schema or None). The prompt does not depend on the output mode."""
    asked = names(task, order)
    if wording == "comma":
        prompt = (f"Policy: {task.policy}\nFacts: {json.dumps(facts)}\n"
                  f"Reply with JSON only, with the keys {', '.join(asked)}.")
    else:
        policy = (task.policy[0].lower() + task.policy[1:]).replace(". ", ".\n")
        prompt = (f"Policy: {policy}\nFacts: {json.dumps(facts)}\n"
                  f"Reply with JSON only, with the keys {' and '.join(asked)}.")
    schema = None if mode == "free" else arms.reorder(task.answer_schema, names(task, mode))
    return prompt, schema


def run_item(generate, task, item):
    replies = {}
    for wording in WORDINGS:
        for order in ORDERS:
            for mode in MODES:
                reply = generate(*request(task, item["facts"], wording, order, mode))
                replies[f"{wording}/{order}/{mode}"] = scored(reply, task, item["answer"])
    return {"id": item["id"], "replies": replies}


def run_model(url, settings, model):
    directory = Path(settings["out"]) / model["name"]
    directory.mkdir(parents=True, exist_ok=True)
    meta_path = directory / "meta.json"
    asked = {key: settings[key] for key in ("n", "seed", "max_tokens", "server_args")}
    asked["model"] = model
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {**asked, "tasks": {}}
    if any(meta[key] != value for key, value in asked.items()):
        raise ValueError(f"{directory} holds a run with different settings; use a new out directory")
    generate = client(url, settings["max_tokens"])
    for name, task in tasks.TASKS.items():
        path = directory / f"{name}.jsonl"
        items = task.generate(settings["n"], settings["seed"])
        rows = read_rows(path)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with open(path, "a") as out:
            for item in items[len(rows):]:
                out.write(json.dumps(run_item(generate, task, item)) + "\n")
                out.flush()
        cell = "comma/dependent_first/dependent_first"
        rows = read_rows(path)
        same = sum(generate(*request(task, item["facts"], *cell.split("/")))["text"] == row["replies"][cell]["text"]
                   for row, item in zip(rows[:20], items))
        meta["tasks"][name] = {"repeat_check": {"identical": same, "of": min(20, len(rows))}}
        meta_path.write_text(json.dumps(meta, indent=1) + "\n")
        print(model["name"], name, meta["tasks"][name], flush=True)


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def effect(row, key="strict"):
    """Mean score with the decision key forced first, minus with the dependent key forced first."""
    return mean(row["replies"][f"{w}/{o}/decision_first"][key] - row["replies"][f"{w}/{o}/dependent_first"][key]
                for w in WORDINGS for o in ORDERS)


def first_key(text, task_name):
    value = last_json(text)
    if not isinstance(value, dict):
        return None
    keys = tasks.TASKS[task_name].answer_schema["properties"]
    return next((k for k in value if k in keys), None)


def sign_flip(values, draws=100000, seed=0):
    """Two-sided p that effects are symmetric around zero.

    Items with the same magnitude are flipped together: their signed sum is magnitude x (2H - count),
    H being the number of heads in `count` coin tosses.
    """
    counts = {}
    for v in values:
        if abs(v) > 1e-12:
            counts[round(abs(v), 9)] = counts.get(round(abs(v), 9), 0) + 1
    if not counts:
        return 1.0
    observed, r, extreme = abs(sum(values)), random.Random(seed), 0
    for _ in range(draws):
        total = sum(size * (2 * r.getrandbits(n).bit_count() - n) for size, n in counts.items())
        extreme += abs(total) >= observed - 1e-9
    return (extreme + 1) / (draws + 1)


def estimate(values, resamples=10000, seed=0):
    r = random.Random(seed)
    means = sorted(mean(r.choices(values, k=len(values))) for _ in range(resamples))
    return {"difference": mean(values), "n": len(values), "p": sign_flip(values),
            "ci": [means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]]}


def positive(test):
    return test["difference"] > 0 and test["p_holm"] < 0.05


def generalises(k1):
    others = [positive(test) for model, test in k1.items() if model != DISCOVERY]
    if sum(others) >= 3:
        return "generalises"
    return "replicates in some models, short of the rule" if any(others) else "does not replicate"


def summarize(root):
    loaded = {}
    for directory in sorted(Path(root).iterdir()):
        if (directory / "meta.json").exists():
            meta = json.loads((directory / "meta.json").read_text())
            loaded[directory.name] = (meta, {t: read_rows(directory / f"{t}.jsonl") for t in tasks.TASKS
                                             if t in meta["tasks"]})
    models = {}
    for model, (meta, by_task) in loaded.items():
        rows = [(task, row) for task, group in by_task.items() for row in group]

        def rate(mode, key="strict", where=lambda task, w, o: True):
            return mean(row["replies"][f"{w}/{o}/{mode}"][key] for task, row in rows
                        for w in WORDINGS for o in ORDERS if where(task, w, o))

        free = [(task, o, first_key(row["replies"][f"{w}/{o}/free"]["text"], task))
                for task, row in rows for w in WORDINGS for o in ORDERS]
        models[model] = {
            "k1": estimate([effect(row) for _, row in rows]),
            "strict": {mode: rate(mode) for mode in MODES},
            "lenient": {mode: rate(mode, "lenient") for mode in MODES},
            "vs_free": {mode: estimate([mean(row["replies"][f"{w}/{o}/{mode}"]["strict"]
                                             - row["replies"][f"{w}/{o}/free"]["strict"]
                                             for w in WORDINGS for o in ORDERS) for _, row in rows])
                        for mode in MODES if mode != "free"},
            "by_wording": {x: rate("decision_first", where=lambda t, w, o: w == x)
                           - rate("dependent_first", where=lambda t, w, o: w == x) for x in WORDINGS},
            "by_prompt_order": {x: rate("decision_first", where=lambda t, w, o: o == x)
                                - rate("dependent_first", where=lambda t, w, o: o == x) for x in ORDERS},
            "by_task": {t: {mode: rate(mode, where=lambda task, w, o: task == t) for mode in MODES}
                        for t in by_task},
            "free_decision_first": {o: mean(key == DECISION[t] for t, order, key in free if order == o)
                                    for o in ORDERS},
            "errors": sum(r["error"] is not None for _, row in rows for r in row["replies"].values()),
            "repeat_check": {k: sum(t["repeat_check"][k] for t in meta["tasks"].values()) for k in ("identical", "of")},
        }
    per_task = {}
    for task in tasks.TASKS:
        groups = [by_task[task] for _, by_task in loaded.values() if task in by_task]
        if groups:
            per_task[task] = estimate([mean(effect(row) for row in same_item) for same_item in zip(*groups)])
    family = [m["k1"] for m in models.values()] + list(per_task.values())
    from .stats import holm
    for test, p in zip(family, holm([t["p"] for t in family])):
        test["p_holm"] = p
    return {"tests_in_family": len(family), "models": models, "tasks": per_task,
            "verdict_models": generalises({m: v["k1"] for m, v in models.items()}),
            "verdict_tasks": sum(positive(t) for t in per_task.values())}


def points(test):
    return f"{100 * test['difference']:+.1f} [{100 * test['ci'][0]:+.1f}, {100 * test['ci'][1]:+.1f}]"


def tables(summary):
    from .analyze import p_text, table
    models, per_task = summary["models"], summary["tasks"]

    def test_rows(group):
        return [[name, t["n"], points(t), p_text(t["p"]), p_text(t["p_holm"])] for name, t in group.items()]

    def percent(value):
        return f"{100 * value:.1f}"

    header = ["n", "Decision first - dependent first (points [95% CI])", "p", "p (Holm)"]
    out = ["<!-- generated by python -m jsonflow.keyorder analyze; do not edit -->\n",
           f"## K1: by model (Holm over {summary['tests_in_family']})\n",
           table(["Model", *header], test_rows({m: v["k1"] for m, v in models.items()})),
           f"Verdict by the rule fixed in the plan: {summary['verdict_models']}.\n",
           "## K2: by task, averaged over models\n",
           table(["Task", *header], test_rows(per_task)),
           f"Positive and significant in {summary['verdict_tasks']} of {len(per_task)} tasks.\n",
           "## Strict correct by output mode (%, exploratory)\n",
           table(["Model", "No schema", "Schema, decision first", "Schema, dependent first"],
                 [[m, *(percent(v["strict"][x]) for x in MODES)] for m, v in models.items()]),
           "## Lenient correct by output mode (%, exploratory)\n",
           table(["Model", "No schema", "Schema, decision first", "Schema, dependent first"],
                 [[m, *(percent(v["lenient"][x]) for x in MODES)] for m, v in models.items()]),
           "## Schema against no schema (points [95% CI], unadjusted, exploratory)\n",
           table(["Model", "Decision first - no schema", "Dependent first - no schema"],
                 [[m, *(points(v["vs_free"][x]) for x in MODES if x != "free")] for m, v in models.items()]),
           "## Strict correct by model and task (%, exploratory)\n",
           table(["Model", "Task", "No schema", "Decision first", "Dependent first"],
                 [[m, t, *(percent(r[x]) for x in MODES)] for m, v in models.items() for t, r in v["by_task"].items()]),
           "## Effect by prompt wording and by the order the prompt names the keys (points, exploratory)\n",
           table(["Model", *(f"wording {w}" for w in WORDINGS), *(f"prompt {o}" for o in ORDERS)],
                 [[m, *(f"{100 * v['by_wording'][w]:+.1f}" for w in WORDINGS),
                   *(f"{100 * v['by_prompt_order'][o]:+.1f}" for o in ORDERS)] for m, v in models.items()]),
           "## Replies without a schema that wrote the decision key first (%, exploratory)\n",
           table(["Model", *(f"prompt names {o}" for o in ORDERS)],
                 [[m, *(percent(v["free_decision_first"][o]) for o in ORDERS)] for m, v in models.items()]),
           "## Checks\n",
           table(["Model", "Identical on repeat", "Server errors"],
                 [[m, "{identical} / {of}".format(**v["repeat_check"]), v["errors"]] for m, v in models.items()])]
    return "\n".join(out)


def figure(summary):
    """A forest plot of the confirmatory estimates, in points, with their 95% intervals."""
    groups = [("by model", {m: v["k1"] for m, v in summary["models"].items()}), ("by task", summary["tasks"])]
    tests = [t for _, g in groups for t in g.values()]
    low = min(0, *(100 * t["ci"][0] for t in tests))
    high = max(0, *(100 * t["ci"][1] for t in tests))
    low, high = 10 * (low // 10), 10 * -(-high // 10) or 10
    left, width, step = 200, 440, 24

    def x(value):
        return left + width * (value - low) / (high - low)

    body, y = [], 44
    for title, group in groups:
        body.append(f'<text x="8" y="{y}" font-weight="bold">{title}</text>')
        y += step
        for name, t in group.items():
            body.append(f'<text x="{left - 12}" y="{y + 4}" text-anchor="end">{name}</text>'
                        f'<line x1="{x(100 * t["ci"][0]):.1f}" x2="{x(100 * t["ci"][1]):.1f}" y1="{y}" y2="{y}" '
                        'stroke="#2a78d6" stroke-width="2"/>'
                        f'<circle cx="{x(100 * t["difference"]):.1f}" cy="{y}" r="5" '
                        f'fill="{"#2a78d6" if positive(t) else "#fcfcfb"}" stroke="#2a78d6" stroke-width="2"/>')
            y += step
    ticks = "".join(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="32" y2="{y - 8}" '
                    f'stroke="{"#52514e" if v == 0 else "#e4e3df"}"/>'
                    f'<text x="{x(v):.1f}" y="{y + 10}" text-anchor="middle">{v:g}</text>'
                    for v in range(int(low), int(high) + 1, 10))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="660" height="{y + 36}" font-family="sans-serif" '
            f'font-size="12" fill="#0b0b0b"><rect width="100%" height="100%" fill="#fcfcfb"/>'
            '<text x="8" y="20">Strict accuracy, decision key first minus dependent key first (points)</text>'
            f'{ticks}{"".join(body)}'
            f'<text x="8" y="{y + 30}">Filled: positive and significant after Holm. Bars: 95% intervals.</text></svg>\n')


def write(root):
    root = Path(root)
    summary = summarize(root)
    (root / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (root / "tables.md").write_text(tables(summary))
    (root / "figure.svg").write_text(figure(summary))
    print(tables(summary))


def select(settings, names):
    """The configured models to run. A name that matches nothing would otherwise run nothing and exit 0."""
    unknown = sorted(set(names or []) - {m["name"] for m in settings["models"]})
    if unknown:
        raise ValueError(f"unknown model(s): {', '.join(unknown)}")
    return [m for m in settings["models"] if not names or m["name"] in names]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("config")
    run.add_argument("--models", nargs="+")
    run.add_argument("--port", type=int, default=30517)
    sub.add_parser("analyze").add_argument("root")
    a = p.parse_args()
    if a.command == "analyze":
        return write(a.root)
    settings = json.loads(Path(a.config).read_text())
    for model in select(settings, a.models):
        with reproduce.served(settings, model, a.port) as url:
            run_model(url, settings, model)


if __name__ == "__main__":
    main()
