# Phase A report — 2026-09-23

## Phase B-1 — Multi Caption（2026-09-25）

実装と最小検証を完了。実機Vision試験のみGPU保護により未実施のため、総合判定は部分成功。Phase B-2には進んでいない。使い方と詳細は[MULTI_CAPTION.md](MULTI_CAPTION.md)。

| # | 項目 | 結果 |
|---|---|---|
|1|全体|部分成功。機能実装済み、Vision実機比較は未検証|
|2|利用可能Engine|WD14。Bonsai VisionはBonsai起動と既存GPU保護条件に依存|
|3|未設定Engine|JoyCaption / Florence-2。追加downloadなし|
|4|WD14|既存ONNX / CPUで実画像2.6秒、全スコアと閾値通過タグ保存|
|5|JoyCaption|NOT_CONFIGURED表示|
|6|Florence-2|NOT_CONFIGURED表示|
|7|Bonsai Vision|公開Service・構造化解析を実装。OFF時UNAVAILABLE。実機試験はComfyUI等起動中のため未実施|
|8|Raw比較|Engine別カード、状態・時間・error、raw JSON参照。複数Engine経路はfixture検証|
|9|統合|raw / normalized / final分離、WDタグ・Vision観察優先、出典と人数差表示|
|10|Pony|観察タグ列。架空の品質タグ追加なし|
|11|SDXL|編集可能な説明文preset|
|12|FLUX|編集可能な自然文preset。実画面で最新編集保存確認|
|13|Krea2|自然文preset。初期文はFLUXと共通、固有モデル最適化は未評価|
|14|Negative / Avoid|観察要素に基づく予防候補。根拠なしの場合は空|
|15|Prompt Library|個別/5variant保存、原本copy・参照画像・metadata。実QA Prompt 1件追加|
|16|Session|永続履歴、Draft、version競合検出。移動・reload後復元確認|
|17|Character|手動IDとsnapshot関連。正本自動反映なし|
|18|Workflow|手動ID関連。Workflow原本・実行系は変更なし|
|19|Search|Feature内検索とGlobal Search Provider。結果→Session遷移確認|
|20|Job / Runtime / VRAM|既存Jobs / Tool Adapter / Lease利用。WDのみCPU、Vision選択時GPU|
|21|OFF時|閲覧・検索・編集・保存・WD14は可。Vision選択不可|
|22|既存データ|既存業務行保持、DB integrity ok / FK違反0。別RAG refreshの索引更新を区別して記録|
|23|追加package|なし。モデル追加・全drive scan・大規模hashなし|
|24|回帰|関連自動テスト69件通過。WD14実行とUI保存・復元・検索も確認|
|25|制限|Vision実機品質未評価、Joy/Florence未設定、手動関連、raw参照は外部exportだけでは移送保証なし|
|26|B-2準備|raw/構造化/用途別Prompt、公開Serviceと手動関連境界を用意。B-2未着手|
|27|Backup / rollback|phase-b-1-20260925-194604、開始前2f2178a。完全復元は開始後データも退避してから。詳細はMULTI_CAPTION.md|

検証用Session: ad854d31bbb8481297e198229d5d1585。Prompt: 83e2658375544b5888a6407d223c7d86。
以下のPhase A記録は当時の結果を保持している。A-4の後日のBAT正常終了と、Workbenchへの全診断取込完了は同義ではなく、後者はB-1の対象外。

## Phase A-4 — Model Registry（2026-09-24）

03 LIBRARYに独立Model Registry Featureを追加。R4 / SB / GDを設定し、正本はFilesystem、既存PowerShellによるMaintenance結果を共有DBのFeature-owned tablesへ投影する。DB即時表示＋背景Quick、明示Full、Directory Tree、検索filter/sort、Model詳細、重複、Archive診断、Run History、Storage Settingsを実装。Modelファイルの移動・削除・Archiveは行わない。

既存BATと正式PS入口を保持し、複数Storage・出力分離・UTF-8・差分hash・同サイズ別名候補の照合を拡張した。Workflow参照のfilename一致と一致行数の意味を維持し、各資料を一度読む実装へ改善。GDはmetadata only。既存ComfyUI guardを尊重し、WorkbenchによるComfyUI停止なし。Bonsai OFF、GPU leaseなし、新packageなし。

