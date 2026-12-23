# 共通の検査の道具（`scripts/ci/`）

MirumeAI の Repository が共通に使う検査の道具と、その試験（`test_*.py`・`test_*.sh`）の正本です。各道具の引数と終了コードの細部は、道具の冒頭の説明と `--help` にあります。ここには、道具の一覧と、よく使う道具の流し方をまとめます。

各 Repository へ写す物（ガード〔入口 `guard-main.sh` と主の script `guard_main.py` の組〕・顧客案件の据え付けの道具とその試験・顧客案件の納品書類の作業場所と社内向けの技術仕様書の置き場の `.gitignore`〔技術仕様書の置き場の物は、技術仕様書を作る案件だけが置く。#436〕）の一覧は `copy_sync_check.py` の `SHARED` にあります（写しは各 Repository で直さない。[README](../../README.md) の「変えるとき」）。検査の道具・Issue Form の道具・開発の機体の venv の道具は写さず、正本から流します（各 Repository の写しは消しました。版の記録の検査 `release_record_check.py` の写しも、案件が起動の土台に乗せ替えた後に消し、照合の対象から外しました。#406）。写しの同期の道具（`sync_copies.py`）は、写しを持たない Repository に写しを足しません（今ある案件へ新しい写しを足すのは、案件ごとの Pull Request）。ただし、組の写し（`copy_sync_check.py` の `PAIRS`。ガードの入口と主の script）は、前の物を持つ Repository に後ろの物が無ければ足します（入口は主が無いと全部の命令を拒否する。#604）。やめた写し（`RETIRED`。ガードの回帰テスト `test_guard_main.sh`。全部の件は正本の検査が流し、ほかの Repository の再利用 workflow の段は正本の回帰テストを流す。#599）は照合せず、同期の道具が、持つ Repository の同期の Pull Request で消し、それを確認なしに流す設定の許可の行も `.claude/settings.json` から外します（2026-12-23 の利用者の決定 25-a。MirumeAI/development-docs#1253。写しをやめた検査の道具と同じ扱い。#530。#604）。写しを足す・消す差と許可の行を外す差は、`gate --sync` が決まった 3 つの形だけを照らして通します（下の `gate --sync` の項。2026-12-23 の利用者の決定 27-a。#611）。

## 道具の一覧

| 道具 | 役目（冒頭の説明の初めの文） |
|---|---|
| `run_required_verification.py` | merge の前提の検査（Required Verification）を、PR で動く workflow と同じ段で手元で流す。 |
| `canonical_pin.py` | 正本の検査の道具の版の固定の印（`scripts/ci/CANONICAL_PIN`）の形を決めて読む、小さな部品（#605）。 |
| `scoped_check.py` | 変えた所に関わる試験と変異の行だけを、 正本の検査（Required Verification）の前に手元で先に流す（Required Verification ではなく、 門の記録にも使わない。選び方の関数は、正本の検査が PR の変異の行を絞るのに読む。#514）。 |
| `gate_record.py` | Reviewer への頼み・Merge の門の記録・merge の後の記録・Pull Request の本文の記録の行を、Required Verification の記録と git・Pull Request の状態から作る。 |
| `merge_queue.py` | 承認済みの Pull Request を、 Repository ごとの 1 本の列で、 main の取り込み・正本の検査・門の記録の文の用意まで進める（#606）。 |
| `basic_checks.py` | Pull Request の機械チェック。 |
| `import_check.py` | import しているのに宣言していない依存を見つける。 |
| `customer_data_check.py` | 追跡しているファイルに、現場の値が混ざっていないかを見る（見る Repository は `CI_ROOT`。Core は再利用 workflow の入力 `run-customer-data-check` で正本を流す。#406）。 |
| `customer_isolation_check.py` | 顧客リポジトリの設定に、別の案件の値が混ざっていないかを、その案件自身の宣言（リポジトリの根の `customer-profile.yaml`）と照らして確かめる。 |
| `rv_slot.py` | 手元の試験を、 正本の検査（`run_required_verification.py`）と同じ枠を取って流す（枠が取れるまで待ってから命令を流し、 終わったら返す。#599）。 |
| `guard_test_scope.py` | ガードの回帰テスト（`test_guard_main.sh`）を、 呼び手に合わせた広さで流す（再利用 workflow の段。呼び手のガードが正本とバイトまで同じなら呼び手の設定の件だけ。#599）。 |
| `copy_sync_check.py` | 各 Repository に置く写しが、正本とずれていないことを確かめる（照合の対象は `SHARED`。#406 の移りの間に受けた前の正本の中身の写し〔`PREVIOUS`〕は、全部の Repository の段 2 の後に外した）。 |
| `sync_copies.py` | 写しを持つ Repository へ、正本（この Repository）の共通のファイルを合わせる Pull Request を、まとめて作る（組の写しの後ろの物を足し、やめた写しを消す。#604）。`cleanup` は、検査の作業の置き場を使う process が無いことを確かめてから消し、`apply` を Ctrl-C で止めたときは子の検査の道具の後始末を待つ（#432）。`apply` は、写しを書く前にその回の変更（写しの中身・消す物・設定の許可の行を外した中身）を全部組み立てて照らし、書く途中か commit までに止まったら、その回に道具が書いた物だけを作業ツリーと index から戻してから止まる（流し直しが書きかけで止まらない。人が書いた変更は今までどおり書く前に止まり、道具は戻さない。#624）。 |
| `case_cache.py` | 案件のフォルダの `.cache/` と、共通の道具の cache（利用者の cache の下の `mirumeai/`）の、使い終えた物を片付ける（既定は見るだけ。`--apply` で消す）。 |
| `case_cleanup.py` | 案件のフォルダに残る作業の跡（作業ツリー・手元の Branch・GitHub の Branch・`.cache/` の物）を数えて一覧のファイルに書き、人が一覧から名指しした作業ツリーと手元の Branch だけを消す（既定は一覧だけ。`--remove <名前>` で消す。名前は一覧のファイルにだけ書き、標準出力には数だけを出す）。ガードや許可の判定で止まった消し方を、この道具で回さない（人に名指しで頼む。development-docs の開発の標準の 4 章）。名指しの承認で消す検査の作業の場所の残り（前の版の道具がシステムの一時の置き場に作った `mirume-rv-*` と、利用者の cache の `mirumeai/w/<数>` の止めた検査の残り）は、`--count-leftovers` で数えて控え（名前と同一性〔dev・inode・作られた時刻のナノ秒の値〕を案件のフォルダの `.cache/rv-leftovers.txt` に書き、標準出力には数・番号・数えた時刻と承認の文の形だけを出す）、案件の責任者が承認した後に `--remove-leftovers <数えた時刻> --tmp <数> --w <番号>` で、流れている検査（process と錠）が無いときに、控えと同一性の合う物だけを消す（控えは 1 回で使い切る。#432）。 |
| `mutation_engine.py` | 変異の確かめの仕組み。テストが本当に検証しているかを、守りを壊して確かめる（仕組み自身を壊す行は `python scripts/ci/mutation_engine.py self` で、この Repository の CI が流す。#406。Core は写しを持たずに読める。下の「変異の確かめの仕組みを正本から読む」）。行ごとに時間の上限（既定 180 秒。Core は表の `row_timeout` で変える）を置き、過ぎた行は処理の組ごと止めて名指しし、守りの不合格と分けて知らせて残りの行を流す（時間で止めた行だけなら終了コード 3。#475）。 |
| `mutation_check.py` | この Repository の道具の守りを 1 つずつ壊して、その道具の試験が落ちることを確かめる変異の表（Core の表と同じ形。今は現場の値の混入の検査の守り〔前は両 Core の表が Core の写しに当てていた。#509〕と、開発の venv の道具 `dev/make_venvs.py` の管理者の試しの venv と組の作業ツリーの守り〔#470〕と、組の venv を配布物から入れる形〔`--release`。#520〕の守りと、顧客 Repository の変異の表を流す道具 `case_mutation.py` の守り〔#446〕と、Core の決め打ちの検査 `hardcode_check.py` の守り〔#585〕と、据え付け・製品の束・開発の venv・試しの束の道具が venv と組み立ての Python の版を判定側の束の記録から決め、3.10 と 3.12 の両方を受ける守り〔#632〕）。この Repository の CI が流す。 |
| `case_mutation.py` | 顧客 Repository の変異の表（`tests/mutation_table.py`）を、正本（この Repository）の clone から流す（顧客 Repository は表だけを持ち、道具と仕組みは写さない。Required Verification ではない。#446）。下の「顧客 Repository の変異の表」。 |
| `release_identity_check.py` | Product Release の識別を確かめる（各 Core の Release の workflow が使う共通の確かめ）。 |
| `release_record_check.py` | Release と Deployment の記録が形式どおりか確かめる。 |
| `evaluation_record_check.py` | 顧客 Repository の評価の記録（`evaluation/<YYYY-MM-DD>_<題>.md`）が、開発の標準の 2 章の型に合うかを照らす（Pull Request が足した・変えた記録だけ。照らしは `/experiment` の道具〔`.claude/scripts/work-setup.py` の `check`〕と同じ 1 つの実装を読む。再利用 workflow の入力 `run-evaluation-record-check`〔既定 true。`evaluation/` を持たない Repository では照らす物が無い〕で流す。#457）。 |
| `standard_layout_check.py` | 顧客 Repository の置き場と Git に入れる物が、開発の標準（1 章の置き場・3 章の「生成物は Git に入れない」）から外れていないかを照らす。Pull Request が足した生成物の形（PDF・Office の文書・圧縮・モデルの重み。試しの道具のコードの置き場 `experiments/` の下だけは、画像と数の配列〔`.npy`・`.npz`〕も。2026-12-22 の利用者の決定 3-a。#586）と、雛形の根と正本の `docs/マニュアル_仕様書/.gitignore`・`docs/技術仕様書/.gitignore`〔#436。写しを置く前の案件でも正本の型で照らす〕が外す形のファイル、雛形と決まりの外の根の置き場を止め、今ある外れは止めずに数える（物差しが読む 1 行の JSON `standard-layout-counts:`。名前・道・値を入れない。development-docs#967）。顧客 Repository かは名前〔`customer-` で始まる〕で見分け、ほかの Repository では照らさない。事業の雛形の無い案件〔`versions.yaml` の `core_set: machine_vision`〕は根の並びを数えるだけ。例外の一覧は道具の中に決まりの文書の根拠つきで持つ。再利用 workflow の入力 `run-standard-layout-check`〔既定 true〕で流す。#404）。 |
| `hardcode_check.py` | Core の決め打ち（閉じた値の表・案件の値の形の定数・大域の状態・読み込みの時の副作用・関数とモジュールの長さ）を AST で読んで数え（import も実行もしない。値を出さない）、各 Core の基準の表（Core の `scripts/ci/hardcode_baseline.json`）と照らして、表に無い当たりと伸びを止める（#585。MirumeAI/development-docs#1242 の X1。再利用 workflow の入力 `run-hardcode-check`〔既定 false。表を置いた Core だけが true にする〕で流す。数えるだけの形〔#583〕は `scripts/platform/` から移した）。下の「Core の決め打ちの検査」。 |
| `new_customer_repo.py` | 顧客案件の Repository を作る。Organization の Owner が実行する。 |
| `org_audit.py` | Organization の設定差分（Governance Drift）を読み取りで監査する。 |

