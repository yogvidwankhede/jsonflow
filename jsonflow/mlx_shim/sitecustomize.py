"""Put this directory on PYTHONPATH to serve Qwen3.5 (hybrid attention) with SGLang's MLX backend.

At commit 28bf1376 `MlxAuxiliaryStateComponent` never sets `host_only_checkpoint`, so the
scheduler raises AttributeError in its idle check. This sets the class default when the module
is imported; it changes no file of SGLang.
"""
import sys
from importlib.abc import MetaPathFinder
from importlib.util import find_spec

TARGET = "sglang.srt.mem_cache.unified_cache.components.mamba"

class Patch(MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name != TARGET:
            return None
        sys.meta_path.remove(self)
        spec = find_spec(name)
        run = spec.loader.exec_module
        def exec_module(module):
            run(module)
            module.MambaComponent.host_only_checkpoint = False
        spec.loader.exec_module = exec_module
        return spec

sys.meta_path.insert(0, Patch())
