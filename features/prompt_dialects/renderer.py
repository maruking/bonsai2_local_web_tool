"""CPU-only image and video rendering from the same provenance-preserving intent."""
import re
from .registry import registry
from .intent import resolve


def _values(blocks,kind):return [b['value'] for b in blocks if b['kind']==kind]
def _sentence(value):return value.rstrip(' .')+'.' if value.strip() else ''
def _tags(values):
    parts=[]
    for value in values:
        parts.extend(x.strip().replace(' ','_') for x in value.split(',') if x.strip())
    return ', '.join(dict.fromkeys(parts))


def convert(intent,target,resolutions=None):
    spec=registry().get(target)
    if not spec or spec['status']!='CONFIGURED':raise ValueError('Dialect is not configured')
    if spec['media_type']!=intent['media_type']:raise ValueError('IMAGE and VIDEO dialects cannot be mixed')
    blocks,conflicts=resolve(intent,resolutions)
    if any(x['status']=='CONFLICT' for x in conflicts):return dict(status='CONFLICT',dialect_id=target,conflicts=conflicts)
    warnings=[]
    if spec['media_type']=='IMAGE':
        positive=[value for kind in spec['block_order'] for value in _values(blocks,kind)]
        if spec['prompt_style']=='tags':prompt=_tags(positive)
        elif spec['prompt_style']=='mixed':prompt=', '.join(dict.fromkeys(v.strip(' .') for v in positive if v.strip()))
        else:prompt=' '.join(_sentence(v) for v in positive if v.strip())
        negative=', '.join(dict.fromkeys(_values(blocks,'NEGATIVE')+_values(blocks,'AVOID'))) if spec['supports_negative'] else ''
        avoid=' '.join(_sentence(v if v.lower().startswith(('avoid','preserve','do not')) else 'Avoid '+v) for v in _values(blocks,'AVOID')+(_values(blocks,'NEGATIVE') if spec['supports_avoid'] else [])) if spec['supports_avoid'] else ''
        if target=='KREA2' and _values(blocks,'CLOTHING') and _values(blocks,'AVOID'):
            prompt+=' '+avoid
    else:
        # All video targets use the existing Phase A-2 reviewed templates.
        subject=' '.join(_values(blocks,'SUBJECT'))
        motion=' '.join(_values(blocks,'MOTION')+_values(blocks,'ACTION'))
        if not motion:warnings.append('Motion block is empty; review the video intent')
        timeline=' '.join(f"From {x.get('start',0)} to {x.get('end',0)} seconds, {x.get('text','')}" for x in intent['timeline'] if isinstance(x,dict))
        durations=[float(x.get('end',0)) for x in intent['timeline'] if isinstance(x,dict) and isinstance(x.get('end'),(int,float))]
        duration=max(durations,default=5)
        fields=dict(duration=f'{duration:g}',subject=subject,appearance=' '.join(_values(blocks,'FACE')+_values(blocks,'HAIR')+_values(blocks,'BODY')+_values(blocks,'CLOTHING')),
            source_face=' '.join(_values(blocks,'EXPRESSION')),pose=' '.join(_values(blocks,'POSE')),scene=' '.join(_values(blocks,'SCENE')+_values(blocks,'ENVIRONMENT')),
            composition=' '.join(_values(blocks,'COMPOSITION')),source_lighting=' '.join(_values(blocks,'LIGHTING')),
            identity=' '.join(_values(blocks,'IDENTITY')),action=motion,face='',clothing_motion='',hair_motion='',environment_motion='',
            camera=' '.join(_values(blocks,'CAMERA')),lighting='',strength='',timeline=timeline,
            preservation=' '.join(_values(blocks,'AVOID')))
        prompt=re.sub(r' +',' ',spec['template'].format_map(fields)).strip()
        if spec['supports_audio'] and _values(blocks,'AUDIO'):
            prompt=prompt.replace('Only sounds directly caused by the described visible motion.',
                'Only sounds directly caused by the described visible motion. '+ ' '.join(_values(blocks,'AUDIO')))
        negative=', '.join(_values(blocks,'NEGATIVE')) if spec['supports_negative'] else ''
        avoid=' '.join(_values(blocks,'AVOID')+(_values(blocks,'NEGATIVE') if not spec['supports_negative'] else [])) if spec['supports_avoid'] else ''
    if not prompt:warnings.append('Prompt is empty')
    return dict(status='READY',dialect_id=target,dialect_version=spec['version'],media_type=spec['media_type'],
        prompt=prompt,negative=negative,avoid=avoid,blocks=blocks,conflicts=conflicts,warnings=warnings,used_bonsai=False)
