"""Shared launcher for the local WD14 CPU worker."""
import importlib.util
import json
import sys

from backend.core.config import PROJECT
from backend.services.tool_process import tools


def available(model):
    return importlib.util.find_spec('onnxruntime') is not None and all(
        (model / name).is_file() for name in ('model.onnx', 'selected_tags.csv'))


def run(image, model, *, timeout=120, cpu_only=False, exif=False):
    command = [sys.executable, str(PROJECT / 'webui/wd14_worker.py'), str(image), str(model)]
    if cpu_only:
        command.append('--cpu-only')
    if exif:
        command.append('--exif')
    return json.loads(tools.run(command, timeout=timeout)['stdout'])
