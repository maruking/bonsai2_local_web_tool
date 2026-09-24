from backend.core.routing import Route
from backend.core.config import PROJECT
from backend.services.search import Query
from .service import WorkflowService
from .public import WorkflowPublicService

def routes(context):
 service=WorkflowService(context.jobs.repository.database,PROJECT/'config/features/workflow_library.json')
 context.public_services['workflow_library']=WorkflowPublicService(service)
 context.search.register('workflows',service.repository)
 context.jobs.register('workflow_library','workflow_scan',service.scan,describe=lambda b:{'lane':'io'},snapshot=lambda b:service.config(),safe_retry=True)
 def action(b,p):
  op=b.get('action')
  if op=='status':return service.status()
  if op=='open':
   import time
   status=service.status();job=None
   if service.config().get('auto_refresh_on_open') and time.time()-status['last_scan'].get('finished_at',0)>60:
    active=[j for state in ('queued','running','cancel_requested') for j in context.jobs.list(feature='workflow_library',status=state) if j['operation_id']=='workflow_scan']
    job=active[0] if active else context.jobs.public(context.jobs.submit('workflow_library','workflow_scan',{},'workflow-auto-'+str(int(time.time()//60))))
   return {'status':status,'job_id':job['id'] if job else None}
  if op=='search':return service.repository.search(Query.parse(b))
  if op=='folders':return service.repository.folders()
  if op=='detail':
   detail=service.repository.detail(b['id'],b.get('node_offset',0))
   models=context.public_services.get('model_registry')
   if models:detail['required_models']=models.workflow_models(b['id'])
   return detail
  if op=='edit':return service.repository.edit(b['id'],b['values'])
  if op=='raw':return service.raw(b['id'],b.get('offset',0))
  if op=='open_folder':return service.open_folder(b['id'])
  raise ValueError('Unknown Workflow Library action')
 return [Route('POST','/api/workflow_library',action)]
