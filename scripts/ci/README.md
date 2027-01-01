# 共通の検査の道具（`scripts/ci/`）

MirumeAI の Repository が共通に使う検査と門の道具と、その試験（`test_*.py`・`test_*.sh`）の正本です。ここには、道具ごとに流し方と照らす物を書きます。引数と終了コードの細部は各道具の頭の説明と `--help`、決まり（Required Verification・Merge の門・人の判断が要る変更）の正本は development-docs の `02_github_workflow/pull_request_review.md` です。

- `scripts/ci/` の下は、門の記録の道具の守りの境（`gate_record.GUARD_DIRS`）です。変える Pull Request は、試験だけの変更でも merge の前に人の判断が要ります（既定の承認〔決定 64-1-a〕で済ませられる。`gate_record.py`・`test_gate_record.py` などの守りの網そのものは、名指しの人の承認。根の `CLAUDE.md` の「守りの境として扱う道具」）
- 正本の検査が読まない物は `gate_record.CANON_NOT_READ` に並べます。ここに無い物（多くの検査の道具とその試験）を変えて固定の印を上げると、ほかの Repository の正本の検査が流し直しになります（下の「正本の検査の道具の版の固定」）

## 道具の一覧

| 道具 | 役目 | 節 |
|---|---|---|
| `run_required_verification.py` | merge の前提の検査（Required Verification）を、PR で動く workflow と同じ段で手元で流す | merge の前の検査 |
| `canonical_pin.py` | 正本の検査の道具の版の固定の印（`scripts/ci/CANONICAL_PIN`）の形を決めて読む小さな部品 | 正本の検査の道具の版の固定 |
| `pin_precheck.py` | 固定の印を上げる前に、両 Core の `origin/main` を、新しい印の commit の決め打ちの検査で照らして合否を並べる | 固定の印を上げる前の確かめ |
| `scoped_check.py` | 変えた所に関わる試験と変異の行だけと、workflow の静的な照らし（ruff と `scripts/ci/` の照らしの行）を、正本の検査の前に手元で先に流す（Required Verification ではない） | 先に流す検査 |
| `rv_slot.py` | 手元の試験を正本の検査と同じ枠を取って流し、流れている正本の検査を数える | 手元の試験の枠 |
| `gate_record.py` | Reviewer への頼み・Merge の門の記録・merge の後の記録・PR の本文の記録の行・決定の記録を作る | 門の記録と頼みの文 |
| `merge_queue.py` | 承認済みの PR を、Repository ごとの 1 本の列で、取り込み・正本の検査・門の記録の文の用意まで進める | merge の列 |
| `kill_guard.py` | 正本の検査と先に流す検査が試験の venv に置く、`kill(-1)` にあたる合図を断る守り | 試験の venv の kill(-1) の守り |
| `copy_sync_check.py`・`sync_copies.py` | 各 Repository の写しが正本とずれていないかを照らす・写しを正本に合わせる PR をまとめて作る | 写しの照合と同期 |
| `guard_test_scope.py` | ガードの回帰テストを、呼び手に合わせた広さで流す（再利用 workflow の段） | 再利用 workflow のガードの回帰テストの広さ |
| `mutation_engine.py`・`mutation_check.py` | 変異の確かめの仕組みと、この Repository の道具の守りを壊す変異の表 | 変異の確かめの仕組み |
| `case_mutation.py` | 顧客 Repository の変異の表を、この Repository の clone から流す（Required Verification ではない） | 顧客 Repository の変異の表 |
| `hardcode_check.py` | Core の決め打ちを数え、各 Core の基準の表と照らす | Core の決め打ちの検査 |
| `standard_layout_check.py` | 顧客 Repository の置き場と Git に入れる物の、標準からの外れを止めて数える | 標準の置き場と生成物の検査 |
| `customer_isolation_check.py` | 顧客 Repository の設定に、別の案件の値が混ざっていないかを、その案件の宣言と照らす | 顧客の間の混入の検査 |
| `case_cache.py`・`case_cleanup.py` | 案件のフォルダの cache と作業の跡を片付ける | 案件のフォルダの片付け |
| `release_identity_check.py` | Product Release の識別（版・タグ・commit）を確かめ、各 Core の照らし合わせの記録からタグを照らし、Release のノートを書く | Product Release の識別の確かめ |
| `release_bundle.py` | 置いた束から Core の GitHub の Release に載せる写し・ノート・命令の案を作る・Release から配布物の束を取り、名前に頼らず sha256 で束に戻して、`versions.yaml` と照らして案件のフォルダに置く・載せた後に記録と照らす・作る命令が途中で止まった下書きを読むだけで照らし、続きの命令の案を出す | 配布物の束を Release から取る |
| `basic_checks.py`・`import_check.py`・`customer_data_check.py`・`release_record_check.py`・`evaluation_record_check.py`・`new_customer_repo.py`・`org_audit.py` | 機械チェック・依存の宣言・現場の値の混入・Release と Deployment の記録・評価の記録・顧客案件の Repository を作る・Organization の監査 | そのほかの道具 |

## merge の前の検査（`run_required_verification.py`）

Private の Repository では GitHub Actions を使いません。merge の前に、PR で動く workflow の段を、merge する head で手元で流して PASS させます（Required Verification）。命令を手で組み立てず、この道具で流します。流し方の細部は道具の冒頭、決まりは development-docs の `02_github_workflow/pull_request_review.md` の「検査と Merge」にあります。

```bash
git -C <この Repository の clone> pull --ff-only     # 正本の道具を最新にする
git -C <検査する Repository の clone> fetch origin
python3 <この Repository の clone>/scripts/ci/run_required_verification.py \
    <検査する Repository の clone> --head <PR の head の commit>
```

優先度と作業の場所の引数は要りません。引数を渡さなければ、低い優先度（nice 10）で、利用者の cache の下の短い作業の場所（`mirumeai/w/<番号>`）で流れます（#415）。案件のセッションは、優先度と作業の場所のための包み（shell の script）を持たずに、この道具を直に流せます。

- PASS のときに出る記録の行（`GitHub Actions unavailable — canonical verification PASS（…）`）を、そのまま PR に書きます。「基準を含む: いいえ」なら main を取り込んで流し直し、飛ばした試験が 0 でなければ理由を確かめます
- 終了コードは 0 が PASS、1 が FAIL、2 が流せない（知らない書き方・Python の版が無いなど）です。`--list` は流す段を出すだけです
- 同じ利用者の検査は、CPU の枠（使える CPU の数 − 2 個）を分け合います。別の Repository の検査は空いた枠で同時に流れ、同じ Repository の検査は重ねません。枠が足りない・同じ Repository の検査が流れていれば、その Repository（別の顧客 Repository なら名前を出さない）・head・始めた時刻を出して終わるまで待ちます（`--no-wait` なら待たずに終了コード 2）。枠は 1 つ以上・空いている分だけ取って流し始め、流している間に、順番を待つ検査が無ければ空いた枠を足します。同時に流す job は、`--jobs` を渡しても持っている枠の数までです（枠の合計は枠の数を超えません）。新しい形のロックは本人だけが読める置き場（`mirumeai/rv-locks/`）に置きます。job が終わって、すぐ流せる job（needs を待つ job は数えない）と流している job が持っている枠より少なくなったら、余った枠を返します。順番を待つ検査は、順番のロックの段に着いた順に番号札を取って並び、先に着いた検査より先に枠を取りません（同じ Repository のロックを待つ間は札を持ちません。止められた検査が残した札は、後から来た検査が消します）。順番を待つ検査があるときは、流している検査は枠を足しません。錠のファイルは、本人だけが読めることを照らした置き場の fd から開きます。枠の数の環境変数（`MIRUME_RV_SLOTS`）が数でないときは、`--list` でも 1 行で止めます。同時に流す job の数（上限）は、待ち終えた後に決めます。前の版の道具（1 本ずつの形）のロックは持ちません（#371）。止めたときと落ちたときも、ロックは残りません（#358）
- 待つ間は、3 つの待ち（同じ Repository・順番・枠）のどれでも、持ち主が変わったときに加えて、一定の間隔（既定 300 秒）ごとに「まだ待っています」（持ち主・その待ちで待った時間）を出します（#413）。`--wait-limit <秒>` を渡すと、3 つの待ちで待った時間の合計がそれを超えたら、何も流さずに終了コード 2 で止まります。`--no-wait` と同じ止まり方で、記録の行は出さず、番号札と錠を片付けます。既定は上限なしです。1 以上の整数でなければ、引数の誤りとして止まります（`--list` でも）。`--no-wait` と一緒に渡すと `--no-wait` が先です（待たずに止まります）。間隔は環境変数 `MIRUME_RV_WAIT_REPORT`（秒）で変えられます（試験用）
- **機械の全部の利用者で枠を分け合う置き場**（環境変数 `MIRUME_SHARED_DIR`。#726。development-docs#1449 の決定 E-3-a）: 開発の機械を複数の利用者（利用者ごとのコンテナ）で使うと、利用者ごとの錠では機械全体で枠を超えて重なります。`MIRUME_SHARED_DIR` に群で分け合う置き場を渡すと、順番のロック・番号札・枠の錠をその下に道具が作る `rv-locks/`（sticky・setgid・群が読み書きの 3770。錠のファイルは 660）に置き、機械の全部の利用者の検査と手元の試験（`rv_slot.py`）が同じ枠を分け合います。同じ Repository のロックは、今までどおり利用者ごとの置き場（`mirumeai/rv-locks/`）に置きます（名前の hash から、流した Repository を群のほかの利用者に照らさせない）。渡さなければ（利用者が 1 人の機械・GitHub Actions）今までどおり利用者ごとです。検査の段の process には渡しません
  - 使う置き場は、絶対の道で、道にリンクが無く、持ち主が root かこの利用者で、群が書けて setgid（2775。sticky の 3775 も使う）で、others が書けず、この利用者がその群に入っている dir だけです。上の dir は、どれも持ち主が root かこの利用者で、others が書けない（sticky なら書けてもよい）物だけです。下の `rv-locks/` と錠のファイルは、symlink・hard link・群の違う物・others が書ける物を使わず、ほかの利用者の物の権限は変えません。**使えない形なら、利用者ごとに戻さずに、何も流さずに止まります**（終了コード 2。`rv_slot.py` は 125。道は出しません）
  - 錠の記録は群のほかの利用者も読み書きできるので、利用者の番号・process の番号・始めた時刻だけを書き、Repository・head・道を書きません。待つ間の知らせと枠の行には、ほかの利用者の検査は「ほかの利用者の検査」と使っている枠の数だけを出します（`この機械の全部の利用者の検査で分け合う枠: 2 を取った（枠 14・ほかの検査が使っている枠 3〔うちほかの利用者の検査 2〕。…）`）
  - 錠の生死は flock だけで読みます（コンテナをまたいでも、同じ file system の同じファイルなら効く）。記録と番号札の名前の process の番号は読みません（ほかの利用者の process は別のコンテナの番号の並びにあり、`kill -0` の答え〔EPERM・ESRCH・成功〕は生死を表さない）。どの錠の記録の process にも合図を送りません。群のほかの利用者が錠を消す・替えると、枠を超えて重なるか、錠を取れずに止まる（何も流さない）だけで、流している処理は止まらず、作業の場所（利用者ごとの置き場）にも触れません
  - 置き場を作り、各コンテナにつなぎ、環境変数を置くのは人です（道は決め打ちしません）: ホストに群（例 `developers`。gid はホストとコンテナで同じ数）の置き場を作り（例 `/home/data/shared` を root:developers の 2775）、全部のコンテナに同じ道でつなぎ、各コンテナの、検査と Agent を流す login の shell が読む環境（例 コンテナの `/etc/environment`。Docker の `environment:` は sshd の login の shell に渡りません）に `MIRUME_SHARED_DIR=<その道>` を置きます。**置くのは、正本の固定の印がこの版（#726）を含むように上がってから**です（印より前の版の道具は、ほかの Repository の検査でこの環境変数を読まず、利用者ごとの錠で枠を取るので、clone の main から流す手元の試験の枠と分け合いません）
