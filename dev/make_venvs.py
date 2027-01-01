#!/usr/bin/env python3
"""開発の機体で、 案件のフォルダの `.venvs/` に開発の venv を作る。

案件に依らない共通の道具（正本は MirumeAI/.github の同じ道。 MirumeAI/.github#237・MirumeAI/development-docs#549 の決定
A・D）。 **案件の Repository へ写さず、 正本の clone から `--repo <案件の Repository>` を付けて流す**（道具の版は正本の
`main` に合わせて動く。 MirumeAI/.github#406・MirumeAI/development-docs#966 の決定 4。 写しを消すまでは、 写しの根を
案件の Repository として読む）。 **機体へは配らない**（開発の機体だけの道具。
`deploy/`・`versions.yaml`・System Release から指さない。 据え付けた機体と顧客に見せる機体の venv は、 据え付けの道具
`deploy/bundle/install_venvs.py` が束から入れる）。

決まりの正本は MirumeAI/development-docs の `03_customer_development/customer_repository_structure.md`（「入れ方」・
「プラットフォームの試しの venv」・「移る間」と案件のフォルダの表）と `recipes_and_machines.md`（「製品のパッケージの入れ方」）: 組の venv
は、 移る間は Core を今ある開発の版の commit の作業ツリーから editable で入れ（作業ツリーは新しく作らない。 下の決定 6-A）、 移った
組（--release。 目標構造の「移る順」の 4）は versions.yaml の Release の版の Core を配布物から editable でなく入れる（下の「組の venv を
配布物から入れる」）。 プラットフォームの試しの venv は Core を配布物から editable でなく入れる（下の「プラットフォームの試しの venv」）。 製品の
パッケージは依存を入れない形で入れる。 Core を名前で index から取らない。 入れた後に、 各 venv が lock のままかを確かめる。

案件に依る所は、 案件の Repository（`--repo` の clone か作業ツリー。 無ければ、 この道具を置いた木）の根の `pyproject.toml` から読む
（read_declaration。 決定 D）:
  [project].name                          製品のパッケージの配布物の名前。 `-` を `_` にした物が Python の名前（`python -I -m
                                          <Python の名前> doctor` で Core の版の範囲を照らす。 製品のパッケージに `__main__.py`
                                          が要る）。 版は `src/<Python の名前>/__init__.py` の `__version__`
  [project.optional-dependencies]         名前の全部が、 判定の venv で依存が満たされることを照らす extra（部品の依存。 この
                                          道具は入れない。 製品のパッケージは依存なしで入れ、 PDM の配布物から入った物で満たす）
  [project.entry-points."mirumeai_gdm_inspection.*"]（PARTS_GROUP）
  [project.entry-points."mirumeai_gdm_inspection_engine.*"]（ENGINE_PARTS_GROUP。 MirumeAI/.github#803）
                                          PDM（判定側）と撮像側の差し込みの群ごとの、 製品のパッケージが登録する名前と入口
                                          （撮像側の群は撮像側の公開の面 `docs/public_api.md` の「差し込みの群」。 群の名前は
                                          表で持たず、 頭と名前の形で照らす。 頭は `.` まで含めた字で区別する〔撮像側の頭は、
                                          `.` を外した判定側の頭で始まる〕）。 venv の記録の、 2 つの頭で始まる群の登録が
                                          宣言と違えば（宣言に無い群の登録・宣言が無いときの登録も。 前の頭 "mirumeai_pdm.*"
                                          の群への登録も、 宣言に無い群の登録として見る）、 製品のパッケージを 2 つの venv で
                                          一緒に入れ直す（clone の `src/*.egg-info` の登録も揃える。 撮像側は、 名指しした配布物
                                          の editable の記録と .egg-info の登録が食い違うと止まる）。 製品のパッケージは 2 つの
                                          venv に同じ木から入るので、 どちらの venv でも 2 つの頭の群を照らす（Web の venv の
                                          撮像側は撮像側の群を、 判定の venv の PDM は判定側の群を、 撮像側の判定の子の処理は
                                          撮像側の群〔結果の受け手〕を読む）。 段 6 で外した前の頭の群を書いた宣言は止める
                                          （FORMER_PARTS_GROUP。 黙って読み飛ばさない）
  読み手は据え付けの道具と同じ、 標準の部品だけの小さな TOML の読み手（read_toml。 system の python3 が 3.10〔Ubuntu 22.04〕
  の間は tomllib が無く、 system の python3 でほかの部品を入れずに流すため。 試験が、 据え付けの道具の物と同じ形かを照らす）。
  据え付けの道具は照らした一式の木の中の物だけを読むが、 この道具は開発の機体の道具なので、 流した木の物を読む（製品の
  パッケージも、 その木から editable で入れる）。

venv の Python（MirumeAI/.github#632。 MirumeAI/development-docs#1073 の段 1。 2026-12-24 の利用者の決定 31-a）: 外観検査の組
（作業ツリーの組・--try・--release）の 2 つの venv は、 使う PDM（判定側）の Product Release の束（試しの束なら祖先の束。 依存を
載せた PDM の試しの束〔#642〕なら、 その束の依存の版〔try.json の deps.python〕）の記録から決めた版の Python で作る。 版は束の
release.json の build.python（X.Y.Z）で、 束の wheelhouse の PDM の配布物の wheel の札
（cpXY-cpXY）と同じでなければ止める（build.python の無い前の束は wheel の札で決める）。 PDM の束を使わない Web の venv だけ
（--only web）のときは、 撮像側の束の release.json の build.python で決める（無ければ止める）。 受ける版は 3.12
（PYTHONS。 段 1〜段 5 は前の 3.10 の Release も受け、 全部の案件が移った後の段 6〔#765〕で外した）。 撮像側の束の build.python があれば
同じ版でなければ止め、 使う束の wheel と試しの束の wheel の CPython の版に縛られた札（abi の cpXY）がほかの版なら止める。
--python を渡さなければ PATH の python<版>（例: python3.12）を使い、 無ければ、 何を入れればよいか（Ubuntu では python<版> と
python<版>-venv の package）を出して止める（この道具は Python を入れない）。 版の違う Python も、 何も作る前に止める（--check
でも。 印の python は venv を作った Python の版）。 束の記録と札の読み方は据え付けの道具と同じ形（試験が並べて照らす）。
マシンビジョンの組の venv は Python 3.10 のまま（MV_PYTHON。 移りの外）。

venv の Python の置き場（MirumeAI/.github#652）: どの組の venv も（作業ツリーの組・--try・--release・マシンビジョンの組）、
渡した・PATH の Python のリンクを辿った本体から作る（choose_python。 `python -m venv` は起こした道の置き場を pyvenv.cfg の
home に書くので、 PATH のリンクが別の置き場の本体を指す Python から作ると、 home がリンクの置き場になる。 撮像側の起動の
土台〔`mirumeai_gdm_inspection_engine/launch_base/code_places.py` の `base_python`〕は、 venv の bin/python と、 bin/ の python で
始まるリンクを辿った本体の置き場が home でなければ断る）。 印のある venv は、 印が完了でも、 同じ照らしに外れれば（pyvenv.cfg
が無い・home の行が 1 つでないときも）作り直しが要る物と見る（home_problem。 --check は合わないと言って理由を出し、
--rebuild が、 この道具が作った venv だけを消して作り直す。 マシンビジョンの組は、 venv を消さずに入れ直す形では直らないので、
--rebuild を付けずに流すと止まる）。 bin/python が無い venv は照らさない（今のとおり、 印があるのに python が無いと止まる）。
印の無い venv には触れない。

版の選び方: 開発の版は `versions.dev.yaml`（任意）の commit、 無ければ `versions.yaml` の commit。 どちらも、 字のままの
書き方だけを受ける読み方で読む（strict_line。 据え付けの道具と同じ形。 versions.dev.yaml は MirumeAI/.github#283 から）。 versions.yaml は形の版 3 で、 Core の節の鍵は
`gdm_inspection_engine`（撮像側）・`gdm_inspection`（PDM）。 versions.dev.yaml の鍵も同じ（CORES の鍵。 記録の検査の
`--dev-pin` と同じ）。 PDM→GDM の名前替えの互換の期間に受けた形の版 2 と前の鍵 `image_acquisition_pdm`・`pdm` は、
development-docs#687 の段 6 で外した（MirumeAI/.github#281）。 形の版 3 でない・前の鍵を書いた versions.yaml と、 前の鍵を
書いた versions.dev.yaml は、 黙って読み飛ばさずに、 何も作る前に止める（versions_schema。 記録の検査と据え付けの道具と同じ扱い）。

作る物（案件のフォルダ = 案件の Repository の親。 案件の Repository の Git の dir〔作業ツリーなら元の clone の物〕がその中に
あるときだけ使う）:

  .venvs/web   撮像側の配布物の Web の lock を index なしで → 撮像側・製品のパッケージを依存なしの editable で
  .venvs/ai    PDM の配布物から <PDM の配布物>[web] を index なしで → PDM・撮像側を依存なしの editable で → 撮像側の配布物の
               門番の lock を index なしで → 製品のパッケージを依存なしの editable で

組の venv の Core は、 今ある Core の作業ツリー（`.venvs/src/GDM-inspection-engine-<12 桁>/`・`.venvs/src/GDM-inspection-<12 桁>/`）
から editable で入れ、 作業ツリーに venv のリンク（撮像側に .venv → ../../web・.venv-ai → ../../ai、 PDM に .venv → ../../ai）を
置く。 **この道具は `.venvs/src/` に作業ツリーを新しく作らない**（移る間の決まり: 案件のフォルダの Core の clone から
`.venvs/src/` を新しく作らない。 MirumeAI/development-docs の目標構造の「移る間」・#1064。 2026-12-17 の利用者の決定 6-A。
MirumeAI/.github#470）。 開発の版の作業ツリー（流す venv が読む物）が無ければ、 何も作る前に止まる（--check も知らせて
終了コード 1）。 今ある作業ツリーでの入れ直し（製品のパッケージの入れ直し・--rebuild）は通す。 組の venv を作り直す・
入れ直すとき・Core の版を替えるときは、 運用の決まりのとおり先に人に聞く（組を配布物から入れる形に移すのは目標構造の
「移る順」の 4 で、 人に聞いてから --release で入れ直す〔下の「組の venv を配布物から入れる」〕。 案件のフォルダの Core の clone と
`.venvs/src/` は、 組が読む物として変えず・動かさず・fetch もしない）。

プラットフォームの試しの venv（--try。 MirumeAI/.github#470・#571。 決まりの正本は development-docs の目標構造の
「プラットフォームの試しの venv」）: 組と分けた置き場 `.venvs/try/`（`.venvs/try/web`・`.venvs/try/ai`）に、 Core を配布物から editable でなく入れる（案件の
フォルダに Core のソースを置かない決まり。 2026-12-15 の利用者の決定。 MirumeAI/development-docs#1064）。 Core の作業ツリーを
作らず、 案件のフォルダの Core の clone を読まない（git を流さない）。 組の `.venvs/web`・`.venvs/ai`・`.venvs/src/` には触れない。
  - 置き場（MirumeAI/development-docs#1209 の 2026-12-21 の利用者の決定 1-a。 #571）: 外観検査の組の試しの venv は、 案件の
    フォルダでは作らない。 プラットフォームのセッションが、 試しの置き場 `~/.cache/mirumeai/try/<作業の名前>/`（`TRY_ROOT` の直下。
    試しごとに 1 つで、 顧客の物を混ぜない）に顧客 Repository の作業ツリーと祖先の Product Release の束を置き、 その作業ツリーを
    --repo に渡して流す（この道具は --repo の親を案件のフォルダとして扱うので、 その置き場が案件のフォルダの代わりになる）。
    --repo の親がその置き場でなければ、 何も作る前に止まる（--check も）
  - 使う束: Core ごとに、 開発の版と同じ commit の Product Release の束（`wheelhouse/<Core の置き場>/<タグ>/`）があればそれを、
    無ければ（versions.dev.yaml で Release していない commit を選んだとき）試しの束 `wheelhouse/try/<Core>-<12 桁>/` を使う。
    試しの束は、 プラットフォームのセッションが `~/MirumeAI/` の Core の作業ツリーで MirumeAI/.github の
    `scripts/platform/make_try_bundle.py` で作った物（束の形の正本はその道具。 2026-12-17 の利用者の決定 1-B・3-A）
  - 錨（決定 2-A）: 試しの束を使う Core ごとに、 `--try-sums <Core の鍵>=<64 桁>` に束の SHA256SUMS の sha256（プラットフォームの
    セッションが Core の Issue のコメントで渡す値）を渡す。 無い・Product Release の束を使う Core に渡した・流す venv で使わない
    Core に渡したときは止まる
  - 置く（決定 4-A。 今は試しの置き場の下で、 プラットフォームのセッションが置く。 #571）: 試しの置き場にまだ無ければ、 `--try-from <束の置き場〔~/MirumeAI/try-bundles〕>`
    の同じ名前の束を下の照らしで全部照らしてから、 `wheelhouse/try/<Core>-<12 桁>/` を `os.mkdir` で作って写し、 写した物を
    もう一度照らして書き込みの権限を外す（落ちたら、 作った物を消す）。 置いた束は書き換えず消さない（--rebuild でも。 照らしが
    合わなければ止まり、 人が確かめる）。 --check は写さず、 --try-from の束を照らして知らせるだけ
  - 照らし（どれか外れたら、 置かず・入れずに止まる）: (1) SHA256SUMS の sha256 が錨と同じ (2) SHA256SUMS の行の形と道
    （絶対の道・`..`・`.`・空の段・重なりを断る）・束の全部のファイルが載り、 余分・リンク・普通でない物が無く、 sha256 が合う・
    release.json が無い（据え付けの道具が受けない形） (3) try.json: 形の版（整数の 1。 約束の配布物を載せた撮像側の束は
    下の「判定側の約束の配布物」）・kind・core・repository・commit が開発の版の
    40 桁（束の名前の 12 桁）・tree・version・wheelhouse/ が wheel 1 つで、 名前と METADATA の Name・Version が記録と同じ・
    wheel_sha256・base（vX.Y.Z・40 桁・64 桁 2 つ・1 以上の ahead）・build.compiled が false・撮像側は gdm_lock が束の lock と
    同じで lock の決まり（撮像側の `scripts/check_gdm_lock.py` の load_lock と同じ）に合う (4) 祖先の束
    `wheelhouse/<Core の置き場>/<base.tag>/` が 1 つだけ在り、 release.json の tag・commit と SHA256SUMS の sha256 が base と同じで、
    中身が SHA256SUMS と合う (5) 組合せ（判定の venv）: 使う PDM の束が、 撮像側の lock（試しの束は束の lock、 Product Release
    の束は release.json の GDM の節。 新しい名前 gdm_inspection を先に、 無ければ前の名前 pdm。 両方あって中身が違えば止まる）が
    選ぶ束（tag・SHA256SUMS の sha256・commit）と同じ。 置いた後と、 各 venv を作る直前にも、 置いた所から全部を照らし直し、
    計画の時と違えば止まる (6) 依存を載せた試しの束（#642。 判定側の試す commit の lock の Python の版が祖先の Release と違うとき、
    試しの束を作る道具が commit の lock から取った依存を載せた物）: PDM の束だけ・try.json の形の版が整数の 2 で deps（lock
    `requirements-lock.txt`・64 桁の lock_sha256・受ける版の python X.Y・整数の wheels）を持ち（deps の無い束は形の版 1）、 lock の
    写しが SHA256SUMS に載って sha256 が lock_sha256 と同じで、 lock の道具の書く形（試しの束を作る道具の read_deps_lock と
    同じ決まり）で、 組の数が wheels・`deps/` の wheel が lock の組と 1 対 1 で、 SHA256SUMS の sha256 が lock の hash と同じ・
    abi の札に deps.python のほかの版の物が無い・試しの wheel の札（cpXY-cpXY）が deps.python
  - 入れ方: 依存は使う Product Release の束（試しの束なら祖先の束）から組と同じ形で入れる。 試しの束の Core の wheel は、 venv の
    中に写した lock（`file:` の URL と `--hash=sha256:`）を `--isolated --no-index --only-binary=:all: --require-hashes
    --no-deps` で入れる。 Product Release の束の Core は束の wheel から（撮像側は束の lock の hash で、 PDM は束の wheelhouse から
    <PDM の配布物>[web]）。 依存を載せた PDM の試しの束（#642）は、 判定の venv の PDM の依存を、 祖先の束でなく、 venv の中に
    写した lock（`名前==版 --hash=sha256:`。 束の lock の組）を束の `deps/` から同じ形で入れてから、 試しの wheel を入れる（venv の
    Python は deps.python。 撮像側の束がその版でなければ止まる。 祖先の束は組合せの照らしにだけ使う）。 Core を editable で
    入れず、 名前で index から取らない。 製品のパッケージは流した木から依存なしの editable で
  - 入れた後の確かめ: 組と同じ確かめ（pip check・lock のまま〔依存を載せた PDM の試しの束は束の lock の版〕・依存の宣言
    〔入れた wheel の METADATA〕・前の名前の配布物・製品の
    パッケージの記録・doctor）に加え、 各 Core の記録が 1 つで版が使う束と同じ・venv の中から読まれる・RECORD の中身の sha256 が
    合う・試しの束の Core は direct_url.json が置いた wheel を指し、 editable でない
  - 流す木: 組の venv が製品のパッケージを読む木（組の印の `product`）と別の、 顧客 Repository の作業ツリー（Issue の作業
    ツリー）から流す（製品のパッケージは流した木から editable で入り、 その木の `src/*.egg-info` を書く）。 組の木から流すと
    何も作る前に止まる。 組の `.venvs/web`・`.venvs/ai` が在るのに印が無い・印を読めない・印に `product` の文字が無いときも、
    照らせないので止まる（MirumeAI/.github#318）
  - 起こさない: 案件のデータ・設定・作業ルートは案件のフォルダの外へ写さないので、 試しの venv は作って照らすまで（決定 1-a。
    #571。 前の形の起こし方〔`--venvs <案件のフォルダ>/.venvs/try`・`config/try/`・試しの作業ルート `<名前>_data_try/`〕は使わない）。
    作った物だけの作業ルートなら起こしてよい（#719）。 この道具は起こさず、 起こすのはプラットフォームのセッションが組の起動の
    入口から（下の「試しの venv で画面を起こす」）
  - 試しの印には置き場（`place`）と試しの束（`<鍵>_try`・`<鍵>_try_sums`・`<鍵>_try_version`）を足して組の印と見分け、 pip の
    出力は `.cache/make_venvs/try/` に書く（development-docs#779 の利用者の選択。 作業ルートと設定の置き場所は 1-a。 #313）
  - マシンビジョンの組の --try は決定の外なので今のまま（`.venvs/try/mv`。 --try-sums・--try-from は使えない）

試しの venv で画面を起こす（MirumeAI/.github#719。 上の「起こさない」の書き足し。 MirumeAI/development-docs#1424 の作った画像の
再現手順の「押す所」を流すため。 分かれ道 719-1〜3 は a）: プラットフォームのセッションが、 試しの置き場に作った物だけの作業
ルートと設定の置き場所を置き、 製品のパッケージの起動の命令（撮像側の Core の起動の土台を呼ぶ、 組の起動の入口）で起こす。
この道具は起こさない（venv を作って照らすまで）。
  - 並び（試しの置き場 `~/.cache/mirumeai/try/<作業の名前>/`。 本人だけ〔0700〕。 作業の名前に案件の名前を使わない）:
      repo/          顧客 Repository の作業ツリー（--repo。 試す Issue の Branch。 push しない）
      wheelhouse/    使う Product Release の束（Release から取って照らす: `python3 <.github の clone>/scripts/ci/release_bundle.py
                     fetch --repo <置き場>/repo`）と試しの束（上の「置く」）
      .venvs/try/    この道具の --try が作る web・ai
      try_data/      作業ルート（作った画像と作った設定だけ。 案件の作業ルートの名前〔`<名前>_data/`〕を使わず、 案件の作業
                     ルート・データ・設定を写さない・読まない）
      try_config/    設定の置き場所（--config-root。 機体の設定 `<記号>.yaml` と門番の設定の元を置き、 組み立て器が書く）
      home/          起こす処理の家（HOME。 ライセンスと利用者の置き場〔家の `.local/share/` の下〕を常駐の組の家と分け、
                     常駐の組が読む物に書かない）
      .state/serve/  起動の土台が作る serve の置き場（設定の置き場所の親の下）
  - レシピ: 作業ツリーの `recipes/` を作ったレシピにする（`case.yaml` の案件の名前は作った名前〔撮像側の見本の頭 `sample_` で
    始めない〕で、 値は Core の既定から変える物〔Core の Issue の再現手順の判定の設定〕だけ。 `products/` も作った製品だけ）。
    作ったレシピは試しの作業ツリーの中だけに置く（commit するなら試しの Branch に手元で。 push しない）。 `--recipes` は
    `<置き場>/repo/recipes`（起動の土台は、 その親を顧客 Repository の根として読む）
  - 機体の設定（`try_config/<記号>.yaml`。 0600）: `machine: {symbol: <記号>, kind: dev}`・`work_root: <置き場>/try_data`・
    `ports: {ui: <番号>, gdm: <番号>}`（下の待ち受け）。 作った画像を保存済みの画像のカメラで流すときは、 `profile.camera.<役>:
    {sdk: file, folder: <置き場>/try_data/<画像の置き場>}`
  - 作った画像: Core の Issue の再現手順の大きさと枚数で、 同じ大きさの作った画像を作る（顧客の写真と値を使わない）。 例（試しの
    venv の Python で、 無作為の画素の PNG を、 高さ・幅・枚数を渡して作る）:
      <置き場>/.venvs/try/web/bin/python -I -c 'import sys, numpy as np, cv2; d, h, w, n = sys.argv[1], int(sys.argv[2]),
        int(sys.argv[3]), int(sys.argv[4]); [cv2.imwrite(f"{d}/{i:04d}.png", np.random.default_rng(i).integers(0, 256, (h, w, 3),
        dtype=np.uint8)) for i in range(n)]' <置き場>/try_data/<画像の置き場> <高さ> <幅> <枚数>
  - 待ち受け: この機械の中だけ（`--host` を渡さない。 既定の 127.0.0.1 のまま広げない）。 番号は、
    LAN の入口が探す組の番号の範囲と入口の番号（MirumeAI/development-docs の `04_environment/dev_portal.md`）の外にし、
    検査の画面を 18000〜18099 から、 GDM をその番号に 100 を足した番号にする（入口が中継せず、 常駐の組の番号と前の形の試しの venv の番号〔組の番号に 50 を足した番号〕に重ならない）。
    起こす前に、 両方の番号で待ち受けている物が無いことを確かめる（`curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:<番号>/`
    が 000。 起動の土台も、 ほかの処理が使っている番号では起こさない）
  - 門番とライセンス（起動の土台の照らしを外さず・迂回しない）: 門番の設定の元（`try_config/gdm_guard_policy.json`。 0600）は、
    今の決まりのとおり人が試しの作業ツリーの見本（`repo/config/gdm-inspection-engine/gdm_guard_policy.json`。 製品の起動の前の
    確かめが元と比べる）から置く（Agent は置かない。 無いと土台は `--check` でも断る。 終了コード 78）。
    試しの家に開発用の鍵とデモのライセンスが無いと、 土台は鍵なしで起こし（GDM の画面は 403）、 検査の画面はライセンスの画面へ
    送る。 押す所がその先にあるときは、 人が試しの家に鍵とデモのライセンスを作る（Agent は作らず、 常駐の組の家から写さない）
  - 起こす: 照らしだけ（`--check`）を流してから、 同じ命令の `--check` を外して頭に `setsid` を付け、 出力を
    `<置き場>/serve.log` に向けて裏で起こす（uvicorn などに直に渡さない。 環境は `env -i` で決めた名前だけにする）。 pid は
    `$!` で控えない（シェルが裏の仕事を別の群で起こすと、 `setsid` は子を分けて自分は先に終わり、 `$!` は終わった処理の pid に
    なる。 #719 で流したとき）。 起こした後に `serve.log` の「起動の記録 =」の行のファイル（`.state/serve/runs/<run_id>.json`）
    の `serve_pid` を `<置き場>/serve.pid` に控える:
      cd <置き場> && env -i PATH=/usr/bin:/bin HOME=<置き場>/home LANG=C.UTF-8 <置き場>/.venvs/try/web/bin/<製品> serve
        --recipes <置き場>/repo/recipes --machine <置き場>/try_config/<記号>.yaml --config-root <置き場>/try_config
        --venvs <置き場>/.venvs/try --check
  - 開く・押す: 検査の画面は `http://127.0.0.1:<検査の画面の番号>/`（ライセンスが無いときは、 ライセンスの画面への転送が門番の
    正しい応答）。 人が押すときは、 SSH の転送で手元の同じ番号へ転送して開く（口を広げない）。 Agent が押すときは、 この機械の
    Playwright で押す（画面を歩く道具 `scripts/screen_walk/screen_walk.py` の形。 画面の段のファイルを `repo/dev/` に置くと、 試しの
    置き場が案件のフォルダの代わりになる。 合言葉は人が試しの置き場の `.secrets/` に置く）。 画面の写しと記録は試しの置き場の中に
    置き、 Core の Issue には流した commit と結果だけを書く
  - 止めて片付ける: 同じ環境で `<製品> stop --config-root <置き場>/try_config` を流す（控えた pid に SIGTERM を送ってもよい。 土台は
    検査の画面と GDM を止めて終わる。 `pkill -f` を使わず、 常駐の組の処理に触れない）。 `ps` で控えた pid とその子が残っていない
    ことと、 2 つの番号で待ち受けていないこと（上の curl が 000）を確かめてから、 試しの置き場を消す（置いた束は書き込みの
    権限が外れているので、 `chmod -R u+w <置き場>` の後に `rm -rf <置き場>`）

組の venv を配布物から入れる（--release。 MirumeAI/.github#520。 決まりの正本は development-docs の目標構造の「管理者チームと
作業者チーム」の「入れ方」と「移る順」の 4）: 組の `.venvs/web`・`.venvs/ai` に、 versions.yaml の Release の版の Core を、 案件の
フォルダの Product Release の束（`wheelhouse/<Core の置き場>/<タグ>/`）から editable でなく入れる。 Core の作業ツリー・`.venvs/src/`・
案件のフォルダの Core の clone は、 読まず（git を流さない）・作らず・変えず・消さない。
  - 版: versions.yaml の各 Core の節の tag・commit・sha256sums_sha256・wheel_sha256（どれかが無い・形が違えば止める。 照らさずに
    入れる形は作らない）。 versions.yaml のすべての行は、 strict の読み方に加えて、 撮像側の Core の起動の土台の行の形
    （LAUNCH_LINE。 値を引用符で囲まない字のまま・`:` の後の空白は 1 つ・行の終わりに空白を置かない）でなければ止める（起動の
    土台が組を起こす前に断る形で、 組を作らない。 MirumeAI/.github#538）。 versions.dev.yaml は読まない（組は Release の版だけを
    使う。 目標の形）。 流した木に versions.dev.yaml が在れば知らせる（撮像側の起動の土台は、 versions.dev.yaml で選んだ Core が
    配布物のときは試しの束から入れた物だけを受けるので、 その木から起こすと、 選んだ Core の照らしで断る。
    MirumeAI/GDM-inspection-engine#1068）
  - 照らし（据え付けの道具 deploy/bundle/install_venvs.py と同じ形。 どれか外れたら何も作らずに止める。 --check でも照らす）:
    束がタグの置き場に 1 つだけ在る（前の名前と新しい名前の両方に在れば止める）・release.json の tag・commit が versions.yaml と
    同じ・SHA256SUMS の sha256 が sha256sums_sha256 と同じ・束の全部のファイルが SHA256SUMS に載って sha256 が合う（余分・
    リンク・普通でない物を断る。 撮像側は 2 つの lock、 PDM は PDM の配布物の wheel が要る）・release.json の本体の wheel がその
    Core の配布物の版の wheel で、 その sha256 と release.json の wheel_sha256 が wheel_sha256 と同じ・組合せ（判定の venv。 撮像側の
    束の release.json の GDM の節〔新しい名前を先に、 無ければ前の名前〕が、 使う PDM の束の tag・SHA256SUMS の sha256・commit
    と同じ）・撮像側の lock の決まり。 各 venv を作る直前にも全部を照らし直し、 計画の時と違えば止める
  - 入れ方と入れた後の確かめ: 試しの venv の Product Release の束の形と同じ（撮像側は束の lock を撮像側自身の行ごと hash で、
    PDM は束の wheelhouse から <PDM の配布物>[web] を、 index なしで。 製品のパッケージは流した木から依存なしの editable で。
    入れた後に、 各 Core の記録が 1 つで版が束と同じ・editable でない・venv の中から読まれる・RECORD の中身が合うことと、 組と
    同じ確かめ）。 pip の出力は `.cache/make_venvs/` に書く
  - 印: 入れ方（`install: release`）と、 Core ごとに入れた束の tag（`<鍵>_release`）・版（`<鍵>_version`）・SHA256SUMS の
    sha256（`<鍵>_sums`）・本体の wheel の sha256（`<鍵>_wheel_sha256`）を書く（`<鍵>` には versions.yaml の commit）
  - 移り方（今ある `.venvs/src/` の作業ツリーで入れた組から。 目標構造の「移る順」の 4）: 組の venv を入れ直す前に、 運用の決まり
    （development-docs の `04_environment/inspection_system_operation.md`）のとおり人に聞く。 先に `--release --check` で計画と
    照らしを見せ（何も変えない）、 人が承知したら `--release --rebuild` で、 この道具が作った組の venv だけを消して作り直す
    （--rebuild が無ければ、 作業ツリーから入れた組を見つけて、 この案内を出して止まる）。 入れ直した後も、 `.venvs/src/` の
    作業ツリー（中の .venv などのリンクは、 新しい組の venv を指したまま残る）と Core の clone は、 組が読まないことを確かめる
    まで組が読む物として扱い、 組が動くことを確かめた後に、 人が名指しして承認した物だけを消す（この道具は消さない）
  - 移った後: --release を付けずに流すと、 配布物から入れた組を見つけて、 何も作る前に止まる（作業ツリーから入れる形へは
    戻さない。 戻すかは人が決め、 人がその venv を消してから流す）。 --only で片方だけを流すとき、 もう片方の組の venv が
    違う入れ方の印なら止まる（組の 2 つの venv の Core の入れ方をそろえる）
  - マシンビジョンの組では使えない（配布物を作らない）。 --try とは一緒に使えない

Core の名前（MirumeAI/development-docs#687 の名前の対応表）: 両 Core を GDM の名前に替える間（MirumeAI/.github#270・#274）に
受けた前の名前は、 段 6 で外した（MirumeAI/.github#281）。 今は次の名前だけを使う。
  案件のフォルダの clone       撮像側 GDM-inspection-engine・PDM GDM-inspection（前の名前の clone は読まない。 作業ツリーの
                               名前もこの名前で作る）
  import の名前                撮像側 mirumeai_gdm_inspection_engine・PDM mirumeai_gdm_inspection（作業ツリーから読まれるかを
                               照らす）
  配布物の名前                 撮像側 mirumeai-gdm-inspection-engine・PDM mirumeai-gdm-inspection。 PDM の配布物の wheelhouse に
                               この名前の wheel が無ければ、 何も作る前に止める（pdm_wheel）。 撮像側の配布物の lock は、 この
                               名前の行を撮像側自身と見る（前の名前の行は Core の配布物として止める。 CORE_DISTS）。 入れた
                               venv に前の名前の配布物が入っていれば、 確かめが落ちる（FORMER_DISTS）
  差し込みの群の頭             PDM mirumeai_gdm_inspection.（前の頭 mirumeai_pdm. の群を宣言に書けば止める）・撮像側
                               mirumeai_gdm_inspection_engine.（#803）
  撮像側の lock                gdm_inspection.lock.json（前の名前 pdm.lock.json は読まない。 中の PDM の節の名前は、 撮像側の
                               lock の形のまま pdm。 lock_commit）
  撮像側の lock を照らす道具   scripts/check_gdm_lock.py（前の名前 scripts/check_pdm_lock.py は使わない）
  道具の中の Core の名前       gdm_inspection_engine・gdm_inspection（versions.yaml の形の版 3 の鍵・versions.dev.yaml の鍵・
                               venv の印の鍵。 CORES の鍵）。 前の鍵 image_acquisition_pdm・pdm で書いた venv の印（形の版
                               SCHEMA の前の印）は読めないので、 作り直しが要ると言って止める（--rebuild で作り直す。 venv_state）
  配布物の置き場               撮像側 wheelhouse/gdm-inspection-engine/・PDM wheelhouse/gdm-inspection/。 前の名前の置き場
                               wheelhouse/ia/・wheelhouse/pdm/ も、 そこに置いた v0.10.0 までの束を読むために探す（置いた束は
                               書き換えない・消さない。 同じ Core の同じタグの束が両方に在れば止める。 find_release。 置き場の
                               名前は BUNDLE_DIRS の 1 か所に持つ。 MirumeAI/.github#274）

作業ツリーは作らない（上の決定 6-A。 案件のフォルダの clone の checkout は動かさない。 この道具は取りに行かない）。

マシンビジョンの組（MirumeAI/.github#351 の利用者の決定 1-a）: versions.yaml が形の版 4 で `core_set: machine_vision` なら、
上の外観検査の組の代わりに、 venv を 1 つ（`.venvs/mv`。 --try では `.venvs/try/mv`）作る（main_mv）。 Core の鍵は
`gdm_machine_vision`・`gdm_machine_vision_engine`（versions.yaml の節と versions.dev.yaml の鍵。 versions.dev.yaml の形の版は
1 のまま、 受ける鍵を versions.yaml の組で決める）。 2 つの Core を案件のフォルダの clone（GDM-machine-vision・
GDM-machine-vision-engine）から直に editable で入れ（GDM-machine-vision は `[web,depth]`。 作業ツリーは作らない）、 clone の
HEAD が開発の版の commit と違えば止める（checkout は動かさない）。 torch は入れず、 無ければ機体の CUDA に合う物を人が先に
入れるよう言って止める（流し直すと続ける）。 入れた torch は、 その版を書いた縛りのファイル（`.venvs/mv/.mirume-torch-constraint.txt`）を
pip に渡して入れ替えさせない。 Core の commit が替わったときは venv を消さずに入れ直す。 配布物の束・lock・
製品のパッケージは扱わない（マシンビジョンの案件は配布物を作らず、 製品のパッケージは凍結）。 確かめは pip check・torch を
読めるか・2 つの Core が clone の src/ から読まれるか。 --only は使えない。

組の venv の入れる前の照らし（どれか 1 つでも外れたら、 何も作らずに止める。 --check でも照らす。 試しの venv の照らしは上の
「プラットフォームの試しの venv」）:
  - 撮像側の配布物（`wheelhouse/gdm-inspection-engine/<タグ>/` か、 v0.10.0 までの `wheelhouse/ia/<タグ>/`）と PDM の配布物
    （`wheelhouse/gdm-inspection/<タグ>/` か、 v0.10.0 までの `wheelhouse/pdm/<タグ>/`）は、 開発の版と同じ commit の物。
    開発中の固定（versions.dev.yaml）で Release していない commit を選んだときだけ、 祖先の commit のいちばん近い配布物の
    依存を使う（Core は作業ツリーから入れる）。 versions.yaml の版・Release のタグの commit は、 配布物が無ければ止める
  - 撮像側の配布物のファイルが `SHA256SUMS` と合う（行は `<sha256>  <道>`。 道は配布物の中の普通のファイル〔絶対の道・`..`・
    リンクを断る〕。 配布物の中のほかのファイルは、 どれも `SHA256SUMS` に載っている。 2 つの lock が載っている）。 版を
    versions.yaml から選んだとき・使う配布物の commit が versions.yaml の撮像側の commit と同じときは、 `SHA256SUMS` そのものの
    sha256 を versions.yaml の `sha256sums_sha256` と照らす（無い・違えば止める。 開発中の固定で別の commit の配布物を使う
    ときは照らす値が無いので、 照らさずに知らせる）。 venv を作る直前にもう一度照らし、 計画の時と違えば止める
  - 撮像側の配布物の lock は、 どの行も `名前==版 --hash=sha256:…` の形で、 撮像側自身の行がある（形の違う行・2 度出る名前・
    ほかの Core の名前・オプションの行は止める）。 判定の venv の門番の lock は、 PDM の配布物の wheel と同じ名前を違う版で
    固定しない（PDM の配布物の版を動かさない）
  - 使う PDM の配布物は、 撮像側の開発の版の lock（Git にある `gdm_inspection.lock.json`）が選ぶ物。 判定の venv を作る前に、
    撮像側の開発の版の lock を照らす道具（`scripts/check_gdm_lock.py`）の `--bundle` で配布物を照らす。 PDM の配布物の
    wheelhouse に PDM の配布物（`mirumeai-gdm-inspection`）の wheel がある

組の venv の入れ方（pip は `python -I -m pip`。 venv を作る命令も `-I`。 試しの venv も同じ。 流すどの命令にも、 `PIP_`・`_PIP_`・`PYTHON` で始まる名前を外し、
pip の設定のファイルを読まない環境〔`PIP_CONFIG_FILE=os.devnull`〕を渡す。 据え付けの道具の pip_env と同じ形）: Core を名前で
入れるのは、 判定の venv に PDM の配布物から入れる 1 回だけで、 配布物の wheelhouse の wheel だけから入れる（`--isolated`・
`--no-index`・`--only-binary=:all:`）。 撮像側の配布物の lock から入れるときも同じに、 `--require-hashes`・`--no-deps` を付け、
撮像側自身の行を外した lock を venv の中（`.mirume-ia-web.lock`・`.mirume-ia-guard.lock`）に書いて渡す。 editable の組み立ての
道具は、 各 pyproject.toml の build-system の要求を index から取る（組み立ての間だけ使い、 venv には残らない）。

組の venv の入れた後の確かめ（合わなければ印を途中に戻して止める）: `pip check`・lock のまま（どちらの venv も撮像側の配布物の lock の版と、
開発の版の撮像側の依存〔Web の venv は [web]、 判定の venv は [guard]〕が満たされるか。 判定の venv は、 加えて PDM の配布物の
wheel の版〔PDM 自身は作業ツリーの editable なので除く〕と、 [web] を含む PDM の依存と、 製品の extra の依存。 開発の版が
配布物と同じ commit のときは、 撮像側の lock と PDM の版〔lock を照らす道具の `--installed`〕も）・Core と製品のパッケージが
作業ツリーとこの Repository から読まれるか・Core の前の名前の配布物が入っていないか・製品のパッケージの記録（版と
部品の登録。 venv の記録と clone の `src/*.egg-info` の、 判定側と撮像側の差し込みの群。 #803）が clone の宣言と同じか・
製品のパッケージの命令 `doctor`（判定の venv は `--judge-venv`。 Core の版が製品のパッケージの組める範囲に入るか）が通るか。

判定側の約束の配布物（MirumeAI/.github#692。 撮像側は両 Core の共有の層 `mirumeai_gdm_inspection_contract.common` をどの venv
でも読む。 MirumeAI/GDM-inspection-engine#1308・MirumeAI/development-docs#1253 の決定 19-2-a・19-3-a）: 撮像側の Product Release の
束は、 #1308 の後の版から、 2 つの lock と wheelhouse に約束の配布物（`mirumeai-gdm-inspection-contract`）を載せる（その束から
入れる形〔--release と、 試しの venv の Product Release の束〕は束の lock のとおりに入る）。 撮像側を木から入れる形は、 撮像側の
木に置き場 `gdm_inspection_contract/`（hash つきの一覧 `requirements.txt` と wheel 1 つ）があるときだけ、 一覧の版の約束の
配布物を 2 つの venv に入れる（置き場の無い木は今のまま）。 依存を入れる祖先の束の lock の同じ名前の行は外して使う（一覧の前の
束と、 版の違う束がある）。 venv の中に写した lock（`.mirume-gdm-contract.lock`。 `名前==版 --hash=sha256:`）を、 撮像側の
配布物の lock と同じ形（`--isolated --no-index --only-binary=:all: --require-hashes --no-deps`）で置き場から入れ、 入れた後に
版が一覧と同じかを確かめる。
  - 作業ツリーの組: 撮像側の開発の版の commit（Git にある値）の置き場を、 何も作る前に照らす（dir で、 一覧と、 そこに書いた
    wheel 1 つだけの普通のファイル・一覧の形〔撮像側の `scripts/gdm_contract.py` と同じ決まり〕・wheel の sha256・版が commit の
    lock の GDM の版と同じ）。 入れるのは作業ツリーの置き場から（作業ツリーは commit のままで変更が無いことを照らしてある）
  - 試しの束: 試しの束を作る道具が、 試す commit の置き場を同じ決まりで照らして束に写し、 try.json に `gdm_contract`
    （wheel・version・wheel_sha256）を書いて形の版を 3 にした物（試しの束を作る道具の CONTRACT_SCHEMA。 前の道具は断る）。
    照らし: 撮像側の束だけ・置き場が一覧とその wheel 1 つだけで SHA256SUMS に載る・一覧が gdm_contract と同じ・版が束の lock の
    GDM の版と同じ・wheel の sha256。 gdm_contract の無い束に置き場があれば止まる。 入れるのは試しの束の置き場から

使い方:

  python3 <.github の clone>/dev/make_venvs.py --repo <案件の Repository の clone> ...   正本から流す（下の形の前に
                                                                --repo を付ける。 #406）
  python3 dev/make_venvs.py [--python <Python>]                作る（もうあれば確かめるだけ。 製品のパッケージの記録の版か
                                                                部品の登録〔判定側と撮像側の差し込みの群。 #803〕が clone と
                                                                合わなければ、 製品のパッケージだけを、 流す venv のすべてで
                                                                一緒に入れ直す）
  python3 dev/make_venvs.py [--python <Python>] --check        何も作らずに、 計画と、 今ある venv の確かめだけを出す（製品の
                                                                パッケージの記録が clone と合わなければ、 入れ直しが要ると
                                                                言って終了コード 1）
  python3 dev/make_venvs.py [--python <Python>] --rebuild      版の違う venv・途中で止まった venv・Python の置き場が
                                                                pyvenv.cfg の home と合わない venv（この道具の印のある物
                                                                だけ。 #652）を消して作り直す（マシンビジョンの組では、 今の計画と同じ
                                                                venv は消さないが、 別の版・途中の venv は人が入れた torch ごと
                                                                消す。 --rebuild を付けなければ、 別の版の venv は消さずに
                                                                入れ直す）
  python3 dev/make_venvs.py [--python <Python>] --try --try-sums <鍵>=<64 桁> [--try-from <束の置き場>]
                                                                プラットフォームの試しの venv（試しの置き場の .venvs/try/）を、
                                                                Product Release の束と試しの束から作る（上の「プラットフォーム
                                                                の試しの venv」。 案件のフォルダでは止まる。 --try-sums は
                                                                試しの束を使う Core ごとに渡す。 --check も使える。 マシン
                                                                ビジョンの組の --try は今のまま作る）
  python3 dev/make_venvs.py [--python <Python>] --release [--check|--rebuild]
                                                                組の venv を、 versions.yaml の Release の版の Core の配布物から
                                                                入れる（上の「組の venv を配布物から入れる」。 今の組から移るのは
                                                                人に聞いてから）
  --only web|ai                                                片方だけ（製品のパッケージを入れる・入れ直すときに、 もう片方の
                                                                記録が clone と合わなければ、 入れずに止まる）

印（`.mirume-dev-venv.json`）には、 製品のパッケージの名前と、 製品のパッケージを入れた木（この道具を流した木）の道を残す。
別の製品の venv は --rebuild でも消さない。 別の木から流すと「別の版で作った」になり、 --rebuild で入れ直す。 印は venv を作る
前に「途中」で置き、 確かめが通ったら「完了」にする（どの段で落ちても --rebuild で消して作り直せる）。

しないこと: `wheelhouse/` に書かない（--try が照らした試しの束を `wheelhouse/try/` に新しく置くほか。 置いた物も書き換えない）・
`.venvs/src/` に作業ツリーを作らない（--release でも、 今ある作業ツリーと Core の clone を消さない）・clone の checkout を動かさない・印の無い venv（人や別の道具が作った物）を消さない・
ほかの案件のフォルダの venv に触れない（作る・入れ直す・消すのは、 この Repository の親の案件のフォルダの `.venvs/web`・
`.venvs/ai`〔マシンビジョンの組は `.venvs/mv`〕だけ。 --try では `.venvs/try/` の下の同じ名前だけ）・カメラの SDK を入れない。 root では流さない。 pip の出力は案件のフォルダの `.cache/make_venvs/` に書く
（捨ててよい物）。

開発サーバでは、 案件のフォルダの `.venvs/web`・`.venvs/ai` が常駐の組の venv になる。 --check を付けずに流すと、 記録が古い
製品のパッケージを入れ直し、 --rebuild では作り直すので、 その前に運用の決まり（development-docs の
`04_environment/inspection_system_operation.md`）のとおり人に聞く（--check は何も変えない）。 マシンビジョンの実機 PC では
`.venvs/mv` が組の venv で、 --try でも組と同じ案件のフォルダの 2 つの clone から入れる（clone の `src/*.egg-info` を書く）ので、
流す前に同じ文書の「マシンビジョンの実機 PC」のとおり人に聞く（人が作った組の venv には印が無いので、 道具は触れずに止まる）。

終了コード: 0 = 作った（か、 --check で合う）・1 = 止めた（理由を出す）か、 --check で合わない・作り直しが要る。
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
#: 道具の中の Core の名前（versions.yaml の形の版 3 の Core の節の鍵・versions.dev.yaml の鍵・venv の印の鍵）→ 案件のフォルダの
#: clone の名前（作業ツリーの名前の頭にも使う）。 撮像側・PDM の順。 段 6 で前の名前（鍵 image_acquisition_pdm・pdm、 clone
#: Image-Acquisition-PDM・PDM）から替えた（MirumeAI/.github#281。 development-docs#687）。 記録の検査
#: （scripts/ci/release_record_check.py）の VERSIONS_CORES の鍵と、 据え付けの道具の CORES の鍵と同じ（この道具の試験が並べて照らす）
CORES = {"gdm_inspection_engine": "GDM-inspection-engine", "gdm_inspection": "GDM-inspection"}
IA_KEY, PDM_KEY = "gdm_inspection_engine", "gdm_inspection"
#: versions.yaml の形の版（Core の節の鍵は CORES の鍵。 互換の期間に受けた形の版 2 は段 6 で外した）。 記録の検査と据え付けの
#: 道具と同じ
VERSIONS_SCHEMA = 3
#: versions.dev.yaml の形の版（字のままの `1` だけを受ける。 記録の検査の VERSIONS_DEV_SCHEMAS と同じ版。 MirumeAI/.github#300）
VERSIONS_DEV_SCHEMA = 1
#: 段 6 で替えた前の Core の鍵（versions.yaml の形の版 2・versions.dev.yaml の前の鍵）。 受けず、 書いてあれば止める（黙って
#: 読み飛ばすと、 versions.dev.yaml の固定が versions.yaml の版に落ちる。 versions_schema・_versions_dev_yaml）
FORMER_KEYS = ("image_acquisition_pdm", "pdm")
#: 案件のフォルダの `wheelhouse/` の下の、 各 Core の配布物の束の置き場の dir（道具の中の Core の名前 → 新しい名前・前の名前）。
#: 新しい名前は development-docs#687 の名前の対応表で決めた物（2026-11-30 の人の判断。 v0.11.0 の Release から使う。
#: MirumeAI/.github#274）。 置いた束は書き換えない・消さないので、 前の名前の置き場に置いた v0.10.0 までの束も読み続ける（段 6 でも
#: 残す。 MirumeAI/.github#281）。 同じ Core の同じタグの束が両方の置き場に在れば止める（find_release）。 据え付けの道具の同じ
#: 名前の表と同じ
BUNDLE_DIRS = {"gdm_inspection_engine": ("gdm-inspection-engine", "ia"), "gdm_inspection": ("gdm-inspection", "pdm")}
#: 撮像側と PDM の import の名前（作業ツリーから読まれるかを照らす。 読み込まずに場所だけを探す）
IA_PACKAGE = "mirumeai_gdm_inspection_engine"
PDM_PACKAGE = "mirumeai_gdm_inspection"
#: PDM と撮像側の配布物の名前（正規化した物）
PDM_DIST = "mirumeai-gdm-inspection"
IA_DIST = "mirumeai-gdm-inspection-engine"
#: 段 6 で外した、 両 Core の前の配布物の名前（正規化した物 → 文で言う Core）。 入れた venv に入っていれば合わない（前と新しい
#: 配布物が両方入った venv は、 同じ import の名前の物を 2 つの配布物が持ちうる。 前の名前だけなら、 開発の版の配布物でない）
FORMER_DISTS = {"mirumeai-image-acquisition": "撮像側", "mirumeai-pdm": "PDM"}
#: 撮像側の配布物の lock に書いてあれば止める Core の配布物の名前（正規化した物。 撮像側自身の行は外して使う）。 前の名前と、
#: `pdm`（mirumeai-pdm のさらに前の名前。 公開の index に同じ名前の別の物がある）も
CORE_DISTS = (PDM_DIST, IA_DIST, *FORMER_DISTS, "pdm")
#: 撮像側の commit にある、 PDM の組合せの lock のファイルの名前（撮像側の公開の面。 前の名前のファイル pdm.lock.json は段 6 で
#: 読まなくした。 lock_commit）
IA_LOCK_FILE = "gdm_inspection.lock.json"
#: 撮像側の lock と撮像側の束の release.json の中の GDM の節の名前（新しい名前 → 前の名前。 撮像側の公開の面）。 撮像側は
#: v0.24.0 から新しい名前で書く（MirumeAI/development-docs#1226 の表 N13）。 新しい名前を先に、 無ければ前の名前を読み、 両方
#: あって中身が違えば止める（同じ中身なら通す。 gdm_section。 MirumeAI/.github#591）
IA_LOCK_SECTIONS = ("gdm_inspection", "pdm")
#: 撮像側の、 PDM の配布物と入った版を lock と照らす道具（作業ツリーの根から）
IA_LOCK_TOOL = "scripts/check_gdm_lock.py"
#: 撮像側の、 判定側の約束の配布物（両 Core の共有の層 `common`。 撮像側はどの venv でも読む。 MirumeAI/GDM-inspection-engine#1308・
#: MirumeAI/development-docs#1253 の決定 19-2-a・19-3-a）の置き場・一覧・配布物の名前・一覧の要る 1 行（撮像側の公開の面。
#: 撮像側の `scripts/gdm_contract.py` の HOUSE・LIST_NAME・DIST・LINE と同じ）。 撮像側の木（作業ツリーの組は撮像側の開発の版の
#: commit、 --try は試しの束）に置き場があれば、 撮像側をその木から入れる 2 つの venv に、 一覧の版の約束の配布物を一覧の hash で
#: 入れ、 使う撮像側の Product Release の束（祖先の束）の lock の同じ名前の行は外す（祖先の束には、 一覧より前の物と、 版の違う
#: 物がある）。 置き場の無い木は今のまま（#692）
GDM_CONTRACT_HOUSE = "gdm_inspection_contract"
GDM_CONTRACT_LIST_NAME = "requirements.txt"
GDM_CONTRACT_LIST = f"{GDM_CONTRACT_HOUSE}/{GDM_CONTRACT_LIST_NAME}"
GDM_CONTRACT_DIST = "mirumeai-gdm-inspection-contract"
GDM_CONTRACT_LINE = re.compile(rf"\./{GDM_CONTRACT_HOUSE}/(?P<wheel>mirumeai_gdm_inspection_contract-(?P<version>[0-9]+\.[0-9]+"
                               r"\.[0-9]+)-py3-none-any\.whl) --hash=sha256:(?P<sha256>[0-9a-f]{64})")
GDM_CONTRACT_KEYS = ("wheel", "version", "wheel_sha256")
#: venv の中に写す、 約束の配布物の lock（`名前==版 --hash=sha256:<64 桁>` の 1 行）
GDM_CONTRACT_LOCK = ".mirume-gdm-contract.lock"
#: venv に置く印（この道具が作った物の目印。 中身が今の計画と同じなら作り直さない）
MARK = ".mirume-dev-venv.json"
#: 印の形の版。 2 は段 6 で Core の鍵を替えた後の印（MirumeAI/.github#281）。 1 の印（前の鍵）は読めないので、 作り直しが要る
#: （venv_state の 'former'）
SCHEMA = 2
#: 外観検査の組の venv の Python として受ける版（使う判定側の束の記録から決める。 MirumeAI/development-docs#1073 の段 1・
#: MirumeAI/.github#632。 3.10 は、 全部の案件が 3.12 へ移った後の段 6〔#765〕で外した）。 据え付けの道具と同じ
PYTHONS = ((3, 12),)
#: 版ごとの、 その版を標準の python3 に持つ OS（版の Python が無いときの案内に出す）
OS_PYTHONS = {(3, 10): "Ubuntu 22.04", (3, 12): "Ubuntu 24.04"}
#: 束の記録の build.python（X.Y.Z。 X.Y も読む）
PY_RECORD = re.compile(r"([0-9]+)\.([0-9]+)(?:\.[0-9]+)?")
#: wheel の CPython の版に縛られた札（python の札と abi の札の cpXY。 後ろの印〔m・d・t など〕も版で読む）
CP_TAG = re.compile(r"cp([0-9])([0-9]+)[a-z]*")
#: マシンビジョンの組の venv の Python（束を使わない。 外観検査の 3.12 への移り〔MirumeAI/development-docs#1073〕の外）
MV_PYTHON = (3, 10)
VENVS = ("web", "ai")
#: 試しの venv の置き場（--repo の親の .venvs/ の下。 組の .venvs/web・.venvs/ai と分ける。
#: development-docs#779 の利用者の選択。 #313）
TRY = "try"
#: プラットフォームの試しの置き場。 外観検査の組の試しの venv は、 この直下の `<作業の名前>/` を案件のフォルダの代わりにして
#: だけ作り、 案件のフォルダでは作らない（MirumeAI/development-docs#1209 の 2026-12-21 の利用者の決定 1-a。 #571）
TRY_ROOT = Path.home() / ".cache" / "mirumeai" / "try"
#: マシンビジョンの組（versions.yaml の形の版 4 の `core_set: machine_vision`。 MirumeAI/.github#351 の利用者の決定 1-a）:
#: 道具の中の Core の名前 → 案件のフォルダの clone の名前。 versions.yaml の節の鍵・versions.dev.yaml の鍵も同じ
MV_CORE_SET = "machine_vision"
MV_SCHEMA = 4
MV_CORES = {"gdm_machine_vision": "GDM-machine-vision", "gdm_machine_vision_engine": "GDM-machine-vision-engine"}
#: import の名前（clone の src/ から読まれるかを照らす）と、 入れる extra
MV_PACKAGES = {"gdm_machine_vision": "mirumeai_gdm_machine_vision",
               "gdm_machine_vision_engine": "mirumeai_gdm_machine_vision_engine"}
MV_EXTRAS = {"gdm_machine_vision": "[web,depth]", "gdm_machine_vision_engine": ""}
#: マシンビジョンの組の venv（置き場の直下に 1 つ。 試しは .venvs/try/mv）と、 その印の形の版
MV_VENV = "mv"
MV_MARK_SCHEMA = 1


def where(venvs: Path) -> str:
    """置き場の名前（文に出す）: 組は .venvs、 試しは .venvs/try。"""
    return f".venvs/{TRY}" if venvs.name == TRY and venvs.parent.name == ".venvs" else ".venvs"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
#: Product Release のタグの形（`vX.Y.Z`）
RELEASE_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
#: 製品のパッケージが判定の venv で部品を登録する、 PDM の公開の面の「差し込みの群」の名前の頭（据え付けの道具と同じ）。
#: 群と名前は根の pyproject.toml の [project.entry-points."<頭><群の名前>"] から読む（read_declaration）。 互換の期間に読んだ
#: 前の頭（FORMER_PARTS_GROUP）は段 6 で外した（MirumeAI/.github#281）。 前の頭の群を宣言に書けば止める（GDM は段 6〔v0.11.0〕から
#: 前の頭の群を読まないので、 黙って読み飛ばすと部品が登録されない。 v0.10.0 は読んだ。 #284）
PARTS_GROUP = "mirumeai_gdm_inspection."
FORMER_PARTS_GROUP = "mirumeai_pdm."
#: 製品のパッケージが撮像側の venv で部品を登録する、 撮像側の公開の面の「差し込みの群」の名前の頭（撮像側の `docs/public_api.md`
#: の「差し込みの群」。 カメラ・結果の受け手・製品の画面と API など。 MirumeAI/.github#803）。 群の名前は表で持たず（群を足すのは
#: 撮像側の Architecture Review）、 判定側の群と同じに頭と名前の形（DECL_NAME）で照らす
ENGINE_PARTS_GROUP = "mirumeai_gdm_inspection_engine."
#: 宣言と venv の記録で照らす、 今の差し込みの群の頭（判定側・撮像側）。 頭は `.` まで含めた字で区別する（撮像側の頭は、 `.` を
#: 外した判定側の頭 `mirumeai_gdm_inspection` で始まるので、 `.` を外して照らすと取り違える。 parts_head）
PARTS_HEADS = (PARTS_GROUP, ENGINE_PARTS_GROUP)
#: 製品のパッケージの配布物の名前（根の pyproject.toml の [project].name）。 英字で始め、 英数字と _- だけ（`-` を `_` に
#: した物を Python の名前に使う。 据え付けの道具・雛形から案件を作る道具の決まりと同じ）
PRODUCT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
#: extra と差し込みの群に登録する名前（据え付けの道具と同じ）
DECL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class Stop(Exception):
    """止める理由（人に見せる文）。"""


def normalize(name: str) -> str:
    """配布物の名前の正規化（PEP 503）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 版の選び方

