import json
import re
from urllib.error import URLError

from backend.core.config import PROJECT
from backend.core.routing import Response, Route
from backend.public.workbench import complete_image, complete_text
from backend.services import uploads
from backend.services.prompt_tags import SCORE, LITERAL, normal_tag
from . import tagger
from .formatter import Formatter

CONFIG = PROJECT / 'config/features/anima_prompt.json'
SYSTEM = CONFIG.with_suffix('.system.txt')
POLICY = uploads.UploadPolicy(8 * 1024 * 1024, 20_000_000)
KINDS = ('meta', 'count', 'character', 'series', 'artist', 'literal', 'general')
TRIGGERS = re.compile(r'^\s*(?:lora\s*)?(?:trigger(?:s| words?)?|トリガー(?:語)?)\s*[:：][ \t]*(.+)$', re.I | re.M)
QUALITY = {'masterpiece', 'best quality', 'good quality', 'normal quality', 'low quality', 'worst quality'}
META = {'safe', 'sensitive', 'nsfw', 'explicit', 'highres', 'absurdres', 'newest', 'recent', 'mid', 'early', 'old'}


def object_schema(fields):
    return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)


STRING = {'type': 'string'}
TAG = object_schema({'text': STRING, 'kind': {'type': 'string', 'enum': list(KINDS)}})
SCHEMA = object_schema({
    'tags': {'type': 'array', 'items': TAG},
    'natural_language': STRING,
    'negative_candidates': {'type': 'array', 'items': STRING},
    'uncertainties': {'type': 'array', 'items': STRING},
})
HYBRID_SCHEMA = object_schema({
    **SCHEMA['properties'],
    'identity_removals': {'type': 'array', 'items': object_schema({'tag': STRING, 'instruction_quote': STRING})},
})


def config():
    return json.loads(CONFIG.read_text(encoding='utf-8'))


def public_config():
    settings = config()
    from backend.services.anima_models import public_config as models
    return {**settings, 'llm': models(), 'tagger': tagger.public_settings(settings['tagger'])}


def parse_output(raw):
    def invalid():
        return ValueError('Bonsaiの構造化出力が不正です。入力を調整して再生成してください。')

    def clean(value, limit):
        if not isinstance(value, str) or not value.strip() or len(value) > limit or '\x00' in value:
            raise invalid()
        return value.strip()

    try:
        value = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise invalid() from exc
    if not isinstance(value, dict) or value.keys() != SCHEMA['properties'].keys():
        raise invalid()
    if any(not isinstance(value[key], list) or len(value[key]) > limit
           for key, limit in [('tags', 100), ('negative_candidates', 40), ('uncertainties', 40)]):
        raise invalid()
    for tag in value['tags']:
        if not isinstance(tag, dict) or tag.keys() != TAG['properties'].keys() or tag['kind'] not in KINDS:
            raise invalid()
        tag['text'] = clean(tag['text'], 200)
    value['natural_language'] = clean(value['natural_language'], 5000)
    for key in ('negative_candidates', 'uncertainties'):
        value[key] = [clean(item, 300) for item in value[key]]
    return value


def unique(items):
    return list(dict.fromkeys(items))


def allowed_tag(checkpoint, tag):
    return checkpoint != 'aesthetic' or not SCORE.fullmatch(tag)


def positive_defaults(profile, requested):
    quality = [] if requested.intersection(QUALITY) else profile['quality']
    score = [] if any(SCORE.fullmatch(tag) for tag in requested) else profile['score']
    return quality + score


def negative_tags(checkpoint, candidates, excluded):
    return unique([tag for tag in candidates if allowed_tag(checkpoint, tag) and tag not in excluded])


def literal_tokens(instruction, negative_candidates):
    negative = {token.casefold() for text in negative_candidates for token in LITERAL.findall(text)}
    tokens = [match.group() for match in LITERAL.finditer(instruction) if match.group().casefold() not in negative]
    for line in TRIGGERS.findall(instruction):
        tokens.extend(item.strip() for item in line.split(',') if item.strip())
    return unique(tokens)


