"""Anima's local WD14 models and the handoff to its existing prompt builder."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from backend.core.config import PROJECT
from backend.services import uploads, wd14
from backend.services.storage import storage

CATEGORIES = {0: 'general', 3: 'series', 4: 'character'}


def model_path(profile):
    if 'directory' in profile:
        return Path(profile['directory'])
    settings = json.loads((PROJECT / 'config/workbench.json').read_text(encoding='utf-8'))
    return storage.root('model_runtime') / settings['wd14_directory']


def public_settings(settings):
    return {**settings, 'models': {
        key: {'label': profile['label'], 'available': wd14.available(model_path(profile))}
        for key, profile in settings['models'].items()
    }}


def detect(body, policy, settings):
    model = body.get('model')
    profile = settings['models'].get(model) if isinstance(model, str) else None
    if profile is None or not wd14.available(model_path(profile)):
        raise ValueError('選択したWD14モデルまたはONNX Runtimeを利用できません。')
    raw = uploads.decode_base64(body.get('image'), policy.max_bytes)
    uploads.decode_image(raw, policy)
    started = perf_counter()
    temp = storage.root('temp')
    temp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='anima-wd14-', dir=temp) as folder:
        image = Path(folder) / 'image'
        image.write_bytes(raw)
        try:
            result = wd14.run(image, model_path(profile), cpu_only=True, exif=True)
        except (OSError, RuntimeError, TimeoutError) as exc:
            raise ValueError(f'選択したWD14モデルのCPU推論に失敗しました: {exc}') from exc
    return {
        'scores': [dict(row, kind=CATEGORIES[row['category']])
                   for row in result['scores'] if row['category'] in CATEGORIES],
        'provider': result['provider'],
        'load_seconds': result['load_seconds'],
        'inference_seconds': result['inference_seconds'],
        'total_seconds': perf_counter() - started,
    }


def evidence(body):
    rows = body.get('wd14_tags')
    if not isinstance(rows, list) or len(rows) > 160:
        raise ValueError('WD14の検出タグを選択してください。')
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'tag', 'kind', 'confidence', 'accepted'}
                or row['kind'] not in CATEGORIES.values() or not isinstance(row['tag'], str)
                or not 0 < len(row['tag'].strip()) <= 200 or any(c in row['tag'] for c in ',\r\n\x00')
                or type(row['confidence']) not in (int, float) or not 0 <= row['confidence'] <= 1
                or type(row['accepted']) is not bool):
            raise ValueError('WD14の検出タグが不正です。')
    return rows
