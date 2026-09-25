"""Cross-feature access goes exclusively through owner public contracts."""
from importlib import import_module
from backend.public import characters

class Relations:
    def __init__(self,services): self.services=services
    def call(self,feature,module,method,*args):
        service=self.services.get(feature)
        if service is None: raise ValueError(feature+' is unavailable')
        public=import_module(type(service).__module__.rsplit('.',1)[0]+'.'+module)
        return getattr(public,method)(service,*args)
    def character(self,cid): return self.call('character_manager','clothing_public','context',cid) if cid else None
    def states(self,cid,offset=0): return self.call('character_manager','clothing_public','states',cid,offset) if cid else []
    def state(self,ident): return self.call('character_manager','clothing_public','get_state',ident) if ident else None
    def save_state(self,cid,name,snapshot): return self.call('character_manager','clothing_public','save_state',cid,name,snapshot)
    def record(self,feature,ident): return self.call(feature,'character_public','snapshot',ident)
    def captions(self,asset): return self.call('multi_caption','clothing_public','for_asset',asset) if 'multi_caption' in self.services else []
    def dialects(self):
        service=self.services['multi_caption']
        return import_module(type(service).__module__.rsplit('.',1)[0]+'.dialect_public').dialects()
    def choices(self,body): return characters.list_characters(25,max(0,int(body.get('offset',0))),body.get('query',''))

def profile_snapshot(c):
    if not c: return None
    return {k:c[k] for k in ('id','name','attributes','preferences','advanced_updated_at')}

def warnings(c):
    if not c:return []
    locked=[a for a in c['attributes'] if a['lock_state']=='LOCK' and (a['category']=='CLOTHING' or any(x in a['name'].lower() for x in ('cloth','dress','outfit')))]
    return ['Clothing LOCK: '+a['name']+' = '+a['value']+'。衣装変更案は比較用です。元のLOCKを変更しません。' for a in locked]