- 同時に流す job の数（`--jobs`）は、渡さなければ機械に合わせて決め、数と根拠を出します（使える CPU の数 − 2 と、空きメモリ ÷ 2 GiB の小さい方）
- 道具は始めに自分の nice の値を `--nice`（既定 10。0 から 19）まで上げ、job と段の process はそれを受け継ぎます（#415。人の指示で、同じ機械の実装の処理を先に回すため）。「この値にする」形で、今の値がそれ以上なら変えません（優先度は上げません。`nice -n 10` から流しても 10 のまま）。`--nice 0` なら下げません。0 から 19 の整数でなければ、引数の誤りとして止まります（`--list` でも）。流すときは値を 1 行で出します（記録の行には出しません。道具用の venv で流し直したときも、流し直す前に下げた値を出します）。ほかの処理が多いときは検査の時間が延び、時間の上限のある段（変異の確かめなど）が止まりやすくなるおそれがあります（#598）。そのため、混んでいる間は時間の上限を延ばして数えます（次の項）
- **job と段の時間の上限（`timeout-minutes`）は、機械が混んでいる間は延ばして数えます**（#598）。job の上限は job を流し始めた時から（同じ利用者のほかの検査の枠・自分の持つ枠の空き・`needs` を待った時間は数えません）、段の上限はその段を始めた時から、壁の時計で数えます。段の終わりを待つ間に、5 秒ごとに機械の混み具合を測ります（同時に流す job のどれか 1 つが測ります）。1 回の測りは、1 分の load average ÷ 使える CPU の数と、探りの遅れ（道具のスレッドで CPU を 0.05 秒使い、その間に走れる状態のまま CPU の空きを待った時間を Linux の schedstat で測って、(使った時間 + 待った時間) ÷ 使った時間にした値）です。探りのスレッドの nice の値は段の process と同じなので、nice 0 のほかの処理に押されて nice 10 の段が受ける遅れも拾います（load average は nice の値によらず process の数を数えるので、その遅れより小さく出ます）。上限は「書いた上限 × 倍」で、倍は、その上限を数え始めてから測った回ごとの max(1, load average ÷ CPU, 探りの遅れ) の平均で、3 倍までです。測りが無いときと混んでいないとき（load average が CPU の数以下で、探りが待たない）は 1 で、今までの上限のままです。本当に止まった（いつまでも待つ）段も、書いた上限の 3 倍で止まります。試験の不合格は今までどおり FAIL です（延ばすのは時間の上限だけです）。延ばす前の上限を超えて流した job と段・時間の上限で止まった job と段は、job の行に上限・延ばした倍・根拠（測った回の数と、load average・CPU の数・探りの遅れの平均）を足し、段ごとの記録の `summary.json` の job と段に `time_limit`（同じ物）を、job に `waited`（job を始めるまで待った秒）を出します。記録の行（PR に書く行）の形は変えません（門の記録の道具が読む行は同じです）
- **段の中の上限も、同じ倍で延ばします**（#607）。道具は測るたびに回ごとの倍を段ごとの記録の置き場の `load.json` に書き、段の process に環境変数 `MIRUME_RV_LOAD` でその道を渡します（外から受け継いだ値は通しません。段の中の子も受け継ぎます）。変異の確かめの仕組み（`mutation_engine.py`）は、行ごとの上限（`Table.row_timeout`。壊す前の確かめの上限も）を、行を始めてから後の回の倍の平均で 3 倍まで延ばし（`mutation_engine.time_stretch`）、止めた行と延ばす前の上限を超えて流した行に、延ばした倍と根拠を出します。合否は変えません（守りの不合格は不合格、延ばした上限で止めた行は時間で止めた行）。環境変数が無いとき（GitHub の CI・手元で直に流すとき）は延ばしません。試験の中の上限も、同じ環境変数を受け継ぐので `mutation_engine.time_stretch` か、ファイル（`{"cap", "cpus", "samples": [[測った時刻（`time.monotonic()`）, その回の倍, load average, 探りの遅れ], …]}`）を読んで延ばせます（各試験の上限を延ばす形にするのは、それぞれの Repository の Pull Request で行います）
- job の umask は 022 に決めます（#527）。流した人の shell の umask（077・002 など）は受け継ぎません。道具は、作業の場所を取った後、job を流す前（変異の行を選ぶ前）に自分の umask を 022 にし、job と段の process（clone・venv・試験）はそれを受け継ぎます（umask は process 全体の値なので、優先度と同じく、スレッドと段の process を作る前に決めます）。job の置き場（`job-NN` とその下の clone の置き場・仮の HOME・一時の場所、変異の行を選ぶ置き場とその下）は、umask 022 で作った形と同じ 755 を、作った後に chmod で決めます（流す人の umask と上のフォルダの setgid によりません。作業の場所〔700〕の下です）。流すときに 1 行で出し、記録の行（`umask 022`）と段ごとの記録の `summary.json`（`umask` と、流した人の umask の `caller_umask`）にも出します。この項の無い記録の行は前の版の道具の物で、流した人の umask を job が受け継いでいます。道具が終わったら、元の umask に戻します（流した人の umask を受け継ぐと、作る物の権限を照らす試験とその変異の確かめの答えが、流す人で変わるため）
- clone・venv・仮の HOME は作業の場所に置きます。`--work` を渡さなければ、利用者の cache（`XDG_CACHE_HOME` か `~/.cache`）の下の `mirumeai/w/<番号>` に作ります（#415。片付けの道具 `case_cache.py` が扱う決まった置き場）。番号は空いているいちばん小さい数を mkdir で取り（同時に流した検査・案件の包みと取り合いません）、新しく作るので空でリンクでなく、700 にします。mkdir と 700 にするのは、道の名前でなく、symlink を辿らずに開いた置き場の fd から行い、作った後に本人の・リンクでない・700 の dir であることを確かめます。置き場（`mirumeai/`・`mirumeai/w/`）は、あれば symlink でない本人の dir で、others が書けて sticky でない物でないときだけ使います（無ければ 700 で作ります。権限は変えません）。グループが書ける置き場と、others が書けても sticky の置き場は使い、1 行で知らせます。使えない置き場のときと、作業の場所の道（リンクをたどった形も）が 44 バイトを超えるときは、ロックを待つ前に何も作らず何も流さずに終了コード 2 で止まります（44 は Unix ソケットの道の上限 107 バイトから、その下の job の一時の場所で試験が足すいちばん長い道の 63 バイトを引いた数）。そのときは短い道を `--work` に渡します。終わったら、既定でも `--work` でも、job の clone・venv・仮の HOME を消し（`--keep` なら残す）、段ごとの記録（`logs/`。終わりの行の `段ごとの記録:` が名指しする）を残します。既定の置き場の物は、片付けの道具が、検査の出力の記録が名指しし中の `logs/summary.json` の Repository と head が合う物を片付けます。強く止められた（SIGKILL など）検査の job の物は残ります（片付けの道具は知らせるだけです）
- `--work` で渡した道が無ければ、足りない上のフォルダとともに本人だけが読める形（700）で作り、既にあれば、この利用者の、空の、グループと others の権限が無い dir のときだけ使います。使えないとき（読めずに空と確かめられないときも）は何も流さずに終了コード 2 で止まり、既にある物を空にしたり権限を変えたりしません。道具は既にある上のフォルダを照らさないので、置き場の条件（作業の場所と、道の上のどのフォルダの名前も、ほかの人が替えられない所。案件のフォルダの中は渡さない）を満たす所の、空の本人だけの dir か無い道を渡します。条件の正本は development-docs の `02_github_workflow/pull_request_review.md` の「検査と Merge」です
- job の venv は、入れる物の hash を鍵にした cache から写して使います（#600）。置き場は利用者の cache の下の `mirumeai/rv-venvs/`（本人だけの 700。使えなければ知らせて、今までどおり job ごとに作ります）。`--no-venv-cache` で使いません
  - setup-python の段は、Python ごとの元の venv（`<interpreter> -m venv` で作った物）を写します。setup-python の後の最初の run の段は、その段の**先頭の**決まった形の `pip install` の行（`python -m pip install` と、`-q`・`--quiet`・`--no-index`・`--disable-pip-version-check`・`-r`・`-c`・名前と版の指定だけ）を入れた venv を写し、段の命令はそのまま流します（入っている物は pip が確かめます）。ほかの形の行（`$(...)`・`-e`・道・URL など）と、先頭の後の行は、今までどおり段の中で入れます
  - 鍵は、interpreter（道・リンクをたどった道・大きさと時刻・版の文字・ensurepip の pip の版）・行の語・`-r` と `-c` が読むファイル（入れ子も。作業の場所の中の、名前と版の指定だけの物）の道と中身の sha256・作業の dir・環境変数（道具が job ごとに決める物と、検査ごとの測りのファイルの道〔#607〕のほか。job の置き場の道は伏せます）です。どれかが変われば作り直します
  - 写すときは、作った時の一覧（道・種類・mode・大きさ・sha256・リンクの先）と全部を照らし、違えば捨てて作り直します。`__pycache__` は写さず、作った時の道は job の道に替えます。ファイルは新しく写すので、job が venv を変えても cache は変わりません
  - 作った時から 24 時間を過ぎた物は使わずに作り直し（版を書かない依存の古びを 1 日までにします）、作った後に、24 時間を過ぎた物と、使った時の新しい順に 16 を超えた物を消します（使っている物は消しません）。同じ鍵は 1 つの job だけが作り、ほかの job は作り終えるのを待って写します。写す・作る・待つ時間も段と job の時間の上限の中で数えます（上限は段と同じく、機械が混んでいる間は延ばします。#598）
  - どう使ったかは段の記録と終わりの 1 行（`venv の cache（#600）: …`）に出します。記録の行と `summary.json` は変えません
- **製品の job（再利用 workflow の `product`。入力 `run-product-tests`）には、段の前に、選んだ Core の約束の配布物と依存を照らして渡します**（#648。MirumeAI/.github#648 の 2026-12-25 の利用者の決定 58-1-a〜58-6-a）
  - 取り出し元は案件のフォルダの `wheelhouse/` の Product Release の束です（読むだけ）。`--wheelhouse <道>` で渡し、渡さなければ、検査する clone が案件のフォルダの直下に在るときの `<案件のフォルダ>/wheelhouse`（clone の隣の `wheelhouse/` が dir のとき）を使います。プラットフォームのセッションが顧客 Repository の検査を流すときは、利用者の承認を受けた正本の置き場（案件のフォルダの `wheelhouse/`）を読むだけで渡します（58-6-a）
  - 道具（PR のコードの外）は、head の `versions.yaml` が約束の配布物の在る版（v0.25.0 から）を選んだ各 Core の `<wheelhouse>/<Core の置き場>/<タグ>/` を、`versions.yaml` の `sha256sums_sha256` = `SHA256SUMS` の sha256 → 約束の配布物の wheel・撮像側の Web の lock（`requirements-web.lock`）・依存の wheel の sha256 = `SHA256SUMS` の順に照らします。`release.json` の tag・commit（`versions.yaml` と同じ）・`sha256sums_sha256`・`contract.wheel_sha256`（`SHA256SUMS` と同じ）・`build.python`（製品の job の Python〔入力 `product-python-version`〕と同じ。58-5-a）は食い違いの照らしに使います。依存は撮像側の束の Web の lock から撮像側自身の行を除いた全部です（58-3-a。名前を手で並べない）。ほかの Core の配布物の行は断り、判定側の約束の配布物（`mirumeai-gdm-inspection-contract`。撮像側は MirumeAI/GDM-inspection-engine#1308 の後の版から、両 Core の共有の層としてこの行を Web の lock に載せます）の行だけは、選んだ判定側の束の約束の配布物と同じ版・sha256 のときに受けて 1 つだけ写します（違う・判定側の約束の配布物の在る版を選んでいないときは止めます。#692）。読むのは `<Core の置き場>/<タグ>/` の下だけで、リンクとリンクを通る道は断ります
  - 照らした物だけを job の置き場（`job-NN/contract/`）に新しく写し（写したバイトを `SHA256SUMS` と照らす）、hash つきの lock（`lock.txt`）を書いて、job には置き場の道 1 つ（環境変数 `MIRUME_CONTRACT_HOUSE`）だけを渡します。job は `pip install --isolated --no-index --only-binary=:all: --require-hashes --no-deps` で入れ、`pip check` と `tests/product` の試験を流します
  - 製品の job は、checks の job と同じく呼び出し側を `target` に、正本を `validators` に checkout し（道具は正本の checkout を記録の行の正本の ref の新しい clone に置き換える）、段を `working-directory: target` で流します。製品の試験と追加の試験の段には、正本の根の道を環境変数 `MIRUMEAI_DOT_GITHUB`（`${{ github.workspace }}/validators`）で渡します（#795。案件の試験が開発の venv の道具などの正本を読む）。入力 `product-extra-test-dirs`（既定は空）で名指しした置き場は、製品の試験の後に同じ環境で `python -m unittest discover -s <置き場> -p 'test_*.py' -v` で流します。値は環境変数で段に渡し、`..` の段・頭の `/`・頭の `-`・空の段・区切り（空白・タブ・改行）のほかの制御の字を含む値と、置き場の無い値は、段が断って落とします
  - 照らせない・束が無い・値が無い・約束の配布物の在る版を選んでいない（v0.24.0 まで）ときは、道具が流す段（番号 0）を落とし、入れずに FAIL にします（飛ばして PASS にしない）。製品の job を有効にしない呼び出し側（今の案件の workflow）と、呼び手の workflow の job には、何も照らさず、何も渡さず、出力も変えません
  - 出力・記録の行・段ごとの記録に、束の置き場の道（案件のフォルダの名前が入る）を出しません。記録の行には、渡した約束の配布物の Core・タグ・`SHA256SUMS` の sha256 の頭だけを入れます（`・umask 022・約束の配布物 GDM-inspection-engine v0.26.0 SHA256SUMS <12 桁>／GDM-inspection v0.26.0 SHA256SUMS <12 桁>・`）
  - GitHub Actions では渡す物が無いので、製品の job は落ちます。照らしの形（lock と `SHA256SUMS` の行・`build.python`・束の置き場と配布物の名前）は開発の venv の道具（`dev/make_venvs.py`）と同じで、試験が照らします
- **PR のコードを手元で動かします。** 中身を読んでから流してください。仮の HOME と環境変数の取り除きは、悪意のあるコードを閉じ込める箱ではありません

### 正本の検査の道具の版の固定（`canonical_pin.py`。#605）

ほかの Repository の検査は、この Repository の main に置く固定の印（`scripts/ci/CANONICAL_PIN`。40 桁の commit と改行 1 つ。読み方は `canonical_pin.py`）の commit の道具と再利用 workflow で流れます。この Repository の main が印を変えずに進んでも、ほかの Repository の門の前の記録は古くなりません。

- 流し方は今までどおりです（clone を `git pull --ff-only` で最新にしてから、`--canonical-ref` を渡さずに流す）。道具は clone の `origin/main` の印を読み、印の commit の `scripts/ci/` を利用者の cache の下の `mirumeai/rv-tools/<commit>/`（本人だけの置き場。ファイルと dir は読むだけの形）に取り出して、そこの道具で流し直します。2 回目からは、置き場の中身が印の commit とちょうど同じことを照らして使います（違えば止まります。置き場は道具が消さないので、中身を確かめてから消して流し直します）
- 記録の行の正本の ref は「固定」です（`正本の道具 MirumeAI/.github 固定 <commit 12 桁>・道具 <版>（正本と同じ）`。形は前と同じで、ref の欄の値だけが変わります）。「正本と同じ」は、流した道具が固定の版と同じという意味です
- 印が無い・形が違う・commit が clone に無い・`origin/main` の祖先でない・固定を知らない commit（`canonical_pin.py` が無い。最初の固定の前）・取り出した置き場の中身が違うときは、何も流さずに止まります（終了コード 2）
- `--canonical-ref` を渡すと、その ref の道具で流し、記録の行の ref が「固定の外:<ref>」になります。門の記録の道具はこの記録を門に使いません
- この Repository 自身の検査は、今までどおり `origin/main` の道具で流れます（固定は、ほかの Repository の検査の物）
- 写しの照合（`copy_sync_check.py`）は、固定の commit の写しと比べます（検査が固定の commit の木を正本として渡すため）。写しの同期の道具（`sync_copies.py`）も、写しを固定の commit の中身に合わせます。写しの中身を入れた正本の Pull Request が固定に入るまでは、印を上げてから同期します
- 印を上げるのは、印のファイルだけを変える Pull Request です。本文の節と印は `gate_record.py pin-bump <作業ツリー> [--to <commit>] --out <ファイル>` が作ります（下の「門の記録と頼みの文」）。上げる時機（週 1 回と、守りの直しはすぐ）は development-docs の決まりの文書にあります

### 固定の印を上げる前の確かめ（`pin_precheck.py`。#671）

印を上げる Pull Request の検査はこの Repository の検査だけで、印を読む Repository への効きは見ません。決め打ちの検査（`hardcode_check.py`）は基準の表と食い違えば減る向きでも止まるので、数え方を変えた道具が印の範囲に入ると、印を読む Repository の main のままで落ち、どの Pull Request の検査も止まります（2026-12-25 に印を 0eae577e2157 から 4e0d15667a11 に上げたとき、範囲の #659 で両 Core の main が落ちた）。印を上げる前にこの道具を流し、落ちる Core の表の直しを先に入れます。

