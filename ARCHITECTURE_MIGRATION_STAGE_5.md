# Architecture Migration — Stage 5

## Backup / checkpoint

Workbench停止・Bonsai OFF後のbackup: `C:/Users/maruk/Models/Bonsai-demo/backups/architecture-stage-5-20260924-153711`。
Git復元基準: `53460399311e971e866dec5724ffa2569665d6f5`。作業branch: `codex/architecture-stage-5`。remote/pushなし。
両DBはsqlite backup API、source/config/assets/project dataはファイルcopy、SHA256.jsonを保存。事前FK違反0、integrity_check=ok。
基準: Prompt 7 / Versions 11 / Character 1 / Attributes 13 / References 2 / Methods 8 / Analyses 1 / Chat 28 / Messages 54 / Assets 115 / Asset relations 6。

## 適用前migration計画

- `backend/migrations/assets/002.sql`: asset_storage_roots(id,path)を追加。外部download先を安定したroot IDに対応付ける内部台帳。既存asset row/pathは変更しない。
- `backend/migrations/jobs/001.sql`: jobs、job_events、job_outputsとindexを追加。既存のPrompt/Character/Chat/Asset業務行の書換えなし。
- shared DBに新revisionを記録。Chat DBにpending migrationなし、統合しない。
- Stage 4中央Runnerでplan→追加backup→apply→FK/integrity検査を行う。起動時migrationなし。
- 詳細SQL/checksumは適用前のresults/stage5-migration-preflight.jsonに保存。

## 完了状態

Stage 5を実装・検証した。Stage 6は未着手。追加packageなし。Frontendはvanilla JavaScript/native ES Modules、BackendはPython標準HTTP serverのまま。
Jobs / Runtimeを独立Featureとして05 SYSTEMへ追加。中央index.htmlは変更していない。既存7 Feature＋新規2 Feature。

## Job schema / Service / API

共有Workbench DBにjobs、job_events、job_outputsを追加。既存Chat DBは別のまま。MigrationはStage 4 Runnerによる明示的plan→backup→apply→verify。既存SQL revisionの改変・起動時の自動migrationはない。

- jobs: Feature/operation、queued/running/succeeded/failed/cancel_requested/cancelled/interrupted、開始/終了/作成時刻、実処理単位の進捗またはnull、input/result/error、取消要求、resource/runtime/config snapshot、process incarnation/heartbeat、idempotency key/input hash、telemetry。
- job_events: 状態遷移と重要イベント。1 Jobあたり上限100件、token単位のDB記録なし。
- job_outputs: Jobとready Assetの関係。Asset IDをFKで保持。
- JobRepositoryがSQLと短いtransaction、JobServiceが投入・dispatcher・worker・状態遷移、Featureがoperation/handler/prepare/descriptorを所有。
- POST /api/v1/jobs、GET /api/v1/jobs（status/feature/limit/offset）、GET /api/v1/jobs/{id}、POST /{id}/cancel。safe_retry登録済みoperationのみ手動retry API。自動retryなし。
- GET /api/v1/jobs/{id}/outputs/{asset_id}はJobとの関係とreadyを検証した出力配信。入力・設定の内部pathはJobの公開DTOから除外。
- 明示idempotency keyの同一投入は同じJobへ返す。異なるinputで同じkeyは拒否。keyを変えた意図的な再実行は許可。
- 単一dispatcherのOSファイルロックを、復旧処理より先に取得。別Workbenchが生きているJobを二重起動でinterruptedにしない。

## Worker model / concurrency

config/services/jobs.jsonが所有する上限: CPU 2、I/O 2、GPU 1、active queue 64、heartbeat 2秒。I/Oは限定ThreadPool、CPUの画像処理/encode/ZIP/WD14は既存または専用subprocess。GPUは共通admission leaseで直列化。CPU poolのthreadは処理の調整と所有subprocessの監視を行う。

ToolAdapterは自分が作成して保持しているPopen handleだけを終了する。PID、OSが返す実process作成時刻、command hash、owner Jobを記録。PIDだけで別プロセスをkillしない。Bonsaiは既存所有確認付きPowerShell adapterを維持。

## Runtime Lease / Bonsai / idle

runtime/model/device/owner Job/acquired_at/last_activity/exclusive/resource_estimateをLeaseに保持。ChatとVisionは同じBonsai Leaseを通る。推論中のstreamでも活動時刻を更新する。モデル自動切替なし。Vision projectorが必要な場合は配置確認し、ロード済みruntimeがprojectorを欠く場合は明示的な停止・再起動を案内する。

短いstate lock、start/stopのcontrol lock、推論のserialization lockを分離。GPU admission→inference lockの順序で取得し、Chatとdispatcher予約済みGPU Job間の相互待ちを防ぐ。status APIはキャッシュを読み、PowerShellや長時間推論をstate lock中に実行しない。

必要時Auto Load、health確認、冷起動計測、処理後Lease解放、既定15分idleでAuto Unloadを維持。Leaseがある間は停止不可。外部からlocalhost:8080を直接呼んだ場合もmetricsのrequest状態/token counter変化でidleを延長。metrics不明時は自動停止しない。外部runtime処理中/不明時は新規GPU投入も待機する。

