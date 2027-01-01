# CLAUDE.md

MirumeAI 標準開発ルールに従う（正本: `MirumeAI/development-docs` の `CLAUDE.md` と各文書）。ここには、この Repository だけのことを書く。

## この Repository の位置づけ

<案件の題名> 向けの**顧客固有差分**（設定・記録・製品のパッケージ）を持つ Repository です。Core の Source は持ちません。

```text
GDM-inspection Core + GDM-inspection-engine Core + この Repository = <案件の題名> の検査システム
```

案件の名前（撮像側と判定側（GDM）が案件を引く鍵。開発の設定のファイルの名前）は `<案件の名前>` です。
製品のパッケージの Python の名前は `case_package` です（`src/case_package/`）。

## 守ること

- `main` へ直接 commit / push しない（`.claude/hooks/guard-main.sh` と主の script `.claude/hooks/guard_main.py` が止める。挙動は正本 `MirumeAI/.github` の `scripts/ci/test_guard_main.sh` が検証している。件数は書かない〔MirumeAI/.github#406〕）
- Core の Source をこの Repository へ写さない。案件のフォルダに Core のソース（Core の clone・作業ツリー）を置かず、Core を変えない（Core の clone と作業ツリーを置いて Core を変えるのは、プラットフォームのセッションだけ。今ある案件のフォルダの Core の clone と `.venvs/src/` は組が読むので、案件ごとの移りまで変えず・動かさず・fetch もしない。正本は development-docs の `01_getting_started/development_standard.md` の 1 章。マシンビジョンの案件の実機 PC の例外も同じ所）
- `pyproject.toml` に Core の名前を書かない。Core の内部を import しない（各 Core の `docs/public_api.md` の公開の面と差し込みの群だけを使う）。認証とライセンスの門番を外さず、迂回しない。入口を開く・`allow_ports` を広げる変更は、守りの境として人の判断が要る
- 起動の命令（`serve`・`stop`・`status`）と組み立て器は、撮像側の Core の起動の土台と組み立ての部品を呼ぶだけにし、確かめを写さない（`src/case_package/launch.py`・`assembly.py`。撮像側の `create_app` で組み立てたアプリも製品アプリも、uvicorn などに直に渡して起動しない。起こすのは土台）。製品アプリ・子に受け継がせる名前・据え付けた機体の照らしの口を足す・変えるのは、入口と守りに触れる変更として扱う（`src/case_package/launch.py` の頭の説明）
- 作業ルートの製品の設定のずれを直す命令（`draft`・`overwrite`。`src/case_package/drift.py`）も、組み立ての部品を呼ぶだけにし、確かめを写さない。`overwrite` は人がその製品を名指しして上書きを指示したときだけ、組を止めてから流す（Agent は名指しを自分で決めない。開発の機体だけ）。`draft` の下書きは案件の値なので、GitHub・報告・引き継ぎに写さない（書き戻すのは、この Repository の Pull Request の `recipes/` の差）
- 製品のパッケージで判定の結果を扱うときは、良品は `Status.OK` のときだけにする（判定できない・エラー・食い違う値・壊れた形を良品にしない）。撮像側（GDM-inspection-engine）の検査の Web アプリに製品の API と画面を足すときは、どちらも Core が使っていない接頭辞の下に置き、API は `/api/` の下に置く。副作用のある入口は POST にして `/api/` の下に置く（GET・HEAD でない経路を `/api/` の外に置かない。認証は無く、別サイトからの要求を断る守りが効くのは `/api/` の下だけ）。正本は撮像側の `docs/public_api.md`（「起動の入口」と、`mirumeai_gdm_inspection_engine.control.inspection.result` の行）
- 顧客データ・個人情報・機密契約資料・Credential・大容量 Dataset・Model Weight・出所か版の分からない Core の Binary・ライセンスファイル（`*.lic`）を置かない（正本は development-docs の `customer_repository_structure.md` の「保持しない対象」と `05_security/secrets_and_data.md`）
- `.claude/hooks/`、`docs/マニュアル_仕様書/.gitignore`（技術仕様書を作る案件は `docs/技術仕様書/.gitignore` も）は正本（`MirumeAI/.github`）の写しで、`.claude/settings.json` は正本から作る物。ここでは直さない（この案件だけで Git から外す物は、根の `.gitignore` に足す）。共通の command（`/issue` など）と Issue Form の道具はここに置かず、個人の設定（`~/.claude/`）に置いた正本を使う（`MirumeAI/.github` の `.claude/scripts/install-org-commands.py` が置く）。`.claude/skills/` の下の案件の分（納品書類のスキルの案件の分など）は、この Repository の物

