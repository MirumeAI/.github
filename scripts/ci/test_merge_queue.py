#!/usr/bin/env python3
"""merge の列の道具（`merge_queue.py`。 #606）の試験。

一時の dir に、 origin（bare）・clone・Pull Request ごとの作業ツリーを git で作り、 `gh` は差し替える（`pr view` だけを
答え〔`--jq .<欄>` はその欄の値だけ〕、 head は origin の作業 Branch から読む。 ほかの子の命令は書き込みとして記録して落とす）。
正本の検査と門の記録の道具の `gate` は、 道具の関数を差し替えて呼ばれ方を見る（本物の検査は流さない。 差し替えた `gate` も、
Pull Request の読みと merge の命令は門の記録の道具の本物の `Ctx`・`merge_command` で作る）。 merge の後の記録の文は、 門の
記録の道具の本物の `cmd_merged` で作る。

照らすこと: 列の順（人の判断の日時の古い順・人の判断の要らない物は後・正本の検査が読む物を変える .github の Pull Request は
最後）・列に入れない理由・main の取り込みは確かめた head に 1 回だけで、 作業 Branch へ force でなく push する・2 回目の取り込みで
止まる・衝突で止まりその Pull Request だけ外れて次へ進む・検査の FAIL で止まり流し直さない・投稿と merge をしない（gh は
`pr view` だけ）・顧客 Repository の列は知らせの引数が無ければ門の記録の文の前で待ち、 名前を出さない・錠・用意した文の後の
merge で次へ進む・取りやめ・流している列を黙って作り直さない・.github の正本の検査が読む物の Pull Request はほかの列を待つ・
列の JSON の束の置き場（#665）を検査に `--wheelhouse` で渡し、 置き場の道を出力・外す理由・門の記録の道具に渡す物に出さない・
名前を伏せる Repository の列に、 門の記録の投稿の命令と merge の後の記録の投稿の命令を、 名前を含まない形（門の記録の道具と
同じ関数）で書き、 命令が head を照らして投稿する（#693）・merge の後の記録の文を用意できなくても列は進む。
"""
from __future__ import annotations

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す物に書く
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import merge_queue as mq  # noqa: E402

#: 差し替える前の検査の道具の流し方（`Base` は `run_rv` を差し替えるので、 命令の試験はこれを呼ぶ）
REAL_RUN_RV = mq.run_rv

FAKE_GH = r'''
import json, os, subprocess, sys
db = json.load(open(os.environ["FAKE_GH_DB"], encoding="utf-8"))
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
a = sys.argv[1:]
if a[:2] != ["pr", "view"]:
    sys.exit(1)
pr = db["prs"].get(a[2])
if pr is None:
    sys.exit(1)
head = subprocess.run(["git", "--git-dir", db["origin"], "rev-parse", "refs/heads/" + pr["branch"]],
                      capture_output=True, text=True).stdout.strip()
out = {"url": "https://github.com/%s/pull/%s" % (pr["slug"], a[2]), "state": pr.get("state", "OPEN"),
       "headRefOid": pr.get("head") or head, "headRefName": pr["branch"],
       "baseRefName": pr.get("base", "main"), "isCrossRepository": pr.get("cross", False),
       "mergeCommit": pr.get("mergeCommit")}
print(out[a[a.index("--jq") + 1][1:]] if "--jq" in a else json.dumps(out))
'''

