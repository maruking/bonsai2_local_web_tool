# MARU Local AI Workbench — Bonsai 2.5 / RTX 4090

アプリ配置先は **W:\AI\apps\bonsai2-web** です。モデル・Runtime・共有データの場所は config/storage/locations.json で設定します。
現在の共有GPU向け運用は、下記Web UI起動後にBonsaiを必要時だけロードする方式です。
現行のBonsai 2.5構成・検証・切り戻しは [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) にまとめています。性能測定の生データは results/bonsai25-20261129/benchmark.json にあります。

## Phase A — Character Manager v1.4

Character ManagerでOriginal / Synthetic Reference、属性のLOCK / VARIABLE、Coverage、不足画像の生成準備、Consistency Method、Dataset登録数を管理できます。Vision解析だけBonsaiを起動し、Apply前に候補を確認します。Krea2等へのCharacter PromptとPrompt Library保存も実装しました。操作は[CHARACTER_MANAGER.md](CHARACTER_MANAGER.md)、構成は[ARCHITECTURE.md](ARCHITECTURE.md)を参照してください。

`http://bonsai_local.net/` 用のローカル80番接続口は準備済みです。Windows hostsへの登録には管理者権限が必要で、現セッションはAccess deniedでした。管理者PowerShellから `scripts/register_bonsai_local_host.ps1` を実行するとURLが有効になります。両方のポートを127.0.0.1にbindします。

## Utility Tabs v1.3

Prompt Studioの編集可能な最終Prompt欄から **Save to Prompt Library** → 確認Dialogで直接保存できます。
Model Type・採用Tags・Analysis・元画像・WD14 raw scoresを引き継ぎます。保存後は **Open in Prompt Library**。
Instagramに画像／動画Preview、Download Selected / All、Sidecar JSONを追加。動画は再エンコードしません。
実Instagram投稿の取得成功はURL未提供のため未検証。合成動画の再生・混在保存、実画像→Krea2→編集→保存は検証済みです。
現行の操作手順は [UTILITY_GUIDE.md](UTILITY_GUIDE.md) を参照してください。

**Image Tools**: Real-ESRGAN 2x/4x [VRAM]、CPUのResize/Crop/PNG・JPEG・WEBP・AVIF変換、
U2Netp背景削除、20枚Batch・ZIP、公開Instagram用Media Downloader。
**Prompt Library**: SQLite保存・検索Filter・Favorite・Duplicate・履歴・Reference・JSON Import/Export。
非AI UtilityはBonsai OFFでも動作します。[利用方法とモデル詳細](UTILITY_GUIDE.md)を参照してください。
BiRefNetは任意モデルとして未配置。Instagramの実投稿取得成功は未検証です。

**Advanced Background Remove (Phase B-9)**: 02 IMAGE / VIDEOから、選択画像の特性と利用可能なbackendを確認し、既存U2Netp CPU workerで透過PNGを新規Assetに保存できます。結果のalpha/edge比較、review、Character関連、履歴検索に対応。現在は実行可能engineが1つのため複数backend比較は無効です。[操作・制約](ADVANCED_BACKGROUND_REMOVE.md)を参照してください。

**Metadata Export (Phase B-10)**: 03 LIBRARYから、明示選択したAssetの保存済みmetadataをJSON/JSONL/TXT/CSVへローカル出力できます。Preview/Dry Run、学習用選択保護、Job取消、履歴に対応。[使い方](METADATA_EXPORT.md)を参照してください。

**Prompt Dialect Converter (Phase B-11)**: 02 IMAGE / VIDEOから、Source付きCommon Intentを画像・動画別DialectへCPUで変換・比較し、LOCK競合を確認して編集後のPromptを新規保存できます。[使い方](PROMPT_DIALECTS.md)を参照してください。

## Local Web UI とGPU共有

`start_bonsai2_webui.bat` をダブルクリックすると、UIを `http://127.0.0.1:8765/` で起動しブラウザを開きます。
既にWorkbenchが起動している場合は、その画面を開きます。
UIの待機中はBonsai推論プロセスが **OFF** です。最初のメッセージ送信でBonsaiを自動起動し、
モデルのhealth確認後に元のメッセージを送ります。以後15分間推論がなければ自動でBonsaiを終了します。
Web UIはCPU/RAM上で待機し、モデルを内蔵しません。`Start Bonsai` と `Stop / VRAM解放` ボタンもあります。
`stop_bonsai2_webui.bat` はUIと推論プロセスを停止します。
**ComfyUI Mode**へ移るときは `stop_bonsai2.bat` またはUIの停止ボタンでBonsaiだけ停止できます。
UIを残して履歴を閲覧可能です。

