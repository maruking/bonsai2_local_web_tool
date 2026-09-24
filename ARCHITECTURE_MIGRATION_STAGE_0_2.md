# ARCHITECTURE MIGRATION — Stage 0〜2

実施日: 2026-09-24
結果: **Stage 0〜2は承認範囲内で成功。Stage 3以降には進まず、レビュー待ち。**
対象: `C:\Users\maruk\Models\Bonsai-demo\projects\bonsai2-poc`

## 1. 実施範囲と結果

| Stage | 結果 |
|---|---|
| 0 | サービス停止、外部snapshot、SQLite Backup API、integrity_check、ローカルGit baseline、移行前主要機能試験 |
| 1 | 7 FeatureのJSON manifest、Registry、validation、依存解決、障害隔離、enabled override、metadata API |
| 2 | HTTP/静的配信/Range/Alias、Chat Service/Repository、既存Runtime、Feature Router、bootstrapの分離。app逆import解消 |

FrontendのES Modules化、navigation生成、Shared DBの全面Repository化、migration台帳、Asset移動、Runtime lease/Job Queue、Search、Chat DB統合は未実施。React/FastAPI/Alembic/Redis/Docker等の新規packageは導入していない。hosts、Firewall、LAN公開範囲を変更していない。

## 2. Stage 0 / Backup / Git

詳細は `MIGRATION_BASELINE.md`。

- 開始時はGit未管理。既存ファイルを保全後にlocal repositoryを初期化した。
- branch: `codex/architecture-stage-0-2`。Baseline commit: `325886a`。
- 今回の実装commitはこのbranchの `Implement architecture migration Stage 0-2`。commit IDは `git log` で確認できる。
- remote未作成・pushなし。venv、data、results、cacheはGit対象外。
- Backup: `C:\Users\maruk\Models\Bonsai-demo\backups\architecture-stage-0-2-20260924-124233`。
- 既存Stop scriptで停止後、projectとshared assetsをコピーし、2 DBをSQLite Backup APIで取得。初期snapshotは415ファイル、約75 MB、SHA256.json付き。
- 両DBの整合性はok。モデル本体/venv/llama.cppは変更せず、backup対象外。
- `baseline-results/`へ移行前試験結果を別途保存。移行後の結果はproject/results内。

ローカルGitを導入した理由は、ソース変更をレビューし、データを戻さずコードだけrollbackできるようにするため。global Git設定は変更せず、commitコマンド内だけローカル作業用authorを指定した。

## 3. Registry implementation / Manifest format

実装: `webui/backend/core/registry.py`、`features/*/feature.json`、`config/features.json`。

起動時に管理コード配下からmanifestを読み、validationとdependency resolutionを完了してから有効Feature entryを登録する。Registryは特定Feature名で分岐しない。

| field | 契約 |
|---|---|
| id | 小文字英数underscoreの安定ID。先頭は英字 |
| version | Featureの3成分version |
| manifest_version | 現在1のみ |
| name / section / order | 表示名、ai/image_video/library/comfyui/system、整数順序 |
| page_route | 将来Frontend用route metadata。現時点でURL配信を追加するものではない |
| frontend.entry / style / template | project相対の実在ファイル、未使用ならnullまたは空list。既存Featureはlegacy-classicを明記 |
| api_prefix | Feature API名前空間。重複不可。既存互換URL aliasはrouterで宣言 |
| backend_entry | project内のPython entry。存在とproject外への逸脱を検査 |
| vram | none / conditional / required |
| operations | 操作名 → vram、必要ならruntime capability名 |
| provides | 公開能力metadata。今は説明・将来拡張用で、DIコンテナの自動bindingではない |
| requires | 必須Feature ID。欠落・disabled・invalidは利用側をinvalidにする |
| optional | 存在しなくても登録可能な連携先。必要操作時にavailabilityを確認 |
| default_enabled | boolean。config/features.jsonのID→booleanで上書き |

