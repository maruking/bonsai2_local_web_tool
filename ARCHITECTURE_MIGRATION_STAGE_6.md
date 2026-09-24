# Architecture Migration — Stage 6

実施日: 2026-09-24。Stage 0〜5承認後の実装。branch: codex/architecture-stage-6。

## 判定

**Stage 6の基盤実装は成功。Stage 0〜6の承認範囲を完了。** 指定Archiveは空のため実Markdown資料の品質評価は未実施。既存Chatと明示的な合成資料で動作を検証した。Vector/Hybridは利用可能な既存embedding構成がなく未実装。新業務Featureへは進まない。

## 25項目の完了報告

| # | 項目 | 結果 |
|---|---|---|
| 1 | Stage 6 | 成功。実Archive品質・Vectorは下記制限あり |
| 2 | Search Provider | Query/filter/pagination/DTO/navigation/source_type/score_typeを共通化。Provider登録拡張試験通過 |
| 3 | Global Search | 独立Feature。Prompt/Character/Chat/ArchiveをProvider別表示 |
| 4 | Prompt Search | 全件Python filterをbounded SQLへ。Title/Prompt/Negative/Tags/Model/Model Type/Encoder/Memo/Analysis |
| 5 | Character Search | Name/Tags/Notes/Description/Attributes。検索からrecordへ直接遷移を実確認 |
| 6 | Chat Search | Title/Preset/Message content/metadata、日付。既存履歴も検索可能 |
| 7 | Chat DB統合 | 29 chats / 56 messagesの全列・ID・順序を共有DBへ一致コピー。新規QA後は30/58 |
| 8 | 旧Chat DB | read-only archiveとして現位置に保持。通常接続なし、dual writeなし |
| 9 | Chat Archive RAG | 01 AIにFeature追加。検索、Source閲覧、質問、状態、folder設定 |
| 10 | Markdown Index | 指定ai_docは0件。別フォルダーの2資料で実機検証し、最後に対象から除外 |
| 11 | Chunk数 | 検証終了時32。ready内部Chat 30、missingの試験Markdown 2。新規検索対象30 |
| 12 | Incremental | new/changed/unchanged/missing/reconnect/duplicate/failed、Source transaction、取消を検証 |
| 13 | FTS5日本語 | unicode61 tokenとsubstringの差を実測。「顔補正」「王女」はfallbackで取得 |
| 14 | Embedding / Vector | 設定済み文検索modelなし。Protocolのみ。追加downloadなし |
| 15 | Ask Archive | 実BonsaiでH3比較計画を回答。根拠なし質問ではmodel_used=false |
| 16 | Citation | 番号/title/file/heading/chunk/hash/本文snapshot。UIで出典表示・再読込復元を確認 |
| 17 | Lease / VRAM | 共通GPU Job/Runtime Lease。実推論中Lease、終了後0。最終Bonsai OFF、idle 15分 |
| 18 | Compatibility | 不要Chat旧DB binding/重複migration起動/未使用connect shimを削除。残存を分類 |
| 19 | Pagination | Prompt/Character/Chatは既定50。Search最大50。53件fixtureでページ間重複なし |
| 20 | 既存回帰 | Chat/Studio/WD14/Character/Video/Library/Image Tools/Downloader/Jobs/Runtimeを確認 |
| 21 | データ保持 | 移行前全業務行と755ファイルを保持。FK違反0/integrity ok |
| 22 | 新package | なし。モデル追加・Vector DB導入なし |
| 23 | 残るdebt | legacy業務service adapter、substring scan、簡易日本語query、実Archive評価、Vector |
| 24 | Migration完了 | Stage 0〜6の合意範囲を完了。巨大単一ファイルへ新機能を追加しない拡張基盤を実証 |
| 25 | Backup / rollback | 下記backup、Stage 5 checkpoint、Chat単独Repository切替手順を用意 |

## 構造とAPI