Workflow ownerの公開serviceからModel参照を取得し、Model-owned relation tableで照合。Required Models / Used By Workflowsの双方向移動と、動的models Search Providerから詳細遷移を実画面で検証。中央Shell/Search/app.pyのModel固有分岐は追加していない。bootstrapの変更は汎用public_services registryのみ。

検証: Model Registry 6、Workflow 5、Stage 6 12、Registry Architecture 11、Data Services 17、Frontend Python 4 / Node 7、計62件が通過。隔離fixtureで別名同hash・同名別hash、hash失効、Alias/manual metadata保持、Last Usedの由来、offline cache、消失判定、取消transaction、既存PowerShellのQuick/Full、BAT単独実行、CLI Pinned反映、2回目Fullでhash再計算なしを検証した。Stage 6の仮Search Providerテストも中央固有変更なしで通過。実FullのJob Serviceによる取消も確認した。

保全: 開始前DBの既存業務行を保持。Workflow表示による通常のlast_seen/scan state更新のみ比較対象から区別した。元Workflow103ファイル・既存Asset224ファイル・既存CLI出力27ファイルのSHA-256一致。Model原本R4 106 / SB 219 / GD 0ファイルのパス・サイズ・mtime一致。全Model bytesの前後hash比較は実施していない。DB integrity ok、FK違反0。再実行可能なread-only auditはscripts/verify_phase_a4_data.py、結果はresults/phase-a4-data-verification.json。

初期検証時のUTF-8取込失敗、改善前usage処理の取消、ユーザー指示による最終Full取消は履歴として保持。実データFullは途中で停止したため、重複・Archive判定は未検証。直近のadapter（scan_status取込・新しいCLI CSV優先）とGlobal Search snippet修正はサーバー再起動後に有効になる。再起動＋Quickの一括操作が自動承認レビューで拒否されたため、追加実行せず停止した。

仕様・制限・rollback: [MODEL_REGISTRY.md](MODEL_REGISTRY.md)。開始前backupはC:\Users\maruk\Models\Bonsai-demo\backups\phase-a-4-20260924-204348、復元基準はPhase A-3 commit 0415179。外部Maintenance修正の再現用diffはscripts/model_maintenance_integration.patch。Phase Bには進めない。

### 最終報告（ユーザー指示により実データSHA-256工程をスキップ）

| # | 項目 | 結果 |
|---|---|---|
|1|Phase A-4|部分成功。機能実装と隔離試験は完了、実データFull検証はユーザー指示で取消|
|2|R4|AVAILABLE、104 locations|
|3|SB|AVAILABLE、183 locations。指定どおりZ:\models|
|4|GD|AVAILABLE、0件。指定Modelsフォルダーは空、metadata only|
|5|総数|287 locations / 仮Identity 287。hash統合前|
|6|Type|checkpoint 47、clip 4、controlnet 12、diffusion_model 30、other 50、lora 78、text_encoder 26、unet 16、vae 13、ipadapter 9、upscale_model 2|
|7|Family|anima 47、flux1 2、Illustrious 5、noob 6、UNKNOWN 152、krea2 27、illustrious 5、cap 3、zero123plus-v1.2 15、sdxlInpaintingWorkflowWith_v10 1、models 15、u147 3、faceID/illustration/isadora/MINIMAX/mint_girl/bbox 各1。Folder由来の表記を保持|
|8|Size|1,282,402,124,549 bytes（1194.33 GiB）。重複を含むlocations合計|
|9|Last Used|DB取込済み0/287。途中生成のusage CSVにはWorkflow参照日時104件、実行履歴0件。Full未完了のため未反映|
|10|Workflow Match|350参照のうちFOUND 243、MULTIPLE 40|
|11|Missing|67参照。重複を除いたModel種類数ではない|
|12|Duplicate|未検証。画面0はhash取得0件であり、重複なしを意味しない|
|13|Archive Candidate|未検証。画面0はFull未完了のため|
|14|BAT|既存run_model_maintenance.batと正式PS入口を再利用。単独BATを隔離fixtureで検証|
|15|Canonical Source|ModelはFilesystem、Storageはconfig、scan/判定は既存PS、DBは検索用Projection＋手動metadata|
|16|Quick|実データ成功。metadataのみ、hashなし。最終コードの実サーバー再起動後再確認は未実施|
|17|Full|隔離fixture成功。実データはJob 45493469004e4e779b5dc5c62846df55をCANCELLEDとして終了|
|18|History|成功・失敗・取消、対象・時間・件数・前回差分・出力先を保持|
|19|Search|Realtime、Storage/Type/Family、Directory Tree、日付/使用有無/重複/Archive、pagination/sort|
|20|Global Search|models ProviderとDetail遷移を確認。補強したsnippetは次回サーバー起動から有効|
|21|Bonsai/VRAM|OFF、GPU Lease 0。Model処理はCPU/I/O|
|22|原Model|変更処理0。325ファイルのパス・size・mtime一致。全原本bytes前後hash比較は未実施|
|23|既存データ|業務行保持、Workflow103・Asset224・旧CLI出力27のSHA一致、FK異常0、integrity ok|
|24|Package|新規導入0|
|25|Known Issues|実データFull未検証、hash未取得の同名はMULTIPLE、GD内容非読取、実行履歴なし、補助JSONも件数に含む。大規模在庫の性能は未測定|
|26|Phase A判定|A-4実装は完了。実データFull受入検証は保留|
|27|Phase B|開始しない。基盤は用意済み、保留検証を明示したうえで別途判断|
|28|Backup/rollback|phase-a-4-20260924-204348。詳細はMODEL_REGISTRY.mdのRollback参照|

