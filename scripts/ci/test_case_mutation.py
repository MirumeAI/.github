#!/usr/bin/env python3
"""顧客 Repository の変異の表を正本の clone から流す道具（`case_mutation.py`）の試験（#446）。

一時の dir に作った偽の顧客 Repository（雛形と同じく `src/` の製品のパッケージと、 `__init__.py` の無い
`tests/product/` の試験）で確かめる。 本物の顧客 Repository・案件のフォルダは読まない。

守ること:
  ・表は実行せず、 字と括弧のデータとして読む（import・ほかの文・名前・f 文字列・呼び出しは断り、 表の中のコードは動かない）
  ・行は 5 つの字。 壊すファイルと `script:` の道は根からの道だけ（絶対の道・`..`・`.git/` の下を断る）。 正本の写しを
    壊す先にしない。 検査は unittest の名前か `script:<.sh か .py>`。 説明は 1 行で重ねない。 置換前は空でなく置換後と違う
  ・表が無い・リンク・行が無い・git の作業ツリーでないときは、 何も流さずに止まる（終了コード 2）。 `--list` は流さない
  ・壊すのは一時の写しの上だけで、 顧客 Repository は変わらない。 流す間に作業ツリーが変わったら不合格
  ・捉えた行だけなら合格で、 commit していない変更が無いときだけ記録の行（head・行の数・表の sha256）を出す。 commit して
    いない変更は写しに入れて流す。 捉えなかった行があれば不合格で、 記録の行を出さない
  ・試験は流す人の umask によらず 022 で流し、 終わったら元に戻す。 作業ツリーの中の置き場を渡しても、 根で流す
  ・雛形の表を、 この道具が読め、 行の壊すファイルと置換前が雛形にある
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("case_mutation_under_test", HERE / "case_mutation.py")
CM = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CM)

#: 雛形の変異の表
TEMPLATE_TABLE = ROOT / "templates" / "customer-project" / CM.TABLE_PATH

GUARD = "def ok(x):\n    return x > 0\n"
TEST_GUARD = ("import sys\nimport unittest\nfrom pathlib import Path\n\n"
              "sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))\n\n"
              "from case_pkg.guard import ok  # noqa: E402\n\n\n"
              "class GuardTest(unittest.TestCase):\n"
              "    def test_negative_is_refused(self):\n"
              "        self.assertFalse(ok(-1))\n")
#: 守りを確かめない試験（壊しても通る）
TEST_OTHER = "import unittest\n\n\nclass OtherTest(unittest.TestCase):\n    def test_nothing(self):\n        pass\n"
#: 流す umask を確かめる試験
TEST_UMASK = ("import os\nimport unittest\n\n\nclass UmaskTest(unittest.TestCase):\n"
              "    def test_umask_is_022(self):\n"
              "        m = os.umask(0)\n        os.umask(m)\n        self.assertEqual(m, 0o22)\n")
#: 環境変数で渡した道（元の作業ツリーの中）に書く試験（流す間に作業ツリーが変わる形）
TOUCH_VAR = "CASE_MUTATION_TEST_TOUCH"
TEST_TOUCH = ("import os\nimport unittest\nfrom pathlib import Path\n\n\nclass TouchTest(unittest.TestCase):\n"
              "    def test_touch(self):\n"
              f"        p = os.environ.get({TOUCH_VAR!r})\n"
              "        if p:\n            Path(p).write_text('x', encoding='utf-8')\n")

GUARD_TEST = "tests.product.test_guard.GuardTest.test_negative_is_refused"
ROW = ("守り: 負の数も通す", "src/case_pkg/guard.py", "    return x > 0\n", "    return True\n", GUARD_TEST)


def table_text(rows, head: str = '"""表。"""\n') -> str:
    """表のファイルの中身（行は字の並びの形で書く）。"""
    return head + "\nMUTATIONS = [\n" + "".join(f"    {tuple(r)!r},\n" for r in rows) + "]\n"


def git(root: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                       capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise AssertionError(f"git {args}: {p.stderr}")
    return p.stdout


class _Case:
    """一時の dir の偽の顧客 Repository（git。 製品のパッケージ・試験・変異の表を commit した物）。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.repo = self.tmp / "repo"
        self.write("src/case_pkg/__init__.py", "")
        self.write("src/case_pkg/guard.py", GUARD)
        self.write("tests/product/test_guard.py", TEST_GUARD)
        self.write("tests/product/test_other.py", TEST_OTHER)
        self.write("tests/product/test_umask.py", TEST_UMASK)
        self.write("tests/product/test_touch.py", TEST_TOUCH)
        self.write(CM.TABLE_PATH, table_text([ROW]))
        git(self.repo, "init", "-q")
        self.commit()

    def write(self, rel: str, text: str) -> Path:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def commit(self) -> str:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "c")
        return git(self.repo, "rev-parse", "HEAD").strip()

    def main(self, *args: str, repo: "Path | None" = None) -> "tuple[int, str, str]":
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CM.main(["--repo", str(repo or self.repo), *args])
        return code, out.getvalue(), err.getvalue()

    def status(self) -> str:
        return git(self.repo, "status", "--porcelain", "--untracked-files=all")


