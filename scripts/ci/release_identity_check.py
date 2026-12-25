#!/usr/bin/env python3
"""Product Release の識別を確かめる（各 Core の Release の workflow が使う共通の確かめ）。

**新しい Product Release は、 版の文字・注釈つきの動かさないタグ・そのタグが指す
commit が 1 対 1 に対応する。** 決まりの正本は development-docs の
「ReleaseとDeploymentの記録」の「Product Release の識別」。 ここはその機械の確かめ。

    python3 release_identity_check.py check --tag vX.Y.Z --version-source {pyproject,VERSION} \\
        --first-version X.Y.Z [--repo-root .] [--main-ref origin/main] [--product NAME] \\
        [--records-dir DIR] [--record FILE] [--releases-json FILE] [--ci-run-url URL] \\
        [--notes-out FILE] [--github-output FILE]
    python3 release_identity_check.py drift --first-version X.Y.Z [--records-dir DIR] \\
        [--releases-json FILE] [--repo-root .]
    python3 release_identity_check.py preflight --tag vX.Y.Z --commit SHA \\
        --version-source {pyproject,VERSION} --first-version X.Y.Z [--repo-root .] \\
        [--main-ref origin/main] [--records-dir DIR] [--releases-json FILE]

check（タグの push を受けた CI。 落ちたら Release を作らない）:
  1. タグの形が `vX.Y.Z`（rc・接頭辞・`.devN` を付けない）
  2. 版が `--first-version` 以上（それより前の番号は LEGACY が使っている）
  3. 注釈つきのタグ
  4. タグの commit が main の祖先
  5. タグの commit の版の出どころが `X.Y.Z` と完全に一致し、 開発の版ではない
     （pyproject は `[project].version`。 無ければ、 `dynamic` の `version` を
     `[tool.setuptools.dynamic]` の `{attr = "<モジュール>.__version__"}` で読む形の、
     そのモジュールの一番上の `__version__ = "<文字列>"`。 製品のパッケージの形。 #329。
     置き場の宣言を読めない・ずれる形と、 tomllib の無い Python では止める。 #332）
  6. `--records-dir` か `--releases-json` があれば、 下の drift も行う
  7. `--record`（この版の記録 `releases/vX.Y.Z.json`。 `--records-dir` と一緒に渡す）があれば、 記録の
     タグ・tag object・commit が確かめたタグと同じかを照らし、 `--notes-out` のノートの配布物の行に、 記録の
     束の `SHA256SUMS` の sha256 とファイルの数を書く（置き場の道と依存の一覧は書かない。 MirumeAI/.github#680）
  前の Product Release は、 1〜4 を満たす前のタグのうち、 この commit の祖先で版がいちばん
  大きいもの（`--records-dir` があれば記録のあるタグだけ。 無くて `--releases-json` があれば、
  GitHub Release のあるタグだけ）。 LEGACY は使わない。

drift（次の Release の前）:
  `--records-dir`（各 Core の照らし合わせの記録 `releases/`。 照らしの正本。 development-docs#621 の
  621-1-a）があれば、 最初の版以上の記録ごとに、 取り直したタグが記録の `tag_object` と `commit` を
  指したままかを照らす（記録があるのにタグが無い・違う・記録の `tag` か `version` とファイルの名前の版が
  合わない・形の崩れた記録は落とす）。 `--releases-json` があれば、 新しい形の Release ごとに、 ノートに
  書いた `tag object` と `commit` が今のタグと同じかを照らす。 両方あれば、 新しい形の Release のノートが
  記録と同じかも照らす（記録の無い新しい形の Release は落とす。 Release の無い版は照らさない）。

preflight（人がタグを打つ前。 Agent が確かめてよい。 タグは打たない）:
  タグがまだ無いこと・commit が main の上にあること・その commit の版が一致すること・drift。

`--records-dir` を渡したときは、 照らした記録の数（`records_checked`）と、 記録の無い新しい形の注釈つきの
タグ（`unrecorded_tags`。 確かめに落ちたタグ・記録を作る前のタグ・配布物を作らなかった版）も出す。
渡さないときの出力と振る舞いは前のまま。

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
SHA256_RE = re.compile(r"[0-9a-f]{64}")
#: 照らし合わせの記録のファイルの名前（各 Core の `releases/vX.Y.Z.json`）
RECORD_NAME_RE = re.compile(rf"(v{_N}\.{_N}\.{_N})\.json")
#: 読む記録の形の版（両 Core の今の記録はどれも 1。 知らない版は形の崩れとして落とす）
RECORD_SCHEMAS = (1,)
#: 記録の配布物の鍵（束の `SHA256SUMS` の sha256 と、 `SHA256SUMS` に載ったファイルの数。 前の版の記録には無い）
RECORD_BUNDLE_KEYS = ("sha256sums_sha256", "files")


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


def _norm_dir(d: str) -> str:
    """根の dir の書き方をそろえる（`.`・空は根）。"""
    d = d.strip().rstrip("/")
    return "" if d in ("", ".") else d


def pyproject_attr_source(text: str) -> "tuple[str, list[str]] | None":
    """版を属性から読む形（製品のパッケージ。 MirumeAI/.github#329）の、 モジュールと探す根の dir。

    `[project].version` が無く、 `[project].dynamic` に `version` があり、
    `[tool.setuptools.dynamic].version` が `{attr = "<モジュール>.__version__"}` のときだけ
    (モジュール, 根の dir の候補) を返す。 根の dir は、 `[tool.setuptools].package-dir` が
    `{"" = "<dir>"}` か `[tool.setuptools.packages.find].where` が 1 つの dir ならその 1 つ
    （両方あれば同じときだけ）、 どちらも無ければ `src` と根の 2 つ。 ほかの形は None（読めない）。
    TOML を読む道具（tomllib。 Python 3.11 から）が無いときは、 この形を読めない扱いにする。
    置き場の宣言は同じ表を色々に書けるので、 行を探す代わりの道では見落としを塞ぎきれないため（#332）。
    """
    data = _toml(text)
    if data is None:
        return None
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


def _unique_keys(pairs: "list[tuple[str, object]]") -> dict:
    """JSON の同じ表に同じ鍵が 2 つある記録を読まない（後の値で前の値を黙って隠せるため）。"""
    out: dict = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("同じ鍵が 2 つある")
        out[k] = v
    return out


def parse_record(tag: str, raw: bytes) -> dict:
    """照らし合わせの記録 1 つ（`releases/<tag>.json`）を読み、 形を照らす。 崩れていれば Fail（値は出さない）。

    `schema_version` が知っている版・`tag` と `version` がファイルの名前の版と同じ・`tag_object` と `commit` が
    40 桁の SHA・配布物の鍵（`sha256sums_sha256` が 64 桁・`files` が 1 以上の数）は両方あるか両方無いか
    （前の版の記録には配布物が無い）。
    """
    try:
        rec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (UnicodeDecodeError, ValueError):
        raise Fail(f"{tag}: 記録が JSON として読めない（形が崩れている）") from None
    if not isinstance(rec, dict):
        raise Fail(f"{tag}: 記録が JSON の表ではない（形が崩れている）")
    schema = rec.get("schema_version")
    if type(schema) is not int or schema not in RECORD_SCHEMAS:
        raise Fail(f"{tag}: 記録の形の版（schema_version）が、 知っている版ではない")
    if rec.get("tag") != tag or rec.get("version") != tag[1:]:
        raise Fail(f"{tag}: 記録の tag か version が、 ファイルの名前の版と合わない")
    for key in ("tag_object", "commit"):
        if not isinstance(rec.get(key), str) or not SHA_RE.fullmatch(rec[key]):
            raise Fail(f"{tag}: 記録の {key} が 40 桁の SHA ではない")
    has = [key in rec for key in RECORD_BUNDLE_KEYS]
    if any(has):
        sums, files = rec.get("sha256sums_sha256"), rec.get("files")
        if not all(has) or not isinstance(sums, str) or not SHA256_RE.fullmatch(sums) \
                or type(files) is not int or files < 1:
            raise Fail(f"{tag}: 記録の配布物（sha256sums_sha256 と files）の形が崩れている")
    return rec


def read_record(path: Path) -> "tuple[str, dict]":
    """名前が `vX.Y.Z.json` の普通のファイル（リンクでない）の記録を読む。 (タグ, 記録)。"""
    m = RECORD_NAME_RE.fullmatch(path.name)
    if not m:
        raise Fail("記録のファイルの名前が vX.Y.Z.json の形ではない")
    tag = m.group(1)
    if path.is_symlink() or not path.is_file():
        raise Fail(f"{tag}: 記録が普通のファイルではない（リンクか dir か、 無い）")
    return tag, parse_record(tag, path.read_bytes())


def load_records(path: "str | None", floor: "tuple[int, int, int]") -> "dict[str, dict] | None":
    """各 Core の記録の dir（`releases/`）の、 最初の版以上の記録。 {タグ: 記録}。 渡さなければ None。

    dir の中の名前が `.json` で終わる物（大文字と小文字を区別しない）は、 どれも `vX.Y.Z.json` の普通の
    ファイルでなければ落とす。 `.json` で終わらない物は読まない。 最初の版より前の番号の記録（LEGACY）は読まない。
    """
    if path is None:
        return None
    d = Path(path)
    if not path or d.is_symlink() or not d.is_dir():
        raise Fail("記録の dir が無い（空の道・dir でない・リンク）")
    found: "dict[str, dict]" = {}
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith(".json"):
            continue
        m = RECORD_NAME_RE.fullmatch(name)
        if not m:
            raise Fail("記録の dir に、 名前が vX.Y.Z.json の形でない記録がある")
        if parse_tag(m.group(1)) < floor:
            continue  # LEGACY の番号の記録は照らさない
        tag, rec = read_record(d / name)
        found[tag] = rec
    return found


def check_records(root: Path, records: "dict[str, dict]") -> int:
    """記録ごとに、 取り直したタグが記録の tag object と commit を指したままかを照らす。 照らした数を返す。"""
    n = 0
    for tag in sorted(records, key=parse_tag):
        rec = records[tag]
        info = tag_info(root, tag)
        if info is None:
            raise Fail(f"{tag}: 記録はあるが、 タグが無い（消された）")
        typ, obj, commit = info
        if typ != "tag" or obj != rec["tag_object"] or commit != rec["commit"]:
            raise Fail(f"{tag}: タグが、 記録の tag object か commit と違う（動いた）")
        n += 1
    return n


def check_notes_against_records(floor: "tuple[int, int, int]", releases: "list[dict]",
                                records: "dict[str, dict]") -> int:
    """新しい形の Release ごとに、 ノートの tag object と commit が記録と同じかを照らす。 照らした数を返す。

    ノートは記録の写し（621-1-a）。 記録の無い新しい形の Release は落とす。 Release の無い版は照らさない。
    """
    n = 0
    for rel in releases:
        tag = str(rel.get("tag_name") or rel.get("tagName") or "")
        ver = parse_tag(tag)
        if ver is None or ver < floor:
            continue  # LEGACY（形の違うタグ・前の番号）は照らさない
        rec = records.get(tag)
        if rec is None:
            raise Fail(f"{tag}: Release はあるが、 照らし合わせの記録（releases/{tag}.json）が無い")
        body = str(rel.get("body") or "")
        obj_m, com_m = NOTE_TAG_OBJECT.search(body), NOTE_COMMIT.search(body)
        if not obj_m or not com_m:
            raise Fail(f"{tag}: Release のノートに tag object か commit の記録が無い")
        if obj_m.group(1) != rec["tag_object"] or com_m.group(1) != rec["commit"]:
            raise Fail(f"{tag}: Release のノートの tag object か commit が、 照らし合わせの記録と違う")
        n += 1
    return n


def run_drift(root: Path, floor: "tuple[int, int, int]", releases: "list[dict] | None",
              records: "dict[str, dict] | None") -> "tuple[int, int | None]":
    """渡した照らす元で drift を行う。 (照らした Release の数, 照らした記録の数〔記録を渡さなければ None〕)。

    記録を先に照らし（タグが記録のまま）、 次にノートを記録と、 最後にノートを今のタグと照らす。
    """
    rec_n = None if records is None else check_records(root, records)
    if releases is not None and records is not None:
        check_notes_against_records(floor, releases, records)
    rel_n = 0 if releases is None else check_drift(root, floor, releases)
    return rel_n, rec_n


def unrecorded_tags(root: Path, floor: "tuple[int, int, int]", records: "dict[str, dict]") -> "list[str]":
    """記録の無い新しい形の注釈つきのタグ（版の順。 照らさない物を見えるように出す）。"""
    tags = new_style_tags(root, floor)
    return [t for t in sorted(tags, key=lambda t: tags[t][0]) if t not in records]


def previous_release(root: Path, floor, commit: str, tag: str,
                     releases: "list[dict] | None", main_ref: str,
                     records: "dict[str, dict] | None" = None) -> "tuple[str, str] | None":
    """前の Product Release。 記録を渡せば記録のあるタグから決める（Release の有無で決めない。 621-1-a）。"""
    allowed = None
    if records is not None:
        allowed = set(records)
    elif releases is not None:
        allowed = {str(r.get("tag_name") or r.get("tagName") or "") for r in releases}
    best = None
    for name, (ver, _obj, c) in new_style_tags(root, floor).items():
        if name == tag or c == commit:
            continue
        if allowed is not None and name not in allowed:
            continue
        if not is_ancestor(root, c, main_ref) or not is_ancestor(root, c, commit):
            continue
        if best is None or ver > best[0]:
            best = (ver, name, c)
    return (best[1], best[2]) if best else None


def verify_source(root: Path, commit: str, source: str, want: "tuple[int, int, int]") -> str:
    v = declared_version(root, commit, source)
    if not v:
        if source == "pyproject" and _toml("") is None:
            raise Fail("版の出どころが読めない（無いか、 形が崩れている。 版を属性から読む形は、"
                       " tomllib のある Python 3.11 以上で流す）")
        raise Fail("版の出どころが読めない（無いか、 形が崩れている）")
    if parse_release(v) is None:
        raise Fail("版の出どころが Release の版（X.Y.Z）ではない（開発の版にはタグを打たない）")
    if v != ".".join(map(str, want)):  # 文字の完全な一致（形は上で決まっている）
        raise Fail(f"版の出どころ（{safe_version(v)}）とタグの版（{'.'.join(map(str, want))}）が違う")
    return v


def safe_version(v: str) -> str:
    """誤りの文に出してよい形の版だけを出す（版の欄に何が書かれていても、 そのまま出さない）。"""
    return v if re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", v) else "<形の崩れた版>"


def artifact_line(record: "dict | None") -> str:
    """ノートの配布物の行。 記録があれば、 束の `SHA256SUMS` の sha256 とファイルの数だけを書く。

    置き場の道（記録の `storage`）と依存の一覧は書かない（621-5-a）。
    """
    if record is None:
        return "- artifact: なし（成果物の形と置き場は P1-03 で決める）"
    return (f"- artifact: SHA256SUMS の sha256 {record['sha256sums_sha256']}"
            f"・ファイルの数 {record['files']}")


def notes(product: str, version: str, tag: str, obj: str, commit: str,
          prev: "tuple[str, str] | None", ci_run_url: str, record: "dict | None" = None) -> str:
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
        artifact_line(record),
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
    records = load_records(a.records_dir, floor)
    drifted, rec_n = run_drift(root, floor, releases, records)
    record = None
    if a.record is not None:
        rtag, record = read_record(Path(a.record))
        if rtag != a.tag or record["tag_object"] != obj or record["commit"] != commit:
            raise Fail(f"{a.tag}: --record の記録のタグ・tag object・commit が、 確かめたタグと違う")
        if records is not None and a.tag in records and records[a.tag] != record:
            raise Fail(f"{a.tag}: --record の記録が、 記録の dir の同じ版の記録と違う")
        if not all(key in record for key in RECORD_BUNDLE_KEYS):
            raise Fail(f"{a.tag}: --record の記録に配布物（sha256sums_sha256 と files）が無い")
    prev = previous_release(root, floor, commit, a.tag, releases, main, records)
    product = a.product or root.resolve().name
    out = {"product": product, "version": version, "tag": a.tag, "tag_object": obj,
           "commit": commit, "previous_tag": prev[0] if prev else "",
           "previous_commit": prev[1] if prev else "", "drift_checked": str(drifted)}
    if records is not None:
        out["records_checked"] = str(rec_n)
        out["unrecorded_tags"] = ",".join(unrecorded_tags(root, floor, records))
    for k, v in out.items():
        print(f"{k}={v}")
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as f:
            for k, v in out.items():
                f.write(f"{k}={v}\n")
    if a.notes_out:
        Path(a.notes_out).write_text(notes(product, version, a.tag, obj, commit, prev,
                                           a.ci_run_url or "", record), encoding="utf-8")
    print("OK: Product Release の識別を満たす")
    return 0


def cmd_drift(a) -> int:
    root = Path(a.repo_root)
    floor = parse_release(a.first_version)
    releases = load_releases(a.releases_json)
    records = load_records(a.records_dir, floor)
    if records is None:
        n = check_drift(root, floor, releases or [])
        print(f"OK: 新しい形の Release {n} 件のタグは、記録したとおり")
        return 0
    rel_n, rec_n = run_drift(root, floor, releases, records)
    print(f"records_checked={rec_n}")
    print(f"unrecorded_tags={','.join(unrecorded_tags(root, floor, records))}")
    tail = "" if releases is None else f"（新しい形の Release {rel_n} 件のノートも記録と同じ）"
    print(f"OK: 新しい形の記録 {rec_n} 件のタグは、記録したとおり{tail}")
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
    records = load_records(a.records_dir, floor)
    drifted, rec_n = run_drift(root, floor, releases, records)
    prev = previous_release(root, floor, commit, a.tag, releases, main, records)
    print(f"version={version}")
    print(f"tag={a.tag}")
    print(f"commit={commit}")
    print(f"previous_tag={prev[0] if prev else ''}")
    print(f"drift_checked={drifted}")
    if records is not None:
        print(f"records_checked={rec_n}")
        print(f"unrecorded_tags={','.join(unrecorded_tags(root, floor, records))}")
    print("OK: タグを打つ前の確かめを満たす（タグは Core の maintainer（人）が打つ）")
    return 0


def main(argv: "list[str] | None" = None) -> int:
    p = argparse.ArgumentParser(description="Product Release の識別を確かめる")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, need_tag=True):
        sp.add_argument("--repo-root", default=".")
        sp.add_argument("--first-version", required=True)
        sp.add_argument("--releases-json")
        sp.add_argument("--records-dir", help="各 Core の照らし合わせの記録の dir（releases/）")
        if need_tag:
            sp.add_argument("--tag", required=True)
            sp.add_argument("--version-source", required=True, choices=("pyproject", "VERSION"))
            sp.add_argument("--main-ref", default="origin/main")

    c = sub.add_parser("check")
    common(c)
    c.add_argument("--product")
    c.add_argument("--ci-run-url")
    c.add_argument("--notes-out")
    c.add_argument("--record", help="この版の記録（releases/vX.Y.Z.json）。 ノートの配布物の行を書く")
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
    if getattr(a, "record", None) is not None and not a.records_dir:
        # 配布物の行のあるノートの前の Product Release は、 記録のあるタグから決める（621-1-a）
        print("使い方の誤り: --record は --records-dir と一緒に渡す", file=sys.stderr)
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
