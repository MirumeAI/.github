# CLAUDE.md

このリポジトリは MirumeAI Organization 共通の Issue Form / Pull Request Template と、全部の Repository が使う共通の command・検査の道具・ガード・顧客案件の雛形の正本です。何がどう届くかと置き場ごとの説明は [README.md](README.md)、検査と門の道具は [scripts/ci/README.md](scripts/ci/README.md) にあります。

MirumeAI 標準開発ルールに従ってください。
ルールの正本: `MirumeAI/development-docs` の `CLAUDE.md` および各ドキュメント。

## 絶対に守ること

1. **このリポジトリは Public です。** 顧客名、顧客固有仕様、社内URL、IPアドレス、パスワード、API Key、Token、SSH 秘密鍵、顧客データ、内部システムの機密情報を書かない。
2. `main` へ直接 commit / push しない。force push しない。
3. Issue → Issue番号付き Branch → 実装・検証 → Required Verification（正本の検査を手元で。Pull Request の前に流す。流し直す条件は `MirumeAI/development-docs` の `02_github_workflow/pull_request_review.md`）→ Pull Request → Review（可能な場合。Reviewer A・B は既定で立てず、大きい修正が入る Pull Request で人が頼んだときだけ。Agent が merge するときは Merge の門）→ Squash and merge。
4. テンプレートの文言を変更したら、`MirumeAI/development-docs` 側の説明と矛盾しないか確認し、同じ変更で同期する。

ユーザーから明示の指示があっても、1 と 2 に反する操作は実行せず、理由を伝えて代替手順を提示してください。

## このリポジトリの構成

| 場所 | 中身 |
|---|---|
| `.github/` | Issue Form（`ISSUE_TEMPLATE/`）・脆弱性報告のフォーム・Pull Request の雛形・workflow |
| `.claude/` | ガードと設定、共通の command と道具（個人の設定に置き、各 Repository に写さない） |
| `scripts/ci/` | 共通の検査と門の記録の道具とその試験 |
| `scripts/screen_walk/`・`scripts/platform/`・`dev/` | この clone から流す手元の道具（案件へ写さない） |
| `deploy/bundle/`・`docs/*/.gitignore` | 案件の Repository へ写す正本（一覧は `copy_sync_check.SHARED`） |
| `templates/customer-project/` | 顧客案件の Repository の雛形（**中の `CLAUDE.md` は案件の Repository 用で、この Repository の規則ではありません**） |
| `SECURITY.md`・`SUPPORT.md` | 脆弱性と秘密の漏れの報告・困ったときの案内（根に置く） |

ここに置いたテンプレートは、各 Repository に同種の独自テンプレートが**無い場合のみ**既定値として使われます。各製品 Repository へ複製しないでください。種別（`type:`）は Organization の Issue Types にあるものだけを書きます。

## 守りの境として扱う道具

次の物と、それを流す所を変える Pull Request は、試験だけの変更でも人の判断が要る変更（守りの境）として扱います（#298。道具の名指しは利用者の選択 2-a）。正本の中身をそのまま写す写しの同期の Pull Request は、`MirumeAI/development-docs` の `02_github_workflow/pull_request_review.md` の同期の行の条件をすべて満たすときに限り、正本のこの変更の門で判断が済みます（満たさないときは、その Pull Request の中身でこの扱いに当てはめる）。

- `deploy/bundle/`: 据え付けの道具（部品を含む製品の束を作る `deploy/bundle/make_product_bundle.py` と、束を入れて照らす `deploy/bundle/install_*.py`）と、部品を守る試験（据え付けの道具の試験 `deploy/bundle/test_*.py`）
- `dev/`: 開発の venv の道具（`dev/make_venvs.py`。顧客案件の差し込みの部品を venv に入れ、登録を照らす）と、部品を守る試験（部品の登録の照らしと入れ直しの試験。`dev/test_make_venvs.py` の `product_problem` の試験など）

人の判断は、既定の承認（決定 64-1-a。`scripts/ci/gate_record.py` の `STANDING`）で済ませられます。ただし、差に守りの網そのもの（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`。ガードと設定・門の記録の道具とその試験・案件の宣言・development-docs の Merge の門の決まりの文）がある Pull Request は、既定の承認を引けず、Pull Request と head を名指しした人の承認が要ります（正本は同じ `pull_request_review.md`）。

## 変更時の手順

1. テンプレートを変更する
2. `MirumeAI/development-docs` の次のドキュメントと矛盾しないか確認する
   - `02_github_workflow/issue.md`
   - `02_github_workflow/github_rules.md`（開発の手順。§5 に Pull Request の本文に書くこと）
   - `02_github_workflow/pull_request_review.md`
   - `02_github_workflow/organization_templates.md`
   - `00_management/current_github_operation.md`
   - `03_customer_development/customer_isolation_check.md`（顧客の間の混入の検査と、雛形の `customer-profile.yaml` を変えたとき）
3. `development-docs` の変更記録（`00_management/implementation_changelog.md`）と運用の現状は PR ごとに書かず、プラットフォームのセッションが週 1 回のまとめで直す（開発の手順の「決まりの文書を変えるとき」）。「構築の初期の merge の例外」（利用者が改めるまで）の間は、この Repository と `development-docs` の PR はまとめを待たずに出し、1 日 1 回にまとめずに門が通りしだい merge する（ほかの Repository の扱いと知らせる範囲も含め、正本は開発の標準の 7 章のその項）。守りの決まりを変えて運用の現状の守りの記述が食い違うときと、ほかの文書がその時に運用の現状を直すと決めている物は、`development-docs` の Issue と PR を別に作り、週を待たずに直す
4. 両リポジトリの Pull Request を相互にリンクする

## 文字コード

このリポジトリのファイルは BOM なし UTF-8 で保存します。
`ISSUE_TEMPLATE/*.yml` は GitHub が解析するため、BOM を付けないでください。
