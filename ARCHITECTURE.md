# MARU Local AI Workbench — Architecture

更新日: 2026-09-27。**Architecture Migration Stage 0〜6とPhase A/Bの各Featureを実装。B-2 Workflow Analyzerは保留・既存実装保持。B-12で実Markdown 10件のRAG検索を評価し、Vector導入は未実施。**

## 技術構成

| 層 | 現在の構成 |
|---|---|
| Frontend | HTML / CSS / vanilla JavaScript、native ES Modules、Registry Navigation、hash router。React/Vue/TypeScript/build工程なし |
| Backend | Python、標準http.server、Modular Monolith、Feature RegistryとFeature Router |
| 永続化 | SQLite共有Workbench DB（Prompt / Character / Chat / Jobs / Knowledge / Workflow / Model Registry）。旧chats.sqlite3は読取り専用保管 |
| 推論 | 既存llama.cpp/Bonsai。必要時Auto Load、既存Auto Unload |
| Runtime | 共通Runtime Lease / GPU Resource Manager / SQLite永続Job / bounded worker |
| 公開範囲 | 127.0.0.1のみ。bonsai_local.netはloopback port 80のAlias Bridge |

## 配置と責務

```text
webui/app.py                     既存launcher互換の5行の入口
webui/backend/bootstrap.py       組立てとserver起動/終了
webui/backend/core/              Config、Registry、Route契約、Core routes
webui/backend/transport/         HTTP policy / JSON / body上限 / Range / Alias
webui/backend/services/          Chat、既存Runtime、DB / Migration / Asset / Storage / Upload / Config / 静的ファイル
webui/backend/repositories/      Prompt / Character / Chat / Asset SQL（owner別）
webui/backend/adapters/          Windows process / GPU / metrics
webui/backend/compatibility/     LegacyService / 依存注入 / benchmark Monitor
features/<id>/feature.json       Feature metadata
features/<id>/backend.py         Feature Router → 公開Service/legacy facade
config/features.json            enabled上書き。変更後は再起動
webui/backend/public/           Prompt / Character / Workbench公開Service契約
features/<id>/migrations/        owner別SQL revision（中央Runnerのみが適用）
config/features/<id>.json        Feature-owned設定（features.jsonとは別）
config/storage/roots.json        storage root IDと既存配置adapter
webui/*.py                      既存業務Service。SQLと他Feature内部importを除去
webui/static/index.html         Shellのみ。Feature固有DOMを含めない
frontend/shell/                 Navigation / Router / Loader / Lifecycle
frontend/shared/                API / Runtime / Draft / Clipboard等
frontend/styles/                tokens / base / layout / components
features/<id>/frontend/         entry.js / service.js / view.html / style.css
```

`app.py`にはFeature API、HTTP Handler、SQL、Chat生成、Runtime処理を置かない。新しいFeature追加時に中央のifを増やさない。

## Feature Registry / 新規機能の追加

起動時に管理コード配下 `features/*/feature.json` を発見・検証する。ID/page route/API prefix重複、manifest version、entry実在/配置、section、enabled、必須依存、循環を検査。該当Featureと必須依存するFeatureだけをinvalidにし、独立FeatureとCoreは維持する。重複時は先着順で採用せず、衝突する全Featureを無効化する。

1. 新規Feature directoryへJSON manifestとPython backend entryを置く。
2. backend entryの `routes(context)` は `Route` の列を返す。handlerはbody/paramsを検証しServiceを呼ぶ。SQLや直接のfilesystem操作をRouterに置かない。
3. Feature内のServiceは `.service` 等の相対importで利用可能。Registryはentryを専用packageとして読み込む。sys.path追加不要。
4. Backendは再起動で登録。Frontendは同じmetadataからNavigationを生成し、選択Featureのtemplate/CSSとES Moduleを読み込む。

主要Feature: chat / workbench（Vision・WD14含む）/ image_tools / prompt_library / character_manager / video_prompt / media_downloader / workflow_library。その他、Search / Jobs / Runtime / Knowledgeも独立Feature。

