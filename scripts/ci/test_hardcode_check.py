#!/usr/bin/env python3
"""Core の決め打ちの検査（`hardcode_check.py`）の試験（#585。 MirumeAI/development-docs#1242 の X1。 数える所は #583）。

**照らす Repository のコードを import しない・値を出さない。** 作り物の小さなソースを一時の dir に書いて数え、 規則ごとに
当たる物・当たらない物・`# 守り: <理由>` で外れる物・Web の経路の登録の扱い（2026-12-22 の利用者の決定 3-a）と、 基準の表
との照らし（表に無い当たり・消えた当たり・数の増減・長さの伸びで止まり、 縮みは止めない。 `--shrink` は減る向きにだけ
直す。 表の形の誤りは照らさずに止まる）、 再利用 workflow の段（入力 `run-hardcode-check`）と同じ流し方（引数なしで
`CI_ROOT`）を照らす。 標準出力・JSON・TSV・表・止める文に、 文字の中身と数の値と守りの理由が出ないことも照らす。

作り物の値は実在しない物にする（IP は文書用の範囲 `192.0.2.x`、 道は `/home/example-secret/...`）。 守りを 1 つずつ壊す
行は `scripts/ci/mutation_check.py` の表にある。
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import hardcode_check as H  # noqa: E402

TOOL = HERE / "hardcode_check.py"
REUSABLE = ROOT / ".github" / "workflows" / "basic-checks-reusable.yml"
INPUT = "run-hardcode-check"
#: 出力に出てはいけない字（作り物の値と守りの理由）
SECRETS = ("example-secret", "192.0.2.10", "192.0.2.11", "17:30", "7919", "値の中身ALPHA", "許す method は変えない",
           "門番の範囲", "EXAMPLE_FLAG", "壊れた行の中身")


def make_root(test: unittest.TestCase, files: dict) -> Path:
    """`<一時の dir>/repo/pkg/<名前>` に作り物のソースを書き、 `repo` を返す（`repo/scripts/ci/` も作る）。"""
    td = tempfile.TemporaryDirectory()
    test.addCleanup(td.cleanup)
    root = Path(td.name) / "repo"
    (root / "scripts" / "ci").mkdir(parents=True)
    for rel, text in files.items():
        p = root / "pkg" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def put(root: Path, files: dict) -> None:
    """作り物のソースを書き直す（`None` は消す）。"""
    for rel, text in files.items():
        p = root / "pkg" / rel
        if text is None:
            p.unlink()
        else:
            p.write_text(textwrap.dedent(text), encoding="utf-8")


def scan(test: unittest.TestCase, files: dict, **kw) -> dict:
    return H.count(make_root(test, files), ["pkg"], **kw)


def by_name(res: dict, rule: str) -> dict:
    return {r["name"]: r for r in res["rows"] if r["rule"] == rule}


def run_main(args: list) -> "tuple[int, str, str]":
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = H.main(args)
    return rc, out.getvalue(), err.getvalue()


def table_of(root: Path) -> dict:
    return json.loads((root / H.BASELINE).read_text(encoding="utf-8"))


def write_table(root: Path, entries: list, **head) -> None:
    data = {"schema": 1, "method": H.METHOD, "packages": ["pkg"], "function_lines": 100, "module_lines": 1000,
            "entries": entries}
    data.update(head)
    (root / H.BASELINE).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def drafted(test: unittest.TestCase, files: dict) -> Path:
    """作り物のソースと、 今の当たりで作った基準の表を置いた `repo`。"""
    root = make_root(test, files)
    rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--draft", str(root / H.BASELINE)])
    test.assertEqual(rc, 0, err)
    return root


def check(root: Path, *args: str) -> "tuple[int, str, str]":
    return run_main(["--root", str(root), *args])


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

WEB = '''\
import fastapi
from fastapi import APIRouter, Depends, FastAPI

router = APIRouter(prefix="/x", dependencies=[Depends(make_guard("a"))])
other: APIRouter = fastapi.APIRouter()
auth = Depends(check)
GUARD = make_guard("b")
app = FastAPI()
app.include_router(router)
app.add_middleware(Thing)
app.mount("/s", make_static())
router.include_router(other)
router.dependencies.append(Depends(make_guard("c")))


@router.get("/a")
def a():
    pass


@other.post("/b", dependencies=[Depends(check)])
async def b():
    pass


@router.api_route("/c", methods=["GET"])
def c():
    pass


@app.get("/d")
def d():
    pass


@app.middleware("http")
async def mw(request, call_next):
    pass


@app.on_event("startup")
def start():
    pass


@app.exception_handler(ValueError)
def bad(request, exc):
    pass
'''

#: 基準の表の試験の作り物（当たり: 閉じた値の表 MODES・大域の状態 CACHE・読み込みの時の副作用 os.getenv と
#: logging.basicConfig・関数の長さ long〔121 行〕）
BASE = '''\
import logging
import os

MODES = ("a", "b")
CACHE = {}
FLAG = os.getenv("EXAMPLE_FLAG")
logging.basicConfig()


def f(x):
    return x in MODES
'''
LONG = "\n\ndef long():\n" + "    x = 1\n" * 120


def base(**changes) -> str:
    text = BASE + LONG
    for old, new in changes.items():
        text = text.replace(old, new)
    return text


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
        # `router` はこのモジュールで経路の表を置いていないので、 その上の飾りは数える（決定 3-a は名前によらない）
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


#: ほかのモジュールの型の試験の作り物（決定 62-1-a）: 型と、 型でない物（ふつうのクラス・関数）を置くモジュール
SHAPES = '''\
from dataclasses import dataclass
from typing import NamedTuple


class Row(NamedTuple):
    a: str

    @classmethod
    def make(cls):
        return cls("a")


@dataclass(frozen=True)
class Data:
    x: int = 0


class Plain:
    def __init__(self, a):
        self.a = a


def make_row(a):
    return Row(a)
'''


class OtherModuleTypesTest(unittest.TestCase):
    """ほかのモジュールの NamedTuple・dataclass を作る呼び出し（2026-12-25 の利用者の決定 62-1-a。 #659）: 照らす
    パッケージの中の型に辿れる物だけを数えず、 関数・ふつうのクラス・辿れない物は今どおり数える。"""

    def effects_in(self, res: dict, rel: str) -> dict:
        return {r["name"]: r["count"] for r in res["rows"] if r["rule"] == "import_side_effect" and r["file"] == rel}

    def test_records_of_other_modules_are_not_counted(self):
        # 相対・絶対・別名・モジュールの属性・パッケージの __init__ と別のモジュールでの受け渡し
        res = scan(self, {
            "__init__.py": "",
            "shapes.py": SHAPES,
            "common/__init__.py": "from ..shapes import Row\nfrom . import inner\n",
            "common/inner.py": "from pkg.shapes import Data as Inner\n",
            "m.py": '''\
                import pkg.shapes
                from . import shapes as s
                from .common import Row
                from .common import inner
                from pkg.common.inner import Inner
                from .shapes import Data, Plain, make_row

                ROWS = (Row("a"), s.Row("b"), Data(1), pkg.shapes.Data(2), Inner(3), inner.Inner(4),
                        Row("c", Data(Row("d"))))
                OTHERS = (Plain("a"), make_row("b"), s.make_row("c"), s.Plain("d"))
                ''',
        })
        self.assertEqual(self.effects_in(res, "pkg/m.py"), {".shapes.Plain": 2, ".shapes.make_row": 2})
        self.assertEqual({r["file"] for r in res["rows"] if r["rule"] == "import_side_effect"}, {"pkg/m.py"})

    def test_functions_plain_classes_and_what_cannot_be_followed_are_counted(self):
        res = scan(self, {
            "__init__.py": "",
            "shapes.py": SHAPES,
            "star.py": "from .shapes import *\nfrom .shapes import Row\n\nSTAR = (Row('a'),)\n",
            "loop_a.py": "from .loop_b import Thing\n",
            "loop_b.py": "from .loop_a import Thing\n",
            "redo.py": "from .shapes import Row\n\nRow = wrap(Row)\n",
            "m.py": '''\
                from outside.shapes import Row as Far
                from .shapes import Row
                from .redo import Row as Redone
                from .loop_a import Thing
                from ... import Up
                from .shapes import Row as Shared
                try:
                    from .shapes import Row as Maybe
                except ImportError:
                    Maybe = None


                def reset():
                    global Shared
                    Shared = None


                ITEMS = (Far("a"), Row.make(), Redone("b"), Thing(), Up(), Maybe("c"), Shared("d"))
                ''',
        })
        self.assertEqual(self.effects_in(res, "pkg/m.py"), {
            "outside.shapes.Row": 1, ".shapes.Row.make": 1, ".redo.Row": 1, ".loop_a.Thing": 1, "...Up": 1,
            ".shapes.Row": 2})
        self.assertEqual(self.effects_in(res, "pkg/star.py"), {".shapes.Row": 1})

    def test_the_module_names_follow_the_init_files(self):
        root = make_root(self, {"__init__.py": "", "a/__init__.py": "", "a/t.py": "", "b/t.py": ""})
        self.assertEqual(H.module_name(root / "pkg" / "a" / "t.py", "pkg/a/t.py"), ("pkg.a.t", False))
        self.assertEqual(H.module_name(root / "pkg" / "a" / "__init__.py", "pkg/a/__init__.py"), ("pkg.a", True))
        self.assertEqual(H.module_name(root / "pkg" / "__init__.py", "pkg/__init__.py"), ("pkg", True))
        # __init__.py の無い dir はパッケージと読まない（その下のモジュールは、 そこから始まる名前）
        self.assertEqual(H.module_name(root / "pkg" / "b" / "t.py", "pkg/b/t.py"), ("t", False))
        # 照らすパッケージを下の dir だけにしても、 名前は __init__.py を辿って決める
        put(root, {"a/m.py": "from pkg.a.t import Row\nfrom .t import Row as Same\n\nX = (Row('a'), Same('b'))\n",
                   "a/t.py": SHAPES})
        res = H.count(root, ["pkg/a"])
        self.assertEqual(self.effects_in(res, "pkg/a/m.py"), {})

    def test_lower_names_from_other_module_tuples_are_still_global_state(self):
        # 決定 62-1-a は読み込みの時の呼び出しの扱い。 大域の状態は、 今どおり同じモジュールの NamedTuple だけを外す
        res = scan(self, {
            "__init__.py": "",
            "shapes.py": SHAPES,
            "m.py": "from typing import NamedTuple\nfrom .shapes import Row\n\n\nclass Own(NamedTuple):\n"
                    "    a: str\n\n\nrow = Row('a')\nown = Own('b')\n",
        })
        self.assertEqual(self.effects_in(res, "pkg/m.py"), {})
        self.assertEqual({n: r["kind"] for n, r in by_name(res, "global_state").items()}, {"row": "call"})


class WebRouteTest(unittest.TestCase):
    """Web の経路の登録（2026-12-22 の利用者の決定 3-a）: 経路の飾り・`APIRouter()`・`Depends()` は数えず、 アプリへの
    足し込みは数える。"""

    def test_route_declarations_are_not_counted_and_app_additions_are(self):
        res = scan(self, {"m.py": WEB})
        got = {n: (r["kind"], r["count"]) for n, r in by_name(res, "import_side_effect").items()}
        self.assertEqual(got, {
            "make_guard": ("call", 1), "fastapi.FastAPI": ("call", 1),
            "app.include_router": ("call", 1), "app.add_middleware": ("call", 1), "app.mount": ("call", 1),
            "make_static": ("call", 1),
            "router.include_router": ("call", 1), "router.dependencies.append": ("call", 1),
            "app.get": ("decorator", 1), "app.middleware": ("decorator", 1), "app.on_event": ("decorator", 1),
            "app.exception_handler": ("decorator", 1)})

    def test_the_app_is_global_state_and_routers_and_depends_are_not(self):
        res = scan(self, {"m.py": WEB})
        self.assertEqual({n: r["kind"] for n, r in by_name(res, "global_state").items()}, {"app": "call"})

    def test_a_name_that_is_not_only_a_router_is_not_a_router(self):
        src = textwrap.dedent('''\
            from fastapi import APIRouter
            from .routes import shared

            router = APIRouter()
            router = wrap(router)
            made = make_router()


            @router.get("/a")
            def a():
                pass


            @shared.get("/b")
            def b():
                pass


            @made.post("/c")
            def c():
                pass
            ''')
        res = scan(self, {"m.py": src})
        decorators = {n for n, r in by_name(res, "import_side_effect").items() if r["kind"] == "decorator"}
        self.assertEqual(decorators, {"router.get", ".routes.shared.get", "made.post"})

    def test_only_route_methods_of_a_router_are_left_out(self):
        src = "from fastapi import APIRouter\nrouter = APIRouter()\n\n\n@router.on_event('startup')\ndef s():\n" \
              "    pass\n"
        res = scan(self, {"m.py": src})
        self.assertEqual(set(by_name(res, "import_side_effect")), {"router.on_event"})


#: 包みの子の経路の表の試験の作り物（#741）: 経路の表だけを置く子と、 それを受け渡す子と包みの入口
ROUTER_MODULE = "from fastapi import APIRouter\n\nrouter = APIRouter(prefix=\"/api\")\n"


def route(name: str, method: str = "get") -> str:
    """`name` の上の経路の飾り 1 つと関数（関数の名前は飾りの相手から作る）。"""
    fn = re.sub(r"\W", "_", name) + "_" + method
    return f"\n\n@{name}.{method}(\"/{fn}\")\ndef {fn}():\n    pass\n"


class PackageRouterTest(unittest.TestCase):
    """包みの子で作った経路の表を import して足す経路の飾り（決定 3-a の読みを包みに広げる。 #741）: 照らすパッケージの
    中で、 そのモジュールの段で `ROUTER_CALLS` の呼び出しだけを 1 回だけ置いた名前に辿れる物は経路の表と読み、 辿れない
    物・ほかの物も置いた名前・アプリ・経路の表の上のほかの呼び出しは今どおり数える。"""

    def effects_in(self, res: dict, rel: str) -> dict:
        return {r["name"]: r["count"] for r in res["rows"] if r["rule"] == "import_side_effect" and r["file"] == rel}

    def test_routers_of_other_modules_are_routers(self):
        # 相対・絶対・別名・モジュールの属性・子と包みの入口での受け渡し
        res = scan(self, {
            "__init__.py": "",
            "web/__init__.py": "from ._router import router\nfrom . import pages\n",
            "web/_router.py": ROUTER_MODULE,
            "web/relay.py": "from ._router import router\n",
            "web/pages.py": "from fastapi import Depends\n"
                            "from ._router import router\n"
                            "from . import _router\n"
                            "from . import _router as R\n"
                            "from pkg.web._router import router as absolute\n"
                            "import pkg.web._router\n"
                            "from .relay import router as relayed\n"
                            "from pkg.web import router as via_init\n"
                            + route("router") + route("router", "websocket") + route("_router.router", "post")
                            + route("R.router", "put") + route("absolute", "delete")
                            + route("pkg.web._router.router", "patch") + route("relayed", "api_route")
                            + route("via_init", "options"),
        })
        self.assertEqual(self.effects_in(res, "pkg/web/pages.py"), {})
        self.assertEqual({r["file"] for r in res["rows"] if r["rule"] == "import_side_effect"}, set())
        # 経路の飾りの引数の中も、 今どおり数えない
        res = scan(self, {"__init__.py": "", "_router.py": ROUTER_MODULE,
                          "m.py": "from fastapi import Depends\nfrom ._router import router\n\n\n"
                                  "@router.get(\"/a\", dependencies=[Depends(make_guard())])\ndef a():\n    pass\n"})
        self.assertEqual(self.effects_in(res, "pkg/m.py"), {})

    def test_what_is_not_a_router_of_the_package_is_counted(self):
        res = scan(self, {
            "__init__.py": "",
            "web/__init__.py": "",
            "web/_router.py": ROUTER_MODULE,
            "web/relay.py": "from ._router import router\n",
            "web/app_mod.py": "from fastapi import FastAPI\n\napp = FastAPI()\n",
            "web/mixed.py": "from fastapi import APIRouter\n\nrouter = APIRouter()\nrouter = wrap(router)\n",
            "web/rebound.py": "from fastapi import APIRouter\n\nrouter = APIRouter()\n\n\ndef reset():\n"
                              "    global router\n    router = None\n",
            "web/star.py": "from fastapi import APIRouter\nfrom .helpers import *\n\nrouter = APIRouter()\n",
            "web/made.py": "router = make_router()\n",
            "web/loop_a.py": "from .loop_b import router\n",
            "web/loop_b.py": "from .loop_a import router\n",
            "web/pages.py": "from fastapi import Depends\n"
                            "from outside.web import router as far\n"
                            "from .app_mod import app\n"
                            "from .mixed import router as mixed\n"
                            "from .rebound import router as rebound\n"
                            "from .star import router as starred\n"
                            "from .made import router as made\n"
                            "from .missing import router as missing\n"
                            "from .loop_a import router as looped\n"
                            "from ._router import router\n"
                            "from .relay import router as again\n"
                            "try:\n    from ._router import router as maybe\nexcept ImportError:\n    maybe = None\n"
                            "router.include_router(other)\n"
                            "router.dependencies.append(Depends(check))\n"
                            "app.include_router(router)\n"
                            "\n\ndef reset():\n    global again\n    again = None\n"
                            + route("far") + route("app") + route("app", "middleware") + route("mixed")
                            + route("rebound") + route("starred") + route("made") + route("missing")
                            + route("looped") + route("router", "on_event") + route("again") + route("maybe"),
        })
        self.assertEqual(self.effects_in(res, "pkg/web/pages.py"), {
            "outside.web.router.get": 1, ".app_mod.app.get": 1, ".app_mod.app.middleware": 1,
            ".app_mod.app.include_router": 1, ".mixed.router.get": 1, ".rebound.router.get": 1,
            ".star.router.get": 1, ".made.router.get": 1, ".missing.router.get": 1, ".loop_a.router.get": 1,
            "._router.router.on_event": 1, "._router.router.include_router": 1,
            "._router.router.dependencies.append": 1, ".relay.router.get": 1, "._router.router.get": 1})

    def test_routers_outside_the_scanned_packages_are_not_routers(self):
        # 照らすパッケージの外（同じ clone の中でも）のモジュールの経路の表は辿らない
        root = make_root(self, {
            "__init__.py": "",
            "web/__init__.py": "",
            "web/pages.py": "from ..other._router import router\n" + route("router"),
            "other/__init__.py": "",
            "other/_router.py": ROUTER_MODULE,
        })
        self.assertEqual(self.effects_in(H.count(root, ["pkg/web"]), "pkg/web/pages.py"),
                         {"..other._router.router.get": 1})
        self.assertEqual(self.effects_in(H.count(root, ["pkg"]), "pkg/web/pages.py"), {})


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


class CountOutputTest(unittest.TestCase):
    def setUp(self):
        self.root = make_root(self, {"a.py": CLOSED, "b/c.py": CASE, "b/d.py": GLOBAL, "e.py": EFFECT})
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.out = Path(td.name)

    def count(self) -> "tuple[int, str, str]":
        return run_main(["--root", str(self.root), "--package", "pkg", "--count", "--json", str(self.out / "h.json"),
                         "--tsv", str(self.out / "h.tsv")])

    def test_the_outputs_have_no_values(self):
        rc, out, err = self.count()
        self.assertEqual(rc, 0, err)
        texts = [out, err, (self.out / "h.json").read_text(encoding="utf-8"),
                 (self.out / "h.tsv").read_text(encoding="utf-8")]
        for t in texts:
            for s in SECRETS:
                self.assertNotIn(s, t)
        self.assertNotIn(str(self.root), "".join(texts))

    def test_the_json_and_tsv_are_sorted_lists(self):
        rc, out, err = self.count()
        self.assertEqual(rc, 0, err)
        data = json.loads((self.out / "h.json").read_text(encoding="utf-8"))
        self.assertEqual((data["schema"], data["method"], data["files"], data["packages"]), (1, 4, 4, ["pkg"]))
        self.assertEqual(data["tool"], "scripts/ci/hardcode_check.py")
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

    def test_it_does_not_write_the_lists_under_the_root(self):
        for flag in ("--json", "--tsv"):
            rc, out, err = run_main(["--root", str(self.root), "--package", "pkg", "--count", flag,
                                     str(self.root / "h.out")])
            self.assertEqual((rc, out), (2, ""))
            self.assertIn("--root の下に書きません", err)
            self.assertFalse((self.root / "h.out").exists())


class ReadOnlyTest(unittest.TestCase):
    def test_the_scanned_code_is_not_imported_or_run(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        marker = Path(td.name) / "ran"
        src = f"open({str(marker)!r}, 'w').close()\nraise SystemExit(3)\n"
        root = drafted(self, {"__init__.py": src, "m.py": "import pkg\n" + src})
        rc, out, err = check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertFalse(marker.exists())
        self.assertNotIn("pkg", sys.modules)

    def test_the_tool_has_no_way_to_import_or_run_code(self):
        tree = ast.parse(TOOL.read_text(encoding="utf-8"))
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
            rc, out, err = run_main(["--root", str(root), "--package", pkg, "--count"])
            self.assertEqual((rc, out), (2, ""), pkg)
            self.assertIn("数えられません", err)
        rc, out, err = run_main(["--root", str(root / "none"), "--package", "pkg", "--count"])
        self.assertEqual(rc, 2)
        rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--count", "--function-lines", "0"])
        self.assertEqual(rc, 2)

    def test_a_package_without_python_stops(self):
        root = make_root(self, {"n.txt": ""})
        rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--count"])
        self.assertEqual((rc, out), (2, ""))

    def test_a_broken_file_stops_with_its_path_and_line_only(self):
        root = drafted(self, {"ok.py": "x = 1\n"})
        (root / "pkg" / "sub").mkdir()
        put(root, {"sub/bad.py": "x = 1\ny = ('壊れた行の中身'\n"})
        rc, out, err = check(root)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("照らせません", err)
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

    def test_options_that_do_not_fit_the_mode_stop(self):
        root = drafted(self, {"m.py": BASE})
        for args in (["--package", "pkg"], ["--function-lines", "50"], ["--json", "x.json"],
                     ["--package", "pkg", "--draft", str(root / "d.json"), "--tsv", "x.tsv"], ["--draft", "d.json"],
                     ["--count"]):
            rc, out, err = check(root, *args)
            self.assertEqual((rc, out), (2, ""), args)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            H.main(["--root", str(root), "--shrink", "--count", "--package", "pkg"])
        self.assertEqual(cm.exception.code, 2)


class BaselineTest(unittest.TestCase):
    """基準の表と照らす（決定 6-2: 表に無い当たりと伸びで止まり、 表は減る向きにだけ動く）。"""

    def test_a_table_that_matches_passes(self):
        root = drafted(self, {"m.py": base()})
        rc, out, err = check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("OK: 基準の表のとおり", out)
        self.assertIn(f"表の行 5（{H.BASELINE}）", out)

    def test_a_new_hit_stops_with_the_rule_to_write_a_reason(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"m.py": base(**{"CACHE = {}": 'CACHE = {}\nKINDS = ("p", "q")',
                                   "return x in MODES": "return x in MODES or x in KINDS"})})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NG: 基準の表と合いません（1 件）", out)
        self.assertIn("表に無い当たり（足すなら理由を書く）: pkg/m.py\tKINDS\tclosed_table\t数 1", out)
        self.assertIn("理由を表の行の reason と Pull Request の本文に書いたときだけ", out)
        self.assertIn("行の印 `# 守り: <理由>` で外す", out)

    def test_a_new_file_stops(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"n.py": "STORE = []\n"})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("表に無い当たり（足すなら理由を書く）: pkg/n.py\tSTORE\tglobal_state", out)

    def test_a_gone_hit_stops_until_it_is_taken_out_of_the_table(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"m.py": base(**{"CACHE = {}\n": ""})})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("表の当たりが消えた（表から消す）: pkg/m.py\tCACHE\tglobal_state\t数 0（表 1）", out)
        rc, out, err = check(root, "--shrink")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("CACHE", [e["name"] for e in table_of(root)["entries"]])

    def test_more_hits_of_a_name_stop(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"m.py": base(**{"logging.basicConfig()": "logging.basicConfig()\nos.getenv('B')"})})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("表の数・長さを超えた（足すなら理由を書く）: pkg/m.py\tos.getenv\timport_side_effect\t数 2（表 1）", out)

    def test_fewer_hits_of_a_name_stop_until_the_table_is_lowered(self):
        root = drafted(self, {"m.py": base(**{"logging.basicConfig()": "logging.basicConfig()\nos.getenv('B')"})})
        put(root, {"m.py": base()})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("当たりが減った（表の数を下げる）: pkg/m.py\tos.getenv\timport_side_effect\t数 1（表 2）", out)

    def test_a_longer_function_stops_and_a_shorter_one_is_only_told(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"m.py": base() + "    x = 2\n"})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("表の数・長さを超えた（足すなら理由を書く）: pkg/m.py\tlong\tfunction_length\t長さ 122（表 121）", out)
        put(root, {"m.py": BASE + "\n\ndef long():\n" + "    x = 1\n" * 110})
        rc, out, err = check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("長さが表より縮んだ（止めない。--shrink で表を下げられる）: pkg/m.py\tlong\tfunction_length\t長さ 111（表 121）",
                      out)

    def test_a_longer_module_stops(self):
        root = drafted(self, {"m.py": "x = 1\n" * 1001})
        put(root, {"m.py": "x = 1\n" * 1002})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("pkg/m.py\t<module>\tmodule_length\t長さ 1002（表 1001）", out)

    def test_shrink_lowers_and_takes_out_but_never_adds_or_raises(self):
        root = make_root(self, {"m.py": base(**{"CACHE = {}\n": "", "logging.basicConfig()": "os.getenv('B')"}),
                                "n.py": "STORE = []\n"})
        write_table(root, [
            {"file": "pkg/m.py", "name": "CACHE", "rule": "global_state", "count": 1},
            {"file": "pkg/m.py", "name": "MODES", "rule": "closed_table", "count": 1, "reason": "理由の見本"},
            {"file": "pkg/m.py", "name": "logging.basicConfig", "rule": "import_side_effect", "count": 3},
            {"file": "pkg/m.py", "name": "long", "rule": "function_length", "length": 150},
            {"file": "pkg/m.py", "name": "os.getenv", "rule": "import_side_effect", "count": 1},
        ], method=1)
        rc, out, err = check(root, "--shrink")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("表を減る向きにだけ直した（行 5 → 3。数え方の版 4）", out)
        data = table_of(root)
        self.assertEqual(data["method"], H.METHOD)
        self.assertEqual(data["entries"], [
            {"file": "pkg/m.py", "name": "MODES", "rule": "closed_table", "count": 1, "reason": "理由の見本"},
            {"file": "pkg/m.py", "name": "long", "rule": "function_length", "length": 121},
            {"file": "pkg/m.py", "name": "os.getenv", "rule": "import_side_effect", "count": 1},
        ])
        self.assertIn("pkg/m.py\tos.getenv\timport_side_effect\t数 2（表 1）", out)
        self.assertIn("表に無い当たり（足すなら理由を書く）: pkg/n.py\tSTORE\tglobal_state", out)

    def test_guarded_tables_are_not_in_the_table_and_do_not_stop(self):
        src = 'METHODS = ("GET", "HEAD")  # 守り: 許す method は変えない\n\n\ndef f(m):\n    return m in METHODS\n'
        root = drafted(self, {"m.py": src})
        self.assertEqual(table_of(root)["entries"], [])
        rc, out, err = check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("closed_table_guarded\t1\t1", out)

    def test_a_different_method_is_told_and_does_not_stop_alone(self):
        root = drafted(self, {"m.py": base()})
        data = table_of(root)
        data["method"] = 1
        (root / H.BASELINE).write_text(json.dumps(data), encoding="utf-8")
        rc, out, err = check(root)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("表は数え方の版 1 で作った（道具は版 4", out)

    def test_the_findings_and_the_table_have_no_values(self):
        root = drafted(self, {"m.py": base()})
        put(root, {"c.py": CASE, "d.py": CLOSED})
        rc, out, err = check(root)
        self.assertEqual(rc, 1, out + err)
        rc2, out2, err2 = run_main(["--root", str(root), "--package", "pkg", "--draft", str(root / "d.json")])
        self.assertEqual(rc2, 0, err2)
        for t in (out, err, out2, err2, (root / "d.json").read_text(encoding="utf-8")):
            for s in SECRETS:
                self.assertNotIn(s, t)
            self.assertNotIn(str(root), t)


class TableShapeTest(unittest.TestCase):
    """表の形が決まりに合わなければ、 照らさずに止まる（終了コード 2）。"""

    def setUp(self):
        self.root = drafted(self, {"m.py": base()})
        self.good = table_of(self.root)

    def stops(self, data, words: str, raw: "str | None" = None) -> None:
        text = raw if raw is not None else json.dumps(data, ensure_ascii=False)
        (self.root / H.BASELINE).write_text(text, encoding="utf-8")
        rc, out, err = check(self.root)
        self.assertEqual((rc, out), (2, ""), words)
        self.assertIn("NG: 照らせません", err)
        self.assertIn(words, err)

    def changed(self, **head) -> dict:
        return {**self.good, **head}

    def entry(self, i: int, **kv) -> dict:
        entries = [dict(e) for e in self.good["entries"]]
        entries[i].update(kv)
        for k in [k for k, v in kv.items() if v is None]:
            del entries[i][k]
        return self.changed(entries=entries)

    def test_the_head(self):
        data = dict(self.good)
        del data["method"]
        self.stops(data, "基準の表の鍵は")
        self.stops(self.changed(other=1), "基準の表の鍵は")
        self.stops(self.changed(schema=2), "schema は 1")
        for v in (0, True, "2"):
            self.stops(self.changed(method=v), "method は 1 以上の整数")
        for v in ([], ["pkg", "pkg"], [""], "pkg"):
            self.stops(self.changed(packages=v), "packages は")
        self.stops(self.changed(entries={}), "entries は並び")

    def test_the_limits_are_not_looser_than_the_decision(self):
        for key, v in (("function_lines", 101), ("function_lines", 0), ("module_lines", 1001),
                       ("module_lines", True)):
            self.stops(self.changed(**{key: v}), f"{key} は 1 以上")
        write_table(self.root, [], function_lines=50, module_lines=500)
        rc, out, err = check(self.root)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("目安は関数 50 行・モジュール 500 行", out)

    def test_the_entries(self):
        i = next(n for n, e in enumerate(self.good["entries"]) if e["rule"] == "global_state")
        j = next(n for n, e in enumerate(self.good["entries"]) if e["rule"] == "function_length")
        self.stops(self.entry(i, rule="closed_table_guarded"), "rule は")
        self.stops(self.entry(i, rule="other"), "rule は")
        self.stops(self.entry(i, count=None, length=1), "鍵は file・name・rule・count")
        self.stops(self.entry(j, length=None, count=1), "鍵は file・name・rule・length")
        self.stops(self.entry(i, kind="literal"), "鍵は file・name・rule・count")
        for v in (0, "1", True, 1.5):
            self.stops(self.entry(i, count=v), "count は 1 以上の整数")
        for v in ("", "  ", 1):
            self.stops(self.entry(i, reason=v), "reason は空でない文字")
        self.stops(self.entry(i, name=""), "file と name は空でない文字")

    def test_the_entries_are_sorted_and_not_repeated(self):
        entries = self.good["entries"]
        self.stops(self.changed(entries=list(reversed(entries))), "順に並べ、重ねない")
        self.stops(self.changed(entries=[entries[0], entries[0]]), "順に並べ、重ねない")

    def test_a_missing_or_unreadable_table(self):
        self.stops(None, "JSON として読めません", raw="\ufeff" + json.dumps(self.good))
        self.stops(None, "JSON として読めません", raw="{")
        (self.root / H.BASELINE).unlink()
        rc, out, err = check(self.root)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn(f"基準の表 {H.BASELINE} がありません", err)
        other = self.root / "elsewhere.json"
        other.write_text(json.dumps(self.good), encoding="utf-8")
        os.symlink(other, self.root / H.BASELINE)
        rc, out, err = check(self.root)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("がありません", err)


class DraftTest(unittest.TestCase):
    def test_the_draft_is_one_sorted_entry_per_line_without_reasons(self):
        root = drafted(self, {"m.py": base(), "n.py": "STORE = []\n"})
        text = (root / H.BASELINE).read_text(encoding="utf-8")
        self.assertFalse(text.startswith("\ufeff"))
        lines = text.splitlines()
        rows = [ln for ln in lines if ln.startswith('  {"file": ')]
        data = json.loads(text)
        self.assertEqual(len(rows), len(data["entries"]))
        self.assertEqual(len(rows), 6)
        keys = [(e["file"], e["name"], e["rule"]) for e in data["entries"]]
        self.assertEqual(keys, sorted(keys))
        self.assertFalse([e for e in data["entries"] if "reason" in e])
        self.assertEqual({k: data[k] for k in ("schema", "method", "packages", "function_lines", "module_lines")},
                         {"schema": 1, "method": 4, "packages": ["pkg"], "function_lines": 100, "module_lines": 1000})

    def test_the_draft_does_not_write_over_a_file(self):
        root = drafted(self, {"m.py": base()})
        before = (root / H.BASELINE).read_text(encoding="utf-8")
        put(root, {"n.py": "STORE = []\n"})
        rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--draft", str(root / H.BASELINE)])
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("既にあります", err)
        self.assertEqual((root / H.BASELINE).read_text(encoding="utf-8"), before)

    def test_a_draft_looser_than_the_decision_is_not_written(self):
        root = make_root(self, {"m.py": base()})
        rc, out, err = run_main(["--root", str(root), "--package", "pkg", "--function-lines", "150", "--draft",
                                 str(root / H.BASELINE)])
        self.assertEqual((rc, out), (2, ""))
        self.assertFalse((root / H.BASELINE).exists())


class CommandLineTest(unittest.TestCase):
    """再利用 workflow の段と同じ流し方（引数なしで、 `CI_ROOT` に照らす Repository を渡す）。"""

    def run_tool(self, root: Path) -> subprocess.CompletedProcess:
        env = dict(os.environ, CI_ROOT=str(root))
        return subprocess.run([sys.executable, "-B", str(TOOL)], env=env, cwd=str(root.parent), capture_output=True,
                              text=True)

    def test_the_ci_root_is_the_root_by_default(self):
        root = drafted(self, {"m.py": base()})
        r = self.run_tool(root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK: 基準の表のとおり", r.stdout)
        put(root, {"n.py": "STORE = []\n"})
        r = self.run_tool(root)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("pkg/n.py\tSTORE\tglobal_state", r.stdout)


class ReusableWorkflowTest(unittest.TestCase):
    """再利用 workflow の入力 `run-hardcode-check`（既定 false。 表を置いた Core だけが true にする）。"""

    def setUp(self):
        self.text = REUSABLE.read_text(encoding="utf-8")

    def step(self) -> str:
        m = re.search(r"^      - name: Core の決め打ち（基準の表と照らす）\n((?:        .*\n)+)", self.text, re.M)
        self.assertIsNotNone(m, "段")
        return m.group(1)

    def test_the_input_is_off_by_default(self):
        m = re.search(rf"^      {INPUT}:\n((?:        .*\n)+)", self.text, re.M)
        self.assertIsNotNone(m, f"入力 {INPUT} の宣言")
        block = m.group(1)
        self.assertIn("        type: boolean\n", block)
        self.assertIn("        required: false\n", block)
        self.assertIn("        default: false\n", block)

    def test_the_step_runs_the_tool_without_arguments_on_the_caller(self):
        step = self.step()
        self.assertIn(f"        if: ${{{{ inputs.{INPUT} }}}}\n", step)
        self.assertIn("          CI_ROOT: ${{ github.workspace }}/target\n", step)
        self.assertIn("        run: python validators/scripts/ci/hardcode_check.py\n", step)
        self.assertEqual(self.text.count("hardcode_check.py"), 1)
        self.assertEqual(self.text.count(f"inputs.{INPUT}"), 1)

    def test_it_runs_before_the_callers_hook(self):
        self.assertLess(self.text.index("validators/scripts/ci/hardcode_check.py"),
                        self.text.index("validators/scripts/ci/test_guard_main.sh"))


if __name__ == "__main__":
    unittest.main()
