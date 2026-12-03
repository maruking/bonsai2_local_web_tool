"""Anima's model response contract and conversation routes."""
import json
from urllib.parse import parse_qs

from backend.core.config import PROJECT
from backend.core.routing import Route
from backend.repositories.chat import ANIMA_PRESET
from .prompt_state import (apply_edits, explicit_creation, explanation, full_replacement,
                           legacy_prompt, needs_caption, prompt_diff)

SYSTEM = PROJECT / 'config/features/anima_prompt.chat.system.txt'
STRING = {'type': 'string'}
PROMPT_FIELDS = {'positive': STRING, 'negative': STRING, 'constraints': STRING}
CHAT_ID = r'([0-9a-f-]{36})'


def object_schema(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties),
            'additionalProperties': False}


FULL = object_schema(PROMPT_FIELDS)
HYBRID = object_schema({**PROMPT_FIELDS, 'caption': STRING})
EDIT = object_schema({'field': {'type': 'string', 'enum': list(PROMPT_FIELDS)}, 'before': STRING, 'after': STRING})
PATCH = object_schema({'edits': {'type': 'array', 'items': EDIT, 'minItems': 1, 'maxItems': 12}})


class ResponseContract:
    @staticmethod
    def schema_for(active, request):
        update = PATCH
        if not active or full_replacement(request):
            update = HYBRID if needs_caption(active, request) else FULL
        return object_schema({
            'reply': {'type': 'string', 'maxLength': 900},
            'show_active': {'type': 'boolean'},
            'prompt_update': {'anyOf': [update, {'type': 'null'}]},
        })

    @staticmethod
    def turn_instruction(schema):
        fields = schema['properties']['prompt_update']['anyOf'][0]['properties']
        if 'edits' in fields:
            return 'If updating, return exact-span edits.'
        if 'caption' in fields:
            return ('If creating, put only the comma-separated tags in positive and at least two complete '
                    'English sentences in caption. The app joins them with a blank line.')
        return 'If updating, return complete positive, negative and constraints.'

    @staticmethod
    def parse(raw, finish, active, request):
        error = 'Bonsaiの回答を確認できませんでした。入力を短くして再試行してください。'
        if finish == 'length':
            raise RuntimeError('Bonsaiの回答を確認できませんでした。出力上限に達しました。短い回答を指定して再試行してください。')
        if finish != 'stop':
            raise RuntimeError(error)
        try:
            value = json.loads(raw)
        except ValueError as exc:
            raise RuntimeError(error) from exc
        if (not isinstance(value, dict) or value.keys() != {'reply', 'show_active', 'prompt_update'}
                or not isinstance(value['reply'], str) or not value['reply'].strip()
                or not isinstance(value['show_active'], bool)):
            raise RuntimeError(error)
        update = value['prompt_update']
        reply, show = value['reply'], value['show_active']
        full = not active or full_replacement(request)
        if update is None and not show and full and explicit_creation(request):
            update = legacy_prompt(reply)
            if update is None:
                raise RuntimeError(error)
        if update is not None:
            if not isinstance(update, dict) or show:
                raise RuntimeError(error)
            if full:
                if needs_caption(active, request) and value['prompt_update'] is not None:
                    caption = update.get('caption')
                    if (update.keys() != HYBRID['properties'].keys() or not isinstance(caption, str)
                            or not caption.strip() or not isinstance(update['positive'], str)):
                        raise RuntimeError(error)
                    update = {key: update[key] for key in PROMPT_FIELDS}
                    if not update['positive'].strip():
                        raise RuntimeError(error)
                    update['positive'] = update['positive'].rstrip() + '\n\n' + caption.strip()
                if (update.keys() != PROMPT_FIELDS.keys() or any(not isinstance(v, str) for v in update.values())
                        or not update['positive'].strip()):
                    raise RuntimeError(error)
            else:
                edits = update.get('edits')
                if (update.keys() != {'edits'} or not isinstance(edits, list)
                        or any(not isinstance(edit, dict) or edit.keys() != {'field', 'before', 'after'}
                               or any(not isinstance(v, str) for v in edit.values())
                               or edit['field'] not in PROMPT_FIELDS for edit in edits)):
                    raise RuntimeError(error)
                update = apply_edits(active, edits)
        return explanation(reply, update or (active if show else None)), update, show

    @staticmethod
    def decorate(chat):
        prompts = {}
        active = None
        for message in chat['messages']:
            ident, meta = message['id'], message['meta']
            if message['role'] != 'assistant':
                continue
            if prompt := meta.get('active_prompt'):
                base = prompts.get(meta.get('source_prompt_message_id'))
                if base:
                    message['prompt_diff'] = prompt_diff(base, prompt)
                active = prompt | {'message_id': ident}
                prompts[ident] = prompt
            elif prompt := legacy_prompt(message['content']):
                message['recoverable_prompt'] = prompt
                prompts[ident] = prompt
            if shown := prompts.get(meta.get('shown_prompt_message_id')):
                message['shown_prompt'] = shown
            canonical = meta.get('active_prompt') or message.get('shown_prompt')
            message['content'] = explanation(message['content'], canonical)
        chat['active_prompt'] = active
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
            entry['content'] = explanation(entry['content'], entry['meta'].get('active_prompt') or entry['shown_prompt'])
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
            'source_message_id': b.get('source_message_id'),
        })),
        Route('GET', base + r'/favorites(?:\?([^#]*))?', favorites),
        Route('POST', base + '/' + CHAT_ID + r'/favorites/([1-9][0-9]{0,17})', favorite),
    ]