`GET /api/features` は検証結果とmetadata、enabled/disabled/invalid、operationごとのruntime可用性を返す。`config/features.json` に例として `{"video_prompt": false}` を設定すると、そのFeatureのAPIは登録されず404になる。DB・Assetsは削除しない。Bonsai OFFはdisabledを意味しない。Analyzeのruntime_unavailableとCPU閲覧/編集のavailableを区別する。推論要求のAuto Loadは既存どおり。

Manifest fieldの一覧・契約・互換aliasは `ARCHITECTURE_MIGRATION_STAGE_0_2.md` を参照。`page_route` は `#` を付けたhash routeに対応する。例: `/video-prompt` → `#/video-prompt`。深いHTTP pathのfallbackは追加していない。

## Dependency / Compatibility

新規Feature → Core契約 / 注入Serviceのみ。bootstrap → 実装組立て。Transport → Route契約。Service → 自機能Repository / Runtime。Featureからappへの逆importは禁止。

`workbench.py` と `image_tools.py` はConfig/GPU/metrics/creationflags/Monitorを依存オブジェクトとして受け取る。`import app` とappのsys.modules別名登録は除去した。Runtime Managerはworkbench moduleをimportせず、projector設定をcallbackで受け取る。

Stage 4でCharacter→Prompt/Workbench、Video→Character/Prompt/Workbench、Prompt Assets→Prompt/Workbenchを公開Service契約へ変更。Feature間SQL・Repository直結は禁止。公開契約の内部にはowner自身のlegacy実装adapterが残る。Owner/Reason/Removal StageはStage 4報告を参照。

## HTTPと保存の互換性

既存API URL・action payload・responseを維持。Transportでloopback client / Host / Originを検査する。Frontendへの静的配信はShellとenabled Featureのfrontendディレクトリに限定し、Python/configを公開しない。Body上限、CSP、nosniff、Range 206/416、shutdown token、既存Start/Stop scriptを維持する。

Aliasは `backend/transport/alias.py`、起動はbootstrapに移動。`http://bonsai_local.net/` と `http://127.0.0.1:8765/` を実確認。hostsはユーザーが設定済みで、今回変更していない。

Prompt/Characterは `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`、会話も同じ共有DB。projectの `data/chats.sqlite3` は通常runtimeから使わない読取り専用アーカイブ。Character画像はshared data/characters、Prompt画像はshared data/prompt_assets。既存管理画像・元レコード・既存テーブルを維持。Stage 4では新規台帳のみ追加し、既存schemaを検査してbaseline登録。Chat統合はStage 6で明示適用済み。

## Phase A / A-2の業務機能

CharacterのProfile / Reference provenance / Coverage / LOCK / USER_DEFINED保護を維持。Vision提案の適用は既存の手動操作で、Coverageは登録slotの充足度であり画質・同一性スコアではない。

Image → Video Promptは画像観察→編集可能Motion Plan→JSON presetによる方言生成を維持。Analyzeのみ推論を使用し、Plan/比較/編集/保存はOFFでも動く。画像・観察結果・timeline・Character関係・preset snapshotは既存version付きLibraryへ保存する。

## 残りの段階

- Stage 4完了: Feature Repository、公開Service、Database Service、Migration、Asset台帳、Config ownership。
- Stage 5完了: 共通Runtime lease/Job Queue/worker/telemetry。
- Stage 6完了: Search Provider、Chat共有DB統合、Archive RAG、不要adapter削除と残存分類。

Stage 6移行後、Phase A-3でWorkflow Library、Phase A-4でModel Registryを追加。Phase Bには進んでいない。移行経緯は `architecture-plan.md`、Baselineは `MIGRATION_BASELINE.md`、Workflow運用は [WORKFLOW_LIBRARY.md](WORKFLOW_LIBRARY.md)。

