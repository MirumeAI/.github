#!/usr/bin/env python3
"""Core の決め打ちを AST で読んで数え、 各 Core の基準の表と照らす（#585。 MirumeAI/development-docs#1242 の X1。
決定 6-1〜6-4。 数えるだけの形は #583〔E2〕で `scripts/platform/` に入れ、 ここへ移した）。

**なぜ要るか。** 今ある検査は顧客の名前と値・層の参照・変異の表で、 決め打ち（閉じた値の表・案件の値の形の定数・
大域の状態・読み込みの時の副作用・関数とモジュールの長さ）を見る物が無かった。 決まり（development-docs の
`03_customer_development/core_extensibility.md` の 4 章）は、 新しいコードで決め打ちを足さないことで、 照らすのは
この正本の道具 1 つと、 各 Core の設定と基準の表（6-1）。 基準の表は今ある当たりをファイル・名前・規則で並べた表で、
減る向きにだけ動き（6-2）、 表に無い当たりと伸びだけを止める。

    python3 scripts/ci/hardcode_check.py [--root <Core の clone>]            # 照らす（既定）
    python3 scripts/ci/hardcode_check.py [--root <Core の clone>] --shrink   # 表を減る向きにだけ直してから照らす
    python3 scripts/ci/hardcode_check.py --root <clone> --package <道> [--package ...] --draft <書く道>
    python3 scripts/ci/hardcode_check.py --root <clone> --package <道> [--package ...] --count [--json <道>] [--tsv <道>]

    `--root` の既定は環境変数 `CI_ROOT`（無ければ今の dir）。 各 Core は再利用 workflow の入力 `run-hardcode-check` で
    流す（段は引数なしで、 `CI_ROOT` に Core を渡す）。

**基準の表**（各 Core の `BASELINE` = `scripts/ci/hardcode_baseline.json`。 BOM なしの UTF-8 の JSON。 設定と表を 1 つの
ファイルに持つ）:

    {
     "schema": 1,
     "method": 4,
     "packages": ["src/<パッケージ>"],
     "function_lines": 100,
     "module_lines": 1000,
     "entries": [
      {"file": "src/<パッケージ>/a.py", "name": "TABLE", "rule": "closed_table", "count": 1},
      {"file": "src/<パッケージ>/b.py", "name": "run", "rule": "function_length", "length": 180, "reason": "<理由>"}
     ]
    }

  ・`packages`: 照らすパッケージ（`--root` からの相対の道。 dir か .py。 空にしない・重ねない）
  ・`function_lines`・`module_lines`: 長さの目安。 1 以上で、 決定 6-3 の値（`FUNCTION_LINES`・`MODULE_LINES`）以下
    （厳しくはできるが、 緩めない）
  ・`method`: 表を作った数え方の版。 道具の版（`METHOD`）と違っても止めないが、 出力に出す（`--shrink` が今の版にする）
  ・`entries`: 行を (file, name, rule) の順（Python の文字の並び）に並べ、 重ねない。 長さの規則（`LENGTH_RULES`）は
    `length`（今の長さ）、 ほかの規則は `count`（当たりの数）を持つ。 `reason`（空でない文字）は足した理由。 ほかの鍵は
    断る。 `closed_table_guarded`（守りの印で外した物）は表に入れない

**止まる条件**（終了コード 1。 止まった当たりを全部出す）:

  1. 表に無い当たり（ファイル・名前・規則が表に無い）
  2. 表の当たりが消えた（表から消す）
  3. 数の規則で、 当たりの数が表の数と違う（増えた = 新しい当たり。 減った = 表の数を下げる。 減る向きにだけ動く）
  4. 長さの規則で、 長さが表の長さを超えた（縮んだときは止めず、 `--shrink` で表を下げられると出す）

止まるときは、 決まり（表に足す・数や長さを上げるのは、 理由を表の行の `reason` と Pull Request の本文に書いたときだけ。
消えた・減った当たりは表から消す・下げる。 守りの表は行の印で外す）を出す。 **道具は、 足した行に理由があるかを照らさない**
（基準の commit に頼らない。 6-2 の a。 Pull Request で確かめる）。

`--shrink` は、 消えた当たりの行を消し、 数と長さを今の値まで下げ、 `method` を今の版にして表を書き直す（足さない・
上げない）。 書き直した後に照らし、 足す当たりや伸びが残れば止まる。 `--draft` は今の当たりで表を作り、 渡した道に書く
（初めの表と、 数え方を変えた後の見比べに使う。 既にある道には書かない）。 `--count` は数えるだけで止めない（#583 の形。
当たりの一覧は `--root` の下に書かない）。

**照らす Repository のコードを import しない。** `ast` と `tokenize` で読むだけで、 読み込みも実行もしない。

**当たりの値を出さない。** 出すのは、 ファイル（`--root` からの道）・名前（変数・関数・呼び出す物の名前）・規則・
種類・行の番号・数・長さだけ。 文字の中身・数の値・`# 守り:` の理由は、 標準出力にも JSON にも TSV にも表にも出さない
（案件の値が出力に混ざらないため）。 読めないファイルの知らせも、 道と行の番号だけにする。

規則（`RULES`。 「モジュールの段」は、 読み込みの時に流れる文: モジュールの頭の文と、 その中の `if`・`try`・`with`・
`for`・`while`・`match` の中の文。 関数とクラスの中身、 `if __name__ == "__main__":` と `if TYPE_CHECKING:` の中は入れない）

1. `closed_table`: モジュールの段で名前に置いた文字 2 つ以上の並び（tuple・list）・集合・辞書の鍵（`frozenset(...)`・
   `tuple(...)` などで包んだ物と `dict(a=..., b=...)` も）で、 同じモジュールの関数（メソッド・lambda も）の中で
   `in`・`not in` の右か、 `==`・`!=` のどちらかの側に名前（`X`・`X[...]`・`X.keys()`・`set(X)` など）で出る物。
   文の 1 行目の行末か、 すぐ上の行だけの注釈に `# 守り: <理由>`（理由は空でない）がある物は数えず、
   `closed_table_guarded` に別に数える（決定 6-4。 表に入れず、 止めない）
2. `case_value`: モジュールの段の代入の値の中の、 絶対の道（`ABS_PREFIXES` で始まる文字・Windows の道）・IPv4 の形
   （`0.0.0.0` と `127.` を除く）・時刻帯の形（`HH:MM` が 2 つ以上か、 `datetime.time(...)` が 2 つ以上）・整数 4 つ以上の
   組（tuple・list）。 種類に `path`・`ipv4`・`time_window`・`int_tuple` を出す
3. `global_state`: モジュールの段で名前に置いた可変の物（dict・list・set の字と内包、 `MUTABLE_CALLS` の呼び出し）と、
   呼び出しの結果を小文字の入る名前に置く物（`IMMUTABLE_RESULTS` と `WEB_DECLARATIONS` の呼び出しを除く）。 関数の中の
   `global` 文の名前も
4. `import_side_effect`: モジュールの段の呼び出しと飾り（`ALLOWED_CALLS` を除く）。 数えない物: 同じモジュールの段の
   NamedTuple・dataclass を作る呼び出し・ほかのモジュールの NamedTuple・dataclass を作る呼び出し（下の「ほかの
   モジュールの型」）・モジュールの段で入れ物の字を置いた名前の `READ_METHODS`・pathlib の結果の上の
   `PATH_METHODS`・内包の中で縛った名前の上の呼び出し・数える呼び出しの結果の上の呼び出し（`os.getenv(...).split()` は
   `os.getenv` の 1 つ）。 飾りは飾りの呼び出し 1 つと数え、 引数の中は数えない。 関数の引数の既定値と、 クラスの中身の
   文は数えない。 `sys.path` の書き換え（`site.addsitedir` も）と `os.environ` への書き込み（`os.putenv`・
   `os.unsetenv` も）は、 どこにあっても数え、 名前を `<所>:sys.path`・`<所>:os.environ` にする（`<所>` は関数の
   名前か `<module>`）。
   **ほかのモジュールの型**（2026-12-25 の利用者の決定 62-1-a。 #659）: 照らすパッケージ（`packages`）の中のほかの
   モジュールの、 モジュールの段の NamedTuple・dataclass を作る呼び出しも数えない。 コードを読み込まないので、
   照らすパッケージの中のファイルを読んで決める: モジュールの名前は、 `__init__.py` のある dir をパッケージと読んで
   上へ辿った物。 呼び出す名前の頭が、 モジュールの段で 1 回だけ import で縛った名前（ほかの代入・定義・`global` で
   縛り直していない。 `*` の import のあるモジュールは辿らない）で、 import の先（絶対・相対・別名・モジュールの属性。
   import で受け渡した名前は `RESOLVE_DEPTH` 段まで辿る）が、 そのモジュールの段で 1 回だけ定義した NamedTuple・dataclass
   のクラスのときだけ。 照らすパッケージの外の物・ほかのモジュールの関数とふつうのクラス・クラスの上のメソッド
   （`Row.make()`）・辿れない物は今どおり数える。 大域の状態（`global_state`）の、 呼び出しの結果を小文字の名前に置く物は、
   今どおり同じモジュールの NamedTuple だけを数えない（決定 62-1-a は読み込みの時の呼び出しの扱い）。
   **Web の経路の登録**（2026-12-22 の利用者の決定 3-a。 #585）: 経路の飾り（経路の表の上の `ROUTE_METHODS` の飾り。
   `@router.get(...)` など）・経路の表を作る呼び出し（`APIRouter(...)`）・`Depends(...)`（`WEB_DECLARATIONS`。 飾りの
   引数と同じく、 引数の中の呼び出しも宣言の設定と読んで数えない）は数えない。 経路の表は、 同じモジュールの段で
   `ROUTER_CALLS` の呼び出しだけを置いた名前と、 照らすパッケージの中のほかのモジュールのそれを import した名前
   （包みの子で作った 1 つの表に、 ほかの子が経路を足す形。 決定 3-a の読みを包みに広げる。 #741）。 import した名前は、
   上の「ほかのモジュールの型」と同じに辿る: 頭の名前がモジュールの段で 1 回だけ import で縛った名前（`*` の import の
   あるモジュールは辿らない）で、 import の先（絶対・相対・別名・モジュールの属性〔`_router.router`〕。 import で受け
   渡した名前は `RESOLVE_DEPTH` 段まで辿る）が、 そのモジュールの段で `ROUTER_CALLS` の呼び出しだけを 1 回だけ置いた名前
   （ほかの代入・`global` で縛り直していない）のときだけ。 FastAPI のアプリ（経路の表でない物。 `app = FastAPI()` など）
   への足し込み（`include_router`・`add_middleware`・`mount` の呼び出しと、 `middleware`・`on_event`・`exception_handler`・
   経路の飾り）は今までどおり数える。 見分けは名前によらず、 何を置いたかで行う（辿れない物・照らすパッケージの外の物・
   ほかの物も置いた名前・縛り直した名前は、 経路の表と読まない）。 経路の表の上でも、 経路の飾りのほかの呼び出し
   （`router.include_router(...)`・`router.dependencies.append(...)`・`@router.on_event(...)` など）は数える
5. `function_length`・`module_length`: `def` の行から終わりまでが目安（既定 100。 決定 6-3）を超える関数と、 行の数が
   目安（既定 1,000）を超えるモジュール。 数の代わりに長さを出す

名前は、 import の別名を元の名前に直して出す（`from pathlib import Path` の `Path(...)` は `pathlib.Path`、
呼び出しの結果の上の呼び出しは `pathlib.Path().resolve`）。 同じファイル・名前・規則の当たりは 1 行にまとめ、 数と
行の番号を並べる（長さの規則は一番長い物の長さ）。 数え方を変えたら `METHOD` を上げる（各 Core の表は、 減った当たりを
`--shrink` で、 増えた当たりを理由つきで足す Pull Request で直す。 道具を変えると両 Core の検査が古くなるので、 merge の
順を考える）。

終了コード: 0 は表のとおり（`--count`・`--draft` は書けた）、 1 は止まった、 2 は照らせない（引数の誤り・表が無い・
表の形の誤り・道が無い・読めないファイル・書く道の誤り）。

**正本の検査が読む物。** `scripts/ci/` に置くので `gate_record.CANON_NOT_READ` の外（変えると、 ほかの Repository の
正本の検査が流し直しになる）。 試験は `scripts/ci/test_hardcode_check.py`、 守りを壊す行は `scripts/ci/mutation_check.py`。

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

#: 出す JSON（`--count --json`）の形の版（形を変えたら上げる）
SCHEMA = 1
#: 基準の表の形の版（形を変えたら上げる）
BASELINE_SCHEMA = 1
#: 数え方の版（規則・許す物の表・当て方を変えたら上げる。 2 は Web の経路の登録の扱い〔決定 3-a。 #585〕、 3 は
#: ほかのモジュールの NamedTuple・dataclass を作る呼び出しの扱い〔決定 62-1-a。 #659〕、 4 はほかのモジュールの経路の表を
#: import して足す経路の飾りの扱い〔決定 3-a の読みを包みに広げる。 #741〕）
METHOD = 4
#: 各 Core の基準の表（設定と表）の道（Core の根から）
BASELINE = "scripts/ci/hardcode_baseline.json"
#: 長さの目安（MirumeAI/development-docs#1242 の決定 6-3 の a）。 各 Core の表はこれより緩められない
FUNCTION_LINES = 100
MODULE_LINES = 1000

RULES = {
    "closed_table": "モジュールの段の文字 2 つ以上の並び・集合・辞書の鍵で、関数の中で in・not in・==・!= で照らされる物",
    "closed_table_guarded": "closed_table のうち、行の印 `# 守り: <理由>` で外した物（数えずに別に数える）",
    "case_value": "モジュールの段の定数の、絶対の道・IPv4 の形・時刻帯の形・整数 4 つ以上の組",
    "global_state": "モジュールの段の可変の物と、呼び出しの結果を小文字の名前に置く物と、関数の中の global 文",
    "import_side_effect": "モジュールの段の呼び出しと飾り（許す物と Web の経路の登録を除く）と、sys.path の書き換えと "
                          "os.environ への書き込み",
    "function_length": "関数の行の数が目安を超える物",
    "module_length": "モジュールの行の数が目安を超える物",
}
#: 基準の表に入れて照らす規則（守りの印で外した物は止めない）
TABLE_RULES = tuple(r for r in RULES if r != "closed_table_guarded")
#: 数の代わりに長さを持つ規則
LENGTH_RULES = ("function_length", "module_length")

#: Web の経路の表を作る呼び出し（決定 3-a。 名前は別名を直した形）
ROUTER_CALLS = frozenset({"fastapi.APIRouter", "fastapi.routing.APIRouter"})
#: 決定 3-a で数えない Web の宣言の呼び出し（経路の表と、 依存の宣言）。 小文字の名前に置いても大域の状態に数えない
WEB_DECLARATIONS = ROUTER_CALLS | {"fastapi.Depends", "fastapi.param_functions.Depends"}
#: 経路の表の上の、 経路の飾り（決定 3-a で数えない）
ROUTE_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options", "trace", "api_route",
                           "websocket", "route", "websocket_route"})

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
}) | WEB_DECLARATIONS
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
#: NamedTuple のクラスの基（名前は別名を直した形）
NAMED_TUPLE_BASES = frozenset({"typing.NamedTuple", "typing_extensions.NamedTuple"})
#: ほかのモジュールの型を辿るとき、 import で受け渡した名前を辿る段の上限（受け渡しの輪でも止まる。 決定 62-1-a）
RESOLVE_DEPTH = 8

#: 止まる文に出す決まり（development-docs の core_extensibility.md の 4 章。 #1242 の 6-2〜6-4）
RULE_TEXT = (
    "決まり（MirumeAI/development-docs の 03_customer_development/core_extensibility.md の 4 章。#1242 の 6-2〜6-4）:",
    "  ・新しいコード（足す・書き直す所）で決め打ちを足さない。まず直して当たりを無くす",
    f"  ・表（{BASELINE}）に当たりを足す・数や長さを上げるのは、理由を表の行の reason と Pull Request の本文に"
    "書いたときだけ（道具は理由の有無を照らさない）",
    "  ・消えた・減った当たりは表から消す・数を下げる（--shrink で直せる。表は減る向きにだけ動く）",
    "  ・守りの表（2 章の「変えない」）は、行の印 `# 守り: <理由>` で外す（表に入れない）",
)
#: 止まった・知らせる当たりの見出し
FINDINGS = {
    "new": "表に無い当たり（足すなら理由を書く）",
    "gone": "表の当たりが消えた（表から消す）",
    "grew": "表の数・長さを超えた（足すなら理由を書く）",
    "fewer": "当たりが減った（表の数を下げる）",
    "shorter": "長さが表より縮んだ（止めない。--shrink で表を下げられる）",
}


class CannotCount(Exception):
    """数えられない・照らせない（終了コード 2）。 知らせには道と行の番号だけを入れる。"""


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


def _walk(node: ast.AST, prune=None):
    """`ast.walk` と同じだが、 読み込みの時に流れない lambda の中と、 `prune` が真を返す節の中には入らない（節そのものは
    返す）。"""
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, ast.Lambda) and not (prune and prune(n)):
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


def _from_name(mod: str, name: str) -> str:
    """`from <mod> import <name>` の指す物（`import_aliases` と同じ形。 相対の点は残す）。"""
    return f"{mod}{name}" if mod.endswith(".") or not mod else f"{mod}.{name}"


def module_bindings(tree: ast.Module) -> dict:
    """モジュールの段で名前を縛る数（名前 → 数）。 代入・削除・import・関数とクラスの定義・`except ... as`・`match` の
    捉え・内包と `:=` の先を数え、 関数とクラスの中身の `global` 文の名前も数える（関数が縛り直しうる）。 `*` の import は
    `*` で数える。 迷う形は多めに数える（ほかのモジュールの型を辿らない向き）。"""
    counts: dict = {}

    def bump(name: str) -> None:
        counts[name] = counts.get(name, 0) + 1

    todo = list(tree.body)
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bump(n.name)
            for g in ast.walk(n):
                if isinstance(g, ast.Global):
                    for name in g.names:
                        bump(name)
            continue
        if isinstance(n, ast.Lambda):
            continue
        if isinstance(n, ast.Import):
            for a in n.names:
                bump(a.asname or a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                bump(a.asname or a.name)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            bump(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            bump(n.name)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            bump(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            bump(n.rest)
        todo.extend(ast.iter_child_nodes(n))
    return counts


class Module:
    """1 つのモジュールの、 名前を読む材料: import の別名・モジュールの段で入れ物の字を置いた名前（import で縛った名前は
    除く）・同じモジュールの段の NamedTuple と dataclass（作る呼び出しは表を作るだけと読む）・経路の表（同じモジュールの
    段で `ROUTER_CALLS` の呼び出しだけを置いた名前。 import で縛った名前は除く。 決定 3-a）・モジュールの段で 1 回だけ
    import で縛った名前とその先（ほかのモジュールの型と経路の表を辿る。 決定 62-1-a・#741）。"""

    def __init__(self, tree: ast.Module, stmts: list, types: "Types | None" = None, here: "str | None" = None) -> None:
        self.al = import_aliases(tree)
        imported = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree)
                    if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        pairs = [(t.id, v) for st in stmts for t, v in _assigned(st) if isinstance(t, ast.Name)]
        self.names = {n for n, v in pairs if _container(v, self.al)} - imported
        made = {n for n, v in pairs if isinstance(v, ast.Call) and dotted(v.func, self.al) in ROUTER_CALLS}
        self.routers = made - {n for n, v in pairs if n in made and not (
            isinstance(v, ast.Call) and dotted(v.func, self.al) in ROUTER_CALLS)} - imported
        self.tuples, self.data = set(), set()
        for st in stmts:
            if isinstance(st, ast.ClassDef):
                bases = {dotted(b, self.al) for b in st.bases}
                decos = {dotted(d.func if isinstance(d, ast.Call) else d, self.al) for d in st.decorator_list}
                if bases & NAMED_TUPLE_BASES:
                    self.tuples.add(st.name)
                if st.name in self.tuples or "dataclasses.dataclass" in decos:
                    self.data.add(st.name)
        self.types, self.here = types, here
        counts = module_bindings(tree)
        links = {}
        for st in stmts:
            if isinstance(st, ast.Import):
                links.update({a.asname or a.name.split(".")[0]: a.name if a.asname else a.name.split(".")[0]
                              for a in st.names})
            elif isinstance(st, ast.ImportFrom):
                mod = "." * st.level + (st.module or "")
                links.update({a.asname or a.name: _from_name(mod, a.name) for a in st.names if a.name != "*"})
        # 縛り直した名前と、 `*` の import のあるモジュールの名前は辿らない（何を指すか読めない）
        self.links = {} if "*" in counts else {n: t for n, t in links.items() if counts.get(n) == 1}
        self.records = set() if "*" in counts else {n for n in self.data if counts.get(n) == 1}
        # ほかのモジュールが import して経路を足してよい経路の表（1 回だけ置いた物。 決定 3-a の読みを包みに広げる。 #741）
        self.shared_routers = set() if "*" in counts else {n for n in self.routers if counts.get(n) == 1}

    def import_target(self, f: ast.AST) -> "str | None":
        """名前（`Row`）か属性（`shapes.Row`）の頭が、 モジュールの段で 1 回だけ import で縛った名前なら、 その import の先に
        属性を付けた名前（ほかのモジュールを辿る。 決定 62-1-a・#741）。 辿れないときは None。"""
        if self.types is None:
            return None
        attrs = []
        while isinstance(f, ast.Attribute):
            attrs.append(f.attr)
            f = f.value
        if not isinstance(f, ast.Name) or f.id not in self.links:
            return None
        return self.links[f.id] + "".join(f".{a}" for a in reversed(attrs))

    def other_record(self, f: ast.AST) -> bool:
        """ほかのモジュールの NamedTuple・dataclass を作る呼び出しの、 呼び出す物（決定 62-1-a）。 頭の名前がモジュールの
        段で 1 回だけ import で縛った名前で、 その先が照らすパッケージの中の型のときだけ。"""
        target = self.import_target(f)
        return target is not None and self.types.is_record(self.here, target)

    def other_router(self, v: ast.AST) -> bool:
        """ほかのモジュールの経路の表（`from ._router import router` の `router`・`_router.router`。 決定 3-a の読みを
        包みに広げる。 #741）。 頭の名前がモジュールの段で 1 回だけ import で縛った名前で、 その先が照らすパッケージの中の
        経路の表（そのモジュールの段で `ROUTER_CALLS` の呼び出しだけを 1 回だけ置いた名前）のときだけ。"""
        target = self.import_target(v)
        return target is not None and self.types.is_router(self.here, target)

    def web_declaration(self, n: ast.AST) -> bool:
        """Web の宣言の呼び出し（`APIRouter(...)`・`Depends(...)`。 決定 3-a で、 引数の中も数えない）。"""
        return isinstance(n, ast.Call) and dotted(n.func, self.al) in WEB_DECLARATIONS

    def route_decorator(self, d: ast.AST) -> bool:
        """経路の表の上の経路の飾り（`@router.get(...)`。 決定 3-a で数えない）。 経路の表は、 同じモジュールの物と、
        ほかのモジュールの物を import した物（#741）。 アプリの上の飾りは当たらない。"""
        return (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in ROUTE_METHODS
                and (isinstance(d.func.value, ast.Name) and d.func.value.id in self.routers
                     or self.other_router(d.func.value)))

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
        if self.other_record(f):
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
        結果の上の呼び出し（同じ所の続き）と、 Web の宣言（`WEB_DECLARATIONS`）の引数の中の呼び出し（飾りの引数と同じく、
        宣言の設定と読む。 決定 3-a）は数えない。 `sys.path` と `os.environ` への書き込みは、 どこでも照らす側で数えるので、
        ここでは数えない。"""
        bound = {t.id for c in _walk(root) if isinstance(c, ast.comprehension)
                 for t in ast.walk(c.target) if isinstance(t, ast.Name)}
        out = []
        for n in _walk(root, self.web_declaration):
            if not isinstance(n, ast.Call) or write_of_call(n, self.al) or self.allowed(n):
                continue
            inner = _inner_call(n.func)
            if _base(n.func) in bound or (inner is not None and not self.allowed(inner)):
                continue
            out.append(n)
        return out


class Types:
    """照らすパッケージの中のモジュールの、 モジュールの段の NamedTuple・dataclass（決定 62-1-a）と経路の表（#741）と、
    import で受け渡す名前。 ほかのモジュールの名前が NamedTuple・dataclass か・経路の表かを、 コードを読み込まずに決める。
    モジュールの名前 → (パッケージか, {種類: 名前}, 受け渡す名前 → 先)。 種類は `record`（型）と `router`（経路の表）。"""

    def __init__(self) -> None:
        self.modules: "dict[str, tuple[bool, dict, dict]]" = {}

    def add(self, name: str, package: bool, mod: Module) -> None:
        if name:
            self.modules[name] = (package, {"record": mod.records, "router": mod.shared_routers}, mod.links)

    def absolute(self, here: "str | None", name: str) -> "str | None":
        """相対の名前（頭の点）を、 `here` のモジュールから絶対の名前にする（パッケージの外へ出るなら None）。"""
        level = len(name) - len(name.lstrip("."))
        if not level:
            return name
        if here is None or here not in self.modules:
            return None
        pkg = here.split(".") if self.modules[here][0] else here.split(".")[:-1]
        if len(pkg) - (level - 1) < 1:
            return None
        rest = name[level:]
        return ".".join(pkg[:len(pkg) - (level - 1)] + ([rest] if rest else []))

    def is_record(self, here: "str | None", name: str) -> bool:
        """`here` のモジュールで import の先として書いた名前が、 照らすパッケージの中の NamedTuple・dataclass か。"""
        return self.defines(here, name, "record")

    def is_router(self, here: "str | None", name: str) -> bool:
        """`here` のモジュールで import の先として書いた名前が、 照らすパッケージの中の経路の表か（#741）。"""
        return self.defines(here, name, "router")

    def defines(self, here: "str | None", name: str, kind: str, depth: int = 0) -> bool:
        """`here` のモジュールで import の先として書いた名前が、 照らすパッケージの中の `kind` の名前か。 一番長い
        モジュールの名前を頭に取り、 残りが名前 1 つか、 受け渡した名前の先を辿って決める。"""
        full = self.absolute(here, name)
        if full is None or depth > RESOLVE_DEPTH:
            return False
        parts = full.split(".")
        for i in range(len(parts) - 1, 0, -1):
            mod = ".".join(parts[:i])
            if mod not in self.modules:
                continue
            _, defined, links = self.modules[mod]
            head, rest = parts[i], parts[i + 1:]
            if not rest and head in defined[kind]:
                return True
            if head in links:
                return self.defines(mod, links[head] + "".join(f".{r}" for r in rest), kind, depth + 1)
            return False
        return False