`routes(context)` は `Route(method, pattern, handler, body_limit)` を返す。patternはfullmatchの正規表現。handlerは `(body, params)` を受け取り、JSON互換値またはResponseを返す。静的binary/MIME/RangeはTransportが扱う。

各entryは専用packageとして読み込むため、Feature配下の `.service` 相対importが可能。sys.pathを追加する必要はない。entryのimport段階でモデル起動やDB書込みを行わず、必要な初期化は組立て時に行う。

### Validation / Failure isolation

- ID、page_route、api_prefix重複、manifest version、entry、section、enabled型を検証。
- 必須依存の欠落と循環をentry import前に検出。disabled manifestの循環も検査。
- 同じID等が競合した場合は競合した全Featureをinvalidにする。列挙順に依存して一方を選ばない。
- 不正JSONやschema不正はvalidation_errorsへ記録し、独立Featureを継続。
- entryのimport/route登録失敗は当該Featureをinvalidにし、必須依存するFeatureも登録しない。
- Core routeとの同一method/pattern衝突は拒否。正規表現の任意の意味的重なりを完全証明するvalidatorではないため、新規routeは固有prefix下に置く。
- 未知のenabled上書きIDはvalidation_errorsへ記録。
- 起動時の記録は `results/feature-registry.json`。これは起動時snapshot。現在のruntime可用性は `/api/features` を使う。
- malformedな全体configや必須Core設定の失敗まで無条件に継続する設計ではない。

### 登録Featureと互換URL

