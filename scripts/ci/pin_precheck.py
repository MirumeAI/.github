#!/usr/bin/env python3
"""固定の印を上げる前に、 印を読む Core の main が、 新しい印の commit の道具の「main だけで決まる段」（決め打ちの検査）を
通るかを照らし、 合否を並べる（#671）。

    python3 <.github の clone>/scripts/ci/pin_precheck.py [--to <新しい印の commit>] [--from <比べる印の commit> | --no-current]
                                                         [--canonical <.github の clone>] [--core <Core の clone> ...]

**なぜ要るか。** 正本の検査の道具の固定の印（`scripts/ci/CANONICAL_PIN`。 #605）を上げる Pull Request の検査は、 この
Repository の検査だけで、 印を読む Repository への効きは見ない。 決め打ちの検査（`hardcode_check.py`）は、 基準の表と
食い違えば減る向きでも止まるので、 数え方を変えた道具が印の範囲に入ると、 印を読む Repository の main のままで落ち、
どの Pull Request の検査も止まる。 2026-12-25 に印を 0eae577e2157 から 4e0d15667a11 に上げたとき、 範囲の #659 で
数え方が変わり、 両 Core の main が「表の当たりが消えた」で落ちた（直しは両 Core の Issue で行った）。 印を上げる前に
この道具を流し、 落ちる Core の表の直し（`hardcode_check.py --shrink` など）を先に入れる。

照らし方（どれも読むだけ。 GitHub と、 clone の checkout・index・Branch・ref・設定に書かない。 fetch・pull をしない）:

  1. この道具を置いた `.github` の clone（`--canonical`。 既定はこの道具の置き場の clone）で、 新しい印の commit（`--to`。
     既定は clone の `origin/main`）と、 今の印（clone の `origin/main` の `scripts/ci/CANONICAL_PIN`。 `--from` で比べる
     commit を渡せる。 `--no-current` なら比べない）の `scripts/ci/` を、 一時の置き場に `git archive` で取り出す。 新しい印が `origin/main` の祖先でない（まだ印にできない）ときは、 そう出して
     照らす（merge の前の Pull Request の head で、 効きを先に見るため）
  2. 各 Core の clone（`--core`。 既定は `.github` の clone の隣の `GDM-inspection`・`GDM-inspection-engine`）の
     `origin/main`（clone が最後に fetch した時の物。 commit と日時を出す）の木を、 一時の置き場に `git archive` で取り出す。
     取り出すのは普通のファイルと dir だけで、 リンクと置き場の外を指す名前は取り出さない
  3. Core の workflow（取り出した木の `.github/workflows/*.yml`・`*.yaml`）が再利用 workflow の入力
     `run-hardcode-check: true` を書いていなければ、 決め打ちの検査を流さない（CI の段と同じ。 「流さない」と出す）
  4. 取り出した木を、 今の印と新しい印の commit の決め打ちの検査の道具で照らす（再利用 workflow の段と同じく、 `CI_ROOT` に
     木を渡して引数なしで流す）。 決め打ちの検査は照らすコードを import も実行もしない
  5. 合否を並べる。 新しい印で落ちた Core は、 落ちた当たりの見出しの数と、 決め打ちの検査の止まった文を出し、 その
     Repository の表の直し（`--shrink` など）を印を上げる前に入れるよう知らせる。 今の印（`--from` の印）でも落ちる物は
     「印を上げる前から落ちる」と書き分ける

**照らさない物。** 顧客 Repository の main は照らさない（プラットフォームのセッションは顧客 Repository の中身を取らない。
#671）。 決め打ちの検査のほかの段（main だけで決まる物）を足すときは、 `CHECKS` に行を足す。 印を上げる手順
（`gate_record.py pin-bump` の本文の節と決まりの文書）にこの確かめを入れるかは、 守りの網のファイルの変更なので別の
Pull Request で人が決める。

終了コード: 0 新しい印で全部の Core が通る（流さない Core を含む）／ 1 新しい印で落ちる Core がある／ 2 照らせない
（引数・clone・commit・道具が無い・取り出せない・時間切れ。 照らせない Core があれば、 落ちる Core より先）。

**正本の検査が読む物。** `scripts/ci/` に置き、 `gate_record.CANON_NOT_READ` に入れていない（変えると、 ほかの Repository の
正本の検査が流し直しになる向きで扱う）。 試験は `scripts/ci/test_pin_precheck.py`、 守りを壊す行は
`scripts/ci/mutation_check.py`。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

# 流す人の環境の、 Repository の場所を決める git の変数を外す（MirumeAI/.github#292。 正本の道具の決まりの形）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import canonical_pin as CP  # noqa: E402

#: 照らす Core の木（どの clone も、 最後に fetch した時のこの ref の木を読む。 作業ツリー・HEAD は読まない）
CORE_REF = "origin/main"
#: 今の印を読む、 `.github` の clone の ref
PIN_MAIN = "origin/main"
#: 既定で照らす Core（`.github` の clone の隣の dir の名前）
CORES = ("GDM-inspection", "GDM-inspection-engine")
#: 取り出す道具の置き場（印の commit の中）
TOOLS_REL = "scripts/ci"
#: main だけで決まる段: (見出し, 道具〔印の commit の中の道〕, 有効にする再利用 workflow の入力)
CHECKS = (("決め打ちの検査", "scripts/ci/hardcode_check.py", "run-hardcode-check"),)
#: 段 1 つの時間の上限（秒）
STEP_TIMEOUT = 900
#: 照らした結果
PASS, FAIL, ERROR, SKIP = "通る", "落ちる", "照らせない", "流さない"
#: 決め打ちの検査の止まった文の、 当たりの行（`hardcode_check.render_findings` の形。 見出しは `（` か `:` まで）
FINDING = re.compile(r"^  ([^\s:（][^:（]*)[（:]")
#: GitHub の origin の URL から owner/名前 を読む
GITHUB_URL = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$")

#: 終了コード
OK, NG, FATAL = 0, 1, 2


class Fatal(Exception):
    """照らせない（終了コード 2）。"""


# ---------------------------------------------------------------- git
def _git(repo: Path, *args: str, binary: bool = False) -> "str | bytes":
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=STEP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        raise Fatal(f"git {args[0]} を流せません（git が入っているか・道を確かめてください）") from None
    if r.returncode != 0:
        raise Fatal(f"git {args[0]} が失敗しました")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()


def commit_of(repo: Path, ref: str) -> "str | None":
    """ref の commit（40 桁）。 無ければ None（`-` で始まる物は旗と読まれうるので受けない）。"""
    if not ref or ref.startswith("-"):
        return None
    try:
        return _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") or None
    except Fatal:
        return None


def is_ancestor(repo: Path, a: str, b: str) -> bool:
    try:
        _git(repo, "merge-base", "--is-ancestor", a, b)
    except Fatal:
        return False
    return True


def slug_of(repo: Path) -> str:
    """出力に出す Repository の名前（origin が GitHub なら owner/名前、 ほかは dir の名前）。"""
    try:
        url = _git(repo, "remote", "get-url", "origin")
    except Fatal:
        url = ""
    m = GITHUB_URL.search(url)
    return m.group(1) if m else repo.name


def extract(repo: Path, commit: str, dest: Path, paths: "tuple[str, ...]" = ()) -> int:
    """commit の木（`paths` を渡せばその下だけ）を `git archive` で dest に取り出す（clone を変えない）。 取り出すのは普通の
    ファイルと dir だけで、 リンク・特別なファイル・置き場の外を指す名前は取り出さない。 取り出したファイルの数。"""
    data = _git(repo, "archive", "--format=tar", commit, "--", *paths, binary=True)
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            for m in tar:
                rel = PurePosixPath(m.name)
                if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                    continue
                target = dest.joinpath(*rel.parts)
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif m.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    src = tar.extractfile(m)
                    if src is None:
                        continue
                    with open(target, "wb") as f:
                        f.write(src.read())
                    target.chmod(0o755 if m.mode & 0o111 else 0o644)
                    n += 1
                # リンク（symlink・hard link）・特別なファイルは取り出さない（照らす木の外を読まない）
    except tarfile.TarError:
        raise Fatal("git archive の出力を読めません") from None
    return n


# ---------------------------------------------------------------- 照らす
def enabled(tree: Path, flag: str) -> bool:
    """Core の workflow が、 再利用 workflow の入力 `flag` を true にしているか（CI の段が流れるか）。"""
    wf = tree / ".github" / "workflows"
    if not wf.is_dir():
        return False
    line = re.compile(rf"(?m)^\s*{re.escape(flag)}\s*:\s*true\s*(?:#.*)?$")
    for p in sorted(wf.iterdir()):
        if p.suffix in (".yml", ".yaml") and p.is_file():
            if line.search(p.read_text(encoding="utf-8", errors="replace")):
                return True
    return False


def run_check(tool: Path, tree: Path, cwd: Path) -> "tuple[str, str]":
    """印の commit の道具で木を照らす（再利用 workflow の段と同じく `CI_ROOT` に木を渡して引数なし）。 (結果, 出力)。"""
    if not tool.is_file():
        return ERROR, "印の commit に道具がありません\n"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "CI_"))}
    env["CI_ROOT"] = str(tree)
    try:
        r = subprocess.run([sys.executable, "-B", str(tool)], cwd=cwd, env=env, capture_output=True, text=True,
                           timeout=STEP_TIMEOUT)
    except subprocess.TimeoutExpired:
        return ERROR, f"時間切れ（{STEP_TIMEOUT} 秒）\n"
    except OSError:
        return ERROR, "道具を流せません\n"
    out = r.stdout + r.stderr
    return {0: PASS, 1: FAIL}.get(r.returncode, ERROR), out


def findings(out: str) -> "dict[str, int]":
    """決め打ちの検査の止まった文（`NG:` の行の後、 `決まり` の行の前）の、 当たりの見出しごとの数。"""
    counts: "dict[str, int]" = {}
    inside = False
    for line in out.splitlines():
        if line.startswith("NG:"):
            inside = True
            continue
        if inside and line.startswith("決まり"):
            break
        m = FINDING.match(line) if inside else None
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def stop_lines(out: str) -> "list[str]":
    """止まった文の `NG:` の行と当たりの行（決まりの文は出さない。 道具の出力に値は無い）。"""
    lines, inside = [], False
    for line in out.splitlines():
        if line.startswith("NG"):
            inside = True
        if inside and line.startswith("決まり"):
            break
        if inside:
            lines.append(line)
    return lines


def default_cores(canonical: Path) -> "list[Path]":
    """`.github` の clone（作業ツリーなら本の clone）の隣の Core の clone。"""
    common = Path(_git(canonical, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    top = common.parent if common.name == ".git" else common
    return [top.parent / name for name in CORES]


def describe(pins: "list[tuple[str, str]]", rows: list) -> "tuple[str, int]":
    """合否の表と知らせ。 (文, 終了コード)。"""
    labels = [label for label, _ in pins]
    out = ["固定の印を上げる前の確かめ（#671。 Core の origin/main を、 印の commit の道具の main だけで決まる段で照らす）", ""]
    out.append("| Repository | origin/main | 段 | " + " | ".join(labels) + " |")
    out.append("|---|---|---|" + "---|" * len(labels))
    errors = fails = 0
    notes = []
    for row in rows:
        for step, results in row["steps"]:
            cells = []
            for label, _ in pins:
                res, text = results.get(label, (SKIP, ""))
                if res == FAIL:
                    kinds = findings(text)
                    res = res + ("（" + "・".join(f"{k} {v} 件" for k, v in kinds.items()) + "）" if kinds else "")
                cells.append(res)
            out.append(f"| {row['slug']} | `{row['commit'][:12] if row['commit'] else '-'}`"
                       f"{'（' + row['date'] + '）' if row.get('date') else ''} | {step} | " + " | ".join(cells) + " |")
            new_res, new_text = results.get(labels[-1], (SKIP, ""))
            old_res = results.get(labels[0], (SKIP, ""))[0] if len(labels) > 1 else None
            if new_res == ERROR:
                errors += 1
                last = (new_text.strip().splitlines() or [""])[-1]
                notes.append(f"- {row['slug']} の{step}を、 新しい印で照らせません: {last}")
            elif new_res == FAIL:
                fails += 1
                word = labels[0].split(" ")[0]          # 今の印・比べる印（--from）
                since = f"（{word}でも落ちる: 印を上げる前から落ちる）" if old_res == FAIL else \
                    f"（{word}では通る: 印を上げると落ちる）" if old_res == PASS else ""
                notes.append(f"- {row['slug']} の{step}が、 新しい印で落ちます{since}。 印を上げる前に、 その Repository で表を"
                             "直す Pull Request（消えた・減った当たりは `hardcode_check.py --shrink`、 増えた当たりは理由を"
                             "書いて足す）を merge してください。 止まった文:")
                notes += [f"    {line}" for line in stop_lines(new_text)]
        if row.get("error"):
            errors += 1
            out.append(f"| {row['slug']} | `-` | - | " + " | ".join(ERROR for _ in labels) + " |")
            notes.append(f"- {row['slug']} を照らせません: {row['error']}")
    out.append("")
    out += notes or ["- 新しい印で、 どの Core も通ります（流さない段を除く）"]
    code = FATAL if errors else NG if fails else OK
    out.append("")
    out.append({OK: "結果: 通る（印を上げてよい形。 顧客 Repository の main は照らしていない）",
                NG: "結果: 落ちる Core がある（表の直しを先に入れてから印を上げる）",
                FATAL: "結果: 照らせない Core か段がある（照らせる形にしてから流し直す）"}[code])
    return "\n".join(out) + "\n", code


def precheck(canonical: Path, to: str, cores: "list[Path]", current: bool, work: Path,
             since: "str | None" = None) -> "tuple[str, int]":
    """照らして、 (文, 終了コード)。 `since` は比べる印の commit（無ければ今の印）。"""
    new = commit_of(canonical, to)
    if new is None:
        raise Fatal(f"新しい印の commit（{to}）が .github の clone にありません（clone を最新にしてください）")
    main = commit_of(canonical, PIN_MAIN)
    if main is None:
        raise Fatal(f".github の clone に {PIN_MAIN} がありません")
    pins: "list[tuple[str, str]]" = []
    head = []
    if since is not None:
        old = commit_of(canonical, since)
        if old is None:
            raise Fatal(f"比べる印の commit（{since}）が .github の clone にありません")
        pins.append((f"比べる印 `{old[:12]}`", old))
    elif current:
        try:
            raw = _git(canonical, "show", f"{PIN_MAIN}:{CP.PIN_REL}", binary=True)
            old = CP.parse(raw)
        except (Fatal, CP.PinError):
            raise Fatal(f"今の印（{PIN_MAIN} の {CP.PIN_REL}）を読めません（--no-current で今の印を照らさずに流せます）") from None
        if commit_of(canonical, old) is None:
            raise Fatal("今の印の commit が .github の clone にありません")
        pins.append((f"今の印 `{old[:12]}`", old))
    pins.append((f"新しい印 `{new[:12]}`", new))
    if not is_ancestor(canonical, new, main):
        head.append(f"注意: 新しい印 `{new[:12]}` は {PIN_MAIN} の祖先ではありません（まだ印にできません。 効きを先に見る形）")
    tools = {}
    for label, commit in pins:
        place = work / f"tools-{commit[:12]}"
        if not place.exists():
            extract(canonical, commit, place, (TOOLS_REL,))
        tools[label] = place
    rows = []
    for i, core in enumerate(cores):
        row = {"slug": core.name, "commit": None, "steps": []}
        rows.append(row)
        if not core.is_dir():
            row["error"] = "clone がありません"
            continue
        row["slug"] = slug_of(core)
        commit = commit_of(core, CORE_REF)
        if commit is None:
            row["error"] = f"{CORE_REF} がありません（clone を確かめてください。 この道具は fetch しません）"
            continue
        row["commit"] = commit
        try:
            row["date"] = _git(core, "show", "-s", "--format=%cd", "--date=format:%Y-%m-%d %H:%M", commit)
        except Fatal:
            row["date"] = ""
        tree = work / f"core-{i}"
        try:
            extract(core, commit, tree)
        except Fatal as e:
            row["error"] = str(e)
            continue
        for step, tool_rel, flag in CHECKS:
            results = {}
            if not enabled(tree, flag):
                for label, _ in pins:
                    results[label] = (SKIP, "")
            else:
                for label, _ in pins:
                    results[label] = run_check(tools[label] / tool_rel, tree, work)
            row["steps"].append((step, results))
    text, code = describe(pins, rows)
    if head:
        text = "\n".join(head) + "\n\n" + text
    return text, code


def main(argv: "list | None" = None) -> int:
    ap = argparse.ArgumentParser(description="固定の印を上げる前に、 Core の origin/main を、 新しい印の commit の道具の決め打ちの"
                                             "検査で照らして合否を並べる（読むだけ。 fetch しない。 #671）")
    ap.add_argument("--to", default=PIN_MAIN, help=f"新しい印の commit（既定は .github の clone の {PIN_MAIN}）")
    ap.add_argument("--canonical", help="印の commit を読む .github の clone（既定はこの道具の置き場の clone）")
    ap.add_argument("--core", action="append", metavar="道",
                    help="照らす Core の clone（何度でも。 既定は .github の clone の隣の " + "・".join(CORES) + "）")
    ap.add_argument("--from", dest="since", metavar="commit",
                    help=f"比べる印の commit（既定は .github の clone の {PIN_MAIN} の今の印）")
    ap.add_argument("--no-current", action="store_true", help="比べる印の道具では照らさない（新しい印だけ）")
    a = ap.parse_args(argv)
    if a.since is not None and a.no_current:
        print("照らせません: --from と --no-current は一緒に渡せません", file=sys.stderr)
        return FATAL
    try:
        canonical = Path(a.canonical).resolve() if a.canonical else HERE.parent.parent
        if commit_of(canonical, "HEAD") is None:
            raise Fatal(".github の clone を読めません（--canonical を確かめてください）")
        cores = [Path(c).resolve() for c in a.core] if a.core else default_cores(canonical)
        with tempfile.TemporaryDirectory(prefix="mirume_pin_precheck_") as td:
            text, code = precheck(canonical, a.to, cores, not a.no_current, Path(td), a.since)
    except Fatal as e:
        print(f"照らせません: {e}", file=sys.stderr)
        return FATAL
    sys.stdout.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
