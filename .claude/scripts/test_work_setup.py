#!/usr/bin/env python3
"""作業の置き場を開発の標準の形で作る道具（`.claude/scripts/work-setup.py`）の試験（#454・#403）。

守ること:
  ・worktree: clone の隣に `<clone の名前>-<Issue 番号>/` の作業ツリーと `<頭>/<Issue 番号>-<説明>` の Branch を、
    origin の main（取り直した物）から作る。 **clone の checkout（Branch・HEAD・作業中のファイル）と手元の main は
    動かさない**。 作業ツリーの中から流しても、 元の clone の隣に作る。 置き場に物がある・同じ Issue の Branch が
    手元か origin にある・頭と説明と番号の形が違う・`.venvs/` の下では、 何も作らずに止まる。 remote が外観検査の
    Core の clone は、 共通ルールの clone の隣（`~/MirumeAI/`）の直下にあるときだけ作り、 ほかの所（案件のフォルダなど）では
    何も作らずに止まる（MirumeAI/development-docs#1064・MirumeAI/.github#468）
  ・experiment-dir: 案件のフォルダの作業ルート（`<名前>_data/`。 1 つだけ）に `experiments/<Issue 番号>/` を作る。
    既にあれば中に触らない。 作業ルートを決められない・リンク・案件のフォルダの直下でない所では止まる
  ・record: Experiment の作業ツリーの `evaluation/<日付>_<題>.md` に 6 つの見出しの骨組みを作る。 ほかの Branch・
    既にある記録・題と日付の形の誤りでは止まり、 既にある物を上書きしない
  ・check: 名前・見出しの並び・中身・データの版・結論の値と、 書かない物（IP・手元の絶対の道・作業ルートの道・
    manifest の行）を照らし、 当たった所は行の番号と種類だけを出す（中身を出さない）
  ・remove-check: 開発の手順の 7 章の、 作業ツリーを外す前の 4 つの確かめ（1 Git の外の物と commit していない変更・
    2 status に出さなくする印・3 detached HEAD・submodule・fsmonitor・根より下の .git・4 git dir の読めない物と
    symlink・作業ツリーだけの ref・途中で止まった操作・HEAD の reflog にだけある commit）の、 どの形に当たっても、
    どの命令が標準エラーに出しても・思わぬ終了コードで終わっても、 外してよいと言わずに止まる（終了コード 1）。
    当たらないときだけ終了コード 0 で外してよいと言う。 読むだけで、 作業ツリー・Branch・index・ref を変えず、
    fsmonitor の hook を流さない。 clone・作業ツリーの根でない所・`.venvs/` の下では何も流さずに止まる

本物の clone と作業ルートには触れない（一時フォルダに origin・案件のフォルダ・clone を作って流す）。
"""
from __future__ import annotations

import os

for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

import shutil                                               # noqa: E402
import subprocess                                           # noqa: E402
import sys                                                  # noqa: E402
import tempfile                                             # noqa: E402
import unittest                                             # noqa: E402
from pathlib import Path                                    # noqa: E402

HERE = Path(__file__).resolve().parent
TOOL = HERE / "work-setup.py"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ENV = dict(os.environ, **GIT_ENV)
SHA = "sha256:" + "ab" * 32
#: 照らしの試験に使う、 書いてはいけない物の見本（文書用に取ってある住所と、 実在しない手元の道。 この
#: Repository は Public なので、 試験の中でも字のまま書かずに組み立てる）
SAMPLE_IP = ".".join(("192", "0", "2", "10"))
SAMPLE_HOME = "/" + "/".join(("home", "someone", "x_data", "experiments", "1"))


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True, text=True, env=ENV)
    return r.stdout.strip()


def good_record(**change: str) -> str:
    parts = {"目的": "方式 A と B のどちらを使うかを決める。",
             "データの版": f"- 評価: DS-01・120 枚・40 MB・{SHA}",
             "条件": "Baseline から前処理だけを変えた。",
             "結果": "| 指標 | 値 | 成功条件 |\n|---|---|---|\n| 見逃し | 0/40 | 0 |",
             "結論": "採用。 成功条件を満たした。",
             "次": "製品のパッケージに入れる。"}
    parts.update(change)
    return "# 題\n\n" + "".join(f"## {k}\n\n{v}\n\n" for k, v in parts.items())


class Base(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.origin = self.dir / "origin.git"
        seed = self.dir / "seed"
        seed.mkdir()
        git(seed, "init", "-q", "-b", "main")
        (seed / "evaluation").mkdir()
        (seed / "evaluation" / "README.md").write_text("評価の記録\n", encoding="utf-8")
        (seed / "src").mkdir()
        (seed / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "first")
        git(self.dir, "clone", "-q", "--bare", str(seed), str(self.origin))
        self.seed = seed
        git(seed, "remote", "add", "origin", str(self.origin))
        self.case = self.dir / "case"
        self.case.mkdir()
        self.clone = self.case / "repo"
        git(self.dir, "clone", "-q", str(self.origin), str(self.clone))

    def run_tool(self, *args: str, cwd: "Path | None" = None, home: "Path | None" = None) -> subprocess.CompletedProcess:
        env = dict(ENV, HOME=str(home)) if home is not None else ENV
        return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                              cwd=str(cwd or self.clone), env=env)

    def snapshot(self) -> "tuple[str, str, str, str]":
        """clone の checkout の様子（Branch・HEAD・手元の main・作業中の変更）。"""
        return (git(self.clone, "branch", "--show-current"), git(self.clone, "rev-parse", "HEAD"),
                git(self.clone, "rev-parse", "refs/heads/main"),
                git(self.clone, "status", "--porcelain=v1", "--untracked-files=all"))