DOCS = "MirumeAI/development-docs"
DOT = "MirumeAI/.github"
CASE = "MirumeAI/case-x"            # 名前を出さない Repository（KNOWN に無い。 架空の名前）
#: 名前を伏せる命令の試験の Repository（KNOWN に無い。 架空の名前）と、 その名前の語（一時の dir の道に偶然には入らない字）
MASK, WORD = "MirumeAI/customer-qzvkwj", "qzvkwj"
#: 差し替えた gate が merge の命令に渡す、 正本の固定の印の照らし（門の時の印の blob。 架空の値）
PIN_STATE = {"pinned": True, "blob": "0" * 40, "main": "1" * 40}
OK = {"result": "PASS", "blocker": 0, "major": 0, "in_pr": 0}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)])
        gcfg = self.tmp / "gitconfig"
        gcfg.write_text("", encoding="utf-8")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        gh.chmod(0o755)
        self.db_path, self.gh_log = self.tmp / "gh.json", self.tmp / "gh.log"
        self.qbase = self.tmp / "mq"
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "FAKE_GH_DB": str(self.db_path),
               "FAKE_GH_LOG": str(self.gh_log), "GIT_CONFIG_GLOBAL": str(gcfg), "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.invalid", mq.DIR_ENV: str(self.qbase)}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.origin = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.clone = self.tmp / "clone"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))
        self.write(self.clone, "a.txt", "a\n")
        self.write(self.clone, "README.md", "r\n")
        self.git(self.clone, "add", "-A")
        self.git(self.clone, "commit", "-q", "-m", "init")
        self.git(self.clone, "push", "-q", "origin", "HEAD:refs/heads/main")
        self.git(self.clone, "fetch", "-q", "origin")
        self.prs = {}
        self.rv_calls, self.gate_calls, self.rv_houses = [], [], []
        self.rv_rc = 0
        self.patch(mq, "run_rv", self.fake_rv)
        self.patch(mq.G, "cmd_gate", self.fake_gate)

    # ---- 手伝い
    def patch(self, obj, name, value) -> None:
        p = mock.patch.object(obj, name, value)
        p.start()
        self.addCleanup(p.stop)

    def git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
        if r.returncode != 0:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r.stdout.strip()

    @staticmethod
    def write(root: Path, rel: str, text: str) -> None:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")

    def save_db(self) -> None:
        self.db_path.write_text(json.dumps({"origin": str(self.origin), "prs": self.prs}), encoding="utf-8")

    def make_pr(self, n: int, slug: str = DOCS, files: "dict | None" = None,
                wt: "Path | None" = None) -> "tuple[Path, str]":
        """作業 Branch と作業ツリー（既定は一時の dir の直下）を作り、 push して Pull Request にする。 (作業ツリー, head)。"""
        branch = f"feature/{n}-x"
        wt = wt or self.tmp / f"wt{n}"
        wt.parent.mkdir(parents=True, exist_ok=True)
        self.git(self.clone, "worktree", "add", "-q", "-b", branch, str(wt), "origin/main")
        for rel, text in (files or {f"f{n}.txt": f"{n}\n"}).items():
            self.write(wt, rel, text)
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", f"pr {n}")
        self.git(wt, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        self.prs[str(n)] = {"slug": slug, "branch": branch}
        self.save_db()
        return wt, self.git(wt, "rev-parse", "HEAD")

    def advance_main(self, rel: str = "main.txt", text: str = "m\n") -> str:
        self.git(self.clone, "checkout", "-q", "main")
        self.git(self.clone, "pull", "-q", "--ff-only", "origin", "main")
        self.write(self.clone, rel, text)
        self.git(self.clone, "add", "-A")
        self.git(self.clone, "commit", "-q", "-m", "main")
        self.git(self.clone, "push", "-q", "origin", "HEAD:refs/heads/main")
        return self.git(self.clone, "rev-parse", "HEAD")

    def record(self, n: int, head: "str | None" = None, at: str = "2026-12-23 16:20 JST", **kw) -> str:
        """門の記録の JSON（人の判断が要る形。 head を名指し）。 head が None なら人の判断が要らない形。"""
        if head is None:
            rec = {"reviews": "not_requested",
                   "human_required": {"applies": False, "reason": "文書だけ", "readings": {"author": False}}}
        else:
            rec = {"reviews": "not_requested",
                   "human_required": {"applies": True, "reason": "守りの境", "readings": {"author": True},
                                      "adjudication": {"words": f"#{n} の head {head} を merge してよいです", "at": at}}}
        rec.update(kw)
        path = self.tmp / f"record{n}.json"
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def queue(self, items: list) -> str:
        path = self.tmp / "queue.json"
        path.write_text(json.dumps(items), encoding="utf-8")
        return str(path)

    def run_mq(self, *argv: str) -> "tuple[int, str]":
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = mq.main(list(argv))
        return rc, out.getvalue() + err.getvalue()

    def fake_rv(self, wt: Path, head: str, log: Path, wheelhouse: "str | None" = None) -> int:
        self.rv_calls.append(head)
        self.rv_houses.append(wheelhouse)
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(f"fake rv {head}\n")
        return self.rv_rc

    def fake_gate(self, ns):
        """門の記録の道具の `gate` の代わり。 照らしはしないが、 Pull Request の読み（`Ctx`）と merge の命令
        （`merge_command`。 名前を伏せる Repository は名前を含まない形）は門の記録の道具の本物で作る。"""
        self.gate_calls.append(ns)
        ctx = mq.G.Ctx(ns.worktree, ns.pr, "state,headRefOid,isDraft", ns.out)
        ctx.notes = []
        main = self.git(Path(ns.worktree), "rev-parse", "origin/main")
        return (ctx, f"## Merge の門の記録\n- merge する head: `{head_of(ns.worktree)}`\n",
                mq.G.merge_command(ctx, main, PIN_STATE))

    def state(self, slug: str = DOCS) -> dict:
        return json.loads((mq.queue_dir(slug, create=False) / "state.json").read_text(encoding="utf-8"))

    def entry(self, n: int, slug: str = DOCS) -> dict:
        return next(x for x in self.state(slug)["entries"] if x["pr"] == n)

    def gh_calls(self) -> list:
        if not self.gh_log.exists():
            return []
        return [json.loads(ln) for ln in self.gh_log.read_text(encoding="utf-8").splitlines()]

    def origin_head(self, n: int) -> str:
        return self.git(self.tmp, "--git-dir", str(self.origin), "rev-parse", f"refs/heads/feature/{n}-x")


def head_of(wt: str) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True).stdout.strip()


