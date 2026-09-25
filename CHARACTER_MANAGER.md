# Character Manager

Open **Character Manager** beside Image Tools. Create a Character, add original references, and choose a main image. The Character ID keeps the image relation intact even when the display name changes.

**Profile** is the editable source of truth: named attributes in categories such as FACE, HAIR, EYES, BODY and CLOTHING. `LOCK` keeps an attribute in scene prompts; `VARIABLE` permits scene overrides. Source and confidence are stored per attribute. `USER_DEFINED` values are never silently replaced by a Vision reanalysis.

A **Character Sheet** is one type of Character Reference. An **ORIGINAL** is an image the user registered as their original material. A **SYNTHETIC** is an AI generated supplement, shown with a distinct badge and kept separate in the asset directory. Classifying an image as ORIGINAL depends on the user's knowledge of its provenance; the Workbench cannot prove this from pixels.

Use **Analyze Character [VRAM]** only when needed. Review the suggested attributes, uncheck uncertain guesses, then **Apply Selected**. The raw model response is shown for audit. Character creation, Profile editing and Reference classification work with Bonsai OFF.

**Coverage** shows registered front, 45°, profile, bust, cowboy, full body, back and clothing view slots as ORIGINAL, CHARACTER_SHEET, SYNTHETIC, GENERATED_RESULT, OTHER or MISSING. It also lists missing views. **Prepare Generation** assembles LOCK attributes, Original references, a prompt, and a method/workflow only when one is registered READY. It does not generate an image.

**Consistency** stores methods such as Qwen Image Edit, PuLID and Character LoRA. You may edit purpose, workflow, required model names, availability and arbitrary JSON properties. The app does not rank them or claim installed models exist. A stored workflow name is metadata, not an executable link until a Workflow Library is installed.

**Dataset** counts references flagged for inclusion, retaining each asset's ORIGINAL/SYNTHETIC provenance. It lists angle and framing counts. Training, automatic augmentation, image quality scoring, and FaceSwap are future phases.

**Character → Prompt** uses the selected target's existing prompt style (`SDXL`, `Pony`, `FLUX`, `Krea2`, or `Generic`). Locked attributes remain in the Identity block. Scene, action and clothing override go in separate blocks. If clothing is LOCK, an override is refused. You can edit the final text and save it to Prompt Library with Character and main reference links. This deterministic draft requires no GPU. ComfyUI remains responsible for image generation.

Files: `C:\Users\maruk\Models\Bonsai-demo\data\characters`. DB: `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`. Tests: `.venv\Scripts\python.exe tests\test_character_manager.py`.


## Phase B-5 — Advanced（2026-09-26）

上記Phase Aの機能・旧APIを維持し、同じCharacter ManagerのOverview / Profile / References / Coverage / Consistency / Dataset / QA Historyを拡張した。基本操作はCPUでBonsai OFF対応。画像生成・学習・全Reference解析は行わない。

### Advanced overview / Profile

Main Reference、種類別Reference数（0件も表示）、更新日、ProfileのDefined / Missing / Unknown、General Coverageの登録充足率、用途別Dataset状態、保存QA/Gate件数、Method状態を表示する。Coverage %は登録スロットの有無であり品質点ではない。Profileはカテゴリに値があるかだけを示し、内容の正しさは評価しない。既存USER_DEFINED・LOCK保護は維持。confidenceは元データを残し、INFERREDのみAI補助値として表示する。画像由来sourceだけではAI推定か明確な実測か確定できないため、その他sourceの数値を品質指標として表示しない。

### Reference metadata / Character Sheet / Synthetic lineage

従来のType・view・framing・body coverage・expression・clothing（Clothing State）・Workflow/Model・Prompt・created・notesを継続使用。DATASET TypeとTOP/BOTTOM viewを追加した。表情・衣装は自由入力。

References下段の各Referenceを展開してAdvanced Metadataを編集する。Asset IDは登録済みAssetメタデータの検索のみで取得し、画像を読んだりhash再計算したりしない。style / quality_status / sheet_type / included_views / sheet_slots / parent_reference_ids / caption / tags / 関連IDsを保存できる。QualityはUNREVIEWED / PASS / REVIEW / REJECT。ユーザーが明示保存するまでQA/Gateから自動反映しない。

SheetはCHARACTER_SHEETとして既存References内で管理。included_viewsはFRONT等をカンマ区切り、sheet_slotsは画面に表示するslot IDを複数指定する。included_viewsだけで不明なframingまで推測せず、FACE等のframingまたは明示sheet_slotsが必要。1枚のSheetが複数slotに寄与でき、同じslot内では同一Referenceを重複カウントしない。将来のcropはsidecar metadataで拡張可能だが自動分割は今回未実装。

