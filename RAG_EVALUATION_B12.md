# RAG Real Data Evaluation — B-12

Run ID: `86b2548b1e7349d3a1df04b2d84c7d3c`
Step status: **DONE**
Dataset: `C:\Users\maruk\Documents\ai_doc`
Documents: 10; queries: 14 (12 with available ground truth).

## Outcome

Document-level micro recall: **1.0** (22/22).
Document-level micro precision: **0.7857** (22/28).
Top-6 chunk precision: **0.8** (28/35).
Retrieval failures: **0**; source coverage failures: **2**.
Vector decision: **INSUFFICIENT_EVIDENCE**. No vector or embedding was installed.

Step status judges the 12 queries with available ground truth. C1/C2 remain SOURCE_COVERAGE_FAIL and are not claimed as retrieval successes.

FTS5 + substring with bounded deterministic alias expansion is evaluated here. Read the query outcomes before deciding whether a separate vector experiment is justified.

Cross-project queries have no available source in the initial dataset and are excluded from recall/precision denominators.
Document relevance and chunk relevance are separate. Chunk labels use explicit per-query evidence concepts and are deterministic proxies, not independent human judgments. Top-k is the first six returned chunks or fewer when fewer exist.

## Dataset

bonsai\architecture\ARCHITECTURE.md, bonsai\reports\PHASE_B_REPORT.md, bonsai\usage\CHARACTER_MANAGER.md, bonsai\usage\CHAT_ARCHIVE_RAG.md, bonsai\usage\GENERATION_QA.md, bonsai\usage\IMAGE_TO_VIDEO_PROMPT.md, bonsai\usage\MULTI_CAPTION.md, bonsai\usage\PROMPT_DIALECTS.md, bonsai\usage\QUALITY_GATE.md, bonsai\usage\README.md

## Index

```json
{
  "new": 0,
  "changed": 0,
  "unchanged": 40,
  "failed": 0,
  "started_at": 1790506211.3934572,
  "finished_at": 1790506211.4412653,
  "scanned_markdown": 10,
  "internal_chats": 30
}
```

## Query results