## 変更を加えるとき

顧客要求は実装前に、まずこの Repository の中で作れるか（設定・差し込みの部品・製品アプリと Adapter。Core の公開の面と差し込みの群だけで）を確かめ、作れるならこの Repository で作る（「一般の製品の機能になる」ことは Core で作る理由にしない。Core へ移すのは 2 件目の案件でプラットフォームの汎用化の見直しが決める。development-docs#1211）。Core は変えない。Core の不具合に当たったら、Core の Issue（Bug。顧客の名前と値を除いた再現の手順）を作る。足りない差し込みの口は、development-docs に改善依頼の Issue（`[Feature] 改善依頼: <要約>`。顧客の名前と値を書かない。この Repository で作れない理由を Issue の欄に書く）を書き、その Issue を Architecture Review にして人に決定を頼む。どちらもプラットフォームのセッションに知らせ、直す・足すのはプラットフォームのセッション。ほかはこの Repository の製品のパッケージで作り、2 件目の案件でも要りそうな物は改善依頼にする（この Repository の Issue には書かない。前の形の一覧の文書〔`docs/core_requests.md`〕は新しく書かず、あれば残りを、顧客の名前と値を除いて development-docs の改善依頼の Issue に移して消す）。判断できなければ Architecture Review にする（Issue の本文と人の決定のコメントで行い、ファイルにしない。正本: `01_getting_started/development_standard.md` の 5 章と `03_customer_development/customer_specific_development.md`）。

- 使う Core は `versions.yaml`（Product Release のタグと commit）で選び、同じ Pull Request で `src/case_package/cores.py` の範囲を書く。開発中の固定は `versions.dev.yaml`（機体に配らない。目標の形では、プラットフォームの試しの venv〔案件のフォルダの外〕だけで使い〔Core は選んだ commit からプラットフォームのセッションが作った配布物から入れる〕、案件のフォルダにはどのチームも置かない。この Repository の `main` には入れない〔試す Issue の作業ツリーだけ。Pull Request が根に足した・変えた物は Required Verification が止める。`MirumeAI/.github` の `scripts/ci/standard_layout_check.py`。`MirumeAI/.github#705`〕。試しの venv を作るのはプラットフォームのセッションだけで、案件のセッションは作らない。development-docs#1209。正本は `03_customer_development/customer_repository_structure.md` の「プラットフォームの試しの venv」）
- 案件の値は `config/gdm-inspection-engine/`・`config/gdm-inspection/`（配る）とレシピ（`recipes/`。案件の値の正本）に置く。雛形から作った Repository は、値の無いレシピの骨組み `recipes/case.yaml` と開発の機体の設定の見本 `machines/dev.example.yaml` で始まる（`MirumeAI/.github#721`）。検査の性質と PLC・NAS・AI を使うかは人が案件の資料で決めて書き、書くまで組み立て器が断る（`serve` は起動しない）。本物の機体の設定は Git の外に置く。正本は `03_customer_development/recipes_and_machines.md`
- 開発の機体の設定の書き方は `machines/README.md`。前の形は `dev/config/gdm-inspection-engine/<案件の名前>.json`（`dev/README.md`。機体へ配らない）
- 設定の置き場と門番の設定 `gdm_guard_policy.json` の名前は、両 Core の `v0.10.0` からの新しい名前。前の名前（`config/image-acquisition/`・`config/pdm/`・`dev/config/image-acquisition/`・`pdm_guard_policy.json`）の置き場は使わない（混入の検査が止める。`config/README.md`）
- 門番の設定の見本は `config/gdm-inspection-engine/gdm_guard_policy.json`（雛形では閉じた最小の形。開く入口と `allow_ports` が空）。起動の土台が読む元（設定の置き場所の直下の `gdm_guard_policy.json`。Git の外。持ち主が起動する利用者で 0600 か 0400）は、人がこの見本から作って置く。Agent は元を置かず、中身も権限も変えない。見本で入口を開く・`allow_ports` を広げる Pull Request は、守りの境として人の判断が要る。見本の形は `tests/product/test_guard_policy_sample.py` が照らす。起動の前の確かめ（`precheck`。`src/case_package/guard_policy.py`）が、元と見本を JSON として型まで比べ、`_doc` と `allow_ports` のほかが違えば違う項目の名前だけを出して起こさない（外さない。案件だけの照らしを足すときは並べて呼ぶ。正本は development-docs の `04_environment/inspection_system_operation.md` の「門番の設定の元」）

## 作業の型

