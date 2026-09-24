"""Append measured utility results without overwriting earlier Bonsai reports."""
import json
from pathlib import Path
P=Path(__file__).resolve().parents[1]
r=json.loads((P/'results/image-ai-tests.json').read_text(encoding='utf-8'))
c=json.loads((P/'results/utility-tests.json').read_text(encoding='utf-8'))
b=r['background_nonhuman']['outputs'][0]
def peak(value):return max(s['gpu_total_used_mib'] for s in value['metrics']['samples'])
rows=[]
for key,label in [('upscale_2','Real-ESRGAN 2x'),('upscale_4','Real-ESRGAN 4x'),('upscale_with_bonsai','Upscale + Bonsai ACTIVE')]:
    v=r[key]['outputs'][0];m=v['metrics']
    rows.append(f"| {label} | {v['seconds']:.3f}秒 | {m['gpu_before']['used_mib']} → {peak(v):.0f} → {m['gpu_after']['used_mib']} MiB |")
section=f'''

## Utility Tabs v1.2（2026-09-23）

MARU Local AI Workbenchへ改称し、Image Tools / Prompt Libraryを追加。
既存Chat/Studio/モデル設定/履歴を維持。詳しい利用方法・配置・制限は[UTILITY_GUIDE.md](UTILITY_GUIDE.md)。

Prompt LibraryはSQLite・複数Encoder・全文検索・4種類のFilter・Favorite・Duplicate・version履歴・Reference・JSON Import/Exportを実装。
DB `C:\\Users\\maruk\\Models\\Bonsai-demo\\data\\maru_workbench.db`、Referenceは別ファイル。
隔離SQLiteで検索全対象、version競合拒否、履歴・画像付きJSON往復、再接続後の保持を検証。
実ブラウザでもサンプルPrompt保存→一覧反映→再起動後の表示を確認。

Resize/Crop/PNG/JPEG/WEBP/AVIF変換はCPU。
320×180透明fixtureを160×90へ比率維持Resize、160×180へCrop、JPEGの透明部分を指定した緑背景へ合成。
20枚64×64のZIP出力は{c['batch20_zip']['seconds']:.3f}秒。Bonsai OFFを維持したまま成功。
画面で画像Upload→Resize、背景削除、Upscaleの実行経路も確認。

### 画像AIの実測

Upscale: 作者公式Real-ESRGAN ncnn Vulkan 20220424 portable、45.47MBのZIPを専用runtimeへ展開。
RTX4090のVulkan GPU 0をworkerログで確認。x4plus / tile128 / 1:1:1。
2xはx4モデル結果のLanczos縮小。測定入力は公式runtimeに付属する220×220 JPEG。
本機のdriver/CUDA/PyTorch/ComfyUI環境への変更なし。

| 処理 | 全体時間 | GPU全体VRAM: 前 → sampled peak → 終了後 |
|---|---:|---:|
{chr(10).join(rows)}

GPU値はGPU全体のnvidia-smi値。0.25秒間隔のsampleであり、瞬間peakの厳密値・専有VRAMではありません。
各workerの終了を確認。Bonsai ACTIVE試験では処理前後で同一Bonsai PID {r['bonsai_before_upscale']['server_pid']}を保持し、勝手に停止していません。
試験後のBonsai手動停止は成功、最終状態OFF。

背景削除: rembg配布のU2Netp ONNX 4.57MB、MD5公開値一致。CPUExecutionProviderだけを指定。
合成の非人物fixture（384×384の青い花瓶）でload {b['metrics']['load_seconds']:.3f}秒、
inference/postprocess {b['metrics']['inference_seconds']:.3f}秒、worker起動/出力を含む全体 {b['seconds']:.3f}秒。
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
資料: [Real-ESRGAN公式](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan)、
[rembg U2Netp実装](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/u2netp.py)、
[BiRefNet公式](https://github.com/ZhengPeng7/BiRefNet)、[Instaloader公式](https://instaloader.github.io/as-module.html)。
'''
path=P/'REPORT.md';text=path.read_text(encoding='utf-8');marker='\n\n## Utility Tabs v1.2'
if marker in text:text=text[:text.index(marker)]
path.write_text(text+section,encoding='utf-8')
path=P/'README.md';text=path.read_text(encoding='utf-8')
text=text.replace('# Bonsai 2 27B Local AI Server — RTX 4090 PoC','# MARU Local AI Workbench — Bonsai 2 / RTX 4090')
text=text.replace('バージョン `1.1.0`','バージョン `1.2.0`')
if '## Utility Tabs v1.2' not in text:
    text=text.replace('## Local Web UI とGPU共有','''## Utility Tabs v1.2

**Image Tools**: Real-ESRGAN 2x/4x [VRAM]、CPUのResize/Crop/PNG・JPEG・WEBP・AVIF変換、
U2Netp背景削除、20枚Batch・ZIP、公開Instagram用Media Downloader。
**Prompt Library**: SQLite保存・検索Filter・Favorite・Duplicate・履歴・Reference・JSON Import/Export。
非AI UtilityはBonsai OFFでも動作します。[利用方法とモデル詳細](UTILITY_GUIDE.md)を参照してください。
BiRefNetは任意モデルとして未配置。Instagramの実投稿取得成功は未検証です。

## Local Web UI とGPU共有''')
path.write_text(text,encoding='utf-8')
print('Utility report written')
