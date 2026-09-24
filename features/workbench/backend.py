"""Owner: workbench. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('workbench')
    context.capability_providers['wd14'] = lambda: service.invoke('info')['wd14_ready']
    return [Route('GET', '/api/workbench/info', lambda b, p: service.invoke('info')),
            Route('GET', '/api/workbench/jobs', lambda b, p: service.invoke('list_jobs')),
            Route('GET', r'/api/workbench/jobs/([a-f0-9]{32})', lambda b, p: service.invoke('read_job', p[0])),
            Route('GET', r'(/api/workbench/(?:asset|export)/.+)', lambda b, p: service.asset(p[0])),
            Route('POST', '/api/workbench/upload', lambda b, p: service.invoke('upload', b), 12_000_000),
            Route('POST', '/api/workbench/action', lambda b, p: service.invoke('action', context.runtime, b))]
