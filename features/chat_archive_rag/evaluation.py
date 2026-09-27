"""B-12 document-level evaluation of the existing FTS5/substring RAG search."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import uuid

from backend.services.search import Query


STEP_ID = "B-12"
TITLE = "RAG Real Data Evaluation"
QUERY_TYPES = {"EXACT", "PARTIAL", "NATURAL_LANGUAGE", "HISTORICAL", "CROSS_PROJECT"}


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
        if spec["type"] == "NATURAL_LANGUAGE":
            citations = service.retrieve(SimpleNamespace(check=lambda: None), {"query": spec["query"], "filters": filters})["sources"]
            raw_hits = [dict(rank=rank, source_id=c["source_id"], chunk_id=c["chunk_id"],
                             filename=c["filename"], heading=c["heading"], excerpt=c["text"][:600],
                             method="ask_retrieval_" + c["method"])
                        for rank, c in enumerate(citations, 1)]
        else:
            response = service.repository.search(Query(spec["query"], filters, 50, 0))
            raw_hits = [dict(rank=rank, source_id=item["metadata"]["source_id"], chunk_id=item["record_id"],
                             filename=item["metadata"]["filename"], heading=item["metadata"]["heading"],
                             excerpt=item["snippet"], method=item["score_type"])
                        for rank, item in enumerate(response["items"], 1)]
        hits = []
        for hit in raw_hits:
            if hit["filename"] not in available:
                continue
            hits.append(dict(hit, relevant=hit["filename"] in expected,
                             notes="Document-level ground truth; chunk relevance not independently annotated"))
        documents = list(dict.fromkeys(h["filename"] for h in hits))
        found = expected.intersection(documents)
        irrelevant = set(documents) - expected
        missed = expected - set(documents)
        metrics = dict(expected_count=len(expected), retrieved_count=len(documents),
                       relevant_count=len(found), irrelevant_count=len(irrelevant),
                       missed_count=len(missed),
                       recall_estimate=round(len(found) / len(expected), 4) if expected else None,
                       precision_estimate=round(len(found) / len(documents), 4) if documents and expected else (0.0 if expected else None))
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
        outcome.append(dict(query_id=spec["id"], query_text=spec["query"], query_type=spec["type"],
                            expected_documents=sorted(expected), retrieved_documents=documents,
                            hits=hits, metrics=metrics, result_status=result_status,
                            failure_type=failure, notes=spec.get("notes", "")))
    return outcome


def summarize(queries):
    scored = [q for q in queries if q["expected_documents"]]
    expected = sum(q["metrics"]["expected_count"] for q in scored)
    retrieved = sum(q["metrics"]["retrieved_count"] for q in scored)
    relevant = sum(q["metrics"]["relevant_count"] for q in scored)
    counts = defaultdict(lambda: defaultdict(int))
    for query in queries:
        counts[query["query_type"]][query["result_status"]] += 1
    return dict(query_count=len(queries), scored_query_count=len(scored),
                expected_count=expected, retrieved_count=retrieved, relevant_count=relevant,
                irrelevant_count=retrieved - relevant, missed_count=expected - relevant,
                recall_estimate=round(relevant / expected, 4) if expected else None,
                precision_estimate=round(relevant / retrieved, 4) if retrieved else 0.0,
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
    return "VECTOR_NOT_NEEDED" if all(q["result_status"] == "GOOD" for q in natural) else "INSUFFICIENT_EVIDENCE"


def compress(queries, metrics, decision):
    failed = [q["query_id"] for q in queries if q["result_status"] != "GOOD"]
    referenced = sorted({h["filename"] for q in queries for h in q["hits"] if h["relevant"]})
    return dict(summary=f"{metrics['query_count']} queries, document recall {metrics['recall_estimate']}, precision {metrics['precision_estimate']}",
                facts=[f"Dataset: {len({d for q in queries for d in q['expected_documents']})} expected document names across scored queries",
                       f"Failed queries: {metrics['failed_query_count']}; weak queries: {metrics['weak_query_count']}"],
                decisions=[decision], limitations=["Document-level relevance labels; individual chunks are not independently judged",
                                                "Only the current 10-file ai_doc dataset was evaluated; cross-project source coverage is absent"],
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
        traces.append(trace(run_id, "query_execution", inputs={"query_id": query["query_id"], "query": query["query_text"]},
                            operations=["fts5_or_substring"], retrieved_sources=[h["chunk_id"] for h in query["hits"]],
                            outputs={"result_count": len(query["hits"])}))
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
    status = "VERIFY" if any(q["result_status"] == "FAIL" for q in queries) else "DONE"
    dataset_root = Path(dataset_root).resolve()
    source_hashes = {str(p.relative_to(dataset_root)): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in dataset_root.rglob("*.md") if p.is_file()}
    step_result = dict(step={"id": STEP_ID, "title": TITLE, "status": status},
                       objective="Evaluate existing Bonsai RAG retrieval against selected real Markdown sources",
                       inputs={"dataset": str(dataset_root), "source_sha256": source_hashes,
                               "query_set": "features/chat_archive_rag/b12_queries.json", "query_specifications": specifications,
                               "retrieval_engine": "FTS5 + substring"},
                       test_plan={"query_count": len(specifications), "types": sorted(QUERY_TYPES), "ground_truth": "manually curated source documents"},
                       execution_summary={"index": index_summary, "scored_queries": metrics["scored_query_count"]},
                       result={"queries": [{k: v for k, v in q.items() if k != "hits"} for q in queries]},
                       metrics=metrics,
                       limitations=compression["limitations"], decisions={"vector": decision},
                       knowledge_candidates=[c["candidate_id"] for c in knowledge],
                       outputs={"database_tables": ["rag_evaluation_runs", "rag_evaluation_queries", "rag_evaluation_results", "rag_execution_traces", "rag_result_compressions", "rag_knowledge_candidates"],
                                "report": "RAG_EVALUATION_B12.md"},
                       next_step="Review failed queries and knowledge candidates; expand sources only with an approved curation step")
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


def markdown_report(run):
    m = run["metrics"]
    lines = ["# RAG Real Data Evaluation — B-12", "", f"Run ID: `{run['run_id']}`",
             f"Step status: **{run['status']}**", f"Dataset: `{run['dataset_root']}`",
             f"Documents: {len(run['step_result']['inputs']['source_sha256'])}; queries: {m['query_count']} ({m['scored_query_count']} with available ground truth).", "",
             "## Outcome", "",
             f"Document-level micro recall: **{m['recall_estimate']}** ({m['relevant_count']}/{m['expected_count']}).",
             f"Document-level micro precision: **{m['precision_estimate']}** ({m['relevant_count']}/{m['retrieved_count']}).",
             f"Vector decision: **{run['vector_decision']}**. No vector or embedding was installed.", "",
             "FTS5 + substring is useful for exact identifiers and partial feature terms in this dataset, but the evaluated natural-language and historical questions still miss evidence. Improve lexical query normalization and source coverage before a separate vector experiment.", "",
             "Cross-project queries have no available source in the initial dataset and are excluded from recall/precision denominators.",
             "Relevance is judged at the expected-document level. A hit in an expected file is relevant even if its individual chunk has not been manually annotated; scores are estimates.", "",
             "## Dataset", "", ", ".join(sorted(run["step_result"]["inputs"]["source_sha256"])), "",
             "## Index", "", "```json", json.dumps(run["index_summary"], ensure_ascii=False, indent=2), "```", "",
             "## Query results", "",
             "| ID | Type | Query | Expected | Retrieved (rank order) | Relevant / Irrelevant / Missed | Result | Failure |",
             "|---|---|---|---|---|---|---|---|"]
    for q in run["queries"]:
        clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        x = q["metrics"]
        lines.append("| " + " | ".join(map(clean, [q["query_id"], q["query_type"], q["query_text"],
                    ", ".join(q["expected_documents"]) or "none in dataset",
                    ", ".join(q["retrieved_documents"]) or "none",
                    f"{x['relevant_count']} / {x['irrelevant_count']} / {x['missed_count']}",
                    q["result_status"], q["failure_type"] or "—"])) + " |")
    lines += ["", "## Retrieval provenance", ""]
    for q in run["queries"]:
        lines += [f"### {q['query_id']} — {q['query_text']}", "", f"Expected: {', '.join(q['expected_documents']) or 'none available'}. Result: {q['result_status']}; failure: {q['failure_type'] or 'none'}.", ""]
        for h in q["hits"][:10]:
            excerpt = h["excerpt"].replace("\n", " ")[:180].rstrip()
            lines.append(f"- Rank {h['rank']}: `{h['filename']}` / `{h['heading']}` / chunk `{h['chunk_id']}` / {h['method']} / {'relevant' if h['relevant'] else 'irrelevant'} — {excerpt}")
        if len(q["hits"]) > 10:
            lines.append(f"- {len(q['hits']) - 10} additional chunks are stored in SQLite.")
        lines.append("")
    lines += ["## Result Compression", "", "```json", json.dumps(run["compression"], ensure_ascii=False, indent=2), "```", "",
              "## Knowledge Candidates", ""]
    for c in run["candidates"]:
        lines.append(f"- `{c['candidate_id']}` **{c['type']} / REVIEW_REQUIRED**: {c['content']} Evidence: {', '.join(c['evidence_refs'])}.")
    lines += ["", "No accepted shared knowledge write, Google Drive sync, raw-source edit, vector index, or embedding operation was performed.", ""]
    return "\n".join(lines)
