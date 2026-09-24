import time
from backend.core.routing import Route
from backend.core.config import PROJECT
from backend.services.search import Query
from backend.services.storage import storage
from .service import ModelService

def routes(context):
    workflow=context.public_services['workflow_library']
    service=ModelService(context.jobs.repository.database,PROJECT/'config/storage/model_registry.json',workflow,storage.root('project_data')/'model_registry/runs')
    context.public_services['model_registry']=service;workflow.on_changed(service.reconcile)
    context.search.register('models',service.repository)
    def prepare(body):
        mode=body.get('mode','quick');targets=body.get('targets') or [s['code'] for s in service.config()['storages']]
        if mode not in ('quick','full') or not isinstance(targets,list) or not targets or any(c not in ('R4','SB','GD') for c in targets):raise ValueError('Invalid maintenance request')
        return dict(mode=mode,targets=targets)
    context.jobs.register('model_registry','model_maintenance',service.run,prepare=prepare,snapshot=lambda b:service.config(),describe=lambda b:{'lane':'io'},safe_retry=True)
    def recover_runs():
        for run in service.repository.runs(100):
            if run['status']=='RUNNING' and run['job_id']:
                job=context.jobs.get(run['job_id'])
                if job['status'] in ('interrupted','failed','cancelled'):
                    service.repository.run_end(run['id'],job['status'].upper(),run['counts'],run['reports'],job.get('error') or 'Job terminated')
    def action(body,params):
        op=body.get('action')
        if op in ('overview','runs','open'):recover_runs()
        if op=='overview':return service.repository.overview()
        if op=='search':return service.repository.search(Query.parse(body))
        if op=='detail':return service.repository.detail(body['id'])
        if op=='edit':service.repository.edit(body['id'],body['values']);service.reconcile();return service.repository.detail(body['id'])
        if op=='runs':return service.repository.runs()
        if op=='settings':return service.settings(body.get('values'))
        if op=='tree':
            paths={}
            for r in service.repository.locations():
                parts=r['relative_path'].split('/')[:-1]
                for i in range(1,len(parts)+1):paths.setdefault(r['storage_code'],set()).add('/'.join(parts[:i]))
            return {s:sorted(v) for s,v in paths.items()}
        if op=='open':
            runs=service.repository.runs(1);job=None
            active=[j for status in ('queued','running','cancel_requested') for j in context.jobs.list(feature='model_registry',status=status)]
            if active:job=active[0]
            elif not runs or time.time()-(runs[0]['finished'] or runs[0]['started'])>service.config().get('auto_refresh_seconds',60):job=context.jobs.submit('model_registry','model_maintenance',{'mode':'quick'})
            return {'job_id':job['id'] if job else None}
        raise ValueError('Unknown Model Registry action')
    return [Route('POST','/api/model_registry',action)]
