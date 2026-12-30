#!/usr/bin/env python3
"""変異の確かめの仕組み（`mutation_engine.py`）の試験。

**この file も写し。** 正本は `MirumeAI/.github` の `scripts/ci/test_mutation_engine.py`。 正本の Required
Verification と各 Core の試験の段で流し、 各 Core の変異の job は、 仕組み自身を壊す行（`ENGINE_MUTATIONS`）で
ここの試験が落ちることを確かめる。 Core に固有のもの（変異の表・括弧の確かめの読み方・workflow の変異の job・
秒の表）は、 各 Core の試験（`tests/ci/test_mutation_baseline.py`）が見る（MirumeAI/.github#206）。

守ること（小さな偽のリポジトリで確かめる）:
  ・壊す前から落ちる検査があれば、 壊さずに失敗を返し、 どれが落ちたかを言う。 通る検査なら壊して確かめる。
    まとめて流すと落ち 1 つずつなら通るときは、 まとめた実行で落ちた試験の名前を出す（subTest の値は出さない。 #388）。
    まとめた実行の終了コードと、 落ちた試験ごとの落ちた所（ファイル・行・関数と例外の名前）も出し、 試験の中の値と文は
    出さず、 手元の道は記号にする（#625）。 外から止める試験は、 落ちたら仕組みの出力の末尾と終了コードを失敗の文に出す
  ・通ってしまった行・壊す対象が見つからない行・壊す先のファイルが無い行は失敗。 通ってしまった行は、 何が
    起きたのか（出力の末尾）を出す。 行ごとに写しを元へ戻す。 検査ごとの一時の作業ルートを渡して消し、
    バイトコードを書かせない。 `script:` の `.sh` は bash で流す
  ・写しは git の一覧から作り、 写しも git にする。 git で読めないときは Core の決めた除き方で写す
  ・表を分けて流すとき（`--part K/N`）は、 その部分の行だけを流し、 分けた部分を合わせると表の行を 1 度ずつ
    流す。 同じ検査の行をまとめ、 秒の表で部分の時間をそろえる。 表が壊れていても、 どの行も 1 度ずつ流す
  ・当てると読めなくなる変異（Python・シェル・JSON・YAML・画面の script と .js の括弧・systemd の単位）は、
    壊して流す前に表の誤りとして止める。 括弧を見ないのは、 行の試験が**すべて**括弧の確かめの試験のとき
    だけ（#206 の 5-a）。 見なかった種類は言う
  ・試験を読み込めずに落ちた行と、 試験の流し手が結果を書けずに止まった行は、 守りが効いたと数えない
    （#206 の 4-a）
  ・行と壊す前の確かめの検査が上限を過ぎたら、 処理の組（子の子も）ごと止めて名指しし、 落ちた・通ってしまったと
    分けて数え、 残りの行を流し、 合格にしない（終了コード 3。 守りの不合格もあれば 1）。 止めた後は写しを作り直す。
    終わった検査が残した子も止める。 外から止められたときも、 検査の組を止めて片付ける。 行の結果と準備の秒は、
    その場で書き出す。 文法の確かめは、 その部分の行だけを見る（#475）
  ・秒の表を作る道具は、 変異の道具が出す結果の行（前の PDM の言い方も）を読む
  ・workflow の変異の job の形（部分の漏れ・分け方・job の違い）を照らす
  ・仕組み自身を壊す行（`ENGINE_MUTATIONS`）は、 どれも壊す先を見つけ、 当てても読め、 照らす試験がここにある
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "mutation_engine.py"
_spec = importlib.util.spec_from_file_location("mutation_engine_under_test", ENGINE)
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)

GUARD = "def ok(x):\n    return x > 0\n"
TEST_GUARD = ("import unittest\nfrom pkg.guard import ok\n\n\n"
              "class T(unittest.TestCase):\n"
              "    def test_negative_is_refused(self):\n"
              "        self.assertFalse(ok(-1))\n")

#: 偽の Core の、 括弧の確かめを持つ画面の試験（字句の確かめと、 括弧の対応そのものを確かめる試験のクラス）
BRACKET_CHECKER = '''import re
import unittest

SCRIPT_RE = re.compile(r"<script>(.*?)</script>", re.S)
_PAIRS = {")": "(", "]": "[", "}": "{"}


def bracket_error(text):
    stack = []
    for ch in text:
        if ch in "([{":
            stack.append(ch)
        elif ch in _PAIRS:
            if not stack or stack.pop() != _PAIRS[ch]:
                return f"'{ch}' に対応する括弧が無い"
    return f"'{stack[-1]}' が閉じていない" if stack else None


class BalancedTest(unittest.TestCase):
    def test_balanced(self):
        self.assertIsNone(bracket_error("f(){ return [1]; }"))


class OtherTest(unittest.TestCase):
    def test_other(self):
        pass
'''

BRACKETS = E.Brackets(where="checks/brackets.py", tests=("checks.brackets.BalancedTest",),
                      js=lambda m, s: m.bracket_error(s), scripts=lambda m: m.SCRIPT_RE)


class _Repo:
    """小さな偽のリポジトリ（git ではないので、 写しは予備の除き方で作る）。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.repo = self.tmp / "repo"
        # 正本の検査の道具の段の中で流しても、 道具の機械の混み具合の測りで上限を延ばさない（#607。 延ばす試験は
        # StretchTest が自分の測りを置く）
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(E.LOAD_ENV, None)
        self.write("pkg/__init__.py", "")
        self.write("pkg/guard.py", GUARD)
        self.write("test_guard.py", TEST_GUARD)

    def write(self, rel: str, text: str) -> Path:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def table(self, rows, **kw):
        return E.Table(rows=tuple(rows), root=self.repo, seconds=self.tmp / "seconds.json", **kw)

    def main(self, check: str = "test_guard", argv: "list[str] | None" = None, rows=None, **kw
             ) -> "tuple[int, str]":
        rows = rows or [("守り: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", check)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = E.main(argv, self.table(rows, **kw))
        return code, out.getvalue()


class BaselineTest(_Repo, unittest.TestCase):
    """壊す前の確かめと、 行の流し方。"""

    def test_a_check_that_fails_before_breaking_stops_the_run(self) -> None:
        self.write("test_needs_missing.py", "import a_module_that_is_not_installed  # noqa: F401\n")
        code, out = self.main("test_needs_missing")
        self.assertEqual(code, 1, out)
        self.assertIn("test_needs_missing: 壊す前から落ちる", out, "どの検査が落ちたかを言っていない")
        self.assertNotIn("は落ちた", out, "壊す前から落ちる検査で、 守りが効いたと数えた")

    def test_a_script_check_that_fails_before_breaking_stops_the_run(self) -> None:
        self.write("tool.py", "import sys\nsys.exit(1)\n")
        code, out = self.main("script:tool.py")
        self.assertEqual(code, 1, out)
        self.assertIn("script:tool.py: 壊す前から落ちる", out)
        self.assertNotIn("は落ちた", out)

    def test_checks_that_fail_only_together_name_the_failed_tests(self) -> None:
        """まとめて流すと落ち、 1 つずつなら通る検査は、 今のとおり壊さずに止め、 まとめた実行で落ちた試験を名指しする
        （#388）。 試験が自分で出した `FAIL:` の行は名前と取り違えず、 subTest の値は出さない。"""
        self.write("test_pair_a.py", "import builtins\nimport unittest\n\n\nclass A(unittest.TestCase):\n"
                                     "    def test_a(self):\n        builtins.mirume_pair = True\n")
        self.write("test_pair_b.py", "import builtins\nimport unittest\n\n\nclass B(unittest.TestCase):\n"
                                     "    def test_b(self):\n"
                                     "        print('\\nFAIL: not_a_test_name')\n"
                                     "        with self.subTest(value='value_of_the_test'):\n"
                                     "            self.assertFalse(getattr(builtins, 'mirume_pair', False))\n\n"
                                     "    def test_c(self):\n"
                                     "        if getattr(builtins, 'mirume_pair', False):\n"
                                     "            raise RuntimeError('mixed')\n")
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_a"),
                ("守り 2: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_b")]
        # Python 3.11 から、 unittest は試験の名前の括弧の中に、 クラスでなく試験まで書く
        name = (lambda m: f"{m} (test_pair_b.B.{m})") if sys.version_info >= (3, 11) else (lambda m: f"{m} (test_pair_b.B)")
        code, out = self.main(rows=rows)
        self.assertEqual(code, 1, out)
        self.assertIn("NG: 壊す前から落ちる検査があります（1 件）", out)
        self.assertNotRegex(out, r"(?m)^  (?:OK |NG |TO ) ", "壊す前の確かめで落ちたのに、 壊して流した")
        self.assertIn("  まとめて回すと落ちる（1 つずつなら通る。 テスト同士の混ざり方を見てください）。 "
                      "まとめた実行で落ちた試験（2 件）:\n"
                      f"      | ERROR: {name('test_c')}\n      | FAIL: {name('test_b')}\n", out,
                      "まとめた実行で落ちた試験を名指ししていない")
        self.assertNotIn("not_a_test_name", out, "試験が出した行を、 落ちた試験の名前と取り違えた")
        self.assertNotIn("value_of_the_test", out, "subTest の値を出した")
        # 名前の行が無ければ、 無いと言う（合否は変えない）
        self.assertIn("落ちた試験の行（FAIL:・ERROR:）が無い", E._failed_together([]))

    def test_checks_that_fail_only_together_record_where_they_failed(self) -> None:
        """まとめて流すと落ち 1 つずつなら通るときは、 まとめた実行の終了コードと、 落ちた試験ごとの落ちた所（写しの中の
        ファイル・行・関数）と例外の名前を出す。 例外の文・assert の文・subTest の値は出さない（#625）。"""
        self.write("test_pair_a.py", "import builtins\nimport unittest\n\n\nclass A(unittest.TestCase):\n"
                                     "    def test_a(self):\n        builtins.mirume_pair = True\n")
        self.write("test_pair_b.py", "import builtins\nimport unittest\n\n\nclass B(unittest.TestCase):\n"
                                     "    def test_b(self):\n"
                                     "        with self.subTest(value='value_of_the_test'):\n"
                                     "            self.assertFalse(getattr(builtins, 'mirume_pair', False), 'text_of_the_assert')\n\n"
                                     "    def test_c(self):\n"
                                     "        if getattr(builtins, 'mirume_pair', False):\n"
                                     "            raise RuntimeError('text_of_the_error')\n")
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_a"),
                ("守り 2: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_b")]
        code, out = self.main(rows=rows)
        self.assertEqual(code, 1, out)
        self.assertIn("      | まとめた実行の終了コード 1。 落ちた所（試験の中の値と文は出さない。 手元の道は記号）:\n", out)
        self.assertRegex(out, r"      \| ERROR: test_c \(test_pair_b\.B[.a-z_]*\)\n(      \|   .*\n)*"
                              r"      \|   <写し>/test_pair_b\.py:12（test_c）\n      \|   → RuntimeError\n")
        self.assertRegex(out, r"      \| FAIL: test_b \(test_pair_b\.B[.a-z_]*\)\n(      \|   .*\n)*"
                              r"      \|   <写し>/test_pair_b\.py:8（test_b）\n      \|   → AssertionError\n")
        for word in ("text_of_the_error", "text_of_the_assert", "value_of_the_test", str(self.tmp), tempfile.gettempdir()):
            self.assertNotIn(word, out, "試験の中の文と値・手元の道を出した")

    def test_failure_places_keep_only_places_and_names(self) -> None:
        """落ちた所は、 試験ごとに内側から 12 まで・試験は 10 件まで。 道は記号にし、 例外の文は出さない（#625）。"""
        sep, dash = "=" * 70, "-" * 70
        copy = self.tmp / "copy"
        inner = [f'  File "{copy}/pkg/m{i}.py", line {i + 1}, in f{i}\n    secret_line_{i}()' for i in range(20)]
        block = "\n".join([sep, "ERROR: test_x (pkg.test_m.T) [secret_subtest] (value=1)", dash,
                           "Traceback (most recent call last):",
                           f'  File "{sys.prefix}/lib/subprocess.py", line 5, in wait\n    x()',
                           '  File "/elsewhere/deep/tool.py", line 7, in run\n    y()',
                           '  File "relative/mod.py", line 9, in g\n    z()',
                           *inner, "subprocess.TimeoutExpired: Command 'secret_command' timed out after 20 seconds",
                           "secret_continued_line: more", "",
                           "During handling of the above exception, another exception occurred:", "",
                           "Traceback (most recent call last):",
                           f'  File "{copy}/pkg/test_m.py", line 3, in test_x\n    w()',
                           "AssertionError: secret_assert", ""])
        got = E.failure_places(block + "\n" + dash + "\nRan 1 test in 0.1s\n", copy)
        self.assertEqual(got[0], "ERROR: test_x (pkg.test_m.T)")
        self.assertEqual(len(got), 1 + E.PLACES_FRAMES + 1, got)
        self.assertEqual(got[-2], "  <写し>/pkg/test_m.py:3（test_x）")
        self.assertEqual(got[-1], "  → subprocess.TimeoutExpired → AssertionError")
        self.assertIn("  <写し>/pkg/m19.py:20（f19）", got)
        self.assertNotIn("  <写し>/pkg/m0.py:1（f0）", got, "内側から 12 までにしていない")
        self.assertNotIn("secret", "\n".join(got))
        self.assertNotIn(str(copy), "\n".join(got))
        # Python の置き場・ほかの絶対の道・相対の道
        few = E.failure_places(block.replace("\n".join(inner) + "\n", ""), copy)
        self.assertIn("  <python>/lib/subprocess.py:5（wait）", few)
        self.assertIn("  <道>/tool.py:7（run）", few)
        self.assertIn("  relative/mod.py:9（g）", few)
        # 試験は 10 件まで
        many = E.failure_places("\n".join([block] * 12), copy)
        self.assertEqual(sum(1 for ln in many if ln.startswith("ERROR: ")), E.PLACES_TESTS)
        self.assertEqual(many[-1], "（ほかに落ちた試験の所は出さない。 10 件まで）")

    def test_a_check_that_passes_is_still_used_to_break(self) -> None:
        code, out = self.main("test_guard")
        self.assertEqual(code, 0, out)
        self.assertIn("test_guard は落ちた", out)

    def test_a_part_runs_only_its_rows(self) -> None:
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り 2: -1 も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard")]
        code, out = self.main("test_guard", ["--part", "2/2"], rows)
        self.assertEqual(code, 0, out)
        self.assertIn("守り 2", out)
        self.assertNotIn("守り 1", out, "ほかの部分の行も流した")
        self.assertIn("OK: 表を 2 に分けた 2 番目（1 件）の守りについて", out)
        self.assertNotIn("すべての守り", out, "部分だけを流したのに、 すべての守りと言った")
        # 秒の表に無い検査の数を言う（表を作り直す目安）
        self.assertIn("秒の表に無い検査: 1 個", out)

    def test_the_whole_table_says_every_guard(self) -> None:
        code, out = self.main("test_guard")
        self.assertEqual(code, 0, out)
        self.assertIn("OK: すべての守りについて", out)

    def test_a_row_that_passes_fails_and_says_what_happened(self) -> None:
        self.write("test_weak.py", "import unittest\n\n\nclass T(unittest.TestCase):\n"
                                   "    def test_nothing(self):\n        pass\n")
        code, out = self.main("test_weak")
        self.assertEqual(code, 1, out)
        self.assertIn("test_weak は**通ってしまった**", out)
        self.assertIn("test_weak が落ちなかった（この守りを検証していない）", out)
        self.assertRegex(out, r"(?m)^        \| Ran 1 test", "通ってしまった行で、 何が起きたのかを出していない")

    def test_a_row_whose_target_is_gone_is_a_failure(self) -> None:
        rows = [("守り: 書き方が変わった", "pkg/guard.py", "return x >= 0", "return True", "test_guard"),
                ("守り: ファイルが無い", "pkg/gone.py", "a", "b", "test_guard")]
        code, out = self.main(rows=rows)
        self.assertEqual(code, 1, out)
        self.assertIn("守り: 書き方が変わった: 壊す対象が見つからない", out)
        self.assertIn("守り: ファイルが無い: pkg/gone.py が無い", out)

    def test_each_row_starts_from_the_original(self) -> None:
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り 2: -1 も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard")]
        code, out = self.main(rows=rows)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / "pkg" / "guard.py").read_text(encoding="utf-8"), GUARD, "元を書き換えた")

    def test_no_bytecode_is_written(self) -> None:
        with mock.patch.dict(os.environ):
            os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
            ok, tail = E.run(self.repo, "test_guard")
        self.assertTrue(ok, tail)
        self.assertEqual(sorted(self.repo.rglob("*.pyc")), [], "検査がバイトコードを書いた")

    def test_the_checks_do_not_get_the_git_variables(self) -> None:
        """検査（unittest の名前と `script:` の行）に、 流す人の環境の `GIT_` の変数を渡さない（#289。 受け継いだ
        `GIT_DIR` があると、 写しの中で流す検査の git が、 ほかの Repository を読み書きする）。"""
        record = self.tmp / "git_seen.txt"
        self.write("test_gitenv.py",
                   "import os\nimport unittest\n\n\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_record(self):\n"
                   f"        with open({str(record)!r}, 'a', encoding='utf-8') as f:\n"
                   "            f.write(','.join(sorted(n for n in os.environ if n.startswith('GIT_'))) + '\\n')\n")
        self.write("gitenv.sh", f"env | grep -c '^GIT_' >> {shlex.quote(str(record))} || true\n")
        other = self.tmp / "other"
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            for check in ("test_gitenv", "script:gitenv.sh"):
                ok, tail = E.run(self.repo, check)
                self.assertTrue(ok, tail)
        self.assertEqual(record.read_text(encoding="utf-8").splitlines(), ["", "0"], "検査に GIT_ の変数を渡した")

    def test_each_run_gets_its_own_work_root(self) -> None:
        """検査ごとに、 作業ルートとデータの起点を新しい一時のフォルダに向け、 流し終えたら消す。

        流す人の環境の値を渡さない。 試験のパッケージの入口が使う印も同じ値にする。 `script:` の行にも渡す。"""
        record = self.tmp / "seen.txt"
        self.write("test_env.py",
                   "import os\nimport unittest\nfrom pathlib import Path\n\n\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_record(self):\n"
                   "        w = os.environ.get('MIRUME_WORK_ROOT', '')\n"
                   f"        with open({str(record)!r}, 'a', encoding='utf-8') as f:\n"
                   "            f.write('\\t'.join([w, os.environ.get('MIRUME_DATA_ROOT', ''),\n"
                   "                    os.environ.get('MIRUME_TESTS_WORK_ROOT', ''),\n"
                   "                    str(bool(w) and Path(w).is_dir())]) + '\\n')\n")
        self.write("env.sh", 'd=False; [ -d "$MIRUME_WORK_ROOT" ] && d=True\n'
                             'printf "%s\\t%s\\t%s\\t%s\\n" "$MIRUME_WORK_ROOT" "$MIRUME_DATA_ROOT" '
                             f'"$MIRUME_TESTS_WORK_ROOT" "$d" >> {shlex.quote(str(record))}\n')
        outside = self.tmp / "outside"
        outside.mkdir()
        with mock.patch.dict(os.environ, {"MIRUME_WORK_ROOT": str(outside), "MIRUME_TESTS_WORK_ROOT": str(outside),
                                          "MIRUME_DATA_ROOT": str(outside / "data")}):
            for check in ("test_env", "test_env", "script:env.sh"):
                ok, tail = E.run(self.repo, check)
                self.assertTrue(ok, tail)
        rows = [ln.split("\t") for ln in record.read_text(encoding="utf-8").splitlines()]
        for work, *_ in rows:
            if work and Path(work) != outside:
                self.addCleanup(shutil.rmtree, work, True)     # 消さない形でも、 一時のフォルダを残さない
        self.assertEqual(len(rows), 3, rows)
        for work, data, mark, was_dir in rows:
            with self.subTest(work=work):
                self.assertTrue(work and Path(work).is_absolute(), rows)
                self.assertNotEqual(Path(work), outside, "流す人の環境の作業ルートを渡した")
                self.assertNotIn(self.repo.resolve(), Path(work).resolve().parents, "写しの中を作業ルートにした")
                self.assertEqual(was_dir, "True", "作業ルートのフォルダが無い")
                self.assertEqual(data, str(Path(work) / "data"), "データの起点が作業ルートの data/ でない")
                self.assertEqual(mark, work, "試験のパッケージの入口が使う印を、 作業ルートと同じにしていない")
                self.assertFalse(Path(work).exists(), "流し終えた一時の作業ルートを消していない")
        self.assertEqual(len({w for w, *_ in rows}), 3, "流すたびに新しくしていない（前の変異の記録が残る）")

    def test_a_shell_script_check_runs_with_bash(self) -> None:
        self.write("ok.sh", 'if [[ -n "x" ]]; then exit 0; fi\nexit 1\n')
        self.write("ok.py", "import sys\nsys.exit(0)\n")
        for check in ("script:ok.sh", "script:ok.py"):
            with self.subTest(check=check):
                ok, tail = E.run(self.repo, check)
                self.assertTrue(ok, tail)


