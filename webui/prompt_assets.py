"""Shared managed source/preview copying for image and video prompt records."""
import base64
import shutil
import uuid
import prompt_library as library
import workbench


def save_with_job(record, job=None):
    library.clean(record)
    if job is None:
        return library.save(record)
    folder = workbench.job_dir(job['id'])
    copied = []
    record = dict(record, assets=[])
    try:
        original = folder / ('original' + job['original_extension'])
        name = uuid.uuid4().hex + (original.suffix if job['kind'] == 'image' else '.txt')
        shutil.copyfile(original, library.ASSETS / name)
        copied.append(name)
        record['assets'].append({'role': 'source_image' if job['kind'] == 'image' else 'source_text', 'path': name})
        if record.get('metadata', {}).get('source') == 'Image → Video Prompt':
            record['metadata']['source_image'] = name
            record['metadata']['start_frame'] = name
        if job['kind'] == 'image':
            ref = library.reference({'data': base64.b64encode((folder / 'image.png').read_bytes()).decode()})['reference']
            copied.append(ref)
            record['reference'] = ref
            record['assets'].append({'role': 'reference_image', 'path': ref})
            if record.get('metadata', {}).get('source') == 'Image → Video Prompt':
                record['metadata']['reference_image'] = ref
        raw = folder / 'wd14-raw.json'
        if raw.exists():
            name = uuid.uuid4().hex + '.json'
            shutil.copyfile(raw, library.ASSETS / name)
            copied.append(name)
            record['assets'].append({'role': 'wd14_scores', 'path': name})
        return library.save(record)
    except Exception:
        for name in copied:
            (library.ASSETS / name).unlink(missing_ok=True)
        raise