def module_name(path: Path, rel: str) -> "tuple[str, bool]":
    """`--root` からの道の .py のモジュールの名前と、 パッケージ（`__init__.py`）か。 `__init__.py` のある dir を
    パッケージと読んで上へ辿る（`--root` の外へは出ない。 symlink の `__init__.py` は読まない）。"""
    parts = rel[:-len(".py")].split("/")
    package = parts[-1] == "__init__"
    top, d = len(parts) - 1, path.parent
    while top > 0 and (d / "__init__.py").is_file() and not (d / "__init__.py").is_symlink():
        top, d = top - 1, d.parent
    return ".".join(parts[top:-1] if package else parts[top:]), package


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
        callee = dotted(v.func, mod.al)
        if callee in MUTABLE_CALLS:
            return "literal"
        if _lower(name) and not mod.immutable(v) and callee not in WEB_DECLARATIONS:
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


def read_file(path: Path, rel: str) -> tuple:
    """1 つのファイルのソース・構文の木・守りの印の行（読めなければ道と行の番号だけで止める）。"""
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
    return source, tree, marked, alone


def scan_file(path: Path, rel: str, function_lines: int, module_lines: int, types: "Types | None" = None,
              read: "tuple | None" = None) -> "tuple[list[dict], int]":
    """1 つのファイルの当たり（値を入れない）と行の数。 `types` はほかのモジュールの型（決定 62-1-a）、 `read` は
    `read_file` の結果（無ければ読む）。"""
    source, tree, marked, alone = read or read_file(path, rel)
    stmts, exprs = [], []
    module_level(tree.body, stmts, exprs)
    mod = Module(tree, stmts, types, module_name(path, rel)[0] if types is not None else None)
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
            # 飾りは、 飾りの呼び出し 1 つと数える（引数の中の呼び出しは同じ所の設定と読み、 数えない）。 経路の表の上の
            # 経路の飾りは数えない（決定 3-a）
            for d in st.decorator_list:
                if mod.route_decorator(d):
                    continue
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
    # 先に全部を読み、 照らすパッケージの中のモジュールの型を集める（ほかのモジュールの型。 決定 62-1-a）
    read, types = {}, Types()
    for path, rel in files:
        read[rel] = read_file(path, rel)
        stmts: list = []
        module_level(read[rel][1].body, stmts, [])
        types.add(*module_name(path, rel), Module(read[rel][1], stmts))
    rows, total = {}, 0
    for path, rel in files:
        hits, n = scan_file(path, rel, function_lines, module_lines, types, read[rel])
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
    return {"schema": SCHEMA, "method": METHOD, "tool": "scripts/ci/hardcode_check.py",
            "packages": list(packages), "thresholds": {"function_lines": function_lines, "module_lines": module_lines},
            "files": len(files), "lines": total, "skipped_symlinks": links, "rules": RULES, "counts": counts,
            "rows": out_rows}