class RowSecondsTest(_Repo, unittest.TestCase):
    """行ごとにかかった秒と、 遅い順の上位を出す。 出すだけで、 合否は変えない。"""

    def test_each_row_says_its_seconds_and_the_total(self) -> None:
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り 2: -1 も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard")]
        code, out = self.main("test_guard", None, rows)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(re.findall(r"test_guard は落ちた（\d+\.\d 秒）", out)), 2, out)
        self.assertRegex(out, r"行ごとの時間: 2 件で計 \d+\.\d 秒（壊す前の確かめ \d+\.\d 秒）")
        self.assertIn("時間のかかった行（遅い順に上位 2 件）", out)
        self.assertTrue(out.rstrip().endswith("壊すとテストが落ちます"), "合否の行が最後でなくなった")

    def report(self, timed: list, slowest: "int | None" = None) -> str:
        out = io.StringIO()
        with mock.patch.object(E, "SLOWEST", slowest or E.SLOWEST), contextlib.redirect_stdout(out):
            E.report_seconds(timed, 0.5)
        return out.getvalue()

    def test_the_slowest_rows_come_first_up_to_the_limit(self) -> None:
        out = self.report([(1.0, "守り a", "x"), (5.0, "守り b", "y"), (3.0, "守り c", "z")], slowest=2)
        listed = re.findall(r"^\s+\d+\.\d 秒  (守り \w) → ", out, re.M)
        self.assertEqual(listed, ["守り b", "守り c"], out)
        self.assertIn("行ごとの時間: 3 件で計 9.0 秒", out)

    def test_the_added_lines_are_not_counted_as_tests(self) -> None:
        # 正本の検査の道具（run_required_verification.py）が、 出力から試験と飛ばした試験の件数を数える形。
        # 足した行がそれに当たると、 件数が狂う
        counted = re.compile(r"^(?:Ran \d+ tests? in |(?:OK|FAILED) \(|合格 \d+ / 不合格 \d+$)", re.M)
        out = self.report([(2.0, "OK (守り)", "Ran 3 tests in x")])
        self.assertIsNone(counted.search(out), out)

    def test_nothing_is_said_without_rows(self) -> None:
        self.assertEqual(self.report([]), "")


def _hang_test(pids: Path, hang: float) -> str:
    """守りを壊すと（ok(-1) が真）、 眠る子を起こしてから自分も hang 秒眠る試験。 自分は SIGTERM を無視する（SIGKILL
    まで送るかを見る）。 自分と子の処理の番号を pids に書き、 写しに後片付けしない物（`stale.flag`）を残す。"""
    return ("import os\nimport signal\nimport subprocess\nimport sys\nimport time\nimport unittest\n"
            "from pkg.guard import ok\n\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_negative_is_refused(self):\n"
            "        if ok(-1):\n"
            "            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "            signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"            with open({str(pids)!r}, 'a', encoding='utf-8') as f:\n"
            "                f.write(f'{os.getpid()} {child.pid}\\n')\n"
            "            open('stale.flag', 'w').close()\n"
            f"            time.sleep({hang})\n"
            "        self.assertFalse(ok(-1))\n")


