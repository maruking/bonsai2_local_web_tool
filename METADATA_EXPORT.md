# Metadata Export — Phase B-10

## 目的・操作

Workbench の **03 LIBRARY → Metadata Export** は、明示選択した1〜100件のAssetについて、既に保存されたmetadataをローカルファイルへ書き出します。Bonsai・Vision・GPUを使用せず、解析やモデル/Workflowのscan・hashを行いません。

1. Asset ID・名前・sourceで検索し、チェックボックスで対象を選びます。ページを移動しても選択は保持されます。全Assetの自動選択はありません。
2. Preset、形式、field、TXT内容、衝突処理、Synthetic許可、Run notesを指定します。
3. **Preview** または **Dry Run** で対象数、予定ファイル数、出力先、欠落・除外・衝突の警告を確認します。この段階でファイルは作成しません。
4. **Start Export** で共通Job ServiceのI/O laneへ投入します。進捗、完了・除外・失敗数を表示し、Job取消も可能です。Historyから結果と個別ファイルを開けます。

## Preset・学習用保護

|Preset|初期field|
|---|---|
|GENERAL_ARCHIVE|保存済みPrompt/Tags/Character/Clothing/Workflow/Model/Caption/QA/Gate/Crop/Color/Background Remove|
|TRAINING_DATASET|Tags/Character/Caption|
|PROMPT_DATASET|Prompt/Tags/Character/Workflow/Model/Caption|
|QA_AUDIT|Character/Workflow/Model/QA/Gate|

fieldは個別に変更できます。Source Assetの情報は常に入ります。TRAINING_DATASETでは、Character Managerに登録済みのReferenceだけを対象とし、そのReferenceの **Include LoRA=ON** を必須にします。品質 **REJECT** は除外。`SYNTHETIC`または親Referenceを持つ資料は、Reference側の **Include Synthetic=ON** とExport側の明示ONの両方が必要です。従来の`dataset_include`をInclude LoRAへ読み替えません。選択がOFFの資料は警告付きで除外します。

## 形式・schema・由来

- **JSON**: 1 Assetにつき1つの詳細sidecar。
- **JSONL**: `manifest.jsonl`、1行=1 Asset。
- **CSV**: `manifest.csv`、1行=1 Asset。基本列と`metadata_json`列を持ちます。
- **TXT**: Assetごとのsidecar。TAGS / CAPTION / PROMPT / PROMPT_NEGATIVEを選択。内容が保存されていなければ空ファイルを作らず警告します。

共通envelopeは`schema: maru.metadata`、`schema_version: 1.0`、`exported_at`、`source`、選択可能なmetadata sectionです。該当recordがなければsectionは`null`。各sectionには`data`と、取得元Feature、record ID/version、保存時刻、保存状態を示す`provenance`を付けます。推測で値を補いません。

`source`にはAsset ID、ファイル名、拡張子、MIME、幅・高さ、**台帳にある既知SHA256**、作成日時、original/derived、親Asset ID、source Feature、storage root IDと相対pathを含めます。絶対pathや元ファイルの内容はmetadata sectionへ入れません。

## Metadata取得元と限界

Assetは共通Asset Service。Caption、Character Reference、Clothing、QA、Gate、Crop、Color、Background Remove、Workflow、Modelは各ownerの**読取り専用export_public契約**を通します。Promptは既存の公開Prompt Serviceを使います。Caption/Clothing/QA/Crop/Color/Background Removeは同じSource Assetの最新保存recordを対象とします。Background Removeの派生出力Assetも、保存結果IDで関連を照合します。Gateは該当Assetの保存済みQA IDを経由します。Workflow/Model/Promptは明示的に保存された関連IDがある場合だけ取得します。Workflow JSON・Modelファイルを開きません。

Characterは登録済みReferenceとの一致を優先します。それ以外はQA等の保存済みCharacter snapshotを使い、由来を`SAVED_SNAPSHOT`と表示します。異なるCharacter IDが競合する場合は埋めず警告します。Prompt/Workflow/Modelの複数の明示IDが競合する場合も警告します。保存されていない関係は新たに推定しません。各Featureで未保存のmetadata、外部画像だけにある情報、同一内容だが別Asset IDの暗黙の関連はExportできません。

## ファイル保護・履歴

出力は `projects/bonsai2-poc/exports/metadata/<日付>-<Export ID>/` に限定します。元画像フォルダーにsidecarを置きません。Windowsの禁止文字・予約名・path traversalを避ける名前にし、同名なら既定の **RENAME**（`_002`以降）または **SKIP**。既存ファイルを上書きしません。

各Exportに`export_manifest.json`（ID、schema版、Preset、選択ID、形式、field、件数、状態、警告、所要時間、ファイル一覧）と`snapshot.jsonl`（Export時点の全成功Assetのmetadata）を必ず保存します。後からWorkbenchのDBが変わっても、このsnapshotで内容を確認できます。共有SQLiteの追加table`metadata_exports`にJob ID、選択・option、出力先、状態、件数、警告、notes、Character名・出力名の検索文字列を保存し、Feature内HistoryとGlobal Searchから探せます。

1件失敗しても、成功したファイルを保持し状態を **PARTIAL** にします。Job取消時も既に書いたファイルを削除せず、`export_manifest.json`を **CANCELLED** として残します。全件失敗は **FAILED**。ResumeとOVERWRITEは未実装です。実行中にWorkbenchが異常停止した場合は保存済みファイルを確認してください。自動再試行はしません。

## Backup・rollback

開始前のSQLite整合backupと主要文書は `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-10-20260927-091224` にあります。コードを戻すときはB-10 commitをrevertしてWorkbenchを再起動し、追加tableと既存Exportファイルは履歴として保持するのが安全です。DBをbackupへ全面復元する場合はWorkbench停止後、現DBを別途退避し、B-10以降のJob/他Feature変更も失われる点を確認してください。通常はDB全面復元不要です。
