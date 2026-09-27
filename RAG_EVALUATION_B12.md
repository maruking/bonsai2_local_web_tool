# RAG Real Data Evaluation — B-12

Run ID: `2a3657ac1dd74e2497ea19bb7c9dea65`
Step status: **VERIFY**
Dataset: `C:\Users\maruk\Documents\ai_doc`
Documents: 10; queries: 14 (12 with available ground truth).

## Outcome

Document-level micro recall: **0.7727** (17/22).
Document-level micro precision: **0.5152** (17/33).
Vector decision: **VECTOR_RECOMMENDED_LATER**. No vector or embedding was installed.

FTS5 + substring is useful for exact identifiers and partial feature terms in this dataset, but the evaluated natural-language and historical questions still miss evidence. Improve lexical query normalization and source coverage before a separate vector experiment.

Cross-project queries have no available source in the initial dataset and are excluded from recall/precision denominators.
Relevance is judged at the expected-document level. A hit in an expected file is relevant even if its individual chunk has not been manually annotated; scores are estimates.

## Dataset

bonsai\architecture\ARCHITECTURE.md, bonsai\reports\PHASE_B_REPORT.md, bonsai\usage\CHARACTER_MANAGER.md, bonsai\usage\CHAT_ARCHIVE_RAG.md, bonsai\usage\GENERATION_QA.md, bonsai\usage\IMAGE_TO_VIDEO_PROMPT.md, bonsai\usage\MULTI_CAPTION.md, bonsai\usage\PROMPT_DIALECTS.md, bonsai\usage\QUALITY_GATE.md, bonsai\usage\README.md

## Index

```json
{
  "new": 0,
  "changed": 0,
  "unchanged": 40,
  "failed": 0,
  "started_at": 1790497636.647121,
  "finished_at": 1790497636.706047,
  "scanned_markdown": 10,
  "internal_chats": 30
}
```

## Query results

| ID | Type | Query | Expected | Retrieved (rank order) | Relevant / Irrelevant / Missed | Result | Failure |
|---|---|---|---|---|---|---|---|
| E1 | EXACT | maru.prompt.intent | PHASE_B_REPORT.md, PROMPT_DIALECTS.md | PROMPT_DIALECTS.md, ARCHITECTURE.md, PHASE_B_REPORT.md | 2 / 1 / 0 | GOOD | — |
| E2 | EXACT | character_clothing_states | ARCHITECTURE.md, CHARACTER_MANAGER.md | CHARACTER_MANAGER.md, ARCHITECTURE.md | 2 / 0 / 0 | GOOD | — |
| E3 | EXACT | Laplacian | GENERATION_QA.md | GENERATION_QA.md | 1 / 0 / 0 | GOOD | — |
| P1 | PARTIAL | Prompt Dialect | ARCHITECTURE.md, MULTI_CAPTION.md, PHASE_B_REPORT.md, PROMPT_DIALECTS.md, README.md | PROMPT_DIALECTS.md, PHASE_B_REPORT.md, ARCHITECTURE.md, QUALITY_GATE.md, MULTI_CAPTION.md, IMAGE_TO_VIDEO_PROMPT.md, README.md | 5 / 2 / 0 | GOOD | — |
| P2 | PARTIAL | 透過PNG | PHASE_B_REPORT.md, README.md | PHASE_B_REPORT.md | 1 / 0 / 1 | WEAK | LOW_RECALL |
| P3 | PARTIAL | Retry Conditions | QUALITY_GATE.md | QUALITY_GATE.md, PHASE_B_REPORT.md | 1 / 1 / 0 | GOOD | — |
| N1 | NATURAL_LANGUAGE | Characterの髪色を固定する仕組み | CHARACTER_MANAGER.md | CHARACTER_MANAGER.md, ARCHITECTURE.md, README.md, PHASE_B_REPORT.md, QUALITY_GATE.md | 1 / 4 / 0 | WEAK | LOW_PRECISION |
| N2 | NATURAL_LANGUAGE | 背景を透過してCharacter Referenceとして使う方法 | PHASE_B_REPORT.md, README.md | CHARACTER_MANAGER.md, ARCHITECTURE.md, IMAGE_TO_VIDEO_PROMPT.md, PHASE_B_REPORT.md | 1 / 3 / 1 | WEAK | SEMANTIC_GAP |
| N3 | NATURAL_LANGUAGE | Workbenchでモデルの所在を確認する方法 | ARCHITECTURE.md, README.md | ARCHITECTURE.md, README.md, IMAGE_TO_VIDEO_PROMPT.md, CHAT_ARCHIVE_RAG.md | 2 / 2 / 0 | GOOD | — |
| N4 | NATURAL_LANGUAGE | 画像から動画用のプロンプトを作る手順 | IMAGE_TO_VIDEO_PROMPT.md | PROMPT_DIALECTS.md, ARCHITECTURE.md, QUALITY_GATE.md | 0 / 3 / 1 | FAIL | SEMANTIC_GAP |
| H1 | HISTORICAL | Workflow Analyzer 保留 理由 | ARCHITECTURE.md, PHASE_B_REPORT.md | none | 0 / 0 / 2 | FAIL | NO_RESULT |
| H2 | HISTORICAL | B-9 部分成功 理由 | PHASE_B_REPORT.md | PHASE_B_REPORT.md | 1 / 0 / 0 | GOOD | — |
| C1 | CROSS_PROJECT | Codex Step Tracker status schema | none in dataset | none | 0 / 0 / 0 | FAIL | SOURCE_MISSING |
| C2 | CROSS_PROJECT | Chappy Shared Knowledge Google Drive 同期 | none in dataset | none | 0 / 0 / 0 | FAIL | SOURCE_MISSING |