## GPU Resource Manager

GPU全体のfree/used/total、所有Bonsai PID、外部GPU process、取得時刻、共通Leaseを参照。未知のprocess、telemetry不明/古い、VRAM不足、未知の必要量はqueuedで待機。UIには待機理由を表示。外部プロセスを停止しない。

このWindows/WDDM環境ではnvidia-smiのcompute一覧にもExplorer/Chrome等が含まれ、process別使用量がN/Aとなる。確認したdesktop executableの**完全path一覧**をjobs.jsonに明示し、小さなdesktop利用と未分類の利用を区別した。名前の推測や全processの自動許可は行わない。未知pathは待機、未帰属の大きな使用量も待機。アプリ更新でpathが変われば設定の再確認が必要。

これは保守的なヒューリスティックで、外部計算の完全検出を保証しない。GPU-wide実測とprocess個別量を混同しない。Bonsai 8192 MiB、画像GPU toolの設定floor等はadmission用推定値で、厳密な消費量ではない。margin 1024 MiB。GPUを別機能が使用中でも勝手にBonsaiをunloadしない。

## Feature integration / UI

- Image Tools: resize/crop/format/batch/upscale/background/ZIPを同じJob契約へ統合。元のmodel worker/algorithmを再利用。重いCPU encodeとZIPはsubprocess。結果画像/mask/ZIPは共通Asset finalize後にJob outputへ登録。
- WD14: CPU ONNXの既存workerとモデル、閾値・キャッシュ動作を維持。workerが終了した後に完了。Bonsaiは起動しない。JSON結果をmanaged Assetとして保存。
- Studio: Vision/Prompt/タグ処理をJobへ投入。既存file Jobの結果保存に加え、immutable result snapshotをAssetへリンク。
- Character / Video: AnalyzeをGPU Jobへ登録。既存Characterの手動Apply/LOCK保護、VideoのPlan/Generate/比較/保存は維持。
- Downloader: inspect/preview/saveをI/O Jobへ。inspectは既存adapter subprocess。保存はchunk streaming、サイズ/時間上限、元bytes保持、sidecar。投入時にpost情報と保存先configをsnapshotし、長い待機中の短期cache失効に依存しない。
- Chat:既存同期UXを維持し、内部は共通Leaseを使用。
- Featureを離れるとUI監視だけ停止し、server Jobは継続。Image Toolsと各長時間操作は永続Job IDをlocalStorageに記録して復元。既に反映した結果で編集中Draftを上書きしない。全履歴の正本はSQLite、localStorageは参照先だけ。
- Shellは軽いRunning/Queuedリンクを表示。Jobsは一覧・filter・進捗・時刻・error・結果/Asset・events・Cancel。Runtimeはmodel、Lease、busy、idle、GPU-wide VRAM、待機、外部利用、直近起動/解放を表示。
- 従来の同期HTTP入口は互換用としてJobを投入して待つ。新UIは非同期APIを使用する。

## Asset finalize / Cancel / Recovery

stream→.part＋永続intent→exclusive final作成→hash検証→Asset ready→Job output参照→succeeded。途中失敗では成功表示にしない。既存original/derivedファイルを上書きしない。動的なDownloader保存先はasset_storage_rootsに安定IDで登録し、設定変更後も解決できる。

取消はqueuedなら未実行のままcancelled、実行中はcancel_requestedとなりworkerのcheckpoint/所有process終了を確認してcancelled。短時間の中断不能区間やnetwork readでは即座に完了と表示しない。Workbench停止時もcooperative停止を待つ。25秒の待機内に終わらなければ停止完了を装わずエラーとし、workerが終わってから再度停止できる。

再起動では前processのqueued/running/cancel_requestedをinterruptedへ変更し、自動再開しない。古いLeaseは引き継がない。安全性を再確認できない孤立processをPIDだけでkillしない。残った部分ファイル・intentは監査対象として保持し、自動削除しない。scripts/register_assets.pyのread-only auditで未完成・欠落・hash不一致を調べられる。

## Telemetry / retention

queue wait、実行時間、最終状態、worker開始/終了、owner、GPU-wide before/after cache値と観測時刻、推定resourceをJobに記録。取得できる処理ではstartup/TTFT/tokens/sec/inference/load/provider等もsummaryへ集約。既存の個別モデル計測値は結果に保持。全tokenログをSQLiteへ蓄積しない。

retention_days=30は今後の整理方針用設定、automatic_cleanup=false。今回は履歴・元画像・既存ファイルの自動削除を導入していない。

## Validation

