from .analysis import build
from .repository import Repository
from .explanation import bounded,SYSTEM
import json

class Service:
 def __init__(self,database,workflow,models,completion,model):
  self.repository=Repository(database);self.workflow=workflow;self.models=models;self.completion=completion;self.model=model
 def analyze(self,ident):
  source=self.workflow.analysis_source(ident)
  references=[dict(m,reference_id=str(i),workflow_id=ident) for i,m in enumerate(source['parsed']['models'])]
  return self.repository.create(build(source,self.models.match_references(references)))
 def get(self,ident):
  record=self.repository.get(ident)
  try:record['freshness']='CURRENT' if self.workflow.current_hash(record['workflow_id'])==record['workflow_hash'] else 'STALE'
  except (ValueError,OSError):record['freshness']='SOURCE_UNAVAILABLE'
  return record
 def history(self,ident,offset=0):
  rows=self.repository.history(ident,offset)
  try:current=self.workflow.current_hash(ident)
  except (ValueError,OSError):current=None
  return [dict(r,freshness='SOURCE_UNAVAILABLE' if current is None else 'CURRENT' if current==r['workflow_hash'] else 'STALE') for r in rows]
 def prepare(self,body):
  record=self.get(body['analysis_id'])
  if record['freshness']!='CURRENT':raise ValueError('Analysis is '+record['freshness']+'; Analyze Structure again')
  question=body.get('question','')
  if not isinstance(question,str) or len(question)>2000:raise ValueError('Question limit: 2000 characters')
  return dict(analysis_id=record['id'],question=question.strip())
 def explain(self,ctx,body):
  body=self.prepare(body);record=self.repository.get(body['analysis_id']);package=bounded(record['package'],max_bytes=12000-len(body['question'].encode()))
  ctx.check();ctx.progress(None,'Bonsai: selected Workflow Analysis Package')
  answer=self.completion(json.dumps(package,ensure_ascii=False)+'\nQuestion: '+(body['question'] or 'A〜Jの解説と小変更実験案を作成。'),SYSTEM,2200)
  ctx.check()
  self.repository.explanation(ctx.id,record['id'],body['question'],answer['output'],self.model,package)
  return dict(analysis_id=record['id'],workflow_id=record['workflow_id'])
 def note(self,body):
  record=self.repository.get(body['analysis_id']);key=body['parameter_id']
  if key not in {p['id'] for p in record['package']['parameters']}:raise ValueError('Unknown parameter')
  note=body.get('note','');suggested=body.get('suggested','')
  if not isinstance(note,str) or not isinstance(suggested,str) or len(note)>4000 or len(suggested)>1000:raise ValueError('Parameter note too long')
  self.repository.note(record['id'],key,note,suggested);return self.get(record['id'])
