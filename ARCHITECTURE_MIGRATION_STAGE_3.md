# MARU LOCAL AI WORKBENCH — Architecture Migration Stage 3

実施日: 2026-09-24 / 判定: **成功**。Stage 4以降は未着手、★maruのレビュー・次段階承認待ち。

## 実施範囲と保存

vanilla JavaScriptのnative ES ModulesでFrontend Shell、Registry Navigation、hash router、lazy loader、lifecycle、共通API/Runtime、memory Draftを実装。React/Vue/TypeScript/npm/bundler/新packageは導入していない。既存controllerをFeature単位で移し、既存の業務ロジックを全面書き直していない。

開始commit: `3ee4a21` / 作業branch: `codex/architecture-stage-3`。
実施前backup: `C:\Users\maruk\Models\Bonsai-demo\backups\architecture-stage-3-20260924-135229`。project、shared data、SQLite backup APIによるDB、SHA256一覧を保存。元画像と既存レコードを維持。

Backend変更は静的module/template/CSS配信の許可境界と、Library設定候補のread-only metadata adapterに限定。既存API payload/response、Chat service、Runtime、SQL schemaは維持。hosts、alias port 80、loopback 8765、推論8080を変更していない。

## 構成とindexの責務

```text
webui/static/index.html          Application Shellのみ
frontend/shell/
  app.js                        組立て・状態表示・直列化した画面切替
  navigation.js                 Registry metadataからNavigation生成
  router.js                     hash解析・hashchange・record query
  feature-loader.js             template/CSS取得・dynamic import・障害隔離
  lifecycle.js                  scope・mount/unmount・Draft適合
frontend/shared/
  api.js                        JSON / HTTP error / timeout / Abort
  runtime-status.js             共通status polling 1本・subscribe
  draft-store.js                feature+record単位のメモリ保存
  notifications.js              共通通知
  clipboard.js                  clipboardとHTTP alias向けfallback
  files.js                      FileReader / Base64 / upload入力共通化
  operation-state.js            operation metadataとruntime/readiness表示
frontend/styles/                tokens / base / layout / components
features/<id>/frontend/
  entry.js                      Featureのcontrollerとlifecycle hook
  service.js                    そのFeatureが呼ぶ既存APIの対応
  view.html                     静的Feature template
  style.css                     data-featureでscopeしたCSS
```

indexはNavigation container、Feature mount root、Global Status、Notification/Dialog root、共通meta/style、Shell moduleだけを持つ。Character/Video/Library等のpanel DOMを含めない。Featureを追加してindexへli/button/panelを追記する必要はない。

## ManifestとNavigation

`GET /api/features`のid/name/section/order/page_route/frontend.entry/template/style/vram/status/operationsを正本にする。FrontendへFeature名・一覧を再定義していない。sectionの5見出しだけを共通UI定義として保持する。

01 AI / 02 IMAGE・VIDEO / 03 LIBRARY / 04 COMFYUI / 05 SYSTEM。未登録sectionは見出しだけ。既存Featureはmanifest所属・順序で表示する。

- enabled: 通常表示。必要なFeatureだけimport・data fetchを開始。
- disabled: 通常Navigationから非表示。直接hashはFeature Disabled＋説明。
- invalid/unavailable Feature: Navigationを残して理由を表示し、ロードを試みない。
- Bonsai OFFはFeature Disabledとは異なる。閲覧・編集・CPU操作は使用可能。Bonsai操作は実行時Auto Load。backendのoperation可用性とmodel readinessを操作単位で扱う。
- Registryはserver起動時、Frontend metadataはpage起動時に読む。config/features.json変更後はserver再起動とブラウザreloadが必要。

Navigationの[VRAM]はmanifestのnone/conditional/requiredから生成。操作Buttonはoperation metadataを使い、Image処理は選択modelのbackend `gpu`値を優先。StudioのSDXL/Pony PromptはCPU、自然文PromptはVRAM。RuntimeがOFFでもAuto Load可能な操作を誤ってFeature全体から隠さない。

## Routingと障害隔離

`#/chat`, `#/studio`, `#/images`, `#/character`, `#/video-prompt`, `#/library`, `#/downloader`。レコードは `?record=<encoded-id>`。hashなのでHTTPのdeep path fallbackは不要。

