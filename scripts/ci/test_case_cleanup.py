#!/usr/bin/env python3
"""`case_cleanup.py`（案件のフォルダの作業ツリー・Branch・cache を数えて一覧にし、 人が名指しした物だけを消す道具）の
テスト。

守ること:
  ・一覧（既定）では何も変えない（git の index も書かない）。 名前は一覧のファイル（600）にだけ書き、 標準出力には
    数と一覧の置き場だけを出す（Repository・Branch・作業ツリー・案件のフォルダの道を出さない）
  ・消すのは `--remove` で名指しした物だけ。 消せるのは、 merge 済みか閉じた Pull Request の、 push 済みの（Branch の
    先が Pull Request の head かその祖先）作業ツリーと手元の作業 Branch で、 作業ツリーは commit していない変更と
    Git の外の物（追跡していない物・無視された物）が無い物だけ。 Branch は、 どの作業ツリーでも使っていない物だけ
  ・Pull Request が無い・開いている・読めない（gh が無い・認証・答えの形）物、 push していない commit のある物、
    変更か Git の外の物の残る作業ツリー、 GitHub の Branch、 作業 Branch の形でない Branch、 一覧に無い名前は消さず、
    理由を一覧に書き、 標準出力には理由の種類ごとの数だけを出す
  ・見ない置き場（作業ルート〔`*_data`・`*_data_try`〕・`config/`・`.secrets/`・`.state/`・`.venvs/`・`weights/`・
    `wheelhouse/`・`.tools/`・`.claude/`）の中は、 道具が開かない（lstat・listdir・git -C もしない）。 そこにある作業
    ツリーと、 案件のフォルダの外の作業ツリーは、 数えるだけで名前を書かない。 clone は消さない
  ・作業ツリーは `git worktree remove` の直前に見直し（一覧を作った後の gh への問いの間に、 無視された物・lock・
    commit ができうる）、 何かあれば消さない。 `git worktree remove` に `--force` を付けない。 git の書き込みは、
    名指しした物の `worktree remove` と `branch -D` だけ
  ・一覧を書く先は、 消す前に確かめる（書けなければ何も消さない）。 `--out` は見ない置き場の下を断り、 既にある
    ファイルはこの道具の一覧のときだけ置き換える
  ・`.cache/` は case_cache.py を見るだけで流し、 その数を出す（case_cache.py は一覧のファイルを決まった物と読む）
  ・gh は読むだけ（`pr list … --state all` と `api --method GET …/branches` のほかを呼ばない）

GitHub は gh の代わりの小さな道具でまねる（実際の GitHub に問わない）。 git は一時の dir の Repository。 名前はどれも架空。
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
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
_cspec = importlib.util.spec_from_file_location("case_cache", HERE / "case_cache.py")
C = importlib.util.module_from_spec(_cspec)
sys.modules["case_cache"] = C                   # dataclass が自分の module を引くため（道具もこれを使う）
_cspec.loader.exec_module(C)
_kspec = importlib.util.spec_from_file_location("case_cleanup", HERE / "case_cleanup.py")
K = importlib.util.module_from_spec(_kspec)
sys.modules["case_cleanup"] = K
_kspec.loader.exec_module(K)

SLUG = "ExampleOrg/tool-a"
RULES = "ExampleOrg/rules"
#: 作業ルートに置く、 出てはいけない名前
SECRET = "customer-zeta"
#: 試験が作る見ない置き場（`.cache` を除く SKIP の全部と、 終わりの形の作業ルート）。 道具の SKIP から 1 つ外すと、
#: 開かないことを照らす試験が落ちる。 道具に足したら、 ここにも足す（照らす試験がある）
SKIPPED = (".claude", ".secrets", ".state", ".tools", ".venvs", "config", "weights", "wheelhouse", "sample_data",
           "sample_data_try")
#: その中に git の Repository を置く物（`.git` があっても見ない）
SKIPPED_REPOS = ("sample_data", "sample_data_try", "config", ".secrets", ".tools", "wheelhouse")

FAKE_GH = r'''
import json, os, sys
path = os.environ["FAKE_GH_DB"]
with open(path, encoding="utf-8") as f:
    db = json.load(f)
a = sys.argv[1:]
db["calls"].append(a)
with open(path, "w", encoding="utf-8") as f:
    json.dump(db, f)
if db.get("broken"):
    sys.stderr.write(db["broken"] + "\n")
    sys.exit(4)
if (len(a) == 12 and a[:3] == ["pr", "list", "-R"] and a[4] == "--head" and a[6:9] == ["--state", "all", "--limit"]
        and a[10] == "--json"):
    ans = db["prs"].get(a[3] + "|" + a[5], [])
    if isinstance(ans, str):
        sys.stdout.write(ans)
    else:
        print(json.dumps(ans))
    sys.exit(0)
if len(a) == 7 and a[:3] == ["api", "--method", "GET"] and a[4:6] == ["--paginate", "--jq"]:
    slug = a[3][len("repos/"):-len("/branches?per_page=100")]
    rows = db["branches"].get(slug)
    if rows is None:
        sys.stderr.write("gh: Not Found (HTTP 404)\n")
        sys.exit(1)
    for name, sha in rows:
        print(name + "\t" + sha)
    sys.exit(0)
sys.stderr.write("fake gh: unknown\n")
sys.exit(2)
'''

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


def git(*args, cwd=None) -> str:
    r = subprocess.run(["git", *map(str, args)], cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(map(str, args))}: {r.stderr}")
    return r.stdout.strip()


def sha(n: int) -> str:
    return hashlib.sha1(str(n).encode()).hexdigest()


class World:
    """案件のフォルダ（clone・作業ツリー・見ない置き場・.cache）・外の作業ツリー・gh の代わりを、 一時の dir に作る。"""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.case = base / "case-a"
        self.case.mkdir()
        (base / "home").mkdir()
        self.ucache = base / "ucache"
        self.ucache.mkdir()
        self.bin = base / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        gh.chmod(0o755)
        self.db_path = base / "gh.json"
        self.db = {"calls": [], "prs": {}, "branches": {}}
        self.list = self.case / ".cache" / K.LIST_NAME
        self.clone = self.case / "tool-a"
        self.main = self.repo(self.clone, SLUG)
        self.tips = {}

    # ---------------------------------------------------------- git
    def repo(self, where: Path, slug: str) -> str:
        git("init", "-q", "-b", "main", where)
        git("remote", "add", "origin", f"https://github.com/{slug}.git", cwd=where)
        tip = self.commit(where, "a.txt", "1\n")
        self.db["branches"][slug] = [["main", tip]]
        return tip

    def commit(self, where: Path, name: str, text: str) -> str:
        p = where / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        git("add", name, cwd=where)
        git("commit", "-q", "-m", name, cwd=where)
        return git("rev-parse", "HEAD", cwd=where)

    def worktree(self, path: Path, branch: str, clone: "Path | None" = None, name: str = "b.txt") -> str:
        """作業ツリーを作り、 Branch に 1 つ commit する（先を返す）。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "-q", "-b", branch, path, "main", cwd=clone or self.clone)
        self.tips[branch] = self.commit(path, name, branch + "\n")
        return self.tips[branch]

    def branch(self, name: str, clone: "Path | None" = None) -> str:
        """作業ツリーの無い Branch に 1 つ commit を作る（先を返す）。"""
        clone = clone or self.clone
        tree = git("rev-parse", "main^{tree}", cwd=clone)
        c = git("commit-tree", tree, "-p", "main", "-m", name, cwd=clone)
        git("update-ref", f"refs/heads/{name}", c, cwd=clone)
        self.tips[name] = c
        return c

    def exists(self, branch: str, clone: "Path | None" = None) -> bool:
        r = subprocess.run(["git", "-C", str(clone or self.clone), "rev-parse", "--verify", "--quiet",
                            f"refs/heads/{branch}"], capture_output=True, env=dict(os.environ, **GIT_ENV))
        return r.returncode == 0

    # ---------------------------------------------------------- GitHub
    def pr(self, branch: str, number: int, state: str = "MERGED", head: "str | None" = None, slug: str = SLUG,
           cross: bool = False) -> None:
        self.db["prs"].setdefault(f"{slug}|{branch}", []).append(
            {"number": number, "state": state, "headRefOid": head or self.tips[branch], "isCrossRepository": cross,
             "mergedAt": "2026-01-02T03:04:05Z" if state == "MERGED" else None})

    def remote(self, branch: str, tip: str, slug: str = SLUG) -> None:
        self.db["branches"].setdefault(slug, []).append([branch, tip])

    # ---------------------------------------------------------- 流す
    def run(self, *argv, path: "str | None" = None) -> "tuple[int, str, str]":
        self.db_path.write_text(json.dumps(self.db), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        env = {"PATH": path if path is not None else f"{self.bin}{os.pathsep}{os.environ['PATH']}",
               "FAKE_GH_DB": str(self.db_path), "XDG_CACHE_HOME": str(self.ucache),
               "HOME": str(self.base / "home"), "LANG": "C.UTF-8", **GIT_ENV}
        with mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = K.main([str(x) for x in argv])
        self.db = json.loads(self.db_path.read_text(encoding="utf-8"))
        return code, out.getvalue(), err.getvalue()

    def listed(self) -> str:
        return self.list.read_text(encoding="utf-8")

    def snapshot(self, *skip: Path) -> dict:
        """一時の dir の中の、 gh の記録と一覧のファイルと skip の下のほかのすべての道と中身（symlink は辿らない）。"""
        got = {}
        skip_s = [str(p) for p in skip]
        for d, dirs, files in os.walk(self.base):
            for n in dirs + files:
                p = Path(d) / n
                s = str(p)
                if p in (self.db_path, self.list) or any(s == k or s.startswith(k + os.sep) for k in skip_s):
                    continue
                rel = str(p.relative_to(self.base))
                if p.is_symlink():
                    got[rel] = "->" + os.readlink(p)
                elif p.is_file():
                    got[rel] = hashlib.sha1(p.read_bytes()).hexdigest()
                else:
                    got[rel] = "dir"
        return got


class Base(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.w = World(Path(td.name))

    def tearDown(self) -> None:
        # gh は読むだけ
        for call in self.w.db["calls"]:
            if call[:2] == ["pr", "list"]:
                self.assertEqual(call[6:8], ["--state", "all"], call)
                self.assertNotIn("--web", call)
            else:
                self.assertEqual(call[:3], ["api", "--method", "GET"], call)
                self.assertRegex(call[3], r"^repos/[^/]+/[^/]+/branches\?per_page=100$")

    def assertQuiet(self, out: str, err: str) -> None:
        """標準出力と誤りに、 名前と道を出さない。"""
        for hidden in ("tool-a", "rules", "ExampleOrg", "feature/", "fix/", "experiment/", "legacy", str(self.w.base),
                       SECRET, "deliver", "drafts", "wt:", "br:", "gh:"):
            self.assertNotIn(hidden, out + err, hidden)


class Case(Base):
    """いろいろな作業ツリーと Branch のある案件のフォルダ。"""

    def setUp(self) -> None:
        super().setUp()
        w, case = self.w, self.w.case
        w.worktree(case / "tool-a-12", "feature/12-done")
        w.pr("feature/12-done", 12)
        w.worktree(case / "tool-a-13", "feature/13-open")
        w.pr("feature/13-open", 13, "OPEN")
        w.worktree(case / "tool-a-14", "feature/14-nopr")
        w.worktree(case / "tool-a-15", "feature/15-dirty")
        w.pr("feature/15-dirty", 15)
        (case / "tool-a-15" / "a.txt").write_text("changed\n", encoding="utf-8")           # commit していない変更
        w.worktree(case / "tool-a-16", "feature/16-untracked")
        w.pr("feature/16-untracked", 16)
        (case / "tool-a-16" / "new.txt").write_text("n\n", encoding="utf-8")              # 追跡していない物
        w.worktree(case / "tool-a-17", "feature/17-ignored", name=".gitignore")
        (case / "tool-a-17" / ".gitignore").write_text("out/\n", encoding="utf-8")
        git("commit", "-q", "-am", "ignore", cwd=case / "tool-a-17")
        w.tips["feature/17-ignored"] = git("rev-parse", "HEAD", cwd=case / "tool-a-17")
        w.pr("feature/17-ignored", 17)
        (case / "tool-a-17" / "out").mkdir()
        (case / "tool-a-17" / "out" / "deliver.pdf").write_text("pdf\n", encoding="utf-8")   # 無視された物（渡す版）
        first = w.worktree(case / "tool-a-18", "feature/18-ahead")
        w.pr("feature/18-ahead", 18, head=first)
        w.commit(case / "tool-a-18", "c.txt", "local\n")                                    # push していない commit
        w.worktree(case / "tool-a-19", "fix/19-closed")
        w.pr("fix/19-closed", 19, "CLOSED")
        w.branch("feature/20-gone")
        w.pr("feature/20-gone", 20)
        w.branch("experiment/21-none")
        w.branch("legacy/x")
        # 見ない置き場の中の作業ツリー（組が読む Core の作業ツリーの形）と、 案件のフォルダの外の作業ツリー
        (case / ".venvs" / "src").mkdir(parents=True)
        git("worktree", "add", "-q", "--detach", case / ".venvs" / "src" / "tool-a-abc", "main", cwd=w.clone)
        w.worktree(w.base / "elsewhere" / "tool-a-99", "feature/99-out")
        # 作業ルート・設定の置き場などの見ない置き場（中に git の Repository があっても見ない）
        for d in SKIPPED:
            if d in SKIPPED_REPOS:
                git("init", "-q", case / d)
            (case / d).mkdir(exist_ok=True)
            (case / d / f"{SECRET}.txt").write_text("x\n", encoding="utf-8")
        # GitHub の Branch
        w.remote("feature/12-done", w.tips["feature/12-done"])
        w.remote("feature/13-open", w.tips["feature/13-open"])
        w.remote("feature/30-stale", sha(2))
        w.pr("feature/30-stale", 30, head=sha(1))
        w.remote("feature/31-none", sha(3))
        # .cache/（case_cache.py が見る）
        (case / ".cache" / "rv-logs").mkdir(parents=True)
        (case / ".cache" / "rv-logs" / "bad.log").write_text("x\n", encoding="utf-8")
        (case / ".cache" / "drafts").mkdir()
        (case / ".cache" / "drafts" / "pr.md").write_text("d\n", encoding="utf-8")


class ListTest(Case):

    def test_listing_changes_nothing(self) -> None:
        # 追跡しているファイルの時刻だけを変える（中身は同じ）。 index を書く git status なら、 ここで index を書き直す
        for name in ("a.txt", "b.txt"):
            st = os.stat(self.w.case / "tool-a-12" / name)
            os.utime(self.w.case / "tool-a-12" / name, ns=(st.st_atime_ns, st.st_mtime_ns + 5 * 10 ** 9))
        before = self.w.snapshot()
        rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.w.snapshot(), before, "一覧のファイルのほかを変えた（git の index も）")
        self.assertEqual(stat.S_IMODE(os.lstat(self.w.list).st_mode), 0o600)

    def test_counts_on_stdout_and_no_names(self) -> None:
        rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 0, err)
        self.assertIn("作業ツリー: 8（Pull Request が merge 済み 5・閉じた 1・開いている 1・無い 1・読めない 0）・消せる 2"
                      "・変更の残る 1・Git の外の物の残る 2。 数えるだけ: 案件のフォルダの外 1・見ない置き場と clone の中 1",
                      out)
        self.assertIn("手元の Branch: 11（Pull Request が merge 済み 6・閉じた 1・開いている 1・無い 3・読めない 0）・消せる 1。"
                      " 作業 Branch の形でない 2", out)
        self.assertIn("GitHub の Branch: 4（Pull Request が merge 済み 2・閉じた 0・開いている 1・無い 1・読めない 0）"
                      "・人が消してよい候補 1（この道具は消さない）。 作業 Branch の形でない 1", out)
        self.assertIn("Repository: 案件のフォルダの clone 1・外の clone 0・読めない物 0", out)
        self.assertIn(".cache/: 検査の記録 1（消せる 0・残す 1）・知らせる物 1（消すのは case_cache.py --apply）", out)
        self.assertIn(f"一覧: 案件のフォルダの .cache/{K.LIST_NAME}", out)
        self.assertQuiet(out, err)

    def test_the_list_names_and_reasons(self) -> None:
        self.w.run(self.w.case)
        text = self.w.listed()
        for row in ("wt:tool-a-12\tPull Request: merge 済み #12\tBranch: feature/12-done\t変更: なし\t消せる",
                    "wt:tool-a-13\tPull Request: 開いている #13\tBranch: feature/13-open\t変更: なし\t消さない: Pull Request #13 が開いている",
                    "wt:tool-a-14\tPull Request: 無い\tBranch: feature/14-nopr\t変更: なし\t消さない: Pull Request が無い",
                    "wt:tool-a-15\tPull Request: merge 済み #15\tBranch: feature/15-dirty\t変更: commit していない変更 1"
                    "\t消さない: commit していない変更 1 がある",
                    "wt:tool-a-16\tPull Request: merge 済み #16\tBranch: feature/16-untracked\t変更: 追跡していない物 1"
                    "\t消さない: 追跡していない物 1 がある",
                    "wt:tool-a-17\tPull Request: merge 済み #17\tBranch: feature/17-ignored\t変更: 無視された物 1"
                    "\t消さない: 無視された物 1 がある",
                    "wt:tool-a-18\tPull Request: merge 済み #18\tBranch: feature/18-ahead\t変更: なし"
                    "\t消さない: Branch の先が Pull Request #18 の head でも、 その祖先でもない",
                    "wt:tool-a-19\tPull Request: 閉じた #19\tBranch: fix/19-closed\t変更: なし\t消せる",
                    "br:tool-a:feature/20-gone\tPull Request: merge 済み #20\t消せる",
                    "br:tool-a:feature/12-done\tPull Request: merge 済み #12\t消さない: wt:tool-a-12 が使っている",
                    "br:tool-a:feature/99-out\tPull Request: 無い\t消さない: Pull Request が無い",
                    "br:tool-a:experiment/21-none\tPull Request: 無い\t消さない: Pull Request が無い",
                    "gh:ExampleOrg/tool-a:feature/12-done\tPull Request: merge 済み #12\t人が消してよい候補",
                    "gh:ExampleOrg/tool-a:feature/30-stale\tPull Request: merge 済み #30\t残す見込み: Branch の先が",
                    "clone: tool-a\tGitHub: ExampleOrg/tool-a",
                    ".cache/drafts: 決まりの一覧に無い"):
            self.assertIn(row, text)
        for hidden in ("elsewhere", "tool-a-99", "tool-a-abc", SECRET, "legacy", "deliver", "new.txt", *SKIPPED):
            self.assertNotIn(hidden, text, hidden)

    def test_skipped_places_are_never_opened(self) -> None:
        """見ない置き場の中を、 道具は lstat・stat・listdir・scandir・open せず、 git -C も流さない。"""
        seen = []
        real = {n: getattr(os, n) for n in ("lstat", "stat", "listdir", "scandir", "open")}

        def spy(name):
            def f(p, *a, **k):
                seen.append(os.fsdecode(p) if isinstance(p, (str, bytes, os.PathLike)) else "")
                return real[name](p, *a, **k)
            return f
        real_run = subprocess.run

        def run(cmd, *a, **k):
            if cmd[:2] == ["git", "-C"]:
                seen.append(cmd[2])
            return real_run(cmd, *a, **k)
        with mock.patch.multiple(os, **{n: spy(n) for n in real}), mock.patch.object(K.subprocess, "run", run):
            rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 0, err)
        for d in SKIPPED:
            self.assertTrue((self.w.case / d / f"{SECRET}.txt").is_file(), d)
            top = str(self.w.case / d)
            self.assertEqual([p for p in seen if p.startswith(top + os.sep) or p == top], [], d)
        self.assertNotIn(str(self.w.base / "elsewhere" / "tool-a-99"), seen)

    def test_fixture_covers_every_skipped_name(self) -> None:
        """試験の見ない置き場が、 道具の SKIP（`.cache` は case_cache.py が見るので除く）と終わりの形を全部持つ。"""
        self.assertEqual(set(K.SKIP) - {".cache"}, {d for d in SKIPPED if not d.endswith(K.SKIP_SUFFIXES)})
        for suffix in ("_data", "_data_try"):
            self.assertIn(suffix, K.SKIP_SUFFIXES)
            self.assertIn("sample" + suffix, SKIPPED)

    def test_case_cache_knows_the_list(self) -> None:
        self.assertIn(K.LIST_NAME, C.KNOWN)
        self.w.run(self.w.case)
        rc, out, err = self.w.run(self.w.case)                  # 2 回目は、 前の一覧を置き換える
        self.assertEqual(rc, 0, err)
        self.assertNotIn(K.LIST_NAME, self.w.listed().split("## .cache/")[1])
        self.assertIn("知らせる物 1", out)

    def test_symlinked_case_folder(self) -> None:
        link = self.w.base / "link"
        link.symlink_to(self.w.case)
        rc, out, err = self.w.run(link)
        self.assertEqual(rc, 0, err)
        self.assertIn("作業ツリー: 8（", out)
        self.assertIn("見ない置き場と clone の中 1", out)
        self.assertIn("wt:tool-a-12\t", self.w.listed())


