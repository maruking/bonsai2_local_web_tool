"""Shared lexical formatting; checkpoint defaults remain feature configuration."""
import re
SCORE = re.compile(r'score_[1-9]', re.I)
LITERAL = re.compile(r'<(?:lora|lyco|embedding):[^<>\r\n]{1,160}>|\((?:[^()\r\n]|\([^()\r\n]*\)){1,160}:[+-]?\d+(?:\.\d+)?\)|\bembedding:[\w./-]+', re.I)
def normal_tag(text):
    score = text.strip().lower()
    return score if SCORE.fullmatch(score) else ' '.join(text.lower().replace('_', ' ').split())
def anima_tag(text, category='general'):
    if LITERAL.fullmatch(text.strip()): return text.strip()
    value = normal_tag(text.lstrip('@'))
    return '@' + value if category == 'artist' else value


def scan_prompt_tags(text):
    """Split top-level commas and recognize a blank line introducing a caption.

    Return None for ambiguous syntax. Tag spelling and caption bytes stay intact.
    """
    tags, stack = [], []
    quote, escaped, start, index = '', False, 0, 0
    closing = {'(': ')', '<': '>'}
    while index < len(text):
        char = text[index]
        if escaped:
            escaped = False
        elif char == '\\':
            escaped = True
        elif quote:
            if char == quote:
                quote = ''
        elif char in '\"\'' and (index == 0 or not text[index - 1].isalnum()):
            quote = char
        elif char in closing:
            stack.append(closing[char])
        elif char in ')>':
            if not stack or stack.pop() != char:
                return None
        elif char in '[]{}':
            return None
        elif not stack and char == ',':
            tag = text[start:index].strip()
            if not tag:
                return None
            tags.append(tag)
            start = index + 1
        elif not stack and char in '\r\n' and text[start:index].strip():
            if not text[index:].strip():
                break
            boundary = re.match(r'\r?\n[ \t]*\r?\n', text[index:])
            if not boundary:
                return None
            tags.append(text[start:index].strip())
            return tags, text[index + boundary.end():], False
        index += 1
    if escaped or quote or stack:
        return None
    tail = text[start:].strip()
    if tail:
        tags.append(tail)
    return tags, '', bool(tags and not tail)
