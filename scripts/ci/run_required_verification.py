#!/usr/bin/env python3
"""merge の前提の検査（Required Verification）を、 PR で動く workflow と同じ段で手元で流す。

2026-10-19 から GitHub Actions を使わない（Public のこの Repository だけは動く）。
merge の前提は、 **PR で動く workflow の段そのものを、 merge する head で手元で
流して PASS すること** になった。 ところが流し方は workflow の YAML にしか無く、
手で組み立てると段が抜け、 PyYAML が無いと試験が飛ばされたまま「OK」と出た。
これまでの検査は一時の script で組んでいて、 共有されないまま消えた。

    python3 <.github の clone>/scripts/ci/run_required_verification.py <検査する Repository の clone>
        [--head <commit>] [--base origin/main] [--python 3.10=<道>] [--jobs N] [--no-wait] [--wait-limit 秒]
        [--nice N] [--work <道>] [--wheelhouse <道>] [--all-mutations] [--list] [--keep]

引数を渡さなければ、 低い優先度（nice 10）で、 利用者の cache の下の短い作業の場所（`mirumeai/w/<番号>`）で流す
（#415）。 案件のセッションは、 優先度と作業の場所のための包み（shell の script）を持たずに、 この道具を直に流せる。

すること:

  ・検査する Repository の `.github/workflows/` から、 `pull_request` で動く
    workflow を選ぶ（`branches`・`paths`・`paths-ignore`・`types` の条件も見る。
    変更のファイルは、 `--base` と head の merge-base からの差）
  ・job を `needs` の順に、 段を書いた順に流す。 段が落ちたら、 その job の
    残りは `if: always()` などの段だけを流す（CI と同じ）
  ・**同じ利用者の検査は、 CPU の枠を分け合い、 同じ Repository の検査は重ねない**（#219・#358）。
    job を流す前に、 利用者の cache の置き場（`XDG_CACHE_HOME` か `~/.cache` の下の `mirumeai/`）で、
    同じ Repository のロック → 順番のロック
    → 同時に流す job の数の枠（使える CPU の数 − 2 個のうち）
    の順に取り、 枠を取ったら順番のロックを外す。 新しい形の錠は、 本人だけの dir `mirumeai/rv-locks/` に置く。
    枠は 1 つ以上・空いている分だけ取り、 流している間に、 順番を待つ検査が無ければ空いた枠を足す。 同時に
    流す job は、 持っている枠の数まで（`--jobs` は
    その上限）。 すぐ流せる job（needs を待つ job は数えない）と流している job が持っている枠より少なくなったら、
    余った枠を返す。 別の Repository の検査は、 空いた枠で同時に流れる。 順番を待つ検査は、 順番のロックの段に着いた
    順に番号札（時刻は単調な時計）を取って並び、 先に着いた検査より先に枠を取らない（#365。 同じ Repository の
    ロックを待つ間は札を持たない）。 計算の部品のスレッドは、 job を流し始めるときに、 ほかの検査が
    使う枠を除いた CPU で分ける。 取れなければ、 ロックを持つ検査（Repository・
    head・始めた時刻。 別の顧客 Repository と GitHub の外の clone は名前を出さない）を出して、 終わるまで
    待つ。 3 つの待ち（同じ Repository・順番・枠）のどれでも、 持ち主が変わったときに加えて、 一定の間隔
    （既定 300 秒）ごとに、 まだ待っていること（持ち主・その待ちで待った時間）を出す（flush する。 #413。
    同じ持ち主を長く待つ間も、 待っていることが分かる）。 `--no-wait` なら待たずに止める（終了コード 2）。
    `--wait-limit <秒>` を渡すと、 3 つの待ちで待った時間の合計がそれを超えたら、 何も流さずに止める（終了
    コード 2。 `--no-wait` と同じ止まり方で、 記録の行は出さず、 番号札と錠を片付ける。 確かめ直す間の 1 秒
    ほど過ぎることがある）。 既定は上限なし。 1 以上の整数でなければ引数の誤りとして止める（`--list` でも）。
    `--no-wait` と一緒なら `--no-wait` が先（待たずに止めるので、 上限は使わない）。 ロックは `flock` で、
    道具が終われば（止められた・落ちたときも）OS が外す。 枠を超えて重ねると、 どの検査も CPU を取り合って
    3〜4 倍遅くなった。 同じ Repository の検査を重ねないのは、 試験が処理を印で数える Repository があるから。
    `--list` と、 流す前に止まるときは取らない。 置き場は環境変数 `MIRUME_RV_LOCK_DIR`、 枠の数は
    `MIRUME_RV_SLOTS`、 まだ待っていることを出す間隔（秒）は `MIRUME_RV_WAIT_REPORT` で変えられる（試験用。
    置き場と枠の数を変えると、 ほかの検査と重なる。 枠の数と間隔が 1 以上の数でないときは、 `--list` でも
    1 行で止める）
  ・**機械の全部の利用者が分け合う置き場（環境変数 `MIRUME_SHARED_DIR`）を渡すと、 枠を機械の全部の利用者で分け合う**
    （#726。 MirumeAI/development-docs#1449 の決定 E-3-a。 開発の機械を複数の利用者で使うと、 利用者ごとの錠では機械全体で
    枠を超えて重なる）。 順番のロック・番号札・枠の錠を、 置き場の下に道具が作る `rv-locks/`（sticky・setgid・群が読み書き
    の 3770。 錠のファイルは群が読み書きの 660）に置き、 同じ Repository のロックは今までどおり利用者ごとの置き場に置く（名前の
    hash から、 流した Repository を群のほかの利用者に照らさせない）。 手元の試験の枠の道具（`rv_slot.py`）も同じ置き場を使う。
    渡さなければ（利用者が 1 人の機械・GitHub Actions）、 今までどおり利用者ごと。 渡すのは人（各コンテナの環境。 既定の道は
    決め打ちしない）で、 置き場は人が作る。
      ・使う置き場は、 絶対の道で、 道にリンクが無く、 dir で、 持ち主が root かこの利用者で、 群が書けて setgid（例 2775。
        sticky の 3775 も使う）で、 others が書けず、 この利用者がその群に入っている物だけ。 上の dir は、 どれも持ち主が root か
        この利用者で、 others が書けない（sticky なら書けてもよい）物だけ。 下の `rv-locks/` は、 symlink を辿らずに開き、 群が
        置き場の群で、 setgid で群が読み書きでき、 others が書けない物だけを使う（作った物だけ 3770 にし、 既にある物の権限は
        変えない）。 錠のファイルは、 symlink・hard link・群の違う物を使わず、 この利用者の物だけを 660 にする（ほかの利用者の
        物の権限は変えない）。 ほかの利用者が作った直後で権限を決める前の物は、 2 秒まで見直す。 既にある錠のファイルは
        O_CREAT を付けずに開く（sticky の dir のほかの利用者のファイルを O_CREAT で開くと、 Linux の protected_regular が断る）。
        **使えない形なら、 利用者ごとに戻さずに、 何も流さずに止める**（終了コード 2。 道は出さない）
      ・錠の記録は群のほかの利用者も読み書きできるので、 利用者の番号・process の番号・始めた時刻だけを書き、 Repository・
        head・道を書かない。 待つ間の知らせと枠の行には、 **ほかの利用者の検査は「ほかの利用者の検査」と使っている枠の数だけ**
        を出す（process の番号と時刻は、 同じ利用者の物だけ）
      ・**錠の生死は flock だけで読む**（道具が終われば OS が外す。 コンテナをまたいでも、 同じ file system の同じファイルなら
        効く）。 記録と番号札の名前の process の番号は読まない（ほかの利用者の process は別のコンテナの番号の並びにあり、
        `kill -0` の答え〔EPERM・ESRCH・成功〕は生死を表さない）。 どの錠の記録の process にも合図を送らない。 ほかの
        利用者の持ち主のいない番号札は、 試した物と名前の先が同じときだけ消し、 sticky の dir で消せないときは残して数えない
      ・群のほかの利用者が錠のファイルや dir を消す・替えると、 枠を超えて重なるか、 錠を取れずに止まる（何も流さない）
        だけで、 流している処理は止まらない（合図を送らない）。 作業の場所と同じ Repository のロックは利用者ごとの置き場に
        あり、 触れない
  ・`needs` を満たした job は、 `--jobs` まで同時に流す（GitHub も、 待ち合わせの無い job は
    別の機械で同時に流す。 1 つずつ流すと、 変異の表を分けた job の時間が足し算になった。 #149）。
    `--jobs` を渡さないときは、 この機械に合わせて決める（#219）: 使える CPU の数 − 2 と、 空きメモリ
    （`/proc/meminfo` の MemAvailable。 読めなければ CPU だけで決める）÷ 1 job の見込み の小さい方で、
    1 以上・plan の job の数まで。 決めた数と根拠を出す（記録の行には出さない）。 数は、 ほかの検査の
    終わりを待った後（ロックを取った後）に決める。 開発の機械は共有なので、 使い切らずにほかの処理の分を
    残す考え方: CPU は 2 つをほかの処理に残す。 メモリは始める時の空き（ほかの処理が使っている分は入らない）
    を 1 job の見込みで割るだけで、 後でほかの処理が使う分までは残さない。 見込みの 2 GiB は実測していない。
    結果は plan の順に出す。 `--jobs 1` は 1 つずつ。 job ごとの `concurrency` がある workflow も、 1 つずつ
    流す（GitHub は同じ組の job を同時に流さない。 組は照らさない）。 同時に流すときは、 計算の部品の
    スレッドの数を「CPU の数 ÷ 同時に流す数」に絞る（どの job も CPU の数だけスレッドを立てて取り合い、
    job の時間が上限に近づいた。 workflow に同じ変数を書いてあれば、 そちらを使う）
  ・**既定で、 低い優先度で流す**（#415）。 道具は始めに自分の nice の値を `--nice`（既定 10。 0 から 19）まで
    上げ、 job のスレッドと段の process はそれを受け継ぐ。 「この値にする」の形で、 今の値がそれ以上なら変えない
    （優先度は上げない。 `nice -n 10` の包みから流しても 10 のまま）。 `--nice 0` なら下げない。 0 から 19 の整数で
    なければ引数の誤りとして止める（`--list` でも）。 流すときは、 値を 1 行で出す（記録の行には出さない。 道具用の
    venv で流し直したときも、 流し直す前に下げた値を出す）。 人の指示で、 同じ機械の実装の処理を先に回すため。
    ほかの処理が多いときは検査の時間が延び、 時間の上限のある段が止まりやすくなるおそれがある。 2026-12-11 に、
    ほかの検査が nice 0 で 3 本流れる中で撮像側の検査を流したときは、 変異の確かめの 12 片が 204〜291 秒で、 上限
    900 秒の約 1/3 だった。 2026-12-23 に、 load average が 25〜32（CPU 16）まで混んだときは、 段が負荷の低いときの
    2〜5 倍の時間かかり、 job の上限で止まった（#598。 MirumeAI/GDM-inspection-engine#1011）。 そのため、 機械が混んで
    いる間は時間の上限を延ばして数える（下の「job と段の時間の上限」の項）
  ・**job の umask は 022 に決める**（#527。 MirumeAI/development-docs#1050 の 2026-12-17 の利用者の決定の 1 つ目）。
    流した人の shell の umask（077・002 など）を受け継がない。 道具は、 作業の場所を取った後、 job を流す前（変異の行を
    選ぶ前）に自分の process の umask を 022 にし、 job のスレッドと段の process（clone・venv・試験）はそれを受け継ぐ
    （umask は process 全体の値。 優先度と同じく、 スレッドと段の process を作る前に決める）。 job の置き場（`job-NN` と
    その下の clone の置き場・仮の HOME・一時の場所、 変異の行を選ぶ置き場とその下）は、 umask 022 で作った形と同じ 755
    を、 作った後に chmod で決める（流す人の umask と上のフォルダの setgid によらない）。 流すときに 1 行で出し、 記録の
    行（「umask 022」）と段ごとの記録の `summary.json`（`umask` と、 流した人の umask の `caller_umask`）にも出す。
    道具が終わるときに元の umask に戻す。 流した人の umask を受け継ぐと、 作る物の権限を照らす試験とその変異の確かめの
    答えが、 流す人で変わった（MirumeAI/GDM-inspection-engine#1029 で、 umask 077 で流した変異の確かめが FAIL）
  ・**job と段の時間の上限（`timeout-minutes`）は、 機械が混んでいる間は延ばして数える**（#598）。 job の上限は job の
    スレッドが流し始めた時から（同じ利用者のほかの検査の枠・自分の持つ枠の空き・needs を待った時間は数えない）、 段の
    上限はその段を始めた時から、 壁の時計で数える。 段の終わりを待つ間に、 5 秒（`METER_EVERY`）ごとに機械の混み具合を
    測る（同時に流す job のどれか 1 つが測る）。 1 回の測りは、 1 分の load average ÷ 使える CPU の数 と、 探りの遅れ
    （道具のスレッドで CPU を 0.05 秒使い、 その間に走れる状態のまま CPU の空きを待った時間を Linux の schedstat で測って、
    (使った時間 + 待った時間) ÷ 使った時間 にした値。 スレッドの nice の値は段の process と同じなので、 nice 0 のほかの
    処理に押されて nice 10 の段が受ける遅れも拾う。 load average は nice の値によらず process の数を数えるので、 その遅れ
    より小さく出る）。 上限 = 書いた上限 × 倍。 倍は、 その上限を数え始めてから測った回ごとの max(1, load average ÷ CPU,
    探りの遅れ) の平均で、 3 倍（`STRETCH_MAX`）まで。 測りが無い・混んでいない（load average が CPU の数以下で、 探りが
    待たない）ときは 1 で、 今までの上限のまま。 本当に止まった（いつまでも待つ）段も、 書いた上限の 3 倍で止まる。
    試験の不合格は、 今までどおり FAIL（延ばすのは時間の上限だけ）。 延ばす前の上限を超えて流した・時間の上限で止まった
    job と段は、 job の行に上限・延ばした倍・根拠（測った回の数と、 load average・CPU の数・探りの遅れの平均）を足し、
    段ごとの記録の `summary.json` の job と段に `time_limit`（同じ物）を、 job に `waited`（job を始めるまで待った秒）を
    出す。 記録の行（PR に書く行）の形は変えない（門の記録の道具が読む行は同じ）。 延ばす理由は上の優先度の項。
    **段の中の上限も同じ倍で延ばす**（#607）: 道具は、 測るたびに回ごとの倍（max(1, load average ÷ CPU, 探りの遅れ)）を
    段ごとの記録の置き場の `load.json`（`LOAD_FILE`）に書き、 段の process に環境変数 `MIRUME_RV_LOAD`（`LOAD_ENV`）で
    その道を渡す（外から受け継いだ値は通さない）。 段の中の子も受け継ぐ。 変異の確かめの仕組み（`mutation_engine.py`）は、
    行ごとの上限（と壊す前の確かめの上限）を、 行を始めてから後の回の倍の平均で 3 倍まで延ばし（`time_stretch`）、 延ばした
    倍と根拠を、 止めた行と延ばす前の上限を超えて流した行に出す。 試験の中の上限も、 同じ測りで延ばせる。 不合格は
    今までどおり不合格（延ばすのは時間の上限だけ）
  ・止められたとき（Ctrl-C・SIGTERM）は、 流している段の process の組を止め、 次の段を始めず、
    job の clone・venv・仮の HOME（`job-*`）を消して止まる（`--keep` なら残す。 段は別の session で動くので、
    道具だけが止まると残っていた。 #149）。 作業の場所と段ごとの記録（`logs/`。 `summary.json` は無い）は残り、
    記録の行も `段ごとの記録:` の行も出ない。 SIGKILL などで強く止められたときは `job-*` も残る。 残った物の
    扱いは development-docs の `02_github_workflow/pull_request_review.md` の「検査と Merge」（#429）
  ・再利用 workflow（`MirumeAI/.github/...@main`）と正本の道具は、 この道具を
    置いた clone（`--canonical`）の `--canonical-ref` から取る。
    `actions/checkout` は、 head か正本の新しい clone に置き換える
  ・**ほかの Repository の検査は、 正本の固定の印の commit の道具で流す**（#605。 MirumeAI/development-docs#1253 の
    2026-12-23 の利用者の決定 21-1-a〜21-4-a）。 `--canonical-ref` を渡さなければ、 正本の clone の `origin/main` の
    印のファイル（`scripts/ci/CANONICAL_PIN`。 形と読み方は `canonical_pin.py`）に書いた commit を正本の ref にし、
    その commit の `scripts/ci/` を利用者の cache の下の `mirumeai/rv-tools/<commit>/` に取り出して（本人だけの置き場。
    ファイルと dir は読むだけの形）、 優先度を下げて道具用の venv で流し直した後に、 そこの道具で流し直す（流している道具そのものも固定の版。 記録の行の「正本と同じ」は、
    固定の版と同じかの照らしになる）。 記録の行の正本の ref は「固定」（`正本の道具 MirumeAI/.github 固定 <commit>`）。
    `.github` の main が印を変えずに進んでも、 記録は古くならない（門の記録の道具が印と照らす）。 印が無い・形が違う・
    commit が clone に無い・`origin/main` の祖先でない・固定を知らない commit（最初の固定の前。 `canonical_pin.AWARE_REL`
    が無い）・取り出した置き場の中身が印の commit と違うときは、 何も流さずに止める（終了コード 2）。 `--canonical-ref` を
    渡したときは、 その ref で流し、 記録の行の ref を「固定の外:<ref>」にする（門に使わない。 21-4-a）。
    `MirumeAI/.github` 自身の検査は、 今までどおり `origin/main`（か渡した ref）の道具で流す（固定は、 ほかの
    Repository の検査の物）
  ・**正本の再利用 workflow の製品の job（`product`。 入力 `run-product-tests`）には、 段の前に、 選んだ Core の約束の配布物と
    依存を照らして渡す**（#648。 MirumeAI/.github#648 の 2026-12-25 の利用者の決定 58-1-a〜58-6-a）。 取り出し元は案件のフォルダの
    `wheelhouse/` の Product Release の束（`--wheelhouse <道>`。 既定は、 検査する clone が案件のフォルダの直下に在るときの
    `<案件のフォルダ>/wheelhouse`。 読むだけ）。 道具（PR のコードの外）が、 head の versions.yaml が選んだ約束の配布物の在る版
    （v0.25.0 から）の各 Core の `<wheelhouse>/<Core の置き場>/<タグ>/` を、 versions.yaml の sha256sums_sha256 = SHA256SUMS の
    sha256 → 約束の配布物の wheel・撮像側の Web の lock（requirements-web.lock）・依存の wheel の sha256 = SHA256SUMS の順に照らし、
    release.json の tag・commit（versions.yaml と同じ）・contract.wheel_sha256（SHA256SUMS と同じ）・build.python（job の Python
    と同じ）を食い違いの照らしに使う。 依存は撮像側の束の Web の lock から撮像側自身の行を除いた全部（名前を手で並べない）。
    照らした物だけを job の置き場（`job-NN/contract/`）に新しく写し（写したバイトを照らす）、 hash つきの lock を書いて、 job には
    置き場の道 1 つ（環境変数 `MIRUME_CONTRACT_HOUSE`）だけを渡す（案件のフォルダの道は渡さない）。 照らせない・束が無い・値が
    無い・約束の配布物の在る版を選んでいないときは、 その段（番号 0）を落として入れない（飛ばして PASS にしない）。 呼び手の
    workflow の job と、 製品の job を有効にしていない呼び手には、 何も渡さず何も変えない。 出力と記録の行には、 束の置き場の
    道を出さず、 Core・タグ・SHA256SUMS の sha256 の頭だけを出す
  ・**job ごとに、 新しい clone・workflow の Python の版の新しい venv・仮の HOME
    で流す。** 元の clone と HOME は変えない（pip と Playwright の cache と、 下の venv の cache だけ共有）。
  ・**venv は、 入れる物の hash を鍵にした cache から写して使う**（#600。 MirumeAI/development-docs#1253 の 2026-12-23 の
    利用者の決定 14-a の段 2。 job ごとに venv を作って依存を入れ直すと、 1 回 30 秒ほどかかり、 同じ物を 15〜17 の job が
    入れていた）。 cache は利用者の cache の下の `mirumeai/rv-venvs/`（本人だけの 700。 置き場の上は作業の場所の置き場と
    同じ条件で照らす。 使えなければ知らせて、 今までどおり job ごとに作る）。 `--no-venv-cache` で使わない
      ・setup-python の段は、 Python ごとの元の venv（`<interpreter> -m venv` で作った物。 鍵は interpreter の道・リンクを
        たどった道・大きさと時刻・版の文字・ensurepip の pip の版）を写す
      ・setup-python の後の最初の run の段（venv がまだ setup-python の後のまま）の、 **先頭の**決まった形の `pip install` の
        行（`python -m pip install` と、 `-q`・`--quiet`・`--no-index`・`--disable-pip-version-check`・`-r`・`-c`・名前と版の
        指定だけ。 引用の外の展開の字・`-e`・道・URL があれば使わない）を入れた venv を写す。 鍵は、 元の venv の鍵の物・
        行の語・`-r`・`-c` が読むファイル（入れ子も。 作業の場所の中の、 名前と版の指定だけの物。 そうでなければ使わない）の
        道と中身の sha256・作業の dir・環境変数（道具が job ごとに決める物と、 検査ごとの測りのファイルの道〔#607〕のほか。
        job の置き場の道は伏せる）。 **段の命令はそのまま流す**（入っている物は pip が確かめる）。 先頭の後の install の
        行は、 今までどおり段の中で入れる
      ・写すときは、 作った時の一覧（道・種類・mode・大きさ・sha256・リンクの先）と全部を照らし、 違えば写した物を消して、
        捨てて作り直す。 `__pycache__` は写さず、 作った時の道は頭の行・activate・`pyvenv.cfg`・リンクの先で job の道に替え、
        写した python が写した置き場を venv と読むことを確かめる。 ファイルは新しく写し（hard link にしない）、 **job は
        自分の写しだけを変え、 cache の venv は書き換えない**
      ・作った時から 24 時間（`VENV_CACHE_TTL`）を過ぎた物は使わずに作り直す（版を書かない依存の古びを 1 日までにする）。
        作った後に、 24 時間を過ぎた物と、 使った時の新しい順に 16（`VENV_CACHE_KEEP`）を超えた物を消す（錠を取れない、
        使っている物は消さない）
      ・同じ鍵は、 錠（flock）で 1 つの job だけが作り、 ほかの job は作り終えるのを待って写す（写す・作る・待つ時間も、
        段と job の時間の上限の中。 上限は段と同じく、 機械が混んでいる間は延ばして数える。 #598）。 作れない・写せない
        ときは、 job の venv を setup-python の後の形に戻し、 今までどおり段の中で入れる。 どう使ったかは、 段の記録と
        終わりの 1 行に出す（記録の行と `summary.json` は変えない）
    これらを置く作業の場所（`--work`）は、 本人だけが読める形にする（#231）: 無ければ
    700 で作る（足りない上のフォルダも 700 で作る。 #264）。 既にある場所は、 この利用者の空の dir で、
    グループと others の権限が無いときだけ使い、 そうでなければ権限を変えずに止める（終了コード 2。 読めずに
    空と確かめられないときも）。 ロックを待つ間に同じ道へ現れた物も、 作るときに照らし直す。
    `--work` を渡さないときは、 利用者の cache（`XDG_CACHE_HOME` か `~/.cache`）の下の `mirumeai/w/<番号>` に
    作る（#415。 片付けの道具 `case_cache.py` が扱う決まった置き場）。 番号は、 空いているいちばん小さい数を
    mkdir で取る（同時に流した検査・案件の包みと取り合わない）。 mkdir と 700 にするのは、 道の名前でなく、 symlink を
    辿らずに開いた置き場の fd から行い、 作った後に本人の・リンクでない・700 の dir であることを確かめる。
    置き場（`mirumeai/`・`mirumeai/w/`）は、 あれば symlink でない本人の dir で、 others が書けて sticky でない物でなけ
    れば使わない（無ければ 700 で作る。 権限は変えない）。 グループが書ける置き場と、 others が書けても sticky の置き場は
    使い、 1 行で知らせる。 使えない置き場と、 作業の場所の道（リンクをたどった形も）が 44 バイトを超えるときは、 ロックを
    待つ前に何も作らず何も流さずに止める（終了コード 2）。 44 は Unix ソケットの道の上限 107 バイトから、 その下で試験が足す
    いちばん長い道の 63 バイトを引いた数（撮像側の試験が、 長い道でソケットを作れずに落ちた。 #226・#415）。
    `--work` で渡した道の長さは照らさない（今までどおり）。 終わったら、 既定でも `--work` でも、 job の clone・
    venv・仮の HOME を消し（`--keep` なら残す）、 段ごとの記録（`logs/`。 終わりの行の `段ごとの記録:` が名指しする）
    を残す。 既定の置き場の作業の場所は、 片付けの道具が、 検査の出力の記録が名指しし、 中の `logs/summary.json` の
    Repository と head がその記録と合う物を片付ける。 強く止められた（SIGKILL など）検査の job の物は残る（片付けの
    道具は、 名指しされない作業の場所として知らせるだけ）。
    環境変数は、 決めた名前だけを渡す（token・ssh の agent・git の設定などは渡さない）。
    段が終わったら、 後ろで動き続ける子の process も止める
  ・**知らない書き方は、 流す前に止める。** 知らない action・式・値・matrix・
    defaults などを黙って飛ばすと、 段の抜けた「PASS」になる
  ・**Pull Request の head の検査では、 変異の確かめを、 変えた所に関わる行に絞る**（#514。 2026-12-17 の利用者の決定
    「変異は 1」。 Core の検査の約 8 割が変異の確かめで、 何を変えても表の全部の行を流していた）。 基準が main で、 head が
    main の commit でない（head が基準に含まれず、 head の枝の名前が main でない）とき、 workflow の変異の行
    （`python <置き場>/mutation_check.py [--part K/N]`・`python <置き場>/mutation_engine.py self`）の表を、 先に流す道具
    （`scoped_check.py`）と同じ選び方で選んだ行だけにして流す。 選び方は `scoped_check.py` の関数を読み込んで使い、
    ここに二重に書かない（選べない変更 `unselectable`〔版の出どころのファイルの差が版の数字の行だけなら選べる物にする。
    前と後の中身は `rev_reader` で merge-base と head から読む。 #599〕・workflow の変更 `workflow_change`・表を読む `dump_rows`・
    `base_rows`・行を選ぶ `select_rows`・分ける `split_rows`）。 選んだ行は、 同じ表を流す変異の行に分けて渡し
    （段の命令を、 選んだ行だけの表で仕組みの main を流す命令に替える。 `RUN_SELECTED`。 組の数は、 元の分け方の 1 つの
    job の行の数を超えない最も少ない数。 `_shares`）、 渡す行の無い変異の job
    （段が install の行と変異の行だけの job）は流さずに PASS とする（後の job の needs と、 まとめの job の判定のため）。
    **全部を流す**のは、 `--all-mutations`・基準が main でない・head が main の commit・選べない変更がある・workflow の
    変更が試験の行のほかに及ぶ・変異の行を書き換えられない形（行の継ぎ・前の環境変数・引数・`working-directory`・
    再利用 workflow の中）・表を読めない・表を変えたのに基準の版の表を読めない・選ぶ途中の思わぬ誤りのとき（そのときは
    段をそのまま流す）。 記録の行に「変異 全部」か「変異 選んだ N 行／全 M 行」を入れ、 門の記録の道具が読む。
    選び漏れは、 各 Core の main で 1 日 1 回、 全部を流して見つける（`--all-mutations`。 scripts/ci/README.md）。
    選ぶときは、 head の新しい clone（と、 写しを持たない Core の表には正本の新しい clone）を作業の場所の
    `job-mutation-select/` に作り、 表の file を動かして行を読む（PR のコードを動かす）。 選んだ行は
    `job-mutation-rows/` に置き、 終わったら job の物と同じく消す

結果は段ごとの終了コード・試験の件数・飛ばした試験の件数で、 PASS のときは
PR に書く記録の行を出す。 記録の行には、 head が基準を含むか・正本の ref（固定の印の版なら「固定」。 #605）・
流した道具の版（正本と同じか。 選び方の道具 `scoped_check.py` も正本と同じときだけ「正本と同じ」）・
変異の確かめの形（全部か、 選んだ行の数）・job の umask と、 製品の job に約束の配布物を渡したときはその Core・タグ・
SHA256SUMS の sha256 の頭（#648）も入れる。 終了コード: 0 PASS ／ 1 FAIL ／
2 流せない（書き方・Python の版・引数・対象の workflow が無い・`--no-wait` でほかの検査が流れている・
`--wait-limit` の上限まで待っても錠が空かない・`--work` の場所が使えない・既定の作業の場所が使えない〔道が
長すぎるなど〕・`--nice` が 0 から 19 でない）。

**PR のコードを手元で動かす。** 中身を読んでから流す。 仮の HOME と環境変数の
取り除きは、 手元の設定や認証を**うっかり**使わせないためのもので、 同じ OS の
ユーザーで動くコードを閉じ込める箱ではない（本物の HOME の認証の file や手元の
データを読め、 network にも出せる）。
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数（`git rev-parse --local-env-vars` の名前）を外す
# （MirumeAI/.github#292）。 hook や `git rebase -x` から流すと、 名指しした Repository でなく、 受け継いだ
# GIT_DIR の指すほかの Repository を読み書きする。 名前は全部外す（git も local の転送でほかの Repository の処理を
# 起こすときに全部外す）。 環境で渡した設定（`git -c`・GIT_CONFIG_COUNT）も外す（git は submodule には運ぶが、 道具は
# 運ばない。 設定は設定のファイルで渡す）。 認証と名前の変数（GIT_SSH_COMMAND・GIT_ASKPASS・GIT_CONFIG_GLOBAL など）は残す
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

try:
    import yaml
except ImportError:
    yaml = None          # 無ければ、 道具用の venv を作って流し直す（_bootstrap_yaml）

HERE = Path(__file__).resolve().parent
TOOL_REL = "scripts/ci/run_required_verification.py"
#: 変異の行の選び方の道具（#514）。 検査の道具の版の照らし（記録の行の「正本と同じ」）にも入れる
SCOPE_REL = "scripts/ci/scoped_check.py"
CANONICAL_SLUG = "MirumeAI/.github"
#: 固定の印を読む ref（正本の clone の。 #605）と、 印の commit の道具を取り出す置き場（利用者の cache の下の
#: `mirumeai/<これ>/<commit>/`）。 流し直した道具には、 流し直す前に決めた印の commit を環境変数で渡し、 流し直した道具が
#: 読み直した印と同じことを照らす（流す間に clone の `origin/main` が進んで印が変わったら止める。 流し直しを重ねない）
PIN_MAIN = "origin/main"
PIN_TOOLS = "rv-tools"
PIN_EXEC_ENV = "MIRUME_RV_PIN"
EVENT = "pull_request"
RECORD_PASS = "GitHub Actions unavailable — canonical verification PASS"
#: job を同時に流すときに絞る、 計算の部品のスレッドの数の環境変数（#149）
THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
              "OPENCV_FOR_THREADS_NUM")
#: `--jobs` の既定で、 job に使わずに残す CPU の数（道具・ほかの処理の分。 #219）
SPARE_CPUS = 2
#: `--jobs` の既定で、 同時に流す job 1 つに見込むメモリ（job ごとに venv を作って試験を流す。 #219）。
#: **実測していない見込み**。 測ったら直す
JOB_MEMORY = 2 * 1024 ** 3
#: 同じ利用者の検査の錠の置き場を変える環境変数（試験用。 #219）。 前の版の道具（1 本ずつの形）のロック
#: `required-verification.lock` は #371 で使わなくなった
LOCK_ENV = "MIRUME_RV_LOCK_DIR"
#: 同じ利用者の検査が分け合う、 同時に流す job の枠（#358）。 枠ごとのロックのファイルの名前の頭と、 枠の数を変える
#: 環境変数（試験用。 変えると、 ほかの検査と枠の数が食い違う）
SLOT_PREFIX = "required-verification-slot-"
#: 新しい形の錠（順番・枠・Repository ごと）を置く dir（利用者の cache の `mirumeai/` の下。 #358 の Reviewer B）。
#: 本人だけが読める dir（0700）でなければ使わない（Repository ごとの錠の名前の hash から、 流した Repository を
#: ほかの人に照らさせない）
SLOT_DIR = "rv-locks"
#: 機械の全部の利用者が分け合う置き場を渡す環境変数（#726。 MirumeAI/development-docs#1449 の決定 E-3-a）。 渡すと、 順番の
#: ロック・番号札・枠の錠を、 その下に道具が作る `rv-locks/` に置き、 機械の全部の利用者の検査と手元の試験（`rv_slot.py`）が
#: 同じ枠を分け合う。 同じ Repository のロックは、 今までどおり利用者ごとの置き場（`mirumeai/rv-locks/`）に置く。 渡さなければ
#: 今までどおり利用者ごと。 渡した置き場が分け合う形（`_shared_root_problem`）でなければ、 利用者ごとに戻さずに止める
#: （戻すと、 機械全体で枠を超えて重なる）。 検査の段の process には渡さない（`_PASS_ENV` に入れない）
SHARED_ENV = "MIRUME_SHARED_DIR"
#: 分け合う置き場の下に道具が作る錠の dir の権限（sticky・setgid・群が読み書き・others なし）。 sticky なので、 群のほかの
#: 利用者の錠のファイルを、 その持ち主と dir の持ち主のほかは消せず、 名前を替えられない（置き場の sticky の有無によらない）
SHARED_POOL_MODE = 0o3770
#: 分け合う置き場の錠のファイルの権限（群が読み書き。 others なし）
SHARED_FILE_MODE = 0o660
#: ほかの利用者が作った直後（権限を決める前）の錠の dir とファイルを見たとき、 見直しを待つ長さ（秒）
SHARED_SETTLE = 2.0
#: ほかの利用者の検査を、 待つ間の知らせと枠の行に出す形（名前・道・中身・process の番号を出さない。 数だけを添える）
OTHER_USERS = "ほかの利用者の検査"
SLOTS_ENV = "MIRUME_RV_SLOTS"
#: 順番のロックのファイルの名前（#358）
QUEUE_NAME = "required-verification-queue.lock"
#: 同じ Repository の検査を重ねないロックのファイルの名前の頭（#358。 試験が処理を印で数える Repository がある）
REPO_PREFIX = "required-verification-repo-"
#: 順番を待つ検査の番号札のファイルの名前の頭（#365）。 名前は順番の段に着いた時刻（単調な時計の ns）と process の
#: 番号で、 古い順に順番のロックを取る（後から着いた検査は、 先に着いた生きている札があれば取らない）
TICKET_PREFIX = "required-verification-ticket-"
#: 仮の札を、 持ち主のいない物として消してよい古さ（秒。 #365）
TMP_TICKET_AGE = 60
#: 流している間に空いた枠を見る間隔（秒。 #358）
SLOT_POLL = 5.0
#: ロックを待つ間に、 取れるかを確かめ直す間（秒）
LOCK_POLL = 1.0
#: ロックを待つ間に、 まだ待っていること（持ち主・待った時間）を出す間隔（秒。 #413）と、 それを変える環境変数
#: （試験用）。 持ち主が変わったときの知らせとは別に出す（同じ持ち主を長く待つ間も、 待っていることが分かる）
WAIT_REPORT = 300
WAIT_REPORT_ENV = "MIRUME_RV_WAIT_REPORT"
#: 既定で下げる優先度（nice の値。 #415）。 開発の機械は共有で、 人の指示で実装の処理を先に回すため、 検査は低い
#: 優先度で流す（案件の包みが `nice` で流していた分を、 道具が受け持つ）。 道具は自分の nice の値をこの値まで上げ
#: （今の値がこれ以上なら変えない。 **優先度は上げない**）、 段の process とスレッドはそれを受け継ぐ。 値は「この値に
#: する」の形で、 足し算ではない（`nice -n 10` の包みから流しても、 道具が道具を流す試験の中でも 10 のまま）。
#: 下げると、 同じ機械のほかの処理が多いときに検査の時間が延び、 時間の上限のある段（変異の確かめなど）が時間で
#: 止まりやすくなるおそれがある。 2026-12-11 に、 ほかの検査が nice 0 で 3 本流れる中で撮像側の検査を流したときは、
#: 変異の確かめの 12 片が 204〜291 秒で、 上限 900 秒の約 1/3 だった。 2026-12-23 に load average が 25〜32（CPU 16）まで
#: 混んだときは、 段が 2〜5 倍の時間かかって job の上限で止まったので、 混んでいる間は時間の上限を延ばす（#598。 下の
#: STRETCH_MAX。 MirumeAI/GDM-inspection-engine#1011）。 `--nice` で変える（0 なら下げない）
DEFAULT_NICE = 10
#: `--nice` に渡せる最大（Linux の nice の値の上限）
NICE_MAX = 19
#: job と段の時間の上限を、 流している間の機械の混み具合で延ばす（#598）。 混み具合を測る間隔（秒）・1 回の探りで使う
#: CPU の時間（秒）・延ばす倍の上限。 2026-12-23 に、 load average が 25〜32（CPU 16）の中で、 nice 10 の段が負荷の低い
#: ときの 2〜5 倍の時間かかり、 試験の不合格 0 のまま job の上限（10・15 分）で止まった（4 回）。 延ばすのは
#: STRETCH_MAX 倍までで、 本当に止まった（いつまでも待つ）段も、 上限 × この倍で止まる。 混んでいないときは延ばさない
METER_EVERY = 5.0
PROBE_CPU = 0.05
STRETCH_MAX = 3.0
#: 段の process に、 流している間の機械の混み具合の測りを書いたファイルの道を渡す環境変数と、 そのファイルの名前（段ごとの
#: 記録の置き場 `logs/` に置く）。 段の中の子（変異の確かめの仕組みの行ごとの上限・試験の中の上限）が、 job と段の上限と
#: 同じ倍で延ばすのに読む（#607。 読み方は `mutation_engine.time_stretch`。 名前は `mutation_engine.LOAD_ENV` と同じ）
LOAD_ENV = "MIRUME_RV_LOAD"
LOAD_FILE = "load.json"
#: 道具用の venv で流し直したことの印（`_bootstrap_yaml`）と、 流し直す前の process が下げる前の nice の値を、 流し
#: 直した process に渡す環境変数（#415 の Reviewer A の MINOR 1）。 流し直した process は、 もう下がった後なので、
#: 自分の値だけでは「変えません」と出してしまう。 値は表示だけに使い（下げる処理は「この値にする」形なので二重に
#: ならない）、 読んだら消す（段の process には、 決めた名前の環境変数しか渡らない）
BOOTSTRAP_ENV = "MIRUME_RV_BOOTSTRAPPED"
NICE_BEFORE_ENV = "MIRUME_RV_NICE_BEFORE"
#: job の umask（#527。 MirumeAI/development-docs#1050 の 2026-12-17 の利用者の決定の 1 つ目）。 道具は、 job を流す前
#: （変異の行を選ぶ前。 選ぶときも PR のコードを動かす）に自分の process の umask をこの値にし、 job のスレッドと段の
#: process（clone・venv・試験）はそれを受け継ぐ（umask は process 全体の値で、 スレッドごとには決められない。 優先度と
#: 同じく、 スレッドと段の process を作る前に決める）。 流す人の shell の umask を受け継ぐと、 作る物の権限を照らす試験と、
#: その変異の確かめの答えが、 流す人で変わった（MirumeAI/GDM-inspection-engine#1029 の 1 回目で、 umask 077 で流した
#: 変異の確かめが FAIL）。 022 は GitHub の runner と、 ふつうの shell の値。 道具が終わるときに元に戻す
JOB_UMASK = 0o022
#: job の置き場（`job-NN` と、 その下の clone の置き場・仮の HOME・一時の場所、 変異の行を選ぶ置き場とその下）の権限
#: （#527）。 umask 022 で作った形と同じ 755 を、 作った後に chmod で決める（流す人の umask と上のフォルダの setgid に
#: よらない）。 作業の場所（700）の下なので、 ほかの人には見えない
JOB_DIR_MODE = 0o777 & ~JOB_UMASK
#: `--work` を渡さないときの作業の場所の置き場（利用者の cache の下の `mirumeai/<これ>/<番号>`。 #415）。 片付けの道具
#: （case_cache.py の WORK_PARENTS）が扱う決まった置き場と同じ形（名前は 1〜9 桁の数）。 システムの一時の置き場に
#: 作っていたときは、 誰も片付けずに溜まった（#415 の追記。 約 600 個・約 130 GB）
WORK_PARENT = "w"
WORK_NUMBER_DIGITS = 9
#: Unix ソケット（AF_UNIX）の道の上限（バイト。 sun_path の 108 バイトから終わりの NUL を引いた数。 Python は、
#: これより長い道を「AF_UNIX path too long」で断る）
SOCKET_PATH_MAX = 107
#: 作業の場所の下に、 道具と試験が足す道のうち、 知っている中でいちばん長いソケットの道（#226 で見つけた試験。
#: 写しの同期の道具の RV_SOCKET_TAIL と同じ）。 道具は job の一時の場所（TMPDIR）を <作業の場所>/job-NN/temp に作り、
#: 試験はその下の tempfile の dir（tmp と 8 字）の下にソケットを作る
SOCKET_TAIL = "/job-01/temp/tmpxxxxxxxx/site_fakepkg_stop2/fakepkg_stop2/sub/s"
#: 既定の作業の場所の道の長さの上限（バイト。 107 − 63 = 44）。 これより長いと、 撮像側の試験がソケットの道の上限を
#: 超えて落ちる（案件の包みが短い道を `--work` に渡していた理由。 #415）。 既定の作業の場所の道が超えるときは、 何も
#: 流さずに止める（`--work` で渡した道は照らさない。 今までどおり）
WORK_PATH_MAX = SOCKET_PATH_MAX - len(SOCKET_TAIL.encode("utf-8"))

#: 製品のパッケージの試験の job に、 選んだ Core の約束の配布物（Core の公開の面の型だけを持つ小さな wheel）と依存を照らして
#: 渡す（#648。 MirumeAI/.github#648 の 2026-12-25 の利用者の決定 58-1-a〜58-6-a。 MirumeAI/development-docs#1319 の決定 52-a）。
#: 渡すのは、 正本の再利用 workflow（CONTRACT_WORKFLOW）の中の製品の job（CONTRACT_JOB）だけ（呼び手の workflow の job には
#: 渡さない。 再利用 workflow は正本の固定の版から読むので、 Pull Request が渡し先を変えられない）。 job の入力（CONTRACT_INPUT）
#: は流す前の知らせだけに使う（流すかは job の条件が決める）
CONTRACT_WORKFLOW = ".github/workflows/basic-checks-reusable.yml"
CONTRACT_JOB = "product"
CONTRACT_INPUT = "run-product-tests"
#: job に渡す環境変数（job の置き場の中の、 照らして写した物の置き場の道 1 つ。 案件のフォルダの道は渡さない）と、 その置き場の
#: 名前（`job-NN/` の下。 job の物と同じく、 終わったら消す）と、 道具が書く hash つきの lock のファイルの名前
CONTRACT_ENV = "MIRUME_CONTRACT_HOUSE"
CONTRACT_DIR = "contract"
CONTRACT_LOCK = "lock.txt"
#: 約束の配布物の在る最初の版（両 Core の束に `contract/` が在るのは v0.25.0 から）。 これより前の版を選んだ Core には約束の
#: 配布物が無い。 版の記録の照らし（release_record_check.CONTRACT_SINCE。 この版から sha256sums_sha256 を求める）と同じ（試験が
#: 照らす）
CONTRACT_SINCE = (0, 25, 0)
#: 外観検査の組の Core（versions.yaml の節の鍵 → 出力に出す Repository の名前・束の置き場〔`--wheelhouse` の下〕・本体の配布物の
#: 名前・約束の配布物の名前。 名前は PEP 503 の形）。 撮像側を先に。 置き場と本体の名前は開発の venv の道具（dev/make_venvs.py の
#: BUNDLE_DIRS の新しい名前・IA_DIST・PDM_DIST）と同じ（試験が照らす）。 前の名前の置き場（ia・pdm）は v0.10.0 までの束の物で、
#: 約束の配布物の在る束は無いので読まない
CONTRACT_CORES = {
    "gdm_inspection_engine": ("GDM-inspection-engine", "gdm-inspection-engine", "mirumeai-gdm-inspection-engine",
                              "mirumeai-gdm-inspection-engine-contract"),
    "gdm_inspection": ("GDM-inspection", "gdm-inspection", "mirumeai-gdm-inspection",
                       "mirumeai-gdm-inspection-contract"),
}
#: 撮像側の束の Web の venv の lock に依存として載る、 判定側の約束の配布物（撮像側はどの venv でも両 Core の共有の層を読む。
#: MirumeAI/GDM-inspection-engine#1308・MirumeAI/development-docs#1253 の決定 19-2-a）。 ほかの Core の配布物の行は今どおり断り、
#: この名前の行だけを、 判定側の約束の配布物の在る版を選んでいて、 選んだ判定側の束の約束の配布物と同じ版・sha256 のときに
#: 受ける（違う・判定側を選んでいなければ止める。 写すのは 1 つ。 #692）
CONTRACT_SHARED = CONTRACT_CORES["gdm_inspection"][3]
#: 依存の組を取る Core と lock（撮像側の束の Web の venv の lock から、 撮像側自身の行を除いた全部。 決定 58-3-a。 名前を手で
#: 並べない）と、 束の中の依存の wheel の置き場
CONTRACT_DEPS_CORE = "gdm_inspection_engine"
CONTRACT_DEPS_LOCK = "requirements-web.lock"
CONTRACT_WHEELS = "wheelhouse"
#: 束の中で SHA256SUMS に載らない物（SHA256SUMS そのものと、 その sha256 を持つ release.json。 開発の venv の道具の SUMS_SELF と同じ）
CONTRACT_UNLISTED = ("SHA256SUMS", "release.json")
#: 読む小さなファイル（SHA256SUMS・release.json・lock）の大きさの上限（バイト）
CONTRACT_TEXT_MAX = 4 * 1024 * 1024

#: 変異の行を選ぶ置き場（head と正本の新しい clone）と、 選んだ行を置く置き場（作業の場所の下。 名前が `job-` で始まるので、
#: job の clone と同じく、 終わったとき・止めたときに消す。 `--keep` なら残す。 #514）
MUTATION_SELECT_DIR = "job-mutation-select"
MUTATION_ROWS_DIR = "job-mutation-rows"
#: 選んだ変異の行を、 出力に並べる数の上限（多いときは数だけ）
MUTATION_SHOW = 40
#: 変異の行の `--part K/N`（変異の仕組みの `parse_part` と同じ形）
_PART = r"[1-9][0-9]*/[1-9][0-9]*"
#: 絞った変異の行を流す段の命令が流す script（#514）。 workflow の変異の行を、 これを流す命令に替える。 表を workflow の
#: 行と同じ形で読み（Core の表は段の `MIRUMEAI_DOT_GITHUB` で正本の仕組みを読む）、 選んだ時と表の行の数と、 渡された行の
#: 中身が同じことを照らしてから（違えば流さずに 2 で落ちる）、 渡された行だけの表で仕組みの main を流す（`scoped_check.RUN_ROWS`
#: と同じ形。 表の部分〔`--part`〕は、 検査の道具が選んだ行を変異の行ごとに分けて渡すので使わない）
RUN_SELECTED = r'''
import json, os, sys
with open(sys.argv[1], encoding="utf-8") as f:
    spec = json.load(f)
sys.path.insert(0, os.path.abspath(spec["dir"]))
if spec["kind"] == "self":
    import mutation_engine as e
    t = e.self_table()
else:
    import mutation_check as m           # 表が仕組みを読む（置き場の写しか、 MIRUMEAI_DOT_GITHUB の正本）
    import mutation_engine as e          # 表が読んだ仕組み（同じ module）
    t = m.TABLE
rows = [[str(x) for x in r] for r in t.rows]
if len(rows) != spec["total"]:
    print(f"変異の表の行の数が、 検査の道具が選んだ時と違います（{len(rows)} と {spec['total']}）。 流しません")
    sys.exit(2)
for i, want in spec["rows"]:
    if not 0 <= i < len(rows) or rows[i] != want:
        print(f"変異の表の {i + 1} 行目が、 検査の道具が選んだ時と違います。 流しません")
        sys.exit(2)
print(f"検査の道具が Pull Request の差から選んだ変異の行だけを流します（この段 {len(spec['rows'])} 行・選んだ行 "
      f"{spec['picked']} 行・表の全部 {spec['total']} 行。 選び方は scripts/ci/scoped_check.py と同じ。 #514）", flush=True)
if not spec["rows"]:
    print("この段で流す行はありません")
    sys.exit(0)
sys.exit(e.main([], t._replace(rows=tuple(t.rows[i] for i, _w in spec["rows"]))))
'''

#: 出力の行を崩しうる字の種類（制御・書式・行の区切り・段落の区切り。 U+0085 は Cc）。
#: 名前にあると、 出力に記録の行に似た独立した行を作れる・文字の向きを変えて見せかけを作れる（#77）
#: 孤立した surrogate（Cs）も、 出力の所で落ちないよう escape する
BREAKING = ("Cc", "Cf", "Zl", "Zp", "Cs")


def _show(name) -> str:
    """出力に出す名前（workflow のファイル名・job・段・対象外の理由・止まるときの文）。 行を崩しうる字は
    \\uXXXX（U+FFFF を超える字は \\UXXXXXXXX）にする。 `\\` そのものも `\\\\` にして、 名前に
    文字どおり書いた `\\u2028` と、 escape した本物の U+2028 を見分けられるようにする（#121）。
    表示だけに使い、 結果の鍵には使わない。"""
    return "".join("\\\\" if c == "\\" else
                   (f"\\u{ord(c):04x}" if ord(c) <= 0xFFFF else f"\\U{ord(c):08x}")
                   if unicodedata.category(c) in BREAKING else c for c in str(name))

#: job の id の形（GitHub と同じ）。 **これに合わない id は流さない**。 `/` を含む id は、 再利用
#: workflow の中の job の鍵（`呼ぶ job/中の job`）と重なり、 落ちた job の結果を後の job の結果で
#: 上書きして PASS にできた。 改行などの字で出力を崩す道もここで閉じる（#77 の Reviewer B）
JOB_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")

#: 再利用 workflow は正本の main だけ。 ほかの Repository や枝を指すものは、
#: 手元で同じものを取れる保証が無いので止める。
REUSABLE = re.compile(r"^MirumeAI/\.github/(\.github/workflows/[^@/]+\.ya?ml)@main$")

#: 約束の配布物を照らす形（#648）。 lock の 1 行と SHA256SUMS の 1 行と build.python は、 開発の venv の道具（dev/make_venvs.py の
#: LOCK_LINE・SUMS_LINE・PY_RECORD）と同じ形（写しの組なので、 試験が同じことを照らす）。 wheel のファイルの名前は
#: `<名前>-<版>(-<build>)-<python>-<abi>-<platform>.whl`（名前と版に `-` は無い）
_LOCK_LINE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9A-Za-z][0-9A-Za-z.+!_-]*)((?:\s+--hash=sha256:[0-9a-f]{64})+)")
_SUMS_LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")
_PY_RECORD = re.compile(r"([0-9]+)\.([0-9]+)(?:\.[0-9]+)?")
_WHEEL_NAME = re.compile(r"([A-Za-z0-9](?:[A-Za-z0-9._]*[A-Za-z0-9])?)-([0-9][0-9A-Za-z.+!_]*)(?:-[0-9][A-Za-z0-9_.]*)?"
                         r"-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+\.whl")
_CONTRACT_TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")

#: 読める鍵。 **`defaults` は入れない**（段の shell や置き場所を変えるのに、
#: 読まずに流すと別の場所・別の shell で PASS になる）。
WORKFLOW_KEYS = {"name", "on", "permissions", "jobs", "env", "concurrency", "run-name"}
JOB_KEYS = {"name", "runs-on", "timeout-minutes", "steps", "needs", "if", "env",
            "permissions", "uses", "with", "concurrency"}
STEP_KEYS = {"name", "id", "uses", "with", "run", "env", "if", "shell",
             "working-directory", "timeout-minutes", "continue-on-error"}
PR_FILTER_KEYS = {"branches", "branches-ignore", "paths", "paths-ignore", "types"}

#: PR のコードへ渡す環境変数。 **ここに無いものは渡さない**（token・ssh の agent・
#: git の設定と認証・手元の画面へ届くものなど。 除く名前の表は、 抜けが出る）。
_PASS_ENV = {"PATH", "LANG", "LANGUAGE", "TERM", "USER", "LOGNAME", "SHELL", "TZ",
             "LD_LIBRARY_PATH", "FONTCONFIG_FILE", "FONTCONFIG_PATH",
             "PIP_CACHE_DIR", "PLAYWRIGHT_BROWSERS_PATH"}
#: proxy は、 認証（`user:pass@`）を含まないときだけ渡す
_PROXY_ENV = {"http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"}


class Unsupported(Exception):
    """流せない書き方。 黙って飛ばさずに止める。"""


# ------------------------------------------------------------------ PyYAML
def _bootstrap_yaml(nice_before: int | None = None) -> None:
    """PyYAML が無ければ、 道具用の venv を作って入れ、 その中で流し直す。

    **無いまま流すと、 workflow を読めない。** 手で入れる手順を増やさないよう、
    cache の下に道具専用の venv を作る（検査する job の venv とは別）。
    nice_before（この process が下げる前の nice の値）は、 流し直した process が優先度の行に出すために渡す（#415）。
    """
    if yaml is not None:
        return
    if os.environ.get(BOOTSTRAP_ENV):
        sys.exit("PyYAML を入れた venv でも読み込めませんでした。 道具用の venv を消して流し直してください")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    venv = cache / "mirumeai" / "required-verification-venv"
    py = venv / "bin" / "python"
    try:
        if not py.exists():
            print(f"PyYAML が無いので、 道具用の venv を作ります: {venv}", file=sys.stderr)
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        if subprocess.run([str(py), "-c", "import yaml"], capture_output=True).returncode:
            subprocess.run([str(py), "-m", "pip", "install", "--quiet", "pyyaml"], check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"道具用の venv を作れませんでした（{e}）。 Python の venv と pip が要ります", file=sys.stderr)
        sys.exit(2)
    env = dict(os.environ, **{BOOTSTRAP_ENV: "1"})
    if nice_before is not None:
        env[NICE_BEFORE_ENV] = str(nice_before)
    os.execve(str(py), [str(py), str(Path(__file__).resolve()), *sys.argv[1:]], env)


def _nice_before_bootstrap(now: int) -> int | None:
    """道具用の venv で流し直した process なら、 流し直す前の process が下げる前の nice の値（#415 の Reviewer A の
    MINOR 1）。 そうでなければ None。 環境変数は読んだら消す（入れ子の検査や次の main() に持ち越さない）。
    流し直した印が無い・整数でない・nice の値の範囲（−20〜19）の外・今の値より大きい（道具は優先度を上げない）
    ときは使わない（表示だけに使う値なので、 疑わしければ自分の値を出す）。"""
    raw = os.environ.pop(NICE_BEFORE_ENV, None)
    if raw is None or not os.environ.get(BOOTSTRAP_ENV) or not re.fullmatch(r"-?[0-9]{1,2}", raw):
        return None
    value = int(raw)
    return value if -20 <= value <= min(now, NICE_MAX) else None


# ------------------------------------------------------------------ 式
_TOKEN = re.compile(r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>\d+(?:\.\d+)?)"
                    r"|(?P<op>==|!=|&&|\|\||!|\(|\))|(?P<name>[A-Za-z_][A-Za-z0-9_.\-]*))")
_STATUS = ("success", "always", "failure", "cancelled")


def _tokens(text: str) -> list:
    out, i = [], 0
    while i < len(text):
        if text[i:].strip() == "":
            break
        m = _TOKEN.match(text, i)
        if not m or m.end() == i:
            raise Unsupported(f"式を読めません: {text!r}")
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        i = m.end()
    return out


def _truthy(v) -> bool:
    return not (v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0))


def _num(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v.strip()) if v.strip() else 0.0
    except ValueError:
        return float("nan")


def _equal(a, b) -> bool:
    """GitHub の比べ方: 文字どうしは大文字小文字を区別しない。 型が違えば数にする。"""
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()
    if type(a) is type(b):
        return a == b
    return _num(a) == _num(b)


class Expr:
    """workflow の式（`${{ }}` と `if:`）の、 今の workflow が使う範囲だけを読む。

    **知らない値・関数は止める**（Unsupported）。 黙って空にすると、 段の条件が
    変わったまま流れる。 status の関数は job の今の状態（success / failure /
    skipped）で決まる。 演算子の強さは GitHub と同じ（`!` > `==` `!=` > `&&` > `||`）。
    """

    def __init__(self, ctx: dict, status: str = "success"):
        self.ctx, self.status = ctx, status

    def eval(self, text: str):
        self._t, self._i = _tokens(text), 0
        v = self._or()
        if self._i != len(self._t):
            raise Unsupported(f"式を読めません: {text!r}")
        return v

    def uses_status(self, text: str) -> bool:
        return any(k == "name" and v in _STATUS for k, v in _tokens(text))

    def _peek(self):
        return self._t[self._i] if self._i < len(self._t) else (None, None)

    def _take(self, kind=None, value=None):
        k, v = self._peek()
        if k is None or (kind and k != kind) or (value and v != value):
            raise Unsupported("式の途中で読めなくなりました")
        self._i += 1
        return v

    def _or(self):
        v = self._and()
        while self._peek() == ("op", "||"):
            self._take()
            rhs = self._and()
            v = v if _truthy(v) else rhs
        return v

    def _and(self):
        v = self._cmp()
        while self._peek() == ("op", "&&"):
            self._take()
            rhs = self._cmp()
            v = rhs if _truthy(v) else v
        return v

    def _cmp(self):
        v = self._unary()
        if self._peek() in (("op", "=="), ("op", "!=")):
            op = self._take()
            rhs = self._unary()
            return _equal(v, rhs) if op == "==" else not _equal(v, rhs)
        return v

    def _unary(self):
        if self._peek() == ("op", "!"):
            self._take()
            return not _truthy(self._unary())
        return self._primary()

    def _primary(self):
        k, v = self._peek()
        if k == "op" and v == "(":
            self._take()
            inner = self._or()
            self._take("op", ")")
            return inner
        if k == "str":
            self._take()
            return v[1:-1].replace("''", "'")
        if k == "num":
            self._take()
            return float(v) if "." in v else int(v)
        if k == "name":
            self._take()
            if v in ("true", "false"):
                return v == "true"
            if v == "null":
                return None
            if v in _STATUS:
                self._take("op", "(")
                self._take("op", ")")
                return {"success": self.status == "success", "always": True,
                        "failure": self.status == "failure", "cancelled": False}[v]
            return self._lookup(v)
        raise Unsupported("式を読めません")

    def _lookup(self, name: str):
        parts = name.split(".")
        if parts[0] == "env":
            # env の文脈は workflow・job・段に書いたもの（と GITHUB_ENV）だけ。 手元の環境変数は入れない
            return self.ctx.get("env", {}).get(".".join(parts[1:]), "")
        cur = self.ctx
        for p in parts:
            if not isinstance(cur, dict) or p not in cur:
                raise Unsupported(f"知らない値: {name}")
            cur = cur[p]
        return cur


def _to_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


_SUBST = re.compile(r"\$\{\{(.*?)\}\}", re.S)


def _subst(text: str, ex: Expr) -> str:
    return _SUBST.sub(lambda m: _to_str(ex.eval(m.group(1))), text)


def _cond(raw, ex: Expr) -> bool:
    """`if:` を評価する。 status の関数が無ければ `success() && (...)` と同じ。"""
    if raw is None:
        return ex.status == "success"
    if isinstance(raw, bool):
        return raw and ex.status == "success"
    text = str(raw).strip()
    m = re.fullmatch(r"\$\{\{(.*)\}\}", text, re.S)
    if m:
        text = m.group(1)
    v = _truthy(ex.eval(text))
    return v if ex.uses_status(text) else (v and ex.status == "success")


# ------------------------------------------------------------------ paths・branches
def _glob(pat: str) -> re.Pattern:
    """workflow の filter の glob。 `**` は `/` を越え、 `*`・`?` は越えない。"""
    if "+" in pat or "[" in pat:
        raise Unsupported(f"この glob は読めません: {pat!r}")
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pat.startswith("**", i):
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _matches(name: str, patterns: list) -> bool:
    """後ろの `!` の pattern が、 前の一致を打ち消す（GitHub と同じ順の決まり）。"""
    hit = False
    for p in patterns:
        if p.startswith("!"):
            if _glob(p[1:]).match(name):
                hit = False
        elif _glob(p).match(name):
            hit = True
    return hit


def _pr_filter(on) -> dict | None:
    """workflow が pull_request で動くなら、 その条件。 動かないなら None。

    `pull_request_target` は止める（base の側の workflow と権限で動くので、
    head の workflow を流しても同じにならない）。
    """
    if isinstance(on, str):
        events = {on}
    elif isinstance(on, (list, dict)):
        events = {str(e) for e in on}
    else:
        raise Unsupported(f"on: を読めません: {on!r}")
    if "pull_request_target" in events:
        raise Unsupported("pull_request_target の workflow は流せません")
    if EVENT not in events:
        return None
    cfg = (on.get(EVENT) if isinstance(on, dict) else None) or {}
    if not isinstance(cfg, dict) or set(cfg) - PR_FILTER_KEYS:
        raise Unsupported(f"pull_request の条件を読めません: {cfg!r}")
    for k, v in cfg.items():
        if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            raise Unsupported(f"pull_request の {k} は文字の並び（list）にしてください: {v!r}")
    return cfg


def _selected(cfg: dict, base_branch: str, changed: list) -> tuple:
    types = cfg.get("types")
    if types is not None and not {"opened", "synchronize", "reopened"} & set(types):
        return False, "PR の更新では動かない（types）"
    if "branches" in cfg and not _matches(base_branch, cfg["branches"]):
        return False, f"基準の枝 {base_branch} が branches に合わない"
    if "branches-ignore" in cfg and _matches(base_branch, cfg["branches-ignore"]):
        return False, f"基準の枝 {base_branch} が branches-ignore に合う"
    if "paths" in cfg and not any(_matches(f, cfg["paths"]) for f in changed):
        return False, "paths に合う変更が無い"
    if "paths-ignore" in cfg and changed and all(_matches(f, cfg["paths-ignore"]) for f in changed):
        return False, "変更がすべて paths-ignore に合う"
    return True, ""


# ------------------------------------------------------------------ git
def _git(repo: Path, *args, check=True) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and p.returncode:
        raise Unsupported(f"git {' '.join(args)} が失敗しました: {p.stderr.strip()}")
    return p.stdout.strip()


def _git_paths(repo: Path, cmd: str, *args, check=True) -> list:
    """git が出すファイルの名前の一覧。 **-z で読む**（#73）。

    既定（`core.quotepath=true`）では、 ASCII でない名前が `"docs/\\343\\203..."` の形（引用と
    8 進）で出て、 workflow の `paths` に合わず、 その workflow が黙って「対象外」になった。
    -z なら名前をそのまま NUL で区切って出す（改行を含む名前も 1 つのまま）。
    """
    p = subprocess.run(["git", "-C", str(repo), cmd, "-z", *args], capture_output=True)
    if check and p.returncode:
        err = p.stderr.decode("utf-8", "replace").strip()
        raise Unsupported(f"git {cmd} {' '.join(args)} が失敗しました: {err}")
    return [f for f in p.stdout.decode("utf-8", "surrogateescape").split("\0") if f]


def _slug(repo: Path) -> tuple:
    url = _git(repo, "remote", "get-url", "origin", check=False)
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    return (f"{m.group(1)}/{m.group(2)}" if m else f"local/{repo.name}"), (url or None)


def _blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


# ------------------------------------------------------------------ 固定の印（#605）
_PIN_MODULE = None


def _pin_module():
    """固定の印の部品（`canonical_pin.py`。 この道具と同じ置き場）。 道具を module として読み込む試験でも、 置き場を
    `sys.path` に足さずに読む。"""
    global _PIN_MODULE
    if _PIN_MODULE is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("canonical_pin", HERE / "canonical_pin.py")
        if spec is None or spec.loader is None:
            raise Unsupported("固定の印の部品（canonical_pin.py）を読めません")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PIN_MODULE = mod
    return _PIN_MODULE


def _pin_git(canon: Path, *args) -> subprocess.CompletedProcess:
    """固定の印を読む git（置き換えの ref を効かせない。 出力は bytes）。"""
    return subprocess.run(["git", "--no-replace-objects", "-C", str(canon), *args], capture_output=True)


def _pin_commit(canon: Path) -> str:
    """正本の clone の `origin/main` の固定の印の commit（40 桁）。 使えなければ Unsupported（何も流さずに止める）。"""
    cp = _pin_module()
    redo = "（.github の clone を git pull --ff-only で最新にしてから流してください）"
    r = _pin_git(canon, "cat-file", "blob", f"{PIN_MAIN}:{cp.PIN_REL}")
    if r.returncode:
        raise Unsupported(f"正本の clone の {PIN_MAIN} に固定の印（{cp.PIN_REL}）がありません{redo}")
    try:
        pin = cp.parse(r.stdout)
    except cp.PinError as e:
        raise Unsupported(f"{e}（{PIN_MAIN} の {cp.PIN_REL}）") from None
    if _pin_git(canon, "cat-file", "-e", f"{pin}^{{commit}}").returncode:
        raise Unsupported(f"固定の印の commit {pin[:12]} が、 正本の clone にありません{redo}")
    if _pin_git(canon, "merge-base", "--is-ancestor", pin, PIN_MAIN).returncode:
        raise Unsupported(f"固定の印の commit {pin[:12]} が、 正本の {PIN_MAIN} の祖先ではありません")
    if _pin_git(canon, "cat-file", "-e", f"{pin}:{cp.AWARE_REL}").returncode:
        raise Unsupported(f"固定の印の commit {pin[:12]} の検査の道具は、 固定の形を知りません（最初の固定の前の commit）。"
                          " 印を上げる Pull Request の merge を待ってから流してください")
    return pin


def _pin_listing(canon: Path, pin: str) -> dict:
    """印の commit の `scripts/ci/` のふつうのファイル（道 → (mode, blob)）。 symlink と submodule は取り出さない。"""
    r = _pin_git(canon, "ls-tree", "-r", "-z", "--full-tree", pin, "--", "scripts/ci/")
    if r.returncode:
        raise Unsupported(f"固定の印の commit {pin[:12]} の道具の一覧を読めません")
    out = {}
    for ent in filter(None, r.stdout.split(b"\0")):
        meta, _, rel = ent.partition(b"\t")
        mode, kind, oid = meta.decode("ascii").split(" ")
        if kind == "blob" and mode in ("100644", "100755"):
            out[rel.decode("utf-8", "surrogateescape")] = (mode, oid)
    if "scripts/ci/run_required_verification.py" not in out:
        raise Unsupported(f"固定の印の commit {pin[:12]} に検査の道具がありません")
    return out


def _private_dir(path: Path) -> None:
    """本人だけの dir を作るか、 既にあれば、 symlink でない本人の dir で、 グループと others が書けないことを照らす
    （権限は変えない）。"""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise Unsupported(f"固定の版の道具の置き場（{_show(path)}）が、 本人の・リンクでない・グループと others が書けない dir"
                          " ではありません（権限は変えません）")


def _unlock_tree(path: Path) -> None:
    """読むだけの形にした置き場を消せるようにして消す（取り合いで負けた一時の置き場だけ）。"""
    for root, dirs, _files in os.walk(path):
        os.chmod(root, 0o700)
        for d in dirs:
            p = os.path.join(root, d)
            if not os.path.islink(p):
                os.chmod(p, 0o700)
    shutil.rmtree(path, ignore_errors=True)


def _pin_tree_problem(top: Path, want: dict) -> "str | None":
    """取り出した置き場が、 印の commit の `scripts/ci/` のふつうのファイルとちょうど同じか（足りない・多い・中身が違う・
    リンク・書ける物が無いか）。 同じなら None。"""
    try:
        st = os.lstat(top)
    except OSError:
        return "置き場がありません"
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o222:
        return "置き場が、 本人の・リンクでない・読むだけの dir ではありません"
    seen = set()
    for root, dirs, files in os.walk(top):
        for name in dirs + files:
            p = os.path.join(root, name)
            ls = os.lstat(p)
            rel = os.path.relpath(p, top)
            if stat.S_ISLNK(ls.st_mode) or ls.st_uid != os.getuid() or ls.st_mode & 0o222:
                return f"{_show(rel)} がリンクか、 本人の読むだけの物ではありません"
            if stat.S_ISREG(ls.st_mode):
                seen.add(rel)
                if rel not in want:
                    return f"{_show(rel)} は印の commit にありません"
                with open(p, "rb") as f:
                    if _blob_sha(f.read()) != want[rel][1]:
                        return f"{_show(rel)} の中身が印の commit と違います"
            elif not stat.S_ISDIR(ls.st_mode):
                return f"{_show(rel)} はふつうのファイルでも dir でもありません"
    missing = sorted(set(want) - seen)
    if missing:
        return f"{_show(missing[0])} など {len(missing)} 個が足りません"
    return None


def _pin_tools(canon: Path, pin: str) -> Path:
    """印の commit の `scripts/ci/` を、 利用者の cache の下の `mirumeai/rv-tools/<commit>/` に取り出し（あれば照らして使う）、
    そこの `scripts/ci/` の道を返す。 取り出すときは同じ置き場の一時の dir に書いてから名前を替える（同時に流した検査と
    取り合っても、 半端な置き場を使わない）。 ファイルは 444（実行できる物は 555）、 dir は 555。"""
    want = _pin_listing(canon, pin)
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mirumeai" / PIN_TOOLS
    _private_dir(base)
    final = base / pin
    if not os.path.lexists(final):
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix=f".tmp-{pin[:12]}-", dir=base))
        try:
            for rel, (mode, oid) in sorted(want.items()):
                r = _pin_git(canon, "cat-file", "blob", oid)
                if r.returncode:
                    raise Unsupported(f"固定の印の commit {pin[:12]} の {_show(rel)} を読めません")
                dest = tmp / rel
                dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                dest.write_bytes(r.stdout)
                os.chmod(dest, 0o555 if mode == "100755" else 0o444)
            for root, dirs, _files in os.walk(tmp, topdown=False):
                for d in dirs:
                    os.chmod(os.path.join(root, d), 0o555)
            os.chmod(tmp, 0o555)
            try:
                os.rename(tmp, final)
            except OSError:
                if not os.path.lexists(final):
                    raise
                _unlock_tree(tmp)         # 同時に流した検査が先に置いた（下で同じく照らす）
        except BaseException:
            if tmp.exists():
                _unlock_tree(tmp)
            raise
    problem = _pin_tree_problem(final, want)
    if problem:
        raise Unsupported(f"固定の版の道具の置き場（{_show(final)}）が、 印の commit {pin[:12]} と違います（{problem}）。"
                          " 中身を確かめてから置き場を消し、 流し直してください（道具は消しません）")
    return final / "scripts" / "ci"


def _resolve_canonical(a, argv: list) -> None:
    """正本の ref と記録の行の ref の欄（`a.canonical_label`）を決める（#605）。 ほかの Repository の検査で
    `--canonical-ref` を渡していなければ、 固定の印の commit にし、 動いている道具が印の commit の取り出した置き場の物で
    なければ、 そこの道具で流し直す（戻らない）。 使えないときは Unsupported。"""
    cp = _pin_module()
    target = Path(_git(Path(a.repo), "rev-parse", "--show-toplevel"))
    canon = Path(_git(Path(a.canonical), "rev-parse", "--show-toplevel"))
    slug, _url = _slug(target)
    passed = os.environ.pop(PIN_EXEC_ENV, None)    # 段の process には渡さない（決めた名前の環境変数しか渡らないが、 読んだら消す）
    if slug == CANONICAL_SLUG or a.canonical_ref is not None:
        if passed is not None:
            raise Unsupported("固定の版の道具として流し直したのに、 正本の ref を固定にしない形です（流し直しの引数が違う）")
        if a.canonical_ref is None:
            a.canonical_ref = PIN_MAIN            # .github 自身の検査は今までどおり（固定は、 ほかの Repository の物）
            a.canonical_label = PIN_MAIN
        elif slug == CANONICAL_SLUG:
            a.canonical_label = a.canonical_ref
        else:
            a.canonical_label = f"{cp.OUTSIDE_WORD}{a.canonical_ref}"
            print(f"注意: --canonical-ref を渡したので、 固定の印の外の道具で流します（記録の行の正本の ref は"
                  f"「{_show(a.canonical_label)}」。 門の記録には使えません。 #605）", flush=True)
        return
    pin = _pin_commit(canon)
    if passed is not None and passed != pin:
        raise Unsupported(f"固定の印が流す間に変わりました（{passed[:12]} → {pin[:12]}）。 流し直してください")
    tools = _pin_tools(canon, pin)
    if HERE != tools.resolve():
        if passed is not None:
            raise Unsupported("固定の版の道具として流し直したのに、 道具が固定の版の置き場にありません")
        print(f"固定の印の commit {pin[:12]} の道具で流し直します（{_show(tools)}）", flush=True)
        args = list(sys.argv[1:] if argv is None else argv)
        # 流し直す前に下げる前の nice の値を渡す（流し直した道具が、 下げた値を出すため。 同じ Python で PyYAML は読める）
        env = dict(os.environ, **{PIN_EXEC_ENV: pin, BOOTSTRAP_ENV: "1", NICE_BEFORE_ENV: str(a.nice_before)})
        sys.stdout.flush()
        sys.stderr.flush()
        os.execve(sys.executable, [sys.executable, "-B", str(tools / Path(TOOL_REL).name), *args,
                                   "--canonical", str(canon)], env)
    a.canonical_ref = pin
    a.canonical_label = cp.PIN_WORD


def _clone(src: Path, sha: str, dest: Path, origin_url: str | None) -> None:
    """head の新しい clone。 元の clone の作業ツリー・ref・設定は変えない。

    `--shared` で元の objects を読むだけにする（大きな履歴を写さない）。
    LFS は CI の checkout と同じく取り出さない（pointer のまま）。
    """
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0")
    dest.parent.mkdir(parents=True, exist_ok=True)
    for args in (["clone", "--quiet", "--shared", "--no-checkout", str(src), str(dest)],
                 ["-C", str(dest), "checkout", "--quiet", "--detach", sha]):
        p = subprocess.run(["git", *args], capture_output=True, text=True, env=env)
        if p.returncode:
            raise RuntimeError(f"clone できませんでした: {p.stderr.strip()}")
    if origin_url:
        subprocess.run(["git", "-C", str(dest), "remote", "set-url", "origin", origin_url],
                       capture_output=True, check=True)


def _inside(base: Path, rel: str) -> Path:
    """作業場所の中の道。 **外へ出る道（絶対の道・`..`）は止める。**"""
    p = (base / rel).resolve()
    b = base.resolve()
    if p != b and b not in p.parents:
        raise RuntimeError(f"作業場所の外の道は使えません: {rel!r}")
    return p


def _plain_rel(value: str, where: str) -> None:
    if value.startswith("/") or ".." in Path(value).parts:
        raise Unsupported(f"{where}: 作業場所の外へ出る道は使えません: {value!r}")


# ------------------------------------------------------------------ 計画
class Plan:
    """流す workflow・job・段を、 流す前に全部読んで確かめたもの。"""

    def __init__(self):
        self.jobs: list = []
        self.skipped: list = []     # (workflow, 理由)
        self.pythons: set = set()


def _unique_key_loader():
    """同じ鍵が 2 回ある mapping で止まる読み手（#131）。

    PyYAML の既定は、 後の値で黙って上書きする。 同じ job の id を 2 回書くと、 先の
    落ちる job が消えて PASS になる（GitHub はこの workflow を受け付けない）。 鍵は
    書いたとおりの鍵で照らす。 合わせる鍵（`<<`。YAML 1.1 の型）は、 明示の鍵で
    中身を黙って上書きできるので、 知らない書き方として断る（node 全体の alias は読む）。
    """
    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            seen = set()
            for key_node, _ in node.value:
                if key_node.tag == "tag:yaml.org,2002:merge":
                    raise yaml.constructor.ConstructorError(
                        None, None, "合わせる鍵（<<）は使えません", key_node.start_mark)
                key = self.construct_object(key_node, deep=deep)
                try:
                    dup = key in seen
                except TypeError:            # list などの鍵は、 下の組み立てが断る
                    continue
                if dup:
                    shown = key_node.value if isinstance(key_node, yaml.ScalarNode) else key
                    raise yaml.constructor.ConstructorError(
                        None, None, f"同じ鍵が 2 回あります: {shown!r}", key_node.start_mark)
                seen.add(key)
            return super().construct_mapping(node, deep=deep)

    def refuse(loader, node):
        raise yaml.constructor.ConstructorError(
            None, None, f"YAML の型 !!{node.tag.rsplit(':', 1)[-1]} は使えません", node.start_mark)
    # 明示の YAML 1.1 の型は知らない書き方として断る（`on: !!omap [...]` は list に読まれ、
    # その workflow が「対象外」として飛ばされた。 #121）。 鍵の型の推し量り（真偽値・数・日付）は読む
    for tag in ("omap", "pairs", "set", "binary"):
        Loader.add_constructor(f"tag:yaml.org,2002:{tag}", refuse)
    return Loader


def _load_yaml(text: str, where: str) -> dict:
    try:
        d = yaml.load(text, Loader=_unique_key_loader())
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = f"・{mark.line + 1} 行目" if mark is not None else ""
        raise Unsupported(f"{where}: workflow を読めません（{getattr(e, 'problem', None) or 'YAML の誤り'}{line}）") from None
    except (ValueError, TypeError, AttributeError, RecursionError) as e:   # !!int abc・深すぎる入れ子など
        raise Unsupported(f"{where}: workflow を読めません（{type(e).__name__}）") from None
    if not isinstance(d, dict):
        raise Unsupported(f"{where}: workflow を読めません")
    if True in d:                            # YAML 1.1 では on: が true になる
        if "on" in d:                        # on: と "on": は GitHub では同じ鍵
            raise Unsupported(f"{where}: workflow を読めません（同じ鍵が 2 回あります: 'on'）")
        d["on"] = d.pop(True)
    return d


def _check_keys(d: dict, allowed: set, where: str) -> None:
    unknown = set(d) - allowed
    if unknown:
        raise Unsupported(f"{where}: 知らない鍵 {sorted(unknown)}")


def _minutes(v, where: str) -> None:
    if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
        raise Unsupported(f"{where}: timeout-minutes は正の数にしてください")


def _check_steps(steps, where: str, target_slug: str) -> None:
    if not isinstance(steps, list) or not steps:
        raise Unsupported(f"{where}: steps がありません")
    for i, s in enumerate(steps):
        w = f"{where} の段 {i + 1}"
        if not isinstance(s, dict):
            raise Unsupported(f"{w}: 段を読めません")
        _check_keys(s, STEP_KEYS, w)
        if ("run" in s) == ("uses" in s):
            raise Unsupported(f"{w}: run と uses のどちらか 1 つにしてください")
        if s.get("shell") not in (None, "bash", "sh"):
            raise Unsupported(f"{w}: shell {s.get('shell')!r} は流せません")
        _minutes(s.get("timeout-minutes"), w)
        if not isinstance(s.get("continue-on-error", False), bool):
            raise Unsupported(f"{w}: continue-on-error は true / false にしてください")
        uses = s.get("uses")
        if uses is None:
            continue
        action = str(uses).split("@")[0]
        with_ = s.get("with") or {}
        if action == "actions/checkout":
            repo = with_.get("repository")
            if set(with_) - {"path", "repository", "fetch-depth"} or repo not in (None, target_slug, CANONICAL_SLUG):
                raise Unsupported(f"{w}: この checkout は流せません（{dict(with_)}）")
        elif action == "actions/setup-python":
            if set(with_) - {"python-version", "cache"} or not with_.get("python-version"):
                raise Unsupported(f"{w}: この setup-python は流せません（{dict(with_)}）")
        else:
            raise Unsupported(f"{w}: action {uses} は流せません")


def _job_entry(wf: str, name: str, spec: dict, inputs: dict, needs: list, where: str,
               plan: Plan, target_slug: str) -> dict:
    _check_keys(spec, JOB_KEYS, where)
    runs_on = spec.get("runs-on")
    if not (isinstance(runs_on, str) and runs_on.startswith("ubuntu-")):
        raise Unsupported(f"{where}: runs-on {runs_on!r} は流せません（ubuntu だけ）")
    _minutes(spec.get("timeout-minutes"), where)
    _check_steps(spec.get("steps"), where, target_slug)
    # setup-python の版は inputs だけで決まる形にする（再利用 workflow は inputs.python-version）
    for s in spec["steps"]:
        if str(s.get("uses", "")).split("@")[0] == "actions/setup-python":
            v = _subst(str(s["with"]["python-version"]), Expr({"inputs": inputs, "env": {}}))
            if not re.fullmatch(r"\d+\.\d+", v):
                raise Unsupported(f"{where}: python-version {v!r} は 3.10 のような版にしてください")
            plan.pythons.add(v)
    return {"workflow": wf, "name": name, "spec": spec, "inputs": inputs, "needs": needs}


def _inputs(call_spec: dict, with_: dict) -> dict:
    """再利用 workflow の入力。 **式は評価しない**（呼び出し側の式を手元で正しく評価できる
    保証が無い。 読み流すと、 守りの段を開け閉めする入力が黙って変わる）。"""
    declared = call_spec.get("inputs") or {}
    unknown = set(with_) - set(declared)
    if unknown:
        raise Unsupported(f"再利用 workflow に無い入力: {sorted(unknown)}")
    out = {}
    for k, d in declared.items():
        d = d or {}
        if d.get("required") and k not in with_ and "default" not in d:
            raise Unsupported(f"再利用 workflow の入力 {k} が渡されていません")
        v = with_.get(k, d.get("default"))
        if isinstance(v, str) and "${{" in v:
            raise Unsupported(f"再利用 workflow の入力 {k} の式は流せません: {v!r}")
        typ = d.get("type", "string")
        if typ == "boolean":
            if isinstance(v, str) and v.strip().lower() in ("true", "false"):
                v = v.strip().lower() == "true"
            elif v is None:
                v = False
            elif not isinstance(v, bool):
                raise Unsupported(f"再利用 workflow の入力 {k} は true / false にしてください: {v!r}")
        elif typ == "number":
            if isinstance(v, bool) or not isinstance(v, (int, float, type(None))):
                raise Unsupported(f"再利用 workflow の入力 {k} は数にしてください: {v!r}")
        elif typ == "string":
            v = "" if v is None else _to_str(v)
        else:
            raise Unsupported(f"再利用 workflow の入力 {k} の型 {typ!r} は流せません")
        out[k] = v
    return out


def plan_for(target: Path, head: str, canonical: Path, canonical_sha: str, base_branch: str,
             changed: list, target_slug: str) -> Plan:
    plan = Plan()
    listing = _git_paths(target, "ls-tree", "--name-only", head, ".github/workflows/", check=False)
    files = sorted(f for f in listing if f.endswith((".yml", ".yaml")))
    # **名前のまま読むようになったので、 出力を崩す名前は流す前に止める**（#73）。 改行などの
    # 制御文字は「対象外」の行や見出しに混ざり、 記録の行に似た行を作れる。 UTF-8 でない名前
    # （surrogateescape の文字）は、 流した後に記録を書く所で落ちる。 前は黙って読まれなかった
    for f in files:
        if any(ord(c) < 0x20 or ord(c) == 0x7F or 0xDC80 <= ord(c) <= 0xDCFF for c in f):
            raise Unsupported(f"workflow のファイルの名前に、 制御文字か UTF-8 でない文字があります: {ascii(f)}")
    for f in files:
        wf = Path(f).name
        d = _load_yaml(_git(target, "show", f"{head}:{f}"), wf)
        cfg = _pr_filter(d.get("on"))
        if cfg is None:
            plan.skipped.append((wf, "pull_request で動かない"))
            continue
        ok, why = _selected(cfg, base_branch, changed)
        if not ok:
            plan.skipped.append((wf, why))
            continue
        _check_keys(d, WORKFLOW_KEYS, wf)
        for jn, spec in (d.get("jobs") or {}).items():
            if not isinstance(jn, str):
                raise Unsupported(f"{wf} の job の id {jn!r} を、YAML が文字以外（真偽値・数など）に読みました。"
                                  "引用符で囲んでください")
            if not JOB_ID.fullmatch(jn):
                raise Unsupported(f"{wf} の job の id {jn!r} は、GitHub の形（英字か _ で始まり、英数字・_・- だけ）ではありません")
            if not isinstance(spec, dict):
                raise Unsupported(f"{wf} の job {jn} を読めません")
            needs = spec.get("needs") or []
            needs = [needs] if isinstance(needs, str) else list(needs)
            if "uses" in spec:
                m = REUSABLE.match(str(spec["uses"]))
                if not m:
                    raise Unsupported(f"{wf} の job {jn}: 再利用 workflow {spec.get('uses')} は流せません")
                _check_keys(spec, {"uses", "with", "needs", "if", "permissions", "name"}, f"{wf} の job {jn}")
                rw = _load_yaml(_git(canonical, "show", f"{canonical_sha}:{m.group(1)}"), m.group(1))
                _check_keys(rw, WORKFLOW_KEYS, m.group(1))
                on = rw.get("on")
                if not (isinstance(on, dict) and "workflow_call" in on):
                    raise Unsupported(f"{m.group(1)} は workflow_call で動きません")
                inputs = _inputs(on["workflow_call"] or {}, spec.get("with") or {})
                for ij, ispec in (rw.get("jobs") or {}).items():
                    if not isinstance(ij, str):          # 呼ぶ側の job と同じ文にする（#121）
                        raise Unsupported(f"{m.group(1)} の job の id {ij!r} を、YAML が文字以外（真偽値・数など）に"
                                          "読みました。引用符で囲んでください")
                    if not JOB_ID.fullmatch(ij):
                        raise Unsupported(f"{m.group(1)} の job の id {ij!r} は、GitHub の形（英字か _ で始まり、"
                                          "英数字・_・- だけ）ではありません")
                    if not isinstance(ispec, dict):
                        raise Unsupported(f"{m.group(1)} の job {ij} を読めません")
                    ineeds = ispec.get("needs") or []
                    ineeds = [ineeds] if isinstance(ineeds, str) else list(ineeds)
                    e = _job_entry(wf, f"{jn}/{ij}", ispec, inputs,
                                   needs + [f"{jn}/{x}" for x in ineeds],
                                   f"{wf} の job {jn}（{Path(m.group(1)).name} の {ij}）", plan, target_slug)
                    e["caller_if"] = spec.get("if")
                    e["called"] = True
                    e["caller"] = jn
                    e["needs_names"] = [(x, f"{jn}/{x}") for x in ineeds]   # 再利用 workflow の中の needs の文脈は、 中の job だけ
                    # 呼ぶ側の条件は、 呼ぶ側の needs で 1 度だけ評価する。 中の job は、 中の needs だけで決める（#360）
                    e["caller_needs_names"] = [(n, n) for n in needs]
                    e["workflow_env"] = rw.get("env") or {}
                    # 約束の配布物を照らして渡すのは、 正本の再利用 workflow の中の製品の job だけ（#648）
                    e["contract"] = m.group(1) == CONTRACT_WORKFLOW and ij == CONTRACT_JOB
                    plan.jobs.append(e)
            else:
                e = _job_entry(wf, jn, spec, {}, needs, f"{wf} の job {jn}", plan, target_slug)
                e["caller_if"] = None
                e["needs_names"] = [(n, n) for n in needs]
                e["workflow_env"] = d.get("env") or {}
                plan.jobs.append(e)
    # needs を名前で解く（再利用 workflow を呼ぶ job を needs に書いたら、 その中の job 全部）
    names = {(j["workflow"], j["name"]) for j in plan.jobs}
    def hits_of(j, n):
        hits = [x for (w, x) in names if w == j["workflow"] and (x == n or x.startswith(n + "/"))]
        if not hits:
            raise Unsupported(f"{j['workflow']} の job {j['name']}: needs の {n} がありません")
        return sorted(hits)

    for j in plan.jobs:
        j["needs_ctx"] = {c: hits_of(j, r) for c, r in j.get("needs_names", [])}
        j["caller_needs_ctx"] = {c: hits_of(j, r) for c, r in j.get("caller_needs_names", [])}
        j["needs"] = [x for n in j["needs"] for x in hits_of(j, n)]
    return plan


def _group_result(hits: list, outcome: dict, workflow: str) -> str:
    """needs に書いた 1 つの名前の結果（#357・#360）。 ふつうの job はその結果。 再利用 workflow を呼ぶ job（中の job の
    組）は、 どれかが落ちれば failure、 どれかが通れば success、 全部が流れなければ skipped（中の job の一部だけが
    自分の条件で流れなかった形も success。 GitHub Actions の試し〔MirumeAI/.github#374〕で確かめた値）。"""
    got = [outcome[(workflow, h)] for h in hits]
    if "failure" in got:
        return "failure"
    return "success" if "success" in got else "skipped"


