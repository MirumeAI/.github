---
description: 案件の実験を、Experiment の Issue・作業ツリー・出力の置き場・評価の記録・記録の Pull Request・片付けまで、開発の標準の 2 章の型で進める
argument-hint: <Experiment の Issue 番号> か <試したいことの説明>
allowed-tools: Bash(python3 ~/.claude/scripts/work-setup.py:*), Bash(bash ~/.claude/scripts/issue-form.sh:*), Bash(gh issue view:*), Bash(git status:*), Bash(git branch --show-current)
---

現在の状態:
- Branch: !`git branch --show-current`
- 変更: !`git status --short | head -20`

依頼「$ARGUMENTS」の実験を、次の順に進めてください。型の正本は development-docs の `01_getting_started/development_standard.md` の 2 章（実験と評価）で、進め方の一般形（成功条件を数で決める・データとモデルの版を固定する・Baseline と同じ条件で比べる）は `docs/development_platform/development_platform.md` の 4.4 です。食い違うときは正本に従い、この command を直す改善依頼を出します。

## 0. どこで流すか

- **顧客 Repository**（雛形から作った、根に `customer-profile.yaml` と `evaluation/` がある Repository）の clone か、その作業ツリーで流す。案件の Dataset・値・機体で試す実験は、Core ではなく、その案件の顧客 Repository に Issue と記録を置く（development-docs #958 の決定 3-a）。
- **Core の Repository** では、この手順を流さない。Core で行うのは、案件の値を持たない手法の比べだけで、その Core の開発基盤（層 2）の型で行う（標準の 2 章）。案件の値・Dataset・機体の話が入るなら、その案件の顧客 Repository で流す。
- そのほかの Repository（development-docs・`MirumeAI/.github` など）では流さない。

## 1. Experiment の Issue

- 番号があれば `gh issue view <番号> --json number,title,state,issueType,body` で読み、次を確かめる。満たさないときは始めずに人に聞く。
  - この顧客 Repository の Issue で、種別が Experiment（種別が無いときは題の接頭辞が `[Experiment]`。種別を付ける権限の無い人の Issue。`/issue` の「権限が無いと断られたら」）で、開いている
  - 成功条件が、結果を見る前に、判定できる数で書かれている
  - 評価データと評価条件が決まっている
  - 結果記録先が `evaluation/<YYYY-MM-DD>_<題>.md` の形（Form が前は空欄を許していたので、空の Issue がある。空なら、5 で作る記録のファイルの名前を示して、Issue に書き足してもらってから始める）
- 番号が無ければ、`/issue` の手順で、この顧客 Repository に Experiment の Issue を作る（`bash ~/.claude/scripts/issue-form.sh skeleton experiment`。Form の項目: 目的・仮説・Baseline・変更内容・評価データ・評価条件・評価指標・成功条件・担当領域・結果記録先）。結果記録先には 5 で作る記録のファイル（`evaluation/<YYYY-MM-DD>_<題>.md`）を書く。`check` が `OK` になるまで作らない。
- 顧客の名前と値・秘密・資格情報は、報告・引き継ぎ・Issue と PR・commit の文・CI の記録のどれにも書かない（development-docs の `CLAUDE.md` の「報告の形」）。

## 2. 作業ツリーと Branch

`/branch` の手順で、Issue の作業ツリーと `experiment/<Issue 番号>-<説明>` の Branch を作る（顧客 Repository の clone の checkout は動かさない）。

```bash
python3 ~/.claude/scripts/work-setup.py worktree <Issue番号> experiment <短い説明>
```

以後の作業は、出た作業ツリーで行う。道具が無いとき・止まったときの扱いは `/branch` と同じ（手で回らずに人に聞く）。

## 3. 出力の置き場

数値・図・途中の重み・ログ・データの manifest などの出力は、作業ルート（案件のフォルダの `<名前>_data/`）の `experiments/<Issue 番号>/` に置く。作業ツリーの中で流す:

```bash
python3 ~/.claude/scripts/work-setup.py experiment-dir <Issue番号>
```

- 無ければ本人だけが読み書きできる形で作り、あれば中に触らない。作業ルートを 1 つに決められないと止まるので、どれを使うかを人に聞き、`--work-root <作業ルート>` で名指しする（作業ルートを自分で作らない）。名指しで受けるのも、案件のフォルダの直下の `<名前>_data/` と管理者の試しの `<名前>_data_try/` だけで、Git の作業ツリーの中では止まる。
- 出力を、作業ツリー・`.cache/`・ホームの直下・一時のフォルダ・ほかの案件の置き場に置かない。
- 作業ルートのデータ（この置き場の中の出力も）は「Agent はデータを消さず、動かしません。動かす・消すのは、案件の責任者が名指しして承認した操作だけです」（development-docs の `CLAUDE.md` の「受け持ち」）。
- 置き場の道は手元の道（作業ルートの名前に案件が出る）なので、記録・Issue・Pull Request に書かない。

## 4. データとモデルの版を、始める前に固定する

- 使うデータ（学習・評価・較正など）を決め、Dataset の ID・ファイルの数と大きさ・manifest の sha256（`sha256:<64 桁>`）を取る。manifest そのものは 3 の置き場に置く。取れないときだけ `測っていない（<理由>）` と書く。
- Baseline のモデルと、試すモデルの元も版を固定する。
- データは読むだけにし、置き場のデータを動かさず、消さない。

