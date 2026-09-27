"""Read-only adapters for saved owner data; no re-analysis or cross-owner SQL."""
import re
from importlib import import_module
from backend.public import prompts
from .intent import normalize, strings


def _block(kind,value,source,key=None,locked=False,relation=None):
    return dict(kind=kind,value=str(value),source=source,key=key or kind.lower(),locked=locked,relation=relation)


def source_intent(body,services):
    mode=body.get('source_type','TEXT')
    media=body.get('media_type','IMAGE')
    ident=body.get('source_id')
    blocks=[];relations={};timeline=[];warnings=[]
    if mode=='STRUCTURED':return normalize(body.get('intent',{})),warnings
    if mode=='TEXT':
        value=body.get('text','')
        if not isinstance(value,str) or not value.strip() or len(value)>12000:raise ValueError('Enter text up to 12000 characters')
        blocks.append(_block('SUBJECT',value.strip(),'USER'))
        warnings.append('Free text is kept verbatim; no semantic parsing or AI inference was performed')
    elif mode=='PROMPT_LIBRARY':
        record=prompts.get_prompt(ident)
        media='VIDEO' if record['type']=='Video' else 'IMAGE'
        source=(record.get('metadata') or {}).get('source_intent')
        if isinstance(source,dict) and source.get('schema')=='maru.prompt.intent':
            saved=normalize(source);blocks.extend(saved['blocks']);timeline=saved['timeline'];relations.update(saved['relations'])
        else:
            blocks.append(_block('SUBJECT',record['prompt'],'PROMPT_LIBRARY'))
            if record.get('negative_prompt'):blocks.append(_block('NEGATIVE',record['negative_prompt'],'PROMPT_LIBRARY'))
        relations['prompt_id']=record['id']
    elif mode=='CHARACTER':
        owner=services['character_manager'];record=owner.get(ident,False)
        relations['character_id']=record['id']
        blocks.append(_block('IDENTITY',record['name'],'CHARACTER_STATE',relation=ident))
        for attr in record.get('attributes',[]):
            if not attr.get('value'):continue
            name=attr.get('name','attribute');category=attr.get('category','IDENTITY').upper()
            kind=category if category in ('HAIR','BODY','CLOTHING','ACCESSORIES','IDENTITY') else 'FACE'
            state=attr.get('lock_state','VARIABLE')
            blocks.append(_block(kind,name+': '+attr['value'],'CHARACTER_LOCK' if state=='LOCK' else 'CHARACTER_VARIABLE',
                                 key=re.sub('[^a-z0-9_.-]','_',name.lower())[:100],locked=state=='LOCK',relation=ident))
        prefs=record.get('preferences') or {};relations['reference_ids']=list(dict.fromkeys(x for x in (prefs.get('preferred_references') or {}).values() if isinstance(x,str) and x))
    elif mode=='MULTI_CAPTION':
        owner=services['multi_caption'];public=import_module(type(owner).__module__.rsplit('.',1)[0]+'.export_public')
        record=public.by_id(owner,ident);normalized=record.get('normalized') or {}
        mapping={'subjects':'SUBJECT','hair':'HAIR','clothing':'CLOTHING','pose':'POSE','expression':'EXPRESSION','scene':'SCENE','environment':'ENVIRONMENT','camera':'CAMERA','composition':'COMPOSITION','lighting':'LIGHTING','style':'STYLE'}
        for field,kind in mapping.items():
            for value in strings(normalized.get(field)):blocks.append(_block(kind,value,'MULTI_CAPTION',relation=ident))
        relations.update(multi_caption_id=ident,source_asset_id=record.get('source_asset_id'))
        if not blocks:warnings.append('Saved normalized intermediate is empty; raw engine output was not used')
    elif mode=='VIDEO_PLAN':
        media='VIDEO'
        if ident:
            record=prompts.get_prompt(ident);metadata=record.get('metadata') or {}
            plan=metadata.get('video_plan');analysis=metadata.get('image_analysis') or {}
            if not isinstance(plan,dict):raise ValueError('Prompt has no saved Video Plan')
            relations['prompt_id']=ident
        else:
            plan=body.get('video_plan');analysis=body.get('analysis') or {}
        from video_prompt import validate_plan
        plan=validate_plan(plan)
        for key,kind in [('subject','SUBJECT'),('hair','HAIR'),('clothing','CLOTHING'),('environment','ENVIRONMENT'),('lighting','LIGHTING'),('composition','COMPOSITION')]:
            if analysis.get(key):blocks.append(_block(kind,analysis[key],'VIDEO_MOTION_PLAN'))
        for key,value in plan['motion'].items():
            if value:blocks.append(_block('MOTION',value,'VIDEO_MOTION_PLAN',key='motion.'+key))
        if plan.get('camera_custom'):blocks.append(_block('CAMERA',plan['camera_custom'],'VIDEO_MOTION_PLAN'))
        else:blocks.append(_block('CAMERA',plan['camera'],'VIDEO_MOTION_PLAN'))
        for value in plan['avoid']:blocks.append(_block('AVOID',value,'VIDEO_MOTION_PLAN'))
        timeline=plan['timeline'];relations['video_plan_source']=ident or 'USER'
    else:raise ValueError('Unknown source type')
    value=normalize(dict(media_type=media,blocks=blocks,timeline=timeline,relations=relations,source_type=mode))
    return value,warnings


