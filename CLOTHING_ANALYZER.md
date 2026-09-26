# Clothing Analyzer — Phase B-6

2026-09-26。衣装の構造化・保存・Prompt断片・編集準備を行う独立Feature。
画面: http://bonsai_local.net/#/clothing-analyzer （02 IMAGE / VIDEO）。

## 使い方

1. PNG/JPG/JPEG/WebPをUpload/Drop、Asset一覧/ID、Character Reference、Generation QA IDから選ぶ。Character Manager → References → Reference Qualityのカード → **Analyze Clothing**でもReferenceを引き継げる。GENERATED_RESULTも同じReference入力で扱う。
2. Character、既存Clothing State、GENERAL CLOTHING / CHARACTER CLOTHING / EDIT PREPARATIONを選択し **Create Analysis**。Use Reference / Use QA Sourceはその入力で新規Analysisを作る。作成後のSource・Character・Stateの付け替えは新規Analysisとして行う。
3. **Analyze selected image [VRAM]**は選択画像1枚だけをJob Serviceへ送る。候補JSONを確認し **Accept Vision proposals**。画像中の指示を実行せず、見える衣装のみを解析する。
4. カードを編集して **Save Analysis**。手入力のみでも使用できる。変更されたitemはUSER_DEFINED。再解析は別候補になり、採用してもUSER_DEFINEDのitem IDは保持される。別IDで同じ衣装が提案された場合は重複カードを手動整理する。
5. Characterへ登録する場合だけState名を入力して **Save as Character Clothing State**。CharacterのOverviewに表示される。Profile属性や既存Stateを書き換えない。
6. 保存済み衣装からTarget/Styleを選んで **Build Prompt** → **Copy Prompt**または**Save to Prompt Library**。衣装断片であり完全な人物Promptではない。LOCK警告も確認する。
7. カード詳細のtarget_colorを手入力して保存し、Target item → **Prepare edit / mask text**。作成されたedit_instruction / mask_instruction / preserve_instructionを確認・編集できる。
8. QA/Gateのrecord IDと対象itemを指定して **Link saved QA / Gate**。QAは既存CLOTHING issue IDも指定する。既存QA/Gateを再実行しない。

編集後はSave Analysisしてから候補採用・Prompt・State・編集準備を実行する。これらは保存済み項目を入力にする。履歴は画像プレビュー、Character、State、item数、日時、AI実行状態を表示。検索と各一覧にページ送りがある。

## Clothing Layer Model / item schema

分類は18種類:

`HEADWEAR HAIR_ACCESSORY NECK OUTERWEAR TOP INNER_TOP DRESS WAIST BOTTOM LEGWEAR FOOTWEAR GLOVES ARM_ACCESSORY JEWELRY CAPE BELT BAG OTHER`

|分類|保持する情報|
|---|---|
|識別・構造|item_id、category、name、position、layer_order|
|外観|color、secondary_color、accent_color、material、pattern、texture、shape、length、fit、decoration[]、accessories[]、condition|
|領域|body_regions[]、coverage[]|
|来歴|confidence、source、notes、material_basis、color_source|
|編集準備|recolorable（true/false/unknown）、current_color、target_color、edit_instruction、mask_instruction、preserve_instruction|
|予約|color_sample=null、bbox=null、mask_asset_id=null、segment_status=NOT_CONFIGURED|

不明な文字列/数値はnull、リストは空、分類不明はOTHER。body_regionsはhead/neck/torso/chest/waist/hips/arms/hands/legs/feet/whole_body。coverageはshoulders/thighs/ankles等を自由入力できる。itemは最大60件、layer relationは最大120件。confidenceは0–1の主観値で実測精度ではない。

layersは`{item_id, relation, related_item_id}`の配列。relationはinner/outer/over/under。存在しないIDや自己参照は拒否。完全な3D構造や自動領域対応ではない。

