# Generation QA — Phase B-3

2026-09-25。生成済み画像の計測・観察・再試行案を確認するRead + Report機能。B-2の既存実装は変更せず保持。B-4は未着手。

## 使い方 / QA Modes

1. 02 IMAGE / VIDEO → Generation QAを開き、PNG / JPG / JPEG / WebPをドロップまたはUploadする。既存Assetをページ選択、またはAsset IDで指定してもよい。上限8 MiB / 20 MP。
2. GENERAL QA、CHARACTER QA、PROMPT RESULT QAを選ぶ。Character / Promptは検索とページ切替で選択。CHARACTERではCharacter、PROMPT RESULTではPromptが必須。
3. 必要ならWorkflow IDとModel Registry location IDを指定する。Preview ContextでLOCK / VARIABLE、Prompt / Negative / Tags、参照画像を確認する。
4. Analyze Technical · CPUで選択画像だけを計測し、自動保存する。Bonsai OFFでも利用可能。
5. 必要な場合だけAnalyze with Bonsai [VRAM]。共通RuntimeのAuto Load / Leaseを利用し、外部GPU使用中は待機する。Cancel Jobで中止可能。
6. IssueのAccepted / Dismissed、Severity、User Decision、QA Notesを編集しSave QAする。元の観察・Severity・Sourceは保持し、ユーザー変更を別項目として保存する。
7. QA HistoryまたはGlobal Searchのgeneration_qa Providerから再表示する。

同じQAへの意味的解析は成功1回まで。別の観察を比較したい場合はTechnical QAから新規Runを作り、旧Runを残す。エラー・取消・中断後は再試行可能。画面を離れても実行Jobは継続し、再表示時に追跡できる。

## Deterministic metrics

Pillow / NumPyでwidth / height、aspect ratio、file size、alpha presence、透明・半透明面積、外周透過、brightness、contrast、highlight/shadow比率、Laplacian分散blur proxy、edge densityを計測する。EXIF方向補正後、最大512pxへ縮小し、alpha > .95の可視領域を輝度評価する。brightnessはluma 0–255、contrastは標準偏差、highlightは253以上、shadowは2以下。Laplacianは上下左右の差分分散、edgeは|dx|+|dy|>40の割合。

これは画質の絶対評価ではない。低blur scoreは平坦な図や意図したボケでも起きる。白背景はhighlight比率が高くなる。低解像度、透明画像、露出候補は根拠付きIssueとして提示し、人が却下できる。圧縮artifact・over-sharpenの専用判定はNOT_ASSESSED。人物全体のsubject locationはUNKNOWN。顔候補位置は別途表示する。

## Existing backends / Face / Identity

Workbench venvにはPillow、NumPy、ONNX Runtimeあり。cv2 / InsightFace / CLIP / OCR / MediaPipe / SAMはWorkbench側に未導入。既知のComfyUI venvではcv2、InsightFace、open_clip、MediaPipe、segment_anythingのpackageを確認し、OpenCV同梱Haar cascadeを再利用した。ドライブ全体やモデル群を探索していない。

利用する専用backendは既存ComfyUI PythonのOpenCV Haar CPU。最大1024pxのpreviewで顔候補数、bbox、normalized bbox、顔面積比、raw detector weightを取得する。confidenceは較正できないためnull。顔候補は確定顔数ではなく、anime・横顔・遮蔽等では未検出がある。0件でも「顔がない」と断定しない。検出失敗時も他の計測値は保持する。

Identity embedding / OCR / hand keypoint / CLIP / SAMはNOT_CONFIGURED。packageの存在だけで利用可能なモデル・adapterが揃ったとは扱わない。モデルのdownloadや追加installは行わない。Identity Similarityを捏造せずnullとする。Reference画像は目視比較用にGeneratedと並べる。顔同一性の自動比較は行っていない。

CPU workerの設定はconfig/features/generation_qa.json。face_pythonは既存ComfyUI venv、モデルはcv2.data.haarcascadesの既存XML。Tool Adapterで所有プロセスのみ管理し、他のComfyUI processを操作しない。専用backendのruntime probeはWorkbenchプロセス内でcacheする。

## Vision role / Grounding

Bonsai Visionへ渡すのは生成画像preview、Technical Metrics、Character LOCK / VARIABLE、Prompt条件。顔・手・服装境界・髪・背景・文字・構図等のpossible issueをStructured JSONとして要求する。実測値を変更せず、存在しないPrompt条件を追加せず、不明はuncertainにするsystem promptを使用する。

AI結果はBONSAI_VISIONの観察として保存し、主観confidenceと計測事実を混ぜない。手の破綻やidentityを断定しない。Reference画像をVisionへ同時入力する比較やembedding比較は未実装で、その旨をsystem/UIに表示する。summaryとissues配列がない応答はエラーとしてrawを保存し、Technical QAを保持する。

Contextは12,000 UTF-8 bytesまで。大きすぎるContextを黙って切らず明示エラーにする。既存completionの8K token予算検査も保持。現在の画像previewは最大1024pxであり、小さなartifactの判断には限界がある。

## Character / Prompt / Workflow / Model relations

Characterは公開Serviceで取得し、ID、Reference IDs / URLs、LOCK、VARIABLE、更新時刻をsnapshot保存。Character差分のattribute_idはsnapshot中のLOCKだけを受理し、VARIABLE・未知IDの比較は除外する。generic画像artifact観察は属性差分とは別であり、AIが誤観察しない保証ではない。

PromptはID / Version / Prompt / Negative / Tags / Model Type / metadata / referenceをsnapshot保存する。Promptに明示されたCharacter / Workflow relationは、指定がなければ利用する。Prompt編集後も既存QAのsnapshotは変わらない。原Promptへ書き戻さない。

