from backend.core.routing import Route,Response
from backend.services.search import Query
from .service import Service
from .schema import PRESETS,FIELDS,FORMATS,TXT_MODES,MAX_ASSETS,VERSION

def routes(context):
    service=Service(context.jobs.repository.database,context.jobs.assets,context.public_services)
    context.public_services['metadata_export']=service
    context.search.register('metadata_export',service.repository)
    context.jobs.register('metadata_export','export',service.run,prepare=service.prepare_job,describe=lambda b:dict(lane='io'),snapshot=lambda b:dict(schema_version=VERSION,preset=b['preset']),safe_retry=False)
    def action(body,params):
        op=body.get('action')
        if op=='config':return dict(presets=PRESETS,fields=FIELDS,formats=FORMATS,txt_modes=TXT_MODES,max_assets=MAX_ASSETS,schema_version=VERSION)
        if op=='assets':return service.assets.search_assets(body.get('query',''),25,max(0,int(body.get('offset',0))))
        if op in ('preview','dry_run'):return service.preview(body)
        if op=='start':return context.jobs.submit('metadata_export','export',body)
        if op=='history':return service.repository.list(body.get('limit',20),body.get('offset',0))
        if op=='get':return service.detail(body['id'])
        if op=='search':return service.repository.search(Query.parse(body))
        raise ValueError('Unknown Metadata Export action')
    return [Route('POST','/api/metadata_export',action,200_000),Route('GET',r'/api/metadata_export/file/([a-f0-9]{32})/([A-Za-z0-9_.-]+)',lambda b,p:Response(None,media=service.file(p[0],p[1])))]
