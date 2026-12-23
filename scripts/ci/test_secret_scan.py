#!/usr/bin/env python3
"""秘密情報の走査が、 **拡張子で取りこぼさない**ことを確かめる。

実測で分かったこと: `basic_checks.py` は 6 Repository に複製されていて、
**改善版は 1 件にしか入っていなかった**。 残り 5 件は

    .env に書いた AWS キー            -> 検出しない
    拡張子の無いファイルの GitHub token -> 検出しない

という状態だった。 拡張子で絞ると、 拡張子の無いファイルが丸ごと
素通りする（`configs/active_profile` のような実在のファイルが該当）。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
CHECKER = HERE / "basic_checks.py"

#: 見本の値は **実行時に組み立てる**。 本物ではないが、 そのまま書くと
#: `basic_checks.py` が**このファイル自身**を検出して CI が落ちる
#: （実際に落ちた）。 ファイルごと `.ci-ignore` で除外すると、 後から
#: 本物が混ざっても気づけなくなるので、 除外はしない。
_AWS = "AKIA" + "IOSFODNN7EXAMPLE"
_GH = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"

#: 見つけたファイルの道が出ることまで確かめたいので、 手元専用の `--show-paths`
#: を付けて流す。 既定では、 どの Repository でも道を伏せる（#50、
#: `test_basic_checks_log_safety.py`）。 CI の中では `--show-paths` を断るので、
#: 子には CI の印を渡さない（手元として流す）。
SHOW_PATHS = ["--show-paths"]


def local_env(root: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "CI")}
    env["CI_ROOT"] = str(root)
    return env


#: ここでガードの回帰テストを流すのは、 `CI_ROOT` の読み方と最後の行の扱いを確かめるため。 件の全部の合否は、 正本の
#: 検査の最上段の段（「guard-main.sh の回帰テスト」）が確かめるので、 ここでは一部の件（件の組の 1 つと、 呼び手の設定を
#: 照らす件）だけを流す（#486。 前は全部を 4 回流し直し、 この段だけで数分かかった）
GUARD_PART = "1/40"


def guard_env(root: Path) -> dict:
    """ガードの回帰テストを、 呼び手の Repository `root` に一部だけ流す環境。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GUARD_TEST_", "_GUARD_TEST_"))}
    env.update(CI_ROOT=str(root), GUARD_TEST_PART=GUARD_PART)
    return env


def guard_root(td: str, hook: "str | None" = None) -> Path:
    """呼び手の Repository（ガードの hook と .claude/settings.json だけ。 hook は既定で正本の物）。"""
    root = Path(td)
    hook_dir = root / ".claude" / "hooks"
    hook_dir.mkdir(parents=True)
    if hook is None:
        hook = (HERE.parents[1] / ".claude" / "hooks" / "guard-main.sh").read_text(encoding="utf-8")
    (hook_dir / "guard-main.sh").write_text(hook, encoding="utf-8")
    # 入口は隣の主の script を流す（入口と主の組。 #597）
    shutil.copy(HERE.parents[1] / ".claude" / "hooks" / "guard_main.py", hook_dir / "guard_main.py")
    # 回帰テストは、 呼び出し側の .claude/settings.json のフックも確かめる
    shutil.copy(HERE.parents[1] / ".claude" / "settings.json", root / ".claude")
    return root


#: 検出されるべき見本。
SAMPLES = {
    ".env": f"AWS_ACCESS_KEY_ID={_AWS}\n",
    "configs/active_profile": f"token: {_GH}\n",
    "deploy/site.conf": f"aws = {_AWS}\n",
}


