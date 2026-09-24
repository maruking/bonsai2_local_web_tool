# Architecture Migration — Stage 4

## 実装前バックアップ / checkpoint
- Workbench停止・Bonsai OFF後に取得。
- `C:/Users/maruk/Models/Bonsai-demo/backups/architecture-stage-4-20260924-144509`
- Git checkpoint `eb827b219ed155cf7c107419d2b6f60b37a78c7a`。作業branch `codex/architecture-stage-4`。
- projectソース・config・project data、shared-dataの原本をコピー。両DBはsqlite3 backup API。SHA256.jsonとdatabase-inspection.jsonあり。
- 事前FK違反0、両DB integrity_check=ok。
- Prompt 7 / Version 11 / Character 1 / Attributes 13 / References 2 / Methods 8 / Dataset 0 / Analyses 1 / Chat 28 / Messages 54。

## 本番適用前に確定したmigration内容
1. shared DB: Character 001は既存6テーブルの列型・PK・FKを検査しbaseline登録。既存indexはIF NOT EXISTSで確認。
2. shared DB: Prompt Library 001は既存2テーブルを同様にbaseline登録。002はmodel_type/analysis/metadata/assetsを検査し既存列をALTERせずbaseline登録。user_version=2を維持。
3. shared DB: assets 001はassets、asset_relations、assets_status indexを新設。既存Featureテーブルの行・ID・履歴は変更しない。
4. chat DB: Chat 001は既存2テーブルを検査しbaseline登録。Chatは別DBのまま。user_version=0は既存値として維持。
5. 各DBにschema_migrations(owner,revision,checksum,applied_at,app_version)を追加。全revisionをDBごとの単一transactionで適用。
6. Asset登録は別の明示的手順。既存shared assetsおよびjob/image inputsを現位置のroot ID + relative path + hashで登録。ファイルの移動・上書きは行わない。

詳細SQLとchecksumは、適用前の `results/stage4-migration-preflight.json` および実行時 `results/stage4-migration-*.json` に保存する。Runner自身も適用前に計画を保存しDBバックアップを取得する。ページ表示・起動からの自動migrationは廃止し、診断のみ行う。



## 完了結果と構造

**Stage 4成功。Stage 5以降には進んでいない。** Backend RuntimeとFrontend設計は維持した。

| 層 | 実装・責務 |
|---|---|
| DB | backend/services/database.py。FK ON、busy_timeout 20秒、Row、短いtransaction、backup、ledger照会。既存journal modeを強制変更しない |
| Repository | backend/repositories/prompt_library.py / character_manager.py / chat.py / assets.py。Feature ServiceからSQLを除去 |
| 公開Service | backend/public/prompts.py / characters.py / workbench.py。内部connection・absolute pathをDTOへ出さない |
| Migration | backend/services/migrations.py。feature-owned SQL自動発見、baseline検査、checksum、明示apply、失敗時transaction rollback |
| Asset | backend/services/assets.py。immutable作成、legacy register、resolve、copy、metadata、parent-child関係、intent journal、pending/ready/failed |
| Storage / Upload | root ID / traversal検査、用途別byte/pixel/format policy、filename、base64、decode、preview |
| Config | FeatureConfigのlegacy fallback + owner file優先。中央Feature列挙コードの追加不要 |

### Data ownership

| Owner | データ |
|---|---|
| Prompt Library | prompts / prompt_versions、Prompt/Negative/Tags/Model/Encoder/Reference、Character/Workflow/Video metadata・履歴 |
| Character | characters / character_attributes / character_references / character_methods / character_dataset_items / character_analyses。LOCK/VARIABLE、Source/Confidence、ORIGINAL/SYNTHETIC/SHEET |
| Chat | chats / messages。project/data/chats.sqlite3を維持 |
| Asset Service | assets / asset_relations。ID・root・relative path・hash・MIME・dimensions・時刻・技術的source/role/kind/status |
| Workbench / Image / Downloader | 既存Job JSON、画像処理設定、ダウンロードsidecar。永続Jobへの移行はStage 5 |

### 公開interface

- Prompt: save_prompt / get_prompt / search_prompts / create_version / get_versions、保存時のreference/source受渡し。
- Character: get_character_profile / get_reference / get_locked_attributes / resolve_character / list_characters。
- Asset: store_asset / get_asset / resolve_asset / copy_asset / get_metadata。read_bytesと不整合診断も提供。
- Workbench: Job DTO・preset・Job asset bytes・inference adapter。public contract内でownerの既存実装を呼ぶ。

Library→Workbench/PromptAssetsは業務協調、PromptAssets→Promptは公開Serviceで保存。Character/Videoは他Featureのconnection/Repositoryを直接利用しない。Libraryのconnect()は旧テスト等の互換入口として残すが他Featureからは使用しない。新Featureはこれを利用しない。

