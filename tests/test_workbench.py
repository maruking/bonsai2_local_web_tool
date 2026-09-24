"""End-to-end local model checks. Uses a clearly labelled synthetic fixture."""
import base64
import io
import json
from pathlib import Path
import time
import urllib.request
from PIL import Image, ImageDraw

PROJECT=Path(__file__).resolve().parents[1]
RESULT=PROJECT/'results/workbench-tests.json'
BASE='http://127.0.0.1:8765'
results={'fixture':'Synthetic white 640x480 image, red square left, blue circle right, black TEST text; no real photo quality claim','checks':{}}
def request(path,body=None):
    req=urllib.request.Request(BASE+path, None if body is None else json.dumps(body,ensure_ascii=False).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=600) as r: return json.load(r)
def record(name,value):
    results['checks'][name]=value
    RESULT.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(name, json.dumps(value,ensure_ascii=True)[:300],flush=True)
def action(job,action,**kwargs): return request('/api/workbench/action',dict(job_id=job['id'],action=action,**kwargs))
def metrics(result): return {k:v for k,v in result.items() if k not in ('samples','vision_metrics')}
def upload(name,data): return request('/api/workbench/upload',{'name':name,'data':base64.b64encode(data).decode()})

request('/api/stop',{})
record('before',request('/api/status'))
image=Image.new('RGB',(640,480),'white'); draw=ImageDraw.Draw(image)
draw.rectangle((60,150,240,330),fill='red');draw.ellipse((370,150,550,330),fill='blue');draw.text((290,65),'TEST',fill='black',font_size=42)
buf=io.BytesIO();image.save(buf,format='PNG');(PROJECT/'tests/vision-fixture.png').write_bytes(buf.getvalue())
job=upload('vision-fixture.png',buf.getvalue());record('image_job',job['id'])
tag=action(job,'tags');assert tag['result']['metrics']['provider']==['CPUExecutionProvider']
assert request('/api/status')['bonsai']=='OFF';record('wd14',tag['result'])
sdxl=action(job,'prompt',target='sdxl');assert not sdxl['result']['used_bonsai'];record('sdxl',sdxl['result'])
pony=action(job,'prompt',target='pony');assert 'score_9' not in pony['result']['output'];record('pony_default',pony['result'])
ponyextra=action(job,'prompt',target='pony',pony_extras=True);assert ponyextra['result']['output'].startswith('score_9');record('pony_opt_in',ponyextra['result'])
assert request('/api/status')['bonsai']=='OFF';record('tag_only_bonsai_off',True)
vision=action(job,'analyze',question='画像にある図形の色・形・左右の位置と、上部の文字を説明してください。');record('vision',metrics(vision['result']))
record('vision_active',request('/api/status'))
krea=action(job,'prompt',target='krea2');record('krea2',metrics(krea['result']));record('krea2_vision',metrics(krea['result']['vision_metrics']))
flux=action(job,'prompt',target='flux');record('flux',metrics(flux['result']))
textjob=upload('example.py',b'def average(values):\n    return sum(values) / len(values)\n');text=action(textjob,'analyze',question='空リストで起きる問題を説明し、安全な修正コードを提案してください。');record('file_analysis',metrics(text['result']))
converted=request('/api/workbench/action',{'action':'convert','target':'flux','text':'白い背景に左側に赤い正方形、右側に青い円。上部にTESTという黒い文字。'});record('text_conversion',metrics(converted['result']))
for filename in ('tags.txt','analysis.md','prompt-sdxl.txt','prompt-krea2.txt','job.json'):
    with urllib.request.urlopen(BASE+'/api/workbench/export/'+job['id']+'/'+filename) as r: assert r.read()
record('exports',True)
bad=upload('read-only.bat',b'echo MUST_NOT_EXECUTE > do-not-create.txt\n');assert not (PROJECT/'do-not-create.txt').exists();record('uploaded_code_not_executed',True)
record('release',request('/api/stop',{}));record('after',request('/api/status'))
again=action(job,'analyze',question='左の図形の色と形を短く答えてください。');record('vision_reload',metrics(again['result']))
record('release_after_reload',request('/api/stop',{}));record('final',request('/api/status'))
assert results['checks']['final']['bonsai']=='OFF'
print('ALL CHECKS PASSED',flush=True)
