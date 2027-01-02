# tests/ — この案件の試験

| 置くもの | 流し方 |
|---|---|
| `product/` | 製品のパッケージの、Core の本体を使わない試験。この Repository の検査が流す（約束の配布物のある版を選ぶまでは `.github/workflows/basic-checks.yml` の `product` の job、選んだ後は再利用 workflow の製品の job）。手元では `python3 -m unittest discover -s tests/product`（PyYAML が要る。約束の配布物のある版を選んだら、その約束の配布物も。下の「Core の部品は偽物に置き換える」） |
| `mutation_table.py` | 変異の表（守りを 1 つ壊すと、その守りの試験が落ちることを確かめる行）。この Repository の検査は流さない。手元で、正本（`MirumeAI/.github`）の clone の道具で流す（下の「変異の表」） |

`product/` には、どの案件にも当てはまる守り（製品のパッケージと試しの道具のコード〔`experiments/`〕が Core の内部を import しない・`doctor` が Core を読み込まない・`pyproject.toml` に Core の名前を書かない・`doctor` が動く・起動の命令と組み立て器が土台と部品を呼ぶ・レシピの骨組みのまま（人が決めて書く値が空）では組み立てない・ずれを直す命令が部品を呼び、名指しの製品だけを開発の機体で上書きする・組める版の範囲・門番の設定の見本の形・門番の設定の元と見本の照らし・偽物の出どころの選び方と、選んだ版の約束の配布物との照らし・製品の画面が両 Core の公開の HTTP と製品の口だけを呼ぶ）があります。外さずに足していきます。

## Core の版を直に書かない

試験には、`versions.yaml` で選んだ Core の版を直に書きません。選んだ版が要る試験は、`versions.yaml` と範囲の表（`src/case_package/cores.py` の `RANGES`）から読みます（MirumeAI/development-docs#1192 の 2026-12-20 の利用者の決定 3a。前は選び直しのたびに試験の版の字を直していた）。範囲の照らしの試験の例の版のような、試験が作った値はこの外です。範囲の決まり（下限は選んだ版と同じ MAJOR.MINOR の「.0」。ある PATCH の直しに頼るときだけ、同じ MAJOR.MINOR の中で選んだ版まで上げてよい。上限は次の 2 つ目の数）は `product/test_doctor.py` が照らします。撮像側の下限は、骨組みが頼る版（`src/case_package/cores.py` の `BASE_SINCE`。PATCH の直しに頼る形で `0.28.1`）より前にしない（`product/test_launch.py` が照らす）。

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

起動の命令と組み立て器が呼ぶ Core の部品（撮像側の起動の土台と組み立ての部品）は偽物に置き換え、案件の分（製品の宣言・差し込みの口・案件だけの照らし）だけを照らします。部品そのものの振る舞いは Core の試験に任せます。本物の Core と組んだ確かめは、組を進めて起こし直すときの止める前の照らし（`<案件の名前> serve --check`）で行います（2026-12-18 の利用者の決定 3。`MirumeAI/development-docs#1032`。正本は development-docs の `03_customer_development/customer_specific_development.md` の「案件の試験と Core」）。

偽物の出どころは、`product/core_testing.py` が `versions.yaml` で決めます（`MirumeAI/.github#648` の 2026-12-25 の利用者の決定 58）。試験は `core_testing` の `installed()` と型を使い、出どころを直に読みません。

| `versions.yaml` | 偽物 | 流す所 |
|---|---|---|
| 撮像側に約束の配布物のある版（`v0.25.0` から）を選んだ | その版の撮像側の約束の配布物の偽物（`testing`。Core が本体と同じ版で配る物で、名前・欄・既定・鍵の表が本物と同じ） | 再利用 workflow の製品の job（下の「製品の試験を約束の配布物で流す」） |
| 未選択か、約束の配布物の無い前の版 | 雛形の偽物（`product/core_fakes.py`。Core の内部を import せず、Core のコードを写さない。骨組みが使う名前と口の形だけを持つ） | この Repository の workflow の `product` の job |

