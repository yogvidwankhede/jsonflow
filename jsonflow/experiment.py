"""Run the arms on the items against a running server, keeping the raw replies. Resumable."""
import json
import time
from pathlib import Path

from . import arms, tasks
from .client import client
from .validate import errors, last_json, lenient_correct, strict_correct

PIPELINE_ARMS = ("pipeline_free", "pipeline_schema")


def scored(reply, task, gold):
    return {**reply, "strict": strict_correct(reply["text"], gold, task.answer_schema),
            "lenient": lenient_correct(reply["text"], gold)}


def pipeline(generate, task, item, constrained):
    """Extract the facts from the ticket, then decide from the extracted facts."""
    extraction = generate(*arms.extract_request(task, item["ticket"], constrained))
    facts = last_json(extraction["text"])
    valid = facts is not None and not errors(facts, task.facts_schema)
    if valid:
        prompt, schema = arms.request("schema" if constrained else "free", task, facts)
        result = scored(generate(prompt, schema), task, item["answer"])
    else:
        result = {"text": "", "finish_reason": None, "tokens": 0, "error": None,
                  "strict": False, "lenient": False}
    return {**result, "extraction": extraction["text"], "extract_valid": valid,
            "extract_correct": valid and facts == item["facts"]}


def run_item(generate, task, item, names=tuple(arms.ARMS), with_pipeline=True):
    results = {}
    for name in names:
        needed = arms.ARMS[name].needs
        reasoning = results[needed]["text"] if needed else None
        prompt, schema = arms.request(name, task, item["facts"], reasoning)
        results[name] = scored(generate(prompt, schema), task, item["answer"])
    if with_pipeline:
        results["pipeline_free"] = pipeline(generate, task, item, False)
        results["pipeline_schema"] = pipeline(generate, task, item, True)
    return {"id": item["id"], "arms": results}


def read_rows(path):
    """Complete rows of a results file; a line cut short by an interruption is dropped."""
    rows = []
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                break
    return rows


def run_task(generate, task, n, seed, path, names=tuple(arms.ARMS), with_pipeline=True):
    rows = read_rows(path)
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows))
    with open(path, "a") as out:
        for item in task.generate(n, seed)[len(rows):]:
            out.write(json.dumps(run_item(generate, task, item, names, with_pipeline)) + "\n")
            out.flush()


def repeat_check(generate, task, rows, items, count=20):
    """How many replies of the first arm come back byte-identical when asked again."""
    arm = next(name for name in ("schema", *rows[0]["arms"]) if name in rows[0]["arms"])
    same = sum(generate(*arms.request(arm, task, item["facts"]))["text"] == row["arms"][arm]["text"]
               for row, item in zip(rows[:count], items))
    return {"arm": arm, "identical": same, "of": min(count, len(rows))}


def run_model(url, settings, name, only_tasks=None):
    """Run the configured tasks for the model now being served at `url`."""
    directory = Path(settings["out"]) / name
    directory.mkdir(parents=True, exist_ok=True)
    meta_path = directory / "meta.json"
    asked = {key: settings[key] for key in ("n", "seed", "max_tokens", "arms", "pipeline", "server_args")}
    asked["model"] = next(m for m in settings["models"] if m["name"] == name)
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {**asked, "tasks": {}}
    if any(meta[key] != value for key, value in asked.items()):
        raise ValueError(f"{directory} holds a run with different settings; use a new out directory")
    generate = client(url, settings["max_tokens"])
    for task_name in only_tasks or settings["tasks"]:
        task, path = tasks.TASKS[task_name], directory / f"{task_name}.jsonl"
        start = time.monotonic()
        run_task(generate, task, settings["n"], settings["seed"], path, settings["arms"], settings["pipeline"])
        seconds = time.monotonic() - start
        before = meta["tasks"].get(task_name, {})
        meta["tasks"][task_name] = {
            "seconds": round(before.get("seconds", 0) + seconds, 1),
            "repeat_check": repeat_check(generate, task, read_rows(path),
                                         task.generate(settings["n"], settings["seed"]))}
        meta_path.write_text(json.dumps(meta, indent=1) + "\n")
        print(name, task_name, meta["tasks"][task_name], flush=True)
