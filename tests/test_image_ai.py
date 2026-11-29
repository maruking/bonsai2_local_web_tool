"""Actual portable Vulkan upscale, CPU segmentation, unload and Bonsai coexistence."""
import base64, io, json, time, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw
P=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(P/'webui'))
from backend.services.storage import storage
ROOT=storage.root('model_runtime');checks={}
def api(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8765'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
def record(k,v):
    checks[k]=v;(P/'results/image-ai-tests.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8');print(k,flush=True)
def upload(name,raw):return api('/api/images/upload',{'name':name,'data':base64.b64encode(raw).decode()})
def run(body):
    job=api('/api/images/process',body);start=time.monotonic()
    while job['status'] in ('queued','running'):
        assert time.monotonic()-start<150;time.sleep(.3);job=api('/api/images/job/'+job['id'])
    assert job['status']=='complete',job
    return job
api('/api/stop',{});record('before',api('/api/status'))
im=Image.new('RGB',(384,384),(225,220,204));d=ImageDraw.Draw(im)
d.ellipse((100,300,300,325),fill=(170,165,155));d.ellipse((125,65,275,325),fill=(35,85,165));d.rectangle((155,35,245,125),fill=(35,85,165));d.ellipse((155,20,245,55),fill=(15,40,85));d.ellipse((145,120,175,265),fill=(85,135,205))
b=io.BytesIO();im.save(b,format='PNG');(P/'tests/utility-vase.png').write_bytes(b.getvalue())
vase=upload('synthetic-vase.png',b.getvalue());job=run({'ids':[vase['id']],'operation':'background','model':'u2netp'});record('background_nonhuman',job)
out=P/'data/image_tools'/job['id']/job['outputs'][0]['filename'];pic=Image.open(out);assert pic.mode=='RGBA';alpha=pic.getchannel('A');assert alpha.getextrema()[0]<20 and alpha.getextrema()[1]>230
sample=upload('realesrgan-bundled-sample.jpg',(ROOT/'runtimes/realesrgan/input.jpg').read_bytes())
for scale in (2,4):
    job=run({'ids':[sample['id']],'operation':'upscale','model':'realesrgan-x4plus','scale':scale});assert job['outputs'][0]['output_resolution']==[220*scale,220*scale];record('upscale_'+str(scale),job)
assert api('/api/status')['bonsai']=='OFF';record('off_after_ai',api('/api/status'))
try:
    api('/api/start',{});before=api('/api/status');record('bonsai_before_upscale',before)
    job=run({'ids':[sample['id']],'operation':'upscale','model':'realesrgan-x4plus','scale':2});after=api('/api/status');assert before['server_pid']==after['server_pid'] and after['bonsai']=='ACTIVE';record('upscale_with_bonsai',job);record('bonsai_preserved',after)
finally:record('final_release',api('/api/stop',{}))
record('final',api('/api/status'))
print('IMAGE AI CHECKS PASSED',flush=True)
