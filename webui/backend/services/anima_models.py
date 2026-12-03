"""Explicit, local Anima runtime approvals. No discovery or downloads."""
import hashlib
import json
import re
import threading
from pathlib import Path
from backend.core.config import PROJECT

REGISTRY = PROJECT / 'config/anima_models.json'
_verified = set()
_lock = threading.Lock()

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def rooted(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError('Model asset path is missing')
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Model assets must stay within the configured model root')
    return path

def resolve(model_id=None, *, vision=False, verify=False):
    registry = read(REGISTRY)
    model_id = model_id or registry['default_model']
    matches = [row for row in registry['models'] if row['id'] == model_id]
    if len(matches) != 1:
        raise ValueError('Unknown or duplicate Anima LLM model')
    row = dict(matches[0])
    baseline = read(PROJECT / 'config/baseline.json')
    if (row.get('verified') is not True or row.get('enabled') is not True or
            row.get('compatibility') != 'prism-b12178-anima-v1' or
            row.get('runtime') != baseline['runtime'] or
            type(row.get('mtp')) is not bool or type(row.get('vision')) is not bool or
            not re.fullmatch(r'[0-9a-f]{64}', row.get('sha256', '')) or
            type(row.get('offload_layers')) is not int or row['offload_layers'] <= 0 or
            type(row.get('estimated_vram_mb')) is not int or row['estimated_vram_mb'] <= 0):
        raise ValueError('Anima model/runtime combination is not approved')
    if row['id'] == baseline['model'] and (row['gguf'] != baseline['model'] or
            row['sha256'] != baseline.get('model_sha256') or row['mtp'] != bool(baseline.get('spec_type'))):
        raise ValueError('Official model safety settings must match the pinned baseline')
    root = Path(read(PROJECT / 'config/storage/locations.json')['model_runtime_root'])
    row['path'] = rooted(root, row['gguf'])
    runtime = rooted(root, row['runtime'])
    projector = rooted(root, row['projector']) if row.get('projector') else None
    if not row['path'].is_file() or not runtime.is_file():
        raise ValueError('Approved model or runtime is missing')
    if vision and (not row['vision'] or not projector or not projector.is_file()):
        raise ValueError('This model has no approved Vision projector')
    row['projector_path'] = projector if row['vision'] and projector and projector.is_file() else None
    if verify:
        stat = row['path'].stat()
        fingerprint = (str(row['path']), stat.st_size, stat.st_mtime_ns, row['sha256'])
        with _lock:
            if fingerprint not in _verified:
                with row['path'].open('rb') as source:
                    digest = hashlib.file_digest(source, 'sha256').hexdigest()
                if digest != row['sha256']:
                    raise ValueError('Anima model SHA-256 mismatch')
                after = row['path'].stat()
                if (after.st_size, after.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                    raise ValueError('Model changed during verification')
                _verified.add(fingerprint)
    return row

def public_config():
    registry = read(REGISTRY)
    models = []
    for row in registry['models']:
        try:
            resolved = resolve(row['id'])
            available, reason = True, ''
        except ValueError as exc:
            resolved = row
            available, reason = False, str(exc)
        models.append(dict(id=row['id'], label=row['label'], available=available,
                           reason=reason, vision=bool(resolved.get('vision')),
                           mtp=bool(resolved.get('mtp'))))
    return dict(default_model=registry['default_model'], models=models)
