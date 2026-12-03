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
TAG_SPLIT = re.compile(r',\s*(?![^()]*\))(?![^<>]*>)')
SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+')
JAPANESE_SCRIPT = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f\U00020000-\U0002fa1f]')
QUOTED_LITERAL = re.compile(r'「([^」\r\n]{1,160})」|『([^』\r\n]{1,160})』|"([^"\r\n]{1,160})"')
LITERAL_CONTEXT = re.compile(r'固有名詞|名前|看板|文字|標識|表記|店名|描画|トリガー|\b(?:lora|name|sign|lettering|text)\b', re.I)
NAMED_LITERAL = re.compile(
    r'(?:名前|固有名詞|キャラクター名)\s*(?:は|[:：])\s*([^\s。、，,「」『』]{1,80})'
)
COPYABLE_BLOCK = re.compile(
    r'^\s*(?P<fence>`{3,}|~{3,})[^\r\n]*\r?\n(?P<body>.*?)^\s*(?P=fence)\s*$',
    re.MULTILINE | re.DOTALL,
)


def copyable_prompt_texts(reply):
    return [match['body'] for match in COPYABLE_BLOCK.finditer(reply)]


def full_alternatives(meta):
    if 'prompt_alternatives' in meta:
        return meta['prompt_alternatives']
    if meta.get('prompt_alternative'):
        return [{'prompt': meta['prompt_alternative'], 'settings': meta.get('prompt_alternative_settings', {})}]
    return []


def normalized(text):
    return ' '.join(text.split())


def prompt_has_unexpected_japanese(text, literals):
    for literal in literals:
        text = text.replace(literal, '')
    return bool(JAPANESE_SCRIPT.search(text))


def requested_japanese_literals(text):
    quoted = [
        next(value for value in match.groups() if value)
        for match in QUOTED_LITERAL.finditer(text)
        if LITERAL_CONTEXT.search(text[max(0, match.start() - 20):match.start()])
        or LITERAL_CONTEXT.search(text[match.end():match.end() + 20])
    ]
    return quoted + NAMED_LITERAL.findall(text)


def same_prompt_option(main, alternative, main_format, alternative_format):
    if main_format != alternative_format:
        return False
    old_tags, old_prose = prompt_parts(main['positive'], main_format)
    new_tags, new_prose = prompt_parts(alternative['positive'], alternative_format)
    normalize_tags = lambda tags: Counter(tag.casefold() for tag in tags)
    if (normalize_tags(old_tags) != normalize_tags(new_tags)
            or normalize_tags(TAG_SPLIT.split(main['negative'])) != normalize_tags(TAG_SPLIT.split(alternative['negative']))):
        return False
    old_text, new_text = (' '.join(prose).casefold() for prose in (old_prose, new_prose))
    if old_text == new_text:
        return True
    # Ignore minor wording around otherwise identical content, but keep real
    # differences such as above/below, negation, names or numeric settings.
    content_words = lambda text: Counter(word for word in re.findall(r"\w+(?:'\w+)?", text)
                                         if word not in {'a', 'an', 'the', 'and', 'is', 'are'})
    return (content_words(old_text) == content_words(new_text)
            and SequenceMatcher(None, old_text, new_text, autojunk=False).ratio() >= .94)


def same_reference_option(main, alternative):
    def as_prompt(item):
        tags, prose = item['tags'].strip(), item['example'].strip()
        return ({'positive': '\n\n'.join(filter(None, (tags, prose))), 'negative': ''},
                'hybrid' if tags and prose else 'tags' if tags else 'natural')
    left, left_format = as_prompt(main)
    right, right_format = as_prompt(alternative)
    return same_prompt_option(left, right, left_format, right_format)


def reference_summary(reply, patterns):
    """Remove only candidate explanations already present verbatim in the table."""
    comparisons = []
    for item in patterns:
        if item.get('name') and item.get('effect', '').strip():
            prefix = re.compile(r'^\s*(?:(?:[-+*]|\d+[.)])\s+)?(?:\*\*)?'
                                + re.escape(item['name']) + r'(?:\*\*)?\s*[:：]\s*(.*)$')
            comparisons.append((prefix, normalized(item['effect'])))
    lines = []
    fence = None
    for line in reply.splitlines():
        marker = re.match(r'^\s*(`{3,}|~{3,})(.*)$', line)
        if marker:
            if fence is None:
                fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            lines.append(line)
            continue
        if fence is not None:
            lines.append(line)
            continue
        if any((match := prefix.fullmatch(line)) and normalized(match[1]) == effect
               for prefix, effect in comparisons):
            continue
        lines.append(line)
    return '\n'.join(lines).strip()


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


def prompt_parts(text, output_format=None):
    tags, sentences = [], []
    paragraphs = re.split(r'\r?\n[ \t]*\r?\n', text.strip())
    for index, paragraph in enumerate(paragraphs):
        if not paragraph:
            continue
        if output_format == 'natural' or (output_format == 'hybrid' and index > 0) or (
                output_format is None and re.search(r'[.!?](?=\s|$)', paragraph)):
            sentences.extend(normalized(sentence) for sentence in SENTENCE_SPLIT.split(paragraph))
        else:
            tags.extend(normalized(tag) for tag in TAG_SPLIT.split(paragraph) if tag.strip())
    return tags, sentences


def prompt_diff(before, after, before_format=None, after_format=None):
    result = {}
    for field in ('positive', 'negative'):
        if before[field] == after[field]:
            continue
        old_tags, old_sentences = prompt_parts(before[field], before_format if field == 'positive' else None)
        new_tags, new_sentences = prompt_parts(after[field], after_format if field == 'positive' else None)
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
