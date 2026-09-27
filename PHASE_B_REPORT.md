# Phase B report

## Phase B-5 — Character Manager Advanced（2026-09-26）

基本スコープ成功。既存Character Managerの機能とデータを維持して拡張。生成・学習・一括解析は実行していない。

| # | 項目 | 結果 |
|---|---|---|
|1|B-5|成功。既存Feature内を拡張、基本CPUスコープを実装・検証|
|2|Overview|Main Reference、種類別件数、更新日、Profile/Coverage/Dataset/QA/Methodsを表示|
|3|Profile completeness|Defined / Missing / Unknown。品質scoreではない|
|4|Reference metadata|既存field再利用＋style/quality/sheet/lineage/関連IDs/caption/tags/sidecar|
|5|Coverage presets|General / LoRA / FaceSwap / Character Sheet。config化|
|6|Missing References|Presetごとの不足slotとLOCK付きPrepare Generation。生成は実行しない|
|7|Character Sheet|同じReferences内で管理、included views/複数slot寄与。自動分割なし|
|8|Synthetic Reference|種類badgeとCoverage内訳を保持、Originalと信頼を分離|
|9|Synthetic lineage|親Reference IDs、同じCharacterの親存在・循環を検証|
|10|Dataset distribution|view/framing/expression/clothing分布|
|11|LoRA readiness|選択済み候補のGOOD / AVAILABLE / LOW / MISSING|
|12|FaceSwap readiness|顔向き・表情のslotで評価。画像精度保証ではない|
|13|Dataset selection|用途別選択は初期OFF、Syntheticは明示opt-in時のみ、REJECT除外|
|14|QA relation|Character ID完全一致、保存QA履歴・件数・Issue/LOCK/関連情報を実表示|
|15|Quality Gate relation|保存GateのDecision/preset/reasons/user override表示。再計算0|
|16|Reference quality status|UNREVIEWED/PASS/REVIEW/REJECTを手動保存。QAから自動更新しない|
|17|Preferred References|Face Identity / Full Body / Clothing / Style。Mainと別管理|
|18|Consistency Methods|既存Methods保持、要件/Training/Reference Type/特性をPropertiesで管理、ランキングなし|
|19|Model Registry relation|location IDとcache metadata。OFFLINEはUNKNOWN、再hash/scanなし|
|20|Workflow relation|登録IDとcache snapshot。再scan/実行なし|
|21|Prompt generation|既存dialectを使うCPU 11 blocks。Scene/Action/Clothing/Expression/Camera/Reference/Method|
|22|LOCK preservation|生成時維持、衣装/表情LOCKへの上書き拒否、編集保存時のLOCK値削除を検知|
|23|VARIABLE override|衣装変更をfixtureと実UIで確認|
|24|Prompt Library save|Profile/Reference/Method/Workflow/Model関連snapshot付き新規保存。画像copyなし|
|25|Search / Filter|Character検索とGlobal Search characters providerを拡張。metadataページごとに評価|
|26|Bonsai OFF|Overview/Coverage/Dataset/QA/Prompt保存をCPUで利用可能。実画面確認|
|27|Runtime / VRAM|新GPU処理なし。既存Analyzeだけ共通Job/Leaseを維持。AI実機試験は今回未実施|
|28|大規模再解析|0|
|29|Model / image hash再計算|0。Asset IDと既知SHAだけ参照|
|30|Existing data preservation|既存45tableの旧行変更・欠落0。ID/Profile/LOCK/References/Methods/Analyses/relations保全|
|31|New package/model|0|
|32|Existing Feature regression|92テスト＋既存Character検証スクリプト成功。DB integrity ok / FK違反0|
|33|Known Issues|metadata依存のReadiness、実AI精度未評価、Sheet分割/Export/学習/生成実行なし。Advanced新規Promptは参照ID保存で画像thumbnail複製なし|
|34|Phase B次工程開始可能か|手動Reference整備・選択・Prompt準備を行う基盤あり。自動品質保証/学習実行は別途検証が必要。次工程未着手|
|35|Backup / rollback|開始4b1dfcf。C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-5-20260925-235941。追加schema、現状退避後の復元手順を記載|

TEST A/B/C/F/I/J/L/M/Nを実UI/APIで確認。D/E/G/H/Kと不正lineage/競合/関連付けは隔離DB fixtureで確認。Oは関連回帰。実UI確認Prompt `b7f5ba93268b4891b7cac4c6581af364` を新規追加し、既存Promptを上書きしていない。Asset・Job件数は不変。詳細：[CHARACTER_MANAGER.md](CHARACTER_MANAGER.md)。

## Phase B-4 — Negative / Quality Gate（2026-09-25）

基本スコープ成功。任意のBonsai文章改善は省略し、CPUルール・保存・検索・Copyを提供。B-3の既存QAとB-2の既存実装を保全。次Phaseへは進んでいない。

| # | 項目 | 結果 |
|---|---|---|
|1|B-4|成功。独立Feature、基本CPUスコープの実装・検証・再起動完了|
|2|Gate Decision|PASS / REVIEW / RETRY / BLOCK。ルール候補と最終判定・根拠を分離|
|3|Source Trust|configのHIGH / MEDIUM / ADVISORY / AUTHORITATIVE / LOW。統合scoreなし|
|4|Dismiss handling|Dismissedを判定と全候補から除外、履歴表示だけ保持|
|5|User override|Severity override優先。Gate user > QA user > rule。編集version競合確認|
|6|Negative generation|観測カテゴリに対応する候補のみ。Issue ID/category/severity/source/reason保持|
|7|Avoid generation|自然文テンプレートと明示LOCK/Prompt制約。候補であり不一致確定ではない|
|8|Model dialect|Multi Caption既存VARIANTSを公開契約で再利用。Pony/SDXL Negative、FLUX/Krea2/Generic Avoid|
|9|Character LOCK|保存LOCK ID/valueから条件生成。VARIABLE/不明LOCK除外。Strictでは修正順を優先|
|10|Prompt constraint|保存本文/ID/versionを保持した手動確認条件。AIの推測で条件を発明しない|
|11|Retry Conditions|technical / character_lock / prompt_constraint schema。計測閾値と手動確認を区別|
|12|Regeneration Guidance|カテゴリ別手動修正案、HIGH/MEDIUM/LOWの修正Priority|
|13|Auto Retry Eligibility|信頼できる計測条件・confidence・RETRY・手動確認不要の場合のみtrue。自動実行0|
|14|Manual Review Required|Vision-only、identity、手、Prompt intent、比較条件競合、未完QAを明示|
|15|Gate Package|構造化Package保存・Copy実UI成功。原根拠、条件、関連IDs、各version/stateを保持|
|16|QA relation|保存QAを唯一の入力とし、Open Quality GateからIDを渡す。実画面確認|
|17|STALE detection|QA version＋JSON hash、ルールhash。CURRENT / STALE / SOURCE_UNAVAILABLEをfixture確認|
|18|Prompt Library integration|Copyのみ。既存Prompt書込・自動上書き0|
|19|Search|ページ付き履歴検索＋quality_gate Global Search Provider|
|20|History|thumbnail/date/QA・Gate判定/HIGH・MEDIUM件数/Character・Model・Workflow。実保存・再表示確認|
|21|Bonsai OFF|Preview・保存・上書き・Copyを実画面確認|
|22|Optional Bonsai refinement|今回は未実装。必須依存にしない|
|23|Runtime / VRAM|B-4は同期CPUのみ。新Job・Leaseなし。実状態Bonsai OFF / Lease 0|
|24|Image再解析|0。B-3保存済みmetrics/issues/thumbnailを利用|
|25|Model/Workflow hash/scan|0。hash計算はQA snapshotとルールJSONだけ|
|26|新package/model|0|
|27|Existing Feature regression|計87テスト成功。既存44tableの旧行変更・欠落0、B-2既存コード差分0|
|28|Known Issues|テンプレート提案、自由文矛盾判定なし、B-3実機Vision精度未評価を継承。任意AI文章改善・自動Retryなし|
|29|B-3 Accuracy Improvementへ戻る必要性|B-4基本機能の前提としては不要。実用的なidentity/手/OCR品質や自動化を進める前に別途精度検証が必要|
|30|次Phase開始可能か|手動確認を前提としたPackage連携へ進める基盤あり。自動品質保証は未評価。今回は次Phase未着手で停止|
|31|Backup / rollback|開始8a5baff。C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-4-20260925-233947。コードrevertを優先し、DB復元は現状退避後のみ|

