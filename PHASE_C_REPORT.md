# Phase C-1 Report — Step Tracker Core

2026-09-27。判定: **成功 / C-1はVERIFY**。★maruの受理とC-2開始指示までDONEにはしない。

| 項目 | 実測・実装結果 |
|---|---|
| Project Registry / Step Registry | 共有SQLite `development_projects` / `development_steps`、`project_id + step_id`主キー。登録はProject 1件、Step 1件。現在Projectは`maru-local-ai-workbench`、Step一覧はC-1 1件。 |
| Project YAML | [project_control/project.yaml](project_control/project.yaml)。現在のrootとGit branchを記録。 |
| Step YAML | [project_control/steps/C-1.yaml](project_control/steps/C-1.yaml)。Bootstrap前に作成。実行状態に合わせて上書きしない。 |
| YAML Sync | `project_control/project.yaml`、`steps/`、`imports/`を手動Previewし、選択後にApply。OS watcherなし。 |
| ADD / UPDATE / NO_CHANGE / CONFLICT | テストで新規追加、宣言変更、同一定義、未登録Project/重複ID/path衝突を確認。UPDATE PreviewはYAML値・DB値・適用値を表示。 |
| Runtime Status保護 | SQLiteが正本。YAML DOINGとSQLite VERIFYの差異を実画面で表示し、VERIFYを保持。`started_at`、`verified_at`、`completed_at`、`result_commit`、Resultも同期対象外。 |
| Project Selector | 実画面でMARUと一時Projectを再読込なしで切替え、URL hashに選択を保持。テスト用Projectは削除済み。 |
| Multi Project隔離 | 同じC-1を2 Projectに登録するテストで、一覧と状態変更の隔離を確認。 |
| Actor | MARU、CHAPPY_LOCAL、CHAPPY_WEB、CODEX、COPILOT、BONSAI、SYSTEM。C-1はOwner MARU、Planner CHAPPY_LOCAL、Implementer CODEX、将来BONSAI。 |
| Git start_commit | `f4408a149e615da064156780a15f93eb1893e9ed` |
| Git result_commit | 実在するローカル実装commit `226769d0c587276e86ccfeb6053379859bc76a71`。Gitで存在確認後backfill。 |
| Result storage | B-12最小契約のStep Result JSONを`result_json`へ保存。Status VERIFY、Objective、Inputs、Test Plan、Summary、Metrics、Limitations、Decisions、Outputs、Next Stepを記録。 |
| Snapshot export | [C-1.verify.yaml](project_control/snapshots/maru-local-ai-workbench/C-1.verify.yaml)。定義、Runtime Status、Git、Result概要、日時を別ファイルに保存。 |
| Bootstrap / Backfill | `scripts/bootstrap_c1.py --import-definitions`でProject/C-1を登録後、`--verify <実装commit>`でResultとVERIFYを保存。 |
| Status policy | TODO→DOING→VERIFY。DONEはOwner受理に続く次Step開始時に、前VERIFY→DONE / 次TODO→DOINGを1トランザクションで実施。C-1はまだVERIFY。 |
| Migration | 加算的な`step_tracker/001.sql`を適用。既存schema変更なし。 |
| Backup | 適用前SQLiteバックアップ: `C:\Users\maruk\Models\Bonsai-demo\backups\migration-20260927-204602-0.db` (6,467,584 bytes)。 |
| DB preservation | 適用前の既存table 60件は全て残存、行数減少table 0。移行後`PRAGMA integrity_check=ok`、FK違反0。既存Utilityのlive回帰実行でAsset/Job系テスト行が増加したが、元レコードの削除はない。 |
| Tests | C-1 6、Architecture 11、Frontend 4、B-12 3、Prompt Dialect 13、Data Services 17、計54件成功。JS構文check成功。 |
| Manual UI | Project dropdown、MARU選択、C-1表示、VERIFY、Objective、Actors、開始/結果commit、定義path、Result、YAML/SQLite Status差異を実画面で確認。 |
| Bonsai / Vector / Shared Knowledge / GDrive | Bonsai呼出0、Vector/Embedding 0、Shared Knowledge書込0、Google Drive同期0。BonsaiはOFFのまま。 |
| C-2 readiness | Project/Step ID、actor、Result、Git provenanceが利用可能。C-2 Trace保存・UIは未実装。 |
| Git | 実装commitは上記hash。ローカルcommitのみ、pushなし。 |

既存の画像Utility live回帰は1回完走したが、再実行では既存Image Tools Jobの`info.tmp → info.json`置換にWindows `WinError 5`が発生した。この経路はC-1の変更対象外であり、C-1の54件のテストとDB整合性には影響しない。テストが作成したAsset/Job行は既存DBに残る。`test_workbench.py`のlive実行はVision段階の前に中断し、Bonsai起動は発生していない。

C-2以降のExecution Trace、Compression、Knowledge Candidate Review、Shared Knowledge、およびGoogle Drive同期は今回実装していない。`PyYAML==6.0.3`をWorkbench専用venvへ追加した理由は、重複key検出付きの安全なYAML読込とSnapshot出力を行うため。ComfyUI、システムPython、Driver、PATHは変更していない。
