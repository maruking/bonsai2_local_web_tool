from importlib import import_module
from backend.public import characters

class Relations:
    def __init__(self,services,assets):self.services=services;self.assets=assets
    def call(self,owner,module,method,*args):
        s=self.services.get(owner)
        if s is None:raise ValueError(owner+' unavailable')
        return getattr(import_module(type(s).__module__.rsplit('.',1)[0]+'.'+module),method)(s,*args)
    def character(self,ident):return self.call('character_manager','clothing_public','context',ident) if ident else None
    def state(self,ident):return self.call('character_manager','clothing_public','get_state',ident) if ident else None
    def clothing(self,ident):return self.call('clothing_analyzer','color_public','snapshot',ident) if ident else None
    def crop(self,ident):return self.call('composition_crop','color_public','snapshot',ident) if ident else None
    def qa(self,ident):return self.call('generation_qa','character_public','snapshot',ident) if ident else None
    def gate(self,ident):return self.call('quality_gate','character_public','snapshot',ident) if ident else None
    def dialects(self):
        s=self.services['multi_caption'];return import_module(type(s).__module__.rsplit('.',1)[0]+'.dialect_public').dialects()
    def choices(self,b):return characters.list_characters(25,max(0,int(b.get('offset',0))),b.get('query',''))
    def resolve(self,b):
        kind=b.get('source_kind','asset');ident=b.get('source_id') or b.get('source_asset_id')
        if kind=='asset':return ident
        if kind in ('qa','clothing','crop'):return getattr(self,kind)(ident)['source_asset_id']
        if kind=='reference':
            c=self.character(b.get('character_id'));ref=next((r for r in (c or {}).get('references',[]) if r['id']==ident),None)
            if not ref or not ref.get('asset_id'):raise ValueError('Select a registered Character Reference')
            return ref['asset_id']
        raise ValueError('Unknown source type')
    def context(self,b,source):
        kind=b.get('source_kind');sid=b.get('source_id');out={}
        for key in ('clothing','crop','qa'):
            item=getattr(self,key)(sid if kind==key else b.get(key+'_id'))
            if item and source!=item['source_asset_id'] and self.assets.get_metadata(source)['sha256']!=self.assets.get_metadata(item['source_asset_id'])['sha256']:raise ValueError(key+' must refer to the same image')
            out[key]=item
        c=out['clothing'] or {};q=out['qa'] or {};crop=out['crop'] or {}
        state=self.state(b.get('state_id') or (c.get('state') or {}).get('id'))
        cid=b.get('character_id') or (c.get('character') or {}).get('id') or (state or {}).get('character_id') or (q.get('context',{}).get('character') or {}).get('id')
        character=self.character(cid)
        if state and state['character_id']!=cid:raise ValueError('State belongs to another Character')
        if c.get('character') and cid!=c['character']['id']:raise ValueError('Clothing belongs to another Character')
        out['character']=character;out['state']=state
        out['reference_ids']=[sid] if kind=='reference' else c.get('reference_ids') or []
        if out['qa']:out['qa']={k:q[k] for k in ('id','version')}|dict(issues=[i for i in q['issues'] if i['category'] in ('COLOR','LIGHTING','CLOTHING')])
        gate=self.gate(b.get('gate_id'))
        if gate:
            gqa=gate.get('qa') or {}
            if gqa.get('source_asset_id') and gqa['source_asset_id']!=source and self.assets.get_metadata(gqa['source_asset_id'])['sha256']!=self.assets.get_metadata(source)['sha256']:raise ValueError('Gate must refer to the same image')
            out['gate']={k:gate.get(k) for k in ('id','version','package','decision','user_decision')}
        else:out['gate']=None
        return out