class TableFormTest(_Case, unittest.TestCase):
    """表の読み方と行の形の照らし（試験は流さない）。"""

    def read(self, text: str) -> list:
        p = self.write(CM.TABLE_PATH, text)
        return CM.read_table(p)

    def test_the_table_is_read_as_data_and_never_run(self) -> None:
        self.assertEqual(self.read(table_text([ROW])), [ROW])
        marker = self.tmp / "ran"
        for text in (
                # 代入のほかの文（import・呼び出し）
                "import os\n" + table_text([ROW], head=""),
                table_text([ROW]) + f"__import__('pathlib').Path({str(marker)!r}).write_text('x')\n",
                # 名前・f 文字列・呼び出し
                "X = 'a'\n" + table_text([ROW], head=""),
                'MUTATIONS = [(f"{1}", "a.py", "b", "c", "t")]\n',
                "MUTATIONS = [ROW]\n",
                f"MUTATIONS = [__import__('pathlib').Path({str(marker)!r}).write_text('x') and ()]\n",
                # 名前の違う代入・表が無い
                "TABLE = []\n", '"""説明だけ。"""\n'):
            with self.subTest(text=text):
                with self.assertRaises(CM.Stop):
                    self.read(text)
                self.assertFalse(marker.exists(), "表の中のコードが動いた")

    def test_rows_have_five_strings(self) -> None:
        for row in (ROW[:4], (*ROW, "x"), ("a", "b.py", "c", "d", 1), "abcde"):
            with self.subTest(row=row):
                self.assertIn("5 つの字", "\n".join(CM.row_problems([row])))
        self.assertEqual(CM.row_problems([ROW, list(ROW[:1]) + ["src/case_pkg/x.py", *ROW[2:]]]),
                         ["2 行目: 説明が 1 行目と同じです（行ごとに違える）"])

    def test_paths_must_stay_in_the_repository(self) -> None:
        self.assertIn("絶対の道", "\n".join(CM.row_problems([(ROW[0], "/etc/x.py", *ROW[2:])])))
        for rel in ("src/../../x.py", "../x.py", "./src/x.py", "src//x.py", "src/x.py/", "src\\x.py", "",
                    ".git/config", "src/\0x.py"):
            with self.subTest(rel=rel):
                self.assertTrue(any("壊すファイルを根からの道で" in p for p in CM.row_problems([(ROW[0], rel, *ROW[2:])])))
                self.assertTrue(any("script: の道を根からの道で" in p
                                    for p in CM.row_problems([(*ROW[:4], f"script:{rel}")])), rel)
        ok = [(ROW[0], "src/case_pkg/.hidden/x.py", *ROW[2:]), ("b", "deploy/x.sh", *ROW[2:4], "script:tests/run_x.sh")]
        self.assertEqual(CM.row_problems(ok), [])

    def test_the_canonical_copies_are_not_targets(self) -> None:
        for rel in (".claude/hooks/guard-main.sh", "scripts/ci/test_guard_main.sh", "deploy/bundle/install_venvs.py"):
            with self.subTest(rel=rel):
                self.assertIn(rel, CM.copy_sync_check.SHARED + CM.copy_sync_check.RETIRED)
                self.assertIn("正本の写し", "\n".join(CM.row_problems([(ROW[0], rel, *ROW[2:])])))

    def test_checks_are_test_names_or_scripts(self) -> None:
        for check in (GUARD_TEST, f"{GUARD_TEST} tests.product.test_other", "script:tests/run.sh",
                      "script:tests/run.py"):
            with self.subTest(check=check):
                self.assertEqual(CM.row_problems([(*ROW[:4], check)]), [])
        for check, word in (("tests.a;rm", "unittest の名前"), ("", "unittest の名前"), ("tests..a", "unittest の名前"),
                            ("-k x", "unittest の名前"), ("script:tests/run.txt", ".sh か .py")):
            with self.subTest(check=check):
                self.assertIn(word, "\n".join(CM.row_problems([(*ROW[:4], check)])))

    def test_labels_and_replacements(self) -> None:
        for row, word in (((" ", *ROW[1:]), "説明は空にせず"), (("a\nb", *ROW[1:]), "説明は空にせず"),
                          ((*ROW[:2], "", *ROW[3:]), "置換前が空"),
                          ((*ROW[:2], ROW[2], ROW[2], ROW[4]), "置換前と置換後が同じ")):
            with self.subTest(row=row):
                self.assertIn(word, "\n".join(CM.row_problems([row])))

    def test_the_template_table_reads(self) -> None:
        """雛形の表は、 この道具がデータとして読め、 行の形の照らしを通り、 流し方としてこの道具を示す。 行の壊すファイルは
        雛形にあり、 置換前がそのファイルにちょうど 1 つある（雛形の試験を直して表を直し忘れると、 雛形から作った案件で
        流すまで分からない）。 行を流して試験が落ちるかは、 ここでは見ない（雛形を写した git の作業ツリーで、 この道具を
        流して確かめる）。"""
        rows = CM.read_table(TEMPLATE_TABLE)
        self.assertEqual(CM.row_problems(rows), [])
        template = TEMPLATE_TABLE.parents[1]
        for label, rel, before, _after, _check in rows:
            with self.subTest(row=label):
                self.assertEqual((template / rel).read_text(encoding="utf-8").count(before), 1)
        text = TEMPLATE_TABLE.read_text(encoding="utf-8")
        self.assertIn("scripts/ci/case_mutation.py --repo", text)
        self.assertFalse(text.startswith("\ufeff"))


