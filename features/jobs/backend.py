from urllib.parse import parse_qs
from backend.core.routing import Route,Response

def routes(context):
    service=context.jobs
    def submit(body,params):
        context.require_feature(body.get('feature_id'))
        result=service.submit(body.get('feature_id'),body.get('operation_id'),body.get('input',{}),body.get('idempotency_key'))
        return Response(service.public(result),202)
    def retry(body,params):
        job=service.get(params[0]);context.require_feature(job['feature_id'])
        return service.public(service.retry(params[0]))
    def listing(body,params):
        query=parse_qs(params[0] or '') if params else {}
        return service.list(limit=query.get('limit',[100])[0],offset=query.get('offset',[0])[0],status=query.get('status',[None])[0],feature=query.get('feature',[None])[0])
    return [Route('POST','/api/v1/jobs',submit,2000000),
        Route('GET',r'/api/v1/jobs(?:\?([^#]*))?',listing),
        Route('GET','/api/v1/jobs/summary',lambda b,p:service.summary()),
        Route('GET','/api/v1/jobs/operations',lambda b,p:[{'feature_id':f,'operation_id':op,'safe_retry':s.safe_retry} for (f,op),s in service.operations.items()]),
        Route('GET',r'/api/v1/jobs/([a-f0-9]{32})/outputs/([a-f0-9]{32})',lambda b,p:Response(None,media=service.output_file(p[0],p[1]))),
        Route('GET',r'/api/v1/jobs/([a-f0-9]{32})',lambda b,p:service.get(p[0])),
        Route('POST',r'/api/v1/jobs/([a-f0-9]{32})/cancel',lambda b,p:service.cancel(p[0])),
        Route('POST',r'/api/v1/jobs/([a-f0-9]{32})/retry',retry)]
