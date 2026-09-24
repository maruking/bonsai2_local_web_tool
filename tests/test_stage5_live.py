"""Explicit local integration fixture; bounded work, no arbitrary executable API."""
import json,time,urllib.request,subprocess,threading,hashlib,shutil
from pathlib import Path
P=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8765';PY=P/'.venv/Scripts/python.exe';results={}
def api(path,body=None):
 req=urllib.request.Request(BASE+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=180) as r:return json.load(r)
def stop():subprocess.run(['powershell','-NoProfile','-File',str(P/'scripts/stop_bonsai2_webui.ps1')],cwd=P,check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
def start():
 with (P/'data/webui.stdout.log').open('w') as out,(P/'data/webui.stderr.log').open('w') as err:subprocess.Popen([str(PY),'webui/app.py'],cwd=P,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
 for _ in range(100):
  try:api('/api/status');return
  except Exception:time.sleep(.2)
 raise AssertionError('Workbench startup failed')
def wait(ident,status):
 for _ in range(150):
  job=api('/api/v1/jobs/'+ident)
  if job['status'] in status:return job
  time.sleep(.2)
 raise AssertionError(job)
def submit():return api('/api/v1/jobs',{'feature_id':'stage5_fixture','operation_id':'bounded','input':{}})['id']
def save():
 (P/'results/stage5-live.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
folder=P/'features/stage5_fixture';assert not folder.exists();folder.mkdir()
manifest=json.loads((P/'features/jobs/feature.json').read_text());manifest.update(id='stage5_fixture',name='Stage 5 fixture',page_route='/stage5-fixture',api_prefix='/api/stage5-fixture',backend_entry='features/stage5_fixture/backend.py',frontend={'entry':None,'style':[],'template':None})
(folder/'feature.json').write_text(json.dumps(manifest))
(folder/'backend.py').write_text("import time\ndef routes(context):\n def bounded(c,b):\n  c.progress(0,'Safe fixture: 3-second uninterruptible section','fixture_started');time.sleep(3);c.check()\n  for i in range(100):\n   c.check();c.progress(i,'Safe fixture processing');time.sleep(.2)\n  return {'fixture':True}\n context.jobs.register('stage5_fixture','bounded',bounded,describe=lambda b:{'lane':'cpu'})\n return []\n")
central=[P/'webui/app.py',P/'webui/backend/bootstrap.py',P/'webui/backend/services/jobs.py',P/'webui/backend/core/routing.py'];hashes={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in central}
try:
 stop();start();ident=submit();wait(ident,{'running'})
 requested=api('/api/v1/jobs/'+ident+'/cancel',{});assert requested['status']=='cancel_requested'
 results['cancel_requested']=requested;results['cancelled']=wait(ident,{'cancelled'});save()
 ident=submit();wait(ident,{'running'});results['restart_job_id']=ident;stop();start()
 results['recovery']=api('/api/v1/jobs/'+ident);assert results['recovery']['status']=='interrupted';time.sleep(1);assert api('/api/v1/jobs/'+ident)['status']=='interrupted'
 assert hashes=={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in central};results['central_files_unchanged']=True;save()
finally:
 stop()
 assert folder.resolve().parent==(P/'features').resolve()
 for name in ('backend.py','feature.json'):(folder/name).unlink()
 # Remove only this owned fixture's generated Python cache.
 cache=folder/'__pycache__'
 if cache.exists():shutil.rmtree(cache)
 folder.rmdir();start()
chat=api('/api/chats',{'preset':'general'});results['chat_id']=chat['id'];holder={}
def generate():
 try:holder['result']=api('/api/chat',{'chat_id':chat['id'],'content':'Stage 5 QA: 数字1から20まで、各数字に短い説明をつけて日本語で列挙してください。','max_tokens':256})
 except Exception as exc:holder['error']=str(exc)
thread=threading.Thread(target=generate);thread.start();samples=[]
while thread.is_alive():
 began=time.perf_counter();state=api('/api/status');elapsed=time.perf_counter()-began
 samples.append({'seconds':elapsed,'lease_count':state['lease_count'],'busy':state['busy']});time.sleep(.1)
thread.join();assert 'error' not in holder,holder;assert holder['result']['answer'];assert any(s['lease_count']==1 and s['busy'] for s in samples)
assert max(s['seconds'] for s in samples)<1, samples
results['chat_meta']=holder['result']['meta'];results['status_during_inference']=samples;results['release']=api('/api/stop',{});save();print('LIVE CANCEL / RESTART / CHAT LEASE / STATUS PASSED',flush=True)