```bash
python3 <この Repository の clone>/scripts/ci/pin_precheck.py                         # 新しい印は clone の origin/main、比べる印は今の印
python3 <この Repository の clone>/scripts/ci/pin_precheck.py --to <commit> --from <commit>
python3 <この Repository の clone>/scripts/ci/pin_precheck.py --core <Core の clone> --core <Core の clone>
```

- 読むだけです（GitHub と、clone の checkout・index・Branch・ref・設定に書かない。fetch・pull をしない）。新しい印と比べる印（既定は clone の `origin/main` の今の印。`--from` で渡せる。`--no-current` なら比べない）の `scripts/ci/` と、各 Core の clone の `origin/main`（clone が最後に fetch した時の物。commit と日時を出す）の木を、一時の置き場に `git archive` で取り出します。リンクと置き場の外を指す名前は取り出しません
- 既定の Core は、この Repository の clone の隣の `GDM-inspection`・`GDM-inspection-engine` です（作業ツリーから流しても、本の clone の隣）。顧客 Repository の main は照らしません（プラットフォームのセッションは顧客 Repository の中身を取らない）
- Core の workflow が再利用 workflow の入力 `run-hardcode-check: true` を書いていなければ流しません（CI の段と同じ）。流すときは、再利用 workflow の段と同じく `CI_ROOT` に木を渡して引数なしで流します
- 新しい印で落ちた Core は、落ちた当たりの見出しの数と止まった文を出し、その Repository の表の直し（消えた・減った当たりは `hardcode_check.py --shrink`、増えた当たりは理由を書いて足す）を印を上げる前に merge するよう知らせます。比べる印でも落ちる物は「印を上げる前から落ちる」と書き分けます。新しい印が `origin/main` の祖先でない（merge の前の Pull Request の head）ときは、そう出して照らします
- 終了コードは 0（新しい印で全部の Core が通る）・1（落ちる Core がある）・2（照らせない Core か段がある・引数・commit が無い）です
- 印を上げる手順（`gate_record.py pin-bump` の本文の節と決まりの文書）にこの確かめを入れるかは、守りの網のファイルの変更なので、別の Pull Request で人が決めます。main だけで決まるほかの段を足すときは、道具の `CHECKS` に行を足します

### 変異の確かめを絞る（PR）と、main の全部の検査（#514）

PR の head の検査では、変異の確かめ（Core の変異の表と、この Repository の `mutation_engine.py self` の行）を、PR が変えた所に関わる行だけに絞ります。各 Core の main では、1 日 1 回、表の全部を流して選び漏れを見つけます。

- 絞るのは、基準が main で、head が main の commit でない（head が基準に含まれず、head の枝の名前が main でない）ときです。選び方は先に流す道具（`scoped_check.py`）と同じで、その関数を読み込んで使います（変えたファイルを壊す行・変えた試験が捉える行・表に足した・直した行）。選んだ行は、同じ表を流す変異の行に分けて渡し（組の数は、元の分け方の 1 つの job の行の数〔表の全部の行 ÷ 変異の行の数〕を超えない最も少ない数。変異の job は 1 つごとに clone・venv・install で 20 秒ほどかかるので、少しの行を多くの job に散らしません）、段の命令を、選んだ行だけの表で仕組みを流す命令に替えます（表の行の数と中身が選んだ時と違えば、段は流さずに落ちます）。渡す行の無い変異の job（段が install の行と変異の行だけの job）は流さずに PASS とします（後の job の `needs` と、まとめの job の判定のため）
- 全部を流すのは、`--all-mutations`・基準が main でない・head が main の commit・選べない変更（`scoped_check.py` の `UNSELECTABLE_DIRS`・`UNSELECTABLE_NAMES`。版の出どころのファイル `pyproject.toml` は、差が `[project]` の `version = "<版>"` の行の値だけなら選べない変更にせず、ほかのファイルと同じく選びます。#599）がある・workflow の変更が試験の行のほかに及ぶ・変異の行が書き換えられない形（行の継ぎ・前の環境変数・ほかの引数・`working-directory`・再利用 workflow の中）・表を読めない・表を変えたのに基準の版の表を読めない・選ぶ途中の思わぬ誤りのときです。出力に、全部を流す理由か、選んだ行と理由を出します
- 記録の行に「変異 全部」か「変異 選んだ N 行／全 M 行」が入ります。門の記録の道具（`gate_record.py gate`）は、絞った記録を、PR の差に選べない変更が無いことを自分で照らし直してから受け、門の記録に絞ったことと選んだ行の数を書きます（あれば止まります。今の道具で流し直すと全部を流します）
- 選び方の道具（`scoped_check.py`）も正本の検査が読む物です（`gate_record.CANON_NOT_READ` に入れません）。記録の行の「正本と同じ」は、検査の道具と選び方の道具の両方が正本と同じときだけです
- **選び漏れの形**: 変異の行の検査が名指しする試験の file のほか（試験が読み込む手伝いの module・`conftest.py`・試験が読む決まりの file など）を変えても、その行は選びません。変えたファイルを壊す行でも変えた試験が捉える行でもないからです。こうした選び漏れは、main の全部の検査が見つけます

**main の全部の検査**（変異の表を流す Core。今は判定側と撮像側の 2 つ。この Repository は GitHub Actions が PR ごとに全部を流します）: プラットフォームのセッションが、1 日 1 回、その日の最初の Core の merge の前に、各 Core の `origin/main` の commit で流します。2 つの Core の検査は重ねず、1 つずつ流します。

```bash
git -C <この Repository の clone> pull --ff-only
git -C <Core の clone> fetch origin
python3 <この Repository の clone>/scripts/ci/run_required_verification.py <Core の clone> \
    --head <Core の origin/main の 40 桁> --all-mutations \
    > ~/.cache/mirumeai/rv-logs/main-full-<Core の名前>-<YYYYMMDD>.log 2>&1
```

- 検査する clone は、読み込み元の clone でかまいません（道具は clone の作業ツリー・ref・設定を変えず、head の新しい clone で流します）。head が main の commit なら `--all-mutations` が無くても全部を流しますが、入口をそろえるため付けます
- 記録は `~/.cache/mirumeai/rv-logs/` に、1 回ごとに新しいファイルで置きます（PR の検査の記録と同じ置き場。重ねて書きません）
- PASS なら、記録の行を作業の報告に書きます（PR は無いので、PR には書きません）
- FAIL なら、その Core に Bug の Issue を作ります（落ちた job と段・通ってしまった行の説明と検査・main の commit。顧客の名前と値・手元の道は書きません）。直す PR は、直したことを確かめるため `--all-mutations` で流します。時間の上限で止まった段も、Bug の Issue にします（同じ head で流し直すかは、PR の揺らぎの決まりに倣って Issue に書きます）

### 試験の venv の kill(-1) の守り（`kill_guard.py`。#667）

試験は流した利用者の権限で動きます。`os.kill(-1, 合図)` と `os.killpg(1, 合図)`（`killpg` は中で `kill(-pgrp)` を呼ぶので、どちらも `kill(-1)`）は、流した利用者の**すべての処理**（tmux の server・ssh の接続・ほかの Claude Code のセッション・検査の道具そのもの）に届きます。試験で `subprocess.Popen` を偽物（`unittest.mock.MagicMock`）に替えると、偽物の `pid` は数に直すと 1 になるので、`os.killpg(os.getpgid(proc.pid), …)` の形のコードは、試験や変異の中で `kill(-1)` になります（2026-12-25 に Core の検査の変異の段で起きた。Core の根の直しは MirumeAI/GDM-inspection#1300）。開発の機体（Docker のコンテナ）では、特権なしの PID の名前空間も使えません。

- 正本の検査は、段の命令を起こす前に、その job の venv（setup-python で作った物。cache から写した物も）の site-packages に、守りの中身を `_mirumeai_kill_guard.py` として、読み込む 1 行を `_mirumeai_kill_guard.pth` として置き直します。先に流す検査も、作った venv に置きます（`--venv` で渡した venv には置きません）。`sitecustomize` は上書きしません
- その venv の Python は、起動の時に `os.kill`・`os.killpg` を包み、番号を数に直してから（偽物も 1 に直る）照らして、合図 0（届くかを見るだけ）のほかは `PermissionError` で断ります。ほかの番号は今までどおり送ります
- 守りは Python の中の呼び出しだけを断ります（shell の `kill -1` は断りません）。顧客 Repository の変異の表の道具（`case_mutation.py`）は案件の venv をそのまま使うので、置きません。根の直しは、それぞれの Repository で合図を送る所が番号を照らすことです

## 先に流す検査（`scoped_check.py`）

**Required Verification ではありません。** 正本の検査の代わりにならず、門の記録にも使いません（選び方の関数は、正本の検査が PR の変異の行を絞るのに読みます。上の「変異の確かめを絞る」）。正本の検査の前に、変えた所に関わる試験と変異の行だけと、workflow の静的な照らしを手元で流して、落ちる所を早く見つけるための道具です（MirumeAI/development-docs#1031）。ここで全部が通っても、merge の前には上の正本の検査を流します。出力の終わりにもそう出し、正本の検査の記録の行は出しません。

```bash
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー> --list   # 選ぶ物と理由を出すだけ
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー>          # 選んだ試験と変異の行と、静的な照らしを流す
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー> --all-tests   # workflow の試験の全部と静的な照らしを、変異なしで
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー> --no-static   # 静的な照らしを流さない
```

- 変えたファイルは、基準（`--base`。既定 origin/main）と HEAD の merge-base から作業ツリーまでの差です（commit していない変更と、追跡していないファイルも入ります）
- 選ぶのは、Pull Request で動く workflow が流す試験のうち、変えた試験・変えたファイルを（間の module を通して）import する試験・変えたファイルの名前を中に書いている試験と、変異の表の、変えたファイルを壊す行・変えた試験が捉える行・表に足した行です。迷う形は多めに選び、選んだ理由（変えたファイルまでの鎖）を出します
- **静的な照らし**（#673）は、変えた所によらず、既定で流します（`--no-static` で流しません）。Pull Request で動く workflow の段（再利用 workflow の段は流しません）の試験でない行のうち、ruff の行（`python -m ruff …`・`ruff …`）と、`python <旗> scripts/ci/<名前>.py …` の形の照らしの行（試験と変異の表の行でない物）です。流す行は workflow の行から読み、道具の名前の表を持ちません（workflow が変われば流す物も変わります）。試験と同じ写しと環境で、その job の Python の版の venv で、試験より先に流し、落ちたら NG と数えます（ruff は `python -m ruff` で流すので、`--venv` で渡す venv には ruff が要ります）
- 次の行は静的な照らしとして流さず、「静的な照らしの形で流さない行」に理由と一緒に出します（見分けは workflow の行と段から。迷う形は流さない側です）: 行の前の環境変数・`$`（変数・式・命令の置き換え）と逆引用符・シェルでつないだ行（`|`・`;`・`&&`・`>` など）、秘密を使う段（段の run と、段・job・workflow の env に `secrets.`・`github.token`・`GITHUB_TOKEN`・`GH_TOKEN`）、網を使う段（段の install でない行に、`git fetch` などの網を使う git の命令・`curl`・`gh` などの網の命令・`pip download`・URL）、env のある段・job・workflow（この道具は env を渡しません）、条件（`if:`）のある段・job、`working-directory` のある段、`continue-on-error` の段、長い段（段の `timeout-minutes`〔段に無ければ job の物、どちらにも無ければ GitHub の既定の 360 分〕が 10 分を超える段）。道具の中で網を使う物は workflow から見分けられません（流す環境は試験と同じで、秘密の環境変数を渡さず、HOME は仮の物です）。ほかの試験でない行（`scripts/ci/` の外の道具・シェルの命令など）は、今までどおり「流さない物」に数えます
- 依存の固定・CI の除外の一覧・ガードと Claude Code の設定・変異の仕組み・混入の検査の宣言・Core の版の選びを変えたとき、workflow の試験の行のほかを変えたときは、選べないので何も流さずに止まります（静的な照らしも流しません。終了コード 3。正本の検査を全部流します。`--all-tests` なら止まらずに流します）。`pyproject.toml` の差が `[project]` の版の数字の行だけ（行の数もほかの行もバイトまで同じ）なら、選べない変更にしません（正本の検査と門の記録の道具も同じ。#599）
- venv は、`--venv` で渡した物をそのまま使うか、workflow の Python の版と install の行で作り、利用者の cache の下（`mirumeai/scoped-check/`）に置いて使い回します。試験と変異は作業ツリーの写しの中で流し、作業ツリーでは何も動かしません
- 同時に流す数は、ほかの正本の検査が使っている枠を除いた数です（正本の検査の枠は取りません）。`--fail-fast` で、落ちた物が出たら残りを始めません
- 終了コードは 0 が選んだ物と静的な照らしの全部が通った、1 が落ちた物がある、2 が流せない、3 が選べない変更です。引数の細部は道具の冒頭と `--help` にあります
- 写しを持たない Core の変異の表（下の「変異の確かめの仕組みを正本から読む」）は、仕組みをこの道具を置いた clone の物で読み、試験と変異の行を流す環境に、この clone の根を `MIRUMEAI_DOT_GITHUB` で渡します（ほかの段の `env:` は使いません。#509）。仕組みの写しも `MIRUMEAI_DOT_GITHUB` の読み方も無い表（仕組みを分ける前の形の古い版）は、変異の行を選びません
- **作業ツリーのコードを手元で動かします。** 中身を読んでから流してください

## 手元の試験の枠（`rv_slot.py`）

正本の検査は、同じ利用者の検査で CPU の枠（使える CPU の数 − 2 個）を分け合います（上の「merge の前の検査」）。検査の外で流す手元の試験は枠に数えられないので、重なると機械が混み、検査の段が時間の上限で落ちます（#598）。**Agent が手元で試験を流すときは、この道具で流します**（#599）。

```bash
python3 <この Repository の clone>/scripts/ci/rv_slot.py run -- python3 -m unittest scripts.ci.test_example
python3 <この Repository の clone>/scripts/ci/rv_slot.py run --slots 4 -- env GUARD_TEST_JOBS=4 bash scripts/ci/test_guard_main.sh
```

