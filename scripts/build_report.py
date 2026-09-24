"""Build a report from completed local measurements; no estimated performance."""
import csv
import json
from pathlib import Path
import statistics
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark_bonsai2 import schema

project = Path(__file__).resolve().parents[1]
results = project / 'results'
reports = []
for path in sorted(results.glob('*-*-ctx*.json')):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if 'tests' in data and not data.get('error'):
        data['_file'] = path.name
        reports.append(data)
quality = [r for r in reports if '-quality-' in r['_file']][-1]
assert '--cache-ram 1024' in quality['startup']['command']
tests = quality['tests']
assert len(tests) == 39, 'Quality run incomplete'
by_context = {8192: quality}
for r in reports:
    if '-context-' in r['_file'] and '--cache-ram 1024' in r['startup']['command']:
        by_context[r['startup']['context']] = r
assert all(n in by_context for n in (8192, 16384, 32768, 65536)), 'Context sweep incomplete'

def f(value, precision=2):
    return f'{value:.{precision}f}' if isinstance(value, (int, float)) else str(value)

def maximum(rows, field):
    return max(r[field] for r in rows if r.get(field) is not None)

def group(prefix):
    return [r for r in tests if r['name'].startswith(prefix)]

lines = ['# Bonsai 2 27B — RTX 4090 実測レポート', '',
         '測定日: 2026-09-23 / Windows 11 Home 10.0.26200 / Core i9-13900KF / RAM約63.85GiB。',
         '8K text API baselineを構築し、品質テスト39リクエストと16K・32K・64Kの長文試験を完了。',
         'これは単一ユーザー・単一slotのPoC baselineです。長期間の無停止運転、複数Agent同時利用、thinkingモードの品質は未検証です。', '',
         '## モデルとruntime', '',
         '- モデル: maru配置の `Ternary-Bonsai-2-27B-PTQ1_0.gguf`。5,946,648,928 bytes（5.538GiB）。',
         '- SHA-256: `53107f530aa52eb00912263ab1ee29bd199261c87cd7b4ad4ca1318c1fe33ee3`。公式LFSと一致。',
         '- GGUF実読込: architecture `qwen35`、file type 143、PTQ1_0 / 1.75 bpw ternary / group 128。',
         '- Runtime: PrismML llama.cpp `prism-b10709-9a9394a`、exe表示 `0.2.0-dev (build 10709, commit 9a9394a89)`。MSVC 19.44.35228.0。',
         '- CUDA 13.3 Windows x64 portable build。GPU: NVIDIA GeForce RTX 4090、compute capability 8.9、24,564MiB (nvidia-smi)。Driver 616.92 / driver CUDA UMD 13.4。',
         '- 65/65層GPU offloadを起動ごとにログで確認。CPU-only推論ではありません。tokenization/API制御と一部host bufferはCPUに残ります。',
         '- 起動スクリプト: `start_bonsai2.bat`。API: `http://127.0.0.1:8080/v1/`、model alias `bonsai2-27b`。',
         '- Context 8192 / batch 512 / ubatch 128 / flash on / K,V f16 / parallel 1 / reasoning off / cache RAM 1024MiB / checkpoints 2。', '',
         '再現用の実行command:', '', '```powershell', '& ' + quality['startup']['command'].replace('--cors-origins http://127.0.0.1:8080,http://localhost:8080', '--cors-origins "http://127.0.0.1:8080,http://localhost:8080"'), '```', '',
         '選択根拠: [公式Bonsaiデモ](https://github.com/PrismML-Eng/Bonsai-demo)、[公式model card](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf)、[固定release](https://github.com/PrismML-Eng/llama.cpp/releases/tag/prism-b10709-9a9394a)。',
         'PTQ1_0とHadamard activation対応のためPrism forkを採用。Windows/CUDA/OpenAI互換APIは本機で確認済み。', '',
         '## 8K API実測', '',
         f'- Model load / launch-to-health: **{f(quality["startup"]["launch_to_health_seconds"])}秒**。OSファイルキャッシュあり、poll時間込み。',
         f'- 起動後idle GPU全体使用量: **{quality["startup"]["gpu_idle"]}MiB**。',
         f'- 39リクエスト中のGPU全体使用量ピーク: **{f(maximum(tests, "peak_gpu_total_used_mib"), 0)}MiB**。',
         f'- server working setピーク: **{f(maximum(tests, "peak_server_working_set_mib"))}MiB**。',
         f'- server private bytesピーク: **{f(maximum(tests, "peak_server_private_mib"))}MiB**。システムRAM使用量ピーク: **{f(maximum(tests, "peak_system_ram_used_mib"))}MiB**。', '',
         '| 試験 | 回数 | TTFT中央値 秒 | decode tokens/sec中央値 | 全体latency中央値 秒 | prompt tokens | generated tokens |',
         '|---|---:|---:|---:|---:|---|---|']
