# B-12 minimum knowledge contract

Version: 1 (2026-09-27). This is the minimum persisted contract for the B-12 RAG evaluation, not the complete future Step Tracker or Shared Knowledge design. The canonical raw source is `C:\Users\maruk\Documents\ai_doc`; it is not accepted knowledge.

## Step Result

The saved JSON has `step: {id, title, status}`, `objective`, `inputs`, `test_plan`, `execution_summary`, `result`, `metrics`, `limitations`, `decisions`, `knowledge_candidates`, `outputs`, and `next_step`. `step.id` is `B-12` and its title is `RAG Real Data Evaluation`. The status vocabulary is `TODO`, `DOING`, `VERIFY`, `DONE`, `HOLD`. B-12 uses `DONE` only after all required checks succeed; otherwise it uses `VERIFY` and records the limitation. The contract is versioned and stored as JSON, so a later Step Tracker can map these fields without rewriting the original result. Code/system tests and future game behavior tests remain separate categories.

## Execution Trace

Each record has `trace_id`, `run_id`, `step_id`, `started_at`, `completed_at`, `actor`, `action`, `inputs`, `operations`, `retrieved_sources`, `decisions`, `outputs`, `errors`, `status`. Actors are `MARU`, `CHAPPY`, `CODEX`, `BONSAI`, `SYSTEM`, with future values allowed. B-12 records major actions: run start, index, query execution, relevance judgment, metrics, vector decision, compression, candidate creation, report generation. It does not log every shell command. Source references are recorded by stable source/chunk IDs and filenames; raw source bytes are not copied into the trace.

## Result Compression

The stored compression has `summary`, `facts`, `decisions`, `limitations`, `failed_cases`, `reusable_lessons`, and `source_refs`. It is a deterministic, short derivative of the full Step Result and individual query records. The complete records remain intact. Compression is not an LLM pipeline or a truth promotion step.

## Knowledge Candidate

Each candidate has `candidate_id`, `type`, `content`, `status`, `source_project`, `source_step`, `source_run`, `source_queries`, `source_documents`, `evidence_refs`, `scope`, `created_at`. Types are `LESSON`, `DECISION`, `CONSTRAINT`, `PATTERN`, `KNOWN_LIMITATION`. B-12 creates only `REVIEW_REQUIRED` candidates. Candidate creation never writes accepted shared knowledge or syncs Google Drive. A candidate is a review proposal derived from evaluation evidence, not an established fact.

Flow: Raw Source → Search → Evaluation Result → Result Compression → Knowledge Candidate (`REVIEW_REQUIRED`). The B-12 implementation ends there. No vector index, embedding model, automatic acceptance, Context Builder, or Step Tracker UI is part of this contract.