def _needs_ctx(j: dict, outcome=None, key: str = "needs_ctx") -> dict:
    """式の `needs.<job>.result` の文脈（#357）。 needs に書いた job だけを入れ、 ほかの名前は知らない値として止める。

    結果は `_group_result`。 流す前の確かめ（outcome が無い）では、 式が読めるかだけを見るので success にする。
    key が caller_needs_ctx なら、 呼ぶ側の needs の文脈（#360）。"""
    out = {}
    for c, hits in j.get(key, {}).items():
        out[c] = {"result": "success" if outcome is None else _group_result(hits, outcome, j["workflow"])}
    return {"needs": out}


def _status_of(ctx: dict) -> str:
    """needs の文脈から、 暗黙の success() と status の関数が見る状態（#360）。"""
    got = [v["result"] for v in ctx["needs"].values()]
    return "failure" if "failure" in got else ("skipped" if "skipped" in got else "success")


def _precheck(jobs: list, probe: dict) -> None:
    """式と道を、 流す前に全部読めるか確かめる（途中で止まると、 一部だけ流したことになる）。"""
    base = probe
    for j in jobs:
        where = f"{j['workflow']} の job {j['name']}"
        probe = {**base, **_needs_ctx(j)}
        ex = Expr({**probe, "inputs": j["inputs"], "env": {}})
        raw = j["spec"].get("if")
        if raw is not None and not isinstance(raw, bool):
            _cond(raw, ex)
        raw = j.get("caller_if")                # 呼ぶ側の条件は、 呼ぶ側の needs の文脈で読む（#360）
        if raw is not None and not isinstance(raw, bool):
            _cond(raw, Expr({**base, **_needs_ctx(j, key="caller_needs_ctx"), "inputs": {}, "env": {}}))
        defined = {}
        for src in (j["workflow_env"], j["spec"].get("env") or {}):
            for k, v in src.items():
                defined[k] = _subst(str(v), Expr({**probe, "inputs": j["inputs"], "env": defined}))
        for i, s in enumerate(j["spec"]["steps"], 1):
            sex = Expr({**probe, "inputs": j["inputs"], "env": defined})
            senv = {k: _subst(str(v), sex) for k, v in (s.get("env") or {}).items()}
            sex = Expr({**probe, "inputs": j["inputs"], "env": {**defined, **senv}})
            if s.get("if") is not None and not isinstance(s.get("if"), bool):
                _cond(s["if"], sex)
            for v in (s.get("run"), *((s.get("with") or {}).values())):
                if isinstance(v, str):
                    _subst(v, sex)
            for key, v in (("working-directory", s.get("working-directory")),
                           ("path", (s.get("with") or {}).get("path"))):
                if isinstance(v, str):
                    _plain_rel(_subst(v, sex), f"{where} の段 {i} の {key}")


