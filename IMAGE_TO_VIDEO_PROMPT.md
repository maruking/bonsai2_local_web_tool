# Image → Video Prompt — Phase A-2

`http://127.0.0.1:8765/` の **Image → Video Prompt [VRAM]** を開く。

1. PNG / JPG / JPEG / WEBPをドロップするか、保存済み画像、Character Referenceを選ぶ。共通Uploadの制限は8 MiB / 20MP。原本と正規化Previewを保持する。
2. Character、Target、Durationを選ぶ。Character Referenceから開いた画像は既存のCharacter ID / Reference IDを復元する。一般Uploadへの画像類似検索は行わない。
3. **Analyze [VRAM]** で観察結果を取得。SUBJECT、POSE、FACE / GAZE、CLOTHING、HAIR、ENVIRONMENT、LIGHTING、COMPOSITIONを確認・修正する。失敗時はそのまま手入力できる。
4. **Create / Reset Motion Plan** で低強度の提案を作る。Subject / Face / Clothing / Hair / Environment / Camera / Lightingを個別に編集する。No Changeが照明の初期値。Suggested effectは初期OFFで、ONにしたものだけPromptに含める。
5. Timelineを編集する。Duration変更後は **Scale Timeline to Duration** で文章を保持して時刻を比例変更する。区間の削除・最終区間の分割も可能。生成時に0秒から動画末尾までの連続性を検証する。
6. **Generate Prompt · CPU** で組み立てる。Target切替はMotion Planと編集済みPromptを保持し、Generateを押した時点で新Targetへ変換する。Compare Targetsは同じPlanを5形式で比較する。
7. Final Promptを手動編集して **Save to Prompt Library**。保存は常に画面上の最新テキストを送る。保存済みVIDEO PromptからPlanごと再読込できる。再保存は新Record、既存Record更新は **Open in Prompt Library → Save Prompt** を使う。

## Architecture

- `webui/video_prompt.py`: 観察JSONの検証、Vision、決定的Motion Planner、Timeline検証、PresetによるPrompt組立、Libraryへの橋渡し。解析結果とPlanは独立している。
- `webui/static/video-prompt.js` / `.css`: 独立UI。既存navigationに参加。
- `webui/static/source-upload.js`: Image → Prompt / Image → Video Prompt共通Upload transport。
- `workbench.upload` / `read_job` / `completion`: 原本・Preview・解析Job・推論を再利用。Video観察結果はJobの`video_analysis`に記録。
- `webui/prompt_assets.py`: Image / Video共通の原本・Preview・WD14資産コピーと保存。失敗時はその処理で作成したコピーを除去する。既存Image Studioのreference asset roleも正しいPreview IDを参照する。
- `character_manager.prompt_relation` / `reference_job`: 既存Character DBから現在のLOCKを読み、明示的Reference relationを共通Jobへ渡す。登録済み属性を解析で上書きしない。

## Preset structure

`config/video_prompt_presets/*.json`を読込む。ファイル名がTarget ID。モデル別条件分岐をPlannerへ追加せず、JSON追加で拡張できる。

必須: `schema_version: 1`, `label`, `template`。運用上は`negative_supported`, `notes`, `duration_note`, `duration_limits`, `sources`, `reviewed_at`, `verification`も設定する。

Templateの置換項目: `subject`, `pose`, `appearance`, `source_face`, `scene`, `composition`, `source_lighting`, `identity`, `action`, `face`, `clothing_motion`, `hair_motion`, `environment_motion`, `camera`, `lighting`, `duration`, `strength`, `timeline`, `preservation`。

- Generic I2V: 特定モデルの構文を使わない自然言語。
- LTX: [公式Prompting Guide](https://docs.ltx.io/open-source-model/usage-guides/prompting-guide)を参照。連続ショットを段落形式で記述。
- Seedance: [BytePlus公式ガイド](https://docs.byteplus.com/en/docs/ModelArk/1631633)の存在を確認したが本文取得不可。動作・カメラ・時間順の保守的な自然言語Preset。専用構文は未検証とUIに表示。
- MiniMax H3: [公式I2VAガイド](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)を参照。先頭画像指定と3つのフィールドを使用。音声は見える動作に付随する音、背景音楽なしの初期値で、最終Promptで編集できる。
- Wan: [公式Prompt Guide](https://www.alibabacloud.com/help/en/model-studio/text-to-video-prompt)と[2.1–2.6 API](https://www.alibabacloud.com/help/en/model-studio/legacy-image-to-video-api-reference)を参照。Negative欄を有効にする。2.2 I2Vの5秒固定をUIに注記。他バージョンの制限を一律には適用しない。

出典確認日: 2026-09-24。Presetは生成API設定ではなくPromptの変換規則。動画生成の成功やモデル全バージョンとの互換性を保証するものではない。

## Record schema and VRAM

既存Prompt Libraryの`type='Video'`（UIではVIDEO）を使用。新DBは作らない。`model` / `model_type`にTarget名、`prompt`に手動編集済み文章、対応Targetのみ`negative_prompt`を保存する。

`metadata`には`schema_version`, `target`, `duration`, `camera_motion`, `motion_strength`, `character_id`, `character_name`, `reference_id`, `locked_attributes`, `image_analysis`, `video_plan`, `preset_snapshot`, `job_id`, `source_sha256`, `original_filename`, `source_image`, `reference_image`, `start_frame`を保存。`fps`, `resolution`, `end_frame`, `reference_video`, `generation_model`, `workflow`, `seed`は将来拡張用。未入力はnullを許容。CreatedはLibraryの既存`created_at`。

原本とPreviewはLibrary側にもコピーされる。元JobがなくてもLibraryでPrompt編集可能。保存済みPlanから新Recordを作る場合、元JobがなければLibraryの管理済みAssetを再利用する。

**モデルをロードする処理はAnalyzeだけ。** `workbench.completion`から既存Managerのbusy/activity/Auto Unload機構を使う。Generate / Compare / Character参照 / 保存 / 再編集はBonsai OFFで動く。新しいVRAM管理処理はない。

## Known issues / scope

- Visionは推測を含むため観察欄を確認する。JSON不正時は生応答とManual Modeを表示する。語句に基づくPlannerは控えめな初期案で、動作の物理的整合性を保証しない。
- LOCK付きCharacterでは自由文Subjectの色などがLOCKと衝突しないよう、Character名を主体として使用し、LOCKカテゴリの外見観察を最終Promptから除外する。観察データ自体は保持する。ユーザーがMotion / Timeline / 最終Promptへ手入力した矛盾は意味解析しない。
- Reference取り込みも共通Uploadの8 MiB / 20MP制限を適用する。Character Manager側の上限より小さいため、大きなReferenceでは別途縮小した入力が必要。
- 尺・Negativeの対応範囲はPresetの対象バージョンに依存する。Seedance固有構文は未検証。日本語の手入力はそのまま保持し、自動翻訳はしない。
- Video generation、ComfyUI API、Optical Flow、動画QA、Upscale、Interpolation、Automatic Retryは対象外。

## Verification

`.venv/Scripts/python.exe tests/test_video_prompt.py`：6ケース。Visionの構造化応答と失敗、衣服・髪・背景の存在条件、Seedance 5秒 + Dolly In、H3 / Wan dialect、Suggested ON/OFF、Timeline不正値、LOCKの優先、編集済み保存、原本一致、OFFでの再編集、元Jobなしの再保存、JSON追加によるTarget拡張、Image Studio共通保存を検証。

既存`tests/test_character_manager.py`、`tests/test_v13.py`も通過。実Visionの結果と実UIの検証記録は`PHASE_A_REPORT.md`を参照。
