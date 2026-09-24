# MARU Local AI Workbench — Utility Tabs v1.3

## Prompt Studioから保存

1. 画像をUploadし、WD14 / Vision / Image → Promptを実行します。
2. 03のPrompt欄は直接編集できます。現在のTargetを確認し、Save to Prompt Libraryを押します。
3. DialogのTitle・Model Type・Tags・Prompt等を確認してSaveします。checkpoint名やencoderが不明なら空欄で保存できます。
4. Saved to Prompt Libraryの表示後、Open in Prompt Libraryで詳細を開きます。

保存だけならBonsai OFFで動きます。同じPromptと画像がある場合はPossible duplicateを表示し、チェックを入れると複製できます。
元画像・全WD14 scoresはLibrary管理フォルダへコピーされます。Source Imageを残したままReference Imageを後から変更できます。
詳細のWD14 / Source / Assetsを開くと、画像サイズ・元ファイル名・タグ・管理Assetへのリンクを確認できます。

## Instagram動画・混在Carousel

URL解析後、各MediaのPreviewを押すと画像／動画を表示します。動画には再生・停止・シーク・音量の標準コントロールがあります。
取得に時間がかかる場合があります（再生前にファイル全体をキャッシュ）。Autoplayはしません。
チェックしたMediaをDownload Selected、すべてをDownload Allで保存。Source URL等は同名の.jsonへ保存します。
MP4を含む配信containerをそのまま保存し、変換は行いません。未知の寸法・時間・サイズは不明と表示します。
公開投稿のみ対応し、認証要求・アクセス制限の回避は行いません。実投稿URLでの取得成功は今回未検証です。

URL: http://127.0.0.1:8765/ 。従来の `start_bonsai2_webui.bat` で起動します。
Chat / Prompt Studio / Image Tools / Prompt Libraryを独立タブとして利用できます。
既存Bonsai、Vision、WD14、15分Auto Unload、手動VRAM解放は維持しています。

## Image Tools

画像をDropし、処理と設定を選び、「全画像を処理」を押してください。
1回20枚まで順次処理し、個別ファイルまたはZIPを保存できます。
入力の元解像度・透明度を保持し、Vision用1536px画像への縮小処理は流用していません。

| 処理 | 実装 | GPU |
|---|---|---|
| Resize | Pillow Lanczos、Width/Height、比率Lock、解像度Preset | CPU |
| Crop | Preview上でドラッグ、Free/1:1/4:3/3:2/16:9/9:16 | CPU |
| Format Converter | PNG/JPEG/WEBP/AVIF、Quality、JPEG背景色 | CPU |
| Upscale 2x/4x | Real-ESRGAN x4plus、ncnn Vulkan portable | **[VRAM]** |
| Background Remove | U2Netp ONNX、透明PNGとAlpha Mask | CPU |
| Background Remove・任意 | BiRefNet General ONNX（未配置・未実測） | CPU |

Aspect Ratio LockはWidthを基準にHeightを算出。解像度Preset選択時はLockを解除して指定サイズにします。
Cropの選択範囲は割合で各入力へ適用します。異なる縦横比を混ぜたBatchでは出力の縦横比も変わります。
Upscaleはx4モデルの出力を2x指定時にLanczosで縮小します。ネイティブ2xモデルでの処理ではありません。
両AI処理とも画像ごとの独立プロセスで実行し、終了後にモデルを解放します。
Background Removeは元画像の透明度をAlpha Maskへ乗算して保存します。

### モデル・runtime

