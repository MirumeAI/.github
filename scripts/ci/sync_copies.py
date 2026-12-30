#!/usr/bin/env python3
"""写しを持つ Repository へ、 正本（この Repository）の共通のファイルを合わせる
Pull Request を、 まとめて作る。

既定（`plan`）は**計画を表示するだけ**で、 clone と fetch のほかは何も変えない。

    python3 scripts/ci/sync_copies.py plan
    python3 scripts/ci/sync_copies.py apply --source <正本の Pull Request の番号>
    python3 scripts/ci/sync_copies.py cleanup --source <正本の Pull Request の番号>

なぜ 1 本にするのか。 正本のガード・検査の道具・共通の command を変えるたびに、
写しを持つ 6 つの Repository へ、 Issue・Branch・写しの置き換え・`CLAUDE.md` の
件数の行〔#406 でやめた〕・Required Verification・Draft の Pull Request を、 その都度書いた script で
作っていた（#93・#95・#97 の同期）。 顧客 Repository の名前を出さない扱い・途中で
止まったときの続き・本文の形を毎回作り直していて、 漏れが起きやすかった。

共通の command と Issue Form の道具は、 写しでなく、 各自の個人の設定に正本へのリンクで置くので
（`.claude/scripts/install-org-commands.py`。 #405）、 この道具では扱わない。 検査の道具と開発の機体の venv の道具も、
写さずに正本から流すので扱わない（各 Repository の写しは段 2 で消した。 #406）。 扱うのは、 照合の対象（ガードとその
回帰テスト・据え付けの道具・納品書類の作業場所と社内向けの技術仕様書の置き場の `.gitignore`）の写しだけ。

対象は Organization のアーカイブしていない Repository（正本を除く）。 GitHub が「空」（commit も
Branch も無い）と返し、 remote の ref も 1 つも無い Repository は、 写す物が無いので clone せず、
`plan`・`apply`・`cleanup` のどれでも飛ばしたと表示する（止まった数に数えない。 中身ができたら次の
同期で対象になる。 #347）。

`apply` が Repository ごとに行うこと（済んだものは飛ばす。 止まったら、 原因を
直して同じ命令で続きから）:

  1. clone（済んでいれば fetch）し、 写し（`copy_sync_check.SHARED`）を、 正本の main の固定の印の commit
     （`scripts/ci/CANONICAL_PIN`。 ほかの Repository の正本の検査の写しの照合が比べる物。 #605）と比べる。 差が無ければ何もしない（`CLAUDE.md` の回帰テストの件数の行は、 #406 で直さなくした。
     ガードの回帰テストが文書の件数と照らさなくなり、 件数は文書に書かない）
  2. Feature の Issue を作る（本文は正本の Issue Form の道具で確かめる）
  3. 作業ツリーに `feature/<Issue 番号>-sync-copies` を作り、 写しを正本の中身に
     置き換えて commit する（main が進んでいれば取り込む）。 書く前に、 その回の変更（写しの中身・消す物・設定の
     許可の行を外した中身）を全部組み立てて照らし、 止まる所を全部済ませてから書く。 書く途中か commit までに止まったら
     （書けない・commit の失敗・Ctrl-C）、 その回に道具が書いた物だけを作業ツリーと index から戻してから止まる（commit が
     できていれば戻さない）。 流し直しが、 道具の書きかけを人の変更と取り違えて止まらないように（#624）。 人が書いた変更が
     作業ツリーにあれば、 今までどおり書く前に止まる（下の「Agent は消さない・戻さない」）
  4. Required Verification（`run_required_verification.py`）を流す
  5. 作業 Branch を push し、 Draft の Pull Request を作る（head が変わったら、
     本文の記録の行を直す）

**merge はしない。** 門は Pull Request ごとに通す。 門の記録の道具（`gate_record.py gate --sync`）で照らし、 通れば
Reviewer A・B と人の判断を省く（development-docs#966 の利用者の決定 5。 development-docs#972）。 照らしが外れたら
（写しのほかの差・正本と違う中身・`.ci-copy-allow` の写し・出どころを辿れない写しなど）、 人の判断を省かずに今の門
（`gate --record`。 写しの部分も中身で「人の判断が要る変更」の表に当てはめ、 当たるときは人の判断を取る。 Reviewer A・B は
人が頼んだときだけ立てる。 development-docs#1066。 #532）で通す。

`cleanup` は、 merge された同期の Pull Request の作業ツリーとローカルの作業 Branch と、
その同期の検査の作業の場所（検査の作業の置き場〔`--work-dir`〕の下に道具が作った dir）を片付ける（merge されていない・
作業ツリーに commit していない変更がある・ローカルの Branch の先頭が merge された head と
違う・作業ツリーに Git で外した物（`.gitignore` の物）か、 変更を status に出さなくする印の付いたファイルがある・
確かめで git が標準エラーに何か出す・submodule がある・fsmonitor を使う・Branch の上に無い・根より下に `.git` という
名の物がある・作業ツリーだけの Git の記録（作業ツリーだけの ref・途中で止まった操作・作業ツリーの reflog にだけある
commit）がある・作業ツリーごとの git dir に読めない物か symlink がある、 のどれかなら触らない。 `git worktree remove` は `--force` が無くても、 これらの物を消すか辿れなくするため。
中を開かず、 表示も一覧もせずに人に知らせ、 扱いは人が決める〔Agent は消さない・戻さない。 #437・#440〕。 `apply` も、
続ける作業ツリーに同じ物があれば止まる（main の取り込みの前にも確かめる。 git merge は Git で外した物を上書きしうるため）。
リモートの Branch は GitHub が消すので触らない）。
Pull Request ができる前に止まった同期と、 merge されずに閉じた同期は、 検査の作業の置き場
だけを片付ける（作業ツリーと作業 Branch は、 続きや見直しに使うので触らない）。
同じ `--source` の `apply` と `cleanup` は、 同時に流せない（状態の置き場の錠。 流れている
検査の置き場を消さない）。 `cleanup` は、 検査の作業の置き場を消す前に、 その置き場を使う process（同期の道具の親だけが
止まって流れ続ける検査の道具〔引数にその置き場がある〕と、 その段〔今の dir がその置き場の下〕）が無いことを確かめ、
あるか確かめられなければ消さずに止まる（流し直すと続きから。 #432）。 `apply` を Ctrl-C で止めたときは、 子の検査の
道具が後始末（段の process の組を止め、 job の clone・venv を消す）を終えるまで待ってから止まる（強く止めない。 #432）。

守ること:

  ・顧客 Repository の名前を出力に出さない（「顧客 Repository 1」と呼ぶ）。
    git・gh・検査の出力はそのまま出さず、 状態の置き場の `runs/<…>/logs/` に、
    名前を伏せて書く。 検査の出力は、 終わってから伏せて書く（途中で止めても、 伏せる
    前の記録を残さない）。 名前を伏せる Repository の検査だけは、 門に渡せる形で PASS したとき、
    伏せていない記録も状態の置き場の `runs/<…>/logs/<別名>-rv-<head12>.gate.log` に本人だけが
    読める形（0600）で 1 つ残す（門の道具 `gate_record.py` の `--rv-log` に渡すため。 伏せた記録は
    記録の行の形が崩れて門が読めない。 新しい head の検査を始める前に前の物を消し、 cleanup で消す。
    今の head の物が無ければ、 検査を流し直して作る。 2026-12-09 の利用者の選択 4-a。 #383）。
    **状態の置き場と検査の作業の置き場の中身は、 どれもそのまま
    表示・一覧しない**（記録〔`logs/`〕には伏せきれない値が残りうる。 本文のファイル〔`bodies/`〕・
    `state.json`〔検査の記録の行〕・`aliases.json`・clone と作業ツリー・門のための記録
    〔`*.gate.log`〕・検査の道具の段ごとの記録〔検査の作業の置き場。 伏せていない〕には名前が残る）。
    状態の置き場は、 道具が作るときは本人だけが読める形（0700）にし、 既にある置き場が
    そうでなければ、 権限を変えずに止まる。 検査ごとの作業の場所も、 本人だけが読める形で作る
  ・作業 Branch（`feature/<数>-…`）にだけ push する。 main へは push しない。
    force push しない。 push の直前に push 先を確かめ直す。 正本の clone の
    origin も確かめる（違う中身を正本として写さない）
  ・Required Verification の記録の行が、 基準の main を含み、 道具が正本と同じで
    なければ、 Pull Request を作らない
  ・commit と本文の終わりの行（`--trailer`・`--pr-footer`。 Claude Code の印など）は
    状態に残し、 流し直しで付け忘れても消さない。 どちらも何度でも渡せ、 渡した順に並べる。
    本文の終わりの行に Claude Code の印が無ければ知らせる（人が流すときは無くてよいので止めない）
  ・正本の履歴に無い中身の写し（手で直したもの）は、 置き換えずに止まる
    （`--overwrite-unknown` で置き換え、 本文に書く）
  ・Issue と Pull Request の本文には、 写すファイルごとに、 前の写しの版から正本の main までに
    そのファイルを変えた正本の Pull Request を並べる（`--source` の Pull Request がそのファイルに
    触れていなくても、 Reviewer と門の記録が中身の出どころをたどれるように。 #315）
  ・`.ci-copy-allow` に書かれた写しは触らない
  ・`apply --wheelhouse <別名>=<道>`（何度でも）は、 その別名の検査にだけ、 検査の道具の `--wheelhouse`（Product Release の
    束の置き場。 約束の配布物の在る Core の版を選んだ Repository の製品の段 0 が要る）として素通しする。 道具の作業ツリーは
    案件のフォルダの外にあるので、 検査の道具の既定の置き場は使えない。 どの束を渡すかは人が決める（案件のフォルダの
    `wheelhouse/` を読むのは、 人の承認を受けた物だけ）。 別名は今回の対象の物だけ、 道は絶対の道の dir だけを受け、
    外れたら何かを作る前に止まる。 道は状態・本文・記録に残さず、 止まる文にも出さない（検査の出力に出たら伏せる。 #789）
  ・正本の main に入っていない Pull Request（`--source`）からは同期しない

状態の置き場は `~/.cache/mirumeai/sync-copies/`（`--state-dir` で変える）。
clone は Repository の別名の道（`clones/c1` など）に置く。

検査の作業の置き場は、 状態の置き場と別の短い道 `~/.cache/mirumeai/sw/`（`--work-dir` で変える。
同じ `--source` は、 片付けるまで同じ道で流す。 違えば消さずに止まる）。 検査ごとに、 その下に
4 字の名前の dir を作って、 検査の道具の `--work` に渡す。 検査の道具は、 その下の
`job-NN/temp` を試験の一時の場所にし、 PDM の試験は、 その下の `tmpXXXXXXXX/…` に Unix ソケットを
作る。 ソケットの道が上限（107 バイト）を超えると試験が落ちる（#226。 状態の置き場の下に作っていた
ときは、 44 バイトの状態の置き場でも落ちた）。 PDM の試験と同じ形のソケットの道が上限を超える
長さの置き場なら、 `apply` は clone・Issue・検査の前に止まる（`plan` は注意を出す）。 置き場の道は
39 バイトまで（既定の道なら、 ホームの道が 20 バイトまで）。 リンクをたどった道でも測る。
置き場の根そのものがリンクなら、 apply と cleanup は止まる（plan は注意を出す。 cleanup は根のリンクをたどらない
ので、 リンクの先に作った作業の場所を片付けられないため）。 短い置き場は、 本人だけが使う dir にする。
#226 より前の版が状態の置き場の `w/` の下に作った作業の場所も、 `cleanup` が片付ける。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
Repository の名前は実行時に Organization の一覧から読む。
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数（`git rev-parse --local-env-vars` の名前）を外す
# （MirumeAI/.github#292）。 hook や `git rebase -x` から流すと、 名指しした Repository でなく、 受け継いだ
# GIT_DIR の指すほかの Repository を読み書きする。 名前は全部外す（git も local の転送でほかの Repository の処理を
# 起こすときに全部外す）。 環境で渡した設定（`git -c`・GIT_CONFIG_COUNT）も外す（git は submodule には運ぶが、 道具は
# 運ばない。 設定は設定のファイルで渡す）。 認証と名前の変数（GIT_SSH_COMMAND・GIT_ASKPASS・GIT_CONFIG_GLOBAL など）は残す
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import copy_sync_check                                     # noqa: E402

ORG = "MirumeAI"
CANONICAL = ".github"
REMOTE_BASE = f"https://github.com/{ORG}"
SHARED = copy_sync_check.SHARED
#: 組の写し（前の物を持つ Repository に、 後ろの物が無ければ正本から足す。 #604）と、 やめた写し（持つ Repository で消す）
PAIRS = copy_sync_check.PAIRS
RETIRED = copy_sync_check.RETIRED
ALLOW_FILE = copy_sync_check.ALLOW_FILE
#: ガードの回帰テストの写し（写しの種類の「ガードの回帰テスト」。 前は件数の行を直すかを決めた。 #406 の後は試験が読む）
GUARD_TEST = "scripts/ci/test_guard_main.sh"
#: やめた写しを確認なしに流す許可の行。 やめた写しを消す同期で、 `.claude/settings.json` の許可の一覧から外す（写さない道に
#: 後から物を置くと、 何も照らさずに確認なしで流れる。 前に写しをやめた検査の道具も、 写しと許可の行を段 2 の Pull Request で
#: 消した。 #530。 #604）。 写しを `.ci-copy-allow` に書いた Repository では外さない
SETTINGS = ".claude/settings.json"
RETIRED_RULES = {GUARD_TEST: ("Bash(bash scripts/ci/test_guard_main.sh:*)",)}
DEFAULT_STATE = Path.home() / ".cache" / "mirumeai" / "sync-copies"
#: 検査の作業の置き場の既定。 状態の置き場と別の、 短い道（その下で試験が作る Unix ソケットの道を短くする。 #226）
DEFAULT_WORK = Path.home() / ".cache" / "mirumeai" / "sw"
DEFAULT_SUBJECT = "共通のファイルの写しを正本に合わせる"
RETRY_SLEEP = 8
#: process の一覧の置き場（試験で差し替える）と、 検査の道具の名前（片付けの前に、 作業の場所を使う process を見る。 #432）
PROC = "/proc"
RV_TOOL = "run_required_verification.py"

#: 名前を出してよい Repository（顧客の名前ではない）と、 その別名。
#: **ここに無い Repository は名前を伏せる**（`customer-` で始まるものは顧客 Repository）。 両 Core の別名（pdm・ia）は
#: 改名の前からの物で、 状態の置き場の clone の道なので変えない。 改名の前の名前（`PDM`・`Image-Acquisition-PDM`）と
#: その URL を同じ Repository として受ける形は段 6 で外した（#281。 development-docs#687。 clone の origin が前の URL の
#: ままなら `check_origin` が止める）
#: マシンビジョンの 2 つの Core（顧客の名前ではない）は 2026-12-09 に足した（利用者の選択 4-a。 #383）。 その前に
#: 伏せる名前として付けた別名（`aliases.json` の `o<数>`）があれば、 clone の道なのでそれを使い続ける
#: 開発サーバの入口の Repository（dev-portal。 顧客の名前ではない）は 2026-12-11 に足した（#422。 development-docs#1003）
#: 開発サーバのコンテナの雛形の Repository（docker-setup。 顧客の名前ではない）は 2026-12-29 に足した（#757。
#: development-docs#1495。 利用者の決定 DS-1-a）
KNOWN = {"development-docs": "dd", ".github-private": "private",
         "GDM-inspection": "pdm", "GDM-inspection-engine": "ia",
         "GDM-machine-vision": "mv", "GDM-machine-vision-engine": "mve",
         "dev-portal": "dp", "docker-setup": "ds"}

#: Pull Request の雛形の見出し。 **雛形が変わったら止まる**（本文の形を雛形に合わせ直す）。
PR_HEADINGS = ("関連Issue", "変更目的", "変更内容", "確認結果", "影響範囲",
               "顧客差分・Coreへの影響（該当する場合）", "Reviewerに確認してほしい点")

WORK_BRANCH = re.compile(r"^feature/[0-9]+-[a-z0-9][a-z0-9-]*$")

#: 写しの種類（Pull Request の本文の「影響範囲」に書く）。 上から順に、 道の先頭で決める。 共通の command・Issue Form の
#: 道具（個人の設定にリンクで置く。 #405）と、 開発の機体の venv の道具と検査の道具（正本から流す。 #406。 版の記録の検査の
#: 写しも、 各案件で消した後に照合の対象から外した）は写しでない
KINDS = (
    ("ガード", ".claude/hooks/"),
    ("Claude Code の設定", SETTINGS),
    ("ガードの回帰テスト", "scripts/ci/test_guard_main.sh"),
    ("据え付けの道具", "deploy/bundle/"),
    ("納品書類の作業場所", "docs/マニュアル_仕様書/"),
    ("社内向けの技術仕様書の置き場", "docs/技術仕様書/"),
)
RECORD = "GitHub Actions unavailable — canonical verification PASS"
#: Squash and merge の commit の題の終わりの Pull Request の番号
PR_SUFFIX = re.compile(r"\(#([0-9]+)\)\s*$")


class Stop(Exception):
    """その Repository の作業を止める。 理由は名前を伏せて出す。"""


class Fatal(Exception):
    """全体を止める（正本・雛形・引数の問題）。"""


# ---------------------------------------------------------------- 出力と実行
class Masker:
    """伏せる名前を、 別名に置き換える。 出力はすべてここを通す。"""

    def __init__(self) -> None:
        self.pairs: list = []

    def add(self, name: str, label: str) -> None:
        self.pairs.append((name, label))
        self.pairs.sort(key=lambda p: -len(p[0]))

    def __call__(self, text: str) -> str:
        for name, label in self.pairs:
            for form in (f"{ORG}/{name}", name, name.lower()):
                text = text.replace(form, label)
        return text


@dataclass
class Result:
    rc: int
    out: "str | bytes"
    err: str


#: 記録のファイルを示すときに添える注意（名前は伏せて書くが、 伏せきれない値が残りうる。
#: 記録のほかの状態の置き場の中身にも名前が残る）
LOG_NOTE = ("名前は伏せて書いたが、 値が残りうるので、 そのまま表示しない。 状態の置き場と検査の作業の置き場の中身は、"
            " どれもそのまま表示・一覧しない")


class Runner:
    """外の命令を流し、 出力を記録のファイルにだけ書く（画面には出さない）。

    記録にも、 分かっている名前は伏せて書く（`mask`）。 中身を読む命令（`git show`・
    Organization の一覧・Issue の題の一覧）は、 出力を記録に書かない（`quiet`）。 作業ツリーの中の名前が
    標準エラーに出うる命令（外す前の確かめ）は、 標準エラーも書かない（`quiet_err`）。"""

    def __init__(self, log: Path, sleep, mask=None) -> None:
        self.log = log
        self.sleep = sleep
        self.mask = mask or (lambda s: s)

    def __call__(self, args, *, cwd=None, check=True, retries=1, binary=False, quiet=False,
                 quiet_err=False, env=None, what="", stdin: "bytes | None" = None) -> Result:
        args = [str(a) for a in args]
        rc, out, err = 1, b"", b""
        for attempt in range(retries):
            try:
                r = subprocess.run(args, cwd=cwd, capture_output=True, env=env, input=stdin)
                rc, out, err = r.returncode, r.stdout, r.stderr
            except OSError as e:
                rc, out, err = 127, b"", str(e).encode()
            self._write(args, rc, b"" if (binary or quiet) else out, b"" if quiet_err else err)
            if rc == 0:
                break
            if attempt + 1 < retries:
                self.sleep(RETRY_SLEEP)
        if check and rc != 0:
            raise Stop(f"{what or args[0]} が失敗しました（終了コード {rc}。記録: {self.log}。{LOG_NOTE}）")
        return Result(rc, out if binary else out.decode("utf-8", "replace"),
                      err.decode("utf-8", "replace"))

    def _write(self, args, rc, out: bytes, err: bytes) -> None:
        self.log.parent.mkdir(parents=True, exist_ok=True)
        text = "$ " + " ".join(args) + f"  → {rc}\n" + (out[-20000:] + err[-20000:]).decode("utf-8", "replace")
        with self.log.open("a", encoding="utf-8") as f:
            f.write(self.mask(text) + "\n")


# ---------------------------------------------------------------- 正本
def _canonical_pin_module():
    """固定の印の部品（`canonical_pin.py`。 この道具と同じ置き場。 #605）。"""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import canonical_pin
    return canonical_pin


