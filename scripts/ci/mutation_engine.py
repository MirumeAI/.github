#!/usr/bin/env python3
"""変異の確かめの仕組み。 テストが本当に検証しているかを、 守りを壊して確かめる。

**通っているテストが何も確かめていないことがある。** PDM では、 13 件すべて合格していた画面の
試験が、 構文エラーで丸ごと死んでいた script を見ていなかった。 撮像側では、 名前の検査を丸ごと
外しても試験が 6/6 合格していた（別の守りが 400 を返すため）。 ここでは「守りを 1 つ壊したら
試験が落ちること」を確かめる。 落ちなければ、 その試験はその守りを検証していない。

**この file は `MirumeAI/.github` にだけ置く。** 各 Core は写しを持たず、 Core の変異の表
（`scripts/ci/mutation_check.py`）が、 環境の変数 `MIRUMEAI_DOT_GITHUB` で渡した正本の clone から読む
（MirumeAI/.github#406 の段 2。 #509。 `scripts/ci/README.md` の「変異の確かめの仕組みを正本から読む」）。
前は各 Core が `scripts/ci/mutation_check.py` に同じ仕組みを手で写して持ち、 直しが片方にだけ入るずれが
起きえた（その後、 写しの照合の対象の写しにした。 MirumeAI/.github#206）。

各 Core の `scripts/ci/mutation_check.py` には、 Core に固有のもの（変異の表 `MUTATIONS`・括弧の
確かめの読み方 `Brackets`・写しの予備の除外）と入口だけを置く。 仕組み自身を壊す行（`ENGINE_MUTATIONS`）は
Core の表に足さず、 この Repository の CI が `python scripts/ci/mutation_engine.py self` で流す:

    TABLE = mutation_engine.Table(rows=MUTATIONS, root=ROOT,
                                  seconds=HERE / "mutation_seconds.json", brackets=..., fallback_ignore=...)
    sys.exit(mutation_engine.main(sys.argv[1:], TABLE))

使い方（各 Core で。 `<.github の clone>` は正本の clone の根）:
    MIRUMEAI_DOT_GITHUB=<.github の clone> python scripts/ci/mutation_check.py               # 表の全部
    MIRUMEAI_DOT_GITHUB=<.github の clone> python scripts/ci/mutation_check.py --part K/N    # 表を N に分けた K 番目（CI は job ごとに分けて流す）
    python <.github の clone>/scripts/ci/mutation_engine.py seconds --out scripts/ci/mutation_seconds.json <変異の job の記録>...   # 秒の表を作り直す

表の行は `(説明, 対象ファイル, 置換前, 置換後, 落ちるべき検査)`。 検査は `python -m unittest` の名前
（空白区切りで複数書ける）か、 `script:<根からの道>`（`.sh` は bash、 ほかは python で流す）。

  ・置換前が見つからない・対象ファイルが無い行は**失敗にする**（コードを直したときに表が古びたまま
    「壊せていないのに通った」とならないように）
  ・当てると読めなくなる置換後（Python の文法の誤り・`bash -n` が通らない・JSON や YAML として
    読めない・画面の script と `.js` の括弧の崩れ・systemd の単位の崩れ）は、 壊して流す前に表の
    誤りとして止める。 壊したいことを保ったまま、 読める形（空にするなら `pass` など）で書く
  ・試験を読み込めずに落ちた（読み込むときの NameError・ImportError・SyntaxError。 試験が始まった後に
    読み込むモジュールの本体のものも）行と、 試験の流し手が結果を書けずに止まった行は、 守りを
    確かめていないので失敗にする（MirumeAI/.github#206 の 4-a）
  ・括弧の対応そのものを確かめる試験と組んだ行は、 わざと括弧を崩すので括弧を見ない。 外すのは、
    行の試験が**すべて**括弧の確かめの試験のときだけ（同じ #206 の 5-a）
  ・行 1 つが時間の上限（`Table.row_timeout`。 既定は `ROW_TIMEOUT` 秒）を過ぎたら、 その行の検査の処理の組
    （子の子も）を止めて「時間で止めた」と名指しし、 写しを作り直して残りの行を流す。 時間で止めた行は、 落ちた
    （捉えた）とも通ってしまった（捉えなかった）とも数えず、 守りを確かめていないので合格にしない。 壊す前の
    確かめも同じ。 終了コードは、 守りの不合格があれば 1、 時間で止めた行か検査だけなら 3（`STOPPED_EXIT`。 #475）
  ・正本の検査の道具（`run_required_verification.py`）の段の中で流すときは、 機械が混んでいる間、 行の上限（壊す前の
    確かめの上限も）を、 道具が job と段の上限を延ばすのと同じ倍で延ばす（#607。 道具が環境変数 `LOAD_ENV` で渡す
    測りのファイルを読み、 行を始めてから後の測りの倍の平均で、 `STRETCH_MAX` 倍まで。 `time_stretch`）。 延ばした
    倍と根拠は、 止めた行と、 延ばす前の上限を超えて流した行に出す。 合否は変えない（守りの不合格は不合格のまま、
    延ばした上限で止めた行は時間で止めた行）。 環境変数が無い（GitHub の CI・手元で直に流す）ときは延ばさない。
    試験の中の上限も、 同じ環境変数を受け継ぐので、 `time_stretch` で延ばせる
  ・壊す前の確かめで、 まとめて流すと落ちて 1 つずつなら通るときは、 まとめた実行で落ちた試験の名前（#388）に加えて、
    まとめた実行の終了コードと、 落ちた試験ごとの落ちた所（traceback のファイル・行・関数と例外の名前）を出す（#625）。
    試験の中の値と文（例外の文・assert の文・ソースの行・subTest の値）は出さず、 手元の道は記号にする（`failure_places`）

リポジトリは変更しない。 一時フォルダへ写して壊す。 行ごとにかかった秒と、 終わりに合計と遅い順の
上位 10 件を出す（出すだけで、 合否は変えない）。 行ごとの結果と、 準備（写し・文法の確かめ・壊す前の確かめ）の
秒は、 出したその場で書き出す（job が上限で止められても、 どこで時間を使ったかが記録に残る。 #475）。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import contextlib
import importlib.util
import json
import math
import os
import re
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from pathlib import Path
from typing import Callable, NamedTuple

HERE = Path(__file__).resolve().parent

#: 秒の表の名前（各 Core の `scripts/ci/` に、 この file と並べて置く）
SECONDS_NAME = "mutation_seconds.json"

#: この file の、 Core の根からの道。 仕組み自身を壊す行（`ENGINE_MUTATIONS`）が壊す先
ENGINE_FILE = "scripts/ci/mutation_engine.py"

#: 仕組みの試験（共通の写し `scripts/ci/test_mutation_engine.py`）の名前。 `ENGINE_MUTATIONS` の行が照らす
ENGINE_TESTS = "scripts.ci.test_mutation_engine"

#: 行 1 つ（と、 壊す前の確かめで 1 つずつ流す検査 1 つ）の時間の上限の既定（秒。 #475）。 超えた行は、 子の処理の
#: 組ごと止めて「時間で止めた」と名指しし、 残りの行を流す。 今の両 Core の表の行 1 つは、 長くて 30 秒ほど（混んだ
#: 手元の機械で、 部分を並べて流したとき）、 秒の表の検査ごとの平均は長くて 20 秒ほど。 その 6 倍ほどにして、
#: 変異の job の上限（15 分）の中に、 止めた行のほかの行を流す時間を残す。 Core は `Table.row_timeout` で変える
ROW_TIMEOUT = 180.0

#: 正本の検査の道具（`run_required_verification.py`）が、 段の process に、 流している間の機械の混み具合の測りを書いた
#: ファイルの道を渡す環境変数（#607）。 段の中の子（変異の仕組みと、 その検査・試験）も受け継ぐ。 無いとき（GitHub の
#: CI・手元で直に流す）は延ばさない
LOAD_ENV = "MIRUME_RV_LOAD"
#: 行の上限を延ばす倍の上限（正本の検査の道具の `STRETCH_MAX` と同じ。 ファイルの値がこれより大きくても、 ここで
#: 頭打ちにする）と、 待つ間に上限を数え直す間隔（秒。 道具が測る間隔と同じ）。 #607
STRETCH_MAX = 3.0
STRETCH_EVERY = 5.0

#: 時間で止めた行（か、 壊す前の確かめで時間で止めた検査）があり、 守りの不合格が無いときの終了コード（#475）。
#: 守りの不合格（通ってしまった・読み込めずに落ちた・壊す対象が無い・壊す前から落ちる・当てると読めない）は 1 で、
#: 両方あるときも 1（出力には両方を分けて出す）。 引数と表の設定の誤りは 2
STOPPED_EXIT = 3


class Brackets(NamedTuple):
    """画面の script と `.js` の括弧の確かめ（Core の画面の試験が持つ字句の確かめを借りる）。

    変異の job には JS を動かすものが無いので、 構文全部は見ず、 括弧の対応だけを見る。"""

    #: 確かめを持つ試験の file（根からの道）。 写しに無ければ括弧を見ない（`syntax_notes` が言う）
    where: str
    #: 括弧の対応そのものを確かめる試験の**クラス**（`tests.a.test_b.Class`）。 行の試験が**すべて**これ
    #: （かその中の試験）のときだけ、 その行はわざと括弧を崩す（崩れたのを捕まえるかを見る）ので括弧を
    #: 見ない（#206 の 5-a）。 モジュールの単位にすると、 同じモジュールのほかの試験と組んだ行まで外れる
    tests: tuple
    #: (読んだ試験のモジュール, JS の文) → 対応していない括弧の文。 対応していれば None
    js: Callable
    #: 読んだ試験のモジュール → 画面の中の script（`src=` の無いもの）を拾う正規表現（group 1 が中身）
    scripts: Callable


class Table(NamedTuple):
    """Core に固有のもの。 各 Core の `mutation_check.py` が作って `main` に渡す（試験は `_replace` で行を替える）。"""

    #: 変異の表。 Core の行（`MUTATIONS`）と、 仕組み自身を壊す行（`ENGINE_MUTATIONS`）
    rows: tuple
    #: Core の clone の根（写しを作る元）
    root: Path
    #: 秒の表（`SECONDS_NAME`。 表を時間でそろえて分けるためだけに使う）
    seconds: Path
    #: 括弧の確かめ。 None なら画面の script と `.js` を見ない（`syntax_notes` が言う）
    brackets: "Brackets | None" = None
    #: git で一覧を読めないときに写さないもの（`shutil.ignore_patterns` の形）
    fallback_ignore: tuple = (".git", ".venv", "__pycache__", "*.pyc")
    #: 行 1 つの時間の上限（秒。 既定は `ROW_TIMEOUT`。 #475）。 超えた行は時間で止め、 合格にしない
    row_timeout: float = ROW_TIMEOUT


# ---------------------------------------------------------------- 検査を流す
def git_free_env() -> "dict[str, str]":
    """流す人の環境から `GIT_` で始まる変数（`GIT_DIR`・`GIT_WORK_TREE`・`GIT_INDEX_FILE` など）を外した写し（#289）。
    hook や `git rebase -x` から流すと受け継いだ `GIT_DIR` が渡り、 写しを作る git と、 写しの中で流す検査の git が、
    ほかの Repository を読み書きする（HEAD・index が動く）。"""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def run(tmp: Path, check: str, limit: float = ROW_TIMEOUT, names: "list[str] | None" = None,
        spent: "list[dict] | None" = None, detail: "dict | None" = None) -> "tuple[bool, str]":
    """`(その検査が通ったか, 出力の末尾)`。 tmp（写し）を作業の場所にして流す。

    **通ってしまったときに何が起きたのかを出す**ため、 出力の末尾を返す（手元で再現しない環境
    〔CI でだけ通る〕では、 これが無いと追いようがない）。 names（list）を渡すと、 出力の全部から、 unittest が
    落ちた試験の一覧に出した行（`failed_tests()`）を足す（末尾には入らないことが多い。 #388）。 detail（dict）を渡すと、
    検査の終了コード（returncode）と、 落ちた試験ごとの落ちた所（places。 `failure_places()`）を入れる（#625）。

    **limit 秒を過ぎたら、 検査の処理の組（子の子も）を止め、 通らなかったとして、 出力の末尾の先頭に `STOPPED` を
    付ける**（#475。 止めた検査は、 守りを確かめていない）。 検査は自分の session（処理の組）で流し、 時間で止めたとき
    だけでなく、 終わった後に後ろで動く子が残ったときも、 組ごと止める（次の行の検査に混ざらないように）。 setsid
    などで自分の組から抜けた子は止められない。

    **limit は、 機械が混んでいる間は延ばす**（#607。 正本の検査の道具が段に渡す測りで、 道具が job と段の上限を延ばすのと
    同じ倍。 `wait_stretched`）。 spent（list）を渡すと、 上限の記録（`limit_record` の形）を足す。
    """
    # 検査ごとの一時のフォルダ。 流し手の結果のファイルと、 検査に渡す作業ルート（下の env）を置き、 終わったら消す
    scratch = Path(tempfile.mkdtemp(prefix="mirume_mut_run_"))
    result_file = None
    if check.startswith("script:"):
        # 守りが `.sh` の中にあることもある（据え付けの script）。 `.sh` は bash、 ほかの道具は python で流す
        rel = check.split(":", 1)[1]
        cmd = ["bash", rel] if rel.endswith(".sh") else [sys.executable, rel]
    else:
        # `python -m unittest` と同じに読み込んで流し、 試験の名前ごとの結果を、 出力の文でなく別のファイルに
        # 書かせる（子の unittest の出力を assert の文に入れる試験や、 名前を並べた行で 1 つだけ読み込めない
        # ときに取り違えないように）。 空白区切りで複数指定できる（試験同士の混ざり方は 1 つずつでは再現しない）
        result_file = scratch / "result.json"
        cmd = [sys.executable, "-c", RUNNER, str(result_file), *check.split()]
    # **作業ルートとデータの起点は、 検査ごとの一時のフォルダを渡す。** 流す人の環境の値（開発の機体の本物の
    # 置き場）は使わない。 渡さないと、 作業ルートが写し（コードの場所）に戻る。 試験のパッケージの入口は、 印
    # （`WORK_MARK`）が作業ルートと同じなら、 それを使う。 `script:` の行にも同じ値が渡る。 検査ごとに新しくするので、
    # 前の変異の記録が残らない
    work = scratch / "work"
    work.mkdir()
    # **バイトコード（.pyc）を書かせない。** 変異は同じ写しの中で次々に入れては戻すので、 前の実行が書いた .pyc が
    # 残る。 Python は .pyc を「元の大きさ」と「秒単位の更新時刻」で確かめるので、 同じ大きさの書き換えを同じ 1 秒の
    # 中で入れると、 前の中身の .pyc を使って変異が効かず、 「通ってしまった」と出た（両 Core で実際に起きた）
    env = {**git_free_env(), "PYTHONDONTWRITEBYTECODE": "1"}
    env.update({WORK_MARK: str(work), "MIRUME_WORK_ROOT": str(work), "MIRUME_DATA_ROOT": str(work / "data")})
    out_file, err_file = scratch / "stdout.txt", scratch / "stderr.txt"
    proc, stopped = None, False
    try:
        # 出力は管でなくファイルに受ける（管だと、 組から抜けた子が口を持ったまま残ったとき、 読み終わらない）
        with open(out_file, "wb") as out, open(err_file, "wb") as err:
            try:
                proc = subprocess.Popen(cmd, cwd=str(tmp), stdout=out, stderr=err, stdin=subprocess.DEVNULL, env=env,
                                        start_new_session=True)
                # 機械が混んでいる間は、 正本の検査の道具の測りで limit を延ばして待つ（#607）
                stopped, used = wait_stretched(proc, limit)
                if spent is not None:
                    spent.append(used)
            finally:
                if proc is not None:
                    _stop_group(proc)
        text = _text(out_file) + _text(err_file)
        result = _read_result(result_file) if result_file is not None else None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if names is not None:
        names.extend(failed_tests(text))
    if detail is not None:
        detail.update(returncode=None if proc is None else proc.returncode, places=failure_places(text, tmp))
    tail = text.strip().splitlines()[-6:]
    if stopped:
        return False, "\n".join([STOPPED] + tail)
    # **試験を読み込めずに落ちたのか**を、 先頭の印で知らせる。 そのときは守りを確かめたことにならない。 `script:` の
    # 行は試験の名前ごとの結果が無いので見分けない（script の中で読み込めずに落ちても「落ちた」と数える。 表に書く人と
    # Reviewer が確かめる）
    if proc.returncode != 0 and result_file is not None and _load_failed(result):
        tail = [LOAD_FAILED] + tail
    return proc.returncode == 0, "\n".join(tail)


def _text(path: Path) -> str:
    """検査の出力（壊れた文字は置き換えて読む）。"""
    return path.read_bytes().decode("utf-8", errors="replace")


#: unittest が、 落ちた試験の一覧で試験ごとの頭に置く区切りの行（`unittest.TextTestResult.separator1`）
UNITTEST_SEPARATOR = "=" * 70

#: 落ちた試験の一覧の、 試験ごとの頭の行の、 試験の名前まで（`FAIL: test_x (pkg.mod.Class.test_x)`。 Python 3.10
#: までは括弧の中がクラスまで。 subTest の言葉と値〔`[…]`・`(i=1)`〕は、 その後ろに付く）
_FAILED_TEST = re.compile(r"(?:FAIL|ERROR): \S+(?: \([^()\s]+\))?")


def failed_tests(text: str) -> "list[str]":
    """unittest の出力から、 落ちた試験（`FAIL: <試験>`・`ERROR: <試験>`）を、 出た順に重ねずに返す（#388）。

    unittest が区切り（`UNITTEST_SEPARATOR`）の次に置いた行だけを読む（試験が自分で出した `FAIL:` などの行を
    取り違えない）。 返すのは試験の名前までで、 subTest の言葉と値は落とす（試験の中の値を出さない）。"""
    lines = text.splitlines()
    got = [m.group(0) for prev, ln in zip(lines, lines[1:])
           if prev == UNITTEST_SEPARATOR and (m := _FAILED_TEST.match(ln))]
    return list(dict.fromkeys(got))


#: `failure_places()` が、 落ちた試験ごとに出す所（traceback のファイル・行・関数）の数の上限（内側から）と、 出す試験の数の
#: 上限（#625）
PLACES_FRAMES = 12
PLACES_TESTS = 10
_FRAME = re.compile(r'^  File "(?P<path>[^"]+)", line (?P<line>[0-9]+), in (?P<func>\S+)$')
_EXCEPTION = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_.]*)(?::|$)")


def failure_places(text: str, copy: Path) -> "list[str]":
    """unittest の出力から、 落ちた試験（区切りの次の `FAIL: <試験>`・`ERROR: <試験>`）ごとに、 落ちた所（traceback の
    ファイル・行・関数。 内側から `PLACES_FRAMES` まで）と例外の名前を、 出す行の並びで返す（試験は `PLACES_TESTS` まで。
    #625）。

    **試験の中の値と文は出さない**（例外の文・assert の文・ソースの行・subTest の言葉と値。 #388 と同じ。 顧客 Repository の
    試験の値を記録に出さない）。 手元の道は記号にする（`_local_path`）。 まとめて流すと落ちて 1 つずつなら通ったとき、
    どこで・何の例外で落ちたかを、 段の記録から追えるようにする。"""
    lines, out, tests = text.splitlines(), [], 0
    for k, ln in enumerate(lines[:-1]):
        m = _FAILED_TEST.match(lines[k + 1]) if ln == UNITTEST_SEPARATOR else None
        if not m:
            continue
        tests += 1
        if tests > PLACES_TESTS:
            out.append(f"（ほかに落ちた試験の所は出さない。 {PLACES_TESTS} 件まで）")
            break
        frames, names, in_trace = [], [], False
        for body in lines[k + 2:]:
            if body == UNITTEST_SEPARATOR or body.startswith("Ran "):
                break
            if body.startswith("Traceback (most recent call last)"):
                in_trace = True
            elif (f := _FRAME.match(body)):
                frames.append(f"{_local_path(f['path'], copy)}:{f['line']}（{f['func']}）")
            elif in_trace and body and not body[0].isspace():
                # traceback の後の、 字下げの無い最初の行が例外の行。 名前だけを取り、 文（値）は出さない
                in_trace = False
                if (e := _EXCEPTION.match(body)):
                    names.append(e["name"])
        out.append(m.group(0))
        out.extend(f"  {f}" for f in frames[-PLACES_FRAMES:])
        out.append("  → " + (" → ".join(names) if names else "例外の行が読めない"))
    return out


def _local_path(path: str, copy: Path) -> str:
    """traceback のファイルの道を、 手元の道を出さない形にする（#625）。 写しの中は `<写し>/…`、 Python の置き場の中は
    `<python>/…`、 一時の場所の中は `<一時>/…`、 そのほかの絶対の道は `<道>/<ファイルの名前>`。"""
    marks = {str(copy): "<写し>", os.path.realpath(copy): "<写し>", sys.prefix: "<python>",
             sys.base_prefix: "<python>", tempfile.gettempdir(): "<一時>"}
    for prefix in sorted(marks, key=len, reverse=True):
        root = prefix.rstrip(os.sep)
        if len(root) > 1 and (path == root or path.startswith(root + os.sep)):
            return marks[prefix] + path[len(root):]
    return f"<道>/{os.path.basename(path)}" if os.path.isabs(path) else path


#: 検査の処理の組を止めるとき、 SIGTERM の後に SIGKILL を送るまで待つ秒と、 SIGKILL の後に組が消えるのを待つ秒
STOP_GRACE = 2.0


# ---------------------------------------------------------------- 機械が混んでいる間は上限を延ばす（#607）
def time_stretch(since: float) -> "dict":
    """since（`time.monotonic()` の時刻）から後の、 機械の混み具合で上限を延ばす倍（factor）と根拠（#607）。

    正本の検査の道具は、 段を流している間、 5 秒ごとに機械の混み具合を測り、 1 回ごとの倍（max(1, 1 分の load average ÷
    使える CPU の数, 段と同じ nice の値で測る CPU の待ちの遅れ)）を、 環境変数 `LOAD_ENV` が名指しするファイルに書く
    （道具が job と段の上限を延ばすのに使う測りそのもの。 #598）。 ここでは、 since から後の回の倍を平均して
    `STRETCH_MAX` で頭打ちにする（道具が job と段の上限を延ばすのと同じ決め方）。 Linux の `time.monotonic()` は
    機械の全部の process で同じ時計なので、 道具の測りの時刻と比べられる。 環境変数が無い・ファイルを読めない・
    since から後の測りが無いときは 1（延ばさない）。 試験の中の上限も、 これで延ばせる（`base * time_stretch(t0)["factor"]`）。
    """
    rec: dict = {"factor": 1.0, "samples": 0, "cpus": None, "load": None, "probe": None}
    path = os.environ.get(LOAD_ENV)
    if not path:
        return rec
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        cap = min(STRETCH_MAX, float(doc.get("cap", STRETCH_MAX)))
        rows = [r for r in doc["samples"] if float(r[0]) >= since]
        each = [max(1.0, float(r[1])) for r in rows]
        loads = [float(r[2]) for r in rows if r[2] is not None]
        probes = [float(r[3]) for r in rows if r[3] is not None]
        cpus = doc.get("cpus")
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return rec
    if not each:
        return rec
    rec.update(factor=max(1.0, min(cap, sum(each) / len(each))), samples=len(each), cpus=cpus,
               load=sum(loads) / len(loads) if loads else None, probe=sum(probes) / len(probes) if probes else None)
    return rec


def wait_stretched(proc: "subprocess.Popen", base: float, every: float = STRETCH_EVERY) -> "tuple[bool, dict]":
    """proc の終わりを待つ（#607）。 `(上限を過ぎたので待つのをやめたか, 上限の記録)`。 上限は base 秒を、 待ち始めて
    から後の機械の混み具合の倍（`time_stretch`）で延ばした秒で、 every 秒ごとに数え直す。 混んでいないときは base 秒の
    まま。 止めるのは呼ぶ側。 記録は `limit_record` の形。"""
    t0 = time.monotonic()
    while True:
        st = time_stretch(t0)
        left = t0 + base * st["factor"] - time.monotonic()
        if left <= 0:
            return True, limit_record(base, st, time.monotonic() - t0)
        try:
            proc.wait(timeout=min(left, every))
        except subprocess.TimeoutExpired:
            continue
        return False, limit_record(base, time_stretch(t0), time.monotonic() - t0)


def limit_record(base: float, st: dict, secs: float) -> dict:
    """上限の記録: 書いた上限（base）・延ばした倍（factor）・延ばした上限（allowed）・かかった秒・延ばす前の上限を
    超えたか（over_base）と、 倍の根拠（測りの回の数・CPU の数・load average と探りの遅れの平均）。"""
    return {"base": base, "factor": st["factor"], "allowed": base * st["factor"], "secs": secs,
            "over_base": secs > base, "samples": st["samples"], "cpus": st["cpus"], "load": st["load"],
            "probe": st["probe"]}


def stretch_words(rec: dict) -> str:
    """延ばした倍と根拠の文（#607）。 延ばしていない（倍が 1）ときは空。 正本の検査の道具は記録の「時間の上限」を
    job の時間切れと読むので、 その言葉を使わない。"""
    if rec["factor"] <= 1:
        return ""
    basis = (f"流している間の {rec['samples']} 回の測りの平均: load average "
             + ("読めない" if rec["load"] is None else f"{rec['load']:.1f}") + f"・CPU {rec['cpus']}・探りの遅れ "
             + ("測れない" if rec["probe"] is None else f"{rec['probe']:.2f} 倍"))
    cap = f"。 {STRETCH_MAX:g} 倍で頭打ち" if rec["factor"] >= STRETCH_MAX else ""
    return (f"（上限 {rec['base']:g} 秒を、 機械の混み具合で {rec['factor']:.2f} 倍の {rec['allowed']:.0f} 秒に"
            f"延ばした。 {basis}{cap}）")


def _stop_group(proc: "subprocess.Popen") -> None:
    """検査の処理の組（子の子も）を止める（#475）。 SIGTERM で消えなければ SIGKILL を送り、 組が消えるのを待つ。
    組がもう無ければ（検査が子を残さずに終わった）、 何もしない。"""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if not _signal_group(proc.pid, sig) or _gone(proc, STOP_GRACE):
            break
    proc.wait()


def _signal_group(pgid: int, sig: int) -> bool:
    """処理の組に sig を送る。 組がもう無い（送れない）ときは False。"""
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _gone(proc: "subprocess.Popen", secs: float) -> bool:
    """検査の処理の組が、 secs 秒のうちに消えたか。"""
    end = time.monotonic() + secs
    while True:
        proc.poll()                      # 組の頭を刈り取る（ゾンビのままだと、 組が残って見える）
        if not _signal_group(proc.pid, 0):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.02)


#: `run()` の出力の末尾の先頭に付ける、 試験を読み込めずに落ちた印
LOAD_FAILED = "[試験を読み込めずに落ちた]"

#: `run()` の出力の末尾の先頭に付ける、 時間で止めた印（#475。 守りを確かめていない）
STOPPED = "[時間で止めた]"

#: 検査に渡す一時の作業ルートの印（撮像側の試験のパッケージの入口 `tests/*/__init__.py` が読む）。 作業ルートと同じ値なら、
#: 入口はそれを使う（同じでなければ、 自分で一時のフォルダを作る）。 使わない Core では、 ただの環境変数
WORK_MARK = "MIRUME_TESTS_WORK_ROOT"

#: 試験を流す小さな流し手。 `python -m unittest <名前>…` と同じに読み込んで流し、 試験の名前ごとの結果を、
#: 最初の引数のファイルに JSON で書く。
#:   load_failed: 読み込めなかった名前（ImportError は unittest が `_FailedTest` にする。 ほかの誤りは
#:                `python -m unittest` なら試験を 1 つも流さずに止まる）
#:   in_import:   試験が始まった後の読み込みの誤りで落ちた試験（setUp・subTest などで読み込むモジュールの本体を
#:                流している途中〔traceback に `<module>` の枠がある。 本体から呼んだ関数やクラスの本体の中も〕の
#:                NameError・ImportError・SyntaxError。 当てたモジュール自身の文法の誤りは、 前の段の文法の確かめで止まる）
#:   failed:      落ちた試験（in_import を含む。 読み込めなかった名前の代わりの `_FailedTest` は含まない）
RUNNER = r'''
import json, os, sys, traceback, unittest

# `python -m unittest` と同じく、 作業の場所を絶対の道で読む（`-c` は '' を置くので、 試験の中で作業の場所を
# 変えると、 まだ読んでいないモジュールを読めなくなる）
if sys.path and sys.path[0] == "":
    sys.path[0] = os.getcwd()
out, names = sys.argv[1], sys.argv[2:]
IMPORT_ERRORS = (NameError, ImportError, SyntaxError)


class Result(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.in_import = []

    def addError(self, test, err):
        super().addError(test, err)
        self.note(test, err)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.note(subtest, err)

    def note(self, test, err):
        # 試験の traceback は試験の枠から始まるので、 途中の `<module>` の枠は、 モジュールの本体を流している途中を指す
        tb, frames = err[2], []
        while tb is not None:
            frames.append(tb.tb_frame.f_code.co_name)
            tb = tb.tb_next
        if issubclass(err[0], IMPORT_ERRORS) and "<module>" in frames:
            self.in_import.append(test.id())


loader = unittest.TestLoader()
suite, load_failed = unittest.TestSuite(), []
for name in names:
    before = len(loader.errors)
    try:
        suite.addTest(loader.loadTestsFromName(name))
    except Exception:
        traceback.print_exc()
        load_failed.append(name)
        continue
    if len(loader.errors) > before:
        load_failed.append(name)
result = unittest.TextTestRunner(resultclass=Result, warnings=None if sys.warnoptions else "default").run(suite)
# 読み込めなかった名前の代わりの試験（_FailedTest）は、 load_failed に数えたので外す
failed = [t.id() for t, _ in result.failures + result.errors if not isinstance(t, unittest.loader._FailedTest)]
with open(out, "w", encoding="utf-8") as f:
    json.dump({"load_failed": load_failed, "in_import": result.in_import, "failed": failed}, f)
code = 0 if result.wasSuccessful() and not load_failed else 1
if code == 0 and result.testsRun == 0 and not result.skipped and sys.version_info >= (3, 12):
    code = 5                     # `python -m unittest` と同じ（試験が 1 つも流れなかった）
sys.exit(code)
'''


def _read_result(path: Path) -> "dict | None":
    """流し手が書いた試験の名前ごとの結果。 書けずに止まったときは None。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _load_failed(result: "dict | None") -> bool:
    """試験を読み込めずに落ちたか。 試験の名前ごとの結果で見る。

    読み込めなかった名前か、 試験が始まった後の読み込みの誤りで落ちた試験があり、 ほかに落ちた試験が
    無いとき。 ほかに落ちた試験があれば、 その試験が守りを確かめて落ちたので、 読み込みの失敗と数えない。
    **流し手が結果を書けずに止まったとき（None）も、 守りを確かめたことにしない**（#206 の 4-a。 前の PDM は
    「落ちた」と数えていた）。
    """
    if result is None:
        return True
    broken = list(result.get("load_failed", [])) + list(result.get("in_import", []))
    others = [t for t in result.get("failed", []) if t not in result.get("in_import", [])]
    return bool(broken) and not others


