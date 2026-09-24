"""Isolated UI fixture on port 8766. Never contacts Instagram; explicitly synthetic."""
import json,sys,tempfile,threading,time,urllib.request
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
import http.server
import media_downloader as md
from backend.bootstrap import build_application
from backend.core.registry import Registry
from backend.transport import http as transport
from backend.core.config import config
original_config=config
transport.config=lambda:dict(original_config(),webui_port=8766)
class Manager:
    def active(self):return False
    def status(self):
        with urllib.request.urlopen('http://127.0.0.1:8765/api/status') as r:return json.load(r)

image=(P/'tests/vision-fixture.png').read_bytes();video=(P/'tests/preview-fixture.mp4').read_bytes()
class Response:
    is_redirect=False
    def __init__(self,url):self.raw=video if url.endswith('.mp4') else image;self.headers={'Content-Type':'video/mp4' if url.endswith('.mp4') else 'image/png'}
    def raise_for_status(self):pass
    def iter_content(self,size):yield self.raw
    def close(self):pass
class Session:
    def get(self,url,**kwargs):return Response(url)
    def close(self):pass
def inspect(url):
    md.normalize(url)
    return {'id':'fixture','shortcode':'testfixture','media':[dict(index=i,**{k:v for k,v in m.items() if k!='url'}) for i,m in enumerate(md.CACHE['fixture']['media'])]}
md.inspect=inspect;md.validate_media=lambda url:None;md.requests.Session=Session
class Handler(transport.Handler):
    def do_GET(self):
        if self.path=='/test-shutdown':
            self.respond(200,{'ok':True});threading.Thread(target=self.server.shutdown,daemon=True).start();return
        return super().do_GET()
with tempfile.TemporaryDirectory(prefix='maru-video-ui-') as temp:
    root=Path(temp);md.PREVIEWS=root/'preview'
    md.config=lambda:{'instagram_download_directory':str(root/'downloads'),'instagram_max_media_bytes':250*1024**2}
    md.CACHE['fixture']=dict(queried_at=time.time(),shortcode='testfixture',post_id='synthetic',source_url='https://www.instagram.com/p/testfixture/',
        media=[{'type':kind,'url':'https://x.cdninstagram.com/'+('video.mp4' if kind=='Video' else 'image.png'),'width':320 if kind=='Video' else 512,'height':180 if kind=='Video' else 320,'duration':2 if kind=='Video' else None,'file_size':len(video if kind=='Video' else image)} for kind in ['Image','Video','Image']])
    server=http.server.ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    overrides={json.loads(f.read_text(encoding='utf-8'))['id']:False for f in (P/'features').glob('*/feature.json')}
    overrides['media_downloader']=True
    server.application=build_application(runtime=Manager(),initialize=False,registry=Registry(P,overrides=overrides).discover())
    print('SYNTHETIC UI FIXTURE http://127.0.0.1:8766/',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
