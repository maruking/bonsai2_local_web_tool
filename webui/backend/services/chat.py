"""Chat orchestration with injected repository/runtime/config."""
import json
import time
import urllib.request
from urllib.parse import urljoin
import uuid
from backend.adapters.platform import metrics

class ChatService:
    def __init__(self, repository, runtime, settings, presets, tower_schema):
        self.repository = repository
        self.runtime = runtime
        self.settings = settings
        self.presets = presets
        self.tower_schema = tower_schema

    def create(self, preset):
        if preset not in self.presets():
            raise ValueError('Unknown preset')
        return self.repository.create(str(uuid.uuid4()), preset)

    def list(self):
        return self.repository.list()

    def get(self, ident):
        return self.repository.get_chat(ident)

    def generate(self, payload):
        cfg = self.settings()
        content = payload.get('content', '')
        chat_id = payload.get('chat_id', '')
        if not isinstance(content, str) or not content.strip() or len(content) > cfg['max_input_characters']:
            raise ValueError(f'Input must be 1–{cfg["max_input_characters"]} characters')
        chat = self.repository.get_chat(chat_id)
        preset_id = payload.get('preset', chat['preset'])
        chosen = self.presets().get(preset_id)
        if not chosen:
            raise ValueError('Unknown preset')
        temperature = float(payload.get('temperature', chosen['temperature']))
        top_p = float(payload.get('top_p', chosen['top_p']))
        max_tokens = int(payload.get('max_tokens', chosen['max_tokens']))
        if not (0 <= temperature <= 2 and 0 < top_p <= 1 and 1 <= max_tokens <= 1024):
            raise ValueError('Invalid model parameters')
        with self.runtime.lock:
            self.runtime.busy += 1
            try:
                start = self.runtime.start()
                history = self.repository.recent_messages(chat_id, cfg)
                messages = [{'role': 'system', 'content': chosen['system']}] + history + [
                    {'role': 'user', 'content': content.strip()}]
                # The deployed context is 8192 tokens. Count the actual tokenizer
                # input and reserve output space; discard only oldest turns.
                def token_count(items):
                    joined = '\n'.join(item['content'] for item in items)
                    request = urllib.request.Request(urljoin(cfg['inference_url'], '/tokenize'),
                        json.dumps({'content': joined}, ensure_ascii=False).encode(),
                        {'Content-Type': 'application/json'})
                    with urllib.request.urlopen(request, timeout=20) as response:
                        return len(json.load(response)['tokens'])
                while token_count(messages) + max_tokens + 256 > 8192 and history:
                    history.pop(0)
                    while history and history[0]['role'] != 'user':
                        history.pop(0)
                    messages = [{'role': 'system', 'content': chosen['system']}] + history + [
                        {'role': 'user', 'content': content.strip()}]
                if token_count(messages) + max_tokens + 256 > 8192:
                    raise ValueError('入力が8K contextを超えます。文章を短くするか、別途context設定を拡張してください。')
                body = {'model': cfg['model'], 'messages': messages, 'temperature': temperature,
                        'top_p': top_p, 'top_k': 20, 'min_p': 0, 'presence_penalty': 1.5,
                        'max_tokens': max_tokens, 'stream': True, 'stream_options': {'include_usage': True},
                        'chat_template_kwargs': {'enable_thinking': False}}
                if preset_id == 'tower_manager':
                    tower_schema = self.tower_schema()
                    body['response_format'] = {'type': 'json_schema', 'json_schema':
                        {'name': 'tower_manager', 'strict': True, 'schema': tower_schema}}
                req = urllib.request.Request(cfg['inference_url'], json.dumps(body, ensure_ascii=False).encode(),
                                             {'Content-Type': 'application/json'})
                began = time.perf_counter()
                answer, ttft, usage, timings, finish = '', None, {}, {}, None
                with urllib.request.urlopen(req, timeout=600) as response:
                    for line in response:
                        if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]':
                            continue
                        event = json.loads(line[6:])
                        usage = event.get('usage') or usage
                        timings = event.get('timings') or timings
                        for choice in event.get('choices', []):
                            delta = choice.get('delta') or {}
                            piece = delta.get('content') or ''
                            if piece and ttft is None:
                                ttft = time.perf_counter() - began
                            answer += piece
                            finish = choice.get('finish_reason') or finish
                elapsed = time.perf_counter() - began
                if not answer:
                    raise RuntimeError('Model returned no visible text')
                meta = {'ttft_seconds': ttft, 'latency_seconds': elapsed,
                        'tokens_per_second': timings.get('predicted_per_second'), 'usage': usage,
                        'finish_reason': finish, 'cold_start': start['startup']}
                self.repository.save_message(chat_id, 'user', content.strip())
                self.repository.save_message(chat_id, 'assistant', answer, meta)
                self.repository.update_preset(chat_id, preset_id)
                self.runtime.last_activity = time.monotonic()
                self.runtime.last_counters = metrics()
                return {'chat': self.repository.get_chat(chat_id), 'answer': answer, 'meta': meta}
            finally:
                self.runtime.busy -= 1
