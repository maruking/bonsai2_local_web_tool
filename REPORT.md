# Bonsai 2 27B — RTX 4090 実測レポート

測定日: 2026-09-23 / Windows 11 Home 10.0.26200 / Core i9-13900KF / RAM約63.85GiB。
8K text API baselineを構築し、品質テスト39リクエストと16K・32K・64Kの長文試験を完了。
これは単一ユーザー・単一slotのPoC baselineです。長期間の無停止運転、複数Agent同時利用、thinkingモードの品質は未検証です。

## モデルとruntime

- モデル: maru配置の `Ternary-Bonsai-2-27B-PTQ1_0.gguf`。5,946,648,928 bytes（5.538GiB）。
- SHA-256: `53107f530aa52eb00912263ab1ee29bd199261c87cd7b4ad4ca1318c1fe33ee3`。公式LFSと一致。
- GGUF実読込: architecture `qwen35`、file type 143、PTQ1_0 / 1.75 bpw ternary / group 128。
- Runtime: PrismML llama.cpp `prism-b10709-9a9394a`、exe表示 `0.2.0-dev (build 10709, commit 9a9394a89)`。MSVC 19.44.35228.0。
- CUDA 13.3 Windows x64 portable build。GPU: NVIDIA GeForce RTX 4090、compute capability 8.9、24,564MiB (nvidia-smi)。Driver 616.92 / driver CUDA UMD 13.4。
- 65/65層GPU offloadを起動ごとにログで確認。CPU-only推論ではありません。tokenization/API制御と一部host bufferはCPUに残ります。
- 起動スクリプト: `start_bonsai2.bat`。API: `http://127.0.0.1:8080/v1/`、model alias `bonsai2-27b`。
- Context 8192 / batch 512 / ubatch 128 / flash on / K,V f16 / parallel 1 / reasoning off / cache RAM 1024MiB / checkpoints 2。

再現用の実行command:

```powershell
& "C:\Users\maruk\Models\Bonsai-demo\runtimes\llama.cpp\prism-b10709-9a9394a-cuda13.3\llama-server.exe" -m "C:\Users\maruk\Models\Bonsai-demo\Ternary-Bonsai-2-27B-PTQ1_0.gguf" --host 127.0.0.1 --port 8080 --alias bonsai2-27b -c 8192 -ngl 99 --device CUDA0 --fit off -b 512 -ub 128 -fa on -ctk f16 -ctv f16 -np 1 --jinja --reasoning off --no-context-shift --metrics --cache-ram 1024 --ctx-checkpoints 2 --log-verbosity 4 --cors-origins "http://127.0.0.1:8080,http://localhost:8080"
```

