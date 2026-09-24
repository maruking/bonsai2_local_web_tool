# MARU Local AI Workbench — Architecture

更新日: 2026-09-24。**Architecture Migration Stage 0〜3実装済み。Stage 4以降は未着手・レビュー後の承認待ち。**

## 技術構成

| 層 | 現在の構成 |
|---|---|
| Frontend | HTML / CSS / vanilla JavaScript、native ES Modules、Registry Navigation、hash router。React/Vue/TypeScript/build工程なし |
| Backend | Python、標準http.server、Modular Monolith、Feature RegistryとFeature Router |
| 永続化 | SQLite共有Workbench DB＋既存chats.sqlite3。今回schema変更・DB統合なし |
| 推論 | 既存llama.cpp/Bonsai。必要時Auto Load、既存Auto Unload |
| Runtime | 抽出した単一Manager。共通lease/永続Job QueueはStage 5の将来案 |
| 公開範囲 | 127.0.0.1のみ。bonsai_local.netはloopback port 80のAlias Bridge |

## 配置と責務

```text
webui/app.py                     既存launcher互換の5行の入口
webui/backend/bootstrap.py       組立てとserver起動/終了
webui/backend/core/              Config、Registry、Route契約、Core routes
webui/backend/transport/         HTTP policy / JSON / body上限 / Range / Alias
webui/backend/services/          Chat、既存Runtime、DB factory、静的ファイル
webui/backend/repositories/      Chat SQL（既存DB）
webui/backend/adapters/          Windows process / GPU / metrics
webui/backend/compatibility/     LegacyService / 依存注入 / benchmark Monitor
features/<id>/feature.json       Feature metadata
features/<id>/backend.py         Feature Router → 公開Service/legacy facade
config/features.json            enabled上書き。変更後は再起動
webui/*.py                      既存機能実装。Stage 4までは物理移動を強制しない
webui/static/index.html         Shellのみ。Feature固有DOMを含めない
frontend/shell/                 Navigation / Router / Loader / Lifecycle
frontend/shared/                API / Runtime / Draft / Clipboard等
frontend/styles/                tokens / base / layout / components
features/<id>/frontend/         entry.js / service.js / view.html / style.css
```

`app.py`にはFeature API、HTTP Handler、SQL、Chat生成、Runtime処理を置かない。新しいFeature追加時に中央のifを増やさない。

## Feature Registry / 新規機能の追加

起動時に管理コード配下 `features/*/feature.json` を発見・検証する。ID/page route/API prefix重複、manifest version、entry実在/配置、section、enabled、必須依存、循環を検査。該当Featureと必須依存するFeatureだけをinvalidにし、独立FeatureとCoreは維持する。重複時は先着順で採用せず、衝突する全Featureを無効化する。

1. 新規Feature directoryへJSON manifestとPython backend entryを置く。
2. backend entryの `routes(context)` は `Route` の列を返す。handlerはbody/paramsを検証しServiceを呼ぶ。SQLや直接のfilesystem操作をRouterに置かない。
3. Feature内のServiceは `.service` 等の相対importで利用可能。Registryはentryを専用packageとして読み込む。sys.path追加不要。
4. Backendは再起動で登録。Frontendは同じmetadataからNavigationを生成し、選択Featureのtemplate/CSSとES Moduleを読み込む。

既存Feature: chat / workbench（Vision・WD14含む）/ image_tools / prompt_library / character_manager / video_prompt / media_downloader。

`GET /api/features` は検証結果とmetadata、enabled/disabled/invalid、operationごとのruntime可用性を返す。`config/features.json` に例として `{"video_prompt": false}` を設定すると、そのFeatureのAPIは登録されず404になる。DB・Assetsは削除しない。Bonsai OFFはdisabledを意味しない。Analyzeのruntime_unavailableとCPU閲覧/編集のavailableを区別する。推論要求のAuto Loadは既存どおり。

Manifest fieldの一覧・契約・互換aliasは `ARCHITECTURE_MIGRATION_STAGE_0_2.md` を参照。`page_route` は `#` を付けたhash routeに対応する。例: `/video-prompt` → `#/video-prompt`。深いHTTP pathのfallbackは追加していない。

## Dependency / Compatibility

新規Feature → Core契約 / 注入Serviceのみ。bootstrap → 実装組立て。Transport → Route契約。Service → 自機能Repository / Runtime。Featureからappへの逆importは禁止。

