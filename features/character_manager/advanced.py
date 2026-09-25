"""Advanced Character orchestration. All image analysis remains explicitly invoked."""
import json
from copy import deepcopy
from backend.public import characters, prompts, workbench
from backend.services.search import result, page
from .advanced_repository import Repository, REFERENCE_DEFAULTS
from .coverage import config, summarize
from .prompting import compose


class Service:
    def __init__(self,database,assets,relations):
        self.repository=Repository(database);self.assets=assets;self.relations=relations

    def get(self,cid,history=True):
        c=characters.get_character_profile(cid)
        details,prefs=self.repository.details(cid);c['preferences']=prefs
        for ref in c['references']:
            ref['advanced']=dict(deepcopy(REFERENCE_DEFAULTS),version=0,**{k:v for k,v in details.get(ref['id'],{}).items() if k!='version'})
            ref['advanced']['version']=details.get(ref['id'],{}).get('version',0)
            ref['asset_id']=self.assets.find_registered('characters',ref['asset'])
        c['advanced_updated_at']=max([c['updated_at'],prefs.get('updated_at','')]+[r['advanced'].get('updated_at','') for r in c['references']])
        c['advanced_summary']=summarize(c,config())
        c['method_availability']=[self.relations.method(m) for m in c['methods']]
        for method in c['method_availability']:
            required=method.get('reference_type')
            if required and required not in ('UNKNOWN','ANY') and method['availability']=='READY' and not any(r['type']==required and r['advanced']['quality_status']!='REJECT' for r in c['references']):
                method['availability']='PARTIAL'
                method['notes']+=' / Required reference type is unavailable'
        if history: c['history']=self.relations.history(cid)
        return c

    def save_reference(self,body):
        c=self.get(body['character_id'],False);rid=body['reference_id'];refs={r['id']:r for r in c['references']}
        if rid not in refs: raise ValueError('Reference not found')
        value=body.get('metadata')
        if not isinstance(value,dict) or set(value)-set(REFERENCE_DEFAULTS): raise ValueError('Invalid reference metadata')
        current=refs[rid]['advanced'];data={k:deepcopy(value.get(k,current[k])) for k in REFERENCE_DEFAULTS}
        for key in ('style','sheet_type','caption','multi_caption_id','workflow_id','model_id','prompt_id','qa_id','gate_id'):
            if not isinstance(data[key],str) or len(data[key])>4000: raise ValueError('Invalid '+key)
        if data['quality_status'] not in ('UNREVIEWED','PASS','REVIEW','REJECT'): raise ValueError('Invalid quality status')
        for key in ('include_lora','include_faceswap','include_synthetic'):
            if type(data[key]) is not bool: raise ValueError('Invalid selection')
        for key in ('included_views','sheet_slots','parent_reference_ids','tags'):
            if not isinstance(data[key],list) or len(data[key])>100 or any(not isinstance(x,str) or len(x)>200 for x in data[key]): raise ValueError('Invalid '+key)
            data[key]=list(dict.fromkeys(data[key]))
        if set(data['included_views'])-{'FRONT','LEFT_45','RIGHT_45','LEFT_PROFILE','RIGHT_PROFILE','BACK','TOP','BOTTOM','UNKNOWN'}: raise ValueError('Unknown sheet view')
        if set(data['sheet_slots'])-set(config()['slots']): raise ValueError('Unknown sheet coverage slot')
        if not isinstance(data['sidecar'],dict) or len(json.dumps(data['sidecar']))>10000: raise ValueError('Invalid sidecar')
        graph={r:refs[r]['advanced']['parent_reference_ids'] for r in refs};graph[rid]=data['parent_reference_ids']
        def visit(node,path):
            if node not in graph: raise ValueError('Parent must belong to this Character')
            if node in path: raise ValueError('Synthetic lineage cycle')
            for parent in graph[node]: visit(parent,path|{node})
        visit(rid,set())
        if data['multi_caption_id']:
            caption=self.relations.caption(data['multi_caption_id'])
            if not caption or not self.same_asset(caption.get('source_asset_id'),refs[rid]['asset_id']): raise ValueError('Caption must reference the same asset or cached SHA identity')
        for key,owner in (('workflow_id','workflow_library'),('model_id','model_registry')):
            if data[key] and not self.relations.snapshot(owner,data[key]): raise ValueError('Unknown cached '+key)
        if data['prompt_id']: prompts.get_prompt(data['prompt_id'])
        for key,owner in (('qa_id','generation_qa'),('gate_id','quality_gate')):
            if data[key]:
                linked=self.relations.record(owner,data[key]);qa=linked.get('qa',linked)
                if qa.get('context',{}).get('character',{}).get('id')!=c['id']: raise ValueError('QA/Gate belongs to another Character')
                if not self.same_asset(qa.get('source_asset_id'),refs[rid]['asset_id']): raise ValueError('QA/Gate must reference the same asset or cached SHA identity')
        self.repository.save(c['id'],rid,data,body['version'])
        return self.get(c['id'])

    def same_asset(self,left,right):
        if not left or not right: return False
        if left==right: return True
        a,b=self.assets.get_metadata(left),self.assets.get_metadata(right)
        return bool(a.get('sha256') and a['sha256']==b.get('sha256'))

    def import_caption(self,body):
        c=self.get(body['character_id'],False)
        ref=next((r for r in c['references'] if r['id']==body['reference_id']),None)
        if not ref or not ref['advanced']['multi_caption_id']: raise ValueError('Link a saved caption first')
        saved=self.relations.caption(ref['advanced']['multi_caption_id'])
        if not self.same_asset(saved['source_asset_id'],ref['asset_id']): raise ValueError('Caption source mismatch')
        return self.save_reference(dict(body,metadata=dict(caption=saved.get('outputs',{}).get('generic',''),tags=saved.get('tags',[]))))

    def save_preferences(self,body):
        c=self.get(body['character_id'],False);values=body.get('preferred_references',{})
        if not isinstance(values,dict) or set(values)-{'face_identity','full_body','clothing','style'}: raise ValueError('Invalid preferred purpose')
        valid={r['id'] for r in c['references'] if r['advanced']['quality_status']!='REJECT'}
        if any(v not in valid for v in values.values() if v): raise ValueError('Invalid preferred reference')
        self.repository.save(c['id'],None,dict(preferred_references={k:v for k,v in values.items() if v}),body['version'])
        return self.get(c['id'])

    def prepare(self,body):
        c=self.get(body['character_id'],False);preset=body.get('preset','general');coverage=c['advanced_summary']['coverage'].get(preset)
        slot=next((s for s in (coverage or {}).get('missing',[]) if s['id']==body.get('slot_id')),None)
        if not slot: raise ValueError('Choose a missing slot')
        prompt=compose(c,dict(body,camera='Create a strict reference: '+slot['label'],expression=slot.get('expression','')),workbench.presets())
        return dict(prompt,target_slot=slot,locked_attributes=[a for a in c['attributes'] if a['lock_state']=='LOCK'],
                    current_references=[dict(id=r['id'],type=r['type'],quality=r['advanced']['quality_status']) for r in c['references']],
                    methods=c['method_availability'],status='Prepared only; select method explicitly. No generation executed.')

    def prompt(self,body):
        c=self.get(body['character_id'],False)
        p=compose(c,body,workbench.presets())
        method=next((m for m in c['method_availability'] if m['name']==p['method']),None)
        workflow=method.get('workflow') if method else None
        models=[m for m in method.get('models',[]) if m] if method else []
        p.update(workflow_id=workflow['id'] if workflow else None,workflow_snapshot=workflow,model_snapshots=models,
                 model_registry_location_id=models[0]['id'] if len(models)==1 else None)
        return p

    def save_prompt(self,body):
        p=self.prompt(body)
        text=body.get('prompt',p['prompt'])
        if not isinstance(text,str) or not text.strip() or len(text)>30000: raise ValueError('Invalid prompt')
        # Edited text must retain each LOCK value; explicit Profile edits are the escape hatch.
        if any(a['value'] not in text for a in p['profile_snapshot']['attributes'] if a['lock_state']=='LOCK' and a['value']): raise ValueError('Edited prompt removed a LOCK value; restore it or explicitly update the Profile')
        return prompts.save_prompt(dict(title=p['character_name']+' · '+p['model_type'],type='Image',model_type=p['model_type'],
                                        prompt=text,negative_prompt='',tags=p['tags'],reference=None,
                                        metadata=dict(source='Character Manager Advanced',**p)))

    def search(self,q):
        # Bounded metadata page; no images, GPU, hashes, or full-library analysis.
        offset=q.offset;rows=characters.list_characters(50,offset,'');items=[]
        allowed={'missing_profile','has_synthetic','lora_ready','faceswap_ready','has_qa_retry','has_gate_review'}
        if set(q.filters)-allowed: raise ValueError('Unknown Character filter')
        for base in rows:
            c=self.get(base['id']);s=c['advanced_summary'];h=c['history']
            flags=dict(missing_profile=any(v!='Defined' for v in s['profile'].values()),has_synthetic=bool(s['counts'].get('SYNTHETIC')),
                       lora_ready=s['readiness']['lora']['readiness'] in ('GOOD','AVAILABLE'),faceswap_ready=s['readiness']['faceswap']['readiness'] in ('GOOD','AVAILABLE'),
                       has_qa_retry=bool(h['generation_qa']['counts'].get('RETRY')),has_gate_review=bool(h['quality_gate']['counts'].get('REVIEW')))
            haystack=json.dumps(dict(character=base,summary=s,details=[r['advanced'] for r in c['references']]),ensure_ascii=False).lower()
            if any(w.lower() not in haystack for w in q.text.split()) or any(value and not flags[key] for key,value in q.filters.items()): continue
            items.append(result('characters','character_manager',c['id'],c['name'],c['notes'],'character',metadata=dict(flags=flags,coverage=s['generic_readiness']['percent'],readiness={k:v['readiness'] for k,v in s['readiness'].items()})))
            if len(items)>=q.limit: break
        consumed=rows.index(base)+1 if rows else 0
        return dict(items=items,next_offset=offset+consumed if consumed<len(rows) or len(rows)==50 else None)
