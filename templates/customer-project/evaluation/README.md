# evaluation/ — 評価の記録

この案件で方式や値を試して選んだ記録を置きます。型の正本は `MirumeAI/development-docs` の `01_getting_started/development_standard.md` の 2 章です。

## 進め方

共通の command `/experiment <Issue 番号>` が、次の順に案内し、作業ツリー・出力の置き場・記録の骨組みを作り、記録の形を確かめます（道具は `MirumeAI/.github` の `.claude/scripts/work-setup.py`。各自の個人の設定に置きます）。

1. この Repository に Experiment の Issue を作り（結果記録先には 3 の記録のファイルを書く）、Branch を `experiment/<Issue 番号>-<説明>` にします
2. 数値・図・途中の重みなどの出力は、作業ルートの `experiments/<Issue 番号>/` に置きます（Git の外。消すのは人）。作業ツリーと `.cache/` には置きません。試しの道具のコードは、この Repository の根の `experiments/<Issue 番号>/` に置き、採らなかった試しの物も記録の Pull Request で入れます（`experiments/README.md`）
3. 記録は `evaluation/<YYYY-MM-DD>_<題>.md` に、下の 6 つの見出しをこの順で書きます。採らなかった結果も残します
4. 採用した物は、まずこの Repository（製品のパッケージ・案件の値）に入れます。2 件目の案件でも要りそうな物は、development-docs に改善依頼の Issue（`[Feature] 改善依頼: <要約>`。顧客の名前と値を書かない）を書きます

## 記録の見出し

| 見出し | 書くこと |
|---|---|
| `## 目的` | 何を決めるための評価か |
| `## データの版` | Dataset の ID・ファイルの数と大きさ・manifest の sha256 |
| `## 条件` | Baseline と変えたこと・固定したモデルの版・評価の条件 |
| `## 結果` | 評価指標の数と、成功条件との比べ |
| `## 結論` | 採用・不採用・続ける |
| `## 次` | 次にすること |

## 置かないもの

- 毎回変わるデータでの結果（比べられない）
- 画像・Dataset・モデルの本体、データの manifest そのもの・ファイルの一覧、データの置き場の実際の道（データは ID と sha256 で指す）
- 実験の出力（数値・図・途中の重み。作業ルートの `experiments/<Issue 番号>/` に置く）
- 顧客データ（画像を含む）・個人情報・機密契約資料・秘密・資格情報・ライセンスファイル（`*.lic`）・Model Weight（この案件の物も置かない）
- 機体とその中の機器（カメラなど）の IP・製造番号（この案件の物も。機体は、配置と検証の記録と同じ中立の機体の記号で書く。記号と実物の対応は `deploy/README.md`）
- ほかの案件の値

記録の型（名前・見出しの並びと中身・データの版・結論の値と、書かない物の一部）は、Required Verification が Pull Request の足した・変えたファイルに照らします（再利用 workflow の入力 `run-evaluation-record-check`。既定で照らす。変えていない記録は照らさない）（`MirumeAI/.github` の `scripts/ci/evaluation_record_check.py`。照らしは `/experiment` の道具と同じ）。この置き場のファイルは、この README のほかは全部、記録として照らします。

混入の検査（混入の照合を有効にした後。根の `customer-profile.yaml` と照らす）は、この置き場のファイルの中の、宣言に無い IP と `trig_` で始まる語・リンク・submodule を照らします（`MirumeAI/.github#404`）。上の顧客データなど・製造番号・ほかの案件の値の多くは照らせないので、`evaluation/` を変える Pull Request で作成者（Reviewer B を立てたときは Reviewer B も）が見ます。

正本: `MirumeAI/development-docs` の `01_getting_started/development_standard.md` の 2 章、`03_customer_development/data_and_models.md` と `customer_specific_development.md` の「顧客 Repository での開発」
