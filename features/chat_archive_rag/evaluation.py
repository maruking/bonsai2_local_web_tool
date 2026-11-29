"""B-12 document and chunk evaluation of deterministic lexical retrieval."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import uuid

from backend.services.search import Query
from .lexical import expanded_search, variants


STEP_ID = "B-12"
TITLE = "RAG Real Data Evaluation"
QUERY_TYPES = {"EXACT", "PARTIAL", "NATURAL_LANGUAGE", "HISTORICAL", "CROSS_PROJECT"}
TOP_K = 6

# Auditable query-specific evidence concepts. A relevant document alone never
# makes a chunk relevant; every concept group must occur in that chunk.
EVIDENCE = {
    "E1": (("maru.prompt.intent",),),
    "E2": (("character_clothing_states",),),
    "E3": (("laplacian",),),
    "P1": (("prompt dialect",),),
    "P2": (("透過png", "background remove", "alpha"),),
    "P3": (("retry conditions",),),
    "N1": (("hair", "髪"), ("lock", "固定")),
    "N2": (("background remove", "透過", "transparent"), ("reference", "character")),
    "N3": (("model registry", "モデル", "model"), ("所在", "location", "path", "registry")),
    "N4": (("image → video", "image to video", "i2v"),
           ("1. png", "create / reset motion plan", "generate prompt · cpu")),
    "H1": (("workflow analyzer", "b-2"), ("ユーザー指示",)),
    "H2": (("b-9", "background remove"), ("部分成功", "backend", "compare")),
}


def chunk_relevant(query_id, document_relevant, heading, text):
    if not document_relevant:
        return False
    groups = EVIDENCE.get(query_id)
    if not groups:
        return False
    haystack = (heading + "\n" + text).casefold()
    return all(any(term in haystack for term in group) for group in groups)


def now():
    return datetime.now(timezone.utc).isoformat()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def trace(run_id, action, *, actor="SYSTEM", inputs=None, operations=None,
          retrieved_sources=None, decisions=None, outputs=None, errors=None,
          status="DONE"):
    stamp = now()
    return dict(trace_id=uuid.uuid4().hex, run_id=run_id, step_id=STEP_ID,
                started_at=stamp, completed_at=stamp, actor=actor,
                action=action, inputs=inputs or {}, operations=operations or [],
                retrieved_sources=retrieved_sources or [], decisions=decisions or [],
                outputs=outputs or {}, errors=errors or [], status=status)


def evaluate(service, dataset_root: Path, specifications: list[dict]):
    """Use the public repository search; expected documents are manually curated."""
    root = dataset_root.resolve()
    available = {p.name for p in root.rglob("*.md") if p.is_file()}
    if len(available) != len(list(root.rglob("*.md"))):
        raise ValueError("Duplicate Markdown basenames require path-qualified ground truth")
    if not 5 <= len(available) <= 20:
        raise ValueError("B-12 dataset must contain 5–20 Markdown documents")
    if not 10 <= len(specifications) <= 20:
        raise ValueError("B-12 requires 10–20 queries")
    if len({s["id"] for s in specifications}) != len(specifications):
        raise ValueError("Duplicate query IDs")
    outcome = []
    for spec in specifications:
        if spec["type"] not in QUERY_TYPES:
            raise ValueError("Unknown B-12 query type")
        expected = set(spec["expected_documents"])
        if expected - available:
            raise ValueError("Expected document missing from dataset: " + ", ".join(sorted(expected - available)))
        filters = {"collection": "Default", "source_type": "chatgpt_markdown"}
        expanded_used = False
        if spec["type"] == "NATURAL_LANGUAGE":
            expanded_used = len(variants(spec["query"])) > 2
            citations = service.retrieve(SimpleNamespace(check=lambda: None), {"query": spec["query"], "filters": filters})["sources"]
            raw_hits = [dict(rank=rank, source_id=c["source_id"], chunk_id=c["chunk_id"],
                             filename=c["filename"], heading=c["heading"], excerpt=c["text"][:600],
                             method="ask_retrieval_" + c["method"])
                        for rank, c in enumerate(citations, 1)]
        else:
            base_items = service.repository.search(Query(spec["query"], filters, 50, 0))["items"]
            expanded_used = len(variants(spec["query"])) > 2 and (
                spec["type"] == "PARTIAL" or (spec["type"] == "HISTORICAL" and not base_items))
            if expanded_used:
                items = expanded_search(service.repository, spec["query"], filters)[:TOP_K]
            else:
                items = base_items
            raw_hits = [dict(rank=rank, source_id=item["metadata"]["source_id"], chunk_id=item["record_id"],
                             filename=item["metadata"]["filename"], heading=item["metadata"]["heading"],
                             excerpt=item["snippet"], method=item["score_type"])
                        for rank, item in enumerate(items, 1)]
        hits = []
        for hit in raw_hits:
            if hit["filename"] not in available:
                continue
            document_label = hit["filename"] in expected
            full_text = service.repository.chunk(hit["chunk_id"])["text"]
            chunk_label = chunk_relevant(spec["id"], document_label, hit["heading"], full_text)
            hits.append(dict(hit, relevant=chunk_label, document_relevant=document_label,
                             chunk_relevant=chunk_label,
                             notes=compact({"document_relevant": document_label,
                                            "chunk_relevant": chunk_label, "label_version": 1})))
        documents = list(dict.fromkeys(h["filename"] for h in hits))
        found = expected.intersection(documents)
        irrelevant = set(documents) - expected
        missed = expected - set(documents)
        metrics = dict(expected_count=len(expected), retrieved_count=len(documents),
                       relevant_count=len(found), irrelevant_count=len(irrelevant),
                       missed_count=len(missed),
                       recall_estimate=round(len(found) / len(expected), 4) if expected else None,
                       precision_estimate=round(len(found) / len(documents), 4) if documents and expected else (0.0 if expected else None))
        top = hits[:TOP_K]
        relevant_chunks = sum(hit["chunk_relevant"] for hit in top)
        metrics.update(top_k_chunk_precision=round(relevant_chunks / len(top), 4) if top and expected else (0.0 if expected else None),
                       relevant_chunk_count=relevant_chunks if expected else 0,
                       irrelevant_chunk_count=len(top) - relevant_chunks if expected else 0,
                       first_relevant_rank=next((hit["rank"] for hit in hits if hit["chunk_relevant"]), None))
        if not expected:
            result_status, failure = "FAIL", "SOURCE_MISSING"
        elif not found:
            result_status = "FAIL"
            failure = "SEMANTIC_GAP" if spec["type"] == "NATURAL_LANGUAGE" else ("NO_RESULT" if not documents else "LOW_RECALL")
        elif missed:
            result_status = "WEAK"
            failure = "SEMANTIC_GAP" if spec["type"] == "NATURAL_LANGUAGE" else "LOW_RECALL"
        elif metrics["precision_estimate"] < 0.5:
            result_status, failure = "WEAK", "LOW_PRECISION"
        else:
            result_status, failure = "GOOD", None
        category = "SOURCE_COVERAGE_FAIL" if not expected else ("RETRIEVAL_FAIL" if result_status == "FAIL" else None)
        outcome.append(dict(query_id=spec["id"], query_text=spec["query"], query_type=spec["type"],
                            expected_documents=sorted(expected), retrieved_documents=documents,
                            hits=hits, metrics=metrics, result_status=result_status,
                            failure_type=failure, failure_category=category,
                            chunk_quality="WEAK" if expected and metrics["top_k_chunk_precision"] < 0.5 else "GOOD" if expected else "NOT_SCORED",
                            normalization=variants(spec["query"]) if expanded_used or spec["type"] == "NATURAL_LANGUAGE" else [spec["query"]],
                            notes=spec.get("notes", "")))
    return outcome


def summarize(queries):
    scored = [q for q in queries if q["expected_documents"]]
    expected = sum(q["metrics"]["expected_count"] for q in scored)
    retrieved = sum(q["metrics"]["retrieved_count"] for q in scored)
    relevant = sum(q["metrics"]["relevant_count"] for q in scored)
    chunk_relevant_count = sum(q["metrics"]["relevant_chunk_count"] for q in scored)
    chunk_irrelevant_count = sum(q["metrics"]["irrelevant_chunk_count"] for q in scored)
    counts = defaultdict(lambda: defaultdict(int))
    for query in queries:
        counts[query["query_type"]][query["result_status"]] += 1
    return dict(query_count=len(queries), scored_query_count=len(scored),
                expected_count=expected, retrieved_count=retrieved, relevant_count=relevant,
                irrelevant_count=retrieved - relevant, missed_count=expected - relevant,
                recall_estimate=round(relevant / expected, 4) if expected else None,
                precision_estimate=round(relevant / retrieved, 4) if retrieved else 0.0,
                top_k_chunk_precision=round(chunk_relevant_count / (chunk_relevant_count + chunk_irrelevant_count), 4)
                if chunk_relevant_count + chunk_irrelevant_count else 0.0,
                relevant_chunk_count=chunk_relevant_count, irrelevant_chunk_count=chunk_irrelevant_count,
                retrieval_fail_count=sum(q["failure_category"] == "RETRIEVAL_FAIL" for q in queries),
                source_coverage_fail_count=sum(q["failure_category"] == "SOURCE_COVERAGE_FAIL" for q in queries),
                by_type={kind: dict(counts[kind]) for kind in sorted(QUERY_TYPES)},
                failed_query_count=sum(q["result_status"] == "FAIL" for q in queries),
                weak_query_count=sum(q["result_status"] == "WEAK" for q in queries))


def vector_decision(queries):
    natural = [q for q in queries if q["query_type"] == "NATURAL_LANGUAGE"]
    gaps = [q for q in natural if q["failure_type"] == "SEMANTIC_GAP"]
    if len(gaps) >= 2:
        return "VECTOR_RECOMMENDED_LATER"
    if not natural:
        return "INSUFFICIENT_EVIDENCE"
    # Four natural questions in one ten-file corpus cannot establish that a
    # vector index is generally unnecessary, even when lexical ranking passes.
    return "INSUFFICIENT_EVIDENCE"


def compress(queries, metrics, decision):
    failed = [q["query_id"] for q in queries if q["result_status"] != "GOOD"]
    referenced = sorted({h["filename"] for q in queries for h in q["hits"] if h["relevant"]})
    return dict(summary=f"{metrics['query_count']} queries, document recall {metrics['recall_estimate']}, precision {metrics['precision_estimate']}",
                facts=[f"Dataset: {len({d for q in queries for d in q['expected_documents']})} expected document names across scored queries",
                       f"Failed queries: {metrics['failed_query_count']}; weak queries: {metrics['weak_query_count']}"],
                decisions=[decision], limitations=["Chunk labels use explicit query evidence concepts; these are deterministic proxies, not independent human judgments",
                                                "Cross-project source coverage is absent from the curated dataset"],
                failed_cases=failed,
                reusable_lessons=["Keep exact/partial and natural-language query outcomes separate before considering vector retrieval"],
                source_refs=referenced)


def candidates(run_id, queries, metrics, decision):
    created = now()
    all_docs = sorted({d for q in queries for d in q["expected_documents"]})
    items = [dict(type="DECISION", content="B-12 does not introduce vector or embedding retrieval; reassess after more source coverage and natural-language tests.",
                  source_queries=[q["query_id"] for q in queries if q["query_type"] == "NATURAL_LANGUAGE"],
                  source_documents=all_docs, evidence_refs=["vector_decision:" + decision], scope="PROJECT")]
    gaps = [q for q in queries if q["failure_type"] == "SEMANTIC_GAP"]
    if gaps:
        items.append(dict(type="KNOWN_LIMITATION", content="Natural-language wording missed expected documents in this B-12 query set.",
                          source_queries=[q["query_id"] for q in gaps],
                          source_documents=sorted({d for q in gaps for d in q["expected_documents"]}),
                          evidence_refs=["query:" + q["query_id"] for q in gaps], scope="PROJECT"))
    missing = [q for q in queries if q["failure_type"] == "SOURCE_MISSING"]
    if missing:
        items.append(dict(type="CONSTRAINT", content="The initial ai_doc dataset contains Bonsai documents only; cross-project retrieval cannot be validated from it.",
                          source_queries=[q["query_id"] for q in missing], source_documents=[],
                          evidence_refs=["query:" + q["query_id"] for q in missing], scope="PROJECT"))
    return [dict(candidate_id=uuid.uuid4().hex, type=i["type"], content=i["content"],
                 status="REVIEW_REQUIRED", source_project="bonsai2", source_step=STEP_ID,
                 source_run=run_id, source_queries=i["source_queries"],
                 source_documents=i["source_documents"], evidence_refs=i["evidence_refs"],
                 scope=i["scope"], created_at=created) for i in items]


def build_run(service, dataset_root, specifications, index_summary):
    run_id = uuid.uuid4().hex
    created = now()
    traces = [trace(run_id, "run_start", actor="CODEX", inputs={"dataset": str(dataset_root), "query_count": len(specifications)}),
              trace(run_id, "index", operations=["incremental_refresh"], outputs=index_summary)]
    queries = evaluate(service, Path(dataset_root), specifications)
    for query in queries:
        traces.append(trace(run_id, "query_normalization", inputs={"query_id": query["query_id"]},
                            outputs={"variants": query["normalization"]}))
        traces.append(trace(run_id, "search_and_ranking", inputs={"query_id": query["query_id"], "query": query["query_text"]},
                            operations=["fts5_or_substring", "deduplicate_chunk", "lexical_rank"],
                            retrieved_sources=[h["chunk_id"] for h in query["hits"]],
                            outputs={"result_count": len(query["hits"]), "top_ranked": [h["chunk_id"] for h in query["hits"][:TOP_K]]}))
        traces.append(trace(run_id, "relevance_judgment", actor="CODEX", inputs={"query_id": query["query_id"], "expected": query["expected_documents"]},
                            decisions=[query["result_status"], query["failure_type"]] if query["failure_type"] else [query["result_status"]],
                            outputs=query["metrics"]))
    metrics = summarize(queries)
    decision = vector_decision(queries)
    compression = compress(queries, metrics, decision)
    knowledge = candidates(run_id, queries, metrics, decision)
    traces.extend([trace(run_id, "metrics", outputs=metrics),
                   trace(run_id, "vector_decision", actor="CODEX", decisions=[decision]),
                   trace(run_id, "compression", outputs={"failed_cases": compression["failed_cases"]}),
                   trace(run_id, "candidate_creation", outputs={"count": len(knowledge), "status": "REVIEW_REQUIRED"}),
                   trace(run_id, "report_generation", actor="CODEX", outputs={"format": "Markdown"})])
    scored = [q for q in queries if q["expected_documents"]]
    status = "DONE" if (
        metrics["retrieval_fail_count"] == 0
        and metrics["recall_estimate"] == 1.0
        and metrics["precision_estimate"] > 0.65
        and metrics["top_k_chunk_precision"] > 0.60
        and all(q["result_status"] == "GOOD" and q["chunk_quality"] == "GOOD" for q in scored)
        and all(q["metrics"]["first_relevant_rank"] is not None
                and q["metrics"]["first_relevant_rank"] <= 2
                for q in scored if q["query_type"] in {"NATURAL_LANGUAGE", "HISTORICAL"})
    ) else "VERIFY"
    dataset_root = Path(dataset_root).resolve()
    source_hashes = {str(p.relative_to(dataset_root)): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in dataset_root.rglob("*.md") if p.is_file()}
    step_result = dict(step={"id": STEP_ID, "title": TITLE, "status": status},
                       objective="Evaluate existing Bonsai RAG retrieval against selected real Markdown sources",
                       inputs={"dataset": str(dataset_root), "source_sha256": source_hashes,
                               "query_set": "features/chat_archive_rag/b12_queries.json", "query_specifications": specifications,
                               "retrieval_engine": "FTS5 + substring + deterministic alias merge", "relevance_label_version": 1},
                       test_plan={"query_count": len(specifications), "types": sorted(QUERY_TYPES), "ground_truth": "manually curated source documents"},
                       execution_summary={"index": index_summary, "scored_queries": metrics["scored_query_count"]},
                       result={"queries": [{k: v for k, v in q.items() if k != "hits"} for q in queries]},
                       metrics=metrics,
                       limitations=compression["limitations"], decisions={"vector": decision},
                       knowledge_candidates=[c["candidate_id"] for c in knowledge],
                       outputs={"database_tables": ["rag_evaluation_runs", "rag_evaluation_queries", "rag_evaluation_results", "rag_execution_traces", "rag_result_compressions", "rag_knowledge_candidates"],
                                "report": f"results/b12_evaluation_{run_id}.md"},
                       next_step="Review C1/C2 source coverage when curated Cross Project documents become available; keep candidates REVIEW_REQUIRED")
    return dict(run_id=run_id, created_at=created, completed_at=now(), status=status, step_result=step_result,
                queries=queries, traces=traces, metrics=metrics, vector_decision=decision,
                compression=compression, candidates=knowledge, index_summary=index_summary,
                dataset_root=str(dataset_root))


def save_run(database, run):
    """Insert all B-12 records atomically; existing RAG tables are untouched."""
    with database.transaction() as con:
        con.execute("INSERT INTO rag_evaluation_runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run["run_id"], STEP_ID, TITLE, run["status"], run["step_result"]["objective"],
                     compact(run["step_result"]["inputs"]), compact(run["step_result"]["test_plan"]),
                     compact(run["index_summary"]), compact(run["metrics"]), run["vector_decision"],
                     compact(run["step_result"]), run["created_at"], run["completed_at"], 1))
        for query in run["queries"]:
            ident = run["run_id"] + ":" + query["query_id"]
            con.execute("INSERT INTO rag_evaluation_queries VALUES(?,?,?,?,?,?,?,?,?)",
                        (ident, run["run_id"], query["query_type"], query["query_text"],
                         compact(query["expected_documents"]), query["result_status"],
                         compact(query["metrics"]), query["failure_type"], query["notes"]))
            for hit in query["hits"]:
                con.execute("INSERT INTO rag_evaluation_results VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (uuid.uuid4().hex, ident, hit["rank"], hit["source_id"], hit["chunk_id"],
                             hit["filename"], hit["heading"], hit["excerpt"], hit["method"],
                             int(hit["relevant"]), hit["notes"]))
        for item in run["traces"]:
            con.execute("INSERT INTO rag_execution_traces VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (item["trace_id"], run["run_id"], STEP_ID, item["started_at"], item["completed_at"],
                         item["actor"], item["action"], compact(item["inputs"]), compact(item["operations"]),
                         compact(item["retrieved_sources"]), compact(item["decisions"]), compact(item["outputs"]),
                         compact(item["errors"]), item["status"]))
        con.execute("INSERT INTO rag_result_compressions VALUES(?,?,?)", (run["run_id"], compact(run["compression"]), now()))
        for item in run["candidates"]:
            con.execute("INSERT INTO rag_knowledge_candidates VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (item["candidate_id"], run["run_id"], item["type"], item["content"], item["status"],
                         item["source_project"], item["source_step"], compact(item["source_queries"]),
                         compact(item["source_documents"]), compact(item["evidence_refs"]), item["scope"], item["created_at"]))


def compare_run(database, repository, old_run_id, new_run):
    """Re-label preserved old hits with the same chunk rules; no old row changes."""
    with database.connect() as con:
        baseline = con.execute("SELECT metrics_json,step_result_json FROM rag_evaluation_runs WHERE run_id=?", (old_run_id,)).fetchone()
        if baseline is None:
            raise ValueError("B-12 baseline run not found")
        old_queries = [dict(row) for row in con.execute(
            "SELECT * FROM rag_evaluation_queries WHERE run_id=?", (old_run_id,))]
        old_hits = {row["query_id"]: [dict(hit) for hit in con.execute(
            "SELECT * FROM rag_evaluation_results WHERE query_id=? ORDER BY rank", (row["query_id"],))]
            for row in old_queries}
    previous_hashes = json.loads(baseline["step_result_json"])["inputs"]["source_sha256"]
    current_hashes = new_run["step_result"]["inputs"]["source_sha256"]
    if previous_hashes != current_hashes:
        raise ValueError("Baseline source hashes differ; before/after would not be comparable")
    if len(old_queries) != len(new_run["queries"]):
        raise ValueError("Baseline query count differs")
    by_id = {q["query_id"]: q for q in new_run["queries"]}
    rows = []
    old_relevant = old_irrelevant = 0
    for old in old_queries:
        query_id = old["query_id"].split(":")[-1]
        new = by_id[query_id]
        if old["query_text"] != new["query_text"] or json.loads(old["expected_json"]) != new["expected_documents"]:
            raise ValueError("Baseline query or expected documents differ")
        expected = set(new["expected_documents"])
        hits = old_hits[old["query_id"]]
        labels = []
        for hit in hits:
            text = repository.chunk(hit["chunk_id"])["text"]
            labels.append(chunk_relevant(query_id, hit["filename"] in expected, hit["heading"], text))
        if expected:
            old_relevant += sum(labels[:TOP_K])
            old_irrelevant += len(labels[:TOP_K]) - sum(labels[:TOP_K])
        old_metrics = json.loads(old["metrics_json"])
        new_metrics = new["metrics"]
        rows.append(dict(query_id=query_id, query=old["query_text"], query_type=old["query_type"],
                         old_status=old["result_status"], new_status=new["result_status"],
                         old_failure=old["failure_type"], new_failure=new["failure_type"],
                         old_document_relevant=old_metrics["relevant_count"],
                         old_document_irrelevant=old_metrics["irrelevant_count"],
                         new_document_relevant=new_metrics["relevant_count"],
                         new_document_irrelevant=new_metrics["irrelevant_count"],
                         old_chunk_relevant=sum(labels[:TOP_K]) if expected else 0,
                         old_chunk_irrelevant=len(labels[:TOP_K]) - sum(labels[:TOP_K]) if expected else 0,
                         new_chunk_relevant=new_metrics["relevant_chunk_count"],
                         new_chunk_irrelevant=new_metrics["irrelevant_chunk_count"],
                         old_first_relevant_rank=next((i for i, label in enumerate(labels, 1) if label), None),
                         new_first_relevant_rank=new_metrics["first_relevant_rank"],
                         old_documents=list(dict.fromkeys(h["filename"] for h in hits)),
                         new_documents=new["retrieved_documents"],
                         change_reason="alias expansion and evidence ranking" if len(new["normalization"]) > 1
                         else "unchanged search path; chunk labels re-evaluated"))
    old_metrics = json.loads(baseline["metrics_json"])
    old_metrics.update(top_k_chunk_precision=round(old_relevant / (old_relevant + old_irrelevant), 4)
                       if old_relevant + old_irrelevant else 0.0,
                       relevant_chunk_count=old_relevant, irrelevant_chunk_count=old_irrelevant,
                       retrieval_fail_count=sum(r["old_status"] == "FAIL" and r["old_failure"] != "SOURCE_MISSING" for r in rows),
                       source_coverage_fail_count=sum(r["old_failure"] == "SOURCE_MISSING" for r in rows))
    return dict(old_run_id=old_run_id, new_run_id=new_run["run_id"],
                old_metrics=old_metrics, new_metrics=new_run["metrics"], queries=rows)


def comparison_markdown(comparison):
    lines = ["## Before / After — same 14 queries and source bytes", "",
             f"Baseline `{comparison['old_run_id']}` → improvement `{comparison['new_run_id']}`.",
             "Old chunk scores were calculated retrospectively with the new explicit evidence rules; the old run was not modified.", "",
             "| ID | Old → new result | First relevant chunk rank | Document relevant / irrelevant | Top-6 chunk relevant / irrelevant | Reason |",
             "|---|---|---|---|---|---|"]
    for row in comparison["queries"]:
        rank = lambda value: str(value) if value is not None else "—"
        lines.append(f"| {row['query_id']} | {row['old_status']} → {row['new_status']} | "
                     f"{rank(row['old_first_relevant_rank'])} → {rank(row['new_first_relevant_rank'])} | "
                     f"{row['old_document_relevant']}/{row['old_document_irrelevant']} → {row['new_document_relevant']}/{row['new_document_irrelevant']} | "
                     f"{row['old_chunk_relevant']}/{row['old_chunk_irrelevant']} → {row['new_chunk_relevant']}/{row['new_chunk_irrelevant']} | "
                     f"{row['change_reason']} |")
    return "\n".join(lines) + "\n"


def markdown_report(run):
    m = run["metrics"]
    lines = ["# RAG Real Data Evaluation — B-12", "", f"Run ID: `{run['run_id']}`",
             f"Step status: **{run['status']}**", f"Dataset: `{run['dataset_root']}`",
             f"Documents: {len(run['step_result']['inputs']['source_sha256'])}; queries: {m['query_count']} ({m['scored_query_count']} with available ground truth).", "",
             "## Outcome", "",
             f"Document-level micro recall: **{m['recall_estimate']}** ({m['relevant_count']}/{m['expected_count']}).",
             f"Document-level micro precision: **{m['precision_estimate']}** ({m['relevant_count']}/{m['retrieved_count']}).",
             f"Top-{TOP_K} chunk precision: **{m['top_k_chunk_precision']}** ({m['relevant_chunk_count']}/{m['relevant_chunk_count'] + m['irrelevant_chunk_count']}).",
             f"Retrieval failures: **{m['retrieval_fail_count']}**; source coverage failures: **{m['source_coverage_fail_count']}**.",
             f"Vector decision: **{run['vector_decision']}**. No vector or embedding was installed.", "",
             "Step status judges the 12 queries with available ground truth. C1/C2 remain SOURCE_COVERAGE_FAIL and are not claimed as retrieval successes.", "",
             "FTS5 + substring with bounded deterministic alias expansion is evaluated here. Read the query outcomes before deciding whether a separate vector experiment is justified.", "",
             "Cross-project queries have no available source in the initial dataset and are excluded from recall/precision denominators.",
             "Document relevance and chunk relevance are separate. Chunk labels use explicit per-query evidence concepts and are deterministic proxies, not independent human judgments. Top-k is the first six returned chunks or fewer when fewer exist.", "",
             "## Dataset", "", ", ".join(sorted(run["step_result"]["inputs"]["source_sha256"])), "",
             "## Index", "", "```json", json.dumps(run["index_summary"], ensure_ascii=False, indent=2), "```", "",
             "## Query results", "",
             "| ID | Type | Query | Expected | Retrieved (rank order) | Document relevant / irrelevant / missed | Chunk relevant / irrelevant (top 6) | First relevant rank | Result | Chunk quality | Failure category |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for q in run["queries"]:
        clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        x = q["metrics"]
        lines.append("| " + " | ".join(map(clean, [q["query_id"], q["query_type"], q["query_text"],
                    ", ".join(q["expected_documents"]) or "none in dataset",
                    ", ".join(q["retrieved_documents"]) or "none",
                    f"{x['relevant_count']} / {x['irrelevant_count']} / {x['missed_count']}",
                    f"{x['relevant_chunk_count']} / {x['irrelevant_chunk_count']}",
                    x["first_relevant_rank"] or "—", q["result_status"], q["chunk_quality"],
                    q["failure_category"] or q["failure_type"] or "—"])) + " |")
    lines += ["", "## Retrieval provenance", ""]
    for q in run["queries"]:
        lines += [f"### {q['query_id']} — {q['query_text']}", "", f"Expected: {', '.join(q['expected_documents']) or 'none available'}. Result: {q['result_status']}; failure: {q['failure_type'] or 'none'}.", ""]
        for h in q["hits"][:10]:
            excerpt = h["excerpt"].replace("\n", " ")[:180].rstrip()
            lines.append(f"- Rank {h['rank']}: `{h['filename']}` / `{h['heading']}` / chunk `{h['chunk_id']}` / {h['method']} / document={h['document_relevant']}, chunk={h['chunk_relevant']} — {excerpt}")
        if len(q["hits"]) > 10:
            lines.append(f"- {len(q['hits']) - 10} additional chunks are stored in SQLite.")
        lines.append("")
    lines += ["## Result Compression", "", "```json", json.dumps(run["compression"], ensure_ascii=False, indent=2), "```", "",
              "## Knowledge Candidates", ""]
    for c in run["candidates"]:
        lines.append(f"- `{c['candidate_id']}` **{c['type']} / REVIEW_REQUIRED**: {c['content']} Evidence: {', '.join(c['evidence_refs'])}.")
    lines += ["", "No accepted shared knowledge write, Google Drive sync, raw-source edit, vector index, or embedding operation was performed.", ""]
    return "\n".join(lines)
