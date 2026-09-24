# Model Registry — Phase A-4

## 保存先と正本

03 LIBRARY → Model RegistryでR4 / SB / GDのModel一覧を表示する。Storage設定の正本は `config/storage/model_registry.json`。R4は `C:\Users\maruk\AppData\Local\Comfy-Desktop\ComfyUI-Shared\models`、SBはユーザー確認済みの `Z:\models`、GDは確認済みの `G:\マイドライブ\★maru_Archive\Surface\Models`。現在のZ:の実マッピング名にかかわらず、ユーザー指定に従いSBと表示する。Tierの初期値はACTIVE / COLD / DEEP_COLD。TierとAVAILABLE/OFFLINE/UNKNOWNは別項目。

Modelファイルの正本はFilesystem。既存Maintenance Scannerが一覧・Workflow参照・ハッシュ・診断を生成し、Workbench DBはその検索用Projectionと手動Family/Type/Notes/Aliasを保持する。CSVはScannerの互換出力・取込資料で、Model原本ではない。WorkbenchでModel本体の移動・削除・Archive・改名は行わない。Bonsaiも使用しない。

## 既存BATとの接続

正式入口 `C:\Users\maruk\Documents\ComfyUI\tools\model_management\run_model_maintenance.bat` は継続利用可能。既存 `scripts/run_model_maintenance.ps1` が `scan_models.ps1` → `scan_model_usage.ps1` → `scan_duplicates.ps1` → `build_model_registry.ps1` を実行する。Workbenchも同じスクリプト群をJob Service / ToolAdapter経由で実行する。別のFilesystem ScannerやArchive判定をPythonで実装していない。

既存PowerShellの拡張は、StorageCodeを含む複数root、指定出力先、UTF-8 stdout、同サイズ候補のSHA256比較、現在のhash cacheをregistry CSVへ反映する点。Workflow usageは従来の大文字小文字を区別しないfilename一致・一致行数という意味を保ち、資料をModelごとに読み直す方式から資料ごとに一度読む方式へ改善した。ハッシュは.NET標準機能を使用し、新packageはない。従来の引数とCLI入口は維持。CLI configの `storage_catalog_path` がWorkbenchのStorage設定を参照するため、サーバー未起動でも同じ設定で実行できる。その設定ファイルがない場合はCLI config内のroot設定へfallbackする。

Workbenchの各実行は `data/model_registry/runs/<run-id>/` にConfig snapshot・ログ・CSVを分離保存する。元のCLI reportsは上書きしない。前回runと既存CLI CSVをseedとしてコピーし、変更のないhashを再利用する。CLIの更新済み参照履歴も次回取込のseedになる。Maintenance config自体のArchive閾値とPinned/Status判定は既存のものを使用する。適用差分は `scripts/model_maintenance_integration.patch`、適用前一式はPhase A-4 backupに保管する。差分はcontextなし形式で、必要時はMaintenance rootで `git apply --unidiff-zero --ignore-whitespace` を使用する（現在の環境には適用済みなので二重適用しない）。

## Quick Refresh / Full Maintenance

ページ表示はDBを先に読む。必要時に背景Quick Refreshを投入し、原本を検索するたびにscanすることはない。Quickは既存 `scan_models.ps1` のmetadata列挙のみ。size/mtime/存在/last seenを更新し、変更されたファイルの古いSHA256を無効化する。OFFLINEのStorageは前回データを保持し、MISSINGにしない。正常に列挙できたStorage内の消失ファイルのみMISSINGにする。

Fullは明示ボタン操作のみ。対象Storageを選んで既存の正式PS入口を起動し、Workflow参照、同サイズ候補のhash、Duplicate、Archive候補CSVを取り込む。候補以外の全Modelを無条件にhashしない。SHA256未取得のファイルは未確認と表示し、同名という理由だけでDuplicateにしない。同サイズで別名のファイルも候補に含める。GDはmetadata onlyで、Streamingファイルの強制downloadやhashを行わない。既知の有効なhashが別途CSVにある場合のみ参照できる。

既存のComfyUI起動ガードを維持する。ComfyUI稼働中はFullを実施せず、キャッシュを保持してJobに理由を残す。WorkbenchからComfyUIのプロセスを停止しない。Jobs画面から取消可能で、所有PowerShell processだけを停止する。runは履歴として保存し、再起動で中断したJobも履歴表示時に整合する。

## Schema / Identity / Workflow連携

Feature-owned `model_registry/001` migrationが `registry_models`、`model_locations`、`model_aliases`、`model_workflow_matches`、`model_storage_state`、`maintenance_runs` を追加する。旧テーブルのschemaは変更しない。IdentityとLocationは1:N。SHA256確認済みの同一内容だけIdentityを共有し、未hashは仮Identityを持つ。変更時は新Identityにし、旧hashを現在のファイルに使い回さない。

