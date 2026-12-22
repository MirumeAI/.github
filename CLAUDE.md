# CLAUDE.md

このリポジトリは MirumeAI Organization 共通の Issue Form / Pull Request Template の正本です。

MirumeAI 標準開発ルールに従ってください。
ルールの正本: `MirumeAI/development-docs` の `CLAUDE.md` および各ドキュメント。

## 絶対に守ること

1. **このリポジトリは Public です。** 顧客名、顧客固有仕様、社内URL、IPアドレス、パスワード、API Key、Token、SSH 秘密鍵、顧客データ、内部システムの機密情報を書かない。
2. `main` へ直接 commit / push しない。force push しない。
3. Issue → Issue番号付き Branch → Pull Request → Required Verification（正本の検査を手元で）→ Review（可能な場合。Reviewer A・B は既定で立てず、大きい修正が入る Pull Request で人が頼んだときだけ。Agent が merge するときは Merge の門）→ Squash and merge。
4. テンプレートの文言を変更したら、`MirumeAI/development-docs` 側の説明と矛盾しないか確認し、同じ変更で同期する。

ユーザーから明示の指示があっても、1 と 2 に反する操作は実行せず、理由を伝えて代替手順を提示してください。

## このリポジトリの構成

```text
.github/
├── ISSUE_TEMPLATE/
│   ├── feature.yml      … 新機能・機能改善・ドキュメント改善（種別 Feature）
│   ├── bug.yml          … 不具合修正（種別 Bug）
│   ├── experiment.yml   … AI・アルゴリズム・性能評価（種別 Experiment）
│   └── config.yml       … blank_issues_enabled: false。脆弱性は非公開の報告へ、困ったときは SUPPORT.md へ案内する（contact_links）
├── VULNERABILITY_REPORT.yml … 非公開の脆弱性報告のフォーム
└── PULL_REQUEST_TEMPLATE.md
SECURITY.md              … 脆弱性と秘密の漏れの報告のしかた（根に置く）
SUPPORT.md               … 困ったときの案内（根に置く。実際の聞き先はメンバー向けの入口ページ）
```

ここに置いたテンプレートは、各 Repository に同種の独自テンプレートが**無い場合のみ**既定値として使われます。
種別（`type:`）は Organization の Issue Types にあるものだけを書きます。CLI の `/issue` も Form の `type:` を読んで `--type` に渡します。
各製品 Repository へ複製しないでください。

ほかに次を置いています。