# ---------------------------------------------------------------- 基準の表
def _whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _measure(rule: str) -> str:
    return "length" if rule in LENGTH_RULES else "count"


def check_baseline(data) -> dict:
    """基準の表の形を照らし、 `{"method", "packages", "function_lines", "module_lines", "entries": {鍵: 行}}` にする。"""
    keys = ("schema", "method", "packages", "function_lines", "module_lines", "entries")
    if not isinstance(data, dict) or set(data) != set(keys):
        raise CannotCount(f"基準の表の鍵は {', '.join(keys)} にしてください")
    if not _whole(data["schema"]) or data["schema"] != BASELINE_SCHEMA:
        raise CannotCount(f"基準の表の schema は {BASELINE_SCHEMA} にしてください")
    if not _whole(data["method"]) or data["method"] < 1:
        raise CannotCount("基準の表の method は 1 以上の整数にしてください")
    pkgs = data["packages"]
    if not isinstance(pkgs, list) or not pkgs or not all(isinstance(p, str) and p for p in pkgs) \
            or len(set(pkgs)) != len(pkgs):
        raise CannotCount("基準の表の packages は、重ならない空でない道の並びにしてください（空にしない）")
    for key, limit in (("function_lines", FUNCTION_LINES), ("module_lines", MODULE_LINES)):
        v = data[key]
        if not _whole(v) or not 1 <= v <= limit:
            raise CannotCount(f"基準の表の {key} は 1 以上 {limit} 以下にしてください（決定 6-3 の目安より緩めない）")
    if not isinstance(data["entries"], list):
        raise CannotCount("基準の表の entries は並びにしてください")
    entries, prev = {}, None
    for i, e in enumerate(data["entries"], 1):
        where = f"基準の表の entries の {i} 行目"
        if not isinstance(e, dict) or e.get("rule") not in TABLE_RULES:
            raise CannotCount(f"{where}: rule は {', '.join(TABLE_RULES)} のどれかにしてください")
        m = _measure(e["rule"])
        need = {"file", "name", "rule", m}
        if not need <= set(e) or set(e) - need - {"reason"}:
            raise CannotCount(f"{where}: 鍵は file・name・rule・{m}（と reason）にしてください")
        if not all(isinstance(e[k], str) and e[k] for k in ("file", "name")):
            raise CannotCount(f"{where}: file と name は空でない文字にしてください")
        if not _whole(e[m]) or e[m] < 1:
            raise CannotCount(f"{where}: {m} は 1 以上の整数にしてください")
        if "reason" in e and not (isinstance(e["reason"], str) and e["reason"].strip()):
            raise CannotCount(f"{where}: reason は空でない文字にしてください")
        key = (e["file"], e["name"], e["rule"])
        if prev is not None and key <= prev:
            raise CannotCount(f"{where}: 行は (file, name, rule) の順に並べ、重ねないでください")
        prev = key
        entries[key] = e
    return {"method": data["method"], "packages": list(pkgs), "function_lines": data["function_lines"],
            "module_lines": data["module_lines"], "entries": entries}