class PlanTest(Base):
    def test_order_is_oldest_judgment_first_and_no_judgment_after(self) -> None:
        w1, h1 = self.make_pr(11)
        w2, h2 = self.make_pr(12)
        w3, _ = self.make_pr(13)
        q = self.queue([
            {"pr": 13, "worktree": str(w3), "record": self.record(13)},
            {"pr": 11, "worktree": str(w1), "record": self.record(11, h1, "2026-12-23 16:20 JST ごろ")},
            {"pr": 12, "worktree": str(w2), "record": self.record(12, h2, "2026-12-22 09:05 JST")},
        ])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        self.assertEqual([x["pr"] for x in self.state()["entries"]], [12, 11, 13])
        self.assertIn("1. #12 待つ", out)
        self.assertEqual(self.gh_calls() and {tuple(c[:2]) for c in self.gh_calls()}, {("pr", "view")})

    def test_github_pr_that_changes_what_the_check_reads_goes_last(self) -> None:
        w1, h1 = self.make_pr(21, DOT, {"scripts/ci/run_required_verification.py": "x\n"})
        w2, h2 = self.make_pr(22, DOT, {"README.md": "changed\n"})
        q = self.queue([
            {"pr": 21, "worktree": str(w1), "record": self.record(21, h1, "2026-12-20 08:00 JST")},
            {"pr": 22, "worktree": str(w2), "record": self.record(22, h2, "2026-12-23 08:00 JST")},
        ])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        st = self.state(DOT)
        self.assertEqual([x["pr"] for x in st["entries"]], [22, 21])
        self.assertTrue(self.entry(21, DOT)["reads_canon"])
        self.assertFalse(self.entry(22, DOT)["reads_canon"])

    def test_prs_that_cannot_enter_are_left_out_with_the_reason(self) -> None:
        w1, h1 = self.make_pr(31)
        w2, h2 = self.make_pr(32)
        w3, h3 = self.make_pr(33)
        w4, h4 = self.make_pr(34)
        w5, h5 = self.make_pr(35)
        w6, h6 = self.make_pr(36)
        self.write(w5, "dirty.txt", "x\n")
        bad_round = [{"name": "1", "head": h1, "a": OK, "b": OK}]    # 別の Pull Request の head を見た
        q = self.queue([
            {"pr": 31, "worktree": str(w1), "record": self.record(31, h2)},               # 別の head を名指し
            {"pr": 32, "worktree": str(w2), "record": self.record(32, h2, "あした")},       # 日時を読めない
            {"pr": 33, "worktree": str(w3), "record": self.record(33, h3, reviews="requested", rounds=bad_round,
                                                                  human_required={"applies": False, "reason": "x",
                                                                                  "readings": {"a": False, "b": False}})},
            {"pr": 34, "worktree": str(w4), "record": self.record(34, h4, follow_up={"in_pr": ["直す"]})},
            {"pr": 35, "worktree": str(w5), "record": self.record(35, h5)},
            {"pr": 36, "worktree": str(w6), "record": self.record(36)},
        ])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        reasons = {x["pr"]: x["reason"] for x in self.state()["entries"] if x["status"] == mq.STOPPED}
        self.assertEqual(set(reasons), {31, 32, 33, 34, 35})
        self.assertIn("人の判断", reasons[31])
        self.assertIn("日時", reasons[32])
        self.assertIn("Reviewer A", reasons[33])
        self.assertIn("In-PR", reasons[34])
        self.assertIn("commit していない変更", reasons[35])
        self.assertEqual(self.entry(36)["status"], mq.PENDING)
        self.assertIn("列に入れなかった Pull Request", out)

    def test_impossible_or_future_judgment_times_are_left_out(self) -> None:
        # 人の判断の日時は、 門の記録の道具の記録の読み（`load_record`）が、 あり得る日時で今より先でないことを照らす
        # （#640。 前は列の道具の日時の読みが 2 月 30 日を通し、 先の日時を古い順の並びに入れた）
        w1, h1 = self.make_pr(37)
        w2, h2 = self.make_pr(38)
        w3, h3 = self.make_pr(39)
        q = self.queue([
            {"pr": 37, "worktree": str(w1), "record": self.record(37, h1, "2026-02-30 10:00 JST")},
            {"pr": 38, "worktree": str(w2), "record": self.record(38, h2, "9999-12-31 23:59 JST")},
            {"pr": 39, "worktree": str(w3), "record": self.record(39, h3, "2026-12-23 16:20 JST ごろ")},
        ])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        reasons = {x["pr"]: x["reason"] for x in self.state()["entries"] if x["status"] == mq.STOPPED}
        self.assertEqual(set(reasons), {37, 38})
        self.assertIn("あり得ない日時", reasons[37])
        self.assertIn("5 分を超えて先", reasons[38])
        self.assertEqual(self.entry(39)["status"], mq.PENDING)

    def test_standing_approval_enters_and_guard_net_pull_requests_are_left_out(self) -> None:
        # 利用者の既定の承認（#661）: 値が固定と同じなら、 名指しの head なしに列に入り、 人の判断の要らない物と同じ順に
        # 並ぶ。 Pull Request の正味の差に守りの網のファイルがある物と、 固定と違う値は外す（道は出さない）
        standing = {"applies": True, "reason": "守りの境", "readings": {"author": True}, "standing": dict(mq.G.STANDING)}
        w1, h1 = self.make_pr(43, files={"scripts/ci/x.py": "x\n"})
        w2, _ = self.make_pr(44, files={".claude/settings.json": "{}\n"})
        w3, _ = self.make_pr(45)
        w4, h4 = self.make_pr(46)
        q = self.queue([
            {"pr": 43, "worktree": str(w1), "record": self.record(43, human_required=standing)},
            {"pr": 44, "worktree": str(w2), "record": self.record(44, human_required=standing)},
            {"pr": 45, "worktree": str(w3), "record": self.record(45, human_required={
                **standing, "standing": {**mq.G.STANDING, "words": "64-1-a"}})},
            {"pr": 46, "worktree": str(w4), "record": self.record(46, h4)},
        ])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        reasons = {x["pr"]: x["reason"] for x in self.state()["entries"] if x["status"] == mq.STOPPED}
        self.assertEqual(set(reasons), {44, 45})
        self.assertIn("既定の承認を断る守りの網のファイルがある", reasons[44])
        self.assertNotIn(".claude", reasons[44])
        self.assertIn("standing の words", reasons[45])
        self.assertEqual([x["pr"] for x in self.state()["entries"] if x["status"] == mq.PENDING], [46, 43])
        e = self.entry(43)
        self.assertEqual((e["standing"], e["at"], e["named"], e["checked_head"]), (True, None, None, h1))
        self.assertIn("人の判断 利用者の既定の承認", out)

    def test_one_queue_is_one_repository(self) -> None:
        w1, _ = self.make_pr(41)
        w2, _ = self.make_pr(42, DOT)
        q = self.queue([{"pr": 41, "worktree": str(w1), "record": self.record(41)},
                        {"pr": 42, "worktree": str(w2), "record": self.record(42)}])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 2)
        self.assertIn("1 つの列は 1 つの Repository", out)

    def test_a_running_queue_is_not_replaced_silently(self) -> None:
        w1, h1 = self.make_pr(51)
        q = self.queue([{"pr": 51, "worktree": str(w1), "record": self.record(51, h1)}])
        self.assertEqual(self.run_mq("plan", "--queue", q)[0], 0)
        self.assertEqual(self.run_mq("next", "--repo", DOCS)[0], 0)
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 2)
        self.assertIn("取り込みか検査に進んだ", out)
        self.assertEqual(self.run_mq("plan", "--queue", q, "--replace")[0], 0)

    def test_the_state_is_only_for_the_user(self) -> None:
        w1, h1 = self.make_pr(52)
        self.run_mq("plan", "--queue", self.queue([{"pr": 52, "worktree": str(w1), "record": self.record(52, h1)}]))
        qdir = mq.queue_dir(DOCS, create=False)
        self.assertEqual(os.stat(qdir).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(qdir / "state.json").st_mode & 0o777, 0o600)
        self.assertNotIn("development-docs", qdir.name)


