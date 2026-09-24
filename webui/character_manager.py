"""Character source of truth. Metadata operations use CPU and the existing Workbench DB."""
import base64
import datetime as dt
import io
import json
import re
import shutil
import uuid
from collections import Counter
from pathlib import Path
from PIL import Image, ImageOps
import prompt_library
import workbench

ROOT=Path(__file__).resolve().parents[3]
ASSETS=ROOT/'data/characters'
DB=prompt_library.DB
TYPES=('ORIGINAL','CHARACTER_SHEET','SYNTHETIC','GENERATED_RESULT','OTHER')
ANGLES=('FRONT','LEFT_45','RIGHT_45','LEFT_PROFILE','RIGHT_PROFILE','BACK','UNKNOWN')
FRAMES=('FACE','HEAD_SHOULDERS','BUST','UPPER_BODY','COWBOY','FULL_BODY','BACK_FULL_BODY','OTHER')
SOURCES=('ORIGINAL','CHARACTER_SHEET','SYNTHETIC','USER_DEFINED','INFERRED')
TARGETS=('sdxl','pony','flux','krea2','generic')
METHODS=('FLUX Multi Reference','Qwen Image Edit','FLUX Klein Edit','PuLID Flux','InstantID SDXL','Character LoRA','ControlNet / OpenPose','Prompt Only')
SLOTS=[('Face Front','view','FRONT','FACE'),('Face Left 45','view','LEFT_45','FACE'),('Face Right 45','view','RIGHT_45','FACE'),('Face Left Profile','view','LEFT_PROFILE','FACE'),('Face Right Profile','view','RIGHT_PROFILE','FACE'),('Bust','frame','BUST',None),('Cowboy','frame','COWBOY',None),('Full Body','frame','FULL_BODY',None),('Back View','view','BACK',None),('Clothing Front','clothing','FRONT',None),('Clothing Side','clothing','SIDE',None),('Clothing Back','clothing','BACK',None)]

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def ident(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-f0-9]{32}',value):raise ValueError('Invalid ID')
    return value
def cleantext(value,limit=2000):
    if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid text')
    return value.strip()