class Canonical:
    """写しの正本。 `commit` は、 正本の main（`main`）の固定の印の commit（#605。 development-docs#1253 の決定 21-1-a）。
    ほかの Repository の正本の検査は固定の印の commit の道具で流れ、 写しの照合もその commit の写しと比べるので、 写しを
    その commit の中身に合わせる（正本の main の先の中身に合わせると、 写しの照合が落ちる）。 写しの中身を入れた正本の
    Pull Request が固定に入るまでは、 印を上げてから同期する。"""

    def __init__(self, root: Path, run: Runner, remote_base: "str | None" = None) -> None:
        self.root, self.run = root, run
        if remote_base is not None:
            # 違う中身を正本として写さないよう、 正本の clone の origin を確かめる
            want = {f"{remote_base}/{CANONICAL}.git", f"{remote_base}/{CANONICAL}"}
            for kind in ([], ["--push"]):
                got = run(["git", "-C", root, "remote", "get-url", *kind, "origin"], check=False).out.strip()
                if got not in want:
                    raise Fatal(f"正本の clone（{root}）の origin が {ORG}/{CANONICAL} ではありません")
        run(["git", "-C", root, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"],
            retries=3, what="正本の fetch")
        self.main = run(["git", "-C", root, "rev-parse", "origin/main"]).out.strip()
        cp = _canonical_pin_module()
        pin = run(["git", "-C", root, "cat-file", "blob", f"{self.main}:{cp.PIN_REL}"], check=False, binary=True)
        try:
            self.commit = cp.parse(pin.out if pin.rc == 0 else None)
        except cp.PinError as e:
            raise Fatal(f"正本の main の固定の印（{cp.PIN_REL}）を読めません（{e}）") from None
        if run(["git", "-C", root, "merge-base", "--is-ancestor", self.commit, self.main], check=False).rc != 0:
            raise Fatal(f"正本の固定の印の commit {self.commit[:12]} が、 正本の main の祖先ではありません")

    def blob(self, rel: str) -> "bytes | None":
        r = self.run(["git", "-C", self.root, "show", f"{self.commit}:{rel}"], check=False, binary=True)
        return r.out if r.rc == 0 else None

    def known(self, oid: str) -> bool:
        """正本の main の履歴に、 この中身が一度でもあったか（前の版の写しか）。"""
        r = self.run(["git", "-C", self.root, "log", "-1", "--format=%H", f"--find-object={oid}",
                      self.commit], check=False)
        return r.rc == 0 and bool(r.out.strip())

    def contains(self, oid: str) -> bool:
        return self.run(["git", "-C", self.root, "merge-base", "--is-ancestor", oid, self.commit],
                        check=False).rc == 0

    def origins(self, rel: str, oid: str) -> "list | None":
        """写しの中身（blob の oid）の版の後に、 正本の main でそのファイルを変えた commit を古い順に並べる
        （(正本の Pull Request の番号か None, commit)。 #315）。 main の first-parent の履歴を新しい方からたどり、
        そのファイルの中身が oid と同じ commit で止まる。 main は Squash and merge なので、 commit の題の終わりの
        `(#番号)` が Pull Request の番号。 履歴にその版が無ければ None。"""
        log = self.run(["git", "-C", self.root, "log", "--first-parent", "--format=%H%x00%s", self.commit,
                        "--", rel]).out
        found = []
        for ln in log.splitlines():
            commit, _, subject = ln.partition("\0")
            cur = self.run(["git", "-C", self.root, "rev-parse", "--verify", "-q", f"{commit}:{rel}"],
                           check=False).out.strip()
            if cur == oid:
                return list(reversed(found))
            m = PR_SUFFIX.search(subject)
            found.append((int(m.group(1)) if m else None, commit))
        return None


def check_templates(canon: Canonical) -> None:
    raw = canon.blob(".github/PULL_REQUEST_TEMPLATE.md")
    heads = tuple(re.findall(r"^## (.+?)\s*$", (raw or b"").decode("utf-8", "replace"), re.M))
    if heads != PR_HEADINGS:
        raise Fatal("Pull Request の雛形の見出しが、 この道具の本文と違います。"
                    " 道具の本文（pr_body）を雛形に合わせてください")


def check_source(gh, canon: Canonical, source: int) -> None:
    r = gh(["pr", "view", source, "-R", f"{ORG}/{CANONICAL}", "--json", "state,mergeCommit"],
           retries=3, what="正本の Pull Request の確かめ")
    info = json.loads(r.out or "{}")
    oid = (info.get("mergeCommit") or {}).get("oid", "")
    if info.get("state") != "MERGED" or not oid or not canon.contains(oid):
        raise Fatal(f"{ORG}/{CANONICAL}#{source} が正本の main の固定の印の commit（{canon.commit[:12]}）に入っていません"
                    "（入っていなければ、 固定の印を上げる Pull Request の merge の後に同期する。 #605）")


# ---------------------------------------------------------------- 対象の Repository
@dataclass
class Target:
    name: str
    alias: str
    label: str
    clone: Path
    #: GitHub が「空」（commit も Branch も無い）と返した Repository。 写す物が無いので飛ばす（#347）
    empty: bool = False


def discover(gh, state_dir: Path, mask: Masker) -> list:
    r = gh(["repo", "list", ORG, "--limit", "500", "--json", "name,isArchived,isEmpty"], retries=3, quiet=True,
           what="Repository の一覧")
    repos = [x for x in json.loads(r.out or "[]") if not x.get("isArchived") and x["name"] != CANONICAL]
    names = sorted(x["name"] for x in repos)
    # 「空」は GitHub がはっきり真と返したときだけ。 返さない・偽なら、 今までどおり読む（読めなければ止まる）
    empty = {x["name"] for x in repos if x.get("isEmpty") is True}
    # 別名は一度付けたら変えない（clone の道が別名なので、 並びが変わっても取り違えない）
    amap_file = state_dir / "aliases.json"
    amap = json.loads(amap_file.read_text(encoding="utf-8")) if amap_file.is_file() else {}
    out = []
    for name in names:
        if name in KNOWN:
            alias, label = amap.get(name, KNOWN[name]), name
        else:
            kind = "c" if name.startswith("customer-") else "o"
            if name not in amap:
                used = {int(a[1:]) for a in amap.values() if a.startswith(kind)}
                amap[name] = f"{kind}{max(used, default=0) + 1}"
            alias = amap[name]
            label = (f"顧客 Repository {alias[1:]}" if kind == "c"
                     else f"そのほかの Repository {alias[1:]}")
            mask.add(name, label)
        out.append(Target(name, alias, label, state_dir / "clones" / alias, name in empty))
    amap_file.write_text(json.dumps(amap, ensure_ascii=False, indent=1), encoding="utf-8")
    order = list(KNOWN.values())
    return sorted(out, key=lambda t: (order.index(t.alias) if t.alias in order else len(order),
                                      t.alias[0], int(t.alias[1:]) if t.alias[1:].isdigit() else 0))


def check_origin(run: Runner, repo: Path, url: str) -> None:
    """fetch と push の先が、 その Repository であること（insteadOf を展開した後の値で見る。 改名の前の名前の URL は
    受けない。 #281）。"""
    for kind in ([], ["--push"]):
        got = run(["git", "-C", repo, "remote", "get-url", *kind, "origin"], check=False).out.strip()
        if got != url:
            raise Stop(f"clone の origin が違います（{repo}）。 消してから流し直してください")


def still_empty(t: Target, run: Runner, remote_base: str) -> bool:
    """GitHub が「空」と返した Repository に、 本当に ref が 1 つも無いか。 GitHub の値が遅れて、 中身が
    あるのに「空」と返したときに飛ばさないよう、 remote の ref も見る（ref があれば今までどおり扱う。 #347）。"""
    if not t.empty:
        return False
    # 出力（ref の一覧。 Branch の名前を含む）は記録に書かない。 空かどうかだけが要る
    r = run(["git", "ls-remote", f"{remote_base}/{t.name}.git"], retries=3, quiet=True, what="ref の一覧")
    return not r.out.strip()


def ensure_clone(t: Target, run: Runner, remote_base: str) -> None:
    url = f"{remote_base}/{t.name}.git"
    if not (t.clone / ".git").exists():
        t.clone.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", url, t.clone], retries=3, what="clone")
    check_origin(run, t.clone, url)
    run(["git", "-C", t.clone, "fetch", "-q", "--prune", "origin"], retries=3, what="fetch")


def blob(run: Runner, repo: Path, ref: str, rel: str) -> "bytes | None":
    r = run(["git", "-C", repo, "show", f"{ref}:{rel}"], check=False, binary=True)
    return r.out if r.rc == 0 else None


def allowed(raw: "bytes | None") -> set:
    """`.ci-copy-allow`（`copy_sync_check` と同じ読み方。 `#` 以降は理由）。"""
    out = set()
    for ln in (raw or b"").decode("utf-8", "replace").splitlines():
        p = ln.split("#")[0].strip()
        if p:
            out.add(p)
    return out


@dataclass
class Analysis:
    main: str
    files: list = field(default_factory=list)       # (道, 状態)。 same・old・unknown・allow・add・remove
    origins: dict = field(default_factory=dict)     # 道 → 写しの中身を変えた正本の commit（Canonical.origins）
    rules: list = field(default_factory=list)       # 設定から外す、 やめた写しを確認なしに流す許可の行（#604）

    def changes(self) -> list:
        """変える写し（設定の許可の行は含まない。 写しでないので、 正本の中身を書かない）。"""
        return [rel for rel, st in self.files if st in ("old", "unknown", "add", "remove")]

    def of(self, *states: str) -> list:
        return [rel for rel, st in self.files if st in states]

    def touched(self) -> list:
        """変える道（写しと、 許可の行を外す設定）。"""
        return self.changes() + ([SETTINGS] if self.rules else [])

    def needed(self) -> bool:
        return bool(self.touched())


def analyze(t: Target, canon: Canonical, run: Runner) -> Analysis:
    main = run(["git", "-C", t.clone, "rev-parse", "origin/main"]).out.strip()
    a = Analysis(main)
    allow = allowed(blob(run, t.clone, main, ALLOW_FILE))
    for rel in RETIRED:                                    # やめた写し（持つ Repository で消す。 #604）
        if blob(run, t.clone, main, rel) is not None:
            a.files.append((rel, "allow" if rel in allow else "remove"))
    for rel in SHARED:
        cur = blob(run, t.clone, main, rel)
        if cur is None:
            # 組の写しの後ろの物は、 前の物を持つ Repository に正本から足す（ガードの入口は主の script が無いと全部の命令を
            # 拒否する。 #604）。 ほかの持っていない写しは足さない
            if rel not in allow and any(rel == b and blob(run, t.clone, main, f) is not None for f, b in PAIRS):
                if canon.blob(rel) is None:
                    raise Stop(f"正本に無い組の写しがあります: {rel}")
                a.files.append((rel, "add"))
            continue                                       # 持っていない写し
        if rel in allow:
            a.files.append((rel, "allow"))
            continue
        # symlink などの写しは書き換えない（書くとリンクの先、 つまり作業ツリーの外へ書く）
        mode = run(["git", "-C", t.clone, "ls-tree", main, "--", rel]).out.split()[:1]
        if mode not in (["100644"], ["100755"]):
            raise Stop(f"写しが普通のファイルではありません（{rel}）")
        want = canon.blob(rel)
        if want is None:
            raise Stop(f"正本に無い写しがあります: {rel}")
        if cur == want:
            a.files.append((rel, "same"))
            continue
        oid = run(["git", "-C", t.clone, "rev-parse", f"{main}:{rel}"]).out.strip()
        known = canon.known(oid)
        a.files.append((rel, "old" if known else "unknown"))
        a.origins[rel] = canon.origins(rel, oid) if known else None
    # やめた写しを確認なしに流す許可の行（写しを手で消した後に残った行も外す。 写しを .ci-copy-allow に書いた物は残す）
    rules = [r for rel in RETIRED if rel not in allow for r in RETIRED_RULES.get(rel, ())]
    raw = blob(run, t.clone, main, SETTINGS) if rules else None
    if raw is not None:
        mode = run(["git", "-C", t.clone, "ls-tree", main, "--", SETTINGS]).out.split()[:1]
        found = settings_rules(raw, rules)
        if found and mode != ["100644"]:
            raise Stop(f"設定が普通のファイルではありません（{SETTINGS}）")
        a.rules = found
    return a


def settings_rules(raw: bytes, rules) -> list:
    """設定の許可の一覧にある行。"""
    try:
        d = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Stop(f"設定（{SETTINGS}）を JSON として読めません") from None
    allow = d.get("permissions", {}).get("allow", []) if isinstance(d, dict) and isinstance(d.get("permissions"), dict) \
        else []
    return [r for r in rules if isinstance(allow, list) and r in allow]


def drop_rules(raw: bytes, rules: list) -> bytes:
    """設定から許可の行を 1 行ずつ外す（ほかの行と書き方は変えない）。 1 行の形（`"<行>",` だけの行が 1 つ）か、 一覧の
    最後の要素の形（`"<行>"` だけの行が 1 つで、 すぐ前の行の末尾が `,`。 その行を消し、 すぐ前の行の末尾の `,` だけを
    消す。 #617）で外せないとき・外した後が許可の一覧から行を除いただけの中身にならないときは止める（手で外す）。"""
    text = raw.decode("utf-8")
    before = json.loads(text)
    for rule in rules:
        lines = text.splitlines(keepends=True)
        word = r"[ \t]*" + re.escape(json.dumps(rule))
        one = [k for k, ln in enumerate(lines) if re.fullmatch(word + r",[ \t]*\r?\n", ln)]
        last = [k for k, ln in enumerate(lines) if re.fullmatch(word + r"[ \t]*\r?\n", ln)]
        if len(one) == 1 and not last:
            del lines[one[0]]
        elif len(last) == 1 and not one and last[0] > 0 and re.search(r",[ \t]*\r?\n\Z", lines[last[0] - 1]):
            k = last[0]
            lines[k - 1] = re.sub(r",([ \t]*\r?\n)\Z", r"\1", lines[k - 1])
            del lines[k]
        else:
            raise Stop(f"設定（{SETTINGS}）の許可の行（{rule}）を、 1 行の形で外せません。 この道具の外で、 手で外してください")
        text = "".join(lines)
    try:
        after = json.loads(text)
    except ValueError:
        after = None
    want = json.loads(json.dumps(before))
    want["permissions"]["allow"] = [r for r in want["permissions"]["allow"] if r not in rules]
    if after != want:
        raise Stop(f"設定（{SETTINGS}）の許可の行を外すと、 ほかの所も変わります。 この道具の外で、 手で外してください")
    return text.encode("utf-8")


def describe(a: Analysis) -> str:
    n = {s: [r for r, st in a.files if st == s] for s in ("same", "old", "unknown", "allow", "add", "remove")}
    parts = [f"同じ {len(n['same'])}"]
    if n["old"]:
        parts.append(f"前の正本 {len(n['old'])}（{'・'.join(n['old'])}）")
    if n["unknown"]:
        parts.append(f"正本の履歴に無い中身 {len(n['unknown'])}（{'・'.join(n['unknown'])}）")
    if n["add"]:
        parts.append(f"組で足す {len(n['add'])}（{'・'.join(n['add'])}）")
    if n["remove"]:
        parts.append(f"やめた写しを消す {len(n['remove'])}（{'・'.join(n['remove'])}）")
    if a.rules:
        parts.append(f"設定の許可の行を外す {len(a.rules)}")
    if n["allow"]:
        parts.append(f"対象外 {len(n['allow'])}")
    head = "同期が要る" if a.needed() else "同期は要らない"
    return f"{head} — " + "・".join(parts) if a.files else "写しを持っていない"


# ---------------------------------------------------------------- 本文
def issue_title(subject: str, source: int) -> str:
    return f"[Feature] {subject}（{ORG}/{CANONICAL}#{source}）"


def _list(paths) -> str:
    return ", ".join(f"`{p}`" for p in paths)


def _origin(item) -> str:
    number, commit = item
    return f"`{ORG}/{CANONICAL}#{number}`" if number else f"正本の commit `{commit[:12]}`"


def origin_lines(a: Analysis) -> list:
    """写すファイルごとに、 写しの中身を変えた正本の Pull Request を並べる（#315）。 `--source` の Pull Request が
    そのファイルに触れていないときも、 Reviewer と門の記録が中身の出どころの門の記録をたどれるように。"""
    lines = []
    state = dict(a.files)
    for rel in a.of("old", "unknown"):
        items = a.origins.get(rel)
        if items:
            lines.append(f"  - `{rel}`: {'・'.join(_origin(i) for i in items)}")
        elif state.get(rel) == "unknown":
            lines.append(f"  - `{rel}`: 前の写しの中身が正本の main の履歴に無い（出どころを求められない）")
        else:
            # 正本の履歴にある中身だが、 この道の main の first-parent の履歴の版ではない（ほかの道の中身か、 main に
            # 入っていない commit の中身。 #320。 #319 の Reviewer A の MINOR 2）
            lines.append(f"  - `{rel}`: 前の写しの中身は正本の履歴にあるが、 この道の正本の main の版ではない"
                         "（出どころを求められない）")
    return (["- 写しの中身を変えた正本の Pull Request（前の写しの版から正本の main まで。古い順）:", *lines]
            if lines else [])


def origin_numbers(a: Analysis) -> list:
    """写しの中身を変えた正本の Pull Request の番号（重ねず、 小さい順）。"""
    return sorted({number for rel in a.changes() for number, _ in a.origins.get(rel) or () if number})


def origin_bare_commits(a: Analysis) -> list:
    """写しの中身を変えた正本の commit のうち、 題に Pull Request の番号が無いもの（重ねず、 出てきた順）。"""
    return list(dict.fromkeys(commit for rel in a.changes() for number, commit in a.origins.get(rel) or ()
                              if not number))


def change_lines(a: Analysis, done: bool) -> list:
    """変えた写しの行（置き換える・組で足す・やめた写しを消す）。 done: 済んだ形の文（Pull Request の本文）"""
    out = []
    if a.of("old", "unknown"):
        out.append(f"- 写し（{_list(a.of('old', 'unknown'))}）を正本の中身に置き換え{'た（バイトで同じ）' if done else 'る'}")
    if a.of("add"):
        out.append(f"- 組の写し（{_list(a.of('add'))}）を正本から足{'した' if done else 'す'}（ガードの入口と主の script の組。"
                   f"`{ORG}/{CANONICAL}#604`）")
    if a.of("remove"):
        out.append(f"- やめた写し（{_list(a.of('remove'))}）を消{'した' if done else 'す'}（正本の検査だけが使う。"
                   f"MirumeAI/development-docs#1253 の決定 25-a。`{ORG}/{CANONICAL}#604`）")
    if a.rules:
        out.append(f"- やめた写しを確認なしに流す許可の行（{_list(a.rules)}）を `{SETTINGS}` から外{'した' if done else 'す'}"
                   f"（写さない道に後から物を置くと、確認なしに流れる。`{ORG}/{CANONICAL}#530` と同じ扱い。"
                   f"`{ORG}/{CANONICAL}#604`）")
    return out


def issue_body(a: Analysis, canon: Canonical, source: int) -> str:
    ref = f"`{ORG}/{CANONICAL}` の main の固定の印の commit {canon.commit[:12]}。`{ORG}/{CANONICAL}#{source}`"
    change = change_lines(a, False)
    change += origin_lines(a)
    return "\n".join([
        "### 目的", "", f"共通のファイルの写しを、正本（{ref}）に合わせる。", "",
        "### 背景・課題", "",
        "- 正本が変わり、この Repository の写しが正本とずれている。ずれたままだと、共通の検査（写しの照合）が止める", "",
        "### 変更内容", "", *change, "",
        "### 完了条件", "", "- 写しが正本とバイトで同じになり、Required Verification が PASS する", "",
        "### 担当領域", "", "Infrastructure", "",
        # 任意の欄（Issue Form の見出しは全部が順に要る。案件の要望の Issue でないので空。development-docs#1211）
        "### 顧客 Repository で作れない理由", "", "_No response_", "",
        "### 補足", "", f"`{ORG}/{CANONICAL}` の `scripts/ci/sync_copies.py` で作った。", "",
    ])


def scope(a: Analysis) -> str:
    """変えた写しの種類から、 影響範囲の文を作る。"""
    kinds = []
    for rel in a.touched():
        kind = next((k for k, prefix in KINDS if rel.startswith(prefix)), "共通のファイル")
        if kind not in kinds:
            kinds.append(kind)
    return f"この Repository の写し（{'・'.join(kinds)}）。"


def pr_title(subject: str, source: int) -> str:
    return f"{subject}（{ORG}/{CANONICAL}#{source}）"


def pr_body(issue: int, a: Analysis, canon: Canonical, source: int,
            rv_line: str, overwritten: list, footer: str, first: str = "") -> str:
    ref = f"`{ORG}/{CANONICAL}` の main の固定の印の commit {canon.commit[:12]}。`{ORG}/{CANONICAL}#{source}`"
    purpose = f"共通のファイルの写しを、正本（{ref}）に合わせる。"
    related = f"`{ORG}/{CANONICAL}#{source}`"
    # Reviewer には、 名指しした `--source` だけでなく、 中身を入れた正本の Pull Request をそれぞれ確かめてもらう
    # （#320。 #319 の Reviewer A の MINOR 3）。 `--source` は写しの中身に触れていないこともある（数だけの変更・
    # `--source` がどの写しも変えていない）ので、 中身を入れた正本の Pull Request と分けて書く（#323）
    content = origin_numbers(a)
    others = [n for n in content if n != source]
    # `--source` 自身が写しの中身を入れたときは、 番号を重ねて並べず、 `--source` の側に書く（#353 の Reviewer A の MINOR 1）
    gates = (f"`--source` の正本の Pull Request（`{ORG}/{CANONICAL}#{source}`"
             f"{'。写しの中身を入れた' if source in content else ''}）")
    if others:
        gates += (f"と、{'ほかに' if source in content else ''}写しの中身を入れた正本の Pull Request"
                  f"（{'・'.join(f'`{ORG}/{CANONICAL}#{n}`' for n in others)}）それぞれの門の記録がある")
    else:
        gates += "の門の記録がある"
    lost = [rel for rel in a.of("old", "unknown") if not a.origins.get(rel)]
    moved = a.of("add", "remove") + ([SETTINGS] if a.rules else [])
    if moved:
        # 足す写し・消す写し・設定の許可の行は、 写しの中身の置き換えでない。 `gate --sync` は、 決まった 3 つの形だけを
        # 照らして通す（2026-12-23 の利用者の決定 27-a。 #604・#611）
        gates += (f"・写しの中身の置き換えでない差（{_list(moved)}）は、決まった 3 つの形（組の写しを足す・やめた写しを消す・"
                  "その許可の行を設定から外す。2026-12-23 の利用者の決定 27-a）だけで、`gate --sync` がその形を照らす")
    if lost:
        # 前の写しの版が分からず、 写す中身を入れた正本の Pull Request を挙げられないので、 その門の記録をたどれない。
        # 差の説明で門の記録に代えず、 同期の扱いから外す（#354。 #353 の Reviewer B の MAJOR 1 と同じ考え）
        gates += (f"・出どころを求められない写し（{_list(lost)}）は、 写す中身を入れた正本の Pull Request を挙げられず、"
                  " その門の記録をたどれないので、 同期の扱いに当たらず、 その中身で人の判断が要る変更の表に当てはめる"
                  "（置き換える前の中身との差も説明できる）")
    bare = origin_bare_commits(a)
    if bare:
        # 題に番号の無い正本の commit は、 本文から門の記録をたどれないので、 その commit を名指しし、 その commit を
        # 入れた正本の Pull Request の門の記録を求める。 差の説明で門の記録に代えない（#323。 #353 の Reviewer B の MAJOR 1）
        gates += (f"・番号の無い正本の commit（{'・'.join(f'`{c[:12]}`' for c in bare)}）は、 その commit を入れた"
                  "正本の Pull Request をたどり、 その門の記録がある（たどれないときは、 同期の扱いに当たらず、"
                  " その中身で人の判断が要る変更の表に当てはめる）")
    if others:
        # 同期の Pull Request は写しを持つ Repository に作るので、 番号には正本の Repository の名前を付ける（裸の `#番号`
        # はその Repository の Issue と Pull Request を指し、 関係の無い物に参照の印が付く。 #319 の Reviewer A の MINOR 1）
        related += f"（写しの中身を変えた正本の Pull Request: {'・'.join(f'`{ORG}/{CANONICAL}#{n}`' for n in others)}）"
    if first and first != canon.commit:
        # 同期の途中で正本が進んだ。 写す中身には、 その間に main に入った変更も含まれる
        purpose += (f"同期を始めた後に正本の main が進んだ（{first[:12]} → {canon.commit[:12]}）ので、"
                    "その間に main に入った正本の Pull Request の変更も含む。")
        related += f"と、正本の main の {first[:12]}..{canon.commit[:12]} の変更"
    change = change_lines(a, True)
    change += origin_lines(a)
    if overwritten:
        change.append(f"- **正本の履歴に無い中身を置き換えた**: {_list(overwritten)}（`--overwrite-unknown`）")
    body = [
        "## 関連Issue", "", f"Closes #{issue}", "",
        "## 変更目的", "", purpose, "",
        "## 変更内容", "", *change, "",
        "## 確認結果", "",
        "- [x] Issueの完了条件を満たしている",
        "- [x] 変更箇所の動作確認を実施した（写しが正本とバイトで同じ・ほかのファイルは変えていない。"
        "`scripts/ci/sync_copies.py` が確かめた）",
        "- [x] 既存機能への影響を確認した",
        "- [x] 必要なテストが通っている",
        "- [x] Required Verification（正本の検査）が PASS した（記録の行を書く）", "",
        rv_line, "",
        "## 影響範囲", "", scope(a), "",
        "## 顧客差分・Coreへの影響（該当する場合）", "",
        "- 対象Component: 対象外（共通の道具の写し）",
        "- 分類: 対象外",
        "- Coreへの還元: なし",
        "- Core Versionへの影響: なし",
        f"- 関連Issue・PR・Release: {related}",
        "- Architecture Review: なし", "",
        "## Reviewerに確認してほしい点", "",
        "- 門は、`scripts/ci/gate_record.py gate --sync` で照らす（差が写しの中身の置き換え"
        f"だけ・中身が正本の main とバイトまで同じ・写しの道が `{ALLOW_FILE}` に無い・前の写しの中身が正本の main のその道の"
        "版で、その後の正本の commit がどれも正本の Pull Request の merge commit）。照らしが通れば、Reviewer A・B と人の"
        "判断を省く（development-docs#966 の利用者の決定 5）。照らしが外れたら、今の門で、次を確かめる",
        "- 正本の中身をそのまま写す同期の Pull Request か（差が写しの中身の置き換えだけ・"
        f"中身が正本の main と同じ・写しの道が `{ALLOW_FILE}` に無い・{gates}）", "",
    ]
    if footer:
        body += [footer, ""]
    return "\n".join(body)


#: Agent が作った Pull Request の本文の Claude Code の既定の印（無ければ知らせる。 #336）
CLAUDE_MARK = "Generated with [Claude Code]"
MARK_NOTICE = (f"知らせ: Pull Request の本文の終わりの行に、 Claude Code の印（`{CLAUDE_MARK}`）がありません。"
               " Agent が流すときは、 --pr-footer で渡してください（状態に残り、 流し直しでも消えません。"
               " 既にできた Pull Request の本文は書き換えないので、 その本文には手で足してください）")
#: `apply` の終わりに出す次の段の案内。 照らしが外れたときの今の門は、 Reviewer A・B を既定で立てない形
#: （development-docs#1066。 #532）
NEXT_STEP = ("次: Pull Request ごとに門を通す（`gate_record.py gate --sync` で照らす。外れたら人の判断を省かずに今の門"
             "〔`gate --record`。写しの部分も中身で「人の判断が要る変更」の表に当てはめる。Reviewer A・B は人が頼んだときだけ〕。"
             "この道具は merge しない）")


# ---------------------------------------------------------------- 1 つの Repository を進める
def check_work_branch(br: str) -> None:
    if not WORK_BRANCH.fullmatch(br):
        raise Stop(f"作業 Branch の形（feature/<数>-…）でない Branch には push しません: {br}")


@dataclass
class Ctx:
    run: Runner
    gh: object
    canon: Canonical
    source: int
    subject: str
    trailers: list
    footer: str
    overwrite_unknown: bool
    run_dir: Path
    state: dict
    rv: object
    sleep: object
    remote_base: str
    work_root: Path                                 # 検査の作業の置き場（--work-dir）
    wheelhouses: dict = field(default_factory=dict)  # 別名 → 検査の道具に渡す束の置き場（--wheelhouse。 状態に残さない。 #789）

    def save(self) -> None:
        f = self.run_dir / "state.json"
        f.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")


def _write_body(ctx: Ctx, name: str, text: str) -> Path:
    p = ctx.run_dir / "bodies" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def ensure_issue(ctx: Ctx, t: Target, a: Analysis) -> int:
    repo = f"{ORG}/{t.name}"
    title = issue_title(ctx.subject, ctx.source)
    body = _write_body(ctx, f"{t.alias}-issue.md", issue_body(a, ctx.canon, ctx.source))
    r = ctx.run(["bash", ctx.canon.root / ".claude" / "scripts" / "issue-form.sh", "check", "feature", body],
                check=False)
    if r.rc != 0 or not r.out.startswith("OK"):
        raise Fatal(f"Issue の本文が正本の Issue Form に合いません（記録: {ctx.run.log}。{LOG_NOTE}）。"
                    " 道具の本文を直してください")
    for _ in range(3):
        # 作った直後に止まったときに二重に作らないよう、 同じ題の開いた Issue を先に探す
        # （題には案件の言葉が入りうるので、 一覧は記録に書かない）
        r = ctx.gh(["issue", "list", "-R", repo, "--state", "open", "--limit", "100", "--json", "number,title"],
                   retries=3, quiet=True, what="Issue の一覧")
        for it in json.loads(r.out or "[]"):
            if it.get("title") == title:
                return int(it["number"])
        r = ctx.gh(["issue", "create", "-R", repo, "--type", "Feature", "--title", title, "--body-file", body],
                   check=False)
        m = re.search(r"/issues/([0-9]+)\s*$", str(r.out))
        if r.rc == 0 and m:
            return int(m.group(1))
        ctx.sleep(RETRY_SLEEP)
    raise Stop(f"Issue を作れませんでした（記録: {ctx.run.log}。{LOG_NOTE}）")


# 途中で止まった git の操作の印（作業ツリーごとの git dir に置かれ、 `git worktree remove` が消す。 #442）
IN_PROGRESS = ("rebase-apply", "rebase-merge", "MERGE_HEAD", "MERGE_AUTOSTASH", "CHERRY_PICK_HEAD", "REVERT_HEAD",
               "BISECT_START", "BISECT_LOG", "sequencer", "NOTES_MERGE_PARTIAL", "NOTES_MERGE_REF")


def fsmonitor_on(as_bool) -> bool:
    """core.fsmonitor があるとき、 fsmonitor を使うか。 git と同じく真偽で読み（`config --get --type=bool`）、 `false`
    と読めたときだけ False。 真偽で読めない値（hook の道）と、 値の無い形（真）は使う（#442）。"""
    b = as_bool()
    return b.rc != 0 or bool(b.err.strip()) or b.out.strip() != "false"


def nested_git(root: Path) -> "bool | None":
    """作業ツリーの根より下に `.git` という名の物があるか（名前だけをたどる。 中は開かず、 symlink はたどらない）。
    名前は大文字小文字を問わない（core.ignorecase の下では git が `.GIT` なども読み飛ばす。 #442）。
    根の `.git`（その名のとおりの物）だけは外す。 たどれない dir があれば None。"""
    todo = [os.fspath(root)]
    while todo:
        d = todo.pop()
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    if e.name.lower() == ".git":
                        if d != os.fspath(root) or e.name != ".git":
                            return True
                        continue
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
        except OSError:
            return None
    return False


def unreadable_in(root: Path) -> bool:
    """作業ツリーごとの git dir の中に、 読めない物（読めないファイル・入れない dir）か symlink があるか（#442）。
    読めない reflog や ref の dir は、 git が終了コード 0 で黙って読み飛ばすので、 ほかの確かめに出ない。 git は
    この dir に symlink を作らず、 symlink の先の読めない物も同じく読み飛ばすので、 symlink があれば止まる。
    中は開かず、 symlink はたどらない。"""
    todo = [os.fspath(root)]
    while todo:
        d = todo.pop()
        if not os.access(d, os.R_OK | os.X_OK):
            return True
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    if e.is_symlink():
                        return True
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                    elif not os.access(e.path, os.R_OK):
                        return True
        except OSError:
            return True
    return False


def check_worktree(run: Runner, wt: Path, doing: str) -> None:
    """作業ツリーに、 確かめなしに失われうる物があれば止まる（#437・#440）。 中は開かず、 名前は記録にも出さない。

    - Branch の上に無い（detached HEAD。 その上の commit は、 外すとどの Branch からも辿れなくなる）
    - commit していない変更・追跡していない物（git の設定 status.showUntrackedFiles によらず見る）
    - Git で外した物（`git worktree remove` は --force が無くても消し、 `git merge` は上書きしうる）
    - git の標準エラーへの出力（読めない・入れない dir など。 その中は status に出ない）
    - 変更を status に出さなくする印（assume-unchanged・skip-worktree）の付いたファイル（印の付いた
      ファイルの変更は status に出ないまま、 `git worktree remove` が消す）
    - submodule（初期化していない submodule の dir に置いた物は status に出ず、 `git worktree remove` が消す）
    - fsmonitor（変更を知らせない hook の下の変更は、 status にも印にも出ない）
    - 根より下の `.git` という名の物（Git が Repository と見なさない物は status に出ず、 `git worktree remove` が消す）
    - 作業ツリーだけが持つ Git の記録（作業ツリーだけの ref・途中で止まった操作の印・作業ツリーの reflog にだけある
      commit。 `git worktree remove` が消し、 外すとどこからも辿れなくなる。 #442）
    - 作業ツリーごとの git dir の中の読めない物と symlink（読めない reflog や ref は、 git が黙って読み飛ばす。 #442）
    消すか・戻すか・印を外すかは人が決める（Agent は消さない・戻さない・印を外さない）。"""
    ask = (f"（{doing}。 中は開かず、 表示も一覧もしない。 人に知らせ、 扱いは人が決める〔Agent は消さない・戻さない〕。"
           " 人が片付けたら流し直す）")
    if run(["git", "-C", wt, "symbolic-ref", "-q", "HEAD"], quiet_err=True, check=False).rc != 0:
        raise Stop(f"作業ツリー（{wt}）が Branch の上にありません（detached HEAD）{ask}")
    # fsmonitor の下では status 自体が変更を見落としうるので、 status より先に見る
    fsm = run(["git", "-C", wt, "config", "--get", "core.fsmonitor"], quiet=True, quiet_err=True, check=False)
    if fsm.rc not in (0, 1):                                        # 1 は「無い」
        raise Stop(f"作業ツリー（{wt}）の git config が失敗しました{ask}")
    if fsm.rc == 0 and fsmonitor_on(lambda: run(
            ["git", "-C", wt, "config", "--get", "--type=bool", "core.fsmonitor"], quiet=True, quiet_err=True,
            check=False)):
        raise Stop(f"作業ツリー（{wt}）は fsmonitor を使います{ask}")
    st = run(["git", "-C", wt, "status", "--porcelain", "--untracked-files=all", "--ignored"],
             quiet=True, quiet_err=True, check=False)
    if st.rc != 0:
        raise Stop(f"作業ツリー（{wt}）の git status が失敗しました{ask}")
    if st.err.strip():
        raise Stop(f"作業ツリー（{wt}）を確かめると git が警告を出しました（読めない dir など）{ask}")
    lines = [ln for ln in st.out.splitlines() if ln.strip()]
    if any(not ln.startswith("!! ") for ln in lines):
        raise Stop(f"作業ツリー（{wt}）に commit していない変更があります{ask}")
    if lines:
        raise Stop(f"作業ツリー（{wt}）に Git で外した物（.gitignore の物）があります{ask}")
    marks = run(["git", "-C", wt, "ls-files", "-v", "-z"], quiet=True, quiet_err=True, check=False)
    if marks.rc != 0:
        raise Stop(f"作業ツリー（{wt}）の git ls-files が失敗しました{ask}")
    if marks.err.strip():
        raise Stop(f"作業ツリー（{wt}）を確かめると git が警告を出しました（読めない dir など）{ask}")
    if any(f[:1] == "S" or f[:1].islower() for f in marks.out.split("\0") if f[1:2] == " "):
        raise Stop(f"作業ツリー（{wt}）に、 変更を status に出さなくする印（assume-unchanged・skip-worktree）の"
                   f"付いたファイルがあります{ask}")
    stages = run(["git", "-C", wt, "ls-files", "-s", "-z"], quiet=True, quiet_err=True, check=False)
    if stages.rc != 0:
        raise Stop(f"作業ツリー（{wt}）の git ls-files が失敗しました{ask}")
    if stages.err.strip():
        raise Stop(f"作業ツリー（{wt}）を確かめると git が警告を出しました（読めない dir など）{ask}")
    if any(f.startswith("160000 ") for f in stages.out.split("\0")):
        raise Stop(f"作業ツリー（{wt}）に submodule があります{ask}")
    nested = nested_git(wt)
    if nested is None:
        raise Stop(f"作業ツリー（{wt}）の中に、 名前をたどれない dir があります{ask}")
    if nested:
        raise Stop(f"作業ツリー（{wt}）の下に `.git` という名の物があります{ask}")
    # 作業ツリーだけが持つ Git の記録（`git worktree remove` が消し、 外すとどこからも辿れなくなる物。 #442）。
    # 読めない reflog や ref の dir は git が黙って読み飛ばすので、 先に git dir の中が読めることを確かめる
    gd = run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], quiet=True, quiet_err=True, check=False)
    if gd.rc != 0 or gd.err.strip() or not gd.out.rstrip("\n"):
        raise Stop(f"作業ツリー（{wt}）の git rev-parse が失敗しました{ask}")
    if unreadable_in(Path(gd.out.rstrip("\n"))):
        raise Stop(f"作業ツリー（{wt}）の git dir に、 読めない物か symlink があります（読めない reflog や ref は、 git が"
                   f"黙って読み飛ばします）{ask}")
    refs = run(["git", "-C", wt, "for-each-ref", "--format=%(refname)", "refs/worktree", "refs/bisect",
                "refs/rewritten"],
               quiet=True, quiet_err=True, check=False)
    if refs.rc != 0 or refs.err.strip():
        raise Stop(f"作業ツリー（{wt}）の git for-each-ref が失敗しました{ask}")
    if refs.out.strip():
        raise Stop(f"作業ツリー（{wt}）に、 作業ツリーだけの ref（refs/worktree・refs/bisect・refs/rewritten）があります{ask}")
    paths = run(["git", "-C", wt, "rev-parse", *[a for p in IN_PROGRESS for a in ("--git-path", p)]],
                quiet=True, quiet_err=True, check=False)
    if paths.rc != 0 or paths.err.strip() or len(paths.out.splitlines()) != len(IN_PROGRESS):
        raise Stop(f"作業ツリー（{wt}）の git rev-parse が失敗しました{ask}")
    if any(os.path.lexists(Path(wt) / p) for p in paths.out.splitlines()):
        raise Stop(f"作業ツリー（{wt}）に、 途中で止まった git の操作（rebase・am・merge・cherry-pick・revert・bisect・notes の merge"
                   f" など）があります{ask}")
    lost = reflog_only_commits(run, wt)
    if lost is None:
        raise Stop(f"作業ツリー（{wt}）の reflog を読めません{ask}")
    if lost:
        raise Stop(f"作業ツリー（{wt}）に、 作業ツリーの reflog にだけある commit（Branch に無い commit）があります{ask}")