## Retrieval provenance

### E1 — maru.prompt.intent

Expected: PHASE_B_REPORT.md, PROMPT_DIALECTS.md. Result: GOOD; failure: none.

- Rank 1: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Common Intent / Source` / chunk `5f3de3a93f1dcfb72e1d1f277c557d2f` / fts5_bm25 / relevant — ## Common Intent / Source  `maru.prompt.intent` v1 は `media_type`、`blocks`、`timeline`、`relations`、`source_type`を保持します。Blockには `kind`、`value`、`source`、`key`、`locked`、任意の`relation`があ
- Rank 2: `ARCHITECTURE.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `d56f57c7000991952923ac14b794c80e` / fts5_bm25 / irrelevant — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO time
- Rank 3: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `b7dec56272f709ae66df208fddf84510` / fts5_bm25 / relevant — |#|報告項目|結果| |---|---|---| |1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装| |2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type| |3|Image / Video sepa
- Rank 4: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `aeaed6bd077a286a4694f65fb90f7802` / fts5_bm25 / relevant — |#|報告項目|結果| |---|---|---| |1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装| |2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type| |3|Image / Video sepa

### E2 — character_clothing_states

Expected: ARCHITECTURE.md, CHARACTER_MANAGER.md. Result: GOOD; failure: none.

- Rank 1: `CHARACTER_MANAGER.md` / `Phase B-6 — Clothing States (2026-09-26)` / chunk `a9ca4c73719b2b5c75740c97d5cc1b01` / fts5_bm25 / relevant — # Phase B-6 — Clothing States (2026-09-26)  References → Reference Quality / Sheet / Lineageの各カードに**Analyze Clothing**を追加。CharacterとReferenceを引き継いでClothing Analyzerを開く。GENERATED_RE
- Rank 2: `ARCHITECTURE.md` / `Phase B-6 — Clothing Analyzer (2026-09-26)` / chunk `d5611214bb802a54a0949c9f3b4ec1c9` / fts5_bm25 / relevant — # Phase B-6 — Clothing Analyzer (2026-09-26)  `features/clothing_analyzer`を独立追加。manifestで02 IMAGE / VIDEOとSearch Providerへ登録する。中央Shell/router/navigationへのFeature分岐は追加しない。schema・pro

### E3 — Laplacian

Expected: GENERATION_QA.md. Result: GOOD; failure: none.