この置き場の外にも、この Repository の clone から流す手元の道具があります: 画面の確かめの道具（`scripts/screen_walk/`。#445）と、プラットフォームのセッションの道具（`scripts/platform/`。Release していない Core の commit から管理者の試しの venv に入れる試しの束を作る `make_try_bundle.py`〔#470〕と、開発の標準の 8 章の物差しを GitHub から読むだけで毎月数える `standard_metrics.py`〔#518〕）。どちらも正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、試験はこの Repository の検査（`basic-checks.yml`）だけが流します。試しの束を案件のフォルダへ照らして写し、試しの venv に入れるのは、案件のセッションが流す開発の venv の道具の `--try`（`dev/make_venvs.py`。`--try-sums <Core の鍵>=<束の SHA256SUMS の sha256>`・`--try-from <束の置き場>`）で、作った束をその道具が受ける往復は `scripts/platform/test_try_round_trip.py` が照らします（`dev/` の試験は `scripts/platform/` を読みません）。使い方は道具の冒頭の説明にあります。Core の決め打ちを数える道具（#583）は、基準の表と照らす検査にしてこの置き場へ移しました（`hardcode_check.py`。#585。移した先では正本の検査が読む物）。

据え付けの道具（`deploy/bundle/install_venvs.py`）・製品の束の道具（`deploy/bundle/make_product_bundle.py`）・開発の venv の道具（`dev/make_venvs.py`）・試しの束を作る道具（`scripts/platform/make_try_bundle.py`）は、venv と組み立ての Python の版を、選んだ判定側の Release の束の記録（`release.json` の `build.python` と本体の wheel の札 cpXY-cpXY。`build.python` の無い前の束は札）から決め、3.10 と 3.12 の両方を受けます（#632。MirumeAI/development-docs#1073 の段 1。前の 3.10 の Release も入れられます）。撮像側の束の `build.python` が違う・束や `camera/` に別の版の札の wheel がある・受けない版のときは止まります。`--python` を渡さなければ PATH の `python<版>`（例: `python3.12`）を使い、無ければ何を入れればよいか（Ubuntu では `python<版>` と `python<版>-venv`）を出して止まります（道具は Python を入れません）。機体の system の python3 が 3.10（Ubuntu 22.04）の間は tomllib が無いので、据え付けと開発の venv の道具は自前の TOML の読み手のままです。マシンビジョンの組の開発の venv は 3.10 のままです。再利用 workflow の既定・雛形・文書の 3.10 は、全部の案件が移った後の段 6 で外します。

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
- 同時に流す job の数（`--jobs`）は、渡さなければ機械に合わせて決め、数と根拠を出します（使える CPU の数 − 2 と、空きメモリ ÷ 2 GiB の小さい方）
- 道具は始めに自分の nice の値を `--nice`（既定 10。0 から 19）まで上げ、job と段の process はそれを受け継ぎます（#415。人の指示で、同じ機械の実装の処理を先に回すため）。「この値にする」形で、今の値がそれ以上なら変えません（優先度は上げません。`nice -n 10` から流しても 10 のまま）。`--nice 0` なら下げません。0 から 19 の整数でなければ、引数の誤りとして止まります（`--list` でも）。流すときは値を 1 行で出します（記録の行には出しません。道具用の venv で流し直したときも、流し直す前に下げた値を出します）。ほかの処理が多いときは検査の時間が延び、時間の上限のある段（変異の確かめなど）が止まりやすくなるおそれがあります。2026-12-11 に、ほかの検査が nice 0 で 3 本流れる中で撮像側の検査を流したときは、変異の確かめの 12 片が 204〜291 秒で、上限 900 秒の約 1/3 でした。2026-12-23 に load average が 25〜32（CPU 16）まで混んだときは、段が負荷の低いときの 2〜5 倍の時間かかり、試験の不合格 0 のまま job の上限で止まりました（#598。MirumeAI/GDM-inspection-engine#1011）。そのため、混んでいる間は時間の上限を延ばして数えます（次の項）
- **job と段の時間の上限（`timeout-minutes`）は、機械が混んでいる間は延ばして数えます**（#598）。job の上限は job を流し始めた時から（同じ利用者のほかの検査の枠・自分の持つ枠の空き・`needs` を待った時間は数えません）、段の上限はその段を始めた時から、壁の時計で数えます。段の終わりを待つ間に、5 秒ごとに機械の混み具合を測ります（同時に流す job のどれか 1 つが測ります）。1 回の測りは、1 分の load average ÷ 使える CPU の数と、探りの遅れ（道具のスレッドで CPU を 0.05 秒使い、その間に走れる状態のまま CPU の空きを待った時間を Linux の schedstat で測って、(使った時間 + 待った時間) ÷ 使った時間にした値）です。探りのスレッドの nice の値は段の process と同じなので、nice 0 のほかの処理に押されて nice 10 の段が受ける遅れも拾います（load average は nice の値によらず process の数を数えるので、その遅れより小さく出ます）。上限は「書いた上限 × 倍」で、倍は、その上限を数え始めてから測った回ごとの max(1, load average ÷ CPU, 探りの遅れ) の平均で、3 倍までです。測りが無いときと混んでいないとき（load average が CPU の数以下で、探りが待たない）は 1 で、今までの上限のままです。本当に止まった（いつまでも待つ）段も、書いた上限の 3 倍で止まります。試験の不合格は今までどおり FAIL です（延ばすのは時間の上限だけです）。延ばす前の上限を超えて流した job と段・時間の上限で止まった job と段は、job の行に上限・延ばした倍・根拠（測った回の数と、load average・CPU の数・探りの遅れの平均）を足し、段ごとの記録の `summary.json` の job と段に `time_limit`（同じ物）を、job に `waited`（job を始めるまで待った秒）を出します。記録の行（PR に書く行）の形は変えません（門の記録の道具が読む行は同じです）
- **段の中の上限も、同じ倍で延ばします**（#607）。道具は測るたびに回ごとの倍を段ごとの記録の置き場の `load.json` に書き、段の process に環境変数 `MIRUME_RV_LOAD` でその道を渡します（外から受け継いだ値は通しません。段の中の子も受け継ぎます）。変異の確かめの仕組み（`mutation_engine.py`）は、行ごとの上限（`Table.row_timeout`。壊す前の確かめの上限も）を、行を始めてから後の回の倍の平均で 3 倍まで延ばし（`mutation_engine.time_stretch`）、止めた行と延ばす前の上限を超えて流した行に、延ばした倍と根拠を出します。合否は変えません（守りの不合格は不合格、延ばした上限で止めた行は時間で止めた行）。環境変数が無いとき（GitHub の CI・手元で直に流すとき）は延ばしません。試験の中の上限も、同じ環境変数を受け継ぐので `mutation_engine.time_stretch` か、ファイル（`{"cap", "cpus", "samples": [[測った時刻（`time.monotonic()`）, その回の倍, load average, 探りの遅れ], …]}`）を読んで延ばせます（各試験の上限を延ばす形にするのは、それぞれの Repository の Pull Request で行います）
- job の umask は 022 に決めます（#527。MirumeAI/development-docs#1050 の 2026-12-17 の利用者の決定の 1 つ目）。流した人の shell の umask（077・002 など）は受け継ぎません。道具は、作業の場所を取った後、job を流す前（変異の行を選ぶ前）に自分の umask を 022 にし、job と段の process（clone・venv・試験）はそれを受け継ぎます（umask は process 全体の値なので、優先度と同じく、スレッドと段の process を作る前に決めます）。job の置き場（`job-NN` とその下の clone の置き場・仮の HOME・一時の場所、変異の行を選ぶ置き場とその下）は、umask 022 で作った形と同じ 755 を、作った後に chmod で決めます（流す人の umask と上のフォルダの setgid によりません。作業の場所〔700〕の下です）。流すときに 1 行で出し、記録の行（`umask 022`）と段ごとの記録の `summary.json`（`umask` と、流した人の umask の `caller_umask`）にも出します。この項の無い記録の行は前の版の道具の物で、流した人の umask を job が受け継いでいます。道具が終わったら、元の umask に戻します。流した人の umask を受け継ぐと、作る物の権限を照らす試験とその変異の確かめの答えが、流す人で変わりました（MirumeAI/GDM-inspection-engine#1029 で、umask 077 で流した変異の確かめが FAIL）
- clone・venv・仮の HOME は作業の場所に置きます。`--work` を渡さなければ、利用者の cache（`XDG_CACHE_HOME` か `~/.cache`）の下の `mirumeai/w/<番号>` に作ります（#415。片付けの道具 `case_cache.py` が扱う決まった置き場）。番号は空いているいちばん小さい数を mkdir で取り（同時に流した検査・案件の包みと取り合いません）、新しく作るので空でリンクでなく、700 にします。mkdir と 700 にするのは、道の名前でなく、symlink を辿らずに開いた置き場の fd から行い、作った後に本人の・リンクでない・700 の dir であることを確かめます。置き場（`mirumeai/`・`mirumeai/w/`）は、あれば symlink でない本人の dir で、others が書けて sticky でない物でないときだけ使います（無ければ 700 で作ります。権限は変えません）。グループが書ける置き場と、others が書けても sticky の置き場は使い、1 行で知らせます。使えない置き場のときと、作業の場所の道（リンクをたどった形も）が 44 バイトを超えるときは、ロックを待つ前に何も作らず何も流さずに終了コード 2 で止まります（44 は Unix ソケットの道の上限 107 バイトから、その下の job の一時の場所で試験が足すいちばん長い道の 63 バイトを引いた数。撮像側の試験が、長い道でソケットを作れずに落ちました）。そのときは短い道を `--work` に渡します。終わったら、既定でも `--work` でも、job の clone・venv・仮の HOME を消し（`--keep` なら残す）、段ごとの記録（`logs/`。終わりの行の `段ごとの記録:` が名指しする）を残します。既定の置き場の物は、片付けの道具が、検査の出力の記録が名指しし中の `logs/summary.json` の Repository と head が合う物を片付けます。強く止められた（SIGKILL など）検査の job の物は残ります（片付けの道具は知らせるだけです）
- `--work` で渡した道が無ければ、足りない上のフォルダとともに本人だけが読める形（700）で作り、既にあれば、この利用者の、空の、グループと others の権限が無い dir のときだけ使います。使えないとき（読めずに空と確かめられないときも）は何も流さずに終了コード 2 で止まり、既にある物を空にしたり権限を変えたりしません。道具は既にある上のフォルダを照らさないので、置き場の条件（作業の場所と、道の上のどのフォルダの名前も、ほかの人が替えられない所。案件のフォルダの中は渡さない）を満たす所の、空の本人だけの dir か無い道を渡します。条件の正本は development-docs の `02_github_workflow/pull_request_review.md` の「検査と Merge」です
- job の venv は、入れる物の hash を鍵にした cache から写して使います（#600。MirumeAI/development-docs#1253 の 2026-12-23 の利用者の決定 14-a の段 2）。置き場は利用者の cache の下の `mirumeai/rv-venvs/`（本人だけの 700。使えなければ知らせて、今までどおり job ごとに作ります）。`--no-venv-cache` で使いません
  - setup-python の段は、Python ごとの元の venv（`<interpreter> -m venv` で作った物）を写します。setup-python の後の最初の run の段は、その段の**先頭の**決まった形の `pip install` の行（`python -m pip install` と、`-q`・`--quiet`・`--no-index`・`--disable-pip-version-check`・`-r`・`-c`・名前と版の指定だけ）を入れた venv を写し、段の命令はそのまま流します（入っている物は pip が確かめます）。ほかの形の行（`$(...)`・`-e`・道・URL など）と、先頭の後の行は、今までどおり段の中で入れます
  - 鍵は、interpreter（道・リンクをたどった道・大きさと時刻・版の文字・ensurepip の pip の版）・行の語・`-r` と `-c` が読むファイル（入れ子も。作業の場所の中の、名前と版の指定だけの物）の道と中身の sha256・作業の dir・環境変数（道具が job ごとに決める物と、検査ごとの測りのファイルの道〔#607〕のほか。job の置き場の道は伏せます）です。どれかが変われば作り直します
  - 写すときは、作った時の一覧（道・種類・mode・大きさ・sha256・リンクの先）と全部を照らし、違えば捨てて作り直します。`__pycache__` は写さず、作った時の道は job の道に替えます。ファイルは新しく写すので、job が venv を変えても cache は変わりません
  - 作った時から 24 時間を過ぎた物は使わずに作り直し（版を書かない依存の古びを 1 日までにします）、作った後に、24 時間を過ぎた物と、使った時の新しい順に 16 を超えた物を消します（使っている物は消しません）。同じ鍵は 1 つの job だけが作り、ほかの job は作り終えるのを待って写します。写す・作る・待つ時間も段と job の時間の上限の中で数えます（上限は段と同じく、機械が混んでいる間は延ばします。#598）
  - どう使ったかは段の記録と終わりの 1 行（`venv の cache（#600）: …`）に出します。記録の行と `summary.json` は変えません
