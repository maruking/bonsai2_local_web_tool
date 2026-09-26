from importlib import import_module
from backend.public import characters,prompts

class Relations:
    def __init__(self,services,assets):self.services=services;self.assets=assets
    def call(self,owner,module,method,*args):
        s=self.services.get(owner)
        if not s:raise ValueError(owner+' unavailable')
        return getattr(import_module(type(s).__module__.rsplit('.',1)[0]+'.'+module),method)(s,*args)
    def clothing(self,ident):return self.call('clothing_analyzer','color_public','snapshot',ident) if ident else None
    def crop(self,ident):return self.call('composition_crop','color_public','snapshot',ident) if ident else None
    def color(self,ident):return self.call('color_recolor','background_public','snapshot',ident) if ident else None
    def qa(self,ident):return self.call('generation_qa','character_public','snapshot',ident) if ident else None
    def gate(self,ident):return self.call('quality_gate','character_public','snapshot',ident) if ident else None
    def character(self,ident):return self.call('character_manager','clothing_public','context',ident) if ident else None
    def characters(self,b):return characters.list_characters(25,max(0,int(b.get('offset',0))),b.get('query',''))
    def resolve(self,b):
        kind=b.get('source_kind','asset');ident=b.get('source_id') or b.get('source_asset_id')
        if kind=='asset':return ident
        if kind in ('clothing','crop','color','qa'):return getattr(self,kind)(ident)['source_asset_id']
        if kind=='reference':
            c=self.character(b.get('character_id'));ref=next((r for r in (c or {}).get('references',[]) if r['id']==ident),None)
            if not ref or not ref.get('asset_id'):raise ValueError('Select a registered Character Reference or Generated Result')
            return ref['asset_id']
        raise ValueError('Unknown source type')
    def context(self,b,source):
        kind=b.get('source_kind');sid=b.get('source_id');out={}
        for key in ('clothing','crop','color','qa'):
            record=getattr(self,key)(sid if kind==key else b.get(key+'_id'))
            if record:
                other=record['source_asset_id']
                if source!=other and self.assets.get_metadata(source)['sha256']!=self.assets.get_metadata(other)['sha256']:raise ValueError(key+' refers to a different source image')
            out[key]=record
        q=out['qa'] or {};cl=out['clothing'] or {};cid=b.get('character_id') or (cl.get('character') or {}).get('id') or (q.get('context',{}).get('character') or {}).get('id')
        out['character']=self.character(cid)
        if cl.get('character') and cid!=cl['character']['id']:raise ValueError('Clothing belongs to another Character')
        gate=self.gate(b.get('gate_id'))
        if gate:
            source_qa=(gate.get('qa') or {}).get('source_asset_id')
            if source_qa and source_qa!=source and self.assets.get_metadata(source_qa)['sha256']!=self.assets.get_metadata(source)['sha256']:raise ValueError('Gate refers to a different image')
            out['gate']={k:gate.get(k) for k in ('id','version','decision','package')}
        else:out['gate']=None
        prompt=prompts.get_prompt(b['prompt_id']) if b.get('prompt_id') else None
        out['prompt']={k:prompt.get(k) for k in ('id','version','title')} if prompt else None
        out['reference_ids']=[sid] if kind=='reference' else cl.get('reference_ids') or []
        if out['qa']:out['qa']={k:q.get(k) for k in ('id','version','issues','decision')}
        return out

def cautions(context):
    notes=[]
    for item in (context.get('clothing') or {}).get('items') or []:
        name=item.get('name') or item.get('category') or 'Clothing item';category=str(item.get('category') or '').upper();description=' '.join(str(item.get(k) or '') for k in ('name','material','pattern','texture','length','decoration')).lower()
        if category in ('DRESS','CAPE','CLOAK') or 'long' in description:notes.append(name+': long hem / side edge may be lost')
        if category in ('HEADWEAR','ACCESSORY','HAIR_ACCESSORY'):notes.append(name+': small accessory may be lost')
        if any(word in description for word in ('lace','sheer','transparent','tulle','mesh')):notes.append(name+': semi-transparent material or lace requires manual edge review')
    for issue in (context.get('qa') or {}).get('issues') or []:
        if any(term in str(issue.get('category','')).upper() for term in ('BACKGROUND','ALPHA','HAIR','CLOTHING','COMPOSITION')):notes.append('Saved QA '+str(issue.get('category'))+': '+str(issue.get('observation') or 'review'))
    gate=context.get('gate')
    if gate:
        notes.append('Saved Quality Gate: '+str(gate.get('decision')))
        for key in ('avoid_instructions','retry_conditions','manual_review_notes'):
            notes.extend(str(x) for x in (gate.get('package') or {}).get(key,[]))
    return notes
