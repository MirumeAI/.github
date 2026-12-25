#!/usr/bin/env python3
"""固定の印を上げる前の確かめの道具（`pin_precheck.py`。 #671）の試験。

一時の dir に、 偽の `.github`（origin〔bare〕と clone。 印の commit ごとに、 引数と見た木を記録するだけの偽の決め打ちの
検査の道具を置く）と、 偽の Core（origin〔bare〕と clone）を git で作って照らす。 本物の Core の clone・本物の決め打ちの
検査・門の記録の道具は読まない。

照らすこと: 新しい印で落ちる Core を、 落ちた当たりの見出しの数と表の直しの知らせとともに出し、 終了コード 1 にする・
比べる印（今の印・`--from`）でも落ちるかを書き分ける・workflow で決め打ちの検査を有効にしていない Core は流さない・Core の
clone の作業ツリーと HEAD でなく `origin/main` の木を読み、 fetch せず、 clone の ref・HEAD・作業ツリーを変えない（git は
読むだけの副命令だけ）・道具は印の commit の物を使い、 取り出した木を `CI_ROOT` で渡す・リンクを取り出さない・照らせない
Core（clone が無い・`origin/main` が無い）で終了コード 2・印にできない commit を知らせる・既定の Core は `.github` の clone の隣。
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す物に書く
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pin_precheck as pc  # noqa: E402

#: 偽の決め打ちの検査の道具（印の commit ごとに版の字を変える）。 引数・`CI_ROOT`・見た木のファイル（リンクも）を記録し、
#: 新しい版だけ、 `src/x.py` に `BAD` があれば止まった文を出して 1 で終わる
FAKE_TOOL = r'''
import json, os, sys
from pathlib import Path
VERSION = "{version}"
root = Path(os.environ["CI_ROOT"])
seen = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() or p.is_symlink())
with open(os.environ["FAKE_HC_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"version": VERSION, "root": str(root), "argv": sys.argv[1:], "seen": seen}}) + "\n")
if not (root / "scripts/ci/hardcode_baseline.json").is_file():
    print("NG: 照らせません: 基準の表がありません", file=sys.stderr)
    sys.exit(2)
x = root / "src" / "x.py"
if VERSION in {fail} and x.is_file() and "BAD" in x.read_text(encoding="utf-8"):
    print("決め打ちの検査: ファイル 1")
    print("NG: 基準の表と合いません（3 件）")
    print("  表の当たりが消えた（表から消す）: src/x.py\tA\tclosed_table\t数 0（表 1）")
    print("  表の当たりが消えた（表から消す）: src/x.py\tB\tclosed_table\t数 0（表 1）")
    print("  表に無い当たり（足すなら理由を書く）: src/x.py\tC\tglobal_state\t数 1")
    print("決まり（MirumeAI/development-docs の 03_customer_development/core_extensibility.md の 4 章）:")
    print("  ・消えた・減った当たりは表から消す・数を下げる（--shrink で直せる）")
    sys.exit(1)
print("OK: 基準の表のとおり")
'''

WORKFLOW_ON = "jobs:\n  checks:\n    uses: MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main\n" \
              "    with:\n      run-hardcode-check: true\n"
WORKFLOW_OFF = WORKFLOW_ON.replace("run-hardcode-check: true", "run-hardcode-check: false")
#: 読むだけの git の副命令（道具が流してよい物）
READ_ONLY = {"rev-parse", "merge-base", "remote", "show", "archive"}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)])
        gcfg = self.tmp / "gitconfig"
        gcfg.write_text("", encoding="utf-8")
        self.log = self.tmp / "hc.log"
        env = {"GIT_CONFIG_GLOBAL": str(gcfg), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.invalid", "FAKE_HC_LOG": str(self.log)}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.make_canonical()

    # ---- 手伝い
    def git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
        if r.returncode != 0:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r.stdout.strip()

    @staticmethod
    def write(root: Path, rel: str, text: str) -> None:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")

    def commit(self, wt: Path, files: dict, msg: str = "c") -> str:
        for rel, text in files.items():
            self.write(wt, rel, text)
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", msg)
        return self.git(wt, "rev-parse", "HEAD")

    def repo(self, name: str) -> "tuple[Path, Path]":
        """origin（bare）と clone。 (origin, clone)。"""
        origin = self.tmp / f"{name}.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(origin))
        clone = self.tmp / name
        self.git(self.tmp, "clone", "-q", str(origin), str(clone))
        return origin, clone

    def push(self, wt: Path) -> None:
        self.git(wt, "push", "-q", "origin", "HEAD:refs/heads/main")
        self.git(wt, "fetch", "-q", "origin")

    def tool(self, version: str, fail: tuple = ("new",)) -> str:
        return FAKE_TOOL.format(version=version, fail=repr(set(fail)))

    def make_canonical(self) -> None:
        """偽の `.github`: 印の commit `old`（通る道具）・`new`（BAD で落ちる道具）と、 今の印を `old` にした main。"""
        _, self.canon = self.repo("canon")
        self.old = self.commit(self.canon, {"scripts/ci/hardcode_check.py": self.tool("old"), "README.md": "r\n"})
        self.new = self.commit(self.canon, {"scripts/ci/hardcode_check.py": self.tool("new")})
        self.main = self.commit(self.canon, {"scripts/ci/CANONICAL_PIN": self.old + "\n"})
        self.push(self.canon)

    def make_core(self, name: str, bad: bool, workflow: str = WORKFLOW_ON, extra: "dict | None" = None) -> Path:
        _, clone = self.repo(name)
        files = {".github/workflows/basic-checks.yml": workflow, "scripts/ci/hardcode_baseline.json": "{}\n",
                 "src/x.py": "BAD = 1\n" if bad else "GOOD = 1\n"}
        files.update(extra or {})
        self.commit(clone, files)
        self.push(clone)
        return clone

    def run_pc(self, *argv: str) -> "tuple[int, str]":
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = pc.main(["--canonical", str(self.canon), *argv])
        return rc, out.getvalue() + err.getvalue()

    def calls(self) -> list:
        if not self.log.exists():
            return []
        return [json.loads(ln) for ln in self.log.read_text(encoding="utf-8").splitlines()]

    @staticmethod
    def row(out: str, slug: str) -> str:
        return next(ln for ln in out.splitlines() if ln.startswith(f"| {slug} |"))


class PrecheckTest(Base):
    def test_a_core_that_fails_with_the_new_pin_is_named_with_the_fix(self) -> None:
        bad = self.make_core("core-a", bad=True)
        good = self.make_core("core-b", bad=False)
        off = self.make_core("core-c", bad=True, workflow=WORKFLOW_OFF)
        rc, out = self.run_pc("--core", str(bad), "--core", str(good), "--core", str(off))
        self.assertEqual(rc, 1, out)
        self.assertIn(f"今の印 `{self.old[:12]}`", out)
        self.assertIn(f"新しい印 `{self.main[:12]}`", out)
        self.assertIn("| 決め打ちの検査 | 通る | 落ちる（表の当たりが消えた 2 件・表に無い当たり 1 件） |", self.row(out, "core-a"))
        self.assertIn("| 決め打ちの検査 | 通る | 通る |", self.row(out, "core-b"))
        self.assertIn("| 決め打ちの検査 | 流さない | 流さない |", self.row(out, "core-c"))
        self.assertIn("core-a の決め打ちの検査が、 新しい印で落ちます（今の印では通る: 印を上げると落ちる）", out)
        self.assertIn("--shrink", out)
        self.assertIn("    NG: 基準の表と合いません（3 件）", out)
        self.assertIn("結果: 落ちる Core がある", out)
        self.assertNotIn("・消えた・減った当たりは", out)          # 決まりの文は出さない
        # 道具は印の commit の物（比べる印と新しい印の 2 つ）で、 workflow で無効の Core には流さない
        got = [(c["version"], Path(c["root"]).name) for c in self.calls()]
        self.assertEqual(sorted(got), sorted([("old", "core-0"), ("new", "core-0"), ("old", "core-1"), ("new", "core-1")]))
        for c in self.calls():
            self.assertEqual(c["argv"], [])                          # 再利用 workflow の段と同じく引数なし
            self.assertNotEqual(Path(c["root"]).resolve(), bad.resolve())

    def test_it_reads_origin_main_without_fetching_and_changes_nothing(self) -> None:
        core = self.make_core("core-a", bad=True)
        # 手元の作業ツリーと HEAD は直してある（push していない commit と、 commit していない変更）
        self.commit(core, {"src/x.py": "FIXED = 1\n"}, "local fix")
        self.write(core, "src/y.py", "dirty\n")
        # origin の main も別の clone から直したが、 この clone は fetch していない
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.tmp / "core-a.git"), str(other))
        self.commit(other, {"src/x.py": "FIXED = 2\n"}, "remote fix")
        self.git(other, "push", "-q", "origin", "HEAD:refs/heads/main")

        def snapshot() -> tuple:
            # index は git status が stat の印を書き直しうるので比べない（git の副命令が読むだけの物かを下で照らす）
            return (self.git(core, "for-each-ref"), self.git(core, "rev-parse", "HEAD"),
                    self.git(core, "status", "--porcelain"), (core / ".git" / "FETCH_HEAD").read_bytes(),
                    self.git(core, "config", "--list", "--local"), (core / "src" / "x.py").read_text(encoding="utf-8"))

        before = snapshot()
        seen = []
        real = subprocess.run

        def spy(args, *a, **k):
            if args and args[0] == "git":
                seen.append(args[3] if args[1] == "-C" else args[1])
            return real(args, *a, **k)

        with mock.patch.object(pc.subprocess, "run", spy):
            rc, out = self.run_pc("--core", str(core), "--no-current")
        self.assertEqual(rc, 1, out)
        self.assertIn("| 決め打ちの検査 | 落ちる（", self.row(out, "core-a"))
        self.assertEqual(snapshot(), before)
        self.assertLessEqual(set(seen), READ_ONLY, seen)
        self.assertIn("archive", seen)

    def test_links_in_the_core_tree_are_not_taken_out(self) -> None:
        outside = self.tmp / "outside.txt"
        outside.write_text("BAD\n", encoding="utf-8")
        _, core = self.repo("core-a")
        self.commit(core, {".github/workflows/basic-checks.yml": WORKFLOW_ON, "scripts/ci/hardcode_baseline.json": "{}\n"})
        (core / "src").mkdir()
        os.symlink(str(outside), core / "src" / "x.py")
        os.symlink("../scripts", core / "src" / "up")
        self.git(core, "add", "-A")
        self.git(core, "commit", "-q", "-m", "links")
        self.push(core)
        rc, out = self.run_pc("--core", str(core))
        self.assertEqual(rc, 0, out)                  # リンクの先の BAD を読まない
        for c in self.calls():
            self.assertNotIn("src/x.py", c["seen"])
            self.assertNotIn("src/up", c["seen"])
            self.assertIn("scripts/ci/hardcode_baseline.json", c["seen"])
        dest = self.tmp / "dest"
        n = pc.extract(core, self.git(core, "rev-parse", "origin/main"), dest)
        self.assertEqual(n, 2)
        self.assertFalse(os.path.lexists(dest / "src" / "x.py"))
        self.assertFalse(os.path.lexists(dest / "src" / "up"))

    def test_all_pass_is_zero_and_an_old_failure_is_told_apart(self) -> None:
        good = self.make_core("core-b", bad=False)
        rc, out = self.run_pc("--core", str(good))
        self.assertEqual(rc, 0, out)
        self.assertIn("結果: 通る", out)
        bad = self.make_core("core-a", bad=True)
        rc, out = self.run_pc("--core", str(bad), "--from", self.new[:12], "--to", self.main)
        self.assertEqual(rc, 1, out)
        self.assertIn(f"比べる印 `{self.new[:12]}`", out)
        self.assertIn("（比べる印でも落ちる: 印を上げる前から落ちる）", out)

    def test_only_the_new_pin_with_no_current(self) -> None:
        bad = self.make_core("core-a", bad=True)
        rc, out = self.run_pc("--core", str(bad), "--no-current")
        self.assertEqual(rc, 1, out)
        self.assertNotIn("今の印", out)
        self.assertEqual([c["version"] for c in self.calls()], ["new"])
        rc, out = self.run_pc("--core", str(bad), "--no-current", "--from", self.old)
        self.assertEqual(rc, 2, out)

    def test_cores_that_cannot_be_checked_are_two(self) -> None:
        good = self.make_core("core-b", bad=False)
        bare = self.tmp / "core-x"
        self.git(self.tmp, "init", "-q", "-b", "main", str(bare))
        self.commit(bare, {"a.txt": "a\n"})                          # origin/main が無い
        missing = self.tmp / "core-none"
        nobase = self.make_core("core-n", bad=False, extra={})
        self.git(nobase, "rm", "-q", "scripts/ci/hardcode_baseline.json")
        self.git(nobase, "commit", "-q", "-m", "no table")
        self.push(nobase)                                             # 有効なのに表が無い（道具が 2 で終わる）
        rc, out = self.run_pc("--core", str(good), "--core", str(bare), "--core", str(missing), "--core", str(nobase))
        self.assertEqual(rc, 2, out)
        self.assertIn("core-x を照らせません: origin/main がありません", out)
        self.assertIn("core-none を照らせません: clone がありません", out)
        self.assertIn("core-n の決め打ちの検査を、 新しい印で照らせません", out)
        self.assertIn("| 決め打ちの検査 | 通る | 通る |", self.row(out, "core-b"))
        rc, out = self.run_pc("--core", str(good), "--to", "0" * 40)
        self.assertEqual(rc, 2, out)
        self.assertIn("新しい印の commit", out)

    def test_a_commit_that_is_not_on_main_is_noted(self) -> None:
        good = self.make_core("core-b", bad=False)
        self.git(self.canon, "checkout", "-q", "-b", "side", self.old)
        side = self.commit(self.canon, {"scripts/ci/hardcode_check.py": self.tool("new")}, "side")
        rc, out = self.run_pc("--core", str(good), "--to", side)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"注意: 新しい印 `{side[:12]}` は origin/main の祖先ではありません", out)

    def test_the_tool_of_a_pin_without_the_check_cannot_check(self) -> None:
        good = self.make_core("core-b", bad=False)
        first = self.git(self.canon, "rev-list", "--max-parents=0", "HEAD")
        self.git(self.canon, "checkout", "-q", "-b", "bare-tool", first)
        self.git(self.canon, "rm", "-q", "scripts/ci/hardcode_check.py")
        none = self.commit(self.canon, {"scripts/ci/other.py": "x = 1\n"}, "no tool")
        rc, out = self.run_pc("--core", str(good), "--to", none, "--no-current")
        self.assertEqual(rc, 2, out)
        self.assertIn("印の commit に道具がありません", out)

    def test_the_default_cores_are_next_to_the_clone(self) -> None:
        self.assertEqual(pc.default_cores(self.canon), [self.tmp.resolve() / n for n in pc.CORES])
        wt = self.tmp / "canon-wt"
        self.git(self.canon, "worktree", "add", "-q", "-b", "feature/1-x", str(wt), "origin/main")
        self.assertEqual(pc.default_cores(wt), [self.tmp.resolve() / n for n in pc.CORES])


class SmallTest(unittest.TestCase):
    def test_findings_are_counted_by_their_heading(self) -> None:
        out = ("決め打ちの検査: x\n  当たりが減った（表の数を下げる）: a\tb\tc\t数 1（表 2）\nNG: 基準の表と合いません（2 件）\n"
               "  表の当たりが消えた（表から消す）: a\tb\tc\t数 0（表 1）\n"
               "  表の数・長さを超えた（足すなら理由を書く）: a\tb\tfunction_length\t長さ 120（表 110）\n"
               "決まり（x）:\n  ・y: z\n")
        self.assertEqual(pc.findings(out), {"表の当たりが消えた": 1, "表の数・長さを超えた": 1})
        self.assertEqual(pc.stop_lines(out)[0], "NG: 基準の表と合いません（2 件）")
        self.assertEqual(len(pc.stop_lines(out)), 3)

    def test_the_workflow_flag_is_read_like_the_ci_step(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertFalse(pc.enabled(root, "run-hardcode-check"))
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "a.yml").write_text(WORKFLOW_OFF, encoding="utf-8")
            self.assertFalse(pc.enabled(root, "run-hardcode-check"))
            (root / ".github" / "workflows" / "b.yaml").write_text("      run-hardcode-check: true  # 表を置いた\n",
                                                                   encoding="utf-8")
            self.assertTrue(pc.enabled(root, "run-hardcode-check"))


if __name__ == "__main__":
    unittest.main()
