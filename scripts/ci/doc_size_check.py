#!/usr/bin/env python3
"""文書の大きさの決まりの外れを数え、 Pull Request が外れを増やしたファイルだけを止める（#774）。

**なぜ要るか。** development-docs の `02_github_workflow/github_rules.md` の「文書の書き方」と「README の書式」は、
大きさの目安（各 Repository の `CLAUDE.md` は 8,000 字まで・表の 1 つの欄は 300 字まで・README は 60 行が目安・Core の
README は 80 行まで・1 行 300 字まで・見出しの名前と順）を決めたが、 照らす道具が無く、 2026-12-30 の調べ
（MirumeAI/development-docs#1540 の SM-1-a・SM-5-a）では、 8,000 字を超える CLAUDE.md が 5 件、 1,000 字を超える行が
development-docs だけで 37 あった。 そこで、 **今ある外れは数えるだけにし、 外れを増やす変更だけを止める**。

    python3 doc_size_check.py --base-ref <基準の commit>
        Pull Request の差（基準と HEAD の共通の祖先から HEAD へ。 共通の祖先を読めなければ基準そのものから）で足した・
        変えた Markdown のうち、 次のファイルを止める（終了コード 1）。 消したファイルは見ない。 名前を変えたファイルは、
        前の名前の中身と比べる。
          ・300 字を超える表の欄の数が、 基準より増えた
          ・1,000 字を超える行の数が、 基準より増えた
          ・`CLAUDE.md`（どの段でも）が 8,000 字を超え、 基準より長くなった（新しいファイルは基準を 0 字とする）
          ・Core の Repository の根の `README.md` で、 80 行を超えて基準より行が増えた・300 字を超える行が基準より増えた・
            見出しの名前と順が基準では合っていたのに崩れた
        根の `README.md` の 60 行は目安なので、 超えても止めずに注意だけを出す。
    python3 doc_size_check.py
        基準が無い（Pull Request でない）ので止める照らしはせず、 そう出し、 数だけを出す（終了コード 0）。

**数** は、 標準出力の `doc-size-counts: ` で始まる 1 行の JSON（`schema` の版と数だけ。 名前・道・値を入れない）。
物差しの道具はこの行を読める。

**数え方**: 追跡している `.md` のファイル（HEAD の木。 大文字と小文字を区別しない）を UTF-8 で読み（BOM は字に数えない）、
字は Python の文字の数で数える。 表の欄は、 囲みのコード（` ``` `・`~~~`）の外で `|` で始まる行を、 `\\|` を除く `|` で
分けた物（区切りの行は数えない）。 1,000 字を超える行は、 囲みの中も数える。

**Core の Repository** は名前で見分ける（`CORE_REPOS`。 名前は環境変数 `GITHUB_REPOSITORY`、 無ければ `CI_ROOT` の origin
の GitHub の URL から読む。 標準の並びの検査と同じ読み方）。 見出しの名前と順は `CORE_README_HEADINGS`（development-docs の
`github_rules.md` の「Core の README」の表）。

見る Repository は `CI_ROOT`（無ければ今いる所）。 ファイルの中身はデータとして読むだけで、 実行しない。
このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数を外す（標準の並びの検査と同じ）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

#: 決まりの数（development-docs の github_rules.md の「文書の書き方」と「README の書式」）
CLAUDE_MD_MAX = 8000
CELL_MAX = 300
LONG_LINE = 1000
README_LINES = 60
CORE_README_LINES = 80
CORE_README_LINE_MAX = 300
#: Core の README の `## ` の見出しの名前と順（同じ文書の「Core の README」の表）。 頭は `# <Repository の名前>`
CORE_README_HEADINGS = ("目的", "仕組み", "構成", "始め方", "詳しい文書")
#: Core の Repository の名前（development-docs の文書の地図と各 Core の README）
CORE_REPOS = frozenset({"GDM-inspection", "GDM-inspection-engine", "GDM-machine-vision", "GDM-machine-vision-engine"})

COUNTS_PREFIX = "doc-size-counts: "
SCHEMA = 1
RULE = "development-docs の 02_github_workflow/github_rules.md の「文書の書き方」と「README の書式」"
_HEX_REF = re.compile(r"[0-9a-f]{7,40}")
_GITHUB_URL = re.compile(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")
USAGE = "使い方: doc_size_check.py [--base-ref <基準の commit>]"


class CannotCheck(Exception):
    pass


def _git(root: Path, *args: str) -> "tuple[int, bytes]":
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    except OSError:
        raise CannotCheck("git を動かせません") from None
    return r.returncode, r.stdout


def _shown(rel: str) -> str:
    """出力に出す道（制御文字を `?` にして、 行を偽らせない）。"""
    return "".join("?" if ord(c) < 0x20 or ord(c) == 0x7F or 0xD800 <= ord(c) <= 0xDFFF else c for c in rel)


def repository_name(root: Path) -> "str | None":
    """検査する Repository の `<owner>/<名前>`（`GITHUB_REPOSITORY`、 無ければ origin の GitHub の URL）。"""
    name = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if name:
        return name
    rc, out = _git(root, "remote", "get-url", "origin")
    m = _GITHUB_URL.search(os.fsdecode(out).strip()) if rc == 0 else None
    return f"{m.group(1)}/{m.group(2)}" if m else None


def is_core(name: "str | None") -> bool:
    return name is not None and name.rsplit("/", 1)[-1] in CORE_REPOS


def markdown_files(root: Path, rev: str) -> "list[str]":
    rc, out = _git(root, "ls-tree", "-r", "-z", "--full-tree", "--name-only", rev)
    if rc != 0:
        raise CannotCheck(f"木を読めません（{rev[:12]}）")
    return sorted(p for p in (os.fsdecode(x) for x in out.split(b"\0") if x) if p.lower().endswith(".md"))


def read_text(root: Path, rev: str, rel: str) -> "str | None":
    """`rev` の `rel` の中身（無ければ None）。 BOM は外す。"""
    rc, out = _git(root, "cat-file", "blob", f"{rev}:{rel}")
    if rc != 0:
        return None
    return out.decode("utf-8", "replace").lstrip("\ufeff")


def long_cells(text: str) -> int:
    """囲みのコードの外の表の行で、 300 字を超える欄の数。"""
    n, fenced = 0, False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if fenced or not line.lstrip().startswith("|") or _SEPARATOR.match(line):
            continue
        cells = _CELL_SPLIT.split(line.strip())
        # 頭と尾の `|` の外の空の欄は数えない
        n += sum(1 for c in cells[1:-1 if line.rstrip().endswith("|") else None] if len(c.strip()) > CELL_MAX)
    return n


def long_lines(text: str, limit: int = LONG_LINE) -> int:
    return sum(1 for line in text.splitlines() if len(line) > limit)


def is_claude_md(rel: str) -> bool:
    return rel.rsplit("/", 1)[-1] == "CLAUDE.md"


def core_readme_state(text: str, repo: str) -> dict:
    """Core の README の型の外れ（行の数・300 字を超える行の数・見出しが合うか）。"""
    lines = text.splitlines()
    heads = [ln[3:].strip() for ln in lines if ln.startswith("## ")]
    first = next((ln for ln in lines if ln.strip()), "")
    return {"lines": len(lines), "long": long_lines(text, CORE_README_LINE_MAX),
            "headings_ok": first.strip() == f"# {repo}" and tuple(heads) == CORE_README_HEADINGS}


def measure(text: str, rel: str) -> dict:
    return {"cells": long_cells(text), "long": long_lines(text),
            "chars": len(text) if is_claude_md(rel) else None}


def pr_changes(root: Path, base: str) -> "tuple[str, dict]":
    """差の起点の commit と、 足した・変えた Markdown（HEAD の道 → 比べる基準の道）。 名前を変えた物は前の名前と比べる
    （今ある外れのあるファイルの名前を変えただけで止めない）。"""
    if _git(root, "cat-file", "-e", f"{base}^{{commit}}")[0] != 0:
        raise CannotCheck("基準の commit を読めません（Pull Request の基準を取れたか確かめる）")
    if _git(root, "rev-parse", "--verify", "-q", "HEAD^{commit}")[0] != 0:
        raise CannotCheck("HEAD を読めません")
    rc, mb = _git(root, "merge-base", base, "HEAD")
    start = mb.decode("ascii", "replace").strip() if rc == 0 and mb.strip() else base
    rc, out = _git(root, "diff", "--name-status", "-M", "--diff-filter=d", "-z", start, "HEAD")
    if rc != 0:
        raise CannotCheck("基準からの差を読めません")
    parts = [os.fsdecode(x) for x in out.split(b"\0")]
    changed, i = {}, 0
    while i < len(parts) and parts[i]:
        status = parts[i]
        if status[:1] in "RC":
            old, new, i = parts[i + 1], parts[i + 2], i + 3
        else:
            old = new = parts[i + 1]
            i += 2
        if new.lower().endswith(".md"):
            changed[new] = old
    return start, dict(sorted(changed.items()))


def file_problems(root: Path, start: str, rel: str, head_text: str, core: "str | None",
                  base_rel: "str | None" = None) -> "list[str]":
    """Pull Request がこのファイルで増やした外れ（言葉の並び）。 `base_rel` は比べる基準の道（無ければ同じ道）。"""
    base_text = read_text(root, start, base_rel or rel)
    now, before = measure(head_text, rel), measure(base_text or "", rel)
    out = []
    if now["cells"] > before["cells"]:
        out.append(f"{CELL_MAX} 字を超える表の欄が {before['cells']} から {now['cells']} に増えた")
    if now["long"] > before["long"]:
        out.append(f"{LONG_LINE} 字を超える行が {before['long']} から {now['long']} に増えた")
    if now["chars"] is not None and now["chars"] > CLAUDE_MD_MAX and now["chars"] > (before["chars"] or 0):
        out.append(f"CLAUDE.md が {CLAUDE_MD_MAX} 字を超え、 {before['chars'] or 0} 字から {now['chars']} 字に長くなった")
    if core is not None and rel == "README.md":
        n, b = core_readme_state(head_text, core), core_readme_state(base_text or "", core)
        if n["lines"] > CORE_README_LINES and (base_text is None or n["lines"] > b["lines"]):
            out.append(f"Core の README が {CORE_README_LINES} 行を超え、 {n['lines']} 行になった")
        if n["long"] > (b["long"] if base_text is not None else 0):
            out.append(f"Core の README の {CORE_README_LINE_MAX} 字を超える行が {n['long']} になった")
        if not n["headings_ok"] and (base_text is None or b["headings_ok"]):
            out.append("Core の README の見出しの名前と順が崩れた（`# <Repository の名前>` と、 `## "
                       + "`・`## ".join(CORE_README_HEADINGS) + "`）")
    return out


def counts_line(data: dict) -> str:
    return COUNTS_PREFIX + json.dumps({"schema": SCHEMA, **data}, ensure_ascii=True, separators=(",", ":"))


def main(argv: "list[str] | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(os.environ.get("CI_ROOT", ".")).resolve()
    # **知らない引数で、 黙って照らしを飛ばさない**（基準は commit の 16 進 7〜40 字だけ）
    if args and not (len(args) == 2 and args[0] == "--base-ref" and _HEX_REF.fullmatch(args[1])):
        print(USAGE, file=sys.stderr)
        return 2
    base = args[1] if args else None
    print(f"文書の大きさ（{RULE}）")
    try:
        name = repository_name(root)
        core = name.rsplit("/", 1)[-1] if is_core(name) else None
        files = markdown_files(root, "HEAD")
        texts = {rel: read_text(root, "HEAD", rel) or "" for rel in files}
        start, changed = pr_changes(root, base) if base is not None else (None, {})
    except CannotCheck as e:
        print(f"照らせません: {e}", file=sys.stderr)
        return 2

    claude_over = sorted(rel for rel in files if is_claude_md(rel) and len(texts[rel]) > CLAUDE_MD_MAX)
    cells = sum(long_cells(t) for t in texts.values())
    longs = sum(long_lines(t) for t in texts.values())
    readme = texts.get("README.md")
    readme_lines = None if readme is None else len(readme.splitlines())
    core_state = None if core is None or readme is None else core_readme_state(readme, core)
    data = {"files": len(files), "claude_md_over": len(claude_over), "long_cells": cells, "long_lines": longs,
            "readme_over": None if readme_lines is None else readme_lines > README_LINES,
            "core_readme": None if core_state is None else {
                "over_lines": core_state["lines"] > CORE_README_LINES, "long_lines": core_state["long"],
                "headings_ok": core_state["headings_ok"]}}

    stopped: "list[tuple[str, list[str]]]" = []
    if start is None:
        print("基準が無い（Pull Request でない）ので、 Pull Request が増やした外れは照らしません"
              "（Pull Request では --base-ref で基準を渡す）。 数だけを出します")
    else:
        print(f"照らす Pull Request の変更: 足した・変えた Markdown {len(changed)}"
              f"（基準からの差〔{start[:12]} から HEAD〕。 消したファイルは見ない）")
        for rel, base_rel in changed.items():
            why = file_problems(root, start, rel, texts.get(rel, ""), core, base_rel)
            if why:
                stopped.append((rel, why))
        for rel, why in stopped:
            print(f"NG: {_shown(rel)}")
            for w in why:
                print(f"  - {w}")
    data.update(pr_checked=start is not None, pr_stopped=len(stopped) if start is not None else None)

    for rel in claude_over:
        print(f"今ある外れ: {_shown(rel)} が {len(texts[rel])} 字（{CLAUDE_MD_MAX} 字まで）")
    if readme_lines is not None and readme_lines > README_LINES:
        print(f"注意: 根の README.md が {readme_lines} 行（{README_LINES} 行が目安。 止めません）")
    if core_state is not None:
        print(f"Core の README: {core_state['lines']} 行（{CORE_README_LINES} 行まで）・{CORE_README_LINE_MAX} 字を超える行"
              f" {core_state['long']}・見出し {'合う' if core_state['headings_ok'] else '合わない'}")
    print(f"今ある外れ（HEAD の木。 数えるだけで止めません）: Markdown {len(files)}・{CLAUDE_MD_MAX} 字を超える CLAUDE.md"
          f" {len(claude_over)}・{CELL_MAX} 字を超える表の欄 {cells}・{LONG_LINE} 字を超える行 {longs}")
    print(counts_line(data))
    if stopped:
        print(f"結果: FAIL（Pull Request が外れを増やしたファイル {len(stopped)}）")
        print("  細部は本文の節かリンク先の文書へ移し、 1 つの事実は正本の 1 か所に書く（" + RULE + "）")
        return 1
    print("結果: PASS" + ("" if start is not None else "（照らす Pull Request の変更なし）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