# ---------------------------------------------------------------- 当てると読めなくなる変異
def syntax_errors(table: Table, root: Path) -> "list[str]":
    """表の変異を 1 つずつ（ファイルに書かずに）当て、 当てた後に読めないものを返す。

    **当てると読めなくなる変異は、 守りを確かめたことにならない。** 対の試験は読み込みの失敗で落ち、
    「落ちた」と数えられる（両 Core の表に実際にあった）。 Python は compile（先頭の BOM は Python と同じく
    読み飛ばす）、 シェルは `bash -n`、 JSON は読めるか、 YAML は読めるか（PyYAML があれば）、 画面の script と
    `.js` は括弧の対応（`Brackets`）、 systemd の単位（`.service`）は各行が節か「名前=値」か。 元から読めない
    ものは見ない（当てて読めなくなったものだけを見る）。 置換前が見つからない行は、 ここでは見ない（本体の
    確かめが止める）。 見なかった種類は `syntax_notes()` が言う。
    """
    b = table.brackets
    js = _bracket_module(root, b)
    yaml = _yaml()
    out: "list[str]" = []
    texts: "dict[str, str]" = {}
    was_bad: "dict[str, object]" = {}          # 元のファイルの括弧の確かめ（ファイルごとに 1 回）
    for label, rel, before, after, check in table.rows:
        if rel not in texts:
            try:
                texts[rel] = (root / rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                texts[rel] = ""
        text = texts[rel]
        if not before or before not in text:
            continue
        new = text.replace(before, after, 1)
        why = None
        if rel.endswith(".py"):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")      # 文法の誤りだけを見る
                    # 先頭の BOM は、 Python がファイルを読むときと同じく読み飛ばす
                    compile(new[1:] if new.startswith("\ufeff") else new, rel, "exec")
            except SyntaxError as e:
                why = f"{rel} の {e.lineno} 行: {e.msg}"
        elif rel.endswith(".sh"):
            r = subprocess.run(["bash", "-n"], input=new, capture_output=True, text=True)
            if r.returncode != 0:
                why = f"{rel}: bash -n が通らない"
        elif rel.endswith(".json"):
            try:
                json.loads(new)
            except ValueError as e:
                why = f"{rel}: JSON として読めない（{e}）"
        elif rel.endswith((".yml", ".yaml")) and yaml is not None:
            try:
                yaml.safe_load(new)
            except yaml.YAMLError as e:
                why = f"{rel}: YAML として読めない（{str(e).splitlines()[0]}）"
        elif rel.endswith((".js", ".html")) and js is not None and not _checks_brackets(b.tests, check):
            find = (lambda s: b.js(js, s)) if rel.endswith(".js") else (lambda s: _html_script_bad(b, js, s))
            bad = find(new)
            if bad and not was_bad.setdefault(rel, find(text)):
                why = f"{rel}: {bad}"
        elif rel.endswith(".service"):
            line = _unit_bad_line(new)
            if line and not _unit_bad_line(text):
                why = f"{rel} の {line} 行: 節（[...]）でも「名前=値」でもない"
        if why:
            out.append(f"{label}: 当てると読めない（{why}）")
    return out


#: 文法を見る種類（`syntax_errors()`）。 ほかの種類は決まった文法が無いので見ない
SYNTAX_KINDS = (".py", ".sh", ".json", ".yml", ".yaml", ".js", ".html", ".service")


def _checks_brackets(tests: tuple, check: str) -> bool:
    """行の試験が**すべて**括弧の確かめの試験（クラスかその中の試験）か（#206 の 5-a）。

    1 つでもほかの試験（括弧の確かめのクラスを含むモジュール・パッケージの名前も、 ほかの試験を流すので
    ほかの試験に数える）があれば、 括弧を見る。"""
    names = check.split()
    return bool(names) and all(any(c == n or c.startswith(n + ".") for n in tests) for c in names)


def _bracket_module(root: Path, b: "Brackets | None"):
    """括弧の確かめを持つ試験のモジュール（写しの中のもの）。 無ければ None。"""
    if b is None:
        return None
    path = root / b.where
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_brackets_for_mutation", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _yaml():
    """PyYAML。 入っていなければ None（そのときは `.yml` を見ない）。"""
    try:
        import yaml
    except ImportError:
        return None
    return yaml


def _html_script_bad(b: Brackets, js, html: str) -> "str | None":
    """画面の中の script（`src=` の無いもの）で、 括弧が対応していない最初のもの。"""
    for n, m in enumerate(b.scripts(js).finditer(html), 1):
        bad = b.js(js, m.group(1))
        if bad:
            return f"{n} 番目の script（{html[:m.start()].count(chr(10)) + 1} 行目から）: {bad}"
    return None


def _unit_bad_line(text: str) -> "int | None":
    """systemd の単位で、 空行・注釈・節（[...]）・「名前=値」（と \\ で続く行）のどれでもない最初の行。"""
    cont = False
    for i, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if cont:
            cont = s.endswith("\\")
            continue
        if not s or s[0] in "#;" or re.fullmatch(r"\[[^\]]+\]", s):
            continue
        if re.match(r"[A-Za-z][A-Za-z0-9]*\s*=", s):
            cont = s.endswith("\\")
            continue
        return i
    return None


def syntax_notes(table: Table, root: Path) -> "list[str]":
    """文法の確かめで、 見なかった・一部だけ見た種類を言う（黙って見ないことにしない）。"""
    rels = [rel for _label, rel, *_rest in table.rows]
    b = table.brackets
    notes = []
    web = [r for r in rels if r.endswith((".js", ".html"))]
    if web:
        if b is None:
            notes.append(f"画面の script と .js（{len(web)} 行）は見ない（括弧の確かめを持たない）")
        elif _bracket_module(root, b) is None:
            notes.append(f"画面の script と .js（{len(web)} 行）は見ない（括弧の確かめ {b.where} が見つからない）")
        else:
            notes.append(f"画面の script と .js（{len(web)} 行）は括弧の対応だけを見る"
                         "（JS を動かすものが無いので、 構文全部は見ない）")
            kept = sum(1 for _l, r, _b, _a, c in table.rows
                       if r.endswith((".js", ".html")) and _checks_brackets(b.tests, c))
            if kept:
                notes.append(f"括弧の対応そのものを確かめる試験（{', '.join(b.tests)}）だけと組んだ {kept} 行は、"
                             "わざと括弧を崩すので括弧を見ない")
    yml = [r for r in rels if r.endswith((".yml", ".yaml"))]
    if yml and _yaml() is None:
        notes.append(f".yml（{len(yml)} 行）は見ない（PyYAML が入っていない）")
    other = [r for r in rels if not r.endswith(SYNTAX_KINDS)]
    if other:
        names = ", ".join(sorted({Path(r).name for r in other}))
        notes.append(f"決まった文法が無いので見ない: {names}（{len(other)} 行）")
    return notes


# ---------------------------------------------------------------- 写し
def copy_repo(table: Table, dst: Path) -> None:
    """壊すための写しを作る。 **git が管理しているファイルと、 まだ追加していない新しいファイル（無視の設定に
    当たらないもの）だけを写し、 写しも git にする。**

    前は名前で除いていた。 名前は場所を問わず当たるので、 管理している `data/README.md` や `scripts/demo/` の
    道具まで抜け、 `.git` も無いので git を使う検査が写しの中で壊す前から落ちていた（その検査を使う変異は、
    守りを見ているかに関係なく「落ちた」と数えられていた）。 git の一覧なら CI の取り出しと同じ中身になり、
    手元にある版の管理の外の大きなもの（データ・学習の結果・モデル・.venv）も写さない。 git で読めないときは、
    Core が決めた除き方（`Table.fallback_ignore`）で写す。
    """
    root = table.root
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, check=True, env=git_free_env()).stdout
    except (OSError, subprocess.CalledProcessError):
        shutil.copytree(root, dst, ignore=shutil.ignore_patterns(*table.fallback_ignore))
        return
    for rel in out.decode("utf-8").split("\0"):
        f = root / rel
        if not rel or not f.is_file():
            continue                             # 消したが git にまだ残っているもの
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst / rel)
    # `git ls-files` を使う検査があるので、 写しも git として読めるようにする
    # （元の .git は worktree だとファイルなので、 そのままでは写せない）
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"]):
        subprocess.run(cmd, cwd=str(dst), check=False, capture_output=True, env=git_free_env())


