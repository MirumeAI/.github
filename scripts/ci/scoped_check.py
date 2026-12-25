#!/usr/bin/env python3
"""変えた所に関わる試験と変異の行だけと、 workflow の静的な照らし（ruff と scripts/ci の照らしの行。 #673）を、 正本の検査
（Required Verification）の前に手元で先に流す（MirumeAI/development-docs#1031）。

**これは Required Verification ではない。** 正本の検査（`run_required_verification.py`）の代わりにならず、 門の記録にも
使わない（merge の門は、 正本の検査の結果で見る）。 Core の正本の検査は 1 回に長くかかる（大半は変異の
確かめ）ので、 その前に、 変えた所に関わる物だけを流して、 落ちる所を早く見つけるための手元の道具。 ここで全部が通っても、
merge の前には正本の検査を流す。 出力の終わりにも、 そう出す。

**選び方の関数は、 正本の検査も読む**（#514）。 正本の検査は、 Pull Request の head の検査で変異の行を、 ここの関数
（`unselectable`〔中身を読む `rev_reader` と〕・`workflow_change`・`dump_rows`・`base_rows`・`select_rows`・`split_rows`。 試験の
選び方は使わない）で選んで絞り、 門の記録の道具（`gate_record.py`）は `unselectable`（と `rev_reader`）で照らし直す。 この
file を変えると正本の検査の結果が変わる（正本の検査が読む物。 `gate_record.CANON_NOT_READ` に入れない。 検査の道具の記録の行の「正本と同じ」にも入る）。

    python3 <.github の clone>/scripts/ci/scoped_check.py <作業ツリー> [--base origin/main] [--venv <道>]
        [--python 版=道] [--all-tests] [--no-mutations] [--no-static] [--fail-fast] [--jobs N] [--timeout 秒] [--nice N]
        [--list] [--keep]

選ぶ物（既定）:

  ・変えたファイルは、 基準（`--base`。 既定 origin/main）と HEAD の merge-base から作業ツリーまでの差と、 追跡していない
    （無視されていない）ファイル。 commit していない変更も入る。 消したファイルも入る
  ・試験は、 Pull Request で動く workflow の段（正本の検査の道具の `plan_for` で HEAD の workflow を読む。 再利用 workflow
    の段は流さない）が流す試験のうち、 次に当たる物。 迷う形は多めに選ぶ
      (1) 変えた試験
      (2) 変えたファイルを import する試験。 静かな import の解析で、 間に挟まる module も辿る。 関数の中の import・
          相対の import・`importlib.import_module("…")`・パッケージの `__init__.py`（読み込む module の上のパッケージは
          全部読まれる）・file の名前だけの import（`sys.path` に置き場を足して読む道具の形）も数える
      (3) 変えたファイルの道・file の名前・module の点の名前（import で関わる製品のコードは道と点の名前）を中に書いている
          試験の側のファイル（`tests`・`test` の置き場の下と、 workflow が流す試験。 `.html` を読む試験・`python -m` で流す
          試験など）と、 それを import する試験。 製品のコードの中に書いた名前は数えない（一覧や説明に module の名前を書く
          共通の module から辿ると、 ほとんど全部の試験になった）。 ありふれた名前（`GENERIC_NAMES`。 README.md など）は
          道だけで、 パッケージの `__init__.py` と変異の表の中に書いた名前は数えない
      (4) workflow に流し方を足した・変えた試験（下の、 試験の行だけの workflow の変更のとき）
  ・変異の行は、 workflow が流す変異の表（Core の `scripts/ci/mutation_check.py` の `TABLE` と、 正本の
    `scripts/ci/mutation_engine.py self`）のうち、 (a) 変えたファイルを壊す行、 (b) 変えた試験が捉える行、 (c) 表に足した・
    直した行（merge-base の版の表と比べる）。 写しを持たない Core の表（表の置き場に `mutation_engine.py` が無く、 表の file が
    `MIRUMEAI_DOT_GITHUB` を書く。 #509）は、 仕組みをこの道具の clone の物で読み、 試験と変異の行を流す環境に、 この道具の
    clone の根を `MIRUMEAI_DOT_GITHUB` で渡す（決まりは scripts/ci/README.md）。 仕組みを分ける前の形の表（`mutation_engine.py`
    も `MIRUMEAI_DOT_GITHUB` の読み方も無い Core の古い版）は選ばない
  ・静的な照らし（#673）は、 変えた所によらず流す（既定で流す。 `--no-static` で流さない）。 Pull Request で動く workflow の
    段（再利用 workflow の段は流さない）の試験でない行のうち、 ruff の行（`python -m ruff …`・`ruff …`）と、
    `python <旗> scripts/ci/<名前>.py …` の形の照らしの行（試験と変異の表の行でない物）。 流す行は workflow の行から読み、
    道具の名前の表を持たない（workflow が変われば流す物も変わる）。 次の行は流さず、 理由を付けて出す（見分けは workflow の
    行と段から。 迷う形は流さない側に倒す。 `static_line`・`static_step_problem`）:
      ・行の前の環境変数・`$`（変数・式・命令の置き換え）と逆引用符・シェルでつないだ行（`|`・`;`・`&&`・`>` など）
      ・秘密を使う段（段の run と、 段・job・workflow の env に `SECRET_MARKS` の字）
      ・網を使う段（段の install でない行に、 網の命令〔`NET_COMMANDS`〕・網を使う git の命令〔`NET_GIT`〕・URL の字）
      ・env のある段・job・workflow（この道具は env を渡さない）・条件（`if:`）のある段・job・`working-directory` のある段・
        `continue-on-error` の段
      ・長い段（段の `timeout-minutes`。 段に無ければ job の物、 どちらにも無ければ GitHub の既定の 360 分。 それが
        `STATIC_MINUTES` 分を超える段）。 変異の表を流す行は、 もとから変異の行として扱い、 静的な照らしにしない
    道具の中で網を使う物は workflow から見分けられない。 流す環境は試験と同じ（秘密の環境変数を渡さず、 仮の HOME）

**選べない変更**（`UNSELECTABLE_DIRS`・`UNSELECTABLE_NAMES`。 依存の固定・CI の除外と許しの一覧・ガードと Claude Code の
設定・変異の仕組み・混入の検査の宣言・Core の版の選び・workflow の部品）があれば、 何も流さずに、 正本の検査を全部流す
よう出して止まる（終了コード 3）。 版の出どころのファイル（`VERSION_SOURCES`。 `pyproject.toml`）は、 差が `[project]` の
`version = "<版>"` の行の値だけ（行の数もほかの行もバイトまで同じ。 `version_only`）なら、 選べない変更にせず、 ほかの
ファイルと同じく選ぶ（#599。 前と後の中身は、 正本の検査と門の記録の道具では 2 つの commit から、 この道具では merge-base と
作業ツリーから読む）。 workflow（`.github/workflows/`）は、 Pull Request で動く workflow を merge-base の物と
比べ、 試験を流す行と、 前からある install の行と、 段の名前のほか（job・needs・条件・env・時間の上限・action・試験でない
行・変異の表を流す行。 `skeleton`）が同じなら、 試験を足した・流し方を変えただけとして選ぶ（Core では、 試験を足すと
workflow に流す行を書く決まりなので、 workflow を選べない変更にすると多くの変更で止まる）。 ほかを変えた・commit して
いない・Pull Request で動かない workflow（再利用 workflow・Release など）を変えたときは選べない。 `--all-tests` は、 変えた
所によらず、 workflow が名指しする試験の全部を、 変異なしで流す（選べない変更でも止まらないが、 そのことを出す）。 選べない
変更で止まるときは、 静的な照らしも流さない（`--all-tests` なら流す）。

流し方:

  ・venv は、 `--venv` で渡した物をそのまま使う（何も入れない）。 渡さなければ、 workflow の job の Python の版と、 その版の
    job の段の `pip install` の行の全部で作り、 利用者の cache の下（`mirumeai/scoped-check/`）に置いて使い回す。 行か、
    行が読むファイル（requirements・constraints）の中身が変われば作り直し、 同じ Repository と版の前の venv を消す（使って
    いる物は、 錠で分かるので消さない）。 正本の検査は job ごとに新しい venv を作るので、 入っている物が違うことがある
  ・試験と変異は、 作業ツリーの写し（変異の仕組みの `copy_repo`。 git の管理する物と、 追跡していない無視されない物。
    写しの git は写した物を全部追跡する）の中で、 仮の HOME・TMPDIR と、 正本の検査と同じ環境変数の選び方
    （`_base_env`）で流す。 作業ツリーでは何も動かさない（`--list` で変異の表を読むのも写しの中）
  ・試験は workflow の行の形で、 試験の file ごとに流す（`python -m unittest <名前>`・`python <試験の file>`・
    `bash <試験の sh>`・`unittest discover -s <置き場> -p <file の名前>`。 名前を書かずにまとめて流す行〔`$MODS` など〕の
    試験は `python -m unittest <名前>`）。 行の前の環境変数・段と job の `env:`・`working-directory`・段の条件は使わない
    （写しを持たない Core の表の `MIRUMEAI_DOT_GITHUB` だけは、 上のとおりこの道具が渡す）。
    変えたファイルに近い試験（変えた試験・直に import する試験）から流す
  ・静的な照らしは、 試験と同じ写し・環境で、 その job の Python の版の venv で、 試験より先に流す（数秒で分かる物の結果を
    先に出す）。 行の頭の python は venv の物に替え、 ruff は `python -m ruff` で流す（`--venv` で渡した venv に ruff が
    無ければ、 ruff の行は落ちる）。 同じ版の同じ行は 1 回だけ流す
  ・変異の行は、 表の `TABLE` の行を選んだ物に替えて（`Table._replace`）、 写しの中の変異の仕組みの `main` で流す。 同じ
    試験の行をまとめ、 いくつかの組に分けて同時に流す（試験の後に始める）
  ・同時に流す数（`--jobs`）は、 渡さなければ、 正本の検査の既定（使える CPU の数 − 2 と、 空きメモリ ÷ 2 GiB の小さい方）
    から、 始める時にほかの正本の検査が使っている枠の数を除いた数（1 以上）。 正本の検査の枠は取らない（待たない）。
    既定で優先度を下げる（nice 10。 正本の検査と同じ）。 `--fail-fast` は、 落ちた物が出たら、 まだ始めていない物を流さない
  ・1 つの試験・変異の組は `--timeout`（既定 1800 秒）で止める。 止めたとき（Ctrl-C・SIGTERM）は、 流している処理の組を
    止め、 写しを消して止まる

出す物: 選んだ物と選んだ理由（変えたファイルまでの鎖）・流す静的な照らしと、 静的な照らしの形で流さない行と理由・流した物・
合否・かかった秒。 落ちた物は出力の終わりの行を出す。
終わりに、 これは Required Verification ではないと出す。 正本の検査の記録の行（`GitHub Actions unavailable — …`）は出さない。

終了コード: 0 選んだ物と静的な照らしが全部通った（流す物が無いときも） ／ 1 落ちた物がある ／ 2 流せない（引数・Python・workflow・
変異の表を読めない・venv を作れない） ／ 3 選べない変更（全部を流す）。 止めたときは 130。

**作業ツリーのコードを手元で動かす。** 中身を読んでから流す（正本の検査と同じく、 仮の HOME と環境変数の取り除きは
箱ではない）。 `--list` でも、 変異の表を読むために、 写しの中で表の file を動かす。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import ast
import fcntl
import hashlib
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import mutation_engine as me  # noqa: E402
import run_required_verification as rv  # noqa: E402

#: 出力の初めと終わりに出す、 正本の検査でないことの文
NOT_RV = ("これは Required Verification ではありません。 merge の前には正本の検査（run_required_verification.py）を"
          "流してください。 この出力は門の記録に使いません")

#: 選べない変更（道の頭）。 当たれば何も流さずに、 全部を流すよう出して止まる
UNSELECTABLE_DIRS = (
    (".github/actions/", "workflow の部品"),
    (".claude/hooks/", "ガード"), (".claude/settings.json", "Claude Code の設定（ガード）"),
    (".claude/settings.local.json", "Claude Code の設定（ガード）"),
    ("scripts/ci/mutation_engine.py", "変異の仕組み（全部の行の流れ方が変わる）"),
)
#: 選べない変更（file の名前。 どの置き場でも）
UNSELECTABLE_NAMES = (
    ("requirements*.txt", "依存の固定"), ("constraints*.txt", "依存の固定"), ("*.lock.json", "依存の固定"),
    ("pyproject.toml", "依存とパッケージの設定"), ("setup.py", "依存とパッケージの設定"),
    ("setup.cfg", "依存とパッケージの設定"), ("Pipfile", "依存の固定"), ("Pipfile.lock", "依存の固定"),
    ("poetry.lock", "依存の固定"), ("uv.lock", "依存の固定"), ("package.json", "依存の固定"),
    ("package-lock.json", "依存の固定"), ("versions.yaml", "Core の版の選び"), ("versions.dev.yaml", "Core の版の選び"),
    (".ci-*", "CI の除外と許しの一覧"), ("customer-profile.yaml", "顧客の間の混入の検査の宣言"),
    ("install-user-hooks.py", "ガード"), ("test_guard_main.sh", "ガードの回帰テスト"),
)
#: 版の出どころのファイル（file の名前 → 版の数字を書く TOML の表の名前。 #599。 MirumeAI/development-docs#1253 の 2026-12-23 の
#: 利用者の決定 14-a の段 1）。 選べない変更の名前に当たっても、 差がその表の `version = "<版>"` の行の値だけ（行の数もほかの行も
#: バイトまで同じ。 `version_only`）なら、 選べない変更にせず、 ほかのファイルと同じく選ぶ（そのファイルを壊す行を選ぶ）。
#: 判定側の Core は版を `pyproject.toml` の `[project]` の `version` に書くので、 版の数字 1 行の Pull Request で変異の確かめが
#: 全部（15 の job・合計 4,289 CPU 秒）になっていた。 依存・ビルドの設定などほかの所を変えたときは、 今までどおり選べない。
#: 撮像側の Core の版の出どころ（根の `VERSION`）は、 もとから選べない変更の名前に当たらない
VERSION_SOURCES = {"pyproject.toml": b"project"}
#: TOML の表の頭の行（`[名前]`・`[[名前]]`。 点で区切った裸の名前だけ。 引用の名前の表は、 名前の分からない表として扱う）
_TOML_TABLE = re.compile(rb"[ \t]*\[\[?[ \t]*([A-Za-z0-9_.\-]+)[ \t]*\]\]?[ \t]*(?:#.*)?\r?")
#: 版の数字の行（行の頭から。 字下げ・注釈・引用の外の字を付けた形は数えない）
_VERSION_LINE = re.compile(rb'version[ \t]*=[ \t]*"[0-9A-Za-z.+!_\-]+"[ \t]*\r?')

#: ありふれた file の名前（中に書いた名前で選ぶとき、 file の名前だけでは数えず、 根からの道で数える）
GENERIC_NAMES = {"__init__.py", "__main__.py", "README.md", "CLAUDE.md", ".gitignore", "conftest.py", "main.py",
                 "app.py", "run.py", "utils.py", "config.py", "index.html", "VERSION", "LICENSE", "setup.py"}
#: 標準の module の名前（file の名前だけの import として数えない）
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"test", "tests"}
#: 変異の表の file の名前（中に全部の行の道を書くので、 (3) の書いているファイルに数えない）
TABLE_NAMES = {"mutation_check.py"}
#: 写しを持たない Core の表が、 変異の確かめの仕組みを読む正本（MirumeAI/.github）の clone の根を受ける環境変数（#509。
#: 決まりは scripts/ci/README.md の「変異の確かめの仕組みを正本から読む」）。 表の置き場に仕組みの写しが無く、 表の file が
#: この名前を書いていれば写しを持たない表として、 この道具の clone の根を渡す（仕組みもこの道具の clone の物を読む）
DOT_GITHUB = "MIRUMEAI_DOT_GITHUB"

#: venv の印（中身が揃った後に書く）と、 置き場の形の版（変えたら作り直す）
VENV_MARK = "scoped-check-ok.json"
VENV_FORMAT = "1"
#: ほかの検査が同じ venv を作り終えるのを待つ上限（秒）
VENV_WAIT = 3600
#: 中に書いた名前を探すファイルの大きさの上限（超える物は読まない）
TEXT_MAX = 2 * 1024 * 1024
#: 落ちた物の出力の、 出す終わりの行の数
TAIL = 40
#: 選んだ理由・変異の行を並べる数の上限（多いときは数だけ）
SHOW_MAX = 40
#: 1 つの試験・変異の組の時間の上限の既定（秒）
DEFAULT_TIMEOUT = 1800
#: 関わる物の見つからない変えたファイルを出すために、 変えたファイルごとに辿る数の上限（多いと遅い）
COVER_MAX = 40

#: 中に書いた語（名指しを探す単位）
_TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./\-]*")
_PY = re.compile(r"^(?:.*/)?python(?:3(?:\.[0-9]+)?)?$")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_UNITTEST_VALUED = {"-k", "-p", "-s", "-t", "--pattern", "--start-directory", "--top-level-directory"}

#: 変異の表の行を書き出す（写しの中で、 表の file を置いた dir を sys.path に置いて流す）
DUMP = r'''
import json, sys
sys.dont_write_bytecode = True
d, kind, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, d)
if kind == "self":
    import mutation_engine as e
    t = e.self_table()
else:
    import mutation_check as m           # 表が仕組みを読む（置き場の写しか、 MIRUMEAI_DOT_GITHUB の正本）
    t = m.TABLE
with open(out, "w", encoding="utf-8") as f:
    json.dump([[str(x) for x in r] for r in t.rows], f, ensure_ascii=False)
'''

#: 選んだ行だけの表で、 変異の仕組みの main を流す
RUN_ROWS = r'''
import json, sys
sys.dont_write_bytecode = True
d, kind, idx_file, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sys.path.insert(0, d)
if kind == "self":
    import mutation_engine as e
    t = e.self_table()
else:
    import mutation_check as m           # 表が仕組みを読む（置き場の写しか、 MIRUMEAI_DOT_GITHUB の正本）
    import mutation_engine as e          # 表が読んだ仕組み（同じ module）
    t = m.TABLE
if len(t.rows) != total:
    print(f"表の行の数が選んだ時と違います（{len(t.rows)} と {total}）")
    sys.exit(2)
with open(idx_file, encoding="utf-8") as f:
    idx = json.load(f)
sys.exit(e.main([], t._replace(rows=tuple(t.rows[i] for i in idx))))
'''


class Stop(Exception):
    """流せない（終了コード 2）。"""


def _say(text: str = "") -> None:
    print(text, flush=True)


# ------------------------------------------------------------------ 変えたファイル
def unselectable(paths: list, read=None) -> list:
    """選べない変更の (道, 理由)。 read（道 → (前の中身, 後の中身)。 無い・普通のファイルでない・読めない側は None）を渡すと、
    版の出どころのファイル（`VERSION_SOURCES`）で、 差が版の数字の行だけ（`version_only`）の物を選べる物にする（#599）。
    渡さなければ、 中身を読まずに名前だけで決める。"""
    out = []
    for p in paths:
        name = PurePosixPath(p).name
        why = next((w for head, w in UNSELECTABLE_DIRS if p == head or (head.endswith("/") and p.startswith(head))), None)
        if why is None:
            why = next((w for pat, w in UNSELECTABLE_NAMES if fnmatch(name, pat)), None)
        if why is not None and read is not None and name in VERSION_SOURCES:
            before, after = read(p)
            if version_only(before, after, VERSION_SOURCES[name]):
                continue
        if why is not None:
            out.append((p, why))
    return out


def version_only(before: "bytes | None", after: "bytes | None", table: bytes) -> bool:
    """前と後の中身の差が、 TOML の表 table（`[project]` など）の `version = "<版>"` の行の値の 1 行だけか（#599）。 行の数も、
    ほかの行もバイトまで同じときだけ真。 どちらかが無い・中身が同じ（mode だけの差など）・表の頭の形が読めない所（引用の
    名前の表など）の後の行・字下げや注釈を付けた版の行・2 行以上の差は、 偽（選べない変更のまま）。 TOML を読む道具
    （tomllib）は Python 3.10 に無いので、 行で比べる（複数行の文字列の中の行も、 表の頭と版の行として読む。 迷う形は偽）。"""
    if before is None or after is None or before == after:
        return False
    old, new = before.split(b"\n"), after.split(b"\n")
    if len(old) != len(new):
        return False
    current, differ = None, 0
    for a, b in zip(old, new):
        if a != b:
            if current != table or not (_VERSION_LINE.fullmatch(a) and _VERSION_LINE.fullmatch(b)):
                return False
            differ += 1
        elif a.lstrip(b" \t").startswith(b"["):
            m = _TOML_TABLE.fullmatch(a)
            current = m.group(1) if m else None
    return differ == 1


def git_blob(root: Path, rev: str, path: str) -> "bytes | None":
    """commit rev の path の中身（普通のファイル〔mode 100644・100755〕の blob だけ。 無い・symlink・submodule・読めないときは
    None）。 置き換えの ref を効かせない（#599。 選べない変更の照らしで、 正本の検査・門の記録の道具・この道具が使う）。"""
    def git(*args: str) -> "subprocess.CompletedProcess | None":
        try:
            return subprocess.run(["git", "--no-replace-objects", "-C", str(root), *args], capture_output=True)
        except OSError:
            return None
    p = git("ls-tree", "-z", rev, "--", path)
    entries = [e for e in (p.stdout.split(b"\0") if p is not None and p.returncode == 0 else []) if e]
    if len(entries) != 1:
        return None
    meta, _, name = entries[0].partition(b"\t")
    parts = meta.split(b" ")
    if len(parts) != 3 or parts[0] not in (b"100644", b"100755") or parts[1] != b"blob" or name != path.encode("utf-8"):
        return None
    q = git("cat-file", "blob", parts[2].decode("ascii", "replace"))
    return q.stdout if q is not None and q.returncode == 0 else None


