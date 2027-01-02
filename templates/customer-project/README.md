# <案件の題名>

<案件の題名> の案件だけの差分（設定・記録・製品のパッケージ）を持つ Repository です。Private にし、内容を Public な場所へ写しません。

## 目的

この案件のシステムを、全案件で共通の Core と組み合わせて作ります。Core は一般の機能だけを持ち、この案件だけの値・記録・製品のパッケージはここに置きます。案件ごとの違いを Core に入れないことで、どの案件も同じ Core を使い、Core の直しが全案件に届くようにしています。決まりの正本は `MirumeAI/development-docs` の `03_customer_development/` です。

## 仕組み

組み合わせる Core は事業ごとに変わります。この Repository は外観検査システムの形です。

```
GDM-inspection Core + GDM-inspection-engine Core + この Repository = 顧客検査システム
```

| 部分 | 役目 |
|---|---|
| GDM-inspection（前の名前 PDM） | Platform・Web の画面・システム管理・製品と検査の管理 |
| GDM-inspection-engine（前の名前 Image-Acquisition-PDM） | カメラの撮像・検査の実行・判定処理・機器との連携 |
| この Repository | 案件の設定と記録、Core の公開の面と差し込みの群だけを使う製品のパッケージ |

使う Core の版は `versions.yaml`（Product Release のタグと commit）で選びます。形の版 3 で、Core の節の鍵は `gdm_inspection_engine`（撮像側）・`gdm_inspection`（GDM）です（PDM→GDM の名前替えの間に受けた、前の鍵 `image_acquisition_pdm`・`pdm` の形の版 2 は外しました。書くと正本の道具が止まります。`MirumeAI/.github#281`）。製品のパッケージは Core の wheel と組み、Core の名前を `pyproject.toml` に書きません。

### Core の置き方

案件のフォルダに Core のソース（Core の clone・作業ツリー）を置きません。Core の clone と作業ツリーは、プラットフォームのセッションが共通ルールの clone の隣に置き、Core を変えるのはプラットフォームのセッションだけです（2026-12-15 の利用者の決定。development-docs の `01_getting_started/development_standard.md` の 1 章）。今ある案件のフォルダの Core の clone（この Repository の隣の `GDM-inspection/`・`GDM-inspection-engine/`。この Repository の根の同じ名前と、前の名前の作業コピーの `PDM/`・`Image-Acquisition-PDM/` は `.gitignore` 済み。道具は前の名前の clone を読みません）は、組が読むので、案件ごとの移りまで変えず・動かさず・fetch もしません。製品のパッケージの入れ方の正本は `recipes_and_machines.md` の「製品のパッケージの入れ方」です。

## 構成

| 場所 | 何のためか |
|---|---|
| `customer-profile.yaml` | 顧客の間の混入の検査の宣言 |
| `versions.yaml` | 出荷に使う Core の組合せ（開発中の固定の `versions.dev.yaml` は、プラットフォームの試しの venv で試す Issue の作業ツリーだけに置く。この Repository の `main` に入れず、機体に配らない。根に足すと検査が止める。例外と正本は development-docs の `customer_specific_development.md` の「開発中の固定」） |
| `pyproject.toml`・`src/case_package/` | 製品のパッケージ（命令 `doctor`、撮像側の Core の起動の土台を呼ぶ起動の命令 `serve`・`stop`・`status`〔`launch.py`〕、組み立ての部品を呼ぶ組み立て器〔`assembly.py`〕と、作業ルートの製品の設定のずれを直す命令 `draft`・`overwrite`〔`drift.py`〕、組める Core の版の範囲 `cores.py`） |
| `tests/product/`・`tests/mutation_table.py` | Core の本体を使わない試験（Core の起動の土台と組み立ての部品は偽物に置き換える。約束の配布物のある版を選んだら、その版の両 Core の約束の配布物の偽物と照らしで流し、選ぶまでは雛形の偽物で流す）と、守りを壊して試験が落ちるかを確かめる変異の表（正本の clone の道具で流す。`tests/README.md`） |
| `config/` | 案件の設定のうち、レシピの外に置く物（門番の設定の見本と、面ごとに判定する流れの面ごとの設定。カメラ・PLC・面などの案件の値はレシピに書く。中の `README.md`） |
| `dev/` | 開発の機体だけの設定（機体へ配らない） |
| `recipes/`・`machines/` | レシピ（案件の値の正本）と機体の設定（新しい形。雛形から作った Repository は、値の無いレシピの骨組み `recipes/case.yaml` と、開発の機体の設定の見本 `machines/dev.example.yaml` で始まる。`MirumeAI/.github#721`。中の `README.md`） |
| `deploy/` | 起動・配置の設定と、機体の記号の対応表 |
| `evaluation/`・`experiments/`・`requirements/`・`acceptance/`・`release/`・`deployment/`・`validation/` | 評価と値を選んだ記録と、試しの道具のコード（`experiments/<Issue 番号>/`。採らなかった試しの物も記録の Pull Request で入れる。出力は作業ルートの同じ名前の置き場で Git の外。Core は公開の面だけを使い、`tests/product/` の試験が照らす。中の `README.md`）、顧客要求と検査仕様・受入の記録、System Release・配置・検証の記録 |
| `docs/マニュアル_仕様書/` | 納品書類（仕様書・操作マニュアルなど）の作業場所。顧客の画像・完成版・Office の資料は Git に入れない（`.gitignore` は正本の写し）。作り方は中の `README.md`。社内向けの技術仕様書を作る案件は、ほかに `docs/技術仕様書/` を置き、md・py だけを通す（`素材/images/` の下は README だけ）`.gitignore` を正本から写す（雛形には無い） |
| `.claude/`・`.github/workflows/` | `.claude/` は正本（`MirumeAI/.github`）の写し（ガードの入口と主の script。ガードの回帰テストと検査の道具は写さず、正本の検査と共通の検査が正本から流す）と正本から作る `settings.json` で、ここでは直さない（`.claude/skills/` の下の案件の分は案件の物。共通の command は置かず、個人の設定に置いた正本を使う）。`.github/workflows/` は共通の検査を呼ぶ workflow で、写しの同期の外（案件が中の注釈のとおりに直す。人の判断が要る） |

