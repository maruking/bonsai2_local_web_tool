"""Read explicit prompt blocks, preserve exact edits and compare prompt versions."""
from collections import Counter
from difflib import SequenceMatcher
import re


# Match labeled, fenced blocks only. Unlabeled examples remain Markdown.
LABELED = re.compile(
    r'^[ \t]*(?:#{1,6}[ \t]+|\*\*)?(positive|negative)[ \t]+prompt'
    r'(?:[ \t]*[:：])?(?:\*\*)?[ \t]*[:：]?[ \t]*\r?\n(?:[ \t]*\r?\n)*'
    r'[ \t]*(?P<fence>\x60{3,}|~{3,})[^\r\n]*\r?\n'
    r'(?P<body>.*?)^[ \t]*(?P=fence)[ \t]*(?=\r?$)',
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
INLINE_LABELED = re.compile(
    r'^[ \t]*(?:\*\*)?(positive(?: prompt)?|negative(?: prompt)?|caption)'
    r'(?:\*\*)?[ \t]*[:：][ \t]*(?:\*\*)?[ \t]*(?P<body>[^\r\n]+)(?=\r?$)',
    re.IGNORECASE | re.MULTILINE,
)
CREATE = re.compile(
    r'(?i)(?:プロンプト|prompt)[^。\n？?]{0,40}(?:作って|作成して|生成して|書いて|作成してください|生成してください)'
    r'|\b(?:create|write|generate|draft|give me|make)\b[^.!?\n]{0,65}\bprompts?\b'
)
REPLACE = re.compile(
    r'(?i)(?:(?:新規(?:に|で)?|新しい|別の)\s*(?:画像生成用の?)?\s*(?:プロンプト|prompt)'
    r'|(?:一から|ゼロから|最初から|全面的に|全体を|全文を|すべて)[^。？！\n]{0,20}(?:作|生成|書き直|変更|短縮|要約|再構成)'
    r'|(?:プロンプト|prompt)[^。？！\n]{0,20}(?:短縮|要約|再構成|作り直|新規作成))'
    r'|\b(?:from scratch|new prompt|another prompt|rewrite (?:it|the whole|everything)|'
    r'(?:shorten|summari[sz]e|restructure) (?:it|(?:the |this )?prompt))\b'
)
SINGLE_FORMAT = re.compile(
    r'(?i)\b(?:tags?|natural language)\s+only\b|(?:タグ|自然文|自然言語)\s*(?:だけ|のみ)'
)
FIELDS = ('positive', 'negative', 'constraints')
TAG_SPLIT = re.compile(r',\s*(?![^()]*\))(?![^<>]*>)')
SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+')


def explicit_creation(request):
    return bool(CREATE.search(request))


def full_replacement(request):
    return bool(REPLACE.search(request))


def needs_caption(active, request):
    return not SINGLE_FORMAT.search(request) and (not active or explicit_creation(request))


def normalized(text):
    return ' '.join(text.split())


def legacy_prompt(reply):
    blocks = list(LABELED.finditer(reply))
    if [block[1].lower() for block in blocks] != ['positive', 'negative']:
        return None
    positive, negative = (block['body'].rstrip('\r\n') for block in blocks)
    return dict(positive=positive, negative=negative, constraints='') if positive.strip() else None


def explanation(reply, prompt):
    if not prompt:
        return reply
    tags, _, caption = prompt['positive'].partition('\n\n')
    values = {'positive': {normalized(prompt['positive']), normalized(tags)},
              'negative': {normalized(prompt['negative'])}, 'caption': {normalized(caption)}}
    matches = [block for block in LABELED.finditer(reply)
               if normalized(block['body']) == normalized(prompt[block[1].lower()])]
    for block in INLINE_LABELED.finditer(reply):
        body = normalized(block['body'])
        key = block[1].lower().split()[0]
        if body in values[key] or (body[:1] in ('"', '“') and body[-1:] in ('"', '”')
                                   and body[1:-1] in values[key]):
            matches.append(block)
    pieces, cursor = [], 0
    for block in sorted(matches, key=lambda match: match.start()):
        if block.start() < cursor:
            continue
        pieces.append(reply[cursor:block.start()].strip('\r\n'))
        cursor = block.end()
    if not cursor:
        return reply
    pieces.append(reply[cursor:].strip('\r\n'))
    return '\n\n'.join(piece for piece in pieces if piece.strip())


def apply_edits(base, edits):
    """Apply unique spans in the original so edits cannot implicitly drop other text."""
    error = '元のプロンプトを保護しました。変更する項目を具体的に指定して再試行してください。'
    if not 1 <= len(edits) <= 12:
        raise RuntimeError(error)
    result = {key: base[key] for key in FIELDS}
    for field in FIELDS:
        source = base[field]
        spans = []
        for edit in edits:
            if edit['field'] != field:
                continue
            before, after = edit['before'], edit['after']
            if before:
                start = source.find(before)
                if (start < 0 or source.find(before, start + 1) >= 0
                        or '\n' in before.strip() or len(before) > 350
                        or len(TAG_SPLIT.split(before.strip(' ,'))) > 2
                        or len(SENTENCE_SPLIT.split(before.strip())) > 1):
                    raise RuntimeError(error)
                end = start + len(before)
            else:
                # An empty anchor is reserved for populating an empty field.
                if source or not after.strip():
                    raise RuntimeError(error)
                start = end = 0
            spans.append((start, end, after))
        spans.sort()
        for first, second in zip(spans, spans[1:]):
            if first[1] > second[0] or first[0] == second[0]:
                raise RuntimeError(error)
        for start, end, after in reversed(spans):
            result[field] = result[field][:start] + after + result[field][end:]
    if not result['positive'].strip() or all(base[field] == result[field] for field in FIELDS):
        raise RuntimeError(error)
    return result


def prompt_parts(text):
    tags, sentences = [], []
    for paragraph in re.split(r'\r?\n[ \t]*\r?\n', text.strip()):
        if not paragraph:
            continue
        if re.search(r'[.!?](?=\s|$)', paragraph):
            sentences.extend(normalized(sentence) for sentence in SENTENCE_SPLIT.split(paragraph))
        else:
            tags.extend(normalized(tag) for tag in TAG_SPLIT.split(paragraph) if tag.strip())
    return tags, sentences


def prompt_diff(before, after):
    result = {}
    for field in ('positive', 'negative'):
        if before[field] == after[field]:
            continue
        old_tags, old_sentences = prompt_parts(before[field])
        new_tags, new_sentences = prompt_parts(after[field])
        removed = list((Counter(old_tags) - Counter(new_tags)).elements())
        added = list((Counter(new_tags) - Counter(old_tags)).elements())
        prose = [
            {'before': ' '.join(old_sentences[a:b]), 'after': ' '.join(new_sentences[c:d])}
            for kind, a, b, c, d in SequenceMatcher(a=old_sentences, b=new_sentences, autojunk=False).get_opcodes()
            if kind != 'equal'
        ]
        result[field] = dict(added=added, removed=removed, prose=prose,
                             formatting_only=not (added or removed or prose))
    return result