GPU名、使用・空きVRAM、Bonsai ACTIVE/OFFは画面右上または `status_bonsai2.bat` で確認できます。
手動停止はPID・実行ファイル・起動時刻を照合し、自分のllama-serverだけを対象にします。
`results/last-vram-release.json` に停止前後のnvidia-smi値と解放量を記録します。
他アプリのGPU使用量が同時変動した場合、差分はBonsai専有量の厳密値ではありません。

設定は [`config/settings.json`](config/settings.json): `auto_unload=true`、`idle_timeout_minutes=15`。
編集すると次の監視周期から反映されます。監視は5秒ごとにllama-serverの`/metrics`を読み、
UI経由だけでなく **8080番APIへ直接届いた推論** のトークン処理も活動として扱います。
推論中やmetrics取得不能時は停止しません。外部クライアントがサーバーを手動停止後に使う場合は、
UIからStartするか最初のWeb UI送信で再ロードしてください。8080番APIそのものには自動起動proxyを置いていません。
`status_poll_seconds` は通常5のまま使ってください。

Web UIは独立したPython 3.12専用venvを使用します。バージョン `1.4.0`。画像用Pillow、WD14用NumPy/ONNX Runtime CPUはこのvenv内だけに追加しています。
アプリは新Rootの webui/、現行の履歴は共有データの maru_workbench.db に保存します。旧 chats.sqlite3 は保全しています。HTTPアクセスログはアプリの data/ にあります。Cloud同期・CDN・外部API設定はありません。
4プリセットは [`config/presets.json`](config/presets.json) にあり、General / Coding /
ComfyUI Prompt / Tower Manager Test を切り替えられます。
Temperature、Top P、max tokensは画面から変更可能。会話履歴は再起動後も残ります。
Tower ManagerのみJSON schema制約をAPIに渡します。出力内容の真偽はアプリ側で評価してください。
会話の長さは実token数で8K contextを確認し、古いターンを外して送ります。単発入力が超過した場合は明示的なエラーを返します。

Web UIとAPIは `127.0.0.1` のみへbind。Cloudへ送信しません。ローカルPC上の別プロセスからは
APIにアクセスできるため、複数ユーザー共有のPCでの認証付き運用は別途検討が必要です。
画像Upload、Q8 projectorによるVision、WD14、ファイル解析をPrompt Studioへ実装済みです。
Tool Calling実行器は今回未追加。後からローカルツールを独立サービスとして接続できます。