# ---------------------------------------------------------------- 分けて流す
def parse_part(argv: "list[str]") -> "tuple[int, int]":
    """`--part K/N`（表を N に分けた K 番目だけを流す）。 渡さなければ全部（1/1）。

    変異の job が時間の上限（15 分）を超えるようになったので、 上限を上げずに分けて回す。 どの行が K 番目に
    入るかは `plan_parts`。 分からない引数は、 何も流さずに断る（終了コード 2）。
    """
    if not argv:
        return 1, 1
    spec = None
    if len(argv) == 2 and argv[0] == "--part":
        spec = argv[1]
    elif len(argv) == 1 and argv[0].startswith("--part="):
        spec = argv[0][len("--part="):]
    m = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", spec or "")
    if not m or int(m[1]) > int(m[2]):
        print("使い方: python scripts/ci/mutation_check.py [--part K/N]（表を N に分けた K 番目。 1 ≦ K ≦ N）",
              file=sys.stderr)
        raise SystemExit(2)
    return int(m[1]), int(m[2])


#: 検査 1 つを流すのにかかる秒の下限（0 秒と数えると、 その検査の行を 1 つの部分へ寄せてしまう）
MIN_SECONDS = 0.1

#: 秒の表で使う値の上限（変異の job の上限は 15 分。 これを超える値は形の違う値として外す。 極端に大きい値で
#: 見積もりの足し算が溢れ、 分け方が例外で止まらないように）
MAX_SECONDS = 3600.0

#: 部分の見積もりで、 壊す前の確かめに数える重み（まとまりごとに、 検査の秒の何回分か）。 確かめは部分の検査を
#: まとめて 1 回流すので、 秒の表の値（行 1 つを流した秒）の和より短い。 2 つの Core の正本の検査の記録で、 実際は
#: 見積もり（重み 1）の 0.29〜0.77 倍、 中ほどが約 0.45 だった（#505）。 1 と数えると、 確かめる検査の多い部分を
#: 重く見積もり、 行を少なく置いて、 部分の時間がそろわない
BASELINE_SHARE = 0.45

