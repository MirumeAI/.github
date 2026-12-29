#!/usr/bin/env python3
"""**作業者の作業ルートへ写す Dataset の manifest を作り、 写す前と後を照らす**（MirumeAI/.github#734。 読むだけ）。

学習用の Dataset を作業者の作業ルートへ写すときに、 写す前と後の照らしに使う（MirumeAI/development-docs の
`03_customer_development/data_and_models.md` の「作業者の作業ルートへの写し」。 2026-12-29 の利用者の決定
MirumeAI/development-docs#1485 の WK-4-a: 写すのも消すのも、 案件の責任者の名指しと承認〔自分が責任者の案件は自分〕の
後に作業者本人〔人〕が行い、 照らしはこの道具で行う。 Claude Code は写さず、 消さない。 前は 630-2-a でホストの root）。

manifest は、 dir の中のファイルごとの sha256 と相対の道を、 道の順に `sha256sum` の形で並べたもの。 作り方は、 撮像側
（`MirumeAI/GDM-inspection-engine`）の `scripts/data_manifest.py` と同じで、 同じ dir で同じ manifest の sha256・
ファイルの数・大きさになる（System Release の記録の `dataset.manifest_sha256` と、 棚卸しの道具の hash とも同じ）。
撮像側の道具は Core の配布物に入らず、 写す作業者は撮像側の clone を持つとは限らないので、 この Repository
にも置く。 作り方を変えるときは、 両方を同じ PR の組で変える（試験は、 この道具の中の値を、 独りで作った期待の値と比べる）。

    # 写す前と後を 1 回で照らす（ファイルは書かない。 3 つの値が両方で同じなら OK）
    python3 scripts/platform/data_manifest.py <写し元の Dataset の dir> --compare <写した先の dir>

    # 1 つの dir の manifest を作る（撮像側の道具と同じ使い方）
    python3 scripts/platform/data_manifest.py <dir> --output <manifest の置き場>
    （manifest の sha256・ファイルの数・大きさが、 標準エラーに出る。 `--output -` なら標準出力へ）

**出すのは 3 つの値と OK・NG だけ。** 道・ファイルの名前・案件の値は、 標準エラーにも出さない（Issue に書くのは、
Dataset の ID と 3 つの値だけ。 道と一覧は書かない）。

**manifest は Git に置かない。** ファイルの名前に案件の値が入りうるので、 データの置き場の側（dir の外）に置く。
manifest を dir の中に置くと、 dir の hash が変わるので止める（標準出力を dir の中のファイルへ向けたときも止める）。

**読むだけ・途中のものを残さない。** dir の中のファイルを変えない。 読めない dir・ファイル、 中のリンク（manifest で
確かめられない）、 ファイルが 1 つも無い dir では、 manifest を書かずに止める。 置き場には、 書き終えたものを、
置き場がまだ無いときだけ置く（上書きしない）。 `__pycache__` と `.git` は数えない（撮像側の道具と同じ）。

終了コード: 0 = 書いた・両方が同じ、 1 = `--compare` で写す前と後が違う、 2 = 使い方の誤り・読めないもの・書けないもの
"""
from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
import tempfile
import unicodedata
from pathlib import Path

SKIP_DIRS = {"__pycache__", ".git"}


class Stop(Exception):
    pass


def _sha256(path: str) -> "tuple[str, int]":
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            h.update(block)
            n += len(block)
    return h.hexdigest(), n


def _name_ok(rel: str) -> bool:
    """manifest の 1 行に書ける道か。 改行などの制御の文字・逆スラッシュ（`sha256sum` が別の書き方に
    する）・UTF-8 でない名前は書けない。 全角の空白などは書ける。"""
    return ("\\" not in rel
            and not any(unicodedata.category(c) == "Cc" for c in rel)
            and not any(0xDC80 <= ord(c) <= 0xDCFF for c in rel))


