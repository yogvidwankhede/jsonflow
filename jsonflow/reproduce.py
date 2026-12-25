"""One command from a config to tables: serve each model, run it, stop it, analyze.

    python -m jsonflow.reproduce configs/v2.json [--models NAME ...] [--tasks NAME ...]

Rerunning continues where an interrupted run stopped. Set SGLANG to the `sglang` executable if it
is not on PATH.
"""
import argparse
import contextlib
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import analyze, config, experiment

SHIM = Path(__file__).parent / "mlx_shim"


def hub_cache():
    home = Path(os.environ.get("HF_HOME", "~/.cache/huggingface")).expanduser()
    return Path(os.environ.get("HF_HUB_CACHE", home / "hub")).expanduser()


def server_command(sglang, settings, model, port, cache):
    """A revision already in the cache is served by path; otherwise SGLang downloads it."""
    path, revision = model["repo"], model.get("revision")
    if revision:
        snapshot = cache / f"models--{path.replace('/', '--')}" / "snapshots" / revision
        if snapshot.is_dir():
            path, revision = str(snapshot), None
    command = [sglang, "serve", "--model-path", path, "--host", "127.0.0.1", "--port", str(port),
               *settings["server_args"]]
    if revision:
        command += ["--revision", revision]
    return command + model.get("server_args", [])


def healthy(url):
    try:
        with urllib.request.urlopen(url + "/health", timeout=5):
            return True
    except (urllib.error.URLError, OSError):
        return False


@contextlib.contextmanager
def served(settings, model, port):
    """Serve `model` until the block ends; yields the server's URL."""
    url = f"http://127.0.0.1:{port}"
    if healthy(url):
        raise SystemExit(f"port {port} is already serving something")
    python_path = os.pathsep.join(filter(None, [str(SHIM.resolve()), os.environ.get("PYTHONPATH")]))
    environment = {**os.environ, "SGLANG_USE_MLX": "1", "PYTHONPATH": python_path}
    log_path = Path(os.environ.get("SERVER_LOG_DIR", ".")) / f"{model['name']}.server.log"
    with open(log_path, "w") as log:
        server = subprocess.Popen(server_command(os.environ.get("SGLANG", "sglang"), settings, model, port, hub_cache()),
                                  env=environment, stdout=log, stderr=subprocess.STDOUT)
        try:
            while not healthy(url):
                if server.poll() is not None:
                    raise SystemExit(f"server exited; see {log_path}")
                time.sleep(3)
            yield url
        finally:
            server.terminate()
            server.wait()
            time.sleep(5)  # let the server's child processes release the port and memory


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("config")
    p.add_argument("--models", nargs="+", help="run only these")
    p.add_argument("--tasks", nargs="+", help="run only these")
    p.add_argument("--port", type=int, default=30517)
    a = p.parse_args()
    settings = config.load(a.config)
    known = {m["name"]: m for m in settings["models"]}
    unknown = [n for n in a.models or [] if n not in known] + [t for t in a.tasks or [] if t not in settings["tasks"]]
    if unknown:
        p.error(f"not in the config: {unknown}")
    for name in a.models or known:
        with served(settings, known[name], a.port) as url:
            experiment.run_model(url, settings, name, a.tasks)
    analyze.write(settings["out"])


if __name__ == "__main__":
    main()
