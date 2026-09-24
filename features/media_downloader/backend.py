"""Owner: media_downloader. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('media_downloader')
    return [Route('POST', '/api/downloader', lambda b, p: service.invoke('action', b)),
            Route('GET', r'(/api/downloader/preview/.+)', lambda b, p: service.preview(p[0]))]
