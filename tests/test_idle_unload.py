"""Temporary 1-minute timeout test, including direct llama API activity."""
import json
from pathlib import Path
import time
import urllib.request

PROJECT = Path(__file__).resolve().parents[1]
SETTINGS = PROJECT / 'config/settings.json'
ROOT = 'http://127.0.0.1:8765'


def req(url, data=None):
    request = urllib.request.Request(url, None if data is None else json.dumps(data, ensure_ascii=False).encode(),
                                     {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def main():
    original = SETTINGS.read_text(encoding='utf-8')
    config = json.loads(original)
    record = {'original_idle_timeout_minutes': config['idle_timeout_minutes'], 'test_timeout_minutes': 1}
    try:
        config['idle_timeout_minutes'] = 1
        config['status_poll_seconds'] = 1
        SETTINGS.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
        record['start'] = req(ROOT + '/api/start', {})
        print('STARTED', flush=True)
        time.sleep(35)
        record['direct_api'] = req('http://127.0.0.1:8080/v1/chat/completions', {
            'model': 'bonsai2-27b', 'messages': [{'role': 'user', 'content': '一語で挨拶してください。'}],
            'max_tokens': 32, 'chat_template_kwargs': {'enable_thinking': False}})
        assert record['direct_api']['choices'][0]['message']['content']
        print('DIRECT_API_ACTIVITY', flush=True)
        time.sleep(35)
        record['after_35_more_seconds'] = req(ROOT + '/api/status')
        assert record['after_35_more_seconds']['bonsai'] == 'ACTIVE', 'External inference was not counted'
        print('STILL_ACTIVE_AFTER_EXTERNAL_REQUEST', flush=True)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            record['final'] = req(ROOT + '/api/status')
            if record['final']['bonsai'] == 'OFF':
                break
            time.sleep(3)
        assert record['final']['bonsai'] == 'OFF', 'Idle timeout did not unload'
        assert record['final']['last_release']['process_exited']
        record['released_mib'] = record['final']['last_release']['vram_released_mib']
        print('AUTO_UNLOADED', record['released_mib'], 'MiB', flush=True)
    finally:
        SETTINGS.write_text(original, encoding='utf-8')
        (PROJECT / 'results/idle-unload-test.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
        if req(ROOT + '/api/status')['bonsai'] == 'ACTIVE':
            req(ROOT + '/api/stop', {})


if __name__ == '__main__':
    main()
