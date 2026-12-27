# recipes/ — レシピ

案件の値の正本です（`case.yaml`・`products/<製品の名前>.yaml`）。雛形から作った Repository は新しい形で始まり、`case.yaml` は値の無い骨組みです（案件の名前だけを Repository の名前から作った。`MirumeAI/.github#721`。`MirumeAI/development-docs#630` の C5）。組み立て器（`src/case_package/assembly.py`）が、レシピと 1 つの機体の設定（`machines/`）から Core が読む設定を作ります。

## 始め方

- `case.yaml` の骨組みに、検査の性質（`profile.flow` か `profile.inspection` のどちらか一方）と、PLC・NAS・AI を使うか（`profile.plc`・`profile.nas`・`profile.ai` の `enabled`。`true` か `false`）を書きます。Core はこれらの既定を持たず、値は人が案件の資料で決めます（推測しない）。書くまで、組み立て器（`check_case`）が止まり、起動の命令（`serve`）は起動しません。混入の検査も照らせずに止まります
- `profile` には、ほかに Core の既定から変える物だけを書きます（カメラの役・撮像・面など。書ける鍵の形は撮像側の `configs/README.md` の案件の設定）
- 書いた値は、同じ Pull Request で `customer-profile.yaml` の宣言にも書きます（`case.name` は `project.profiles` に。根の `README.md` の「顧客の間の混入の検査を始める」）
- `case.name` は Core が案件を引く鍵なので、変えません

## 置くもの

- `case.yaml`（案件に 1 つの値）
- `products/<製品の名前>.yaml`（製品ごとの値。見本帳方式で判定する案件。製品の名前は宣言の `products` に書く）
- 説明の `.md`

## 置かないもの

- 機体の値（カメラの個体・PLC の宛先・置き場の道。`machines/` の機体の設定に書く）・開発の機体だけが書ける鍵・組み立て器が組む鍵・レシピに書かない鍵（書くと、組み立て器も混入の検査も止まる）
- `case.yaml` の書き違い（`case.yml` など。混入の検査が止まる）
- 秘密・資格情報・顧客データ、ほかの案件の値
- Core のコードと、複数案件で使う共通の判定ロジック（製品のパッケージ `src/` に作り、2 件目の案件でも要りそうなら development-docs に改善依頼の Issue〔`[Feature] 改善依頼: <要約>`。顧客の名前と値を書かない〕を書く。Core へ移すのはプラットフォームのセッション）

面ごとに判定する流れ（教師あり・形の統計）の面ごとの設定は、レシピに書かず、`config/` の置き場に置きます（正本の「面ごとに判定する流れの設定」）。

形の正本: `MirumeAI/development-docs` の `03_customer_development/recipes_and_machines.md`
