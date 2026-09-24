# MIGRATION_BASELINE — Stage 0

記録日: 2026-09-24。対象: `C:\Users\maruk\Models\Bonsai-demo\projects\bonsai2-poc`。
本書はソース変更前に実施した保全・Baseline試験の記録。移行後の結果は `ARCHITECTURE_MIGRATION_STAGE_0_2.md` を参照。

## Git / Snapshot

- 開始時はGit未管理。既存Git branch、未commit変更、untrackedの区別は存在しなかった。既存ファイルを削除・discardしていない。
- 外部snapshot作成後、ローカルGitを初期化。branch: `codex/architecture-stage-0-2`。
- 基準commit: `325886a` (`Baseline before architecture migration Stage 0-2`)。
- 理由: 既存ソースと今回の差分を追跡し、コードだけを戻せるようにするため。
- `.gitignore`で `.venv/`、`data/`、`results/`、Python cacheを除外。DB/画像は別snapshotで保全。remote作成・GitHub pushなし。
- commit時だけ `MARU Migration <migration@localhost>` を指定。ユーザーのglobal Git設定は変更していない。

## Backup

`C:\Users\maruk\Models\Bonsai-demo\backups\architecture-stage-0-2-20260924-124233`

| 保存先 | 内容 |
|---|---|
| `project/` | 元project全体からvenv、Git、Python cacheを除いたコピー。config、scripts、ソース、docs、tests、data/jobs、image_tools、resultsを含む |
| `project/data/chats.sqlite3` | SQLite Backup APIによる会話DBの整合したコピー |
| `shared-data/maru_workbench.db` | 同APIによるWorkbench共有DBの整合したコピー |
| `shared-data/characters/` | Character画像 |
| `shared-data/prompt_assets/` | Prompt管理画像 |
| `SHA256.json` | 初期snapshot内415ファイルのSHA-256。約75 MB |
| `baseline-results/` | 後で追加した移行前テスト結果の保存先。上記初期SHA-256一覧の対象外 |

既存停止スクリプトでWorkbench/Bonsaiを停止してから取得。両DBの `PRAGMA integrity_check` は `ok`。モデル本体・llama.cpp実行環境・venvは今回変更せず、snapshot対象外。

## DB / Assets

| 対象 | 現在の保存先・取得時の状態 |
|---|---|
| Shared DB | `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`、user_version=2、WAL |
| Chat DB | project内 `data/chats.sqlite3`、user_version=0、既存schema |
| Prompt | 5 records / 9 versions |
| Character | 1 record / 13 attributes / 2 references / 8 methods / 1 analysis / 0 dataset items |
| Chat | 13 chats / 24 messages |
| 管理画像 | CharacterとPromptの既存11ファイルを保全 |

これらは検証開始前の件数。Baseline実モデル会話試験自身が6 chats / 12 messagesを追加する。もともとのレコードは編集しない。

## Current API / Features

旧APIのURLとJSON responseを互換対象とする。ルート一覧は下記。

- Core: `GET /api/status`, `POST /api/start`, `POST /api/stop`, `POST /internal/shutdown`。
- Chat: `GET /api/presets`, `GET/POST /api/chats`, `GET /api/chats/<uuid>`, `POST /api/chat`。
- Workbench / Vision / WD14: `GET /api/workbench/info`, `GET /api/workbench/jobs`, `GET /api/workbench/jobs/<id>`, `GET /api/workbench/asset/<id>`, `GET /api/workbench/export/<id>/<name>`, `POST /api/workbench/upload`, `POST /api/workbench/action`。
- Image Tools: `GET /api/utilities/info`, `GET /api/images/job/<id>`, `GET /api/images/file/<id>/<name>`, `POST /api/images/upload`, `POST /api/images/process`。
- Prompt Library: `POST /api/library`, `GET /api/library/asset/<path>`。
- Character: `POST /api/characters`, `GET /api/characters/asset/<path>`。
- Video Prompt: `POST /api/video-prompt`。
- Downloader: `POST /api/downloader`, `GET /api/downloader/preview/<filename>`。
- `/` と既存JS/CSSの明示許可リスト。Frontendはclassic JS、固定HTML/navigation。

POST上限: workbench upload=12,000,000、image upload=34,000,000、library=22,000,000、characters=18,000,000、その他=100,000 bytes。Alias側=35,000,000 bytes。

## Current Runtime / Start・Stop

- Python 3.12の既存専用venv、標準 `http.server`。FastAPI/Flaskなし。
- NVIDIA RTX 4090。Bonsai / llama.cppは所有processに限定して既存PowerShellで起動・停止。
- 調査開始時: Workbench稼働、Bonsai ACTIVE / busy=false。保全時に既存stop scriptでOFFにした。
- `start_bonsai2_webui.bat` → `scripts/start_bonsai2_webui.ps1` → `webui/app.py`。8765 listenerチェック、所有Bonsaiを停止、UIをhidden processで開始、status待機、ブラウザを開く。
- stop側はshutdown tokenの一致を確認し、Workbenchと所有Bonsaiを終了。無関係processを停止しない。
- 127.0.0.1:8765、Aliasは127.0.0.1:80 / bonsai_local.net、推論は127.0.0.1:8080。
- Auto Unloadは15分、status pollは5秒。既存テスト中のみ1分/1秒へ変更し、finallyで元の設定を復元。
- WD14はCPU subprocess。Background RemoveはCPU、Upscaleは既存Vulkan worker。共通Job Queueはまだない。

## Baseline test results

| テスト | 移行前結果・範囲 |
|---|---|
| 既存start / stop scripts | PASS。停止・再起動、起動直後Bonsai OFF |
| `test_character_manager.py` | PASS。分離DBでProfile編集、Reference、Coverage、Prompt、LOCK保護、再読込 |
| `test_video_prompt.py` | 6/6 PASS。Vision応答はmock。Plan、各方言、手動編集保存、Character連携、OFF操作 |
| `test_alias_proxy.py` | PASS。GET/POST、Host/Origin拒否、OFF Character一覧 |
| `test_utilities.py` | PASS。実HTTP image resize/crop/convert/batch、Library CRUD/search/historyの分離DB、OFF操作、Downloader URL validation |
| `test_workbench.py` | PASS。実CPU WD14、実Vision、Prompt変換、ファイル解析、export、再ロード、停止 |
| `test_webui_integration.py` | PASS。実Chat 5 preset＋再ロード1会話、history、手動停止 |
| `test_v13.py` | PASS。分離DB/Assets、mock CDN download/preview/sidecar、HTTP Range 206/416 |
| `test_idle_unload.py` | PASS。外部直接推論をactivityとして認識し、その後Auto Unload。観測解放6518 MiB（GPU全体の差） |

Baselineの実Video Analyze→保存は個別再実行せず、移行前は上記mockと既存実装記録を採用した。移行後は実Video Analyze→Plan→保存まで実行する。Instagram実サイトの可用性は今回のBaseline対象外で、外部通信はmock CDN試験と区別する。

結果原本: 外部backup内 `baseline-results/{utility-tests,workbench-tests,webui-integration,v13-unit-tests,idle-unload-test}.json`。
