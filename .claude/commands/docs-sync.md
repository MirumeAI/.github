---
description: development-docs / .github の変更時に必要な整合確認を行う（運用の現状・変更記録は週 1 回のまとめ）
---

GitHub 運用、`MirumeAI/.github`、`MirumeAI/development-docs` を変更したので、次を確認・実施してください。

運用の現状（`00_management/current_github_operation.md`）・変更記録（`00_management/implementation_changelog.md`）・新しく参加する人向けの資料の素材は、下の 1 に当たる物のほかは、Pull Request ごとには直さない。プラットフォームのセッションが毎週月曜日に、前の週の分をまとめて直す（development-docs の開発の手順〔`02_github_workflow/github_rules.md`〕の「決まりの文書を変えるとき」の「週 1 回のまとめ」。2026-12-11 の利用者の決定）。構築の初期の間（利用者が改めるまで）は例外で、`MirumeAI/.github` と development-docs の Pull Request は、決まりの文書と運用の手続きの直しも週 1 回のまとめを待たずに出し、1 日 1 回にまとめずに門が通りしだい merge する。まとめの Pull Request も週を待たずに出してよい（両 Core も 1 日 1 回にまとめず、顧客 Repository は 1 日 1 回のまま。merge の前に案件のセッションへ知らせる範囲も含め、正本は development-docs の開発の標準〔`01_getting_started/development_standard.md`〕の 7 章の「構築の初期の間の例外」と、同じ「週 1 回のまとめ」の最後の項）。

## 1. 守りの記述との整合

守りの決まり（ガード・設定・守りの検査・秘密・Public に書かないこと・データと顧客の間の混入の決まり・Merge の門・人の判断・人の確認・消す手順と動かす手順）を変えたときだけ、`00_management/current_github_operation.md` の守りの記述が今回の変更の後の実態と一致しているか確認し、食い違えばこの Pull Request で直す（development-docs の外〔`MirumeAI/.github` など〕で変えたときは、development-docs の Issue と Pull Request を別に作り、週を待たずに直す）。ほかの文書がその時に運用の現状を直すと決めている物（混入の照合を有効にした Repository の記録・Repository を作った後の一覧など）も同じ。
特に次を取り違えないこと。

- **実装済み**: リポジトリ内のファイルで確認できる
- **運用方針**: `development-docs` でルールとして定めている
- **GitHub 設定未確認**: 設定画面を見ないと強制状態を判断できない

確認していない GitHub 設定を「実装済み」と書かない。

## 2. 変更記録（週 1 回のまとめのときだけ）

Pull Request ごとには書かない。週 1 回のまとめでは、development-docs の `python3 scripts/weekly_changes.py --since <前の週の月曜日> --until <今週の月曜日>` が出す下書き（その週に merge した development-docs と `MirumeAI/.github` の Pull Request。写しの同期は出さない）から、`00_management/implementation_changelog.md` の「記録ルール」に当たる行（GitHub の設定を変えた・運用ルールそのものを変えた・社内開発手順書の更新が要る・後から理由を探しそうな判断をした）だけを残し、「記録（1行形式）」の先頭に足す。

```markdown
- YYYY-MM-DD #<Issue番号> 変更の要約（社内開発手順書で更新すべき章があれば、その章）
```

番号は Issue の番号を書く（別の Repository の Issue は `MirumeAI/<Repository>#<番号>` と書く）。

- 変更記録に同じ番号で始まる行が既にある物には、道具が印を付ける。印の付いた行は同じ変更かを確かめ、同じなら重ねて足さない（別の Repository の番号と取り違えることがあるので、印だけで決めない）
- PR に出ない変更（人が GitHub の設定を変えたなど）は下書きに出ないので、変えた人かセッションがその時にプラットフォームのセッションに知らせ、まとめで足す
- 構築の初期の間に週を待たずに出すまとめでは、`--since`・`--until` に渡す日を、「週 1 回のまとめ」の最後の項のとおりにする
- 正本は development-docs の開発の手順の「決まりの文書を変えるとき」の「週 1 回のまとめ」の 1

## 3. .github との矛盾確認

- Issue Form / PR Template の**実物**と説明文が食い違っていないか
- 食い違う場合は `MirumeAI/.github` の実物を優先し、両リポジトリを同じ変更で同期する
- `MirumeAI/.github` は Public。顧客名・顧客固有仕様・社内URL・IPアドレス・認証情報が入っていないか

## 4. 開発基盤の文書

開発基盤（Organization 全体の共通ルール・報告の形・ガード・共通の道具、または Core Repository の開発基盤）を変え、development-docs の `docs/development_platform/development_platform.md` の記述に響くなら、次を同じ Pull Request で行う。

- 原稿を直して版を上げる（付け方は原稿の 8 章）
- 原稿の「変更の履歴」に 1 行を足す
- PDF は作り直さず、Git に入れない（生成物。development-docs#970・#1097）。merge の後に、プラットフォームのセッションが development-docs の `scripts/place_internal_docs.py` で社内の資料の置き場に新しい組を置き、読む人は開発サーバの入口の「社内の資料」から読む（正本は development-docs の開発の手順の「決まりの文書を変えるとき」の「社内の資料を置く」）

development-docs の外（`MirumeAI/.github`・Core Repository）の Pull Request で変えたときは、development-docs の Issue と Pull Request を別に作って直す。

## 5. 文字コード

`00_`〜`05_` 配下・`docs/` 配下の Markdown と `README.md` / `CONTRIBUTING.md` / `ENCODING.md` は UTF-8 with BOM を維持する。
`CLAUDE.md` と `.claude/` 配下は BOM なし。

確認コマンド:

```bash
for f in $(git diff --name-only main...HEAD | grep '\.md$'); do
  printf '%s: ' "$f"; head -c 3 "$f" | od -An -tx1
done
```

`ef bb bf` で始まっていれば BOM あり。
