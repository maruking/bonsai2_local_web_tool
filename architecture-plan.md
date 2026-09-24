# MARU LOCAL AI WORKBENCH — Architecture Re-Planning

作成日: 2026-09-24
状態: **設計方針承認済み。Stage 0〜5実装・検証済み。Stage 6は未着手、追加承認待ち。**
調査対象: `C:\Users\maruk\Models\Bonsai-demo\projects\bonsai2-poc`

原設計調査時は本書だけを作成した。その後の明示的承認によりStage 0〜5を実装した。以下のCurrent Architecture/行番号/調査結果は**移行前Baseline**として保持する。現在の実装はARCHITECTURE.md、ARCHITECTURE_MIGRATION_STAGE_0_2.md、ARCHITECTURE_MIGRATION_STAGE_3.md、ARCHITECTURE_MIGRATION_STAGE_4.md、ARCHITECTURE_MIGRATION_STAGE_5.mdを正とする。Stage 6の内容は引き続き将来案。

**推奨方針:** ローカル単体運用のまま、Feature Moduleを単位とするモジュール型モノリスへ段階移行する。フロントエンドはvanilla JavaScript＋ブラウザ標準ES Modules。バックエンドはPythonの機能別Router・Service・Repositoryと明示的な依存注入。RegistryでNavigation、画面、API、利用可能な機能を登録し、共通Runtimeと永続Job管理を整える。React、FastAPI、Redis、Dockerの導入は前提にしない。

## 1. Current Architecture

### 1.1 調査方法と確認範囲

実ファイルの読取り、Python構文解析、プロジェクトvenvのインストール済みパッケージ情報、実行ファイルの存在、SQLiteの読取り専用接続によるスキーマ確認を行った。アプリの初期化関数は実行していない。DB内の会話・Prompt本文は今回の調査に不要なため読んでいない。

このプロジェクトの親階層に適用される`AGENTS.md`は見つからなかった。`architecture-plan.md`は調査時点で存在しなかった。プロジェクトのフロントエンドに`package.json`、TypeScript設定、ビルド工程はない。

過去のPhase A/A-2テスト結果は`PHASE_A_REPORT.md`にある。本調査では変更を避けるため、それらのテストやライブ推論を再実行していない。以下では実装上の事実と将来の提案を区別する。

### 1.2 全体構成

```text
Browser: HTML + CSS + classic JavaScript
  → http://bonsai_local.net/ の127.0.0.1:80中継
  → Python ThreadingHTTPServer / 127.0.0.1:8765
      ├─ app.py: Chat、HTTP、起動停止、状態監視、Bridge
      ├─ workbench.py: Upload、Job保存、WD14、Vision、Prompt組立
      ├─ character_manager.py
      ├─ video_prompt.py
      ├─ prompt_library.py / prompt_assets.py
      ├─ image_tools.py / worker subprocess
      └─ media_downloader.py
          ↓
      SQLite × 2、画像・Job JSON、設定JSON
      Bonsai / llama.cpp: 127.0.0.1:8080
```

Bonsai以外のCPU処理・保存処理まで常時GPUを必要とする構造ではない。この性質と既存データの維持は移行時の必須条件とする。

### 1.3 Frontendの現状

| 対象 | 確認した事実 | 拡張への影響 |
|---|---|---|
| `webui/static/index.html` | 約24.8 KB、113行。Chat、Character、Image Tools、Library、Studio、保存dialogを集約 | 行数以上に画面数とDOM IDが集中。新画面の追加が中央HTML変更になる |
| script読込み | 7本のclassic scriptを`defer`で順序指定。`type="module"`なし | 全機能のJSを初期読込み。順序への依存がある |
| `app.js` | `$`、`api`、`busy`、`setBusy`、`refreshStatus`などが共有スコープ。Chat実装も同居 | APIクライアントや状態表示を利用するためChat側の初期化へ依存 |
| `studio.js` | IIFEで一部状態を局所化。ただしグローバル`api`、`busy`等を利用。`window.maruStudio`を公開 | 関数単位の暗黙の接続が残る |
| `utilities.js` | 約19.2 KB、62行。Navigation、Image Tools、Library、Downloader、初期化を同居 | 「共通JS」が複数機能の実装本体になっている |
| イベント登録 | `studio.js`のタブ`onclick`を後続`utilities.js`が上書き。Downloaderの`onclick`は`utilities.js`と`extensions.js`で重複 | ファイルを追加・順序変更した際、担当処理が静かに変わる |
| 機能間遷移 | `window.openMaruLibrary`、`window.maruStudio`、`window.maruUpload`を利用 | 公開契約・互換性・欠落時動作が規定されていない |
| Character UI | 専用JS/CSSあり。ただしHTMLは中央。初期ロード時に一覧を取得 | 開いていない機能も初期化する |
| Video UI | 専用JS/CSSあり。HTML全体をJSの文字列で生成。API初期化は初回利用時 | 遅延初期化は良いが、他画面と構成・破棄規約が異なる |
| CSS | `app.css`の全体セレクタ、`studio.css`の共通`[hidden]`・`.hint`、`utilities.css`の共通UIスタイルが混在 | 機能CSSを外すと他機能の見た目が変わり得る。専用CSSだけでは隔離されない |
| Page switching | 固定のタブ→panel辞書を走査して`hidden`を変更 | URLと画面の状態が一致せず、戻る・直リンク・機能disableの共通契約がない |

JS/CSSは1行に多数の文があるため、短い行数を保守性の証拠にしない。問題は責務・依存・変更箇所の集中である。

### 1.4 Backendと中央集約

`webui/app.py`は580行、約29.1 KB。以下が同居している。

| 範囲・symbol | 責務 |
|---|---|
| 41–120行: config、DB、gpu、ps、metrics | 設定読込、Chat DB、GPU計測、PowerShell実行、llama.cppの監視 |
| 123–217行: `Manager` | Bonsaiの起動停止、Vision projector対応、busy、idle unload、状態取得 |
| 223–350行: Chat関連関数 | 入力検証、会話履歴、token予算、推論、履歴保存 |
| 353–508行: `Handler` | HTTP受付、Host/Origin検証、静的ファイル許可リスト、Range応答、API振分け、例外処理 |
| 511–548行: `AliasProxy` | ポート80中継、Host/Origin変換、サイズ制限、timeout |
| 551–576行: `main` | 複数機能のDB初期化、Runtime生成、2サーバー起動、状態ファイル保存 |

APIは`POST /api/characters`や`POST /api/video-prompt`へJSONの`action`を渡す方式。GETにも機能別の分岐がある。静的ファイル、Asset配信対象、POST本文上限、機能初期化も中央に列挙する。

**新機能追加時の実際の変更経路:** 専用Python/JS/CSSを作っても、`app.py`のimport・API分岐・静的ファイル許可・必要なら本文上限と初期化、`index.html`のscript/link・tab/panel、`utilities.js`のタブ辞書を編集する。すべての新機能で全箇所が必須とは限らないが、通常のFeature追加が複数の中央ファイルへ波及する構造である。

Workflow Library、Model Registry、RAG等を現方式で足せば、同様の分岐・設定・初期化を増やすことになる。ファイルサイズの増加に加え、起動時の障害範囲と依存関係も拡大する。

### 1.5 Service・DB・Filesystemの現状

| 領域 | 実装上の事実 |
|---|---|
| Service | ドメイン処理のファイル分離はあるが、API処理・検証・SQL・ファイル操作が同じモジュールにある |
| 逆向き依存 | `workbench.py`、`image_tools.py`が`import app`し、設定・GPU・実行flagsを利用。`app.py`もそれらをimportする |
| 循環の回避策 | `app.py`に`sys.modules.setdefault('app', sys.modules[__name__])`がある。遅延importで動作していても依存の循環は残る |
| DB接続 | Characterが`prompt_library.connect()`を利用。LibraryというFeatureが他FeatureのDB基盤になっている |
| 共通Asset | `prompt_assets.py`は共通化済みだが、`library.ASSETS`や`workbench.job_dir()`へ直接依存し、Video特有のmetadata条件も持つ |
| 画像受取 | Workbench、Image Tools、Character、Libraryに別の検証・Preview処理。用途・上限も8 MiB/20MP、24 MiB/40MP、12 MiB/40MP等で異なる |
| 保存先 | `Path(__file__).parents[...]`で各所がrootを決定。project配下とBonsai-demo配下に分散 |
| 大きな一覧 | Prompt検索は全件読込み後Pythonで絞込。Character一覧は全Characterについて属性・Reference等を取得 |

**DBは現状、1つではなく2つ。** CharacterとPromptが共有DBなのは事実だが、Chatは別である。

