"""Local HTTP checks. Records use an isolated SQLite DB; no AI model downloads."""
from data_fixture import migrate
import base64, io, json, sys, tempfile, time, urllib.error, urllib.request, zipfile
from pathlib import Path
from PIL import Image, ImageDraw
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/'webui'))
import prompt_library as library
checks={}
def record(k,v):
    checks[k]=v;(P/'results/utility-tests.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8');print(k,flush=True)
def api(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8765'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
def read(url):
    with urllib.request.urlopen('http://127.0.0.1:8765'+url) as r:return r.read()
def run(body):
    job=api('/api/images/process',body);began=time.monotonic()
    while job['status'] in ('running','queued'):
        assert time.monotonic()-began<120;time.sleep(.2);job=api('/api/images/job/'+job['id'])
    assert job['status']=='complete',job
    return job
assert api('/api/status')['bonsai']=='OFF'
im=Image.new('RGBA',(320,180),(255,0,0,0));draw=ImageDraw.Draw(im);draw.rectangle((80,30,240,150),fill=(10,100,220,255));b=io.BytesIO();im.save(b,format='PNG');raw=b.getvalue()
(P/'tests/utility-alpha.png').write_bytes(raw)
image=api('/api/images/upload',{'name':'utility-alpha.png','data':base64.b64encode(raw).decode()});assert image['alpha'] and image['width']==320;record('original_alpha_preserved',image)
job=run({'ids':[image['id']],'operation':'resize','width':160,'height':160,'aspect_lock':True});out=job['outputs'][0];assert out['output_resolution']==[160,90];record('aspect_resize',job)
job=run({'ids':[image['id']],'operation':'crop','crop':[.25,0,.5,1]});assert job['outputs'][0]['output_resolution']==[160,180];record('crop',job)
formats=api('/api/utilities/info')['images']['formats']
for fmt in formats:
    job=run({'ids':[image['id']],'operation':'convert','format':fmt,'quality':92,'background':'#00ff00'})
    pic=Image.open(io.BytesIO(read(job['outputs'][0]['url'])));assert pic.size==(320,180)
    if fmt=='JPEG':assert pic.getpixel((0,0))[1]>240
    elif fmt=='PNG':assert pic.convert('RGBA').getpixel((0,0))[3]==0
    record('convert_'+fmt,job)
job=run({'ids':[image['id']]*20,'operation':'resize','width':64,'height':64,'aspect_lock':False});archive=zipfile.ZipFile(io.BytesIO(read(job['zip_url'])));assert len(archive.namelist())==20 and all(o['output_resolution']==[64,64] for o in job['outputs']);record('batch20_zip',{'job':job['id'],'outputs':20,'seconds':job['seconds']})
for operation,model in [('background','birefnet-general')]:
    try:api('/api/images/process',{'ids':[image['id']],'operation':operation,'model':model});record(operation,'Model present; queued')
    except urllib.error.HTTPError as e:assert e.code==400;record(operation+'_missing',e.read().decode())
for invalid in [{'ids':[image['id']],'operation':'resize','width':99999,'height':99999},{'ids':[image['id']]*21,'operation':'convert'}]:
    try:api('/api/images/process',invalid);raise AssertionError('Accepted invalid input')
    except urllib.error.HTTPError as e:assert e.code==400
record('limits',True)
assert api('/api/status')['bonsai']=='OFF';record('cpu_utilities_bonsai_off',True)
with tempfile.TemporaryDirectory(prefix='maru-library-test-') as temp:
    library.DATA=Path(temp);library.DB=Path(temp)/'test.db';library.ASSETS=Path(temp)/'assets';migrate(library.DB);library.init()
    ref=library.reference({'data':base64.b64encode(raw).decode()})
    source=dict(title='QA Princess',type='Image',model='Custom Model',text_encoders=['CLIP','T5'],prompt='blue castle',negative_prompt='noise',memo='memo-key',tags=['castle','night'],reference=ref['reference'])
    r=library.save(source);original=dict(r);r['prompt']='golden castle';r=library.save(r);assert r['version']==2
    try:library.save(original);raise AssertionError('Stale save accepted')
    except ValueError:pass
    for q in ('QA Princess','Custom Model','CLIP','golden','noise','memo-key','night'):assert len(library.search({'query':q})['records'])==1
    assert not library.search({'type':'Video'})['records'];assert library.search({'tag':'castle','text_encoder':'T5'})['records']
    duplicated=library.action({'action':'duplicate','id':r['id']});assert duplicated['id']!=r['id'] and duplicated['version']==1
    favorite=library.action({'action':'favorite','id':r['id'],'favorite':True});assert library.search({})['records'][0]['id']==r['id']
    backup=library.export({'ids':[r['id']]});assert len(backup['history'][r['id']])==3
    result=library.import_backup({'backup':backup});assert result['imported']==1
    assert len(library.search({})['records'])==3
    # Reopen the same DB; latest content and assets survive process-style reconnection.
    library.init();assert library.get(r['id'])['prompt']=='golden castle'
    record('library_crud_filters_versions_reference_json_roundtrip',True)
for url in ('http://127.0.0.1/','https://instagram.com.evil.example/p/test','https://www.instagram.com/accounts/login/'):
    try:api('/api/downloader',{'action':'inspect','url':url});raise AssertionError('URL accepted')
    except urllib.error.HTTPError as e:assert e.code==400
record('downloader_url_validation',True)
record('final',api('/api/status'))
print('UTILITY CHECKS PASSED',flush=True)