TEST A/K/M：実UI。B〜J/L：隔離DBのsynthetic fixtures。N：任意refinement未実装のため対象外。O：関連回帰試験。UI保存Gateは `f1f7dc860fe54073a652801e3e19c815`、元QAは `6caa9b1a368b403998d97c7430de5feb`。BLOCK→REVIEW、再読み込み、Package Copyを確認。原画像・QA・Prompt・Character・Workflow・Model・Job変更0。DB integrity ok / FK違反0。

使い方・ルール・制限・復元手順：[QUALITY_GATE.md](QUALITY_GATE.md)。

## Phase B-3 — Generation QA（2026-09-25）

B-2はユーザー指示により保留。既存実装を保持し、そのコードは変更していない。B-3を独立Featureとして実装。総合判定は部分成功。B-4には進んでいない。

| # | 項目 | 結果 |
|---|---|---|
|1|B-3|部分成功。CPU/UI/保存確認、Vision実機QAは未検証|
|2|Technical QA|解像度・比率・bytes・alpha・blur proxy・輝度/contrast・白黒比率・edge density。圧縮/over-sharpen専用判定は未実装|
|3|Face detection|既存OpenCV Haar CPU。実fixture実行成功、bbox/顔面積/raw weight対応。精度評価は未実施|
|4|Identity comparison|NOT_CONFIGURED。similarityを捏造しない|
|5|Character LOCK comparison|snapshot＋明示LOCK IDのみ差分受理。VARIABLE除外fixture通過|
|6|Prompt comparison|ID/version/本文等snapshot、比較経路fixture確認。実UI保存確認|
|7|Bonsai Vision QA|Structured JSON、raw保存、失敗時CPU保全。実機はGPU保護により未実施|
|8|Issue taxonomy|15カテゴリ、region、将来bbox/mask/negative/avoid/retry欄|
|9|Severity|INFO / LOW / MEDIUM / HIGH。元値とoverrideを分離|
|10|Confidence/source|実測・AI observation・USER_RULEを区別。Haar confidenceは未較正のためnull|
|11|PASS/REVIEW/RETRY|candidateと手動Decisionを分離。総合品質点なし|
|12|Suggested Fix|局所再生成・reference・crop等の手動提案。自動実行なし|
|13|User override|Dismissed、Severity、RETRY→REVIEW、Notesの保存を実UI確認|
|14|Persistence|2追加table、Run/context/metrics/issues/raw AI/versionsを保持|
|15|Search|QA履歴検索＋generation_qa Global Search Provider|
|16|Character relation|ID、Reference IDs、LOCK/VARIABLE snapshot、参照preview|
|17|Prompt relation|Record ID、Version、Prompt、Model Type、metadata/reference snapshot|
|18|Workflow relation|cached ID/hash snapshotの公開契約を実API確認。再scanなし|
|19|Model relation|location/logical ID、filename、既知hashのみ。未取得hashを再計算しない|
|20|Bonsai OFF|CPU計測・顔候補・Context・保存/検索・履歴可能。実画面確認|
|21|Runtime/VRAM|CPU/GPU Jobを分離、VisionのみLease。共通Lease回帰通過、実Vision後releaseは未検証|
|22|Source画像変更|0。選択fixtureの保存bytes一致、既存Asset hashを使用|
|23|Model/Workflow/Prompt変更|0。Character Referenceも変更なし。既存DB業務行保持|
|24|大規模hash/scan|実施なし。選択画像だけQA|
|25|新package/model|0。既存ComfyUI venv/cascade再利用|
|26|既存Feature回帰|関連70テスト通過。B-2既存コード差分0|
|27|Known Issues|Vision実機未検証、Haar検出限界、Identity/OCR/Hands/CLIP/SAM未設定、Context上限あり|
|28|B-4開始可能か|Issue/source/overrideとnegative/avoid/retryの拡張欄を用意。本格Quality Gateは未実装、B-4未着手|
|29|Backup/rollback|開始前3c31504、C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-3-20260925-230645。現在データ退避後の復元手順を文書化|

TEST A/B/D/F/H/I/J/LをUI/APIまたはfixtureで確認。C/E/GはVision fixture、Kは共通Jobs/Runtime試験までで実Vision実行は未検証。Mは関連70件の回帰試験。詳細・使い方・制限: [GENERATION_QA.md](GENERATION_QA.md)。

保全比較は42tableすべてで既存行の変更・欠落0。DB integrity ok、FK違反0。QA用Asset2件とCPU Job1件等を追加。モデル・Workflow走査なし。

B-1の記録は[PHASE_A_REPORT.md](PHASE_A_REPORT.md)、仕様は[MULTI_CAPTION.md](MULTI_CAPTION.md)。

## Phase B-2 — Workflow Analyzer（2026-09-25）

独立Featureを04 COMFYUIへ追加し、Workbench再起動まで実施。判定は部分成功。原本編集0、新package0、一括AI解析0。Phase B-3は未着手。