- Rank 1: `GENERATION_QA.md` / `Generation QA — Phase B-3 / Deterministic metrics` / chunk `4a277c9c579e5aaecf6a3ed0ecff83a8` / substring / relevant — ## Deterministic metrics  Pillow / NumPyでwidth / height、aspect ratio、file size、alpha presence、透明・半透明面積、外周透過、brightness、contrast、highlight/shadow比率、Laplacian分散blur proxy、edge densit

### P1 — Prompt Dialect

Expected: ARCHITECTURE.md, MULTI_CAPTION.md, PHASE_B_REPORT.md, PROMPT_DIALECTS.md, README.md. Result: GOOD; failure: none.

- Rank 1: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11` / chunk `f4f99322f5e9704656b51a3ce6a51ee2` / fts5_bm25 / relevant — # Prompt Dialect Converter — Phase B-11  **02 IMAGE / VIDEO → Prompt Dialect Converter** は保存済み情報と手入力から共通Intentを作り、CPUだけで画像・動画別のPromptを比較します。Bonsai OFFでも使えます。画像/動画の生成は実行しません。
- Rank 2: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `ea1ae27fc0f83a60173c99c41b88ae6a` / fts5_bm25 / relevant — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  判定 **成功**。02 IMAGE / VIDEOにPrompt Dialect Converterを追加。画像5形式と既存A-2動画4Presetをsource付きCommon IntentからCPUで変換する。LOCK競合を解決
- Rank 3: `ARCHITECTURE.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `d56f57c7000991952923ac14b794c80e` / fts5_bm25 / relevant — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO time
- Rank 4: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Limit / rollback` / chunk `fc0958e277a25d5cf09133819154fac5` / fts5_bm25 / relevant — ## Limit / rollback  自由文の意味解析、AI polish、品質score、モデルごとの未検証特殊tokenはありません。Bonsai呼び出し0、GPU Lease 0。明示IDのないFeature関係は推定しません。Color RecipeがLOCKでBLOCKEDの場合は取り込みを拒否します。画面では保存済みrecord IDを指定す
- Rank 5: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Dialect Registry` / chunk `a6c5499d98f9994b2fe17f358ccb16f8` / fts5_bm25 / relevant — ## Dialect Registry  IMAGE: PONY（短いcomma tags、Negative）、SDXL（tagと簡潔な句、Negative）、FLUX（自然文、Avoid）、KREA2（自然文・編集指示、Avoid）、GENERIC（自然文）。画像5種の名前とNegative/Avoid種別は既存Multi Caption公開契約を参照しま
- Rank 6: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `1590e48e789d35626165594cf5a49449` / fts5_bm25 / relevant — テストA〜T: A–D=画像4Dialect、E–G=LOCK/VARIABLE/競合、H–J=tag/自然文/Negative-Avoid、K–N=保存済みClothing/Color/Composition/Gate、O=VIDEO Plan、P=Bonsai OFF、Q=新規Prompt metadata、R=比較、S=B-10 Prompt meta
- Rank 7: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Negative / Avoid / Model dialect` / chunk `e56d68b94cd806dc88076befda315fea` / fts5_bm25 / irrelevant — ## Negative / Avoid / Model dialect  Multi Captionの既存VARIANTSをowner公開契約で再利用。Pony/SDXLは観測カテゴリに対応する短いNegative候補、FLUX/Krea2/Genericは自然文Avoidを使う。LOCK/Promptの明示制約はSDXL/Ponyでも補助Avoidとして残
- Rank 8: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Common Intent / Source` / chunk `5f3de3a93f1dcfb72e1d1f277c557d2f` / fts5_bm25 / relevant — ## Common Intent / Source  `maru.prompt.intent` v1 は `media_type`、`blocks`、`timeline`、`relations`、`source_type`を保持します。Blockには `kind`、`value`、`source`、`key`、`locked`、任意の`relation`があ
- Rank 9: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / 操作` / chunk `2152810c0a45e591962a70f38ac46895` / fts5_bm25 / relevant — ## 操作  1. Sourceを選ぶ。TEXTは文章をそのまま保持し、意味解析しません。STRUCTUREDはCommon Intent JSON。PROMPT_LIBRARY / CHARACTER / MULTI_CAPTIONは保存済みID。VIDEO_PLANは保存済みVideo Prompt ID、またはPhase A-2形式のPlan JSON
- Rank 10: `MULTI_CAPTION.md` / `Multi Caption — Phase B-1` / chunk `6c86ee79a98ab24d7be20f64f3ea1739` / fts5_bm25 / relevant — # Multi Caption — Phase B-1  Phase B-11のPrompt Dialect Converterは、保存済みRunの**normalized intermediate**を公開読取契約でCommon Intentへ移します。raw engine outputを直接変換せず、既存の5形式・Negative/Avoid判定を共通R
- 8 additional chunks are stored in SQLite.

### P2 — 透過PNG

Expected: PHASE_B_REPORT.md, README.md. Result: WEAK; failure: LOW_RECALL.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `a621c2e6254edb6a64e915a1d92bbed1` / fts5_bm25 / relevant — |#|報告項目|結果| |---|---|---| |1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足| |2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABL

### P3 — Retry Conditions

Expected: QUALITY_GATE.md. Result: GOOD; failure: none.

- Rank 1: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Character Strict / Prompt constraints / Retry Conditions` / chunk `8b2a34994ca940fb89ee4c6d80cfaba9` / fts5_bm25 / relevant — ## Character Strict / Prompt constraints / Retry Conditions  Generalはidentityカテゴリを判定対象外にする。Character StrictはCharacter snapshotを必須とし、LOCK差分・identity・髪・衣服などを修正順で優先する。Vision-only iden
- Rank 2: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Bonsai role / Runtime / Future Retry` / chunk `0e23c9ae01abfa0b882c74ecca44389a` / fts5_bm25 / relevant — ## Bonsai role / Runtime / Future Retry  任意の **Refine Guidance with Bonsaiは今回未実装**。したがってB-4ではJob / Runtime Leaseを追加せず、Bonsai呼出しも画像送信も0。将来文章改善を追加する場合だけ、Gate Packageのテキストを共通Job＋Lease
- Rank 3: `PHASE_B_REPORT.md` / `Phase B report / Phase B-4 — Negative / Quality Gate（2026-09-25）` / chunk `e88f7455d958645d257ba277d0d85a56` / fts5_bm25 / irrelevant — | # | 項目 | 結果 | |---|---|---| |1|B-4|成功。独立Feature、基本CPUスコープの実装・検証・再起動完了| |2|Gate Decision|PASS / REVIEW / RETRY / BLOCK。ルール候補と最終判定・根拠を分離| |3|Source Trust|configのHIGH / MEDIUM / ADV

### N1 — Characterの髪色を固定する仕組み

Expected: CHARACTER_MANAGER.md. Result: WEAK; failure: LOW_PRECISION.

- Rank 1: `CHARACTER_MANAGER.md` / `Character Manager / Phase B-5 — Advanced（2026-09-26） / Coverage presets / Missing References` / chunk `e3f5a8b19f85c6f9ceb523e5089241e3` / ask_retrieval_fts5_bm25 / relevant — ### Coverage presets / Missing References  `config/features/character_manager.json`にGeneral Character / LoRA Dataset / FaceSwap / Character Sheetを定義。Generalは正面・左右45度・左右横顔・全身、LoRAはそ
- Rank 2: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Phase B-5 — Character Manager Advanced` / chunk `25c3d28d9e2ca141d748846e54c69ae6` / ask_retrieval_fts5_bm25 / irrelevant — ## Phase B-5 — Character Manager Advanced  既存Character Manager内を拡張し、Feature数は17のまま。Overview / Profile / References / Coverage / Consistency / Dataset / QA Historyを維持・追加。owner内のadva
- Rank 3: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090 / Phase A — Character Manager v1.4` / chunk `c357b343c0279f3f95e2046f71c17e27` / ask_retrieval_fts5_bm25 / irrelevant — ## Phase A — Character Manager v1.4  Character ManagerでOriginal / Synthetic Reference、属性のLOCK / VARIABLE、Coverage、不足画像の生成準備、Consistency Method、Dataset登録数を管理できます。Vision解析だけBonsaiを起動
- Rank 4: `CHARACTER_MANAGER.md` / `Character Manager` / chunk `a8ecc31e692fa7c7d44e20b297a22531` / ask_retrieval_fts5_bm25 / relevant — # Character Manager  Open **Character Manager** beside Image Tools. Create a Character, add original references, and choose a main image. The Character ID keeps the image relation
- Rank 5: `PHASE_B_REPORT.md` / `Phase B report / Phase B-5 — Character Manager Advanced（2026-09-26）` / chunk `733cba8eb114bc4731421f5525936576` / ask_retrieval_fts5_bm25 / irrelevant — TEST A/B/C/F/I/J/L/M/Nを実UI/APIで確認。D/E/G/H/Kと不正lineage/競合/関連付けは隔離DB fixtureで確認。Oは関連回帰。実UI確認Prompt `b7f5ba93268b4891b7cac4c6581af364` を新規追加し、既存Promptを上書きしていない。Asset・Job件数は不変。詳細：[CHAR
- Rank 6: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Character Strict / Prompt constraints / Retry Conditions` / chunk `8b2a34994ca940fb89ee4c6d80cfaba9` / ask_retrieval_fts5_bm25 / irrelevant — ## Character Strict / Prompt constraints / Retry Conditions  Generalはidentityカテゴリを判定対象外にする。Character StrictはCharacter snapshotを必須とし、LOCK差分・identity・髪・衣服などを修正順で優先する。Vision-only iden

