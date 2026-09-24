"""Explicit local Stage 6 integration, synthetic sources outside user archive."""
import json,time,urllib.request,hashlib
from pathlib import Path
P=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8765';report={}
def api(path,body=None):
 req=urllib.request.Request(BASE+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=180) as r:return json.load(r)
def save(): (P/'results/stage6-live.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
def job(op,body):return api('/api/v1/jobs',{'feature_id':'chat_archive_rag','operation_id':op,'input':body})['id']
def wait(ident):
 for _ in range(600):
  j=api('/api/v1/jobs/'+ident)
  if j['status'] in ('succeeded','failed','cancelled','interrupted'):
   assert j['status']=='succeeded',j
   return j
  if j['status']=='running':report.setdefault('runtime_samples',[]).append(api('/api/v1/runtime'))
  time.sleep(.5)
 raise AssertionError('Job timeout')
if __name__=='__main__':
 folder=P/'results/stage6-rag-fixtures';folder.mkdir(exist_ok=True)
 docs={'h3.md':'---\ntitle: Stage 6 QA H3 Face Refine\ndate: 2026-09-24\n---\n# H3 Face Refine\n\nUser:\nH3 Face Refineで何を比較しますか？\n\nAssistant:\nこれは合成検証資料です。顔補正の強度0.25と0.35を比較する計画です。実施結果はまだありません。MiniMaxH3 Krea2 Bonsai。','tower.md':'# Stage 6 QA TowerManager\n\n合成検証資料です。TowerManagerはVRAM Lease解放後に停止する方針です。\n\n```html\n<script>window.stage6Unsafe=true</script>\n```'}
 for name,value in docs.items():(folder/name).write_text(value,encoding='utf-8')
 hashes={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in docs}
 cfg=api('/api/chat_archive_rag',{'action':'settings'});report['original_folders']=cfg['folders'];save()
 api('/api/chat_archive_rag',{'action':'settings','folders':cfg['folders']+[{'id':'stage6qa','path':str(folder),'collection':'Stage 6 QA'}]})
 report['index']=wait(job('rag_index',{}));report['unchanged']=wait(job('rag_index',{}));save()
 report['search']={}
 for query in ['MiniMaxH3','Face Refine','顔補正','TowerManager','Krea2','Bonsai']:
  report['search'][query]=api('/api/chat_archive_rag',{'action':'search','query':query,'filters':{'collection':'Stage 6 QA'}})
  assert report['search'][query]['items'],query
 report['ask']=wait(job('ask_archive',{'query':'以前H3 Face Refineについて何を検討した？','filters':{'collection':'Stage 6 QA'}}));save()
 report['no_evidence']=wait(job('ask_archive',{'query':'XylophoneUnrecorded98765','filters':{'collection':'Stage 6 QA'}}));save()
 assert hashes=={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in docs}
 assert report['ask']['result']['sources'] and report['ask']['result']['model_used']
 assert not report['no_evidence']['result']['model_used']
 report['source_bytes_unchanged']=True;save()
 api('/api/chat_archive_rag',{'action':'settings','folders':cfg['folders']});wait(job('rag_index',{}))
 print('STAGE 6 LIVE COMPLETE',flush=True)
