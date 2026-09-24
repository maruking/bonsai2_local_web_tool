from backend.core.routing import Route

def routes(context):
    def status(body,params):
        state=context.runtime.status()
        state['resources']=context.resources.snapshot()
        state['waiting_for_gpu']=[j['id'] for j in context.jobs.list(status='queued') if j['resource']['lane']=='gpu']
        return state
    return [Route('GET','/api/v1/runtime',status)]