- 命令 1 つのために枠を 1 つ（`--slots N` なら N 個。1 から枠の数まで）取り、N 個が全部取れるまで待ってから命令を流し、終わったら返します。命令が N 個より多くの CPU を使うとき（組に分けて流す試験など）は、命令の側の数を N に合わせます
- 枠の部品は正本の検査の道具の物（番号札・順番のロック・枠のロック）を使い、置き場（`MIRUME_RV_LOCK_DIR`・`mirumeai/rv-locks/`。機械の全部の利用者で分け合う置き場 `MIRUME_SHARED_DIR` を渡せば、その下の `rv-locks/` と、置き場の照らし。#726）と枠の数（`MIRUME_RV_SLOTS`）も同じです。来た順に並び、先に着いた検査を追い越しません。待つ間は、枠を持つ検査と待った時間を出します。`--no-wait` なら待たずに、`--wait-limit <秒>` を超えたら、命令を流さずに止まります
- 優先度は正本の検査と同じく nice 10 まで下げます（`--nice`。0 なら下げない）。命令は流した環境と今の dir のまま、新しい process の組で流し、命令が終わったら組に残った後ろの処理も止めます。止められたとき（Ctrl-C・SIGTERM）は命令の組を止めてから枠を返します
- 道具の出す行は標準エラーです。終了コードは命令の物（合図で止まったら 128 + 番号）で、道具が流せないときは 125、命令を始められないときは 126・127 です。ほかの検査には持ち主が「手元の試験（rv_slot.py）」と見え、命令と道は書きません
- 流れている正本の検査の数は `python3 <この Repository の clone>/scripts/ci/rv_slot.py count` で数えます（#619）。`run_required_verification.py` を script として流している python の process のうち、親の process の並びに同じ process が無い物（上の層）だけを数え、標準出力に 1 行の数で出します。包みの shell・命令の文に名前が入っただけの process（`grep` など）・上の層の検査の子孫（試験の中で道具が起こす道具・道具用の venv で流し直した process）は数えません（`ps` の行を `grep -c` で数えると、これらも数えて多く出ます）

## 門の記録と頼みの文（`gate_record.py`）

Reviewer への頼み・Merge の門の記録・merge の後の記録・PR の本文の記録の行・決定の記録を、検査の記録と git・PR の状態から作ります。**文を作るだけで、GitHub へ書き込みません**（読むのは PR と、正本の main とその固定の印だけ）。命令の形・記録の JSON・終了コードは道具の頭の説明、決まりの正本は development-docs の `02_github_workflow/pull_request_review.md` です。

```bash
G=<この Repository の clone>/scripts/ci/gate_record.py
python3 $G review <作業ツリー> --pr 42 --issue 41 --role a --rv-log <検査の出力>   # Reviewer を立てるときの頼み（B は --role b と --human）
python3 $G body <作業ツリー> --pr 42 --rv-log <検査の出力> --out body.md           # 本文の記録の行の差し替え
python3 $G gate <作業ツリー> --pr 42 --rv-log <検査の出力> --record record.json --out gate.md   # 門の記録と head を固定した merge の命令
python3 $G gate <作業ツリー> --pr 42 --rv-log <検査の出力> --sync --out gate.md          # 写しの同期の PR
python3 $G merged <作業ツリー> --pr 42 --head <固定した head> --out merged.md
python3 $G decision --record decision.json --out decision.md                         # 人が選んだ進め方の記録（決まった 5 行の型）
python3 $G pin-bump <.github の作業ツリー> [--to <commit>] --out bump.md           # 固定の印を上げる PR の印と本文の節
```

- `review` の `--look`・`--fixed`・`--human` には、人の判断・人の確認の言葉に触れるだけの文を書けます。記録の形（印の言葉の後に `:` などの区切りや、`PASS`・`承認` などの結果の言葉が来る形）は止まります。止まったら `が完了したかを確かめる`・`の完了を待つか` のように言い直します
- `decision` は、言葉の中の選びの番号を問いと合わせて当たる形を決めます（言葉に番号が無く「おすすめ」「推奨」があれば、決めることごとのおすすめ）。問いの番号（選びの番号の頭の共通の部分。`59-1-a` の `59`）の名指し（`59`・範囲の `59〜62`・`59-62`・並びの `59・60`）に、「は」「も」「全部」などの短い言葉（`DECISION_FILLER`）だけを挟んで「おすすめ」「推奨」か 1 字の英字（`a`）が続く形は、名指しした問いの決めることごとのおすすめか、選びの番号の最後がその字の選びにします（「59〜62 のすべてで全部おすすめ」「58 は全部 a」。#658）。名指しした問いが記録に無い・同じ問いを 2 度名指しする・名指しした問いに選びの番号もある・名指しに選びが続かない・当てた選びが無い形は断ります。決定の記録は merge の承認ではなく、`gate` の人の判断の読み方は変えません

**`gate` が照らす物**（1 つでも外れたら文を作らずに止まり、通れば門の記録と head を固定した merge の命令を作る）:

- **検査の記録**: 記録の行の Repository・head・基準が PR と合い、PASS で、基準を含む。飛ばした試験が 0 でなければ `skipped_reason` が要る（0 なら書かない）。ほかの Repository の PR は、記録の行の正本の ref が「固定」で、その commit が今の正本の main の固定の印か、その間の差が下の正本の進みの照らしを通る。変異を絞った記録（「変異 選んだ N 行／全 M 行」）は、PR の差に選べない変更が無いことを照らし直して受ける
- **main と正本の進み**: main が検査の基準から進んでいない。正本の main が進んでも、変わったのがどれも正本の検査が読まない物（`CANON_NOT_READ`。workflow に名指しされた物は除く）なら流し直しを求めない
- **Reviewer**: 立てていない PR（既定）は `"reviews": "not_requested"` で、PR のコメントに Reviewer の最後の報告の形（`Result:`・`BLOCKER:`・`MAJOR:`・`IN-PR REQUIRED FIXES:` の 4 行）があれば、立てた PR として `not_requested` と `--sync` を断る。立てた PR は `"reviews": "requested"` と `rounds` で、立てた役ごとの最後の結果（並びでなく見た head で決める）の BLOCKER・MAJOR・IN-PR と In-PR の残りが 0
- **人の判断が要る変更**: 作成者か立てた Reviewer の読みが当たるとき、または PR の正味の差に守りの境のファイル（`GUARD_DIRS`: `.claude/`・`.github/`・`scripts/ci/`・`tests/ci/`・`dev/`・`deploy/bundle/` の下〔道のどの段でも〕。`GUARD_NAMES`: `.ci-*`・`settings.json`・`customer-profile.yaml` など。決まりの表の守りの境の行より広い）があるときは、`applies` を true にし、この PR と merge する head を名指しした人の言葉（1 行）と日時（か、下の利用者の既定の承認）が要る（日時の中の `YYYY-MM-DD HH:MM`・`YYYY-MM-DD` の形は、あり得る日時で、今〔日本時間〕より 5 分を超えて先でないこと。決定の記録〔`decision`〕の日時も同じ）。Reviewer を立てた写しの同期の PR だけは、固定の commit と同じで `.ci-copy-allow` に無い写しを、写しの部分として外す
- **人の判断の言葉の名指し**: 人の判断の言葉のほかの物の名指しは、道具が見分ける形だけを断ります。(1) この PR のほかの番号（`#8`・`PR 8`・`8 番の PR`・URL の `/pull/8` と、すぐ後に並べた番号。`#` の Issue の番号も）。(2) この PR と違う Repository（`KNOWN` の名前・`owner/名前`・URL。両 Core の改名の前の名前も別の Repository。`PDM/` のような置き場の道と、名前の後ろの `/` に道の段が続く道の一部〔`.github/workflows/basic-checks.yml`・`docs/.github/x`〕は除く。`/` の後ろに番号や GitHub の Repository の中の道〔`pull`・`tree` など〕が続く形と、GitHub の URL の Repository の位置は名指しと読む）。(3) merge する head の先頭と違う 12 桁以上の並びと、a〜f を含む 7〜11 桁の並び。断りの文には見つけた物を添え、言葉そのものは写しません。印の無い番号・owner の無い顧客 Repository の名前・「もう 1 つの方」・短い数字の並び・言葉が merge の判断を示しているか・いくつかの PR を名指しした送信から切り出した 1 行でないかは通るので、Agent が言葉を読んで確かめます
- **利用者の既定の承認**（#661。2026-12-25 の利用者の決定 64-1-a・64-2-a。決まりは development-docs#1341）: `applies` が true の記録は、`adjudication` の代わりに `standing`（`{"words": "64-1-a 64-2-a", "at": "2026-12-25 02:54 JST ごろ", "rule": "MirumeAI/development-docs#1341"}`）を書けます。値は道具が固定して持つ `STANDING` と言葉・日時・決まりの番号まで同じときだけ受け（固定を変えるのは、この道具を変える PR だけ）、`adjudication` との両方は書けません。PR の正味の差（基準の main から head。名前の変更は前と後の両方の道）に守りの網のファイル（`STANDING_DIRS`: `.claude/` の下。`STANDING_NAMES`: `settings.json`・`settings.local.json`・`gate_record.py`・`test_gate_record.py`・`customer-profile.yaml`。`STANDING_RULES`: development-docs の `CLAUDE.md`・`pull_request_review.md`。道のどの段でも・大文字と小文字を区別しない）があれば止まり、今どおり PR と head を名指しした人の言葉を求めます。動いている `gate_record.py` が今の正本の main の物と同じことも照らします（固定を戻した後の古い clone で受けないため）。Reviewer の結果・In-PR の残り・読み・守りの境のファイル・人の確認の場面の照らしは、既定の承認でも今どおりです。門の記録には、既定の承認で merge すること・決まりの番号・決定の記録・後から戻す PR を頼めることを書きます。据え付けた機体・本番・データを動かす・消す操作とタグは、既定の承認の外で、道具が見ない条件です
- **取り込みだけの head の変化**: merge する head が main を取り込んだ merge のとき、決まりの (1)〜(5) が全部通ったときだけ（守りの境のファイルを取り込んだときは、PR の正味の差が変わらず、それを変えた main の commit がどれも門の記録を持つ PR の Squash and merge と GitHub で辿れるときだけ）、前の head の Reviewer の結果と人の判断（Reviewer を立てていない記録では人の判断だけ）を引き継ぎます。外れたら今の門（Reviewer を立てたときは確かめ直しと、merge する head を名指しした人の判断）へ戻します。このときと正本の進みの照らしでは、動いている `gate_record.py` が今の正本の main の物と同じことも照らします
- **人の確認の場面**: `customer-profile.yaml` を変える PR と、検査が `PROFILE EXPANSION DETECTED` を出した PR で止まります（人の確認は道具の外）。後の方は、検査の出力の `段ごとの記録:` の場所の `summary.json` がこの PR・head・PASS・基準・正本と合うときだけ、リンクを辿らずに読みます（顧客 Repository で読めなければ止まり、ほかは知らせるだけ）

**`gate --sync`**（写しの同期の PR）: `--record` の代わりに渡し、上の機械の条件と決まりの同期の行の (a)〜(d)（差が写し〔`copy_sync_check.SHARED`〕の中身の置き換えと決まった 3 つの形だけ・中身が固定の commit とバイトまで同じ・道が `.ci-copy-allow` に無い・出どころを辿れる）を照らします。全部通ったときだけ、Reviewer A・B と人の判断を「省く（写しの同期・道具の照らし）」門の記録を作ります（ガードの写しは前と後の hash と merge の後の確かめを書き添える）。1 つでも外れたら、文を作らずに止まり、人の判断を省かずに今の門（`--record`。写しの部分も中身で「人の判断が要る変更」の表に当てはめ、当たるときは人の判断を取る。Reviewer A・B は人が頼んだときだけ立てる。）へ戻すと出します。照らしの道具（`gate_record.py`・`copy_sync_check.py`・`sync_copies.py`）が正本の main と違えば照らしません。

**`pin-bump`** は作業ツリーの固定の印を origin の main（か `--to`。前の固定の子孫・main の祖先・固定を知る commit だけ）にし、本文の節（入った PR・正本の検査が読む物が変わったか・守りの境のファイルと人の判断が要るか）を書きます（commit・push はしない）。`gate` は、差が印のファイルだけの PR を印を上げる PR として照らし、守りの境の照らしを上げる範囲の差に当てます。

**merge の命令**は作業ツリーに `cd` せず git を流さず、PR の Repository の GitHub の main と正本の main（ほかの Repository の PR は印のファイルの blob）が門の記録の時と同じときだけ、`gh pr merge <番号> -R <owner>/<名前> --squash --match-head-commit <head>` へ進みます（どの場所からでも流せる）。

**名前を伏せる Repository の投稿と merge の命令**（#690）: 顧客 Repository（`KNOWN` に無いもの）の PR では、`gate` は門の記録の投稿の命令と merge の命令を、`merged` は merge の後の記録の投稿の命令を、名前を含まない形で画面に出します（前の `<--out>.merge` のファイルは書きません）。どの命令も作業ツリー（第 1 引数）に `cd` し、`-R` を書かず、名前を含む出力（投稿の URL・`gh pr ready`・`gh pr merge` の標準エラー・照らしの gh の標準エラー）を捨てます。投稿の命令は、PR の head が門の head（`merged` は固定した head）と同じときだけ `gh pr comment <番号> --body-file <--out のファイルの絶対の道>` へ進みます。merge の命令は、PR の Repository の GitHub の main を `gh api 'repos/{owner}/{repo}/commits/main'`（gh が作業ツリーの remote から owner と repo を埋める）で、正本の固定の印を上と同じ形で照らしてから、`gh pr ready <番号>`（Draft のとき）と `gh pr merge <番号> --squash --match-head-commit <head>` へ進みます。違う Repository の中で流しても、main と head の照らしで止まります。作業ツリーの道に Repository の名前かその語（`-` などで分けた語。`customer` は除く）が入るときは、道を出さないので `cd` の無い形を出します（`cd <作業ツリー> && ` を前に付けて 1 つの命令にして流す）。`--out` の道は画面に出るので、名前の入らない道にします。

```bash
python3 $G gate <作業ツリー> --pr 42 --rv-log <検査の出力> --sync --out <道>/gate.md   # 画面に投稿の命令と merge の命令が出る
# 門の記録の中身と道具が見ない条件を確かめてから、出た命令を出た文字のまま、1 回に 1 つずつ順に流す（形は次のとおり）
cd <作業ツリー> && [ "$(gh pr view 42 --json headRefOid --jq .headRefOid 2>/dev/null)" = "<head>" ] && gh pr comment 42 --body-file <道>/gate.md > /dev/null 2>&1
cd <作業ツリー> && [ "$(gh api 'repos/{owner}/{repo}/commits/main' --jq .sha 2>/dev/null)" = "<main>" ] && [ "$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)" = "<印の blob>" ] && gh pr ready 42 > /dev/null 2>&1 && gh pr merge 42 --squash --match-head-commit <head> > /dev/null 2>&1
```

