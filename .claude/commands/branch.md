---
description: Issue ごとの作業ツリーと、Issue の種別に合う Branch を、clone の checkout を動かさずに作る
argument-hint: <Issue番号> [短い説明]
allowed-tools: Bash(python3 ~/.claude/scripts/work-setup.py:*), Bash(gh issue view:*), Bash(git status:*), Bash(git branch --show-current)
---

現在の状態:
- Branch: !`git branch --show-current`
- 変更: !`git status --short | head -20`

引数「$ARGUMENTS」から Issue 番号と短い説明を読み取り、その Issue の作業ツリーと Branch を作ってください。

作業ツリーは、今いる checkout の clone の隣に `<clone のフォルダの名前>-<Issue 番号>/` で作り、Branch は origin の最新の `main` から切ります（開発の標準の 1 章の「作業ツリー」と、開発の手順の §2。案件のフォルダで作るのは顧客 Repository の作業ツリー `<案件のフォルダ>/<Repository>-<Issue 番号>/` だけ。Core の作業ツリーは、プラットフォームのセッションが共通ルールの clone の隣の Core の clone から作る。案件のフォルダの Core の clone から流すと、道具が何も作らずに止まる。development-docs#1064）。**clone の checkout（Branch と作業中のファイル）と手元の `main` は動かしません。** そのため、開発サーバの常時起動の組が editable で読む顧客 Repository の checkout から流しても、組が読む `src/` は変わりません。読み込み元の clone（個人の設定が読む development-docs と `MirumeAI/.github` の clone）から流しても、その clone は main のまま残ります。

## 手順

1. Issue 番号が指定されていなければ、作らずに番号を尋ねる。
2. Issue を読む: `gh issue view <Issue番号> --json number,title,state,issueType`。この checkout の Repository の Issue であること、開いていることを確かめる。違うときは作らずに尋ねる。
3. Issue の種別から Branch の頭を決める。種別が無いときは、題の接頭辞（`[Feature]`・`[Bug]`・`[Experiment]`）で決める（種別を付ける権限の無い人が作った Issue は、種別が無く、題の接頭辞と種別のコメントを持つ。`/issue` の「権限が無いと断られたら」）。種別も接頭辞も無い・下の 3 つ以外のときは、作らずに尋ねる。
   - Feature → `feature` / Bug → `fix` / Experiment → `experiment`（Experiment は `/experiment` の手順で、出力の置き場と評価の記録も作る）
4. 短い説明を、英小文字・数字とハイフンで決める（例: `camera-reconnect`。50 字まで）。日本語・空白・顧客の名前・案件の記号を含めない。
5. 次を流す（今いる clone か、その作業ツリーの中で）。

```bash
python3 ~/.claude/scripts/work-setup.py worktree <Issue番号> <feature|fix|experiment> <短い説明>
```

6. 出た作業ツリーの道と Branch と片付けの時機を、利用者に示す。以後の作業はその作業ツリーで行う（命令は作業ツリーの絶対の道で流す）。作業ツリーの絶対の道（案件のフォルダと Repository の名前が入る）は手元の道なので、報告・引き継ぎ・Issue と Pull Request・commit の文に写さない。

例: `feature/42-camera-reconnect` / `fix/51-login-error` / `experiment/73-patchcore-backbone`

## 道具が無い・止まったとき

- `~/.claude/scripts/work-setup.py` が無いときは、自分で置かずに、人に `MirumeAI/.github` の clone の `.claude/scripts/install-org-commands.py` を流し直すよう頼む（command と道具を個人の設定に置く道具。人が自分で流す）。
- 道具が止まったら、理由を利用者に示し、`git switch`・`git checkout`・`git worktree add` などを手で流して回らない。置き場に物がある・同じ Issue の Branch が既にあるときは、その物を消さず、動かさずに、人に聞く（同じ Issue の作業ツリーが既にあるなら、それを使う）。
- 今いる checkout に commit していない変更があっても、道具はそれを作業ツリーへ持ち込まない（clone に残る）。その変更を動かす・消す・stash しない。扱いは利用者に聞く。

## 片付け

作った作業ツリーは、作ったセッションが片付けます（開発の標準の 4 章）。

- Pull Request を merge した時: 作業ツリー・手元の Branch・`.cache/` の検査の記録（remote の Branch は merge で消える）
- 取りやめた時（Pull Request を merge せずに閉じた・Issue を計画しないで閉じた）: 同じ物と remote の Branch。Pull Request の無い Branch は、残す物が無いことを人が確かめてから消す
- 外す前に、開発の手順（development-docs の `02_github_workflow/github_rules.md`）の「7. 片付ける」の確かめをすべて行う。作業ツリーを外す前の 4 つの確かめは `python3 ~/.claude/scripts/work-setup.py remove-check <作業ツリーの絶対の道>` が 1 つの命令で流す（読むだけで外さない。「外してよい」と出たときだけ、`--force` なしの `git worktree remove` を別の命令で流す。当たったら 7 章のとおり止まる）。Agent が消せないときは、別の命令で回さず、人に名指しで頼む

## 注意

- 1 Branch = 1 Issue。無関係な変更を混ぜない。混ざりそうなら Issue の分割を提案する。
- 顧客別の長期 Branch は作らない。Core Repository に顧客別 Branch を作らない。
- 作った作業ツリーを、組の venv に入れ直さない（組が読む物を替える操作は、development-docs の `04_environment/inspection_system_operation.md`〔案件とポートの対応表の後〕の決まりのとおり、先に人に聞く）。道具は、今いる checkout か元の clone が `.venvs/` の下なら、作らずに止まる。