def _alive(pid: int) -> bool:
    """処理が生きているか（ゾンビは、 生きていないと数える）。"""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if not Path("/proc/self/stat").exists():
        return True                         # /proc の無い所では、 送れたので生きていると数える
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _left(pids: "list[int]", secs: float = 1.0) -> "list[int]":
    """secs 秒待っても生きている処理。"""
    end = time.monotonic() + secs
    while True:
        left = [p for p in pids if _alive(p)]
        if not left or time.monotonic() >= end:
            return left
        time.sleep(0.05)


class StretchTest(_Repo, unittest.TestCase):
    """**機械が混んでいる間は、 行の上限（壊す前の確かめの上限も）を延ばす**（#607）。 倍は、 正本の検査の道具が段に
    環境変数 `LOAD_ENV` で渡す測りのファイルの、 上限を数え始めてから後の回の倍の平均で、 3 倍まで（道具が job と段の
    上限を延ばすのと同じ決め方）。 環境変数・ファイル・測りが無い・混んでいないときは延ばさない。 延ばした倍と根拠を
    出し、 合否は変えない（守りの不合格は不合格、 延ばした上限で止めた行は時間で止めた行）。"""

    def setUp(self) -> None:
        super().setUp()
        self.load = self.tmp / "load.json"
        self.pids = self.tmp / "pids.txt"
        self.addCleanup(self.kill_left)

    def kill_left(self) -> None:
        if self.pids.exists():
            for pid in [int(n) for n in self.pids.read_text(encoding="utf-8").split()]:
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)

    def publish(self, rows: list, cap: float = 3.0, cpus: int = 16) -> None:
        """測りのファイル（道具が書く形）を置いて、 環境変数で名指しする。 rows は [測った時刻, 倍, load average, 探りの遅れ]。"""
        doc = {"cap": cap, "cpus": cpus, "every": 5.0, "samples": rows}
        self.load.write_text(json.dumps(doc), encoding="utf-8")
        os.environ[E.LOAD_ENV] = str(self.load)

    def busy(self, factor: float) -> None:
        """これから始める上限に数える測りを 1 回置く（時刻は先にする）。"""
        self.publish([[time.monotonic() + 3600, factor, 40.0, 1.2]])

    def test_without_the_samples_nothing_is_stretched(self) -> None:
        """環境変数が無い・ファイルが無い・読めない・混んでいない（どの回も 1）ときは 1（今の上限のまま）。"""
        self.assertEqual(E.time_stretch(0.0)["factor"], 1.0)
        self.assertEqual(E.time_stretch(0.0)["samples"], 0)
        os.environ[E.LOAD_ENV] = str(self.tmp / "none.json")
        self.assertEqual(E.time_stretch(0.0)["factor"], 1.0)
        self.load.write_text("{", encoding="utf-8")
        os.environ[E.LOAD_ENV] = str(self.load)
        self.assertEqual(E.time_stretch(0.0)["factor"], 1.0)
        self.publish([[10.0, 1.0, 4.0, 1.0], [20.0, 1.0, None, None]])
        st = E.time_stretch(0.0)
        self.assertEqual((st["factor"], st["samples"]), (1.0, 2))
        self.assertEqual(E.stretch_words(E.limit_record(180.0, st, 10.0)), "")

    def test_the_factor_is_the_mean_of_the_samples_after_the_start(self) -> None:
        """上限を数え始めてから後の回の倍の平均。 前の回は使わない。"""
        self.publish([[100.0, 3.0, 48.0, None], [300.0, 2.0, 32.0, 1.5], [400.0, 1.0, 4.0, 1.1]])
        st = E.time_stretch(200.0)
        self.assertEqual((st["factor"], st["samples"], st["cpus"]), (1.5, 2, 16))
        self.assertAlmostEqual(st["load"], 18.0)
        self.assertAlmostEqual(st["probe"], 1.3)
        self.assertEqual(E.time_stretch(50.0)["factor"], 2.0)
        self.assertEqual(E.time_stretch(500.0)["factor"], 1.0)

    def test_the_factor_is_capped(self) -> None:
        """どれほど混んでいても 3 倍まで（道具の上限が小さければ、 その値まで）。"""
        self.assertEqual(E.STRETCH_MAX, 3.0)
        self.publish([[10.0, 40.0, 1600.0, 40.0]])
        self.assertEqual(E.time_stretch(0.0)["factor"], 3.0)
        self.publish([[10.0, 40.0, 1600.0, 40.0]], cap=2.0)
        self.assertEqual(E.time_stretch(0.0)["factor"], 2.0)
        self.publish([[10.0, 40.0, 1600.0, 40.0]], cap=9.0)
        self.assertEqual(E.time_stretch(0.0)["factor"], 3.0)

    def test_a_stuck_check_stops_at_the_stretched_limit(self) -> None:
        """延ばした上限（0.5 秒 × 2 倍 = 1 秒）で待つのをやめる。 早く終わる検査は待たない。"""
        self.busy(2.0)
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        t0 = time.monotonic()
        stopped, rec = E.wait_stretched(proc, 0.5, every=0.1)
        took = time.monotonic() - t0
        self.assertTrue(stopped)
        self.assertGreaterEqual(took, 0.95)
        self.assertLess(took, 6)
        self.assertEqual((rec["base"], rec["factor"], rec["allowed"], rec["over_base"]), (0.5, 2.0, 1.0, True))
        quick = subprocess.Popen([sys.executable, "-c", "pass"])
        stopped, rec = E.wait_stretched(quick, 30.0, every=0.1)
        self.assertFalse(stopped)
        self.assertEqual(quick.returncode, 0)
        self.assertFalse(rec["over_base"])

    def slow_test(self, secs: float) -> None:
        """いつも secs 秒かかり、 守りを壊すと落ちる試験。"""
        self.write("test_slow.py", "import time\nimport unittest\nfrom pkg.guard import ok\n\n\n"
                                   "class T(unittest.TestCase):\n"
                                   "    def test_negative_is_refused(self):\n"
                                   f"        time.sleep({secs})\n"
                                   "        self.assertFalse(ok(-1))\n")

    def test_a_slow_row_on_a_busy_machine_runs_on_and_is_reported(self) -> None:
        """行の上限 1.5 秒・混み具合 3 倍なら、 2.5 秒の行（と壊す前の確かめ）を止めずに流し、 延ばした倍と根拠を出す。
        混んでいなければ、 同じ行は時間で止める。"""
        self.slow_test(2.5)
        code, out = self.main(check="test_slow", row_timeout=1.5)
        self.assertEqual(code, E.STOPPED_EXIT, out)
        self.busy(3.0)
        code, out = self.main(check="test_slow", row_timeout=1.5)
        self.assertEqual(code, 0, out)
        self.assertIn("行 1 つの上限: 1.5 秒（機械が混んでいる間は、 正本の検査の道具の測りで 3 倍まで延ばす。 #607）", out)
        self.assertRegex(out, r"\n  OK  守り: 負の数も通す → test_slow は落ちた（[0-9.]+ 秒）\n"
                              r"        行 1 つの上限 1\.5 秒を超えて流した（上限 1\.5 秒を、 機械の混み具合で 3\.00 倍の "
                              r"\d+ 秒に延ばした。 流している間の 1 回の測りの平均: load average 40\.0・CPU 16・"
                              r"探りの遅れ 1\.20 倍。 3 倍で頭打ち）\n")
        self.assertIn("\n機械の混み具合で行の上限を延ばして流した行: 1 件（延ばす前の上限 1.5 秒を超えた。", out)
        self.assertEqual(set(E.seconds_of([out])[0]), {"test_slow"}, "秒の表を作る道具が行を読めない")
        self.assertNotIn("時間の上限", out)

    def test_a_stopped_row_on_a_busy_machine_names_the_stretched_limit(self) -> None:
        """延ばした上限（1 秒 × 2 倍）でも終わらない行は時間で止め（合格にしない）、 延ばした倍と根拠を名指しする。"""
        self.write("test_hang.py", _hang_test(self.pids, 10))
        self.busy(2.0)
        rows = [("守り: 長く止まる", "pkg/guard.py", "return x > 0", "return True", "test_hang")]
        with mock.patch.object(E, "STOP_GRACE", 0.5):
            code, out = self.main(rows=rows, row_timeout=1.0)
        self.assertEqual(code, E.STOPPED_EXIT, out)
        m = re.search(r"  TO  守り: 長く止まる → test_hang は\*\*時間で止めた\*\*（([0-9.]+) 秒。 行 1 つの上限 1 秒）", out)
        self.assertIsNotNone(m, out)
        self.assertGreaterEqual(float(m.group(1)), 1.9, out)
        self.assertLess(float(m.group(1)), 10, out)
        self.assertIn("  守り: 長く止まる: test_hang は 2 秒を過ぎたので止めた（上限 1 秒を、 機械の混み具合で 2.00 倍の"
                      " 2 秒に延ばした。 流している間の 1 回の測りの平均: load average 40.0・CPU 16・探りの遅れ 1.20 倍）"
                      "（守りを確かめていない）", out)
        self.assertNotIn("時間の上限", out)


