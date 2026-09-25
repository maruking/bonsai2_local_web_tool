"""Deterministic clothing fragments and text-only editing instructions."""
import json

def compose(record,target,style):
    if style=='auto': style='tags' if target in ('pony','sdxl') else 'natural'
    if style not in ('tags','natural','structured'): raise ValueError('Invalid prompt style')
    blocks={k:[] for k in ('ITEM','COLOR','MATERIAL','PATTERN','DECORATION','FIT','CONDITION')};parts=[];sentences=[]
    for i in record['items']:
        name=i['name'] or i['category'].lower().replace('_',' ')
        values=dict(ITEM=[name],COLOR=[i['color'],i['secondary_color'],i['accent_color']],MATERIAL=[i['material']],PATTERN=[i['pattern']],DECORATION=i['decoration'],FIT=[i['fit'],i['length'],i['shape']],CONDITION=[i['condition']])
        values={k:[v for v in vs if v and v.lower()!='unknown'] for k,vs in values.items()}
        for k,vs in values.items(): blocks[k].append(dict(item_id=i['item_id'],values=vs))
        parts.append(' '.join([i['color'] or '',name]).strip())
        parts.extend(v+' accents on '+name for v in (i['secondary_color'],i['accent_color']) if v)
        parts.extend(v for k,vs in values.items() if k not in ('ITEM','COLOR') for v in vs)
        details=[f"colors: {', '.join(values['COLOR'])}" if values['COLOR'] else '',f"material appearance: {i['material']}" if i['material'] else '',*[f"{k.lower()}: {', '.join(values[k])}" for k in ('PATTERN','DECORATION','FIT','CONDITION') if values[k]]]
        sentences.append('The outfit includes '+name+(' with '+'; '.join(v for v in details if v) if any(details) else '')+'.')
    names={i['item_id']:i['name'] or i['category'].lower() for i in record['items']}
    for relation in record['layers']:
        phrase=names[relation['item_id']]+' '+{'inner':'inside','outer':'outside','over':'over','under':'under'}[relation['relation']]+' '+names[relation['related_item_id']]
        parts.append(phrase);sentences.append('Layer relationship: '+phrase+'.')
    prompt=', '.join(parts) if style=='tags' else ' '.join(sentences) if style=='natural' else json.dumps(blocks,ensure_ascii=False,indent=2)
    return dict(prompt=prompt,blocks=blocks,target=target,style=style,tags=list(dict.fromkeys(parts)),used_bonsai=False)

def prepare(i,all_items):
    name=i['name'] or i['category'].lower();target=i.get('target_color');current=i.get('color') or 'unknown'
    others=[x['name'] or x['category'].lower() for x in all_items if x['item_id']!=i['item_id']]
    return dict(current_color=current,target_color=target,
        edit_instruction=f'Change {name} color from {current} to {target}.' if target else f'Review {name}; target color has not been specified.',
        mask_instruction=f"Select only the visible {name} covering {', '.join(i['coverage'] or i['body_regions']) or 'the manually verified clothing region'}, excluding exposed skin, hands, other garments and background. Verify boundaries manually.",
        preserve_instruction='Keep '+', '.join(others+['face','hair','body identity','background'])+' unchanged. Preserve texture, pattern, decoration and all Character LOCK attributes.',bbox=None,mask_asset_id=None,segment_status='NOT_CONFIGURED')