| ID | Type | Query | Expected | Retrieved (rank order) | Document relevant / irrelevant / missed | Chunk relevant / irrelevant (top 6) | First relevant rank | Result | Chunk quality | Failure category |
|---|---|---|---|---|---|---|---|---|---|---|
| E1 | EXACT | maru.prompt.intent | PHASE_B_REPORT.md, PROMPT_DIALECTS.md | PROMPT_DIALECTS.md, ARCHITECTURE.md, PHASE_B_REPORT.md | 2 / 1 / 0 | 3 / 1 | 1 | GOOD | GOOD | — |
| E2 | EXACT | character_clothing_states | ARCHITECTURE.md, CHARACTER_MANAGER.md | CHARACTER_MANAGER.md, ARCHITECTURE.md | 2 / 0 / 0 | 2 / 0 | 1 | GOOD | GOOD | — |
| E3 | EXACT | Laplacian | GENERATION_QA.md | GENERATION_QA.md | 1 / 0 / 0 | 1 / 0 | 1 | GOOD | GOOD | — |
| P1 | PARTIAL | Prompt Dialect | ARCHITECTURE.md, MULTI_CAPTION.md, PHASE_B_REPORT.md, PROMPT_DIALECTS.md, README.md | PROMPT_DIALECTS.md, PHASE_B_REPORT.md, ARCHITECTURE.md, QUALITY_GATE.md, MULTI_CAPTION.md, IMAGE_TO_VIDEO_PROMPT.md, README.md | 5 / 2 / 0 | 6 / 0 | 1 | GOOD | GOOD | — |
| P2 | PARTIAL | 透過PNG | PHASE_B_REPORT.md, README.md | PHASE_B_REPORT.md, ARCHITECTURE.md, README.md | 2 / 1 / 0 | 5 / 1 | 1 | GOOD | GOOD | — |
| P3 | PARTIAL | Retry Conditions | QUALITY_GATE.md | QUALITY_GATE.md, PHASE_B_REPORT.md | 1 / 1 / 0 | 2 / 1 | 1 | GOOD | GOOD | — |
| N1 | NATURAL_LANGUAGE | Characterの髪色を固定する仕組み | CHARACTER_MANAGER.md | CHARACTER_MANAGER.md | 1 / 0 / 0 | 2 / 0 | 1 | GOOD | GOOD | — |
| N2 | NATURAL_LANGUAGE | 背景を透過してCharacter Referenceとして使う方法 | PHASE_B_REPORT.md, README.md | PHASE_B_REPORT.md, ARCHITECTURE.md, README.md | 2 / 1 / 0 | 3 / 1 | 1 | GOOD | GOOD | — |
| N3 | NATURAL_LANGUAGE | Workbenchでモデルの所在を確認する方法 | ARCHITECTURE.md, README.md | ARCHITECTURE.md, README.md | 2 / 0 / 0 | 1 / 1 | 1 | GOOD | GOOD | — |
| N4 | NATURAL_LANGUAGE | 画像から動画用のプロンプトを作る手順 | IMAGE_TO_VIDEO_PROMPT.md | IMAGE_TO_VIDEO_PROMPT.md | 1 / 0 / 0 | 1 / 0 | 1 | GOOD | GOOD | — |
| H1 | HISTORICAL | Workflow Analyzer 保留 理由 | ARCHITECTURE.md, PHASE_B_REPORT.md | PHASE_B_REPORT.md, ARCHITECTURE.md | 2 / 0 / 0 | 1 / 1 | 1 | GOOD | GOOD | — |
| H2 | HISTORICAL | B-9 部分成功 理由 | PHASE_B_REPORT.md | PHASE_B_REPORT.md | 1 / 0 / 0 | 1 / 1 | 2 | GOOD | GOOD | — |
| C1 | CROSS_PROJECT | Codex Step Tracker status schema | none in dataset | none | 0 / 0 / 0 | 0 / 0 | — | FAIL | NOT_SCORED | SOURCE_COVERAGE_FAIL |
| C2 | CROSS_PROJECT | Chappy Shared Knowledge Google Drive 同期 | none in dataset | none | 0 / 0 / 0 | 0 / 0 | — | FAIL | NOT_SCORED | SOURCE_COVERAGE_FAIL |

## Retrieval provenance

### E1 — maru.prompt.intent

Expected: PHASE_B_REPORT.md, PROMPT_DIALECTS.md. Result: GOOD; failure: none.

- Rank 1: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Common Intent / Source` / chunk `5f3de3a93f1dcfb72e1d1f277c557d2f` / fts5_bm25 / document=True, chunk=True — ## Common Intent / Source  `maru.prompt.intent` v1 は `media_type`、`blocks`、`timeline`、`relations`、`source_type`を保持します。Blockには `kind`、`value`、`source`、`key`、`locked`、任意の`relation`があ
- Rank 2: `ARCHITECTURE.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `d56f57c7000991952923ac14b794c80e` / fts5_bm25 / document=False, chunk=False — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO time
- Rank 3: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `b7dec56272f709ae66df208fddf84510` / fts5_bm25 / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装| |2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type| |3|Image / Video sepa
- Rank 4: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `aeaed6bd077a286a4694f65fb90f7802` / fts5_bm25 / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-11判定|成功。独立Feature、CPU変換、履歴、Prompt新規保存を実装| |2|Common Intent|`maru.prompt.intent` v1、media/blocks/timeline/relations/source_type| |3|Image / Video sepa

### E2 — character_clothing_states

Expected: ARCHITECTURE.md, CHARACTER_MANAGER.md. Result: GOOD; failure: none.