| # | 項目 | 結果 |
|---|---|---|
|1|全体|部分成功。CPU/UI基盤は確認、Bonsai実機説明は未検証、内包Subgraph未展開|
|2|Structure Analyzer|既存Parser＋選択1件の構造化Package。CPU実行・保存確認|
|3|Node Group|16役割の明示type分類、該当しないNodeはUNKNOWN|
|4|Parameter extraction|API primitive、既知UI widget schema。KSampler Steps/CFG/Denoise fixture確認。Unknownを補完しない|
|5|Model Registry|公開Serviceでcached照合、R4/SB/GD表示。実対象はSTORAGE_OFFLINEを維持|
|6|Custom Node|Type / Count / Known role / UNKNOWN。installed状態の調査なし|
|7|Potential Issues|既知必須入力・型・孤立・重複loader・高負荷候補等。確定Errorと断定しない|
|8|Bonsai explanation|A〜Jを指定、構造化Packageのみ。実機はGPU保護により未検証|
|9|Ask Workflow|単一解析Context＋質問、専用履歴。隔離fixture確認|
|10|Suggested Experiments|steps/denoise小変更案と一般的理由。AI説明内の案も表示可能|
|11|Copy Change Plan|Node ID / Parameter / Current / Suggested / Reasonを実UIで確認|
|12|Persistence|3追加table、hash/version/package/AI/model/context/notes保存|
|13|STALE|原本SHA256変更fixtureでSTALE、過去解析維持。参照不能はSOURCE_UNAVAILABLE|
|14|Bonsai OFF|構造解析・保存・閲覧・Notes・Copy可能、実画面確認|
|15|VRAM / Lease|明示AI Jobのみ共通GPU lane / Lease。Auto Unload policy維持。実AI取得・解放試験は未実施|
|16|原本変更|0。選択実ファイルhash一致、fixture原本bytes一致。全原本再hashなし|
|17|一括AI解析|実施なし。AIへの全Workflow投入なし|
|18|既存Feature回帰|関連69テスト通過。Workflow / Models / Multi Caption / Data / Jobs / Runtime / Frontendを対象|
|19|新package|0、モデルdownload0|
|20|Known Issues|内包Subgraph未展開、未知widget意味不明、AI実機未検証、context省略・上限あり|
|21|B-3開始可能か|次Phaseの設計基盤は用意済み。全Workflow対応/AI品質保証済みとはしない。B-3は開始していない|
|22|Backup / rollback|開始前ce85ab3、C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-2-20260925-201746。現時点データ退避後に復元する手順を文書化|

TEST A/B/C/D/E/F/I/J/KをUIまたはfixtureで確認。G/Hはcompletion fixtureによる経路確認までで、Bonsai実機は未検証。Lは関連69件の回帰試験。GPU保護を回避せず、ComfyUIは停止していない。

Library詳細表示時の既存auto-refreshによる新規Workflow3件の索引追加、モデル参照数更新を保全比較から区別した。DB integrity ok、FK違反0。使い方・制限・復元手順: [WORKFLOW_ANALYZER.md](WORKFLOW_ANALYZER.md)。
# Phase B-6 completion report — 2026-09-26

|#|報告項目|結果|
|---|---|---|
|1|B-6結果|実装・規定fixture・CPU UI検証は成功。実機Bonsai Visionの認識品質は未検証|
|2|Clothing decomposition|複数item、未知null、候補確認→編集→保存|
|3|Categories|18分類（HEADWEAR〜OTHER）|
|4|Material|自由入力、AIはappearance-based estimate。組成/ブランドの断定なし|
|5|Color|primary/secondary/accent、自然言語sourceと将来sampleを分離|
|6|Pattern|自由入力・未知null|
|7|Decoration|itemごとの独立配列|
|8|Layer relation|inner/outer/over/under、item ID参照と検証|
|9|Body region|11領域、複数指定、coverageは細部自由記述|
|10|Condition|自由入力。normal/open/wet等を保持可能|
|11|Character relation|公開context、Reference/Generated Result入力、Analyze Clothing導線|
|12|Clothing State|Character所有の別テーブル、明示操作のみ新規snapshot保存。実書込は一時DBで検証|
|13|LOCK / VARIABLE|VARIABLE編集可、Clothing LOCK警告、元Profileは不変|
|14|Prompt variants|5 dialect、Tag/Natural/Structured、7ブロック|
|15|Recolor preparation|current/target/recolorable。targetはユーザー指定のみ|
|16|Inpaint preparation|edit/preserve文章。実行なし|
|17|Mask instruction|可視衣装の文章指示。bbox/mask予約のみ|
|18|QA relation|同じ画像の既存CLOTHING issueとitemを明示リンク|
|19|Quality Gate relation|Avoid/Retry/LOCK/decisionの保存時snapshot|
|20|Prompt Library|新規Prompt保存、Character/State/Asset/Target/Tags/items snapshot|
|21|Multi Caption reuse|同一Asset IDの保存済み最大10件、補助参照。再実行0|
|22|Search|Feature内およびGlobal Search、履歴・ページ送り|
|23|Persistence|Analysis JSON/version、Character-owned State、Job永続化|
|24|STALE|cached SHA/Profile/State比較。保存時と現在の差分表示|
|25|Bonsai OFF|実画面で閲覧・編集・Prompt・編集準備・Gateリンクを確認|
|26|Runtime / VRAM|既存Job Service GPU lane / Runtime Lease。実機Vision実行0、認識品質未検証|
|27|Batch analysis|0|
|28|Segmentation / mask generation|0|
|29|Large scan/hash|0。既存DB SHAのみ利用。新規Uploadの通常Asset登録は別|
|30|Existing data preservation|47既存テーブルの全行保持。migration2件追加、Analysis UI fixture1件、production State0件|
|31|New package/model|0|
|32|Regression|新規Python11、既存Python86、Node7、legacy Character単独script成功。Alias画面とReference導線を確認|
|33|Known Issues|実機Vision品質未検証。LayerはJSON、QA/GateはID手入力、自動領域対応なし。DB未更新の外部画像変更はSTALE検知不可|
|34|B-7 readiness|item/region/coverageと公開境界は利用可能。B-7作業は開始せず停止|
|35|Backup / rollback|phase-b-6-20260926-002912。B-5 base e3a6635、追加schema保持のコードrevert。詳細はClothing説明書|

詳細・操作手順: [CLOTHING_ANALYZER.md](CLOTHING_ANALYZER.md)。検証fixtureは実画像の服装認識成功を意味しない。既存Characterへの衣装登録や既存Promptの上書きは行っていない。
# Phase B-7 completion report — 2026-09-26