Real-ESRGANは[作者公式のportable package](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0)を採用。
ZIP 45,474,481 bytes、展開先 `C:\Users\maruk\Models\Bonsai-demo\runtimes\realesrgan\`。
システムCUDA/PyTorchのインストールは不要で、本機RTX4090のVulkan GPU 0使用をworkerログで確認しました。
ZIP SHA256: `abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d`。

背景削除は人物に限定しない[U2Netp](https://github.com/xuebinqin/U-2-Net)を軽量baselineに選択。
[rembg公式配布ONNX](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx)は4,574,861 bytes。
配置 `C:\Users\maruk\Models\Bonsai-demo\image-models\u2netp.onnx`。
MD5 `8e83ca70e441ab06c318d82300c84806` をrembgの公開値と照合。
SHA256 `309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8`。
[rembg公式前処理](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/u2netp.py)と同じ320px、RGB最大値正規化、ImageNet mean/std、出力min/max正規化を実装。
ONNX Runtime CPUExecutionProviderのみを明示し、自動ダウンロード処理を持たせていません。
軽量版のため髪・毛・半透明物・複雑な背景の品質は別途評価してください。花瓶fixtureでは影も前景に含まれました。

[BiRefNet](https://github.com/ZhengPeng7/BiRefNet)も調査し、1024pxの専用adapterを用意しました。
任意で高品質候補を追加する場合、[BiRefNet-general-epoch_244.onnx](https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx)
（972,666,916 bytes）を次の名前で配置してください:

`C:\Users\maruk\Models\Bonsai-demo\image-models\birefnet-general.onnx`

この大容量モデルは取得していません。現在のU2Netp背景削除には不要です。
BiRefNetとの精度比較・速度比較は未実施。RMBGは今回導入していません。

### VRAMと制限

実際にGPUを使う操作だけに `[VRAM]` と `Uses GPU VRAM` Tooltipを表示します。
Chat、Vision/File Analysis、自然文Image-to-Prompt、画像なしPrompt変換、Upscaleが対象です。
WD14と背景削除は現在CPU実装なのでBadgeなし。SDXL/Ponyのタグ整形にもBadgeを付けません。
4形式比較はVisionを含むためBadgeあり。

Upscale前に空きVRAMを確認。既定4096MiB未満なら開始を拒否し、明示的なメッセージを表示します。
この数値は運用上の安全余裕で、モデル必要量の実測値ではありません。
Bonsaiを勝手に停止しません。必要なら右上のStop / VRAM解放をユーザーが操作できます。
他アプリが同時にGPUへロードする場合のOOMまで防ぐものではありません。
Upscalerはtile=128、GPU 0、1:1:1スレッドで開始し、OOM後の自動設定引き下げはしません。
Workerログとnvidia-smi/RAM samplesを各Jobに保存します。

設定: `config/utilities.json`。モデルregistry・保存先・制限を変更可能です。
入力24MiB/40MP、出力64MP/最大16384px、Batch20、保存容量の受付目安10GiB。
Upscaleでは内部x4画像も64MP制限に含まれます。元入力・中間画像・出力は
`projects/bonsai2-poc/data/image_tools/<Job ID>/` に保存。自動削除はしません。
中断されたJobはUI再起動時にinterruptedと記録します。

## Prompt Library

Title、Image/Video、自由入力Model、複数Text Encoder、Prompt、Negative、Memo、Tags、Favorite、作成/更新日時を保存。
Model/Encoderは設定と既存Recordから候補を提示します。固定モデル一覧に限定しません。
一覧はFavorite優先。全文検索はTitle/Model/Encoder/Prompt/Negative/Tags/Memoを含み、
Type/Model/Tag/Encoderを追加でFilterできます。

Copy Prompt / Copy Negative / Copy Both、Duplicate、過去versionの閲覧に対応。
同じRecordを別画面で更新した場合は古いversionからの上書きを拒否します。
Reference Imageは最大8MiB/20MP、表示用を最大1024pxにしてファイル保存。Save Promptで関連付け確定。
初期実装では動画ファイルのPreview添付は未対応です。

- DB: `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`
- Reference: `C:\Users\maruk\Models\Bonsai-demo\data\prompt_assets\`
- 従来のChat履歴DBは別のまま保持。

Export All / Selected JSONは履歴・Referenceも含む自己完結backup。
一覧チェックボックスがSelectedの対象です。Importは新しいIDを発行し、既存Recordを上書きしません。
Import20MiB/1000Record、画像を含む大きなExportは分割選択してください。
DBのライブコピーよりJSON Exportを推奨。SQLite本体を退避する場合はWeb UI停止後に行ってください。
Reference解除は関連付けだけを外します。画像ファイルを勝手に削除しません。

## Media Downloader

[Instaloader](https://instaloader.github.io/as-module.html) 4.15.3を専用venvに導入。
URL解析→取得可能なImage/Videoの一覧→チェック→Saveの順で利用します。
公開single/carousel/reelのAPI adapterを他機能から分離しています。
外部通信はこの機能のURL解析・保存時だけ。画像解析/Prompt/Libraryは外部AIへ送信しません。

初期版はログインなしの公開投稿のみ。Password、session cookie、ブラウザCookie取込、アクセス制御回避はありません。
Instagramから認証要求・制限・仕様変更エラーが返る場合は「取得できません」と表示します。
URL解析は最大35秒、mediaは1件250MiBまで。配信先はHTTPS Instagram/Meta CDNに限定。
実投稿URLが未指定のため、Instagram上のsingle/carousel/reelの取得成功は未検証です。

保存先はUIからローカル絶対パスへ変更可能。既定:
`C:\Users\maruk\Models\Bonsai-demo\downloads\instagram\`
username + post ID + UTC timestamp + media index + random IDで重複を防止。
失敗した途中ファイルは除去し、先に保存できたファイルは保持して結果に表示します。

## 検証

`tests/test_utilities.py`: CPU画像変換・透過保持・20枚ZIP・Library検索/履歴/Reference/JSON往復・URL拒否。
Libraryの詳細試験は一時SQLiteを使用。UIには動作確認用「Sample · 青い城」だけを残しています。
`tests/test_image_ai.py`: 実U2Netp非人物画像、実Real-ESRGAN 2x/4x、GPU worker終了、Bonsai同時ロード時のPID保持。
結果は `results/utility-tests.json` と `results/image-ai-tests.json`。計測表はREPORT.md参照。
