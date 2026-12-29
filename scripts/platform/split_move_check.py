#!/usr/bin/env python3
"""**Core の大きいモジュールの分けが「移しただけ」かを、 基準の commit と head を比べて照らす**（MirumeAI/.github#738。
MirumeAI/development-docs#1465 の X0。 #1239 の段 4。 読むだけ）。

段 4 では、 両 Core の大きいモジュールを同じ名前の包み（package）と入口（`__init__.py`）の出し直しに分け、 分けの
Pull Request は移すだけにする（#1465 の決めること B の a・E の a）。 数千行の差から、 移す途中の書き換え・定義の
取りこぼし・入口の出し直しの漏れ・決め打ちの基準の表の和の増え・変異の表の置き換え元の消えと、 付け替えた変異の行の
置換後が子で読めない名前を使う所（変異が狙った守りでなく名前の誤りで落ちる。 #748）を人の目で見つけるのは難しいので、
基準の commit と head の中身を比べて照らし、 Pull Request の本文に貼る 1 行の記録を出す。

    python3 scripts/platform/split_move_check.py --repo <Core の作業ツリー> --base <基準の commit> \\
        --module <元の道（根から。 例 src/<パッケージ>/web_utils/<名前>.py）> [--head <commit>（既定 HEAD）] \\
        [--changed <名前>]... [--copy <名前>]... [--via <子>.<名前>]...

**読むのは git の commit の中身だけ**（`git ls-tree` と `git cat-file --batch`）。 作業ツリーのファイルと commit して
いない変更は読まない（記録の行の head に結び付ける）。 Core のコードを import しない・流さない（`ast` と字で読む）。
何も書かない。 環境の `GIT_` で始まる変数は外して git を流す。

**元と子**（元のモジュールが head でどうなったかで形を決める。 子は、 基準に無く head で足した `.py`）:

  ・包み: 元の道（`a/b.py`）が head に無く、 `a/b/__init__.py` がある。 入口はその `__init__.py`、 子は `a/b/` の下の
    足した `.py`。 入口には中身を置かない（#1465 の 2.1。 Nuitka で `.py` のまま配布物に出るため）
  ・元を残す: 元の道が head にある（`python -m` で起こすモジュールと公開の面のモジュール。 #1465 の 2.1）。 入口は
    元の道、 子は元の道と、 元の dir の下の足した `.py`
  ・元を消す: 元の道が head に無く、 包みも無い（分けた子をもう一度分けるとき）。 入口は無く、 子は元の dir の下の
    足した `.py`

**照らすこと**（どれかに外れたら NG）:

  1. 定義: 元の上の段の文（関数・class・代入と、 if・try などのほかの文。 import・説明の文・`__all__`・import だけの
     if と try は除く）が、 子のどこか 1 つに同じ AST で 1 回だけある。 同じさは、 位置と説明の文（モジュールの段の字の
     文と、 class・関数の頭の字）を除いた `ast.dump` で比べ、 飾り（`@...`）は比べに入れる。 子に足した文（元に無い物）・
     入口に置いた中身（包みのとき）・元と違う `from __future__`（定義を置いた子）・`global` で書き換える名前が子の間で
     別れる所（書き換える
     関数と名前が別の子）も NG。 `global` で書き換える名前と、 試験が差し替える置き場の定数（元の上の段の代入で、
     ほかのファイルが基準か head で、 元か子を名指して `patch`・`setattr`・代入で差し替える名前）を、 子が元・入口・
     ほかの子から from で写す所も NG（写しは古くなり、 差し替えが届かない。 #1465 の 2.1: ほかの子は属性で読む）
  2. 出し直し: 元の上の段の名前（import で縛った名前も）のうち、 ほかのファイルが基準か head で読む物を、 入口が全部
     出す。 読む形は、 Python の `from <元> import <名前>`（相対・別名も）・`<元>.<名前>`（import の別名を辿る）・
     `patch.object(<元>, "<名前>")`・`setattr` などの呼び出しと、 字のファイル全部（字の中・文書・shell）の
     `<元>.<名前>`（元の点の名前の後ろの 2 つ以上の部分。 例 `web_utils.<元>.<名前>`）と `from <元> import <名前>`。
     入口が出す名前は、 入口の上の段で縛る名前（`from .子 import *` は子の公開の名前）。 入口が子から読む名前が子に
     無いのも NG（読む先が外のモジュールの `*` か `__getattr__` で名前を作るときは照らさない）。 包みのとき、 出す
     名前が子のモジュールの名前と同じなのも NG。 `python -m <元>` の字があるのに包みに `__main__.py` が無いときは
     知らせる（NG にしない。 `-m` で起こさないことを照らす試験の字や写した注釈にも当たるため、 ファイルを出して人が
     確かめる）。 元を消すときは、 head のほかのファイルが元を読む所が残るのが NG
  3. 基準の表（`scripts/ci/hardcode_baseline.json`。 形の照らしは正本の道具 `scripts/ci/hardcode_check.py` の
     `check_baseline` を道で読み込んで使い、 道具の振る舞いは変えない）: 規則ごとの数の和（長さの規則は行の数と長さの
     和）が基準と同じか少ない。 表の設定（packages・目安）が基準と同じ。 足した行に `reason` がある（#1465 の E の a）
  4. 変異の表（`scripts/ci/mutation_check.py` の `MUTATIONS`。 import せず字と括弧のデータとして読む）: 元を名指して
     いた行が、 head で説明・置換前・置換後・検査を変えずに 1 つだけあり、 対象ファイルが子で、 置換前が 1 回だけある
     （基準で 2 回以上あった行は、 基準の回数まで）。 置換前の初めの当たりが、 基準と同じ定義の中にある。 子の別名の
     属性で読む形に移した所（申告 `--via`）を名指す行は、 head の行の置換前・置換後に照らし 1 と同じ読み替え
     （`<子>.<名前>` → `<名前>`）を当てた字が元の行と同じなら「読み替えだけ」と数える（数を出す。 置換前の回数と当たりは
     head の行の字で照らす。 MirumeAI/.github#740）。 説明・検査の違いと、 読み替えで説明できない字の違いは NG。
     照らしを通った行（元を名指していた行。 元を残す形で元に残った行も）は、 置換後の字が読む名前が、 置換を当てた子で
     読めるかも照らし、 読めない名前があれば**知らせる**（NG にしない。 MirumeAI/.github#748）。 子の全体に置換を当て
     （変異の確かめと同じく初めの当たりに 1 回）、 `ast` で読んで、 置換後の所で読む名前（`x.y` は `x` だけ）のうち、
     置換前の所に出る名前・子の上の段で付く名前（`global` と、 head の中のモジュールからの `*` の import の名前も）・
     名前を読む所を囲む関数（入れ子なら外も。 lambda と内包も）の引数と中で付く名前・囲む class の本体で付く名前
     （本体で読むときだけ）・置換後の所で付く名前（関数の中の import・代入・内包の変数・`:=` など）・組み込みの
     どれでもない物を、 行の説明の頭・表の番（0 から）・対象ファイルと名前で出す。 置換を当てた子を解析できない行は
     「解析できない」と出す。 届かない所（`return` の後ろなど）の名前と、 狙いで前の名前を呼ぶ行も出る（直す要は
     無い）ので、 人が見る。 置換で消した名前を置換の外が読む形は見ない（置換後の字が読む名前だけを見る）

**申告**（Pull Request の本文に理由を書いて渡す。 渡した申告は記録の行に出て、 当たらなかった申告は NG）:

  ・`--changed <名前>`: 移す時に直した定義（例: `__file__` から作る道を 1 段深くした）。 子に同じ名前の文が 1 つだけ
    あれば、 書き換えを申告した物と読む
  ・`--copy <名前>`: 2 つ以上の子に同じ AST で置いてよい定義（例: `logger = logging.getLogger(__name__)`）
  ・`--via <子>.<名前>`: 子の中の `<子>.<名前>` の読みを `<名前>` と読み替えて比べる（例: 置き場の定数を 1 つの子に
    置き、 ほかの子が `<子>.<名前>` で読む形。 #1465 の 2.1）。 照らし 4 の変異の行の字にも同じ読み替えを当てる。 字では、
    識別子の境でだけ当て（ほかの名前の一部と、 点の後ろの `x.<子>.<名前>` は読み替えない）、 代入・`del`・`for`・
    `with … as` の先は読み替えない（照らし 1 と同じく読む所だけ）

**出すもの。** 照らしごとの OK・NG と数と、 NG と知らせの所（Repository の根からの道・定義の名前・変異の行の説明の頭）。
全部 OK のときだけ、 Pull Request の本文に写す記録の行（基準と head の commit・元の道・数・申告。 照らし 4 の知らせが
あれば、 その数も）を出す。 `--repo` の道と絶対の道は出さない。 定義の値（字・数）は出さない（名前の無い文は、 種類と
縛る名前と基準の行の番号で出す）。

終了コード: 0 = 全部 OK、 1 = NG がある、 2 = 照らせない（引数・git・読めない元と子・表の形）

**正本の検査は読まない**（`scripts/platform/` は `gate_record.CANON_NOT_READ`）。 試験は `test_split_move_check.py`
で、 この Repository の検査だけが流す。

このリポジトリは **Public**。 ここに顧客名・案件の値・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import ast
import builtins
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
#: この道具を置いた clone の根（記録の行に commit を出す）
CANONICAL = HERE.parents[1]


def _load(name: str):
    """この Repository の `scripts/ci/` の道具を道で読み込む（名前の import にしない。 `standard_metrics.py` と同じ形）。"""
    spec = importlib.util.spec_from_file_location(f"_{name}_for_split_move_check", HERE.parent / "ci" / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


#: 決め打ちの検査の正本の道具（基準の表の形の照らし `check_baseline` と規則の表を使う。 振る舞いは変えない）
HC = _load("hardcode_check")

#: 変異の表の道（Core の根から）と、 表の名前
MUTATION_TABLE = "scripts/ci/mutation_check.py"
MUTATION_NAME = "MUTATIONS"
#: 読む字のファイルの大きさの上限（これより大きいファイルは読まない）
TEXT_LIMIT = 4 << 20
#: 字として読まないファイルの末尾
BINARY_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico", ".npz",
                             ".npy", ".pt", ".pth", ".onnx", ".so", ".whl", ".zip", ".gz", ".tgz", ".xz", ".tar",
                             ".pdf", ".woff", ".woff2", ".ttf", ".otf", ".h5", ".pkl", ".bin", ".mp4", ".avi"})
#: git を待つ秒
GIT_TIMEOUT = 300
#: 記録の行の頭（Pull Request の本文に、 この行をそのまま写す）
RECORD_HEAD = "移しただけの照らし: OK"
#: 記録の行に出す、 この clone の道具のファイル（commit していない変更があれば、 そう書く）
TOOL_FILES = ("scripts/platform/split_move_check.py", "scripts/ci/hardcode_check.py")
#: 差し替えの呼び出し（呼ぶ物の最後の名前。 `patch`・`patch.object`・`patch.multiple`・`setattr`・`monkeypatch.setattr`）
PATCH_CALLS = frozenset({"patch", "object", "multiple", "setattr"})
#: 名前を字で渡して読む呼び出し（差し替えではない）
READ_CALLS = frozenset({"getattr", "hasattr", "delattr"})
LAYOUTS = {"package": "包み", "kept": "元を残す", "removed": "元を消す"}

_DEFS =(ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_IMPORTS = (ast.Import, ast.ImportFrom)
_TRY = tuple(t for t in (getattr(ast, "Try", None), getattr(ast, "TryStar", None)) if t)
_MATCH = getattr(ast, "Match", None)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class Stop(Exception):
    """照らせない（終了コード 2）。"""


# ------------------------------------------------------------------ git
def git_env() -> dict:
    """GIT_ で始まる変数を外した環境（受け継ぐと、 名指した Repository でなくほかの Repository を読む。 #292）。"""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git(root: Path, *args: str, data: "bytes | None" = None) -> bytes:
    try:
        p = subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], input=data, capture_output=True,
                           env=git_env(), timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        raise Stop("git を流せません") from None
    if p.returncode != 0:
        raise Stop(f"git の {args[0]} が通りません")
    return p.stdout


