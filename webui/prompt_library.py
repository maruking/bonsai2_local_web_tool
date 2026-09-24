"""SQLite prompt records; optimistic edits, immutable versions, portable JSON backups."""
import base64
import datetime as dt
import io
import json
from pathlib import Path
import re
import uuid
import shutil
from contextlib import contextmanager
from PIL import Image, ImageOps
from backend.services import uploads
from backend.services.assets import for_legacy

def assets_service():return for_legacy(DB, prompt_assets=ASSETS)

from backend.services.database import DatabaseFactory
from backend.services.storage import storage
from backend.repositories.prompt_library import PromptRepository

def repository():return PromptRepository(DatabaseFactory(DB))


ROOT=Path(__file__).resolve().parents[3]
DATA=storage.root('shared_data')
DB=DATA/'maru_workbench.db'
ASSETS=storage.root('prompt_assets')
FIELDS=('title','type','model','text_encoders','prompt','negative_prompt','memo','tags','favorite','reference')
EXTRA={'model_type':'','analysis':'','metadata':{},'assets':[]}
JSON_FIELDS=('tags','text_encoders','metadata','assets')
ASSET_NAME=r'[a-f0-9]{32}\.(?:png|jpg|jpeg|webp|json|txt|mp4|webm|mov)'
def connect():
    return DatabaseFactory(DB).connect()

def init():
    ASSETS.mkdir(parents=True,exist_ok=True)
    from backend.services.migrations import MigrationRunner, discover
    from backend.services.storage import PROJECT
    MigrationRunner(DatabaseFactory(DB), discover(PROJECT, {'prompt_library'})).require_current()

def decode(row):
    r=dict(row)
    for k in JSON_FIELDS:r[k]=json.loads(r[k])
    r['favorite']=bool(r['favorite'])
    return r
def get(ident,con=None):
    if con is None:
        with repository().session() as db:return get(ident,db)
    row=con.get_prompt((ident,)).fetchone()
    if not row:raise ValueError('Prompt not found')
    return decode(row)
def clean(body):
    r={}
    for k,limit in [('title',200),('type',5),('model',200),('prompt',40000),('negative_prompt',20000),('memo',10000)]:
        val=body.get(k,'Image' if k=='type' else '')
        if not isinstance(val,str) or len(val)>limit:raise ValueError('Invalid '+k)
        r[k]=val if k in ('prompt','negative_prompt','memo') else val.strip()
    if not r['title'] or r['type'] not in ('Image','Video'):raise ValueError('Title and Image/Video type required')
    for k in ('tags','text_encoders'):
        val=body.get(k,[])
        if not isinstance(val,list) or len(val)>100 or any(not isinstance(v,str) or len(v)>100 for v in val):raise ValueError('Invalid '+k)
        r[k]=list(dict.fromkeys(v.strip() for v in val if v.strip()))
    r['favorite']=bool(body.get('favorite',False))
    ref=body.get('reference') or None
    if ref and (not re.fullmatch(r'[a-f0-9]{32}\.png',str(ref)) or not (ASSETS/ref).is_file()):raise ValueError('Reference image not found')
    r['reference']=ref
    for key,default in EXTRA.items():
        val=body.get(key,default)
        if not isinstance(val,type(default)) or len(json.dumps(val))>150000:raise ValueError('Invalid '+key)
        r[key]=val
    if len(r['model_type'])>200:raise ValueError('Invalid model_type')
    for item in r['assets']:
        if not isinstance(item,dict) or not re.fullmatch(ASSET_NAME,str(item.get('path',''))) or not (ASSETS/item['path']).is_file():raise ValueError('Missing managed asset')
        if item.get('role') not in ('source_image','reference_image','wd14_scores','source_text','first_frame','last_frame','reference_video','generated_video'):raise ValueError('Invalid asset role')
    return r
def write(con,record):
    con.write_record(record)

