# release/ — System Release の記録

現場へ投入できる組合せを、1 ファイル 1 版で記録します。

```
release/<System Release ID>.yaml     例: PJxxx-R2026.10.1.yaml
```

- Core の版は `versions.yaml` を参照します（写さない）。Model・設定・Dataset・実行環境・ハードウェアを合わせたものが System Release です
- 製品のパッケージ（`product_package`: 名前・版・wheel の sha256）を載せ、使ったレシピと機体の設定の commit は `inspection.config_commit` に書きます。製品のパッケージのある System Release を配った配置の記録には、ずれの記録（`recipe_drift`）を書きます（新しい形〔`recipes/case.yaml` がある〕の書き方。雛形から作った Repository は新しい形で始まる。`MirumeAI/.github#721`。正本の「新しい形の System Release」。記録の検査が照らす）
- その版で顧客に渡した納品書類は、任意の節（`delivered_documents`: 文書の名前・版・渡した zip の sha256）に書けます。値は人が測り、人が Pull Request の Branch に commit します（正本の「渡した納品書類」）

## 置かないもの

- データの manifest そのものと、データの置き場の実際の道（版か ID・ファイルの数・大きさ・manifest の sha256 で書く）
- 渡した zip の置き場の道（開発サーバ・人の PC・渡した先）
- `versions.dev.yaml`・`dev/`・`MIRUME_DEV_CONFIG` を指す書き方

形式の正本: `MirumeAI/development-docs` の `03_customer_development/release_and_deployment.md`