class StopTest(_Repo, unittest.TestCase):
    """行ごとの時間の上限（#475）。 長く止まった行は、 処理の組（子の子も）ごと止めて名指しし、 落ちた・通ってしまったと
    分けて数え、 残りの行を流し、 合格にしない（守りの不合格が無ければ終了コード 3、 あれば 1）。 壊す前の確かめも同じ。"""

    #: 試験で渡す行の上限（秒）。 通る検査が混んだ機械でも収まり、 止まる検査より十分短い
    LIMIT = 3.0
    #: 止まる検査が眠る秒。 上限を外す変異では、 この秒の後に終わる（時間で止めたと出ない）
    HANG = 10

    def setUp(self) -> None:
        super().setUp()
        self.pids = self.tmp / "pids.txt"
        self.addCleanup(self.kill_left)
        self.write("test_hang.py", _hang_test(self.pids, self.HANG))

    def started(self) -> "list[int]":
        return [int(n) for n in self.pids.read_text(encoding="utf-8").split()] if self.pids.exists() else []

    def kill_left(self) -> None:
        for pid in self.started():
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    def test_a_row_that_hangs_is_stopped_named_and_the_rest_run(self) -> None:
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard"),
                ("守り 2: 長く止まる", "pkg/guard.py", "return x > 0", "return True", "test_hang"),
                ("守り 3: 0 のほかを通す", "pkg/guard.py", "return x > 0", "return x != 0", "test_guard")]
        t0 = time.monotonic()
        with mock.patch.object(E, "STOP_GRACE", 0.5):
            code, out = self.main(rows=rows, row_timeout=self.LIMIT)
        secs = time.monotonic() - t0
        self.assertEqual(code, E.STOPPED_EXIT, out)
        self.assertIn("  TO  守り 2: 長く止まる → test_hang は**時間で止めた**", out, "止めた行を名指ししていない")
        self.assertIn("  OK  守り 1: 負の数も通す → test_guard は落ちた", out)
        self.assertIn("  OK  守り 3: 0 のほかを通す → test_guard は落ちた", out, "時間で止めた行の後の行を流していない")
        self.assertIn("\n時間で止めた: 1 件", out)
        self.assertIn("  守り 2: 長く止まる: test_hang は 3 秒を過ぎたので止めた（守りを確かめていない）", out)
        self.assertNotIn("\nNG:", out, "時間で止めた行を、 守りの不合格と数えた")
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("合格にしません: 時間で止めた行が 1 件"), out)
        self.assertLess(secs, self.HANG, "上限で止めずに、 止まる検査が終わるのを待った")
        started = self.started()
        self.assertEqual(len(started), 2, "止まる検査が始まらなかった")
        self.assertEqual(_left(started), [], "止めた行の処理の組（子の子も）が残っている")
        # 秒の表を作る道具は、 時間で止めた行を読まない（止めた秒は、 その検査の秒でない）
        self.assertEqual(set(E.seconds_of([out])[0]), {"test_guard"})
        # 正本の検査の道具は、 記録の「時間の上限」を job の時間切れと読むので、 その言葉を出さない
        self.assertNotIn("時間の上限", out)

    def test_a_stopped_row_leaves_nothing_behind_for_the_next_row(self) -> None:
        """止めた検査が後片付けをせずに残した物で、 次の行の検査が落ちて「捉えた」と数えない（写しを作り直す）。"""
        self.write("test_clean.py", "import os\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                                    "    def test_nothing_is_left(self):\n"
                                    "        self.assertFalse(os.path.exists('stale.flag'))\n")
        rows = [("守り 1: 長く止まる", "pkg/guard.py", "return x > 0", "return True", "test_hang"),
                ("守り 2: 確かめない試験", "pkg/guard.py", "return x > 0", "return x != 0", "test_clean")]
        with mock.patch.object(E, "STOP_GRACE", 0.5):
            code, out = self.main(rows=rows, row_timeout=self.LIMIT)
        self.assertIn("  NG  守り 2: 確かめない試験 → test_clean は**通ってしまった**", out, "前の行が残した物で落ちた")
        # 守りの不合格と時間で止めた行の両方があれば、 終了コードは守りの不合格（1）。 出力は両方を分けて並べる
        self.assertEqual(code, 1, out)
        self.assertIn("\n時間で止めた: 1 件", out)
        self.assertIn("\nNG: 1 件\n  守り 2: 確かめない試験: test_clean が落ちなかった", out)

    def test_children_left_behind_by_a_check_are_stopped(self) -> None:
        """終わった検査が後ろに残した子も、 組ごと止める（次の行の検査に混ざらないように）。"""
        self.write("test_leave.py", "import subprocess\nimport sys\nimport unittest\n\n\n"
                                    "class T(unittest.TestCase):\n"
                                    "    def test_leave_a_child(self):\n"
                                    "        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                                    f"        with open({str(self.pids)!r}, 'a', encoding='utf-8') as f:\n"
                                    "            f.write(f'{child.pid}\\n')\n")
        ok, tail = E.run(self.repo, "test_leave", self.LIMIT)
        self.assertTrue(ok, tail)
        self.assertEqual(len(self.started()), 1, tail)
        self.assertEqual(_left(self.started()), [], "検査が後ろに残した子が残っている")

    def test_a_check_that_hangs_before_breaking_is_stopped_and_named(self) -> None:
        """壊す前の確かめで止まる検査（unittest の名前と script:）も時間で止めて名指しし、 壊さずに止める
        （守りの不合格とは分ける。 終了コード 3）。"""
        self.write("test_stuck.py", "import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                                    f"    def test_stuck(self):\n        time.sleep({self.HANG})\n")
        self.write("stuck.py", f"import time\ntime.sleep({self.HANG})\n")
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_stuck"),
                ("守り 2: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "script:stuck.py")]
        t0 = time.monotonic()
        bad, stopped = E.baseline(self.repo, rows, 1.0)
        self.assertLess(time.monotonic() - t0, self.HANG, "上限で止めずに、 止まる検査が終わるのを待った")
        self.assertEqual(bad, [], "時間で止めた検査を、 壊す前から落ちると数えた")
        self.assertEqual([s.splitlines()[0] for s in stopped],
                         ["test_stuck: 壊す前の確かめで 1 秒を過ぎたので止めた",
                          "script:stuck.py: 壊す前の確かめで 1 秒を過ぎたので止めた"])
        code, out = self.main(rows=rows[1:], row_timeout=1.0)
        self.assertEqual(code, E.STOPPED_EXIT, out)
        self.assertIn("時間で止めた: 壊す前の確かめで 1 件", out)
        self.assertIn("script:stuck.py: 壊す前の確かめで 1 秒を過ぎたので止めた", out)
        self.assertNotRegex(out, r"(?m)^  (?:OK |NG |TO ) ", "壊す前の確かめを時間で止めたのに、 壊して流した")
        self.assertNotIn("NG:", out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("合格にしません: 壊す前の確かめを時間で止めた"), out)

    def test_checks_that_hang_only_together_are_stopped(self) -> None:
        """まとめて流すと止まり、 1 つずつなら通る検査も、 時間で止めたとして返す（通ったと数えない）。"""
        self.write("test_pair_a.py", "import builtins\nimport unittest\n\n\nclass A(unittest.TestCase):\n"
                                     "    def test_a(self):\n        builtins.mirume_pair = True\n")
        self.write("test_pair_b.py", "import builtins\nimport time\nimport unittest\n\n\nclass B(unittest.TestCase):\n"
                                     "    def test_b(self):\n        if getattr(builtins, 'mirume_pair', False):\n"
                                     f"            time.sleep({self.HANG})\n")
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_a"),
                ("守り 2: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_pair_b")]
        bad, stopped = E.baseline(self.repo, rows, 2.0)
        self.assertEqual(bad, [])
        self.assertEqual(len(stopped), 1, stopped)
        self.assertTrue(stopped[0].startswith("まとめて回すと 4 秒を過ぎて止まった（1 つずつなら通る。"), stopped)

    def test_the_row_limit_must_be_a_positive_number(self) -> None:
        self.assertEqual(self.table([]).row_timeout, E.ROW_TIMEOUT)
        self.assertGreater(E.ROW_TIMEOUT, 0)
        for bad in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(bad=bad):
                code, out = self.main(row_timeout=bad)
                self.assertEqual(code, 2, out)
                self.assertNotIn("は落ちた", out)


class SignalTest(_Repo, unittest.TestCase):
    """外から止められた（SIGTERM）ときも、 流している検査の処理の組を止め、 一時のフォルダを消してから終わる（#475）。

    検査は自分の処理の組で流すので、 流す人（job の段・正本の検査の道具）がこの道具の組を止めても、 検査には届かない。"""

    DRIVER = ("import importlib.util\nimport sys\nfrom pathlib import Path\n"
              "spec = importlib.util.spec_from_file_location('mutation_engine_driven', sys.argv[1])\n"
              "E = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(E)\n"
              "repo = Path(sys.argv[2])\n"
              "rows = (('守り: 長く止まる', 'pkg/guard.py', 'return x > 0', 'return True', 'test_hang'),)\n"
              "sys.exit(E.main([], E.Table(rows=rows, root=repo, seconds=repo / 'none.json', row_timeout=60)))\n")

    def test_a_run_stopped_from_outside_stops_its_checks_and_cleans_up(self) -> None:
        pids = self.tmp / "pids.txt"
        self.write("test_hang.py", _hang_test(pids, 10))
        temp = self.tmp / "temp"
        temp.mkdir()
        # 仕組みの出力は、 落ちたときに失敗の文へ出す（まとめて流したときだけ落ちたときに、 原因を追うため。 #625）
        said = self.tmp / "driver.txt"
        with open(said, "wb") as fh:
            proc = subprocess.Popen([sys.executable, "-c", self.DRIVER, str(ENGINE), str(self.repo)],
                                    env={**os.environ, "TMPDIR": str(temp)}, stdout=fh, stderr=subprocess.STDOUT)

        def started() -> "list[int]":
            return [int(n) for n in pids.read_text(encoding="utf-8").split()] if pids.exists() else []

        def why(what: str) -> str:
            lines = said.read_text(encoding="utf-8", errors="replace").splitlines() if said.exists() else []
            return (f"{what}（終了コード {proc.poll()}・始めてから {time.monotonic() - t0:.1f} 秒）。 仕組みの出力の末尾:\n"
                    + "\n".join(lines[-20:]))

        def kill_left() -> None:
            for pid in [proc.pid, *started()]:
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)
            proc.wait()
        self.addCleanup(kill_left)
        t0 = time.monotonic()
        end = t0 + 30
        while len(started()) < 2 and proc.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(len(started()), 2, why("止まる検査が始まらなかった"))
        proc.send_signal(signal.SIGTERM)
        sent = time.monotonic()
        try:
            code = proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.fail(why(f"SIGTERM から {time.monotonic() - sent:.1f} 秒たっても終わらない"))
        self.assertEqual(code, 128 + signal.SIGTERM, why(f"SIGTERM から {time.monotonic() - sent:.1f} 秒で終わった"))
        self.assertEqual(_left(started()), [], "外から止めたのに、 検査の処理の組が残った")
        self.assertEqual(list(temp.iterdir()), [], "外から止めたのに、 一時のフォルダ（写し）を残した")


class FlushTest(_Repo, unittest.TestCase):
    """行ごとの結果と準備（写し・文法の確かめ・壊す前の確かめ）の秒を、 出したその場で書き出す（#475。
    MirumeAI/development-docs#982。 溜めると、 job が上限で止められたときに、 どこで時間を使ったかが消える）。"""

    class Recorder(io.StringIO):
        """書き出したときの中身を残す出力の先。"""

        def __init__(self) -> None:
            super().__init__()
            self.flushed: "list[str]" = []

        def flush(self) -> None:
            self.flushed.append(self.getvalue())
            super().flush()

    def test_rows_and_the_preparation_are_written_out_at_once(self) -> None:
        rows = [("守り 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り 2: -1 も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard")]
        rec = self.Recorder()
        with contextlib.redirect_stdout(rec), contextlib.redirect_stderr(io.StringIO()):
            code = E.main(None, self.table(rows))
        out = rec.getvalue()
        self.assertEqual(code, 0, out)
        for pattern in (r"準備: 写しを作った（\d+\.\d 秒）", r"準備: 文法の確かめ（2 行。 \d+\.\d 秒）",
                        r"準備: 壊す前の確かめ（1 個の検査）を流します", r"準備: 壊す前の確かめ（\d+\.\d 秒）",
                        r"  OK  守り 1: 負の数も通す → test_guard は落ちた（\d+\.\d 秒）",
                        r"  OK  守り 2: -1 も通す → test_guard は落ちた（\d+\.\d 秒）"):
            with self.subTest(pattern=pattern):
                line = re.search("(?m)^" + pattern + "$", out)
                self.assertIsNotNone(line, out)
                self.assertTrue(any(f.endswith(line.group(0) + "\n") for f in rec.flushed),
                                "出したその場で書き出していない")


#: 正本の試験のうち、 一時の Repository で git に書き込む物（#289）。 読み込みの頭で `GIT_` の変数を外す。 正本では、
#: 試験の置き場（`GIT_TEST_DIRS`）の試験で git を字で書く物が、 どれもここにあることを照らす（#292）
GIT_WRITING_TESTS = (
    "scripts/ci/test_basic_checks_log_safety.py", "scripts/ci/test_case_cache.py", "scripts/ci/test_case_cleanup.py",
    "scripts/ci/test_case_mutation.py",
    "scripts/ci/test_customer_data.py", "scripts/ci/test_customer_isolation.py", "scripts/ci/test_evaluation_record.py",
    "scripts/ci/test_standard_layout.py", "scripts/ci/test_doc_size.py",
    "scripts/ci/test_gate_record.py", "scripts/ci/test_mutation_engine.py", "scripts/ci/test_new_customer_repo.py",
    "scripts/ci/test_release_identity.py", "scripts/ci/test_release_record.py", "scripts/ci/test_run_required_verification.py",
    "scripts/ci/test_release_bundle.py",
    "scripts/ci/test_scoped_check.py", "scripts/ci/test_secret_scan.py", "scripts/ci/test_sync_copies.py",
    "scripts/ci/test_version_format.py", "scripts/ci/test_merge_queue.py", "scripts/ci/test_pin_precheck.py",
    "deploy/bundle/test_install_set.py", "deploy/bundle/test_install_venvs.py", "dev/test_make_venvs.py",
    "scripts/ci/test_guard_main.sh")
#: 正本で、 git を字で書く試験を探す置き場（試験は `test_*.py`・`test_*.sh`。 #292）
GIT_TEST_DIRS = ("scripts/ci", "deploy/bundle", "dev")
#: 試験が git を使う字（`"git"`・`'git'`〔道つきの `"/usr/bin/git"` も〕の字と、 シェルで `git`〔道つきも〕・`$GIT` の
#: 後に、 旗〔`-C`・`-c`・`--git-dir` など〕・副命令の小文字の語・引用・変数・行の継ぎが続く形。 副命令は並べずに全部を
#: 数える。 #292。 ほかの名前の変数〔`"$G" init`〕で呼ぶ形は拾わない）
GIT_USE = re.compile(r"""["'](?:[\w./-]*/)?git["']|"""
                     r"""(?:\$\{?GIT\}?["']?|(?<![\w.-])(?:[\w.-]*/)*git)[ \t]+(?:-|[a-z"'$\\])""")