`navigate(featureId, recordId)`で移動し、Feature Bの関数/DOMをFeature Aが呼ばない。Back/Forward、直接URL、reloadを維持。未知routeはFeature Not Found。import/template/mount失敗はFeature Failed to Loadとconsole logで隔離し、Navigation・他Featureを利用可能に保つ。

loaderは選択FeatureのCSS、trusted static template、entry moduleだけを読む。module本体にはmount前に開始するtimer/listener/data取得を置かない。ブラウザのmodule cacheは再利用し、Featureの可変状態はmountごとに作る。画面初期化中はrootをinertにし、完了後に操作可能にする。切替は直列化し、古いロードはAbortする。

## 正式Frontend Contract

```js
export async function mount(context) {}
export async function unmount() {}
export function canLeave() {}       // booleanまたはPromise<boolean>
export function saveDraft() {}
```

既存controllerでは `defineFeature(async context => hooks)` を用い、上の4関数をexportする。hooksはsnapshot / restore / afterRestore / canLeave / dispose / runtimeを任意に実装する。mount時のsaved state復元→フォーム復元→afterRestoreの順序を固定する。

| context | 契約 |
|---|---|
| root | DOM操作はこの配下。document.createElementは生成用に利用可 |
| api(path, body?, options?) | GET/POST JSON。Feature終了時Abort、timeout、HTTP errorを共通処理 |
| navigate(id, recordId?) | Registryで解決するFeature間移動 |
| notifications.show(text, error?) | 安全なtextContentによる共通通知 |
| runtime | state / refresh / subscribe。Feature独自のstatus polling禁止 |
| drafts | get/set/clear(featureId, recordId)。このpage内のメモリのみ |
| featureMetadata / recordId | manifestと表示対象レコード |
| signal / scope | listener/timer/URL/Abort/cleanup/operationの所有範囲 |
| operation(fn) | 保存/処理中をcanLeaveへ伝える |
| adoptRecord(id) | 新規永続化成功後にDraftキーとhashのrecordを実IDへ変更 |
| featureAvailable(id) | optional Feature連携を判断 |

`scope.on`はAbortSignal付きlistener、`timeout/delay`は解除可能timer、`objectURL/revokeURL`はURL所有、`cleanup`は個別解放、`operation`は処理中counter。unmountでDraft保存、Abort、timer停止、delay reject、Object URL revoke、runtime unsubscribe、video pause/src解除、dialog close、root配下の旧on* callback解除、CSS link/root削除を行う。

既存controllerのon*代入は同じFeature rootの新規DOM内だけに限定し、unmount時に解除する。他scriptが同じhandlerを上書きする構造は除去。共通runtimeは1本の再帰timerで、refresh中の追加呼び出しは同じPromiseを共有する。

## Draft・Unsaved Changes

キーはFeature ID＋Record ID（未保存はnew）。フォームID/動的data-draft-keyを使い、入力順番に依存しない。controller state、Timeline、元画像/Reference関係、選択tags、Library reference、Chat履歴をFeature hookで保持。File選択はFileのsnapshotとDataTransferで復元する。

切替時はKeep Draftを標準にし、編集内容を無断で捨てない。処理中はcanLeave=falseで通知し、accepted hashへ戻す。Studio保存dialogは閉じるまで移動を止める。将来Discard確認が必要なFeatureはasync canLeaveを実装できる。reload/ブラウザ再起動後の未保存復元は仕様上対象外。

新規Chat作成時にユーザー指定Max tokensがPreset既定へ戻る旧挙動も修正し、32を維持して送信できることを確認した。

## CSS・HTML・Security

共通tokens/reset/layout/generic componentsをfrontend/stylesへ分離。Feature CSSは `[data-feature="id"]` 配下にscopeし、他画面のbody/button/hidden等へ影響しない。Chatのdark backgroundもFeature root自身で指定。

大量のFeature DOMはview.htmlへ移動。loaderのinnerHTMLは許可された静的templateを読む箇所だけ。Prompt/filename/tags/model/chatはtextContent/value/安全なDOM APIで表示し、ユーザー文字列をinnerHTMLへ連結しない。`<script>literal text</script>`を含むQA Promptも文字列として保存・表示した。

serverはfrontend/とenabled Featureのfrontend/配下に解決される.js/.css/.htmlだけを配信。拡張子・resolve後のroot境界を検証し、Python/config/manifest/traversal/disabled assetsを404にする。CSP/nosniff/loopback/Origin/Host等の既存制御を維持。