for label, prefix in [('日本語', 'japanese_'), ('Python', 'python_'), ('GDScript', 'gdscript'), ('JSON', 'json_'), ('Tower prompt', 'tower_prompt'), ('Tower schema', 'tower_schema'), ('Tool call', 'tool_call'), ('Tool往復', 'tool_roundtrip')]:
    rows = group(prefix)
    def span(key):
        vals = [r['usage'][key] for r in rows]
        return f'{min(vals)}–{max(vals)}'
    lines.append(f'| {label} | {len(rows)} | {f(statistics.median(r["ttft_seconds"] for r in rows), 3)} | {f(statistics.median(r["decode_tokens_per_second"] for r in rows))} | {f(statistics.median(r["total_latency_seconds"] for r in rows), 3)} | {span("prompt_tokens")} | {span("completion_tokens")} |')
lines += ['', 'TTFTは最初の非空SSE deltaまで。Tool callは引数を公開するまでの時間を含みます。decode速度はserver timings値であり、TTFT込みの速度ではありません。',
          'VRAMはデスクトップ等を含むボード全体値。初回作業前は2516MiB使用。WDDMのプロセス別VRAMはN/Aのためモデル単体のVRAMと混同しないでください。',
          'ログ上の8K主要GPU buffer: model 5395.33MiB、KV 512MiB、recurrent state 149.62MiB、compute 35.50MiB。CUDA context/allocator等は別途存在します。',
          '250ms以上の間隔でサンプリングしたピーク。RAM working setにはmapされたページ等を含み、private bytesはcommit量で物理RAMそのものではありません。', '',
          '## 品質', '']
for prefix in ('json_', 'tower_prompt_', 'tower_schema_'):
    rows = group(prefix)
    lines.append(f'- {prefix.rstrip("_")}: schema検証 **{sum(r.get("schema_pass", False) for r in rows)}/{len(rows)}**。キー、型、enum、confidenceの0〜1範囲を確認。')
