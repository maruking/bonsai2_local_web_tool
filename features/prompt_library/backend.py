"""Owner: prompt_library. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route
from .frontend_metadata import suggestions


def routes(context):
    service = context.legacy('prompt_library', initialize=True)
    return [Route('GET', '/api/library/info', lambda b, p: suggestions()),
            Route('POST', '/api/library', lambda b, p: service.invoke('action', b), 22_000_000),
            Route('GET', r'(/api/library/asset/.+)', lambda b, p: service.asset(p[0]))]