def _commit(value: str) -> "str | None":
    value = value.split("#", 1)[0].strip().strip("'\"")
    return value if HEX40.fullmatch(value) else None


PLAIN_KEY = re.compile(r"[a-z0-9_]+")
#: strict の読み方の値: 空・字のまま・同じ行で閉じた引用符のどれかで、 後ろに空白の後の注釈を受ける（注釈だけも受ける）
STRICT_VALUE = re.compile(r"""(?:(?:"[A-Za-z0-9_./+~-]*"|'[A-Za-z0-9_./+~-]*'|[A-Za-z0-9_./+~-]+)(?: +#.*)?|#.*)?""")


#: strict の読み方で断る字: 制御の字（タブ・改行・復帰のほか。 C1 の制御の字も）・YAML の読み手によって行の区切りになる字・BOM
STRICT_CHARS = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f\\u2028\\u2029\\ufeff]")


def strict_text(name: str, text: str) -> "list[str]":
    """strict の読み方の行。 断る字（STRICT_CHARS）があれば止める（Python の splitlines と YAML の読み手で行の区切りが
    分かれない・読み手が字を落とさないように）。"""
    bad = STRICT_CHARS.search(text)
    if bad:
        n = text.count("\n", 0, bad.start()) + 1
        raise Stop(f"{name} の {n} 行目: 使えない字（U+{ord(bad.group()):04X}。 制御の字・行の区切りの字・BOM）があります")
    return text.splitlines()


def strict_line(name: str, n: int, line: str, section: "str | None", heads: "tuple[str, ...]") -> None:
    """strict の読み方の 1 行（空の行と注釈の行は除く）が、 一番上の `鍵:`・2 つの空白で字下げした `鍵:` のどちらかで、 鍵は
    字のまま、 `:` の後は空か空白、 値は 1 行で閉じ（STRICT_VALUE）、 heads の節の見出しの行は値を持たないことを照らす。 ほかの
    書き方（引用符・`?`・タグ・アンカー・エスケープ・`:` の前の空白・ASCII でない空白・違う字下げ・流れの形・複数行の値）は、
    YAML では同じ鍵・別の深さ・文字列の中になりうるので止める（照らす値と YAML の読み手が読む値が食い違わないように）。
    文書の区切りの印（一番上の `---`・`...` の行）は、 印だと名指して止める（MirumeAI/.github#296）。
    据え付けの道具（deploy/bundle/install_venvs.py）の同じ名前の関数と同じ形（変えるときは両方を変える。 この道具の試験が、
    両方がある Repository で並べて照らす）。"""
    if line.rstrip(" ") in ("---", "...") or line.startswith(("--- ", "... ")):
        raise Stop(f"{name} の {n} 行目: 文書の区切りの印（`---`・`...`）は書けません（1 つのファイルに 1 つの文書だけ。"
                   " 印の行を消してください）")
    if not line.startswith(" "):
        body = line
    elif line.startswith("  ") and line[2:3] not in (" ", "\t") and section is not None:
        body = line[2:]
    else:
        raise Stop(f"{name} の {n} 行目: 字下げは 2 つの空白で書いてください（一番上の鍵の下の 1 段だけ）")
    key, sep, rest = body.partition(":")
    if not (sep and PLAIN_KEY.fullmatch(key)):
        raise Stop(f"{name} の {n} 行目: 鍵は字のまま（英小文字・数字・_ の後にすぐ `:`）で書いてください"
                   "（引用符・`?`・タグ・アンカー・エスケープ・`:` の前の空白を使わない）")
    value = rest.strip(" ")
    if (rest and not rest.startswith(" ")) or not STRICT_VALUE.fullmatch(value):
        raise Stop(f"{name} の {n} 行目: 値は `:` の後に空白を置き、 1 行で、 字のまま（英数字と _ . / + ~ -）か同じ行で閉じた"
                   "引用符で書いてください（流れの形・複数行・アンカー・タグを使わない）")
    if body is line and key in heads and value and not value.startswith("#"):
        raise Stop(f"{name} の {n} 行目: {key} の節の見出しの行には、 値を書かないでください（注釈だけ）")


def versions_schema(version: "str | None", written: "list[str]") -> None:
    """versions.yaml の形の版（一番上の `schema_version:` の後の字のまま。 無ければ None）と、 一番上に書いた鍵の並びを照らす。
    形の版 3（VERSIONS_SCHEMA）でない（引用符で書いた版も。 YAML では文字になり、 記録の検査が断る）・前の Core の鍵
    （FORMER_KEYS）を書いたときは、 どの節を読むか決められないので止める（黙って読み飛ばさない。 記録の検査と同じ扱い。
    MirumeAI/.github#281）。 据え付けの道具の同じ名前の関数と同じ形（変えるときは両方を変える。 この道具の試験が並べて照らす）。"""
    value = (version or "").split("#", 1)[0].strip(" ")
    if value != str(VERSIONS_SCHEMA):
        raise Stop(f"versions.yaml の schema_version が {VERSIONS_SCHEMA} ではありません（Core の節の鍵を決められません。 形の版 2"
                   f"〔前の鍵 {'・'.join(FORMER_KEYS)}〕は段 6 で外しました）")
    former = [k for k in FORMER_KEYS if k in written]
    if former:
        raise Stop(f"versions.yaml に、 前の Core の鍵（{'・'.join(former)}）があります（段 6 で外しました。 形の版 "
                   f"{VERSIONS_SCHEMA} の Core の節の鍵 {'・'.join(CORES)} だけで書く）")


