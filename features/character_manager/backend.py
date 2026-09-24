"""Owner: character_manager. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('character_manager', initialize=True)
    return [Route('POST', '/api/characters', lambda b, p: service.invoke('action', b, context.runtime), 18_000_000),
            Route('GET', r'(/api/characters/asset/.+)', lambda b, p: service.asset(p[0]))]
