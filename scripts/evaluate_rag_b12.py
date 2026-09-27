"""Run the bounded B-12 real-data evaluation using the existing RAG engine."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from datetime import datetime
from types import SimpleNamespace

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "webui"))

from backend.repositories.chat import ChatRepository
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner, discover
from backend.services.storage import storage
from features.chat_archive_rag.evaluation import build_run, compare_run, comparison_markdown, markdown_report, save_run
from features.chat_archive_rag.service import KnowledgeService


def source_fingerprints(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*.md") if path.is_file()}


def main():
    baseline_run_id = "2a3657ac1dd74e2497ea19bb7c9dea65"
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
    backup = PROJECT.parents[1] / "backups" / ("b12-improvement-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".db")
    backup.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database.path) as source, sqlite3.connect(backup) as destination:
        source.backup(destination)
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
    comparison = compare_run(database, service.repository, baseline_run_id, run)
    report_text = markdown_report(run) + "\n" + comparison_markdown(comparison) + "\nBackup before this run: `" + str(backup) + "`.\n"
    results = PROJECT / "results"
    results.mkdir(exist_ok=True)
    old_report = PROJECT / "RAG_EVALUATION_B12.md"
    if old_report.is_file():
        preserved = results / ("b12_baseline_" + baseline_run_id + ".md")
        if not preserved.exists():
            shutil.copy2(old_report, preserved)
    save_run(database, run)
    report = PROJECT / "RAG_EVALUATION_B12.md"
    report.write_text(report_text, encoding="utf-8")
    comparison_path = results / ("b12_improvement_" + run["run_id"] + ".json")
    comparison_path.write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"run_id": run["run_id"], "status": run["status"],
                      "index": index_summary, "metrics": run["metrics"],
                      "vector_decision": run["vector_decision"],
                      "candidates": len(run["candidates"]), "raw_source_changes": 0,
                      "report": str(report), "comparison": str(comparison_path),
                      "backup": str(backup)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
