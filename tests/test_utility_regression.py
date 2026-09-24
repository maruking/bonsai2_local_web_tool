"""Verify local VRAM guard, unchanged chat/WD14 APIs and downloader error contract."""
import json, sys, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
import image_tools, media_downloader
checks={}
def api(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8765'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
def save(k,v):
    checks[k]=v;(P/'results/utility-regression.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8');print(k,flush=True)
ident=json.loads((P/'results/utility-tests.json').read_text(encoding='utf-8'))['original_alpha_preserved']['id']
cfg=image_tools.config();cfg['gpu_free_floor_mib']=999999
with patch.object(image_tools,'config',return_value=cfg):
    try:image_tools.submit({'operation':'upscale','model':'realesrgan-x4plus','ids':[ident]},None);raise AssertionError('Low VRAM accepted')
    except ValueError as e:assert 'VRAM' in str(e);save('insufficient_vram_rejected',str(e))
with patch.object(media_downloader.subprocess,'run',return_value=type('Failure',(),{'returncode':1})()):
    try:media_downloader.inspect('https://www.instagram.com/p/test123/');raise AssertionError('Expected error')
    except ValueError as e:assert '取得できません' in str(e);save('instagram_unavailable_message',str(e))
job=json.loads((P/'results/workbench-tests.json').read_text(encoding='utf-8'))['checks']['image_job']
tags=api('/api/workbench/action',{'action':'tags','job_id':job});assert tags['result']['metrics']['provider']==['CPUExecutionProvider'];save('wd14_existing',True)
try:
    chat=api('/api/chats',{'preset':'general'})
    result=api('/api/chat',{'chat_id':chat['id'],'content':'動作確認です。「動作確認OK」と短く答えてください。','max_tokens':32,'temperature':0})
    assert 'OK' in result['answer'];save('existing_chat',{'answer':result['answer'],'meta':result['meta']})
finally:save('release',api('/api/stop',{}))
save('final',api('/api/status'))
print('REGRESSION CHECKS PASSED',flush=True)