- **PR のコードを手元で動かします。** 中身を読んでから流してください。仮の HOME と環境変数の取り除きは、悪意のあるコードを閉じ込める箱ではありません

### 正本の検査の道具の版の固定（#605）

ほかの Repository の検査は、この Repository の main に置く固定の印（`scripts/ci/CANONICAL_PIN`。40 桁の commit と改行 1 つ。読み方は `canonical_pin.py`）の commit の道具と再利用 workflow で流れます（MirumeAI/development-docs#1253 の 2026-12-23 の利用者の決定 21-1-a〜21-4-a）。この Repository の main が印を変えずに進んでも、ほかの Repository の門の前の記録は古くなりません。

- 流し方は今までどおりです（clone を `git pull --ff-only` で最新にしてから、`--canonical-ref` を渡さずに流す）。道具は clone の `origin/main` の印を読み、印の commit の `scripts/ci/` を利用者の cache の下の `mirumeai/rv-tools/<commit>/`（本人だけの置き場。ファイルと dir は読むだけの形）に取り出して、そこの道具で流し直します。2 回目からは、置き場の中身が印の commit とちょうど同じことを照らして使います（違えば止まります。置き場は道具が消さないので、中身を確かめてから消して流し直します）
- 記録の行の正本の ref は「固定」です（`正本の道具 MirumeAI/.github 固定 <commit 12 桁>・道具 <版>（正本と同じ）`。形は前と同じで、ref の欄の値だけが変わります）。「正本と同じ」は、流した道具が固定の版と同じという意味です
- 印が無い・形が違う・commit が clone に無い・`origin/main` の祖先でない・固定を知らない commit（`canonical_pin.py` が無い。最初の固定の前）・取り出した置き場の中身が違うときは、何も流さずに止まります（終了コード 2）
- `--canonical-ref` を渡すと、その ref の道具で流し、記録の行の ref が「固定の外:<ref>」になります。門の記録の道具はこの記録を門に使いません（21-4-a）
- この Repository 自身の検査は、今までどおり `origin/main` の道具で流れます（固定は、ほかの Repository の検査の物）
- 写しの照合（`copy_sync_check.py`）は、固定の commit の写しと比べます（検査が固定の commit の木を正本として渡すため）。写しの同期の道具（`sync_copies.py`）も、写しを固定の commit の中身に合わせます。写しの中身を入れた正本の Pull Request が固定に入るまでは、印を上げてから同期します
- 印を上げるのは、印のファイルだけを変える Pull Request です。本文の節と印は `gate_record.py pin-bump <作業ツリー> [--to <commit>] --out <ファイル>` が作ります（下の「門の記録と頼みの文」）。上げる時機（週 1 回と、守りの直しはすぐ）は development-docs の決まりの文書にあります

