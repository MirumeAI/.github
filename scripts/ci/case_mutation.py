#!/usr/bin/env python3
"""顧客 Repository の変異の表を、 正本（この Repository）の clone から流す（#446。 MirumeAI/development-docs#1041）。

顧客 Repository は **変異の表（`tests/mutation_table.py`）だけ** を持ち、 この道具と変異の確かめの仕組み
（`mutation_engine.py`）は写さない（2026-12-19 の利用者の決定 a。 #406・`scripts/screen_walk/` と同じ向き）。 案件の
セッションが守りを足した・直した Pull Request で、 変異を手で書く代わりに、 表に行を足してこの道具で流す:

    <試験の依存を入れた python> <.github の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー>
    <同じ python> <.github の clone>/scripts/ci/case_mutation.py --repo <顧客 Repository の作業ツリー> --list
        # 表を読んで照らし、 行を並べるだけ（壊さない・試験を流さない）

試験は、 この道具を流した python（`sys.executable`）で流れる。 案件の試験の依存（雛形では PyYAML）を入れた python で流す。

表の形（決まりの正本は雛形の `tests/mutation_table.py` の頭の説明）:

  ・`MUTATIONS = [...]` の 1 つの代入と、 頭の説明の文だけを書いたファイル。 **この道具は表を実行せず、 字と括弧の
    データとして読む**（`ast.literal_eval`）。 import・関数・変数・f 文字列・ほかの文は断る（表に処理を隠せない。
    Reviewer はデータだけを読めばよい）
  ・行は Core の変異の表と同じ `(説明, 壊すファイル, 置換前, 置換後, 落ちるべき検査)` の 5 つの字。 検査は
    `python -m unittest` の名前（点で区切る。 空白で区切って複数書ける）か、 `script:<根からの道>`（`.sh` は bash、
    `.py` は python で流す）
  ・壊すファイルと `script:` の道は、 根からの道だけ（絶対の道・`..`・`.`・空の部分・`\\`・`.git/` の下は断る。 仕組みは
    写しの根に道を足して書くので、 外に出る道を通すと写しの外のファイルを書き換える）。 正本の写し
    （`copy_sync_check.SHARED`。 ガード・据え付けの道具など）と、 やめた写し（`copy_sync_check.RETIRED`。 写しの同期で
    消す）は壊す先にしない（写しの守りは正本の表で確かめ、 写しの同期で中身が替わると案件の表の行が古びる）
  ・説明は 1 行で、 表の中で重ねない。 置換前は空にせず、 置換後と違える

すること:

  ・`--repo` の git の作業ツリーの根を読み、 表を読んで照らす。 照らしで外れたら、 何も写さず流さずに止まる（終了コード 2）
  ・**壊すのは一時の写しの上だけ。** 写しは仕組みの `copy_repo`（git の管理する物と、 追跡していない無視されない物を
    写す。 commit していない変更も入る）。 顧客 Repository の作業ツリーは書き換えない。 その確かめに、 流す前と後の
    HEAD と `git status`（追跡している物と、 無視されない新しいファイル）を比べ、 違えば不合格にする（試験が絶対の道で
    元の作業ツリーに書いた、 流す間に人が変えた、 など。 無視される置き場の変化は見ない）
  ・壊す前の確かめ・当てると読めない置換後の止め・1 行ずつ壊して試験が落ちるかを見る・元に戻す・時間の上限・落ちた試験の
    名前（#388）は、 仕組み（`mutation_engine.main`）がする。 括弧の確かめ（画面の script と `.js`）は持たない（仕組みが
    「見ない」と言う）
  ・試験は umask 022 で流す（流す人の umask によらない。 正本の検査と同じ。 #527）。 終わったら元に戻す
  ・合格で、 流す前の作業ツリーに commit していない変更が無く、 流す間に変わらなかったときだけ、 Pull Request の本文に
    書く記録の行（`RECORD_HEAD` で始まる 1 行。 head・表の行の数と sha256・正本の commit・Python の版・umask）を出す。
    commit していない変更があるときは、 流して結果を出すが、 記録の行は出さない（確かめた中身を head に結び付けられない）

**Required Verification ではない。** 顧客 Repository の検査（再利用 workflow）はこの道具を流さない（流すかは決めて
いない。 #446）。 門の記録にも使わない。

終了コード: 0 合格（表のどの行も、 壊すと試験が落ちた） ／ 1 守りの不合格（通ってしまった・読み込めずに落ちた・壊す
対象が無い・壊す前から落ちる・当てると読めない）か、 流す間に作業ツリーが変わった ／ 2 流せない（引数・作業ツリー・
表の形・表に行が無い） ／ 3 時間で止めた行か検査があり、 守りの不合格は無い（仕組みの `STOPPED_EXIT`）。

**顧客 Repository のコード（試験）を、 流す人の権限で手元で動かす。** 中身を読んでから流す（写しと一時の置き場は
箱ではない）。 道具は顧客 Repository の道と名前を出さない（出すのは、 仕組みが出す行の説明・検査の名前・試験の出力の
末尾）。 行の説明に顧客の名前と値を書かない。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import os
import platform
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple

# Repository の場所を決める git の変数を、 読み込みの頭で外す（受け継ぐと、 名指しした作業ツリーでなくほかの Repository を
# 読む。 #292。 正本の道具の決まりの形。 git を流すときは、 仕組みの `git_free_env` で GIT_ の変数を全部外す）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
#: この道具を置いた正本の clone の根（記録の行に commit を出す）
CANONICAL = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import copy_sync_check  # noqa: E402
import mutation_engine as engine  # noqa: E402

#: 顧客 Repository の変異の表の道（根から）と、 表の名前
TABLE_PATH = "tests/mutation_table.py"
TABLE_NAME = "MUTATIONS"
#: 試験を流す umask（正本の検査の job と同じ。 #527）
UMASK = 0o022
#: git を待つ秒
GIT_TIMEOUT = 120
#: 記録の行の頭（Pull Request の本文に、 この行をそのまま写す）
RECORD_HEAD = "変異の確かめ（案件の表）: PASS"
#: 記録の行に出す、 正本の clone の道具のファイル（commit していない変更があれば、 そう書く）
TOOL_FILES = ("scripts/ci/case_mutation.py", "scripts/ci/mutation_engine.py", "scripts/ci/copy_sync_check.py")
#: git で一覧を読めないときに写さない物（作業ツリーを git で読めることを先に確かめるので、 ふつうは使わない。 Core の
#: clone・venv・データ・cache を写さない）
FALLBACK_IGNORE = (".git", ".venv", ".venvs", "__pycache__", "*.pyc", ".cache", "data", "wheelhouse",
                   "GDM-inspection", "GDM-inspection-engine", "PDM", "Image-Acquisition-PDM")
#: 検査の unittest の名前（点で区切った Python の名前）
_TEST_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")


class Stop(Exception):
    """流せない（終了コード 2）。"""


class State(NamedTuple):
    """作業ツリーの状態（流す前と後で比べる）。"""

    head: str
    #: `git status --porcelain=v1 -z --untracked-files=all` の出力（空なら、 commit していない変更が無い）
    status: bytes


# ------------------------------------------------------------------ git
def _git(root: Path, *args: str) -> "subprocess.CompletedProcess":
    """root で git を流す（index を書き換えない。 GIT_ の変数を外す）。"""
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], capture_output=True,
                          env=engine.git_free_env(), timeout=GIT_TIMEOUT)


def repo_root(given: Path) -> Path:
    """`--repo` の git の作業ツリーの根。 置き場でない・git の作業ツリーでないときは Stop。"""
    if not given.is_dir():
        raise Stop("--repo に、 顧客 Repository の clone か作業ツリーの置き場を渡してください")
    r = _git(given, "rev-parse", "--show-toplevel")
    top = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode != 0 or not top:
        raise Stop("--repo が git の作業ツリーではありません")
    return Path(top).resolve()


def tree_state(root: Path) -> State:
    """作業ツリーの HEAD と `git status`。 読めないときは Stop。"""
    h = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    head = h.stdout.decode("ascii", "replace").strip()
    if h.returncode != 0 or not head:
        raise Stop("作業ツリーの HEAD を読めません（commit が 1 つも無い？）")
    s = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if s.returncode != 0:
        raise Stop("作業ツリーの状態（git status）を読めません")
    return State(head, s.stdout)


def canonical_note() -> str:
    """記録の行に書く、 正本の clone の commit（読めなければ不明）と、 道具に commit していない変更があるか。"""
    h = _git(CANONICAL, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    head = h.stdout.decode("ascii", "replace").strip()
    if h.returncode != 0 or not head:
        return "正本の commit 不明"
    s = _git(CANONICAL, "status", "--porcelain=v1", "--untracked-files=no", "--", *TOOL_FILES)
    dirty = s.returncode != 0 or bool(s.stdout.strip())
    return f"正本 {head[:12]}" + ("（道具に commit していない変更あり）" if dirty else "")


# ------------------------------------------------------------------ 表
def read_table(path: Path) -> list:
    """表のファイルを、 実行せずにデータとして読む。 行の並び（形の照らしは `row_problems`）。 読めないときは Stop。

    頭の説明の文（あれば）と `MUTATIONS = [...]` の 1 つの代入だけを受け、 値は `ast.literal_eval` で読む（字・括弧・
    数などの決まった形だけ。 名前・呼び出し・f 文字列は読めない）。"""
    try:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=TABLE_PATH)
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as e:
        raise Stop(f"表（{TABLE_PATH}）を読めません（{type(e).__name__}。 BOM なしの UTF-8 の Python の形で書きます）") from None
    body = list(tree.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]                          # 頭の説明の文
    one = body[0] if len(body) == 1 else None
    if not (isinstance(one, ast.Assign) and len(one.targets) == 1 and isinstance(one.targets[0], ast.Name)
            and one.targets[0].id == TABLE_NAME):
        raise Stop(f"表（{TABLE_PATH}）には、 頭の説明の文と `{TABLE_NAME} = [...]` の 1 つの代入だけを書きます"
                   "（import・関数・ほかの名前・式を書かない。 道具は表を実行しません）")
    try:
        value = ast.literal_eval(one.value)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise Stop(f"表（{TABLE_PATH}）の `{TABLE_NAME}` は、 字と括弧だけで書きます（変数・f 文字列・式・呼び出しを"
                   "使わない）") from None
    if not isinstance(value, (list, tuple)):
        raise Stop(f"表（{TABLE_PATH}）の `{TABLE_NAME}` は、 行の並び（[...]）にします")
    return list(value)


def _path_problem(rel: str) -> "str | None":
    """根からの道として受けられないときの理由（受けられれば None）。"""
    if not rel or "\\" in rel or "\0" in rel:
        return "空か、 `\\`・NUL を含む"
    if PurePosixPath(rel).is_absolute():
        return "絶対の道"
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return "`.`・`..`・空の部分を含む（根からの道で書く）"
    if parts[0] == ".git":
        return "git の置き場の下"
    return None


def row_problems(rows: list) -> "list[str]":
    """表の行の形の誤り（無ければ空）。 行の番号は 1 から。"""
    out: "list[str]" = []
    labels: "dict[str, int]" = {}
    shared = set(copy_sync_check.SHARED) | set(copy_sync_check.RETIRED)
    for n, row in enumerate(rows, 1):
        if not (isinstance(row, (tuple, list)) and len(row) == 5 and all(isinstance(x, str) for x in row)):
            out.append(f"{n} 行目: 行は (説明, 壊すファイル, 置換前, 置換後, 落ちるべき検査) の 5 つの字にします")
            continue
        label, rel, before, after, check = row
        if not label.strip() or "\n" in label or "\r" in label:
            out.append(f"{n} 行目: 説明は空にせず、 1 行で書きます")
        elif label in labels:
            out.append(f"{n} 行目: 説明が {labels[label]} 行目と同じです（行ごとに違える）")
        else:
            labels[label] = n
        why = _path_problem(rel)
        if why:
            out.append(f"{n} 行目: 壊すファイルを根からの道で書きます（{why}）")
        elif rel in shared:
            out.append(f"{n} 行目: 壊すファイルが正本の写し（{rel}）です（写しの守りは正本の表で確かめる。 写しの同期で"
                       "中身が替わると、 この行が古びる）")
        if not before:
            out.append(f"{n} 行目: 置換前が空です")
        elif before == after:
            out.append(f"{n} 行目: 置換前と置換後が同じです（何も壊さない）")
        if check.startswith("script:"):
            srel = check[len("script:"):]
            why = _path_problem(srel)
            if why:
                out.append(f"{n} 行目: script: の道を根からの道で書きます（{why}）")
            elif not srel.endswith((".sh", ".py")):
                out.append(f"{n} 行目: script: は .sh か .py のファイルにします")
        else:
            names = check.split()
            if not names or not all(_TEST_NAME.fullmatch(x) for x in names):
                out.append(f"{n} 行目: 落ちるべき検査は、 unittest の名前（点で区切る。 空白で区切って複数）か "
                           "script:<根からの道> で書きます")
    return out


def load(root: Path) -> "tuple[list, str]":
    """顧客 Repository の表の行（照らした物）と、 表のファイルの sha256。 表が無い・リンク・形の誤りは Stop。"""
    path = root / TABLE_PATH
    if path.is_symlink() or not path.is_file():
        raise Stop(f"表（{TABLE_PATH}）がありません（リンクも受けません）。 雛形の同じ道の物から始めます")
    rows = read_table(path)
    bad = row_problems(rows)
    if bad:
        raise Stop(f"表（{TABLE_PATH}）の行に誤りがあります（{len(bad)} 件）:\n" + "\n".join("  " + b for b in bad))
    return [tuple(r) for r in rows], hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ 流す
def run_rows(root: Path, rows: list) -> int:
    """仕組みで表の行を流す（umask 022。 終わったら元に戻す）。 仕組みの終了コード。"""
    table = engine.Table(rows=tuple(rows), root=root,
                         # 秒の表は無い（表を分けて流さない。 読めない道を渡すと、 仕組みは空の表として読む）
                         seconds=Path(os.devnull), fallback_ignore=FALLBACK_IGNORE)
    old = os.umask(UMASK)
    try:
        return engine.main([], table)
    finally:
        os.umask(old)


def record_line(state: State, rows: list, digest: str) -> str:
    """Pull Request の本文に書く記録の行（顧客の名前と道を入れない）。"""
    return (f"{RECORD_HEAD} — head {state.head}・{TABLE_PATH} の {len(rows)} 行（sha256 {digest[:16]}）・"
            f"{canonical_note()}・Python {platform.python_version()}・umask {UMASK:03o}"
            "（MirumeAI/.github の scripts/ci/case_mutation.py。 #446）")


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(
        prog="case_mutation.py",
        description="顧客 Repository の変異の表（tests/mutation_table.py）を、 正本の clone から流す（#446）。"
                    " Required Verification ではない")
    ap.add_argument("--repo", required=True, help="顧客 Repository の clone か作業ツリー（git の作業ツリー）")
    ap.add_argument("--list", action="store_true", help="表を読んで照らし、 行を並べるだけ（壊さない・試験を流さない）")
    a = ap.parse_args(argv)
    try:
        root = repo_root(Path(a.repo).expanduser())
        rows, digest = load(root)
        if a.list:
            print(f"表: {TABLE_PATH} の {len(rows)} 行（sha256 {digest[:16]}）。 形の照らしは通りました")
            for n, (label, rel, _before, _after, check) in enumerate(rows, 1):
                print(f"  {n}. {label}\n     {rel} を壊すと {check} が落ちるはず")
            return 0
        if not rows:
            raise Stop(f"表（{TABLE_PATH}）に行がありません（確かめる守りがありません）")
        before = tree_state(root)
    except Stop as e:
        print(f"NG: {e}", file=sys.stderr)
        return 2
    clean = not before.status
    print(f"表: {TABLE_PATH} の {len(rows)} 行（sha256 {digest[:16]}）")
    print(f"作業ツリーの head: {before.head}" + ("" if clean else "（commit していない変更あり。 写しに入れて流す）"))
    print(f"試験は {Path(sys.executable).name}（Python {platform.python_version()}）と umask {UMASK:03o} で流します"
          "（壊すのは一時の写しの上だけ。 この Repository は書き換えません）", flush=True)
    code = run_rows(root, rows)
    try:
        after = tree_state(root)
    except Stop:
        after = None
    if after != before:
        print("\nNG: 流す間に、 作業ツリー（HEAD か git status）が変わりました。 試験が元の作業ツリーに書いたか、 流す間に"
              "変えた物があります。 この結果は使いません")
        return 1
    if code != 0:
        print(f"\n変異の確かめ（案件の表）: 合格ではありません（終了コード {code}）。 記録の行は出しません")
        return code
    if not clean:
        print("\n合格です。 ただし流す前の作業ツリーに commit していない変更があり、 確かめた中身を head に結び付けられないので、"
              " 記録の行は出しません（commit してから流し直す）")
        return 0
    print("\nPull Request の本文に書く記録の行:")
    print(record_line(before, rows, digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
