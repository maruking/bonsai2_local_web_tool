"""One registry; image names come from the existing Multi Caption public contract.

Video rules are the reviewed Phase A-2 presets, never guessed model syntax.
"""
import json
from importlib import import_module
from backend.core.config import PROJECT

IMAGE_ORDER = ('QUALITY','SUBJECT','IDENTITY','FACE','HAIR','BODY','CLOTHING','ACCESSORIES','ACTION','POSE','EXPRESSION','SCENE','ENVIRONMENT','CAMERA','COMPOSITION','LIGHTING','STYLE')
VIDEO_ORDER = ('SUBJECT','IDENTITY','ACTION','MOTION','SCENE','ENVIRONMENT','CAMERA','COMPOSITION','LIGHTING','STYLE','AUDIO')
IMAGE_STYLE = {'pony':'tags','sdxl':'mixed','flux':'natural','krea2':'natural','generic':'natural'}
VIDEO_IDS = {'minimax_h3':'MINIMAX_H3','wan':'WAN','ltx':'LTX','seedance':'SEEDANCE'}


def registry():
    result = {}
    # Registry-loaded owners use maru_feature_* module names; direct unit imports
    # use features.*. Both resolve the same Multi Caption public contract.
    try:public=import_module('maru_feature_multi_caption.dialect_public')
    except ModuleNotFoundError:public=import_module('features.multi_caption.dialect_public')
    for ident in public.dialects():
        result[ident.upper()] = dict(id=ident.upper(), media_type='IMAGE', version=1,
            prompt_style=IMAGE_STYLE[ident], supports_negative=public.output_kind(ident)=='negative',
            supports_avoid=public.output_kind(ident)=='avoid', supports_motion=False, supports_audio=False,
            separator=', ' if ident=='pony' else '. ', block_order=IMAGE_ORDER, status='CONFIGURED')
    for stem, ident in VIDEO_IDS.items():
        path = PROJECT/'config'/'video_prompt_presets'/(stem+'.json')
        if not path.is_file():continue
        preset = json.loads(path.read_text(encoding='utf-8'))
        if preset.get('schema_version') != 1 or not isinstance(preset.get('template'),str):continue
        result[ident] = dict(id=ident, media_type='VIDEO', version=preset['schema_version'],
            prompt_style='video', supports_negative=bool(preset.get('negative_supported')),
            supports_avoid=not bool(preset.get('negative_supported')), supports_motion=True,
            supports_audio=ident=='MINIMAX_H3', separator=' ', block_order=VIDEO_ORDER,
            status='CONFIGURED', label=preset['label'], verification=preset.get('verification'),
            template=preset['template'])
    result['GROK_IMAGINE'] = dict(id='GROK_IMAGINE',media_type='IMAGE',status='NOT_CONFIGURED')
    return result


def suggest(family):
    value=(family or '').lower()
    for needle,ident in [('pony','PONY'),('flux','FLUX'),('krea','KREA2'),('sdxl','SDXL')]:
        if needle in value:return ident
    return 'GENERIC'
