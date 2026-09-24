from backend.core.routing import Route
from backend.core.config import PROJECT
from .service import KnowledgeService

def routes(context):
 legacy=context.legacy('workbench')
 service=KnowledgeService(context.jobs.repository.database,PROJECT/'config/features/chat_archive_rag.json',context.chat.repository,lambda prompt,system,tokens:legacy.invoke('completion',context.runtime,prompt,system,max_tokens=tokens))
 context.search.register('archive',service.repository)
 context.jobs.register('chat_archive_rag','rag_index',service.index,describe=lambda b:{'lane':'io'},snapshot=lambda b:service.config(),safe_retry=True)
 context.jobs.register('chat_archive_rag','ask_archive',service.ask,describe=lambda b:{'lane':'gpu','runtime_id':'bonsai','model_id':context.dependencies.config()['model'],'estimated_vram_mb':context.jobs.config['bonsai_estimated_vram_mb']},snapshot=lambda b:service.config(),safe_retry=True)
 def action(b,p):
  op=b.get('action')
  if op=='status':return service.status()
  if op=='open':
   import time
   status=service.status();job=None
   if service.config().get('auto_refresh_on_open') and time.time()-status['last_refresh'].get('finished_at',0)>60:
    active=[j for state in ('queued','running','cancel_requested') for j in context.jobs.list(feature='chat_archive_rag',status=state) if j['operation_id']=='rag_index']
    job=active[0] if active else context.jobs.public(context.jobs.submit('chat_archive_rag','rag_index',{},'rag-auto-'+str(int(time.time()//60))))
   return {'status':status,'job_id':job['id'] if job else None}
  if op=='sources':return service.repository.sources(b.get('limit',25),b.get('offset',0))
  if op=='source':return service.repository.source(b['id'],b.get('offset',0))
  if op=='chunk':return service.repository.chunk(b['id'])
  if op=='search':
   from backend.services.search import Query
   return service.repository.search(Query.parse(b))
  if op=='settings':return service.configure(b) if 'folders' in b else service.config()
  raise ValueError('Unknown Knowledge operation')
 return [Route('POST','/api/chat_archive_rag',action)]