# ------------------------------------------------------------------ 流す
_RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
_SKIP = re.compile(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", re.M)
#: guard の回帰テスト（scripts/ci/test_guard_main.sh）の数え方
_GUARD = re.compile(r"^合格 (\d+) / 不合格 (\d+)$", re.M)


def _counts(log: str) -> tuple:
    ran = sum(map(int, _RAN.findall(log))) + sum(int(a) + int(b) for a, b in _GUARD.findall(log))
    return ran, sum(map(int, _SKIP.findall(log)))


def _base_env(real_cache: Path) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k in _PASS_ENV or k.startswith("LC_") or (k in _PROXY_ENV and "@" not in v)}
    env.setdefault("PIP_CACHE_DIR", str(real_cache / "pip"))
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(real_cache / "ms-playwright"))
    if not env.get("LANG", "").lower().endswith(("utf-8", "utf8")):
        env["LANG"] = "C.UTF-8"
    env.update({"GIT_TERMINAL_PROMPT": "0", "CI": "true", "GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux"})
    return env


def _apply_github_files(env: dict, defined: dict, files: dict) -> None:
    """段が GITHUB_ENV・GITHUB_PATH に書いたものを、 次の段へ渡す（GitHub と同じく、
    GITHUB_ENV は env の文脈にも入り、 GITHUB_PATH は書いた順に PATH の先頭へ足す）。"""
    lines, i = files["GITHUB_ENV"].read_text(encoding="utf-8").splitlines(), 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)<<(.+)$", lines[i])
        if m:
            if m.group(2) not in lines[i + 1:]:
                raise RuntimeError("GITHUB_ENV の区切りが閉じていません")
            end = lines.index(m.group(2), i + 1)
            env[m.group(1)] = defined[m.group(1)] = "\n".join(lines[i + 1:end])
            i = end + 1
            continue
        if "=" in lines[i]:
            k, v = lines[i].split("=", 1)
            env[k] = defined[k] = v
        i += 1
    for p in files["GITHUB_PATH"].read_text(encoding="utf-8").splitlines():
        if p.strip():
            env["PATH"] = p.strip() + os.pathsep + env["PATH"]
    files["GITHUB_ENV"].write_text("")
    files["GITHUB_PATH"].write_text("")


#: 流している段の process の組（job を同時に流すので、 止めるときに全部を止める。 #149）
_LOCK = threading.Lock()
_GROUPS: set[int] = set()
_STOP = threading.Event()


def _start(cmd: list, **kw):
    """段の process を始める。 止めた後なら始めない（None）。 錠の中で確かめるので、 止めるのと始めるのが
    重なっても、 止めた後に始めた段が残らない。"""
    with _LOCK:
        if _STOP.is_set():
            return None
        proc = subprocess.Popen(cmd, start_new_session=True, **kw)
        _GROUPS.add(proc.pid)
    return proc


def _stop_all() -> None:
    """これから段を始めないようにし、 流している段の process の組をすべて止める。"""
    with _LOCK:
        _STOP.set()
        groups = list(_GROUPS)
    for g in groups:
        _kill_group(g)


