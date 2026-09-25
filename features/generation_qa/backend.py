from backend.core.routing import Route,Response
from backend.services.search import Query
from .service import Service
from .backends import Backends
from .context import Contexts

def routes(context):
 service=Service(context.jobs.repository.database,context.jobs.assets,Backends(context.runtime),Contexts(context.public_services['workflow_library'],context.public_services['model_registry']),context.dependencies.config()['model'])
 context.public_services['generation_qa']=service;context.search.register('generation_qa',service.repository)
 context.jobs.register('generation_qa','qa_technical',service.technical,prepare=service.prepare,describe=lambda b:dict(lane='cpu'),snapshot=lambda b:service.backends.config(),safe_retry=False)
 context.jobs.register('generation_qa','qa_vision',service.vision,prepare=service.prepare_vision,describe=lambda b:dict(lane='gpu',runtime_id='bonsai',model_id=service.model,estimated_vram_mb=context.jobs.config['bonsai_estimated_vram_mb']),snapshot=lambda b:service.backends.config(),safe_retry=False)
 def action(b,p):
  op=b.get('action')
  if op=='availability':return service.backends.availability()
  if op=='upload':return service.upload(b)
  if op=='source':return service.source(b['id'])
  if op=='assets':return service.assets.list_assets(b.get('limit',25),b.get('offset',0))
  if op=='context':return service.contexts.snapshot(b)
  if op=='choices':return service.contexts.choices(b['kind'],b.get('query',''),max(0,int(b.get('offset',0))))
  if op=='get':return service.get(b['id'],context.jobs)
  if op=='save':return service.save(b)
  if op=='search':return service.repository.search(Query.parse(b))
  raise ValueError('Unknown Generation QA action')
 return [Route('POST','/api/generation_qa',action,12_000_000),Route('GET',r'/api/generation_qa/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=service.assets.file_path(p[0])))]