- Rank 1: `CHARACTER_MANAGER.md` / `Phase B-6 — Clothing States (2026-09-26)` / chunk `a9ca4c73719b2b5c75740c97d5cc1b01` / fts5_bm25 / document=True, chunk=True — # Phase B-6 — Clothing States (2026-09-26)  References → Reference Quality / Sheet / Lineageの各カードに**Analyze Clothing**を追加。CharacterとReferenceを引き継いでClothing Analyzerを開く。GENERATED_RE
- Rank 2: `ARCHITECTURE.md` / `Phase B-6 — Clothing Analyzer (2026-09-26)` / chunk `d5611214bb802a54a0949c9f3b4ec1c9` / fts5_bm25 / document=True, chunk=True — # Phase B-6 — Clothing Analyzer (2026-09-26)  `features/clothing_analyzer`を独立追加。manifestで02 IMAGE / VIDEOとSearch Providerへ登録する。中央Shell/router/navigationへのFeature分岐は追加しない。schema・pro

### E3 — Laplacian

Expected: GENERATION_QA.md. Result: GOOD; failure: none.

- Rank 1: `GENERATION_QA.md` / `Generation QA — Phase B-3 / Deterministic metrics` / chunk `4a277c9c579e5aaecf6a3ed0ecff83a8` / substring / document=True, chunk=True — ## Deterministic metrics  Pillow / NumPyでwidth / height、aspect ratio、file size、alpha presence、透明・半透明面積、外周透過、brightness、contrast、highlight/shadow比率、Laplacian分散blur proxy、edge densit

### P1 — Prompt Dialect

Expected: ARCHITECTURE.md, MULTI_CAPTION.md, PHASE_B_REPORT.md, PROMPT_DIALECTS.md, README.md. Result: GOOD; failure: none.

- Rank 1: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11` / chunk `f4f99322f5e9704656b51a3ce6a51ee2` / fts5_bm25 / document=True, chunk=True — # Prompt Dialect Converter — Phase B-11  **02 IMAGE / VIDEO → Prompt Dialect Converter** は保存済み情報と手入力から共通Intentを作り、CPUだけで画像・動画別のPromptを比較します。Bonsai OFFでも使えます。画像/動画の生成は実行しません。
- Rank 2: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `ea1ae27fc0f83a60173c99c41b88ae6a` / fts5_bm25 / document=True, chunk=True — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  判定 **成功**。02 IMAGE / VIDEOにPrompt Dialect Converterを追加。画像5形式と既存A-2動画4Presetをsource付きCommon IntentからCPUで変換する。LOCK競合を解決
- Rank 3: `ARCHITECTURE.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `d56f57c7000991952923ac14b794c80e` / fts5_bm25 / document=True, chunk=True — # Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)  23番目のFeature `features/prompt_dialects` を02 IMAGE / VIDEOへ登録。Common Intent v1はsource付きBlock、LOCK、relations、VIDEO time
- Rank 4: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Limit / rollback` / chunk `fc0958e277a25d5cf09133819154fac5` / fts5_bm25 / document=True, chunk=True — ## Limit / rollback  自由文の意味解析、AI polish、品質score、モデルごとの未検証特殊tokenはありません。Bonsai呼び出し0、GPU Lease 0。明示IDのないFeature関係は推定しません。Color RecipeがLOCKでBLOCKEDの場合は取り込みを拒否します。画面では保存済みrecord IDを指定す
- Rank 5: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Dialect Registry` / chunk `a6c5499d98f9994b2fe17f358ccb16f8` / fts5_bm25 / document=True, chunk=True — ## Dialect Registry  IMAGE: PONY（短いcomma tags、Negative）、SDXL（tagと簡潔な句、Negative）、FLUX（自然文、Avoid）、KREA2（自然文・編集指示、Avoid）、GENERIC（自然文）。画像5種の名前とNegative/Avoid種別は既存Multi Caption公開契約を参照しま
- Rank 6: `PHASE_B_REPORT.md` / `Phase B-11 — Prompt Dialect Converter Advanced (2026-09-27)` / chunk `1590e48e789d35626165594cf5a49449` / fts5_bm25 / document=True, chunk=True — テストA〜T: A–D=画像4Dialect、E–G=LOCK/VARIABLE/競合、H–J=tag/自然文/Negative-Avoid、K–N=保存済みClothing/Color/Composition/Gate、O=VIDEO Plan、P=Bonsai OFF、Q=新規Prompt metadata、R=比較、S=B-10 Prompt meta
- Rank 7: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Negative / Avoid / Model dialect` / chunk `e56d68b94cd806dc88076befda315fea` / fts5_bm25 / document=False, chunk=False — ## Negative / Avoid / Model dialect  Multi Captionの既存VARIANTSをowner公開契約で再利用。Pony/SDXLは観測カテゴリに対応する短いNegative候補、FLUX/Krea2/Genericは自然文Avoidを使う。LOCK/Promptの明示制約はSDXL/Ponyでも補助Avoidとして残
- Rank 8: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / Common Intent / Source` / chunk `5f3de3a93f1dcfb72e1d1f277c557d2f` / fts5_bm25 / document=True, chunk=True — ## Common Intent / Source  `maru.prompt.intent` v1 は `media_type`、`blocks`、`timeline`、`relations`、`source_type`を保持します。Blockには `kind`、`value`、`source`、`key`、`locked`、任意の`relation`があ
- Rank 9: `PROMPT_DIALECTS.md` / `Prompt Dialect Converter — Phase B-11 / 操作` / chunk `2152810c0a45e591962a70f38ac46895` / fts5_bm25 / document=True, chunk=True — ## 操作  1. Sourceを選ぶ。TEXTは文章をそのまま保持し、意味解析しません。STRUCTUREDはCommon Intent JSON。PROMPT_LIBRARY / CHARACTER / MULTI_CAPTIONは保存済みID。VIDEO_PLANは保存済みVideo Prompt ID、またはPhase A-2形式のPlan JSON
- Rank 10: `MULTI_CAPTION.md` / `Multi Caption — Phase B-1` / chunk `6c86ee79a98ab24d7be20f64f3ea1739` / fts5_bm25 / document=True, chunk=True — # Multi Caption — Phase B-1  Phase B-11のPrompt Dialect Converterは、保存済みRunの**normalized intermediate**を公開読取契約でCommon Intentへ移します。raw engine outputを直接変換せず、既存の5形式・Negative/Avoid判定を共通R
- 8 additional chunks are stored in SQLite.