|#|報告項目|結果|
|---|---|---|
|1|B-7結果|実装・CPU UI・規定fixture検証は成功。実機Vision Reviewの説明品質は未検証|
|2|CPU composition analysis|Pillow/NumPyと既存QA指標。選択1画像のみ|
|3|Face positions|既存Haar公開adapterまたは同SHAのQA保存値。bbox/center/area/count|
|4|Subject region|alpha foregroundまたはedge extent proxy。segmentationなし|
|5|Margin metrics|四辺余白、中心偏差、低edge空白推定。根拠不明はUNKNOWN|
|6|Headroom|顔候補から計算。過多/不足は潜在的問題として表示|
|7|Aspect presets|1:1/4:3/3:2/16:9/9:16/2:3/3:4/4:5/21:9/Custom|
|8|Crop candidates|Centered/Face Safe/Full Body Safe/Subject Focused、最大4件|
|9|Face Safe|全検出顔と上marginが収まる場合のみ。複数顔が収まらなければ警告|
|10|Full Body Safe|Full Body metadata＋alpha領域があり収まる場合のみ。情報不足では生成しない|
|11|Clothing relation|保存済み衣装region/coverageから裾・左右の保守的警告|
|12|Character relation|Main/Preferred、framing/view angleのsnapshot。既存Reference変更0|
|13|Prompt relation|Reference入力とID/version/明示framing/shot_type。書戻し0|
|14|QA relation|同画像のCOMPOSITION/FACE/BODY issue表示。QA再実行0|
|15|Preview|Before overlay＋Crop Preview。Canvas表示のみ|
|16|User adjustment|実画面でdrag/右下resize→USER_ADJUSTED保存|
|17|Ratio lock|9:16固定をUI/Node/Pythonで検証。Pixel丸め誤差あり|
|18|Pixel / normalized bounds|両方保存。EXIF適用、clamp、各辺16px以上、有限値検証|
|19|Target resolution|Native/1024²/720×1280/1080×1920/1920×1080/Custom。計画のみ|
|20|Upscale warning|必要倍率とUPSCALE_REQUIRED、2倍以上Large upscale required|
|21|Image Tools integration|Source＋233,48 / 201×357px＋target引継ぎを実画面確認。最終実行前で停止|
|22|Crop Plan persistence|composition_runs JSON/version、候補・選択・調整・理由・context|
|23|Search / History|Feature内とGlobal Search。thumbnail/date/intent/ratio/Character/adjusted|
|24|STALE|既存cached SHA、metadata snapshot差分。STALE Sourceの適用は拒否|
|25|Bonsai OFF|CPU Analyze/Preview/保存/Image Tools引継ぎを実画面で確認|
|26|Vision Review|既存候補ID/説明のみ。AI座標は採用せずPlan不変。実機品質未検証|
|27|Runtime / VRAM|既存GPU Job/Runtime Lease、fixtureで取得/解放を検証|
|28|Auto crop execution|0。production Crop実行0。隔離fixtureで明示実行のみ検証|
|29|Batch analysis|0|
|30|Large scan/hash|0。既存DB SHAのみ利用|
|31|Source file changes|0。49既存テーブル全行保持。既存Asset/Job等も完全一致|
|32|New package/model|0|
|33|Existing Feature regression|新規Python13＋既存Python97＋Node9＋legacy Character script成功|
|34|Known Issues|Haar/edge/alphaは候補・proxy。opaque画像のFull Body保証なし。Vision実機品質未検証。Image Toolsは原寸PNG Cropのみ|
|35|B-8 readiness|Source/region/plan境界を利用可能。B-8実装には進まず停止|
|36|Backup / rollback|phase-b-7-20260926-090558、基点f113b83。追加schema保持のコードrevert。詳細は専用説明書|

操作・座標仕様・制約・rollback: [COMPOSITION_CROP.md](COMPOSITION_CROP.md)。UI fixtureの保存Plan1件とmigration履歴1件のみ追加し、既存画像/Character/Prompt/Clothing/QA/Gate/Workflow/Modelを書き換えていない。

# Phase B-8 — Color Palette / Recolor (2026-09-26)

実装・最小検証・Workbench再起動を完了。CPUのみ、Bonsai OFF。B-9には着手しない。操作と制約は[COLOR_RECOLOR.md](COLOR_RECOLOR.md)。

|#|項目|結果|
|---|---|---|
|1|Implementation result|独立Feature追加。20 Features。中央分岐追加なし|
|2|Palette extraction|Pillow/NumPy、最大512px、最大8色、透明除外、閾値設定|
|3|Palette roles|PRIMARY / SECONDARY / ACCENT / BACKGROUND / UNKNOWN、編集可|
|4|Background candidate|境界と占有率で候補分離。白背景80.66%の実画面確認|
|5|RGB|0〜255とHEX、測定値保持|
|6|HSV|Hue度、S/V%。無彩色のHue差はundefined flag|
|7|Lab|sRGB D65→Lab。既知白/黒/赤の数値テスト|
|8|Color names|小規模辞書＋無彩色判定。編集可、数値が正本|
|9|Region analysis|全体/手動矩形。Pixelとnormalized bounds保存|
|10|Crop Plan relation|B-7公開契約の保存範囲、STALE拒否。切出し画像保存0|
|11|Clothing item relation|metadataと測定を分離。Maskなし全体補助/手動矩形を明記|
|12|Character relation|Profile/Reference/State snapshot参照|
|13|LOCK / VARIABLE|LOCKは指示を抑止し明示overrideのみ。VARIABLE通常扱い。Profile変更0|
|14|Target color|HEX / RGB / picker、Source/Target swatch|
|15|ΔE|CIE76。Small/Moderate/Large閾値config。白→navy約118.392|
|16|Hue shift|最短角度[-180,180)、無彩色は意味なしとflag|
|17|Saturation / Lightness|S/V差、L*/a*/b*差を保存表示|
|18|Preserve luminance|初期true、陰影/皺の保持指示|
|19|Preserve texture|初期true、質感/素材外観の保持指定|
|20|Preserve pattern|初期true、刺繍/レース/柄/print保持|
|21|Preserve region|face/skin/hair/background/accessories/other clothing。対象との矛盾拒否|
|22|Recolor Recipe|色ごとchange/preserve、白→navy＋gold保持をテスト|
|23|Prompt variants|Multi Caption公開dialect再利用。Pony/SDXLタグ、FLUX/Krea2/Generic自然文|
|24|QA relation|保存済みCOLOR/LIGHTING/CLOTHINGを状態付き表示。再実行0|
|25|Quality Gate relation|保存済みLOCK関連package/Avoid/Retry/REVIEW等を参照。Negative再生成0|
|26|Prompt Library|metadata付き新規保存を一時DB検証。既存Prompt変更0|
|27|Search / History|Global Provider＋履歴。Character/State/色名/HEX/Target/素材/notes|
|28|Persistence|color_analyses JSON、created/updated/version、楽観競合検知。UI再起動復元確認|
|29|STALE|既知Source SHA、Character/Clothing/State/Crop/QA/Gate snapshot差。大規模hashなし|
|30|Bonsai OFF|実画面で分析/保存/Recipe/比較/復元を確認|
|31|Runtime / VRAM|同期CPU。Lease0。画面GPU使用約2.0〜2.2GBは既存外部使用で、本FeatureのGPU処理なし|
|32|Pixel recolor execution|0|
|33|Mask generation|0|
|34|Batch analysis|0|
|35|Large scan/hash|0|
|36|Existing data preservation|既存49テーブル全行一致。schema_migrations追加1件。新規Color fixture1件|
|37|New package/model|0|
|38|Existing Feature regression|新規15件＋既存Python110件成功。Node9件＋legacy Character script成功。UI衣装導線/矩形/Recipeも確認|
|39|Known Issues|ICC変換なしsRGB仮定、背景は候補、衣装Maskなし、色名簡易。実再着色/精密測色/全Palette比較は対象外|
|40|B-9 readiness|Source/ROI/Recipe境界は利用可能。Mask backend選定等はB-9の別作業。今回は未着手|
|41|Backup / rollback|phase-b-8-20260926-093554、基点2aeca4a。追加schema保持のコードrevertを推奨。詳細は専用説明書|