class RunTest(_Case, unittest.TestCase):
    """偽の顧客 Repository で流す。"""

    def test_a_caught_row_passes_and_prints_the_record_line(self) -> None:
        head = git(self.repo, "rev-parse", "HEAD").strip()
        guard = (self.repo / "src/case_pkg/guard.py").read_bytes()
        code, out, err = self.main()
        self.assertEqual(code, 0, out + err)
        self.assertIn("は落ちた", out)
        lines = [ln for ln in out.splitlines() if ln.startswith(CM.RECORD_HEAD)]
        self.assertEqual(len(lines), 1, out)
        digest = __import__("hashlib").sha256((self.repo / CM.TABLE_PATH).read_bytes()).hexdigest()
        for word in (f"head {head}", f"{CM.TABLE_PATH} の 1 行（sha256 {digest[:16]}）", "umask 022"):
            self.assertIn(word, lines[0])
        self.assertNotIn(str(self.repo), out + err, "顧客 Repository の道を出した")
        # 顧客 Repository は変わらない
        self.assertEqual(self.status(), "")
        self.assertEqual((self.repo / "src/case_pkg/guard.py").read_bytes(), guard)

    def test_a_row_that_is_not_caught_fails_without_a_record_line(self) -> None:
        self.write(CM.TABLE_PATH, table_text([(*ROW[:4], "tests.product.test_other.OtherTest.test_nothing")]))
        self.commit()
        code, out, err = self.main()
        self.assertEqual(code, 1, out + err)
        self.assertIn("**通ってしまった**", out)
        self.assertIn("合格ではありません（終了コード 1）", out)
        self.assertNotIn(CM.RECORD_HEAD, out)

    def test_uncommitted_changes_are_run_but_give_no_record_line(self) -> None:
        # commit した守りには置換前の字が無く、 作業ツリーの変更にだけある（写しに入れて流す）
        self.write("src/case_pkg/guard.py", "def ok(x):\n    return x >= 1\n")
        self.commit()
        self.write("src/case_pkg/guard.py", GUARD)
        code, out, err = self.main()
        self.assertEqual(code, 0, out + err)
        self.assertIn("commit していない変更あり", out)
        self.assertIn("記録の行は出しません", out)
        self.assertNotIn(CM.RECORD_HEAD, out)

    def test_a_change_to_the_tree_during_the_run_fails(self) -> None:
        self.write(CM.TABLE_PATH, table_text([(*ROW[:4], f"{GUARD_TEST} tests.product.test_touch")]))
        self.commit()
        with mock.patch.dict(os.environ, {TOUCH_VAR: str(self.repo / "touched.txt")}):
            code, out, err = self.main()
        self.assertEqual(code, 1, out + err)
        self.assertIn("流す間に、 作業ツリー（HEAD か git status）が変わりました", out)
        self.assertNotIn(CM.RECORD_HEAD, out)

    def test_the_checks_run_with_umask_022_and_it_is_restored(self) -> None:
        self.write(CM.TABLE_PATH, table_text([(*ROW[:4], f"{GUARD_TEST} tests.product.test_umask")]))
        self.commit()
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        code, out, err = self.main()
        now = os.umask(0o077)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(now, 0o077, "流した後に umask を元に戻していない")

    def test_a_subdirectory_runs_at_the_root(self) -> None:
        code, out, err = self.main(repo=self.repo / "src")
        self.assertEqual(code, 0, out + err)
        self.assertIn(CM.RECORD_HEAD, out)


