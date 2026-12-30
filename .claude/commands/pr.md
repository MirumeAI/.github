---
description: 共通 PR テンプレートに沿った Pull Request を、事前チェックのうえ最小限の分量で作成する
argument-hint: [関連Issue番号]
---

現在の Branch: !`git branch --show-current`
main からの差分: !`git diff origin/main...HEAD --stat | tail -30`

## 1. 事前チェック

本文を書く前に確認し、問題があれば先に指摘する。

1. Issue の作業範囲から逸脱した変更が混ざっていないか
2. 秘密情報・認証情報・顧客データ・`.env`・大容量ファイルが含まれていないか
3. 不要な生成物やログが含まれていないか
4. Issue の完了条件 / 成功条件を満たしているか
5. 必要なテスト・動作確認・実験を実施したか
6. 本文と commit の文に、顧客名・顧客の値・社内 URL・IP・認証情報・手元の道を書いていないか（`MirumeAI/.github` は Public。本文は作った時点で公開される）

## 2. テンプレートを取得する

項目を自分で書かず、正本から取得する。

```bash
gh api repos/MirumeAI/.github/contents/.github/PULL_REQUEST_TEMPLATE.md --jq .content | base64 -d
```

取得した見出しと順序を変えない。項目を追加・削除しない。

## 3. 分量のルール

**必要なことだけを書く。**

| 項目 | 目安 |
|---|---|
| 変更目的 | 1〜2文 |
| 変更内容 | 箇条書き。1項目1行 |
| 確認結果 | 実施した確認を箇条書き。5項目以内 |
| 影響範囲 | 箇条書き3項目以内 |
| Reviewerに確認してほしい点 | 3点以内 |
| 本文全体 | 60行以内 |

書かないこと。

- 実装の経緯、試行錯誤、調査ログ。必要ならコメントへ書く
- 差分を読めば分かることの逐一の説明
- 他の項目の繰り返し

## 4. 記載のルール

- 関連Issue は `Closes #<番号>` を使う。Issue が別の Repository にあるときは、`#<番号>` だけで書かない（この PR の Repository の同じ番号の Issue を指し、閉じうる）。元の Issue を片付ける最後の PR だけが `Closes MirumeAI/<Repository>#<番号>`、ほかは `Refs MirumeAI/<Repository>#<番号>`（正本は development-docs の `02_github_workflow/github_rules.md` の §2 の、Repository をまたぐ変更の項）
- 守りを足した・直した顧客 Repository の PR は、確認結果に、変異の確かめ（案件の表）の記録の行（`変異の確かめ（案件の表）: PASS` で始まる 1 行をそのまま）と、足した・直した表の行の番号を書く。表に行を足さないときは理由を書く（正本は同じ文書の「Pull Request の本文」の確認結果の行）
- 実施していない確認項目のチェックボックスを埋めない。未実施なら未実施と書く
- 自動テストが無い Repository では、その旨と実際に行った確認を書く
- 該当しない項目は「対象外」と1行で書く。長い説明を付けない
- Experiment は成功条件に対する結果を記載する
- 顧客差分を含む場合は対象Componentと、作る所・Core への知らせを記載する（まず顧客 Repository の中で作れるか。development-docs#1211）。案件のセッションは Core の PR を作らない（Core を変えるのはプラットフォームのセッションだけ。development-docs#1064）。Core の不具合は Core の Issue、足りない差し込みの口は development-docs の改善依頼（Architecture Review）で知らせ、関連に書く。`Both` の場合（プラットフォームのセッションが出す）は、案件のセッションが作った最初の Issue（Core の Issue か改善依頼）と、各 Core の PR / Release と、顧客側で採用する Version 組合せを書く（もう一方の Core にも Issue を作ったときは、それも書く）
- 案件のセッションは、共通機能を Core の PR にせず、顧客 Repository で作り、改善依頼にする（Core へ移すのはプラットフォームのセッションの汎用化の見直し）。2 件目の案件でも要りそうなら、development-docs の改善依頼の Issue（`[Feature] 改善依頼: <要約>`）を関連に書く（development-docs の `01_getting_started/development_standard.md` の 5 章）