#: Repository の場所の git の変数を外す正本の道具（人と Agent が流し、 git に書き込むか git で読む物。 #292）
GIT_LOCATION_TOOLS = ("scripts/ci/sync_copies.py", "scripts/ci/new_customer_repo.py", "scripts/ci/gate_record.py",
                      "scripts/ci/run_required_verification.py", "scripts/ci/case_cleanup.py", "scripts/ci/case_cache.py",
                      "scripts/ci/evaluation_record_check.py", "scripts/ci/standard_layout_check.py",
                      "scripts/ci/case_mutation.py", "scripts/ci/merge_queue.py", "scripts/ci/pin_precheck.py",
                      "scripts/ci/release_bundle.py", "scripts/ci/doc_size_check.py")


def _is_canonical(root: Path) -> bool:
    """正本の Repository か（写しの照らしの道具は正本だけにある）。"""
    return (root / "scripts" / "ci" / "copy_sync_check.py").is_file()


def _first_git_use(text: str, shell: bool) -> int:
    """git を使う字の最初の位置（無ければ文の長さ）。 頭の説明の文（Python の module の docstring）と注釈の行
    （`#` で始まる行）の字は数えない。"""
    start = 0
    if not shell:
        body = ast.parse(text).body
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            start = sum(len(line) for line in text.splitlines(keepends=True)[:body[0].end_lineno])
    pos = start
    for line in text[start:].splitlines(keepends=True):
        if not line.lstrip().startswith("#"):
            use = GIT_USE.search(line)
            if use:
                return pos + use.start()
        pos += len(line)
    return len(text)


class GitVariablesTest(unittest.TestCase):
    """正本の試験のうち git に書き込む物は、 読み込みの頭で、 流す人の環境の `GIT_` の変数を外す（#289。 hook や
    `git rebase -x` から流すと、 受け継いだ `GIT_DIR` で、 ほかの Repository の HEAD・index・Branch が動く）。 写しの
    Repository では、 写していない物を飛ばす。 正本では、 git を字で書く試験が並びから漏れていないことと、 正本の
    道具が Repository の場所の変数を外すことも照らす（#292。 git を字で書かず、 git を使う道具を流すだけの試験は
    拾わない。 その道具が自分で外す）。"""

    PY = 'for _name in [n for n in os.environ if n.startswith("GIT_")]:\n    os.environ.pop(_name, None)\n'
    SH = 'for _v in $(compgen -e); do case "$_v" in GIT_*) unset "$_v" ;; esac; done\n'
    #: 正本の道具が外す、 Repository の場所の変数（`git rev-parse --local-env-vars` の名前。 認証と名前の変数は残す）
    TOOL = ('for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",\n'
            '              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",\n'
            '              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",\n'
            '              "GIT_COMMON_DIR"):\n'
            '    os.environ.pop(_name, None)\n')

    def root(self) -> Path:
        return Path(__file__).resolve().parents[2]

    def assert_dropped_first(self, text: str, drop: str, shell: bool = False) -> None:
        self.assertIn(drop, text, "GIT_ の変数を外していない")
        self.assertLess(text.index(drop), _first_git_use(text, shell), "GIT_ の変数を外す前に git を使っている")

    def test_every_git_writing_test_drops_the_git_variables_first(self) -> None:
        root = self.root()
        seen = 0
        for rel in GIT_WRITING_TESTS:
            path = root / rel
            if not path.is_file():
                continue
            seen += 1
            with self.subTest(test=rel):
                text = path.read_text(encoding="utf-8")
                shell = rel.endswith(".sh")
                self.assert_dropped_first(text, self.SH if shell else self.PY, shell)
        self.assertGreater(seen, 0)

    def test_the_list_names_every_canonical_test_that_uses_git(self) -> None:
        """正本の試験の置き場の試験で git を字で書く物は、 どれも並びにある（並びに足し忘れると、 外す行の照らしが
        その試験を見ない。 #292）。 並びの物は正本にあり、 git を字で書く。"""
        root = self.root()
        if not _is_canonical(root):
            self.skipTest("正本だけで照らす（写しの Repository は自分の試験を並びに持たない）")
        found = []
        for d in GIT_TEST_DIRS:
            for p in sorted((root / d).glob("test_*")):
                if p.suffix in (".py", ".sh") and p.is_file():
                    text = p.read_text(encoding="utf-8")
                    if _first_git_use(text, p.suffix == ".sh") < len(text):
                        found.append(str(p.relative_to(root)))
        found.sort()
        self.assertEqual([rel for rel in found if rel not in GIT_WRITING_TESTS], [], "並びに無い")
        self.assertEqual(sorted(GIT_WRITING_TESTS), found)

    def test_the_scan_sees_git_in_the_forms_the_tests_write(self) -> None:
        """走査は、 試験が書く git の形を拾い、 git に似た別の字を拾わない（#292。 2 回目の Reviewer A・B の MINOR で、
        旗が先の形・道つきの形・変数で呼ぶ形・並べていなかった副命令を足した。 git の後に小文字の語が続く英語の文も
        拾うが、 拾い過ぎは並びに足す向きにしか働かない。 3 回目に、 道つきの字・引用・変数・行の継ぎの形を足した）。"""
        for text in ('run(["git", "-C", d])', "subprocess.run(['git', 'init'])", "git -C \"$d\" commit -q",
                     "  git init -q x", "(cd x && git commit -m y)", "git\tworktree add", "git -c k=v init",
                     "git --git-dir=x log", "/usr/bin/git -C x", "/usr/bin/git init", '"$GIT" -C x', "${GIT} commit",
                     "git symbolic-ref HEAD", "git stash", "(cd x && git update-index --add y)",
                     'GIT = "/usr/bin/git"', "run(['/usr/local/bin/git', 'init'])", "git \\\n  init",
                     'git "${args[@]}"', "git $flags init", "git 'init'"):
            with self.subTest(text=text):
                self.assertIsNotNone(GIT_USE.search(text))
        for text in ("GIT_DIR", ".gitignore", "digit -C", "my-git -C", "/usr/bin/git_x", "github", "legit commit",
                     "git\n", "$GITX -C", "git に書き込む", '".git"', '"repo/.git"', '"gitx"', "'git-lfs'"):
            with self.subTest(text=text):
                self.assertIsNone(GIT_USE.search(text))

    def test_the_canonical_tools_drop_the_repository_location_first(self) -> None:
        """人と Agent が流す正本の道具は、 読み込みの頭で Repository の場所の変数を外す（#292。 hook や
        `git rebase -x` から流すと、 名指しした Repository でなく受け継いだ GIT_DIR の物を読み書きする）。 外す名前は、
        この機体の git の `--local-env-vars` を欠かない。 認証の変数は残す。"""
        root = self.root()
        if not _is_canonical(root):
            self.skipTest("正本の道具は正本だけにある")
        for rel in GIT_LOCATION_TOOLS:
            with self.subTest(tool=rel):
                self.assert_dropped_first((root / rel).read_text(encoding="utf-8"), self.TOOL)
        names = set(re.findall(r'"(GIT_[A-Z_]+)"', self.TOOL))
        git = shutil.which("git")
        if git:
            r = subprocess.run([git, "rev-parse", "--local-env-vars"], capture_output=True, text=True, timeout=60,
                               cwd=tempfile.gettempdir())
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(set(r.stdout.split()) - names, set(), "この機体の git の場所の変数を欠いている")
        planted = {n: "/nonexistent" for n in names}
        planted.update(GIT_SSH_COMMAND="ssh", GIT_ASKPASS="/bin/false")
        for rel in GIT_LOCATION_TOOLS:
            with self.subTest(tool=rel, run="import"):
                code = ("import runpy, os, sys; sys.argv = ['x']; "
                        f"runpy.run_path({str(root / rel)!r}, run_name='not_main'); "
                        "print(sorted(n for n in os.environ if n.startswith('GIT_')))")
                r = subprocess.run([sys.executable, "-B", "-c", code], env=dict(os.environ, **planted),
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout.strip().splitlines()[-1], "['GIT_ASKPASS', 'GIT_SSH_COMMAND']")

    def test_the_module_dropped_them_on_import(self) -> None:
        """この試験のファイルも、 読み込みの頭で外した（子の処理にも渡らない）。 子にもバイトコードを書かせない。"""
        env = dict(os.environ, GIT_DIR="/nonexistent/.git", GIT_WORK_TREE="/nonexistent")
        code = ("import runpy, os, sys; sys.argv = ['x']; "
                f"runpy.run_path({str(Path(__file__).resolve())!r}, run_name='not_main'); "
                "print(sys.dont_write_bytecode, sorted(n for n in os.environ if n.startswith('GIT_')))")
        r = subprocess.run([sys.executable, "-B", "-c", code], env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "True []")


class CopyTest(_Repo, unittest.TestCase):
    """壊すための写し。"""

    def git(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)

    def test_the_copy_is_what_git_has(self) -> None:
        self.write(".gitignore", "data/\n")
        self.write("data/README.md", "管理している\n")
        self.write("data/big.bin", "管理の外\n")
        self.write("new.py", "X = 1\n")
        self.assertEqual(self.git("init", "-q", cwd=self.repo).returncode, 0)
        self.assertEqual(self.git("add", "-f", "data/README.md", cwd=self.repo).returncode, 0)
        dst = self.tmp / "copy"
        E.copy_repo(self.table([]), dst)
        self.assertTrue((dst / "data" / "README.md").is_file(), "管理しているファイルを写していない")
        self.assertTrue((dst / "new.py").is_file(), "まだ追加していない新しいファイルを写していない")
        self.assertFalse((dst / "data" / "big.bin").exists(), "無視の設定に当たるファイルを写した")
        listed = self.git("ls-files", cwd=dst)
        self.assertEqual(listed.returncode, 0, "写しが git になっていない")
        self.assertIn("new.py", listed.stdout.split())

    def test_an_inherited_git_dir_is_neither_read_nor_written(self) -> None:
        """写しを作るとき、 流す人の環境の `GIT_DIR`・`GIT_WORK_TREE` の指すほかの Repository を、 写す物の一覧に読まず、
        写しを git にする所で書かない（#289）。"""
        other = self.tmp / "other"
        other.mkdir()
        self.assertEqual(self.git("init", "-q", cwd=other).returncode, 0)
        (other / "victim.txt").write_text("ほかの Repository\n", encoding="utf-8")
        self.assertEqual(self.git("add", "victim.txt", cwd=other).returncode, 0)
        before = self.git("ls-files", "--stage", cwd=other).stdout
        self.write("new.py", "X = 1\n")
        self.assertEqual(self.git("init", "-q", cwd=self.repo).returncode, 0)
        dst = self.tmp / "copy"
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            E.copy_repo(self.table([]), dst)
        self.assertTrue((dst / "new.py").is_file(), "写す物の一覧を、 受け継いだ GIT_DIR の Repository から読んだ")
        self.assertFalse((dst / "victim.txt").exists(), "受け継いだ GIT_DIR の Repository のファイルを写した")
        self.assertTrue((dst / ".git").is_dir(), "写しが git になっていない（受け継いだ GIT_DIR に書いた）")
        self.assertEqual(self.git("ls-files", "--stage", cwd=other).stdout, before, "ほかの Repository の index を書き換えた")

    def test_without_git_the_core_fallback_is_used(self) -> None:
        self.write("results/x.txt", "学習の結果\n")
        self.write("keep.txt", "写す\n")
        dst = self.tmp / "copy"
        E.copy_repo(self.table([], fallback_ignore=(".git", "results")), dst)
        self.assertTrue((dst / "keep.txt").is_file())
        self.assertFalse((dst / "results").exists(), "Core の決めた除き方を使っていない")


