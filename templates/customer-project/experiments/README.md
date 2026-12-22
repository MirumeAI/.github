# experiments/ — 試しの道具のコード

この案件の試し（Experiment）で使った道具のコードを置きます。型の正本は `MirumeAI/development-docs` の `01_getting_started/development_standard.md` の 2 章です（置き場は `MirumeAI/development-docs#1214` の 2026-12-22 の利用者の決定 1-a・2-a）。

## 置くもの

- その Experiment の道具のコード（Python は `.py`）と、その説明の `README.md`。Experiment の Issue の番号の dir（`experiments/<Issue 番号>/`）ごとに置きます
- 採らなかった試しのコードも、記録の Pull Request（`evaluation/` の記録を入れる Pull Request）で一緒に入れます。記録の `## 条件` と同じ commit に残るので、後から同じ結果を出し直せます

## 出力と記録とのつながり

- 数値・図・途中の重み・ログ・データの manifest などの出力は、作業ルートの `experiments/<Issue 番号>/` に置きます（Git の外。消すのは人）。作業ツリーと `.cache/` には置きません。作業ルートの道は手元の道（名前に案件が出る）なので、コードに書かず、引数などで渡します
- 記録は `evaluation/<YYYY-MM-DD>_<題>.md` です（`evaluation/README.md`）。この置き場・出力の置き場・記録は、Experiment の Issue の番号でつながります。記録の `## 条件` には、使った道具のコードをこの置き場の道で書きます
- 試しで採用した物は、まず製品のパッケージ（`src/`）と案件の値（`config/`）に入れます。この置き場は据え付けの一式の既定の並びに入らない（機体へ配らない）ので、製品のパッケージから読み込みません

## Core は公開の面だけを使う

Core は入れた版の公開の面だけを使い、内部を直に import しません（各 Core の `docs/public_api.md`）。認証とライセンスの門番を外さず、迂回しません。

- 製品のパッケージと同じく、`tests/product/test_no_core_import.py` がこの置き場の `.py` を照らします（下の dir も。名前を後から決めて読み込む形〔`importlib`・`sys.path` など〕も同じに断る）。受ける公開の面の表は `EXPERIMENT_FACES` で、始めは製品のパッケージと同じ撮像側の 2 つ（`product_launch`・`recipe_assembly`）です
- ほかの公開の面（判定側の `docs/public_api.md` の「Python の部品」の `mirumeai_gdm_inspection.runtime` など）を使うときは、使う Pull Request で、そこにある名前だけを表に足し、表の試験も一緒に直します
- 試しのコードが読み込む Core の venv の物（Core の名前と、Core の venv にある部品）は、依存の宣言漏れの検査（`import_check.py`）も照らします。製品のパッケージの依存（`pyproject.toml`）には足さず、根の `.ci-imports-allow` に理由つきで書きます

## 置かないもの

- 実験の出力（数値・図・途中の重み・ログ。作業ルートの `experiments/<Issue 番号>/` に置く）
- 画像・Dataset・モデルの本体、データの manifest そのもの・ファイルの一覧、データの置き場の実際の道（データは ID と sha256 で指す）
- notebook（`.ipynb`。出力〔画像を含む〕を中に持ち、上の試験も照らさない）
- 案件の値の一覧（設定・製品などの値を並べて写した物）
- 顧客データ（画像を含む）・個人情報・機密契約資料・秘密・資格情報・ライセンスファイル（`*.lic`）・Model Weight（この案件の物も置かない）
- 機体とその中の機器（カメラなど）の IP・製造番号（この案件の物も）
- ほかの案件の値

Pull Request がこの置き場に足した生成物の形（PDF・Office の文書・圧縮・モデルの重みと、この置き場の下だけは画像〔`.png`・`.jpg`・`.bmp`・`.tif` など〕と数の配列〔`.npy`・`.npz`〕も）と、正本の `.gitignore` が外す形のファイルは、Required Verification が止めます（再利用 workflow の入力 `run-standard-layout-check`。`MirumeAI/.github` の `scripts/ci/standard_layout_check.py`。画像と数の配列は 2026-12-22 の利用者の決定 3-a。`MirumeAI/.github#586`）。ログ・表の形（CSV など）のファイルはその検査が止めず、混入の検査もこの置き場を照らさないので、`experiments/` を変える Pull Request で作成者（Reviewer B を立てたときは Reviewer B も）が見ます。

正本: `MirumeAI/development-docs` の `01_getting_started/development_standard.md` の 2 章、`03_customer_development/customer_repository_structure.md`、`03_customer_development/customer_specific_development.md` の「顧客 Repository での開発」
