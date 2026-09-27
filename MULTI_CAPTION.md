# Multi Caption — Phase B-1

Phase B-11のPrompt Dialect Converterは、保存済みRunの**normalized intermediate**を公開読取契約でCommon Intentへ移します。raw engine outputを直接変換せず、既存の5形式・Negative/Avoid判定を共通Registryが再利用します。Multi Captionの既存保存・編集フローは変更しません。詳細は[PROMPT_DIALECTS.md](PROMPT_DIALECTS.md)。

実装日: 2026-09-25。02 IMAGE / VIDEO → Multi Caption。

## 使い方

1. PNG / JPEG / WebPをドロップまたは選択する。既存Assetもページ切替で選べる。上限8 MiB / 20 MP。
2. AVAILABLEなEngineを選択し、Run Selected Engines、またはRun All Availableを押す。
3. Engine別のraw結果・状態と、統合した用途別Promptを比較する。WD14の画面は上位100スコア、Full raw JSONに全スコアを保存する。
4. Pony / SDXL / FLUX / Krea2 / Generic、Negative / Avoid、Recommendedを編集する。Notes、Tags、任意のCharacter ID / Workflow IDも入力可能。
5. Save Sessionで編集内容を永続化。Save to Prompt Libraryで選択variant、Save All Variantsで5variantを新規保存する。保存時には画面の最新編集値が先にSessionへ保存される。
6. History、またはGlobal Searchのmulti_caption Providerから再表示する。保存済みPromptへのボタンでPrompt Libraryへ移動できる。

Rebuild outputs from rawは推論を再実行せず、編集済み出力をrawから再作成して置き換える明示操作。通常の保存・再表示では再生成しない。画面移動時のDraftと、DBに保存したSessionは別である。確実に残したい編集にはSave Sessionを使う。

## EngineとRuntime

| Engine | 現在の状態 / 実装 |
|---|---|
| WD14 | AVAILABLE。既存ONNXとタグCSV、既存wd14_worker.pyをCPU実行。general / character閾値を指定可能 |
| JoyCaption | NOT_CONFIGURED。設定済みローカルadapterを確認できず、追加導入なし |
| Florence-2 | NOT_CONFIGURED。設定済みローカルadapterを確認できず、追加導入なし |
| Bonsai Vision | 既存Vision projectorと公開Workbench Serviceを利用。Bonsai OFF時はUNAVAILABLE。先にRuntimeから起動する |

1画像を1永続Jobとして順次処理。WD14単独はCPU lane、Visionを含むJobは共通GPU lane / Bonsai Leaseを使う。ページ自体には一律VRAM表示を付けない。独自worker/threadや自動モデルdownloadは追加しない。ComfyUI等の既存GPU保護を尊重する。Engine単位のERRORは他Engineの成功結果を消さない。Cancel / Interruptでは完了済み結果を保持する。全Engine失敗でもJob処理自体は完了し得るため、SessionのERROR / PARTIALも確認する。

## 3層のデータと統合ルール

- Raw: Engine出力を無変更のJSONとしてEngine結果行と個別Assetへ保存。WD14は全スコア、Visionは応答本文と解析結果を保持。
- Normalized: subjects / people_count / gender_presentation / pose / expression / hair / clothing / accessories / scene / background / environment / camera / composition / lighting / style / mood / quality_notes / sensitive_elements。出典、Engine状態、人数の不一致も記録。
- Final: 用途別の編集可能なPrompt。Rawとは分離して保存する。

タグはWD14の閾値通過タグを優先し重複排除。構造化観察はBonsai Visionを優先、髪・服・表情・姿勢などの既知タグを空欄の補助に使う。人数差は警告し、推測で無理に一致させない。自然文captionは将来JoyCaption、次にFlorence-2の順で利用可能な出力を優先し、現在は構造化観察またはタグから決定的に文章化する。未観察の品質語や属性を追加しない。

Ponyはタグ列、SDXLは説明文、FLUX / Krea2は自然文preset。FLUXとKrea2の初期生成文は共通で、モデル固有の公式構文・最適化を保証するものではない。GenericとRecommendedも提供する。Negative / Avoidは人数・手・文字など観察された要素から予防候補を作り、画像の欠陥を断定しない。情報がなければ空欄。Vision応答がJSONでない場合はrawを残しnormalization_errorを表示する。

