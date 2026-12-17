#!/usr/bin/env python3
"""評価の記録の型の検査（`evaluation_record_check.py`）の試験（#457）。

守ること:
  ・Pull Request が足した・変えた `evaluation/` の下のファイルだけを照らし、 型から外れた物があれば落ちる（終了コード 1）
  ・記録を変えない Pull Request と、 今ある記録（型どおりでない物も）を変えない Pull Request は落ちない（変えていない記録は
    読まない）。 消した記録と置き場の説明（`evaluation/README.md`）は照らさない。 名前を変えた記録は新しい名前で照らす
  ・差は、 基準と HEAD の共通の祖先から（基準が先に進んでも、 基準の側の変更を数えない）。 GitHub の Pull Request の浅い
    merge の commit の checkout では、 基準そのものから
  ・照らしは `/experiment` の道具（`.claude/scripts/work-setup.py` の `check_record`）と同じ 1 つの実装で、 出す物も同じ
  ・記録の中身を出さない（道と行の番号と種類だけ）。 道の制御文字で行を偽らせない
  ・基準を読めない・引数の誤り・照らしの道具が無いときは、 合格と言わない（終了コード 2）
  ・再利用 workflow の入力（既定 true）と段の形（式を run の中に書かない・基準が無いときだけ取る・ガードの回帰テストの段より
    前）。 段の命令そのものを、 浅い merge の commit の checkout で流しても照らす

本物の Repository には触れない（一時フォルダに Repository を作って流す）。 書いてはいけない物の見本は、 この Repository が
Public なので、 字のまま書かずに組み立てる。
"""
from __future__ import annotations

import os

# 流す人の環境の GIT_ で始まる変数を外す（受け継いだ GIT_DIR などで、 一時の Repository でなくほかの Repository に効かない
# ように。 MirumeAI/.github#289）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

import contextlib                                           # noqa: E402
import importlib.util                                       # noqa: E402
import io                                                   # noqa: E402
import re                                                   # noqa: E402
import subprocess                                           # noqa: E402
import sys                                                  # noqa: E402
import tempfile                                             # noqa: E402
import textwrap                                             # noqa: E402
import unittest                                             # noqa: E402
from pathlib import Path                                    # noqa: E402
from unittest import mock                                   # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOL = HERE / "evaluation_record_check.py"
WORK_SETUP = ROOT / ".claude" / "scripts" / "work-setup.py"
REUSABLE = ROOT / ".github" / "workflows" / "basic-checks-reusable.yml"
INPUT = "run-evaluation-record-check"
STEP = "- name: 評価の記録の型"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ENV = dict(os.environ, **GIT_ENV)
SHA = "sha256:" + "ab" * 32
#: 書いてはいけない物の見本（文書用に取ってある住所。 字のまま書かない）
SAMPLE_IP = ".".join(("192", "0", "2", "10"))
#: 型どおりでない、 今ある記録の見本（名前も見出しも型の外）
OLD_RECORDS = {"evaluation/notes_plan.md": "# 計画\n\n## 方針\n\n分けて評価する。\n",
               "evaluation/2026-11-01_old.md": "# 前の記録\n\n## 結果\n\n良かった。\n"}


def good_record(**change: str) -> str:
    parts = {"目的": "方式 A と B のどちらを使うかを決める。",
             "データの版": f"- 評価: DS-01・120 枚・40 MB・{SHA}",
             "条件": "Baseline から前処理だけを変えた。",
             "結果": "| 指標 | 値 | 成功条件 |\n|---|---|---|\n| 見逃し | 0/40 | 0 |",
             "結論": "採用。 成功条件を満たした。",
             "次": "製品のパッケージに入れる。"}
    parts.update(change)
    return "# 題\n\n" + "".join(f"## {k}\n\n{v}\n\n" for k, v in parts.items())


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True, text=True, env=ENV)
    return r.stdout.strip()


