# Step Tracker — Phase C-1

Step Trackerは複数ProjectのStep設計と実行状態を管理する。`features/step_tracker`は既存のFeature Registryに登録するCPU専用Featureで、BonsaiやGPUを使用しない。

## DefinitionとRuntimeの境界

`project_control/project.yaml`と`project_control/steps/*.yaml`は持ち運び可能な設計定義。Project YAMLにはID、名前、説明、root、Git branch、actor、status policy、将来のknowledge設定を記す。Step YAMLにはProject/Step ID、title、objective、actor、inputs、outputs、completion criteria、Git開始情報、next stepを記す。C-1の正式な定義は[project.yaml](project_control/project.yaml)と[C-1.yaml](project_control/steps/C-1.yaml)。

共有SQLiteの`development_projects`と`development_steps`は実行状態の正本。`project_id + step_id`を主キーとするため、別Projectの同名Stepは独立する。YAMLから変更できるのは名前・本文・actor・入力・出力・完了条件・next step等の定義項目。既存行の`status`、開始/検証/完了日時、`start_commit`、`result_commit`、`result_json`はYAML同期で書き換えない。定義のSHA-256は小さなYAMLの宣言部分だけを対象にし、変更時に`definition_version`を増やす。モデルや元資料のhashは行わない。

Actor IDは`MARU`（★maru）、`CHAPPY_LOCAL`（Local Chappy）、`CHAPPY_WEB`（Web Chappy）、`CODEX`、`COPILOT`、`BONSAI`、`SYSTEM`。C-1のOwnerはMARU、PlannerはCHAPPY_LOCAL、ImplementerはCODEX。BONSAIは将来の処理担当の定義だけを保持する。

## 状態と受理

`TODO`は未開始、`DOING`は実行中、`VERIFY`は実装・テスト済みでOwner受理待ち、`DONE`はOwner受理後、`HOLD`は意図的停止。CodexがC-1を終えた時点は`VERIFY`。`DOING → VERIFY`にはStep Result JSONと実在するローカルcommit IDを登録する。`DONE`は通常のstatus操作では付けられない。★maruが次Step開始を指示した際、`accept_next`が同一Project内で前Stepの`VERIFY → DONE`と次Stepの`TODO → DOING`を1トランザクションで行う。UIにも明示確認を設ける。次Stepの指示がない限りC-1はVERIFYのまま。

## Import / Sync / Conflict

Workbenchの「Step Tracker」画面にはProject selector、status filter、Step一覧、Current Step詳細がある。Project切替は画面内のstate更新で行い、URL hashの`project` queryに選択を保持する。ページ全体を再読込しない。

ProjectまたはStepのYAMLファイルを選び、**Preview → Apply**で登録する。アップロードした定義のコピーは`project_control/imports/<project-id>/`に保存する。新規Projectの初期化はC-1-2のProject Bootstrapフォームを使う。**Sync YAML Preview**はWorkbench内の`project_control/project.yaml`、`steps/`、`imports/`に加え、登録済みProject rootの`project_control/`を最大200件確認する。承認チェックを付けて**Apply Selected Definitions**を押すまでDBに反映しない。OS watcherは使用しない。

Previewには`ADD`、`UPDATE`、`NO_CHANGE`、`CONFLICT`、定義差分の「YAML / Current DB / Applied」、Status差異を表示する。差分時でもDBのRuntime Statusを維持する。たとえばYAMLがTODOでDBがVERIFYなら、`Definition status differs from runtime status`を表示し、SQLiteのVERIFYを維持する。未登録Project、定義元path衝突、不正YAML、重複key、新規StepのVERIFY/DONEはCONFLICT。Preview fingerprintが古くなった場合は適用を拒否して再Previewを求める。YAMLは最大256KB、アップロードと同期はloopback API限定。

## Git・Result・Snapshot