class RemoveTest(Case):

    def test_named_worktree_and_branch_are_removed(self) -> None:
        case = self.w.case
        keep = self.w.snapshot(case / "tool-a-12", case / "tool-a" / ".git")
        rc, out, err = self.w.run(case, "--remove", "wt:tool-a-12", "--remove", "br:tool-a:feature/12-done")
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.lexists(case / "tool-a-12"))
        self.assertFalse(self.w.exists("feature/12-done"))
        self.assertEqual(self.w.snapshot(case / "tool-a-12", case / "tool-a" / ".git"), keep, "ほかの物を変えた")
        for b in ("feature/13-open", "fix/19-closed", "feature/20-gone", "main", "legacy/x"):
            self.assertTrue(self.w.exists(b), b)
        self.assertIn("消した物: 作業ツリー 1・手元の Branch 1 ／ 消さなかった物 0", out)
        self.assertIn("作業ツリー: 7（", out)
        text = self.w.listed()
        self.assertIn("wt:tool-a-12\t消した", text)
        self.assertIn("br:tool-a:feature/12-done\t消した", text)
        self.assertIn("gh:ExampleOrg/tool-a:feature/12-done\t", text, "GitHub の Branch は消さない")
        self.assertQuiet(out, err)

    def test_closed_pull_request_and_branch_without_worktree(self) -> None:
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-19", "--remove", "br:tool-a:feature/20-gone")
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.lexists(self.w.case / "tool-a-19"))
        self.assertTrue(self.w.exists("fix/19-closed"), "名指ししない Branch を消した")
        self.assertFalse(self.w.exists("feature/20-gone"))

    def test_refused_names_change_nothing(self) -> None:
        names = ["wt:tool-a-13", "wt:tool-a-14", "wt:tool-a-15", "wt:tool-a-16", "wt:tool-a-17", "wt:tool-a-18",
                 "br:tool-a:experiment/21-none", "br:tool-a:main", "br:tool-a:legacy/x", "br:tool-a:feature/12-done",
                 "gh:ExampleOrg/tool-a:feature/12-done", "wt:.venvs/src/tool-a-abc", "wt:tool-a", "wt:no-such",
                 str(self.w.case / "tool-a-12")]
        before = self.w.snapshot()
        argv = [self.w.case]
        for n in names:
            argv += ["--remove", n]
        rc, out, err = self.w.run(*argv)
        self.assertEqual(rc, 1, err)
        self.assertEqual(self.w.snapshot(), before)
        self.assertIn("消した物: 作業ツリー 0・手元の Branch 0 ／ 消さなかった物 15（", out)
        for kind in ("PR が開いている 1", "PR が無い 2", "変更が残る 1", "Git の外の物が残る 2", "push していない commit 1",
                     "一覧に無い 6", "使っている 1", "GitHub の Branch 1"):
            self.assertIn(kind, out)
        self.assertQuiet(out, err)
        text = self.w.listed()
        self.assertIn("wt:tool-a-17\t消さない: 無視された物 1 がある（中は開かない。 人が確かめて片付ける）", text)
        self.assertIn("gh:ExampleOrg/tool-a:feature/12-done\t消さない: GitHub の Branch はこの道具では消さない", text)
        self.assertIn("br:tool-a:feature/12-done\t消さない: wt:tool-a-12 が使っている", text)
        self.assertIn("wt:no-such\t消さない: 一覧に無い名前", text)

    def test_ignored_files_block_until_a_person_clears_them(self) -> None:
        """git worktree remove は無視された物を --force 無しでも消すので、 道具が先に止める。"""
        wt = self.w.case / "tool-a-17"
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-17")
        self.assertEqual(rc, 1)
        self.assertIn("Git の外の物が残る 1", out)
        self.assertTrue((wt / "out" / "deliver.pdf").is_file(), "無視された物を消した")
        shutil.rmtree(wt / "out")                                       # 人が確かめて片付けた
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-17")
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.lexists(wt))

    def test_changes_hidden_from_status_block_until_a_person_clears_them(self) -> None:
        """変更を status に出さなくする印の付いたファイルの変更は、 git worktree remove が消すので、 道具が先に止める（#440）。"""
        wt = self.w.case / "tool-a-12"
        for mark in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(mark=mark):
                git("update-index", mark, "a.txt", cwd=wt)
                (wt / "a.txt").write_text("changed by a person\n", encoding="utf-8")
                self.assertEqual(git("status", "--porcelain", "--ignored", "--untracked-files=normal", cwd=wt), "")
                rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12")
                self.assertEqual(rc, 1)
                self.assertIn("変更が残る 1", out)
                self.assertIn("wt:tool-a-12\t消さない: status に出ない印の付いたファイル 1 がある（中は開かない。 人が確かめて片付ける）",
                              self.w.listed())
                self.assertEqual((wt / "a.txt").read_text(encoding="utf-8"), "changed by a person\n")
                git("update-index", mark.replace("--", "--no-"), "a.txt", cwd=wt)      # 人が確かめて戻した
                git("checkout", "--", "a.txt", cwd=wt)
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12")
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.lexists(wt))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root は読めない dir も読める")
    def test_git_warnings_block_and_the_name_is_not_shown(self) -> None:
        """読めない dir の中は status に出ないので、 git が警告を出したら消さない。 警告の文（名前が入る）は出さない（#440）。"""
        wt = self.w.case / "tool-a-12"
        locked = wt / "locked-dir-name"
        locked.mkdir()
        (locked / "f").write_text("x\n", encoding="utf-8")
        locked.chmod(0)
        try:
            rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12")
            self.assertEqual(rc, 1)
            self.assertIn("変更を読めない 1", out)
            self.assertNotIn("locked-dir-name", out + err + self.w.listed())
            self.assertTrue(wt.is_dir())
        finally:
            locked.chmod(0o700)
        self.assertTrue((locked / "f").is_file())

    def test_shapes_that_status_does_not_show_block(self) -> None:
        """submodule・fsmonitor・根より下の .git という名の物は、 status に出ないまま git worktree remove が消しうるので、
        消さない（#440）。 名前は出さない。"""
        wt = self.w.case / "tool-a-12"

        def check() -> "K.Item":
            it = K.Item(kind="wt", name="wt:tool-a-12", repo=K.Repo(probe=wt), branch="feature/12-done", path=str(wt))
            K.check_tree(it, K.Tree(path=str(wt), head="", branch="feature/12-done"))
            return it
        self.assertEqual(check().code, "")
        nest = wt / "nest-dir-name"
        nest.mkdir()
        (nest / ".git").write_text("x\n", encoding="utf-8")
        it = check()
        self.assertEqual((it.code, it.changes), ("変更を読めない", "入れ子の .git 1"))
        self.assertNotIn("nest-dir-name", it.why)
        shutil.rmtree(nest)
        git("config", "core.fsmonitor", "/bin/true", cwd=wt)
        try:
            it = check()
            self.assertEqual((it.code, it.changes), ("変更を読めない", "fsmonitor 1"))
        finally:
            git("config", "--unset", "core.fsmonitor", cwd=wt)
        git("config", "core.fsmonitor", "false", cwd=wt)
        try:
            self.assertEqual(check().code, "", "fsmonitor を切った形は止めない")
        finally:
            git("config", "--unset", "core.fsmonitor", cwd=wt)
        sha = git("rev-parse", "HEAD", cwd=wt)
        git("update-index", "--add", "--cacheinfo", f"160000,{sha},sm-dir-name", cwd=wt)
        try:
            self.assertIn("submodule 1", check().changes)
        finally:
            git("rm", "-q", "--cached", "sm-dir-name", cwd=wt)

    def _check(self, wt: Path) -> "K.Item":
        it = K.Item(kind="wt", name="wt:tool-a-12", repo=K.Repo(probe=wt), branch="feature/12-done", path=str(wt))
        K.check_tree(it, K.Tree(path=str(wt), head="", branch="feature/12-done"))
        return it

    def _detached_commit(self, wt: Path) -> str:
        """detached HEAD で commit を作り、 Branch に戻る（その commit は作業ツリーの HEAD の reflog にだけ残る）。"""
        git("checkout", "-q", "--detach", cwd=wt)
        git("commit", "-q", "--allow-empty", "-m", "d", cwd=wt)
        sha = git("rev-parse", "HEAD", cwd=wt)
        git("checkout", "-q", "feature/12-done", cwd=wt)
        return sha

    def test_records_only_the_worktree_has_block(self) -> None:
        """作業ツリーの reflog にだけある commit・作業ツリーだけの ref・途中で止まった操作は、 git worktree remove が
        消し、 外すと辿れなくなるので、 消さない（#442）。 amend・reset の前の commit（Branch の reflog に残る）では止めない。"""
        wt = self.w.case / "tool-a-12"
        self.assertEqual(self._check(wt).code, "")
        git("commit", "-q", "--allow-empty", "-m", "x", cwd=wt)
        git("commit", "-q", "--allow-empty", "--amend", "-m", "y", cwd=wt)
        git("reset", "-q", "--hard", "HEAD~1", cwd=wt)
        self.assertEqual(self._check(wt).code, "")
        sha = self._detached_commit(wt)
        it = self._check(wt)
        self.assertEqual((it.code, it.changes), ("変更が残る", "作業ツリーの reflog にだけある commit 1"))
        self.assertEqual(it.tracked, 1)                                         # 一覧の数にも入る
        git("branch", "keep-d", sha, cwd=wt)                                   # Branch から辿れれば止めない
        self.assertEqual(self._check(wt).code, "")
        # 2 回の rebase: 1 回目の途中の pick は HEAD の reflog にだけ残るが、 Branch の reflog の項の祖先なので止めない
        # （#443 の Reviewer A の MAJOR-1）
        def put(n: str) -> None:
            (wt / f"{n}.txt").write_text(f"{n}\n", encoding="utf-8")
            git("add", f"{n}.txt", cwd=wt)
            git("commit", "-q", "-m", n, cwd=wt)
        for n in ("r1", "r2"):
            put(n)
        for n in ("m1", "m2"):
            git("checkout", "-q", "--detach", "keep-d", cwd=wt)
            put(n)
            git("branch", "-f", "keep-d", "HEAD", cwd=wt)
            git("checkout", "-q", "feature/12-done", cwd=wt)
            git("rebase", "-q", "keep-d", cwd=wt)
        self.assertEqual(self._check(wt).code, "")
        for ref in ("refs/worktree/keep", "refs/bisect/bad", "refs/rewritten/x"):
            git("update-ref", ref, "HEAD", cwd=wt)
            it = self._check(wt)
            self.assertEqual((it.code, it.changes), ("変更が残る", "作業ツリーだけの ref 1"), ref)
            git("update-ref", "-d", ref, cwd=wt)
        self.assertEqual(K.IN_PROGRESS, ("rebase-apply", "rebase-merge", "MERGE_HEAD", "MERGE_AUTOSTASH",
                                         "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START", "BISECT_LOG", "sequencer",
                                         "NOTES_MERGE_PARTIAL", "NOTES_MERGE_REF"))
        head = git("rev-parse", "HEAD", cwd=wt)
        for name in K.IN_PROGRESS:
            p = Path(git("rev-parse", "--git-path", name, cwd=wt))
            p = p if p.is_absolute() else wt / p
            if name in ("rebase-apply", "rebase-merge", "sequencer", "NOTES_MERGE_PARTIAL"):
                p.mkdir()
            else:
                p.write_text((head if name.endswith("_HEAD") else "feature/12-done") + "\n", encoding="utf-8")
            it = self._check(wt)
            self.assertEqual((it.code, it.changes), ("変更が残る", "途中で止まった git の操作 1"), name)
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        self.assertEqual(self._check(wt).code, "")

    def test_names_and_fsmonitor_are_read_like_git(self) -> None:
        """core.ignorecase の下では git が .GIT なども読み飛ばすので、 名前は大文字小文字を問わずに見る。 fsmonitor は
        git が切る値（大文字小文字を問わない false・no・off・0 と、 空の値）だけで止めず、 値の無い形（使う）では止める（#442）。"""
        wt = self.w.case / "tool-a-12"
        git("config", "core.ignorecase", "true", cwd=wt)
        try:
            (wt / "x-dir").mkdir()
            (wt / "x-dir" / ".GIT").write_text("x\n", encoding="utf-8")
            it = self._check(wt)
            self.assertEqual((it.code, it.changes), ("変更を読めない", "入れ子の .git 1"))
            shutil.rmtree(wt / "x-dir")
            (wt / ".Git").write_text("x\n", encoding="utf-8")                # 根でも、 その名のとおりの .git でなければ
            it = self._check(wt)
            self.assertEqual((it.code, it.changes), ("変更を読めない", "入れ子の .git 1"))
            (wt / ".Git").unlink()
        finally:
            git("config", "--unset", "core.ignorecase", cwd=wt)
        for v in ("off", "0", "No", "FALSE", ""):
            git("config", "core.fsmonitor", v, cwd=wt)
            self.assertEqual(self._check(wt).code, "", v)
        git("config", "--unset-all", "core.fsmonitor", cwd=wt)
        common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=wt))
        with (common / "config").open("a", encoding="utf-8") as f:            # 値の無い形（git は真と読む）
            f.write("[core]\n\tfsmonitor\n")
        try:
            self.assertEqual(self._check(wt).changes, "fsmonitor 1")
        finally:
            git("config", "--unset-all", "core.fsmonitor", cwd=wt)
        git("config", "core.fsmonitor", "False ", cwd=wt)                      # 真偽で読めない値は hook の道（git は使う）
        try:
            self.assertEqual(self._check(wt).changes, "fsmonitor 1")
        finally:
            git("config", "--unset-all", "core.fsmonitor", cwd=wt)
        self.assertEqual(self._check(wt).code, "")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root は読めない物も読める")
    def test_unreadable_git_dir_blocks(self) -> None:
        """読めない reflog や ref の dir は、 git が終了コード 0 で黙って読み飛ばすので、 消さない（#442。
        development-docs#1046 の Reviewer B の 2 回目の MINOR-2）。"""
        wt = self.w.case / "tool-a-12"
        gd = Path(git("rev-parse", "--absolute-git-dir", cwd=wt))
        git("update-ref", "refs/worktree/keep", "HEAD", cwd=wt)
        for p, mode in ((gd / "logs" / "HEAD", 0o644), (gd / "refs" / "worktree", 0o755)):
            p.chmod(0)
            try:
                it = self._check(wt)
                self.assertEqual((it.code, it.changes), ("変更を読めない", "読めない所がある"), p.name)
            finally:
                p.chmod(mode)
        git("update-ref", "-d", "refs/worktree/keep", cwd=wt)
        self.assertEqual(self._check(wt).code, "")

    def test_link_in_the_git_dir_blocks(self) -> None:
        """git は作業ツリーごとの git dir に symlink を作らず、 symlink の先の読めない物も黙って読み飛ばすので、 消さない
        （中はたどらない。 #443 の Reviewer B の 3 回目の MINOR-1）。"""
        wt = self.w.case / "tool-a-12"
        gd = Path(git("rev-parse", "--absolute-git-dir", cwd=wt))
        self.assertEqual(self._check(wt).code, "")
        for target in (gd / "nowhere", gd / "logs"):                          # 壊れた symlink も、 在る dir への symlink も
            (gd / "logs" / "link").symlink_to(target)
            try:
                it = self._check(wt)
                self.assertEqual((it.code, it.changes), ("変更を読めない", "読めない所がある"), target.name)
            finally:
                (gd / "logs" / "link").unlink()
        self.assertEqual(self._check(wt).code, "")

    def test_nested_git_reads_names_only_and_does_not_follow_links(self) -> None:
        """名前だけをたどり、 symlink はたどらない（輪でも終わる）。 たどれない dir があれば None（#441 の Reviewer A の
        A-3。 #443 の Reviewer A の 2 回目の MINOR-1）。"""
        base = Path(tempfile.mkdtemp(dir=self.w.base))
        root, out = base / "root", base / "outside"
        (out / "inner" / ".git").mkdir(parents=True)
        root.mkdir()
        (root / ".git").write_text("gitdir: x\n", encoding="utf-8")
        (root / "sub").mkdir()
        (root / "link-out").symlink_to(out)                                  # 外の .git へは降りない
        (root / "sub" / "loop").symlink_to(root)                             # 輪でも終わる
        self.assertIs(K.nested_git(str(root)), False)
        (root / "sub" / ".Git").write_text("x\n", encoding="utf-8")
        self.assertIs(K.nested_git(str(root)), True)
        (root / "sub" / ".Git").unlink()
        if not (hasattr(os, "geteuid") and os.geteuid() == 0):
            (root / "sub" / "closed").mkdir()
            (root / "sub" / "closed").chmod(0)
            try:
                self.assertIsNone(K.nested_git(str(root)))
            finally:
                (root / "sub" / "closed").chmod(0o700)

    def test_failed_checks_block(self) -> None:
        """確かめの命令が失敗したか標準エラーに何か出したら、 消さない（#441 の Reviewer A の A-3）。"""
        wt = self.w.case / "tool-a-12"
        git("update-ref", "refs/keep/d", self._detached_commit(wt), cwd=wt)  # rev-list まで届く形（ref から辿れる）
        git("config", "core.fsmonitor", "false", cwd=wt)                       # 真偽で読み直す所まで届く形
        self.addCleanup(git, "config", "--unset-all", "core.fsmonitor", cwd=wt)
        self.assertEqual(self._check(wt).code, "")
        real = K._git
        keys = [("config", "--get", "--type=bool"), ("status",), ("ls-files", "-v"), ("ls-files", "-s"),
                ("rev-parse", "--absolute-git-dir"), ("for-each-ref", "--format=%(refname)", "refs/worktree"),
                ("for-each-ref", "--format=%(refname)", "refs/heads"), ("for-each-ref", "--format=%(objectname)"),
                ("rev-parse", "--git-path"), ("log", "-g", "--format=%H", "HEAD"),
                ("log", "-g", "--format=%H", "--stdin"), ("rev-list",)]
        cases = [(("config", "--get", "core.fsmonitor"), 2, b"", None)]
        cases += [(k, rc, err, None) for k in keys for rc, err in ((1, b""), (0, b"warning: x"))]
        cases += [(("rev-parse", "--absolute-git-dir"), 0, b"", b""),        # git dir の道が出ない
                  (("rev-parse", "--git-path"), 0, b"", b"short"),           # 印の道の数が合わない
                  (("rev-list",), 0, b"", b"x\n")]                           # 数が出ない
        for key, rc, err, out in cases:
            def fake(where, *args, _key=key, _rc=rc, _err=err, _out=out, **kw):
                r = real(where, *args, **kw)
                if r is not None and tuple(args[:len(_key)]) == _key:
                    if _out == b"short":
                        return subprocess.CompletedProcess(r.args, 0, b"\n".join(r.stdout.splitlines()[1:]) + b"\n",
                                                           r.stderr)
                    return subprocess.CompletedProcess(r.args, _rc, r.stdout if _out is None else _out,
                                                       _err or r.stderr)
                return r
            with self.subTest(key=key, rc=rc, err=err, out=out), mock.patch.object(K, "_git", fake):
                it = self._check(wt)
                want = ("読めない所がある" if (key, rc) == (("status",), 0) else      # status の警告は別の文
                        "fsmonitor 1" if key == ("config", "--get", "--type=bool") else "読めない")   # 読めなければ使う側
                self.assertEqual((it.code, it.changes), ("変更を読めない", want))
        with mock.patch.object(K, "nested_git", lambda root: None):
            it = self._check(wt)
            self.assertEqual((it.code, it.changes), ("変更を読めない", "読めない"))

    def test_pushed_head_and_ancestor(self) -> None:
        w = self.w
        w.db["prs"][f"{SLUG}|feature/18-ahead"][0]["headRefOid"] = git("rev-parse", "HEAD", cwd=w.case / "tool-a-18")
        c2 = w.branch("feature/50-behind")
        git("update-ref", "refs/heads/feature/50-behind", "main", cwd=w.clone)   # 手元は Pull Request の head の祖先
        w.pr("feature/50-behind", 50, head=c2)
        rc, out, err = w.run(w.case, "--remove", "wt:tool-a-18", "--remove", "br:tool-a:feature/50-behind")
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.lexists(w.case / "tool-a-18"))
        self.assertFalse(w.exists("feature/50-behind"))

    def test_branch_changed_after_listing_is_kept(self) -> None:
        w = self.w
        real = K.scan
        calls = []

        def scan(case, gh):
            s = real(case, gh)
            calls.append(1)
            if len(calls) == 2:                     # 作業ツリーを外した後、 Branch を消す前に先が動いた
                git("update-ref", "refs/heads/feature/20-gone", w.main, cwd=w.clone)
            return s
        with mock.patch.object(K, "scan", scan):
            rc, out, err = w.run(w.case, "--remove", "br:tool-a:feature/20-gone")
        self.assertEqual(rc, 1)
        self.assertTrue(w.exists("feature/20-gone"))
        self.assertIn("先が変わった 1", out)

    def _while_asking_github(self, change) -> list:
        """GitHub の Branch への問い（作業ツリーの状態を見た後の、 一覧の最後の gh への問い）の途中で change を流す。"""
        real = K.GitHub._run
        done = []

        def run(gh, args):
            if args[0] == "api" and not done:
                done.append(1)
                change()
            return real(gh, args)
        return [mock.patch.object(K.GitHub, "_run", run), done]

    def test_worktree_changed_while_asking_github_is_kept(self) -> None:
        """一覧を作った後、 gh への問いの間にできた無視された物と lock は、 消す直前の見直しで止める（git worktree
        remove は無視された物を --force 無しでも消す）。"""
        w = self.w
        (w.clone / ".git" / "info").mkdir(exist_ok=True)
        (w.clone / ".git" / "info" / "exclude").write_text("made/\n", encoding="utf-8")

        def change():
            (w.case / "tool-a-12" / "made").mkdir()
            (w.case / "tool-a-12" / "made" / "build.bin").write_text("b\n", encoding="utf-8")   # 無視された物
            git("worktree", "lock", w.case / "tool-a-19", cwd=w.clone)
        patch, done = self._while_asking_github(change)
        with patch:
            rc, out, err = w.run(w.case, "--remove", "wt:tool-a-12", "--remove", "wt:tool-a-19")
        self.assertEqual(done, [1])
        self.assertEqual(rc, 1)
        self.assertTrue((w.case / "tool-a-12" / "made" / "build.bin").is_file(), "無視された物を消した")
        self.assertTrue((w.case / "tool-a-19").is_dir())
        self.assertIn("消した物: 作業ツリー 0・手元の Branch 0 ／ 消さなかった物 2（Git の外の物が残る 1・lock 1。", out)
        text = w.listed()
        self.assertIn("wt:tool-a-12\t消さない: 無視された物 1 がある（中は開かない。 人が確かめて片付ける）"
                      "（消す直前の見直し）", text)
        self.assertIn("wt:tool-a-19\t消さない: lock されている（git worktree lock）（消す直前の見直し）", text)
        self.assertQuiet(out, err)

    def test_commit_made_while_asking_github_is_kept(self) -> None:
        w = self.w
        patch, done = self._while_asking_github(lambda: w.commit(w.case / "tool-a-12", "late.txt", "late\n"))
        with patch:
            rc, out, err = w.run(w.case, "--remove", "wt:tool-a-12")
        self.assertEqual(done, [1])
        self.assertEqual(rc, 1)
        self.assertTrue((w.case / "tool-a-12" / "late.txt").is_file())
        self.assertIn("先が変わった 1", out)
        self.assertIn("wt:tool-a-12\t消さない: 作業ツリーの Branch か先が一覧を作った時と違う", w.listed())

    def test_git_writes_are_only_the_named_removals(self) -> None:
        """git の書き込みは、 名指しした作業ツリーの `worktree remove`（`--force` 無し）と Branch の `branch -D` だけ。"""
        calls = []
        real_run = subprocess.run

        def run(cmd, *a, **k):
            if cmd and cmd[0] == "git":
                calls.append(list(cmd))
            return real_run(cmd, *a, **k)
        with mock.patch.object(K.subprocess, "run", run):
            rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12", "--remove", "br:tool-a:feature/12-done")
        self.assertEqual(rc, 0, err)
        reads = {("rev-parse",), ("config", "--get"), ("worktree", "list"), ("for-each-ref",), ("merge-base",),
                 ("status",), ("ls-files",), ("log", "-g"), ("rev-list",)}
        writes = []
        for cmd in calls:
            self.assertEqual(cmd[1], "-C", cmd)
            args = cmd[3:]
            if args[:2] in (["worktree", "remove"], ["branch", "-D"]):
                writes.append(args)
            else:
                self.assertTrue(tuple(args[:1]) in reads or tuple(args[:2]) in reads, args)
        self.assertEqual(len(writes), 2, writes)
        self.assertEqual(writes[0][:2], ["worktree", "remove"])
        self.assertEqual(len(writes[0]), 3, "worktree remove に旗を付けない（--force など）")
        self.assertEqual(os.path.realpath(writes[0][2]), os.path.realpath(self.w.case / "tool-a-12"))
        self.assertEqual(writes[1], ["branch", "-D", "feature/12-done"])

    def test_unusable_list_stops_before_removing(self) -> None:
        """一覧を書けないなら、 何も見ず・何も消さずに止める（消した後で書けないと気づかない）。"""
        w = self.w
        target = w.base / "target.txt"
        target.write_text("keep\n", encoding="utf-8")
        w.list.symlink_to(target)
        before = w.snapshot()
        names = ["--remove", "wt:tool-a-12", "--remove", "br:tool-a:feature/20-gone"]
        for argv in ([], ["--out", w.base / "no-dir" / "x.txt"], ["--out", target]):
            rc, out, err = w.run(w.case, *names, *argv)
            self.assertEqual(rc, 2, argv)
            self.assertEqual(out, "", argv)
            self.assertIn("一覧を書けません（何も見ず、 何も消しません）", err)
            self.assertEqual(w.db["calls"], [], "gh に問わない")
            self.assertEqual(w.snapshot(), before, argv)
            self.assertQuiet(out, err)
        self.assertTrue((w.case / "tool-a-12").is_dir())
        self.assertTrue(w.exists("feature/20-gone"))
        self.assertEqual(target.read_text(encoding="utf-8"), "keep\n")

    def test_unavailable_gh_removes_nothing(self) -> None:
        tools = self.w.base / "only-git"
        tools.mkdir()
        (tools / "git").symlink_to(shutil.which("git"))
        before = self.w.snapshot()
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12", path=str(tools))
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.snapshot(), before)
        self.assertIn("作業ツリー: 8（Pull Request が merge 済み 0・閉じた 0・開いている 0・無い 0・読めない 8）・消せる 0", out)
        self.assertIn("PR を読めない 1", out)
        self.assertIn("gh が使えない（gh が無い）", self.w.listed())
        self.w.db["broken"] = "gh: To get started with GitHub CLI, please run:  gh auth login"
        rc, out, err = self.w.run(self.w.case, "--remove", "wt:tool-a-12")
        self.assertEqual(rc, 1)
        self.assertTrue((self.w.case / "tool-a-12").is_dir())
        self.assertIn("gh が使えない（認証）", self.w.listed())
        self.assertEqual(len(self.w.db["calls"]), 1, "認証で断られた後は問わない")


