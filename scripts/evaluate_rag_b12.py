"""Run the bounded B-12 real-data evaluation using the existing RAG engine."""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "webui"))

from backend.repositories.chat import ChatRepository
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner, discover
from backend.services.storage import storage
from features.chat_archive_rag.evaluation import build_run, markdown_report, save_run
from features.chat_archive_rag.service import KnowledgeService


def source_fingerprints(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*.md") if path.is_file()}


def main():
    config_path = PROJECT / "config/features/chat_archive_rag.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    root = Path(r"C:\Users\maruk\Documents\ai_doc").resolve()
    if (len(config["folders"]) != 1 or Path(config["folders"][0]["path"]).resolve() != root
            or config["folders"][0]["collection"] != "Default"):
        raise RuntimeError("B-12 requires the current single ai_doc source folder in Default collection")
    if not root.is_dir():
        raise RuntimeError("ai_doc is unavailable")
    before = source_fingerprints(root)
    if not 5 <= len(before) <= 20:
        raise RuntimeError("Expected 5–20 raw Markdown sources")
    database = DatabaseFactory(storage.root("shared_data") / "maru_workbench.db")
    MigrationRunner(database, discover(PROJECT, shared=True, database="shared")).require_current()
    service = KnowledgeService(database, config_path, ChatRepository(database.connect),
                               lambda *args: (_ for _ in ()).throw(RuntimeError("Bonsai must remain OFF for B-12")))
    context = SimpleNamespace(check=lambda: None, progress=lambda *_: None)
    index_summary = service.index(context, {})
    if index_summary["failed"]:
        raise RuntimeError("Index contains failed sources; inspect before evaluating")
    specifications = json.loads((PROJECT / "features/chat_archive_rag/b12_queries.json").read_text(encoding="utf-8"))
    run = build_run(service, root, specifications, index_summary)
    if source_fingerprints(root) != before:
        raise RuntimeError("Raw source changed during evaluation; no result saved")
    save_run(database, run)
    report = PROJECT / "RAG_EVALUATION_B12.md"
    report.write_text(markdown_report(run), encoding="utf-8")
    print(json.dumps({"run_id": run["run_id"], "status": run["status"],
                      "index": index_summary, "metrics": run["metrics"],
                      "vector_decision": run["vector_decision"],
                      "candidates": len(run["candidates"]), "raw_source_changes": 0,
                      "report": str(report)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
