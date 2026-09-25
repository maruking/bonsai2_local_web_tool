"""Owner: character_manager. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    from .advanced import Service
    from .relations import Relations
    from .coverage import config
    from backend.services.search import Query
    advanced=Service(context.jobs.repository.database,context.jobs.assets,Relations(context.public_services))
    context.public_services['character_manager']=advanced
    context.search.register("characters",advanced)
    service = context.legacy('character_manager', initialize=True)
    context.jobs.register('character_manager','analyze',lambda job,b:service.invoke('action',dict(b,action='analyze'),context.runtime),describe=lambda b:{'lane':'gpu','runtime_id':'bonsai','model_id':context.dependencies.config()['model'],'estimated_vram_mb':context.jobs.config['bonsai_estimated_vram_mb']},snapshot=lambda b:{'runtime':context.dependencies.config()})
    def action(body):
        op=body.get('action')
        if op=='clothing-states':
            from .clothing_public import states
            return states(advanced,body['character_id'],body.get('offset',0))
        if op=='advanced-config':return config()
        if op=='advanced-get':return advanced.get(body['id'])
        if op=='advanced-reference':return advanced.save_reference(body)
        if op=='advanced-caption-import':return advanced.import_caption(body)
        if op=='advanced-preferences':return advanced.save_preferences(body)
        if op=='advanced-prepare':return advanced.prepare(body)
        if op=='advanced-history':return advanced.relations.history(body['character_id'],max(0,int(body.get('offset',0))))
        if op=='advanced-search':return advanced.search(Query.parse(body))
        if op=='advanced-prompt':return advanced.prompt(body)
        if op=='advanced-prompt-save':return advanced.save_prompt(body)
        if body.get('action')=='analyze':return context.jobs.sync('character_manager','analyze',body)
        return service.invoke('action',body,context.runtime)
    return [Route('POST', '/api/characters', lambda b, p: action(b), 18_000_000),
            Route('GET', r'(/api/characters/asset/.+)', lambda b, p: service.asset(p[0]))]