def init():
    ASSETS.mkdir(parents=True,exist_ok=True)
    prompt_library.init()
    with prompt_library.connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS characters(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,
          tags TEXT NOT NULL,notes TEXT NOT NULL,main_reference_id TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS character_attributes(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,category TEXT NOT NULL,
          name TEXT NOT NULL,value TEXT NOT NULL,lock_state TEXT NOT NULL,confidence REAL,source TEXT NOT NULL,
          updated_at TEXT NOT NULL,FOREIGN KEY(character_id) REFERENCES characters(id));
        CREATE INDEX IF NOT EXISTS character_attributes_owner ON character_attributes(character_id);
        CREATE TABLE IF NOT EXISTS character_references(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,type TEXT NOT NULL,
          view_angle TEXT NOT NULL,framing TEXT NOT NULL,body_coverage TEXT NOT NULL,expression TEXT NOT NULL,
          clothing TEXT NOT NULL,source_workflow TEXT NOT NULL,source_model TEXT NOT NULL,prompt TEXT NOT NULL,
          notes TEXT NOT NULL,filename TEXT NOT NULL,asset TEXT NOT NULL,width INTEGER NOT NULL,height INTEGER NOT NULL,
          dataset_include INTEGER NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(character_id) REFERENCES characters(id));
        CREATE INDEX IF NOT EXISTS character_references_owner ON character_references(character_id);
        CREATE TABLE IF NOT EXISTS character_methods(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,name TEXT NOT NULL,
          kind TEXT NOT NULL,purpose TEXT NOT NULL,workflow TEXT NOT NULL,required_models TEXT NOT NULL,
          properties TEXT NOT NULL,availability TEXT NOT NULL,notes TEXT NOT NULL,
          FOREIGN KEY(character_id) REFERENCES characters(id));
        CREATE TABLE IF NOT EXISTS character_dataset_items(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,
          reference_id TEXT,source_type TEXT NOT NULL,asset TEXT NOT NULL,notes TEXT NOT NULL,
          FOREIGN KEY(character_id) REFERENCES characters(id));
        CREATE TABLE IF NOT EXISTS character_analyses(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,
          reference_id TEXT NOT NULL,candidates TEXT NOT NULL,raw_output TEXT NOT NULL,created_at TEXT NOT NULL,
          FOREIGN KEY(character_id) REFERENCES characters(id));
        ''')
def rowdict(row):return dict(row)
def character(cid,db):
    row=db.execute('SELECT * FROM characters WHERE id=?',(ident(cid),)).fetchone()
    if not row:raise ValueError('Character not found')
    r=rowdict(row);r['tags']=json.loads(r['tags']);return r
def touch(db,cid):db.execute('UPDATE characters SET updated_at=? WHERE id=?',(now(),cid))
def all_for(cid):
    with prompt_library.connect() as db:
        c=character(cid,db)
        c['attributes']=[rowdict(x) for x in db.execute('SELECT * FROM character_attributes WHERE character_id=? ORDER BY category,name',(cid,))]
        c['references']=[rowdict(x) for x in db.execute('SELECT * FROM character_references WHERE character_id=? ORDER BY created_at',(cid,))]
        c['methods']=[dict(rowdict(x),required_models=json.loads(x['required_models']),properties=json.loads(x['properties'])) for x in db.execute('SELECT * FROM character_methods WHERE character_id=? ORDER BY name',(cid,))]
        c['dataset_items']=[rowdict(x) for x in db.execute('SELECT * FROM character_dataset_items WHERE character_id=?',(cid,))]
    c['coverage']=coverage(c['references'])
    c['counts']=dict(Counter(x['type'] for x in c['references']))
    c['dataset_count']=sum(x['dataset_include'] for x in c['references'])+len(c['dataset_items'])
    return c
def list_characters():
    with prompt_library.connect() as db:
        ids=[r[0] for r in db.execute('SELECT id FROM characters ORDER BY updated_at DESC')]
    return [all_for(cid) for cid in ids]

def prompt_relation(cid=None, rid=None):
    """Resolve explicit reference relations and current authoritative LOCK attributes."""
    if rid:
        with prompt_library.connect() as db:
            ref=db.execute('SELECT character_id FROM character_references WHERE id=?',(ident(rid),)).fetchone()
        if not ref:raise ValueError('Reference not found')
        if cid and cid!=ref['character_id']:raise ValueError('Reference belongs to a different character')
        cid=ref['character_id']
    c=all_for(cid) if cid else None
    return dict(character_id=c['id'] if c else None,character_name=c['name'] if c else '',reference_id=rid,
        locked_attributes=[a for a in c['attributes'] if a['lock_state']=='LOCK' and a['value']] if c else [])

def reference_job(cid, rid):
    """Use the common uploader; retain the explicit asset relation, without similarity search."""
    relation=prompt_relation(cid,rid)
    if not rid:raise ValueError('Choose a character reference')
    c=all_for(relation['character_id']);ref=next(r for r in c['references'] if r['id']==rid)
    source=ASSETS/ref['asset']
    job=workbench.upload(dict(name=source.name,data=base64.b64encode(source.read_bytes()).decode()))
    job['character_relation']=relation
    workbench.save_job(job)
    return job
def save_character(body):
    name=cleantext(body.get('name',''),200)
    if not name:raise ValueError('Character name is required')
    tags=body.get('tags',[])
    if not isinstance(tags,list) or len(tags)>100 or any(not isinstance(t,str) or len(t)>100 for t in tags):raise ValueError('Invalid tags')
    desc=cleantext(body.get('description',''),8000);notes=cleantext(body.get('notes',''),8000);stamp=now()
    with prompt_library.connect() as db:
        if body.get('id'):
            cid=ident(body['id']);character(cid,db)
            db.execute('UPDATE characters SET name=?,description=?,tags=?,notes=?,updated_at=? WHERE id=?',(name,desc,json.dumps(tags,ensure_ascii=False),notes,stamp,cid))
        else:
            cid=uuid.uuid4().hex
            db.execute('INSERT INTO characters VALUES(?,?,?,?,?,?,?,?)',(cid,name,desc,json.dumps(tags,ensure_ascii=False),notes,None,stamp,stamp))
            for method in METHODS:
                db.execute('INSERT INTO character_methods VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (uuid.uuid4().hex,cid,method,'','', '', '[]','{}','UNKNOWN',''))
    return all_for(cid)
def attribute(body):
    cid=ident(body.get('character_id'));category=cleantext(body.get('category','OTHER'),100).upper();name=cleantext(body.get('name',''),120)
    if not name:raise ValueError('Attribute name required')
    value=cleantext(body.get('value',''),2000);state=body.get('lock_state','VARIABLE');source=body.get('source','USER_DEFINED')
    if state not in ('LOCK','VARIABLE') or source not in SOURCES:raise ValueError('Invalid state/source')
    confidence=body.get('confidence')
    if confidence is not None and (isinstance(confidence,bool) or not isinstance(confidence,(float,int)) or not 0<=confidence<=1):raise ValueError('Invalid confidence')
    with prompt_library.connect() as db:
        character(cid,db)
        old=db.execute('SELECT id FROM character_attributes WHERE character_id=? AND category=? AND name=? COLLATE NOCASE',(cid,category,name)).fetchone()
        aid=old['id'] if old else uuid.uuid4().hex
        db.execute('INSERT OR REPLACE INTO character_attributes VALUES(?,?,?,?,?,?,?,?,?)',(aid,cid,category,name,value,state,confidence,source,now()))
        touch(db,cid)
    return all_for(cid)
def add_reference(body):
    cid=ident(body.get('character_id'));rtype=body.get('type','ORIGINAL');angle=body.get('view_angle','UNKNOWN');frame=body.get('framing','OTHER')
    if rtype not in TYPES or angle not in ANGLES or frame not in FRAMES:raise ValueError('Invalid reference classification')
    filename=cleantext(body.get('filename',''),240)
    if not filename or any(x in filename for x in '/\\\x00'):raise ValueError('Invalid filename')
    ext=Path(filename).suffix.lower()
    if ext not in ('.png','.jpg','.jpeg','.webp'):raise ValueError('Unsupported image format')
    try:raw=base64.b64decode(body.get('data',''),validate=True)
    except Exception:raise ValueError('Invalid image encoding') from None
    if not 0<len(raw)<=12*1024**2:raise ValueError('Image exceeds 12 MiB')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG','JPEG','WEBP') or im.width*im.height>40_000_000:raise ValueError('Invalid image dimensions')
            im.load();width,height=im.size
    except OSError:raise ValueError('Invalid image') from None
    with prompt_library.connect() as db:character(cid,db)
    group={'ORIGINAL':'original','CHARACTER_SHEET':'sheets','SYNTHETIC':'synthetic','GENERATED_RESULT':'generated','OTHER':'other'}[rtype]
    folder=ASSETS/cid/group;folder.mkdir(parents=True,exist_ok=True);asset=uuid.uuid4().hex+ext;path=folder/asset
    path.write_bytes(raw)
    rid=uuid.uuid4().hex
    fields=[cleantext(body.get(k,''),4000) for k in ('body_coverage','expression','clothing','source_workflow','source_model','prompt','notes')]
    try:
        with prompt_library.connect() as db:
            character(cid,db)
            db.execute('INSERT INTO character_references VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (rid,cid,rtype,angle,frame,*fields,filename,f'{cid}/{group}/{asset}',width,height,1 if body.get('dataset_include') else 0,now()))
            if body.get('main') or not db.execute('SELECT main_reference_id FROM characters WHERE id=?',(cid,)).fetchone()[0]:
                db.execute('UPDATE characters SET main_reference_id=? WHERE id=?',(rid,cid))
            touch(db,cid)
    except Exception:path.unlink(missing_ok=True);raise
    return all_for(cid)
def update_reference(body):
    cid=ident(body.get('character_id'));rid=ident(body.get('id'))
    updates={}
    for k,choices in [('type',TYPES),('view_angle',ANGLES),('framing',FRAMES)]:
        if k in body:
            if body[k] not in choices:raise ValueError('Invalid '+k)
            updates[k]=body[k]
    for k in ('body_coverage','expression','clothing','source_workflow','source_model','prompt','notes'):
        if k in body:updates[k]=cleantext(body[k],4000)
    if 'dataset_include' in body:updates['dataset_include']=1 if body['dataset_include'] else 0
    old_asset=None;new_file=None
    with prompt_library.connect() as db:
        character(cid,db)
        row=db.execute('SELECT * FROM character_references WHERE id=? AND character_id=?',(rid,cid)).fetchone()
        if not row:raise ValueError('Reference not found')
        if updates.get('type') and updates['type']!=row['type']:
            group={'ORIGINAL':'original','CHARACTER_SHEET':'sheets','SYNTHETIC':'synthetic','GENERATED_RESULT':'generated','OTHER':'other'}[updates['type']]
            old_asset=ASSETS/row['asset'];new_file=ASSETS/cid/group/(uuid.uuid4().hex+old_asset.suffix)
            new_file.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old_asset,new_file)
            updates['asset']=f'{cid}/{group}/{new_file.name}'
        try:
            if updates:db.execute('UPDATE character_references SET '+','.join(k+'=?' for k in updates)+' WHERE id=?',(*updates.values(),rid))
        except Exception:
            if new_file:new_file.unlink(missing_ok=True)
            raise
        if body.get('main'):db.execute('UPDATE characters SET main_reference_id=? WHERE id=?',(rid,cid))
        touch(db,cid)
    return all_for(cid)
def coverage(refs):
    cells=[]
    for label,kind,key,face in SLOTS:
        found=[]
        for r in refs:
            if kind=='view' and r['view_angle']!=key:continue
            if kind=='frame' and r['framing']!=key:continue
            if kind=='clothing' and (not r['clothing'] or (key=='SIDE' and r['view_angle'] not in ('LEFT_45','RIGHT_45','LEFT_PROFILE','RIGHT_PROFILE')) or (key!='SIDE' and r['view_angle']!=key)):continue
            if face and r['framing'] not in ('FACE','HEAD_SHOULDERS','BUST'):continue
            found.append(r)
        priority={'ORIGINAL':0,'CHARACTER_SHEET':1,'SYNTHETIC':2,'GENERATED_RESULT':3,'OTHER':4}
        best=min(found,key=lambda r:priority[r['type']]) if found else None
        cells.append({'label':label,'status':best['type'] if best else 'MISSING','reference_id':best['id'] if best else None})
    return {'slots':cells,'present':sum(c['status']!='MISSING' for c in cells),'total':len(cells),
            'percent':round(100*sum(c['status']!='MISSING' for c in cells)/len(cells)),
            'missing':[c['label'] for c in cells if c['status']=='MISSING']}
def method(body):
    cid=ident(body.get('character_id'));name=cleantext(body.get('name',''),200)
    if not name:raise ValueError('Method name required')
    availability=body.get('availability','UNKNOWN')
    if availability not in ('READY','MISSING','UNKNOWN','NOT_REGISTERED'):raise ValueError('Invalid availability')
    models=body.get('required_models',[]);properties=body.get('properties',{})
    if not isinstance(models,list) or not isinstance(properties,dict) or len(json.dumps(models))+len(json.dumps(properties))>20000:raise ValueError('Invalid method metadata')
    with prompt_library.connect() as db:
        character(cid,db)
        old=db.execute('SELECT id FROM character_methods WHERE character_id=? AND name=?',(cid,name)).fetchone();mid=old[0] if old else uuid.uuid4().hex
        db.execute('INSERT OR REPLACE INTO character_methods VALUES(?,?,?,?,?,?,?,?,?,?)',
            (mid,cid,name,cleantext(body.get('kind',''),100),cleantext(body.get('purpose',''),1000),
             cleantext(body.get('workflow',''),500),json.dumps(models),json.dumps(properties),availability,cleantext(body.get('notes',''),2000)))
        touch(db,cid)
    return all_for(cid)
def prepare(body):
    c=all_for(body.get('character_id'));missing=body.get('missing','')
    if missing not in c['coverage']['missing']:raise ValueError('Choose a missing coverage slot')
    locks=[a for a in c['attributes'] if a['lock_state']=='LOCK' and a['value']]
    refs=[r for r in c['references'] if r['type']=='ORIGINAL'][:3]
    available=[m for m in c['methods'] if m['availability']=='READY']
    chosen=available[0] if available else None
    prompt='Generate a '+missing.lower()+' reference for '+c['name']+'. Preserve these locked attributes: '+('; '.join(a['name']+': '+a['value'] for a in locks) or 'none registered')+'. Use the linked original references for identity. Do not treat synthetic references as originals.'
    return {'missing':missing,'character_id':c['id'],'locked_attributes':locks,'reference_ids':[r['id'] for r in refs],
            'method':chosen['name'] if chosen else None,'workflow':chosen['workflow'] if chosen else None,
            'prompt':prompt,'status':'READY method selected' if chosen else 'No method marked READY; choose one in Consistency'}
def make_prompt(body):
    c=all_for(body.get('character_id'));target=body.get('target','krea2')
    if target not in TARGETS:raise ValueError('Invalid target')
    scene=cleantext(body.get('scene',''),2000);action=cleantext(body.get('movement',''),2000)
    clothing=cleantext(body.get('clothing',''),2000);expression=cleantext(body.get('expression',''),1000)
    locks=[a for a in c['attributes'] if a['lock_state']=='LOCK' and a['value']]
    variable=[a for a in c['attributes'] if a['lock_state']=='VARIABLE' and a['value']]
    locked_clothes=[a for a in locks if any(x in a['name'].lower() for x in ('cloth','dress','outfit'))]
    if clothing and locked_clothes:raise ValueError('Clothing is LOCK; remove the override or change the attribute to VARIABLE')
    blocks={'identity':c['name']+'; '+('; '.join(a['name']+': '+a['value'] for a in locks)),
            'scene':scene,'action':action,'clothing':clothing or '; '.join(a['name']+': '+a['value'] for a in variable if any(x in a['name'].lower() for x in ('cloth','dress','outfit'))),
            'expression':expression}
    preset=workbench.presets()[target]
    prompt=', '.join(v for v in blocks.values() if v) if preset['style']=='tags' else '. '.join(v for v in blocks.values() if v)+'.'
    methodname=body.get('method','');linked=next((m for m in c['methods'] if m['name']==methodname),None)
    return {'character_id':c['id'],'character_name':c['name'],'target':target,'model_type':preset['label'],
            'blocks':blocks,'prompt':prompt,'negative_prompt':'','tags':c['tags'],
            'method':linked['name'] if linked else None,'workflow':linked['workflow'] if linked else None,
            'reference_id':c['main_reference_id'],'used_bonsai':False}
def save_prompt(body):
    result=make_prompt(body);c=all_for(result['character_id'])
    ref=next((r for r in c['references'] if r['id']==c['main_reference_id']),None)
    managed=None
    if ref:
        raw=(ASSETS/ref['asset']).read_bytes()
        if len(raw)>8*1024**2:
            with Image.open(io.BytesIO(raw)) as im:
                im=ImageOps.exif_transpose(im);im.thumbnail((1536,1536))
                out=io.BytesIO();im.convert('RGB').save(out,format='JPEG',quality=88);raw=out.getvalue()
        managed=prompt_library.reference({'data':base64.b64encode(raw).decode()})['reference']
    record=dict(title=cleantext(body.get('title') or c['name']+' · '+result['model_type'],200),type='Image',model_type=result['model_type'],
        model='',text_encoders=[],prompt=body.get('prompt') if isinstance(body.get('prompt'),str) else result['prompt'],negative_prompt=body.get('negative_prompt',''),
        memo='',tags=c['tags'],reference=managed,metadata={'source':'Character Manager','character_id':c['id'],'character_name':c['name'],
        'reference_id':result['reference_id'],'consistency_method':result['method'],'workflow':result['workflow']})
    return prompt_library.save(record)
def analyze(body,manager):
    c=all_for(body.get('character_id'));rid=ident(body.get('reference_id') or c['main_reference_id']);ref=next((r for r in c['references'] if r['id']==rid),None)
    if not ref:raise ValueError('Choose a reference image')
    original=ASSETS/ref['asset'];normalized=original.with_suffix('.analysis.png')
    try:
        with Image.open(original) as im:
            im=ImageOps.exif_transpose(im);im.thumbnail((1536,1536));im.convert('RGB').save(normalized)
        system='Inspect this fictional character image. Return only JSON: {"attributes":[{"category":"HAIR","name":"Hair Color","value":"pink","confidence":0.8},...]}. Use FACE, HAIR, EYES, SKIN, BODY, CLOTHING, ACCESSORIES, STYLE. Include visible facts only; do not infer unseen back hair/body. Confidence 0..1. No markdown.'
        result=workbench.completion(manager,'Observe the visible character attributes. Unknown/unseen attributes must be omitted.',system,normalized,max_tokens=800)
    finally:normalized.unlink(missing_ok=True)
    raw=result['output'].strip();candidate=[]
    try:
        parsed=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',raw))
        for a in parsed.get('attributes',[])[:30]:
            if not isinstance(a,dict):continue
            category=cleantext(a.get('category','OTHER'),100).upper();name=cleantext(a.get('name',''),120);value=cleantext(a.get('value',''),2000)
            confidence=a.get('confidence')
            if name and value and isinstance(confidence,(int,float)) and not isinstance(confidence,bool) and 0<=confidence<=1:
                prior=next((v for v in c['attributes'] if v['category']==category and v['name'].casefold()==name.casefold()),None)
                candidate.append({'category':category,'name':name,'value':value,'confidence':confidence,
                    'source':ref['type'] if ref['type'] in SOURCES else 'INFERRED','prior':prior})
    except (ValueError,TypeError,KeyError):pass
    aid=uuid.uuid4().hex
    with prompt_library.connect() as db:db.execute('INSERT INTO character_analyses VALUES(?,?,?,?,?,?)',(aid,c['id'],rid,json.dumps(candidate,ensure_ascii=False),raw,now()))
    return {'analysis_id':aid,'candidates':candidate,'raw_output':raw,'reference_id':rid,'metrics':{k:result.get(k) for k in ('total_seconds','ttft_seconds','peak_gpu_mib')}}
def apply_analysis(body):
    cid=ident(body.get('character_id'));aid=ident(body.get('analysis_id'));chosen=body.get('indices',[])
    with prompt_library.connect() as db:
        character(cid,db);row=db.execute('SELECT * FROM character_analyses WHERE id=? AND character_id=?',(aid,cid)).fetchone()
        if not row:raise ValueError('Analysis not found')
        candidates=json.loads(row['candidates'])
    if not isinstance(chosen,list) or any(type(i)!=int or not 0<=i<len(candidates) for i in chosen):raise ValueError('Invalid selection')
    skipped=[]
    for index in dict.fromkeys(chosen):
        item=candidates[index]
        with prompt_library.connect() as db:
            old=db.execute('SELECT source FROM character_attributes WHERE character_id=? AND category=? AND name=? COLLATE NOCASE',(cid,item['category'],item['name'])).fetchone()
        if old and old['source']=='USER_DEFINED':skipped.append(item['name']);continue
        attribute(dict(character_id=cid,category=item['category'],name=item['name'],value=item['value'],
                       confidence=item['confidence'],source=item['source'],lock_state='VARIABLE'))
    return {'character':all_for(cid),'skipped_user_defined':skipped}
def asset(path):
    match=re.fullmatch(r'/api/characters/asset/([a-f0-9]{32})/(original|sheets|synthetic|generated|other)/([a-f0-9]{32}\.(?:png|jpg|jpeg|webp))',path)
    if not match:return None
    relative='/'.join(match.groups())
    with prompt_library.connect() as db:
        if not db.execute('SELECT 1 FROM character_references WHERE asset=?',(relative,)).fetchone():return None
    file=ASSETS/relative
    if file.is_file():return file.read_bytes(),{'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp'}[file.suffix[1:]]
def action(body,manager):
    op=body.get('action')
    if op=='list':return {'characters':list_characters()}
    if op=='get':return all_for(body.get('id'))
    if op=='save':return save_character(body.get('record',{}))
    if op=='attribute':return attribute(body)
    if op=='reference':return add_reference(body)
    if op=='reference-update':return update_reference(body)
    if op=='method':return method(body)
    if op=='coverage':return all_for(body.get('id'))['coverage']
    if op=='prepare':return prepare(body)
    if op=='prompt':return make_prompt(body)
    if op=='prompt-save':return save_prompt(body)
    if op=='analyze':return analyze(body,manager)
    if op=='analysis-apply':return apply_analysis(body)
    raise ValueError('Unknown character operation')