`start_commit`はStep開始時のHEAD、`result_commit`は実装を記録した実際のローカルcommit。Resultは[B-12最小契約](B12_KNOWLEDGE_CONTRACT.md)と同じ`step/objective/inputs/test_plan/execution_summary/result/metrics/limitations/decisions/knowledge_candidates/outputs/next_step`のJSONを`result_json`に保存できる。C-1ではExecution Trace、圧縮、Knowledge Candidate審査、Shared Knowledgeは実装しない。

**Export Current Step Snapshot**はDBから`project_control/snapshots/<project-id>/<step-id>.<status>.yaml`を出力し、定義、Runtime Status、Git commits、Result概要、日時を含める。元のStep YAMLはRuntime更新時に書き換えない。

## Bootstrap・運用

C-1の実装前に`project.yaml`と`C-1.yaml`を作成した。実装後に新テーブルへ2件をImportし、開始commit `f4408a149e615da064156780a15f93eb1893e9ed`、実装commit、Result、VERIFYをbackfillする。DB移行は`scripts/migrate_data.py --plan`で確認し、`--apply`が自動バックアップを作成してから加算的に適用する。バックアップと移行planは既存storage設定に従う。専用venvに追加した`PyYAML==6.0.3`は安全なYAML読込/出力に必要な小型依存で、ComfyUIやシステムPythonには入れない。

C-2はStepとの関連を持つExecution Trace、C-3はResult Compression、C-4はKnowledge Candidate Review、C-5はShared Knowledgeをこの基盤へ追加できる。C-1からこれらの書込みは行わない。

## C-1-2 Project Bootstrap

Workbench画面の**Project Bootstrap**は、Project ID、絶対root path、Git branch、actor、Architecture、Runtime、固有notes、任意のGit remoteをPreviewした後でApplyする。新規Projectではrootに実ファイルの`AGENTS.md`と`PROJECT_CONTEXT.md`を生成し、`project_control/project.yaml`を作成する。Gitはrootで`init`し、remote URLが指定された場合だけローカル設定に追加する。fetch/pushは行わない。既存Git repositoryのrootを使う場合はbranchとremoteの整合性を検査する。既存ファイルやProject IDが衝突すればApplyしない。

共通ルールの正本は[AGENTS_COMMON.md](config/project_templates/AGENTS_COMMON.md)、IDと版数は[template.json](config/project_templates/template.json)にある。新規Projectのroot `AGENTS.md`はこの内容をcopyして生成する。symlinkは作らない。Project固有のArchitecture/Runtime/notesはroot `PROJECT_CONTEXT.md`へ書く。Agentの標準読込順は`AGENTS.md` → `PROJECT_CONTEXT.md` → Active Step YAML → 必要Document → 必要時のみShared Knowledge。

Project YAMLとRegistryは`agents.template`、`template_version`、`installed_version`、`output_path`を保持する。実際の導入版数とhashはSQLiteで保護し、古いYAML同期で戻さない。Template更新後も既存rootを自動更新しない。画面の**Preview AGENTS Install / Update**で現在内容・新版・backup予定を確認し、★maruが**Apply**した時だけrootのファイルを書き換える。変更済みAGENTSは先に`.bak`へ保存し、`PROJECT_CONTEXT.md`は保持する。

Git remoteはURLなしでもProjectを作成できる。既存Projectでは**Preview Git Remote**で現在/提案URLを確認し、Applyした場合だけローカルGit configとProject YAML/Registryを変更する。Hosted repository作成、接続確認、fetch、pushはこの機能に含まない。Workbench自身のremoteは Project YAML の repository 欄を参照。

C-1とC-1-2の検証時点の状態・結果コミットは、それぞれ [C-1スナップショット](project_control/snapshots/maru-local-ai-workbench/C-1.verify.yaml) と [C-1-2スナップショット](project_control/snapshots/maru-local-ai-workbench/C-1-2.verify.yaml) に残しています。現在の状態はStep Trackerの共有SQLiteを確認してください。
