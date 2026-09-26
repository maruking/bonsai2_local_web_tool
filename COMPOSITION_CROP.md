# Composition / Crop Assistant — Phase B-7

2026-09-26。02 IMAGE / VIDEO → **Composition / Crop**。
URL: http://bonsai_local.net/#/composition-crop

構図指標、用途別Crop候補、Pixel/normalized座標、理由、Preview、手動調整、保存、Image Toolsへの引き継ぎを行う。Crop Assistant自身は画像出力を作らない。Bonsai OFFでCPU機能が使える。

## 操作手順

1. PNG/JPG/JPEG/WebPをUpload/Drop、またはAsset一覧から選択。Source typeとSource record IDで既存Asset / Character Reference / Generation QA / Clothing Analyzer / Prompt Library Referenceも選べる。Character ReferenceはCharacter→Reference→Use Reference as sourceを使う。
2. 必要ならCharacter、Prompt/Clothing/QA context IDを指定する。QA/Clothing/Referenceは同じSource Assetまたは同じ既存cached SHAの画像であることを検証する。Promptは明示metadataだけを利用する。
3. Intent、Aspect ratio、Output resolutionを指定し **CPU Analyze selected image**。1枚だけを読み込んで解析する。候補は最大4件。顔が検出できなくても使用可能。
4. 候補ボタンを切り替えるとBefore上のCrop枠とCrop Previewが更新される。枠内ドラッグで移動、右下の四角でリサイズ。数値入力→Apply bounds to previewも使える。Lock Aspect Ratioで解析時の比率を維持する。
5. Notesを入力して **Save Crop Plan**。手動変更はUSER_DEFINED / USER_ADJUSTEDとなり、自動候補と区別する。Copy saved Crop Planは保存済みJSONをコピーする。
6. **Open in Image Tools**。Source Asset、座標、target width/heightを渡す。ここではファイルコピー・画像登録・Crop Job投入を行わない。
7. Image Toolsで最終確認し、必要な場合だけ **Crop Planを実行（PNG・原寸）**。既存Image Tools CPU Crop実装を再利用し、別AssetとしてPNG出力する。元画像は保持する。目標解像度は計画値で、Resize/Upscaleを自動実行しない。

Ratio/Intentを変えて候補を作り直す場合は再度CPU Analyzeする。Crop Plan入力中のImage ToolsはCrop専用。別の操作/Uploadを行う場合は入力をクリアする。古いImage Tools Jobの結果は新しいPlanの確認画面に自動表示しない。

## 入力 / 座標 / 保存

- Uploadは24 MiB、40 MPまで。既存Assetを優先して利用する。既存Assetの再登録やモデルhash計算はしない。
- 全座標は**EXIF orientationを適用した画像**が基準。Pixelのright/bottomは排他的終端。normalizedはx/y/width/heightが0–1。
- CPUがPixelへ丸め、そのPixelからnormalizedを再算出する。ドラッグは画像内へclamp。最小Cropは各辺16 pixels。有限値・正のサイズを検証する。
- 比率固定にはPixel丸めによる約1 pixelの誤差がある。極端な比率と小さな画像で16 pixelを確保できない場合は拒否する。
- composition_runsにSource、cached SHA、metrics、context snapshot、自動候補、選択/手動Plan、Notes、作成/更新、version、analyzer_version、Vision reviewを保存する。楽観的versionで競合を検出する。過剰な別tableへの分割は行わない。

候補/Planにはcrop_id、kind、target_ratio、pixel_bounds、normalized_bounds、subject_coverage、face_coverage、headroom、四辺margin、risk_flags（code/severity/message）、reason、source、target_resolution、upscale_factorを保存する。PlanにはSource Asset、source_size、intent、run_id、lock_ratioも含む。

## 決定論的構図指標

Generation QAの`composition_public.measure_image`を通じて既存Pillow/NumPy指標と既存OpenCV Haar workerを再利用する。顔検出を再実装しない。QA Sourceに同じcached SHAの既存metricsがある場合は再利用し、QA自体を再実行・更新しない。

新規測定時のHaar入力はEXIF適用済みの一時Previewであり、処理後に破棄する。常設の新規Preview Assetは作らない。顔検出未構成/失敗は状態として記録し、Crop候補の作成は継続する。