### 変異の確かめを絞る（PR）と、main の全部の検査（#514）

PR の head の検査では、変異の確かめ（Core の変異の表と、この Repository の `mutation_engine.py self` の行）を、PR が変えた所に関わる行だけに絞ります。各 Core の main では、1 日 1 回、表の全部を流して選び漏れを見つけます（2026-12-17 の利用者の決定「変異は 1」。Core の検査の約 8 割が変異の確かめで、何を変えても表の全部の行を流していました）。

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

## 先に流す検査（`scoped_check.py`）

**Required Verification ではありません。** 正本の検査の代わりにならず、門の記録にも使いません（選び方の関数は、正本の検査が PR の変異の行を絞るのに読みます。上の「変異の確かめを絞る」）。正本の検査の前に、変えた所に関わる試験と変異の行だけを手元で流して、落ちる所を早く見つけるための道具です（MirumeAI/development-docs#1031）。ここで全部が通っても、merge の前には上の正本の検査を流します。出力の終わりにもそう出し、正本の検査の記録の行は出しません。

```bash
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー> --list   # 選ぶ物と理由を出すだけ
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー>          # 選んだ試験と変異の行を流す
python3 <この Repository の clone>/scripts/ci/scoped_check.py <作業ツリー> --all-tests   # workflow の試験の全部を、変異なしで
```

- 変えたファイルは、基準（`--base`。既定 origin/main）と HEAD の merge-base から作業ツリーまでの差です（commit していない変更と、追跡していないファイルも入ります）
- 選ぶのは、Pull Request で動く workflow が流す試験のうち、変えた試験・変えたファイルを（間の module を通して）import する試験・変えたファイルの名前を中に書いている試験と、変異の表の、変えたファイルを壊す行・変えた試験が捉える行・表に足した行です。迷う形は多めに選び、選んだ理由（変えたファイルまでの鎖）を出します
- 依存の固定・CI の除外の一覧・ガードと Claude Code の設定・変異の仕組み・混入の検査の宣言・Core の版の選びを変えたとき、workflow の試験の行のほかを変えたときは、選べないので何も流さずに止まります（終了コード 3。正本の検査を全部流します）。`pyproject.toml` の差が `[project]` の版の数字の行だけ（行の数もほかの行もバイトまで同じ）なら、選べない変更にしません（正本の検査と門の記録の道具も同じ。#599）
- venv は、`--venv` で渡した物をそのまま使うか、workflow の Python の版と install の行で作り、利用者の cache の下（`mirumeai/scoped-check/`）に置いて使い回します。試験と変異は作業ツリーの写しの中で流し、作業ツリーでは何も動かしません
- 同時に流す数は、ほかの正本の検査が使っている枠を除いた数です（正本の検査の枠は取りません）。`--fail-fast` で、落ちた物が出たら残りを始めません
- 終了コードは 0 が選んだ物の全部が通った、1 が落ちた物がある、2 が流せない、3 が選べない変更です。引数の細部は道具の冒頭と `--help` にあります
- 写しを持たない Core の変異の表（下の「変異の確かめの仕組みを正本から読む」）は、仕組みをこの道具を置いた clone の物で読み、試験と変異の行を流す環境に、この clone の根を `MIRUMEAI_DOT_GITHUB` で渡します（ほかの段の `env:` は使いません。#509）。仕組みの写しも `MIRUMEAI_DOT_GITHUB` の読み方も無い表（仕組みを分ける前の形の古い版）は、変異の行を選びません
- **作業ツリーのコードを手元で動かします。** 中身を読んでから流してください

## 手元の試験の枠（`rv_slot.py`）

正本の検査は、同じ利用者の検査で CPU の枠（使える CPU の数 − 2 個）を分け合います（上の「merge の前の検査」）。検査の外で流す手元の試験は枠に数えられないので、重なると機械が混み、検査の段が時間の上限で落ちます（#598）。**Agent が手元で試験を流すときは、この道具で流します**（#599）。

```bash
python3 <この Repository の clone>/scripts/ci/rv_slot.py run -- python3 -m unittest scripts.ci.test_example
python3 <この Repository の clone>/scripts/ci/rv_slot.py run --slots 4 -- env GUARD_TEST_JOBS=4 bash scripts/ci/test_guard_main.sh
```

- 命令 1 つのために枠を 1 つ（`--slots N` なら N 個。1 から枠の数まで）取り、N 個が全部取れるまで待ってから命令を流し、終わったら返します。命令が N 個より多くの CPU を使うとき（組に分けて流す試験など）は、命令の側の数を N に合わせます
- 枠の部品は正本の検査の道具の物（番号札・順番のロック・枠のロック）を使い、置き場（`MIRUME_RV_LOCK_DIR`・`mirumeai/rv-locks/`）と枠の数（`MIRUME_RV_SLOTS`）も同じです。来た順に並び、先に着いた検査を追い越しません。待つ間は、枠を持つ検査と待った時間を出します。`--no-wait` なら待たずに、`--wait-limit <秒>` を超えたら、命令を流さずに止まります
- 優先度は正本の検査と同じく nice 10 まで下げます（`--nice`。0 なら下げない）。命令は流した環境と今の dir のまま、新しい process の組で流し、命令が終わったら組に残った後ろの処理も止めます。止められたとき（Ctrl-C・SIGTERM）は命令の組を止めてから枠を返します
- 道具の出す行は標準エラーです。終了コードは命令の物（合図で止まったら 128 + 番号）で、道具が流せないときは 125、命令を始められないときは 126・127 です。ほかの検査には持ち主が「手元の試験（rv_slot.py）」と見え、命令と道は書きません
- 流れている正本の検査の数は `python3 <この Repository の clone>/scripts/ci/rv_slot.py count` で数えます（#619）。`run_required_verification.py` を script として流している python の process のうち、親の process の並びに同じ process が無い物（上の層）だけを数え、標準出力に 1 行の数で出します。包みの shell・命令の文に名前が入っただけの process（`grep` など）・上の層の検査の子孫（試験の中で道具が起こす道具・道具用の venv で流し直した process）は数えません（`ps` の行を `grep -c` で数えると、これらも数えて多く出ます）

## 再利用 workflow のガードの回帰テストの広さ（`guard_test_scope.py`）

ガードの回帰テストの全部の件は、この Repository の検査（`basic-checks.yml` の basics。再利用 workflow を使わない）が正本のガードに流します。再利用 workflow の段「guard-main.sh の回帰テスト」は、呼び手のガード（`.claude/hooks/guard-main.sh`）が正本とバイトまで同じなら、呼び手の設定（`.claude/settings.json` のガードのフック。写しの照合の対象でない）を照らす件だけを流し、呼び手がこの Repository のとき・ガードが正本と違うとき（無い・symlink・`.ci-copy-allow` で外した物も）は全部の件を流します（#599）。ガードが正本とバイトまで同じかは、写しの照合の段（`copy_sync_check.py`）も照らします。各 Repository の workflow の入力（`run-guard-test`）は変わりません。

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

顧客 Repository は変異の表（`tests/mutation_table.py`。雛形にある表から始める。雛形の表は、雛形の試験の守りを壊す行〔Core の内部を読まない試験の試しの道具のコードの照らし。#586〕を持つ）だけを持ち、道具（`case_mutation.py`）と変異の確かめの仕組み（`mutation_engine.py`）は写さず、この Repository の clone から流します（2026-12-19 の利用者の決定 a。#446。MirumeAI/development-docs#1041。`scripts/screen_walk/` と同じ向き）。守りを足した・直した顧客 Repository の Pull Request で、変異を手で書く代わりに表に行を足して流します。

```bash
<案件の試験の依存を入れた python> <この Repository の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー>
<同じ python> <この Repository の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー> --list   # 表を照らすだけ
```

- 表の行は Core の変異の表と同じ `(説明, 壊すファイル, 置換前, 置換後, 落ちるべき検査)` です。道具は表を実行せず、字と括弧のデータとして読みます（`MUTATIONS = [...]` の 1 つの代入と頭の説明の文のほかは断ります）。壊すファイルと `script:` の道は根からの道だけで、正本の写し（`copy_sync_check.SHARED`）は壊す先にしません
- 壊すのは一時の写し（仕組みの `copy_repo`。commit していない変更も入る）の上だけです。流す前と後の HEAD と `git status` を比べ、変わっていたら不合格にします。試験は、道具を流した python で、umask 022 で流します（#527 と同じ）
- 終了コードは仕組みと同じ（0 合格・1 守りの不合格か作業ツリーが変わった・2 流せない・3 時間で止めた）。合格で、流す前に commit していない変更が無いときだけ、記録の行（`変異の確かめ（案件の表）: PASS — head …`。head・表の行の数と sha256・この clone の commit・Python の版・umask。顧客の名前と道は入れない）を出します
- **Required Verification ではありません。** 顧客 Repository の検査（再利用 workflow）はこの道具を流しません（流すかは決めていません。#446）。門の記録にも使いません。正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、試験（`test_case_mutation.py`）はこの Repository の検査だけが流し、道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

