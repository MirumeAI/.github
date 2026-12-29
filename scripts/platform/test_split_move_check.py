#!/usr/bin/env python3
"""Core の大きいモジュールの分けが「移しただけ」かを照らす道具（`split_move_check.py`）の試験（MirumeAI/.github#738）。

一時の dir に作り物の Core（`src/pkg/web/big.py` を分ける）を git の Repository で作り、 基準の commit と head の
commit を比べる。 本物の Core・案件のフォルダは読まない。

確かめること:
  ・移しただけの分け（包み・元を残す形）は OK で、 記録の行（基準と head の commit・元の道・数・申告）を出す。 説明の文を
    直しただけ・作業ツリーの commit していない変更は結果を変えない
  ・書き換え・取りこぼし・重ね・足した物・入口の中身・`from __future__` の違い・`global` の別れ・差し替える名前の写しは、
    定義の照らしで NG。 申告（--changed・--copy・--via）は当たれば通り、 当たらなければ NG
  ・出し直しの漏れ・入口が読む先に名前が無い・子のモジュールと同じ名前・元を消したのに読む所が残るのは、 出し直しの
    照らしで NG。 `python -m` の字があるのに `__main__.py` が無いのは知らせ。 読む形（相対と別名の import・属性・
    差し替えの呼び出し・字の中の点の名前）を拾う
  ・基準の表の和の増え（長さ・行・数）・理由の無い足した行・設定の変えは NG
  ・変異の行の消え・書き換え・子でない対象・置換前の消え・2 回以上・別の定義への当たりは NG。 申告した --via の
    読み替えだけの行は OK で数を出し、 説明・検査の違いと読み替えで説明できない字の違い（識別子の境の外・申告の外・
    代入の先）は NG（MirumeAI/.github#740）
  ・付け替えた変異の行の置換後が、 当てた子で読めない名前を使うと知らせる（NG にしない。 数を記録の行にも出す）。 子の
    別名の属性で読む形（`_roots._STATE`）・関数の中の import・引数と囲む関数の中で付く名前・内包の変数と `:=`・子の
    上の段の名前と `global`・head の中のモジュールからの `*`・組み込みは出さない。 class の本体の名前はメソッドの中では
    出す。 届かない所（`return` の後ろ）の名前も字のとおり出る（知らせなので出てよい）。 当てた子を読めない行は
    「解析できない」と出す（MirumeAI/.github#748）
  ・照らせない物（元が基準に無い・道の誤り・git でない・読めない commit）は終了コード 2
  ・出力に一時の dir の道を出さない。 流す人の環境の GIT_ の変数に引かれない
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 試験が一時の
# Repository に向けるつもりの git が、 受け継いだ GIT_DIR の指すほかの Repository に効かないように
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("split_move_check_under_test", HERE / "split_move_check.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

MODULE = "src/pkg/web/big.py"
PKG = "src/pkg/web/big/"

BIG = '''"""大きいモジュール（作り物）。"""
from __future__ import annotations

import logging

from .roots import get_root

logger = logging.getLogger(__name__)
PROJECT_ROOT = get_root()
LIMIT = 3
_STATE = {"n": 0}
_CURRENT = None


def helper(x):
    """足す。"""
    return x + LIMIT


def run(x):
    # 守り: 負の数を断る
    if x < 0:
        raise ValueError("負")
    return helper(x) + len(str(PROJECT_ROOT))


def set_current(v):
    global _CURRENT
    _CURRENT = v


class Box:
    """箱。"""

    def size(self):
        """大きさ。"""
        return LIMIT


def _sub_main():
    print(run(1))
'''

USER = '''from . import big
from .big import run, _sub_main


def use():
    return run(1) + big.LIMIT + big.helper(2)
'''

TEST = '''import unittest
from unittest import mock

from pkg.web import big


class T(unittest.TestCase):
    def test_root(self):
        with mock.patch.object(big, "PROJECT_ROOT", "x"):
            self.assertEqual(big.run(1), 5)

    def test_state(self):
        with mock.patch("pkg.web.big._STATE", {}):
            big.set_current(1)
'''

ROW_GUARD = ("守り: 負の数を通す", MODULE, "    if x < 0:\n        raise", "    if False:\n        raise", "tests.test_big")
ROW_ADD = ("守り: 足さない", MODULE, "    return x + LIMIT\n", "    return x\n", "tests.test_big")
ROW_OTHER = ("ほか: 使わない", "src/pkg/web/user.py", "big.LIMIT", "0", "tests.test_big")


def mutation_text(rows) -> str:
    return '"""変異の表（作り物）。"""\n\nMUTATIONS = [\n' + "".join(f"    {tuple(r)!r},\n" for r in rows) + "]\n"


def baseline_text(entries) -> str:
    data = {"schema": 1, "method": 3, "packages": ["src/pkg"], "function_lines": 100, "module_lines": 1000,
            "entries": sorted(entries, key=lambda e: (e["file"], e["name"], e["rule"]))}
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


BASE_ROWS = [
    {"file": MODULE, "name": "_STATE", "rule": "global_state", "count": 1},
    {"file": MODULE, "name": "run", "rule": "function_length", "length": 120},
    {"file": "src/pkg/web/user.py", "name": "use", "rule": "function_length", "length": 101},
]
HEAD_ROWS = [
    {"file": PKG + "_roots.py", "name": "_STATE", "rule": "global_state", "count": 1, "reason": "段 4 の分けで移した"},
    {"file": PKG + "calc.py", "name": "run", "rule": "function_length", "length": 120, "reason": "段 4 の分けで移した"},
    BASE_ROWS[2],
]

BASE = {
    "src/pkg/__init__.py": "",
    "src/pkg/web/__init__.py": "",
    "src/pkg/web/roots.py": 'def get_root():\n    return "root"\n',
    MODULE: BIG,
    "src/pkg/web/user.py": USER,
    "tests/test_big.py": TEST,
    "scripts/start.sh": 'python -c "from pkg.web.big import _sub_main; _sub_main()"\n',
    "docs/api.md": "`web.big.Box` を使う。\n",
    "scripts/ci/hardcode_baseline.json": baseline_text(BASE_ROWS),
    "scripts/ci/mutation_check.py": mutation_text([ROW_GUARD, ROW_ADD, ROW_OTHER]),
}

ROOTS = '''"""置き場の定数と状態。"""
from __future__ import annotations

import logging

from ..roots import get_root

logger = logging.getLogger(__name__)
PROJECT_ROOT = get_root()
LIMIT = 3
_STATE = {"n": 0}
_CURRENT = None


def set_current(v):
    global _CURRENT
    _CURRENT = v
'''

CALC = '''"""計算。"""
from __future__ import annotations

import logging

from . import _roots
from ._roots import LIMIT

logger = logging.getLogger(__name__)


def helper(x):
    """足す（_roots の LIMIT を使う）。"""
    return x + LIMIT


def run(x):
    # 守り: 負の数を断る
    if x < 0:
        raise ValueError("負")
    return helper(x) + len(str(_roots.PROJECT_ROOT))


class Box:
    """箱。"""

    def size(self):
        return LIMIT


def _sub_main():
    print(run(1))
'''

ENTRY = '''"""入口（出し直すだけ）。"""
from __future__ import annotations

from ._roots import LIMIT, PROJECT_ROOT, _STATE, set_current
from .calc import Box, _sub_main, helper, run

__all__ = ["Box", "LIMIT", "PROJECT_ROOT", "helper", "run", "set_current"]
'''


def head_files(**over) -> dict:
    """移しただけの分け（包み）。 over で差し替える（キーは _roots・calc・entry・baseline・mutation）。"""
    rows = [(r[0], PKG + "calc.py", *r[2:]) if r[1] == MODULE else r for r in (ROW_GUARD, ROW_ADD, ROW_OTHER)]
    return {
        PKG + "__init__.py": over.get("entry", ENTRY),
        PKG + "_roots.py": over.get("roots", ROOTS),
        PKG + "calc.py": over.get("calc", CALC),
        "scripts/ci/hardcode_baseline.json": over.get("baseline", baseline_text(HEAD_ROWS)),
        "scripts/ci/mutation_check.py": over.get("mutation", mutation_text(rows)),
    }


GOOD_ARGS = ("--copy", "logger", "--via", "_roots.PROJECT_ROOT")


def git(root: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                       capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise AssertionError(f"git {args}: {p.stderr}")
    return p.stdout


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.root = self.tmp / "core"
        self.root.mkdir()
        git(self.root, "init", "-q")
        self.base = self.commit(BASE)

    def commit(self, files: dict, delete=()) -> str:
        for rel in delete:
            (self.root / rel).unlink(missing_ok=True)
        for rel, text in files.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "c")
        return git(self.root, "rev-parse", "HEAD").strip()

    def split(self, **over) -> str:
        return self.commit(head_files(**over), delete=[MODULE])

    def check(self, *extra: str, module: str = MODULE, base: "str | None" = None) -> "tuple[int, str, str]":
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = S.main(["--repo", str(self.root), "--base", base or self.base, "--module", module, *extra])
        text = out.getvalue() + err.getvalue()
        self.assertNotIn(str(self.tmp), text)
        return rc, out.getvalue(), err.getvalue()

    def ng(self, want: str, *extra: str) -> str:
        rc, out, err = self.check(*extra)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(want, out)
        self.assertNotIn(S.RECORD_HEAD, out)
        return out


class GoodSplitTest(_Base):
    def test_a_pure_move_into_a_package_is_ok_with_the_record_line(self) -> None:
        head = self.split()
        rc, out, err = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out + err)
        for n in range(1, 5):
            self.assertRegex(out, rf"\n{n}\. \S+: OK — ")
        record = [ln for ln in out.splitlines() if ln.startswith(S.RECORD_HEAD)]
        self.assertEqual(len(record), 1, out)
        line = record[0]
        for want in (f"基準 {self.base}", f"head {head}", f"元 {MODULE}（包み・子 2）",
                     "申告: 写し logger；読み替え _roots.PROJECT_ROOT", "出し直し 8 名",
                     "基準の表の和 増えない（足した行 2・消した行 2）", "変異の行 2", "#738"):
            self.assertIn(want, line)
        # 定義は 10（logger・PROJECT_ROOT・LIMIT・_STATE・_CURRENT・helper・run・set_current・Box・_sub_main。 logger は
        # 2 つの子に写した。 import と説明の文は数えない）
        self.assertIn("元の上の段の文 10（同じ AST で子に 1 回だけ 10・写しを許した 1・読み替え 1 か所）", out)

    def test_without_the_declarations_the_same_split_is_ng(self) -> None:
        self.split()
        out = self.ng("書き換え: run", "--copy", "logger")
        self.assertIn("calc.py", out)
        self.ng("重ね: logger", "--via", "_roots.PROJECT_ROOT")

    def test_uncommitted_files_are_not_read(self) -> None:
        self.split()
        (self.root / PKG / "calc.py").write_text("壊れた", encoding="utf-8")
        (self.root / PKG / "extra.py").write_text("def added():\n    pass\n", encoding="utf-8")
        rc, out, _ = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out)

    def test_the_head_option_and_git_variables(self) -> None:
        head = self.split()
        self.commit({"docs/later.md": "後の commit\n"})
        other = self.tmp / "other"
        other.mkdir()
        git(other, "init", "-q")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            rc, out, _ = self.check(*GOOD_ARGS, "--head", head)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"head {head}", out)

    def test_kept_layout(self) -> None:
        kept = BIG.replace('''

def helper(x):
    """足す。"""
    return x + LIMIT
''', "").replace("from .roots import get_root\n", "from .big_help import helper\nfrom .roots import get_root\n")
        helper = ('"""足す物。"""\nfrom __future__ import annotations\n\nLIMIT = 3\n\n\n'
                  'def helper(x):\n    """足す。"""\n    return x + LIMIT\n')
        rows = [ROW_GUARD, (ROW_ADD[0], "src/pkg/web/big_help.py", *ROW_ADD[2:]), ROW_OTHER]
        self.commit({MODULE: kept, "src/pkg/web/big_help.py": helper,
                     "scripts/ci/mutation_check.py": mutation_text(rows)})
        rc, out, _ = self.check("--copy", "LIMIT")
        self.assertEqual(rc, 0, out)
        self.assertIn("元を残す・子 1", out)


class DefinitionTest(_Base):
    def test_rewrite_and_declared_rewrite(self) -> None:
        self.split(calc=CALC.replace("    def size(self):\n        return LIMIT\n",
                                     "    def size(self):\n        return LIMIT * 1\n"))
        self.ng("書き換え: Box", *GOOD_ARGS)
        rc, out, _ = self.check(*GOOD_ARGS, "--changed", "Box")
        self.assertEqual(rc, 0, out)
        self.assertIn("申告: 書き換え Box；写し logger", out)

    def test_a_changed_decorator_is_a_rewrite(self) -> None:
        self.split(calc=CALC.replace("def _sub_main():", "@staticmethod\ndef _sub_main():"))
        self.ng("書き換え: _sub_main", *GOOD_ARGS)

    def test_missing_definition(self) -> None:
        self.split(calc=CALC.replace('''

class Box:
    """箱。"""

    def size(self):
        return LIMIT
''', ""), entry=ENTRY.replace("Box, ", ""))
        self.ng("取りこぼし: Box（子のどこにも無い）", *GOOD_ARGS)

    def test_duplicate_and_added_definitions(self) -> None:
        self.split(roots=ROOTS + "\n\ndef helper(x):\n    return x + LIMIT\n\n\ndef added():\n    pass\n")
        out = self.ng("重ね: helper が子に 2 回", *GOOD_ARGS)
        self.assertIn("足した物: src/pkg/web/big/_roots.py の added", out)

    def test_contents_in_the_entry(self) -> None:
        self.split(entry=ENTRY + "\n\ndef extra():\n    pass\n")
        self.ng("入口に中身: extra", *GOOD_ARGS)

    def test_future_import_must_match(self) -> None:
        self.split(roots=ROOTS.replace("from __future__ import annotations\n", ""))
        self.ng("from __future__ が元と違う: src/pkg/web/big/_roots.py", *GOOD_ARGS)

    def test_global_rebinding_split_across_children(self) -> None:
        roots = ROOTS.replace("\n\ndef set_current(v):\n    global _CURRENT\n    _CURRENT = v\n", "")
        calc = CALC + "\n\ndef set_current(v):\n    global _CURRENT\n    _CURRENT = v\n"
        self.split(roots=roots, calc=calc, entry=ENTRY.replace(", set_current", "").replace(
            "from .calc import Box,", "from .calc import Box, set_current,"))
        self.ng("global の名前が別の子にある: src/pkg/web/big/calc.py が _CURRENT を global で書き換える", *GOOD_ARGS)

    def test_patched_constant_copied_with_from(self) -> None:
        calc = CALC.replace("from ._roots import LIMIT\n", "from ._roots import LIMIT, PROJECT_ROOT\n").replace(
            "_roots.PROJECT_ROOT", "PROJECT_ROOT")
        self.split(calc=calc)
        self.ng("子の間で写す: src/pkg/web/big/calc.py が PROJECT_ROOT を from で写す（試験が差し替える名前",
                "--copy", "logger")

    def test_a_constant_patched_on_a_child_in_head_tests(self) -> None:
        # 基準の試験は差し替えず、 head の試験が子を名指して差し替える
        self.base = self.commit({"tests/test_big.py": TEST.replace('mock.patch.object(big, "PROJECT_ROOT", "x")',
                                                                   "mock.patch.object(big, 'run')")})
        calc = CALC.replace("from ._roots import LIMIT\n", "from ._roots import LIMIT, PROJECT_ROOT\n").replace(
            "_roots.PROJECT_ROOT", "PROJECT_ROOT")
        self.split(calc=calc, entry=ENTRY)
        rc, out, _ = self.check("--copy", "logger")
        self.assertEqual(rc, 0, out)
        for form in ("from pkg.web.big import _roots\nmock.patch.object(_roots, 'PROJECT_ROOT', 'x')\n",
                     "mock.patch('pkg.web.big._roots.PROJECT_ROOT', 'x')\n"):
            self.commit({"tests/test_roots.py": "from unittest import mock\n" + form})
            self.ng("子の間で写す: src/pkg/web/big/calc.py が PROJECT_ROOT を from で写す", "--copy", "logger")

    def test_global_name_copied_with_from(self) -> None:
        self.split(calc=CALC.replace("from ._roots import LIMIT\n", "from ._roots import LIMIT, _CURRENT\n"))
        self.ng("子の間で写す: src/pkg/web/big/calc.py が _CURRENT を from で写す（global で書き換える名前", *GOOD_ARGS)

    def test_unused_declarations_are_ng(self) -> None:
        self.split()
        self.ng("申告した写しが当たらない: --copy nothing", *GOOD_ARGS, "--copy", "nothing")
        self.ng("申告した読み替えが当たらない: --via x.y", *GOOD_ARGS, "--via", "x.y")
        self.ng("申告した書き換えが当たらない: --changed helper", *GOOD_ARGS, "--changed", "helper")


class ExportTest(_Base):
    def test_missing_reexport(self) -> None:
        self.split(entry=ENTRY.replace("_sub_main, ", ""))
        out = self.ng("出し直していない: _sub_main", *GOOD_ARGS)
        self.assertRegex(out, r"出し直していない: _sub_main（(scripts/start\.sh|src/pkg/web/user\.py) などが読む）")

    def test_names_read_only_from_docs_and_patches_are_needed(self) -> None:
        self.split(entry=ENTRY.replace("Box, ", "").replace(", _STATE", ""))
        out = self.ng("出し直していない: Box（docs/api.md などが読む）", *GOOD_ARGS)
        self.assertIn("出し直していない: _STATE（tests/test_big.py などが読む）", out)

    def test_entry_reads_a_name_the_child_does_not_have(self) -> None:
        self.split(entry=ENTRY.replace("helper, run", "helper, missing, run"))
        self.ng("入口が読む先に名前が無い: missing（from pkg.web.big.calc）", *GOOD_ARGS)

    def test_names_made_by_star_imports_are_not_reported(self) -> None:
        self.base = self.commit({"src/pkg/web/helpers.py": "from .roots import *\n",
                                 "src/pkg/web/lazy.py": "def __getattr__(name):\n    return name\n"})
        self.split(entry=ENTRY + "from ..helpers import get_root\nfrom ..lazy import anything\n")
        rc, out, _ = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out)
        self.split(entry=ENTRY + "from ..helpers import no_such_name\n")
        self.ng("入口が読む先に名前が無い: no_such_name（from pkg.web.helpers）", *GOOD_ARGS)

    def test_a_child_module_with_an_exported_name(self) -> None:
        files = head_files(entry=ENTRY.replace("from .calc import", "from .run import"))
        files[PKG + "run.py"] = files.pop(PKG + "calc.py")
        self.commit(files, delete=[MODULE])
        self.ng("子のモジュールと同じ名前: run", *GOOD_ARGS)

    def test_dash_m_without_main_is_told(self) -> None:
        self.base = self.commit({"scripts/serve.sh": "python -m pkg.web.big --port 1\n"})
        self.split()
        rc, out, _ = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out)
        self.assertIn("知らせ: python -m pkg.web.big の字があるファイルが 1（scripts/serve.sh）。 包みに __main__.py が無い", out)
        # 定義を置かない子（import だけ）は from __future__ が元と違ってよい
        self.commit({PKG + "__main__.py": "from . import _sub_main  # noqa: F401\n"})
        rc, out, _ = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("知らせ: python -m", out)

    def test_removed_layout_with_readers_left(self) -> None:
        rest = BIG.split("from __future__ import annotations\n", 1)[1]
        calc = '"""移した先。"""\nfrom __future__ import annotations\n\n' + rest
        self.commit({"src/pkg/web/big_calc.py": calc}, delete=[MODULE])
        out = self.ng("元を消したのに、 head のほかのファイルが元を読む:")
        for f in ("docs/api.md", "scripts/start.sh", "src/pkg/web/user.py", "tests/test_big.py"):
            self.assertIn(f, out)


class ReadFormsTest(unittest.TestCase):
    def refs(self, src: str, pkg: str = "pkg.tests") -> "S.Refs":
        r = S.Refs()
        S.py_refs(ast.parse(src), "x.py", pkg, "pkg.web.big", r)
        S.text_refs(src, "x.py", S.text_patterns("pkg.web.big"), r)
        return r

    def test_import_forms(self) -> None:
        r = self.refs("import pkg.web.big as bb\nimport pkg.web.big\nfrom pkg.web import big as b2\n"
                      "from ..web import big as b3\nfrom ..web.big import (\n    A1,\n    A2 as other,\n)\n"
                      "bb.A3\npkg.web.big.A4\nb2.A5.attr\nb3.A6()\n", pkg="pkg.sub")
        self.assertEqual(set(r.names), {"A1", "A2", "A3", "A4", "A5", "A6"})
        self.assertEqual(r.patched, set())

    def test_patch_forms(self) -> None:
        r = self.refs("from pkg.web import big\nfrom unittest import mock\n"
                      "mock.patch.object(big, 'P1')\nsetattr(big, 'P2', 1)\nmonkeypatch.setattr(big, 'P3', 1)\n"
                      "mock.patch('pkg.web.big.P4')\nmock.patch.multiple(big, P5=1)\nbig.P6 = 2\n"
                      "getattr(big, 'R1')\nhasattr(big, 'R2')\n"
                      "from pkg.web.big import calc\nmock.patch.object(calc, 'C1')\nmock.patch('pkg.web.big.calc.C2')\n"
                      "calc.C3 = 1\n")
        self.assertEqual(r.patched, {"P1", "P2", "P3", "P4", "P5", "P6", "C1", "C2", "C3"})
        self.assertTrue({"R1", "R2"} <= set(r.names))
        self.assertFalse({"C1", "C2", "C3"} & set(r.names))

    def test_text_forms(self) -> None:
        r = S.Refs()
        text = ('run "from pkg.web.big import T1, T2 as x; T1()"\n`web.big.T3` と pkg.web.big.T4\n'
                "python -m pkg.web.big\n['-m', 'pkg.web.big']\nother.big.N1 big.N2 pkg.web.bigger.N3\n")
        S.text_refs(text, "a.md", S.text_patterns("pkg.web.big"), r)
        self.assertEqual(set(r.names), {"T1", "T2", "T3", "T4"})
        self.assertEqual(r.main, {"a.md"})

    def test_star_import(self) -> None:
        self.assertTrue(self.refs("from pkg.web.big import *\n").star)

    def test_module_names(self) -> None:
        files = {"src/pkg/__init__.py", "src/pkg/a/__init__.py", "src/pkg/a/b.py", "top.py"}
        self.assertEqual(S.module_name("src/pkg/a/b.py", files), "pkg.a.b")
        self.assertEqual(S.module_name("src/pkg/a/__init__.py", files), "pkg.a")
        self.assertEqual(S.module_name("top.py", files), "top")
        self.assertEqual(S.package_of("src/pkg/a/__init__.py", files), "pkg.a")
        self.assertEqual(S.package_of("src/pkg/a/b.py", files), "pkg.a")
        self.assertEqual(S.resolve("pkg.a", 2, "c"), "pkg.c")
        self.assertIsNone(S.resolve("pkg", 3, "c"))


class BaselineTest(_Base):
    def test_longer_function_is_ng(self) -> None:
        rows = [dict(r) for r in HEAD_ROWS]
        rows[1]["length"] = 121
        self.split(baseline=baseline_text(rows))
        self.ng("function_length の長さの和が増えた（221→222）", *GOOD_ARGS)

    def test_more_rows_and_counts_are_ng(self) -> None:
        rows = [dict(r) for r in HEAD_ROWS] + [
            {"file": PKG + "calc.py", "name": "helper", "rule": "function_length", "length": 1, "reason": "r"},
            {"file": PKG + "calc.py", "name": "_X", "rule": "global_state", "count": 1, "reason": "r"}]
        self.split(baseline=baseline_text(rows))
        out = self.ng("function_length の行が増えた（2→3）", *GOOD_ARGS)
        self.assertIn("global_state の数の和が増えた（1→2）", out)

    def test_added_row_needs_a_reason(self) -> None:
        rows = [dict(r) for r in HEAD_ROWS]
        del rows[0]["reason"]
        self.split(baseline=baseline_text(rows))
        self.ng("足した行に理由（reason）が無い: src/pkg/web/big/_roots.py の _STATE（global_state）", *GOOD_ARGS)

    def test_settings_must_not_change(self) -> None:
        text = baseline_text(HEAD_ROWS).replace('"module_lines": 1000', '"module_lines": 900')
        self.split(baseline=text)
        self.ng("表の設定 module_lines が基準と違う", *GOOD_ARGS)

    def test_a_broken_table_cannot_be_checked(self) -> None:
        self.split(baseline="{}\n")
        rc, _, err = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 2)
        self.assertIn("head の基準の表", err)


class MutationTest(_Base):
    def rows(self, guard_target: str = PKG + "calc.py", add=None) -> str:
        add = add or (ROW_ADD[0], PKG + "calc.py", *ROW_ADD[2:])
        return mutation_text([(ROW_GUARD[0], guard_target, *ROW_GUARD[2:]), add, ROW_OTHER])

    def test_row_removed_or_rewritten(self) -> None:
        self.split(mutation=mutation_text([(ROW_GUARD[0], PKG + "calc.py", *ROW_GUARD[2:]), ROW_OTHER]))
        self.ng("行が消えたか、 説明・置換前・置換後・検査を変えた: 「守り: 足さない」", *GOOD_ARGS)
        self.split(mutation=self.rows(add=(ROW_ADD[0], PKG + "calc.py", ROW_ADD[2], "    return 0\n", ROW_ADD[4])))
        self.ng("行が消えたか、 説明・置換前・置換後・検査を変えた: 「守り: 足さない」", *GOOD_ARGS)

    def test_target_not_a_child_or_missing(self) -> None:
        self.split(mutation=self.rows(guard_target="src/pkg/web/user.py"))
        self.ng("対象ファイルが子でない: 「守り: 負の数を通す」（src/pkg/web/user.py）", *GOOD_ARGS)
        self.split(mutation=self.rows(guard_target=MODULE))
        self.ng(f"対象ファイルが head に無い: 「守り: 負の数を通す」（{MODULE}）", *GOOD_ARGS)

    def test_before_text_lost(self) -> None:
        self.split(mutation=self.rows(guard_target=PKG + "_roots.py"))
        self.ng("置換前が対象ファイルに無い: 「守り: 負の数を通す」（src/pkg/web/big/_roots.py）", *GOOD_ARGS)

    def test_before_text_in_a_comment_lost(self) -> None:
        # 注釈は AST に無いので定義の照らしは通るが、 置換前の字が消える
        row = ("守り: 注釈ごと外す", MODULE, "    # 守り: 負の数を断る\n", "", "tests.test_big")
        self.base = self.commit({"scripts/ci/mutation_check.py": mutation_text([ROW_GUARD, ROW_ADD, ROW_OTHER, row])})
        moved = [(r[0], PKG + "calc.py", *r[2:]) for r in (ROW_GUARD, ROW_ADD, row)]
        self.split(calc=CALC.replace("    # 守り: 負の数を断る\n", ""),
                   mutation=mutation_text(moved[:2] + [ROW_OTHER, moved[2]]))
        out = self.ng("置換前が対象ファイルに無い: 「守り: 注釈ごと外す」（src/pkg/web/big/calc.py）", *GOOD_ARGS)
        self.assertIn("1. 定義: OK", out)

    def test_before_text_twice_or_in_another_definition(self) -> None:
        helper = '''

def helper(x):
    """足す（_roots の LIMIT を使う）。"""
    return x + LIMIT
'''
        other = "\n\ndef other(x):\n    return x + LIMIT\n"
        self.split(roots=ROOTS + helper + other, calc=CALC.replace(helper, "").replace(
            "from ._roots import LIMIT\n", "from ._roots import LIMIT, helper\n"),
            mutation=self.rows(add=(ROW_ADD[0], PKG + "_roots.py", *ROW_ADD[2:])))
        self.ng("置換前が対象ファイルに 2 回ある（基準は 1 回）: 「守り: 足さない」", *GOOD_ARGS)
        self.split(roots=ROOTS + "\n\ndef other(x):\n    return x + LIMIT\n",
                   mutation=self.rows(add=(ROW_ADD[0], PKG + "_roots.py", *ROW_ADD[2:])))
        self.ng("置換前の初めの当たりが別の定義にある（helper → other）: 「守り: 足さない」", *GOOD_ARGS)

    def test_unit_at(self) -> None:
        text = "import os\n\n\n@d\ndef f():\n    return 1\n\n\nX = 2\n"
        tree = ast.parse(text)
        self.assertEqual(S.unit_at(tree, text, text.find("@d")), "f")
        self.assertEqual(S.unit_at(tree, text, text.find("return 1")), "f")
        self.assertEqual(S.unit_at(tree, text, text.find("X = 2")), "X")
        self.assertIsNone(S.unit_at(tree, text, text.find("os")))


#: 子の別名の属性で読む形に移した所（calc.py の `_roots.PROJECT_ROOT`。 申告 --via _roots.PROJECT_ROOT）を名指す行
ROW_ROOT = ("守り: 根を数えない", MODULE, "len(str(PROJECT_ROOT))", "len(str(PROJECT_ROOT)) * 0", "tests.test_big")


def root_row(**over) -> tuple:
    """ROW_ROOT を子へ移し、 置換前・置換後に子の別名を付けた行（over で欄を差し替える）。"""
    row = {"desc": ROW_ROOT[0], "target": PKG + "calc.py", "before": "len(str(_roots.PROJECT_ROOT))",
           "after": "len(str(_roots.PROJECT_ROOT)) * 0", "check": ROW_ROOT[4]}
    row.update(over)
    return (row["desc"], row["target"], row["before"], row["after"], row["check"])


class ViaMutationTest(_Base):
    """照らし 4 で、 申告した --via の読み替えを変異の行の字にも当てる（MirumeAI/.github#740）。"""

    def setUp(self) -> None:
        super().setUp()
        rows = [ROW_GUARD, ROW_ADD, ROW_OTHER, ROW_ROOT]
        self.base = self.commit({"scripts/ci/mutation_check.py": mutation_text(rows)})

    def split_rows(self, *extra) -> str:
        moved = [(r[0], PKG + "calc.py", *r[2:]) for r in (ROW_GUARD, ROW_ADD)]
        return self.split(mutation=mutation_text(moved + [ROW_OTHER, *extra]))

    def test_a_row_moved_to_the_declared_alias_read_is_ok_and_counted(self) -> None:
        head = self.split_rows(root_row())
        rc, out, err = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("4. 変異の表: OK — 元を名指す行 3（子に置換前が 1 回だけある 3・うち --via の読み替えだけ 1）"
                      "・子を名指して足した行 0", out)
        record = [ln for ln in out.splitlines() if ln.startswith(S.RECORD_HEAD)]
        self.assertEqual(len(record), 1, out)
        self.assertIn(f"head {head}", record[0])
        self.assertIn("変異の行 3（読み替えだけ 1）", record[0])

    def test_rows_without_aliases_count_zero_and_keep_the_record_line(self) -> None:
        self.base = self.commit({"scripts/ci/mutation_check.py": mutation_text([ROW_GUARD, ROW_ADD, ROW_OTHER])})
        self.split_rows()
        rc, out, _ = self.check(*GOOD_ARGS)
        self.assertEqual(rc, 0, out)
        self.assertIn("・うち --via の読み替えだけ 0）", out)
        record = [ln for ln in out.splitlines() if ln.startswith(S.RECORD_HEAD)][0]
        self.assertIn("変異の行 2・道具", record)

    def test_without_the_declaration_the_alias_row_is_ng(self) -> None:
        self.split_rows(root_row())
        out = self.ng("行が消えたか、 説明・置換前・置換後・検査を変えた: 「守り: 根を数えない」\n", "--copy", "logger")
        self.assertIn("・子を名指して足した行 1", out)
        out = self.ng("行が消えたか、 説明・置換前・置換後・検査を変えた: 「守り: 根を数えない」",
                      "--copy", "logger", "--via", "_roots.LIMIT")
        self.assertIn("申告した --via の読み替えを当てても合わない", out)

    def test_description_check_and_other_text_changes_stay_ng(self) -> None:
        want = "行が消えたか、 説明・置換前・置換後・検査を変えた: 「守り: 根を数えない」（申告した --via の読み替えを当てても合わない）"
        for over in ({"desc": "守り: 根を数えない（子）"}, {"check": "tests.test_other"},
                     {"after": "len(str(_roots.PROJECT_ROOT)) * 1"},
                     {"before": "len(str( _roots.PROJECT_ROOT))"},
                     {"before": "len(str(x_roots.PROJECT_ROOT))"},
                     {"before": "len(str(a._roots.PROJECT_ROOT))"},
                     {"before": "len(str(_other.PROJECT_ROOT))"}):
            with self.subTest(over=over):
                self.split_rows(root_row(**over))
                self.ng(want, *GOOD_ARGS)

    def test_the_later_checks_read_the_head_row_text(self) -> None:
        self.split_rows(root_row(target=PKG + "_roots.py"))
        self.ng("置換前が対象ファイルに無い: 「守り: 根を数えない」（src/pkg/web/big/_roots.py。 読み替えで合わせた行）",
                *GOOD_ARGS)
        # 子の別名が無い元の字のままの行は、 子に置換前が無い（今までどおり）
        self.split_rows(root_row(before=ROW_ROOT[2], after=ROW_ROOT[3]))
        self.ng("置換前が対象ファイルに無い: 「守り: 根を数えない」（src/pkg/web/big/calc.py）", *GOOD_ARGS)

    def test_a_row_and_its_renamed_copy_are_two_rows(self) -> None:
        self.split_rows(root_row(), root_row(before=ROW_ROOT[2], after=ROW_ROOT[3]))
        self.ng("行が head に 2 つある: 「守り: 根を数えない」（読み替えで合う行を含む）", *GOOD_ARGS)
        self.split_rows(root_row(), root_row(target=PKG + "_roots.py"))
        self.ng("行が head に 2 つある: 「守り: 根を数えない」（読み替えで合う行を含む）", *GOOD_ARGS)

    def test_via_text(self) -> None:
        pairs = {("_roots", "ROOT"), ("_run", "_last")}
        cases = {
            "_roots.ROOT + 1": ("ROOT + 1", 1),
            "f(_roots.ROOT, _run._last)": ("f(ROOT, _last)", 2),
            "_run._last.shot = _run._last": ("_last.shot = _last", 2),
            "_run._last[0] = 1": ("_last[0] = 1", 1),
            "_roots.ROOT == 1 and _roots.ROOT <= 2 and _roots.ROOT != 3": ("ROOT == 1 and ROOT <= 2 and ROOT != 3", 3),
            # 識別子の境でだけ当てる（ほかの名前の一部・点の後ろ・申告の外は読み替えない）
            "_roots.ROOTS": ("_roots.ROOTS", 0),
            "my_roots.ROOT": ("my_roots.ROOT", 0),
            "a._roots.ROOT": ("a._roots.ROOT", 0),
            "_roots._ROOT": ("_roots._ROOT", 0),
            "_roots . ROOT": ("_roots . ROOT", 0),
            "_roots.LIMIT": ("_roots.LIMIT", 0),
            "根_roots.ROOT": ("根_roots.ROOT", 0),
            # 代入・del・for・with の先は読み替えない（照らし 1 と同じく読む所だけ）
            "_roots.ROOT = 1": ("_roots.ROOT = 1", 0),
            "_roots.ROOT  += 1": ("_roots.ROOT  += 1", 0),
            "_roots.ROOT **= 2": ("_roots.ROOT **= 2", 0),
            "_roots.ROOT //= 2": ("_roots.ROOT //= 2", 0),
            "del _roots.ROOT": ("del _roots.ROOT", 0),
            "for _roots.ROOT in x:": ("for _roots.ROOT in x:", 0),
            "with f() as _roots.ROOT:": ("with f() as _roots.ROOT:", 0),
            "for x in _roots.ROOT:": ("for x in ROOT:", 1),
            "has _roots.ROOT": ("has ROOT", 1),
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(S.via_text(text, pairs), want)
        self.assertEqual(S.via_text("_roots.ROOT", set()), ("_roots.ROOT", 0))


#: 置換後が、 元のモジュールでは読めて子（calc.py）では読めない名前を使う行（`_STATE` は _roots.py に移り、 calc.py は
#: `_roots` の別名と `LIMIT` だけを読み込む）
ROW_STATE = ("守り: 足す数を状態から取る", MODULE, "    return x + LIMIT\n", "    return x + _STATE['n']\n", "tests.test_big")
#: ROW_STATE の行の知らせの頭（head の表の 3 番）
NAME_NOTE = "知らせ: 置換後が子で読めない名前を使う: 「守り: 足す数を状態から取る」（表の 3 番・src/pkg/web/big/calc.py）: "


def state_row(after: str) -> tuple:
    """ROW_STATE の置換後を差し替えた行。"""
    return (ROW_STATE[0], MODULE, ROW_STATE[2], after, ROW_STATE[4])


class NameMutationTest(_Base):
    """照らし 4 で、 付け替えた行の置換後が、 当てた子で読めない名前を使うかを知らせる（NG にしない。 MirumeAI/.github#748）。"""

    def run_rows(self, base_row: tuple, head_row: "tuple | None" = None, *args: str, **over) -> str:
        """基準の表に base_row（元を名指す行）を足し、 head で対象を calc.py に付け替えて照らす（照らしは OK のはず）。

        head_row を渡すと、 その字（置換前・置換後）で付け替える（--via の読み替えの形）。
        """
        # 同じ試験の中で流し直すときは、 分ける前の木に戻してから基準にする
        table = mutation_text([ROW_GUARD, ROW_ADD, ROW_OTHER, base_row])
        self.base = self.commit({**BASE, "scripts/ci/mutation_check.py": table},
                                delete=[PKG + n for n in ("__init__.py", "_roots.py", "calc.py")])
        moved = [(r[0], PKG + "calc.py", *r[2:]) for r in (ROW_GUARD, ROW_ADD, head_row or base_row)]
        self.split(mutation=mutation_text(moved[:2] + [ROW_OTHER, moved[2]]), **over)
        rc, out, err = self.check(*(args or GOOD_ARGS))
        self.assertEqual(rc, 0, out + err)
        return out

    def record(self, out: str) -> str:
        lines = [ln for ln in out.splitlines() if ln.startswith(S.RECORD_HEAD)]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def test_a_name_the_child_cannot_read_is_told(self) -> None:
        out = self.run_rows(ROW_STATE)
        self.assertIn("4. 変異の表: OK — 元を名指す行 3（子に置換前が 1 回だけある 3・うち --via の読み替えだけ 0）"
                      "・子を名指して足した行 0・置換後の名前の知らせ 1", out)
        self.assertIn("知らせ: 置換後に、 当てた子で読めない名前を使う行が 1（NG にしない。", out)
        self.assertIn(NAME_NOTE + "_STATE\n", out)
        self.assertIn("変異の行 3（置換後の名前の知らせ 1）・道具", self.record(out))

    def test_a_row_moved_by_the_alias_read_that_keeps_the_old_name_is_told(self) -> None:
        # 置換前だけに子の別名を付け、 置換後は元の名前のまま（MirumeAI/GDM-inspection-engine#1452 で直した形）
        out = self.run_rows(ROW_ROOT, root_row(after=ROW_ROOT[3]))
        self.assertIn("・うち --via の読み替えだけ 1）・子を名指して足した行 0・置換後の名前の知らせ 1", out)
        self.assertIn("知らせ: 置換後が子で読めない名前を使う: 「守り: 根を数えない」（表の 3 番・src/pkg/web/big/calc.py）:"
                      " PROJECT_ROOT\n", out)
        self.assertIn("変異の行 3（読み替えだけ 1・置換後の名前の知らせ 1）・道具", self.record(out))

    def test_names_the_child_can_read_are_not_told(self) -> None:
        cases = {
            "子の別名の属性で読む": state_row("    return x + _roots._STATE['n']\n"),
            "関数の中の import": state_row("    from ._roots import _STATE\n    return x + _STATE['n']\n"),
            "引数と組み込み": state_row("    return x * len(str(x))\n"),
            "内包の変数": state_row("    return sum(i for i in range(x)) + LIMIT\n"),
            ":= で付ける名前": state_row("    return (y := x) + y\n"),
            "子の上の段の定義": state_row("    return helper(x - 1) if x else run(x)\n"),
            "属性の名前は見ない": state_row("    return x + LIMIT.denominator.real\n"),
            "名前の無い置換後": state_row(""),
        }
        for why, row in cases.items():
            with self.subTest(why=why):
                out = self.run_rows(row)
                self.assertIn("・置換後の名前の知らせ 0", out)
                self.assertNotIn("知らせ: 置換後", out)
                self.assertIn("変異の行 3・道具", self.record(out))
        with self.subTest(why="--via の読み替えで子の別名を付けた置換後"):
            out = self.run_rows(ROW_ROOT, root_row())
            self.assertIn("・うち --via の読み替えだけ 1）・子を名指して足した行 0・置換後の名前の知らせ 0", out)

    def test_names_after_a_return_are_told_too(self) -> None:
        # 届かない所（return の後ろ）の名前も、 字のとおり知らせに出る（知らせなので出てよい。 落ちない変異の名前なので、
        # 直す要が無いかを人が見る）
        out = self.run_rows(state_row("    return x\n    return x + _STATE['n'] + _CURRENT\n"))
        self.assertIn(NAME_NOTE + "_CURRENT、_STATE\n", out)

    def test_a_row_that_breaks_the_child_cannot_be_read(self) -> None:
        out = self.run_rows(state_row("    return x +\n"))
        self.assertIn("知らせ: 置換後を解析できない: 「守り: 足す数を状態から取る」（表の 3 番・src/pkg/web/big/calc.py。", out)
        self.assertIn("・置換後の名前の知らせ 1", out)

    def test_names_from_star_imports(self) -> None:
        star = CALC.replace("from . import _roots\n", "from . import _roots\nfrom ..roots import *\n")
        out = self.run_rows(state_row("    return x + len(get_root())\n"), calc=star)
        self.assertIn("・置換後の名前の知らせ 0", out)
        outside = CALC.replace("from . import _roots\n", "from . import _roots\nfrom os.path import *\n")
        out = self.run_rows(state_row("    return x + len(sep)\n"), calc=outside)
        self.assertIn(NAME_NOTE + "sep（子が head に無いモジュールを * で読むので、 その名前は読み切れない）", out)


class UnreadNamesTest(unittest.TestCase):
    """置換後の名前の照らし（`unread_names`）の、 名前が付く所（MirumeAI/.github#748）。"""

    TEXT = '''"""作り物の子。"""
import os
from . import _run

G0 = 1


def outer(a, *rest, k=1, **kw):
    local = 1
    try:
        pass
    except ValueError as err:
        pass
    for item in rest:
        pass
    with open(a) as fh:
        pass

    def inner(b):
        return b

    return local


def setter():
    global G1
    G1 = 2


class Box:
    K = 1

    def size(self):
        return 0
'''

    def unread(self, before: str, after: str):
        return S.unread_names(self.TEXT, ast.parse(self.TEXT), before, after)

    def test_scopes(self) -> None:
        cases = [
            # 囲む関数（入れ子なら外も）の引数と中で付く名前・上の段の名前・global・組み込み・モジュールの名前
            ("        return b\n", "        return (b, local, a, k, kw, rest, err, item, fh, inner, outer, G0, G1, os.sep,"
                                    " _run._last, len, __file__, __name__)\n", []),
            ("        return b\n", "        return b + nothing\n", ["nothing"]),
            # class の本体の名前は、 本体で読むときだけ読める（メソッドの中では読めない）
            ("        return 0\n", "        return K\n", ["K"]),
            ("    K = 1\n", "    K = 1\n    J = K + len(dir())\n", []),
            # lambda の引数・内包の変数・:=（内包の中の := は囲む関数に付く）
            ("        return 0\n", "        return lambda q: q + self.K\n", []),
            ("        return 0\n", "        return [m for m in range(2) if (w := m)] + [w]\n", []),
            # 属性の読みは x だけを見る
            ("        return 0\n", "        return missing.attr.deeper\n", ["missing"]),
            # 関数の段の置換後で、 どこにも付かない名前
            ("    return local\n", "    return local + never\n", ["never"]),
        ]
        for before, after, want in cases:
            with self.subTest(after=after):
                self.assertEqual(self.unread(before, after), want)

    def test_before_names_and_unreadable_texts(self) -> None:
        # 置換前の所に出る名前（ここでは子のどこにも付かない g）は、 読めると数える
        text = "def f(x):\n    return g(x)\n"
        tree = ast.parse(text)
        self.assertEqual(S.unread_names(text, tree, "    return g(x)\n", "    return g(x) + h\n"), ["h"])
        self.assertEqual(S.unread_names(text, tree, "g(x)", "g"), [])
        self.assertIsNone(S.unread_names(text, tree, "g(x)", "g(x"))
        self.assertEqual(S.unread_names(text, tree, "g(x)", ""), [])
        self.assertEqual(S.unread_names(text, tree, "no such", "h"), [])
        # 字の中・注釈の中の名前は読まない。 全角の字の後ろの列（ast はバイトで数える）も合う
        text = 'def f(x):\n    s = "名前"; return x\n'
        tree = ast.parse(text)
        self.assertEqual(S.unread_names(text, tree, "return x", "return y  # z"), ["y"])
        self.assertEqual(S.unread_names(text, tree, "return x", "return 'w'"), [])


class StopTest(_Base):
    def stop(self, want: str, *argv: str) -> None:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = S.main(list(argv))
        self.assertEqual(rc, 2, out.getvalue() + err.getvalue())
        self.assertIn(want, err.getvalue())
        self.assertNotIn(str(self.tmp), out.getvalue() + err.getvalue())

    def test_stops(self) -> None:
        self.split()
        r = str(self.root)
        self.stop("--module の道が基準の commit にありません", "--repo", r, "--base", self.base, "--module", "src/pkg/no.py")
        self.stop("絶対の道", "--repo", r, "--base", self.base, "--module", "/src/pkg/web/big.py")
        self.stop("`.`・`..`", "--repo", r, "--base", self.base, "--module", "src/../big.py")
        self.stop("__init__.py", "--repo", r, "--base", self.base, "--module", "src/pkg/web/__init__.py")
        self.stop("基準の commit を読めません", "--repo", r, "--base", "no-such-rev", "--module", MODULE)
        self.stop("基準の commit の書き方が違います", "--repo", r, "--base=-x", "--module", MODULE)
        self.stop("--via は", "--repo", r, "--base", self.base, "--module", MODULE, "--via", "a.b.c")
        inside = subprocess.run(["git", "-C", str(self.tmp), "rev-parse", "--is-inside-work-tree"],
                                capture_output=True, text=True).stdout.strip() == "true"
        if not inside:              # 一時の dir が別の git の作業ツリーの中なら、 この確かめは飛ばす
            self.stop("git の作業ツリーではありません", "--repo", str(self.tmp), "--base", self.base, "--module", MODULE)

    def test_no_children(self) -> None:
        self.commit({}, delete=[MODULE])
        self.stop("移した先（子）が見つかりません",
                  "--repo", str(self.root), "--base", self.base, "--module", MODULE)

    def test_both_module_and_package(self) -> None:
        self.commit(head_files())
        self.stop("元の道と、 同じ名前の包みの入口が head の両方にあります",
                  "--repo", str(self.root), "--base", self.base, "--module", MODULE)

    def test_unparsable_child(self) -> None:
        self.split(calc="def broken(:\n")
        self.stop("head の src/pkg/web/big/calc.py を Python として読めません",
                  "--repo", str(self.root), "--base", self.base, "--module", MODULE)


if __name__ == "__main__":
    unittest.main()
