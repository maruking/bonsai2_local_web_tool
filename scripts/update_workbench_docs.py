"""Render the workbench report from measured test results."""
import json
from pathlib import Path
P=Path(__file__).resolve().parents[1]
readme=P/'README.md'
s=readme.read_text(encoding='utf-8')
s=s.replace('Web UIは独立したPython 3.12専用venvの標準ライブラリのみを使用します。バージョン `1.0.0`、','Web UIは独立したPython 3.12専用venvを使用します。バージョン `1.1.0`。画像用Pillow、WD14用NumPy/ONNX Runtime CPUはこのvenv内だけに追加しています。')
s=s.replace('画像UploadはVision projector未配置につき現在無効。mmproj配置後の拡張点は既存`test_vision.py`とOpenAI形式の画像メッセージです。','画像Upload、Q8 projectorによるVision、WD14、ファイル解析をPrompt Studioへ実装済みです。')
s=s.replace('ブラウザ画面の自動操作はComputer UseがURLを安全に特定できず停止したため未確認です。','初回のブラウザ検証は中断しましたが、今回の拡張では実ブラウザでUpload・WD14・コピー操作・SDXL/Krea2生成とレイアウトを確認しました。')
start=s.index('## Vision（別試験・未実施）') if '## Vision（別試験・未実施）' in s else s.index('## Prompt Studio / File Analysis（v1.1）')
end=s.index('## 既存環境',start)
s=s[:start]+'''## Prompt Studio / File Analysis（v1.1）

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

- Text: `C:\\Users\\maruk\\Models\\Bonsai-demo\\Ternary-Bonsai-2-27B-PTQ1_0.gguf`
- Vision: `C:\\Users\\maruk\\Models\\Bonsai-demo\\vision\\Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf`
- WD14: `C:\\Users\\maruk\\Models\\Bonsai-demo\\wd14\\model.onnx` と `selected_tags.csv`

不足ファイルはありません。BF16 projectorは任意の比較用で、現在の動作に不要です。
Visionは同じPrism CUDA runtimeに `--mmproj <上記Q8ファイル> --image-max-tokens 1024` を追加します。
初回Vision要求時にtext-onlyサーバーが動いていれば、推論中でないことを確認してVision対応で再起動します。
以後textはVisionサーバーを再利用。Stopまたは15分無使用で両方ともUnloadします。
外部8080クライアントとVision切替を同時に行う用途は、この単一利用者PoCの対象外です。

専用venvの依存関係は `requirements-workbench.txt` に固定しました。再構築時のみ:

```powershell
.\\.venv\\Scripts\\python.exe -m pip install -r requirements-workbench.txt
```

モデルファイルを取得するスクリプトはありません。
再試験: `tests/test_workbench.py`、`tests/test_workbench_edges.py`。後者はタイマーを一時1分にし、finallyで15分へ戻します。
実行中はUIから別の推論を送らず、測定完了を待ってください。

参照: [Bonsai公式Vision手順](https://github.com/PrismML-Eng/Bonsai-demo/blob/main/VISION.md)、
[WD14 model](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3)、
[公式前処理実装](https://huggingface.co/spaces/SmilingWolf/wd-tagger/blob/main/app.py)。
WD14は白背景合成・正方形pad・448px bicubic・BGR float32 NHWCを再現しています。

''' + s[end:]
readme.write_text(s,encoding='utf-8')
r=json.loads((P/'results/workbench-tests.json').read_text(encoding='utf-8'))['checks']
e=json.loads((P/'results/workbench-edge-tests.json').read_text(encoding='utf-8'))
v=r['vision'];w=r['wd14']['metrics'];release=r['release']['release'];reload=r['vision_reload']
report=P/'REPORT.md';s=report.read_text(encoding='utf-8')
s=s.replace('| C. ComfyUI / Vision評価 | テキスト補助は可能／Visionは判定保留 | text API動作。mmproj未配置のため画像、LoRA、FaceSwap dataset評価は未実施。ComfyUIとのVRAM競合も未測定。 |','| C. ComfyUI / Vision評価 | Prompt作成に利用可能／dataset評価の品質は未判定 | WD14とQ8 Visionを実装・実測済み。SDXL/PonyタグとFLUX/Krea2自然文を生成。実画像のLoRA/FaceSwap評価やComfyUIとの同時生成試験は未実施。 |')
s=s.replace('Vision未実施。maru配置待ち: `Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf`（629,246,976 bytes）。手順はREADME。','初回text測定時点ではVision未実施。現在はQ8 projector配置・Vision実測済みです。下記v1.1追記を参照。')
s=s.replace('- Vision mmproj未配置。画像UploadとVision推論は未実施。Local Tool Calling実行器も未追加。','- 初回時点で未実施だった画像Upload/Visionはv1.1で完了。Local Tool Calling実行器は未追加。')
s=s.replace('- ブラウザ画面の自動クリック検証はComputer Useが現在URLを確信できず停止。静的HTML/CSS/JSの配信、JavaScript構文、会話API、履歴、起動停止のローカルHTTP試験は成功。','- 初回のブラウザ検証中断は履歴。v1.1では実ブラウザのUpload・WD14・SDXL/Krea2生成とレイアウトを確認済み。')
section=f'''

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
| WD14 CPU load | {w['load_seconds']:.3f}秒 |
| WD14 inference | {w['inference_seconds']:.3f}秒 |
| WD14 worker全体 | {w['total_seconds']:.3f}秒 |
| WD14前 / load後 / 推論後 / worker終了後のGPU全体 | {w['gpu_before_mib']:.0f} / {w['gpu_loaded_mib']:.0f} / {w['gpu_inference_mib']:.0f} / {w['gpu_off']['used_mib']} MiB |
| Vision cold start: process launch→health | {v['startup']['startup']['health_seconds']:.3f}秒 |
| 起動PowerShell呼出し全体 | {v['startup']['startup']['launch_seconds']:.3f}秒 |
| First Vision request TTFT（health確認後の要求） | {v['ttft_seconds']:.3f}秒 |
| Vision request全体 | {v['inference_seconds']:.3f}秒 |
| Vision Prompt / Generated tokens | {v['usage']['prompt_tokens']} / {v['usage']['completion_tokens']} |
| Vision generation | {v['tokens_per_second']:.2f} tok/s |
| Vision測定中GPU全体 peak | {v['peak_gpu_mib']:.0f} MiB |
| llama-server RAM working set peak | {v['peak_ram_mib']:.1f} MiB |
| SDXL pipeline（WD14 rawキャッシュ） | {r['sdxl']['total_pipeline_seconds']:.3f}秒 |
| Krea2 pipeline（Vision＋自然文、サーバー起動済み） | {r['krea2']['total_pipeline_seconds']:.3f}秒 |
| FLUX pipeline（同条件） | {r['flux']['total_pipeline_seconds']:.3f}秒 |
| Bonsai ACTIVE→OFF GPU全体 | {release['gpu_before']['used_mib']} → {release['gpu_after']['used_mib']} MiB |
| 停止による解放量 | {release['vram_released_mib']} MiB（{release['vram_released_mib']/1024:.2f} GiB） |
| 再ロード process launch→health | {reload['startup']['startup']['health_seconds']:.3f}秒 |
| 再ロード後Vision TTFT | {reload['ttft_seconds']:.3f}秒 |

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
- Auto Unload: 1分に短縮したVision試験で約{e.get('vision_auto_unload',{}).get('elapsed',0):.1f}秒後OFF。設定は15分へ復元。
- Auto Reload: Web UIのVision要求からロード→health→同一要求の処理が成功。直接8080 APIの自動起動proxyは未実装。

WD14はこのfixtureから `no_humans`, `simple_background`, `white_background`, `english_text`, `text_focus` を抽出。
図形の色・形はタグだけでは十分に表現できず、Visionと併用する価値があります。
Krea2/FLUX向けPromptの画像生成結果は検証していません。現在の自然文presetが特定モデルの最適解という意味ではありません。
PDFはPriority 2で未実装。BF16 projector未配置につきQ8/BF16の精度・速度・VRAM・RAM比較は未実施。
BF16は任意の比較用で、今回の動作に追加モデルは不要です。実写真・人物・LoRA/FaceSwap dataset品質は別試験が必要です。

生データ: `results/workbench-tests.json`、`results/workbench-edge-tests.json`、`data/jobs/`、各サーバー起動ログ。
前処理根拠: [WD14公式実装](https://huggingface.co/spaces/SmilingWolf/wd-tagger/blob/main/app.py)。
Vision互換性: [Bonsai公式](https://github.com/PrismML-Eng/Bonsai-demo/blob/main/VISION.md)とローカルQ8実推論で確認。
'''
marker='\n\n## Multimodal Workbench v1.1'
if marker in s:s=s[:s.index(marker)]
report.write_text(s+section,encoding='utf-8')
print('README and REPORT updated')
