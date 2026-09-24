"""Conservative filename/hash/explicit-alias matching; never fuzzy identity guesses."""
from .repository import normalize
TYPE_MAP={'Checkpoint':{'checkpoint'},'Diffusion Model':{'diffusion_model','unet'},'LoRA':{'lora'},'VAE':{'vae'},'Text Encoder':{'text_encoder','clip'},'ControlNet':{'controlnet'},'Upscaler':{'upscale_model'}}

def match(reference,locations,aliases,storage_states):
    eligible=[r for r in locations if r['status']=='PRESENT']
    types=TYPE_MAP.get(reference.get('type'))
    if types:eligible=[r for r in eligible if r['model_type'] in types or r['model_type']=='other']
    raw=reference['raw_filename'].replace('\\','/');name=raw.split('/')[-1]
    candidates=[r for r in eligible if r['filename']==name];method='exact_filename'
    if '/' in raw and candidates:
        precise=[r for r in candidates if r['relative_path'].endswith('/'+raw) or r['relative_path']==raw]
        if precise:candidates=precise;method='exact_relative_path'
    if not candidates:candidates=[r for r in eligible if r['normalized_filename']==normalize(name)];method='normalized_filename'
    if not candidates and reference.get('sha256'):
        candidates=[r for r in locations if r['status']=='PRESENT' and r['sha256']==reference['sha256'].lower()];method='hash'
    if not candidates:
        identities={a['model_id'] for a in aliases if normalize(a['alias'])==normalize(name)}
        candidates=[r for r in locations if r['status']=='PRESENT' and r['model_id'] in identities];method='manual_alias'
    per_storage={}
    for code,state in storage_states.items():
        local=[r for r in candidates if r['storage_code']==code]
        per_storage[code]='STORAGE_OFFLINE' if state!='AVAILABLE' else 'MULTIPLE' if len({r['model_id'] for r in local})>1 else 'FOUND' if local else 'MISSING'
    online=[r for r in candidates if storage_states.get(r['storage_code'])=='AVAILABLE']
    identities={r['model_id'] for r in online}
    status='MULTIPLE' if len(identities)>1 else 'FOUND' if online else 'STORAGE_OFFLINE' if any(s!='AVAILABLE' for s in storage_states.values()) else 'MISSING'
    return dict(reference_id=reference['reference_id'],workflow_id=reference['workflow_id'],name=reference['raw_filename'],type=reference['type'],status=status,match_type=method if candidates else 'none',confidence='HIGH' if method=='hash' else 'MANUAL' if method=='manual_alias' else 'MEDIUM' if candidates else 'UNKNOWN',storages=per_storage,locations=[{k:r[k] for k in ('id','model_id','storage_code','relative_path','status')} for r in candidates])