### N2 — 背景を透過してCharacter Referenceとして使う方法

Expected: PHASE_B_REPORT.md, README.md. Result: WEAK; failure: SEMANTIC_GAP.

- Rank 1: `CHARACTER_MANAGER.md` / `Character Manager / Phase B-5 — Advanced（2026-09-26） / Reference metadata / Character Sheet / Synthetic lineage` / chunk `dab3d1edf47260217d05797a953686eb` / ask_retrieval_fts5_bm25 / irrelevant — ### Reference metadata / Character Sheet / Synthetic lineage  従来のType・view・framing・body coverage・expression・clothing（Clothing State）・Workflow/Model・Prompt・created・notesを継続使用。DATASE
- Rank 2: `CHARACTER_MANAGER.md` / `Character Manager / Phase B-5 — Advanced（2026-09-26） / Architecture / validation / known limits` / chunk `8af22e78bf4e22e71234bfa5a82366f9` / ask_retrieval_fts5_bm25 / irrelevant — ### Architecture / validation / known limits  既存Feature内のadvanced service/repository、coverage、prompting、relations、frontend advanced moduleへ分離。追加schemaはcharacter_reference_details /
- Rank 3: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Phase B-5 — Character Manager Advanced` / chunk `25c3d28d9e2ca141d748846e54c69ae6` / ask_retrieval_fts5_bm25 / irrelevant — ## Phase B-5 — Character Manager Advanced  既存Character Manager内を拡張し、Feature数は17のまま。Overview / Profile / References / Coverage / Consistency / Dataset / QA Historyを維持・追加。owner内のadva
- Rank 4: `IMAGE_TO_VIDEO_PROMPT.md` / `Image → Video Prompt — Phase A-2 / Record schema and VRAM` / chunk `50ef17cf2e24e841628952c4f2893b90` / ask_retrieval_fts5_bm25 / irrelevant — ## Record schema and VRAM  既存Prompt Libraryの`type='Video'`（UIではVIDEO）を使用。新DBは作らない。`model` / `model_type`にTarget名、`prompt`に手動編集済み文章、対応Targetのみ`negative_prompt`を保存する。  `metadata`には`s
- Rank 5: `PHASE_B_REPORT.md` / `Phase B report / Phase B-5 — Character Manager Advanced（2026-09-26）` / chunk `6b44b3b16753aaf487d138991a9f4e5c` / ask_retrieval_fts5_bm25 / relevant — | # | 項目 | 結果 | |---|---|---| |1|B-5|成功。既存Feature内を拡張、基本CPUスコープを実装・検証| |2|Overview|Main Reference、種類別件数、更新日、Profile/Coverage/Dataset/QA/Methodsを表示| |3|Profile completeness|Defined