## 移行順とLegacy compatibility

指定どおりVideo pilotを先に別URLで成功確認後、Character → Library → Image Tools/Downloader → Studio/WD14 → Chatと進めた。全体を一度に書き直していない。pilotは完了後に削除。

| Owner | 移行対象 | 残した既存依存・今後の整理 |
|---|---|---|
| video_prompt | Phase A-2 controller/template/style | 既存Video・Library・Workbench API。controller内の密な関数配置は小規模保守で整理可 |
| character_manager | Profile/References/Coverage等 | 既存Character API。on*はroot内の適合処理として残す |
| prompt_library | 保存/検索/履歴/import/export | config/utilities.jsonの候補だけread-only metadata adapter経由。設定所有の整理はStage 4候補 |
| image_tools | CPU/モデル処理UI | 既存utilities info / image job API。Feature固有job pollingは処理中だけ |
| media_downloader | 独立画面・Preview/保存UI | 既存Downloader API。externalサイト挙動は今回再設計しない |
| workbench | Studio/WD14/保存dialog | 既存Job/Library API。maruStudio getterはmodule内のlocal snapshotへ |
| chat | 履歴/Preset/送信/応答 | 既存Chat Backendと非streamingの応答仕様を維持 |

全7 Featureがnative ES Modules。残存classic Frontend Featureは0。`window.openMaruLibrary` / `window.maruStudio` / `window.maruUpload`は0。旧static JS/CSSとscript include、固定panel HTMLを移行完了後に削除。BackendのStage 0〜2 LegacyService adapterは残しており、その撤去は今回対象外。

## 実測テスト

| 検証 | 結果 |
|---|---|
| Node標準runner tests/test_frontend.mjs | 6件PASS。hash/record encode、Draft分離、20 lifecycle cycles、stable form keys、HTTP/timeout/abort、runtime重複refresh |
| tests/test_frontend_architecture.py | 4件PASS。Feature所有、Shellのみのindex、静的配信境界、中央に業務APIなし |
| tests/test_architecture_migration.py | 11件PASS。Stage 0〜2 Registry/transport/injection回帰 |
| tests/test_video_prompt.py | 6件PASS。isolated storage、Vision mocked、Plan/保存/関連/validation等 |
| tests/test_character_manager.py | PASS。isolated DB、属性・Reference・Coverage・保護・Prompt・再open |
| tests/test_utilities.py | PASS。CPU Resize/Crop/PNG/JPEG/WEBP/AVIF、batch20、Library versions/JSON、Downloader URL validation |
| tests/test_v13.py | PASS。Library migration/asset/edited text/duplicate、mock CDN、video Range206/416 |
| tests/test_alias_proxy.py | PASS。alias GET/POST、Host/Origin guard、Bonsai OFF |
| node --check | 全Frontend .jsでPASS |
| 正式alias URL | http://bonsai_local.net/ でShell・Featureを実確認 |
| Image Tools UI | fixture upload、640×480→320×240 Resize、Before/After/PNG/ZIP、Bonsai OFF |
| Studio/WD14 UI | fixture upload→CPU tags、worker load1.13秒/inference0.23秒、終了確認、Bonsai OFF |
| Character UI | 既存Record/Profile閲覧・編集、CPU Prompt、Library→Backで未保存Description/Scene維持 |
| Video UI | Manual Draft、保存済みPlan/元画像をOFFでopen、Open in Prompt Libraryで正しいRecordへ |
| Library UI | 新規QA保存、markup文字列の安全表示、別Record→Backで未保存Memo保持 |
| Downloader UI | 独立Navigation、保存先/Preview/Selected/All。Instagram実downloadは成功条件外 |
| Chat UI | 履歴/Preset/再open、Auto Load、STAGE3 OK応答。TTFT0.25秒、47.9tok/s、cold health2.35秒 |
| Auto Unload | 1分の試験設定でdirect llama API利用を延長要因として確認し、その後OFF/プロセス終了。board-wide差分6,539MiB解放。設定15分へ復元 |
| Route | Character direct、Back/Forward、Video reload、未知hashの安全表示を確認 |
| Import failure | 仮entryで意図的throw→Feature Failed to Load→Libraryに復帰。Shell継続 |
| Disabled | video_prompt=false＋再起動/reloadでnav非表示・直URL Feature Disabled・API/assets404。元6Record同一、設定復元 |