class Repo:
    """読むだけの git の Repository（中身は object の id で覚える）。"""

    def __init__(self, given: Path):
        if not given.is_dir():
            raise Stop("--repo に、 Core の clone か作業ツリーの置き場を渡してください")
        try:
            top = _git(given, "rev-parse", "--show-toplevel").decode("utf-8", "surrogateescape").strip()
        except Stop:
            raise Stop("--repo が git の作業ツリーではありません") from None
        if not top:
            raise Stop("--repo が git の作業ツリーではありません")
        self.root = Path(top)
        self._blobs: "dict[str, bytes]" = {}

    def commit(self, rev: str, what: str) -> str:
        if not rev or rev.startswith("-") or any(c.isspace() for c in rev):
            raise Stop(f"{what}の commit の書き方が違います")
        try:
            out = _git(self.root, "rev-parse", "--verify", "--quiet", rev + "^{commit}").decode("ascii", "replace")
        except Stop:
            raise Stop(f"{what}の commit を読めません") from None
        sha = out.strip()
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise Stop(f"{what}の commit を読めません")
        return sha

    def tree(self, sha: str) -> "dict[str, tuple[str, int]]":
        """commit の木のファイル（道 → (object の id, 大きさ)）。 リンクと submodule は入れない。"""
        out = _git(self.root, "ls-tree", "-r", "-l", "-z", "--full-tree", sha)
        files: "dict[str, tuple[str, int]]" = {}
        for rec in out.split(b"\0"):
            if not rec:
                continue
            meta, _, path = rec.partition(b"\t")
            parts = meta.split()
            if len(parts) != 4 or parts[1] != b"blob" or parts[0] == b"120000":
                continue
            files[path.decode("utf-8", "surrogateescape")] = (parts[2].decode("ascii"), int(parts[3]))
        return files

    def fetch(self, oids) -> None:
        """object の中身を 1 回の `git cat-file --batch` で読んで覚える。"""
        need = [o for o in dict.fromkeys(oids) if o not in self._blobs]
        if not need:
            return
        out = _git(self.root, "cat-file", "--batch", data=("\n".join(need) + "\n").encode("ascii"))
        pos = 0
        for oid in need:
            nl = out.find(b"\n", pos)
            head = out[pos:nl].split() if nl >= 0 else []
            if len(head) != 3 or head[1] != b"blob":
                raise Stop("git の中身を読めません")
            start = nl + 1
            size = int(head[2])
            self._blobs[oid] = out[start:start + size]
            pos = start + size + 1

    def text(self, oid: str) -> "str | None":
        data = self._blobs.get(oid)
        if data is None or b"\0" in data:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None


class Snap:
    """1 つの commit の木。"""

    def __init__(self, repo: Repo, sha: str):
        self.repo, self.sha = repo, sha
        self.files = repo.tree(sha)
        self.modules = {m: p for p in self.files for m in [module_name(p, self.files)] if m}

    def text(self, path: str) -> "str | None":
        ent = self.files.get(path)
        if ent is None:
            return None
        self.repo.fetch([ent[0]])
        return self.repo.text(ent[0])

    def tree(self, path: str, what: str) -> ast.Module:
        """Python のファイルの AST（読めないときは Stop）。 呼ぶたびに作り直す（比べる前に書き換えるため）。"""
        text = self.text(path)
        if text is None:
            raise Stop(f"{what}の {path} を UTF-8 の字として読めません")
        try:
            return ast.parse(text, filename=path)
        except (SyntaxError, ValueError):
            raise Stop(f"{what}の {path} を Python として読めません（この道具を流す Python の版も確かめる）") from None


# ------------------------------------------------------------------ モジュールの名前
def module_name(path: str, files) -> "str | None":
    """道のモジュールの点の名前（`__init__.py` のある dir をパッケージと読んで上へ辿る）。 `.py` でなければ None。"""
    if not path.endswith(".py"):
        return None
    parts = path[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
        dirs = list(parts)
    else:
        dirs = parts[:-1]
    i = len(dirs)
    while i > 0 and "/".join(dirs[:i]) + "/__init__.py" in files:
        i -= 1
    name = ".".join(parts[i:])
    return name if name and all(_NAME.fullmatch(x) for x in parts[i:]) else None


def package_of(path: str, files) -> str:
    """相対の import を解く時のパッケージ（`__init__.py` ならそのモジュール、 ほかは親）。"""
    mod = module_name(path, files) or ""
    return mod if path.endswith("/__init__.py") or path == "__init__.py" else mod.rpartition(".")[0]


def resolve(pkg: str, level: int, mod: "str | None") -> "str | None":
    """`from <点> <mod> import` の先の点の名前（解けなければ None）。"""
    if level == 0:
        return mod or None
    parts = pkg.split(".") if pkg else []
    if level - 1 > len(parts):
        return None
    base = parts[:len(parts) - (level - 1)]
    out = ".".join(base + ([mod] if mod else []))
    return out or None


# ------------------------------------------------------------------ 文と名前
def _doc(st: ast.AST) -> bool:
    return isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str)