def _cpus() -> int:
    """使える CPU の数（`sched_getaffinity` は Linux だけ）。"""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def _available_memory(meminfo: Path = Path("/proc/meminfo")) -> int | None:
    """空きメモリのバイト数（`/proc/meminfo` の MemAvailable）。 読めない環境（Linux でないなど）では None。"""
    try:
        with open(meminfo, encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    value, unit = line.split()[1:3]
                    if unit != "kB":
                        return None
                    return int(value) * 1024
    except (OSError, ValueError):
        return None
    return None


def _default_jobs(n_jobs: int) -> tuple:
    """`--jobs` を渡さないときの、 同時に流す job の数と根拠の文（#219）。

    使える CPU の数 − SPARE_CPUS と、 空きメモリ ÷ JOB_MEMORY の小さい方。 1 以上で、 plan の job の数まで。
    変異の確かめの job はそれぞれほぼ 1 コアで動くので、 CPU の数に近いほど速いと見込む（時間は測っていない）。
    メモリが読めなければ CPU だけで決める。 共有の機械なので、 CPU は SPARE_CPUS をほかの処理に残す。
    """
    cpus = _cpus()
    by_cpu = cpus - SPARE_CPUS
    why = f"使える CPU {cpus} − {SPARE_CPUS} = {by_cpu}"
    n = by_cpu
    mem = _available_memory()
    if mem is None:
        why += "・空きメモリは読めない"
    else:
        by_mem = mem // JOB_MEMORY
        why += f"・空きメモリ {mem / 1024 ** 3:.1f} GiB ÷ {JOB_MEMORY / 1024 ** 3:g} GiB = {by_mem} の小さい方"
        n = min(n, by_mem)
    return max(1, min(n, n_jobs)), why


def _lock_base() -> Path:
    """同じ利用者の検査の錠の置き場の親（#219）。 利用者の cache の置き場の下の `mirumeai/`。"""
    d = os.environ.get(LOCK_ENV)
    if d:
        return Path(d)
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mirumeai"


def _uid() -> int:
    """この利用者の番号（錠の持ち主の見分け。 #726。 試験は、 別の利用者に見せるときに差し替える）。"""
    return os.geteuid()


def _shared_root() -> "str | None":
    """機械の全部の利用者が分け合う置き場（環境変数 SHARED_ENV。 #726）。 渡していない・空なら None（利用者ごと）。"""
    return os.environ.get(SHARED_ENV) or None


def _shared_dir_problem(st: os.stat_result) -> "str | None":
    """分け合う置き場の dir そのものの stat（lstat・開いた fd の fstat）が使えない理由。 使えるなら None（#726）。

    dir で（symlink でない）、 持ち主が root かこの利用者で、 others が書けず、 群が書けて setgid（中に作る物の群を置き場の
    群に揃える）で、 この利用者がその群に入っている物だけを使う。 sticky（例 3775）は有っても無くてもよい（錠は、 道具が
    sticky で作る下の dir に置く）。"""
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        return "が dir ではありません（リンクの先は使いません）"
    if st.st_uid not in (0, _uid()):
        return "の持ち主が、 root でもこの利用者でもありません"
    mode = stat.S_IMODE(st.st_mode)
    if mode & stat.S_IWOTH:
        return "に others が書けます"
    if mode & 0o030 != 0o030 or not mode & stat.S_ISGID:
        return "が、 群が書けて setgid の dir（例 2775）ではありません"
    if st.st_gid != os.getegid() and st.st_gid not in os.getgroups():
        return "の群に、 この利用者が入っていません"
    return None


def _shared_root_problem(raw: str) -> "str | None":
    """分け合う置き場（SHARED_ENV の値 raw）が使えない理由。 使えるなら None（#726）。 権限は変えず、 道は出さない。

    絶対の道で、 道にリンクが無く（リンクをたどった道を渡す）、 `_shared_dir_problem` を通る物だけを使う。 上の dir は、
    どれも持ち主が root かこの利用者で、 others が書けない（sticky なら書けてもよい）物だけ（ほかの人が置き場の名前を
    替えられない）。 上の dir に群が書けるときは使う（置き場そのものも群が書ける。 群の利用者は同じ扱い）。"""
    if not os.path.isabs(raw):
        return "が絶対の道ではありません"
    path = os.path.normpath(raw)
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "がありません（人が作る置き場です）"
    except OSError as e:
        return f"を確かめられません（{_show(e.strerror or e)}）"
    if os.path.realpath(path) != path:
        return "の道にリンクがあります（リンクをたどった道を渡してください）"
    why = _shared_dir_problem(st)
    if why:
        return why
    for up in Path(path).parents:
        try:
            ust = os.lstat(up)
        except OSError as e:
            return f"の上の dir を確かめられません（{_show(e.strerror or e)}）"
        umode = stat.S_IMODE(ust.st_mode)
        if ust.st_uid not in (0, _uid()):
            return "の上の dir の持ち主が、 root でもこの利用者でもありません（ほかの人が置き場の名前を替えられます）"
        if umode & stat.S_IWOTH and not umode & stat.S_ISVTX:
            return "の上の dir に others が書けます（sticky でないので、 ほかの人が置き場の名前を替えられます）"
    return None


def _lock_place_words(repo: bool = True) -> str:
    """錠を取れないときに出す、 錠の置き場の言い方（道は出さない。 #726）。 repo なら同じ Repository のロックの置き場も入れる。"""
    own = f"利用者の cache の下の mirumeai/{SLOT_DIR}/"
    if _shared_root() is None:
        return own
    return f"{SHARED_ENV} の下の {SLOT_DIR}/" + (f" と、 {own}" if repo else "")


def _share_label() -> str:
    """枠を取ったときの行の頭（#726）。 利用者ごとの置き場なら今までどおり。"""
    return "同じ利用者の検査で分け合う枠" if _shared_root() is None else "この機械の全部の利用者の検査で分け合う枠"


def _others_kind() -> str:
    """順番と枠を待つ間の知らせの、 何を待つかの言い方（#726）。 利用者ごとの置き場なら今までどおり。"""
    return "同じ利用者の別の検査" if _shared_root() is None else "この機械の別の検査"


def _users_note(state: dict) -> str:
    """枠の行に添える、 ほかの利用者の検査が使っている枠の数（数だけ。 #726）。 利用者ごとの置き場なら添えない。"""
    if _shared_root() is None:
        return ""
    return f"〔うち{OTHER_USERS} {state.get('other_users', 0)}〕"


_HEX40 = re.compile(r"[0-9a-f]{40}")


def _holder_repo(repo: str, own: str) -> str:
    """ロックを持つ検査の Repository を、 今の検査の画面と記録に出す形（#219）。

    **別の顧客の顧客 Repository の名前を出さない**（同じ利用者が別の顧客の検査を流すと、 ある顧客の検査の記録に
    載る）。 名前を出すのは、 今の検査と同じ Repository か、 GitHub の Repository で `customer-` で始まらないとき
    だけ。 GitHub の外の clone（`local/<フォルダの名前>`）は、 フォルダの名前に何が入るか分からないので出さない。
    どれも head・始めた時刻・process で見分けられる。"""
    if repo == own:
        return _show(repo[:100])
    if repo.startswith("local/"):
        return "手元の clone"
    if repo.rsplit("/", 1)[-1].lower().startswith("customer-"):
        return "顧客 Repository"
    return _show(repo[:100])


def _holder(fd: int, own: str) -> str:
    """ロックを持つ検査の記録（Repository・head・始めた時刻・process）を、 出す形にする。
    **記録は同じ利用者のほかの process が書いたもの**なので、 形を確かめ、 行を崩しうる字を escape し、 長さを切る。
    道（clone・作業の場所・ロックの置き場）は書かせず、 出さない。 Repository の名前は `_holder_repo` の形で出す。"""
    try:
        raw = os.pread(fd, 4096, 0)
        d = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return "ロックを持つ検査の記録を読めません"
    if not isinstance(d, dict):
        return "ロックを持つ検査の記録を読めません"
    repo = d.get("repository")
    head = d.get("head")
    started = d.get("started")
    pid = d.get("pid")
    if "uid" in d:
        # 分け合う置き場の記録（`_shared_record`。 #726）。 **ほかの利用者の物は、 名前・道・中身・process の番号を出さない**
        # （記録は群のほかの利用者も書き換えられる。 process の番号は、 その利用者のコンテナの中の番号で、 ここでは意味が無い）
        if not _is_mine(d):
            return OTHER_USERS
        parts = ["この利用者の別の検査か手元の試験"]
    else:
        parts = [_holder_repo(repo, own) if isinstance(repo, str) and repo else "Repository は不明"]
        parts.append(f"head {head[:12]}" if isinstance(head, str) and _HEX40.fullmatch(head) else "head は不明")
    parts.append(f"{started} に始めた" if isinstance(started, str)
                 and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", started) else "始めた時刻は不明")
    if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
        parts.append(f"process {pid}")
    return "・".join(parts)


def _open_lock(state: dict, path: Path) -> int:
    """ロックのファイルを開き、 fd を `state["locks"]` に置く（main の終わりで閉じる。 待つ途中で止められても漏らさない）。
    **取ったら中身を書き換えるので、 symlink は辿らず、 この利用者だけの普通のファイル（ほかの名前とつながって
    いない）でなければ使わない**（置いた symlink・hard link の先のファイルを切り詰めない）。"""
    flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW
    # 錠は、 照らした dir の fd から開く（照らした後に名前の先を差し替えられても、 照らした dir を使う。 #365。 #358 の
    # Reviewer B）。 **錠の置き場の外の道は開かない**（照らしの弱い開き方を残さない。 #371 の Reviewer B）
    if _shared_root() is not None and path.parent == _pool_dir_path():
        fd = _open_shared_lock(state, path.name)        # 分け合う置き場の錠（#726）
        state.setdefault("locks", []).append({"fd": fd, "held": False, "path": path, "shared": True})
        return fd
    if path.parent != _slot_dir_path():
        raise OSError(f"錠は mirumeai/{SLOT_DIR} の下にだけ置きます")
    fd = os.open(path.name, flags, 0o600, dir_fd=_slot_dir_fd(state))
    state.setdefault("locks", []).append({"fd": fd, "held": False, "path": path})
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
        raise OSError("ロックのファイルが、 この利用者だけの普通のファイルではありません")
    if stat.S_IMODE(st.st_mode) != 0o600:
        os.fchmod(fd, 0o600)
    return fd


def _shared_record(info: dict) -> dict:
    """分け合う置き場の錠に書く持ち主の記録（#726）。 **群のほかの利用者も読めるので、 Repository・head・道を書かない。**
    利用者の番号（持ち主の見分け）・process の番号・始めた時刻だけ（process の番号と時刻は、 同じ利用者にだけ出す）。"""
    return {"uid": _uid(), "pid": info.get("pid"), "started": info.get("started")}


def _is_mine(record: dict) -> bool:
    """分け合う置き場の記録が、 この利用者の物か（#726。 記録の利用者の番号で見る。 読めない形はほかの利用者の物）。"""
    uid = record.get("uid")
    return isinstance(uid, int) and not isinstance(uid, bool) and uid == _uid()


def _hold(state: dict, fd: int, info: dict) -> None:
    """取ったロックに持ち主の記録を書く（分け合う置き場の錠には `_shared_record` の形で。 #726）。"""
    shared = False
    for e in state.get("locks", []):
        if e["fd"] == fd:
            e["held"] = True
            shared = e.get("shared", False)
    record = _shared_record(info) if shared else info
    os.ftruncate(fd, 0)
    os.pwrite(fd, json.dumps(record, ensure_ascii=False).encode("utf-8", "backslashreplace"), 0)


def _try(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def _drop(state: dict, fd: int) -> None:
    """1 つのロックを外す（持っていたときだけ、 持ち主の記録を消す）。"""
    for e in list(state.get("locks", [])):
        if e["fd"] == fd:
            state["locks"].remove(e)
            try:
                if e["held"]:
                    os.ftruncate(fd, 0)
            except OSError:
                pass
            finally:
                os.close(fd)


def _slot_dir_path() -> Path:
    return _lock_base() / SLOT_DIR


def _private_dir_problem(st: os.stat_result) -> bool:
    return not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or bool(stat.S_IMODE(st.st_mode) & 0o077)


def _slot_dir() -> Path:
    """新しい形の錠の dir（#358）。 無ければ 0700 で作り、 この利用者の・symlink でない・グループと others の権限の
    無い dir でなければ OSError（権限は変えない）。"""
    d = _slot_dir_path()
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(d, 0o700)
    except FileExistsError:
        pass
    if _private_dir_problem(os.lstat(d)):
        raise OSError(f"錠の置き場 mirumeai/{SLOT_DIR} が、 この利用者だけの dir ではありません（権限は変えません）")
    return d


def _slot_dir_fd(state: dict) -> int:
    """新しい形の錠の dir を 1 度だけ開き（symlink は辿らない）、 開いた物を照らして fd を `state["dir_fd"]` に置く
    （#365）。 錠のファイルはこの fd から開くので、 照らした後に名前の先を差し替えられても、 照らした dir を使う。"""
    fd = state.get("dir_fd")
    if fd is None:
        fd = os.open(_slot_dir(), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        if _private_dir_problem(os.fstat(fd)):
            os.close(fd)
            raise OSError(f"錠の置き場 mirumeai/{SLOT_DIR} が、 この利用者だけの dir ではありません（権限は変えません）")
        state["dir_fd"] = fd
    return fd


def _pool_dir_path() -> Path:
    """順番のロック・番号札・枠の錠の dir（#726）。 分け合う置き場（SHARED_ENV）があれば、 その下の `rv-locks/`。 無ければ
    利用者ごとの錠の dir（`_slot_dir_path`。 今までどおり）。"""
    raw = _shared_root()
    return Path(os.path.normpath(raw)) / SLOT_DIR if raw is not None else _slot_dir_path()


def _pool_dir() -> Path:
    """`_pool_dir_path` の dir。 利用者ごとの置き場なら、 今までどおり作って照らす（`_slot_dir`）。 分け合う置き場の dir は、
    錠を開くときに `_pool_dir_fd` が作って照らす（#726）。"""
    return _slot_dir() if _shared_root() is None else _pool_dir_path()


def _pool_problem(st: os.stat_result, gid: int) -> "tuple[str, bool] | None":
    """分け合う置き場の下の錠の dir の fstat が使えない理由と、 見直しを待つか（ほかの検査が作った直後で、 権限を決める前の
    見込み）。 使えるなら None（#726）。 dir で、 群が置き場の群で、 setgid で群が読み書きでき、 others が書けない物だけを
    使う（sticky は道具が作るときに付ける。 既にある物に無くても使う）。"""
    if not stat.S_ISDIR(st.st_mode):
        return "が dir ではありません（リンクの先は使いません）", False
    mode = stat.S_IMODE(st.st_mode)
    if st.st_gid != gid:
        return "の群が、 置き場の群と違います", False
    if mode & stat.S_IWOTH:
        return "に others が書けます", False
    if mode & 0o2070 != 0o2070:
        return "が、 群が読み書きできる setgid の dir ではありません", True
    return None


def _pool_dir_fd(state: dict) -> int:
    """順番・番号札・枠の錠の dir を開いた fd（#726）。 分け合う置き場が無ければ、 利用者ごとの錠の dir（`_slot_dir_fd`）。

    分け合う置き場があれば、 置き場を照らし（`_shared_root_problem`。 使えなければ利用者ごとに戻さずに OSError）、
    symlink を辿らずに開いた置き場の fd の下の `rv-locks/` を 1 度だけ開いて（無ければ作り、 作った物だけ SHARED_POOL_MODE
    にする。 既にある物の権限は変えない）、 開いた物を照らして `state["pool_fd"]` に置く（群を `state["pool_gid"]` に）。
    ほかの検査が作った直後で権限を決める前の dir は、 SHARED_SETTLE 秒まで見直す。"""
    raw = _shared_root()
    if raw is None:
        return _slot_dir_fd(state)
    fd = state.get("pool_fd")
    if fd is not None:
        return fd
    why = _shared_root_problem(raw)
    if why:
        raise OSError(f"{SHARED_ENV} の置き場{why}（権限は変えません）")
    rfd = os.open(os.path.normpath(raw), _DIR_FLAGS)
    try:
        rst = os.fstat(rfd)
        why = _shared_dir_problem(rst)              # 照らした後に名前の先を差し替えられても、 開いた物を照らす
        if why:
            raise OSError(f"{SHARED_ENV} の置き場{why}（権限は変えません）")
        made = False
        try:
            os.mkdir(SLOT_DIR, 0o770, dir_fd=rfd)   # 群は置き場の setgid で揃う
            made = True
        except FileExistsError:
            pass
        end = time.monotonic() + SHARED_SETTLE
        while True:
            try:
                fd = os.open(SLOT_DIR, _DIR_FLAGS, dir_fd=rfd)
            except OSError as e:                    # symlink（ELOOP）・dir でない物など
                raise OSError(f"{SHARED_ENV} の下の {SLOT_DIR}/ を開けません（リンクの先は使いません。"
                              f" {_show(e.strerror or e)}）") from None
            st = os.fstat(fd)
            if made and st.st_uid == _uid() and stat.S_IMODE(st.st_mode) != SHARED_POOL_MODE:
                os.fchmod(fd, SHARED_POOL_MODE)     # umask によらない（作った物だけ）
                st = os.fstat(fd)
            bad = _pool_problem(st, rst.st_gid)
            if bad is None:
                state["pool_fd"], state["pool_gid"] = fd, st.st_gid
                return fd
            os.close(fd)
            if not bad[1] or time.monotonic() >= end:
                raise OSError(f"{SHARED_ENV} の下の {SLOT_DIR}/ {bad[0]}（権限は変えません）")
            time.sleep(0.05)
    finally:
        os.close(rfd)


def _open_shared_lock(state: dict, name: str) -> int:
    """分け合う置き場の錠のファイル name を、 照らした錠の dir の fd から開く（#726）。

    symlink は辿らず、 普通のファイルで、 ほかの名前とつながっておらず（hard link でない）、 群が錠の dir の群の物だけを
    使う（置いた symlink・hard link の先のファイルを切り詰めない）。 この利用者の物は SHARED_FILE_MODE にし、 **ほかの利用者の
    物の権限は変えない**（群が読み書きできて others が書けない物だけを使う）。 既にある物は O_CREAT を付けずに開き、 無ければ
    O_EXCL で作る（sticky の dir で、 ほかの利用者のファイルを O_CREAT で開くと、 Linux の protected_regular が断る）。
    ほかの利用者が作った直後で権限を決める前の物は、 SHARED_SETTLE 秒まで見直す。"""
    dfd = _pool_dir_fd(state)
    gid = state["pool_gid"]
    flags = os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW
    end = time.monotonic() + SHARED_SETTLE
    while True:
        why, fd = "を開けません（同じ時にほかの検査が作り直した見込み）", None
        try:
            try:
                fd = os.open(name, flags, dir_fd=dfd)
            except FileNotFoundError:
                fd = os.open(name, flags | os.O_CREAT | os.O_EXCL, SHARED_FILE_MODE, dir_fd=dfd)
        except FileExistsError:
            pass                                        # 同じ時にほかの検査が作った（次の回で開く）
        except PermissionError:
            why = "を、 群で読み書きできません"
        if fd is not None:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_gid != gid:
                os.close(fd)
                raise OSError(f"{SHARED_ENV} の下の錠のファイルが、 錠の dir の群の普通のファイル（ほかの名前とつながって"
                              "いない物）ではありません")
            mode = stat.S_IMODE(st.st_mode)
            if st.st_uid == _uid():
                if mode != SHARED_FILE_MODE:
                    os.fchmod(fd, SHARED_FILE_MODE)
                return fd
            if mode & 0o062 == 0o060:
                return fd
            os.close(fd)
            why = "の権限が、 群で読み書きできて others が書けない形ではありません"
        if time.monotonic() >= end:
            raise OSError(f"{SHARED_ENV} の下のほかの利用者の錠のファイル{why}（権限は変えません。 持ち主か人が"
                          f" {SHARED_FILE_MODE:o} にしてください）")
        time.sleep(0.05)


def _repo_lock_path(slug: str) -> Path:
    """同じ Repository の検査を重ねないロック（#358）。 名前は Repository の名前の hash（名前を置き場に出さない）。
    **分け合う置き場があっても、 利用者ごとの置き場に置く**（#726。 群のほかの利用者に、 名前の hash から流した Repository を
    照らさせない。 別の利用者の検査は別のコンテナの process の組で、 印で数える process は重ならない）。"""
    return _slot_dir() / f"{REPO_PREFIX}{hashlib.sha256(slug.encode('utf-8')).hexdigest()[:16]}.lock"


def _slot_total() -> int:
    """同じ利用者の検査が分け合う枠の数（#358）。 使える CPU の数 − SPARE_CPUS（`--jobs` の既定の CPU の上限と同じ）。"""
    raw = os.environ.get(SLOTS_ENV)
    if raw is not None:
        if not re.fullmatch(r"[0-9]+", raw) or int(raw) < 1:
            raise OSError(f"{SLOTS_ENV} は 1 以上の数にしてください")
        return int(raw)
    return max(1, _cpus() - SPARE_CPUS)


def _wait_report() -> int:
    """ロックを待つ間に、 まだ待っていることを出す間隔（秒。 #413）。 環境変数 WAIT_REPORT_ENV で変えられる（試験用）。"""
    raw = os.environ.get(WAIT_REPORT_ENV)
    if raw is not None:
        if not re.fullmatch(r"[0-9]+", raw) or int(raw) < 1:
            raise OSError(f"{WAIT_REPORT_ENV} は 1 以上の数にしてください")
        return int(raw)
    return WAIT_REPORT


def _wait_start(state: dict, kind: str) -> dict:
    """1 つの待ち（同じ Repository・順番・枠）の様子を作る（#413）。 kind は何を待つか（知らせの文の頭）。"""
    now = time.monotonic()
    return {"kind": kind, "t0": now, "shown": None, "next": now + state.get("wait_report", WAIT_REPORT)}


def _waiting(state: dict, w: dict, who: str, wait: bool) -> bool:
    """ロックを取れなかったときの 1 回（#219・#358・#365・#413）。 待つなら知らせを出して LOCK_POLL 秒置き、 True。
    止めるなら止める文を出して False（何も流さない）。

    持ち主（who）が変わったら、 何を待っているかを出す。 それとは別に、 `state["wait_report"]` 秒ごとに、 まだ待って
    いること（持ち主・この待ちで待った時間）を出す（同じ持ち主を長く待つ間も、 待っていることが分かる）。 どちらも
    flush する（出力をファイルに向けたときも、 待つ間に読める）。 `wait` が偽（`--no-wait`）なら待たずに止める。
    `state["wait_limit"]`（`--wait-limit`）があれば、 3 つの待ちで待った時間の合計（`state["waited"]` とこの待ち）が
    それを超えたら止める。 **`--no-wait` が先**（待たないので、 上限は使わない）。"""
    now = time.monotonic()
    if not wait:
        print(f"流せません: {w['kind']}が流れています（{who}）。 --no-wait なので待たずに止めます", file=sys.stderr)
        return False
    limit = state.get("wait_limit")
    total = state.get("waited", 0.0) + now - w["t0"]
    if limit is not None and total > limit:
        print(f"流せません: {w['kind']}が流れています（{who}）。 待ちの上限（--wait-limit {limit} 秒）を超えたので止めます"
              f"（待った時間の合計 {total:.0f} 秒）", file=sys.stderr)
        return False
    if who != w["shown"]:
        print(f"{w['kind']}が流れているので、 終わるまで待ちます（{who}）。 待たずに止めるには --no-wait", flush=True)
        w["shown"] = who
    if now >= w["next"]:
        print(f"{w['kind']}の終わりを、 まだ待っています（{who}・待った時間 {now - w['t0']:.0f} 秒）", flush=True)
        w["next"] = now + state.get("wait_report", WAIT_REPORT)
    time.sleep(LOCK_POLL)
    return True


def _wait_end(state: dict, w: dict) -> None:
    """ロックを取れたら、 この待ちで待った時間を合計に足し、 待っていたなら待ち終えたことを出す（#413）。"""
    took = time.monotonic() - w["t0"]
    state["waited"] = state.get("waited", 0.0) + took
    if w["shown"] is not None:
        print(f"待ち終えました（{took:.0f} 秒）", flush=True)


def _slot_path(i: int) -> Path:
    return _pool_dir() / f"{SLOT_PREFIX}{i}.lock"


def _held_slots(state: dict) -> list:
    return [e for e in state.get("locks", []) if e["path"].name.startswith(SLOT_PREFIX)]


def _grab_free_slots(state: dict, info: dict, want: int) -> tuple:
    """空いている枠を、 持っている枠と合わせて want まで取る。 (持っている枠の数, ほかの検査が使っている枠の数)。
    分け合う置き場では、 そのうちほかの利用者の検査が使っている枠の数を `state["other_users"]` に置く（記録の利用者の番号で
    数える。 数だけを出す。 #726）。"""
    total = _slot_total()
    held = {e["path"].name for e in _held_slots(state)}
    others = users = 0
    for i in range(total):
        path = _slot_path(i)
        if path.name in held:
            continue
        fd = _open_lock(state, path)
        if len(held) < want and _try(fd):
            _hold(state, fd, info)
            held.add(path.name)
            continue
        if _try(fd):
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            others += 1
            users += _held_by_other_user(fd)
        _drop(state, fd)
    state["other_users"] = users
    return len(held), others


def _held_by_other_user(fd: int) -> bool:
    """持たれている錠の記録が、 分け合う置き場のほかの利用者の物か（#726。 記録を書く前の空の物・利用者ごとの置き場の記録は
    数えない）。 中身は数えるだけで、 出さない。"""
    try:
        d = json.loads(os.pread(fd, 4096, 0).decode("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and "uid" in d and not _is_mine(d)


def _others_using(state: dict) -> "int | None":
    """ほかの検査が今使っている枠の数（#365）。 持っていない枠を 1 つずつ試して数える（取れた枠はすぐ外す）。
    **順番のロックを取れたときだけ数える**（枠を取る検査は順番のロックを持って取るので、 試す一瞬に、 その検査が
    空いた枠を使用中と読まない。 2 つの検査が互いを数え過ぎない）。 取れなければ None（前の値のまま）。"""
    qfd = _open_lock(state, _queue_path())
    try:
        if not _try(qfd):
            return None
        held = {e["path"].name for e in _held_slots(state)}
        others = 0
        for i in range(_slot_total()):
            path = _slot_path(i)
            if path.name in held:
                continue
            fd = _open_lock(state, path)
            if _try(fd):
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                others += 1
            _drop(state, fd)
        return others
    finally:
        _drop(state, qfd)               # 記録は書いていないので、 消さない


def _take_slots(state: dict, info: dict, need: int, wait: bool, exact: bool = False) -> tuple | None:
    """同時に流す job の枠を、 1 つ以上・空いている分だけ（need まで）取る（#358）。 取れたら (取った数, 枠の数,
    ほかの検査が使っている数)、 `wait` が偽で 1 つも空いていなければ None。 **順番のロックを持って呼ぶ**（待つ間に
    後から来た検査が枠を取らない）。 足りない分は、 流している間に `_grow_slots` で足す。 ほかの検査が外すのを
    待つ間は、 何を待っているかと、 間隔ごとにまだ待っていることを出し、 `--wait-limit` を超えたら None（`_waiting`）。
    exact が真なら、 need 個（枠の数まで）が全部取れるまで待つ（手元の試験の枠の道具 `rv_slot.py`。 #599。 取った分は持った
    まま待つ。 順番のロックを持つので、 後から来た検査は枠を取らず、 流している検査は枠を足さない）。 `wait` が偽なら、 need 個に
    足りなければ None（取った分は呼ぶ側が返す）。"""
    total = _slot_total()
    need = max(1, min(need, total))
    w = _wait_start(state, _others_kind())
    while True:
        got, others = _grab_free_slots(state, info, need)
        if got >= (need if exact else 1):
            break
        held = {e["path"].name for e in _held_slots(state)}     # 待つ持ち主は、 自分の持たない最初の枠の物（#599）
        fd = _open_lock(state, _slot_path(next((i for i in range(total) if _slot_path(i).name not in held), 0)))
        who = _holder(fd, info["repository"])
        _drop(state, fd)
        users = state.get("other_users", 0)
        if users:                       # ほかの利用者の検査は、 使っている枠の数だけを出す（#726）
            note = f"{OTHER_USERS}が使っている枠 {users}"
            who = note if who == OTHER_USERS else f"{who}・{note}"
        if not _waiting(state, w, who, wait):
            return None
    _wait_end(state, w)
    return got, total, others


def _queue_path() -> Path:
    return _pool_dir() / QUEUE_NAME


def _ticket_names(state: dict) -> list:
    return sorted(n for n in os.listdir(_pool_dir_fd(state)) if n.startswith(TICKET_PREFIX) and n.endswith(".lock"))


def _ticket_alive(state: dict, name: str) -> "bool | None":
    """札 name の持ち主が生きている（flock を持つ）なら True。 持ち主がいなければ札を消して False。 札でない物（無い・
    普通のファイルでない・この利用者の物でない）は None で、 触らない（#365）。 FIFO で止まらないよう O_NONBLOCK で
    開き、 symlink は辿らない。

    分け合う置き場（#726）では、 錠の dir の群の札は、 ほかの利用者の物も札と数える（来た順を利用者をまたいで守る）。
    **生死は flock だけで読み、 札の名前と記録の process の番号は読まない**（ほかの利用者の process は別のコンテナの
    process の番号の並びにあり、 `kill -0` の答え〔EPERM・ESRCH・成功〕は、 その process の生死を表さない。 生きている
    ほかの利用者の process でも EPERM になる）。 どの札にも合図を送らない。
    持ち主のいない札は、 試した物と名前の先が同じ（dev と inode）ときだけ消し、 消せない（sticky の dir のほかの利用者の
    札）ときは消さずに、 持ち主のいない札として数えない。"""
    dfd = _pool_dir_fd(state)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except FileNotFoundError:
        return None
    except OSError:                         # symlink（ELOOP）・読めない物など。 札として数えない
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None
        if st.st_uid != _uid() and st.st_gid != state.get("pool_gid"):
            return None                     # 利用者ごとの置き場では、 今までどおりこの利用者の札だけを数える
        if not _try(fd):
            return True
        try:
            now = os.stat(name, dir_fd=dfd, follow_symlinks=False)
            if (now.st_dev, now.st_ino) == (st.st_dev, st.st_ino):
                os.unlink(name, dir_fd=dfd)     # 持ち主のいない札（止められた検査の残り）
        except OSError:
            pass
        return False
    finally:
        os.close(fd)


def _sweep_tmp_tickets(state: dict) -> None:
    """札の名前へ移す前に止められた検査の、 仮の札（持ち主のいない物）を消す（#365）。 **TMP_TICKET_AGE 秒より古い
    物だけ**（作ってから flock を持つまでの、 作っている途中の別の検査の仮の札を消さない）。"""
    dfd = _pool_dir_fd(state)
    for name in os.listdir(dfd):
        if name.startswith("." + TICKET_PREFIX) and name.endswith(".lock.tmp"):
            try:
                age = time.time() - os.stat(name, dir_fd=dfd, follow_symlinks=False).st_mtime
            except OSError:
                continue
            if age > TMP_TICKET_AGE:
                _ticket_alive(state, name)


def _someone_waiting(state: dict) -> bool:
    """生きている札（順番を待つ検査）があるか（#365。 枠を足すのを控える）。"""
    return any(_ticket_alive(state, name) for name in _ticket_names(state))


def _is_first(state: dict, mine: str) -> bool:
    """自分の札より前に、 生きている（持ち主が flock を持つ）札が無いか（#365）。 持ち主のいない札（止められた検査の
    残り）は消す。"""
    for name in _ticket_names(state):
        if name >= mine:
            return True
        if _ticket_alive(state, name):
            return False                    # 先に来た検査が待っている
    return True


def _take_queue(state: dict, info: dict, wait: bool) -> bool:
    """順番のロックを、 来た順に取る（#365）。 札を置いて flock を持ち、 自分より前に生きている札が無くなってから
    順番のロックを取る。 札は仮の名前で作って flock を持ってから札の名前に移す（作ってから flock を持つ間に、 ほかの
    検査が持ち主のいない札と見て消さない）。 取ったら札を消す。 道具が終われば（止められても）flock は外れ、 残った
    札は後から来た検査が消す。 分け合う置き場（#726）では、 札と順番のロックも機械の全部の利用者で分け合う（単調な時計は
    コンテナをまたいで同じ。 名前の番号の順が、 利用者をまたいで着いた順になる）。"""
    dfd = _pool_dir_fd(state)
    _sweep_tmp_tickets(state)
    mine = f"{TICKET_PREFIX}{time.monotonic_ns():020d}-{os.getpid()}.lock"
    tmp = f".{mine}.tmp"
    tfd = _open_lock(state, _pool_dir_path() / tmp)
    fcntl.flock(tfd, fcntl.LOCK_EX)
    os.rename(tmp, mine, src_dir_fd=dfd, dst_dir_fd=dfd)
    for e in state["locks"]:
        if e["fd"] == tfd:
            e["path"] = _pool_dir_path() / mine
    try:
        qfd = _open_lock(state, _queue_path())
        w = _wait_start(state, _others_kind())
        while True:
            first = _is_first(state, mine)
            if first and _try(qfd):
                break
            who = _holder(qfd, info["repository"]) if first else "先に来た別の検査が順番を待っています"
            if not _waiting(state, w, who, wait):    # `--no-wait`・`--wait-limit` で止めても、 札は下で消す（#413）
                return False
        _hold(state, qfd, info)
        _wait_end(state, w)
        return True
    finally:
        try:
            os.unlink(mine, dir_fd=dfd)
        except FileNotFoundError:
            pass
        _drop(state, tfd)


def _grow_slots(state: dict, info: dict, want: int) -> None:
    """流している間に、 空いた枠を want まで足す（#358）。 **順番を待つ検査があれば足さない**（生きている番号札が
    無く、 順番のロックを取れたときだけ足す。 待っている検査に先に渡す。 #365）。"""
    if len(_held_slots(state)) >= want or _someone_waiting(state):
        return
    fd = _open_lock(state, _queue_path())
    try:
        if _try(fd):
            before = len(_held_slots(state))
            held, _ = _grab_free_slots(state, info, want)
            if held > before:
                print(f"空いた枠を足しました（持っている枠 {held}）", flush=True)
    finally:
        _drop(state, fd)                # 記録は書いていないので、 消さない


def _shrink_slots(state: dict, keep: int) -> None:
    """持っている枠を keep まで（1 以上）返す（#358）。 残りの job が持っている枠より少なくなったら、 余った枠を
    ほかの検査に渡す（多くの job の検査が、 最後の長い job の間も枠を丸ごと持たない）。"""
    for e in _held_slots(state)[max(1, keep):]:
        _drop(state, e["fd"])


def _take_lock(state: dict, info: dict, wait: bool, path: Path, same_repo: bool = False) -> bool:
    """排他のロック（同じ Repository・順番。 #219・#358）を取る。 取れたら True、 `wait` が偽で取れなければ False。

    **flock なので、 道具が終われば（止められた・落ちたときも）OS が外す。** ファイルが残っても、 ロックは残らない。
    開いた fd はすぐ `state["locks"]` に置き、 main の終わりで閉じる（待つ途中で止められても漏らさない）。
    段の process には渡らない（Python の fd は既定で子に渡らず、 Popen も閉じる）。
    待つ間は、 持ち主が変わるたびに何を待っているかを出し、 それとは別に、 間隔ごとにまだ待っていることを出す。
    `--wait-limit` を超えたら False（`_waiting`。 #413）。
    **取ったら中身を書き換えるので、 symlink は辿らず、 この利用者だけの普通のファイル（ほかの名前とつながって
    いない）でなければ使わない**（置いた symlink・hard link の先のファイルを切り詰めない）。"""
    fd = _open_lock(state, path)
    w = _wait_start(state, "同じ Repository の別の検査" if same_repo else "同じ利用者の別の検査")
    while not _try(fd):
        if not _waiting(state, w, _holder(fd, info["repository"]), wait):
            return False
    _hold(state, fd, info)
    _wait_end(state, w)
    return True


WORK_OPEN = ("に、 グループか others の権限があります（中に検査する Repository の clone を置くので、"
             " 本人だけが読める場所を渡してください。 権限は変えません）")


def _work_problem(work: Path) -> str | None:
    """既にある作業の場所（`--work`）が使えない理由。 使えるなら None（#231）。

    作業の場所には、 検査する Repository（顧客 Repository を含む）の clone・venv・仮の HOME が入る。 dir で、
    この利用者の持ち物で、 空で、 グループと others の権限が無いときだけ使う。 権限は変えない（写しの同期の道具の
    状態の置き場と同じ扱い）。 symlink は辿って、 その先を照らす。"""
    try:
        st = work.stat()
    except OSError as e:
        return f"を確かめられません（{_show(e.strerror or e)}）"
    if not stat.S_ISDIR(st.st_mode):
        return "が dir ではありません"
    if st.st_uid != os.getuid():
        return "の持ち主が、 この利用者ではありません"
    try:
        used = any(work.iterdir())
    except OSError as e:            # 本人の dir でも、 読めなければ空と確かめられない（mode 300・000 など。 #264）
        return f"を確かめられません（{_show(e.strerror or e)}）"
    if used:
        return "が空ではありません（前の結果と混ぜない）"
    if stat.S_IMODE(st.st_mode) & 0o077:
        return WORK_OPEN
    return None


def _claim_work(work: Path) -> str | None:
    """ロックの後に作業の場所を作る。 使えないときは理由を返す（#231）。

    無ければ 700 で作り、 umask と上のフォルダの setgid（新しい dir が受け継ぐ）によらず chmod で 700 にする。
    足りない上のフォルダも同じく 700 で作る（作った物だけ。 既にある物の権限は変えない。 #264）。 既にある上の
    フォルダは照らさない（置き場の条件は development-docs の「検査と Merge」にあり、 利用者が満たす）。
    既にあれば（ロックを待つ間に同じ道へ現れた物も）、 `exist_ok` を使わずに作れなかったことで気づき、 照らし直す。
    上のフォルダか作業の場所そのものを作れないとき（上の道にファイルがある・本人が書けないなど）は、 作れなかった
    道と理由を返す（「道具の中の誤り」にしない。 #243）。"""
    try:
        _make_private_dirs(work.parent)
    except OSError as e:
        return f"の上のフォルダを作れません（{_os_why(e)}）"
    try:
        work.mkdir(mode=0o700)
    except FileExistsError:
        return _work_problem(work)
    except OSError as e:
        return f"を作れません（{_os_why(e)}）"
    os.chmod(work, 0o700)
    return None


def _lower_priority(target: int) -> tuple:
    """道具の nice の値を target まで上げ（優先度を下げ）、 (前の値, 後の値) を返す（#415）。

    今の値が target 以上なら変えない（優先度は上げない）。 段の process と job のスレッドは、 この後に作るので受け継ぐ
    （Linux の nice の値はスレッドごとで、 新しいスレッドと子の process は作ったスレッドの値を受け継ぐ。 スレッドを
    作る前に、 main のスレッドで呼ぶ）。 下げられなければ OSError（ふつうは起きない。 値を上げるのに権限は要らない）。"""
    before = os.nice(0)
    if target > before:
        return before, os.nice(target - before)
    return before, before


def _set_umask(target: int) -> tuple:
    """道具の process の umask を target にし、 (流す人の umask〔前の値〕, 後の値) を返す（#527）。

    umask は process 全体の値で、 job のスレッドと段の process はこの後に作るので受け継ぐ。 前の値は、 道具が終わるときに
    `main` が戻す（同じ process で main を呼ぶ試験と、 道具を読み込んで使う物に持ち越さない）。"""
    return os.umask(target), target


def _job_dir(d: Path) -> None:
    """job の置き場の dir d を新しく作り、 JOB_DIR_MODE（755）にする（#527）。 既にあれば FileExistsError（job の置き場は
    いつも新しい物）。 上のフォルダは作らない（呼ぶ側が上から順に作る）。 mkdir の権限は umask で欠け、 上のフォルダの
    setgid を受け継ぐので、 作った後に chmod で決める（流す人の umask と、 道具が umask を決める順によらない）。"""
    os.mkdir(d, JOB_DIR_MODE)
    os.chmod(d, JOB_DIR_MODE)


def _default_work_root() -> Path:
    """`--work` を渡さないときの作業の場所の置き場（#415）。 利用者の cache（片付けの道具と同じく、 `XDG_CACHE_HOME`
    か `~/.cache` を絶対の道にした物）の下の `mirumeai/w`。 錠の置き場の環境変数（試験用）では変わらない。"""
    cache = os.path.abspath(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return Path(cache) / "mirumeai" / WORK_PARENT


def _work_name_room(root: Path) -> int:
    """置き場 root の下に作る作業の場所の名前に使えるバイト数（#415）。 1 より小さければ置けない。 道は、 そのままの
    形とリンクをたどった形の長い方で測る（一時の場所の道を、 リンクをたどった形にして使う試験がある）。"""
    longest = max(len(os.fsencode(str(root))), len(os.fsencode(os.path.realpath(root))))
    return WORK_PATH_MAX - longest - 1          # 1 は名前の前の `/`


def _place_problem(st: os.stat_result, name: str) -> str | None:
    """既定の作業の場所の置き場の dir（`mirumeai/`・`mirumeai/w/`）の stat が使えない理由。 使えるなら None（#415）。

    symlink（lstat のとき）・dir でない・この利用者の物でないときと、 **others が書けて sticky でない**とき（ほかの人が
    中の名前を替えて、 作業の場所を差し替えられる。 #415 の Reviewer B の MINOR-1）は使わない。 権限は変えない。
    グループが書けるときと、 others が書けても sticky のときは使う（`_place_notice` で知らせる）。"""
    if stat.S_ISLNK(st.st_mode):
        return f"の {name}/ がリンクです（リンクの先には作りません）"
    if not stat.S_ISDIR(st.st_mode):
        return f"の {name}/ が dir ではありません"
    if st.st_uid != os.getuid():
        return f"の {name}/ の持ち主が、 この利用者ではありません"
    mode = stat.S_IMODE(st.st_mode)
    if mode & stat.S_IWOTH and not mode & stat.S_ISVTX:
        return (f"の {name}/ に others が書けます（sticky でないので、 ほかの人が中の名前を替えられます。 権限は変えません。"
                " 755 か 700 にしてから流し直すか、 --work に空の本人だけの dir か無い道を渡してください）")
    return None


def _place_notice(st: os.stat_result, name: str) -> str | None:
    """使う置き場の dir に、 本人のほかに書ける人がいるなら、 その知らせ（#415 の Reviewer B の MINOR-1）。"""
    mode = stat.S_IMODE(st.st_mode)
    if mode & stat.S_IWOTH:
        return f"{name}/ に others が書けます（sticky なので使います）"
    if mode & stat.S_IWGRP:
        return f"{name}/ にグループが書けます（使います）"
    return None


def _default_work_check(root: Path) -> tuple:
    """既定の作業の場所の置き場（root）を照らす（#415）。 (使えない理由, 知らせの文) を返す。 使えるなら理由は None、
    知らせることが無ければ知らせの文は None。

    置き場（`mirumeai/` と `mirumeai/w/`）は、 あれば `_place_problem` の条件で照らす（symlink・dir でない・本人の物で
    ない・others が書けて sticky でない物は使わない。 片付けの道具も、 symlink や本人の物でない置き場の作業の場所を
    片付けない）。 無い物は、 作るときに 700 で作る。 グループが書ける置き場は使い、 1 行で知らせる（umask 002 で
    作った置き場がある。 置き場の条件は development-docs の「検査と Merge」）。 置き場の下の作業の場所の道が上限
    （WORK_PATH_MAX）を超えるときも止める。"""
    notes = []
    for d in (root.parent, root):
        try:
            st = os.lstat(d)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as e:
            return f"の {d.name}/ を確かめられません（{_os_why(e)}）", None
        why = _place_problem(st, d.name)
        if why:
            return why, None
        note = _place_notice(st, d.name)
        if note:
            notes.append(note)
    room = _work_name_room(root)
    if room < 1:
        n = WORK_PATH_MAX - room + 1            # いちばん短い名前（1 字）の作業の場所の道
        return (f"の下の作業の場所の道が {n} バイトになり、 上限（{WORK_PATH_MAX} バイト）を超えます（その下の job の"
                f"一時の場所で試験が作る Unix ソケットの道が、 上限 {SOCKET_PATH_MAX} バイトを超えて落ちるため）。"
                f" {WORK_PATH_MAX} バイトまでの道の、 空の本人だけの dir か無い道を --work に渡してください"), None
    if not notes:
        return None, None
    return None, (f"注意: 既定の作業の場所の置き場の {'。 '.join(notes)}。 作業の場所は本人だけの 700 で作ります"
                  "（ほかの人と使うグループなら、 置き場を 755 か 700 にしてください）")


#: 置き場と作業の場所を開くときの flags（symlink は辿らない。 子の process に渡さない）
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _seal_new_work(wfd: int, name: str, path: Path) -> str | None:
    """置き場の fd の下に作った作業の場所 name を 700 にし、 本人の・リンクでない・700 の dir であることを確かめる
    （#415 の Reviewer B の MINOR-1）。 使えるなら None。

    道の名前でなく、 置き場の fd から symlink を辿らずに開いた fd で 700 にする（作った後に名前を差し替えられても、
    差し替えた先の権限を変えない）。 その後に、 置き場の fd からの lstat と、 道の名前からの lstat の両方が、 700 に
    した dir と同じ物（dev と inode）で、 本人の・リンクでない・700 の dir であることを確かめる（後の段は道の名前で
    使うので、 道の名前が作った物を指すことまで確かめる）。 違えば、 作った物も差し替えた物も消さずに止める。"""
    bad = f"に作った作業の場所 {name} が、 本人だけの dir ではありません（作った後に置き換わった見込み。 消さずに止めます"
    try:
        dfd = os.open(name, _DIR_FLAGS, dir_fd=wfd)
    except OSError as e:
        return f"{bad}。 {_show(e.strerror or e)}）"
    try:
        os.fchmod(dfd, 0o700)                   # umask と置き場の setgid によらない
        made = os.fstat(dfd)
    finally:
        os.close(dfd)
    try:
        seen = (os.lstat(name, dir_fd=wfd), os.lstat(path))
    except OSError as e:
        return f"{bad}。 {_show(e.strerror or e)}）"
    for st in seen:
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700
                or (st.st_dev, st.st_ino) != (made.st_dev, made.st_ino)):
            return f"{bad}）"
    return None


def _claim_default_work(root: Path) -> tuple:
    """既定の作業の場所を、 置き場 root の下に、 空いているいちばん小さい番号の名前で作る（#415）。 (作った道, None)
    か (None, 使えない理由) を返す。

    番号は mkdir で取る（既にある名前は、 `exist_ok` を使わずに作れなかったことで気づき、 次の番号にする）ので、
    同時に流した検査や、 同じ置き場を使う案件の包みと取り合わない。 新しく作るので、 空で、 リンクでない。 足りない
    置き場は 700 で作る（既にある置き場の権限は変えない）。 置き場は、 作る前に道の名前で照らし
    （`_default_work_check`）、 作った後に `mirumeai/`・`w/` を symlink を辿らずに順に開いて、 開いた物を照らし直す。
    **作業の場所の mkdir と 700 にするのは、 道の名前でなく、 開いた `w/` の fd から行い**、 作った後に本人の・リンク
    でない・700 の dir であることを確かめる（`_seal_new_work`。 #415 の Reviewer B の MINOR-1）。 番号は、 道の長さの
    上限に収まる桁と 9 桁の小さい方まで。"""
    problem, _ = _default_work_check(root)
    if problem:
        return None, problem
    try:
        _make_private_dirs(root)
    except OSError as e:
        return None, f"を作れません（{_os_why(e)}）"
    fds = []
    try:
        try:
            fds.append(os.open(root.parent, _DIR_FLAGS))
            fds.append(os.open(root.name, _DIR_FLAGS, dir_fd=fds[0]))
        except OSError as e:                    # 作る間に symlink に置き換わった（ELOOP）など
            return None, f"を開けません（{_show(e.strerror or e)}。 symlink は辿りません）"
        for name, fd in zip((root.parent.name, root.name), fds):
            why = _place_problem(os.fstat(fd), name)
            if why:
                return None, why
        problem, _ = _default_work_check(root)  # 道の名前が開いた物と別の物に置き換わっていないか・道の長さ
        if problem:
            return None, problem
        wfd = fds[1]
        try:
            taken = set(os.listdir(wfd))
        except OSError as e:
            return None, f"を読めません（{_show(e.strerror or e)}）"
        digits = min(_work_name_room(root), WORK_NUMBER_DIGITS)
        n = 0
        while n + 1 < 10 ** digits:
            n += 1
            name = str(n)
            if name in taken:
                continue
            try:
                os.mkdir(name, 0o700, dir_fd=wfd)
            except FileExistsError:             # 同時に流した検査・案件の包みが先に取った
                continue
            except OSError as e:
                return None, f"に作業の場所を作れません（{_show(e.strerror or e)}）"
            why = _seal_new_work(wfd, name, root / name)
            if why:
                return None, why
            return root / name, None
        return None, (f"に、 道の長さの上限（{WORK_PATH_MAX} バイト）に収まる空いた番号がありません（使い終えた作業の場所を"
                      "片付けるか、 --work に空の本人だけの dir か無い道を渡してください）")
    finally:
        for fd in fds:
            os.close(fd)


def _make_private_dirs(d: Path, parents: bool = True) -> None:
    """d と足りない上のフォルダを、 上から順に作り、 作った物だけを 700 にする（#264）。

    `Path.mkdir(parents=True, exist_ok=True)` と同じ順で作る（既にある dir はそのまま。 既にあって dir でない物と、
    作れない道は、 その道の OSError で止める）。 pathlib は上のフォルダを umask のまま作るので、 自分で作る。"""
    try:
        os.mkdir(d, 0o700)
    except FileNotFoundError:
        if not parents or d.parent == d:
            raise
        _make_private_dirs(d.parent)
        _make_private_dirs(d, parents=False)
        return
    except OSError:
        if not d.is_dir():
            raise
        return                      # 既にある物（同じ時に現れた物も）は変えない
    os.chmod(d, 0o700)              # umask と上のフォルダの setgid によらない。 下を作る前に（umask が読みを外しても作れる）


def _os_why(e: OSError) -> str:
    """作れなかった道と理由（`<道>: <理由>`。 道が分からなければ理由だけ）。"""
    why = _show(e.strerror or e)
    return f"{_show(e.filename)}: {why}" if e.filename else why


def _release_lock(state: dict) -> None:
    """ロックを全部外す（fd を閉じる）。 持っていたときだけ、 持ち主の記録を消す（待つ途中なら、 持ち主の記録を消さない）。"""
    for e in list(state.get("locks", [])):
        _drop(state, e["fd"])
    for key in ("dir_fd", "pool_fd"):       # 分け合う置き場の錠の dir も（#726）
        dfd = state.pop(key, None)
        if dfd is not None:
            os.close(dfd)
    state.pop("pool_gid", None)


# ------------------------------------------------------------------ 時間の上限を機械の混み具合で延ばす（#598）
def _load_average() -> float | None:
    """1 分の load average（走れる process と、 I/O などで眠れない process の数の平均）。 読めなければ None。"""
    try:
        return os.getloadavg()[0]
    except (OSError, AttributeError):
        return None


def _run_delay() -> int | None:
    """このスレッドが、 走れる状態のまま CPU の空きを待った時間の合計（ナノ秒。 Linux の
    `/proc/self/task/<スレッドの番号>/schedstat` の 2 つ目の値）。 読めなければ None。 眠って待つ時間（I/O・錠・GIL）は
    入らない。"""
    try:
        with open(f"/proc/self/task/{threading.get_native_id()}/schedstat", encoding="ascii") as f:
            return int(f.read().split()[1])
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def _probe_slowdown() -> float | None:
    """探り: このスレッドで CPU を PROBE_CPU 秒だけ使い、 (使った CPU の時間 + その間に CPU の空きを待った時間) ÷ 使った
    CPU の時間 を返す（1 なら待たずに走れた。 3 なら、 CPU を使う段は 3 倍の時間がかかる）。 測れなければ None。

    スレッドの nice の値は道具の値（段の process と同じ。 #415）なので、 nice 0 のほかの処理が CPU を使い切って nice 10 の
    段が押される遅れも拾う（load average は nice の値によらず process の数を数えるので、 その遅れより小さく出る）。"""
    before = _run_delay()
    if before is None:
        return None
    start = time.thread_time()
    while time.thread_time() - start < PROBE_CPU:
        pass
    used = time.thread_time() - start
    after = _run_delay()
    if after is None or used <= 0:
        return None
    return (used + max(0, after - before) / 1e9) / used


class LoadMeter:
    """流している間の機械の混み具合を測り、 job と段の時間の上限を延ばす倍を決める（#598）。

    段の終わりを待つ job のスレッドが、 every 秒（既定 METER_EVERY）ごとに 1 回（同時に流す job のどれか 1 つが）測る。
    1 回の測りは、 1 分の load average ÷ 使える CPU の数 と、 探りの遅れ（`_probe_slowdown`）。 上限を延ばす倍は、 その
    上限を数え始めてから測った回ごとの max(1, load average ÷ CPU, 探りの遅れ) の平均で、 STRETCH_MAX まで（測りが無ければ
    1）。 混んでいないとき（load average が CPU の数以下で、 探りが待たない）は 1 で、 今までの上限のまま。
    """

    def __init__(self, cpus: int, every: float | None = None, path: Path | None = None):
        self.cpus = max(1, cpus)
        self.every = METER_EVERY if every is None else every
        self.path = path                    # 測りを書き、 段の process に LOAD_ENV で渡すファイル（#607。 None なら書かない）
        self.started = time.monotonic()     # job を流し始めた時刻（job が始めるまで待った秒を記録に出す）
        self._probing = threading.Lock()    # 測るのは 1 つのスレッドだけ（ほかのスレッドは待たずに戻る）
        self._data = threading.Lock()
        self._samples: list = []            # (測った時刻, load average か None, 探りの遅れか None)

    def poll(self) -> None:
        """前に測ってから every 秒たっていれば、 1 回測る（ほかのスレッドが測っている間は、 待たずに戻る）。"""
        if not self._probing.acquire(blocking=False):
            return
        try:
            with self._data:
                last = self._samples[-1][0] if self._samples else None
            if last is not None and time.monotonic() - last < self.every:
                return
            load, probe = _load_average(), _probe_slowdown()
            with self._data:
                self._samples.append((time.monotonic(), load, probe))
            self._publish()
        finally:
            self._probing.release()

    def _each(self, load: float | None, probe: float | None) -> float:
        """1 回の測りの倍: max(1, load average ÷ CPU の数, 探りの遅れ)。 読めない値は 1 と見る。"""
        return max(1.0, 1.0 if load is None else load / self.cpus, 1.0 if probe is None else probe)

    def _publish(self) -> None:
        """測りを、 段の process と、 その子（変異の確かめの仕組み・試験）が読むファイル（path。 段には LOAD_ENV で道を
        渡す）に書く（#607）。 回ごとに [測った時刻（単調な時計。 Linux では機械の全部の process で同じ）, その回の倍
        （`_each`）, load average, 探りの遅れ] を並べ、 延ばす倍の上限（cap）と CPU の数を添える。 子は、 上限を数え
        始めてから後の回の倍を平均して cap で頭打ちにする（job と段の上限と同じ決め方）。 途中の形を読ませないよう、
        別の名前に書いてから置き換える。 書けなければ飛ばす（子は測りが無いとして延ばさない）。 測るのは 1 つの
        スレッドだけ（poll の錠の中）なので、 書くのも 1 つずつ。"""
        if self.path is None:
            return
        with self._data:
            rows = [[t, self._each(load, probe), load, probe] for t, load, probe in self._samples]
        doc = {"cap": STRETCH_MAX, "cpus": self.cpus, "every": self.every, "samples": rows}
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(doc), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def stretch(self, since: float) -> dict:
        """since（単調な時計）から後に測った回で決める、 上限を延ばす倍（factor）と根拠。"""
        with self._data:
            xs = [s for s in self._samples if s[0] >= since]
        loads = [load for _, load, _ in xs if load is not None]
        probes = [probe for _, _, probe in xs if probe is not None]
        each = [self._each(load, probe) for _, load, probe in xs]
        factor = min(STRETCH_MAX, sum(each) / len(each)) if each else 1.0
        return {"factor": factor, "samples": len(xs), "cpus": self.cpus,
                "load": sum(loads) / len(loads) if loads else None,
                "probe": sum(probes) / len(probes) if probes else None}


class _Limit:
    """job か段の 1 つの時間の上限（#598）。 数え始めた時刻 t0 からの壁の時計で数え、 上限の秒（base）を、 t0 から後の
    機械の混み具合の倍（`LoadMeter.stretch`）で延ばす。 t0 は、 job なら job のスレッドが流し始めた時（枠と needs を待った
    時間は数えない）、 段ならその段を始める時。"""

    def __init__(self, meter: LoadMeter, base: float, what: str, t0: float | None = None):
        self.meter, self.base, self.what = meter, base, what
        self.t0 = time.monotonic() if t0 is None else t0

    def allowed(self) -> tuple:
        st = self.meter.stretch(self.t0)
        return self.base * st["factor"], st

    def left(self) -> float:
        return self.t0 + self.allowed()[0] - time.monotonic()

    def record(self, secs: float) -> dict:
        """段ごとの記録（summary.json）に書く形。 over_base は、 延ばす前の上限を超えて流したか。"""
        allowed, st = self.allowed()
        return {"base": round(self.base, 1), "allowed": round(allowed, 1), "factor": round(st["factor"], 2),
                "over_base": secs > self.base, "samples": st["samples"], "cpus": st["cpus"],
                "load": None if st["load"] is None else round(st["load"], 2),
                "probe": None if st["probe"] is None else round(st["probe"], 2)}

    def describe(self) -> str:
        """上限の数え方の文（止めたときに段の記録に書く）。"""
        return _limit_words(self.what, self.record(0.0))


def _limit_words(what: str, rec: dict) -> str:
    """時間の上限と、 延ばした倍と根拠の文（`_Limit.record` の形から作る）。"""
    if not rec["samples"]:
        return f"{what} {rec['base']:.0f} 秒（延ばさない。 機械の混み具合をまだ測っていない）"
    basis = (f"流している間の {rec['samples']} 回の測りの平均: load average "
             + ("読めない" if rec["load"] is None else f"{rec['load']:.1f}") + f"・CPU {rec['cpus']}・探りの遅れ "
             + ("測れない" if rec["probe"] is None else f"{rec['probe']:.2f} 倍"))
    if rec["factor"] <= 1:
        return f"{what} {rec['base']:.0f} 秒（延ばさない。 {basis}）"
    cap = f"。 {STRETCH_MAX:g} 倍で頭打ち" if rec["factor"] >= STRETCH_MAX else ""
    return (f"{what} {rec['base']:.0f} 秒 × {rec['factor']:.2f} 倍 = {rec['allowed']:.0f} 秒"
            f"（機械の混み具合で延ばした。 {basis}{cap}）")


def _limit_note(res: dict) -> str:
    """job の行に足す、 時間の上限の文（#598）。 延ばす前の上限を超えて流した・時間の上限で止まった job と段だけ。"""
    notes = []
    timed_out = any(s["result"] == "timeout" for s in res["steps"])
    for s in res["steps"]:
        rec = s.get("time_limit")
        if rec and (s["result"] == "timeout" or rec["over_base"]):
            notes.append(_limit_words(f"段 {s['n']:02d} の上限", rec))
    rec = res.get("time_limit")
    if rec and (timed_out or rec["over_base"]):
        notes.append(_limit_words("job の上限", rec))
    return "".join(f"。 {n}" for n in notes)


def _wait_step(proc, meter: LoadMeter, limits: list) -> tuple:
    """段の process の終わりを待つ。 (終了コード, None) か、 時間の上限を過ぎたら (None, 過ぎた上限)。 待つ間は、
    meter.every 秒ごとに機械の混み具合を測り、 上限を延ばした長さで数え直す（#598）。"""
    while True:
        meter.poll()
        left, limit = min(((lim.left(), lim) for lim in limits), key=lambda x: x[0])
        if left <= 0:
            return None, limit
        try:
            return proc.wait(timeout=min(left, meter.every)), None
        except subprocess.TimeoutExpired:
            continue


def _kill_group(pgid: int) -> None:
    """段の process の組を止める。 **段が終わった後も、 後ろで動く子を残さない**
    （GitHub の runner も job の終わりに止める）。 setsid で抜けたものは止められない。"""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return
        end = time.monotonic() + 5
        while time.monotonic() < end:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)


# ------------------------------------------------------------------ venv の cache（#600）
#: job の venv の cache の置き場（利用者の cache の下の `mirumeai/<これ>`。 本人だけの 700。 #600）と、 置き場を変える環境変数
#: （試験用。 本物の検査では使わない）。 job は cache の venv を自分の置き場へ写して使い、 cache の venv は書き換えない
VENV_CACHE_DIR = "rv-venvs"
VENV_CACHE_ENV = "MIRUME_RV_VENV_CACHE"
#: cache の形の版（鍵と記録に入れる。 形を変えたら上げる。 上げると前の物は使わず、 片付けで消える）
VENV_CACHE_FORMAT = 1
#: 作った時からこの秒を過ぎた venv は使わずに作り直し、 作った後の片付けで消す（版を書かない依存〔`httpx` など〕を、 新しく
#: 作る venv と違う古い版のまま使い続けるのを、 1 日までにする）
VENV_CACHE_TTL = 24 * 3600
#: 片付けで残す数の上限（使った時の新しい順。 撮像側の全部の依存の venv で 1 つ約 400 MB）
VENV_CACHE_KEEP = 16
#: 写すときに道を替えるファイル（`bin/` の頭の行と activate・`pyvenv.cfg`）の大きさの上限（大きい物は替えずに写す）
VENV_REWRITE_MAX = 1024 * 1024
#: 鍵に入れる requirements・constraints の大きさの上限と、 入れ子の深さの上限（超えたら cache を使わない）
VENV_REQ_MAX = 1024 * 1024
VENV_REQ_DEPTH = 5
#: ほかの job が作り終えるのを待つ間に、 確かめ直す間（秒）
VENV_CACHE_POLL = 1.0
#: cache の venv の名前（鍵）・作る途中の置き場の名前の頭・消す途中の置き場の名前の頭
_VC_KEY = re.compile(r"[0-9a-f]{32}")
_VC_TMP, _VC_OLD = "t-", "old-"
#: cache に使う install の行の語。 引用の外の語は、 shell が展開も分け直しもしない字だけ（`$`・`` ` ``・`*?[]`・`<>`・`;&|`・
#: `()`・`{}`・`~`・`#`・`!`・`\` を含まない）。 引用は、 一重引用と、 展開の字の無い二重引用。 語は空白で分ける（続けて書いた
#: 語〔`a'b'`〕は受けない）
_VC_WORD = re.compile("[A-Za-z0-9_./=,:+-]+|'[^'\\n]*'|\"[^\"$`\\\\!\\n]*\"")
#: 名前と版の指定（PEP 508 の名前・extras・版の比べ。 道・URL・`@` の指定は受けない）。 命令の行の指定は環境の印（`;`）を
#: 受けず、 requirements の行は印を受ける（`$`・`@`・`/`・`#`・`\` は印の中でも受けない）
_VC_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_VC_VER = r"(?:===|==|!=|~=|>=|<=|<|>)\s*[A-Za-z0-9.*+!_-]+"
_VC_REQ = (rf"{_VC_NAME}\s*(?:\[\s*{_VC_NAME}(?:\s*,\s*{_VC_NAME})*\s*\])?"
           rf"(?:\s*{_VC_VER}(?:\s*,\s*{_VC_VER})*)?")
_VC_REQ_ARG = re.compile(_VC_REQ)
_VC_REQ_LINE = re.compile(rf"{_VC_REQ}\s*(?:;[A-Za-z0-9_.'\" <>=!~(),\t-]+)?")
#: cache に使う install の行が受ける pip の旗（入れる物を変えない物）と、 ファイルを読む旗（次の語が道）
_VC_FLAGS = {"-q", "--quiet", "--no-index", "--disable-pip-version-check"}
_VC_FILE_FLAGS = {"-r", "--requirement", "-c", "--constraint"}
#: requirements の中の入れ子の行（ほかの旗の行は受けない）
_VC_NESTED = re.compile(r"(-r|--requirement|-c|--constraint)(?:\s+|=)(\S+)")
#: 鍵に入れない環境変数（道具が job ごとに決める物と、 入れる物を変えない物）。 ほかの環境変数（workflow・job・段の env と、
#: 段が GITHUB_ENV に書いた物も）は、 job の置き場の道を伏せて鍵に入れる。 `GITHUB_`・`LC_` で始まる物も入れない
_VC_ENV_SKIP = {"PATH", "HOME", "TMPDIR", "RUNNER_TEMP", "RUNNER_OS", "CI", "VIRTUAL_ENV", "pythonLocation",
                "LANG", "LANGUAGE", "TERM", "USER", "LOGNAME", "SHELL", "TZ", "GIT_TERMINAL_PROMPT",
                *THREAD_ENV, *_PROXY_ENV,
                # 機械の混み具合の測りのファイルの道（検査ごとの記録の置き場の中。 #607）。 入れる物に関わらず、 鍵に入れると
                # 検査ごとに鍵が変わって使い回せない
                LOAD_ENV}
#: interpreter の見分け（鍵に入れる。 版の文字・cache の名前・platform・ensurepip が入れる pip の版）
_VC_IDENT_CODE = ("import ensurepip, json, platform, sys, sysconfig; print(json.dumps([sys.version, "
                  "sys.implementation.cache_tag, sysconfig.get_platform(), platform.machine(), sys.base_prefix, "
                  "ensurepip.version()]))")
_VC_IDENT: dict = {}
_VC_LOCK = threading.Lock()
#: この検査で数えた物（job のスレッドが足す。 終わりに 1 行で出す）
_VC_STATS: dict = {}


def _vc_count(name: str) -> None:
    with _VC_LOCK:
        _VC_STATS[name] = _VC_STATS.get(name, 0) + 1


def _vc_root() -> Path:
    """venv の cache の置き場（環境変数で渡せば、 その道。 試験用）。"""
    d = os.environ.get(VENV_CACHE_ENV)
    if d:
        return Path(os.path.abspath(d))
    cache = os.path.abspath(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return Path(cache) / "mirumeai" / VENV_CACHE_DIR


def _vc_open() -> tuple:
    """venv の cache を使えるか照らし、 (置き場の dict か None, 出す 1 行)。 **使えないときは止めずに、 今までどおり job
    ごとに作る**（cache は速くするだけの物で、 無くても検査の結果は同じ）。 置き場の上（既定は `mirumeai/`）は作業の場所の
    置き場と同じ条件（`_place_problem`）で照らし、 置き場は本人だけの 700 の dir（symlink でない）だけを使う（権限は変えない）。"""
    root = _vc_root()
    where = (f"利用者の cache の mirumeai/{VENV_CACHE_DIR}/" if not os.environ.get(VENV_CACHE_ENV)
             else f"{VENV_CACHE_ENV} の置き場")
    off = "。 job ごとに作ります（今までどおり）"
    try:
        why = _place_problem(os.lstat(root.parent), root.parent.name)
    except FileNotFoundError:
        why = None
    except OSError as e:
        why = f"の {root.parent.name}/ を確かめられません（{_os_why(e)}）"
    if why:
        return None, f"venv の cache: 使いません（{where}の上{why}）{off}"
    try:
        _make_private_dirs(root)
        st = os.lstat(root)
    except OSError as e:
        return None, f"venv の cache: 使いません（{where}を作れません。 {_os_why(e)}）{off}"
    if stat.S_ISLNK(st.st_mode) or _private_dir_problem(st):
        return None, f"venv の cache: 使いません（{where}が、 この利用者だけの dir〔700〕ではありません。 権限は変えません）{off}"
    return {"root": root}, (f"venv の cache: 使います（{where}。 作った時から {VENV_CACHE_TTL // 3600} 時間まで・"
                            f"{VENV_CACHE_KEEP} まで。 使わないときは --no-venv-cache）")


def _vc_words(line: str) -> list | None:
    """install の行を語に分ける（`_VC_WORD` の形でない語があれば None）。"""
    out, i = [], 0
    while i < len(line):
        if line[i] in " \t":
            i += 1
            continue
        m = _VC_WORD.match(line, i)
        if not m or (m.end() < len(line) and line[m.end()] not in " \t"):
            return None
        w = m.group(0)
        out.append(w[1:-1] if w[0] in "'\"" else w)
        i = m.end()
    return out


def _vc_rel_ok(rel: str) -> bool:
    """`-r`・`-c` の道が、 作業の dir からの相対の道か（絶対の道・`~`・`..`・`\\` は受けない）。"""
    return bool(rel) and not rel.startswith(("/", "~", "-")) and ".." not in rel.split("/") and "\\" not in rel


def _vc_install_ok(words: list) -> bool:
    """cache に使える `pip install` の行か（`python -m pip install` と、 決まった旗・`-r`・`-c`・名前と版の指定だけ）。"""
    if words[:1] not in (["python"], ["python3"]) or words[1:4] != ["-m", "pip", "install"]:
        return False
    rest, i, wanted = words[4:], 0, 0
    while i < len(rest):
        w = rest[i]
        if w in _VC_FILE_FLAGS:
            if i + 1 >= len(rest) or not _vc_rel_ok(rest[i + 1]):
                return False
            i, wanted = i + 2, wanted + 1
        elif w in _VC_FLAGS:
            i += 1
        elif w.startswith("-") or not _VC_REQ_ARG.fullmatch(w):
            return False
        else:
            i, wanted = i + 1, wanted + 1
    return wanted > 0


def _vc_install_lines(text: str) -> list:
    """段の run（式を当てた後）の**先頭の**、 cache に使える `pip install` の行（語の並び）。 空の行と注釈の行は飛ばし、
    ほかの行（形の違う install の行も）が来たら、 そこで止める（その後の行は、 cache の venv に入れない）。 行の継ぎ
    （行の終わりの `\\`）は bash と同じく継ぐ（引用のある行の継ぎは、 引用の中の継ぎを読み違えないよう、 そこで止める）。"""
    out, pending = [], ""
    for raw in text.split("\n"):
        if raw.endswith("\\") and (len(raw) - len(raw.rstrip("\\"))) % 2:
            if "'" in raw or '"' in raw:
                break
            pending += raw[:-1]
            continue
        line, pending = (pending + raw).strip(), ""
        if not line or line.startswith("#"):
            continue
        words = _vc_words(line)
        if not words or not _vc_install_ok(words):
            break
        out.append(words)
    return out


def _vc_files(lines: list, cwd: Path, ws: Path) -> list | None:
    """install の行の `-r`・`-c` が読むファイル（入れ子も。 pip と同じく、 入れ子の道は読むファイルの dir から）の
    [作業の場所からの道, 中身の sha256] の並び。 cache に使えない形（作業の場所の外・symlink を通る道・普通のファイルで
    ない・大きすぎる・UTF-8 でない・`-r`・`-c` のほかの旗・名前と版の指定でない行〔道・URL・`$` の展開など〕）なら None。"""
    out: list = []
    seen: set = set()
    ws_real = os.path.realpath(ws)

    def read(path: str, depth: int) -> bool:
        path = os.path.normpath(path)
        rel = os.path.relpath(path, ws)
        if depth > VENV_REQ_DEPTH or rel == "." or rel.split(os.sep)[0] == ".." or os.path.isabs(rel):
            return False
        if os.path.realpath(path) != os.path.join(ws_real, rel):
            return False                            # 道の途中か先が symlink
        try:
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode) or st.st_size > VENV_REQ_MAX:
                return False
            with open(path, "rb") as f:
                data = f.read(VENV_REQ_MAX + 1)
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        if rel not in seen:
            seen.add(rel)
            out.append([Path(rel).as_posix(), hashlib.sha256(data).hexdigest()])
        for line in re.sub(r"\\\r?\n", "", text).splitlines():
            line = re.sub(r"(?:^|\s)#.*", "", line).strip()
            if not line:
                continue
            m = _VC_NESTED.fullmatch(line)
            if m:
                if not _vc_rel_ok(m.group(2)) or not read(os.path.join(os.path.dirname(path), m.group(2)), depth + 1):
                    return False
            elif not _VC_REQ_LINE.fullmatch(line):
                return False
        return True

    for words in lines:
        for i, w in enumerate(words):
            if w in _VC_FILE_FLAGS and not read(os.path.join(cwd, words[i + 1]), 0):
                return None
    return out


def _vc_ident(interp: str) -> dict | None:
    """interpreter の見分け（鍵に入れる）。 道・リンクをたどった道・大きさと時刻（同じ道の入れ替えでも変わる）と、
    interpreter が答えた版の文字など。 読めなければ None（cache を使わない）。 interpreter ごとに 1 度だけ問う。"""
    with _VC_LOCK:
        if interp in _VC_IDENT:
            return _VC_IDENT[interp]
    ident = None
    try:
        real = os.path.realpath(interp)
        st = os.stat(real)
        p = subprocess.run([interp, "-I", "-c", _VC_IDENT_CODE], capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        if p.returncode == 0:
            ident = {"interp": str(interp), "real": real, "size": st.st_size, "mtime_ns": st.st_mtime_ns,
                     "info": json.loads(p.stdout)}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        ident = None
    with _VC_LOCK:
        _VC_IDENT[interp] = ident
    return ident


def _vc_env(senv: dict, jobdir: Path) -> list:
    """鍵に入れる環境変数（`_VC_ENV_SKIP` のほか。 job の置き場の道は `<job>` に伏せる。 job ごとに違わないように）。"""
    return sorted([k, str(v).replace(str(jobdir), "<job>")] for k, v in senv.items()
                  if k not in _VC_ENV_SKIP and not k.startswith(("GITHUB_", "LC_")))


def _vc_key(kind: str, ident: dict, lines: list = (), files: list = (), cwd: str = "", env: list = ()) -> str:
    """cache の鍵（形の版・種類・interpreter・install の行の語・読むファイルの道と中身の hash・作業の dir・環境変数）。"""
    blob = json.dumps({"format": VENV_CACHE_FORMAT, "kind": kind, "python": ident, "lines": list(lines),
                       "files": list(files), "cwd": cwd, "env": list(env)}, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


def _vc_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)) as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _vc_raise(e: OSError) -> None:
    """os.walk の読めない dir を黙って飛ばさない（一覧の抜けにしない）。"""
    raise e


def _vc_manifest(venv: Path) -> dict:
    """venv の中の物の一覧（`__pycache__` は除く。 写さない）。 道 → ["d", mode]・["f", mode, 大きさ, sha256]・["l", 先]。
    普通のファイル・dir・symlink のほかの物があれば OSError。"""
    out = {}
    for dirpath, dirnames, filenames in os.walk(venv, onerror=_vc_raise):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        base = Path(dirpath)
        for name in [*dirnames, *sorted(filenames)]:
            p = base / name
            rel = p.relative_to(venv).as_posix()
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                out[rel] = ["l", os.readlink(p)]
            elif stat.S_ISDIR(st.st_mode):
                out[rel] = ["d", stat.S_IMODE(st.st_mode)]
            elif stat.S_ISREG(st.st_mode):
                out[rel] = ["f", stat.S_IMODE(st.st_mode), st.st_size, _vc_sha256(p)]
            else:
                raise OSError(f"venv に普通のファイルでない物があります: {rel}")
    return out


def _vc_rewrites(rel: str, data: bytes) -> bool:
    """写すときに、 作った時の道を job の道に替えるファイルか（`pyvenv.cfg` と、 `bin/` の頭の行のある物と activate）。"""
    return rel == "pyvenv.cfg" or (rel.startswith("bin/") and "/" not in rel[4:]
                                   and (data.startswith(b"#!") or rel[4:].lower().startswith("activate")))


def _vc_copy_file(src: Path, dst: Path, rel: str, old: bytes, new: bytes) -> str:
    """1 つのファイルを写し、 **cache の側の中身**の sha256 を返す（一覧と照らす）。 写し先は新しく作る（`x`）。"""
    h = hashlib.sha256()
    with open(src, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)) as fi, open(dst, "xb") as fo:
        if rel == "pyvenv.cfg" or rel.startswith("bin/"):
            data = fi.read(VENV_REWRITE_MAX + 1)
            h.update(data)
            if len(data) <= VENV_REWRITE_MAX and _vc_rewrites(rel, data):
                fo.write(data.replace(old, new))
                return h.hexdigest()
            fo.write(data)
        for chunk in iter(lambda: fi.read(1 << 20), b""):
            h.update(chunk)
            fo.write(chunk)
    return h.hexdigest()


def _vc_copy(src: Path, manifest: dict, prefix: str, dst: Path) -> str | None:
    """cache の venv（src）を job の venv（dst。 まだ無い道）へ写す。 **写しながら一覧と照らし**（種類・mode・大きさ・sha256・
    リンクの先と、 物の過不足）、 違えば写した物を消して理由を返す。 `__pycache__` は写さない（作った時の道を持つので、
    job が import するときに作り直す）。 作った時の道（prefix）は、 頭の行・activate・`pyvenv.cfg` とリンクの先で dst に
    替える。 ファイルは新しい物として写し（hard link にしない）、 job が venv を変えても cache は変わらない。"""
    old, new = os.fsencode(prefix), os.fsencode(str(dst))
    seen, dirs = set(), []
    try:
        os.mkdir(dst, 0o755)
        for dirpath, dirnames, filenames in os.walk(src, onerror=_vc_raise):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            base = Path(dirpath)
            out_base = dst / base.relative_to(src)
            for name in [*dirnames, *filenames]:
                p, q = base / name, out_base / name
                rel = p.relative_to(src).as_posix()
                want = manifest.get(rel)
                seen.add(rel)
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    target = os.readlink(p)
                    if want != ["l", target]:
                        raise ValueError(f"{rel} のリンクが一覧と違います")
                    os.symlink(str(dst) + target[len(prefix):] if target.startswith(prefix + "/") else target, q)
                elif stat.S_ISDIR(st.st_mode):
                    if want != ["d", stat.S_IMODE(st.st_mode)]:
                        raise ValueError(f"{rel} の dir が一覧と違います")
                    os.mkdir(q, 0o700)
                    dirs.append((q, want[1]))
                elif stat.S_ISREG(st.st_mode):
                    if not want or want[:3] != ["f", stat.S_IMODE(st.st_mode), st.st_size]:
                        raise ValueError(f"{rel} が一覧と違います")
                    if _vc_copy_file(p, q, rel, old, new) != want[3]:
                        raise ValueError(f"{rel} の中身が一覧と違います")
                    os.chmod(q, want[1])
                else:
                    raise ValueError(f"{rel} が普通のファイルではありません")
        if seen != set(manifest):
            raise ValueError(f"一覧にある物が {len(set(manifest) - seen)}・一覧に無い物が {len(seen - set(manifest))}")
        for q, mode in reversed(dirs):
            os.chmod(q, mode)
        py = dst / "bin" / "python"
        p = subprocess.run([str(py), "-I", "-c", "import sys; print(sys.prefix)"], capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
        if p.returncode or os.path.realpath(p.stdout.strip()) != os.path.realpath(dst):
            raise ValueError("写した venv の python が、 写した置き場を venv と読みません")
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        if os.path.lexists(dst):
            _rmtree(dst)
        return _show(e.strerror if isinstance(e, OSError) and e.strerror else e)
    return None


def _vc_entry(root: Path, key: str) -> tuple:
    """鍵の cache の venv の (記録, 一覧) と様子（"ok"・"none"〔無い〕・"stale"〔古い〕・"broken: <理由>"）。"""
    d = root / key
    try:
        st = os.lstat(d)
    except FileNotFoundError:
        return None, "none"
    except OSError as e:
        return None, f"broken: {_show(e.strerror or e)}"
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        return None, "broken: この利用者の dir ではありません"
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "broken: 記録か一覧を読めません"
    if (not isinstance(meta, dict) or meta.get("format") != VENV_CACHE_FORMAT or meta.get("key") != key
            or not isinstance(meta.get("prefix"), str) or not isinstance(meta.get("built"), (int, float))
            or not isinstance(manifest, dict) or (d / "v").is_symlink() or not (d / "v").is_dir()):
        return None, "broken: 記録か一覧の形が違います"
    age = time.time() - meta["built"]
    if age > VENV_CACHE_TTL or age < -60:
        return None, "stale"
    return (meta, manifest), "ok"


def _vc_lock(root: Path, key: str) -> int:
    """鍵の錠のファイル（symlink は辿らず、 この利用者だけの普通のファイル）を開く。 錠のファイルの時刻は、 使った時。"""
    fd = os.open(root / f"{key}.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
        os.close(fd)
        raise OSError("venv の cache の錠が、 この利用者だけの普通のファイルではありません")
    return fd


def _vc_left(limits: list) -> float:
    """段の上限の並び（`_Limit`。 job の上限と、 段に書いてあれば段の上限）の、 一番早く来る物までの残りの秒（機械が
    混んでいる間は延ばした長さで数える。 #598）。"""
    return min(lim.left() for lim in limits)


def _vc_run(cmd: list, fh, env: "dict | None", cwd: "Path | None", limits: list) -> bool:
    """cache の venv を作る処理を 1 つ流す（段と同じく処理の組で流し、 止めたとき・時間の上限で組ごと止める。 上限は段と
    同じく `_wait_step` で、 機械が混んでいる間は延ばして数える。 #598）。"""
    if _vc_left(limits) <= 0:
        fh.write("venv の cache: 時間の上限を過ぎたので作りません\n".encode())
        return False
    fh.flush()
    proc = _start(cmd, cwd=str(cwd) if cwd else None, env=env, stdout=fh, stderr=subprocess.STDOUT,
                  stdin=subprocess.DEVNULL)
    if proc is None:
        return False
    try:
        rc, over = _wait_step(proc, limits[0].meter, limits)
        if over is not None:
            fh.write(f"venv の cache: 時間の上限（{over.describe()}）を過ぎたので止めました\n".encode())
            return False
        return rc == 0
    finally:
        _kill_group(proc.pid)
        proc.wait()
        with _LOCK:
            _GROUPS.discard(proc.pid)


def _vc_build(root: Path, key: str, make, extra: dict) -> str | None:
    """作る途中の置き場（`t-*`。 本人だけの 700）で venv を作り（make(道) が真なら作れた）、 一覧と記録を書いて、 鍵の名前に
    置く（前の物は消す）。 **排他の錠を持って呼ぶ**。 作れたら None、 作れなければ理由。"""
    staging = Path(tempfile.mkdtemp(prefix=_VC_TMP, dir=root))
    try:
        venv = staging / "v"
        if not make(venv):
            return "作れませんでした"
        meta = {"format": VENV_CACHE_FORMAT, "key": key, "built": time.time(), "prefix": str(venv), **extra}
        (staging / "manifest.json").write_text(json.dumps(_vc_manifest(venv)), encoding="utf-8")
        (staging / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        _vc_remove_dir(root, key)
        os.rename(staging, root / key)
        staging = None
        return None
    except OSError as e:
        return _show(e.strerror or e)
    finally:
        if staging is not None:
            _rmtree(staging)


def _vc_remove_dir(root: Path, name: str) -> None:
    """cache の中の dir を、 名前を替えてから消す（消す途中で止まっても、 鍵の名前に半分の物を残さない）。"""
    if not os.path.lexists(root / name):
        return
    gone = Path(tempfile.mkdtemp(prefix=_VC_OLD, dir=root))
    os.rename(root / name, gone / name)
    _rmtree(gone)


def _vc_obtain(vc: dict, key: str, make, dst: Path, fh, limits: list, extra: dict) -> str:
    """鍵の cache の venv を dst（無い道）へ写す。 無い・古い・壊れていれば、 排他の錠を取って make で作ってから写す。
    ほかの job が作っている間は、 作り終えるのを待つ（待った相手が作れなかったときは、 自分では作らずに使わない）。 待つ
    のは段の上限の並び（limits。 `_vc_left`）まで。 様子（"hit"・"built"・"rebuilt"・"fallback"）を返し、 何をしたかを
    fh（段の記録）に書く。 dst が無いまま "fallback" を返したときは、 呼ぶ側が今までどおり作る。"""
    root = vc["root"]

    def say(text: str) -> None:
        fh.write(f"venv の cache: {text}\n".encode("utf-8", "backslashreplace"))
        fh.flush()

    try:
        fd = _vc_lock(root, key)
    except OSError as e:
        say(f"錠を開けないので使いません（{_show(e.strerror or e)}）")
        return "fallback"
    try:
        waited, why_before = False, None
        while True:
            if _STOP.is_set():
                return "fallback"
            if waited:      # 待つ間も機械の混み具合を測る（作っているのがほかの検査の job でも、 上限を延ばして数える。 #598）
                limits[0].meter.poll()
            if _vc_left(limits) <= 0:
                say("ほかの job が作り終えるのを時間の上限まで待ちましたが、 終わらないので使いません")
                return "fallback"
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:     # ほかの job が作っている
                waited = True
                time.sleep(VENV_CACHE_POLL)
                continue
            entry, how = _vc_entry(root, key)
            if entry is not None:
                t0 = time.monotonic()
                problem = _vc_copy(root / key / "v", entry[1], entry[0]["prefix"], dst)
                if problem is None:
                    os.utime(fd)        # 使った時（片付けは、 使った時の新しい順に残す）
                    built = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry[0]["built"]))
                    say(f"写した（鍵 {key[:12]}・{built} に作った物・{time.monotonic() - t0:.1f} 秒）")
                    return "built" if why_before == "none" else "rebuilt" if why_before else "hit"
                how = f"broken: {problem}"
                if why_before is not None:      # 作り直した直後の物も写せない
                    fcntl.flock(fd, fcntl.LOCK_UN)
                    say(f"作り直した物も写せないので使いません（{problem}）")
                    return "fallback"
            fcntl.flock(fd, fcntl.LOCK_UN)
            if waited and how == "none":
                say("ほかの job が作れなかったので使いません")
                return "fallback"
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if how.startswith("broken"):    # 壊れた物を、 ほかの job が使っている間は捨てられない（待ち合わない）
                    say(f"壊れているが、 ほかの job が使っているので捨てられません。 使いません（{how[len('broken: '):]}）")
                    return "fallback"
                waited = True
                time.sleep(VENV_CACHE_POLL)
                continue
            again, _now = _vc_entry(root, key)
            if again is not None and not how.startswith("broken"):
                fcntl.flock(fd, fcntl.LOCK_SH)      # 錠を取る間に、 ほかの job が作った
                continue
            say({"none": "無いので作ります", "stale": f"作った時から {VENV_CACHE_TTL // 3600} 時間を過ぎたので作り直します"
                 }.get(how, f"壊れているので捨てて作り直します（{how[len('broken: '):]}）") + f"（鍵 {key[:12]}）")
            t0 = time.monotonic()
            problem = _vc_build(root, key, make, extra)
            if problem is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
                say(f"作れないので使いません（{problem}）")
                return "fallback"
            os.utime(fd)
            say(f"作った（{time.monotonic() - t0:.1f} 秒）")
            why_before = how
            fcntl.flock(fd, fcntl.LOCK_SH)          # 共有の錠にして、 次の回で写す（ほかの job も写せる）
            _vc_prune(root, key)
    finally:
        os.close(fd)


def _vc_prune(root: Path, keep: str) -> None:
    """古い cache を消す（作った後に呼ぶ）。 作った時から `VENV_CACHE_TTL` を過ぎた物と、 使った時（錠のファイルの時刻）の
    新しい順に `VENV_CACHE_KEEP` を超えた物を消す。 **使っている物（錠を取れない物）は消さない。** 作る途中・消す途中で
    止まった置き場（`t-*`・`old-*`）も、 古ければ消す。 消せなくても止めない。"""
    now = time.time()
    try:
        names = os.listdir(root)
    except OSError:
        return
    kept = []
    for name in names:
        p = root / name
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if name.endswith(".lock") and _VC_KEY.fullmatch(name[:-5]) and stat.S_ISREG(st.st_mode):
            # 使い終えた鍵の錠（venv が無く、 使った時から古い物）も消す。 錠を取れたときだけ
            if name[:-5] != keep and not os.path.lexists(root / name[:-5]) and now - st.st_mtime > VENV_CACHE_TTL:
                _vc_try_remove(root, name[:-5], lock_too=True)
            continue
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            continue
        if name.startswith((_VC_TMP, _VC_OLD)):
            if now - st.st_mtime > VENV_CACHE_TTL:
                _rmtree(p)
            continue
        if not _VC_KEY.fullmatch(name) or name == keep:
            continue
        try:
            built = json.loads((p / "meta.json").read_text(encoding="utf-8")).get("built")
        except (OSError, ValueError, AttributeError):
            built = None
        try:
            used = os.stat(root / f"{name}.lock").st_mtime
        except OSError:
            used = built if isinstance(built, (int, float)) else st.st_mtime
        if not isinstance(built, (int, float)) or now - built > VENV_CACHE_TTL:
            _vc_try_remove(root, name)
        else:
            kept.append((used, name))
    for _used, name in sorted(kept, reverse=True)[max(0, VENV_CACHE_KEEP - 1):]:
        _vc_try_remove(root, name)


def _vc_try_remove(root: Path, name: str, lock_too: bool = False) -> None:
    """錠を待たずに取れたときだけ消す（ほかの job が写している・作っている物は消さない）。 lock_too なら錠のファイルも消す
    （venv が無い鍵だけ。 消した錠を前に開いていた job がいても、 写すときに一覧と照らすので、 違う物は使わない）。"""
    try:
        fd = _vc_lock(root, name)
    except OSError:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _vc_remove_dir(root, name)
        if lock_too:
            os.unlink(root / f"{name}.lock")
    except OSError:
        pass
    finally:
        os.close(fd)


def _vc_make_venv(interp: str):
    """作る途中の置き場に、 job と同じ形（`<interp> -m venv`）で venv を作る関数。"""
    def make(venv: Path, fh, limits: list) -> bool:
        return _vc_run([interp, "-m", "venv", str(venv)], fh, None, None, limits)
    return make


def _vc_base(vc: dict, interp: str, dst: Path, fh, limits: list, count: bool = True) -> bool:
    """setup-python の段の venv を、 cache の元の venv（Python ごと）から写す。 写せたら真（偽なら呼ぶ側が今までどおり作る）。"""
    ident = _vc_ident(interp)
    if ident is None:
        fh.write("venv の cache: interpreter を見分けられないので使いません\n".encode())
        if count:
            _vc_count("base_unused")
        return False
    make = _vc_make_venv(interp)
    got = _vc_obtain(vc, _vc_key("base", ident), lambda venv: make(venv, fh, limits), dst, fh, limits,
                     {"kind": "base", "python": ident["info"][0]})
    if count:
        _vc_count(f"base_{got}")
    return got != "fallback" and dst.is_dir()


def _vc_seed(vc: dict, vstate: dict, text: str, senv: dict, cwd: Path, ws: Path, jobdir: Path, fh,
             limits: list) -> None:
    """setup-python の後の最初の run の段の、 先頭の決まった形の `pip install` の行を入れた venv を、 cache から job の
    venv へ写す（無ければ作る）。 段の命令はそのまま流す（入っている物は pip が確かめる）。 使えないときは、 job の
    venv を元の形（setup-python の後のまま）にして、 今までどおり段の中で入れる。"""
    lines = _vc_install_lines(text)
    if not lines:
        _vc_count("deps_none")
        return
    venv, interp = vstate["venv"], vstate["interp"]

    def skip(why: str) -> None:
        fh.write(f"venv の cache: 使いません（{why}）。 今までどおり段の中で入れます\n".encode("utf-8", "backslashreplace"))
        _vc_count("deps_unused")

    for words in lines:
        found = shutil.which(words[0], path=senv.get("PATH", ""))
        if not found or Path(found).parent != venv / "bin":
            return skip(f"行の {words[0]} が job の venv の物ではありません")
    try:
        cwd_rel = os.path.relpath(cwd, ws)
    except ValueError:
        return skip("作業の dir が作業の場所の外です")
    if cwd_rel.split(os.sep)[0] == "..":
        return skip("作業の dir が作業の場所の外です")
    files = _vc_files(lines, cwd, ws)
    if files is None:
        return skip("-r・-c が読むファイルが、 決まった形〔作業の場所の中の、 名前と版の指定だけの物〕ではありません")
    ident = _vc_ident(interp)
    if ident is None:
        return skip("interpreter を見分けられません")
    key = _vc_key("deps", ident, lines, files, Path(cwd_rel).as_posix(), _vc_env(senv, jobdir))
    fh.write(f"venv の cache: 先頭の install の行 {len(lines)}・読むファイル {len(files)}（鍵 {key[:12]}）\n".encode())
    make_venv = _vc_make_venv(interp)
    bin_now = str(venv / "bin")

    def make(stage: Path) -> bool:
        if not make_venv(stage, fh, limits):
            return False
        path = senv.get("PATH", "")
        path = str(stage / "bin") + (path[len(bin_now):] if path.startswith(bin_now) else os.pathsep + path)
        benv = dict(senv, PATH=path, VIRTUAL_ENV=str(stage), pythonLocation=str(stage))
        for words in lines:
            if not _vc_run([str(stage / "bin" / words[0]), *words[1:]], fh, benv, cwd, limits):
                return False
        return True

    _rmtree(venv)
    got = _vc_obtain(vc, key, make, venv, fh, limits, {"kind": "deps", "python": ident["info"][0], "lines": lines,
                                                        "files": files, "cwd": Path(cwd_rel).as_posix()})
    _vc_count(f"deps_{got}")
    if not venv.is_dir() and not _STOP.is_set():    # 写せなかった。 setup-python の後の形に戻す（今までどおり段の中で入れる）
        if not _vc_base(vc, interp, venv, fh, limits, count=False):
            p = subprocess.run([interp, "-m", "venv", str(venv)], capture_output=True, text=True)
            fh.write(f"venv の cache: setup-python の後の形に作り直しました（{interp} -m venv）\n{p.stdout}{p.stderr}"
                     .encode("utf-8", "backslashreplace"))


def _vc_summary() -> str:
    """この検査で cache をどう使ったかの 1 行（記録の行には入れない）。"""
    with _VC_LOCK:
        s = dict(_VC_STATS)

    def part(k: str) -> str:
        return (f"写した {s.get(k + '_hit', 0)}・作った {s.get(k + '_built', 0) + s.get(k + '_rebuilt', 0)}"
                f"（古い・壊れていて作り直した {s.get(k + '_rebuilt', 0)}）・使えず job の中で作った "
                f"{s.get(k + '_fallback', 0) + s.get(k + '_unused', 0)}")
    return (f"venv の cache（#600）: 元の venv は {part('base')}。 依存を入れた venv は {part('deps')}・先頭に決まった形の"
            f" install の行が無い段 {s.get('deps_none', 0)}")


# ------------------------------------------------------------------ 約束の配布物（#648）
class ContractError(Exception):
    """約束の配布物を照らせない（入れずに落とす。 飛ばして PASS にしない）。 文には束の置き場の道を入れない（案件のフォルダの
    名前が入る。 出すのは Core・タグ・束の中の道・SHA256SUMS の sha256 の頭だけ）。"""


def _dist(name: str) -> str:
    """配布物の名前の正規化（PEP 503。 開発の venv の道具の normalize と同じ）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def _wheelhouse(a: argparse.Namespace) -> "Path | None":
    """束の置き場（#648）。 `--wheelhouse` で渡した物、 無ければ、 検査する clone が案件のフォルダの直下に在るときの
    `<案件のフォルダ>/wheelhouse`（clone の隣の `wheelhouse/` が dir のとき。 無ければ None）。 道は出力に出さない。"""
    if a.wheelhouse:
        return Path(a.wheelhouse)
    near = a.target.parent / "wheelhouse"
    return near if near.is_dir() else None


def _contract_choice(text: "str | None") -> list:
    """head の versions.yaml の、 約束の配布物の在る版（CONTRACT_SINCE から）を選んだ外観検査の Core の
    [(鍵, タグ, commit, sha256sums_sha256)]（撮像側を先に）。 未選択と、 前の版を選んだ Core は入れない。 選んだ Core の
    tag・commit の形が違う・約束の配布物の在る版なのに sha256sums_sha256 が無いときは止める（決定 58-4-a。 版の記録の照らしも
    同じ値を求める）。"""
    if text is None:
        raise ContractError("head に versions.yaml がありません（選んだ Core が分かりません）")
    try:
        d = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError, TypeError, RecursionError):
        raise ContractError("head の versions.yaml を読めません") from None
    if not isinstance(d, dict):
        raise ContractError("head の versions.yaml を読めません")
    out = []
    for key in CONTRACT_CORES:
        node = d.get(key)
        if not isinstance(node, dict) or (node.get("tag") is None and node.get("commit") is None):
            continue
        tag, commit = node.get("tag"), node.get("commit")
        m = _CONTRACT_TAG.fullmatch(tag) if isinstance(tag, str) else None
        if m is None or not (isinstance(commit, str) and _HEX40.fullmatch(commit)):
            raise ContractError(f"versions.yaml の {key} の tag・commit の形が違います")
        if tuple(int(x) for x in m.groups()) < CONTRACT_SINCE:
            continue
        sums = node.get("sha256sums_sha256")
        if not (isinstance(sums, str) and _HEX64.fullmatch(sums)):
            raise ContractError(f"versions.yaml の {key} に sha256sums_sha256（64 桁の小文字の 16 進）がありません（{tag} は"
                                f"約束の配布物の在る版。 束の SHA256SUMS と照らす錨なので、 Core の記録 releases/{tag}.json から写す）")
        out.append((key, tag, commit, sums))
    return out


def _contract_open(root: str, rel: str, what: str) -> int:
    """束（root はリンクをたどった道）の中の普通のファイル rel を、 読むだけで開いた fd。 束の外・リンク・リンクを通る道・普通の
    ファイルでない物は断る。"""
    path = os.path.join(root, rel)
    if os.path.realpath(path) != os.path.normpath(path):
        raise ContractError(f"{what}の {_show(rel)} が、 リンクか、 リンクを通る道です")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        raise ContractError(f"{what}の {_show(rel)} を読めません（{_show(e.strerror or type(e).__name__)}）") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ContractError(f"{what}の {_show(rel)} が普通のファイルではありません")
    return fd


def _contract_read(root: str, rel: str, what: str) -> bytes:
    """束の中の小さなファイル（CONTRACT_TEXT_MAX まで）の中身。"""
    fd = _contract_open(root, rel, what)
    with os.fdopen(fd, "rb") as f:
        data = f.read(CONTRACT_TEXT_MAX + 1)
    if len(data) > CONTRACT_TEXT_MAX:
        raise ContractError(f"{what}の {_show(rel)} が大きすぎます")
    return data


def _contract_sums(data: bytes, what: str) -> dict:
    """SHA256SUMS の {束の中の道: sha256}。 どの行も `<64 桁>  <道>` の形で、 道は束の中の相対の道（絶対の道・`..`・`.`・空の
    段・載らない物〔CONTRACT_UNLISTED〕・重なりを断る。 開発の venv の道具の bundle_sums と同じ形）。"""
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise ContractError(f"{what}の SHA256SUMS を読めません") from None
    out: dict = {}
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        m = _SUMS_LINE.fullmatch(line)
        rel = m.group(2) if m else ""
        steps = rel.split("/")
        if (not m or rel.startswith("/") or ".." in steps or "." in steps or "" in steps or rel in CONTRACT_UNLISTED
                or rel in out):
            raise ContractError(f"{what}の SHA256SUMS の {n} 行目の形が違います")
        out[rel] = m.group(1)
    return out


def _contract_deps(root: str, sums: dict, own: str, what: str) -> list:
    """撮像側の束の Web の venv の lock（CONTRACT_DEPS_LOCK。 SHA256SUMS で照らす）から、 撮像側自身の行（own）を除いた全部の
    依存の [(名前, 版, 束の中の wheel の道)]（決定 58-3-a）。 どの行も `名前==版 --hash=sha256:…` の形で、 撮像側自身の行が
    1 つだけあること。 形の違う行・2 度出る名前・ほかの Core の配布物の行（判定側の約束の配布物 CONTRACT_SHARED のほか。
    その行は _contract_house が判定側の束の物と照らす。 #692）は止める。 wheel は、 行の hash と同じ sha256 で
    SHA256SUMS に載った束の `wheelhouse/` の物がちょうど 1 つで、 名前と版が行と同じこと。"""
    if CONTRACT_DEPS_LOCK not in sums:
        raise ContractError(f"{what}の SHA256SUMS に {CONTRACT_DEPS_LOCK} が載っていません")
    data = _contract_read(root, CONTRACT_DEPS_LOCK, what)
    if hashlib.sha256(data).hexdigest() != sums[CONTRACT_DEPS_LOCK]:
        raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} の sha256 が SHA256SUMS と違います")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} を読めません") from None
    cores = {name for _repo, _place, *names in CONTRACT_CORES.values() for name in names}
    by_sha: dict = {}
    for rel, sha in sums.items():
        if rel.startswith(CONTRACT_WHEELS + "/") and rel.count("/") == 1 and rel.endswith(".whl"):
            by_sha.setdefault(sha, []).append(rel)
    out, seen, owns = [], set(), 0
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _LOCK_LINE.fullmatch(line)
        if not m:
            raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} の {n} 行目の形が違います（`名前==版 --hash=sha256:…` でない）")
        dist, ver = _dist(m.group(1)), m.group(2)
        if dist in seen:
            raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} に {dist} が 2 度あります")
        seen.add(dist)
        if dist == own:
            owns += 1
            continue
        if dist in cores and dist != CONTRACT_SHARED:
            raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} の {n} 行目は Core の配布物 {dist} です")
        hits = sorted({rel for h in re.findall(r"sha256:([0-9a-f]{64})", m.group(3)) for rel in by_sha.get(h, ())})
        if len(hits) != 1:
            raise ContractError(f"{what}の {CONTRACT_WHEELS}/ に、 {CONTRACT_DEPS_LOCK} の {dist}=={ver} の hash の wheel が"
                                f"{'ありません' if not hits else ' 2 つ以上あります'}")
        wm = _WHEEL_NAME.fullmatch(hits[0].split("/", 1)[1])
        if wm is None or _dist(wm.group(1)) != dist or wm.group(2) != ver:
            raise ContractError(f"{what}の {_show(hits[0])} の名前か版が、 {CONTRACT_DEPS_LOCK} の {dist}=={ver} と違います")
        out.append((dist, ver, hits[0]))
    if owns != 1:
        raise ContractError(f"{what}の {CONTRACT_DEPS_LOCK} に、 撮像側自身（{own}）の行がありません")
    return out


def _contract_copy(root: str, rel: str, dest: Path, want: str, what: str) -> None:
    """束の中の rel を dest に新しく写し、 写したバイトの sha256 が want（SHA256SUMS の値）と同じことを照らす（照らした物と
    渡す物を同じバイトにする）。 違えば写した物を消して止める。"""
    fd = _contract_open(root, rel, what)
    h = hashlib.sha256()
    try:
        out = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    except OSError as e:
        os.close(fd)
        raise ContractError(f"{what}の {_show(rel)} を job の置き場に写せません（{_show(e.strerror or type(e).__name__)}）") from None
    try:
        with os.fdopen(fd, "rb") as src, os.fdopen(out, "wb") as dst:
            for chunk in iter(lambda: src.read(1 << 20), b""):
                h.update(chunk)
                dst.write(chunk)
    except OSError as e:
        dest.unlink(missing_ok=True)
        raise ContractError(f"{what}の {_show(rel)} を写せません（{_show(e.strerror or type(e).__name__)}）") from None
    if h.hexdigest() != want:
        dest.unlink(missing_ok=True)
        raise ContractError(f"{what}の {_show(rel)} の sha256 が SHA256SUMS と違います")


def _contract_house(text: "str | None", wheelhouse: "Path | None", python: "str | None", dest: Path) -> dict:
    """約束の配布物と依存を照らし、 照らした物だけを dest（job の置き場の中）に写して、 hash つきの lock（CONTRACT_LOCK）を
    書く（#648）。 錨は head の versions.yaml の sha256sums_sha256 で、 束の SHA256SUMS → 約束の配布物の wheel・撮像側の
    Web の lock・依存の wheel の順にたどる。 release.json の tag・commit（versions.yaml と同じ）・sha256sums_sha256・
    contract.wheel_sha256（SHA256SUMS と同じ）・build.python（job の Python と同じ。 決定 58-5-a）は食い違いの照らしに使う。
    撮像側の束の Web の lock の判定側の約束の配布物（CONTRACT_SHARED）の行は、 選んだ判定側の束の約束の配布物と同じ版・sha256 の
    ときだけ受け、 1 つだけ写す（#692）。
    読むのは `<wheelhouse>/<Core の置き場>/<タグ>/` の下だけ。 照らせない・束が無い・値が無いときは ContractError（入れずに
    落とす）。 返すのは出力と記録に出す物（Core・タグ・SHA256SUMS の sha256 の頭・依存の数・Python）。"""
    chosen = _contract_choice(text)
    if not chosen:
        raise ContractError(f"versions.yaml が選んだ Core に、 約束の配布物の在る版（v{'.'.join(map(str, CONTRACT_SINCE))} から）"
                            "がありません（製品の job〔再利用 workflow の入力 run-product-tests〕は、 その版を選んでから有効にする）")
    if CONTRACT_DEPS_CORE not in [c[0] for c in chosen]:
        raise ContractError(f"撮像側（{CONTRACT_DEPS_CORE}）に約束の配布物の在る版を選んでいないので、 依存の組（撮像側の束の"
                            f" {CONTRACT_DEPS_LOCK}）を決められません")
    if wheelhouse is None:
        raise ContractError("Product Release の束の置き場がありません（正本の検査の道具の --wheelhouse で、 利用者の承認を受けた"
                            "案件のフォルダの wheelhouse/ を渡すか、 検査する clone を案件のフォルダの直下に置いて流す）")
    if not re.fullmatch(r"[0-9]+\.[0-9]+", python or ""):
        raise ContractError("製品の job の Python の版（setup-python）が分かりません")
    files: dict = {}            # 写す先の名前 → (束, 束の中の道, sha256, 文に出す名前)
    lines, shown = [], []
    shared: dict = {}           # 判定側の約束の配布物（CONTRACT_SHARED）: どこの物か → (版, sha256)。 #692
    for key, tag, commit, want in chosen:
        repo, place, own, contract = CONTRACT_CORES[key]
        what = f"{repo} {tag} の束"
        bundle = wheelhouse / place / tag
        if not bundle.is_dir():
            raise ContractError(f"{what}が置き場にありません（wheelhouse の {place}/{tag}/）")
        root = os.path.realpath(bundle)
        data = _contract_read(root, "SHA256SUMS", what)
        digest = hashlib.sha256(data).hexdigest()
        if digest != want:
            raise ContractError(f"{what}の SHA256SUMS の sha256（{digest[:12]}）が、 versions.yaml の sha256sums_sha256"
                                f"（{want[:12]}）と違います")
        sums = _contract_sums(data, what)
        try:
            rec = json.loads(_contract_read(root, "release.json", what).decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            rec = None
        if not isinstance(rec, dict):
            raise ContractError(f"{what}の release.json を読めません")
        if rec.get("tag") != tag or rec.get("commit") != commit:
            raise ContractError(f"{what}の release.json の tag・commit が versions.yaml と違います")
        if rec.get("sha256sums_sha256") not in (None, digest):
            raise ContractError(f"{what}の release.json の sha256sums_sha256 が SHA256SUMS と違います")
        build = rec.get("build")
        bp = build.get("python") if isinstance(build, dict) else None
        pm = _PY_RECORD.fullmatch(bp) if isinstance(bp, str) else None
        if pm is None:
            raise ContractError(f"{what}の release.json に build.python（X.Y.Z）がありません（製品の job の Python と照らせません）")
        if f"{pm.group(1)}.{pm.group(2)}" != python:
            raise ContractError(f"{what}は Python {pm.group(1)}.{pm.group(2)} で組んだ物で、 製品の job の Python {python} と"
                                "違います（再利用 workflow の入力 product-python-version を、 選んだ束の build.python と同じ版にする）")
        c = rec.get("contract")
        wheel = c.get("wheel") if isinstance(c, dict) else None
        wm = _WHEEL_NAME.fullmatch(wheel) if isinstance(wheel, str) else None
        if wm is None:
            raise ContractError(f"{what}の release.json に約束の配布物（contract.wheel）がありません")
        rel = f"{CONTRACT_DIR}/{wheel}"
        if rel not in sums:
            raise ContractError(f"{what}の SHA256SUMS に {_show(rel)} が載っていません")
        if c.get("wheel_sha256") != sums[rel]:
            raise ContractError(f"{what}の release.json の contract.wheel_sha256 が SHA256SUMS と違います")
        if _dist(wm.group(1)) != contract or wm.group(2) != tag[1:]:
            raise ContractError(f"{what}の約束の配布物が {contract}=={tag[1:]} ではありません")
        picked = [(contract, tag[1:], rel)]
        if key == CONTRACT_DEPS_CORE:
            picked += _contract_deps(root, sums, own, what)
        for dist, ver, path in picked:
            name = path.rsplit("/", 1)[1]
            if dist == CONTRACT_SHARED:
                shared["own" if path == rel else "deps"] = (ver, sums[path])
            if name in files and files[name][2] != sums[path]:
                raise ContractError(f"写す wheel の名前 {_show(name)} が 2 つの物に当たります")
            files.setdefault(name, (root, path, sums[path], what))
            lines.append(f"{dist}=={ver} --hash=sha256:{sums[path]}")
        shown.append((repo, tag, digest[:12]))
    # 撮像側の束の Web の lock の判定側の約束の配布物は、 選んだ判定側の束の約束の配布物と同じ物だけを受ける（#692）
    if "deps" in shared and shared["deps"] != shared.get("own"):
        raise ContractError(f"撮像側の束の {CONTRACT_DEPS_LOCK} の {CONTRACT_SHARED}=={shared['deps'][0]} が、 "
                            + ("選んだ判定側の束の約束の配布物と版か sha256 が違います" if "own" in shared else
                               "判定側の約束の配布物の在る版を選んでいないので照らせません")
                            + "（撮像側と判定側の組合せを確かめる）")
    _job_dir(dest)
    for name, (root, path, sha, what) in sorted(files.items()):
        _contract_copy(root, path, dest / name, sha, what)
    fd = os.open(dest / CONTRACT_LOCK, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("# 正本の検査の道具が、 versions.yaml の sha256sums_sha256 から照らして書いた（MirumeAI/.github#648。 手で直さない）\n"
                + "".join(f"{line}\n" for line in sorted(set(lines))))
    return {"cores": shown, "deps": len(files) - len(shown), "python": python}


def _contract_note(got: dict) -> str:
    """記録の行と出力に出す、 照らした約束の配布物（Core・タグ・SHA256SUMS の sha256 の頭だけ。 道は出さない）。"""
    return "約束の配布物 " + "／".join(f"{repo} {tag} SHA256SUMS {head}" for repo, tag, head in got["cores"])


def _contract_step(job: dict, a: argparse.Namespace, jobdir: Path, logdir: Path, env: dict) -> tuple:
    """製品の job の段の前に、 約束の配布物と依存を照らして job の置き場（`job-NN/contract/`）に写し、 置き場の道を job の
    環境変数（CONTRACT_ENV）1 つで渡す（#648）。 (段の結果〔番号 0〕, 照らした物か None)。 照らせなければ段は failed で、
    job の後の段は流れない（`if: always()` などの段のほか）。"""
    r = {"n": 0, "name": "約束の配布物と依存を照らして job の置き場に写す（正本の検査の道具。 #648）", "result": "failed",
         "secs": 0.0, "ran": 0, "skipped_tests": 0}
    t0 = time.monotonic()
    got = None
    try:
        p = subprocess.run(["git", "-C", str(a.target), "cat-file", "blob", f"{a.head_sha}:versions.yaml"],
                           capture_output=True)
        text = p.stdout.decode("utf-8", "replace") if p.returncode == 0 else None
        got = _contract_house(text, getattr(a, "wheelhouse_dir", None), _job_python(job), jobdir / CONTRACT_DIR)
        env[CONTRACT_ENV] = str(jobdir / CONTRACT_DIR)
        r["result"] = "ok"
        r["detail"] = f"{_contract_note(got)}・依存 {got['deps']} 個（撮像側の束の {CONTRACT_DEPS_LOCK}）・Python {got['python']}"
    except ContractError as e:
        r["detail"] = f"照らせないので入れません: {e}"
    except OSError as e:                # 読み書きの思わぬ誤り。 文に道を入れない（束の置き場の道が入りうる）
        r["detail"] = f"照らせないので入れません: 読み書きできません（{_show(e.strerror or type(e).__name__)}）"
    r["secs"] = round(time.monotonic() - t0, 1)
    (logdir / "00.log").write_text(r["detail"] + "\n", encoding="utf-8")
    return r, got


def _run_job(job: dict, ctx_base: dict, a: argparse.Namespace, jobdir: Path, logdir: Path,
             pythons: dict, real_cache: Path, thread_env: dict | None = None) -> dict:
    spec = job["spec"]
    ws, home, temp = jobdir / "ws", jobdir / "home", jobdir / "temp"
    # job の置き場は、 流す人の umask と上のフォルダの setgid によらず 755 で作る（#527）
    for d in (jobdir, ws, home, temp):
        _job_dir(d)
    files = {k: temp / k.lower() for k in ("GITHUB_ENV", "GITHUB_PATH", "GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY")}
    for p in files.values():
        p.write_text("")
    event = temp / "event.json"
    event.write_text(json.dumps({"pull_request": ctx_base["github"]["event"]["pull_request"]}))
    env = _base_env(real_cache)
    # job を流し始めたときの枠の様子で決めた絞り（#365）。 下の workflow・job の env に同じ名前があれば、 そちらを使う
    env.update(a.thread_env if thread_env is None else thread_env)
    env.update({"HOME": str(home), "TMPDIR": str(temp), "RUNNER_TEMP": str(temp),
                "GITHUB_WORKSPACE": str(ws), "GITHUB_EVENT_NAME": EVENT,
                "GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY": ctx_base["github"]["repository"],
                "GITHUB_SHA": a.head_sha, "GITHUB_BASE_REF": ctx_base["github"]["base_ref"],
                "GITHUB_HEAD_REF": a.head_ref, **{k: str(v) for k, v in files.items()}})
    # 機械の混み具合の測りのファイル。 段の中の子（変異の確かめの仕組みの行ごとの上限・試験の中の上限）が、 job と段の
    # 上限と同じ倍で延ばすのに読む（#607）。 外から受け継いだ値は通さない（_base_env）
    if getattr(a.meter, "path", None) is not None:
        env[LOAD_ENV] = str(a.meter.path)
    ctx = json.loads(json.dumps(ctx_base))
    ctx["github"]["workspace"] = str(ws)
    ctx["runner"]["temp"] = str(temp)
    ctx["inputs"] = job["inputs"]
    defined = {}                    # env の文脈（workflow・job・段に書いたもの）
    for src in (job["workflow_env"], spec.get("env") or {}):
        for k, v in src.items():
            defined[k] = _subst(str(v), Expr({**ctx, "env": defined}))
    env.update(defined)
    # job の時間の上限は、 job のスレッドが流し始めた時から数える（枠と needs を待った時間は数えない）。 機械が混んで
    # いる間は延ばす（#598）
    job_limit = _Limit(a.meter, float(spec.get("timeout-minutes") or 360) * 60, "job")
    status, results = "success", []
    # 正本の再利用 workflow の製品の job は、 段の前に約束の配布物と依存を照らして job の置き場に写し、 置き場の道を渡す（#648）。
    # 照らせなければ入れずに落とす（後の段は、 落ちた後と同じく `if: always()` などの段だけが流れる）
    contract = None
    if job.get("contract"):
        first, contract = _contract_step(job, a, jobdir, logdir, env)
        results.append(first)
        if contract is None:
            status = "failure"
    vstate: dict = {}               # job の venv の様子（venv の cache。 setup-python の後に run の段がまだ流れていないか。 #600）
    for i, step in enumerate(spec["steps"], 1):
        name = step.get("name") or step.get("uses") or str(step.get("run", "")).strip().splitlines()[0][:60]
        r = {"n": i, "name": name, "result": "skipped", "secs": 0.0, "ran": 0, "skipped_tests": 0}
        results.append(r)
        senv_def = {k: _subst(str(v), Expr({**ctx, "env": defined}, status))
                    for k, v in (step.get("env") or {}).items()}
        ex = Expr({**ctx, "env": {**defined, **senv_def}}, status)
        if not _cond(step.get("if"), ex):
            continue
        t0 = time.monotonic()
        log = logdir / f"{i:02d}.log"
        limits = [job_limit]
        if step.get("timeout-minutes") and not step.get("uses"):
            limits.append(_Limit(a.meter, float(step["timeout-minutes"]) * 60, "段"))
        try:
            ok = _run_step(step, ex, {**env, **senv_def}, ws, temp, log, a, pythons, jobdir, env, limits, vstate)
        except RuntimeError as e:
            log.write_text(f"{e}\n", encoding="utf-8")
            ok = False
        r["secs"] = round(time.monotonic() - t0, 1)
        if len(limits) > 1:
            r["time_limit"] = limits[1].record(r["secs"])    # 段の上限と、 延ばした倍と根拠（#598）
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        r["ran"], r["skipped_tests"] = _counts(text)
        if ok:
            r["result"] = "ok"
            _apply_github_files(env, defined, files)
        elif step.get("continue-on-error") is True:
            r["result"] = "failed（続けた）"
        else:
            r["result"] = "timeout" if job_limit.left() <= 0 or "時間の上限" in text else "failed"
            status = "failure"
    # job の上限と、 延ばした倍と根拠。 job を始めるまで待った秒（needs と枠。 上限に数えない）も残す（#598）
    return {"status": status, "steps": results, "time_limit": job_limit.record(time.monotonic() - job_limit.t0),
            "waited": round(max(0.0, job_limit.t0 - a.meter.started), 1), "contract": contract}


def _run_step(step, ex, senv, ws, temp, log, a, pythons, jobdir, env, limits, vstate: "dict | None" = None) -> bool:
    """段を 1 つ流す。 limits は job の上限と、 段に書いてあれば段の上限（`_Limit`。 機械が混んでいる間は延ばす。 #598）。
    vstate は job の venv の様子（venv の cache。 #600）。 cache の venv を写す・作る時間も、 同じ limits で数える。"""
    uses = step.get("uses")
    vc = getattr(a, "venv_cache", None)     # venv の cache（#600。 None なら今までどおり作る）
    if vstate is None:
        vstate = {}
    with_ = {k: _subst(str(v), ex) for k, v in (step.get("with") or {}).items()}
    if uses:
        action = uses.split("@")[0]
        if action == "actions/checkout":
            dest = _inside(ws, with_.get("path") or "")
            if with_.get("repository") == CANONICAL_SLUG:
                _clone(a.canonical, a.canonical_sha, dest, "https://github.com/MirumeAI/.github.git")
            else:
                _clone(a.target, a.head_sha, dest, a.origin_url)
            log.write_text(f"checkout → {dest}\n", encoding="utf-8")
            return True
        # actions/setup-python: workflow の版の新しい venv を作り、 以後の段の PATH の先頭に置く。 venv の cache を使う
        # ときは、 Python ごとの元の venv（`-m venv` で作った物）を写す（#600。 写せなければ今までどおり作る）
        ver = with_["python-version"]
        venv = jobdir / f"venv-{ver}"
        copied = False
        if vc is not None:
            with open(log, "wb") as fh:
                fh.write(f"setup-python {ver}: {pythons[ver]} → {venv}\n".encode("utf-8", "backslashreplace"))
                copied = _vc_base(vc, pythons[ver], venv, fh, limits)
        if not copied:
            p = subprocess.run([pythons[ver], "-m", "venv", str(venv)], capture_output=True, text=True)
            head = log.read_text(encoding="utf-8", errors="replace") if vc is not None else ""
            log.write_text(head or f"setup-python {ver}: {pythons[ver]} → {venv}\n", encoding="utf-8")
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"{p.stdout}{p.stderr}")
            if p.returncode:
                return False
        env["PATH"] = str(venv / "bin") + os.pathsep + env["PATH"]
        env["VIRTUAL_ENV"] = str(venv)
        env["pythonLocation"] = str(venv)
        # 次に流れる run の段までは、 venv は setup-python の後のまま（その段の先頭の install の行を cache から入れられる）
        vstate.update(venv=venv, interp=pythons[ver], pristine=True)
        return True
    text = _subst(str(step["run"]), ex)
    script = temp / f"step-{log.stem}.sh"
    script.write_text(text, encoding="utf-8")
    shell = step.get("shell")
    # GitHub と同じ: 書かないときは bash -e、 bash と書いたときは pipefail も
    cmd = (["sh", "-e", str(script)] if shell == "sh"
           else ["bash", "--noprofile", "--norc", "-eo", "pipefail", str(script)] if shell == "bash"
           else ["bash", "-e", str(script)])
    cwd = _inside(ws, _subst(step["working-directory"], ex)) if step.get("working-directory") else ws
    if limits[0].left() <= 0:
        log.write_text(f"job の時間の上限（{limits[0].describe()}）を過ぎました\n", encoding="utf-8")
        return False
    with open(log, "wb") as fh:
        if vstate.pop("pristine", False) and vc is not None:
            # setup-python の後の最初の run の段: 先頭の決まった形の install の行を入れた venv を cache から写す（#600）。
            # 写す時間も段の時間に数える（今までどおり、 段の中で入れる時間と同じ上限の中。 上限は段と同じく、 機械が
            # 混んでいる間は延ばして数える。 #598）
            _vc_seed(vc, vstate, text, senv, cwd, ws, jobdir, fh, limits)
            fh.flush()
            over = min(limits, key=lambda lim: lim.left())
            if over.left() <= 0:
                fh.write(f"時間の上限（{over.describe()}）を過ぎました\n".encode())
                return False
        if vstate.get("venv") is not None:
            # 試験の venv に、 kill(-1) にあたる合図（流した利用者の全部の処理に届く）を断る守りを置き直す（#667。 cache から
            # 写した venv にも段ごとに効かせる）
            _kill_guard_module().place(vstate["venv"])
        proc = _start(cmd, cwd=str(cwd), env=senv, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if proc is None:
            fh.write("止めたので流しません\n".encode())
            return False
        try:
            rc, over = _wait_step(proc, a.meter, limits)
            if over is not None:
                _kill_group(proc.pid)
                proc.wait()
                fh.write(f"\n時間の上限（{over.describe()}）を過ぎたので止めました\n".encode())
                return False
        finally:
            _kill_group(proc.pid)
            with _LOCK:
                _GROUPS.discard(proc.pid)
    return rc == 0


def _python_map(wanted: set, given: list) -> dict:
    out = {}
    for g in given:
        if "=" not in g:
            raise Unsupported(f"--python は 版=道 の形で渡してください: {g}")
        v, p = g.split("=", 1)
        out[v] = p
    for v in sorted(wanted):
        p = out.get(v) or shutil.which(f"python{v}")
        if not p:
            raise Unsupported(f"Python {v} が見つかりません。 python{v} を PATH に置くか、 --python {v}=<道> で渡してください")
        got = subprocess.run([p, "-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
                             capture_output=True, text=True).stdout.strip()
        if got != v:
            raise Unsupported(f"{p} は Python {got or '?'} で、 {v} ではありません")
        out[v] = p
    return out


def _order(jobs: list) -> list:
    done, out, pending = set(), [], list(jobs)
    while pending:
        progressed = False
        for j in list(pending):
            if all((j["workflow"], n) in done for n in j["needs"]):
                out.append(j)
                done.add((j["workflow"], j["name"]))
                pending.remove(j)
                progressed = True
        if not progressed:
            raise Unsupported("needs が輪になっています")
    return out


def _rmtree(path: Path) -> None:
    def force(func, p, _exc):
        if not os.path.islink(p):
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=force)
    else:
        shutil.rmtree(path, onerror=force)


def _head_ref(target: Path, head: str, head_sha: str) -> str:
    """GITHUB_HEAD_REF に入れる、 PR の元の枝の名前。 分からなければ空でない仮の名前。"""
    names = [head] if head != "HEAD" else []
    names.append("HEAD")
    for name in names:
        full = _git(target, "rev-parse", "--symbolic-full-name", name, check=False)
        if full.startswith("refs/heads/"):
            return full[len("refs/heads/"):]
        if full.startswith("refs/remotes/") and full.count("/") >= 3:
            return full.split("/", 3)[3]
        if name == head:
            break
    return f"pr-{head_sha[:12]}"


# ------------------------------------------------------------------ 変異の確かめを絞る（#514）
class MutationScope:
    """変異の確かめの流し方。 narrowed が False なら、 workflow の段のまま全部を流す（why が理由）。"""

    def __init__(self, why: str, narrowed: bool = False, picked: int = 0, total: int = 0, tables: list | None = None,
                 skipped_jobs: int = 0):
        self.why, self.narrowed, self.picked, self.total = why, narrowed, picked, total
        self.tables = tables or []          # [(表の file, 全部の行の数, {行の番号: 理由}, 行)]
        self.skipped_jobs = skipped_jobs

    def note(self) -> str:
        """記録の行に入れる形（門の記録の道具 `gate_record.MUTATIONS` が読む）。"""
        return f"変異 選んだ {self.picked} 行／全 {self.total} 行" if self.narrowed else "変異 全部"

    def summary(self) -> dict:
        return {"all": not self.narrowed, "why": self.why, "picked": self.picked, "total": self.total}


def _kill_guard_module():
    """試験の venv に置く `kill(-1)` を断る守り（`kill_guard.py`。 この道具と同じ置き場。 #667）。"""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import kill_guard
    return kill_guard


def _scope_module():
    """変異の行の選び方の道具（`scoped_check.py`。 この道具と同じ置き場）。 選ぶときだけ読み込む（その道具が、 この道具を
    読み込むので、 頭では読み込まない）。"""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import scoped_check
    return scoped_check


def _strict_mutation(line: str, sc) -> tuple | None:
    """書き換えられる変異の行なら (python の言葉, 表の種類, 置き場)。 `python <置き場>/mutation_check.py`（`--part K/N` か
    `--part=K/N` だけを足せる）と `python <置き場>/mutation_engine.py self` の形だけを受ける（前の環境変数・python の引数・
    ほかの引数・式・つないだ命令は受けない。 受けない形は全部を流す）。"""
    got = sc.parse_line(line)
    if got["kind"] != "mutation" or "${{" in line:
        return None
    try:
        toks = shlex.split(line, comments=True)
    except ValueError:
        return None
    if len(toks) < 2 or not sc._PY.match(toks[0]):
        return None
    name, args = Path(toks[1]).name, toks[2:]
    if got["table"] == "self":
        ok = name == "mutation_engine.py" and args == ["self"]
    else:
        ok = name == "mutation_check.py" and (
            not args or (len(args) == 2 and args[0] == "--part" and re.fullmatch(_PART, args[1]) is not None)
            or (len(args) == 1 and re.fullmatch("--part=" + _PART, args[0]) is not None))
    return (toks[0], got["table"], got["dir"]) if ok else None


def _job_python(j: dict) -> str | None:
    """job の setup-python の版（無ければ None）。"""
    ver = None
    for s in j["spec"]["steps"]:
        if str(s.get("uses", "")).split("@")[0] == "actions/setup-python":
            ver = _subst(str(s["with"]["python-version"]), Expr({"inputs": j["inputs"], "env": {}}))
    return ver


def _mutation_lines(jobs: list, sc) -> tuple:
    """job の段の変異の行（書き換えられる物）と、 書き換えられない理由。 (行の並び, 理由の並び)。
    行は {job, step（段の番号）, line（段の run の中の行の番号）, indent, py, kind, dir, ver}。"""
    found, bad = [], []
    for j in jobs:
        where = f"{_show(j['workflow'])} の job {_show(j['name'])}"
        for si, s in enumerate(j["spec"]["steps"]):
            if "run" not in s:
                continue
            text = str(s["run"])
            want = [ln for ln in sc.logical_lines(text) if sc.parse_line(ln)["kind"] == "mutation"]
            if not want:
                continue
            if j.get("called"):
                bad.append(f"{where} の段 {si + 1}（再利用 workflow の中）")
                continue
            if s.get("working-directory"):
                bad.append(f"{where} の段 {si + 1}（working-directory）")
                continue
            hits, cont = [], False
            for pi, raw in enumerate(text.split("\n")):
                was, cont = cont, raw.endswith("\\")       # 行の継ぎ（`scoped_check.logical_lines` と同じ読み）
                if was or cont:
                    continue
                got = _strict_mutation(raw.strip(), sc)
                if got:
                    hits.append({"job": j, "step": si, "line": pi, "indent": raw[:len(raw) - len(raw.lstrip())],
                                 "py": got[0], "kind": got[1], "dir": got[2], "ver": _job_python(j)})
            if len(hits) != len(want):
                bad.append(f"{where} の段 {si + 1}（書き換えられない形の変異の行）")
                continue
            found += hits
    return found, bad


def _only_mutations(j: dict, sc) -> bool:
    """job の段の命令が、 install の行と変異の行だけか（渡す行が無ければ、 job ごと流さなくてよい）。"""
    for s in j["spec"]["steps"]:
        if "run" in s and any(sc.parse_line(ln)["kind"] not in ("install", "mutation")
                              for ln in sc.logical_lines(str(s["run"]))):
            return False
    return True


def _shares(sc, rows: list, picked, lines: int) -> list:
    """選んだ行を、 変異の行（lines 個）ごとの組に分ける。 組の数は、 元の分け方の 1 つの変異の行の行の数（表の全部の行 ÷
    変異の行の数）を超えない最も少ない数（変異の job は 1 つごとに clone・venv・install の行で 20 秒ほどかかるので、 少しの
    行を多くの job に散らすと、 機械を無駄に使う。 1 つの組の行は、 元の 1 つの job の行より多くしない）。 同じ検査の行は
    同じ組にまとめる（`scoped_check.split_rows`）。 長さ lines の並び（行を渡さない変異の行は空）。"""
    per = max(1, len(rows) // max(1, lines))
    parts = sc.split_rows(rows, sorted(picked), min(lines, max(1, -(-len(picked) // per)))) if picked else []
    return [parts[k] if k < len(parts) else [] for k in range(lines)]


def _select_mutations(a: argparse.Namespace, plan: Plan, changed: list, merge_base: str, base_branch: str,
                      work: Path, real_cache: Path, pythons: dict) -> MutationScope:
    """変異の確かめの流し方を決め、 絞るときは job の段を書き換える（#514）。 決められないときは全部を流す。"""
    if a.all_mutations:
        return MutationScope("--all-mutations")
    if base_branch != "main":
        return MutationScope(f"基準が main でない（{_show(base_branch)}）")
    if merge_base == a.head_sha or a.head_ref == "main":
        return MutationScope("head が main の commit。 main の全部の検査")
    try:
        return _narrow(a, plan, changed, merge_base, base_branch, work, real_cache, pythons)
    except Exception as e:      # 選ぶ途中の思わぬ誤りでは絞らない（全部を流す）
        return MutationScope(f"選ぶ途中で止まった（{type(e).__name__}: {_show(str(e).splitlines()[0] if str(e) else '')}）")


def _narrow(a, plan, changed, merge_base, base_branch, work, real_cache, pythons) -> MutationScope:
    sc = _scope_module()
    found, bad = _mutation_lines(plan.jobs, sc)
    if not found and not bad:
        return MutationScope("変異の表を流す段が無い")
    if bad:
        return MutationScope(f"変異の行を書き換えられない: {bad[0]}" + (f" ほか {len(bad) - 1}" if len(bad) > 1 else ""))
    stop = sc.unselectable(changed, sc.rev_reader(a.target, merge_base, a.head_sha))   # 版の数字の行だけの差は選べる（#599）
    if stop:
        shown = "・".join(f"{_show(p)}〔{w}〕" for p, w in stop[:3])
        return MutationScope(f"選べない変更がある: {shown}" + (f" ほか {len(stop) - 3}" if len(stop) > 3 else ""))
    sel = work / MUTATION_SELECT_DIR
    root = sel / "repo"
    _job_dir(sel)                       # job の置き場と同じく、 流す人の umask によらず 755 で作る（#527）
    _clone(a.target, a.head_sha, root, a.origin_url)
    files = set(sc.tree_files(root))
    version = sorted(plan.pythons)[0] if plan.pythons else f"{sys.version_info[0]}.{sys.version_info[1]}"
    if any(p.startswith(sc.WORKFLOWS) for p in changed):
        try:
            base_plan = plan_for(a.target, merge_base, a.canonical, a.canonical_sha, base_branch, changed,
                                 a.target_slug)
        except Unsupported as e:
            return MutationScope(f"基準の版の workflow を読めない（{_show(e)}）")
        got, _tests = sc.workflow_change(root, changed, plan, base_plan, files, version)
        if got:
            return MutationScope(f"workflow の変更が試験の行のほかに及ぶ: {_show(got[0][0])}〔{got[0][1]}〕")
    for d in ("home", "temp"):
        _job_dir(sel / d)
    env = dict(_base_env(real_cache), HOME=str(sel / "home"), TMPDIR=str(sel / "temp"), PYTHONDONTWRITEBYTECODE="1")
    tables, canon_root = {}, None
    for kind, d in sorted({(x["kind"], x["dir"]) for x in found}):
        table_file = f"{d}/mutation_check.py" if kind == "core" else f"{d}/mutation_engine.py"
        if table_file not in files:
            return MutationScope(f"変異の表 {_show(table_file)} が無い")
        tenv = dict(env)
        if f"{d}/mutation_engine.py" not in files:
            if not sc.reads_canonical((root / table_file).read_text(encoding="utf-8", errors="replace")):
                return MutationScope(f"変異の表 {_show(table_file)} が、 仕組みを分ける前の形")
            if canon_root is None:      # 写しを持たない Core の表は、 段と同じく正本の新しい clone の仕組みを読む
                canon_root = sel / "dot-github"
                _clone(a.canonical, a.canonical_sha, canon_root, "https://github.com/MirumeAI/.github.git")
            tenv[sc.DOT_GITHUB] = str(canon_root)
        ver = next((x["ver"] for x in found if (x["kind"], x["dir"]) == (kind, d) and x["ver"]), None)
        py = pythons.get(ver) or sys.executable
        try:
            rows = sc.dump_rows(py, root, kind, d, tenv)
        except (sc.Stop, subprocess.TimeoutExpired) as e:
            return MutationScope(f"変異の表 {_show(table_file)} を読めない（{_show(str(e).splitlines()[0])}）")
        before = None                   # 表の file を変えていなければ、 足した・直した行は無い
        if table_file in changed:
            before = sc.base_rows(py, root, merge_base, kind, d, tenv)
            if before is None:
                return MutationScope(f"表 {_show(table_file)} を変えたのに、 基準の版の表を読めない")
        tables[(kind, d)] = (table_file, rows, sc.select_rows(rows, before, set(changed), files))
    # 選んだ行を、 同じ表を流す変異の行に分ける（同じ検査の行をまとめる。 どの行もちょうど 1 度。 組の数は `_shares`）
    rows_dir = work / MUTATION_ROWS_DIR
    _job_dir(rows_dir)
    helper = rows_dir / "run_selected.py"
    helper.write_text(RUN_SELECTED, encoding="utf-8")
    texts: dict = {}                    # (id(job), 段の番号) → 書き換えた行の並び
    given: dict = {}                    # id(job) → 渡した行の数
    for (kind, d), (table_file, rows, picked) in tables.items():
        mine = [x for x in found if (x["kind"], x["dir"]) == (kind, d)]
        shares = _shares(sc, rows, picked, len(mine))
        if sorted(i for s in shares for i in s) != sorted(picked):
            return MutationScope(f"選んだ行を分けられない（{_show(table_file)}）")
        for x, share in zip(mine, shares):
            spec_file = rows_dir / f"rows-{len(list(rows_dir.glob('rows-*.json'))) + 1:03d}.json"
            spec_file.write_text(json.dumps({"dir": d, "kind": kind, "total": len(rows), "picked": len(picked),
                                             "rows": [[i, rows[i]] for i in share]}, ensure_ascii=False),
                                 encoding="utf-8")
            key = (id(x["job"]), x["step"])
            if key not in texts:
                texts[key] = str(x["job"]["spec"]["steps"][x["step"]]["run"]).split("\n")
            texts[key][x["line"]] = f"{x['indent']}{x['py']} {shlex.quote(str(helper))} {shlex.quote(str(spec_file))}"
            given[id(x["job"])] = given.get(id(x["job"]), 0) + len(share)
    skipped = 0
    for j in plan.jobs:
        steps = [dict(s, run="\n".join(texts[(id(j), si)])) if (id(j), si) in texts else s
                 for si, s in enumerate(j["spec"]["steps"])]
        if any((id(j), si) in texts for si in range(len(steps))):
            if not given.get(id(j)) and _only_mutations(j, sc):
                j["mutation_skip"] = True
                skipped += 1
            j["spec"] = dict(j["spec"], steps=steps)
    picked_n = sum(len(p) for _f, _r, p in tables.values())
    total_n = sum(len(r) for _f, r, _p in tables.values())
    return MutationScope("Pull Request の差から選んだ", narrowed=True, picked=picked_n, total=total_n,
                         tables=[(f, len(r), p, r) for f, r, p in tables.values()], skipped_jobs=skipped)


def _show_scope(scope: MutationScope) -> None:
    if not scope.narrowed:
        print(f"変異の確かめ: 全部を流します（{scope.why}）", flush=True)
        return
    print(f"変異の確かめ: Pull Request の差から選んだ行だけを流します（選んだ {scope.picked} 行／全 {scope.total} 行。"
          f" 選び方は scripts/ci/scoped_check.py と同じ。 渡す行の無い変異の job {scope.skipped_jobs} は流さない。"
          " 選び漏れは main の 1 日 1 回の全部の検査〔--all-mutations〕が見る。 #514）")
    for table_file, total, picked, rows in scope.tables:
        print(f"  表 {_show(table_file)}: 全部 {total} 行・選んだ行 {len(picked)}")
        for i in sorted(picked)[:MUTATION_SHOW]:
            print(f"    行 {i + 1}: {_show(rows[i][0])[:120]}（{_show('・'.join(picked[i]))[:160]}）")
        if len(picked) > MUTATION_SHOW:
            print(f"    ほか {len(picked) - MUTATION_SHOW} 行")
    sys.stdout.flush()


# ------------------------------------------------------------------ main
def main(argv: list | None = None) -> int:
    """捕まえていない誤りも、 traceback で落とさず、 行を崩さない 1 行で止める（#121）。 PASS の記録の行は出さない。
    job を流し始める前なら流せない（終了コード 2。 何も流していない）。 流し始めた後なら FAIL（1）とし、
    落ちた job を「流せない」に隠さない。"""
    state = {"running": False}
    try:
        return _main(argv, state)
    except Exception as e:
        # 例外の文に URL の資格情報（://user:pass@）があっても出さない（host の前の最後の @ まで。
        # git は最初の @ で区切るので、 それより広く伏せる）
        text = re.sub(r"://[^/\s]*@", "://***@", str(e))
        why = f"{type(e).__name__}: {_show(text)}"
        if state["running"]:
            print(f"\n結果: FAIL（job を流し始めた後に道具の中の誤りで止めました: {why}）")
            return 1
        print(f"流せません（道具の中の誤り）: {why}", file=sys.stderr)
        return 2
    finally:
        _release_lock(state)            # どの終わり方でも外す（process が終われば OS も外す。 #219）
        if "umask_before" in state:     # job の umask にしたなら、 流す人の umask に戻す（#527）
            os.umask(state.pop("umask_before"))


def _main(argv: list | None, state: dict) -> int:
    ap = argparse.ArgumentParser(description="merge の前提の検査を、 PR で動く workflow と同じ段で手元で流す")
    ap.add_argument("repo", help="検査する Repository の clone（作業ツリーの未 commit の変更は入らない）")
    ap.add_argument("--head", default="HEAD", help="検査する commit（既定 HEAD。 merge する PR の head）")
    ap.add_argument("--base", default="origin/main", help="比べる基準（paths の判定と BASE_SHA。 既定 origin/main）")
    ap.add_argument("--canonical", default=str(HERE.parents[1]), help="正本（MirumeAI/.github）の clone")
    ap.add_argument("--canonical-ref", default=None,
                    help="正本の道具と再利用 workflow を取る ref（既定は、 ほかの Repository の検査では正本の clone の origin/main の"
                         " 固定の印の commit、 MirumeAI/.github 自身の検査では origin/main。 渡すと固定の外で、 記録は門に使えない。 #605）")
    ap.add_argument("--python", action="append", default=[], metavar="版=道",
                    help="workflow の Python の版の interpreter（既定は PATH の python<版>）")
    ap.add_argument("--work", help="clone・venv・仮の HOME を置く空の場所（既定は利用者の cache の下の mirumeai/w/<番号>。"
                    " 番号は空いているいちばん小さい数を作って取り、 道が "
                    f"{WORK_PATH_MAX} バイト〔その下で試験が作る Unix ソケットの道が上限 {SOCKET_PATH_MAX} バイトに収まる長さ〕を"
                    "超えるときは何も流さずに止める。 渡した道は、 無ければ本人だけが読める形〔700〕で作り"
                    "〔足りない上のフォルダも〕、 既にある場所は、 この利用者の空の dir で、 グループと others の権限が無いときだけ使う）")
    ap.add_argument("--wheelhouse", metavar="道",
                    help="製品の job（正本の再利用 workflow の product）に入れる約束の配布物と依存を取る、 Product Release の束の置き場"
                         "（案件のフォルダの wheelhouse/。 読むだけ。 #648）。 既定は、 検査する clone が案件のフォルダの直下に在るときの"
                         " <案件のフォルダ>/wheelhouse（clone の隣の wheelhouse/ が dir のとき）。 道は出力と記録に出さない")
    ap.add_argument("--nice", type=int, default=DEFAULT_NICE, metavar="N",
                    help=f"道具と段の process の nice の値を N にして、 優先度を下げて流す（既定 {DEFAULT_NICE}。 0 から {NICE_MAX}。"
                         " 今の値が N 以上なら変えない〔優先度は上げない〕。 0 なら下げない）")
    ap.add_argument("--jobs", type=int, default=None, metavar="N",
                    help=f"needs を満たした job を同時に流す数の上限（既定は使える CPU の数 − {SPARE_CPUS} と 空きメモリ ÷ "
                         f"{JOB_MEMORY / 1024 ** 3:g} GiB の小さい方。 1 なら 1 つずつ。 実際に流すのは、 同じ利用者の検査〔MIRUME_SHARED_DIR を渡せば機械の全部の利用者の検査〕で分け合う枠のうち持っている数まで）")
    ap.add_argument("--no-wait", action="store_true",
                    help="同じ Repository の別の検査が流れている・枠が空いていなければ、 待たずに止める（終了コード 2）")
    ap.add_argument("--wait-limit", type=int, default=None, metavar="秒",
                    help="ほかの検査を待つ時間の上限（同じ Repository・順番・枠の 3 つの待ちの合計。 1 以上の整数）。 超えたら"
                         " 何も流さずに止める（終了コード 2）。 既定は上限なし。 --no-wait と一緒なら --no-wait が先（待たずに止める）")
    ap.add_argument("--all-mutations", action="store_true",
                    help="変異の確かめを絞らずに、 表の全部の行を流す（main の全部の検査。 既定では Pull Request の head の検査は"
                         " 変えた所に関わる行に絞る。 #514）")
    ap.add_argument("--list", action="store_true", help="流す workflow・job・段を出すだけ")
    ap.add_argument("--keep", action="store_true", help="clone・venv・仮の HOME を消さずに残す")
    ap.add_argument("--no-venv-cache", action="store_true",
                    help="venv の cache（利用者の cache の下の mirumeai/rv-venvs/）を使わず、 job ごとに venv を作って入れる（#600）")
    a = ap.parse_args(argv)
    a.venv_cache = None
    with _VC_LOCK:
        _VC_STATS.clear()
    if a.work:
        a.work = os.path.abspath(a.work)  # 段は clone の中で流すので、 相対の道は今の dir から決めておく
    if a.wheelhouse:
        # 束の置き場（#648）。 渡した道は出力に出さない（案件のフォルダの名前が入る）。 --list でも止める
        a.wheelhouse = os.path.abspath(a.wheelhouse)
        if not os.path.isdir(a.wheelhouse):
            print("流せません: --wheelhouse に渡した置き場が dir ではありません（道は出しません）", file=sys.stderr)
            return 2
    _STOP.clear()
    if a.jobs is not None and a.jobs < 1:
        print("流せません: --jobs は 1 以上にしてください", file=sys.stderr)
        return 2
    if a.wait_limit is not None and a.wait_limit < 1:
        print("流せません: --wait-limit は 1 以上（秒）にしてください", file=sys.stderr)    # --list でも止める（#413）
        return 2
    if not 0 <= a.nice <= NICE_MAX:     # 優先度は上げない（負の値は受けない）。 --list でも止める（#415）
        print(f"流せません: --nice は 0 から {NICE_MAX} の整数にしてください（優先度は上げません）", file=sys.stderr)
        return 2
    try:
        _slot_total()                   # 枠の数の環境変数が使えないときは、 --list でも 1 行で止める（#365）
        state["wait_report"] = _wait_report()          # 待つ間の知らせの間隔の環境変数も同じ（#413）
    except OSError as e:
        print(f"流せません: {_show(e)}", file=sys.stderr)
        return 2
    state["wait_limit"] = a.wait_limit  # 3 つの待ちの合計の上限（None は上限なし。 `_waiting`。 #413）
    # 優先度は、 スレッドと段の process を作る前に下げる（受け継がせる。 #415）。 道具用の venv で流し直すときも、
    # 「この値にする」の形なので重ねて下がらない
    try:
        a.nice_before, a.nice_now = _lower_priority(a.nice)
    except OSError as e:
        print(f"流せません: 優先度を下げられません（{_show(e.strerror or e)}。 下げずに流すときは --nice 0）",
              file=sys.stderr)
        return 2
    # 道具用の venv で流し直した process は、 流し直す前に下げた値を受け取って出す（#415 の Reviewer A の MINOR 1）
    inherited = _nice_before_bootstrap(a.nice_now)
    if inherited is not None:
        a.nice_before = inherited
    _bootstrap_yaml(a.nice_before)
    # 正本の ref を決める。 固定の印の commit の道具で流すときは、 ここでその道具で流し直す（優先度を下げ、 道具用の venv で
    # 流し直した後。 流し直した道具は、 同じ Python で、 下げる前の nice の値を受け取って出す。 #605）
    try:
        _resolve_canonical(a, argv)
    except Unsupported as e:
        print(f"流せません: {_show(e)}", file=sys.stderr)
        return 2
    try:
        a.target = Path(_git(Path(a.repo), "rev-parse", "--show-toplevel"))
        a.head_sha = _git(a.target, "rev-parse", "--verify", f"{a.head}^{{commit}}")
        base_sha = _git(a.target, "rev-parse", "--verify", f"{a.base}^{{commit}}")
        a.canonical = Path(_git(Path(a.canonical), "rev-parse", "--show-toplevel"))
        a.canonical_sha = _git(a.canonical, "rev-parse", "--verify", f"{a.canonical_ref}^{{commit}}")
    except Unsupported as e:
        print(f"流せません: {_show(e)}（基準の ref が無いときは、 先に git fetch してください）", file=sys.stderr)
        return 2
    a.target_slug, a.origin_url = _slug(a.target)
    a.wheelhouse_dir = _wheelhouse(a)       # 製品の job に入れる約束の配布物の束の置き場（#648。 無ければ None）
    a.head_ref = _head_ref(a.target, a.head, a.head_sha)
    merge_base = _git(a.target, "merge-base", base_sha, a.head_sha, check=False)
    if not merge_base:
        print(f"流せません: {a.base} と head に共通の祖先がありません", file=sys.stderr)
        return 2
    changed = _git_paths(a.target, "diff", "--no-renames", "--name-only", merge_base, a.head_sha)
    base_branch = re.sub(r"^(?:refs/remotes/)?origin/", "", a.base)
    has_base = merge_base == base_sha
    tool_blob = _blob_sha(Path(__file__).resolve().read_bytes())
    canon_blob = _git(a.canonical, "rev-parse", f"{a.canonical_sha}:{TOOL_REL}", check=False)
    # 変異の行の選び方の道具も、 正本と同じときだけ「正本と同じ」（選び方が検査の結果に効く。 #514）
    scope_path = HERE / Path(SCOPE_REL).name
    scope_same = scope_path.is_file() and _blob_sha(scope_path.read_bytes()) == _git(
        a.canonical, "rev-parse", f"{a.canonical_sha}:{SCOPE_REL}", check=False)
    tool_same = tool_blob == canon_blob and scope_same
    tool_note = f"道具 {tool_blob[:12]}（{'正本と同じ' if tool_same else '正本と違う'}）"
    base_note = f"基準 {a.base} {base_sha[:12]} を含む: {'はい' if has_base else 'いいえ'}"
    canon_note = f"正本の道具 {CANONICAL_SLUG} {a.canonical_label} {a.canonical_sha[:12]}"     # 固定なら「固定」（#605）
    # github.head_ref は入れない（手元では分からない値を、 違う値で評価しない）
    probe = {"github": {"workspace": "", "event_name": EVENT, "sha": a.head_sha, "base_ref": base_branch,
                        "repository": a.target_slug, "repository_owner": a.target_slug.split("/")[0],
                        "event": {"pull_request": {"base": {"sha": base_sha, "ref": base_branch},
                                                   "head": {"sha": a.head_sha}}}},
             "runner": {"os": "Linux", "temp": ""}}
    try:
        plan = plan_for(a.target, a.head_sha, a.canonical, a.canonical_sha, base_branch, changed, a.target_slug)
        if not plan.jobs:
            why = "、 ".join(f"{w}（{r}）" for w, r in plan.skipped) or "workflow がありません"
            raise Unsupported(f"pull_request で動く workflow がありません（PASS とは言えません）。 対象外: {why}")
        jobs = _order(plan.jobs)
        _precheck(jobs, probe)
        pythons = {} if a.list else _python_map(plan.pythons, a.python)
    except Unsupported as e:
        # 止まるときの文にも workflow のファイル名・job の名前が入る（行を崩しうる字を escape する。 #77）
        print(f"流せません: {_show(e)}", file=sys.stderr)
        return 2

    print(f"===== Required Verification: {a.target_slug}")
    print(f"head: {a.head_sha}（{base_note}）")
    print(f"{canon_note}・{tool_note}")
    print(f"変更のファイル: {len(changed)}（merge-base {merge_base[:12]}）")

    def decide_jobs() -> None:
        """同時に流す job の数を決める。 **流すときは、 順番のロックを取った後に決める**（ほかの検査の終わりを待つ間に、
        空きメモリが変わる。 #219）。"""
        if a.jobs is None:
            # この機械に合わせて決める（#219）。 決めた数と根拠を出す（記録の行には出さない）
            a.jobs, why = _default_jobs(len(jobs))
            print(f"同時に流す job の数: {a.jobs}（--jobs の既定。 {why}。 plan の job {len(jobs)}）")
        if a.jobs > 1 and any("concurrency" in j["spec"] for j in jobs):
            # GitHub は同じ組（concurrency）の job を同時に流さない。 組を照らさずに、 全部を 1 つずつ流す（#149 の B）
            a.jobs = 1
            print("注意: job ごとの concurrency があるので、 job を 1 つずつ流します")

    def thread_env_for(others: int) -> tuple:
        """計算の部品のスレッドの絞り。 ほかの検査が使っている枠（others）を除いた CPU を、 同時に流す job で分ける
        （#358）。 同時に流すのは枠の数まで（--jobs が枠の数より大きくても）。 (env, 同時に流す数, job ごとの数)。"""
        together = min(a.jobs, len(jobs), _slot_total())
        if together > 1 or others:
            per_job = max(1, (_cpus() - others) // together)
            return {name: str(per_job) for name in THREAD_ENV}, together, per_job
        return {}, together, None

    def decide_threads(others: int = 0) -> None:
        a.thread_others = others
        a.thread_env, together, per_job = thread_env_for(others)
        if per_job is not None:
            print(f"job を同時に {together} つまで流すので、 計算の部品のスレッドを job ごとに {per_job} に絞ります")

    if not has_base:
        print(f"注意: head は {a.base} の先を含みません。 GitHub の pull_request は main と合わせた commit で流すので、"
              " merge の前に main を取り込んで流し直してください")
    for wf, why in plan.skipped:
        print(f"対象外: {_show(wf)}（{_show(why)}）")
    if not scope_same:
        print(f"注意: 変異の行の選び方の道具（{SCOPE_REL}）が、 正本の {_show(a.canonical_label)} と違います（記録の行は「正本と違う」）")
    if any(j.get("contract") and j["inputs"].get(CONTRACT_INPUT) is True for j in jobs):
        # 製品の job を有効にした呼び手だけに出す（#648。 有効にしていない呼び手の出力は変えない）。 束の置き場の道は出さない
        where = ("--wheelhouse で渡した物" if a.wheelhouse else
                 "検査する clone の隣の wheelhouse/" if a.wheelhouse_dir is not None else "無し（製品の job は落ちます）")
        print(f"約束の配布物: 製品の job の段の前に、 versions.yaml が選んだ Core の Product Release の束を sha256sums_sha256 から"
              f"照らし、 照らした物だけを job の置き場に写して {CONTRACT_ENV} で渡します（束の置き場: {where}。 道は出しません。 #648）")
    if a.list:
        decide_jobs()                   # 今の機械で決めた数を出す（流すときは、 ロックを取った後に決め直す）
        decide_threads()
        for j in jobs:
            print(f"  {_show(j['workflow'])} の job {_show(j['name'])}: 段 {len(j['spec']['steps'])}"
                  + (f"・needs {', '.join(_show(n) for n in j['needs'])}" if j["needs"] else "")
                  + ("・段の前に約束の配布物を照らして渡す（#648）" if j.get("contract") else ""))
        print("変異の確かめ: 流すときに、 Pull Request の差から行を選ぶか全部を流すかを決めます（--list では選びません。 #514）")
        return 0

    if a.nice_now != a.nice_before:
        print(f"優先度を下げて流します: nice {a.nice_before} → {a.nice_now}（--nice {a.nice}。 段の process も同じ。"
              " 下げないときは --nice 0）")
    else:
        print(f"優先度: nice {a.nice_now}（変えません。 --nice {a.nice}）")
    print(f"時間の上限: 機械が混んでいる間は、 job と段の上限（timeout-minutes）を延ばして数えます（{STRETCH_MAX:g} 倍まで。"
          f" 流している間の load average ÷ CPU の数と、 段と同じ nice の値で測る CPU の待ちの大きい方。 #598）。"
          f" 段の中の変異の確かめの行ごとの上限も同じ倍で延ばします（測りを段に {LOAD_ENV} で渡す。 #607）")
    # 既にある作業の場所は、 ロックを待つ前に照らして早く止める（ロックの後でも、 作るときに照らし直す。 _claim_work）
    if a.work and os.path.lexists(a.work):
        problem = _work_problem(Path(a.work))
        if problem:
            print(f"流せません: --work の {_show(a.work)} {problem}", file=sys.stderr)   # 行を崩す字は escape（#243）
            return 2
    # 既定の作業の場所（利用者の cache の下の mirumeai/w/<番号>）の置き場と道の長さも、 ロックを待つ前に照らす。
    # 作るのはロックの後（_claim_default_work。 そこでも照らし直す。 #415）
    work_root = None if a.work else _default_work_root()
    if work_root is not None:
        problem, notice = _default_work_check(work_root)
        if problem:
            print(f"流せません: 既定の作業の場所の置き場 {_show(work_root)} {problem}", file=sys.stderr)
            return 2
        if notice:
            print(notice)               # グループ・others（sticky）が書ける置き場は、 使って 1 行で知らせる
    # 同じ利用者の検査を重ねない（#219）。 待つ間の Ctrl-C・SIGTERM でも、 traceback を出さずに止まる
    stopped = {}

    def stop_waiting(signum, _frame):
        stopped["got"] = signum
        raise KeyboardInterrupt

    old_term, old_int = signal.signal(signal.SIGTERM, stop_waiting), signal.signal(signal.SIGINT, stop_waiting)
    try:
        info = {"repository": a.target_slug, "head": a.head_sha, "pid": os.getpid(),
                "started": time.strftime("%Y-%m-%d %H:%M:%S")}
        # 同じ Repository の検査は重ねない（試験が処理を印で数える Repository がある）。 次に順番のロックを取り、 同時に
        # 流す job の数を決めて、 その数の枠を取る。 枠を取ったら順番のロックを外す（ほかの Repository の検査は、
        # 空いた枠で同時に流れる。 #358）
        if not _take_lock(state, info, not a.no_wait, _repo_lock_path(a.target_slug), same_repo=True):
            return 2
        if not _take_queue(state, info, not a.no_wait):    # 来た順に取る（#365）
            return 2
        queue = state["locks"][-1]["fd"]
        # 枠は、 CPU で決まる上限（--jobs を渡したらその数）まで取る。 空きメモリでの絞りは、 枠を待ち終えた後に
        # 決める（待つ間に空きメモリが変わる。 #219）。 絞った分の枠は返す
        want = a.jobs if a.jobs is not None else max(1, _cpus() - SPARE_CPUS)
        first_ready = sum(1 for j in jobs if not j["needs"])     # needs を待つ job の分は取らない（#365）
        took = _take_slots(state, info, min(want, first_ready), wait=not a.no_wait)
        if took is None:
            return 2
        decide_jobs()
        got, total, others = took
        _shrink_slots(state, min(a.jobs, first_ready))   # 空きメモリで絞った分の枠は返す
        got = len(_held_slots(state))
        # 順番のロックを外す前に出す（後から来た検査は、 この行の後に枠を取る。 試験が順を照らす）
        print(f"{_share_label()}: {got} を取った（枠 {total}・ほかの検査が使っている枠 {others}{_users_note(state)}。"
              f" 同時に流す数 {min(a.jobs, len(jobs), total)} まで、 空いた枠を足す）", flush=True)
        _drop(state, queue)
        decide_threads(others)
    except KeyboardInterrupt:
        print("\n止めました（job を流す前。 何も流していません）", file=sys.stderr)
        return 128 + stopped.get("got", signal.SIGINT)
    except OSError as e:
        print(f"流せません: {'同じ利用者の' if _shared_root() is None else ''}検査の錠を取れません（{_show(e.strerror or e)}。"
              f" 置き場は{_lock_place_words()}）", file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)
    if a.work:
        work = Path(a.work)
        problem = _claim_work(work)
        if problem:
            print(f"流せません: --work の {_show(a.work)} {problem}", file=sys.stderr)   # 行を崩す字は escape（#243）
            return 2
    else:
        work, problem = _claim_default_work(work_root)
        if problem:
            print(f"流せません: 既定の作業の場所の置き場 {_show(work_root)} {problem}", file=sys.stderr)
            return 2
    # job の umask を決める（#527）。 job のスレッドと段の process（変異の行を選ぶ処理も）を作る前に、 道具の process の
    # umask にする（受け継がせる）。 作業の場所と錠は、 それより前に流す人の umask によらない権限で作り終えている
    a.umask_before, a.umask_now = _set_umask(JOB_UMASK)
    state["umask_before"] = a.umask_before          # main が終わるときに戻す
    if a.umask_now != a.umask_before:
        print(f"umask: job と段の process は {a.umask_now:03o} で流します（流した人の shell の {a.umask_before:03o} は"
              f" 受け継ぎません。 job の clone の置き場・仮の HOME・一時の場所は {JOB_DIR_MODE:o}）", flush=True)
    else:
        print(f"umask: {a.umask_now:03o}（流した人の shell と同じ。 job と段の process も同じ。 job の clone の置き場・"
              f"仮の HOME・一時の場所は {JOB_DIR_MODE:o}）", flush=True)
    # venv の cache（#600）。 使えないときも止めずに、 今までどおり job ごとに作る（記録の行には出さない）
    if a.no_venv_cache:
        print("venv の cache: 使いません（--no-venv-cache）。 job ごとに作ります", flush=True)
    else:
        a.venv_cache, line = _vc_open()
        print(line, flush=True)
    logs = work / "logs"
    real_cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    done_jobs, outcome, blocks = {}, {}, {}
    caller_ok = {}                              # 呼ぶ側の条件の評価（呼ぶ job ごとに 1 度だけ。 #360）
    t_all = time.monotonic()
    state["running"] = True             # ここから先の思わぬ誤りは FAIL（main）
    signals = {}

    def ignored(_signum, _frame):
        """止め始めた後の合図は、 何もしない（SIG_IGN に替えると、 替える間に届いた合図で Python が
        「race condition」の traceback を出す）。"""

    def hold() -> None:
        signal.signal(signal.SIGTERM, ignored)
        signal.signal(signal.SIGINT, ignored)

    def interrupted(signum, _frame):
        hold()                          # 次の合図で、 止めるのと消すのを途中でやめない
        signals["got"] = signum
        raise KeyboardInterrupt

    old_term, old_int = signal.signal(signal.SIGTERM, interrupted), signal.signal(signal.SIGINT, interrupted)
    shown = [0]
    sys.stdout.flush()                  # 見出しを先に書き出す（出力をファイルに向けたときも、 終わりまで空にしない）

    def show_ready() -> None:
        """終わった job の結果を、 plan の順に出す（前の job を出し終えたものから）。"""
        while shown[0] < len(jobs) and shown[0] + 1 in blocks:
            shown[0] += 1
            print(blocks.pop(shown[0]), flush=True)

    try:
        # 変異の確かめを、 Pull Request の差から選んだ行に絞るか（#514）。 止めたときは、 選ぶ置き場も job の物と消す
        scope = _select_mutations(a, plan, changed, merge_base, base_branch, work, real_cache, pythons)
        _show_scope(scope)
        if not a.keep and (work / MUTATION_SELECT_DIR).exists():
            _rmtree(work / MUTATION_SELECT_DIR)
        # 機械の混み具合を測り、 job と段の時間の上限を延ばす倍を決める（#598）。 job を流し始める時に作る
        # 測りは段ごとの記録の置き場に書き、 段の process に LOAD_ENV で道を渡す（段の中の上限も同じ倍で延ばす。 #607）
        a.meter = LoadMeter(_cpus(), path=logs / LOAD_FILE)
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            try:
                pending = dict(enumerate(jobs, 1))
                running = {}
                def ready() -> int:
                    """needs を満たして流せる job の数（needs を待つ job の分の枠は持たない。 #365）。"""
                    return sum(1 for j in pending.values() if all((j["workflow"], n) in outcome for n in j["needs"]))

                last_threads = [a.thread_env]
                last_others = [getattr(a, "thread_others", 0)]
                while pending or running:
                    if ready():                 # 空いた枠を足す（#358）
                        _grow_slots(state, info, min(a.jobs, ready() + len(running)))
                    limit = min(a.jobs, len(_held_slots(state)))    # 持っている枠の数まで（--jobs を渡しても）
                    progressed = True
                    while progressed and len(running) < limit:
                        progressed = False
                        for idx in sorted(pending):
                            if len(running) >= limit:
                                break
                            j = pending[idx]
                            if not all((j["workflow"], n) in outcome for n in j["needs"]):
                                continue
                            del pending[idx]
                            progressed = True
                            key = (j["workflow"], j["name"])
                            label = f"{_show(j['workflow'])} の job {_show(j['name'])}"
                            whys = {"success": "条件で流さない", "skipped": "前の job が流れなかったので流さない",
                                    "failure": "前の job が落ちたので流さない"}
                            if j.get("called"):
                                # 呼ぶ側の条件は、 呼ぶ側の needs で 1 度だけ評価する（中の job ごとに中の needs で
                                # 評価すると、 中の前の job が落ちた後の `if: always()` の job が流れない。 中の job の
                                # 暗黙の success() は、 呼ぶ側の needs を見ない。 どちらも MirumeAI/.github#374 で確かめた）
                                ck = (j["workflow"], j["caller"])
                                if ck not in caller_ok:
                                    cctx = _needs_ctx(j, outcome, "caller_needs_ctx")
                                    cstatus = _status_of(cctx)
                                    cex = Expr({**probe, **cctx, "inputs": {}, "env": {}}, cstatus)
                                    caller_ok[ck] = (_cond(j.get("caller_if"), cex), cstatus)
                                ok, cstatus = caller_ok[ck]
                                if not ok:
                                    outcome[key] = "skipped"
                                    blocks[idx] = f"\n{label}: {whys[cstatus]}（呼ぶ側の条件）"
                                    continue
                            jctx = {**probe, **_needs_ctx(j, outcome)}
                            status = _status_of(jctx)
                            ex = Expr({**jctx, "inputs": j["inputs"], "env": {}}, status)
                            run_it = _cond(j["spec"].get("if"), ex)
                            if not run_it:
                                outcome[key] = "skipped"
                                blocks[idx] = f"\n{label}: {whys[status]}"
                                continue
                            if j.get("mutation_skip"):
                                # 変異の確かめを絞り、 この job に渡す行が 0（段は install の行と変異の行だけ）。 流さずに
                                # 通った物とする（後の job の needs と、 まとめの job の判定は success を見る。 #514）
                                outcome[key] = "success"
                                blocks[idx] = (f"\n{label}: PASS（流さない。 変異の確かめを Pull Request の差から選んだ行に"
                                               "絞り、 この job に渡す行が 0。 #514）")
                                continue
                            jlog = logs / f"{idx:02d}-{Path(j['workflow']).stem}-{j['name'].replace('/', '-')}"
                            jlog.mkdir(parents=True)
                            # スレッドの絞りは、 この job を流し始めるときの枠の様子で決める（後から来た検査の分を
                            # 除く。 #365）
                            seen = _others_using(state)
                            if seen is not None:
                                last_others[0] = seen
                            tenv, together, per_job = thread_env_for(last_others[0])
                            if tenv != last_threads[0]:
                                print(f"job {_show(j['name'])} から、 計算の部品のスレッドを job ごとに"
                                      f" {per_job or '絞らず'}{'' if per_job is None else ' に絞ります'}"
                                      "（ほかの検査が使っている枠が変わった）", flush=True)
                                last_threads[0] = tenv
                            fut = pool.submit(_run_job, j, jctx, a, work / f"job-{idx:02d}", jlog, pythons, real_cache,
                                              tenv)
                            running[fut] = (idx, key, label, time.monotonic())
                    show_ready()
                    if not running:
                        if pending:
                            raise RuntimeError("流せる job がありません（needs が満たされない）")
                        break
                    # 枠を足せる検査は、 job の終わりを待つ間も、 空いた枠を見る
                    timeout = SLOT_POLL if ready() and len(running) < a.jobs else None
                    for fut in wait(running, timeout=timeout, return_when=FIRST_COMPLETED)[0]:
                        idx, key, label, t0 = running.pop(fut)
                        res = fut.result()
                        outcome[key] = res["status"]
                        done_jobs[idx] = (key, label, res)  # 鍵は元の名前（表示の見出しは escape して重なりうる）
                        verdict = "PASS" if res["status"] == "success" else "FAIL"
                        # 延ばす前の上限を超えて流した・時間の上限で止まった job と段は、 上限・延ばした倍・根拠を足す（#598）
                        lines = [f"\n{label}: {verdict}（{time.monotonic() - t0:.0f} 秒{_limit_note(res)}）"]
                        for r in res["steps"]:
                            tests = (f"・試験 {r['ran']}" + (f"（飛ばした {r['skipped_tests']}）"
                                                            if r["skipped_tests"] else "")
                                     if r["ran"] else "")
                            lines.append(f"  {r['n']:02d} {r['result']:<8} {_show(r['name'])}（{r['secs']} 秒{tests}）")
                            if r.get("detail"):     # 道具が流した段（約束の配布物。 #648）の中身と、 落とした理由
                                lines.append(f"     {_show(r['detail'])}")
                        blocks[idx] = "\n".join(lines)
                        if not a.keep:
                            _rmtree(work / f"job-{idx:02d}")
                    _shrink_slots(state, ready() + len(running))    # 余った枠を返す（#358。 needs を待つ job の分も。 #365）
                    show_ready()
            except BaseException:
                hold()                  # 後片付けの途中に届いた次の合図で、 止めるのと消すのを途中でやめない
                _stop_all()
                raise
    except KeyboardInterrupt:
        print("\n止めました", file=sys.stderr)
        return 128 + signals.get("got", signal.SIGINT)
    finally:
        hold()                          # 消し終えるまで、 合図で途中でやめない
        if not a.keep:
            for p in work.glob("job-*"):
                _rmtree(p)
        if not signals:                 # 止められたときは、 終わるまで次の合図を受けない
            signal.signal(signal.SIGTERM, old_term)
            signal.signal(signal.SIGINT, old_int)
    results = {key: (label, res) for key, label, res in (done_jobs[i] for i in sorted(done_jobs))}
    ran = [s for _, r in results.values() for s in r["steps"] if s["result"] != "skipped"]
    n_tests = sum(s["ran"] for s in ran)
    n_skip = sum(s["skipped_tests"] for s in ran)
    passed = all(v in ("success", "skipped") for v in outcome.values()) and bool(results)
    # 製品の job に照らして渡した約束の配布物（#648。 Core・タグ・SHA256SUMS の sha256 の頭だけ。 道は出さない）
    contracts: list = []                        # 撮像側を先に（照らした順）。 同じ物は 1 度
    for _, r in results.values():
        for c in (r.get("contract") or {}).get("cores", ()):
            if tuple(c) not in contracts:
                contracts.append(tuple(c))
    summary = {"repository": a.target_slug, "head": a.head_sha, "head_ref": a.head_ref,
               "base": base_sha, "merge_base": merge_base, "head_has_base": has_base,
               "canonical_ref": a.canonical_label, "canonical": a.canonical_sha,
               "tool_blob": tool_blob, "tool_same_as_canonical": tool_same, "mutations": scope.summary(),
               "passed": passed, "jobs": [{"label": label, **res} for label, res in results.values()],
               "skipped_workflows": plan.skipped,
               # job と段の process の umask と、 流した人の shell の umask（#527。 8 進の 3 桁）
               "umask": f"{a.umask_now:03o}", "caller_umask": f"{a.umask_before:03o}",
               "contract": [{"repository": r, "tag": t, "sha256sums": h} for r, t, h in contracts]}
    # 名前に孤立した surrogate があっても落ちずに書く（JSON の文字列の中で \udXXX の escape になる。 #121）
    logs.mkdir(parents=True, exist_ok=True)     # job が 1 つも流れないと、 置き場がまだ無い（#360）
    (logs / "summary.json").write_bytes(
        json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8", "backslashreplace"))
    wfs = len({j["workflow"] for j in jobs})
    # job の umask も記録の行に入れる（#527。 流した人の umask によらず同じ。 この項の無い記録は前の版の道具の物で、
    # 流した人の umask を job が受け継いでいる）
    # 製品の job に約束の配布物を渡したときは、 その Core・タグ・SHA256SUMS の sha256 の頭も入れる（#648。 umask の後）
    detail = (f"{a.target_slug} head {a.head_sha[:12]}・{base_note}・{canon_note}・{tool_note}・{scope.note()}・"
              f"umask {a.umask_now:03o}・"
              + (f"{_contract_note({'cores': contracts})}・" if contracts else "")
              + f"workflow {wfs}・job {len(results)}・段 {len(ran)}・試験 {n_tests} 件・"
              f"飛ばした試験 {n_skip} 件・{time.monotonic() - t_all:.0f} 秒")
    if a.venv_cache is not None:
        print(f"\n{_vc_summary()}")         # 記録の行には入れない（#600。 記録の行と門の記録の読み方は変えない）
    print()
    if passed:
        print(f"結果: PASS（{detail}）")
        print("記録の行（PR に書く）:")
        print(f"{RECORD_PASS}（{detail}）")
    else:
        failed = [f"{label} の段 {s['n']}" for label, r in results.values() for s in r["steps"]
                  if s["result"] in ("failed", "timeout")]
        if not results:                         # 全部の job が条件で流れなかった（#360）
            why = ("job が 1 つも流れませんでした（全部が条件で流れない）。 必須の検査を流していないので"
                   " PASS にしません")
        elif failed:
            why = f"落ちた段: {', '.join(failed)}"
        else:
            why = "前の job が落ちた"
        print(f"結果: FAIL（{detail}。 {why}）")
    print(f"段ごとの記録: {_show(logs)}")   # 道に行を崩す字があっても、 記録の行に似た行を作らない（#252）
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
