"""Anima's model response contract and conversation routes."""
import json
import re
from urllib.parse import parse_qs

from backend.core.config import PROJECT
from backend.core.routing import Route
from backend.repositories.chat import ANIMA_PRESET, ANIMA_REFERENCE_CONTEXT_LABEL
from .backend import LITERAL, allowed_tag, config, literal_tokens, negative_tags, normal_tag, positive_defaults
from .prompt_state import (JAPANESE_SCRIPT, TAG_SPLIT, explanation, legacy_prompt, normalized, prompt_diff,
                           prompt_has_unexpected_japanese, requested_japanese_literals, same_prompt_option)

SYSTEM = PROJECT / 'config/features/anima_prompt.chat.system.txt'
STRING = {'type': 'string'}
PROMPT_FIELDS = {'positive': STRING, 'negative': STRING, 'constraints': STRING}
CHAT_ID = r'([0-9a-f-]{36})'


def object_schema(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties),
            'additionalProperties': False}


QUALITY_MODES = ('inherit', 'auto', 'off')
NEGATIVE_MODES = ('inherit', 'auto', 'exact', 'off')
ACTIONS = ('qa', 'reference', 'show', 'edit', 'create')
EXPLICIT_FORMAT = re.compile(
    r'(?i)\b(tags?|natural language)\s+only\b|(タグ|自然文|自然言語)\s*(?:だけ|のみ)'
    r'(?=\s*(?:で|[。.!！?？、,]|出力|生成|表示|$))'
)
EXPLICIT_OPTIONS = re.compile(r'(?:[2２二]|複数)\s*案|推奨案と別案|\b(?:two|multiple) (?:full )?(?:options|variants)\b', re.I)


def choice(values):
    return {'type': 'string', 'enum': list(values)}


UPDATE = object_schema({
    **PROMPT_FIELDS, 'caption': STRING,
    'quality_mode': choice(QUALITY_MODES), 'negative_mode': choice(NEGATIVE_MODES),
})
REFERENCE = {'tags': {'type': 'string', 'maxLength': 240},
             'example': {'type': 'string', 'maxLength': 300}}
COUNT_TAG = re.compile(r'(\d+)\s+(girls?|boys?|others?)', re.I)
ADULT_COUNT_TAG = re.compile(r'(\d+)\s+(adult)\s+(woman|women|man|men)', re.I)


class PromptLanguageError(RuntimeError):
    def __init__(self, message, action):
        super().__init__(message)
        self.action = action


def reference_explanation(reply, examples):
    body, separator, echo = reply.rpartition(ANIMA_REFERENCE_CONTEXT_LABEL)
    if examples and separator and normalized(echo) == normalized('\n\n'.join(examples)):
        return body
    return reply


def split_tags(text, *, counts=False):
    tags = {}
    for tag in TAG_SPLIT.split(text):
        tag = tag.strip()
        if counts and (count := ADULT_COUNT_TAG.fullmatch(tag)):
            category = 'girl' if count[3].lower() in ('woman', 'women') else 'boy'
            count_tag = count[1] + category + ('' if count[1] == '1' else 's')
            tags.setdefault(count_tag, count_tag)
            tag = f'{count[2]} {count[3]}'
        elif counts and (count := COUNT_TAG.fullmatch(tag)):
            tag = count[1] + count[2].lower()
        if tag:
            tags.setdefault(tag if LITERAL.fullmatch(tag) else normal_tag(tag), tag)
    return list(tags.values())


def without_prefix(text, prefix):
    line = ', '.join(prefix)
    if not line:
        return text
    if text == line:
        return ''
    for separator in (', ', '\n\n', '. '):
        if text.startswith(line + separator):
            return text[len(line + separator):]
    return text