def _versions_yaml_sections(path: Path) -> "dict[str, dict[str, str]]":
    """versions.yaml（形の版 3）の各 Core の節の鍵と値（道具の中の Core の名前 → `鍵: 値` の値の側。 値は注釈を外す前の字の
    まま）。 すべての行を strict_line で照らし、 Core の節が 2 つある・Core の節の中で同じ鍵が 2 度ある・schema_version が 2 つ
    あるときは止める（版を選ぶ所と照らす所が、 別の行を拾いうるため）。 形の版と前の鍵を versions_schema で照らす。"""
    sections, version, written, _ = _yaml_sections(path, CORES)
    versions_schema(version, written)
    return sections


def _yaml_sections(path: Path, cores) -> "tuple[dict[str, dict[str, str]], str | None, list[str], dict[str, str]]":
    """versions.yaml の Core の節（cores の鍵の節だけ）の鍵と値・schema_version の値（字のまま）・一番上に書いた鍵の並び・
    一番上の鍵の値（字のまま）。 照らし方は _versions_yaml_sections の説明のとおり（形の版は呼び手が照らす。 #351 で、
    マシンビジョンの組の節を読むために分けた）。"""
    sections: "dict[str, dict[str, str]]" = {}
    written: "list[str]" = []
    top: "dict[str, str]" = {}
    section = version = None
    for n, line in enumerate(strict_text("versions.yaml", path.read_text(encoding="utf-8")), 1):
        if not line.strip(" ") or line.lstrip(" ").startswith("#"):
            continue
        if "\t" in line[:len(line) - len(line.lstrip(" ")) + 1]:
            raise Stop(f"versions.yaml の {n} 行目: 字下げにタブがあります")
        strict_line("versions.yaml", n, line, section, tuple(cores))
        key, _, value = line.strip(" ").partition(":")
        if not line.startswith(" "):
            section = key
            written.append(key)
            if key == "core_set" and key in top:
                raise Stop("versions.yaml に core_set が 2 つあります")
            top.setdefault(key, value)
            if section == "schema_version":
                if version is not None:
                    raise Stop("versions.yaml に schema_version が 2 つあります")
                version = value
            if section in cores:
                if section in sections:
                    raise Stop(f"versions.yaml に {section} の節が 2 つあります")
                sections[section] = {}
            continue
        if section not in cores:
            continue
        if key in sections[section]:
            raise Stop(f"versions.yaml の {section} の節に {key} が 2 つあります")
        sections[section][key] = value
    return sections, version, written, top


def _versions_yaml(path: Path) -> "dict[str, str]":
    """versions.yaml（形の版 3）の各 Core の節の commit（道具の中の Core の名前 → commit）。 null・無い物は入れない。"""
    return {section: _commit(keys["commit"]) for section, keys in _versions_yaml_sections(path).items()
            if "commit" in keys and _commit(keys["commit"])}


def _versions_dev_yaml(path: Path, cores=CORES) -> "dict[str, str]":
    """versions.dev.yaml（schema 1。 一番上の鍵に、 Core ごとの 40 桁の commit だけ。 任意）の commit。 すべての行を versions.yaml
    と同じ strict の読み方（strict_text・strict_line）で照らし、 字下げした行・字のままでない鍵（引用符・`?` など。 YAML では
    同じ鍵になりうる）・知らない鍵（schema_version と Core の鍵のほか。 書き違えた Core の鍵も）・Core の値が 40 桁の commit で
    ない・同じ鍵が重なるときは、 黙って読み飛ばして versions.yaml の版に落とさずに止める（記録の検査の `--dev-pin` も、 知らない
    鍵と Core の値でない形を断る。 MirumeAI/.github#283）。 Core の鍵は CORES の鍵（versions.yaml の形の版 3 と同じ）で、 段 6 で
    替えた前の鍵（FORMER_KEYS）を書いたときも止める（MirumeAI/.github#281）。 形の版（schema_version）は字のままの `1`
    （VERSIONS_DEV_SCHEMA）だけを受け、 無い・ほかの字（真偽・小数・引用符・別の版）なら止める（MirumeAI/.github#300）。"""
    pins = {}
    seen = set()
    for n, line in enumerate(strict_text("versions.dev.yaml", path.read_text(encoding="utf-8")), 1):
        # 読み飛ばすのは空の行と ASCII の空白だけの行（versions.yaml の読み方と同じ。 タブ・ASCII でない空白だけの行は、
        # YAML の読み手が断る・字として読むので、 下で止める。 MirumeAI/.github#296）
        if not line.strip(" ") or line.lstrip(" ").startswith("#"):
            continue
        if line[0].isspace():
            raise Stop(f"versions.dev.yaml の {n} 行目: 字下げした行は書けません（タブ・ASCII でない空白で始まる行も。 一番上の"
                       "鍵と値だけ。 黙って読み飛ばさない）")
        strict_line("versions.dev.yaml", n, line, None, ())
        key, _, value = line.partition(":")
        if key in FORMER_KEYS:
            raise Stop(f"versions.dev.yaml の {key} は前の鍵なので読みません（段 6 で替えました。 Core の鍵は "
                       f"{'・'.join(cores)}。 黙って versions.yaml の版に落とさない）")
        if key != "schema_version" and key not in cores:
            raise Stop(f"versions.dev.yaml の {n} 行目: 知らない鍵 {key} です（書けるのは schema_version と Core の鍵 "
                       f"{'・'.join(cores)}〔versions.yaml の Core の組の鍵。 #351〕。 黙って versions.yaml の版に落とさない）")
        if key in seen:
            raise Stop(f"versions.dev.yaml に {key} が 2 つあります")
        seen.add(key)
        if key == "schema_version":
            if value.split("#", 1)[0].strip(" ") != str(VERSIONS_DEV_SCHEMA):
                raise Stop(f"versions.dev.yaml の schema_version が {VERSIONS_DEV_SCHEMA} ではありません（字のままの "
                           f"{VERSIONS_DEV_SCHEMA} だけを受けます。 黙って versions.yaml の版に落とさない）")
            continue
        if not _commit(value):
            raise Stop(f"versions.dev.yaml の {key} が 40 桁の commit ではありません")
        pins[key] = _commit(value)
    if "schema_version" not in seen:
        raise Stop(f"versions.dev.yaml に schema_version がありません（形の版 {VERSIONS_DEV_SCHEMA} を書きます）")
    return pins


def versions_yaml_value(path: Path, section: str, key: str) -> "str | None":
    """versions.yaml の Core の節の値（section は道具の中の Core の名前。 注釈と引用符を外す。 無ければ None。 同じ鍵が 2 度
    あれば止める）。"""
    value = _versions_yaml_sections(path).get(section, {}).get(key)
    if value is None:
        return None
    value = value.split("#", 1)[0].strip().strip("'\"")
    return value or None


def read_pins(repo: Path) -> "tuple[dict[str, str], dict[str, str]]":
    """各 Core の開発の版の commit と、 それを読んだファイルの名前。 versions.dev.yaml にあればそれ、 無ければ versions.yaml。"""
    dev = _versions_dev_yaml(repo / "versions.dev.yaml") if (repo / "versions.dev.yaml").is_file() else {}
    rel = _versions_yaml(repo / "versions.yaml") if (repo / "versions.yaml").is_file() else {}
    pins, source = {}, {}
    for key in CORES:
        if key in dev:
            pins[key], source[key] = dev[key], "versions.dev.yaml"
        elif key in rel:
            pins[key], source[key] = rel[key], "versions.yaml"
        else:
            raise Stop(f"{key} の commit が versions.dev.yaml にも versions.yaml（{key} の節）にもありません"
                       "（Core の版を選んでから流す）")
    return pins, source


# ---------------------------------------------------------------- Core の配布物

#: Core の clone に要る物が無いときに添える文（取り直しを勧めない。 案件のフォルダの Core の clone は移る間は変えない。 #468）
NOFETCH = ("案件のフォルダの Core の clone は、 移る間は変えず fetch もしない決まり〔MirumeAI/development-docs#1064〕。"
           " 要るときは人に聞く。 この道具は取りに行かない")


def gdm_section(data: object, where: str) -> "tuple[object, str]":
    """撮像側の lock か撮像側の束の release.json の中身（data）から、 GDM の節と読んだ節の名前を返す（新しい名前を先に、 無ければ
    前の名前。 IA_LOCK_SECTIONS）。 data が dict でない・どちらの名前の節も無いときは (None, "")（呼び手が形で止める）。 両方の
    名前の節があって中身が違えば、 どちらを信じるか決められないので止める（同じ中身なら通す。 MirumeAI/.github#591）。 where は
    止める文の頭（どのファイルか。 「の」の前まで）。"""
    if not isinstance(data, dict):
        return None, ""
    found = [k for k in IA_LOCK_SECTIONS if k in data]
    if any(data[k] != data[found[0]] for k in found[1:]):
        raise Stop(f"{where}の GDM の節が、 新しい名前 {IA_LOCK_SECTIONS[0]} と前の名前 {IA_LOCK_SECTIONS[1]} で違います"
                   "（どちらを信じるか決められません）")
    return (data[found[0]], found[0]) if found else (None, "")


def lock_commit(ia_clone: Path, ia_commit: str) -> str:
    """撮像側の開発の版の commit の lock（Git にある値。 IA_LOCK_FILE）が選ぶ PDM の commit。 使う配布物の `release.json` の
    commit を、 これと照らす（配布物の中の記録だけでは、 撮像側と組む版かが分からない）。 前の名前の lock（pdm.lock.json）は
    読まない（段 6。 MirumeAI/.github#281）。 lock の中の GDM の節は、 新しい名前を先に、 無ければ前の名前で読む（gdm_section）。"""
    text = git(ia_clone, "show", f"{ia_commit}:{IA_LOCK_FILE}", check=False)
    if not text:
        raise Stop(f"撮像側の開発の版（{ia_commit[:12]}）に {IA_LOCK_FILE} が無く、 PDM の commit を読めません（"
                   f"{NOFETCH}。 前の名前の lock しか無い版は、 段 6 の後のこの道具では使えません）")
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    section, _ = gdm_section(data, f"撮像側の開発の版（{ia_commit[:12]}）の {IA_LOCK_FILE} ")
    commit = section.get("commit") if isinstance(section, dict) else None
    if not isinstance(commit, str) or not HEX40.fullmatch(commit):
        raise Stop(f"撮像側の開発の版（{ia_commit[:12]}）の {IA_LOCK_FILE} から PDM の commit を読めません")
    return commit


def gdm_contract_list(data: bytes, what: str) -> dict:
    """撮像側の約束の配布物の一覧（GDM_CONTRACT_LIST）の 1 行（GDM_CONTRACT_KEYS）。 撮像側の `scripts/gdm_contract.py` の
    load_list と同じ決まり（UTF-8 で、 注釈と空の行のほかは GDM_CONTRACT_LINE の 1 行だけ）。 外れたら止める（#692）。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Stop(f"{what}の {GDM_CONTRACT_LIST} を UTF-8 で読めません") from None
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    m = GDM_CONTRACT_LINE.fullmatch(lines[0]) if len(lines) == 1 else None
    if m is None:
        raise Stop(f"{what}の {GDM_CONTRACT_LIST} が、 注釈のほかに ./{GDM_CONTRACT_HOUSE}/mirumeai_gdm_inspection_contract-X.Y.Z-"
                   "py3-none-any.whl --hash=sha256:<64 桁の小文字> の 1 行だけを持つ形でありません")
    return {"wheel": m["wheel"], "version": m["version"], "wheel_sha256": m["sha256"]}


def git_tree(cwd: Path, commit: str, path: str) -> "list[tuple[str, str, str, str]]":
    """commit の木の path（`/` で終われば、 その dir の直下）の [(mode, 種類, object, 道)]。 読めなければ空。"""
    r = subprocess.run(["git", "-C", str(cwd), "ls-tree", "-z", commit, "--", path], capture_output=True, text=True)
    out = []
    for entry in (r.stdout.split("\0") if r.returncode == 0 else []):
        meta, sep, name = entry.partition("\t")
        if sep and len(meta.split()) == 3:
            mode, kind, oid = meta.split()
            out.append((mode, kind, oid, name))
    return out


def git_blob(cwd: Path, oid: str) -> bytes:
    """Git の object の中身（バイトのまま）。 読めなければ止める。"""
    r = subprocess.run(["git", "-C", str(cwd), "cat-file", "blob", oid], capture_output=True)
    if r.returncode != 0:
        raise Stop(f"git cat-file blob {oid[:12]} が落ちました（{cwd}）")
    return r.stdout


def tree_contract(clone: Path, commit: str) -> "dict | None":
    """撮像側の開発の版の commit（Git にある値。 作業ツリーの組）の約束の配布物の一覧（gdm_contract_list）。 commit に置き場
    （GDM_CONTRACT_HOUSE）が無ければ None（一覧の前の撮像側。 今のまま）。 置き場が dir でない・一覧と、 そこに書いた wheel
    1 つだけの普通のファイル（リンクでない）でない・wheel の sha256 が一覧と違う・版が commit の lock（IA_LOCK_FILE）の GDM の
    版と違えば、 何も作る前に止める（#692）。 入れる時は、 作業ツリーの置き場から一覧の hash で入れる（pip が照らす）。"""
    what = f"撮像側の開発の版（{commit[:12]}）"
    top = git_tree(clone, commit, GDM_CONTRACT_HOUSE)
    if not top:
        return None
    if len(top) != 1 or top[0][1] != "tree" or top[0][3] != GDM_CONTRACT_HOUSE:
        raise Stop(f"{what}の {GDM_CONTRACT_HOUSE} が dir でありません")
    files = {name.rpartition("/")[2]: (mode, kind, oid) for mode, kind, oid, name in
             git_tree(clone, commit, GDM_CONTRACT_HOUSE + "/")}
    plain = ("100644", "100755")
    if GDM_CONTRACT_LIST_NAME not in files or files[GDM_CONTRACT_LIST_NAME][:2] not in {(m, "blob") for m in plain}:
        raise Stop(f"{what}に {GDM_CONTRACT_LIST} がありません（リンクでない普通のファイルに置く）")
    rec = gdm_contract_list(git_blob(clone, files[GDM_CONTRACT_LIST_NAME][2]), what)
    if (sorted(files) != sorted((GDM_CONTRACT_LIST_NAME, rec["wheel"]))
            or any(files[n][:2] not in {(m, "blob") for m in plain} for n in files)):
        raise Stop(f"{what}の {GDM_CONTRACT_HOUSE}/ が、 {GDM_CONTRACT_LIST_NAME} と、 そこに書いた wheel {rec['wheel']} 1 つだけの"
                   "普通のファイル（リンクでない）でありません")
    if hashlib.sha256(git_blob(clone, files[rec["wheel"]][2])).hexdigest() != rec["wheel_sha256"]:
        raise Stop(f"{what}の {GDM_CONTRACT_HOUSE}/{rec['wheel']} の sha256 が、 {GDM_CONTRACT_LIST} と違います")
    try:
        data = json.loads(git(clone, "show", f"{commit}:{IA_LOCK_FILE}", check=False) or "null")
    except ValueError:
        data = None
    section, _ = gdm_section(data, f"{what}の {IA_LOCK_FILE} ")
    version = section.get("version") if isinstance(section, dict) else None
    if rec["version"] != version:
        raise Stop(f"{what}の {GDM_CONTRACT_LIST} の版 {rec['version']} が、 {IA_LOCK_FILE} の GDM の版（{version or '読めない'}）"
                   "と違います")
    return rec


def without_contract(lines: "list[tuple[str, str, str]]", contract: "dict | None") -> "list[tuple[str, str, str]]":
    """撮像側の束の lock の行（bundle_lock）から、 撮像側の木の一覧（contract。 None なら外さない）で入れる約束の配布物の行を
    外した物（#692）。"""
    return [e for e in lines if contract is None or e[0] != GDM_CONTRACT_DIST]


def gdm_contract_lock(venv: Path, contract: dict) -> Path:
    """撮像側の木の一覧の約束の配布物を入れる lock（`名前==版 --hash=sha256:<64 桁>` の 1 行）を venv の中に書く（#692）。"""
    path = venv / GDM_CONTRACT_LOCK
    path.write_text(f"{GDM_CONTRACT_DIST}=={contract['version']} --hash=sha256:{contract['wheel_sha256']}\n", encoding="utf-8")
    return path


def _contract_install(py: Path, house: Path, lock: Path) -> "list[str]":
    """撮像側の木の置き場（house。 作業ツリーか試しの束の GDM_CONTRACT_HOUSE）から、 約束の配布物を venv の中に写した lock の
    とおりに入れる命令（撮像側の配布物の lock から入れる _bundle_install と同じ形: pip の環境変数と利用者の設定を読まず・index を
    使わず・源から組まず・lock の hash で照らし・依存をたどらない。 #692）。"""
    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(house),
                                     "--require-hashes", "--no-deps", "-r", str(lock)]


def contract_problems(have: "dict[str, str]", contract: "dict | None", where: str) -> "list[str]":
    """入れた後の確かめの、 約束の配布物の分（contract が None なら照らさない。 束の lock の行で照らす）: 一覧の版が入っている
    か（#692）。"""
    if contract is None or have.get(GDM_CONTRACT_DIST) == contract["version"]:
        return []
    return [f"{where}の {GDM_CONTRACT_LIST} の {GDM_CONTRACT_DIST}=={contract['version']} が、 入っている版"
            f"（{have.get(GDM_CONTRACT_DIST, '無い')}）と違います"]


def pdm_wheel(wheelhouse: Path) -> None:
    """PDM の配布物の wheelhouse に、 PDM の配布物（PDM_DIST）の wheel があること。 無ければ止める（前の名前の配布物
    mirumeai-pdm の wheel しか無い束は、 段 6 の後のこの道具では入れない。 MirumeAI/.github#281）。"""
    if PDM_DIST not in wheel_versions(wheelhouse):
        raise Stop(f"PDM の配布物の wheelhouse に {PDM_DIST} の wheel がありません（前の名前の配布物の束は入れません）: {wheelhouse}")


def former_dists(have: "dict[str, str]") -> "list[str]":
    """venv に入った配布物（have。 名前は正規化した物）のうち、 Core の前の名前の配布物（FORMER_DISTS）の文。"""
    return [f"{what}{' ' if what.isascii() else ''}の前の名前の配布物 {name} が入っています（段 6 で外した名前です。 前と新しい"
            "配布物が混ざった venv は、 同じ import の名前の物を 2 つの配布物が持ちうるので、 --rebuild で作り直す）"
            for name, what in FORMER_DISTS.items() if name in have]


def bundle_places(wheelhouse: Path, core: str) -> "list[Path]":
    """Core（道具の中の名前）の配布物の束の置き場（`wheelhouse` の下。 BUNDLE_DIRS の順で、 新しい名前を先に）。 据え付けの
    道具の同じ名前の関数と同じ形。"""
    return [wheelhouse / name for name in BUNDLE_DIRS[core]]


def tagged_bundles(places: "list[Path]", tag: str) -> "list[Path]":
    """置き場（bundle_places）のうち、 そのタグの束の dir が在る物（リンクも在ると数える）。 2 つあれば、 同じ Core の同じタグの
    束が前の名前と新しい名前の両方の置き場に在る（どちらを使うか決められない）。 据え付けの道具の同じ名前の関数と同じ形。"""
    return [place / tag for place in places if (place / tag).exists() or (place / tag).is_symlink()]


def find_release(places: "list[Path]", commit: str, clone: "Path | None" = None,
                 what: str = "PDM") -> "tuple[Path, dict, int]":
    """開発の版の Core（`what`。 PDM か撮像側）の commit に使う Product Release の配布物（置き場〔bundle_places。 前の名前と
    新しい名前の両方〕の `<タグ>/release.json` のある dir）と、 その記録と、 配布物の commit から開発の版までの commit の数
    （同じ commit なら 0）。

    同じ commit の配布物があればそれ（2 つあれば止める）。 無ければ、 `clone`（開発中の固定でその Core を選んだときだけ渡す）で、
    開発の版の祖先の commit の配布物のうち、 いちばん近い物（間の commit がいちばん少ない物）を使う。 clone に開発の版の
    commit が無い・開発の版が Release のタグの commit なのに配布物が無い・祖先の配布物が無い・同じ近さの物が 2 つある・祖先かを
    確かめられないときは止める。 使う配布物と同じタグの dir がほかの置き場にも在れば（中身を読めなくても・commit が違っても）、
    どちらを使うか決められないので止める（MirumeAI/.github#274）。"""
    w = f"{what} " if what.isascii() else what          # 「PDM の」・「撮像側の」
    where = "・".join(str(place) for place in places)
    found = []
    for place in places:
        for rj in sorted(place.glob("*/release.json")):
            try:
                data = json.loads(rj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and isinstance(data.get("commit"), str) and HEX40.fullmatch(data["commit"]):
                found.append((rj.parent, data))

    def single(rel: Path) -> None:
        """使う配布物と同じタグの dir が、 ほかの置き場にも在れば止める。"""
        twins = tagged_bundles(places, rel.name)
        if len(twins) > 1:
            raise Stop(f"{w}の配布物 {rel.name} が、 置き場の前の名前と新しい名前の両方に在ります: {'・'.join(map(str, twins))}"
                       "（どちらを使うか決められません。 人が確かめて 1 つにしてから流す）")

    exact = [(rel, data) for rel, data in found if data["commit"] == commit]
    for rel, _data in exact:
        single(rel)
    if len(exact) > 1:
        raise Stop(f"{w}の開発の版（{commit[:12]}）の配布物が {len(exact)} つあります: {', '.join(str(p) for p, _ in exact)}")
    if exact:
        rel, data, ahead = exact[0][0], exact[0][1], 0
    else:
        if clone is None:
            raise Stop(f"{w}の版（{commit[:12]}。 versions.yaml）の Product Release の配布物が {where} にありません"
                       "（配布物の無い版は入れない。 祖先の配布物へ回るのは開発中の固定だけ。 Release の配布物を置いてから流す）")
        if not git(clone, "cat-file", "-t", f"{commit}^{{commit}}", check=False):
            raise Stop(f"{w}の clone（{clone}）に、 開発の版の commit {commit[:12]} がありません（"
                       f"{NOFETCH}）")
        tags = [t for t in git(clone, "tag", "--points-at", commit, check=False).split() if RELEASE_TAG.fullmatch(t)]
        if tags:
            raise Stop(f"{w}の開発の版（{commit[:12]}）は Release（{', '.join(tags)}）の commit ですが、 その配布物が "
                       f"{where} にありません（Release した版は、 配布物を置いて〔写すときは sha256 で確かめて〕使う）")
        near = []
        for rel, data in found:
            r = subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", data["commit"], commit],
                               capture_output=True, text=True)
            if r.returncode == 1:
                continue                    # 祖先でない
            if r.returncode != 0:
                raise Stop(f"配布物 {rel.name} の commit が開発の版の祖先かを確かめられません: {r.stderr.strip()}")
            near.append((int(git(clone, "rev-list", "--count", f"{data['commit']}..{commit}")), rel, data))
        if not near:
            raise Stop(f"{w}の開発の版（{commit[:12]}）と、 その祖先の commit の Product Release の配布物が {where} に"
                       "ありません（配布物の無い版は入れない。 Release の配布物を置いてから流す）")
        near.sort(key=lambda x: x[0])
        if len(near) > 1 and near[0][0] == near[1][0]:
            raise Stop(f"{w}の開発の版（{commit[:12]}）にいちばん近い配布物が 2 つあります: {near[0][1]}・{near[1][1]}")
        ahead, rel, data = near[0]
    single(rel)
    if not isinstance(data.get("version"), str) or not data["version"]:
        raise Stop(f"配布物の記録に版がありません: {rel / 'release.json'}")
    return rel, data, ahead


def wheel_versions(wheelhouse: Path) -> "dict[str, str]":
    """wheelhouse の wheel の配布物の名前（正規化）→ 版。"""
    out = {}
    for whl in sorted(wheelhouse.glob("*.whl")):
        parts = whl.name[:-4].split("-")
        if len(parts) >= 5:
            out[normalize(parts[0])] = parts[1]
    return out


# ---------------------------------------------------------------- 撮像側の配布物

#: 撮像側の配布物の依存の lock（venv ごと。 配布物の根にある）
IA_LOCKS = {"web": "requirements-web.lock", "ai": "requirements-guard.lock"}
#: venv の中に写す lock（撮像側自身の行を外した物。 入れる命令に渡す）
VENV_LOCKS = {"web": ".mirume-ia-web.lock", "ai": ".mirume-ia-guard.lock"}
#: lock の 1 行（`名前==版 --hash=sha256:<64 桁>`。 hash は 1 つ以上。 名前は英数字で始まる物〔`-` で始まると pip が option と
#: して読む〕、 版は PEP 440 の字だけ〔`===`・`,`・`${…}`（pip が環境変数に置き換える）を通さない〕）
LOCK_LINE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9A-Za-z][0-9A-Za-z.+!_-]*)((?:\s+--hash=sha256:[0-9a-f]{64})+)")
#: SHA256SUMS の 1 行（`<64 桁>  <道>`）
SUMS_LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")
#: 配布物の中で、 SHA256SUMS に載らない物（SHA256SUMS そのものと、 その sha256 を持つ release.json）
SUMS_SELF = ("SHA256SUMS", "release.json")


def bundle_sums(release: Path, what: str, unlisted: "tuple[str, ...]" = SUMS_SELF,
                anchor: "tuple[str, str] | None" = None) -> "tuple[str, set[str]]":
    """配布物の束（`what` は文に出す名前）を `SHA256SUMS` と照らし、 （`SHA256SUMS` そのものの sha256, 載っている道の集まり）を
    返す（照らした中身と返す sha256 を同じ物にするため、 1 度だけ読む）。 `anchor`（錨の値, 合わないときの文）を渡すと、 読んだ
    すぐ後に `SHA256SUMS` の sha256 を錨と照らす（試しの束。 MirumeAI/.github#470 の決定 2-A）。 どの行も `<sha256>  <道>` の
    形で、 道は束の中の普通のファイル（絶対の道・`..`・`.`・空の段・リンク・重なり・`unlisted` の物を断る）で sha256 が同じ。
    束の中のほかのファイル（`unlisted` を除く）はどれも載っている（載っていない余分なファイル・リンク・普通のファイルでも dir でも
    ない物を断る）。"""
    sums = release / "SHA256SUMS"
    try:
        if sums.is_symlink():
            raise OSError("リンク")
        data = sums.read_bytes()
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise Stop(f"{what}の SHA256SUMS がありません（か読めません）: {sums}") from None
    digest = hashlib.sha256(data).hexdigest()
    if anchor is not None and digest != anchor[0]:
        raise Stop(anchor[1].replace("{digest}", digest[:12]))
    for path in sorted(release.rglob("*")):
        if path.is_symlink():
            raise Stop(f"{what}にリンクがあります: {path.relative_to(release).as_posix()}（{release}）")
        if not (path.is_file() or path.is_dir()):
            raise Stop(f"{what}に、 普通のファイルでも dir でもない物があります: {path.relative_to(release).as_posix()}（{release}）")
    root = release.resolve()
    listed = set()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        m = SUMS_LINE.fullmatch(line)
        rel = m.group(2) if m else ""
        steps = rel.split("/")
        if (not m or rel.startswith("/") or ".." in steps or "." in steps or "" in steps or rel in unlisted
                or rel in listed):
            raise Stop(f"{what}の SHA256SUMS の {n} 行目の形が違います: {sums}")
        path = release / rel
        if path.is_symlink() or not path.is_file() or not _inside(str(path), root):
            raise Stop(f"{what}の SHA256SUMS に書いたファイルがありません（かリンクです）: {rel}（{release}）")
        if sha256_file(path) != m.group(1):
            raise Stop(f"{what}のファイルの sha256 が SHA256SUMS と違います: {rel}（{release}）")
        listed.add(rel)
    for path in sorted(release.rglob("*")):
        rel = path.relative_to(release).as_posix()
        if path.is_file() and rel not in unlisted and rel not in listed:
            raise Stop(f"{what}に、 SHA256SUMS に載っていないファイルがあります: {rel}（{release}）")
    return digest, listed


def check_sums(release: Path) -> str:
    """撮像側の配布物を、 入れる前に `SHA256SUMS` と照らし（bundle_sums。 `SHA256SUMS` と `release.json` は載せない）、
    `SHA256SUMS` そのものの sha256 を返す。 2 つの lock が載っている。"""
    digest, listed = bundle_sums(release, "撮像側の配布物")
    for lock in IA_LOCKS.values():
        if lock not in listed:
            raise Stop(f"撮像側の配布物の SHA256SUMS に {lock} が載っていません（{release}）")
    return digest


def ia_sums_pin(repo: Path, data: dict, always: bool) -> "str | None":
    """撮像側の配布物の `SHA256SUMS` そのものと照らす値（versions.yaml の撮像側の節の `sha256sums_sha256`）。 版を versions.yaml
    から選んだとき（`always`）と、 使う配布物の commit が versions.yaml の撮像側の commit と同じときに要る（無い・64 桁の sha256
    でなければ止める）。 開発中の固定で別の commit の配布物を使うときは、 照らす値が無いので None（照らさずに知らせる）。"""
    path = repo / "versions.yaml"
    shipped = _versions_yaml(path).get(IA_KEY) if path.is_file() else None
    if not always and shipped != data.get("commit"):
        return None
    want = versions_yaml_value(path, IA_KEY, "sha256sums_sha256") if path.is_file() else None
    if not want or not HEX64.fullmatch(want):
        raise Stop(f"versions.yaml の撮像側の節（{IA_KEY}）に、 64 桁の sha256sums_sha256 がありません（撮像側の配布物の"
                   " SHA256SUMS と"
                   "照らす値。 Core の記録 releases/vX.Y.Z.json から写す）")
    return want


