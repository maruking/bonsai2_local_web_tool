# Prompt Dialect Converter — Phase B-11

**02 IMAGE / VIDEO → Prompt Dialect Converter** は保存済み情報と手入力から共通Intentを作り、CPUだけで画像・動画別のPromptを比較します。Bonsai OFFでも使えます。画像/動画の生成は実行しません。

## 操作

1. Sourceを選ぶ。TEXTは文章をそのまま保持し、意味解析しません。STRUCTUREDはCommon Intent JSON。PROMPT_LIBRARY / CHARACTER / MULTI_CAPTIONは保存済みID。VIDEO_PLANは保存済みVideo Prompt ID、またはPhase A-2形式のPlan JSONです。
2. Media Typeを選ぶ。保存済みSourceでは記録の種類が優先されます。必要なら保存済みClothing、Color Recipe、Composition、Generation QA、Quality Gate、Model location、WorkflowのIDを入力します。これらは既存の公開Serviceから読み、解析し直しません。
3. **Load Intent**後、Source付きJSONを確認・編集します。ユーザー指定を加える場合は`blocks`へ`kind`、`value`、`source: "USER"`、既存LOCKと同じ`key`を指定します。例: `{"kind":"HAIR","value":"black hair","source":"USER","key":"hair_color"}`。
4. Mediaに合うDialectを選び **Compare Dialects**。LOCK競合は出力を停止します。**Keep LOCK / Use explicit override / Remove conflicting block**を選び、再比較します。OverrideはこのPromptだけに作用し、Character Profileは変えません。
5. 各Prompt・Negative・Avoidを編集し、個別CopyまたはCopy All。**Save Conversion**は履歴のみ、**Save Prompt + Conversion**はPrompt Libraryにも新規recordを作ります。保存対象は編集後の最終文面です。既存Promptを上書きしません。

## Common Intent / Source

`maru.prompt.intent` v1 は `media_type`、`blocks`、`timeline`、`relations`、`source_type`を保持します。Blockには `kind`、`value`、`source`、`key`、`locked`、任意の`relation`があります。SUBJECT / IDENTITY / FACE / HAIR / BODY / CLOTHING / ACCESSORIES / ACTION / POSE / EXPRESSION / SCENE / ENVIRONMENT / CAMERA / COMPOSITION / LIGHTING / STYLE / QUALITY / NEGATIVE / AVOID / MOTION / AUDIOを扱います。便利なトップレベル項目からもBlockを作れます。

由来はUSER、CHARACTER_LOCK、CHARACTER_VARIABLE、CHARACTER_STATE、MULTI_CAPTION、CLOTHING、COLOR_RECIPE、GENERATION_QA、QUALITY_GATE、VIDEO_MOTION_PLAN、PROMPT_LIBRARY、COMPOSITION等。元Intentに全Blockを保存します。重複した同一Blockは出力時だけ1件にします。LOCKとの競合は解決選択まで変換せず、元Profileを書き換えません。VARIABLEはUser Blockで上書きできます。

## Dialect Registry

IMAGE: PONY（短いcomma tags、Negative）、SDXL（tagと簡潔な句、Negative）、FLUX（自然文、Avoid）、KREA2（自然文・編集指示、Avoid）、GENERIC（自然文）。画像5種の名前とNegative/Avoid種別は既存Multi Caption公開契約を参照します。GROK_IMAGINEは根拠となる既存Presetがないため`NOT_CONFIGURED`で変換しません。

VIDEO: MINIMAX_H3、WAN、LTX、SEEDANCE。Phase A-2の`config/video_prompt_presets/*.json`にある既存テンプレートとschema版を正本として利用します。VIDEOはmotion / camera / environment / timelineから構築し、画像タグ列をコピーしません。H3のみAudio intentを音響欄に加えられます。Wanだけ既存PresetのNegative対応を使用し、他はAvoidへ回します。Seedance専用構文は既存Presetでも未検証で、保守的な自然文です。IMAGEとVIDEOを混ぜた比較は拒否します。

Model Registryの既存cached location IDを選ぶとfamilyからPONY/FLUX/KREA2/SDXLを提案します。不明ならGENERICです。提案は選択を強制しません。Model scan・hashは行いません。保存ConversionにはDialect ID/version、Source Intent、relations、最終Prompt/Negative/Avoid、編集有無、notes、tagsを保存します。Prompt Libraryへ保存した場合も`metadata`に同じ版とIntentを残すため、B-10 Metadata Exportの既存Prompt metadata欄から取得できます。

## Limit / rollback

自由文の意味解析、AI polish、品質score、モデルごとの未検証特殊tokenはありません。Bonsai呼び出し0、GPU Lease 0。明示IDのないFeature関係は推定しません。Color RecipeがLOCKでBLOCKEDの場合は取り込みを拒否します。画面では保存済みrecord IDを指定する方式です。

開始前バックアップ: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-11-20260927`。通常rollbackはWorkbenchを停止してB-11コードcommitをrevertし、再起動します。追加された`prompt_dialect_conversions`とPrompt Libraryの新規recordは履歴として保持できます。共有DBを全面復元すると開始後の他Feature記録も失うため、停止・現状退避後に限ります。
