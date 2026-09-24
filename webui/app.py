"""Bonsai local Web UI and multimodal workbench; loopback-only endpoints."""
from __future__ import annotations

import http.server
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import sys
sys.modules.setdefault('app', sys.modules[__name__])
import workbench
import image_tools
import prompt_library
import character_manager
import video_prompt
import media_downloader

PROJECT = Path(__file__).resolve().parents[1]
SETTINGS = PROJECT / 'config/settings.json'
PRESETS = PROJECT / 'config/presets.json'
DATA = PROJECT / 'data'
RESULTS = PROJECT / 'results'
DB = DATA / 'chats.sqlite3'
STATE = RESULTS / 'webui-state.json'
STATIC = Path(__file__).resolve().parent / 'static'
PS = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
VERSION = '1.4.0'


def config():
    value = json.loads(SETTINGS.read_text(encoding='utf-8'))
    assert value['webui_host'] == '127.0.0.1', 'Web UI must remain loopback-only'
    assert value['inference_url'] == 'http://127.0.0.1:8080/v1/chat/completions'
    assert 1 <= value['idle_timeout_minutes'] <= 1440
    return value


def presets():
    return json.loads(PRESETS.read_text(encoding='utf-8'))


def db():
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con


def init_db():
    DATA.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS chats (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, preset TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now')),
          updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
          role TEXT NOT NULL CHECK(role IN ('user','assistant')),
          content TEXT NOT NULL, meta_json TEXT NOT NULL DEFAULT '{}',
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS messages_chat_id ON messages(chat_id, id);
        ''')


def gpu():
    raw = subprocess.check_output(
        ['nvidia-smi', '--query-gpu=name,memory.used,memory.free,memory.total',
         '--format=csv,noheader,nounits', '-i', '0'],
        text=True, timeout=8, creationflags=FLAGS).strip()
    parts = [s.strip() for s in raw.split(',')]
    return dict(name=parts[0], used_mib=int(parts[1]), free_mib=int(parts[2]), total_mib=int(parts[3]))


def ps(script, *arguments):
    # A long-lived llama-server child can inherit a stdout pipe. File-backed
    # redirection lets subprocess.run finish when PowerShell itself exits.
    with tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as stdout, tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as stderr:
        run = subprocess.run(PS + [str(PROJECT / 'scripts' / script)] + list(arguments), stdout=stdout,
                             stderr=stderr, timeout=270, creationflags=FLAGS)
        stdout.seek(0)
        stderr.seek(0)
        out, err = stdout.read(), stderr.read()
    if run.returncode:
        raise RuntimeError((err or out).strip()[-1200:])
    return out.strip()


def owned_status():
    return json.loads(ps('status_bonsai2.ps1'))


def metrics():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8080/metrics', timeout=2) as response:
            lines = response.read().decode().splitlines()
        wanted = ('llamacpp:prompt_tokens_total', 'llamacpp:tokens_predicted_total',
                  'llamacpp:requests_processing', 'llamacpp:requests_deferred')
        found = {}
        for line in lines:
            pair = line.split(' ')
            if len(pair) == 2 and pair[0] in wanted:
                found[pair[0].split(':')[1]] = float(pair[1])
        return found
    except (OSError, ValueError):
        return {}


class Manager:
    def __init__(self):
        self.lock = threading.RLock()
        self.last_activity = time.monotonic()
        self.last_counters = None
        self.busy = 0
        self.last_start = None
        self.last_release = None
        self.last_error = None
        self.done = threading.Event()
        threading.Thread(target=self.watch_idle, daemon=True).start()

    def active(self):
        return owned_status()['bonsai_status'] == 'ACTIVE'

    def start(self, vision=False):
        with self.lock:
            projector = workbench.ROOT / workbench.config()['projector']
            if vision and not projector.is_file():
                raise ValueError('Vision projector is missing: ' + str(projector))
            if self.active() and vision:
                state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
                if not state.get('projector'):
                    current = metrics()
                    if not current or current.get('requests_processing', 0) or current.get('requests_deferred', 0):
                        raise ValueError('API is busy. Retry Vision after the current request completes.')
                    self.stop()
            if self.active():
                self.last_activity = time.monotonic()
                self.last_counters = metrics()
                return {'already_active': True, 'startup': None}
            before = gpu()
            started = time.perf_counter()
            ps('start_bonsai2.ps1', *(['-Projector', str(projector)] if vision else []))
            elapsed = time.perf_counter() - started
            if not self.active():
                raise RuntimeError('Startup returned but owned inference process is not active')
            state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
            after = gpu()
            self.last_activity = time.monotonic()
            self.last_counters = metrics()
            self.last_start = dict(before=before, after=after, launch_seconds=elapsed,
                                   health_seconds=state['launch_to_health_seconds'], pid=state['pid'],
                                   at=time.time())
            (RESULTS / 'last-webui-start.json').write_text(json.dumps(self.last_start, indent=2), encoding='utf-8')
            return {'already_active': False, 'startup': self.last_start}

    def stop(self):
        with self.lock:
            if not self.active():
                return {'already_off': True, 'release': None}
            result = json.loads(ps('release_vram.ps1'))
            if self.active():
                raise RuntimeError('Inference process still active after stop')
            self.last_release = result
            self.last_counters = None
            return {'already_off': False, 'release': result}

    def status(self):
        with self.lock:
            own = owned_status()
            remain = max(0, int(config()['idle_timeout_minutes'] * 60 - (time.monotonic() - self.last_activity))) if own['bonsai_status'] == 'ACTIVE' else None
            return dict(version=VERSION, bonsai=own['bonsai_status'], gpu={'name': own['gpu_name'],
                        'used_mib': own['vram_used_mib'], 'free_mib': own['vram_free_mib'],
                        'total_mib': own['vram_total_mib']}, server_pid=own['server_pid'],
                        busy=self.busy > 0, idle_seconds_remaining=remain,
                        auto_unload=config()['auto_unload'], idle_timeout_minutes=config()['idle_timeout_minutes'],
                        last_start=self.last_start, last_release=self.last_release, last_error=self.last_error)

    def watch_idle(self):
        while not self.done.wait(config()['status_poll_seconds']):
            try:
                with self.lock:
                    if not config()['auto_unload'] or not self.active():
                        self.last_counters = None
                        continue
                    current = metrics()
                    if not current:
                        continue  # Metrics unavailable: do not stop an uncertain workload.
                    counters = (current.get('prompt_tokens_total', 0), current.get('tokens_predicted_total', 0))
                    if self.last_counters is None:
                        self.last_counters = current
                        self.last_activity = time.monotonic()
                        continue
                    previous = (self.last_counters.get('prompt_tokens_total', 0),
                                self.last_counters.get('tokens_predicted_total', 0))
                    if counters != previous:
                        self.last_activity = time.monotonic()
                    self.last_counters = current
                    if self.busy or current.get('requests_processing', 0) or current.get('requests_deferred', 0):
                        continue
                    if time.monotonic() - self.last_activity >= config()['idle_timeout_minutes'] * 60:
                        self.stop()
            except Exception as exc:
                self.last_error = str(exc)


MANAGER = None


def create_chat(preset):
    if preset not in presets():
        raise ValueError('Unknown preset')
    chat_id = str(uuid.uuid4())
    with db() as con:
        con.execute('INSERT INTO chats(id,title,preset) VALUES(?,?,?)', (chat_id, '新しい会話', preset))
    return {'id': chat_id, 'title': '新しい会話', 'preset': preset}


def get_chat(chat_id):
    with db() as con:
        row = con.execute('SELECT * FROM chats WHERE id=?', (chat_id,)).fetchone()
        if not row:
            raise ValueError('Chat not found')
        messages = [dict(m) for m in con.execute('SELECT id,role,content,meta_json,created_at FROM messages WHERE chat_id=? ORDER BY id', (chat_id,))]
    for message in messages:
        message['meta'] = json.loads(message.pop('meta_json'))
    return dict(row) | {'messages': messages}


def recent_messages(chat_id, cfg):
    with db() as con:
        rows = list(con.execute('SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?',
                                (chat_id, cfg['max_history_messages'])))
    selected, size = [], 0
    for row in rows:
        size += len(row['content'])
        if size > cfg['max_history_characters']:
            break
        selected.append({'role': row['role'], 'content': row['content']})
    selected = list(reversed(selected))
    while selected and selected[0]['role'] != 'user':
        selected.pop(0)
    return selected


def save_message(chat_id, role, content, meta=None):
    with db() as con:
        con.execute('INSERT INTO messages(chat_id,role,content,meta_json) VALUES(?,?,?,?)',
                    (chat_id, role, content, json.dumps(meta or {}, ensure_ascii=False)))
        if role == 'user':
            first = con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=? AND role=?', (chat_id, 'user')).fetchone()[0]
            if first == 1:
                con.execute('UPDATE chats SET title=? WHERE id=?', (content[:42].replace('\n', ' '), chat_id))
        con.execute("UPDATE chats SET updated_at=datetime('now') WHERE id=?", (chat_id,))


def generate(payload):
    cfg = config()
    content = payload.get('content', '')
    chat_id = payload.get('chat_id', '')
    if not isinstance(content, str) or not content.strip() or len(content) > cfg['max_input_characters']:
        raise ValueError(f'Input must be 1–{cfg["max_input_characters"]} characters')
    chat = get_chat(chat_id)
    preset_id = payload.get('preset', chat['preset'])
    chosen = presets().get(preset_id)
    if not chosen:
        raise ValueError('Unknown preset')
    temperature = float(payload.get('temperature', chosen['temperature']))
    top_p = float(payload.get('top_p', chosen['top_p']))
    max_tokens = int(payload.get('max_tokens', chosen['max_tokens']))
    if not (0 <= temperature <= 2 and 0 < top_p <= 1 and 1 <= max_tokens <= 1024):
        raise ValueError('Invalid model parameters')
    with MANAGER.lock:
        MANAGER.busy += 1
        try:
            start = MANAGER.start()
            history = recent_messages(chat_id, cfg)
            messages = [{'role': 'system', 'content': chosen['system']}] + history + [
                {'role': 'user', 'content': content.strip()}]
            # The deployed context is 8192 tokens. Count the actual tokenizer
            # input and reserve output space; discard only oldest turns.
            def token_count(items):
                joined = '\n'.join(item['content'] for item in items)
                request = urllib.request.Request('http://127.0.0.1:8080/tokenize',
                    json.dumps({'content': joined}, ensure_ascii=False).encode(),
                    {'Content-Type': 'application/json'})
                with urllib.request.urlopen(request, timeout=20) as response:
                    return len(json.load(response)['tokens'])
            while token_count(messages) + max_tokens + 256 > 8192 and history:
                history.pop(0)
                while history and history[0]['role'] != 'user':
                    history.pop(0)
                messages = [{'role': 'system', 'content': chosen['system']}] + history + [
                    {'role': 'user', 'content': content.strip()}]
            if token_count(messages) + max_tokens + 256 > 8192:
                raise ValueError('入力が8K contextを超えます。文章を短くするか、別途context設定を拡張してください。')
            body = {'model': cfg['model'], 'messages': messages, 'temperature': temperature,
                    'top_p': top_p, 'top_k': 20, 'min_p': 0, 'presence_penalty': 1.5,
                    'max_tokens': max_tokens, 'stream': True, 'stream_options': {'include_usage': True},
                    'chat_template_kwargs': {'enable_thinking': False}}
            if preset_id == 'tower_manager':
                tower_schema = json.loads((PROJECT / 'config/tower-schema.json').read_text(encoding='utf-8'))
                body['response_format'] = {'type': 'json_schema', 'json_schema':
                    {'name': 'tower_manager', 'strict': True, 'schema': tower_schema}}
            req = urllib.request.Request(cfg['inference_url'], json.dumps(body, ensure_ascii=False).encode(),
                                         {'Content-Type': 'application/json'})
            began = time.perf_counter()
            answer, ttft, usage, timings, finish = '', None, {}, {}, None
            with urllib.request.urlopen(req, timeout=600) as response:
                for line in response:
                    if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]':
                        continue
                    event = json.loads(line[6:])
                    usage = event.get('usage') or usage
                    timings = event.get('timings') or timings
                    for choice in event.get('choices', []):
                        delta = choice.get('delta') or {}
                        piece = delta.get('content') or ''
                        if piece and ttft is None:
                            ttft = time.perf_counter() - began
                        answer += piece
                        finish = choice.get('finish_reason') or finish
            elapsed = time.perf_counter() - began
            if not answer:
                raise RuntimeError('Model returned no visible text')
            meta = {'ttft_seconds': ttft, 'latency_seconds': elapsed,
                    'tokens_per_second': timings.get('predicted_per_second'), 'usage': usage,
                    'finish_reason': finish, 'cold_start': start['startup']}
            save_message(chat_id, 'user', content.strip())
            save_message(chat_id, 'assistant', answer, meta)
            with db() as con:
                con.execute('UPDATE chats SET preset=? WHERE id=?', (preset_id, chat_id))
            MANAGER.last_activity = time.monotonic()
            MANAGER.last_counters = metrics()
            return {'chat': get_chat(chat_id), 'answer': answer, 'meta': meta}
        finally:
            MANAGER.busy -= 1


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

    def do_GET(self):
        if not self.allowed():
            return self.respond(403, {'error': 'Loopback origin required'})
        try:
            if self.path == '/':
                return self.respond(200, (STATIC / 'index.html').read_bytes(), 'text/html; charset=utf-8')
            if self.path == '/app.css':
                return self.respond(200, (STATIC / 'app.css').read_bytes(), 'text/css; charset=utf-8')
            if self.path == '/app.js':
                return self.respond(200, (STATIC / 'app.js').read_bytes(), 'text/javascript; charset=utf-8')
            if self.path in ('/studio.js', '/studio.css', '/utilities.js', '/utilities.css', '/extensions.js', '/characters.js', '/characters.css', '/video-prompt.js', '/video-prompt.css', '/source-upload.js'):
                return self.respond(200, (STATIC / self.path[1:]).read_bytes(),
                    'text/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
            if self.path == '/api/workbench/info':
                return self.respond(200, workbench.info())
            if self.path == '/api/utilities/info':
                return self.respond(200, dict(images=image_tools.registry(),library={k:v for k,v in image_tools.config().items() if k.startswith('library_')}))
            match = re.fullmatch(r'/api/images/job/([a-f0-9]{32})', self.path)
            if match:
                return self.respond(200, image_tools.load(match[1]))
            preview = media_downloader.preview_file(self.path)
            if preview:
                return self.serve_media(preview)
            for module in (image_tools, prompt_library, character_manager):
                resource = module.asset(self.path)
                if resource:
                    return self.respond(200, *resource)
            if self.path == '/api/workbench/jobs':
                return self.respond(200, workbench.list_jobs())
            match = re.fullmatch(r'/api/workbench/jobs/([a-f0-9]{32})', self.path)
            if match:
                return self.respond(200, workbench.read_job(match[1]))
            resource = workbench.asset(self.path)
            if resource:
                return self.respond(200, *resource)
            if self.path == '/api/status':
                return self.respond(200, MANAGER.status())
            if self.path == '/api/presets':
                return self.respond(200, presets())
            if self.path == '/api/chats':
                with db() as con:
                    rows = [dict(r) for r in con.execute('SELECT * FROM chats ORDER BY updated_at DESC, rowid DESC')]
                return self.respond(200, rows)
            match = re.fullmatch(r'/api/chats/([0-9a-f-]{36})', self.path)
            if match:
                return self.respond(200, get_chat(match.group(1)))
            return self.respond(404, {'error': 'Not found'})
        except (ValueError, FileNotFoundError) as exc:
            return self.respond(400, {'error': str(exc)})
        except Exception as exc:
            return self.respond(500, {'error': str(exc)})

    def do_POST(self):
        if not self.allowed():
            return self.respond(403, {'error': 'Loopback origin required'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            limit = {'/api/workbench/upload':12_000_000,'/api/images/upload':34_000_000,'/api/library':22_000_000,'/api/characters':18_000_000}.get(self.path,100_000)
            if not (0 <= length <= limit):
                return self.respond(413, {'error': 'Body too large'})
            body = json.loads(self.rfile.read(length) or b'{}')
            if not isinstance(body, dict):
                raise ValueError('JSON object required')
            if self.path == '/api/images/upload':
                return self.respond(200, image_tools.upload(body))
            if self.path == '/api/images/process':
                return self.respond(200, image_tools.submit(body, MANAGER))
            if self.path == '/api/library':
                return self.respond(200, prompt_library.action(body))
            if self.path == '/api/characters':
                return self.respond(200, character_manager.action(body, MANAGER))
            if self.path == '/api/video-prompt':
                return self.respond(200, video_prompt.action(body, MANAGER))
            if self.path == '/api/downloader':
                return self.respond(200, media_downloader.action(body))
            if self.path == '/api/workbench/upload':
                return self.respond(200, workbench.upload(body))
            if self.path == '/api/workbench/action':
                return self.respond(200, workbench.action(MANAGER, body))
            if self.path == '/api/chats':
                return self.respond(200, create_chat(body.get('preset', 'general')))
            if self.path == '/api/chat':
                return self.respond(200, generate(body))
            if self.path == '/api/start':
                return self.respond(200, MANAGER.start())
            if self.path == '/api/stop':
                return self.respond(200, MANAGER.stop())
            if self.path == '/internal/shutdown':
                state = json.loads(STATE.read_text(encoding='utf-8'))
                if body.get('token') != state['shutdown_token']:
                    return self.respond(403, {'error': 'Bad shutdown token'})
                MANAGER.stop()
                self.respond(200, {'ok': True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            return self.respond(404, {'error': 'Not found'})
        except ValueError as exc:
            return self.respond(400, {'error': str(exc)})
        except Exception as exc:
            MANAGER.last_error = str(exc)
            return self.respond(500, {'error': str(exc)})


class AliasProxy(http.server.BaseHTTPRequestHandler):
    """Loopback-only port 80 bridge for bonsai_local.net; no public interface."""
    def log_message(self, fmt, *args):
        with (PROJECT/'data/alias-proxy.log').open('a',encoding='utf-8') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {self.client_address[0]} {fmt % args}\n')
    def relay(self):
        if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','') not in ('bonsai_local.net','bonsai_local.net:80'):
            self.send_error(403,'Loopback alias required');return
        origin=self.headers.get('Origin')
        if origin and origin not in ('http://bonsai_local.net','http://bonsai_local.net:80'):
            self.send_error(403,'Origin not allowed');return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<=length<=35_000_000:
                self.send_error(413);return
            data=self.rfile.read(length) if length else None
            skipped={'host','origin','connection','proxy-connection','transfer-encoding','content-length'}
            headers={k:v for k,v in self.headers.items() if k.lower() not in skipped}
            headers['Host']='127.0.0.1:8765'
            if origin:headers['Origin']='http://127.0.0.1:8765'
            if data is not None:headers['Content-Length']=str(length)
            con=http.client.HTTPConnection('127.0.0.1',8765,timeout=210)
            try:
                con.request(self.command,self.path,body=data,headers=headers)
                response=con.getresponse();self.send_response(response.status)
                for key,value in response.getheaders():
                    if key.lower() not in ('connection','transfer-encoding','server','date'):
                        self.send_header(key,value)
                self.end_headers()
                while True:
                    chunk=response.read(256*1024)
                    if not chunk:break
                    self.wfile.write(chunk)
            finally:con.close()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as exc:self.send_error(502,str(exc))
    do_GET=relay
    do_POST=relay


def main():
    global MANAGER
    cfg = config()
    init_db()
    prompt_library.init()
    character_manager.init()
    image_tools.init()
    MANAGER = Manager()
    server = http.server.ThreadingHTTPServer((cfg['webui_host'], cfg['webui_port']), Handler)
    server.daemon_threads = True
    alias_server = None
    try:
        alias_server = http.server.ThreadingHTTPServer(('127.0.0.1',80), AliasProxy)
        alias_server.daemon_threads = True
        threading.Thread(target=alias_server.serve_forever,daemon=True).start()
    except OSError as exc:
        with (PROJECT/'data/alias-proxy.log').open('a',encoding='utf-8') as stream:
            stream.write(f'Port 80 unavailable: {exc}\n')
    state = {'pid': os.getpid(), 'port': cfg['webui_port'], 'shutdown_token': secrets.token_urlsafe(32),
             'version': VERSION, 'started_at': time.time(), 'python': os.path.abspath(os.sys.executable)}
    STATE.write_text(json.dumps(state, indent=2), encoding='utf-8')
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        MANAGER.done.set()
        server.server_close()


if __name__ == '__main__':
    main()
