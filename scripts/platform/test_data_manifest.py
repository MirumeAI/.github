#!/usr/bin/env python3
"""作業者へ写す Dataset の manifest の道具（`data_manifest.py`）の試験（MirumeAI/.github#734）。

確かめること: manifest の本文と 3 つの値が、 独りで作った期待の値（`sha256sum` の形）と同じ・数えない dir・
止める物（リンク・空・書けない名前・dir の中の置き場・もうある置き場）・写す前と後の比べ（同じなら 0、 違えば 1）・
出力に道とファイルの名前を出さないこと。

作り物のファイルの名前は、 実在しない物（`名前に入れた語*`）にする。
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import data_manifest as M  # noqa: E402

SECRET = "名前に入れた語"


def _put(root: Path, files: "dict[str, bytes]") -> None:
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def _expect(files: "dict[str, bytes]") -> "tuple[str, int, int]":
    """`sha256sum` の形の本文を、 道具と別に作る（道の順・2 つの空白・行の終わりの改行）。"""
    rows = sorted((rel, hashlib.sha256(data).hexdigest()) for rel, data in files.items())
    body = "".join(f"{digest}  {rel}\n" for rel, digest in rows)
    return body, len(rows), sum(len(d) for d in files.values())


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)

    def run_main(self, *argv: str) -> "tuple[int, str, str]":
        out, err = io.StringIO(), io.StringIO()

        class _Out:
            buffer = io.BytesIO()

            @staticmethod
            def flush() -> None:
                pass

        fake = _Out()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            real = sys.stdout
            sys.stdout = fake  # type: ignore[assignment]
            try:
                rc = M.main(list(argv))
            finally:
                sys.stdout = real
        return rc, fake.buffer.getvalue().decode("utf-8") + out.getvalue(), err.getvalue()


class ManifestTest(_Base):
    FILES = {"a.txt": b"a\n", f"sub/{SECRET}.bin": b"\x00\x01\x02", "sub/deep/z.png": b"z" * 10}

    def test_body_and_values_match_sha256sum_form(self) -> None:
        src = self.base / "src"
        _put(src, self.FILES)
        self.assertEqual(M.manifest(src), _expect(self.FILES))

    def test_skip_dirs_are_not_counted(self) -> None:
        src = self.base / "src"
        _put(src, {**self.FILES, "__pycache__/x.pyc": b"p", ".git/HEAD": b"h", "sub/__pycache__/y.pyc": b"q"})
        self.assertEqual(M.manifest(src), _expect(self.FILES))

    def test_a_single_file(self) -> None:
        f = self.base / "one.bin"
        f.write_bytes(b"abc")
        self.assertEqual(M.manifest(f), _expect({"one.bin": b"abc"}))

    def test_stops(self) -> None:
        empty = self.base / "empty"
        (empty / "sub").mkdir(parents=True)
        with self.assertRaises(M.Stop):
            M.manifest(empty)
        with self.assertRaises(M.Stop):
            M.manifest(self.base / "nothing")
        link = self.base / "link"
        _put(link, {"a.txt": b"a"})
        os.symlink(link / "a.txt", link / "b.txt")
        with self.assertRaises(M.Stop):
            M.manifest(link)
        dlink = self.base / "dlink"
        _put(dlink, {"a.txt": b"a"})
        os.symlink(link, dlink / "d")
        with self.assertRaises(M.Stop):
            M.manifest(dlink)
        bad = self.base / "bad"
        _put(bad, {"a\nb.txt": b"a"})
        with self.assertRaises(M.Stop):
            M.manifest(bad)


class OutputTest(_Base):
    def test_writes_a_new_file_and_prints_only_values(self) -> None:
        src = self.base / f"{SECRET}-src"
        files = {f"{SECRET}.txt": b"abc"}
        _put(src, files)
        out = self.base / "m.txt"
        rc, _, err = self.run_main(str(src), "--output", str(out))
        self.assertEqual(rc, 0, err)
        body, n, size = _expect(files)
        self.assertEqual(out.read_text(encoding="utf-8"), body)
        self.assertIn(f"manifest の sha256: {hashlib.sha256(body.encode()).hexdigest()}・ファイル {n}・大きさ {size} バイト",
                      err)
        self.assertNotIn(SECRET, err)

    def test_does_not_overwrite_and_does_not_write_inside(self) -> None:
        src = self.base / "src"
        _put(src, {"a.txt": b"a"})
        out = self.base / "m.txt"
        out.write_text("前の物", encoding="utf-8")
        rc, _, err = self.run_main(str(src), "--output", str(out))
        self.assertEqual(rc, 2)
        self.assertIn("上書きしない", err)
        self.assertEqual(out.read_text(encoding="utf-8"), "前の物")
        rc, _, err = self.run_main(str(src), "--output", str(src / "m.txt"))
        self.assertEqual(rc, 2)
        self.assertIn("dir の中", err)
        self.assertFalse((src / "m.txt").exists())
        self.assertEqual([p.name for p in self.base.iterdir() if p.name.startswith(".manifest-")], [])

    def test_stdout(self) -> None:
        src = self.base / "src"
        files = {"a.txt": b"a"}
        _put(src, files)
        rc, out, err = self.run_main(str(src), "--output", "-")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, _expect(files)[0])

    def test_output_and_compare_are_exclusive(self) -> None:
        src = self.base / "src"
        _put(src, {"a.txt": b"a"})
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            M.main([str(src)])
        self.assertEqual(cm.exception.code, 2)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            M.main([str(src), "--output", "-", "--compare", str(src)])
        self.assertEqual(cm.exception.code, 2)


class CompareTest(_Base):
    FILES = {f"{SECRET}/a.png": b"a" * 3, "b.txt": b"bb"}

    def setUp(self) -> None:
        super().setUp()
        self.src, self.dst = self.base / f"{SECRET}-src", self.base / f"{SECRET}-dst"
        _put(self.src, self.FILES)
        _put(self.dst, self.FILES)

    def check(self, want_rc: int, want: str) -> str:
        rc, out, err = self.run_main(str(self.src), "--compare", str(self.dst))
        self.assertEqual(rc, want_rc, err)
        self.assertEqual(out, "")
        self.assertIn(want, err)
        self.assertNotIn(SECRET, err)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), sorted([self.src.name, self.dst.name]))
        return err

    def test_same(self) -> None:
        err = self.check(0, "OK: 写す前と後の 3 つの値が同じ")
        body, n, size = _expect(self.FILES)
        line = f"manifest の sha256: {hashlib.sha256(body.encode()).hexdigest()}・ファイル {n}・大きさ {size} バイト"
        self.assertIn(f"写し元: {line}", err)
        self.assertIn(f"写した先: {line}", err)

    def test_changed_byte(self) -> None:
        (self.dst / "b.txt").write_bytes(b"bc")
        self.check(1, "NG: 写す前と後が違う")

    def test_extra_file(self) -> None:
        _put(self.dst, {"extra.txt": b""})
        self.check(1, "NG: 写す前と後が違う")

    def test_renamed_file(self) -> None:
        (self.dst / "b.txt").rename(self.dst / "c.txt")
        self.check(1, "NG: 写す前と後が違う")

    def test_unreadable_copy_stops(self) -> None:
        rc, _, err = self.run_main(str(self.src), "--compare", str(self.base / "nothing"))
        self.assertEqual(rc, 2)
        self.assertNotIn(SECRET, err)


if __name__ == "__main__":
    unittest.main()
