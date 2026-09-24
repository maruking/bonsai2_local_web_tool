"""Owner: media_downloader. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('media_downloader')
    context.jobs.register('media_downloader','action',lambda job,b:service.invoke('action',b),prepare=lambda b:service.invoke('prepare_job',b),snapshot=lambda b:service.invoke('config'))
    def action(body):
        if body.get('action')=='settings' or not context.jobs.thread:return service.invoke('action',body)
        return context.jobs.sync('media_downloader','action',body)
    return [Route('POST', '/api/downloader', lambda b, p: action(b)),
            Route('GET', r'(/api/downloader/preview/.+)', lambda b, p: service.preview(p[0]))]