def rev_reader(root: Path, before: str, after: str):
    """`unselectable` の read: 2 つの commit の中身（#599）。"""
    return lambda p: (git_blob(root, before, p), git_blob(root, after, p))


def worktree_reader(root: Path, before: str):
    """`unselectable` の read: commit before の中身と、 作業ツリーの中身（symlink と普通のファイルでない物は None。 #599）。"""
    def read(p: str) -> tuple:
        f = root / p
        after = f.read_bytes() if f.is_file() and not f.is_symlink() else None
        return git_blob(root, before, p), after
    return read


def changed_files(root: Path, merge_base: str) -> list:
    """merge-base から作業ツリーまでに変えたファイル（消した物も）と、 追跡していない無視されないファイル。"""
    diff = rv._git_paths(root, "diff", "--no-renames", "--name-only", merge_base)
    new = rv._git_paths(root, "ls-files", "--others", "--exclude-standard")
    return sorted(set(diff) | set(new))


def tree_files(root: Path) -> list:
    """作業ツリーにある、 git の管理する物と追跡していない無視されない物（変異の仕組みの写しと同じ範囲）。"""
    out = rv._git_paths(root, "ls-files", "--cached", "--others", "--exclude-standard")
    return sorted({p for p in out if (root / p).is_file()})


# ------------------------------------------------------------------ workflow の変更
WORKFLOWS = ".github/workflows/"
#: 試験を流す行（workflow の変更が、 これと、 前からある install の行だけなら、 試験を足しただけとして選べる）
TEST_KINDS = ("unittest", "discover", "script")