def manifest(path: Path) -> "tuple[str, int, int]":
    """(manifest の本文, ファイルの数, 大きさ)。 本文の sha256 が、 棚卸しの道具の hash と同じになる。"""
    try:
        top = os.stat(path)
    except FileNotFoundError:
        raise Stop("manifest を作る道が無い") from None
    except OSError:
        raise Stop("manifest を作る道を読めない") from None
    entries: "list[tuple[str, str]]" = []
    size = 0

    def fail(e: OSError) -> None:
        raise e

    try:
        if stat.S_ISREG(top.st_mode):
            digest, size = _sha256(str(path))
            entries.append((path.name, digest))
        elif stat.S_ISDIR(top.st_mode):
            for d, dirs, names in os.walk(path, onerror=fail):
                base = Path(d).relative_to(path)
                keep = []
                for n in sorted(dirs):
                    if stat.S_ISLNK(os.lstat(os.path.join(d, n)).st_mode):
                        raise Stop("dir の中にリンクがある（manifest で確かめられない。 リンクの先の dir を渡す）")
                    if n not in SKIP_DIRS:
                        keep.append(n)
                dirs[:] = keep
                for n in sorted(names):
                    p = os.path.join(d, n)
                    mode = os.lstat(p).st_mode
                    if stat.S_ISLNK(mode):
                        raise Stop("dir の中にリンクがある（manifest で確かめられない。 リンクの先の dir を渡す）")
                    if stat.S_ISREG(mode):
                        digest, n_bytes = _sha256(p)
                        entries.append(((base / n).as_posix(), digest))
                        size += n_bytes
        else:
            raise Stop("manifest を作る道が dir でもファイルでもない")
    except OSError:
        raise Stop("dir の中に読めない dir かファイルがある（一部だけの manifest は書かない）") from None
    if not entries:
        raise Stop("ファイルが 1 つも無い（確かめられない manifest になる）")
    if any(not _name_ok(rel) for rel, _ in entries):
        raise Stop("改行などの制御の文字・逆スラッシュ・UTF-8 でない名前のファイルがある（manifest の行に書けない）")
    entries.sort()
    body = "".join(f"{digest}  {rel}\n" for rel, digest in entries)
    return body, len(entries), size


def _inside(p: str, root: Path) -> bool:
    rp, rr = os.path.realpath(p), os.path.realpath(root)
    return rp == rr or rp.startswith(rr.rstrip(os.sep) + os.sep)


def _stdout_path() -> "str | None":
    """標準出力のファイルの道（Linux の /proc から。 ファイルでなければ None）。"""
    try:
        target = os.readlink("/proc/self/fd/1")
    except OSError:
        return None
    return target if target.startswith("/") and os.path.isfile(target) else None


def _write_new(out: Path, data: bytes) -> None:
    """置き場がまだ無いときだけ、 書き終えた manifest を置く。 同じ dir の一時のファイルに書いて
    fsync してから、 `os.link` で置く（置き場があれば、 リンクでも止まる）。 どこで失敗しても、
    一時のファイルを消し、 書きかけを残さない。"""
    fd, tmp = tempfile.mkstemp(prefix=".manifest-", dir=str(out.parent))
    try:
        mask = os.umask(0)
        os.umask(mask)
        os.fchmod(fd, 0o666 & ~mask)
        with os.fdopen(fd, "wb") as fp:
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
        try:
            os.link(tmp, out)
        except FileExistsError:
            raise Stop("manifest の置き場にもうファイルかリンクがある（上書きしない）") from None
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _values(body: str, files: int, size: int) -> str:
    return f"manifest の sha256: {hashlib.sha256(body.encode('utf-8')).hexdigest()}・ファイル {files}・大きさ {size} バイト"


def compare(src: Path, dst: Path) -> "tuple[bool, str, str]":
    """(同じか, 写し元の 3 つの値の行, 写した先の 3 つの値の行)。 manifest の本文が同じなら、 3 つの値も同じ。"""
    a = manifest(src)
    b = manifest(dst)
    return a == b, _values(*a), _values(*b)


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="作業者へ写す Dataset の manifest を作り、 写す前と後を照らす（読むだけ）")
    ap.add_argument("path", help="manifest を作る dir（かファイル）。 --compare のときは写し元")
    out = ap.add_mutually_exclusive_group(required=True)
    out.add_argument("--output", help="manifest を書く場所（dir の外。 もうあれば止める）。 `-` なら標準出力")
    out.add_argument("--compare", help="写した先の dir。 写し元と 3 つの値を比べる（ファイルは書かない）")
    a = ap.parse_args(argv)
    target = Path(a.path)
    try:
        if a.compare is not None:
            same, src_line, dst_line = compare(target, Path(a.compare))
            print(f"写し元: {src_line}", file=sys.stderr)
            print(f"写した先: {dst_line}", file=sys.stderr)
            print("OK: 写す前と後の 3 つの値が同じ" if same else
                  "NG: 写す前と後が違う（写しを使わない）", file=sys.stderr)
            return 0 if same else 1
        if a.output == "-":
            out_path = _stdout_path()
            if out_path is not None and _inside(out_path, target):
                raise Stop("標準出力が dir の中のファイルを指している（dir の hash が変わる。 dir の外に置く）")
        elif _inside(a.output, target):
            raise Stop("manifest の置き場が dir の中にある（dir の hash が変わる。 dir の外に置く）")
        body, files, size = manifest(target)
        data = body.encode("utf-8")
        if a.output == "-":
            sys.stdout.buffer.write(data)
            sys.stdout.flush()
        else:
            _write_new(Path(a.output), data)
    except Stop as e:
        print(f"NG: {e}", file=sys.stderr)
        return 2
    except OSError:
        print("NG: manifest を書けない（書きかけは残していない）", file=sys.stderr)
        return 2
    print(_values(body, files, size), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