### P2 — 透過PNG

Expected: PHASE_B_REPORT.md, README.md. Result: GOOD; failure: none.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `c8e9329c227cbba68534ef2c3c349c26` / fts5_bm25 / document=True, chunk=True — # Phase B-9 — Advanced Background Remove (2026-09-26)  判定は**部分成功**。U2Netpによる実画像1枚の透過PNG生成・保存・review・Character関連をBonsai OFFの実画面で確認した。複数backendのCompare処理は一時fixtureで確認したが、実環境は実行可能engi
- Rank 2: `ARCHITECTURE.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `afd53b5eb97b2164045a62238a73182d` / fts5_bm25 / document=False, chunk=False — # Phase B-9 — Advanced Background Remove (2026-09-26)  21番目のFeature `features/advanced_background_remove` を02 IMAGE / VIDEOへ追加。manifest登録、backend/service/repository、discovery、画素cha
- Rank 3: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `a621c2e6254edb6a64e915a1d92bbed1` / fts5_bm25 / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足| |2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABL
- Rank 4: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090 / Utility Tabs v1.3` / chunk `b72b9f30f3bbf522e59d780d882eeed1` / fts5_bm25 / document=True, chunk=True — ## Utility Tabs v1.3  Prompt Studioの編集可能な最終Prompt欄から **Save to Prompt Library** → 確認Dialogで直接保存できます。 Model Type・採用Tags・Analysis・元画像・WD14 raw scoresを引き継ぎます。保存後は **Open in Prompt Lib
- Rank 5: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `2bd4f7ebfcd7ce273dabe2bbfc05c22c` / fts5_bm25 / document=True, chunk=True — テストA〜L: AはPNG/JPEG/WEBP upload・Bはbackend状態・C/Dは単純背景/細edge推奨・Eは実U2Netp透過出力・Fは2 backend一時fixture・G/Hはreview/Character非破壊・IはBonsai OFF実画面・Jは元bytes保持・KはHistory/Search再表示・Lは関連回帰で確認。実画面f
- Rank 6: `PHASE_B_REPORT.md` / `Phase B-10 — Batch Metadata Export (2026-09-27)` / chunk `9415f6f2c5d582fccbb6cf400104df9f` / fts5_bm25 / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-10判定|成功。実ファイル・履歴・再表示、Bonsai OFFで確認| |2|Asset selection|共有Asset Serviceのbounded DB検索、明示checkbox| |3|Batch selection|複数ページをまたぐ選択保持。1〜100件、重複ID拒否。全件自動選択

