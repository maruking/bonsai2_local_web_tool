"""Read selected Asset metadata through owner contracts; never analyze or scan files."""
from importlib import import_module
from pathlib import PurePosixPath
from backend.public import prompts
from .schema import SCHEMA,VERSION

def pick(record,*keys):return {key:record.get(key) for key in keys if key in record}

def section(feature,record,data=None,state='SAVED'):
    if not record:return None
    return dict(data=data if data is not None else record,provenance=dict(source_feature=feature,record_id=record.get('id'),record_version=record.get('version'),snapshot_time=record.get('updated') or record.get('updated_at') or record.get('created') or record.get('created_at'),state=state))

class Collector:
    def __init__(self,assets,services):self.assets=assets;self.services=services
    def owner(self,name,method,*args):
        service=self.services.get(name)
        if service is None:return None
        module=import_module(type(service).__module__.rsplit('.',1)[0]+'.export_public')
        return getattr(module,method)(service,*args)
    def collect(self,asset_id,fields,exported_at):
        asset=self.assets.get_metadata(asset_id)
        if asset['status']!='ready':raise ValueError('Asset is not ready')
        fields=set(fields);warnings=[]
        filename=PurePosixPath(asset['relative_path'].replace('\\','/')).name
        source=dict(asset_id=asset_id,filename=filename,extension=PurePosixPath(filename).suffix.lower(),media_type=asset['mime'],width=asset['width'],height=asset['height'],known_sha256=asset['sha256'],created=asset['created_at'],kind=asset['kind'],parent_asset_id=self.assets.parent_id(asset_id),source_feature=asset['source'],storage=dict(root_id=asset['root_id'],relative_path=asset['relative_path']))
        doc=dict(schema=SCHEMA,schema_version=VERSION,exported_at=exported_at,source=source)
        for key in ('prompt','tags','character','clothing','workflow','model','caption','qa','quality_gate','composition','color','background_remove'):doc[key]=None
        caption=self.owner('multi_caption','for_asset',asset_id) if fields.intersection(('caption','tags','prompt','workflow','character')) else None
        clothing=self.owner('clothing_analyzer','for_asset',asset_id) if 'clothing' in fields or 'character' in fields else None
        qa_pack=self.owner('generation_qa','for_asset',asset_id) if fields.intersection(('qa','quality_gate','character','prompt','workflow','model')) else None
        qa=(qa_pack or {}).get('latest');gate=self.owner('quality_gate','for_qa_ids',(qa_pack or {}).get('ids',[])) if 'quality_gate' in fields else None
        crop=self.owner('composition_crop','for_asset',asset_id) if 'composition' in fields else None
        color=self.owner('color_recolor','for_asset',asset_id) if 'color' in fields else None
        bg=self.owner('advanced_background_remove','for_asset',asset_id) if 'background_remove' in fields else None
        linked=self.owner('character_manager','for_asset',asset) if 'character' in fields else None
        if caption and 'caption' in fields:
            doc['caption']=section('multi_caption',caption,pick(caption,'selected','engines','normalized','outputs','tags','status','notes','character_id','workflow_id'))
        if clothing and 'clothing' in fields:
            doc['clothing']=section('clothing_analyzer',clothing,pick(clothing,'mode','state','items','layers','relations','captions','notes','reference_ids','ai_status'))
        if qa and 'qa' in fields:
            doc['qa']=section('generation_qa',qa,pick(qa,'decision','candidate','metrics','issues','summary','notes','mode','ai_status','decision_manual','analyzer_version'))
        if gate and 'quality_gate' in fields:
            doc['quality_gate']=section('quality_gate',gate,pick(gate,'decision','user_decision','rule_version','package','notes','source_qa_id','source_version'))
        if crop and 'composition' in fields:
            doc['composition']=section('composition_crop',crop,pick(crop,'intent','target_ratio','plan','notes','review','source_sha256'))
        if color and 'color' in fields:
            doc['color']=section('color_recolor',color,pick(color,'palette','region','recipe','scope','notes','source_sha256'))
        if bg and 'background_remove' in fields:
            results=[pick(r,'backend_kind','backend_id','engine','output_asset_id','metrics','review_status','preferred','notes','seconds') for r in bg.get('results',[])]
            doc['background_remove']=section('advanced_background_remove',bg,dict(recommendation=bg.get('recommendation'),results=results,notes=bg.get('notes'),source_asset_id=bg.get('source_asset_id')))
        if linked:
            character,ref=linked['character'],linked['reference'];attrs=character.get('attributes') or []
            c=dict(id=character['id'],name=character['name'],lock=[a for a in attrs if a.get('lock_state')=='LOCK'],variable=[a for a in attrs if a.get('lock_state')=='VARIABLE'],reference=pick(ref,'id','type','view_angle','framing','expression','clothing','body_coverage','source_workflow','source_model','created_at','notes','advanced'),preferences=character.get('preferences'))
            if 'character' in fields:doc['character']=section('character_manager',character,c)
        else:
            ref=None
            candidates=[(qa or {}).get('context',{}).get('character'),(clothing or {}).get('character'),(crop or {}).get('context',{}).get('character'),(color or {}).get('context',{}).get('character'),(bg or {}).get('context',{}).get('character')]
            candidates=[c for c in candidates if isinstance(c,dict) and c.get('id')]
            if candidates and 'character' in fields:
                ids={c['id'] for c in candidates}
                if len(ids)>1:warnings.append('Conflicting saved Character relations; Character omitted')
                else:
                    c=candidates[0];doc['character']=section('saved_relation',c,pick(c,'id','name','attributes','locks','preferences'),state='SAVED_SNAPSHOT')
        relation_sources=[(ref or {}).get('advanced') or {},(qa or {}).get('context') or {},caption or {},(bg or {}).get('context') or {}]
        def relation_id(key):
            values=[]
            for item in relation_sources:
                v=item.get(key+'_id') or item.get(key)
                if isinstance(v,dict):v=v.get('id')
                if isinstance(v,str) and v:values.append(v)
            if len(set(values))>1:warnings.append('Conflicting '+key+' relations; first explicit ID used')
            return values[0] if values else None
        prompt_id=relation_id('prompt')
        if not prompt_id and caption:
            prompt_id=next((x.get('prompt_id') for x in caption.get('saved',[]) if x.get('prompt_id')),None)
        if prompt_id and 'prompt' in fields:
            try:
                p=prompts.get_prompt(prompt_id);doc['prompt']=section('prompt_library',p,pick(p,'id','version','title','type','model','model_type','prompt','negative_prompt','tags','memo','reference','metadata'))
            except ValueError:warnings.append('Linked Prompt unavailable: '+prompt_id)
        if 'workflow' in fields:
            wid=relation_id('workflow')
            if wid:
                try:
                    w=self.owner('workflow_library','snapshot',wid);doc['workflow']=section('workflow_library',w,w)
                except ValueError:warnings.append('Linked Workflow unavailable: '+wid)
        if 'model' in fields:
            mid=relation_id('model')
            if mid:
                try:
                    m=self.owner('model_registry','snapshot',mid);doc['model']=section('model_registry',m,m)
                except ValueError:warnings.append('Linked Model unavailable: '+mid)
        if 'tags' in fields:
            value=(caption or {}).get('tags') or ((ref or {}).get('advanced') or {}).get('tags') or ((doc['prompt'] or {}).get('data') or {}).get('tags')
            if value:doc['tags']=section('multi_caption' if caption and caption.get('tags') else 'character_manager' if ref and ref.get('advanced',{}).get('tags') else 'prompt_library',caption if caption and caption.get('tags') else ref or (doc['prompt'] or {}).get('data'),value)
        for field in fields:
            if doc.get(field) is None:warnings.append(field+' metadata not available for '+filename)
        return doc,warnings,ref

def training_eligible(reference,include_synthetic):
    if not reference:return False,'No registered Character Reference / LoRA selection'
    data=reference.get('advanced') or {}
    if not data.get('include_lora'):return False,'LoRA include is OFF'
    if data.get('quality_status')=='REJECT':return False,'Reference is REJECT'
    synthetic=reference.get('type')=='SYNTHETIC' or bool(data.get('parent_reference_ids'))
    if synthetic and not (include_synthetic and data.get('include_synthetic')):return False,'Synthetic inclusion is not opted in'
    return True,''