def load_baseline(root: Path) -> dict:
    path = root / BASELINE
    if path.is_symlink() or not path.is_file():
        raise CannotCount(f"基準の表 {BASELINE} がありません（初めの表は --draft で作る）")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise CannotCount(f"基準の表 {BASELINE} を BOM なしの UTF-8 の JSON として読めません") from None
    return check_baseline(data)


def table_rows(rows: list) -> dict:
    """数えた当たりのうち、 表で照らす物（鍵 → 当たり）。"""
    return {(r["file"], r["name"], r["rule"]): r for r in rows if r["rule"] in TABLE_RULES}


def _finding(key: tuple, what: str, got: int, want: int) -> dict:
    return {"file": key[0], "name": key[1], "rule": key[2], "what": what, "got": got, "want": want}


def compare(entries: dict, rows: list) -> "tuple[list[dict], list[dict]]":
    """表と今の当たりを照らし、 (止まる物, 知らせる物)。"""
    actual = table_rows(rows)
    stops, notes = [], []
    for key in sorted(set(actual) | set(entries)):
        a, e = actual.get(key), entries.get(key)
        m = _measure(key[2])
        got, want = (a or {}).get(m) or 0, (e or {}).get(m) or 0
        if e is None:
            what = "new"
        elif a is None:
            what = "gone"
        elif got > want:
            what = "grew"
        elif got < want and m == "count":
            what = "fewer"
        elif got < want:
            notes.append(_finding(key, "shorter", got, want))
            continue
        else:
            continue
        stops.append(_finding(key, what, got, want))
    return stops, notes