SYNTHETIC badgeを維持する。parent_reference_idsは同じCharacterのReference IDをカンマ区切りで指定。同じCharacter内の親存在・循環を検証し、Synthetic→Syntheticの系譜も保持する。親を持つ派生資料はOriginalと同等のReadinessにはしない。ReclassificationはDB分類のみで、画像の移動・copy・上書きなし。

### Coverage presets / Missing References

`config/features/character_manager.json`にGeneral Character / LoRA Dataset / FaceSwap / Character Sheetを定義。Generalは正面・左右45度・左右横顔・全身、LoRAはそれにBust/Cowboy/後ろ全身/表情を追加、FaceSwapは顔向きと表情、Sheetは正面・横顔・全身・後ろ全身が中心。ルールは編集可能。

各slotはORIGINAL / CHARACTER_SHEET / SYNTHETIC / GENERATED / MISSING / UNKNOWN、件数・種類別内訳を表示。REJECTは充足資料から除外。DATASET/OTHERは由来不明のUNKNOWNとして扱い、Originalに昇格させない。TOP/BOTTOMは保存可能だが既定の必須slotには含めない。

不足項目の **Prepare Generation** はLOCK・現在Reference・target view/framing/expression・選択Method/Workflow・CPU Prompt Draftを表示する。Methodは勝手にBEST順で選ばず、下部のMethod選択を使う。未選択なら候補のavailabilityを示し、選択を求める。ComfyUI実行は0。LOCK表情と不足表情が矛盾する場合も拒否し、Profileで明示的にVARIABLEへ変更する必要がある。

### Dataset readiness / LoRA・FaceSwap selection

分布はview/framing/expression/clothingの保存metadataから計算。各ReferenceのInclude LoRA / Include FaceSwapは新規項目で初期OFF。従来のdataset_includeは保持するが新用途への採用を勝手に引き継がない。

SYNTHETICまたは親Referenceを持つ資料は **Include Synthetic** を明示ONにした場合のみ候補へ入る。REJECTは常に除外。用途別Readinessは選択済み候補だけを評価し、Generic Referenceは全Referenceで評価する。

GOOD=必要slotにPASSのOriginalが規定数あり、AVAILABLE=PASSの独立Sheetによる補完、LOW=資料があるが未レビューまたはSynthetic等、MISSING=不足。用途全体は各slotから保守的に決定する。品質・identity精度・学習性能を保証するscoreではない。学習・FaceSwap実行・Exportは未実装。caption/tags/sidecarと用途別選択を将来Export用に保持する。

### Multi Caption / QA / Quality Gate relations

Reference metadataのmulti_caption_idへ既存Run IDを指定。Asset IDまたは保存済みSHAが一致する結果のみ関連付ける。**Use saved Caption / Tags** を明示操作すると保存済みgeneric captionとtagsを取り込む。全Referenceの自動caption・再計算は0。

QA HistoryはCharacter IDの完全一致で保存Generation QAとQuality Gateを各20件ずつページ表示し、全履歴のDecision件数も示す。画像thumbnail・日時・Decision・Issue/source/status・Identity/LOCK差分・Model/Workflow・Gate preset/理由/user overrideを表示。元Featureへ開ける。QA/Gateの再実行・再判定は0。Gateの理由は保存時snapshotで、最新STALE状態はQuality Gate Detailで確認する。

Referenceのqa_id/gate_idは同じCharacterかつ同一Assetまたは既知SHA一致の結果だけを関連付ける。品質候補は表示のみで自動採用しない。ReferenceとコピーAssetのSHA照合もキャッシュ値だけを使用する。

### Preferred References / Consistency availability

OverviewでFace Identity / Full Body / Clothing / Style用のPreferred Referenceを保存。Main Referenceとは別で、Mainは従来の明示操作で管理する。Promptは指定Reference→Preferred Face Identity→Mainの順で利用する。

既存MethodとPropertiesは保持。WorkflowにはWorkflow Library ID、Required ModelsにはModel Registry location IDを設定する。名前やパスだけでは存在を推測しない。Propertiesへworkflow_id/model_ids/reference_type/training_required/training_complete、およびface_identity/body/clothing/pose_freedom等の用途特性を保持できる。専用入力でTraining/Reference TypeをPropertiesへ反映し、Save Methodする。

下段はcached dataでREADY / PARTIAL / MISSING_MODEL / MISSING_WORKFLOW / NOT_CONFIGURED / UNKNOWNを判定する。OFFLINE/未確認ModelはUNKNOWNでありMISSINGではない。training_requiredでtraining_complete未指定はPARTIAL。必要Reference Type不足もPARTIAL。Prompt Onlyは外部Model/WorkflowなしでREADY。READYは登録cache上の条件充足で、実生成や依存ノードの実行検証ではない。旧手動Availability欄は既存値として維持し、自動照合とは区別する。

### Prompt generation / Library save

