# config/ — 機体へ配る設定

Core の据え付け手順（撮像側の `setup_customer.sh`）が機体へ配る設定を置きます。

```
config/gdm-inspection-engine/   撮像・判定側（カメラ、PLC、面、検査範囲、除外領域。門番の設定は gdm_guard_policy.json）
config/gdm-inspection/          学習・評価側
```

置き場と門番の設定のファイルの名前は、両 Core の `v0.10.0` からの新しい名前です（それより前の版の Core は前の名前だけを読む）。前の名前（`config/image-acquisition/`・`config/pdm/`・`pdm_guard_policy.json`）は、今ある案件が移る間だけ読みます。新しい名前と混ぜて置きません（撮像側の配る道具と混入の検査が止まる。`dev/config/` の置き場も同じ形の名前にそろえる。`MirumeAI/development-docs#687`）。

検査の性質（`inspection` か `flow`）と `plc`・`nas`・`ai` の `enabled` は必ず書きます。設定を変えたら、同じ Pull Request で `customer-profile.yaml` も直します。

## 置かないもの

- 開発の機体だけの設定（`dev/` に置く）
- Core の Source、Credential、ライセンスファイル、パスワード

照らし方の正本: `MirumeAI/development-docs` の `03_customer_development/customer_isolation_check.md`
