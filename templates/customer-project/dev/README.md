# dev/ — 開発の機体だけの設定

開発の機体で、この案件を動かすための設定を置きます。**機体へは配りません**（`setup_customer.sh` は `config/` だけを配る）。

雛形から作った Repository は新しい形（`recipes/case.yaml` がある。`MirumeAI/.github#721`）で始まり、開発の機体の設定は、見本 `machines/dev.example.yaml` を案件のフォルダの `config/<機体の記号>.yaml`（この Repository の外）に写して書きます（`machines/README.md`）。製品のパッケージの起動の命令（`serve`）は、レシピとその設定から組んだ案件の設定を `MIRUME_DEV_CONFIG` で渡し、ここを読みません。下の置き場は、前の形の起動（撮像側の開発の設定を直に `MIRUME_DEV_CONFIG` に渡す形）の物です。

```
dev/config/gdm-inspection-engine/<案件の名前>.json   撮像側の開発の設定（MIRUME_DEV_CONFIG に、このファイルの絶対の道を渡す）
```

- ファイルの名前（拡張子を除く）は案件の名前にします（Core が案件を引く鍵）
- 置き場の名前は、撮像側の `v0.10.0` からの新しい名前です。前の名前 `dev/config/image-acquisition/` は使いません（混入の検査が止める。`config/README.md` と同じ）
- 混入の検査が `config/` と同じに照らします。`dev/config/` に置けるのは上のファイルと説明の `.md` だけです
- `MIRUME_DEV_CONFIG` は開発の機体だけで使います（据え付けた機体の起動は `INSPECTION_CONFIG`）
- 開発の機体でも、起動の土台が読む門番の設定の元（設定の置き場所の直下の `gdm_guard_policy.json`。Git の外）は、人が `config/gdm-inspection-engine/gdm_guard_policy.json` の見本から作って置きます。`dev/` には置きません（`config/README.md` の「門番の設定の見本」）

## 置かないもの

- 出荷・据え付けに使う設定（`config/` に置く）
- `deploy/`・`versions.yaml`・`release/`・`deployment/` から `dev/` と `MIRUME_DEV_CONFIG` を指す書き方（検査が断る）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体、Credential、パスワード、ライセンスファイル、ほかの案件の値

正本: `MirumeAI/development-docs` の `03_customer_development/customer_isolation_check.md`（S4・S6）