- 出た命令は、ガード（`.claude/hooks/guard-main.sh`）が中の gh を読める単純な形です（`test_gate_record.MergeCommandGuardTest` が、作業ツリー・写しの同期の状態の置き場の Core の作業ツリー・共通ルールの clone の隣・家から通すことを照らす）。ファイルに書いて `bash <ファイル>` で流す形は、ガードがファイルの中の書き込みを読めないので使いません
- 終了コードが 0 でなければ、照らしが外れたか GitHub が断ったので、何も出さずに止まります。確かめるときも、名前の出ない形（作業ツリーで `gh pr view <番号> --json state,headRefOid`）で読みます
- merge の列の道具（`merge_queue.py`）も、名前を伏せる Repository の列の置き場に、門の記録の投稿の命令・merge の命令・merge の後の記録の投稿の命令を、同じ関数で同じ形に書きます（#693。下の「merge の列」）
- **道の照らしの限り**（#693）: 作業ツリーの道に名前が入るかは、PR の Repository の名前そのものと、英数字のほかの字（`-`・`_`・`.`）で分けたその語（`customer` は除く）が、道のどこか（家などの上の段の dir の名前も）に字の並びとして入るか（大文字と小文字・全角と半角を区別しない）だけで照らします。顧客のほかの呼び名（会社の短い呼び名・日本語の名前・略した名前）と、Repository の名前の語を含まない案件のフォルダの名前は見分けず、その道の作業ツリーでは `cd` の付いた形（道が出る）になります。名前を伏せる Repository の作業ツリーはそうした呼び名の入らない道に置くか、出た命令を流すことだけに使い、報告・引き継ぎ・Issue と PR・commit の文に写しません。短い語が上の段の dir の名前に当たったときは、`cd` の無い形になるだけです（名前は出ない向き）。照らしを広げる（ほかの呼び名を照らす・道をいつも出さない）のは、門の記録の道具（守りの網のファイル）を変える PR で、PR と head を名指しした人の判断が要ります

顧客 Repository（`KNOWN` に無いもの）の文は画面に出さず `--out` に書きます。**道具が止まらないことは、門の条件を満たすことや人の確認が要らないことの根拠になりません。** 道具が見ない条件は決まりの文書の「Merge の門」にあり、人の確認が要る PR・base が main でない PR（LEGACY の長期 Branch など。道具が止まる）・PR のコメントの形の人の判断は、同じ文書の「道具の外で書く門」で書きます。

## merge の列（`merge_queue.py`）

承認済みの Pull Request を、 Repository ごとの 1 本の列で、 main の取り込み・正本の検査・門の記録の文の用意まで進めます（#606）。 先の Pull Request の merge で main が進んだときの、 取り込みの重ね（引き継げなくなる）・同じ Repository の検査の重なり・main の動きの見落としを、 道具が防ぎます。 **道具が GitHub に書くのは、 作業 Branch への取り込みの push だけです。** 門の記録の投稿と merge は、 道具が用意した文と命令を、 Agent が中身と道具が見ない条件を確かめてから流します（決まりは今のまま）。

```bash
Q=<この Repository の clone>/scripts/ci/merge_queue.py
python3 $Q plan --queue queue.json                 # 並べる（読むだけ。顧客 Repository は --out）
python3 $Q next --repo MirumeAI/<名前>              # 先頭を取り込み・検査・門の記録の文の用意まで（顧客 Repository は --notified）
python3 $Q status --repo MirumeAI/<名前>
python3 $Q drop --repo MirumeAI/<名前> --pr 12 --reason "今日は merge しない"
```

- 列の JSON は `[{"pr": 12, "worktree": "<作業ツリー>", "record": "<門の記録の JSON>", "rv_log": "<任意>", "wheelhouse": "<任意>"}, ...]` です。`record` は `gate_record.py gate --record` に渡す物と同じ形（人の判断の言葉と日時・Reviewer の結果・follow-up）で、 1 つの列は 1 つの Repository です
- `wheelhouse`（任意。 #665）は、 製品の job を有効にした顧客 Repository の Pull Request で、 作業ツリーが案件のフォルダの直下に無いときに、 利用者の承認を受けた正本の束の置き場（案件のフォルダの `wheelhouse/`。 #648 の決定 58-1-a・58-6-a）を渡します。 `next` は列の検査に `--wheelhouse` で渡します（読むだけ。 無ければ今までどおり渡さず、 検査の道具が作業ツリーの隣の `wheelhouse/` を探します）。 置き場が dir でなければ、 その Pull Request を列に入れない・外します。 置き場の道は列の状態のファイル（本人だけが読める物）にだけ書き、 出力・知らせ・外す理由・門の記録の文に出しません（案件のフォルダの名前が入るため）
- `plan` は、 門の記録の道具の照らし（記録の JSON の読み・人の判断の名指し）を使い、 列に入れられない Pull Request（開いていない・作業ツリーが head と違う・commit していない変更・In-PR の残り・名指しの head が今の head でもその 1 つ目の親でもない・日時を読めない・立てた Reviewer の結果が無いか 0 でない・利用者の既定の承認なのに PR の正味の差に守りの網のファイルがある）を理由とともに外します。 順は人の判断の日時の古い順で、 人の判断の要らない Pull Request（利用者の既定の承認の Pull Request も）は後に番号の順、 この Repository の Pull Request で正本の検査が読む物（`gate_record.CANON_NOT_READ` の外）を変える物はどれよりも後です
- `next` は列の先頭の Pull Request だけを進めます。 main が確かめた head（人が名指しした head・Reviewer が見た head）の基準から進んでいれば、 作業 Branch に main を 1 回だけ取り込む merge commit を作って push し（force しない。 衝突したら取り込みをやめる。 確かめた head の後に取り込みが既にあり main がまた進んでいれば、 2 回目は引き継げないので止める）、 新しい head で正本の検査を流し、 門の記録の道具（`gate --record`）で門の記録の文と merge の命令を列の置き場に用意します。 止まった Pull Request はその Pull Request だけ外し（理由は `status` に出る）、 次へ進みます。 検査の揺らぎの流し直しは道具はしません（3 つの条件を Pull Request に書いてから Agent が流し直し、 列に入れ直す）
- 用意した文の Pull Request を Agent が merge したら、 もう一度 `next` を流すと、 merge の後の記録の文（`gate_record.py merged` と同じ。 固定した head は用意した head。 `merged-<番号>.md`）を列の置き場に用意して、 済みにして次へ進みます（用意できなければ、 そう知らせて進むので、 `gate_record.py merged` で作ります。 `next` は Pull Request を作業ツリーで読むので、 作業ツリーは merge の後の `next` まで残します）。 まだ開いていれば待ちます（終了コード 3）
- **名前を伏せる Repository の命令**（#693）: 名前を伏せる Repository（`gate_record.KNOWN` に無い物）の列では、 門の記録の投稿の命令（`gate-<番号>.post`）と merge の後の記録の投稿の命令（`merged-<番号>.post`）も列の置き場に書きます。 形は門の記録の道具が画面に出す物と同じで、 同じ関数（`gate_record.post_command`）で作ります（作業ツリーに `cd` し、 `-R` を書かず、 PR の head が門の head か固定した head と同じときだけ投稿し、 出力を捨てる。 上の「名前を伏せる Repository の投稿と merge の命令」と「道の照らしの限り」）。 merge の命令（`gate-<番号>.merge`）は門の記録の道具が同じ形で作ります。 `next` の出力と `status` に、 命令のファイルの道（置き場の名前は Repository の名前の hash）を出します。 Agent は、 中身を確かめてから、 ファイルの中の命令を出た文字のまま 1 回に 1 つずつ順に流します（`bash <ファイル>` で流さない。 ガードがファイルの中の書き込みを読めない）。 名前を伏せない Repository では投稿の命令を用意しません（今までどおり）
- 顧客 Repository の列は、 merge の前に案件のセッションへ知らせたことを示す `--notified` が無ければ、 検査の後・門の記録の文の前で待ちます（終了コード 3。 知らせてから `--notified` で流すと検査は流し直さない）。 文と出力に Repository の名前を出さず、 `plan`・`status` は `--out` に書きます
- この Repository の列で正本の検査が読む物を変える Pull Request は、 同じ利用者のほかの Repository の列に済んでいない Pull Request があれば待ちます
- 同じ Repository の列は同じ利用者の中で 1 本だけです（利用者の cache の `mirumeai/merge-queue/<Repository の名前の hash>/lock`）。 列の状態・検査の出力・門の記録の文と merge の命令（名前を伏せる Repository の投稿の命令と、 merge の後の記録の文も）は同じ置き場に本人だけが読める形で置きます
- **列を流す時**は決まった時（1 日 2 回）です（検査の重なりを時で分ける）。 道具は時を強いません
- 正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、 試験（`test_merge_queue.py`）はこの Repository の検査だけが流し、 道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

## 写しの照合と同期（`copy_sync_check.py`・`sync_copies.py`）

各 Repository へ写す物（ガード〔入口 `guard-main.sh` と主の script `guard_main.py` の組〕・顧客案件の据え付けの道具とその試験・顧客案件の納品書類の作業場所と社内向けの技術仕様書の置き場の `.gitignore`〔技術仕様書の置き場の物は、技術仕様書を作る案件だけが置く。#436〕）の一覧は `copy_sync_check.py` の `SHARED` です。写しは各 Repository で直さず、正本を直して同期の Pull Request で配ります（[README](../../README.md) の「変えるとき」）。検査の道具・Issue Form の道具・開発の機体の venv の道具は写さず、正本から流します（版の記録の検査 `release_record_check.py` の写しも消しました。#406）。

- **照合**（`copy_sync_check.py`）: 各 Repository の写しが正本とバイトまで同じかを照らします。ほかの Repository の検査では、固定の印の commit の写しと比べます（検査が固定の commit の木を正本として渡す）。意図して違える道は、その Repository の `.ci-copy-allow` に理由つきで書きます
- **同期**（`sync_copies.py`）: 写しを持つ Repository へ、写しを固定の commit の中身に合わせる Pull Request をまとめて作ります（`plan` は見るだけ。`apply --source <正本の PR の番号>`・`cleanup --source <番号>`）。写しの中身を入れた正本の Pull Request が固定に入るまでは、印を上げてから同期します
  - 写しを持たない Repository に写しを足しません（今ある案件へ新しい写しを足すのは、案件ごとの Pull Request）。ただし組の写し（`copy_sync_check.PAIRS`。ガードの入口と主の script）は、前の物を持つ Repository に後ろの物が無ければ足します（入口は主が無いと全部の命令を拒否する。#604）
  - やめた写し（`RETIRED`。ガードの回帰テスト `test_guard_main.sh`。全部の件は正本の検査が流し、ほかの Repository の再利用 workflow の段は正本の回帰テストを流す。#599）は照合せず、持つ Repository の同期の Pull Request で消し、それを確認なしに流す設定の許可の行も `.claude/settings.json` から外します（#604）。写しを足す・消す差と許可の行を外す差は、`gate --sync` が決まった 3 つの形だけを照らして通します（#611）
  - `apply` は、写しを書く前にその回の変更（写しの中身・消す物・設定の許可の行を外した中身）を全部組み立てて照らし、書く途中か commit までに止まったら、その回に道具が書いた物だけを作業ツリーと index から戻してから止まります（流し直しが書きかけで止まらない。人が書いた変更は書く前に止まり、道具は戻さない。#624）。Ctrl-C で止めたときは、子の検査の道具の後始末を待ちます。`cleanup` は、検査の作業の置き場を使う process が無いことを確かめてから消します（#432）
  - 名前を伏せる Repository（顧客 Repository）の同期の Pull Request は、`apply` の出力が示す伏せていない記録（状態の置き場の `runs/<…>/logs/<別名>-rv-<head12>.gate.log`。本人だけが読める。そのまま表示しない）を `gate --sync` の `--rv-log` に渡します（伏せた記録は Repository の名前が崩れて読めない）。同期の道具は、検査が門に渡せる形で PASS したときだけこの記録を作り、今の head の物が無ければ `apply` が検査を流し直して作ります。門の記録の投稿と merge は、`gate --sync` が画面に出す名前を含まない命令（同期の作業ツリー〔状態の置き場の別名の道〕に `cd` する形。上の「門の記録と頼みの文」の節の「名前を伏せる Repository の投稿と merge の命令」。#690）を、出た文字のまま流します。マシンビジョンの 2 つの Core（`GDM-machine-vision`・`GDM-machine-vision-engine`）と開発サーバの入口の Repository（`dev-portal`）・開発サーバのコンテナの雛形の Repository（`docker-setup`）は名前を伏せません
  - 約束の配布物の在る Core の版を選んだ Repository の検査は、製品の段 0 が Product Release の束の置き場（検査の道具の `--wheelhouse`）を要ります。同期の作業ツリーは案件のフォルダの外にあるので、`apply --wheelhouse <別名>=<道>`（何度でも）で、その別名の検査にだけ素通しします。渡すのは人の承認を受けた束の置き場だけで、道は絶対の道の dir に限ります。外れたら何かを作る前に止まり、道は状態・本文・記録に残しません（#789）
  - origin が両 Core の改名の前の名前（`PDM`・`Image-Acquisition-PDM`）の URL の clone は受けません（状態の置き場の clone を消すか、origin を今の URL に直してから流す）

## 再利用 workflow のガードの回帰テストの広さ（`guard_test_scope.py`）

ガードの回帰テストの全部の件は、この Repository の検査（`basic-checks.yml` の basics。再利用 workflow を使わない）が正本のガードに流します。再利用 workflow の段「guard-main.sh の回帰テスト」は、呼び手のガード（`.claude/hooks/guard-main.sh`）が正本とバイトまで同じなら、呼び手の設定（`.claude/settings.json` のガードのフック。写しの照合の対象でない）を照らす件だけを流し、呼び手がこの Repository のとき・ガードが正本と違うとき（無い・symlink・`.ci-copy-allow` で外した物も）は全部の件を流します（#599）。ガードが正本とバイトまで同じかは、写しの照合の段（`copy_sync_check.py`）も照らします。各 Repository の workflow の入力（`run-guard-test`）は変わりません。

## 変異の確かめの仕組み（`mutation_engine.py`・`mutation_check.py`）

- **`mutation_engine.py`**: テストが本当に検証しているかを、守りを壊して確かめる仕組みです。行ごとに時間の上限（既定 180 秒。Core は表の `row_timeout` で変える）を置き、過ぎた行は処理の組ごと止めて名指しし、守りの不合格と分けて知らせて残りの行を流します（時間で止めた行だけなら終了コード 3。#475）。仕組み自身を壊す行は、この Repository の CI が `python scripts/ci/mutation_engine.py self` で流します（#406）。Core は写しを持たずに正本から読みます（次の節）
- **`mutation_check.py`**: この Repository の道具の守りを 1 つずつ壊して、その道具の試験が落ちることを確かめる変異の表です（Core の表と同じ形。現場の値の混入の検査・開発の venv の道具 `dev/make_venvs.py` のプラットフォームの試しの venv と組の作業ツリーと `--release` の守り・顧客 Repository の変異の表を流す道具・Core の決め打ちの検査・門の記録の道具・据え付けと束の道具が Python の版を判定側の束の記録から決める守り・依存を載せた試しの束の守りなど）。この Repository の CI が流します

## 変異の確かめの仕組みを正本から読む（`MIRUMEAI_DOT_GITHUB`）