def save(body):
    r=clean(body);now=dt.datetime.now(dt.timezone.utc).isoformat()
    with repository().session() as con:
        con.begin_write()
        if body.get('id'):
            old=get(body['id'],con)
            if body.get('version')!=old['version']:raise ValueError('他の編集で更新されています。再読込してください。')
            if old['reference']!=r['reference']:
                r['assets']=[a for a in r['assets'] if a.get('role')!='reference_image']
                if r['reference']:r['assets'].append({'role':'reference_image','path':r['reference']})
            r.update(id=old['id'],created_at=old['created_at'],version=old['version']+1)
        else:r.update(id=uuid.uuid4().hex,created_at=now,version=1)
        r['updated_at']=now;write(con,r)
    return r
def search(body):
    # Parameter binding + literal substring search; all user-visible fields are included.
    with repository().session() as con:rows=[decode(r) for r in con.list_prompts()]
    q=str(body.get('query','')).casefold()
    result=[]
    for r in rows:
        if q and q not in '\n'.join(str(r[k]) for k in (*FIELDS,'model_type','analysis') if k not in ('reference','favorite')).casefold():continue
        if any(body.get(k) and body[k]!=r[k] for k in ('type','model')):continue
        if body.get('tag') and body['tag'] not in r['tags']:continue
        if body.get('text_encoder') and body['text_encoder'] not in r['text_encoders']:continue
        result.append(r)
    offset=max(0,int(body.get('offset',0)));limit=int(body.get('limit',-1))
    result=result[offset:] if limit<0 else result[offset:offset+limit]
    return {'records':result,'suggestions':{'models':sorted({r['model'] for r in rows if r['model']}),
        'tags':sorted({t for r in rows for t in r['tags']}),'text_encoders':sorted({t for r in rows for t in r['text_encoders']})}}
def reference(body):
    raw=uploads.decode_base64(body.get('data',''),8*1024**2)
    preview=uploads.preview(raw,uploads.UploadPolicy(8*1024**2,20_000_000))
    asset=assets_service().store_asset(preview,'prompt_assets','.png',source='prompt_library',role='reference_image',kind='derived')
    return {'reference':asset['relative_path'],'url':'/api/library/asset/'+asset['relative_path']}

def export(body):
    records=search({})['records'];ids=body.get('ids')
    if ids is not None:
        if not isinstance(ids,list):raise ValueError('ids must be an array')
        records=[r for r in records if r['id'] in ids]
    refs={r['reference'] for r in records if r['reference']}
    with repository().session() as con:
        history={r['id']:[json.loads(v[0]) for v in con.versions_ascending((r['id'],))] for r in records}
    refs.update(v['reference'] for versions in history.values() for v in versions if v.get('reference'))
    refs.update(a['path'] for r in records for a in r['assets'])
    refs.update(a['path'] for versions in history.values() for v in versions for a in v.get('assets',[]))
    # Normalize historical v1 records for portable v2 backups.
    history={k:[dict(EXTRA,**v) for v in versions] for k,versions in history.items()}
    if sum((ASSETS/f).stat().st_size for f in refs)>12*1024**2:raise ValueError('画像を含むExportが大きすぎます。Recordを分けてExportしてください。')
    result={'format':'maru-prompt-library','schema_version':2,'records':records,'history':history,
            'assets':{f:base64.b64encode((ASSETS/f).read_bytes()).decode() for f in refs}}
    if len(json.dumps(result).encode())>20*1024**2:raise ValueError('Export exceeds 20 MiB; select fewer records')
    return result