sourceはBONSAI_VISION / USER_DEFINED / CHARACTER_PROFILE / PROMPT / MULTI_CAPTION / UNKNOWN。素材・模様・装飾・状態は自由入力。Bonsaiのmaterial_basisは**appearance-based estimate**。組成・ブランド・製品名を断定しない。自然言語の色名と将来の決定論的color_sampleを分離し、RGB/Lab/HSV抽出は行わない。

## Ownership / persistence / API

`features/clothing_analyzer`にschema、prompting、relations、repository、service、backend、frontendを分離。中央index/app/router/navigation/searchへのFeature分岐追加なし。

- clothing_analyses: Source Asset FK、created/updated/version、構造化document_json。item、layers、外部relation snapshot、Vision候補・直近10回のraw履歴を保存。楽観的versionで同時編集を検出。
- character_clothing_states: **Character Manager所有**。Character FK、State名、作成日時、items内の色/素材/装飾、layers、reference_ids、source_asset_id、analysis_id、notes、Profile/LOCK snapshot。保存操作は新規の不変snapshot。Analysis Runと別の責任範囲。
- Characterの`clothing_public.py`からcontext/states/get_state/save_stateを提供。B-5 advanced serviceをpublic registryへ公開。
- Multi Captionの`clothing_public.py`は同じAsset IDの保存済みcaption/tagsを最大10件参照。補助情報のみで、衣装正本へ自動取り込みしない。
- Generation QA / Quality Gateは既存character_publicの保存済みsnapshotを参照。他FeatureのRepositoryへ直接アクセスしない。
- `POST /api/clothing_analyzer`: config/assets/choices/source/upload/context/create/get/save/accept/prepare/save-state/link/prompt/save-prompt/search。
- `GET /api/clothing_analyzer/asset/<id>`: Asset Service経由の画像表示。原本を書き換えず追加のpreview fileも保存しない。
- Job: `clothing_analyzer / analyze`、GPU lane、runtime=bonsai、中央Runtime Lease/取消/永続化。独自threadなし。
- Search Provider: clothing_analyzer。Feature内検索およびGlobal Search。Character/State/item/category/color/material/pattern/notes等の保存済みJSONをSQLで検索する。

## Character / LOCK / Preferred Reference

Character選択時に既存State、Clothing属性のLOCK/VARIABLE、Preferred Clothing Referenceを表示する。Profile snapshotをAnalysisに保持し、base属性は更新しない。VARIABLEの衣装は自由に整理できる。Clothing LOCKは画面・Prompt metadata・State snapshotに警告を残す。解析候補やState保存だけでLOCKを解除した扱いにはしない。

Profile/Preferred更新とState snapshot差分は再表示時に比較し、STALE理由と保存時/現在のJSONを表示。Stateの編集機能は今回設けず、別名の新規Stateとして保存する。旧Referenceのclothing自由記述は自動State化しない。

## Prompt / edit preparation

Multi Caption公開dialect一覧（Pony/SDXL/FLUX/Krea2/Generic）を再利用。ITEM/COLOR/MATERIAL/PATTERN/DECORATION/FIT/CONDITIONの7ブロックをitem ID付きで構築。AutoはPony/SDXL=tags、FLUX/Krea2/Generic=natural。StructuredはブロックJSON。色・素材・装飾・layer relationを文章へ組み立てる。

Prompt Libraryには常に新規レコードを作り、Character ID / Clothing State / Source Asset / Target / Prompt / Tags / Items snapshot / 警告をmetadataとして保存する。既存Promptを上書きしない。画像のコピーは作らずsource_asset_idを保持するため、Prompt Libraryの従来thumbnailは空の場合がある。

編集準備のtarget_colorはユーザー入力のみ。current_colorは保存済みcolorから取得。他の衣装、顔、髪、身体同一性、背景、LOCKを保持する文章を作る。mask_instructionは可視領域を人が確認するための説明。正確な境界検出ではない。

**画像編集、再着色実行、Inpaint実行、segmentation、Mask画像生成、ComfyUI実行は0。** SAM/Human parsing等の接続は予約fieldのみ。新Package/Modelは導入しない。

## QA / Gate / STALE / OFF

