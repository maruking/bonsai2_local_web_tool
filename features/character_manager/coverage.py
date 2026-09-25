"""Metadata coverage, never an image quality or identity score."""
import json
from collections import Counter
from pathlib import Path


def config():
    return json.loads((Path(__file__).resolve().parents[2]/'config/features/character_manager.json').read_text(encoding='utf-8'))


def matches(ref, slot_id, slot):
    if ref['type']=='CHARACTER_SHEET' and slot_id in ref['advanced']['sheet_slots']: return True
    views = [ref['view_angle']]
    if ref['type']=='CHARACTER_SHEET': views += ref['advanced']['included_views']
    return (not slot.get('view_angle') or slot['view_angle'] in views) and (not slot.get('frames') or ref['framing'] in slot['frames']) and (not slot.get('framing') or ref['framing']==slot['framing']) and (not slot.get('expression') or ref['expression'].lower()==slot['expression'])


def matrix(refs, rules, preset):
    if preset not in rules['presets']: raise ValueError('Unknown coverage preset')
    slots=[]
    for key in rules['presets'][preset]['slots']:
        rule=rules['slots'][key]
        found=[r for r in refs if r['advanced']['quality_status']!='REJECT' and matches(r,key,rule)]
        types=Counter(r['type'] for r in found)
        best=next((t for t in ('ORIGINAL','CHARACTER_SHEET','SYNTHETIC','GENERATED_RESULT') if types[t]),'UNKNOWN' if found else 'MISSING')
        good=[r for r in found if r['advanced']['quality_status']=='PASS' and r['type']=='ORIGINAL' and not r['advanced']['parent_reference_ids']]
        available=[r for r in found if r['advanced']['quality_status']=='PASS' and r['type']=='CHARACTER_SHEET' and not r['advanced']['parent_reference_ids']]
        readiness='GOOD' if len(good)>=rules['readiness_good_count'] else 'AVAILABLE' if available else 'LOW' if found else 'MISSING'
        slots.append(dict(id=key,**rule,status='GENERATED' if best=='GENERATED_RESULT' else best,count=len(found),counts=dict(types),reference_ids=[r['id'] for r in found],readiness=readiness))
    present=sum(s['status'] not in ('MISSING','UNKNOWN') for s in slots)
    return dict(preset=preset,slots=slots,present=present,total=len(slots),percent=round(100*present/len(slots)) if slots else 0,
                missing=[s for s in slots if s['status'] in ('MISSING','UNKNOWN')],readiness='GOOD' if slots and all(s['readiness']=='GOOD' for s in slots) else 'AVAILABLE' if slots and all(s['readiness'] in ('GOOD','AVAILABLE') for s in slots) else 'LOW' if present else 'MISSING')


def summarize(character, rules):
    refs=character['references']
    profile={category:('Defined' if any(a['value'].strip() and a['value'].strip().lower() not in ('unknown','不明') for a in character['attributes'] if a['category']==category) else 'Unknown' if any(a['category']==category for a in character['attributes']) else 'Missing') for category in rules['profile_categories']}
    selected={kind:[r for r in refs if r['advanced']['include_'+kind] and r['advanced']['quality_status']!='REJECT' and (not (r['type']=='SYNTHETIC' or r['advanced']['parent_reference_ids']) or r['advanced']['include_synthetic'])] for kind in ('lora','faceswap')}
    distribution={field:dict(Counter(r[field] or 'UNKNOWN' for r in refs)) for field in ('view_angle','framing','expression','clothing')}
    return dict(profile=profile,counts=dict(Counter(r['type'] for r in refs)),distribution=distribution,
                readiness={kind:matrix(selected[kind],rules,kind) for kind in selected},
                selected_ids={kind:[r['id'] for r in rows] for kind,rows in selected.items()},
                generic_readiness=matrix(refs,rules,'general'),coverage={key:matrix(refs,rules,key) for key in rules['presets']})
