# MirumeAI/.github

MirumeAI Organization の、すべての Repository で共通に使う物の正本です。

> **重要**
> この Repository (`MirumeAI/.github`) は Public で運用します。
> 顧客名、社内URL、IPアドレス、秘密情報、具体的な認証情報などは記載しないでください。

## 目的

MirumeAI では、事業ごとの Core や顧客ごとの Repository など、いくつもの Repository を同じ決まりで開発します。同じであるべき物を各 Repository が別々に持つと、直しが一部にだけ入り、少しずつずれていきます。そこで、どの Repository でも同じであるべき物（雛形・守りの仕組み・検査の道具）をこの 1 か所に置き、ここで直せば全体に行き渡るようにしています。

開発の手順と決まりそのもの（Merge の門など）の正本は、Private の `MirumeAI/development-docs` です。この Repository は、その決まりを支える雛形と道具を持ちます。

## どう届くか

| 届き方 | 何が | どうなる |
|---|---|---|
| GitHub が既定として見せる | Issue と Pull Request の雛形（画面では白紙の Issue を選べない）、脆弱性の報告と困ったときの案内 | 各 Repository は複製せずに使う（同じ種類のファイルを持たないとき） |
| 個人の設定に置く | 共通の command（`/issue`・`/pr`・`/branch`・`/experiment`・`/customer-request`・`/docs-sync`）と、command が呼ぶ道具（Issue Form の道具 `issue-form.sh`・作業の置き場を作り、作業ツリーを外す前の確かめを流す道具 `work-setup.py`） | 各 Repository に写さない。各自が、この Repository の clone（main）で `.claude/scripts/install-org-commands.py` を流し、個人の設定（`~/.claude/commands/`・`~/.claude/scripts/`）に正本へのリンクを置く。clone を pull すれば新しくなる（リンクが読まれないときは `--copy` で写しにする。写しは pull しても新しくならないので、pull したら `--copy` で流し直す。command と道具が増えたときは流し直す）。置いた物が正本の今の中身と同じかは `--check` で照らす（何も書き換えない。古い写し・先が正本でないリンク・置かれていない物があれば、名前と理由を出して終了コード 1） |
| 各 Repository へ写す | Claude Code のガード（入口と主の script の組。回帰テストは正本の検査だけが流し、写しは同期で消す。#604）、顧客案件の据え付けの道具、顧客案件の納品書類の作業場所と社内向けの技術仕様書の置き場の `.gitignore`。一覧は `scripts/ci/copy_sync_check.py` の `SHARED` | 各 Repository では直さない。ここで直し、同期の Pull Request で配る。写しが正本と同じかは、検査が照らす |
| 呼んで・流して使う | 共通の検査（再利用 workflow と検査の道具）、顧客案件の開発の機体の venv の道具（`dev/`）、開発の機体で案件の組の画面を確かめる道具（`scripts/screen_walk/`）、顧客 Repository の変異の表を流す道具（`scripts/ci/case_mutation.py`） | 各 Repository の workflow が呼ぶ。merge の前の検査は、この Repository の clone から手元で流す。開発の機体の venv の道具は、この Repository の clone から `--repo <案件の Repository>` で流す（写さない。試験は再利用 workflow の入力 `run-dev-venv-test`）。画面の確かめの道具は、顧客 Repository が画面の段のファイルだけを持ち、この Repository の clone から流す（写さない）。変異の表を流す道具も、顧客 Repository が表（`tests/mutation_table.py`）だけを持ち、この Repository の clone から `--repo <顧客 Repository>` で流す（写さない。#446） |
| 新しい Repository の元にする | 顧客案件の Repository の雛形 | 顧客案件の Repository を作るときに写す |

## 構成

道具ごとの使い方・引数・終了コードは、各道具の頭の説明にあります。「正本の検査が読む物」は、変えて固定の印（`scripts/ci/CANONICAL_PIN`）を上げると、ほかの Repository の正本の検査が流し直しになる物です（読まない物の一覧は `scripts/ci/gate_record.py` の `CANON_NOT_READ`）。

