# Advanced Background Remove — Phase B-9

## 目的と操作

Workbench の **02 IMAGE / VIDEO → Advanced Background Remove** で、選択した画像1枚の特性と利用可能な背景除去方法を確認し、透過PNGを新しい派生Assetとして保存します。旧 Image Tools の Background Remove には **Open Advanced Background Remove** 導線を追加しました。元画像は上書きしません。

1. PNG/JPG/JPEG/WEBPをUpload/Dropするか、Asset、Character Reference/Generated Result、保存済みQA・Clothing・Crop・ColorのSourceを選びます。Characterや関連分析を選ぶ場合、該当IDも指定します。
2. **Inspect source** で画素特性、保存済み関連情報の注意点、backendの状態、推奨方法を確認します。Crop PlanまたはColor Analysisの保存済み範囲を使うこともできます。初期値は画像全体です。
3. **Save analysis / recommendation** でsnapshotを保存します。Sourceや関連IDを変えた場合は保存し直してください。
4. **Run Recommended** または **Run Selected Backend** を押します。異なる実行engineが2〜3個AVAILABLEなら **Compare Selected** が使えます。処理は既存Job ServiceのCPU laneで行われます。
5. Original、checkerboard上の透過PNG、alpha、edge zoomを見比べ、必要なら **UNREVIEWED / PASS / REVIEW / REJECT**、notes、Preferred resultを保存します。Character用途を選んだときだけ結果Assetとの関連を保存し、既存Referenceは置換しません。
6. History / Searchからsource filename、Character、backend、状態、notesで検索・再表示できます。透過PNGは結果カードから開けます。

## Backend discoveryと推奨

Image Tools所有のモデル登録と既存workerを再利用します。現在のR4では **EXISTING_BG_REMOVE / U2Netp ONNX CPUがAVAILABLE**、BiRefNetは設定済みモデルファイルが無く **NOT_CONFIGURED**、rembgとSAMは実行adapter/modelが無いため **UNAVAILABLE**、MANUAL_ONLYは **AVAILABLE**（目視確認用、除去実行なし）です。各状態はUIにも表示されます。実行直前にも状態を照合し、変化していれば拒否します。

Pillow/NumPyで選択画像だけを縮小・解析し、既存alpha/透過境界、白・黒・単純・複雑背景、細かい輪郭、半透明、複数主体、端接触、低contrast、小さな主体を**軽量proxy**として記録します。これは意味的な髪・小物検出やmask品質判定ではありません。既存透過境界があればINSPECT_ONLY。BiRefNetがAVAILABLEで細かい輪郭または複雑背景ならそれを優先し、それ以外は利用可能なU2Netpを選びます。複雑境界・半透明・端接触などではmanual reviewを推奨します。実行可能backendがなければMANUAL_ONLYです。fallbackは別の実行engineがあればそれを選び、なければMANUAL_ONLYです。

## 出力・比較・関連情報

実行ごとに透過PNG、alpha PNG、edge zoom PNGを親Sourceに紐づく**新規派生Asset**として保存します。実行backendと状態snapshot、時間、透明画素比、matte coverage、alpha edge roughness proxy、出力SHA、Job ID、review、Preferredを保存します。数値は比較の手掛かりであり品質scoreではありません。髪の縁、半透明素材、輪郭欠け、背景残り、ハロー、小物欠損は目視で判断します。

Character、Clothing、Crop、Color、QA、Gate、Promptは既存ownerの公開読取契約または既存公開Serviceからsnapshotを取ります。Clothingの長い裾・cape・小物・lace/sheerness、QAの保存済みIssue、Gateの保存済み注意を表示します。QA/Gateは再実行せず、Prompt versionやCharacter Referenceを書き換えません。Character結果への用途づけはB-9結果内の明示的な関連であり、Character ManagerのReference登録操作とは異なります。

保存先は共有SQLiteの追加table `background_remove_runs` です。解析snapshotと複数結果をJSON、作成・更新日時と楽観versionで管理します。Sourceの**既知cached SHA**、関連snapshot、backend状態・定義、B-9設定versionが変わればSTALEを表示し、再解析前の実行を拒否します。STALE判定のための再hashは行いません。

## Bonsai / Runtime / 保護

BonsaiはこのFeatureで使用しません。Bonsai OFFのまま discovery、解析、推奨、実行、比較、保存、review、検索が動きます。既存U2NetpはCPU Jobで実行され、GPU Leaseを取りません。ComfyUIなど外部processは操作しません。処理対象は選択画像1枚だけで、一括batchはありません。新package導入、新model download、Model/Workflow scan・hashは行いません。

## 現時点の制約

- 実環境の実行可能engineはU2Netpのみ。Compareの画面と複数結果処理は実装し、異なる2 backendの一時fixtureで検証しましたが、**実モデル同士のCompareは未検証**で、現在の画面では無効です。
- MANUAL_ONLYは目視fallbackであり、手描きmask editorではありません。U2Netpも髪・半透明・小物を保証しません。
- Image Toolsの古いBackground Removeは残ります。B-9の自動採用はCharacter Referenceを変更しません。
- Region処理を選ぶと出力はその範囲のサイズです。元画像全体への貼り戻しはしません。

## Backup / rollback

開始前backup: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-9-20260926-220447`（SQLite整合backup、README/ARCHITECTURE/PHASE_B_REPORT）。コードを戻す場合はB-9 commitをrevertしてWorkbenchを再起動します。追加tableと派生Assetは履歴保全のため残してください。DB自体をbackupへ戻す場合はWorkbench停止後に現DBを別途保全し、B-9以後のJob・Asset・他Feature変更が消えることを確認してから実施してください。通常はDB復元不要です。
