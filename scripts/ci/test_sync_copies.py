#!/usr/bin/env python3
"""`sync_copies.py`（写しの同期の Pull Request をまとめて作る道具）のテスト。

守ること:
  ・`plan` は何も作らない（Issue・Branch・push・Pull Request が無い）
  ・`apply` は、 写しを正本とバイトで同じにし（`CLAUDE.md` と運用の現状の件数の
    行は直さない。 #406）、 作業 Branch にだけ push し、 Draft の Pull Request を作る。 main は
    変えない。 差が無い Repository には何も作らない
  ・`.ci-copy-allow` に書かれた写しは触らない。 正本の履歴に無い中身の写しは、
    `--overwrite-unknown` が無ければ置き換えずに止まる
  ・流し直しても、 Issue と Pull Request を二重に作らない。 Required Verification が
    落ちた Repository は Pull Request を作らずに止まり、 直して流し直すと続きから進む。
    main が進んだら取り込み、 検査を流し直して本文の記録の行を直す
  ・**顧客 Repository の名前を出力に出さない**（失敗したときの出力を含む）
  ・作業 Branch の形でない Branch には push しない。 正本の main に入っていない
    Pull Request からは同期しない。 Pull Request の雛形が変わったら止まる
  ・検査の作業の場所は、 状態の置き場と別の短い道（`--work-dir`）の下に作る。 PDM の試験と
    同じ形の Unix ソケットの道が上限を超える置き場なら、 `apply` は何かを作る前に止まる（#226）
  ・写しを書く前に止まる所を全部済ませ、 書く途中か commit までに止まったら、 その回に書いた物を作業ツリーと index
    から戻してから止まる。 流し直しは人の手なしで前へ進み、 人が書いた変更は今までどおり止めて戻さない（#624）

GitHub は、 手元の bare repository と、 gh の代わりの小さな道具でまねる。
"""
from __future__ import annotations

import contextlib
import fcntl
import importlib.util
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOL = HERE / "sync_copies.py"

_spec = importlib.util.spec_from_file_location("sync_copies", TOOL)
S = importlib.util.module_from_spec(_spec)
sys.modules["sync_copies"] = S                  # dataclass が自分の module を引くため
_spec.loader.exec_module(S)

#: 架空の顧客 Repository の名前（出力に出てはいけない）
SECRET = ("customer-alpha-part", "customer-beta-part")

FAKE_GH = r'''
import base64, json, os, sys
db_path = os.environ["FAKE_GH_DB"]
with open(db_path, encoding="utf-8") as f:
    db = json.load(f)
a = sys.argv[1:]


def opt(name):
    return a[a.index(name) + 1] if name in a else None


def save():
    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(db, f)


def body():
    with open(opt("--body-file"), encoding="utf-8") as f:
        return f.read()


db["calls"].append(a[:2])
if a[:2] == ["repo", "list"]:
    want = opt("--json").split(",")                 # 頼んだ欄だけを返す（gh と同じ。 #347）
    print(json.dumps([{k: r[k] for k in want if k in r} for r in db["repos"]]))
elif a[:2] == ["pr", "view"] and any(p["number"] == int(a[2]) for p in db["prs"].get(opt("-R") or "", [])):
    want = opt("--json").split(",")
    for p in db["prs"].get(opt("-R"), []):
        if p["number"] == int(a[2]):
            print(json.dumps({k: p.get(k) for k in want}))
elif a[:2] == ["pr", "view"]:
    print(json.dumps(db["source_pr"].get(a[2], {})))
elif a[0] == "api":
    with open(db["form"], "rb") as f:
        print(base64.b64encode(f.read()).decode())
elif a[:2] == ["issue", "list"]:
    print(json.dumps([{"number": n, "title": t} for n, t in db["issues"].get(opt("-R"), [])]))
elif a[:2] == ["issue", "create"]:
    repo = opt("-R")
    if repo in db["fail_issue"]:
        sys.stderr.write(f"HTTP 502: could not create issue in {repo}\n")
        save()
        sys.exit(1)
    n = db["next"]
    db["next"] += 1
    db["issues"].setdefault(repo, []).append([n, opt("--title")])
    db["issue_bodies"][f"{repo}#{n}"] = body()
    print(f"https://github.com/{repo}/issues/{n}")
elif a[:2] == ["pr", "list"]:
    repo = opt("-R")
    print(json.dumps([{"number": p["number"], "state": p["state"]}
                      for p in db["prs"].get(repo, []) if p["head"] == opt("--head")]))
elif a[:2] == ["pr", "create"]:
    repo = opt("-R")
    n = db["next"]
    db["next"] += 1
    db["prs"].setdefault(repo, []).append({
        "number": n, "state": "OPEN", "head": opt("--head"), "base": opt("--base"),
        "draft": "--draft" in a, "title": opt("--title"), "body": body()})
    print(f"https://github.com/{repo}/pull/{n}")
elif a[:2] == ["pr", "edit"]:
    for p in db["prs"][opt("-R")]:
        if p["number"] == int(a[2]):
            p["body"] = body()
else:
    sys.stderr.write("fake gh: unknown " + " ".join(a) + "\n")
    save()
    sys.exit(2)
save()
'''

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1"}


def git(*args, cwd=None) -> str:
    r = subprocess.run(["git", *map(str, args)], cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(map(str, args))}: {r.stderr}")
    return r.stdout.strip()


#: 正本の物のうち、 道具が中身を使うもの（Issue の本文を確かめる）。 本物の中身に版の印を足す。 写しでなくなっても
#: 正本の見本には置く（#405）
REAL = (".claude/scripts/issue-form.sh",)


def v(rel: str, ver: int) -> bytes:
    base = (ROOT / rel).read_bytes() if rel in REAL else b""
    return base + f"# {rel} の第 {ver} 版\n".encode()

#: 写しを持つ Repository の `.claude/settings.json` の見本（やめた写しを確認なしに流す許可の行を、 一覧の中ほどに持つ）
SETTINGS_TEXT = ('{\n  "permissions": {\n    "allow": [\n      "Bash(git status:*)",\n'
                 '      "Bash(bash scripts/ci/test_guard_main.sh:*)",\n      "Bash(gh auth status)"\n    ],\n'
                 '    "deny": []\n  },\n  "hooks": {}\n}\n')


#: 止められると後始末に時間のかかる検査の道具の代わり（#432）
FAKE_SLOW_RV = r'''
import os, signal, sys, time
work = sys.argv[sys.argv.index("--work") + 1]
os.mkdir(os.path.join(work, "job-01"))
def stop(sig, frame):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print("後始末" * 20000, flush=True)          # 管の大きさを超える出力も詰まらない
    time.sleep(1.0)
    os.rmdir(os.path.join(work, "job-01"))
    open(os.path.join(work, "cleaned"), "w").close()
    sys.exit(130)
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
open(os.path.join(work, "started"), "w").close()
time.sleep(60)
'''

#: 同期の道具の検査の流し方（default_rv）を、 別の process で流して止める
HARNESS = r'''
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("sync_copies", {tool!r})
S = importlib.util.module_from_spec(spec)
sys.modules["sync_copies"] = S
spec.loader.exec_module(S)
try:
    S.default_rv(Path(sys.argv[1]))(Path(sys.argv[2]), "0" * 40, Path(sys.argv[2]))
except KeyboardInterrupt:
    sys.exit(3)
sys.exit(4)
'''


