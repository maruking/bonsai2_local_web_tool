"""Lazy owner public contracts avoid circular registry dependencies."""
from importlib import import_module


class Relations:
    def __init__(self, services): self.services=services

    def call(self, feature, module, function, *args):
        service=self.services.get(feature)
        if service is None: return None
        public=import_module(type(service).__module__.rsplit('.',1)[0]+'.'+module)
        return getattr(public,function)(service,*args)

    def snapshot(self, feature, ident):
        if not ident: return None
        try: return self.call(feature,'qa_public','snapshot',ident)
        except ValueError: return None

    def history(self,cid,offset=0):
        return {feature:self.call(feature,'character_public','history',cid,offset) or dict(items=[],counts={},next_offset=None,status='NOT_CONFIGURED') for feature in ('generation_qa','quality_gate')}

    def caption(self,ident):
        return self.call('multi_caption','character_public','snapshot',ident)

    def record(self,feature,ident):
        value=self.call(feature,'character_public','snapshot',ident)
        if not value: raise ValueError('Related feature is unavailable')
        return value

    def method(self,method):
        props=method['properties'];wid=props.get('workflow_id') or method['workflow']
        mids=props.get('model_ids',method['required_models'])
        workflow=self.snapshot('workflow_library',wid)
        models=[self.snapshot('model_registry',mid) for mid in mids]
        if method['name']=='Prompt Only' and not wid and not mids: status='READY'
        elif not wid and not mids: status='NOT_CONFIGURED'
        elif not workflow or workflow.get('status')=='MISSING': status='MISSING_WORKFLOW' if wid else 'NOT_CONFIGURED'
        elif any(m is None or m.get('status')=='MISSING' for m in models): status='MISSING_MODEL'
        elif not mids: status='PARTIAL'
        elif any(m.get('availability')!='ONLINE' or m.get('status')!='PRESENT' for m in models): status='UNKNOWN'
        elif workflow.get('status') not in ('READY','OK','PARSED','ACTIVE'): status='PARTIAL'
        else: status='READY'
        if props.get('training_required') and not props.get('training_complete') and status=='READY': status='PARTIAL'
        return dict(id=method['id'],name=method['name'],availability=status,workflow=workflow,models=models,
                    training_required=bool(props.get('training_required')),reference_type=props.get('reference_type','UNKNOWN'),properties=props,notes=method['notes'])
