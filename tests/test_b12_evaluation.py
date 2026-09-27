import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from data_fixture import migrate, PROJECT
import sys
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "webui"))

from backend.repositories.chat import ChatRepository
from backend.services.database import DatabaseFactory
from features.chat_archive_rag.evaluation import build_run, save_run
from features.chat_archive_rag.service import KnowledgeService


class B12EvaluationTests(unittest.TestCase):
    def test_real_search_results_are_saved_without_promoting_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            archive.mkdir()
            for index in range(10):
                (archive / f"doc{index}.md").write_text(f"# Source {index}\n\nDistinct evidence {index}", encoding="utf-8")
            database = DatabaseFactory(root / "shared.db")
            migrate(database.path)
            config = json.loads((PROJECT / "config/features/chat_archive_rag.json").read_text(encoding="utf-8"))
            config.update(folders=[{"id": "fixture", "path": str(archive), "collection": "Default"}], include_internal_chat=False)
            config_path = root / "config.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            service = KnowledgeService(database, config_path, ChatRepository(database.connect), lambda *_: self.fail("Bonsai used"))
            index = service.index(SimpleNamespace(check=lambda: None, progress=lambda *_: None), {})
            specs = [{"id": f"Q{i}", "type": "EXACT", "query": f"Distinct evidence {i}", "expected_documents": [f"doc{i}.md"]} for i in range(1, 8)]
            specs.append({"id": "N0", "type": "NATURAL_LANGUAGE", "query": "What is distinct evidence 0?", "expected_documents": ["doc0.md"]})
            specs += [{"id": "C1", "type": "CROSS_PROJECT", "query": "unknown-codex-project", "expected_documents": []},
                      {"id": "C2", "type": "CROSS_PROJECT", "query": "unknown-chappy-project", "expected_documents": []}]
            run = build_run(service, archive, specs, index)
            save_run(database, run)
            with database.connect() as con:
                self.assertEqual(con.execute("SELECT count(*) FROM rag_evaluation_queries").fetchone()[0], 10)
                self.assertGreater(con.execute("SELECT count(*) FROM rag_evaluation_results").fetchone()[0], 0)
                self.assertEqual(con.execute("SELECT count(*) FROM rag_result_compressions").fetchone()[0], 1)
                self.assertGreater(con.execute("SELECT count(*) FROM rag_execution_traces").fetchone()[0], 10)
                self.assertEqual({r[0] for r in con.execute("SELECT status FROM rag_knowledge_candidates")}, {"REVIEW_REQUIRED"})
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(run["metrics"]["query_count"], 10)
            self.assertEqual(run["status"], "VERIFY")
            self.assertEqual(len(list(archive.glob("*.md"))), 10)


if __name__ == "__main__":
    unittest.main()