def reflog_only_commits(run: Runner, wt: Path) -> "bool | None":
    """作業ツリーの HEAD の reflog にだけあり、 ref からも Branch の reflog からも辿れない commit があるか（#442）。
    detached HEAD で作った commit は、 Branch に戻った後は作業ツリーの HEAD の reflog にだけ残り、 外すと辿れなくなる。
    amend や reset の前の commit は Branch の reflog（作業ツリーを外しても残る）にあるので数えない（Branch の reflog と
    ref から辿れる祖先も数えない。 手の手順〔development-docs の §7〕と同じ読み）。 読めなければ None。"""
    q = {"quiet": True, "quiet_err": True, "check": False}
    failed = lambda r: r.rc != 0 or bool(r.err.strip())            # noqa: E731
    head = run(["git", "-C", wt, "log", "-g", "--format=%H", "HEAD"], **q)
    if failed(head):
        return None
    seen = set(head.out.split())
    if not seen:
        return False
    heads = run(["git", "-C", wt, "for-each-ref", "--format=%(refname)", "refs/heads"], **q)
    refs = run(["git", "-C", wt, "for-each-ref", "--format=%(objectname)"], **q)
    if failed(heads) or failed(refs):
        return None
    names, kept = heads.out.split(), set(refs.out.split())
    if names:
        # reflog の無い Branch は、 git が何も出さずに終了コード 0 で返す。 読めなければ止まる
        b = run(["git", "-C", wt, "log", "-g", "--format=%H", "--stdin"],     # 名前も命令の記録に書かない
                stdin="".join(f"{n}\n" for n in names).encode(), **q)
        if failed(b):
            return None
        kept |= set(b.out.split())
    # Branch の reflog と ref の祖先も除く（それらは作業ツリーを外しても残る）。 --not を使わず、 全部を標準入力で
    # 渡す（commit の値を命令の記録に書かない）
    feed = "".join(f"{c}\n" for c in sorted(seen)) + "".join(f"^{c}\n" for c in sorted(kept))
    r = run(["git", "-C", wt, "rev-list", "--count", "--ignore-missing", "--stdin"], stdin=feed.encode(), **q)
    if failed(r) or not r.out.strip().isdigit():
        return None
    return int(r.out.strip()) > 0