WorkflowはLibrary所有の新規qa_public.pyからcached ID / name / SHA256 / status / last_parsedを取得。原本JSONを再読込・再scanしない。ModelもRegistry所有qa_public.pyからlocation ID / logical model ID / filename / 既知SHA256 / type / storage / cached状態を取得する。未知hashは空のまま。モデルhash計算や在庫scanは行わない。手動relationは実際にそのWorkflow/Modelで生成したという自動証明ではない。

## Issue taxonomy / Severity / Source

15カテゴリ: FACE / HANDS / BODY / HAIR / CLOTHING / ACCESSORY / BACKGROUND / TEXT / COMPOSITION / LIGHTING / COLOR / ALPHA / IDENTITY / PROMPT_MISMATCH / OTHER。

SeverityはINFO / LOW / MEDIUM / HIGHで、生成結果への影響度。CRITICALや総合0–100点は作らない。Issueはsource、confidence、observation、region、Accepted/Dismissed、suggested_fixを保持。元Severityとoverride_severity / override_source=USER_RULEを分離する。DETERMINISTICとBONSAI_VISIONを混同しない。Haarのraw weightは確率confidenceではない。

regionはface / hands / upper/lower body / background / whole image等の文字列。bbox、mask_asset_id、negative_candidate、avoid_candidate、retry_conditionを拡張項目として保持する。mask生成や本格Negative / Quality GateはB-4以降。

## PASS / REVIEW / RETRY / Suggestions

AcceptedのHIGHがあればRETRY candidate、MEDIUMまたは意味的QA未実施ならREVIEW candidate。意味的QA完了後にHIGH/MEDIUMがなければPASS candidate。User DecisionはPASS / REVIEW / RETRYへ変更可能で、AUTOに戻すとcandidateを採用する。AI追加後も既存の手動Decisionは維持する。

Suggested FixはIssueからFaceDetailer、局所inpaint、reference確認、低denoise比較、crop、negative/avoid候補等の手動案を出す。Dismissed Issueの固定提案は表示しない。AIのretry_suggestionsも出典付きで表示する。自動Inpaint、自動ComfyUI retry、自動Prompt変更は実装しない。

## Persistence / Search / Jobs

独立Feature features/generation_qa/がmetrics / face worker / backends / semantic validation / context / rules / repository / UIを分離して所有する。中央Shell / Navigation / Router / SearchへFeature固有ifを追加していない。

追加table: generation_qa_runs、generation_qa_observations。source/preview、mode、metrics、context、issues、candidate/decision、notes、時刻、analyzer version、AI状態、raw/parsed観察、model、Job IDを保持。Save QAはversionで競合を検出。AI失敗・取消時もCPUデータを残し、異常終了Jobは再表示時にINTERRUPTEDへ回復する。

Technical処理は既存Job CPU lane、VisionはGPU lane / Bonsai Lease。独自threadなし。Auto Unload・外部GPU保護は既存policy。OFFでもUpload、Technical、CPU顔検出、Context、保存・閲覧・検索が動く。VIDEO_FRAME / batchは今回のUIにはないがRunごとにsource/context/issuesを独立して持つため追加可能。

履歴はthumbnail / date / mode / decision / HIGH件数 / Character / Model / Workflowを表示。Decision、カテゴリ、関連context、Notesを部分一致検索し、Global Search Providerにも登録。POST /api/generation_qaはavailability / upload / source / assets / choices / context / get / save / search。実行・取消は既存Jobs API。

## 検証 / Known Limits

自動テスト70件: Generation QA 7、Frontend Architecture 4、Multi Caption 5、Data Services 17、Jobs/Runtime 19、Workflow 5、Model Registry 6、Node frontend/job client 7。

実UIで合成画像tests/vision-fixture.pngをUploadし、Bonsai OFFのまま640×480のTechnical QAとOpenCV Haar CPU 4.10.0を実行（顔候補0）。Character reference表示、Prompt snapshot、Issue Dismissed、Severity LOW→INFO override、Decision RETRY→REVIEW、Save/reloadを確認。QA ID: 6caa9b1a368b403998d97c7430de5feb。Character/Prompt relationは合成画像での接続検証用であり、実人物の一致判定試験ではない。

Vision実機試験は未実施。ComfyUI等が既存GPU保護の対象であり、停止も保護解除も行っていない。Structured Issues、LOCK差分・VARIABLE除外、Prompt比較、失敗/取消、手動override維持は隔離Vision fixtureで検証した。顔検出の精度・Identity similarity・OCR・手検出は品質保証していない。部分成功として報告する。

保全: 開始前42tableの既存行はすべて保持。追加はmigration、QA用Asset2件・relation・CPU Job/eventと新規QA tableの記録のみ。原画像は合成fixtureと保存bytes一致、既存Asset SHA256とmetrics.source_sha256一致。モデルの大規模hash・Workflow再scan・全画像QAなし。DB integrity=ok、FK違反0。B-2既存コード差分0。結果はresults/phase-b-3-data-verification.json。

## Backup / rollback

開始前commit: 3c31504。
Backup: C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-3-20260925-230645
DB snapshot、config、ARCHITECTURE.md、PHASE_B_REPORT.mdを保存済み。

機能停止はconfig/features.jsonでgeneration_qaを無効にしてWorkbench再起動。完全rollbackでは現時点のDB/config/追加成果物を先にbackupし、コードを開始前版へ戻す。追加tableを残せば旧データを保持して機能だけ外せる。開始前DBへの復元は開始後のQA/他更新を失うため、必要データを退避してWorkbench停止中に行う。元画像・Character Reference・Prompt・Workflow・Modelの復元や削除は不要。