class ShapesTest(Base):

    def test_odd_answers_are_unreadable_and_forks_are_ignored(self) -> None:
        w = self.w
        w.worktree(w.case / "tool-a-1", "feature/1-fork")
        w.pr("feature/1-fork", 1, cross=True)                             # fork からの同じ名前の Pull Request
        w.worktree(w.case / "tool-a-2", "feature/2-bad")
        w.db["prs"][f"{SLUG}|feature/2-bad"] = "not json"
        w.worktree(w.case / "tool-a-3", "feature/3-head")
        w.pr("feature/3-head", 3, head="HEAD")
        w.worktree(w.case / "tool-a-4", "feature/4-both")
        w.pr("feature/4-both", 4, "CLOSED")
        w.pr("feature/4-both", 5, "OPEN")                                 # 名前を使い直した、 開いた Pull Request
        rc, out, err = w.run(w.case, "--remove", "wt:tool-a-1", "--remove", "wt:tool-a-2", "--remove", "wt:tool-a-3",
                             "--remove", "wt:tool-a-4")
        self.assertEqual(rc, 1)
        for n in range(1, 5):
            self.assertTrue((w.case / f"tool-a-{n}").is_dir())
        text = w.listed()
        self.assertIn("wt:tool-a-1\tPull Request: 無い", text)
        self.assertIn("wt:tool-a-2\tPull Request: 読めない", text)
        self.assertIn("wt:tool-a-3\tPull Request: 読めない", text)
        self.assertIn("wt:tool-a-4\tPull Request: 開いている #5", text)

    def test_detached_locked_missing_and_not_github(self) -> None:
        w = self.w
        git("worktree", "add", "-q", "--detach", w.case / "tool-a-d", "main", cwd=w.clone)
        w.worktree(w.case / "tool-a-l", "feature/7-locked")
        w.pr("feature/7-locked", 7)
        git("worktree", "lock", w.case / "tool-a-l", cwd=w.clone)
        w.worktree(w.case / "tool-a-m", "feature/8-missing")
        w.pr("feature/8-missing", 8)
        shutil.rmtree(w.case / "tool-a-m")
        other = w.case / "plain"
        git("init", "-q", "-b", "main", other)
        w.commit(other, "a.txt", "1\n")
        git("remote", "add", "origin", "https://example.invalid/x/y.git", cwd=other)
        git("branch", "feature/9-x", cwd=other)
        rc, out, err = w.run(w.case, "--remove", "wt:tool-a-d", "--remove", "wt:tool-a-l", "--remove", "wt:tool-a-m",
                             "--remove", "br:plain:feature/9-x")
        self.assertEqual(rc, 1)
        self.assertTrue((w.case / "tool-a-d").is_dir())
        self.assertTrue((w.case / "tool-a-l").is_dir())
        self.assertTrue(w.exists("feature/9-x", other))
        for kind in ("Branch が無い 1", "lock 1", "dir が無い 1", "PR を読めない 1"):
            self.assertIn(kind, out)
        self.assertIn("clone: plain\tGitHub の Repository でない", w.listed())
        self.assertIn("Repository: 案件のフォルダの clone 2・外の clone 0", out)

    def test_worktree_of_an_outside_clone(self) -> None:
        """案件のフォルダの中の作業ツリーで、 持ち主の clone が外にある物（共通ルールの clone など）。"""
        w = self.w
        rules = w.base / "shared" / "rules"
        rules.parent.mkdir()
        w.repo(rules, RULES)
        w.worktree(w.case / "rules-40", "feature/40-docs", clone=rules)
        w.pr("feature/40-docs", 40, slug=RULES)
        w.worktree(w.base / "shared" / "rules-41", "feature/41-other", clone=rules)
        rc, out, err = w.run(w.case)
        self.assertEqual(rc, 0, err)
        self.assertIn("Repository: 案件のフォルダの clone 1・外の clone 1", out)
        self.assertIn("数えるだけ: 案件のフォルダの外 0", out, "外の clone の外の作業ツリーは数えない")
        text = w.listed()
        self.assertIn("wt:rules-40\tPull Request: merge 済み #40\tBranch: feature/40-docs\t変更: なし"
                      "\t持ち主の clone は案件のフォルダの外\t消せる", text)
        for hidden in ("rules-41", "41-other", "shared"):
            self.assertNotIn(hidden, text)
        self.assertNotIn(f"gh:{RULES}", text, "外の clone の GitHub の Branch は、 その clone の置き場で見る")
        rc, out, err = w.run(w.case, "--remove", "wt:rules-40", "--remove", "br:rules:feature/40-docs")
        self.assertEqual(rc, 1)
        self.assertFalse(os.path.lexists(w.case / "rules-40"))
        self.assertTrue(w.exists("feature/40-docs", rules), "外の clone の Branch は消さない")
        self.assertTrue((w.base / "shared" / "rules-41").is_dir())
        self.assertIn("一覧に無い 1", out)

    def test_status_counts(self) -> None:
        data = b" M a.txt\0R  new.txt\0old.txt\0?? x/\0!! out/\0!! y.log\0"
        self.assertEqual(K.status_counts(data), (2, 1, 2))
        self.assertEqual(K.status_counts(b""), (0, 0, 0))

    def test_work_branch_matches_the_guard(self) -> None:
        # ガードの主の script（#597）の作業 Branch の形
        guard = (HERE.parents[1] / ".claude" / "hooks" / "guard_main.py").read_text(encoding="utf-8")
        self.assertIn("return bool(re.match(r'(?:feature|fix|experiment)/.', b or '', re.S))",
                      guard, "ガードの作業 Branch の形が変わった。 WORK_BRANCH も合わせる")
        for name, work in (("feature/1-a", True), ("fix/x", True), ("experiment/2", True), ("feature/", False),
                           ("main", False), ("legacy/feature/1", False), ("features/1", False), ("release/1", False)):
            self.assertEqual(bool(K.WORK_BRANCH.fullmatch(name)), work, name)


