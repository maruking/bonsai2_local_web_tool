"""Explicit public files only; never expose Python, manifests or configuration."""
from backend.core.config import STATIC
from backend.core.routing import Response

PUBLIC = ('app.js', 'app.css', 'studio.js', 'studio.css', 'utilities.js', 'utilities.css',
          'extensions.js', 'characters.js', 'characters.css', 'video-prompt.js',
          'video-prompt.css', 'source-upload.js')


def read(name):
    if name not in PUBLIC and name != 'index.html':
        return Response({'error': 'Not found'}, 404)
    mime = 'text/html' if name.endswith('.html') else 'text/javascript' if name.endswith('.js') else 'text/css'
    return Response((STATIC / name).read_bytes(), mime=mime + '; charset=utf-8')
