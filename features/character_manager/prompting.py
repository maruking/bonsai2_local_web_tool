"""CPU prompt blocks; LOCK is preserved, scene edits only replace VARIABLE."""
from copy import deepcopy


def compose(character, body, presets):
    target=body.get('target','krea2')
    if target not in presets: raise ValueError('Invalid target')
    fields={k:body.get(k,'') for k in ('scene','movement','clothing','expression','camera')}
    if any(not isinstance(v,str) or len(v)>2000 for v in fields.values()): raise ValueError('Invalid prompt input')
    refs=character['references'];rid=body.get('reference_id') or character['preferences']['preferred_references'].get('face_identity') or character['main_reference_id']
    ref=next((r for r in refs if r['id']==rid),None)
    if rid and (not ref or ref['advanced']['quality_status']=='REJECT'): raise ValueError('Choose a valid non-rejected preferred reference')
    method=next((m for m in character['methods'] if m['name']==body.get('method')),None)
    if body.get('method') and not method: raise ValueError('Unknown consistency method')
    blocks={k:[] for k in ('IDENTITY','HAIR','FACE','BODY','CLOTHING','ACCESSORIES','ACTION','SCENE','CAMERA','STYLE','CONSISTENCY INSTRUCTION')}
    blocks['IDENTITY']=[character['name']]
    for a in character['attributes']:
        clothing=a['category']=='CLOTHING' or any(k in a['name'].lower() for k in ('cloth','dress','outfit'))
        expression='expression' in a['name'].lower()
        override=fields['clothing'] if clothing else fields['expression'] if expression else ''
        if override and a['lock_state']=='LOCK': raise ValueError(a['name']+' is LOCK; change it explicitly to VARIABLE before overriding')
        if not a['value'] or override: continue
        category=a['category'] if a['category'] in blocks else 'FACE' if a['category'] in ('FACE','EYES','SKIN') else 'IDENTITY'
        blocks[category].append(a['name']+': '+a['value']+(' [LOCK]' if a['lock_state']=='LOCK' else ''))
    blocks['CLOTHING'] += [fields['clothing']] if fields['clothing'] else []
    blocks['FACE'] += ['Expression: '+fields['expression']] if fields['expression'] else []
    blocks['ACTION']=[fields['movement']];blocks['SCENE']=[fields['scene']];blocks['CAMERA']=[fields['camera']]
    blocks['CONSISTENCY INSTRUCTION']=['Preserve all LOCK attributes. Do not invent outfit changes.']
    if method: blocks['CONSISTENCY INSTRUCTION'].append('Consistency method: '+method['name'])
    if ref: blocks['CONSISTENCY INSTRUCTION'].append('Use the selected '+ref['type']+' reference for character consistency; synthetic is not original evidence.')
    blocks={k:'; '.join(v for v in values if v) for k,values in blocks.items()}
    separator=', ' if presets[target]['style']=='tags' else '. '
    props=method['properties'] if method else {}
    return dict(character_id=character['id'],character_name=character['name'],target=target,model_type=presets[target]['label'],blocks=blocks,
                prompt=separator.join(v for v in blocks.values() if v),negative_prompt='',tags=character['tags'],
                reference_id=rid,reference_ids=[rid] if rid else [],reference_asset_ids=[ref['asset_id']] if ref and ref.get('asset_id') else [],
                method=method['name'] if method else None,method_snapshot=deepcopy(method),workflow=props.get('workflow_id') or (method['workflow'] if method else None),
                model_ids=props.get('model_ids',method['required_models'] if method else []),profile_snapshot={k:deepcopy(character[k]) for k in ('id','name','description','tags','attributes','updated_at')},used_bonsai=False)