class ListFileTest(Base):

    def test_cache_is_made_private_when_missing(self) -> None:
        rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 0, err)
        self.assertEqual(stat.S_IMODE(os.lstat(self.w.case / ".cache").st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(self.w.list).st_mode), 0o600)
        self.assertIn(".cache/ がありません", self.w.listed())

    def test_symlinks_and_bad_places_are_refused(self) -> None:
        cache = self.w.case / ".cache"
        cache.mkdir()
        target = self.w.base / "target.txt"
        target.write_text("keep\n", encoding="utf-8")
        self.w.list.symlink_to(target)
        rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 2)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep\n")
        self.assertIn("一覧のファイルが使えない（symlink）", err)
        self.assertNotIn("一覧: ", out)
        self.w.list.unlink()
        cache.rmdir()
        elsewhere = self.w.base / "elsewhere-cache"
        elsewhere.mkdir()
        cache.symlink_to(elsewhere)
        rc, out, err = self.w.run(self.w.case)
        self.assertEqual(rc, 2)
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertIn("一覧の置き場が使えない（symlink）", err)

    def test_out(self) -> None:
        out_file = self.w.base / "lists" / "x.txt"
        rc, out, err = self.w.run(self.w.case, "--out", out_file)
        self.assertEqual(rc, 2, "置き場が無ければ作らない")
        out_file.parent.mkdir()
        rc, out, err = self.w.run(self.w.case, "--out", out_file)
        self.assertEqual(rc, 0, err)
        self.assertEqual(stat.S_IMODE(os.lstat(out_file).st_mode), 0o600)
        self.assertIn("一覧: --out に渡したファイル", out)
        self.assertFalse(os.path.lexists(self.w.case / ".cache"), "--out のときは案件のフォルダに書かない")
        self.assertQuiet(out, err)
        first = out_file.read_text(encoding="utf-8")
        self.assertTrue(first.startswith(K.HEADER), first)
        rc, out, err = self.w.run(self.w.case, "--out", out_file)               # 前の一覧は置き換える
        self.assertEqual(rc, 0, err)
        # 利用者の cache（`.cache` の名前の置き場）は、 一覧の既定の置き場と同じ名前なので受ける
        home_cache = self.w.base / "home" / ".cache"
        home_cache.mkdir()
        rc, out, err = self.w.run(self.w.case, "--out", home_cache / "x.txt")
        self.assertEqual(rc, 0, err)

    def test_out_refuses_skipped_places_and_other_files(self) -> None:
        """`--out` は見ない置き場の下を断り、 既にあるファイルは、 この道具の一覧のときだけ置き換える。"""
        w = self.w
        for d in SKIPPED:
            (w.case / d).mkdir(exist_ok=True)
        link = w.base / "lists-link"
        link.symlink_to(w.case / "config")
        mine = w.base / "notes.txt"
        mine.write_text("mine\n", encoding="utf-8")
        w.list.parent.mkdir()
        w.list.write_text("mine too\n", encoding="utf-8")
        before = w.snapshot()
        bad = [(w.case / d / "x.txt", "見ない置き場の下") for d in SKIPPED]
        bad += [(w.base / "other" / "sample_data_try" / "x.txt", "見ない置き場の下"),
                (link / "x.txt", "見ない置き場の下"),
                (mine, "この道具の一覧でない"),
                (None, "この道具の一覧でない")]
        for target, why in bad:
            argv = ["--out", target] if target is not None else []
            rc, out, err = w.run(w.case, *argv)
            self.assertEqual(rc, 2, target)
            self.assertIn(why, err, target)
            self.assertEqual(w.snapshot(), before, target)
        self.assertEqual(mine.read_text(encoding="utf-8"), "mine\n")
        self.assertEqual(w.list.read_text(encoding="utf-8"), "mine too\n")

    def test_bad_arguments(self) -> None:
        self.assertEqual(self.w.run(self.w.base / "no-such")[0], 2)
        f = self.w.base / "file"
        f.write_text("x", encoding="utf-8")
        self.assertEqual(self.w.run(f)[0], 2)
        self.assertEqual(self.w.run(self.w.case, "--remove", "")[0], 2)
        self.assertEqual(self.w.run()[0], 2)
        self.assertEqual(self.w.run(self.w.case, "--no-such")[0], 2)