## Core の決め打ちの検査（`hardcode_check.py`）

Core の新しいコードで決め打ちを足さない決まり（development-docs の `03_customer_development/core_extensibility.md` の 4 章）を照らす検査です（#585。MirumeAI/development-docs#1242 の X1。決定 6-1〜6-4）。道具はこの置き場の 1 つで、各 Core は設定と基準の表（1 つのファイル）だけを持ちます（6-1）。数えるだけの形（#583）は `scripts/platform/` からここへ移しました。照らす Repository のコードは AST で読むだけで、import も実行もしません。出すのはファイル・名前・規則・数か長さだけで、文字の中身・数の値・守りの印の理由は出しません。

**基準の表の置き場と形**（Core の側の物は、Core ごとの Pull Request で作ります）:

- 置き場は各 Core の `scripts/ci/hardcode_baseline.json`（道具の `BASELINE`。BOM なしの UTF-8 の JSON）です。照らすパッケージと長さの目安の設定と、今ある当たりの表を 1 つのファイルに持ちます。`scripts/ci/` の下なので、門の記録の道具の守りの境のファイル（`gate_record.GUARD_DIRS`）に入ります
- 頭の設定は `schema`（1）・`method`（表を作った数え方の版）・`packages`（照らすパッケージ。Core の根からの相対の道。dir か .py）・`function_lines`・`module_lines`（長さの目安。決定 6-3 の関数 100 行・モジュール 1,000 行より緩められません）です
- `entries` は今ある当たりを 1 行に 1 つ、`(file, name, rule)` の順（Python の文字の並び）に並べ、重ねません（6-2）。長さの規則（`function_length`・`module_length`）は `length`、ほかの規則は `count` を持ち、足した行は `reason`（理由）を持ちます。守りの印で外した物（`closed_table_guarded`）は入れません。ほかの鍵は断ります

