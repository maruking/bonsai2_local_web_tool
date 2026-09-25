from backend.core.routing import Route
from backend.services.search import Query
from .service import Service

def routes(context):
 legacy=context.legacy('workbench')
 service=Service(context.jobs.repository.database,context.public_services['workflow_library'],context.public_services['model_registry'],lambda prompt,system,tokens:legacy.invoke('completion',context.runtime,prompt,system,max_tokens=tokens),context.dependencies.config()['model'])
 context.public_services['workflow_analyzer']=service
 context.jobs.register('workflow_analyzer','explain_workflow',service.explain,prepare=service.prepare,describe=lambda b:dict(lane='gpu',runtime_id='bonsai',model_id=service.model,estimated_vram_mb=context.jobs.config['bonsai_estimated_vram_mb']),snapshot=lambda b:dict(analysis_version=1),safe_retry=False)
 def action(b,p):
  op=b.get('action')
  if op=='workflows':return service.workflow.search(Query.parse(b))
  if op=='analyze':return service.analyze(b['workflow_id'])
  if op=='get':return service.get(b['id'])
  if op=='history':return service.history(b['workflow_id'],b.get('offset',0))
  if op=='note':return service.note(b)
  raise ValueError('Unknown Workflow Analyzer action')
 return [Route('POST','/api/workflow_analyzer',action)]