### transaction・pagination

Promptのcurrent version照合→record UPSERT→version INSERTはBEGIN IMMEDIATEで一貫。競合時は1件だけ成功し、失敗側は上書きしない。Character USER_DEFINED確認とAI候補適用も同一短期transactionに修正。Reference分類変更はmetadata更新のみとし、画像の無用なコピー/移動を廃止。Vision/画像decode/networkをDB transactionへ入れない。

Prompt Repositoryはlimit/offset/type、Characterはlimit/offset/name filter、Chatはlimit/offset、Assetはlimit/offset/status/rootを提供。現行Library UIの候補生成とPython複合filterは全件readの互換実装を残す（Stage 6最適化対象）。FTS等は未実装。

### Migration baseline

shared DB: character_manager/001、prompt_library/001と002を既存schema照合後に登録、assets/001を追加。Chat DB: chat/001を既存schema照合後に登録。shared user_version=2、Chat=0を維持。baseline検査は列名/型/PK/FK。歴史的v1のnullable制約差は互換として許容し、勝手なテーブル再構築を行わない。

schema_migrationsはowner/revision/checksum/applied_at/app_versionを保持。適用済SQLを書き換えるとchecksumエラー。既存CREATE/ALTERはfeature migrationsへ移動。startupはpending migration診断だけで、ページ表示もmigrationしない。新Featureのscopeはsharedが既定、Chatはmigrations/owner.jsonで別scopeを指定。

MigrationはDBごとに原子的で、2つのDBをまたぐ単一transactionではない。運用上は停止中に両DBをbackupし順にapplyする。失敗時は保存済計画/backupを使い停止状態で回復する。

### Assetの段階移行と失敗検出

初回104ファイル（shared assets 14 + Workbench/Image既存入力90）を移動・大量コピーせず登録。後続回帰試験が追加した11入力を含み115件。既存Prompt履歴からreference_image / wd14_scoresを識別してderivedを登録。Character業務provenanceは元テーブルに保持。DBのReference pathをAsset IDへ一斉置換していない。

新規Character Reference、Prompt Reference/Import/Jobコピー、Workbench Uploadと正規化、Image Tools Upload/Previewは共通Asset作成を利用。原本と派生は別ファイル/ID。既存legacy pathで配信するAPIは維持。

保存はintent journal→staging→メタデータ検証→pending ledger→exclusive finalize→hash照合→ready→Feature側のDB参照。失敗時はfailed/pendingまたはorphan-intentを残して判定可能にする。Feature保存が失敗してreadyファイルが残ったケースは、公開Serviceから得た現行/全version/referenceと照合してunreferencedとして報告する。自動削除・cleanupなし。単独Reference upload直後のunreferencedは保存待ちの場合もある。

`register_assets.py` は既存ファイル台帳登録（--apply時のみ）とread-only整合診断を提供。現時点で未完了・missing・changed・unreferencedは0件。共有DB側の旧staging journal位置も診断adapterで読む。根拠: results/stage4-asset-registration-plan.json / stage4-asset-audit.json。

### Config / Storage ownership

| 既存設定 | Owner / 新配置 / 互換 |
|---|---|
| utilities: library_* | prompt_library → config/features/prompt_library.json。元値完全コピー・旧値fallback |
| utilities: image limits/models | image_tools → config/features/image_tools.json。model名/path/上限を保持 |
| utilities: instagram_* | media_downloader → config/features/media_downloader.json。設定保存もowner fileへ。旧utilitiesは残す |
| settings.json | Core/RuntimeおよびChat context limits。既存配置維持 |
| presets.json | Chat preset。既存配置維持 |
| workbench.json / prompt_presets | Workbench owner。既存read adapterを維持 |
| video_prompt_presets | Video owner。既存配置維持 |
| config/storage/roots.json | Storage owner。shared_data/project_data/characters/prompt_assets/jobs/image_tools/media_previews/downloads/temp/backup |

Root配置は既存のshared/project相対配置を使う。ユーザー指定の外部download先はDownloader-owned値が有効な設定。R4/SF/GD等は今後のroot/provider追加余地だけを確保し、Model Registryは実装していない。

## 検証

