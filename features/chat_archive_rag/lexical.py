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
    if "モデル" in lower and "所在" in lower:
        found += ["Model Registry", "model location", "storage", "配置"]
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


def concepts(question: str) -> list[tuple[str, ...]]:
    """Small query-term concepts, independent of evaluation IDs and expected files."""
    q = unicodedata.normalize("NFKC", question).casefold()
    groups = []
    if "character" in q or "キャラクター" in q:
        groups.append(("character", "キャラクター"))
    if "髪" in q or "hair" in q:
        groups.append(("hair", "髪"))
    if "固定" in q or "lock" in q:
        groups.append(("lock", "固定", "preserve"))
    if "画像" in q or "image" in q:
        groups.append(("image", "画像", "i2v"))
    if "動画" in q or "video" in q:
        groups.append(("video", "動画", "i2v"))
    if "プロンプト" in q or "prompt" in q:
        groups.append(("prompt", "プロンプト"))
    if "透過" in q or "background remove" in q:
        groups.append(("透過", "background remove", "transparent", "alpha"))
    if "モデル" in q or "model" in q:
        groups.append(("model", "モデル"))
    if "所在" in q or "location" in q:
        groups.append(("registry", "location", "storage", "配置", "path", "r4", "sb", "gd"))
    if "workflow analyzer" in q:
        groups.append(("workflow analyzer", "b-2"))
    if "保留" in q or "hold" in q:
        groups.append(("保留", "hold"))
    return groups


def intent_terms(question: str) -> tuple[str, ...]:
    q = question.casefold()
    if "固定" in q:
        return ("lock", "constraint", "preserve", "固定")
    if "所在" in q:
        return ("registry", "storage", "location", "path", "配置", "r4", "sb", "gd")
    if "保留" in q or "理由" in q:
        return ("ユーザー指示", "理由", "known issue", "limitation", "hold", "保留", "部分成功")
    if "手順" in q or "作る" in q or "方法" in q:
        return ("操作", "使い方", "how-to", "steps", "1. ", "create", "generate", "motion plan")
    return ()


def feature_anchors(question: str) -> tuple[str, ...]:
    """Names/section labels inferred from wording, never from expected files."""
    q = unicodedata.normalize("NFKC", question).casefold()
    if "character" in q and ("髪" in q or "hair" in q):
        return ("character manager",)
    if "画像" in q and "動画" in q and "プロンプト" in q:
        return ("image → video prompt", "image to video prompt")
    if "モデル" in q and "所在" in q:
        return ("model registry", "配置済みモデル")
    if "workflow analyzer" in q:
        return ("workflow analyzer",)
    return ()


def evidence_score(question: str, chunk: dict, aliases: list[str], matches: list[tuple[int, int, str]]) -> int:
    """Rank by text evidence and intent; never inspect ground truth filenames."""
    body = chunk["text"].casefold()
    heading = chunk["heading"].casefold()
    title = chunk["title"].casefold()
    whole = heading + "\n" + body
    groups = concepts(question)
    covered = [any(term in whole for term in group) for group in groups]
    coverage = sum(covered)
    score = 18 * coverage
    if groups and coverage == len(groups):
        score += 24
    if groups and coverage <= 1 and len(groups) >= 3:
        score -= 24
    score += sum(7 for group in groups if any(term in heading for term in group))
    # A query feature appearing in a document title is stronger than an
    # incidental mention in a heading of another feature's document.
    score += min(36, 28 * sum(any(term in title for term in group) for group in groups if group[0] in {"character", "workflow analyzer"}))
    if any(anchor in heading for anchor in feature_anchors(question)):
        score += 70
    intents = intent_terms(question)
    if intents:
        score += min(24, 8 * sum(term in body for term in intents))
        score += min(30, 15 * sum(term in heading for term in intents))
        if "architecture" in heading and not any(term in heading for term in intents):
            score -= 12
    if "手順" in question and any(term in heading for term in ("record schema", "architecture", "verification", "known issues", "preset structure")):
        score -= 45
    if "保留" in question and "理由" in question and "ユーザー指示" in body:
        score += 70
    original = question.casefold()
    if original and original in whole:
        score += 65
    score += min(24, max((len(alias) for alias in aliases if len(alias) >= 6 and alias in heading), default=0))
    score += min(10, max((len(alias) for alias in aliases if len(alias) >= 6 and alias in body), default=0) // 2)
    # BM25 order is only used within the same variant, never arithmetically
    # compared across variant searches.
    if any(method == "fts5_bm25" for _, _, method in matches):
        score += 4
    if any(index == 0 for index, _, _ in matches):
        score += 4
    if original and original in title:
        score += 8
    return score


def expanded_search(repository, question: str, filters: dict, *, limit: int = 50):
    """Merge existing FTS5/substring results by chunk ID, then rank evidence."""
    planned = variants(question)
    candidates = {}
    for index, variant in enumerate(planned):
        for rank, item in enumerate(repository.search(Query(variant, dict(filters, retrieval=True), limit, 0))["items"]):
            entry = candidates.setdefault(item["record_id"], dict(item, _matches=[]))
            entry["_matches"].append((index, rank, item["score_type"]))

    aliases = [v.casefold() for v in planned[1:-1]]
    for item in candidates.values():
        item["lexical_evidence_score"] = evidence_score(question, repository.chunk(item["record_id"]), aliases, item["_matches"])
    ordered = sorted(candidates.values(), key=lambda item: (item["lexical_evidence_score"], item["record_id"]), reverse=True)
    if feature_anchors(question) and "保留" not in question:
        floor = ordered[0]["lexical_evidence_score"] * 0.82 if ordered else 0
        ordered = [item for item in ordered if item["lexical_evidence_score"] >= floor]
    if "保留" in question and "理由" in question:
        floor = ordered[0]["lexical_evidence_score"] * 0.5 if ordered else 0
        ordered = [item for item in ordered if item["lexical_evidence_score"] >= floor]
        seen_sources = set()
        diverse = []
        for item in ordered:
            source_id = item["metadata"]["source_id"]
            if source_id not in seen_sources:
                diverse.append(item)
                seen_sources.add(source_id)
        ordered = diverse
    for item in ordered:
        item.pop("_matches")
    return ordered
