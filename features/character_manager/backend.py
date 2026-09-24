"""Owner: character_manager. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    from .search import register
    register(context)
    service = context.legacy('character_manager', initialize=True)
    context.jobs.register('character_manager','analyze',lambda job,b:service.invoke('action',dict(b,action='analyze'),context.runtime),describe=lambda b:{'lane':'gpu','runtime_id':'bonsai','model_id':context.dependencies.config()['model'],'estimated_vram_mb':context.jobs.config['bonsai_estimated_vram_mb']},snapshot=lambda b:{'runtime':context.dependencies.config()})
    def action(body):
        if body.get('action')=='analyze':return context.jobs.sync('character_manager','analyze',body)
        return service.invoke('action',body,context.runtime)
    return [Route('POST', '/api/characters', lambda b, p: action(b), 18_000_000),
            Route('GET', r'(/api/characters/asset/.+)', lambda b, p: service.asset(p[0]))]