以後のFullは必要時にユーザーが既存BATで実行できる。BATはWorkbench非依存で、Codexを待機させる必要はない。BAT実行では既存CLI出力を更新し、Workbench DBへの反映は別途必要。自動Fullは実装していない。

## Phase A-3 — Workflow Library（2026-09-24、当時の状態）

**成功。** 03 LIBRARYに独立Featureを追加し、ComfyUI Workflow正本フォルダーを読取り専用で初回取り込みした。全JSON 180件のうちComfyUI UI Workflow 103件を解析し、別用途の有効なsidecar JSON 77件を除外。WorkflowのParse Error 0、READY 103、MISSING 0。Workflowを含むフォルダー11、Model参照350、LoRA参照93、Custom/Unknown Node種類244、Node実体2832。実ファイルはUI形式103件で、API形式は隔離fixtureで検証した。

DB即時表示後の背景I/O Jobによる差分scan、明示Full Reparse、H3検索6件、特定Modelファイル名検索4件、`minimaxH3`フォルダー配下3件、詳細のModel/Note/Node/Raw表示、Global Searchから詳細への遷移、手動Categoryの一時保存を実画面で確認。QA Categoryは元の空欄へ復元した。NEW/CHANGED/UNCHANGED/MISSING/PARSE_ERROR/rename時ID保持、手動metadataの再解析後保持、検索pagination、壊れたJSONの隔離、cancel時の単一Workflow transaction rollbackは隔離fixtureで検証。Bonsai OFF、Job/LeaseにGPU要求なしで基本操作が動作した。開発中の初回scan失敗Job 1件は履歴に残るが、原因のSQLを修正後7件のJobが成功した。

Phase A-3隔離試験5件、Stage 6回帰12件、Job/Runtime 19件、Frontend Python 4件とNode 7件が通過。元Workflow JSON 180件のSHA-256は開始前backupのmanifestと全件一致（変更0、追加0、欠落0）。開始前の既存DB 21テーブルの全行が移行後も保持され、foreign key violation 0、integrity `ok`。新規packageなし。RAGへのWorkflow JSON投入なし。既存Prompt/Character/Chat/Assetsと原本ファイルは変更していない。新規Job履歴とWorkflow専用テーブルのみ追加。