- tests/test_jobs_runtime.py: **19件PASS**。handler例外、owned worker異常終了、runtime起動失敗、GPU不明・外部使用・未知推定、desktop分類、直接runtime busy、不完全Asset、正常finalize、要求と取消完了、subprocess停止、二重投入、queue満杯、再起動、二重dispatcher、status応答、Chat/GPU相互待ち、仮Feature拡張。
- tests/test_stage5_live.py: 実Workbenchで安全な3秒の中断不能区間を含む仮Featureを実行。cancel_requestedを観測してからcancelled。別Job実行中に停止・再起動しinterrupted、再実行なし、Jobs画面にも表示。fixture登録による中央4ファイルのhash変化なし。fixture Featureは撤去済み。
- 実Chat:新規QA会話1件だけ作成。推論中Lease count=1、busy=true。status 69回取得、最大約26.5 ms。元会話は変更なし。
- tests/test_workbench.py:実WD14 CPU、SDXL/Pony（Bonsai OFF）、Vision/Krea2/FLUX、テキスト/ファイル解析、export、再ロード、所有Bonsai解放PASS。アップロードコードは実行されない。
- tests/test_idle_unload.py:一時的に1分へ設定し、外部llama API利用35秒後もACTIVE、その後Auto Unload。process_exited=true、GPU-wide 7,305 MiB減少。元のidle=15分、poll=5秒へ復元。
- 実Video Analyze Job:合成図形画像で成功、runtime_id=bonsai/model_id=bonsai2-27bを保持。
- tests/test_utilities.py:CPU Resize/Crop/PNG/JPEG/WEBP/AVIF/alpha/20枚ZIP、Library roundtrip、Downloader URL拒否PASS。任意の背景除去モデル未配置は従来通り事前エラー。追加modelは導入しない。
- tests/test_v13.py:隔離mock CDNで選択/全件保存、元bytes、sidecar、preview、HTTP Range 206/416 PASS。実Instagram側の認証制限を解除する変更はない。
- 既存data services 17、Registry 11、Frontend source 4、Video 6、Characterの決定的回帰PASS。Node lifecycle 6＋Job復元1 PASS。Alias GET/POST/Host/Origin保護PASS。
- 実ブラウザー:全既存画面＋Jobs/Runtimeが表示。Vision投入→Jobsへ移動してrunning確認→Studioへ復帰して結果復元。Image Tools処理→Libraryへ移動→復帰→ブラウザー再読込でも出力/ZIPが復元。ブラウザーconsole errorなし。
- HTTP aliasではcrypto.randomUUIDが使えない問題を実UIで発見し、getRandomValuesへ修正。Windows GPU一覧の過剰待機、Runtime lock順序、mock Downloaderのstaging隔離も修正。
- 一時DB試験が残した新規intent11件は、元backupに含まれず実DBにAsset登録もないことを確認してresults/stage5-isolated-test-intentsへ隔離した。元データの削除・移動はない。

## Existing data / evidence

scripts/verify_stage5_data.pyで両DBの**移行前の全業務行が完全一致で残る**ことを確認。新Job/QA会話/Asset/追加migration行のみ許容し、sqlite_sequenceの内部採番だけ比較対象外。Prompt 7・versions 11・Character 1・attrs 13・refs 2・methods 8・analyses 1は同数同内容。Chat旧28件/54messagesを保持しQA 1件/2messagesを追加。旧Asset 115件の全列を保持。

バックアップ内dataファイル545件のSHA256一致。FK違反0、integrity_check=ok。Asset audit: incomplete/missing/changed/unreferencedはいずれも0。

実測JSON: results/stage5-live.json、stage5-video-live.json、stage5-final-smoke.json、stage5-original-data-verification.json、stage5-asset-audit.json、workbench-tests.json、utility-tests.json、idle-unload-test.json。resultsは実行証跡としてローカル保持しGit対象外。

## Known limits / Stage 6 readiness

Stage 6の開始判断に必要なJob/Runtime/Asset境界は揃った。必須の未解決不具合は残っていない。今回Stage 6へは進まない。

運用上の制限:単一ローカルprocessのdispatcher、永続履歴はページ単位取得（UIは直近100件）、自動retryなし、WDDM外部利用判定はsamplingと明示desktop設定、GPU使用量推定は保証値ではない。process別VRAM/RAMの網羅計測は未提供。network read中等のcancelはcheckpointまで待機する。任意の未配置GPU upscale/backgroundモデルの実推論と実Instagram投稿の取得成功は今回の検証対象外で、既存モデルadapterとmock/失敗経路で検証した。

Stage 6では検索provider・別承認のChat DB統合・互換adapter整理を検討する。今は新LLM/ComfyUI/分散queue/Redis/Docker/React/FastAPIを追加していない。

## Rollback

1. 現在の追加成果を失わないよう、停止前後にStage 5のsource/data/両DBも別backupへ保存する。
2. 既存stop_bonsai2_webui.ps1でWorkbenchと所有Bonsaiを停止し、Worker終了を確認する。
3. sourceは基準commit 53460399311e971e866dec5724ffa2569665d6f5、DB/dataは冒頭のStage 5前backupを対として復元する。動作中DBへの上書きや、元ファイルと追加ファイルの無差別削除はしない。
4. SHA256/FK/integrityを検査し、Stage 4コード＋Stage 4 DBで起動する。sourceだけを戻して新旧schemaを混在させない。

復元は手順の記録のみで、今回実行していない。Stage 5作業branchはcodex/architecture-stage-5。remoteへpushしていない。