## 保存と拡張境界

`features/multi_caption/`内のRouter → Service → Repository。Engine adapter、Normalization、frontend ES Modulesを分離。manifestによるNavigationとSearch Provider登録で、中央app.py / Shell / SearchへFeature固有分岐を追加していない。

POST `/api/multi_caption` のactionはengines / upload / source / assets / get / search / save / remerge / prompts。実行・取消は既存Job API。GET `/api/multi_caption/asset/<id>`でAssetを参照。共有AssetServiceにページ付きlist_assetsを追加した。

追加migrationは`multi_caption_runs` / `multi_caption_engine_results`のみ。元画像、解析用preview、raw JSONに別Asset IDを付与し原本を書き換えない。Session編集はversionによる競合検出。画像の格納拡張子が.binの旧AssetでもMIMEに応じてLibraryへ保存する。

Prompt Libraryの公開Serviceで参照画像・原本copy・Promptを保存する。既存互換のtypeはImage、metadata.typeはIMAGE_PROMPT。metadataにはSession ID、構造化snapshot、Engine状態とraw Asset ID、Character / Workflow IDを保持する。raw全スコアは巨大になるためPrompt metadataへ埋め込まない。外部へのPrompt exportだけで元raw Assetも移送されるとは限らない。複数variant保存は個別保存であり一括transactionではない。

Character / Workflow IDは任意の手動関連。IDの実在検証やCharacter正本への自動反映、Workflow実行は行わない。将来の連携用境界でありPhase B-2自体は未実装。検索はfilename / notes / tags / 出力 / rawを対象とし、一覧は件数制限してraw大容量本文やローカル絶対パスを返さない。

## 検証結果・限界

自動テスト69件: Multi Caption 5、Frontend Architecture 4、Data Services 17、Node Frontend/Job Client 7、Jobs/Runtime 19、Stage 6 Search 12、Workflow 5。部分失敗、取消、raw保全、最新編集・画像付きLibrary保存、競合、OFF時Engine状態、非人物画像の不要Negative抑制、旧.bin画像互換を含む。

実環境では合成画像tests/vision-fixture.pngでWD14が2.6秒で成功。Session `ad854d31bbb8481297e198229d5d1585`、Prompt `83e2658375544b5888a6407d223c7d86`をQA用として保持。画面移動時のDraft復元、Save Session後reload、編集済みFLUXのLibrary表示と参照画像、Global SearchからSession遷移を確認。

Bonsai Visionの実画像試験は未実施。ComfyUI等の外部GPU使用を検出し、停止も保護解除も行っていない。複数Engineの実モデル比較品質は未評価で、隔離fixtureで経路・部分失敗を検証した。JoyCaption / Florence-2は未設定扱いであり、PC全体を探索して不在と断定したものではない。追加package / modelなし。

開始前37テーブル比較で既存Prompt / Character / Chat / Workflow / Model / Asset / Jobの全行を保持。RAG側には別のrefreshがあり、既存source2行のupdated_at、索引状態・FTS内部行が更新、新規source1件とchunk37件が追加されていた。既存chunk内容は保持。DB integrity=ok、FK違反0。比較結果はresults/phase-b-1-data-verification.json。全モデルhash、drive走査、既存BATの再実行はしていない。A-4のBAT結果の全診断取込は本Phaseの検証に含めない。

## Backup / rollback

開始前commit: `2f2178a`。
Backup: `C:\Users\maruk\Models\Bonsai-demo\backups\phase-b-1-20260925-194604`。
DB snapshot、config、Architecture / Reportと開発ルールを保存済み。

通常の機能無効化はconfig/features.jsonのmulti_captionを無効にしてWorkbenchを再起動する。完全rollback時はWorkbenchを停止し、現在のDB・configと新規成果物を別途backupしてから、対象コードを開始前版へ戻す。追加tableを残す方針なら既存データを失わない。開始前DBを復元すると開始後のPrompt / Sessionだけでなく別途追加されたRAG索引も失うため、安易に上書きしない。必要な新規データを退避したうえでDBと対応configを復元する。自動削除処理は追加していない。
