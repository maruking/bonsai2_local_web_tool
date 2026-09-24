"""Read-only frontend metadata adapter. Keep existing utilities.json as its source.
Owner: prompt_library. Remove the shared-config dependency in a separately approved Stage 4.
"""
import json
from backend.core.config import PROJECT

def suggestions():
    config = json.loads((PROJECT / 'config/utilities.json').read_text(encoding='utf-8'))
    return {key: value for key, value in config.items() if key.startswith('library_')}
