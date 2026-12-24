#!/usr/bin/env python3
"""`guard_test_scope.py`（再利用 workflow の段「guard-main.sh の回帰テスト」の広さを決める道具。 #599）の試験。

守ること:
  ・全部の件を流す: 呼び手が MirumeAI/.github（大文字と小文字によらない）・呼び手の根が正本の根・呼び手のガードが正本のガードと
    バイトまで同じでない（無い・symlink・中身が違う）・正本のガードが無い
  ・呼び手の設定の件だけを流す: 呼び手のガードが正本のガードとバイトまで同じ（回帰テストの一部だけ流す形で、 件の組から何も
    選ばず、 組に分けない）。 本物の回帰テストで、 呼び手の設定のガードのフックが壊れていれば落ちる
  ・回帰テストの組の印（`GUARD_TEST_`・`_GUARD_TEST_`）は受け継がない。 回帰テストの終了コードを返す
  ・再利用 workflow の段は、 この道具で回帰テストを流し、 呼び手の Repository を環境変数で渡す。 ほかの段は回帰テストを流さない。
    正本の Repository の検査は、 再利用 workflow を使わずに全部の件を流す
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOL = HERE / "guard_test_scope.py"
sys.path.insert(0, str(HERE))

import guard_test_scope as G  # noqa: E402

#: 回帰テストの代わり（受けた環境を出し、 決めた終了コードで終わる）
STUB = ('#!/usr/bin/env bash\n'
        'echo "PART=${GUARD_TEST_PART-なし} JOBS=${GUARD_TEST_JOBS-なし} SHARD=${_GUARD_TEST_SHARD-なし} ROOT=$CI_ROOT"\n'
        'exit "${STUB_EXIT:-0}"\n')


class Base(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        self.canon = self.base / "validators"
        self.target = self.base / "target"
        self.put(self.canon, (ROOT / G.HOOK).read_bytes())
        self.put(self.target, (ROOT / G.HOOK).read_bytes())
        self.stub = self.base / "stub.sh"
        self.stub.write_text(STUB, encoding="utf-8")

    @staticmethod
    def put(root: Path, hook: bytes) -> None:
        (root / ".claude" / "hooks").mkdir(parents=True, exist_ok=True)
        (root / G.HOOK).write_bytes(hook)
        (root / G.MAIN).write_bytes((ROOT / G.MAIN).read_bytes())          # 入口と組の主の script（#597）
        shutil.copy(ROOT / ".claude" / "settings.json", root / ".claude" / "settings.json")

    def env(self, caller: str = "ExampleOrg/example-docs", **extra: str) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GUARD_TEST_", "_GUARD_TEST_"))}
        env.update(CI_ROOT=str(self.target), CANONICAL_ROOT=str(self.canon), CALLER_REPOSITORY=caller, **extra)
        return env

    def run_tool(self, test: "Path | None" = None, env: "dict | None" = None, timeout: int = 600):
        return subprocess.run([sys.executable, "-B", str(TOOL), str(test or self.stub)], env=env or self.env(),
                              capture_output=True, text=True, timeout=timeout)


class ScopeTest(Base):
    def test_a_caller_with_the_same_guard_runs_only_its_settings(self) -> None:
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/example-docs")[0], "caller")

    def test_the_canonical_repository_runs_everything(self) -> None:
        for caller in ("MirumeAI/.github", "mirumeai/.GITHUB"):
            with self.subTest(caller=caller):
                self.assertEqual(G.scope(self.target, self.canon, caller), ("all", "呼び手が MirumeAI/.github"))
        self.assertEqual(G.scope(self.canon, self.canon, "ExampleOrg/x")[0], "all")      # 根が同じ

    def test_a_different_hook_runs_everything(self) -> None:
        self.put(self.target, (ROOT / G.HOOK).read_bytes() + "# 違う\n".encode())
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x"), ("all", "呼び手のガードが正本のガードと違う"))

    def test_a_missing_or_linked_hook_runs_everything(self) -> None:
        (self.target / G.HOOK).unlink()
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "all")
        os.symlink(self.canon / G.HOOK, self.target / G.HOOK)             # 中身は同じでも、 symlink は照らさない
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "all")
        (self.target / G.HOOK).unlink()
        (self.target / G.HOOK).mkdir()
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "all")

    def test_a_missing_canonical_hook_runs_everything(self) -> None:
        (self.canon / G.HOOK).unlink()
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x"), ("all", "正本のガードを読めない"))

    def test_the_main_script_is_compared_with_the_hook(self) -> None:
        """入口が同じでも、 主の script（#597）が違う・無い・symlink なら全部の件を流す。 正本の主が無くても全部"""
        (self.target / G.MAIN).write_bytes((ROOT / G.MAIN).read_bytes() + b"# x\n")
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x"),
                         ("all", "呼び手のガードの主の scriptが正本のガードの主の scriptと違う"))
        (self.target / G.MAIN).unlink()
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "all")
        os.symlink(self.canon / G.MAIN, self.target / G.MAIN)
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "all")
        (self.target / G.MAIN).unlink()
        (self.target / G.MAIN).write_bytes((ROOT / G.MAIN).read_bytes())
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x")[0], "caller")
        (self.canon / G.MAIN).unlink()
        self.assertEqual(G.scope(self.target, self.canon, "ExampleOrg/x"), ("all", "正本のガードの主の scriptを読めない"))