class SecretScanCoversEveryTextFileTest(unittest.TestCase):

    def _run(self, files: dict) -> str:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
            for rel, body in files.items():
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
            subprocess.run(["git", "add", "-A", "-f"], cwd=root, check=True)
            r = subprocess.run([sys.executable, "-B", str(CHECKER), *SHOW_PATHS],
                               capture_output=True, text=True, env=local_env(root))
            return r.stdout + r.stderr

    def test_each_kind_is_found(self) -> None:
        for rel, body in SAMPLES.items():
            with self.subTest(file=rel):
                out = self._run({rel: body, "README.md": "ok\n"})
                self.assertIn("NG", out, f"{rel} を見逃しています")
                self.assertIn(rel, out)

    def test_a_file_without_a_suffix_is_scanned(self) -> None:
        """**拡張子で絞らないこと。** 実在のファイルが素通りしていた。"""
        out = self._run({"configs/active_profile": f"token: {_GH}\n"})
        self.assertIn("configs/active_profile", out)

    def test_a_clean_repository_passes(self) -> None:
        out = self._run({"README.md": "ok\n", ".env": "DEBUG=1\n"})
        self.assertIn("OK", out)
        self.assertNotIn("NG", out)

    def test_a_binary_file_is_not_scanned(self) -> None:
        """拡張子が無くても中身がバイナリなら見ない（誤検出と時間の無駄）。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
            (root / "blob").write_bytes(b"\x00\x01\x02" + _AWS.encode())
            (root / "README.md").write_text("ok\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A", "-f"], cwd=root, check=True)
            env = dict(os.environ, CI_ROOT=str(root))
            r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                               capture_output=True, text=True, env=env)
            self.assertNotIn("NG", r.stdout + r.stderr)


class OnlyChangedFilesWithBaseTest(unittest.TestCase):
    """--base を付けると、 基準からの差で変わったファイルだけを見る（LEGACY の Pull Request。 development-docs #220）。"""

    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        g = lambda *a: subprocess.run(["git", "-c", "user.email=t@e", "-c", "user.name=t", *a],
                                      cwd=self.root, check=True, capture_output=True)
        self.git = g
        g("init", "-q", "-b", "base_line")
        (self.root / "old.env").write_text(f"AWS_ACCESS_KEY_ID={_AWS}\n", encoding="utf-8")   # 前からある古い中身
        (self.root / "VERSION").write_text("not-a-version\n", encoding="utf-8")
        (self.root / "gone.txt").write_text("消すファイル\n", encoding="utf-8")
        g("add", "-A")
        g("commit", "-q", "-m", "base")
        g("switch", "-q", "-c", "fix/1-x")

    def tearDown(self) -> None:
        self._td.cleanup()

    def run_checker(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(CHECKER), *extra], capture_output=True, text=True,
                              env=local_env(self.root))

    def commit(self, files: dict, remove: "tuple[str, ...]" = ()) -> None:
        for rel, body in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(body, encoding="utf-8")
        for rel in remove:
            (self.root / rel).unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def test_old_content_is_not_seen_but_the_whole_tree_fails(self) -> None:
        self.commit({"fix.py": "x = 1\n"}, remove=("gone.txt",))
        r = self.run_checker("--base", "base_line")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("変わったファイル 1 件", r.stdout)
        self.assertNotEqual(self.run_checker().returncode, 0, "基準を付けないときは、 木の全部を見る")

    def test_a_secret_in_a_changed_file_is_found(self) -> None:
        self.commit({"conf/new_profile": f"token: {_GH}\n"})
        r = self.run_checker("--base=base_line")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("らしき文字列", r.stdout)

    def test_a_changed_version_is_checked(self) -> None:
        self.commit({"VERSION": "still-not-a-version\n"})
        r = self.run_checker("--base", "base_line")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("VERSION", r.stdout)

    def test_a_bad_base_stops_without_naming_it(self) -> None:
        r = self.run_checker("--base", "no_such_line_name")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertNotIn("no_such_line_name", r.stdout + r.stderr, "基準の名前を出した")
        self.assertEqual(self.run_checker("--base").returncode, 2, "基準の無い --base を通した")

    def test_an_option_like_base_is_refused(self) -> None:
        out = self.root / "written.txt"
        r = self.run_checker(f"--base=--output={out}")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertFalse(out.exists(), "基準の値を git の旗として読ませた")

    def test_a_sub_folder_root_still_sees_the_change(self) -> None:
        self.commit({"sub/conf/profile": f"token: {_GH}\n", "sub/ok.txt": "ok\n"})
        env = local_env(self.root / "sub")
        r = subprocess.run([sys.executable, "-B", str(CHECKER), "--base", "base_line"], capture_output=True, text=True, env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("らしき文字列", r.stdout)
        self.assertIn("分かれ目 ", r.stdout)

    def test_no_change_is_not_a_pass(self) -> None:
        r = self.run_checker("--base", "HEAD")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("足した・変えたファイルがありません", r.stdout)


class TheValidatorsFollowCiRootTest(unittest.TestCase):
    """**3 つとも `CI_ROOT` を見ること。**

    再利用 workflow では validator が `.github` 側に置かれ、 検査したいのは
    呼び出し側 Repository になる。 1 つでも自分の場所を見ると、 平台自身を
    検査して「合格」と言ってしまう。
    """

    def test_every_validator_reads_ci_root(self) -> None:
        for name in ("basic_checks.py", "import_check.py",
                     "test_guard_main.sh"):
            with self.subTest(validator=name):
                src = (HERE / name).read_text(encoding="utf-8")
                self.assertIn("CI_ROOT", src, f"{name} が CI_ROOT を見ていない")

    def test_the_hook_test_checks_the_caller(self) -> None:
        """`CI_ROOT` を渡したとき、 そちらの hook を検証すること（一部の件だけを流す。 #486）。"""
        with tempfile.TemporaryDirectory() as td:
            root = guard_root(td)
            r = subprocess.run(["bash", str(HERE / "test_guard_main.sh")],
                               capture_output=True, text=True, env=guard_env(root))
            self.assertIn(f"検証する hook: {root}/.claude/hooks/guard-main.sh", r.stdout,
                          "呼び出し側の hook を検証していない")
            self.assertIn(f"（一部だけ: 件の組 {GUARD_PART} と呼び手の設定の件。", r.stdout)
            self.assertEqual(r.returncode, 0, r.stdout[-400:])

    def test_the_caller_hook_decides(self) -> None:
        """**名前を出すだけでなく、 呼び出し側の hook で判定すること。** 何でも通す hook を置くと落ちる（#486）。"""
        with tempfile.TemporaryDirectory() as td:
            root = guard_root(td, "#!/bin/sh\ncat >/dev/null\nexit 0\n")
            r = subprocess.run(["bash", str(HERE / "test_guard_main.sh")],
                               capture_output=True, text=True, env=guard_env(root))
            self.assertEqual(r.returncode, 1, r.stdout[-400:])
            self.assertIn("  NG  期待=DENY  実際=ALLOW", r.stdout)


class NewFilesAreCheckedBeforeAddTest(unittest.TestCase):
    """**`git add` する前の新しいファイルも検査すること。**

    `git ls-files` だけを見ていたので、 手元で「OK」と出たものが
    commit した後の CI で初めて落ちた。 **今日 3 回起きた**
    （org_audit の追加 / validator の集約 / 見本の秘密情報）。

    `.gitignore` に入っているものは今までどおり対象外にする。 生成物や
    秘密の置き場を検査に入れると、 毎回 NG になって誰も見なくなる。
    """

    def _run(self, checker: str, files: dict, ignore: str = "") -> str:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
            if ignore:
                (root / ".gitignore").write_text(ignore, encoding="utf-8")
            (root / "README.md").write_text("ok\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            # **ここから先は add しない。** それが本題。
            for rel, body in files.items():
                p_ = root / rel
                p_.parent.mkdir(parents=True, exist_ok=True)
                p_.write_text(body, encoding="utf-8")
            extra = SHOW_PATHS if checker == "basic_checks.py" else []
            r = subprocess.run([sys.executable, "-B", str(HERE / checker), *extra],
                               capture_output=True, text=True, env=local_env(root))
            return r.stdout + r.stderr

    def test_a_new_file_is_checked_by_basic_checks(self) -> None:
        out = self._run("basic_checks.py", {"zz_new.py": "def broken(:\n"})
        self.assertIn("zz_new.py", out,
                      "add 前の新しいファイルを検査していない")
        self.assertIn("NG", out)

    def test_a_new_file_is_checked_by_import_check(self) -> None:
        out = self._run("import_check.py",
                        {"zz_new.py": "import totally_absent_pkg\n"})
        self.assertIn("zz_new.py", out,
                      "add 前の新しいファイルを検査していない")

    def test_an_ignored_file_is_left_alone(self) -> None:
        """**追跡しないと決めたものは対象外のまま。**"""
        out = self._run("basic_checks.py",
                        {"build/zz_new.py": "def broken(:\n"},
                        ignore="build/\n")
        self.assertNotIn("build/zz_new.py", out)
        self.assertIn("OK", out)

    def test_a_clean_new_file_passes(self) -> None:
        out = self._run("basic_checks.py", {"zz_new.py": "x = 1\n"})
        self.assertIn("OK", out)
        self.assertNotIn("NG", out)


class TheDocumentedCountIsNotComparedTest(unittest.TestCase):
    """**ガードの回帰テストは、 文書の件数と照らさない**（#406）。

    前は、 5 Repository の `CLAUDE.md` が「63 ケース」と書いていたのに実行すると 65 ケース通った
    ことから、 `CI_ROOT` の `CLAUDE.md` の件数と実測を照らしていた。 照らすと、 ケースを 1 つ足すたびに、
    再利用 workflow を呼ぶ全部の Repository の検査が、 件数の行を直す写しの同期が merge するまで落ちた。
    件数は文書に書かない（書いた件数は、 Organization の監査が知らせる）。
    """

    def _run(self, claude_md: "str | None") -> tuple:
        """一部の件だけを流す（#486。 照らすのは件数の行の扱いで、 流した件の数が文書の件数と違えば足りる）。"""
        with tempfile.TemporaryDirectory() as td:
            root = guard_root(td)
            if claude_md is not None:
                (root / "CLAUDE.md").write_text(claude_md, encoding="utf-8")
            r = subprocess.run(["bash", str(HERE / "test_guard_main.sh")],
                               capture_output=True, text=True, env=guard_env(root))
            out = r.stdout + r.stderr
            self.assertNotIn("合格 63 / ", out, "流した件の数が文書の件数と同じでは照らせない")
            return r.returncode, out

    def test_a_stale_count_does_not_fail(self) -> None:
        code, out = self._run("`test_guard_main.sh` が 63 ケースで検証している。")
        self.assertEqual(code, 0, out[-300:])
        self.assertNotIn("不一致", out)

    def test_no_count_is_not_an_error(self) -> None:
        """件数を書いていない Repository では何もしないこと。"""
        code, out = self._run("件数は書かない。")
        self.assertEqual(code, 0, out[-300:])
        self.assertNotIn("不一致", out)

    def test_no_claude_md_is_not_an_error(self) -> None:
        code, out = self._run(None)
        self.assertEqual(code, 0, out[-300:])


if __name__ == "__main__":
    unittest.main()
