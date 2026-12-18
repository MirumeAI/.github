#!/usr/bin/env python3
"""個人の Claude Code の設定に、 MirumeAI の共通の command と、 command が呼ぶ道具を置く。

**なぜ要るか。** 共通の command（`/issue`・`/pr`・`/branch`・`/experiment`・`/customer-request`・`/docs-sync`）と、
command が呼ぶ道具（Issue Form の道具 `issue-form.sh` と、 作業の置き場を作る道具 `work-setup.py`）の正本は、
この Repository（`MirumeAI/.github`）の `.claude/` にある。 前は各 Repository に写して同期していて、 写しの同期の Pull Request の多くが command だけの物だった（development-docs#966。 #405）。
個人の設定に、 この clone の正本へのリンクを置けば、 どの Repository・フォルダで起動しても同じ command が使え、
clone を pull すれば新しくなる（Reviewer の定義を個人の `agents/` に置く development-docs の
`install-org-rules.py` と同じ形）。

置く物（名前は変えない。 `/issue` などで呼ぶ）:
  ・この clone で git が追跡している `.claude/commands/*.md` → 個人の設定の `commands/`
  ・`.claude/scripts/issue-form.sh`・`.claude/scripts/work-setup.py` → 個人の設定の `scripts/`（command は
    `bash ~/.claude/scripts/issue-form.sh`・`python3 ~/.claude/scripts/work-setup.py` で呼ぶので、 個人の設定は
    `~/.claude` に置く。 道具を足したら、 各自が流し直すまで個人の設定に無い）
  追跡していない・無視されたファイルと、 下のフォルダのファイルは置かない。

**既定はリンク、 `--copy` で写し。** Claude Code が `commands/` の中のリンクを読むかは、 Claude Code の文書に
書かれていない（文書がリンクを読むと書くのは skill のフォルダだけ）。 新しいセッションで `/issue` などが出なければ、
`--copy` で流し直して写しに替える（写しの最後の行に印を付けて見分ける。 写しは clone を pull しても新しくならない
ので、 pull したら `--copy` で流し直す）。 `--copy` を付けずに流し直すと、 写しをリンクに戻す。

**読み込み元の clone は、 main のまま・変更なしで置く。** リンクは clone の作業中のファイルを指すので、 その clone で
枝を切り替えたり書き換えたりすると、 review を通っていない手順が、 すべての Repository の Claude Code に効いてしまう。
そこで、 この clone が main で、 commit していない変更が無いときだけ置く（外すのはいつでもできる）。 `.github` の作業は、
別の worktree か別の clone で行う。 **この道具は人が自分で流す**（すべての Repository の Claude Code に効く手順を変える
操作なので、 Agent に本物の個人の設定へ流させない）。

**ほかの物は変えない。** 同じ名前で、 この道具が置いた物でない command・道具（自分で書いたファイル・別の所を指す
リンク）があれば、 何も置かずに止まる。 置いた物は、 この clone の正本の追跡しているファイルを同じ名前で指すリンク・
`.claude/commands/`（道具は `.claude/scripts/`）の下の同じ名前を絶対の道で指す先の無いリンク（clone を動かす前・正本から
消えた物）・印のある写しで見分ける（名前の違うリンクは、 正本を指していても置いた物と見なさない）。 何度流しても同じ。
clone から消えた command のリンクは、 流し直すと外す（写しは消さずに知らせる）。 `--uninstall` は、 この道具が置いた物
だけを外す（写しは、 この clone にある名前の物だけ。 ほかは知らせる）。 一時のファイルは、 ほかの物と重ならない名前で
作り、 既にある物は消さない。

**`--check` は照らすだけ（何も書き換えない）**（#417）。 この clone の正本の追跡している物ごとに、 個人の設定に
同じ形で置かれているかを見る。 写しが正本の今の中身と違う（pull の後に `--copy` で流し直していない）・リンクの先が
正本でない（clone を動かした・別の所を指す）・置かれていない・この道具の置いた物でない物が同じ名前にある、 のどれかが
あれば、 名前と理由を出して終了コード 1、 無ければ 0。 正本に無い物の写しとリンクは、 置くときと同じく知らせるだけ
（終了コードに数えない）。 読み込み元の clone が main でない・変更があるときは、 置くときと同じく止まる（終了コード 1）。

    python3 .claude/scripts/install-org-commands.py              # 置く（リンク）
    python3 .claude/scripts/install-org-commands.py --copy       # 写しで置く（リンクが読まれないとき）
    python3 .claude/scripts/install-org-commands.py --dry-run    # 置く・外す物を見せるだけ
    python3 .claude/scripts/install-org-commands.py --uninstall  # 置いた物を外す
    python3 .claude/scripts/install-org-commands.py --check      # 置いた物が正本の今の中身と同じかを照らすだけ

clone を動かしたら入れ直す。 共通ルールと Reviewer の定義は development-docs の `install-org-rules.py`、 ガードは
`install-user-hooks.py` が入れる。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数を外す（MirumeAI/.github#292。 hook や `git rebase -x` から
# 流すと、 この clone でなく、 受け継いだ GIT_DIR の指すほかの Repository の枝と変更を確かめてしまう）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

ROOT = Path(__file__).resolve().parents[2]
#: (置く物の呼び名, この clone の置き場, 個人の設定の中の置き場の名前, 置く物の名前〔None は `*.md` の全部〕)
KINDS = (
    ("command", ROOT / ".claude" / "commands", "commands", None),
    ("道具", ROOT / ".claude" / "scripts", "scripts", ("issue-form.sh", "work-setup.py")),
)
#: 写しを見分ける印（写しの最後の行に付ける。 道具が付けるだけで、 正本のファイルには無い）
MARK_KEY = "MirumeAI/.github の install-org-commands.py が置いた写し"
MARK_NOTE = "。 手で直さない（clone を pull したら --copy で流し直す）"


class Stop(Exception):
    pass


def mark_line(name: str) -> bytes:
    text = MARK_KEY + MARK_NOTE
    return (f"<!-- {text} -->" if name.endswith(".md") else f"# {text}").encode("utf-8") + b"\n"


def copy_bytes(src: Path) -> bytes:
    """写しの中身（正本の中身の後に印の行）。"""
    data = src.read_bytes()
    if data and not data.endswith(b"\n"):
        data += b"\n"
    return data + mark_line(src.name)


def _git(*args: str) -> "tuple[int, str]":
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)
    except OSError:
        raise Stop("git を動かせません") from None
    return r.returncode, os.fsdecode(r.stdout)


def check_clone() -> None:
    """この道具が MirumeAI/.github の clone の中にあるか。"""
    if not ((ROOT / ".github" / "ISSUE_TEMPLATE").is_dir() and (ROOT / "scripts" / "ci" / "basic_checks.py").is_file()):
        raise Stop(f"この道具が MirumeAI/.github の clone の中にありません: {ROOT}")


def check_main_and_clean() -> None:
    """読み込み元の clone が main で、 追跡しているファイルに変更が無いか。"""
    rc, branch = _git("symbolic-ref", "--quiet", "--short", "HEAD")
    branch = branch.strip()
    if rc != 0 or branch != "main":
        raise Stop(f".github の clone が main ではありません（{branch or '枝の外'}）: {ROOT}。 "
                   "読み込み元の clone は main のまま置き、 作業は別の worktree か clone で行ってください")
    rc, changes = _git("status", "--porcelain=v1", "--untracked-files=no")
    if rc != 0 or changes.strip():
        raise Stop(f".github の clone に commit していない変更があります: {ROOT}。 "
                   "読み込み元の clone には変更を置かず、 作業は別の worktree か clone で行ってください")


def tracked(src_dir: Path, names: "tuple | None") -> "list[Path]":
    """この clone で git が追跡している、 置く物（追跡していない・無視されたファイルと、 下のフォルダの物は入れない）。"""
    rel = src_dir.relative_to(ROOT).as_posix()
    spec = [f"{rel}/{n}" for n in names] if names else [f"{rel}/*.md"]
    rc, out = _git("ls-files", "-z", "--", *spec)
    if rc != 0:
        raise Stop(f"この clone で追跡している物を数えられません: {ROOT}")
    found = [ROOT / n for n in out.split("\0") if n]
    return sorted(p for p in found if p.parent == src_dir)   # pathspec の * は / もまたぐ


def our_link(dst: Path, src_dir: Path, names: "set[str]") -> bool:
    """この道具が置いたリンクか。 どちらも、 リンクの名前と指す先の名前が同じときだけ:
      ・この clone の正本の、 git が追跡しているファイル（`names`）を指す
      ・先の無いリンクで、 `.claude/<置き場の名前>/` の下の同じ名前を絶対の道で指す（clone を動かす前・正本から
        消えた物）
    名前の違うリンク（自分で別名を付けた物）は、 正本を指していても置いた物と見なさない。"""
    if not dst.is_symlink():
        return False
    t = Path(os.readlink(dst))
    if t.name != dst.name:
        return False
    if t.parent == src_dir and t.name in names:
        return True
    return (not dst.exists() and t.is_absolute()
            and t.parent.name == src_dir.name and t.parent.parent.name == ".claude")


def our_copy(dst: Path) -> bool:
    """この道具が置いた写しか（最後の行に印がある普通のファイル）。"""
    if dst.is_symlink() or not dst.is_file():
        return False
    try:
        lines = dst.read_bytes().rstrip(b"\n").split(b"\n")
    except OSError:
        return False
    return MARK_KEY.encode("utf-8") in lines[-1]


def candidates(dst_dir: Path, names: "tuple | None") -> "list[Path]":
    """個人の設定の置き場で、 この道具が置いた物でありうる物（外す・知らせるために見る）。"""
    if not dst_dir.is_dir():
        return []
    if names:
        return [dst_dir / n for n in names if (dst_dir / n).exists() or (dst_dir / n).is_symlink()]
    return sorted(dst_dir.glob("*.md"))


def make_plan(claude_dir: Path, install: bool, copy: bool) -> "tuple[list, list]":
    """置く・外す物の計画と、 知らせる物。 計画は ("link" | "copy", 置く道, 正本) と ("remove", 置いた道, None)。
    **計画を全部作ってから置く**（止まるときは何も変えない）。"""
    plan: list = []
    stale: list = []
    for _, src_dir, sub, names in KINDS:
        dst_dir = claude_dir / sub
        srcs = tracked(src_dir, names)
        if names and install and len(srcs) != len(names):
            raise Stop(f"この clone に、 置く道具がありません（{', '.join(names)}）: {src_dir}")
        known = {src.name for src in srcs}
        keep = set()
        for src in srcs if install else []:
            if src.is_symlink() or not src.is_file():
                raise Stop(f"この clone の正本が、 普通のファイルではないので、 何もしません: {src}")
            dst = dst_dir / src.name
            keep.add(src.name)
            if copy:
                if our_copy(dst) and dst.read_bytes() == copy_bytes(src):
                    continue
            elif dst.is_symlink() and os.readlink(dst) == str(src):
                continue
            if (dst.exists() or dst.is_symlink()) and not (our_link(dst, src_dir, known) or our_copy(dst)):
                raise Stop(f"同じ名前の物が、 この道具の置いた物ではないので、 何もしません: {dst}"
                           "（自分の物なら名前を変えるか、 外してから流し直してください）")
            plan.append(("copy" if copy else "link", dst, src))
        for dst in candidates(dst_dir, names):
            if dst.name in keep:
                continue
            if our_link(dst, src_dir, known) or (not install and dst.name in known and our_copy(dst)):
                plan.append(("remove", dst, None))
            elif our_copy(dst):
                stale.append(dst)
    return plan, stale


def check(claude_dir: Path) -> "tuple[list[str], list[str], int]":
    """`--check`: 個人の設定に置いた物が、 この clone の正本の今の中身と同じ形か（**何も書き換えない**。 #417）。
    `(違う物, 知らせるだけの物, 照らした数)` を返す。 違う物は「呼び名 名前: 理由: 道」の形。

    同じ形は、 置くときに「変えるものはありません」となる形（リンクは正本を同じ道の文字で指す。 写しは正本の今の中身に
    印の行を付けた物）。 写しとリンクのどちらで置いたかは、 物ごとに見る。"""
    problems: "list[str]" = []
    notes: "list[str]" = []
    count = 0
    for kind, src_dir, sub, names in KINDS:
        dst_dir = claude_dir / sub
        srcs = tracked(src_dir, names)
        if names and len(srcs) != len(names):
            raise Stop(f"この clone に、 置く道具がありません（{', '.join(names)}）: {src_dir}")
        known = {src.name for src in srcs}
        for src in srcs:
            if src.is_symlink() or not src.is_file():
                raise Stop(f"この clone の正本が、 普通のファイルではないので、 照らしません: {src}")
            count += 1
            dst = dst_dir / src.name
            if dst.is_symlink():
                target = os.readlink(dst)
                why = None if target == str(src) else f"リンクの先が正本でない（先: {target}）"
            elif not dst.exists():
                why = "置かれていない"
            elif our_copy(dst):
                why = None if dst.read_bytes() == copy_bytes(src) else "写しが正本の今の中身と違う（古い）"
            else:
                why = "この道具の置いた物でない物が、 同じ名前にある"
            if why:
                problems.append(f"{kind} {src.name}: {why}: {dst}")
        for dst in candidates(dst_dir, names):
            if dst.name in known:
                continue
            if our_link(dst, src_dir, known):
                notes.append(f"正本に無い物のリンクが残っています（流し直すと外します）: {dst}")
            elif our_copy(dst):
                notes.append(f"clone に無い物の写しが残っています（要らなければ消してください）: {dst}")
    return problems, notes, count


def _make_temp(dst: Path, make) -> Path:
    """dst と同じフォルダに、 ほかの物と重ならない一時の名前（`.<名前>.<乱数>.tmp`。 `*.md` に当たらない）で作る。
    **既にある物は消さない**（持ち主を確かめられないため。 重なれば別の名前で作り直す）。"""
    for _ in range(10):
        tmp = dst.with_name(f".{dst.name}.{secrets.token_hex(8)}.tmp")
        try:
            make(tmp)
        except FileExistsError:
            continue
        return tmp
    raise FileExistsError(f"一時の名前を作れません: {dst.parent}")


def _write_new(path: Path, data: bytes) -> None:
    """無いときだけ作って書く（既にあれば FileExistsError）。 書けなければ、 作った物を消す。"""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except BaseException:
        path.unlink()
        raise


def apply(plan: list) -> "list[str]":
    """計画のとおりに置く・外す。 置くときは一時の名前で作ってから置き換える。 したことを返す。"""
    done = []
    for op, dst, src in plan:
        if op == "remove":
            dst.unlink()
            done.append(f"外した: {dst}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if op == "link":
            tmp = _make_temp(dst, lambda t: os.symlink(src, t))
            how = "リンク"
        else:
            tmp = _make_temp(dst, lambda t: _write_new(t, copy_bytes(src)))
            how = "写し"
        try:
            if op == "copy":
                shutil.copymode(src, tmp)
            os.replace(tmp, dst)
        except BaseException:
            tmp.unlink()
            raise
        done.append(f"{how}: {dst} → {src}")
    return done


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="個人の Claude Code の設定に、 MirumeAI の共通の command と、 command が呼ぶ道具を置く")
    ap.add_argument("--claude-dir", default=str(Path.home() / ".claude"),
                    help="個人の設定の場所（既定: ~/.claude。 command が ~/.claude/scripts/ の道具を呼ぶので変えない）")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--copy", action="store_true", help="リンクでなく写しで置く（リンクが読まれないとき）")
    how.add_argument("--uninstall", action="store_true", help="この道具が置いた物を外す")
    how.add_argument("--check", action="store_true",
                     help="置いた物が正本の今の中身と同じかを照らすだけ（何も書き換えない。 違えば終了コード 1）")
    ap.add_argument("--dry-run", action="store_true", help="置く・外す物を見せるだけ")
    args = ap.parse_args(argv)
    claude_dir = Path(args.claude_dir).expanduser()
    try:
        check_clone()
        if not args.uninstall:
            check_main_and_clean()
        if args.check:
            return say_check(claude_dir, *check(claude_dir))
        plan, stale = make_plan(claude_dir, not args.uninstall, args.copy)
    except Stop as e:
        print(e, file=sys.stderr)
        return 1
    if not plan:
        print(f"変えるものはありません（{claude_dir}）")
    elif args.dry_run:
        for op, dst, src in plan:
            print(f"外します: {dst}" if op == "remove" else
                  f"{'リンク' if op == 'link' else '写し'}で置きます: {dst} → {src}")
    else:
        try:
            for line in apply(plan):
                print(line)
        except OSError as e:
            print(f"置く・外す途中で止まりました（{type(e).__name__}: {e}）。 置き場を確かめてから流し直してください"
                  "（リンクを張れない所なら --copy で流す）", file=sys.stderr)
            return 1
    for d in stale:
        print(f"clone に無い物の写しが残っています（要らなければ消してください）: {d}")
    if plan and not args.dry_run and not args.uninstall:
        print("Claude Code の新しいセッションを開き、 / を打って /issue などが出ることを確かめてください。 出なければ、 "
              "--copy で流し直して写しに替えます（写しは clone を pull したら流し直す）")
    return 0


def say_check(claude_dir: Path, problems: "list[str]", notes: "list[str]", count: int) -> int:
    """`--check` の結果を出す。 違う物があれば 1、 無ければ 0。"""
    if problems:
        print(f"個人の設定に置いた物に、 正本の今の中身と違う物があります（{len(problems)} 件／{count} 件。 {claude_dir}）:")
        for p in problems:
            print(f"  {p}")
        print("直すには、 この clone（main）で install-org-commands.py を流し直してください（写しで置いたなら --copy を"
              "付ける）。 この道具の置いた物でない物は、 名前を変えるか外してから流し直します")
    else:
        print(f"個人の設定に置いた物は、 正本の今の中身と同じです（{count} 件。 {claude_dir}）")
    for n in notes:
        print(n)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
