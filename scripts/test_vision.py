"""Run only after maru supplies the matching projector and a local test image."""
import argparse
import base64
import json
import mimetypes
from pathlib import Path
from benchmark_bonsai2 import PROJECT, chat

parser = argparse.ArgumentParser()
parser.add_argument('--image', type=Path, required=True)
parser.add_argument('--question', default='画像に見えるものを日本語で具体的に説明してください。読める文字があれば転記してください。')
args = parser.parse_args()
state = json.loads((PROJECT / 'results/server-state.json').read_text(encoding='utf-8-sig'))
if not state.get('projector'):
    raise SystemExit('Vision未実施: 対応mmprojを配置し、start_bonsai2.ps1 -Projector <path> で再起動してください。')
mime = mimetypes.guess_type(args.image)[0]
if mime not in ('image/png', 'image/jpeg', 'image/webp'):
    raise SystemExit('PNG/JPEG/WebP image required')
data = base64.b64encode(args.image.read_bytes()).decode('ascii')
messages = [{'role': 'user', 'content': [{'type': 'text', 'text': args.question},
             {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{data}'}}]}]
result = chat('vision', messages, state['pid'], max_tokens=768)
(PROJECT / 'results/vision.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(result['output'])
