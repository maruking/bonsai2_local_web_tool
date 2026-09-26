from importlib import import_module
from backend.public import characters,prompts

class Relations:
    def __init__(self,services,assets):self.services=services;self.assets=assets
    def call(self,feature,module,method,*args):
        service=self.services.get(feature)
        if service is None:raise ValueError(feature+' unavailable')
        return getattr(import_module(type(service).__module__.rsplit('.',1)[0]+'.'+module),method)(service,*args)
    def measure(self,raw,policy):return self.call('generation_qa','composition_public','measure_image',raw,policy)
    def qa(self,ident):return self.call('generation_qa','composition_public','snapshot',ident) if ident else None
    def clothing(self,ident):return self.call('clothing_analyzer','composition_public','snapshot',ident) if ident else None
    def character(self,ident):return self.call('character_manager','clothing_public','context',ident) if ident else None
    def prompt(self,ident):return prompts.get_prompt(ident) if ident else None
    def same(self,a,b):
        return a==b or bool(a and b and self.assets.get_metadata(a)['sha256'] and self.assets.get_metadata(a)['sha256']==self.assets.get_metadata(b)['sha256'])
    def resolve(self,b):
        kind=b.get('source_kind','asset');ident=b.get('source_id') or b.get('source_asset_id')
        if kind=='asset':return ident
        if kind=='qa':return self.qa(ident)['source_asset_id']
        if kind=='clothing':return self.clothing(ident)['source_asset_id']
        if kind=='reference':
            c=self.character(b.get('character_id'))
            ref=next((r for r in (c or {}).get('references',[]) if r['id']==ident),None)
            if not ref or not ref['asset_id']:raise ValueError('Select a registered Character Reference')
            return ref['asset_id']
        if kind=='prompt':
            p=self.prompt(ident);asset=self.assets.find_registered('prompt_assets',p['reference']) if p.get('reference') else (p.get('metadata') or {}).get('source_asset_id')
            if not asset:raise ValueError('Prompt has no registered image reference')
            return asset
        raise ValueError('Unknown source type')
    def context(self,b,source):
        kind=b.get('source_kind');sid=b.get('source_id')
        qa=self.qa(sid if kind=='qa' else b.get('qa_id'));clothing=self.clothing(sid if kind=='clothing' else b.get('clothing_id'));p=self.prompt(sid if kind=='prompt' else b.get('prompt_id'))
        for other in (qa,clothing):
            if other and not self.same(source,other['source_asset_id']):raise ValueError('QA / Clothing context must use the same source image')
        cid=b.get('character_id') or ((clothing or {}).get('character') or {}).get('id') or (((qa or {}).get('context') or {}).get('character') or {}).get('id')
        c=self.character(cid);rid=sid if kind=='reference' else b.get('reference_id');ref=next((r for r in (c or {}).get('references',[]) if r['id']==rid),None)
        if ref and not self.same(source,ref['asset_id']):raise ValueError('Reference context must match source')
        pm=p.get('metadata') or {} if p else {};framing=ref['framing'] if ref else str(pm.get('framing') or pm.get('shot_type') or '').upper().replace(' ','_')
        framing={'BACK_FULL_BODY':'FULL_BODY','COWBOY_SHOT':'COWBOY','CLOSE-UP':'FACE','CLOSE_UP':'FACE','PORTRAIT':'HEAD_SHOULDERS'}.get(framing,framing)
        # Only explicit metadata; no language-model extraction from arbitrary prompt prose.
        return dict(character={k:c[k] for k in ('id','name','attributes','preferences','advanced_updated_at','main_reference_id')} if c else None,reference={k:ref.get(k) for k in ('id','type','framing','view_angle','asset_id')} if ref else None,framing=framing,clothing=clothing,qa=dict(id=qa['id'],version=qa['version'],issues=[i for i in qa['issues'] if i['category'] in ('COMPOSITION','FACE','BODY')]) if qa else None,prompt=dict(id=p['id'],version=p['version'],title=p['title'],framing=pm.get('framing'),shot_type=pm.get('shot_type')) if p else None)
    def choices(self,b):return characters.list_characters(25,max(0,int(b.get('offset',0))),b.get('query',''))