## 5. 評価の記録の骨組み

作業ツリーの中で、Issue の結果記録先と同じ名前の記録の骨組みを作る（`evaluation/<YYYY-MM-DD>_<題>.md`。6 つの見出し: 目的・データの版・条件・結果・結論・次）。日付は結果記録先の日付を `--date` で渡す（渡さないと流した日になり、結果記録先とずれうる）。

```bash
python3 ~/.claude/scripts/work-setup.py record <Issue番号> <題> --date <YYYY-MM-DD>
```

- 題は短い日本語か英語で、空白・`/` を含めず、顧客の名前・案件の記号を書かない。
- 結果を見る前に、`## 目的` に Issue の目的と成功条件を写し、`## データの版` と `## 条件`（Baseline と変えたこと・固定したモデルの版・評価の条件）を書く。

## 6. Baseline と試しを、同じ条件で流す

- 先に Baseline を流し、同じデータ・同じ条件で試しを流す。
- Core は公開の面と差し込みの群だけを使い、内部を直に import しない。認証とライセンスの門番を外さず、迂回しない（development-docs の `CLAUDE.md` の「顧客別開発」）。
- 動いている組・その設定・採用や保存のように組で使う版を切り替える操作は、先に人に聞く。
- 試しの道具のコードは、作業ツリーの根の `experiments/<Issue 番号>/` に置く（コードと、その説明の `README.md` だけ。雛形の `experiments/README.md`）。出力は 3 の作業ルートの置き場に置き、コードには作業ルートの道を書かない。採らなかった試しのコードも、8 の記録の Pull Request で一緒に入れる（development-docs#1214 の 2026-12-22 の利用者の決定 1-a・2-a）。置き場の `.py` も、雛形の Core の内部を読まない試験（`tests/product/test_no_core_import.py`）が照らす。顧客 Repository にその置き場の README か試験の照らしがまだ無いときは、雛形の `experiments/README.md` と試験の照らしを、同じ Pull Request で写して足す。

## 7. 記録を書き終える

- `## 結果` に評価指標の数（`数/分母` の形）と成功条件との比べ、`## 結論` に `採用`・`不採用`・`続ける` のどれかで始めて理由、`## 次` に次にすることを書く。採らなかった結果も残す。
- 書かない物（標準の 2 章）: 機体は中立の機体の記号で書き、IP・製造番号・ほかの案件の値・秘密・資格情報を書かない。データは ID と sha256 で指し、データの置き場の実際の道・manifest そのもの・ファイルの一覧・画像とモデルを書かない。
- 確かめる（`OK` になるまで Pull Request を作らない）:

```bash
python3 ~/.claude/scripts/work-setup.py check evaluation/<記録のファイル>
```

- 共通の検査を使う Repository では、Required Verification も同じ照らし（`scripts/ci/evaluation_record_check.py`）を、Pull Request が足した・変えた `evaluation/` の下のファイルに流し、型から外れると落ちる（変えていない記録は照らさない。再利用 workflow の入力 `run-evaluation-record-check` で、既定で照らす。MirumeAI/.github#457）。
- この照らしが見つけるのは、型（名前・見出しの並び・中身・データの版・結論の値）と、書かない物の一部（IPv4・決まった頭の手元の絶対の道・作業ルートの道・manifest の行）だけ。製造番号・顧客の名前・ほかの案件の値・機体の名前・IPv6・ネットワークの置き場の道（`\\host\share`・`//host/share`・`smb://`・`file:///`）・決まった頭でない絶対の道は見つけられない。混入の検査（`customer_isolation_check.py`。混入の照合を有効にした Repository だけ）は、`evaluation/` の宣言に無い IP と `trig_` で始まる語・リンク・submodule を照らす（MirumeAI/.github#404）が、製造番号・顧客の名前・ほかの案件の値の多くは見つけられないので、記録の Pull Request は作成者（Reviewer B を立てたときは Reviewer B も）が見る。

## 8. 終わり

1. 採用した物は、まずこの顧客 Repository（製品のパッケージ・案件の値）に入れる。2 件目の案件でも要りそうな物は、development-docs に改善依頼の Issue（`[Feature] 改善依頼: <要約>`。顧客の名前と値を書かない）を書く（標準の 5 章）。
2. Issue に、結論・成功条件を満たしたか・記録のファイル（Repository の中の道）をコメントする（数は記録と同じものだけ）。
3. 記録の Pull Request を `/pr` の手順で作る（`Closes #<Issue 番号>`。記録と、採らなかった物も含めた試しの道具のコード〔`experiments/<Issue 番号>/`〕を入れる）。merge の門は、開発の手順と Pull Request・Review の文書のとおり。
4. merge したら Issue を閉じ、作業ツリー・手元の Branch・`.cache/` の検査の記録を片付ける（標準の 4 章・開発の手順の「7. 片付ける」。取りやめたときは remote の Branch も）。作業ルートの `experiments/<Issue 番号>/` は残す（消すのは人）。
5. 社内や顧客に見せるレポートが要るときは、標準の 3 章の「クイック診断レポート・PoC 評価レポート・実験レポート」の形で作る（実験レポートは、作業ルートの `reports/` の、作った段の下に置く）。