class World:
    """正本・写しを持つ Repository・gh の代わりを、 一時の dir に作る。"""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.remotes = base / "remotes"
        self.remotes.mkdir()
        self.state = base / "state"
        self.work = base / "w"                  # 検査の作業の置き場（--work-dir）
        self.proc = base / "proc"               # process の一覧の代わり（空なら、 作業の場所を使う process は無い）
        self.proc.mkdir()
        self.next_pid = 4000
        self.bin = base / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        gh.chmod(0o755)
        self.rv_fail: set = set()
        self.rv_fail_rc_only: set = set()       # 記録の行らしい文は出たが、 終了コードが失敗
        self.form_ng_expected = False           # Issue Form の確かめで止まるのを試す（記録を出さない）
        self.rv_line: dict = {}                 # 名前 → 記録の行の差し替え（基準を含まない・道具が正本と違う）
        self.rv_ref: dict = {}                  # 名前 → 記録の行の正本の ref の差し替え（既定は「固定」。 #605）
        self.rv_calls: list = []
        self.rv_works: list = []                # 検査の道具に渡した作業の場所
        self.rv_wheelhouses: dict = {}          # 名前 → 検査の道具に渡した束の置き場（--wheelhouse。 #789）
        self.on_rv = None                       # 検査の間に起きること（push 先が変わるなど）
        self._canonical()
        self.db_path = base / "gh.json"
        self.db = {"repos": [], "source_pr": {"97": {"state": "MERGED", "mergeCommit": {"oid": self.canon_head}}},
                   "form": str(ROOT / ".github" / "ISSUE_TEMPLATE" / "feature.yml"),
                   "issues": {}, "issue_bodies": {}, "prs": {}, "fail_issue": [], "next": 100, "calls": []}
        self.add_repo(".github", {}, archived=False, make=False)
        self.save()

    # ---- 正本
    def _canonical(self) -> None:
        work = self.base / "canon-src"
        work.mkdir()
        git("init", "-q", "-b", "main", work)
        for rel in (".github/PULL_REQUEST_TEMPLATE.md",):
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, work / rel)
        for ver in (1, 2):
            # やめた写し（ガードの回帰テスト）も、 正本には置いたまま（正本の検査が流す。 #604）
            for rel in (*S.SHARED, *S.RETIRED, *(r for r in REAL if r not in S.SHARED)):
                (work / rel).parent.mkdir(parents=True, exist_ok=True)
                (work / rel).write_bytes(v(rel, ver))
            git("-C", work, "add", "-A")
            git("-C", work, "commit", "-q", "-m", f"第 {ver} 版")
        self._pin(work)
        bare = self.remotes / ".github.git"
        git("clone", "-q", "--bare", work, bare)
        self.canon = self.base / "canon"
        git("clone", "-q", bare, self.canon)
        self.canon_head = git("-C", self.canon, "rev-parse", "HEAD~1")         # 固定の印の commit（#605）

    @staticmethod
    def _pin(repo: Path) -> None:
        """正本の main の固定の印を、 今の HEAD に上げる commit を足す（#605。 写しは印の commit の中身に合わせる）。"""
        head = git("-C", repo, "rev-parse", "HEAD")
        pin = repo / "scripts" / "ci" / "CANONICAL_PIN"
        pin.parent.mkdir(parents=True, exist_ok=True)
        pin.write_text(f"{head}\n", encoding="utf-8")
        git("-C", repo, "add", "-A")
        git("-C", repo, "commit", "-q", "-m", "固定の印を上げる")

    def canon_commit(self, rel: str, data: bytes, msg: str = "正本を変える", pin: bool = True) -> None:
        """正本の main に commit し、 既定ではすぐに固定の印をその commit に上げる（pin=False なら印を上げない）。"""
        (self.canon / rel).write_bytes(data)
        git("-C", self.canon, "add", "-A")
        git("-C", self.canon, "commit", "-q", "-m", msg)
        if pin:
            self._pin(self.canon)
        git("-C", self.canon, "push", "-q", "origin", "HEAD:main")

    # ---- 写しを持つ Repository
    def add_repo(self, name: str, files: dict, archived=False, make=True, empty=None) -> None:
        entry = {"name": name, "isArchived": archived}
        if empty is not None:                       # GitHub の「空か」（#347）。 None は返さない形
            entry["isEmpty"] = empty
        self.db["repos"].append(entry)
        if not make:
            self.save()
            return
        if empty:                                   # 空の Repository: commit も Branch も無い remote
            git("init", "-q", "--bare", self.remotes / f"{name}.git")
            self.save()
            return
        work = self.base / f"src-{name}"
        work.mkdir()
        git("init", "-q", "-b", "main", work)
        for rel, data in files.items():
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            (work / rel).write_bytes(data)
        git("-C", work, "add", "-A")
        git("-C", work, "commit", "-q", "-m", "初め")
        git("clone", "-q", "--bare", work, self.remotes / f"{name}.git")
        self.save()

    def remote_show(self, name: str, ref: str, rel: str) -> bytes:
        r = subprocess.run(["git", "--git-dir", str(self.remotes / f"{name}.git"), "show", f"{ref}:{rel}"],
                           capture_output=True)
        return r.stdout if r.returncode == 0 else b""

    def remote_has(self, name: str, ref: str, rel: str) -> bool:
        r = subprocess.run(["git", "--git-dir", str(self.remotes / f"{name}.git"), "cat-file", "-e", f"{ref}:{rel}"],
                           capture_output=True)
        return r.returncode == 0

    def remote_changed(self, name: str, br: str) -> set:
        """main から作業 Branch までに変わった道。 -z で読む（日本語の道を引用の形にしない。 #393）。"""
        out = git("--git-dir", self.remotes / f"{name}.git", "diff", "-z", "--name-only", f"main...{br}")
        return {f for f in out.split("\0") if f}

    def remote_heads(self, name: str) -> dict:
        out = git("--git-dir", self.remotes / f"{name}.git", "for-each-ref", "--format=%(refname) %(objectname)",
                  "refs/heads")
        return dict(ln.split() for ln in out.splitlines())

    def push_main(self, name: str, rel: str, data: bytes) -> None:
        work = self.base / f"push-{name}"
        if not work.exists():
            git("clone", "-q", self.remotes / f"{name}.git", work)
        git("-C", work, "pull", "-q")
        (work / rel).write_bytes(data)
        git("-C", work, "add", "-A")
        git("-C", work, "commit", "-q", "-m", "main を進める")
        git("-C", work, "push", "-q", "origin", "HEAD:main")

    # ---- gh の代わりの記録
    def save(self) -> None:
        self.db_path.write_text(json.dumps(self.db), encoding="utf-8")

    def load(self) -> dict:
        self.db = json.loads(self.db_path.read_text(encoding="utf-8"))
        return self.db

    # ---- process の一覧の代わり（#432）
    def process(self, argv: list, cwd: "Path | None" = None) -> None:
        self.next_pid += 1
        d = self.proc / str(self.next_pid)
        d.mkdir()
        (d / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in argv))
        (d / "cwd").symlink_to(cwd or self.base)

    def clear_processes(self) -> None:
        shutil.rmtree(self.proc)
        self.proc.mkdir()

    # ---- 検査の代わり
    def rv(self, wt: Path, head: str, work: Path, wheelhouse=None):
        assert work.is_dir() and not any(work.iterdir()), "検査の道具には空の作業の置き場を渡す"
        assert work.parent == self.work, "検査の道具の作業の場所は、 --work-dir の直下（状態の置き場と別の短い道。 #226）"
        assert len(work.name) == S.RV_WORK_NAME_LEN, "作業の場所の名前は短く（ソケットの道の上限）"
        assert stat.S_IMODE(work.stat().st_mode) == 0o700, "作業の場所は本人だけが読める形"
        self.rv_works.append(work)
        url = git("-C", wt, "remote", "get-url", "origin")
        name = Path(url).name[:-len(".git")]
        self.rv_calls.append((name, head))
        self.rv_wheelhouses[name] = wheelhouse
        if self.on_rv:
            self.on_rv(wt)
        if name in self.rv_fail:
            return 1, f"結果: FAIL（{S.ORG}/{name} head {head[:12]}）\n"
        contains, tools = self.rv_line.get(name, ("はい", "正本と同じ"))
        ref = self.rv_ref.get(name, "固定")
        text = ("結果: PASS\n記録の行（PR に書く）:\n"
                f"{S.RECORD}（{S.ORG}/{name} head {head[:12]}・基準 origin/main 0123456789ab を含む: {contains}・"
                f"正本の道具 MirumeAI/.github {ref} 0123456789ab・道具 0123456789ab（{tools}）・"
                "試験 10 件・飛ばした試験 0 件・1 秒）\n")
        if wheelhouse is not None:
            # 検査の道具が束の置き場の道を出したとき、 同期の道具が記録に残さないかを試すため（#789）
            text = f"束の置き場 {wheelhouse}（{os.path.realpath(wheelhouse)}）\n" + text
        return (1 if name in self.rv_fail_rc_only else 0), text

    def wt(self, alias: str) -> Path:
        return self.state / "runs" / "github-97" / "wt" / alias

    def state_file(self) -> Path:
        return self.state / "runs" / "github-97" / "state.json"

    def main(self, *argv, real_limit: bool = False) -> "tuple[int, str]":
        self.save()
        out = io.StringIO()
        env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", FAKE_GH_DB=str(self.db_path),
                   **GIT_ENV)
        # 試験の一時の場所の道の長さは、 流す所（検査の job の一時の場所など）で変わる。 作業の置き場の道の長さの
        # 確かめは、 決めた道で照らす試験（SocketPathTest と real_limit）に任せ、 ほかの試験では上限を外す
        limit = contextlib.nullcontext() if real_limit else mock.patch.object(S, "SOCKET_PATH_MAX", 10 ** 6)
        with mock.patch.dict(os.environ, env, clear=True), limit, mock.patch.object(S, "PROC", str(self.proc)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = S.main([*argv, "--state-dir", str(self.state), "--work-dir", str(self.work),
                           "--canonical", str(self.canon)],
                          remote_base=str(self.remotes), rv=self.rv, sleep=lambda s: None)
        self.load()
        if "Issue Form に合いません" in out.getvalue() and not self.form_ng_expected:
            self.show_form_check_log()
        return code, out.getvalue()

    def show_form_check_log(self) -> None:
        """Issue Form の確かめで思わず止まったら、 その段の記録（終了コードと出力）を試験の流し手の
        標準エラーに出す（記録は試験の一時の dir と一緒に消えるので、 まれな揺れの回を後から読むため。
        #130）。 道具の出力（`out`）には足さない（名前を出さない確かめを汚さない）。"""
        lines = []
        for log in sorted(self.state.rglob("commands.log")):
            take = False
            for ln in log.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.startswith("$ "):
                    take = "issue-form.sh check" in ln
                if take:
                    lines.append(ln)
        print("\n--- Issue Form の確かめの記録（commands.log）---", *lines, sep="\n", file=sys.__stderr__)


def claude_md(count: int) -> bytes:
    return f"# CLAUDE.md\n\n挙動は `scripts/ci/test_guard_main.sh` が {count} ケースで検証している。\n".encode()


OPS_ROW = "| `guard-main.sh` の回帰テスト | {} ケース。正本の検査として手元で流す |\n"


#: 出どころを求められない写しの、 Reviewer に確かめてほしい点の項（#354）。 `{}` に写しの道の並び
UNKNOWN_GATE = ("・出どころを求められない写し（{}）は、 写す中身を入れた正本の Pull Request を挙げられず、 その門の記録を"
                "たどれないので、 同期の扱いに当たらず、 その中身で人の判断が要る変更の表に当てはめる（置き換える前の中身との"
                "差も説明できる）")


class SyncTest(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.w = World(Path(td.name))
        # 前の写しには、 やめた写し（ガードの回帰テスト）もある（#604）
        old = {rel: v(rel, 1) for rel in (*S.SHARED, *S.RETIRED)}
        new = {rel: v(rel, 2) for rel in S.SHARED}
        # development-docs: 前の正本の写しと、 前に直していた件数の行が 2 か所（運用の現状は BOM つき。 #406 で直さない）
        self.w.add_repo("development-docs", {
            **old, "CLAUDE.md": claude_md(178), "README.md": b"docs\n",
            "00_management/current_github_operation.md": b"\xef\xbb\xbf# \xe9\x81\x8b\xe7\x94\xa8\n\n"
            + OPS_ROW.format(178).encode()})
        # GDM-inspection: 写しの一部だけを持つ（ガードの入口と回帰テストだけ。 主の script はまだ無い。 #604）
        self.w.add_repo("GDM-inspection", {S.GUARD_TEST: v(S.GUARD_TEST, 1), ".claude/hooks/guard-main.sh":
                                v(".claude/hooks/guard-main.sh", 1), "CLAUDE.md": claude_md(178)})
        # 顧客 Repository 1: もう正本と同じ（差が無い）
        self.w.add_repo(SECRET[0], {**new, "CLAUDE.md": claude_md(257)})
        # 顧客 Repository 2: 1 つを意図して違えている（.ci-copy-allow）
        allow_rel = "deploy/bundle/install_set.py"
        self.allow_rel = allow_rel
        self.w.add_repo(SECRET[1], {**old, allow_rel: b"# hand-tuned\n", "CLAUDE.md": claude_md(178),
                                     S.ALLOW_FILE: f"{allow_rel}  # この案件だけの理由\n".encode()})
        self.w.add_repo("archived-thing", {}, archived=True, make=False)

    def assertNoSecret(self, text: str) -> None:
        for name in SECRET:
            self.assertNotIn(name, text)
            self.assertNotIn("alpha", text)
            self.assertNotIn("beta", text)

    # ------------------------------------------------------------ plan
    def test_plan_changes_nothing_and_hides_names(self) -> None:
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertNoSecret(out)
        self.assertIn("development-docs", out)
        self.assertIn("顧客 Repository 1", out)
        self.assertIn("顧客 Repository 2", out)
        self.assertNotIn("archived", out)
        self.assertRegex(out, r"dd .*同期が要る")
        self.assertNotIn("件数", out)                                         # 件数の行は直さない（#406）
        self.assertRegex(out, r"c1 .*同期は要らない")
        self.assertRegex(out, r"c2 .*対象外 1")
        db = self.w.db
        self.assertEqual(db["issues"], {})
        self.assertEqual(db["prs"], {})
        self.assertEqual(set(self.w.remote_heads("GDM-inspection")), {"refs/heads/main"})

    # ------------------------------------------------------------ 空の Repository（#347）
    def test_empty_repo_is_skipped_without_stopping(self) -> None:
        self.w.add_repo("customer-gamma-part", {}, empty=True)
        self.w.add_repo("new-engine", {}, empty=True)
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertNotIn("customer-gamma-part", out)
        self.assertNotIn("止まりました", out)
        self.assertRegex(out, r"c3 +顧客 Repository 3: 飛ばしました — まだ空")
        self.assertRegex(out, r"o\d+ +そのほかの Repository \d+: 飛ばしました — まだ空")
        self.assertRegex(out, r"dd .*同期が要る")
        self.assertFalse((self.w.state / "clones" / "c3").exists())      # 空の Repository は clone しない
        code, out = self.w.main("apply", "--source", "97", "--trailer", "Co-Authored-By: x <x@example.invalid>",
                                "--pr-footer", "🤖 generated")
        self.assertEqual(code, 0, out)
        self.assertNotIn("customer-gamma-part", out)
        self.assertRegex(out, r"c3 +顧客 Repository 3: 飛ばしました")
        self.assertNotIn("customer-gamma-part", self.w.db["issues"])
        self.assertNotIn(f"{S.ORG}/customer-gamma-part", self.w.db["issues"])
        self.assertNotIn(f"{S.ORG}/customer-gamma-part", self.w.db["prs"])
        code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertNotIn("止まりました", out)
        self.assertRegex(out, r"c3 +顧客 Repository 3: 飛ばしました")

    def test_repo_github_calls_empty_but_has_refs_is_read(self) -> None:
        # GitHub の値が遅れて「空」と返しても、 remote に ref があれば飛ばさずに読む
        self.w.add_repo("customer-gamma-part", {"README.md": b"x\n"})
        self.w.db["repos"][-1]["isEmpty"] = True
        self.w.save()
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertNotIn("飛ばしました", out)
        self.assertRegex(out, r"c3 +顧客 Repository 3（main [0-9a-f]{12}）: 写しを持っていない")

    def test_repo_without_main_still_stops_unless_github_says_empty(self) -> None:
        # GitHub が「空」と返さない（偽・返さない）なら、 main が読めない Repository は今までどおり止める
        for name, empty in (("customer-gamma-part", False), ("customer-delta-part", None)):
            git("init", "-q", "--bare", self.w.remotes / f"{name}.git")
            self.w.add_repo(name, {}, make=False, empty=empty)
        code, out = self.w.main("plan")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"c3 +顧客 Repository 3: 止まりました")
        self.assertRegex(out, r"c4 +顧客 Repository 4: 止まりました")
        self.assertNotIn("飛ばしました", out)
        self.assertNotIn("customer-gamma-part", out)

    # ------------------------------------------------------------ apply
    def test_apply_opens_draft_prs_on_work_branches_only(self) -> None:
        mains = {n: self.w.remote_heads(n)["refs/heads/main"] for n in ("development-docs", "GDM-inspection", *SECRET)}
        code, out = self.w.main("apply", "--source", "97", "--trailer", "Co-Authored-By: x <x@example.invalid>",
                                "--pr-footer", "🤖 generated")
        self.assertEqual(code, 0, out)
        self.assertNoSecret(out)
        db = self.w.db
        # main はどこも変わらない。 差が無い顧客 Repository 1 には何も作らない
        for n, sha in mains.items():
            self.assertEqual(self.w.remote_heads(n)["refs/heads/main"], sha, n)
        self.assertNotIn(f"{S.ORG}/{SECRET[0]}", db["issues"])
        self.assertEqual(set(self.w.remote_heads(SECRET[0])), {"refs/heads/main"})
        for name in ("development-docs", "GDM-inspection", SECRET[1]):
            repo = f"{S.ORG}/{name}"
            (issue, title), = db["issues"][repo]
            self.assertEqual(title, f"[Feature] {S.DEFAULT_SUBJECT}（MirumeAI/.github#97）")
            br = f"feature/{issue}-sync-copies"
            heads = self.w.remote_heads(name)
            self.assertEqual(set(heads), {"refs/heads/main", f"refs/heads/{br}"})
            (pr,) = db["prs"][repo]
            self.assertTrue(pr["draft"])
            self.assertEqual((pr["head"], pr["base"]), (br, "main"))
            self.assertIn(f"Closes #{issue}", pr["body"])
            self.assertIn(f"{S.RECORD}（{S.ORG}/{name} head {heads['refs/heads/' + br][:12]}", pr["body"])
            self.assertTrue(pr["body"].rstrip().endswith("🤖 generated"))
            self.assertIn("差が写しの中身の置き換えだけ", pr["body"])
            self.assertNotIn("件数", pr["body"])
            # 本文の見出しは雛形どおり
            self.assertEqual(tuple(ln[3:] for ln in pr["body"].splitlines() if ln.startswith("## ")), S.PR_HEADINGS)
            msg = git("--git-dir", self.w.remotes / f"{name}.git", "log", "-1", "--format=%B", br)
            self.assertIn("Co-Authored-By: x <x@example.invalid>", msg)
        # 写しは正本とバイトで同じ。 件数の行は直さない（#406。 ガードの回帰テストが文書の件数と照らさなくなった）
        dd = "development-docs"
        br = self.w.db["prs"][f"{S.ORG}/{dd}"][0]["head"]
        for rel in S.SHARED:
            self.assertEqual(self.w.remote_show(dd, br, rel), v(rel, 2), rel)
        self.assertEqual(self.w.remote_show(dd, br, "CLAUDE.md"), claude_md(178))
        ops = self.w.remote_show(dd, br, "00_management/current_github_operation.md")
        self.assertIn(OPS_ROW.format(178).encode(), ops)
        self.assertEqual(self.w.remote_changed(dd, br), set(S.SHARED) | set(S.RETIRED))
        # やめた写し（ガードの回帰テスト）は消す（2026-12-23 の利用者の決定 25-a。 #604）
        for rel in S.RETIRED:
            self.assertFalse(self.w.remote_has(dd, br, rel), rel)
            self.assertTrue(self.w.remote_has(dd, "main", rel), rel)
        # GDM-inspection は持っている写しと、 入口の組の主の script（まだ持っていなくても足す。 #604）
        br = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]["head"]
        hook, main_py = S.PAIRS[0]
        self.assertEqual(self.w.remote_changed("GDM-inspection", br), {S.GUARD_TEST, hook, main_py})
        self.assertEqual(self.w.remote_show("GDM-inspection", br, main_py), v(main_py, 2))
        self.assertFalse(self.w.remote_has("GDM-inspection", br, S.GUARD_TEST))
        # 持っていない写しは、 組の後ろの物のほかは足さない
        self.assertFalse(self.w.remote_has("GDM-inspection", br, "deploy/bundle/install_venvs.py"))
        body = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]["body"]
        self.assertIn(f"- 組の写し（`{main_py}`）を正本から足した", body)
        self.assertIn(f"- やめた写し（`{S.GUARD_TEST}`）を消した", body)
        # 足す・消す差は同期の門の照らし（中身の置き換えだけ）に当たらないので、 今の門で確かめると書く
        self.assertIn(f"・写しの中身の置き換えでない差（`{S.GUARD_TEST}`, `{main_py}`）は、決まった 3 つの形（組の写しを足す・"
                      "やめた写しを消す・その許可の行を設定から外す。2026-12-23 の利用者の決定 27-a）だけで、`gate --sync` が"
                      "その形を照らす", body.split("## Reviewerに確認してほしい点")[1])
        self.assertNotIn(S.SETTINGS, self.w.remote_changed("GDM-inspection", br))      # 設定を持たない
        # 意図して違えた写しは触らない
        repo2 = SECRET[1]
        br = self.w.db["prs"][f"{S.ORG}/{repo2}"][0]["head"]
        self.assertEqual(self.w.remote_show(repo2, br, self.allow_rel), b"# hand-tuned\n")
        # Issue の本文は正本の Issue Form の道具が OK を出した形
        for key, text in db["issue_bodies"].items():
            self.assertIn("### 担当領域\n\nInfrastructure", text, key)

    def test_rerun_does_not_duplicate(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97")[0], 0)
        before = json.dumps([self.w.db["issues"], [(r, [p["number"] for p in ps]) for r, ps in self.w.db["prs"].items()]])
        rv_before = len(self.w.rv_calls)
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 0, out)
        after = json.dumps([self.w.db["issues"], [(r, [p["number"] for p in ps]) for r, ps in self.w.db["prs"].items()]])
        self.assertEqual(before, after)
        self.assertEqual(len(self.w.rv_calls), rv_before)       # head が同じなら流し直さない

    def test_lost_state_does_not_duplicate(self) -> None:
        # Issue や Pull Request を作った直後に止まり、 状態の記録が残らなかったときも二重に作らない
        self.assertEqual(self.w.main("apply", "--source", "97")[0], 0)
        (self.w.state / "runs" / "github-97" / "state.json").unlink()
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 0, out)
        for name in ("development-docs", "GDM-inspection", SECRET[1]):
            self.assertEqual(len(self.w.db["issues"][f"{S.ORG}/{name}"]), 1, name)
            self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/{name}"]), 1, name)

    def test_failed_verification_stops_that_repo_and_resumes(self) -> None:
        self.w.rv_fail = {SECRET[1]}
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 1)
        self.assertNoSecret(out)
        self.assertRegex(out, r"c2 .*顧客 Repository 2: 止まりました — Required Verification が PASS しませんでした")
        self.assertNotIn(f"{S.ORG}/{SECRET[1]}", self.w.db["prs"])
        self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/GDM-inspection"]), 1)
        # 直して流し直すと、 同じ Issue のまま続きから
        self.w.rv_fail = set()
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.w.db["issues"][f"{S.ORG}/{SECRET[1]}"]), 1)
        self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/{SECRET[1]}"]), 1)

    def test_failed_exit_code_stops_even_with_record_line(self) -> None:
        self.w.rv_fail_rc_only = {"GDM-inspection"}
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("Required Verification が PASS しませんでした", out)
        self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["prs"])

    def test_main_moved_brings_it_in_and_updates_record(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97")[0], 0)
        repo = f"{S.ORG}/GDM-inspection"
        old_body = self.w.db["prs"][repo][0]["body"]
        self.w.push_main("GDM-inspection", "README.md", b"new\n")
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 0, out)
        br = self.w.db["prs"][repo][0]["head"]
        head = self.w.remote_heads("GDM-inspection")[f"refs/heads/{br}"]
        main = self.w.remote_heads("GDM-inspection")["refs/heads/main"]
        self.assertEqual(git("--git-dir", self.w.remotes / "GDM-inspection.git", "merge-base", main, head), main)
        body = self.w.db["prs"][repo][0]["body"]
        self.assertNotEqual(body, old_body)
        self.assertIn(f"head {head[:12]}", body)
        self.assertEqual(len(self.w.db["prs"][repo]), 1)

    def test_unknown_content_is_not_overwritten_without_flag(self) -> None:
        rel = ".claude/hooks/guard-main.sh"
        self.w.push_main("GDM-inspection", rel, b"# hand edit\n")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("正本の履歴に無い中身", out)
        self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["issues"])
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm", "--overwrite-unknown")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertIn("正本の履歴に無い中身を置き換えた", pr["body"])
        self.assertIn(f"  - `{rel}`: 前の写しの中身が正本の main の履歴に無い（出どころを求められない）", pr["body"])
        self.assertIn(UNKNOWN_GATE.format(f"`{rel}`"), pr["body"])
        self.assertNotIn("出どころを求められない写しは、 置き換える前の中身との差が説明できる", pr["body"])
        self.assertEqual(self.w.remote_show("GDM-inspection", pr["head"], rel), v(rel, 2))

    def test_a_copy_known_only_at_another_path_is_not_called_absent(self) -> None:
        # 正本の履歴にある中身（ほかの道の版）を持つ写しは、 old と読まれるが、 この道の出どころは求められない。
        # 「履歴に無い」と書かず、 そう分かる文にする（#320。 #319 の Reviewer A の MINOR 2）
        rel = ".claude/hooks/guard-main.sh"
        self.w.push_main("GDM-inspection", rel, v(S.GUARD_TEST, 1))
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertIn(f"  - `{rel}`: 前の写しの中身は正本の履歴にあるが、 この道の正本の main の版ではない"
                      "（出どころを求められない）", pr["body"])
        self.assertNotIn(f"  - `{rel}`: 前の写しの中身が正本の main の履歴に無い", pr["body"])
        # 門の記録をたどれないので、 同期の扱いから外す（#354）
        self.assertIn(UNKNOWN_GATE.format(f"`{rel}`"), pr["body"].split("## Reviewerに確認してほしい点")[1])

    def test_bodies_name_the_canonical_prs_that_changed_each_copy(self) -> None:
        # 写しの中身を変えた正本の Pull Request を、 ファイルごとに古い順に並べる。 `--source` の Pull Request が
        # そのファイルに触れていなくても、 触れた Pull Request が並ぶ（#315）
        second = git("-C", self.w.canon, "rev-parse", "HEAD~1")[:12]      # 第 2 版（題に番号が無い。 HEAD は印を上げた commit）
        hook, main_py = S.PAIRS[0]
        self.w.push_main("GDM-inspection", main_py, v(main_py, 1))        # 主の script の前の版を持つ
        self.w.canon_commit(hook, v(hook, 3), "ガードを変える (#98)")
        self.w.canon_commit(main_py, v(main_py, 3), "ガードの主の script を変える (#100)")
        self.w.canon_commit(hook, v(hook, 4), "ガードをまた変える (#99)")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        repo = f"{S.ORG}/GDM-inspection"
        (pr,) = self.w.db["prs"][repo]
        (issue, _), = self.w.db["issues"][repo]
        lines = ["- 写しの中身を変えた正本の Pull Request（前の写しの版から正本の main まで。古い順）:",
                 f"  - `{hook}`: 正本の commit `{second}`・`MirumeAI/.github#98`・`MirumeAI/.github#99`",
                 f"  - `{main_py}`: 正本の commit `{second}`・`MirumeAI/.github#100`"]
        for text in (pr["body"], self.w.db["issue_bodies"][f"{repo}#{issue}"]):
            for line in lines:
                self.assertIn(line, text)
        self.assertIn("- 関連Issue・PR・Release: `MirumeAI/.github#97`（写しの中身を変えた正本の Pull Request: "
                      "`MirumeAI/.github#98`・`MirumeAI/.github#99`・`MirumeAI/.github#100`）", pr["body"])
        # 裸の `#番号` を書かない（同期の Pull Request を置く Repository の Issue と Pull Request を指すため。 `Closes` の行は除く）
        self.assertNotRegex(pr["body"].split("## 変更目的")[1].split("## Reviewer")[0], r"(?<![\w/.-])#(98|99|100)\b")
        # 正本と同じ写しには並べない
        self.assertNotIn("`scripts/ci/basic_checks.py`:", pr["body"])
        # Reviewer に確かめてほしい点で、 中身を入れた正本の Pull Request を `--source` と分けて名指しする（#320。
        # #319 の Reviewer A の MINOR 3。 #323）。 どの写しも出どころが求まるので、 差の確かめの項は付けない
        reviewer = pr["body"].split("## Reviewerに確認してほしい点")[1]
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`）と、写しの中身を入れた正本の "
                      "Pull Request（`MirumeAI/.github#98`・`MirumeAI/.github#99`・`MirumeAI/.github#100`）"
                      "それぞれの門の記録がある", reviewer)
        self.assertNotIn("出どころを求められない", reviewer)
        # 題に番号の無い正本の commit は、 名指しして差を確かめてもらう（#323。 #321 の Reviewer A の MINOR 1）
        self.assertIn(f"・番号の無い正本の commit（`{second}`）は、 その commit を入れた正本の Pull Request をたどり、"
                      " その門の記録がある（たどれないときは、 同期の扱いに当たらず、 その中身で人の判断が要る変更の表に"
                      "当てはめる）", reviewer)
        # 差の説明で門の記録に代えない（#353 の Reviewer B の MAJOR 1）
        self.assertNotIn("その commit の差が説明できる", reviewer)

    def test_the_gate_after_a_miss_is_the_current_gate(self) -> None:
        # 照らしが外れたときの今の門は、 Reviewer A・B を既定で立てない形（development-docs#1066。 #532）。 冒頭の説明と、
        # `apply` の終わりの案内の両方
        flat = lambda s: "".join(s.split())
        for name, text in (("冒頭の説明", S.__doc__), ("案内", S.NEXT_STEP)):
            with self.subTest(name=name):
                self.assertNotIn(flat("Reviewer A・B と、その中身による人の判断"), flat(text))
                self.assertNotIn(flat("外れたら Reviewer A・B と今の門"), flat(text))
                self.assertIn(flat("人の判断を省かずに今の門"), flat(text))
                self.assertIn(flat("写しの部分も中身で「人の判断が要る変更」の表に当てはめ"), flat(text))
                self.assertIn(flat("Reviewer A・B は人が頼んだときだけ"), flat(text))

    def test_reviewer_points_name_the_source_apart_from_the_content(self) -> None:
        # `--source` が写しの中身に触れていないとき、 「中身を入れた」と書かない（#323。 #321 の Reviewer A の MINOR 2）
        canon = SimpleNamespace(commit="c" * 40)
        body = lambda a: S.pr_body(5, a, canon, 97, "RV", [], "").split("## Reviewerに確認してほしい点")[1]
        # 写しの中身に触れない（中身の出どころを並べない）
        counts = S.Analysis("m", files=[(S.GUARD_TEST, "same")])
        self.assertEqual(counts.changes(), [])
        self.assertFalse(counts.needed())                                        # 件数の行だけの同期は無い（#406）
        text = body(counts)
        # 門は `gate_record.py gate --sync` で照らし、 外れたら今の門で確かめる（MirumeAI/.github#410。 #412 の Reviewer B の
        # MINOR-3）
        self.assertTrue(text.startswith(
            "\n\n- 門は、`scripts/ci/gate_record.py gate --sync` で照らす（差が写しの中身の置き換え"
            "だけ・中身が正本の main とバイトまで同じ・写しの道が `.ci-copy-allow` に無い・前の写しの中身が正本の main のその道の"
            "版で、その後の正本の commit がどれも正本の Pull Request の merge commit）。照らしが通れば、Reviewer A・B と人の"
            "判断を省く（development-docs#966 の利用者の決定 5）。照らしが外れたら、今の門で、次を確かめる\n"
            "- 正本の中身をそのまま写す同期の Pull Request か（"), text)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`）の門の記録がある）", text)
        self.assertNotIn("中身を入れた", text)
        self.assertNotIn("それぞれ", text)
        self.assertNotIn("出どころを求められない", text)
        self.assertNotIn("番号の無い", text)
        # 本文の残り（#323）
        whole = S.pr_body(5, counts, canon, 97, "RV", [], "")
        self.assertNotIn("件数", whole)
        self.assertNotIn("この Repository が持つ写し", whole)
        self.assertNotIn("写しの中身を変えた正本の Pull Request", whole)
        # `--source` がどの写しも変えていない（中身は別の正本の Pull Request が入れた）
        other = S.Analysis("m", files=[(S.GUARD_TEST, "old")], origins={S.GUARD_TEST: [(98, "a" * 40)]})
        text = body(other)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`）と、写しの中身を入れた正本の "
                      "Pull Request（`MirumeAI/.github#98`）それぞれの門の記録がある", text)
        self.assertNotIn("番号の無い", text)
        # `--source` 自身が写しの中身を入れた（いちばん多い形）。 番号を重ねず、 「それぞれ」と書かない（#353 の
        # Reviewer A の MINOR 1）
        own = S.Analysis("m", files=[(S.GUARD_TEST, "old")], origins={S.GUARD_TEST: [(97, "a" * 40)]})
        text = body(own)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`。写しの中身を入れた）の門の記録がある）",
                      text)
        self.assertEqual(text.count("#97"), 1)
        self.assertNotIn("それぞれ", text)
        # `--source` とほかの正本の Pull Request が中身を入れた
        both = S.Analysis("m", files=[(S.GUARD_TEST, "old")],
                          origins={S.GUARD_TEST: [(97, "a" * 40), (98, "d" * 40)]})
        text = body(both)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`。写しの中身を入れた）と、ほかに写しの"
                      "中身を入れた正本の Pull Request（`MirumeAI/.github#98`）それぞれの門の記録がある", text)
        self.assertEqual(text.count("#97"), 1)
        # 出どころを求められない写しと、 番号つきの出どころの写しが混ざる。 求められない写しだけを名指しして同期の扱いから
        # 外し、 番号つきの方は門の記録を求めたまま（#354）
        hook = ".claude/hooks/guard-main.sh"
        mixed = S.Analysis("m", files=[(S.GUARD_TEST, "old"), (hook, "unknown")],
                           origins={S.GUARD_TEST: [(98, "a" * 40)], hook: None})
        text = body(mixed)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`）と、写しの中身を入れた正本の "
                      "Pull Request（`MirumeAI/.github#98`）それぞれの門の記録がある" + UNKNOWN_GATE.format(f"`{hook}`"),
                      text)
        self.assertNotIn(f"`{S.GUARD_TEST}`", text)
        # 中身を入れたのが番号の無い commit だけ
        bare = S.Analysis("m", files=[(S.GUARD_TEST, "old")],
                          origins={S.GUARD_TEST: [(None, "b" * 40), (None, "b" * 40)]})
        text = body(bare)
        self.assertIn("`--source` の正本の Pull Request（`MirumeAI/.github#97`）の門の記録がある"
                      f"・番号の無い正本の commit（`{'b' * 12}`）は、 その commit を入れた正本の Pull Request をたどり、"
                      " その門の記録がある（たどれないときは、 同期の扱いに当たらず、 その中身で人の判断が要る変更の表に"
                      "当てはめる））", text)
        self.assertNotIn("出どころを求められない", text)

    def test_origins_stop_at_the_version_of_the_copy(self) -> None:
        # 前の写しの版で止まり、 その前の変更は並べない。 main の履歴に無い中身は None
        hook = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(hook, v(hook, 3), "ガードを変える (#98)")
        self.w.canon_commit(hook, v(hook, 4), "ガードをまた変える (#99)")
        canon = S.Canonical(self.w.canon, S.Runner(Path(self.w.base / "o.log"), lambda s: None))
        oid = lambda data: subprocess.run(["git", "hash-object", "--stdin"], input=data, capture_output=True,
                                          check=True).stdout.decode().strip()
        self.assertEqual([n for n, _ in canon.origins(hook, oid(v(hook, 3)))], [99])
        self.assertEqual([n for n, _ in canon.origins(hook, oid(v(hook, 2)))], [98, 99])
        self.assertEqual(canon.origins(hook, oid(v(hook, 4))), [])
        self.assertIsNone(canon.origins(hook, oid(b"# hand edit\n")))

    def test_errors_do_not_show_customer_names(self) -> None:
        self.w.db["fail_issue"] = [f"{S.ORG}/{SECRET[1]}"]
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 1)
        self.assertIn("Issue を作れませんでした", out)
        self.assertNoSecret(out)

    def test_source_must_be_merged_into_canonical_main(self) -> None:
        self.w.db["source_pr"]["97"] = {"state": "OPEN", "mergeCommit": None}
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 2)
        self.assertIn("正本の main", out)
        self.assertEqual(self.w.db["issues"], {})

    def test_template_drift_stops_before_anything(self) -> None:
        rel = ".github/PULL_REQUEST_TEMPLATE.md"
        self.w.canon_commit(rel, (self.w.canon / rel).read_bytes() + "\n## 新しい見出し\n".encode())
        self.w.db["source_pr"]["97"]["mergeCommit"]["oid"] = git("-C", self.w.canon, "rev-parse", "HEAD~1")
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 2)
        self.assertIn("雛形", out)
        self.assertEqual(self.w.db["issues"], {})

    # ------------------------------------------------------------ 止まる場面（守りを 1 つずつ）
    def test_other_diff_stops_and_hides_paths(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        wt = self.w.wt("c2")
        (wt / "notes-beta-plant.txt").write_text("x\n", encoding="utf-8")
        git("-C", wt, "add", "-A")
        git("-C", wt, "commit", "-q", "-m", "写しでない直し")
        code, out = self.w.main("apply", "--source", "97", "--only", "c2")
        self.assertEqual(code, 1)
        self.assertIn("ほかの差が 1 ファイル", out)
        self.assertNoSecret(out)                                  # 道（beta を含む）を出さない

    def test_a_copy_on_a_japanese_path_is_read_with_z(self) -> None:
        """**日本語の道の写しを、 写しの外の差と取らない**（#393）。 `git diff --name-only` を -z なしで読むと、 ASCII で
        ない名前が引用と 8 進の形（`"docs/\\343..."`）で返り、 納品書類の作業場所の `.gitignore` の写しだけの同期でも
        止まった。 写しでない道の差は、 日本語と空白を含んでも 1 つの差として数えて止める（空白で割らない）。"""
        rel = "docs/マニュアル_仕様書/.gitignore"
        self.assertIn(rel, S.SHARED)
        name = "customer-gamma-part"
        self.w.add_repo(name, {rel: v(rel, 1), "README.md": b"x\n"})
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ほかの差", out)
        self.assertNotIn(name, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/{name}"]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {rel})
        self.assertEqual(self.w.remote_show(name, pr["head"], rel), v(rel, 2))
        self.assertIn(f"`{rel}`", pr["body"])
        self.assertIn("この Repository の写し（納品書類の作業場所）。", pr["body"])
        wt = self.w.wt("c3")
        (wt / "docs" / "マニュアル_仕様書" / "原稿 の 下書き.md").write_text("x\n", encoding="utf-8")
        git("-C", wt, "add", "-A")
        git("-C", wt, "commit", "-q", "-m", "写しでない直し")
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 1, out)
        self.assertIn("ほかの差が 1 ファイル", out)
        self.assertNotIn("下書き", out)                            # 道は記録にだけ書く

    def test_the_tech_spec_copy_is_synced_but_never_added(self) -> None:
        """**社内向けの技術仕様書の置き場の `.gitignore` は、 持つ Repository でだけ同期し、 持たない Repository に足さない**
        （#436。 置くのは技術仕様書を作る案件だけで、 初めの写しは案件の Pull Request で足す）。 置き場の dir だけがあって
        写しの無い Repository でも足さない。 日本語の道でも、 写しの外の差と取らない。"""
        docs, tech = "docs/マニュアル_仕様書/.gitignore", "docs/技術仕様書/.gitignore"
        self.assertIn(tech, S.SHARED)
        # 顧客 Repository 3: 納品書類の写しだけを持ち、 技術仕様書の置き場は README だけ
        self.w.add_repo("customer-gamma-part", {docs: v(docs, 1), "docs/技術仕様書/README.md": b"# x\n"})
        # 顧客 Repository 4: 技術仕様書の置き場の写しを持つ（前の正本の中身）
        self.w.add_repo("customer-delta-part", {docs: v(docs, 2), tech: v(tech, 1)})
        code, out = self.w.main("apply", "--source", "97", "--only", "c3,c4")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ほかの差", out)
        (pr3,) = self.w.db["prs"][f"{S.ORG}/customer-gamma-part"]
        self.assertEqual(self.w.remote_changed("customer-gamma-part", pr3["head"]), {docs})
        self.assertIn("この Repository の写し（納品書類の作業場所）。", pr3["body"])
        (pr4,) = self.w.db["prs"][f"{S.ORG}/customer-delta-part"]
        self.assertEqual(self.w.remote_changed("customer-delta-part", pr4["head"]), {tech})
        self.assertEqual(self.w.remote_show("customer-delta-part", pr4["head"], tech), v(tech, 2))
        self.assertIn("この Repository の写し（社内向けの技術仕様書の置き場）。", pr4["body"])

    def test_the_guard_main_script_is_added_as_a_pair_and_the_retired_copy_is_removed(self) -> None:
        """**ガードの入口を持つ Repository には、 主の script を組で足し（入口が正本と同じでも）、 やめた写し（ガードの回帰
        テスト）を消す**（#604。 2026-12-23 の利用者の決定 25-a・26-a。 MirumeAI/development-docs#1253）。 入口は主が無いと
        全部の命令を拒否するので、 入口だけを同期すると波が止まる。 入口の無い Repository には主を足さない。
        `.ci-copy-allow` に書いた道は、 足さず、 消さない。"""
        hook, main_py = S.PAIRS[0]
        (retired,) = S.RETIRED
        tool = "deploy/bundle/install_venvs.py"
        # 入口は正本と同じで、 主の script が無く、 回帰テストの古い写しと、 それを確認なしに流す許可の行を持つ
        self.w.add_repo("customer-gamma-part", {hook: v(hook, 2), retired: v(retired, 1), "README.md": b"x\n",
                                                S.SETTINGS: SETTINGS_TEXT.encode()})
        # 入口が無い（据え付けの道具だけ。 正本と同じ）
        self.w.add_repo("customer-delta-part", {tool: v(tool, 2), "README.md": b"x\n"})
        # 入口は正本と同じ。 主の script と回帰テストを .ci-copy-allow に書いている
        self.w.add_repo("customer-epsilon-part", {hook: v(hook, 2), retired: b"# kept\n",
                                                  S.ALLOW_FILE: f"{main_py}  # 理由\n{retired}  # 理由\n".encode(),
                                                  S.SETTINGS: SETTINGS_TEXT.encode()})
        # 写しは手で消したが、 許可の行が残る（入口・主は正本と同じ）
        self.w.add_repo("customer-zeta-part", {hook: v(hook, 2), main_py: v(main_py, 2),
                                               S.SETTINGS: SETTINGS_TEXT.encode()})
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertIn(f"組で足す 1（{main_py}）・やめた写しを消す 1（{retired}）・設定の許可の行を外す 1", out)
        self.assertNotIn("customer-", out)
        code, out = self.w.main("apply", "--source", "97", "--only", "c3,c4,c5,c6")
        self.assertEqual(code, 0, out)
        name = "customer-gamma-part"
        repo = f"{S.ORG}/{name}"
        (pr,) = self.w.db["prs"][repo]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {main_py, retired, S.SETTINGS})
        self.assertEqual(self.w.remote_show(name, pr["head"], main_py), v(main_py, 2))
        self.assertFalse(self.w.remote_has(name, pr["head"], retired))
        # 設定は許可の行の 1 行だけを外す（ほかの行と書き方は変えない）
        self.assertEqual(self.w.remote_show(name, pr["head"], S.SETTINGS).decode(),
                         SETTINGS_TEXT.replace('      "Bash(bash scripts/ci/test_guard_main.sh:*)",\n', ""))
        self.assertIn(f"- やめた写しを確認なしに流す許可の行（`Bash(bash scripts/ci/test_guard_main.sh:*)`）を `{S.SETTINGS}`"
                      " から外した", pr["body"])
        self.assertIn("この Repository の写し（ガードの回帰テスト・ガード・Claude Code の設定）。", pr["body"])
        self.assertIn(f"- 組の写し（`{main_py}`）を正本から足した", pr["body"])
        self.assertIn(f"- やめた写し（`{retired}`）を消した", pr["body"])
        self.assertNotIn("を正本の中身に置き換えた", pr["body"])
        (issue, _), = self.w.db["issues"][repo]
        ibody = self.w.db["issue_bodies"][f"{repo}#{issue}"]
        self.assertIn(f"- 組の写し（`{main_py}`）を正本から足す", ibody)
        self.assertIn(f"- やめた写し（`{retired}`）を消す", ibody)
        # 入口の無い Repository・.ci-copy-allow に書いた Repository は、 同期が要らない
        for other in ("customer-delta-part", "customer-epsilon-part"):
            self.assertNotIn(f"{S.ORG}/{other}", self.w.db["prs"])
            self.assertNotIn(f"{S.ORG}/{other}", self.w.db["issues"])
        # 写しを手で消した後に残った許可の行も外す
        (pr,) = self.w.db["prs"][f"{S.ORG}/customer-zeta-part"]
        self.assertEqual(self.w.remote_changed("customer-zeta-part", pr["head"]), {S.SETTINGS})
        self.assertNotIn("- やめた写し（", pr["body"])

    def test_the_rule_is_dropped_only_in_the_one_line_form(self) -> None:
        """**許可の行は、 `"<行>",` だけの行が 1 つのときと、 一覧の最後の要素の形（`"<行>"` だけの行が 1 つで、 すぐ前の行の
        末尾が `,`。 その行を消し、 すぐ前の行の末尾の `,` だけを消す。 #617）のときだけ外し、 ほかの形は手に回す**（#604）。
        要素が 1 つだけの一覧・同じ行が 2 つ・1 行に並べた一覧は外さない。 外した後は、 許可の一覧から行を除いただけの中身。"""
        rule = "Bash(bash scripts/ci/test_guard_main.sh:*)"
        line = f'      "{rule}",\n'
        self.assertEqual(S.drop_rules(SETTINGS_TEXT.encode(), [rule]).decode(), SETTINGS_TEXT.replace(line, ""))
        self.assertEqual(S.settings_rules(SETTINGS_TEXT.encode(), [rule, "Bash(x:*)"]), [rule])
        self.assertEqual(S.drop_rules(SETTINGS_TEXT.encode(), []), SETTINGS_TEXT.encode())
        last = SETTINGS_TEXT.replace(line, "").replace('"Bash(gh auth status)"\n', f'"Bash(gh auth status)",\n      "{rule}"\n')
        # 一覧の最後の要素（各 Repository の設定の形。 #617）: その行と、 すぐ前の行の末尾の `,` だけを消す
        self.assertEqual(S.drop_rules(last.encode(), [rule]).decode(), SETTINGS_TEXT.replace(line, ""))
        self.assertEqual(S.drop_rules(last.replace("\n", "\r\n").encode(), [rule]).decode(),
                         SETTINGS_TEXT.replace(line, "").replace("\n", "\r\n"))
        twice = SETTINGS_TEXT.replace(line, line + line)
        flat = '{"permissions": {"allow": ["Bash(git status:*)", "' + rule + '", "x"]}}\n'
        single = '{\n  "permissions": {\n    "allow": [\n      "' + rule + '"\n    ]\n  }\n}\n'
        both = last.replace('      "Bash(git status:*)",\n', '      "Bash(git status:*)",\n' + line)
        for name, text in (("twice", twice), ("flat", flat), ("single", single), ("both", both)):
            with self.subTest(name=name):
                with self.assertRaises(S.Stop) as cm:
                    S.drop_rules(text.encode(), [rule])
                self.assertIn("1 行の形で外せません", str(cm.exception))      # 外した後の中身の照らしより前に止める
                self.assertIn("手で外してください", str(cm.exception))
        # 許可の一覧の外（拒否の一覧）にある同じ字は、 外した後の中身が変わるので止める
        deny = SETTINGS_TEXT.replace('"deny": []', f'"deny": [\n        "{rule}",\n      "y"\n    ]')
        with self.assertRaises(S.Stop):
            S.drop_rules(deny.encode(), [rule])
        with self.assertRaises(S.Stop):
            S.settings_rules(b"\xef\xbb\xbf{}", [rule])

    # ------------------------------------------------------------ 書いた後に止まる回（#624）
    def _pair_repo(self) -> "tuple[str, Path]":
        """入口だけを持ち（主の script が無い）、 やめた写し（実行の印つき）と、 それを確認なしに流す許可の行を持つ
        Repository（別名 c3）。 同期は、 主を足し・やめた写しを消し・許可の行を外す。"""
        hook, _ = S.PAIRS[0]
        (retired,) = S.RETIRED
        name = "customer-gamma-part"
        self.w.add_repo(name, {hook: v(hook, 2), retired: v(retired, 1), "README.md": b"x\n",
                               S.SETTINGS: SETTINGS_TEXT.encode()})
        src = self.w.base / f"src-{name}"
        (src / retired).chmod(0o755)                   # 消した物を戻すときは mode も戻す
        git("-C", src, "commit", "-q", "-am", "実行の印")
        git("-C", src, "push", "-q", self.w.remotes / f"{name}.git", "HEAD:main")
        return name, self.w.wt("c3")

    def assertClean(self, wt: Path) -> None:
        """作業ツリーと index に、 commit していない変更・追跡していない物が無い。"""
        self.assertEqual(git("-C", wt, "status", "--porcelain", "--untracked-files=all", "--ignored"), "")

    def test_a_stop_while_building_writes_nothing_and_the_rerun_goes_on(self) -> None:
        """**止まる所（設定の許可の行を外せない）は、 写しを書く前に済ませる。 止まった回は作業ツリーに何も残さず、 直した
        道具の流し直しは人の手なしで前へ進む**（#624。 2026-12-23 の波で、 写しを書いて消した後に許可の行を外せずに
        止まり、 書きかけが残って流し直しが止まった。 #617 の形）。 人が書いた変更は、 今までどおり止めて人に聞く（道具は
        戻さない・消さない）。"""
        name, wt = self._pair_repo()
        _, main_py = S.PAIRS[0]
        (retired,) = S.RETIRED
        seen = []

        def old_drop(raw: bytes, rules: list) -> bytes:  # #618 より前の道具: 最後の要素の形を外せない
            seen.append(git("-C", wt, "status", "--porcelain", "--untracked-files=all"))
            raise S.Stop(f"設定（{S.SETTINGS}）の許可の行（{rules[0]}）を、 1 行の形で外せません。 この道具の外で、"
                         " 手で外してください")
        with mock.patch.object(S, "drop_rules", old_drop):
            code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 1, out)
        self.assertIn("1 行の形で外せません", out)
        self.assertEqual(seen, [""], "止まる所は、 写しを書く前に照らす")
        self.assertClean(wt)
        base = git("-C", wt, "rev-parse", "HEAD")
        self.assertEqual(base, git("-C", wt, "rev-parse", "origin/main"))
        # 人が作業ツリーに書いた変更（道具が書く道でも）は、 今までどおり止めて人に聞き、 戻さない・消さない
        (wt / retired).write_bytes(b"# a person's edit\n")
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 1, out)
        self.assertIn("commit していない変更", out)
        self.assertEqual((wt / retired).read_bytes(), b"# a person's edit\n")
        self.assertFalse((wt / main_py).exists())
        self.assertNotIn(f"{S.ORG}/{name}", self.w.db["prs"])
        git("-C", wt, "checkout", "-q", "--", retired)                 # 人が戻す
        # 直した道具の流し直しは、 人の手なしで前へ進む
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/{name}"]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {main_py, retired, S.SETTINGS})
        self.assertEqual(len(self.w.db["issues"][f"{S.ORG}/{name}"]), 1)
        self.assertClean(wt)

    def test_a_stop_while_writing_undoes_what_this_run_wrote(self) -> None:
        """**写しを書く途中で止まったら（書けない）、 その回に書いた物（消した写しも、 mode まで）を戻してから止まり、
        流し直しは前へ進む**（#624）。"""
        name, wt = self._pair_repo()
        _, main_py = S.PAIRS[0]
        (retired,) = S.RETIRED
        real = Path.write_bytes

        def full(self_, data):                         # 主の script を書くときだけ、 置き場が足りない
            if str(self_).endswith(f"/wt/c3/{main_py}"):
                raise OSError(28, "No space left on device")
            return real(self_, data)
        with mock.patch.object(Path, "write_bytes", full):
            code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 1, out)
        self.assertIn(f"写し（{main_py}）を書けませんでした", out)
        self.assertIn("この回に書いた物は、 作業ツリーから戻しました", out)
        self.assertClean(wt)
        self.assertEqual((wt / retired).read_bytes(), v(retired, 1))      # 先に消した写しを戻した
        self.assertEqual(stat.S_IMODE((wt / retired).stat().st_mode) & 0o111, 0o111)
        self.assertEqual(git("-C", wt, "rev-parse", "HEAD"), git("-C", wt, "rev-parse", "origin/main"))
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/{name}"]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {main_py, retired, S.SETTINGS})

    def test_a_failed_commit_undoes_what_this_run_wrote_and_staged(self) -> None:
        """**写しを書いて index に入れた後、 commit が失敗したら、 その回に書いた物を作業ツリーと index から戻してから
        止まり、 流し直しは前へ進む**（#624）。"""
        name, wt = self._pair_repo()
        _, main_py = S.PAIRS[0]
        (retired,) = S.RETIRED
        self.assertEqual(self.w.main("plan", "--only", "c3")[0], 0)      # clone まで
        clone = self.w.state / "clones" / "c3"
        hooks = self.w.base / "hooks"                  # commit を断る hook（流す人の git の設定によらず、 clone の設定で置く）
        hooks.mkdir()
        (hooks / "pre-commit").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (hooks / "pre-commit").chmod(0o755)
        git("-C", clone, "config", "core.hooksPath", hooks)
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 1, out)
        self.assertIn("commit が失敗しました", out)
        self.assertClean(wt)
        self.assertEqual((wt / retired).read_bytes(), v(retired, 1))
        self.assertEqual(git("-C", wt, "rev-parse", "HEAD"), git("-C", wt, "rev-parse", "origin/main"))
        git("-C", clone, "config", "--unset", "core.hooksPath")
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/{name}"]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {main_py, retired, S.SETTINGS})

    def test_a_stop_after_the_commit_keeps_the_commit(self) -> None:
        """**commit ができた後に止まったら（Ctrl-C）、 書いた物は commit にあるので戻さず、 流し直しは続きから進む**
        （#624。 戻すと、 commit を打ち消す変更が作業ツリーに残る）。"""
        name, wt = self._pair_repo()
        _, main_py = S.PAIRS[0]
        (retired,) = S.RETIRED
        real = S.Runner.__call__

        def stop_after_commit(self_, args, **kw):
            r = real(self_, args, **kw)
            if "commit" in [str(x) for x in args]:
                raise KeyboardInterrupt
            return r
        with mock.patch.object(S.Runner, "__call__", stop_after_commit), self.assertRaises(KeyboardInterrupt):
            self.w.main("apply", "--source", "97", "--only", "c3")
        self.w.load()                                  # 止まった回の gh の代わりの記録を読み直す
        self.assertClean(wt)
        self.assertNotEqual(git("-C", wt, "rev-parse", "HEAD"), git("-C", wt, "rev-parse", "origin/main"))
        self.assertFalse((wt / retired).exists())
        code, out = self.w.main("apply", "--source", "97", "--only", "c3")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/{name}"]
        self.assertEqual(self.w.remote_changed(name, pr["head"]), {main_py, retired, S.SETTINGS})

    def test_remote_branch_with_unknown_commit_stops(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        br = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]["head"]
        other = self.w.base / "other-pdm"
        git("clone", "-q", "-b", br, self.w.remotes / "GDM-inspection.git", other)
        (other / "x.txt").write_text("x\n", encoding="utf-8")
        git("-C", other, "add", "-A")
        git("-C", other, "commit", "-q", "-m", "ほかの人の commit")
        git("-C", other, "push", "-q", "origin", f"HEAD:{br}")
        self.w.push_main("GDM-inspection", "README.md", b"new\n")          # 手元の head が変わり、 push が要る
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("手元に無い commit", out)

    def test_record_must_contain_main_and_canonical_tools(self) -> None:
        for variant, msg in ((("いいえ", "正本と同じ"), "main を含みません"),
                             (("はい", "正本と違う"), "正本の main と違います")):
            self.w.rv_line = {"GDM-inspection": variant}
            code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
            self.assertEqual(code, 1, variant)
            self.assertIn(msg, out)
            self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["prs"])

    def test_record_must_come_from_the_tools_of_the_pin(self) -> None:
        """記録の行の正本の ref が「固定」でない記録（固定の外・前の版の道具）は、 門に渡せないので Pull Request を作らない
        （#605。 development-docs#1253 の決定 21-4-a）。"""
        for ref in ("origin/main", "固定の外:origin/main"):
            self.w.rv_ref = {"GDM-inspection": ref}
            code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
            self.assertEqual(code, 1, ref)
            self.assertIn("正本の固定の印の版の道具の物ではありません", out)
            self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["prs"])

    def test_copies_follow_the_pin_not_the_tip_of_main(self) -> None:
        """写しは正本の main の固定の印の commit の中身に合わせる（ほかの Repository の写しの照合がその commit と比べる。
        #605）。 印を上げずに main だけが進んでも、 写しの中身は印の commit の物のまま。 `--source` が印に入っていなければ止まる。"""
        rel = "deploy/bundle/install_venvs.py"
        self.w.canon_commit(rel, v(rel, 3), "据え付けの道具を直す (#98)", pin=False)
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertIn(f"の固定の印の commit {self.w.canon_head[:12]}", out)
        c1 = next(ln for ln in out.splitlines() if ln.startswith("c1 "))
        self.assertIn("同期は要らない", c1, "写しが印の commit の中身と同じ Repository は、main の先の中身に合わせない")
        self.w.db["source_pr"]["97"]["mergeCommit"]["oid"] = git("-C", self.w.canon, "rev-parse", "HEAD")
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 2)
        self.assertIn("正本の main の固定の印の commit", out)
        self.assertIn("固定の印を上げる Pull Request の merge の後に同期する", out)
        # 印が無い・形が違う正本は止まる
        pin = self.w.canon / "scripts" / "ci" / "CANONICAL_PIN"
        for text in ("", "x\n"):
            pin.write_text(text, encoding="utf-8")
            git("-C", self.w.canon, "commit", "-q", "-am", "印を壊す")
            git("-C", self.w.canon, "push", "-q", "origin", "HEAD:main")
            code, out = self.w.main("plan")
            self.assertEqual(code, 2, out)
            self.assertIn("固定の印（scripts/ci/CANONICAL_PIN）を読めません", out)

    def test_clone_origin_must_match(self) -> None:
        self.assertEqual(self.w.main("plan")[0], 0)
        git("-C", self.w.state / "clones" / "pdm", "remote", "set-url", "--push", "origin",
            self.w.remotes / "development-docs.git")
        code, out = self.w.main("plan", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("clone の origin が違います", out)

    def test_a_clone_with_the_former_core_url_stops(self) -> None:
        """状態の置き場の clone の origin が、 改名の前の名前（`PDM`）の URL のままなら、 同じ Repository として受けずに
        止める（改名の間の受け〔#268〕は段 6 で外した。 #281）。 plan・apply・cleanup のどれも。"""
        self.assertEqual(self.w.main("plan")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        shutil.copytree(self.w.remotes / "GDM-inspection.git", self.w.remotes / "PDM.git")
        git("-C", clone, "remote", "set-url", "origin", str(self.w.remotes / "PDM.git"))
        for cmd in (("plan",), ("apply", "--source", "97"), ("cleanup", "--source", "97")):
            with self.subTest(cmd=cmd[0]):
                code, out = self.w.main(*cmd, "--only", "pdm")
                self.assertEqual(code, 1, out)
                self.assertIn("clone の origin が違います", out)
        self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["prs"])

    def test_apply_checks_the_push_url_against_the_current_name(self) -> None:
        """push の直前の origin の照らしも、 改名の前の名前の URL を受けない（#281）。"""
        self.assertEqual(self.w.main("plan")[0], 0)
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.w.db["prs"].get(f"{S.ORG}/GDM-inspection"))
        shutil.copytree(self.w.remotes / "GDM-inspection.git", self.w.remotes / "PDM.git")
        git("-C", self.w.wt("pdm"), "remote", "set-url", "--push", "origin", str(self.w.remotes / "PDM.git"))
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("origin が違います", out)

    def test_a_repository_of_a_former_core_name_is_another_repository(self) -> None:
        """一覧に改名の前の名前の Repository が在っても、 Core の別名（pdm）にせず、 名前を伏せたほかの Repository として
        扱う（#281）。"""
        self.w.add_repo("PDM", {"CLAUDE.md": claude_md(178)})
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertIn("そのほかの Repository 1", out)
        self.assertNotRegex(out, r"(?<![\w-])PDM(?![\w-])")
        self.assertEqual(json.loads((self.w.state / "aliases.json").read_text(encoding="utf-8")).get("PDM"), "o1")

    def test_canonical_origin_must_match(self) -> None:
        git("-C", self.w.canon, "remote", "set-url", "origin", self.w.remotes / "GDM-inspection.git")
        code, out = self.w.main("plan")
        self.assertEqual(code, 2)
        self.assertIn("正本の clone", out)

    def test_closed_pr_stops_when_state_is_lost(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]["state"] = "CLOSED"
        self.w.state_file().unlink()
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("既に閉じています", out)

    def test_non_work_branch_in_state_is_refused(self) -> None:
        self.w.rv_fail = {"GDM-inspection"}
        self.w.main("apply", "--source", "97", "--only", "pdm")       # 作業ツリーと commit まで（push しない）
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        st["targets"]["pdm"]["branch"] = "main"
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        self.w.rv_fail = set()
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("作業 Branch の形", out)
        self.assertEqual(set(self.w.remote_heads("GDM-inspection")), {"refs/heads/main"})

    def test_bad_issue_body_stops_before_creating(self) -> None:
        self.w.form_ng_expected = True
        with mock.patch.object(S, "issue_body", lambda *a: "### 目的\n\nx\n"):
            code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 2)
        self.assertIn("Issue Form に合いません", out)
        self.assertEqual(self.w.db["issues"], {})

    def test_uncommitted_change_in_worktree_stops(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        (self.w.wt("pdm") / "scratch.txt").write_text("x\n", encoding="utf-8")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("commit していない変更", out)

    def test_symlink_copy_is_refused(self) -> None:
        other = self.w.base / "sym-pdm"
        git("clone", "-q", self.w.remotes / "GDM-inspection.git", other)
        rel = ".claude/hooks/guard-main.sh"
        (other / rel).unlink()
        os.symlink("../../outside.txt", other / rel)
        git("-C", other, "add", "-A")
        git("-C", other, "commit", "-q", "-m", "symlink")
        git("-C", other, "push", "-q", "origin", "HEAD:main")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm", "--overwrite-unknown")
        self.assertEqual(code, 1)
        self.assertIn("普通のファイルではありません", out)
        self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["issues"])

    # ------------------------------------------------------------ 続け方
    def test_lost_state_dir_resumes_from_pushed_branch(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97")[0], 0)
        shutil.rmtree(self.w.state)
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 0, out)
        for name in ("development-docs", "GDM-inspection", SECRET[1]):
            self.assertEqual(len(self.w.db["issues"][f"{S.ORG}/{name}"]), 1, name)
            self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/{name}"]), 1, name)

    def test_canonical_advanced_is_written_in_body(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("正本が進みました", out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertEqual(self.w.remote_show("GDM-inspection", pr["head"], rel), v(rel, 3))
        self.assertIn("同期を始めた後に正本の main が進んだ", pr["body"])

    def test_footer_and_trailer_are_kept_on_rerun(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm", "--pr-footer", "🤖 印",
                                     "--trailer", "Co-Authored-By: x <x@example.invalid>")[0], 0)
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))                     # 新しい commit が要る形にする
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")    # 終わりの行を付け忘れる
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertTrue(pr["body"].rstrip().endswith("🤖 印"))
        msg = git("--git-dir", self.w.remotes / "GDM-inspection.git", "log", "-1", "--format=%B", pr["head"])
        self.assertIn("Co-Authored-By: x <x@example.invalid>", msg)

    def test_pr_footer_can_be_given_more_than_once(self) -> None:
        # 印の行とセッションの URL を 2 回に分けて渡しても、 両方が渡した順に本文の終わりに入る（#336）
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm",
                                "--pr-footer", f"🤖 {S.CLAUDE_MARK}(x)", "--pr-footer", "https://example.invalid/s")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertTrue(pr["body"].rstrip().endswith(f"🤖 {S.CLAUDE_MARK}(x)\n\nhttps://example.invalid/s"), pr["body"])
        self.assertNotIn("知らせ: Pull Request の本文の終わりの行に", out)

    def test_missing_claude_mark_is_reported(self) -> None:
        # 印が無くても止めない（人が流すとき）が、 知らせる。 印を渡せば知らせない
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm", "--pr-footer", "https://example.invalid/s")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("知らせ: Pull Request の本文の終わりの行に"), 2)    # 始めと終わり
        self.assertIn("手で足して", out)
        self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/GDM-inspection"]), 1)

    def test_empty_pr_footer_keeps_the_kept_mark(self) -> None:
        # 空の --pr-footer を渡しても、 状態に残した印の行を消さない（#336）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm", "--pr-footer", f"🤖 {S.CLAUDE_MARK}(x)")[0], 0)
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))                     # 新しい commit が要る形にする
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm", "--pr-footer", "")
        self.assertEqual(code, 0, out)
        (pr,) = self.w.db["prs"][f"{S.ORG}/GDM-inspection"]
        self.assertTrue(pr["body"].rstrip().endswith(f"🤖 {S.CLAUDE_MARK}(x)"), pr["body"])
        self.assertNotIn("知らせ: Pull Request の本文の終わりの行に", out)

    def test_logs_hide_names_and_state_dir_is_private(self) -> None:
        self.w.rv_fail = {SECRET[1]}
        # 顧客 Repository にある Issue の題には案件の言葉が入りうる（Repository の名前の形でないので伏せられない）
        self.w.db["issues"][f"{S.ORG}/{SECRET[1]}"] = [[5, "beta-plant の調整"]]
        self.w.main("apply", "--source", "97")
        logs = list((self.w.state / "runs").rglob("*.log"))
        self.assertTrue(logs)
        for f in logs:
            self.assertNoSecret(f.read_text(encoding="utf-8"))
        self.assertEqual(self.w.state.stat().st_mode & 0o777, 0o700)

    # ------------------------------------------------------------ #102 で足した守り
    def test_symlink_in_worktree_is_refused(self) -> None:
        # 作業ツリーの写しが symlink なら、 リンクの先（作業ツリーの外）へ書かずに止まる
        self.w.rv_fail = {"GDM-inspection"}
        self.w.main("apply", "--source", "97", "--only", "pdm")          # 作業ツリーと commit まで
        wt, rel = self.w.wt("pdm"), ".claude/hooks/guard-main.sh"
        outside = self.w.base / "outside.txt"
        outside.write_bytes(b"outside\n")
        (wt / rel).unlink()
        os.symlink(outside, wt / rel)
        git("-C", wt, "add", "-A")
        git("-C", wt, "commit", "-q", "-m", "symlink")
        self.w.canon_commit(rel, v(rel, 3))                              # 写しを書き直す形にする
        self.w.rv_fail = set()
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("symlink です", out)
        self.assertEqual(outside.read_bytes(), b"outside\n")

    def test_push_target_is_checked_again_just_before_push(self) -> None:
        # 検査の間に push 先が変わっても、 その先へ push しない
        dd_before = self.w.remote_heads("development-docs")

        def swap(wt: Path) -> None:
            git("-C", wt, "remote", "set-url", "--push", "origin", self.w.remotes / "development-docs.git")
        self.w.on_rv = swap
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("clone の origin が違います", out)
        self.assertEqual(self.w.remote_heads("development-docs"), dd_before)
        self.assertEqual(set(self.w.remote_heads("GDM-inspection")), {"refs/heads/main"})

    def test_known_is_limited_to_canonical_main(self) -> None:
        # 正本の main の履歴に無い中身（別の Branch にだけある）は、 前の正本として置き換えない
        rel = ".claude/hooks/guard-main.sh"
        git("-C", self.w.canon, "switch", "-q", "-c", "side")
        (self.w.canon / rel).write_bytes(v(rel, 9))
        git("-C", self.w.canon, "commit", "-q", "-am", "main に入っていない案")
        git("-C", self.w.canon, "switch", "-q", "main")
        self.w.push_main("GDM-inspection", rel, v(rel, 9))
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("正本の履歴に無い中身", out)
        self.assertIn("人の判断が要る", out)

    def test_rv_log_is_written_masked_after_the_check(self) -> None:
        # 検査の出力は、 終わってから名前を伏せて書く（顧客 Repository の記録の行には名前が入る）
        code, out = self.w.main("apply", "--source", "97", "--only", "c2")
        self.assertEqual(code, 0, out)
        logs = self.w.state / "runs" / "github-97" / "logs"
        (log,) = [f for f in logs.glob("c2-rv-*.log") if not f.name.endswith(".gate.log")]
        text = log.read_text(encoding="utf-8")
        self.assertIn(S.RECORD, text)
        self.assertIn("顧客 Repository 2", text)
        self.assertNoSecret(text)

    def test_gate_log_keeps_the_record_line_for_the_gate_tool(self) -> None:
        # 名前を伏せる Repository は、 門の道具が読める伏せていない記録を、 本人だけが読める形で 1 つ残す（#383）
        import gate_record as G
        code, out = self.w.main("apply", "--source", "97", "--only", "c2,dd")
        self.assertEqual(code, 0, out)
        logs = self.w.state / "runs" / "github-97" / "logs"
        (gate,) = logs.glob("c2-rv-*.gate.log")
        self.assertEqual(gate.stat().st_mode & 0o777, 0o600)
        lines = [ln.strip() for ln in gate.read_text(encoding="utf-8").splitlines() if ln.strip().startswith(S.RECORD)]
        m = G.RECORD.fullmatch(lines[-1])
        self.assertIsNotNone(m, lines[-1])
        self.assertEqual(m.group("slug"), f"{S.ORG}/{SECRET[1]}")
        # 伏せた記録の行は門の道具が読めない（だから伏せていない記録が要る）
        (masked,) = [f for f in logs.glob("c2-rv-*.log") if not f.name.endswith(".gate.log")]
        self.assertFalse(any(G.RECORD.fullmatch(ln.strip()) for ln in masked.read_text(encoding="utf-8").splitlines()))
        # 出力は道だけを示し、 名前を出さない。 名前を出してよい Repository には作らない
        self.assertIn(str(gate), out)
        self.assertNoSecret(out)
        self.assertEqual(list(logs.glob("dd-rv-*.gate.log")), [])

    def test_gate_log_of_the_previous_head_goes_before_the_next_check(self) -> None:
        # 新しい head の検査が落ちても、 前の head の伏せていない記録を残さない（検査の前に消す。 #387 の Reviewer B）
        logs = self.w.state / "runs" / "github-97" / "logs"
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        self.assertEqual(len(list(logs.glob("c2-rv-*.gate.log"))), 1)
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))
        self.w.rv_fail = {SECRET[1]}
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 1)
        self.assertEqual(list(logs.glob("*.gate.log")), [])
        self.assertNotIn("rv_gate_logs", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["c2"])

    def test_gate_log_is_not_written_when_the_record_cannot_pass_the_gate(self) -> None:
        # PASS でも、 基準を含まない・道具が正本と違う記録は門に渡せないので作らない（書くのは確かめの後。 #387 の Reviewer A）
        logs = self.w.state / "runs" / "github-97" / "logs"
        for variant in (("いいえ", "正本と同じ"), ("はい", "正本と違う")):
            self.w.rv_line = {SECRET[1]: variant}
            self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 1, variant)
            self.assertEqual(list(logs.glob("*.gate.log")), [], variant)

    def test_missing_gate_log_reruns_the_check(self) -> None:
        # 前の版の道具で検査を済ませた同期（状態に門のための記録の名前が無い）は、 同じ head でも検査を流し直して作る。
        # 無いファイルの道を示さない（#387 の Reviewer A・B）
        logs = self.w.state / "runs" / "github-97" / "logs"
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        (gate,) = logs.glob("c2-rv-*.gate.log")
        gate.unlink()
        state = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        state["targets"]["c2"].pop("rv_gate_logs")
        self.w.state_file().write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        before = len(self.w.rv_calls)
        code, out = self.w.main("apply", "--source", "97", "--only", "c2")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.w.rv_calls), before + 1)
        self.assertTrue(gate.is_file())
        self.assertIn(str(gate), out)
        # あれば流し直さない
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        self.assertEqual(len(self.w.rv_calls), before + 1)

    def test_gate_log_is_cleaned_for_closed_and_pr_less_syncs(self) -> None:
        # 閉じた同期と、 PR ができる前に止まった同期の片付けでも消す（検査の作業の置き場が先に無くなっていても）
        logs = self.w.state / "runs" / "github-97" / "logs"
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        for kind in ("closed", "no-pr"):
            if not list(logs.glob("c2-rv-*.gate.log")):
                self.w.main("apply", "--source", "97", "--only", "c2")
            self.assertEqual(len(list(logs.glob("c2-rv-*.gate.log"))), 1, kind)
            state = json.loads(self.w.state_file().read_text(encoding="utf-8"))
            st = state["targets"]["c2"]
            st.pop("rv_work", None)                              # 検査の作業の置き場だけが先に片付いた形
            if kind == "closed":
                self.w.db["prs"][f"{S.ORG}/{SECRET[1]}"][0]["state"] = "CLOSED"
            else:
                st.pop("pr", None)
            self.w.state_file().write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            code, out = self.w.main("cleanup", "--source", "97", "--only", "c2")
            self.assertEqual(code, 0, out)
            self.assertEqual(list(logs.glob("*.gate.log")), [], kind)
            self.assertNotIn("rv_gate_logs", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["c2"])
            if kind == "closed":
                self.w.db["prs"][f"{S.ORG}/{SECRET[1]}"][0]["state"] = "OPEN"

    def test_gate_log_does_not_follow_a_link(self) -> None:
        # 門のための記録の道がリンクなら、 たどらずに止まる（リンクの先を書き換えない）
        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td) / "run"
            (run_dir / "logs").mkdir(parents=True)
            outside = Path(td) / "outside.txt"
            outside.write_text("keep\n", encoding="utf-8")
            head = "a" * 40
            (run_dir / "logs" / S._gate_log_name("c1", head)).symlink_to(outside)
            ctx = mock.Mock(run_dir=run_dir, state={})
            t = S.Target(SECRET[0], "c1", "顧客 Repository 1", run_dir / "clone")
            with self.assertRaises(S.Stop) as cm:
                S.write_gate_log(ctx, t, head, f"{S.ORG}/{SECRET[0]}\n")
            self.assertNoSecret(str(cm.exception))
            self.assertEqual(outside.read_text(encoding="utf-8"), "keep\n")

    def test_gate_log_is_not_left_for_a_failed_check_and_is_replaced_and_cleaned(self) -> None:
        logs = self.w.state / "runs" / "github-97" / "logs"
        self.w.rv_fail = {SECRET[1]}
        self.w.main("apply", "--source", "97", "--only", "c2")
        self.assertEqual(list(logs.glob("*.gate.log")), [])           # PASS しない記録は残さない
        self.w.rv_fail = set()
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        (first,) = logs.glob("c2-rv-*.gate.log")
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))                            # 新しい commit（head が変わる）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "c2")[0], 0)
        (second,) = logs.glob("c2-rv-*.gate.log")
        self.assertNotEqual(first.name, second.name)                   # 前の head の物は消す
        pr = self.w.db["prs"][f"{S.ORG}/{SECRET[1]}"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads(SECRET[1])[f"refs/heads/{pr['head']}"])
        self.w.save()
        code, out = self.w.main("cleanup", "--source", "97", "--only", "c2")
        self.assertEqual(code, 0, out)
        self.assertEqual(list(logs.glob("*.gate.log")), [])           # 片付けで消す

    # ------------------------------------------------------------ 束の置き場（--wheelhouse。 #789）
    def _wheelhouse(self, name: str = "case-folder-gamma") -> Path:
        d = self.w.base / name / "wheelhouse"
        d.mkdir(parents=True)
        return d

    def test_wheelhouse_goes_only_to_the_named_alias_and_is_not_kept(self) -> None:
        wh = self._wheelhouse()
        link = self.w.base / "wh-link"
        link.symlink_to(wh)
        code, out = self.w.main("apply", "--source", "97", "--wheelhouse", f"c2={link}")
        self.assertEqual(code, 0, out)
        self.assertNoSecret(out)
        self.assertEqual(self.w.rv_wheelhouses[SECRET[1]], link, "名指しした別名の検査にだけ渡す")
        others = {n: w for n, w in self.w.rv_wheelhouses.items() if n != SECRET[1]}
        self.assertTrue(others)
        self.assertEqual(set(others.values()), {None}, "ほかの別名の検査には渡さない")
        # 道（渡したままの形も、 リンクをたどった形も）は、 状態・本文・記録・門のための記録・出力に残さない
        self.assertNotIn("case-folder-gamma", out)
        self.assertNotIn("wh-link", out)
        run = self.w.state / "runs" / "github-97"
        for f in run.rglob("*"):
            if f.is_file() and not f.is_symlink() and "/wt/" not in str(f) and "/clones/" not in str(f):
                body = f.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn("case-folder-gamma", body, f.name)
                self.assertNotIn("wh-link", body, f.name)
        gate = list((run / "logs").glob("*.gate.log"))
        self.assertTrue(gate, "名前を伏せる Repository の門のための記録はある")
        self.assertIn(S.WHEELHOUSE_WORD, gate[0].read_text(encoding="utf-8"))
        for pr in self.w.db["prs"].values():
            self.assertNotIn("case-folder-gamma", pr[0]["body"])

    def test_wheelhouse_is_checked_before_anything_is_made(self) -> None:
        wh = self._wheelhouse()
        f = self.w.base / "a-file"
        f.write_text("x", encoding="utf-8")
        cases = (
            (["c2"], "「<別名>=<道>」の形"),
            ([f"c2="], "「<別名>=<道>」の形"),
            ([f"={wh}"], "「<別名>=<道>」の形"),
            ([f"zz={wh}"], "別名 zz は今回の対象にありません"),
            ([f"c2={wh}", f"c2={wh}"], "別名 c2 を 2 回渡しました"),
            (["c2=case-folder-gamma/wheelhouse"], "絶対の道ではありません"),
            ([f"c2={f}"], "dir ではありません"),
            ([f"c2={self.w.base / 'missing'}"], "dir ではありません"),
        )
        for items, word in cases:
            with self.subTest(items=items):
                argv = ["apply", "--source", "97"]
                for it in items:
                    argv += ["--wheelhouse", it]
                code, out = self.w.main(*argv)
                self.assertEqual(code, 2, out)
                self.assertIn(word, out)
                self.assertNotIn("case-folder-gamma", out, "止まる文に道を出さない")
                self.assertNotIn(str(f), out)
                self.assertEqual(self.w.rv_calls, [])
                self.assertEqual(self.w.db["issues"], {}, "Issue を作る前に止まる")
                # 一覧を読む段の命令の記録（logs/）は前からできる。 状態のファイルと作業ツリーは作らない
                run = self.w.state / "runs" / "github-97"
                self.assertFalse((run / "state.json").exists(), "状態を書く前に止まる")
                self.assertFalse((run / "wt").exists(), "作業ツリーを作る前に止まる")

    def test_wheelhouse_must_name_an_alias_left_by_only(self) -> None:
        wh = self._wheelhouse()
        code, out = self.w.main("apply", "--source", "97", "--only", "dd", "--wheelhouse", f"c2={wh}")
        self.assertEqual(code, 2, out)
        self.assertIn("別名 c2 は今回の対象にありません", out)
        self.assertEqual(self.w.rv_calls, [])

    def test_wheelhouse_is_not_taken_by_plan_or_cleanup(self) -> None:
        wh = self._wheelhouse()
        for cmd in ("plan", "cleanup"):
            with self.subTest(cmd=cmd), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    self.w.main(cmd, "--source", "97", "--wheelhouse", f"c2={wh}")

    def test_hide_wheelhouse_hides_both_forms_and_leaves_other_text(self) -> None:
        wh = self._wheelhouse()
        link = self.w.base / "wh-link"
        link.symlink_to(wh)
        text = f"a {link} b {os.path.realpath(link)} c\n記録の行\n"
        self.assertEqual(S.hide_wheelhouse(text, link), f"a {S.WHEELHOUSE_WORD} b {S.WHEELHOUSE_WORD} c\n記録の行\n")
        self.assertEqual(S.hide_wheelhouse(text, None), text)

    def test_default_rv_passes_the_wheelhouse_only_when_given(self) -> None:
        root = self.w.base / "fake-canon"
        (root / "scripts" / "ci").mkdir(parents=True)
        (root / "scripts" / "ci" / "run_required_verification.py").write_text(
            "import sys\nprint(sys.argv[1:])\n", encoding="utf-8")
        work = self.w.base / "rv-work-y"
        work.mkdir()
        wh = self._wheelhouse()
        rc, text = S.default_rv(root)(self.w.base, "0" * 40, work, wheelhouse=wh)
        self.assertEqual(rc, 0)
        self.assertIn(f"'--wheelhouse', '{wh}'", text)
        rc, text = S.default_rv(root)(self.w.base, "0" * 40, work)
        self.assertEqual(rc, 0)
        self.assertNotIn("--wheelhouse", text)

    def test_default_rv_does_not_write_the_raw_output(self) -> None:
        # 正本の検査の道具の出力は、 ファイルに書かずに受け取る（途中で止めても、 伏せる前の記録が残らない）
        root = self.w.base / "fake-canon"
        (root / "scripts" / "ci").mkdir(parents=True)
        (root / "scripts" / "ci" / "run_required_verification.py").write_text(
            f"import sys\nprint('{S.ORG}/{SECRET[0]}', sys.argv[1:])\n", encoding="utf-8")
        before = sorted(self.w.base.rglob("*"))
        work = self.w.base / "rv-work-x"
        work.mkdir()
        before = sorted(self.w.base.rglob("*"))
        rc, text = S.default_rv(root)(self.w.base, "0" * 40, work)
        self.assertEqual(rc, 0)
        self.assertIn(SECRET[0], text)
        self.assertIn(f"'--work', '{work}'", text, "検査の道具に作業の置き場を渡す")
        self.assertEqual(sorted(self.w.base.rglob("*")), before)

    def test_existing_state_dir_keeps_its_mode(self) -> None:
        self.w.state.mkdir(mode=0o755)
        os.chmod(self.w.state, 0o755)
        code, out = self.w.main("plan")
        self.assertEqual(code, 2)
        self.assertIn("本人だけが読める dir", out)
        self.assertEqual(self.w.state.stat().st_mode & 0o777, 0o755)
        self.assertEqual(list(self.w.state.iterdir()), [])
        os.chmod(self.w.state, 0o700)
        self.assertEqual(self.w.main("plan")[0], 0)
        self.assertEqual(self.w.state.stat().st_mode & 0o777, 0o700)

    def test_scope_names_the_kinds_of_copies_changed(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97")[0], 0)
        bodies = {n: self.w.db["prs"][f"{S.ORG}/{n}"][0]["body"] for n in ("development-docs", "GDM-inspection")}
        self.assertIn("## 影響範囲\n\nこの Repository の写し（ガードの回帰テスト・ガード）。",
                      bodies["GDM-inspection"])
        self.assertIn("## 影響範囲\n\nこの Repository の写し（ガードの回帰テスト・ガード・"
                      "据え付けの道具・納品書類の作業場所・社内向けの技術仕様書の置き場）。",
                      bodies["development-docs"])
        # 検査の道具は写しでない（正本から流す。 版の記録の検査の写しも各案件で消した後に外した。 #406）
        self.assertFalse([rel for rel in S.SHARED
                          if rel.startswith("scripts/ci/") and rel != "scripts/ci/test_guard_main.sh"])
        # 共通の command と Issue Form の道具は写しでない（個人の設定にリンクで置く。 #405）。 開発の機体の venv の道具も
        # 写しでない（正本から流す。 #406）
        self.assertFalse([rel for rel in S.SHARED if rel.startswith((".claude/commands/", ".claude/scripts/", "dev/"))])
        a = S.Analysis("x", files=[("deploy/bundle/install_set.py", "old")])
        self.assertEqual(S.scope(a), "この Repository の写し（据え付けの道具）。")
        a = S.Analysis("x", files=[("docs/マニュアル_仕様書/.gitignore", "old")])
        self.assertEqual(S.scope(a), "この Repository の写し（納品書類の作業場所）。")
        # 社内向けの技術仕様書の置き場の写し（#436）は、 納品書類の作業場所と別の種類で書く
        a = S.Analysis("x", files=[("docs/技術仕様書/.gitignore", "old")])
        self.assertEqual(S.scope(a), "この Repository の写し（社内向けの技術仕様書の置き場）。")
        # どの写しも、 種類の名前が決まっている（「共通のファイル」に落ちない）
        for rel in S.SHARED:
            with self.subTest(rel=rel):
                self.assertNotEqual(S.scope(S.Analysis("x", files=[(rel, "old")])),
                                    "この Repository の写し（共通のファイル）。")

    def test_cleanup_removes_only_merged_and_unchanged(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm,dd")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        def pdm_pr() -> dict:                      # main() の後は gh の記録を読み直すので、 その都度引く
            return self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pdm_br = pdm_pr()["head"]
        # まだ merge されていない Pull Request には触らない
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("まだ merge されていない", out)
        self.assertTrue(self.w.wt("pdm").exists())
        # merge された head と作業ツリーの先頭が違えば、 片付けない
        pdm_pr().update(state="MERGED", headRefOid="0" * 40)
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("merge された head と違います", out)
        self.assertTrue(self.w.wt("pdm").exists())
        # commit していない変更があれば、 片付けない
        pdm_pr()["headRefOid"] = self.w.remote_heads("GDM-inspection")[f"refs/heads/{pdm_br}"]
        (self.w.wt("pdm") / "scratch.txt").write_text("x\n", encoding="utf-8")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("commit していない変更", out)
        (self.w.wt("pdm") / "scratch.txt").unlink()
        # merge されて、 先頭が同じなら片付ける。 リモートの Branch には触らない
        code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertIn("片付けた", out)
        self.assertNoSecret(out)
        self.assertFalse(self.w.wt("pdm").exists())
        self.assertEqual(git("-C", clone, "branch", "--list", pdm_br), "")
        self.assertIn(f"refs/heads/{pdm_br}", self.w.remote_heads("GDM-inspection"))
        self.assertTrue(self.w.wt("dd").exists(), "merge されていない development-docs は残す")

    def test_cleanup_sees_untracked_files_whatever_the_git_config(self) -> None:
        # status.showUntrackedFiles=no でも、 追跡していないファイルのある作業ツリーは片付けない
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        git("-C", clone, "config", "status.showUntrackedFiles", "no")
        (self.w.wt("pdm") / "notes.txt").write_text("x\n", encoding="utf-8")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("commit していない変更", out)
        self.assertTrue((self.w.wt("pdm") / "notes.txt").exists())

    def test_cleanup_keeps_a_worktree_with_ignored_files(self) -> None:
        # git worktree remove は --force が無くても Git で外した物を黙って消すので、 それがあれば片付けない（#437）。
        # status.showUntrackedFiles=no でも同じ
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        git("-C", clone, "config", "status.showUntrackedFiles", "no")
        exclude = Path(git("-C", clone, "rev-parse", "--git-common-dir"))
        if not exclude.is_absolute():
            exclude = clone / exclude
        exclude = exclude / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a", encoding="utf-8") as f:
            f.write("*.docx\n")
        kept = self.w.wt("pdm") / "out.docx"
        kept.write_text("x\n", encoding="utf-8")
        self.assertEqual(git("-C", self.w.wt("pdm"), "status", "--porcelain"), "", "ふつうの status には出ない")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("Git で外した物", out)
        self.assertIn("人に知らせ、 扱いは人が決める〔Agent は消さない・戻さない〕", out)
        self.assertNotIn("out.docx", out, "Git で外した物の名前を出さない")
        self.assertNoSecret(out)
        self.assertTrue(kept.exists(), "Git で外した物は消さない")
        # Git で外した物と追跡していない物が混ざっても、 止まって両方を残す
        mixed = self.w.wt("pdm") / "notes.txt"
        mixed.write_text("x\n", encoding="utf-8")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("commit していない変更", out)
        self.assertTrue(kept.exists() and mixed.exists())
        mixed.unlink()
        self.assertTrue(self.w.wt("pdm").exists())
        # Git で外した物の名前は、 命令の記録にも書かない（#439 の Reviewer A の A-3）
        logs = "".join(f.read_text(encoding="utf-8") for f in self.w.state.rglob("commands.log"))
        self.assertIn("status --porcelain", logs)
        self.assertNotIn("out.docx", logs)
        # 人が要らないと確かめて片付けた後は、 片付ける
        kept.unlink()
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("片付けた", out)
        self.assertFalse(self.w.wt("pdm").exists())

    def _merged_pdm(self) -> Path:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        return self.w.wt("pdm")

    def test_cleanup_keeps_a_worktree_with_changes_hidden_from_status(self) -> None:
        # 変更を status に出さなくする印（skip-worktree・assume-unchanged）の付いたファイルの変更は、 status に出ないまま
        # git worktree remove が消すので、 印があれば片付けない（#440）
        wt = self._merged_pdm()
        for mark in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(mark=mark):
                rel = git("-C", wt, "ls-files").splitlines()[0]
                git("-C", wt, "update-index", mark, rel)
                (wt / rel).write_bytes(b"changed by a person\n")
                self.assertEqual(git("-C", wt, "status", "--porcelain", "--ignored", "--untracked-files=normal"), "")
                code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
                self.assertEqual(code, 1, out)
                self.assertIn("変更を status に出さなくする印", out)
                self.assertIn("扱いは人が決める〔Agent は消さない・戻さない〕", out)
                self.assertNotIn(rel, out)
                self.assertNoSecret(out)
                self.assertEqual((wt / rel).read_bytes(), b"changed by a person\n", "印の付いたファイルの変更を消した")
                logs = "".join(f.read_text(encoding="utf-8") for f in self.w.state.rglob("commands.log"))
                # 確かめの命令（ls-files）の出力（追跡している道）は、 命令の記録に書かない（#439 の Reviewer A の A-2 の形）
                outs = [part.split("\n", 1)[1].split("\n$ ", 1)[0] for part in logs.split("ls-files -v -z  → ")[1:]]
                self.assertTrue(outs)
                self.assertTrue(all(o.strip() == "" for o in outs), outs)
                # 人が確かめて、 印を外して戻した後は、 片付けられる形に戻る
                git("-C", wt, "update-index", mark.replace("--", "--no-"), rel)
                git("-C", wt, "checkout", "--", rel)
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertFalse(wt.exists())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root は読めない dir も読める")
    def test_cleanup_stops_when_git_warns_and_keeps_the_name_out_of_the_log(self) -> None:
        # 読めない dir の中は status に出ないので、 git が警告を出したら片付けない。 警告の文（名前が入る）は記録にも書かない（#440）
        wt = self._merged_pdm()
        locked = wt / "locked-dir-name"
        locked.mkdir()
        (locked / "f").write_text("x\n", encoding="utf-8")
        locked.chmod(0)
        try:
            code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
            self.assertEqual(code, 1, out)
            self.assertIn("git が警告を出しました", out)
            self.assertNotIn("locked-dir-name", out)
            logs = "".join(f.read_text(encoding="utf-8") for f in self.w.state.rglob("commands.log"))
            self.assertNotIn("locked-dir-name", logs)
            self.assertTrue(wt.exists())
        finally:
            locked.chmod(0o700)
        self.assertTrue((locked / "f").exists())

    def test_apply_stops_on_ignored_files_in_the_worktree(self) -> None:
        # 続ける作業ツリーに Git で外した物があれば、 apply も止まる（main の取り込みと写しの書き込みで上書きしうる。 #440）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        wt = self.w.wt("pdm")
        exclude = Path(git("-C", wt, "rev-parse", "--git-common-dir"))
        exclude = (exclude if exclude.is_absolute() else wt / exclude) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a", encoding="utf-8") as f:
            f.write("*.docx\n")
        kept = wt / "out.docx"
        kept.write_text("mine\n", encoding="utf-8")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("Git で外した物", out)
        self.assertEqual(kept.read_text(encoding="utf-8"), "mine\n")

    def _plain_repo(self) -> "tuple[Path, Path, Path]":
        base = Path(tempfile.mkdtemp(dir=self.w.base))
        repo, wt = base / "r", base / "w"
        git("init", "-q", "-b", "main", repo)
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        git("-C", repo, "add", "a.txt")
        git("-C", repo, "commit", "-q", "-m", "i")
        git("-C", repo, "worktree", "add", "-q", "-b", "work", wt)
        return base, repo, wt

    def test_bring_main_checks_before_a_true_merge(self) -> None:
        # main が、 作業ツリーで Git で外した道を追跡し始めたとき、 早送りでない取り込みは --no-overwrite-ignore でも
        # 上書きするので、 取り込む前の確かめで止まる（#440。 #441 の Reviewer の A-1・B-1）
        base, repo, wt = self._plain_repo()
        (wt / "b.txt").write_text("work\n", encoding="utf-8")                # 作業 Branch に自分の commit（早送りにしない）
        git("-C", wt, "add", "b.txt")
        git("-C", wt, "commit", "-q", "-m", "work")
        (repo / "gen.txt").write_text("main\n", encoding="utf-8")
        git("-C", repo, "add", "gen.txt")
        git("-C", repo, "commit", "-q", "-m", "track gen.txt")
        git("-C", repo, "branch", "-f", "--no-track", "stand-in", "main")
        with (repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
            f.write("gen.txt\n")
        (wt / "gen.txt").write_text("mine\n", encoding="utf-8")
        run = S.Runner(base / "commands.log", lambda s: None)
        real = run.__call__

        def as_origin(args, **k):                                           # origin/main の代わりに stand-in を読む
            return real([("stand-in" if a == "origin/main" else a) for a in args], **k)
        with self.assertRaises(S.Stop) as cm:
            S.bring_main(as_origin, wt)
        self.assertIn("Git で外した物", str(cm.exception))
        self.assertEqual((wt / "gen.txt").read_text(encoding="utf-8"), "mine\n")
        self.assertNotIn("gen.txt", (base / "commands.log").read_text(encoding="utf-8"))

    def test_check_worktree_stops_on_shapes_that_status_does_not_show(self) -> None:
        # status に出ずに git worktree remove が消すか辿れなくする形（#440）。 どれも名前を出さず、 記録にも書かない
        def stops(wt: Path, log: Path) -> str:
            with self.assertRaises(S.Stop) as cm:
                S.check_worktree(S.Runner(log, lambda s: None), wt, "片付けません")
            text = str(cm.exception)
            self.assertIn("扱いは人が決める〔Agent は消さない・戻さない〕", text)
            return text
        base, repo, wt = self._plain_repo()
        log = base / "commands.log"
        S.check_worktree(S.Runner(log, lambda s: None), wt, "片付けません")    # ふつうの作業ツリーは通る
        # 根より下の .git という名の物（ファイルと、 Repository でない dir）
        for make in (lambda p: p.write_text("x\n", encoding="utf-8"), lambda p: (p.mkdir(), (p / "keep").write_text("x\n"))):
            nest = wt / "nest-dir-name"
            nest.mkdir()
            make(nest / ".git")
            self.assertIn("`.git` という名の物", stops(wt, log))
            self.assertTrue((nest / ".git").exists())
            shutil.rmtree(nest)
        # fsmonitor
        git("-C", wt, "config", "core.fsmonitor", "/bin/true")
        self.assertIn("fsmonitor", stops(wt, log))
        git("-C", wt, "config", "--unset", "core.fsmonitor")
        # 初期化していない submodule
        sha = git("-C", repo, "rev-parse", "HEAD")
        git("-C", wt, "update-index", "--add", "--cacheinfo", f"160000,{sha},sm-dir-name")
        git("-C", wt, "commit", "-q", "-m", "gitlink")
        (wt / "sm-dir-name").mkdir(exist_ok=True)
        (wt / "sm-dir-name" / "x.txt").write_text("mine\n", encoding="utf-8")
        self.assertIn("submodule", stops(wt, log))
        git("-C", wt, "reset", "-q", "--hard", "HEAD~1")
        shutil.rmtree(wt / "sm-dir-name")
        # detached HEAD
        git("-C", wt, "checkout", "-q", "--detach")
        self.assertIn("detached HEAD", stops(wt, log))
        text = log.read_text(encoding="utf-8")
        for name in ("nest-dir-name", "sm-dir-name", "a.txt"):
            self.assertNotIn(name, text)

    def _stops(self, run, wt: Path) -> str:
        with self.assertRaises(S.Stop) as cm:
            S.check_worktree(run, wt, "片付けません")
        text = str(cm.exception)
        self.assertIn("扱いは人が決める〔Agent は消さない・戻さない〕", text)
        return text

    def test_check_worktree_stops_on_records_only_the_worktree_has(self) -> None:
        # 作業ツリーだけが持つ Git の記録は、 git worktree remove が消し、 外すと辿れなくなる（#442）。
        # amend・reset の前の commit は Branch の reflog に残るので止まらない
        base, repo, wt = self._plain_repo()
        log = base / "commands.log"
        run = S.Runner(log, lambda s: None)
        (wt / "b.txt").write_text("b\n", encoding="utf-8")
        git("-C", wt, "add", "b.txt")
        git("-C", wt, "commit", "-q", "-m", "b")
        git("-C", wt, "commit", "-q", "--amend", "-m", "b2")
        git("-C", wt, "reset", "-q", "--hard", "HEAD~1")
        S.check_worktree(run, wt, "片付けません")
        # detached HEAD で作り、 Branch に戻った commit
        git("-C", wt, "checkout", "-q", "--detach")
        (wt / "d.txt").write_text("d\n", encoding="utf-8")
        git("-C", wt, "add", "d.txt")
        git("-C", wt, "commit", "-q", "-m", "d")
        git("-C", wt, "checkout", "-q", "work")
        self.assertIn("作業ツリーの reflog にだけある commit", self._stops(run, wt))
        git("-C", wt, "branch", "keep-d", "HEAD@{1}")                        # Branch から辿れれば通る
        S.check_worktree(run, wt, "片付けません")
        # 2 回の rebase: 1 回目の途中の pick は HEAD の reflog にだけ残るが、 Branch の reflog の項の祖先なので通る
        # （#443 の Reviewer A の MAJOR-1）
        for n in ("r1", "r2"):
            (wt / f"{n}.txt").write_text(f"{n}\n", encoding="utf-8")
            git("-C", wt, "add", f"{n}.txt")
            git("-C", wt, "commit", "-q", "-m", n)
        for n in ("m1", "m2"):
            (repo / f"{n}.txt").write_text(f"{n}\n", encoding="utf-8")
            git("-C", repo, "add", f"{n}.txt")
            git("-C", repo, "commit", "-q", "-m", n)
            git("-C", wt, "rebase", "-q", "main")
        S.check_worktree(run, wt, "片付けません")
        # 作業ツリーだけの ref
        for ref in ("refs/worktree/keep", "refs/bisect/bad", "refs/rewritten/x"):
            git("-C", wt, "update-ref", ref, "HEAD")
            self.assertIn("作業ツリーだけの ref", self._stops(run, wt))
            git("-C", wt, "update-ref", "-d", ref)
        # 途中で止まった操作の印（並びは決まった値で照らす。 道具の並びから外すと落ちる）
        self.assertEqual(S.IN_PROGRESS, ("rebase-apply", "rebase-merge", "MERGE_HEAD", "MERGE_AUTOSTASH",
                                         "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START", "BISECT_LOG", "sequencer",
                                         "NOTES_MERGE_PARTIAL", "NOTES_MERGE_REF"))
        head = git("-C", wt, "rev-parse", "HEAD")
        for name in S.IN_PROGRESS:
            p = Path(git("-C", wt, "rev-parse", "--git-path", name))
            p = p if p.is_absolute() else wt / p
            if name in ("rebase-apply", "rebase-merge", "sequencer", "NOTES_MERGE_PARTIAL"):
                p.mkdir()
            else:
                p.write_text((head if name.endswith("_HEAD") else "work") + "\n", encoding="utf-8")
            self.assertIn("途中で止まった git の操作", self._stops(run, wt), name)
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        S.check_worktree(run, wt, "片付けません")
        self.assertNotIn("d.txt", log.read_text(encoding="utf-8"))

    def test_check_worktree_reads_names_and_fsmonitor_like_git(self) -> None:
        # core.ignorecase の下では git が .GIT なども読み飛ばすので、 名前は大文字小文字を問わずに見る。 fsmonitor は
        # git が切る値（大文字小文字を問わない false・no・off・0 と、 空の値）だけで進み、 値の無い形（使う）では止まる（#442）
        base, repo, wt = self._plain_repo()
        run = S.Runner(base / "commands.log", lambda s: None)
        git("-C", wt, "config", "core.ignorecase", "true")
        (wt / "x-dir").mkdir()
        (wt / "x-dir" / ".GIT").write_text("x\n", encoding="utf-8")
        self.assertIn("`.git` という名の物", self._stops(run, wt))
        shutil.rmtree(wt / "x-dir")
        (wt / ".Git").write_text("x\n", encoding="utf-8")                   # 根でも、 その名のとおりの .git でなければ
        self.assertIn("`.git` という名の物", self._stops(run, wt))
        (wt / ".Git").unlink()
        git("-C", wt, "config", "--unset", "core.ignorecase")
        for v in ("off", "0", "No", "FALSE", ""):
            git("-C", wt, "config", "core.fsmonitor", v)
            S.check_worktree(run, wt, "片付けません")
        git("-C", wt, "config", "--unset-all", "core.fsmonitor")
        with (repo / ".git" / "config").open("a", encoding="utf-8") as f:   # 値の無い形（git は真と読む）
            f.write("[core]\n\tfsmonitor\n")
        self.assertIn("fsmonitor", self._stops(run, wt))
        git("-C", wt, "config", "--unset-all", "core.fsmonitor")
        git("-C", wt, "config", "core.fsmonitor", "False ")                 # 真偽で読めない値は hook の道（git は使う）
        self.assertIn("fsmonitor", self._stops(run, wt))
        git("-C", wt, "config", "--unset-all", "core.fsmonitor")
        S.check_worktree(run, wt, "片付けません")

    def test_check_worktree_stops_when_a_check_fails(self) -> None:
        # 確かめの命令が失敗したか標準エラーに何か出したら、 進まずに止まる（#441 の Reviewer A の A-3）
        base, repo, wt = self._plain_repo()
        git("-C", wt, "checkout", "-q", "--detach")                          # rev-list まで届く形を作る
        (wt / "d.txt").write_text("d\n", encoding="utf-8")
        git("-C", wt, "add", "d.txt")
        git("-C", wt, "commit", "-q", "-m", "d")
        git("-C", repo, "update-ref", "refs/keep/d", git("-C", wt, "rev-parse", "HEAD"))   # ref から辿れる（Branch の reflog には無い）
        git("-C", wt, "checkout", "-q", "work")
        git("-C", wt, "config", "core.fsmonitor", "false")                   # 真偽で読み直す所まで届く形
        real = S.Runner(base / "commands.log", lambda s: None)
        S.check_worktree(real, wt, "片付けません")
        refs = ("for-each-ref", "--format=%(refname)", "refs/worktree")
        heads = ("for-each-ref", "--format=%(refname)", "refs/heads")
        every = ("for-each-ref", "--format=%(objectname)")
        head_log = ("log", "-g", "--format=%H", "HEAD")
        branch_log = ("log", "-g", "--format=%H", "--stdin")
        as_bool = ("config", "--get", "--type=bool")
        cases = [(("config", "--get", "core.fsmonitor"), 2, "", None), (as_bool, 128, "", None),
                 (as_bool, 0, "warning: x", None), (("status",), 1, "", None), (("status",), 0, "warning: x", None),
                 (("ls-files", "-v"), 1, "", None), (("ls-files", "-v"), 0, "warning: x", None),
                 (("ls-files", "-s"), 1, "", None), (("ls-files", "-s"), 0, "warning: x", None)]
        cases += [(key, rc, err, None) for key in (("rev-parse", "--absolute-git-dir"), refs, heads, every,
                                                   ("rev-parse", "--git-path"), head_log, branch_log, ("rev-list",))
                  for rc, err in ((1, ""), (0, "warning: x"))]
        cases += [(("rev-parse", "--absolute-git-dir"), 0, "", ""),          # git dir の道が出ない
                  (("rev-parse", "--git-path"), 0, "", "short"),             # 印の道の数が合わない
                  (("rev-list",), 0, "", "x\n")]                             # 数が出ない
        for key, rc, err, out in cases:
            def run(args, _key=key, _rc=rc, _err=err, _out=out, **k):
                r = real(args, **k)
                if tuple(str(a) for a in args[3:3 + len(_key)]) == _key:
                    if _out == "short":
                        return S.Result(0, "\n".join(r.out.splitlines()[1:]) + "\n", r.err)
                    return S.Result(_rc, r.out if _out is None else _out, _err or r.err)
                return r
            with self.subTest(key=key, rc=rc, err=err, out=out):
                self._stops(run, wt)
        with mock.patch.object(S, "nested_git", lambda root: None):          # 名前をたどれない dir がある
            self.assertIn("名前をたどれない dir", self._stops(real, wt))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root は読めない物も読める")
    def test_check_worktree_stops_on_an_unreadable_git_dir(self) -> None:
        # 読めない reflog や ref の dir は、 git が終了コード 0 で黙って読み飛ばすので、 git dir の中を先に見る（#442。
        # development-docs#1046 の Reviewer B の 2 回目の MINOR-2）
        base, repo, wt = self._plain_repo()
        run = S.Runner(base / "commands.log", lambda s: None)
        gd = Path(git("-C", wt, "rev-parse", "--absolute-git-dir"))
        git("-C", wt, "update-ref", "refs/worktree/keep", "HEAD")
        for p, mode in ((gd / "logs" / "HEAD", 0o644), (gd / "refs" / "worktree", 0o755)):
            p.chmod(0)
            try:
                self.assertIn("git dir に、 読めない物か symlink", self._stops(run, wt), p.name)
            finally:
                p.chmod(mode)
        git("-C", wt, "update-ref", "-d", "refs/worktree/keep")
        S.check_worktree(run, wt, "片付けません")

    def test_check_worktree_stops_on_a_link_in_the_git_dir(self) -> None:
        # git は作業ツリーごとの git dir に symlink を作らず、 symlink の先の読めない物も黙って読み飛ばすので、 symlink が
        # あれば止まる（中はたどらない。 #443 の Reviewer B の 3 回目の MINOR-1）
        base, repo, wt = self._plain_repo()
        run = S.Runner(base / "commands.log", lambda s: None)
        gd = Path(git("-C", wt, "rev-parse", "--absolute-git-dir"))
        S.check_worktree(run, wt, "片付けません")
        (base / "elsewhere").mkdir()
        for target in (base / "nowhere", base / "elsewhere"):               # 壊れた symlink も、 dir への symlink も
            (gd / "logs" / "link").symlink_to(target)
            try:
                self.assertIn("git dir に、 読めない物か symlink", self._stops(run, wt), target.name)
            finally:
                (gd / "logs" / "link").unlink()
        S.check_worktree(run, wt, "片付けません")

    def test_nested_git_reads_names_only_and_does_not_follow_links(self) -> None:
        base = Path(tempfile.mkdtemp(dir=self.w.base))
        root, out = base / "root", base / "outside"
        (out / "inner" / ".git").mkdir(parents=True)
        root.mkdir()
        (root / ".git").write_text("gitdir: x\n", encoding="utf-8")
        (root / "sub").mkdir()
        (root / "link-out").symlink_to(out)                                  # 外の .git へは降りない
        (root / "sub" / "loop").symlink_to(root)                             # 輪でも終わる
        self.assertIs(S.nested_git(root), False)
        (root / "sub" / ".Git").write_text("x\n", encoding="utf-8")
        self.assertIs(S.nested_git(root), True)
        (root / "sub" / ".Git").unlink()
        if os.geteuid() != 0:
            (root / "sub" / "closed").mkdir()
            (root / "sub" / "closed").chmod(0)
            try:
                self.assertIsNone(S.nested_git(root))
            finally:
                (root / "sub" / "closed").chmod(0o700)

    def test_cleanup_checks_the_origin_and_the_branch_shape(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        # clone の push 先が違えば、 片付けない
        git("-C", clone, "remote", "set-url", "--push", "origin", self.w.remotes / "development-docs.git")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("clone の origin が違います", out)
        self.assertTrue(self.w.wt("pdm").exists())
        git("-C", clone, "remote", "set-url", "--push", "origin", self.w.remotes / "GDM-inspection.git")
        # 状態の Branch が作業 Branch の形でなければ、 片付けない
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        st["targets"]["pdm"]["branch"] = "main"
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("作業 Branch の形", out)
        self.assertTrue(self.w.wt("pdm").exists())

    def test_apply_does_not_touch_a_closed_or_cleaned_sync(self) -> None:
        # merge 済み（閉じた）同期の Pull Request に、 流し直しで push・本文の書き換えをしない
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        br = pr["head"]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{br}"])
        body = pr["body"]
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))                     # 正本が進み、 新しい commit が要る形
        heads = self.w.remote_heads("GDM-inspection")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("もう開いていません", out)
        self.assertEqual(self.w.remote_heads("GDM-inspection"), heads)
        self.assertEqual(self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]["body"], body)
        # 片付けた後も同じ
        self.assertEqual(self.w.main("cleanup", "--source", "97", "--only", "pdm")[0], 0)
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn("片付け済み", out)
        self.assertEqual(self.w.remote_heads("GDM-inspection"), heads)

    def test_cleanup_keeps_a_local_branch_that_moved(self) -> None:
        # 作業ツリーが無くても、 ローカルの作業 Branch の先頭が merge された head と違えば消さない
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        br = pr["head"]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{br}"])
        git("-C", clone, "worktree", "remove", self.w.wt("pdm"))
        git("-C", clone, "branch", "-f", br, "origin/main")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1)
        self.assertIn(f"ローカルの {br} の先頭が", out)
        self.assertNotEqual(git("-C", clone, "branch", "--list", br), "")

    def test_apply_sees_untracked_files_in_the_worktree_whatever_the_git_config(self) -> None:
        # status.showUntrackedFiles=no でも、 追跡していないファイルのある作業ツリーでは続けない（#118）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        git("-C", clone, "config", "status.showUntrackedFiles", "no")
        (self.w.wt("pdm") / "notes.txt").write_text("x\n", encoding="utf-8")
        rel = ".claude/hooks/guard-main.sh"
        self.w.canon_commit(rel, v(rel, 3))                     # 正本が進み、 新しい commit が要る形
        heads = self.w.remote_heads("GDM-inspection")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("commit していない変更", out)
        self.assertEqual(self.w.remote_heads("GDM-inspection"), heads)
        self.assertTrue((self.w.wt("pdm") / "notes.txt").exists())

    def test_cleanup_prunes_a_worktree_removed_by_hand(self) -> None:
        # 作業ツリーの dir を手で消しても（登録は残る）、 登録を外してから作業 Branch を消す（#118）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        br = pr["head"]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{br}"])
        shutil.rmtree(self.w.wt("pdm"))
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("片付けた", out)
        self.assertEqual(git("-C", clone, "branch", "--list", br), "")

    def test_cleanup_removes_only_its_own_rv_work(self) -> None:
        # 検査の作業の置き場（伏せていない段ごとの記録）は、 その同期のものだけを消す（#118）
        made = []

        def on_rv(wt):
            made.append(sorted(self.w.work.iterdir())[-1])
        self.w.on_rv = on_rv
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm,dd")[0], 0)
        work_root = self.w.work
        other = work_root / "other"
        other.mkdir()
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        names = {a: st["targets"][a]["rv_work"] for a in ("pdm", "dd")}
        self.assertEqual(len(names["pdm"]), 1)
        for a in ("pdm", "dd"):
            (work_root / names[a][0] / "job-01").mkdir()
            (work_root / names[a][0] / "job-01" / "step.log").write_text("伏せていない記録\n", encoding="utf-8")
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertFalse((work_root / names["pdm"][0]).exists())
        self.assertTrue((work_root / names["dd"][0]).exists(), "merge されていない同期の記録は残す")
        self.assertTrue(other.exists(), "道具が作っていない dir には触らない")
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        self.assertNotIn("rv_work", st["targets"]["pdm"])
        self.assertEqual(len(made), 2)

    def test_rv_work_name_is_saved_before_the_check_runs(self) -> None:
        # 検査を途中で止めても片付けられるよう、 置き場の名前は検査の前に状態に残す（#123 の Reviewer A）
        seen = []

        def on_rv(wt):
            st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
            seen.append(st["targets"]["pdm"].get("rv_work", []))
        self.w.on_rv = on_rv
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(len(seen[0]), 1, "検査の前に、 その検査の置き場の名前が状態にある")
        self.assertTrue((self.w.work / seen[0][0]).is_dir())

    def test_cleanup_does_not_follow_links_in_rv_work(self) -> None:
        # 置き場の中のリンクと、 置き場の根のリンクはたどらない（#123 の Reviewer A・B）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        outside = self.w.base / "outside"
        (outside / "x").mkdir(parents=True)
        (self.w.work / "link").symlink_to(outside / "x")
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        st["targets"]["pdm"]["rv_work"] += ["link", 7, None]
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertTrue((outside / "x").is_dir(), "リンクの先は消さない")

    def test_cleanup_does_not_follow_a_linked_rv_work_root(self) -> None:
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        name = st["targets"]["pdm"]["rv_work"][0]
        real = self.w.base / "real-w"
        self.w.work.rename(real)
        self.w.work.symlink_to(real)
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 2, out)
        self.assertIn("止まりました: 検査の作業の置き場（--work-dir）がリンクです", out)
        self.assertTrue((real / name).is_dir(), "置き場の根がリンクなら、 たどって消さない")
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        self.assertEqual(st["targets"]["pdm"]["rv_work"], [name], "片付けていない名前を状態から消さない")

    def test_a_linked_work_dir_stops_apply_before_anything(self) -> None:
        # 根がリンクなら、 apply はリンクの先に作らず、 何かを作る前に止まる（cleanup が片付けられないため）
        real = self.w.base / "real-w"
        real.mkdir()
        self.w.work.symlink_to(real)
        code, out = self.w.main("apply", "--source", "97")
        self.assertEqual(code, 2, out)
        self.assertIn("止まりました: 検査の作業の置き場（--work-dir）がリンクです", out)
        self.assertEqual(self.w.rv_calls, [])
        self.assertEqual(self.w.db["issues"], {})
        self.assertFalse(self.w.state.exists())
        self.assertEqual(list(real.iterdir()), [])
        # 検査を流さない plan は、 止まらずに注意を出す
        code, out = self.w.main("plan")
        self.assertEqual(code, 0, out)
        self.assertIn("apply と cleanup は止まります", out)
        self.assertEqual(list(real.iterdir()), [])

    def test_cleanup_stops_cleanly_when_rv_work_cannot_be_removed(self) -> None:
        # 消せないときは、 traceback でなく伏せた文で止まり、 流し直すと続きから片付ける（#123 の Reviewer A・B）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        with mock.patch.object(S.shutil, "rmtree", side_effect=PermissionError("x")):
            code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("検査の作業の置き場を消せません（PermissionError", out)
        self.assertNotIn("Traceback", out)
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertEqual([p for p in self.w.work.iterdir()], [])

    def _rv_work(self, alias: str) -> list:
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        return st["targets"][alias].get("rv_work", [])

    def test_cleanup_removes_rv_work_of_a_sync_that_stopped_before_its_pr(self) -> None:
        # 検査が FAIL して Pull Request を作る前に止まった同期も、 検査の作業の置き場だけを片付ける（#125）
        self.w.rv_fail = {"GDM-inspection"}
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm,dd")[0], 1)
        names = self._rv_work("pdm")
        self.assertEqual(len(names), 1)
        work = self.w.work / names[0]
        (work / "job-01").mkdir()
        (work / "job-01" / "step.log").write_text("伏せていない記録\n", encoding="utf-8")
        clone = self.w.state / "clones" / "pdm"
        br = json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["pdm"]["branch"]
        code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertIn("検査の作業の置き場を片付けた", out)
        self.assertNoSecret(out)
        self.assertFalse(work.exists())
        self.assertEqual(self._rv_work("pdm"), [])
        self.assertTrue(self.w.wt("pdm").exists(), "続きに使う作業ツリーは残す")
        self.assertNotEqual(git("-C", clone, "branch", "--list", br), "", "作業 Branch は残す")
        self.assertNotIn("cleaned", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["pdm"])
        self.assertTrue(self._rv_work("dd"), "開いている同期の置き場は残す")
        # 直して流し直すと、 続きから Pull Request まで進む
        self.w.rv_fail = set()
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.w.db["prs"][f"{S.ORG}/GDM-inspection"]), 1)

    def test_cleanup_removes_rv_work_of_a_closed_sync(self) -> None:
        # merge されずに閉じた同期も、 検査の作業の置き場だけを片付ける。 作業ツリーと作業 Branch は残す（#125）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        names = self._rv_work("pdm")
        clone = self.w.state / "clones" / "pdm"
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr["state"] = "CLOSED"
        outside = self.w.base / "outside"
        outside.mkdir()
        (self.w.work / "link").symlink_to(outside)
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        st["targets"]["pdm"]["rv_work"] += ["link", "../../outside"]
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("merge されずに閉じた（検査の作業の置き場を片付けた", out)
        self.assertFalse((self.w.work / names[0]).exists())
        self.assertTrue(outside.is_dir(), "リンクと 1 段でない名前はたどらない（今と同じ条件）")
        self.assertTrue(self.w.wt("pdm").exists())
        self.assertNotEqual(git("-C", clone, "branch", "--list", pr["head"]), "")
        self.assertNotIn("cleaned", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["pdm"])
        # もう一度流しても、 片付けるものが無いと言うだけ
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("merge されずに閉じた（作業ツリーと作業 Branch は触らない）", out)

    def _merged_pdm_work(self) -> Path:
        """merge した同期の、 検査の作業の場所。"""
        self._merged_pdm()
        (name,) = self._rv_work("pdm")
        return self.w.work / name

    def test_cleanup_keeps_rv_work_that_a_check_still_uses(self) -> None:
        # 同期の道具の親だけが止まると、 子の検査の道具が流れ続けうるので、 その作業の場所を消さない（#432）
        work = self._merged_pdm_work()
        (work / "job-01").mkdir()
        tool = "/somewhere/scripts/ci/run_required_verification.py"
        for argv, cwd in (([sys.executable, tool, "/wt", "--head", "0" * 40, "--work", str(work)], None),
                          ([sys.executable, tool, "/wt", f"--work={work}"], None),
                          (["python3", "-m", "pytest"], work / "job-01")):       # 検査の道具が止まった後も流れる段
            with self.subTest(argv=argv):
                self.w.process(argv, cwd=cwd)
                code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
                self.assertEqual(code, 1, out)
                self.assertIn("まだ流れている検査が使っています", out)
                self.assertTrue(work.is_dir())
                self.assertEqual(self._rv_work("pdm"), [work.name], "片付けていない名前を状態から消さない")
                self.w.clear_processes()
        # ほかの作業の場所で流れている検査と、 検査の道具でない process は止めない
        self.w.process([sys.executable, tool, "/wt", "--work", str(self.w.work / "zzzz")])
        self.w.process(["less", str(work / "logs" / "summary.json")])
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertFalse(work.exists())

    def test_cleanup_keeps_rv_work_when_processes_cannot_be_read(self) -> None:
        work = self._merged_pdm_work()
        shutil.rmtree(self.w.proc)
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("確かめられません", out)
        self.assertTrue(work.is_dir())

    def test_the_real_process_list_is_read(self) -> None:
        # 本物の process の一覧で、 今の dir が作業の場所の下の process を見つける（自分の process は数えない）
        work = self.w.base / "rv-work-y"
        work.mkdir()
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], cwd=work)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertTrue(S.work_in_use(work))
        p.kill()
        p.wait()
        self.assertFalse(S.work_in_use(work))

    def test_ctrl_c_waits_for_the_check_to_clean_up(self) -> None:
        # Ctrl-C で止めたとき、 子の検査の道具の後始末を強く止めない（subprocess.run は子をすぐ SIGKILL した。 #432）。
        # 端末の Ctrl-C（組の全部）と、 親だけに送った合図（子へは SIGTERM を送る）の両方
        root = self.w.base / "fake-canon"
        (root / "scripts" / "ci").mkdir(parents=True)
        (root / "scripts" / "ci" / "run_required_verification.py").write_text(FAKE_SLOW_RV, encoding="utf-8")
        harness = self.w.base / "harness.py"
        harness.write_text(HARNESS.format(tool=str(TOOL)), encoding="utf-8")
        for whole_group in (True, False):
            with self.subTest(whole_group=whole_group):
                work = self.w.base / f"rv-work-{whole_group}"
                work.mkdir()
                p = subprocess.Popen([sys.executable, str(harness), str(root), str(work)], start_new_session=True,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.addCleanup(lambda p=p: p.poll() is None and os.killpg(p.pid, 9))
                for _ in range(200):
                    if (work / "started").exists():
                        break
                    time.sleep(0.05)
                self.assertTrue((work / "started").exists())
                if whole_group:
                    os.killpg(p.pid, signal.SIGINT)
                else:
                    os.kill(p.pid, signal.SIGINT)
                self.assertEqual(p.wait(timeout=60), 3, "子が終わってから KeyboardInterrupt で止まる")
                self.assertTrue((work / "cleaned").exists(), "子の後始末が終わっている")
                self.assertFalse((work / "job-01").exists())

    def test_cleanup_keeps_rv_work_of_an_open_sync(self) -> None:
        # 開いている同期（まだ merge されていない）の置き場は、 今までどおり消さない
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        names = self._rv_work("pdm")
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertIn("まだ merge されていない", out)
        self.assertTrue((self.w.work / names[0]).is_dir())
        self.assertEqual(self._rv_work("pdm"), names)

    def test_one_repository_stopping_keeps_its_rv_work_and_others_go_on(self) -> None:
        # 複数の Repository の片付けの途中の 1 つが止まっても、 その Repository の置き場の名前は状態に残り、
        # ほかの Repository は片付き、 流し直すと続きから片付ける（#125）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "dd,pdm,c2")[0], 0)
        names = {a: self._rv_work(a) for a in ("dd", "pdm", "c2")}
        for a, repo in (("dd", "development-docs"), ("pdm", "GDM-inspection"), ("c2", SECRET[1])):
            pr = self.w.db["prs"][f"{S.ORG}/{repo}"][0]
            pr.update(state="MERGED", headRefOid=self.w.remote_heads(repo)[f"refs/heads/{pr['head']}"])
        real = shutil.rmtree
        stuck = self.w.work / names["pdm"][0]

        def rmtree(p, *a, **k):
            if Path(p) == stuck:
                raise PermissionError("x")
            return real(p, *a, **k)
        with mock.patch.object(S.shutil, "rmtree", side_effect=rmtree):
            code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 1, out)
        self.assertNoSecret(out)
        self.assertRegex(out, r"pdm +GDM-inspection: 止まりました — 検査の作業の置き場を消せません")
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]
        self.assertEqual(st["pdm"].get("rv_work"), names["pdm"], "止まった Repository の置き場の名前は残る")
        self.assertNotIn("cleaned", st["pdm"])
        self.assertTrue(stuck.is_dir())
        for a in ("dd", "c2"):
            self.assertNotIn("rv_work", st[a], a)
            self.assertIn("cleaned", st[a], a)
            self.assertFalse((self.w.work / names[a][0]).exists(), a)
        code, out = self.w.main("cleanup", "--source", "97")
        self.assertEqual(code, 0, out)
        self.assertFalse(stuck.exists())
        self.assertIn("cleaned", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["pdm"])

    def test_apply_and_cleanup_do_not_run_at_the_same_time(self) -> None:
        # 同じ --source の apply か cleanup が流れている間は、 もう一方は何もせずに止まる（#125）
        self.w.rv_fail = {"GDM-inspection"}
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 1)
        names = self._rv_work("pdm")
        run_dir = self.w.state / "runs" / "github-97"
        with open(run_dir / "lock", "a", encoding="utf-8") as f:
            try:                                            # 待たない（放されていなければ、 すぐ落ちる）
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.fail("前に流した main が、 返った後も錠を放していない")
            for cmd in ("cleanup", "apply"):
                with self.subTest(cmd=cmd):
                    code, out = self.w.main(cmd, "--source", "97", "--only", "pdm")
                    self.assertEqual(code, 2, out)
                    self.assertIn("同じ --source の apply か cleanup が流れています", out)
            self.assertTrue((self.w.work / names[0]).is_dir())
            self.assertEqual(self._rv_work("pdm"), names)
        # 放した後は流せる（main は返るときに錠を放すので、 続けて流せる）
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.w.work / names[0]).exists())
        self.assertEqual(self.w.main("cleanup", "--source", "97", "--only", "pdm")[0], 0)

    def _lock_is_held(self) -> bool:
        """同じ --source の錠を、 待たずに取ろうとする（取れたら放して False）。"""
        with open(self.w.state / "runs" / "github-97" / "lock", "a", encoding="utf-8") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(f, fcntl.LOCK_UN)
            return False

    def test_the_lock_is_held_while_apply_and_cleanup_work(self) -> None:
        # 錠は、 apply の検査の間も cleanup の片付けの間も取られたまま（取ってすぐ放す形にしない。 #129 の Reviewer A）
        held = []
        self.w.on_rv = lambda wt: held.append(("apply", self._lock_is_held()))
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        real = shutil.rmtree

        def rmtree(p, *a, **k):
            held.append(("cleanup", self._lock_is_held()))
            return real(p, *a, **k)
        with mock.patch.object(S.shutil, "rmtree", side_effect=rmtree):
            code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertEqual({k for k, _ in held}, {"apply", "cleanup"}, held)
        self.assertTrue(all(v for _, v in held), f"作業の途中で錠が放されている: {held}")
        self.assertFalse(self._lock_is_held(), "返った後は放す")

    def test_the_lock_is_taken_before_the_state_is_read(self) -> None:
        # 錠は状態を読む前に取る（読んだ後に取ると、 ほかの流れが書き換える前の状態で続けうる。 #129 の Reviewer A）。
        # 読めば壊れる状態を置き、 錠を持ったまま流して、 読まずに止まることを見る
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        self.w.state_file().write_text("{", encoding="utf-8")
        with open(self.w.state / "runs" / "github-97" / "lock", "a", encoding="utf-8") as f:
            try:                                            # 待たない（放されていなければ、 すぐ落ちる）
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.fail("前に流した main が、 返った後も錠を放していない")
            for cmd in ("cleanup", "apply"):
                with self.subTest(cmd=cmd):
                    try:
                        code, out = self.w.main(cmd, "--source", "97", "--only", "pdm")
                    except ValueError:
                        self.fail(f"{cmd} が、 錠を取る前に状態を読んだ")
                    self.assertEqual(code, 2, out)
                    self.assertIn("同じ --source の apply か cleanup が流れています", out)

    def _merge_pdm(self) -> None:
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])

    def test_rv_work_is_under_the_work_dir_whatever_the_state_dir(self) -> None:
        # 状態の置き場の道が長くても（#226 では 44 バイトで落ちた。 前の目安の 50 バイトも超える道にする）、
        # 検査の作業の場所は、 状態の置き場と別の --work-dir の直下に短い名前で作り、 根と名前を状態に残す
        self.w.state = self.w.base / ("state-" + "s" * 80)
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        (work,) = self.w.rv_works
        self.assertNotIn(self.w.state, work.parents)
        self.assertFalse((self.w.state / "w").exists(), "状態の置き場の中には作らない")
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        self.assertEqual(st["rv_work_root"], str(self.w.work))
        self.assertEqual(st["targets"]["pdm"]["rv_work"], [work.name])

    def test_a_long_work_dir_stops_apply_before_anything(self) -> None:
        # 作業の置き場の道が長すぎるなら、 注意だけで済ませず、 状態の置き場・clone・Issue・検査の前に止まる（#226）
        self.w.work = self.w.base / ("w" * 120)
        code, out = self.w.main("apply", "--source", "97", real_limit=True)
        self.assertEqual(code, 2, out)
        self.assertIn("止まりました: 検査の作業の置き場（--work-dir）の道が長すぎます", out)
        self.assertIn(f"上限（{S.SOCKET_PATH_MAX} バイト）", out)
        self.assertEqual(self.w.rv_calls, [])
        self.assertEqual(self.w.db["issues"], {})
        self.assertFalse(self.w.state.exists())
        self.assertFalse(self.w.work.exists())
        # 検査を流さない plan は、 止まらずに注意を出す
        code, out = self.w.main("plan", real_limit=True)
        self.assertEqual(code, 0, out)
        self.assertIn("apply は流す前に止まります", out)
        self.assertFalse(self.w.work.exists())

    def test_a_different_work_dir_stops_until_its_rv_work_is_cleaned(self) -> None:
        # 同じ --source は、 片付けるまで同じ --work-dir で流す（違えば、 名前を忘れず、 何も消さずに止まる）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        names = self._rv_work("pdm")
        first, self.w.work = self.w.work, self.w.base / "w2"
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 2, out)
        self.assertIn(f"別の --work-dir（{first}）", out)
        self._merge_pdm()
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 2, out)
        self.assertIn(f"別の --work-dir（{first}）", out)
        self.assertTrue((first / names[0]).is_dir())
        self.assertEqual(self._rv_work("pdm"), names)
        self.assertFalse(self.w.work.exists())
        self.w.work = first
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertFalse((first / names[0]).exists())

    def test_a_work_dir_that_is_not_a_dir_stops_that_repository_cleanly(self) -> None:
        self.w.work.write_text("", encoding="utf-8")
        code, out = self.w.main("apply", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 1, out)
        self.assertIn("検査の作業の置き場（--work-dir）が dir ではありません", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(self.w.rv_calls, [])
        self.assertNotIn(f"{S.ORG}/GDM-inspection", self.w.db["prs"])

    def test_cleanup_removes_rv_work_left_in_the_state_dir_by_older_versions(self) -> None:
        # #226 より前の版は、 作業の場所を状態の置き場の w/ の下に作り、 名前だけを状態に残した（置き場の根は残さない）。
        # cleanup はそこも探して消す（リンクはたどらない）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        old = self.w.state / "w" / "abcd1234"
        (old / "logs").mkdir(parents=True)
        (old / "logs" / "step.log").write_text("伏せていない記録\n", encoding="utf-8")
        outside = self.w.base / "outside"
        outside.mkdir()
        (self.w.state / "w" / "link").symlink_to(outside)
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        del st["rv_work_root"]
        st["targets"]["pdm"]["rv_work"] = [old.name, "link"] + st["targets"]["pdm"]["rv_work"]
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        self._merge_pdm()
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertFalse(old.exists())
        self.assertEqual(list(self.w.work.iterdir()), [])
        self.assertTrue(outside.is_dir())
        self.assertNotIn("rv_work", json.loads(self.w.state_file().read_text(encoding="utf-8"))["targets"]["pdm"])

    def test_cleanup_does_not_follow_odd_rv_work_names(self) -> None:
        # 状態に書かれた名前が 1 段の名前でなければ（../ など）、 消さない（#118）
        self.assertEqual(self.w.main("apply", "--source", "97", "--only", "pdm")[0], 0)
        keep = self.w.base / "keep"
        keep.mkdir()
        st = json.loads(self.w.state_file().read_text(encoding="utf-8"))
        st["targets"]["pdm"]["rv_work"] += ["../../keep", str(keep), ".."]
        self.w.state_file().write_text(json.dumps(st), encoding="utf-8")
        pr = self.w.db["prs"][f"{S.ORG}/GDM-inspection"][0]
        pr.update(state="MERGED", headRefOid=self.w.remote_heads("GDM-inspection")[f"refs/heads/{pr['head']}"])
        code, out = self.w.main("cleanup", "--source", "97", "--only", "pdm")
        self.assertEqual(code, 0, out)
        self.assertTrue(keep.exists())
        self.assertTrue(self.w.state.exists())

    def test_cleanup_without_state_stops(self) -> None:
        # 正本に入った --source でも、 状態が無ければ何を片付けるか分からないので止まる
        self.w.db["source_pr"]["98"] = dict(self.w.db["source_pr"]["97"])
        code, out = self.w.main("cleanup", "--source", "98")
        self.assertEqual(code, 2)
        self.assertIn("この --source の状態がありません", out)

    def test_unknown_alias_is_rejected(self) -> None:
        code, out = self.w.main("plan", "--only", "zz")
        self.assertEqual(code, 2)
        self.assertIn("知らない別名", out)


def pdm_socket(work: str) -> str:
    """PDM の試験（追加の照合の群の試験）が作る Unix ソケットの道の形（道具の RV_SOCKET_TAIL と別に書く）。
    検査の道具は job の一時の場所（TMPDIR）を <作業の場所>/job-NN/temp に作り、 試験は、 その下の tempfile の
    dir（tmp と 8 字）に site_<名前>/<名前>/sub/s を作って bind する。"""
    return f"{work}/job-01/temp/tmpabcd1234/site_fakepkg_stop2/fakepkg_stop2/sub/s"


def nbytes(text: str) -> int:
    return len(text.encode("utf-8"))


class SocketPathTest(unittest.TestCase):
    """検査の作業の場所の下の、 PDM と同じ形の Unix ソケットの道が上限に収まるか（#226）。

    道は文字列で照らす（試験の一時の場所の道の長さは、 流す所で変わる）。 道の頭は、 リンクの無い、 在らない dir にする。"""

    def test_the_tool_accepts_a_work_dir_exactly_when_the_pdm_socket_fits(self) -> None:
        seen = set()
        for n in range(20, 60):
            root = "/" + "r" * (n - 1)
            fits = nbytes(pdm_socket(f"{root}/{'x' * S.RV_WORK_NAME_LEN}")) <= S.SOCKET_PATH_MAX
            with self.subTest(n=n):
                self.assertEqual(S.rv_work_too_long(Path(root)) is None, fits)
            seen.add(fits)
        self.assertEqual(seen, {True, False}, "境を跨いで照らす")
        # 字の数でなくバイトで測る
        root = "/" + "あ" * 13
        self.assertGreater(nbytes(pdm_socket(f"{root}/xxxx")), S.SOCKET_PATH_MAX)
        self.assertIsNotNone(S.rv_work_too_long(Path(root)))

    def test_the_pdm_socket_fits_under_the_default_work_dir_whatever_the_state_dir(self) -> None:
        rel = S.DEFAULT_WORK.relative_to(Path.home())
        for home_len in (7, 15, 18, 20):
            home = "/" + "h" * (home_len - 1)
            # #226: 状態の置き場（既定の道）の下の w/<8 字> では、 ホームが 15 バイト（状態の置き場が 43 バイト）でも
            # 上限を超えた
            state = f"{home}/.cache/mirumeai/sync-copies"
            self.assertGreater(nbytes(pdm_socket(f"{state}/w/abcd1234")), S.SOCKET_PATH_MAX)
            # 既定の作業の置き場は状態の置き場と別の短い道で、 状態の置き場の道の長さによらず収まる
            root = Path(home) / rel
            with self.subTest(home_len=home_len):
                self.assertIsNone(S.rv_work_too_long(root))
                self.assertLessEqual(nbytes(pdm_socket(f"{root}/{'x' * S.RV_WORK_NAME_LEN}")), S.SOCKET_PATH_MAX)

    def test_a_linked_work_dir_is_measured_where_it_points(self) -> None:
        # 短いリンクでも、 たどった先の道が長ければ止まる（一時の場所の道を、 リンクをたどった形にして使う試験がある）
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            far = base / ("x" * 60)
            far.mkdir()
            link = base / "l"
            link.symlink_to(far)
            tail = nbytes(f"/{'x' * S.RV_WORK_NAME_LEN}{S.RV_SOCKET_TAIL}")
            # リンクそのものの道なら収まる上限にして照らす（試験の一時の場所の道の長さは、 流す所で変わる）
            with mock.patch.object(S, "SOCKET_PATH_MAX", nbytes(str(link)) + tail):
                self.assertIsNone(S.rv_work_too_long(base / "m"), "リンクでない同じ長さの道は受ける")
                self.assertIsNotNone(S.rv_work_too_long(link))

    def test_make_rv_work_picks_another_name_when_taken(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "w"
            root.mkdir()
            (root / "aaaa").mkdir()
            picks = iter("aaaa" + "bbbb")
            with mock.patch.object(S.secrets, "choice", side_effect=lambda chars: next(picks)):
                work = S.make_rv_work(root)
            self.assertEqual(work, root / "bbbb")
            self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o700)
            self.assertEqual(list(work.iterdir()), [])

    def test_make_rv_work_is_owner_only_under_a_setgid_root_and_any_umask(self) -> None:
        # 置き場に setgid があると、 新しい dir が受け継ぐ（umask が緩いと group と others の権限も付く）
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "w"
            root.mkdir()
            os.chmod(root, 0o2775)
            if not stat.S_IMODE(root.stat().st_mode) & stat.S_ISGID:
                self.skipTest("この場所では dir に setgid を付けられない")
            old = os.umask(0)
            try:
                work = S.make_rv_work(root)
            finally:
                os.umask(old)
            self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o700)