def normalize(result, instruction):
    literals = literal_tokens(instruction, result['negative_candidates'])
    literal_lookup = {token.casefold(): token for token in literals}
    tags = {kind: [] for kind in KINDS}
    seen = set()
    for entry in result['tags'] + [dict(text=token, kind='literal') for token in literals]:
        text, kind = entry['text'], entry['kind']
        if text.casefold() in literal_lookup:
            text, kind = literal_lookup[text.casefold()], 'literal'
        if LITERAL.fullmatch(text):
            kind = 'literal'
        if kind in ('character', 'series', 'artist'):
            # Recover the user's spelling when the model changed case or separators.
            name_pattern = r'[ _]+'.join(map(re.escape, re.split(r'[ _]+', text)))
            match = re.search(r'(?<!\w)' + name_pattern + r'(?!\w)', instruction, re.I)
            text = match.group() if match else text
            if kind == 'artist' and not text.startswith('@'):
                text = '@' + text
        elif kind != 'literal':
            text = normal_tag(text)
            if text in META or text in QUALITY or SCORE.fullmatch(text) or re.fullmatch(r'year \d{4}', text):
                kind = 'meta'
            elif re.fullmatch(r'\d+(?:girls?|boys?|others?)', text):
                kind = 'count'
        key = text if kind == 'literal' else text.casefold()
        if key not in seen:
            tags[kind].append(text)
            seen.add(key)
    result['tags'] = [dict(text=text, kind=kind) for kind in KINDS for text in tags[kind]]
    present = {normal_tag(tag['text']) for tag in result['tags']}
    negative = []
    for tag in result['negative_candidates']:
        formatted = tag if LITERAL.fullmatch(tag) else normal_tag(tag)
        if formatted and normal_tag(formatted) not in present:
            negative.append(formatted)
    result['negative_candidates'] = unique(negative)
    result['uncertainties'] = unique(result['uncertainties'])
    return result


def variants(result, profiles):
    formatter = Formatter()
    kinds = {tag['text']: tag['kind'] for tag in result['tags']}
    output = {}
    for ident, profile in profiles.items():
        tags = [tag for tag in result['tags'] if allowed_tag(ident, tag['text'])]
        requested = {tag['text'] for tag in tags}
        defaults = positive_defaults(profile, requested)
        positive = unique(defaults + [tag['text'] for tag in tags])
        tag_text = formatter.layout(positive, kinds=kinds)
        if tag_text is None:
            tag_text = ', '.join(positive)
        natural_prefix = unique(defaults + [tag['text'] for tag in tags
                                if tag['kind'] in ('artist', 'literal') or tag['text'] in QUALITY
                                or SCORE.fullmatch(tag['text']) or tag['text'] in {'safe', 'sensitive', 'nsfw', 'explicit'}])
        natural = result['natural_language']
        natural_text = ', '.join(natural_prefix) + '. ' + natural if natural_prefix else natural
        negatives = negative_tags(ident, profile['negative'] + result['negative_candidates'],
                                  requested.union(defaults)) if profile['use_negative'] else []
        negative = formatter.layout(negatives, reorder=False)
        output[ident] = {
            'tags': dict(positive=tag_text, negative=negative),
            'natural': dict(positive=natural_text, negative=negative),
            'hybrid': dict(positive='\n\n'.join(part for part in (tag_text, natural) if part), negative=negative),
        }
    return output


def identity_tags(result, evidence, removals, instruction):
    candidates = {normal_tag(row['tag']): row for row in evidence if row['kind'] in ('character', 'series')}
    removed = set()
    if isinstance(removals, list) and len(removals) <= 40:
        for entry in removals:
            if not isinstance(entry, dict):
                continue
            tag, quote = entry.get('tag'), entry.get('instruction_quote')
            if isinstance(tag, str) and isinstance(quote, str) and len(quote.strip()) >= 4 and quote in instruction:
                removed.add(normal_tag(tag))
    exact = [dict(text=name, kind=row['kind']) for name, row in candidates.items()
             if row['accepted'] and name not in removed]
    explicitly_named = normal_tag(instruction)
    kept_names = {row['text'] for row in exact}
    output = list(exact)
    for tag in result['tags']:
        name = normal_tag(tag['text'])
        if name in kept_names or name in removed:
            continue
        identity = name in candidates or tag['kind'] in ('character', 'series')
        if identity and not re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', explicitly_named):
            continue
        output.append(tag)
    result['tags'] = output
    return exact


def wd14_prompt(body):
    tags = [dict(text=normal_tag(row['tag']), kind=row['kind'])
            for row in tagger.evidence(body) if row['accepted']]
    result = normalize(dict(tags=tags, natural_language='', negative_candidates=[], uncertainties=[]), '')
    formatted = variants(result, config()['profiles'])
    return dict(result=result, variants={name: {'tags': version['tags']} for name, version in formatted.items()},
                inference_seconds=None, total_seconds=None)