def bundle_lock(release: Path, name: str, pdm_wheels: "dict[str, str] | None" = None) -> "list[tuple[str, str, str]]":
    """撮像側の配布物の venv の lock（`IA_LOCKS[name]`）を照らし、 撮像側自身の行を外した（配布物の名前・版・行）の並びを返す。
    どの行も `名前==版 --hash=sha256:…` の形で、 撮像側自身の行（IA_DIST）が 1 つだけあること（無い・形の違う行・2 度出る名前・
    ほかの Core の名前〔前の名前の撮像側自身も〕・オプションの行は止める）。 判定の venv の門番の lock は、
    PDM の配布物の wheel と同じ名前を違う版で固定していれば止める（依存なしで入れるので、 PDM の配布物の版を入れ替えてしまう。
    `pdm_wheels` は PDM の配布物の wheel の名前 → 版）。"""
    path = release / IA_LOCKS[name]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"撮像側の配布物の {path.name} を読めません（{type(e).__name__}）") from None
    out, seen, bad, own = [], set(), [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = LOCK_LINE.fullmatch(line)
        if not m:
            bad.append(f"{n} 行目の形が違う（`名前==版 --hash=sha256:…` でない）")
            continue
        dist, ver = normalize(m.group(1)), m.group(2)
        if dist in seen:
            bad.append(f"{dist} が 2 度ある")
            continue
        seen.add(dist)
        if dist == IA_DIST:
            own.append(dist)
            continue
        if dist in CORE_DISTS:
            bad.append(f"{n} 行目は Core の配布物 {dist}")
            continue
        if pdm_wheels is not None and dist in pdm_wheels and pdm_wheels[dist] != ver:
            bad.append(f"{dist}=={ver} が PDM の配布物の {pdm_wheels[dist]} と違う（PDM の配布物の版を入れ替えます）")
            continue
        out.append((dist, ver, line))
    if not own:
        bad.append(f"撮像側自身（{IA_DIST}）の行が無い")
    if bad:
        raise Stop(f"撮像側の配布物の {path.name} を使えません: {'・'.join(bad)}")
    return out


# ---------------------------------------------------------------- venv の Python の版（MirumeAI/.github#632）
#
# venv の Python は、 使う判定側の Release の束の記録から決める（MirumeAI/development-docs#1073 の段 1）。 記録の build.python
# と本体の wheel の札が同じでなければ止め、 build.python の無い前の束は wheel の札で決める。 受ける版は PYTHONS だけ。 据え付けの
# 道具と同じ形（変えるときは両方を変える。 この道具の試験が並べて照らす）。

def record_python(data: object, what: str) -> "tuple[int, int] | None":
    """束の記録（release.json の中身）の build.python の版（X, Y）。 build か build.python が無ければ None（前の束。 呼び手が
    wheel の札で決める）。 形が違えば止める。"""
    build = data.get("build") if isinstance(data, dict) else None
    if not isinstance(build, dict) or "python" not in build:
        return None
    m = PY_RECORD.fullmatch(build["python"]) if isinstance(build["python"], str) else None
    if m is None:
        raise Stop(f"{what} の release.json の build.python が Python の版（X.Y.Z）ではありません")
    return int(m.group(1)), int(m.group(2))


def wheel_python(name: str) -> "tuple[int, int] | None":
    """wheel のファイルの名前の、 python の札と abi の札がどちらも同じ版の cpXY 1 つのときの版（X, Y）。 ほかは None。"""
    parts = name[:-4].split("-") if name.endswith(".whl") else []
    py, abi = (CP_TAG.fullmatch(parts[-3]), CP_TAG.fullmatch(parts[-2])) if len(parts) >= 5 else (None, None)
    if py is None or abi is None or py.groups() != abi.groups():
        return None
    return int(py.group(1)), int(py.group(2))


def abi_pythons(name: str) -> "set[tuple[int, int]]":
    """wheel のファイルの名前の abi の札のうち、 CPython の版に縛られた物（cpXY）の版の集まり（abi3・none は入れない）。"""
    parts = name[:-4].split("-") if name.endswith(".whl") else []
    if len(parts) < 5:
        return set()
    return {(int(m.group(1)), int(m.group(2))) for m in map(CP_TAG.fullmatch, parts[-2].split(".")) if m}


def other_pythons(names: "list[str]", version: "tuple[int, int]") -> "list[str]":
    """wheel のファイルの名前のうち、 CPython の版に縛られた abi の札を持ち、 その中に version が無い物。"""
    return [n for n in names if abi_pythons(n) and version not in abi_pythons(n)]


def py_text(version: "tuple[int, ...]") -> str:
    return ".".join(map(str, version))


def bundle_python(data: object, wheel: str, what: str) -> "tuple[int, int]":
    """判定側の束の Python の版。 本体の wheel の札（cpXY-cpXY）で読み、 記録の build.python があれば同じでなければ止める
    （build.python の無い前の束は札だけで決める）。 札が cpXY-cpXY でない・受けない版（PYTHONS の外）なら止める。"""
    tag = wheel_python(wheel)
    if tag is None:
        raise Stop(f"{what} の本体の wheel の札が、 CPython の版の札（cpXY-cpXY）ではありません: {wheel}")
    recorded = record_python(data, what)
    if recorded is not None and recorded != tag:
        raise Stop(f"{what} の release.json の build.python（{py_text(recorded)}）が、 本体の wheel の札（{py_text(tag)}）と"
                   "違います")
    if tag not in PYTHONS:
        raise Stop(f"{what} は Python {py_text(tag)} の束です（venv の Python として受ける版は "
                   f"{'・'.join(map(py_text, PYTHONS))}）")
    return tag


def missing_python(version: "tuple[int, int]", why: str) -> str:
    """版の Python が機体に無いときの案内（何を入れればよいか。 道具は入れない）。"""
    v = py_text(version)
    return (f"Python {v} がありません（PATH に python{v} が無い。 {why}）。 この道具は Python を入れません。 Python {v} と、 "
            f"venv を作る部品（Ubuntu では python{v} と python{v}-venv の package。 Python {v} は {OS_PYTHONS[version]} の"
            "標準の python3）を入れてから流すか、 入れた Python を --python で渡す")


def bundles_python(sides: "dict[str, tuple[Path, dict]]", wheels: "tuple[Path, ...]" = (),
                   locked: "tuple[tuple[int, int], list[str], str] | None" = None) -> "tuple[tuple[int, int], str]":
    """venv の Python の版と、 それを決めた束の文（頭の説明の「venv の Python」。 #632）。 sides は使う Core の鍵 → （Product
    Release の束の dir, その release.json の中身）。 PDM の束を使うときは、 その記録と束の wheelhouse の PDM の配布物の wheel の
    札（bundle_python）で決め、 撮像側の束の build.python があれば同じでなければ止める。 Web の venv だけのときは撮像側の束の
    build.python で決める（無ければ止める）。 使う束の wheelhouse の wheel と wheels（試しの束の Core の wheel）の、 CPython の
    版に縛られた abi の札が、 その版でなければ止める。 locked（依存を載せた PDM の試しの束の〔deps.python, 依存の wheel の名前,
    文に出す名前〕。 #642）を渡すと、 PDM の版はその版で決め、 PDM の祖先の束の wheelhouse の代わりに依存の wheel を照らす（判定の
    venv の PDM の依存は祖先の束から入れない）。"""
    found: "dict[str, tuple[int, int] | None]" = {}
    names: "dict[str, list[str]]" = {}
    whats: "dict[str, str]" = {}
    for key, (release, data) in sides.items():
        if key == PDM_KEY and locked is not None:
            found[key], names[locked[2]], whats[key] = locked[0], sorted(locked[1]), locked[2]
            continue
        what = whats[key] = f"{SAY[key]}{' ' if SAY[key].isascii() else ''}の配布物 {release.name}"
        names[what] = sorted(p.name for p in (release / "wheelhouse").glob("*.whl"))
        if key == PDM_KEY:
            mains = [n for n in names[what] if normalize(n.split("-")[0]) == PDM_DIST]
            if len(mains) != 1:
                raise Stop(f"{what} の wheelhouse に、 {PDM_DIST} の wheel が 1 つではありません（venv の Python の版を決められません）")
            found[key] = bundle_python(data, mains[0], what)
        else:
            found[key] = record_python(data, what)
    pdm, ia = found.get(PDM_KEY), found.get(IA_KEY)
    if pdm is not None and ia is not None and ia != pdm:
        raise Stop(f"{whats[IA_KEY]} は Python {py_text(ia)} で組んだ物で、 {whats[PDM_KEY]} の Python {py_text(pdm)} と違います"
                   "（2 つの venv は同じ Python で作る。 撮像側と PDM の組合せを確かめる）")
    key = PDM_KEY if pdm is not None else IA_KEY
    version = found.get(key)
    if version is None:
        raise Stop(f"{whats[IA_KEY]} の release.json に build.python が無く、 Web の venv の Python の版を決められません（--only を"
                   "付けずに流すと、 PDM の配布物の記録で決めます）")
    if version not in PYTHONS:
        raise Stop(f"{whats[key]} は Python {py_text(version)} の束です（venv の Python として受ける版は "
                   f"{'・'.join(map(py_text, PYTHONS))}）")
    for what, files in (*names.items(), ("試しの束", [w.name for w in wheels])):
        odd = other_pythons(files, version)
        if odd:
            raise Stop(f"{what} に、 Python {py_text(version)} でない wheel があります: {odd[0]}（venv の Python は"
                       f" {whats[key]} の記録で決める）")
    return version, f"{whats[key]} は Python {py_text(version)} で組んだ物"


def choose_python(given: "str | None", version: "tuple[int, int]", why: str) -> "tuple[str, tuple[int, int, int]]":
    """venv を作る Python（given〔--python〕か、 無ければ PATH の python<版>）の、 リンクを辿った本体の道と、 その版。 無い・版が
    違えば止める（この道具は Python を入れない）。 venv はリンクでなく本体から作る（`python -m venv` は、 起こした道の置き場を
    venv の pyvenv.cfg の home に書くので、 リンクから作ると home がリンクの置き場になり、 venv の bin/python を辿った本体が
    home に無い形になる。 撮像側の起動の土台はその venv を断る。 home_problem。 MirumeAI/.github#652）。 名前だけ（例:
    --python python3.12）は、 PATH から探してから辿る。"""
    python = given or shutil.which(f"python{py_text(version)}")
    if not python:
        raise Stop(missing_python(version, why))
    found = python if os.sep in python else shutil.which(python)
    if not found:
        raise Stop(f"Python を流せません: {python}")
    python = os.path.realpath(found)
    pyver = python_version(python)
    if tuple(pyver[:2]) != version:
        raise Stop(f"Python {py_text(version)} で流してください（今は {py_text(pyver)}。 {why}）")
    return python, pyver


# ---------------------------------------------------------------- 小さな TOML の読み方（標準の部品だけ）
#
# 根の pyproject.toml を読む。 開発の機体の system の python3 が 3.10（Ubuntu 22.04）の間は tomllib が無く、 この道具は
# system の python3 でほかの部品を入れずに流すので、 標準の部品だけで書く。 据え付けの道具（deploy/bundle/install_venvs.py）
# の読み手を字のまま写した物（TomlError・_TOML_*・SCALAR・_Toml・read_toml。 変えるときは両方を変える。 この道具の試験が、
# 両方がある Repository で同じ形かを照らす）。 決まりは tomllib（TOML 1.0）と同じ形にし、 読めない書き方（複数行の文字列
# など）は止める。

class TomlError(ValueError):
    """読めない・形が違う TOML（人に見せる文。 何行目かを添える）。"""


_TOML_BARE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
#: 文字列と注釈で断る字（タブのほかの制御の字。 tomllib と同じ）
_TOML_CTRL = frozenset(chr(i) for i in range(32) if i != 9) | {chr(127)}
_TOML_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}
_TOML_TIME = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?"
#: 日付と時刻・時刻・数・真偽（tomllib と同じ順で照らす。 後ろの区切りは呼ぶ側が照らす）
_TOML_SCALAR = re.compile(
    "true|false"
    r"|[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    rf"(?:[Tt ]{_TOML_TIME}(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?"
    rf"|{_TOML_TIME}"
    r"|0(?:x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|b[01](?:_?[01])*|o[0-7](?:_?[0-7])*)"
    r"|[+-]?(?:0|[1-9](?:_?[0-9])*)(?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?"
    r"|[+-]?(?:inf|nan)")
#: 値を読まない字のままの物（日付・時刻・数・真偽）の印
SCALAR = object()


class _Toml:
    """read_toml の中身。 表は dict、 並びは list、 文字列は str、 ほかの字のままの物は SCALAR。"""

    def __init__(self, text: str):
        if text.startswith("﻿"):
            raise TomlError("1 行目: BOM があります")
        self.s, self.i = text.replace("\r\n", "\n"), 0
        self.data: dict = {}
        self.explicit: "set[tuple]" = set()      # 見出しか、 点でつないだ鍵で書いた表（もう見出しで書けない）
        self.frozen: "set[tuple]" = set()        # 行の中の表と並び（中にも、 後から足せない）
        self.pending: "list[tuple]" = []         # 今の節で点でつないだ鍵が書いた表（次の見出しで explicit にする）

    def fail(self, msg: str) -> TomlError:
        return TomlError(f"{self.s.count(chr(10), 0, self.i) + 1} 行目: {msg}")

    def peek(self, n: int = 1) -> str:
        return self.s[self.i:self.i + n]

    def skip_ws(self) -> None:
        while self.peek() in ("\t", " ") and self.peek():
            self.i += 1

    def skip_comment(self) -> None:
        if self.peek() == "#":
            end = self.s.find("\n", self.i)
            end = len(self.s) if end < 0 else end
            for j in range(self.i, end):
                if self.s[j] in _TOML_CTRL:
                    self.i = j
                    raise self.fail("注釈に使えない字があります")
            self.i = end

    def is_frozen(self, key: tuple) -> bool:
        return any(key[:n] in self.frozen for n in range(1, len(key) + 1))

    def nest(self, key: tuple, lists: bool = True, root: "dict | None" = None) -> dict:
        """key の表（無ければ作る）。 lists なら、 表の並びは最後の表をたどる。 表でない物にあたれば止める。"""
        cont = self.data if root is None else root
        for k in key:
            if k not in cont:
                cont[k] = {}
            cont = cont[k]
            if lists and isinstance(cont, list) and cont:
                cont = cont[-1]
            if not isinstance(cont, dict):
                raise self.fail(f"{'.'.join(key)} は表ではありません")
        return cont

    def parse(self) -> dict:
        header: tuple = ()
        while True:
            self.skip_ws()
            c = self.peek()
            if c == "":
                return self.data
            if c == "\n":
                self.i += 1
                continue
            if c == "[":
                self.explicit.update(self.pending)
                self.pending.clear()
                header = self.array_table() if self.peek(2) == "[[" else self.table()
                self.skip_ws()
            elif c in _TOML_BARE or c in "\"'":
                self.key_value(header)
                self.skip_ws()
            elif c != "#":
                raise self.fail("鍵・表の見出し・注釈のどれでもない行です")
            self.skip_comment()
            if self.peek() not in ("", "\n"):
                raise self.fail("1 つの行に 2 つ以上を書いています")

    def table(self) -> tuple:
        self.i += 1
        self.skip_ws()
        key = self.key()
        if self.peek() != "]":
            raise self.fail("表の見出しが ] で閉じていません")
        self.i += 1
        if key in self.explicit or self.is_frozen(key):
            raise self.fail(f"表 {'.'.join(key)} を 2 度書いています")
        self.explicit.add(key)
        self.nest(key)
        return key

    def array_table(self) -> tuple:
        self.i += 2
        self.skip_ws()
        key = self.key()
        if self.peek(2) != "]]":
            raise self.fail("表の並びの見出しが ]] で閉じていません")
        self.i += 2
        if self.is_frozen(key):
            raise self.fail(f"{'.'.join(key)} には後から足せません")
        # 新しい表の中は、 前の表で書いた表と行の中の物を書けるようにする（tomllib と同じ）
        self.explicit = {k for k in self.explicit if k[:len(key)] != key}
        self.frozen = {k for k in self.frozen if k[:len(key)] != key}
        self.explicit.add(key)
        cont = self.nest(key[:-1])
        if key[-1] in cont:
            if not isinstance(cont[key[-1]], list):
                raise self.fail(f"{'.'.join(key)} は表の並びではありません")
            cont[key[-1]].append({})
        else:
            cont[key[-1]] = [{}]
        return key

    def key_value(self, header: tuple) -> None:
        key, value = self.pair()
        for n in range(1, len(key)):
            if header + key[:n] in self.explicit:
                raise self.fail(f"表 {'.'.join(header + key[:n])} を点でつないだ鍵で書き直しています")
            self.pending.append(header + key[:n])
        if self.is_frozen(header + key[:-1]):
            raise self.fail(f"{'.'.join(header + key[:-1])} には後から足せません")
        nest = self.nest(header + key[:-1])
        if key[-1] in nest:
            raise self.fail(f"{'.'.join(header + key)} を 2 度書いています")
        if isinstance(value, (dict, list)):
            self.frozen.add(header + key)
        nest[key[-1]] = value

    def pair(self) -> "tuple[tuple, object]":
        key = self.key()
        if self.peek() != "=":
            raise self.fail("鍵の後に = がありません")
        self.i += 1
        self.skip_ws()
        return key, self.value()

    def key(self) -> tuple:
        parts = [self.key_part()]
        self.skip_ws()
        while self.peek() == ".":
            self.i += 1
            self.skip_ws()
            parts.append(self.key_part())
            self.skip_ws()
        return tuple(parts)

    def key_part(self) -> str:
        c = self.peek()
        if c and c in _TOML_BARE:
            start = self.i
            while self.peek() and self.peek() in _TOML_BARE:
                self.i += 1
            return self.s[start:self.i]
        if c in ("\"", "'") and c:
            return self.string()
        raise self.fail("鍵の書き方が違います")

    def string(self) -> str:
        quote = self.peek()
        if self.peek(3) == quote * 3:
            raise self.fail("複数行の文字列は読めません（1 行の文字列で書く）")
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if c == "":
                raise self.fail("文字列が閉じていません")
            if c == quote:
                self.i += 1
                return "".join(out)
            if c in _TOML_CTRL:
                raise self.fail("文字列に使えない字があります")
            if c == "\\" and quote == "\"":
                e = self.s[self.i + 1:self.i + 2]
                if e in ("u", "U"):
                    width = 4 if e == "u" else 8
                    digits = self.s[self.i + 2:self.i + 2 + width]
                    if len(digits) != width or any(d not in "0123456789abcdefABCDEF" for d in digits):
                        raise self.fail("文字列の \\u・\\U の後が 16 進ではありません")
                    code = int(digits, 16)
                    if not (code <= 0xD7FF or 0xE000 <= code <= 0x10FFFF):
                        raise self.fail("文字列の \\u・\\U が字ではありません")
                    out.append(chr(code))
                    self.i += 2 + width
                    continue
                if e not in _TOML_ESCAPES:
                    raise self.fail("文字列に読めない \\ があります")
                out.append(_TOML_ESCAPES[e])
                self.i += 2
                continue
            out.append(c)
            self.i += 1

    def value(self) -> object:
        c = self.peek()
        if c in ("\"", "'") and c:
            return self.string()
        if c == "[":
            return self.array()
        if c == "{":
            return self.inline_table()
        m = _TOML_SCALAR.match(self.s, self.i)
        if not m or not m.group():
            raise self.fail("値の書き方が違います")
        self.i = m.end()
        return SCALAR

    def skip_array_space(self) -> None:
        while True:
            start = self.i
            while self.peek() and self.peek() in " \t\n":
                self.i += 1
            self.skip_comment()
            if self.i == start:
                return

    def array(self) -> list:
        self.i += 1
        out: list = []
        self.skip_array_space()
        if self.peek() == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value())
            self.skip_array_space()
            c = self.peek()
            if c == "]":
                self.i += 1
                return out
            if c != ",":
                raise self.fail("並びが閉じていません（, か ] が要る）")
            self.i += 1
            self.skip_array_space()
            if self.peek() == "]":
                self.i += 1
                return out

    def inline_table(self) -> dict:
        self.i += 1
        out: dict = {}
        frozen: "set[tuple]" = set()
        self.skip_ws()
        if self.peek() == "}":
            self.i += 1
            return out
        while True:
            key, value = self.pair()
            if any(key[:n] in frozen for n in range(1, len(key) + 1)):
                raise self.fail(f"行の中の表の {'.'.join(key)} には後から足せません")
            nest = self.nest(key[:-1], lists=False, root=out)
            if key[-1] in nest:
                raise self.fail(f"行の中の表に {'.'.join(key)} が 2 度あります")
            nest[key[-1]] = value
            self.skip_ws()
            c = self.peek()
            if c == "}":
                self.i += 1
                return out
            if c != ",":
                raise self.fail("行の中の表が閉じていません（, か } が要る。 行をまたがない）")
            if isinstance(value, (dict, list)):
                frozen.add(key)
            self.i += 1
            self.skip_ws()


def read_toml(text: str) -> dict:
    """TOML の文を読む（tomllib と同じ決まりの、 この読み手が読める書き方だけ。 読めなければ TomlError）。"""
    try:
        return _Toml(text).parse()
    except RecursionError:
        raise TomlError("入れ子が深すぎます") from None


# ---------------------------------------------------------------- 製品のパッケージ（案件に依る所）

def parts_head(group: str) -> "str | None":
    """群の名前が始まる、 今の差し込みの群の頭（PARTS_HEADS のどれか。 無ければ None）。 頭は `.` まで含めた字で照らす（撮像側の
    群 `mirumeai_gdm_inspection_engine.*` は、 `.` を外した判定側の頭で始まる。 `.` の無い似た名前の群は、 どちらの群でもない。
    #803）。"""
    return next((head for head in PARTS_HEADS if group.startswith(head)), None)


def read_declaration(repo: Path) -> dict:
    """根の pyproject.toml の、 案件に依る所（製品の名前・Python の名前・extra・部品の登録）。 形が違えば止める。 読み手と
    形の決まりは据え付けの道具の read_declaration と同じ（この道具は [tool.mirumeai] を読まない）。 部品の登録は、 群ごとに
    名前と入口の組の並びで返す（入口を変えたときも、 venv の登録が古いと分かるように）。 群は今の差し込みの群の頭
    （PARTS_HEADS。 判定側の PARTS_GROUP と撮像側の ENGINE_PARTS_GROUP。 #803）で始まる物（頭は parts_head で `.` まで含めて
    照らす。 据え付けの道具も同じ群を読む。 #805）。 段 6 で外した前の頭（FORMER_PARTS_GROUP）の群を書いた宣言は止める
    （GDM は段 6〔v0.11.0〕から前の頭の群を読まないので、 黙って読み飛ばさない。 #284）。"""
    path = repo / "pyproject.toml"
    if path.is_symlink() or not path.is_file():
        raise Stop("根に pyproject.toml がありません（製品のパッケージの宣言を読む）")
    try:
        data = read_toml(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise Stop("pyproject.toml を UTF-8 で読めません") from None
    except OSError as e:
        raise Stop(f"pyproject.toml を読めません（{type(e).__name__}）") from None
    except TomlError as e:
        raise Stop(f"pyproject.toml を読めません（{e}）") from None
    project = data.get("project")
    if not isinstance(project, dict):
        raise Stop("pyproject.toml に [project] がありません")
    name = project.get("name")
    if not isinstance(name, str) or not PRODUCT_NAME.fullmatch(name):
        raise Stop("pyproject.toml の [project].name に、使えない字があります（英字で始まり、英数字と _- だけ）")
    extras = project.get("optional-dependencies", {})
    if not isinstance(extras, dict) or any(
            not DECL_NAME.fullmatch(k) or not isinstance(v, list) or not all(isinstance(x, str) for x in v)
            for k, v in extras.items()):
        raise Stop("pyproject.toml の [project.optional-dependencies] の形が違います（名前ごとに、要求の文字列の並び）")
    groups = project.get("entry-points", {})
    if not isinstance(groups, dict):
        raise Stop("pyproject.toml の [project.entry-points] の形が違います")
    parts: "dict[str, list[list[str]]]" = {}
    for group, table in groups.items():
        if group.startswith(FORMER_PARTS_GROUP):
            raise Stop(f"pyproject.toml の [project.entry-points.\"{group}\"] は前の頭の群です（段 6 で外しました。 GDM は段 6"
                       f"〔v0.11.0〕から前の頭の群を読まないので、 {PARTS_GROUP}{group[len(FORMER_PARTS_GROUP):]} で書く）")
        head = parts_head(group)
        if head is None:
            continue
        if not DECL_NAME.fullmatch(group[len(head):]) or not isinstance(table, dict) or not table or any(
                not DECL_NAME.fullmatch(k) or not isinstance(v, str) for k, v in table.items()):
            raise Stop(f"pyproject.toml の [project.entry-points.\"{group}\"] の形が違います（名前ごとに、入口の文字列）")
        parts[group] = sorted([k, v] for k, v in table.items())
    return {"name": name, "package": name.replace("-", "_"), "extras": sorted(extras), "parts": parts}


def product_version(repo: Path, package: str) -> str:
    """clone の製品のパッケージの版（`src/<パッケージ>/__init__.py` の `__version__`。 行で読む。 製品の束を作る道具と同じ
    読み方）。"""
    path = repo / "src" / package / "__init__.py"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"src/{package}/__init__.py を読めません（{type(e).__name__}）") from None
    version = re.search(r'(?m)^__version__ = "([^"]+)"$', text)
    if version is None:
        raise Stop(f"src/{package}/__init__.py に __version__ がありません")
    return version.group(1)


#: venv の中で、 名指しした配布物の記録（dist-info・egg-info）ごとに、 版と、 名指しした頭（2 つ目からの引数のどれか。 `.` まで
#: 含めた字で照らす）で始まる群ごとの登録（群 → [名前, 入口] の並び）を JSON で出す。 editable で入れると、 venv の記録と、
#: clone の `src/` の `.egg-info`（2 つの venv で分け合う）の 2 つが見える（PDM と撮像側は同じ版の 2 つを 1 つと数え、 登録が
#: 食い違えば止める）。 1 行目は試験の偽物が見分ける印
RECORDS_MARK = "# make_venvs: records"
_RECORDS = RECORDS_MARK + """
import importlib.metadata as m, json, re, sys
want = re.sub(r"[-_.]+", "-", sys.argv[1]).lower()
heads = tuple(sys.argv[2:])
found = []
for d in m.distributions():
    if re.sub(r"[-_.]+", "-", d.metadata["Name"] or "").lower() == want:
        groups = {}
        for e in d.entry_points:
            if e.group.startswith(heads):
                groups.setdefault(e.group, []).append([e.name, e.value])
        found.append([d.version, {g: sorted(v) for g, v in groups.items()}])
print(json.dumps(found))
"""


def _records_shape(found) -> bool:
    return isinstance(found, list) and bool(found) and all(
        isinstance(r, list) and len(r) == 2 and isinstance(r[0], str) and isinstance(r[1], dict)
        and all(isinstance(g, str) and isinstance(v, list)
                and all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x) for x in v)
                for g, v in r[1].items())
        for r in found)


def product_problem(py: Path, repo: Path, run) -> "tuple[str, bool] | None":
    """venv の製品のパッケージの記録（版と部品の登録）が、 clone の宣言と合わないとき、 その文と、 入れ直せば直るか。 合えば
    None。 PDM と撮像側は部品を配布物の登録から読むので、 登録を足した・変えた・外した後に入れ直さないと、 古い登録のまま動く
    （撮像側は名指しした登録が無ければ起動を止める）。 照らす群は、 今の差し込みの群の頭（PARTS_HEADS。 判定側の PARTS_GROUP と
    撮像側の ENGINE_PARTS_GROUP。 #803）と、 段 6 で外した前の頭（FORMER_PARTS_GROUP）で始まる群のすべて（宣言に無い群の登録も
    古いと見る。 宣言は前の頭の群を持たないので、 前の頭の群への登録は、 いつも古い登録。 GDM の v0.10.0 は前の頭の群も読むので、
    照らしを狭めない。 #281 の Reviewer A・B）。 製品のパッケージは 2 つの venv に同じ木から editable で入るので、 どちらの venv の
    記録にも両方の群の登録が載る。 Web の venv では撮像側（検査の Web アプリ・カメラの子の処理）が撮像側の群を、 判定の venv では
    PDM が判定側の群を、 撮像側の判定の子の処理が撮像側の群（結果の受け手）を読むので、 どちらの venv でも両方の頭の群を照らす
    （前からの判定側の群の照らしを Web の venv で狭めない）。 PDM が残す部品の記録には配布物の
    版が入るので、 版を上げた後に入れ直さないと、 古い版の記録を残す。 editable の記録は 2 つの venv と clone の
    `src/*.egg-info` で分け合うので、 版の食い違いは、 2 つの venv で一緒に入れ直せば直る。 記録は venv の記録と clone の
    `src/*.egg-info` の両方を照らすので、 入れ直した後に .egg-info の登録が宣言と揃わなければ合わない（撮像側は、 名指しした
    配布物の editable の記録と .egg-info の登録が食い違うと止まる。 #803）。"""
    try:
        decl = read_declaration(repo)
        version = product_version(repo, decl["package"])
    except Stop as e:
        return f"製品のパッケージの宣言（根の pyproject.toml と版）を読めません: {e}", False
    try:
        found = json.loads(run([str(py), "-I", "-c", _RECORDS, decl["name"], *PARTS_HEADS, FORMER_PARTS_GROUP],
                               capture=True) or "null")
    except ValueError:
        found = None
    if not _records_shape(found):
        return "製品のパッケージの配布物の記録が venv にありません（か読めません）", False
    versions = sorted({v for v, _ in found})
    if versions != [version]:
        if len(found) > 2:
            return f"製品のパッケージの配布物の記録が {len(found)} つあり、 版が食い違います（PDM は止まります）", False
        return (f"製品のパッケージの配布物の記録の版（{'・'.join(versions)}）が、 clone の版（{version}）と違います（版を"
                "上げた後は、 製品のパッケージを 2 つの venv で一緒に入れ直す。 --check でなければ、 この道具が入れ直します）"), True
    want = decl["parts"]
    stale = sorted({g for _v, parts in found for g in set(parts) | set(want) if parts.get(g, []) != want.get(g, [])})
    if stale:
        return (f"製品のパッケージの部品の登録（群 {'・'.join(stale)}）が、 根の pyproject.toml と合いません（登録を足した・"
                "変えた・外したら、 製品のパッケージを入れ直す。 --check でなければ、 この道具が入れ直します）"), True
    return None


def venv_python(venvs: Path, name: str) -> Path:
    """この道具の印のある venv の python。 無い・流せない（リンクの先が消えた など）ときは、 traceback でなく理由を言って
    止める（venv は消さない）。"""
    py = venvs / name / "bin" / "python"
    if not os.access(py, os.X_OK):
        raise Stop(f"{where(venvs)}/{name} にこの道具の印があるのに python がありません（確かめられません。 印のある {where(venvs)}/{name} を"
                   "人が確かめて消してから、 作り直します）")
    return py


def _records(venvs: Path, name: str, repo: Path, run) -> "tuple[str, bool] | None":
    """venv の製品のパッケージの記録の照らし（product_problem）。 venv の python を流せないときは、 traceback でなく理由を
    言って止める。"""
    try:
        return product_problem(venvs / name / "bin" / "python", repo, run)
    except OSError as e:
        raise Stop(f"{where(venvs)}/{name} の python を流せません（{type(e).__name__}。 記録を照らせません。 印のある {where(venvs)}/{name} を"
                   "人が確かめて消してから、 作り直します）") from None


# ---------------------------------------------------------------- git と作業ツリー