|指標|意味・制約|
|---|---|
|Resolution / aspect|EXIF適用後の幅・高さ・比率|
|Face positions|bbox、center、area ratio、候補数。Haarによる候補で、顔認識の確定ではない|
|Subject region|透明画像はalpha前景の外接矩形。通常画像はedge extent proxy。人物segmentationではない|
|Foreground occupancy|alphaが有効な場合のみ占有率。それ以外はUNKNOWN|
|Margins / headroom|subject proxy/顔候補と画像またはCrop境界の距離。負値は切れを示す|
|Center deviation|subject/face centerの画像中央からの偏差。絶対品質scoreにはしない|
|Center of interest|顔候補→subject proxy→画像中央の順。由来を表示する|
|Empty space|低edge領域の推定と3×3区画の最小edge領域。意味的に空白とは限らない|
|Safe crop bounds|既知proxy/顔候補の外接矩形。人物の安全な切断境界を保証しない|

edge/alpha計算は最大512 pixel程度の縮小画像で実行。新規saliency/segmentation model、Mask生成、絶対構図品質scoreはない。

## 候補・用途・Aspect Presets

Preset: 1:1 / 4:3 / 3:2 / 16:9 / 9:16 / 2:3 / 3:4 / 4:5 / 21:9 / Custom。比率一覧はconfig/features/composition_crop.json。Customはwidth:height。プラットフォーム名には依存しない。

Intent: PROFILE IMAGE / PORTRAIT / FULL BODY / SOCIAL 1:1 / VERTICAL 9:16 / LANDSCAPE 16:9 / THUMBNAIL / CUSTOM。

- CENTERED: 指定比率で最大の中央Crop。
- FACE_SAFE: すべての測定顔候補と上marginが収まる場合のみ。複数顔が収まらなければ安全と表示せずMULTI_SUBJECT_RISKを出す。
- FULL_BODY_SAFE: FULL_BODY metadataとalpha foregroundがあり、その領域が収まる場合のみ。通常のedge proxyやframing文字列だけから身体のbboxを捏造しない。条件不足では出さない。
- SUBJECT_FOCUSED: measured proxyの中心へ移動。proxyが小さい場合は少し狭い候補。安全保証ではない。

Portrait/Profile/Thumbnailまたは顔寄りの明示framingはFace Safeを優先。Full BodyはFull Body Safeを優先。Bodyの位置が不明な場合はmetadataによる保守的な警告に留める。

## Context / risk

Character公開サービスからMain/Preferred Reference、framing、view angle、Profileを取得する。Crop作成時の根拠をsnapshotし、Characterへ書き戻さない。

Clothing Analyzerの保存済みbody_regions/coverage/itemsを参照。Dress/Footwear等の下側やCape/Outerwearの左右を狭めた場合にIMPORTANT_CLOTHING_CUT警告を出す。bbox/Maskなしのmetadata警告なので、実際に衣装が切れると断定しない。

QAのCOMPOSITION/FACE/BODY issueは参考表示のみ。PromptのID/version/framing/shot_typeをsnapshot。full body、cowboy shot、close-up、portrait等の明示metadataを解釈するが、任意の自由文をLLMで再解析しない。

Risk code: FACE_CUT / BODY_CUT / HEADROOM_HIGH / HEADROOM_LOW / SIDE_MARGIN_LOW / BOTTOM_MARGIN_LOW / SUBJECT_TOO_SMALL / SUBJECT_TOO_LARGE / MULTI_SUBJECT_RISK / IMPORTANT_CLOTHING_CUT / UPSCALE_REQUIRED / UNKNOWN。
Severity: INFO / LOW / MEDIUM / HIGH。Quality Gateとは独立。余白や小さい被写体は演出意図の可能性があるため、潜在的な問題として表示する。

## Output resolution / Image Tools

Native crop pixels、1024×1024、720×1280、1080×1920、1920×1080、Customを選択。targetがCropより大きい場合UPSCALE_REQUIRED、2倍以上ならLarge upscale required。targetとCropの比率が異なる場合も警告する。出力計画に留まりUpscaleは行わない。