def compile_prompt(update, checkpoint, profile, active=None, previous=None):
    previous = previous or {}
    quality_mode = update['quality_mode']
    negative_mode = update['negative_mode']
    inherited_negative = negative_mode == 'inherit' and active is not None
    if quality_mode == 'inherit':
        quality_mode = previous.get('quality_mode', 'auto')
    if negative_mode == 'inherit':
        negative_mode = previous.get('negative_mode', 'auto')
    tag_line, _, embedded_caption = update['positive'].strip().partition('\n\n')
    tags = [tag for tag in split_tags(tag_line, counts=True) if allowed_tag(checkpoint, tag)]
    requested = {normal_tag(tag) for tag in tags}
    prefix = positive_defaults(profile, requested) if quality_mode == 'auto' else []
    parts = re.split(r'\r?\n[ \t]*\r?\n', embedded_caption + '\n\n' + update['caption'])
    caption = '\n\n'.join(dict.fromkeys(part.strip() for part in parts if part.strip()))
    if tags:
        positive = '\n\n'.join(filter(None, (', '.join(prefix + tags), caption)))
    else:
        positive = (', '.join(prefix) + '. ' if prefix else '') + caption
    if not tags and not caption:
        raise RuntimeError('Bonsaiの更新結果にプロンプト本文がありません。現在のプロンプトは保持されています。')
    raw_negative = update['negative'].strip()
    if inherited_negative:
        raw_negative = previous.get('hidden_negative', without_prefix(active['negative'], previous.get('negative_prefix', [])))
    if negative_mode == 'auto':
        excluded = requested.union(prefix)
        candidates = split_tags(raw_negative)
        negative_prefix = negative_tags(checkpoint, profile['negative'], excluded) if profile['use_negative'] else []
        excluded.update(normal_tag(tag) for tag in negative_prefix)
        accepted = negative_tags(checkpoint, [tag for tag in candidates if normal_tag(tag) not in excluded],
                                 excluded) if profile['use_negative'] else []
        negative = ', '.join(negative_prefix + accepted)
    else:
        negative_prefix = []
        negative = raw_negative if negative_mode == 'exact' else ''
    applied = {'checkpoint': checkpoint, 'quality_mode': quality_mode, 'negative_mode': negative_mode,
               'positive_prefix': prefix, 'negative_prefix': negative_prefix,
               'format': 'hybrid' if tags and caption else 'tags' if tags else 'natural'}
    if negative_mode == 'auto' and not profile['use_negative'] and raw_negative:
        applied['hidden_negative'] = raw_negative
    return dict(positive=positive, negative=negative, constraints=update['constraints']), applied


