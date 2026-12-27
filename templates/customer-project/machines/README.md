# machines/ — 機体の設定

機体ごとの値（`<機体の記号>.yaml`。カメラの個体・付け方・通信の相手・ポート・作業ルート）を置きます。雛形から作った Repository は新しい形で始まり、ここには開発の機体の設定の見本 `dev.example.yaml`（`kind: dev`。値は入っていない）があります（`MirumeAI/.github#721`。`MirumeAI/development-docs#630` の C5）。組み立て器（`src/case_package/assembly.py`）が、レシピ（`recipes/`）と 1 つの機体の設定から Core が読む設定を作ります。

## 開発の機体の設定を作る

開発の機体の設定は、見本を案件のフォルダの `config/<機体の記号>.yaml`（この Repository の外。Git に入れない）に写し、空の所と `/path/to/` の所を、その機体の値で書きます（機体の記号・作業ルート・重みの置き場・ポートなど）。手順の正本は development-docs の `04_environment/visual_inspection_setup.md` の §6 です。

```bash
cd <案件のフォルダ>
cp customer-<案件の名前>/machines/dev.example.yaml config/<機体の記号>.yaml
```

## 置くもの

- 据え付けた機体（`kind: installed`）と顧客に見せる機体（`kind: shown`）の `<機体の記号>.yaml`（配置の計画で作る。カメラの IP と製造番号・PLC の宛先などの値は、同じ Pull Request で `customer-profile.yaml` の宣言にも書く）
- 開発の機体の設定の見本 `dev.example.yaml`（値を入れない。IP と製造番号を書かず、道は `/path/to/` の形。デモの宣言〔`profile.demo`〕は値によらず書かない）
- 説明の `.md`

## 置かないもの

- 開発の機体の設定（`kind: dev`。見本のほかは Git の外に置く。ここに置くと、起動の命令と混入の検査が止まる）
- 案件の値（`recipes/` のレシピに書く。機体の設定の `profile` に書けるのは、正本の「機体だけの鍵」「機体で上書きできる鍵」と、開発の機体の「開発の機体だけが書ける鍵」だけ）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体、Credential、パスワード、ライセンスファイル、ほかの案件の値

形の正本: `MirumeAI/development-docs` の `03_customer_development/recipes_and_machines.md`（「machines/<機体の記号>.yaml」と「開発の機体の守り」）
