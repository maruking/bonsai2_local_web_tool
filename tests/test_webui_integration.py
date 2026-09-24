"""End-to-end local HTTP tests; leaves UI alive and Bonsai OFF on success."""
from __future__ import annotations
import json
from pathlib import Path
import time
import urllib.request

PROJECT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8765'


def call(path, body=None):
    req = urllib.request.Request(BASE + path, None if body is None else json.dumps(body, ensure_ascii=False).encode(),
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=300) as response:
        return json.load(response)


def conversation(preset, prompt):
    chat = call('/api/chats', {'preset': preset})
    result = call('/api/chat', {'chat_id': chat['id'], 'preset': preset, 'content': prompt})
    assert result['answer'].strip()
    assert len(result['chat']['messages']) == 2
    assert result['meta']['usage']['completion_tokens'] > 0
    return {'preset': preset, 'chat_id': chat['id'], 'prompt': prompt, 'answer': result['answer'],
            'meta': result['meta']}


def main():
    report = {'started_at': time.time(), 'before': call('/api/status'), 'conversations': []}
    assert report['before']['bonsai'] == 'OFF'
    try:
        samples = [
            ('general', 'Bonsai 2とは何ですか？一文で答えてください。'),
            ('general', '日本語で3行にまとめてください。Bonsai 2はローカルで動くLLMです。GPUを使い、必要時にロードできます。'),
            ('coding', 'Pythonでリストの平均値を安全に計算する関数を書いてください。空リストは0を返してください。'),
            ('tower_manager', 'Player「さっき右に行けって言っただろ！」 JSONのみで返してください。'),
            ('comfyui_prompt', '金髪の成人王女が夜の城から逃げているシーン。Krea向け'),
        ]
        for preset, prompt in samples:
            report['conversations'].append(conversation(preset, prompt))
        report['active'] = call('/api/status')
        assert report['active']['bonsai'] == 'ACTIVE'
        for row in report['conversations']:
            history = call('/api/chats/' + row['chat_id'])
            assert history['messages'][0]['content'] == row['prompt']
            assert history['messages'][1]['content'] == row['answer']
        report['history_count'] = len(call('/api/chats'))
        report['manual_stop'] = call('/api/stop', {})
        report['off'] = call('/api/status')
        assert report['off']['bonsai'] == 'OFF'
        assert report['manual_stop']['release']['process_exited']
        assert report['manual_stop']['release']['vram_released_mib'] > 4000
        report['reload'] = conversation('general', '再起動後の確認です。「再ロード成功」と答えてください。')
        report['reloaded'] = call('/api/status')
        assert report['reloaded']['bonsai'] == 'ACTIVE'
        assert report['reload']['meta']['cold_start'] is not None
        report['after_reload_stop'] = call('/api/stop', {})
        assert call('/api/status')['bonsai'] == 'OFF'
    finally:
        path = PROJECT / 'results/webui-integration.json'
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(path)
    return report


if __name__ == '__main__':
    main()