lines += ['- 日本語: 3/3応答は日本語の会話として成立。ただし「少しだけ先置いても大丈夫」等の不自然な表現あり。自然さが常に高いとは判断しません。',
          '- Python: 空配列・1要素・通常値・負数・小数の5例で修正関数が成功。レビュー済み回答との一致確認後に実行。',
          '- GDScript: Godot 4のJSON.parse_string、Dictionary確認、文字列型確認、signal発火を生成。目視レビューのみ、Godot実行/コンパイルは未実施。',
          '- Tool Calling: get_tower_status(floor=37)をnative tool_callsで返し、固定ツール結果を渡した後にmaintenance/closedを反映。1往復成功。外部ツール実行や自律Agent全体の試験ではありません。',
          '- Tower内容: 皮肉とannoyed表現は生成できた一方、「道は一つ」「また左に転がった」等、入力にない状況を断定する例あり。truth_intent/confidenceは自己申告で真偽保証にはなりません。ゲーム状態を別途渡し、攻略情報の開示制御をアプリ側で行う必要があります。',
          '- JSON成功率は同一タスクのseed違い10試行ずつ。一般的な100%安定性を保証するものではありません。', '',
          'Tower Manager schema制約付きの実出力例:', '', '```json', group('tower_schema_')[0]['output'], '```', '',
          '## Context拡張（最終cache設定）', '',
          '| context上限 | 実prompt tokens | load秒 | idle GPU MiB | peak GPU MiB | peak RAM working set MiB | TTFT秒 | decode tok/s | total秒 | 検索 |',
          '|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
context_csv = []
for context, report in sorted(by_context.items()):
    row = next(r for r in report['tests'] if r['name'] == 'long_context_retrieval')
    values = [context, row['usage']['prompt_tokens'], f(report['startup']['launch_to_health_seconds']), report['startup']['gpu_idle'],
              f(row['peak_gpu_total_used_mib'], 0), f(row['peak_server_working_set_mib']), f(row['ttft_seconds']),
              f(row['decode_tokens_per_second']), f(row['total_latency_seconds']), 'PASS' if row['retrieval_pass'] else 'FAIL']
    lines.append('| ' + ' | '.join(map(str, values)) + ' |')
    context_csv.append(dict(context=context, result_file=report['_file'], prompt_tokens=row['usage']['prompt_tokens'],
                            idle_gpu_mib=report['startup']['gpu_idle'], peak_gpu_mib=row['peak_gpu_total_used_mib'],
                            ttft_s=row['ttft_seconds'], total_s=row['total_latency_seconds'], retrieval_pass=row['retrieval_pass']))
lines += ['', '各入力の中央に置いたキーAZURE-7319と階数37を検索。16K以降は約75%を実入力に使用。context上限までの完全充填試験や多数のneedle位置・実業務文書での評価ではありません。',
          '262Kは別stress testとしてスクリプトを用意、今回は未実施。テスト中のOOMなし。終了後は8Kへ復帰。', '',
          '## 最適化比較', '', 'llama-bench: pp512/tg128、各3回、depth 0。API測定と異なるエンジン単体試験。', '',
          '| 設定 | prompt tok/s 平均±SD | generation tok/s 平均±SD |', '|---|---:|---:|']
for name in ('baseline', 'batch1024', 'q8kv', 'flash_off'):
    data = json.loads((results / f'tuning-{name}.json').read_text(encoding='utf-8-sig'))
    pp = next(r for r in data if r['n_prompt'])
    tg = next(r for r in data if r['n_gen'])
    lines.append(f'| {name} | {f(pp["avg_ts"])} ± {f(pp["stddev_ts"])} | {f(tg["avg_ts"])} ± {f(tg["stddev_ts"])} |')
lines += ['', 'batch1024/ubatch256はprompt処理が速いものの生成速度の改善はなく、最終設定は広い品質・context試験を済ませた512/128を維持。',
          'q8 KVはこの短context試験では生成速度がやや低く、品質比較も未実施のため採用せず。Flash offの短文差は小さく、長文検証済みのFlash onを維持。',
          '全層GPU offloadは最初から確認済み。CPU fallbackや自動fitを使わず測定しました。', '',
          '## RAMと問題点', '',
          '最初の既定cache 8192MiB試験では、異なるpromptを保存するたびにRAM使用量が増加。ログでprompt cacheが約3063MiBまで増えたことを確認しました。']
initial = [r for r in reports if '-quality-' in r['_file']][0]
lines += [f'初回39リクエストのworking setピーク {f(maximum(initial["tests"], "peak_server_working_set_mib"))}MiB → cache1024MiB/checkpoints2の最終試験 **{f(maximum(tests, "peak_server_working_set_mib"))}MiB**。',
          '初回データを削除せず保持。これはOOM回避の自動縮小ではなく、常駐時のキャッシュ予算を明示した設定変更です。',
          '既存Python3.10はvenv launcherが不足していたため、専用venvはCodex同梱Python3.12.14から作成。既存Pythonは未変更。',
          '起動検証時はruntime既定ログにoffload情報がなく厳格チェックで停止したため、最終設定はverbosity4を明示。',
          '停止時刻比較はPowerShell7のJSON DateTime変換に対応するためUTC ticks比較へ修正。',
          'ComfyUI/Driver/CUDAシステム/PATH/Godot/VS Code/既存Pythonは変更なし。既存モデルの変更、追加モデルの取得なし。', '',
          '## 用途ごとの適否', '',
          '| 用途 | 判定 | 実測根拠・条件 |', '|---|---|---|',
          '| A. Tower Manager | 条件付きで適する | JSON各10/10成功、短い会話の低遅延。口調の不自然さ・状況の捏造があり、ゲーム状態付与と出力検証が必要。Godot未組み込み。 |',
          '| B. Coding Agent | 小規模補助に適する／自律開発は未判定 | Python5例成功、GDScript生成、tool往復1例成功。複数ファイル編集・長期計画・thinkingモード・実Godotコンパイルは未検証。 |',
          '| C. ComfyUI / Vision評価 | テキスト補助は可能／Visionは判定保留 | text API動作。mmproj未配置のため画像、LoRA、FaceSwap dataset評価は未実施。ComfyUIとのVRAM競合も未測定。 |',
          '| D. 常駐Local AI Server | 単一ユーザーのPoC基盤として適する | loopback API・再起動・GPU offload・8K〜64K動作・cache上限を検証。長期soak、認証付き多ユーザー運用、同時負荷は別途必要。 |', '',
          '## Visionと生データ', '',
          'Vision未実施。maru配置待ち: `Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf`（629,246,976 bytes）。手順はREADME。', '',
          f'- 最終品質: [{quality["_file"]}](results/{quality["_file"]}) / [CSV](results/{Path(quality["_file"]).with_suffix(".csv")})。',
          '- 各JSONには完全なrequest/response/usage/timings/SSEとRAM/VRAMサンプルを保存。CSVは主要計測値。',
          '- `results/context-summary.csv`: 最終context比較。`results/tuning-*.json`: エンジン比較。',
          '- `results/server-state.json`: 現在の8K起動情報。`logs/*-startup.json`: 過去の起動時間とcommand。',
          '- `sources/`: 取得した公式資料とruntime release manifest。', '']
(project / 'REPORT.md').write_text('\n'.join(lines), encoding='utf-8')
with (results / 'context-summary.csv').open('w', encoding='utf-8-sig', newline='') as stream:
    writer = csv.DictWriter(stream, list(context_csv[0]))
    writer.writeheader()
    writer.writerows(context_csv)
tower = group('tower_schema_')[0]['request'].copy()
tower['stream'] = False
tower.pop('stream_options', None)
(project / 'config/tower-request.json').write_text(json.dumps(tower, ensure_ascii=False, indent=2), encoding='utf-8')
(project / 'config/tower-schema.json').write_text(json.dumps(schema(True), ensure_ascii=False, indent=2), encoding='utf-8')
print(project / 'REPORT.md')