### P3 — Retry Conditions

Expected: QUALITY_GATE.md. Result: GOOD; failure: none.

- Rank 1: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Character Strict / Prompt constraints / Retry Conditions` / chunk `8b2a34994ca940fb89ee4c6d80cfaba9` / fts5_bm25 / document=True, chunk=True — ## Character Strict / Prompt constraints / Retry Conditions  Generalはidentityカテゴリを判定対象外にする。Character StrictはCharacter snapshotを必須とし、LOCK差分・identity・髪・衣服などを修正順で優先する。Vision-only iden
- Rank 2: `QUALITY_GATE.md` / `Phase B-4 — Negative / Quality Gate / Bonsai role / Runtime / Future Retry` / chunk `0e23c9ae01abfa0b882c74ecca44389a` / fts5_bm25 / document=True, chunk=True — ## Bonsai role / Runtime / Future Retry  任意の **Refine Guidance with Bonsaiは今回未実装**。したがってB-4ではJob / Runtime Leaseを追加せず、Bonsai呼出しも画像送信も0。将来文章改善を追加する場合だけ、Gate Packageのテキストを共通Job＋Lease
- Rank 3: `PHASE_B_REPORT.md` / `Phase B report / Phase B-4 — Negative / Quality Gate（2026-09-25）` / chunk `e88f7455d958645d257ba277d0d85a56` / fts5_bm25 / document=False, chunk=False — | # | 項目 | 結果 | |---|---|---| |1|B-4|成功。独立Feature、基本CPUスコープの実装・検証・再起動完了| |2|Gate Decision|PASS / REVIEW / RETRY / BLOCK。ルール候補と最終判定・根拠を分離| |3|Source Trust|configのHIGH / MEDIUM / ADV

### N1 — Characterの髪色を固定する仕組み

Expected: CHARACTER_MANAGER.md. Result: GOOD; failure: none.

- Rank 1: `CHARACTER_MANAGER.md` / `Character Manager` / chunk `a8ecc31e692fa7c7d44e20b297a22531` / ask_retrieval_fts5_bm25 / document=True, chunk=True — # Character Manager  Open **Character Manager** beside Image Tools. Create a Character, add original references, and choose a main image. The Character ID keeps the image relation
- Rank 2: `CHARACTER_MANAGER.md` / `Character Manager / Phase B-5 — Advanced（2026-09-26） / Prompt generation / Library save` / chunk `511549cba4aeb8a10ad02f384cd93763` / ask_retrieval_fts5_bm25 / document=True, chunk=True — ### Prompt generation / Library save  CPUでIDENTITY / HAIR / FACE / BODY / CLOTHING / ACCESSORIES / ACTION / SCENE / CAMERA / STYLE / CONSISTENCY INSTRUCTIONを分離。既存Target presetのtags

### N2 — 背景を透過してCharacter Referenceとして使う方法

Expected: PHASE_B_REPORT.md, README.md. Result: GOOD; failure: none.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `c8e9329c227cbba68534ef2c3c349c26` / ask_retrieval_fts5_bm25 / document=True, chunk=True — # Phase B-9 — Advanced Background Remove (2026-09-26)  判定は**部分成功**。U2Netpによる実画像1枚の透過PNG生成・保存・review・Character関連をBonsai OFFの実画面で確認した。複数backendのCompare処理は一時fixtureで確認したが、実環境は実行可能engi
- Rank 2: `ARCHITECTURE.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `afd53b5eb97b2164045a62238a73182d` / ask_retrieval_fts5_bm25 / document=False, chunk=False — # Phase B-9 — Advanced Background Remove (2026-09-26)  21番目のFeature `features/advanced_background_remove` を02 IMAGE / VIDEOへ追加。manifest登録、backend/service/repository、discovery、画素cha
- Rank 3: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `a621c2e6254edb6a64e915a1d92bbed1` / ask_retrieval_fts5_bm25 / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足| |2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABL
- Rank 4: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090 / Utility Tabs v1.3` / chunk `b72b9f30f3bbf522e59d780d882eeed1` / ask_retrieval_fts5_bm25 / document=True, chunk=True — ## Utility Tabs v1.3  Prompt Studioの編集可能な最終Prompt欄から **Save to Prompt Library** → 確認Dialogで直接保存できます。 Model Type・採用Tags・Analysis・元画像・WD14 raw scoresを引き継ぎます。保存後は **Open in Prompt Lib

### N3 — Workbenchでモデルの所在を確認する方法

Expected: ARCHITECTURE.md, README.md. Result: GOOD; failure: none.

- Rank 1: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Phase A-4 Model Registry（2026-09-24）` / chunk `ecdc0231529921f517e59ed55d98f3d2` / ask_retrieval_fts5_bm25 / document=True, chunk=True — ## Phase A-4 Model Registry（2026-09-24）  `features/model_registry/` が既存Maintenance adapter、Repository、Storage availability、Model/Location identity、Workflow照合、Frontendを所有。`config/st
- Rank 2: `README.md` / `MARU Local AI Workbench — Bonsai 2 / RTX 4090 / Prompt Studio / File Analysis（v1.1） / 配置済みモデル` / chunk `0ab9f9aabe11cbf5dcef1006b051ae28` / ask_retrieval_fts5_bm25 / document=True, chunk=False — ### 配置済みモデル  - Text: `C:\Users\maruk\Models\Bonsai-demo\Ternary-Bonsai-2-27B-PTQ1_0.gguf` - Vision: `C:\Users\maruk\Models\Bonsai-demo\vision\Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf`

