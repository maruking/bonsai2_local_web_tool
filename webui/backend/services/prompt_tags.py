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
