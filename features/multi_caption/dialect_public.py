"""Public output dialects shared with QA-derived prompt proposals."""
from .normalization import VARIANTS


def dialects():
    return list(VARIANTS)


def output_kind(model_type):
    if model_type not in VARIANTS:
        raise ValueError('Unsupported model dialect')
    return 'negative' if model_type in ('pony', 'sdxl') else 'avoid'