## Stage 3 Frontend contract（2026-09-24）

詳細と試験結果は [ARCHITECTURE_MIGRATION_STAGE_3.md](ARCHITECTURE_MIGRATION_STAGE_3.md)。全7 Featureを移行済み。旧classic script、固定tab DOM、window.openMaruLibrary / maruStudio / maruUploadは除去。

- index.html: Shell、Navigation container、Feature root、共通Status、Notification/Dialog rootのみ。
- Feature公開API: `mount(context)`, `unmount()`, `canLeave()`, `saveDraft()`。新Featureはこの契約を守る。
- context: root、api、navigate(featureId, recordId)、notifications、runtime、drafts、featureMetadata、recordId、signal、scope。既存controllerはdefineFeatureで適合し、scopeのoperation/cleanup/delay/objectURLを使う。
- Featureはroot配下のみ操作。別FeatureへはNavigation serviceで移動。共通APIはJSON transport/abort/timeoutのみ。
- Draftはfeature ID＋record ID単位のメモリ。新規保存・会話作成・Studio uploadで実IDへ移管。ページreload後の復元は対象外。
- 共通statusはShellの再帰timer 1本、重複refreshを共有。Bonsai OFFでもCPU編集を許可。操作Badgeはoperation metadata、Image処理はbackend model.gpuを優先。
- disabledはNavigation非表示、直接hashはFeature Disabled。import失敗はFeature Failed to Loadで隔離。
- 静的配信はfrontend/およびenabled Featureのfrontend/内の.js/.css/.htmlのみ。Python・config・manifestを公開しない。

Frontend controllerには既存DOM生成ロジックを残し、機能を全面書き直していない。Backend legacy serviceの分割はStage 4以降であり、今回行っていない。

## Stage 4のデータ契約と操作

`Router → owner Service → owner Repository → DatabaseFactory`。DatabaseFactoryはforeign_keys=ON、busy_timeout=20000、sqlite3.Row、明示transactionとbackupを統一。Promptは版数確認・保存・履歴追加を単一transactionで実施。画像処理・推論・networkはtransaction外。

新規FeatureのSQLは `features/<id>/migrations/001.sql` 等へ置く。scopeは既定shared、別DBは `migrations/owner.json` のdatabaseで宣言（Chatは歴史的fixture用chatと現行sharedの両方を宣言）。中央Runnerは自動発見し、適用済checksum変更を拒否。起動は診断のみ。

```powershell
.venv/Scripts/python.exe -X utf8 scripts/migrate_data.py --plan
.venv/Scripts/python.exe -X utf8 scripts/migrate_data.py --apply
.venv/Scripts/python.exe -X utf8 scripts/register_assets.py --apply
.venv/Scripts/python.exe -X utf8 scripts/register_assets.py
```

適用前にWorkbenchを停止し計画を確認する。applyはログ保存→backup→transaction適用→FK/integrity検査。Asset登録も計画を保存し既存ファイルの現位置だけを登録する。削除・cleanupは行わない。

Asset公開情報はid/root_id/relative_path/hash/MIME/dimensions/created/source/role/kind/status。絶対path・connectionをDTOに含めない。原本を上書きせず、新しいPreview/Inference input等はderivedとして別IDで保持する。pending/ready/failedとintent journalを持ち、不整合検出はread-only。CharacterのORIGINAL/SYNTHETIC/SHEETはCharacter所有の分類であり技術的kindとは別。

設定はLibrary候補・Image Tools・Downloaderを `config/features/` へ移行済み。utilities.jsonを残して互換readし、新ファイルが優先する。settings.json（Core/Runtime/Chat）、workbench.json、Chat/Prompt/Video presetsは所有者を明示して既存配置を保持する。詳細・負債・検証・rollbackは `ARCHITECTURE_MIGRATION_STAGE_4.md`。


## Stage 5 Runtime / Jobs contract（2026-09-24）

