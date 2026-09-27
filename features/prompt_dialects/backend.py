from backend.core.routing import Route
from backend.services.search import Query
from .service import Service


def routes(context):
    service=Service(context.jobs.repository.database,context.public_services)
    context.public_services['prompt_dialects']=service
    context.search.register('prompt_dialects',service.repository)
    def action(body,params):
        op=body.get('action')
        if op=='config':return service.config()
        if op=='model':
            from .registry import suggest
            model=service.model(body.get('id'))
            return dict(model=model,suggested_dialect=suggest(model.get('family') if model else None))
        if op=='draft':return service.draft(body)
        if op=='compare':return service.compare(body)
        if op=='save':return service.save(body)
        if op=='get':return service.repository.get(body['id'])
        if op=='history':return service.repository.history(body.get('query',''),body.get('limit',20),body.get('offset',0))
        if op=='search':return service.repository.search(Query.parse(body))
        raise ValueError('Unknown Prompt Dialect action')
    return [Route('POST','/api/prompt_dialects',action,220_000)]