検証A〜S対応: A/B/C/D=Upload/Alpha/背景/色空間、E/F=白→navyと決定論的色差、G/H/I=手動/Crop/衣装、J/K/L=Clothing LOCK/VARIABLE/Hair LOCK、M=gold保持、N/O=全dialect、P/Q=保存/STALE、R=実画面Bonsai OFF、S=既存回帰。全て一時テストまたは既存の合成QA画像だけで確認。原画像・Character・State・Prompt・Workflow・Modelの上書きなし。

# Phase B-9 — Advanced Background Remove (2026-09-26)

判定は**部分成功**。U2Netpによる実画像1枚の透過PNG生成・保存・review・Character関連をBonsai OFFの実画面で確認した。複数backendのCompare処理は一時fixtureで確認したが、実環境は実行可能engineが1つのため実モデル間比較は未検証。詳細は[ADVANCED_BACKGROUND_REMOVE.md](ADVANCED_BACKGROUND_REMOVE.md)。

|#|報告項目|結果|
|---|---|---|
|1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足|
|2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABLEを表示。実行直前にも照合|
|3|Available backends|EXISTING_BG_REMOVE=U2Netp ONNX CPU AVAILABLE、MANUAL_ONLY AVAILABLE（除去実行なし）。BiRefNet NOT_CONFIGURED、rembg/SAM UNAVAILABLE|
|4|Image characteristic analysis|既存alpha、境界色・複雑さ、細いedge、半透明、複数主体、端接触、低contrast、小さい占有率を選択画像の縮小画素からproxy算出|
|5|Recommendation engine|既存透過ならINSPECT_ONLY、利用可能BiRefNetは細いedge/複雑背景で優先、通常はU2Netp。fallback/manual review理由を保存|
|6|Execution flow|Run Recommended/Selected/Compare。共通CPU Job→既存worker→新規派生Asset。Run Selectedは実画像で完走|
|7|Compare results|2〜3個の異なるAVAILABLE engineのみ受付。2 backend一時fixtureで2結果・Preferred保存を確認。実環境のCompareは無効|
|8|Alpha / preview|Original、checkerboard、透過PNG、alpha、edge zoom。透明率80.2%、matte19.2%の実結果を画面確認|
|9|Quality review|UNREVIEWED/PASS/REVIEW/REJECTとnotes/Preferredを楽観version保存。実画面でREVIEWとPreferred保存|
|10|Character relation|実結果をPrincessへclean reference用途で明示関連。既存Referenceの自動置換0|
|11|Clothing relation|保存済み衣装snapshotと長い裾/cape/小物/lace・半透明の注意を読取り表示。衣装レコード変更0|
|12|Crop relation|保存済みCrop PlanのROI選択に対応。全体画像を初期値とし、STALE Planは拒否|
|13|Generation QA relation|保存済みQA Source/Issueを関連付け、BACKGROUND/ALPHA等の注意を表示。QA再実行0|
|14|Quality Gate relation|保存済みDecision/package注意を関連表示。Gate再生成0|
|15|Search / History|Feature内とGlobal Search Provider。thumbnail/date/backend/status/Character/source、filename/notes等で検索|
|16|Persistence|`background_remove_runs`追加。source/既知SHA/context/特性/推奨/backend snapshot/結果Asset・SHA/metrics/review/versionを保存|
|17|STALE|既知source SHA、関連snapshot、backend定義・状態、Feature versionの変化を検出。再hashなし|
|18|Bonsai OFF|discovery/解析/推奨/実行/保存/review/searchを実画面確認。Bonsai起動なし|
|19|Runtime / VRAM|既存Job Service CPU lane、GPU Lease 0。U2Netp worker終了確認。外部GPU使用約1.7〜2.2GBは本Featureの使用量ではない|
|20|元画像変更|0。実元Assetを上書きせず、一時テストは元bytes一致。backup比で既存DB全行保持|
|21|batch処理|0。Jobは選択画像1枚のみ|
|22|大量hash / scan|0。既知SHAを参照し、モデルファイル再hashや大量scanなし|
|23|新package / 新model|0。BiRefNet/rembg/SAMを導入しない|
|24|既存Feature回帰|最終変更後の関連Python111件成功。先行検証でPython121件、Node9件、legacy Character script成功|
|25|Known Issues|実backend間Compare未検証。画素proxyは髪・小物・mask品質の保証なし。MANUAL_ONLYは目視用でmask editorなし。ROI出力は範囲サイズ|
|26|B-10 Batch Metadata Export開始可能か|構成上は可能。B-9の実Compare未検証は記録し、B-10へは今回着手しない|
|27|Backup / rollback|`C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-9-20260926-220447`。Workbench停止後、コードrevert＋再起動。追加table/Assetは履歴保全し通常DB復元不要|

テストA〜L: AはPNG/JPEG/WEBP upload・Bはbackend状態・C/Dは単純背景/細edge推奨・Eは実U2Netp透過出力・Fは2 backend一時fixture・G/Hはreview/Character非破壊・IはBonsai OFF実画面・Jは元bytes保持・KはHistory/Search再表示・Lは関連回帰で確認。実画面fixtureは既存B-3合成QA画像を使い、追加したのはB-9 run 1件、派生Asset 3件、CPU Job 1件。backupの共有SQLite 51既存tableを全行比較し、既存行の欠落/変更0。追加行はschema_migrations 1、assets 3、asset_relations 3、jobs 1、job_events 9、job_outputs 3、および新table `background_remove_runs` のみ。

# Phase B-10 — Batch Metadata Export (2026-09-27)

判定 **成功**。03 LIBRARYにMetadata Exportを追加し、実Workbenchで1 Asset JSON、明示選択5 AssetのJSON/JSONL/TXT/CSVを保存。学習用Reference2件のDry RunではLoRA include OFFを検出し、実ファイル0。元Asset・Feature recordは読取りのみ。操作・制約は[METADATA_EXPORT.md](METADATA_EXPORT.md)。

