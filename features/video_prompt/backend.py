"""Owner: video_prompt. Legacy service adapter; remove facade in Stage 4.
Router contains only request mapping and service calls.
"""
from backend.core.routing import Route


def routes(context):
    service = context.legacy('video_prompt')
    def action(body, params):
        # Character linkage is optional; block the legacy cross-feature bridge when disabled.
        if body.get('character_id') or body.get('reference_id'):
            context.require_feature('character_manager')
        return service.invoke('action', body, context.runtime)
    return [Route('POST', '/api/video-prompt', action)]