class WorkBranchTest(unittest.TestCase):

    def test_only_work_branches(self) -> None:
        S.check_work_branch("feature/12-sync-copies")
        for bad in ("main", "feature/x-sync", "feature/12-x:main", "feature/12-X", "fix/12-x",
                    "feature/12-x/../main", "+feature/12-x", "feature/12-x\n"):
            with self.assertRaises(S.Stop, msg=bad):
                S.check_work_branch(bad)


class CheckOriginTest(unittest.TestCase):
    """push の直前にも、 fetch と push の先がその Repository であることを確かめる。"""

    def test_push_url_must_match(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "r"
            git("init", "-q", repo)
            git("-C", repo, "remote", "add", "origin", "/x/GDM-inspection.git")
            run = S.Runner(Path(td) / "log", lambda s: None)
            S.check_origin(run, repo, "/x/GDM-inspection.git")
            git("-C", repo, "remote", "set-url", "--push", "origin", "/x/other.git")
            with self.assertRaises(S.Stop):
                S.check_origin(run, repo, "/x/GDM-inspection.git")


class FormerCoreNamesTest(unittest.TestCase):

    def test_the_former_names_are_not_known(self) -> None:
        """改名の前の名前と、 その URL を同じ Repository として受ける形（`origin_urls`）は段 6 で外した（#281）。 両 Core の
        別名（pdm・ia）は今の名前に付ける。"""
        self.assertFalse(hasattr(S, "origin_urls"))
        self.assertEqual({n: a for n, a in S.KNOWN.items() if a in ("pdm", "ia")},
                         {"GDM-inspection": "pdm", "GDM-inspection-engine": "ia"})
        self.assertFalse({"PDM", "Image-Acquisition-PDM"} & set(S.KNOWN))

    def test_the_dev_portal_is_known(self) -> None:
        """開発サーバの入口の Repository は名前を伏せない（#422）。 別名は dp。"""
        self.assertEqual(S.KNOWN.get("dev-portal"), "dp")
        self.assertEqual(len(set(S.KNOWN.values())), len(S.KNOWN))   # 別名は重ならない

    def test_the_docker_setup_is_known(self) -> None:
        """開発サーバのコンテナの雛形の Repository は名前を伏せない（#757）。 別名は ds。"""
        self.assertEqual(S.KNOWN.get("docker-setup"), "ds")
        self.assertEqual(len(set(S.KNOWN.values())), len(S.KNOWN))   # 別名は重ならない

    def test_machine_vision_cores_are_known_and_keep_an_older_alias(self) -> None:
        """マシンビジョンの 2 つの Core は名前を伏せない（#383）。 前に伏せる名前として付けた別名は clone の道なので使い続ける。"""
        self.assertTrue({"GDM-machine-vision", "GDM-machine-vision-engine"} <= set(S.KNOWN))
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            (state / "aliases.json").write_text(json.dumps({"GDM-machine-vision": "o1", SECRET[0]: "c1"}), encoding="utf-8")
            names = ["GDM-machine-vision", "GDM-machine-vision-engine", SECRET[0], "other-thing"]

            def gh(args, **kw):
                return S.Result(0, json.dumps([{"name": n, "isArchived": False} for n in names]), "")
            mask = S.Masker()
            got = {t.name: (t.alias, t.label) for t in S.discover(gh, state, mask)}
        self.assertEqual(got["GDM-machine-vision"], ("o1", "GDM-machine-vision"))
        self.assertEqual(got["GDM-machine-vision-engine"], ("mve", "GDM-machine-vision-engine"))
        self.assertEqual(got[SECRET[0]], ("c1", "顧客 Repository 1"))
        self.assertEqual(got["other-thing"][0], "o2")          # 前の別名（o1）と重ねない
        self.assertEqual(mask("GDM-machine-vision と " + SECRET[0]), "GDM-machine-vision と 顧客 Repository 1")


class MaskerTest(unittest.TestCase):

    def test_masks_names_and_urls(self) -> None:
        m = S.Masker()
        m.add("customer-alpha-part", "顧客 Repository 1")
        text = m("https://github.com/MirumeAI/customer-alpha-part/pull/3 と customer-alpha-part")
        self.assertEqual(text, "https://github.com/顧客 Repository 1/pull/3 と 顧客 Repository 1")


if __name__ == "__main__":
    unittest.main()
