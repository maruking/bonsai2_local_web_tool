"""Read-only owner public contracts. Snapshots never update their source records."""
from backend.public import characters,prompts
from importlib import import_module

def owned_snapshot(service,ident):
 # Registry assigns each owner its own package name; use that public extension.
 package=type(service).__module__.rsplit('.',1)[0]
 return import_module(package+'.qa_public').snapshot(service,ident)

class Contexts:
 def __init__(self,workflow,models):self.workflow=workflow;self.models=models
 def choices(self,kind,query='',offset=0):
  if kind=='characters':return [dict(id=c['id'],title=c['name']) for c in characters.list_characters(25,offset,query)]
  if kind=='prompts':return [dict(id=p['id'],title=p['title']) for p in prompts.search_prompts(dict(query=query,limit=25,offset=offset))['records']]
  raise ValueError('Unknown context kind')
 def snapshot(self,body):
  mode=body.get('mode','GENERAL');cid=body.get('character_id');pid=body.get('prompt_id');wid=body.get('workflow_id');mid=body.get('model_id');out={}
  if mode not in ('GENERAL','CHARACTER','PROMPT_RESULT'):raise ValueError('Unsupported QA mode')
  if mode=='CHARACTER' and not cid:raise ValueError('Character is required')
  if mode=='PROMPT_RESULT' and not pid:raise ValueError('Prompt is required')
  if pid:
   p=prompts.get_prompt(pid);out['prompt']={k:p.get(k) for k in ('id','version','title','prompt','negative_prompt','tags','model','model_type','metadata','reference')}
   metadata=p.get('metadata') or {};cid=cid or metadata.get('character_id');wid=wid or metadata.get('workflow_id');mid=mid or metadata.get('model_registry_location_id')
   if p.get('reference'):out['prompt']['reference_url']='/api/library/asset/'+p['reference']
  if cid:
   c=characters.get_character_profile(cid);refs=[dict(id=r['id'],type=r['type'],url='/api/characters/asset/'+r['asset']) for r in c['references']]
   out['character']=dict(id=c['id'],name=c['name'],updated_at=c['updated_at'],locks=[a for a in c['attributes'] if a['lock_state']=='LOCK' and a['value']],variables=[a for a in c['attributes'] if a['lock_state']=='VARIABLE'],reference_ids=[r['id'] for r in refs],references=refs,main_reference_id=c['main_reference_id'])
  if wid:out['workflow']=owned_snapshot(self.workflow,wid)
  if mid:out['model']=owned_snapshot(self.models,mid)
  return out
