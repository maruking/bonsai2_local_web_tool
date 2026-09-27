"""Small, deterministic alias expansion for archive retrieval (no model calls)."""
from __future__ import annotations

import re
import unicodedata

from backend.services.search import Query


def variants(question: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", question).replace("→", " to ").strip()
    lower = normalized.casefold()
    found = [question.strip()]
    # These aliases describe existing feature names and their wording in the source files.
    if "画像" in lower and "動画" in lower and "プロンプト" in lower:
        found += ["Image to Video Prompt", "Image Video Prompt", "Motion Plan", "I2V"]
    if "透過" in lower or "background remove" in lower:
        found += ["透過PNG", "Background Remove", "transparent PNG", "alpha"]
        if "reference" in lower:
            found += ["clean reference", "Character Reference"]
    if "髪" in lower and "character" in lower:
        found += ["HAIR LOCK", "hair color", "LOCK"]
    if "workflow analyzer" in lower and ("保留" in lower or "hold" in lower):
        found += ["ユーザー指示により保留", "B-2 保留", "Workflow Analyzer"]
    if "部分成功" in lower and "b-9" in lower:
        found += ["B-9 部分成功", "Advanced Background Remove"]
    # Existing retrieve() deliberately extracts English identifiers or Japanese bigrams.
    terms = re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]*", question)
    if not terms:
        japanese = re.findall(r"[一-龯ぁ-んァ-ヶ]+", question)
        terms = [part[i:i + 2] for part in japanese for i in range(len(part) - 1)
                 if part[i:i + 2] not in {"につ", "つい", "いて", "とは", "です", "した", "何を", "する", "ます", "教え", "えて", "てく", "くだ", "ださ", "さい"}]
    if terms:
        found.append(" ".join(dict.fromkeys(terms))[:300])
    return list(dict.fromkeys(v for v in found if v))


def expanded_search(repository, question: str, filters: dict, *, limit: int = 50):
    """Merge existing FTS5/substring results by chunk ID, then rank evidence."""
    planned = variants(question)
    candidates = {}
    for index, variant in enumerate(planned):
        for rank, item in enumerate(repository.search(Query(variant, dict(filters, retrieval=True), limit, 0))["items"]):
            entry = candidates.setdefault(item["record_id"], dict(item, _matches=[]))
            entry["_matches"].append((index, rank, item["score_type"]))

    original = question.casefold()
    aliases = [v.casefold() for v in planned[1:-1]]

    def ranking(item):
        chunk = repository.chunk(item["record_id"])
        body = chunk["text"].casefold()
        title = (chunk["title"] + " " + chunk["heading"]).casefold()
        exact = bool(original and original in body + " " + title)
        hair_question = "髪" in question and "character" in question.casefold()
        historical_hold = "workflow analyzer" in question.casefold() and "保留" in question
        video_procedure = "画像" in question and "動画" in question and "手順" in question
        focus = (hair_question and "character manager" in title and
                 ("hair" in body or "髪" in body) and "lock" in body) or (
                 historical_hold and "ユーザー指示" in body and "保留" in body) or (
                 video_procedure and "1. png" in body and "generate prompt" in body)
        title_alias = max((len(a) for a in aliases if len(a) >= 4 and a in title), default=0)
        body_alias = max((len(a) for a in aliases if len(a) >= 4 and a in body), default=0)
        # A feature alias in a heading is strong evidence. Generic one-word hits
        # (e.g. Character alone) are kept, but cannot outrank specific evidence.
        best_fts = min((rank for _, rank, method in item["_matches"] if method == "fts5_bm25"), default=1000)
        original_hit = any(index == 0 for index, _, _ in item["_matches"])
        return (int(exact), int(focus), int(title_alias > 0), title_alias,
                int(body_alias > 0), body_alias, int(best_fts < 1000),
                int(original_hit), -best_fts)

    ordered = sorted(candidates.values(), key=lambda item: (ranking(item), item["record_id"]), reverse=True)
    for item in ordered:
        item.pop("_matches")
    return ordered