Workflow Libraryに公開read serviceを追加し、必要Model参照をowner service経由で受け取る。Model RegistryはWorkflowテーブルを直接参照・更新しない。照合順はexact filename/relative path → normalized filename → known hash → manual alias。複数の未同定IdentityはMULTIPLE。各StorageでFOUND/MULTIPLE/MISSING/STORAGE_OFFLINEを返す。Workflow DetailのRequired ModelsとModel DetailのUsed By Workflowsを双方向に移動できる。照合表はModel Registryが所有し、Workflow scan完了またはRegistry更新時に再構築する。Workflow JSON原本を変更しない。

Global Searchには `models` Providerを登録する。Result DTOに絶対Modelパスを含めず、Model Detailでのみ表示する。中央Search Service、Shell、app.pyにModel固有分岐は追加しない。bootstrapへの変更は、Feature間の公開契約を登録する汎用 `public_services` 辞書のみ。

## Last UsedとArchiveの意味

ModelのmtimeはLast Usedではない。既存CSVのLastExecutedがある場合はEXECUTION_HISTORY/HIGH。LastReferencedInWorkflowだけならWORKFLOW_REFERENCE/MEDIUMで、参照元Workflowのmtimeによる参考日時であり実行証拠ではない。いずれもない場合UNKNOWN。Modelのmtimeは別列に保持する。

Archive条件は既存scriptのまま：Pinnedでない、StatusがACTIVE/TRIAL/ARCHIVED以外、設定サイズ閾値以上、既存usage reportの参照数0。日数や推論による新条件は追加していない。Candidate理由を表示するだけで移動・削除しない。Full未実施のレコードはUNKNOWNであり、0候補を全件診断済みという意味で扱わない。

## 操作と制限

Overview、Models、Directory Tree、Duplicates、Archive Candidates、Maintenance Runs、Settingsを用意。検索はfilename、family、type、directory、Storage、extension、hash、notes、alias、Workflow名。Storage/type/family/status/duplicate/archive/last-used-range/used-unusedでfilterし、日付・size・名前・Workflow数でsortする。各ページ25件。Familyはtype直下のsubfolderから抽出し、不明なら空欄。Family/Type/Notes/Aliasは詳細画面から手動修正できる。

既存scannerの拡張子一覧（JSONを含む）を引き継ぐため、Model補助JSONも一覧対象になり得る。未知のtypeディレクトリはother。旧usage scannerはWorkflow文中のfilename参照も数えるため、実行履歴や構造解析だけの件数と一致しない場合がある。hash未確認の同名複数StorageはMULTIPLEで保留。GD metadata-onlyとOffline Storageの未確認ファイルについて完全な重複検出は主張しない。Maintenanceは多数の大きなModelを読むため時間がかかる。

## Rollback

復元基準はPhase A-3 commit `0415179`。開始前backupは `C:\Users\maruk\Models\Bonsai-demo\backups\phase-a-4-20260924-204348`。Workbenchを停止し、Bonsai OFF、Lease/Job 0を確認してから共有DB・Workbench config・外部 `model_management` scripts/config/reportsをbackupから復元する。コードはPhase A-4 commitのrevertか、0415179の別checkoutを利用する。Model本体とWorkflow JSONは復元対象外。DB全体の復元はbackup後の他の編集も巻き戻すので、実施時点のDBも先に保存する。

## 今回の検証状態

ユーザーの利用量節約の指示で実データFullのSHA-256工程を取り消した。Quickで287 locationsを登録済み。Duplicate / Archive件数は未検証で、0表示は「該当なし」の証拠ではない。Fullは必要時に既存BATから単独実行可能で、Codexの継続待機は不要。実サーバーへの最終修正反映には次回Workbench再起動が必要。詳細な28項目報告はPHASE_A_REPORT.md。

## 2026-09-25: ネットワーク読み取り失敗からの再開

実BATの2026-09-24 22:24:50のログで、Z:上のwan2.2 ModelをComputeHash中にnetwork path not foundで停止したことを確認。回線・共有先スリープ等の物理原因は未特定。旧scriptは最後にまとめてhash cacheを保存していたため、この実行の途中計算結果は残っていない（既存cacheはヘッダーのみ）。

既存scan_duplicates.ps1を修正し、1ファイル成功ごとに一時CSVからhash_cache.csvを置換保存する。読み取り失敗は対象pathと再開手順を含むエラーで停止し、未完成の重複レポートを発行しない。再実行ではsize/mtimeが一致する完了済みhashを再利用する。原Modelへの書き込み、ネットワーク設定変更、自動再試行は行わない。

小さな2ファイルの隔離テストで2件目にIOExceptionを注入し、1件目cache保持、従来report保持、再実行で1件目hash省略・2件目計算、重複report完成、原本保持を確認。実ModelハッシュとFull Maintenanceは再実行していない。

適用済み差分: scripts/model_hash_recovery.patch（model_maintenance_integration.patchの後に適用する差分）。修正前backup: C:\Users\maruk\Models\Bonsai-demo\backups\model-hash-recovery-20260925-052814\scan_duplicates.ps1。

★maru Z:\modelsとエラー対象ファイルへアクセスできることを確認し、共有先PCが処理中にスリープしない状態で、ComfyUI終了後に既存run_model_maintenance.batを再実行してください。今回未保存だった分は再計算になりますが、修正後の完了分は以後の再実行で再利用できます。