| DB | 確認したschema | 設定・状態 |
|---|---|---|
| `Bonsai-demo/data/maru_workbench.db` | prompts、prompt_versions、characters、character_attributes、character_references、character_methods、character_dataset_items、character_analyses | `user_version=2`、WAL。調査時点でPrompt 5件、Character 1件 |
| `projects/bonsai2-poc/data/chats.sqlite3` | chats、messages、sqlite_sequence | `user_version=0`、journalはDELETE。Chat 12件、message 22件 |

`prompt_library.init()`が起動時に列追加と`PRAGMA user_version=2`を実行。Characterは`CREATE TABLE IF NOT EXISTS`で追加。Feature横断のmigration履歴はない。`prompt_library.connect()`には外部キー有効化がなく、CharacterのFOREIGN KEY宣言を接続上で保証していない。一方Chat側接続には`PRAGMA foreign_keys=ON`がある。これは接続コードからの判定であり、実データの孤立を断定するものではない。

Prompt→Characterの関連は主にmetadata JSON。Promptのversion付き保存と履歴は既に有用な資産である。画像バイトとSQLiteは別々に書き込むため、障害時に両方を一括rollbackできる仕組みはまだない。

### 1.6 Runtime・Jobs・設定

- BonsaiはPowerShellとllama.cppを使用。Visionは同Runtimeへmmprojを付ける。既存Managerは外部からのllama API利用もmetricsの変化で考慮し、状態不明時に自動停止しない。
- 推論全体を`manager.lock`内で実行する経路がある。`status()`も同じlockを取得するため、長い推論中に状態照会が待つ可能性がある。
- WD14はONNXのCPU worker subprocess。Background Removeも現実装はCPUExecutionProvider。Real-ESRGANはncnn-vulkan subprocessでGPUを使用。UI上の機能名だけではVRAM要否は決まらない。
- Image Toolsはdaemon thread＋処理専用subprocess、JSONの進捗記録、再起動時の`interrupted`化が既にある。`RUNNING`で同機能内の同時実行を制限するが、全体共通のキューではない。
- WorkbenchのJobは主にアップロード資産と解析結果の保存単位。永続タスクキューのJobと同じ概念ではない。
- Chat/Visionは同期HTTPで完了を待つ。Bridgeは210秒、Chatの推論HTTPは600秒など、経路のtimeoutが一致していない。
- JSON設定は`settings.json`、`baseline.json`、`workbench.json`、`utilities.json`、`presets.json`、画像/動画Presetに分離済み。ただし`utilities.json`に画像モデル、Library候補、Downloader保存先が混在する。
- ホスト/ポート、8K文脈長、GPU番号、パス規則が複数のPython/PowerShellに固定され、Bonsaiモデル切替の責務は未整備。

## 2. Problems

優先度は新機能追加に与える影響の大きさによる。

1. **Featureの境界と追加契約がない。** 専用ファイルがあっても、中央のHTML・JS・Router・初期化への変更と他Featureの内部参照が必要になる。最大の問題はこれである。
2. **読込み順と暗黙のグローバル共有が動作を決める。** イベント上書き、画面の一括初期化、共通CSSの所在が将来の20〜30機能で事故を増やす。
3. **依存方向が逆転している。** FeatureがHTTP入口や別FeatureのDB接続・保存先を参照し、テストや単独利用が難しい。
4. **Runtime・長時間処理がHTTPと強く結び付いている。** Model scan、RAG indexing、Generation QAの追加に適した受付・進捗・取消・再起動回復の共通契約がない。
5. **データ変更を統制する基盤がない。** 全体migration、接続設定、Asset relation、バックアップ範囲が不統一。
6. **設定・検索・可用性の責務が曖昧。** モデル未配置、Feature disable、Runtime停止が同一視されると、保存済みデータ閲覧まで使えなくなる。

既存実装が無価値という評価ではない。画像・Prompt・Characterの業務処理と既存テストを移行の核とする。ただし現状のまま多数のFeatureを追加することは推奨しない。

## 3. Design Goals

- 通常の新Feature追加は、そのFeatureフォルダと有効化設定、必要なmigration・テストで完結する。`app.py`、中央HTML、Navigation辞書の個別分岐を追加しない。
- UI、API、保存、推論の責務と公開契約を明確にする。
- Feature数と同数のバックエンドプロセス・DB・開発サーバーを作らない。
- 保存済みデータの閲覧・編集・検索は原則GPU不要。ページ表示によるモデルAuto Loadを禁止する。
- Promptの編集内容、履歴、Character ID/LOCK、Reference provenance、原本バイトを保持する。
- 遅い処理でNavigation・状態表示・保存が固まらない。
- 一部Featureやモデルが使えなくても、他Featureと保存済みデータは利用可能にする。
- 依存追加、フレームワーク変更、DB統合は必要性と移行試験を個別に判断する。

### 完了判定となる設計上の検証

後の実装Phaseで「小さな試験用Featureを追加・無効化・再有効化する」ことで、中央コードの無変更、Navigation/APIの一致、disabled時の拒否、データ保持を確認する。20〜30機能を先に空実装する必要はない。

## 4. Proposed Architecture

### 4.1 モジュール型モノリス

1つのPythonアプリに、明確な境界を持つ複数Featureを組み込む。重い推論・画像処理だけを必要に応じて既存同様subprocessへ委譲する。Feature Moduleは信頼済みローカルコードの単位であり、第三者pluginの自由実行・自動ダウンロード基盤にはしない。

以下は目標構成の概念であり、今回ディレクトリを作成しない。

```text
project/
  webui/app.py                  既存起動scriptとの互換entrypoint
  backend/
    bootstrap.py               構成・依存注入・開始終了の組立てだけ
    core/                      registry、契約型、設定、DB、共通エラー
    transport/                 HTTP adapter、静的配信、alias bridge
    services/                  asset、upload、LLM、Vision、runtime、jobs、search
    adapters/                  SQLite、llama.cpp、既存PowerShell、ONNX、ComfyUI
    compatibility/             移行中だけの旧API adapter
  frontend/
    shell/                     index.html、Navigation、router、module loader
    shared/                    API client、共通UI、通知、状態表示
    styles/                    tokens、base、layout、共通components
  contracts/                   Feature/API/metadata schemaと依存しない公開契約
  features/
    character_manager/
      feature.json
      frontend/                entry.js、view.html、controller.js、style.css
      backend/                 api.py、service.py、repository.py、domain.py
      contracts/               公開DTO・提供serviceの宣言
      config/                  defaults.json、必要なPreset
      migrations/              このFeature所有tableの変更
      tests/
    video_prompt/              同じ規約
    prompt_library/            同じ規約
    ...
  config/                      ローカル上書き設定
  scripts/                     互換launcher・管理コマンド
```

小さなFeatureに全ファイルを強制しない。DBを使わなければRepository/migrationは不要。UIがなければfrontendも不要。大きくなったServiceは用途別に分けるが、何でも入る新しい`utils.py`は作らない。

### 4.2 データとプログラム配置

上記の整理はコード配置の目標であり、画像・DBの物理移動を必須としない。既存のBonsai-demo/dataとproject/dataを当初は設定経由で参照する。Asset IDと保存rootの組を使い、将来の配置変更がPromptやCharacterのID変更にならないようにする。

### 4.3 将来Featureの適合性

| Feature | Feature内部に持つ責務 | 利用する公開Service・共通基盤 |
|---|---|---|
| Character Manager | Profile、LOCK、Reference provenance、Coverage | Asset、DB、Vision、Prompt保存 |
| Image → Video Prompt | 観察schema、Motion Plan、Timeline、方言 | Character公開profile、Vision、Preset、Prompt保存 |
| Workflow Library | Workflow record、タグ、版管理 | Asset、Search、DB |
| Model Registry | モデル記録、配置状況、対応能力 | scan Job、Filesystem adapter、Search |
| ComfyUI Workflow Analyzer | graph解析、必要node/modelの抽出 | Workflow/Modelの公開read interface、ComfyUI adapter |
| Multi Caption | Caption種類、提案・採用、batch結果 | Vision、LLM、Asset、Jobs |
| Generation QA | 評価基準、採否、結果 | Asset、Jobs、必要時Vision/LLM |
| Negative / Quality Gate | 検査ルール・説明・blocking条件 | Prompt公開DTO、明示的な検査pipeline |
| Advanced Background Remove | mask編集、backend選択、結果 | Upload、Asset、CPU/GPU worker、Jobs |
| Prompt dialect converter | 方言Preset、変換規則 | Prompt公開DTO、必要時LLM |
| Chat Archive RAG | chunk、索引版、検索結果・根拠 | Chat公開archive、Searchのvector provider、Jobs |
| Bonsai model switch | 選択・互換性・切替要求UI | Model公開descriptor、Runtime Service |

WD14やVisionは主に再利用可能な処理能力として提供し、必要なら専用画面Featureを載せる。「能力」と「メニュー項目」を同一にしない。依存Featureがない場合、例えばVideo PromptはCharacter未選択のManual Modeで使える。

## 5. Feature Module Standard

