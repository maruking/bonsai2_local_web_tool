"""CPU-only layout for Creator prompts. Classification keys never replace source tags."""
import re
from sqlite3 import Error as SQLiteError

from backend.services.prompt_tags import LITERAL, SCORE, normal_tag, scan_prompt_tags
from backend.services.tag_dictionary import TagDictionary
from backend.services.tag_wiki import TagWiki

META = re.compile(r'(?:masterpiece|(?:best|good|normal|low|worst) quality|safe|sensitive|nsfw|explicit|rating[: ].+|year \d{4}|newest|recent|mid|early|old|highres|absurdres|lowres|official art|anime screenshot|jpeg artifacts)')
COUNT = re.compile(r'(\d+) ?(?:girls?|boys?|others?)')
KINDS = {'meta': 1, 'rating': 1, 'count': 2, 'character': 3, 'series': 4, 'copyright': 4, 'artist': 5}
GENERAL = {
    7: r'adult (?:woman|man)|hair|bangs|eyes|eyebrows|skin|freckles|muscular|beard|ears|tail',
    8: r'dress|shirt|jacket|coat|skirt|pants|gloves|boots|hat|jewelry|earrings|necklace|uniform|clothing|socks|ribbon|armor',
    9: r'smile|smiling|frown|blush|expression|looking|gaze|closed eyes|open mouth',
    10: r'sitting|standing|walking|running|kneeling|lying|holding|reaching|jumping|pose|arms crossed',
    11: r'handbag|bag|umbrella|book|sword|cup|phone|instrument|prop',
    12: r'wide angle|pov|fisheye|low angle|high angle|close[- ]up|shot|lens|perspective|composition|depth of field|full body|foreshortening',
    13: r'outdoors|indoors|mountains?|rivers?|lakes?|forests?|sky|background|beach|city|streets?|cafe|rooms?|landscape|snow|castle',
    14: r'lighting|shadows?|backlit|backlight|rim light|sunlight|golden hour',
    15: r'watercolor|painting|coloring|texture|monochrome|grayscale|palette|style|ink|pastel|sketch|saturation|color tone',
}
PATTERNS = {group: re.compile(r'\b(?:' + terms + r')\b') for group, terms in GENERAL.items()}
SPECIAL = re.compile(r'\b(?:BREAK|AND|ADDCOL|ADDROW|ADDBASE|ADDCOMM|COUPLE)\b|\||\[[^\]]*\]|__\S+?__|(?im:\b(?:regional(?: prompt)?|lora trigger|trigger)\s*[:：]|^\s*(?:positive|negative|prompt|region\s*\d*)\s*[:：])')
PROSE = re.compile(r'[。！？]|[.!?](?:\s|$)|(?:^|\s)(?:is|are|was|were|sits|stands|wears|flows|with her|with his)\s|^(?:an?|the)\s+(?:\S+\s+){4}', re.I)
PREAMBLE = re.compile(r'^\s*(?:ye-pop|deviantart)(?:\s|,|$)', re.I)