| ID | Router / service | 既存URLの補足 |
|---|---|---|
| chat | ChatService → ChatRepository / Runtime | /api/chatsに加え/api/chatと/api/presetsを保持 |
| workbench | 既存workbenchをfacade経由 | /api/workbench/*、VisionとWD14はこのFeatureのoperation |
| image_tools | 既存image_tools | /api/images/*に加え/api/utilities/infoを保持 |
| prompt_library | 既存prompt_library | /api/library action API / assets |
| character_manager | 既存character_manager | /api/characters action API / assets |
| video_prompt | 既存video_prompt | /api/video-prompt action API |
| media_downloader | 既存media_downloader | /api/downloader / preview |

## 4. Enabled / Disabled / Runtime

`config/features.json` は現在 `{}`。全Featureのdefault_enabled=trueを使用。例として `{"video_prompt": false}` を設定し再起動すると、そのFeatureを登録しない。データ削除処理は実装していない。disabled APIは404となる。

必須依存するFeatureも利用不可になる。例: Libraryは現legacyのStudio bridgeのためworkbenchを必須依存にしている。これはStage 4で依存を細かくするまでの保守的な境界で、Bonsai OFFとは別問題。

Bonsai OFFでもCharacterのbrowse/edit/coverage/promptはavailable、analyzeはruntime_unavailableとして返す。既存の推論APIはAuto Loadを維持するので、metadataのavailableは「現在runtimeが稼働しているか」であり、今後の自動起動成功を保証・禁止するものではない。WD14 readinessはCPUモデルfile、Image Tools readinessは設定済みモデルの存在を確認する。画像モデル全体のreadinessは各モデルの成功保証ではなく、詳細は従来のutilities/infoに残る。

FrontendはStage 3前のためmetadataからnavigationを生成していない。disableしたタブは画面に残り、呼出しは404になる。全Feature enabledの通常運用を復元済み。VideoのCharacter関係指定はCharacter Feature availabilityを確認するが、独立したManual PlanはCharacter disabledでも使える。

## 5. Backend separation / app.py

| 処理 | 移行前 | 移行後 |
|---|---|---|
| Launcher entry | app.pyに全体が集中 | app.pyはbootstrap.mainを呼ぶ5行 |
| HTTP / JSON / Host / Origin / body limit / errors / Range | app.Handler | backend/transport/http.py |
| Alias Bridge | app.AliasProxy | backend/transport/alias.py |
| Static public files | appのURL分岐 | backend/services/static.py + Core routes |
| Feature API dispatch | appのif列 | features/<id>/backend.py → Registry登録RouteTable |
| Chat generation | app.generate | backend/services/chat.py |
| Chat SQL | app.db/各処理のSQL | backend/repositories/chat.py + services/database.py |
| Runtime起動/停止/idle | app.Manager | backend/services/runtime.py（既存アルゴリズムを保持） |
| Windows / GPU | appの関数 | backend/adapters/platform.py |
| 組立て | app.main | backend/bootstrap.py |

app.pyは580行→5行。ただし行数減だけを成功条件とはしていない。Feature追加時にbootstrap/中央routerを編集せず、Feature entryがrouteを返して登録されることを実HTTPで検証した。

旧URL、同じPOSTサイズ制限、同じ静的ファイル、Host/Origin/loopback、shutdown token、Range 206/416、既存launcherを維持。alias serverのcloseもbootstrap終了処理に集約した。Chatのtokenize URLは設定済み推論URLから導出し、localhost policyはConfig/Transport/Windows adapterに置く。

Chat DBは既存path/schemaのまま。Factoryはtransaction終了後にconnectionをcloseする。非Chat業務のSQL分離やDB schema改善は今回は行っていない。

## 6. Circular dependency / Compatibility adapters

`workbench → app → workbench`、`image_tools → app` を除去した。appのsys.modules別名登録も不要になった。新規・既存の実行コードwebui/features全体にimport appはない。Runtimeはworkbenchをimportせずprojector callbackを受け取る。

| Adapter / 残る境界 | Owner | Reason | Removal Stage |
|---|---|---|---|
| app.py launcher入口 | Backend | 既存bat/PS/autostartとの起動path互換 | launcher移行を別承認するまで維持可能 |
| LegacyService + 各Feature backend entry | 各Feature | 既存action/保存形式/業務処理をそのまま利用 | Stage 4 |
| workbench/image_tools.bind_dependencies | Workbench / Image Tools | Config、GPU、metrics、creationflags、Monitorを明示注入して逆importを解消 | Stage 4〜5でinstance Service化 |
| compatibility/monitor.py | Runtime | 既存benchmark Monitorの再利用。sys.path変更なしでload | Stage 5 |
| wd14_worker.py / background_worker.pyの既存sys.path追加 | CPU worker | standalone workerから既存benchmark Monitorを使う旧構造。今回新設したものではない | Stage 5 |
| Character→Library/Workbench、Video→Character/Library、Prompt Assets→Library等の既存内部import | 各Feature/Data | 保存形式と業務処理の全面書換えを避けるため旧module内部に限定 | Stage 4 |
| 既存classic JS / window bridge / 固定HTML | Frontend | Stage 3に進まないためそのまま | Stage 3 |
| 元Managerのlock/idleとImage Tools独自worker | Runtime / Image Tools | 共通lease/永続Jobsへの移行は今回対象外 | Stage 5 |

新規Featureはlegacy同士の内部importを模倣せず、Core契約と公開Service経由とする。依存監査testはimport appを全件禁止し、sys.pathは上記既存CPU worker2件のみ明示例外にしている。

## 7. Completion tests

| 要求 | 結果・根拠 |
|---|---|
| TEST 1: 既存起動script→正常表示 | PASS。既存start/stopを複数回実行。bonsai_local.netでChat/Character/Library/Videoの表示・Reference・layoutをブラウザ確認 |
| TEST 2: Chat→起動→会話→Auto Unload | PASS。5 preset＋再ロードの実HTTP、外部直接推論によるidle延長、最終Auto Unload。移行後観測6536 MiB解放（GPU全体の差） |
| TEST 3: Character | PASS。分離DBのProfile/Reference/Coverage/Prompt/LOCK/再読込、実既存Reference表示。実データを改名・上書きしていない |
| TEST 4: Video Analyze→Plan→保存 | PASS。6 isolated testsに加え実Visionでsynthetic fixtureを解析、Plan→Build→Save→OFF Library再読込 |
| TEST 5: Library | PASS。実既存record表示、分離DBのsearch/edit/history/競合/asset、OFF再読込 |
| TEST 6: Image Tools / WD14 / Downloader | PASS。実resize/crop/convert/batch、CPU WD14/u2netp、Vulkan 2x/4x、Bonsai同時利用。Downloaderはmock CDNの元bytes/sidecar/preview/RangeとURL拒否。Instagram実サイトの取得は未検証 |
| TEST 7: Feature disable | PASS。実configでVideoをfalse→再起動→API404。他Feature利用可能、Video records 2件を保持。元configと全enabledを復元 |
| TEST 8: 不正manifest | PASS。不正JSON、version/section/entry/enabled/path、entry実行失敗をfixtureで隔離。独立Feature/Core維持 |
| TEST 9: dependency cycle | PASS。a→b→aをimport前に検出。missing/disabled必須依存も検出 |
| TEST 10: Python dependency | PASS。ASTでwebui/featuresにimport appがないことを検査。旧CPU worker例外を一覧化 |
| TEST 11: app責務 | PASS。580→5行。Feature API/SQL/Runtime/HTTPを別責務へ移動 |
| Central Change Test | PASS。temporary features/architecture_test_feature/feature.jsonとbackend.pyを追加し、実HTTPでArchitecture Test OK。中央app/backend全ファイルSHA-256が不変。fixture終了で仮Feature削除 |

新規testは標準unittestによる `tests/test_architecture_migration.py` **11/11 PASS**。専用test framework導入なし。Feature内相対import、Core route collision、OFFとdisabledの区別、Chat Repositoryも検証。

Transport追加検査: 不正Host/Origin=403、過大/負Content-Length=413、JSON配列body=400、Python/config公開要求=404、不正shutdown token=403。既存12 static JS/CSSは配信bytes一致。Rangeは0始まり・suffix・open-endの206と不正rangeの416。

`test_v13.py`と`serve_v13_fixture.py`は旧app.Handler importを新しいTransport/組立てへ追従させた。assertionを弱めていない。旧schema migrationのテストは一時DB内のみで、実DBへmigrationを実行していない。

結果ファイル: `results/migration-architecture-tests.txt`、`migration-http-contracts.json`、`migration-disable-live.json`、`migration-data-preservation.json`、`migration-video-live.json`、`migration-final-smoke.json`。従来testの結果もresults配下に保存。

## 8. データ保全と検証で追加したデータ

- Shared DB / Chat DBのschemaはsnapshotと一致。両DB integrity_check=ok。
- snapshotにあった**すべての行を全columnで比較し、現DBに同じ内容で残ることを確認**。Character/Promptを上書きしていない。
- 既存Character/Prompt画像11ファイルのSHA-256は一致。移動・削除なし。
- Shared: Prompt 5→6、versions 9→10。Character 1、attributes 13、references 2等は不変。
- Chat: 13→26、messages 24→50。Baseline6会話＋移行後6会話＋最終smoke1会話を追加したため。既存13会話/24 messagesは不変。
- QA用Video record: `1dff32e3419f4b659c182d6c3f21b31c`、タイトル `Stage 0-2 Migration QA · synthetic shapes`、tag `migration-stage-0-2-qa`。ユーザーの画像でなく既存synthetic fixtureを使用。
- テストにより追加されたupload jobs / image outputs / logsも残る。既存データの削除で見た目だけ元へ戻す処理は行っていない。
- settings.json（15分/5秒）、既存config、Frontend、start/stop scriptsは基準commitから変更なし。追加configはfeatures.jsonのみ。

## 9. Known Issues / Remaining debt

1. Frontendは固定navigation/classic JSのまま。disabled表示とpage lifecycleはStage 3の課題。Backendで無効化は機能する。
2. 複数legacy moduleの内部import・DB接続・Asset path依存は残る。新Router/Registryには持ち込んでいないが、全依存の整理完了を主張しない。
3. Registryのenabled変更は再起動が必要。hot reload/第三者plugin配布・sandboxは実装していない。manifestとbackend entryは管理コードとして扱う。
4. 元Managerの長時間lock、独自Image Tool Jobs、HTTP同期推論は維持。共通Runtime/永続JobsはStage 5。
5. Aliasの既存210秒timeoutとChat upstream600秒timeoutの差は残る。通常の今回の生成は通過したが、極端な長時間応答の改善は別途検討。
6. Libraryの検索方法、DB migration/version/外部キー運用改善はStage 4/6。今回はschemaを変えない。
7. Legacy単独起動でworker関数を直接使う場合はdependenciesのbindが必要。正式な起動経路は既存launcher→bootstrap。古い `import app; app.Handler` という内部利用は新Transport APIへ移す。
8. Instagram実サイトの制約・仕様変更は今回未検証。mockでの同一bytes保存とHTTP preview/Rangeの回帰は通過。
9. BiRefNetの未配置モデルは従来どおりUnavailable。今回modelをdownloadしていない。

## 10. Stage 3 readiness / 判断事項

Stage 3へ進むためのBackend前提は揃っており、今回確認した範囲で必須の修正待ちはない。ただし**今回の完了をStage 3の開始承認として扱わない**。

Stage 3の着手時は、Registryのlegacy frontend metadataから新entryへ1機能ずつ移行する。最初の対象Feature、未保存Draftの保持、hash route、disabled navigation表示、共有CSS、polling/listenerのunmount、エラー隔離を確認し、旧画面への切替手順を用意する。既存Library→workbenchの粗い必須依存とVideoのoptional Characterを、Frontend側でも正しく扱う必要がある。

## 11. Rollback

今回はrollbackを実行していない。復元材料を作成し、backup DBのintegrityと元データの比較を検証した。実ディレクトリへの破壊的な復元訓練は行っていない。

### 通常: コードだけを戻す

1. 既存 `scripts/stop_bonsai2_webui.ps1` でWorkbench/Bonsaiを止める。
2. 現在のソース・DB・Assetsを**別の新規backup**へ保全する。以後のユーザー編集を失わないため。
3. 今回のmigration commitを `git revert` する。既存の別変更がある場合は先に退避・確認する。`reset --hard`や無差別cleanを使わない。
4. schema/Asset配置が同じなので、通常はDBを復元せず現在のデータを保持できる。Baseline commitは325886a。
5. 既存start scriptで起動し、両URL、Library/Character/Chat、Bonsai OFFを確認する。

### DB/Assetsも復元する必要がある場合

- 上記の停止・現状backup後、外部snapshotの `shared-data/maru_workbench.db` と `project/data/chats.sqlite3` をそれぞれ元pathへ、対応する `shared-data/characters` / `prompt_assets` とproject/dataを同じcheckpointで復元する。
- 稼働中SQLiteへ上書きしない。旧WAL/SHMを混ぜないため、停止確認後に現在のDBとsidecarを安全な別backupへ退避してから、整合したsnapshotを配置する。
- DBだけを過去へ戻すと新規画像/履歴と不一致になり得る。snapshot以後のユーザー作業を救済する必要がある場合は先にexport/差分を確保する。
- Gitを使えない場合も、外部 `project/` に旧ソース/config/script一式がある。復元対象の絶対pathを確認し、移行後専用directoryは削除でなく別backupへ退避してから旧一式を戻す。
- venv/モデル/llama.cpp/hostsは今回変更していないので、このmigrationのrollbackで再構築不要。

## 12. 最終状態

Workbenchは既存launcherで起動、7 Feature enabled、Bonsai OFF。Stage 3以降は未着手。この報告をもって実装作業を停止し、★maruのレビューを待つ。