```json
{
 "schema": 1,
 "method": 2,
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
- **Web の経路の登録**（2026-12-22 の利用者の決定 3-a。数え方の版 2）: 経路の飾り（同じモジュールで `fastapi.APIRouter(...)` だけを置いた名前〔経路の表〕の上の `get`・`post` などの飾り）・`APIRouter(...)`・`Depends(...)`（引数の中の呼び出しも）は数えず、`APIRouter(...)`・`Depends(...)` を小文字の名前に置いても大域の状態に数えません。FastAPI のアプリ（経路の表でない物）への足し込み（`include_router`・`add_middleware`・`mount` の呼び出しと、`middleware`・`on_event`・`exception_handler` の飾り・アプリの上の経路の飾り）は数えます。見分けは名前によらず、同じモジュールで何を置いたかで行います（import した物・ほかの物も置いた名前は経路の表と読みません）。経路の表の上でも、経路の飾りのほかの呼び出し（`router.include_router(...)`・`router.dependencies.append(...)` など）は数えます
- **正本の検査が読む物**です（`scripts/ci/` に置くので、`gate_record.CANON_NOT_READ` の外）。道具を変えると、ほかの Repository の正本の検査が流し直しになります。数え方を変える（`METHOD` を上げる）と両 Core の表を直す Pull Request が要ります（減った当たりは `--shrink`、増えた当たりは理由をつけて足す）。merge の順を考えます
- 試験は `test_hardcode_check.py`（この Repository の検査の tools の job）、道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

## 門の記録と頼みの文（`gate_record.py`）

Reviewer への頼み・Merge の門の記録・merge の後の記録・PR の本文の記録の行を、検査の記録と git・PR の状態から作ります。**文を作るだけで、GitHub へ書き込みません。** 投稿と merge は、中身を確かめてから行います。

```bash
G=<この Repository の clone>/scripts/ci/gate_record.py
python3 $G review <作業ツリー> --pr 42 --issue 41 --role a --rv-log <検査の出力>   # Reviewer を立てるときの頼み（B は --role b と --human）
python3 $G body <作業ツリー> --pr 42 --rv-log <検査の出力> --out body.md           # 本文の記録の行の差し替え
python3 $G gate <作業ツリー> --pr 42 --rv-log <検査の出力> --record record.json --out gate.md   # Reviewer を立てていない PR も（record.json に reviews: not_requested）
python3 $G gate <作業ツリー> --pr 42 --rv-log <検査の出力> --sync --out gate.md          # 写しの同期の PR（Reviewer の結果と人の判断の記録の代わりに道具が照らす）
python3 $G merged <作業ツリー> --pr 42 --head <固定した head> --out merged.md
python3 $G pin-bump <.github の作業ツリー> [--to <commit>] --out bump.md           # 固定の印を上げる Pull Request の印と本文の節（#605）
```

- **固定の印**（#605）: ほかの Repository の Pull Request の `gate` は、記録の行の正本の ref が「固定」でなければ止まり（固定の外の記録と前の版の道具の記録は門に使わない。21-4-a）、記録の正本の commit を今の正本の main の固定の印の commit（`gh api` で、今の main の commit の印のファイルを読む）と比べます。印を変えずに main が進んでも流し直しを求めず、印を上げた後は、前の固定から今の固定までの差に下の正本の進みの照らしをそのまま当てます（範囲の印のファイルの変化は `CANON_NOT_READ`）。merge の命令は、正本の main の先頭の代わりに、印のファイルの blob（`gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha`）が門の時と同じことを照らします。写しの同期の照らしの (b)・(d) と、Reviewer を立てた Pull Request の写しの部分は、固定の commit の中身と比べます。門の記録の道具そのものと照らしの道具は、今までどおり今の正本の main の物と同じことを照らします（門の照らしは固定しない）。この Repository 自身の Pull Request は、今までどおり正本の main と照らします
- **固定の印を上げる Pull Request**（#605。21-2-a）: `pin-bump` は、Issue の作業 Branch の作業ツリーの印のファイルを、origin の main（か `--to` の commit。前の固定の子孫・main の祖先・固定を知る commit だけ）にし、本文の節（入った Pull Request の番号と題・正本の検査が読む物が変わったか・守りの境のファイルの数と人の判断が要るか）を書きます（commit・push・GitHub への書き込みはしません）。`gate` は、正味の差が印のファイルの中身の置き換えだけのこの Repository の Pull Request を、印を上げる Pull Request として照らし直し（新しい固定が前の固定の子孫・基準の main の祖先・固定を知る commit）、守りの境のファイルの照らしを、印のファイルの代わりに上げる範囲の差に当てます（範囲に守りの境のファイルがあるときだけ人の判断を求める。範囲の中の前の印のファイルの変化は数えない）

- `review` の `--look`・`--fixed`・`--human` には、人の判断・人の確認の言葉に触れるだけの文を書けます。記録の形（印の言葉の後に `:` などの区切りや、`PASS`・`承認` などの結果の言葉が来る形）は止まります。止まったら `が完了したかを確かめる`・`の完了を待つか` のように言い直します
- `gate` は、機械で確かめられる門の条件（head と検査の記録・main の進み・正本〔`MirumeAI/.github` の main〕の進み・Reviewer の結果・In-PR の残り・人の判断の言葉がこの PR と今の head を名指ししているか・PR の差の守りの境のファイル・PR のコメントの Reviewer の最後の報告の形）が 1 つでも外れたら止まります。通れば、門の記録と head を固定した merge の命令を作ります。`--record` の形は道具の冒頭にあります
- **守りの境のファイル**（#593 の M-1）: PR の正味の差（基準の main から head。名前の変更は前と後の両方の道）に守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`。development-docs の `02_github_workflow/pull_request_review.md` の「人の判断が要る変更」の表の守りの境の行より広く取る。`.claude/`・`.github/`・`scripts/ci/`・`tests/ci/`・`dev/`・`deploy/bundle/` の下〔道のどの段でも〕と、`.ci-*`・`settings.json`・`customer-profile.yaml` などの名前）があれば、作成者と Reviewer の読みに関わらず人の判断が要る物として扱い、`human_required.applies` が false なら止まります（前は、守りの境の照らしを main の取り込みの引き継ぎにしか使わず、作成者が当たらないと読めば人の判断なしに通りました）。`applies` を true にし、merge する head を名指しした人の判断を渡します。門の記録には、守りの境のファイルの数と道（顧客 Repository では数だけ）を書きます。取り込んだ main の差にだけある守りの境のファイルは数えません（取り込みは下の (4) で照らします）。写しの同期の PR を `--record` で通すとき（照らしが外れた・Reviewer を立てた）は、決まりの同期の行のとおり、Reviewer を立てたときだけ、正本の写し（`copy_sync_check.SHARED`）を足すか置き換えて、今の正本の main の同じ道と mode・中身まで同じで、その Repository の `.ci-copy-allow` に無い物を、写しの部分として外します（門の記録にそう書きます。写す中身を入れた正本の PR の門の記録と、Reviewer がこの 3 つを確かめたことは道具が見ない条件です）。Reviewer を立てないときは、写しの部分も中身で表に当てはめるので外しません。`gate --sync` は今のままです
- **Reviewer の最後の結果**（#593 の M-2）: Reviewer ごとの最後の結果は、record.json の `rounds` の並びでなく、見た head で決めます。merge する head を見た回が 1 つでもあれば、その回（2 つ以上なら並びの後の物）を使い、前の head（merge する head の 1 つ目の親）を見た回は、merge する head を見た回が無いときだけ、下の取り込みだけの head の変化の照らしで引き継ぎます（前は並びの最後の回で決め、merge する head の FAIL の後に前の head の PASS を並べると通りました）
- merge の命令は、作業ツリーに `cd` せず、git を流さない形です（#515）。PR の Repository の GitHub の main（`gh api repos/<owner>/<名前>/commits/main --jq .sha`）が門の記録の時の main と同じで、正本の main（`gh api repos/MirumeAI/.github/commits/main --jq .sha`）も同じときだけ、`gh pr ready <番号> -R <owner>/<名前>`（draft のとき）と `gh pr merge <番号> -R <owner>/<名前> --squash --match-head-commit <head>` へ進みます。写しの同期の道具（`sync_copies.py`）が状態の置き場（利用者の cache の `mirumeai/sync-copies/`。共通ルールの clone の隣の外）に作る Core の作業ツリーの PR でも、ガード（#471。そこでの Core の fetch を止める）と食い違わず、どの場所からでもそのまま流せます（ガードが通すことは、門の道具の試験がこの Repository のガードに命令を渡して照らします）。道具の中の照らし（作業ツリーでの main の fetch など）は今のままです。`merged` は、渡した作業ツリーで `git rev-parse` と `gh pr view` を読むだけで、作業ツリーの head を使わず、git の書き込みも fetch もしません（同じ Repository の clone なら、どれを渡しても同じ文）
- 人の判断の言葉のほかの物の名指しは、道具が見分ける形だけを断ります。(1) 番号の印の付いた番号（`#8`・`PR 8`・`Pull Request 8`・`No. 8`・`8 番の PR`・URL の `/pull/8` と、そのすぐ後に並べた番号）が、この PR の番号のほかにある（`#` の付いた Issue の番号も数える）。(2) 名前を出してよい Repository の名前（`gate_record.KNOWN`）・`owner/名前`・URL の Repository が、この PR の Repository と違う。(3) 12 桁以上の並びと、a〜f を含む 7〜11 桁の並びが、merge する head（取り込みだけの head の変化の引き継ぎでは、前に確かめた head）の先頭と違う。見分けない形（印の無い番号〔`8 も同じく`・`Issue 8`〕・owner を付けない顧客 Repository の名前・「もう 1 つの方」のような言い方・12 桁より短い数字だけの並びと 6 桁以下の並び・言葉が merge の判断を示しているか・いくつかの PR を名指しした送信から切り出した 1 行でないか）は通るので、Agent が言葉を読んで確かめます。言葉は 1 行だけを受けます（改行のある言葉は流せません）。決まりの正本は development-docs の `02_github_workflow/pull_request_review.md` の「道具が見分けて断る名指し」「道具が見分けない名指し」「引く言葉の単位」です（development-docs#1131）
- 人の判断の言葉を断るときは、言葉の中に見つけた物（番号〔`#<数>`〕・Repository・head の頭 12 桁・a〜f を含む 7〜11 桁の短い head）を断りの文に添えます（#447。直す所をすぐ分かるように）。言葉そのものは写しません。Repository は、名前を出してよい物（`gate_record.KNOWN`）だけ名前を出し、ほかは「顧客 Repository の名前」とだけ出します。PR の owner でない owner も名前を出しません（「別の owner」）。head が合わないときは、merge する head の頭 12 桁も添えます。通す・断るは変わりません
- Reviewer A・B は既定で立てません（大きい修正が入る PR で人が頼んだときだけ。development-docs#1066 の 2026-12-15 の利用者の決定。#477）。Reviewer を立てていない PR（人が頼んでおらず、頼まれずにも立てていない）は、record.json に `"reviews": "not_requested"` を書き、`rounds` を書きません。`gate` は Reviewer の回を求めずに門の記録を作り、「Reviewer: 立てていない（既定。人が頼んでいない）」と書きます。人の判断が要る変更かは作成者の読み（`readings.author`）だけで受け（A・B の読みの欄は書かない。書けば止まる）、当たるなら今までどおり決まった形の人の判断（`adjudication`）を求めます。Reviewer を立てた PR（人が頼んだとき。頼まれずに立てたとき・頼みを後から取り下げたときも）は、`rounds` に立てた A・B の結果を書き（`reviews` は書かないか `"requested"`。`"not_requested"` を渡さない）、今までどおり照らします。A だけ・B だけを立てたときは `"reviewers": ["b"]` のように立てた役を書きます（書かなければ A と B の両方を立てた物。立てた役の結果が無い・立てていない役の結果か読みがある記録は止まります。#544）（立てた Reviewer の FAIL・BLOCKER・MAJOR・IN-PR は門に残ります。development-docs#1067 の「Reviewer を立てた Pull Request の扱い」）。`reviews` も `rounds` も無い記録（書き漏れ）・`"requested"` なのに `rounds` が無い・`"not_requested"` なのに `rounds` がある・知らない値の記録は止まります。PR のコメント（`gh pr view --json comments`）に Reviewer の最後の報告の形（`Result:`・`BLOCKER:`・`MAJOR:`・`IN-PR REQUIRED FIXES:` の 4 行。数の無い雛形の行は当てません）が 1 つでもあれば、Reviewer を立てた PR として扱い、`"not_requested"` の記録を止め、`gate --sync` も照らしを外れた物として止めます（#593 の M-3。書いた人と、隠されたかは問いません。コメントがその PR の Reviewer の報告でないときは、進めずに人に知らせます）。ほかの、Reviewer を立てていないこと（人が頼んでいないことも。報告をコメントに残していない立てた Reviewer も）は道具が確かめられないので、Agent が確かめて書きます（門の記録の「道具が見ない条件」に入ります。人が頼んだら、頼まれたことを PR のコメントか本文に書いておきます）
- `gate` は、merge する head が main を取り込んだ merge commit で、Reviewer A・B の最後の結果か人の判断の言葉の head が、その 1 つ目の親（取り込む前の head）のとき、次がすべて通ったときだけ、それを引き継ぎます（#455。development-docs#1053 の利用者の決定 a）。(1) 足された commit が main の取り込みの merge 1 つだけで、PR 側の親が前に確かめた head。(2) `git show --cc` が空で、取り込みで足された差が取り込んだ main の差と同じ。(3) 取り込んだ main の差のファイルが PR の差のファイルと交わらない。(4) 取り込んだ main の差に守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`。守りの検査の対象外と許しの一覧 `.ci-*` と Core の `tests/ci/` も。dir の名前そのものの道〔symlink・submodule〕も当てる）が無いか、あっても、門を通った変更だけを取り込んだ（下）。(5) merge する head の検査の記録が PASS。門の記録に、照らした結果・前に確かめた head・人が名指しした head・引き継いだ物を書き、merge の命令は merge する head を固定します。取り込んだ main の差に守りの境のファイルがあるときは、次をすべて満たすときだけ引き継ぎます（#496。development-docs#1074 の 2026-12-16 の利用者の決定 1-B。前は引き継ぎませんでした）。(4a) PR の正味の差（分かれ目から前に確かめた head までと、main 側の親から merge する head まで）が、道・mode・中身まで同じ。(4b) 分かれ目から main 側の親までの commit が、どれも親 1 つ（main に merge commit があれば引き継がない）。(4c)〜(4d) そのうち守りの境のファイルを変えた commit が、どれも、題の終わりの番号（`(#番号)`）のこの Repository の PR の merge commit（merge 済みで、merge commit がその commit）で、その PR に門の記録のコメント（`## Merge の門の記録` で始まる物。書いた人が owner・member・collaborator で、隠されていない物。`gate --sync` の記録も）があり、記録の `merge する head` の行（1 つだけ）が GitHub のその PR の merge した head と同じ。GitHub は `gh pr view` で読むだけです。照らせない（GitHub を読めない・題に番号が無い・merge commit でない直 push・記録が無い・形が違う）ときは引き継ぎません。引き継いだときは、門の記録の (4) の行に、守りの境のファイルを取り込んで引き継いだことと、取り込んだ PR の番号（写しの同期はそう書く）を書きます。1 つでも外れたら止まり、今の門（Reviewer を立てたときは確かめ直しと、merge する head を名指しした人の判断）へ戻します。record.json に書くのは、今までどおり Reviewer が実際に見た head と人の言葉のままです。Reviewer を立てていない記録（`reviews: "not_requested"`）は、引き継ぐ Reviewer の結果が無いので、人の判断の引き継ぎだけを同じ (1)〜(5) で照らします（外れたら、merge する head を名指しした人の判断を取り直します。#477）
- `gate` は、検査の後に正本の main が進んでいても、進みで変わったファイルがどれも正本の検査が読まない物（`gate_record.CANON_NOT_READ`。人と Agent の道具とその試験・人の読む文書。workflow に名指しされた物は除く）なら、検査を流し直さずに通し、門の記録に前と今の正本の commit と変わったファイルを書きます（#455）。ほかの物が変わったら、今までどおり同じ head で流し直すと出して止まります
- 引き継ぎか正本の進みの照らしを使うときは、動いている `gate_record.py` が今の正本の main の物と同じことも照らし、違えば止まります（古い clone の門の道具の照らしで代えないため。clone を最新にして流し直します。検査の流し直しは要りません）
- 道具が見ない門の条件と、人の確認（Human Verification）が要るかは、Agent が確かめてから merge します。base が main でない PR と、人の確認が要る PR は、この道具の外です
- `gate` は、`customer-profile.yaml` を変える PR と、検査が `PROFILE EXPANSION DETECTED` を出した PR で止まります（人の確認が要るので道具の外）。後の方は、検査の出力の終わりの行（`段ごとの記録: <道>`）の場所を読んで見ます。その場所の `summary.json`（検査の道具が書く、検査の Repository・head・結果・基準・正本の commit）が、この PR の Repository と今の head と合い、検査が PASS で、基準と正本の commit が記録の行と合うときだけ、この検査の段ごとの記録として読みます（検査の作業の場所の名前 `mirumeai/w/<番号>` は片付けの後に使い回されるので、別の検査〈同じ head を流し直して落ちた検査・別の基準の検査も〉の記録を照らさないため。#425）。場所は一度だけリンクを辿らずに開き、`summary.json` の照らしと中を歩くのに同じ場所を使います（読む間に道を差し替えられても、照らした場所と違う場所を読みません）。中の物もリンクを辿らず、ふつうのファイルだけを読みます。場所がリンク・権限で開けない、`summary.json` が無い・リンク・ふつうのファイルでない・大きすぎる（4 MiB を超える）・読めない・形が違う・上のどれかが合わない、中に読めない物があるときは、段ごとの記録が読めないものとして扱います。顧客 Repository では止まり（止める文に道と名前を出しません）、検査を流し直します。顧客 Repository でなければ、段ごとの記録の場所が無いときと同じく止めずに、読めなかったことを知らせます（混入の検査は顧客 Repository でだけ流れます）
- `gate --sync` は、写しの同期の PR（正本〔`MirumeAI/.github` の main〕の中身をそのまま写す PR。`sync_copies.py apply` が作る物）を、Reviewer の結果と人の判断の記録（`--record`）の代わりに道具の照らしで門に通します（`--record` の代わりに渡す。照らしが通れば、人の判断を省き、Reviewer A・B も立てません。development-docs#972。development-docs#966 の利用者の決定 5）。上の機械の条件に加えて、次を照らします。(a) 差（基準の main から head）が写し（`copy_sync_check.SHARED`）の中身の置き換えだけ〔写しを足す・消す・mode や種類〈symlink・submodule〉を変える差と、写しのほかの差も外れる。前に受けた回帰テストの件数の行は、写しの同期の道具が直さなくなったので受けない。#406〕。ほかに受けるのは決まった 3 つの形だけ〔2026-12-23 の利用者の決定 27-a。#611〕: 写しの組〈`PAIRS`〉の後ろの物を足す〈前の物が head に普通のファイルである。道・mode・中身が正本の main とバイトまで同じで、出どころは正本の main のその道の履歴を全部辿る〉、やめた写し〈`RETIRED`〉の普通のファイルを消す〈`.ci-copy-allow` にある物は外れる〉、`.claude/settings.json` から、やめた写しを確認なしに流す決まった許可の行だけを `"<行>",` の 1 行で外す〈ほかの行が 1 字でも違う・外した後が許可の一覧から行を除いただけの中身でなければ外れる〉。(b) 変えた写しの中身が今の正本の main とバイトまで同じ。(c) 変えた写しの道が対象の `.ci-copy-allow` に無い。(d) 出どころを辿れる〔前の写しの中身が正本の main のその道の版で〈手で直した写しは外れる〉、その後にその道を変えた正本の commit が、どれも題の番号の正本の PR の merge commit〕。中身が正本の main にあることは (b) で足ります。照らしの git は置き換えの ref を効かせません。全部通ったときだけ、門の記録に Reviewer A・B と人の判断を「省く（写しの同期・道具の照らし）」と書き、head を固定した merge の命令を作ります（Required Verification の PASS は今のまま要ります）。1 つでも外れたら、文を作らずに止まり、人の判断を省かずに今の門（`--record`。写しの部分も中身で「人の判断が要る変更」の表に当てはめ、当たるときは人の判断を取る。Reviewer A・B は人が頼んだときだけ立てる。development-docs の `02_github_workflow/pull_request_review.md` の同期の行。#532）へ戻すと出します。正本の PR の門の記録のコメントは、読むだけで辿って記録に出します（省く条件ではありません。書いた人が owner・member・collaborator のときだけ「門の記録あり」）。ガードの写し（`.claude/hooks/` とその回帰テスト）も決定 5 のとおり省き、門の記録に前と後の中身の hash（記録と同期の後の確かめのため）と、merge の後に手元のガードの hash と回帰テストを確かめること（development-docs の `01_getting_started/claude_code_admin.md` の「ガードを変える」）を書き添えます。正本の中身は、道具の置き場の clone から読み（今の正本の main の commit が無ければ origin の main を fetch する）、照らしの道具（`gate_record.py`・`copy_sync_check.py`・`sync_copies.py`）が正本の main と違えば照らさずに止まります。飛ばした試験があれば、理由を `--skipped-reason` に書きます。どの PR でこの形を使えるかの決まりは、development-docs の `02_github_workflow/pull_request_review.md` の同期の行です。Reviewer を立てた同期の PR は、この形に当たらず、`--record` で立てた Reviewer の結果を照らします（development-docs#1067。PR のコメントに Reviewer の最後の報告の形があれば道具が止めます〔#593〕。報告の形が無いときは道具が見分けないので、門の記録の「道具が見ない条件」に入ります）。揺らぎで流し直した Required Verification の PASS の記録しか無い同期の PR も、照らしが通ってもこの形を使わず、今の門（`--record`）へ戻します。写しの部分も、照らしが外れたときと同じく中身で「人の判断が要る変更」の表に当てはめ、人の判断を省きません（development-docs#984 の同期の行。道具は記録の行から流し直しを見分けないので、門の記録の「道具が見ない条件」に入ります。#418）
- 名前を伏せる Repository（顧客 Repository）の写しの同期の PR は、`sync_copies.py apply` の出力が示す伏せていない記録（状態の置き場の `runs/<…>/logs/<別名>-rv-<head12>.gate.log`。本人だけが読める。そのまま表示しない）を `--rv-log` に渡します（伏せた記録は記録の行の Repository の名前が崩れて読めません）。同期の道具は、検査が門に渡せる形で PASS したときだけこの記録を作り、新しい head の検査を始める前に前の物を、`cleanup` で残りを消します。今の head の物が無ければ（前の版の道具で検査を済ませた同期など）、`apply` が検査を流し直して作ります。マシンビジョンの 2 つの Core（`GDM-machine-vision`・`GDM-machine-vision-engine`）は名前を伏せません（2026-12-09 の利用者の選択 4-a。#383）。開発サーバの入口の Repository（`dev-portal`。別名 `dp`）も名前を伏せません（2026-12-11。#422）
- 両 Core の GitHub での改名の前の名前（`PDM`・`Image-Acquisition-PDM`）は、改名の間（#268）は新しい名前と同じ Repository として扱いましたが、名前替えの段 6 で外しました（#281。development-docs#687）。記録の行の Repository が前の名前（clone の origin が前の URL のまま）なら止まり、人の判断の言葉に前の名前を書くと、別の Repository の名指しとして断ります（GDM-inspection の作業ルートの置き場の名前として残る `PDM/` のように、後ろに `/` が続く置き場の道の形は名指しと読みません。`/` の後ろに番号の前置き・GitHub の道〔`pull`・`issues` など〕が続く形と、`a-PDM/` のように名前の一部の形は今までどおり断ります。`gate_record.FOLDER`。#384）。写しの同期（`sync_copies.py`）は、origin が前の名前の URL の clone を受けません（状態の置き場の clone を消すか、origin を今の URL に直してから流す）。記録の検査（`release_record_check.py`）は、`versions.yaml` の `repository:` の前の名前を受けません
- 顧客 Repository の `versions.yaml` は形の版 3 で、Core の節の鍵は `gdm_inspection_engine`（撮像側）・`gdm_inspection`（GDM）です。`versions.dev.yaml` の鍵・`--dev-pin` の出力・開発の機体の venv の印の鍵・Core の写しを渡す環境の変数（`CORE_ROOT_GDM_INSPECTION_ENGINE`・`CORE_ROOT_GDM_INSPECTION`）も同じ名前です。互換の期間に受けた形の版 2・前の鍵`image_acquisition_pdm`・`pdm`・前の変数の名前（`CORE_ROOT_IMAGE_ACQUISITION_PDM`・`CORE_ROOT_PDM`）は段 6 で外し、書く・渡すと止まります（記録の検査・開発の venv の道具 `dev/make_venvs.py`・据え付けの道具 `deploy/bundle/install_venvs.py`・`install_set.py`。#281）。前の鍵の印で作った開発の venv は、作り直しが要ると言って止まります（`--rebuild` で作り直す）。配布物の束の置き場は、新しい名前 `wheelhouse/gdm-inspection-engine/`・`wheelhouse/gdm-inspection/`（development-docs#687 の名前の対応表で決めた物。v0.11.0 の Release から使います。道具の定数 `BUNDLE_DIRS` の 1 か所に持ちます）と、v0.10.0 までの束を置いた前の名前 `wheelhouse/ia/`・`wheelhouse/pdm/` の両方から探し、同じタグの束が両方にあれば止めます（#274）。据え付けの印の節の名前（`pdm`・`ia`）は機体に残るので替えません
- 形の版 4（#317）は、製品が使う Core の組を `core_set` で宣言し、その組の Core の節だけを書きます。外観検査の組 `inspection` は形の版 3 と同じ節と照らし（撮像側の lock）、マシンビジョンの組 `machine_vision` は `gdm_machine_vision`（`MirumeAI/GDM-machine-vision`）と `gdm_machine_vision_engine`（`MirumeAI/GDM-machine-vision-engine`。無ければ未選択として読む。engine だけは選べない）の節で、タグ・commit と、書いた配布物の hash を Core の記録 `releases/vX.Y.Z.json` と照らします（Core の写しは `CORE_ROOT_GDM_MACHINE_VISION`・`CORE_ROOT_GDM_MACHINE_VISION_ENGINE`）。`versions.dev.yaml` は形の版 1 のまま、受ける Core の鍵を同じ dir の `versions.yaml` の組で決めます。開発の venv の道具は形の版 4 のマシンビジョンの組を扱い（`.venvs/mv` に 2 つの clone から editable で入れる。torch は入れない。#351）、据え付けの道具は形の版 4 の `versions.yaml` で止まります

