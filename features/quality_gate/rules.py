"""Versioned local policy, including templates. No inference or file inventory."""
import hashlib
import json
from pathlib import Path

DECISIONS = ('PASS', 'REVIEW', 'RETRY', 'BLOCK')
SEVERITIES = ('INFO', 'LOW', 'MEDIUM', 'HIGH')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    # Only small saved JSON; never image, model or workflow file hashing.
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()


def load():
    path = Path(__file__).resolve().parents[2] / 'config/features/quality_gate.json'
    rules = json.loads(path.read_text(encoding='utf-8'))
    if not rules.get('version') or not {'general', 'character_strict'} <= rules['presets'].keys():
        raise ValueError('Invalid Quality Gate rule version/presets')
    for source in rules['sources'].values():
        if set(source['actions']) != set(SEVERITIES) or any(v not in DECISIONS for v in source['actions'].values()):
            raise ValueError('Invalid source severity actions')
    if 'UNKNOWN' not in rules['sources']:
        raise ValueError('UNKNOWN source policy required')
    return rules