### N4 — 画像から動画用のプロンプトを作る手順

Expected: IMAGE_TO_VIDEO_PROMPT.md. Result: GOOD; failure: none.

- Rank 1: `IMAGE_TO_VIDEO_PROMPT.md` / `Image → Video Prompt — Phase A-2` / chunk `a35b20d8645d1da013db30cc0e9bf1ef` / ask_retrieval_fts5_bm25 / document=True, chunk=True — # Image → Video Prompt — Phase A-2  `http://127.0.0.1:8765/` の **Image → Video Prompt [VRAM]** を開く。  1. PNG / JPG / JPEG / WEBPをドロップするか、保存済み画像、Character Referenceを選ぶ。共通Uploadの制限は8

### H1 — Workflow Analyzer 保留 理由

Expected: ARCHITECTURE.md, PHASE_B_REPORT.md. Result: GOOD; failure: none.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B report / Phase B-3 — Generation QA（2026-09-25）` / chunk `a4b657810379ebc4cf0bd0796a745dac` / substring / document=True, chunk=True — ## Phase B-3 — Generation QA（2026-09-25）  B-2はユーザー指示により保留。既存実装を保持し、そのコードは変更していない。B-3を独立Featureとして実装。総合判定は部分成功。B-4には進んでいない。
- Rank 2: `ARCHITECTURE.md` / `MARU Local AI Workbench — Architecture / Phase B-2 — Workflow Analyzer` / chunk `93109aec3e4fd17bffee6b027daeda66` / fts5_bm25 / document=True, chunk=False — ## Phase B-2 — Workflow Analyzer  15番目のFeatureとして04 COMFYUIへ追加。Workflow Library Detailからrecord IDを渡して開く。構造解析はCPU、Explain / Askのみ共通Job / Bonsai Lease。中央Shell / app.py / Router / Sea

### H2 — B-9 部分成功 理由

Expected: PHASE_B_REPORT.md. Result: GOOD; failure: none.

- Rank 1: `PHASE_B_REPORT.md` / `Phase B report / Phase B-2 — Workflow Analyzer（2026-09-25）` / chunk `d8219b288656f07b93f371acf72309f5` / substring / document=True, chunk=False — ## Phase B-2 — Workflow Analyzer（2026-09-25）  独立Featureを04 COMFYUIへ追加し、Workbench再起動まで実施。判定は部分成功。原本編集0、新package0、一括AI解析0。Phase B-3は未着手。  | # | 項目 | 結果 | |---|---|---| |1|全体|部分成功。CPU
- Rank 2: `PHASE_B_REPORT.md` / `Phase B-9 — Advanced Background Remove (2026-09-26)` / chunk `a621c2e6254edb6a64e915a1d92bbed1` / substring / document=True, chunk=True — |#|報告項目|結果| |---|---|---| |1|B-9成功 / 部分成功 / 失敗|部分成功。単一backend実行は成功、実backend間Compareは環境不足| |2|Backend discovery|Image Tools所有registry・runtimeを読取り、AVAILABLE/NOT_CONFIGURED/UNAVAILABL

### C1 — Codex Step Tracker status schema

Expected: none available. Result: FAIL; failure: SOURCE_MISSING.


### C2 — Chappy Shared Knowledge Google Drive 同期

Expected: none available. Result: FAIL; failure: SOURCE_MISSING.


## Result Compression

```json
{
  "summary": "14 queries, document recall 1.0, precision 0.7857",
  "facts": [
    "Dataset: 9 expected document names across scored queries",
    "Failed queries: 2; weak queries: 0"
  ],
  "decisions": [
    "INSUFFICIENT_EVIDENCE"
  ],
  "limitations": [
    "Chunk labels use explicit query evidence concepts; these are deterministic proxies, not independent human judgments",
    "Cross-project source coverage is absent from the curated dataset"
  ],
  "failed_cases": [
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
    "IMAGE_TO_VIDEO_PROMPT.md",
    "MULTI_CAPTION.md",
    "PHASE_B_REPORT.md",
    "PROMPT_DIALECTS.md",
    "QUALITY_GATE.md",
    "README.md"
  ]
}
```

## Knowledge Candidates

- `39f6b32d902c419ca750780bc2060625` **DECISION / REVIEW_REQUIRED**: B-12 does not introduce vector or embedding retrieval; reassess after more source coverage and natural-language tests. Evidence: vector_decision:INSUFFICIENT_EVIDENCE.
- `a1ab1edab25d4066abad5936970405d8` **CONSTRAINT / REVIEW_REQUIRED**: The initial ai_doc dataset contains Bonsai documents only; cross-project retrieval cannot be validated from it. Evidence: query:C1, query:C2.

No accepted shared knowledge write, Google Drive sync, raw-source edit, vector index, or embedding operation was performed.

## Before / After — same 14 queries and source bytes

Baseline `a766caa805d241f9a7c79857531b3b95` → improvement `86b2548b1e7349d3a1df04b2d84c7d3c`.
Old chunk scores were calculated retrospectively with the new explicit evidence rules; the old run was not modified.

| ID | Old → new result | First relevant chunk rank | Document relevant / irrelevant | Top-6 chunk relevant / irrelevant | Reason |
|---|---|---|---|---|---|
| C1 | FAIL → FAIL | — → — | 0/0 → 0/0 | 0/0 → 0/0 | unchanged search path; chunk labels re-evaluated |
| C2 | FAIL → FAIL | — → — | 0/0 → 0/0 | 0/0 → 0/0 | unchanged search path; chunk labels re-evaluated |
| E1 | GOOD → GOOD | 1 → 1 | 2/1 → 2/1 | 3/1 → 3/1 | unchanged search path; chunk labels re-evaluated |
| E2 | GOOD → GOOD | 1 → 1 | 2/0 → 2/0 | 2/0 → 2/0 | unchanged search path; chunk labels re-evaluated |
| E3 | GOOD → GOOD | 1 → 1 | 1/0 → 1/0 | 1/0 → 1/0 | unchanged search path; chunk labels re-evaluated |
| H1 | GOOD → GOOD | 1 → 1 | 2/0 → 2/0 | 1/5 → 1/1 | alias expansion and evidence ranking |
| H2 | GOOD → GOOD | 2 → 2 | 1/0 → 1/0 | 1/1 → 1/1 | unchanged search path; chunk labels re-evaluated |
| N1 | WEAK → GOOD | 1 → 1 | 1/3 → 1/0 | 2/4 → 2/0 | alias expansion and evidence ranking |
| N2 | GOOD → GOOD | 1 → 1 | 2/1 → 2/1 | 3/1 → 3/1 | alias expansion and evidence ranking |
| N3 | GOOD → GOOD | 3 → 1 | 2/2 → 2/0 | 1/5 → 1/1 | alias expansion and evidence ranking |
| N4 | WEAK → GOOD | 1 → 1 | 1/2 → 1/0 | 1/5 → 1/0 | alias expansion and evidence ranking |
| P1 | GOOD → GOOD | 1 → 1 | 5/2 → 5/2 | 6/0 → 6/0 | unchanged search path; chunk labels re-evaluated |
| P2 | GOOD → GOOD | 1 → 1 | 2/1 → 2/1 | 5/1 → 5/1 | alias expansion and evidence ranking |
| P3 | GOOD → GOOD | 1 → 1 | 1/1 → 1/1 | 2/1 → 2/1 | unchanged search path; chunk labels re-evaluated |

Backup before this run: `C:\Users\maruk\Models\Bonsai-demo\backups\b12-improvement-20260927-195011.db`.

## Ranking pass assessment

**結果: DONE（資料が存在する12 Queryの検索品質）。** 文書Recall 1.0000を維持し、文書Precision 0.6286→0.7857、Top-6 Chunk Precision 0.5385→0.8000。Exact 3件・Partial 3件は全てGOODを維持、Natural 4件・Historical 2件もGOOD。Retrieval FAIL 0、Semantic Gap 0。C1/C2は元資料不在の`SOURCE_COVERAGE_FAIL` 2件を維持し、Cross Project検索を成功と見なさない。

N1は正解Chunk 1位を維持し、不要Chunk 4→0。N3のModel Registry固有Chunkは3→1位、不要Chunk 5→1。N4の操作手順Chunkは1位を維持し、不要Chunk 5→0。H1の保留理由Chunkは1位を維持し、不要Chunk 5→1。根拠を含む期待文書はすべて維持した。行別の文書と順位は上の比較表と`results/b12_improvement_86b2548b1e7349d3a1df04b2d84c7d3c.json`を参照。

RankingはQuery IDと期待文書名を使わず、Feature名・見出し・概念の充足・操作/LOCK/所在/保留理由のIntentを採点。原文/既知Alias一致を補助し、FTS5/substringを維持。手順質問のArchitecture/Schema節を減点し、既知Feature質問は最高Scoreから大きく離れた候補をTop-kから外す。保留理由はSourceごと1 Chunkへ抑制。既存のChunk hash重複除外と`max_per_source=2`を維持し、Embedding/LLM rerankerや新packageは使用しない。詳細は[B12_QUERY_NORMALIZATION.md](B12_QUERY_NORMALIZATION.md)。

Vector判断は`INSUFFICIENT_EVIDENCE`を維持。新Candidate 2件は全件`REVIEW_REQUIRED`で、旧Run/Candidateを保持した。Shared Knowledge書込0、Google Drive同期0、Bonsai呼出0、Vector/Embedding 0、既存Raw Source変更0、migration 0。B-12テスト3件とStage 6回帰12件が成功。DB integrity `ok`、FK違反0。残る制限は、10文書の小さなCorpusに対する閾値調整を別Corpusで未検証であることと、Chunk関連ラベルが人手判定ではないこと。次はC1/C2の正式資料が利用可能になった時だけSource Coverageを別評価する。ローカルcommitのみでpushなし。