def enrich(intent,body,services):
    """Explicit saved relations only; every added block retains its owner."""
    extra=[];relations=intent['relations']
    for key,owner_name in [('clothing_id','clothing_analyzer'),('color_id','color_recolor'),('composition_id','composition_crop'),('qa_id','generation_qa'),('quality_gate_id','quality_gate')]:
        ident=body.get(key)
        if not ident:continue
        record=services[owner_name].get(ident)
        relations[key]=ident
        if key=='clothing_id':
            for item in record.get('items',[]):
                values=[item.get(k) for k in ('color','material','pattern','condition') if item.get(k)]
                values.extend(item.get('decoration') or [])
                name=item.get('name') or item.get('category','clothing')
                extra.append(_block('CLOTHING',' '.join([*values,name]),'CLOTHING',key='clothing.'+str(item.get('item_id','item')),relation=ident))
        elif key=='color_id':
            recipe=record.get('recipe') or {}
            if recipe.get('status')=='BLOCKED_LOCK':raise ValueError('Saved Color Recipe is blocked by Character LOCK')
            if recipe.get('instruction'):extra.append(_block('STYLE',recipe['instruction'],'COLOR_RECIPE',relation=ident))
            domain=recipe.get('target_domain')
            kind={'hair':'HAIR','clothing':'CLOTHING','accessories':'ACCESSORIES'}.get(domain)
            if kind and recipe.get('instruction'):
                for locked in intent['blocks']:
                    if locked['kind']==kind and locked['locked']:
                        extra.append(_block(kind,recipe['instruction'],'COLOR_RECIPE',key=locked['key'],relation=ident))
            for value in recipe.get('avoid') or []:extra.append(_block('AVOID',value,'COLOR_RECIPE',relation=ident))
        elif key=='composition_id':
            plan=record.get('plan') or {}
            phrase='; '.join(str(x) for x in (record.get('intent'),record.get('target_ratio'),plan.get('shot_type'),plan.get('framing')) if x)
            if phrase:extra.append(_block('COMPOSITION',phrase,'COMPOSITION',relation=ident))
        elif key=='qa_id':
            for issue in record.get('issues') or []:
                if not isinstance(issue,dict) or issue.get('status')=='Dismissed':continue
                value=issue.get('observation') or issue.get('description')
                if isinstance(value,str) and value:extra.append(_block('AVOID','Avoid observed issue: '+value,'GENERATION_QA',relation=ident))
        else:
            package=record.get('package') or {}
            for item in package.get('negative_candidates') or []:
                value=item.get('text') if isinstance(item,dict) else item
                if isinstance(value,str) and value:extra.append(_block('NEGATIVE',value,'QUALITY_GATE',relation=ident))
            for item in package.get('avoid_candidates') or []:
                if isinstance(item,dict) and item.get('text'):extra.append(_block('AVOID',item['text'],'QUALITY_GATE',relation=ident))
            for value in strings(package.get('avoid_instructions')):
                extra.append(_block('AVOID',value,'QUALITY_GATE',relation=ident))
            for item in package.get('retry_conditions') or []:
                if isinstance(item,dict) and item.get('verification'):extra.append(_block('AVOID','Retry condition: '+str(item['verification']),'QUALITY_GATE',relation=ident))
    return normalize(dict(media_type=intent['media_type'],blocks=intent['blocks']+extra,
                          timeline=intent['timeline'],relations=relations,source_type=intent['source_type']))
