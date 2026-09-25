# Phase B-4 — Negative / Quality Gate

## Purpose / Input

保存済みGeneration QA Runを唯一の入力とし、Issueを根拠付きの再生成提案へ変換するCPU Feature。Bonsai OFFで動作する。画像の再解析、ComfyUI実行、モデル・Workflow走査、新package/model導入は行わない。品質の総合点は作らない。

## 使い方

1. Generation QAで必要なDismiss・Severity・Decision変更を **Save QA** する。
2. **Open Quality Gate** を押す。渡すのは保存済みQA。未保存編集は対象外。
3. General / Character StrictとTarget Model Typeを選択する。保存Promptのmodel_typeを初期値とし、未知はGeneric。必要なら手動選択する。
4. **Generate Gate Preview · CPU**。Decision、Source Trust、根拠、候補、Retry Conditionsを確認する。
5. Gate Decision Override / User Notesを設定し **Save Gate**。後から変更・再保存できる。
6. **Copy Negative / Copy Avoid** でPrompt Libraryへ手動貼付け。**Copy Gate Package** は保存後の構造化JSONをコピーする。
7. 履歴またはGlobal Searchから再表示できる。STALEなら再度Preview→Saveで別Gateを作る。旧Gateは残る。

今回の実UI確認用Runは `f1f7dc860fe54073a652801e3e19c815`。B-3の合成画像QAを参照しており、実画像の意味的品質評価ではない。

## Gate Rule / Source Trust / Decision

`config/features/quality_gate.json` がversion、source trust、severity action、カテゴリ別テンプレート、用途preset、manual review条件、auto retry条件を所有する。ルールを変更した際はversionも更新すること。内容hashでも変更を検知するためversion更新忘れもSTALEになる。

|Source|Trust|既定のHIGH|既定のMEDIUM|
|---|---|---|---|
|DETERMINISTIC|HIGH|RETRY|REVIEW|
|BONSAI_VISION|ADVISORY|REVIEW|REVIEW|
|USER_RULE|AUTHORITATIVE|RETRY|REVIEW|
|FACE_EMBEDDING（将来）|MEDIUM|REVIEW|REVIEW|
|UNKNOWN|LOW|REVIEW|REVIEW|

PASS=再生成不要候補、REVIEW=目視推奨、RETRY=再生成候補、BLOCK=下流へ渡さない。既定ルールでは自動BLOCKを出さず、手動最終Decisionで利用可能。Visionを含む未検証sourceはconfigでRETRY/BLOCKを指定してもREVIEWへ制限する。数値trustの加算や総合scoreはない。

各Issueに元Severity/source/confidence、effective severity、severity origin、Trust、gate actionを保持。Severity overrideは元値より優先するが、AI observationを実測へ昇格させない。Decision優先順は **Gate user > saved QA user > Gate rule candidate**。B-3の自動RETRY candidateをB-4へそのまま引き継がない。

Dismissedは履歴だけ保持し、判定・Negative・Avoid・Retry Condition・Guidanceのすべてから除外する。QAの意味的評価が未完なら、既定では少なくともREVIEW。PASSは画像品質保証ではない。

## Negative / Avoid / Model dialect

Multi Captionの既存VARIANTSをowner公開契約で再利用。Pony/SDXLは観測カテゴリに対応する短いNegative候補、FLUX/Krea2/Genericは自然文Avoidを使う。LOCK/Promptの明示制約はSDXL/Ponyでも補助Avoidとして残す。各候補はsource issue ID/category/effective severity/source/confidence/reasonを持つ。

存在しないIssueに一般的なNegative一覧を付け足さない。INFOは欠陥とみなさず候補出力しない。TEXTは意図しない文字が対象であり、明示された文字を一律禁止しない。テンプレートは提案で、画像を再確認した結果ではない。

Prompt Library連携は今回 **Copyのみ**。原Prompt・現行Version・Characterの自動更新は0。新Version作成APIは追加していないため、Version conflictを迂回する書込みもない。

## Character Strict / Prompt constraints / Retry Conditions

Generalはidentityカテゴリを判定対象外にする。Character StrictはCharacter snapshotを必須とし、LOCK差分・identity・髪・衣服などを修正順で優先する。Vision-only identityは常に目視確認。未設定Identity detectorを必須にしない。

明示attribute IDを保存LOCK一覧と照合し、VARIABLEまたは不明LOCKの比較は除外する。LOCKのname/valueをそのままexpected条件へ保存する。Prompt mismatchは保存Prompt本文・ID・Versionをそのまま条件とし、AIによる条件抽出や不一致確定は行わない。

Retry Conditionsのschemaはtype（technical / character_lock / prompt_constraint）、metricまたはfield、condition/valueまたはexpected、verification、source issue情報、retry_eligible。technical自動検証条件は現状、透過率上限と幅/高さ下限のみ。閾値はconfigで変更可能。その他のblur/lighting等から未根拠の閾値を発明しない。