def ensure_worktree(ctx: Ctx, t: Target, br: str) -> Path:
    run = ctx.run
    wt = ctx.run_dir / "wt" / t.alias
    if not wt.exists():
        run(["git", "-C", t.clone, "worktree", "prune"])

        def has(ref: str) -> bool:
            return run(["git", "-C", t.clone, "rev-parse", "--verify", "-q", ref], check=False).rc == 0
        if has(f"refs/heads/{br}"):
            args = [wt, br]
        else:
            # 状態の置き場を失っても、 push 済みの作業 Branch から続ける
            start = f"origin/{br}" if has(f"refs/remotes/origin/{br}") else "origin/main"
            args = ["--no-track", "-b", br, wt, start]
        run(["git", "-C", t.clone, "worktree", "add", "-q", *args], what="作業ツリーの作成")
    cur = run(["git", "-C", wt, "symbolic-ref", "--short", "HEAD"], check=False).out.strip()
    if cur != br:
        raise Stop(f"作業ツリー（{wt}）の Branch が {br} ではありません")
    check_worktree(run, wt, "続けません")
    return wt


def bring_main(run: Runner, wt: Path) -> None:
    """main が進んでいれば取り込む（履歴は書き換えない）。"""
    if run(["git", "-C", wt, "merge-base", "--is-ancestor", "origin/main", "HEAD"], check=False).rc == 0:
        return
    # git merge は、 main が追跡し始めた道にある Git で外した物を上書きする。 --no-overwrite-ignore が効くのは早送りの
    # ときだけなので、 守りは取り込む前の確かめ（check_worktree。 Git で外した物があれば止まる）で行う（#440）
    check_worktree(run, wt, "取り込みません")
    r = run(["git", "-C", wt, "merge", "-q", "--no-edit", "--no-overwrite-ignore", "origin/main"], check=False)
    if r.rc != 0:
        run(["git", "-C", wt, "merge", "--abort"], check=False)
        raise Stop(f"main の取り込みで衝突しました（作業ツリー: {wt}）。 人に知らせ、 人が手で取り込んでから流し直す")


