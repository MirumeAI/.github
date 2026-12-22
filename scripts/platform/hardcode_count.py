#!/usr/bin/env python3
"""Core の決め打ちを、 AST で読むだけで数える（#583。 MirumeAI/development-docs#1242 の E2。 決定 6-1〜6-4）。

**なぜ要るか。** 今ある検査は顧客の名前と値・層の参照・変異の表で、 決め打ち（閉じた値の表・案件の値の形の定数・
大域の状態・読み込みの時の副作用・関数とモジュールの長さ）を見る物が無い。 決め打ちの検査は、 この正本の道具 1 つと
各 Core の設定と基準の表で、 表に無い当たりと伸びだけを止める形に決まった（2026-12-22 の利用者の決定 6-1〜6-4）。
その前に、 基準の表の大きさと、 印で外す守りの表の数を数えて確かめる。 **この道具は数えるだけで、 止めない。**
Required Verification・再利用 workflow・変異の表には入れない（入れるのは X1。 そのとき `scripts/ci/` へ移す）。

    python3 scripts/platform/hardcode_count.py --root <Core の clone> --package <パッケージの道> [--package ...]
        [--json <道>] [--tsv <道>] [--function-lines 100] [--module-lines 1000]

        `--root` の下の `--package`（`--root` からの相対の道。 dir か .py）の下の .py を全部読み、 規則ごとの数を標準出力に
        出す。 `--json`・`--tsv` を渡すと、 ファイル・名前・規則で並べた当たりの一覧も書く（後で基準の表にできる形。
        `--root` の下には書かない）。

**照らす Repository のコードを import しない。** `ast` と `tokenize` で読むだけで、 読み込みも実行もしない。

**当たりの値を出さない。** 出すのは、 ファイル（`--root` からの道）・名前（変数・関数・呼び出す物の名前）・規則・
種類・行の番号・数・長さだけ。 文字の中身・数の値・`# 守り:` の理由は、 標準出力にも JSON にも TSV にも出さない
（案件の値が出力に混ざらないため）。 読めないファイルの知らせも、 道と行の番号だけにする。

規則（`RULES`。 「モジュールの段」は、 読み込みの時に流れる文: モジュールの頭の文と、 その中の `if`・`try`・`with`・
`for`・`while`・`match` の中の文。 関数とクラスの中身、 `if __name__ == "__main__":` と `if TYPE_CHECKING:` の中は入れない）

1. `closed_table`: モジュールの段で名前に置いた文字 2 つ以上の並び（tuple・list）・集合・辞書の鍵（`frozenset(...)`・
   `tuple(...)` などで包んだ物と `dict(a=..., b=...)` も）で、 同じモジュールの関数（メソッド・lambda も）の中で
   `in`・`not in` の右か、 `==`・`!=` のどちらかの側に名前（`X`・`X[...]`・`X.keys()`・`set(X)` など）で出る物。
   文の 1 行目の行末か、 すぐ上の行だけの注釈に `# 守り: <理由>`（理由は空でない）がある物は数えず、
   `closed_table_guarded` に別に数える（決定 6-4）
2. `case_value`: モジュールの段の代入の値の中の、 絶対の道（`ABS_PREFIXES` で始まる文字・Windows の道）・IPv4 の形
   （`0.0.0.0` と `127.` を除く）・時刻帯の形（`HH:MM` が 2 つ以上か、 `datetime.time(...)` が 2 つ以上）・整数 4 つ以上の
   組（tuple・list）。 種類に `path`・`ipv4`・`time_window`・`int_tuple` を出す
3. `global_state`: モジュールの段で名前に置いた可変の物（dict・list・set の字と内包、 `MUTABLE_CALLS` の呼び出し）と、
   呼び出しの結果を小文字の入る名前に置く物（`IMMUTABLE_RESULTS` の呼び出しを除く）。 関数の中の `global` 文の名前も
4. `import_side_effect`: モジュールの段の呼び出しと飾り（`ALLOWED_CALLS` を除く）。 数えない物: 同じモジュールの段の
   NamedTuple・dataclass を作る呼び出し・モジュールの段で入れ物の字を置いた名前の `READ_METHODS`・pathlib の結果の上の
   `PATH_METHODS`・内包の中で縛った名前の上の呼び出し・数える呼び出しの結果の上の呼び出し（`os.getenv(...).split()` は
   `os.getenv` の 1 つ）。 飾りは飾りの呼び出し 1 つと数え、 引数の中は数えない。 関数の引数の既定値と、 クラスの中身の
   文は数えない。 `sys.path` の書き換え（`site.addsitedir` も）と `os.environ` への書き込み（`os.putenv`・
   `os.unsetenv` も）は、 どこにあっても数え、 名前を `<所>:sys.path`・`<所>:os.environ` にする（`<所>` は関数の
   名前か `<module>`）
5. `function_length`・`module_length`: `def` の行から終わりまでが `--function-lines`（既定 100。 決定 6-3）を超える
   関数と、 行の数が `--module-lines`（既定 1,000）を超えるモジュール。 数の代わりに長さを出す

名前は、 import の別名を元の名前に直して出す（`from pathlib import Path` の `Path(...)` は `pathlib.Path`、
呼び出しの結果の上の呼び出しは `pathlib.Path().resolve`）。 同じファイル・名前・規則の当たりは 1 行にまとめ、 数と
行の番号を並べる（長さの規則は一番長い物の長さ）。 数え方を変えたら `METHOD` を上げる。

終了コード: 0 は数えた、 2 は数えられない（引数の誤り・道が無い・読めないファイル・出力の道が `--root` の下）。

このリポジトリは **Public**。 ここに顧客名・案件の値・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import tokenize
import warnings
from pathlib import Path

#: 出す JSON の形の版（形を変えたら上げる）
SCHEMA = 1
#: 数え方の版（規則・許す物の表・当て方を変えたら上げる）
METHOD = 1
#: 長さの目安（MirumeAI/development-docs#1242 の決定 6-3 の a）
FUNCTION_LINES = 100
MODULE_LINES = 1000

RULES = {
    "closed_table": "モジュールの段の文字 2 つ以上の並び・集合・辞書の鍵で、関数の中で in・not in・==・!= で照らされる物",
    "closed_table_guarded": "closed_table のうち、行の印 `# 守り: <理由>` で外した物（数えずに別に数える）",
    "case_value": "モジュールの段の定数の、絶対の道・IPv4 の形・時刻帯の形・整数 4 つ以上の組",
    "global_state": "モジュールの段の可変の物と、呼び出しの結果を小文字の名前に置く物と、関数の中の global 文",
    "import_side_effect": "モジュールの段の呼び出しと飾り（許す物を除く）と、sys.path の書き換えと os.environ への書き込み",
    "function_length": "関数の行の数が目安を超える物",
    "module_length": "モジュールの行の数が目安を超える物",
}

#: 読み込みの時に流れても副作用の無い呼び出しと飾り（`import_side_effect` で数えない）。 名前は別名を直した形
ALLOWED_CALLS = frozenset({
    # 値を作るだけの組み込みと、 クラスの中の飾り
    "frozenset", "tuple", "set", "list", "dict", "str", "int", "float", "bool", "bytes", "range", "sorted", "len",
    "object", "min", "max", "sum", "zip", "enumerate", "reversed", "any", "all",
    "getattr", "hasattr", "isinstance", "issubclass", "callable", "property", "staticmethod", "classmethod",
    # 型と記録と正規表現
    "re.compile", "logging.getLogger",
    "typing.TypeVar", "typing.NewType", "typing.ParamSpec", "typing.NamedTuple", "typing.TypedDict", "typing.cast",
    "typing.overload", "typing.final", "typing.runtime_checkable",
    "typing_extensions.TypeVar", "typing_extensions.ParamSpec", "typing_extensions.TypedDict",
    "typing_extensions.overload", "typing_extensions.final", "typing_extensions.runtime_checkable",
    "collections.namedtuple", "collections.defaultdict", "collections.OrderedDict", "collections.deque",
    "collections.Counter", "types.MappingProxyType",
    # 飾り
    "dataclasses.dataclass", "dataclasses.field", "functools.lru_cache", "functools.cache", "functools.cached_property",
    "functools.partial", "functools.total_ordering", "functools.singledispatch", "functools.wraps",
    "contextlib.contextmanager", "contextlib.asynccontextmanager", "abc.abstractmethod", "enum.unique", "enum.auto",
    # 道の組み立て（読み込んだファイルの置き場から作る形。 pathlib の結果の上の `PATH_METHODS` も数えない）
    "pathlib.Path", "pathlib.PurePath", "pathlib.PurePosixPath",
    "os.path.join", "os.path.dirname", "os.path.abspath", "os.path.realpath", "os.path.basename", "os.path.normpath",
    "os.path.splitext",
    # 時の値と、 錠と文脈の変数を作るだけの物（置く名前によっては `global_state` で数える）
    "datetime.timedelta", "datetime.timezone", "datetime.time", "zoneinfo.ZoneInfo",
    "threading.Lock", "threading.RLock", "threading.Event", "asyncio.Lock", "asyncio.Event", "contextvars.ContextVar",
})
#: 結果が変わらない物か、 モジュールの段に置く決まりの形の物（小文字の名前に置いても `global_state` で数えない）
IMMUTABLE_RESULTS = frozenset({
    "frozenset", "tuple", "str", "int", "float", "bool", "bytes", "range", "len", "object", "min", "max", "sum",
    "re.compile", "logging.getLogger", "typing.TypeVar", "typing.NewType", "typing.ParamSpec", "typing.NamedTuple",
    "typing.TypedDict", "typing.cast", "collections.namedtuple", "types.MappingProxyType", "functools.partial",
    "pathlib.Path", "pathlib.PurePath", "pathlib.PurePosixPath",
    "os.path.join", "os.path.dirname", "os.path.abspath", "os.path.realpath", "os.path.basename", "os.path.normpath",
    "datetime.timedelta", "datetime.timezone", "datetime.time", "zoneinfo.ZoneInfo", "contextvars.ContextVar",
    "hasattr", "isinstance", "issubclass", "callable",
})
#: pathlib の呼び出しの結果の上で、 道を組むだけのメソッド（`Path(__file__).resolve().with_name(...)` など）
PATH_METHODS = frozenset({"resolve", "absolute", "with_name", "with_suffix", "with_stem", "joinpath", "relative_to",
                          "as_posix"})
#: 同じモジュールの段で入れ物の字を置いた名前の上で、 読むだけのメソッド（`TABLE.get(...)` など）
READ_METHODS = frozenset({"get", "keys", "values", "items", "copy"})
#: 可変の入れ物を作る呼び出し（名前の大小によらず、 字と同じに `global_state` で数える）
MUTABLE_CALLS = frozenset({"dict", "list", "set", "bytearray", "collections.defaultdict", "collections.OrderedDict",
                           "collections.deque", "collections.Counter", "collections.ChainMap"})
#: 並びを包む呼び出し（`frozenset({...})` なども閉じた値の表と読む）と、 照らす側で名前を包む呼び出し
WRAPPERS = frozenset({"frozenset", "set", "tuple", "list", "sorted"})
#: 案件の値の形の絶対の道の頭
ABS_PREFIXES = ("/home/", "/mnt/", "/media/", "/opt/", "/srv/", "/data/", "/root/", "/Users/", "/dev/")
WIN_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\[^\\])")
IPV4 = re.compile(r"(?<![0-9.])([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})(?![0-9.])")
HHMM = re.compile(r"(?<![0-9:])(?:[01]?[0-9]|2[0-3]):[0-5][0-9](?![0-9])")
#: 守りの表の印（行の注釈。 理由は空でない）
GUARD = re.compile(r"^#\s*守り\s*[:：]\s*(\S.*)?$")
SYS_PATH_METHODS = frozenset({"insert", "append", "extend", "remove", "pop", "clear", "reverse", "sort",
                              "__setitem__", "__delitem__", "__iadd__"})
ENVIRON_METHODS = frozenset({"update", "setdefault", "pop", "popitem", "clear", "__setitem__", "__delitem__"})
TRY_STMTS = tuple(t for t in (getattr(ast, "Try", None), getattr(ast, "TryStar", None)) if t)


class CannotCount(Exception):
    """数えられない（終了コード 2）。 知らせには道と行の番号だけを入れる。"""


# ---------------------------------------------------------------- 名前
def import_aliases(tree: ast.AST) -> dict:
    """import の別名 → 元の名前（`import numpy as np` の `np` → `numpy`、 `from os import environ` の `environ` →
    `os.environ`）。 ファイルの中の import を全部読む（関数の中の物も）。"""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update({a.asname: a.name for a in node.names if a.asname})
        elif isinstance(node, ast.ImportFrom):
            mod = "." * node.level + (node.module or "")
            for a in node.names:
                if a.name != "*":
                    out[a.asname or a.name] = f"{mod}{a.name}" if mod.endswith(".") or not mod else f"{mod}.{a.name}"
    return out


def dotted(node: ast.AST, al: dict) -> str:
    """呼び出す物・書き込む先の名前（値は入れない。 呼び出しの結果は `()`、 添字は `[]`、 ほかの式は `?`）。"""
    if isinstance(node, ast.Name):
        return al.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value, al)}.{node.attr}"
    if isinstance(node, ast.Call):
        return f"{dotted(node.func, al)}()"
    if isinstance(node, ast.Subscript):
        return f"{dotted(node.value, al)}[]"
    return "?"


def _dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _lower(name: str) -> bool:
    return name != name.upper()


# ---------------------------------------------------------------- モジュールの段
def _main_guard(test: ast.AST) -> bool:
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
        sides = [test.left, test.comparators[0]]
        return (any(isinstance(s, ast.Name) and s.id == "__name__" for s in sides)
                and any(isinstance(s, ast.Constant) and s.value == "__main__" for s in sides))
    return False


def _type_checking(test: ast.AST) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")


def module_level(body: list, stmts: list, exprs: list) -> None:
    """読み込みの時に流れる文（`stmts`）と、 複合文の頭で読み込みの時に評価する式（`exprs`）を集める。"""
    for st in body:
        if isinstance(st, ast.If):
            if not (_main_guard(st.test) or _type_checking(st.test)):
                exprs.append(st.test)
                module_level(st.body, stmts, exprs)
            module_level(st.orelse, stmts, exprs)
        elif isinstance(st, TRY_STMTS):
            for part in (st.body, *[h.body for h in st.handlers], st.orelse, st.finalbody):
                module_level(part, stmts, exprs)
        elif isinstance(st, (ast.With, ast.AsyncWith)):
            exprs += [i.context_expr for i in st.items]
            module_level(st.body, stmts, exprs)
        elif isinstance(st, (ast.For, ast.AsyncFor, ast.While)):
            exprs.append(st.iter if isinstance(st, (ast.For, ast.AsyncFor)) else st.test)
            module_level(st.body, stmts, exprs)
            module_level(st.orelse, stmts, exprs)
        elif isinstance(st, ast.Match):
            exprs.append(st.subject)
            for c in st.cases:
                exprs += [c.guard] if c.guard else []
                module_level(c.body, stmts, exprs)
        else:
            stmts.append(st)


def _walk(node: ast.AST):
    """`ast.walk` と同じだが、 読み込みの時に流れない lambda の中には入らない。"""
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, ast.Lambda):
            todo.extend(ast.iter_child_nodes(n))


def _assigned(st: ast.stmt) -> "list[tuple[ast.AST, ast.AST]]":
    """モジュールの段の代入の (先, 値)。 先が tuple で値も同じ長さの tuple なら組にする。"""
    if isinstance(st, ast.Assign):
        pairs = []
        for t in st.targets:
            if isinstance(t, (ast.Tuple, ast.List)) and isinstance(st.value, (ast.Tuple, ast.List)) \
                    and len(t.elts) == len(st.value.elts):
                pairs += list(zip(t.elts, st.value.elts))
            else:
                pairs.append((t, st.value))
        return pairs
    if isinstance(st, ast.AnnAssign) and st.value is not None:
        return [(st.target, st.value)]
    return []


def _is_str(n: ast.AST) -> bool:
    return isinstance(n, ast.Constant) and isinstance(n.value, str)


def _is_int(n: ast.AST) -> bool:
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        n = n.operand
    return isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool)


def table_kind(v: ast.AST, al: dict) -> "str | None":
    """閉じた値の表の形なら種類（`seq`・`set`・`dict`）。"""
    if isinstance(v, ast.Call) and not v.keywords and len(v.args) == 1 and dotted(v.func, al) in WRAPPERS:
        wrap, v = dotted(v.func, al), v.args[0]
    else:
        wrap = ""
    if isinstance(v, (ast.Tuple, ast.List, ast.Set)) and len(v.elts) >= 2 and all(_is_str(e) for e in v.elts):
        return "set" if isinstance(v, ast.Set) or wrap in ("set", "frozenset") else "seq"
    if isinstance(v, ast.Dict) and len(v.keys) >= 2 and all(k is not None and _is_str(k) for k in v.keys):
        return "dict"
    if isinstance(v, ast.Call) and dotted(v.func, al) == "dict" and not v.args and len(v.keywords) >= 2 \
            and all(k.arg for k in v.keywords):
        return "dict"
    return None


def value_kinds(v: ast.AST, al: dict) -> "list[str]":
    """値の中の、 案件の値の形の種類（値そのものは返さない）。"""
    kinds, hhmm, times = set(), 0, 0
    for n in _walk(v):
        if _is_str(n):
            s = n.value
            if s.startswith(ABS_PREFIXES) or WIN_PATH.match(s):
                kinds.add("path")
            for m in IPV4.finditer(s):
                octets = [int(x) for x in m.groups()]
                if max(octets) <= 255 and octets != [0, 0, 0, 0] and octets[0] != 127:
                    kinds.add("ipv4")
            hhmm += len(HHMM.findall(s))
        elif isinstance(n, ast.Call) and dotted(n.func, al) == "datetime.time":
            times += 1
        elif isinstance(n, (ast.Tuple, ast.List)) and len(n.elts) >= 4 and all(_is_int(e) for e in n.elts):
            kinds.add("int_tuple")
    if hhmm >= 2 or times >= 2:
        kinds.add("time_window")
    return sorted(kinds)


class Module:
    """1 つのモジュールの、 名前を読む材料: import の別名・モジュールの段で入れ物の字を置いた名前（import で縛った名前は
    除く）・
    同じモジュールの段の NamedTuple と dataclass（作る呼び出しは表を作るだけと読む）。"""

    def __init__(self, tree: ast.Module, stmts: list) -> None:
        self.al = import_aliases(tree)
        imported = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree)
                    if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        self.names = {t.id for st in stmts for t, v in _assigned(st)
                      if isinstance(t, ast.Name) and _container(v, self.al)} - imported
        self.tuples, self.data = set(), set()
        for st in stmts:
            if isinstance(st, ast.ClassDef):
                bases = {dotted(b, self.al) for b in st.bases}
                decos = {dotted(d.func if isinstance(d, ast.Call) else d, self.al) for d in st.decorator_list}
                if bases & {"typing.NamedTuple", "typing_extensions.NamedTuple"}:
                    self.tuples.add(st.name)
                if st.name in self.tuples or "dataclasses.dataclass" in decos:
                    self.data.add(st.name)

    def _path_chain(self, f: ast.AST) -> bool:
        """pathlib の呼び出しの結果の上の、 道を組むだけのメソッド。"""
        inner = _inner_call(f)
        return (isinstance(f, ast.Attribute) and f.attr in PATH_METHODS and inner is not None
                and dotted(inner.func, self.al).startswith("pathlib.") and self.allowed(inner))

    def allowed(self, call: ast.Call) -> bool:
        """読み込みの時に流れても副作用の無い呼び出し。"""
        f = call.func
        if dotted(f, self.al) in ALLOWED_CALLS or (isinstance(f, ast.Name) and f.id in self.data):
            return True
        if isinstance(f, ast.Attribute) and f.attr in READ_METHODS and isinstance(f.value, ast.Name) \
                and f.value.id in self.names:
            return True
        return self._path_chain(f)

    def immutable(self, call: ast.Call) -> bool:
        f = call.func
        return (dotted(f, self.al) in IMMUTABLE_RESULTS or (isinstance(f, ast.Name) and f.id in self.tuples)
                or self._path_chain(f))

    def effects(self, root: ast.AST) -> "list[ast.Call]":
        """式の中の、 読み込みの時の副作用として数える呼び出し。 内包の中で縛った名前の上の呼び出しと、 数える呼び出しの
        結果の上の呼び出し（同じ所の続き）は数えない。 `sys.path` と `os.environ` への書き込みは、 どこでも照らす側で
        数えるので、 ここでは数えない。"""
        bound = {t.id for c in _walk(root) if isinstance(c, ast.comprehension)
                 for t in ast.walk(c.target) if isinstance(t, ast.Name)}
        out = []
        for n in _walk(root):
            if not isinstance(n, ast.Call) or write_of_call(n, self.al) or self.allowed(n):
                continue
            inner = _inner_call(n.func)
            if _base(n.func) in bound or (inner is not None and not self.allowed(inner)):
                continue
            out.append(n)
        return out


def _container(v: ast.AST, al: dict) -> bool:
    """入れ物の字（dict・list・tuple・set と内包。 `frozenset(...)` などで包んだ物も）。"""
    if isinstance(v, ast.Call) and dotted(v.func, al) in WRAPPERS | MUTABLE_CALLS | {"types.MappingProxyType"}:
        return True
    return isinstance(v, (ast.Dict, ast.List, ast.Tuple, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp))


def _inner_call(f: ast.AST) -> "ast.Call | None":
    """メソッドを呼ぶ相手が呼び出しの結果なら、 その呼び出し（`a().b.c` の `c` なら `a()`）。"""
    v = f.value if isinstance(f, ast.Attribute) else None
    while isinstance(v, (ast.Attribute, ast.Subscript)):
        v = v.value
    return v if isinstance(v, ast.Call) else None


def _base(f: ast.AST) -> "str | None":
    while isinstance(f, (ast.Attribute, ast.Subscript, ast.Call)):
        f = f.func if isinstance(f, ast.Call) else f.value
    return f.id if isinstance(f, ast.Name) else None


def mutable_kind(v: ast.AST, name: str, mod: Module) -> "str | None":
    """モジュールの段の名前に置く値が大域の状態なら種類（`literal`・`call`）。"""
    if isinstance(v, (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp)):
        return "literal"
    if isinstance(v, ast.Call):
        if dotted(v.func, mod.al) in MUTABLE_CALLS:
            return "literal"
        if _lower(name) and not mod.immutable(v):
            return "call"
    return None


# ---------------------------------------------------------------- どこでも照らす物
def write_of_call(call: ast.Call, al: dict) -> "str | None":
    """`sys.path` の書き換えか `os.environ` への書き込みの呼び出しなら、 その先。"""
    callee = dotted(call.func, al)
    if callee == "site.addsitedir":
        return "sys.path"
    if callee in ("os.putenv", "os.unsetenv"):
        return "os.environ"
    if isinstance(call.func, ast.Attribute):
        base = dotted(call.func.value, al)
        if base == "sys.path" and call.func.attr in SYS_PATH_METHODS:
            return "sys.path"
        if base == "os.environ" and call.func.attr in ENVIRON_METHODS:
            return "os.environ"
    return None


def write_of_target(t: ast.AST, al: dict) -> "list[str]":
    if isinstance(t, (ast.Tuple, ast.List)):
        return [w for e in t.elts for w in write_of_target(e, al)]
    if isinstance(t, ast.Starred):
        return write_of_target(t.value, al)
    if isinstance(t, (ast.Subscript, ast.Attribute)):
        name = dotted(t.value if isinstance(t, ast.Subscript) else t, al)
        return [name] if name in ("sys.path", "os.environ") else []
    return []


def _refs(n: ast.AST) -> "set[str]":
    """照らす式の中で、 表を名前で指す所（`X`・`X[...]`・`X.keys()`・`X.values()`・`set(X)` など）。"""
    if isinstance(n, ast.Name):
        return {n.id}
    if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name):
        return {n.value.id}
    if isinstance(n, ast.Call) and not n.keywords:
        f = n.func
        if isinstance(f, ast.Attribute) and f.attr in ("keys", "values") and isinstance(f.value, ast.Name) \
                and not n.args:
            return {f.value.id}
        if isinstance(f, ast.Name) and f.id in WRAPPERS and len(n.args) == 1 and isinstance(n.args[0], ast.Name):
            return {n.args[0].id}
    return set()


class Scan(ast.NodeVisitor):
    """ファイル全体を辿り、 関数の長さ・`global` 文・関数の中で照らされる名前・`sys.path` と `os.environ` への書き込みを
    集める。"""

    def __init__(self, rel: str, al: dict, function_lines: int) -> None:
        self.rel, self.al, self.function_lines = rel, al, function_lines
        self.stack: "list[str]" = []
        self.depth = 0
        self.hits: "list[dict]" = []
        self.compared: "set[str]" = set()

    def scope(self) -> str:
        return ".".join(self.stack) or "<module>"

    def hit(self, name: str, rule: str, kind: str, line: int, length: "int | None" = None) -> None:
        self.hits.append({"file": self.rel, "name": name, "rule": rule, "kind": kind, "line": line, "length": length})

    def visit_FunctionDef(self, node) -> None:
        self.stack.append(node.name)
        n = node.end_lineno - node.lineno + 1
        if n > self.function_lines:
            self.hit(self.scope(), "function_length", "", node.lineno, n)
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node) -> None:
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Lambda(self, node) -> None:
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    def visit_Global(self, node) -> None:
        if self.depth:
            for n in node.names:
                self.hit(f"{self.scope()}:{n}", "global_state", "global", node.lineno)

    def visit_Compare(self, node) -> None:
        if self.depth:
            sides = [node.left, *node.comparators]
            for i, op in enumerate(node.ops):
                if isinstance(op, (ast.In, ast.NotIn)):
                    self.compared |= _refs(sides[i + 1])
                elif isinstance(op, (ast.Eq, ast.NotEq)):
                    self.compared |= _refs(sides[i]) | _refs(sides[i + 1])
        self.generic_visit(node)

    def visit_Call(self, node) -> None:
        w = write_of_call(node, self.al)
        if w:
            self.hit(f"{self.scope()}:{w}", "import_side_effect", w, node.lineno)
        self.generic_visit(node)

    def _targets(self, node, targets) -> None:
        for t in targets:
            for w in write_of_target(t, self.al):
                self.hit(f"{self.scope()}:{w}", "import_side_effect", w, node.lineno)
        self.generic_visit(node)

    def visit_Assign(self, node) -> None:
        self._targets(node, node.targets)

    def visit_AugAssign(self, node) -> None:
        self._targets(node, [node.target])

    def visit_AnnAssign(self, node) -> None:
        self._targets(node, [node.target] if node.value is not None else [])

    def visit_Delete(self, node) -> None:
        self._targets(node, node.targets)


# ---------------------------------------------------------------- 1 つのファイル
def guard_lines(source: str) -> "tuple[set[int], set[int]]":
    """理由つきの守りの印がある行と、 そのうち注釈だけの行（文字の中の `#` は印にしない）。"""
    marked, alone = set(), set()
    lines = iter(source.splitlines(keepends=True))
    for tok in tokenize.generate_tokens(lambda: next(lines, "")):
        if tok.type == tokenize.COMMENT:
            m = GUARD.match(tok.string)
            if m and m.group(1):
                marked.add(tok.start[0])
                if not tok.line[:tok.start[1]].strip():
                    alone.add(tok.start[0])
    return marked, alone


def _line_count(source: str) -> int:
    return source.count("\n") + (1 if source and not source.endswith("\n") else 0)


def scan_file(path: Path, rel: str, function_lines: int, module_lines: int) -> "tuple[list[dict], int]":
    """1 つのファイルの当たり（値を入れない）と行の数。"""
    try:
        with tokenize.open(path) as f:
            source = f.read()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source, filename=rel)
        marked, alone = guard_lines(source)
    except SyntaxError as e:
        raise CannotCount(f"{rel} の {e.lineno or '?'} 行を Python として読めません") from None
    except (OSError, UnicodeDecodeError, tokenize.TokenError):
        raise CannotCount(f"{rel} を読めません") from None
    stmts, exprs = [], []
    module_level(tree.body, stmts, exprs)
    mod = Module(tree, stmts)
    al = mod.al
    scan = Scan(rel, al, function_lines)
    scan.visit(tree)
    hits = scan.hits
    n_lines = _line_count(source)
    if n_lines > module_lines:
        hits.append({"file": rel, "name": "<module>", "rule": "module_length", "kind": "", "line": 1,
                     "length": n_lines})

    def add(name: str, rule: str, kind: str, line: int) -> None:
        hits.append({"file": rel, "name": name, "rule": rule, "kind": kind, "line": line, "length": None})

    roots = list(exprs)
    for st in stmts:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # 飾りは、 飾りの呼び出し 1 つと数える（引数の中の呼び出しは同じ所の設定と読み、 数えない）
            for d in st.decorator_list:
                if not (mod.allowed(d) if isinstance(d, ast.Call) else dotted(d, al) in ALLOWED_CALLS):
                    add(dotted(d.func if isinstance(d, ast.Call) else d, al), "import_side_effect", "decorator",
                        d.lineno)
            if isinstance(st, ast.ClassDef):
                roots += st.bases + [k.value for k in st.keywords]
            continue
        roots.append(st)
        for target, value in _assigned(st):
            name = dotted(target, al) if not isinstance(target, ast.Name) else target.id
            if _dunder(name):
                continue
            kinds = value_kinds(value, al)
            if kinds:
                add(name, "case_value", "+".join(kinds), st.lineno)
            if not isinstance(target, ast.Name):
                continue
            mk = mutable_kind(value, name, mod)
            if mk:
                add(name, "global_state", mk, st.lineno)
            tk = table_kind(value, al)
            if tk and name in scan.compared:
                guarded = st.lineno in marked or (st.lineno - 1) in alone
                add(name, "closed_table_guarded" if guarded else "closed_table", tk, st.lineno)
    for root in roots:
        for n in mod.effects(root):
            add(dotted(n.func, al), "import_side_effect", "call", n.lineno)
    return hits, n_lines


# ---------------------------------------------------------------- 全体
def python_files(root: Path, packages: "list[str]") -> "tuple[list[tuple[Path, str]], int]":
    """`--root` の下の `--package` の .py（`--root` からの道の順）と、 飛ばした symlink の数。"""
    try:
        base = root.resolve(strict=True)
    except OSError:
        raise CannotCount("--root がありません") from None
    if not base.is_dir():
        raise CannotCount("--root が dir ではありません")
    found, links = {}, 0
    for pkg in packages:
        p = Path(pkg)
        if p.is_absolute() or ".." in p.parts:
            raise CannotCount(f"--package は --root からの相対の道にしてください（`..` を含めない）: {pkg}")
        top = base / p
        if top.is_symlink() or not top.exists():
            raise CannotCount(f"--package がありません（symlink は読みません）: {pkg}")
        if top.is_file():
            if top.suffix != ".py":
                raise CannotCount(f"--package は dir か .py にしてください: {pkg}")
            found[top.relative_to(base).as_posix()] = top
            continue
        for d, dirs, files in os.walk(top, followlinks=False):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for name in files:
                f = Path(d) / name
                if not name.endswith(".py"):
                    continue
                if f.is_symlink():
                    links += 1
                    continue
                found[f.relative_to(base).as_posix()] = f
    return [(found[k], k) for k in sorted(found)], links


def count(root: Path, packages: "list[str]", function_lines: int = FUNCTION_LINES,
          module_lines: int = MODULE_LINES) -> dict:
    """規則ごとの数と、 ファイル・名前・規則で並べた当たりの一覧（値を入れない）。"""
    if function_lines < 1 or module_lines < 1:
        raise CannotCount("長さの目安は 1 以上にしてください")
    files, links = python_files(root, packages)
    if not files:
        raise CannotCount("--package の下に .py がありません")
    rows, total = {}, 0
    for path, rel in files:
        hits, n = scan_file(path, rel, function_lines, module_lines)
        total += n
        for h in hits:
            r = rows.setdefault((h["file"], h["name"], h["rule"]), {
                "file": h["file"], "name": h["name"], "rule": h["rule"], "count": 0, "length": None, "kinds": set(),
                "lines": set()})
            r["count"] += 1
            r["kinds"].add(h["kind"])
            r["lines"].add(h["line"])
            if h["length"] is not None:
                r["length"] = max(r["length"] or 0, h["length"])
    out_rows = [{"file": r["file"], "name": r["name"], "rule": r["rule"], "count": r["count"], "length": r["length"],
                 "kind": "+".join(sorted(k for k in r["kinds"] if k)), "lines": sorted(r["lines"])}
                for _, r in sorted(rows.items())]
    counts = {rule: {"hits": sum(r["count"] for r in out_rows if r["rule"] == rule),
                     "entries": sum(1 for r in out_rows if r["rule"] == rule)} for rule in RULES}
    return {"schema": SCHEMA, "method": METHOD, "tool": "scripts/platform/hardcode_count.py",
            "packages": list(packages), "thresholds": {"function_lines": function_lines, "module_lines": module_lines},
            "files": len(files), "lines": total, "skipped_symlinks": links, "rules": RULES, "counts": counts,
            "rows": out_rows}


def render_tsv(res: dict) -> str:
    head = ["file", "name", "rule", "count", "length", "kind", "lines"]
    out = ["\t".join(head)]
    for r in res["rows"]:
        cells = [r["file"], r["name"], r["rule"], str(r["count"]), "" if r["length"] is None else str(r["length"]),
                 r["kind"], ",".join(map(str, r["lines"]))]
        out.append("\t".join(re.sub(r"[\t\r\n]", " ", c) for c in cells))
    return "\n".join(out) + "\n"


def render_summary(res: dict) -> str:
    out = [f"決め打ちの数（数え方の版 {res['method']}。ファイル {res['files']}・行 {res['lines']}。"
           f"目安は関数 {res['thresholds']['function_lines']} 行・モジュール {res['thresholds']['module_lines']} 行。"
           "当たりの値は出さない）",
           "規則\t当たり\t名前の数"]
    out += [f"{rule}\t{c['hits']}\t{c['entries']}" for rule, c in res["counts"].items()]
    if res["skipped_symlinks"]:
        out.append(f"読まなかった symlink: {res['skipped_symlinks']}")
    return "\n".join(out) + "\n"


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="Core の決め打ちを、AST で読むだけで数える（値は出さない。止めない）")
    ap.add_argument("--root", type=Path, default=Path("."), help="照らす Repository の clone（既定は今の dir）")
    ap.add_argument("--package", action="append", required=True,
                    help="照らすパッケージの道（--root からの相対。dir か .py。何度でも渡せる）")
    ap.add_argument("--json", type=Path, help="規則ごとの数と当たりの一覧の JSON を書く道（--root の下は断る）")
    ap.add_argument("--tsv", type=Path, help="当たりの一覧の TSV を書く道（--root の下は断る）")
    ap.add_argument("--function-lines", type=int, default=FUNCTION_LINES, help="関数の長さの目安（既定 100）")
    ap.add_argument("--module-lines", type=int, default=MODULE_LINES, help="モジュールの長さの目安（既定 1000）")
    a = ap.parse_args(argv)
    try:
        for p in (a.json, a.tsv):
            if p and _inside(p, a.root):
                raise CannotCount("当たりの一覧を --root の下に書きません（照らす Repository に入れない）")
        res = count(a.root, a.package, a.function_lines, a.module_lines)
    except CannotCount as e:
        print(f"数えられません: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.tsv:
        a.tsv.write_text(render_tsv(res), encoding="utf-8")
    sys.stdout.write(render_summary(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