## 5. 検査の記録

作成の前に、この Branch の head で Required Verification（正本の検査）を流し、PASS の記録の行を確認結果に書く。
先に、`.github` の clone で `git pull --ff-only`、この Repository の clone で `git fetch origin` をしておく（道具は自分で取り込まない。古いままだと、古い基準や古い正本で流れる）。

```bash
python3 <.github の clone>/scripts/ci/run_required_verification.py <この Repository の clone> --head "$(git rev-parse HEAD)"
```

- 流し方と記録の行の読み方は、`MirumeAI/.github` の README の「merge の前の検査」
- 終了コード 1（FAIL）・2（流せない）のときは、直してから流し直す（今ある長期 Branch〔LEGACY〕を base にした PR で流せない〔終了コード 2。ロック・待ちの上限（`--wait-limit`）・作業の場所（`--work` で渡した物と既定の物）・優先度・引数と環境変数の誤りで止まったときは除く〕ときだけは、development-docs の `02_github_workflow/pull_request_review.md` の「Merge の門」の LEGACY の決まりに従い、木にある試験を流して PASS した記録と、正本の機械チェックを変わったファイルだけで流して PASS した記録（`CI_ROOT=<作業ツリー> python3 <.github の clone>/scripts/ci/basic_checks.py --base origin/<長期 Branch>`）を書く。FAIL は LEGACY でも直してから流し直す）。ほかの検査が流れていて `--no-wait` か待ちの上限（`--wait-limit`）で止まったときと、ロックを取れずに止まったときと、`--work` の作業の場所が使えずに止まったとき（既にある場所が、この利用者の、空の、グループと others の権限が無い dir でない・確かめられない・作れない）と、既定の作業の場所の置き場が使えない・道が長すぎるときと、優先度を下げられないときと、引数と環境変数の誤り（`--nice`・`--wait-limit` の値・枠の数の環境変数など）の終了コード 2 は、LEGACY の決まりの「流せない」に当たらず、ほかの検査が終わってから（ロックを取れないとき・優先度・引数と環境変数の誤りは出た理由を直してから、既定の作業の場所で止まったときは出た理由を直すか `--work` に条件を満たす道を渡して、`--work` の作業の場所で止まったときは、既にある物を空にしたり権限を変えたりせず、置き場の条件〔上のフォルダの名前もほかの人が替えられない所。案件のフォルダの中は渡さない〕を満たす別の道を渡して）流し直す（置き場の条件と理由は `pull_request_review.md` の「検査と Merge」）。「基準を含む: いいえ」なら、main を取り込んでから流し直す。飛ばした試験が 0 でなければ、理由を確かめる
- ただし、変更と関わらない揺らぎ（時間に左右される試験・時間の上限で止まった段）で終了コード 1 になったときだけは、直さずに流し直してよい場合がある。流し直せるのは head ごとに 1 回まで（正本か道具が進んで流し直すときもその 1 回。落ちた原因の段に触れない head の変更〔main の取り込み・rebase・ほかの所の直しなど〕では数え直さず、前の head の落ちた記録を書き継ぐ）。3 つ（落ちた記録・変更と関わらない根拠・揺らいだ試験の Issue）を Pull Request に書いたときだけ、流し直した PASS を門に使う。流し直しも落ちたら門に使わず人に知らせ、人が決めるまで原因を直していない head で流さない（人の決定は門の人の判断と同じ形。決定の後に原因を直していない head で流してよいのは、決定が名指しした回数まで〔名指しが無ければ 1 回〕で、その記録を門に使えるのは、人がその決定で門に使ってよいと決めたときだけ。原因を直した head は新しい 1 回目）。決まりの正本は development-docs の `02_github_workflow/pull_request_review.md` の「検査と Merge」で、食い違うときは正本に従う
- head が変わったら流し直し、記録の行を書き直す。正本（`MirumeAI/.github` の `main`）だけが進んだときは、門の道具（`gate_record.py gate`）が、進みで変わったのが正本の検査が読まない物（`gate_record.CANON_NOT_READ`）だけかを照らし、通れば流し直さない。止まったら同じ head で流し直す（#455）