def shrink(entries: dict, rows: list) -> "list[dict]":
    """減る向きにだけ直した表の行: 消えた当たりの行を消し、 数と長さを今の値まで下げる（足さない・上げない）。"""
    actual = table_rows(rows)
    out = []
    for key, e in sorted(entries.items()):
        a = actual.get(key)
        if a is None:
            continue
        m = _measure(key[2])
        out.append({**e, m: min(e[m], a[m])})
    return out


def draft_entries(rows: list) -> "list[dict]":
    return [{"file": r["file"], "name": r["name"], "rule": r["rule"], _measure(r["rule"]): r[_measure(r["rule"])]}
            for _, r in sorted(table_rows(rows).items())]


def render_baseline(packages: list, function_lines: int, module_lines: int, entries: list) -> str:
    """表の JSON（頭の設定と、 1 行に 1 つの行。 行の鍵は file・name・rule・count か length・reason の順）。"""
    head = {"schema": BASELINE_SCHEMA, "method": METHOD, "packages": packages, "function_lines": function_lines,
            "module_lines": module_lines}
    order = ("file", "name", "rule", "count", "length", "reason")
    body = ["  " + json.dumps({k: e[k] for k in order if k in e}, ensure_ascii=False) for e in entries]
    out = ["{"] + [f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()]
    out += [' "entries": [', ",\n".join(body), " ]", "}"] if body else [' "entries": []', "}"]
    text = "\n".join(out) + "\n"
    check_baseline(json.loads(text))
    return text


