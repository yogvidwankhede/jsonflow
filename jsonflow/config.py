"""An experiment is a JSON file: what to run, on which models, with which seed."""
import json
from pathlib import Path

from . import arms, tasks

KEYS = {"out", "n", "seed", "max_tokens", "tasks", "arms", "pipeline", "server_args", "models"}


def check(config):
    if set(config) != KEYS:
        raise ValueError(f"config keys must be exactly {sorted(KEYS)}; got {sorted(config)}")
    for key, known in (("tasks", tasks.TASKS), ("arms", arms.ARMS)):
        unknown = [name for name in config[key] if name not in known]
        if unknown:
            raise ValueError(f"unknown {key}: {unknown}; known: {list(known)}")
    for arm in config["arms"]:
        needed = arms.ARMS[arm].needs
        if needed and needed not in config["arms"][:config["arms"].index(arm)]:
            raise ValueError(f"arm {arm} needs {needed} listed before it")
    for model in config["models"]:
        if not {"name", "repo"} <= set(model):
            raise ValueError(f"a model needs a name and a repo: {model}")
    return config


def load(path):
    return check(json.loads(Path(path).read_text()))
