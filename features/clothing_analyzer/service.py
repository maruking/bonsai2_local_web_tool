import time
from copy import deepcopy
from pathlib import Path
from backend.public import prompts
from backend.services import uploads
from backend.services.job_context import JobCancelled,JobInterrupted
from .repository import Repository
from .relations import profile_snapshot,warnings
from . import schema,prompting

class Service:
    def __init__(self,database,assets,relations,vision,model):
        self.repository=Repository(database);self.assets=assets;self.relations=relations;self.vision_call=vision;self.model=model
    def policy(self): return uploads.UploadPolicy(8*1024*1024,40_000_000)
    def source(self,ident):
        a=self.assets.get_metadata(ident)
        if a['status']!='ready' or a['mime'] not in ('image/png','image/jpeg','image/webp'): raise ValueError('Select PNG/JPEG/WebP')
        return dict(id=ident,filename=Path(a['relative_path']).name,sha256=a['sha256'],url='/api/clothing_analyzer/asset/'+ident)
    def upload(self,b):
        name=uploads.filename(b.get('name'));raw=uploads.decode_base64(b.get('data'),self.policy().max_bytes)
        _,meta=uploads.decode_image(raw,self.policy())
        a=self.assets.store_asset(raw,'project_data',{'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[meta['format']],source='clothing:'+name)
        return dict(self.source(a['id']),filename=name)
    def context(self,b):
        c=self.relations.character(b.get('character_id'));state=self.relations.state(b.get('state_id'))
        if state and (not c or state['character_id']!=c['id']): raise ValueError('State belongs to another Character')
        return dict(character=c,states=self.relations.states(c['id'],b.get('offset',0)) if c else [],state=state,warnings=warnings(c))
    def create(self,b):
        c=self.context(b);rid=b.get('reference_id');asset=b.get('source_asset_id');qa_id=b.get('qa_id')
        if rid:
            ref=next((r for r in (c['character'] or {}).get('references',[]) if r['id']==rid),None)
            if not ref or not ref['asset_id']: raise ValueError('Select a registered Character Reference')
            asset=ref['asset_id']
        if qa_id:
            qa=self.relations.record('generation_qa',qa_id);asset=qa['source_asset_id']
        s=self.source(asset);mode=b.get('mode','GENERAL CLOTHING')
        if mode not in schema.MODES: raise ValueError('Unknown analysis mode')
        return self.repository.create(dict(source_asset_id=asset,source_sha256=s['sha256'],filename=schema.text(b.get('filename') or s['filename'],250),mode=mode,character=profile_snapshot(c['character']),state=c['state'],reference_ids=[rid] if rid else [],items=[],layers=[],relations=[],notes='',ai_status='NOT_RUN',ai_job_id=None,ai_error='',proposals=None,observations=[],captions=self.relations.captions(asset)))
    def get(self,ident,jobs=None):
        r=self.repository.get(ident)
        if jobs and r['ai_status']=='RUNNING':
            j=jobs.get(r['ai_job_id'])
            if j['status'] in ('failed','cancelled','interrupted','succeeded'):
                r=self.repository.update(ident,r['version'],dict(ai_status='INTERRUPTED',ai_error='Worker ended without final result; saved items retained'))
        changes=[]
        try:
            if self.assets.get_metadata(r['source_asset_id'])['sha256']!=r['source_sha256']:changes.append('Source Asset cached hash changed')
        except ValueError: changes.append('Source Asset unavailable')
        current=None;state=None
        if r['character']:
            current=self.relations.character(r['character']['id'])
            if profile_snapshot(current)!=r['character']:changes.append('Character Profile / Preferred Reference changed')
        if r['state']:
            state=self.relations.state(r['state']['id'])
            if state!=r['state']:changes.append('Clothing State snapshot changed')
        r.update(stale=bool(changes),changes=changes,current_character=current,current_state=state,warnings=warnings(current))
        return r
    def save(self,b):
        r=self.repository.get(b['id']);normalized=schema.items(b['items']);old={i['item_id']:i for i in r['items']}
        for i in normalized:
            if i!=old.get(i['item_id']):
                i.update(source='USER_DEFINED',color_source='USER_DEFINED',material_basis='user/source description')
        return self.repository.update(r['id'],b['version'],dict(items=normalized,layers=schema.layers(b.get('layers',[]),normalized),notes=schema.text(b.get('notes'),8000) or '',relations=[v for v in r['relations'] if v['item_id'] in {i['item_id'] for i in normalized}]))
    def prepare_vision(self,b):
        r=self.repository.get(b['run_id'])
        if r['ai_status']=='RUNNING': raise ValueError('Analysis already running')
        self.source(r['source_asset_id'])
        return dict(run_id=r['id'])
    def vision(self,ctx,b):
        r=self.repository.get(b['run_id'])
        self.repository.update(r['id'],r['version'],dict(ai_status='RUNNING',ai_job_id=ctx.id,ai_error=''))
        raw='';proposal=None;status='ERROR';error=''
        try:
            ctx.check();ctx.progress(None,'Bonsai clothing candidates')
            raw=self.vision_call(uploads.preview(self.assets.read_bytes(r['source_asset_id']),self.policy()),schema.vision_prompt(),schema.SYSTEM)['output']
            ctx.check();proposal=schema.parse(raw);status='SUCCEEDED'
        except (JobCancelled,JobInterrupted) as exc:
            status='CANCELLED' if isinstance(exc,JobCancelled) else 'INTERRUPTED';error=str(exc);raise
        except Exception as exc:error=str(exc);raise
        finally:
            current=self.repository.get(r['id'])
            observation=dict(job_id=ctx.id,created=time.time(),model=self.model,raw=raw[:100000],status=status,error=error[:2000])
            # AI never replaces edited items. Proposals require a separate explicit acceptance.
            self.repository.update(r['id'],current['version'],dict(ai_status=status,ai_error=error[:2000],proposals=proposal,observations=(current['observations']+[observation])[-10:]))
        return dict(run_id=r['id'])
    def accept(self,b):
        r=self.repository.get(b['id']);p=r['proposals']
        if not p: raise ValueError('No Vision proposal')
        protected=[i for i in r['items'] if i['source']=='USER_DEFINED'];ids={i['item_id'] for i in protected}
        candidates=[i for i in p['items'] if i['item_id'] not in ids]
        items=protected+deepcopy(candidates);valid={i['item_id'] for i in items}
        layers=[x for x in r['layers'] if x['item_id'] in ids and x['related_item_id'] in ids]+[x for x in p['layers'] if x['item_id'] not in ids and x['related_item_id'] not in ids]
        return self.repository.update(r['id'],b['version'],dict(items=schema.items(items),layers=schema.layers(layers,items),relations=[v for v in r['relations'] if v['item_id'] in valid],proposals=None))
    def edit_preparation(self,b):
        r=self.repository.get(b['id']);i=next((i for i in r['items'] if i['item_id']==b['item_id']),None)
        if not i: raise ValueError('Item not found')
        i.update(prompting.prepare(i,r['items']))
        return self.repository.update(r['id'],b['version'],dict(items=r['items']))
    def save_state(self,b):
        r=self.get(b['id']);c=r['character']
        if not c or not r['items']: raise ValueError('Select Character and save clothing items first')
        if r['version']!=b['version']: raise ValueError('Analysis changed; reopen')
        state=self.relations.save_state(c['id'],b['name'],dict(items=deepcopy(r['items']),layers=r['layers'],reference_ids=r['reference_ids'],source_asset_id=r['source_asset_id'],analysis_id=r['id'],notes=r['notes'],profile_snapshot=c,lock_warnings=r['warnings']))
        return self.repository.update(r['id'],r['version'],dict(state=state))
    def link(self,b):
        r=self.repository.get(b['id'])
        if b['item_id'] not in {i['item_id'] for i in r['items']}: raise ValueError('Item not found')
        feature=b['feature']
        if feature not in ('generation_qa','quality_gate'): raise ValueError('Unknown relation')
        other=self.relations.record(feature,b['record_id']);qa=other if feature=='generation_qa' else other['qa']
        if qa['source_asset_id']!=r['source_asset_id']:
            if not r['source_sha256'] or self.assets.get_metadata(qa['source_asset_id'])['sha256']!=r['source_sha256']:raise ValueError('Relation must use the same source image')
        if feature=='generation_qa':
            issue=next((i for i in qa['issues'] if i['id']==b.get('issue_id') and i['category']=='CLOTHING'),None)
            if not issue:raise ValueError('Select an existing CLOTHING issue ID')
            snapshot=dict(issue=issue,version=other['version'])
        else:
            p=other['package'];snapshot=dict(version=other['version'],avoid=p.get('avoid_candidates',[]),avoid_instructions=p.get('avoid_instructions',''),retry=p.get('retry_conditions',[]),character_lock=qa.get('context',{}).get('character'),package_decision=p.get('decision'))
        v=dict(item_id=b['item_id'],feature=feature,record_id=other['id'],snapshot=snapshot)
        if len(r['relations'])>=120: raise ValueError('Relation limit reached')
        return self.repository.update(r['id'],b['version'],dict(relations=r['relations']+[v]))
    def prompt(self,b):
        r=self.get(b['id']);target=b.get('target','generic')
        if target not in self.relations.dialects(): raise ValueError('Unknown dialect')
        p=prompting.compose(r,target,b.get('style','auto'));p.update(warnings=r['warnings'],character_id=(r['character'] or {}).get('id'),clothing_state=r['state'],source_asset_id=r['source_asset_id'],items_snapshot=r['items'])
        return p
    def save_prompt(self,b):
        p=self.prompt(b)
        if not p['prompt'].strip(): raise ValueError('Save clothing items first')
        return prompts.save_prompt(dict(title='Clothing · '+p['target'],type='Image',model_type={'pony':'Pony','sdxl':'SDXL','flux':'FLUX','krea2':'Krea2','generic':'Generic'}[p['target']],prompt=p['prompt'],negative_prompt='',tags=p['tags'],reference=None,metadata=dict(source='Clothing Analyzer',**p)))