Core の Source とその写しと、出所か版の分からない Core の Binary（配布物を含む）、顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体（試験用の小さなダミーは `tests/README.md`）、個人情報・機密契約資料、データの manifest そのものとデータの置き場の実際の道、ライセンスファイル（`*.lic`）・資格情報（パスワードを含む）は置きません（正本は development-docs の `customer_repository_structure.md` の「保持しない対象」と `05_security/secrets_and_data.md`。各フォルダの README に、置く物と置かない物があります）。

## 始め方

1. 使う Core を決めたら、`versions.yaml` に Product Release のタグと commit を書き、同じ Pull Request で `src/case_package/cores.py` の範囲を書く（撮像側は、起動の土台と組み立ての部品の口と守りがそろった版〔`cores.py` の `BASE_SINCE`〕から）。約束の配布物のある版（両 Core の `v0.25.0` から）を選ぶときは、同じ Pull Request で、各 Core の節に `sha256sums_sha256` を書き、製品の試験を約束の配布物で流す形に移す（`.github/workflows/basic-checks.yml` の `product` の job を外し、`checks` に入力 `run-product-tests` と `product-python-version` と `python-version`〔どちらも選んだ束の Python の版〕を足す。`tests/product/` のほかの試験〔`dev/` の道具の試験など〕も同じ環境で流すときは、入力 `product-extra-test-dirs` も足す。人の判断が要る変更。手順は `tests/README.md` の「製品の試験を約束の配布物で流す」）
2. レシピの骨組み（`recipes/case.yaml`）に、人が案件の資料で決めた値（検査の性質と、PLC・NAS・AI を使うか。ほかは Core の既定から変える物だけ）を書き、同じ Pull Request で宣言にも書いて、混入の検査を始める（`recipes/README.md` と下の「顧客の間の混入の検査を始める」）。開発の機体の設定は、見本 `machines/dev.example.yaml` を案件のフォルダの `config/<機体の記号>.yaml`（Git の外）に写して書く（`machines/README.md`。手順の正本は development-docs の `04_environment/visual_inspection_setup.md` の §6）
3. 製品のパッケージを、Web と判定の venv の依存を変えない形で入れ（正本は `recipes_and_machines.md` の「製品のパッケージの入れ方」）、`<案件の名前> doctor` で確かめる。起動の命令 `serve`・`stop`・`status` と組み立て器は、撮像側の Core の起動の土台と組み立ての部品を呼ぶ骨組みです（`src/case_package/launch.py`・`assembly.py` の頭の説明。形と守りの正本は撮像側の `docs/public_api.md`）。レシピの骨組みに人が決めて書く値を書くまで、`serve` は組み立て器（`check_case`）が止まり、起動しません。作業ルートの製品の設定がレシピとずれたときは、`draft`（作業ルートの値からレシピの下書きを出す。読むだけ）で書き戻すか、`overwrite`（人が名指しした製品だけをレシピの値で上書きし、控えを残す。開発の機体だけ。`--check` は見るだけ。`serve` と同じ判定の venv〔`--venvs`〕に判定側の表を問わせる）で直します（`src/case_package/drift.py` の頭の説明。手順の正本は development-docs の `04_environment/inspection_system_operation.md` の「組を進めて起こし直す」）

### 顧客の間の混入の検査を始める

`customer-profile.yaml` は値の無い初期形で始まり、混入の照合（`.github/workflows/basic-checks.yml` の `run-isolation-check`）は `false` です。設定（レシピと機体の設定）と一緒に宣言を書き、作成者と別の人が値を案件の資料と照らして確かめてから有効にします（Agent は確かめた扱いにしない。宣言を変えた Pull Request は、人が値を確かめるまで merge しない）。値を Issue・Pull Request の本文・検査の記録に書かず、所見（`NG`）を消すために確かめずに宣言へ値を足しません。順の正本は development-docs の `customer_isolation_check.md` の「有効にする順」、宣言の書き方は `MirumeAI/.github` の `scripts/ci/README.md` の「顧客の間の混入の検査」です。

## 詳しい文書

- この Repository は `MirumeAI/.github` の `scripts/ci/new_customer_repo.py` で作りました（作り方は `customer_repository_structure.md`）
- 決まりの正本: development-docs の `03_customer_development/`（並びは `customer_repository_structure.md`、レシピと機体の設定は `recipes_and_machines.md`、混入の検査は `customer_isolation_check.md`。この README の書式は `02_github_workflow/github_rules.md` の「README の書式」）