def _changes(ctx: Ctx, a: Analysis, wt: Path):
    """その回の変更（道と書く中身。 消す物は None）を 1 つずつ組み立てて照らす。 作業ツリーには何も書かない。 止まる所
    （symlink の写し・組の写しを足す dir が無い・設定の許可の行を外せない）は、 どれもここにある（#624）。"""
    remove = set(a.of("remove"))
    for rel in a.changes():
        if (wt / rel).is_symlink() and rel not in remove:
            raise Stop(f"写しのファイルが symlink です（{rel}）")
    for rel in a.changes():
        p = wt / rel
        if rel in remove:
            if p.is_symlink() or p.exists():
                yield rel, None
            continue
        want = ctx.canon.blob(rel)
        if not p.exists():
            if not p.parent.is_dir() or p.parent.is_symlink():
                raise Stop(f"組の写しを足す dir がありません（{rel}）")
            yield rel, want
        elif p.read_bytes() != want:
            yield rel, want
    if a.rules:
        p = wt / SETTINGS
        if p.is_symlink() or not p.is_file():
            raise Stop(f"設定が普通のファイルではありません（{SETTINGS}）")
        raw = p.read_bytes()
        new = drop_rules(raw, settings_rules(raw, a.rules))
        if new != raw:
            yield SETTINGS, new


