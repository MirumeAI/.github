# tests/ — この案件の試験

| 置くもの | 流し方 |
|---|---|
| `product/` | 製品のパッケージの、Core を使わない試験。この Repository の検査（`.github/workflows/basic-checks.yml` の `product` の job）が流す。手元では `python3 -m unittest discover -s tests/product`（PyYAML が要る） |
| `mutation_table.py` | 変異の表（守りを 1 つ壊すと、その守りの試験が落ちることを確かめる行）。この Repository の検査は流さない。手元で、正本（`MirumeAI/.github`）の clone の道具で流す（下の「変異の表」） |

`product/` には、どの案件にも当てはまる守り（製品のパッケージと試しの道具のコード〔`experiments/`〕が Core の内部を import しない・`doctor` が Core を読み込まない・`pyproject.toml` に Core の名前を書かない・`doctor` が動く・起動の命令と組み立て器が土台と部品を呼ぶ・ずれを直す命令が部品を呼び、名指しの製品だけを開発の機体で上書きする・組める版の範囲・門番の設定の見本の形・門番の設定の元と見本の照らし）があります。外さずに足していきます。

## Core の版を直に書かない

試験には、`versions.yaml` で選んだ Core の版を直に書きません。選んだ版が要る試験は、`versions.yaml` と範囲の表（`src/case_package/cores.py` の `RANGES`）から読みます（MirumeAI/development-docs#1192 の 2026-12-20 の利用者の決定 3a。前は選び直しのたびに試験の版の字を直していた）。範囲の照らしの試験の例の版のような、試験が作った値はこの外です。範囲の決まり（下限は選んだ版と同じ MAJOR.MINOR の「.0」、上限は次の 2 つ目の数）は `product/test_doctor.py` が照らします。

## 変異の表

通っている試験が、守りを何も確かめていないことがあります。守りを足した・直した Pull Request では、その守りを壊す行を `mutation_table.py` に足し、変異を手で書く代わりに道具で流します。道具と変異の確かめの仕組みは写さず、正本の clone から流します（`MirumeAI/.github#446`）。

```
<案件の試験の依存を入れた python> <.github の clone>/scripts/ci/case_mutation.py --repo <この Repository の作業ツリー>
<同じ python> <.github の clone>/scripts/ci/case_mutation.py --repo <この Repository の作業ツリー> --list   # 表を照らすだけ
```

- 行の形は Core の変異の表と同じ `(説明, 壊すファイル, 置換前, 置換後, 落ちるべき試験)` です。書き方は `mutation_table.py` の頭の説明にあります
- 道具は表を実行せず、字と括弧のデータとして読みます。壊すのは一時の写しの上だけで、この Repository は書き換えません
- 合格で、commit していない変更が無いときだけ、道具が記録の行（head・行の数・表の sha256）を出します
- 説明に顧客の名前と値を書きません（道具の出力と Pull Request の本文に出ます）

## Core の部品は偽物に置き換える

起動の命令と組み立て器が呼ぶ Core の部品（撮像側の起動の土台と組み立ての部品）は、同じ口の小さな偽物（`product/core_fakes.py`）に置き換え、案件の分（製品の宣言・差し込みの口・案件だけの照らし）だけを照らします。部品そのものの振る舞いは Core の試験に任せます。本物の Core と組んだ確かめは、組を進めて起こし直すときの止める前の照らし（`<案件の名前> serve --check`）で行います（2026-12-18 の利用者の決定 3。`MirumeAI/development-docs#1032`。正本は development-docs の `03_customer_development/customer_specific_development.md` の「案件の試験と Core」）。

- 偽物は試験のコードなので、Core の内部を import せず、Core のコードを写しません。持つのは、骨組みが使う名前と口の形だけです
- 案件が土台と部品のほかの口を使うときは、偽物に同じ形で足します。Core の版を上げて口が変わったら、同じ Pull Request で偽物も直します
- 検査の `product` の job に Core の配布物を入れる形と、Core の要らない試験だけを残す形は採りません（同じ決定 3）

## 置かないもの

- Core の機能そのものの試験（Core 側に置く）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体

試験のために作った小さなダミー（作り物の小さな画像・最小の設定など。顧客の物と、実際に撮った物とそれから作った物〔切り出し・縮小・加工〕を含まない）は置いてよい（正本は development-docs の `05_security/secrets_and_data.md` の「GitHub に置いてよいもの」）。
