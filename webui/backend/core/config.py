"""Existing configuration access and loopback policy."""
import json
from pathlib import Path
PROJECT = Path(__file__).resolve().parents[3]
SETTINGS = PROJECT / 'config/settings.json'
PRESETS = PROJECT / 'config/presets.json'
DATA = PROJECT / 'data'
RESULTS = PROJECT / 'results'
LEGACY_CHAT_DB = DATA / 'chats.sqlite3'
from backend.services.storage import storage
DB = storage.root('shared_data') / 'maru_workbench.db'
STATE = RESULTS / 'webui-state.json'
STATIC = PROJECT / 'webui/static'
VERSION = '1.4.0'

def config():
    value = json.loads(SETTINGS.read_text(encoding='utf-8'))
    assert value['webui_host'] == '127.0.0.1', 'Web UI must remain loopback-only'
    assert value['inference_url'] == 'http://127.0.0.1:8080/v1/chat/completions'
    assert 1 <= value['idle_timeout_minutes'] <= 1440
    return value

def presets():
    return json.loads(PRESETS.read_text(encoding='utf-8'))

def feature_overrides():
    path = PROJECT / 'config/features.json'
    if not path.exists():
        return {}
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict) or not all(isinstance(k, str) and type(v) is bool for k, v in value.items()):
        raise ValueError('features.json must map feature IDs to boolean enabled values')
    return value
