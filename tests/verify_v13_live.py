"""Verify the sample saved by the browser workflow, without loading Bonsai."""
import hashlib,json,urllib.request
from pathlib import Path
P=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(P/'webui'))
from backend.services.storage import storage
def api(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8765'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
before=api('/api/status');assert before['bonsai']=='OFF'
records=api('/api/library',{'action':'search','query':'QA v1.3'})['records'];assert len(records)==1;r=records[0]
assert r['model_type']=='Krea2' and r['model']=='' and r['text_encoders']==[]
assert r['prompt'].endswith('User edit: retain generous white space.') and r['analysis'] and r['tags']
folder=storage.root('prompt_assets');source=next(a for a in r['assets'] if a['role']=='source_image')
assert hashlib.sha256((folder/source['path']).read_bytes()).hexdigest()==r['metadata']['source_sha256']
assert (folder/r['reference']).is_file()
scores=next(a for a in r['assets'] if a['role']=='wd14_scores')
with urllib.request.urlopen('http://127.0.0.1:8765/api/library/asset/'+scores['path']) as response:assert json.load(response)['scores']
job=api('/api/workbench/jobs/'+r['metadata']['job_id']);assert job['prompts']['krea2']['used_vision']
request=dict(action='studio-save',job_id=job['id'],target='krea2',selected_tags=r['tags'],prompt=r['prompt'],record={'title':r['title']},output_kind='prompt')
assert api('/api/library',request)['possible_duplicate']==[r['id']]
draft=api('/api/library',dict(request,action='studio-draft'))['record'];assert draft['metadata']['prompt_type']=='natural'
export=api('/api/library',{'action':'export','ids':[r['id']]});assert export['schema_version']==2 and len(export['assets'])==3
after=api('/api/status');assert after['bonsai']=='OFF' and not after['server_pid']
result=dict(version=after['version'],job_id=job['id'],record_id=r['id'],model_type=r['model_type'],manual_edit_preserved=True,
    source_bytes_hash_matched=True,reference_exists=True,raw_wd14_readable=True,duplicate_warning=True,
    live_generation_seconds=job['prompts']['krea2']['total_pipeline_seconds'],wd14_metrics=job['tags']['metrics'],
    browser_checks=['Upload','WD14','Krea2 Vision + prompt','manual edit','save dialog','save Bonsai OFF','open record','copy clipboard exact','edit and save v2','search'],
    synthetic_browser_checks=['image preview','video playback H264 MP4','mixed selected 2 of 3','download all 3','Bonsai OFF'],
    instagram_live_posts='Not tested: no public test URLs supplied. Synthetic tests do not verify Instagram availability.',before=before,after=after)
(P/'results/v13-live-tests.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ('before','after','wd14_metrics')},ensure_ascii=False,indent=2))