### Central Change Test

`tests/frontend_test_fixture.py add`でarchitecture_frontend_testを追加。manifest、entry、view、style、Registry契約上の空routes backend entryだけを配置。Navigationに自動表示、Architecture Frontend Test OK表示、listener実行を確認。固有API requestは0。unmount後listener数1→0。

index.html、shell/app.js、shell/navigation.js、webui/app.py、backend/core/system_routes.pyの5ファイルをhash比較し、仮Featureのための変更0を確認。故障注入後も他Featureへ復帰。最後にfixtureを削除した。再現scriptはtestsに保持。

### 実ブラウザ20往復の最終測定

Video → Library → Videoを20回（40遷移）。mount完了markerを待って各回測定。

- scopes=1、Video内on* handler=26、runtime subscriber=2、status polling=1が全回で一定。
- Feature timer=0、Object URL=0、scope listener=0で残留なし。
- Video info / Workbench jobs / Character listは各+20、Library searchは+40、Library metadataは+20。増殖・二重requestなし。
- 約7秒の試験中status request増分2。runtimeの単一5秒pollに整合。
- Final Prompt `FINAL STAGE3 DRAFT`を維持。試験中の新規console error=0。
- Browser logには別試験の意図的import error、およびdisabled設定切替直後・ブラウザreload前の古いRegistryで発生したtemplate404が残る。これらは通常切替試験のerrorと混同していない。reload後のdisabled表示・設定復帰は正常。

計測は管理対象resourceとAPI回数による確認で、ブラウザ全heapの長時間profilingではない。module cache自体はブラウザ仕様として維持される。

## データ保持の最終確認

backupの全行と最終DBを比較し、元のPrompt/Version/Character/属性/Reference/Method/Analysis/Chat/Message全行がそのまま含まれることを確認。両DBのintegrity_check=ok、backup内のshared assets 14ファイルはSHA256一致。

試験用に追加したものだけ増加: Prompt 6→7、Version 10→11、Chat 26→28、Message 50→54。Libraryの「Stage 3 Frontend QA」1件、Chat QA 2会話を残している。Characterは1件、属性13、Reference2、Method8、Analysis1のまま。既存レコードの更新・削除は行っていない。

## 残課題・Stage 4 readiness

Stage 3の受入を妨げる既知の問題なし。Stage 4はレビュー・承認後に開始可能。今回Stage 4のService/Repository全面分割、DB統合、永続Job Queue、Runtime leaseは実装していない。

- memory Draftはreloadで消える（今回の合意範囲）。永続Draftや複数tab同期は未実装。
- legacy controllerには密な既存コード、一部未使用のscoped CSS ruleが残る。機能別に整理可能で、中央HTMLへ戻す必要はない。
- Library候補の設定ファイルは従来のutilities.jsonを維持。Feature-owned read-only adapterから必要キーだけ返す。設定の再配置はStage 4以降の別作業。
- API Abortはブラウザ待受の中断であり、既にserverが受理した処理の取消しを保証しない。処理中のFeature切替はcanLeaveで止める。永続Job/cancellation設計はStage 5の課題。
- browser Clipboard APIが利用できないHTTP aliasでは、共有helperの一時textarea/copy fallbackを利用。失敗時は選択コピーを案内。
- Instagram実download、すべてのAI model/backendsでの新しい実推論、長時間heap profilingは今回の検証範囲外。実VRAM回帰はChatと既存idle test、WD14は実CPU実行、Video/Character Visionは既存のmocked回帰により確認。

## ★maruへの完了判定

1. Stage 3: 成功。
2. index.html: Shellのみ。
3. Navigation: Registry metadataから生成。
4. 新Feature: 中央FrontendのFeature固有変更不要。仮Featureで確認。
5. ES Modules: Video、Character、Library、Image Tools、Downloader、Studio/WD14、Chat。
6. classic JS Feature: なし。
7. window bridge: 旧3種を除去。新規追加なし。
8. Listener/polling: 20往復で管理対象resource増殖なし。
9. Draft: Feature+Record別に保持。reload永続化は対象外。
10. disabled: nav非表示・直URL説明・データ保持。
11. Runtime: Auto Load/Auto Unload/VRAM解放を実確認。
12. Stage 4: レビュー承認後に開始可能。
13. Stage 4前の必須修正: 現時点なし。上記残課題を引き継ぐ。

Stage 3で停止する。