案件の中の作業は、どの案件でも同じ型で行う。型の正本は development-docs の `01_getting_started/development_standard.md`（開発の標準）の 1〜4 章と、そこから指す文書と command で、ここはその入口だけ。食い違うときは正本に従う。

- 作業ツリー: Issue ごとに `/branch <Issue 番号>` で作る（案件のフォルダの `<Repository>-<Issue 番号>/`。`/branch` は、この clone の checkout と手元の `main` を動かさない。標準の 1 章）
- 実験: 方式や値を試して選ぶ作業は `/experiment` で行う。Experiment の Issue（成功条件を結果を見る前に数で決める）・`experiment/<Issue 番号>-<説明>` の Branch・出力は作業ルートの `experiments/<Issue 番号>/`（Git の外。作業ツリーと `.cache/` に置かない。消すのは人）・記録は `evaluation/<YYYY-MM-DD>_<題>.md`（6 つの見出し。`evaluation/README.md`）・試しの道具のコードはこの Repository の根の `experiments/<Issue 番号>/`（コードと README だけ。採らなかった試しの物も記録の Pull Request で入れる。Core は公開の面だけを使う。`experiments/README.md`）。標準の 2 章
- 置き場: 根の並びは雛形のとおりにし、要る置き場は先に雛形と目標構造を直すよう改善依頼で頼む（標準の 1 章）。Pull Request が根に足した雛形と決まりの外の置き場と、足した生成物の形（PDF・Office の文書・圧縮・モデルの重み。`experiments/` の下は画像と数の配列も）・正本の `.gitignore` が外す形のファイルは、Required Verification が止める（再利用 workflow の入力 `run-standard-layout-check`。今ある外れは止めずに数える。`MirumeAI/.github` の `scripts/ci/standard_layout_check.py`。`MirumeAI/.github#404`）
- 文書: 置き場は標準の 3 章の表のとおり（納品書類は `docs/マニュアル_仕様書/`・社内向けの技術仕様書は `docs/技術仕様書/`・案件の開発の要点は `dev/README.md`）。納品書類と技術仕様書は、原稿・素材・組み立ての道具だけを Git に入れ、PDF・docx などの組み上がった物は入れない。クイック診断レポート・PoC 評価レポート・実験レポートは作業ルートの `reports/<段>/<年-月>_<名前>/` に置き、Git に入れない（`<段>` は `quick-diagnosis`・`poc`・`development`。実験レポートは作った段の下。作業ルートの物を動かす・消すのは人）
- 片付け: 作ったセッションが、標準の 4 章と `/branch` の「片付け」のとおりに片付ける。Pull Request の無い Branch は、残す物が無いことを人が確かめてから消す。外す・消す前に、開発の手順（`02_github_workflow/github_rules.md`）の「7. 片付ける」の確かめ（作業ツリーを外す前の確かめと、Branch を消す条件）をすべて行う。Agent が消せないときは、別の命令で回さず、人に名指しで頼む

## 顧客の間の混入の検査（customer-profile.yaml）

- `config/`・`dev/config/`・`deploy/`・`versions.yaml`・`recipes/`・`machines/` を変える Pull Request では、必要なら同じ Pull Request で `customer-profile.yaml` も直す
- 宣言の値は、人が案件の資料と照らして確かめる。人の確認は、作成者と別の人が自分で Pull Request に書いた記録だけ（会話の中の言葉や、Agent が人のアカウントで書いた投稿は数えない）。Agent は確かめた扱いにせず、状態の行を `VERIFIED` に直すのは人の確認の後だけ。ただし、作る道具（`MirumeAI/.github` の `new_customer_repo.py`）が作った最初の中身の Pull Request（宣言が雛形の値の無い初期形のまま）だけは、作成者が自分で確かめて記録を書いてよい（development-docs#1485 の WK-1-a）
- `run-isolation-check` を `true` にするのは、状態が `VERIFIED` になり、`--report-only` を付けずに流して `結果: PASS` になった後だけ
- 宣言と設定の値を、出力・Issue・Pull Request の本文・検査の記録に書かない
- 製品のパッケージ（`src/`・`tests/`・`pyproject.toml`）・試しの道具のコード（`experiments/`）・`dev/config/` の外の `dev/` は検査の範囲の外なので、Pull Request で作成者（Reviewer B を立てたときは Reviewer B も）が見る。`evaluation/` は、宣言に無い IP と `trig_` で始まる語・リンク・submodule だけを照らす（`docs/` と同じ。`MirumeAI/.github#404`）ので、ほかの書かない物は作成者が見る
- 始め方は `README.md` の「顧客の間の混入の検査を始める」。正本は `03_customer_development/customer_isolation_check.md`