def skeleton(plan) -> str:
    """workflow の、 試験を流す行と install の行と段の名前のほかの全部（job・needs・条件・env・時間の上限・action・
    試験でない行〔変異の表を流す行も〕）。 前と後で同じなら、 変えたのは試験の行（と install の行）だけ。"""
    out = []
    for j in plan.jobs:
        spec = {k: v for k, v in j["spec"].items() if k != "steps"}
        steps = []
        for st in j["spec"].get("steps", []):
            st = {k: v for k, v in st.items() if k != "name"}
            if "run" in st:
                st["run"] = [ln for ln in logical_lines(str(st["run"]))
                             if parse_line(ln)["kind"] not in (*TEST_KINDS, "install")]
                if st == {"run": []}:
                    continue
            steps.append(st)
        out.append([j["workflow"], j["name"], spec, steps, j["inputs"], sorted(j["needs"]), j.get("caller_if"),
                    j.get("workflow_env")])
    return json.dumps(sorted(out, key=lambda x: (x[0], x[1])), sort_keys=True, ensure_ascii=False, default=str)


def installs_of(plan, files: set, default_version: str) -> dict:
    return {v: sorted(set(lines)) for v, lines in read_workflow(plan, files, default_version).installs.items()}


def workflow_change(root: Path, changed: list, plan, base_plan, files: set, version: str) -> tuple:
    """変えた workflow のうち選べない物の (道, 理由) と、 前の workflow が流す試験の file（試験を足しただけなら）。"""
    paths = [p for p in changed if p.startswith(WORKFLOWS)]
    if not paths:
        return [], None
    dirty = set(rv._git_paths(root, "diff", "--name-only", "HEAD", "--", WORKFLOWS)) | \
        set(rv._git_paths(root, "ls-files", "--others", "--exclude-standard", "--", WORKFLOWS))
    if dirty:
        return [(p, "workflow の commit していない変更（読むのは HEAD の workflow）") for p in sorted(dirty)], None
    used = {j["workflow"] for j in plan.jobs} | {j["workflow"] for j in base_plan.jobs}
    stop = [(p, "Pull Request で動く workflow でない（再利用 workflow・Release など）")
            for p in paths if PurePosixPath(p).name not in used]
    if not stop and (skeleton(plan) != skeleton(base_plan)
                     or installs_of(plan, files, version) != installs_of(base_plan, files, version)):
        stop = [(p, "workflow の、 試験の行と前からある install の行のほかの所") for p in paths]
    return stop, (None if stop else read_workflow(base_plan, files, version).tests)


# ------------------------------------------------------------------ workflow の行
def is_test_name(name: str) -> bool:
    return fnmatch(name, "test_*.py") or fnmatch(name, "test_*.sh") or fnmatch(name, "*_test.py")


def logical_lines(text: str) -> list:
    """段の run の行（`\\` の継ぎを 1 行にし、 空の行と注釈の行を除く）。"""
    out = []
    for raw in text.replace("\\\n", " ").splitlines():
        s = raw.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


def parse_line(line: str) -> dict:
    """run の 1 行を読む。 kind は unittest・discover・script（試験の file を直に流す）・mutation・install・other。"""
    try:
        toks = shlex.split(line, comments=True)
    except ValueError:
        return {"kind": "other"}
    env = False
    while toks and _ASSIGN.match(toks[0]):
        toks.pop(0)
        env = True
    if not toks:
        return {"kind": "other"}
    head = toks[0]
    if head in ("pip", "pip3"):
        return {"kind": "install"} if toks[1:2] == ["install"] else {"kind": "other"}
    if head in ("bash", "sh"):
        rest = [t for t in toks[1:] if not t.startswith("-")]
        if rest and rest[0].endswith(".sh") and is_test_name(PurePosixPath(rest[0]).name):
            return {"kind": "script", "path": rest[0], "argv": [head, rest[0]], "env": env}
        return {"kind": "other"}
    if not _PY.match(head):
        return {"kind": "other"}
    i, flags = 1, []
    while i < len(toks) and toks[i].startswith("-") and toks[i] not in ("-m", "-c"):
        flags.append(toks[i])
        i += 1
    if i >= len(toks) or toks[i] == "-c":
        return {"kind": "other"}
    if toks[i] == "-m":
        mod, args = (toks[i + 1] if i + 1 < len(toks) else ""), toks[i + 2:]
        if mod == "pip":
            return {"kind": "install"} if args[:1] == ["install"] else {"kind": "other"}
        if mod == "unittest":
            return _parse_unittest(flags, args, env)
        return {"kind": "other"}
    script, args = toks[i], toks[i + 1:]
    name = PurePosixPath(script).name
    if name == "mutation_check.py":
        return {"kind": "mutation", "table": "core", "dir": str(PurePosixPath(script).parent)}
    if name == "mutation_engine.py" and args[:1] == ["self"]:
        return {"kind": "mutation", "table": "self", "dir": str(PurePosixPath(script).parent)}
    if is_test_name(name):
        return {"kind": "script", "path": script, "argv": ["python", *flags, script], "env": env}
    return {"kind": "other"}


def _parse_unittest(flags: list, args: list, env: bool) -> dict:
    if args[:1] == ["discover"]:
        opts, pos, start, pattern, top = [], [], ".", "test*.py", None
        j, rest = 0, args[1:]
        while j < len(rest):
            t = rest[j]
            if t in ("-s", "--start-directory") and j + 1 < len(rest):
                start, j = rest[j + 1], j + 2
            elif t in ("-p", "--pattern") and j + 1 < len(rest):
                pattern, j = rest[j + 1], j + 2
            elif t in ("-t", "--top-level-directory") and j + 1 < len(rest):
                top, j = rest[j + 1], j + 2
            elif t == "-k" and j + 1 < len(rest):
                opts, j = opts + [t, rest[j + 1]], j + 2
            elif t.startswith("-"):
                opts, j = opts + [t], j + 1
            else:
                pos, j = pos + [t], j + 1
        if pos:
            start = pos[0]
        if len(pos) > 1:
            pattern = pos[1]
        if len(pos) > 2:
            top = pos[2]
        return {"kind": "discover", "flags": flags, "opts": opts, "start": start, "pattern": pattern, "top": top,
                "env": env}
    opts, targets, j = [], [], 0
    while j < len(args):
        t = args[j]
        if t in _UNITTEST_VALUED and j + 1 < len(args):
            opts, j = opts + [t, args[j + 1]], j + 2
        elif t.startswith("-"):
            opts, j = opts + [t], j + 1
        else:
            targets, j = targets + [t], j + 1
    return {"kind": "unittest", "flags": flags, "opts": opts, "targets": targets, "env": env}


def module_file(files: set, dotted: str) -> "str | None":
    """`python -m unittest` の名前（module・クラス・試験）の file（根からの道）。 無ければ None。"""
    if dotted.endswith(".py"):
        p = PurePosixPath(dotted).as_posix()
        return p if p in files else None
    parts = dotted.split(".")
    for k in range(len(parts), 0, -1):
        base = "/".join(parts[:k])
        if f"{base}.py" in files:
            return f"{base}.py"
        if k == len(parts) and f"{base}/__init__.py" in files:
            return f"{base}/__init__.py"
    return None


def dotted_of(rel: str) -> "str | None":
    """根からの道の試験の file を `python -m unittest` の名前にする（置き場の名前が識別子でなければ None）。"""
    p = PurePosixPath(rel)
    parts = [*p.parts[:-1], p.stem]
    return ".".join(parts) if p.suffix == ".py" and all(s.isidentifier() for s in parts) else None


class Workflow:
    """workflow から読んだ、 試験の流し方・変異の表・venv に入れる行。"""

    def __init__(self):
        #: 試験の file → [(流す命令, どこの段か, 行の前の環境変数を捨てたか)]
        self.tests: dict = {}
        #: 変異の表（kind, dir）→ (どこの段か, Python の版)
        self.mutations: dict = {}
        #: Python の版 → install の行（初めに出た順）
        self.installs: dict = {}
        #: 試験の file の版
        self.version: dict = {}
        #: まとめて流す（`$MODS` などの名前の分からない）unittest の行があるか
        self.all_marker: list = []
        self.skipped_jobs: list = []
        self.other_steps = 0
        #: 流す静的な照らし（#673）: [{argv, what, where, ver}]（同じ版の同じ行は 1 つ）と、 それに当たる試験でない行の数
        self.static: list = []
        self.static_hits = 0
        #: 静的な照らしの形で流さない行: [(行, どこの段か, 理由)]
        self.static_skipped: list = []


