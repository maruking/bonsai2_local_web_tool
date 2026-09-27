# Phase C Report — C-1 Step Tracker Core / C-1-2 Project Bootstrap

2026-09-27。判定: **C-1はVERIFY、C-1-2もVERIFY**。両Stepとも★maruの受理なしにDONEへは移さない。C-1-2はC-1本体と独立したSub Step。

| 項目 | 実測・実装結果 |
|---|---|
| Project Registry / Step Registry | 共有SQLite `development_projects` / `development_steps`、`project_id + step_id`主キー。C-1完了時点はProject 1件・Step 1件。C-1-2導入後はProject 1件・Step 2件（C-1、C-1-2）。 |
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

## C-1-2 — Project Bootstrap / Common Agent Rules / Git Remote

| 項目 | 実装・検証結果 |
|---|---|
| Step | [C-1-2.yaml](project_control/steps/C-1-2.yaml)をC-1と別に登録。C-1のVERIFYを維持し、C-1-2のみDOINGからVERIFYへ更新。 |
| Template | 共通正本は[AGENTS_COMMON.md](config/project_templates/AGENTS_COMMON.md)、[template.json](config/project_templates/template.json)の`common-ai-development` v1。 |
| Runtime配置 | Workbench rootの[AGENTS.md](AGENTS.md)は共通Templateをcopyした実ファイル。`ai_doc`は参照せず、symlinkも不使用。Project固有情報は[PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)。 |
| 3層と読込順 | 共通`AGENTS.md` → Project固有`PROJECT_CONTEXT.md` → Active Step YAML。必要なDocumentとShared Knowledgeはその後に限定して読む。 |
| Registry/YAML | `agents.template`、`template_version`、`installed_version`、`output_path`、hashを保存。Workbenchはv1/v1。実際のinstalled版数/hashはSQLiteが保持し、古いYAML Syncで巻き戻らない。 |
| 新規Project | UIでPreview→Apply。絶対rootにGit初期化、`AGENTS.md`、`PROJECT_CONTEXT.md`、`project_control/project.yaml`を作成。既存ファイル・ID・Git branch/remote衝突は拒否。外部ProjectのYAMLも手動Sync対象。 |
| Template更新 | バージョン更新後も自動上書き0。UIで現行内容・新版・backup予定をPreviewし、★maruのApplyでのみ更新。旧AGENTSを`.bak`へ保存、Project Contextは保持。v2模擬テストで確認。 |
| Git Remote | Workbench自身にremote URLは未設定。URLの推測・Hosted repository作成・fetch・pushは0。任意URLをPreview→Applyした時だけローカルGit config、Project YAML、Registryを更新する。add/set-urlは一時Projectでテスト。 |
| Migration / Backup | 加算的な`step_tracker/002.sql`を適用。適用前バックアップは`C:\Users\maruk\Models\Bonsai-demo\backups\migration-20260927-210946-0.db` (6,864,896 bytes)。 |
| Tests | Project Bootstrap 4件、既存Step Tracker 6件、Architecture 11件、Frontend architecture 4件、Frontend JS 6件、計31件成功。JS構文check、Python compileall成功。 |
| UI | Step Tracker実画面でC-1とC-1-2の双方がVERIFY、C-1-2のresult commit、Project Bootstrap、AGENTS v1/v1、Git Remote、Create Project欄を確認。AGENTS PreviewはNO_CHANGE、Context KEEP。 |
| DB | `PRAGMA integrity_check=ok`、FK違反0。C-1 status/result commitは不変。Workbench再起動後もBonsai OFF。 |
| Git / Snapshot | 開始commit `1a5eacc0eb791705318e540e1d513493426871d7`、実在するローカル実装commit `99fd5a0529764049024decb1e59ed7098b17d678`。[C-1-2.verify.yaml](project_control/snapshots/maru-local-ai-workbench/C-1-2.verify.yaml)へRuntime VERIFYとResult概要を出力。pushなし。 |

AGENTS/Common TemplateとC-1-2はBonsai/GPUを使わずに構築。ComfyUI、モデル、CUDA、Driver、VS Code、Godot、PATHは変更していない。Git remote URLは★maruの指定がないため保留し、Project作成とAgent運用はremote未設定でも機能する。
