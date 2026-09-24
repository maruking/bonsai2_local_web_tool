"""Loopback policy, response serialization and byte Range transport."""
import http.server
import json
import re
import threading
import time
from backend.core.config import PROJECT, config
from backend.core.routing import Response

class Handler(http.server.BaseHTTPRequestHandler):
    server_version = 'MaruLocalAIWorkbench/1.4.0'

    def log_message(self, fmt, *args):
        with (PROJECT / 'data/webui.log').open('a', encoding='utf-8') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {self.client_address[0]} {fmt % args}\n')

    def allowed(self):
        if self.client_address[0] != '127.0.0.1':
            return False
        host = self.headers.get('Host', '')
        expected = f'127.0.0.1:{config()["webui_port"]}'
        if host != expected:
            return False
        origin = self.headers.get('Origin')
        return origin is None or origin == f'http://{expected}'

    def respond(self, status, body, mime='application/json; charset=utf-8'):
        data = json.dumps(body, ensure_ascii=False).encode() if mime.startswith('application/json') and not isinstance(body,bytes) else body
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def serve_media(self,path):
        import mimetypes
        size=path.stat().st_size;start=0;end=size-1;status=200
        header=self.headers.get('Range')
        if header:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',header)
            if match and any(match.groups()):
                if match[1]:start=int(match[1]);end=min(int(match[2]),end) if match[2] else end
                else:start=max(0,size-int(match[2]))
            else:start=size
            if start>=size or end<start:
                self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.send_header('Content-Length','0');self.end_headers();return
            status=206
        self.send_response(status);self.send_header('Content-Type',mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
        self.send_header('Accept-Ranges','bytes');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(end-start+1))
        if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        try:
            with path.open('rb') as f:
                f.seek(start);remaining=end-start+1
                while remaining:
                    chunk=f.read(min(256*1024,remaining))
                    if not chunk:break
                    self.wfile.write(chunk);remaining-=len(chunk)
        except (BrokenPipeError,ConnectionResetError):pass


    def dispatch(self, method):
        if not self.allowed():
            return self.respond(403, {'error': 'Loopback origin required'})
        app = self.server.application
        try:
            resolved = app.routes.resolve(method, self.path)
            body = {}
            if method == 'POST':
                length = int(self.headers.get('Content-Length', '0'))
                limit = resolved[1].body_limit if resolved else 100_000
                if not 0 <= length <= limit:
                    return self.respond(413, {'error': 'Body too large'})
                body = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(body, dict):
                    raise ValueError('JSON object required')
            if not resolved:
                return self.respond(404, {'error': 'Not found'})
            owner, route, params = resolved
            result = route.handler(body, params)
            if not isinstance(result, Response):
                result = Response(result)
            if result.media is not None:
                return self.serve_media(result.media)
            self.respond(result.status, result.body, result.mime)
            if result.shutdown:
                threading.Thread(target=self.server.shutdown, daemon=True).start()
        except (ValueError, FileNotFoundError) as exc:
            self.respond(400, {'error': str(exc)})
        except Exception as exc:
            if method == 'POST':
                app.runtime.last_error = str(exc)
            self.respond(500, {'error': str(exc)})

    def do_GET(self):
        self.dispatch('GET')

    def do_POST(self):
        self.dispatch('POST')
