# tests/ — この案件の試験

| 置くもの | 流し方 |
|---|---|
| `product/` | 製品のパッケージの、Core を使わない試験。この Repository の検査（`.github/workflows/basic-checks.yml` の `product` の job）が流す。手元では `python3 -m unittest discover -s tests/product`（PyYAML が要る） |

`product/` には、どの案件にも当てはまる守り（Core の内部を import しない・`doctor` が Core を読み込まない・`pyproject.toml` に Core の名前を書かない・`doctor` が動く・起動の命令と組み立て器が土台と部品を呼ぶ・組める版の範囲）があります。外さずに足していきます。

## Core の部品は偽物に置き換える

起動の命令と組み立て器が呼ぶ Core の部品（撮像側の起動の土台と組み立ての部品）は、同じ口の小さな偽物（`product/core_fakes.py`）に置き換え、案件の分（製品の宣言・差し込みの口・案件だけの照らし）だけを照らします。部品そのものの振る舞いは Core の試験に任せます。本物の Core と組んだ確かめは、組を進めて起こし直すときの止める前の照らし（`<案件の名前> serve --check`）で行います（2026-12-18 の利用者の決定 3。`MirumeAI/development-docs#1032`。正本は development-docs の `03_customer_development/customer_specific_development.md` の「案件の試験と Core」）。

- 偽物は試験のコードなので、Core の内部を import せず、Core のコードを写しません。持つのは、骨組みが使う名前と口の形だけです
- 案件が土台と部品のほかの口を使うときは、偽物に同じ形で足します。Core の版を上げて口が変わったら、同じ Pull Request で偽物も直します
- 検査の `product` の job に Core の配布物を入れる形と、Core の要らない試験だけを残す形は採りません（同じ決定 3）

## 置かないもの

- Core の機能そのものの試験（Core 側に置く）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体

試験のために作った小さなダミー（作り物の小さな画像・最小の設定など。顧客の物と、実際に撮った物とそれから作った物〔切り出し・縮小・加工〕を含まない）は置いてよい（正本は development-docs の `05_security/secrets_and_data.md` の「GitHub に置いてよいもの」）。
