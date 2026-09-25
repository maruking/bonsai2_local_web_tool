# Phase B report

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