class ResponseContract:
    retryable_error = PromptLanguageError
    retry_instruction = (
        '\nThe previous structured prompt mixed Japanese prose into an image prompt. '
        'Return the complete answer again for the same request. Translate accidental Japanese in all prompt fields '
        'into English, keeping user-specified names, visible lettering and LoRA triggers. '
        'Keep the established scene, viewpoint and requested change. The explanation in reply remains Japanese.'
    )

    @staticmethod
    def retry_schema(schema, error):
        return {'anyOf': [
            {**branch, 'properties': {**branch['properties'], 'action': choice([error.action])}}
            for branch in schema['anyOf'] if error.action in branch['properties']['action']['enum']
        ]}
    fields = {
        'action': choice(ACTIONS),
        'reply': {'type': 'string', 'maxLength': 900},
        'references': {'type': 'array', 'items': object_schema(REFERENCE), 'maxItems': 2},
        'prompt_update': {'anyOf': [UPDATE, {'type': 'null'}]},
    }

    @classmethod
    def schema_for(cls, active, request):
        def generation(action, output_format):
            prompt_fields = dict(UPDATE['properties'])
            nonempty, empty = {'type': 'string', 'minLength': 1}, {'const': ''}
            prompt_fields['positive'] = empty if output_format == 'natural' else nonempty
            prompt_fields['caption'] = empty if output_format == 'tags' else nonempty
            prompt = object_schema(prompt_fields)
            options = {'type': 'array', 'items': prompt, 'maxItems': 1}
            if EXPLICIT_OPTIONS.search(request):
                options['minItems'] = 1
            return object_schema({**cls.fields, 'action': choice([action]),
                                  'references': options,
                                  'prompt_update': prompt})

        selected = None
        if match := EXPLICIT_FORMAT.search(request):
            selected = 'tags' if (match[1] or match[2]).lower() in ('tag', 'tags', 'タグ') else 'natural'
        edit_format = (active or {}).get('format') or 'hybrid'
        reference_fields = dict(REFERENCE)
        if selected != 'tags':
            reference_fields['example'] = {**reference_fields['example'], 'minLength': 1}
        if selected != 'natural':
            reference_fields['tags'] = {**reference_fields['tags'], 'minLength': 1}
        return {'anyOf': [
            object_schema({**cls.fields, 'action': choice(['qa', 'show']), 'prompt_update': {'type': 'null'}}),
            object_schema({**cls.fields, 'action': choice(['reference']), 'prompt_update': {'type': 'null'},
                           'references': {**cls.fields['references'], 'items': object_schema(reference_fields), 'minItems': 1}}),
            generation('create', selected or 'hybrid'),
            generation('edit', selected or edit_format),
        ]}

    @classmethod
    def prepare(cls, session, payload):
        settings = config()
        active = session['active_prompt']
        source = payload.get('source_message_id')
        alternative = payload.get('source_alternative', False)
        if type(alternative) is not bool or (alternative and source is None):
            raise ValueError('別案の編集元指定が不正です。')
        if source is not None and type(source) is not int:
            raise ValueError('編集元の指定が不正です。')
        source_id = source if source is not None else (active or {}).get('message_id')
        message = next((message for message in session['messages'] if message['id'] == source_id), {})
        meta = message.get('meta', {})
        previous = meta.get('prompt_settings', {})
        if source is not None:
            original = meta.get('prompt_alternative') if alternative else (
                meta.get('active_prompt') or message.get('recoverable_prompt'))
            if not original:
                raise ValueError('この会話に指定された編集元のプロンプトがありません。')
            active = original | {'message_id': source, 'alternative': alternative}
            if alternative:
                previous = meta.get('prompt_alternative_settings', {})
        checkpoint = payload.get('checkpoint')
        if checkpoint is None:
            checkpoint = previous.get('checkpoint') or settings['default_checkpoint']
        if not isinstance(checkpoint, str) or checkpoint not in settings['profiles']:
            raise ValueError('Anima Checkpointの指定が不正です。')
        model_active = active and {
            **active,
            'positive': without_prefix(active['positive'], previous.get('positive_prefix', [])),
            'negative': without_prefix(active['negative'], previous.get('negative_prefix', [])),
            'format': previous.get('format'),
        }
        context = '\n\nCurrent Active Prompt (scene text before automatic checkpoint defaults):\n'
        context += json.dumps(model_active, ensure_ascii=False) + '\nSelected Anima Checkpoint: ' + checkpoint
        if model_active:
            context += '\nFor advice about this scene, choose edit and return the full recommended prompt.'
        user_text = '\n'.join([m['content'] for m in session['messages'] if m['role'] == 'user'] + [payload['content']])
        literals = literal_tokens(user_text, [])
        literals += requested_japanese_literals(user_text)
        literals = sorted({value for value in literals if JAPANESE_SCRIPT.search(value)}, key=len, reverse=True)
        return (context, cls.schema_for(model_active, payload['content']), active, checkpoint,
                settings['profiles'][checkpoint], previous, literals)

    @staticmethod
    def parse(raw, finish, active, checkpoint, profile, previous, literals):
        error = 'Bonsaiの回答を確認できませんでした。応答形式が不正です。現在のプロンプトは保持されています。'
        if finish == 'length':
            raise RuntimeError('Bonsaiの回答を確認できませんでした。出力上限に達しました。短い回答を指定して再試行してください。')
        if finish != 'stop':
            raise RuntimeError(error)
        try:
            value = json.loads(raw)
        except ValueError as exc:
            raise RuntimeError(error) from exc
        if (not isinstance(value, dict) or value.keys() != ResponseContract.fields.keys()
                or not isinstance(value['reply'], str) or value['action'] not in ACTIONS
                or not isinstance(value['references'], list) or len(value['references']) > 2):
            raise RuntimeError(error)
        reply, action, references = value['reply'], value['action'], value['references']
        meta = {'anima_checkpoint': checkpoint}
        if action in ('qa', 'reference') and references:
            if any(not isinstance(item, dict) or item.keys() != REFERENCE.keys()
                   or any(not isinstance(s, str) for s in item.values()) for item in references):
                raise RuntimeError(error)
            examples = ['\n\n'.join(dict.fromkeys(part.strip() for part in (item['tags'], item['example']) if part.strip()))
                        for item in references]
            if any(prompt_has_unexpected_japanese(example, literals) for example in examples):
                raise PromptLanguageError('英語の参考例に日本語が混入しました。現在のプロンプトは保持されています。', action)
            if any(examples):
                meta['prompt_references'] = [example for example in examples if example]
                reply = reference_explanation(reply, meta['prompt_references'])
        if action == 'show':
            if active:
                meta['shown_prompt_message_id'] = active['message_id']
                if active.get('alternative'):
                    meta['shown_prompt_alternative'] = True
                reply = explanation(reply, active)
            else:
                reply = '表示できる現在のプロンプトがありません。'
        elif action in ('create', 'edit'):
            update = value['prompt_update']
            if action == 'edit' and not active:
                return '編集元のプロンプトがありません。新しく作るか、履歴から編集元を選べます。', meta
            if action == 'create' and update is None and (recovered := legacy_prompt(reply)):
                tags, _, caption = recovered['positive'].partition('\n\n')
                update = dict(recovered, positive=tags, caption=caption, quality_mode='auto', negative_mode='auto')
            if len(references) > 1 or any(
                not isinstance(item, dict) or item.keys() != UPDATE['properties'].keys()
                or any(not isinstance(s, str) for s in item.values())
                or item['quality_mode'] not in QUALITY_MODES or item['negative_mode'] not in NEGATIVE_MODES
                for item in [update, *references]
            ):
                raise RuntimeError('Bonsaiが完全な更新結果を返しませんでした。現在のプロンプトは保持されています。')
            base = active if action == 'edit' else None
            prompt, applied = compile_prompt(update, checkpoint, profile, base, previous if base else None)
            if base and not prompt['constraints'].strip():
                prompt['constraints'] = base['constraints']
            meta.update(active_prompt=prompt, prompt_settings=applied)
            if base:
                meta['source_prompt_message_id'] = base['message_id']
                if base.get('alternative'):
                    meta['source_prompt_alternative'] = True
            if references:
                alternative, alt_settings = compile_prompt(references[0], checkpoint, profile, base, previous if base else None)
                if base and not alternative['constraints'].strip():
                    alternative['constraints'] = base['constraints']
                if not same_prompt_option(prompt, alternative, applied['format'], alt_settings['format']):
                    meta.update(prompt_alternative=alternative, prompt_alternative_settings=alt_settings)
                reply = explanation(reply, alternative)
            if any(prompt_has_unexpected_japanese(option[field], literals)
                   for option in (prompt, meta.get('prompt_alternative', prompt))
                   for field in ('positive', 'negative')):
                raise PromptLanguageError('英語のプロンプトに日本語が混入しました。現在のプロンプトは保持されています。', action)
            raw_positive = '\n\n'.join(filter(None, (update['positive'], update['caption'])))
            reply = explanation(explanation(reply, prompt), dict(positive=raw_positive, negative=update['negative']))
        if not reply.strip() and not any(key in meta for key in ('active_prompt', 'shown_prompt_message_id', 'prompt_references')):
            raise RuntimeError(error)
        return reply, meta

    @staticmethod
    def decorate(chat):
        prompts = {}
        formats = {}
        active = None
        for message in chat['messages']:
            ident, meta = message['id'], message['meta']
            if message['role'] != 'assistant':
                continue
            if prompt := meta.get('active_prompt'):
                source = (meta.get('source_prompt_message_id'), bool(meta.get('source_prompt_alternative')))
                base = prompts.get(source)
                formats[ident, False] = meta.get('prompt_settings', {}).get('format')
                if base:
                    message['prompt_diff'] = prompt_diff(base, prompt, formats.get(source), formats[ident, False])
                active = prompt | {'message_id': ident}
                prompts[ident, False] = prompt
                if alternative := meta.get('prompt_alternative'):
                    prompts[ident, True] = alternative
                    formats[ident, True] = meta.get('prompt_alternative_settings', {}).get('format')
            elif prompt := legacy_prompt(message['content']):
                message['recoverable_prompt'] = prompt
                prompts[ident, False] = prompt
            shown_id = (meta.get('shown_prompt_message_id'), bool(meta.get('shown_prompt_alternative')))
            if shown := prompts.get(shown_id):
                message['shown_prompt'] = shown
            canonical = meta.get('active_prompt') or message.get('shown_prompt')
            message['content'] = reference_explanation(explanation(message['content'], canonical),
                                                       meta.get('prompt_references'))
        chat['active_prompt'] = active
        chat['checkpoint'] = next((m['meta']['anima_checkpoint'] for m in reversed(chat['messages'])
                                   if m['meta'].get('anima_checkpoint')), None)
        return chat