SearchService/SearchProvider/VectorProviderはwebui/backend/services/search.py。共通契約だけを中央に置き、各Featureのsearch.pyがProviderを登録する。StructuredProviderはowner定義のSQLと値parameterを用い、limit+1で次ページを判定。substringのscoreはnull、FTS5 bm25は小さい順。Provider間のスコア加算・正規化は行わない。

Global Searchはfeatures/global_search。RAGはfeatures/chat_archive_rag内にbackend.py、service.py、repository.py、chunking.py、migrations、frontendを分離。中央index.htmlへ固有UIは追加しない。新Providerを一時Featureで追加するテストでは中央SearchService/bootstrapのbyte一致を確認した。

| API | 内容 |
|---|---|
| POST /api/global_search | query, filters, providers, limit, offset → groups |
| POST /api/chat_archive_rag | status/open/sources/source/chunk/search/settings |
| POST /api/v1/jobs | chat_archive_ragのrag_index / ask_archive |
| GET /api/chats?limit=50&offset=0 | 既存array形式を維持したページ一覧 |

RAG tableはknowledge_sources/chunks/fts/index_state。Source単位でChunks/FTSと同時commitする。Rebuildでも事前全消去なし。原本read-only、重複は表示のみ、missing/failedは検索から除外。Internal ChatはChat Repositoryを直接読み、Markdownを複製しない。仕様・上限・メタデータ解釈はCHAT_ARCHIVE_RAG.mdに記載。

Askは既存workbench.completionをadapter経由で呼び、Stage 5 Lease/Tokenizer/Runtimeを使用。独自start/stopはない。最大6 chunks、Sourceあたり2、5000文字/推定3500 tokens、回答512 tokens。回答中の引用はJob結果にsnapshot保存。HTMLはplain text表示、外部embedding/LLM通信なし。

## Chat移行

停止・backup後、scripts/integrate_chat.pyでplan→明示apply。旧DBはmode=roで接続。衝突IDは同一行の場合のみ許容し、異なる内容なら全コピーtransactionをrollback。中央Migration RunnerがChat 001/002とRAG 001を共有DBへ適用。既存001 SQLのchecksumは変更していない。

旧29 chats / 56 messagesの全列をID順で照合したlogical SHA256:

`5bb58f69d0f1686cf3cf12a56160e6a412e2f858b829e8e1b10631006caea196`

通常のChatRepositoryはcore.config.DB → shared_data/maru_workbench.dbのみへ接続する。旧project/data/chats.sqlite3はReadOnly属性、最終更新16:05:55のまま。Sharedへ追加したQA会話は「Stage 6 migration QA. Reply exactly STAGE6_OK.」の1件・2 messages。既存会話は上書きなし。

SQLite backup APIによるコピーと旧DBの物理hashは異なる。差分はheader offset 27/43/95（change counter/schema cookie/version-valid-for）だけで、全payload・全table行は一致。全ファイルhash一致と誤って報告しない。旧DB現在SHA256は `97f1b6d2ff8ee08afe253158be4f1c80e19cce2905b8818aeba7a11a6e5b2244`。

## 検証

- Stage 6隔離12 tests: chunk/code/turn、FTS日本語、差分/missing/reconnect/重複、失敗隔離、transaction取消、実Job取消、budget/grounding/path privacy、Chat全列移行とcollision、53件pagination、中央変更不要Provider拡張。
- 既存Job 19、Data 17、Registry 11、Frontend Python 4 / Node 7、Video 6、Character deterministic、Library CRUD/Version/JSON roundtrip、Downloader mock CDN/Rangeを通過。
- 実機: WD14 CPU、SDXL/Pony Bonsai OFF、Vision、Krea2/FLUX、text/code analysis、export、Bonsai再ロード・解放。Image Tools resize/crop/PNG/JPEG/WEBP/AVIF/20件ZIP・上限・未導入model拒否。
- Browser: 全11 Feature表示、既存Chat open/新規Chat/message、Global検索→Archive/Character、RAG回答/引用本文/画面復帰/再読込、script本文が文字として表示されscript要素0、Bonsai OFF検索。console error 0。
- Live RAG: 合成資料の「0.25と0.35の比較計画」「実施結果なし」を取得し引用付き回答。根拠なしqueryでは回答生成なし。cold launch約3.79秒、推論約3.51秒、TTFT約0.42秒、GPU全体peak約9701 MiB。性能は小規模合成試験の1回値。
- Runtime途中でExcel/Steam UIが未分類として待機。両実行ファイルの有効署名（Microsoft/Valve）を確認し、既存desktop_process_pathsへ正確なpathを追加。未知process/VRAM不足の待機を維持。外部process停止なし。
- 新しい取消試験でDB write-lock中に取消通知が遅れる問題を発見。durable cancel書込み前のメモリ通知を追加し、Source transaction内checkpointが取消を検出しrollbackできることを確認。