class WorktreeTest(Base):

    def test_it_makes_the_worktree_beside_the_clone_without_moving_the_checkout(self) -> None:
        # origin の main が進み、 clone はまだ取っていない。 clone に作業中の変更がある
        (self.seed / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")
        git(self.seed, "commit", "-q", "-a", "-m", "second")
        git(self.seed, "push", "-q", "origin", "main")
        new_main = git(self.seed, "rev-parse", "HEAD")
        (self.clone / "src" / "app.py").write_text("x = 99\n", encoding="utf-8")
        before = self.snapshot()
        r = self.run_tool("worktree", "42", "feature", "camera-reconnect")
        self.assertEqual(r.returncode, 0, r.stderr)
        wt = self.case / "repo-42"
        self.assertTrue((wt / ".git").is_file())
        self.assertEqual(git(wt, "branch", "--show-current"), "feature/42-camera-reconnect")
        self.assertEqual(git(wt, "rev-parse", "HEAD"), new_main, "origin の main（取り直した物）から作っていない")
        self.assertEqual((wt / "src" / "app.py").read_text(encoding="utf-8"), "x = 2\n")
        self.assertEqual(self.snapshot(), before, "clone の checkout か手元の main を動かした")
        self.assertEqual((self.clone / "src" / "app.py").read_text(encoding="utf-8"), "x = 99\n")
        self.assertIn(str(wt), r.stdout)
        self.assertIn("merge した時・取りやめた時", r.stdout)
        # 追跡の設定を付けない（push の先を決めるのは push の時）
        self.assertEqual(subprocess.run(["git", "-C", str(wt), "config", "branch.feature/42-camera-reconnect.merge"],
                                        capture_output=True, env=ENV).returncode, 1)

    def test_each_issue_kind_gets_its_prefix(self) -> None:
        for n, kind in ((1, "feature"), (2, "fix"), (3, "experiment")):
            with self.subTest(kind=kind):
                r = self.run_tool("worktree", str(n), kind, "x")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(git(self.case / f"repo-{n}", "branch", "--show-current"), f"{kind}/{n}-x")

    def test_from_inside_a_worktree_it_still_goes_beside_the_clone(self) -> None:
        self.assertEqual(self.run_tool("worktree", "5", "fix", "a").returncode, 0)
        r = self.run_tool("worktree", "6", "fix", "b", cwd=self.case / "repo-5" / "src")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.case / "repo-6").is_dir())
        self.assertFalse((self.case / "repo-5-6").exists())

    def test_it_stops_when_something_is_already_there(self) -> None:
        mine = self.case / "repo-7"
        mine.mkdir()
        (mine / "keep.txt").write_text("人の物\n", encoding="utf-8")
        before = self.snapshot()
        r = self.run_tool("worktree", "7", "feature", "a")
        self.assertEqual(r.returncode, 1)
        self.assertIn("既に物があります", r.stderr)
        self.assertEqual([p.name for p in mine.iterdir()], ["keep.txt"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(git(self.clone, "branch", "--list", "feature/7-*"), "")

    def test_one_branch_per_issue_locally_and_on_origin(self) -> None:
        git(self.clone, "branch", "fix/8-old", "main")
        r = self.run_tool("worktree", "8", "feature", "new")
        self.assertEqual(r.returncode, 1)
        self.assertIn("手元に既にあります", r.stderr)
        self.assertFalse((self.case / "repo-8").exists())
        git(self.seed, "push", "-q", "origin", "main:refs/heads/experiment/9-other")
        r = self.run_tool("worktree", "9", "experiment", "mine")
        self.assertEqual(r.returncode, 1)
        self.assertIn("origin に", r.stderr)
        self.assertFalse((self.case / "repo-9").exists())

    def test_another_issue_whose_number_starts_the_same_is_not_this_issue(self) -> None:
        """Issue 9 の Branch を探すとき、 Issue 90 の Branch（手元・origin）に当たらない（番号の後の `-` まで見る）。"""
        git(self.clone, "branch", "fix/90-old", "main")
        git(self.seed, "push", "-q", "origin", "main:refs/heads/feature/90-x")
        r = self.run_tool("worktree", "9", "experiment", "y")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.case / "repo-9", "branch", "--show-current"), "experiment/9-y")

    def test_it_stops_on_wrong_forms(self) -> None:
        for args in (("0", "feature", "a"), ("12a", "feature", "a"), ("12", "feature", "Camera"),
                     ("12", "feature", "カメラ"), ("12", "feature", "a--b"), ("12", "feature", "-a"),
                     ("12", "feature", "a" * 51)):
            with self.subTest(args=args):
                r = self.run_tool("worktree", *args)
                self.assertIn(r.returncode, (1, 2), r.stderr)   # - で始まる物は引数の誤り（2）
                self.assertFalse((self.case / "repo-12").exists())
        r = self.run_tool("worktree", "12", "hotfix", "a")
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.case / "repo-12").exists())

    def test_it_does_not_work_under_venvs(self) -> None:
        under = self.case / ".venvs" / "src"
        under.mkdir(parents=True)
        core = under / "core"
        git(self.dir, "clone", "-q", str(self.origin), str(core))
        r = self.run_tool("worktree", "13", "fix", "a", cwd=core)
        self.assertEqual(r.returncode, 1)
        self.assertIn(".venvs", r.stderr)
        self.assertEqual(sorted(p.name for p in under.iterdir()), ["core"])

    def test_it_does_not_work_in_a_venvs_worktree_of_a_clone_outside(self) -> None:
        """運用の形: 組の venv が読む `.venvs/src/<Core>-<12 桁>/` は、 案件のフォルダの Core の clone の作業ツリー。
        その中から流しても、 clone の隣に作らずに止まる（子の命令のどれも）。"""
        core = self.case / "core"
        git(self.dir, "clone", "-q", str(self.origin), str(core))
        (self.case / "case_data").mkdir()
        venv_wt = self.case / ".venvs" / "src" / "core-0123456789ab"
        venv_wt.parent.mkdir(parents=True)
        git(core, "worktree", "add", "-q", "-b", "experiment/15-a", str(venv_wt), "main")
        before = sorted(p.name for p in self.case.iterdir())
        for args in (("worktree", "15", "fix", "a"), ("experiment-dir", "15"), ("record", "15", "題")):
            with self.subTest(args=args[0]):
                r = self.run_tool(*args, cwd=venv_wt / "src")
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(".venvs", r.stderr)
                self.assertEqual(sorted(p.name for p in self.case.iterdir()), before)
                self.assertFalse((self.case / "case_data" / "experiments").exists())
                self.assertEqual([p.name for p in (venv_wt / "evaluation").iterdir()], ["README.md"])

    def test_outside_git_it_stops(self) -> None:
        r = self.run_tool("worktree", "14", "fix", "a", cwd=self.case)
        self.assertEqual(r.returncode, 1)
        self.assertIn("git の checkout の中ではありません", r.stderr)


