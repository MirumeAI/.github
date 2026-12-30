#!/usr/bin/env python3
"""文書の大きさの検査（`doc_size_check.py`）の試験（#774）。

守ること:
  ・数え方: 300 字を超える表の欄（区切りの行・囲みのコードの中・`\\|` は欄に数えない）・1,000 字を超える行（囲みの中も）・
    8,000 字を超える `CLAUDE.md`（どの段でも。 BOM は字に数えない）
  ・Pull Request が足した・変えた Markdown で、 外れの数を基準より増やしたファイルだけを止める（終了コード 1）。 今ある外れ
    （基準にある物）は、 増やさなければ止めない。 消した物は見ない。 名前を変えた物は前の名前と比べる。 差は共通の祖先から
  ・`CLAUDE.md` は、 8,000 字を超えて基準より長くしたときだけ止める（新しいファイルは基準 0 字）
  ・根の README の 60 行は注意だけ（止めない）
  ・Core の Repository（名前で見分ける）の根の README は、 80 行を超えて伸ばした・300 字を超える行を増やした・見出しの
    名前と順を崩したときに止める。 ほかの Repository では照らさない。 見出しが前から崩れていれば、 増やさない限り止めない
  ・基準が無いときは数えるだけ。 数は 1 行の JSON で、 名前・道を入れない
  ・基準を読めない・引数の誤りでは、 合格と言わない（終了コード 2）

本物の Repository には触れない（一時フォルダに Repository を作って流す）。 名前は作り物の一般の名前だけを使う。
"""
from __future__ import annotations

import os

# 流す人の環境の GIT_ で始まる変数を外す（受け継いだ GIT_DIR などで、 一時の Repository でなくほかの Repository に効かない
# ように。 MirumeAI/.github#289）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

import importlib.util                                       # noqa: E402
import json                                                 # noqa: E402
import subprocess                                           # noqa: E402
import sys                                                  # noqa: E402
import tempfile                                             # noqa: E402
import unittest                                             # noqa: E402
from pathlib import Path                                    # noqa: E402
from unittest import mock                                   # noqa: E402

HERE = Path(__file__).resolve().parent
TOOL = HERE / "doc_size_check.py"
_spec = importlib.util.spec_from_file_location("doc_size_check_for_test", TOOL)
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

#: 作り物の Repository の名前（一般の名前だけ）
CORE = "MirumeAI/GDM-inspection"
OTHER = "MirumeAI/example-docs"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ENV = {k: v for k, v in os.environ.items() if k != "GITHUB_REPOSITORY"}
ENV.update(GIT_ENV)
COUNT_KEYS = {"schema", "files", "claude_md_over", "long_cells", "long_lines", "readme_over", "core_readme",
              "pr_checked", "pr_stopped"}
LONG_CELL = "あ" * (D.CELL_MAX + 1)
LONG_LINE = "い" * (D.LONG_LINE + 1)


def chars(n: int) -> str:
    """ちょうど n 字の文（100 字ごとに改行。 1,000 字を超える行を作らない）。"""
    return ("あ" * 99 + "\n") * (n // 100) + "あ" * (n % 100)


def table(*cells: str) -> str:
    return "| 項目 | 説明 |\n|---|---|\n" + "".join(f"| x | {c} |\n" for c in cells)


def core_readme(name: str = "GDM-inspection", lines: int = 20, heads=D.CORE_README_HEADINGS) -> str:
    body = [f"# {name}", ""]
    for h in heads:
        body += [f"## {h}", "", "本文。", ""]
    body += ["行。"] * max(0, lines - len(body))
    return "\n".join(body) + "\n"


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True, text=True, env=ENV)
    return r.stdout.strip()


def put(repo: Path, files: dict, message: str, remove: tuple = ()) -> str:
    for rel in remove:
        git(repo, "rm", "-q", "-r", rel)
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run_tool(root: Path, *args: str, name: "str | None" = OTHER) -> subprocess.CompletedProcess:
    env = dict(ENV, CI_ROOT=str(root))
    if name is not None:
        env["GITHUB_REPOSITORY"] = name
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], capture_output=True, text=True, env=env,
                          cwd=str(root))


def counts(r: subprocess.CompletedProcess) -> dict:
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(D.COUNTS_PREFIX)]
    if len(lines) != 1:
        raise AssertionError(f"数の行が 1 つではない: {r.stdout}")
    return json.loads(lines[0][len(D.COUNTS_PREFIX):])


