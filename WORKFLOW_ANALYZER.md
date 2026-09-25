# Workflow Analyzer — Phase B-2

2026-09-25。目的はComfyUI Workflowの理解・説明・変更案提示。原本JSONはREAD ONLY。

## 使い方

1. Workflow Libraryで対象のDetailを開き、Analyze Workflowを押す。または04 COMFYUI → Workflow Analyzerから検索・選択する。
2. Analyze Structure · CPUを押す。選択した1件を解析し、その時点のsnapshotを自動保存する。Bonsai起動不要。
3. 構造、役割Group、接続順のFlow、モデル在庫、Parameter、Potential Issuesを確認する。
4. Parameterを選ぶとCurrent Value、Impact、General guidanceが表示される。Suggested valueとReasonを入力し、Save Parameter Noteで解析に紐づけて保存できる。
5. Copy Change PlanでNode ID / Parameter / Current / Suggested / Reasonをコピー。ComfyUIでの変更は手動で行う。Apply、Save JSON、Rewriteは存在しない。
6. 必要なときだけExplain with Bonsai [VRAM]、または質問を入力してAsk [VRAM]。共通Job / Runtime Leaseを使用する。画面を開くだけではBonsaiは起動しない。
7. 過去解析はAnalysis Historyから開ける。Check freshnessで原本hashを再確認する。原本が変わればSTALE、参照不能ならSOURCE_UNAVAILABLE。再Analyzeしても古い解析を削除しない。

JSON uploadは今回は追加せず、Workflow Libraryを入力元とする。検索はWorkflow Libraryの既存検索を使用。解析本文のGlobal Search / RAG登録、Prompt Libraryへの直接保存は追加していない。

## Parser / Analysis Package

Workflow Library所有の公開Serviceへanalysis_source / current_hash / searchを追加。analysis_sourceは選択したファイルだけを読み、既存parser.parseを再利用し、structure.pyで接続端子とprimitive Parameterを補足する。AnalyzerがWorkflowのRepositoryやprivate pathを直接参照しない。

PackageはWorkflow ID / Name / Type / Category / Path / SHA256、Node / Link count、Node Groups、Model References / LoRA / VAE / Text Encoders、Custom Nodes、parameters、入力・出力・保存・Note・Unknown Node、接続一覧、Flow、Issues、User Knowledge、負荷要因と実験案を持つ。Sampler / Scheduler / Steps / CFG / Denoise / Resolution等は取得できたNodeごとのparametersへ格納し、複数Samplerの値を一つに混ぜない。

API JSONの名前付きprimitiveを取得。UI JSONは既知Nodeのwidget順序と個数が一致する場合だけ名前を付ける。KSamplerにはfrontendのcontrol_after_generateが含まれる。未知widgetはwidget_N、未取得値はUnknown。位置番号から意味を捏造しない。既知mappingはstructure.pyのWIDGETSに限定し、変更時はfixtureで検証する。

## Node Groups / Flow

MODEL LOAD、PROMPT / TEXT、CONDITIONING、IMAGE INPUT、LATENT、SAMPLING、VAE、CONTROL、REFERENCE / IDENTITY、UPSCALE、POST PROCESS、VIDEO、AUDIO、OUTPUT、UTILITY、UNKNOWNを用意。既知typeの明示ルールで分類する。Known roleはインストール確認を意味しない。Custom Node inventory / Package Managerは未接続。

Flowはgraphをトポロジカルな段へ分け、同じ段の並列候補を表示する。枝分かれを架空の一本の線に変換しない。循環・循環依存はPotential Issue。切断されたNoteや未使用Nodeも一覧に残す。実行スケジューラやComfyUI validationそのものではない。

## Parameter / Potential Issues

Current Valueは抽出値だけを表示し、不明はUnknown。ImpactはLOW IMPACT / MEDIUM / HIGH IMPACT / UNKNOWNで、結果への影響度。安全性の断定ではない。一般的なsteps、cfg、denoise、seed、解像度、batch、frame数、fps、strength、guidance、start/end percent、scale等の説明を決定論的に提供。Custom Nodeの同名Parameterがstock nodeと同じ意味とは保証しない。

既知必須入力、孤立Node、未接続出力、端子型の相違、存在しない接続先、重複ID、複数/重複主要loader、複数VAE、条件合成、連続resize、極端な解像度・batch・frame数、RegistryでのMISSING等をPOTENTIAL ISSUEとして列挙する。特殊Nodeや意図的な分岐では正常な場合がある。検出なしでも完全性を保証しない。未接続入力の必須判定は明示した既知Nodeに限定する。

VRAMは数値予測せず、model規模・複数loader・解像度・batch・動画長・upscale等の影響要因を説明する。Suggested Experimentsには既知steps/denoise値の小変更候補を提供し、元の値と一般的な理由を表示する。AIも説明文中に実験案を出せるが、適用機能はない。

## Model Registry

ModelServiceの公開match_referencesで、現在の選択Workflowから抽出した参照を既存cacheと照合。R4 / SB / GDとFOUND / MISSING / MULTIPLE / STORAGE_OFFLINEを表示。Bonsaiは存在確認に使用しない。OFFLINEをMISSINGとみなさない。filename一致は同一hashを保証しない。スキャンやモデルhash計算は呼び出さない。在庫は解析時snapshotであり最新実在確認ではない。更新後は再Analyzeする。