## 6. 作成

本文をユーザーに見せ、承認を得てから Draft で作成する（依頼が作成まで任せているときは、そのまま作成してよい）。

```bash
gh pr create --draft --repo MirumeAI/<repository> --base main --title "<要約>" --body-file <ファイル>
```

今ある長期 Branch（LEGACY）への直しの PR は `--base <長期 Branch>` にする。同じ直しを `main` へ戻す PR は、`main` から切った別の Branch で作る（長期 Branch を head にしない。merge のときに head の Branch が消える設定のため）。決まりは development-docs の `03_customer_development/customer_specific_development.md` の「禁止事項」。

**Reviewer A・B は既定で立てない。** 人が頼んだときだけ、PR の大きさに関わらず立てる（頼みかどうかがはっきりしないときは立てる側に倒す。どの Reviewer かを決めていなければ A と B の両方）。人が頼んだら、頼まれたこと（人の言葉のまま・日時・どの Reviewer か）を PR のコメントか本文に書く（要約・引き継ぎの後のセッションが、頼まれたことを知らずに門の記録の道具へ `reviews: "not_requested"` を渡さないため）。立てて結果が出た PR は、頼みを後から取り下げても立てた PR として扱い、`not_requested` を渡さない。正本は development-docs の `02_github_workflow/pull_request_review.md` の「独立したレビューと Merge の門」と「Reviewer を立てた Pull Request の扱い」。

**この command では merge しない。** merge は、development-docs の `02_github_workflow/pull_request_review.md` の「Merge の門」の条件をすべて満たしてから行う（head の固定・Required Verification の PASS・Reviewer A・B を立てたとき〔人が頼んだとき。頼まれずに立てたとき・頼みを後から取り下げたときも〕は、立てた Reviewer の BLOCKER・MAJOR・IN-PR REQUIRED FIXES が 0〔Reviewer は既定で立てず、大きい修正が入る PR で人が頼んだときだけ立てる〕・人の判断が要る変更に当たらない〔当たるときは、決まった形（人の言葉のまま・日時・名指しした PR と head）の人の判断があり、判断の後に head が変わっていない〕）。LEGACY を base にした PR は、道具が流せない（終了コード 2。ロック・待ちの上限（`--wait-limit`）・作業の場所（`--work` で渡した物と既定の物）・優先度・引数と環境変数の誤りで止まったときは除く）ときだけ Required Verification を木にある試験の PASS の記録と、変わったファイルだけの正本の機械チェックの PASS の記録で代え（5 の終了コードの行）、いつも人の判断の後に merge する。人の判断が要る変更と、follow-up が守り・構成・本番・壊す操作の判断を含むときは、人の判断を待つ（例外は利用者の既定の承認〔2026-12-25 の決定 64-1-a。門の記録の道具が固定して持つ言葉〕で、守りの網そのもの〔ガードと設定・門の記録の道具の人の判断の照らし・Merge の門の決まりの文〕を変える PR と案件の宣言の値を変えた PR のほかは、これを引いて merge し、区切りで知らせる〔据え付けた機体・本番・データを動かす・消す操作とタグは今どおり人。development-docs#1341〕。引ける PR と名指しの承認が要る PR の正本は、`pull_request_review.md` の「人の判断が要る変更」の「既定の承認」と「名指しの承認が要る PR」）。人の確認（Human Verification）が要る PR（顧客 Repository の混入の検査の宣言の値を変える PR など）は、人が自分で書いた人の確認の記録も待つ。

このリポジトリの変更なら `/docs-sync` の確認も併せて実施する。
