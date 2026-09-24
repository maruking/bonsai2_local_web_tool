"""Owner: workbench. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('workbench')
    def describe(body):
        cpu=body.get('action')=='tags' or (body.get('action')=='prompt' and body.get('target') in ('sdxl','pony') and not body.get('use_vision'))
        return {'lane':'cpu' if cpu else 'gpu','runtime_id':None if cpu else 'bonsai','model_id':None if cpu else context.dependencies.config()['model'],'estimated_vram_mb':None if cpu else context.jobs.config['bonsai_estimated_vram_mb']}
    def execute(job,body):
        result=service.invoke('action',context.runtime,body)
        if result:
            import json
            asset=context.jobs.assets.store_stream([json.dumps(result,ensure_ascii=False).encode()],'jobs','.json',source=job.id,role='workbench_result')
            job.output(asset,'workbench_result')
        return result
    context.jobs.register('workbench','action',execute,describe=describe,snapshot=lambda b:{'feature':service.invoke('config'),'runtime':context.dependencies.config()},safe_retry=True)
    context.capability_providers['wd14'] = lambda: service.invoke('info')['wd14_ready']
    return [Route('GET', '/api/workbench/info', lambda b, p: service.invoke('info')),
            Route('GET', '/api/workbench/jobs', lambda b, p: service.invoke('list_jobs')),
            Route('GET', r'/api/workbench/jobs/([a-f0-9]{32})', lambda b, p: service.invoke('read_job', p[0])),
            Route('GET', r'(/api/workbench/(?:asset|export)/.+)', lambda b, p: service.asset(p[0])),
            Route('POST', '/api/workbench/upload', lambda b, p: service.invoke('upload', b), 12_000_000),
            Route('POST', '/api/workbench/action', lambda b, p: context.jobs.sync('workbench','action',b))]