`retry_eligible=true` は、DETERMINISTIC、明示的technical条件、十分なconfidence、RETRY action、手動確認要因なしの場合に限る。Gate全体に手動確認要因がある場合、STALE、SOURCE_UNAVAILABLE、最終DecisionがRETRY以外ならfalse。実行許可や自動生成処理ではない。

## Regeneration Guidance / Manual review

FACE→再生成/FaceDetailer、IDENTITY→reference/低denoise、衣服→局所inpaint、構図→crop/camera、TEXT→意図照合後の除外、ALPHA→透過/エッジ補正、LIGHTING→relight等の手動比較案を出す。

Priority HIGH/MEDIUM/LOWは「修正順序」。severityそのものではなく、Gate action・preset・LOCK比較から算出する。Vision-only、identity、手、Prompt intent、明示された競合、複数の比較制約は目視確認を促す。自然文同士の矛盾を自動判定するNLPは行わない。User NotesはGateごとに保存する。

## Bonsai role / Runtime / Future Retry

任意の **Refine Guidance with Bonsaiは今回未実装**。したがってB-4ではJob / Runtime Leaseを追加せず、Bonsai呼出しも画像送信も0。将来文章改善を追加する場合だけ、Gate Packageのテキストを共通Job＋Leaseへ渡す。ルールDecisionを書き換える正本にはしない。

Packageにはdecision、rule candidate、decision source、preset/dialect、Issue分類、Negative/Avoid候補、Retry Conditions、優先Guidance、manual notes、QA/Character/Prompt/Workflow/Model IDs、source/rule hash/state、Gate version、user notesを含む。`auto_execute=false`固定。BLOCKまたはSTALE等では`downstream_allowed=false`。将来のbatchは複数Packageとして扱える。ComfyUI API / 自動再生成 / Prompt patch適用は未実装。

## QA Snapshot / STALE / Persistence / Search

追加table `quality_gate_runs` がQA全文snapshot、QA ID/version/hash、ルール全文/version/hash、初期Package、最終Decision、ユーザー上書き、Notes、日時、編集versionを保持。候補・条件はPackage JSON内でsource issue IDにより追跡できる。hash対象は保存済み小規模JSONのみ。画像/model/workflowファイルのhashではない。

QAのversionまたはJSON内容が変わるとSTALE、QAが存在しない場合SOURCE_UNAVAILABLE。旧snapshotは保持する。ルール変更はrule_state=STALEを別表示。Detail取得とPackage Copy時に現在状態を再確認する。Preview後にQA/ルールが変わると新規保存を拒否して再Previewを要求する。Gate編集もversion競合を確認する。

QA参照はGeneration QAのread-only `gate_public.py`、dialectはMulti Captionの `dialect_public.py`。他FeatureのRepositoryを直接読まない。中央Shell/Router/Search/Navigationへの固有分岐追加なし。履歴はthumbnail、日付、QA/Gate Decision、HIGH/MEDIUM件数、関連名を表示。部分一致検索＋ページ送り。Global Search Provider=`quality_gate`。

## Validation / Known Limits

- B-4ルール・保存12、B-3 7、B-1 5、B-2 6、frontend architecture 4、frontend JS 6、data services 17、Jobs/Runtime 19、Workflow Library 5、Model Registry 6：**計87件成功**。新規JS構文確認も成功。
- 実画面：QA→Gate、Bonsai OFFのPreview、BLOCK→REVIEW保存、再読み込み、履歴、Package Copyを確認。STALE/消失/競合/LOCK/VARIABLE/各dialectは隔離DBのfixtureで確認。
- 既存44tableの旧行変更・欠落0。追加はmigration ledgerとGate 1件。QA/Prompt/Character/Workflow/Model/Asset/Jobの既存データは不変。DB integrity ok / FK違反0。
- B-3のVision実機精度未評価、Identity/OCR/Hands/CLIP/SAM未構成は継承する。B-4の成功はそれらの精度保証ではない。候補はカテゴリ別テンプレートであり、自由文観察の細部を精密に言い換えるものではない。
- 自動Negative適用・Prompt新Version書込・Bonsai文章改善・batch・ComfyUI retryは未実装。今後の精度向上はB-3側の独立作業として行える。

## Backup / Rollback

開始コミット `8a5baff`。バックアップ：`C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-4-20260925-233947`（shared DB、config、ARCHITECTURE、PHASE_B_REPORT）。今回のmigrationは追加table/indexのみで既存schema変更なし。

通常は本B-4コミットをgit revertしてコードだけ戻せば、追加tableを残したまま既存機能を使用できる。再起動前に実行中Jobがないことを確認する。追加tableやmigration ledgerを手動削除しない。完全に開始前へ戻す必要がある場合のみ、Workbench停止後、現在DBとconfigを別途退避してから当該バックアップを復元する。開始後の編集を失うので、現在DBへ無条件に上書きしない。モデル・Workflow・画像原本の復元作業は不要。