def put(repo: Path, files: dict, message: str, remove: tuple = ()) -> str:
    """ファイルを書いて（消して）commit し、 commit を返す。"""
    for rel in remove:
        git(repo, "rm", "-q", rel)
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run_tool(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], capture_output=True, text=True,
                          env=dict(ENV, CI_ROOT=str(root)), cwd=str(root))


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    """基準の main（置き場の説明と、 型どおりでない今ある記録 2 つ）と、 そこから分かれた Pull Request の Branch。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.base = put(self.repo, {"evaluation/README.md": "# evaluation/\n\n説明。\n", "src/x.py": "X = 1\n",
                                    **OLD_RECORDS}, "基準")
        git(self.repo, "switch", "-q", "-c", "pr")

    def check(self, *args: str, root: "Path | None" = None) -> subprocess.CompletedProcess:
        return run_tool(root or self.repo, *(args or ("--base-ref", self.base)))

    def assert_pass(self, r: subprocess.CompletedProcess, count: int) -> None:
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"照らす記録: {count} 件", r.stdout)
        self.assertIn(f"結果: PASS（{count} 件）", r.stdout)

    def assert_fail(self, r: subprocess.CompletedProcess, bad: int, count: int) -> None:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"照らす記録: {count} 件", r.stdout)
        self.assertIn(f"結果: FAIL（型から外れた記録 {bad} 件 / {count} 件）", r.stdout)

    def assert_old_records_not_read(self, r: subprocess.CompletedProcess) -> None:
        for rel in OLD_RECORDS:
            self.assertNotIn(rel, r.stdout + r.stderr)


class ChangedRecordsTest(Base):

    def test_a_pr_without_records_passes_and_does_not_read_the_old_ones(self) -> None:
        put(self.repo, {"src/x.py": "X = 2\n"}, "記録を変えない")
        r = self.check()
        self.assert_pass(r, 0)
        self.assert_old_records_not_read(r)
        self.assertIn(f"基準からの差（{self.base[:12]} から HEAD）", r.stdout)

    def test_a_new_record_in_form_passes(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_a.md": good_record()}, "型どおりの記録")
        r = self.check()
        self.assert_pass(r, 1)
        self.assertIn("OK: evaluation/2026-12-17_a.md", r.stdout)
        self.assert_old_records_not_read(r)

    def test_a_new_record_out_of_form_fails(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_a.md": good_record(),
                        "evaluation/2026-12-17_b.md": good_record(結論="良かった。"),
                        "evaluation/notes.md": good_record()}, "型から外れた記録")
        r = self.check()
        self.assert_fail(r, 2, 3)
        self.assertIn("OK: evaluation/2026-12-17_a.md", r.stdout)
        self.assertIn("NG: evaluation/2026-12-17_b.md\n  - `## 結論` が 採用・不採用・続ける のどれかで始まらない", r.stdout)
        self.assertIn("NG: evaluation/notes.md\n  - 名前が `<YYYY-MM-DD>_<題>.md` の形ではない", r.stdout)
        self.assertIn("work-setup.py check", r.stdout)
        self.assert_old_records_not_read(r)

    def test_a_changed_old_record_is_checked(self) -> None:
        # 今ある記録も、 変えたら型に合わせる（移りの扱いは人の判断。 #457 の Pull Request の本文）
        put(self.repo, {"evaluation/2026-11-01_old.md": OLD_RECORDS["evaluation/2026-11-01_old.md"] + "追記。\n"},
            "今ある記録を変える")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertIn("NG: evaluation/2026-11-01_old.md", r.stdout)
        self.assertNotIn("evaluation/notes_plan.md", r.stdout)

    def test_the_readme_and_deleted_records_are_not_checked(self) -> None:
        put(self.repo, {"evaluation/README.md": "# evaluation/\n\n説明を直した。\n"}, "説明と記録を消す",
            remove=("evaluation/notes_plan.md",))
        r = self.check()
        self.assert_pass(r, 0)
        self.assert_old_records_not_read(r)
        self.assertNotIn("evaluation/README.md:", r.stdout)

    def test_a_renamed_record_is_checked_by_its_new_name(self) -> None:
        git(self.repo, "mv", "evaluation/notes_plan.md", "evaluation/2026-12-17_plan.md")
        put(self.repo, {}, "名前だけを変える")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertIn("NG: evaluation/2026-12-17_plan.md", r.stdout)
        self.assertNotIn("notes_plan", r.stdout)
        put(self.repo, {"evaluation/2026-12-17_plan.md": good_record()}, "型に合わせる")
        self.assert_pass(self.check(), 1)

    def test_every_file_under_the_folder_is_a_record(self) -> None:
        put(self.repo, {"evaluation/figure.png": "\x89PNG\n", "evaluation/sub/README.md": "# 下の説明\n"}, "記録でない物")
        r = self.check()
        self.assert_fail(r, 2, 2)
        self.assertIn("NG: evaluation/figure.png\n  - 名前が", r.stdout)
        self.assertIn("NG: evaluation/sub/README.md\n  - 名前が", r.stdout)

    def test_a_link_is_not_a_record(self) -> None:
        os.symlink("../src/x.py", self.repo / "evaluation" / "2026-12-17_link.md")
        put(self.repo, {}, "リンク")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertIn("NG: evaluation/2026-12-17_link.md\n  - 普通のファイルではない", r.stdout)

    def test_what_records_must_not_hold_is_found_without_showing_it(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_a.md": good_record(条件=f"機体は {SAMPLE_IP} で流した。")}, "書かない物")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertRegex(r.stdout, r"\n  - \d+ 行: 記録に書かない物（IPv4 の住所）\n")
        self.assertNotIn(SAMPLE_IP, r.stdout + r.stderr)

    def test_control_characters_in_names_do_not_make_lines(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_a\nOK: evaluation/fake.md": good_record()}, "制御文字の名前")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertIn("NG: evaluation/2026-12-17_a?OK: evaluation/fake.md", r.stdout)
        self.assertNotIn("\nOK: evaluation/fake.md", r.stdout)

    def test_the_base_moving_on_is_not_counted(self) -> None:
        # Pull Request が分かれた後に、 基準の main が今ある記録を変え、 型から外れた記録を足した。 Pull Request の差に数えない
        put(self.repo, {"evaluation/2026-12-17_a.md": good_record()}, "Pull Request の記録")
        git(self.repo, "switch", "-q", "main")
        moved = put(self.repo, {"evaluation/2026-11-01_old.md": "# 前の記録\n\n## 結果\n\n直した。\n",
                                "evaluation/2026-12-16_main.md": "# main\n"}, "main が進む")
        git(self.repo, "switch", "-q", "pr")
        r = self.check("--base-ref", moved)
        self.assert_pass(r, 1)
        self.assertIn("OK: evaluation/2026-12-17_a.md", r.stdout)
        self.assertNotIn("2026-12-16_main.md", r.stdout)
        self.assertIn(f"（{self.base[:12]} から HEAD）", r.stdout)
        # 短い形の基準も受ける
        self.assert_pass(self.check("--base-ref", moved[:7]), 1)

    def test_all_checks_every_record(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_a.md": good_record()}, "記録")
        r = self.check("--all")
        self.assert_fail(r, 2, 3)
        for rel in OLD_RECORDS:
            self.assertIn(f"NG: {rel}", r.stdout)
        self.assertIn("OK: evaluation/2026-12-17_a.md", r.stdout)
        self.assertNotIn("evaluation/README.md:", r.stdout)


class CannotCheckTest(Base):
    """照らせないときは、 合格と言わない（終了コード 2）。 基準が無い（Pull Request でない）ときだけ、 照らさずに 0。"""

    def test_without_a_base_it_says_it_does_not_check(self) -> None:
        put(self.repo, {"evaluation/2026-12-17_b.md": "# 型の外\n"}, "型から外れた記録")
        r = run_tool(self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("基準が無い（Pull Request でない）ので、 評価の記録は照らしません", r.stdout)
        self.assertNotIn("結果: PASS", r.stdout)

    def test_wrong_arguments(self) -> None:
        for args in (("--base-ref",), ("--base-ref", "main"), ("--base-ref", "-x"), ("--base-ref", self.base, "x"),
                     ("--all", "x"), ("--bogus",), (self.base,)):
            with self.subTest(args=args):
                r = run_tool(self.repo, *args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("使い方: evaluation_record_check.py", r.stderr)
                self.assertNotIn("結果:", r.stdout)

    def test_a_base_it_cannot_read(self) -> None:
        r = run_tool(self.repo, "--base-ref", "0" * 40)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("照らせません: 基準の commit を読めません", r.stderr)
        self.assertNotIn("結果:", r.stdout)

    def test_outside_git(self) -> None:
        plain = self.tmp / "plain"
        (plain / "evaluation").mkdir(parents=True)
        for args in (("--all",), ("--base-ref", self.base)):
            with self.subTest(args=args):
                r = run_tool(plain, *args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("照らせません", r.stderr)

    def test_without_the_check_of_the_experiment_tool(self) -> None:
        mod = load("_evaluation_record_check_without_tool", TOOL)
        mod.WORK_SETUP = self.tmp / "missing" / "work-setup.py"
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"CI_ROOT": str(self.repo)}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = mod.main(["--all"])
        self.assertEqual(rc, 2)
        self.assertIn("照らせません: 型の照らしの道具がありません（work-setup.py）", err.getvalue())
        self.assertNotIn("結果:", out.getvalue())


class SameCheckAsTheExperimentToolTest(unittest.TestCase):
    """照らしは `/experiment` の道具の `check_record` と同じ 1 つの実装（二重に書かない）。"""

    def test_it_uses_the_check_of_the_experiment_tool(self) -> None:
        mod = load("_evaluation_record_check_same", TOOL)
        self.assertEqual(mod.WORK_SETUP, WORK_SETUP)
        fn = mod.load_check_record()
        self.assertEqual(Path(fn.__code__.co_filename).resolve(), WORK_SETUP.resolve())
        self.assertEqual(fn.__name__, "check_record")

    def test_the_problems_are_the_same_as_the_local_check(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        repo = Path(td.name)
        git(repo, "init", "-q", "-b", "main")
        base = put(repo, {"evaluation/README.md": "# 説明\n"}, "基準")
        records = {"evaluation/2026-12-17_a.md": good_record(結論="良かった。"),
                   "evaluation/2026-12-17_b.md": good_record(データの版="DS-01", 次=""),
                   "evaluation/2026-12-17_c.md": good_record().replace("## 条件", "## 条件と考察"),
                   "evaluation/2026-12-17_d.md": good_record(条件=f"{SAMPLE_IP}・（記入: 残り）"),
                   "evaluation/x.md": good_record(), "evaluation/2026-02-30_e.md": good_record()}
        put(repo, records, "記録")
        r = run_tool(repo, "--base-ref", base)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for rel in records:
            with self.subTest(record=rel):
                local = subprocess.run([sys.executable, "-B", str(WORK_SETUP), "check", str(repo / rel)],
                                       capture_output=True, text=True, env=ENV)
                self.assertEqual(local.returncode, 1, local.stdout)
                want = local.stdout.split("\n", 1)[1]          # 1 行目（NG: <名前>）の後の、 外れた所の行
                self.assertTrue(want.startswith("  - "), local.stdout)
                self.assertIn(f"NG: {rel}\n{want}", r.stdout)


def _step(text: str) -> str:
    """再利用 workflow の、 評価の記録の型の段（次の段の前まで）。"""
    at = text.index(STEP)
    nxt = text.find("\n      - name:", at + 1)
    return text[at:] if nxt < 0 else text[at:nxt]


def _run_block(step: str) -> str:
    """段の `run: |` の中身（字下げを外した shell の命令）。"""
    return textwrap.dedent(step.split("run: |\n", 1)[1]).rstrip("\n") + "\n"


class ItIsWiredIntoTheReusableWorkflowTest(unittest.TestCase):
    """再利用 workflow の入力（既定 true。 evaluation/ を持たない Repository では照らす物が無い。 止めるときは呼び出し側が
    false を渡す）と、 段の形。 2026-12-17 の利用者の決定（#457 の Pull Request の問い C の 1）。"""

    def setUp(self) -> None:
        self.text = REUSABLE.read_text(encoding="utf-8")

    def test_the_input_is_on_by_default(self) -> None:
        m = re.search(rf"^      {INPUT}:\n((?:        .*\n)+)", self.text, re.M)
        self.assertIsNotNone(m, f"入力 {INPUT} の宣言")
        block = m.group(1)
        self.assertIn("        type: boolean\n", block)
        self.assertIn("        required: false\n", block)
        self.assertIn("        default: true\n", block)

    def test_the_step(self) -> None:
        step = _step(self.text)
        self.assertIn(f"if: ${{{{ inputs.{INPUT} }}}}", step)
        self.assertIn("CI_ROOT: ${{ github.workspace }}/target", step)
        self.assertIn("BASE_SHA: ${{ github.event.pull_request.base.sha }}", step)
        run = step.split("run: |", 1)[1]
        self.assertNotIn("${{", run, "式を run の中に書かない（環境変数で渡す）")
        self.assertIn('python validators/scripts/ci/evaluation_record_check.py --base-ref "$BASE_SHA"', run)
        # 基準を取りに行くのは、 手元に無いときだけ（1 度）
        self.assertLess(run.index('cat-file -e "$BASE_SHA^{commit}"'), run.index('git -C "$CI_ROOT" fetch'))
        self.assertEqual(run.count("fetch"), 1)
        # 入力を見るのは、 この段だけ
        self.assertEqual(self.text.count(f"inputs.{INPUT}"), 1)

    def test_the_step_comes_before_the_guard_test(self) -> None:
        # 呼び出し側の hook を流す段（ガードの回帰テスト）より前（hook は Pull Request の中身なので、 その後の段は書き換えられた
        # 環境で動きうる）
        self.assertLess(self.text.index(STEP), self.text.index("- name: guard-main.sh の回帰テスト"))