`workbench.py` と `image_tools.py` はConfig/GPU/metrics/creationflags/Monitorを依存オブジェクトとして受け取る。`import app` とappのsys.modules別名登録は除去した。Runtime Managerはworkbench moduleをimportせず、projector設定をcallbackで受け取る。

既存Character→Library/Workbench、Video→Character/Library、Prompt Assets→Library等の内部結合は、今回移動しないlegacyとして明示的に残る。これらを新規Featureの実装例としてコピーしない。Owner/Reason/Removal Stageは移行報告のadapter表を参照。

## HTTPと保存の互換性

既存API URL・action payload・responseを維持。Transportでloopback client / Host / Originを検査する。Frontendへの静的配信はShellとenabled Featureのfrontendディレクトリに限定し、Python/configを公開しない。Body上限、CSP、nosniff、Range 206/416、shutdown token、既存Start/Stop scriptを維持する。

Aliasは `backend/transport/alias.py`、起動はbootstrapに移動。`http://bonsai_local.net/` と `http://127.0.0.1:8765/` を実確認。hostsはユーザーが設定済みで、今回変更していない。

Prompt/Characterは `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`、会話はprojectの `data/chats.sqlite3`。Character画像はshared data/characters、Prompt画像はshared data/prompt_assets。既存管理画像・元レコード・schemaを維持。Chatにはconnection factoryとRepositoryを導入したが、他FeatureのRepository分離・migration台帳はStage 4、Chat統合はStage 6。

## Phase A / A-2の業務機能

CharacterのProfile / Reference provenance / Coverage / LOCK / USER_DEFINED保護を維持。Vision提案の適用は既存の手動操作で、Coverageは登録slotの充足度であり画質・同一性スコアではない。

Image → Video Promptは画像観察→編集可能Motion Plan→JSON presetによる方言生成を維持。Analyzeのみ推論を使用し、Plan/比較/編集/保存はOFFでも動く。画像・観察結果・timeline・Character関係・preset snapshotは既存version付きLibraryへ保存する。

## 残りの段階

- Stage 4: 各Feature Repository、Shared Service、migration台帳、Asset境界。
- Stage 5: 共通Runtime lease/Job Queue/worker/telemetry。
- Stage 6: 検索provider、別承認のChat DB統合、互換adapter撤去。

Stage 3完了後も、これらには進んでいない。詳細: `architecture-plan.md`、Baseline: `MIGRATION_BASELINE.md`、今回の実装・試験・rollback: `ARCHITECTURE_MIGRATION_STAGE_0_2.md`。

## Stage 3 Frontend contract（2026-09-24）

詳細と試験結果は [ARCHITECTURE_MIGRATION_STAGE_3.md](ARCHITECTURE_MIGRATION_STAGE_3.md)。全7 Featureを移行済み。旧classic script、固定tab DOM、window.openMaruLibrary / maruStudio / maruUploadは除去。

- index.html: Shell、Navigation container、Feature root、共通Status、Notification/Dialog rootのみ。
- Feature公開API: `mount(context)`, `unmount()`, `canLeave()`, `saveDraft()`。新Featureはこの契約を守る。
- context: root、api、navigate(featureId, recordId)、notifications、runtime、drafts、featureMetadata、recordId、signal、scope。既存controllerはdefineFeatureで適合し、scopeのoperation/cleanup/delay/objectURLを使う。
- Featureはroot配下のみ操作。別FeatureへはNavigation serviceで移動。共通APIはJSON transport/abort/timeoutのみ。
- Draftはfeature ID＋record ID単位のメモリ。新規保存・会話作成・Studio uploadで実IDへ移管。ページreload後の復元は対象外。
- 共通statusはShellの再帰timer 1本、重複refreshを共有。Bonsai OFFでもCPU編集を許可。操作Badgeはoperation metadata、Image処理はbackend model.gpuを優先。
- disabledはNavigation非表示、直接hashはFeature Disabled。import失敗はFeature Failed to Loadで隔離。
- 静的配信はfrontend/およびenabled Featureのfrontend/内の.js/.css/.htmlのみ。Python・config・manifestを公開しない。

Frontend controllerには既存DOM生成ロジックを残し、機能を全面書き直していない。Backend legacy serviceの分割はStage 4以降であり、今回行っていない。