実データ検索（HTTP含む単発時間。試験Markdown除外後）:

| Query | Prompt | Chat | Archive | 時間ms |
|---|---:|---:|---:|---:|
| MiniMax H3 | 1 | 0 | 0 | 12.11 |
| Face Refine | 0 | 0 | 0 | 12.23 |
| Tower Manager | 0 | 4 | 4 | 11.39 |
| Krea2 | 2 | 0 | 0 | 21.77 |
| Bonsai | 1 | 8 | 8 | 14.28 |
| 王女 | 0 | 4 | 4 | 11.69 |
| ComfyUI | 0 | 3 | 3 | 8.35 |

CharacterのPrincess検索は1件。Face Refineは実データに根拠がなく0件。合成資料では6 query全て取得。これを実Archiveのrecall/precision評価としない。FTS unicode61では日本語の途中語を拾えずsubstring fallbackが必要だった。

Evidence（ローカルresults、Git対象外）: stage6-unit-tests.json / stage6-live.json / stage6-final-live.json / stage6-data-verification.json / stage6-chat-transfer.json / workbench-tests.json / utility-tests.json / v13-unit-tests.json。再検証用コードはtests/test_stage6.py、tests/test_stage6_live.py、scripts/verify_stage6_data.py。

## データ保全

Backup比較でPrompt 7、Version 11、Character 1、Attributes 13、References 2、Methods 8、Analyses 1、Dataset 0、既存Asset 170、Relation 15、Job 31、Event 293、Output 39を含む全既存行を保持。追加の試験成果物は削除しない。既存755データファイルのSHA256一致。shared/legacyともintegrity_check=ok、foreign_key_check=0。Asset監査missing/changed/incomplete/unreferencedすべて0。指定ai_docにWorkbenchが作成したファイルは0。

## Compatibility監査

| 分類 | 対象 / Owner | 理由・代替・削除時リスク |
|---|---|---|
| REMOVE NOW（実施） | 旧Chat DB runtime binding / Chat | 共有Repositoryへ切替。旧ファイルは削除しない |
| REMOVE NOW（実施） | 旧Chat migrationの二重起動 / Migration | shared Runnerに一本化。旧DBへの不要writeを除去 |
| REMOVE NOW（実施） | prompt_library.connect shim / Prompt | production呼出しなし。testのみDatabaseFactoryへ変更 |
| KEEP TEMPORARILY | LegacyService・依存注入 / Backend | 既存業務algorithmのadapter。将来owner serviceへ移設。今消すとStudio/Image/Video等が停止 |
| KEEP TEMPORARILY | workbench completion adapter / RAG・Studio | 既存Lease/Tokenizerを再利用。将来Inference Service契約へ。重複Runtimeを作らない |
| KEEP TEMPORARILY | public facade内部の旧module呼出し / 各Feature | 公開契約は維持し実装を段階移設。直接削除はFeature間契約破壊 |
| KEEP TEMPORARILY | utilities.json fallback / Config | 旧設定互換。完全移行・検証後のみ削除 |
| KEEP TEMPORARILY | legacy file layout/storage mapping / Storage | 元画像・Job JSON・既存export参照の保護。Asset ID化完了後に再検討 |
| KEEP TEMPORARILY | benchmark Monitor loader / Runtime metrics | 既存測定系を利用。独立metrics adapterへ移す余地 |
| KEEP PERMANENTLY | public service/API URL/同期互換入口 / API owner | 利用者契約として維持。内部実装はJobへ集約 |
| KEEP PERMANENTLY | app.py launcher、Start/Stop scripts、Alias Bridge / Core | 安定した起動・URL契約。小さい入口は肥大化ではない |
| KEEP PERMANENTLY | historical migration SQL/checksum・旧Chat archive / Data | 再現性とrollback。自動削除しない |

