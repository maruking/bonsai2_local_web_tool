"""Registry routes; owner public contracts only. No Runtime/GPU/Job operations."""
from importlib import import_module
from types import SimpleNamespace
from backend.core.routing import Route
from backend.services.search import Query
from .service import Service


def routes(context):
    qa = context.public_services['generation_qa']
    owner = import_module(type(qa).__module__.rsplit('.', 1)[0]+'.gate_public')
    caption = context.public_services['multi_caption']
    dialects = import_module(type(caption).__module__.rsplit('.', 1)[0]+'.dialect_public')
    source = SimpleNamespace(snapshot=lambda ident: owner.snapshot(qa, ident), search=lambda q: owner.search(qa, q))
    service = Service(context.jobs.repository.database, source, dialects)
    context.public_services['quality_gate'] = service
    context.search.register('quality_gate', service.repository)

    def action(body, params):
        op = body.get('action')
        if op=='settings': return service.settings()
        if op=='sources': return source.search(Query.parse(body))
        if op=='source': return service.source_snapshot(body['id'])
        if op=='preview': return service.draft(body)
        if op=='create': return service.create(body)
        if op=='get': return service.get(body['id'])
        if op=='save': return service.save(body)
        if op=='search': return service.repository.search(Query.parse(body))
        raise ValueError('Unknown Quality Gate action')

    return [Route('POST', '/api/quality_gate', action, 50000)]
