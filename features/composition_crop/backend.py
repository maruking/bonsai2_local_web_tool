from backend.core.routing import Route,Response
from backend.services.search import Query
from backend.public.workbench import complete_image
from .service import Service,config
from .relations import Relations
from .candidates import INTENTS

def routes(context):
    s=Service(context.jobs.repository.database,context.jobs.assets,Relations(context.public_services,context.jobs.assets),lambda raw,prompt,system:complete_image(context.runtime,prompt,system,raw,1600),context.dependencies.config()['model'])
    context.public_services['composition_crop']=s;context.search.register('composition_crop',s.repository)
    context.jobs.register('composition_crop','vision_review',s.review,prepare=s.prepare_review,describe=lambda b:dict(lane='gpu',runtime_id='bonsai',model_id=s.model,estimated_vram_mb=context.jobs.config['bonsai_estimated_vram_mb']),snapshot=lambda b:config(),safe_retry=False)
    def action(b,p):
        op=b.get('action')
        if op=='config':return dict(config(),intents=INTENTS)
        if op=='assets':return s.assets.list_assets(25,max(0,int(b.get('offset',0))))
        if op=='choices':return s.relations.choices(b)
        if op=='character':return s.relations.character(b['id'])
        if op=='get':return s.get(b['id'],context.jobs)
        if op=='search':return s.repository.search(Query.parse(b))
        if op=='handoff':return s.handoff(b['id'])
        methods={'upload':s.upload,'analyze':s.analyze,'adjust':s.adjust,'save':s.save}
        if op in methods:return methods[op](b)
        raise ValueError('Unknown Composition action')
    return [Route('POST','/api/composition_crop',action,34_000_000),Route('GET',r'/api/composition_crop/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=s.assets.file_path(p[0])))]