CPUでIDENTITY / HAIR / FACE / BODY / CLOTHING / ACCESSORIES / ACTION / SCENE / CAMERA / STYLE / CONSISTENCY INSTRUCTIONを分離。既存Target presetのtags/natural文体へ変換。LOCKをScene変更で消さず、Clothing/ExpressionのVARIABLEだけ上書き可能。編集後保存でもLOCK値の削除を検出する。文章の意味的な否定・矛盾までは解析しない。

Prompt Libraryへ常に新規Recordとして保存し、Character ID/Profile snapshot、Reference IDs/Asset IDs、Method snapshot、Workflow ID/cache snapshot、Model IDs/cache snapshots、Target、blocks、Prompt、tagsをmetadataに保持。既存Promptは上書きしない。画像copy/hashを避けるため新Advanced保存は画像を複製せず参照IDを保持する。Prompt Libraryの従来Reference thumbnail欄は空で、Character側で画像を確認する。旧APIの画像copy付き保存は互換性のため残す。

### Search / filters

Character一覧のSearch CharactersとGlobal Searchのcharacters providerでName/Tags/Attribute/Notes/Clothing/Reference type/不足slot/Readinessのmetadataを検索する。Missing Profile、Has Synthetic、LoRA Ready、FaceSwap Ready、Has QA Retry、Has Quality Gate Reviewで絞込可能。Missing ProfileはProfileカテゴリ未定義/不明を意味する。50 Characterずつのmetadataページ評価で全画像走査しないため、一致なしでもNext matchesがある場合は続けて確認できる。

### Architecture / validation / known limits

既存Feature内のadvanced service/repository、coverage、prompting、relations、frontend advanced moduleへ分離。追加schemaはcharacter_reference_details / character_preferencesのみ。Legacy Character/Attribute/Reference/Methods/Analyses/Prompt relationsの既存行は変更しない。Generation QA/Quality Gate/Multi Caption ownerにread-only公開契約を追加。循環dependencyを避け、利用時にregistryの公開serviceを解決する。新Feature・中央Shell分岐は追加しない。

追加11＋関連回帰計92テストと既存Character検証スクリプト成功。実UIでOverview、General/LoRA不足差、RIGHT_PROFILE準備、QA/Gate履歴、LOCK維持とVARIABLE衣装変更、Prompt新規保存を確認。Prompt fixture IDは `b7f5ba93268b4891b7cac4c6581af364`。保存metadataのProfile/Reference/Method snapshot確認済み。既存45tableの旧行変更・欠落0、追加は検証PromptとVersion各1件およびmigration ledgerのみ。Asset・Job件数不変、DB integrity ok / FK違反0。

画面の再読み込みで通信を中断した際、既存alias転送層にWinError 10053とエラー応答文字列のencoding例外を記録した。通常アクセスはHTTP 200で、保存・検索は動作している。B-5対象外の転送層は変更していない。

実AI解析は今回未実施。B-3のVision精度/Identity/OCR/Hands未評価は継承する。Coverage・readinessは手動metadataに依存し、画像内容を自動検証しない。Sheet自動crop、Dataset Export/学習、生成実行、Methodの実機性能比較は範囲外。次Phase未着手。

### Backup / rollback

開始コミット `4b1dfcf`。バックアップは `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-5-20260925-235941`（shared DB、config、3文書）。通常はB-5コミットのgit revertとWorkbench再起動でコードだけ戻し、追加tableは保持する。今回導入したDATASET/TOP/BOTTOM分類を実データへ設定した後に旧版へ戻す場合は旧版が扱えないため、先に対象metadataを退避・対応させる必要がある。今回の実データには新分類を設定していない。DB全体を開始前へ戻す場合はWorkbench停止・現状DB退避後のみ復元し、開始後の新規Prompt等を失う点を確認する。元画像/model/workflowを復元する操作は不要。
# Phase B-6 — Clothing States (2026-09-26)

References → Reference Quality / Sheet / Lineageの各カードに**Analyze Clothing**を追加。CharacterとReferenceを引き継いでClothing Analyzerを開く。GENERATED_RESULTも対象。遷移だけでは解析/State保存は実行しない。

Clothing Analyzerで明示的に**Save as Character Clothing State**すると、Overviewの**Clothing States**に別snapshotとして表示される。State名・items内の色/素材/装飾・layers・reference IDs・source Asset・作成日時・notes・Profile/LOCKを保持する。所有テーブルはCharacter Managerのcharacter_clothing_states。既存Profile属性、Reference画像、旧clothing自由記述を変更しない。

Preferred clothing Reference、Clothing LOCK警告、VARIABLE属性を解析側へ公開。StateはAnalysis Runと独立した不変snapshotで、更新ではなく新規State保存を使用する。詳細は[CLOTHING_ANALYZER.md](CLOTHING_ANALYZER.md)。