class CommandLineTest(Base):
    def test_the_caller_part_is_passed_and_inherited_marks_are_not(self) -> None:
        env = self.env(GUARD_TEST_PART="1/2", GUARD_TEST_JOBS="8", _GUARD_TEST_SHARD="0/2")
        p = self.run_tool(env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"PART={G.CALLER_PART} JOBS=1 SHARD=なし ROOT={self.target}", p.stdout)
        self.assertIn("呼び手の設定の件だけを流します（呼び手のガードが正本のガードとバイトまで同じ", p.stdout)
        self.put(self.target, "# 違うガード\n".encode())
        p = self.run_tool(env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"PART=なし JOBS=なし SHARD=なし ROOT={self.target}", p.stdout)
        self.assertIn("全部の件を流します（呼び手のガードが正本のガードと違う）", p.stdout)

    def test_the_canonical_caller_gets_every_case(self) -> None:
        p = self.run_tool(env=self.env("MirumeAI/.github", GUARD_TEST_PART="1/2"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("PART=なし JOBS=なし", p.stdout)

    def test_the_exit_code_comes_back(self) -> None:
        for code in ("1", "2"):
            with self.subTest(code=code):
                self.assertEqual(self.run_tool(env=self.env(STUB_EXIT=code)).returncode, int(code))

    def test_it_stops_without_its_inputs(self) -> None:
        for drop in ("CI_ROOT", "CANONICAL_ROOT"):
            with self.subTest(drop=drop):
                env = self.env()
                del env[drop]
                p = self.run_tool(env=env)
                self.assertEqual(p.returncode, 2, p.stderr)
                self.assertNotIn("PART=", p.stdout)
        p = self.run_tool(test=self.base / "no-test.sh")
        self.assertEqual(p.returncode, 2, p.stderr)
        p = subprocess.run([sys.executable, "-B", str(TOOL)], env=self.env(), capture_output=True, text=True)
        self.assertEqual(p.returncode, 2, p.stderr)


class RealGuardTest(Base):
    """本物の回帰テストを、 呼び手の設定の件だけ流す（件の組からは何も選ばない。 呼び手の設定が壊れていれば落ちる）。"""

    TEST = HERE / "test_guard_main.sh"

    def test_the_settings_of_the_caller_are_checked(self) -> None:
        p = self.run_tool(self.TEST)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        last = p.stdout.rstrip().splitlines()[-1]
        self.assertRegex(last, r"^合格 [1-9][0-9]* / 不合格 0（一部だけ: 件の組 9999/9999 と呼び手の設定の件。 全部の件数ではない）$")
        self.assertIn("組の数: 1", p.stdout)
        self.assertIn("== Repository の設定のフックは、 ガードを動かせないときに拒否する ==", p.stdout)
        # 件の組からは選ばない（呼び手の設定の件の数だけ。 Bash と Edit の 3 件ずつと、 フックの数の 1 件）
        self.assertEqual(last.split()[1], "7")

    def test_broken_settings_of_the_caller_fail(self) -> None:
        settings = self.target / ".claude" / "settings.json"
        data = json.loads(settings.read_text(encoding="utf-8"))
        data["hooks"]["PreToolUse"] = [e for e in data["hooks"]["PreToolUse"] if e.get("matcher") != "Bash"]
        settings.write_text(json.dumps(data), encoding="utf-8")
        p = self.run_tool(self.TEST)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(".claude/settings.json のガードのフックの数（Bash 0・Edit 1", p.stdout)


class WorkflowTest(unittest.TestCase):
    """再利用 workflow の段はこの道具で回帰テストを流し、 正本の Repository の検査は全部の件を流す。"""

    def test_the_reusable_step_runs_the_tool(self) -> None:
        # 段の行で読む（PyYAML の無い手元でも流せる。 段の中身は注釈を除いた行）
        text = (ROOT / ".github/workflows/basic-checks-reusable.yml").read_text(encoding="utf-8")
        # 段は checks の job の中だけで読む（次の job〔製品の job。 #648〕の頭の行を、 checks の最後の段に混ぜない）
        checks = re.split(r"\n  [A-Za-z_][A-Za-z0-9_-]*:\n", text.split("\n  checks:\n", 1)[1], maxsplit=1)[0]
        steps = [[ln.strip() for ln in ("      - name:" + s).splitlines() if ln.strip() and not ln.strip().startswith("#")]
                 for s in checks.split("\n      - name:")[1:]]
        mine = [s for s in steps if s[0] == "- name: guard-main.sh の回帰テスト"]
        self.assertEqual(mine, [["- name: guard-main.sh の回帰テスト",
                                 "if: ${{ inputs.run-guard-test }}",
                                 "env:",
                                 "CI_ROOT: ${{ github.workspace }}/target",
                                 "CANONICAL_ROOT: ${{ github.workspace }}/validators",
                                 "CALLER_REPOSITORY: ${{ github.repository }}",
                                 "run: python validators/scripts/ci/guard_test_scope.py validators/scripts/ci/test_guard_main.sh"]])
        others = [s for s in steps if s is not mine[0]]
        self.assertFalse([s for s in others if "test_guard_main.sh" in " ".join(s)])
        self.assertEqual(text.count("test_guard_main.sh"), 1)
        # 写しの照合の段（ガードが正本とバイトまで同じかの照らし）は残る
        self.assertTrue([s for s in steps if "run: python validators/scripts/ci/copy_sync_check.py" in s])

    def test_the_canonical_repository_runs_every_case_itself(self) -> None:
        text = (ROOT / ".github/workflows/basic-checks.yml").read_text(encoding="utf-8")
        self.assertIn("        run: bash scripts/ci/test_guard_main.sh\n", text)
        self.assertNotIn("basic-checks-reusable.yml@", text)


if __name__ == "__main__":
    unittest.main()