def import_backup(body):
    backup=body.get('backup',{})
    if not isinstance(backup,dict) or backup.get('format')!='maru-prompt-library' or backup.get('schema_version') not in (1,2):raise ValueError('Unsupported backup format')
    records=backup.get('records');assets=backup.get('assets',{})
    if not isinstance(records,list) or len(records)>1000 or not isinstance(assets,dict) or len(assets)>1000 or not isinstance(backup.get('history',{}),dict):raise ValueError('Import limit exceeded')
    if not all(isinstance(r,dict) for r in records):raise ValueError('Invalid record')
    # Validate every record before touching the database. Imports always create new IDs.
    remap={}
    total=0
    for name,data in assets.items():
        if not re.fullmatch(ASSET_NAME,name):raise ValueError('Invalid asset name')
        raw=base64.b64decode(data,validate=True);total+=len(raw)
        if total>12*1024**2:raise ValueError('Asset import exceeds 12 MiB')
        target=uuid.uuid4().hex+Path(name).suffix
        assets_service().store_asset(raw,'prompt_assets',Path(target).suffix,relative_path=target,source='library_import',role='imported');remap[name]=target
    prepared=[];now=dt.datetime.now(dt.timezone.utc).isoformat()
    for source in records:
        ident=uuid.uuid4().hex
        versions=backup.get('history',{}).get(source.get('id'),[source])
        if not isinstance(versions,list) or not 1<=len(versions)<=1000:raise ValueError('Invalid history')
        if versions[-1]!=source:raise ValueError('Latest history differs from record')
        for index,v in enumerate(versions,1):
            v=dict(v);ref=v.get('reference')
            if ref and ref not in remap:raise ValueError('Backup is missing a reference image')
            v['reference']=remap.get(ref)
            v['assets']=[dict(a,path=remap[a['path']]) for a in v.get('assets',[])]
            r=clean(v)
            r.update(id=ident,version=index,created_at=str(source.get('created_at',now))[:100],updated_at=str(v.get('updated_at',now))[:100]);prepared.append(r)
    with repository().session() as con:
        for r in prepared:write(con,r)
    return {'imported':len(records),'policy':'New IDs; existing records unchanged'}
def action(body):
    op=body.get('action')
    if op in ('studio-draft','studio-save'):return studio(body,op=='studio-save')
    if op=='search':return search(body)
    if op=='get':return get(body.get('id'))
    if op=='save':return save(body.get('record',{}))
    if op=='reference':return reference(body)
    if op=='export':return export(body)
    if op=='import':return import_backup(body)
    if op=='history':
        get(body.get('id'))
        with repository().session() as con:return [json.loads(r[0]) for r in con.versions_descending((body['id'],))]
    if op in ('favorite','duplicate'):
        record=get(body.get('id'))
        if op=='favorite':record['favorite']=bool(body.get('favorite'))
        else:record.pop('id');record['title']=(record['title']+' (copy)')[:200]
        return save(record)
    raise ValueError('Unknown library operation')
def asset(path):
    import mimetypes
    match=re.fullmatch(r'/api/library/asset/('+ASSET_NAME+')',path)
    if match and (ASSETS/match[1]).is_file():return (ASSETS/match[1]).read_bytes(),mimetypes.guess_type(match[1])[0] or 'application/octet-stream'

def studio(body,commit=False):
    from backend.public import workbench
    job=workbench.get_job(body.get('job_id'))
    target=body.get('target','');labels={'sdxl':'SDXL','pony':'Pony','flux':'FLUX','krea2':'Krea2','generic':'Generic'}
    if target not in labels:raise ValueError('Unknown target model')
    selected=body.get('selected_tags',[])
    draft=dict(title=(labels[target]+' - '+(', '.join(selected[:3]) or job['name']))[:200],type='Image',model_type=labels[target],
        prompt=body.get('prompt',''),tags=selected,analysis='\n\n'.join(a.get('output','') for a in job.get('analyses',[])))
    metadata=dict(source='Prompt Studio',job_id=job['id'],original_filename=job['name'],source_sha256=job['sha256'],source_created_at=job['created_at'],
        details=job['details'],generation_type=body.get('output_kind',''),prompt_type=workbench.presets()[target]['style'],target=target,wd14_selected_tags=selected,wd14_tags=job.get('tags'))
    details=job['details']
    if details.get('height'):metadata['aspect_ratio']=details['width']/details['height']
    draft['metadata']=metadata
    if not commit:return {'record':draft,'preview':job.get('preview')}
    edited=body.get('record',{});draft.update({k:v for k,v in edited.items() if k in (*FIELDS,'model_type','analysis')})
    if not draft.get('title'):draft['title']=(labels[target]+' - '+job['name'])[:200]
    matches=[r['id'] for r in search({})['records'] if r['prompt']==draft['prompt'] and r['metadata'].get('source_sha256')==job['sha256']]
    if matches and not body.get('allow_duplicate'):return {'possible_duplicate':matches}
    draft['metadata']['wd14_selected_tags']=draft['tags']
    import prompt_assets
    return {'record':prompt_assets.save_with_job(draft,job)}