Core は変異の確かめの仕組み（`mutation_engine.py`）を写さず、正本（この Repository）の clone から読めます（#406 の段 2。#509）。

- `MIRUMEAI_DOT_GITHUB` は、正本の clone の根（この Repository を取った dir）です。Core の変異の表（Core の `scripts/ci/mutation_check.py`）は、`$MIRUMEAI_DOT_GITHUB/scripts/ci/mutation_engine.py` を module の名前 `mutation_engine` で読み（`sys.modules` に置く）、渡されない・そこに仕組みが無いときは表を読まずに止まります（黙ってほかの仕組みで流しません）。表の置き場に仕組みの写しを置かず、表の file に `MIRUMEAI_DOT_GITHUB` の名前を書きます（先に流す道具は、写しが無く、この名前を書いた表を、写しを持たない表として読みます）
- Core の workflow: 変異の job と、表を読む試験の段で、正本を取って渡します。取る所は Core の木の中の別の git にすると、変異の写し（`mutation_engine.copy_repo` は git の一覧を写す）に入りません

  ```yaml
      - uses: actions/checkout@v4
        with:
          repository: MirumeAI/.github
          path: .mirumeai-dot-github
      ...
      - name: 守りを壊してテストが落ちるか（表の 1/11）
        env:
          MIRUMEAI_DOT_GITHUB: ${{ github.workspace }}/.mirumeai-dot-github
        run: python scripts/ci/mutation_check.py --part 1/11
  ```

  手元の正本の検査（`run_required_verification.py`）は、この checkout を、記録の行の正本の ref の新しい clone に置き換えて流します
- 手元: 正本の clone の根を渡します（`MIRUMEAI_DOT_GITHUB=<この Repository の clone> python scripts/ci/mutation_check.py --part K/N`）。先に流す道具は、自分を置いた clone の根を渡します（上の「先に流す検査」）
- 仕組み自身を壊す行（`ENGINE_MUTATIONS`）は、写しを持たない Core の表には足しません（Core に当てる先が無い）。この Repository の CI が `python scripts/ci/mutation_engine.py self` で流します。Core の表から外れたこの Repository の道具の守りを壊す行は、この Repository の表（`scripts/ci/mutation_check.py`）に置きます
- 秒の表を作り直すときは、出力の置き場を渡します（`python <この Repository の clone>/scripts/ci/mutation_engine.py seconds --out <Core の clone>/scripts/ci/mutation_seconds.json <変異の job の記録>...`）。渡さないと、仕組みと並ぶ置き場（この Repository の clone の中）に書きます

## 顧客 Repository の変異の表（`case_mutation.py`）

顧客 Repository は変異の表（`tests/mutation_table.py`。雛形にある表から始める。雛形の表は、雛形の試験の守りを壊す行〔Core の内部を読まない試験の試しの道具のコードの照らし。#586〕を持つ）だけを持ち、道具（`case_mutation.py`）と変異の確かめの仕組み（`mutation_engine.py`）は写さず、この Repository の clone から流します（#446）。守りを足した・直した顧客 Repository の Pull Request で、変異を手で書く代わりに表に行を足して流します。

```bash
<案件の試験の依存を入れた python> <この Repository の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー>
<同じ python> <この Repository の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー> --list   # 表を照らすだけ
```

- 表の行は Core の変異の表と同じ `(説明, 壊すファイル, 置換前, 置換後, 落ちるべき検査)` です。道具は表を実行せず、字と括弧のデータとして読みます（`MUTATIONS = [...]` の 1 つの代入と頭の説明の文のほかは断ります）。壊すファイルと `script:` の道は根からの道だけで、正本の写し（`copy_sync_check.SHARED`）は壊す先にしません
- 壊すのは一時の写し（仕組みの `copy_repo`。commit していない変更も入る）の上だけです。流す前と後の HEAD と `git status` を比べ、変わっていたら不合格にします。試験は、道具を流した python で、umask 022 で流します（#527 と同じ）
- 終了コードは仕組みと同じ（0 合格・1 守りの不合格か作業ツリーが変わった・2 流せない・3 時間で止めた）。合格で、流す前に commit していない変更が無いときだけ、記録の行（`変異の確かめ（案件の表）: PASS — head …`。head・表の行の数と sha256・この clone の commit・Python の版・umask。顧客の名前と道は入れない）を出します
- **Required Verification ではありません。** 顧客 Repository の検査（再利用 workflow）はこの道具を流しません（流すかは決めていません。#446）。門の記録にも使いません。正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、試験（`test_case_mutation.py`）はこの Repository の検査だけが流し、道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

## Core の決め打ちの検査（`hardcode_check.py`）

Core の新しいコードで決め打ちを足さない決まり（development-docs の `03_customer_development/core_extensibility.md` の 4 章）を照らす検査です（#585）。道具はこの置き場の 1 つで、各 Core は設定と基準の表（1 つのファイル）だけを持ちます。照らす Repository のコードは AST で読むだけで、import も実行もしません。出すのはファイル・名前・規則・数か長さだけで、文字の中身・数の値・守りの印の理由は出しません。

**基準の表の置き場と形**（Core の側の物は、Core ごとの Pull Request で作ります）:

- 置き場は各 Core の `scripts/ci/hardcode_baseline.json`（道具の `BASELINE`。BOM なしの UTF-8 の JSON）です。照らすパッケージと長さの目安の設定と、今ある当たりの表を 1 つのファイルに持ちます。`scripts/ci/` の下なので、門の記録の道具の守りの境のファイル（`gate_record.GUARD_DIRS`）に入ります
- 頭の設定は `schema`（1）・`method`（表を作った数え方の版）・`packages`（照らすパッケージ。Core の根からの相対の道。dir か .py）・`function_lines`・`module_lines`（長さの目安。決定 6-3 の関数 100 行・モジュール 1,000 行より緩められません）です
- `entries` は今ある当たりを 1 行に 1 つ、`(file, name, rule)` の順（Python の文字の並び）に並べ、重ねません（6-2）。長さの規則（`function_length`・`module_length`）は `length`、ほかの規則は `count` を持ち、足した行は `reason`（理由）を持ちます。守りの印で外した物（`closed_table_guarded`）は入れません。ほかの鍵は断ります

```json
{
 "schema": 1,
 "method": 4,
 "packages": ["src/<パッケージ>"],
 "function_lines": 100,
 "module_lines": 1000,
 "entries": [
  {"file": "src/<パッケージ>/a.py", "name": "TABLE", "rule": "closed_table", "count": 1},
  {"file": "src/<パッケージ>/b.py", "name": "run", "rule": "function_length", "length": 180, "reason": "<足した理由>"}
 ]
}
```

**流し方**:

```bash
python3 <この Repository の clone>/scripts/ci/hardcode_check.py --root <Core の clone>            # 照らす
python3 <この Repository の clone>/scripts/ci/hardcode_check.py --root <Core の clone> --shrink   # 表を減る向きにだけ直してから照らす
python3 <この Repository の clone>/scripts/ci/hardcode_check.py --root <Core の clone> --package <パッケージ> --draft <書く道>   # 初めの表の下書き
python3 <この Repository の clone>/scripts/ci/hardcode_check.py --root <Core の clone> --package <パッケージ> --count            # 数えるだけ（止めない）
```

- 各 Core の検査は、Core の workflow の再利用 workflow の呼び出しに入力 `run-hardcode-check: true`（既定 false）を渡して流します。段は引数なしで、`CI_ROOT` の Core を照らします（基準の commit は渡しません。6-2 の a）。手元の正本の検査（`run_required_verification.py`）も同じ段を流します
- **止まる**（終了コード 1）のは、表に無い当たり・表の当たりが消えた（表から消す）・数の規則で数が表と違う（増えた = 新しい当たり。減った = 表の数を下げる）・長さの規則で長さが表を超えたときです。長さが縮んだときは止めず、`--shrink` で表を下げられると出します。止まる文には決まり（表に足す・数や長さを上げるのは、理由を表の行の `reason` と Pull Request の本文に書いたときだけ。消えた・減った当たりは表から消す・下げる。守りの表は行の印で外す）を出します。**道具は、足した行に理由があるかを照らしません**（基準の commit に頼らないため）。Pull Request で確かめます
- **照らせない**（終了コード 2）のは、表が無い・表の形の誤り（鍵・並び・重なり・目安を緩めた・規則の名前）・道が無い・Python として読めないファイルのときです
- `--shrink` は、消えた当たりの行を消し、数と長さを今の値まで下げ、`method` を今の版にして表を書き直します（足さない・上げない）。`--draft` は今の当たりで表を作り、既にある道には書きません（今ある表は `--shrink` か手で直します）
- 閉じた値の表のうち守りの表（`core_extensibility.md` の 2 章の「変えない」）は、行の印 `# 守り: <理由>` で外します（決定 6-4。#583 の形のまま）
- **Web の経路の登録**（数え方の版 2）: 経路の飾り（同じモジュールで `fastapi.APIRouter(...)` だけを置いた名前〔経路の表〕の上の `get`・`post` などの飾り）・`APIRouter(...)`・`Depends(...)`（引数の中の呼び出しも）は数えず、`APIRouter(...)`・`Depends(...)` を小文字の名前に置いても大域の状態に数えません。FastAPI のアプリ（経路の表でない物）への足し込み（`include_router`・`add_middleware`・`mount` の呼び出しと、`middleware`・`on_event`・`exception_handler` の飾り・アプリの上の経路の飾り）は数えます。見分けは名前によらず、同じモジュールで何を置いたかで行います（import した物・ほかの物も置いた名前は経路の表と読みません。import した物は、数え方の版 4 から下の「包みの子の経路の表」で辿ります）。経路の表の上でも、経路の飾りのほかの呼び出し（`router.include_router(...)`・`router.dependencies.append(...)` など）は数えます
- **ほかのモジュールの型**（数え方の版 3。2026-12-25 の利用者の決定 62-1-a。#659）: 照らすパッケージの中のほかのモジュールの、モジュールの段の NamedTuple・dataclass を作る呼び出しも、同じモジュールの物と同じく読み込みの時の呼び出しに数えません。コードを読み込まないので、照らすパッケージの中のファイルを読んで決めます（モジュールの名前は `__init__.py` のある dir をパッケージと読んで上へ辿った物）。呼び出す名前の頭がモジュールの段で 1 回だけ import で縛った名前で、import の先（絶対・相対・別名・モジュールの属性。import で受け渡した名前は 8 段まで辿る）が、そのモジュールの段で 1 回だけ定義した NamedTuple・dataclass のクラスのときだけです。照らすパッケージの外の物・ほかのモジュールの関数とふつうのクラス・クラスの上のメソッド（`Row.make()`）・縛り直した名前・`*` の import のあるモジュールの名前は、今どおり数えます。大域の状態（呼び出しの結果を小文字の名前に置く物）は今どおり同じモジュールの NamedTuple だけを外します
- **包みの子の経路の表**（数え方の版 4。決定 3-a の読みを包みに広げる。#741）: 照らすパッケージの中のほかのモジュールの経路の表を import して足す経路の飾り（包みの子 `_router` に置いた 1 つの `router` に、ほかの子が `@router.get(...)` で経路を足す形）も、同じモジュールの経路の表と同じく数えません。辿り方は上の「ほかのモジュールの型」と同じです: 飾りの相手の頭がモジュールの段で 1 回だけ import で縛った名前で、import の先（絶対・相対・別名・モジュールの属性〔`_router.router`〕。import で受け渡した名前は 8 段まで辿る）が、そのモジュールの段で `fastapi.APIRouter(...)` だけを 1 回だけ置いた名前（ほかの代入・`global` で縛り直していない。`*` の import のあるモジュールは辿らない）のときだけです。辿れない物・照らすパッケージの外の物・ほかの物も置いた名前・縛り直した名前・FastAPI のアプリ（ほかのモジュールの `app` への足し込みも）は今どおり数え、経路の表の上の経路の飾りのほかの呼び出し（`router.include_router(...)`・`router.dependencies.append(...)`・`@router.on_event(...)` など）も今どおり数えます
- **正本の検査が読む物**です（`scripts/ci/` に置くので、`gate_record.CANON_NOT_READ` の外）。道具を変えると、ほかの Repository の正本の検査が流し直しになります。数え方を変える（`METHOD` を上げる）と両 Core の表を直す Pull Request が要ります（減った当たりは `--shrink`、増えた当たりは理由をつけて足す）。merge の順を考えます
- 試験は `test_hardcode_check.py`（この Repository の検査の tools の job）、道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

## 標準の置き場と生成物の検査（`standard_layout_check.py`）

顧客 Repository の置き場と Git に入れる物が、開発の標準（1 章の置き場・3 章の「生成物は Git に入れない」）から外れていないかを照らします（#404。再利用 workflow の入力 `run-standard-layout-check`〔既定 true〕で流す）。

- **止める**のは、Pull Request が足した生成物の形（PDF・Office の文書・圧縮・モデルの重み。試しの道具のコードの置き場 `experiments/` の下だけは、画像と数の配列〔`.npy`・`.npz`〕も。#586）と、雛形の根と正本の `docs/マニュアル_仕様書/.gitignore`・`docs/技術仕様書/.gitignore`（#436。写しを置く前の案件でも正本の型で照らす。実行のときに正本のファイルを読む）が外す形のファイルと、雛形と決まりの外の根の置き場です
- **開発の版の固定**（根の `versions.dev.yaml`。#705）: 決まりは「顧客 Repository の `main` には入れない。試す Issue の作業ツリーだけに置く」（development-docs の `03_customer_development/customer_specific_development.md` の「開発中の固定」）なので、決まりが認める物の一覧（`ALLOWED_ROOT`）に入れず、Pull Request が足した物・変えた物（中身・mode・種類）と、基準では例外だったのに宣言を変えて例外の外にした物を、事業の雛形の有無によらず止めます（止める行に替え方を出します）。基準から変えずにある物は止めずに知らせ、根の置き場の外れに数えます（事業の雛形がある案件。雛形の無い案件は根の並びを数えるだけ）。決まりの例外はマシンビジョンの案件（`versions.yaml` の `core_set: machine_vision`。目標構造の「マシンビジョンの案件の例外」）で、Pull Request では基準と HEAD の両方の宣言がその組のときだけ外します（宣言を変えて緩めない）。数の行の形は変えていません（止めた数は `pr_stopped_root` に入ります）
- **数える**のは今ある外れで、止めずに物差しが読む 1 行の JSON（`standard-layout-counts:`。名前・道・値を入れない。development-docs#967）で出します
- 顧客 Repository かは名前（`customer-` で始まる）で見分け、ほかの Repository では照らしません。事業の雛形の無い案件（`versions.yaml` の `core_set: machine_vision`）は根の並びを数えるだけです。例外の一覧は、道具の中に決まりの文書の根拠つきで持ちます
- 雛形の根の並びと根の `.gitignore` の型は、雛形が正本の検査の読まない物（`CANON_NOT_READ` の `templates/`）なので実行のときに読まず、同じ物を道具（`TEMPLATE_ROOT`・`TEMPLATE_IGNORE`）に持ちます（同じであることは試験が照らす）。正本の検査が読む物です