Image Toolsは`crop_public.plan`から保存済みPlanを取得。既存Asset IDをそのまま保持し、取り込み用画像コピー・全Asset走査を行わない。明示実行時のみImage Tools所有の`apply_crop_plan` CPU Jobが既存`image_tools.cpu`を呼び出す。出力は親Sourceに関連付けた新しいPNG Asset。既存のUpload/Resize/Convert/AI操作は従来の経路を維持する。

## Optional Vision Review / Runtime

Vision ReviewのみJob Service GPU lane / runtime=bonsai / Runtime Leaseを使用。既存complete_imageを通る。Bonsaiはpreferred_candidate（既存ID）、reason、semantic_noteを返す。余白の意図・focal subject・scene balance等の説明補助。

座標の正本はCPU。未知の候補IDは拒否し、AIが返した追加座標は保存Planに採用しない。推薦があっても選択候補やPlanを自動変更しない。Review終了はreview部分だけをトランザクションで更新し、同時に編集されたPlanを保持する。エラー/取消のraw/statusを記録する。独自threadは作らない。

## Search / STALE / OFF

Feature内とGlobal Searchのproviderはcomposition_crop。Character/Intent/ratio/filename/notesを検索。履歴はSource thumbnail、date、intent、ratio、Character、選択候補、User Adjustedを表示する。

再表示時にSourceのDB cached SHAが変わっていればSTALE。Image Toolsへの引き渡し/実行もSHAの一致を確認する。新規大量hashはしないため、DBに反映されていない外部ファイル変更はSHA差分では検出できない。実行時の画像サイズも検証する。Character/Prompt/Clothing/QAのmetadata変更は当時/現在のsnapshot差分として表示する。

Bonsai OFFでCPU解析、候補、Preview、手動調整、保存、引き渡し、検索、履歴が使用できる。ページを開いてもVisionを起動しない。

## Tests / Known Limits

- 新規Python13テスト: Upload形式、CPU/顔なし、face fixture、9:16/1:1/Custom、複数顔、Full Body根拠、衣装/QA、clamp/ratio/小Crop/upscale、保存再表示、Image Tools受け渡しと隔離DBでの明示Crop、SHA STALE、OFF/Prompt、Vision座標無権限、Job/Runtime Lease解放、既存CPU処理、EXIFと既存顔worker公開adapter。
- 既存Python97テスト、Node9テスト（新規drag/resize2件を含む）、legacy Character単独script成功。
- 実画面: Bonsai OFF。既存640×480の合成QA画像→9:16→ドラッグ/リサイズ→User Adjusted保存→Image Toolsへ引き渡し。最終Pixel範囲233,48–434,405、201×357。処理ボタンは押していない。
- 実機Bonsai Visionの説明品質は未検証。Job/Leaseテストはfixtureであり、実推論品質の証明ではない。
- Haarはアニメ/横顔/遮蔽で見逃し得る。alphaも人物専用Maskではない。通常のopaque画像ではFull Body Safeを保証できない。安全条件を満たす候補がない場合は比率や手動範囲を見直す。
- Image Tools受け渡しはPNGの原寸Crop専用。target解像度へのResize/Upscaleは今回行わない。自動batch、source書換え、新package/model、segmentationは0。

## Backup / rollback

- B-6コード基点: f113b83。作業branch: codex/phase-b-7-composition-crop。
- 事前バックアップ: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-7-20260926-090558`。SQLite整合バックアップ、config、変更前説明書。
- `results/phase-b-7-data-verification.json`: 49既存テーブルの全行保持。schema_migrationsに1件追加、composition_runsにUI fixture1件追加。Asset/Job/Character/Prompt/Clothing/QA/Gate/Workflow/Modelは変更なし。
- 通常rollbackはJob完了を確認してWorkbenchを正常停止→B-7コミットをrevert→再起動。追加composition_runsは保持し、適用済みSQL/台帳を編集しない。
- DB全体の復元が必要な場合は新規Plan等の後続データを別途保全し、停止中にバックアップDBを戻す。稼働中に復元しない。

B-8へ渡すSource/region/planの境界は準備済み。B-8のColor Palette/Recolor実装は開始しない。