def _before(p: Path):
    """書く前の物（戻すため）。 無ければ None、 symlink なら ("link", 先)、 ファイルなら ("file", 中身, mode)。"""
    if p.is_symlink():
        return ("link", os.readlink(p))
    if not p.exists():
        return None
    return ("file", p.read_bytes(), p.stat().st_mode & 0o7777)


def undo_writes(wt: Path, done: list) -> list:
    """この回に道具が書いた物（done: 道と書く前の物の並び）を、 後ろから書く前の物に戻す（#624）。 道具が書いた道だけを
    戻し、 ほかの道には触らない。 戻せなかった道を返す。"""
    left = []
    for rel, before in reversed(done):
        p = wt / rel
        try:
            if p.is_symlink() or p.exists():
                p.unlink()
            if before and before[0] == "link":
                os.symlink(before[1], p)
            elif before:
                p.write_bytes(before[1])
                os.chmod(p, before[2])
        except OSError:
            left.append(rel)
    return left


def _not_undone(left: list) -> str:
    return (f"この回に道具が書いた写し（{_list(left)}）を、 作業ツリーから戻せませんでした。 人に知らせ、 人が戻してから"
            " 流し直す（道具は、 残った物を人の変更と見分けずに止まる）")


def write_changes(ctx: Ctx, t: Target, a: Analysis, wt: Path) -> list:
    """写しを正本の中身にする（組の写しは足し、 やめた写しは消す。 #604）。 変えた道と書く前の物の並びを返す。

    書く前に、 その回の変更（写しの中身・消す物・設定の許可の行を外した中身）を全部組み立てて照らし、 止まる所を全部
    済ませてから書く。 書く途中で止まったら（書けない・Ctrl-C）、 その回に書いた物を戻してから止まる（#624。 前は 1 つずつ
    書いた後で設定の許可の行を組み立て、 そこで止まると書きかけが作業ツリーに残り、 流し直しが「commit していない変更」で
    止まった）。"""
    plan = list(_changes(ctx, a, wt))           # 書く前に全部を組み立てる（止まる所を全部済ませる）
    done = []
    rel = ""
    try:
        for rel, data in plan:
            p = wt / rel
            done.append((rel, _before(p)))
            if data is None:
                p.unlink()
            else:
                p.write_bytes(data)
    except BaseException as e:
        left = undo_writes(wt, done)
        if not isinstance(e, Exception):        # Ctrl-C などは、 戻してからそのまま止める
            raise
        if left:
            raise Stop(_not_undone(left)) from None
        if isinstance(e, OSError):
            raise Stop(f"写し（{rel}）を書けませんでした（{e.strerror or type(e).__name__}）。"
                       " この回に書いた物は、 作業ツリーから戻しました") from None
        raise
    return done


def undo_commit(run: Runner, wt: Path, base: str, done: list) -> list:
    """写しを書いた後、 commit までに止まったとき、 その回に書いた物を作業ツリーと index から戻す（#624）。 commit が
    できていれば（HEAD が進んだ）、 書いた物は commit にあるので戻さない（流し直しが続きから進む）。 戻せなかった道を返す。"""
    paths = [rel for rel, _ in done]
    head = run(["git", "-C", wt, "rev-parse", "HEAD"], check=False)
    if head.rc != 0:
        return paths
    if head.out.strip() != base:
        return []
    if run(["git", "-C", wt, "reset", "-q", "--", *paths], check=False).rc != 0:
        return paths
    left = undo_writes(wt, done)
    st = run(["git", "-C", wt, "status", "--porcelain", "--untracked-files=all", "--", *paths],
             quiet=True, quiet_err=True, check=False)
    if st.rc != 0 or st.out.strip():
        return paths
    return left


#: Unix ソケットの道の上限（バイト。 sun_path の 108 バイトから終わりの NUL を引いた数。 Python は
#: これより長い道を「AF_UNIX path too long」で断る）
SOCKET_PATH_MAX = 107
#: 検査の作業の場所の下に、 検査の道具と試験が足す道のうち、 知っている中でいちばん長いソケットの道
#: （PDM の試験。 #226）。 検査の道具は job の一時の場所（TMPDIR）を <作業の場所>/job-NN/temp に作り、
#: 試験は、 その下の tempfile の dir（tmp と 8 字）の下にソケットを作る
RV_SOCKET_TAIL = "/job-01/temp/tmpxxxxxxxx/site_fakepkg_stop2/fakepkg_stop2/sub/s"
#: 検査ごとの作業の場所の名前の字数と字（短くして、 置き場の道に使える長さを残す）
RV_WORK_NAME_LEN = 4
RV_WORK_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"


def rv_work_too_long(work_root: Path) -> "str | None":
    """検査の作業の場所（<work_root>/<4 字>）の下の、 PDM の試験と同じ形のソケットの道が上限を超えるなら、
    止まる理由の文。 リンクをたどった道でも測る（一時の場所の道を、 リンクをたどった形にして使う試験がある）。"""
    tail = len(("/" + "x" * RV_WORK_NAME_LEN + RV_SOCKET_TAIL).encode("utf-8"))
    n = max(len(str(p).encode("utf-8")) for p in (work_root, work_root.resolve())) + tail
    if n <= SOCKET_PATH_MAX:
        return None
    return (f"検査の作業の置き場（--work-dir）の道が長すぎます。 その下で検査の試験が作る Unix ソケットの道が"
            f" {n} バイトになり、 上限（{SOCKET_PATH_MAX} バイト）を超えます。"
            f" {SOCKET_PATH_MAX - tail} バイト以下の道を --work-dir に渡してください")


def make_rv_work(work_root: Path) -> Path:
    """検査ごとの新しい作業の場所を、 置き場の下に短い名前で作る（本人だけが読める形。 名前が重なれば選び直す）。"""
    for _ in range(100):
        work = work_root / "".join(secrets.choice(RV_WORK_CHARS) for _ in range(RV_WORK_NAME_LEN))
        try:
            work_root.mkdir(parents=True, exist_ok=True, mode=0o700)
            work.mkdir(mode=0o700)
            # umask と、 置き場の setgid（新しい dir が受け継ぐ）によらず 700 にする（状態の置き場と同じ）
            os.chmod(work, 0o700)
        except FileExistsError:
            if work_root.is_dir():
                continue
            raise Stop("検査の作業の置き場（--work-dir）が dir ではありません") from None
        except OSError as e:
            raise Stop(f"検査の作業の置き場（--work-dir）に作業の場所を作れません（{type(e).__name__}）") from None
        return work
    raise Stop("検査の作業の置き場に、 新しい作業の場所を作れません（名前が重なり続けました）")


def run_rv(ctx: Ctx, t: Target, wt: Path, head: str) -> "tuple[str, str]":
    log = ctx.run_dir / "logs" / f"{t.alias}-rv-{head[:12]}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    # 作業の場所は、 状態の置き場と別の短い道（--work-dir）の下に、 短い名前で作る（検査の道具は job の一時の
    # 場所を <作業の場所>/job-NN/temp に作り、 その下に Unix ソケットを作る試験が、 道が長いと上限〔107 バイト〕を
    # 超えて落ちる。 #226）。 道の長さは、 流す前（main）に確かめた
    work = make_rv_work(ctx.work_root)
    # 新しい検査の前に、 前の head の門のための記録を消す（新しい検査が落ちても、 前の head の伏せていない記録を残さない。 #383）
    remove_gate_logs(ctx, ctx.state.setdefault("targets", {}).setdefault(t.alias, {}))
    # 片付け（cleanup）で消せるよう、 この同期の検査の作業の置き場の根と名前を状態に残す
    ctx.state["rv_work_root"] = str(ctx.work_root)
    ctx.state.setdefault("targets", {}).setdefault(t.alias, {}).setdefault("rv_work", []).append(work.name)
    ctx.save()
    wheelhouse = ctx.wheelhouses.get(t.alias)
    rc, text = ctx.rv(wt, head, work, wheelhouse=wheelhouse)
    # 束の置き場の道（案件のフォルダの名前を含みうる）は、 記録にも門のための記録にも残さない（#789）
    text = hide_wheelhouse(text, wheelhouse)
    # 記録は、 検査が終わってから名前を伏せて書く（途中で止めても、 伏せる前の記録を残さない）。
    # 検査の道具の段ごとの記録は、 検査の作業の置き場（--work-dir）の下の新しい作業の場所に置く（システムの一時の場所に
    # 残さない）
    log.write_text(ctx.run.mask(text), encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith(RECORD)]
    if rc != 0 or not lines:
        raise Stop(f"Required Verification が PASS しませんでした（記録: {log}。{LOG_NOTE}）")
    line = lines[-1]
    if "を含む: はい" not in line:
        raise Stop(f"Required Verification の基準が main を含みません（記録: {log}）")
    if "（正本と同じ）" not in line:
        raise Stop(f"Required Verification の道具が正本の main と違います（記録: {log}）。"
                   " 正本の clone を main にしてから流し直してください")
    if f"・正本の道具 {ORG}/{CANONICAL} {_canonical_pin_module().PIN_WORD} " not in line:
        raise Stop(f"Required Verification の記録が、 正本の固定の印の版の道具の物ではありません（記録: {log}。 #605）。"
                   " 正本の clone を main にしてから、 --canonical-ref を渡さずに流し直してください")
    m = re.search(r"試験 ([0-9]+) 件・飛ばした試験 ([0-9]+) 件", line)
    summary = f"試験 {m.group(1)} 件・飛ばした {m.group(2)} 件" if m else "件数は記録の行に無い"
    # 門に渡せる記録（PASS・基準を含む・道具が正本と同じ）のときだけ、 伏せていない記録を残す（#383）
    write_gate_log(ctx, t, head, text)
    return line, summary


def _gate_log_name(alias: str, head: str) -> str:
    return f"{alias}-rv-{head[:12]}.gate.log"


def write_gate_log(ctx: Ctx, t: Target, head: str, text: str) -> None:
    """名前を伏せる Repository の検査の、 伏せていない記録を、 門の道具のために本人だけが読める形（0600）で残す
    （伏せた記録は、 記録の行の Repository の名前が崩れて、 門の道具が読めない。 #383）。 前の head の物は消す。
    名前を出してよい Repository（`KNOWN`）は、 伏せた記録をそのまま門に渡せるので作らない。 リンクはたどらない。"""
    if t.label == t.name:
        return
    st = ctx.state.setdefault("targets", {}).setdefault(t.alias, {})
    logs = ctx.run_dir / "logs"
    name = _gate_log_name(t.alias, head)
    remove_gate_logs(ctx, st, keep=name)
    path = logs / name
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    except OSError as e:
        raise Stop(f"門のための記録を書けません（{type(e).__name__}）") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(text)
    except OSError as e:
        raise Stop(f"門のための記録を書けません（{type(e).__name__}）") from None
    if name not in st.setdefault("rv_gate_logs", []):
        st["rv_gate_logs"].append(name)
    ctx.save()


def has_gate_log(ctx: Ctx, t: Target, st: dict, head: str) -> bool:
    """門のための記録が今の head にあるか（名前を出してよい Repository は要らないので真）。 前の版の道具で検査を済ませた
    同期・PR の前に止まって片付けた同期では無いので、 apply は検査を流し直して作る（#383）。"""
    if t.label == t.name:
        return True
    name = _gate_log_name(t.alias, head)
    path = ctx.run_dir / "logs" / name
    return name in st.get("rv_gate_logs", []) and path.is_file() and not path.is_symlink()


def remove_gate_logs(ctx: Ctx, st: dict, keep: str = "") -> None:
    """門のための記録（伏せていない）を消す。 道具が作った名前のものだけで、 リンクならたどらずに名前だけを外す。"""
    logs = ctx.run_dir / "logs"
    left = []
    for name in st.get("rv_gate_logs", []):
        if not (isinstance(name, str) and name == Path(name).name and name.endswith(".gate.log")):
            continue
        if name == keep:
            left.append(name)
            continue
        path = logs / name
        try:
            if path.is_symlink() or path.is_file():
                path.unlink()
        except OSError as e:
            raise Stop(f"門のための記録を消せません（{type(e).__name__}）") from None
    if left:
        st["rv_gate_logs"] = left
    else:
        st.pop("rv_gate_logs", None)


WHEELHOUSE_WORD = "<束の置き場>"


def parse_wheelhouses(items, aliases) -> dict:
    """`apply --wheelhouse <別名>=<道>` を読む（#789）。 別名は今回の対象（`--only` で絞った後）の物だけ、 道は絶対の道の
    dir だけ。 1 つの別名に 1 つだけ。 外れたら Stop（道は出さない。 案件のフォルダの名前を含みうるため）。"""
    out: dict = {}
    for item in items:
        alias, sep, raw = item.partition("=")
        alias = alias.strip()
        if not sep or not alias or not raw:
            raise Stop("--wheelhouse は「<別名>=<道>」の形で渡してください（道は出しません）")
        if alias not in aliases:
            raise Stop(f"--wheelhouse の別名 {alias} は今回の対象にありません（plan が出す別名と --only を見てください）")
        if alias in out:
            raise Stop(f"--wheelhouse に別名 {alias} を 2 回渡しました（1 つの別名に 1 つだけ）")
        p = Path(raw)
        if not p.is_absolute():
            raise Stop(f"--wheelhouse の {alias} の道が絶対の道ではありません（道は出しません）")
        if not p.is_dir():
            raise Stop(f"--wheelhouse の {alias} の道が dir ではありません（道は出しません）")
        out[alias] = p
    return out