Job Service / JobRepository / ToolAdapter / ResourceManagerを共通化。Featureがhandlerとresource descriptorを登録し、中央dispatcherはFeature固有分岐を持たない。CPU 2 / I/O 2 / GPU 1 / queue 64。CPU画像/ZIP/WD14は所有subprocess、Downloaderはstreaming I/O。設定所有者はconfig/services/jobs.json。

jobs/job_events/job_outputsとasset_storage_rootsを共有DBへ明示migrationで追加。JobとAsset ready参照を順序づけ、cancel_requestedとcancelledを区別。再起動でinterrupted、自動再実行なし。Runtime Lease・短いstate lock・別の推論lock、外部llama metrics、15分idleを維持。未知/外部GPU利用や不足は待機し、外部processを停止しない。

05 SYSTEMに独立Jobs/Runtime Feature、ShellにJob数リンク。Studio・Image Tools・Character/Video Analyze・DownloaderはJob投入後に画面移動でき、永続IDで復元する。Chatは同期UX＋内部Lease。旧同期APIは互換入口として維持。中央index.html変更なし。

WDDMのdesktop分類、GPU推定値、cooperative cancel等の実用上の制限と全試験・backup/rollbackは[Stage 5報告](ARCHITECTURE_MIGRATION_STAGE_5.md)を参照。


## Stage 6 Search / Knowledge contract（2026-09-24）

`SearchService → Feature登録Provider → owner Repository`。Query / filters / limit / offset / Result DTOを共有し、Provider別の順位を保持する。substringのscoreはnull、FTS5はbm25。異なるProviderの数値を加算しない。Global Searchは独立Featureで、中央Shellに固有DOMを追加しない。Prompt / Character / Chat一覧は既定50件、横断検索は25件・最大50件。

`features/chat_archive_rag/` がMarkdown読取り・chunking・Source repository・RAG service・frontendを所有。原本は読取りのみ。knowledge_sources / knowledge_chunks / knowledge_fts / knowledge_index_stateは共有DB。FTS5 unicode61と日本語部分一致fallback。Refresh/RebuildはI/O Job、Ask Archiveは共通GPU Jobと既存Runtime Lease。推論は127.0.0.1のBonsaiのみ。実行時config snapshot、Source単位transaction、取消checkpoint、回答時点の引用snapshotを保持する。

Chatは承認済み明示移行で29 chats / 56 messagesの全列・IDをコピーした。通常のRepository接続先は共有DBのみ。旧DBの変更・削除・二重書込みなし。Chat単独rollback手順はStage 6報告を参照。

詳細: [Stage 6実施報告](ARCHITECTURE_MIGRATION_STAGE_6.md)、[Archive運用説明](CHAT_ARCHIVE_RAG.md)。可用な文章embedding構成は見つからず、VectorProvider契約のみ。実際のMarkdown Archiveは検証時点で空。既存Chatと合成資料の試験結果を実Archive品質と混同しない。

## Phase A-3 Workflow Library（2026-09-24）

`features/workflow_library/` がComfyUI Workflow JSONの読取り、UI/API形式Parser、SQLite Repository、背景I/O Job、Search Provider、画面を所有。正本は `C:\Users\maruk\Documents\ComfyUI\user\default\workflows`。原本は読取り専用で、構造化結果と手動メタデータのみ共有DBの `workflows` / `workflow_models` / `workflow_nodes` / `workflow_scan_state` に保存する。Stage 4 Migration Runnerで `workflow_library/001` を適用する。

画面は03 LIBRARYに登録され、DBから先に表示してから必要時に差分scanする。SHA-256で変更検出し、消失ファイルはMISSING、壊れたJSONはファイル単位PARSE_ERRORとして保持。Unique hashによる移動・renameではIDを維持。未知Nodeは記録し、Model参照はファイル名・種別・出典Node・将来のRegistry ID欄を持つ。Prompt/Character IDの関連付けはWorkflow側の手動メタデータで準備し、既存レコードを変更しない。Global SearchへProvider登録し、中央Search Serviceに固有分岐を追加しない。Workflow JSONをRAGへ投入しない。バイナリ/Preview資産を作らないため既存Asset台帳は変更しない。詳細とrollbackは [WORKFLOW_LIBRARY.md](WORKFLOW_LIBRARY.md)。