class NextTest(Base):
    def plan(self, *items) -> None:
        rc, out = self.run_mq("plan", "--queue", self.queue(list(items)))
        self.assertEqual(rc, 0, out)

    def test_main_is_merged_once_into_the_checked_head_and_pushed_to_the_branch(self) -> None:
        w1, h1 = self.make_pr(61)
        self.plan({"pr": 61, "worktree": str(w1), "record": self.record(61, h1)})
        main = self.advance_main()
        runs = []
        real = mq._run

        def spy(args, cwd, env=None):
            runs.append(list(args))
            return real(args, cwd, env)

        with mock.patch.object(mq, "_run", spy):
            rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        new = self.origin_head(61)
        self.assertNotEqual(new, h1)
        self.assertEqual(mq.parents(w1, new), [h1, main])
        pushes = [a for a in runs if a[:2] == ["git", "push"]]
        self.assertEqual(len(pushes), 1)
        self.assertTrue(pushes[0][-1].endswith(":refs/heads/feature/61-x"), pushes[0])
        self.assertFalse({"-f", "--force", "--force-with-lease"} & set(pushes[0]))
        self.assertEqual(self.rv_calls, [new])
        self.assertEqual(len(self.gate_calls), 1)
        self.assertEqual(self.gate_calls[0].pr, 61)
        self.assertFalse(self.gate_calls[0].sync)
        e = self.entry(61)
        self.assertEqual((e["status"], e["queue_head"]), (mq.PREPARED, new))
        self.assertTrue(Path(e["gate"]).is_file() and Path(e["merge"]).is_file())
        self.assertEqual(os.stat(e["merge"]).st_mode & 0o777, 0o600)
        # 投稿と merge をしない（gh は pr view だけ）
        self.assertEqual({tuple(c[:2]) for c in self.gh_calls()}, {("pr", "view")})

    def test_no_merge_when_the_head_already_has_main(self) -> None:
        w1, h1 = self.make_pr(62)
        self.plan({"pr": 62, "worktree": str(w1), "record": self.record(62, h1)})
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.origin_head(62), h1)
        self.assertEqual(self.rv_calls, [h1])

    def test_a_second_merge_after_the_checked_head_stops(self) -> None:
        w1, h1 = self.make_pr(63)
        self.advance_main("m1.txt")
        self.git(w1, "fetch", "-q", "origin")
        self.git(w1, "merge", "-q", "--no-ff", "--no-edit", "origin/main")
        self.git(w1, "push", "-q", "origin", "HEAD:refs/heads/feature/63-x")
        merged = self.git(w1, "rev-parse", "HEAD")
        # 人は取り込む前の head を名指しした（取り込みだけの head の変化で引き継ぐ形）
        self.plan({"pr": 63, "worktree": str(w1), "record": self.record(63, h1)})
        self.assertEqual(self.entry(63)["checked_head"], h1)
        self.advance_main("m2.txt")
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        e = self.entry(63)
        self.assertEqual(e["status"], mq.STOPPED)
        self.assertIn("2 回目の取り込み", e["reason"])
        self.assertEqual(self.origin_head(63), merged)
        self.assertEqual(self.rv_calls, [])

    def test_the_merged_head_needs_no_second_merge_when_main_did_not_move(self) -> None:
        w1, h1 = self.make_pr(64)
        self.advance_main("m1.txt")
        self.git(w1, "fetch", "-q", "origin")
        self.git(w1, "merge", "-q", "--no-ff", "--no-edit", "origin/main")
        self.git(w1, "push", "-q", "origin", "HEAD:refs/heads/feature/64-x")
        merged = self.git(w1, "rev-parse", "HEAD")
        self.plan({"pr": 64, "worktree": str(w1), "record": self.record(64, h1)})
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.rv_calls, [merged])

    def test_a_conflict_stops_only_that_pr_and_the_queue_goes_on(self) -> None:
        w1, h1 = self.make_pr(65, files={"a.txt": "pr\n"})
        w2, h2 = self.make_pr(66)
        self.plan({"pr": 65, "worktree": str(w1), "record": self.record(65, h1, "2026-12-22 08:00 JST")},
                  {"pr": 66, "worktree": str(w2), "record": self.record(66, h2, "2026-12-22 09:00 JST")})
        main = self.advance_main("a.txt", "main\n")
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        e1, e2 = self.entry(65), self.entry(66)
        self.assertEqual(e1["status"], mq.STOPPED)
        self.assertIn("衝突", e1["reason"])
        self.assertEqual(self.origin_head(65), h1)
        self.assertEqual(self.git(w1, "rev-parse", "HEAD"), h1)
        self.assertEqual(self.git(w1, "status", "--porcelain"), "")
        self.assertEqual(e2["status"], mq.PREPARED)
        self.assertEqual(mq.parents(w2, e2["queue_head"]), [h2, main])

    def test_a_failed_check_stops_and_is_not_run_again(self) -> None:
        w1, h1 = self.make_pr(67)
        w2, h2 = self.make_pr(68)
        self.plan({"pr": 67, "worktree": str(w1), "record": self.record(67, h1, "2026-12-22 08:00 JST")},
                  {"pr": 68, "worktree": str(w2), "record": self.record(68, h2, "2026-12-22 09:00 JST")})
        self.rv_rc = 1
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.rv_calls, [h1, h2])            # 67 を 1 回だけ流し、 68 へ進んだ
        self.assertIn("揺らぎの流し直しを道具はしない", self.entry(67)["reason"])
        self.assertEqual(self.gate_calls, [])

    def test_when_the_gate_tool_stops_the_pr_is_left_out(self) -> None:
        w1, h1 = self.make_pr(69)
        self.plan({"pr": 69, "worktree": str(w1), "record": self.record(69, h1)})

        def stop(ns):
            raise mq.G.Stop("引き継ぎの照らしが外れた")

        with mock.patch.object(mq.G, "cmd_gate", stop):
            rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        self.assertIn("引き継ぎの照らしが外れた", self.entry(69)["reason"])

    def test_after_the_prepared_pr_is_merged_the_next_one_goes(self) -> None:
        w1, h1 = self.make_pr(71)
        w2, h2 = self.make_pr(72)
        self.plan({"pr": 71, "worktree": str(w1), "record": self.record(71, h1, "2026-12-22 08:00 JST")},
                  {"pr": 72, "worktree": str(w2), "record": self.record(72, h2, "2026-12-22 09:00 JST")})
        self.assertEqual(self.run_mq("next", "--repo", DOCS)[0], 0)
        self.assertEqual(self.entry(72)["status"], mq.PENDING)
        # まだ merge していなければ待つ（道具は merge しない）
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 3, out)
        self.assertEqual(len(self.gate_calls), 1)
        # Agent が merge した（main が進む）
        main = self.advance_main("m71.txt")
        self.prs["71"].update(state="MERGED", mergeCommit={"oid": main})
        self.save_db()
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.entry(71)["status"], mq.MERGED)
        e2 = self.entry(72)
        self.assertEqual(e2["status"], mq.PREPARED)
        self.assertEqual(mq.parents(w2, e2["queue_head"]), [h2, main])
        self.assertEqual({tuple(c[:2]) for c in self.gh_calls()}, {("pr", "view")})

    def test_a_head_changed_outside_the_tool_is_left_out(self) -> None:
        w1, h1 = self.make_pr(73)
        self.plan({"pr": 73, "worktree": str(w1), "record": self.record(73, h1)})
        self.write(w1, "more.txt", "x\n")
        self.git(w1, "add", "-A")
        self.git(w1, "commit", "-q", "-m", "more")
        self.git(w1, "push", "-q", "origin", "HEAD:refs/heads/feature/73-x")
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        self.assertIn("道具の外で head が変わった", self.entry(73)["reason"])

    def test_a_pr_from_main_is_never_pushed(self) -> None:
        self.assertIsNotNone(mq.pr_problem({"state": "OPEN", "baseRefName": "main", "headRefName": "main"}))
        x = {"checked_head": "h", "branch": "main"}
        with self.assertRaises(mq.EntryStop):
            with mock.patch.object(mq, "_run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="")), \
                    mock.patch.object(mq, "_git", lambda *a: "n"), mock.patch.object(mq, "parents", lambda *a: ["h", "m"]):
                mq.take_main(x, Path("."), "h", "m")

    def test_drop_leaves_the_pr_out(self) -> None:
        w1, h1 = self.make_pr(74)
        self.plan({"pr": 74, "worktree": str(w1), "record": self.record(74, h1)})
        rc, out = self.run_mq("drop", "--repo", DOCS, "--pr", "74", "--reason", "今日は merge しない")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.entry(74)["status"], mq.DROPPED)
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual((rc, self.rv_calls), (0, []))
        self.assertIn("列は終わりました", out)

    def test_the_lock_keeps_one_queue_per_repository(self) -> None:
        w1, h1 = self.make_pr(75)
        self.plan({"pr": 75, "worktree": str(w1), "record": self.record(75, h1)})
        with mq.Lock(mq.queue_dir(DOCS, create=False)):
            rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 2)
        self.assertIn("ほかの process で流れています", out)
        self.assertEqual(self.rv_calls, [])

    def test_github_pr_that_changes_what_the_check_reads_waits_for_other_queues(self) -> None:
        w1, h1 = self.make_pr(76)
        self.plan({"pr": 76, "worktree": str(w1), "record": self.record(76, h1)})       # ほかの列（待つ）
        w2, h2 = self.make_pr(77, DOT, {"scripts/ci/basic_checks.py": "x\n"})
        self.plan({"pr": 77, "worktree": str(w2), "record": self.record(77, h2)})
        rc, out = self.run_mq("next", "--repo", DOT)
        self.assertEqual(rc, 3, out)
        self.assertIn("ほかの Repository の列の後", out)
        self.assertEqual(self.rv_calls, [])
        self.run_mq("drop", "--repo", DOCS, "--pr", "76", "--reason", "x")
        self.assertEqual(self.run_mq("next", "--repo", DOT)[0], 0)
        self.assertEqual(self.rv_calls, [h2])


