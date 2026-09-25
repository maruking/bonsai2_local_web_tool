"""Feature route mapping only; engine, storage and persistence logic live in services."""
from backend.core.routing import Route,Response
from backend.services.search import Query
from .engines import Engines
from .service import Service


def routes(context):
    service=Service(context.jobs.repository.database,context.jobs.assets,Engines(context.runtime))
    context.public_services['multi_caption']=service
    context.search.register('multi_caption',service.repository)
    def describe(body):
        if 'bonsai_vision' in body['engines']:
            return dict(lane='gpu',runtime_id='bonsai',model_id=context.dependencies.config()['model'],estimated_vram_mb=context.jobs.config['bonsai_estimated_vram_mb'])
        return dict(lane='cpu')
    context.jobs.register('multi_caption','multi_caption_run',service.run,prepare=service.prepare,describe=describe,snapshot=lambda b:service.engines.settings(),safe_retry=False)
    def action(body, params):
        op=body.get('action')
        if op=='engines':return dict(engines=service.engines.availability(),defaults=service.engines.settings())
        if op=='upload':return service.upload(body)
        if op=='source':return service.source(body['id'])
        if op=='assets':return context.jobs.assets.list_assets(body.get('limit',25),body.get('offset',0))
        if op=='get':return service.get(body['id'],context.jobs)
        if op=='search':return service.repository.search(Query.parse(body))
        if op=='save':return service.save_session(body)
        if op=='remerge':return service.remerge(body)
        if op=='prompts':return service.save_prompts(body)
        raise ValueError('Unknown Multi Caption action')
    return [Route('POST','/api/multi_caption',action,12_000_000),
            Route('GET',r'/api/multi_caption/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=context.jobs.assets.file_path(p[0])))]