## 顧客の間の混入の検査（`customer-profile.yaml`）

顧客 Repository の設定に、別の案件の値・ファイル・構成が混ざっていないかを、その案件自身の宣言（根の `customer-profile.yaml`）と照らします（`scripts/ci/customer_isolation_check.py`）。有効にするのは、宣言を置いた顧客 Repository だけです（再利用 workflow の入力 `run-isolation-check: true`。既定は `false`）。新しい顧客 Repository は宣言の値の無い初期形で始まり、始め方は雛形の `templates/customer-project/README.md` にあります。

```bash
python scripts/ci/customer_isolation_check.py --root <顧客 Repository> --report-only
```

PyYAML が要ります。終了コードは 0 が合格（`--report-only` のときは、混入の疑いがあっても 0。最後の行を見る）、1 が混入の疑い、2 が宣言・設定・検査の誤り（照らせないときは合格にしない）です。見るもの（層 1・S1〜S6、新しい形のレシピと機体の設定、納品書類と社内向けの技術仕様書の置き場 `docs/` の原稿と素材〔D。宣言に無い IP と `trig_` で始まる語は不合格。地の文の 4 つの数の版は IP とみなすので `version:` の鍵の形で書く。画像〔.svg を除く〕・PDF・Office の資料・zip は読まず、数を参考に出す〔Git でない根では .gitignore で外れる物も数える〕。文字の形〔.md・.yaml・.txt・.svg など。拡張子の無い名前と点で始まる名前も〕は、中身に NUL があっても文字として照らす。ほかの形で中身の初めの 8000 バイトに NUL のあるファイル〔字形・動画など〕は、大きさによらず 1 MiB ずつ読んで照らし〔NUL を除いた字と、UTF-16 の BOM があれば UTF-16 として読み直した字も。大きさの上限で止めず、上限を超えても照らす〕、当たらなければ数を参考に出す。下のリンクと submodule は断る。根の `Docs/` などの大文字小文字の書き違いの置き場は、`config/`・`dev/` の書き違いと同じく止める〔終了コード 2〕。development-docs#931・#395・#399〕、評価の記録の置き場 `evaluation/`〔E。`docs/` と同じ関数で同じに照らす。所見の符号の頭だけが E。#404〕）は道具の冒頭、運用の決まり（人の確認・宣言の増え方・有効にする順）は development-docs の `03_customer_development/customer_isolation_check.md` にあります。宣言は次の例のように書きます（値は文書用の架空のもの）。

<!-- customer-profile.yaml の例 -->
```yaml
schema_version: 1
project:
  flow: example-flow             # config.json の flow と同じ（inspection で書く案件は inspection: に軸ごと）
  profiles: [example-site]       # config.json の _profile に使ってよい名前
capabilities: {plc: true, nas: false, ai: true}   # 使うかどうか（推測しないので、必ず書く）
equipment:
  cameras:
    - {id: camera1, ip: 192.0.2.11, serial: EXAMPLE-SN-0001}
    - {id: camera2, ip: 192.0.2.12, serial: EXAMPLE-SN-0002}
endpoints:                       # カメラと PLC のほかの宛先。ちょうどの値で書く
  - 192.0.2.50
  - network: 192.0.2.64/28       # 網は本当に要るときだけ。理由を書き、/24 より広い網は書けない（32 個まで）
    reason: 架空の例。機器の IP が DHCP で変わる
plc: {endpoints: ["192.0.2.5:5000"], addresses: [EXAMPLE_D100, EXAMPLE_D101]}
triggers: [trig_example_top, trig_example_side]
faces: [trig_example_top, trig_example_side]
products: [example_product]      # 新しい形の recipes/products/<製品>.yaml のファイルの名前と product
config_files:
  extra:                         # Core が読む決まった名前の外に置くファイル。理由を書く
    - {path: config/gdm-inspection-engine/example_extra.json, reason: 架空の例}
extensions: []                   # 差し込む部品の名前（今は数えて増減を出すだけで、照らさない）
```

- その案件の自分の値だけを書きます（注釈にも、ほかの案件の値を書きません。どの検査も見つけません）。資格情報（パスワード・トークン・鍵）は、値にも注釈にも書きません（値にあると終了コード 2。注釈は検査が読みません）
- 鍵は文字で書き、数で書く値（製造番号など）は引用符で囲みます（YAML では先頭の 0 などが消えます）
- `127.`・`255.` で始まる IP、`0.0.0.0`、Core の鍵 `trig_bit`・`trig_ready` は宣言しなくて構いません。文書用の網（`192.0.2.x` など）は除きません

## 案件のフォルダの片付け（`case_cache.py`・`case_cleanup.py`）

- **`case_cache.py`**: 案件のフォルダの `.cache/` と、共通の道具の cache（利用者の cache の下の `mirumeai/`）の、使い終えた物を片付けます（既定は見るだけ。`--apply` で消す。正本の検査の作業の場所の扱いは上の「merge の前の検査」）
- **`case_cleanup.py`**: 案件のフォルダに残る作業の跡（作業ツリー・手元の Branch・GitHub の Branch・`.cache/` の物）を数えて一覧のファイルに書き、人が一覧から名指しした作業ツリーと手元の Branch だけを消します（既定は一覧だけ。`--remove <名前>` で消す。名前は一覧のファイルにだけ書き、標準出力には数だけを出す）。ガードや許可の判定で止まった消し方を、この道具で回しません（人に名指しで頼む。development-docs の開発の標準の 4 章）
  - 名指しの承認で消す検査の作業の場所の残り（前の版の道具がシステムの一時の置き場に作った `mirume-rv-*` と、利用者の cache の `mirumeai/w/<数>` の止めた検査の残り）は、`--count-leftovers` で数えて控え（名前と同一性〔dev・inode・作られた時刻のナノ秒の値〕を案件のフォルダの `.cache/rv-leftovers.txt` に書き、標準出力には数・番号・数えた時刻と承認の文の形だけを出す）、案件の責任者が承認した後に `--remove-leftovers <数えた時刻> --tmp <数> --w <番号>` で、流れている検査（process と錠）が無いときに、控えと同一性の合う物だけを消します（控えは 1 回で使い切る。#432）
- どちらも正本の検査が読まない物（`CANON_NOT_READ`）です

## Product Release の識別の確かめ（`release_identity_check.py`）

各 Core の Product Release で、版の文字・注釈つきの動かさないタグ・そのタグが指す commit が 1 対 1 に対応するかを確かめます（`preflight` は人がタグを打つ前、`check` はタグの後）。タグを打つのは Core の maintainer（人）だけです。決まりの正本は development-docs の `03_customer_development/release_and_deployment.md` の「Product Release の識別」です。

タグが動いていないかの照らし合わせ（R6 の 3）の正本は、各 Core の照らし合わせの記録 `releases/vX.Y.Z.json` です（GitHub の Release のノートはその写し。MirumeAI/development-docs#621 の 621-1-a）。`--records-dir <Core の releases/>` を渡すと、`drift`・`preflight`・`check` は、最初の版以上の記録ごとに、取り直したタグが記録の `tag_object` と `commit` を指したままか（注釈つきのタグのままか）を照らし、照らした数（`records_checked`）と、記録の無い新しい形の注釈つきのタグ（`unrecorded_tags`。確かめに落ちたタグ・記録を作る前のタグ・配布物を作らなかった版。照らさない）を出します（#680）。記録があるのにタグが無い・違う、記録の `tag` か `version` とファイルの名前の版が合わない、形の崩れた記録（JSON でない・同じ鍵が 2 つ・知らない `schema_version`・40 桁でない SHA・配布物の鍵〔`sha256sums_sha256` と `files`〕の片方だけか形の違い・リンクか dir）、`.json` で終わるのに `vX.Y.Z.json` の名前でない物、dir でない（リンクの）記録の dir は落とします（`.json` で終わらない物と、最初の版より前の番号の記録は読みません）。前の Product Release は、記録を渡すと記録のあるタグから決めます（Release の有無で決めない）。`--releases-json` も渡すと、新しい形の Release のノートの `tag object`・`commit` が記録と同じかも照らし、記録の無い新しい形の Release は落とします（Release の無い版は照らしません）。`check` に `--record <releases/vX.Y.Z.json>`（`--records-dir` と一緒に渡す）を渡すと、記録のタグ・tag object・commit が確かめたタグと同じか（記録の dir の同じ版の記録とも同じか）を照らし、`--notes-out` のノートの配布物の行に、記録の束の `SHA256SUMS` の sha256 とファイルの数を書きます（621-5-a。配布物の無い記録は断ります。置き場の道〔記録の `storage`〕と依存の一覧は書きません）。新しい引数を渡さないときの出力と振る舞いは前のままです。各 Core の手順の命令は、各 Core の Issue で直します。

版の出どころ（`--version-source`）は、`pyproject` なら `pyproject.toml` の `[project].version` です。それが無く、`[project].dynamic` に `version` があり、`[tool.setuptools.dynamic]` が `version = {attr = "<モジュール>.__version__"}` の形（製品のパッケージの形）なら、そのモジュールのファイル（`[tool.setuptools]` の `package-dir = {"" = "<dir>"}` か `[tool.setuptools.packages.find]` の `where` が 1 つの dir ならその下〔両方あれば同じときだけ〕、どちらも無ければ `src/` か根のどちらか 1 つ）の一番上の `__version__ = "<文字列>"` を読みます。`__version__` に結びつく所（代入・`del`・`import`・`global`・`def`・`class`・`except … as`・`match` の `as`）がそれ 1 つでないとき・`globals()` などで名前から書き換えうるとき・式のとき・ファイルが決まらないときは、版の出どころが読めないとして止まります（#329）。置き場の宣言を読めない・ずれる形（`where` が 2 つ以上・`package-dir` と `where` が違う・`setup.py` か `setup.cfg` がある）も、既定に戻らずに止まります。属性から読む形は TOML を読む道具（tomllib）で読むので、Python 3.11 以上で流します。tomllib の無い Python（3.10）では、置き場の宣言を色々な書き方で書けて見落としを塞ぎきれないので、読めないとして止まります（#332）。

## 配布物の束を Release に載せる・取る（`release_bundle.py`）

各 Core の Product Release の配布物（束）は、Core の maintainer（人）が Core の GitHub の Release に載せます（決まりの正本は development-docs の `03_customer_development/release_and_deployment.md` の「Release の配布物」と「手順」の 8。MirumeAI/development-docs#621 の 621-3-a・621-4-a・621-6-a・621-7-a）。載る物は、束の `SHA256SUMS` に載った各ファイル（束の中の道を、英数字と `.`・`_`・`-` だけで頭と終わりが英数字の名前に写した物。`/` と `+` などは `.` に替える）と、そのままの名前の `SHA256SUMS`・`release.json` だけです。この道具は、取った物を名前に頼らず、取った物の sha256 で `SHA256SUMS` の道に戻します（`SHA256SUMS` と `release.json` だけは名前で取る）。どの行にも無い sha256 の物・足りない物・余る物（同じ sha256 の行は、その数だけの物を求める）があれば、何も置かずに止めます。名前が写し方と違う物も sha256 で戻し、その数を出します。どちらの子の命令も、Release を読む前に、タグの違い・下書きのまま・載せ終えた形（`uploaded`）でない物・空の物・1 ファイル 2 GiB 以上の物・1000 個を超える形で止まります。流す gh は `gh release view` と `gh release download`（読むだけ）と、`resume` の `gh api --paginate`（Release の一覧と物の一覧を読む GET だけ）で、Release を作る・載せる・公開する・消すことはしません（#681・#728）。

- **`stage`**（プラットフォームのセッションが、記録の PR の merge の後、Release の日のうちに。手順 8 の 1・2。621-7-a。#684）: 置いた束（正本。読むだけで変えません）から、載せる写し・ノート・命令の案を、まだ無い出力の dir（本人だけが読み書きできる形）に作ります。先に、記録（`--record`。`--records-dir` の中の物で、Core の clone の `--main-ref`〔既定 `origin/main`〕の木の `releases/vX.Y.Z.json` とバイトまで同じ）と束を照らします: `--release` と同じ束の照らし（行の形・道・リンク・余分な物・各ファイルの sha256・撮像側の 2 つの lock・判定側の本体の wheel）・載った物を持たない dir が無い・`SHA256SUMS` の sha256 と行の数が記録と同じ・`release.json` の値が記録と同じ・本体の wheel の行。写した名前が重なる・`SHA256SUMS` か `release.json` と同じになる（どちらも大文字と小文字を区別せずに、GitHub が続く `.` を 1 つにした名前でも数える。`resume` の照らしと同じ規則。#729）・頭か終わりが英数字にならない物、1000 個を超える形・2 GiB 以上の物・空の物があれば、何も作りません。照らしが通ったら、確かめの道具（`release_identity_check.py check` に `--records-dir`・`--record`・`--notes-out`）で `notes.md` を書かせ（`OK:` の行が出たときだけ続ける）、`assets/` に名前を替えた写し（コピー）を作って sha256 を照らし直します。途中で落ちたら出力の dir を残しません。出すのは、載せる物の数・合計の大きさ・`SHA256SUMS` の sha256 と、人（Core の maintainer）が出力の dir の中で 1 回だけ流す `gh release create` の 1 行の命令の案（`--repo MirumeAI/<Core>`・`--verify-tag`〔remote にタグが無ければ作らずに止める〕・題 `Product Release vX.Y.Z`・`--notes-file notes.md`・`assets/` の全部）と、同じ命令を端末から切り離して流す形（下の「切り離して流す形」。#728）だけです。道具は命令を流さず、gh も流しません（流すのは Core の clone の `git show` と確かめの道具だけ）。`--version-source` と `--first-version` は、その Core の Release の確かめと同じ値を渡します。命令が途中で止まったら（Release が下書きのまま残る）、同じ命令を流し直さず（同じタグの 2 つ目の下書きを作るか断られる）、`resume` で照らして続けます