class CorePlaceTest(Base):
    """外観検査の Core の作業ツリーは、 共通ルールの clone の隣（家の下の MirumeAI/）の直下の clone からだけ作る。 Core かは
    remote の URL の最後の 2 つの名前で見る（origin は試験の手元の bare のままにし、 見分けの URL は別の remote に置く）。"""

    CORE_URLS = ("https://github.com/MirumeAI/GDM-inspection-engine.git",
                 "https://github.com/MirumeAI/GDM-inspection",
                 "git@github.com:MirumeAI/GDM-inspection.git",
                 "ssh://git@github.com/mirumeai/gdm-inspection-engine.git/",
                 "https://github.com/MIRUMEAI/GDM-INSPECTION-ENGINE.GIT")

    def setUp(self) -> None:
        super().setUp()
        self.home = self.dir / "home"
        self.platform = self.home / "MirumeAI"
        self.platform.mkdir(parents=True)

    def core_clone(self, where: Path, name: str, url: str, push_only: bool = False) -> Path:
        clone = where / name
        git(self.dir, "clone", "-q", str(self.origin), str(clone))
        if push_only:
            git(clone, "remote", "set-url", "--push", "origin", url)
        else:
            git(clone, "remote", "add", "upstream", url)
        return clone

    def test_a_core_clone_in_the_case_folder_makes_nothing(self) -> None:
        for n, url in enumerate(self.CORE_URLS):
            with self.subTest(url=url):
                core = self.core_clone(self.case, f"core{n}", url)
                before = sorted(p.name for p in self.case.iterdir())
                r = self.run_tool("worktree", "20", "fix", "a", cwd=core, home=self.home)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("案件のフォルダでは作りません", r.stderr)
                self.assertEqual(sorted(p.name for p in self.case.iterdir()), before)
                self.assertEqual(git(core, "branch", "--list", "fix/20-*"), "")

    def test_a_push_url_alone_also_names_a_core(self) -> None:
        core = self.core_clone(self.case, "core", self.CORE_URLS[0], push_only=True)
        r = self.run_tool("worktree", "21", "fix", "a", cwd=core, home=self.home)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse((self.case / "core-21").exists())

    def test_from_a_worktree_of_a_core_clone_in_the_case_folder_it_stops(self) -> None:
        core = self.core_clone(self.case, "core", self.CORE_URLS[0])
        side = self.dir / "side"
        git(core, "worktree", "add", "-q", "--detach", str(side), "main")
        r = self.run_tool("worktree", "22", "fix", "a", cwd=side, home=self.home)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse((self.case / "core-22").exists())

    def test_a_core_clone_beside_the_common_clones_makes_the_worktree(self) -> None:
        core = self.core_clone(self.platform, "GDM-inspection-engine", self.CORE_URLS[0])
        r = self.run_tool("worktree", "23", "feature", "a", cwd=core, home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.platform / "GDM-inspection-engine-23").is_dir())

    def test_only_directly_beside_the_common_clones(self) -> None:
        deeper = self.platform / "x"
        deeper.mkdir()
        core = self.core_clone(deeper, "core", self.CORE_URLS[2])
        r = self.run_tool("worktree", "24", "fix", "a", cwd=core, home=self.home)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse((deeper / "core-24").exists())

    def test_the_core_names_include_the_former_ones(self) -> None:
        """Core の見分けは、 今の名前のほかに前の名前も含む（GitHub が今の名前へ転送する remote を持つ古い clone）。"""
        for n, url in enumerate(("https://github.com/MirumeAI/PDM.git", "git@github.com:MirumeAI/Image-Acquisition-PDM.git")):
            with self.subTest(url=url):
                core = self.core_clone(self.case, f"old{n}", url)
                r = self.run_tool("worktree", str(40 + n), "fix", "a", cwd=core, home=self.home)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("案件のフォルダでは作りません", r.stderr)
                self.assertFalse((self.case / f"old{n}-{40 + n}").exists())

    def test_it_stops_before_asking_origin(self) -> None:
        """置き場の照らしは、 origin の Branch を確かめる前と main を取る前に流れる（origin に届かなくても、 置き場の理由で止まる）。"""
        core = self.core_clone(self.case, "core", self.CORE_URLS[0])
        git(core, "remote", "set-url", "origin", str(self.dir / "無い.git"))
        r = self.run_tool("worktree", "45", "fix", "a", cwd=core, home=self.home)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("案件のフォルダでは作りません", r.stderr)
        self.assertNotIn("origin", r.stderr)

    def test_other_repositories_are_not_cores(self) -> None:
        for n, url in enumerate(("https://github.com/MirumeAI/GDM-inspection-engine-docs.git",
                                 "https://github.com/someone/GDM-inspection.git",
                                 "https://github.com/MirumeAI/GDM-machine-vision.git")):
            with self.subTest(url=url):
                repo = self.core_clone(self.case, f"repo{n}", url)
                r = self.run_tool("worktree", str(30 + n), "fix", "a", cwd=repo, home=self.home)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue((self.case / f"repo{n}-{30 + n}").is_dir())


