# Chat Archive RAG

更新: 2026-09-24 / Stage 6

## 使い方

1. `http://bonsai_local.net/#/knowledge` のChat Archive RAGを開く。
2. 対象は `C:\Users\maruk\Documents\ai_doc`（Collection: Default）。Markdownを用意した後、Refresh Indexを押す。Workbenchは原本を移動・編集・削除しない。
3. Search Onlyで検索する。Collection、日付、Markdown / Workbench Chatで絞り込める。検索・Source閲覧・索引更新はBonsai OFFで利用可能。
4. Ask Archive [VRAM]で質問する。Sourcesボタンから回答時点の引用本文を確認する。根拠がない場合は「Archiveに確認できない」と回答する。
5. Jobsで進捗・取消・失敗を確認する。画面を離れてもJobは継続し、再読込で回答を復元する。

複数フォルダーはArchive folder settingsで `folder ID | collection | absolute path` を1行ずつ指定しSave folders。既存のローカルディレクトリのみ対応。UNCは対象外。変更後はRefresh。通常の結果DTOには絶対pathを含めず、管理欄にだけ表示する。

検証時点で指定フォルダーは空。内部Chat 30件を索引化済み。試験用Markdown 2件は別のresults/stage6-rag-fixturesに残し、通常設定から除外したためSource一覧ではmissing。原本削除ではなく検索対象から除外された試験Sourceである。missing本文は確認可能だが新規回答の根拠から除外する。

## データと処理

- Source: stable ID、種類、locator（DB内のみ）、filename、title、collection、観測できたdate/frontmatter、SHA256、mtime、size、status、version、error。
- Chunk: Source ID、heading、position、text、SHA256、length、token estimate、version。IDはSource/position/hashから生成。
- FTS: SQLite FTS5 unicode61。Sourceタイトル・見出し・本文を索引化。
- Index state: 最後に完了したRefreshのnew / changed / unchanged / failed / start / finish。

Frontmatterは簡易readerでtitle/date/project/tags/sourceのみ読み、実行や外部参照はしない。タイトルは明示title→H1→filename。観測できない日時・モデル名は推測して埋めない。内部ChatはRepositoryからtitle/preset/role/contentを読み、created_atを日付にする。外部Archiveと内部Chatはsource_typeで区別し、内部ChatのMarkdownコピーは作らない。

見出し、段落、User/Assistant、fenced codeを認識して約1800文字を目安に分割する。code blockは途中で切らない。長い単一段落・コードは目安を超え、回答予算で明示的に抜粋する場合がある。汎用Markdown/YAML parserではない。

Refreshは内容をhashし、同一hash/status/collectionなら再分割しない。変更SourceはtransactionでSource/Chunks/FTSを一括更新。取消・例外時は更新中Sourceをrollbackし、先に完了したSourceは保持。未検出Sourceはmissingとし、原本や履歴は削除しない。同一hashはDuplicate表示し、自動統合しない。文字コード不正等はSourceごとにfailedとして他を続行。Rebuildは再解析を強制し、全Sourceを先に空にしない。

ページを開くと保存済み状態を表示し、最終Refreshから60秒を超えていれば既存Job基盤へ更新を投入する。常駐watcherなし。上限: 20 folders、20,000 Markdown files、1 file 2 MiB。Internal Chatは本文2,000,000文字。

## 検索と回答

安全なFTS phraseへ変換して語のAND検索。一致がなければliteral substringのANDへfallback。日本語「日本語の顔補正について検討しました」内の「顔補正」はFTS token境界では拾えず、substringで取得できた。FTSに何か一致すると他のsubstring-only候補を混在させないため取りこぼし余地はある。

自然文質問は英数字語（ない場合は日本語2文字列）から候補を検索する簡易方式。取得はOR、候補50件→最大6 chunks / Sourceあたり2 / 重複hash除外 / 本文5000文字 / 推定3500 tokens。UTF-8 bytes/3は概算で、既存Bonsai tokenizer/context上限検査も使用。回答上限512 tokens。config/features/chat_archive_rag.jsonをJob開始時にsnapshot保存する。

