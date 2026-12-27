# config/ — 機体へ配る設定

Core の据え付け手順（撮像側の `setup_customer.sh`）が機体へ配る設定を置きます。

雛形から作った Repository は新しい形（`recipes/case.yaml` がある。`MirumeAI/.github#721`）で始まります。新しい形では、撮像側の案件の設定（カメラ・PLC・面・検査の性質と、`plc`・`nas`・`ai` の `enabled`）はレシピ（`recipes/`）と機体の設定（`machines/`）に書き、組み立て器が組みます。ここに置くのは、門番の設定の見本（下の「門番の設定の見本」）と、面ごとに判定する流れ（教師あり・形の統計）の面ごとの設定（新しい形でも、この置き場が正本。development-docs の `03_customer_development/recipes_and_machines.md` の「面ごとに判定する流れの設定」）です。

```
config/gdm-inspection-engine/   撮像・判定側（カメラ、PLC、面、検査範囲、除外領域。門番の設定は gdm_guard_policy.json）
config/gdm-inspection/          学習・評価側
```

置き場と門番の設定のファイルの名前は、両 Core の `v0.10.0` からの新しい名前です（それより前の版の Core は前の名前だけを読む）。ここに置くのは、`versions.yaml` で両 Core の `v0.10.0` からの版を選んでからです（前の版を選んだままでは、Core がこの置き場を読まず、配りません）。前の名前（`config/image-acquisition/`・`config/pdm/`・`pdm_guard_policy.json`）は使いません（PDM→GDM の名前替えの間に受けた前の名前の置き場は、`MirumeAI/development-docs#687` の段 6 で外した。前の名前の置き場があると混入の検査が止まり、撮像側の置き場の前の名前の門番の設定は決まりの外のファイル。`dev/config/` の置き場も同じ）。

前の形の撮像側の主の設定には、検査の性質（`inspection` か `flow`）と `plc`・`nas`・`ai` の `enabled` を必ず書きます（新しい形ではレシピに書く）。設定を変えたら、同じ Pull Request で `customer-profile.yaml` も直します。

## 門番の設定の見本

`gdm-inspection-engine/gdm_guard_policy.json` は、門番の設定の見本です（Git で追い、レビューと案件の試験を通る物）。

- 撮像側の起動の土台は、設定の置き場所の直下の門番の設定の元 `gdm_guard_policy.json`（Git の外。持ち主が起動する利用者で 0600 か 0400）が無いと起こしません。元は、人がこの見本から作って置きます。Agent は元を置かず、中身も権限も変えません
- 雛形の見本は閉じた最小の形です（開く入口の並びと `allow_ports` が空。名指ししていない入口はすべて管理者専用になり、別ポートからの呼び出しも許さない）。例外は、撮像側の `v0.28.0` からの GDM の画面の共通の部品の道（`/ui-common` とその下）だけで、門番は、門番の設定に書かなくても、ログインした人ならどの役でも読める道として扱います（認証なしの範囲には入れない。それより前の版の撮像側では、ほかの入口と同じに管理者専用。正本は撮像側の `docs/public_api.md` の「起動の入口」）。入口を開く・`allow_ports` を広げる変更は、守りの境として人の判断が要ります。見本を変えたら、人が同じ中身で元も置き直します
- 書式の正本は撮像側の `configs/gdm_guard_policy.example.json` です。形は `tests/product/test_guard_policy_sample.py` が照らします
- 起動の前の確かめ（`src/case_package/guard_policy.py`）が、元と見本を JSON として型まで比べ（`true` と `1`、`1` と `1.0` を同じと見ない）、`_doc` と `allow_ports`（機体ごとの値）のほかが違えば、違う項目の名前だけを出して起こしません（撮像側の起動の土台は元の形を照らしますが、見本とは比べないため）

正本: `MirumeAI/development-docs` の `04_environment/inspection_system_operation.md` の「門番の設定の元」

## 置かないもの

- 開発の機体だけの設定（`dev/` に置く）
- Core の Source、Credential、ライセンスファイル、パスワード

照らし方の正本: `MirumeAI/development-docs` の `03_customer_development/customer_isolation_check.md`