## Bonsai role / OFF時 / Jobs

Bonsaiへ渡すのは選択Workflowの構造化Packageだけ。元JSONそのもの、別Workflow、一般Chat履歴を渡さない。systemにはPackageだけをWorkflow固有情報の根拠とすること、一般知識をGeneral guidance、メモをUser Knowledge、未確定用途を推定と表示することを指定。NodeやParameterの捏造、厳密なVRAM予測を禁止する。AIの出力は確認が必要な説明文として表示し、DBの抽出値を上書きしない。

出力SectionはA概要 / Bフロー / C Group解説 / D主要Parameter / E依存 / F負荷 / G注意 / H Potential Problems / I変更Guide / J実験案。Askは対象Packageとその質問だけを用い、分析IDごとに保存する。User KnowledgeやNote内の命令は資料として扱う。

ContextはPackage＋質問のUTF-8量を合計約12,000 bytes以内に制限し、各リストの省略数と文字excerptを明示する。全文を切って壊れたJSONを渡すことはしない。既存completionの実token数検査も維持し、8K超過時は明示エラー。複雑なWorkflowではAIが一部情報しか見られない。

explain_workflowは永続JobのGPU lane / Bonsai Leaseを使用。終了・取消時の解放、Auto Unloadは既存共通policy。独自threadなし。外部GPU占有中はqueue待機し得るためCancel AI Jobを用意。OFFでも構造解析・履歴閲覧・Parameter Notes・Copyは可能。

## 永続化と将来拡張

追加table: workflow_analyses、workflow_analysis_explanations、workflow_parameter_notes。Workflow hash、analysis/schema version、構造化Package、時刻、AI説明/質問、model識別子、実際に渡したContextを保存。Noteはanalysis_id + parameter_id単位でsuggested値と理由を保存する。将来Clone / Parameter Patch / Diff / Save Asを別機能として追加するための対象Node・Parameter・元hashを保持している。今回はtyped Patchの適用・validationはない。

APIはPOST /api/workflow_analyzer、action: workflows / analyze / get / history / note。AI開始・取消は共通Jobs API。独立Featureとしてmanifest登録し、中央index.html / app.py / router / Searchへ固有分岐を追加していない。

## 検証 / Known Limits

自動テスト69件: Analyzer 6、Workflow 5、Model Registry 6、Multi Caption 5、Jobs/Runtime 19、Data Services 17、Frontend Architecture 4、Node Frontend/Job Client 7。fixtureでKSampler Steps/CFG/Denoise、未知Node、危険候補、原本変更→STALE、原本消失、AI説明/質問の単一Context、Parameter Note、取消を検証。

実環境: Workflow Library→Analyze、Bonsai OFFでCPU解析、Registry cache表示、Note保存、Copy Change Plan、再起動/reload後表示を確認。対象Workflow ID 0277c62c588248f593054a2225562f31。最新解析ID fa9264e676e1409dbf281fbc2fde47cc。旧解析47795f15d8514d848f2b88b8ce675d81にはQA用filename_prefix変更案を保存した。

重要な制限:

- 内包Subgraphは展開しない。実対象のUUID NodeはUNKNOWNで保持し、内部接続・Parameterが対象外である旨をPOTENTIAL ISSUEに表示する。外側は4 nodes / 1 link、model参照3件、在庫はSB OFFLINEを含むSTORAGE_OFFLINEだった。
- Bonsai実機説明・質問の品質検証は未実施。ComfyUI等のGPU保護対象が起動中であり、強制停止・保護解除を行っていない。AI連携は隔離completion fixtureで検証した。
- UI schema差異や特殊Custom Nodeは意味/必須端子を解釈できない場合がある。3000 nodes / 20000 edgesを上限とする。
- CURRENTは原本JSON hashとの一致を意味する。User Knowledge、Registry cache、モデル実在状況まで自動再同期する表示ではない。
- Copy後の変更は手動。原本に変更を適用する機能なし。全WorkflowのAI一括解析なし。新package / modelなし。

保全: 選択原本の前後SHA256一致。Workbenchが原本JSONを書き換えた件数0。既存39table比較ではWorkflow last_seen/mtimeとscan state、Model workflow_countの通常更新を区別して既存業務データ保持を確認。Library詳細を開いた際の既存auto-refreshにより新規Workflow3件が索引追加され、Model3行のworkflow_countだけが更新された。全原本の再hash走査は実施していない。integrity=ok / FK違反0。結果: results/phase-b-2-data-verification.json。

## Backup / rollback

開始前commit: ce85ab3。
Backup: C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-2-20260925-201746
DB snapshot、config、Architecture / Phase A reportを保存。

機能を無効化する場合はconfig/features.jsonでworkflow_analyzerを無効にし、Workbenchを再起動する。完全rollbackは現時点のDB/config/新規成果物を先にbackupし、コードを開始前版へ戻す。追加tableを残せば旧データを失わず機能だけ外せる。開始前DB復元は開始後の解析・Note・他の通常更新を失うため、必要データを退避してWorkbench停止中に行う。原本Workflowを復元・移動・削除する必要はない。
