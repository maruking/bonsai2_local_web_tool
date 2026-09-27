"""Versioned intent and block provenance; no free-text semantic inference."""
from copy import deepcopy
import re

KINDS = ('SUBJECT','IDENTITY','FACE','HAIR','BODY','CLOTHING','ACCESSORIES','ACTION','POSE','EXPRESSION','SCENE','ENVIRONMENT','CAMERA','COMPOSITION','LIGHTING','STYLE','QUALITY','NEGATIVE','AVOID','MOTION','AUDIO')
SOURCES = ('USER','CHARACTER_LOCK','CHARACTER_VARIABLE','CHARACTER_STATE','MULTI_CAPTION','CLOTHING','COLOR_RECIPE','GENERATION_QA','QUALITY_GATE','VIDEO_MOTION_PLAN','PROMPT_LIBRARY','COMPOSITION','AI_INFERENCE')
PRIORITY = {'AI_INFERENCE':0,'MULTI_CAPTION':1,'CLOTHING':1,'COLOR_RECIPE':1,'GENERATION_QA':1,'QUALITY_GATE':1,'COMPOSITION':1,'VIDEO_MOTION_PLAN':1,'PROMPT_LIBRARY':2,'CHARACTER_VARIABLE':2,'CHARACTER_STATE':3,'CHARACTER_LOCK':4,'USER':5}
FIELDS = {'subject':'SUBJECT','identity':'IDENTITY','appearance':'FACE','face':'FACE','hair':'HAIR','body':'BODY','clothing':'CLOTHING','accessories':'ACCESSORIES','action':'ACTION','pose':'POSE','expression':'EXPRESSION','scene':'SCENE','environment':'ENVIRONMENT','composition':'COMPOSITION','camera':'CAMERA','lighting':'LIGHTING','style':'STYLE','quality':'QUALITY','negative':'NEGATIVE','avoid':'AVOID','motion':'MOTION','audio':'AUDIO','constraints':'AVOID','locks':'IDENTITY'}


def strings(value):
    if value is None:return []
    if isinstance(value,str):return [value.strip()] if value.strip() else []
    if isinstance(value,list):return [str(x).strip() for x in value if isinstance(x,(str,int,float)) and str(x).strip()]
    if isinstance(value,dict):return [str(v).strip() for v in value.values() if isinstance(v,(str,int,float)) and str(v).strip()]
    return []


def normalize(value):
    if not isinstance(value,dict):raise ValueError('Structured Intent must be an object')
    media=value.get('media_type','IMAGE')
    if media not in ('IMAGE','VIDEO'):raise ValueError('Media type must be IMAGE or VIDEO')
    blocks=[]
    for key,kind in FIELDS.items():
        for part in strings(value.get(key)):
            blocks.append(dict(kind=kind,value=part,source='USER',key=kind.lower(),locked=False))
    supplied=value.get('blocks',[])
    if not isinstance(supplied,list) or len(supplied)>200:raise ValueError('Too many Prompt Blocks')
    for raw in supplied:
        if not isinstance(raw,dict):raise ValueError('Prompt Block must be an object')
        kind=raw.get('kind');source=raw.get('source','USER');part=raw.get('value')
        if kind not in KINDS or source not in SOURCES or not isinstance(part,str) or not part.strip() or len(part)>2000:raise ValueError('Invalid Prompt Block')
        slot=raw.get('key') or kind.lower()
        if not isinstance(slot,str) or not re.fullmatch(r'[a-z0-9_.-]{1,100}',slot):raise ValueError('Invalid Block key')
        blocks.append(dict(kind=kind,value=part.strip(),source=source,key=slot,locked=source=='CHARACTER_LOCK' or raw.get('locked') is True,relation=raw.get('relation')))
    if len(blocks)>200 or sum(len(b['value']) for b in blocks)>40000:raise ValueError('Intent too large')
    relations=value.get('relations') or {}
    if not isinstance(relations,dict) or len(str(relations))>12000:raise ValueError('Invalid relations')
    timeline=value.get('timeline') or []
    if not isinstance(timeline,list) or len(timeline)>30:raise ValueError('Invalid timeline')
    return dict(schema='maru.prompt.intent',schema_version=1,media_type=media,blocks=blocks,
                timeline=deepcopy(timeline),relations=deepcopy(relations),source_type=value.get('source_type','STRUCTURED'))


def resolve(intent,resolutions=None):
    """Explicit slot conflicts stop conversion until a decision is supplied."""
    resolutions=resolutions or {};blocks=intent['blocks'];groups={}
    for block in blocks:
        if block['kind'] in ('NEGATIVE','AVOID'):continue
        groups.setdefault(block['key'],[]).append(block)
    conflicts=[];discard=set()
    for key,items in groups.items():
        locks=[b for b in items if b['locked']]
        if not locks:
            explicit=[b for b in items if b['source']=='USER']
            if explicit:discard.update(id(b) for b in items if b['source']!='USER' and b['value'].casefold() not in {x['value'].casefold() for x in explicit})
        opposing=[b for b in items if not b['locked'] and locks and b['value'].casefold() not in {x['value'].casefold() for x in locks}]
        if not opposing:continue
        choice=resolutions.get(key)
        conflicts.append(dict(key=key,status='RESOLVED' if choice in ('KEEP_LOCK','EXPLICIT_OVERRIDE','REMOVE_BLOCK') else 'CONFLICT',
                              locked=[b['value'] for b in locks],user=[b['value'] for b in opposing],sources=[b['source'] for b in opposing],resolution=choice))
        if choice in ('KEEP_LOCK','REMOVE_BLOCK'):discard.update(id(b) for b in opposing)
        elif choice=='EXPLICIT_OVERRIDE':discard.update(id(b) for b in locks)
    if any(c['status']=='CONFLICT' for c in conflicts):return [],conflicts
    result=[];seen=set()
    for block in sorted(blocks,key=lambda x:-PRIORITY[x['source']]):
        if id(block) in discard:continue
        value=re.sub(r'\s+',' ',block['value']).strip(' .,').casefold()
        if not block['locked'] and any(existing['kind']==block['kind'] and existing['value'].casefold().endswith(' '+value) for existing in result):continue
        dedupe=(block['kind'],re.sub(r'\s+',' ',block['value']).strip(' .,').casefold())
        if dedupe in seen:continue
        seen.add(dedupe);result.append(block)
    return result,conflicts
