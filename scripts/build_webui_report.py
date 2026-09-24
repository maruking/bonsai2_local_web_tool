"""Append independently measured Web UI lifecycle results to REPORT.md."""
import json
from pathlib import Path
import re
import statistics

PROJECT = Path(__file__).resolve().parents[1]
RESULTS = PROJECT / 'results'
ROOT = PROJECT.parents[1]
integration = json.loads((RESULTS / 'webui-integration.json').read_text(encoding='utf-8'))
idle = json.loads((RESULTS / 'idle-unload-test.json').read_text(encoding='utf-8'))
checks = json.loads((RESULTS / 'webui-preset-recheck.json').read_text(encoding='utf-8'))
assert idle['final']['bonsai'] == 'OFF' and idle['after_35_more_seconds']['bonsai'] == 'ACTIVE'
first = integration['conversations'][0]
start = first['meta']['cold_start']
pid = start['pid']
logs = []
for path in (ROOT / 'logs').glob('*-startup.json'):
    try:
        obj = json.loads(path.read_text(encoding='utf-8-sig'))
        if obj['pid'] == pid:
            logs.append(obj)
    except (ValueError, KeyError):
        pass
assert len(logs) == 1, 'Missing first Web UI model startup log'
server_log = Path(logs[0]['stderr']).read_text(encoding='utf-8-sig', errors='replace')
match = re.search(r'(\d+)\.(\d+)\.(\d+)\.(\d+) I srv  llama_server: model loaded', server_log)
model_load_seconds = int(match[1])*60 + int(match[2]) + int(match[3])/1000 + int(match[4])/1_000_000 if match else None
released = integration['manual_stop']['release']
api_rows = integration['conversations']
lines = [
    '## Local Web UI・GPU共有（追加実測）', '',
    '配置先: `projects/bonsai2-poc/webui/`、カスタムLocal Web UI v1.0.0（Python標準ライブラリ）。',
    'Browser → `127.0.0.1:8765` → localhost OpenAI互換API `127.0.0.1:8080/v1/` → Bonsai 2。',
    'Web UIはGPUモデルをロードしません。起動時BonsaiはOFF、送信時に自動ロード、15分間推論がなければ自動Unload。',
    'Open WebUIは[公式資料](https://docs.openwebui.com/getting-started/)上このAPIへ接続可能ですが、必要なGPU lifecycle制御には別の管理層が要るため、依存の少ない専用UIを選択しました。Docker未使用。', '',
    '| 項目 | 実測・状態 |', '|---|---|',
    f'| Cold start（Web UI送信→サーバー起動処理完了） | {start["launch_seconds"]:.3f}秒 |',
    f'| Server起動→health OK | {start["health_seconds"]:.3f}秒 |',
    f'| llama-serverログ上model loaded | {model_load_seconds:.3f}秒 |' if model_load_seconds is not None else '| llama-serverログ上model loaded | ログ抽出不可 |',
    f'| First request TTFT（model health後） | {first["meta"]["ttft_seconds"]:.3f}秒 |',
    f'| OFF→最初の表示トークン（cold start + TTFT、近似） | {start["launch_seconds"] + first["meta"]["ttft_seconds"]:.3f}秒 |',
    f'| 起動前 GPU全体使用VRAM | {start["before"]["used_mib"]}MiB |',
    f'| ACTIVE後 GPU全体使用VRAM | {start["after"]["used_mib"]}MiB |',
    f'| 5プリセット試験後 ACTIVE VRAM | {integration["active"]["gpu"]["used_mib"]}MiB |',
    f'| 手動停止前→後 | {released["gpu_before"]["used_mib"]}→{released["gpu_after"]["used_mib"]}MiB |',
    f'| 手動停止によるVRAM解放量 | **{released["vram_released_mib"]}MiB**、所有PID終了確認 |',
    f'| 再ロード health / first TTFT | {integration["reload"]["meta"]["cold_start"]["health_seconds"]:.3f}秒 / {integration["reload"]["meta"]["ttft_seconds"]:.3f}秒 |',
    f'| 再ロード後会話 | 成功。終了時再停止・Bonsai OFF確認 |',
    f'| Auto Unload | 対応。1分設定の短縮試験で{idle["released_mib"]}MiB解放。通常設定15分へ復帰 |',
    '| Auto Reload | 対応。Web UIからOFF時に送信すると起動→health→応答 |',
    '| GPU状態表示 | GPU名、VRAM used/free、Bonsai ACTIVE/OFFをUI/status_bonsai2.batで表示 |',
    '',
    'Auto Unload試験では、起動35秒後にUIを介さず8080番APIへ推論を送信。さらに35秒後もACTIVEだったため、外部APIの活動がタイマーを延長したことを確認。その後1分経過でOFFになりました。監視は`/metrics`の処理トークン数と処理中リクエスト数を使用。',
    '常時待機するWeb UIのPythonプロセスは約30MB working set（測定時）。GPU上に独自モデルは存在しません。',
    'nvidia-smiのVRAMはボード全体値で、デスクトップ/ComfyUI等が同時に変動すると差分へ混入します。今回の前後比較ではBonsaiプロセス終了と約6.5GBの解放を同時に確認。', '',
    '### Web UI機能と品質', '',
    '- General、Japanese、Coding、Tower Manager JSON、ComfyUI Promptの5種類をHTTP経由で生成。すべて応答を受信。',
    '- 会話履歴をSQLite `data/chats.sqlite3` に保存し、Web UIプロセス再起動後も同一会話を取得できた。',
    '- 4種類のsystem promptは`config/presets.json`、timeout/portは`config/settings.json`。Temperature、Top P、max tokensは画面から編集可能。',
    '- 最初のGeneral回答はBonsai 2の説明を誤認したため、プリセットへモデルの正しい説明を明記して再試験。',
    f'- 修正後General回答: {checks["general_answer"]}',
    f'- 修正後Tower Manager: schema検証 {checks["tower_schema_pass"]}。応答内容はゲーム状態と照合が必要。',
    '- Vision mmproj未配置。画像UploadとVision推論は未実施。Local Tool Calling実行器も未追加。',
    '- ブラウザ画面の自動クリック検証はComputer Useが現在URLを確信できず停止。静的HTML/CSS/JSの配信、JavaScript構文、会話API、履歴、起動停止のローカルHTTP試験は成功。',
    '',
    'Web UI追加の性能比較: 既存APIの日本語TTFT中央値0.253秒、decode中央値81.77 tokens/secに対し、Web UI最初の送信のTTFTはhealth後0.279秒。',
    f'5試験のWeb UI経由decode中央値は{statistics.median(r["meta"]["tokens_per_second"] for r in api_rows):.2f} tokens/sec。異なるprompt長とGPU背景負荷を含むため厳密な同条件差分ではありません。',
    'UIは単一PC・単一slotのPoCです。Web UIのHTTPはlocalhostのみ。LAN公開・Cloud API設定はありません。', '',
    '再現: `start_bonsai2_webui.bat` → `http://127.0.0.1:8765/`、Bonsai手動停止は`stop_bonsai2.bat`、UIごと終了は`stop_bonsai2_webui.bat`。',
    '生データ: `results/webui-integration.json`、`results/idle-unload-test.json`、`results/webui-preset-recheck.json`、`results/last-vram-release.json`。',
]
report = PROJECT / 'REPORT.md'
head = report.read_text(encoding='utf-8').split('## Local Web UI・GPU共有（追加実測）')[0].rstrip()
report.write_text(head + '\n\n' + '\n'.join(lines) + '\n', encoding='utf-8')
print(report)
