from pathlib import Path
import json
P=Path(__file__).resolve().parents[1]
r=json.loads((P/'results/v13-live-tests.json').read_text(encoding='utf-8'))
section=f'''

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

正式DBは `C:\\Users\\maruk\\Models\\Bonsai-demo\\data\\maru_workbench.db` のまま。
`PRAGMA user_version=2`。promptsへ `model_type TEXT`、`analysis TEXT`、`metadata TEXT(JSON object)`、`assets TEXT(JSON array)` を追加。
既存レコード・v1履歴を保持し、初回移行前に同じdataフォルダへ `maru_workbench.pre-v2-*.db` をSQLite backupで保存。
既存model値をModel Typeへ推測移行しない。旧JSON backup schema1をImport可能、新Exportはschema2。

Asset領域は `C:\\Users\\maruk\\Models\\Bonsai-demo\\data\\prompt_assets`。
元画像bytesをUUID名でコピーし、source_image / reference_imageを別roleで関連付け。最初は同じoriginalを参照し、一覧用thumbnailは別PNG。
Reference変更時はsource_imageを維持し、reference_imageだけを差し替える。WD14全scores JSONも独立コピー。SQLiteに画像binaryは格納しない。
first_frame / last_frame / reference_video / generated_videoのroleを許容。Video添付UIは今回の対象外。
JSON Exportは元画像・thumbnail・raw scores・履歴を含む。既存のasset合計12 MiB／JSON 20 MiB制限を維持。

Downloader保存先は既存設定 `C:\\Users\\maruk\\Documents\\Genelate_img\\etc` を維持（D:へ重複作成なし）。
Preview一時領域はproject/data/media_previews。次回Preview時に30分超のファイルを削除。1件250 MiB、180秒、cache合計1 GiB超で新規Previewを拒否。
Previewは再生前に対象ファイル全体を取得するため、大きい動画は待機時間がある。ブラウザ非対応codecは保存できても再生できない場合がある。
認証が必要な投稿・Instagramのアクセス制限は「取得できません」と表示。Cookie取込・認証回避は実装していない。

### 検証結果（実測とfixtureを分離）

| 完成条件 | 結果 |
|---|---|
| Test 1: 実Instagram画像投稿 → Preview / Download | **未検証：確認用の実投稿URL未提供** |
| Test 2: 実Instagram Video / Reel → Preview / Download / 再生 | **未検証：確認用の実投稿URL未提供** |
| Test 3: 実Instagram混在Carousel → Selected | **未検証：確認用の実投稿URL未提供** |
| Test 4: 画像Upload → WD14 → Krea2 → 手動編集 → Dialog → Save | 実ブラウザで成功。RTX 4090でVision + Prompt生成 {r['live_generation_seconds']:.2f}秒 |
| Test 5: Reference / Model Type / Tags / 編集後Prompt / Copy | 実ブラウザで成功。clipboard全文一致、保存画像SHA-256一致 |
| Test 6: Bonsai OFFでSearch / Edit / Copy / Save | 成功。v2保存と再起動後の永続化を確認 |
| Test 7: Bonsai OFFでDownloader | 合成fixtureでは画像・動画Preview、2/3件選択保存、3件全保存に成功。実Instagram接続は未検証 |

実際のStudio job: `{r['job_id']}`。Library sample: `QA v1.3 · Krea2 edited prompt` (`{r['record_id']}`)。
検証用の赤い正方形／青い円の画像を使用。WD14 CPU load {r['wd14_metrics']['load_seconds']:.2f}秒、inference {r['wd14_metrics']['inference_seconds']:.2f}秒。
モデル・encoder名の空欄も確認。生成内容の品質評価と保存機能の正当性は別問題。

分離した8766テストサーバーでCDN応答をmockし、既存FFmpegのCPUエンコーダで作った2秒・320×180 H.264 MP4（10,530 bytes）をブラウザで再生。
これは**実Instagram取得の成功を意味しない**。製品のダウンロード処理にFFmpegは使用しない。
Range 206（先頭・末尾・途中）/ 416、元bytes一致、Sidecar、選択保存、全保存、移行backup、旧履歴Import/Export、元Job画像削除後のLibrary画像保持、重複警告を自動テストで確認。
テストサーバーと一時ファイルは終了・削除済み。

最終CPU機能の検証前後: GPU全体 {r['before']['gpu']['used_mib']} → {r['after']['gpu']['used_mib']} MiB、Bonsai OFF / inference PIDなし。
この値は他アプリ・表示用VRAMを含むボード全体であり、Library専用VRAM値ではない。Web UIのみ127.0.0.1:8765で待機。

変更: `webui/app.py`, `webui/prompt_library.py`, `webui/media_downloader.py`, `webui/static/index.html`, `studio.js`, `utilities.js`, `utilities.css`, 新規`extensions.js`。
検証: `tests/test_v13.py`, `tests/serve_v13_fixture.py`, `tests/verify_v13_live.py`。
結果: `results/v13-unit-tests.json`, `results/v13-live-tests.json`。
再現: `.venv\\Scripts\\python.exe tests/test_v13.py`。fixture用MP4はtests/preview-fixture.mp4を同梱。
資料: [Instaloader Post API](https://instaloader.github.io/module/structures.html)。本機の4.15.3実装も確認済み。
'''
path=P/'REPORT.md';old=path.read_text(encoding='utf-8');marker='\n\n## v1.3.0 —';path.write_text(old.split(marker)[0]+section,encoding='utf-8')
