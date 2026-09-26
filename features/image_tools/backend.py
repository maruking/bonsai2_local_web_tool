"""Owner: image_tools. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route,Response


def routes(context):
    service = context.legacy('image_tools', initialize=True)
    context.public_services['image_tools']=service
    from .job_service import register
    register(context,service)
    from .crop_plan import CropPlans
    from . import background_public
    crop_plans=CropPlans(context,service)
    context.jobs.register('image_tools','apply_crop_plan',crop_plans.run,prepare=crop_plans.prepare,describe=lambda b:dict(lane='cpu'),snapshot=lambda b:dict(operation='crop',resize=False),safe_retry=False)
    context.capability_providers['image_models'] = lambda: any(m['ready'] for m in service.invoke('registry')['models'])
    return [Route('POST','/api/images/crop-plan',lambda b,p:crop_plans.get(b['id'])),
            Route('POST','/api/images/advanced-source',lambda b,p:background_public.source(service,b['id'])),
            Route('POST','/api/images/apply-crop-plan',lambda b,p:context.jobs.submit('image_tools','apply_crop_plan',b)),
            Route('GET',r'/api/images/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=context.jobs.assets.file_path(p[0]))),
            Route('GET', '/api/utilities/info', lambda b, p: dict(images=service.invoke('registry'),
                library={k:v for k,v in service.invoke('config').items() if k.startswith('library_')})),
            Route('GET', r'/api/images/job/([a-f0-9]{32})', lambda b, p: service.invoke('job_view', p[0])),
            Route('GET', r'(/api/images/file/.+)', lambda b, p: service.asset(p[0])),
            Route('POST', '/api/images/upload', lambda b, p: service.invoke('upload', b), 34_000_000),
            Route('POST', '/api/images/process', lambda b, p: service.invoke('submit', b, context.runtime))]