def _stmts_of(st: ast.stmt) -> "list[ast.stmt]":
    """if・try・with・for・while・match の中の文（関数と class の中は入れない）。"""
    out: "list[ast.stmt]" = []
    for field in ("body", "orelse", "finalbody"):
        out += getattr(st, field, None) or []
    for h in getattr(st, "handlers", None) or []:
        out += h.body
    if _MATCH is not None and isinstance(st, _MATCH):
        for c in st.cases:
            out += c.body
    return out


def _import_only(st: ast.stmt) -> bool:
    """import と pass だけの if・try（`if TYPE_CHECKING:` など）。"""
    if not isinstance(st, (ast.If, *_TRY)):
        return False
    inner = _stmts_of(st)
    return bool(inner) and all(isinstance(s, (*_IMPORTS, ast.Pass)) or _import_only(s) for s in inner)


def _all_assign(st: ast.stmt) -> bool:
    targets = st.targets if isinstance(st, ast.Assign) else \
        [st.target] if isinstance(st, (ast.AnnAssign, ast.AugAssign)) else []
    return any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets)


def is_unit(st: ast.stmt) -> bool:
    """照らす上の段の文か（import・説明の文・`__all__`・import だけの if と try は除く）。"""
    return not (isinstance(st, _IMPORTS) or _doc(st) or _import_only(st) or _all_assign(st))


def units(tree: ast.Module) -> "list[ast.stmt]":
    return [st for st in tree.body if is_unit(st)]


def _store_names(t: ast.AST) -> "set[str]":
    if isinstance(t, ast.Name):
        return {t.id}
    if isinstance(t, (ast.Tuple, ast.List)):
        return set().union(*[_store_names(e) for e in t.elts]) if t.elts else set()
    if isinstance(t, ast.Starred):
        return _store_names(t.value)
    return set()


def bound_names(stmts, imports: bool = True) -> "set[str]":
    """文の並びがモジュールの段で縛る名前（関数と class の中は入れない）。 imports=False なら import で縛る名前を除く。"""
    out: "set[str]" = set()
    for st in stmts:
        if isinstance(st, _DEFS):
            out.add(st.name)
        elif isinstance(st, ast.Assign):
            for t in st.targets:
                out |= _store_names(t)
        elif isinstance(st, (ast.AnnAssign, ast.AugAssign)):
            out |= _store_names(st.target)
        elif isinstance(st, ast.Import):
            if imports:
                out |= {a.asname or a.name.split(".")[0] for a in st.names}
        elif isinstance(st, ast.ImportFrom):
            if imports:
                out |= {a.asname or a.name for a in st.names if a.name != "*"}
        else:
            if isinstance(st, (ast.For, ast.AsyncFor)):
                out |= _store_names(st.target)
            if isinstance(st, (ast.With, ast.AsyncWith)):
                for it in st.items:
                    if it.optional_vars is not None:
                        out |= _store_names(it.optional_vars)
            for h in getattr(st, "handlers", None) or []:
                if h.name:
                    out.add(h.name)
            out |= bound_names(_stmts_of(st), imports)
    return out


def _target_text(t: ast.AST) -> str:
    if isinstance(t, ast.Name):
        return t.id
    if isinstance(t, (ast.Tuple, ast.List)):
        return ", ".join(_target_text(e) for e in t.elts)
    if isinstance(t, ast.Starred):
        return "*" + _target_text(t.value)
    if isinstance(t, ast.Attribute):
        return _target_text(t.value) + "." + t.attr
    if isinstance(t, ast.Subscript):
        return _target_text(t.value) + "[…]"
    return "…"


def _callee(f: ast.AST) -> str:
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return _callee(f.value) + "." + f.attr
    if isinstance(f, ast.Call):
        return _callee(f.func) + "()"
    return "…"


def _main_guard(st: ast.stmt) -> bool:
    t = getattr(st, "test", None)
    return isinstance(st, ast.If) and isinstance(t, ast.Compare) and isinstance(t.left, ast.Name) \
        and t.left.id == "__name__" and len(t.comparators) == 1 and isinstance(t.comparators[0], ast.Constant) \
        and t.comparators[0].value == "__main__"


def key_of(st: ast.stmt) -> str:
    """文の名前（定義と代入は縛る名前。 ほかの文は種類と縛る名前。 字と数の値は入れない）。"""
    if isinstance(st, _DEFS):
        return st.name
    if isinstance(st, ast.Assign):
        return " = ".join(_target_text(t) for t in st.targets)
    if isinstance(st, ast.AnnAssign):
        return _target_text(st.target)
    if isinstance(st, ast.AugAssign):
        return f"{_target_text(st.target)} {type(st.op).__name__}="
    if _main_guard(st):
        return "if __name__ == '__main__'"
    if isinstance(st, ast.Expr):
        v = st.value.value if isinstance(st.value, (ast.Await, ast.YieldFrom)) else st.value
        return f"式 {_callee(v.func)}(…)" if isinstance(v, ast.Call) else "式"
    names = sorted(bound_names([st]))
    kind = type(st).__name__.lower()
    return f"{kind} 文（{', '.join(names)}）" if names else f"{kind} 文"


def _named(st: ast.stmt) -> bool:
    return isinstance(st, (*_DEFS, ast.Assign, ast.AnnAssign, ast.AugAssign))


def label_of(st: ast.stmt, where: str = "") -> str:
    """出力に出す文の名前（名前の無い文は行の番号を足す）。"""
    k = key_of(st)
    return k if _named(st) or _main_guard(st) else f"{k}（{where}{st.lineno} 行目）"


def strip_docs(tree: ast.AST) -> None:
    """class と関数の頭の説明の文を外す（比べに入れない）。"""
    for node in ast.walk(tree):
        if isinstance(node, _DEFS) and node.body and _doc(node.body[0]):
            node.body = node.body[1:] or [ast.Pass()]


class Via(ast.NodeTransformer):
    """`<子>.<名前>` の読みを `<名前>` と読み替える（申告 `--via`）。"""

    def __init__(self, pairs: "set[tuple[str, str]]"):
        self.pairs = pairs
        self.used: "Counter[tuple[str, str]]" = Counter()

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        pair = (node.value.id, node.attr) if isinstance(node.value, ast.Name) else None
        if pair in self.pairs and isinstance(node.ctx, ast.Load):
            self.used[pair] += 1
            return ast.copy_location(ast.Name(id=node.attr, ctx=ast.Load()), node)
        return node


#: 読み替えない、 代入の先（`=` と `+=` などの後ろ。 `==`・`<=`・`>=`・`!=` は読む所）
_STORE_AFTER = re.compile(r"\s*(?:\*\*|//|>>|<<|[-+*/%@&|^])?=(?!=)")
#: 読み替えない、 del・for・with の as の先
_STORE_BEFORE = re.compile(r"\b(?:del|for|as)\s+$")


def via_text(text: str, pairs: "set[tuple[str, str]]") -> "tuple[str, int]":
    """字の中の `<子>.<名前>` の読みを `<名前>` と読み替えた字と、 読み替えた数（申告 `--via`。 照らし 4 の変異の行の字）。

    照らし 1 の `Via` と同じく読む所だけを読み替える。 字の境（識別子の境）でだけ当て、 前が識別子の字か点
    （`x_子.名前`・`a.子.名前`）・後ろが識別子の字（`子.名前2`）の所は、 ほかの名前の一部なので読み替えない。
    代入・`del`・`for`・`with … as` の先（`子.名前 = …`・`子.名前 += …`）も読み替えない（`子.名前.属性 = …` と
    `子.名前[…] = …` の `子.名前` は読む所なので読み替える）。
    """
    if not pairs or not text:
        return text, 0
    pat = re.compile(r"(?<![\w.])(" + "|".join(re.escape(f"{m}.{n}") for m, n in sorted(pairs)) + r")(?!\w)")
    count = 0

    def one(m: "re.Match[str]") -> str:
        nonlocal count
        if _STORE_AFTER.match(text, m.end()) or _STORE_BEFORE.search(text, 0, m.start()):
            return m.group(0)
        count += 1
        return m.group(1).partition(".")[2]

    return pat.sub(one, text), count