|#|報告項目|結果|
|---|---|---|
|1|B-10判定|成功。実ファイル・履歴・再表示、Bonsai OFFで確認|
|2|Asset selection|共有Asset Serviceのbounded DB検索、明示checkbox|
|3|Batch selection|複数ページをまたぐ選択保持。1〜100件、重複ID拒否。全件自動選択なし|
|4|General Archive|保存済み全sectionを初期fieldに設定|
|5|Training Dataset|Tags/Character/Caption。Character ReferenceのLoRA選択と品質を強制|
|6|Prompt Dataset|Prompt/Tags/Character/Workflow/Model/Caption|
|7|QA Audit|Character/Workflow/Model/QA/Gate|
|8|JSON|1 Assetに1 sidecar。実画像1件と5件batch確認|
|9|JSONL|`manifest.jsonl`、1行/Asset。実5行確認|
|10|TXT|TAGS/CAPTION/PROMPT/PROMPT_NEGATIVE。実batchでsidecar生成。内容なしは空ファイルを作らず警告|
|11|CSV|`manifest.csv`、1行/Asset＋header。実5行確認|
|12|Common metadata schema|`maru.metadata` version `1.0`、共通Source/section envelope。欠落はnull|
|13|Provenance|source_feature/record_id/version/snapshot_time/stateをsectionごとに保存|
|14|Asset metadata|ID/name/ext/MIME/size/既知SHA/created/kind/parent/source/root ID/相対path。再hashなし|
|15|Prompt metadata|明示関係IDの保存済みPrompt/Negative/Tags/Notes等。QA画像の実Exportで確認|
|16|Character metadata|登録Reference/Profile LOCK・VARIABLE/Advanced metadata、または保存済みcontext snapshot。実Reference2件確認|
|17|Clothing metadata|保存済みitems/state/layers等。QA画像の実Exportで確認|
|18|Workflow metadata|明示IDのcached name/SHA/type/category/model references。Owner契約。原Workflow読込なし|
|19|Model metadata|明示IDのcached logical ID/file/type/family/storage/SHA/size/availability。Owner契約。hashなし|
|20|Multi Caption metadata|同Asset最新保存Runのengine/raw/normalized/outputs/tags。実Caption SourceをExport|
|21|Generation QA metadata|保存済みDecision/metrics/issues/override/notes。実QA画像で確認|
|22|Quality Gate metadata|同AssetのQA ID経由で保存Gate Decision/package/rule version取得。実QA画像で確認|
|23|Crop metadata|保存済みIntent/ratio/plan/範囲/target等。実QA画像で確認|
|24|Color metadata|保存済みPalette/region/recipe。実QA画像で確認|
|25|Background Remove metadata|保存済みbackend/出力/metrics/review/推奨。Sourceと派生出力IDに対応|
|26|Dataset selection policy|Include LoRA OFF、REJECT、未登録ReferenceはTrainingから除外|
|27|Synthetic policy|Reference側Include SyntheticとExport側明示ONの両方が必要|
|28|Dry Run|出力予定数・先・警告を計算、ファイル0。実Reference2件は対象0|
|29|Collision policy|Windows安全名、RENAME既定/SKIP、排他作成で上書きなし。一時fixtureで同名5件|
|30|Manifest|全体`export_manifest.json`＋常時`snapshot.jsonl`。結果と実行時snapshotを保持|
|31|Job / Progress|共通I/O Job、Completed/Skipped/Failed。実1件/5件成功、GPU Leaseなし|
|32|Partial failure|一時fixtureで1件失敗・4件成功、PARTIALと成功file保持|
|33|Cancel|一時fixtureで2件書いた後に取消、CANCELLED manifestと既存file保持|
|34|Search / History|Feature内＋Global Search。Preset/形式/Character名/出力名/notes等、実履歴2件を表示|
|35|Bonsai calls|0|
|36|Runtime Lease|0|
|37|Re-analysis|0。Caption/QA/Gate/Clothing/Crop/Color/BGを実行しない|
|38|Large scan/hash|0。DBの限定取得・既知SHAのみ|
|39|Source data changes|0。開始前の52既存tableを全行比較し、欠落・変更0。DB integrity ok、FK違反0|
|40|New package/model|0|
|41|Existing Feature regression|Python 132件、JavaScript 9件成功。B-10、Frontend、Data/Jobs、関連Featureを対象|
|42|Known Issues|暗黙の関係は補完しない。Trainingは登録済みReference以外を除外。既存B-10初期2履歴のCharacter/出力名検索文字列は追加前のため空。Resumeなし|
|43|B-11 readiness|開始可能。今回はB-11へ着手しない|
|44|Backup / rollback|`phase-b-10-20260927-091224`。追加schema/Export保持でコードrevert。詳細は専用説明書|
|45|Local commit hash|最終回答に記載（pushなし）|

テストA〜R: A=1 Asset JSON、B/C/D=5 Asset JSONL/TXT/CSV、E/F/G=Training policy一時fixture＋実Reference Dry Run、H/I/J=公開snapshot一時fixture＋実QA画像、K/L=同名処理・Dry Run、M/N=partial/cancel一時fixture、O/P/Q=Bonsai OFF/Lease 0/再解析・scan・hash 0、R=関連回帰。実出力はWorkbench管理下の専用Export folderのみ。開始backup比で既存52 tableの行欠落・変更0。追加はschema_migrations 2、Job/Eventの実行履歴、`metadata_exports` tableのみ。

# Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)

判定 **成功**。02 IMAGE / VIDEOにPrompt Dialect Converterを追加。画像5形式と既存A-2動画4Presetをsource付きCommon IntentからCPUで変換する。LOCK競合を解決するまで出力しない。操作・制約は[PROMPT_DIALECTS.md](PROMPT_DIALECTS.md)。

|#|報告項目|結果|
|---|---|---|
|1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装|
|2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type|
|3|Image / Video separation|Registry・対象選択・server側で区別し混在拒否|
|4|PONY|既存公開dialectを再利用。comma tag、Negative|
|5|SDXL|既存公開dialectを再利用。tag＋短い句、Negative|
|6|FLUX|自然文、Avoid|
|7|KREA2|自然文と保存済み編集指示、Avoid|
|8|GENERIC|モデル非依存の自然文|
|9|MINIMAX_H3|A-2既存H3テンプレート、motion/timeline/audio intent|
|10|WAN|A-2既存Wanテンプレート、Negative対応|
|11|LTX|A-2既存LTXテンプレート、連続shot|
|12|SEEDANCE|A-2既存保守的テンプレート。専用構文未検証|
|13|GROK_IMAGINE|既存Presetなし。NOT_CONFIGURED|
|14|Dialect Registry|画像はMulti Caption公開契約、動画はA-2 config、version付き|
|15|Prompt Blocks|SUBJECT〜AUDIO、source/key/LOCK/任意relation|
|16|Source Preservation|元Intentに全Blockと由来を保持。出力時のみ重複整理|
|17|Priority|User/LOCK/Character saved/Feature suggestion/AI inference。ただしLOCK競合を保留|
|18|Character LOCK|同じkeyへのUser変更をCONFLICTとして停止|
|19|Conflict detection|LOCK valueとUser valueを明示表示|
|20|Conflict resolution|Keep LOCK / explicit override / remove conflicting block。Profile変更なし|
|21|Clothing relation|保存済みitemの色/素材/模様/装飾/conditionをBlockへ|
|22|Color relation|保存済みRecipe instruction/avoid。BLOCKED_LOCKは拒否|
|23|Composition relation|保存済みIntent/ratio/shot/framingをCompositionへ|
|24|QA / Gate relation|保存済みQA IssueとGate negative/avoid/retryを参照。再計算なし|
|25|Multi Caption relation|保存済みnormalized intermediateだけ。raw engine output直接変換なし|
|26|Image→Video relation|A-2の保存Plan、motion、timeline、既存Presetを再利用|
|27|Prompt Library save|編集後文面を新規record。既存record上書きなし|
|28|Dialect version|ConversionとPrompt metadataへID/version保存|
|29|Model Registry relation|cached location snapshot。scan/hashなし|
|30|Auto suggestion|既知familyのみ、未知はGENERIC。User選択可|
|31|Compare|同Intentの同media最大5形式を並べる|
|32|Search / History|Dialect/Character/Model/Prompt/Tags/Notesを限定SQL検索。Global Search登録|
|33|Metadata Export relation|Prompt metadataのsource_intent/dialect/versionをB-10の既存契約で取得|
|34|Bonsai OFF|Structured変換・比較・保存可能|
|35|Bonsai calls|0。自由文は逐語保持、意味解析なし|
|36|Runtime / VRAM|0。GPU Leaseなし|
|37|Re-analysis|0。Caption/QA/Gate/Clothing/Color/Cropを再実行しない|
|38|Batch AI conversion|0|
|39|Large scan/hash|0。Model/Workflow原本を開かない|
|40|New package/model|0|
|41|Existing data preservation|開始前53 tableの行欠落・変更0。追加はmigration ledger 1行と新tableのみ。DB integrity ok、FK違反0|
|42|Existing Feature regression|関連Python 143件、Node 9件成功。実画面Bonsai OFFで4画像Dialect比較|
|43|Known Issues|自由文の意味解析なし。Seedance専用構文・Grok未構成。保存済みIDの手入力が必要|
|44|B-12 RAG実データ評価開始可能か|構成上は可能。B-12へ今回は着手しない|
|45|Backup / rollback|`phase-b-11-20260927`。追加schemaを残すコードrevertが通常手順|
|46|Local commit hash|最終回答に記載（pushなし）|

