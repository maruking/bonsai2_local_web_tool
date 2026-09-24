"""Explicit public files only; never expose Python, manifests or configuration."""
from backend.core.config import STATIC, PROJECT
from backend.core.routing import Response

PUBLIC = ()  # Classic frontend retired in Stage 3.


def read(name):
    if name not in PUBLIC and name != 'index.html':
        return Response({'error': 'Not found'}, 404)
    mime = 'text/html' if name.endswith('.html') else 'text/javascript' if name.endswith('.js') else 'text/css'
    return Response((STATIC / name).read_bytes(), mime=mime + '; charset=utf-8')


def read_frontend(url, registry):
    """Serve native modules/templates only from shell and enabled feature frontend roots."""
    target = (PROJECT / url.lstrip('/')).resolve()
    roots = [(PROJECT / 'frontend').resolve()]
    for feature in registry.features:
        if feature.status == 'enabled' and feature.manifest['frontend'].get('mode') == 'esm':
            roots.append((PROJECT / 'features' / feature.id / 'frontend').resolve())
    if (not any(target.is_relative_to(root) for root in roots)
            or target.suffix not in ('.js', '.css', '.html') or not target.is_file()):
        return Response({'error': 'Not found'}, 404)
    mime = {'.js':'text/javascript', '.css':'text/css', '.html':'text/html'}[target.suffix]
    return Response(target.read_bytes(), mime=mime + '; charset=utf-8')