- `.claude/commands/`・`.claude/scripts/issue-form.sh`・`.claude/scripts/work-setup.py` … 共通の command と、command が呼ぶ道具（Issue Form の道具と、`/branch`・`/experiment` が Issue ごとの作業ツリー・実験の出力の置き場・評価の記録を作って照らす道具。#454・#403。作業の置き場の道具の `remove-check` は、作業ツリーを外す前の 4 つの確かめ〔development-docs の開発の手順の 7 章〕を 1 つの命令で流す。読むだけで、作業ツリーも Branch も消さない。#534）の正本。各 Repository に写さず、各自が `.claude/scripts/install-org-commands.py` で個人の設定（`~/.claude/`）に正本へのリンクを置く（#405。development-docs#966 の利用者の決定 1-(c)・3）。この道具は人が自分で流す（Agent は本物の個人の設定へ流さない）。command を直したら、写しの同期は要らない（clone の pull で届く。写しで置いた人は `--copy` で流し直す）。command が道具を呼ぶ道は `~/.claude/scripts/issue-form.sh`・`~/.claude/scripts/work-setup.py`（道具を足したら、各自が置く道具を流し直すまで個人の設定に無い）。command・Issue Form の道具・作業の置き場の道具は照合の対象〔`copy_sync_check.SHARED`〕に入れず、どの Repository にも写さない（Issue Form の道具の各 Repository の写しと、それを確認なしに流す設定の許可の行は、#406 の段 2 で消し、その後に照合の対象から外した。#409 の Reviewer B の B-1）。`work-setup.py` の評価の記録の照らし（`check_record`）は、共通の検査の評価の記録の型の検査（`scripts/ci/evaluation_record_check.py`。再利用 workflow の入力 `run-evaluation-record-check`）も道で読み込む 1 つの実装なので、`work-setup.py` は正本の検査が読む物（`gate_record.CANON_NOT_READ` に入れない。変えると、ほかの Repository の検査が流し直しになる。#457）
- `scripts/ci/` … 各 Repository の CI が使う検査の正本（手元の正本の検査の道具 `run_required_verification.py` は、job の umask を流す人の shell によらず 022 に決め、job の置き場を 755 で作り、決めた umask を記録の行と段ごとの記録の `summary.json` に出す。#527）、Organization 監査（`org_audit.py`）、顧客案件の Repository を作る道具（`new_customer_repo.py`。Organization の Owner が実行する）、写しの同期の Pull Request をまとめて作る道具（`sync_copies.py`）、Reviewer への頼みと Merge の門の記録の文を作る道具（`gate_record.py`。GitHub へは書き込まない。merge の命令は作業ツリーに `cd` せず、main と正本の main を `gh api` で照らし、`-R` で Pull Request の Repository を名指しする〔写しの同期の道具が Core の作業ツリーを共通ルールの clone の隣の外に作っても、ガードと食い違わない。#515〕。Reviewer を立てていない Pull Request〔既定。人が頼んでおらず、頼まれずにも立てていない〕は、記録の `reviews: "not_requested"` で Reviewer の回なしに門の記録を作り、人の判断が要る変更かは作成者の読みだけで受ける〔当たるなら決まった形の人の判断を求める。`reviews` も `rounds` も無い記録は止まる〕。Reviewer を立てた Pull Request〔人が頼んだか・頼みを取り下げたかに関わらず〕は、`rounds` で立てた Reviewer の結果を照らす〔A だけ・B だけを立てたときは記録の `reviewers` に立てた役を書く。書かなければ両方。#544〕。#477。写しの同期の Pull Request は、`gate --sync` が写しの中身の置き換えだけの差・正本の main とバイトまで同じ中身・`.ci-copy-allow` に無い道・辿れる出どころを照らし、通ったときだけ Reviewer A・B と人の判断を省く門の記録を作る〔外れたら今の門。ガードの写しも省き、hash と merge の後の確かめを書き添える。Reviewer を立てた同期の Pull Request は当たらない〕。MirumeAI/development-docs#972。取り込みだけで head が変わったときは、照らし〔main の取り込みの merge 1 つ・`--cc` が空・ファイルが交わらない・守りの境のファイル（`GUARD_DIRS`・`GUARD_NAMES`）が無いか、あっても Pull Request の正味の差が変わらず、取り込んだ main の commit がどれも親 1 つで、守りの境のファイルを変えた物がどれも門の記録（owner・member・collaborator が書いた物）の head が merge した head と同じ Pull Request の Squash and merge の commit〔写しの同期も。GitHub を読むだけで辿り、照らせなければ引き継がない。#496〕・新しい head の検査が PASS〕が通ったときだけ前の head の Reviewer の結果と人の判断〔Reviewer を立てていない記録では人の判断だけ〕を引き継ぎ、正本が進んでも変わったのが正本の検査が読まない物〔`CANON_NOT_READ`〕だけなら検査を流し直さない。#455）、顧客 Repository の変異の表（`tests/mutation_table.py`）をこの Repository の clone から `--repo <顧客 Repository>` で流す道具（`case_mutation.py`。案件へ写さず、顧客 Repository は表だけを持つ〔2026-12-19 の利用者の決定 a。#446〕。表は実行せずにデータとして読み、一時の写しの上で壊す。Required Verification ではなく、顧客 Repository の検査はまだ流さない。正本の検査が読まない物〔`CANON_NOT_READ`〕。道具の守りを壊す行はこの Repository の表〔`scripts/ci/mutation_check.py`〕）、案件のフォルダの `.cache/` と共通の cache の使い終えた物を片付ける道具（`case_cache.py`。既定は見るだけ）、案件のフォルダの作業ツリー・Branch・cache を数えて一覧にし、人が名指しした作業ツリーと手元の Branch だけを消す道具（`case_cleanup.py`。既定は一覧だけ。名指しの承認で消す検査の作業の場所の残りも、数えて控え、承認の時刻・数・番号と控えの同一性が合う物だけを消す。#432）、変えた所に関わる試験と変異の行だけを正本の検査の前に手元で先に流す道具（`scoped_check.py`。Required Verification ではなく、門の記録にも使わない。MirumeAI/development-docs#1031。選び方の関数は、正本の検査が Pull Request の変異の行を絞るのに読み〔#514。正本の検査が読む物で、`gate_record.CANON_NOT_READ` に入れない〕、各 Core の main では 1 日 1 回全部を流す〔`scripts/ci/README.md`〕）、顧客 Repository の Pull Request が足した標準の外れ（生成物の形・正本の `.gitignore` が外す形のファイル・雛形と決まりの外の根の置き場）を止め、今ある外れを物差しの読む 1 行の JSON で数える検査（`standard_layout_check.py`。再利用 workflow の入力 `run-standard-layout-check`〔既定 true。顧客 Repository でない Repository では照らさない〕。例外の一覧は道具の中に決まりの文書の根拠つきで持つ。雛形の根の並びと根の `.gitignore` の型は、雛形が正本の検査の読まない物〔`CANON_NOT_READ` の `templates/`〕なので実行のときに読まず、同じ物を道具に持つ〔同じであることは試験が照らす〕。#404）
- `scripts/screen_walk/` … 開発の機体で、案件の組の画面に Agent の合言葉でログインして決めた段を押して確かめる共通の道具とその試験（#445。MirumeAI/development-docs#1032 の決定 4）。案件へ写さず、顧客 Repository は画面の段のファイル（`case_tool(sw)` で案件の段と組の読み方を渡す）だけを持ち、この Repository の clone から流す。合言葉の扱い・ログインとログアウトの確かめ・ブラウザの要求の門・環境の入れ替えはこの道具が持つ（扱いの正本は development-docs の `03_customer_development/customer_repository_structure.md` の「Agent のログインの合言葉（`.secrets/`）」）。画面の段のファイルはコードとして同じ処理の中で流れ、道具の守りは箱でない（画面の段を変える Pull Request は、秘密と認証の守りに触れる変更として見る）。顧客名・案件の値・画面の中の値を、道具と試験に書かない
- `scripts/platform/` … プラットフォームのセッションの手元の道具とその試験。今は、Release していない Core の commit から、管理者の試しの venv に入れる試しの束を作る道具（`make_try_bundle.py`。#470。決まりは MirumeAI/development-docs の目標構造の「管理者の試しの venv」と開発の標準の 1 章の置き場。2026-12-17 の利用者の決定 1-B・3-A）。案件へ写さず、照合の対象〔`copy_sync_check.SHARED`〕に入れない。`~/MirumeAI/` の Core の作業ツリーを、この Repository の clone から流して読む。案件のフォルダは読まず書かず、作った束を案件のフォルダへ照らして写すのは案件のセッション（開発の venv の道具の `--try`。決定 2-A・4-A）。もう 1 つは、開発の標準の 8 章の物差しを GitHub から読むだけで毎月数える道具（`standard_metrics.py`。#518。MirumeAI/development-docs#967。数え方は道具の `ROWS` に 8 章の表の行と 1 対 1 で書き、数えられない物差しは理由つきで数えない。顧客 Repository は写しの同期の道具の別名〔手元の `aliases.json`。Public に入れない〕の記号と数だけで出し、別名の無い顧客 Repository・表に無い Repository があれば止まり、書き出す前に読んだ名前・題・Branch の名前・記録の名前が出力に無いことを照らす。GitHub へは書き込まない）。3 つ目は、Core の決め打ち（閉じた値の表・案件の値の形の定数・大域の状態・読み込みの時の副作用・関数とモジュールの長さ）を AST で読むだけで数える道具（`hardcode_count.py`。#583。MirumeAI/development-docs#1242 の E2。照らす Repository のコードを import せず、当たりの一覧はファイル・名前・規則・行の番号だけで値を出さず、`--root` の下に書かない。数えるだけで止めず、Required Verification・再利用 workflow・変異の表に入れない。入れるときは基準の表と一緒に `scripts/ci/` へ移す〔X1〕）。正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、試験はこの Repository の検査だけが流す。顧客名・案件の値を、道具と試験に書かない
- `deploy/bundle/` … 顧客案件の据え付けの道具とその試験の正本（案件の Repository の同じ道へ写す。照合の対象〔`copy_sync_check.SHARED`〕で、雛形から作る案件には写さない〔`new_customer_repo.NOT_FOR_CUSTOMER`〕。案件に依る所は案件の根の `pyproject.toml` から読み、顧客の名前と値を書かない。据え付けの道具（部品を含む製品の束を作る `deploy/bundle/make_product_bundle.py` と、束を入れて照らす `deploy/bundle/install_*.py`）と、部品を守る試験（据え付けの道具の試験 `deploy/bundle/test_*.py`）と、それを流す所を変える Pull Request は、試験だけの変更でも人の判断が要る変更（守りの境）として扱う。正本の中身をそのまま写す写しの同期の Pull Request は、`MirumeAI/development-docs` の `02_github_workflow/pull_request_review.md` の同期の行の条件をすべて満たすときに限り、正本のこの変更の門で判断が済む（満たさないときは、その Pull Request の中身でこの扱いに当てはめる）。#298。道具の名指しは利用者の選択 2-a）
- `dev/` … 顧客案件の開発の機体の venv の道具とその試験の正本（案件の Repository へ写さず、道具はこの Repository の clone から `--repo <案件の Repository>` で流し、試験は再利用 workflow の入力 `run-dev-venv-test` で、案件の Repository を `CI_ROOT` にして流す〔#406。development-docs#966 の決定 4〕。各 Repository の写しは #406 の段 2 で消し、照合の対象から外した。雛形から作る案件にも写さない。機体へは配らない。組の venv は今ある `.venvs/src/` の Core の作業ツリーから入れ、道具は作業ツリーを新しく作らない〔移る間の決まり。2026-12-17 の利用者の決定 6-A。#470〕。組を配布物から入れる形へ移すとき〔目標構造の「移る順」の 4。人に聞いてから〕は、`--release` が `versions.yaml` の Release の版の Core の束を、その `tag`・`commit`・`sha256sums_sha256`・`wheel_sha256` と照らしてから editable でなく入れ、組の印に入れた束の版と sha256 を書く〔`.venvs/src/` と Core の clone は読まず・消さない。配布物から入れた組は `--release` なしでは止まる。#520〕。管理者の試しの venv〔`--try`〕は、プラットフォームのセッションが `scripts/platform/make_try_bundle.py` で作った試しの束を、案件のセッションが `--try-sums`〔束の SHA256SUMS の sha256〕と `--try-from` で照らして案件のフォルダの `wheelhouse/try/` に写し、Product Release の束と組んで editable でなく入れる〔決定 2-A・4-A。束の形の正本はその道具。試験は `scripts/platform/` を読まず、作った束を受ける往復の試験は `scripts/platform/test_try_round_trip.py`〕。守りを壊す変異の行はこの Repository の表〔`scripts/ci/mutation_check.py`〕に置く。開発の venv の道具（`dev/make_venvs.py`。顧客案件の差し込みの部品を venv に入れ、登録を照らす）と、部品を守る試験（部品の登録の照らしと入れ直しの試験。`dev/test_make_venvs.py` の `product_problem` の試験など）と、それを流す所を変える Pull Request は、試験だけの変更でも人の判断が要る変更（守りの境）として扱う。正本の中身をそのまま写す写しの同期の Pull Request は、`MirumeAI/development-docs` の `02_github_workflow/pull_request_review.md` の同期の行の条件をすべて満たすときに限り、正本のこの変更の門で判断が済む（満たさないときは、その Pull Request の中身でこの扱いに当てはめる）。#298。道具の名指しは利用者の選択 2-a）
- `docs/マニュアル_仕様書/.gitignore` … 顧客案件の納品書類の作業場所で Git に入れない物（顧客の画像・PDF・zip・完成版・持ち出し・Word・Excel・PowerPoint の資料・Office の一時のファイル。`素材/images/` の下は README と撮影の一覧だけを追跡する）の正本（案件の Repository の同じ道へ写す照合の対象で、雛形から作る案件には作るときに写す〔`new_customer_repo.FROM_CANONICAL`〕。今ある案件へは案件ごとの Pull Request で足す。外す範囲は 2026-12-10 の利用者の選択 2-a。#393。作業場所の README は雛形の同じ道〔`templates/customer-project/docs/マニュアル_仕様書/README.md`〕に置く。外す拡張子から文字の形〔`.svg`。`customer_isolation_check.DOCS_TEXT_SUFFIXES`〕を除いた物が、混入の検査が `docs/` で読まない形〔`DOCS_SKIP_SUFFIXES`。development-docs#931〕で、変えるときは同じ変更で両方を直す〔試験が比べる〕。標準の置き場と生成物の検査〔`scripts/ci/standard_layout_check.py`〕も、実行のときにこのファイルを読んで、顧客 Repository の Pull Request が足したファイルを照らす〔正本の検査が読む物。#404〕）
- `docs/技術仕様書/.gitignore` … 顧客案件の社内向けの技術仕様書の置き場で Git に入れない物の正本（2026-12-19 の利用者の決定 a。#436）。**許す物を並べる形**で、すべてを外し、dir・Markdown（`*.md`・`*.MD`）・組み立ての道具（`*.py`）・このファイルだけを通す。置き場の中のどの `素材/images/` も、下は README.md だけを通す（納品書類の作業場所の正本の「`素材/images/` の下は README と撮影の一覧だけを追跡する」と同じ考え。2026-12-19 の利用者の決定 C。通す行の後ろに置き、最後に当たった型に従わせる。戻す dir は 1 段だけで、`素材/images/<dir>/` の下の dir は README も外す。今その置き場を持つ案件の形より緩めないため）。形は納品書類の作業場所の正本の、外す物を並べる形とは違う（型の行は試験が並びまで照らし、通す形を足すのはこのファイルの Pull Request で決める。このファイルが置き場のすべての道に当たるので、案件の根の `.gitignore` の行は置き場の中に効かない）。案件の Repository の同じ道へ写す照合の対象〔`copy_sync_check.SHARED`〕で、置くのは技術仕様書を作る案件だけ。雛形から作る案件には写さず〔`new_customer_repo.NOT_FOR_CUSTOMER`〕、案件が置き場を作る Pull Request で写す。写しを持たない Repository は照合せず、写しの同期の道具も足さない。拡張子を外す行が無いので、混入の検査の読まない形〔`DOCS_SKIP_SUFFIXES`〕とは比べず、通す形〔拡張子と名前。`素材/images/` の下の README.md も〕がどれも混入の検査が `docs/` で読む文字の形で、読まない形に無いことを試験が照らす。標準の置き場と生成物の検査も、実行のときにこのファイルを読み、写しを置く前の案件でも `docs/技術仕様書/` の下に足したファイルを正本の型で照らす〔正本の検査が読む物〕
- `templates/customer-project/` … 顧客案件の Repository の雛形。**中の `CLAUDE.md` は案件の Repository 用で、この Repository の規則ではありません。** Claude Code のガードと設定（`.claude/hooks/`・`.claude/settings.json`）は雛形に置かず、作るときに正本（この Repository）から写し・作ります（共通の command と Issue Form の道具は写しません）。雛形の根の並びか根の `.gitignore` の型を変えるときは、同じ変更で `scripts/ci/standard_layout_check.py` の `TEMPLATE_ROOT`・`TEMPLATE_IGNORE` も直します（試験が比べる。#404）。試しの道具のコードの置き場（`experiments/<Issue 番号>/`。MirumeAI/development-docs#1214 の決定 1-a・2-a。#586）の `.py` も、雛形の Core の内部を読まない試験（`tests/product/test_no_core_import.py`）が照らし、受ける公開の面の表は置き場ごと・Core ごとに持ちます（判定側の物は使う Pull Request で足す。守りを壊す行は雛形の `tests/mutation_table.py` に置き、`scripts/ci/test_case_mutation.py` が行の形と置換前の在りかを照らす）

