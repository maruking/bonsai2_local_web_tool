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
from features.chat_archive_rag.evaluation import build_run, chunk_relevant, save_run
from features.chat_archive_rag.lexical import evidence_score, variants
from features.chat_archive_rag.service import KnowledgeService


class B12EvaluationTests(unittest.TestCase):
    def test_aliases_and_chunk_labels_are_deterministic(self):
        query = "画像から動画用のプロンプトを作る手順"
        self.assertEqual(variants(query), variants(query))
        self.assertIn("Image to Video Prompt", variants(query))
        self.assertIn("ユーザー指示により保留", variants("Workflow Analyzer 保留 理由"))
        self.assertFalse(chunk_relevant("H2", True, "Phase B-2", "Workflow Analyzer was held"))
        self.assertTrue(chunk_relevant("H2", True, "Phase B-9", "Backend Compare was partial"))
        self.assertFalse(chunk_relevant("H2", False, "Phase B-9", "Backend Compare was partial"))
        self.assertFalse(chunk_relevant("N4", True, "Image → Video Prompt / Architecture", "Motion Plan and Prompt modules"))
        self.assertTrue(chunk_relevant("N4", True, "Image → Video Prompt", "1. PNGを選ぶ。Generate Prompt · CPUを押す"))

    def test_precision_ranking_prefers_evidence_over_generic_mentions(self):
        matches = [(1, 0, "fts5_bm25")]
        def score(question, title, heading, text):
            return evidence_score(question, {"title": title, "heading": heading, "text": text}, [], matches)
        self.assertGreater(
            score("Characterの髪色を固定する仕組み", "Character Manager", "Character Manager / Profile", "HAIR属性のLOCKを保存する"),
            score("Characterの髪色を固定する仕組み", "Quality Gate", "Character Strict", "髪とLOCKを比較する"))
        self.assertGreater(
            score("Workbenchでモデルの所在を確認する方法", "Workbench", "Phase A-4 Model Registry", "R4/SB/GDのstorage pathを管理"),
            score("Workbenchでモデルの所在を確認する方法", "Prompt Dialect", "Dialect Registry", "Model Registry location IDを参照"))
        self.assertGreater(
            score("画像から動画用のプロンプトを作る手順", "Image → Video Prompt", "Image → Video Prompt", "1. PNGを選ぶ。Generate Promptを押す"),
            score("画像から動画用のプロンプトを作る手順", "Image → Video Prompt", "Image → Video Prompt / Preset structure", "Prompt templateのschema"))
        self.assertGreater(
            score("Workflow Analyzer 保留 理由", "Phase B report", "Phase B-3", "B-2はユーザー指示により保留"),
            score("Workflow Analyzer 保留 理由", "Phase B report", "Workflow Analyzer", "B-2は保留"))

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
                saved = con.execute("SELECT relevant,notes FROM rag_evaluation_results LIMIT 1").fetchone()
                self.assertEqual(bool(saved[0]), json.loads(saved[1])["chunk_relevant"])
                self.assertIn("document_relevant", json.loads(saved[1]))
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(run["metrics"]["query_count"], 10)
            self.assertEqual(run["metrics"]["source_coverage_fail_count"], 2)
            self.assertEqual(run["metrics"]["retrieval_fail_count"], 0)
            self.assertEqual(run["status"], "VERIFY")
            self.assertEqual(len(list(archive.glob("*.md"))), 10)


if __name__ == "__main__":
    unittest.main()