- **`fetch`**（案件のセッションが、自分の案件のフォルダに。621-3-a）: 顧客 Repository の `versions.yaml` を開発の venv の道具（`dev/make_venvs.py`）の `--release` と同じ読み方で読み、Core の節の `tag`・`commit`・`sha256sums_sha256`・`wheel_sha256` が全部あるときだけ取ります（`versions.dev.yaml` は読みません）。案件のフォルダは `--repo` の親です。置き場（`wheelhouse/<Core の置き場>/<タグ>/`）に既にあれば、取らず・書き換えず、`--release` と同じ照らしを流すだけです（前の名前と新しい名前の両方の置き場にあれば止まる）。無ければ、本人だけが読み書きできる一時の置き場（`wheelhouse/` の下）に全部の物を取り、sha256 で束の中の道に並べ、`--release` と同じ照らし（`release.json` の tag・commit・本体の wheel と `wheel_sha256`・束の全部のファイルと `SHA256SUMS`。余分な物とリンクを断る）を流してから置き場へ名前を替え、置いた所で同じ照らしを流して、書き込みの権限と others の権限を外します（dir 550・ファイル 440）。どこかで落ちたら、置いた物とこの道具が作った dir を消して止まります。v0.10.0 までの版（前の名前の置き場の版。Release に載らない）は置きません。ほかの案件のフォルダに置くときは、今どおり先に人に聞きます
- **`verify`**（プラットフォームのセッションが、人が `gh release create` で載せた直後に。手順 8 の 4。621-7-a）: Release の全部の物を本人だけの一時の置き場に取り直し、その Core の `main` の記録 `releases/vX.Y.Z.json` と照らします（物の数が `files` + 2・`SHA256SUMS` の sha256・sha256 で 1 対 1・`release.json` の `version`・`tag`・`tag_object`・`commit`・`wheel`・`wheel_sha256`・`sha256sums_sha256`・`files`・本体の wheel の行）。どこにも置かず、取った物は照らした後に消します。出す行（`tag=`・`assets=`・`sha256sums_sha256=`・`renamed=` と `OK:` の行）は、版の PR のコメントにそのまま写せます。落ちたら Release を直さず、落ちた形を版の PR に記録して人に聞きます（手順 8 の 5）
- **`resume`**（人が流した `stage` の命令が途中で止まり、Release が下書きのまま一部の物だけを載せて残ったときに。Agent か人が流す。#728。MirumeAI/development-docs#1448 の 2-a・3-a）: Release を読むだけで照らし、続きの命令の案を出します。Release を作らない・載せない・公開しない・消さない（流すのは人）。`--out` には `stage` の `--out` に渡した出力の dir を渡します
  1. 先に出力の dir の写し（`assets/`）を照らします（外れたら Release を読みません）: 物が `SHA256SUMS` の各行の写した名前と `SHA256SUMS`・`release.json` とちょうど同じ普通のファイルで、各物の sha256 が行と同じ・`release.json` の `tag` が照らすタグで、`sha256sums_sha256` と `files` が `SHA256SUMS` と同じ・空の物と限りを超える物が無い・写した名前を GitHub の名前（GitHub は続く `.` を 1 つにする。例: `<dir>/.gitkeep` の写した名前 `<dir>..gitkeep` は `<dir>.gitkeep` になる）にしても重ならない（`stage` と同じ照らし）
  2. Release の一覧（`gh api --paginate repos/MirumeAI/<Core>/releases`。下書きは `releases/tags/<タグ>` では返らず、push の権限のある人にだけ見える）から、同じタグの物が、下書きちょうど 1 つ（公開した物・下書きかが分からない物が無い）で、題が `Product Release vX.Y.Z`・pre-release でないこと
  3. 下書きの物の一覧（`gh api --paginate .../releases/<下書き>/assets`）が、どれも載せ終えた形（`uploaded`）・写しの名前かその GitHub の名前・写しと同じ大きさで、GitHub が digest（`sha256:<hex>`）を返す物は写しの sha256 と同じ・同じ写しの物が 2 つ無いこと。digest で照らした数（`checked_by_digest=`）と、digest の無い物を大きさだけで照らした数（`checked_by_size=`）を出します
  4. どれかに外れたら、命令の案を出さずに止まります（終了コード 1。消す・差し替える〔`--clobber`〕案も出さない。人が確かめる）。通れば、足りない物があれば足りない物だけを載せる `gh release upload vX.Y.Z --repo MirumeAI/<Core> assets/<名前>...` の案を、そろっていれば下書きを公開する `gh release edit vX.Y.Z --repo MirumeAI/<Core> --tag vX.Y.Z --verify-tag --draft=false` の案を、切り離して流す形と一緒に出します。続け方は「足す → `resume` をもう一度 → 公開 → `verify`」の順です（公開の案は、そろったと照らした直後に流す）。公開の案は `--latest` を付けません（`stage` の `gh release create` が載せ終えた後に送る公開の要求も `make_latest` を送らないので、latest の扱いが同じになる）。`--verify-tag` は `--tag` と一緒のときだけ効くので、同じタグを `--tag` で渡します
- **切り離して流す形**（`stage` と `resume` の命令の案に添える。#728）: `setsid sh -c '<命令の案>; …' >>release.log 2>&1 </dev/null &` の形で、新しい session で流すので端末を閉じても止まらず、標準の入力を読みません。命令の出力と、始めの行と終わりの行（`== 終わり（終了コード N）`）を、出力の dir の中の `release.log` に書き足します（`assets/` の外なので載せる物に混ざらない）。出力の dir の中で流します（Linux の `setsid` を使う）。前で流すときは、上の 1 行の命令の案をそのまま流します。載せている間に `resume` を流すと、載せている途中の物で止まるので、ログの最後の行を見てから流します
- 出すのは Core の鍵・タグ・数・sha256・案件のフォルダの中の相対の置き場だけで、手元の道は `<案件のフォルダ>` などの記号に替えます。終了コードは 0 合格・1 不合格（何も置いていない）・2 使い方の誤りです
- 試験と網に出ない確かめは、`--from-dir <dir>` で Release の代わりに手元の dir のファイルを読みます（fetch では `--core` を 1 つだけ渡す）

```bash
# プラットフォームのセッションが、記録の PR の merge の後に（Core の clone は main を取り込んだ物。出力の dir はまだ無い dir）
python3 <.github の clone>/scripts/ci/release_bundle.py stage --core <gdm_inspection_engine か gdm_inspection> --tag vX.Y.Z \
    --bundle <置いた束> --core-repo <Core の clone> --records-dir <Core の clone>/releases \
    --record <Core の clone>/releases/vX.Y.Z.json --version-source <VERSION か pyproject> --first-version <X.Y.Z> \
    --out <出力の dir>
# 案件のセッションが、案件のフォルダの中の顧客 Repository の clone から（--core を渡さなければ両方の Core）
python3 <.github の clone>/scripts/ci/release_bundle.py fetch --repo <顧客 Repository の clone か作業ツリー>
# プラットフォームのセッションが、人が載せた直後に（Core の clone は main を取り込んだ物）
python3 <.github の clone>/scripts/ci/release_bundle.py verify --core <gdm_inspection_engine か gdm_inspection> \
    --tag vX.Y.Z --record <Core の clone>/releases/vX.Y.Z.json --work <一時の置き場を作る dir>
# 人が流した stage の命令が途中で止まり、下書きが残ったときに（読むだけ。出す命令の案は人が出力の dir の中で流す）
python3 <.github の clone>/scripts/ci/release_bundle.py resume --core <gdm_inspection_engine か gdm_inspection> \
    --tag vX.Y.Z --out <stage の出力の dir>
```

## そのほかの道具

- **`basic_checks.py`**: Pull Request の機械チェック（壊れているかどうかだけを見る）
- **`import_check.py`**: import しているのに宣言していない依存を見つける
- **`customer_data_check.py`**: 追跡しているファイルに、現場の値が混ざっていないかを見る（見る Repository は `CI_ROOT`。Core は再利用 workflow の入力 `run-customer-data-check` で正本を流す。#406）
- **`release_record_check.py`**: Release と Deployment の記録が形式どおりか確かめる。顧客 Repository の `versions.yaml` は形の版 3（Core の節の鍵 `gdm_inspection_engine`〔撮像側〕・`gdm_inspection`〔GDM〕）と形の版 4（製品が使う Core の組を `core_set` で宣言し、マシンビジョンの組 `machine_vision` は `gdm_machine_vision`・`gdm_machine_vision_engine` の節を Core の記録 `releases/vX.Y.Z.json` と照らす。#317）を受け、両 Core の改名の前の名前・鍵・変数と形の版 2 は断る（#281）。約束の配布物の在る版（v0.25.0 から）を選んだ外観検査の Core では `sha256sums_sha256` を求める（正本の検査が製品の job に入れる約束の配布物を照らす錨。#648 の決定 58-4-a）。細部は道具の頭の説明（開発の venv の道具と据え付けの道具の受け方も、それぞれの頭の説明）
- **`evaluation_record_check.py`**: 顧客 Repository の評価の記録（`evaluation/<YYYY-MM-DD>_<題>.md`）が、開発の標準の 2 章の型に合うかを照らす（Pull Request が足した・変えた記録だけ。再利用 workflow の入力 `run-evaluation-record-check`〔既定 true〕。#457）。照らしは `/experiment` の道具（`.claude/scripts/work-setup.py` の `check`）と同じ 1 つの実装を道で読むので、`work-setup.py` も正本の検査が読む物（`CANON_NOT_READ` に入れない）
- **`new_customer_repo.py`**: 顧客案件の Repository を作る（Organization の Owner か、Organization の設定で作ることを許された member が流す。作業者は顧客 Repository だけを、この道具でだけ作る。最後の手順で直の協力者の権限を外し、権限を Team だけに残す。MirumeAI/development-docs#1477）
- **`org_audit.py`**: Organization の設定差分（Governance Drift）を読み取りで監査する（member の権限が決めた形か〔公開の切り替え、member が作れるときの削除と移譲は Critical。member の Public の作成は、Free では絞れないので利用者の決定〔MirumeAI/development-docs#1477 の NR3-1-b〕として Exception にし、その間は並びに無い Public の Repository を Critical で出す〔#753〕。外の協力者の招待を Owner だけに絞れるのは GitHub Enterprise Cloud だけなので、ほかの Plan では Exception〕と、直の協力者・外の協力者〔顧客 Repository なら Critical〕も照らす。member の権限は Owner の資格でだけ読める。#749）
  - 画面の設定も照らす（#771）。Squash だけでない・merge の後に Branch を消さない・Dependabot Alerts が無効は Warning、Wiki・Projects の tab と空の About は Info（Critical にしない）
- **`doc_size_check.py`**: 文書の大きさ（300 字を超える表の欄・1,000 字を超える行・8,000 字を超える `CLAUDE.md`・根の README の 60 行〔注意だけ〕・Core の README の 80 行と 1 行 300 字と見出しの順）を数え、`--base-ref` を渡すと Pull Request が外れを増やしたファイルだけを止める（今ある外れは数えるだけ。決まりは development-docs の `github_rules.md` の「文書の書き方」と「README の書式」。再利用 workflow からはまだ流さない。#774）

## この置き場の外の手元の道具

この置き場の外にも、この Repository の clone から流す手元の道具があります: 画面の確かめの道具（`scripts/screen_walk/`。#445）と、プラットフォームのセッションの道具（`scripts/platform/`。Release していない Core の commit からプラットフォームの試しの venv に入れる試しの束を作る `make_try_bundle.py`〔#470〕と、開発の標準の 8 章の物差しを GitHub から読むだけで毎月数える `standard_metrics.py`〔#518〕）。どちらも正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、試験はこの Repository の検査（`basic-checks.yml`）だけが流します。試しの束を照らして写し、試しの venv に入れるのは、プラットフォームのセッションが案件のフォルダの外の試しの置き場で流す開発の venv の道具の `--try`（案件のフォルダでは何も作る前に止まる。#571。MirumeAI/development-docs#1209）（`dev/make_venvs.py`。`--try-sums <Core の鍵>=<束の SHA256SUMS の sha256>`・`--try-from <束の置き場>`）で、作った束をその道具が受ける往復は `scripts/platform/test_try_round_trip.py` が照らします（`dev/` の試験は `scripts/platform/` を読みません）。使い方は道具の頭の説明にあります。

据え付けの道具（`deploy/bundle/install_venvs.py`）・製品の束の道具（`deploy/bundle/make_product_bundle.py`）・開発の venv の道具（`dev/make_venvs.py`）・試しの束を作る道具（`scripts/platform/make_try_bundle.py`）は、venv と組み立ての Python の版を、選んだ判定側の Release の束の記録（`release.json` の `build.python` と本体の wheel の札 cpXY-cpXY。`build.python` の無い前の束は札）から決め、受ける版は 3.12 です（#632。MirumeAI/development-docs#1073 の段 1〜段 5 は 3.10 も受け、全部の外観検査の案件が 3.12 へ移った後の段 6〔#765〕で外しました。前の 3.10 の Release の束は止めます）。撮像側の束の `build.python` が違う・束や `camera/` に別の版の札の wheel がある・受けない版のときは止まります。`--python` を渡さなければ PATH の `python<版>`（例: `python3.12`）を使い、無ければ何を入れればよいか（Ubuntu では `python<版>` と `python<版>-venv`）を出して止まります（道具は Python を入れません）。機体の system の python3 が 3.10（Ubuntu 22.04）の間は tomllib が無いので、据え付けと開発の venv の道具は自前の TOML の読み手のままです。マシンビジョンの組の開発の venv は 3.10 のままです。再利用 workflow の既定（`python-version`・`product-python-version`）とこの Repository の検査の 3.10、雛形の Core を選ぶ前の既定（`requires-python`・`MIN_PYTHON`・製品の試験の job）の 3.10 は、マシンビジョンの案件が使うので残します（外観検査の Core を選んだ案件は 3.12 にします。雛形の `tests/README.md`）。

判定側の試す commit の依存の lock（`requirements-lock.txt`）の Python の版が祖先の Release と違うとき（例: 3.12 に移した commit と 3.10 の祖先の Release）、試しの束を作る道具は lock の版で組み、依存を commit の lock から hash で取って束の `deps/` に載せます（lock の写しと `try.json` の `deps`。形の版 2。#642）。開発の venv の道具の `--try` は、その束を照らし、判定の venv の PDM の依存を祖先の束でなく `deps/` から lock の hash で入れ、venv を束の依存の版の Python で作ります（撮像側の束がその版でなければ止まります。祖先の束は組合せの照らしにだけ使います）。版が同じ・lock の無い commit は今までのままです。撮像側の commit の lock は読みません（撮像側の版の移りは段 3 で決めます）。この仕組みは受ける版が 2 つある間だけ働きます。段 6 の後の受ける版は 3.12 だけなので、次の版の移りに残す仕組みで、試験は受ける版を前の移りの 2 つに替えて照らします。

## 詳しい文書

- Required Verification と Merge の門の決まり: development-docs の `02_github_workflow/pull_request_review.md`
- 顧客の間の混入の検査の運用（人の確認・宣言の増え方・有効にする順）: development-docs の `03_customer_development/customer_isolation_check.md`
- Product Release の識別: development-docs の `03_customer_development/release_and_deployment.md` の「Product Release の識別」
- 写しの同期: development-docs の `01_getting_started/claude_code_admin.md` の「写しを同期する」
