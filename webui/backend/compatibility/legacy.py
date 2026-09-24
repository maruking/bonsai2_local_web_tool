"""Owner: backend migration. Reason: retain feature implementations and data layouts.
Stage 6 audit: KEEP TEMPORARILY; existing feature algorithms and synchronous API compatibility still use this facade.
Only this adapter imports legacy implementations for the new composition root.
"""
from dataclasses import dataclass
import importlib
from typing import Callable
from backend.core.routing import Response


@dataclass(frozen=True)
class LegacyDependencies:
    config: Callable
    gpu: Callable
    metrics: Callable
    FLAGS: int
    Monitor: Callable


class LegacyService:
    """Transitional public facade; routers never access module files or SQL."""
    def __init__(self, name, dependencies, initialize=False):
        self._module = importlib.import_module(name)
        if hasattr(self._module, 'bind_dependencies'):
            self._module.bind_dependencies(dependencies)
        if initialize:
            self._module.init()

    def invoke(self, method, *args, **kwargs):
        return getattr(self._module, method)(*args, **kwargs)

    def asset(self, path):
        value = self._module.asset(path)
        return Response(value[0], mime=value[1]) if value else Response({'error': 'Not found'}, 404)

    def preview(self, path):
        value = self._module.preview_file(path)
        return Response(None, media=value) if value else Response({'error': 'Not found'}, 404)
