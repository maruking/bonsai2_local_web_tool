# Color Palette / Recolor — Phase B-8

2026-09-26。02 IMAGE / VIDEO → **Color Palette / Recolor**。CPU専用、Bonsai OFFで利用可能。

## できること

選択画像の色測定 → Palette → 対象範囲・衣装との関連付け → Target → Recolor Recipe → 指示文・Promptの新規保存。
画像の再着色、Mask、Inpaint、ComfyUI実行、Image Toolsでの画素編集は行わない。Before / Targetは色見本。範囲プレビューは原画像の色のまま表示する。

## 操作

1. PNG / JPG / JPEG / WebPをUpload、またはAssetを選択する。Uploadは24 MiB、画像は40 MPまで。
2. Characterを選びReferenceを使う、またはSource typeと保存済みClothing / Crop / QAのrecord IDを指定できる。record IDは各画面URLの`record=`の値。衣装画面の **Open in Color / Recolor** からはSourceを引き継ぐ。移動だけでは解析しない。
3. 必要に応じCharacter、Clothing State、Clothing Analysis ID、Crop Plan run ID、QA ID、Quality Gate IDを関連付け、**Load source / context** を押す。同画像との関連を確認する。Character / Asset / Stateはページ送りに対応。
4. Scopeを選ぶ。Clothing itemを指定する場合はLoad後にTarget Clothing itemを選ぶ。
5. **Analyze selected region [CPU]** で新しい解析記録を保存。Alpha thresholdは1〜255、初期値128。
6. 各色のRole・表示名・notesを必要に応じ修正。測定RGBは保持する。Actionを`change`にした色にTarget HEX / RGB / pickerを指定。保持する色は`preserve`、対象外は`ignore`。
7. Target domain・Prompt dialect・Preserve条件を確認し、**Generate / save Recipe**。白→紺と金色→preserveを別々に設定できる。髪を対象にするときはhairのPreserveチェックを外すなど、対象と保持条件の矛盾を解消する。
8. **Copy instruction** または **Save new Prompt Library record**。既存Promptを上書きしない。Recipe入力を変えたら再生成してから保存する。

CharacterのHair / Clothing等がLOCKの場合、該当対象のRecipeは`BLOCKED_LOCK`となり指示文を出さない。今回のRecipeに限るoverrideチェックを明示した場合のみ生成できる。Character ProfileのLOCK属性自体は変更しない。VARIABLEは通常扱い。対象不明／画像全体はLOCK判定を広めに行う。

## Scopeと測定根拠

|Scope|Region source|意味|
|---|---|---|
|WHOLE_IMAGE|WHOLE_IMAGE|画像全体|
|CROP_REGION|CROP_PLAN|B-7保存済みPlanの範囲。画像を書き出さず座標だけ利用。STALE Planは拒否|
|CLOTHING_ITEM|CLOTHING_METADATA|衣装metadataとの関連。Maskがないため測定自体は画像全体の補助Palette|
|CLOTHING_ITEM＋手動矩形|MANUAL_RECT|衣装に関連するユーザー矩形。別物体の色を含む可能性あり|
|MANUAL_REGION|MANUAL_RECT|プレビュー上の矩形。ドラッグ移動、右下resize、または0〜1座標を入力してApply|

Pixel bounds / normalized boundsの両方を保存。座標はEXIF適用済み画像基準。UIのB-7公開overlayは各辺16px以上、APIは1px以上を検証する。範囲変更後のAnalyzeは新規記録になり、以前の測定は保持される。MASK sourceは将来用で今回未実装。

## 測定仕様

- PillowとNumPyだけを利用。選択ROIを最大512×512内にNEAREST縮小し、Alpha閾値以上の画素だけをMEDIANCUTで最大8色に量子化。透明画素の隠れたRGBを混ぜない。
- `pixel_ratio`は可視サンプル全体に対する割合。`sample_count`は縮小後のサンプル数で、原画像の全画素数ではない。
- 境界サンプル占有率60%以上かつ全体35%以上の色を背景候補に分離。PRIMARY / SECONDARY / ACCENTは残りの色から割当。BACKGROUNDも編集可能。物体の意味を識別する処理ではなく、単色画像は背景候補だけの場合がある。
- RGBは0〜255、HEXは`#RRGGBB`、HSVはHue度／Saturation%／Value%。CIE LabはsRGB→linear RGB→XYZ D65→Lab。画像の埋め込みICCは変換せずsRGBと仮定する。
- 色名は小さな辞書と無彩色判定の簡易候補。測定数値が正本。表示上の小数桁は計算結果であり、測色器の精度を意味しない。
- ΔEはCIE76のLabユークリッド距離。初期閾値Small <2.3、Moderate <10、それ以外Large。Hue差は最短角度[-180,180)。無彩色を含む場合`hue_defined=false`となり、Hue差に意味はない。S/V差はpercentage points、L/a/bは各座標の差。
- 設定: `config/features/color_recolor.json`。画像サイズ、サンプル上限、色数、Alpha、背景候補判定、ΔE閾値を管理する。変更は次の解析から有効。