class _Repo(unittest.TestCase):
    """一時の Repository（基準の commit `self.base` を持つ）。"""

    BASE: dict = {"README.md": "# 例\n\n説明。\n"}

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.repo = Path(td.name) / "r"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.base = put(self.repo, dict(self.BASE), "base")

    def pr(self, files: dict, remove: tuple = (), name: "str | None" = OTHER) -> subprocess.CompletedProcess:
        put(self.repo, files, "pr", remove)
        return run_tool(self.repo, "--base-ref", self.base, name=name)


class CountingTest(unittest.TestCase):
    """数え方。"""

    def test_long_cells(self) -> None:
        self.assertEqual(D.long_cells(table("短い", LONG_CELL, LONG_CELL)), 2)
        # 頭と尾の `|` が無い行も同じに数える
        self.assertEqual(D.long_cells(f"| a | b\n|---|---\n| x | {LONG_CELL}\n"), 1)
        # ちょうど 300 字は外れでない
        self.assertEqual(D.long_cells(table("あ" * D.CELL_MAX)), 0)
        # `\|` は欄を分けない（分けると 2 つの短い欄に見える）
        half = "あ" * (D.CELL_MAX // 2)
        self.assertEqual(D.long_cells(table(f"{half}\\|{half}")), 1)
        # 囲みのコードの中の表の形の行と、 表でない長い行は欄に数えない
        self.assertEqual(D.long_cells(f"```\n| x | {LONG_CELL} |\n```\n{LONG_CELL}\n"), 0)
        self.assertEqual(D.long_cells(f"~~~text\n| x | {LONG_CELL} |\n~~~\n"), 0)
        # 区切りの行は欄に数えない（字数は短いが、 形の変わり目で取り違えない）
        self.assertEqual(D.long_cells("| a |\n| :---: |\n"), 0)

    def test_long_lines_count_inside_fences_too(self) -> None:
        self.assertEqual(D.long_lines(f"{LONG_LINE}\n```\n{LONG_LINE}\n```\n短い\n"), 2)
        self.assertEqual(D.long_lines("う" * D.LONG_LINE), 0)

    def test_claude_md_at_any_depth(self) -> None:
        for rel in ("CLAUDE.md", "templates/x/CLAUDE.md"):
            self.assertEqual(D.measure("あ" * 10, rel)["chars"], 10)
        self.assertIsNone(D.measure("あ" * 10, "README.md")["chars"])
        self.assertIsNone(D.measure("あ" * 10, "docs/NOT_CLAUDE.md")["chars"])

    def test_the_core_readme_form(self) -> None:
        ok = D.core_readme_state(core_readme(), "GDM-inspection")
        self.assertEqual((ok["long"], ok["headings_ok"]), (0, True))
        self.assertFalse(D.core_readme_state(core_readme(), "GDM-inspection-engine")["headings_ok"])
        swapped = (D.CORE_README_HEADINGS[1], D.CORE_README_HEADINGS[0], *D.CORE_README_HEADINGS[2:])
        self.assertFalse(D.core_readme_state(core_readme(heads=swapped), "GDM-inspection")["headings_ok"])
        self.assertFalse(D.core_readme_state(core_readme(heads=D.CORE_README_HEADINGS[:-1]),
                                             "GDM-inspection")["headings_ok"])
        self.assertEqual(D.core_readme_state(core_readme(lines=90), "GDM-inspection")["lines"], 90)

    def test_the_core_names(self) -> None:
        self.assertTrue(D.is_core("MirumeAI/GDM-machine-vision-engine"))
        for name in ("MirumeAI/development-docs", "MirumeAI/.github", "MirumeAI/customer-example-part", None):
            self.assertFalse(D.is_core(name))


class CountOnlyTest(_Repo):
    """基準が無いときは数えるだけ。"""

    BASE = {"README.md": "# 例\n" + "行\n" * 70, "CLAUDE.md": "\ufeff" + chars(D.CLAUDE_MD_MAX),
            "docs/a.md": table(LONG_CELL) + LONG_LINE + "\n", "docs/b.MD": table(LONG_CELL), "x.txt": LONG_LINE}

    def test_counts_and_exit_zero(self) -> None:
        r = run_tool(self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        got = counts(r)
        self.assertEqual(set(got), COUNT_KEYS)
        # BOM は字に数えないので、 ちょうど 8,000 字の CLAUDE.md は外れでない。 .md でないファイルは見ない
        self.assertEqual((got["files"], got["claude_md_over"], got["long_cells"], got["long_lines"]), (4, 0, 2, 1))
        self.assertIs(got["readme_over"], True)
        self.assertIsNone(got["core_readme"])
        self.assertEqual((got["pr_checked"], got["pr_stopped"]), (False, None))
        self.assertIn("注意: 根の README.md が 71 行", r.stdout)
        self.assertIn("結果: PASS（照らす Pull Request の変更なし）", r.stdout)

    def test_the_counts_line_has_no_names_or_paths(self) -> None:
        line = next(ln for ln in run_tool(self.repo).stdout.splitlines() if ln.startswith(D.COUNTS_PREFIX))
        for word in ("docs", "README", "CLAUDE", "example", "/"):
            self.assertNotIn(word, line)


class PullRequestTest(_Repo):
    """Pull Request が外れを増やしたファイルだけを止める。"""

    BASE = {"README.md": "# 例\n", "docs/a.md": table(LONG_CELL) + LONG_LINE + "\n", "docs/old.md": table(LONG_CELL),
            "CLAUDE.md": chars(D.CLAUDE_MD_MAX + 100)}

    def test_untouched_and_unchanged_outliers_pass(self) -> None:
        r = self.pr({"docs/a.md": table(LONG_CELL) + LONG_LINE + "\n追記。\n", "docs/new.md": "# 新\n"})
        self.assertEqual(r.returncode, 0, r.stdout)
        got = counts(r)
        self.assertEqual((got["pr_checked"], got["pr_stopped"]), (True, 0))
        self.assertEqual(got["claude_md_over"], 1)
        self.assertIn("今ある外れ: CLAUDE.md が 8100 字", r.stdout)

    def test_more_long_cells_is_stopped(self) -> None:
        r = self.pr({"docs/a.md": table(LONG_CELL, LONG_CELL) + LONG_LINE + "\n"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("NG: docs/a.md", r.stdout)
        self.assertIn("300 字を超える表の欄が 1 から 2 に増えた", r.stdout)
        self.assertEqual(counts(r)["pr_stopped"], 1)

    def test_more_long_lines_is_stopped(self) -> None:
        r = self.pr({"docs/new.md": LONG_LINE + "\n"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("1000 字を超える行が 0 から 1 に増えた", r.stdout)

    def test_fewer_outliers_pass(self) -> None:
        self.assertEqual(self.pr({"docs/a.md": "# 直した\n"}).returncode, 0)

    def test_a_deleted_file_is_not_checked(self) -> None:
        r = self.pr({}, remove=("docs/a.md",))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("足した・変えた Markdown 0", r.stdout)

    def test_a_renamed_file_is_compared_with_its_old_name(self) -> None:
        r = self.pr({"docs/moved.md": table(LONG_CELL)}, remove=("docs/old.md",))
        self.assertEqual(r.returncode, 0, r.stdout)
        # 名前を変えて外れを増やせば止める
        r = self.pr({"docs/again.md": table(LONG_CELL, LONG_CELL)}, remove=("docs/moved.md",))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("NG: docs/again.md", r.stdout)
        self.assertIn("300 字を超える表の欄が 1 から 2 に増えた", r.stdout)

    def test_the_claude_md(self) -> None:
        over = D.CLAUDE_MD_MAX + 100
        # 長くした → 止める。 短くした（まだ超える）→ 止めない
        r = self.pr({"CLAUDE.md": chars(over + 1)})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(f"CLAUDE.md が 8000 字を超え、 {over} 字から {over + 1} 字に長くなった", r.stdout)
        put(self.repo, {"CLAUDE.md": chars(over)}, "back")
        self.assertEqual(self.pr({"CLAUDE.md": chars(over - 1)}).returncode, 0)
        # 新しい CLAUDE.md（どの段でも）が超える → 止める。 超えなければ止めない
        r = self.pr({"sub/CLAUDE.md": chars(D.CLAUDE_MD_MAX + 1)})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("NG: sub/CLAUDE.md", r.stdout)
        put(self.repo, {"sub/CLAUDE.md": "あ"}, "back")
        self.assertEqual(self.pr({"sub/CLAUDE.md": chars(D.CLAUDE_MD_MAX)}).returncode, 0)

    def test_the_readme_lines_are_only_a_note(self) -> None:
        r = self.pr({"README.md": "# 例\n" + "行\n" * 100})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("注意: 根の README.md が 101 行（60 行が目安。 止めません）", r.stdout)
        self.assertIsNone(counts(r)["core_readme"])

    def test_the_base_side_is_not_counted(self) -> None:
        """基準が先に進んで外れを足しても、 Pull Request の差に数えない（共通の祖先から HEAD）。"""
        git(self.repo, "checkout", "-q", "-b", "pr")
        put(self.repo, {"docs/pr.md": "# 短い\n"}, "pr")
        git(self.repo, "checkout", "-q", "main")
        advanced = put(self.repo, {"docs/main.md": LONG_LINE + "\n"}, "main")
        git(self.repo, "checkout", "-q", "pr")
        r = run_tool(self.repo, "--base-ref", advanced)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"基準からの差〔{self.base[:12]} から HEAD〕", r.stdout)


class CoreReadmeTest(_Repo):
    """Core の Repository の根の README の型。"""

    BASE = {"README.md": core_readme(lines=40)}

    def test_the_form_passes(self) -> None:
        r = self.pr({"README.md": core_readme(lines=70)}, name=CORE)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(counts(r)["core_readme"], {"over_lines": False, "long_lines": 0, "headings_ok": True})
        self.assertIn("Core の README: 70 行（80 行まで）・300 字を超える行 0・見出し 合う", r.stdout)

    def test_over_80_lines_is_stopped(self) -> None:
        r = self.pr({"README.md": core_readme(lines=81)}, name=CORE)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("Core の README が 80 行を超え、 81 行になった", r.stdout)
        # 前から超えていれば、 伸ばさない限り止めない
        put(self.repo, {}, "same")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.pr({"README.md": core_readme(lines=81).replace("行。\n", "直した行。\n", 1)},
                                 name=CORE).returncode, 0)
        self.assertEqual(self.pr({"README.md": core_readme(lines=82)}, name=CORE).returncode, 1)

    def test_a_long_line_is_stopped(self) -> None:
        text = core_readme(lines=40).replace("本文。", "う" * (D.CORE_README_LINE_MAX + 1), 1)
        r = self.pr({"README.md": text}, name=CORE)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("Core の README の 300 字を超える行が 1 になった", r.stdout)

    def test_broken_headings_are_stopped(self) -> None:
        r = self.pr({"README.md": core_readme(lines=40, heads=D.CORE_README_HEADINGS[::-1])}, name=CORE)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("Core の README の見出しの名前と順が崩れた", r.stdout)
        self.assertFalse(counts(r)["core_readme"]["headings_ok"])

    def test_other_repositories_are_not_checked_for_the_form(self) -> None:
        r = self.pr({"README.md": core_readme(lines=90, heads=("別",))}, name=OTHER)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("Core の README", r.stdout)
        self.assertIsNone(counts(r)["core_readme"])


class CoreReadmeAlreadyBrokenTest(_Repo):
    BASE = {"README.md": core_readme(lines=40, heads=("別",))}

    def test_headings_broken_in_the_base_are_not_stopped(self) -> None:
        r = self.pr({"README.md": core_readme(lines=41, heads=("別",))}, name=CORE)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("見出し 合わない", r.stdout)


class CannotCheckTest(_Repo):
    """照らせないときは合格と言わない。"""

    def test_bad_arguments(self) -> None:
        for args in (["--base-ref"], ["--base-ref", "main"], ["--base", self.base], ["x"]):
            with self.subTest(args=args):
                r = run_tool(self.repo, *args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("使い方: doc_size_check.py", r.stderr)

    def test_an_unreadable_base(self) -> None:
        r = run_tool(self.repo, "--base-ref", "0" * 40)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("基準の commit を読めません", r.stderr)
        self.assertNotIn("結果: PASS", r.stdout)

    def test_not_a_repository(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            r = run_tool(Path(td))
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("照らせません", r.stderr)

    def test_the_name_from_origin(self) -> None:
        git(self.repo, "remote", "add", "origin", "https://github.com/MirumeAI/GDM-inspection.git")
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": ""}):
            self.assertEqual(D.repository_name(self.repo), CORE)
        r = run_tool(self.repo, name=None)
        self.assertIn("Core の README:", r.stdout)


if __name__ == "__main__":
    unittest.main()