テストA〜T: A–D=画像4Dialect、E–G=LOCK/VARIABLE/競合、H–J=tag/自然文/Negative-Avoid、K–N=保存済みClothing/Color/Composition/Gate、O=VIDEO Plan、P=Bonsai OFF、Q=新規Prompt metadata、R=比較、S=B-10 Prompt metadata、T=関連回帰。実モデル/Workflowのscan・hashは行わない。

# Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)

判定 **成功**。02 IMAGE / VIDEOにPrompt Dialect Converterを追加。画像5形式と既存A-2動画4Presetをsource付きCommon IntentからCPUで変換する。LOCK競合を解決するまで出力しない。操作・制約は[PROMPT_DIALECTS.md](PROMPT_DIALECTS.md)。

|#|報告項目|結果|
|---|---|---|
|1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装|
|2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type|
|3|Image / Video separation|Registry・対象選択・server側で区別し混在拒否|
|4|PONY|既存公開dialectを再利用。comma tag、Negative|
|5|SDXL|既存公開dialectを再利用。tag＋短い句、Negative|
|6|FLUX|自然文、Avoid|
|7|KREA2|自然文と保存済み編集指示、Avoid|
|8|GENERIC|モデル非依存の自然文|
|9|MINIMAX_H3|A-2既存H3テンプレート、motion/timeline/audio intent|
|10|WAN|A-2既存Wanテンプレート、Negative対応|
|11|LTX|A-2既存LTXテンプレート、連続shot|
|12|SEEDANCE|A-2既存保守的テンプレート。専用構文未検証|
|13|GROK_IMAGINE|既存Presetなし。NOT_CONFIGURED|
|14|Dialect Registry|画像はMulti Caption公開契約、動画はA-2 config、version付き|
|15|Prompt Blocks|SUBJECT〜AUDIO、source/key/LOCK/任意relation|
|16|Source Preservation|元Intentに全Blockと由来を保持。出力時のみ重複整理|
|17|Priority|User/LOCK/Character saved/Feature suggestion/AI inference。ただしLOCK競合を保留|
|18|Character LOCK|同じkeyへのUser変更をCONFLICTとして停止|
|19|Conflict detection|LOCK valueとUser valueを明示表示|
|20|Conflict resolution|Keep LOCK / explicit override / remove conflicting block。Profile変更なし|
|21|Clothing relation|保存済みitemの色/素材/模様/装飾/conditionをBlockへ|
|22|Color relation|保存済みRecipe instruction/avoid。BLOCKED_LOCKは拒否|
|23|Composition relation|保存済みIntent/ratio/shot/framingをCompositionへ|
|24|QA / Gate relation|保存済みQA IssueとGate negative/avoid/retryを参照。再計算なし|
|25|Multi Caption relation|保存済みnormalized intermediateだけ。raw engine output直接変換なし|
|26|Image→Video relation|A-2の保存Plan、motion、timeline、既存Presetを再利用|
|27|Prompt Library save|編集後文面を新規record。既存record上書きなし|
|28|Dialect version|ConversionとPrompt metadataへID/version保存|
|29|Model Registry relation|cached location snapshot。scan/hashなし|
|30|Auto suggestion|既知familyのみ、未知はGENERIC。User選択可|
|31|Compare|同Intentの同media最大5形式を並べる|
|32|Search / History|Dialect/Character/Model/Prompt/Tags/Notesを限定SQL検索。Global Search登録|
|33|Metadata Export relation|Prompt metadataのsource_intent/dialect/versionをB-10の既存契約で取得|
|34|Bonsai OFF|Structured変換・比較・保存可能|
|35|Bonsai calls|0。自由文は逐語保持、意味解析なし|
|36|Runtime / VRAM|0。GPU Leaseなし|
|37|Re-analysis|0。Caption/QA/Gate/Clothing/Color/Cropを再実行しない|
|38|Batch AI conversion|0|
|39|Large scan/hash|0。Model/Workflow原本を開かない|
|40|New package/model|0|
|41|Existing data preservation|既存Prompt/Character/Feature recordへの更新なし。新規Conversion/任意の新規Promptのみ|
|42|Existing Feature regression|関連Python 96件成功。最終確認後に更新|
|43|Known Issues|自由文の意味解析なし。Seedance専用構文・Grok未構成。保存済みIDの手入力が必要|
|44|B-12 RAG実データ評価開始可能か|構成上は可能。B-12へ今回は着手しない|
|45|Backup / rollback|`phase-b-11-20260927`。追加schemaを残すコードrevertが通常手順|
|46|Local commit hash|最終回答に記載（pushなし）|

テストA〜T: A–D=画像4Dialect、E–G=LOCK/VARIABLE/競合、H–J=tag/自然文/Negative-Avoid、K–N=保存済みClothing/Color/Composition/Gate、O=VIDEO Plan、P=Bonsai OFF、Q=新規Prompt metadata、R=比較、S=B-10 Prompt metadata、T=関連回帰。実モデル/Workflowのscan・hashは行わない。

# Phase B-12 — RAG Real Data Evaluation (2026-09-27)

最小のStep Result / Execution Trace / Result Compression / Knowledge Candidate契約を[B12_KNOWLEDGE_CONTRACT.md](B12_KNOWLEDGE_CONTRACT.md)へ確定し、HOLDを解除して実データ評価を実施。正式Run `2a3657ac1dd74e2497ea19bb7c9dea65` は`VERIFY`。初期2 Runは評価方法と正解文書の調整記録であり、今回の正式指標に含めない。