| 場所 | 何のためか |
|---|---|
| `.github/` | Issue Form（Feature・Bug・Experiment。種別 `type:` は Organization の Issue Types にある物だけ）・Pull Request の雛形・脆弱性の報告の窓口（`ISSUE_TEMPLATE/config.yml` で白紙の Issue を閉じ、脆弱性は非公開の報告へ、困ったときは `SUPPORT.md` へ案内する）と、workflow（各 Repository が呼ぶ再利用 workflow と、この Repository の検査） |
| `.claude/hooks/`・`.claude/settings.json` | Claude Code のガード（作業 Branch でない Branch への commit などを止める）とこの Repository の設定（新しい顧客 Repository の設定の元にもなる） |
| `.claude/commands/`・`.claude/scripts/` | 共通の command と、command が呼ぶ道具（`issue-form.sh`・`work-setup.py`）と、それを個人の設定に置く道具（`install-org-commands.py`。人が自分で流し、Agent は本物の個人の設定へ流さない）の正本。照合の対象（`copy_sync_check.SHARED`）に入れず、どの Repository にも写さないので、command を直しても写しの同期は要らない。`work-setup.py` の評価の記録の照らしは、検査の `scripts/ci/evaluation_record_check.py` も道で読む 1 つの実装なので、`work-setup.py` は正本の検査が読む物 |
| `scripts/ci/` | 共通の検査と門の道具とその試験。道具ごとの流し方と照らす物は [scripts/ci/README.md](scripts/ci/README.md) |
| `deploy/bundle/` | 顧客案件の据え付けの道具とその試験（案件の Repository の同じ道へ写す正本。照合の対象で、雛形から作る案件には写さない〔`new_customer_repo.NOT_FOR_CUSTOMER`〕。案件に依る所は案件の根の `pyproject.toml` から読み、顧客の名前と値を書かない。venv と製品の wheel の Python の版は [scripts/ci/README.md](scripts/ci/README.md) の「この置き場の外の手元の道具」）。守りの境として扱う物は [CLAUDE.md](CLAUDE.md) の「守りの境として扱う道具」 |
| `scripts/screen_walk/` | 開発の機体で、案件の組の画面に Agent の合言葉でログインして決めた段を押して確かめる共通の道具とその試験（#445。案件へ写さない。顧客 Repository は画面の段のファイル〔`case_tool(sw)` で案件の段と組の読み方を渡す〕だけを持ち、この Repository の clone から流す。合言葉の扱いの正本は development-docs の `03_customer_development/customer_repository_structure.md` の「Agent のログインの合言葉（`.secrets/`）」。顧客名・案件の値・画面の中の値を、道具と試験に書かない）。画面の段のファイルはコードとして同じ処理の中で流れ、道具の守りはうっかりを止める壁で箱でない（画面の段を変える Pull Request は、秘密と認証の守りに触れる変更として見る）。画面の段のファイルと、それが読み込みの道に足した置き場から読み込むファイルは、ファイル・置き場・上の置き場に本人のほかの人が書き込める形があれば止め、照らした中身を流す（#479・#482。Python と venv の置き場・この Repository の clone の書き手と、利用者と群の名簿が全部を出すことは、道具が照らさない前提。`-I` の無い流しは止める）。直の要求は転送に付いていかず、ブラウザの要求は、ブラウザの中の門と、道具が同じ処理の中に持つ手元の門（forward proxy。組の口への送りも通す）の二重の門で照らし（門〔route〕を通らない転送の先・先読み・ダウンロードのリンクなども、手元の門で画面の段の決め方とログインの送り口を閉じる守りに当たり、断った物は記録して通らない扱いにする。`CONNECT` は断って記録し、流れごとの無作為の資格の無い送りは断る。#461）、窓の WebSocket は通さず、HTTP でない送りの口と門を通らない送りの口（Worker・WebSocketStream・WebRTC・fetchLater・sendBeacon・keepalive の送りなど）は使えなくして重ねて塞ぐ（断った送りはどこにも届かない。断りの記録はできる限りのもので、残らないことがある）。画面の段が決めた組は、道具が起動の記録で照らし直す（組が動いている・口の番号が記録の待ち受けの番号に入る・記録の作業ルートが渡した作業ルートと同じ・開発の機体の組）。読む起動の記録は、撮像側の Core の製品の起動の土台の記録（設定の置き場所の親の `.state/serve/`。記録の形の版 1 と 2。画面の段が組の設定の置き場所を渡す）と、前の案件の起動の命令の記録（作業ルートの `app_run/`）の 2 つで、どちらも同じ照らしを通す（#539） |
| `scripts/platform/` | プラットフォームのセッションと、作業者へ写す人の手元の道具とその試験。Release していない Core の commit からプラットフォームの試しの venv に入れる試しの束を作る `make_try_bundle.py`（#470。案件のフォルダは読まず書かず、束を案件のフォルダの外の試しの置き場へ照らして写すのは、プラットフォームのセッションが流す開発の venv の道具の `--try`。案件のフォルダへは写さない。development-docs#1209・#571）と、開発の標準の 8 章の物差しを GitHub から読むだけで毎月数える `standard_metrics.py`（#518。顧客 Repository は写しの同期の道具の手元の別名〔Public に入れない〕の記号と数だけで出す）と、作業者の作業ルートへ学習用の Dataset を写す前と後を照らす `data_manifest.py`（#734。写すホストの root が流す。development-docs の「作業者の作業ルートへの写し」の 630-2-a。manifest の作り方は撮像側の `scripts/data_manifest.py` と同じで、出すのは 3 つの値と OK・NG だけ）と、Core の大きいモジュールの分けが移しただけかを基準の commit と head で照らし、Pull Request の本文に貼る記録の行を出す `split_move_check.py`（#738。development-docs#1465 の X0。定義が子に同じ AST で 1 回だけある・入口が外の読む名前を出し直す・決め打ちの基準の表の和が増えない・変異の行の置換前が子に 1 回だけある、を git の中身から import せずに読む。子の別名の属性で読む形に移した所は申告 `--via` で読み替え、変異の行の字にも同じ読み替えを当てて「読み替えだけ」と数える。#740）。案件へ写さず、照合の対象に入れない。正本の検査が読まない物で、試験はこの Repository の検査だけが流す |
| `dev/` | 顧客案件の開発の機体の venv の道具とその試験（案件の Repository へ写さず、この Repository の clone から `--repo <案件の Repository>` で流す正本。試験は再利用 workflow の入力 `run-dev-venv-test` で、案件の Repository を `CI_ROOT` にして流す。雛形から作る案件にも写さず、機体へは配らない。案件に依る所は案件の根の `pyproject.toml` から読む。組の venv は今ある `.venvs/src/` の Core の作業ツリーから入れ、配布物から入れる形〔`--release`〕・プラットフォームの試しの venv〔`--try`。案件のフォルダの外の試しの置き場で作る。#571。作った物だけの作業ルートから組の起動の入口で画面を起こす手順は #719〕は道具の頭の説明）。守りを壊す変異の行はこの Repository の表（`scripts/ci/mutation_check.py`）。守りの境として扱う物は [CLAUDE.md](CLAUDE.md) の「守りの境として扱う道具」 |
| `docs/マニュアル_仕様書/` | 顧客案件の納品書類の作業場所で Git に入れない物（顧客の画像・PDF・zip・完成版・持ち出し・Office の資料）を外す `.gitignore`（案件の Repository の同じ道へ写す正本。新しい案件には作るときに写し〔`new_customer_repo.FROM_CANONICAL`〕、今ある案件へは案件ごとの Pull Request で足す。作業場所の README は雛形にある）。外す拡張子から文字の形（`.svg`）を除いた物は、混入の検査が `docs/` で読まない形（`customer_isolation_check.DOCS_SKIP_SUFFIXES`）と同じで、変えるときは同じ変更で両方を直す（試験が比べる）。標準の置き場と生成物の検査も実行のときにこのファイルを読む |
| `docs/技術仕様書/` | 顧客案件の社内向けの技術仕様書の置き場で Git に入れない物を外す `.gitignore`（許す物を並べる形で、すべてを外し、dir・md・py と、このファイルだけを通す。`素材/images/` の下は README.md だけ。案件の Repository の同じ道へ写す正本。置くのは技術仕様書を作る案件だけで、雛形から作るときには写さず、案件が置き場を作る Pull Request で写す。#436）。型の行は試験が並びまで照らし、通す形がどれも混入の検査が `docs/` で読む文字の形であることも試験が照らす。標準の置き場と生成物の検査も、写しを置く前の案件で実行のときにこのファイルを読む |
| `templates/customer-project/` | 顧客案件の Repository の雛形。始め方は中の `README.md`。中の `CLAUDE.md` は案件の Repository 用で、この Repository の規則ではない。ガードと設定は雛形に置かず、作るときに正本から写し・作る（共通の command と Issue Form の道具は写さない）。根の並びか根の `.gitignore` の型を変えるときは、同じ変更で `scripts/ci/standard_layout_check.py` の `TEMPLATE_ROOT`・`TEMPLATE_IGNORE` も直す（試験が比べる）。試しの道具のコードの置き場（`experiments/<Issue 番号>/`）の `.py` も、雛形の Core の内部を読まない試験（`tests/product/test_no_core_import.py`）が照らす（守りを壊す行は雛形の `tests/mutation_table.py`） |
| `SECURITY.md`・`SUPPORT.md` | 脆弱性と秘密の漏れの報告、困ったときの案内 |
| `CONTRIBUTING.md` | Organization の開発の流れと Branch の名前の要約（手順の正本は development-docs） |
| `CLAUDE.md` | この Repository で作業する Claude Code への指示 |

