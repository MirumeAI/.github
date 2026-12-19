"""`python -m case_package` の入口（`src/case_package/__main__.py`）の試験（MirumeAI/.github#550）。

開発の venv の道具（`MirumeAI/.github` の `dev/make_venvs.py`）は、 venv を作った後に `python -I -m <パッケージ> doctor`
で製品のパッケージを確かめる。 `__main__.py` が無いと、 そこで止まる。 Core と PyYAML を使わない。
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
MAIN = SRC / "case_package" / "__main__.py"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from case_package import cli      # noqa: E402


class MainTest(unittest.TestCase):
    def test_python_m_runs_the_command(self) -> None:
        """`python -m <パッケージ>` で命令が流れる（`--version` は PyYAML も Core も要らない）。"""
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        r = subprocess.run([sys.executable, "-B", "-m", "case_package", "--version"], cwd=SRC, env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(cli.PROG, r.stdout)

    def test_main_only_calls_cli_main(self) -> None:
        """`__main__.py` は `cli.main` を読み込んで呼ぶだけ（ほかを読み込まない。 Core の読み込みの守りは `cli.main` が持つ）。"""
        tree = ast.parse(MAIN.read_text(encoding="utf-8"))
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertEqual([(n.module, [a.name for a in n.names]) for n in imports],
                         [("case_package.cli", ["main"])])
        calls = [n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        self.assertEqual(sorted(calls), ["SystemExit", "main"])


if __name__ == "__main__":
    unittest.main()