## merge の列（`merge_queue.py`）

承認済みの Pull Request を、 Repository ごとの 1 本の列で、 main の取り込み・正本の検査・門の記録の文の用意まで進めます（#606。 MirumeAI/development-docs#1253 の 2026-12-23 の利用者の決定 22-1-a〜22-4-a）。 先の Pull Request の merge で main が進んだときの、 取り込みの重ね（引き継げなくなる）・同じ Repository の検査の重なり・main の動きの見落としを、 道具が防ぎます。 **道具が GitHub に書くのは、 作業 Branch への取り込みの push だけです。** 門の記録の投稿と merge は、 道具が用意した文と命令を、 Agent が中身と道具が見ない条件を確かめてから流します（決まりは今のまま）。

```bash
Q=<この Repository の clone>/scripts/ci/merge_queue.py
python3 $Q plan --queue queue.json                 # 並べる（読むだけ。顧客 Repository は --out）
python3 $Q next --repo MirumeAI/<名前>              # 先頭を取り込み・検査・門の記録の文の用意まで（顧客 Repository は --notified）
python3 $Q status --repo MirumeAI/<名前>
python3 $Q drop --repo MirumeAI/<名前> --pr 12 --reason "今日は merge しない"
```

- 列の JSON は `[{"pr": 12, "worktree": "<作業ツリー>", "record": "<門の記録の JSON>", "rv_log": "<任意>"}, ...]` です。`record` は `gate_record.py gate --record` に渡す物と同じ形（人の判断の言葉と日時・Reviewer の結果・follow-up）で、 1 つの列は 1 つの Repository です
- `plan` は、 門の記録の道具の照らし（記録の JSON の読み・人の判断の名指し）を使い、 列に入れられない Pull Request（開いていない・作業ツリーが head と違う・commit していない変更・In-PR の残り・名指しの head が今の head でもその 1 つ目の親でもない・日時を読めない・立てた Reviewer の結果が無いか 0 でない）を理由とともに外します。 順は人の判断の日時の古い順で、 人の判断の要らない Pull Request は後に番号の順、 この Repository の Pull Request で正本の検査が読む物（`gate_record.CANON_NOT_READ` の外）を変える物はどれよりも後です
- `next` は列の先頭の Pull Request だけを進めます。 main が確かめた head（人が名指しした head・Reviewer が見た head）の基準から進んでいれば、 作業 Branch に main を 1 回だけ取り込む merge commit を作って push し（force しない。 衝突したら取り込みをやめる。 確かめた head の後に取り込みが既にあり main がまた進んでいれば、 2 回目は引き継げないので止める）、 新しい head で正本の検査を流し、 門の記録の道具（`gate --record`）で門の記録の文と merge の命令を列の置き場に用意します。 止まった Pull Request はその Pull Request だけ外し（理由は `status` に出る）、 次へ進みます。 検査の揺らぎの流し直しは道具はしません（3 つの条件を Pull Request に書いてから Agent が流し直し、 列に入れ直す）
- 用意した文の Pull Request を Agent が merge したら、 もう一度 `next` を流すと済みにして次へ進みます。 まだ開いていれば待ちます（終了コード 3）
- 顧客 Repository の列は、 merge の前に案件のセッションへ知らせたことを示す `--notified` が無ければ、 検査の後・門の記録の文の前で待ちます（終了コード 3。 知らせてから `--notified` で流すと検査は流し直さない）。 文と出力に Repository の名前を出さず、 `plan`・`status` は `--out` に書きます
- この Repository の列で正本の検査が読む物を変える Pull Request は、 同じ利用者のほかの Repository の列に済んでいない Pull Request があれば待ちます
- 同じ Repository の列は同じ利用者の中で 1 本だけです（利用者の cache の `mirumeai/merge-queue/<Repository の名前の hash>/lock`）。 列の状態・検査の出力・門の記録の文と merge の命令は同じ置き場に本人だけが読める形で置きます
- **列を流す時**は決まった時（1 日 2 回）です（22-4-a。 検査の重なりを時で分ける）。 道具は時を強いません
- 正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、 試験（`test_merge_queue.py`）はこの Repository の検査だけが流し、 道具の守りを壊す行はこの Repository の表（`mutation_check.py`）にあります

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