class TheStepOnAShallowMergeCheckoutTest(unittest.TestCase):
    """段の命令そのものを、 GitHub の Pull Request の checkout の形（merge の commit 1 つだけの浅い clone）で流す。 基準を取り、
    基準からの差（Pull Request の差）だけを照らす。 Required Verification の形（head の深い clone）は ChangedRecordsTest。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.origin = self.tmp / "origin"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        # GitHub と同じく、 届く commit は hash で取れる
        git(self.origin, "config", "uploadpack.allowReachableSHA1InWant", "true")
        self.base = put(self.origin, {"evaluation/README.md": "# 説明\n", **OLD_RECORDS}, "基準")
        self.ws = self.tmp / "ws"
        self.ws.mkdir()
        os.symlink(ROOT, self.ws / "validators")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        os.symlink(sys.executable, self.bin / "python")
        self.script = _run_block(_step(REUSABLE.read_text(encoding="utf-8")))

    def merge_checkout(self, files: dict) -> Path:
        """Pull Request の Branch に files を足し、 基準と合わせた merge の commit を、 浅い clone で取り出す。"""
        git(self.origin, "switch", "-q", "-c", "pr", self.base)
        put(self.origin, files, "Pull Request")
        git(self.origin, "switch", "-q", "main")
        put(self.origin, {"src/y.py": "Y = 1\n"}, "main が進む")
        git(self.origin, "switch", "-q", "-c", "merge")
        git(self.origin, "merge", "-q", "--no-ff", "-m", "merge", "pr")
        git(self.origin, "switch", "-q", "main")
        target = self.ws / "target"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "merge", self.origin.as_uri(), str(target)],
                       check=True, capture_output=True, env=ENV)
        return target

    def run_step(self, base: str) -> subprocess.CompletedProcess:
        env = dict(ENV, CI_ROOT=str(self.ws / "target"), BASE_SHA=base,
                   PATH=str(self.bin) + os.pathsep + os.environ.get("PATH", ""))
        return subprocess.run(["bash", "-e", "-c", self.script], cwd=str(self.ws), capture_output=True, text=True,
                              env=env)

    def test_it_takes_the_base_and_checks_only_the_pr(self) -> None:
        main_tip = git(self.origin, "rev-parse", "main")
        target = self.merge_checkout({"evaluation/2026-12-17_b.md": good_record(結論="良かった。")})
        base = git(self.origin, "rev-parse", "main")      # merge の commit の 1 つ目の親（進んだ main）
        self.assertNotEqual(base, main_tip)
        self.assertNotEqual(subprocess.run(["git", "-C", str(target), "cat-file", "-e", f"{base}^{{commit}}"],
                                           capture_output=True, env=ENV).returncode, 0, "基準が初めから手元にある")
        r = self.run_step(base)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"（{base[:12]} から HEAD）", r.stdout, "浅い clone では共通の祖先を読めないので、 基準そのものから")
        self.assertIn("照らす記録: 1 件", r.stdout)
        self.assertIn("NG: evaluation/2026-12-17_b.md", r.stdout)
        for rel in OLD_RECORDS:
            self.assertNotIn(rel, r.stdout)
        self.assertNotIn("src/y.py", r.stdout)

    def test_a_pr_in_form_passes(self) -> None:
        self.merge_checkout({"evaluation/2026-12-17_a.md": good_record(), "src/x.py": "X = 1\n"})
        r = self.run_step(git(self.origin, "rev-parse", "main"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("結果: PASS（1 件）", r.stdout)

    def test_without_a_base_it_does_not_check(self) -> None:
        self.merge_checkout({"evaluation/2026-12-17_b.md": "# 型の外\n"})
        r = self.run_step("")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("照らしません", r.stdout)

    def test_a_base_it_cannot_take(self) -> None:
        self.merge_checkout({"evaluation/2026-12-17_a.md": good_record()})
        r = self.run_step("0" * 40)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("基準の commit を取れませんでした", r.stdout)
        self.assertIn("照らせません: 基準の commit を読めません", r.stderr)


if __name__ == "__main__":
    unittest.main()