## 変えるとき

- 写し（一覧は `scripts/ci/copy_sync_check.py` の `SHARED`）は、各 Repository で直しません。この Repository で正本を直し、merge の後に同期します
- 守りに関わる物（ガードとその試験、`.claude/settings.json`、CI の守りの検査とそれを流す workflow、[CLAUDE.md](CLAUDE.md) の「守りの境として扱う道具」など）を変えるときは、merge の前に人の判断が要ります。門の記録の道具は、Pull Request の差に守りの境のファイル（`scripts/ci/gate_record.py` の `GUARD_DIRS`・`GUARD_NAMES`）があれば、読みに関わらず人の判断を求めます。人の判断は既定の承認（決定 64-1-a）で済ませられますが、守りの網そのもの（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）を変えるときは、名指しの人の承認が要ります（[CLAUDE.md](CLAUDE.md) の「守りの境として扱う道具」）
- 変え方の流れは [CONTRIBUTING.md](CONTRIBUTING.md) と、この Repository の [CLAUDE.md](CLAUDE.md) の「変更時の手順」にあります

## 詳しい文書

- 検査の道具ごとの流し方と照らす物（merge の前の検査・門の記録・顧客の間の混入の検査と宣言の書き方・Product Release の識別など）: [scripts/ci/README.md](scripts/ci/README.md)
- 開発の流れと Issue・Pull Request の書き方: development-docs の `02_github_workflow/github_rules.md`
- レビュー・Merge の門・人の判断が要る変更の一覧: development-docs の `02_github_workflow/pull_request_review.md`
- ガードと写しの同期: development-docs の `01_getting_started/claude_code_admin.md`（「ガードを変える」「写しを同期する」）
- 顧客別開発と顧客 Repository: development-docs の `03_customer_development/`