class PartTest(unittest.TestCase):
    """表を分けて流す。"""

    def test_the_parts_run_every_row_once(self) -> None:
        rows = tuple((f"守り {i}", "pkg/guard.py", "a", "b", f"t{i % 4}") for i in range(10))
        with tempfile.TemporaryDirectory() as td:
            table = E.Table(rows=rows, root=Path(td), seconds=Path(td) / "none.json")
            for parts in (1, 2, 3, 12):
                with self.subTest(parts=parts):
                    got = [row for k in range(1, parts + 1) for row in E.rows_of(table, k, parts)]
                    self.assertEqual(len(got), len(rows), "分けた部分を合わせた行の数が、 表の行の数と違う")
                    self.assertEqual(sorted(map(repr, got)), sorted(map(repr, rows)),
                                     "分けた部分を合わせると、 表の行を 1 度ずつ流さない")

    def test_unknown_arguments_are_refused(self) -> None:
        for argv in (["--part", "3/2"], ["--part", "0/2"], ["--part", "x"], ["--parts=1/2"], ["--part"],
                     ["--part", "1/2", "--extra"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    E.parse_part(argv)
                self.assertEqual(cm.exception.code, 2)
        self.assertEqual(E.parse_part([]), (1, 1))
        self.assertEqual(E.parse_part(["--part=2/3"]), (2, 3))
        self.assertEqual(E.parse_part(["--part", "3/3"]), (3, 3))


class SpreadTest(unittest.TestCase):
    """表を時間でそろえて分ける。 同じ検査の行をまとめ、 重すぎるまとまりは分ける。"""

    @staticmethod
    def rows(spec: "list[tuple[str, int]]") -> tuple:
        return tuple((f"{test} の守り {i}", "pkg/guard.py", "a", "b", test) for test, n in spec for i in range(n))

    def checks_of(self, rows, plan: "list[list[int]]") -> "list[set[str]]":
        return [{rows[i][4] for i in part} for part in plan]

    def assert_every_row_once(self, rows, plan: "list[list[int]]") -> None:
        self.assertEqual(sorted(i for part in plan for i in part), list(range(len(rows))),
                         "分けた部分を合わせると、 表の行を 1 度ずつ流さない")

    @staticmethod
    def load(rows, plan: "list[list[int]]", secs: "dict[str, float]") -> "list[float]":
        """部分ごとの見積もり（行の秒 + 壊す前の確かめの秒。 確かめは検査を 1 度ずつまとめて流すので、 検査の秒の
        `BASELINE_SHARE` 回分で数える）。"""
        return [sum(secs[rows[i][4]] for i in part)
                + E.BASELINE_SHARE * sum(secs[t] for t in {rows[i][4] for i in part})
                for part in plan]

    def many(self) -> "tuple[tuple, dict[str, float]]":
        secs = {f"t{i}": 0.5 + (i % 5) for i in range(30)}
        return self.rows([(f"t{i}", 2 + (i * 7) % 11) for i in range(30)]), secs

    def test_rows_of_one_check_stay_together(self) -> None:
        rows = self.rows([("a", 3), ("b", 3)])
        plan = E.plan_parts(2, rows, {"a": 1.0, "b": 1.0})
        self.assert_every_row_once(rows, plan)
        self.assertEqual(sorted(map(sorted, self.checks_of(rows, plan))), [["a"], ["b"]],
                         "同じ検査の行を別々の部分に散らした（壊す前の確かめで、 その検査を何度も流す）")

    def test_a_heavy_check_is_split(self) -> None:
        rows = self.rows([("heavy", 9), ("a", 3), ("b", 3)])
        plan = E.plan_parts(3, rows, {"heavy": 10.0, "a": 1.0, "b": 1.0})
        self.assert_every_row_once(rows, plan)
        holders = [part for part in self.checks_of(rows, plan) if "heavy" in part]
        self.assertGreaterEqual(len(holders), 2, "1 つの部分の目安を超えるまとまりを分けない")

    def test_the_parts_take_about_the_same_time(self) -> None:
        rows, secs = self.many()
        plan = E.plan_parts(6, rows, secs)
        self.assert_every_row_once(rows, plan)
        load = self.load(rows, plan, secs)
        self.assertLessEqual(max(load) - min(load), max(secs.values()) * 2,
                             f"部分の見積もりがそろっていない: {load}")
        # 番号の余りで分ける前の形より、 いちばん重い部分が軽い
        modulo = [[i for i in range(len(rows)) if i % 6 == k] for k in range(6)]
        self.assertLess(max(load), max(self.load(rows, modulo, secs)))

    def test_the_check_before_mutating_is_not_counted_as_one_run_per_check(self) -> None:
        """壊す前の確かめは部分の検査をまとめて 1 回流すので、 検査ごとに 1 回分と数えない（#505）。 1 回分と数えると、
        確かめる検査の多い部分を重く見積もり、 そこへ行を少なく置く。"""
        self.assertLess(E.BASELINE_SHARE, 1.0)
        self.assertGreater(E.BASELINE_SHARE, 0.0)
        # 行の多い検査 1 つ（a）と、 行 1 つの検査 10 個。 どれも 1 秒
        rows = self.rows([("a", 10)] + [(f"b{i}", 1) for i in range(10)])
        secs = {"a": 1.0, **{f"b{i}": 1.0 for i in range(10)}}
        plan = E.plan_parts(2, rows, secs)
        self.assert_every_row_once(rows, plan)
        with_a = next(part for part in self.checks_of(rows, plan) if "a" in part)
        # 確かめを 1 回分と数えると、 a の部分は 11 秒と見て、 行 1 つの検査を 3 つ足す（検査 4 つ・行 13）。
        # 0.45 回分なら 10.45 秒と見て、 1 つだけ足す（検査 2 つ・行 11）
        self.assertEqual(len(with_a), 2, f"確かめを検査ごとに 1 回分と数えた: {plan}")

    def test_checks_missing_from_the_table_count_as_the_usual_seconds(self) -> None:
        # 表に無い検査（new）は、 表の中央値（1 秒）で数える。 0 秒と数えると、 軽い部分へ寄せる
        rows = self.rows([("a", 4), ("b", 4), ("new", 8)])
        plan = E.plan_parts(2, rows, {"a": 1.0, "b": 1.0, "other": 1.0})
        self.assert_every_row_once(rows, plan)
        self.assertIn({"new"}, self.checks_of(rows, plan), "表に無い検査を、 中央値で数えていない")

    def test_checks_of_zero_seconds_are_still_spread(self) -> None:
        # 0 秒の検査も下限（MIN_SECONDS）で数える。 0 秒と数えると、 どこに置いても軽さが同じで、 全部を
        # 1 つの部分へ寄せる
        rows = self.rows([("a", 3), ("b", 3)])
        plan = E.plan_parts(2, rows, {"a": 0.0, "b": 0.0})
        self.assert_every_row_once(rows, plan)
        self.assertTrue(all(plan), f"0 秒の検査の行を、 1 つの部分へ寄せた: {plan}")

    def test_the_table_is_used_when_no_seconds_are_given(self) -> None:
        rows = self.rows([("a", 3), ("b", 3), ("c", 3)])
        with tempfile.TemporaryDirectory() as td:
            seconds = Path(td) / "seconds.json"
            seconds.write_text('{"a": 10, "b": 1, "c": 1}', encoding="utf-8")
            plan = E.plan_of(E.Table(rows=rows, root=Path(td), seconds=seconds), 2)
        self.assertIn({"a"}, self.checks_of(rows, plan), "秒の表を読んでいない（重い検査を 1 つの部分にしない）")

    def test_a_broken_table_still_runs_every_row_once(self) -> None:
        rows, _secs = self.many()
        with tempfile.TemporaryDirectory() as td:
            seconds = Path(td) / "seconds.json"
            table = E.Table(rows=rows, root=Path(td), seconds=seconds)
            deep = '{"a": ' + "[" * 100000 + "]" * 100000 + "}"
            huge = '{"t0": 1' + "0" * 400 + "}"
            for body in ("{broken", "[1, 2]", "", deep, huge, '{"t0": 1e308, "t1": 1e308}'):
                with self.subTest(body=body[:60]):
                    seconds.write_text(body, encoding="utf-8")
                    self.assertEqual(E.load_seconds(seconds), {})
                    self.assert_every_row_once(rows, E.plan_of(table, 12))
            seconds.write_text('{"a": "x", "b": -1, "c": true, "d": 2, "e": 1e999}', encoding="utf-8")
            self.assertEqual(E.load_seconds(seconds), {"d": 2.0}, "形の違う値を外していない")
            # 上限（MAX_SECONDS）までは使い、 超える値は外す
            seconds.write_text('{"a": 3600, "b": 3600.5}', encoding="utf-8")
            self.assertEqual(E.load_seconds(seconds), {"a": 3600.0})
            self.assertEqual(E.load_seconds(Path(td) / "none.json"), {})

    def test_the_same_plan_every_time_and_rows_keep_the_table_order(self) -> None:
        rows, secs = self.many()
        plan = E.plan_parts(6, rows, secs)
        self.assertEqual(plan, E.plan_parts(6, rows, secs))
        self.assertEqual(plan, E.plan_parts(6, rows, dict(reversed(list(secs.items())))),
                         "秒の表の並びで分け方が変わる")
        for part in plan:
            self.assertEqual(part, sorted(part), "部分の中の行が、 表の並びでない")


class SyntaxTest(_Repo, unittest.TestCase):
    """当てると読めなくなる変異を止める。 読み込めずに落ちた試験を、 守りが効いたと数えない。"""

    def setUp(self) -> None:
        super().setUp()
        self.write("run.sh", "if true; then\n  echo ok\nfi\n")
        self.write("conf.json", '{"a": 1}\n')

    def errors(self, rows, **kw) -> "list[str]":
        return E.syntax_errors(self.table(rows, **kw), self.repo)

    def notes(self, rows, **kw) -> "list[str]":
        return E.syntax_notes(self.table(rows, **kw), self.repo)

    def test_a_mutation_that_breaks_the_syntax_stops_the_run(self) -> None:
        code, out = self.main(rows=[("守り: 文法ごと壊す", "pkg/guard.py", "return x > 0", "return x >", "test_guard")])
        self.assertEqual(code, 1, out)
        self.assertIn("当てると読めなくなる変異があります", out)
        self.assertIn("守り: 文法ごと壊す", out)
        self.assertNotIn("は落ちた", out, "読めなくなる変異で、 守りが効いたと数えた")

    def test_each_part_reads_only_its_rows(self) -> None:
        """文法の確かめは、 その部分の行だけを見る（分けた部分を合わせると、 表の行を 1 度ずつ見る。 #475。 前は部分ごとに
        表の全部を見ていた）。 読めなくなる行は、 その行を持つ部分で止まる。"""
        rows = [("守り: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り: 文法ごと壊す", "pkg/guard.py", "return x > 0", "return x >", "test_guard.T")]
        self.assertEqual(E.plan_parts(2, rows, {}), [[0], [1]])
        code, out = self.main(argv=["--part", "1/2"], rows=rows)
        self.assertEqual(code, 0, out)
        self.assertNotIn("当てると読めなくなる", out, "ほかの部分の行の文法も見た")
        self.assertIn("準備: 文法の確かめ（1 行。", out)
        code, out = self.main(argv=["--part", "2/2"], rows=rows)
        self.assertEqual(code, 1, out)
        self.assertIn("守り: 文法ごと壊す: 当てると読めない", out)

    def test_a_mutation_that_reads_is_still_used_to_break(self) -> None:
        code, out = self.main(rows=[("守り: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard")])
        self.assertEqual(code, 0, out)
        self.assertIn("test_guard は落ちた", out)

    def test_an_emptied_block_is_caught(self) -> None:
        """with の中の 1 行だけを空にする（PDM の表に実際にあった形）。"""
        self.write("pkg/guard.py", "import threading\nL = threading.Lock()\n\n\n"
                                   "def ok(x):\n    with L:\n        pass\n    return x > 0\n")
        got = self.errors([("守り: with の中を空にする", "pkg/guard.py", "        pass\n", "", "test_guard")])
        self.assertEqual(len(got), 1, got)
        self.assertIn("守り: with の中を空にする", got[0])

    def test_shell_and_json_are_read_too(self) -> None:
        got = self.errors([("シェル: fi を消す", "run.sh", "fi\n", "", "test_guard"),
                           ("JSON: 括弧を消す", "conf.json", "}", "", "test_guard"),
                           ("読める: 値を変える", "conf.json", "1", "2", "test_guard"),
                           ("読める: 守りを外す", "pkg/guard.py", "return x > 0", "return True", "test_guard")])
        self.assertEqual(len(got), 2, got)
        self.assertIn("シェル: fi を消す", got[0])
        self.assertIn("JSON: 括弧を消す", got[1])

    def test_yaml_is_read_too(self) -> None:
        if E._yaml() is None:
            self.skipTest("PyYAML が無い")
        self.write("wf.yml", "a:\n  b: [1, 2]\n")
        got = self.errors([("YAML: 括弧を消す", "wf.yml", "]", "", "test_guard"),
                           ("読める: 値を変える", "wf.yml", "1", "3", "test_guard")])
        self.assertEqual(len(got), 1, got)
        self.assertIn("YAML: 括弧を消す", got[0])

    def test_a_py_with_a_bom_reads(self) -> None:
        self.write("pkg/bom.py", "\ufeffdef ok(x):\n    return x > 0\n")
        got = self.errors([("BOM: 守りを外す", "pkg/bom.py", "return x > 0", "return True", "test_guard"),
                           ("BOM: 文法ごと壊す", "pkg/bom.py", "return x > 0", "return x >", "test_guard")])
        self.assertEqual(len(got), 1, got)
        self.assertIn("BOM: 文法ごと壊す", got[0])

    def test_page_scripts_and_js_are_read_for_brackets(self) -> None:
        self.write("checks/brackets.py", BRACKET_CHECKER)
        self.write("page.html", "<p>{</p>\n<script>\nfunction f(){ return 1; }\n</script>\n")
        self.write("part.js", "function g(){ return [1]; }\n")
        self.write("broken.js", "x = [1;\n")
        rows = [("画面: script の括弧を消す", "page.html", "return 1; }", "return 1;", "test_guard"),
                ("読める: script の外の文字", "page.html", "<p>{</p>", "<p>{{</p>", "test_guard"),
                ("部品: 括弧を消す", "part.js", "[1]", "[1", "test_guard"),
                ("括弧の試験のクラスと組む: わざと崩す", "part.js", "[1]", "[1", "checks.brackets.BalancedTest"),
                ("括弧の試験の中の試験と組む: わざと崩す", "part.js", "[1]", "[1",
                 "checks.brackets.BalancedTest.test_balanced"),
                # 括弧の試験のクラスを含むモジュール・パッケージの名前は、 ほかの試験も流すので外さない（#206 の 5-a）
                ("括弧の試験のモジュールと組む: 崩すと止める", "part.js", "[1]", "[1", "checks.brackets"),
                ("括弧の試験のパッケージと組む: 崩すと止める", "part.js", "[1]", "[1", "checks"),
                ("同じモジュールのほかの試験と組む: 崩すと止める", "part.js", "[1]", "[1", "checks.brackets.OtherTest"),
                # 括弧の試験とほかの試験を並べた行も、 すべてが括弧の試験ではないので外さない（#206 の 5-a）
                ("括弧の試験とほかの試験と組む: 崩すと止める", "part.js", "[1]", "[1",
                 "checks.brackets.BalancedTest test_guard"),
                ("元から括弧が崩れたファイル: 見ない", "broken.js", "x", "y", "test_guard")]
        got = self.errors(rows, brackets=BRACKETS)
        self.assertEqual([g.split(": 当てると")[0] for g in got],
                         ["画面: script の括弧を消す", "部品: 括弧を消す", "括弧の試験のモジュールと組む: 崩すと止める",
                          "括弧の試験のパッケージと組む: 崩すと止める", "同じモジュールのほかの試験と組む: 崩すと止める",
                          "括弧の試験とほかの試験と組む: 崩すと止める"], got)
        notes = self.notes(rows, brackets=BRACKETS)
        self.assertTrue(any("括弧の対応だけを見る" in n for n in notes), notes)
        self.assertTrue(any("だけと組んだ 2 行は、わざと括弧を崩すので括弧を見ない" in n for n in notes), notes)

    def test_without_the_bracket_checker_it_says_so(self) -> None:
        self.write("part.js", "function g(){ return [1]; }\n")
        rows = [("部品: 括弧を消す", "part.js", "[1]", "[1", "test_guard")]
        self.assertEqual(self.errors(rows, brackets=BRACKETS), [])
        notes = self.notes(rows, brackets=BRACKETS)
        self.assertTrue(any("見ない（括弧の確かめ checks/brackets.py が見つからない）" in n for n in notes), notes)
        self.assertEqual(self.errors(rows), [])
        self.assertTrue(any("見ない（括弧の確かめを持たない）" in n for n in self.notes(rows)), self.notes(rows))

    def test_systemd_units_are_read(self) -> None:
        self.write("a.service", "[Unit]\nDescription=x\n\n# 注釈\n[Service]\nExecStart=/bin/true \\\n  --flag\n")
        got = self.errors([("単位: = を消す", "a.service", "Description=x", "Description x", "test_guard"),
                           ("読める: 値を変える", "a.service", "Description=x", "Description=y", "test_guard"),
                           ("読める: 続きの行", "a.service", "  --flag", "  --other", "test_guard")])
        self.assertEqual(len(got), 1, got)
        self.assertIn("単位: = を消す", got[0])

    def test_kinds_without_a_grammar_are_named(self) -> None:
        self.write(".gitignore", "*.pyc\n")
        rows = [("無視: 1 行消す", ".gitignore", "*.pyc\n", "", "test_guard")]
        self.assertIn("決まった文法が無いので見ない: .gitignore（1 行）", self.notes(rows))
        _code, out = self.main(rows=rows)                 # 流すときも言う（黙って見ないことにしない）
        self.assertIn("文法の確かめ: 決まった文法が無いので見ない: .gitignore（1 行）", out)

    def test_a_test_that_cannot_be_loaded_is_not_counted_as_caught(self) -> None:
        for kind, after in (("NameError", "undefined_name\ndef ok(x):"),
                            ("ImportError", "from pkg import no_such_thing\ndef ok(x):")):
            with self.subTest(kind=kind):
                code, out = self.main(rows=[("守り: 読み込みで落ちる", "pkg/guard.py", "def ok(x):", after, "test_guard")])
                self.assertEqual(code, 1, out)
                self.assertIn("test_guard は**試験を読み込めずに落ちた**", out)
                self.assertNotIn("test_guard は落ちた", out, "読み込めずに落ちたのを、 守りが効いたと数えた")

    def test_the_load_check_reads_results_per_test(self) -> None:
        """読み込みの失敗は、 試験の名前ごとの結果で見る。 流し手が結果を書けずに止まったとき（None）も数えない。"""
        lf = E._load_failed
        self.assertTrue(lf(None), "流し手が結果を書けずに止まったのを、 守りが効いたと数えた（#206 の 4-a）")
        self.assertIsNone(E._read_result(self.repo / "no_such_result.json"))
        self.write("broken.json", "{")
        self.assertIsNone(E._read_result(self.repo / "broken.json"))
        self.assertTrue(lf({"load_failed": ["a"], "in_import": [], "failed": []}))
        self.assertTrue(lf({"load_failed": [], "in_import": ["t.T.test_x"], "failed": ["t.T.test_x"]}))
        self.assertFalse(lf({"load_failed": ["a"], "in_import": [], "failed": ["b.T.test_y"]}),
                         "ほかの試験が捕まえたのを、 読み込みの失敗と数えた")
        self.assertFalse(lf({"load_failed": [], "in_import": [], "failed": ["b.T.test_y"]}))

    def test_a_runner_that_stops_without_a_result_is_not_counted_as_caught(self) -> None:
        """試験の流し手が結果を書けずに止まった行は、 守りを確かめたことにしない（#206 の 4-a）。"""
        self.write("test_exit.py", "import os\nimport unittest\nfrom pkg.guard import ok\n\n\n"
                                   "class T(unittest.TestCase):\n"
                                   "    def test_negative_is_refused(self):\n"
                                   "        if ok(-1):\n"
                                   "            os._exit(1)        # 流し手が結果を書く前に止まる\n")
        code, out = self.main("test_exit")
        self.assertEqual(code, 1, out)
        self.assertIn("test_exit は**試験を読み込めずに落ちた**", out)
        self.assertNotIn("test_exit は落ちた", out)

    def test_an_assert_message_with_a_child_output_is_still_caught(self) -> None:
        """子の unittest の出力を assert の文に入れて落ちる試験は、 守りが効いたと数える。"""
        self.write("test_guard.py", "import unittest\nfrom pkg.guard import ok\n\n\n"
                                    "class T(unittest.TestCase):\n"
                                    "    def test_negative_is_refused(self):\n"
                                    "        self.assertFalse(ok(-1), '\\nERROR: test_x (unittest.loader._FailedTest)\\n')\n")
        code, out = self.main("test_guard")
        self.assertEqual(code, 0, out)
        self.assertIn("test_guard は落ちた", out)

    def test_one_unloadable_name_beside_a_test_that_caught(self) -> None:
        """名前を並べた行で 1 つだけ読み込めなくても、 ほかの試験が捕まえれば、 守りが効いたと数える。"""
        self.write("pkg/guard.py", "def helper():\n    return 1\n\n\ndef ok(x):\n    return x > 0\n")
        self.write("test_helper.py", "import unittest\nfrom pkg.guard import helper\n\n\n"
                                     "class H(unittest.TestCase):\n    def test_helper(self):\n"
                                     "        self.assertEqual(helper(), 1)\n")
        code, out = self.main(rows=[("守り: 負の数も通す（helper も消える）", "pkg/guard.py",
                                     "def helper():\n    return 1\n\n\ndef ok(x):\n    return x > 0\n",
                                     "def ok(x):\n    return True\n", "test_helper test_guard")])
        self.assertEqual(code, 0, out)
        self.assertIn("test_helper test_guard は落ちた", out)

    LATE = ("import importlib\nimport unittest\n\n\n"
            "class L(unittest.TestCase):\n"
            "    def setUp(self):\n        self.guard = importlib.import_module('pkg.guard')\n\n"
            "    def test_negative_is_refused(self):\n        self.assertFalse(self.guard.ok(-1))\n")

    def test_an_import_error_after_the_test_started_is_not_counted_as_caught(self) -> None:
        """setUp で読み込むモジュールの本体の NameError など（試験が始まった後の読み込みの誤り）も、 守りが効いたと
        数えない。 読み込みの誤りでない例外（ValueError など）は、 守りが効いたと数える。"""
        self.write("test_late.py", self.LATE)
        for kind, after in (("NameError", "undefined_name\ndef ok(x):"),
                            ("ImportError", "from pkg import no_such_thing\ndef ok(x):"),
                            # 本体から呼んだ関数の中・クラスの本体の中（最も内側の枠が <module> でない）
                            ("本体から呼んだ関数の中", "def _h():\n    return undefined_name\n\n\nX = _h()\n\n\ndef ok(x):"),
                            ("クラスの本体の中", "class _C:\n    v = undefined_name\n\n\ndef ok(x):")):
            with self.subTest(kind=kind):
                code, out = self.main(rows=[("守り: 読み込みで落ちる", "pkg/guard.py", "def ok(x):", after, "test_late")])
                self.assertEqual(code, 1, out)
                self.assertIn("test_late は**試験を読み込めずに落ちた**", out)
        code, out = self.main(rows=[("守り: 読み込むと止める", "pkg/guard.py", "def ok(x):",
                                     "raise ValueError('guard')\ndef ok(x):", "test_late")])
        self.assertEqual(code, 0, out)
        self.assertIn("test_late は落ちた", out)

    def test_an_import_error_in_a_subtest_is_not_counted_as_caught(self) -> None:
        """subTest の中で読み込むモジュールの本体の誤りも、 守りが効いたと数えない。"""
        self.write("test_sub.py", "import importlib\nimport unittest\n\n\n"
                                  "class S(unittest.TestCase):\n"
                                  "    def test_negative_is_refused(self):\n"
                                  "        with self.subTest(n=-1):\n"
                                  "            self.assertFalse(importlib.import_module('pkg.guard').ok(-1))\n")
        code, out = self.main(rows=[("守り: 読み込みで落ちる", "pkg/guard.py", "def ok(x):",
                                     "undefined_name\ndef ok(x):", "test_sub")])
        self.assertEqual(code, 1, out)
        self.assertIn("test_sub は**試験を読み込めずに落ちた**", out)

    def test_an_unloadable_name_beside_a_late_import_error_is_not_caught(self) -> None:
        """名前を並べた行で、 1 つが読み込めず、 もう 1 つが本体から呼んだ関数の中の誤りで落ちても、 守りが効いたと
        数えない（どちらの試験も守りを確かめていない）。"""
        self.write("test_late.py", self.LATE)
        code, out = self.main(rows=[("守り: 読み込みで落ちる", "pkg/guard.py", "def ok(x):",
                                     "def _h():\n    return undefined_name\n\n\nX = _h()\n\n\ndef ok(x):",
                                     "test_guard test_late")])
        self.assertEqual(code, 1, out)
        self.assertIn("test_guard test_late は**試験を読み込めずに落ちた**", out)

    def test_the_runner_finds_modules_after_a_chdir(self) -> None:
        """流し手は `python -m unittest` と同じく、 作業の場所を絶対の道で読む。"""
        self.write("test_chdir.py", "import importlib\nimport os\nimport tempfile\nimport unittest\n\n\n"
                                    "class C(unittest.TestCase):\n"
                                    "    def test_import_after_chdir(self):\n"
                                    "        here = os.getcwd()\n"
                                    "        with tempfile.TemporaryDirectory() as d:\n"
                                    "            os.chdir(d)\n"
                                    "            try:\n"
                                    "                self.assertTrue(importlib.import_module('pkg.guard').ok(1))\n"
                                    "            finally:\n"
                                    "                os.chdir(here)\n")
        passed, tail = E.run(self.repo, "test_chdir")
        self.assertTrue(passed, tail)

    def test_the_runner_reads_like_python_m_unittest(self) -> None:
        self.write("test_path.py", "import os\nimport sys\nimport unittest\n\n\n"
                                   "class T(unittest.TestCase):\n"
                                   "    def test_first_path_is_the_cwd(self):\n"
                                   "        self.assertEqual(sys.path[0], os.getcwd())\n")
        r = subprocess.run([sys.executable, "-m", "unittest", "test_path"], cwd=str(self.repo),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])          # -m では通る（比べる元）
        ok, tail = E.run(self.repo, "test_path")
        self.assertTrue(ok, tail)

    @unittest.skipIf(sys.version_info < (3, 12), "`python -m unittest` が 5 で終わるのは 3.12 から")
    def test_a_check_that_runs_no_tests_fails(self) -> None:
        self.write("test_empty.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    pass\n")
        ok, tail = E.run(self.repo, "test_empty")
        self.assertFalse(ok, tail)


class SecondsToolTest(_Repo, unittest.TestCase):
    """秒の表を作る道具（`python scripts/ci/mutation_engine.py seconds`）。"""

    def tool(self, *logs: str) -> "tuple[int, dict | None, str]":
        paths = []
        for n, text in enumerate(logs):
            p = self.tmp / f"{n}.log"
            p.write_text(text, encoding="utf-8")
            paths.append(str(p))
        out = self.tmp / "made.json"
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = E.seconds_main(["--out", str(out), *paths])
        table = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        return code, table, said.getvalue()

    def test_the_tool_reads_the_lines_main_prints(self) -> None:
        rows = [("守り → 1: 負の数も通す", "pkg/guard.py", "return x > 0", "return True", "test_guard"),
                ("守り 2: -1 も通す", "pkg/guard.py", "return x > 0", "return x > -5", "test_guard")]
        code, out = self.main("test_guard", None, rows)
        self.assertEqual(code, 0, out)
        code, table, said = self.tool(out)
        self.assertEqual(code, 0, said)
        self.assertEqual(list(table), ["test_guard"], "変異の道具が出す結果の行を読めない")

    def test_each_check_gets_the_mean_seconds_of_its_rows(self) -> None:
        log = ("  OK  守り a → tests.x は落ちた（1.0 秒）\n"
               "  OK  守り b → tests.x は落ちた（3.0 秒）\n"
               "  NG  守り c → script:tests/y.sh は**通ってしまった**（0.5 秒）\n"
               "壊す前の確かめ: ...\n")
        code, table, said = self.tool(log, "  OK  守り d → tests.x は落ちた（2.0 秒）\n")
        self.assertEqual(code, 0, said)
        self.assertEqual(table, {"tests.x": 2.0, "script:tests/y.sh": 0.5})

    def test_both_words_of_the_load_failure_are_read(self) -> None:
        # 前の PDM の記録は「検査を読み込めずに」、 今と撮像側は「試験を読み込めずに」
        code, table, said = self.tool("  NG  守り a → tests.x は**検査を読み込めずに落ちた**（1.0 秒）\n"
                                      "  NG  守り b → tests.y は**試験を読み込めずに落ちた**（2.0 秒）\n")
        self.assertEqual(code, 0, said)
        self.assertEqual(table, {"tests.x": 1.0, "tests.y": 2.0})

    def test_nothing_is_written_without_result_lines(self) -> None:
        code, table, said = self.tool("Ran 3 tests in 0.1s\n\nOK\n")
        self.assertEqual(code, 2, said)
        self.assertIsNone(table, "結果の行が無いのに、 秒の表を書いた（表が空になる）")

    def test_the_command_line(self) -> None:
        log = self.tmp / "a.log"
        log.write_text("  OK  守り a → tests.x は落ちた（1.0 秒）\n", encoding="utf-8")
        out = self.tmp / "cli.json"
        r = subprocess.run([sys.executable, str(ENGINE), "seconds", "--out", str(out), str(log)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8")), {"tests.x": 1.0})
        for args in ([], ["seconds"], ["other"]):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, str(ENGINE), *args], capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stderr)


class WorkflowTest(unittest.TestCase):
    """workflow の変異の job の形（各 Core の試験が、 自分の workflow に使う）。"""

    WF = ("name: x\n\njobs:\n"
          "  product:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo\n\n"
          "  mutation-1:\n    if: github.event_name != 'push'\n    timeout-minutes: 15\n    steps:\n"
          "      - run: python scripts/ci/mutation_check.py --part 1/2\n\n"
          "  mutation-2:\n    if: github.event_name != 'push'\n    timeout-minutes: 15\n    steps:\n"
          "      # 注釈は見ない（python scripts/ci/mutation_check.py と書いても）\n"
          "      - run: python scripts/ci/mutation_check.py --part 2/2\n")

    def test_a_good_workflow_has_no_problems(self) -> None:
        self.assertEqual(E.workflow_parts(self.WF), [(1, 2), (2, 2)])
        self.assertEqual(E.workflow_problems(self.WF), [])

    def test_problems_are_found(self) -> None:
        cases = (
            ("部分（K）が 1〜N まで漏れなく並んでいない", self.WF.replace("--part 2/2", "--part 1/2")),
            ("分け方（N）がそろっていない", self.WF.replace("--part 2/2", "--part 2/3")),
            ("分けた変異の job の中身が、 部分の番号のほかで違う",
             self.WF.replace("--part 2/2\n", "--part 2/2\n    continue-on-error: true\n")),
            ("変異の job に timeout-minutes: が無い", self.WF.replace("    timeout-minutes: 15\n", "")),
            ("workflow が変異の道具を流していない", "name: x\n\njobs:\n  product:\n    steps:\n      - run: echo\n"),
        )
        for want, wf in cases:
            with self.subTest(want=want):
                got = E.workflow_problems(wf)
                self.assertTrue(any(p.startswith(want) for p in got), got)

    def test_other_ways_to_write_the_jobs_are_still_checked(self) -> None:
        """jobs の行の注釈・CRLF・引用符つきの job の名前でも、 片方だけ緩めた job を見逃さない（#208 の Reviewer B）。"""
        loose = self.WF.replace("--part 2/2\n", "--part 2/2\n    continue-on-error: true\n")
        for name, wf in (("注釈", loose.replace("\njobs:\n", "\njobs:  # 注釈\n")),
                         ("CRLF", loose.replace("\n", "\r\n")),
                         ("引用符", loose.replace("  mutation-1:", '  "mutation-1":').replace("  mutation-2:", "  'mutation-2':"))):
            with self.subTest(name):
                got = E.workflow_problems(wf)
                self.assertTrue(any(p.startswith("分けた変異の job の中身が") for p in got), got)
                self.assertEqual(E.workflow_problems(wf.replace("    continue-on-error: true\n", "")
                                                     .replace("    continue-on-error: true\r\n", "")), [])

    def test_jobs_that_cannot_be_read_are_a_problem(self) -> None:
        """job を読めない書き方は、 流す行の数との食い違いとして止める（黙って通さない）。"""
        for name, wf in (("jobs の節が無い", self.WF.replace("\njobs:\n", "\nother:\n")),
                         ("job の下げが違う", self.WF.replace("\n  mutation-", "\n    mutation-"))):
            with self.subTest(name):
                got = E.workflow_problems(wf)
                self.assertTrue(any(p.startswith("変異の job を読めない") for p in got), got)

    def test_unusual_ways_to_run_the_tool_are_not_let_through(self) -> None:
        self.assertEqual(E.workflow_parts("      python3 scripts/ci/mutation_check.py --part=2/2\n"), [(2, 2)])
        for bad in ("      python scripts/ci/mutation_check.py\n",
                    "      python scripts/ci/mutation_check.py --part 1/2 --verbose\n",
                    "      python scripts/ci/mutation_check.py --part one/2\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    E.workflow_parts(bad)
                self.assertEqual(len(E.workflow_problems("jobs:\n" + bad)), 1)


class EngineRowsTest(unittest.TestCase):
    """仕組み自身を壊す行（`ENGINE_MUTATIONS`）。 行が古びていないことをここで見る（行で試験が落ちることは、 正本の
    CI の段 `python scripts/ci/mutation_engine.py self` が確かめる。 #406）。"""

    ROOT = HERE.parents[1]

    def test_the_rows_run_on_this_repository(self) -> None:
        """正本の写しに当てる表（`self`）は、 この Repository の根から、 仕組み自身を壊す行だけを流す。 正本の CI が流す。"""
        table = E.self_table()
        self.assertEqual(table.root.resolve(), self.ROOT.resolve())
        self.assertEqual(table.rows, E.ENGINE_MUTATIONS)
        wf = self.ROOT / ".github" / "workflows" / "basic-checks.yml"
        if not (self.ROOT / ".github" / "workflows" / "basic-checks-reusable.yml").is_file():
            self.skipTest("正本でない（写しを置いた Core）")
        runs = [ln.strip() for ln in wf.read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("#")]
        self.assertIn("run: python scripts/ci/mutation_engine.py self", runs, "正本の CI が仕組み自身を壊す行を流す")

    def test_the_rows_point_at_this_engine_and_these_tests(self) -> None:
        self.assertEqual((self.ROOT / E.ENGINE_FILE).resolve(), ENGINE)
        self.assertEqual((self.ROOT / Path(*E.ENGINE_TESTS.split("."))).with_suffix(".py").resolve(),
                         Path(__file__).resolve())

    def test_every_row_finds_its_target_in_the_code_and_reads_after_applying(self) -> None:
        src = ENGINE.read_text(encoding="utf-8")
        table_at = src.index("\nENGINE_MUTATIONS = (")
        self.assertGreaterEqual(len(E.ENGINE_MUTATIONS), 60)
        for label, rel, before, after, _check in E.ENGINE_MUTATIONS:
            with self.subTest(label=label):
                self.assertEqual(rel, E.ENGINE_FILE)
                self.assertIn(before, src, "壊す対象が見つからない（仕組みの書き方が変わった？）")
                self.assertLess(src.index(before), table_at, "壊す先が、 仕組みのコードでなく表の中にある")
                self.assertNotEqual(before, after)
        table = E.Table(rows=E.ENGINE_MUTATIONS, root=self.ROOT, seconds=self.ROOT / "none.json")
        self.assertEqual(E.syntax_errors(table, self.ROOT), [], "当てると読めなくなる行がある")

    def test_every_row_names_tests_that_are_here(self) -> None:
        prefix = E.ENGINE_TESTS + "."
        for label, _rel, _before, _after, check in E.ENGINE_MUTATIONS:
            for name in check.split():
                with self.subTest(label=label, name=name):
                    self.assertTrue(name.startswith(prefix), name)
                    cls, meth = name[len(prefix):].split(".")
                    self.assertTrue(callable(getattr(globals()[cls], meth, None)), f"{name} が無い")

    def test_the_rows_are_distinct(self) -> None:
        labels = [r[0] for r in E.ENGINE_MUTATIONS]
        self.assertEqual(len(labels), len(set(labels)), "同じ説明の行がある")
        pairs = [(r[2], r[3]) for r in E.ENGINE_MUTATIONS]
        self.assertEqual(len(pairs), len(set(pairs)), "同じ壊し方の行がある")


if __name__ == "__main__":
    unittest.main()
