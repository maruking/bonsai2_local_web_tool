"""Owner: Runtime. Reason: reuse benchmark Monitor without sys.path mutation.
Removal: Stage 5, when common Runtime telemetry replaces benchmark coupling.
"""
import importlib.util
from backend.core.config import PROJECT


def load_monitor():
    spec = importlib.util.spec_from_file_location('maru_legacy_monitor', PROJECT / 'scripts/benchmark_bonsai2.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Monitor
