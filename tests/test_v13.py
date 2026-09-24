"""Library migration/assets and downloader mixed media/range regression. CDN is mocked."""
from data_fixture import migrate
import base64,io,json,sqlite3,sys,tempfile,time,threading,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
from PIL import Image
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
import prompt_library as lib,workbench as wb,media_downloader as md
import http.server
from types import SimpleNamespace
from backend.bootstrap import build_application
from backend.core.registry import Registry
from backend.transport.http import Handler
checks={}
def check(key):checks[key]=True;print(key,flush=True)
with tempfile.TemporaryDirectory(prefix='maru-v13-') as tmp:
    root=Path(tmp);lib.DATA=root;lib.DB=root/'old.db';lib.ASSETS=root/'assets';wb.JOBS=root/'jobs';wb.ASSET_DB=lib.DB;md.ASSET_DB=lib.DB
    # Reproduce the actual pre-upgrade schema + legacy version history.
    old=dict(id='a'*32,title='Legacy',type='Image',model='FLUX',text_encoders=[],prompt='old',negative_prompt='',memo='',tags=[],favorite=False,reference=None,created_at='2026',updated_at='2026',version=1)
    with sqlite3.connect(lib.DB) as c:
        c.execute('CREATE TABLE prompts(id TEXT PRIMARY KEY,title TEXT,type TEXT,model TEXT,text_encoders TEXT,prompt TEXT,negative_prompt TEXT,memo TEXT,tags TEXT,favorite INTEGER,reference TEXT,created_at TEXT,updated_at TEXT,version INTEGER)')
        v=dict(old);v['text_encoders']='[]';v['tags']='[]';c.execute('INSERT INTO prompts VALUES('+','.join('?' for _ in v)+')',list(v.values()))
        c.execute('CREATE TABLE prompt_versions(id TEXT,version INTEGER,record TEXT,PRIMARY KEY(id,version))');c.execute('INSERT INTO prompt_versions VALUES(?,?,?)',(old['id'],1,json.dumps(old)))
    c.close()
    migrate(lib.DB)
    lib.init();assert lib.get(old['id'])['model']=='FLUX' and lib.get(old['id'])['model_type']==''
    assert (root/'old.before.db').is_file();lib.import_backup({'backup':lib.export({'ids':[old['id']]})});check('legacy_migration_backup_and_export_roundtrip')
    b=io.BytesIO();Image.new('RGB',(320,180),'blue').save(b,'PNG');raw=b.getvalue()
    job=wb.upload({'name':'test-source.png','data':base64.b64encode(raw).decode()})
    job['analyses']=[{'output':'Blue rectangle'}];wb.save_job(job)
    (wb.job_dir(job['id'])/'wd14-raw.json').write_text('{"scores":[{"tag":"blue","confidence":0.9}]}')
    request=dict(job_id=job['id'],target='krea2',selected_tags=['blue'],prompt='  manually edited prompt\n',output_kind='prompt')
    draft=lib.studio(request)['record'];assert draft['model_type']=='Krea2' and not draft.get('model')
    r=lib.studio(dict(request,record=draft),True)['record'];assert r['prompt']==request['prompt'];assert r['analysis']=='Blue rectangle'
    source=next(a for a in r['assets'] if a['role']=='source_image');assert (lib.ASSETS/source['path']).read_bytes()==raw
    assert lib.studio(dict(request,record=draft),True)['possible_duplicate']==[r['id']]
    assert lib.studio(dict(request,record=draft,allow_duplicate=True),True)['record']['id']!=r['id']
    (wb.job_dir(job['id'])/'original.png').unlink();assert (lib.ASSETS/source['path']).read_bytes()==raw
    backup=lib.export({'ids':[r['id']]});lib.import_backup({'backup':backup});assert lib.search({'query':'Krea2'})['records']
    r['memo']='offline edit';r=lib.save(r);assert r['metadata']['source_sha256']==job['sha256'];assert r['version']==2
    check('edited_prompt_assets_raw_tags_duplicate_and_roundtrip')
    # Exercise unmodified byte transfer with image/video/mixed selection and sidecars.
    video=(P/'tests/preview-fixture.mp4').read_bytes()
    class Response:
        is_redirect=False
        def __init__(self,url):self.raw=video if url.endswith('.mp4') else raw;self.headers={'Content-Type':'video/mp4' if url.endswith('.mp4') else 'image/png'}
        def raise_for_status(self):pass
        def iter_content(self,size):yield self.raw
        def close(self):pass
    class Session:
        def get(self,url,**kwargs):return Response(url)
        def close(self):pass
    md.CACHE['test']=dict(queried_at=time.time(),shortcode='testcode',source_url='https://www.instagram.com/p/testcode/',post_id='123',media=[{'type':'Image','url':'https://x.cdninstagram.com/a.png'},{'type':'Video','url':'https://x.cdninstagram.com/b.mp4','duration':2},{'type':'Image','url':'https://x.cdninstagram.com/c.png'}])
    cfg={'instagram_download_directory':str(root/'downloads'),'instagram_max_media_bytes':250*1024**2}
    with patch.object(md,'config',return_value=cfg),patch.object(md,'validate_media'),patch.object(md.requests,'Session',Session):
        r=md.save({'id':'test','indices':[0,1]});assert len(r['saved'])==2
        for i,item in enumerate(r['saved']):
            path=Path(item['path']);assert path.read_bytes()==(video if i else raw)
            side=json.loads(path.with_suffix(path.suffix+'.json').read_text());assert side['media_index']==i+1 and not side['reencoded'] and side['source_url']
        assert len(md.save({'id':'test','all':True})['saved'])==3
        md.PREVIEWS=root/'preview';r=md.action({'action':'preview','id':'test','indices':[1]});preview=r['saved'][0]['url']
    check('mock_cdn_selected_all_original_bytes_sidecars_preview')
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
    overrides={json.loads(f.read_text(encoding='utf-8'))['id']:False for f in (P/'features').glob('*/feature.json')}
    overrides['media_downloader']=True
    server.application=build_application(runtime=SimpleNamespace(active=lambda:False), initialize=False,
        registry=Registry(P,overrides=overrides).discover())
    with patch.object(Handler,'allowed',return_value=True):
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'+preview
        for value,start,end in [('bytes=0-31',0,32),('bytes=-20',len(video)-20,len(video)),('bytes=32-',32,len(video))]:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Range':value})) as res:assert res.status==206 and res.read()==video[start:end]
        try:urllib.request.urlopen(urllib.request.Request(url,headers={'Range':'bytes=9999999-'}));raise AssertionError('Range accepted')
        except urllib.error.HTTPError as e:assert e.code==416
        server.shutdown();server.server_close()
    check('video_http_range_seek_206_and_416')
(P/'results/v13-unit-tests.json').write_text(json.dumps(checks,indent=2))
