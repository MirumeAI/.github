#!/usr/bin/env python3
"""個人の設定に共通の command と Issue Form の道具を置く道具（`.claude/scripts/install-org-commands.py`）の試験（#405）。

守ること:
  ・この clone で git が追跡している `.claude/commands/*.md` を個人の設定の `commands/` に、 `issue-form.sh` と
    `work-setup.py` を `scripts/` に、 この clone の正本へのリンクで置く（名前は変えない）。 追跡していない物と下のフォルダの物は置かない
  ・`--copy` は、 最後の行に印のある写しで置く（道具の実行の権限も写す）。 `--copy` を付けずに流し直すとリンクに戻す
  ・**読み込み元の clone が main で、 commit していない変更が無いときだけ置く**。 外すのはいつでもできる
  ・何度流しても同じ。 前の clone を指す先の無いリンクは置き換え、 clone から消えた command のリンクは外す。
    clone から消えた物の写しは消さずに知らせる
  ・同じ名前で、 この道具が置いた物でない物（自分のファイル・別の所を指すリンク）があれば、 何も置かない
  ・--uninstall は、 この道具が置いた物だけを外す。 --dry-run は何も変えない。 個人の設定のほかの物に触れない
  ・正本の command は、 道具を置いた道（`~/.claude/scripts/issue-form.sh`・`~/.claude/scripts/work-setup.py`）で呼ぶ
  ・--check は何も書き換えず、 古い写し・先が正本でないリンク・置かれていない物・この道具の置いた物でない物を、 名前と
    理由で出して終了コード 1。 無ければ 0。 正本に無い物の写しとリンクは知らせるだけ。 clone が main でなければ止まる（#417）

本物の個人の設定には触れない（一時の HOME と --claude-dir で流す）。 道具は自分の clone が main であることを
確かめるので、 一時フォルダに main の Repository を作り、 そこへ写して流す。
"""
from __future__ import annotations

import os

for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

import importlib.util                                       # noqa: E402
import re                                                   # noqa: E402
import shutil                                               # noqa: E402
import stat                                                 # noqa: E402
import subprocess                                           # noqa: E402
import sys                                                  # noqa: E402
import tempfile                                             # noqa: E402
import unittest                                             # noqa: E402
from pathlib import Path                                    # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOL = HERE / "install-org-commands.py"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

_spec = importlib.util.spec_from_file_location("install_org_commands", TOOL)
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True, env=dict(os.environ, **GIT_ENV))