def dump(st: ast.AST) -> str:
    return ast.dump(st, include_attributes=False)


def futures(tree: ast.Module) -> "frozenset[str]":
    return frozenset(a.name for st in tree.body if isinstance(st, ast.ImportFrom) and st.module == "__future__"
                     and st.level == 0 for a in st.names)


def global_names(tree: ast.AST) -> "set[str]":
    return {n for node in ast.walk(tree) if isinstance(node, ast.Global) for n in node.names}


def _short(s: str, n: int = 40) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _list(items, n: int = 12) -> str:
    items = list(items)
    return "、".join(items[:n]) + (f" ほか {len(items) - n}" if len(items) > n else "")


# ------------------------------------------------------------------ 外が読む名前
class Refs:
    """元のモジュールを読む所。"""

    def __init__(self) -> None:
        self.names: "dict[str, str]" = {}      # 名前 → 初めに見たファイル
        self.patched: "set[str]" = set()       # 差し替える名前
        self.star = False                      # `from <元> import *`
        self.main: "set[str]" = set()          # `python -m <元>` で起こすファイル
        self.files: "set[str]" = set()         # 元を読むファイル
        self.unreadable = 0                    # 読めなかった .py

    def add(self, name: str, path: str) -> None:
        if _NAME.fullmatch(name):
            self.names.setdefault(name, path)
        self.files.add(path)

    def merge(self, other: "Refs") -> None:
        for k, v in other.names.items():
            self.names.setdefault(k, v)
        self.patched |= other.patched
        self.star = self.star or other.star
        self.main |= other.main
        self.files |= other.files
        self.unreadable += other.unreadable


def text_patterns(mod: str) -> "tuple[re.Pattern, re.Pattern, re.Pattern]":
    parts = mod.split(".")
    alts = [".".join(parts[i:]) for i in range(len(parts) - 1)] if len(parts) > 1 else [mod]
    dot = re.compile(r"(?<![\w.])(?:" + "|".join(re.escape(a) for a in alts) + r")\.([A-Za-z_]\w*)")
    item = r"[A-Za-z_]\w*(?:\s+as\s+[A-Za-z_]\w*)?"
    frm = re.compile(r"\bfrom\s+" + re.escape(mod) + r"\s+import\s+\(?\s*(" + item + r"(?:\s*,\s*" + item + r")*)")
    main = re.compile(r"-m\s+" + re.escape(mod) + r"(?![\w.])|[\"']-m[\"']\s*,\s*[\"']" + re.escape(mod) + r"[\"']")
    return dot, frm, main


def text_refs(text: str, path: str, pats, refs: Refs) -> None:
    dot, frm, main = pats
    for m in dot.finditer(text):
        refs.add(m.group(1), path)
    for m in frm.finditer(text):
        for item in m.group(1).split(","):
            refs.add(item.split()[0], path)
    if main.search(text):
        refs.main.add(path)
        refs.files.add(path)


def _last(f: ast.AST) -> str:
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def py_refs(tree: ast.Module, path: str, pkg: str, mod: str, refs: Refs) -> None:
    """Python のファイルが元を読む所（import の別名を辿る。 関数の中の import も同じ表に入れる）。"""
    parent, _, leaf = mod.rpartition(".")
    aliases: "dict[str, set[str]]" = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    aliases.setdefault(a.asname, set()).add(a.name)
                else:
                    top = a.name.split(".")[0]
                    aliases.setdefault(top, set()).add(top)
                if a.name == mod:
                    refs.files.add(path)
        elif isinstance(node, ast.ImportFrom):
            src = resolve(pkg, node.level, node.module)
            if src is None:
                continue
            for a in node.names:
                if a.name == "*":
                    if src == mod:
                        refs.star = True
                        refs.files.add(path)
                    continue
                aliases.setdefault(a.asname or a.name, set()).add(f"{src}.{a.name}")
                if src == mod:
                    refs.add(a.name, path)
                elif src == parent and a.name == leaf:
                    refs.files.add(path)

    def fulls(node: ast.AST) -> "list[str]":
        attrs = []
        while isinstance(node, ast.Attribute):
            attrs.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return []
        tail = ".".join(reversed(attrs))
        return [t + ("." + tail if tail else "") for t in aliases.get(node.id, ())]

    head = mod + "."

    def patch(rest: "list[str]") -> None:
        """差し替える名前（元の名前 `<元>.<名前>` と、 子の名前 `<元>.<子>.<名前>`）。"""
        if len(rest) <= 2:
            refs.patched.add(rest[-1])

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            for full in fulls(node):
                if full.startswith(head):
                    rest = full[len(head):].split(".")
                    refs.add(rest[0], path)
                    if isinstance(node.ctx, ast.Store):
                        patch(rest)
        elif isinstance(node, ast.Call) and node.args:
            fname = _last(node.func)
            if fname not in PATCH_CALLS and fname not in READ_CALLS:
                continue
            first = node.args[0]
            # 差し替えの先のモジュール: 元（読む名前でもある）か、 元の子
            on = [f[len(mod):].lstrip(".") for f in fulls(first) if f == mod or f.startswith(head)]
            names = [node.args[1].value] if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) \
                and isinstance(node.args[1].value, str) else []
            if fname == "multiple":
                names += [kw.arg for kw in node.keywords if kw.arg]
            for sub in on:
                for n in names:
                    if not sub:
                        refs.add(n, path)
                    if fname in PATCH_CALLS:
                        patch(([sub] if sub else []) + [n])
            if fname in ("patch", "setattr") and isinstance(first, ast.Constant) and isinstance(first.value, str) \
                    and first.value.startswith(head):
                rest = first.value[len(head):].split(".")
                refs.add(rest[0], path)
                patch(rest)


def scan(snap: Snap, exclude: "set[str]", mod: str) -> Refs:
    """commit の木の字のファイル全部から、 元を読む所を集める（exclude の道は読まない）。"""
    refs = Refs()
    leaf = mod.rpartition(".")[2]
    pats = text_patterns(mod)
    paths = [p for p, (_, size) in sorted(snap.files.items())
             if p not in exclude and size <= TEXT_LIMIT and PurePosixPath(p).suffix.lower() not in BINARY_SUFFIXES]
    snap.repo.fetch(snap.files[p][0] for p in paths)
    for p in paths:
        text = snap.repo.text(snap.files[p][0])
        if text is None or leaf not in text:
            continue
        text_refs(text, p, pats, refs)
        if p.endswith(".py"):
            try:
                tree = ast.parse(text, filename=p)
            except (SyntaxError, ValueError):
                refs.unreadable += 1
                continue
            py_refs(tree, p, package_of(p, snap.files), mod, refs)
    return refs


# ------------------------------------------------------------------ 結果
class Part:
    """照らしの 1 つの結果。"""

    def __init__(self, title: str):
        self.title = title
        self.summary = ""
        self.problems: "list[str]" = []
        self.notes: "list[str]" = []

    @property
    def ok(self) -> bool:
        return not self.problems

    def render(self, n: int) -> "list[str]":
        out = [f"{n}. {self.title}: {'OK' if self.ok else 'NG'} — {self.summary}"]
        out += [f"   NG: {p}" for p in self.problems]
        out += [f"   知らせ: {x}" for x in self.notes]
        return out


class Layout:
    """元のモジュールが head でどうなったか。"""

    def __init__(self, base: Snap, head: Snap, path: str):
        self.path = path
        self.stem = path[:-3]
        init = self.stem + "/__init__.py"
        added = sorted(p for p in head.files if p not in base.files and p.endswith(".py"))
        if path in head.files and init in head.files:
            raise Stop("元の道と、 同じ名前の包みの入口が head の両方にあります（読み込みで包みが勝つので、 どちらかにする）")
        if init in head.files:
            self.kind, self.entry = "package", init
            self.children = [p for p in added if p.startswith(self.stem + "/") and p != init]
        else:
            self.kind = "kept" if path in head.files else "removed"
            self.entry = path if self.kind == "kept" else None
            parent = path.rpartition("/")[0]
            pre = parent + "/" if parent else ""
            self.children = ([path] if self.kind == "kept" else []) + \
                [p for p in added if p.startswith(pre) and p != path]
        #: 定義を探す所（包みは入口も入れる。 入口の中身は別に NG にする）
        self.locations = ([self.entry] if self.kind == "package" else []) + self.children
        if not self.locations:
            raise Stop("head に、 元から移した先（子）が見つかりません（子は、 基準に無く head で足した .py）")

    @property
    def label(self) -> str:
        n = len(self.children) - (1 if self.kind == "kept" else 0)
        return f"{LAYOUTS[self.kind]}・子 {n}"


