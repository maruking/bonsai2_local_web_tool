"""Chat orchestration with injected repository/runtime/config."""
from backend.services.job_context import checkpoint
import json
import time
import urllib.request
from urllib.parse import urljoin
import uuid
from backend.adapters.platform import metrics
from backend.repositories.chat import ANIMA_PRESET, ChatRepository

class ChatService:
    def __init__(self, repository, runtime, settings, presets, tower_schema, *, response_contract=None):
        self.repository = repository
        self.runtime = runtime
        self.settings = settings
        self.presets = presets
        self.tower_schema = tower_schema
        self.response_contract = response_contract

    def for_anima(self, profile, response_contract):
        repository = ChatRepository(self.repository.connect, anima=True)
        return ChatService(repository, self.runtime, self.settings, lambda: {ANIMA_PRESET: profile()},
                           self.tower_schema, response_contract=response_contract)

    def create(self, preset):
        if preset not in self.presets():
            raise ValueError('Unknown preset')
        return self.repository.create(str(uuid.uuid4()), preset)

    def list(self,limit=50,offset=0):
        return self.repository.list(limit,offset)

    def get(self, ident):
        chat = self.repository.get_chat(ident)
        return self.response_contract.decorate(chat) if self.response_contract else chat

    def generate(self, payload):
        cfg = self.settings()
        content = payload.get('content', '')
        chat_id = payload.get('chat_id', '')
        if not isinstance(content, str) or not content.strip() or len(content) > cfg['max_input_characters']:
            raise ValueError(f'Input must be 1–{cfg["max_input_characters"]} characters')
        if not isinstance(chat_id, str):
            raise ValueError('Invalid chat ID')
        chat = self.get(chat_id)
        preset_id = payload.get('preset', chat['preset'])
        chosen = self.presets().get(preset_id)
        if not chosen:
            raise ValueError('Unknown preset')
        temperature = float(payload.get('temperature', chosen['temperature']))
        top_p = float(payload.get('top_p', chosen['top_p']))
        max_tokens = int(payload.get('max_tokens', chosen['max_tokens']))
        output_limit = chosen['max_tokens'] if self.response_contract else 1024
        if not (0 <= temperature <= 2 and 0 < top_p <= 1 and 1 <= max_tokens <= output_limit):
            raise ValueError('Invalid model parameters')
        contract = self.response_contract
        model_options = {}
        selected_model = None
        if contract:
            from backend.services.anima_models import resolve
            selected_model = resolve(payload.get('model_id'), verify=True)
            model_options['model_id'] = selected_model['id']
        with self.runtime.lease(owner_job_id="chat:"+chat_id, **model_options) as lease_start:
            start = lease_start
            history = self.repository.recent_messages(chat_id, cfg)
            system = chosen['system']
            if contract:
                context, schema, *turn = contract.prepare(self.get(chat_id), payload)
                system += context
            prefix = [{'role': 'system', 'content': system}]
            current = [{'role': 'user', 'content': content.strip()}]
            messages = prefix + history + current
            # Keep the established 8K request budget on the 16K runtime.
            def token_count(items):
                joined = '\n'.join(item['content'] for item in items)
                request = urllib.request.Request(urljoin(cfg['inference_url'], '/tokenize'),
                    json.dumps({'content': joined}, ensure_ascii=False).encode(),
                    {'Content-Type': 'application/json'})
                with urllib.request.urlopen(request, timeout=20) as response:
                    return len(json.load(response)['tokens'])
            evidence_meta = {}
            if contract and hasattr(contract, 'dictionary_context'):
                from backend.services.tag_search import semantic_search
                evidence, evidence_meta = contract.dictionary_context(payload, token_count,
                    search=lambda query: semantic_search(query,cfg,self.runtime.touch))
                # Reserve existing instructions/current request before adding optional evidence.
                while evidence and token_count(prefix + evidence + current) + max_tokens + 256 > 8192:
                    evidence = []
                    evidence_meta.update(evidence=[], tokens=0, omitted='request budget')
                current = evidence + current
                messages = prefix + history + current
            while token_count(messages) + max_tokens + 256 > 8192 and history:
                history.pop(0)
                while history and history[0]['role'] != 'user':
                    history.pop(0)
                messages = prefix + history + current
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
            elif contract:
                body['response_format'] = {'type': 'json_schema', 'json_schema':
                    {'name': ANIMA_PRESET, 'strict': True, 'schema': schema}}
                body['presence_penalty'] = 0
            def complete(request_body):
                req = urllib.request.Request(cfg['inference_url'], json.dumps(request_body, ensure_ascii=False).encode(),
                                             {'Content-Type': 'application/json'})
                began = time.perf_counter()
                answer, ttft, usage, timings, finish = '', None, {}, {}, None
                with urllib.request.urlopen(req, timeout=600) as response:
                    for line in response:
                        checkpoint();self.runtime.touch()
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
                return answer, {'ttft_seconds': ttft, 'latency_seconds': elapsed,
                                'tokens_per_second': timings.get('predicted_per_second'), 'usage': usage,
                                'finish_reason': finish, 'cold_start': start['startup']}

            answer, meta = complete(body)
            if contract:
                try:
                    answer, prompt_meta = contract.parse(answer, meta['finish_reason'], *turn)
                except contract.retryable_error as error:
                    retry_messages = [{'role': 'system', 'content': system + contract.retry_instruction}, *messages[1:]]
                    if token_count(retry_messages) + max_tokens + 256 > 8192:
                        raise
                    retry_format = {'type': 'json_schema', 'json_schema': {
                        'name': ANIMA_PRESET, 'strict': True, 'schema': contract.retry_schema(schema, error),
                    }}
                    raw, retry_meta = complete({**body, 'messages': retry_messages, 'response_format': retry_format})
                    answer, prompt_meta = contract.parse(raw, retry_meta['finish_reason'], *turn)
                    retry_meta['latency_seconds'] += meta['latency_seconds']
                    meta = {**retry_meta, 'prompt_language_retry': True}
                meta.update(prompt_meta)
                if selected_model:
                    meta['llm_model_id'] = selected_model['id']
                    meta['llm_model_label'] = selected_model['label']
                if evidence_meta:
                    meta['dictionary_context'] = evidence_meta
                self.repository.save_turn(chat_id, content.strip(), answer, meta)
            else:
                self.repository.save_message(chat_id, 'user', content.strip())
                self.repository.save_message(chat_id, 'assistant', answer, meta)
                self.repository.update_preset(chat_id, preset_id)
            self.runtime.last_activity = time.monotonic()
            self.runtime.last_counters = metrics()
            return {'chat': self.get(chat_id), 'answer': answer, 'meta': meta}