## Recipe / 関連データ

各mappingは測定SourceとTargetのRGB/HEX/HSV/Lab、ΔE、Hue/S/V/L/a/b差分、change/preserveを持つ。Region・衣装item・Preserve luminance / texture / pattern / material appearance・保護領域・notesを保存する。Luminance等の保持は将来処理への希望条件で、今回その効果を実行・保証しない。skin protectionも指示のみ。

Pony/SDXLはタグを主とする文、FLUX/Krea2/Genericは自然文。Multi Captionの公開dialect一覧を再利用する。関連QAのCOLOR/LIGHTING/CLOTHING issueとGateのLOCK関連評価・Avoid・Retry・手動確認事項は保存snapshotを表示し、再実行・Negative再生成はしない。Dismissedもその状態を明記する。

Prompt LibraryはSource Asset / Character / Clothing State / Target item / SourceとTarget色 / Recipe / Prompt / Target model / Reference IDsをmetadata付きで新規保存。元画像の再コピーはしない。Clothing Stateへの測定色copy操作は今回追加せず、自動上書きも行わない。

## 保存・履歴・STALE

追加tableは`color_analyses`のみ。Palette・Recipe・relationsはJSONで保持し、ID・created・updated・versionを管理する。更新はversion競合を拒否。数値の直接編集を受け付けず、再測定は新しい解析記録。

履歴にthumbnail / date / Character / scope / Primary / Target / Recipe status。Character、State、色名、HEX、Target、素材、notesをAND検索し、Global SearchにもProvider登録する。

既知Source SHAの変化、Character / Clothing / State / Crop / QA / Gate snapshotの差異はSTALE。追加hash計算はしない。STALEでは新Recipe生成・Prompt保存を拒否し、現状で新しい解析を作成する。既知SHAが更新されていないファイル変更は検知できない。

## 実装境界と検証

`features/color_recolor`内にcolors / extraction / recipes / relations / repository / service / backend / frontendを分離。中央index / app / router / navigation / searchへFeature固有分岐なし。ClothingとCropのowner公開`color_public.py`、Cropの公開preview、Character / QA / Gate / Multi Caption / Prompt / Assetの既存公開契約を利用する。

CPU同期処理のためJob・Runtime Lease不要。VRAM要求なし。新package/model、AI再解析、一括解析、モデル走査/hash、画素編集はいずれも0。

一時DBテスト15件。PNG/JPEG/WebP、Alpha、背景、色空間、範囲、Crop、衣装、LOCK/VARIABLE、色保持、全dialect、新規Prompt、永続化、競合、STALE、QA/Gateを確認。既存Python110件、Node9件、legacy Character scriptも成功。実画面ではBonsai OFF、QA合成画像のPaletteとRecipe保存・再起動復元、衣装導線、矩形入力/dragを確認。

本番DBには`B-8 UI fixture only`の解析1件（合成QA画像）を追加。既存49テーブルはバックアップと全行一致。移行履歴1件以外の既存レコード変更なし。原画像の保存・Prompt新規書込等は一時DBで確認した。

## Backup / rollback

- 実装前: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-8-20260926-093554`。
- 基点commit: `2aeca4a`。ブランチ: `codex/phase-b-8-color-recolor`。
- 通常のrollbackはWorkbenchを停止し、B-8のコードcommitをrevertする。追加tableとmigration履歴は残してよい。ユーザーの未追跡ルールファイルは変更しない。
- DBを完全に戻す場合だけ、停止中に現在DBを別途保全し、上記SQLite backupを`C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`へ復元する。backup以後の追加記録は失われるため、通常はコードrollbackを優先する。稼働中にDB/WAL/SHMを置き換えない。
- 検証記録: `results/phase-b-8-preservation.json`。今後のB-9は別依頼で着手する。今回Mask backendやモデルは導入していない。