### N3 — Workbenchでモデルの所在を確認する方法

Expected: ARCHITECTURE.md, README.md. Result: GOOD; failure: none.

- Rank 1: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Dependency / Compatibility` / chunk `1f99c76a2a62768022357bde7ad195a4` / ask_retrieval_fts5_bm25 / relevant — ## Dependency / Compatibility  新規Feature → Core契約 / 注入Serviceのみ。bootstrap → 実装組立て。Transport → Route契約。Service → 自機能Repository / Runtime。Featureからappへの逆importは禁止。  `workbench.py` と
- Rank 2: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090` / chunk `d73ab86030556871234962e525af8ba7` / ask_retrieval_fts5_bm25 / relevant — # MARU Local AI Workbench — Bonsai 2 / RTX 4090  配置先は **C:\Users\maruk\Models\Bonsai-demo** に統一しました。旧Dドライブのパスは使用しません。 現在の共有GPU向け運用は、下記Web UI起動後にBonsaiを必要時だけロードする方式です。 測定結果と用途ごとの評価は
- Rank 3: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture` / chunk `e307b2f9991344f1a8c0c3c6cd59bdeb` / ask_retrieval_fts5_bm25 / relevant — # MARU Local AI Workbench — Architecture  更新日: 2026-09-25。**Architecture Migration Stage 0〜6、Phase A-3 Workflow Library、Phase A-4 Model Registry、Phase B-1 Multi Caption、Phase B-2 W
- Rank 4: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090 / Prompt Studio / File Analysis（v1.1） / 配置済みモデル` / chunk `0ab9f9aabe11cbf5dcef1006b051ae28` / ask_retrieval_fts5_bm25 / relevant — ### 配置済みモデル  - Text: `C:\Users\maruk\Models\Bonsai-demo\Ternary-Bonsai-2-27B-PTQ1_0.gguf` - Vision: `C:\Users\maruk\Models\Bonsai-demo\vision\Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf`
- Rank 5: `IMAGE_TO_VIDEO_PROMPT.md` / `Image → Video Prompt — Phase A-2 / Architecture` / chunk `b59f119b30add5145e4635fdecea2319` / ask_retrieval_fts5_bm25 / irrelevant — ## Architecture  - `webui/video_prompt.py`: 観察JSONの検証、Vision、決定的Motion Planner、Timeline検証、PresetによるPrompt組立、Libraryへの橋渡し。解析結果とPlanは独立している。 - `webui/static/video-prompt.js` / `.css`
- Rank 6: `CHAT_ARCHIVE_RAG.md` / `Chat Archive RAG / 使い方` / chunk `c8b01cc73496bd1f30385acace6b1539` / ask_retrieval_fts5_bm25 / irrelevant — ## 使い方  1. `http://bonsai_local.net/#/knowledge` のChat Archive RAGを開く。 2. 対象は `C:\Users\maruk\Documents\ai_doc`（Collection: Default）。Markdownを用意した後、Refresh Indexを押す。Workbenchは原本を移動