def read_workflow(plan, files: set, default_version: str) -> Workflow:
    """`rv.plan_for` の job から、 試験の流し方を読む。"""
    w = Workflow()
    for j in plan.jobs:
        where_job = f"{j['workflow']} の job {j['name']}"
        if j.get("called"):
            w.skipped_jobs.append(where_job)
            continue
        ver = default_version
        for s in j["spec"]["steps"]:
            if str(s.get("uses", "")).split("@")[0] == "actions/setup-python":
                ver = rv._subst(str(s["with"]["python-version"]), rv.Expr({"inputs": j["inputs"], "env": {}}))
        for s in j["spec"]["steps"]:
            if "run" not in s:
                continue
            where = f"{where_job} の段「{s.get('name') or str(s['run']).strip().splitlines()[0][:40]}」"
            for line in logical_lines(str(s["run"])):
                got = parse_line(line)
                k = got["kind"]
                if k == "install":
                    lines = w.installs.setdefault(ver, [])
                    if line not in lines:
                        lines.append(line)
                elif k == "mutation":
                    w.mutations.setdefault((got["table"], got["dir"]), (where, ver))
                elif k == "script":
                    path = PurePosixPath(got["path"]).as_posix()
                    if path in files:
                        _add(w, path, got["argv"], where, got["env"], ver)
                elif k == "unittest":
                    _add_unittest(w, got, files, where, ver)
                elif k == "discover":
                    _add_discover(w, got, files, where, ver)
                else:
                    w.other_steps += 1
                    _add_static(w, j, s, line, where, ver)
    return w


def _add(w: Workflow, path: str, argv: list, where: str, env: bool, ver: str) -> None:
    if path not in w.tests:
        w.version[path] = ver
    w.tests.setdefault(path, []).append((argv, where, env))


def _add_unittest(w: Workflow, got: dict, files: set, where: str, ver: str) -> None:
    by_file: dict = {}
    for t in got["targets"]:
        if "$" in t:
            w.all_marker.append((where, ver))
            continue
        f = module_file(files, t)
        if f is not None:
            by_file.setdefault(f, []).append(t)
    for f, names in by_file.items():
        _add(w, f, ["python", *got["flags"], "-m", "unittest", *got["opts"], *names], where, got["env"], ver)


def _add_discover(w: Workflow, got: dict, files: set, where: str, ver: str) -> None:
    start = PurePosixPath(got["start"]).as_posix().strip("/")
    start = "" if start == "." else start
    for f in sorted(files):
        p = PurePosixPath(f)
        if (not start or f.startswith(start + "/")) and fnmatch(p.name, got["pattern"]):
            argv = ["python", *got["flags"], "-m", "unittest", "discover", "-s", got["start"], "-p", p.name,
                    *(["-t", got["top"]] if got["top"] else []), *got["opts"]]
            _add(w, f, argv, where, got["env"], ver)


def add_all_tests(w: Workflow, files: set) -> int:
    """`python -m unittest $MODS` のように名前の分からない行があれば、 名指しした試験の置き場の頭（無ければ tests）の
    下の `test_*.py` を、 その行が流す試験として足す（流し方は `python -m unittest <名前>`）。 足した数。"""
    if not w.all_marker:
        return 0
    where, ver = w.all_marker[0]
    tops = {PurePosixPath(f).parts[0] for f in w.tests if len(PurePosixPath(f).parts) > 1} or {"tests"}
    n = 0
    for f in sorted(files):
        p = PurePosixPath(f)
        if f in w.tests or p.parts[0] not in tops or not fnmatch(p.name, "test_*.py"):
            continue
        name = dotted_of(f)
        if name:
            _add(w, f, ["python", "-m", "unittest", name], where, False, ver)
            n += 1
    return n


# ------------------------------------------------------------------ 静的な照らし（#673）
#: 静的な照らしの道具（workflow の `python scripts/ci/<名前>.py` の形の行の、 根からの道。 試験と変異の表の行は除く）
STATIC_TOOL = re.compile(r"scripts/ci/[A-Za-z0-9_][A-Za-z0-9_.\-]*\.py")
#: 長い段と見る時間の上限（分）。 段の `timeout-minutes`（段に無ければ job の物。 どちらにも無ければ GitHub の既定）が超えれば流さない
STATIC_MINUTES = 10
GITHUB_MINUTES = 360
#: 秘密を使う印（段の run と、 段・job・workflow の env にあれば、 その段の静的な照らしを流さない）
SECRET_MARKS = ("secrets.", "github.token", "GITHUB_TOKEN", "GH_TOKEN")
#: 網を使う命令（段の install でない行の語にあれば、 その段の静的な照らしを流さない）と、 網を使う git・pip の命令
NET_COMMANDS = frozenset({"curl", "wget", "gh", "ssh", "scp", "sftp", "rsync", "nc", "ncat", "telnet", "ftp",
                          "apt", "apt-get", "brew", "npm", "npx", "yarn", "pnpm", "docker", "podman"})
NET_GIT = frozenset({"fetch", "pull", "push", "clone", "ls-remote", "remote", "submodule"})
NET_PIP = frozenset({"download", "install", "wheel"})
#: 行の語（網の命令を探す単位）と、 シェルでつなぐ字
_WORD = re.compile(r"[A-Za-z0-9_.+\-/]+")
_SHELL_OPS = frozenset("();<>|&")


def static_line(line: str) -> "dict | None":
    """run の 1 行が静的な照らしの形なら {what: ruff か tool, argv, why}。 形でなければ None。 形は、 ruff の行（`python -m
    ruff …`・`ruff …`）と、 `python <旗> scripts/ci/<名前>.py …` の行（試験と変異の表の行でない物）。 argv の頭の python は
    流すときに venv の物に替える（ruff も `python -m ruff` で流す）。 why は、 行の形で流さない理由か None。"""
    if parse_line(line)["kind"] != "other":
        return None
    try:
        toks = shlex.split(line, comments=True)
    except ValueError:
        return None
    env = False
    while toks and _ASSIGN.match(toks[0]):
        toks.pop(0)
        env = True
    if not toks:
        return None
    head = toks[0]
    if PurePosixPath(head).name == "ruff":
        what, argv = "ruff", ["python", "-m", "ruff", *toks[1:]]
    elif _PY.match(head):
        i, flags = 1, []
        while i < len(toks) and toks[i].startswith("-") and toks[i] not in ("-m", "-c"):
            flags.append(toks[i])
            i += 1
        if toks[i:i + 2] == ["-m", "ruff"]:
            what, argv = "ruff", ["python", *flags, "-m", "ruff", *toks[i + 2:]]
        elif i < len(toks) and STATIC_TOOL.fullmatch(PurePosixPath(toks[i]).as_posix()):
            what, argv = "tool", ["python", *flags, PurePosixPath(toks[i]).as_posix(), *toks[i + 1:]]
        else:
            return None
    else:
        return None
    why = None
    if env:
        why = "行の前の環境変数（この道具は渡さない）"
    elif "$" in line or "`" in line:
        why = "変数・式・命令の置き換え（この道具は env を渡さない）"
    elif _shell_joined(line):
        why = "シェルでつないだ行（|・;・&&・> など）"
    return {"what": what, "argv": argv, "why": why}


