"""Provider-neutral grouped search. Scores are never added or compared across providers."""
from dataclasses import dataclass,field
from typing import Protocol
@dataclass
class Query:
 text:str=''
 filters:dict=field(default_factory=dict)
 limit:int=25
 offset:int=0
 @classmethod
 def parse(cls,b):
  text=str(b.get('query','')).strip()
  if len(text)>300:raise ValueError('Search query exceeds 300 characters')
  if not isinstance(b.get('filters') or {},dict):raise ValueError('filters must be an object')
  return cls(text,dict(b.get('filters') or {}),min(50,max(1,int(b.get('limit',25)))),min(100000,max(0,int(b.get('offset',0)))))
class SearchProvider(Protocol):
 def search(self,query:Query)->dict:...
class VectorProvider(SearchProvider,Protocol):
 """Future local-only vector extension; no model download or remote API."""
class SearchService:
 def __init__(self):self.providers={}
 def register(self,name,provider):
  if name in self.providers:raise ValueError('Duplicate Search Provider')
  self.providers[name]=provider
 def search(self,body):
  query=Query.parse(body);names=body.get('providers') or list(self.providers)
  if not isinstance(names,list) or any(n not in self.providers for n in names):raise ValueError('Unknown Search Provider')
  groups={}
  for name in names:
   try:groups[name]=self.providers[name].search(query)
   except Exception as exc:groups[name]={'items':[],'error':str(exc)}
  return {'groups':groups,'score_policy':'Provider-local ranks only; no cross-provider score arithmetic'}
def result(provider,feature,ident,title,snippet,source_type,score=None,score_type='substring',metadata=None):
 return dict(provider=provider,feature_id=feature,record_id=ident,title=title,snippet=snippet[:600],source_type=source_type,navigation_target={'feature_id':feature,'record_id':ident},score=score,score_type=score_type,metadata=metadata or {})
def page(items,q):return {'items':items[:q.limit],'next_offset':q.offset+q.limit if len(items)>q.limit else None}