## Phase A-4 Model Registry（2026-09-24）

`features/model_registry/` が既存Maintenance adapter、Repository、Storage availability、Model/Location identity、Workflow照合、Frontendを所有。`config/storage/model_registry.json` がR4/SB/GDのpathとtierを管理し、Storage Serviceで解決する。既存外部 `model_management` のBAT/PowerShellを正本Scannerとして再利用。Quickはmetadata scan、Fullは明示的なI/O JobでWorkflow参照・差分hash・既存Archive判定まで実行し、CSVを共有DBへ取込む。GD Streamingファイルをhash/downloadしない。OFFLINEで古いLocationをMISSINGへ変更しない。

`model_registry/001` はModel専用6テーブルを追加。Model identityとLocationを分け、hash未確認の仮Identityは同名だけで統合しない。ModelのmtimeとLast Usedは別項目。Workflow文中の参照日はWORKFLOW_REFERENCE/MEDIUMであり実行証拠ではない。Archiveは既存criteriaの診断のみで、ファイル操作ボタンは設けない。

汎用 `Application.public_services` にowner公開契約を登録。Workflow Libraryの公開serviceが参照を返し、Model側だけが照合表を書き込む。Workflow Detail→Model、Model Detail→WorkflowのnavigationとRequired Models表示を接続。Global Searchの `models` Providerは一般DTOに絶対パスを含めない。中央Search Service/Shell/app.pyにModel固有ifを追加しない。詳細な正本・CLI互換・制限・rollbackは [MODEL_REGISTRY.md](MODEL_REGISTRY.md)。

## Phase B-1 — Multi Caption

14番目のFeatureとして02 IMAGE / VIDEOへ追加。`features/multi_caption/`がEngine adapter / raw→normalized→final変換 / Session Repository / UIを所有する。共有AssetServiceにページ付きlist_assetsを追加。Navigation・Searchはmanifest/Provider登録のみ。

WD14は既存CPU workerをTool Adapterで利用。Visionを選んだJobだけ共通GPU lane / Bonsai Leaseを取得する。OFF時はVision選択不可。JoyCaptionとFlorence-2はNOT_CONFIGUREDで自動導入しない。追加schemaはmulti_caption_runs / multi_caption_engine_results。Prompt保存は公開Service経由で最新編集値・原本copy・参照画像・構造化snapshot・raw Asset参照を保持する。Character / Workflowは手動ID関連に留める。仕様・検証・rollbackは[MULTI_CAPTION.md](MULTI_CAPTION.md)。

## Phase B-2 — Workflow Analyzer

15番目のFeatureとして04 COMFYUIへ追加。Workflow Library Detailからrecord IDを渡して開く。構造解析はCPU、Explain / Askのみ共通Job / Bonsai Lease。中央Shell / app.py / Router / SearchのFeature固有分岐追加なし。

Workflow Library所有の公開analysis_source / current_hash / searchとstructure.py、Model Registry公開match_referencesを通して他Featureを利用。Analyzerは役割分類 / 潜在問題 / 一般Parameter guidance / context制限 / Repository / frontendを分離。原本読取りとhashは選択1件のみ。追加schemaはworkflow_analyses / workflow_analysis_explanations / workflow_parameter_notes。内部Subgraph展開は未対応、UNKNOWNとして保持する。詳細は[WORKFLOW_ANALYZER.md](WORKFLOW_ANALYZER.md)、22項目報告は[PHASE_B_REPORT.md](PHASE_B_REPORT.md)。

## Phase B-3 — Generation QA