## 変更時の手順

1. テンプレートを変更する
2. `MirumeAI/development-docs` の次のドキュメントと矛盾しないか確認する
   - `02_github_workflow/issue.md`
   - `02_github_workflow/github_rules.md`（開発の手順。§5 に Pull Request の本文に書くこと）
   - `02_github_workflow/pull_request_review.md`
   - `02_github_workflow/organization_templates.md`
   - `00_management/current_github_operation.md`
   - `03_customer_development/customer_isolation_check.md`（顧客の間の混入の検査と、雛形の `customer-profile.yaml` を変えたとき）
3. `development-docs` の変更記録（`00_management/implementation_changelog.md`）と運用の現状は、PR ごとに書かない。プラットフォームのセッションが週 1 回のまとめで直す（`development-docs` の開発の手順の「決まりの文書を変えるとき」）。構築の初期の間（利用者が改めるまで）は例外で、この Repository と `development-docs` の PR は週 1 回のまとめを待たずに出し、1 日 1 回にまとめずに門が通りしだい merge する。まとめの PR も週を待たずに出してよい（両 Core も 1 日 1 回にまとめず、顧客 Repository は 1 日 1 回のまま。merge の前に案件のセッションへ知らせる範囲も含め、正本は `development-docs` の開発の標準の 7 章の「構築の初期の間の例外」）。守りの決まりを変えて運用の現状の守りの記述が食い違うときと、ほかの文書がその時に運用の現状を直すと決めている物は、`development-docs` の Issue と PR を別に作り、週を待たずに直す（`development-docs` の開発の手順の「決まりの文書を変えるとき」の守りの記述の項）
4. 両リポジトリの Pull Request を相互にリンクする

## 文字コード

このリポジトリのファイルは BOM なし UTF-8 で保存します。
`ISSUE_TEMPLATE/*.yml` は GitHub が解析するため、BOM を付けないでください。
