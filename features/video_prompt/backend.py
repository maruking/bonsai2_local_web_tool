"""Owner: video_prompt. Stage 6: KEEP TEMPORARILY owner service adapter; see compatibility audit.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('video_prompt')
    context.jobs.register('video_prompt','analyze',lambda job,b:service.invoke('action',dict(b,action='analyze'),context.runtime),describe=lambda b:{'lane':'gpu','runtime_id':'bonsai','model_id':context.dependencies.config()['model'],'estimated_vram_mb':context.jobs.config['bonsai_estimated_vram_mb']},snapshot=lambda b:{'runtime':context.dependencies.config()},safe_retry=True)
    def action(body, params):
        # Character linkage is optional; block the legacy cross-feature bridge when disabled.
        if body.get('character_id') or body.get('reference_id'):
            context.require_feature('character_manager')
        if body.get('action')=='analyze':return context.jobs.sync('video_prompt','analyze',body)
        return service.invoke('action', body, context.runtime)
    return [Route('POST', '/api/video-prompt', action)]