class CustomerTest(Base):
    def test_customer_queue_waits_for_the_notice_and_hides_the_name(self) -> None:
        w1, h1 = self.make_pr(81, CASE)
        q = self.queue([{"pr": 81, "worktree": str(w1), "record": self.record(81, h1)}])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 2)
        self.assertIn("--out", out)
        report = self.tmp / "plan.txt"
        rc, out = self.run_mq("plan", "--queue", q, "--out", str(report))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("case-x", out)
        self.assertEqual(os.stat(report).st_mode & 0o777, 0o600)
        self.advance_main()
        rc, out = self.run_mq("next", "--repo", CASE)
        self.assertEqual(rc, 3, out)
        self.assertIn("案件のセッションへ知らせて", out)
        self.assertEqual(self.entry(81, CASE)["status"], mq.VERIFIED)
        self.assertEqual(self.gate_calls, [])
        self.assertEqual(len(self.rv_calls), 1)
        rc, out = self.run_mq("next", "--repo", CASE, "--notified")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.rv_calls), 1)                 # 検査は流し直さない
        self.assertEqual(len(self.gate_calls), 1)
        self.assertEqual(self.entry(81, CASE)["status"], mq.PREPARED)
        self.assertNotIn("case-x", out)


class MaskedCommandTest(Base):
    """名前を伏せる Repository の列の投稿の命令（#693）。 門の記録の道具と同じ関数（`gate_record.post_command`）で、 名前を
    含まない形（作業ツリーに cd し、 -R を書かず、 Pull Request の head を照らしてから投稿し、 出力を捨てる）に書く。"""

    def plan_and_prepare(self, n: int, wt: "Path | None" = None) -> "tuple[Path, str, dict]":
        w, h = self.make_pr(n, MASK, wt=wt)
        report = self.tmp / f"plan{n}.txt"
        rc, out = self.run_mq("plan", "--queue", self.queue([{"pr": n, "worktree": str(w), "record": self.record(n, h)}]),
                              "--out", str(report))
        self.assertEqual(rc, 0, out)
        self.advance_main(f"m{n}.txt")                  # 取り込みで head が変わる（投稿の命令は新しい head を照らす）
        rc, out = self.run_mq("next", "--repo", MASK, "--notified")
        self.assertEqual(rc, 0, out)
        return w, out, self.entry(n, MASK)

    def command(self, path: str) -> str:
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        text = Path(path).read_text(encoding="utf-8")
        self.assertEqual(text.count("\n"), 1, text)
        return text.rstrip("\n")

    def comments(self) -> list:
        return [c for c in self.gh_calls() if c[:2] == ["pr", "comment"]]

    def run_command(self, cmd: str) -> None:
        """出た命令を、 出た文字のまま bash で流す（流す場所は一時の dir。 作業ツリーへは命令の cd で入る）。 gh は差し替えた
        物だけ（本物の gh に届かないことを先に照らす）。"""
        self.assertEqual(shutil.which("gh"), str(self.bin / "gh"))
        subprocess.run(["bash", "-c", cmd], cwd=self.tmp, capture_output=True, text=True)

    def assert_nameless(self, *texts: str) -> None:
        for text in texts:
            self.assertNotIn(WORD, text.casefold())
            self.assertNotIn(MASK.casefold(), text.casefold())
            self.assertNotIn(" -R ", text)

    def test_the_post_commands_name_no_repository_and_pin_the_head(self) -> None:
        w, out, e = self.plan_and_prepare(101)
        head = e["queue_head"]
        self.assertNotEqual(head, e["plan_head"])
        self.assertEqual(e["status"], mq.PREPARED)
        post = self.command(e["post"])
        merge = self.command(e["merge"])
        here = f"cd {shlex.quote(str(w))} && "
        self.assertTrue(post.startswith(here), post)
        self.assertIn(f'gh pr view 101 --json headRefOid --jq .headRefOid 2>/dev/null)" = "{head}" ]', post)
        self.assertTrue(post.endswith(f" && gh pr comment 101 --body-file {shlex.quote(e['gate'])} > /dev/null 2>&1"),
                        post)
        # merge の命令は門の記録の道具が作った名前を含まない形のまま書く
        self.assertTrue(merge.startswith(here), merge)
        self.assertIn(f"--match-head-commit {head}", merge)
        self.assertIn("投稿の命令", out)
        self.assertIn("作業ツリーに cd して流す", out)
        self.assertIn(e["post"], out)
        self.assert_nameless(post, merge, out)
        # 出た命令を流すと、 この Pull Request に門の記録の文を投稿する。 head が違えば投稿しない
        self.prs["101"]["head"] = "f" * 40
        self.save_db()
        self.run_command(post)
        self.assertEqual(self.comments(), [])
        del self.prs["101"]["head"]
        self.save_db()
        self.run_command(post)
        self.assertEqual(self.comments(), [["pr", "comment", "101", "--body-file", e["gate"]]])
        # merge の前に流すと待ち、 用意した命令のファイルを出す
        rc, out = self.run_mq("next", "--repo", MASK, "--notified")
        self.assertEqual(rc, 3, out)
        self.assertIn(f"{e['gate']}・{e['post']}・{e['merge']}", out)
        self.assert_nameless(out)
        # merge の後の記録の文と、 その投稿の命令（固定した head を照らす）
        main = self.advance_main("m101-merged.txt")
        self.prs["101"].update(state="MERGED", mergeCommit={"oid": main})
        self.save_db()
        rc, out = self.run_mq("next", "--repo", MASK, "--notified")
        self.assertEqual(rc, 0, out)
        e = self.entry(101, MASK)
        self.assertEqual(e["status"], mq.MERGED)
        self.assertIsNotNone(e["merged_record"], out)
        self.assertIn(f"merge commit `{main}`、固定した head `{head}`", Path(e["merged_record"]).read_text(encoding="utf-8"))
        after = self.command(e["merged_post"])
        self.assertTrue(after.startswith(here), after)
        self.assertIn(f'--jq .headRefOid 2>/dev/null)" = "{head}" ]', after)
        self.assertTrue(after.endswith(f" && gh pr comment 101 --body-file {shlex.quote(e['merged_record'])} "
                                       "> /dev/null 2>&1"), after)
        self.assertIn(e["merged_post"], out)
        self.assert_nameless(after, out)
        self.run_command(after)
        self.assertEqual(self.comments()[-1], ["pr", "comment", "101", "--body-file", e["merged_record"]])
        status = self.tmp / "status.txt"
        self.assertEqual(self.run_mq("status", "--repo", MASK, "--out", str(status))[0], 0)
        text = status.read_text(encoding="utf-8")
        self.assertIn(f"merge の後の記録の投稿の命令（名前を含まない）: {e['merged_post']}", text)
        self.assert_nameless(text)

    def test_a_worktree_path_with_a_word_of_the_name_is_not_written(self) -> None:
        w, out, e = self.plan_and_prepare(102, self.tmp / f"{WORD.upper()}-work" / "wt102")
        post = self.command(e["post"])
        self.assertTrue(post.startswith("[ "), post)
        self.assertNotIn(str(w), post)
        self.assertIn("道を出しません", out)
        self.assert_nameless(post, self.command(e["merge"]), out)

    def test_repositories_that_are_not_masked_get_no_post_command(self) -> None:
        w1, h1 = self.make_pr(103)
        rc, out = self.run_mq("plan", "--queue", self.queue([{"pr": 103, "worktree": str(w1), "record": self.record(103, h1)}]))
        self.assertEqual(rc, 0, out)
        self.advance_main("m103-before.txt")             # 取り込みで head が変わる（merge の後の記録は用意した head）
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        e = self.entry(103)
        head = e["queue_head"]
        self.assertNotEqual(head, h1)
        self.assertIsNone(e["post"])
        self.assertFalse((mq.queue_dir(DOCS, create=False) / "gate-103.post").exists())
        self.assertNotIn("投稿の命令", out)
        main = self.advance_main("m103.txt")
        self.prs["103"].update(state="MERGED", mergeCommit={"oid": main})
        self.save_db()
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 0, out)
        e = self.entry(103)
        self.assertIsNotNone(e["merged_record"], out)
        self.assertIn(f"merge commit `{main}`、固定した head `{head}`", Path(e["merged_record"]).read_text(encoding="utf-8"))
        self.assertIn(e["merged_record"], out)
        self.assertIsNone(e["merged_post"])
        self.assertFalse((mq.queue_dir(DOCS, create=False) / "merged-103.post").exists())

    def test_when_the_merged_record_cannot_be_made_the_queue_goes_on(self) -> None:
        w1, h1 = self.make_pr(104, MASK)
        w2, h2 = self.make_pr(105, MASK)
        report = self.tmp / "plan.txt"
        rc, out = self.run_mq("plan", "--queue", self.queue([
            {"pr": 104, "worktree": str(w1), "record": self.record(104, h1, "2026-12-22 08:00 JST")},
            {"pr": 105, "worktree": str(w2), "record": self.record(105, h2, "2026-12-22 09:00 JST")}]), "--out", str(report))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.run_mq("next", "--repo", MASK, "--notified")[0], 0)
        # merge commit を読めない（門の記録の道具の merged が止まる）
        self.advance_main("m104.txt")
        self.prs["104"].update(state="MERGED", mergeCommit=None)
        self.save_db()
        rc, out = self.run_mq("next", "--repo", MASK, "--notified")
        self.assertEqual(rc, 0, out)
        self.assertIn("merge の後の記録の文を用意できませんでした", out)
        e1, e2 = self.entry(104, MASK), self.entry(105, MASK)
        self.assertEqual((e1["status"], e1["merged_record"], e1["merged_post"]), (mq.MERGED, None, None))
        self.assertEqual(e2["status"], mq.PREPARED)
        self.assert_nameless(out)