def profile():
    return dict(system=SYSTEM.read_text(encoding='utf-8'), temperature=.35, top_p=.9, max_tokens=2000)


def search_params(raw):
    query = parse_qs(raw or '')
    return query.get('q', [''])[0].strip()[:300], max(0, int(query.get('offset', [0])[0]))


def routes(chat):
    service = chat.for_anima(profile, ResponseContract)
    base = '/api/anima_prompt/chat'

    def history(body, params):
        query, offset = search_params(params[0])
        return service.repository.list(50, offset, query)

    def favorites(body, params):
        entries = service.repository.favorites(*search_params(params[0]))
        for entry in entries:
            source = entry.pop('legacy_source')
            if source and not entry['shown_prompt']:
                entry['shown_prompt'] = legacy_prompt(source)
            entry['content'] = reference_explanation(
                explanation(entry['content'], entry['meta'].get('active_prompt') or entry['shown_prompt']),
                entry['meta'].get('prompt_references'),
            )
        return entries

    def favorite(body, params):
        if not isinstance(body.get('selected'), bool):
            raise ValueError('お気に入りの状態を指定してください。')
        service.repository.set_favorite(params[0], int(params[1]), body['selected'])
        return service.get(params[0])

    return [
        Route('GET', base + r'(?:\?([^#]*))?', history),
        Route('POST', base, lambda b, p: service.create(ANIMA_PRESET)),
        Route('GET', base + '/' + CHAT_ID, lambda b, p: service.get(p[0])),
        Route('POST', base + '/send', lambda b, p: service.generate({
            'chat_id': b.get('chat_id'), 'content': b.get('content'),
            'source_message_id': b.get('source_message_id'), 'checkpoint': b.get('checkpoint'),
            'source_alternative': b.get('source_alternative', False),
        })),
        Route('GET', base + r'/favorites(?:\?([^#]*))?', favorites),
        Route('POST', base + '/' + CHAT_ID + r'/favorites/([1-9][0-9]{0,17})', favorite),
    ]