## 残る制限と完了範囲

実Archiveは未準備、embeddingは未構成。Vector品質/速度/VRAM比較なし。substring SQLとChat group_concatは大規模scanが残る。自然文の語抽出は簡易で類義語検索ではない。FTS一致があるとsubstring-only候補は混在しない。長大code/段落は目安chunk長を超える。folderが一時的に利用不可でもmissingになる。変更前Source全版の保存はなく、回答citation snapshotを保持。中断中の生成はcooperative cancelであり即時停止を保証しない。詳細はCHAT_ARCHIVE_RAG.md。

Stage 0〜2で登録・ルーティング、Stage 3でES Modules/Shell、Stage 4でData/公開Service、Stage 5でJobs/Runtime、Stage 6でSearch/Chat/Knowledgeを分離した。ARCHITECTURE.mdはこの実装と検証を記述したMarkdown文書であり、特定frameworkで生成したアプリではない。アプリはHTML/CSS/vanilla JavaScript ES Modules、Python標準http.server、SQLite。React/Vue/TypeScript/FastAPI/Flaskへの移行はしていない。

## Backupとrollback

開始時checkpoint: **0356d08**。Workbench停止、Bonsai OFF、active Job/Lease 0でbackup。

Backup: `C:\Users\maruk\Models\Bonsai-demo\backups\architecture-stage-6-20260924-171505`。project/config/assets/shared-data、2 DBのSQLite backup、SHA256.json、database-inspection.json、checkpoint.txtを保存。migration直前の共有DB backupもbackups/stage6-pre-migration-日時.dbに保持。

全体rollbackは、現在の追加データを先に別backupしWorkbenchを停止する。0356d08のコード・対応configと開始時の2 DBを同じ時点で復元する。共有DBだけ戻すと現行起動診断/Chat接続と不一致になる。開始時以降のQAやユーザー追加を捨てないため、現行DBは別名保管してから行う。実データ上ではrollbackを実行していない。

### Chatだけ旧正本へ戻す手順（未実行）

1. Workbench停止、Lease/Job停止確認。共有DBと旧DBを双方backup。共有DB追加分（現在QA 1 chat / 2 messages）を別途保管し、必要なら衝突検査付きで旧DBへ移す計画を作る。旧DBへ無条件上書きしない。
2. 旧DBの全行・integrityを検査後、再び書込正本にする場合だけReadOnly属性を解除する。旧DB保管コピーはread-onlyのまま残す。
3. webui/backend/core/config.pyのChat用DBをLEGACY_CHAT_DBに切り替える。bootstrapのChatRepositoryはこのDBを使う。共有DBのJob/Asset/Prompt等の接続先は変えない。
4. bootstrapのchat_import_state検査は共有DB接続へ明示する（旧DBにはこのtableがない）。共有migration診断はshared DBに維持。旧Chat DBを新shared migration対象にしない。
5. features/chat/search.pyはcontext.chat.repository.connectを用いるowner Providerへ切り替える。現在のshared StructuredProviderのままにすると新旧Chatが食い違う。RAG internal Chatはcontext.chat.repositoryなので切替先を追従する。Refresh Indexを実行する。
6. 旧履歴open、新規QA会話/message、旧DBだけの件数増加、shared Chat不変、Search/RAG一致を検証してから通常利用へ戻す。移行前時点に全体を戻す場合は上記コード個別編集ではなく0356d08と対応backup一式を使う。

通常運用でこの切替を行う必要はない。新旧dual writeや自動切替は実装していない。