class WheelhouseTest(Base):
    """列の JSON の束の置き場（#665。 #648 の決定 58-1-a・58-6-a）。 置き場の道には案件のフォルダの名前が入るので、 列の状態の
    ほか、 出力・外す理由・門の記録の道具に渡す物に出さない（試験の置き場の名前に、 出たら分かる字を入れる）。"""

    SECRET = "case-folder-zz9"

    def house(self) -> str:
        d = self.tmp / self.SECRET / "wheelhouse"
        d.mkdir(parents=True)
        return str(d)

    def test_the_queue_passes_the_wheelhouse_and_never_shows_it(self) -> None:
        house = self.house()
        w1, h1 = self.make_pr(91, CASE)
        w2, h2 = self.make_pr(92, CASE)
        report = self.tmp / "plan.txt"
        q = self.queue([
            {"pr": 91, "worktree": str(w1), "record": self.record(91, h1, "2026-12-22 08:00 JST"),
             "wheelhouse": str(Path(house).parent / "." / "wheelhouse")},
            {"pr": 92, "worktree": str(w2), "record": self.record(92, h2, "2026-12-22 09:00 JST")},
        ])
        rc, out = self.run_mq("plan", "--queue", q, "--out", str(report))
        self.assertEqual(rc, 0, out)
        texts = [out, report.read_text(encoding="utf-8")]
        self.assertIn("束の置き場を --wheelhouse で渡す", texts[1])
        self.assertEqual(self.entry(91, CASE)["wheelhouse"], house)           # 状態には絶対の道で書く
        self.assertIsNone(self.entry(92, CASE)["wheelhouse"])
        main = self.advance_main()
        rc, out = self.run_mq("next", "--repo", CASE, "--notified")
        self.assertEqual(rc, 0, out)
        texts.append(out)
        self.assertIn("束の置き場を --wheelhouse で渡します", out)
        self.assertEqual(self.rv_houses, [house])                            # 列の JSON の置き場を渡した
        e1 = self.entry(91, CASE)
        self.assertEqual(e1["status"], mq.PREPARED)
        for path in (e1["gate"], e1["merge"]):
            texts.append(Path(path).read_text(encoding="utf-8"))
        texts.append(repr(vars(self.gate_calls[0])))                      # 門の記録の道具に置き場を渡さない
        status = self.tmp / "status.txt"
        rc, out = self.run_mq("status", "--repo", CASE, "--out", str(status))
        self.assertEqual(rc, 0, out)
        texts += [out, status.read_text(encoding="utf-8")]
        # 置き場の無い Pull Request は、 今までどおり --wheelhouse を渡さない
        self.prs["91"].update(state="MERGED", mergeCommit={"oid": main})
        self.save_db()
        rc, out = self.run_mq("next", "--repo", CASE, "--notified")
        self.assertEqual(rc, 0, out)
        texts.append(out)
        self.assertEqual(self.rv_houses, [house, None])
        self.assertNotIn("束の置き場を --wheelhouse で渡します", out)
        for text in texts:
            self.assertNotIn(self.SECRET, text)
            self.assertNotIn("case-x", text)

    def test_a_wheelhouse_that_is_not_a_dir_leaves_the_pr_out(self) -> None:
        house = self.house()
        missing = str(self.tmp / self.SECRET / "none")
        w1, h1 = self.make_pr(93)
        w2, h2 = self.make_pr(94)
        q = self.queue([{"pr": 93, "worktree": str(w1), "record": self.record(93, h1, "2026-12-22 08:00 JST"),
                         "wheelhouse": missing},
                        {"pr": 94, "worktree": str(w2), "record": self.record(94, h2, "2026-12-22 09:00 JST"),
                         "wheelhouse": house}])
        rc, out = self.run_mq("plan", "--queue", q)
        self.assertEqual(rc, 0, out)
        e1 = self.entry(93)
        self.assertEqual(e1["status"], mq.STOPPED)
        self.assertIn("dir でない", e1["reason"])
        self.assertNotIn(self.SECRET, e1["reason"])
        self.assertNotIn(self.SECRET, out)
        # 列に入れた後に置き場が無くなったら、 検査を流さずにその Pull Request を外す
        os.rmdir(house)
        rc, out = self.run_mq("next", "--repo", DOCS)
        self.assertEqual(rc, 1, out)
        e2 = self.entry(94)
        self.assertEqual(e2["status"], mq.STOPPED)
        self.assertIn("dir でない", e2["reason"])
        self.assertNotIn(self.SECRET, e2["reason"] + out)
        self.assertEqual(self.rv_calls, [])

    def test_the_check_gets_the_wheelhouse_only_when_given(self) -> None:
        # 本物の run_rv の命令を、 引数を出すだけの偽の検査の道具で見る（本物の検査は流さない）
        fake = self.tmp / "fake_rv.py"
        fake.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
        house = self.house()
        head = "a" * 40
        for given, want in ((house, [str(self.clone), "--head", head, "--wheelhouse", house]),
                            (None, [str(self.clone), "--head", head])):
            with self.subTest(given=given):
                log = self.tmp / f"rv-{bool(given)}.log"
                with mock.patch.object(mq, "RV_TOOL", fake):
                    rc = REAL_RUN_RV(self.clone, head, log, given)
                self.assertEqual(rc, 0)
                self.assertEqual(json.loads(log.read_text(encoding="utf-8")), want)
                self.assertEqual(os.stat(log).st_mode & 0o777, 0o600)