| 検証 | 結果 |
|---|---|
| test_data_services.py | 17件 PASS: DB policy、rollback、同時Prompt version、Character公開契約、別Chat、Asset不変性/失敗3種、Migration失敗/復旧、FK停止、checksum、init無書込、未知schema停止、Config、拡張fixture、依存境界 |
| test_architecture_migration.py | 11件 PASS（既存Registry/transport/Chat） |
| test_video_prompt.py | 6件 PASS（Vision mock、LOCK優先、Video metadata、Library保存） |
| test_character_manager.py | PASS（provenance、Coverage、LOCK、USER_DEFINED保護、Reference byte保存） |
| test_v13.py | PASS（明示v1→v2移行/backup/export/import、Studio、mock CDN、動画Range） |
| test_utilities.py | PASS（実HTTP CPU image resize/crop/PNG/JPEG/WEBP/AVIF/batch20、Library隔離DB、URL validation） |
| test_workbench.py | PASS（実WD14/CPU、Bonsai Vision/Krea2/FLUX、text解析、Auto Load/reload/VRAM release） |
| frontend Python / Node | 4件 / 6件 PASS。Frontend変更なし |
| test_idle_unload.py | 単独実行PASS。外部推論でidle更新→ACTIVE維持→自動OFF、6519 MiB解放。15分設定復元 |
| test_alias_proxy.py | PASS、Alias GET/POST・Host/Origin保護・Bonsai OFF |
| 実ブラウザ | bonsai_local.netで7 Feature mount/metadata確認。Library7件、Character2 Referenceとpink hair/eyes LOCK、Chat履歴、Studio/WD14、Video presets/Character、Image Tools、Downloader保存先。今回のJS console error 0 |

初回idle testはtest_workbenchの明示Stopと並行してしまい接続拒否となったため、検証結果から除外。設定はfinallyで復元後、単独再実行で成功した。製品Runtimeコードは変更していない。Downloaderはmock/CDN byte/RangeとUI設定までを検証し、実Instagramからの取得成功は今回主張しない。

### 元データ比較

results/stage4-original-data-verification.json。既存11テーブル（sqlite_sequence含む）の全行をbackupと比較して完全一致。Prompt 7 / Versions 11 / Character 1 / Attributes 13 / References 2 / Methods 8 / Dataset 0 / Analyses 1 / Chat 28 / Messages 54。既存データファイル468件hash一致、消失/変更0。確認コマンドは scripts/verify_stage4_data.py --backup <開始時backup>。

新規の画像/Jobは回帰試験用fixture由来。ユーザー既存Prompt/Character/Chatへの新規保存・上書きは行っていない。依存package・requirements変更・installは0。

## 残課題とStage 5 readiness

| Owner | 残るadapter / 理由 | Removal Stage |
|---|---|---|
| 各Feature | public serviceがowner自身のwebui/*.pyを呼ぶ。全面書き直しを避けた段階移行 | 機能別の将来整理（Stage 5 Job関連から） |
| Workbench / Image Tools | in-memory Job管理、Job JSON、Image処理後の出力・zipは既存file手順。共通Assetは入力/preview中心 | Stage 5でJob完了・失敗とAsset確定を接続 |
| Downloader | streaming download/sidecar/previewは既存安全なpart→final方式。台帳へ全downloadを一斉登録しない | Stage 5のJob化時にstreaming Asset adapter |
| Library | UI互換の全件候補集計/Python filter。Repositoryにはbounded interfaceあり | Stage 6 search/pagination UI |
| Core / Workbench / Video | 既存settings/presets配置のread adapter | 各Feature変更時に段階移行、Runtime設定はStage 5 |
| Chat | 別DB。統合は今回禁止のため維持 | Stage 6 |

Feature A→Feature B Repository/SQL直接依存は0。新規機能fixtureでtable/Asset/config追加時の中央DB/app修正0を確認。Stage 5開始前の必須修正なし。Stage 5実装時には、Job失敗とready/unreferenced資産の扱い・streaming確定契約を設計に含める。永続queue/lease/GPU scheduler/FTS/Model Registryは今回実装していない。

## Backup / rollback

1. Workbenchを停止してBonsai OFFを確認。
2. 現在のStage 4 DB・config・assetsも別backupへ保存する（Stage 4以後の新規データを失わないため）。
3. Stage 3 checkpoint eb827b2のソースへ切替えるか、開始時backup/projectからソース・configを復元する。Stage 4 commitはbranchに保持する。
4. shared-data/maru_workbench.dbとproject/data/chats.sqlite3を対応する元配置へ復元する。接続がない状態で、そのDBに属するWAL/SHMを含め整合した復元を行う。実行中DBへコピーしない。
5. 原本Assetは変更していないため通常は復元不要。必要時のみbackupの対応pathから復元。Stage 4新規Assetを自動削除しない。
6. 起動後に元テーブル件数・hash・APIを確認する。移行失敗fixtureではschema/ledger rollbackと再applyを確認済み。

今回の作業はここで停止。Stage 5開始には別のユーザー指示を待つ。
