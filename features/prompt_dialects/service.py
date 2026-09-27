"""Dialect conversion, comparison and new-record persistence."""
from importlib import import_module
from backend.public import prompts
from .adapters import source_intent,enrich
from .intent import normalize
from .registry import registry,suggest
from .renderer import convert
from .repository import Repository


class Service:
    def __init__(self,database,services):self.repository=Repository(database);self.services=services
    def model(self,ident):
        if not ident:return None
        owner=self.services['model_registry'];public=import_module(type(owner).__module__.rsplit('.',1)[0]+'.export_public')
        return public.snapshot(owner,ident)
    def workflow(self,ident):
        if not ident:return None
        owner=self.services['workflow_library'];public=import_module(type(owner).__module__.rsplit('.',1)[0]+'.export_public')
        return public.snapshot(owner,ident)
    def config(self):return dict(dialects=[{k:v for k,v in s.items() if k not in ('template','block_order')} for s in registry().values()],sources=['TEXT','STRUCTURED','PROMPT_LIBRARY','CHARACTER','MULTI_CAPTION','VIDEO_PLAN'],schema_version=1)
    def draft(self,body):
        intent,warnings=source_intent(body,self.services)
        intent=enrich(intent,body,self.services)
        model=self.model(body.get('model_id'))
        if model:intent['relations']['model_id']=body['model_id']
        if body.get('workflow_id'):
            self.workflow(body['workflow_id']);intent['relations']['workflow_id']=body['workflow_id']
        return dict(intent=intent,warnings=warnings,suggested_dialect=suggest(model.get('family') if model else None),model=model)
    def compare(self,body):
        if body.get('intent') is not None:
            intent=normalize(body['intent']);warnings=[]
        else:
            draft=self.draft(body);intent=draft['intent'];warnings=draft['warnings']
        targets=body.get('targets') or (['PONY','SDXL','FLUX','KREA2'] if intent['media_type']=='IMAGE' else ['MINIMAX_H3'])
        if not isinstance(targets,list) or not 1<=len(targets)<=5 or len(set(targets))!=len(targets):raise ValueError('Select 1–5 distinct dialects')
        outputs=[convert(intent,target,body.get('resolutions')) for target in targets]
        return dict(intent=intent,outputs=outputs,warnings=warnings)
    def save(self,body):
        intent=normalize(body.get('intent'))
        target=body.get('dialect_id')
        generated=convert(intent,target,body.get('resolutions'))
        if generated['status']!='READY':raise ValueError('Resolve LOCK conflicts before saving')
        edited=body.get('edited') or {}
        if not isinstance(edited,dict):raise ValueError('Invalid edits')
        values={key:edited.get(key,generated[key]) for key in ('prompt','negative','avoid')}
        for key,limit in [('prompt',40000),('negative',20000),('avoid',20000)]:
            if not isinstance(values[key],str) or len(values[key])>limit:raise ValueError('Invalid '+key)
        if not values['prompt'].strip():raise ValueError('Final Prompt is empty')
        notes=body.get('notes','');tags=body.get('tags',[])
        if not isinstance(notes,str) or len(notes)>4000 or not isinstance(tags,list) or len(tags)>50 or any(not isinstance(t,str) or len(t)>100 for t in tags):raise ValueError('Invalid notes or tags')
        model=self.model(body.get('model_id'))
        if model:intent['relations']['model_id']=body['model_id']
        if intent['relations'].get('workflow_id'):self.workflow(intent['relations']['workflow_id'])
        character_id=intent['relations'].get('character_id')
        edited_flag=any(values[key]!=generated[key] for key in values)
        record=dict(intent=intent,dialect_id=target,dialect_version=generated['dialect_version'],**values,
                    user_edited=edited_flag,notes=notes,tags=tags,model_id=body.get('model_id'),character_id=character_id)
        if body.get('save_prompt'):
            metadata=dict(source='Prompt Dialect Converter',dialect_id=target,dialect_version=generated['dialect_version'],
                source_intent=intent,avoid=values['avoid'],relations=intent['relations'],character_id=character_id,
                reference_ids=intent['relations'].get('reference_ids',[]),workflow_id=intent['relations'].get('workflow_id'),model_id=body.get('model_id'),user_edited=edited_flag)
            saved=prompts.save_prompt(dict(title=(body.get('title') or target+' · Converted Prompt')[:200],type='Video' if intent['media_type']=='VIDEO' else 'Image',
                model=model['filename'] if model else '',model_type=target,prompt=values['prompt'],negative_prompt=values['negative'],tags=tags,memo=notes,metadata=metadata))
            record['prompt_id']=saved['id']
        result=self.repository.save(record)
        return result