#: `main` が出す、 行ごとの結果の行。 秒の表を作る道具（`seconds_main`）が読む。 説明に ` → ` が入ることが
#: あるので、 説明の側を長く取る（検査の名前には入らない）。 前の PDM の記録の「検査を読み込めずに」も読む
ROW_LINE = re.compile(r"^  (?:OK |NG ) (?P<label>.+) → (?P<test>.+?) "
                      r"は(?:落ちた|\*\*通ってしまった\*\*|\*\*(?:検査|試験)を読み込めずに落ちた\*\*)"
                      r"（(?P<secs>[0-9]+(?:\.[0-9]+)?) 秒）$")


def load_seconds(path: Path) -> "dict[str, float]":
    """秒の表（検査 → 行 1 つの秒）。 読めなければ空。 形の違う値（数でない・負・上限を超える）は外す。

    読めない・形の違う値は使わない（表に無い検査と同じく、 ほかの検査の中央値で数える。 部分の時間が
    そろわなくなるだけで、 どの行も 1 度ずつ流す）。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: "dict[str, float]" = {}
    for k, v in data.items():
        if not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        try:
            x = float(v)
        except OverflowError:                   # float にできないほど大きい整数
            continue
        if 0 <= x <= MAX_SECONDS:               # NaN と無限もここで外れる
            out[k] = x
    return out


def plan_parts(parts: int, rows, secs: "dict[str, float]") -> "list[list[int]]":
    """表の行の番号を parts に分ける。 どの行もちょうど 1 つの部分に入り、 部分の中は表の並びのまま。

    ・同じ検査の行は、 なるべく同じ部分に置く。 壊す前の確かめ（`baseline`）は、 部分の行が使う検査を
      1 度ずつ流すので、 同じ検査の行が部分に散ると、 その検査を部分の数だけ流す（番号の余りで分けていた
      ときは、 確かめだけで 1 つの部分に 1〜3 分かかっていた）
    ・部分ごとの見積もり（行の秒 + 確かめの秒）がそろうように、 重いまとまりから順に、 いちばん軽い部分へ
      置く（同じ重さなら表の前のもの・番号の小さい部分から）。 1 つの部分の目安を超えるまとまりは、 目安に
      収まる数の片に分ける（片ごとに確かめが要る）。 確かめの秒は、 片ごとに検査の秒の `BASELINE_SHARE` 回分
    ・secs は検査ごとの秒。 表に無い検査は、 secs の値の中央値で数える
    """
    if parts == 1:
        return [list(range(len(rows)))]
    usual = statistics.median(secs.values()) if secs else 1.0
    groups: "dict[str, list[int]]" = {}
    for i, (*_, test) in enumerate(rows):
        groups.setdefault(test, []).append(i)
    cost = {t: max(secs.get(t, usual), MIN_SECONDS) for t in groups}
    target = sum((len(ix) + BASELINE_SHARE) * cost[t] for t, ix in groups.items()) / parts
    pieces: "list[tuple[float, list[int]]]" = []
    for t, ix in groups.items():
        c, n = cost[t], len(ix)
        k = n if c >= target else max(1, min(n, math.ceil(n * c / (target - BASELINE_SHARE * c))))
        for j in range(k):
            piece = ix[j * n // k:(j + 1) * n // k]
            pieces.append(((len(piece) + BASELINE_SHARE) * c, piece))
    pieces.sort(key=lambda p: (-p[0], p[1][0]))
    load = [0.0] * parts
    out: "list[list[int]]" = [[] for _ in range(parts)]
    for c, piece in pieces:
        k = min(range(parts), key=lambda j: (load[j], j))
        load[k] += c
        out[k].extend(piece)
    return [sorted(p) for p in out]


def plan_of(table: Table, parts: int) -> "list[list[int]]":
    """表を parts に分けた行の番号（秒は Core の秒の表）。"""
    return plan_parts(parts, table.rows, load_seconds(table.seconds))


def rows_of(table: Table, part: int, parts: int) -> list:
    """表を parts に分けた part 番目の行（表の並びのまま）。 分け方は `plan_parts`。"""
    return [table.rows[i] for i in plan_of(table, parts)[part - 1]]


# ---------------------------------------------------------------- 壊す前の確かめ
def baseline(src: Path, rows, limit: float = ROW_TIMEOUT) -> "tuple[list[str], list[str]]":
    """壊す前の写しで、 行が使う検査がすべて通るかを確かめる。 `(通らないもの, 時間で止めたもの)` を返す。

    **変異の確かめは「落ちた」を、 守りが効いた印と数える。** 壊す前から落ちる検査（依存の入れ忘れで読み込め
    ない・写しに無いファイルを読む など）があると、 その検査を使う変異がすべて「守りが効いた」に数えられ、
    何も確かめないまま緑になる。 CI では別の job で回すので、 ほかの段で入れたものに頼れない。

    まとめて 1 回回す（1 つずつ回すと CI で 2 分ほど延びる）。 落ちたか時間で止めたときだけ 1 つずつ回して、 どれが
    落ちたか・止まったかを示す。 **検査 1 つ（`script:` の検査も）は limit 秒で、 まとめて流す 1 回は、 limit を検査の
    数だけ足した秒で止める**（1 つずつ流すより厳しくしない。 #475）。 時間で止めた検査は、 通ることを確かめていない
    ので、 壊す前から落ちる検査と分けて返す（どちらがあっても、 壊さずに止める）。 まとめて流すと落ちて 1 つずつなら
    通ったときは、 まとめた実行で落ちた試験（`failed_tests()`）を名指しする（揺らぎの試験を特定し、 流し直しの根拠に
    する。 合否は変えない。 #388）。
    """
    checks = sorted({check for *_, check in rows})
    units = [c for c in checks if not c.startswith("script:")]
    scripts = [c for c in checks if c.startswith("script:")]
    bad: "list[str]" = []
    stopped: "list[str]" = []

    def one(c: str) -> None:
        spent: "list[dict]" = []
        ok, tail = run(src, c, limit, spent=spent)
        # 機械が混んでいる間に延ばした上限で止めたときは、 延ばした倍と根拠も出す（#607）
        if tail.startswith(STOPPED):
            stopped.append(f"{c}: 壊す前の確かめで {_allowed(limit, spent):g} 秒を過ぎたので止めた{_words(spent)}\n"
                           + "\n".join(tail.splitlines()[1:]))
        elif not ok:
            bad.append(f"{c}: 壊す前から落ちる\n" + tail)

    if units:
        together: "list[str]" = []
        spent_together: "list[dict]" = []
        detail: dict = {}
        ok, tail = run(src, " ".join(units), limit * len(units), together, spent_together, detail)
        if not ok:
            for c in units:
                one(c)
            if not bad and not stopped and tail.startswith(STOPPED):
                stopped.append(f"まとめて回すと {_allowed(limit * len(units), spent_together):g} 秒を過ぎて止まった"
                               f"{_words(spent_together)}（1 つずつなら通る。 テスト同士の混ざり方を見てください）")
            elif not bad and not stopped:
                bad.append("まとめて回すと落ちる（1 つずつなら通る。 テスト同士の混ざり方を見てください）"
                           + _failed_together(together) + _together_detail(detail))
    for c in scripts:
        one(c)
    return bad, stopped


def _allowed(limit: float, spent: "list[dict]") -> float:
    """run が待った上限（機械が混んでいる間は延ばした秒。 #607）。 記録が無ければ limit。"""
    return round(spent[-1]["allowed"], 1) if spent else limit


def _words(spent: "list[dict]") -> str:
    """run が上限を延ばしたときの、 倍と根拠の文（`stretch_words`）。 延ばしていなければ空。"""
    return stretch_words(spent[-1]) if spent else ""


def _failed_together(names: "list[str]") -> str:
    """まとめて流すと落ちて 1 つずつなら通ったときに足す文（#388）。 名前は、 次の行から 1 行に 1 つ。"""
    if not names:
        return "。 まとめた実行の出力に、 落ちた試験の行（FAIL:・ERROR:）が無い"
    return f"。 まとめた実行で落ちた試験（{len(names)} 件）:\n" + "\n".join(names)


def _together_detail(detail: dict) -> str:
    """まとめて流すと落ちて 1 つずつなら通ったときに足す、 まとめた実行の終了コードと、 落ちた試験ごとの落ちた所の文
    （#625。 `failure_places()`。 試験の中の値と文は出さない）。 次の行から 1 行に 1 つ。"""
    if not detail:
        return ""
    return (f"\nまとめた実行の終了コード {detail.get('returncode')}。 落ちた所（試験の中の値と文は出さない。 手元の道は記号）:"
            + "".join("\n" + p for p in detail.get("places") or ["（落ちた試験の行が無い）"]))


#: 時間のかかった行を、 遅い順に何件まで出すか
SLOWEST = 10


def report_seconds(timed: "list[tuple[float, str, str]]", base_secs: float) -> None:
    """行ごとにかかった秒の合計と、 遅い順の上位を出す。

    重い行や、 特定の検査のやり方に寄った行を見つけ、 照らす範囲を狭める・移すときの効き目を測るため。
    出すだけで、 合否は変えない。 行の頭は、 正本の検査の道具が試験の件数として数える形（`Ran N tests`・
    `OK (`・`FAILED (`）にしない。
    """
    if not timed:
        return
    total = sum(secs for secs, _, _ in timed)
    print(f"\n行ごとの時間: {len(timed)} 件で計 {total:.1f} 秒（壊す前の確かめ {base_secs:.1f} 秒）")
    print(f"時間のかかった行（遅い順に上位 {min(SLOWEST, len(timed))} 件）:")
    for secs, label, check in sorted(timed, key=lambda t: t[0], reverse=True)[:SLOWEST]:
        print(f"  {secs:7.1f} 秒  {label} → {check}")


# ---------------------------------------------------------------- 入口
def main(argv: "list[str] | None", table: Table) -> int:
    """変異の確かめを流す（各 Core の `mutation_check.py` が呼ぶ）。 終了コードは 0（合格）・1（守りの不合格）・
    2（引数と表の設定の誤り）・`STOPPED_EXIT`（時間で止めた行か検査があり、 守りの不合格は無い）。

    外から止められた（SIGTERM・SIGHUP）ときも、 流している検査の処理の組を止め、 写しを元へ戻して一時のフォルダを
    消してから終わる（終了コードは 128 + 合図の番号。 検査は自分の処理の組で流すので、 流す人〔job の段・正本の検査の
    道具〕がこの道具の組を止めても、 検査の組には届かない。 #475）。
    """
    with _exit_on_signals():
        return _main(argv, table)


def _exit_on_signals():
    """main の間だけ、 SIGTERM・SIGHUP を SystemExit にする（finally で検査の組を止めて片付ける）。 終われば元に戻す。"""
    if threading.current_thread() is not threading.main_thread():
        return contextlib.nullcontext()           # 合図の扱いを変えられるのは主の thread だけ
    return _signal_handlers()


