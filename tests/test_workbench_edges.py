"""File limits, parsers, selected tags, and Vision idle-unload regression."""
import base64, json, time, urllib.request, urllib.error
from pathlib import Path
P=Path(__file__).resolve().parents[1]
checks={}
def api(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8765'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=180) as r:return json.load(r)
def put(name,text):return api('/api/workbench/upload',dict(name=name,data=base64.b64encode(text).decode()))
def action(job,what,**kwargs):return api('/api/workbench/action',dict(job_id=job['id'],action=what,**kwargs))
def record(name,value):
    checks[name]=value;(P/'results/workbench-edge-tests.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8');print(name,flush=True)
for name,body,q,expected in [('facts.txt','塔の名前は蒼月塔。管理人はミナ。'.encode(),'塔の名前を答えてください。','蒼月'),('facts.json',b'{"tower":"Azure", "floors":42}','floorsの値だけ答えてください。','42')]:
    j=put(name,body);r=action(j,'analyze',question=q)['result'];assert expected in r['output'];record(name,r)
for name,body in [('bad.exe',b'MZ'),('bad.png',b'not image'),('../bad.txt',b'a'),('huge.txt',b'a'*524289)]:
    try:put(name,body);raise AssertionError('Accepted '+name)
    except urllib.error.HTTPError as e:assert e.code==400;record('rejected_'+name,e.read().decode())
j=put('broken.json',b'{bad');assert j['details']['json_valid'] is False;record('json_parser',j['details'])
image_id=json.loads((P/'results/workbench-tests.json').read_text(encoding='utf-8'))['checks']['image_job']
j=api('/api/workbench/jobs/'+image_id)
raw=P/'data/jobs'/image_id/'wd14-raw.json';before=raw.read_bytes()
r=action(j,'prompt',target='sdxl',selected_tags=['no_humans']);assert r['result']['output']=='no_humans';assert raw.read_bytes()==before;record('selection_and_raw_preservation',True)
r=action(j,'tags',general_threshold=.9);assert all(t['confidence']>=.9 for t in r['result']['general']);assert raw.read_bytes()==before;record('threshold_cache',True)
r=action(j,'compare');assert set(r['result'])=={'sdxl','pony','flux','krea2'};record('comparison', {k:{a:b for a,b in v.items() if a not in ('samples','vision_metrics')} for k,v in r['result'].items()})
settings=P/'config/settings.json';original=settings.read_text(encoding='utf-8');cfg=json.loads(original);cfg['idle_timeout_minutes']=1
try:
    settings.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
    started=time.monotonic();states=[]
    while time.monotonic()-started<90:
        status=api('/api/status');states.append({'seconds':time.monotonic()-started,'bonsai':status['bonsai'],'gpu':status['gpu']})
        if status['bonsai']=='OFF':break
        time.sleep(4)
    assert status['bonsai']=='OFF';record('vision_auto_unload',dict(elapsed=time.monotonic()-started,states=states,release=status['last_release']))
finally:settings.write_text(original,encoding='utf-8')
record('restored_timeout',api('/api/status')['idle_timeout_minutes'])
print('ALL EDGE CHECKS PASSED',flush=True)