# ------------------------------------------------------------------ 1. 定義
def check_definitions(base_tree: ast.Module, loc_trees: "dict[str, ast.Module]", lay: Layout, head: Snap,
                      mod: str, refs: Refs, changed: "set[str]", copies: "set[str]",
                      via: "set[tuple[str, str]]") -> "tuple[Part, dict]":
    part = Part("定義")
    strip_docs(base_tree)
    base_units = units(base_tree)
    tr = Via(via)
    head_units: "list[tuple[str, ast.stmt]]" = []
    for p, t in loc_trees.items():
        strip_docs(t)
        tr.visit(t)
        head_units += [(p, st) for st in units(t)]
    bc = Counter(dump(st) for st in base_units)
    hc = Counter(dump(st) for _, st in head_units)
    where: "dict[str, list[str]]" = {}
    for p, st in head_units:
        where.setdefault(dump(st), []).append(p)
    used_copy: "set[str]" = set()
    unmatched_base: "list[ast.stmt]" = []
    seen: "set[str]" = set()
    same = 0
    for st in base_units:
        d = dump(st)
        if d in seen:
            continue
        seen.add(d)
        k = key_of(st)
        if hc[d] == bc[d]:
            same += bc[d]
        elif hc[d] > bc[d]:
            if k in copies:
                used_copy.add(k)
                same += bc[d]
            else:
                part.problems.append(f"重ね: {label_of(st, '基準の ')} が子に {hc[d]} 回（{_list(sorted(set(where[d])), 4)}）")
        else:
            same += hc[d]
            unmatched_base += [st] * (bc[d] - hc[d])
    extra = [(p, st) for p, st in head_units if dump(st) not in bc]
    declared: "list[str]" = []
    for st in unmatched_base:
        k = key_of(st)
        cand = [(p, h) for p, h in extra if key_of(h) == k]
        for c in cand:
            extra.remove(c)
        if len(cand) == 1 and k in changed:
            declared.append(k)
        elif len(cand) == 1:
            part.problems.append(f"書き換え: {label_of(st, '基準の ')}（{cand[0][0]}。 直したなら --changed で申告する）")
        elif cand:
            part.problems.append(f"書き換えて重ね: {label_of(st, '基準の ')} が子に {len(cand)} 回")
        else:
            part.problems.append(f"取りこぼし: {label_of(st, '基準の ')}（子のどこにも無い）")
    for p, st in extra:
        part.problems.append(f"足した物: {p} の {label_of(st)}（元に無い文。 移すだけの分けでは足さない）")
    for k in sorted(changed - set(declared)):
        part.problems.append(f"申告した書き換えが当たらない: --changed {k}")
    for k in sorted(copies - used_copy):
        part.problems.append(f"申告した写しが当たらない: --copy {k}")
    for m, n in sorted(via - set(tr.used)):
        part.problems.append(f"申告した読み替えが当たらない: --via {m}.{n}")
    if lay.kind == "package":
        for st in units(loc_trees[lay.entry]):
            part.problems.append(f"入口に中身: {label_of(st)}（入口は出し直しだけ。 中身は子へ）")
    fut = futures(base_tree)
    for p in lay.children:
        if units(loc_trees[p]) and futures(loc_trees[p]) != fut:
            part.problems.append(f"from __future__ が元と違う: {p}（定義を置いた子で、 注釈の読み方が変わる）")
    # global で書き換える名前と、 試験が差し替える置き場の定数
    base_defined = bound_names(base_tree.body, imports=False)
    base_assigned = {n for st in base_tree.body if isinstance(st, (ast.Assign, ast.AnnAssign, ast.AugAssign))
                     for n in bound_names([st])}
    rebound = global_names(base_tree) & base_defined
    guarded = rebound | (refs.patched & base_assigned)
    loc_mods = {head.modules.get(p) or module_name(p, head.files) for p in lay.locations} | {mod}
    for p in lay.children:
        t = loc_trees[p]
        mine = bound_names(t.body, imports=False)
        for n in sorted((global_names(t) & base_defined) - mine):
            part.problems.append(f"global の名前が別の子にある: {p} が {n} を global で書き換える（書き換えは、 名前を"
                                 "置いた子に届かない）")
        pkg = package_of(p, head.files)
        own = module_name(p, head.files)
        for node in ast.walk(t):
            if isinstance(node, ast.ImportFrom):
                src = resolve(pkg, node.level, node.module)
                if src is None or src == own or src not in loc_mods:
                    continue
                for a in node.names:
                    if a.name in guarded:
                        why = "global で書き換える" if a.name in rebound else "試験が差し替える"
                        part.problems.append(f"子の間で写す: {p} が {a.name} を from で写す（{why}名前。 写しは古くなる"
                                             "ので、 置いた子を属性で読む）")
    part.problems = list(dict.fromkeys(part.problems))
    extras = []
    if declared:
        extras.append(f"申告の書き換え {len(declared)}")
    if used_copy:
        extras.append(f"写しを許した {len(used_copy)}")
    if via:
        extras.append(f"読み替え {sum(tr.used.values())} か所")
    part.summary = (f"元の上の段の文 {len(base_units)}（同じ AST で子に 1 回だけ {same}"
                    + ("・" + "・".join(extras) if extras else "") + "）")
    info = {"units": len(base_units), "changed": sorted(declared), "copy": sorted(used_copy),
            "via": sorted(f"{m}.{n}" for m, n in tr.used)}
    return part, info


# ------------------------------------------------------------------ 2. 出し直し
def public_names(tree: ast.Module) -> "set[str]":
    """`from x import *` で出る名前（`__all__` が字の並びならそれ、 ほかは _ で始まらない名前）。"""
    for st in tree.body:
        if isinstance(st, ast.Assign) and _all_assign(st):
            try:
                v = ast.literal_eval(st.value)
            except (ValueError, TypeError, SyntaxError):
                break
            if isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v):
                return set(v)
    return {n for n in bound_names(tree.body) if not n.startswith("_")}


def entry_exports(head: Snap, entry: str) -> "tuple[set[str], list[str]]":
    """入口が出す名前と、 入口が読む先に名前が無い所。"""
    tree = head.tree(entry, "head ")
    names = bound_names(tree.body)
    problems: "list[str]" = []
    pkg = package_of(entry, head.files)

    def walk(stmts):
        for st in stmts:
            if isinstance(st, ast.ImportFrom):
                yield st
            elif not isinstance(st, _DEFS):
                yield from walk(_stmts_of(st))

    for st in walk(tree.body):
        src = resolve(pkg, st.level, st.module)
        path = head.modules.get(src or "")
        if path is None:
            continue
        sub = head.tree(path, "head ")
        # 縛る名前と、 包みなら子のモジュール（`from . import 子` で読める）
        have = bound_names(sub.body) | {m.rpartition(".")[2] for m in head.modules if m.rpartition(".")[0] == src}
        known = "__getattr__" not in have
        for s2 in walk(sub.body):
            if any(a.name == "*" for a in s2.names):
                star = head.modules.get(resolve(package_of(path, head.files), s2.level, s2.module) or "")
                if star is None:
                    known = False          # 外のモジュールの * は読めない
                else:
                    have |= public_names(head.tree(star, "head "))
        for a in st.names:
            if a.name == "*":
                names |= public_names(sub)
            elif known and a.name not in have:
                problems.append(f"入口が読む先に名前が無い: {a.name}（from {src}）")
    return names, problems