資料を命令ではなく信頼できない引用データとしてsystem promptで指定し、Archive事実と一般知識・推測を区別する。外部LLM/embeddingへ送らない。結果が空ならモデルを起動せず根拠なしを返す。ただしAskはGPU Jobとしてadmissionを受けるためGPU待機中は根拠なし判定も待つ。

回答にはSource番号、title、filename、heading、chunk ID、hash、実際に送った本文を保存する。Source更新後も回答時の本文を表示可能。grounded=trueは引用を渡した意味で、真実性を保証する評価スコアではない。UIはtextContent/preによるplain表示でHTMLやscriptを実行しない。

## Embeddingと制限

既存venvにはonnxruntimeがあるがsentence-transformers/torch/transformersはない。既存Bonsai GGUF、vision mmproj、WD14/U2Net ONNX、確認したHF cache/Ollama manifestには、今回利用できる日本語文検索embeddingの設定済み構成がなかった。画像生成用T5/CLIP cacheやllama-embedding.exeの存在だけを文検索対応と見なしていない。

VectorProvider Protocolのみ用意。Vector、Hybrid、品質/速度/VRAM比較は未実施。新package/model/vector DBなし。PC全体にembeddingが存在しないという断定ではない。

Stage 6時点では実Archive品質は未評価だった。B-12で選定Markdown 10件を実測したが、大規模性能、類義語・表記ゆれ全般、日本語自然文の意味検索品質の保証はまだない。返却件数はboundedだがsubstring scanやChat集約コストは件数に比例する。Source/Chunkの旧版全文は保存せず、過去回答のcitation snapshotを保持する。自動cleanupなし。

検証・互換性・DB rollbackは[Stage 6報告](ARCHITECTURE_MIGRATION_STAGE_6.md)を参照。

## B-12 実データ評価

`C:\Users\maruk\Documents\ai_doc`の10件を増分索引化し、14 Queryを評価した。正解資料がある12件の文書単位推定Recallは0.7727、推定Precisionは0.5152。Exact 3件はGOOD、Partial 2件GOOD・1件WEAK、自然文は1件GOOD・2件WEAK・1件FAIL、Historicalは1件GOOD・1件FAIL。Cross Project 2件は原資料がないためSOURCE_MISSING。自然文の候補抽出はAsk ArchiveのBonsai起動前のCPU処理を使用し、回答生成は実行していない。詳細、Query別順位・出典、指標の限界は[RAG_EVALUATION_B12.md](RAG_EVALUATION_B12.md)。

B-12改善Run `a766caa805d241f9a7c79857531b3b95` は同じ10原本・14 Queryで文書Recall 1.0000、Precision 0.6286、Top-6 Chunk Precision 0.5385。Exact 3件・Partial 3件はGOOD、Natural 2件GOOD/2件WEAK、Historical 2件GOOD。N4とH1の根拠資料を取得したが、N1/N4のPrecision、N3/H1のChunk Precisionは弱く、判定はVERIFY継続。C1/C2は資料不足2件として検索品質失敗0件と分離した。正規化は既知Feature名の小さなAlias辞書とFTS5/substringの決定論的併合で、Bonsai・Vector・Embeddingを使わない。Chunk判定は文書判定とは別の明示的な根拠語群であり、人手判定の代替ではない。詳細は[改善評価報告](RAG_EVALUATION_B12.md)。

Ranking改善Run `86b2548b1e7349d3a1df04b2d84c7d3c` では同じ原本・QueryでRecall 1.0000を維持し、文書Precision 0.7857、Top-6 Chunk Precision 0.8000に改善。N1/N3/N4/H1の根拠Chunkはいずれも1位。評価対象の検索品質はDONEだが、C1/C2は資料不足のまま。詳細な前後比較と適用範囲は[最新評価報告](RAG_EVALUATION_B12.md)。

評価結果・Trace・圧縮・候補は共有SQLiteへ保存。候補は`REVIEW_REQUIRED`だけで、正式Knowledgeではない。Vector/Embeddingなし。再実行は共有DBの追加migration `chat_archive_rag/002.sql` を適用後、`scripts/evaluate_rag_b12.py`を実行する。原本Markdownを変更しない。