- 約束の配布物のある版を選んだのに、選んだ Core の約束の配布物が入っていなければ、試験は雛形の偽物に戻さずに落ちます（約束の配布物で照らす試験を、雛形の偽物で通さない）。入っている約束の配布物の版が `versions.yaml` と違うとき・選んでいない約束の配布物が入っているときも落ちます（`product/test_contract.py`）
- 約束の配布物で流すときは、ほかに、Core の内部を読まない試験の公開の面の表（`product/test_no_core_import.py` の `PUBLIC`）が選んだ版の公開の名前の中か、選んだ版の組み立て器に渡す物が判定の venv の python（`AssembleRequest.ai_python`。撮像側 `v0.28.0` から。上書きの命令が渡す）を持つか、部品の名指しの宣言（`src/case_package/assembly.py` の `PARTS`）の鍵を選んだ版の組み立てが受けるかも照らします
- 名指しの鍵の照らし（`product/test_contract.py` の `designation_problems`。`MirumeAI/.github#699`）: 鍵は名指しの鍵の形にします。受けの表（`DESIGNATIONS`）に無い鍵は、判定の venv に問う版では判定側で足した群の鍵として受けます（撮像側の受けの表の写しを待たずに名指しできる。照らすのは `serve`・`overwrite` の組み立てが判定の venv に問うた表で、どちらの表にも無い鍵はそこで断られます）。問わない前の版では、受けの表の鍵だけを受けます
- 雛形の偽物で流す間は、案件が土台と部品のほかの口を使うときに偽物に同じ形で足し、Core の版を上げて口が変わったら同じ Pull Request で偽物も直します。`product/core_fakes.py` は全部の案件が移るまで残します（2 つ先の MINOR 以上で外す。`MirumeAI/development-docs#1242` の A3 の決まり）
- 検査の `product` の段に Core の本体（重い依存を含む配布物）を入れる形と、Core の要らない試験だけを残す形は採りません（決定 3。2026-12-22 の利用者の決定 2-a で、本体と同じ版の軽い約束の配布物だけを入れる形に改めた）

### 製品の試験を約束の配布物で流す

約束の配布物のある版（両 Core の `v0.25.0` から。外観検査の Core は、`MirumeAI/.github#765` から Python 3.12 の `v0.26.0` 以上だけを道具が入れます）を選ぶ Pull Request で、次をまとめて変えます（`MirumeAI/.github#648` の 2026-12-25 の利用者の決定 58）。workflow を変えるので、人の判断が要る変更として扱います。

1. `versions.yaml` の選んだ各 Core の節に `sha256sums_sha256`（Core の記録 `releases/vX.Y.Z.json` から写す）を書く。無いと版の記録の照らしが落ちる
2. `.github/workflows/basic-checks.yml` の `product` の job を外し、`checks` の `with` に、注にある `run-product-tests: true` と `product-python-version` と `python-version`（どちらも選んだ束の `release.json` の `build.python` の X.Y。外観検査の Core は 3.12。`python-version` は `checks` の job の構文と依存の宣言漏れの照らしの版で、束と違うと 3.11 からの標準の部品〔`tomllib` など〕を宣言の無い依存として落とす。`MirumeAI/.github#819`）を足す。正本の検査の道具が、案件のフォルダの `wheelhouse/` の束を `sha256sums_sha256` から照らし、両 Core の約束の配布物と撮像側の束の Web の lock の依存を入れて、再利用 workflow の製品の job で `tests/product/` を流す（束が無い・照らせない・Python が束と違うときは落ちる。GitHub Actions では渡す物が無いので落ちる）
3. 外観検査の Core（`v0.26.0` から 3.12）を選んだら、`pyproject.toml` の `requires-python` と `src/case_package/cli.py` の `MIN_PYTHON` も 3.12 にする（雛形の Core を選ぶ前の既定 3.10 は、マシンビジョンの Core の版）
4. 試験のコードは変えない（`product/core_testing.py` が `versions.yaml` を読んで、約束の配布物の偽物に替える）。雛形の前に作った案件は、雛形の `product/core_testing.py` と `product/test_contract.py` を写し（公開の HTTP の表のある版〔両 Core の `v0.27.0` から〕を選ぶときは `product/test_screen_calls.py` も写して `SPACES` を書き）、試験の `core_fakes` の読み込みを `core_testing` に替える。群に部品を登録した案件は、部品の形を照らす試験を足す（下の「約束の配布物で部品の形を照らす」）

再利用 workflow の製品の job は、試験をこの Repository の根で流し、正本（`MirumeAI/.github`）の checkout の根の道を環境変数 `MIRUMEAI_DOT_GITHUB` で渡します（`MirumeAI/.github#795`）。正本を読む試験（開発の venv の道具 `dev/make_venvs.py` と製品のパッケージの名前を照らす試験など）は、この環境変数で読みます（手元で流すときは `.github` の clone の根を渡す）。