class ExperimentDirTest(Base):

    def test_it_makes_the_issue_folder_under_the_work_root_and_keeps_what_is_there(self) -> None:
        wr = self.case / "case_data"
        wr.mkdir()
        (self.case / "case_data_try").mkdir()
        r = self.run_tool("experiment-dir", "21")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = wr / "experiments" / "21"
        self.assertTrue(out.is_dir())
        self.assertIn("作った", r.stdout)
        self.assertFalse((self.case / "case_data_try" / "experiments").exists())
        (out / "result.csv").write_text("1\n", encoding="utf-8")
        r = self.run_tool("experiment-dir", "21")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("既にある", r.stdout)
        self.assertEqual((out / "result.csv").read_text(encoding="utf-8"), "1\n")

    def test_from_a_worktree_it_uses_the_case_folder_of_the_clone(self) -> None:
        (self.case / "case_data").mkdir()
        self.assertEqual(self.run_tool("worktree", "22", "experiment", "a").returncode, 0)
        r = self.run_tool("experiment-dir", "22", cwd=self.case / "repo-22")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.case / "case_data" / "experiments" / "22").is_dir())

    def test_it_stops_when_the_work_root_is_not_one(self) -> None:
        r = self.run_tool("experiment-dir", "23")
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 つに決められません", r.stderr)
        (self.case / "a_data").mkdir()
        (self.case / "b_data").mkdir()
        r = self.run_tool("experiment-dir", "23")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.case / "a_data" / "experiments").exists())
        r = self.run_tool("experiment-dir", "23", "--work-root", str(self.case / "b_data"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.case / "b_data" / "experiments" / "23").is_dir())

    def test_it_takes_only_a_work_root_by_name_and_outside_git(self) -> None:
        """名指しの作業ルートも、 案件のフォルダの直下の `<名前>_data`・`<名前>_data_try` で、 Git の作業ツリーの外の
        物だけを受ける（B の MAJOR-1・A の 1）。"""
        self.assertEqual(self.run_tool("worktree", "25", "experiment", "a").returncode, 0)
        wt = self.case / "repo-25"
        for name in (".cache", ".secrets", "config", ".venvs", "other", "data"):
            (self.case / name).mkdir()
        git_root = self.case / "g_data"          # 名前は合うが、 Git の作業ツリー
        git_root.mkdir()
        git(git_root, "init", "-q", "-b", "main")
        cases = {"作業ツリー": (str(wt), self.case), "作業ツリー（.）": (".", wt), "clone": (str(self.clone), self.case),
                 ".cache": (str(self.case / ".cache"), self.case), ".secrets": (str(self.case / ".secrets"), self.case),
                 "config": (str(self.case / "config"), self.case), ".venvs": (str(self.case / ".venvs"), self.case),
                 "名前の違うフォルダ": (str(self.case / "other"), self.case),
                 "data": (str(self.case / "data"), self.case), "Git の作業ツリー": (str(git_root), self.case)}
        for label, (given, cwd) in cases.items():
            with self.subTest(label=label):
                r = self.run_tool("experiment-dir", "25", "--work-root", given, cwd=wt if cwd == self.case else cwd)
                self.assertEqual(r.returncode, 1, r.stdout)
                target = (cwd / given) if not Path(given).is_absolute() else Path(given)
                self.assertFalse((target / "experiments").exists(), f"{label} に置き場を作った")
        self.assertIn("`<名前>_data/`", self.run_tool("experiment-dir", "25", "--work-root", str(wt), cwd=wt).stderr)
        self.assertIn("Git の作業ツリー", self.run_tool("experiment-dir", "25", "--work-root", str(git_root), cwd=wt).stderr)
        # 管理者の試しの作業ルートは、 名指しすれば受ける
        tried = self.case / "case_data_try"
        tried.mkdir()
        r = self.run_tool("experiment-dir", "25", "--work-root", str(tried), cwd=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((tried / "experiments" / "25").is_dir())

    def test_the_folders_it_makes_are_only_for_the_owner(self) -> None:
        wr = self.case / "case_data"
        wr.mkdir()
        old = os.umask(0o002)
        try:
            self.assertEqual(self.run_tool("experiment-dir", "26").returncode, 0)
        finally:
            os.umask(old)
        for p in (wr / "experiments", wr / "experiments" / "26"):
            with self.subTest(p=p.name):
                self.assertEqual(p.stat().st_mode & 0o777, 0o700)
        # 既にある置き場の権限は変えない
        (wr / "experiments").chmod(0o750)
        self.assertEqual(self.run_tool("experiment-dir", "27").returncode, 0)
        self.assertEqual((wr / "experiments").stat().st_mode & 0o777, 0o750)
        self.assertEqual((wr / "experiments" / "27").stat().st_mode & 0o777, 0o700)

    def test_it_does_not_follow_links_or_leave_the_case_folder(self) -> None:
        elsewhere = self.dir / "elsewhere_data"
        elsewhere.mkdir()
        os.symlink(elsewhere, self.case / "x_data")
        r = self.run_tool("experiment-dir", "24")
        self.assertEqual(r.returncode, 1)
        r = self.run_tool("experiment-dir", "24", "--work-root", str(self.case / "x_data"))
        self.assertEqual(r.returncode, 1)
        r = self.run_tool("experiment-dir", "24", "--work-root", str(elsewhere))
        self.assertEqual(r.returncode, 1)
        self.assertIn("直下", r.stderr)
        self.assertEqual(list(elsewhere.iterdir()), [])
        wr = self.case / "c_data"
        wr.mkdir()
        os.symlink(elsewhere, wr / "experiments")
        r = self.run_tool("experiment-dir", "24", "--work-root", str(wr))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(list(elsewhere.iterdir()), [])
        (wr / "experiments").unlink()
        (wr / "experiments").write_text("ファイル\n", encoding="utf-8")
        self.assertEqual(self.run_tool("experiment-dir", "24", "--work-root", str(wr)).returncode, 1)
        self.assertEqual((wr / "experiments").read_text(encoding="utf-8"), "ファイル\n")


class RecordTest(Base):

    def worktree(self, n: str = "31") -> Path:
        self.assertEqual(self.run_tool("worktree", n, "experiment", "a").returncode, 0)
        return self.case / f"repo-{n}"

    def test_it_makes_a_skeleton_that_the_check_does_not_pass_until_filled(self) -> None:
        wt = self.worktree()
        r = self.run_tool("record", "31", "前処理の比べ", "--date", "2026-12-11", cwd=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        rec = wt / "evaluation" / "2026-12-11_前処理の比べ.md"
        text = rec.read_text(encoding="utf-8")
        self.assertEqual([ln[3:] for ln in text.splitlines() if ln.startswith("## ")],
                         ["目的", "データの版", "条件", "結果", "結論", "次"])
        self.assertIn("#31", text)
        r = self.run_tool("check", str(rec))
        self.assertEqual(r.returncode, 1)
        self.assertIn("骨組み", r.stdout)
        rec.write_text(good_record(), encoding="utf-8")
        r = self.run_tool("check", str(rec))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("OK", r.stdout)

    def test_the_date_defaults_to_today(self) -> None:
        from datetime import date
        wt = self.worktree()
        self.assertEqual(self.run_tool("record", "31", "題", cwd=wt).returncode, 0)
        self.assertTrue((wt / "evaluation" / f"{date.today().isoformat()}_題.md").is_file())

    def test_it_needs_the_experiment_branch_of_the_issue(self) -> None:
        r = self.run_tool("record", "31", "題", cwd=self.clone)
        self.assertEqual(r.returncode, 1)
        self.assertIn("experiment/31-", r.stderr)
        wt = self.worktree("32")
        r = self.run_tool("record", "31", "題", cwd=wt)
        self.assertEqual(r.returncode, 1)
        self.assertEqual([p.name for p in (wt / "evaluation").iterdir()], ["README.md"])
        # 番号の頭が同じ別の Issue（`experiment/32-a` の作業ツリーで Issue 3）も止まる
        r = self.run_tool("record", "3", "題", cwd=wt)
        self.assertEqual(r.returncode, 1)
        self.assertIn("experiment/3-", r.stderr)
        self.assertEqual([p.name for p in (wt / "evaluation").iterdir()], ["README.md"])

    def test_it_does_not_overwrite(self) -> None:
        wt = self.worktree()
        rec = wt / "evaluation" / "2026-12-11_題.md"
        rec.write_text("前からの記録\n", encoding="utf-8")
        r = self.run_tool("record", "31", "題", "--date", "2026-12-11", cwd=wt)
        self.assertEqual(r.returncode, 1)
        self.assertIn("既にあります", r.stderr)
        self.assertEqual(rec.read_text(encoding="utf-8"), "前からの記録\n")

    def test_it_stops_on_wrong_titles_and_dates(self) -> None:
        wt = self.worktree()
        for title in ("", "a/b", "a b", "..x", "-x", "x" * 61, "a\\b", "a:b"):
            with self.subTest(title=title):
                self.assertIn(self.run_tool("record", "31", title, cwd=wt).returncode, (1, 2))
        self.assertEqual(self.run_tool("record", "31", "題", "--date", "2026-13-01", cwd=wt).returncode, 1)
        self.assertEqual(self.run_tool("record", "31", "題", "--date", "12/11", cwd=wt).returncode, 1)
        for day in ("20261211", "2026-W50-5", "2026-12-11T00:00", "2026-12-1"):   # 3.11 からの fromisoformat が受ける形も
            with self.subTest(day=day):
                self.assertEqual(self.run_tool("record", "31", "題", "--date", day, cwd=wt).returncode, 1)
        self.assertEqual([p.name for p in (wt / "evaluation").iterdir()], ["README.md"])

    def test_it_needs_the_evaluation_folder(self) -> None:
        wt = self.worktree()
        (wt / "evaluation" / "README.md").unlink()
        (wt / "evaluation").rmdir()
        r = self.run_tool("record", "31", "題", cwd=wt)
        self.assertEqual(r.returncode, 1)
        self.assertIn("evaluation/", r.stderr)
        self.assertFalse((wt / "evaluation").exists())


class CheckTest(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)

    def check(self, text: str, name: str = "2026-12-11_題.md") -> subprocess.CompletedProcess:
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return subprocess.run([sys.executable, str(TOOL), "check", str(p)], capture_output=True, text=True, env=ENV)

    def assert_ng(self, text: str, why: str, name: str = "2026-12-11_題.md") -> str:
        r = self.check(text, name)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(why, r.stdout)
        return r.stdout

    def test_a_good_record_passes_in_its_forms(self) -> None:
        for change in ({}, {"結論": "- **不採用**: 届かなかった。"}, {"結論": "続ける。 データを足す。"},
                       {"データの版": "測っていない（評価の道具が manifest を出さない）"},
                       {"条件": "```\n## 見出しに見える行\n```\n\n### 細かい条件\n\n前処理を変えた。"}):
            with self.subTest(change=change):
                r = self.check(good_record(**change))
                self.assertEqual(r.returncode, 0, r.stdout)

    def test_the_name(self) -> None:
        self.assert_ng(good_record(), "名前", name="題.md")
        self.assert_ng(good_record(), "日付", name="2026-02-30_題.md")

    def test_the_headings_their_order_and_contents(self) -> None:
        self.assert_ng(good_record().replace("## 結果", "## 結果と考察"), "6 つをこの順")
        swapped = good_record().replace("## 条件", "## X").replace("## 目的", "## 条件").replace("## X", "## 目的")
        self.assert_ng(swapped, "6 つをこの順")
        self.assert_ng(good_record() + "## 注意\n\nあ\n", "6 つをこの順")
        self.assert_ng(good_record(次=""), "`## 次` の中身が空")
        self.assert_ng(good_record(結論="良かった。"), "採用・不採用・続ける")
        self.assert_ng(good_record(データの版="- 評価: DS-01・120 枚"), "データの版")

    def test_what_records_must_not_hold_is_found_without_showing_it(self) -> None:
        for change, kind in (({"条件": f"機体は {SAMPLE_IP} で流した。"}, "IPv4"),
                             ({"条件": f"出力は {SAMPLE_HOME} に置いた。"}, "手元の絶対の道"),
                             ({"条件": "出力は `~/out` に置いた。"}, "手元の絶対の道"),
                             ({"条件": f"出力は{SAMPLE_HOME}に置いた。"}, "手元の絶対の道"),
                             ({"条件": "出力は C:\\work\\out に置いた。"}, "手元の絶対の道"),
                             ({"条件": "出力は case_data/experiments/1 に置いた。"}, "作業ルートの道"),
                             ({"データの版": f"{SHA}\n\n{'cd' * 32}  images/0001.png"}, "manifest")):
            with self.subTest(kind=kind):
                out = self.assert_ng(good_record(**change), kind)
                secret = list(change.values())[0].split("\n")[-1]
                self.assertNotIn(secret, out, "当たった中身を出している")
                self.assertRegex(out, r"\d+ 行: 記録に書かない物")

    def test_numbers_that_are_not_addresses_pass(self) -> None:
        r = self.check(good_record(条件="版 1.2.3 と 0.25・閾値 0.5・300.1.1.1 は住所でない。 道具は "
                                        "`src/data/tool.py` と https://example.invalid/home/x を見た。"))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_not_a_plain_file(self) -> None:
        target = self.dir / "real.md"
        target.write_text(good_record(), encoding="utf-8")
        os.symlink(target, self.dir / "2026-12-11_link.md")
        r = subprocess.run([sys.executable, str(TOOL), "check", str(self.dir / "2026-12-11_link.md")],
                           capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 1)
        self.assertIn("普通のファイルではない", r.stdout)

    def test_every_file_is_checked(self) -> None:
        good = self.dir / "2026-12-11_a.md"
        good.write_text(good_record(), encoding="utf-8")
        bad = self.dir / "2026-12-11_b.md"
        bad.write_text(good_record(結論="良い"), encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), "check", str(good), str(bad)],
                           capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 1)
        self.assertIn("OK: 2026-12-11_a.md", r.stdout)
        self.assertIn("NG: 2026-12-11_b.md", r.stdout)