def check_exports(head: Snap, base_tree: ast.Module, lay: Layout, mod: str,
                  refs_base: Refs, refs_head: Refs) -> "tuple[Part, dict]":
    part = Part("出し直し")
    if lay.kind == "removed":
        files = sorted(refs_head.files)
        if files:
            part.problems.append(f"元を消したのに、 head のほかのファイルが元を読む: {_list(files, 6)}")
        part.summary = f"元を消す形（入口なし）。 head で元を読むファイル {len(files)}"
        return part, {"exports": 0}
    refs = Refs()
    refs.merge(refs_base)
    refs.merge(refs_head)
    base_names = bound_names(base_tree.body)
    need = {n: p for n, p in refs.names.items() if n in base_names}
    if refs.star:
        for n in public_names(base_tree):
            need.setdefault(n, "from * の import")
    have, problems = entry_exports(head, lay.entry)
    part.problems += problems
    missing = sorted(n for n in need if n not in have)
    for n in missing:
        part.problems.append(f"出し直していない: {n}（{need[n]} などが読む）")
    if lay.kind == "package":
        stem = lay.stem + "/"
        kids = {p[len(stem):-3].split("/")[0] for p in head.files
                if p.startswith(stem) and p.endswith(".py") and p != lay.entry
                and (p[len(stem):].count("/") == 0 or p.endswith("/__init__.py"))}
        for n in sorted(set(need) & kids):
            part.problems.append(f"子のモジュールと同じ名前: {n}（{mod}.{n} が出し直した物か子のモジュールかが、"
                                 "読み込みの順で変わりうる。 子の名前を変える）")
        if refs.main and stem + "__main__.py" not in head.files:
            # 知らせにとどめる（`-m` で起こさないことを照らす試験の字や、 写した注釈にも当たるため）
            part.notes.append(f"python -m {mod} の字があるファイルが {len(refs.main)}（{_list(sorted(refs.main), 4)}）。"
                              " 包みに __main__.py が無いので、 本当に -m で起こす所なら元を残す形にする")
    if refs.unreadable:
        part.notes.append(f"Python として読めず、 字だけで読んだ .py が {refs.unreadable}")
    part.summary = (f"外が読む名前 {len(need)}（読むファイル {len(refs.files)}）・入口が出す {len(set(need) - set(missing))}"
                    + (f"・python -m で起こすファイル {len(refs.main)}" if refs.main else ""))
    return part, {"exports": len(need)}


# ------------------------------------------------------------------ 3. 基準の表
def _baseline(snap: Snap, what: str) -> "dict | None":
    if HC.BASELINE not in snap.files:
        return None
    text = snap.text(HC.BASELINE)
    try:
        data = json.loads(text or "")
        return HC.check_baseline(data)
    except (ValueError, HC.CannotCount) as e:
        raise Stop(f"{what}の基準の表（{HC.BASELINE}）を読めません（{e if isinstance(e, HC.CannotCount) else '形'}）") \
            from None


def sums(table: dict) -> "dict[str, tuple[int, int]]":
    """規則 → (行の数, 数か長さの和)。"""
    out = {r: (0, 0) for r in HC.TABLE_RULES}
    for (_, _, rule), e in table["entries"].items():
        m = "length" if rule in HC.LENGTH_RULES else "count"
        rows, total = out[rule]
        out[rule] = (rows + 1, total + e[m])
    return out


def check_baseline(base: Snap, head: Snap) -> "tuple[Part, dict]":
    part = Part("基準の表")
    a, b = _baseline(base, "基準"), _baseline(head, "head ")
    if a is None and b is None:
        part.summary = f"{HC.BASELINE} が基準にも head にも無い（照らす表なし）"
        return part, {"baseline": "表なし"}
    if a is None or b is None:
        part.problems.append(f"{HC.BASELINE} が{'基準' if a is None else ' head'} に無い（分けの PR で表を足す・消すことはしない）")
        part.summary = "表の有る無しが違う"
        return part, {}
    for k in ("packages", "function_lines", "module_lines"):
        if a[k] != b[k]:
            part.problems.append(f"表の設定 {k} が基準と違う（分けの PR で設定を変えない）")
    sa, sb = sums(a), sums(b)
    cells = []
    for rule in HC.TABLE_RULES:
        (ra, ta), (rb, tb) = sa[rule], sb[rule]
        if rule in HC.LENGTH_RULES:
            cells.append(f"{rule} {ra}→{rb} 行・長さ {ta:,}→{tb:,}")
            if rb > ra:
                part.problems.append(f"{rule} の行が増えた（{ra}→{rb}）")
            if tb > ta:
                part.problems.append(f"{rule} の長さの和が増えた（{ta:,}→{tb:,}）")
        else:
            cells.append(f"{rule} 数 {ta}→{tb}")
            if tb > ta:
                part.problems.append(f"{rule} の数の和が増えた（{ta}→{tb}）")
    added = sorted(set(b["entries"]) - set(a["entries"]))
    gone = set(a["entries"]) - set(b["entries"])
    for key in added:
        if not b["entries"][key].get("reason"):
            part.problems.append(f"足した行に理由（reason）が無い: {key[0]} の {key[1]}（{key[2]}）")
    if a["method"] != b["method"]:
        part.notes.append(f"表の数え方の版が違う（{a['method']}→{b['method']}）")
    part.summary = "・".join(cells) + f"（足した行 {len(added)}・消した行 {len(gone)}）"
    return part, {"baseline": f"増えない（足した行 {len(added)}・消した行 {len(gone)}）"}


# ------------------------------------------------------------------ 4. 変異の表（置換後が読む名前。 #748）
#: 縛らずに読める名前（この道具を流す Python の組み込みと、 モジュール・class の中で縛らずに読める名前）
FREE_NAMES = frozenset(dir(builtins)) | frozenset({"__file__", "__path__", "__cached__", "__builtins__",
                                                   "__annotations__", "__class__"})
#: 名前を縛る囲み（関数・lambda・内包と、 class の本体）
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.ListComp, ast.SetComp, ast.DictComp,
           ast.GeneratorExp)


def _line_starts(text: str) -> "list[int]":
    """行の頭の UTF-8 のバイトの位置（ast の列はバイトで数える）。"""
    out, n = [0], 0
    for line in text.split("\n")[:-1]:
        n += len(line.encode("utf-8")) + 1
        out.append(n)
    return out


def _span(starts: "list[int]", node: ast.AST) -> "tuple[int, int]":
    """節の初めと終わりのバイトの位置（飾り〔`@...`〕のある定義は飾りから）。"""
    first = min([node] + list(getattr(node, "decorator_list", [])), key=lambda d: (d.lineno, d.col_offset))
    end_line = getattr(node, "end_lineno", None) or node.lineno
    end_col = getattr(node, "end_col_offset", None)
    return (starts[first.lineno - 1] + first.col_offset,
            starts[end_line - 1] + (end_col if end_col is not None else node.col_offset))


def _binds(node: ast.AST) -> "set[str]":
    """1 つの節が縛る名前（代入・del・for・with の先と :=・引数・def と class・import・except の as・global と
    nonlocal・match の捕え・型の引数）。"""
    if isinstance(node, ast.Name):
        return {node.id} if isinstance(node.ctx, (ast.Store, ast.Del)) else set()
    if isinstance(node, ast.arg):
        return {node.arg}
    if isinstance(node, _DEFS):
        return {node.name}
    if isinstance(node, ast.Import):
        return {a.asname or a.name.split(".")[0] for a in node.names}
    if isinstance(node, ast.ImportFrom):
        return {a.asname or a.name for a in node.names if a.name != "*"}
    if isinstance(node, ast.ExceptHandler):
        return {node.name} if node.name else set()
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return set(node.names)
    kind = type(node).__name__
    if kind in ("MatchAs", "MatchStar", "TypeVar", "ParamSpec", "TypeVarTuple") and node.name:
        return {node.name}
    if kind == "MatchMapping" and node.rest:
        return {node.rest}
    return set()


def _over(tree: ast.Module, starts: "list[int]", lo: int, hi: int) -> "list[ast.stmt]":
    """バイトの位置の [lo, hi) に掛かる上の段の文。"""
    return [st for st in tree.body for a, b in [_span(starts, st)] if b >= lo and a < hi]


def _in_span(stmts: "list[ast.stmt]", starts: "list[int]", lo: int, hi: int) -> "list[ast.AST]":
    """文の並びの中で、 バイトの位置が [lo, hi) で始まる節。"""
    return [n for st in stmts for n in ast.walk(st) if hasattr(n, "lineno") and lo <= _span(starts, n)[0] < hi]