|項目|結果|
|---|---|
|Dataset / Query|`ai_doc` Markdown 10件、14 Query。正解資料が存在する12件を指標計算|
|Exact / Partial|Exact 3 GOOD。Partial 2 GOOD、1 WEAK|
|Natural / Historical|Natural 1 GOOD、2 WEAK、1 FAIL。Historical 1 GOOD、1 FAIL|
|Cross Project|2件ともSOURCE_MISSING。初期DatasetにCodex/Chappy資料なし|
|推定Recall / Precision|文書単位17/22 = 0.7727、17/33 = 0.5152。Chunk単位の人手判定ではない|
|Failed Query / Semantic Gap|FAIL 4件（うちSOURCE_MISSING 2）、WEAK 3件。自然文のSEMANTIC_GAP 2件|
|Vector Decision|`VECTOR_RECOMMENDED_LATER`。今回の導入・モデル取得は0。Lexical改善と資料拡充を先に検討|
|保存|共有SQLiteにRun 1、Query 14、検索結果、主要Action Trace、Compression 1、Candidate 3を保存。Markdown詳細は[RAG_EVALUATION_B12.md](RAG_EVALUATION_B12.md)|
|Candidate|3件。DECISION / KNOWN_LIMITATION / CONSTRAINT。全件`REVIEW_REQUIRED`|
|保全|Raw Source変更0、Accepted Shared Knowledge書込0、Google Drive同期0、Vector/Embedding 0|
|検証|B-12隔離DB試験1件とStage 6 RAG回帰12件成功。共有DBの追加migrationに事前backupあり|
|Backup|`C:\Users\maruk\Models\Bonsai-demo\backups\migration-20260927-172539-0.db`。旧業務44 tableの全行比較で差分0、DB integrity ok、FK違反0|

実際の検索順位・method・引用Chunk・失敗型、圧縮内容、候補の出典は[評価報告](RAG_EVALUATION_B12.md)。次はQuery正規化や日本語の分かち方を見直し、必要な別Project資料だけを別途キュレーションした上で再評価する。Step Tracker UIやShared Knowledge本体には着手しない。

## B-12 VERIFY Improvement Pass (2026-09-27)

最終Run `a766caa805d241f9a7c79857531b3b95` は **VERIFY継続**。同一10原本・同一14 Query・同一正解文書を使用し、原本SHA-256一致を確認した。追加資料は0。C1/C2は`SOURCE_COVERAGE_FAIL`として検索失敗と別集計した。

|項目|旧Run → 最終Run|
|---|---|
|文書Recall / Precision|0.7727 → 1.0000 / 0.5152 → 0.6286|
|Top-6 chunk precision|0.4500 → 0.5385（旧Runの保存Chunkを新しい同一規則で再判定）|
|Exact / Partial|3 GOOD → 3 GOOD / 2 GOOD・1 WEAK → 3 GOOD|
|Natural / Historical|1 GOOD・2 WEAK・1 FAIL → 2 GOOD・2 WEAK / 1 GOOD・1 FAIL → 2 GOOD|
|N4 / H1|期待資料が圏外 → 取得。最初の根拠Chunkは両方1位|
|N1 / N2 / P2|N1根拠Chunk 4位→1位、N2圏外→1位、P2のREADMEを取得|
|検索失敗 / 資料不足|2 / 2 → 0 / 2|
|Vector判断|`VECTOR_RECOMMENDED_LATER` → `INSUFFICIENT_EVIDENCE`。Embedding/Vector実装0|
|Candidate|新Runに2件、全件`REVIEW_REQUIRED`。旧3件も維持|

小さな決定論的Alias辞書でFTS5/substringの結果を併合し、Chunk IDで重複除去した。検索が既に有効なExact、H2、N3の経路は維持。評価では`document_relevant`と`chunk_relevant`を分け、上位6件の根拠語群を判定した。N1/N4の文書PrecisionとN3/H1のChunk Precisionはなお弱い。評価用Chunkラベルは監査可能な語群ルールであり、独立した人手判定ではない。したがってDONEには進めない。

詳細な14件のBefore/After、順位、圧縮、Trace、Candidateは[評価報告](RAG_EVALUATION_B12.md)と`results/b12_improvement_a766caa805d241f9a7c79857531b3b95.json`に保存。共有DBはRun/Query/Result/Trace/Compression/Candidateの追記のみでintegrity `ok`、FK違反0。既存Raw Source変更0、既存Run保持、Shared Knowledge書込0、Google Drive同期0、Bonsai呼出0、Vector/Embedding 0。関連B-12 2件・Stage 6 12件のテストが成功。実行前バックアップは`C:\Users\maruk\Models\Bonsai-demo\backups\b12-improvement-20260927-182710.db`。

## B-12 Ranking / Precision Improvement Pass (2026-09-27)

Run `86b2548b1e7349d3a1df04b2d84c7d3c` は**評価対象12件の検索品質としてDONE**。C1/C2は元資料がないため引き続き`SOURCE_COVERAGE_FAIL`であり、Cross Project検索を成功と扱わない。同じ10原本・14 Query・正解文書を使用し、前回Run `a766caa805d241f9a7c79857531b3b95` と全原本hash・Queryを照合した。

|項目|前回 → 今回|
|---|---|
|文書Recall|1.0000 → 1.0000（22/22維持）|
|文書Precision|0.6286 → 0.7857（22/35 → 22/28）|
|Top-6 Chunk Precision|0.5385 → 0.8000（28/52 → 28/35）|
|N1|根拠1位維持、不要Chunk 4→0、文書4→1|
|N3|最初の根拠3→1位、不要Chunk 5→1、文書4→2|
|N4|根拠1位維持、不要Chunk 5→0、文書3→1|
|H1|理由Chunk 1位維持、不要Chunk 5→1、文書2件を維持|
|Exact / Partial|3/3 GOOD・3/3 GOODを維持|
|Natural / Historical|Natural 2/4→4/4 GOOD、Historical 2/2 GOOD維持|
|検索品質FAIL / Semantic Gap / Source Coverage FAIL|0 / 0 / 2を維持|

RankingはQuery ID・期待文書名を使わず、Feature名、見出し、主要概念の揃い方、操作/固定/所在/保留理由のIntent、原文・Alias一致をCPUで採点する。弱いArchitecture/Schema節を下げ、既存Chunk hash重複除外とper-source上限を維持。保留理由はSourceごと1件に抑える。既知Feature質問では上位Scoreとの差が大きいChunkを省くため、未知表現や別CorpusでのRecallは未検証。Vector判断は`INSUFFICIENT_EVIDENCE`のまま。

新Candidateは2件とも`REVIEW_REQUIRED`。旧Run/Candidate保持、共有Knowledge書込0、Google Drive同期0、Bonsai呼出0、Vector/Embedding 0、Raw Source変更0、migration 0。[評価報告](RAG_EVALUATION_B12.md)と`results/b12_improvement_86b2548b1e7349d3a1df04b2d84c7d3c.json`へ14件の前後比較を保存。B-12 3件とStage 6 12件の回帰テスト成功。実行前backupは`C:\Users\maruk\Models\Bonsai-demo\backups\b12-improvement-20260927-195011.db`。次にCross Project正式資料が利用可能になった時だけC1/C2のSource Coverageを別評価する。
