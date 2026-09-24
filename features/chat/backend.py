"""Owner: chat. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.chat
    return [Route('GET', '/api/presets', lambda b, p: service.presets()),
            Route('GET', '/api/chats', lambda b, p: service.list()),
            Route('GET', r'/api/chats/([0-9a-f-]{36})', lambda b, p: service.get(p[0])),
            Route('POST', '/api/chats', lambda b, p: service.create(b.get('preset', 'general'))),
            Route('POST', '/api/chat', lambda b, p: service.generate(b))]