16番目のFeatureを02 IMAGE / VIDEOへ追加。conditional VRAM、TechnicalはCPU Job、意味的Vision QAはGPU Job / Runtime Lease。Metrics / 専用Face worker / Vision observations / user overridesを分離し、総合品質Scoreを作らない。既存ComfyUI OpenCV Haar CPUを再利用し、Identity/OCR等の未設定backendは明示する。

Character / Promptは既存公開Service、Workflow / Modelはowner内の新規qa_public.pyによるcache snapshot契約を利用し、B-2既存コードは変更しない。世代ごとのcontextと原Issueを保持し、Accepted/Dismissed・Severity override・手動Decisionを別項目で保存。schemaはgeneration_qa_runs / generation_qa_observations。Search Providerは動的登録。原画像・Reference・Prompt・Workflow・Modelを書き換えず、自動修正やB-4 Quality Gateは追加しない。仕様は[GENERATION_QA.md](GENERATION_QA.md)、29項目報告は[PHASE_B_REPORT.md](PHASE_B_REPORT.md)。

## Phase B-4 — Negative / Quality Gate

17番目のFeatureとして02 IMAGE / VIDEOへ追加。B-3時点で未実装だったGateを独立したCPU同期Featureとして提供する。保存済みQA→公開契約→ルールEngine→Gate Repository→UI/Search。判定・Source Trust・用途preset・候補templateはversioned configで管理。Generation QAはread-only gate_public契約とOpen Quality Gate導線のみ追加し、解析ロジック・保存済みQAは変更しない。

Multi Caption既存dialectを公開契約で再利用。GateはQA/ルールsnapshotとhash/versionを保持し、CURRENT/STALE/SOURCE_UNAVAILABLEを判別する。DecisionはGate user > QA user > source-aware ruleの順で優先。追加tableはquality_gate_runs。原Prompt書込はせずCopy提案まで。任意Bonsai refinementは未実装で、画像再解析・VRAM使用・ComfyUI実行・Model/Workflow hash/scanは0。詳細・制限・復元手順は[QUALITY_GATE.md](QUALITY_GATE.md)。

## Phase B-5 — Character Manager Advanced

既存Character Manager内を拡張し、Feature数は17のまま。Overview / Profile / References / Coverage / Consistency / Dataset / QA Historyを維持・追加。owner内のadvanced service/repository、coverage、prompting、relationsとfrontend advanced moduleへ分離する。既存schemaは保持し、character_reference_details / character_preferencesを追加。Dataset用途選択とSynthetic opt-in、Sheet複数slot、親参照系譜、用途別Preferred、metadata Readinessを管理する。

Generation QA / Quality Gate / Multi Captionのowner公開契約で保存履歴・結果を取得。Model/Workflowは既存qa_public cache snapshot、Asset IDはAssetService.find_registeredのmetadata照合のみ。CharacterとQAの循環dependencyを作らず、利用時に公開serviceを解決する。全画像再解析・hash・ComfyUI実行は0。PromptはCPUの11 blocks、LOCK保護とVARIABLE入力、Profile/Reference/Method/Workflow/Model snapshot付き新規保存。Reference画像は再copyせずID関連を保持する。詳細・制限・rollbackは[CHARACTER_MANAGER.md](CHARACTER_MANAGER.md)。
# Phase B-6 — Clothing Analyzer (2026-09-26)

`features/clothing_analyzer`を独立追加。manifestで02 IMAGE / VIDEOとSearch Providerへ登録する。中央Shell/router/navigationへのFeature分岐は追加しない。schema・prompting・relations・repository・service・frontendを分離。CPUの衣装編集/State/Promptと、Job Service GPU lane / Bonsai Runtime Leaseを使う選択画像1枚のVision解析を分ける。

Analysisはclothing_analyses、Character-owned outfit snapshotはcharacter_clothing_states（Character Manager migration003）へ保存。Character/Multi Captionはowner公開clothing_public、QA/Gateは既存公開snapshot経由で参照する。適用済みmigrationは変更しない。再解析は候補のみ保存しUSER_DEFINEDを自動上書きしない。画像処理・segmentation・Mask生成は範囲外。