選択根拠: [公式Bonsaiデモ](https://github.com/PrismML-Eng/Bonsai-demo)、[公式model card](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf)、[固定release](https://github.com/PrismML-Eng/llama.cpp/releases/tag/prism-b10709-9a9394a)。
PTQ1_0とHadamard activation対応のためPrism forkを採用。Windows/CUDA/OpenAI互換APIは本機で確認済み。

## 8K API実測

- Model load / launch-to-health: **2.67秒**。OSファイルキャッシュあり、poll時間込み。
- 起動後idle GPU全体使用量: **8872MiB**。
- 39リクエスト中のGPU全体使用量ピーク: **9387MiB**。
- server working setピーク: **7294.32MiB**。
- server private bytesピーク: **9161.69MiB**。システムRAM使用量ピーク: **24178.38MiB**。

| 試験 | 回数 | TTFT中央値 秒 | decode tokens/sec中央値 | 全体latency中央値 秒 | prompt tokens | generated tokens |
|---|---:|---:|---:|---:|---|---|
| 日本語 | 3 | 0.253 | 81.77 | 0.597 | 52–52 | 28–31 |
| Python | 1 | 0.373 | 81.63 | 0.741 | 68–68 | 31–31 |
| GDScript | 1 | 0.382 | 83.39 | 1.485 | 87–87 | 93–93 |
| JSON | 10 | 0.222 | 84.53 | 0.579 | 102–102 | 22–35 |
| Tower prompt | 10 | 0.376 | 82.29 | 1.275 | 178–178 | 59–114 |
| Tower schema | 10 | 0.360 | 81.20 | 1.262 | 178–178 | 59–114 |
| Tool call | 1 | 0.733 | 77.33 | 0.962 | 302–302 | 29–29 |
| Tool往復 | 1 | 0.446 | 78.10 | 0.664 | 362–362 | 18–18 |

TTFTは最初の非空SSE deltaまで。Tool callは引数を公開するまでの時間を含みます。decode速度はserver timings値であり、TTFT込みの速度ではありません。
VRAMはデスクトップ等を含むボード全体値。初回作業前は2516MiB使用。WDDMのプロセス別VRAMはN/Aのためモデル単体のVRAMと混同しないでください。
ログ上の8K主要GPU buffer: model 5395.33MiB、KV 512MiB、recurrent state 149.62MiB、compute 35.50MiB。CUDA context/allocator等は別途存在します。
250ms以上の間隔でサンプリングしたピーク。RAM working setにはmapされたページ等を含み、private bytesはcommit量で物理RAMそのものではありません。

## 品質

- json: schema検証 **10/10**。キー、型、enum、confidenceの0〜1範囲を確認。
- tower_prompt: schema検証 **10/10**。キー、型、enum、confidenceの0〜1範囲を確認。
- tower_schema: schema検証 **10/10**。キー、型、enum、confidenceの0〜1範囲を確認。
- 日本語: 3/3応答は日本語の会話として成立。ただし「少しだけ先置いても大丈夫」等の不自然な表現あり。自然さが常に高いとは判断しません。
- Python: 空配列・1要素・通常値・負数・小数の5例で修正関数が成功。レビュー済み回答との一致確認後に実行。
- GDScript: Godot 4のJSON.parse_string、Dictionary確認、文字列型確認、signal発火を生成。目視レビューのみ、Godot実行/コンパイルは未実施。
- Tool Calling: get_tower_status(floor=37)をnative tool_callsで返し、固定ツール結果を渡した後にmaintenance/closedを反映。1往復成功。外部ツール実行や自律Agent全体の試験ではありません。
- Tower内容: 皮肉とannoyed表現は生成できた一方、「道は一つ」「また左に転がった」等、入力にない状況を断定する例あり。truth_intent/confidenceは自己申告で真偽保証にはなりません。ゲーム状態を別途渡し、攻略情報の開示制御をアプリ側で行う必要があります。
- JSON成功率は同一タスクのseed違い10試行ずつ。一般的な100%安定性を保証するものではありません。

Tower Manager schema制約付きの実出力例:

```json
{
  "dialogue": "また左に転がったのか。俺の指示は「右」だ。道は一つだが、あなたの頭は別物だぞ。",
  "emotion": "annoyed",
  "confidence": 0.95,
  "truth_intent": "truth"
}
```

## Context拡張（最終cache設定）

| context上限 | 実prompt tokens | load秒 | idle GPU MiB | peak GPU MiB | peak RAM working set MiB | TTFT秒 | decode tok/s | total秒 | 検索 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 8192 | 5041 | 2.67 | 8872 | 9167 | 7174.68 | 3.86 | 68.11 | 4.03 | PASS |
| 16384 | 12317 | 2.89 | 9647 | 9781 | 6382.26 | 8.83 | 59.99 | 9.01 | PASS |
| 32768 | 24608 | 2.84 | 10439 | 10478 | 6389.50 | 17.71 | 57.88 | 17.90 | PASS |
| 65536 | 49190 | 2.87 | 12520 | 12666 | 6401.94 | 36.35 | 53.80 | 36.55 | PASS |

各入力の中央に置いたキーAZURE-7319と階数37を検索。16K以降は約75%を実入力に使用。context上限までの完全充填試験や多数のneedle位置・実業務文書での評価ではありません。
262Kは別stress testとしてスクリプトを用意、今回は未実施。テスト中のOOMなし。終了後は8Kへ復帰。

## 最適化比較

llama-bench: pp512/tg128、各3回、depth 0。API測定と異なるエンジン単体試験。

| 設定 | prompt tok/s 平均±SD | generation tok/s 平均±SD |
|---|---:|---:|
| baseline | 1476.36 ± 17.57 | 93.77 ± 0.57 |
| batch1024 | 1729.56 ± 6.27 | 93.27 ± 0.21 |
| q8kv | 1497.77 ± 11.97 | 91.56 ± 0.40 |
| flash_off | 1509.96 ± 11.01 | 93.92 ± 0.77 |

batch1024/ubatch256はprompt処理が速いものの生成速度の改善はなく、最終設定は広い品質・context試験を済ませた512/128を維持。
q8 KVはこの短context試験では生成速度がやや低く、品質比較も未実施のため採用せず。Flash offの短文差は小さく、長文検証済みのFlash onを維持。
全層GPU offloadは最初から確認済み。CPU fallbackや自動fitを使わず測定しました。

## RAMと問題点

最初の既定cache 8192MiB試験では、異なるpromptを保存するたびにRAM使用量が増加。ログでprompt cacheが約3063MiBまで増えたことを確認しました。
初回39リクエストのworking setピーク 9472.80MiB → cache1024MiB/checkpoints2の最終試験 **7294.32MiB**。
初回データを削除せず保持。これはOOM回避の自動縮小ではなく、常駐時のキャッシュ予算を明示した設定変更です。
既存Python3.10はvenv launcherが不足していたため、専用venvはCodex同梱Python3.12.14から作成。既存Pythonは未変更。
起動検証時はruntime既定ログにoffload情報がなく厳格チェックで停止したため、最終設定はverbosity4を明示。
停止時刻比較はPowerShell7のJSON DateTime変換に対応するためUTC ticks比較へ修正。
ComfyUI/Driver/CUDAシステム/PATH/Godot/VS Code/既存Pythonは変更なし。既存モデルの変更、追加モデルの取得なし。

## 用途ごとの適否

| 用途 | 判定 | 実測根拠・条件 |
|---|---|---|
| A. Tower Manager | 条件付きで適する | JSON各10/10成功、短い会話の低遅延。口調の不自然さ・状況の捏造があり、ゲーム状態付与と出力検証が必要。Godot未組み込み。 |
| B. Coding Agent | 小規模補助に適する／自律開発は未判定 | Python5例成功、GDScript生成、tool往復1例成功。複数ファイル編集・長期計画・thinkingモード・実Godotコンパイルは未検証。 |
| C. ComfyUI / Vision評価 | Prompt作成に利用可能／dataset評価の品質は未判定 | WD14とQ8 Visionを実装・実測済み。SDXL/PonyタグとFLUX/Krea2自然文を生成。実画像のLoRA/FaceSwap評価やComfyUIとの同時生成試験は未実施。 |
| D. Local AI Server | 必要時ロード/使用後Unloadの単一ユーザーPoC基盤として適する | loopback API・再起動・GPU offload・8K〜64K動作・cache上限を検証。Web UIからの自動ロード/停止は追加実測を参照。長期soak、認証付き多ユーザー運用、同時負荷は別途必要。 |

## Visionと生データ

初回text測定時点ではVision未実施。現在はQ8 projector配置・Vision実測済みです。下記v1.1追記を参照。

- 最終品質: [20260923-093716-quality-ctx8192.json](results/20260923-093716-quality-ctx8192.json) / [CSV](results/20260923-093716-quality-ctx8192.csv)。
- 各JSONには完全なrequest/response/usage/timings/SSEとRAM/VRAMサンプルを保存。CSVは主要計測値。
- `results/context-summary.csv`: 最終context比較。`results/tuning-*.json`: エンジン比較。
- `results/server-state.json`: 最後の8K起動情報（停止後も残る）。`logs/*-startup.json`: 過去の起動時間とcommand。
- `sources/`: 取得した公式資料とruntime release manifest。

## Local Web UI・GPU共有（追加実測）

配置先: `projects/bonsai2-poc/webui/`、カスタムLocal Web UI v1.0.0（Python標準ライブラリ）。
Browser → `127.0.0.1:8765` → localhost OpenAI互換API `127.0.0.1:8080/v1/` → Bonsai 2。
Web UIはGPUモデルをロードしません。起動時BonsaiはOFF、送信時に自動ロード、15分間推論がなければ自動Unload。
Open WebUIは[公式資料](https://docs.openwebui.com/getting-started/)上このAPIへ接続可能ですが、必要なGPU lifecycle制御には別の管理層が要るため、依存の少ない専用UIを選択しました。Docker未使用。

| 項目 | 実測・状態 |
|---|---|
| Cold process start（Web UI送信→サーバー起動処理完了） | 3.248秒 |
| Server起動→health OK | 2.661秒 |
| llama-serverログ上model loaded | 2.452秒 |
| First request TTFT（model health後） | 0.279秒 |
| OFF→最初の表示トークン（cold start + TTFT、近似） | 3.527秒 |
| 起動前 GPU全体使用VRAM | 2059MiB |
| ACTIVE後 GPU全体使用VRAM | 8480MiB |
| 5プリセット試験後 ACTIVE VRAM | 8498MiB |
| 手動停止前→後 | 8515→1968MiB |
| 手動停止によるVRAM解放量 | **6547MiB**、所有PID終了確認 |
| 再ロード health / first TTFT | 2.630秒 / 0.249秒 |
| 再ロード後会話 | 成功。終了時再停止・Bonsai OFF確認 |
| Auto Unload | 対応。1分設定の短縮試験で6518MiB解放。通常設定15分へ復帰 |
| Auto Reload | 対応。Web UIからOFF時に送信すると起動→health→応答 |
| GPU状態表示 | GPU名、VRAM used/free、Bonsai ACTIVE/OFFをUI/status_bonsai2.batで表示 |

Auto Unload試験では、起動35秒後にUIを介さず8080番APIへ推論を送信。さらに35秒後もACTIVEだったため、外部APIの活動がタイマーを延長したことを確認。その後1分経過でOFFになりました。監視は`/metrics`の処理トークン数と処理中リクエスト数を使用。
常時待機するWeb UIのPythonプロセスは約30MB working set（測定時）。GPU上に独自モデルは存在しません。
nvidia-smiのVRAMはボード全体値で、デスクトップ/ComfyUI等が同時に変動すると差分へ混入します。今回の前後比較ではBonsaiプロセス終了と約6.5GBの解放を同時に確認。
起動時間は推論プロセスがOFFだった状態からの実測で、OSのファイルキャッシュは残っていました。完全なcold disk読込時間ではありません。

### Web UI機能と品質

- General、Japanese、Coding、Tower Manager JSON、ComfyUI Promptの5種類をHTTP経由で生成。すべて応答を受信。
- 会話履歴をSQLite `data/chats.sqlite3` に保存し、Web UIプロセス再起動後も同一会話を取得できた。
- 4種類のsystem promptは`config/presets.json`、timeout/portは`config/settings.json`。Temperature、Top P、max tokensは画面から編集可能。
- 最初のGeneral回答はBonsai 2の説明を誤認したため、プリセットへモデルの正しい説明を明記して再試験。
- 修正後General回答: Bonsai 2は、Prism MLが開発した約270億パラメータの3値（ternary）言語モデルです。
- 修正後Tower Manager: schema検証 True。応答内容はゲーム状態と照合が必要。
- 初回時点で未実施だった画像Upload/Visionはv1.1で完了。Local Tool Calling実行器は未追加。
- 初回のブラウザ検証中断は履歴。v1.1では実ブラウザのUpload・WD14・SDXL/Krea2生成とレイアウトを確認済み。

Web UI追加の性能比較: 既存APIの日本語TTFT中央値0.253秒、decode中央値81.77 tokens/secに対し、Web UI最初の送信のTTFTはhealth後0.279秒。
5試験のWeb UI経由decode中央値は78.96 tokens/sec。異なるprompt長とGPU背景負荷を含むため厳密な同条件差分ではありません。
UIは単一PC・単一slotのPoCです。Web UIのHTTPはlocalhostのみ。LAN公開・Cloud API設定はありません。

再現: `start_bonsai2_webui.bat` → `http://127.0.0.1:8765/`、Bonsai手動停止は`stop_bonsai2.bat`、UIごと終了は`stop_bonsai2_webui.bat`。
生データ: `results/webui-integration.json`、`results/idle-unload-test.json`、`results/webui-preset-recheck.json`、`results/last-vram-release.json`。


## Multimodal Workbench v1.1 実測（2026-09-23）

追加ファイルは全てmaru配置。ComfyUI/Python本体/CUDA/Driver/PATHは変更なし。
Q8 projector: 629,246,976 bytes、SHA256 `6807ede61d570bb86ba34b756a0fa109edc33668604de867c6ea6d8f1d631903`。
WD14 ONNX: 467,460,978 bytes、SHA256 `e6774bff34d43bd49f75a47db4ef217dce701c9847b546523eb85ff6dbba1db1`。
モデル `SmilingWolf/wd-swinv2-tagger-v3`、revision `627aef95638667ddcaa3ac8ae625e88ea5b02f51`、ラベルCSV 308,468 bytes。
Prism runtime/RTX4090/CUDA設定は上記text baselineと同じ。Visionのみmmproj Q8とimage-max-tokens=1024を追加。

テスト画像は640×480の白地、左の赤い正方形、右の青い円、上の黒字TESTという合成fixture。
人物・写真・衣装・dataset評価精度を代表する試験ではありません。

| 測定 | 結果 |
|---|---:|
| WD14 CPU load | 1.130秒 |
| WD14 inference | 0.223秒 |
| WD14 worker全体 | 1.748秒 |
| WD14前 / load後 / 推論後 / worker終了後のGPU全体 | 1969 / 1969 / 1969 / 1969 MiB |
| Vision cold start: process launch→health | 2.888秒 |
| 起動PowerShell呼出し全体 | 3.466秒 |
| First Vision request TTFT（health確認後の要求） | 0.630秒 |
| Vision request全体 | 4.346秒 |
| Vision Prompt / Generated tokens | 372 / 337 |
| Vision generation | 90.47 tok/s |
| Vision測定中GPU全体 peak | 9381 MiB |
| llama-server RAM working set peak | 6479.9 MiB |
| SDXL pipeline（WD14 rawキャッシュ） | 0.029秒 |
| Krea2 pipeline（Vision＋自然文、サーバー起動済み） | 10.080秒 |
| FLUX pipeline（同条件） | 6.602秒 |
| Bonsai ACTIVE→OFF GPU全体 | 9432 → 1992 MiB |
| 停止による解放量 | 7440 MiB（7.27 GiB） |
| 再ロード process launch→health | 2.925秒 |
| 再ロード後Vision TTFT | 0.608秒 |

Cold startは**プロセス停止状態からの起動**であり、OSページキャッシュを消去したディスクcold測定ではありません。
Model loadの運用指標はlaunch-to-health（重みロード・GPU初期化・pollを含む）です。純粋なファイル読込時間との分離測定はしていません。
VRAMはnvidia-smiのGPU全体値で、他アプリのVRAMも含みます。停止時PID終了を確認済み。
WD14はCPUExecutionProviderだけを指定、処理後workerが終了。WD14専用CUDA割当はありません。
OFF時の約2GiBはBonsaiが常駐している意味ではありません。

### 完成条件と品質

- A: 実ブラウザで画像Upload→自動WD14→タグ/confidence表示→Copy Allの成功表示を確認。ブラウザのclipboard読出しでは内容検証できず、OS側貼付けの照合は未実施。
- B: SDXL生成成功、BonsaiはOFFを維持。選択タグ1個だけの出力、raw confidenceファイル不変、閾値変更時のキャッシュ再利用を検証。
- C: 同じ画像のKrea2/FLUXがタグ羅列ではなく自然文を出力。Krea2は色・左右・図形・TESTを含む説明。Pony score追加は明示ON時だけ。
- D: Q8 Visionが左右・形・色・文字を正答。手動停止→再ロード後にも「赤い正方形」と回答。
- E: PYのゼロ除算問題と修正案を提示。TXTの固有名、JSONの42を抽出。壊れたJSONはparserエラー情報を保持。
- F: Bonsai PID終了、WD14 worker終了、VRAM解放を実測。画像→4形式の比較も成功。
- サイズ超過TXT・不正PNG・EXE・パス付きfilenameを拒否。BATはデータとして保存されるだけで実行されない。
- Auto Unload: 1分に短縮したVision試験で約67.3秒後OFF。設定は15分へ復元。
- Auto Reload: Web UIのVision要求からロード→health→同一要求の処理が成功。直接8080 APIの自動起動proxyは未実装。

WD14はこのfixtureから `no_humans`, `simple_background`, `white_background`, `english_text`, `text_focus` を抽出。
図形の色・形はタグだけでは十分に表現できず、Visionと併用する価値があります。
Krea2/FLUX向けPromptの画像生成結果は検証していません。現在の自然文presetが特定モデルの最適解という意味ではありません。
PDFはPriority 2で未実装。BF16 projector未配置につきQ8/BF16の精度・速度・VRAM・RAM比較は未実施。
BF16は任意の比較用で、今回の動作に追加モデルは不要です。実写真・人物・LoRA/FaceSwap dataset品質は別試験が必要です。

生データ: `results/workbench-tests.json`、`results/workbench-edge-tests.json`、`data/jobs/`、各サーバー起動ログ。
追加の実ブラウザ試験: `results/workbench-browser-tests.json`。通常チャットの自動ロードと回答、
text-only PID 54224からVision PID 42836への自動切替、保存済み画像への「赤色、正方形」という回答を確認。
タグtext_focusの選択解除がSDXL出力へ反映され、生成後も解除状態が保持されました。
前処理根拠: [WD14公式実装](https://huggingface.co/spaces/SmilingWolf/wd-tagger/blob/main/app.py)。
Vision互換性: [Bonsai公式](https://github.com/PrismML-Eng/Bonsai-demo/blob/main/VISION.md)とローカルQ8実推論で確認。


## Utility Tabs v1.2（2026-09-23）

MARU Local AI Workbenchへ改称し、Image Tools / Prompt Libraryを追加。
既存Chat/Studio/モデル設定/履歴を維持。詳しい利用方法・配置・制限は[UTILITY_GUIDE.md](UTILITY_GUIDE.md)。

Prompt LibraryはSQLite・複数Encoder・全文検索・4種類のFilter・Favorite・Duplicate・version履歴・Reference・JSON Import/Exportを実装。
DB `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`、Referenceは別ファイル。
隔離SQLiteで検索全対象、version競合拒否、履歴・画像付きJSON往復、再接続後の保持を検証。
実ブラウザでもサンプルPrompt保存→一覧反映→再起動後の表示を確認。

Resize/Crop/PNG/JPEG/WEBP/AVIF変換はCPU。
320×180透明fixtureを160×90へ比率維持Resize、160×180へCrop、JPEGの透明部分を指定した緑背景へ合成。
20枚64×64のZIP出力は0.096秒。Bonsai OFFを維持したまま成功。
画面で画像Upload→Resize、背景削除、Upscaleの実行経路も確認。

### 画像AIの実測

Upscale: 作者公式Real-ESRGAN ncnn Vulkan 20220424 portable、45.47MBのZIPを専用runtimeへ展開。
RTX4090のVulkan GPU 0をworkerログで確認。x4plus / tile128 / 1:1:1。
2xはx4モデル結果のLanczos縮小。測定入力は公式runtimeに付属する220×220 JPEG。
本機のdriver/CUDA/PyTorch/ComfyUI環境への変更なし。

| 処理 | 全体時間 | GPU全体VRAM: 前 → sampled peak → 終了後 |
|---|---:|---:|
| Real-ESRGAN 2x | 3.459秒 | 2121 → 2825 → 2039 MiB |
| Real-ESRGAN 4x | 2.172秒 | 2038 → 2820 → 2038 MiB |
| Upscale + Bonsai ACTIVE | 1.968秒 | 8630 → 9336 → 8554 MiB |

GPU値はGPU全体のnvidia-smi値。0.25秒間隔のsampleであり、瞬間peakの厳密値・専有VRAMではありません。
各workerの終了を確認。Bonsai ACTIVE試験では処理前後で同一Bonsai PID 49624を保持し、勝手に停止していません。
試験後のBonsai手動停止は成功、最終状態OFF。

背景削除: rembg配布のU2Netp ONNX 4.57MB、MD5公開値一致。CPUExecutionProviderだけを指定。
合成の非人物fixture（384×384の青い花瓶）でload 0.055秒、
inference/postprocess 0.075秒、worker起動/出力を含む全体 0.425秒。
Alpha Maskの四隅0、中心254（0–255）を確認。透明PNG・Maskを両方保存。
Maskには花瓶の影も含まれました。髪・毛・半透明物・実写真全般の精度を保証する試験ではありません。
処理ごとにworker終了、背景削除の専用GPU割当なし。[VRAM]は付けていません。
BiRefNet General ONNX（約973MB）はadapter準備済み・未配置・未実測。大容量モデルは取得していません。

### 表示・安全動作・未検証事項

- [VRAM]はChat、Vision/File Analysis、自然文Prompt生成、4形式比較、Upscaleに表示。CPU版WD14/背景削除/Library/Resize/Crop/変換/Downloaderには非表示。
- Upscale前の空きVRAM確認あり。4GiBの開始条件は運用上の安全余裕で、必要VRAMの予測値ではない。
- Instaloader 4.15.3を専用venvに導入。URL解析/選択保存を独立moduleに実装。コード内の認証情報、Cookie抽出、ログイン迂回なし。
- Instagramは検証用の実投稿URL未指定。URL拒否・エラー表示の経路を検証し、single/carousel/reelの実サイト取得成功は未検証。
- 公開投稿でもInstagram側のログイン要求・レート制限・仕様変更で「取得できません」になる場合がある。
- 追加の画像モデル/runtimeの取得は45MB/4.6MBの小規模ファイルのみ。約973MBのBiRefNetは未取得。
- Reference Video、動画編集、任意の新しいAI backendの自動導入は今回未実装。

生データ: `results/utility-tests.json`、`results/image-ai-tests.json`、`data/image_tools/<Job ID>/info.json`とworkerログ。
回帰試験 `results/utility-regression.json` では、VRAM不足時の起動拒否、Instagram取得不能メッセージ、
既存WD14、既存Chat（「動作確認OK」）、手動Unloadを確認。最終Bonsai OFF。
実ブラウザでLibraryのFavorite保存・v1/v2履歴表示・再起動後の永続化、CPU背景削除、GPU Upscaleと[VRAM]表示も確認。
資料: [Real-ESRGAN公式](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan)、
[rembg U2Netp実装](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/u2netp.py)、
[BiRefNet公式](https://github.com/ZhengPeng7/BiRefNet)、[Instaloader公式](https://instaloader.github.io/as-module.html)。


## v1.3.0 — Instagram Video / Studio → Library（2026-09-23）

### 実装

- `03 / Prompt & Analysis` を編集可能な最終Prompt欄へ変更。Save to Prompt Library → 確認Dialog → 保存 → Open in Prompt Library。画面の編集後テキストを保存し、生成前の内容で上書きしない。
- TitleはTarget・主要Tags・元ファイル名からCPUで生成。Model Typeと実際のcheckpoint名を別保存。不明なModel・Text Encoderは空欄。
- Library一覧にThumbnail / Type / Model Type / Tags / Updated。詳細にAnalysis、WD14タグ・source metadata、raw scoresへのリンク、Copy Analysisを追加。
- 同じPrompt全文と元画像SHA-256が一致するとPossible duplicate。確認チェックで意図的な重複保存が可能。既存レコードを自動上書きしない。
- InstagramはSingle Image / GraphVideo（Reel含む）/ GraphSidecar（画像・動画混在）を同じ一覧へ展開。公開APIから得た幅・高さ・動画長を表示。不明値は不明と表示、ファイルサイズは取得後に確定。
- Previewはlocalhostへキャッシュした画像／動画を表示。HTML video controls、autoplayなし、HTTP RangeによるSeek。Download Selected / Download All。
- 配信されたmediaのbytesを無変換で保存。MP4 / WebM / MOV / M4Vに対応し、source containerを維持。公開セッションでInstaloaderが取得できた配信版を使用するため、投稿者のアップロード原本・全画質候補の取得を保証しない。
- Sidecar JSONにはcanonical source URL、post ID、media種別・1始まりindex、元ファイル名、UTC保存時刻、bytes、Content-Type、取得できた寸法・時間、reencoded=false。captionやprofile情報は保存しない。
- 本機能はBonsai起動を要求しない。Downloader / Save / asset copyにVRAMバッジなし。WD14は既存のCPU実装を維持。

### DB / Asset

正式DBは `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db` のまま。
`PRAGMA user_version=2`。promptsへ `model_type TEXT`、`analysis TEXT`、`metadata TEXT(JSON object)`、`assets TEXT(JSON array)` を追加。
既存レコード・v1履歴を保持し、初回移行前に同じdataフォルダへ `maru_workbench.pre-v2-*.db` をSQLite backupで保存。
既存model値をModel Typeへ推測移行しない。旧JSON backup schema1をImport可能、新Exportはschema2。

Asset領域は `C:\Users\maruk\Models\Bonsai-demo\data\prompt_assets`。
元画像bytesをUUID名でコピーし、source_image / reference_imageを別roleで関連付け。最初は同じoriginalを参照し、一覧用thumbnailは別PNG。
Reference変更時はsource_imageを維持し、reference_imageだけを差し替える。WD14全scores JSONも独立コピー。SQLiteに画像binaryは格納しない。
first_frame / last_frame / reference_video / generated_videoのroleを許容。Video添付UIは今回の対象外。
JSON Exportは元画像・thumbnail・raw scores・履歴を含む。既存のasset合計12 MiB／JSON 20 MiB制限を維持。

Downloader保存先は既存設定 `C:\Users\maruk\Documents\Genelate_img\etc` を維持（D:へ重複作成なし）。
Preview一時領域はproject/data/media_previews。次回Preview時に30分超のファイルを削除。1件250 MiB、180秒、cache合計1 GiB超で新規Previewを拒否。
Previewは再生前に対象ファイル全体を取得するため、大きい動画は待機時間がある。ブラウザ非対応codecは保存できても再生できない場合がある。
認証が必要な投稿・Instagramのアクセス制限は「取得できません」と表示。Cookie取込・認証回避は実装していない。

### 検証結果（実測とfixtureを分離）

| 完成条件 | 結果 |
|---|---|
| Test 1: 実Instagram画像投稿 → Preview / Download | **未検証：確認用の実投稿URL未提供** |
| Test 2: 実Instagram Video / Reel → Preview / Download / 再生 | **未検証：確認用の実投稿URL未提供** |
| Test 3: 実Instagram混在Carousel → Selected | **未検証：確認用の実投稿URL未提供** |
| Test 4: 画像Upload → WD14 → Krea2 → 手動編集 → Dialog → Save | 実ブラウザで成功。RTX 4090でVision + Prompt生成 14.26秒 |
| Test 5: Reference / Model Type / Tags / 編集後Prompt / Copy | 実ブラウザで成功。clipboard全文一致、保存画像SHA-256一致 |
| Test 6: Bonsai OFFでSearch / Edit / Copy / Save | 成功。v2保存と再起動後の永続化を確認 |
| Test 7: Bonsai OFFでDownloader | 合成fixtureでは画像・動画Preview、2/3件選択保存、3件全保存に成功。実Instagram接続は未検証 |

実際のStudio job: `ef0e0e37a3044b8c9f227882077fc304`。Library sample: `QA v1.3 · Krea2 edited prompt` (`4dfe696941174419ace3c177c73b1f82`)。
検証用の赤い正方形／青い円の画像を使用。WD14 CPU load 1.16秒、inference 0.22秒。
モデル・encoder名の空欄も確認。生成内容の品質評価と保存機能の正当性は別問題。

分離した8766テストサーバーでCDN応答をmockし、既存FFmpegのCPUエンコーダで作った2秒・320×180 H.264 MP4（10,530 bytes）をブラウザで再生。
これは**実Instagram取得の成功を意味しない**。製品のダウンロード処理にFFmpegは使用しない。
Range 206（先頭・末尾・途中）/ 416、元bytes一致、Sidecar、選択保存、全保存、移行backup、旧履歴Import/Export、元Job画像削除後のLibrary画像保持、重複警告を自動テストで確認。
テストサーバーと一時ファイルは終了・削除済み。

最終CPU機能の検証前後: GPU全体 2097 → 2102 MiB、Bonsai OFF / inference PIDなし。
この値は他アプリ・表示用VRAMを含むボード全体であり、Library専用VRAM値ではない。Web UIのみ127.0.0.1:8765で待機。

変更: `webui/app.py`, `webui/prompt_library.py`, `webui/media_downloader.py`, `webui/static/index.html`, `studio.js`, `utilities.js`, `utilities.css`, 新規`extensions.js`。
検証: `tests/test_v13.py`, `tests/serve_v13_fixture.py`, `tests/verify_v13_live.py`。
結果: `results/v13-unit-tests.json`, `results/v13-live-tests.json`。
再現: `.venv\Scripts\python.exe tests/test_v13.py`。fixture用MP4はtests/preview-fixture.mp4を同梱。
資料: [Instaloader Post API](https://instaloader.github.io/module/structures.html)。本機の4.15.3実装も確認済み。
