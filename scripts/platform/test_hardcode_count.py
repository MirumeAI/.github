#!/usr/bin/env python3
"""決め打ちを数える道具（`hardcode_count.py`）の試験（#583。 MirumeAI/development-docs#1242 の E2）。

**照らす Repository のコードを import しない・値を出さない。** 作り物の小さなソースを一時の dir に書いて数え、 規則ごとに
当たる物・当たらない物・`# 守り: <理由>` で外れる物と、 標準出力・JSON・TSV・止める文に文字の中身と数の値と守りの理由が
出ないこと、 読み込むと止まるソースでも数えられることを照らす。

作り物の値は実在しない物にする（IP は文書用の範囲 `192.0.2.x`、 道は `/home/example-secret/...`）。
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import hardcode_count as H  # noqa: E402

#: 出力に出てはいけない字（作り物の値と守りの理由）
SECRETS = ("example-secret", "192.0.2.10", "192.0.2.11", "17:30", "7919", "値の中身ALPHA", "許す method は変えない",
           "門番の範囲", "EXAMPLE_FLAG", "壊れた行の中身")


def make_root(test: unittest.TestCase, files: dict) -> Path:
    """`<一時の dir>/repo/pkg/<名前>` に作り物のソースを書き、 `repo` を返す。"""
    td = tempfile.TemporaryDirectory()
    test.addCleanup(td.cleanup)
    root = Path(td.name) / "repo"
    for rel, text in files.items():
        p = root / "pkg" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def scan(test: unittest.TestCase, files: dict, **kw) -> dict:
    return H.count(make_root(test, files), ["pkg"], **kw)


def by_name(res: dict, rule: str) -> dict:
    return {r["name"]: r for r in res["rows"] if r["rule"] == rule}


def run_main(args: list) -> "tuple[int, str, str]":
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = H.main(args)
    return rc, out.getvalue(), err.getvalue()


CLOSED = '''\
MODES = ("a", "b")
KINDS = frozenset({"x", "y"})
NAMES = {"p": 1, "q": 2}
FIRST = ["m", "n"]
OPTS = dict(k1=1, k2=2)
ONE = ("only",)
NUMS = (1, 2, 3)
UNUSED = ("u", "v")
TOP = ("t", "w")
SECRET_TABLE = ("値の中身ALPHA", "b")
METHODS = ("GET", "HEAD")  # 守り: 許す method は変えない
# 守り: 門番の範囲
SCOPES = ("s1", "s2")
EMPTY = ("e1", "e2")  # 守り:
TEXT = ("# 守り: 文字の中", "z")
if "t" in TOP:
    pass


def f(x):
    return x in MODES or x not in KINDS or x in ONE or x in NUMS or x in SECRET_TABLE


class C:
    def m(self, k):
        return k in NAMES.keys() or k == FIRST[0] or k in set(OPTS)


def g(x):
    return x in METHODS or x in SCOPES or x in EMPTY or x in TEXT
'''

CASE = '''\
import datetime

DATA_ROOT = "/home/example-secret/data"
MOUNTS = {"nas": "/mnt/example-secret-share"}
CAMERA = "192.0.2.10"
URL = "http://192.0.2.11:8000/x"
SHIFT = ("08:00", "17:30")
SHIFT_TEXT = "08:00-17:30"
WINDOW = (datetime.time(8, 0), datetime.time(17, 30))
ROI = (10, 20, 7919, -480)
WIN = "C:\\\\example-secret"
REL = "data/images"
LOCAL = "127.0.0.1"
ANY = "0.0.0.0"
ONE_TIME = "08:00"
SMALL = (1, 2, 3)
FLAGS = (True, False, True, False)
__version__ = "1.2.3.4"


def f():
    inner = "/home/example-secret/x"
    return inner
'''

GLOBAL = '''\
import logging
import re
import threading
from collections import defaultdict

CACHE = {}
ITEMS = []
SEEN = set()
COUNTS = defaultdict(int)
NAMES = ("a", "b")
logger = logging.getLogger(__name__)
pattern = re.compile("x")
lock = threading.Lock()
app = make_app()
APP = make_app()
__all__ = ["f"]


def f():
    global app, counter
    local = {}
    return local
'''

EFFECT = '''\
import logging
import os
import re
import sys
import sys as system
from dataclasses import dataclass
from os import environ
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypeVar

T = TypeVar("T")
HERE = Path(__file__).resolve().parent
OTHER = Path(__file__).resolve().with_name("x")
PATTERN = re.compile("a")
log = logging.getLogger(__name__)
logging.basicConfig()
FLAG = os.getenv("EXAMPLE_FLAG", "").split(",")
WORDS = {h.strip() for h in ("a ", "b ")}


class Row(NamedTuple):
    a: str


ROWS = (Row("a"), Row("b"))
TABLE = {"a": 1, "b": 2}
VALUE = TABLE.get("a")
sys.path.insert(0, "x")
environ["EXAMPLE"] = "1"
os.environ.setdefault("EXAMPLE2", "1")


@dataclass(frozen=True)
class D:
    x: int = 0


@dataclass
class E:
    y: int = 0


@router.get("/x", dependencies=[make_dep()])
def view():
    setup_inside()


@register
def other():
    pass


def load():
    system.path.append("y")
    os.putenv("A", "1")
    del os.environ["B"]


if __name__ == "__main__":
    main()
if TYPE_CHECKING:
    only_for_types()
try:
    start_worker()
except ImportError:
    pass
later = lambda: side()  # noqa: E731
'''


class ClosedTableTest(unittest.TestCase):
    def test_tables_compared_in_functions_hit_and_others_do_not(self):
        res = scan(self, {"m.py": CLOSED})
        got = {n: r["kind"] for n, r in by_name(res, "closed_table").items()}
        self.assertEqual(got, {"MODES": "seq", "KINDS": "set", "NAMES": "dict", "FIRST": "seq", "OPTS": "dict",
                               "SECRET_TABLE": "seq", "EMPTY": "seq", "TEXT": "seq"})

    def test_the_guard_mark_moves_a_table_out_and_is_counted_apart(self):
        res = scan(self, {"m.py": CLOSED})
        self.assertEqual(set(by_name(res, "closed_table_guarded")), {"METHODS", "SCOPES"})
        self.assertEqual(res["counts"]["closed_table_guarded"], {"hits": 2, "entries": 2})
        self.assertEqual(res["counts"]["closed_table"], {"hits": 8, "entries": 8})


class CaseValueTest(unittest.TestCase):
    def test_paths_ips_time_windows_and_int_tuples(self):
        res = scan(self, {"m.py": CASE})
        got = {n: r["kind"] for n, r in by_name(res, "case_value").items()}
        self.assertEqual(got, {"DATA_ROOT": "path", "MOUNTS": "path", "CAMERA": "ipv4", "URL": "ipv4",
                               "SHIFT": "time_window", "SHIFT_TEXT": "time_window", "WINDOW": "time_window",
                               "ROI": "int_tuple", "WIN": "path"})


class GlobalStateTest(unittest.TestCase):
    def test_mutable_values_call_results_on_lower_names_and_global_statements(self):
        res = scan(self, {"m.py": GLOBAL})
        got = {n: r["kind"] for n, r in by_name(res, "global_state").items()}
        self.assertEqual(got, {"CACHE": "literal", "ITEMS": "literal", "SEEN": "literal", "COUNTS": "literal",
                               "lock": "call", "app": "call", "f:app": "global", "f:counter": "global"})


class ImportSideEffectTest(unittest.TestCase):
    def test_module_level_calls_decorators_and_writes(self):
        res = scan(self, {"m.py": EFFECT})
        got = {n: (r["kind"], r["count"]) for n, r in by_name(res, "import_side_effect").items()}
        self.assertEqual(got, {
            "logging.basicConfig": ("call", 1), "os.getenv": ("call", 1), "start_worker": ("call", 1),
            "<module>:sys.path": ("sys.path", 1), "<module>:os.environ": ("os.environ", 2),
            "router.get": ("decorator", 1), "register": ("decorator", 1),
            "load:sys.path": ("sys.path", 1), "load:os.environ": ("os.environ", 2)})

    def test_the_allowed_calls_are_not_counted_even_alone(self):
        src = "import re\nimport logging\nfrom typing import TypeVar\nfrom collections import namedtuple\n" \
              "from dataclasses import dataclass\nP = re.compile('a')\nL = logging.getLogger('x')\n" \
              "S = frozenset({'a'})\nT = TypeVar('T')\nN = namedtuple('N', 'a b')\n\n\n@dataclass\nclass K:\n" \
              "    a: int = 0\n"
        res = scan(self, {"m.py": src})
        self.assertEqual(by_name(res, "import_side_effect"), {})


class LengthTest(unittest.TestCase):
    def test_functions_and_modules_over_the_limits(self):
        long_fn = "def long():\n" + "    x = 1\n" * 100
        ok_fn = "def ok():\n" + "    x = 1\n" * 99
        method = "class K:\n    def m(self):\n" + "        x = 1\n" * 100
        res = scan(self, {"a.py": long_fn + ok_fn + method, "big.py": "x = 1\n" * 1001, "fit.py": "x = 1\n" * 1000})
        fn = by_name(res, "function_length")
        self.assertEqual({n: r["length"] for n, r in fn.items()}, {"long": 101, "K.m": 101})
        mod = [(r["file"], r["length"]) for r in res["rows"] if r["rule"] == "module_length"]
        self.assertEqual(mod, [("pkg/big.py", 1001)])

    def test_the_limits_can_be_given(self):
        res = scan(self, {"a.py": "def f():\n    a = 1\n    b = 2\n"}, function_lines=2, module_lines=2)
        self.assertEqual(set(by_name(res, "function_length")), {"f"})
        self.assertEqual(set(by_name(res, "module_length")), {"<module>"})


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.root = make_root(self, {"a.py": CLOSED, "b/c.py": CASE, "b/d.py": GLOBAL, "e.py": EFFECT})
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.out = Path(td.name)

    def test_the_outputs_have_no_values(self):
        rc, out, err = run_main(["--root", str(self.root), "--package", "pkg", "--json", str(self.out / "h.json"),
                                 "--tsv", str(self.out / "h.tsv")])
        self.assertEqual(rc, 0, err)
        texts = [out, err, (self.out / "h.json").read_text(encoding="utf-8"),
                 (self.out / "h.tsv").read_text(encoding="utf-8")]
        for t in texts:
            for s in SECRETS:
                self.assertNotIn(s, t)
        self.assertNotIn(str(self.root), "".join(texts))

    def test_the_json_and_tsv_are_sorted_lists_for_a_baseline(self):
        rc, out, err = run_main(["--root", str(self.root), "--package", "pkg", "--json", str(self.out / "h.json"),
                                 "--tsv", str(self.out / "h.tsv")])
        self.assertEqual(rc, 0, err)
        data = json.loads((self.out / "h.json").read_text(encoding="utf-8"))
        self.assertEqual((data["schema"], data["method"], data["files"], data["packages"]), (1, 1, 4, ["pkg"]))
        self.assertEqual(set(data["counts"]), set(H.RULES))
        keys = [(r["file"], r["name"], r["rule"]) for r in data["rows"]]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual({r["file"] for r in data["rows"]}, {"pkg/a.py", "pkg/b/c.py", "pkg/b/d.py", "pkg/e.py"})
        for rule, c in data["counts"].items():
            mine = [r for r in data["rows"] if r["rule"] == rule]
            self.assertEqual(c, {"hits": sum(r["count"] for r in mine), "entries": len(mine)})
            self.assertIn(f"{rule}\t{c['hits']}\t{c['entries']}", out)
        tsv = (self.out / "h.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(tsv[0], "file\tname\trule\tcount\tlength\tkind\tlines")
        self.assertEqual([tuple(x.split("\t")[:3]) for x in tsv[1:]], keys)

    def test_it_does_not_write_under_the_root(self):
        for flag in ("--json", "--tsv"):
            rc, out, err = run_main(["--root", str(self.root), "--package", "pkg", flag, str(self.root / "h.out")])
            self.assertEqual((rc, out), (2, ""))
            self.assertIn("--root の下に書きません", err)
            self.assertFalse((self.root / "h.out").exists())


class ReadOnlyTest(unittest.TestCase):
    def test_the_scanned_code_is_not_imported_or_run(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        marker = Path(td.name) / "ran"
        src = f"open({str(marker)!r}, 'w').close()\nraise SystemExit(3)\n"
        res = scan(self, {"__init__.py": src, "m.py": "import pkg\n" + src})
        self.assertFalse(marker.exists())
        self.assertEqual(res["files"], 2)
        self.assertNotIn("pkg", sys.modules)

    def test_the_tool_has_no_way_to_import_or_run_code(self):
        tree = ast.parse((HERE / "hardcode_count.py").read_text(encoding="utf-8"))
        names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                 for a in n.names} | {n.module.split(".")[0] for n in ast.walk(tree)
                                      if isinstance(n, ast.ImportFrom) and n.module}
        self.assertFalse(names & {"importlib", "runpy", "subprocess", "pkgutil"}, names)
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertFalse(called & {"exec", "eval", "compile", "__import__"}, called)


class StopsTest(unittest.TestCase):
    def test_bad_packages_stop(self):
        root = make_root(self, {"m.py": "x = 1\n", "n.txt": ""})
        for pkg in ("nothing", "../repo/pkg", str(root / "pkg"), "pkg/n.txt"):
            rc, out, err = run_main(["--root", str(root), "--package", pkg])
            self.assertEqual((rc, out), (2, ""), pkg)
            self.assertIn("数えられません", err)
        rc, out, err = run_main(["--root", str(root / "none"), "--package", "pkg"])
        self.assertEqual(rc, 2)
        rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--function-lines", "0"])
        self.assertEqual(rc, 2)

    def test_a_package_without_python_stops(self):
        root = make_root(self, {"n.txt": ""})
        rc, out, err = run_main(["--root", str(root), "--package", "pkg"])
        self.assertEqual((rc, out), (2, ""))

    def test_a_broken_file_stops_with_its_path_and_line_only(self):
        root = make_root(self, {"ok.py": "x = 1\n", "sub/bad.py": "x = 1\ny = ('壊れた行の中身'\n"})
        rc, out, err = run_main(["--root", str(root), "--package", "pkg"])
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("pkg/sub/bad.py の", err)
        self.assertNotIn("壊れた行の中身", err)
        self.assertNotIn(str(root), err)

    def test_symlinks_are_not_read(self):
        outside = make_root(self, {"far.py": 'DATA = "/home/example-secret/far"\n'})
        root = make_root(self, {"m.py": "x = 1\n"})
        os.symlink(outside / "pkg" / "far.py", root / "pkg" / "link.py")
        os.symlink(outside / "pkg", root / "pkg" / "linked_dir")
        res = H.count(root, ["pkg"])
        self.assertEqual((res["files"], res["skipped_symlinks"]), (1, 1))
        self.assertEqual(res["rows"], [])


if __name__ == "__main__":
    unittest.main()