class LeftoverTest(unittest.TestCase):
    """名指しの承認で消す物の控えと照らし（`--count-leftovers`・`--remove-leftovers`。 #432）。

    守ること: 数えるときは何も消さず、 控えは本人だけが読める形に書き、 標準出力に前の形の物の名前を出さない。 消すのは、
    控えの時刻・数・番号が渡した物と合い、 流れている検査（process と錠）が無いときの、 控えた物と同一性が同じ物だけ。
    控えは 1 回で使い切る。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        self.tmp = self.base / "tmp"
        self.tmp.mkdir()
        self.ucache = self.base / "ucache"
        self.wdir = self.ucache / "mirumeai" / "w"
        self.wdir.mkdir(parents=True)
        self.case = self.base / "case-a"
        self.case.mkdir()
        (self.base / "home").mkdir()
        self.proc = self.base / "proc"          # process の一覧の代わり（空なら、 流れている検査は無い）
        self.proc.mkdir()
        self.note = self.case / ".cache" / K.NOTE_NAME
        self.readonly: list = []
        self.addCleanup(self._writable)

    def _writable(self) -> None:
        for d in self.readonly:
            if d.exists():
                d.chmod(0o755)

    # ---------------------------------------------------------- 作る
    def old(self, name: str = "mirume-rv-abcd1234") -> Path:
        """前の版の検査の道具が残した形（clone・venv。 書けない dir も）。"""
        d = self.tmp / name
        ro = d / "job-01" / "venv" / "lib"
        ro.mkdir(parents=True)
        (ro / "x.py").write_text("x\n", encoding="utf-8")
        ro.chmod(0o555)
        self.readonly.append(ro)
        return d

    def stopped(self, n: str, logs: bool = True, summary: bool = False) -> Path:
        d = self.wdir / n
        d.mkdir()
        if logs:
            (d / "logs" / "01-checks").mkdir(parents=True)
            (d / "logs" / "01-checks" / "01.log").write_text("ok\n", encoding="utf-8")
        if summary:
            (d / "logs" / "summary.json").write_text("{}", encoding="utf-8")
        (d / "job-01" / "clone").mkdir(parents=True)
        return d

    def process(self, *argv: str, pid: int = 4242) -> None:
        d = self.proc / str(pid)
        d.mkdir()
        (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")

    def lock(self, rel: str) -> int:
        """錠を作って持つ（試験の終わりに外す）。 fd を返す。"""
        p = self.ucache / "mirumeai" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.parent.chmod(0o700)
        fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.addCleanup(os.close, fd)
        return fd

    # ---------------------------------------------------------- 流す
    def go(self, *argv) -> "tuple[int, str, str]":
        out, err = io.StringIO(), io.StringIO()
        env = {"PATH": os.environ["PATH"], "TMPDIR": str(self.tmp), "XDG_CACHE_HOME": str(self.ucache),
               "HOME": str(self.base / "home"), "LANG": "C.UTF-8"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(C, "PROC", str(self.proc)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = K.main([str(self.case), *map(str, argv)])
        return code, out.getvalue(), err.getvalue()

    def count(self) -> "tuple[str, str]":
        rc, out, err = self.go("--count-leftovers")
        self.assertEqual(rc, 0, err)
        when = next(ln.split(": ", 1)[1] for ln in out.splitlines() if ln.startswith("数えた時刻: "))
        return when, out

    def noted(self) -> dict:
        return json.loads(self.note.read_text(encoding="utf-8").split("\n")[2])

    def tree(self) -> set:
        got = set()
        for top in (self.tmp, self.ucache / "mirumeai"):
            for d, dirs, files in os.walk(top):
                for n in dirs + files:
                    got.add(str((Path(d) / n).relative_to(self.base)))
        return got

    def fixture(self) -> None:
        self.old("mirume-rv-abcd1234")
        self.old("mirume-rv-q1w2e3r4")
        (self.tmp / "mirume-rv-zz").mkdir()                             # 名前の形が違う
        (self.tmp / "elsewhere").mkdir()
        (self.tmp / "mirume-rv-link0000").symlink_to(self.tmp / "elsewhere")   # symlink
        (self.tmp / "mirume-rv-file0000").write_text("f\n", encoding="utf-8")  # dir でない
        (self.tmp / "other").mkdir()
        self.stopped("1", summary=True)                                 # 終わった検査の物
        self.stopped("2")                                               # 段ごとの記録だけ（Ctrl-C）
        self.stopped("3", logs=False)                                   # 記録も無い（SIGKILL）
        (self.wdir / "x").mkdir()                                       # 番号でない

    # ---------------------------------------------------------- 数える
    def test_counting_writes_a_private_note_and_shows_only_counts(self) -> None:
        self.fixture()
        before = self.tree()
        when, out = self.count()
        self.assertEqual(self.tree(), before, "数えるときは何も消さない")
        self.assertEqual(stat.S_IMODE(self.note.stat().st_mode), 0o600)
        note = self.noted()
        self.assertEqual(note["when"], when)
        self.assertEqual(sorted(x[0] for x in note["tmp"]), ["mirume-rv-abcd1234", "mirume-rv-q1w2e3r4"])
        self.assertEqual([x[0] for x in note["w"]], ["2", "3"])
        for x in note["tmp"] + note["w"]:
            self.assertIn(x[3], ("birth", "ctime"))
        self.assertIn("mirume-rv-* の dir）: 2 個", out)
        self.assertIn("ほかの利用者の物 3", out)
        self.assertIn("2 個（w/2・w/3）。 終わった検査の物 1", out)
        self.assertIn(f"--remove-leftovers {when} --tmp 2 --w 2 --w 3", out)
        self.assertIn(f"{when} に数えた 2 個を", out)
        for hidden in ("abcd1234", "q1w2e3r4", "link0000", str(self.base)):
            self.assertNotIn(hidden, out, hidden)

    def test_the_case_cache_tool_knows_the_note(self) -> None:
        self.assertIn(K.NOTE_NAME, C.KNOWN)

    def test_a_recount_in_the_same_second_waits_for_the_next(self) -> None:
        self.old()
        with mock.patch.object(K, "_now", side_effect=["2026-01-02T03:04:05+09:00"] * 3 + ["2026-01-02T03:04:06+09:00"]), \
                mock.patch.object(K.time, "sleep"):
            self.count()
            when, _ = self.count()
        self.assertEqual(when, "2026-01-02T03:04:06+09:00", "同じ時刻の控えを 2 つ作らない")

    def test_other_users_and_links_are_not_counted(self) -> None:
        self.old()
        self.stopped("2")
        lo = K.Leftovers(when="", tmp_root=str(self.tmp), w_root=str(self.wdir))
        with mock.patch.object(C, "_uid", return_value=os.getuid() + 1):
            K.count_tmp(lo)
            K.count_w(lo)
        self.assertEqual((lo.tmp, lo.tmp_odd, lo.w), ([], 1, []))
        self.assertIn("この利用者の物でない", lo.w_why)
        # 置き場の w/ が symlink なら見ない
        real = self.base / "real-w"
        self.wdir.rename(real)
        self.wdir.symlink_to(real)
        lo = K.Leftovers(when="", tmp_root=str(self.tmp), w_root=str(self.wdir))
        K.count_w(lo)
        self.assertEqual(lo.w, [])
        self.assertIn("symlink", lo.w_why)

    # ---------------------------------------------------------- 同一性
    def test_birth_that_cannot_be_read_falls_back_to_ctime(self) -> None:
        # 作られた時刻が取れない所の `stat` の答えは作りで違う（GNU の coreutils は 0.000000000、 ubuntu-26.04 の runner の
        # `stat` は小数の無い形か `-`。 #528 の GitHub の検査で、 小数の無い形を読む試験が落ちた）。 `秒.9 桁` で 0 でない形の
        # ほかは、 どれも取れないとして lstat の ctime を使う。 0 は字でなく数として見る
        d = self.old()
        st = d.lstat()
        for birth in ("0.000000000", "0000.000000000", "0", "-", "", "?", "1797502582", "1797502582.12", "1797502582,123456789",
                      " 5.000000001", "5.000000001 "):
            with self.subTest(birth=birth), \
                    mock.patch.object(K, "_stat_line", return_value=f"{st.st_dev}:{st.st_ino}:{birth}\n"):
                self.assertEqual(K.identity(str(d)), [st.st_dev, st.st_ino, "ctime", st.st_ctime_ns])
        for line in (None, "", "garbage\n", f"{st.st_dev}:{st.st_ino}\n"):        # 流せない・形の違う答え
            with self.subTest(line=line), mock.patch.object(K, "_stat_line", return_value=line):
                self.assertEqual(K.identity(str(d)), [st.st_dev, st.st_ino, "ctime", st.st_ctime_ns])
        with mock.patch.object(K, "_stat_line", return_value=f"{st.st_dev}:{st.st_ino}:5.000000001\n"):
            self.assertEqual(K.identity(str(d)), [st.st_dev, st.st_ino, "birth", 5 * 10 ** 9 + 1])
        with mock.patch.object(K, "_stat_line", return_value=f"{st.st_dev}:{st.st_ino + 1}:5.000000001\n"):
            self.assertIsNone(K.identity(str(d)), "stat の答えの inode が lstat と違えば読めない")
        real = K.identity(str(d))
        self.assertEqual(real[:2], [st.st_dev, st.st_ino], "本物の stat の答え")
        self.assertIn(real[2], ("birth", "ctime"))

    def test_a_stat_without_a_dot_still_counts_and_removes(self) -> None:
        # runner の `stat` の形（作られた時刻に小数が無い）でも、 数える・控えで消すが通る（ctime で控えて照らす）
        for birth in ("0", "-"):
            with self.subTest(birth=birth):
                d = self.old()
                with mock.patch.object(K, "_stat_line", side_effect=lambda path, b=birth: (
                        f"{os.lstat(path).st_dev}:{os.lstat(path).st_ino}:{b}\n")):
                    when, _ = self.count()
                    self.assertEqual(self.noted()["tmp"][0][3], "ctime")
                    rc, out, err = self.go("--remove-leftovers", when, "--tmp", 1)
                self.assertEqual(rc, 0, out + err)
                self.assertFalse(d.exists())

    def test_a_place_made_again_is_kept(self) -> None:
        a, b = self.old("mirume-rv-abcd1234"), self.old("mirume-rv-q1w2e3r4")
        w2 = self.stopped("2")
        when, _ = self.count()
        for d in (a, w2):
            self._writable()
            shutil.rmtree(d)
        self.old("mirume-rv-abcd1234")
        self.stopped("2")
        rc, out, err = self.go("--remove-leftovers", when, "--tmp", 2, "--w", 2)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("消した物: 前の形の検査の作業の場所 1・止めた検査の残り 0", out)
        self.assertIn("消さなかった物: 2（同一性が変わった 2）", out)
        self.assertTrue(a.is_dir() and w2.is_dir(), "作り直した物は消さない")
        self.assertFalse(b.exists())

    def test_same_inode_and_name_with_another_birth_in_nanoseconds_is_kept(self) -> None:
        # 作られた時刻が同じ秒でナノ秒だけ違う物（同じ名前と inode で作り直した物）は消さない。 作られた時刻は、 流す所の
        # file system と `stat` の作りによらないよう、 偽の答えで渡す
        d = self.old()
        ns = {"now": 1}

        def fake(path: str) -> str:
            st = os.lstat(path)
            return f"{st.st_dev}:{st.st_ino}:1797502582.{ns['now']:09d}\n"
        with mock.patch.object(K, "_stat_line", side_effect=fake):
            when, _ = self.count()
            self.assertEqual(self.noted()["tmp"][0][3:], ["birth", 1797502582 * 10 ** 9 + 1])
            ns["now"] = 2
            rc, out, _ = self.go("--remove-leftovers", when, "--tmp", 1)
        self.assertEqual(rc, 1)
        self.assertIn("同一性が変わった 1", out)
        self.assertTrue(d.is_dir())

    def test_without_birth_a_changed_ctime_is_kept(self) -> None:
        d = self.old()
        for birth in ("0.000000000", "-"):
            with self.subTest(birth=birth), mock.patch.object(K, "_stat_line", side_effect=lambda path, b=birth: (
                    f"{os.lstat(path).st_dev}:{os.lstat(path).st_ino}:{b}\n")):
                when, _ = self.count()
                self.assertEqual(self.noted()["tmp"][0][3], "ctime")
                d.chmod(0o700 if birth == "-" else 0o755)       # ctime が変わる
                rc, out, _ = self.go("--remove-leftovers", when, "--tmp", 1)
                self.assertEqual(rc, 1)
                self.assertIn("同一性が変わった 1", out)
                self.assertTrue(d.is_dir())

    # ---------------------------------------------------------- 消す
    def test_only_what_was_counted_and_approved_is_removed(self) -> None:
        self.fixture()
        when, _ = self.count()
        self.old("mirume-rv-new00000")                          # 数えた後に増えた物
        self.stopped("4")
        rc, out, err = self.go("--remove-leftovers", when, "--tmp", 2, "--w", 3, "--w", 2)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("消した物: 前の形の検査の作業の場所 2・止めた検査の残り 2", out)
        self.assertIn("消さなかった物: 0", out)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["elsewhere", "mirume-rv-file0000", "mirume-rv-link0000",
                                                         "mirume-rv-new00000", "mirume-rv-zz", "other"])
        self.assertEqual(sorted(os.listdir(self.wdir)), ["1", "4", "x"])
        self.assertFalse(self.note.exists(), "控えは使い切る")
        for hidden in ("abcd1234", "q1w2e3r4", str(self.base)):
            self.assertNotIn(hidden, out + err, hidden)
        # 同じ承認でもう一度は消さない
        self.old("mirume-rv-abcd1234")
        rc, out, err = self.go("--remove-leftovers", when, "--tmp", 2)
        self.assertEqual(rc, 2)
        self.assertIn("控えが無い", err)
        self.assertTrue((self.tmp / "mirume-rv-abcd1234").is_dir())

    def test_a_partial_approval_uses_up_the_note(self) -> None:
        self.fixture()
        when, _ = self.count()
        rc, out, _ = self.go("--remove-leftovers", when, "--w", 2)
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(os.listdir(self.wdir)), ["1", "3", "x"])
        self.assertTrue((self.tmp / "mirume-rv-abcd1234").is_dir(), "承認していない種類は消さない")
        self.assertFalse(self.note.exists())

    def test_mismatches_remove_nothing_and_keep_the_note(self) -> None:
        self.fixture()
        when, _ = self.count()
        other = "2000-01-02T03:04:05+00:00"
        before = self.tree()
        for argv, why in ((("--remove-leftovers", other, "--tmp", 2), "数えた時刻が、 渡した時刻と違います"),
                          (("--remove-leftovers", when, "--tmp", 3), "数が、 控えの数と違います"),
                          (("--remove-leftovers", when, "--tmp", 1), "数が、 控えの数と違います"),
                          (("--remove-leftovers", when, "--w", 1), "控えに無い物"),
                          (("--remove-leftovers", when, "--w", 2, "--w", 9), "控えに無い物")):
            with self.subTest(argv=argv):
                rc, _, err = self.go(*argv)
                self.assertEqual(rc, 2)
                self.assertIn(why, err)
                self.assertEqual(self.tree(), before)
                self.assertTrue(self.note.exists())
        moved = self.base / "tmp2"
        self.tmp.rename(moved)
        self.tmp.mkdir()
        self.tmp = moved                        # TMPDIR を替えて流す
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 2)
        self.assertEqual(rc, 2)
        self.assertIn("置き場（TMPDIR・XDG_CACHE_HOME）が違います", err)

    def test_the_note_must_be_the_tools_own(self) -> None:
        self.old()
        when, _ = self.count()
        real = self.base / "note"
        self.note.rename(real)
        self.note.symlink_to(real)
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 1)
        self.assertEqual(rc, 2)
        self.assertIn("控えが使えない（symlink）", err)
        self.note.unlink()
        other = "# ほかの物\n" + real.read_text(encoding="utf-8").split("\n", 1)[1]     # 中身は控えと同じで、 頭が違う
        self.note.write_text(other, encoding="utf-8")
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 1)
        self.assertEqual(rc, 2)
        self.assertIn("控えの形でない（この道具の控えでない）", err)
        rc, _, err = self.go("--count-leftovers")
        self.assertEqual(rc, 2, "この道具の控えでないファイルは置き換えない")
        self.assertEqual(self.note.read_text(encoding="utf-8"), other)
        self.assertTrue((self.tmp / "mirume-rv-abcd1234").is_dir())

    def test_a_place_whose_check_finished_is_kept(self) -> None:
        w2 = self.stopped("2")
        when, _ = self.count()
        (w2 / "logs" / "summary.json").write_text("{}", encoding="utf-8")
        rc, out, _ = self.go("--remove-leftovers", when, "--w", 2)
        self.assertEqual(rc, 1)
        self.assertIn("止めた検査の残りでない 1", out)
        self.assertTrue(w2.is_dir())

    def test_a_place_with_a_closed_dir_is_kept_whole(self) -> None:
        a, b = self.old("mirume-rv-abcd1234"), self.old("mirume-rv-q1w2e3r4")
        when, _ = self.count()
        shut = a / "job-01" / "shut"
        shut.mkdir()
        (a / "job-01" / "keep.txt").write_text("k\n", encoding="utf-8")
        shut.chmod(0)
        self.readonly.append(shut)
        rc, out, _ = self.go("--remove-leftovers", when, "--tmp", 2)
        self.assertEqual(rc, 1)
        self.assertIn("中に消せない物がある 1", out)
        self.assertTrue((a / "job-01" / "keep.txt").is_file(), "中を何も消さない")
        self.assertFalse(b.exists())

    # ---------------------------------------------------------- 流れている検査
    def test_a_running_check_process_stops_everything(self) -> None:
        self.fixture()
        self.process(sys.executable, "/somewhere/scripts/ci/run_required_verification.py", "/repo", "--head", "x")
        when, out = self.count()
        self.assertIn("検査の道具の process あり", out)
        self.assertIn("数えない（流れている検査がある", out)
        self.assertEqual(self.noted()["w"], [], "流れている間は止めた検査の残りを数えない")
        before = self.tree()
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 2)
        self.assertEqual(rc, 1)
        self.assertIn("流れている検査があります", err)
        self.assertEqual(self.tree(), before)
        self.assertTrue(self.note.exists(), "控えは残す（終わってから流し直す）")
        # 終わったら、 同じ控えで消せる
        shutil.rmtree(self.proc / "4242")
        rc, out, err = self.go("--remove-leftovers", when, "--tmp", 2)
        self.assertEqual(rc, 0, out + err)

    def test_stopped_places_are_counted_only_with_no_check_before_and_after(self) -> None:
        # 数え始めに流れていた検査（数える間に終わった）も、 数える間に始まった検査も、 その物を止めた検査の残りと読まない
        self.stopped("2")
        for states in (((True, "a"), (False, "b")), ((False, "a"), (True, "b")), ((False, "a"), (None, "b"))):
            with self.subTest(states=states), mock.patch.object(K, "running_now", side_effect=list(states)):
                _, out = self.count()
                self.assertEqual(self.noted()["w"], [])
                self.assertIn("止めた検査の残り（利用者の cache の mirumeai/w/ の、 logs/summary.json の無い本人の dir）: 数えない", out)
        with mock.patch.object(K, "running_now", side_effect=[(False, "a"), (False, "b")]):
            self.count()
        self.assertEqual([x[0] for x in self.noted()["w"]], ["2"])

    def test_the_checking_shell_itself_is_not_counted(self) -> None:
        self.old()
        # 確かめる shell の命令の行は 1 つの引数なので、 道具の名前そのものの引数にならない（道具の記録を読む物も）。
        # 引数に道具の名前そのものがある物（`pgrep -f` の型など）は、 安全な側に流れているものと読む
        self.process("bash", "-c", "pgrep -af run_required_verification.py; python3 run_required_verification.py x")
        self.process("less", "/x/run_required_verification.py.log", pid=4343)
        when, out = self.count()
        self.assertIn("検査の道具の process なし・持たれている錠 0", out)
        self.assertEqual(self.go("--remove-leftovers", when, "--tmp", 1)[0], 0)

    def test_held_locks_stop_everything(self) -> None:
        for rel in ("rv-locks/required-verification-repo-0123456789abcdef.lock", "rv-locks/required-verification-slot-0.lock",
                    "rv-locks/required-verification-queue.lock",
                    "rv-locks/required-verification-ticket-00000000000000000001-7.lock",
                    "rv-locks/.required-verification-ticket-00000000000000000001-7.lock.tmp",
                    "required-verification.lock"):
            with self.subTest(rel=rel):
                d = self.old()
                when, _ = self.count()
                fd = self.lock(rel)
                rc, _, err = self.go("--remove-leftovers", when, "--tmp", 1)
                self.assertEqual(rc, 1)
                self.assertIn("持たれている錠 1", err)
                self.assertTrue(d.is_dir())
                fcntl.flock(fd, fcntl.LOCK_UN)          # 外れた錠のファイルは残っても止めない
                rc, out, err = self.go("--remove-leftovers", when, "--tmp", 1)
                self.assertEqual(rc, 0, out + err)
                self.assertFalse(d.exists())

    def test_unknown_running_state_stops_everything(self) -> None:
        self.old()
        when, _ = self.count()
        shutil.rmtree(self.proc)                          # process の一覧を読めない
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 1)
        self.assertEqual(rc, 1)
        self.assertIn("あるか確かめられません", err)
        self.proc.mkdir()
        locks = self.ucache / "mirumeai" / "rv-locks"
        real = self.base / "locks"
        real.mkdir()
        locks.symlink_to(real)                            # 錠の置き場が symlink
        rc, _, err = self.go("--remove-leftovers", when, "--tmp", 1)
        self.assertEqual(rc, 1)
        self.assertIn("錠の置き場（rv-locks/）が使えない（symlink）", err)
        self.assertTrue((self.tmp / "mirume-rv-abcd1234").is_dir())

    def test_a_check_starting_midway_stops_the_rest(self) -> None:
        for n in ("abcd1234", "q1w2e3r4", "z9y8x7w6"):
            self.old(f"mirume-rv-{n}")
        when, _ = self.count()
        states = iter([(False, "")] * 2 + [(True, "")] * 5)
        with mock.patch.object(K, "running_now", side_effect=lambda: next(states)):
            rc, out, _ = self.go("--remove-leftovers", when, "--tmp", 3)
        self.assertEqual(rc, 1)
        self.assertIn("消した物: 前の形の検査の作業の場所 1", out)
        self.assertIn("流れている検査が始まった 2", out)
        self.assertEqual(len(os.listdir(self.tmp)), 2)
        self.assertFalse(self.note.exists(), "消し始めた控えは使い切る")

    # ---------------------------------------------------------- 引数
    def test_bad_arguments(self) -> None:
        when = "2026-01-02T03:04:05+09:00"
        for argv in (("--tmp", 1), ("--w", 1), ("--remove-leftovers", when), ("--remove-leftovers", "yesterday", "--tmp", 1),
                     ("--remove-leftovers", when, "--tmp", 0), ("--remove-leftovers", when, "--tmp", "x"),
                     ("--remove-leftovers", when, "--w", "x"), ("--remove-leftovers", when, "--w", "../1"),
                     ("--count-leftovers", "--remove-leftovers", when, "--tmp", 1), ("--count-leftovers", "--remove", "wt:x"),
                     ("--count-leftovers", "--out", self.base / "o.txt")):
            with self.subTest(argv=argv):
                self.assertEqual(self.go(*argv)[0], 2)
        self.assertFalse(self.note.exists())


if __name__ == "__main__":
    unittest.main()
