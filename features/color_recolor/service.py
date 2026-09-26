import json
from pathlib import Path
from backend.core.config import PROJECT
from backend.public import prompts
from backend.services import uploads
from .repository import Repository
from . import extraction,recipes,colors

SCOPES=('WHOLE_IMAGE','CROP_REGION','CLOTHING_ITEM','MANUAL_REGION')
def config():return json.loads((PROJECT/'config/features/color_recolor.json').read_text(encoding='utf-8'))
def text(value,limit=8000):
    if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid text / too long')
    return value

class Service:
    def __init__(self,database,assets,relations):self.repository=Repository(database);self.assets=assets;self.relations=relations
    def policy(self):c=config();return uploads.UploadPolicy(c['max_image_bytes'],c['max_image_pixels'])
    def source(self,ident):
        a=self.assets.get_metadata(ident)
        if a['status']!='ready' or a['mime'] not in ('image/png','image/jpeg','image/webp'):raise ValueError('Select PNG/JPEG/WebP')
        return dict(id=ident,filename=Path(a['relative_path']).name,sha256=a['sha256'],url='/api/color_recolor/asset/'+ident)
    def upload(self,b):
        name=uploads.filename(b.get('name'));raw=uploads.decode_base64(b.get('data'),self.policy().max_bytes);_,m=uploads.decode_image(raw,self.policy());a=self.assets.store_asset(raw,'project_data',{'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[m['format']],source='color:'+name)
        return dict(self.source(a['id']),filename=name)
    def load(self,b):
        ident=self.relations.resolve(b);source=self.source(ident);context=self.relations.context(b,ident);im,_=uploads.decode_image(self.assets.read_bytes(ident),self.policy())
        return dict(source=source,size=list(im.size),context=context),im
    def prepare(self,b):return self.load(b)[0]
    def analyze(self,b):
        p,im=self.load(b);source=p['source'];context=p['context'];scope=b.get('scope','WHOLE_IMAGE')
        if scope not in SCOPES:raise ValueError('Invalid analysis scope')
        roi=None;basis='WHOLE_IMAGE';warning='';item=None
        if b.get('item_id'):
            items=(context.get('clothing') or context.get('state') or {}).get('items',[])
            item=next((i for i in items if i['item_id']==b['item_id']),None)
            if not item:raise ValueError('Select a saved Clothing item')
        if scope=='CROP_REGION':
            c=context.get('crop');plan=(c or {}).get('plan')
            if not plan or c.get('stale') or plan['source_sha256']!=source['sha256'] or plan['source_size']!=p['size']:raise ValueError('Select a current saved Crop Plan for this image')
            roi=plan['normalized_bounds'];basis='CROP_PLAN'
        elif scope=='MANUAL_REGION':
            roi=b.get('bounds');basis='MANUAL_RECT'
            if roi is None:raise ValueError('Select a manual rectangle')
        elif scope=='CLOTHING_ITEM':
            if not item:raise ValueError('Select a Clothing item')
            roi=b.get('bounds') if b.get('use_manual_region') is True else None;basis='MANUAL_RECT' if roi else 'CLOTHING_METADATA'
            warning='No segmentation: '+('manual rectangle may contain other objects.' if roi else 'whole-image auxiliary palette; NOT an item-only measurement.')
        region=extraction.region(scope,roi,p['size'],basis);measured=extraction.extract(im,region,config(),b.get('alpha_threshold'))
        keys=('source_kind','source_id','source_asset_id','character_id','state_id','clothing_id','crop_id','qa_id','gate_id')
        return self.repository.create(dict(source_asset_id=source['id'],source_sha256=source['sha256'],filename=uploads.filename(b.get('filename') or source['filename']),size=p['size'],context_input={k:b[k] for k in keys if k in b},context=context,scope=scope,region=region,target_item=item,warning=warning,**measured,notes='',recipe=None,analyzer_version=config()['analyzer_version']))
    def get(self,ident):
        r=self.repository.get(ident);changes=[];current=None
        try:
            if self.assets.get_metadata(r['source_asset_id'])['sha256']!=r['source_sha256']:changes.append('Source Asset cached SHA changed')
            current=self.relations.context(r['context_input'],r['source_asset_id'])
            if current!=r['context']:changes.append('Character / Clothing State / Crop Plan / QA / Gate snapshot changed')
        except ValueError as exc:changes.append(str(exc))
        return dict(r,stale=bool(changes),changes=changes,current_context=current)
    def save(self,b):
        r=self.repository.get(b['id']);palette=r['palette'];edits=b.get('palette',[])
        if not isinstance(edits,list) or len(edits)>8:raise ValueError('Invalid palette edits')
        seen=set()
        for edit in edits:
            e=next((e for e in palette if e['palette_id']==edit.get('palette_id')),None)
            if e is None or e['palette_id'] in seen:raise ValueError('Invalid palette ID')
            seen.add(e['palette_id']);role=edit.get('role',e['role'])
            if role not in ('PRIMARY','SECONDARY','ACCENT','BACKGROUND','UNKNOWN'):raise ValueError('Invalid role')
            e.update(role=role,name=text(edit.get('name',e['name']),100),notes=text(edit.get('notes',e['notes'])))
        return self.repository.update(r['id'],b['version'],dict(palette=palette,notes=text(b.get('notes',r['notes']))))
    def recipe(self,b):
        r=self.get(b['id'])
        if r['stale']:raise ValueError('STALE: create a fresh analysis before generating a recipe')
        recipe=recipes.build(r,b,config(),self.relations.dialects())
        return self.repository.update(r['id'],b['version'],dict(recipe=recipe))
    def save_prompt(self,b):
        r=self.get(b['id']);p=r.get('recipe')
        if r['version']!=b.get('version') or r['stale']:raise ValueError('Analysis changed or STALE; reopen')
        if not p or p['status']!='READY':raise ValueError('A reviewed, unblocked Recipe is required')
        ctx=r['context'];model={'pony':'Pony','sdxl':'SDXL','flux':'FLUX','krea2':'Krea2','generic':'Generic'}[p['model']]
        return prompts.save_prompt(dict(title=text(b.get('title') or 'Recolor · '+r['filename'],200),type='Image',model_type=model,prompt=p['prompt'],negative_prompt='',tags=['recolor',p['model']],reference=None,metadata=dict(source_asset_id=r['source_asset_id'],character_id=(ctx.get('character') or {}).get('id'),clothing_state=ctx.get('state'),target_item=r['target_item'],source_target_colors=p['mappings'],recipe=p,analysis_id=r['id'],analysis_version=r['version'],target_model=model,reference_ids=ctx['reference_ids'])))