- `tests/product/` のほかの案件の試験（`dev/` の道具の試験など）も同じ環境（約束の配布物と依存を入れた venv）で流すときは、`checks` の `with` に `product-extra-test-dirs`（この Repository の根からの相対の置き場。空白で区切って複数。例: `dev/tests`）を足す。置き場ごとに `python -m unittest discover -s <置き場> -p 'test_*.py' -v` を、製品の試験の後に流します。既定は空で、流しません
- `..` の段・頭の `/`・頭の `-`・空の段（`//` と終わりの `/`）・制御の字を含む値と、置き場の無い値は、段が断って落とします。案件の workflow に試験の job を残していたときは、同じ Pull Request で外す（守りの検査の workflow を変えるので、人の判断が要る変更）

### 約束の配布物を手元で入れる

手元で流すときは、案件の試験の venv（選んだ束の `release.json` の `build.python` と同じ版の Python。PyYAML を入れた物）に、選んだ版の両 Core の Product Release の束の `contract/` の wheel を、束の `SHA256SUMS` と照らしてから index を使わずに入れます（`pip install --no-index --no-deps <wheel>`）。約束の配布物の照らしのうち依存の要る物（製品の画面と API の照らしの fastapi と starlette など）を流すときは、撮像側の束の Web の lock（`requirements-web.lock`）の依存も、同じ形で束の `wheelhouse/` から入れます。案件の製品のコードは、動く時に約束の配布物を読みません（試験だけで使う。`pyproject.toml` の依存にも書かない）。変異の表の道具を流す python（上の「変異の表」の「案件の試験の依存を入れた python」）も、この venv にします。

### 製品の画面が呼ぶ口を照らす

製品の画面が呼んでよいのは、自分が載る Core の公開の HTTP・自分の製品の口・もう一方の Core の公開の HTTP（判定側へは門番を通す）だけです（両 Core の `docs/public_api.md` の「呼んでよい口」。`MirumeAI/development-docs#1329` の決定 59-7-a）。`product/test_screen_calls.py` が、製品のパッケージ（`src/` の下）の画面のファイル（HTML・JS）に書いた道を、選んだ版の約束の配布物の `check_screen_calls`（両 Core の `http`。両 Core の `v0.27.0` から）で照らします（`MirumeAI/.github#736`）。

- 照らす表は、公開の HTTP の表のある版を選んだ Core の表の和です。片方だけ選んだら、その Core の表だけで照らします。どちらも選ぶまでは照らす相手がありません
- 製品の画面と API の足す関数で経路を足したら、同じ Pull Request で、足した経路の名前の範囲（`/api/<名前>` など）を `product/test_screen_calls.py` の `SPACES` に足します（Core の名前の範囲・門番の範囲・根は、照らしが断ります）
- 照らしは推し量りです（拾うのは引用符で囲んだ道と、それを置いた定数に道を足した形だけで、組み立てた道と答えが返す URL は見ない）。外れたときは、Core の内部の口を呼ばない形に直します。公開の面に無い口が要るときは、改善依頼にします

### 約束の配布物で部品の形を照らす

差し込みの群に部品を登録したら（`pyproject.toml` の entry points と `src/case_package/assembly.py` の `PARTS`）、同じ Pull Request で、その部品を選んだ版の約束の配布物の照らしで照らす試験を `product/` に足します（約束の配布物のある版を選んでから。雛形の偽物では照らせない）。約束の配布物は `core_testing.contract(<versions.yaml の Core の節の鍵>, <モジュール>)` で読み、名前を import の文に書きません（依存の宣言漏れの検査が、製品のパッケージの依存に無い名前として数えるため）。使えるのは、選んだ版の各 Core の `docs/public_api.md` の「約束の配布物」の表にある物だけです（版で増える）。

- 撮像側（`gdm_inspection_engine`）: 製品の画面と API の足す関数は `web_extension` の `check_web_extension`、カメラの部品は `cameras` の `check_camera_part`（部品のモジュールは `testing.installed(forget=…)` の中で読む）、結果の受け手の部品は `receivers` の `check_receiver_part`、画面の差分 `screens.ui` は `screens` の `check_screens`
- 判定側（`gdm_inspection`）: 製品の画面と API は `check_web_extension`、切り出しの方式は `check_extract_method`、判定の後の規則は `check_post_rule`、面の判定器は `check_face_judge`、追加の照合は `check_extra_check`、画面の差分 `screens.gdm` は `check_case_screens`（判定側の偽の `case_parts` と偽の ctx は `testing`）

## 置かないもの

- Core の機能そのものの試験（Core 側に置く）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体

試験のために作った小さなダミー（作り物の小さな画像・最小の設定など。顧客の物と、実際に撮った物とそれから作った物〔切り出し・縮小・加工〕を含まない）は置いてよい（正本は development-docs の `05_security/secrets_and_data.md` の「GitHub に置いてよいもの」）。