def hide_wheelhouse(text: str, wheelhouse: "Path | None") -> str:
    """検査の出力から、 渡した束の置き場の道（渡したままの形と、 リンクをたどった形）を伏せる（#789）。"""
    if wheelhouse is None:
        return text
    for form in sorted({str(wheelhouse), os.path.realpath(wheelhouse)}, key=len, reverse=True):
        text = text.replace(form, WHEELHOUSE_WORD)
    return text


def default_rv(canon_root: Path):
    tool = canon_root / "scripts" / "ci" / "run_required_verification.py"

    def rv(wt: Path, head: str, work: Path, wheelhouse: "Path | None" = None) -> "tuple[int, str]":
        # 出力はファイルに書かずに受け取る（伏せる前の出力をディスクに残さない）。 検査の道具の段ごとの
        # 記録（伏せていない）は、 検査の作業の置き場の下の work に書かせる（システムの一時の場所に残さない）
        cmd = [sys.executable, str(tool), str(wt), "--head", head, "--work", str(work)]
        if wheelhouse is not None:
            cmd += ["--wheelhouse", str(wheelhouse)]         # 人が渡した束の置き場を素通しする（#789）
        p = subprocess.Popen(cmd,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=dict(os.environ, PYTHONUNBUFFERED="1"))
        try:
            out, _ = p.communicate()
        except BaseException:
            wait_for_cleanup(p)
            raise
        return p.returncode, out.decode("utf-8", "replace")
    return rv


def wait_for_cleanup(p: subprocess.Popen) -> None:
    """止められたとき（Ctrl-C）に、 子の検査の道具が後始末（段の process の組を止め、 job の clone・venv を消す）を
    終えるまで待つ（#432。 development-docs#1022 の Reviewer A の Backlog）。 `subprocess.run` は止められると子を
    すぐ強く止め（SIGKILL）、 後始末が途中で切られて、 段の process の組と job の物が残る。 端末の Ctrl-C は子にも
    届くが、 親だけに送られたときのために SIGTERM も送る（検査の道具は、 止められた後の合図を受けない）。 待つ間の
    Ctrl-C でも待ち続け（出力は読み捨てて、 子が管で止まらないようにする）、 子が終わったら呼ぶ側が止まる。"""
    if p.poll() is None:
        with contextlib.suppress(OSError):
            p.send_signal(signal.SIGTERM)
    while True:
        try:
            # communicate は、 止められた後に呼び直すと閉じた管を読みうるので、 管を自分で読み切る
            if p.stdout is not None and not p.stdout.closed:
                while p.stdout.read(65536):
                    pass
                p.stdout.close()
            p.wait()
            return
        except KeyboardInterrupt:
            print("検査の道具の後始末を待っています（終わってから止まります）", file=sys.stderr, flush=True)