class Formatter:
    def __init__(self):
        self.dictionary = TagDictionary()
        self.wiki = TagWiki(self.dictionary.home)
        self.cache = {}

    def category(self, tag, kind=None):
        if kind == 'literal' and not LITERAL.fullmatch(tag):
            return 6
        if re.match(r'^(?:<(?:lora|lyco|embedding):|embedding:)', tag, re.I):
            return 6
        lookup = re.sub(r'^\((.*):[+-]?\d+(?:\.\d+)?\)$', r'\1', tag)
        lookup = lookup.replace(r'\(', '(').replace(r'\)', ')')
        key = normal_tag(lookup)
        if SCORE.fullmatch(key) or META.fullmatch(key):
            return 1
        if COUNT.fullmatch(key):
            return 2
        if key.startswith('@'):
            return 5
        if re.fullmatch(r'(?:watercolor|oil painting|acrylic painting|ink painting|digital painting)(?: \(medium\))?', key):
            return 15
        if kind in KINDS:
            return KINDS[kind]
        cache_key = (key, kind)
        if cache_key not in self.cache:
            self.cache[cache_key] = self.classify(key, kind)
        return self.cache[cache_key]

    def classify(self, key, kind):
        rows = []
        try:
            rows = self.dictionary.lookup(key)
        except (OSError, ValueError, SQLiteError):
            pass
        if kind == 'general':
            # A structured general tag such as "quiet" can also be a character name.
            rows = [row for row in rows if row['category'] not in ('character', 'copyright', 'artist')]
        # Booru marks medium tags as meta for browsing; they describe the drawing style.
        if key.endswith(' (medium)') and rows and PATTERNS[15].search(key):
            return 15
        primary = [row for row in rows if row['source'] in ('danbooru', 'gelbooru', 'anima')]
        categories = {KINDS.get(row['category'], 16) for row in (primary or rows)}
        if len(categories) == 1 and 16 not in categories:
            return next(iter(categories))
        if len(categories) > 1:
            return 16
        if kind is None and not rows and (qualified := re.fullmatch(r'(.+) \(([^()]+)\)', key)):
            name, series = qualified.groups()
            try:
                if self.dictionary.lookup(name, category='character') and self.dictionary.lookup(series, category='copyright'):
                    return 3
            except (OSError, ValueError, SQLiteError):
                pass
        # Specific phrases (e.g. closed eyes, holding a bag, or paper texture)
        # take priority over a single word that belongs to another group.
        for group in (9, 10, 12, 14, 15, 7, 8, 11, 13):
            if PATTERNS[group].search(key):
                return group
        canonical = next((row['name'] for row in rows if row['source'] == 'danbooru'), None)
        if canonical:
            try:
                definition = self.wiki.definition(canonical)
            except (OSError, ValueError, SQLiteError):
                definition = ''
            first = re.split(r'[.!?\n]', definition, maxsplit=1)[0].casefold()
            groups = [group for group, pattern in PATTERNS.items() if pattern.search(first)]
            if len(groups) == 1:
                return groups[0]
        return 16

    def layout(self, tags, *, kinds=None, reorder=True, trailing=False):
        if not reorder:
            original = ', '.join(tags)
            parsed = scan_prompt_tags(original)
            if parsed is None or any(SPECIAL.search(tag) for tag in tags):
                return original
            return ',\n'.join(parsed[0]) if not parsed[1] and not parsed[2] else original
        if any(SPECIAL.search(tag) or PREAMBLE.match(tag) for tag in tags):
            return None
        kinds = kinds or {}
        groups = [(self.category(tag, kinds.get(tag)), tag) for tag in tags]
        counts = [tag for group, tag in groups if group == 2]
        if (sum(group == 3 for group, _ in groups) > 1 or len(counts) > 1
                or any(int(match[0]) > 1 for tag in counts if (match := re.search(r'\d+', tag)))
                or any(re.search(r'\b(?:multiple|two|three) (?:girls|boys|people|women|men)\b', normal_tag(tag)) for tag in tags)):
            # Keep each attribute where the author put it. Only change comma spacing.
            return ',\n'.join(tags) + (',' if trailing else '')
        ordered = sorted(groups, key=lambda item: item[0])
        lines = []
        for index, (group, tag) in enumerate(ordered):
            if index and group != ordered[index - 1][0]:
                lines.append('')
            lines.append(tag + (',' if index < len(ordered) - 1 or trailing else ''))
        return '\n'.join(lines)

    def format(self, text):
        if PREAMBLE.match(text):
            return text
        parsed = scan_prompt_tags(text)
        if parsed is None:
            return text
        tags, caption, trailing = parsed
        if not tags or any(PROSE.search(tag) or '\n' in tag or '\r' in tag for tag in tags):
            return text
        formatted = self.layout(tags, trailing=trailing)
        if formatted is None:
            return text
        return formatted + ('\n\n' + caption if caption else '')