def _star_names(head: "Snap", path: str, tree: ast.Module) -> "tuple[set[str], bool]":
    """子の上の段の `from x import *` で付く名前と、 読めない（head に無いモジュールの）`*` があるか。"""
    names: "set[str]" = set()
    unknown = False
    for st in tree.body:
        if isinstance(st, ast.ImportFrom) and any(a.name == "*" for a in st.names):
            src = head.modules.get(resolve(package_of(path, head.files), st.level, st.module) or "")
            if src is None:
                unknown = True
            else:
                names |= public_names(head.tree(src, "head "))
    return names, unknown


def unread_names(text: str, tree: ast.Module, before: str, after: str,
                 module_extra: "frozenset[str] | set[str]" = frozenset()) -> "list[str] | None":
    """変異の行の置換後の字が読む名前のうち、 置換を当てた子で読めない物（当てた子を解析できなければ None）。

    子の全体の字に置換を当て（変異の確かめと同じく初めの当たりに 1 回）、 `ast` で読む。 置換後の所で読む名前
    （`ast.Name` の読み。 `x.y` は `x` だけ）のうち、 次のどれでもない物を返す: 置換前の所（当てる前の子）に出る名前・
    子の上の段で付く名前（`global` の名前と module_extra も）・名前を読む所を囲む関数（入れ子なら外も。 lambda と
    内包も）の引数と中で付く名前・囲む class の本体で付く名前（class の本体で読むときだけ）・置換後の所で付く名前・
    組み込み。 届かない所（`return` の後ろ）の名前も字のとおり出す（知らせにとどめ、 人が見る）。
    """
    pos = text.find(before)
    if pos < 0 or not after or not re.search(r"[^\W\d]", after):
        return []
    new = text[:pos] + after + text[pos + len(before):]
    try:
        mtree = ast.parse(new)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    lo = len(text[:pos].encode("utf-8"))
    s0, s1 = _line_starts(text), _line_starts(new)
    b_hi, a_hi = lo + len(before.encode("utf-8")), lo + len(after.encode("utf-8"))
    seen: "set[str]" = set()
    for n in _in_span(_over(tree, s0, lo, b_hi), s0, lo, b_hi):
        seen |= _binds(n) | ({n.id} if isinstance(n, ast.Name) else set())
    near = _over(mtree, s1, lo, a_hi)
    region = _in_span(near, s1, lo, a_hi)
    # 上の段で付く名前（`global` で付ける名前は、 当てる前の子の全体から。 置換後の所の global は下の region で拾う）
    known = seen | FREE_NAMES | bound_names(mtree.body) | global_names(tree) | set(module_extra)
    for n in region:
        known |= _binds(n)
    scopes = [(*_span(s1, s), s) for st in near for s in ast.walk(st) if isinstance(s, _SCOPES)]
    inner: "dict[int, set[str]]" = {}
    out: "set[str]" = set()
    for n in region:
        if not (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)) or n.id in known:
            continue
        at = _span(s1, n)[0]
        around = sorted((s for s in scopes if s[0] <= at < s[1]), key=lambda s: s[0])
        names: "set[str]" = set()
        for i, (_, _, s) in enumerate(around):
            if isinstance(s, ast.ClassDef):
                if i == len(around) - 1:            # class の本体の名前は、 本体で読むときだけ読める
                    names |= bound_names(s.body)
                continue
            if id(s) not in inner:
                inner[id(s)] = set().union(*(_binds(x) for x in ast.walk(s)))
            names |= inner[id(s)]
        if n.id not in names:
            out.add(n.id)
    return sorted(out)


def read_mutations(snap: Snap, what: str) -> "list[tuple] | None":
    """変異の表の行（無ければ None）。 import せず、 字と括弧のデータとして読む（`case_mutation.read_table` と同じ向き）。"""
    if MUTATION_TABLE not in snap.files:
        return None
    tree = snap.tree(MUTATION_TABLE, what)
    found = [st for st in tree.body if isinstance(st, ast.Assign) and len(st.targets) == 1
             and isinstance(st.targets[0], ast.Name) and st.targets[0].id == MUTATION_NAME]
    if len(found) != 1:
        raise Stop(f"{what}の変異の表（{MUTATION_TABLE}）に `{MUTATION_NAME} = [...]` の代入が 1 つだけではありません")
    try:
        rows = ast.literal_eval(found[0].value)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        raise Stop(f"{what}の変異の表の `{MUTATION_NAME}` を字と括弧のデータとして読めません") from None
    if not isinstance(rows, (list, tuple)) or not all(
            isinstance(r, (list, tuple)) and len(r) == 5 and all(isinstance(x, str) for x in r) for r in rows):
        raise Stop(f"{what}の変異の表の行が (説明, 対象ファイル, 置換前, 置換後, 落ちるべき検査) の 5 つの字ではありません")
    return [tuple(r) for r in rows]


def unit_at(tree: ast.Module, text: str, offset: int) -> "str | None":
    """字の位置を含む上の段の文の名前（照らす文でなければ None）。"""
    line = text.count("\n", 0, offset) + 1
    for st in tree.body:
        start = min([st.lineno] + [d.lineno for d in getattr(st, "decorator_list", [])])
        if start <= line <= (st.end_lineno or st.lineno):
            return key_of(st) if is_unit(st) else None
    return None


def check_mutations(base: Snap, head: Snap, lay: Layout, base_text: str, base_tree: ast.Module,
                    via: "set[tuple[str, str]]" = frozenset()) -> "tuple[Part, dict]":
    part = Part("変異の表")
    a, b = read_mutations(base, "基準"), read_mutations(head, "head ")
    if a is None and b is None:
        part.summary = f"{MUTATION_TABLE} が基準にも head にも無い（照らす表なし）"
        return part, {"mutations": 0, "via_rows": 0, "name_notes": 0}
    if a is None or b is None:
        part.problems.append(f"{MUTATION_TABLE} が{'基準' if a is None else ' head'} に無い")
        part.summary = "表の有る無しが違う"
        return part, {}
    mine = [r for r in a if r[1] == lay.path]
    base_keys = {(r[0], r[2], r[3], r[4]) for r in a}
    # head の行（番号）を、 そのままの字と、 申告した --via の読み替えを置換前・置換後に当てた字で引く。 読み替えの
    # 引きには、 基準のどれかの行とそのまま同じ行を入れない（その行は、 基準のその行が移った物）
    index: "dict[tuple, list[int]]" = {}
    via_index: "dict[tuple, list[int]]" = {}
    for i, r in enumerate(b):
        key = (r[0], r[2], r[3], r[4])
        index.setdefault(key, []).append(i)
        if key in base_keys:
            continue
        (before, n1), (after, n2) = via_text(r[2], via), via_text(r[3], via)
        if n1 + n2:
            via_index.setdefault((r[0], before, after, r[4]), []).append(i)
    trees: "dict[str, tuple[str, ast.Module]]" = {}
    stars: "dict[str, tuple[set[str], bool]]" = {}
    name_notes: "list[str]" = []
    moved = by_via = 0
    claimed: "set[int]" = set()
    for r in mine:
        label = _short(r[0])
        key = (r[0], r[2], r[3], r[4])
        same, renamed = index.get(key, []), via_index.get(key, [])
        got = same + renamed
        claimed.update(renamed)
        if not got:
            part.problems.append(f"行が消えたか、 説明・置換前・置換後・検査を変えた: 「{label}」"
                                 + ("（申告した --via の読み替えを当てても合わない）" if via else ""))
            continue
        if len(got) > 1:
            part.problems.append(f"行が head に {len(got)} つある: 「{label}」"
                                 + ("（読み替えで合う行を含む）" if renamed else ""))
            continue
        h = b[got[0]]
        target, before = h[1], h[2]
        mark = "。 読み替えで合わせた行" if renamed else ""
        if target not in head.files:
            part.problems.append(f"対象ファイルが head に無い: 「{label}」（{target}{mark}）")
            continue
        if target not in lay.locations:
            part.problems.append(f"対象ファイルが子でない: 「{label}」（{target}{mark}）")
            continue
        if target not in trees:
            text = head.text(target) or ""
            trees[target] = (text, head.tree(target, "head "))
        text, tree = trees[target]
        nb, nh = base_text.count(r[2]), text.count(before)
        if nh == 0:
            part.problems.append(f"置換前が対象ファイルに無い: 「{label}」（{target}{mark}）")
            continue
        if nh > max(nb, 1):
            part.problems.append(f"置換前が対象ファイルに {nh} 回ある（基準は {nb} 回）: 「{label}」（{target}{mark}）")
            continue
        was = unit_at(base_tree, base_text, base_text.find(r[2])) if nb else None
        now = unit_at(tree, text, text.find(before))
        if was != now:
            part.problems.append(f"置換前の初めの当たりが別の定義にある（{was or '上の段の文の外'} → {now or '上の段の文の外'}）:"
                                 f" 「{label}」（{target}{mark}）")
            continue
        moved += 1
        by_via += bool(renamed)
        # 置換後が読む名前が、 当てた子で読めるか（知らせ。 #748）
        if target not in stars:
            stars[target] = _star_names(head, target, tree)
        star, unknown_star = stars[target]
        miss = unread_names(text, tree, before, h[3], star)
        if miss is None:
            name_notes.append(f"置換後を解析できない: 「{label}」（表の {got[0]} 番・{target}。 置換を当てた子を"
                              " Python として読めないので、 名前を照らしていない）")
        elif miss:
            name_notes.append(f"置換後が子で読めない名前を使う: 「{label}」（表の {got[0]} 番・{target}）: {_list(miss, 6)}"
                              + ("（子が head に無いモジュールを * で読むので、 その名前は読み切れない）"
                                 if unknown_star else ""))
    added = [r for i, r in enumerate(b) if r[1] in lay.locations and i not in claimed
             and (r[0], r[2], r[3], r[4]) not in base_keys]
    if name_notes:
        part.notes.append(f"置換後に、 当てた子で読めない名前を使う行が {len(name_notes)}（NG にしない。 名前の誤りで落ちる"
                          "変異は守りを確かめない。 届かない所〔return の後ろなど〕の名前と、 狙いで前の名前を呼ぶ行は"
                          "直さなくてよい。 番は表の 0 から数えた行の番号）")
        part.notes += name_notes
    part.summary = (f"元を名指す行 {len(mine)}（子に置換前が 1 回だけある {moved}"
                    + (f"・うち --via の読み替えだけ {by_via}" if via else "") + f"）・子を名指して足した行 {len(added)}"
                    + f"・置換後の名前の知らせ {len(name_notes)}")
    return part, {"mutations": len(mine), "via_rows": by_via, "name_notes": len(name_notes)}