### N4 — 画像から動画用のプロンプトを作る手順

Expected: IMAGE_TO_VIDEO_PROMPT.md. Result: FAIL; failure: SEMANTIC_GAP.

- Rank 1: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11` / chunk `f4f99322f5e9704656b51a3ce6a51ee2` / ask_retrieval_fts5_bm25 / irrelevant — # Prompt Dialect Converter — Phase B-11  **02 IMAGE / VIDEO → Prompt Dialect Converter** は保存済み情報と手入力から共通Intentを作り、CPUだけで画像・動画別のPromptを比較します。Bonsai OFFでも使えます。画像/動画の生成は実行しません。
- Rank 2: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Phase A / A-2の業務機能` / chunk `f464af62b10ecd82d2e39516e0f50c59` / ask_retrieval_fts5_bm25 / irrelevant — ## Phase A / A-2の業務機能  CharacterのProfile / Reference provenance / Coverage / LOCK / USER_DEFINED保護を維持。Vision提案の適用は既存の手動操作で、Coverageは登録slotの充足度であり画質・同一性スコアではない。  Image → Video Promp
- Rank 3: `ARCHITECTURE.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `d56f57c7000991952923ac14b794c80e` / ask_retrieval_fts5_bm25 / irrelevant — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO time
- Rank 4: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / QA Snapshot / STALE / Persistence / Search` / chunk `32e440148d2312e0878dd74e6afbdcdd` / ask_retrieval_fts5_bm25 / irrelevant — ## QA Snapshot / STALE / Persistence / Search  追加table `quality_gate_runs` がQA全文snapshot、QA ID/version/hash、ルール全文/version/hash、初期Package、最終Decision、ユーザー上書き、Notes、日時、編集versionを保持。候補

