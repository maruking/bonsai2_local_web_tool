"""Core routes only. Feature endpoints are registered by their own entries."""
from backend.core.routing import Route, Response
from backend.services import static


def routes(context):
    def shutdown(body, params):
        if body.get('token') != context.shutdown_token:
            return Response({'error': 'Bad shutdown token'}, 403)
        if context.jobs:context.jobs.stop()
        context.runtime.stop()
        return Response({'ok': True}, shutdown=True)

    result = [Route('GET', '/', lambda b, p: static.read('index.html')),
              Route('GET', r'(/(?:frontend|features)/[a-zA-Z0-9_./-]+)', lambda b, p: static.read_frontend(p[0], context.registry)),
              Route('GET', '/api/status', lambda b, p: context.runtime.status()),
              Route('GET', '/api/features', lambda b, p: context.feature_status()),
              Route('POST', '/api/start', lambda b, p: context.runtime.start()),
              Route('POST', '/api/stop', lambda b, p: context.runtime.stop()),
              Route('POST', '/internal/shutdown', shutdown)]
    import re
    for name in static.PUBLIC:
        result.append(Route('GET', '/' + re.escape(name), lambda b, p, name=name: static.read(name)))
    return result