def generate(body, manager):
    mode, instruction = body.get('mode'), body.get('instruction', '')
    if mode not in ('text', 'image') or not isinstance(instruction, str) or len(instruction) > 6000:
        raise ValueError('入力モードを選び、文章を6000文字以内で入力してください。')
    instruction = instruction.strip()
    if mode == 'text' and not instruction:
        raise ValueError('文章を入力してください。')
    engine = body.get('engine', 'bonsai') if mode == 'image' else 'bonsai'
    if engine == 'wd14':
        return wd14_prompt(body)
    if engine not in ('bonsai', 'hybrid'):
        raise ValueError('解析方式が不正です。')
    from backend.services.anima_models import resolve
    selection = resolve(body.get('model_id'), vision=mode == 'image', verify=True)
    evidence = tagger.evidence(body) if engine == 'hybrid' else []
    image = None
    if mode == 'image':
        try:
            raw = uploads.decode_base64(body.get('image'), POLICY.max_bytes)
            image = uploads.preview(raw, POLICY, dimension=1280)
        except ValueError as exc:
            raise ValueError('PNG / JPEG / WebPの有効な画像（8 MiB以内）を選んでください。') from exc
    system = SYSTEM.read_text(encoding='utf-8')
    prompt = f'Input mode: {mode}\n'
    if engine == 'hybrid':
        system += '\n' + CONFIG.with_suffix('.wd14.txt').read_text(encoding='utf-8')
        prompt += 'WD14 source observations (JSON data):\n' + json.dumps(evidence, ensure_ascii=False) + '\n'
    prompt += f'Production instructions:\n{instruction or "(No changes requested.)"}'
    options = dict(max_tokens=1700, response_schema=('anima_prompt', HYBRID_SCHEMA if engine == 'hybrid' else SCHEMA))
    if selection:
        options['model_id'] = selection['id']
    try:
        completed = (complete_text(manager, prompt, system, **options) if image is None
                     else complete_image(manager, prompt, system, image, **options))
    except (RuntimeError, URLError, TimeoutError) as exc:
        return Response({'error': 'Bonsaiの推論に失敗しました。Runtime状態を確認して再試行してください。'
                                  + f' ({exc})'}, 502)
    if engine == 'hybrid':
        try:
            raw = json.loads(completed['output'])
            removals = raw.pop('identity_removals')
            result = parse_output(json.dumps(raw))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValueError('BonsaiのWD14併用出力が不正です。') from exc
        exact = identity_tags(result, evidence, removals, instruction)
        result = normalize(result, instruction)
        for tag in result['tags']:
            approved = next((item for item in exact if item['kind'] == tag['kind'] and
                             normal_tag(item['text']) == normal_tag(tag['text'])), None)
            if approved:
                tag['text'] = approved['text']
    else:
        result = normalize(parse_output(completed['output']), instruction)
    formatted = variants(result, config()['profiles'])
    if engine == 'hybrid' and exact:
        prefix = ', '.join(row['text'] for row in exact)
        for version in formatted.values():
            version['natural']['positive'] = prefix + '. ' + version['natural']['positive']
    return dict(result=result, variants=formatted,
                llm_model_id=selection['id'] if selection else None,
                telemetry={key: completed.get(key) for key in ('usage', 'tokens_per_second', 'finish_reason', 'peak_gpu_mib')},
                inference_seconds=completed['inference_seconds'], total_seconds=completed['total_seconds'])


def format_existing(body):
    prompt = body.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 24000:
        raise ValueError('整形するPromptを1〜24000文字で入力してください。')
    return {'prompt': Formatter().format(prompt)}


def routes(context):
    from .chat import routes as chat_routes
    from .dictionary import routes as dictionary_routes
    return [
        Route('GET', '/api/anima_prompt', lambda b, p: public_config()),
        Route('POST', '/api/anima_prompt/detect', lambda b, p: tagger.detect(b, POLICY, config()['tagger']), 12_000_000),
        Route('POST', '/api/anima_prompt/format', lambda b, p: format_existing(b), 300_000),
        Route('POST', '/api/anima_prompt', lambda b, p: generate(b, context.runtime), 12_000_000),
    ] + chat_routes(context.chat) + dictionary_routes(context)