詳細・制約・rollbackは[CLOTHING_ANALYZER.md](CLOTHING_ANALYZER.md)。
# Phase B-7 — Composition / Crop (2026-09-26)

独立Feature `features/composition_crop`を追加。geometry / metrics / candidates / relations / repository / service / frontend previewに分離し、registryが02 IMAGE / VIDEO、API、Search Providerを登録する。中央index/app/router/navigation/searchのFeature分岐追加なし。

座標はEXIF適用済みPixelをCPUが決定。Generation QA公開composition_publicから既存metrics/顔worker、Clothing Analyzer公開snapshot、Character公開context、Prompt公開APIを再利用。composition_runsに候補と保存Planを保持する。Vision Reviewは既存GPU Job/Runtime Leaseで説明だけを補助する。

Image Toolsは公開crop_publicから保存Planを読み、Source AssetとCrop座標を確認画面へ渡す。明示実行時のみImage Tools所有apply_crop_plan CPU Jobが既存CPU Crop処理を再利用して派生Assetへ保存する。引き渡し時の画像複製・一括走査・自動Cropなし。詳細は[COMPOSITION_CROP.md](COMPOSITION_CROP.md)。

# Phase B-8 — Color Palette / Recolor (2026-09-26)

20番目のFeature `features/color_recolor`を02 IMAGE / VIDEOへ追加。CPU同期・Bonsai OFF対応。colors / extraction / recipes / relations / repository / service / frontendへ分離する。中央Shell/router/navigation/searchのFeature分岐追加なし。

Assetの選択画像だけをPillow/NumPyで縮小・Alpha除外・量子化し、RGB/HSV/Lab・CIE76差分を保存する。Clothing/Crop ownerのread-only color_public、Cropの公開preview、Character/QA/Gate/Multi Caption/Promptの既存公開Serviceを利用。保存済みcontextと測定値、ユーザーのTarget/Preserve指定を分離する。

追加schemaはcolor_analyses。Palette/Recipe/Region/relationsをJSONと楽観versionで管理し、Search Provider登録。既知SHAとsnapshot差分でSTALE判定し再hashなし。LOCKはserverで指示生成を抑止し、明示overrideのみ許容。画像変更・Mask生成・Job投入・Runtime Lease取得・ComfyUI実行なし。詳細は[COLOR_RECOLOR.md](COLOR_RECOLOR.md)。

# Phase B-9 — Advanced Background Remove (2026-09-26)

21番目のFeature `features/advanced_background_remove` を02 IMAGE / VIDEOへ追加。manifest登録、backend/service/repository、discovery、画素characteristics、recommendation、quality、relations、ES Module UIを分離。中央Shell/router/navigationへFeature固有分岐は追加しない。

Image Tools ownerの公開 `background_public` を通じて既存モデルregistryと `webui/background_worker.py` を再利用する。実行は共通Job ServiceのCPU lane。Asset Serviceにより透過PNG・alpha・edge zoomを親Source付きの新規派生Assetへ保存する。Character/Clothing/Crop/Color/QA/Gate/Promptは公開読取契約から保存済み情報を参照し、元レコードを更新しない。Image Toolsの既存導線からB-9へ遷移可能。

追加schemaは `background_remove_runs`。解析、backend状態、推奨、context、ROI、複数出力、reviewをJSONと楽観versionで保持し、Search Provider登録。既知SHA・関連snapshot・backend定義・Feature versionでSTALEを判定。新package/model、GPU Lease、Bonsai依存、一括batch、モデル再hashはない。詳細は[ADVANCED_BACKGROUND_REMOVE.md](ADVANCED_BACKGROUND_REMOVE.md)。

# Phase B-10 — Batch Metadata Export (2026-09-27)

