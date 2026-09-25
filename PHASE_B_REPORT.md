# Phase B report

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
