#!/usr/bin/env python3
"""Product Release の識別を確かめる（各 Core の Release の workflow が使う共通の確かめ）。

**新しい Product Release は、 版の文字・注釈つきの動かさないタグ・そのタグが指す
commit が 1 対 1 に対応する。** 決まりの正本は development-docs の
「ReleaseとDeploymentの記録」の「Product Release の識別」。 ここはその機械の確かめ。

    python3 release_identity_check.py check --tag vX.Y.Z --version-source {pyproject,VERSION} \\
        --first-version X.Y.Z [--repo-root .] [--main-ref origin/main] [--product NAME] \\
        [--releases-json FILE] [--ci-run-url URL] [--notes-out FILE] [--github-output FILE]
    python3 release_identity_check.py drift --first-version X.Y.Z --releases-json FILE [--repo-root .]
    python3 release_identity_check.py preflight --tag vX.Y.Z --commit SHA \\
        --version-source {pyproject,VERSION} --first-version X.Y.Z [--repo-root .] \\
        [--main-ref origin/main] [--releases-json FILE]

check（タグの push を受けた CI。 落ちたら Release を作らない）:
  1. タグの形が `vX.Y.Z`（rc・接頭辞・`.devN` を付けない）
  2. 版が `--first-version` 以上（それより前の番号は LEGACY が使っている）
  3. 注釈つきのタグ
  4. タグの commit が main の祖先
  5. タグの commit の版の出どころが `X.Y.Z` と完全に一致し、 開発の版ではない
     （pyproject は `[project].version`。 無ければ、 `dynamic` の `version` を
     `[tool.setuptools.dynamic]` の `{attr = "<モジュール>.__version__"}` で読む形の、
     そのモジュールの一番上の `__version__ = "<文字列>"`。 製品のパッケージの形。 #329。
     置き場の宣言を読めない・ずれる形は止める。 #332）
  6. `--releases-json` があれば、 下の drift も行う
  前の Product Release は、 1〜4 を満たす前のタグのうち、 この commit の祖先で版がいちばん
  大きいもの（`--releases-json` があれば、 GitHub Release のあるタグだけ）。 LEGACY は使わない。

drift（次の Release の前）:
  新しい形の Release ごとに、 ノートに書いた `tag object` と `commit` が今のタグと同じかを照らす。

preflight（人がタグを打つ前。 Agent が確かめてよい。 タグは打たない）:
  タグがまだ無いこと・commit が main の上にあること・その commit の版が一致すること・drift。

**顧客の値と名前を扱わない。** 出すのは版・`vX.Y.Z` の形のタグ・SHA・誤りの種類だけ。
形の違うタグ（案件の接頭辞つきなど）の名前は出さない。
終了コード: 0 合格、 1 不合格、 2 使い方の誤り。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

#: 版の数は ASCII の数字だけで、 先頭に 0 を付けない（0 そのものは可）。 こうすると、 同じ版を
#: 名乗る別の書き方（v0.04.0・v00.4.0・全角の数字など）が生まれず、 文字の完全な一致で比べられる。
_N = r"(0|[1-9][0-9]*)"
TAG_RE = re.compile(rf"v{_N}\.{_N}\.{_N}")
RELEASE_RE = re.compile(rf"{_N}\.{_N}\.{_N}")
SHA_RE = re.compile(r"[0-9a-f]{40}")
NOTE_TAG_OBJECT = re.compile(r"^- tag object: ([0-9a-f]{40})\s*$", re.M)
NOTE_COMMIT = re.compile(r"^- commit: ([0-9a-f]{40})\s*$", re.M)


class Fail(Exception):
    """確かめに落ちた。 文には値を入れない（版と vX.Y.Z の形のタグと SHA だけ）。"""


def git(root: Path, *args: str) -> "tuple[int, str]":
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                       env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return r.returncode, r.stdout


def parse_release(text: str) -> "tuple[int, int, int] | None":
    m = RELEASE_RE.fullmatch(text)
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def parse_tag(tag: str) -> "tuple[int, int, int] | None":
    m = TAG_RE.fullmatch(tag)
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def shown(tag: str) -> str:
    """出してよい形のタグだけを出す（形の違うタグの名前には顧客の識別子が入りうる）。"""
    return tag if parse_tag(tag) else "<形の違うタグ>"


def _toml(text: str) -> "dict | None":
    """tomllib で読んだ表。 tomllib が無い（Python 3.10）か、 読めなければ None。"""
    try:
        import tomllib  # Python 3.11 から
    except ImportError:
        return None
    try:
        return tomllib.loads(text)
    except Exception:
        return {}


def _section(text: str, name: str) -> "str | None":
    """tomllib の無いときの代わり: `[name]` の節の中身（次の節の頭まで）。 無ければ None。"""
    m = re.search(rf"(?ms)^\[{re.escape(name)}\][ \t]*$(.*?)(?=^\[|\Z)", text)
    return m.group(1) if m else None


def pyproject_version(text: str) -> str:
    """`[project].version`。 無ければ空。"""
    data = _toml(text)
    if data is not None:
        project = data.get("project", {})
        return str(project.get("version", "") or "") if isinstance(project, dict) else ""
    sec = _section(text, "project")
    if sec is None:
        return ""
    v = re.search(r'(?m)^version\s*=\s*"([^"]*)"\s*$', sec)
    return v.group(1) if v else ""


#: `[tool.setuptools.dynamic].version` の attr で読んでよい形: `<モジュール>.__version__` だけ
_ATTR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\.__version__")
#: package-dir の根の dir（`{"" = "<dir>"}`）に書いてよい形（相対で、 `..` を含まない）
_DIR_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")


#: `where` を書いていない印
_UNSET = object()
#: 節の見出しの名前（`[a.b]`・`[[a.b]]`）
_HEADER_RE = re.compile(r"[ \t]*\[\[?([^\]\n]*)\]\]?[ \t]*(?:#.*)?$")


def _norm_dir(d: str) -> str:
    """根の dir の書き方をそろえる（`.`・空は根）。"""
    d = d.strip().rstrip("/")
    return "" if d in ("", ".") else d


def _unclear_headers(text: str) -> bool:
    """tomllib の無いときの代わりの道で、 書いた文字のまま探せない宣言があるか（#332）。

    代わりの道は決まった形の行だけを探すので、 同じ表を別の書き方で書いた形を見落として
    既定（src と根）に戻らないよう、 次の形は読めない扱いにする。
    - 版と置き場の見出し（`project`・`tool`・`tool.setuptools`・`tool.setuptools.dynamic`・
      `tool.setuptools.packages…`・`tool.setuptools.package-dir`）が、 行頭から `[名前]` だけの
      形でない（字下げ・引用・空白・後ろの注釈）
    - 表の形の `package-dir`（`[tool.setuptools.package-dir]`）と、 `.find` でない
      `[tool.setuptools.packages…]`
    - 字下げした置き場と版の鍵（`package-dir`・`packages`・`where`・`find`・`version`・`dynamic`）
    - 点つきの鍵で `tool.`・`project.`・`setuptools.` から書く形
    - 最初の見出しの前と、 版と置き場の節（`project`・`tool`・`tool.setuptools`・`tool.setuptools.dynamic`・
      `tool.setuptools.packages…`）の中の、 引用で書いた鍵。 `package-data` などほかの節の `"*" = …` は読む
      （`"where" = …`・`"setuptools".package-dir = …`。 配列の要素の行は後ろが `,`・`]` なので当たらない）
    """
    cur = ""                                   # 今の節（最初の見出しの前は空）
    for line in text.splitlines():
        m = _HEADER_RE.match(line)
        if m:
            plain = re.sub(r"[\s\"']", "", m.group(1))
            cur = plain
            watched = (plain in ("project", "tool", "tool.setuptools", "tool.setuptools.dynamic",
                                 "tool.setuptools.package-dir")
                       or plain.startswith("tool.setuptools.packages"))
            if watched and line != f"[{plain}]":
                return True
            if plain == "tool.setuptools.package-dir" or (plain.startswith("tool.setuptools.packages")
                                                          and plain != "tool.setuptools.packages.find"):
                return True
            continue
        if re.match(r"[ \t]+(?:package-dir|packages|where|find|version|dynamic)\s*[.=]", line) \
                or re.match(r"[ \t]*(?:tool|project|setuptools)\s*\.", line):
            return True
        if (cur in ("", "project", "tool", "tool.setuptools", "tool.setuptools.dynamic")
                or cur.startswith("tool.setuptools.packages")) \
                and re.match(r"""[ \t]*(["'])[^"'\n]*\1[ \t]*[.=]""", line):
            return True
    return False


def pyproject_attr_source(text: str) -> "tuple[str, list[str]] | None":
    """版を属性から読む形（製品のパッケージ。 MirumeAI/.github#329）の、 モジュールと探す根の dir。

    `[project].version` が無く、 `[project].dynamic` に `version` があり、
    `[tool.setuptools.dynamic].version` が `{attr = "<モジュール>.__version__"}` のときだけ
    (モジュール, 根の dir の候補) を返す。 根の dir は、 `[tool.setuptools].package-dir` が
    `{"" = "<dir>"}` か `[tool.setuptools.packages.find].where` が 1 つの dir ならその 1 つ
    （両方あれば同じときだけ）、 どちらも無ければ `src` と根の 2 つ。 ほかの形は None（読めない）。
    tomllib の無い道では、 `_unclear_headers` の形と、 `[tool.setuptools]` の中の点つきの鍵・並びでない
    `packages` も読めない（#332）。
    """
    data = _toml(text)
    if data is not None:
        project = data.get("project")
        tool = data.get("tool", {}).get("setuptools", {}) if isinstance(data.get("tool"), dict) else {}
        if not isinstance(project, dict) or "version" in project or not isinstance(tool, dict):
            return None
        dynamic = project.get("dynamic", [])
        dyn = tool.get("dynamic", {})
        spec = dyn.get("version") if isinstance(dyn, dict) else None
        if not isinstance(dynamic, list) or "version" not in dynamic or not isinstance(spec, dict) \
                or set(spec) != {"attr"} or not isinstance(spec["attr"], str):
            return None
        attr = spec["attr"].strip()
        if "package-dir" in tool:
            pd = tool["package-dir"]
            if not isinstance(pd, dict) or set(pd) != {""} or not isinstance(pd[""], str):
                return None
            base = pd[""]
        else:
            base = None
        where = _UNSET
        if "packages" in tool:
            pk = tool["packages"]
            if isinstance(pk, dict):
                find = pk.get("find")
                if set(pk) != {"find"} or not isinstance(find, dict):
                    return None
                if "where" in find:
                    w = find["where"]
                    if not isinstance(w, list) or len(w) != 1 or not isinstance(w[0], str):
                        return None
                    where = w[0]
            elif not isinstance(pk, list):
                return None
    else:
        if _unclear_headers(text):
            return None
        project = _section(text, "project")
        if project is None or re.search(r"(?m)^version\s*=", project):
            return None
        dm = re.search(r"(?m)^dynamic\s*=\s*\[([^\]]*)\]\s*$", project)
        if not dm or '"version"' not in [x.strip() for x in dm.group(1).split(",")]:
            return None
        dyn = _section(text, "tool.setuptools.dynamic") or ""
        am = re.search(r'(?m)^version\s*=\s*\{\s*attr\s*=\s*"([^"]*)"\s*\}\s*$', dyn)
        if not am:
            return None
        attr = am.group(1).strip()
        tool = _section(text, "tool.setuptools") or ""
        if re.search(r"(?m)^(?:packages|package-dir)\s*\.|^packages\s*=(?!\s*\[)", tool):
            return None  # 点つきの鍵・並びでない packages は、 この代わりの道では読まない
        if re.search(r"(?m)^package-dir\s*=", tool):
            pm = re.search(r'(?m)^package-dir\s*=\s*\{\s*""\s*=\s*"([^"]*)"\s*\}\s*$', tool)
            if not pm:
                return None
            base = pm.group(1)
        else:
            base = None
        where = _UNSET
        find = _section(text, "tool.setuptools.packages.find")
        if find is not None and re.search(r"(?m)^where\s*=", find):
            wm = re.search(r'(?m)^where\s*=\s*\[\s*"([^"]*)"\s*,?\s*\]\s*$', find)
            if not wm:
                return None
            where = wm.group(1)
    m = _ATTR_RE.fullmatch(attr)
    if not m:
        return None
    if where is not _UNSET:
        if base is None:
            base = where       # find の where だけなら、 そこが根の dir（setuptools と同じ）
        elif _norm_dir(where) != _norm_dir(base):
            return None        # package-dir と where がずれる形は、 どちらのファイルか決めない
    if base is None:
        return m.group(1), ["src", ""]
    base = base.strip().rstrip("/")
    if base in ("", "."):
        return m.group(1), [""]
    if not _DIR_RE.fullmatch(base) or any(part in (".", "..") for part in base.split("/")):
        return None
    return m.group(1), [base]


def module_version(text: str) -> str:
    """モジュールの一番上の `__version__ = "<文字列>"`。 `__version__` に結びつく所がちょうどそれ 1 つのときだけ。

    数える結びつき: 代入（`for`・`with … as`・`:=` を含む）・`del`・`import`（`*` も）・`global`・`nonlocal`・
    `def`・`class`・`except … as`・`match` の `as`。 `globals()`・`vars()`・`locals()`・`setattr()`・`exec()`・
    `eval()` を呼ぶ所があれば、 名前で書き換えうるので読めない扱い。 属性への書き込み（`sys.modules[…].__version__`）
    などは数えない（#332）。
    """
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return ""
    binds = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "__version__" and isinstance(node.ctx, (ast.Store, ast.Del)):
            binds += 1
        elif isinstance(node, ast.alias) and (node.name == "*"
                                              or (node.asname or node.name.split(".")[0]) == "__version__"):
            binds += 1  # `from x import *` も `__version__` を上書きしうるので数える（読めない扱い）
        elif isinstance(node, (ast.Global, ast.Nonlocal)) and "__version__" in node.names:
            binds += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == "__version__":
            binds += 1
        elif isinstance(node, ast.ExceptHandler) and node.name == "__version__":
            binds += 1  # `except … as __version__`
        elif type(node).__name__ in ("MatchAs", "MatchStar") and getattr(node, "name", None) == "__version__":
            binds += 1  # `case … as __version__`・`case [*__version__]`（3.10 から）
        elif type(node).__name__ == "MatchMapping" and getattr(node, "rest", None) == "__version__":
            binds += 1  # `case {**__version__}`
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in ("globals", "vars", "locals", "setattr", "exec", "eval"):
            binds += 1  # 名前で書き換えうる道（`globals()[…]` など）があれば、 読めない扱い
    if binds != 1:
        return ""
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "__version__" \
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value
    return ""


def attr_version(root: Path, commit: str, module: str, bases: "list[str]") -> str:
    """その commit の木で、 モジュールのファイルを 1 つに決めて `__version__` を読む。 決まらなければ空。"""
    rel = module.replace(".", "/")
    found = []
    for base in bases:
        prefix = f"{base}/" if base else ""
        for path in (f"{prefix}{rel}/__init__.py", f"{prefix}{rel}.py"):
            if git(root, "cat-file", "-e", f"{commit}:{path}")[0] == 0:
                found.append(path)
    if len(found) != 1:
        return ""
    rc, text = git(root, "show", f"{commit}:{found[0]}")
    return module_version(text) if rc == 0 else ""


def declared_version(root: Path, commit: str, source: str) -> str:
    """その commit の版の出どころの中身。 読めなければ空。

    pyproject は `[project].version`。 無ければ、 版を属性から読む形（`pyproject_attr_source`）の
    モジュールの `__version__`。
    """
    path = "pyproject.toml" if source == "pyproject" else "VERSION"
    rc, text = git(root, "show", f"{commit}:{path}")
    if rc != 0:
        return ""
    if source == "pyproject":
        v = pyproject_version(text)
        if v:
            return v
        attr = pyproject_attr_source(text)
        if not attr:
            return ""
        for extra in ("setup.py", "setup.cfg"):
            if git(root, "cat-file", "-e", f"{commit}:{extra}")[0] == 0:
                return ""  # 置き場を上書きしうる形は見ないので、 読めない扱い（#332）
        return attr_version(root, commit, *attr)
    lines = text.split("\n")
    if len(lines) > 2 or (len(lines) == 2 and lines[1] != ""):
        return ""  # 版だけを 1 行で書く決まり（basic_checks.py と同じ）
    return lines[0].strip()


def tag_info(root: Path, tag: str) -> "tuple[str, str, str] | None":
    """(種類, タグの object, commit)。 タグが無ければ None。"""
    rc, out = git(root, "for-each-ref", f"refs/tags/{tag}",
                  "--format=%(objecttype) %(objectname) %(*objectname)")
    line = out.strip()
    if rc != 0 or not line or "\n" in line:
        return None
    parts = line.split()
    typ, obj = parts[0], parts[1]
    commit = parts[2] if typ == "tag" and len(parts) > 2 else obj
    return typ, obj, commit


def is_ancestor(root: Path, a: str, b: str) -> bool:
    return git(root, "merge-base", "--is-ancestor", a, b)[0] == 0


def resolve(root: Path, ref: str) -> str:
    rc, out = git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out.strip() if rc == 0 else ""


def load_releases(path: "str | None") -> "list[dict] | None":
    """GitHub の Release の一覧（REST の形）。

    `gh api --paginate` は配列を続けて出す（`[...][...]`）。 1 行に 1 つの JSON でもよい。
    続いた JSON の値を順に読み、 配列は開いて 1 つの一覧にする。
    """
    if not path:
        return None
    raw = Path(path).read_text(encoding="utf-8")
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        while i < len(raw) and raw[i].isspace():
            i += 1
        if i >= len(raw):
            break
        val, i = dec.raw_decode(raw, i)
        out.extend(val if isinstance(val, list) else [val])
    if not all(isinstance(x, dict) for x in out):
        raise ValueError("Release の一覧の形ではない")
    return out


def new_style_tags(root: Path, floor: "tuple[int, int, int]") -> "dict[str, tuple]":
    """新しい形の候補のタグ: vX.Y.Z の形・版が floor 以上・注釈つき。 {tag: (版, object, commit)}"""
    rc, out = git(root, "for-each-ref", "refs/tags",
                  "--format=%(refname:short) %(objecttype) %(objectname) %(*objectname)")
    found = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        name, typ, obj = parts[0], parts[1], parts[2]
        ver = parse_tag(name)
        if ver is None or ver < floor or typ != "tag" or len(parts) < 4:
            continue
        found[name] = (ver, obj, parts[3])
    return found


def check_drift(root: Path, floor: "tuple[int, int, int]", releases: "list[dict]") -> int:
    """新しい形の Release ごとに、 記録したタグと今のタグを照らす。 照らした数を返す。"""
    n = 0
    for rel in releases:
        tag = str(rel.get("tag_name") or rel.get("tagName") or "")
        ver = parse_tag(tag)
        if ver is None or ver < floor:
            continue  # LEGACY（形の違うタグ・前の番号）は照らさない
        body = str(rel.get("body") or "")
        obj_m, com_m = NOTE_TAG_OBJECT.search(body), NOTE_COMMIT.search(body)
        if not obj_m or not com_m:
            raise Fail(f"{tag}: Release のノートに tag object か commit の記録が無い")
        info = tag_info(root, tag)
        if info is None:
            raise Fail(f"{tag}: Release はあるが、 タグが無い（消された）")
        typ, obj, commit = info
        if typ != "tag" or obj != obj_m.group(1) or commit != com_m.group(1):
            raise Fail(f"{tag}: タグが、 Release に記録した tag object か commit と違う（動いた）")
        n += 1
    return n


def previous_release(root: Path, floor, commit: str, tag: str,
                     releases: "list[dict] | None", main_ref: str) -> "tuple[str, str] | None":
    with_release = None
    if releases is not None:
        with_release = {str(r.get("tag_name") or r.get("tagName") or "") for r in releases}
    best = None
    for name, (ver, _obj, c) in new_style_tags(root, floor).items():
        if name == tag or c == commit:
            continue
        if with_release is not None and name not in with_release:
            continue
        if not is_ancestor(root, c, main_ref) or not is_ancestor(root, c, commit):
            continue
        if best is None or ver > best[0]:
            best = (ver, name, c)
    return (best[1], best[2]) if best else None


def verify_source(root: Path, commit: str, source: str, want: "tuple[int, int, int]") -> str:
    v = declared_version(root, commit, source)
    if not v:
        raise Fail("版の出どころが読めない（無いか、 形が崩れている）")
    if parse_release(v) is None:
        raise Fail("版の出どころが Release の版（X.Y.Z）ではない（開発の版にはタグを打たない）")
    if v != ".".join(map(str, want)):  # 文字の完全な一致（形は上で決まっている）
        raise Fail(f"版の出どころ（{safe_version(v)}）とタグの版（{'.'.join(map(str, want))}）が違う")
    return v


def safe_version(v: str) -> str:
    """誤りの文に出してよい形の版だけを出す（版の欄に何が書かれていても、 そのまま出さない）。"""
    return v if re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", v) else "<形の崩れた版>"


def notes(product: str, version: str, tag: str, obj: str, commit: str,
          prev: "tuple[str, str] | None", ci_run_url: str) -> str:
    """識別だけのノート（commit の件名は載せない）。"""
    lines = [
        "## Product Release",
        "",
        f"- product: {product}",
        f"- version: {version}",
        f"- tag: {tag}",
        f"- tag object: {obj}",
        f"- commit: {commit}",
        f"- previous Product Release: {prev[0]}（commit {prev[1]}）" if prev
        else "- previous Product Release: なし（最初の新しい形の Product Release）",
        f"- CI run: {ci_run_url or '（記録なし）'}",
        "- artifact: なし（成果物の形と置き場は P1-03 で決める）",
        "- production: Deployment Gate v2 ができるまで、本番へ配置しない",
        "",
    ]
    return "\n".join(lines)


def cmd_check(a) -> int:
    root = Path(a.repo_root)
    floor = parse_release(a.first_version)
    want = parse_tag(a.tag)
    if want is None:
        raise Fail(f"タグの形が vX.Y.Z ではない（{shown(a.tag)}）")
    if want < floor:
        raise Fail(f"{a.tag}: --first-version より前の版（LEGACY の番号の範囲）")
    info = tag_info(root, a.tag)
    if info is None:
        raise Fail(f"{a.tag}: タグが無い")
    typ, obj, commit = info
    if typ != "tag":
        raise Fail(f"{a.tag}: 注釈つきのタグではない")
    main = resolve(root, a.main_ref)
    if not main:
        raise Fail("main の参照が読めない")
    if not is_ancestor(root, commit, main):
        raise Fail(f"{a.tag}: タグの commit が main の祖先ではない")
    version = verify_source(root, commit, a.version_source, want)
    releases = load_releases(a.releases_json)
    drifted = 0 if releases is None else check_drift(root, floor, releases)
    prev = previous_release(root, floor, commit, a.tag, releases, main)
    product = a.product or root.resolve().name
    out = {"product": product, "version": version, "tag": a.tag, "tag_object": obj,
           "commit": commit, "previous_tag": prev[0] if prev else "",
           "previous_commit": prev[1] if prev else "", "drift_checked": str(drifted)}
    for k, v in out.items():
        print(f"{k}={v}")
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as f:
            for k, v in out.items():
                f.write(f"{k}={v}\n")
    if a.notes_out:
        Path(a.notes_out).write_text(notes(product, version, a.tag, obj, commit, prev,
                                           a.ci_run_url or ""), encoding="utf-8")
    print("OK: Product Release の識別を満たす")
    return 0


def cmd_drift(a) -> int:
    root = Path(a.repo_root)
    n = check_drift(root, parse_release(a.first_version), load_releases(a.releases_json) or [])
    print(f"OK: 新しい形の Release {n} 件のタグは、記録したとおり")
    return 0


def cmd_preflight(a) -> int:
    root = Path(a.repo_root)
    floor = parse_release(a.first_version)
    want = parse_tag(a.tag)
    if want is None:
        raise Fail(f"タグの形が vX.Y.Z ではない（{shown(a.tag)}）")
    if want < floor:
        raise Fail(f"{a.tag}: --first-version より前の版（LEGACY の番号の範囲）")
    if tag_info(root, a.tag) is not None:
        raise Fail(f"{a.tag}: タグがもうある（作り直さない・動かさない）")
    if a.remote:
        r = subprocess.run(["git", "-C", str(root), "ls-remote", "--tags", a.remote, f"refs/tags/{a.tag}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise Fail("remote のタグを確かめられない")
        if r.stdout.strip():
            raise Fail(f"{a.tag}: remote にタグがもうある（作り直さない・動かさない）")
    if not SHA_RE.fullmatch(a.commit):
        raise Fail("--commit は 40 桁の SHA で渡す")
    commit = resolve(root, a.commit)
    if commit != a.commit:
        raise Fail("--commit の commit が手元に無い")
    main = resolve(root, a.main_ref)
    if not main or not is_ancestor(root, commit, main):
        raise Fail("commit が main の上に無い")
    version = verify_source(root, commit, a.version_source, want)
    releases = load_releases(a.releases_json)
    drifted = 0 if releases is None else check_drift(root, floor, releases)
    prev = previous_release(root, floor, commit, a.tag, releases, main)
    print(f"version={version}")
    print(f"tag={a.tag}")
    print(f"commit={commit}")
    print(f"previous_tag={prev[0] if prev else ''}")
    print(f"drift_checked={drifted}")
    print("OK: タグを打つ前の確かめを満たす（タグは Core の maintainer（人）が打つ）")
    return 0


def main(argv: "list[str] | None" = None) -> int:
    p = argparse.ArgumentParser(description="Product Release の識別を確かめる")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, need_tag=True):
        sp.add_argument("--repo-root", default=".")
        sp.add_argument("--first-version", required=True)
        sp.add_argument("--releases-json")
        if need_tag:
            sp.add_argument("--tag", required=True)
            sp.add_argument("--version-source", required=True, choices=("pyproject", "VERSION"))
            sp.add_argument("--main-ref", default="origin/main")

    c = sub.add_parser("check")
    common(c)
    c.add_argument("--product")
    c.add_argument("--ci-run-url")
    c.add_argument("--notes-out")
    c.add_argument("--github-output")
    d = sub.add_parser("drift")
    common(d, need_tag=False)
    f = sub.add_parser("preflight")
    common(f)
    f.add_argument("--commit", required=True)
    f.add_argument("--remote", help="remote にも同じタグが無いことを確かめる（例: origin）")
    a = p.parse_args(argv)
    if parse_release(a.first_version) is None:
        print("使い方の誤り: --first-version は X.Y.Z で渡す", file=sys.stderr)
        return 2
    try:
        return {"check": cmd_check, "drift": cmd_drift, "preflight": cmd_preflight}[a.cmd](a)
    except Fail as e:
        print(f"NG: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"NG: 読めない入力（{type(e).__name__}）", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