@contextlib.contextmanager
def _signal_handlers():
    old = {s: signal.signal(s, _exit_on_signal) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


def _exit_on_signal(signum, _frame) -> None:
    raise SystemExit(128 + signum)


def _say(text: str = "") -> None:
    """1 行出して、 その場で書き出す（#475。 溜めると、 job が上限で止められたときに、 どこで時間を使ったかが消える）。"""
    print(text, flush=True)


def _main(argv: "list[str] | None", table: Table) -> int:
    part, parts = parse_part(argv or [])
    limit = table.row_timeout
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not 0 < limit < math.inf:
        print("表の行の上限（Table.row_timeout）は、 0 より大きい有限の秒の数にしてください", file=sys.stderr)
        return 2
    rows = rows_of(table, part, parts)
    failures: "list[str]" = []
    stopped: "list[str]" = []
    timed: "list[tuple[float, str, str]]" = []
    stretched: "list[str]" = []
    base_secs = 0.0
    if os.environ.get(LOAD_ENV):
        _say(f"行 1 つの上限: {limit:g} 秒（機械が混んでいる間は、 正本の検査の道具の測りで {STRETCH_MAX:g} 倍まで延ばす。 #607）")
    with tempfile.TemporaryDirectory(prefix="mirume_mut_") as td:
        src = Path(td) / "repo"
        t0 = time.monotonic()
        copy_repo(table, src)
        _say(f"準備: 写しを作った（{time.monotonic() - t0:.1f} 秒）")
        # 当てると読めなくなる変異は、 試験が守りを確かめたことにならない（読み込みの失敗で落ちて「落ちた」と
        # 数える）。 壊す前に、 表の誤りとして止める。 見るのは、 この部分の行だけ（分けた部分を合わせると、 表の
        # 行をちょうど 1 度ずつ見る。 前は部分ごとに表の全部を見て、 両 Core で 1 つの部分に 15 秒ほど使っていた。 #475）
        mine = table._replace(rows=tuple(rows))
        t0 = time.monotonic()
        broken = syntax_errors(mine, src)
        _say(f"準備: 文法の確かめ（{len(rows)} 行。 {time.monotonic() - t0:.1f} 秒）")
        if broken:
            _say(f"NG: 当てると読めなくなる変異があります（{len(broken)} 件）。 表の置き換える先を直してください")
            for b in broken:
                _say("  " + b)
            return 1
        for note in syntax_notes(mine, src):
            _say(f"文法の確かめ: {note}")

        # 壊す前に、 行が使う検査が通ること。 通らないか時間で止めたら、 壊さずに止める
        checks = len({c for *_, c in rows})
        _say(f"準備: 壊す前の確かめ（{checks} 個の検査）を流します")
        t0 = time.monotonic()
        bad, halted = baseline(src, rows, limit)
        base_secs = time.monotonic() - t0
        _say(f"準備: 壊す前の確かめ（{base_secs:.1f} 秒）")
        if halted:
            _say(f"時間で止めた: 壊す前の確かめで {len(halted)} 件（通ることを確かめていない。 守りの不合格とは別に数える）")
            for b in halted:
                _say("  " + b.replace("\n", "\n      | "))
        if bad:
            _say(f"NG: 壊す前から落ちる検査があります（{len(bad)} 件）。 依存の入れ忘れか、 テストの不具合です")
            for b in bad:
                _say("  " + b.replace("\n", "\n      | "))
            return 1
        if halted:
            _say("\n合格にしません: 壊す前の確かめを時間で止めたので、 守りを壊して確かめていない")
            return STOPPED_EXIT
        if parts > 1:
            _say(f"表を {parts} に分けた {part} 番目の {len(rows)} 件（全部で {len(table.rows)} 件）を流します")
            missing = sorted({c for *_, c in rows} - set(load_seconds(table.seconds)))
            if missing:
                # 分け方だけに効く（どの行も流す）。 増えたら秒の表を作り直す
                _say(f"秒の表に無い検査: {len(missing)} 個（ほかの検査の中央値で数えて分けた。 "
                     "作り直しは python scripts/ci/mutation_engine.py seconds <記録>...）")
        _say(f"壊す前の確かめ: 表が使う {checks} 個の検査はすべて通った")

        for label, rel, before, after, check in rows:
            target = src / rel
            if not target.is_file():
                failures.append(f"{label}: {rel} が無い")
                continue
            original = target.read_text(encoding="utf-8")
            if before not in original:
                failures.append(f"{label}: 壊す対象が見つからない（{rel} の書き方が変わった？）")
                continue
            target.write_text(original.replace(before, after, 1), encoding="utf-8")
            t0 = time.monotonic()
            spent: "list[dict]" = []
            try:
                passed, tail = run(src, check, limit, spent=spent)
            finally:
                target.write_text(original, encoding="utf-8")
            secs = time.monotonic() - t0
            timed.append((secs, label, check))
            # 機械が混んでいる間は、 行の上限を延ばして待った（#607）。 延ばした倍と根拠を、 止めた行と、 延ばす前の
            # 上限を超えて流した行に出す（合否は変えない）
            words = _words(spent)
            if tail.startswith(STOPPED):
                # **時間で止めた行は、 守りを確かめていない。** 落ちた（捉えた）とも通ってしまった（捉えなかった）とも
                # 数えず、 分けて数えて、 合格にしない。 残りの行は流す
                stopped.append(f"{label}: {check} は {_allowed(limit, spent):g} 秒を過ぎたので止めた{words}"
                               "（守りを確かめていない）")
                _say(f"  TO  {label} → {check} は**時間で止めた**（{secs:.1f} 秒。 行 1 つの上限 {limit:g} 秒）")
                if words:
                    _say(f"        {words}")
                for ln in tail.splitlines()[1:]:
                    _say(f"        | {ln}")
                # 止めた検査が後片付けをせずに残した物で、 次の行の検査が落ちて「捉えた」と数えないよう、 写しを作り直す
                t0 = time.monotonic()
                shutil.rmtree(src)
                copy_repo(table, src)
                _say(f"        （写しを作り直した: {time.monotonic() - t0:.1f} 秒）")
                continue
            # 試験を読み込めずに落ちたもの（流し手が結果を書けずに止まったものも）は、 守りを確かめたことにならない
            loaded = not tail.startswith(LOAD_FAILED)
            mark = "OK " if (not passed and loaded) else "NG "
            said = "**通ってしまった**" if passed else "落ちた" if loaded else "**試験を読み込めずに落ちた**"
            _say(f"  {mark} {label} → {check} は{said}（{secs:.1f} 秒）")
            if words and spent[-1]["over_base"]:
                stretched.append(label)
                _say(f"        行 1 つの上限 {limit:g} 秒を超えて流した{words}")
            if not passed and not loaded:
                failures.append(f"{label}: {check} は試験を読み込めずに落ちた（試験が始まる前か、 流し手が結果を"
                                "書けずに止まったので、 この守りを検証していない。 置き換える先を、 読み込める形に"
                                "してください）")
                for ln in tail.splitlines():
                    _say(f"        | {ln}")
            if passed:
                failures.append(f"{label}: {check} が落ちなかった（この守りを検証していない）")
                # **何が起きたのかを出す。** 手元で再現しない（CI でだけ通る）ときに、 これが無いと追いようがない
                for ln in tail.splitlines():
                    _say(f"        | {ln}")

    report_seconds(timed, base_secs)
    if stretched:
        print(f"\n機械の混み具合で行の上限を延ばして流した行: {len(stretched)} 件（延ばす前の上限 {limit:g} 秒を超えた。"
              " 合否は変えない。 #607）")
    if stopped:
        print(f"\n時間で止めた: {len(stopped)} 件（行 1 つの上限 {limit:g} 秒。 守りを確かめていない。 守りの不合格とは"
              "別に数える）")
        for s in stopped:
            print(f"  {s}")
    if failures:
        print(f"\nNG: {len(failures)} 件")
        for f in failures:
            print(f"  {f}")
        return 1
    if stopped:
        print(f"\n合格にしません: 時間で止めた行が {len(stopped)} 件あり、 その守りを確かめていない（守りの不合格は 0 件）")
        return STOPPED_EXIT
    if parts > 1:
        # 分けて流したときは、 その部分だけと分かる言い方にする（ほかの部分は別の job が流す）
        print(f"\nOK: 表を {parts} に分けた {part} 番目（{len(rows)} 件）の守りについて、 壊すとテストが落ちます"
              f"（ほかの部分は別に流す）")
    else:
        print("\nOK: すべての守りについて、 壊すとテストが落ちます")
    return 0


# ---------------------------------------------------------------- 秒の表を作る道具
def seconds_of(texts: "list[str]") -> "tuple[dict[str, float], int]":
    """記録の文から、 検査ごとの行 1 つの平均の秒と、 読んだ結果の行の数。"""
    got: "dict[str, list[float]]" = {}
    for text in texts:
        for ln in text.splitlines():
            m = ROW_LINE.match(ln)
            if m:
                got.setdefault(m["test"], []).append(float(m["secs"]))
    table = {t: round(sum(v) / len(v), 2) for t, v in got.items()}
    return table, sum(len(v) for v in got.values())


def seconds_main(argv: "list[str]", out: "Path | None" = None) -> int:
    """秒の表を作り直す。 `[--out <道>] <変異の job の記録>...`（既定の書き先は、 この file と並ぶ `SECONDS_NAME`）。

    記録は、 正本の検査の道具（`run_required_verification.py`）が終わりに出す「段ごとの記録」の場所の
    `*mutation*/` の下のファイル（`mutation_check.py` の出力でもよい）。 行ごとの結果の行
    （`  OK  <説明> → <検査> は落ちた（<秒> 秒）`）を読み、 検査ごとに行 1 つの平均の秒を書く。 表のすべての部分の
    記録を渡す（渡さなかった部分の検査は表から落ち、 ほかの検査の中央値で数える）。 結果の行が 1 つも無いときは、
    書かずに断る（終了コード 2）。
    """
    args = list(argv)
    out = out or HERE / SECONDS_NAME
    if args[:1] == ["--out"]:
        if len(args) < 2:
            args = []
        else:
            out, args = Path(args[1]), args[2:]
    if not args or any(a.startswith("-") for a in args):
        print("使い方: python scripts/ci/mutation_engine.py seconds [--out <道>] <変異の job の記録>...",
              file=sys.stderr)
        return 2
    texts = [Path(a).read_text(encoding="utf-8", errors="replace") for a in args]
    table, n = seconds_of(texts)
    if not table:
        print("記録に、 行ごとの結果の行がありません（書きませんでした）", file=sys.stderr)
        return 2
    out.write_text(json.dumps(table, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"検査 {len(table)} 個（結果の行 {n} 件）の秒を書きました: {out.name}")
    return 0


# ---------------------------------------------------------------- workflow の照らし（各 Core の試験が使う）
def workflow_parts(wf: str) -> "list[tuple[int, int]]":
    """workflow の中で変異の道具（`mutation_check.py`）を流す行の (K, N)。 `--part K/N` か `--part=K/N` だけを受ける。

    分けない・ほかの引数が付く・数でない書き方は、 何を流すか確かめられないので ValueError（すり抜けさせない）。
    `python3` や前の書き方は問わない。 注釈の行は見ない。
    """
    out = []
    for ln in wf.splitlines():
        s = ln.strip()
        if "mutation_check.py" not in s or s.startswith("#"):
            continue
        args = shlex.split(s.split("mutation_check.py", 1)[1])
        spec = (args[1] if len(args) == 2 and args[0] == "--part"
                else args[0][len("--part="):] if len(args) == 1 and args[0].startswith("--part=") else None)
        m = re.fullmatch(r"([0-9]+)/([0-9]+)", spec or "")
        if m is None:
            raise ValueError(f"変異の道具の流し方が分からない（--part K/N で 1 つの部分を流す）: {s}")
        out.append((int(m[1]), int(m[2])))
    return out


#: jobs の節の頭（行の終わりの注釈を許す）と、 2 文字下げの job の名前（引用符を許す）
_JOBS_HEAD = re.compile(r"^jobs:[ \t]*(?:#.*)?$", re.M)
_JOB_NAME = re.compile(r"""^  (["']?)([A-Za-z0-9_-]+)\1:[ \t]*(?:#.*)?$""")


def _lf(wf: str) -> str:
    return wf.replace("\r\n", "\n").replace("\r", "\n")


def _code_lines(text: str) -> "list[str]":
    """注釈と空行を除いた行。"""
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def workflow_jobs(wf: str) -> "dict[str, str]":
    """workflow の job の名前と、 その中身の文（2 文字下げの名前から次の job まで。 jobs の節の後の上位の鍵で終わる）。

    改行（CRLF）・jobs の行の注釈・引用符つきの job の名前も読む。 読めない書き方は `workflow_problems` が、 流す行の数と
    読めた job の数の食い違いとして止める（読めないときに黙って通さない。 #208 の Reviewer B の MAJOR-1）。
    """
    wf = _lf(wf)
    head = _JOBS_HEAD.search(wf)
    out: "dict[str, str]" = {}
    if head is None:
        return out
    name = None
    for ln in wf[head.end():].split("\n"):
        if ln and not ln[0].isspace() and not ln.startswith("#"):
            break                                    # jobs の節の外（次の上位の鍵）
        m = _JOB_NAME.match(ln)
        if m:
            name = m[2]
            out[name] = ""
        elif name is not None:
            out[name] += ln + "\n"
    return out


def workflow_problems(wf: str) -> "list[str]":
    """workflow の変異の job の形の問題。 無ければ空。

    ・変異の道具を流し、 分け方（N）がそろい、 部分（K）が 1〜N まで漏れなく並ぶ
    ・分けた job は、 部分の番号のほかは同じ中身（if・continue-on-error・timeout-minutes・段。 片方だけ緩めると、
      その部分の行の確かめ方が変わる）。 job の中の注釈と空行は見ない。 if と timeout-minutes がある
    """
    try:
        calls = workflow_parts(wf)
    except ValueError as e:
        return [str(e)]
    if not calls:
        return ["workflow が変異の道具を流していない"]
    out = []
    ns = {n for _k, n in calls}
    if len(ns) != 1:
        out.append(f"分け方（N）がそろっていない: {sorted(ns)}")
    elif sorted(k for k, _n in calls) != list(range(1, calls[0][1] + 1)):
        out.append("部分（K）が 1〜N まで漏れなく並んでいない")
    jobs = {k: v for k, v in workflow_jobs(wf).items() if any("mutation_check.py" in ln for ln in _code_lines(v))}
    if len(jobs) != len(calls):
        # 読めない書き方の workflow で、 job をそろえる照らしを黙って飛ばさない
        out.append(f"変異の job を読めない（変異の道具を流す行 {len(calls)} に対し、 読めた変異の job {len(jobs)}）")
    norm = {re.sub(r"[0-9]+/[0-9]+", "K/N", "\n".join(_code_lines(v))) for v in jobs.values()}
    if len(norm) > 1:
        out.append("分けた変異の job の中身が、 部分の番号のほかで違う")
    for key in ("if:", "timeout-minutes:"):
        if any(key not in v for v in norm):
            out.append(f"変異の job に {key} が無い")
    return out


# ---------------------------------------------------------------- 仕組み自身を壊す行
#: 仕組み自身を壊す行（壊す先はこの file、 照らすのは共通の試験 `scripts/ci/test_mutation_engine.py`）。
#: 正本の CI の job が `python scripts/ci/mutation_engine.py self` で流す（#406。 Core は仕組みを写さず正本から読むので、
#: Core の変異の job では当てる先が無い。 Core の表〔`Table.rows`〕には足さない）。
#: 共通の試験が、 どの行も壊す先を見つけ、 当てても読め、 照らす試験があることも確かめる。 前は各 Core が同じ行を
#: 自分の写しに向けて持っていた（PDM 44 行・撮像側 57 行）。
_T = ENGINE_TESTS
ENGINE_MUTATIONS = (
    # ---- workflow の照らし（#208 の Reviewer B の MAJOR-1）
    ("変異の仕組み: workflow の変異の job を読めないときに、 job をそろえる照らしを黙って飛ばす",
     ENGINE_FILE, "    if len(jobs) != len(calls):\n", "    if False:\n",
     f"{_T}.WorkflowTest.test_jobs_that_cannot_be_read_are_a_problem"),
    ("変異の仕組み: workflow の CRLF の改行で job を読めない",
     ENGINE_FILE, "    wf = _lf(wf)\n    head = _JOBS_HEAD.search(wf)\n", "    head = _JOBS_HEAD.search(wf)\n",
     f"{_T}.WorkflowTest.test_other_ways_to_write_the_jobs_are_still_checked"),
    ("変異の仕組み: 引用符つきの job の名前を読めない",
     ENGINE_FILE, """_JOB_NAME = re.compile(r\"\"\"^  (["']?)([A-Za-z0-9_-]+)\\1:[ \\t]*(?:#.*)?$\"\"\")\n""",
     """_JOB_NAME = re.compile(r"^  ()([A-Za-z0-9_-]+):[ \\t]*(?:#.*)?$")\n""",
     f"{_T}.WorkflowTest.test_other_ways_to_write_the_jobs_are_still_checked"),
    # ---- 壊す前の確かめと、 行ごとの秒
    ("変異の仕組み: 壊す前の確かめをしない（入れ忘れた依存で落ちる検査を、 守りが効いたと数える）",
     ENGINE_FILE, "        bad, halted = baseline(src, rows, limit)\n", "        bad, halted = [], []\n",
     f"{_T}.BaselineTest.test_a_check_that_fails_before_breaking_stops_the_run"),
    ("変異の仕組み: まとめて回して落ちたときに、 1 つずつ回して落ちた検査を言わない",
     ENGINE_FILE, '            bad.append(f"{c}: 壊す前から落ちる\\n" + tail)\n', "            pass\n",
     f"{_T}.BaselineTest.test_a_check_that_fails_before_breaking_stops_the_run"),
    ("変異の仕組み: script: の検査の、 壊す前の確かめをしない",
     ENGINE_FILE, "    for c in scripts:\n        one(c)\n", "    for c in ():\n        one(c)\n",
     f"{_T}.BaselineTest.test_a_script_check_that_fails_before_breaking_stops_the_run"),
    ("変異の仕組み: 行ごとにかかった秒を出さない（重い行を見つけられない）",
     ENGINE_FILE, '            _say(f"  {mark} {label} → {check} は{said}（{secs:.1f} 秒）")\n',
     '            _say(f"  {mark} {label} → {check} は{said}")\n',
     f"{_T}.RowSecondsTest.test_each_row_says_its_seconds_and_the_total"),
    ("変異の仕組み: 時間のかかった行を遅い順に並べない（速い行が上に出る）",
     ENGINE_FILE, "    for secs, label, check in sorted(timed, key=lambda t: t[0], reverse=True)[:SLOWEST]:\n",
     "    for secs, label, check in sorted(timed, key=lambda t: t[0])[:SLOWEST]:\n",
     f"{_T}.RowSecondsTest.test_the_slowest_rows_come_first_up_to_the_limit"),
    ("変異の仕組み: 行ごとの時間の合計と上位を出さない",
     ENGINE_FILE, "    report_seconds(timed, base_secs)\n", "",
     f"{_T}.RowSecondsTest.test_each_row_says_its_seconds_and_the_total"),
    # ---- 行を流す
    ("変異の仕組み: 通ってしまった行を失敗に数えない",
     ENGINE_FILE, '                failures.append(f"{label}: {check} が落ちなかった（この守りを検証していない）")\n',
     "                pass\n",
     f"{_T}.BaselineTest.test_a_row_that_passes_fails_and_says_what_happened"),
    ("変異の仕組み: 通ってしまった行で、 何が起きたのか（出力の末尾）を出さない",
     ENGINE_FILE, "                # **何が起きたのかを出す。** 手元で再現しない（CI でだけ通る）ときに、 これが無いと追いようがない\n"
                  "                for ln in tail.splitlines():\n",
     "                for ln in ():\n",
     f"{_T}.BaselineTest.test_a_row_that_passes_fails_and_says_what_happened"),
    ("変異の仕組み: 壊す対象が見つからない行を、 失敗に数えない",
     ENGINE_FILE, '                failures.append(f"{label}: 壊す対象が見つからない（{rel} の書き方が変わった？）")\n',
     "                pass\n",
     f"{_T}.BaselineTest.test_a_row_whose_target_is_gone_is_a_failure"),
    ("変異の仕組み: 壊す先のファイルが無い行を、 失敗に数えない",
     ENGINE_FILE, '                failures.append(f"{label}: {rel} が無い")\n', "                pass\n",
     f"{_T}.BaselineTest.test_a_row_whose_target_is_gone_is_a_failure"),
    ("変異の仕組み: 壊した写しを、 次の行の前に元へ戻さない",
     ENGINE_FILE, "            finally:\n                target.write_text(original, encoding=\"utf-8\")\n",
     "            finally:\n                pass\n",
     f"{_T}.BaselineTest.test_each_row_starts_from_the_original"),
    ("変異の仕組み: 検査にバイトコードを書かせる（前の変異の .pyc を使って、 変異が効かない）",
     ENGINE_FILE, '    env = {**git_free_env(), "PYTHONDONTWRITEBYTECODE": "1"}\n', "    env = git_free_env()\n",
     f"{_T}.BaselineTest.test_no_bytecode_is_written"),
    ("変異の仕組み: 検査に、 流す人の環境の作業ルートとデータの起点をそのまま渡す",
     ENGINE_FILE,
     '    env.update({WORK_MARK: str(work), "MIRUME_WORK_ROOT": str(work), "MIRUME_DATA_ROOT": str(work / "data")})\n',
     "",
     f"{_T}.BaselineTest.test_each_run_gets_its_own_work_root"),
    ("変異の仕組み: 検査に渡した一時の作業ルートを、 流し終えても消さない（変異の記録が残る）",
     ENGINE_FILE, "    finally:\n        shutil.rmtree(scratch, ignore_errors=True)\n", "    finally:\n        pass\n",
     f"{_T}.BaselineTest.test_each_run_gets_its_own_work_root"),
    ("変異の仕組み: script: の .sh を bash でなく python で流す",
     ENGINE_FILE, '        cmd = ["bash", rel] if rel.endswith(".sh") else [sys.executable, rel]\n',
     "        cmd = [sys.executable, rel]\n",
     f"{_T}.BaselineTest.test_a_shell_script_check_runs_with_bash"),
    # ---- 行ごとの時間の上限（#475）
    ("変異の仕組み（#475）: 行の上限を過ぎても、 検査の処理を待ち続ける（止まった行で job が上限まで止まる）",
     ENGINE_FILE, "            proc.wait(timeout=min(left, every))\n", "            proc.wait()\n",
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    # ---- 機械が混んでいる間は行の上限を延ばす（#607）
    ("変異の仕組み（#607）: 機械が混んでいても行の上限を延ばさない（倍をいつも 1 にする）",
     ENGINE_FILE, "    rec.update(factor=max(1.0, min(cap, sum(each) / len(each))), samples=len(each), cpus=cpus,\n",
     "    rec.update(factor=1.0, samples=len(each), cpus=cpus,\n",
     f"{_T}.StretchTest.test_the_factor_is_the_mean_of_the_samples_after_the_start"),
    ("変異の仕組み（#607）: 延ばす倍を頭打ちにしない（止まった行が混んでいる間いつまでも止まらない）",
     ENGINE_FILE, "    rec.update(factor=max(1.0, min(cap, sum(each) / len(each))), samples=len(each), cpus=cpus,\n",
     "    rec.update(factor=max(1.0, sum(each) / len(each)), samples=len(each), cpus=cpus,\n",
     f"{_T}.StretchTest.test_the_factor_is_capped"),
    ("変異の仕組み（#607）: 混んでいないときも延ばす（いつも頭打ちの倍）",
     ENGINE_FILE, "    rec.update(factor=max(1.0, min(cap, sum(each) / len(each))), samples=len(each), cpus=cpus,\n",
     "    rec.update(factor=cap, samples=len(each), cpus=cpus,\n",
     f"{_T}.StretchTest.test_without_the_samples_nothing_is_stretched"),
    ("変異の仕組み（#607）: 行を始める前の測りも使う（前の混み具合で後の行の上限を延ばす）",
     ENGINE_FILE, '        rows = [r for r in doc["samples"] if float(r[0]) >= since]\n',
     '        rows = list(doc["samples"])\n',
     f"{_T}.StretchTest.test_the_factor_is_the_mean_of_the_samples_after_the_start"),
    ("変異の仕組み（#607）: 延ばした上限でなく、 書いた上限で止める",
     ENGINE_FILE, '        left = t0 + base * st["factor"] - time.monotonic()\n',
     '        left = t0 + base - time.monotonic()\n',
     f"{_T}.StretchTest.test_a_stuck_check_stops_at_the_stretched_limit"),
    ("変異の仕組み（#607）: 行の上限の記録を返さない（延ばしたことを出さない）",
     ENGINE_FILE, "                if spent is not None:\n                    spent.append(used)\n",
     "                if False:\n                    spent.append(used)\n",
     f"{_T}.StretchTest.test_a_slow_row_on_a_busy_machine_runs_on_and_is_reported"),
    ("変異の仕組み（#607）: 延ばした倍と根拠の文を出さない",
     ENGINE_FILE, '    if rec["factor"] <= 1:\n        return ""\n', '    if True:\n        return ""\n',
     f"{_T}.StretchTest.test_a_stopped_row_on_a_busy_machine_names_the_stretched_limit"),
    ("変異の仕組み（#607）: 延ばして流した行の数を、 終わりに出さない",
     ENGINE_FILE, "    if stretched:\n", "    if False:\n",
     f"{_T}.StretchTest.test_a_slow_row_on_a_busy_machine_runs_on_and_is_reported"),
    ("変異の仕組み（#475）: 時間で止めたことを印さない（流し手が結果を書けずに止まったと数える）",
     ENGINE_FILE, '    if stopped:\n        return False, "\\n".join([STOPPED] + tail)\n',
     '    if False:\n        return False, "\\n".join([STOPPED] + tail)\n',
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 時間で止めた行を、 落ちた（守りが効いた）と数える",
     ENGINE_FILE, "            if tail.startswith(STOPPED):\n                # **時間で止めた行は",
     "            if False:\n                # **時間で止めた行は",
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 時間で止めた行の後の行を流さない",
     ENGINE_FILE, '                _say(f"        （写しを作り直した: {time.monotonic() - t0:.1f} 秒）")\n                continue\n',
     '                _say(f"        （写しを作り直した: {time.monotonic() - t0:.1f} 秒）")\n                break\n',
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 時間で止めた行があっても合格にする（守りを確かめていない行を、 確かめた扱いにする）",
     ENGINE_FILE, '    if stopped:\n        print(f"\\n合格にしません: ', '    if False:\n        print(f"\\n合格にしません: ',
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 時間で止めた行を、 終わりに守りの不合格と分けて並べない",
     ENGINE_FILE, '    if stopped:\n        print(f"\\n時間で止めた: ', '    if False:\n        print(f"\\n時間で止めた: ',
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 検査を自分の処理の組で流さない（時間で止めるときに、 子の子まで止められない）",
     ENGINE_FILE, "                                        start_new_session=True)\n",
     "                                        start_new_session=False)\n",
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 処理の組でなく、 検査の処理だけを止める（子の子が残る）",
     ENGINE_FILE, "        os.killpg(pgid, sig)\n", "        os.kill(pgid, sig)\n",
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: SIGTERM で止まらない検査に SIGKILL を送らない（止まらずに残る）",
     ENGINE_FILE, "    for sig in (signal.SIGTERM, signal.SIGKILL):\n", "    for sig in (signal.SIGTERM,):\n",
     f"{_T}.StopTest.test_a_row_that_hangs_is_stopped_named_and_the_rest_run"),
    ("変異の仕組み（#475）: 時間で止めた行の後に写しを作り直さない（止めた検査が残した物で、 次の行が落ちる）",
     ENGINE_FILE, "                shutil.rmtree(src)\n                copy_repo(table, src)\n", "                pass\n",
     f"{_T}.StopTest.test_a_stopped_row_leaves_nothing_behind_for_the_next_row"),
    ("変異の仕組み（#475）: 終わった検査が後ろに残した子を止めない（次の行の検査に混ざる）",
     ENGINE_FILE, "                if proc is not None:\n                    _stop_group(proc)\n",
     "                if stopped:\n                    _stop_group(proc)\n",
     f"{_T}.StopTest.test_children_left_behind_by_a_check_are_stopped"),
    ("変異の仕組み（#475）: 壊す前の確かめで時間で止めた検査を、 壊す前から落ちると数える（守りの不合格と見分けない）",
     ENGINE_FILE, '        if tail.startswith(STOPPED):\n            stopped.append(f"{c}: 壊す前の確かめで',
     '        if False:\n            stopped.append(f"{c}: 壊す前の確かめで',
     f"{_T}.StopTest.test_a_check_that_hangs_before_breaking_is_stopped_and_named"),
    ("変異の仕組み（#475）: 壊す前の確かめで 1 つずつ流す検査に、 上限を渡さない",
     ENGINE_FILE, "        ok, tail = run(src, c, limit, spent=spent)\n", "        ok, tail = run(src, c, spent=spent)\n",
     f"{_T}.StopTest.test_a_check_that_hangs_before_breaking_is_stopped_and_named"),
    ("変異の仕組み（#475）: 壊す前の確かめで時間で止めた検査があっても、 壊して流す",
     ENGINE_FILE, '        if halted:\n            _say("\\n合格にしません: ', '        if False:\n            _say("\\n合格にしません: ',
     f"{_T}.StopTest.test_a_check_that_hangs_before_breaking_is_stopped_and_named"),
    ("変異の仕組み（#475）: まとめて流す壊す前の確かめに、 上限を渡さない",
     ENGINE_FILE, '        ok, tail = run(src, " ".join(units), limit * len(units), together, spent_together, detail)\n',
     '        ok, tail = run(src, " ".join(units), names=together, spent=spent_together, detail=detail)\n',
     f"{_T}.StopTest.test_checks_that_hang_only_together_are_stopped"),
    # ---- まとめて流すと落ちて 1 つずつなら通るときの、 落ちた試験の名前（#388）
    ("変異の仕組み（#388）: まとめて流すと落ちて 1 つずつなら通るときに、 まとめた実行で落ちた試験の名前を出さない",
     ENGINE_FILE, "        names.extend(failed_tests(text))\n", "        names.extend([])\n",
     f"{_T}.BaselineTest.test_checks_that_fail_only_together_name_the_failed_tests"),
    # ---- まとめた実行で落ちた試験の落ちた所と終了コード（#625）
    ("変異の仕組み（#625）: まとめた実行で落ちた試験の落ちた所と終了コードを出さない",
     ENGINE_FILE, "                           + _failed_together(together) + _together_detail(detail))\n",
     "                           + _failed_together(together))\n",
     f"{_T}.BaselineTest.test_checks_that_fail_only_together_record_where_they_failed"),
    ("変異の仕組み（#625）: 検査の終了コードと落ちた所を、 呼ぶ側に渡さない",
     ENGINE_FILE, "    if detail is not None:\n        detail.update(", "    if False:\n        detail.update(",
     f"{_T}.BaselineTest.test_checks_that_fail_only_together_record_where_they_failed"),
    ("変異の仕組み（#625）: 例外の行を、 文（試験の中の値）ごと出す",
     ENGINE_FILE, '                    names.append(e["name"])\n', "                    names.append(body)\n",
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#625）: 落ちた試験の行を、 subTest の言葉と値ごと出す",
     ENGINE_FILE, "        out.append(m.group(0))\n", "        out.append(lines[k + 1])\n",
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#625）: 写し・Python・一時の場所の中の道を、 記号にせずに出す",
     ENGINE_FILE, "            return marks[prefix] + path[len(root):]\n", "            return path\n",
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#625）: そのほかの絶対の道を、 そのまま出す",
     ENGINE_FILE, '    return f"<道>/{os.path.basename(path)}" if os.path.isabs(path) else path\n', "    return path\n",
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#625）: 落ちた所の数を頭打ちにしない",
     ENGINE_FILE, '        out.extend(f"  {f}" for f in frames[-PLACES_FRAMES:])\n',
     '        out.extend(f"  {f}" for f in frames)\n',
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#625）: 落ちた所を出す試験の数を頭打ちにしない",
     ENGINE_FILE, "        if tests > PLACES_TESTS:\n", "        if False:\n",
     f"{_T}.BaselineTest.test_failure_places_keep_only_places_and_names"),
    ("変異の仕組み（#388）: 試験が自分で出した FAIL: の行を、 落ちた試験の名前と取り違える",
     ENGINE_FILE, "           if prev == UNITTEST_SEPARATOR and (m := _FAILED_TEST.match(ln))]\n",
     "           if (m := _FAILED_TEST.match(ln))]\n",
     f"{_T}.BaselineTest.test_checks_that_fail_only_together_name_the_failed_tests"),
    ("変異の仕組み（#388）: 落ちた試験の名前に、 subTest の値も付けて出す",
     ENGINE_FILE, "    got = [m.group(0) for prev, ln in zip(lines, lines[1:])\n",
     "    got = [ln for prev, ln in zip(lines, lines[1:])\n",
     f"{_T}.BaselineTest.test_checks_that_fail_only_together_name_the_failed_tests"),
    ("変異の仕組み（#475）: まとめて流すと止まり 1 つずつなら通る検査を、 時間で止めたと分けない",
     ENGINE_FILE, "            if not bad and not stopped and tail.startswith(STOPPED):\n",
     "            if False:\n",
     f"{_T}.StopTest.test_checks_that_hang_only_together_are_stopped"),
    ("変異の仕組み（#475）: 行の上限の設定の誤り（0・負・NaN・無限・真偽）を断らない",
     ENGINE_FILE,
     "    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not 0 < limit < math.inf:\n",
     "    if False:\n",
     f"{_T}.StopTest.test_the_row_limit_must_be_a_positive_number"),
    ("変異の仕組み（#475）: 外から止められたときに、 流している検査の処理の組を止めずに終わる",
     ENGINE_FILE, "    old = {s: signal.signal(s, _exit_on_signal) for s in (signal.SIGTERM, signal.SIGHUP)}\n",
     "    old = {}\n",
     f"{_T}.SignalTest.test_a_run_stopped_from_outside_stops_its_checks_and_cleans_up"),
    # ---- その場の書き出しと準備の秒（#475。 MirumeAI/development-docs#982）
    ("変異の仕組み（#475）: 行の結果と準備の秒を溜めて、 その場で書き出さない（job が止められると消える）",
     ENGINE_FILE, "    print(text, flush=True)\n", "    print(text)\n",
     f"{_T}.FlushTest.test_rows_and_the_preparation_are_written_out_at_once"),
    ("変異の仕組み（#475）: 写しを作った秒を出さない",
     ENGINE_FILE, '        _say(f"準備: 写しを作った（{time.monotonic() - t0:.1f} 秒）")\n', "",
     f"{_T}.FlushTest.test_rows_and_the_preparation_are_written_out_at_once"),
    ("変異の仕組み（#475）: 文法の確かめの秒を出さない",
     ENGINE_FILE, '        _say(f"準備: 文法の確かめ（{len(rows)} 行。 {time.monotonic() - t0:.1f} 秒）")\n', "",
     f"{_T}.FlushTest.test_rows_and_the_preparation_are_written_out_at_once"),
    ("変異の仕組み（#475）: 壊す前の確かめを始めると言わない（止まったときに、 どこで止まったか分からない）",
     ENGINE_FILE, '        _say(f"準備: 壊す前の確かめ（{checks} 個の検査）を流します")\n', "",
     f"{_T}.FlushTest.test_rows_and_the_preparation_are_written_out_at_once"),
    ("変異の仕組み（#475）: 壊す前の確かめの秒を、 その場で出さない",
     ENGINE_FILE, '        _say(f"準備: 壊す前の確かめ（{base_secs:.1f} 秒）")\n', "",
     f"{_T}.FlushTest.test_rows_and_the_preparation_are_written_out_at_once"),
    ("変異の仕組み（#475）: 文法の確かめで、 ほかの部分の行も見る（部分ごとに表の全部を見て時間を使う）",
     ENGINE_FILE, "        mine = table._replace(rows=tuple(rows))\n", "        mine = table\n",
     f"{_T}.SyntaxTest.test_each_part_reads_only_its_rows"),
    # ---- 写し
    ("変異の仕組み: 写しを git にしない（git を使う検査が、 写しの中で壊す前から落ちる）",
     ENGINE_FILE, '    for cmd in (["git", "init", "-q"], ["git", "add", "-A"]):\n', "    for cmd in ():\n",
     f"{_T}.CopyTest.test_the_copy_is_what_git_has"),
    ("変異の仕組み: 無視の設定に当たるファイルも写す",
     ENGINE_FILE, '"--others", "--exclude-standard"],\n', '"--others"],\n',
     f"{_T}.CopyTest.test_the_copy_is_what_git_has"),
    ("変異の仕組み: git で読めないときの予備の除き方に、 Core の決めたものを使わない",
     ENGINE_FILE, "ignore=shutil.ignore_patterns(*table.fallback_ignore))\n",
     'ignore=shutil.ignore_patterns(".git"))\n',
     f"{_T}.CopyTest.test_without_git_the_core_fallback_is_used"),
    # ---- 分けて流す
    ("変異の仕組み: 表を分けても、 どの部分も全部の行を流す（分けた意味が無い・同じ行を何度も流す）",
     ENGINE_FILE, "    return [table.rows[i] for i in plan_of(table, parts)[part - 1]]\n",
     "    return list(table.rows)\n",
     f"{_T}.PartTest.test_the_parts_run_every_row_once"),
    ("変異の仕組み: 部分を選んでも、 表の全部の行を流す",
     ENGINE_FILE, "        for label, rel, before, after, check in rows:\n",
     "        for label, rel, before, after, check in table.rows:\n",
     f"{_T}.BaselineTest.test_a_part_runs_only_its_rows"),
    ("変異の仕組み: 分け方の数より大きい部分（3/2）を断らない（どの行も流さずに通る）",
     ENGINE_FILE, "    if not m or int(m[1]) > int(m[2]):\n", "    if not m:\n",
     f"{_T}.PartTest.test_unknown_arguments_are_refused"),
    ("変異の仕組み: 分けて流したときも「すべての守り」と言う（その部分だけを確かめたと分からない）",
     ENGINE_FILE, "    if parts > 1:\n        # 分けて流したときは、 その部分だけと分かる言い方にする",
     "    if False:\n        # 分けて流したときは、 その部分だけと分かる言い方にする",
     f"{_T}.BaselineTest.test_a_part_runs_only_its_rows"),
    ("変異の分け方: 同じ検査の行をまとめない（壊す前の確かめで、 同じ検査を部分の数だけ流す）",
     ENGINE_FILE, "        groups.setdefault(test, []).append(i)\n", '        groups.setdefault(f"{test}#{i}", []).append(i)\n',
     f"{_T}.SpreadTest.test_rows_of_one_check_stay_together"),
    ("変異の分け方: 1 つの部分の目安を超えるまとまりを分けない",
     ENGINE_FILE, "        k = n if c >= target else max(1, min(n, math.ceil(n * c / (target - BASELINE_SHARE * c))))\n",
     "        k = 1\n",
     f"{_T}.SpreadTest.test_a_heavy_check_is_split"),
    ("変異の分け方: 片の数を、 確かめを検査ごとに 1 回分と数えて決める（目安に収まるまとまりまで分ける）",
     ENGINE_FILE, "        k = n if c >= target else max(1, min(n, math.ceil(n * c / (target - BASELINE_SHARE * c))))\n",
     "        k = n if c >= target else max(1, min(n, math.ceil(n * c / (target - c))))\n",
     f"{_T}.SpreadTest.test_checks_missing_from_the_table_count_as_the_usual_seconds"),
    ("変異の分け方: いちばん重い部分へ置く（部分の時間がそろわない）",
     ENGINE_FILE, "        k = min(range(parts), key=lambda j: (load[j], j))\n",
     "        k = min(range(parts), key=lambda j: (-load[j], j))\n",
     f"{_T}.SpreadTest.test_the_parts_take_about_the_same_time"),
    ("変異の分け方: 重いまとまりから置かない（表の並びで置く）",
     ENGINE_FILE, "    pieces.sort(key=lambda p: (-p[0], p[1][0]))\n", "    pieces.sort(key=lambda p: p[1][0])\n",
     f"{_T}.SpreadTest.test_the_parts_take_about_the_same_time"),
    ("変異の分け方: 壊す前の確かめを、 検査ごとに 1 回分と数える（確かめる検査の多い部分に、 行を少なく置く）",
     ENGINE_FILE, "BASELINE_SHARE = 0.45\n", "BASELINE_SHARE = 1.0\n",
     f"{_T}.SpreadTest.test_the_check_before_mutating_is_not_counted_as_one_run_per_check"),
    ("変異の分け方: 表に無い検査を 0 秒と数える（その行を軽い部分へ寄せる）",
     ENGINE_FILE, "    usual = statistics.median(secs.values()) if secs else 1.0\n", "    usual = 0.0\n",
     f"{_T}.SpreadTest.test_checks_missing_from_the_table_count_as_the_usual_seconds"),
    ("変異の分け方: 秒の表を読まない",
     ENGINE_FILE, "    return plan_parts(parts, table.rows, load_seconds(table.seconds))\n",
     "    return plan_parts(parts, table.rows, {})\n",
     f"{_T}.SpreadTest.test_the_table_is_used_when_no_seconds_are_given"),
    ("変異の分け方: 秒の表の負の値を外さない",
     ENGINE_FILE, "        if 0 <= x <= MAX_SECONDS:               # NaN と無限もここで外れる\n",
     "        if x <= MAX_SECONDS:\n",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: 秒の表の上限を超える値を使う（見積もりが溢れて、 分け方が例外で止まる）",
     ENGINE_FILE, "        if 0 <= x <= MAX_SECONDS:               # NaN と無限もここで外れる\n", "        if 0 <= x:\n",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: 秒の表の真偽の値を数として使う",
     ENGINE_FILE,
     "        if not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, (int, float)):\n",
     "        if not isinstance(k, str) or not isinstance(v, (int, float)):\n",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: 秒の表が JSON の物でないときに断らない（壊れた表で止まる）",
     ENGINE_FILE, "    if not isinstance(data, dict):\n        return {}\n    out: ", "    out: ",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: float にできないほど大きい整数で止まる",
     ENGINE_FILE, "        except OverflowError:                   # float にできないほど大きい整数\n            continue\n",
     "        except ZeroDivisionError:\n            continue\n",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: 深い入れ子の秒の表で止まる",
     ENGINE_FILE, "    except (OSError, ValueError, RecursionError):\n        return {}\n    if not isinstance(data, dict):\n",
     "    except (OSError, ValueError):\n        return {}\n    if not isinstance(data, dict):\n",
     f"{_T}.SpreadTest.test_a_broken_table_still_runs_every_row_once"),
    ("変異の分け方: 部分の中の行を表の並びにしない",
     ENGINE_FILE, "    return [sorted(p) for p in out]\n", "    return out\n",
     f"{_T}.SpreadTest.test_the_same_plan_every_time_and_rows_keep_the_table_order"),
    ("変異の分け方: 秒の表に無い検査の数を言わない（表を作り直す目安が無い）",
     ENGINE_FILE, "            if missing:\n", "            if False:\n",
     f"{_T}.BaselineTest.test_a_part_runs_only_its_rows"),
    ("変異の分け方: まとまりを切った片が隣の片と重なる（同じ行を 2 度流す）",
     ENGINE_FILE, "            piece = ix[j * n // k:(j + 1) * n // k]\n", "            piece = ix[j * n // k:(j + 1) * n // k + 1]\n",
     f"{_T}.SpreadTest.test_a_heavy_check_is_split"),
    ("変異の分け方: まとまりを切った片の間で行が抜ける（その行を流さない）",
     ENGINE_FILE, "            piece = ix[j * n // k:(j + 1) * n // k]\n", "            piece = ix[j * n // k + 1:(j + 1) * n // k]\n",
     f"{_T}.SpreadTest.test_a_heavy_check_is_split"),
    ("変異の分け方: 0 秒の検査を下限で数えない（その行を 1 つの部分へ寄せる）",
     ENGINE_FILE, "    cost = {t: max(secs.get(t, usual), MIN_SECONDS) for t in groups}\n",
     "    cost = {t: secs.get(t, usual) for t in groups}\n",
     f"{_T}.SpreadTest.test_checks_of_zero_seconds_are_still_spread"),
    # ---- 当てると読めなくなる変異
    ("変異の仕組み: 当てると読めなくなる変異を止めない（読み込みの失敗で落ちて、 守りが効いたと数える）",
     ENGINE_FILE, "        broken = syntax_errors(mine, src)\n", "        broken = []\n",
     f"{_T}.SyntaxTest.test_a_mutation_that_breaks_the_syntax_stops_the_run"),
    ("変異の仕組み: 当てた後の Python の文法を見ない",
     ENGINE_FILE, '                    compile(new[1:] if new.startswith("\\ufeff") else new, rel, "exec")\n',
     "                    pass\n",
     f"{_T}.SyntaxTest.test_a_mutation_that_breaks_the_syntax_stops_the_run {_T}.SyntaxTest.test_an_emptied_block_is_caught"),
    ("変異の仕組み: 先頭に BOM のある .py を読めないと止める",
     ENGINE_FILE, '                    compile(new[1:] if new.startswith("\\ufeff") else new, rel, "exec")\n',
     '                    compile(new, rel, "exec")\n',
     f"{_T}.SyntaxTest.test_a_py_with_a_bom_reads"),
    ("変異の仕組み: 当てた後のシェルの文法を見ない",
     ENGINE_FILE, '            if r.returncode != 0:\n                why = f"{rel}: bash -n が通らない"\n',
     '            if False:\n                why = f"{rel}: bash -n が通らない"\n',
     f"{_T}.SyntaxTest.test_shell_and_json_are_read_too"),
    ("変異の仕組み: 当てた後の JSON が読めるかを見ない",
     ENGINE_FILE, "                json.loads(new)\n", "                pass\n",
     f"{_T}.SyntaxTest.test_shell_and_json_are_read_too"),
    ("変異の仕組み: 当てた後の YAML が読めるかを見ない",
     ENGINE_FILE, "                yaml.safe_load(new)\n", "                pass\n",
     f"{_T}.SyntaxTest.test_yaml_is_read_too"),
    ("変異の仕組み: 当てた後の画面の script と .js の括弧を見ない",
     ENGINE_FILE, "            bad = find(new)\n", "            bad = None\n",
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 元から括弧が崩れているファイルも止める（当てて読めなくなったものだけを見ない）",
     ENGINE_FILE, "            if bad and not was_bad.setdefault(rel, find(text)):\n", "            if bad:\n",
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 括弧の対応そのものを確かめる試験と組んだ変異（わざと崩す）も止める",
     ENGINE_FILE, " and js is not None and not _checks_brackets(b.tests, check):\n", " and js is not None:\n",
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 括弧の確かめを、 行の試験が 1 つでも括弧の確かめの試験なら外す（#206 の 5-b に戻す）",
     ENGINE_FILE,
     '    return bool(names) and all(any(c == n or c.startswith(n + ".") for n in tests) for c in names)\n',
     '    return bool(names) and any(any(c == n or c.startswith(n + ".") for n in tests) for c in names)\n',
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 括弧の確かめから、 括弧の確かめのクラスを含むモジュールの名前と組んだ行も外す",
     ENGINE_FILE,
     '    return bool(names) and all(any(c == n or c.startswith(n + ".") for n in tests) for c in names)\n',
     '    return bool(names) and all(any(c == n or c.startswith(n + ".") or n.startswith(c + ".")'
     " for n in tests) for c in names)\n",
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 括弧の確かめから外した行の数を言わない",
     ENGINE_FILE, "            if kept:\n", "            if False:\n",
     f"{_T}.SyntaxTest.test_page_scripts_and_js_are_read_for_brackets"),
    ("変異の仕組み: 当てた後の systemd の単位を見ない",
     ENGINE_FILE, "            line = _unit_bad_line(new)\n", "            line = None\n",
     f"{_T}.SyntaxTest.test_systemd_units_are_read"),
    ("変異の仕組み: 文法を見なかった種類を言わない（黙って見ないことにする）",
     ENGINE_FILE, '        for note in syntax_notes(mine, src):\n            _say(f"文法の確かめ: {note}")\n', "",
     f"{_T}.SyntaxTest.test_kinds_without_a_grammar_are_named"),
    ("変異の仕組み: 括弧の確かめが見つからないときに、 見ないと言わない",
     ENGINE_FILE, '        elif _bracket_module(root, b) is None:\n            notes.append(',
     '        elif False:\n            notes.append(',
     f"{_T}.SyntaxTest.test_without_the_bracket_checker_it_says_so"),
    # ---- 読み込めずに落ちた試験と、 結果を書けずに止まった流し手
    ("変異の仕組み: 試験を読み込めずに落ちたのを、 守りが効いたと数える",
     ENGINE_FILE, "            if not passed and not loaded:\n                failures.append(",
     "            if False:\n                failures.append(",
     f"{_T}.SyntaxTest.test_a_test_that_cannot_be_loaded_is_not_counted_as_caught"),
    ("変異の仕組み: 読み込みの失敗を見分けない",
     ENGINE_FILE, "    if proc.returncode != 0 and result_file is not None and _load_failed(result):\n", "    if False:\n",
     f"{_T}.SyntaxTest.test_a_test_that_cannot_be_loaded_is_not_counted_as_caught"),
    ("変異の仕組み: 読み込むときの NameError など（試験を 1 つも流さずに止まる）を見分けない",
     ENGINE_FILE, "        traceback.print_exc()\n        load_failed.append(name)\n", "        traceback.print_exc()\n",
     f"{_T}.SyntaxTest.test_a_test_that_cannot_be_loaded_is_not_counted_as_caught"),
    ("変異の仕組み: 名前を並べた行で 1 つだけ読み込めないとき、 ほかの試験が捕まえたのを読み込みの失敗と数える",
     ENGINE_FILE, "    return bool(broken) and not others\n", "    return bool(broken)\n",
     f"{_T}.SyntaxTest.test_one_unloadable_name_beside_a_test_that_caught"),
    ("変異の仕組み: 試験が始まった後の読み込みの誤り（setUp で読み込むモジュールの NameError など）を見分けない",
     ENGINE_FILE, "            self.in_import.append(test.id())\n", "            pass\n",
     f"{_T}.SyntaxTest.test_an_import_error_after_the_test_started_is_not_counted_as_caught"),
    ("変異の仕組み: モジュールの本体の誤りなら、 読み込みの誤りでない例外も読み込みの失敗と数える",
     ENGINE_FILE, '        if issubclass(err[0], IMPORT_ERRORS) and "<module>" in frames:\n',
     '        if "<module>" in frames:\n',
     f"{_T}.SyntaxTest.test_an_import_error_after_the_test_started_is_not_counted_as_caught"),
    ("変異の仕組み: 試験が始まった後の読み込みの誤りを、 最も内側の枠が <module> のときだけ見分ける",
     ENGINE_FILE, '        if issubclass(err[0], IMPORT_ERRORS) and "<module>" in frames:\n',
     '        if issubclass(err[0], IMPORT_ERRORS) and frames[-1:] == ["<module>"]:\n',
     f"{_T}.SyntaxTest.test_an_import_error_after_the_test_started_is_not_counted_as_caught"
     f" {_T}.SyntaxTest.test_an_unloadable_name_beside_a_late_import_error_is_not_caught"),
    ("変異の仕組み: subTest の中の読み込みの誤りを見分けない",
     ENGINE_FILE, "        if err is not None:\n            self.note(subtest, err)\n",
     "        if err is not None:\n            pass\n",
     f"{_T}.SyntaxTest.test_an_import_error_in_a_subtest_is_not_counted_as_caught"),
    ("変異の仕組み: 読み込めなかった名前の代わりの試験（_FailedTest）を、 ほかに落ちた試験と数える",
     ENGINE_FILE,
     "failed = [t.id() for t, _ in result.failures + result.errors if not isinstance(t, unittest.loader._FailedTest)]\n",
     "failed = [t.id() for t, _ in result.failures + result.errors]\n",
     f"{_T}.SyntaxTest.test_a_test_that_cannot_be_loaded_is_not_counted_as_caught"),
    ("変異の仕組み: 読み込めなかった名前（ImportError の _FailedTest）を数えない",
     ENGINE_FILE, "    if len(loader.errors) > before:\n", "    if False:\n",
     f"{_T}.SyntaxTest.test_a_test_that_cannot_be_loaded_is_not_counted_as_caught"),
    ("変異の仕組み: 流し手が結果を書けずに止まったのを、 守りが効いたと数える（#206 の 4-b に戻す）",
     ENGINE_FILE, "    if result is None:\n        return True\n", "    if result is None:\n        return False\n",
     f"{_T}.SyntaxTest.test_the_load_check_reads_results_per_test"
     f" {_T}.SyntaxTest.test_a_runner_that_stops_without_a_result_is_not_counted_as_caught"),
    ("変異の仕組み: 流し手の結果が読めないときに、 空の結果として読む",
     ENGINE_FILE, "    except (OSError, ValueError):\n        return None\n    return data if",
     "    except (OSError, ValueError):\n        return {}\n    return data if",
     f"{_T}.SyntaxTest.test_the_load_check_reads_results_per_test"),
    ("変異の仕組み: 流し手が、 落ちた試験があっても通ったと返す",
     ENGINE_FILE, "code = 0 if result.wasSuccessful() and not load_failed else 1\n", "code = 0\n",
     f"{_T}.SyntaxTest.test_a_mutation_that_reads_is_still_used_to_break"),
    ("変異の仕組み: 流し手が作業の場所を絶対の道で読まない（試験の中で作業の場所を変えると読めない）",
     ENGINE_FILE, 'if sys.path and sys.path[0] == "":\n    sys.path[0] = os.getcwd()\n', "",
     f"{_T}.SyntaxTest.test_the_runner_finds_modules_after_a_chdir"),
    # ---- 秒の表を作る道具
    ("秒の表を作る道具: 説明に ` → ` がある行で、 検査の名前を取り違える",
     ENGINE_FILE, '(?P<label>.+) → (?P<test>.+?) "\n', '(?P<label>.+?) → (?P<test>.+?) "\n',
     f"{_T}.SecondsToolTest.test_the_tool_reads_the_lines_main_prints"),
    ("秒の表を作る道具: 前の PDM の記録（検査を読み込めずに）を読まない",
     ENGINE_FILE, r'\*\*(?:検査|試験)を読み込めずに落ちた\*\*', r'\*\*試験を読み込めずに落ちた\*\*',
     f"{_T}.SecondsToolTest.test_both_words_of_the_load_failure_are_read"),
    ("秒の表を作る道具: 行の平均でなく、 いちばん遅い行の秒を使う",
     ENGINE_FILE, "    table = {t: round(sum(v) / len(v), 2) for t, v in got.items()}\n",
     "    table = {t: round(max(v), 2) for t, v in got.items()}\n",
     f"{_T}.SecondsToolTest.test_each_check_gets_the_mean_seconds_of_its_rows"),
    ("秒の表を作る道具: 結果の行が無くても書く（秒の表が空になる）",
     ENGINE_FILE, "    if not table:\n", "    if False:\n",
     f"{_T}.SecondsToolTest.test_nothing_is_written_without_result_lines"),
    # ---- workflow の照らし
    ("workflow の照らし: 部分（K）の漏れを見ない",
     ENGINE_FILE, "    elif sorted(k for k, _n in calls) != list(range(1, calls[0][1] + 1)):\n", "    elif False:\n",
     f"{_T}.WorkflowTest.test_problems_are_found"),
    ("workflow の照らし: 分けた job の中身の違いを見ない",
     ENGINE_FILE, "    if len(norm) > 1:\n", "    if False:\n",
     f"{_T}.WorkflowTest.test_problems_are_found"),
    ("workflow の照らし: ほかの引数が付く流し方を通す",
     ENGINE_FILE, "        if m is None:\n            raise ValueError(", "        if False:\n            raise ValueError(",
     f"{_T}.WorkflowTest.test_unusual_ways_to_run_the_tool_are_not_let_through"),
    ("変異の仕組み（#289）: 検査に、 流す人の環境の GIT_ の変数（GIT_DIR など）をそのまま渡す",
     ENGINE_FILE, '    env = {**git_free_env(), "PYTHONDONTWRITEBYTECODE": "1"}\n',
     '    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}\n',
     f"{_T}.BaselineTest.test_the_checks_do_not_get_the_git_variables"),
    ("変異の仕組み（#289）: 写しを git にするとき、 受け継いだ GIT_DIR の Repository に書く",
     ENGINE_FILE, '        subprocess.run(cmd, cwd=str(dst), check=False, capture_output=True, env=git_free_env())\n',
     '        subprocess.run(cmd, cwd=str(dst), check=False, capture_output=True)\n',
     f"{_T}.CopyTest.test_an_inherited_git_dir_is_neither_read_nor_written"),
    ("変異の仕組み（#289）: 写す物を、 受け継いだ GIT_DIR の Repository の一覧から決める",
     ENGINE_FILE, '            capture_output=True, check=True, env=git_free_env()).stdout\n',
     '            capture_output=True, check=True).stdout\n',
     f"{_T}.CopyTest.test_an_inherited_git_dir_is_neither_read_nor_written"),
)
del _T


def self_table() -> Table:
    """仕組み自身を壊す行の表。 正本（この file を置いた Repository）の写しで、 正本の試験が落ちることを確かめる。
    正本の CI の job が流す（#406。 前は各 Core の変異の job が、 自分の写しに当てていた）。"""
    root = HERE.parents[1]
    return Table(rows=ENGINE_MUTATIONS, root=root, seconds=HERE / SECONDS_NAME)


if __name__ == "__main__":
    if sys.argv[1:2] == ["seconds"]:
        sys.exit(seconds_main(sys.argv[2:]))
    if sys.argv[1:] == ["self"]:
        sys.exit(main([], self_table()))
    print("使い方: python scripts/ci/mutation_engine.py seconds [--out <道>] <変異の job の記録>...\n"
          "       python scripts/ci/mutation_engine.py self   # 仕組み自身を壊す行を、 この file を置いた Repository で流す\n"
          "（変異の確かめは、 各 Core の python scripts/ci/mutation_check.py [--part K/N] で流す）", file=sys.stderr)
    sys.exit(2)
