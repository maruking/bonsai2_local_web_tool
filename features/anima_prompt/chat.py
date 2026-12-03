"""Anima's model response contract and conversation routes."""
import json
from urllib.parse import parse_qs

from backend.core.config import PROJECT
from backend.core.routing import Route
from backend.repositories.chat import ANIMA_PRESET

SYSTEM = PROJECT / 'config/features/anima_prompt.chat.system.txt'
STRING = {'type': 'string'}
PROMPT_FIELDS = {'positive': STRING, 'negative': STRING, 'constraints': STRING}
CHAT_ID = r'([0-9a-f-]{36})'


class ResponseContract:
    schema = {
        'type': 'object',
        'properties': {
            'reply': STRING,
            'show_active': {'type': 'boolean'},
            'prompt_update': {'anyOf': [
                {'type': 'object', 'properties': PROMPT_FIELDS, 'required': list(PROMPT_FIELDS),
                 'additionalProperties': False},
                {'type': 'null'},
            ]},
        },
        'required': ['reply', 'show_active', 'prompt_update'],
        'additionalProperties': False,
    }

    @staticmethod
    def parse(raw, finish):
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
        if update is not None and (not isinstance(update, dict) or update.keys() != PROMPT_FIELDS.keys()
                                   or any(not isinstance(v, str) for v in update.values())
                                   or not update['positive'].strip() or value['show_active']):
            raise RuntimeError(error)
        return value['reply'], update, value['show_active']


def profile():
    return dict(system=SYSTEM.read_text(encoding='utf-8'), temperature=.35, top_p=.9, max_tokens=1536)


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
        return service.repository.favorites(*search_params(params[0]))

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
        })),
        Route('GET', base + r'/favorites(?:\?([^#]*))?', favorites),
        Route('POST', base + '/' + CHAT_ID + r'/favorites/([1-9][0-9]{0,17})', favorite),
    ]