Schema、Parser・scan方針、Relation、RAGとの分担、既知の制限、運用とrollbackは [WORKFLOW_LIBRARY.md](WORKFLOW_LIBRARY.md)。開始前backup: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-a-3-20260924-193733`。復元基準: Stage 6 commit `7df3ce4`。Phase A-4 Model Registryには進んでいない。

## Architecture Migration Stage 5 — 2026-09-24

SQLite永続Jobと共通Runtime Lease、bounded worker、GPU admission、Cancel/Recovery、Asset output、Jobs/Runtime UIを実装。新packageなし。Stage 6未着手。

Stage 5障害/拡張試験19件とJob復元JS試験が通過。実Workbenchのcancel_requested→cancelled、停止/再起動→interruptedを確認。Chat推論中のstatus最大約26.5 ms、Lease count=1。実WD14 CPU・Vision・Video・画像20枚ZIPが通過。外部llama利用でidle延長後、Auto Unloadで所有process終了・GPU-wide 7,305 MiB減少。15分設定へ復元。

旧業務行すべてとbackup内545ファイルの一致、FK/integrity、Asset audit異常0を確認。実ブラウザーで全画面、Vision処理中の移動、Image Jobの再読込復元を確認。WDDMのdesktop分類などの制限、試験範囲、rollbackは[Stage 5報告](ARCHITECTURE_MIGRATION_STAGE_5.md)。以下は過去段階の履歴。


## Architecture Migration Stage 3 — 2026-09-24

Frontend Shell / Registry Navigation / native ES Modulesへの移行を実施。全7 Featureに独立template・entry・scoped CSSを配置し、中央の固定panelとclassic scriptsを除去。Phase A/ A-2の機能ロジックとBackend APIは維持。Draft、hash history、mount/unmount、単一status pollingを共通契約化した。React/Vue/TypeScript/npm等の導入なし。

新規テスト: Node標準runner 6件、Python frontend architecture 4件。既存Registry 11件、Video 6件、Character、Utilities、v1.3 regressionが通過。実ブラウザで20往復のリソース安定、中央変更なしの仮Feature、disabledと障害隔離を確認。CPU Resize/WD14はBonsai OFF、ChatはAuto LoadしてSTAGE3 OKを返答。1分の試験設定でAuto Unload・6,539 MiB解放を確認後、15分に復元した。

詳細: [ARCHITECTURE_MIGRATION_STAGE_3.md](ARCHITECTURE_MIGRATION_STAGE_3.md)。Stage 4以降には進めていない。以下はPhase A/A-2当時の実装・検証履歴。


## Phase A-2 — 2026-09-24

Implemented independent Image → Video Prompt under 02 IMAGE / VIDEO. Image observations, Motion Plan and model-specific rendering are separate. PNG/JPEG/WEBP Upload/Preview and Character Reference inputs use existing workbench jobs; shared upload transport and `prompt_assets.save_with_job` are reused by Image Studio and the new module. Target templates are editable JSON files for Generic I2V, LTX, Seedance, MiniMax H3 and Wan. Motion, camera/intensity, lighting/no-change, duration, preservation, constraints, optional Suggested effects and timeline segments are editable. Comparison and manual fallback run on CPU. Final edited text, source assets, Character/Reference IDs, full plan and extensible video metadata use the existing versioned Prompt Library.

Validation:

- `tests/test_video_prompt.py`: **6 tests passed** in isolated temporary storage. Covers A's structured Vision response (mocked), B Seedance/5 sec/Dolly In, C long-skirt motion and absent-object suppression, D Character LOCK and conflicting Vision identity suppression, E H3/other dialects, F latest edited text + assets + metadata, G offline reopen/versioned edit. Also covers malformed Vision output, inference failure/manual recovery, invalid/NaN/gapped timeline, Suggested ON/OFF, source-job-independent Library reuse and adding a new Target via JSON only.
- Existing `tests/test_character_manager.py`: passed. Existing `tests/test_v13.py`: passed (migration/backup, edited Image Studio prompt/assets/duplicate handling, downloader mocked regression, video HTTP range). Python compilation passed.
- Live Vision/UI: selected the existing `Princess A · Phase A QA` Original Reference, copied through the common uploader into Job `04bfb794674b4e69b50845488927eb45`, and ran Analyze successfully. Actual Vision populated all eight analysis fields. It observed a dress, long pink hair, outdoor garden/fountain/trees, daylight and medium composition. Long-skirt-specific behavior was tested using isolated observation fixtures, not claimed as visible in this medium-shot image.
- Vision reported purple eyes while the Character's authoritative Eye Color is pink/LOCK. This exposed and motivated the priority fix: final subject identity uses Character name and excludes free-form observations for locked appearance categories. The original observations remain editable and are not applied to Character Manager.
- Live UI: Seedance + 5 sec + Slow Dolly In generated a prompt; changing Target to H3 kept the same Plan and produced the H3 first-frame/three-field format. Edited the final text and saved `Phase A-2 QA · Princess A · H3`, Record `4626ca5b95474dda97930f57945c7287`. Verified `type=Video`, target, duration, camera, original/preview assets, relation and exact added text through the running API. Opened Library with Bonsai OFF, edited again and saved **version 2**, then reopened the saved Motion Plan. Both edits are retained in Library history.
- Inference was stopped using the existing lifecycle after Vision; live comparison, generation, save and re-edit were confirmed with Bonsai OFF. GPU-wide usage then was approximately 1.5 GB from all processes, not a per-process measurement. The idle timer implementation is reused without changes; a new timed Auto Unload experiment was not run.

Known issues: Seedance official guide page body was unavailable, so its preset uses conservative natural language and visibly marks dedicated syntax as unverified. LTX/H3/Wan presets include primary-source links and confirmation scope. Duration limits vary by model version; the UI displays known notes rather than assuming one family-wide limit. Planner proposals use conservative presence matching, not physical simulation. User-authored conflicts in Motion/Timeline/final text require human review. Character Reference import inherits Workbench's smaller 8 MiB/20MP limits. No video generation/ComfyUI/optical-flow/QA/upscale/interpolation/retry features were added.

Documentation: `ARCHITECTURE.md` updated; `IMAGE_TO_VIDEO_PROMPT.md` added with schema, shared services, presets, integrations, VRAM behavior, operation and known issues.

Implemented Character Manager sections: Overview, Profile, References, Coverage, Consistency, Dataset, and Character → Prompt. Existing Web UI and Prompt Library were retained. SQLite tables were added in the existing DB. Character image bytes are copied to UUID paths under the existing Bonsai-demo data root.

Automated isolated DB test: `tests/test_character_manager.py` passed. It verifies Character creation/rename, Original and Synthetic provenance, copied bytes, main image, Coverage (`FRONT=ORIGINAL`, `LEFT_45=SYNTHETIC`, `RIGHT_PROFILE=MISSING`, `FULL_BODY=ORIGINAL`), editable method/workflow, preparation, Krea2 prompt override with LOCK Hair/Eyes, Prompt Library relation, USER_DEFINED protection, and process-style DB reopen. The images in this isolated test are fixtures; their metadata is deliberately synthetic and does not claim to describe a real person.

Live UI/API test: created `Princess A · Phase A QA` (ID `637a6dc594904564b08220b6d493bc86`) using two previously uploaded, related pink-haired character images. Main Reference is the first Original. Bonsai Vision generated 13 candidates; 12 were applied after excluding an uncertain body-type guess. Hair Color and Eye Color were manually set to pink / LOCK / USER_DEFINED, Clothing to white and purple royal dress / VARIABLE. Original Front Face and Full Body appear in Coverage, Right Profile remains MISSING. Prepare Generation retained LOCK attributes and Original IDs and showed Method/Workflow UNKNOWN. Krea2 Prompt with castle corridor, running and black royal dress retained pink hair/eyes. Linked Prompt Library record `bda9253e3c124c749c6b5185845aacf7` contains Character ID, Model Type, reference and tags. The user-provided images were copied; their source files were untouched.

Vision loaded Bonsai on the RTX 4090; GPU-wide usage was approximately 9.0 GB while active. The model was stopped after Apply; Character CRUD, Coverage, prompt assembly and Library save ran with Bonsai OFF at about 1.7–1.8 GB GPU-wide usage from all other processes. This is not a per-process VRAM measure. Restarted the Web UI and reran the deterministic tests; they passed.

Limitations: no local ComfyUI Workflow Library or Model Registry was found, so names/required models are editable metadata; READY is manual, and automatic workflow opening/model availability validation were not claimed. Character Sheet and Synthetic images are registered, not generated. Dataset readiness is counts/coverage, not quality or identity scoring. A true Synthetic 45° was only tested in the isolated fixture because no such real file was provided.

Local alias（2026-09-24訂正）: ユーザーによるhosts設定後、http://bonsai_local.net/ の画面表示とHost/Origin保護を再確認済み。以前の「未有効化」は当時の状態。今回hostsファイルは変更していない。

## Architecture Migration Stage 0〜2 — 2026-09-24

Phase A/A-2の業務処理・Frontend・DB schemaを維持し、Feature RegistryとBackend責務分離を実装した。app.pyは5行のlauncher互換入口。既存7 Featureはmanifest/adapterで登録し、workbench/image_toolsのimport app循環は解消した。

移行後: Character分離DB試験、Video 6 tests、Library/Utilities、mock DownloaderとRange、実Chat/WD14/Vision、CPU背景除去/Vulkan Upscale、外部推論activityを含むAuto Unloadが通過。実Video Analyze→Plan→Build→SaveとOFF Library再読込も通過。既存全DBレコードと11画像の保全を照合済み。

今回の検証で追加した会話とQA用Video Promptは移行報告に列挙。ユーザーの既存レコードは上書きしていない。Instagram実サイトのdownload成功は今回主張しない。

Stage 3以降には進んでいない。実装・テスト・互換負債・rollbackの詳細はARCHITECTURE_MIGRATION_STAGE_0_2.md、移行前はMIGRATION_BASELINE.md。


## Architecture Migration Stage 4 — 2026-09-24

Stage 4成功。既存の業務機能・Frontendを維持し、Prompt/Character/Chat Repository、共通Database Service、公開Service、Migration Runner、Asset ServiceとConfig ownershipを追加した。Chat DBは統合していない。package追加なし。

開始時Backupとの比較で、Prompt 7・Version 11・Character 1・Attributes 13・References 2・Methods 8・Dataset 0・Analyses 1・Chat 28・Messages 54を含む既存11テーブルの全行が完全一致。既存データファイル468件（shared managed assets 14件を含む）もhash一致。外部キー違反0。既存Assetの移動なし。初回104ファイルを現位置登録し、回帰試験の新規入力11ファイルを加えて台帳115件。

17件のStage 4隔離試験でMigration rollback/recovery、Asset途中失敗検出、Prompt同時更新競合、Character LOCK/public API、別Chat DB、Feature拡張fixtureを検証。旧機能回帰と7 Feature UIも通過。実Auto Unloadは6519 MiBを解放（GPU全体の差分、専用process測定ではない）。初回Unload試験は他試験の停止操作と競合したため除外し、単独再試験で通過。15分設定へ復元済み。

詳細・backup/rollback・残るadapterは `ARCHITECTURE_MIGRATION_STAGE_4.md`。Stage 5以降は未着手。


## Architecture Migration Stage 6 — 2026-09-24（最新状態）

Stage 0〜5承認後、Stage 6を実装・検証。これ以前の「未着手」「Chat別DB」は各時点の履歴であり、現在の状態はこの節とARCHITECTURE.mdが優先する。

Search ProviderとGlobal Search、Prompt/Character/Chatのbounded SQL・pagination、Chat共有DB統合、Markdown ArchiveのSource/Chunk/FTS5/差分Index、Bonsai引用付き回答、Job/Lease連携を実装した。旧Chat 29件・56 messagesを全列/ID/順序を保ちコピーし、新規QA会話は共有DBだけに保存する。旧DBはread-onlyで残す。

指定先 C:\Users\maruk\Documents\ai_doc は空。30件の内部Chatと別フォルダーの合成Markdownで基盤を検証した。実資料での検索品質は未評価。文章embeddingは未構成、追加package/model/vector DBなし。

12件のStage 6隔離試験、既存Job 19・Data 17・Registry 11・Frontend Python 4 / Node 7・Video 6、Character/Library/Utilities/Downloader模擬試験、実Bonsai RAG/Chat/Vision/WD14、全11画面の表示を確認。既存業務行・755データファイルを保持し、FK違反0。詳細な制限・互換adapter分類・独立Chat rollbackはARCHITECTURE_MIGRATION_STAGE_6.md。

Stage 0〜6の承認範囲は完了。LegacyServiceの業務実装移設、巨大データの索引性能、実Archive品質評価、ローカルVectorは残る保守課題。Workflow Library / Model Registry / ComfyUI Workflow Analyzer / Generation QA / Multi Captionには進んでいない。
