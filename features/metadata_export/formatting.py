"""Deterministic UTF-8 sidecars and tabular manifests."""
import csv,io,json,re
from pathlib import PurePosixPath

RESERVED={'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}

def safe_stem(filename):
    stem=PurePosixPath(str(filename).replace('\\','/')).stem
    stem=re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_',stem).strip(' .')[:100]
    if not stem or stem.upper() in RESERVED:stem='asset_'+stem
    return stem

def sidecar_name(filename,extension,used,policy,exists=lambda name:False):
    stem=safe_stem(filename);base=stem+extension
    if base.lower() not in used and not exists(base):used.add(base.lower());return base
    if policy=='SKIP':return None
    for number in range(2,10000):
        candidate=f'{stem}_{number:03d}{extension}'
        if candidate.lower() not in used and not exists(candidate):used.add(candidate.lower());return candidate
    raise ValueError('Too many filename collisions')

def txt_content(envelope,mode):
    value=lambda key: (envelope.get(key) or {}).get('data')
    tags=value('tags') or []
    caption=value('caption') or {};outputs=caption.get('outputs') or {}
    prompt=value('prompt') or {}
    if mode=='TAGS':return ', '.join(str(x) for x in tags)
    if mode=='CAPTION':return str(outputs.get('recommended_caption') or caption.get('normalized',{}).get('caption') or (value('character') or {}).get('reference',{}).get('advanced',{}).get('caption') or '')
    if mode=='PROMPT':return str(prompt.get('prompt') or outputs.get('recommended_prompt') or '')
    if mode=='PROMPT_NEGATIVE':
        positive=str(prompt.get('prompt') or outputs.get('recommended_prompt') or '')
        negative=str(prompt.get('negative_prompt') or outputs.get('negative') or '')
        return positive+('\nNegative: '+negative if negative else '')
    raise ValueError('Unknown TXT content mode')

def json_line(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n'

def csv_manifest(rows):
    fields=['asset_id','filename','known_sha256','character','caption','tags','prompt','negative_prompt','workflow','model','qa_decision','gate_decision','background_review','metadata_json']
    out=io.StringIO(newline='');writer=csv.DictWriter(out,fieldnames=fields,lineterminator='\n');writer.writeheader()
    for doc in rows:
        data=lambda key:(doc.get(key) or {}).get('data') or {}
        caption=data('caption').get('outputs') or {};prompt=data('prompt');background=data('background_remove')
        review=next((r.get('review_status') for r in background.get('results',[]) if r.get('preferred')),None)
        writer.writerow(dict(asset_id=doc['source']['asset_id'],filename=doc['source']['filename'],known_sha256=doc['source']['known_sha256'],character=data('character').get('name'),caption=caption.get('recommended_caption'),tags=', '.join(data('tags') if isinstance(data('tags'),list) else []),prompt=prompt.get('prompt') or caption.get('recommended_prompt'),negative_prompt=prompt.get('negative_prompt'),workflow=data('workflow').get('name'),model=data('model').get('filename'),qa_decision=data('qa').get('decision'),gate_decision=data('quality_gate').get('decision'),background_review=review,metadata_json=json.dumps(doc,ensure_ascii=False,sort_keys=True,allow_nan=False)))
    return out.getvalue()
