"""Owner: chat. Public ChatService router; canonical shared DB since Stage 6.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route
from urllib.parse import parse_qs


def routes(context):
    from .search import register
    register(context)
    service = context.chat
    return [Route('GET', '/api/presets', lambda b, p: service.presets()),
            Route('GET', r'/api/chats(?:\?([^#]*))?', lambda b,p: service.list(parse_qs(p[0] or '').get('limit',[50])[0],parse_qs(p[0] or '').get('offset',[0])[0])),
            Route('GET', r'/api/chats/([0-9a-f-]{36})', lambda b, p: service.get(p[0])),
            Route('POST', '/api/chats', lambda b, p: service.create(b.get('preset', 'general'))),
            Route('POST', '/api/chat', lambda b, p: service.generate(b))]