## Product Release の識別の確かめ（`release_identity_check.py`）

各 Core の Product Release で、版の文字・注釈つきの動かさないタグ・そのタグが指す commit が 1 対 1 に対応するかを確かめます（`preflight` は人がタグを打つ前、`check` はタグの後）。タグを打つのは Core の maintainer（人）だけです。決まりの正本は development-docs の `03_customer_development/release_and_deployment.md` の「Product Release の識別」です。

版の出どころ（`--version-source`）は、`pyproject` なら `pyproject.toml` の `[project].version` です。それが無く、`[project].dynamic` に `version` があり、`[tool.setuptools.dynamic]` が `version = {attr = "<モジュール>.__version__"}` の形（製品のパッケージの形）なら、そのモジュールのファイル（`[tool.setuptools]` の `package-dir = {"" = "<dir>"}` か `[tool.setuptools.packages.find]` の `where` が 1 つの dir ならその下〔両方あれば同じときだけ〕、どちらも無ければ `src/` か根のどちらか 1 つ）の一番上の `__version__ = "<文字列>"` を読みます。`__version__` に結びつく所（代入・`del`・`import`・`global`・`def`・`class`・`except … as`・`match` の `as`）がそれ 1 つでないとき・`globals()` などで名前から書き換えうるとき・式のとき・ファイルが決まらないときは、版の出どころが読めないとして止まります（#329）。置き場の宣言を読めない・ずれる形（`where` が 2 つ以上・`package-dir` と `where` が違う・`setup.py` か `setup.cfg` がある）も、既定に戻らずに止まります。属性から読む形は TOML を読む道具（tomllib）で読むので、Python 3.11 以上で流します。tomllib の無い Python（3.10）では、置き場の宣言を色々な書き方で書けて見落としを塞ぎきれないので、読めないとして止まります（#332）。

## 詳しい文書

- Required Verification と Merge の門の決まり: development-docs の `02_github_workflow/pull_request_review.md`
- 顧客の間の混入の検査の運用（人の確認・宣言の増え方・有効にする順）: development-docs の `03_customer_development/customer_isolation_check.md`
- Product Release の識別: development-docs の `03_customer_development/release_and_deployment.md` の「Product Release の識別」
- 写しの同期: development-docs の `01_getting_started/claude_code_admin.md` の「写しを同期する」