### H1 — Workflow Analyzer 保留 理由

Expected: ARCHITECTURE.md, PHASE_B_REPORT.md. Result: FAIL; failure: NO_RESULT.


### H2 — B-9 部分成功 理由

Expected: PHASE_B_REPORT.md. Result: GOOD; failure: none.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B report / Phase B-2 — Workflow Analyzer（2026-09-25）` / chunk `d8219b288656f07b93f371acf72309f5` / substring / relevant — ## Phase B-2 — Workflow Analyzer（2026-09-25）  独立Featureを04 COMFYUIへ追加し、Workbench再起動まで実施。判定は部分成功。原本編集0、新package0、一括AI解析0。Phase B-3は未着手。  | # | 項目 | 結果 | |---|---|---| |1|全体|部分成功。CPU
- Rank 2: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `a621c2e6254edb6a64e915a1d92bbed1` / substring / relevant — |#|報告項目|結果| |---|---|---| |1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足| |2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABL

### C1 — Codex Step Tracker status schema

Expected: none available. Result: FAIL; failure: SOURCE_MISSING.


### C2 — Chappy Shared Knowledge Google Drive 同期

Expected: none available. Result: FAIL; failure: SOURCE_MISSING.


## Result Compression

```json
{
  "summary": "14 queries, document recall 0.7727, precision 0.5152",
  "facts": [
    "Dataset: 9 expected document names across scored queries",
    "Failed queries: 4; weak queries: 3"
  ],
  "decisions": [
    "VECTOR_RECOMMENDED_LATER"
  ],
  "limitations": [
    "Document-level relevance labels; individual chunks are not independently judged",
    "Only the current 10-file ai_doc dataset was evaluated; cross-project source coverage is absent"
  ],
  "failed_cases": [
    "P2",
    "N1",
    "N2",
    "N4",
    "H1",
    "C1",
    "C2"
  ],
  "reusable_lessons": [
    "Keep exact/partial and natural-language query outcomes separate before considering vector retrieval"
  ],
  "source_refs": [
    "ARCHITECTURE.md",
    "CHARACTER_MANAGER.md",
    "GENERATION_QA.md",
    "MULTI_CAPTION.md",
    "PHASE_B_REPORT.md",
    "PROMPT_DIALECTS.md",
    "QUALITY_GATE.md",
    "README.md"
  ]
}
```

## Knowledge Candidates

- `f56b1cdb2fa944f7b56a346ac87ffd47` **DECISION / REVIEW_REQUIRED**: B-12 does not introduce vector or embedding retrieval; reassess after more source coverage and natural-language tests. Evidence: vector_decision:VECTOR_RECOMMENDED_LATER.
- `da445674ee794cdeb94338c0e8665965` **KNOWN_LIMITATION / REVIEW_REQUIRED**: Natural-language wording missed expected documents in this B-12 query set. Evidence: query:N2, query:N4.
- `a28437011ff34842a96d2351b7f652ea` **CONSTRAINT / REVIEW_REQUIRED**: The initial ai_doc dataset contains Bonsai documents only; cross-project retrieval cannot be validated from it. Evidence: query:C1, query:C2.

No accepted shared knowledge write, Google Drive sync, raw-source edit, vector index, or embedding operation was performed.