class StopTest(_Case, unittest.TestCase):
    """流せないときは、 何も流さずに止まる（終了コード 2）。"""

    def assert_stops(self, got, word: str) -> None:
        code, out, err = got
        self.assertEqual(code, 2, out + err)
        self.assertIn(word, err)
        self.assertNotIn("壊す前の確かめ", out, "止まらずに流した")

    def test_the_repository_must_be_a_git_work_tree(self) -> None:
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assert_stops(self.main(repo=plain), "--repo が git の作業ツリーではありません")
        self.assert_stops(self.main(repo=self.tmp / "none"), "置き場を渡してください")

    def test_the_table_must_be_a_file_in_the_repository(self) -> None:
        table = self.repo / CM.TABLE_PATH
        outside = self.tmp / "outside.py"
        outside.write_text(table_text([ROW]), encoding="utf-8")
        table.unlink()
        self.assert_stops(self.main(), "表（tests/mutation_table.py）がありません")
        table.symlink_to(outside)
        self.assert_stops(self.main(), "リンクも受けません")

    def test_an_empty_table_is_refused_and_list_says_so(self) -> None:
        self.write(CM.TABLE_PATH, table_text([]))
        self.commit()
        self.assert_stops(self.main(), "行がありません")
        code, out, err = self.main("--list")
        self.assertEqual(code, 0, out + err)
        self.assertIn("の 0 行", out)

    def test_a_table_with_bad_rows_runs_nothing(self) -> None:
        self.write(CM.TABLE_PATH, table_text([ROW, (ROW[0], "../x.py", *ROW[2:])]))
        self.assert_stops(self.main(), "2 行目: 説明が 1 行目と同じ")
        self.assert_stops(self.main("--list"), "壊すファイルを根からの道で書きます")

    def test_list_reads_without_running(self) -> None:
        code, out, err = self.main("--list")
        self.assertEqual(code, 0, out + err)
        self.assertIn("1. 守り: 負の数も通す", out)
        self.assertIn(f"src/case_pkg/guard.py を壊すと {GUARD_TEST} が落ちるはず", out)
        self.assertNotIn("壊す前の確かめ", out)
        self.assertNotIn(CM.RECORD_HEAD, out)


if __name__ == "__main__":
    unittest.main()