# ---------------------------------------------------------------- 出力
def _cell(s: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", " ", s)


def render_tsv(res: dict) -> str:
    head = ["file", "name", "rule", "count", "length", "kind", "lines"]
    out = ["\t".join(head)]
    for r in res["rows"]:
        cells = [r["file"], r["name"], r["rule"], str(r["count"]), "" if r["length"] is None else str(r["length"]),
                 r["kind"], ",".join(map(str, r["lines"]))]
        out.append("\t".join(_cell(c) for c in cells))
    return "\n".join(out) + "\n"


def render_summary(res: dict, title: str = "決め打ちの数") -> str:
    out = [f"{title}（数え方の版 {res['method']}。ファイル {res['files']}・行 {res['lines']}。"
           f"目安は関数 {res['thresholds']['function_lines']} 行・モジュール {res['thresholds']['module_lines']} 行。"
           "当たりの値は出さない）",
           "規則\t当たり\t名前の数"]
    out += [f"{rule}\t{c['hits']}\t{c['entries']}" for rule, c in res["counts"].items()]
    if res["skipped_symlinks"]:
        out.append(f"読まなかった symlink: {res['skipped_symlinks']}")
    return "\n".join(out) + "\n"


def render_findings(items: list) -> "list[str]":
    out = []
    for f in items:
        unit = "長さ" if f["rule"] in LENGTH_RULES else "数"
        nums = f"{unit} {f['got']}（表 {f['want']}）" if f["what"] != "new" else f"{unit} {f['got']}"
        out.append(f"  {FINDINGS[f['what']]}: {_cell(f['file'])}\t{_cell(f['name'])}\t{f['rule']}\t{nums}")
    return out


def check(root: Path, do_shrink: bool = False) -> "tuple[int, str]":
    """表と照らす（`do_shrink` なら先に表を減る向きにだけ直す）。 (終了コード, 標準出力の文)。"""
    table = load_baseline(root)
    res = count(root, table["packages"], table["function_lines"], table["module_lines"])
    out = []
    if do_shrink:
        kept = shrink(table["entries"], res["rows"])
        text = render_baseline(table["packages"], table["function_lines"], table["module_lines"], kept)
        try:
            (root / BASELINE).write_text(text, encoding="utf-8")
        except OSError:
            raise CannotCount(f"基準の表 {BASELINE} に書けません") from None
        out.append(f"表を減る向きにだけ直した（行 {len(table['entries'])} → {len(kept)}。数え方の版 {METHOD}）")
        table = load_baseline(root)
    stops, notes = compare(table["entries"], res["rows"])
    out.append(render_summary(res, "決め打ちの検査").rstrip("\n"))
    out.append(f"表の行 {len(table['entries'])}（{BASELINE}）")
    if table["method"] != METHOD:
        out.append(f"表は数え方の版 {table['method']} で作った（道具は版 {METHOD}。数え方の違いで増えた・減った当たりが"
                   "ありうる。--shrink で版を直す）")
    out += render_findings(notes)
    if stops:
        out.append(f"NG: 基準の表と合いません（{len(stops)} 件）")
        out += render_findings(stops)
        out += RULE_TEXT
        return 1, "\n".join(out) + "\n"
    out.append("OK: 基準の表のとおり（表に無い当たりと伸びはありません）")
    return 0, "\n".join(out) + "\n"


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="Core の決め打ちを AST で読んで数え、基準の表と照らす（値は出さない）")
    ap.add_argument("--root", type=Path, help="照らす Repository の clone（既定は環境変数 CI_ROOT、無ければ今の dir）")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--shrink", action="store_true", help="表を減る向きにだけ直してから照らす（足さない・上げない）")
    mode.add_argument("--draft", type=Path, help="今の当たりで表の下書きを書く道（既にある道には書かない）")
    mode.add_argument("--count", action="store_true", help="数えるだけ（止めない）")
    ap.add_argument("--package", action="append",
                    help="照らすパッケージの道（--root からの相対。dir か .py。何度でも渡せる。--draft・--count だけ）")
    ap.add_argument("--json", type=Path, help="--count: 規則ごとの数と当たりの一覧の JSON を書く道（--root の下は断る）")
    ap.add_argument("--tsv", type=Path, help="--count: 当たりの一覧の TSV を書く道（--root の下は断る）")
    ap.add_argument("--function-lines", type=int, help=f"--draft・--count: 関数の長さの目安（既定 {FUNCTION_LINES}）")
    ap.add_argument("--module-lines", type=int, help=f"--draft・--count: モジュールの長さの目安（既定 {MODULE_LINES}）")
    a = ap.parse_args(argv)
    root = a.root if a.root is not None else Path(os.environ.get("CI_ROOT") or ".")
    by_args = a.draft is not None or a.count
    fl = FUNCTION_LINES if a.function_lines is None else a.function_lines
    ml = MODULE_LINES if a.module_lines is None else a.module_lines
    try:
        if by_args and not a.package:
            raise CannotCount("--draft と --count には --package を渡してください")
        if not by_args and (a.package or a.function_lines is not None or a.module_lines is not None):
            raise CannotCount(f"照らすときのパッケージと目安は表（{BASELINE}）から読みます（--package などは渡さない）")
        if not a.count and (a.json or a.tsv):
            raise CannotCount("--json と --tsv は --count のときだけ渡せます")
        if a.count:
            for p in (a.json, a.tsv):
                if p and _inside(p, root):
                    raise CannotCount("当たりの一覧を --root の下に書きません（照らす Repository に入れない）")
            res = count(root, a.package, fl, ml)
        elif a.draft is not None:
            res = count(root, a.package, fl, ml)
            text = render_baseline(list(a.package), fl, ml, draft_entries(res["rows"]))
            try:
                with open(a.draft, "x", encoding="utf-8") as f:
                    f.write(text)
            except FileExistsError:
                raise CannotCount("--draft の道は既にあります（今ある表は --shrink か手で直す）") from None
            except OSError:
                raise CannotCount("--draft の道に書けません") from None
        else:
            rc, text = check(root, a.shrink)
            sys.stdout.write(text)
            return rc
    except CannotCount as e:
        print(f"NG: {'数えられません' if by_args else '照らせません'}: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.tsv:
        a.tsv.write_text(render_tsv(res), encoding="utf-8")
    sys.stdout.write(render_summary(res))
    if a.draft is not None:
        print(f"表の下書きを書いた（行 {len(draft_entries(res['rows']))}。数え方の版 {METHOD}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