### 5.1 必須の契約

各Featureは安定したID、manifest、必要な公開入口、責務説明、検証方針を持つ。

| 契約 | 内容 |
|---|---|
| Manifest | ID、表示名、section、順序、page route、frontend entry、API prefix、schema version、能力・依存、VRAM区分 |
| Frontend | mount、unmount、編集状態の退避/復元、未保存確認。渡されたroot内だけ操作 |
| Backend | Routerを提供し、Serviceを依存注入で受け取る。importだけでthread/DB変更/モデル起動をしない |
| Public service | 提供する能力とDTOをversion付きで宣言。内部RepositoryやPathは返さない |
| Data owner | 所有table・Asset role・metadata schemaを明記。保存データにschema versionを持つ |
| Operations | operation ID、入力/出力、同期/Job、CPU/GPU要否、取消可否、上限、timeoutを定義 |
| Migration | Feature所有変更と必要な前提revision。適用するのは中央Migration Runnerだけ |
| Tests | ドメイン処理、API、データ保存、能力欠落、UI lifecycleの必要な検証 |

### 5.2 新機能追加の手順

1. 既存Serviceで実現できる範囲と、新Feature固有の処理を決める。
2. Featureフォルダ内にmanifestと必要ファイルを用意する。
3. 公開契約・依存能力・保存schema・操作の資源要件を宣言する。
4. Registry検証と機能テストを通し、`config/features/<id>.json`で有効化する。
5. migrationがある場合は、別途承認された更新手順で適用する。
6. Navigation・page route・APIの登録を確認する。

通常の追加で中央Pythonや中央HTMLを編集しない。新しい共通能力や新sectionそのものを追加する場合はCoreの変更として別扱いにする。

## 6. Frontend Strategy

### 6.1 比較

AとBは完全に別技術ではない。Bはvanilla JSを維持しながらブラウザ標準のimport/exportを使う選択である。

| 案 | メリット | デメリット | 移行コスト | 現Workbenchへの影響 | 20〜30機能での保守性 |
|---|---|---|---|---|---|
| A. classic vanilla JSのまま規約化 | DOM操作を最も多く流用でき、追加環境不要 | namespace・読込み順・依存解決を独自に管理する必要 | Low〜Medium | 既存IIFEを包むadapterで始めやすい | 厳格な規約がなければ再集約。暫定互換用に限定 |
| B. vanilla JS＋ES Modules | 依存がimportで見える。module scope、遅延import。ビルド不要 | DOM描画・状態管理・CSSの規約は自分で用意する | Medium | イベントとグローバル依存を解消しつつ段階移行可能 | 今回のフォーム中心Workbenchには適する。**推奨** |
| C. Web Components | 再利用widgetのlifecycleやShadow DOMによる隔離に向く | form、theme、focus、Shadow境界の扱いが増える。アプリ全体のRouter/Jobは別途必要 | Medium〜High | 既存CSS/DOM selectorの見直しが大きい | 特定の共通widgetに限定採用する余地。全面採用は不要 |
| D. React / Vue | 宣言的UIや複雑な状態管理、関連ツールを利用しやすい | UI再実装、学習、package/build管理、移行中の二重構造 | High〜Very High | 既存イベント・DOM実装を多く書き直す | 複雑な編集画面には有力だが、機能数だけで移行を正当化しない |

ブラウザ標準Modulesの利用自体にNodeやtranspileは必須ではない。HTTP配信と正しいJavaScript MIMEが必要。[MDN: JavaScript modules](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules)

### 6.2 採用案の具体的な規約

- `index.html`はShellの枠、Navigation領域、Feature mount領域、共通通知に限定する。
- ShellがRegistryの公開情報からNavigationを描画し、選択Featureのentryだけを動的importする。
- 初期routeはhash方式を推奨。例: `http://bonsai_local.net/#/character`。HTTPサーバーの深いURLへのfallback追加を避けつつ、戻る/進む・直リンクを扱う。manifestのpage routeは`/character`とし、URL化はShellが担当。
- Featureの静的HTMLは`view.html`に置き、信頼済みtemplateとして読み込む。ユーザーの文字列はtextContentやフォーム値として扱う。ユーザー入力をHTMLとして連結しない。
- ES Modulesはmodule scope、機能内状態はインスタンス単位。FeatureのDOMはroot配下に限定し、他FeatureのDOM IDへアクセスしない。
- `mount`時にイベント・必要データを接続し、`unmount`でlistener、timer、UIのfetch、object URLを解除する。処理中Job自体は画面を離れただけで取り消さない。
- 画面切替で未保存Promptを失わない。Feature ID/record ID単位のDraft Storeへ退避する。最初はメモリ内、タブ再読込をまたぐ永続Draftは別の保存方針として判断する。
- 非表示画面は定期pollingしない。Shellの状態取得は1本に集約し、FeatureのJob pollingは表示中に限定する。
- API client、Navigation、通知、Clipboard、Runtime表示はShellからcontextとして渡すか公開ES Moduleからimportする。`window.openMaruLibrary`等は移行用adapterだけに残し、新Featureから使用しない。
- 別Featureへの移動は`feature ID＋record ID`のNavigation契約を利用し、遷移先の関数を直接呼ばない。
- CSSはtokens/base/componentsを共通へ、Feature固有styleを`[data-feature="..."]`配下へ限定する。`[hidden]`のような全体規則をFeature CSSに置かない。
- 最初はraw ES Modules、ES module構文の`.js`を正しいMIMEで配信。bare package importやCDN依存は導入しない。パフォーマンス測定で必要になった場合だけbundlerを検討する。
- 開発用ソースは読みやすい改行・命名で管理する。短い行数に圧縮することをモジュール化と見なさない。

## 7. Backend Strategy

### 7.1 Pythonを継続して責務を分割する

| 層 | 責務 | 持たせないもの |
|---|---|---|
| Bootstrap | 設定、Registry、接続factory、Service、Routerの組立てと終了順 | Chat、画像処理、Promptの業務分岐 |
| HTTP adapter | 受付、Host/Origin、本文上限、MIME、エラー応答、Range配信 | FeatureのSQL、推論Prompt、モデル起動判断 |
| Feature Router | HTTP入力を検証し、operationからServiceを呼ぶ | DB構造・パス構成・実行ファイル起動 |
| Service / Use case | 業務処理、公開Service呼出、transaction境界、Job投入 | HTTP handlerや他Featureの内部実装 |
| Repository | Feature所有tableへのSQL、ページング、version条件更新 | GPU処理、HTTP、他Feature所有tableの直接更新 |
| Runtime / Tool adapter | 既存PowerShell、llama.cpp、ONNX、ncnn、将来ComfyUIとの接続 | CharacterやPromptの業務規則 |

既存の`workbench.completion`と`app.generate`にある共通推論transportをLLM Serviceへ抽出し、会話履歴やtoken削減方針はChat内に残す。`app.py`への逆importをなくし、必要なRuntimeや設定を引数/constructorで渡す。

### 7.2 APIとRouter

- Registryから各FeatureのRouterを起動時に一度登録する。登録後のroute表は不変とし、リクエストごとに全モジュールへ問い合わせない。
- 新規APIは`/api/v1/<feature-resource>/...`を基本にし、各Routerがmethod、suffix、validation、body limit、処理種別を持つ。
- 既存`POST /api/video-prompt {action: ...}`等はCompatibility Routerで保持する。移行のためだけに全API形式を同時変更しない。
- 例: Character一覧/更新、Video plan/build、Prompt保存は短い同期操作。Visionやscanは受付後にJob IDを返す。既存互換APIの同期待ちは移行中の限定措置とする。
- 共通応答ではrequest IDと、Validation/NotFound/Conflict/Unavailable/Busyなどの区別を定義する。内部例外やabsolute pathをそのまま任意の応答へ出さない。
- 同期応答のtimeoutとサイズ制限はtransport、Feature operation、Bridge間で整合させる。長時間処理を無制限timeoutで解決しない。
- 静的配信はRegistryが許可したfrontend部分だけ。`features/`全体をHTTP公開しない。正規化したパスが公開root内か検証する。

### 7.3 FastAPIは必要か

現段階の責務分離に必須ではない。`http.server`の入口を残してRouter/Serviceを抽出できる。FastAPIの`APIRouter`は将来のHTTP層置換候補であり、公開API・OpenAPI・多数のschema・streaming等を本格化するときに利益を再評価する。[FastAPI: Bigger Applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/)