def git(cwd: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Stop(f"git {' '.join(args)} が落ちました（{cwd}）: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


#: 組の venv の Core の作業ツリーが無いときに止める文（移る間の決まり。 2026-12-17 の利用者の決定 6-A。 MirumeAI/.github#470）
NEW_TREE_STOP = ("この道具は .venvs/src/ に Core の作業ツリーを新しく作りません（移る間は、 案件のフォルダの Core の clone から"
                 " .venvs/src/ を新しく作らない決まり。 MirumeAI/development-docs の目標構造の「移る間」・#1064。 2026-12-17 の利用者の"
                 "決定 6-A。 MirumeAI/.github#470）。 今ある作業ツリーでの入れ直しは通します。 組の venv を作り直す・Core の版を"
                 "替えるときは、 運用の決まりのとおり人に聞く（組を Core の配布物から入れる形に移すのは目標構造の「移る順」の 4 で、"
                 " 人に聞いてから --release で入れ直す。 MirumeAI/.github#520）")


def worktree_state(clone: Path, dest: Path, commit: str) -> str:
    """作業ツリーの今: 'ok'（その commit で、 追跡しているファイルに変更が無い）・'none'（まだ無い。 この道具は作らない。
    NEW_TREE_STOP）。 合わなければ止める。 commit が違うときの案内は、 外す前の確かめ（Git の外の物が無いこと）と、 外した後は
    この道具が作り直さないことを言う（MirumeAI/.github#438・#470）。"""
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or not (dest / ".git").exists():
            raise Stop(f"作業ツリーの場所に別の物があります: {dest}")
        if git(dest, "rev-parse", "HEAD") != commit:
            raise Stop(f"作業ツリーの commit が開発の版と違います: {dest}（{NEW_TREE_STOP}。 人が作業ツリーを外すと決めたときは、"
                       f" 先に venv のリンク（{dest}/.venv など。 リンクだけを rm で消す）を外し、 `git -C {dest} status --porcelain"
                       " --ignored --untracked-files=normal` で何も出ないこと（Git の外の物が無いこと）を確かめてから、 `--force` を"
                       f"付けずに `git -C {clone} worktree remove {dest}` で外す。 外した後、 この道具は作業ツリーを作り直しません）")
        if git(dest, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"):
            raise Stop(f"作業ツリーに commit していない変更があります: {dest}")
        return "ok"
    if not (clone / ".git").exists():
        raise Stop(f"Core の clone がありません: {clone}")
    if not git(clone, "cat-file", "-t", f"{commit}^{{commit}}", check=False):
        raise Stop(f"clone（{clone}）に commit {commit[:12]} がありません（{NOFETCH}）")
    return "none"


def check_case(case: Path, repo: Path) -> None:
    """案件のフォルダ（この Repository の親）が、 本当にこの Repository の案件のフォルダか。 この Repository の Git の dir
    （`git rev-parse --git-common-dir`。 作業ツリーなら元の clone の物）が、 その中に無ければ止める（別の場所へ写した木や、
    ほかの案件のフォルダの clone の作業ツリーから流して、 違う所に .venvs/ を作らない）。"""
    common = git(repo, "rev-parse", "--git-common-dir", check=False)
    if not common:
        raise Stop(f"{repo} は Git の Repository ではありません（案件のフォルダの中の clone か作業ツリーから流す）")
    path = Path(common) if Path(common).is_absolute() else repo / common
    if not _inside(str(path), case):
        raise Stop(f"この Repository の Git の dir（{path.resolve()}）が、 案件のフォルダ（{case}）の中にありません"
                   "（案件のフォルダの中の clone か、 その作業ツリーから流す）")


# ---------------------------------------------------------------- venv の印とリンク

def venv_state(venv: Path, want: dict) -> str:
    """venv の今: 'none'・'same'（印が今の計画と同じ）・'other'（この道具が別の計画で作った）・'partial'（途中で止まった）・
    'former'（Core の鍵を段 6 で替える前の印〔形の版が SCHEMA でない〕。 この道具は前の鍵を読めないので、 作り直しが要る。
    MirumeAI/.github#281）・'home'（完了の印でも、 venv の Python を辿った本体が pyvenv.cfg の home に無い〔リンクの Python
    から作った物など〕。 撮像側の起動の土台が断るので、 作り直しが要る。 印が今の計画と違っても、 こちらを返す。 home_problem。
    MirumeAI/.github#652）。 印の無い物（人や別の道具が作った物）は止める（消さない）。 印の製品のパッケージの名前
    （`product_name`）が今の物と違う venv（同じ案件のフォルダに置いた別の製品の物）も止める（--rebuild でも消さない）。 名前の
    無い前の形の印は、 ほかが今の計画と同じときだけ受け（流せば finish が名前を書き足す）、 違えば、 どの製品の物かを確かめ
    られないので止める。"""
    if not (venv.exists() or venv.is_symlink()):
        return "none"
    mark = venv / MARK
    if venv.is_symlink() or not mark.is_file():
        raise Stop(f"{venv} は、 この道具が作った venv ではありません（印 {MARK} が無い）。 消すかは人が決めます")
    try:
        have = json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "partial"                    # 印を書く途中で落ちた（中身を読めない）
    if not isinstance(have, dict):
        return "partial"
    name = have.get("product_name")
    if name is not None and name != want.get("product_name"):
        raise Stop(f"{venv} は、 別の製品のパッケージ（{name}）の venv です。 --rebuild でも消しません（消すかは人が決めます）")
    rest = {k: v for k, v in have.items() if k != "complete"}
    if name is None and "product_name" in want:
        if rest != {k: v for k, v in want.items() if k != "product_name"}:
            raise Stop(f"{venv} の印に製品のパッケージの名前がありません（前の形の印）。 どの製品の venv かを確かめられないので、"
                       " --rebuild でも消しません（この製品の物なら、 人が消してから流す）")
        rest = {**rest, "product_name": want["product_name"]}
    if have.get("complete") is not True:
        return "partial"
    if have.get("schema") != want.get("schema"):
        return "former"
    if home_problem(venv) is not None:
        return "home"
    return "same" if rest == want else "other"


#: venv の設定のファイル（`python -m venv` が書く。 `home` は venv を作った基の Python の置き場）
PYVENV_CFG = "pyvenv.cfg"


def home_problem(venv: Path) -> "str | None":
    """venv の Python が、 撮像側の起動の土台（`mirumeai_gdm_inspection_engine/launch_base/code_places.py` の `base_python`）の
    照らしに外れる形か。 土台は、 venv の `bin/python` と、 `bin/` の `python` で始まるリンクを辿った本体の置き場が
    `pyvenv.cfg` の `home` でなければ断る（Python は本体の置き場から標準のライブラリを探す）。 PATH のリンクの Python から
    venv を作ると、 `home` がリンクの置き場になって外れる（MirumeAI/.github#652。 今は choose_python が本体から作る）。
    `pyvenv.cfg` が無い・読めない・`home` の行が 1 つでないときも外れる（土台が断る）。 外れる理由の文を返す（合えば
    None）。 `bin/python` が無い venv は照らさない（印があるのに python が無い venv は、 今のとおり venv_python が理由を
    言って止め、 人が確かめて消す）。"""
    bindir = venv / "bin"
    if not os.path.lexists(bindir / "python"):
        return None
    try:
        text = (venv / PYVENV_CFG).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return f"{PYVENV_CFG} がありません（か読めません）"
    homes = [value.strip() for key, sep, value in (line.partition("=") for line in text.splitlines())
             if sep and key.strip().lower() == "home"]
    if len(homes) != 1:
        return f"{PYVENV_CFG} の home の行が 1 つでありません（{len(homes)} 行）"
    try:
        names = sorted(n for n in os.listdir(bindir) if n.startswith("python"))
    except OSError:
        return "bin/ を読めません"
    for name in names:
        exe = bindir / name
        if name != "python" and not exe.is_symlink():
            continue
        final = os.path.realpath(exe)
        if os.path.dirname(final) != homes[0]:
            return f"bin/{name} を辿った本体 {final} が、 {PYVENV_CFG} の home（{homes[0]}）にありません"
    return None


def write_mark(venv: Path, want: dict, complete: bool) -> None:
    (venv / MARK).write_text(json.dumps({**want, "complete": complete}, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")


def remove_venv(venv: Path, venvs: Path) -> None:
    """この道具の印のある venv だけを消す（置き場〔組の `.venvs/`・試しの `.venvs/try/`〕の直下の web・ai・mv に限る）。"""
    if venv.parent != venvs or venv.name not in (*VENVS, MV_VENV) or venv.is_symlink() or not (venv / MARK).is_file():
        raise Stop(f"消せません（この道具が作った {where(venvs)}/ の venv ではない）: {venv}")
    shutil.rmtree(venv)


def ensure_link(path: Path, target: str, dry: bool) -> str:
    """作業ツリーの venv のリンク（相対）。 別の物があれば止める（消さない）。"""
    if path.is_symlink():
        if os.readlink(path) == target:
            return "ok"
        raise Stop(f"{path} は別の所（{os.readlink(path)}）を指しています")
    if path.exists():
        raise Stop(f"{path} がリンクでなくあります（消すかは人が決めます）")
    if not dry:
        path.symlink_to(target)
    return "made"


def _inside(path: str, top: Path) -> bool:
    if not path:
        return False
    try:
        Path(path).resolve().relative_to(top.resolve())
        return True
    except (ValueError, OSError):
        return False


# ---------------------------------------------------------------- 入れる

def pip_env() -> "dict[str, str]":
    """道具が流す命令（pip・venv と、 入れた venv の照らし）に渡す環境（PIP_・_PIP_・PYTHON で始まる名前を外し、 pip の設定の
    ファイルを読まない。 pip の環境変数・設定のファイル・内部の名前〔_PIP_〕から、 入れる先・取る先・入れ方・信じる CA を
    変えさせず、 PYTHONPATH の上の物を「入っている」と見なさせない。 通信の名前〔REQUESTS_CA_BUNDLE・SSL_CERT_FILE・proxy
    など〕は、 網によって要るので外さない。 据え付けの道具の pip_env と同じ形）。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PIP_", "_PIP_", "PYTHON"))}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INPUT="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    return env


class Runner:
    """命令を流し、 出力を記録のファイルに書く（`log` が None なら書かない。 --check）。 どの命令にも、 絞った環境（pip_env）
    を渡す（命令の形で pip を見分けると、 見分けの漏れで絞らない環境の pip が流れうるため）。"""

    def __init__(self, log: "Path | None"):
        self.log = log

    def __call__(self, cmd: "list", cwd: "Path | None" = None, capture: bool = False) -> str:
        cmd = [str(c) for c in cmd]
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(f"\n$ {' '.join(cmd)}\n")
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, env=pip_env())
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(r.stdout + r.stderr)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
            where = f"。 全体は {self.log}" if self.log is not None else ""
            raise Stop(f"落ちました: {' '.join(cmd[:6])} …（{' / '.join(tail)}{where}）")
        return r.stdout if capture else ""


def _pip(py: Path, *general: str) -> "list[str]":
    """venv の pip で入れる命令の頭（`python -I -m pip`。 `general` は pip の全体の option）。"""
    return [str(py), "-I", "-m", "pip", *general, "--disable-pip-version-check", "install", "--no-input"]


def _bundle_install(py: Path, release: Path, lock: Path) -> "list[str]":
    """撮像側の配布物の wheelhouse から、 venv の中に写した lock のとおりに入れる命令（pip の環境変数と利用者の設定を読まず
    〔--isolated〕・index を使わず〔--no-index〕・源から組まず〔--only-binary〕・lock の hash で照らし〔--require-hashes〕・
    依存をたどらない〔--no-deps〕。 設定のファイルは、 環境の `PIP_CONFIG_FILE=os.devnull` で読まない）。"""
    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(release / "wheelhouse"),
                                     "--require-hashes", "--no-deps", "-r", str(lock)]


def write_lock(venv: Path, name: str, lines: "list[tuple[str, str, str]]") -> Path:
    """撮像側自身の行を外した lock を venv の中に書く（入れる命令に渡す）。"""
    path = venv / VENV_LOCKS[name]
    path.write_text("".join(line + "\n" for _, _, line in lines), encoding="utf-8")
    return path


def build_web(venv: Path, ia: Path, repo: Path, ia_release: Path, lock: Path, run, contract: "Path | None" = None) -> None:
    """作った venv（空）に入れる。 撮像側の依存は撮像側の配布物の lock（撮像側自身の行を外した物）から index なしで、
    撮像側の開発の版に約束の配布物の一覧があれば（contract は venv の中に写したその lock。 #692）作業ツリーの置き場から hash で、
    撮像側と製品のパッケージは依存なしの editable で。"""
    py = venv / "bin" / "python"
    run(_bundle_install(py, ia_release, lock))
    if contract is not None:
        run(_contract_install(py, ia / GDM_CONTRACT_HOUSE, contract))
    run(_pip(py) + ["--no-deps", "-e", str(ia)])
    run(_pip(py) + ["--no-deps", "-e", str(repo)])


def build_ai(venv: Path, ia: Path, pdm: Path, repo: Path, release: Path, version: str, ia_release: Path, lock: Path,
             run, contract: "Path | None" = None) -> None:
    """作った venv（空）に入れる。 配布物は、 venv を作る前に照らしてある（plan と create）。 順: PDM の配布物 → PDM・撮像側を
    依存なしの editable で → 門番の依存（撮像側の配布物の門番の lock。 PDM の配布物と食い違う物は計画の時に止めてある）→
    撮像側の開発の版に約束の配布物の一覧があれば、 作業ツリーの置き場から hash で（contract は venv の中に写したその lock。
    #692）→ 製品のパッケージを依存なしの editable で。 PDM の配布物の wheel が在ることは、 計画の時に照らしてある（pdm_wheel）。"""
    py = venv / "bin" / "python"
    # Core を名前で入れるのはここだけ: 配布物の wheelhouse の wheel だけから入れる（--isolated・--no-index・--only-binary）
    run(_pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(release / "wheelhouse"),
                                  f"{PDM_DIST}[web]=={version}"])
    run(_pip(py) + ["--no-deps", "-e", str(pdm)])
    run(_pip(py) + ["--no-deps", "-e", str(ia)])
    run(_bundle_install(py, ia_release, lock))
    if contract is not None:
        run(_contract_install(py, ia / GDM_CONTRACT_HOUSE, contract))
    run(_pip(py) + ["--no-deps", "-e", str(repo)])


# ---------------------------------------------------------------- 確かめる

def installed(py: Path, run) -> "dict[str, str]":
    code = ("import importlib.metadata as m, json; "
            "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions() if d.metadata['Name']}))")
    return {normalize(k): v for k, v in json.loads(run([str(py), "-I", "-c", code], capture=True) or "{}").items()}


#: venv の中で、 配布物の依存（`extra` の組を含む）が入っている版で満たされるかを照らす（`pip check` は extra の組の依存を
#: 照らさないため）。 合わない依存の文の並びを JSON で出す
_UNMET = """import importlib.metadata as m, json, sys
try:
    from packaging.requirements import Requirement
except ImportError:
    from pip._vendor.packaging.requirements import Requirement
dist, extra = sys.argv[1], sys.argv[2]
bad = []
for text in m.requires(dist) or []:
    req = Requirement(text)
    if req.marker is not None and not req.marker.evaluate({"extra": extra}):
        continue
    try:
        have = m.version(req.name)
    except m.PackageNotFoundError:
        bad.append(req.name + " が無い")
        continue
    if not req.specifier.contains(have, prereleases=True):
        bad.append(req.name + " " + have + " が " + str(req.specifier) + " に合わない")
print(json.dumps(bad, ensure_ascii=False))
"""


def unmet(py: Path, dist: str, extra: str, run) -> "list[str]":
    """配布物 `dist` の依存（`extra` の組を含む）のうち、 venv に入っている版で満たされない物。"""
    return [str(x) for x in json.loads(run([str(py), "-I", "-c", _UNMET, dist, extra], capture=True) or "[]")]


def origin(py: Path, module: str, run) -> str:
    """venv の中で、 モジュールの居場所（読み込まずに探す。 無ければ空）。"""
    code = ("import importlib.util as u, sys; s = u.find_spec(sys.argv[1]); "
            "print(s.origin if s and s.origin else '')")
    return run([str(py), "-I", "-c", code, module], capture=True).strip()


def doctor_command(name: str, venv: Path, package: str) -> "list[str]":
    """製品のパッケージの命令 `doctor` を、 その venv の python で流す形（`python -I -m <Python の名前> doctor`。 判定の venv は
    `--judge-venv`。 据え付けの道具と同じ形）。"""
    return [str(venv / "bin" / "python"), "-I", "-m", package, "doctor"] + (["--judge-venv"] if name == "ai" else [])


def core_ranges(name: str, venv: Path, package: str, run) -> "list[str]":
    """venv の Core の版が、 製品のパッケージが組める範囲に入るか。 範囲の表は製品のパッケージだけが持つ（写さない）ので、
    その venv の命令 `doctor` で照らす。"""
    try:
        run(doctor_command(name, venv, package))
    except Stop as e:
        return [f"Core の版が、 製品のパッケージが組める範囲に入りません（python -m {package} doctor）: {e}"]
    return []


def verify(name: str, venv: Path, ia: Path, pdm: Path, repo: Path, release: "Path | None", run,
           exact: bool = True, lock: "dict[str, str] | None" = None, contract: "dict | None" = None) -> "list[str]":
    """入れた後の確かめ。 合わない所の文の一覧（空 = 合う）。 判定の venv の依存は配布物の版のままかを照らす（PDM 自身は
    作業ツリーの editable なので照らさない）。 `exact`（開発の版の PDM が配布物と同じ commit）のときだけ、 PDM の版を
    撮像側の lock と照らす（違う commit のときは開発中の固定で、 版は lock と違ってよい）。 `lock` は撮像側の配布物の lock
    （撮像側自身の行と、 `contract` があれば約束の配布物の行を外した物）の配布物の名前 → 版。 `contract` は撮像側の開発の版の
    約束の配布物の一覧（tree_contract。 #692）。 Core の前の名前の配布物（FORMER_DISTS）が入っていれば合わない。"""
    decl = read_declaration(repo)
    py = venv / "bin" / "python"
    bad = []
    try:
        run([str(py), "-I", "-m", "pip", "--disable-pip-version-check", "check"])
    except Stop as e:
        bad.append(f"依存が足りないか合いません（pip check）: {e}")
    have = installed(py, run)
    bad += former_dists(have)
    kind = "web" if name == "web" else "guard"
    for dist, ver in (lock or {}).items():
        if have.get(dist) != ver:
            bad.append(f"撮像側の配布物の {IA_LOCKS[name]} の {dist}=={ver} が、 入っている版（{have.get(dist, '無い')}）と違います")
    bad += contract_problems(have, contract, "撮像側の開発の版")
    for why in unmet(py, IA_DIST, kind, run):
        bad.append(f"開発の版の撮像側の依存（[{kind}]）が、 配布物の lock から入れた物で満たされません: {why}")
    if name != "web":
        assert release is not None
        for dist, ver in wheel_versions(release / "wheelhouse").items():
            if dist != PDM_DIST and dist in have and have[dist] != ver:
                bad.append(f"配布物の {dist} {ver} が、 入っている版（{have[dist]}）と違います（lock のままでない）")
        for why in unmet(py, PDM_DIST, "web", run):
            bad.append(f"開発の版の PDM の依存（[web] を含む）が、 配布物から入れた物で満たされません: {why}")
        for extra in decl["extras"]:
            for why in unmet(py, decl["name"], extra, run):
                bad.append(f"製品のパッケージの extra（[{extra}]）の依存が、 配布物から入れた物で満たされません: {why}")
        if exact:
            try:
                run([str(py), "-I", "-B", str(ia / IA_LOCK_TOOL), "--installed"], cwd=ia)
            except Stop as e:
                bad.append(f"PDM の版が撮像側の lock と合いません: {e}")
        pdm_origin = origin(py, PDM_PACKAGE, run)
        if not _inside(pdm_origin, pdm / "src"):
            bad.append(f"PDM のパッケージが作業ツリーの src から読まれません（{PDM_PACKAGE}）: {pdm_origin or '（無い）'}")
    ia_origin = origin(py, IA_PACKAGE, run)
    if not _inside(ia_origin, ia):
        bad.append(f"撮像側が作業ツリーから読まれません（{IA_PACKAGE}）: {ia_origin or '（無い）'}")
    product = origin(py, decl["package"], run)
    if not _inside(product, repo / "src"):
        bad.append(f"製品のパッケージがこの Repository から読まれません: {product or '（無い）'}")
    problem = product_problem(py, repo, run)
    if problem is not None:
        bad.append(problem[0])
    bad += core_ranges(name, venv, decl["package"], run)
    return bad


def checked(name: str, venv: Path, ia: Path, pdm: Path, repo: Path, release: "Path | None", run,
            exact: bool = True, lock: "dict[str, str] | None" = None, contract: "dict | None" = None) -> "list[str]":
    """印のある venv で verify を流す。 venv の python が無い・流せない（OSError）ときは、 traceback でなく理由を言って
    止める（--check も同じ）。"""
    venv_python(venv.parent, name)
    try:
        return verify(name, venv, ia, pdm, repo, release, run, exact=exact, lock=lock, contract=contract)
    except OSError as e:
        raise Stop(f"{where(venv.parent)}/{name} の確かめを流せません（{type(e).__name__}: {e}。 印のある {where(venv.parent)}/{name} を人が確かめて"
                   "消してから、 作り直します）") from None


# ---------------------------------------------------------------- 計画と流れ

def python_version(python: str) -> "tuple[int, int, int]":
    try:
        r = subprocess.run([python, "-I", "-c", "import sys; print(*sys.version_info[:3])"], capture_output=True, text=True)
    except OSError:
        raise Stop(f"Python を流せません: {python}") from None
    if r.returncode != 0:
        raise Stop(f"Python を流せません: {python}")
    try:
        return tuple(int(x) for x in r.stdout.split())  # type: ignore[return-value]
    except ValueError:
        raise Stop(f"Python の版を読めません: {python}") from None


def group_tree(case: Path, repo: Path) -> None:
    """試し（--try）を、 組の venv が製品のパッケージを editable で読む木から流さない。 製品のパッケージの記録は venv と木の
    `src/*.egg-info` で分け合うので、 組の木で試しを入れる・入れ直すと、 組の venv に版の違う記録が見えうる（組が読む木の
    `src/` を変える操作は先に人に聞く決まり。 development-docs の CLAUDE.md の「作業を再開するとき」）。 組の印（`.venvs/web`・
    `.venvs/ai`）の `product` がこの木なら、 何も作る前に止める。 組の venv が在るのに印が無い・印を読めない・印に `product` の
    文字が無いときも、 照らせないので止める（MirumeAI/.github#318）。"""
    here = repo.resolve()
    for name in VENVS:
        venv = case / ".venvs" / name
        if not (venv.exists() or venv.is_symlink()):
            continue
        mark = venv / MARK
        if venv.is_symlink() or not mark.is_file():
            raise Stop(f"組の .venvs/{name} に、 この道具の印がありません（組が読む木かを照らせないので、 試しを作りません。"
                       " 組の venv は人が確かめる）")
        try:
            have = json.loads(mark.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            have = None
        if not isinstance(have, dict):
            raise Stop(f".venvs/{name} の印を読めません（組が読む木かを照らせないので、 試しを作りません）")
        product = have.get("product")
        if not isinstance(product, str) or not product:
            raise Stop(f"組の .venvs/{name} の印に、 製品のパッケージを読む木（product）がありません（組が読む木かを照らせないので、"
                       " 試しを作りません。 組の venv は人が確かめる）")
        if Path(product).resolve() == here:
            raise Stop(f"この木（{repo}）は組の .venvs/{name} が製品のパッケージを読む木です。 試しは、 組と別の顧客 Repository の"
                       "作業ツリー（例: 案件のフォルダの直下の Issue の作業ツリー）から流してください（組が読む src/*.egg-info を"
                       "書き換えないため）")


def place_checks(case: Path, repo: Path, trial: bool) -> Path:
    """置き場の照らし（Core の clone を読まない）。 組は .venvs/、 試し（--try）は .venvs/try/。 作業ツリー（src/）とリンク
    （../../web など）も置き場の中で閉じる。 試しは、 組が製品のパッケージを読む木から流さない（group_tree）。 置き場を返す。"""
    venvs = case / ".venvs" / TRY if trial else case / ".venvs"
    for path in dict.fromkeys((case / ".venvs", venvs, venvs / "src", venvs / "web", venvs / "ai")):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先を変えない）")
    if venvs.exists() and not _inside(str(venvs), case):
        raise Stop(f"{venvs} が案件のフォルダの外にあります")
    if trial:
        group_tree(case, repo)
    return venvs


def plan(case: Path, repo: Path, python: "str | None", only: "tuple[str, ...]") -> dict:
    """組の venv の作る物の計画（何も作らない）。 入れる前の照らしは、 ここで全部済ませる（--check でも流す）。 試し（--try）は
    trial_plan。 python は --python（無ければ、 使う配布物の記録の版の PATH の python<版>。 choose_python）。"""
    decl = read_declaration(repo)
    product_version(repo, decl["package"])
    check_case(case, repo)
    pins, source = read_pins(repo)
    venvs = place_checks(case, repo, trial=False)
    # 各 Core の clone（CORES の名前。 前の名前の clone は読まない）。 作業ツリーの名前は、 その clone の名前で作る
    clones = {key: case / name for key, name in CORES.items()}
    trees = {key: venvs / "src" / f"{clones[key].name}-{pins[key][:12]}" for key in CORES}
    # 撮像側の配布物: 依存は撮像側の Product Release の配布物の lock から入れる。 祖先の配布物へ回るのは、 開発中の固定で
    # 撮像側を選んだときだけ。 配布物のファイルを SHA256SUMS と照らし、 SHA256SUMS を versions.yaml の値と照らす
    ia_dev = source[IA_KEY] == "versions.dev.yaml"
    ia_release, ia_data, ia_ahead = find_release(bundle_places(case / "wheelhouse", IA_KEY), pins[IA_KEY],
                                                 clones[IA_KEY] if ia_dev else None, what="撮像側")
    ia_digest = check_sums(ia_release)
    ia_sums = ia_sums_pin(repo, ia_data, always=not ia_dev)
    if ia_sums is not None and ia_sums != ia_digest:
        raise Stop(f"撮像側の配布物 {ia_release.name} の SHA256SUMS の sha256（{ia_digest[:12]}）が、 versions.yaml の"
                   f" sha256sums_sha256（{ia_sums[:12]}）と違います（配布物を写し直すか、 版の選び方を確かめる）")
    release, data, ahead = None, {}, 0
    if "ai" in only:
        # 祖先の配布物へ回るのは、 開発中の固定（versions.dev.yaml）で PDM を選んだときだけ（versions.yaml の出荷の組合せは、
        # その配布物を置いて使う）
        dev_pin = source[PDM_KEY] == "versions.dev.yaml"
        release, data, ahead = find_release(bundle_places(case / "wheelhouse", PDM_KEY), pins[PDM_KEY],
                                            clones[PDM_KEY] if dev_pin else None)
        lock = lock_commit(clones[IA_KEY], pins[IA_KEY])
        if data["commit"] != lock:
            raise Stop(f"使う配布物 {release.name}（{data['commit'][:12]}）が、 撮像側の開発の版の lock（{IA_LOCK_FILE} の "
                       f"PDM {lock[:12]}）の配布物ではありません（撮像側と PDM の開発の版の組合せを合わせる）")
        pdm_wheel(release / "wheelhouse")      # PDM の配布物の wheel が無ければ、 何も作る前に止める
    # venv の Python（使う配布物の記録から。 #632）
    used = {IA_KEY: (ia_release, ia_data), **({PDM_KEY: (release, data)} if "ai" in only else {})}
    version, why = bundles_python(used)
    python, pyver = choose_python(python, version, why)
    # 撮像側の開発の版の約束の配布物の一覧（#692。 在れば、 束の lock の同じ名前の行を外し、 作業ツリーの置き場から入れる）
    contract = tree_contract(clones[IA_KEY], pins[IA_KEY])
    locks = {name: without_contract(bundle_lock(ia_release, name, wheel_versions(release / "wheelhouse") if name == "ai"
                                                else None), contract)
             for name in only}
    # 印の鍵は道具の中の Core の名前（段 6 で前の鍵 image_acquisition_pdm・ia_*・pdm・pdm_* から替えた。 SCHEMA 2。 #281）
    common = {"tool": "dev/make_venvs.py", "schema": SCHEMA, "python": ".".join(map(str, pyver)),
              IA_KEY: pins[IA_KEY], "product": str(repo), "product_name": decl["name"],
              f"{IA_KEY}_release": ia_data.get("tag", ""), f"{IA_KEY}_version": ia_data.get("version", "")}
    want = {"web": {**common, "venv": "web"},
            "ai": {**common, "venv": "ai", PDM_KEY: pins[PDM_KEY], f"{PDM_KEY}_release": data.get("tag", ""),
                   f"{PDM_KEY}_version": data.get("version", "")}}
    return {"pins": pins, "source": source, "venvs": venvs, "clones": clones, "trees": trees, "release": release,
            "data": data, "ahead": ahead, "ia_release": ia_release, "ia_data": ia_data, "ia_ahead": ia_ahead, "ia_digest": ia_digest,
            "ia_sums": ia_sums, "locks": locks, "contract": contract, "package": decl["package"],
            "want": {k: want[k] for k in only}, "python": python, "why": why}


def create(name: str, venv: Path, python: str, p: dict, ia: Path, pdm: Path, repo: Path, run) -> None:
    """venv を作って入れる。 作る前に、 撮像側の配布物をもう一度 SHA256SUMS と照らし（計画の時と同じ SHA256SUMS か）、 判定の
    venv は PDM の配布物の全部を撮像側の lock（lock を照らす道具の --bundle）と照らす。 venv の dir と途中の印（complete: false）を
    `python -m venv` より先に置き、 確かめが通ったら finish が書き換える（どの段で落ちても「途中で止まった」になり、 --rebuild で
    消して作り直せる。 印の無い dir は消さないので、 印を後に置くと、 venv を作る段で落ちた dir を人が消すまで止まる）。"""
    if check_sums(p["ia_release"]) != p["ia_digest"]:
        raise Stop(f"撮像側の配布物 {p['ia_release']} の SHA256SUMS が、 計画の時から替わりました（配布物を確かめてから流し直す）")
    if name == "ai":
        run([python, "-I", "-B", str(ia / IA_LOCK_TOOL), "--bundle", str(p["release"])], cwd=ia)
    venv.mkdir(parents=True)
    write_mark(venv, p["want"][name], complete=False)
    run([python, "-I", "-m", "venv", str(venv)])
    lock = write_lock(venv, name, p["locks"][name])
    contract = None if p.get("contract") is None else gdm_contract_lock(venv, p["contract"])     # #692
    if name == "web":
        build_web(venv, ia, repo, p["ia_release"], lock, run, contract)
    else:
        build_ai(venv, ia, pdm, repo, p["release"], p["data"]["version"], p["ia_release"], lock, run, contract)


def finish(name: str, venv: Path, want: dict, bad: "list[str]") -> None:
    """確かめの結果で印を書く。 通らなければ印を途中（complete: false）に戻して止める（次は「途中で止まった」になり、
    --rebuild で作り直せる。 印が「今の計画と同じ」のまま止まると、 --rebuild でも作り直されないため）。"""
    write_mark(venv, want, complete=not bad)
    if bad:
        raise Stop(f"{where(venv.parent)}/{name} の確かめが通りません（印を途中に戻しました。 直してから --rebuild で作り直す）")


STATE_TEXT = {"none": "まだ無い", "same": "今の計画と同じ", "other": "別の版で作った", "partial": "途中で止まった",
              "torch": "torch を入れるのを待っている（マシンビジョンの組）",
              "former": "Core の鍵を替える前の印で作った（この道具は前の印を読めないので、 作り直しが要る）",
              "home": "リンクの Python などから作った（venv の Python を辿った本体が pyvenv.cfg の home に無い。 撮像側の起動の"
                      "土台が断るので、 作り直しが要る。 MirumeAI/.github#652）"}
#: 作り直しが要る venv の今（--rebuild で、 この道具が作った venv だけを消して作り直す）
REBUILD_STATES = ("other", "partial", "former", "home")


def state_text(venv: Path, st: str) -> str:
    """venv の今の知らせの文（venv の Python の置き場が合わないときは、 どの python を辿った本体が home に無いかも出す。 #652）。"""
    return f"{STATE_TEXT[st]}: {home_problem(venv)}" if st == "home" else STATE_TEXT[st]


def product_stale(venvs: Path, venv_states: "dict[str, str]", only: "tuple[str, ...]", repo: Path, run,
                  label: str) -> "tuple[dict, dict]":
    """製品のパッケージの入れ直しを決める（組と試しで同じ）: 今の計画と同じ venv のどれかで、 製品のパッケージの記録（版か部品の
    登録）が clone と合わなければ、 流す venv のすべてで一緒に入れ直す（editable の記録は 2 つの venv と clone の src/ で分け合い、
    片方だけを入れ直すと、 もう片方に版の違う記録が見える）。 （venv → (文, 直るか), 入れ直す venv → 文）を返す。 --only で外した
    venv（この道具の印がある物）の記録が clone と合わないまま、 製品のパッケージを入れる（入れ直す・作る）と、 片方だけが新しく
    なり、 分け合う記録の版が食い違ったままになるので、 入れずに止める（--only を付けずに流して 2 つの venv で一緒に入れ直す）。"""
    problems = {}
    for name in only:
        if venv_states[name] == "same":
            venv_python(venvs, name)
            got = _records(venvs, name, repo, run)
            if got is not None:
                problems[name] = got
    stale = {name: why for name, (why, fixable) in problems.items() if fixable}
    if stale or any(venv_states[name] != "same" for name in only):
        for other in VENVS:
            if other not in only and (venvs / other / MARK).is_file():
                venv_python(venvs, other)
                left = _records(venvs, other, repo, run)
                if left is not None:
                    raise Stop(f"{label}/{other} の製品のパッケージの記録が clone と合いません（{left[0]}）。 --only を"
                               "付けずに流して、 2 つの venv で一緒に入れ直します")
    return problems, stale


# ---------------------------------------------------------------- プラットフォームの試しの venv（--try。 MirumeAI/.github#470）

#: 試しの束を置く所（案件のフォルダの wheelhouse/ の下。 案件のセッションが、 この道具で照らしてから写す。 2026-12-17 の利用者の
#: 決定 4-A）。 束の名前は `<Core>-<commit の 12 桁>`（Core は CORES の値）
TRY_BUNDLES = "try"
#: 試しの束の記録の名前・形の版・種類（試しの束を作る道具 scripts/platform/make_try_bundle.py の SCHEMA と kind。 束の形の
#: 正本はその道具）
TRY_RECORD = "try.json"
TRY_SCHEMA = 1
TRY_KIND = "try"
#: 試しの束の中で SHA256SUMS に載る、 Core ごとに要るファイル（ほかに wheelhouse/<Core の wheel 1 つ>）
TRY_FILES = {IA_KEY: (TRY_RECORD, "README.md", IA_LOCK_FILE, "docs/env_names.tsv"), PDM_KEY: (TRY_RECORD, "README.md")}
#: 試しの束の中で SHA256SUMS に載らない物（SHA256SUMS そのものだけ。 try.json も載る。 release.json は置かない）
TRY_UNLISTED = ("SHA256SUMS",)
#: 撮像側の lock の GDM の節の鍵（撮像側の scripts/check_gdm_lock.py の KEYS・試しの束を作る道具の LOCK_KEYS と同じ）
LOCK_KEYS = ("version", "tag", "tag_object", "commit", "wheel", "wheel_sha256", "sha256sums_sha256")
#: 道具の中の Core の名前 → 配布物の名前・import の名前
DISTS = {IA_KEY: IA_DIST, PDM_KEY: PDM_DIST}
PACKAGES = {IA_KEY: IA_PACKAGE, PDM_KEY: PDM_PACKAGE}
#: 文に出す Core の呼び名
SAY = {IA_KEY: "撮像側", PDM_KEY: "PDM"}
XYZ = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
#: 版の字（PEP 440 の字だけ）
VERSION_TEXT = re.compile(r"[0-9][0-9A-Za-z.+!_-]*")
#: venv の中に写す、 試しの束の Core の wheel の lock（`file:` の URL と hash の 1 行）
TRY_LOCKS = {IA_KEY: ".mirume-try-ia.lock", PDM_KEY: ".mirume-try-pdm.lock"}
#: 依存を載せた試しの束（#642。 判定側の試す commit の lock の Python の版が祖先の Release と違うとき、 試しの束を作る道具が
#: commit の lock から取った依存を載せた物。 PDM の束だけ）の形の版・lock の写しの名前・依存の wheel の置き場・try.json の deps の
#: 鍵（試しの束を作る道具の DEPS_SCHEMA・DEPS_LOCK・DEPS_DIR と同じ）と、 venv の中に写す依存の lock（`名前==版 --hash=sha256:`）
TRY_DEPS_SCHEMA = 2
TRY_DEPS_LOCK = "requirements-lock.txt"
TRY_DEPS_DIR = "deps"
TRY_DEPS_KEYS = ("lock", "lock_sha256", "python", "wheels")
TRY_DEPS_LOCKS = {PDM_KEY: ".mirume-try-pdm-deps.lock"}
#: 約束の配布物を載せた撮像側の試しの束（#692。 試す commit に置き場 GDM_CONTRACT_HOUSE があるとき、 試しの束を作る道具が
#: 一覧と wheel を写し、 try.json に gdm_contract〔GDM_CONTRACT_KEYS〕を書いた物）の形の版（試しの束を作る道具の
#: CONTRACT_SCHEMA と同じ。 gdm_contract を読まない前の道具は、 約束の配布物を入れずに断る）
TRY_CONTRACT_SCHEMA = 3
#: 判定側の依存の lock の組の 3 行（`# <wheel の名前>`・`<名前>==<版> \`・`    --hash=sha256:<64 桁>`。 判定側の
#: `scripts/update_requirements_lock.py` が書く形）と、 組の外で受ける取り先の行（https だけ）。 試しの束を作る道具の
#: DEPS_WHEEL・DEPS_PIN・DEPS_HASH・DEPS_INDEX と同じ（往復の試験が、 2 つの読み方の答えを並べて照らす）
DEPS_WHEEL = re.compile(r"# ([A-Za-z0-9][A-Za-z0-9_.]*)-([0-9][0-9A-Za-z.+!_]*)(?:-[0-9][0-9A-Za-z_.]*)?"
                        r"-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+\.whl")
DEPS_PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][0-9A-Za-z.+!_]*) \\")
DEPS_HASH = re.compile(r"    --hash=sha256:([0-9a-f]{64})")
DEPS_INDEX = re.compile(r"--(?:extra-)?index-url https://[^\s\\]+")
#: 入れた Core の記録を venv の中で読む（記録の数・版・direct_url.json・RECORD の中身の sha256 が合わない物・import の居場所）を
#: JSON で出す。 1 行目は試験の偽物が見分ける印
CORE_RECORD_MARK = "# make_venvs: core record"
_CORE_RECORD = CORE_RECORD_MARK + """
import base64, hashlib, importlib.metadata as m, importlib.util as u, json, re, sys
want = re.sub(r"[-_.]+", "-", sys.argv[1]).lower()
found = [d for d in m.distributions() if re.sub(r"[-_.]+", "-", d.metadata["Name"] or "").lower() == want]
out = {"found": len(found)}
if len(found) == 1:
    d = found[0]
    out["version"] = d.version
    text = d.read_text("direct_url.json")
    try:
        out["direct_url"] = json.loads(text) if text else None
    except ValueError:
        out["direct_url"] = "unreadable"
    files = d.files
    out["record"] = files is not None
    bad = []
    for f in files or []:
        if f.hash is None:
            continue
        try:
            got = base64.urlsafe_b64encode(hashlib.new(f.hash.mode, f.locate().read_bytes()).digest()).rstrip(b"=").decode()
        except (OSError, ValueError):
            got = None
        if got != f.hash.value:
            bad.append(str(f))
    out["bad_record"] = bad
spec = u.find_spec(sys.argv[2])
out["origin"] = spec.origin if spec and spec.origin else ""
print(json.dumps(out, ensure_ascii=False))
"""


def try_anchors(values: "list[str]") -> "dict[str, str]":
    """--try-sums の値（`<Core の鍵>=<64 桁の小文字の 16 進>`。 何度でも渡せる）を、 Core の鍵 → 錨にする。 形が違う・知らない
    鍵・同じ鍵が 2 度なら止める。"""
    out: "dict[str, str]" = {}
    for value in values:
        key, sep, digest = value.partition("=")
        if not sep or key not in CORES or not HEX64.fullmatch(digest):
            raise Stop(f"--try-sums は `<Core の鍵>=<64 桁の小文字の 16 進>` で渡します（鍵は {'・'.join(CORES)}）")
        if key in out:
            raise Stop(f"--try-sums に {key} が 2 度あります")
        out[key] = digest
    return out


def gdm_lock(data: bytes, what: str) -> dict:
    """撮像側の lock（IA_LOCK_FILE）の GDM の節（新しい名前を先に、 無ければ前の名前。 gdm_section）。 撮像側の
    `scripts/check_gdm_lock.py` の load_lock と同じ決まり（試しの束を作る道具の load_lock と同じ。 形の版は整数の 1 だけ。 節は
    新しい名前と前の名前のどちらか一方か両方で、 ほかの鍵は断る）で照らし、 外れたら止める。"""
    try:
        lock = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Stop(f"{what}の {IA_LOCK_FILE} を読めません") from None
    if (not isinstance(lock, dict) or type(lock.get("schema_version")) is not int or lock["schema_version"] != 1
            or not set(lock) & set(IA_LOCK_SECTIONS) or set(lock) - {"schema_version", *IA_LOCK_SECTIONS}):
        raise Stop(f"{what}の {IA_LOCK_FILE} が schema_version 1 と GDM の節（{IA_LOCK_SECTIONS[0]}。 前の名前 "
                   f"{IA_LOCK_SECTIONS[1]}）だけを持つ形でありません")
    pdm, name = gdm_section(lock, f"{what}の {IA_LOCK_FILE} ")
    if not isinstance(pdm, dict) or set(pdm) != set(LOCK_KEYS) or not all(isinstance(pdm[k], str) for k in LOCK_KEYS):
        raise Stop(f"{what}の {IA_LOCK_FILE} の {name} が {', '.join(LOCK_KEYS)} の文字だけを持つ形でありません")
    # wheel の札は、 受ける版（PYTHONS）の cpXY-cpXY（#632）
    if (not XYZ.fullmatch(pdm["version"]) or pdm["tag"] != f"v{pdm['version']}"
            or pdm["wheel"] not in {f"{PDM_DIST.replace('-', '_')}-{pdm['version']}-cp{x}{y}-cp{x}{y}-linux_x86_64.whl"
                                    for x, y in PYTHONS}
            or not HEX40.fullmatch(pdm["tag_object"]) or not HEX40.fullmatch(pdm["commit"])
            or not HEX64.fullmatch(pdm["wheel_sha256"]) or not HEX64.fullmatch(pdm["sha256sums_sha256"])):
        raise Stop(f"{what}の {IA_LOCK_FILE} の {name} の値の形が違います（version X.Y.Z・tag v<version>・wheel の名前・"
                   "40 桁の tag_object と commit・64 桁の wheel_sha256 と sha256sums_sha256）")
    return pdm


def read_deps_lock(data: bytes, what: str) -> "list[tuple[str, str, str, str]]":
    """依存を載せた試しの束の lock の写しの組（wheel のファイルの名前, 名前, 版, sha256）の並び（#642）。 lock の道具の書く形だけを
    受ける: 組（DEPS_WHEEL・DEPS_PIN・DEPS_HASH の 3 行）と、 組の外の `#` の注（`.whl` で終わらない物）・空行・https の取り先の
    行（DEPS_INDEX）。 ほかの行・組の名前と版が wheel の名前と違う・同じ名前か wheel が 2 度・組が無ければ止める（試しの束を作る
    道具の read_deps_lock と同じ決まり）。"""
    try:
        lines = data.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        raise Stop(f"{what}を読めません") from None
    if lines and lines[-1] == "":
        lines.pop()
    out, names, files, i = [], set(), set(), 0
    while i < len(lines):
        line = lines[i]
        wheel = DEPS_WHEEL.fullmatch(line)
        if wheel is None:
            if not (line == "" or (line.startswith("#") and not line.endswith(".whl")) or DEPS_INDEX.fullmatch(line)):
                raise Stop(f"{what}の {i + 1} 行目が、 lock の道具の書く形でありません")
            i += 1
            continue
        pin = DEPS_PIN.fullmatch(lines[i + 1]) if i + 1 < len(lines) else None
        digest = DEPS_HASH.fullmatch(lines[i + 2]) if i + 2 < len(lines) else None
        if pin is None or digest is None:
            raise Stop(f"{what}の {i + 1} 行目からの組が、 `# <wheel>`・`<名前>==<版> \\`・`    --hash=sha256:<64 桁>` でありません")
        filename, name = line[2:], normalize(pin.group(1))
        if normalize(wheel.group(1)) != name or wheel.group(2) != pin.group(2):
            raise Stop(f"{what}の {i + 1} 行目からの組の名前と版が、 wheel の名前と違います: {filename}")
        if name in names or filename in files:
            raise Stop(f"{what}に、 同じ名前の組が 2 度あります: {name}")
        names.add(name)
        files.add(filename)
        out.append((filename, pin.group(1), pin.group(2), digest.group(1)))
        i += 3
    if not out:
        raise Stop(f"{what}に組がありません")
    return out


def try_deps(bundle: Path, key: str, rec: dict, listed: "set[str]", what: str) -> "list[tuple[str, str, str, str]]":
    """依存を載せた試しの束の deps と依存を照らし（上の頭の説明の照らしの (6)。 #642）、 lock の組の並びを返す。 依存の wheel の
    sha256 は、 照らした SHA256SUMS の行で lock の hash と比べる（中身は bundle_sums が SHA256SUMS と照らしてある）。"""
    deps = rec["deps"]
    if key != PDM_KEY:
        raise Stop(f"{what}の {TRY_RECORD} に deps があります（依存を載せるのは PDM の試しの束だけ）")
    if (not isinstance(deps, dict) or set(deps) != set(TRY_DEPS_KEYS) or deps["lock"] != TRY_DEPS_LOCK
            or not isinstance(deps["lock_sha256"], str) or not HEX64.fullmatch(deps["lock_sha256"])
            or not isinstance(deps["python"], str) or type(deps["wheels"]) is not int):
        raise Stop(f"{what}の {TRY_RECORD} の deps の形が違います（lock {TRY_DEPS_LOCK}・64 桁の lock_sha256・python X.Y・整数の"
                   " wheels）")
    m = re.fullmatch(r"([0-9]+)\.([0-9]+)", deps["python"])
    version = (int(m.group(1)), int(m.group(2))) if m else None
    if version not in PYTHONS:
        raise Stop(f"{what}の {TRY_RECORD} の deps の python（{deps['python']}）が、 受ける版（{'・'.join(map(py_text, PYTHONS))}）"
                   "でありません")
    if TRY_DEPS_LOCK not in listed:
        raise Stop(f"{what}の SHA256SUMS に {TRY_DEPS_LOCK} が載っていません")
    data = (bundle / TRY_DEPS_LOCK).read_bytes()
    if hashlib.sha256(data).hexdigest() != deps["lock_sha256"]:
        raise Stop(f"{what}の {TRY_DEPS_LOCK} の sha256 が、 {TRY_RECORD} の deps の lock_sha256 と違います")
    entries = read_deps_lock(data, f"{what}の {TRY_DEPS_LOCK} ")
    if len(entries) != deps["wheels"]:
        raise Stop(f"{what}の {TRY_DEPS_LOCK} の組の数（{len(entries)}）が、 {TRY_RECORD} の deps の wheels（{deps['wheels']}）と"
                   "違います")
    house, names = bundle / TRY_DEPS_DIR, sorted(e[0] for e in entries)
    if house.is_symlink() or not house.is_dir() or sorted(p.name for p in house.iterdir()) != names:
        raise Stop(f"{what}の {TRY_DEPS_DIR}/ が、 {TRY_DEPS_LOCK} の組の wheel と 1 対 1 でありません")
    sums = {}
    for line in (bundle / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        row = SUMS_LINE.fullmatch(line)
        if row:
            sums[row.group(2)] = row.group(1)
    for filename, _, _, digest in entries:
        if sums.get(f"{TRY_DEPS_DIR}/{filename}") != digest:
            raise Stop(f"{what}の {TRY_DEPS_DIR}/{filename} の sha256 が、 {TRY_DEPS_LOCK} の hash と違います")
    odd = other_pythons(names, version)
    if odd:
        raise Stop(f"{what}の {TRY_DEPS_DIR}/ に、 Python {py_text(version)} でない wheel があります: {odd[0]}")
    if wheel_python(rec["wheel"]) != version:
        raise Stop(f"{what}の wheel の札（{rec['wheel']}）が、 {TRY_RECORD} の deps の python（{py_text(version)}）の"
                   " cpXY-cpXY でありません")
    return entries


def wheel_metadata(wheel: Path) -> "tuple[str, str]":
    """wheel の `<名前>-<版>.dist-info/METADATA` の Name と Version（読めない・dist-info が 1 つでない・2 度書いたときは空）。"""
    try:
        with zipfile.ZipFile(wheel) as z:
            infos = [n for n in z.namelist() if n.count("/") == 1 and n.endswith(".dist-info/METADATA")]
            if len(infos) != 1:
                return "", ""
            text = z.read(infos[0]).decode("utf-8")
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError, KeyError):
        return "", ""
    fields: "dict[str, list[str]]" = {}
    for line in text.split("\n\n", 1)[0].splitlines():
        key, sep, value = line.partition(": ")
        if sep and key in ("Name", "Version"):
            fields.setdefault(key, []).append(value.strip())
    names, versions = fields.get("Name", []), fields.get("Version", [])
    return (names[0], versions[0]) if len(names) == 1 and len(versions) == 1 else ("", "")


def try_record(bundle: Path, key: str, pin: str, listed: "set[str]", what: str) -> dict:
    """試しの束の記録（try.json）を照らして返す（上の頭の説明の照らしの (3)）。"""
    core, dist = CORES[key], DISTS[key]
    for name in TRY_FILES[key]:
        if name not in listed:
            raise Stop(f"{what}の SHA256SUMS に {name} が載っていません")
    if "release.json" in listed or os.path.lexists(bundle / "release.json"):
        raise Stop(f"{what}に release.json があります（試しの束は release.json を置かない。 据え付けの道具が受けない形）")
    try:
        rec = json.loads((bundle / TRY_RECORD).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Stop(f"{what}の {TRY_RECORD} を読めません") from None
    if not isinstance(rec, dict):
        raise Stop(f"{what}の {TRY_RECORD} の形が違います")

    def bad(field: str, why: str) -> Stop:
        return Stop(f"{what}の {TRY_RECORD} の {field} が{why}")
    # 形の版: 依存を載せた束（deps がある）は 2、 ほかは 1（#642。 deps を読まない前の道具が、 依存を祖先の束から入れずに断る）
    schema = TRY_DEPS_SCHEMA if "deps" in rec else TRY_SCHEMA
    if "gdm_contract" in rec:         # 約束の配布物を載せた撮像側の束は 3（#692。 gdm_contract を読まない前の道具が断る）
        schema = TRY_CONTRACT_SCHEMA
    if type(rec.get("schema_version")) is not int or rec["schema_version"] != schema:
        raise bad("schema_version", f"整数の {schema} でありません" + ("（依存〔deps〕を載せた束の形の版）" if "deps" in rec else ""))
    if rec.get("kind") != TRY_KIND:
        raise bad("kind", f" {TRY_KIND} でありません")
    if rec.get("core") != core or rec.get("repository") != f"MirumeAI/{core}":
        raise bad("core か repository", f" {core}（MirumeAI/{core}）でありません")
    if rec.get("commit") != pin or bundle.name != f"{core}-{pin[:12]}":
        raise bad("commit", f"、 開発の版の {key} の commit（{pin[:12]}。 束の名前の 12 桁）と違います")
    if not isinstance(rec.get("tree"), str) or not HEX40.fullmatch(rec["tree"]):
        raise bad("tree", " 40 桁でありません")
    version = rec.get("version")
    if not isinstance(version, str) or not VERSION_TEXT.fullmatch(version):
        raise bad("version", "読めません")
    wheel = rec.get("wheel")
    if not isinstance(wheel, str) or not re.fullmatch(
            rf"{re.escape(dist.replace('-', '_'))}-{re.escape(version)}-[^-/]+-[^-/]+-[^-/]+\.whl", wheel):
        raise bad("wheel", f"、 {dist} の版 {version} の wheel の名前でありません")
    house = bundle / "wheelhouse"
    if (house.is_symlink() or not house.is_dir() or sorted(p.name for p in house.iterdir()) != [wheel]
            or f"wheelhouse/{wheel}" not in listed):
        raise Stop(f"{what}の wheelhouse/ が、 {TRY_RECORD} の wheel 1 つだけでありません")
    path = house / wheel
    if rec.get("wheel_sha256") != sha256_file(path):
        raise bad("wheel_sha256", "、 wheel の sha256 と違います")
    name, meta_version = wheel_metadata(path)
    if normalize(name) != dist or meta_version != version:
        raise Stop(f"{what}の wheel の METADATA の Name・Version（{name or '読めない'}・{meta_version or '読めない'}）が、"
                   f" {dist}・{version} と違います")
    base = rec.get("base")
    if (not isinstance(base, dict) or not isinstance(base.get("tag"), str) or not RELEASE_TAG.fullmatch(base["tag"])
            or not isinstance(base.get("commit"), str) or not HEX40.fullmatch(base["commit"])
            or not all(isinstance(base.get(k), str) and HEX64.fullmatch(base[k]) for k in ("sha256sums_sha256", "wheel_sha256"))
            or type(base.get("ahead")) is not int or base["ahead"] < 1):
        raise Stop(f"{what}の {TRY_RECORD} の base の形が違います（祖先の Product Release の vX.Y.Z の tag・40 桁の commit・64 桁の"
                   " sha256sums_sha256 と wheel_sha256・1 以上の ahead）")
    build = rec.get("build")
    if not isinstance(build, dict) or build.get("compiled") is not False:
        raise bad("build.compiled", " false でありません（試しの束は Nuitka で組まない wheel）")
    if key == IA_KEY:
        lock = gdm_lock((bundle / IA_LOCK_FILE).read_bytes(), what)
        if rec.get("gdm_lock") != lock:
            raise bad("gdm_lock", f"、 束の {IA_LOCK_FILE} の GDM の節と違います")
    elif "gdm_lock" in rec:
        raise bad("gdm_lock", "ありますが、 撮像側の束でありません")
    if "deps" in rec:
        try_deps(bundle, key, rec, listed, what)
    else:
        for name in (TRY_DEPS_LOCK, TRY_DEPS_DIR):
            if name in listed or os.path.lexists(bundle / name):
                raise Stop(f"{what}に {name} がありますが、 {TRY_RECORD} に deps がありません（依存を載せた束の形でない）")
    if "gdm_contract" in rec:
        if key != IA_KEY:
            raise bad("gdm_contract", "ありますが、 撮像側の束でありません")
        try_contract(bundle, rec["gdm_contract"], rec["gdm_lock"]["version"], listed, what)
    elif os.path.lexists(bundle / GDM_CONTRACT_HOUSE) or any(r.startswith(GDM_CONTRACT_HOUSE + "/") for r in listed):
        raise Stop(f"{what}に {GDM_CONTRACT_HOUSE}/ がありますが、 {TRY_RECORD} に gdm_contract がありません（約束の配布物を"
                   "載せた束の形でない）")
    return rec


def try_contract(bundle: Path, contract: object, version: str, listed: "set[str]", what: str) -> None:
    """約束の配布物を載せた撮像側の試しの束（#692）の gdm_contract と置き場を照らす: gdm_contract が GDM_CONTRACT_KEYS の文字
    だけを持ち、 置き場（GDM_CONTRACT_HOUSE）が dir で一覧とその wheel 1 つだけ（SHA256SUMS に載っている）・一覧の 1 行
    （gdm_contract_list）が gdm_contract と同じ・版が束の lock の GDM の版（version）と同じ・wheel の sha256 が同じ。"""
    if (not isinstance(contract, dict) or set(contract) != set(GDM_CONTRACT_KEYS)
            or not all(isinstance(contract[k], str) for k in GDM_CONTRACT_KEYS)):
        raise Stop(f"{what}の {TRY_RECORD} の gdm_contract の形が違います（{'・'.join(GDM_CONTRACT_KEYS)} の文字だけ）")
    house = bundle / GDM_CONTRACT_HOUSE
    wheel = f"{GDM_CONTRACT_HOUSE}/{contract['wheel']}"
    if (house.is_symlink() or not house.is_dir()
            or sorted(p.name for p in house.iterdir()) != sorted((GDM_CONTRACT_LIST_NAME, contract["wheel"]))
            or GDM_CONTRACT_LIST not in listed or wheel not in listed):
        raise Stop(f"{what}の {GDM_CONTRACT_HOUSE}/ が、 {GDM_CONTRACT_LIST_NAME} と {TRY_RECORD} の gdm_contract の wheel 1 つだけで"
                   "ありません")
    if gdm_contract_list((bundle / GDM_CONTRACT_LIST).read_bytes(), what) != contract:
        raise Stop(f"{what}の {TRY_RECORD} の gdm_contract が、 束の {GDM_CONTRACT_LIST} と違います")
    if contract["version"] != version:
        raise Stop(f"{what}の {GDM_CONTRACT_LIST} の版 {contract['version']} が、 束の {IA_LOCK_FILE} の GDM の版 {version} と"
                   "違います")
    if sha256_file(bundle / wheel) != contract["wheel_sha256"]:
        raise Stop(f"{what}の {wheel} の sha256 が、 {GDM_CONTRACT_LIST} と違います")


def release_record(release: Path, what: str) -> dict:
    """Product Release の束の release.json（commit が 40 桁・tag と version が文字）。 読めない・形が違えば止める。"""
    try:
        if (release / "release.json").is_symlink():
            raise OSError("リンク")
        data = json.loads((release / "release.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Stop(f"{what}の release.json を読めません: {release}") from None
    if (not isinstance(data, dict) or not isinstance(data.get("commit"), str) or not HEX40.fullmatch(data["commit"])
            or not isinstance(data.get("tag"), str) or not isinstance(data.get("version"), str) or not data["version"]):
        raise Stop(f"{what}の release.json の形が違います（40 桁の commit・tag・version）: {release}")
    return data


def release_sums(release: Path, key: str) -> str:
    """Product Release の束を SHA256SUMS と照らし、 SHA256SUMS の sha256 を返す（撮像側は 2 つの lock も、 PDM は PDM の配布物の
    wheel も要る）。"""
    if key == IA_KEY:
        return check_sums(release)
    digest, _ = bundle_sums(release, "PDM の配布物")
    pdm_wheel(release / "wheelhouse")
    return digest


def exact_releases(places: "list[Path]", commit: str) -> bool:
    """置き場（bundle_places）に、 その commit の Product Release の束（release.json の commit が同じ）が在るか。"""
    for place in places:
        for rj in sorted(place.glob("*/release.json")):
            try:
                data = json.loads(rj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("commit") == commit:
                return True
    return False


def locate_try(case: Path, key: str, pin: str, try_from: "Path | None") -> "tuple[Path, bool]":
    """試しの束の在りか（置いた束が在ればそれと True、 無ければ --try-from の同じ名前の束と False）。 置き場がリンクなら止める。"""
    name = f"{CORES[key]}-{pin[:12]}"
    top = case / "wheelhouse" / TRY_BUNDLES
    for path in (case / "wheelhouse", top, top / name):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先に置かない・読まない）")
    if (case / "wheelhouse").exists() and not _inside(str(top), case):
        raise Stop(f"{top} が案件のフォルダの外にあります")
    if os.path.lexists(top / name):
        return top / name, True
    if try_from is None:
        raise Stop(f"試しの束 {name} が {top} にありません（--try-from に、 プラットフォームのセッションが作った束の置き場"
                   "〔~/MirumeAI/try-bundles〕を渡すと、 照らしてから写します）")
    return try_from / name, False


def check_try(bundle: Path, key: str, pin: str, anchor: str) -> "tuple[dict, set[str]]":
    """試しの束を全部照らし（上の頭の説明の (1)〜(3)）、 （記録, SHA256SUMS に載っている道）を返す。"""
    what = f"試しの束 {bundle.name} "
    if bundle.is_symlink() or not bundle.is_dir():
        raise Stop(f"{what}が dir でありません（かリンクです）: {bundle}")
    _, listed = bundle_sums(bundle, what, TRY_UNLISTED, anchor=(
        anchor, f"{what}の SHA256SUMS の sha256（{{digest}}）が、 --try-sums の {key} の値（{anchor[:12]}）と違います（プラット"
        "フォームのセッションが Core の Issue のコメントで渡した値と、 束を確かめる。 置かない・入れない）"))
    return try_record(bundle, key, pin, listed, what), listed


def base_release(case: Path, key: str, rec: dict, what: str) -> "tuple[Path, dict, str]":
    """試しの束の祖先の Product Release の束（上の頭の説明の (4)）: （束の dir, release.json, SHA256SUMS の sha256）。"""
    base = rec["base"]
    places = bundle_places(case / "wheelhouse", key)
    found = tagged_bundles(places, base["tag"])
    if not found:
        raise Stop(f"{what}の祖先の Product Release の束（{SAY[key]} {base['tag']}）が {'・'.join(map(str, places))} に"
                   "ありません（依存はこの束から入れる。 Release の束を照らして置いてから流す）")
    if len(found) > 1:
        raise Stop(f"{SAY[key]}の配布物 {base['tag']} が、 置き場の前の名前と新しい名前の両方に在ります: "
                   f"{'・'.join(map(str, found))}（どちらを使うか決められません。 人が確かめて 1 つにしてから流す）")
    rel = found[0]
    if rel.is_symlink() or not rel.is_dir():
        raise Stop(f"{what}の祖先の束 {rel} が dir でありません（かリンクです）")
    data = release_record(rel, f"{what}の祖先の束 {rel.name} ")
    if data["tag"] != base["tag"] or data["commit"] != base["commit"]:
        raise Stop(f"{what}の祖先の束 {rel} の release.json の tag・commit が、 {TRY_RECORD} の base（{base['tag']}・"
                   f"{base['commit'][:12]}）と違います")
    digest = release_sums(rel, key)
    if digest != base["sha256sums_sha256"]:
        raise Stop(f"{what}の祖先の束 {rel} の SHA256SUMS の sha256（{digest[:12]}）が、 {TRY_RECORD} の base の"
                   f" sha256sums_sha256（{base['sha256sums_sha256'][:12]}）と違います（祖先の束を確かめる）")
    return rel, data, digest


def trial_side(case: Path, repo: Path, key: str, pin: str, source: str, anchor: "str | None",
               try_from: "Path | None") -> dict:
    """試しの venv に入れる Core 1 つの束を決めて照らす（上の頭の説明の「使う束」と照らしの (1)〜(4)）。 Core の clone を読まない。"""
    places = bundle_places(case / "wheelhouse", key)
    if exact_releases(places, pin):
        if anchor is not None:
            raise Stop(f"--try-sums に {key} がありますが、 {SAY[key]}の版（{pin[:12]}）は Product Release の束を使います（試しの"
                       "束は使わない。 値を外して流す）")
        rel, _, _ = find_release(places, pin, None, what=SAY[key])
        data = release_record(rel, f"{SAY[key]}{' ' if SAY[key].isascii() else ''}の配布物 {rel.name} ")
        digest = release_sums(rel, key)
        if key == IA_KEY:
            want = ia_sums_pin(repo, data, always=source == "versions.yaml")
            if want is not None and want != digest:
                raise Stop(f"撮像側の配布物 {rel.name} の SHA256SUMS の sha256（{digest[:12]}）が、 versions.yaml の"
                           f" sha256sums_sha256（{want[:12]}）と違います（配布物を写し直すか、 版の選び方を確かめる）")
        return {"key": key, "pin": pin, "mode": "release", "release": rel, "data": data, "digest": digest,
                "version": data["version"], "contract": None}
    if source != "versions.dev.yaml":
        raise Stop(f"{SAY[key]}の版（{pin[:12]}。 versions.yaml）の Product Release の束が {'・'.join(map(str, places))} に"
                   "ありません（試しの束は、 開発中の固定〔versions.dev.yaml〕で選んだ Release していない commit にだけ使う）")
    if anchor is None:
        raise Stop(f"{SAY[key]}の開発の版（{pin[:12]}。 versions.dev.yaml）には Product Release の束が無いので、 試しの束を"
                   f"使います。 束の SHA256SUMS の sha256 を --try-sums {key}=<64 桁> で渡してください（プラットフォームの"
                   "セッションが Core の Issue のコメントで渡す値）")
    bundle, placed = locate_try(case, key, pin, try_from)
    if placed:
        try:
            rec, _ = check_try(bundle, key, pin, anchor)
        except Stop as e:
            raise Stop(f"{e}（置いた試しの束 {bundle} は、 この道具が書き換えません。 --rebuild でも。 人が確かめる）") from None
    else:
        rec, _ = check_try(bundle, key, pin, anchor)
    rel, data, digest = base_release(case, key, rec, f"試しの束 {bundle.name} ")
    # 依存を載せた束（#642）: 照らした lock の写しの組（venv の Python と、 判定の venv の PDM の依存の入れ先）
    deps = read_deps_lock((bundle / TRY_DEPS_LOCK).read_bytes(), f"試しの束 {bundle.name} の {TRY_DEPS_LOCK} ") \
        if "deps" in rec else None
    return {"key": key, "pin": pin, "mode": "try", "bundle": bundle, "placed": placed, "record": rec, "anchor": anchor,
            "release": rel, "data": data, "digest": digest, "version": rec["version"],
            "wheel": bundle / "wheelhouse" / rec["wheel"], "deps": deps, "contract": rec.get("gdm_contract")}


def check_combination(ia: dict, pdm: dict) -> dict:
    """組合せ（上の頭の説明の (5)）: 使う PDM の束（Product Release の束か、 試しの束の祖先の束）が、 撮像側の lock が選ぶ束か。
    撮像側の lock は、 試しの束なら束の lock（try.json の gdm_lock）、 Product Release の束なら release.json の GDM の節（新しい
    名前を先に、 無ければ前の名前。 gdm_section）。"""
    if ia["mode"] == "try":
        lock, src = ia["record"]["gdm_lock"], f"撮像側の試しの束 {ia['bundle'].name} の {IA_LOCK_FILE}"
    else:
        where = f"撮像側の配布物 {ia['release'].name} の release.json "
        lock, name = gdm_section(ia["data"], where)
        src = (f"{where}の {name} の節" if name
               else f"{where}の GDM の節（{IA_LOCK_SECTIONS[0]}。 前の名前 {IA_LOCK_SECTIONS[1]}）")
        if not isinstance(lock, dict) or not all(isinstance(lock.get(k), str) for k in ("tag", "sha256sums_sha256")):
            raise Stop(f"{src}が無いか形が違います（撮像側と PDM の組合せを照らせません）")
    data, digest = pdm["data"], pdm["digest"]
    if (data["tag"] != lock["tag"] or digest != lock["sha256sums_sha256"]
            or ("commit" in lock and data["commit"] != lock["commit"])):
        raise Stop(f"使う PDM の配布物 {pdm['release'].name}（{data['tag']}・SHA256SUMS {digest[:12]}）が、 {src}が選ぶ束"
                   f"（{lock['tag']}・{lock['sha256sums_sha256'][:12]}）ではありません（撮像側と PDM の開発の版の組合せを合わせる）")
    return lock


def _core_mark(side: dict) -> dict:
    key = side["key"]
    mark = {key: side["pin"], f"{key}_release": side["data"].get("tag", ""), f"{key}_version": side["data"].get("version", "")}
    if side["mode"] == "try":
        mark.update({f"{key}_try": side["bundle"].name, f"{key}_try_sums": side["anchor"],
                     f"{key}_try_version": side["version"]})
    return mark


def trial_plan(case: Path, repo: Path, python: "str | None", only: "tuple[str, ...]",
               anchors: "dict[str, str]", try_from: "Path | None") -> dict:
    """試しの venv の作る物の計画（何も作らず、 何も置かない）。 入れる前の照らしは、 ここで全部済ませる（--check でも流す。 置いた
    後と、 venv を作る直前にも流し直す）。 案件のフォルダの Core の clone を読まない。 python は plan と同じ。"""
    decl = read_declaration(repo)
    product_version(repo, decl["package"])
    check_case(case, repo)
    pins, source = read_pins(repo)
    venvs = place_checks(case, repo, trial=True)
    keys = (IA_KEY, PDM_KEY) if "ai" in only else (IA_KEY,)
    unused = [k for k in anchors if k not in keys]
    if unused:
        raise Stop(f"--try-sums の {'・'.join(unused)} は、 流す venv（{'・'.join(only)}）で使いません（Web の venv は"
                   f" {PDM_KEY} を使わない。 値を外して流す）")
    sides = {key: trial_side(case, repo, key, pins[key], source[key], anchors.get(key), try_from) for key in keys}
    ia, lock = sides[IA_KEY], None
    if "ai" in only:
        lock = check_combination(ia, sides[PDM_KEY])
    # venv の Python（使う Product Release の束〔試しの束なら祖先の束〕の記録から。 試しの束の wheel の札も照らす。 #632）。
    # 依存を載せた PDM の試しの束は、 その束の依存の版（deps.python）と依存の wheel で決めて照らす（#642）
    pdm = sides.get(PDM_KEY)
    locked = None
    if pdm is not None and pdm.get("deps") is not None:
        deps_py = tuple(int(x) for x in pdm["record"]["deps"]["python"].split("."))
        locked = (deps_py, [e[0] for e in pdm["deps"]],
                  f"PDM の試しの束 {pdm['bundle'].name}（依存を載せた束。 commit の {TRY_DEPS_LOCK}）")
    version, why = bundles_python({k: (s["release"], s["data"]) for k, s in sides.items()},
                               tuple(s["wheel"] for s in sides.values() if s["mode"] == "try"), locked)
    python, pyver = choose_python(python, version, why)
    pdm_wheels = pdm_versions(sides[PDM_KEY]) if "ai" in only else None
    # 約束の配布物を載せた撮像側の試しの束（#692）: 祖先の束の lock の同じ名前の行を外し、 試しの束の置き場から入れる
    locks = {name: without_contract(bundle_lock(ia["release"], name, pdm_wheels if name == "ai" else None), ia["contract"])
             for name in only}
    common = {"tool": "dev/make_venvs.py", "schema": SCHEMA, "python": ".".join(map(str, pyver)), "place": TRY,
              "product": str(repo), "product_name": decl["name"]}
    want = {"web": {**common, "venv": "web", **_core_mark(ia)}}
    if "ai" in only:
        want["ai"] = {**common, "venv": "ai", **_core_mark(ia), **_core_mark(sides[PDM_KEY])}
    # 照らし直しで比べる物（置く前と置いた後で同じになる物。 束の道は置く前は --try-from の物）
    seen = {key: [s["mode"], s["pin"], str(s["release"]), s["digest"], s.get("anchor"), s.get("record")]
            for key, s in sides.items()}
    return {"pins": pins, "source": source, "venvs": venvs, "sides": sides, "lock": lock, "locks": locks,
            "package": decl["package"], "want": {k: want[k] for k in only},
            "seen": json.dumps(seen, sort_keys=True, ensure_ascii=False), "python": python, "why": why}


def place_try(case: Path, side: dict) -> Path:
    """照らした試しの束（side。 --try-from の物）を、 案件のフォルダの `wheelhouse/try/<名前>/` に写す（決定 4-A）。 置き場を
    `os.mkdir` で作り（在れば止める）、 SHA256SUMS に載る物と SHA256SUMS を写し、 写した物を錨で全部照らし直し（記録が写す前と
    同じか）、 書き込みの権限を外す。 途中で落ちたら、 作った置き場を消す（この道具が作った物だけ）。 置いた所を返す。"""
    src, key = side["bundle"], side["key"]
    rec, listed = check_try(src, key, side["pin"], side["anchor"])
    if rec != side["record"]:
        raise Stop(f"試しの束 {src.name} が、 計画の時から替わりました（束を確かめてから流し直す）")
    top = case / "wheelhouse" / TRY_BUNDLES
    dest = top / src.name
    for path in (case / "wheelhouse", top):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先に置かない）")
    top.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(dest)
    except FileExistsError:
        raise Stop(f"試しの束の置き場 {dest} が、 照らした後に現れました（置いた物は書き換えません。 流し直して照らす）") from None
    try:
        for rel in sorted(listed | {"SHA256SUMS"}):
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(src / rel, "rb") as r, open(target, "xb") as f:     # 依存を載せた束の大きい wheel も流して写す（#642）
                shutil.copyfileobj(r, f, 1 << 20)
        again, _ = check_try(dest, key, side["pin"], side["anchor"])
        if again != rec:
            raise Stop(f"写した試しの束 {dest.name} の記録が、 写す前と違います")
        for path in sorted(dest.rglob("*"), key=lambda p: len(p.parts), reverse=True) + [dest]:
            path.chmod(path.stat().st_mode & ~0o222)
    except BaseException:
        for path in [dest, *dest.rglob("*")]:
            if path.is_dir() and not path.is_symlink():
                path.chmod(0o700)
        shutil.rmtree(dest, ignore_errors=True)
        raise
    return dest


def try_lock(venv: Path, side: dict) -> Path:
    """試しの束の Core の wheel を入れる lock（`file:` の URL と `--hash=sha256:` の 1 行）を venv の中に書く。"""
    path = venv / TRY_LOCKS[side["key"]]
    path.write_text(f"{side['wheel'].resolve().as_uri()} --hash=sha256:{side['record']['wheel_sha256']}\n", encoding="utf-8")
    return path


def pdm_versions(side: dict) -> "dict[str, str]":
    """判定の venv に PDM の束から入る配布物の名前（正規化）→ 版: 依存を載せた PDM の試しの束（#642）は束の lock の組、 ほかは
    使う Product Release の束（試しの束なら祖先の束）の wheelhouse の wheel。"""
    if side.get("deps") is not None:
        return {normalize(name): version for _, name, version, _ in side["deps"]}
    return wheel_versions(side["release"] / "wheelhouse")


def deps_lock(venv: Path, side: dict) -> Path:
    """依存を載せた PDM の試しの束（#642）の依存を入れる lock（束の lock の組の `名前==版 --hash=sha256:<64 桁>`）を venv の中に
    書く。"""
    path = venv / TRY_DEPS_LOCKS[side["key"]]
    path.write_text("".join(f"{name}=={version} --hash=sha256:{digest}\n" for _, name, version, digest in side["deps"]),
                    encoding="utf-8")
    return path


def _deps_install(py: Path, house: Path, lock: Path) -> "list[str]":
    """依存を載せた PDM の試しの束（#642）の依存を、 束の `deps/` から、 venv の中に写した lock のとおりに入れる命令（撮像側の
    配布物の lock から入れる _bundle_install と同じ形: pip の環境変数と利用者の設定を読まず・index を使わず・源から組まず・lock の
    hash で照らし・依存をたどらない）。"""
    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(house), "--require-hashes",
                                     "--no-deps", "-r", str(lock)]


def _try_install(py: Path, lock: Path) -> "list[str]":
    """試しの束の Core の wheel を入れる命令（pip の環境変数と利用者の設定を読まず・index を使わず・源から組まず・hash で照らし・
    依存をたどらない。 Core を editable で入れず、 名前で取らない）。"""
    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps", "-r", str(lock)]


def create_try(name: str, venv: Path, python: str, p: dict, repo: Path, run) -> None:
    """試しの venv（と、 --release の組の venv。 どちらの Core も Product Release の束の形）を作って入れる（venv の dir と途中の
    印を `python -m venv` より先に置く。 組の create と同じ）。 判定の venv は、
    PDM の束（Product Release の束か、 試しの束の祖先の束）から <PDM の配布物>[web] を入れ、 試しの束なら PDM の wheel を入れ替える。
    依存を載せた PDM の試しの束（#642）は、 PDM の依存を祖先の束でなく束の deps/ から束の lock の hash で入れてから、 試しの
    PDM の wheel を入れる。
    撮像側は、 試しの束なら祖先の束の lock（撮像側自身の行を外した物）の後に試しの wheel を、 Product Release の束なら束の lock
    （撮像側自身の行も hash で）を入れる。 最後に製品のパッケージを依存なしの editable で。"""
    ia = p["sides"][IA_KEY]
    venv.mkdir(parents=True)
    write_mark(venv, p["want"][name], complete=False)
    run([python, "-I", "-m", "venv", str(venv)])
    py = venv / "bin" / "python"
    if name == "ai":
        pdm = p["sides"][PDM_KEY]
        if pdm.get("deps") is not None:
            run(_deps_install(py, pdm["bundle"] / TRY_DEPS_DIR, deps_lock(venv, pdm)))
        else:
            run(_pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links",
                                          str(pdm["release"] / "wheelhouse"), f"{PDM_DIST}[web]=={pdm['data']['version']}"])
        if pdm["mode"] == "try":
            run(_try_install(py, try_lock(venv, pdm)))
    if ia["mode"] == "try":
        run(_bundle_install(py, ia["release"], write_lock(venv, name, p["locks"][name])))
        if ia.get("contract") is not None:              # 約束の配布物を載せた撮像側の試しの束（#692）
            run(_contract_install(py, ia["bundle"] / GDM_CONTRACT_HOUSE, gdm_contract_lock(venv, ia["contract"])))
        run(_try_install(py, try_lock(venv, ia)))
    else:
        run(_bundle_install(py, ia["release"], ia["release"] / IA_LOCKS[name]))
    run(_pip(py) + ["--no-deps", "-e", str(repo)])


def core_problems(name: str, venv: Path, side: dict, run) -> "list[str]":
    """試しの venv に入れた Core 1 つの記録の確かめ（上の頭の説明の「入れた後の確かめ」の Core の分）。"""
    py, dist, w = venv / "bin" / "python", DISTS[side["key"]], SAY[side["key"]]
    try:
        got = json.loads(run([str(py), "-I", "-c", _CORE_RECORD, dist, PACKAGES[side["key"]]], capture=True) or "null")
    except ValueError:
        got = None
    if not isinstance(got, dict) or got.get("found") != 1:
        found = got.get("found") if isinstance(got, dict) else "読めない"
        return [f"{w}の配布物 {dist} の記録が 1 つでありません（{found}）"]
    bad = []
    if got.get("version") != side["version"]:
        bad.append(f"{w}の配布物 {dist} の版（{got.get('version')}）が、 使う束の版（{side['version']}）と違います")
    direct = got.get("direct_url")
    if isinstance(direct, dict) and "dir_info" in direct:
        bad.append(f"{w}の配布物 {dist} が editable か dir から入っています（試しの venv は配布物から入れる）")
    if side["mode"] == "try":
        want = side["wheel"].resolve().as_uri()
        info = direct.get("archive_info") if isinstance(direct, dict) else None
        hashes = info.get("hashes", {}) if isinstance(info, dict) else {}
        sha = (hashes.get("sha256") if isinstance(hashes, dict) else None) or (
            info.get("hash", "").partition("=")[2] if isinstance(info, dict) and isinstance(info.get("hash"), str) else None)
        if not isinstance(direct, dict) or direct.get("url") != want or not isinstance(info, dict) \
                or (sha and sha != side["record"]["wheel_sha256"]):
            bad.append(f"{w}の配布物 {dist} の direct_url.json が、 置いた試しの束の wheel（{want}）を指していません")
    if got.get("record") is not True or got.get("bad_record"):
        bad.append(f"{w}の配布物 {dist} の RECORD が無いか、 中身の sha256 が合わないファイルがあります（"
                   f"{'・'.join(map(str, (got.get('bad_record') or [])[:3])) or 'RECORD が無い'}）")
    if not _inside(str(got.get("origin") or ""), venv):
        bad.append(f"{w}のパッケージ（{PACKAGES[side['key']]}）が venv の中から読まれません: {got.get('origin') or '（無い）'}")
    return bad


def verify_try(name: str, venv: Path, p: dict, repo: Path, run) -> "list[str]":
    """試しの venv の入れた後の確かめ。 合わない所の文の一覧（空 = 合う）。"""
    decl = read_declaration(repo)
    py = venv / "bin" / "python"
    bad = []
    try:
        run([str(py), "-I", "-m", "pip", "--disable-pip-version-check", "check"])
    except Stop as e:
        bad.append(f"依存が足りないか合いません（pip check）: {e}")
    have = installed(py, run)
    bad += former_dists(have)
    kind = "web" if name == "web" else "guard"
    for dist, ver, _line in p["locks"][name]:
        if have.get(dist) != ver:
            bad.append(f"撮像側の配布物の {IA_LOCKS[name]} の {dist}=={ver} が、 入っている版（{have.get(dist, '無い')}）と違います")
    bad += contract_problems(have, p["sides"][IA_KEY].get("contract"), "撮像側の試しの束")
    for why in unmet(py, IA_DIST, kind, run):
        bad.append(f"入れた撮像側の依存（[{kind}]）が、 束から入れた物で満たされません: {why}")
    sides = [p["sides"][IA_KEY]]
    if name == "ai":
        pdm = p["sides"][PDM_KEY]
        sides.append(pdm)
        for dist, ver in pdm_versions(pdm).items():
            if dist != PDM_DIST and dist in have and have[dist] != ver:
                bad.append(f"配布物の {dist} {ver} が、 入っている版（{have[dist]}）と違います（lock のままでない）")
        for why in unmet(py, PDM_DIST, "web", run):
            bad.append(f"入れた PDM の依存（[web] を含む）が、 束から入れた物で満たされません: {why}")
        for extra in decl["extras"]:
            for why in unmet(py, decl["name"], extra, run):
                bad.append(f"製品のパッケージの extra（[{extra}]）の依存が、 束から入れた物で満たされません: {why}")
    for side in sides:
        bad += core_problems(name, venv, side, run)
    product = origin(py, decl["package"], run)
    if not _inside(product, repo / "src"):
        bad.append(f"製品のパッケージがこの Repository から読まれません: {product or '（無い）'}")
    problem = product_problem(py, repo, run)
    if problem is not None:
        bad.append(problem[0])
    bad += core_ranges(name, venv, decl["package"], run)
    return bad


def checked_try(name: str, venv: Path, p: dict, repo: Path, run) -> "list[str]":
    """印のある試しの venv で verify_try を流す（python が無い・流せないときは、 traceback でなく理由を言って止める）。"""
    venv_python(venv.parent, name)
    try:
        return verify_try(name, venv, p, repo, run)
    except OSError as e:
        raise Stop(f"{where(venv.parent)}/{name} の確かめを流せません（{type(e).__name__}: {e}。 印のある {where(venv.parent)}/{name}"
                   " を人が確かめて消してから、 作り直します）") from None


def in_try_place(case: Path) -> bool:
    """`case`（--repo の親）が、 プラットフォームの試しの置き場の直下の 1 つか（リンクを辿った先で比べる。 #571）。"""
    try:
        return case.resolve().parent == TRY_ROOT.resolve()
    except OSError:
        return False


def main_try(opts, case: Path, repo: Path, make_runner, say, only: "tuple[str, ...]") -> int:
    """プラットフォームの試しの venv（`.venvs/try/web`・`.venvs/try/ai`）を、 Product Release の束と試しの束から作る（上の頭の説明の
    「プラットフォームの試しの venv」）。 照らせないときは、 置かず・入れずに止まる。"""
    anchors = try_anchors(opts.try_sums or [])
    try_from = None
    if opts.try_from:
        try_from = Path(opts.try_from).expanduser()
        if try_from.is_symlink() or not try_from.is_dir():
            raise Stop(f"--try-from の {try_from} が dir でありません（かリンクです。 試しの束の置き場を渡す）")
        try_from = try_from.resolve()
        if _inside(str(try_from), case):
            raise Stop(f"--try-from の {try_from} が案件のフォルダの中です（プラットフォームのセッションが作った束の置き場を渡す）")
    p = trial_plan(case, repo, opts.python, only, anchors, try_from)
    python = p["python"]
    label = where(p["venvs"])
    say(f"venv の Python: {python}（{p['why']}）")
    for key, s in p["sides"].items():
        if s["mode"] == "try":
            where_ = ("置いてあります" if s["placed"] else
                      "まだ置いていません（--check なので写しません）" if opts.check else "照らしたので wheelhouse/try/ に写します")
            say(f"{CORES[key]}: {s['pin'][:12]}（{p['source'][key]}）→ 試しの束 {s['bundle'].name}（{s['version']}。 SHA256SUMS を"
                f" --try-sums の値と照らしました。 {where_}）")
            if s.get("deps") is not None:
                say(f"  依存は試しの束の {TRY_DEPS_DIR}/ から（commit の {TRY_DEPS_LOCK} の {len(s['deps'])} 個。 Python"
                    f" {s['record']['deps']['python']}。 hash を lock と照らしました）。 祖先の Product Release の束 {s['release']}"
                    f"（{s['data']['tag']}。 {s['record']['base']['ahead']} commit 前。 SHA256SUMS を try.json の base と照らしました）は、"
                    " 組合せの照らしにだけ使います")
            else:
                say(f"  依存は祖先の Product Release の束から: {s['release']}（{s['data']['tag']}。 {s['record']['base']['ahead']}"
                    " commit 前。 SHA256SUMS を try.json の base と照らしました）")
        else:
            say(f"{CORES[key]}: {s['pin'][:12]}（{p['source'][key]}）→ Product Release の束 {s['release']}（{s['data']['tag']}）")
    if p["lock"] is not None:
        say(f"組合せ: 使う PDM の束は、 撮像側の lock が選ぶ束（{p['lock']['tag']}）と同じです")
    venv_states = {name: venv_state(p["venvs"] / name, p["want"][name]) for name in only}
    for name, st in venv_states.items():
        say(f"{label}/{name}: {state_text(p['venvs'] / name, st)}")
        if st in REBUILD_STATES and not (opts.rebuild or opts.check):
            raise Stop(f"{label}/{name} は{STATE_TEXT[st]}物です（--rebuild で、 この道具が作った venv だけを作り直します）")
    if opts.check:
        ok = check_from_bundles(p, repo, venv_states, make_runner, label, say)
        say("--check なので何も作っていません（試しの束も写していません）" + ("" if ok else "（作り直しか直しが要ります）"))
        return 0 if ok else 1
    logdir = case / ".cache" / "make_venvs" / TRY
    logdir.mkdir(parents=True, exist_ok=True)
    run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
    say(f"pip の出力: {run.log}")
    for key, s in p["sides"].items():
        if s["mode"] == "try" and not s["placed"]:
            dest = place_try(case, s)
            say(f"試しの束を照らして置きました: {dest}（書き込みの権限を外しました。 この道具は書き換えません）")

    def again() -> dict:
        """置いた所から全部を照らし直し、 計画の時と同じかを確かめる（置いた後と、 venv を作る直前）。"""
        q = trial_plan(case, repo, python, only, anchors, None)
        if q["seen"] != p["seen"] or q["want"] != p["want"]:
            raise Stop("試しの venv に入れる束が、 計画の時から替わりました（束を確かめてから流し直す）")
        return q
    p = again()
    make_from_bundles(opts, p, repo, only, venv_states, run, label, again, say)
    say(f"できました（{label}）。 確かめ直すときは --check を付けて流します")
    return 0


def check_from_bundles(p: dict, repo: Path, venv_states: "dict[str, str]", make_runner, label: str, say) -> bool:
    """束から入れた venv（試しの venv と --release の組）の --check: 今の計画と同じ venv を確かめ（verify_try）、 合うかを返す
    （作り直しが要る venv があれば合わない）。"""
    ok = True
    for name, st in venv_states.items():
        if st == "same":
            bad = checked_try(name, p["venvs"] / name, p, repo, make_runner(None))
            say(f"{label}/{name} の確かめ: {'合う' if not bad else '合わない'}")
            for b in bad:
                say(f"  {b}")
            ok = ok and not bad
        elif st in REBUILD_STATES:
            ok = False
    return ok


def make_from_bundles(opts, p: dict, repo: Path, only: "tuple[str, ...]", venv_states: "dict[str, str]", run, label: str,
                      again, say) -> None:
    """束から入れる venv（試しの venv と --release の組）を作る・製品のパッケージを入れ直す・確かめる（同じ入れ方と照らし）。
    `again` は、 束を全部照らし直して計画の時と同じかを確かめた計画を返す（各 venv を作る直前〔消す前〕に流す）。"""
    problems, stale = product_stale(p["venvs"], venv_states, only, repo, run, label)
    for name in only:
        venv = p["venvs"] / name
        if venv_states[name] != "same":
            p = again()                    # venv を作る直前（消す前）に、 置いた所から全部を照らし直す
        if venv_states[name] in REBUILD_STATES:
            remove_venv(venv, p["venvs"])
            say(f"{label}/{name} を消しました（この道具が作った物）")
        if venv_states[name] != "same":
            say(f"{label}/{name} を作ります{'（判定の venv は大きいので数分かかります）' if name == 'ai' else ''}")
            p["venvs"].mkdir(parents=True, exist_ok=True)
            create_try(name, venv, p["python"], p, repo, run)
        elif stale:
            why = (problems[name][0] if name in problems
                   else "もう片方の venv の製品のパッケージの記録が clone と合わない（一緒に入れ直す）")
            say(f"{label}/{name}: {why}。 製品のパッケージを入れ直します（依存なしの editable）")
            run(_pip(venv / "bin" / "python") + ["--no-deps", "-e", str(repo)])
        bad = checked_try(name, venv, p, repo, run)
        for b in bad:
            say(f"  合わない: {b}")
        finish(name, venv, p["want"][name], bad)
        say(f"{label}/{name}: 確かめが通りました")


# ---------------------------------------------------------------- 組の venv を配布物から入れる（--release。 MirumeAI/.github#520）

#: 組の印の入れ方の鍵と値（--release で作った組。 作業ツリーから editable で入れた組の印には、 この鍵が無い）
INSTALL_KEY, RELEASE_INSTALL = "install", "release"
#: versions.yaml の Core の節で --release が要る値（据え付けの道具の read_versions と同じ）
RELEASE_FIELDS = ("tag", "commit", "sha256sums_sha256", "wheel_sha256")
#: 撮像側の Core の製品の起動の土台（`mirumeai_gdm_inspection_engine/launch_base/cores.py` の `read_versions` の `_LINE`。 v0.19.0 と
#: 同じ字）が versions.yaml の行（空白だけの行と注釈の行のほか）に求める形: 一番上の鍵か、 2 つの空白で字下げした 1 段。 値は
#: 引用符で囲まない字のままで、 `:` の後の空白は 1 つ。 後ろには空白と注釈だけを置ける。 strict の読み方（strict_line）は同じ行で
#: 閉じた引用符の値・`:` の後の 2 つ以上の空白・行の終わりの空白も受けるが、 起動の土台は断るので、 --release で組を作っても起こす
#: 前の照らしで止まる（MirumeAI/.github#538）。 --release は、 何も作る前にこの形も求める（記録の検査の `_LAUNCH_LINE` と同じ字。
#: 試験が比べる。 strict_line は据え付けの道具と同じ形のまま変えない）
LAUNCH_LINE = re.compile(r"(?P<indent>(?:  )?)(?P<key>[a-z_][a-z0-9_]*):(?: (?P<value>[A-Za-z0-9_./+~-]+))?(?: +#.*)?")
#: 作業ツリーから editable で入れた今の組から、 配布物から入れる組へ移るときの案内（目標構造の「移る順」の 4。 頭の説明の
#: 「移り方」）
MOVE_TO_RELEASE = ("今の組は、 Core を .venvs/src/ の作業ツリーから editable で入れた形です。 配布物から入れ直すのは目標構造の"
                   "「移る順」の 4 で、 運用の決まり（development-docs の 04_environment/inspection_system_operation.md）のとおり"
                   "先に人に聞く。 --release --check で計画と照らしを見せ（何も変えない）、 人が承知したら --release --rebuild で、"
                   " この道具が作った組の venv だけを消して作り直す。 .venvs/src/ の作業ツリーと Core の clone は、 この道具は"
                   "読まず・変えず・消さない（組が読まないことを確かめるまで組が読む物として扱い、 入れ直した組が動くことを確かめた"
                   "後に、 人が名指しして承認した物だけを消す）")
#: 流した木に versions.dev.yaml が在るときの知らせ（--release は読まない。 撮像側の起動の土台は読む）
RELEASE_DEV_NOTE = ("この木に versions.dev.yaml がありますが、 --release は読みません（組は versions.yaml の Release の版だけを"
                    "使う。 目標の形）。 撮像側の起動の土台（MirumeAI/GDM-inspection-engine#1068 の後）は、 versions.dev.yaml で"
                    "選んだ Core が配布物のときは試しの束から入れた物だけを受けるので、 この木から組を起こすと、 選んだ Core の"
                    "照らしで断ります（組の木に versions.dev.yaml を置かない）")


def release_marked(venv: Path) -> "bool | None":
    """組の venv の印の入れ方: True（--release で作った）・False（作業ツリーから入れた形の印）・None（印が無い）。"""
    if venv.is_symlink() or not (venv / MARK).is_file():
        return None
    return _read_mark(venv).get(INSTALL_KEY) == RELEASE_INSTALL


def launch_lines(path: Path) -> None:
    """versions.yaml のすべての行が、 撮像側の Core の起動の土台の行の形（LAUNCH_LINE）か。 読み飛ばす行は起動の土台と同じ
    （空白だけの行と、 前に ASCII の空白を置いてよい注釈の行）。 違えば、 行の番号を言って止める（MirumeAI/.github#538）。"""
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip(" ").startswith("#"):
            continue
        if not LAUNCH_LINE.fullmatch(line):
            raise Stop(f"versions.yaml の {n} 行目: 撮像側の Core の起動の土台が読めない形です（値は引用符で囲まずに字のまま"
                       "書き、 `:` の後の空白は 1 つにし、 行の終わりに空白を置かない。 --release で組を作っても、 起動の土台が"
                       "組を起こす前の照らしで止まる。 MirumeAI/.github#538）")


def release_pins(repo: Path) -> "dict[str, dict[str, str]]":
    """versions.yaml の各 Core の節の tag・commit・sha256sums_sha256・wheel_sha256（道具の中の Core の名前 → 値）。 無い・形が
    違えば止める（照らさずに入れる形は作らない）。 versions.dev.yaml は読まない。"""
    path = repo / "versions.yaml"
    if not path.is_file():
        raise Stop("versions.yaml がありません（--release は versions.yaml の Release の版の配布物から入れる）")
    sections = _versions_yaml_sections(path)
    launch_lines(path)
    out = {}
    for key in CORES:
        sel = {f: (sections.get(key, {}).get(f) or "").split("#", 1)[0].strip().strip("'\"") for f in RELEASE_FIELDS}
        if not RELEASE_TAG.fullmatch(sel["tag"]) or not HEX40.fullmatch(sel["commit"]):
            raise Stop(f"versions.yaml の {key} の節に、 Product Release の tag（vX.Y.Z）と 40 桁の commit がありません"
                       "（--release は Release の版を選んでから流す）")
        for f in ("sha256sums_sha256", "wheel_sha256"):
            if not HEX64.fullmatch(sel[f]):
                raise Stop(f"versions.yaml の {key} の節に、 64 桁の {f} がありません（Core の記録 releases/vX.Y.Z.json から"
                           "写す。 --release は束と wheel をこの値と照らしてから入れ、 照らさずに入れる形は作らない）")
        out[key] = sel
    return out


def release_side(case: Path, key: str, sel: dict) -> dict:
    """組の venv（--release）に入れる Core 1 つの Product Release の束を決め、 versions.yaml の節（sel）と照らす（頭の説明の
    「組の venv を配布物から入れる」の照らし。 据え付けの道具の find_bundle・check_bundle と同じ形）。 Core の clone を読まない。"""
    places = bundle_places(case / "wheelhouse", key)
    found = tagged_bundles(places, sel["tag"])
    if not found:
        raise Stop(f"{SAY[key]}の Product Release の束（{sel['tag']}。 versions.yaml）が {'・'.join(map(str, places))} に"
                   "ありません（versions.yaml の版の束を、 sha256 で確かめて置いてから流す）")
    if len(found) > 1:
        raise Stop(f"{SAY[key]}の配布物 {sel['tag']} が、 置き場の前の名前と新しい名前の両方に在ります: "
                   f"{'・'.join(map(str, found))}（どちらを使うか決められません。 人が確かめて 1 つにしてから流す）")
    rel = found[0]
    what = f"{SAY[key]}{' ' if SAY[key].isascii() else ''}の配布物 {rel.name} "
    if rel.is_symlink() or not rel.is_dir():
        raise Stop(f"{what}が dir でありません（かリンクです）: {rel}")
    data = release_record(rel, what)
    if data["tag"] != sel["tag"] or data["commit"] != sel["commit"]:
        raise Stop(f"{what}の release.json の tag・commit（{data['tag']}・{data['commit'][:12]}）が、 versions.yaml"
                   f"（{sel['tag']}・{sel['commit'][:12]}）と違います")
    digest = release_sums(rel, key)
    if digest != sel["sha256sums_sha256"]:
        raise Stop(f"{what}の SHA256SUMS の sha256（{digest[:12]}）が、 versions.yaml の sha256sums_sha256"
                   f"（{sel['sha256sums_sha256'][:12]}）と違います（束を写し直すか、 版の選び方を確かめる）")
    wheel = data.get("wheel")
    parts = wheel[:-4].split("-") if isinstance(wheel, str) and wheel.endswith(".whl") and "/" not in wheel else []
    if len(parts) < 5 or normalize(parts[0]) != DISTS[key] or parts[1] != data["version"]:
        raise Stop(f"{what}の release.json の本体の wheel が、 {DISTS[key]} の版 {data['version']} の wheel でありません")
    path = rel / "wheelhouse" / wheel
    if (path.is_symlink() or not path.is_file() or sha256_file(path) != sel["wheel_sha256"]
            or data.get("wheel_sha256") != sel["wheel_sha256"]):
        raise Stop(f"{what}の本体の wheel の sha256 が、 versions.yaml の wheel_sha256（{sel['wheel_sha256'][:12]}）と違います"
                   "（release.json の wheel_sha256 も）")
    return {"key": key, "pin": sel["commit"], "mode": "release", "release": rel, "data": data, "digest": digest,
            "version": data["version"], "wheel_sha256": sel["wheel_sha256"]}


def _release_mark(side: dict) -> dict:
    key = side["key"]
    return {**_core_mark(side), f"{key}_sums": side["digest"], f"{key}_wheel_sha256": side["wheel_sha256"]}


def release_plan(case: Path, repo: Path, python: "str | None", only: "tuple[str, ...]") -> dict:
    """組の venv（--release）の作る物の計画（何も作らない）。 入れる前の照らしは、 ここで全部済ませる（--check でも流す。 venv を
    作る直前にも流し直す）。 案件のフォルダの Core の clone と .venvs/src/ を読まない。 python は plan と同じ。"""
    decl = read_declaration(repo)
    product_version(repo, decl["package"])
    check_case(case, repo)
    sels = release_pins(repo)
    venvs = place_checks(case, repo, trial=False)
    keys = (IA_KEY, PDM_KEY) if "ai" in only else (IA_KEY,)
    sides = {key: release_side(case, key, sels[key]) for key in keys}
    ia, lock = sides[IA_KEY], None
    if "ai" in only:
        lock = check_combination(ia, sides[PDM_KEY])
    # venv の Python（versions.yaml の Release の版の束の記録から。 #632）
    version, why = bundles_python({k: (s["release"], s["data"]) for k, s in sides.items()})
    python, pyver = choose_python(python, version, why)
    pdm_wheels = wheel_versions(sides[PDM_KEY]["release"] / "wheelhouse") if "ai" in only else None
    locks = {name: bundle_lock(ia["release"], name, pdm_wheels if name == "ai" else None) for name in only}
    common = {"tool": "dev/make_venvs.py", "schema": SCHEMA, "python": ".".join(map(str, pyver)), INSTALL_KEY: RELEASE_INSTALL,
              "product": str(repo), "product_name": decl["name"]}
    want = {"web": {**common, "venv": "web", **_release_mark(ia)}}
    if "ai" in only:
        want["ai"] = {**common, "venv": "ai", **_release_mark(ia), **_release_mark(sides[PDM_KEY])}
    seen = {key: [s["pin"], str(s["release"]), s["digest"], s["wheel_sha256"]] for key, s in sides.items()}
    return {"venvs": venvs, "sides": sides, "lock": lock, "locks": locks, "package": decl["package"],
            "want": {k: want[k] for k in only}, "seen": json.dumps(seen, sort_keys=True, ensure_ascii=False),
            "python": python, "why": why}


def main_release(opts, case: Path, repo: Path, make_runner, say, only: "tuple[str, ...]") -> int:
    """組の venv（`.venvs/web`・`.venvs/ai`）を、 versions.yaml の Release の版の Core の配布物から入れる（頭の説明の「組の venv を
    配布物から入れる」）。 照らせないときは、 何も作らずに止まる。"""
    p = release_plan(case, repo, opts.python, only)
    python = p["python"]
    label = where(p["venvs"])
    say(f"venv の Python: {python}（{p['why']}）")
    for key, s in p["sides"].items():
        say(f"{CORES[key]}: {s['data']['tag']}（versions.yaml の {s['pin'][:12]}）→ Product Release の束 {s['release']}"
            "（SHA256SUMS と本体の wheel を versions.yaml の sha256sums_sha256・wheel_sha256 と照らしました。 Core は editable で"
            "なく入れ、 .venvs/src/ と Core の clone を読みません）")
    if p["lock"] is not None:
        say(f"組合せ: 使う PDM の束は、 撮像側の束の release.json の pdm の節が選ぶ束（{p['lock']['tag']}）と同じです")
    if os.path.lexists(repo / "versions.dev.yaml"):
        say(f"注意: {RELEASE_DEV_NOTE}")
    for other in VENVS:
        if other not in only and release_marked(p["venvs"] / other) is False:
            raise Stop(f"{label}/{other} は Core を .venvs/src/ の作業ツリーから入れた組の形です。 --only {only[0]} で片方だけを"
                       "配布物から入れると、 組の 2 つの venv の Core の入れ方が食い違います（--only を付けずに流す）。 "
                       + MOVE_TO_RELEASE)
    venv_states = {name: venv_state(p["venvs"] / name, p["want"][name]) for name in only}
    moving = [name for name, st in venv_states.items() if st in REBUILD_STATES and release_marked(p["venvs"] / name) is False]
    for name, st in venv_states.items():
        say(f"{label}/{name}: " + ("Core を .venvs/src/ の作業ツリーから入れた今の組" if name in moving
                                   else state_text(p["venvs"] / name, st)))
        if st in REBUILD_STATES and not (opts.rebuild or opts.check):
            if name in moving:
                raise Stop(f"{label}/{name} は、 配布物から入れる形に移っていません。 {MOVE_TO_RELEASE}")
            raise Stop(f"{label}/{name} は{STATE_TEXT[st]}物です（--rebuild で、 この道具が作った venv だけを作り直します）")
    if opts.check:
        ok = check_from_bundles(p, repo, venv_states, make_runner, label, say)
        if moving:
            say(f"{'・'.join(moving)} は配布物から入れる形に移っていません。 {MOVE_TO_RELEASE}")
        say("--check なので何も作っていません" + ("" if ok else "（作り直しか直しが要ります）"))
        return 0 if ok else 1
    logdir = case / ".cache" / "make_venvs"
    logdir.mkdir(parents=True, exist_ok=True)
    run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
    say(f"pip の出力: {run.log}")

    def again() -> dict:
        """束を全部照らし直し、 計画の時と同じかを確かめる（各 venv を作る直前）。"""
        q = release_plan(case, repo, python, only)
        if q["seen"] != p["seen"] or q["want"] != p["want"]:
            raise Stop("組の venv に入れる束が、 計画の時から替わりました（束を確かめてから流し直す）")
        return q
    make_from_bundles(opts, p, repo, only, venv_states, run, label, again, say)
    say(f"できました（{label}。 Core は versions.yaml の Release の版の配布物から入れました）。 .venvs/src/ の作業ツリーと Core の"
        " clone は、 この道具は読まず・消しません（作業ツリーの中の .venv などのリンクは、 この組の venv を指したまま残ります）。"
        " 組が動くことを確かめた後に、 人が名指しして承認した物だけを消します（目標構造の「移る順」の 4）。 確かめ直すときは"
        " --release --check を付けて流します")
    return 0


# ---------------------------------------------------------------- マシンビジョンの組（#351）

def core_set_of(repo: Path) -> "str | None":
    """versions.yaml の形の版 4 の Core の組（`core_set` の値。 形の版 4 でない・ファイルが無いときは None）。 一番上の行だけ
    を見て道を分ける（行の形と節の照らしは、 分けた先の読み方〔_versions_yaml_sections・mv_sections〕がする）。"""
    path = repo / "versions.yaml"
    if not path.is_file():
        return None
    top: "dict[str, str]" = {}
    for line in strict_text("versions.yaml", path.read_text(encoding="utf-8")):
        if not line.strip(" ") or line.startswith((" ", "#")):
            continue
        key, _, value = line.partition(":")
        top.setdefault(key, value.split("#", 1)[0].strip(" ").strip("'\""))
    return top.get("core_set") if top.get("schema_version") == str(MV_SCHEMA) else None


def mv_sections(path: Path) -> "dict[str, dict[str, str]]":
    """マシンビジョンの組の versions.yaml（形の版 4・core_set: machine_vision）の Core の節。 組の節でない鍵があれば止める。
    engine の節は無くてよい（未選択。 記録の検査と同じ。 #351）。"""
    sections, version, written, top = _yaml_sections(path, MV_CORES)
    if (version or "").split("#", 1)[0].strip(" ") != str(MV_SCHEMA):
        raise Stop(f"versions.yaml の schema_version が {MV_SCHEMA} ではありません（マシンビジョンの組は形の版 {MV_SCHEMA}）")
    if top.get("core_set", "").split("#", 1)[0].strip(" ").strip("'\"") != MV_CORE_SET:
        raise Stop(f"versions.yaml の core_set が {MV_CORE_SET} ではありません")
    extra = [k for k in written if k not in ("schema_version", "core_set", *MV_CORES)]
    if extra:
        raise Stop(f"versions.yaml に、 マシンビジョンの組の節でない鍵（{'・'.join(extra)}）があります"
                   f"（書けるのは schema_version・core_set と {'・'.join(MV_CORES)}）")
    if "gdm_machine_vision" not in sections:
        raise Stop("versions.yaml に gdm_machine_vision の節がありません")
    return sections


def read_mv_pins(repo: Path) -> "tuple[dict[str, str], dict[str, str]]":
    """マシンビジョンの組の 2 つの Core の開発の版の commit と、 それを読んだファイルの名前（versions.dev.yaml にあればそれ、
    無ければ versions.yaml。 versions.dev.yaml が受ける鍵はこの組の鍵だけ。 #351 の決定 1-a の ②）。"""
    sections = mv_sections(repo / "versions.yaml")
    dev = (_versions_dev_yaml(repo / "versions.dev.yaml", MV_CORES)
           if (repo / "versions.dev.yaml").is_file() else {})
    rel = {k: _commit(v["commit"]) for k, v in sections.items() if "commit" in v and _commit(v["commit"])}
    pins, source = {}, {}
    for key in MV_CORES:
        if key in dev:
            pins[key], source[key] = dev[key], "versions.dev.yaml"
        elif key in rel:
            pins[key], source[key] = rel[key], "versions.yaml"
        else:
            raise Stop(f"{key} の commit が versions.dev.yaml にも versions.yaml（{key} の節）にもありません"
                       "（マシンビジョンの組の venv には 2 つの Core が要ります。 開発中なら versions.dev.yaml に書く）")
    return pins, source


def _read_mark(venv: Path) -> dict:
    try:
        d = json.loads((venv / MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def mv_checked(venv: Path, clones: "dict[str, Path]", run) -> "list[str]":
    """マシンビジョンの組の venv の確かめ: 依存が満たされる（pip check）・torch を読める・2 つの Core が案件のフォルダの
    clone の src/ から読まれる。 合わない所の並びを返す（空なら合う）。"""
    py = venv / "bin" / "python"
    if not py.is_file():
        raise Stop(f"{where(venv.parent)}/{MV_VENV} に python がありません（印のある venv を人が確かめて消してから、 作り直す）")
    bad = []
    try:
        run([py, "-I", "-m", "pip", "check"])
    except Stop as e:
        bad.append(f"依存が満たされません（{e}）")
    try:
        run([py, "-I", "-c", "import torch"])
    except Stop:
        bad.append("torch を読めません")
    for key, clone in clones.items():
        try:
            where_ = run([py, "-I", "-c", "import importlib.util, sys; print(importlib.util.find_spec(sys.argv[1]).origin)",
                          MV_PACKAGES[key]], capture=True).strip()
        except Stop:
            where_ = ""
        if not _inside(where_, clone / "src"):
            bad.append(f"{MV_PACKAGES[key]} が {clone.name} の clone の src/ から読まれません（{where_ or '読めない'}）")
    return bad


def main_mv(opts, case: Path, repo: Path, make_runner, say) -> int:
    """マシンビジョンの組の venv（`.venvs/mv`。 --try では `.venvs/try/mv`）を作る（MirumeAI/.github#351 の利用者の決定 1-a）。
    2 つの Core を案件のフォルダの clone から直に editable で入れる（作業ツリーを作らない。 GDM-machine-vision は `[web,depth]`）。
    clone の HEAD が開発の版の commit と違う・commit していない変更があるときは、 何も作る前に止める（この道具は clone の
    checkout を動かさない）。 torch は入れない（PyPI の torch が機体の CUDA に合わない物で入るのを防ぐ）: 無ければ venv を
    作った所で止め、 人が機体の CUDA に合う torch を入れてから流し直すと続ける。 入れた torch は、 その版を書いた縛りの
    ファイルを pip に渡して入れ替えさせない（Core の求める版に合わなければ pip が断って止まる）。 Core の commit が替わったときは、 venv を
    消さずに clone から入れ直す（人が入れた torch を消さない。 消して作り直すのは --rebuild だけ）。 配布物の束・lock・
    製品のパッケージは扱わない（マシンビジョンの案件は配布物を作らず、 製品のパッケージは凍結。 development-docs#804）。
    pip の流し方（-I・PIP_ を外す・設定を読まない）は外観検査の組と同じで、 依存は index から取る。"""
    if opts.only:
        raise Stop("--only は外観検査の組の venv（web・ai）だけに使えます（マシンビジョンの組の venv は mv の 1 つ）")
    check_case(case, repo)
    python, _ = choose_python(opts.python, MV_PYTHON, "マシンビジョンの組の venv は Python "
                              f"{py_text(MV_PYTHON)}。 外観検査の 3.12 への移りの外")
    pins, source = read_mv_pins(repo)
    clones = {key: case / name for key, name in MV_CORES.items()}
    for key, clone in clones.items():
        if not (clone / ".git").exists():
            raise Stop(f"案件のフォルダに {clone.name} の clone がありません（{clone}）")
        head = git(clone, "rev-parse", "HEAD", check=False)
        if head != pins[key]:
            raise Stop(f"{clone.name} の clone の HEAD（{head[:12] or '読めない'}）が、 {source[key]} の commit"
                       f"（{pins[key][:12]}）と違います（この道具は clone の checkout を動かしません。 合わせるかは人が決めます）")
        if git(clone, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no", check=False):
            raise Stop(f"{clone.name} の clone に commit していない変更があります（editable で読む木なので、 片付けてから流す）")
        say(f"{clone.name}: {pins[key][:12]}（{source[key]}）→ clone から editable で入れる")
    venvs = case / ".venvs" / TRY if opts.trial else case / ".venvs"
    # 置き場は案件のフォルダの中で閉じる（外観検査の道の plan と同じ照らし。 リンクの先に作らない・消さない）
    for path in dict.fromkeys((case / ".venvs", venvs, venvs / MV_VENV)):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先を変えない）")
    if venvs.exists() and not _inside(str(venvs), case):
        raise Stop(f"{venvs} が案件のフォルダの外にあります")
    label, venv = where(venvs), venvs / MV_VENV
    want = {"schema": MV_MARK_SCHEMA, "core_set": MV_CORE_SET, "cores": dict(pins)}
    st = venv_state(venv, want)
    if st == "partial" and _read_mark(venv).get("waiting") == "torch":
        st = "torch"
    say(f"{label}/{MV_VENV}: {state_text(venv, st)}")
    if st == "home" and not (opts.rebuild or opts.check):
        # venv を消さずに入れ直す形（別の版の venv の直し方）では、 venv の Python の置き場は直らない（#652）
        raise Stop(f"{label}/{MV_VENV} は{STATE_TEXT[st]}物です（venv を消さずに入れ直しても直りません。 --rebuild で、 この"
                   "道具が作った venv だけを作り直します。 人が入れた torch も入れ直しが要ります）")
    if opts.check:
        bad = mv_checked(venv, clones, make_runner(None)) if st == "same" else []
        say(f"{label}/{MV_VENV} の確かめ: {'合う' if st == 'same' and not bad else '合わない'}")
        for b in bad:
            say(f"  {b}")
        say("--check なので何も作っていません" + ("" if st == "same" and not bad else "（作るか直しが要ります）"))
        return 0 if st == "same" and not bad else 1
    logdir = case / ".cache" / "make_venvs" / TRY if opts.trial else case / ".cache" / "make_venvs"
    logdir.mkdir(parents=True, exist_ok=True)
    run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
    say(f"pip の出力: {run.log}")
    if opts.rebuild and st == "same":
        say(f"{label}/{MV_VENV} は今の計画と同じなので、 --rebuild でも消しません（人が入れた torch を消さない。 作り直すときは、"
            " 人が消してから流す）")
    elif opts.rebuild and st != "none":
        remove_venv(venv, venvs)
        say(f"{label}/{MV_VENV} を消しました（この道具が作った、 途中・別の版・Python の置き場の合わない物。 torch も入れ直しが"
            "要ります）")
        st = "none"
    if st == "none":
        venvs.mkdir(parents=True, exist_ok=True)
        venv.mkdir(parents=True)
        write_mark(venv, {**want, "waiting": "torch"}, complete=False)
        run([python, "-I", "-m", "venv", str(venv)])
        say(f"{label}/{MV_VENV} を作りました")
        st = "torch"
    py = venv / "bin" / "python"
    if st != "same" and not py.is_file():
        raise Stop(f"{label}/{MV_VENV} に python がありません（venv を作る段で止まった物。 --rebuild で消して作り直す）")
    if st != "same":
        try:
            run([py, "-I", "-c", "import torch"])
        except Stop:
            write_mark(venv, {**want, "waiting": "torch"}, complete=False)
            raise Stop(f"{label}/{MV_VENV} に torch がありません。 この道具は torch を入れません（機体の CUDA に合う物を選ぶため）。"
                       f" 機体の CUDA に合う torch を人が先に入れてから（{py} -m pip install torch に、 CUDA に合う index を渡す）、"
                       " 流し直してください（作った venv はそのまま使います）") from None
        if st == "other":
            say(f"{label}/{MV_VENV}: Core の commit が替わったので、 venv を消さずに clone から入れ直します")
        write_mark(venv, want, complete=False)
        # 人が入れた torch を pip に入れ替えさせない（今の版に縛る。 Core の求める版に合わなければ、 pip が断って止まる）
        torch_version = run([py, "-I", "-c", "import importlib.metadata as m; print(m.version('torch'))"], capture=True).strip()
        if not re.fullmatch(r"[0-9A-Za-z.+!_-]+", torch_version or ""):
            raise Stop(f"{label}/{MV_VENV} の torch の版を読めません（{torch_version!r}）")
        pin = venv / ".mirume-torch-constraint.txt"
        pin.write_text(f"torch=={torch_version}\n", encoding="utf-8")
        say(f"torch {torch_version} はそのまま使います（pip に入れ替えさせない）")
        run(_pip(py) + ["-c", str(pin)] + [x for key in MV_CORES for x in ("-e", f"{clones[key]}{MV_EXTRAS[key]}")])
    bad = mv_checked(venv, clones, run)
    for b in bad:
        say(f"  合わない: {b}")
    finish(MV_VENV, venv, want, bad)
    say(f"{label}/{MV_VENV}: 確かめが通りました。 起こし方は 2 つの Core の README と、 顧客 Repository の dev/README.md")
    return 0


def main(argv: "list[str] | None" = None, repo: Path = REPO, make_runner=None) -> int:
    """命令の入口。 repo（この Repository）と make_runner（記録のファイル → 命令を流す物）は、 試験が差し替える。"""
    ap = argparse.ArgumentParser(description="案件のフォルダの .venvs/ に開発の venv を作る（開発の機体だけ）")
    ap.add_argument("--python", help="venv を作る Python（既定は、 使う判定側の配布物の記録の版の PATH の python<版>。 例:"
                    " python3.12。 マシンビジョンの組は python3.10）")
    ap.add_argument("--repo", help="案件の Repository の clone か作業ツリー（既定は、 この道具を置いた木。 正本〔MirumeAI/.github〕"
                    "の clone から流すときに渡す。 #406）")
    ap.add_argument("--only", choices=VENVS, help="片方だけ")
    ap.add_argument("--check", action="store_true",
                    help="何も作らずに、 計画と今ある venv の確かめだけを出す（合わない・作り直しが要るときは終了コード 1）")
    ap.add_argument("--rebuild", action="store_true",
                    help="版の違う・途中で止まった・Python の置き場が pyvenv.cfg の home と合わない venv（この道具の印のある物）を"
                    "作り直す")
    ap.add_argument("--try", dest="trial", action="store_true",
                    help="プラットフォームの試しの venv（.venvs/try/）を、 Product Release の束と試しの束から作る（Core を editable で入れない。"
                    " #470）。 マシンビジョンの組の --try は今のまま作る")
    ap.add_argument("--try-sums", action="append", metavar="鍵=64桁",
                    help="--try で、 試しの束を使う Core の鍵と、 その束の SHA256SUMS の sha256（プラットフォームのセッションが Core の"
                    " Issue のコメントで渡す値。 Core ごとに渡す）")
    ap.add_argument("--try-from", metavar="置き場",
                    help="--try で、 まだ案件のフォルダに無い試しの束を照らして写す元（プラットフォームのセッションが作った束の置き場。"
                    " ~/MirumeAI/try-bundles）")
    ap.add_argument("--release", action="store_true",
                    help="組の venv（.venvs/web・.venvs/ai）を、 versions.yaml の Release の版の Core の配布物から editable でなく"
                    "入れる（.venvs/src/ と Core の clone を読まない。 #520）。 今の組から移るのは、 人に聞いてから --release --rebuild")
    opts = ap.parse_args(argv)
    make_runner = make_runner or Runner
    say = lambda text: print(f"[venvs] {text}", flush=True)  # noqa: E731
    try:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            raise Stop("root で流さないでください")
        if opts.check and opts.rebuild:
            raise Stop("--check と --rebuild は一緒に使えません")
        if opts.repo:
            repo = Path(opts.repo).resolve()
            if not repo.is_dir():
                raise Stop(f"--repo の {repo} がフォルダではありません（案件の Repository の clone か作業ツリーを渡してください）")
        elif not (repo / "pyproject.toml").is_file() and not (repo / "versions.yaml").is_file():
            # 正本の clone から --repo なしで流した（正本の根を案件の Repository として読まない）
            raise Stop("この道具を置いた木は案件の Repository ではありません（正本の clone から流すときは、 --repo に案件の"
                       " Repository の clone か作業ツリーを渡してください）")
        if (opts.try_sums or opts.try_from) and not opts.trial:
            raise Stop("--try-sums と --try-from は --try と一緒に使います")
        if opts.release and opts.trial:
            raise Stop("--release（組の venv）と --try（試しの venv）は一緒に使えません")
        case = repo.parent
        if core_set_of(repo) == MV_CORE_SET:
            if opts.try_sums or opts.try_from:
                raise Stop("--try-sums と --try-from は外観検査の組の試しの venv だけに使えます（マシンビジョンの組は試しの束を使わない）")
            if opts.release:
                raise Stop("--release は外観検査の組の venv だけに使えます（マシンビジョンの組は配布物を作らない）")
            return main_mv(opts, case, repo, make_runner, say)
        only = (opts.only,) if opts.only else VENVS
        if opts.trial:
            # 試しの venv は、 プラットフォームの試しの置き場の下でだけ作る（案件のフォルダでは作らない。 #571）
            if not in_try_place(case):
                raise Stop(f"外観検査の組の試しの venv は、 案件のフォルダでは作りません。 プラットフォームのセッションが、 "
                           f"試しの置き場 {TRY_ROOT}/<作業の名前>/ に置いた顧客 Repository の作業ツリーを --repo に渡して作ります"
                           "（MirumeAI/development-docs#1209 の決定 1-a。 #571）")
            # 試しの venv は配布物から入れる（Core の clone と作業ツリーを読まない。 #470）
            return main_try(opts, case, repo, make_runner, say, only)
        if opts.release:
            # 組の venv を versions.yaml の Release の版の配布物から入れる（Core の clone と作業ツリーを読まない。 #520）
            return main_release(opts, case, repo, make_runner, say, only)
        moved = [name for name in VENVS if release_marked(case / ".venvs" / name)]
        if moved:
            # 配布物から入れた組を、 作業ツリーから入れる形へ戻さない（Core の clone と作業ツリーを読む前に止める）
            raise Stop(f"組の {'・'.join(f'.venvs/{n}' for n in moved)} は、 Core を配布物から入れた組です（--release で作った）。"
                       " 確かめ・入れ直しは --release を付けて流す（作業ツリーから editable で入れる形へは戻しません。 戻すかは人が"
                       "決め、 人がその venv を消してから流す）")
        p = plan(case, repo, opts.python, only)
        label = where(p["venvs"])
        say(f"venv の Python: {p['python']}（{p['why']}）")
        for key in CORES:
            say(f"{p['clones'][key].name}: {p['pins'][key][:12]}（{p['source'][key]}）→ {p['trees'][key]}")
        say(f"撮像側の配布物: {p['ia_release']}（{p['ia_data'].get('tag')}。 SHA256SUMS と照らしました。 SHA256SUMS そのものは "
            + ("versions.yaml の sha256sums_sha256 と照らしました）" if p["ia_sums"] else
               "照らす値が無いので照らしていません。 versions.yaml の撮像側の commit の配布物ではないため）"))
        if p["ia_ahead"]:
            say(f"注意: 撮像側の開発の版は、 配布物 {p['ia_data'].get('tag')} から {p['ia_ahead']} commit 先です。 依存はこの配布物の"
                " lock から入れ、 撮像側は作業ツリーから入れます（開発中の固定。 機体へは配らない）")
        if p["contract"] is not None:
            say(f"判定側の約束の配布物: 撮像側の開発の版の {GDM_CONTRACT_LIST} の {p['contract']['version']}（作業ツリーの置き場"
                "から一覧の hash で入れます。 撮像側の配布物の lock の同じ名前の行は使いません。 #692）")
        if p["release"] is not None:
            say(f"PDM の配布物: {p['release']}（{p['data'].get('tag')}）")
            if p["ahead"]:
                say(f"注意: PDM の開発の版は、 配布物 {p['data'].get('tag')} から {p['ahead']} commit 先です。 依存はこの配布物から入れ、"
                    " PDM の版は撮像側の lock と照らしません（開発中の固定。 機体へは配らない）")
        ia, pdm = p["trees"][IA_KEY], p["trees"][PDM_KEY]
        states = {key: worktree_state(p["clones"][key], p["trees"][key], p["pins"][key]) for key in CORES}
        # 流す venv が読む作業ツリーが無ければ、 この道具は作らずに止まる（--check は知らせて終了コード 1。 決定 6-A）
        missing = [p["trees"][key] for key in ((IA_KEY, PDM_KEY) if "ai" in only else (IA_KEY,)) if states[key] == "none"]
        if missing and not opts.check:
            raise Stop(f"Core の作業ツリーがありません: {'・'.join(map(str, missing))}。 {NEW_TREE_STOP}")
        venv_states = {name: venv_state(p["venvs"] / name, p["want"][name]) for name in only}
        for name, st in venv_states.items():
            say(f"{label}/{name}: {state_text(p['venvs'] / name, st)}")
            if st in REBUILD_STATES and not (opts.rebuild or opts.check):
                raise Stop(f"{label}/{name} は{STATE_TEXT[st]}物です（--rebuild で、 この道具が作った venv だけを作り直します）")
        if opts.check:
            ok = not missing
            for tree in missing:
                say(f"Core の作業ツリーがありません: {tree}（この道具は .venvs/src/ に作業ツリーを新しく作りません。 決定 6-A）")
            for name, st in venv_states.items():
                if st == "same":
                    bad = checked(name, p["venvs"] / name, ia, pdm, repo, p["release"], make_runner(None),
                                  exact=p["ahead"] == 0, lock={d: v for d, v, _ in p["locks"][name]},
                                  contract=p["contract"])
                    say(f"{label}/{name} の確かめ: {'合う' if not bad else '合わない'}")
                    for b in bad:
                        say(f"  {b}")
                    ok = ok and not bad
                elif st in REBUILD_STATES:
                    ok = False
            say("--check なので何も作っていません" + ("" if ok else "（作り直しか直しが要ります）"))
            return 0 if ok else 1
        logdir = case / ".cache" / "make_venvs"
        logdir.mkdir(parents=True, exist_ok=True)
        run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
        say(f"pip の出力: {run.log}")
        # 作業ツリーは作らない（上で、 無ければ止めた。 決定 6-A）。 製品のパッケージの入れ直しを決める（product_stale）
        problems, stale = product_stale(p["venvs"], venv_states, only, repo, run, label)
        for name in only:
            venv = p["venvs"] / name
            if venv_states[name] in REBUILD_STATES:
                remove_venv(venv, p["venvs"])
                say(f"{label}/{name} を消しました（この道具が作った物）")
            if venv_states[name] != "same":
                say(f"{label}/{name} を作ります{'（判定の venv は大きいので数分かかります）' if name == 'ai' else ''}")
                p["venvs"].mkdir(parents=True, exist_ok=True)
                create(name, venv, p["python"], p, ia, pdm, repo, run)
            elif stale:
                why = (problems[name][0] if name in problems
                       else "もう片方の venv の製品のパッケージの記録が clone と合わない（一緒に入れ直す）")
                say(f"{label}/{name}: {why}。 製品のパッケージを入れ直します（依存なしの editable）")
                run(_pip(venv / "bin" / "python") + ["--no-deps", "-e", str(repo)])
            bad = checked(name, venv, ia, pdm, repo, p["release"], run, exact=p["ahead"] == 0,
                          lock={d: v for d, v, _ in p["locks"][name]}, contract=p["contract"])
            for b in bad:
                say(f"  合わない: {b}")
            finish(name, venv, p["want"][name], bad)
            say(f"{label}/{name}: 確かめが通りました")
        if "web" in only:
            ensure_link(ia / ".venv", "../../web", dry=False)
        if "ai" in only:
            ensure_link(ia / ".venv-ai", "../../ai", dry=False)
            ensure_link(pdm / ".venv", "../../ai", dry=False)
        say(f"できました。 撮像側の作業ツリー {ia}・PDM の作業ツリー {pdm}（起動の仕方は dev/README.md）。 確かめ直すときは"
            " --check を付けて流します")
        return 0
    except Stop as e:
        print(f"[venvs] 止めます: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
