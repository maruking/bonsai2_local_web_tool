from backend.core.routing import Route,Response
from backend.services.search import Query
from backend.public.workbench import complete_image
from .service import Service
from .relations import Relations
from . import schema

def routes(context):
    service=Service(context.jobs.repository.database,context.jobs.assets,Relations(context.public_services),lambda raw,prompt,system:complete_image(context.runtime,prompt,system,raw,4096),context.dependencies.config()['model'])
    context.public_services['clothing_analyzer']=service
    context.search.register('clothing_analyzer',service.repository)
    context.jobs.register('clothing_analyzer','analyze',service.vision,prepare=service.prepare_vision,describe=lambda b:dict(lane='gpu',runtime_id='bonsai',model_id=service.model,estimated_vram_mb=context.jobs.config['bonsai_estimated_vram_mb']),snapshot=lambda b:dict(schema_version=1,model=service.model),safe_retry=False)
    def action(b,p):
        op=b.get('action')
        if op=='config':return dict(categories=schema.CATEGORIES,regions=schema.REGIONS,modes=schema.MODES,sources=schema.SOURCES,dialects=service.relations.dialects())
        if op=='assets':return service.assets.list_assets(25,max(0,int(b.get('offset',0))))
        if op=='choices':return service.relations.choices(b)
        if op=='source':return service.source(b['id'])
        if op=='get':return service.get(b['id'],context.jobs)
        if op=='search':return service.repository.search(Query.parse(b))
        actions={'upload':service.upload,'context':service.context,'create':service.create,'save':service.save,'accept':service.accept,'prepare':service.edit_preparation,'save-state':service.save_state,'link':service.link,'prompt':service.prompt,'save-prompt':service.save_prompt}
        if op in actions:return actions[op](b)
        raise ValueError('Unknown Clothing action')
    return [Route('POST','/api/clothing_analyzer',action,12_000_000),Route('GET',r'/api/clothing_analyzer/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=service.assets.file_path(p[0])))]