def apply_one(ctx: Ctx, t: Target, a: Analysis) -> str:
    run = ctx.run
    st = ctx.state.setdefault("targets", {}).setdefault(t.alias, {})
    if st.get("cleaned"):
        raise Stop(f"この --source の同期の Pull Request #{st.get('pr')} は merge され、 片付け済みです。"
                   " 正本が進んだなら、 新しい正本の Pull Request の番号で流してください")
    if "pr" in st:
        r = ctx.gh(["pr", "view", st["pr"], "-R", f"{ORG}/{t.name}", "--json", "state"],
                   retries=3, what="Pull Request の状態")
        if json.loads(r.out or "{}").get("state") != "OPEN":
            raise Stop(f"記録した同期の Pull Request #{st['pr']} は、 もう開いていません（merge 済みを含む）。"
                       " push も本文の書き換えもしません。 正本が進んだなら、 新しい正本の Pull Request の番号で流してください")
    if not a.needed() and "issue" not in st:
        return "同期は要らない"
    unknown = [rel for rel, s in a.files if s == "unknown"]
    if unknown and not ctx.overwrite_unknown:
        raise Stop(f"正本の履歴に無い中身の写しがあります（{_list(unknown)}）。 手で直した理由を確かめ、"
                   f" 意図したものなら {ALLOW_FILE} に書くか（守りの境の変更なので、 人の判断が要る）、"
                   " --overwrite-unknown で置き換えてください")
    if "issue" not in st:
        st["issue"] = ensure_issue(ctx, t, a)
        st["branch"] = f"feature/{st['issue']}-sync-copies"
        ctx.save()
    br = st["branch"]
    check_work_branch(br)
    wt = ensure_worktree(ctx, t, br)
    bring_main(run, wt)
    base = run(["git", "-C", wt, "rev-parse", "HEAD"]).out.strip()
    done = write_changes(ctx, t, a, wt)
    touched = [rel for rel, _ in done]
    if touched:
        try:
            msg = ctx.run_dir / "bodies" / f"{t.alias}-commit.txt"
            msg.write_text(f"{pr_title(ctx.subject, ctx.source)}\n\n"
                           f"- 写しを正本（{ORG}/{CANONICAL} の main の固定の印の commit {ctx.canon.commit[:12]}）の中身にする\n"
                           + ("\n" + "\n".join(ctx.trailers) + "\n" if ctx.trailers else ""), encoding="utf-8")
            run(["git", "-C", wt, "add", "--", *touched])
            run(["git", "-C", wt, "commit", "-q", "-F", msg], what="commit")
        except BaseException as e:
            # commit までに止まったら、 この回に書いた物を戻してから止まる（#624。 流し直しが書きかけで止まらないように）
            left = undo_commit(run, wt, base, done)
            if left and isinstance(e, Exception):
                raise Stop(f"{e}。 {_not_undone(left)}") from None
            raise
    head = run(["git", "-C", wt, "rev-parse", "HEAD"]).out.strip()
    # **-z で読む**（#393。 `run_required_verification.py` の `_git_paths` と同じ。 #73）。 既定では ASCII でない名前が
    # 引用と 8 進の形（`"docs/\343..."`）で返り、 日本語の道の写し（納品書類の作業場所の `.gitignore`）が写しの外の差と
    # 取られて止まった。 空白を含む名前も 1 つのまま読む
    diff = [f for f in run(["git", "-C", wt, "diff", "-z", "--name-only", "origin/main...HEAD"]).out.split("\0") if f]
    if not diff:
        return (f"差が無い（Issue #{st['issue']} と、 作っていれば Pull Request を、 確かめてから閉じてください）")
    expected = set(SHARED) | set(RETIRED) | ({SETTINGS} if a.rules else set())
    extra = sorted(set(diff) - expected)
    if extra:
        # 道に案件の言葉が入りうるので、 画面には数だけを出す
        with run.log.open("a", encoding="utf-8") as f:
            f.write(run.mask(f"# {t.alias} の写しのほかの差: {', '.join(extra)}\n"))
        raise Stop(f"写しのほかの差が {len(extra)} ファイルあります（道は記録: {run.log}。{LOG_NOTE}）。"
                   f" 写しでない直しが要る同期は、 この道具の外で、 作業ツリー {wt} から手で続けてください")
    if st.get("rv_head") != head or not has_gate_log(ctx, t, st, head):
        st["rv_line"], st["rv_summary"] = run_rv(ctx, t, wt, head)
        st["rv_head"] = head
        ctx.save()
    remote = run(["git", "-C", wt, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{br}"], check=False).out.strip()
    if remote != head:
        if remote and run(["git", "-C", wt, "merge-base", "--is-ancestor", remote, head], check=False).rc != 0:
            raise Stop(f"push 先の {br} に、 手元に無い commit があります（force push はしません）")
        check_work_branch(br)
        check_origin(run, wt, f"{ctx.remote_base}/{t.name}.git")     # push の直前に、 push 先を確かめ直す
        run(["git", "-C", wt, "push", "-q", "-u", "origin", br], retries=3, what="push")
    overwritten = [rel for rel in unknown if rel in diff]
    body = _write_body(ctx, f"{t.alias}-pr.md",
                       pr_body(st["issue"], a, ctx.canon, ctx.source, st["rv_line"], overwritten,
                               ctx.footer, ctx.state.get("canonical_first", "")))
    repo = f"{ORG}/{t.name}"
    if "pr" not in st:
        r = ctx.gh(["pr", "list", "-R", repo, "--head", br, "--state", "all", "--json", "number,state"],
                   retries=3, what="Pull Request の一覧")
        found = json.loads(r.out or "[]")
        if any(p.get("state") != "OPEN" for p in found):
            raise Stop(f"{br} の Pull Request は既に閉じています。 流し直さず、 状態を確かめてください")
        if found:
            st["pr"] = int(found[0]["number"])
        else:
            r = ctx.gh(["pr", "create", "-R", repo, "--draft", "--base", "main", "--head", br,
                        "--title", pr_title(ctx.subject, ctx.source), "--body-file", body],
                       retries=1, what="Pull Request の作成")
            m = re.search(r"/pull/([0-9]+)\s*$", str(r.out))
            if not m:
                raise Stop(f"Pull Request の番号を読めません（記録: {run.log}。{LOG_NOTE}）")
            st["pr"] = int(m.group(1))
        st["pr_head"] = None
        ctx.save()
    if st.get("pr_head") != head:
        ctx.gh(["pr", "edit", st["pr"], "-R", repo, "--body-file", body], retries=3, what="本文の更新")
        st["pr_head"] = head
        ctx.save()
    gate = ""
    if t.label != t.name:
        gate = (f"・門の道具の --rv-log には {ctx.run_dir / 'logs' / _gate_log_name(t.alias, head)} を渡す"
                "（伏せていない記録。 本人だけが読める。 そのまま表示しない）")
    return (f"Issue #{st['issue']}・Pull Request #{st['pr']}（Draft）・head {head[:12]}・"
            f"Required Verification PASS（{st['rv_summary']}）{gate}")


def work_in_use(d: Path) -> "bool | None":
    """作業の場所 d を、 この利用者の process が使っているか（#432。 development-docs#1022 の Reviewer B の MINOR-2）。
    同期の道具の親だけが止まると、 子の検査の道具（と、 その段の process の組）が流れ続けうるので、 片付ける前に見る。
    使っているのは、 検査の道具（引数に道具の名前そのものがある process）で、 引数に d かその下の道（`--work=<道>` も）
    がある物と、 今の dir が d かその下の物（検査の道具が強く止められた後も流れ続ける段の process）。 process の
    一覧を読めなければ None（消さない）。 自分の process は数えない。 命令の行は出さない。"""
    me, uid = os.getpid(), os.getuid()
    top = os.path.realpath(d)

    def inside(path: str) -> bool:
        return path == top or path.startswith(top + os.sep)
    try:
        pids = [n for n in os.listdir(PROC) if n.isdigit()]
    except OSError:
        return None
    for pid in pids:
        if int(pid) == me:
            continue
        base = os.path.join(PROC, pid)
        try:
            if os.stat(base).st_uid != uid:
                continue
            with open(os.path.join(base, "cmdline"), "rb") as f:
                argv = [os.fsdecode(x) for x in f.read().split(b"\0") if x]
        except OSError:
            continue                            # 終わった process・読めない process
        if any(os.path.basename(x) == RV_TOOL for x in argv):
            for x in argv:
                v = x[len("--work="):] if x.startswith("--work=") else x
                if os.path.isabs(v) and inside(os.path.realpath(v)):
                    return True
        try:
            cwd = os.readlink(os.path.join(base, "cwd"))
        except OSError:
            continue
        if inside(cwd):
            return True
    return False


def remove_rv_work(ctx: Ctx, st: dict, done: str) -> None:
    """検査の作業の置き場（伏せていない段ごとの記録）は、 道具が作った名前のものだけを消す。
    置き場の根も、 消す dir も、 リンクならたどらない（外を消さない）。 `done` は、 止まったときに済んだことの文。
    名前は --work-dir の下と、 #226 より前の版が作業の場所を作った状態の置き場の `w/` の下で探す。
    消す前に、 その作業の場所を使う process（流れ続けている検査の道具と、 その段）が無いことを確かめる（#432）。"""
    roots = (ctx.work_root, ctx.run_dir.parents[1] / "w")
    for name in st.get("rv_work", []):
        if not (isinstance(name, str) and name == Path(name).name and name not in ("", ".", "..")):
            continue
        for work_root in roots:
            d = work_root / name
            if work_root.is_symlink() or d.is_symlink() or not d.is_dir():
                continue
            using = work_in_use(d)
            if using is not False:
                raise Stop(("検査の作業の置き場を、 まだ流れている検査が使っています（同期の道具の親だけが止まった見込み）。"
                            " 検査が終わってから" if using else
                            "検査の作業の置き場を使う process があるかを確かめられません（process の一覧を読めない）。"
                            " 確かめられる所で")
                           + f"同じ命令で続けてください（消していません。{done}）")
            try:
                shutil.rmtree(d)
            except OSError as e:
                raise Stop(f"検査の作業の置き場を消せません（{type(e).__name__}。{done}"
                           " 原因を直して同じ命令で続けてください）") from None
    st.pop("rv_work", None)
    remove_gate_logs(ctx, st)
    ctx.save()


def cleanup_one(ctx: Ctx, t: Target) -> str:
    """merge された同期の Pull Request の、 作業ツリーとローカルの作業 Branch と、 検査の作業の置き場を片付ける。
    Pull Request ができる前に止まった同期と、 merge されずに閉じた同期は、 検査の作業の置き場だけを片付ける。"""
    run = ctx.run
    st = ctx.state.get("targets", {}).get(t.alias, {})
    if "pr" not in st:
        if not st.get("rv_work") and not st.get("rv_gate_logs"):
            return "同期の Pull Request が無い（片付けるものは無い）"
        remove_rv_work(ctx, st, "")
        return "同期の Pull Request が無い（検査の作業の置き場を片付けた。 作業ツリーと作業 Branch は触らない）"
    br = st["branch"]
    check_work_branch(br)
    r = ctx.gh(["pr", "view", st["pr"], "-R", f"{ORG}/{t.name}", "--json", "state,headRefOid"],
               retries=3, what="Pull Request の状態")
    pr = json.loads(r.out or "{}")
    if pr.get("state") == "CLOSED":
        if not st.get("rv_work") and not st.get("rv_gate_logs"):
            return f"Pull Request #{st['pr']} は merge されずに閉じた（作業ツリーと作業 Branch は触らない）"
        remove_rv_work(ctx, st, "")
        return (f"Pull Request #{st['pr']} は merge されずに閉じた（検査の作業の置き場を片付けた。"
                " 作業ツリーと作業 Branch は触らない）")
    if pr.get("state") != "MERGED":
        return f"Pull Request #{st['pr']} はまだ merge されていない（触らない）"
    head = pr.get("headRefOid") or ""
    wt = ctx.run_dir / "wt" / t.alias
    if wt.exists():
        # git worktree remove は、 --force が無くても Git で外した物と、 status に出ない印の付いたファイルの変更を
        # 作業ツリーごと黙って消すので、 それらがあれば外さない（片付けの道具 case_cleanup.py と同じ厳しさ。 #437・#440）
        check_worktree(run, wt, "片付けません")
        if run(["git", "-C", wt, "rev-parse", "HEAD"]).out.strip() != head:
            raise Stop(f"作業ツリー（{wt}）の先頭が、 merge された head と違います（片付けません）")
        run(["git", "-C", t.clone, "worktree", "remove", wt], what="作業ツリーの片付け")
    local = run(["git", "-C", t.clone, "rev-parse", "--verify", "-q", f"refs/heads/{br}"], check=False).out.strip()
    if local:
        if local != head:
            raise Stop(f"ローカルの {br} の先頭が、 merge された head と違います（片付けません）")
        run(["git", "-C", t.clone, "worktree", "prune"])      # 手で消された作業ツリーの登録を外す
        run(["git", "-C", t.clone, "branch", "-D", br], what="作業 Branch の片付け")
    remove_rv_work(ctx, st, " 作業ツリーと作業 Branch は片付け済み。")
    st["cleaned"] = head
    ctx.save()
    return f"片付けた（Pull Request #{st['pr']}・merge された head {head[:12]}）"


def take_lock(run_dir: Path):
    """同じ --source の apply と cleanup を同時に流さない錠。 取れなければ None（ほかが流れている）。"""
    f = open(run_dir / "lock", "a", encoding="utf-8")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


# ---------------------------------------------------------------- 入口
def main(argv=None, *, remote_base: str = REMOTE_BASE, rv=None, sleep=time.sleep) -> int:
    with contextlib.ExitStack() as held:                   # 錠は、 返るときに放す
        return _main(argv, held, remote_base=remote_base, rv=rv, sleep=sleep)


def _main(argv, held: contextlib.ExitStack, *, remote_base: str, rv, sleep) -> int:
    ap = argparse.ArgumentParser(description="写しを持つ Repository へ、 正本の共通のファイルを合わせる Pull Request を作る")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("plan", "計画を表示する（clone と fetch のほかは変えない）"),
                       ("apply", "Issue・Branch・commit・Required Verification・Draft の Pull Request まで進める"),
                       ("cleanup", "merge された同期の Pull Request の作業ツリー・ローカルの作業 Branch・"
                        "検査の作業の置き場を片付ける（Pull Request ができる前に止まった・閉じた同期は、"
                        " 検査の作業の置き場だけ）")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--state-dir", type=Path, default=DEFAULT_STATE, help="状態と clone の置き場")
        p.add_argument("--work-dir", type=Path, default=DEFAULT_WORK,
                       help="検査（Required Verification）の作業の置き場（状態の置き場と別の短い道。"
                       " 39 バイトまで・リンクでない dir。 同じ --source には、 片付けるまで同じ道を渡す）")
        p.add_argument("--only", default="", help="別名をカンマで（例: dd,pdm）。 plan が別名を出す")
        p.add_argument("--canonical", type=Path, default=ROOT, help="正本（MirumeAI/.github）の clone")
        p.add_argument("--source", type=int, required=(name in ("apply", "cleanup")),
                       help="同期のもとになった正本の Pull Request の番号（merge 済み）")
    ap_apply = sub.choices["apply"]
    ap_apply.add_argument("--subject", default=DEFAULT_SUBJECT, help="Issue と Pull Request の題")
    ap_apply.add_argument("--trailer", action="append", default=[], help="commit の終わりに足す行")
    ap_apply.add_argument("--pr-footer", action="append", default=[],
                          help="Pull Request の本文の終わりに足す行（何度でも渡せる。 渡した順に、 間を空けて並べる）")
    ap_apply.add_argument("--overwrite-unknown", action="store_true",
                          help="正本の履歴に無い中身の写しも置き換える（本文に書く）")
    ap_apply.add_argument("--wheelhouse", action="append", default=[], metavar="別名=道",
                          help="その別名の検査に、 検査の道具の --wheelhouse（Product Release の束の置き場）として渡す"
                          "（何度でも。 絶対の道の dir。 人の承認を受けた物だけ。 状態と記録に残さない。 #789）")
    args = ap.parse_args(argv)

    mask = Masker()

    def say(msg: str, err: bool = False) -> None:
        print(mask(msg), file=sys.stderr if err else sys.stdout, flush=True)

    # 検査の作業の置き場の道が長すぎるなら、 注意だけで済ませず、 何かを作る前（状態の置き場・clone・Issue の前）に
    # 止まる。 検査を流さない plan は、 注意を出して続ける（#226）。 置き場はリンクをたどらない形で持つ（cleanup が
    # 置き場の根のリンクをたどらないように）
    work_root = Path(os.path.abspath(args.work_dir.expanduser()))
    too_long = rv_work_too_long(work_root)
    if too_long and args.cmd == "apply":
        say(f"止まりました: {too_long}", err=True)
        return 2
    if too_long and args.cmd == "plan":
        say(f"注意: {too_long}（apply は流す前に止まります）", err=True)
    # 置き場の根がリンクなら、 apply はリンクの先に作業の場所を作れるが、 cleanup は根のリンクをたどらずに消さない
    # （伏せていない記録が、 名前の記録の無いまま残る）。 apply と cleanup は、 何かを作る・消す前に止まる（plan は注意）
    if work_root.is_symlink():
        why = ("検査の作業の置き場（--work-dir）がリンクです。 cleanup は置き場の根のリンクをたどらないので、"
               " 作った作業の場所を片付けられません。 リンクでない dir を渡してください")
        if args.cmd in ("apply", "cleanup"):
            say(f"止まりました: {why}", err=True)
            return 2
        say(f"注意: {why}（apply と cleanup は止まります）", err=True)
    state_dir = args.state_dir.expanduser().resolve()
    run_dir = state_dir / "runs" / (f"github-{args.source}" if args.source else "plan")
    # 顧客 Repository の clone を置くので、 本人だけが読める置き場にする。 既にある置き場の
    # 権限は変えない（ほかの用途の dir を渡されても、 その権限を書き換えない）
    if state_dir.exists():
        if not state_dir.is_dir() or state_dir.stat().st_mode & 0o077:
            say("止まりました: 状態の置き場（--state-dir）が、 本人だけが読める dir（700）ではありません。"
                " 権限は変えません。 別の置き場を渡すか、 中身を確かめてから権限を直してください", err=True)
            return 2
    else:
        state_dir.mkdir(parents=True, mode=0o700)
        os.chmod(state_dir, 0o700)                         # umask によらず 700
    run = Runner(run_dir / "logs" / "commands.log", sleep, mask)
    gh = lambda a, **k: run(["gh", *a], **k)                # noqa: E731
    try:
        canon = Canonical(args.canonical.resolve(), run, remote_base)
        check_templates(canon)
        if args.source:
            check_source(gh, canon, args.source)
        targets = discover(gh, state_dir, mask)
    except (Stop, Fatal) as e:
        say(f"止まりました: {e}", err=True)
        return 2
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    unknown_only = only - {t.alias for t in targets}
    if unknown_only:
        say(f"知らない別名: {', '.join(sorted(unknown_only))}", err=True)
        return 2
    targets = [t for t in targets if not only or t.alias in only]
    wheelhouses: dict = {}
    if args.cmd == "apply":
        # 束の置き場は、 状態の置き場・Issue・clone の作業の前に照らす（外れたら何も作らずに止まる。 #789）
        try:
            wheelhouses = parse_wheelhouses(args.wheelhouse, {t.alias for t in targets})
        except Stop as e:
            say(f"止まりました: {e}", err=True)
            return 2
    say(f"正本: {ORG}/{CANONICAL} の main {canon.main[:12]} の固定の印の commit {canon.commit[:12]}（写しを合わせる中身。 #605）")

    if args.cmd == "apply":
        run_dir.mkdir(parents=True, exist_ok=True)
    if args.cmd in ("apply", "cleanup") and run_dir.is_dir():
        # 流れている検査の作業の置き場を cleanup が消さないよう、 また状態を取り合わないよう、 同時に流さない
        lock = take_lock(run_dir)
        if lock is None:
            say("止まりました: 同じ --source の apply か cleanup が流れています。 終わってから流してください", err=True)
            return 2
        held.enter_context(lock)
    state_file = run_dir / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    if args.cmd == "cleanup" and not state:
        say("止まりました: この --source の状態がありません（片付けるものが分かりません）", err=True)
        return 2
    recorded = state.get("rv_work_root")
    if (args.cmd in ("apply", "cleanup") and recorded and recorded != str(work_root)
            and any(st.get("rv_work") for st in state.get("targets", {}).values())):
        # 違う置き場を渡すと、 cleanup が作業の場所を見つけられずに名前を忘れる（伏せていない記録が残る）
        say(f"止まりました: この --source の検査の作業の場所は、 別の --work-dir（{recorded}）に作りました。"
            " 片付けるまで、 同じ --work-dir を渡してください", err=True)
        return 2
    if args.cmd == "apply":
        before = state.get("canonical")
        if before and before != canon.commit:
            say(f"正本が進みました（{before[:12]} → {canon.commit[:12]}）。 新しい正本に合わせ、 本文にその範囲を書きます")
        state["source"], state["canonical"] = args.source, canon.commit
        state.setdefault("canonical_first", canon.commit)
        # commit と本文の終わりの行（Claude Code の印など）は、 流し直しで付け忘れても消えないよう残す
        if args.trailer:
            state["trailers"] = args.trailer
        # 2 回に分けて渡した行が、 最後の 1 つだけにならないよう、 渡した順に並べる。
        # 空の値は除く（空を渡して、 残してある印を消さない。 #336）
        footers = [f for f in args.pr_footer if f]
        if footers:
            state["pr_footer"] = "\n\n".join(footers)
        run_dir.mkdir(parents=True, exist_ok=True)
    ctx = Ctx(run, gh, canon, args.source or 0, getattr(args, "subject", DEFAULT_SUBJECT),
              state.get("trailers", []), state.get("pr_footer", ""),
              getattr(args, "overwrite_unknown", False), run_dir, state,
              rv or default_rv(canon.root), sleep, remote_base, work_root, wheelhouses)
    if args.cmd == "apply":
        ctx.save()
        if CLAUDE_MARK not in ctx.footer:
            # Agent が作った Pull Request の印は消さない決まり。 人が流すときは無くてよいので、 止めずに知らせる（#336）
            say(MARK_NOTICE)

    failed = 0
    for t in targets:
        try:
            if still_empty(t, run, remote_base):
                say(f"{t.alias:<8} {t.label}: 飛ばしました — まだ空（commit も Branch も無い）なので、 写す物がありません。"
                    " 中身ができたら、 次の同期で対象になります")
                continue
            if args.cmd == "cleanup":
                if (t.clone / ".git").exists():
                    check_origin(run, t.clone, f"{remote_base}/{t.name}.git")
                    say(f"{t.alias:<8} {t.label}: {cleanup_one(ctx, t)}")
                continue
            ensure_clone(t, run, remote_base)
            a = analyze(t, canon, run)
            msg = describe(a) if args.cmd == "plan" else apply_one(ctx, t, a)
            say(f"{t.alias:<8} {t.label}（main {a.main[:12]}）: {msg}")
        except Stop as e:
            failed += 1
            say(f"{t.alias:<8} {t.label}: 止まりました — {e}", err=True)
        except Fatal as e:
            say(f"止まりました: {e}", err=True)
            return 2
    if args.cmd == "apply":
        if CLAUDE_MARK not in ctx.footer:
            say(MARK_NOTICE)                    # 検査の長い出力の後でも見落とさないよう、 終わりにも出す
        say(NEXT_STEP)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
