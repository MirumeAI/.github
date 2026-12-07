# evaluation/ — 評価の結果と、値を選んだ記録

同じデータで測った結果と、この案件で値を選んだ記録（仮の置き場）を置きます。測ったデータの版（manifest の sha256・ファイルの数・大きさ）を必ず書きます。

## 置かないもの

- 毎回変わるデータでの結果（比べられない）
- 画像・Dataset・モデルの本体、データの manifest そのもの、データの置き場の実際の道（データの置き場に置く。ここには ID・ファイルの数・大きさ・manifest の sha256 だけを書く）
- 顧客データ（画像を含む）・個人情報・機密契約資料・秘密・資格情報・ライセンスファイル（`*.lic`）・Model Weight（この案件の物も置かない）
- 機体とその中の機器（カメラなど）の IP・製造番号（この案件の物も。機体は、配置と検証の記録と同じ中立の機体の記号で書く。記号と実物の対応は `deploy/README.md`）
- ほかの案件の値

上の 3 つ（顧客データなど・機体の IP と製造番号・ほかの案件の値）は混入の検査が照らさないので、`evaluation/` を変える Pull Request で Reviewer B が見ます。

正本: `MirumeAI/development-docs` の `03_customer_development/data_and_models.md` と `customer_specific_development.md` の「顧客 Repository での開発」