Python公式は`http.server`をproduction用途に推奨していない。継続案は、現状の信頼済み単一ユーザー・loopback限定Workbenchという条件に限定する。LAN公開、複数ユーザー、認証を必要とする運用に拡大する際には、HTTPサーバー・認証・配信設計を別途見直す。[Python 3.12: http.server](https://docs.python.org/3.12/library/http.server.html)

FastAPIを導入してもFeatureの責務・Repository・Runtimeの依存が自動的に解決するわけではない。まずHTTP層から業務処理を切り離す。

## 8. Feature Registry

**採用する。** 中央Navigation辞書とAPIのif列挙を、検証されたmanifestとFeature提供Routerへ置き換える。

### 8.1 metadata案

| 項目 | 例・意味 |
|---|---|
| id / version / manifest_version | `character_manager`、Featureの版、manifest形式の版 |
| name / section / order | Character Manager、`image_video`、表示順 |
| page_route | `/character`。Shellがhash URLへ変換 |
| frontend entry / style / template | Featureのfrontend配下への相対参照 |
| api_prefix | `/api/v1/characters`。旧APIは別のcompatibility宣言 |
| backend entry | 信頼済みFeatureパッケージ内のRouter factory |
| vram | `none` / `conditional` / `required` |
| operations | 操作別のresource、入力、同期/Job、能力要件 |
| provides / requires / optional | 公開Service能力、必須/任意依存と契約version |
| default_enabled | 既定値。実運用のenabledはローカル設定が上書き |
| config schema / migration owner | 設定検証と所有データの識別 |

JSONを推奨する。既存設定と同形式でPython標準で読め、YAML parserの追加が不要になる。

### 8.2 発見・登録・障害処理

1. 起動時に、管理されたコードrootの直下Feature manifestだけを探索する。Uploadやモデル保存先を探索対象にしない。
2. manifestを読んでID、route/prefix重複、参照path、許可section、契約version、依存graphを検証する。
3. ローカルのenable設定を適用し、必須依存を解決する。backend importはこの検証後。無効Featureを勝手にimportしない。
4. 共通Serviceを組み立て、Featureの公開factoryへ必要なinterfaceだけを注入する。
5. UIには表示名・公開URL・状態など安全な情報だけを返す。絶対パス、実行command、内部設定を公開manifestへ含めない。
6. route衝突や循環依存は起動前validation errorとし、どちらかを黙って採用しない。独立した任意Featureの初期化失敗はそのFeatureをUnavailableとして理由を記録し、Coreや他Featureは維持する。

最初は起動時固定とし、hot reload/plugin unloadは作らない。機能のenable変更は管理画面または設定を経由し、適用に再起動が必要であることを明示する。

### 8.3 disableと能力欠落の区別

- Feature disabled: Navigation/APIを無効化。ただしtable・画像・履歴を削除しない。必須依存先をdisableするときは影響Featureを表示し、整合しない有効化は拒否する。
- モデル未配置／Runtime停止: Feature全体のdisableにしない。AnalyzeだけUnavailable、閲覧・編集・CPU組立は有効。
- 任意のCharacter連携なし: Video PromptのCharacter選択を無効化しManual Modeを残す。
- UIを隠すだけをアクセス制御にしない。backendもRegistryの有効性を検証する。

## 9. Shared Services

共通基盤とFeature所有の公開Serviceを区別する。PromptやCharacterの業務規則を、無関係なCoreへ移すことはしない。

| Service | 共通化する範囲 | Feature内部へ残す範囲 |
|---|---|---|
| Asset Service | Asset ID、保存root解決、原本保存、hash、Preview、role/参照管理、配信、回復 | Original/Syntheticの業務上の意味、Character Coverage |
| Upload Service | 転送・サイズ/MIME/pixel検証、正規化、Asset登録 | 用途に応じた上限policy、受け付ける種類、UIの流れ |
| Prompt Service | Prompt Library所有の公開保存/取得/検索/履歴契約。編集済み本文を受け取る | 動画Motion Plan、モデル方言、Character用Prompt構築 |
| Vision Service | 画像付き推論、モデル能力確認、LLM/Runtime接続、共通計測 | 抽出schema、Character候補Apply、Video観察項目 |
| LLM Service | 推論transport、tokenizer利用、timeout、model descriptor、usage | Chat履歴の選別、RAG context構築、用途別system instruction |
| Runtime / GPU Service | 状態、起動停止、lease、資源予約、idle解放、所有processの終了確認 | ユーザーのタスク内容、評価結果 |
| Database Service | 接続factory、transaction、共通PRAGMA、migration台帳、backup | table所有とSQL・業務制約は各Repository |
| Config Service | schema検証、defaults/override、effective設定、atomic保存 | Feature固有の設定の意味・Preset内容 |
| Job Service | 受付、永続状態、worker実行枠、進捗、取消、再起動回復 | caption/scan/QA等の具体的な処理 |
| Tool Service / adapters | 許可された実行ファイル、引数配列、timeout、log、process所有 | 処理結果の業務上の解釈。汎用shell実行APIは提供しない |
| Search Service | 検索provider登録、共通result形式、filter、pagination、集約 | ファイル名・全文・vectorそれぞれの索引/検索方式 |
| ComfyUI Service | 将来の接続、health、queue/history、入出力、取消adapter | Workflow graph解析、モデル記録、QA規則 |

アップロード上限の違いを無理に1つにしない。共通validatorへ用途policyを渡し、Originalは保持、Previewと推論用画像は派生Assetとして明確に分離する。

共有serviceは複数の利用者と責務が確認できたものから抽出する。未実装のRAGやComfyUIのために巨大な汎用serviceを先に完成させようとしない。

## 10. Dependency Rules

### 10.1 許可する依存方向

```text
Shell → 公開Feature manifest / frontend entry
Feature frontend → shared frontend contracts / API
Feature Router → Feature Service → Feature Repository
Feature Service → Core契約 / Shared Service interface
Feature Service → 他Featureの公開interface（宣言された場合だけ）
Repository → Database Service
Runtime/Tool Service → adapter → 外部runtime
Bootstrap → 上記の具体実装（組立て時のみ）
```

- Core・契約型から具体的Featureをimportしない。Registryの実装はIDを検証し、composition側が安全なfactoryを読込む。
- Feature AからFeature Bの`repository.py`、保存Path、module global、DOMへ直接依存することを禁止する。
- Character照会、Prompt保存等は公開DTO/interfaceを通す。共有契約にはHTTP handlerやDB connectionを含めない。
- 同じprocess内のService間連携はinterface呼出とし、自己HTTPリクエストで代用しない。
- 必須依存は有向非巡回graphにする。相互依存が必要に見えるときは、共通契約への切出し、用途Serviceによる調停、または更新通知へ分ける。
- 保存の成否が必要な連携は同期契約。画面更新・検索索引更新などは限定的なversion付きeventにできるが、event busを全業務処理の隠れた依存先にしない。
- import時にDB migration、model load、filesystem書込み、thread開始をしない。Bootstrapが明示的に開始・終了する。
- 新規の`import app`、`sys.path`書換え、`window.*`機能橋渡しを禁止する。既存互換adapterには所有者と撤去Stageを記録する。

### 10.2 規約の検証

後の実装でPython AST/importとJS importを検査し、禁止依存、manifest重複、循環、公開root外参照を検出する。全機能を手動レビューだけで統制しない。新Feature追加時の中央差分もレビュー項目とする。

## 11. Database Strategy

### 11.1 単一Workbench DBを目標とする

FeatureごとのDB新設はしない。既存`maru_workbench.db`を主DBとして継続し、Chat DBは最初にRepository越しのlegacy storageとして扱う。Chatを共有DBへ統合するのは、Router/Serviceの分離とmigration基盤が安定した後の独立したStageとする。

現在の規模でtable数そのものは主要問題ではない。書込み競合、無制限一覧、索引、長いtransaction、版管理を統制する方が重要である。WALでも同時writerは1つなので、worker数を増やすだけではDB書込み性能は増えない。[SQLite: Write-Ahead Logging](https://www.sqlite.org/wal.html)

### 11.2 Repository・transaction

- tableには所有Featureを定め、新規名は衝突しないprefixを使用する。既存tableは無理に改名しない。
- Database Serviceが接続を生成し、foreign_keys、busy timeout、row factory等を統一する。接続はthread間で共有しない。
- Serviceが短いtransactionを開始し、必要なRepositoryへ同一Unit of Workを渡す。画像変換・ネットワーク・推論・ユーザー応答待ち中にtransactionを保持しない。
- Promptのversion一致確認と履歴書込みを同一transactionで維持する。ConflictはUIで再読込/比較に誘導し、編集を黙って上書きしない。
- 現在の`INSERT OR REPLACE`は関連追加時にdelete/insertの副作用を持ち得るため、FK強化前にUPDATE/UPSERTの意図を整理する。
- ID、検索filter、頻繁なrelationは明示column/tableへ。可変のMotion Planや解析snapshotはversion付きJSONで保持する。
- Feature間の所有record参照は公開serviceで解決する。必要なDB上のFK/関連tableは双方の契約として設計し、他FeatureのSQLを呼出側へ流出させない。

### 11.3 Migrationとschema version

Python標準sqlite3による小さな中央Migration Runnerを推奨する。AlembicはSQLAlchemy採用等の具体的利益が出た時点で再評価し、現状で必須/Recommendedとはしない。

提案台帳: `schema_migrations`にowner、revision、checksum、applied_at、application compatibilityを記録する。Feature内の順序付きmigrationを収集し、依存順を解決する。`PRAGMA user_version`は全体互換性の補助に限定し、Featureごとに上書きさせない。

適用は通常のページ表示/API処理から切り離した明示的な更新手順で行う。起動時は必要revisionを確認し、未適用なら書込みを開始せず診断を出す。既存schemaを検査してbaseline化し、`user_version=2`だけを信じて全変更適用済みとしない。

更新手順はbackup → 単独migration lock → schema/整合性検査 → transaction内の変更と台帳更新 → 検証。SQL実行方式はsqlite3のimplicit commitの挙動を考慮し、`executescript`を既存transactionへ無検討に混ぜない。既存FK違反の有無を調べ、修復方法を決めてから全接続での強制へ移行する。今回は実行しない。

### 11.4 AssetとDBの整合性

- 原本はimmutable。Asset ID、保存root ID、相対path、hash、media type、role、作成元を台帳で扱う。
- アップロード/変換結果は管理されたstagingへ書き、検証後に最終pathへ確定。DBにはpending/ready等の状態を持ち、起動時に未完了状態を照合する。
- DBとfilesystemの間に単一の原子的commitはないことを前提に、取り残されたfileと未確定recordを識別できる手順にする。参照を確定できなかった新規コピーだけを回収する。
- Promptの過去version、Character Reference、Job結果が参照するAssetは削除対象にしない。Feature disableをデータ削除と結び付けない。
- Backup/ExportはDBだけでなく参照Asset・設定・schema versionを含める。ImportでIDを振り直す場合、metadata内も含む関連をschemaに従って再マッピングする。
- 既存ファイルはまずlegacy Assetとして登録・参照できるadapterを用意し、一斉移動・重複排除を行わない。

### 11.5 Chat DB統合

承認後に書込みを一時停止し、両DBをbackup。Chat UUID、message ID/順序、日時、preset、metadataを保持して移入し、件数と関係を検証する。Repositoryの向き先を一度に切替え、旧DBは読取り専用退避する。二重書込みは採用しない。RAGの参照IDはChat統合後の安定IDを用いる。

rollbackはDBファイル単体の安易な差戻しで済ませない。新schemaで書き込んだ後は互換旧版へ戻せない場合があるため、書込み停止・保存時点・差分救済方法を移行Stageの手順に含める。

## 12. Config Strategy

| 所有者・場所案 | 設定する内容 |
|---|---|
| `features/<id>/config/` | 配布される既定値・Feature固有Preset |
| `config/features/<id>.json` | enable、Featureのローカル上書き値 |
| `config/models/` | モデルID、runtime type、配置path、projector、能力・context設定 |
| `config/video/` | 追加/上書きする動画方言Preset、対象版・出典・対応範囲 |
| `config/storage/` | DB、原本、派生Asset、cache、temp、backupのrootと容量policy |
| `config/services/` | HTTP/alias、Job並列度、Runtime idle、GPU余裕、接続設定 |

優先順は配布defaults → 検証済みローカルoverride → 許可した操作単位の一時指定。enabledのような管理設定を任意リクエストで上書きしない。実際に適用した値と出典を診断画面で確認できるようにする。

設定にschema version、型、範囲、必須項目を持たせる。不正な共有設定は起動時に理由を示し、不正な任意Feature設定は当該機能に影響を限定する。再起動が必要な設定と次のJobから反映できる設定を区別し、実行中Jobは開始時の設定snapshotを使う。

上書き設定から任意Python importやshell commandを登録させない。adapter IDと許可引数の検証を通す。モデルpathは設定可能でも、存在とroot policyを検証し、勝手にdownloadしない。

ホスト、ポート、保存path、モデル名等の配置値はConfig所有へ移す。LOCKの意味やTimelineの連続性といった業務規則、loopbackの運用条件はコード/契約で保つ。「何でも設定化する」を目的にしない。

## 13. Navigation Architecture

section定義をShellの共通設定に置く。

| section ID | 表示 | 代表的Feature |
|---|---|---|
| ai | 01 AI | Chat、Vision、Multi Caption、RAG |
| image_video | 02 IMAGE / VIDEO | Character、Video Prompt、Image Tools、Generation QA |
| library | 03 LIBRARY | Prompt Library、Workflow Library、Model Registry |
| comfyui | 04 COMFYUI | Workflow Analyzer、ComfyUI連携 |
| system | 05 SYSTEM | Runtime、model switch、Jobs、設定・診断 |

具体的な所属はmanifestで管理し、機能ごとにNavigation HTMLを書かない。並び順はsection/order、検索・お気に入り等はShellの表示機能とする。WorkflowをLibraryからComfyUIへ渡す場合も同じrecord IDの公開Navigationで開き、別機能としてデータを複製しない。

Feature名のVRAM badgeはmanifestの概略、Analyze等のボタンのbadgeはoperationと選択backendの実効値から表示する。BonsaiがOFFという状態と、その操作にGPUが必要という性質を混同しない。

無効Featureへの直リンクには利用不可と理由を示す。旧tabだけのURLやrecordリンクは移行adapterで新routeへ接続する。

## 14. Background Jobs

**軽量な永続Job管理を採用する。Redis/Celeryは不要。** 受付・状態はSQLite、同一Pythonアプリのdispatcherが制限付きworkerへ配る構成から始める。

| 処理 | 実行方式 |
|---|---|
| Recordの読取り、編集保存、軽いPrompt組立 | 短い同期HTTP |
| filesystem scan、metadata収集、外部I/O | 上限付きThread worker。長時間のlockを持たない |
| 重い画像処理、CPUを占有する処理、モデルを読み込む処理 | 所有権を追跡できるsubprocess。既存ONNX/ncnn workerを再利用 |
| LLM/Vision/GPU生成 | JobがRuntimeのleaseを取得してadapterへ依頼 |

### Job契約

- 受付時にjob ID、Feature/operation ID、入力Asset/record ID、入力schema version、必要resource、設定snapshotを保存する。
- `queued → running → succeeded / failed / cancelled / interrupted`を基本にする。取消要求は`cancel_requested`として別途保持し、受け付けた時点で終了したと表示しない。
- 受付HTTPは202＋job IDを返し、共通`/api/v1/jobs/<id>`から状態・進捗・結果IDを取得。最初は間隔を制御したpollingで十分。WebSocket/Redisは不要。
- worker枠とキュー長を制限する。満杯時は理由付きBusyを返す。既定ではGPU-heavy Jobは1件、CPU/I/Oは設定した少数枠から開始し、測定後に調整する。
- Jobは短いtransactionでclaimし、実行の全時間をDB transaction内にしない。同一jobの重複claimを防ぐ条件更新を使う。
- UI離脱でJobを失わない。アプリ再起動時はheartbeat/所有processを照合し、実行継続を確認できないJobをinterruptedにする。
- 取消は協調中断を優先し、subprocessはPIDだけでなく起動時刻/実行元等を照合して自分のprocessだけ終了する。外部ComfyUIの取消可否はadapter能力として扱う。
- requestの再送に対するidempotency keyと入力hashを設計する。GPU生成・外部送信など副作用のあるJobを自動的に再実行しない。索引再構築等の再開は処理が安全と宣言した場合だけ。
- 結果のfileだけで成功とせず、必要なDB登録が終わってからsucceededとする。部分成功・log・回復対象を明示する。
- 旧Workbenchのupload JobはAsset/sessionとしてadapter越しに扱い、新しいtask JobとID空間・目的を混同しない。

## 15. VRAM / Runtime Strategy

**共通Runtime / GPU Resource Managerを採用する。** 最初は既存Bonsai Managerをadapter越しに包み、動作を保ってから資源予約へ移行する。

### 15.1 Metadataと実際の資源判定

| 区分 | 意味 | 例 |
|---|---|---|
| none | 対象operationはGPUを必要としない | Library保存、現WD14、CPU背景除去 |
| conditional | 操作またはbackendでGPU要否が変わる | Character、Video Prompt、Image Tools |
| required | そのoperationにGPUが必須 | 現Bonsai推論、ncnn GPU upscale |

Feature metadataは表示・概略に使い、実際の実行許可はoperation＋選択model/backendのdescriptorで決定する。将来GPU版WD14を選ぶなら同じ機能でもGPU要否が変わる。

### 15.2 実行・解放の規約

- Jobが必要runtime/model、device、推定資源量を指定してleaseを要求する。登録/閲覧だけでモデルを起動しない。
- Schedulerは長時間処理中も状態照会を返せるよう、状態を守る短いlockと実行待ちを分離する。推論中ずっと全体lockを保持しない。
- 稼働modelのlease数、処理中要求、外部利用のmetrics、最終活動時刻を追跡する。leaseがなく外部利用もない時にidle policyで解放する。
- VRAM空きだけで実行可能と断言しない。外部アプリ利用を含むGPU全体の値、予約、余裕、modelごとの推定を併用する。推定不明時は保守的に直列化/待機し、メモリ不足時に理由を返す。
- 既存方針を維持し、ComfyUI等の外部processを勝手に停止しない。Workbench所有Bonsaiのidle解放は既存Auto Unload方針に従う。
- デフォルトは、idleでないBonsaiを他Featureのために勝手に終了しない。競合Jobは待機、またはユーザーが明示的に解放して再実行する。自動のmodel入替えを許すかはDecision Pointsで決める。
- Stop操作は実行中leaseがあればBusyを返すか、明示的な取消手順へ進む。裏で推論を途中終了して成功扱いにしない。
- 解放はprocess終了と利用状態を確認する。GPU全体の減少量を単一processの消費量として表示しない。
- Model switchはleaseが空になってから、互換projector/context/起動optionを検証して切り替える。Chat recordのmodel IDと会話方針はChat側で保持する。
- アプリ終了時は新規受付停止→Jobとleaseの整理→所有worker終了→Runtime終了→DB/HTTP終了の順を規定する。

## 16. Search Architecture

共通化するのは入口と結果の扱いであり、索引の方式を1つに固定しない。

| 検索対象 | 方式案 | Featureの責務 |
|---|---|---|
| Prompt / Character / Workflow本文 | SQLiteのfilter・索引、必要時FTS5 | 検索対象fieldと公開record権限/状態 |
| Model filename / path / hash | 正規化文字列、basename、構造化filter・SQL index | Model metadata、scan更新 |
| Chat Archive RAG | vector provider＋全文候補等の組合せ | chunk、embedding model/version、根拠と再索引 |

共通結果はFeature ID、record ID、title、snippet、公開Navigation先、provider名、score種別を持つ。異なるproviderのscoreをそのまま同一尺度で並べない。初期は種類ごとに結果を分け、統合rankingは評価データが整ってから検討する。

SQLite FTS5は現在のvenvのSQLiteでcompile option有効を確認した。ただし日本語の部分一致とFTS token検索は同じではない。既存のsubstring検索の期待をテストし、必要なら部分一致fallbackや別tokenizerを検討する。今回索引を作成しない。

APIにlimit/cursor、filter、索引更新時刻を持たせ、全件読み込みを常態化しない。Assetやrecord更新による索引更新はJobにできる。RAG embeddingのlibrary/model・vector保存方式は未選定で、今回のArchitecture採用に新しいvector DBは不要。

## 17. Installation Requirements

**推奨構成の初期移行に、★maruが新規に用意する必須packageはない。** 現Python/SQLiteとブラウザ機能を利用できる。以下の「Required」は構成上必要という意味であり、既存品を再インストールする指示ではない。

調査範囲はプロジェクトvenv、今回のシェルPATH、既存設定が参照するruntime/modelファイル。PC全体の全venv・Docker/WSL・別ユーザー領域を網羅していない。「PATH上で未確認」を「PCに存在しない」と断定しない。

| Component | Requirement | 用途・理由 | 現在の存在確認 | 導入しない場合・代替 |
|---|---|---|---|---|
| Python | Required（既存利用） | Backend、Router、Jobs、migration runner | project `.venv`に3.12.14 | 現venvを継続。置換不要 |
| SQLite / sqlite3 | Required（既存利用） | 主DB、migration台帳、Job状態 | Python内蔵SQLite 3.53.1。FTS5有効 | 外部DBサーバーは不要 |
| ES Modules対応ブラウザ | Required | native importと画面loader | 現Workbenchはブラウザで運用済み。今回ブラウザ版の再検査はしていない | 実装Stageで実ブラウザ上のmodule動作を確認 |
| Windows PowerShell | Required（現launcher継続時） | 既存の起動停止adapter | PATH上のWindows PowerShellを確認 | 将来Python process adapterへ置換可能だが初期には行わない |
| NVIDIA driver / nvidia-smi | Required（既存GPU機能） | GPU状態確認、既存runtime | nvidia-smiの実行pathを確認。driver再構成はしていない | CPUの閲覧・保存には不要 |
| Bonsai / llama.cpp / mmproj | Required（既存推論機能） | Chat/Vision | 設定が指すGGUF、llama-server.exe、mmprojを確認 | 未配置なら推論Unavailable、保存済み操作は継続 |
| Pillow / NumPy / ONNX Runtime | Required（該当画像機能） | 画像変換・WD14・背景除去 | venvにPillow 12.3.0、NumPy 2.5.3、onnxruntime 1.30.0 | 現環境を継続 |
| WD14 / U2Netp / Real-ESRGAN資産 | Required（該当機能） | 現在のtag/背景除去/upscale | WD14 model+tags、U2Netp、ncnn実行ファイルを確認 | 必要機能のみ有効化。モデルを勝手に追加しない |
| BiRefNet model | Optional | 高度な背景除去の一候補 | configの参照先ファイルは未配置 | 現U2Netpを利用。Architecture移行の条件にしない |
| Node.js | Optional | 将来のlint/build/JSテスト | PATHでv24.19.0。ただしCodex同梱runtime内 | browser native Modulesで運用可能。アプリをCodex専用pathに依存させない |
| npm | Optional | Node系開発toolを採用した場合 | 今回のPATHでは見つからない | build不要構成を継続 |
| TypeScript | Optional | 将来の静的型検査 | PATHにtscなし、projectにtsconfig/packageなし | JavaScript＋JSDoc＋契約テスト |
| React / Vue | Not Required | 全面UI再構成時の候補 | projectで参照・依存なし。PC全体のinstallは未調査 | vanilla JS＋ES Modulesを採用 |
| FastAPI / Uvicorn | Not Required | HTTP層を将来置換する候補 | project venvに両方なし | 現http.serverをtransport adapterとして利用 |
| Flask | Not Required | 別のHTTP framework候補 | project venvになし | 同上。今回新規frameworkを増やさない |
| SQLAlchemy / Alembic | Optional | ORM採用時のRepository/migration支援 | project venvに両方なし | 標準sqlite3＋version付きMigration Runner |
| Pydantic / JSON Schema validator package | Optional | 宣言的な入力schema検証 | Pydanticはproject venvになし。validator全種類は未調査 | 小さな共通validator＋dataclass/明示検証で開始 |
| Redis | Not Required | 分散queue・別service構成でのみ検討 | projectにredis packageなし、PATHにredis-serverなし | SQLite＋dispatcher＋thread/subprocess |
| Docker | Not Required | 配布・service隔離を再検討した場合 | 今回のPATHにdockerなし | 現Windows venv＋既存launcher |
| pytest / frontend lint tool | Optional | 開発検証の補助 | pytestはproject venvになし。frontend toolchainなし | 既存unittest/fixture、Python AST検査、実ブラウザ確認 |
| Gitによる対象project管理 | Recommended | 段階移行の差分・rollback管理 | Git実行ファイルあり。前回確認では対象projectはGit管理外。今回は初期化しない | ファイルsnapshotでも可能だが変更履歴・比較が弱い |
| RAG embedding / vector package | Optional（後続Featureで選定） | RAG固有の索引作成 | 本調査では未選定・存在未確認 | RAG未導入でも本Architectureは成立 |

### ★maru側の準備

設計承認だけなら環境準備は不要。実装前に、正本コードの管理場所、DB/Assetのbackup先、Chat統合時の短い書込み停止、既存テスト用画像を利用する範囲を決める。後のFeatureが新しいmodel/libraryを必要とするときは、そのFeatureの設計で別途列挙する。

## 18. Migration Plan

### 18.1 影響度

| 対象 | Cost | 影響・維持すべき点 |
|---|---|---|
| app.py | High | HTTP、Chat、Runtime、Bridgeを段階抽出。既存URLと起動entrypointを維持 |
| index.html | Medium | Shell化し機能templateを移す。DOMとscript依存の順序に注意 |
| utilities.js | High | Navigation、Image Tools、Library、Downloaderを解体し上書きhandlerを整理 |
| Character Manager | Medium | domain処理を流用。DB/Asset依存とUI templateを抽出。LOCK/Apply保護を維持 |
| Video Prompt | Medium | 既存の観察/Plan/方言分離を流用。公開Character/Prompt interfaceに置換 |
| Prompt Library | High | DB基盤から独立し、公開Prompt ServiceとRepositoryを整理。履歴・Export互換が重要 |
| Image Tools | High | 独自Job/GPU管理を共通化。高解像度原本・mask・出力形式を維持 |
| WD14 | Low | CPU workerは流用。投入・結果・資源宣言をadapter化 |
| Bonsai Runtime | High | lock、idle、外部利用、モデル切替、process所有が横断的に影響 |
| DB | High | migration台帳・FK整合・Asset relation・最終的なChat統合。単なる接続抽出はMedium |
| Start / Stop scripts | Low（初期）/ Medium（Runtime改修時） | 初期は互換entrypointで維持。後に固定model/portと終了順を整理 |

Very Highは全面React化＋Backend交換＋DB刷新を同時実施する場合に相当し、今回の推奨には含めない。工数日数は試行移行前には断定しない。

### 18.2 Stageと通過条件

| Stage | 実施すること | 通過条件 | 差戻し方針 |
|---|---|---|---|
| 0. 基準を固定 | 承認後にGit/snapshot、DB＋Assets backup、API/画面/保存の現行契約を記録。既存テストと実画像の基準を整理 | 復元対象・原本・履歴の範囲が明確 | 変更前snapshot |
| 1. Registryと依存の入口 | 既存Featureを指すmanifest、重複/依存検証、Config/DB/Runtimeのinterfaceを定義。旧実装はadapterで呼ぶ | importで副作用なし。無効Featureでデータが消えない。manifest単体検証 | 新Registry未使用の旧経路へ |
| 2. Backend Router分離 | HTTP/Bridge/Chatを分離し、RegistryからRouter登録。共通Serviceへの引数注入で`import app`循環を解消 | 旧APIとHost/Origin/Range/上限の互換。API操作結果が一致 | 同じデータschemaで旧Routerへ切替 |
| 3. Frontend Shell / Modules | API clientとNavigationを抽出。Video等の1機能を試行し、Character、Library、Image Toolsへ順次移行。classic adapterは暫定維持 | 画面切替・戻る・未保存Prompt保持・イベント二重登録なし。新Feature追加で中央HTML/JS編集不要 | Feature単位で旧panelへ。新旧listenerを同時有効にしない |
| 4. Data / Shared Services | Repository、共通接続、migration台帳を導入。Assetの保存・参照を抽出し、既存file layoutをadapterで継続 | 編集済みPrompt、履歴、Reference、LOCK、原本hashが一致。副作用のあるschema変更は個別検証 | 追加schemaの互換性を確認。必要時backup復元＋書込み差分の救済 |
| 5. Runtime / Jobs | 既存CPU workerとImage Tools Jobを先に統合し、Vision/ChatをJob化。leaseとidle監視を統一 | 長処理中もstatus/Navigation可能。取消/再起動/競合GPU/外部利用の試験を通過 | 各operationを旧実行adapterへ戻せる間は保持。Runtime ownerは常に1つ |
| 6. 検索・Chat統合・規約の固定 | Search providerとpagination、承認されたChat DB統合、互換adapter撤去、新Feature追加試験 | DB/Assetの復元試験、Chat件数/関係一致、ダミーFeatureで中央無変更を確認 | DB統合は独立checkpoint。合格前に旧DBを削除しない |

Stage 1でUIやDBを一度に作り替えない。Stage 2でbackend依存を先に整えることで、Frontend移行中の保存先やRuntimeを安定させる。Stage 3の全Feature移行は一括リリース必須ではなく、1機能ずつ旧/新を排他的に切り替える。

Stage 4のmigration基盤はStage 5の永続Job tableの前提。Chat DB統合はJobの導入条件にはしない。既存機能を利用可能にしたまま小さく移行し、schema更新やChat統合に必要な短い停止は事前に区切る。

### 18.3 実装Phaseの必要な検証

- Character作成/改名、Original/Syntheticの保持、LOCK/USER_DEFINED保護。
- Video観察→Plan→各Target、手動編集後の保存、再読込、Bonsai OFFでの操作。
- Prompt履歴、競合編集、Export/Import後のAsset・Character関係。
- Image Toolsの原本解像度、alpha/mask、CPU/GPU実行、部分失敗。
- Runtime idleと外部利用、同時Job、開始失敗、cancel、終了後のprocess確認。
- aliasと直接loopbackの両URL、Host/Origin、静的公開範囲、Range、本文上限。
- Feature追加/disable、モデル欠落、manifest不正、依存循環、イベント重複。
- migration失敗・中断時の回復、DB/Assetを含む復元。ライブモデルを使わない契約試験を先に実施する。

## 19. Risks

| リスク | 対応 |
|---|---|
| Registryが新たな万能中央ファイルになる | Feature名ごとのifを禁止し、metadata検証と登録だけに限定 |
| Shared Serviceが巨大化する | 技術共通処理とFeature所有業務を分ける。Prompt方言やCoverageをCoreへ持ち込まない |
| ES Modulesへ変えただけでglobal依存が残る | lifecycle、root内DOM、context、禁止importを検証する |
| 遅延loadで入力が消える | Draft退避・未保存確認を移行前に規定し、画面遷移テストに含める |
| 現CSSの読込み順が崩れる | 共通style抽出、Feature scope、画面ごとの見た目確認 |
| migration/FK強化で既存dataが扱えなくなる | schemaと関係を実査しbaseline、backup、修復計画、明示適用 |
| DBだけ戻して画像/履歴が不一致になる | Assetを含むcheckpoint。履歴参照を含めた回復・回収policy |
| Job/Runtime二重管理 | 移行中も単一owner。legacy adapterが共通lease経由で実行 |
| 自動Unloadが外部利用や他Jobを切断する | lease、metrics、process所有を併用。不明なら停止しない |
| SQLiteのwriter競合 | transaction短縮、Job進捗更新の集約、bounded concurrency、索引とpagination |
| 第三者manifestによる任意コード実行 | 管理コードrootだけ登録。未承認pluginの自動実行・ネット配布を対象外にする |
| フレームワークを避けるため独自HTTP機能を作りすぎる | Router等の責務を小さく保つ。外部公開/認証/複雑な通信が必要ならFastAPI等を再評価 |
| 既存レポートの記載が現在と食い違う | 実装後の別Phaseで設計書を更新。例えば過去レポートのhosts未設定記述は後の会話で解決済みと確認されている |

## 20. Decision Points

下記はこの文書を確認した★maruが、別の実装Phaseに入る前に判断する項目。今回は選択待ちを理由に実装へ進めず、文書の提出で完了とする。

| Decision | 推奨 | 判断による影響 |
|---|---|---|
| D1. Frontend/Backendの基本方針 | vanilla JS＋ES Modules、Python継続、Feature Registry採用 | 新規必須packageなしで段階移行。React/FastAPIへの全面交換を先行しない |
| D2. 運用範囲 | 当面は現在のPC・単一ユーザー・loopback限定 | LAN/他端末共有が必要ならHTTP/認証/Runtime所有設計を先に再評価 |
| D3. 正本と変更管理 | 現projectを正本としてGit管理・backupを準備し、既存データpathを維持 | 別workspaceへ移す場合はlauncher/絶対path/Asset rootを先に決める |
| D4. DB統合 | Prompt/Characterは現共有DB、Chat統合はStage 6で別承認 | 統合時の書込み停止と復元検証が必要。初期Stageは現2DBで実行可能 |
| D5. GPU競合時の動作 | 所有runtimeの既存idle解放は継続、稼働中modelの自動切替・外部process停止は行わず待機 | 自動切替を望む場合はキュー優先度・idle判定・切替失敗時の扱いを追加設計 |
| D6. 遷移URLとDraft | 初期はhash route、未保存入力は画面切替間で保持 | 通常pathのURLや再読込後も残る自動Draft保存は追加設計 |
| D7. 実装の承認範囲 | 最初はStage 0〜2を実施し、結果確認後にStage 3以降へ | 一括移行による障害範囲を抑え、実際の移行コストを測れる |

## 21. Conclusion / 次Phaseへ渡す方針

1. 現Architectureは少数機能のローカルUIとして動くが、20〜30機能を継続追加するための境界・登録・依存規約は不足している。
2. 最大の問題はFeature追加が複数の中央ファイルと他Featureの内部へ波及すること。ファイル数を増やすだけでは解決しない。
3. 全面作り直しは不要。既存の業務処理、CPU worker、保存形式、Runtime運用をadapter越しに移行する。
4. 推奨はFeature Module＋Registry＋ES Modules＋Python Router/Service/Repository＋共通Runtime/Jobs。SQLiteを維持する。
5. 推奨案の初期移行に新規必須インストールはない。変更管理・backupと段階ごとの承認を準備する。
6. 本書承認後に別Phaseで実装する。本書の作成を実装・環境変更の承認と扱わない。

## Appendix A. 調査の根拠

行番号は今回の読取り時点。ファイルを整形・移動した後はsymbol名でも照合する。

| 根拠ファイル | 確認箇所 |
|---|---|
| `webui/app.py` | Manager 123、Chat generate 270、Handler 353、GET 408、POST 460、AliasProxy 511、main 551 |
| `webui/workbench.py` | upload 66、tag_image 152、completion 191、action 326。app逆importとManager lock |
| `webui/image_tools.py` | init 22、registry 28、submit 86、process 118。CPU/GPU workerと独自Job |
| `webui/prompt_library.py` | connect 23、init 31、write 90、save 96、search 110、import_backup 152 |
| `webui/character_manager.py` | init 33、all_for 67、prompt_relation 83、reference_job 95、analyze 272 |
| `webui/video_prompt.py` | propose 65、validate_plan 107、analyze 148、build 171、save 210 |
| `webui/prompt_assets.py` | save_with_job、library.ASSETS、Video metadata条件 |
| `webui/static/index.html` | script/link 8–18、固定Navigation 39、画面template群 |
| `webui/static/app.js` | api 2、共有stateとstatus polling |
| `webui/static/studio.js` | window.maruStudio 3、tab handler 6、Upload共通呼出 |
| `webui/static/utilities.js` | tabs 2、Image Tools/Library/Downloader、window.openMaruLibrary 54 |
| `webui/static/extensions.js` | Studio保存接続 4、Downloader handler再登録 32 |
| `webui/static/characters.js` | 公開global利用、初期一覧取得 37 |
| `webui/static/video-prompt.js` | HTML文字列 9、遅延初期化 24、他Feature連携・保存済みPlan復元 |
| `webui/static/*.css` | global selector、共通styleとFeature styleの混在 |
| `scripts/start_bonsai2*.ps1`、`stop_bonsai2*.ps1`、`release_vram.ps1` | process起動停止・固定model/port・GPU解放の運用 |
| `config/*.json`、`config/*presets/*.json` | 設定所有、保存path、CPU/GPU backend、model preset |
| `requirements-workbench.txt`とvenv package metadata | 実際の依存環境。新規packageなしの実現性 |
| 2つのSQLite実ファイル | 読取り専用のtable一覧、user_version、journal、件数、FK宣言 |

## Appendix B. 参照した公開仕様

以下は採用可否を判断するための一次資料。ローカル実装の評価はAppendix Aのコード調査に基づく。

- ES Modulesのscope・import/export・遅延読込み・HTTP/MIME条件: [MDN JavaScript modules](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules)
- 現HTTPサーバーの機能と運用上の適用範囲: [Python 3.12 http.server](https://docs.python.org/3.12/library/http.server.html)
- WALとwriter競合: [SQLite Write-Ahead Logging](https://www.sqlite.org/wal.html)
- HTTP層を将来置換する場合のRouter分離: [FastAPI Bigger Applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/)

この文書は「上記frameworkを導入した」という記録ではない。全て設計判断のための参照である。

## Stage 0〜2 実装状況 — 2026-09-24

- Stage 0: 外部snapshot、SQLite backup、ローカルGit baseline、主要機能の移行前試験を実施。
- Stage 1: 7 FeatureのJSON manifest、検証・依存解決・障害隔離、enabled override、metadata API。
- Stage 2: app.pyを5行へ。HTTP/Range/Alias、Chat Service/Repository、既存Runtime、feature routes、bootstrapを分離。import app循環を除去。
- 調整: Registry検証失敗はユーザーの今回の指示を優先し、Core全体を止めず不正Featureと必須依存先を隔離する。
- 物理配置: backendはwebui/backend、Feature manifest/routerはproject直下features。既存業務moduleはそのまま。
- 既存CPU worker、他Feature内部import、classic JSは互換負債として記録。新規Featureの依存規約とは区別する。
- 仮Featureの実HTTP試験で中央コード無変更を確認。恒久的なtest Featureは配備していない。
- DB schema/Asset配置は維持。共通永続Jobs、Runtime lease、Frontend ES Modulesは今回実装していない。
- **ここで停止。Stage 3開始には★maruの追加承認が必要。**

試験範囲と制限、backup/rollbackはARCHITECTURE_MIGRATION_STAGE_0_2.md参照。

## Stage 3 実装結果 — 2026-09-24

★maruのStage 3指示に基づき、native ES Modules / Frontend Shell / Registry Navigation / hash router / lifecycle / memory Draftを実装。Videoを専用pilotページで先に検証し、Character → Library → Image Tools/Downloader → Studio/WD14 → Chatの順で展開した。pilotページは正式index切替後に除去。

全7 Featureにfrontend/entry.js・view.html・style.cssを配置。新規Featureはmanifest＋frontend（backend契約上は空routesのentryも必要）で登録でき、中央HTML/Navigation/HTTP routingにFeature固有追加は不要。UIライブラリ、npm、bundler、TypeScriptは導入していない。

実ブラウザ20往復、仮Feature追加、意図的import失敗、Video disabled、直接URL・Back/Forward・Refresh、CPU画像処理・WD14、Chat Auto Load、Auto Unloadを検証した。Frontend契約と静的配信の自動テストを追加。詳細な数値・残課題はStage 3 reportを参照。

Stage 4のBackend Feature service/repository分割は未着手。Stage 3のレビューを受けた後、別途承認により開始する。Frontendの機能別controller内に残る密な旧コードとCSSの未使用rule整理は将来の小規模保守対象であり、中央依存の再導入は認めない。


## Stage 4 実績追記 — 2026-09-24

この追記がStage 4の実施状態を更新する。上記の将来案・調査時点の行番号は履歴として残す。

Stage 4完了。共通DB policy、Prompt/Character/Chat/Asset Repository、owner別公開Service、中央Migration Runner、既存schema baseline、Asset登録/resolve/failure状態、storage root ID、共通Upload policy、Feature-owned Configを実装。旧データを全面変換せず、旧schemaとpathを維持した。Character→Library connection利用とFeature間直接内部importを解消。Chatは別DB。

新Featureの独自table・Asset・Config fixtureは、app.py／中央DB接続コードを変更せず追加できた。FTS/RAG/Vector、Chat統合、永続Job Queue、Runtime lease、GPU scheduler、Model Registryには着手していない。

検証: Stage 4 isolated tests 17、既存Registry 11、Video 6、Frontend Python 4 / Node 6、Character、Utilities、旧Library import/export、Downloader mock/Range、実Studio/WD14/Vision、Auto Load/Unload、Aliasおよび7 Feature UI。既存11テーブル全行完全一致、既存データファイル468件hash一致。詳細は `ARCHITECTURE_MIGRATION_STAGE_4.md`。

Stage 5は開始可能。ただし今回の実装作業はStage 4で停止する。Stage 5では既存Job JSON／Image output／Downloader streamingと共通Asset確定の境界を統合し、Runtime lease/永続Job基盤を実装する。画像生成モデルを追加する承認は含まれない。


## Stage 5実装反映（2026-09-24）

承認済みStage 5を完了。永続Job、bounded CPU/I/O/GPU worker、Runtime Lease、保守的GPU admission、Cancel/Recovery、Asset finalize、summary telemetryを実装した。Jobs/Runtimeのmanifest/ES Modulesを追加し、中央index.htmlの変更はない。
実Workbenchの停止/再起動、外部llama idle延長と解放、実Chat/Vision/WD14、ブラウザー移動・再読込復元、既存545ファイル/全業務行の保持を確認。詳細と制限はARCHITECTURE_MIGRATION_STAGE_5.md。Stage 6は追加承認前に開始しない。


## Architecture Migration Stage 6 — 2026-09-24（最新状態）

Stage 0〜5承認後、Stage 6を実装・検証。これ以前の「未着手」「Chat別DB」は各時点の履歴であり、現在の状態はこの節とARCHITECTURE.mdが優先する。

Search ProviderとGlobal Search、Prompt/Character/Chatのbounded SQL・pagination、Chat共有DB統合、Markdown ArchiveのSource/Chunk/FTS5/差分Index、Bonsai引用付き回答、Job/Lease連携を実装した。旧Chat 29件・56 messagesを全列/ID/順序を保ちコピーし、新規QA会話は共有DBだけに保存する。旧DBはread-onlyで残す。

指定先 C:\Users\maruk\Documents\ai_doc は空。30件の内部Chatと別フォルダーの合成Markdownで基盤を検証した。実資料での検索品質は未評価。文章embeddingは未構成、追加package/model/vector DBなし。

12件のStage 6隔離試験、既存Job 19・Data 17・Registry 11・Frontend Python 4 / Node 7・Video 6、Character/Library/Utilities/Downloader模擬試験、実Bonsai RAG/Chat/Vision/WD14、全11画面の表示を確認。既存業務行・755データファイルを保持し、FK違反0。詳細な制限・互換adapter分類・独立Chat rollbackはARCHITECTURE_MIGRATION_STAGE_6.md。

Stage 0〜6の承認範囲は完了。LegacyServiceの業務実装移設、巨大データの索引性能、実Archive品質評価、ローカルVectorは残る保守課題。Workflow Library / Model Registry / ComfyUI Workflow Analyzer / Generation QA / Multi Captionには進んでいない。