class InstallOrgCommandsTest(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.home = self.dir / "home"
        self.claude = self.home / ".claude"
        self.gh = self.fake_github(self.dir / "gh")
        self.tool = self.gh / ".claude" / "scripts" / TOOL.name
        self.cmd = self.gh / ".claude" / "commands"
        self.form = self.gh / ".claude" / "scripts" / "issue-form.sh"

    def fake_github(self, p: Path) -> Path:
        """MirumeAI/.github の clone に見える、 main の Repository（道具を写す）。"""
        (p / "scripts" / "ci").mkdir(parents=True)
        (p / "scripts" / "ci" / "basic_checks.py").write_text("", encoding="utf-8")
        (p / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
        (p / ".github" / "ISSUE_TEMPLATE" / "config.yml").write_text("blank_issues_enabled: false\n", encoding="utf-8")
        cmd = p / ".claude" / "commands"
        (cmd / "sub").mkdir(parents=True)
        for name in ("issue.md", "pr.md"):
            (cmd / name).write_text(f"---\ndescription: {name}\n---\n\n{name} の手順\n", encoding="utf-8")
        (cmd / "sub" / "nested.md").write_text("下のフォルダの物\n", encoding="utf-8")
        (cmd / "README.txt").write_text("command でない物\n", encoding="utf-8")
        scripts = p / ".claude" / "scripts"
        scripts.mkdir()
        (scripts / "issue-form.sh").write_text("#!/usr/bin/env bash\necho form\n", encoding="utf-8")
        (scripts / "issue-form.sh").chmod(0o755)
        (scripts / "work-setup.py").write_text("#!/usr/bin/env python3\nprint('setup')\n", encoding="utf-8")
        (scripts / "work-setup.py").chmod(0o755)
        (scripts / "other.sh").write_text("echo other\n", encoding="utf-8")
        shutil.copy(TOOL, scripts / TOOL.name)
        git(p, "init", "-q", "-b", "main")
        git(p, "add", "-A")
        git(p, "commit", "-q", "-m", "first")
        (cmd / "untracked.md").write_text("追跡していない物\n", encoding="utf-8")
        return p

    def run_tool(self, *args: str, claude_dir: bool = True, env: "dict | None" = None,
                 tool: "Path | None" = None) -> subprocess.CompletedProcess:
        e = dict(os.environ, HOME=str(self.home), **GIT_ENV, **(env or {}))
        argv = [sys.executable, str(tool or self.tool)] + (["--claude-dir", str(self.claude)] if claude_dir else [])
        return subprocess.run([*argv, *args], capture_output=True, text=True, env=e)

    def placed(self) -> "dict[str, Path]":
        out = {}
        for sub in ("commands", "scripts"):
            d = self.claude / sub
            if d.is_dir():
                out.update({f"{sub}/{p.name}": p for p in d.iterdir()})
        return out

    def assert_links(self) -> None:
        got = self.placed()
        self.assertEqual(sorted(got), ["commands/issue.md", "commands/pr.md", "scripts/issue-form.sh", "scripts/work-setup.py"])
        for rel, p in got.items():
            with self.subTest(rel=rel):
                self.assertTrue(p.is_symlink(), f"{rel} がリンクでない")
                src = self.cmd / p.name if rel.startswith("commands/") else self.form.parent / p.name
                self.assertEqual(os.readlink(p), str(src.resolve()))

    def commit(self, msg: str = "change", *add: str) -> None:
        """追跡している物の変更と、 名指しした物だけを commit する（追跡していない物を足さない）。"""
        if add:
            git(self.gh, "add", "--", *add)
        git(self.gh, "commit", "-a", "-q", "-m", msg)

    # ---- 置く
    def test_it_links_the_tracked_commands_and_the_form_tool(self) -> None:
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_links()                       # 下のフォルダ・追跡していない物・.md でない物・ほかの道具は置かない
        self.assertIn("/issue", r.stdout)
        self.assertEqual((self.claude / "commands" / "issue.md").read_text(encoding="utf-8"),
                         (self.cmd / "issue.md").read_text(encoding="utf-8"))

    def test_it_is_idempotent(self) -> None:
        self.assertEqual(self.run_tool().returncode, 0)
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("変えるものはありません", r.stdout)
        self.assert_links()

    def test_the_default_place_is_the_home_claude_dir(self) -> None:
        r = self.run_tool(claude_dir=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_links()

    def test_it_leaves_the_rest_of_the_personal_settings(self) -> None:
        keep = {"CLAUDE.md": "# 個人の設定\n", "settings.json": "{}\n", "agents/mine.md": "自分の定義\n",
                "commands/mine.md": "自分の command\n", "scripts/statusline.sh": "echo s\n"}
        for rel, text in keep.items():
            (self.claude / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.claude / rel).write_text(text, encoding="utf-8")
        for args in ((), ("--copy",), ("--uninstall",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_tool(*args).returncode, 0)
                for rel, text in keep.items():
                    self.assertEqual((self.claude / rel).read_text(encoding="utf-8"), text)
                    self.assertFalse((self.claude / rel).is_symlink())

    # ---- 読み込み元の clone
    def test_it_needs_the_clone_on_main_and_clean(self) -> None:
        git(self.gh, "switch", "-q", "-c", "feature/1-x")
        r = self.run_tool()
        self.assertEqual(r.returncode, 1)
        self.assertIn("main ではありません", r.stderr)
        self.assertEqual(self.placed(), {})
        git(self.gh, "switch", "-q", "main")
        (self.cmd / "issue.md").write_text("review を通っていない手順\n", encoding="utf-8")
        r = self.run_tool()
        self.assertEqual(r.returncode, 1)
        self.assertIn("commit していない変更", r.stderr)
        self.assertEqual(self.placed(), {})

    def test_an_inherited_git_dir_does_not_change_the_clone_it_checks(self) -> None:
        other = self.dir / "other"
        other.mkdir()
        git(other, "init", "-q", "-b", "feature/2-y")
        r = self.run_tool(env={"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_links()

    def test_it_needs_to_be_in_a_github_clone(self) -> None:
        git(self.gh, "rm", "-r", "-q", ".github")
        self.commit("remove")
        r = self.run_tool()
        self.assertEqual(r.returncode, 1)
        self.assertIn("MirumeAI/.github の clone の中にありません", r.stderr)
        self.assertEqual(self.placed(), {})

    def test_it_stops_when_the_form_tool_is_not_tracked(self) -> None:
        git(self.gh, "rm", "-q", "--cached", ".claude/scripts/issue-form.sh")
        self.commit("untrack")
        r = self.run_tool()
        self.assertEqual(r.returncode, 1)
        self.assertIn("置く道具がありません", r.stderr)
        self.assertEqual(self.placed(), {})

    # ---- 自分の物
    def test_it_does_not_overwrite_what_it_did_not_place(self) -> None:
        mine = self.claude / "commands" / "pr.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("自分の /pr\n", encoding="utf-8")
        elsewhere = self.dir / "elsewhere.sh"
        elsewhere.write_text("echo mine\n", encoding="utf-8")
        for dst, make in ((mine, None), (self.claude / "scripts" / "issue-form.sh", elsewhere)):
            with self.subTest(dst=dst.name):
                if make:
                    mine.unlink()
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(make, dst)
                for args in ((), ("--copy",)):
                    r = self.run_tool(*args)
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertIn("この道具の置いた物ではない", r.stderr)
                # 計画を全部作ってから置くので、 ほかの物も置かない
                self.assertEqual(sorted(self.placed()), [f"{dst.parent.name}/{dst.name}"])
                self.assertEqual(self.run_tool("--uninstall").returncode, 0)
                self.assertTrue(dst.exists() or dst.is_symlink(), "自分の物を外した")

    def test_links_it_did_not_place_are_kept(self) -> None:
        """名前の違うリンク（正本を指していても）と、 置いた形でない先の無いリンクは、 置いた物と見なさない
        （#409 の Reviewer A の MINOR-2・B の B-5）。"""
        cmds = self.claude / "commands"
        cmds.mkdir(parents=True)
        alias = cmds / "alias.md"
        os.symlink(self.cmd.resolve() / "pr.md", alias)          # 自分で別名を付けた、 正本へのリンク
        untracked = cmds / "untracked.md"
        os.symlink(self.cmd.resolve() / "untracked.md", untracked)  # 同じ名前だが、 正本が追跡していない物へのリンク
        for args in ((), ("--uninstall",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_tool(*args).returncode, 0)
                self.assertTrue(alias.is_symlink(), "名前の違うリンクを外した")
                self.assertTrue(untracked.is_symlink(), "正本が追跡していない物へのリンクを外した")
        alias.unlink()
        untracked.unlink()
        # 置いた物でない、 先の無いリンク（同じ名前）。 置いた形は `.claude/<置き場>/<同じ名前>` を絶対の道で指す物だけ
        bad = {"commands/issue.md": (self.dir / "x" / ".claude" / "other" / "issue.md",       # 置き場が違う
                                     self.dir / "x" / ".claude" / "commands" / "renamed.md",  # 名前が違う
                                     Path(".claude") / "commands" / "issue.md"),               # 相対の道
               "scripts/issue-form.sh": (self.dir / "x" / ".claude" / "commands" / "issue-form.sh",)}
        for rel, targets in bad.items():
            for target in targets:
                with self.subTest(rel=rel, target=str(target)):
                    dst = self.claude / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(target, dst)
                    r = self.run_tool()
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertIn("この道具の置いた物ではない", r.stderr)
                    self.assertEqual(self.run_tool("--uninstall").returncode, 0)
                    self.assertTrue(dst.is_symlink(), "置いた物でないリンクを外した")
                    self.assertEqual(os.readlink(dst), str(target))
                    dst.unlink()
        # 置いた形の先の無いリンク（`.claude/scripts/` の下の同じ名前）は置き換える
        dst = self.claude / "scripts" / "issue-form.sh"
        os.symlink(self.dir / "moved-away" / ".claude" / "scripts" / "issue-form.sh", dst)
        self.assertEqual(self.run_tool().returncode, 0)
        self.assert_links()

    def test_it_does_not_remove_other_temporary_files(self) -> None:
        """一時のファイルは重ならない名前で作り、 既にある物は消さない。 置いた後に一時のファイルを残さない
        （#409 の Reviewer B の B-5）。"""
        cmds = self.claude / "commands"
        cmds.mkdir(parents=True)
        mine = {cmds / "issue.md.tmp": "自分の物 1\n", cmds / ".issue.md.tmp": "自分の物 2\n"}
        for path, text in mine.items():
            path.write_text(text, encoding="utf-8")
        for args in ((), ("--copy",), ()):
            with self.subTest(args=args):
                self.assertEqual(self.run_tool(*args).returncode, 0)
                for path, text in mine.items():
                    self.assertEqual(path.read_text(encoding="utf-8"), text)
                left = sorted(p.name for d in (cmds, self.claude / "scripts") for p in d.iterdir()
                              if p.name.endswith(".tmp") and p not in mine)
                self.assertEqual(left, [])
        for path in mine:
            path.unlink()
        self.assert_links()

    # ---- 写し
    def test_copy_places_marked_copies_and_switches_both_ways(self) -> None:
        self.assertEqual(self.run_tool().returncode, 0)
        r = self.run_tool("--copy")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.placed()
        self.assertEqual(sorted(got), ["commands/issue.md", "commands/pr.md", "scripts/issue-form.sh", "scripts/work-setup.py"])
        for rel, p in got.items():
            with self.subTest(rel=rel):
                self.assertFalse(p.is_symlink())
                src = self.cmd / p.name if rel.startswith("commands/") else self.form.parent / p.name
                data = p.read_bytes()
                self.assertTrue(data.startswith(src.read_bytes()), "正本の中身のまま写していない")
                last = data.rstrip(b"\n").split(b"\n")[-1].decode("utf-8")
                self.assertIn(T.MARK_KEY, last)
                self.assertTrue(last.startswith("<!--" if rel.endswith(".md") else "# "), "印の行の書き方")
        for name in ("issue-form.sh", "work-setup.py"):
            self.assertTrue(got[f"scripts/{name}"].stat().st_mode & stat.S_IXUSR, f"{name} の実行の権限を写していない")
        self.assertIn("変えるものはありません", self.run_tool("--copy").stdout)
        # 正本が新しくなったら、 写しを流し直して合わせる
        (self.cmd / "pr.md").write_text("新しい /pr\n", encoding="utf-8")
        self.commit()
        self.assertEqual(self.run_tool("--copy").returncode, 0)
        self.assertTrue((self.claude / "commands" / "pr.md").read_bytes().startswith(b"\xe6\x96\xb0"))
        # --copy を付けずに流すと、 リンクに戻す
        self.assertEqual(self.run_tool().returncode, 0)
        self.assert_links()

    def test_copy_and_uninstall_cannot_be_given_together(self) -> None:
        r = self.run_tool("--copy", "--uninstall")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.placed(), {})

    # ---- clone を動かした・command が消えた
    def test_a_dangling_link_from_a_moved_clone_is_replaced(self) -> None:
        (self.claude / "commands").mkdir(parents=True)
        os.symlink(self.dir / "moved-away" / ".claude" / "commands" / "issue.md", self.claude / "commands" / "issue.md")
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_links()

    def test_a_removed_command_loses_its_link_but_a_copy_is_only_reported(self) -> None:
        self.assertEqual(self.run_tool().returncode, 0)
        git(self.gh, "rm", "-q", ".claude/commands/pr.md")
        self.commit("remove pr")
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.placed()), ["commands/issue.md", "scripts/issue-form.sh", "scripts/work-setup.py"])
        # 写しで置いた後に消えた物は、 消さずに知らせる
        (self.cmd / "pr.md").write_text("pr\n", encoding="utf-8")
        self.commit("add pr", ".claude/commands/pr.md")
        self.assertEqual(self.run_tool("--copy").returncode, 0)
        git(self.gh, "rm", "-q", ".claude/commands/pr.md")
        self.commit("remove pr")
        r = self.run_tool("--copy")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.claude / "commands" / "pr.md").is_file())
        self.assertIn("clone に無い物の写しが残っています", r.stdout)

    # ---- 外す・見せるだけ
    def test_uninstall_keeps_a_copy_whose_command_left_the_clone(self) -> None:
        """--uninstall は、 clone に無い名前の写しを外さず、 知らせるだけ（#409 の Reviewer A の MINOR-3）。"""
        self.assertEqual(self.run_tool("--copy").returncode, 0)
        git(self.gh, "rm", "-q", ".claude/commands/pr.md")
        self.commit("remove pr")
        r = self.run_tool("--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.placed()), ["commands/pr.md"])
        self.assertIn("clone に無い物の写しが残っています", r.stdout)
        self.assertIn(T.MARK_KEY, (self.claude / "commands" / "pr.md").read_text(encoding="utf-8"))

    def test_uninstall_removes_only_what_it_placed_even_off_main(self) -> None:
        self.assertEqual(self.run_tool().returncode, 0)
        git(self.gh, "switch", "-q", "-c", "feature/3-z")
        r = self.run_tool("--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.placed(), {})
        git(self.gh, "switch", "-q", "main")
        self.assertEqual(self.run_tool("--copy").returncode, 0)
        r = self.run_tool("--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.placed(), {})

    def test_dry_run_changes_nothing(self) -> None:
        r = self.run_tool("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("リンクで置きます", r.stdout)
        self.assertFalse(self.claude.exists())
        self.assertEqual(self.run_tool().returncode, 0)
        r = self.run_tool("--uninstall", "--dry-run")
        self.assertIn("外します", r.stdout)
        self.assert_links()

    # ---- 照らすだけ（#417）
    def snapshot(self) -> dict:
        """個人の設定の中の全部（リンクの先・中身・mode・更新の時刻）。"""
        out = {}
        if self.claude.exists():
            for p in sorted(self.claude.rglob("*")):
                st = p.lstat()
                body = os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None
                out[p.relative_to(self.claude).as_posix()] = (body, st.st_mode, st.st_mtime_ns)
        return out

    def check(self, *args: str) -> subprocess.CompletedProcess:
        """--check を流し、 個人の設定を何も書き換えていないことを確かめる。"""
        before = self.snapshot()
        r = self.run_tool("--check", *args)
        self.assertEqual(self.snapshot(), before, "--check が個人の設定を書き換えた")
        return r

    def test_check_finds_stale_copies_and_missing_ones_and_changes_nothing(self) -> None:
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertFalse(self.claude.exists(), "--check が個人の設定の置き場を作った")
        for name, sub in (("command issue.md", "commands"), ("command pr.md", "commands"),
                          ("道具 issue-form.sh", "scripts"), ("道具 work-setup.py", "scripts")):
            self.assertIn(f"  {name}: 置かれていない: {self.claude / sub / name.split()[1]}\n", r.stdout)
        # リンクで置いた後と、 写しで置いた後は、 同じ
        for args in ((), ("--copy",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_tool(*args).returncode, 0)
                r = self.check()
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertIn("正本の今の中身と同じです（4 件。", r.stdout)
        # 正本が新しくなったのに、 写しを流し直していない
        (self.cmd / "pr.md").write_text("新しい /pr\n", encoding="utf-8")
        self.commit()
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("違う物があります（1 件／4 件。", r.stdout)
        self.assertIn(f"  command pr.md: 写しが正本の今の中身と違う（古い）: {self.claude / 'commands' / 'pr.md'}\n",
                      r.stdout)
        self.assertNotIn("issue.md", r.stdout)
        self.assertIn("--copy", r.stdout)
        self.assertEqual(self.run_tool("--copy").returncode, 0)
        self.assertEqual(self.check().returncode, 0)

    def test_check_finds_links_elsewhere_and_what_it_did_not_place(self) -> None:
        self.assertEqual(self.run_tool().returncode, 0)
        tool = self.claude / "scripts" / "work-setup.py"
        moved = self.dir / "moved-away" / ".claude" / "scripts" / "work-setup.py"
        tool.unlink()
        os.symlink(moved, tool)                       # clone を動かす前のリンク（先が無い）
        mine = self.claude / "commands" / "issue.md"
        mine.unlink()
        mine.write_text("自分の /issue\n", encoding="utf-8")
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("違う物があります（2 件／4 件。", r.stdout)
        self.assertIn(f"  道具 work-setup.py: リンクの先が正本でない（先: {moved}）: {tool}\n", r.stdout)
        self.assertIn(f"  command issue.md: この道具の置いた物でない物が、 同じ名前にある: {mine}\n", r.stdout)
        self.assertNotIn("pr.md", r.stdout)
        self.assertNotIn("issue-form.sh", r.stdout)

    def test_check_only_reports_leftovers_and_needs_the_clone_on_main(self) -> None:
        # 正本から消えた command のリンクと写しは、 置くときと同じく知らせるだけ（終了コードに数えない）
        self.assertEqual(self.run_tool().returncode, 0)
        git(self.gh, "rm", "-q", ".claude/commands/pr.md")
        self.commit("remove pr")
        old = self.claude / "commands" / "old.md"
        old.write_bytes(b"old\n" + T.mark_line(old.name))
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("正本の今の中身と同じです（3 件。", r.stdout)
        self.assertIn(f"正本に無い物のリンクが残っています（流し直すと外します）: {self.claude / 'commands' / 'pr.md'}",
                      r.stdout)
        self.assertIn(f"clone に無い物の写しが残っています（要らなければ消してください）: {old}", r.stdout)
        # 読み込み元の clone が main でなければ、 置くときと同じく止まる
        git(self.gh, "switch", "-q", "-c", "feature/4-w")
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("main ではありません", r.stderr)
        # 置く・外す形とは一緒に渡せない
        for other in ("--copy", "--uninstall"):
            with self.subTest(other=other):
                self.assertEqual(self.check(other).returncode, 2)


class TheCanonicalCommandsTest(unittest.TestCase):
    """この Repository の正本が、 道具の置く形に合っていること。"""

    def test_it_places_every_command_and_the_form_tool_of_this_repository(self) -> None:
        names = {p.name for p in (ROOT / ".claude" / "commands").iterdir() if p.is_file()}
        self.assertTrue({"issue.md", "pr.md", "branch.md", "experiment.md", "customer-request.md", "docs-sync.md"} <= names)
        self.assertTrue(all(n.endswith(".md") for n in names))
        for name in ("issue-form.sh", "work-setup.py"):
            self.assertTrue((ROOT / ".claude" / "scripts" / name).is_file())
        self.assertEqual([k[3] for k in T.KINDS], [None, ("issue-form.sh", "work-setup.py")])
        self.assertEqual([k[2] for k in T.KINDS], ["commands", "scripts"])

    def test_the_commands_call_the_form_tool_where_it_is_placed(self) -> None:
        """command は、 道具が置く道（`~/.claude/scripts/issue-form.sh`）で呼ぶ。 Repository の中の写し
        （`.claude/scripts/issue-form.sh`）は、 写しを消した Repository には無い。"""
        issue = (ROOT / ".claude" / "commands" / "issue.md").read_text(encoding="utf-8")
        self.assertIn("Bash(bash ~/.claude/scripts/issue-form.sh:*)", issue)
        self.assertIn("bash ~/.claude/scripts/issue-form.sh skeleton", issue)
        self.assertIn("bash ~/.claude/scripts/issue-form.sh check", issue)
        for p in sorted((ROOT / ".claude" / "commands").glob("*.md")):
            with self.subTest(command=p.name):
                text = p.read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"(?<![~/\w])\.claude/scripts/(?:issue-form\.sh|work-setup\.py)", text), [],
                                 "Repository の中の道で呼んでいる")

    def test_the_branch_and_experiment_commands_call_the_setup_tool_where_it_is_placed(self) -> None:
        """`/branch`・`/experiment` は、 道具が置く道（`~/.claude/scripts/work-setup.py`）で作業の置き場を作り、
        clone の checkout を切り替える命令（`git switch`・`git checkout`）を持たない（#454）。"""
        for name, subs in (("branch.md", ("worktree",)), ("experiment.md", ("worktree", "experiment-dir", "record", "check"))):
            with self.subTest(command=name):
                text = (ROOT / ".claude" / "commands" / name).read_text(encoding="utf-8")
                self.assertIn("Bash(python3 ~/.claude/scripts/work-setup.py:*)", text)
                for sub in subs:
                    self.assertIn(f"python3 ~/.claude/scripts/work-setup.py {sub}", text)
                self.assertNotRegex(text, r"Bash\(git (?:switch|checkout|pull)", "checkout を動かす命令を許している")
                code = "\n".join(re.findall(r"^```[a-z]*\n(.*?)^```", text, flags=re.S | re.M))
                self.assertIn("work-setup.py", code)
                self.assertNotRegex(code, r"\bgit (?:switch|checkout|pull)\b", "checkout を動かす命令を流させている")


if __name__ == "__main__":
    unittest.main()