class SmallTest(unittest.TestCase):
    def test_the_judgment_time_is_read_for_ordering(self) -> None:
        self.assertEqual(mq.parse_at("2026-12-23 16:20 JST ごろ"), "2026-12-23 16:20")
        self.assertEqual(mq.parse_at("2026-12-23T09:05"), "2026-12-23 09:05")
        self.assertIsNone(mq.parse_at("12/23 16:20"))
        self.assertIsNone(mq.parse_at("2026-13-23 16:20"))
        keys = [{"reads_canon": False, "at": None, "pr": 1}, {"reads_canon": True, "at": "2026-01-01 00:00", "pr": 2},
                {"reads_canon": False, "at": "2026-12-23 16:20", "pr": 3},
                {"reads_canon": False, "at": "2026-12-22 16:20", "pr": 4}]
        self.assertEqual([k["pr"] for k in sorted(keys, key=mq.order_key)], [4, 3, 1, 2])

    def test_the_tool_is_not_read_by_the_canonical_check(self) -> None:
        for rel in ("scripts/ci/merge_queue.py", "scripts/ci/test_merge_queue.py"):
            self.assertIn(rel, mq.G.CANON_NOT_READ)

    def test_the_tool_never_names_a_github_write(self) -> None:
        text = (HERE / "merge_queue.py").read_text(encoding="utf-8")
        for word in ('"merge", str', "pr merge", "pr comment", "pr ready", "--admin", "api\", \"-X", "--force"):
            self.assertNotIn(word, text.split('"""', 2)[2], word)


if __name__ == "__main__":
    unittest.main()
