"""Deterministic, evidence-only merge and editable output presets; no inference."""
import json
import re

FIELDS = ('subjects','people_count','gender_presentation','pose','expression','hair','clothing',
          'accessories','scene','background','environment','camera','composition','lighting',
          'style','mood','quality_notes','sensitive_elements')
VARIANTS = ('pony','sdxl','flux','krea2','generic')


def words(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if isinstance(x, (str, int)) and str(x).strip()]
    return [str(value).strip()] if isinstance(value, (str, int)) and str(value).strip() else []


def parse_analysis(text):
    value = text.strip()
    if value.startswith('```'):
        value = re.sub(r'^```(?:json)?\s*|\s*```$', '', value)
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError('Vision returned a non-object JSON value')
    return {k:parsed[k] for k in FIELDS if k in parsed and isinstance(parsed[k], (str,list,int))}


def merge(results):
    successful = {r['engine']:r for r in results if r['status']=='SUCCEEDED'}
    wd = successful.get('wd14', {}).get('raw', {})
    selected = wd.get('selected', {})
    tags = list(dict.fromkeys(r['tag'] for category in ('character','general','copyright')
                             for r in selected.get(category, [])))
    vision = successful.get('bonsai_vision', {}).get('raw', {}).get('analysis', {})
    normalized = {k:vision.get(k, None if k=='people_count' else []) for k in FIELDS}
    normalized.update(schema_version=1,tags=tags,provenance={k:'bonsai_vision' for k in vision},
                      conflicts=[],engines={r['engine']:{'status':r['status'],'error':r.get('error',''),
                                                        'raw_asset_id':r.get('raw_asset_id')} for r in results})
    normalized['provenance']['tags'] = 'wd14'
    for key, suffixes in {'hair':('hair',), 'clothing':('dress','shirt','skirt','uniform','jacket'),
                          'expression':('smile','smiling','frown'), 'pose':('standing','sitting','walking')}.items():
        if not words(normalized[key]):
            normalized[key] = [t.replace('_',' ') for t in tags if any(t.endswith(s) for s in suffixes)]
            if normalized[key]:normalized['provenance'][key]='wd14'
    counts = [int(t[0]) for t in tags if re.fullmatch(r'[1-6](?:girl|boy)s?',t)]
    if normalized['people_count'] is None and counts:
        normalized['people_count']=sum(counts);normalized['provenance']['people_count']='wd14'
    elif counts and normalized['people_count']!=sum(counts):
        normalized['conflicts'].append('People count differs between WD14 and Vision; review raw outputs.')
    caption = ''
    for engine in ('joycaption','florence2'):
        caption = successful.get(engine, {}).get('raw', {}).get('caption','')
        if caption:normalized['provenance']['caption']=engine;break
    if not caption:
        phrases = []
        for key, prefix in [('subjects','Subject'),('pose','Pose'),('expression','Expression'),
                            ('hair','Hair'),('clothing','Clothing'),('background','Background'),
                            ('scene','Scene'),('composition','Composition'),('camera','Camera'),
                            ('lighting','Lighting'),('mood','Mood'),('style','Style')]:
            values = words(normalized[key])
            if values:phrases.append(prefix+': '+', '.join(values)+'.')
        caption = ' '.join(phrases)
    if not caption and tags:
        caption = 'Visible elements include '+', '.join(t.replace('_',' ') for t in tags)+'.'
    sentences=[]
    for key,prefix in [('subjects','The image depicts '),('pose','The pose is '),('expression','The expression is '),
                       ('hair','Hair appears '),('clothing','Clothing includes '),('background','The background contains '),
                       ('composition','The composition is '),('camera','The viewpoint is '),('lighting','Lighting is '),
                       ('mood','The atmosphere is '),('style','The visual style is ')]:
        values=words(normalized[key])
        if values:sentences.append(prefix+', '.join(values).rstrip('.')+'.')
    natural = caption if normalized['provenance'].get('caption') else ' '.join(sentences) or caption
    pony = ', '.join(tags)
    risks = []
    count = normalized.get('people_count')
    if isinstance(count,int) and count>0:
        risks += ['distorted facial features','unclear clothing boundaries']
    if isinstance(count,int) and count>1:risks += ['merged people','identity mixing']
    if any('hand' in t or 'finger' in t for t in tags):risks += ['malformed hands']
    if any(t in ('text','english_text','text_focus','watermark','signature','speech_bubble') for t in tags):risks += ['unreadable or altered lettering']
    outputs = dict(pony=pony,sdxl=caption,flux=natural,krea2=natural,generic=caption,
                   negative=', '.join(risks),avoid=('Avoid '+', '.join(risks)+'.') if risks else '',
                   recommended_caption=caption,recommended_prompt=natural)
    return normalized, outputs