Web UI選定: [Open WebUI公式資料](https://docs.openwebui.com/getting-started/)はWindowsの専用venv・OpenAI互換APIをサポートします。
一方、今回必要な推論プロセスの自動起動・15分後の停止・VRAM測定には別の管理サービスが必要です。
独立した小さなUIと管理サービスを標準ライブラリで構築し、Dockerも大きな依存ライブラリも追加せず、
既存ComfyUI/Python/CUDA/Driver/PATHを変更しない構成を採りました。

Web UI試験結果は `results/webui-integration.json` と `results/idle-unload-test.json`。
初回のブラウザ検証は中断しましたが、今回の拡張では実ブラウザでUpload・WD14・コピー操作・SDXL/Krea2生成とレイアウトを確認しました。
ローカルHTTPで静的HTML/JS配信、全プリセット会話、履歴再起動、停止・再ロードを検証しました。

## 配置

- アプリ、ジョブ資産、出力、実行記録: W:\AI\apps\bonsai2-web
- GGUF、Runtime、Vision、WD14 SwinV2: W:\AI\apps\bonsai2-web-data
- 共有SQLite、Character・Prompt資産: 上記の data/。共有バックアップと推論ログ: backups/ と logs/。
- EVA02は既存の外部モデルディレクトリを参照します。

## 起動・停止

`start_bonsai2.bat` をダブルクリックすると、設定済みのVision projectorとともに推論サーバーを起動します。同じ構成のサーバーは再利用します。成功するとサーバーはバックグラウンドで継続します。
または PowerShell で:

```powershell
cd W:\AI\apps\bonsai2-web
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_bonsai2.ps1
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/v1/models
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop_bonsai2.ps1
```

実行ポリシー指定はこのプロセス限りです。OS設定は変更しません。
起動時にモデル・RTX 4090・CUDA runtime・ポートを確認し、Bonsai 2.5の66/66層GPU offloadをログで検証します。
8080を使うプロセスをこの起動設定のBonsaiと確認できない場合は起動を中断します。停止スクリプトは保存したPID・実行ファイル・開始時刻が一致する自分のサーバーのみを停止します。
起動失敗時はログとGPUプロセス一覧を保存。OOM時にもcontextやoffloadを自動縮小しません。

API: **http://127.0.0.1:8080/v1/**、model名: **bonsai2-27b**。
単一slot、ローカル専用です。自動起動・Windowsサービス・ファイアウォール設定は追加していません。
組み込みUIは http://127.0.0.1:8080/ 。外部MCPやネットワークツールは設定していません。

## APIの利用

```powershell
$body = @{
  model = 'bonsai2-27b'
  messages = @(@{role='user'; content='自然な日本語で挨拶してください。'})
  max_tokens = 256
  temperature = 0.7
  top_p = 0.8
  top_k = 20
  min_p = 0
  presence_penalty = 1.5
  chat_template_kwargs = @{enable_thinking=$false}
} | ConvertTo-Json -Depth 10
$reply = Invoke-RestMethod -Uri http://127.0.0.1:8080/v1/chat/completions -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
$reply.choices[0].message.content
```

OpenAI互換クライアントでは `base_url=http://127.0.0.1:8080/v1`、`model=bonsai2-27b`。
キーを必須とするSDKにはローカル用の任意文字列を指定できます。サーバー側APIキー認証は未設定です。
schema制約付きのTower Managerリクエストは `config/tower-request.json` にあります。
クライアント側でも型・enum・範囲を検証し、`finish_reason=length` の不完全出力を受け入れないでください。
このPoCではGodot、VS Code、ComfyUIへ接続・組み込みをしていません。

## Runtime選択理由

配置モデルは `qwen35` architecture、`PTQ1_0` (type 143 / group 128)です。
一般的なGGUFと異なりHadamard activation transformが必要です。
[Bonsai公式README](https://github.com/PrismML-Eng/Bonsai-demo)と
[公式model card](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf)はstock llama.cppでの利用を不可としています。
そのため **PrismML-Eng/llama.cpp** の公式デモが固定している
[prism-b10709-9a9394a](https://github.com/PrismML-Eng/llama.cpp/releases/tag/prism-b10709-9a9394a)
のWindows x64 CUDA 13.3ビルドを採用しました。

- Windowsネイティブexe、CUDA対応、RTX 4090 SM89を実認識。
- `llama-server` の `/v1/chat/completions` がOpenAI互換。Jinjaとnative tool_callsに対応。
- runtimeとCUDA DLLを同一ディレクトリに置くため、CUDA Toolkitのインストールもビルド環境も不要。
- MLXはApple Silicon向けのため今回のWindows/NVIDIA構成には採用しません。
- 既存GGUFをそのまま利用。別モデル・projectorのダウンロードはしていません。

取得したのはruntime ZIP約145MBとCUDA DLL ZIP約391MBのみ。
GitHub release APIのSHA-256と一致確認済み。取得元・digestは `sources/runtime-release.json`。
再配置は `scripts/install_runtime.ps1`（モデル取得機能なし）。
実行中のruntimeを上書きしないよう、再配置前に本PoCサーバーを停止してください。

## Baseline設定

`config/baseline.json`: context 8192、GPU layers 99（65/65 offload）、batch 512、ubatch 128、
Flash Attention on、K/V f16、parallel 1、thinking off。
常駐時のホストRAM増加を抑えるためprompt cache上限1024MiB、context checkpoint上限2を明示しました。
これはモデル品質評価全般の最適設定という意味ではなく、短い会話・JSON API用の再現可能な初期設定です。
thinkingを使う本格的な推論・Coding Agent性能はこの測定から判断できません。

GPUにはデスクトップや他アプリも載っています。ComfyUI同時利用時は残りVRAMを確認し、
必要ならこのサーバーを停止してください。同時常駐での性能保証はしていません。

## 再測定

専用venvはPython 3.12.14、追加pipパッケージなし。サーバー起動自体にPythonは不要です。
venv再作成は `scripts/setup_tests.ps1 -PythonPath <正常なPython3.10以降のexe>`。
初回は既存Python 3.10のvenv launcher不足を検出し、既存Pythonを修復せずCodex同梱Pythonからvenvを作成しました。

```powershell
.\.venv\Scripts\python.exe .\scripts\benchmark_bonsai2.py --mode quality --repeats 10
.\.venv\Scripts\python.exe .\tests\test_python_answer.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\context_sweep.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\tune_runtime.ps1
```

品質テスト: 日本語3回、Pythonバグ修正、GDScript生成、JSON10回、Tower Manager各10回、
tool callとローカル固定データを返す往復、長文中の事実検索。
生成コードは自動で任意実行しません。Pythonテストはレビュー済みの回答との完全一致を確認した後、5例を検証します。
GDScriptは目視レビューのみ。既存Godotプロジェクトは変更しません。

context sweepは16K→32K→64Kでそれぞれ約75%長の入力を処理し、最後に8Kへ戻ります。
**262Kは通常測定に含めません**。明示的な `context_sweep.ps1 -StressTest` で別試験に追加できます。
これは大きなVRAM使用・待ち時間を伴う未検証試験です。
tuningはサーバーを一時停止し、エンジン単体でpp512/tg128を各3回測定後、8K baselineへ戻ります。

結果はtimestamp付きJSON/CSV（全リクエスト・出力・SSE・計測サンプルをJSONに保存）。
TTFTはHTTP送信から最初の非空content/reasoning/tool deltaまで。
decode tokens/secはサーバーの `timings.predicted_per_second`、別途end-to-end tokens/secも保存。
RAMはWindows APIからserver working set/private bytesとシステム使用量を採取します。
VRAMはnvidia-smiのボード全体使用量です。WDDMではプロセス別VRAMがN/Aのため、他アプリ分を含みます。
250ms間隔にnvidia-smi実行時間を加えたサンプリングで、瞬間ピークを取り逃す可能性があります。
load timeは起動からhealth成功まで（poll間隔を含む）。OSファイルキャッシュありの値で、完全なcold disk読込時間ではありません。

## Prompt Studio / File Analysis（v1.1）

Web UIの **Prompt Studio / File Analysis** タブを開き、画像をドロップしてください。
初期設定ではWD14をCPUで実行し、完了したworkerは終了します。Bonsaiは起動しません。
General 0.35 / Character 0.85を変更し、WD14 Tagsで再抽出できます。同じJobのraw confidenceはキャッシュを使います。
Tag Editorでタグを選択し、Copy All / Copy Selected / Clearが利用できます。
SDXL/Ponyは選択タグだけを順序整理・重複除去。Pony score prefixは初期OFFで、明示的にONにしたときだけ追加します。
`config/prompt_presets/pony.json`のoptional_prefixに必要なsourceタグを設定することもできます。
FLUX/Krea2/GenericはVisionの観察結果とWD14タグをBonsaiへ渡し、自然文へ再構成します。
「4形式を比較」はSDXL/Pony/FLUX/Krea2を順に生成します。画像なしのPrompt変換も下部から利用できます。
生成先のモデル自体を起動して画像を生成する機能ではありません。

Analyze / Visionは画像の質問、またはテキストファイルの内容について日本語で回答します。
対応: PNG/JPG/JPEG/WEBP、TXT/MD/JSON/CSV/PY/GD/JS/TS/PS1/BAT/YAML/YML/TOML/LOG。
PDFはPriority 2として未実装。アップロードしたコードは一切実行しません。
JSON構文・CSV行の解析は専用parser、その他のテキストはUTF-8/CP932で読み取ります。

制限は `config/workbench.json`: 画像8MiB・20MP、入力を最大1536pxへ縮小しPNGに正規化、
テキスト512KiB・解析対象先頭12000文字、実トークン数で8K contextの予算超過を拒否。
Job保存容量の受付上限は1GiB（将来の生成結果に2MBの余裕を確保）。上限時は古いJobを手動で退避してください。
原画像、正規化画像、全raw WD14 confidence、解析、形式別Promptは `data/jobs/<Job ID>/` で管理します。
画面からtags.txt / prompt-<target>.txt / analysis.md / job.jsonを保存可能です。履歴一覧から再度開けます。
モデルやアップロード内容を外部APIへ送る処理はありません。

### 配置済みモデル

- Text: `W:\AI\apps\bonsai2-web-data\Ternary-Bonsai-2.5-27B-PTQ1_0-mtp.gguf`
- Vision: `W:\AI\apps\bonsai2-web-data\vision\Ternary-Bonsai-2.5-27B-mmproj-Q8_0.gguf`
- WD14 SwinV2: `W:\AI\apps\bonsai2-web-data\wd14\model.onnx` と `selected_tags.csv`

不足ファイルはありません。BF16 projectorは任意の比較用で、現在の動作に不要です。
Visionは同じPrism CUDA runtimeに `--mmproj <上記Q8ファイル> --image-max-tokens 1024` を追加します。
初回Vision要求時にtext-onlyサーバーが動いていれば、推論中でないことを確認してVision対応で再起動します。
以後textはVisionサーバーを再利用。Stopまたは15分無使用で両方ともUnloadします。
外部8080クライアントとVision切替を同時に行う用途は、この単一利用者PoCの対象外です。

専用venvの依存関係は `requirements-workbench.txt` に固定しました。再構築時のみ:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-workbench.txt
```

モデルファイルを取得するスクリプトはありません。
再試験: `tests/test_workbench.py`、`tests/test_workbench_edges.py`。後者はタイマーを一時1分にし、finallyで15分へ戻します。
実行中はUIから別の推論を送らず、測定完了を待ってください。

参照: [Bonsai公式Vision手順](https://github.com/PrismML-Eng/Bonsai-demo/blob/main/VISION.md)、
[WD14 model](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3)、
[公式前処理実装](https://huggingface.co/spaces/SmilingWolf/wd-tagger/blob/main/app.py)。
WD14は白背景合成・正方形pad・448px bicubic・BGR float32 NHWCを再現しています。

## Anima LLM Model

Prompt Chat / Creatorの「LLM Model」はAnima Checkpointとは独立です。標準は公式Bonsai 2.5で、WD14 OnlyはLLMを利用しません。
`config/anima_models.json`はローカル管理者が互換性・安全性・品質を検証したモデルだけを明示登録する設定です。自動発見・ダウンロードはありません。
各モデルにID/Label、model_runtime_root内のGGUFとSHA-256、対応Runtime、MTP/Vision、対応Projector、GPU全層数、VRAM見積もり、verified/enabledを登録します。
現在の互換プロファイルはPrism build12178の既存起動・推論条件に対応するものだけです。別Runtimeや未検証の組合せは利用できません。
検証前はverified/enabledを有効にしないでください。SHA-256は初回利用とファイル変更時に照合し、利用可能な確認済みモデルだけをUIに表示します。
切替は既存GPU Admission/Runtime Leaseで直列化し、Slot idle確認後に行います。同一モデルは再利用し、起動失敗時は直前の確認済みモデルへ復旧を試みます。
通常Chat・他Featureの設定は変更せず、次の通常推論では従来の標準モデルを選択します。SamplerとContextの変更は行いません。

## Anima Tag Dictionary

Anima Promptの「Tag Dictionary」で日本語・英語を検索し、Source/Categoryで絞り込めます。
選択したタグはAnima/Booru形式でCopy、またはCreator/Chatの入力へ追記できます（送信は手動）。
Chatの「辞書連携」は初期ON、OFFで従来動作に戻ります。照合は注釈のみで、未登録表現も保持します。
辞書の初回取得・手動更新は専用venvで `python scripts/update_tag_dictionary.py --fetch --build`。
取得だけ・再構築だけも各フラグで実行できます。起動時の取得・自動更新はありません。
Storageのproject_data内 `data/tag_dictionary` にCSV・専用SQLite・Revision/Hash付きmanifestを保存し、検証成功時だけ切り替えます。旧正常版は保持します。
出典：[DeepGHS site_tags](https://huggingface.co/datasets/deepghs/site_tags)（CC-BY-4.0）、[PYU224 tagdb-updater](https://github.com/PYU224/tagdb-updater)・[boorutan 日本語訳](https://github.com/boorutan/booru-japanese-tag)（MIT）、[Anima仕様](https://huggingface.co/circlestone-labs/Anima)、ローカルSmilingWolf WD14 v3の認識語彙（Apache-2.0）。
日本語訳やサイトのスナップショットには誤り・欠落を含み、辞書収録はAnimaでの生成効果を保証しません。

## 既存環境

ComfyUI/venv/custom_nodes、CUDA system installation、NVIDIA Driver、Godot、VS Code、既存Python、PATHは変更していません。
本フォルダ配下のみを作成し、localhost:8080に専用プロセスを起動します。
モデルファイルSHA-256: `53107f530aa52eb00912263ab1ee29bd199261c87cd7b4ad4ca1318c1fe33ee3`。
ログと結果にはテストの入力・回答が含まれます。今後私的データで再測定する場合は保存先にも留意してください。
