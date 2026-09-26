from backend.core.routing import Route,Response
from backend.services.search import Query
from .service import Service,config
from .relations import Relations
from maru_feature_image_tools import background_public

def routes(context):
    service=Service(context.jobs.repository.database,context.jobs.assets,Relations(context.public_services,context.jobs.assets),context.public_services['image_tools'],background_public)
    context.public_services['advanced_background_remove']=service;context.search.register('advanced_background_remove',service.repository)
    context.jobs.register('advanced_background_remove','execute',service.run,prepare=service.prepare_job,describe=lambda b:dict(lane='cpu',tool='Image Tools background worker'),snapshot=lambda b:config(),safe_retry=False)
    def action(b,p):
        name=b.get('action')
        if name=='config':return dict(config(),backends=service.backends())
        if name=='assets':return service.assets.list_assets(25,max(0,int(b.get('offset',0))))
        if name=='characters':return service.relations.characters(b)
        if name=='character':return service.relations.character(b['id'])
        if name=='search':return service.repository.search(Query.parse(b))
        if name=='get':return service.get(b['id'])
        if name=='execute':return context.jobs.submit('advanced_background_remove','execute',b)
        methods={'upload':service.upload,'prepare':service.prepare,'analyze':service.analyze,'review':service.review}
        if name in methods:return methods[name](b)
        raise ValueError('Unknown Advanced Background action')
    return [Route('POST','/api/advanced_background_remove',action,34_000_000),Route('GET',r'/api/advanced_background_remove/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=service.assets.file_path(p[0])))]