class RemoveCheckTest(Base):
    """remove-check: 開発の手順の 7 章の、 作業ツリーを外す前の 4 つの確かめ（#534）。"""

    BRANCH = "feature/7-x"

    def setUp(self) -> None:
        super().setUp()
        self.wt = self.case / "repo-7"
        git(self.clone, "worktree", "add", "-q", "-b", self.BRANCH, str(self.wt), "origin/main")
        self.gd = Path(git(self.wt, "rev-parse", "--absolute-git-dir"))

    def check(self, path: "Path | str | None" = None, cwd: "Path | None" = None) -> subprocess.CompletedProcess:
        return self.run_tool("remove-check", str(self.wt if path is None else path), cwd=cwd)

    def refs(self) -> str:
        return git(self.clone, "for-each-ref", "--format=%(refname) %(objectname)")

    def assert_stops(self, r: subprocess.CompletedProcess, where: str, *texts: str) -> None:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("判定: 外さずに止まる", r.stdout)
        self.assertNotIn("外してよい", r.stdout)
        self.assertRegex(r.stdout, rf"当たった所: [^)]*{where}")
        for t in texts:
            self.assertIn(t, r.stdout)
        # 読むだけ: 作業ツリーも Branch も残る
        self.assertTrue(self.wt.is_dir())
        self.assertIn(str(self.wt), git(self.clone, "worktree", "list", "--porcelain"))
        self.assertTrue(git(self.clone, "rev-parse", "--verify", "-q", f"refs/heads/{self.BRANCH}"))

    # ---- 当たらないとき

    def test_a_clean_worktree_may_be_removed_and_nothing_is_written(self) -> None:
        # 中身は同じで時刻だけが変わったファイル: index を書く git status なら、 ここで index を書き直す
        app = self.wt / "src" / "app.py"
        os.utime(app, (app.stat().st_atime + 100, app.stat().st_mtime + 100))
        index = self.gd / "index"
        before = (index.read_bytes(), index.stat().st_mtime_ns, self.refs(), sorted(p.name for p in self.gd.iterdir()))
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1. Git の外の物と commit していない変更: なし", r.stdout)
        self.assertIn("2. 変更を status に出さなくする印の付いたファイル: なし", r.stdout)
        self.assertIn(f"3. 作業ツリーの形: Branch の上（refs/heads/{self.BRANCH}）", r.stdout)
        self.assertIn("HEAD の reflog にだけある commit 0", r.stdout)
        self.assertIn("標準エラー: なし", r.stdout)
        self.assertIn(f"判定: 当たる物はありません。 `git worktree remove {self.wt}` で外してよい（--force は付けない", r.stdout)
        after = (index.read_bytes(), index.stat().st_mtime_ns, self.refs(), sorted(p.name for p in self.gd.iterdir()))
        self.assertEqual(after, before, "読むだけのはずが、 index・ref・作業ツリーの git dir を変えた")
        self.assertTrue(self.wt.is_dir())

    def test_a_relative_path_is_read_from_where_it_runs(self) -> None:
        r = self.check("repo-7", cwd=self.case)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"git worktree remove {self.wt}", r.stdout)

    def test_an_amended_commit_kept_in_the_branch_reflog_is_not_a_lost_commit(self) -> None:
        """amend や reset の前の commit は Branch の reflog に残るので数えない（7 章の 4 の最後の命令と同じ読み）。"""
        (self.wt / "src" / "app.py").write_text("x = 3\n", encoding="utf-8")
        git(self.wt, "commit", "-q", "-a", "-m", "one")
        git(self.wt, "commit", "-q", "--amend", "-m", "one again")
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # ---- 1. Git の外の物と commit していない変更

    def test_1_changes_and_untracked_files(self) -> None:
        (self.wt / "src" / "app.py").write_text("x = 4\n", encoding="utf-8")
        (self.wt / "new.txt").write_text("新しい物\n", encoding="utf-8")
        r = self.check()
        self.assert_stops(r, "1", "1. Git の外の物と commit していない変更: 2 行", " M src/app.py", "?? new.txt",
                          "`??` 追跡していない物 1・commit していない変更 1")

    def test_1_ignored_files_even_when_untracked_files_are_hidden_by_config(self) -> None:
        """`git worktree remove` は .gitignore で外した物を黙って消す。 untracked を出さなくする設定があっても出す。"""
        exclude = self.clone / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("*.log\n", encoding="utf-8")
        git(self.clone, "config", "status.showUntrackedFiles", "no")
        (self.wt / "run.log").write_text("記録\n", encoding="utf-8")
        (self.wt / "note.txt").write_text("書きかけ\n", encoding="utf-8")
        r = self.check()
        self.assert_stops(r, "1", "!! run.log", "?? note.txt", "`!!` Git で外した物 1")

    # ---- 2. 変更を status に出さなくする印

    def test_2_assume_unchanged_and_skip_worktree(self) -> None:
        for flag, mark in (("--assume-unchanged", "h src/app.py"), ("--skip-worktree", "S src/app.py")):
            with self.subTest(flag=flag):
                git(self.wt, "update-index", flag, "src/app.py")
                (self.wt / "src" / "app.py").write_text("x = 5\n", encoding="utf-8")
                r = self.check()
                self.assert_stops(r, "2", "2. 変更を status に出さなくする印の付いたファイル: 1 個", mark)
                self.assertIn("1. Git の外の物と commit していない変更: なし", r.stdout)
                git(self.wt, "update-index", flag.replace("--", "--no-"), "src/app.py")
                git(self.wt, "checkout", "-q", "--", "src/app.py")

    # ---- 3. 作業ツリーの形

    def test_3_detached_head(self) -> None:
        git(self.wt, "checkout", "-q", "--detach")
        self.assert_stops(self.check(), "3", "detached HEAD")

    def test_3_submodule(self) -> None:
        head = git(self.wt, "rev-parse", "HEAD")
        git(self.wt, "update-index", "--add", "--cacheinfo", f"160000,{head},vendored")
        self.assert_stops(self.check(), "3", "submodule 1 個", f"160000 {head} 0\tvendored")

    def test_3_fsmonitor(self) -> None:
        git(self.wt, "config", "core.fsmonitor", "true")
        r = self.check()
        self.assert_stops(r, "3", "fsmonitor を使う")
        self.assertIn("標準エラー: なし", r.stdout)

    def test_3_an_fsmonitor_hook_is_not_run_and_its_error_stops(self) -> None:
        """hook の道の fsmonitor は、 真偽で読めずに標準エラーに出るので止まる。 道具は hook を流さない（読むだけ）。"""
        mark = self.dir / "hook-ran"
        hook = self.dir / "hook.sh"
        hook.write_text(f"#!/bin/sh\ntouch '{mark}'\n", encoding="utf-8")
        hook.chmod(0o755)
        git(self.wt, "config", "core.fsmonitor", str(hook))
        r = self.check()
        self.assert_stops(r, "標準エラー", "3 の git config core.fsmonitor: 標準エラーに")
        self.assertNotIn("当たった所: 1", r.stdout)
        self.assertFalse(mark.exists(), "fsmonitor の hook を流した")

    def test_3_a_git_below_the_root_and_a_case_variant_at_the_root(self) -> None:
        sub = self.wt / "sub"
        sub.mkdir()
        (sub / ".git").write_text("gitdir: どこにも無い\n", encoding="utf-8")
        self.assert_stops(self.check(), "3", "根より下の `.git`")
        (sub / ".git").unlink()
        sub.rmdir()
        (self.wt / ".GIT").mkdir()
        r = self.check()
        self.assert_stops(r, "3", "根の直下の、 大文字小文字だけが違う `.git`")
        self.assertIn("1. Git の外の物と commit していない変更: なし", r.stdout)

    # ---- 4. 作業ツリーだけが持つ Git の記録

    @unittest.skipIf(os.geteuid() == 0, "root は読めない物も読める")
    def test_4_something_unreadable_in_the_git_dir(self) -> None:
        odd = self.gd / "odd"
        odd.write_text("x\n", encoding="utf-8")
        odd.chmod(0)
        self.addCleanup(odd.chmod, 0o644)
        self.assert_stops(self.check(), "4", "作業ツリーごとの git dir に読めない物か symlink がある")

    def test_4_a_symlink_in_the_git_dir(self) -> None:
        os.symlink(self.dir, self.gd / "link")
        self.assert_stops(self.check(), "4", "作業ツリーごとの git dir に読めない物か symlink がある")

    def test_4_refs_of_the_worktree_only(self) -> None:
        for ref in ("refs/worktree/keep", "refs/bisect/bad"):
            with self.subTest(ref=ref):
                git(self.wt, "update-ref", ref, "HEAD")
                self.assert_stops(self.check(), "4", "作業ツリーだけの ref 1 個", ref)
                git(self.wt, "update-ref", "-d", ref)

    def test_4_operations_stopped_halfway(self) -> None:
        head = git(self.wt, "rev-parse", "HEAD")
        for name in ("MERGE_HEAD", "rebase-merge", "BISECT_LOG"):
            with self.subTest(name=name):
                p = self.gd / name
                if name == "rebase-merge":
                    p.mkdir()
                else:
                    p.write_text(head + "\n", encoding="utf-8")
                self.assert_stops(self.check(), "4", f"途中で止まった操作の印 {name}")
                p.rmdir() if p.is_dir() else p.unlink()

    def test_4_a_commit_only_in_the_reflog_of_the_worktree_head(self) -> None:
        """detached HEAD で作り、 Branch に戻った後の commit は、 外すとどこからも辿れなくなる。"""
        git(self.wt, "checkout", "-q", "--detach")
        (self.wt / "src" / "app.py").write_text("x = 6\n", encoding="utf-8")
        git(self.wt, "commit", "-q", "-a", "-m", "lost")
        git(self.wt, "checkout", "-q", self.BRANCH)
        r = self.check()
        self.assert_stops(r, "4", "作業ツリーの HEAD の reflog にだけある commit 1 個")
        self.assertIn("1. Git の外の物と commit していない変更: なし", r.stdout)

    # ---- 標準エラーと終了コード

    @unittest.skipIf(os.geteuid() == 0, "root は読めない物も読める")
    def test_a_warning_on_standard_error_stops(self) -> None:
        """読めない・入れない dir の中は 1 にも 3 にも出ないので、 標準エラーに出たら止まる。"""
        locked = self.wt / "locked"
        locked.mkdir()
        (locked / "f").write_text("x\n", encoding="utf-8")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o755)
        r = self.check()
        self.assert_stops(r, "標準エラー", "標準エラーに", "外すかは人が決める")

    def test_an_unexpected_exit_code_without_a_message_stops(self) -> None:
        real = shutil.which("git")
        assert real is not None
        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "git"
        fake.write_text("#!/bin/sh\n"
                        "for a in \"$@\"; do [ \"$a\" = ls-files ] && l=1; [ \"$a\" = -v ] && v=1; done\n"
                        "[ -n \"$l\" ] && [ -n \"$v\" ] && exit 5\n"
                        f"exec '{real}' \"$@\"\n", encoding="utf-8")
        fake.chmod(0o755)
        env = dict(ENV, PATH=f"{bin_dir}{os.pathsep}{ENV.get('PATH', '')}")
        r = subprocess.run([sys.executable, str(TOOL), "remove-check", str(self.wt)], capture_output=True, text=True,
                           cwd=str(self.clone), env=env)
        self.assert_stops(r, "標準エラー", "2 の git ls-files -v: 終了コード 5")

    # ---- 流さずに止まる所

    def test_it_stops_without_checking_outside_a_worktree_root(self) -> None:
        for path, text in ((self.clone, "clone（主の作業ツリー）"), (self.wt / "src", "作業ツリーの根を渡します"),
                           (self.case, "git の作業ツリーではありません"), (self.case / "nothing", "フォルダではありません")):
            with self.subTest(path=path.name):
                r = self.check(path)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(text, r.stderr)
                self.assertNotIn("外してよい", r.stdout)

    def test_it_does_not_check_what_the_venvs_read(self) -> None:
        in_venvs = self.case / ".venvs" / "src" / "repo-0123456789ab"
        in_venvs.parent.mkdir(parents=True)
        git(self.clone, "worktree", "add", "-q", "-b", "fix/8-a", str(in_venvs), "origin/main")
        core = self.case / ".venvs" / "src" / "core"
        git(self.dir, "clone", "-q", str(self.origin), str(core))
        outside = self.case / "core-9"
        git(core, "worktree", "add", "-q", "-b", "fix/9-a", str(outside), "origin/main")
        for path in (in_venvs, outside):
            with self.subTest(path=path.name):
                r = self.check(path)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(".venvs", r.stderr)
                self.assertNotIn("外してよい", r.stdout)

    def test_help_and_argument_errors(self) -> None:
        r = self.run_tool("remove-check", "-h")
        self.assertEqual(r.returncode, 0)
        self.assertIn("「片付ける」", r.stdout)
        self.assertEqual(self.run_tool("remove-check").returncode, 2)
        self.assertEqual(self.run_tool("remove-check", "-x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