22番目のFeature `features/metadata_export` を03 LIBRARYへ追加。Selection/PreviewとI/O Jobを分離し、共通Asset Service・各Feature ownerの読取り専用`export_public`契約から保存済みsnapshotだけを集める。Promptは既存公開Serviceを使用。各ownerのRepositoryへB-10から直接SQLしない。検索は共有Asset Serviceのbounded DB queryとFeature Search Providerを利用し、全ディレクトリ走査なし。

`metadata_exports`に選択・option・Job・状態・出力先・件数・警告を保存し、追加revision002で検索文字列を加える。専用`exports/metadata/<日付>-<ID>`だけへ新規ファイルを排他作成し、JSON/JSONL/TXT/CSVと常時snapshot/全体manifestを出す。Preview/Dry Runは読み取りだけ。学習用PresetではCharacter ReferenceのInclude LoRA・Synthetic opt-in・REJECTを公開契約で照合。Bonsai/Vision/GPU Lease、再解析、Model/Workflow scan・hash、原データ更新は0。仕様と復元は[METADATA_EXPORT.md](METADATA_EXPORT.md)。

# Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)

23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO timelineを保存する。Dialect Registryは画像5種をMulti Caption公開契約、動画4種をA-2既存Presetから構築する。画像/動画を混ぜず、CPUの決定論的変換・Negative/Avoid分離・LOCK conflict解決・編集後保存・複数Dialect比較を提供する。各Feature ownerの保存済みデータを公開契約から読むだけで、既存のPrompt/Character/Caption/QA等を更新しない。

追加schema `prompt_dialect_conversions` に元Intent・版・編集後のPrompt・関連を履歴保存。Prompt Libraryへは公開Serviceで新規recordを作り、`metadata.source_intent`を保持するためB-10の既存Prompt metadata Exportで参照可能。Bonsai/VRAM/再解析・model scan/hashなし。詳細は[PROMPT_DIALECTS.md](PROMPT_DIALECTS.md)。

# Phase B-12 — RAG Real Data Evaluation (2026-09-27)

[B-12最小契約](B12_KNOWLEDGE_CONTRACT.md)にStep Result、Execution Trace、Result Compression、Knowledge Candidateの保存形式を定義。Chat Archive RAG所有の追加migration `002.sql` は評価Run・Query・検索結果・Trace・圧縮・審査待ち候補を共有SQLiteへ保存し、既存RAGのSource/Chunk/FTS schemaを変更しない。`scripts/evaluate_rag_b12.py` は既存の増分Index、Search OnlyのFTS5/substring検索、Ask ArchiveのBonsai起動前の候補抽出をCPUで実行する。評価対象は`ai_doc`のMarkdown 10件だけで、Internal Chatは索引に残すが評価Filterから除外する。

Step Resultは`VERIFY`。14 Queryのうち正解資料が存在する12件について文書単位の推定Recall 17/22、推定Precision 17/33。自然文の取りこぼし2件、Historyの取りこぼし1件、Cross Project資料なし2件を記録。Vectorは今回追加せず、後日の検討候補とした。候補3件はすべて`REVIEW_REQUIRED`で、Accepted Shared Knowledgeへの書込みはない。根拠・制限は[評価報告](RAG_EVALUATION_B12.md)を参照。
# Phase C-1 — Step Tracker Core (2026-09-27)

24番目のFeature `features/step_tracker`を05 SYSTEMへ追加。Project/Step YAMLは`project_control/`に置き、Preview/承認後に共有SQLiteの`development_projects` / `development_steps`へImportする。YAMLは設計定義、SQLiteはStatus・日時・結果・Git実績の正本。定義差分のみ同期し、Runtime項目は保護する。Project selectorはFeature内state更新で切替え、`project_id + step_id`で隔離する。C-1の実装commitをResultへbackfillし、VERIFY snapshotを別ファイルへ出す。C-2以降のTrace/Compression/Knowledgeは未実装。詳細は[STEP_TRACKER.md](STEP_TRACKER.md)。