# ------------------------------------------------------------------ 入口
def _path_problem(rel: str) -> "str | None":
    if not rel or "\\" in rel or "\0" in rel:
        return "空か、 `\\`・NUL を含む"
    if PurePosixPath(rel).is_absolute():
        return "絶対の道"
    if any(p in ("", ".", "..") for p in rel.split("/")):
        return "`.`・`..`・空の部分を含む（根からの道で書く）"
    if not rel.endswith(".py") or rel.rsplit("/", 1)[-1] in ("__init__.py", "__main__.py"):
        return "`__init__.py`・`__main__.py` でない .py のファイルを名指す"
    return None


def tool_note() -> str:
    """記録の行に書く、 この道具の clone の commit（読めなければ不明）と、 道具に commit していない変更があるか。"""
    try:
        sha = _git(CANONICAL, "rev-parse", "--verify", "--quiet", "HEAD^{commit}").decode("ascii", "replace").strip()
        dirty = bool(_git(CANONICAL, "status", "--porcelain=v1", "--untracked-files=all", "--", *TOOL_FILES).strip())
    except Stop:
        return "道具の commit 不明"
    return f"道具 {sha[:12]}" + ("（commit していない変更あり）" if dirty else "")


def run(repo: Path, base_rev: str, head_rev: str, path: str, changed: "set[str]", copies: "set[str]",
        via: "set[tuple[str, str]]") -> "tuple[int, list[str]]":
    why = _path_problem(path)
    if why:
        raise Stop(f"--module は元のモジュールの根からの道で渡す（{why}）")
    r = Repo(repo)
    base_sha = r.commit(base_rev, "基準")
    head_sha = r.commit(head_rev, "head ")
    base, head = Snap(r, base_sha), Snap(r, head_sha)
    if path not in base.files:
        raise Stop("--module の道が基準の commit にありません")
    mod = module_name(path, base.files)
    if not mod:
        raise Stop("--module の道からモジュールの名前を作れません")
    lay = Layout(base, head, path)
    base_text = base.text(path)
    if base_text is None:
        raise Stop(f"基準の {path} を UTF-8 の字として読めません")
    base_tree = base.tree(path, "基準")
    loc_trees = {p: head.tree(p, "head ") for p in lay.locations}
    refs_base = scan(base, {path}, mod)
    refs_head = scan(head, set(lay.locations), mod)
    patched = Refs()
    patched.merge(refs_base)
    patched.merge(refs_head)
    p1, i1 = check_definitions(base.tree(path, "基準"), loc_trees, lay, head, mod, patched, changed, copies, via)
    p2, i2 = check_exports(head, base_tree, lay, mod, refs_base, refs_head)
    p3, i3 = check_baseline(base, head)
    p4, i4 = check_mutations(base, head, lay, base_text, base.tree(path, "基準"), via)
    parts = [p1, p2, p3, p4]
    out = ["移しただけの照らし（MirumeAI/.github の scripts/platform/split_move_check.py。 #738）",
           f"元: {path}（{mod}）→ {lay.label}" + (f"（入口 {lay.entry}）" if lay.entry and lay.kind == "package" else ""),
           f"基準: {base_sha}  head: {head_sha}"]
    for n, p in enumerate(parts, 1):
        out += p.render(n)
    if not all(p.ok for p in parts):
        out += ["", "NG: 照らしに外れた所があります。 記録の行は出しません（直すか、 移す時に直した所は申告して流し直す）"]
        return 1, out
    decl = []
    mut = [f"読み替えだけ {i4['via_rows']}"] if i4["via_rows"] else []
    mut += [f"置換後の名前の知らせ {i4['name_notes']}"] if i4["name_notes"] else []
    if i1["changed"]:
        decl.append("書き換え " + "、".join(i1["changed"]))
    if i1["copy"]:
        decl.append("写し " + "、".join(i1["copy"]))
    if i1["via"]:
        decl.append("読み替え " + "、".join(i1["via"]))
    out += ["", "Pull Request の本文に書く記録の行:",
            f"{RECORD_HEAD} — 基準 {base_sha}・head {head_sha}・元 {path}（{lay.label}）・定義 {i1['units']}"
            f"（申告: {'；'.join(decl) if decl else 'なし'}）・出し直し {i2['exports']} 名・基準の表の和 {i3['baseline']}・"
            f"変異の行 {i4['mutations']}" + (f"（{'・'.join(mut)}）" if mut else "") +
            f"・{tool_note()}（MirumeAI/.github の scripts/platform/split_move_check.py。 #738）"]
    return 0, out


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(
        prog="split_move_check.py",
        description="Core の大きいモジュールの分けが「移しただけ」かを、 基準の commit と head で照らす（読むだけ。 #738）")
    ap.add_argument("--repo", default=".", help="Core の clone か作業ツリー（既定は今の dir）")
    ap.add_argument("--base", required=True, help="基準の commit（分ける前。 ふつうは分けの PR の基準の main）")
    ap.add_argument("--head", default="HEAD", help="照らす commit（既定 HEAD。 作業ツリーのファイルは読まない）")
    ap.add_argument("--module", required=True, help="分けた元のモジュールの根からの道（例 src/<パッケージ>/a/b.py）")
    ap.add_argument("--changed", action="append", default=[], metavar="名前",
                    help="移す時に直した定義の名前（申告。 PR の本文に理由を書く）")
    ap.add_argument("--copy", action="append", default=[], metavar="名前",
                    help="2 つ以上の子に同じ AST で置いてよい定義の名前（申告）")
    ap.add_argument("--via", action="append", default=[], metavar="子.名前",
                    help="子の中の <子>.<名前> の読みを <名前> と読み替えて比べる（申告。 変異の行の字にも当てる）")
    a = ap.parse_args(argv)
    via: "set[tuple[str, str]]" = set()
    try:
        for v in a.via:
            m, _, n = v.partition(".")
            if not (_NAME.fullmatch(m) and _NAME.fullmatch(n)):
                raise Stop("--via は <子>.<名前>（点 1 つ）で渡す")
            via.add((m, n))
        for n in a.changed + a.copy:
            if not n.strip():
                raise Stop("--changed・--copy に空の名前を渡さない")
        code, lines = run(Path(a.repo).expanduser(), a.base, a.head, a.module, set(a.changed), set(a.copy), via)
    except Stop as e:
        print(f"NG: {e}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
