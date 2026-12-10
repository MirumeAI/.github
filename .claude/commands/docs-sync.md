---
description: development-docs / .github の変更時の整合確認と、週のまとめに積むかの確認、まとめの時の運用の現状・変更記録・開発基盤の方針・入門の資料の直しを行う
---

GitHub 運用、`MirumeAI/.github`、`MirumeAI/development-docs` を変更したので、次を確認・実施してください。

決まりの文書（development-docs の `00_`〜`05_`・`CLAUDE.md`・`README.md`・`CONTRIBUTING.md`）の変更は、急ぎの物（守りの穴・作業が止まる道具の直し・人が急ぎと名指しした物）を除き、development-docs に Issue を作って積み、週 1 回（月曜日）のまとめの Pull Request で入れる。正本は development-docs の `02_github_workflow/github_rules.md` の「決まりの変更のまとめ」。

## 1. Pull Request ごとに確かめること

- **.github との矛盾**: Issue Form / PR Template の**実物**と説明文が食い違っていないか。食い違う場合は `MirumeAI/.github` の実物を優先する。development-docs の記述を直す必要があれば、development-docs に Issue を作って週のまとめに積む
- **Public**: `MirumeAI/.github` は Public。顧客名・顧客固有仕様・社内URL・IPアドレス・認証情報が入っていないか
- **積んだか**: 変更記録の「記録ルール」に当たる変更（GitHub の設定を変えた・運用ルールそのものを変えた・社内開発手順書の更新が要る・後から理由を探しそうな判断をした）や、運用の現状・開発基盤の方針に響く変更なら、development-docs の Issue に積んだか

## 2. 週のまとめの Pull Request で行うこと（まとめ役）

- **運用の現状**: `00_management/current_github_operation.md` を、その週の変更後の実態に合わせる（写しの同期の道具が直す行は除く）。次を取り違えない
  - **実装済み**: リポジトリ内のファイルで確認できる
  - **運用方針**: `development-docs` でルールとして定めている
  - **GitHub 設定未確認**: 設定画面を見ないと強制状態を判断できない
  - 確認していない GitHub 設定を「実装済み」と書かない
- **変更記録**: `00_management/implementation_changelog.md` の「記録（1行形式）」の先頭に、その週の分を 1 行ずつ足す

```markdown
- YYYY-MM-DD #<Issue番号> 変更の要約（社内開発手順書で更新すべき章があれば、その章）
```

  番号は Issue の番号を書く（別の Repository の Issue は `MirumeAI/<Repository>#<番号>` と書く）
- **開発基盤の方針**: development-docs の `docs/development_platform/development_platform.md` の記述に響く変更があれば、原稿を直して版を上げ（付け方は原稿の 8 章）、「変更の履歴」に 1 行を足し、PDF を作り直す（`build_pdf.py`。作り直していないと Required Verification が落ちる）
- **入門の資料**: まとめの merge の後に `python3 docs/guides/check_sources.py --fetch` で古い素材を確かめ、続く Pull Request 1 本で直す（手順は `docs/guides/README.md` の「更新する」）

## 3. 文字コード

`00_`〜`05_` 配下・`docs/` 配下の Markdown と `README.md` / `CONTRIBUTING.md` / `ENCODING.md` は UTF-8 with BOM を維持する。
`CLAUDE.md` と `.claude/` 配下は BOM なし。

確認コマンド:

```bash
for f in $(git diff --name-only main...HEAD | grep '\.md$'); do
  printf '%s: ' "$f"; head -c 3 "$f" | od -An -tx1
done
```

`ef bb bf` で始まっていれば BOM あり。
