#!/usr/bin/env python3
"""試験の venv に置く `kill(-1)` を断る守り（`kill_guard.py`。 #667）の試験。

**本物の合図は送らない**: 守りの照らしは、 偽物の `os`（合図を記録するだけ）を包んで確かめる。 別の処理で確かめる試験は、
守りが入ったかを名前で見るだけで、 合図の関数を呼ばない（守りが壊れていても、 流した利用者の処理に届かない）。
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import kill_guard  # noqa: E402


def _fake_os():
    """合図を記録するだけの `os` の代わり。"""
    sent = []
    fake = types.SimpleNamespace(kill=lambda pid, sig: sent.append(("kill", pid, sig)),
                                 killpg=lambda pgid, sig: sent.append(("killpg", pgid, sig)))
    return fake, sent


class InstallTest(unittest.TestCase):

    def test_kill_minus_one_is_refused(self) -> None:
        """`kill(-1, 合図)` と `killpg(1, 合図)` は断る。 偽物の番号（数に直すと 1）も断る。"""
        fake, sent = _fake_os()
        self.assertTrue(kill_guard.install(fake))
        for call in (lambda: fake.kill(-1, 15), lambda: fake.kill(-1, 9), lambda: fake.killpg(1, 15),
                     lambda: fake.killpg(mock.MagicMock(), 15), lambda: fake.killpg(mock.MagicMock().pid, 9),
                     lambda: fake.killpg(True, 15)):
            with self.assertRaises(PermissionError):
                call()
        self.assertEqual(sent, [], "kill(-1) にあたる合図を送った")

    def test_other_signals_pass(self) -> None:
        """ほかの番号と合図 0（届くかを見るだけ）は、 今までどおり送る。 数に直せない値は本物に任せる。"""
        fake, sent = _fake_os()
        kill_guard.install(fake)
        fake.kill(12345, 15)
        fake.killpg(12345, 15)
        fake.kill(-1, 0)
        fake.killpg(1, 0)
        fake.kill(-12345, 15)
        fake.kill("x", 15)
        self.assertEqual(sent, [("kill", 12345, 15), ("killpg", 12345, 15), ("kill", -1, 0), ("killpg", 1, 0),
                                ("kill", -12345, 15), ("kill", "x", 15)])

    def test_installs_once(self) -> None:
        """2 度包まない（印で見分ける）。"""
        fake, _ = _fake_os()
        self.assertTrue(kill_guard.install(fake))
        first = fake.killpg
        self.assertFalse(kill_guard.install(fake))
        self.assertIs(fake.killpg, first)

    def test_importing_the_tool_does_not_wrap(self) -> None:
        """道具の読み込み（名前が `kill_guard`）では `os` を包まない（守りの入っていない処理で、 名前を見るだけ）。

        この試験を流す venv には、 検査の道具が守りを置いているので、 site を読まない処理（`-S`）で確かめる。"""
        code = ("import sys, os; sys.path.insert(0, " + repr(str(HERE)) + "); import kill_guard; "
                "print(os.kill.__module__ != kill_guard.MODULE, getattr(os, kill_guard.MARK, False))")
        p = subprocess.run([sys.executable, "-S", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split(), ["True", "False"])


class PlaceTest(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kill-guard-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def _venv(self, ver: str = "3.10") -> Path:
        sp = self.tmp / "venv" / "lib" / f"python{ver}" / "site-packages"
        sp.mkdir(parents=True)
        return sp

    def test_places_the_module_and_the_line(self) -> None:
        sp = self._venv()
        self.assertEqual(kill_guard.place(self.tmp / "venv"), [sp])
        self.assertEqual((sp / f"{kill_guard.MODULE}.py").read_text(encoding="utf-8"),
                         (HERE / "kill_guard.py").read_text(encoding="utf-8"))
        self.assertEqual((sp / f"{kill_guard.MODULE}.pth").read_text(encoding="utf-8"), f"import {kill_guard.MODULE}\n")
        self.assertEqual(sorted(p.name for p in sp.iterdir()), [f"{kill_guard.MODULE}.pth", f"{kill_guard.MODULE}.py"],
                         "一時のファイルが残った")

    def test_places_again_and_fixes_a_changed_copy(self) -> None:
        """置き直す（中身が同じなら書かない・違えば直す）。 sitecustomize は触らない。"""
        sp = self._venv()
        (sp / "sitecustomize.py").write_text("X = 1\n", encoding="utf-8")
        kill_guard.place(self.tmp / "venv")
        mod = sp / f"{kill_guard.MODULE}.py"
        before = mod.stat().st_mtime_ns
        kill_guard.place(self.tmp / "venv")
        self.assertEqual(mod.stat().st_mtime_ns, before, "同じ中身を書き直した")
        mod.write_text("# 壊した\n", encoding="utf-8")
        kill_guard.place(self.tmp / "venv")
        self.assertEqual(mod.read_text(encoding="utf-8"), (HERE / "kill_guard.py").read_text(encoding="utf-8"))
        self.assertEqual((sp / "sitecustomize.py").read_text(encoding="utf-8"), "X = 1\n")

    def test_no_site_packages(self) -> None:
        (self.tmp / "venv").mkdir()
        self.assertEqual(kill_guard.place(self.tmp / "venv"), [])

    def test_the_python_of_the_venv_wraps_at_start(self) -> None:
        """置いた site-packages を読む Python は、 起動の時に `os.kill`・`os.killpg` を包む（名前を見るだけ。 合図は送らない）。"""
        sp = self._venv(f"{sys.version_info[0]}.{sys.version_info[1]}")
        kill_guard.place(self.tmp / "venv")
        code = ("import site, os; site.addsitedir(" + repr(str(sp)) + "); "
                "print(os.kill.__module__, os.killpg.__module__, getattr(os, " + repr(kill_guard.MARK) + ", False))")
        p = subprocess.run([sys.executable, "-S", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split(), [kill_guard.MODULE, kill_guard.MODULE, "True"])


class ToolsPlaceTest(unittest.TestCase):
    """正本の検査と先に流す検査が、 試験を流す venv に守りを置く（ソースを読むだけ）。"""

    def _calls(self, path: Path, func: str) -> "list[str]":
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == func)
        return [ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)]

    def test_the_verification_places_before_each_run_step(self) -> None:
        tree = ast.parse((HERE / "run_required_verification.py").read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_run_step")
        lines = {ast.unparse(n.func): n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call)}
        self.assertIn("_kill_guard_module().place", lines)
        self.assertLess(lines["_kill_guard_module().place"], lines["_start"], "段を起こした後に置いている")

    def test_the_scoped_check_places_in_its_venv(self) -> None:
        self.assertIn("kill_guard.place", self._calls(HERE / "scoped_check.py", "_main"))


if __name__ == "__main__":
    unittest.main()
