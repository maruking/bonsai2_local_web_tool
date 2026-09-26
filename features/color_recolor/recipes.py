"""Text-only plans. LOCK checks are server-side and fail closed for broad scopes."""
from .colors import compare

FLAGS=('preserve_luminance','preserve_texture','preserve_pattern','preserve_material_appearance')
REGIONS=('face','skin','hair','background','accessories','other clothing items')

def build(run,b,settings,dialects):
    model=b.get('model','generic')
    if model not in dialects:raise ValueError('Unsupported prompt dialect')
    domain=b.get('target_domain','clothing')
    if domain not in ('clothing','hair','background','accessories','whole','other'):raise ValueError('Invalid target domain')
    mappings=b.get('mappings',[])
    if not isinstance(mappings,list) or not 1<=len(mappings)<=8:raise ValueError('Select 1–8 colors')
    palette={e['palette_id']:e for e in run['palette']};seen=set();rows=[]
    for m in mappings:
        pid=m.get('palette_id');action=m.get('action')
        if pid not in palette or pid in seen or action not in ('change','preserve'):raise ValueError('Invalid or duplicate palette selection')
        seen.add(pid);e=palette[pid];v=compare(e['rgb'],m.get('target') if action=='change' else e['rgb'],settings)
        rows.append(dict(v,palette_id=pid,action=action))
    context=run['context'];attrs=(context.get('character') or {}).get('attributes',[]);warnings=[]
    for a in attrs:
        if a.get('lock_state')!='LOCK':continue
        text=(str(a.get('category',''))+' '+str(a.get('name',''))).lower()
        affected=domain in ('whole','other') or domain=='hair' and 'hair' in text or domain in ('clothing','accessories') and any(k in text for k in ('clothing','outfit','dress','accessor'))
        if affected:warnings.append('Character LOCK: '+a.get('name','')+' = '+a.get('value',''))
    override=b.get('override_lock',False)
    if type(override) is not bool:raise ValueError('LOCK override must be explicit boolean')
    blocked=bool(warnings and not override and any(r['action']=='change' for r in rows))
    flags={k:b.get(k,True) for k in FLAGS}
    if any(type(v) is not bool for v in flags.values()):raise ValueError('Preserve flags must be boolean')
    preserve=b.get('preserve_regions',list(REGIONS))
    if not isinstance(preserve,list) or any(x not in REGIONS for x in preserve):raise ValueError('Unknown preserve region')
    item=run.get('target_item')
    if item and domain not in ('clothing','accessories'):raise ValueError('A Clothing item must use the clothing/accessories target domain')
    if not blocked and domain in preserve and any(r['action']=='change' for r in rows):raise ValueError('Target domain is also protected; uncheck its Preserve region before generating')
    label=(item or {}).get('name') or domain
    instructions=[];tags=[];avoid=[]
    for r in rows:
        target=r['target'];src=r['source']
        if r['action']=='preserve':
            instructions.append(f"Keep {src['name']} ({src['hex']}) details unchanged.");avoid.append(f"Do not alter {src['hex']} details.")
        else:
            instructions.append(f"Change {label} from {src['name']} ({src['hex']}) to {target['name']} ({target['hex']}).");tags.append(f"{target['name']} {label} ({target['hex']})")
    protected=[]
    if flags['preserve_luminance']:protected+=['existing shading and folds']
    if flags['preserve_texture']:protected+=['fabric texture']
    if flags['preserve_pattern']:protected+=['patterns, embroidery, lace and prints']
    if flags['preserve_material_appearance']:protected+=['material appearance']
    if protected:instructions.append('Preserve '+', '.join(protected)+'.')
    avoid+=['Do not alter '+r+'.' for r in preserve]
    instructions+=avoid
    prompt=' '.join(instructions)
    # Preserve instructions remain in tag dialects regardless of mapping order.
    if model in ('pony','sdxl'):prompt=', '.join(tags)+'. '+' '.join(i for i in instructions if not i.startswith('Change '))
    evidence=[]
    if run.get('warning'):evidence.append(run['warning'])
    gate=context.get('gate')
    if gate:
        evidence.append('Saved Quality Gate: '+str(gate.get('decision')))
        for key in ('manual_review_notes','avoid_instructions','retry_conditions'):
            evidence.extend(str(v) for v in (gate.get('package') or {}).get(key,[]))
    for issue in (context.get('qa') or {}).get('issues',[]):
        evidence.append('Saved QA '+issue['category']+' / '+str(issue.get('status',''))+': '+str(issue.get('observation','')))
    return dict(status='BLOCKED_LOCK' if blocked else 'READY',model=model,target_domain=domain,mappings=rows,scope=run['scope'],target_item=item,target_region=run['region'],**flags,preserve_regions=preserve,override_lock=override,lock_warnings=warnings,relation_warnings=evidence,qa=context.get('qa'),gate=gate,instruction='' if blocked else ' '.join(instructions),prompt='' if blocked else prompt,avoid=[] if blocked else avoid,pixel_execution=False,skin_protection='INSTRUCTION_ONLY',notes=str(b.get('recipe_notes',''))[:8000])