def _shell_joined(line: str) -> bool:
    """行にシェルでつなぐ字（引用の外の `|`・`;`・`&`・`>`・`<`・括弧）があるか（読めない行は、 ある側）。"""
    try:
        lex = shlex.shlex(line, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        return any(t and set(t) <= _SHELL_OPS for t in lex)
    except ValueError:
        return True


def uses_network(line: str) -> bool:
    """行が網を使うか（網の命令・網を使う git と pip の命令・URL の字。 語で見るので、 迷う形は使う側に倒す）。"""
    if "://" in line:
        return True
    words = {PurePosixPath(w).name for w in _WORD.findall(line)}
    return bool(words & NET_COMMANDS) or ("git" in words and bool(words & NET_GIT)) or \
        (bool(words & {"pip", "pip3"}) and bool(words & NET_PIP))


def static_step_problem(j: dict, s: dict) -> "str | None":
    """段と job が、 静的な照らしを流せない形なら理由（秘密・網・env・条件・置き場所・落ちても検査が落ちない・長い段）。"""
    run = str(s.get("run", ""))
    envs = [e for e in (s.get("env"), j["spec"].get("env"), j.get("workflow_env")) if e]
    text = run + json.dumps(envs, ensure_ascii=False, sort_keys=True, default=str)
    if any(m in text for m in SECRET_MARKS):
        return "秘密を使う段"
    for ln in logical_lines(run):
        if parse_line(ln)["kind"] != "install" and uses_network(ln):
            return "網を使う段"
    if envs:
        return "env のある段・job・workflow（この道具は env を渡さない）"
    if s.get("if") is not None or j["spec"].get("if") is not None or j.get("caller_if") is not None:
        return "条件のある段・job（この道具は条件を見ない）"
    if s.get("working-directory"):
        return "working-directory のある段"
    if s.get("continue-on-error"):
        return "落ちても検査が落ちない段（continue-on-error）"
    minutes = s.get("timeout-minutes") or j["spec"].get("timeout-minutes") or GITHUB_MINUTES
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
        return "時間の上限を読めない段"
    if minutes > STATIC_MINUTES:
        return f"長い段（時間の上限 {minutes:g} 分。 {STATIC_MINUTES} 分を超える）"
    return None


def _add_static(w: Workflow, j: dict, s: dict, line: str, where: str, ver: str) -> None:
    got = static_line(line)
    if got is None:
        return
    why = got["why"] or static_step_problem(j, s)
    if why:
        w.static_skipped.append((line, where, why))
        return
    w.static_hits += 1
    if not any(x["argv"] == got["argv"] and x["ver"] == ver for x in w.static):
        w.static.append({"argv": got["argv"], "what": got["what"], "where": where, "ver": ver})


# ------------------------------------------------------------------ 関わりの解析
class Graph:
    """作業ツリーのファイルの import と、 中に書いた名前。"""

    def __init__(self, root: Path, files: list):
        self.root = root
        self.files = set(files)
        self.roots = [()] + ([("src",)] if any(f.startswith("src/") for f in files) else [])
        self.py = [f for f in files if f.endswith(".py")]
        self._text: dict = {}
        self._imports: dict = {}
        self._prefixes: dict = {}
        self._keys: dict = {}

    def text(self, rel: str) -> str:
        """ファイルの中身（大きい物と、 NUL のある物〔画像など〕は空とみなす）。"""
        if rel not in self._text:
            try:
                path = self.root / rel
                data = path.read_bytes() if path.stat().st_size <= TEXT_MAX else b""
            except OSError:
                data = b""
            self._text[rel] = "" if b"\0" in data[:8000] else data.decode("utf-8", errors="replace")
        return self._text[rel]

    def _dotted(self, parts: list) -> set:
        """置き場の部分の並びを、 根と `src/` からの点の名前にする（識別子でない部分があれば作らない）。"""
        out = set()
        for r in self.roots:
            sub = parts[len(r):]
            if tuple(parts[:len(r)]) == r and sub and all(s.isidentifier() for s in sub):
                out.add(".".join(sub))
        return out

    def module_names(self, rel: str) -> set:
        """rel の `.py` を読み込むときの名前（根と `src/` からの点の名前、 file の名前だけの名前）。"""
        p = PurePosixPath(rel)
        if p.suffix != ".py":
            return set()
        parts = [*p.parts[:-1], p.stem]
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            return set()
        out = self._dotted(parts)
        if parts[-1].isidentifier() and parts[-1] not in STDLIB:
            out.add(parts[-1])
        return out

    def imports(self, rel: str) -> set:
        """rel が読み込む module の名前（相対の import は置き場から解き、 `from a import b` は a と a.b。 rel を module
        として読み込むときに読まれる上のパッケージも）。 読めない（文法の誤りの）ファイルは、 上のパッケージだけ。"""
        if rel in self._imports:
            return self._imports[rel]
        names: set = set()
        try:
            tree = ast.parse(self.text(rel))
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        here = list(PurePosixPath(rel).parts[:-1])
        for node in ast.walk(tree) if tree is not None else ():
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    if node.level - 1 > len(here):
                        continue
                    up = here[:len(here) - (node.level - 1)] + (node.module.split(".") if node.module else [])
                    bases = self._dotted(up) | ({up[-1]} if up and up[-1].isidentifier() else set())
                else:
                    bases = {node.module} if node.module else set()
                for base in bases:
                    names.add(base)
                    names |= {f"{base}.{a.name}" for a in node.names if a.name != "*"}
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                f = node.func
                fname = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
                if fname in ("import_module", "__import__"):
                    names.add(node.args[0].value)
        for name in self.module_names(rel):
            parts = name.split(".")
            names |= {".".join(parts[:k]) for k in range(1, len(parts))}
        self._imports[rel] = names
        return names

    def needles(self, rel: str, direct: bool) -> set:
        """rel を名指しする書き方。 変えたファイルは根からの道・file の名前・2 つ以上の点の module の名前、 import で関わる
        ファイルは道と点の名前だけ（file の名前は、 ほかのファイルと同じ名前が多い）。 ありふれた名前（`GENERIC_NAMES`）は
        道だけ。 変異の表（`TABLE_NAMES`）は書き方で選ばない（表の変更は変異の行で選び、 試験の説明に表の名前がよく出る）。"""
        name = PurePosixPath(rel).name
        if name in TABLE_NAMES:
            return set()
        out = {rel} | {n for n in self.module_names(rel) if "." in n}
        return out | {name} if direct and name not in GENERIC_NAMES else out

    def prefixes(self, rel: str) -> set:
        """rel が読み込む名前と、 その上のパッケージの名前（`a.b.c` なら a・a.b・a.b.c）。"""
        if rel not in self._prefixes:
            out = set()
            for n in self.imports(rel):
                parts = n.split(".")
                out |= {".".join(parts[:k]) for k in range(1, len(parts) + 1)}
            self._prefixes[rel] = out
        return self._prefixes[rel]

    def keys(self, rel: str) -> set:
        """中に書いた語（英数字と `_./-` の並び）の、 頭か `/` の後から始まり、 終わりか `.`・`/`・`-` の前で切れる部分。
        書き方の名指しは、 この集まりに書き方があるかで見る（前後が名前の字でない所に書いたのと同じ）。"""
        if rel not in self._keys:
            out = set()
            for tok in _TOKEN.findall(self.text(rel)):
                starts = [0] + [i + 1 for i, c in enumerate(tok) if c == "/"]
                ends = [j for j, c in enumerate(tok) if c in "./-"] + [len(tok)]
                out |= {tok[a:b] for a in starts for b in ends if b > a}
            self._keys[rel] = out
        return self._keys[rel]

    def _hit_import(self, f: str, mods: dict) -> "tuple | None":
        common = self.prefixes(f) & mods.keys()
        if not common:
            return None
        pre = min(common, key=lambda n: (-n.count("."), n))
        return ("import", mods[pre], pre)

    def _hit_word(self, f: str, words: dict) -> "str | None":
        common = self.keys(f) & words.keys()
        if common:
            return min(common, key=lambda n: (-len(n), n))
        odd = [w for w in words if not _TOKEN.fullmatch(w)]
        return next((w for w in sorted(odd) if w in self.text(f)), None)

    def reach(self, start: list, scan: set, test_side: set) -> dict:
        """start（変えたファイル）から関わるファイル → 理由 (種類, 元のファイル, 書き方)。 種類は 変えた・import・名指し。

        ・import: 関わるファイルを読み込む `.py`（間の module も辿る）
        ・名指し: 変えたファイルと、 import で関わる製品のコード（試験の側でないファイル）の書き方（`needles`）を中に書いて
          いる、 試験の側のファイル（test_side。 `.html` を読む試験・`python -m` で流す試験など）。 試験の側でないファイル
          （製品のコード）の中の名前は数えない（一覧や説明に module の名前を書く共通の module から import を辿ると、
          ほとんど全部の試験になった）。 パッケージの `__init__.py` と変異の表の file（`TABLE_NAMES`）の中の名前も数えない
          （`__init__.py` は下の全部の module が読み込み、 表は全部の行の道を書く）"""
        why: dict = {p: ("変えた", None, None) for p in start}
        direct = set(start)
        new = list(start)
        py = sorted(f for f in scan if f.endswith(".py"))
        side = sorted(f for f in scan if f in test_side and PurePosixPath(f).name not in TABLE_NAMES | {"__init__.py"})
        while new:
            mods: dict = {}
            words: dict = {}
            for p in new:
                for m in self.module_names(p):
                    mods.setdefault(m, p)
                if p in direct or p not in test_side:          # 試験の側のファイルの道は、 ほかの試験の説明によく出る
                    for n in self.needles(p, p in direct):
                        words.setdefault(n, p)
            new = []
            for f in py:
                if f not in why:
                    hit = self._hit_import(f, mods)
                    if hit:
                        why[f] = hit
                        new.append(f)
            for f in side:
                if f not in why:
                    w = self._hit_word(f, words)
                    if w is not None:
                        why[f] = ("名指し", words[w], w)
                        new.append(f)
        return why


def test_side(rel: str, tests: dict) -> bool:
    """試験の側のファイル（workflow が流す試験か、 `tests`・`test` の置き場の下の物）。"""
    return rel in tests or any(part in ("tests", "test") for part in PurePosixPath(rel).parts[:-1])


def depth(why: dict, f: str) -> int:
    """変えたファイルから f までの段の数（変えたファイルは 0）。"""
    n = 0
    while why[f][0] != "変えた" and n < len(why):
        f, n = why[f][1], n + 1
    return n


def chain(why: dict, f: str, limit: int = 6) -> str:
    """選んだ理由の鎖（f ← … ← 変えたファイル）。"""
    out, cur = [], f
    for _ in range(limit):
        kind, src, word = why[cur]
        if kind == "変えた":
            out.append(f"{cur} を変えた")
            break
        out.append(f"{src} を import（{word}）" if kind == "import" else f"「{word}」を中に書いている（{src}）")
        cur = src
    return " ← ".join(out)


# ------------------------------------------------------------------ 変異の表
def dump_rows(python: str, root: Path, kind: str, d: str, env: dict) -> list:
    """表の行（説明, 対象, 置換前, 置換後, 検査）を、 root の表の file を動かして読む。"""
    with tempfile.TemporaryDirectory(prefix="msc-dump-") as td:
        out = Path(td) / "rows.json"
        p = subprocess.run([python, "-c", DUMP, d, kind, str(out)], cwd=str(root), env=env,
                           capture_output=True, text=True, timeout=300)
        if p.returncode or not out.is_file():
            tail = "\n".join(((p.stdout or "") + (p.stderr or "")).strip().splitlines()[-8:])
            raise Stop(f"変異の表を読めません（{d}）:\n{tail}")
        rows = json.loads(out.read_text(encoding="utf-8"))
    if not all(isinstance(r, list) and len(r) == 5 for r in rows):
        raise Stop(f"変異の表の行の形が違います（{d}）")
    return rows


def reads_canonical(table_text: str) -> bool:
    """写しを持たない Core の表か（表の file が `DOT_GITHUB` を書く）。 表の置き場に仕組みの写しが無いときだけ使う（#509）。"""
    return DOT_GITHUB in table_text


def base_rows(python: str, root: Path, merge_base: str, kind: str, d: str, env: dict) -> "list | None":
    """merge-base の版の表の行。 その版に表が無い・読めないときは None。 その版の表が写しを持たない表で、 `DOT_GITHUB` を
    渡すとき（env にあるとき）は、 仕組みの写しを置かずに、 表だけで読む（#509）。"""
    names = ["mutation_engine.py"] + ([] if kind == "self" else ["mutation_check.py"])
    with tempfile.TemporaryDirectory(prefix="msc-base-") as td:
        got = {}
        for n in names:
            p = subprocess.run(["git", "-C", str(root), "show", f"{merge_base}:{d}/{n}"], capture_output=True)
            got[n] = None if p.returncode else p.stdout
        table = got.get("mutation_check.py")
        if (got["mutation_engine.py"] is None and table is not None and DOT_GITHUB in env
                and reads_canonical(table.decode("utf-8", "replace"))):
            del got["mutation_engine.py"]
        for n, data in got.items():
            if data is None:
                return None
            (Path(td) / d).mkdir(parents=True, exist_ok=True)
            (Path(td) / d / n).write_bytes(data)
        try:
            return dump_rows(python, Path(td), kind, d, env)
        except (Stop, subprocess.TimeoutExpired):
            return None


def check_files(files: set, check: str) -> set:
    """変異の行の検査が名指しする試験の file。"""
    if check.startswith("script:"):
        return {check.split(":", 1)[1]}
    return {f for f in (module_file(files, n) for n in check.split()) if f}


def select_rows(rows: list, before: "list | None", changed: set, files: set) -> dict:
    """選んだ行の番号 → 理由（(a) 変えたファイルを壊す・(b) 変えた試験が捉える・(c) 表に足した・直した）。"""
    old: dict = {}
    for r in before or []:
        old[tuple(r)] = old.get(tuple(r), 0) + 1
    out: dict = {}
    for i, r in enumerate(rows):
        label, rel, _b, _a, check = r
        why = []
        if rel in changed:
            why.append(f"変えたファイル {rel} を壊す")
        caught = sorted(check_files(files | changed, check) & changed)
        if caught:
            why.append(f"変えた試験 {', '.join(caught)} が捉える")
        if before is not None:
            if old.get(tuple(r), 0):
                old[tuple(r)] -= 1
            else:
                why.append("表に足した・直した行")
        if why:
            out[i] = why
    return out


def split_rows(rows: list, picked: list, parts: int) -> list:
    """選んだ行を、 同じ検査の行をまとめて parts に分ける（行の多い組から、 軽い方へ）。"""
    groups: dict = {}
    for i in picked:
        groups.setdefault(rows[i][4], []).append(i)
    parts = max(1, min(parts, len(groups)))
    out: list = [[] for _ in range(parts)]
    for ix in sorted(groups.values(), key=lambda g: (-len(g), g[0])):
        min(out, key=len).extend(ix)
    return [sorted(p) for p in out if p]


# ------------------------------------------------------------------ venv
def _referenced(line: str, root: Path) -> list:
    """install の行が読むファイル（requirements・constraints など。 根からの道で、 あるものだけ）。"""
    out = []
    try:
        toks = shlex.split(line)
    except ValueError:
        toks = line.split()
    for t in toks:
        for part in re.split(r"[=()$'\"]", t):
            part = part.strip()
            if part and not part.startswith("-") and (root / part).is_file() and part not in out:
                out.append(part)
    return out


def venv_key(slug: str, ver: str, lines: list, root: Path) -> str:
    h = hashlib.sha256(f"{VENV_FORMAT}\n{slug}\n{ver}\n".encode("utf-8"))
    for line in lines:
        h.update(b"line\0" + line.encode("utf-8") + b"\0")
        for ref in _referenced(line, root):
            h.update(b"file\0" + ref.encode("utf-8") + b"\0" + (root / ref).read_bytes() + b"\0")
    return h.hexdigest()[:16]


def cache_root() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mirumeai" / "scoped-check"


def ensure_venv(slug: str, ver: str, interp: str, lines: list, root: Path, env: dict, held: list,
                wait_limit: float = VENV_WAIT) -> tuple:
    """使い回す venv（無ければ作る）。 (venv の道, 作った・使い回した, 秒)。 使う間は錠を共有で持つ（held に置く）。"""
    base = cache_root()
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    prefix = f"{hashlib.sha256(slug.encode('utf-8')).hexdigest()[:12]}-{ver}-"
    d = base / (prefix + venv_key(slug, ver, lines, root))
    lock = os.open(str(d) + ".lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    held.append(lock)
    t0 = time.monotonic()
    # 使う間は共有の錠（できあがった venv は、 同じ Repository の別の検査と同時に使える）。 印が無ければ、 排他の錠を取って
    # 作り、 作り終えたら共有に戻す。 錠はどちらも待たずに取り、 取れなければ 1 秒ずつ待って取り直す（ほかの検査が作って
    # いれば、 作り終えて印が付いた後に共有で使う。 排他の錠を待つと、 作り終えて共有で使っている検査の終わりまで待つ
    # ことになる）。 待つのは wait_limit 秒まで
    status, build = "使い回した", False
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            if (d / VENV_MARK).is_file():
                break
            fcntl.flock(lock, fcntl.LOCK_UN)
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            build = not (d / VENV_MARK).is_file()
            if not build:
                fcntl.flock(lock, fcntl.LOCK_SH)
            break
        except BlockingIOError:
            if time.monotonic() - t0 > wait_limit:
                raise Stop(f"ほかの検査が venv（Python {ver}）を作り終えるのを {wait_limit:.0f} 秒待ちましたが、 終わりません")
            time.sleep(1)
    if build:
        status = "作った"
        if d.exists():
            shutil.rmtree(d)
        log = []
        p = subprocess.run([interp, "-m", "venv", str(d)], capture_output=True, text=True, env=env)
        log.append(p.stdout + p.stderr)
        ok = p.returncode == 0
        venv_env = dict(env, VIRTUAL_ENV=str(d), PATH=str(d / "bin") + os.pathsep + env.get("PATH", ""),
                        PIP_DISABLE_PIP_VERSION_CHECK="1")
        for line in lines if ok else []:
            p = subprocess.run(["bash", "-e", "-c", line], cwd=str(root), env=venv_env, capture_output=True, text=True)
            log.append(f"$ {line}\n{p.stdout}{p.stderr}")
            if p.returncode:
                ok = False
                break
        if not ok:
            shutil.rmtree(d, ignore_errors=True)
            tail = "\n".join("\n".join(log).strip().splitlines()[-TAIL:])
            raise Stop(f"venv を作れません（Python {ver}）:\n{tail}")
        (d / VENV_MARK).write_text(json.dumps({"slug": slug, "version": ver, "lines": lines}, ensure_ascii=False),
                                   encoding="utf-8")
    fcntl.flock(lock, fcntl.LOCK_SH)
    # 同じ Repository と版の前の venv を消す（使っている物は、 錠を取れないので消さない）
    for other in sorted(base.glob(prefix + "*.lock")):
        dd = Path(str(other)[:-len(".lock")])
        if dd == d:
            continue
        fd = os.open(str(other), os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            continue
        try:
            shutil.rmtree(dd, ignore_errors=True)
            other.unlink()
        finally:
            os.close(fd)
    return d, status, time.monotonic() - t0


# ------------------------------------------------------------------ 流す
class Copies:
    """作業ツリーの写し（変異の仕組みの `copy_repo`。 git の管理する物と、 追跡していない無視されない物を写して git にする）。
    試験と変異の組は、 写し 1 つを 1 つずつ使う（流し終えたら次の物が使う。 正本の検査の job の中の段と同じ）。"""

    def __init__(self, work: Path, root: Path):
        self.work, self.root, self.n = work, root, 0
        self.free: "queue.Queue[Path]" = queue.Queue()
        self.lock = threading.Lock()

    def make(self) -> Path:
        with self.lock:
            self.n += 1
            place = self.work / f"w{self.n:02d}"
        for sub in ("home", "temp"):
            (place / sub).mkdir(parents=True)
        me.copy_repo(me.Table(rows=(), root=self.root, seconds=place / "none.json"), place / "repo")
        # 写しの git は、 写した物を全部追跡する（copy_repo の `git add -A` は、 無視の設定に当たるのに追跡している物〔`git add
        # -f` で足した README など〕を追跡しない。 正本の検査の clone では追跡しているので、 その物を見る試験が写しでだけ落ちた）
        subprocess.run(["git", "add", "-A", "-f"], cwd=str(place / "repo"), capture_output=True, env=me.git_free_env())
        return place

    def take(self) -> Path:
        try:
            return self.free.get_nowait()
        except queue.Empty:
            return self.make()

    def give(self, place: Path) -> None:
        self.free.put(place)


def item_env(base_env: dict, place: Path, venv: "Path | None", slug: str) -> dict:
    """写しで流す処理の環境（正本の検査の job と同じく、 仮の HOME・TMPDIR と GITHUB_WORKSPACE を写しに向ける）。"""
    env = dict(base_env)
    env.update({"HOME": str(place / "home"), "TMPDIR": str(place / "temp"), "RUNNER_TEMP": str(place / "temp"),
                "GITHUB_WORKSPACE": str(place / "repo"), "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_REPOSITORY": slug})
    if venv is not None:
        env.update({"VIRTUAL_ENV": str(venv), "PATH": str(venv / "bin") + os.pathsep + env.get("PATH", "")})
    return env


def run_cmd(argv: list, cwd: Path, env: dict, log: Path, timeout: float) -> tuple:
    """処理の組で流す（止めたとき・時間の上限・終わった後に、 組ごと止める）。 (通ったか, 秒, 時間の上限で止めたか)。"""
    t0 = time.monotonic()
    with open(log, "wb") as fh:
        proc = rv._start(argv, cwd=str(cwd), env=env, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if proc is None:
            fh.write("止めたので流しません\n".encode("utf-8"))
            return False, 0.0, False
        late = False
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            late = True
            rv._kill_group(proc.pid)
            rc = proc.wait()
            fh.write(f"\n時間の上限（{timeout:.0f} 秒）を過ぎたので止めました\n".encode("utf-8"))
        finally:
            rv._kill_group(proc.pid)
            with rv._LOCK:
                rv._GROUPS.discard(proc.pid)
    return rc == 0 and not late, time.monotonic() - t0, late


def tail_of(log: Path) -> list:
    """記録の終わりの行（行を崩す字は escape する）。"""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").rstrip().splitlines()
    except OSError:
        return []
    return [rv._show(x)[:300] for x in lines[-TAIL:]]


def show_cmd(argv: list) -> str:
    return rv._show(" ".join(shlex.quote(a) for a in argv))


def others_using() -> "int | None":
    """ほかの正本の検査が今使っている枠の数（正本の検査の道具の数え方。 枠は取らない）。 数えられなければ None。"""
    state: dict = {}
    try:
        return rv._others_using(state)
    except OSError:
        return None
    finally:
        for e in list(state.get("locks", [])):
            rv._drop(state, e["fd"])
        if state.get("dir_fd") is not None:
            os.close(state["dir_fd"])


# ------------------------------------------------------------------ main
def _bootstrap_yaml() -> None:
    """PyYAML が無ければ、 正本の検査の道具用の venv（同じ置き場。 無ければ作る）で、 この道具を流し直す。"""
    if rv.yaml is not None:
        return
    if os.environ.get(rv.BOOTSTRAP_ENV):
        sys.exit("PyYAML を入れた venv でも読み込めませんでした。 道具用の venv を消して流し直してください")
    venv = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mirumeai" / "required-verification-venv"
    py = venv / "bin" / "python"
    try:
        if not py.exists():
            print(f"PyYAML が無いので、 道具用の venv を作ります: {venv}", file=sys.stderr)
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        if subprocess.run([str(py), "-c", "import yaml"], capture_output=True).returncode:
            subprocess.run([str(py), "-m", "pip", "install", "--quiet", "pyyaml"], check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"道具用の venv を作れませんでした（{e}）。 Python の venv と pip が要ります", file=sys.stderr)
        sys.exit(2)
    os.execve(str(py), [str(py), str(Path(__file__).resolve()), *sys.argv[1:]],
              dict(os.environ, **{rv.BOOTSTRAP_ENV: "1"}))


def _args(argv: "list | None") -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="変えた所に関わる試験と変異の行だけと、 workflow の静的な照らしを、 正本の検査の前に手元で先に流す"
                    "（Required Verification ではない）")
    ap.add_argument("repo", help="作業ツリー（commit していない変更も入る）")
    ap.add_argument("--base", default="origin/main", help="比べる基準（既定 origin/main。 HEAD との merge-base から比べる）")
    ap.add_argument("--canonical-ref", default="origin/main",
                    help="再利用 workflow を読む、 この道具の clone の ref（既定 origin/main。 無ければ HEAD）")
    ap.add_argument("--venv", help="使う venv（そのまま使い、 何も入れない）。 渡さなければ workflow の行で作って使い回す")
    ap.add_argument("--python", action="append", default=[], metavar="版=道",
                    help="venv を作る Python（既定は PATH の python<版>）")
    ap.add_argument("--all-tests", action="store_true",
                    help="workflow が名指しする試験の全部を、 変異なしで流す（選べない変更でも止まらない）")
    ap.add_argument("--no-mutations", action="store_true", help="変異の行を流さない")
    ap.add_argument("--no-static", action="store_true",
                    help="静的な照らし（workflow の ruff と scripts/ci の照らしの行。 既定で、 変えた所によらず流す）を流さない")
    ap.add_argument("--fail-fast", action="store_true", help="落ちた物が出たら、 まだ始めていない物を流さない")
    ap.add_argument("--jobs", type=int, default=None, metavar="N", help="同時に流す数（既定は機械とほかの検査に合わせる）")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, metavar="秒",
                    help=f"試験 1 つ・変異の組 1 つの時間の上限（既定 {DEFAULT_TIMEOUT}）")
    ap.add_argument("--nice", type=int, default=rv.DEFAULT_NICE, metavar="N",
                    help=f"優先度を下げる nice の値（既定 {rv.DEFAULT_NICE}。 0 から {rv.NICE_MAX}。 今の値以上なら変えない）")
    ap.add_argument("--list", action="store_true", help="選ぶだけで流さない（変異の表を読むために、 写しの表の file は動かす）")
    ap.add_argument("--keep", action="store_true", help="写しと記録を消さずに残す")
    a = ap.parse_args(argv)
    if a.jobs is not None and a.jobs < 1:
        ap.error("--jobs は 1 以上にしてください")
    if a.timeout < 1:
        ap.error("--timeout は 1 以上（秒）にしてください")
    if not 0 <= a.nice <= rv.NICE_MAX:
        ap.error(f"--nice は 0 から {rv.NICE_MAX} の整数にしてください")
    return a


def main(argv: "list | None" = None) -> int:
    a = _args(argv)
    try:
        rv._lower_priority(a.nice)
    except OSError:
        pass                                        # 下げられなくても流す（正本の検査ではないので、 止めない）
    _bootstrap_yaml()
    state: dict = {"work": None, "held": []}
    old = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}

    def interrupted(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        return _main(a, state)
    except KeyboardInterrupt:
        rv._stop_all()
        _say("\n止めました（流していた処理の組を止めました）")
        _say(NOT_RV)
        return 130
    except (Stop, rv.Unsupported) as e:
        first, *rest = str(e).splitlines() or [""]
        print(f"流せません: {rv._show(first)}", file=sys.stderr)
        for ln in rest:
            print(f"        | {rv._show(ln)}", file=sys.stderr)
        _say(NOT_RV)
        return 2
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        for fd in state["held"]:
            try:
                os.close(fd)
            except OSError:
                pass
        if state["work"] is not None and not a.keep:
            shutil.rmtree(state["work"], ignore_errors=True)
        rv._STOP.clear()


def _work_dir() -> Path:
    """写しと記録の一時の置き場（本人だけ。 試験が作る Unix ソケットの道が長くならないよう、 正本の検査と同じ長さの上限）。"""
    work = Path(tempfile.mkdtemp(prefix="msc-"))
    if len(str(work).encode("utf-8")) > rv.WORK_PATH_MAX:
        shutil.rmtree(work, ignore_errors=True)
        work = Path(tempfile.mkdtemp(prefix="msc-", dir="/tmp"))
    return work


def _main(a: argparse.Namespace, state: dict) -> int:
    t_start = time.monotonic()
    root = Path(rv._git(Path(a.repo), "rev-parse", "--show-toplevel"))
    head = rv._git(root, "rev-parse", "--verify", "HEAD^{commit}")
    try:
        base_sha = rv._git(root, "rev-parse", "--verify", f"{a.base}^{{commit}}")
    except rv.Unsupported:
        raise Stop(f"基準 {a.base} がありません（先に git fetch してください）") from None
    merge_base = rv._git(root, "merge-base", base_sha, head, check=False)
    if not merge_base:
        raise Stop(f"{a.base} と HEAD に共通の祖先がありません")
    slug, _url = rv._slug(root)
    dirty = bool(rv._git(root, "status", "--porcelain", "--untracked-files=normal", check=False))
    changed = changed_files(root, merge_base)
    files = tree_files(root)
    fileset = set(files)

    _say(f"===== 先に流す検査（Required Verification ではありません）: {rv._show(slug)}")
    _say(f"head: {head[:12]}（commit していない変更: {'あり' if dirty else 'なし'}）・基準 {rv._show(a.base)} "
         f"{base_sha[:12]}・merge-base {merge_base[:12]}")
    _say(f"変えたファイル: {len(changed)}")

    # workflow（Pull Request で動く物）を、 正本の検査の道具で読む（HEAD の物。 変えたときは merge-base の物とも比べる）
    canonical = HERE.parents[1]
    try:
        canonical_sha = rv._git(canonical, "rev-parse", "--verify", f"{a.canonical_ref}^{{commit}}")
    except rv.Unsupported:
        canonical_sha = rv._git(canonical, "rev-parse", "--verify", "HEAD^{commit}")
    base_branch = re.sub(r"^(?:refs/remotes/)?origin/", "", a.base)
    plan = rv.plan_for(root, head, canonical, canonical_sha, base_branch, changed, slug)
    if not plan.jobs:
        raise Stop("Pull Request で動く workflow がありません")
    versions = sorted(plan.pythons) or [f"{sys.version_info[0]}.{sys.version_info[1]}"]
    stop = unselectable(changed, worktree_reader(root, merge_base))
    base_tests = None
    if any(p.startswith(WORKFLOWS) for p in changed):
        try:
            base_plan = rv.plan_for(root, merge_base, canonical, canonical_sha, base_branch, changed, slug)
        except rv.Unsupported as e:
            stop.append((WORKFLOWS, f"merge-base の workflow を読めない（{e}）"))
        else:
            got, base_tests = workflow_change(root, changed, plan, base_plan, fileset, versions[0])
            stop += got
    if stop and not a.all_tests:
        _say("選べない変更があります（変えた所から関わる物を選べません）:")
        for p, why in stop[:SHOW_MAX]:
            _say(f"  {rv._show(p)}（{why}）")
        if len(stop) > SHOW_MAX:
            _say(f"  ほか {len(stop) - SHOW_MAX}")
        _say("結果: 選べない（何も流していません）。 正本の検査（run_required_verification.py）を全部流してください"
             "（試験だけを先に流すなら --all-tests）")
        _say(NOT_RV)
        return 3
    if stop:
        _say(f"注意: 選べない変更が {len(stop)} あります（{', '.join(rv._show(p) for p, _w in stop[:5])}"
             f"{' ほか' if len(stop) > 5 else ''}）。 正本の検査を全部流してください")

    wf = read_workflow(plan, fileset, versions[0])
    added = add_all_tests(wf, fileset)
    static = [] if a.no_static else wf.static           # 静的な照らし（変えた所によらず流す。 #673）
    # 写しを持たない Core の表（#509）: 仕組みはこの道具の clone の物を読み、 試験と変異の行を流す環境に、 この道具の
    # clone の根を渡す（workflow の段は正本を取って渡すが、 この道具は段の env を使わないので、 ここで渡す）
    canon_tables = {(kind, d) for kind, d in wf.mutations
                    if kind == "core" and f"{d}/mutation_check.py" in fileset and f"{d}/mutation_engine.py" not in fileset
                    and reads_canonical((root / d / "mutation_check.py").read_text(encoding="utf-8", errors="replace"))}
    if canon_tables:
        _say(f"変異の確かめの仕組み: 表（{', '.join(rv._show(d) for _k, d in sorted(canon_tables))} の mutation_check.py）は"
             f"写しを持たないので、 この道具の clone の物を読みます（試験と変異の行に {DOT_GITHUB} でこの道具の clone の根を"
             "渡す）")

    # 写し（変異の表を読むのも、 試験と変異を流すのも写しの中。 作業ツリーでは何も動かさない）
    state["work"] = work = _work_dir()
    copies = Copies(work, root)
    first = copies.make()
    base_env = rv._base_env(Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"))
    if canon_tables:
        base_env[DOT_GITHUB] = str(canonical)

    # 選ぶ
    graph = Graph(root, files)
    picked: dict = {}           # 試験の file → 理由の文
    near: dict = {}             # 試験の file → 変えたファイルからの段の数（近い物から流す）
    if a.all_tests:
        picked = {f: "workflow が名指しする（--all-tests）" for f in wf.tests}
    else:
        side = {f for f in files if test_side(f, wf.tests)}
        why = graph.reach(changed, set(graph.py) | set(wf.tests) | side, side)
        picked = {f: chain(why, f) for f in wf.tests if f in why}
        near = {f: depth(why, f) for f in picked}
        if base_tests is not None:
            # workflow に試験を足した・流し方を変えた（試験の行だけの変更）。 足した試験も選ぶ
            for f in wf.tests:
                if f not in picked and (f not in base_tests or base_tests[f] != wf.tests[f]):
                    picked[f], near[f] = "workflow で流し方を足した・変えた試験", 0
    unlisted = sorted(f for f in changed if is_test_name(PurePosixPath(f).name) and f in fileset and f not in wf.tests
                      and test_side(f, {}))
    rows_all: dict = {}
    rows_picked: dict = {}      # (表の種類, 置き場) → {行の番号: 理由}
    if not a.all_tests and not a.no_mutations:
        dump_env = dict(item_env(base_env, first, None, slug), PYTHONDONTWRITEBYTECODE="1")
        for (kind, d), (_where, _ver) in sorted(wf.mutations.items()):
            table_file = f"{d}/mutation_check.py" if kind == "core" else f"{d}/mutation_engine.py"
            if table_file not in fileset:
                continue
            if f"{d}/mutation_engine.py" not in fileset and (kind, d) not in canon_tables:
                _say(f"注意: 変異の表（{table_file}）が、 仕組みを分ける前の形（{d}/mutation_engine.py も {DOT_GITHUB} の"
                     "読み方も無い）なので、 変異の行は選びません")
                continue
            rows = dump_rows(sys.executable, first / "repo", kind, d, dump_env)
            before: "list | None" = None          # 表の file を変えていなければ、 足した・直した行は無い
            if table_file in changed:
                before = base_rows(sys.executable, root, merge_base, kind, d, dump_env)
                if before is None:
                    _say(f"注意: 基準の版の変異の表（{table_file}）を読めないので、 表に足した・直した行は選べません")
            rows_all[(kind, d)] = rows
            rows_picked[(kind, d)] = select_rows(rows, before, set(changed), fileset)
    n_rows = sum(len(v) for v in rows_picked.values())

    # 選んだ物を出す
    _say(f"workflow が流す試験: {len(wf.tests)}"
         + (f"（名前を書かずにまとめて流す行の分 {added} を含む）" if added else "") + f"・選んだ試験: {len(picked)}")
    for f in sorted(picked)[:SHOW_MAX]:
        argv, where, env = wf.tests[f][0]
        _say(f"  {rv._show(f)}")
        _say(f"      理由: {rv._show(picked[f])}")
        _say(f"      流し方: {show_cmd(argv)}（{rv._show(where)}{'。 行の前の環境変数は渡さない' if env else ''}）")
    if len(picked) > SHOW_MAX:
        _say(f"  ほか {len(picked) - SHOW_MAX}")
    for (kind, d), sel in sorted(rows_picked.items()):
        rows = rows_all[(kind, d)]
        _say(f"変異の表（{d} の {'mutation_engine.py self' if kind == 'self' else 'mutation_check.py'}）: "
             f"全部 {len(rows)} 行・選んだ行: {len(sel)}")
        for i in sorted(sel)[:SHOW_MAX]:
            _say(f"  行 {i + 1}: {rv._show(rows[i][0])[:120]}")
            _say(f"      理由: {rv._show('・'.join(sel[i]))}")
        if len(sel) > SHOW_MAX:
            _say(f"  ほか {len(sel) - SHOW_MAX} 行")
    if not wf.mutations and not a.all_tests and not a.no_mutations:
        _say("変異の表: workflow が流す表はありません")
    if unlisted:
        _say(f"workflow が流さない試験（変えたが流さない）: {', '.join(rv._show(f) for f in unlisted[:SHOW_MAX])}")
    if not a.all_tests:
        near_any = covered(graph, changed, picked, rows_picked, rows_all, wf)
        bare = [f for f in changed if f not in near_any]
        if bare:
            _say(f"関わる試験も変異の行も見つからない変えたファイル: {len(bare)}"
                 f"（{', '.join(rv._show(f) for f in bare[:10])}{' ほか' if len(bare) > 10 else ''}）")
    if a.no_static:
        _say(f"静的な照らし: 流しません（--no-static。 workflow の行 {len(wf.static)}）")
    else:
        _say(f"静的な照らし（workflow の ruff と scripts/ci の照らしの行。 変えた所によらず流す）: {len(static)}")
        for x in static[:SHOW_MAX]:
            _say(f"  {show_cmd(x['argv'])}（{rv._show(x['where'])}）")
        if len(static) > SHOW_MAX:
            _say(f"  ほか {len(static) - SHOW_MAX}")
    if wf.static_skipped:
        _say(f"静的な照らしの形で流さない行: {len(wf.static_skipped)}")
        for line, where, why in wf.static_skipped[:SHOW_MAX]:
            _say(f"  {rv._show(line)[:160]}（{rv._show(where)}。 {why}）")
        if len(wf.static_skipped) > SHOW_MAX:
            _say(f"  ほか {len(wf.static_skipped) - SHOW_MAX}")
    n_other = wf.other_steps - (0 if a.no_static else wf.static_hits)
    _say(f"流さない物: 再利用 workflow の job {len(wf.skipped_jobs)}・試験でない行 {n_other}"
         f"（{'静的な照らし・' if a.no_static else '流さない形の静的な照らし・'}scripts/ci の外の道具・シェルの命令など）"
         "・選ばなかった試験と変異の行")

    if a.list:
        _say("結果: 選んだだけです（--list。 何も流していません）")
        _say(NOT_RV)
        return 0
    if not picked and not n_rows and not static:
        _say("結果: 流す物がありません（選んだ試験と変異の行と、 静的な照らしが 0）")
        _say(NOT_RV)
        return 0

    # venv
    row_ver = {key: wf.mutations[key][1] for key, sel in rows_picked.items() if sel}
    need = sorted({wf.version[f] for f in picked} | set(row_ver.values()) | {x["ver"] for x in static})
    venvs: dict = {}
    if a.venv:
        v = Path(a.venv).absolute()
        if not (v / "bin" / "python").exists():
            raise Stop(f"--venv に bin/python がありません: {a.venv}")
        venvs = {ver: v for ver in need}
        _say("venv: 渡された物をそのまま使います（何も入れません）")
    else:
        pythons = rv._python_map(set(need), a.python)
        for ver in need:
            lines = wf.installs.get(ver, [])
            d, status, secs = ensure_venv(slug, ver, pythons[ver], lines, first / "repo", base_env, state["held"])
            import kill_guard                       # 同じ置き場の守り（#667）
            kill_guard.place(d)                     # kill(-1) にあたる合図（流した利用者の全部の処理に届く）を断る
            venvs[ver] = d
            _say(f"venv（Python {ver}）: {status}（{secs:.1f} 秒。 workflow の install の行 {len(lines)}）")

    # 同時に流す数と、 変異の行の組（同じ検査の行をまとめる。 試験があれば 1 つは試験に残す）
    groups = sum(len({rows_all[k][i][4] for i in sel}) for k, sel in rows_picked.items())
    n_tests = len(picked)
    if a.jobs is None:
        jobs, why = rv._default_jobs(max(1, len(static) + n_tests + groups))
        others = others_using()
        if others:
            jobs = max(1, min(jobs, rv._slot_total() - others))
            why += f"・ほかの正本の検査が使っている枠 {others} を除く"
        _say(f"同時に流す数: {jobs}（{why}。 正本の検査の枠は取りません）")
    else:
        jobs = a.jobs
        _say(f"同時に流す数: {jobs}（--jobs）")
    if jobs > 1:
        base_env = dict(base_env, **{name: str(max(1, rv._cpus() // jobs)) for name in rv.THREAD_ENV})
    # 静的な照らしを初めに（数秒で分かる）。 次に試験を、 変えたファイルに近い物から流す（変えた試験・直に import する試験の
    # 結果が早く出る）。 変異の行の組は後に
    tasks: list = [("static", k) for k in range(len(static))]
    tasks += [("test", f) for f in sorted(picked, key=lambda f: (near.get(f, 0), f))]
    for key, sel in sorted(rows_picked.items()):
        parts = split_rows(rows_all[key], sorted(sel), jobs)
        tasks += [("rows", key, part, k, len(parts)) for k, part in enumerate(parts, 1)]
    logs = work / "logs"
    logs.mkdir()
    copies.give(first)

    def run_task(n: int, t: tuple) -> tuple:
        place = copies.take()
        try:
            log = logs / f"{n:03d}.log"
            if t[0] == "static":
                x = static[t[1]]
                venv = venvs[x["ver"]]
                real = [str(venv / "bin" / "python"), *x["argv"][1:]]
                ok, secs, late = run_cmd(real, place / "repo", item_env(base_env, place, venv, slug), log, a.timeout)
                return ok, secs, late, log, f"{show_cmd(x['argv'])}（静的な照らし）"
            if t[0] == "test":
                argv = wf.tests[t[1]][0][0]
                venv = venvs[wf.version[t[1]]]
                real = [str(venv / "bin" / "python") if i == 0 and _PY.match(x) else x for i, x in enumerate(argv)]
                ok, secs, late = run_cmd(real, place / "repo", item_env(base_env, place, venv, slug), log, a.timeout)
                return ok, secs, late, log, show_cmd(argv)
            _, (kind, d), part, k, of = t
            venv = venvs[row_ver[(kind, d)]]
            idx = place / "temp" / f"rows-{n:03d}.json"
            idx.write_text(json.dumps(part), encoding="utf-8")
            argv = [str(venv / "bin" / "python"), "-c", RUN_ROWS, d, kind, str(idx), str(len(rows_all[(kind, d)]))]
            env = dict(item_env(base_env, place, venv, slug), PYTHONDONTWRITEBYTECODE="1")
            ok, secs, late = run_cmd(argv, place / "repo", env, log, a.timeout)
            return ok, secs, late, log, f"変異の行 {len(part)}（{d} の表。 組 {k}/{of}）"
        finally:
            copies.give(place)

    n_groups = sum(1 for t in tasks if t[0] == "rows")
    _say(f"流します: 試験 {n_tests}・変異の行 {n_rows}（{n_groups} 組に分ける）"
         + (f"・静的な照らし {len(static)}" if static else ""))
    bad = {"static": 0, "test": 0, "rows": 0}
    pool = ThreadPoolExecutor(max_workers=jobs)
    todo = list(enumerate(tasks))
    cut = 0
    try:
        # 空いた分だけ渡す（先に全部を渡すと、 空いた worker が次を取ってから --fail-fast で止めることになる）
        futs = {pool.submit(run_task, n, t): t for n, t in todo[:jobs]}
        todo = todo[jobs:]
        pending = set(futs)
        while pending:
            done, pending = wait(pending, timeout=1.0, return_when=FIRST_COMPLETED)
            for fu in done:
                ok, secs, late, log, shown = fu.result()
                _say(f"  {'OK' if ok else ('時間切れ' if late else 'NG'):<4} {secs:7.1f} 秒  {shown}")
                if not ok:
                    bad[futs[fu][0]] += 1
                    for ln in tail_of(log):
                        _say(f"        | {ln}")
                    if a.fail_fast and todo:
                        cut, todo = len(todo), []                  # 始めていない物を流さない（流している物は待つ）
                if todo:
                    n, t = todo.pop(0)
                    nf = pool.submit(run_task, n, t)
                    futs[nf] = t
                    pending.add(nf)
    except KeyboardInterrupt:
        rv._stop_all()
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True)
    failed = bad["static"] + bad["test"] + bad["rows"]
    verdict = "FAIL" if failed else "PASS（先に流した範囲だけ）"
    if cut:
        _say(f"--fail-fast: 落ちた物が出たので、 まだ始めていない {cut} を流していません")
    _say(f"結果: {verdict}（試験 {n_tests} のうち落ちた {bad['test']}・変異の組 {n_groups} のうち落ちた {bad['rows']}"
         + (f"・静的な照らし {len(static)} のうち落ちた {bad['static']}" if static else "")
         + f"）・かかった {time.monotonic() - t_start:.1f} 秒")
    if a.keep:
        _say(f"写しと記録を残しました: {work}")
    _say(NOT_RV)
    return 1 if failed else 0


def covered(graph: Graph, changed: list, picked: dict, rows_picked: dict, rows_all: dict, wf: Workflow) -> set:
    """選んだ試験か変異の行に関わる、 変えたファイル（変えたファイルごとに辿る。 多いときは辿らずに全部を関わる物とする）。"""
    if len(changed) > COVER_MAX:
        return set(changed)
    tests = set(picked)
    out = {rows_all[k][i][1] for k, sel in rows_picked.items() for i in sel} | (tests & set(changed))
    side = {f for f in graph.files if test_side(f, wf.tests)}
    scan = set(graph.py) | set(wf.tests) | side
    for f in changed:
        if f not in out and tests & set(graph.reach([f], scan, side)):
            out.add(f)
    return out


if __name__ == "__main__":
    sys.exit(main())