QAの既存CLOTHING issueをitem IDと結び付け、issue/versionをsnapshot。GateのAvoid / Retry Condition / Character LOCK / decisionをitem IDと結び付ける。別画像への誤接続を防ぐためAsset IDまたは非空の既存cached SHA一致を確認。自動region matchingやQA/Gateの再評価はしない。

Source Assetの既存DB SHAが保存時から変わればSTALE。ディスクの原本を新規hashしないため、DB未更新の外部ファイル変更は検出しない。過去の解析内容を勝手に書き換えない。

Bonsai OFFでも保存済み閲覧、手入力編集、State保存、Prompt、検索、relation参照が動作。ページを開くだけではBonsaiを起動しない。Visionは選択画像1枚を既存画像縮小処理に通し、complete_image経由で構造化JSONを要求する。保存itemsを自動上書きせず候補を保存する。エラー・取消時も既存itemsを保持する。

## 検証 / Known Limits

新規11テスト: A PNG/JPEG/WebP Upload、B fixture Vision複数item、C編集/競合/再解析保護、D–E State公開APIとCharacter所有保存、F–G VARIABLE/LOCK、H–I Pony/SDXL/FLUX/Krea2/Generic、J–K current/target/preserve/Mask文章、L–M QA/Gate、N OFF、O cached SHA/関係STALE。すべて一時DBで実施。

P回帰: Python既存86テスト、Node7テスト、legacy Character単独スクリプトが成功。実画面ではOFFでQA Source→手入力item保存→Pony Prompt→編集指示→Gate参照、CharacterからReference引き継ぎ、State欄を確認。State保存による既存Characterへの新規衣装登録は実施せず、一時DBで検証した。

実機Bonsai Visionでの服装認識精度・JSON追従品質は未検証。テストは決められたJSONを返すfixtureであり、認識精度の証明ではない。実機の不正JSONはERRORとしてrawを表示する。見えていない衣装や素材の組成は保証しない。

UIのLayer relationsはJSON、QA/GateはID指定。自動領域対応・自動State推定・自動マスクは未提供。参照中にProfile/Stateが削除された場合の高度な復旧は未提供。履歴のstatusは保存AI状態で、STALEは個別レコードを開いたときに判定する。

## Backup / rollback

- 事前コード: `e3a6635`（B-5）。B-6 branch: `codex/phase-b-6-clothing-analyzer`。
- バックアップ: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-6-20260926-002912`。SQLite整合バックアップ、config、変更前の3説明書。
- 記録: `results/phase-b-6-backup.txt`、`results/phase-b-6-data-verification.json`。47既存テーブルの全行保持。migration履歴2件追加。UI fixture Analysis1件、production Clothing State0件。元のassets/jobs/Character/Prompt/Workflow/Model行は完全一致。
- 通常rollback: 実行中Jobなしを確認しWorkbenchを正常停止 → B-6コードコミットをrevert → 再起動。追加テーブルは残し、適用済みmigration SQLや台帳を書き換えない。B-5コードは新テーブルを使用しない。
- 完全DB復元が必要な場合は、以後のユーザー追加データを別途保全し、Workbench停止中にバックアップDBを復元する。B-6の新規Analysis/State/Promptを失う可能性があるため、稼働中や無確認では実施しない。

B-7向けitem/region/coverage/relation境界は用意済み。B-7実装・画像処理は開始しない。

## Phase B-8 Color / Recolor連携

保存済みAnalysisを開き、**Open in Color / Recolor** でSourceと保存済み衣装metadataを新Featureへ渡せます。移動だけでは解析しません。Load済みのTarget Clothing itemを選択して解析します。

Segmentationがないため、CLOTHING_ITEMの既定は画像全体の補助Paletteです。衣装のみの測定とは見なしません。必要に応じ手動矩形を指定できます。AI自然言語のcolor/materialと測定RGB/HEXは別情報です。Clothing Analysis/Stateへの上書きは行いません。Hair/Clothing LOCKはRecipe側で確認します。操作は[COLOR_RECOLOR.md](COLOR_RECOLOR.md)。
