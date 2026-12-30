#!/usr/bin/env python3
"""`gate_record.py`（Reviewer への頼み・門の記録・merge の後の記録・本文の記録の行を作る道具）のテスト。

守ること:
  ・GitHub へ書き込まない（gh は `pr view` だけ）
  ・作業ツリー・Pull Request・検査の記録の行の head が 1 つでも違えば、 文を作らずに止まる。
    基準を含まない・道具が正本と違う・FAIL の検査の記録も使わない
  ・門の記録は、 main が検査の基準から進んだ・Reviewer の最後の結果が merge する head を
    見ていない・BLOCKER・MAJOR・IN-PR が 0 でない・In-PR の残りがある・人の判断の後に
    head が変わった、 のどれでも止まる。 base が main でない Pull Request は扱わない
  ・Reviewer の数の写し違い（BLOCKER と MAJOR を In-PR に数えない・FAIL なのに In-PR が 0）は受け付けない
  ・merge の命令は、 merge する head を固定し、 main が進んでいたら merge まで進まない形。 作業ツリーに cd せず git を
    流さず、 `-R` で Pull Request の Repository を名指しし、 この Repository のガードがどこからでも通す形（#515）
  ・**顧客 Repository の名前を画面に出さない**（文は `--out` のファイルにだけ書く。 止まったときの文にも出さない）。 投稿と
    merge の命令は、 名前を含まない形（作業ツリーに cd し、 `-R` を書かず、 GitHub の main を `{owner}/{repo}` で照らし、
    出力を捨てる）で画面に出し、 ガードがそのまま通す。 作業ツリーの道に名前かその語が入るときは、 道を出さない（#690）
  ・人の判断の言葉を断るときは、 言葉の中に見つけた番号・Repository・head を断りの文に添える。 言葉そのものと、 顧客
    Repository の名前・ほかの owner の名前は出さない。 通す・断るは変えない（#447）
  ・取り込みだけで head が変わったときは、 照らし（main の取り込みの merge 1 つ・`--cc` が空で足された差が main の差と同じ・
    ファイルが交わらない・守りの境のファイルが無い・新しい head の検査が PASS）が全部通ったときだけ、 前の head の Reviewer の
    結果と人の判断を引き継ぐ。 検査の後に正本が進んでも、 変わったのが正本の検査が読まない物だけなら流し直さない（#455）
  ・取り込んだ main の差に守りの境のファイルがあっても、 Pull Request の正味の差が変わらず、 取り込んだ main の commit がどれも
    親 1 つで、 守りの境のファイルを変えた物がどれも、 門の記録（owner・member・collaborator が書いた、 隠されていない物）の
    head が merge した head と同じ Pull Request の Squash and merge の commit なら引き継ぐ。 辿れない（直 push・題の番号だけ・
    merge されていない・記録が無い・外の人の記録・head が違う・形が違う・GitHub で読めない・main に merge commit）・正味の差が
    変わったときは引き継がない（#496）
  ・Reviewer を立てていない記録（`reviews: "not_requested"`）は、 Reviewer の回なしに門の記録を作り、 人の判断が要る変更かは
    作成者の読みだけで受ける（当たるなら決まった形の人の判断を求める）。 立てた記録（`rounds`）は今までどおり Reviewer の
    結果を照らし、 どちらの項も無い・食い違う・知らない値の記録は止まる。 引き継ぎは人の判断だけを同じ照らしで（#477）
  ・Pull Request の正味の差に守りの境のファイルがあれば、 作成者と Reviewer の読みに関わらず、 人の判断なしに通さない。
    Reviewer を立てた写しの部分（正本の main と道・mode・中身まで同じで `.ci-copy-allow` に無い写し）だけは外す。 守りの境の
    ファイルの無い Pull Request・取り込んだ main の差にだけある物・`gate --sync` は今どおり（#593 の M-1）
  ・Reviewer の最後の結果は、 回の並びでなく見た head で決める（merge する head を見た回を先に使う。 #593 の M-2）
  ・Pull Request のコメントに Reviewer の最後の報告の形（4 行）があれば、 `reviews: "not_requested"` と写しの同期の形を断る
    （#593 の M-3）
  ・利用者の既定の承認（`standing`）は、 道具が固定して持つ物と同じときだけ受け、 名指しの人の言葉との両方・Pull Request の
    正味の差の守りの網のファイル・今の正本と違う門の記録の道具では断る。 Reviewer の結果などの照らしは上書きしない（#661）

GitHub は、 手元の bare repository と、 gh の代わりの小さな道具でまねる。
"""
from __future__ import annotations

import ast
import contextlib
import functools
import hashlib
import importlib.util
import inspect
import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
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
_spec = importlib.util.spec_from_file_location("gate_record", HERE / "gate_record.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)
_rspec = importlib.util.spec_from_file_location("run_required_verification", HERE / "run_required_verification.py")
R = importlib.util.module_from_spec(_rspec)       # 段ごとの記録の行を、 検査の道具と同じ escape で書くため（#252）
_rspec.loader.exec_module(R)

#: 架空の顧客 Repository の名前（出力に出てはいけない）
SECRET = "customer-alpha-part"

FAKE_GH = r'''
import json, os, sys
path = os.environ["FAKE_GH_DB"]
with open(path, encoding="utf-8") as f:
    db = json.load(f)
a = sys.argv[1:]
db["calls"].append(a)
with open(path, "w", encoding="utf-8") as f:
    json.dump(db, f)


def here():
    # gh が流れる場所の Repository（`{owner}/{repo}` と、 -R の無い pr の命令。 #690）。 本物の gh と同じく、 流れる場所の
    # git の origin から決める。 決まらなければ、 名前を含む文を標準エラーに出して落ちる（名前を伏せる命令は捨てる）
    import subprocess
    r = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True)
    url = r.stdout.strip() if r.returncode == 0 else ""
    for slug, origin in db.get("origins", {}).items():
        if url and os.path.realpath(url) == os.path.realpath(origin):
            return slug
    sys.stderr.write(f"none of the git remotes ({url}) point to a known GitHub host\n")
    sys.exit(1)


def open_pr(slug, number):
    pr = db["prs"].get(number)
    if pr is None or not pr["url"].endswith(f"/{slug}/pull/{number}") or pr["state"] != "OPEN":
        sys.stderr.write(f"no pull requests found for {slug}#{number}\n")
        sys.exit(1)
    return pr


def save():
    with open(path, "w", encoding="utf-8") as f:
        json.dump(db, f)


if a == ["api", "repos/{owner}/{repo}/commits/main", "--jq", ".sha"]:
    # 流れる場所の Repository の GitHub の main（名前を伏せる Repository の merge の命令。 #690）。 読めないときの文は
    # 本物と同じく Repository の名前を含む
    slug = here()
    origin = db["origins"][slug]
    import subprocess
    r = subprocess.run(["git", "--git-dir", origin, "rev-parse", "--verify", "-q", "refs/heads/main^{commit}"],
                       capture_output=True, text=True)
    if r.returncode != 0 or db.get("here_main_fails"):
        sys.stderr.write(f"HTTP 502 (https://api.github.com/repos/{slug}/commits/main)\n")
        sys.exit(1)
    print(r.stdout.strip())
elif a[:2] == ["pr", "view"] and len(a) == 7 and a[3] == "--json" and a[5] == "--jq":
    # -R の無い 1 つの項の読み（名前を伏せる Repository の投稿の命令が head を照らす。 #690）
    slug = here()
    pr = db["prs"].get(a[2])
    if pr is None or not pr["url"].endswith(f"/{slug}/pull/{a[2]}"):
        sys.stderr.write(f"no pull requests found for {slug}#{a[2]}\n")
        sys.exit(1)
    print(pr.get(a[4]))
elif len(a) >= 3 and a[:2] in (["pr", "ready"], ["pr", "merge"]) and "-R" not in a:
    # -R の無い merge の命令の書き込み（#690）。 流れる場所の Repository の開いた Pull Request だけを受け、 本物と同じく
    # 名前を含む文を出す
    slug = here()
    pr = open_pr(slug, a[2])
    if a[1] == "merge" and "--match-head-commit" in a and a[a.index("--match-head-commit") + 1] != pr["headRefOid"]:
        sys.stderr.write(f"head branch of {slug}#{a[2]} was modified\n")
        sys.exit(1)
    sys.stderr.write(f"done: {slug}#{a[2]}\n")
elif len(a) == 5 and a[:2] == ["pr", "comment"] and a[3] == "--body-file":
    # 投稿（#690）。 流れる場所の Repository の開いた Pull Request か merge した Pull Request だけを受け、 投稿した物を
    # posted に残し、 本物と同じく名前を含む URL を出す
    slug = here()
    pr = db["prs"].get(a[2])
    if pr is None or not pr["url"].endswith(f"/{slug}/pull/{a[2]}"):
        sys.stderr.write(f"no pull requests found for {slug}#{a[2]}\n")
        sys.exit(1)
    with open(a[4], encoding="utf-8") as f:
        db.setdefault("posted", []).append([slug, a[2], f.read()])
    save()
    print(f"https://github.com/{slug}/pull/{a[2]}#issuecomment-1")
elif a == ["api", "repos/MirumeAI/.github/commits/main", "--jq", ".sha"]:
    if db.get("canonical") is None:
        sys.stderr.write("HTTP 502\n")
        sys.exit(1)
    print(db["canonical"])
elif a and a[0] == "api" and len(a) >= 2 and a[1].split("?")[0] == "repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN":
    # 正本の main の固定の印（#605）。 既定は正本の main と同じ commit を指す印（試験は db["pin"] で別の印、
    # db["pin_raw"] で形の違う中身を渡す）。 `?ref=` は門の道具が読んだ正本の main と同じでなければ断る
    import base64, hashlib
    if db.get("canonical") is None or db.get("pin_missing"):
        sys.stderr.write("HTTP 404\n")
        sys.exit(1)
    ref = a[1].partition("?ref=")[2]
    if "?" in a[1] and ref != db["canonical"]:
        sys.stderr.write("HTTP 404\n")
        sys.exit(1)
    data = db["pin_raw"].encode() if db.get("pin_raw") is not None else (db.get("pin") or db["canonical"]).encode() + b"\n"
    sha = db.get("pin_sha") or hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    if a[2:] == ["--jq", ".sha"]:
        print(sha)
    elif len(a) == 2 and "?" in a[1]:
        print(json.dumps({"type": "file", "encoding": "base64", "sha": sha,
                          "content": base64.encodebytes(data).decode()}))
    else:
        sys.stderr.write("fake gh: unknown\n")
        sys.exit(2)
elif len(a) == 4 and a[0] == "api" and a[1].startswith("repos/") and a[1].endswith("/commits/main") and a[2:] == ["--jq", ".sha"]:
    # Pull Request の Repository の GitHub の main（merge の命令が、 作業ツリーに依らずに照らす。 #515）。 origin の
    # bare repository の main を読む
    origin = db.get("origins", {}).get(a[1][len("repos/"):-len("/commits/main")])
    if origin is None:
        sys.stderr.write("HTTP 404\n")
        sys.exit(1)
    import subprocess
    r = subprocess.run(["git", "--git-dir", origin, "rev-parse", "--verify", "-q", "refs/heads/main^{commit}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(1)
    print(r.stdout.strip())
elif len(a) >= 5 and a[:2] in (["pr", "ready"], ["pr", "merge"]) and a[3] == "-R":
    # merge の命令の書き込み（試験の中だけの物。 呼ばれたことは calls に残る）。 名指しした Repository の開いた
    # Pull Request だけを受け、 `gh pr merge` は固定した head が今の head と違えば断る（GitHub と同じ）
    pr = db["prs"].get(a[2])
    if pr is None or not pr["url"].endswith(f"/{a[4]}/pull/{a[2]}") or pr["state"] != "OPEN":
        sys.stderr.write("no pull requests found\n")
        sys.exit(1)
    if a[1] == "merge" and "--match-head-commit" in a and a[a.index("--match-head-commit") + 1] != pr["headRefOid"]:
        sys.stderr.write("head branch was modified\n")
        sys.exit(1)
elif a[:2] == ["pr", "view"] and len(a) == 5 and a[3] == "--json":
    pr = db["prs"].get(a[2])
    if pr is None:
        sys.stderr.write("no pull requests found\n")
        sys.exit(1)
    print(json.dumps({k: pr.get(k) for k in a[4].split(",")}))
elif a[:2] == ["pr", "view"] and len(a) == 7 and a[3] == "-R" and a[5] == "--json":
    # 正本の Pull Request（写しの出どころ）と、 この Repository の取り込んだ Pull Request（守りの境の取り込みの引き継ぎ。 #496）
    prs = db.get("canon_prs", {}) if a[4] == "MirumeAI/.github" else db.get("repo_prs", {}).get(a[4], {})
    pr = prs.get(a[2])
    if pr is None:
        sys.stderr.write("no pull requests found\n")
        sys.exit(1)
    print(json.dumps({k: pr.get(k) for k in a[6].split(",")}))
else:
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


def ok(result: str = "PASS") -> dict:
    return {"result": result, "blocker": 0, "major": 0, "in_pr": 0}


#: 記録（`World.record`）から項を外す印
DROP = object()


def author_only(applies: bool, author: bool, words: "str | None" = None) -> dict:
    """Reviewer を立てていない記録の human_required（作成者の読みだけ。 #477）。 `words` を渡せば人の判断も書く。"""
    hr = {"applies": applies, "reason": "門の道具を変える（守りの境）。" if author else "変えたのは試験だけ。",
          "readings": {"author": author}}
    if words is not None:
        hr["adjudication"] = {"words": words, "at": "2026-12-15 13:00（チャット）"}
    return hr


#: 変異の確かめを絞っていない記録（「変異 全部」か、 その項の無い前の版の記録）の門の記録の行（#514）
ALL_MUTATIONS = "- 変異の確かめ: 全部（検査が変異の表の全部の行を流した）"
#: 門の記録の終わりの、 道具が見ない条件の参照（一覧は決まりの文書にだけ置き、 門の記録に写さない。 #636）
NOT_SEEN = ("道具が見ない条件（development-docs の `02_github_workflow/pull_request_review.md` の「Merge の門」・同期の行）を満たし、"
            "人の確認が要る場面（`03_customer_development/customer_isolation_check.md` の「要る場面」）に当たらないことを"
            "Agent が確かめてから、head を固定して Squash and merge する。")

#: Reviewer を立てていない記録の項（#477）
NOT_ASKED = {"reviews": "not_requested", "rounds": DROP, "summary": "文書を直し、試験を足した。"}


class World:
    """origin（bare）・作業ツリー・gh の代わり・検査の出力を、 一時の dir に作る。"""

    def __init__(self, base: Path, repo: str = "development-docs", wt_name: str = "wt") -> None:
        self.base = base
        self.slug = f"MirumeAI/{repo}"
        self.origin = base / "origin.git"
        self.wt = base / wt_name
        git("init", "-q", "--bare", self.origin)
        git("init", "-q", self.wt)
        git("remote", "add", "origin", self.origin, cwd=self.wt)
        self.commit("a.txt", "1\n")
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=self.wt)
        git("fetch", "-q", "origin", cwd=self.wt)
        self.base_sha = git("rev-parse", "origin/main", cwd=self.wt)
        git("switch", "-q", "-c", "feature/7-x", cwd=self.wt)
        self.first = self.commit("b.txt", "1\n")
        self.head = self.commit("b.txt", "2\n")
        git("push", "-q", "origin", "HEAD:refs/heads/feature/7-x", cwd=self.wt)
        self.bin = base / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        gh.chmod(0o755)
        self.db_path = base / "gh.json"
        self.canon = "a" * 40
        # 正本の中身を読む clone（正本の進みの照らし。 #455）。 既定は空で origin も無い（fetch は外に出ずに落ちる）
        self.canon_root = base / "canon-empty"
        git("init", "-q", self.canon_root)
        self.db = {"calls": [], "canonical": self.canon, "origins": {self.slug: str(self.origin)}, "prs": {"7": {
            "url": f"https://github.com/{self.slug}/pull/7", "state": "OPEN", "headRefOid": self.head,
            "baseRefName": "main", "isDraft": True, "mergeCommit": None, "comments": [],
            "body": "## 確認結果\r\n\r\n- [x] 通った\r\n\r\n" + self.line(self.first) + "\r\n\r\n## 影響範囲\r\n"}}}
        self.n = 0

    def commit(self, name: str, text: str) -> str:
        (self.wt / name).write_text(text, encoding="utf-8")
        git("add", "-A", cwd=self.wt)
        git("commit", "-q", "-m", name, cwd=self.wt)
        return git("rev-parse", "HEAD", cwd=self.wt)

    def line(self, head: str, base: "str | None" = None, has: str = "はい", same: str = "正本と同じ",
             slug: "str | None" = None, skipped: int = 0, mutations: "str | None" = None, ref: "str | None" = None) -> str:
        """検査の記録の行。 mutations は変異の確かめの項（`変異 全部`・`変異 選んだ N 行／全 M 行`。 #514）。 渡さなければ、
        その項の無い前の版の道具の形。 正本の ref は、 `MirumeAI/.github` 自身の検査なら origin/main、 ほかは固定の印の版の
        「固定」（#605）。"""
        mut = f"・{mutations}" if mutations else ""
        ref = ref or ("origin/main" if self.slug == G.CANONICAL else G.CP.PIN_WORD)
        return (f"{G.RECORD_PASS}（{slug or self.slug} head {head[:12]}・基準 origin/main {(base or self.base_sha)[:12]}"
                f" を含む: {has}・正本の道具 MirumeAI/.github {ref} {self.canon[:12]}・道具 {'b' * 12}（{same}）{mut}"
                f"・workflow 1・job 2・段 13・試験 320 件・飛ばした試験 {skipped} 件・19 秒）")

    def file(self, text: str, suffix: str = ".txt") -> Path:
        self.n += 1
        p = self.base / f"f{self.n}{suffix}"
        p.write_text(text, encoding="utf-8")
        return p

    def rv(self, steps: "str | None" = "ok\n", **kw) -> Path:
        """検査の出力。 段ごとの記録（steps の中身の 1 段）と、 その場所の `summary.json`（検査の Repository と
        head）も、 検査の道具と同じ形で置く。 置いた場所は `self.logs`（#425）。"""
        dirname = kw.pop("dirname", None)
        step_line = kw.pop("step_line", None)
        head = kw.pop("head", self.head)
        line = self.line(head, **kw)
        kw.pop("ref", None)
        self.n += 1
        logs = self.logs = self.base / (dirname or f"rv-{self.n}") / "logs"
        if steps is not None:
            (logs / "01-basic-checks-checks").mkdir(parents=True)
            (logs / "01-basic-checks-checks" / "03.log").write_text(steps, encoding="utf-8")
            self.summary(logs, slug=kw.get("slug"), head=head, base=kw.get("base"))
        step_line = step_line if step_line is not None else f"段ごとの記録: {R._show(logs)}"
        return self.file(f"結果: PASS（略）\n記録の行（PR に書く）:\n{line}\n{step_line}\n")

    def summary(self, logs: Path, **over) -> Path:
        """検査の道具が段ごとの記録の場所に書く `summary.json`（同じ鍵と、 同じ書き方）。 既定は、 この Pull Request の
        Repository と今の head・PASS・記録の行と同じ基準と正本の commit（over で None を渡した鍵も既定）。"""
        data = {"repository": self.slug, "head": self.head, "head_ref": "feature/7-x", "base": self.base_sha,
                "merge_base": self.base_sha, "head_has_base": True, "canonical_ref": G.CP.PIN_WORD,
                "canonical": self.canon, "tool_blob": "b" * 40, "tool_same_as_canonical": True, "passed": True,
                "jobs": [], "skipped_workflows": []}
        data.update({k: v for k, v in over.items() if v is not None})
        p = logs / G.SUMMARY
        p.write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
        return p

    def record(self, **over) -> Path:
        rec = {"rounds": [{"name": "1 回目", "head": self.first, "a": {"result": "FAIL", "blocker": 0, "major": 1, "in_pr": 1},
                           "b": ok("PASS WITH FOLLOW-UP")},
                          {"name": "確かめ直し", "head": self.head, "a": ok(), "b": ok()}],
               "summary": "1 回目の A の MAJOR は、この PR の中で直した。",
               "follow_up": {"external": ["文書の PR を後に merge する"], "backlog": ["場面を足す（#9）"]},
               "human_required": {"applies": False, "reason": "変えたのは試験だけ。",
                                  "readings": {"author": False, "a": False, "b": False}}}
        rec.update(over)
        rec = {k: v for k, v in rec.items() if v is not DROP}
        return self.file(json.dumps(rec, ensure_ascii=False), ".json")

    def move_main(self) -> None:
        """別の clone から origin の main を 1 つ進める（ほかの Pull Request の merge）。"""
        other = self.base / "other"
        git("clone", "-q", "-b", "main", self.origin, other)
        (other / "m.txt").write_text("x\n", encoding="utf-8")
        git("add", "-A", cwd=other)
        git("commit", "-q", "-m", "m", cwd=other)
        git("push", "-q", "origin", "HEAD:main", cwd=other)

    def pr(self) -> dict:
        return self.db["prs"]["7"]

    def run(self, *argv) -> "tuple[int, str, str]":
        self.db_path.write_text(json.dumps(self.db), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", FAKE_GH_DB=str(self.db_path),
                   **GIT_ENV)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(G, "CANONICAL_ROOT", self.canon_root), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = G.main([str(x) for x in argv])
            except SystemExit as e:
                code = e.code
        self.db = json.loads(self.db_path.read_text(encoding="utf-8"))
        return code, out.getvalue(), err.getvalue()

    def gate(self, **kw) -> "tuple[int, str, str]":
        return self.run("gate", self.wt, "--pr", 7, "--rv-log", kw.pop("rv", None) or self.rv(),
                        "--record", self.record(**kw))

    def run_merge(self, cmd: str, cwd: "Path | None" = None) -> int:
        """門の道具が出した merge の命令を、 そのまま bash で流す（gh は代わりの道具）。 既定の場所は、 作業ツリーの外の
        Repository でない dir（#515）。 命令が呼んだ gh は `merge_calls` に分けて置き、 道具の gh の記録（読むだけの照らし）に
        混ぜない。"""
        if cwd is None:
            cwd = self.base / "elsewhere"
            cwd.mkdir(exist_ok=True)
        tool_calls, self.db["calls"] = self.db["calls"], []
        self.db_path.write_text(json.dumps(self.db), encoding="utf-8")
        env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", FAKE_GH_DB=str(self.db_path),
                   **GIT_ENV)
        r = subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, capture_output=True, text=True)
        self.merge_output = r.stdout + r.stderr          # 命令が画面に出した物（名前を伏せる命令は何も出さない。 #690）
        self.db = json.loads(self.db_path.read_text(encoding="utf-8"))
        self.merge_calls, self.db["calls"] = self.db["calls"], tool_calls
        return r.returncode

    def writes(self) -> list:
        """前の `run_merge` で命令が呼んだ gh の書き込み（`pr ready`・`pr merge`・`pr comment`）。"""
        return [c for c in self.merge_calls if c[:2] in (["pr", "ready"], ["pr", "merge"], ["pr", "comment"])]


def pin_read(call: list) -> bool:
    """門の道具が正本の main の固定の印を読む gh（読むだけ。 `?ref=` に正本の main の 40 桁。 #605）。"""
    return (len(call) == 2 and call[0] == "api"
            and re.fullmatch(re.escape(G.PIN_CONTENTS) + r"\?ref=[0-9a-f]{40}", call[1]) is not None)


def pin_blob(commit: str) -> str:
    """固定の印のファイル（commit と改行）の blob の名前（merge の命令が照らす。 #605）。"""
    return G.CP.blob_sha(G.CP.render(commit))


#: 混入の知らせ（検査の段ごとの記録に出る形）
EXPANSION_STEP = "宣言との照合\nPROFILE EXPANSION DETECTED（宣言が増えています）\n"


def another_check(w: World) -> list:
    """段ごとの記録の場所が、 この検査の物と確かめられない場面（名前, summary.json を変える関数, 理由の言葉）。
    別の検査の場所（作業の場所の名前は使い回される。 同じ head を流し直して落ちた検査・別の基準の検査も）と、
    summary.json が読めない場面（#425・#427）。"""
    def link(p: Path) -> None:
        real = p.with_name("real.json")
        p.rename(real)
        p.symlink_to(real.name)             # 中身は合う summary でも、 リンクは辿らない

    def too_big(p: Path) -> None:
        with p.open("ab") as f:             # 合う summary の後ろを空白で上限より大きくする
            f.write(b" " * G.MAX_SUMMARY)

    def as_dir(p: Path) -> None:
        p.unlink()
        p.mkdir()

    def fifo(p: Path) -> None:
        p.unlink()
        os.mkfifo(p)                        # 開くときも読むときも待たない

    def without(key: str):
        def change(p: Path) -> None:
            data = json.loads(p.read_text(encoding="utf-8"))
            del data[key]
            p.write_text(json.dumps(data), encoding="utf-8")
        return change

    return [
        ("別の Repository", lambda p: w.summary(p.parent, repository="MirumeAI/other-part"),
         "の Repository が違う（別の検査の場所）"),
        ("Repository の大小が違う", lambda p: w.summary(p.parent, repository=w.slug.lower()), "の Repository が違う"),
        ("別の head", lambda p: w.summary(p.parent, head=w.first), "の head が違う（別の検査の場所）"),
        ("head の型が違う", lambda p: w.summary(p.parent, head=[w.head]), "の head が違う"),
        ("落ちた検査", lambda p: w.summary(p.parent, passed=False), "の検査が PASS でない（別の検査の場所）"),
        ("結果が文字", lambda p: w.summary(p.parent, passed="true"), "の検査が PASS でない"),
        ("結果が無い", without("passed"), "の検査が PASS でない"),
        ("別の基準", lambda p: w.summary(p.parent, base=w.first), "の基準が記録の行と違う（別の検査の場所）"),
        ("基準が 12 桁だけ", lambda p: w.summary(p.parent, base=w.base_sha[:12]), "の基準が記録の行と違う"),
        ("基準が無い", without("base"), "の基準が記録の行と違う"),
        ("別の正本", lambda p: w.summary(p.parent, canonical="c" * 40), "の正本の commit が記録の行と違う（別の検査の場所）"),
        ("正本が無い", without("canonical"), "の正本の commit が記録の行と違う"),
        ("無い", lambda p: p.unlink(), "summary.json が無い"),
        ("壊れた JSON", lambda p: p.write_text('{"repository": ', encoding="utf-8"), "の形が違う"),
        ("JSON の形が違う", lambda p: p.write_text(json.dumps([w.slug, w.head]), encoding="utf-8"), "の形が違う"),
        ("UTF-8 でない", lambda p: p.write_bytes(b'{"repository": "\xff"}'), "の形が違う"),
        ("深い入れ子", lambda p: p.write_text("[" * 200000 + "]" * 200000, encoding="utf-8"), "の形が違う"),
        ("リンク", link, "summary.json がリンク"),
        ("大きすぎる", too_big, "が大きすぎる"),
        ("dir", as_dir, "がふつうのファイルでない"),
        ("FIFO", fifo, "がふつうのファイルでない"),
    ]


def fds() -> int:
    """この process が開いている fd の数（Linux の /proc で数える）。"""
    return len(os.listdir("/proc/self/fd"))


class Base(unittest.TestCase):

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.w = World(Path(td.name))

    def assertStops(self, got, word: str, code: int = 1) -> None:
        rc, out, err = got
        self.assertEqual(rc, code, err)
        self.assertEqual(out, "", "止まったときは文を作らない")
        self.assertIn(word, err)

    def tearDown(self) -> None:
        # gh は読むだけ（pr view と、 正本の main を読む決まった api のほかを呼ばない。 #311）
        for call in self.w.db["calls"]:
            self.assertTrue(call[:2] == ["pr", "view"] or call == list(G.CANONICAL_MAIN) or pin_read(call), call)


class ReviewTest(Base):

    def test_first_request_follows_the_template(self) -> None:
        rc, out, err = self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv(),
                                  "--look", "特に、試験の待ち方")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.splitlines(), [
            "Reviewer A（Correctness）として、MirumeAI/development-docs #7（Issue #6）を読み取りだけでレビューしてください。",
            f"- head: {self.w.head}",
            f"- 差分: {self.w.wt} で git diff origin/main...HEAD",
            f"- Required Verification: {self.w.line(self.w.head)}",
            "- 見てほしいこと: Issue の要求との一致・実装の正しさ・回帰・試験・範囲・文書の整合。特に、試験の待ち方",
            "顧客の名前と値は、報告に写さないでください。GitHub への操作は読むだけにしてください。",
            "最後に、見た head、follow-up の 4 つの分類、Result と BLOCKER・MAJOR・IN-PR REQUIRED FIXES の数を出してください。"])

    def test_b_needs_the_authors_reading_and_a_must_not_get_it(self) -> None:
        self.assertStops(self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "b", "--rv-log", self.w.rv()),
                         "--human", 2)
        self.assertStops(self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv(),
                                    "--human", "当たらない"), "--human", 2)
        rc, out, err = self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "b", "--rv-log", self.w.rv(),
                                  "--human", "当たらない（試験だけ）")
        self.assertEqual(rc, 0, err)
        self.assertIn("Reviewer B（Security / Safety）として、", out)
        self.assertIn("人の判断が要る変更に当たるか", out)
        self.assertIn("- 作成者の「人の判断が要る変更」の判定: 当たらない（試験だけ）\n", out)

    def test_recheck_names_the_previous_head_and_fixes(self) -> None:
        rc, out, err = self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv(),
                                  "--prev", self.w.first[:12], "--fixed", "待ち方を直した", "--fixed", "数を直した")
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 見てほしいこと: {G.RECHECK_LOOK}\n", out)
        rc, out_b, err = self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "b", "--rv-log", self.w.rv(),
                                    "--human", "当たらない", "--prev", self.w.first, "--fixed", "直した")
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 見てほしいこと: {G.RECHECK_LOOK}・人の判断が要る変更に当たるか\n", out_b)
        self.assertIn(f"- 確かめ直し: 前の head {self.w.first}。変わった所は {self.w.wt} で git diff {self.w.first[:12]}..HEAD\n"
                      "- 直したこと:\n  - 待ち方を直した\n  - 数を直した\n", out)

    def test_review_inputs_may_mention_the_marks_but_not_write_records(self) -> None:
        # 頼む文は GitHub に載せないので、 印の言葉に触れるのはよい。 記録の形（`…:`）は断る（#116）
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        rc, out, err = self.w.run(*base, "--look", "Human Verification が要る場面に当たるか")
        self.assertEqual(rc, 0, err)
        self.assertIn("Human Verification が要る場面に当たるか", out)
        rc, out, err = self.w.run(*base, "--prev", self.w.first, "--fixed", "人の判断（Human Adjudication）の言葉の扱いを直した")
        self.assertEqual(rc, 0, err)
        for look in ("Human Verification: PASS", "human  adjudication： MERGE APPROVED", "人の判断（人の言葉のまま）: 「x」"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)
        self.assertStops(self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "b", "--rv-log", self.w.rv(),
                                    "--human", "Human Adjudication: MERGE APPROVED"), "記録の形", 2)

    def test_review_inputs_refuse_more_record_forms(self) -> None:
        # 印の言葉の後に、 矢印・`=`・`|`・かぎ括弧や、 区切りの無い結果の言葉が来る形も記録の形（#128）
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        for look in ("Human Verification → PASS", "Human Verification = PASS", "Human Verification PASS",
                     "human verification ⇒ pass", "Human Verification ➡ PASS", "Human Adjudication | MERGE APPROVED",
                     "Human Adjudication MERGE APPROVED", "人の判断（人の言葉のまま）「x」", "Human Verification（済）",
                     # 後ろが結果の言葉でなくても、 区切りがあれば記録の形
                     "Human Verification → x", "human verification ⇒ x", "Human Verification ➡ x",
                     "Human Verification = x", "Human Adjudication | x",
                     # 矢印の別の範囲・かぎ括弧・`>`・印の記号、 結果の言葉、 `は`・`結果` をはさむ形（#135 の Reviewer A・B）
                     "Human Verification \u27f6 x", "Human Verification \u2905 x", "Human Verification \u2b95 x",
                     "Human Verification “x”", "Human Verification『x』", "Human Verification > x",
                     "Human Verification ✓", "Human Verification ✅", "Human Verification ▶ x", "Human Verification 確認した",
                     "Human Verification fail", "Human Verification ok", "Human Verification lgtm",
                     "Human Adjudication approved", "Human Verification done", "Human Verification verified",
                     "Human Verification 合格", "Human Adjudication 承認", "Human Verification 完了",
                     "Human Verification 確認済", "Human Verification は PASS", "Human Verification 結果: PASS",
                     # `の`・`が`・`を`・`'s` と `結果` をはさむ形（#135 の Reviewer A）
                     "Human Verification の結果: PASS", "Human Verification の結果は PASS",
                     "Human Verification's result: PASS", "Human Verification が済んだ", "Human Verification を確認した"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)
        for look in ("Human Verification の要る場面に当たらないか", "Human Verification（人の確認）が要るか",
                     "Human Verification は要らないか", "Human Verification の要否", "Human Verification を見る場面"):
            with self.subTest(look=look):
                rc, _, err = self.w.run(*base, "--look", look)
                self.assertEqual(rc, 0, err)

    def test_result_words_after_no_ga_wo_are_records_only_at_the_end(self) -> None:
        # `の`・`が`・`を` の後ろの結果の言葉は、 名詞として触れる形（すぐ後の `の`・`を`、 送り仮名の後の問いの `か`）だけを
        # 通す（#137 と、 その Reviewer A・B）
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        for look in ("Human Adjudication が merge の前に要るか", "Human Verification の完了を待つか",
                     "Human Verification の合格の後に流す", "Human Verification が完了したか確かめる",
                     "Human Verification が merged の後で要るか", "Human Verification の結果を待つ",
                     "Human Verification の確認の手順", "Human Adjudication が承認されているかどうか",
                     "Human Verification が完了したかを確かめる", "Human Adjudication の承認を求める",
                     "Human Verification が完了したかは A が見る"):
            with self.subTest(look=look):
                rc, out, err = self.w.run(*base, "--look", look)
                self.assertEqual(rc, 0, err)
                self.assertIn(look, out)
        for look in ("Human Verification が PASS", "Human Verification が PASS です。", "Human Verification の完了",
                     "Human Adjudication が MERGE APPROVED", "Human Verification が merge 済み", "Human Verification を PASS とする",
                     "Human Verification が承認されました", "Human Verification が PASS（10/31）", "Human Adjudication が merge、の前",
                     "Human Verification を確認した 2026-10-31", "Human Verification が「x」", "Human Verification を → x",
                     # 送り仮名・続く語の後に文が続く形も記録の形（#137 の Reviewer A・B）
                     "Human Verification が完了しています", "Human Verification が済んでいる", "Human Adjudication が承認されており",
                     "Human Verification が PASS になりました", "Human Verification が完了しており merge できます",
                     "Human Verification が PASS なので進める", "Human Adjudication が approved by 山田",
                     "Human Verification が PASS 済みの記録", "Human Verification を確認しました", "Human Verification の承認者",
                     "Human Adjudication を承認する人", "Human Verification's が PASS", "Human Verification が は PASS",
                     # 問いでない `か`（`から`・`ばかり`・`しかし`）と、 `を` の後ろの結果の言葉や受け取る・出す言葉（#137 の Reviewer A・B）
                     "Human Verification が完了したから merge", "Human Verification が済んだから進める",
                     "Human Verification が PASS したから", "Human Verification が完了しているから merge します",
                     "Human Verification が完了したばかり", "Human Verification が PASS しかし x",
                     "Human Verification の PASS を確認した", "Human Verification の完了を確認しました",
                     "Human Adjudication の承認を得た", "Human Verification が ok をもらった", "Human Adjudication が承認を出しました",
                     # `は`・`'s`・`結果` をはさむ形と、 すぐ後の形は、 今までどおり後ろを問わない
                     "Human Verification は PASS の後", "Human Verification's approval is needed", "Human Verification の結果が merge の前",
                     "Human Adjudication merge の前"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)

    def test_wo_passes_only_before_words_of_not_yet(self) -> None:
        # `を` の後ろは、 結果をまだ得ていないと言う言葉（待つ・求める・頼む・お願いする・要する・要求する・必要とする）の
        # ときだけ通す。 一覧に無い言葉と、 `頼`・`要` で始まる別の言葉は断る（#139 と、 その Reviewer A・B）
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        for look in ("Human Adjudication の承認を要するか", "Human Adjudication の承認を頼む",
                     "Human Adjudication の承認を必要とするか", "Human Adjudication の承認をお願いする",
                     "Human Verification の完了をお待ちください", "Human Verification の PASS を待つ",
                     "Human Adjudication の approval を求める", "Human Adjudication の承認を 待つ",
                     # `頼`・`要` の活用
                     "Human Adjudication の承認を頼まれた", "Human Adjudication の承認を頼みたい",
                     "Human Adjudication の承認を頼めるか", "Human Adjudication の承認を頼もう",
                     "Human Adjudication の承認を頼んだか", "Human Adjudication の承認をお頼みする",
                     "Human Verification の完了を要さない", "Human Verification の完了を要しないか",
                     "Human Verification の完了を要せず", "Human Adjudication の承認を要求する",
                     # 依頼・要請・仰ぐと、 名詞でない `頼み`・`要す`（#141 と、 #140 の Reviewer A）
                     "Human Adjudication の承認を依頼する", "Human Adjudication の承認を要請したか",
                     "Human Adjudication の承認を仰ぐ", "Human Adjudication の承認を仰いだか",
                     "Human Adjudication の承認を仰ぎたい", "Human Adjudication の承認を仰がない",
                     "Human Adjudication の承認を仰げるか", "Human Adjudication の承認を仰ごう",
                     "Human Adjudication の承認を頼みます", "Human Adjudication の承認を頼み",
                     "Human Verification の完了を要する場面"):
            with self.subTest(look=look):
                rc, out, err = self.w.run(*base, "--look", look)
                self.assertEqual(rc, 0, err)
                self.assertIn(look, out)
        for look in ("Human Adjudication の承認を受けた", "Human Adjudication の承認を取った",
                     "Human Adjudication の承認をいただいた", "Human Adjudication の承認を頂いた",
                     "Human Verification の PASS を見た", "Human Verification の完了を確かめた",
                     "Human Adjudication の承認を受領", "Human Verification の完了を経て merge",
                     "Human Verification の PASS を記録した", "Human Adjudication の承認を",
                     # `頼`・`要` で始まる別の言葉（#139 の Reviewer A・B）
                     "Human Adjudication の承認を頼りに merge した", "Human Adjudication の承認を頼って merge",
                     "Human Adjudication の承認を要約すると OK", "Human Adjudication の承認を要点に",
                     # 名詞の `頼み`・`要するに`・`仰せ`（#141 と、 #140 の Reviewer A・B）
                     "Human Adjudication の承認を頼みに merge した", "Human Adjudication の承認を頼みとして merge",
                     "Human Adjudication の承認を頼みの綱に", "Human Adjudication の承認を要するに得た",
                     "Human Adjudication の承認を仰せつかった",
                     # 間に空白 1 つをはさむ形も（`を` の側とそろえる。 #143）
                     "Human Adjudication の承認を頼み に merge した", "Human Adjudication の承認を頼み として merge",
                     "Human Adjudication の承認を頼み の綱に", "Human Adjudication の承認を要する に得た",
                     "Human Adjudication の承認を頼み\u3000に merge した",
                     # 名詞の `頼み`・`要するに` を断るので止まる（gate_record.py の冒頭に書いた。 `頼む`・`要する` と言い直す。 #143）
                     "Human Adjudication の承認を頼みに行く", "Human Adjudication の承認を頼みにくい",
                     "Human Adjudication の承認を要するには",
                     # 形で見分けられない触れる形も断る（`が完了したかを確かめる` と言い直せば通る）
                     "Human Verification の完了を確かめる"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)
        # 止めたときの知らせに、 言い直しの例を書く（#139 の Reviewer A）
        self.assertStops(self.w.run(*base, "--look", "Human Verification の完了を確かめる"),
                         "`が完了したかを確かめる`・`の完了を待つか` のように言い直して", 2)
        # 知らせが指す README の節の名前は、 見出しと同じ（#141。 道具の README に移した。 #232）
        self.assertStops(self.w.run(*base, "--look", "Human Verification の完了を確かめる"),
                         "`scripts/ci/README.md` の「門の記録と頼みの文（`gate_record.py`）」の節", 2)
        readme = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("\n## 門の記録と頼みの文（`gate_record.py`）\n", readme)

    def test_recheck_needs_a_different_head_and_fixes(self) -> None:
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        self.assertStops(self.w.run(*base, "--prev", self.w.head, "--fixed", "x"), "同じ", 2)
        self.assertStops(self.w.run(*base, "--prev", self.w.first), "--fixed", 2)
        self.assertStops(self.w.run(*base, "--fixed", "x"), "--prev", 2)
        self.assertStops(self.w.run(*base, "--prev", "0" * 12, "--fixed", "x"), "ありません", 2)
        self.assertStops(self.w.run(*base, "--prev", self.w.first, "--fixed", "1 行目\n## 見出し"), "1 行", 2)


class RecordLineTest(Base):
    """頼み・門・本文のどれでも、 使えない検査の記録では文を作らない。"""

    def each(self, rv: Path, word: str) -> None:
        for argv in (("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", rv),
                     ("gate", self.w.wt, "--pr", 7, "--rv-log", rv, "--record", self.w.record()),
                     ("body", self.w.wt, "--pr", 7, "--rv-log", rv, "--out", self.w.base / "body.md")):
            with self.subTest(argv[0]):
                self.assertStops(self.w.run(*argv), word)

    def test_stale_record_line(self) -> None:
        self.each(self.w.rv(head=self.w.first), "今の head で検査を流し直して")

    def test_record_without_base(self) -> None:
        self.each(self.w.rv(has="いいえ"), "基準を含みません")

    def test_record_with_other_tool(self) -> None:
        self.each(self.w.rv(same="正本と違う"), "正本と違います")

    def test_record_of_other_repository(self) -> None:
        self.each(self.w.rv(slug="MirumeAI/PDM"), "Repository が Pull Request と違います")

    def test_a_record_line_of_the_former_core_name_is_another_repository(self) -> None:
        """改名の前の名前の clone で流した記録の行（origin が前の URL のまま）は、 改名の後の Pull Request と同じ
        Repository として受けない（改名の間の受けは段 6 で外した。 #281）。 もう一方の Core の名前も断る。"""
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = World(Path(td.name), repo="GDM-inspection")
        rc, _, err = w.gate(rv=w.rv(slug="MirumeAI/GDM-inspection"))
        self.assertEqual(rc, 0, err)
        for slug in ("MirumeAI/PDM", "MirumeAI/Image-Acquisition-PDM", "MirumeAI/GDM-inspection-engine"):
            with self.subTest(slug=slug):
                self.assertStops(w.gate(rv=w.rv(slug=slug)), "Repository が Pull Request と違います")

    def test_failed_or_mixed_logs(self) -> None:
        self.each(self.w.file("結果: FAIL（略）\n"), "FAIL")
        self.each(self.w.file(self.w.rv().read_text(encoding="utf-8") + "結果: FAIL（略）\n"), "FAIL")
        two = self.w.rv().read_text(encoding="utf-8") + self.w.rv(head=self.w.first).read_text(encoding="utf-8")
        self.each(self.w.file(two.replace("結果: PASS（略）\n", "")), "2 つ以上")
        self.each(self.w.file(f"{G.RECORD_PASS}（崩れた形）\n"), "形が")

    def test_unpushed_commit_in_worktree(self) -> None:
        self.w.commit("c.txt", "1\n")
        self.each(self.w.rv(head=git("rev-parse", "HEAD", cwd=self.w.wt)), "push していない")

    def test_record_against_other_base(self) -> None:
        self.w.pr()["baseRefName"] = "legacy-line"
        self.assertStops(self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a",
                                    "--rv-log", self.w.rv()), "基準が Pull Request の base と違います")

    def test_closed_pull_request(self) -> None:
        self.w.pr()["state"] = "CLOSED"
        self.each(self.w.rv(), "開いていません")


class GateTest(Base):

    def test_gate_record_and_pinned_merge_command(self) -> None:
        rc, out, err = self.w.gate()
        self.assertEqual(rc, 0, err)
        h, f = self.w.head, self.w.first
        self.assertEqual(out, "\n".join([
            "## Merge の門の記録（AUTO MERGE Gate）", "",
            f"- merge する head: `{h}`（基準 origin/main `{self.w.base_sha[:12]}` を含む）",
            f"- Required Verification: {self.w.line(h)}", ALL_MUTATIONS, "",
            "### Reviewer", "",
            "| 回 | 見た head | Reviewer A（Correctness） | Reviewer B（Security / Safety） |",
            "|---|---|---|---|",
            f"| 1 回目 | {f[:12]} | FAIL（BLOCKER 0・MAJOR 1・IN-PR 1） | PASS WITH FOLLOW-UP（BLOCKER 0・MAJOR 0・IN-PR 0） |",
            f"| 確かめ直し | {h[:12]} | PASS（BLOCKER 0・MAJOR 0・IN-PR 0） | PASS（BLOCKER 0・MAJOR 0・IN-PR 0） |", "",
            "1 回目の A の MAJOR は、この PR の中で直した。", "",
            "### follow-up", "",
            "- In-PR Required Fix: なし", "- Post-Merge: なし",
            "- External Task: 文書の PR を後に merge する", "- Backlog: 場面を足す（#9）", "",
            "### 人の判断が要る変更か", "",
            "当たらない（作成者・A・B の読みが同じ）。変えたのは試験だけ。", "",
            "道具が確かめた条件（head の一致・検査の記録・main の進み・正本の進み・Reviewer A・B の最後の結果・In-PR の残り・"
            "人の判断が要る変更の読み・守りの境のファイル）は満たす。" + NOT_SEEN, ""]))
        cmd = err.strip().splitlines()[-1]
        # 作業ツリーに cd せず、 git を流さない。 main と正本の main は gh で読み、 -R で Pull Request の Repository を
        # 名指しする（#515）
        self.assertEqual(cmd, f"[ \"$(gh api repos/MirumeAI/development-docs/commits/main --jq .sha)\" = \"{self.w.base_sha}\" ]"
                              " && [ \"$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)\""
                              f" = \"{pin_blob('a' * 40)}\" ]"
                              " && gh pr ready 7 -R MirumeAI/development-docs"
                              f" && gh pr merge 7 -R MirumeAI/development-docs --squash --match-head-commit {h}")
        self.assertNotIn(str(self.w.wt), cmd)
        self.assertNotIn("git ", cmd)
        self.assertIn("作業ツリーに cd しないので、どの場所からでも流せる", err)
        # 名前を出してよい Repository の命令は今のまま（名前を伏せる形の投稿の命令と {owner}/{repo} の照らしを出さない。 #690）
        self.assertEqual(err.strip().splitlines()[-2], "merge の命令（門の記録を投稿してから流す。作業ツリーに cd しないので、"
                                                       "どの場所からでも流せる。main が進んでいたら止まる）:")
        for word in ("gh pr comment", "{owner}", "/dev/null"):
            self.assertNotIn(word, err)
        self.w.pr()["isDraft"] = False
        self.assertNotIn("gh pr ready", self.w.gate()[2])

    def test_main_moved_after_verification(self) -> None:
        self.w.move_main()
        self.assertStops(self.w.gate(), "main が検査の基準から進みました")

    def test_record_claiming_a_base_the_head_lacks(self) -> None:
        self.w.move_main()
        git("fetch", "-q", "origin", cwd=self.w.wt)
        self.assertStops(self.w.gate(rv=self.w.rv(base=git("rev-parse", "origin/main", cwd=self.w.wt))),
                         "head が main を含みません")

    def test_merge_command_stops_when_main_moves_later(self) -> None:
        cmd = self.w.gate()[2].strip().splitlines()[-1]
        # 作業ツリーの外（Repository でない場所）から、 命令をそのまま流す（#515）
        self.assertEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes(), [["pr", "ready", "7", "-R", self.w.slug],
                                           ["pr", "merge", "7", "-R", self.w.slug, "--squash",
                                            "--match-head-commit", self.w.head]])
        self.w.move_main()
        self.assertNotEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes(), [], "main が進んだら merge まで進まない")

    def test_merge_command_runs_anywhere_and_names_the_repository(self) -> None:
        """merge の命令は、 作業ツリーに依らない（#515）: 作業ツリーが無くなっても、 別の Repository の中から流しても、
        名指しした Repository の Pull Request を、 固定した head で merge する。 head が変わっていたら merge しない。"""
        cmd = self.w.gate()[2].strip().splitlines()[-1]
        other = self.w.base / "other-repo"
        git("init", "-q", other)
        self.assertEqual(self.w.run_merge(cmd, cwd=other), 0)
        self.assertEqual(self.w.writes()[-1], ["pr", "merge", "7", "-R", self.w.slug, "--squash",
                                               "--match-head-commit", self.w.head])
        moved = self.w.base / "moved-wt"
        self.w.wt.rename(moved)
        self.assertEqual(self.w.run_merge(cmd), 0, "作業ツリーが無くても流せる")
        moved.rename(self.w.wt)
        # merge の命令の後に head が変わった（push された）ら、 GitHub が断る
        self.w.pr()["headRefOid"] = self.w.first
        self.assertNotEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes()[-1][:2], ["pr", "merge"])

    def test_canonical_moved_after_verification(self) -> None:
        # 記録の行の正本は a…a。 検査の後に正本の main が進んだ（development-docs#762 の 2-a。 #311）
        self.w.db["canonical"] = "c" * 40
        self.assertStops(self.w.gate(), "正本の固定の印（MirumeAI/.github の main の `scripts/ci/CANONICAL_PIN`）が検査の後に上がりました")
        # 頼むのは同じ head での流し直しだけ（Reviewer の確かめ直しは頼まない。 #325）
        self.assertStops(self.w.gate(), "同じ head で検査を流し直してください")
        self.assertStops(self.w.gate(), "Reviewer の確かめ直しは要りません")

    def test_canonical_unreadable(self) -> None:
        self.w.db["canonical"] = None
        self.assertStops(self.w.gate(), "今の正本（MirumeAI/.github の main）を gh で読めません", code=2)
        self.w.db["canonical"] = "not-a-sha"
        self.assertStops(self.w.gate(), "今の正本（MirumeAI/.github の main）を gh で読めません", code=2)

    def test_record_from_another_canonical(self) -> None:
        line = self.w.line(self.w.head).replace("正本の道具 MirumeAI/.github ", "正本の道具 MirumeAI/other ")
        rv = self.w.file(f"結果: PASS（略）\n記録の行（PR に書く）:\n{line}\n")
        self.assertStops(self.w.gate(rv=rv), "記録の行の正本が MirumeAI/.github ではありません")

    def test_merge_command_stops_when_canonical_moves_later(self) -> None:
        cmd = self.w.gate()[2].strip().splitlines()[-1]
        self.assertIn('[ "$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)"'
                      f' = "{pin_blob("a" * 40)}" ]', cmd)
        self.assertNotIn("commits/main --jq .sha)\" = \"" + "a" * 40, cmd, "正本の main の先頭は照らさない（#605）")
        self.assertEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes()[-1][:2], ["pr", "merge"])
        # 正本の main が印を変えずに進んでも、 merge できる（#605）
        self.w.db["canonical"], self.w.db["pin"] = "c" * 40, "a" * 40
        self.assertEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes()[-1][:2], ["pr", "merge"])
        del self.w.db["pin"]
        self.assertNotEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes(), [], "正本の固定の印が上がったら merge まで進まない")
        # 正本の main を読めなくても進まない
        self.w.db["canonical"] = None
        self.assertNotEqual(self.w.run_merge(cmd), 0)
        self.assertEqual(self.w.writes(), [])

    def test_main_moved_with_narrow_fetch_refspec(self) -> None:
        git("config", "remote.origin.fetch", "+refs/heads/feature/7-x:refs/remotes/origin/feature/7-x", cwd=self.w.wt)
        self.w.move_main()
        self.assertStops(self.w.gate(), "main が検査の基準から進みました")

    def test_human_verification_is_outside_the_tool(self) -> None:
        # 宣言（customer-profile.yaml）を変える Pull Request
        (self.w.wt / "customer-profile.yaml").write_text("x: 1\n", encoding="utf-8")
        git("add", "-A", cwd=self.w.wt)
        git("commit", "-q", "-m", "p", cwd=self.w.wt)
        head = git("rev-parse", "HEAD", cwd=self.w.wt)
        self.w.pr()["headRefOid"] = head
        rounds = [{"name": "1 回目", "head": head, "a": ok(), "b": ok()}]
        self.assertStops(self.w.gate(rv=self.w.rv(head=head), rounds=rounds), "人の確認（Human Verification）が要る")

    def test_profile_expansion_is_outside_the_tool(self) -> None:
        rv = self.w.rv(steps="宣言との照合\nPROFILE EXPANSION DETECTED（宣言が増えています）\n")
        self.assertStops(self.w.gate(rv=rv), "人の確認（Human Verification）が要る")
        self.assertEqual(self.w.gate(rv=self.w.rv(steps=None))[0], 0, "顧客 Repository でなければ、記録が無くても止めない")

    def test_step_logs_of_another_check_are_not_read(self) -> None:
        """段ごとの記録の場所の `summary.json` が、 この Pull Request の Repository と今の head・PASS・記録の行の基準と
        正本の commit でなければ、 その場所は別の検査の物（作業の場所の名前は使い回される）。 顧客 Repository でなければ、
        場所が無いときと同じく止めずに、 読めなかったことを知らせる。 別の検査の混入の知らせで止まらない（#425・#427）。"""
        w = self.w
        # この検査の物なら、 今までどおり読み、 知らせは出さない
        rc, out, err = w.gate(rv=w.rv())
        self.assertEqual(rc, 0, err)
        self.assertNotIn("段ごとの記録を読めませんでした", err)
        for name, change, word in another_check(w):
            with self.subTest(name):
                rv = w.rv(steps=EXPANSION_STEP)
                change(w.logs / G.SUMMARY)
                rc, out, err = w.gate(rv=rv)
                self.assertEqual(rc, 0, err)
                self.assertTrue(out.startswith("## Merge の門の記録"), out)
                self.assertIn("知らせ: 検査の段ごとの記録を読めませんでした（場所の summary.json", err)
                self.assertIn(word, err)
                self.assertNotIn(str(w.base / "rv-"), err, "知らせに段ごとの記録の道を出さない")
        # 場所そのものがリンク・中に読めない物があるときも、 止めずに知らせる
        rv = w.rv(steps=EXPANSION_STEP)
        w.logs.rename(w.logs.with_name("real-logs"))
        w.logs.symlink_to("real-logs")
        rc, out, err = w.gate(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn("知らせ: 検査の段ごとの記録を読めませんでした（段ごとの記録の場所がリンク）", err)
        if os.geteuid() != 0:               # root には権限が効かない
            rv = w.rv()
            locked = w.logs / "00-locked.log"
            locked.write_text("x\n", encoding="utf-8")
            locked.chmod(0)
            rc, out, err = w.gate(rv=rv)
            self.assertEqual(rc, 0, err)
            self.assertIn("知らせ: 検査の段ごとの記録を読めませんでした（段ごとの記録の中の物を権限で開けない）", err)

    def test_escaped_step_logs_are_read(self) -> None:
        """段ごとの記録の道は、 検査の道具が escape して出す。 戻して読み、 混入の知らせを見落とさない（#252）。"""
        for name in ("/a/b", "/a\u2028b", "/a\\b", "/a\\u2028b", "/x\ud800y\U000e0001z", "/n\nm"):
            self.assertEqual(G._unshow(R._show(name)), name, name)
        for text in ("/a\\qb", "/a\\u0041", "/a\u2028b", "/a\\", "/a\\U0000000a", "/a\\U00110000", "/a\\u000A"):
            self.assertIsNone(G._unshow(text), text)
        # 片付けの道具に同じ物を置いている（どちらも検査の道具の _show の逆。 #252 の Reviewer A の MINOR-3）
        cache = (HERE / "case_cache.py").read_text(encoding="utf-8")
        self.assertIn(inspect.getsource(G._unshow), cache)
        self.assertIn(f'SHOWN = re.compile(r"{G.SHOWN.pattern}")', cache)
        self.assertIn(f"BREAKING = {G.BREAKING!r}".replace("'", '"'), cache)
        rv = self.w.rv(steps="宣言との照合\nPROFILE EXPANSION DETECTED（宣言が増えています）\n", dirname="e\u2028f\\g")
        self.assertIn("e\\u2028f\\\\g", rv.read_text(encoding="utf-8"))
        self.assertStops(self.w.gate(rv=rv), "人の確認（Human Verification）が要る")

    def test_reviewer_must_see_the_merge_head(self) -> None:
        rounds = [{"name": "1 回目", "head": self.w.first, "a": ok(), "b": ok()},
                  {"name": "確かめ直し", "head": self.w.head, "a": ok()}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer B の最後の結果が、merge する head を見ていません")
        rounds = [{"name": "1 回目", "head": self.w.head, "a": ok()}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer B の結果がありません")
        rounds = [{"name": "1 回目", "head": self.w.first, "a": ok()},
                  {"name": "確かめ直し", "head": self.w.first, "a": ok(), "b": ok()}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer A の最後の結果が")
        # 最後の結果は、 回の並びでなく見た head で決める（#593 の M-2）。 merge する head を見た回の後に、 前の head を見た
        # 回を並べても、 merge する head を見た回の結果を使う
        rounds = [{"name": "1 回目", "head": self.w.head, "a": ok(), "b": ok()},
                  {"name": "確かめ直し", "head": self.w.first, "a": ok(), "b": ok()}]
        self.assertEqual(self.w.gate(rounds=rounds)[0], 0)

    def test_nonzero_counts_stop(self) -> None:
        for role in ("a", "b"):
            for res in ({"result": "FAIL", "blocker": 0, "major": 0, "in_pr": 1},
                        {"result": "FAIL", "blocker": 1, "major": 0, "in_pr": 1},
                        {"result": "FAIL", "blocker": 0, "major": 2, "in_pr": 2}):
                with self.subTest(role=role, res=res):
                    r = {"name": "1 回目", "head": self.w.head, "a": ok(), "b": ok(), role: res}
                    self.assertStops(self.w.gate(rounds=[r]), f"Reviewer {role.upper()} の BLOCKER・MAJOR・IN-PR が 0 ではありません")

    def test_miscopied_counts_are_refused(self) -> None:
        for res, word in (({"result": "FAIL", "blocker": 0, "major": 0, "in_pr": 0}, "FAIL は in_pr が 1 以上"),
                          ({"result": "PASS", "blocker": 0, "major": 0, "in_pr": 1}, "FAIL は in_pr が 1 以上"),
                          ({"result": "FAIL", "blocker": 1, "major": 1, "in_pr": 1}, "少ない"),
                          ({"result": "PWF", "blocker": 0, "major": 0, "in_pr": 0}, "略さない"),
                          ({"result": "PASS", "blocker": 0, "major": 0}, "4 つ"),
                          ({"result": "PASS", "blocker": False, "major": 0, "in_pr": 0}, "整数")):
            with self.subTest(res=res):
                r = {"name": "1 回目", "head": self.w.head, "a": res, "b": ok()}
                self.assertStops(self.w.gate(rounds=[r]), word, 2)

    def test_in_pr_follow_up_left(self) -> None:
        self.assertStops(self.w.gate(follow_up={"in_pr": ["直す"]}), "In-PR の直しが残っています")

    def human(self, words: str, **kw) -> dict:
        return {"applies": True, "reason": "守りの境に当たる。", "readings": {"author": True, "a": True, "b": True},
                "adjudication": {"words": words, "at": "2026-10-27 20:00 JST"}, **kw}

    def test_human_required_needs_words_naming_this_pr_and_head(self) -> None:
        h12, f12 = self.w.head[:12], self.w.first[:12]
        self.assertStops(self.w.gate(human_required={k: v for k, v in self.human("x").items() if k != "adjudication"}),
                         "adjudication", 2)
        # Agent が head を別の欄に書いて、 人が名指ししたことにする道は無い
        hr = self.human("development-docs #7 の merge を承認します")
        hr["adjudication"]["head"] = self.w.head
        self.assertStops(self.w.gate(human_required=hr), "adjudication は words", 2)
        for words, why in (("1 で進めてください", "#番号"),
                           ("development-docs #7 の merge を承認します", "head（12 桁以上）がありません"),
                           (f"development-docs #7（head {f12}）の merge を承認します", "merge する head と違います"),
                           (f"development-docs #7（head {h12}）と #8 の merge を承認します", "#番号"),
                           (f"development-docs #8（head {h12}）の merge を承認します", "#番号"),
                           (f"PDM #7（head {h12}）の merge を承認します", "別の Repository"),
                           (f"development-docs #7（head {h12}・{f12}）の merge を承認します", "merge する head と違います")):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), why)
        words = f"development-docs #7（head {h12}）の merge を承認します"
        rc, out, err = self.w.gate(human_required=self.human(words))
        self.assertEqual(rc, 0, err)
        self.assertIn(f"当たる（作成者・A・B の読みが同じ）。守りの境に当たる。\n\n人の判断（人の言葉のまま）: 「{words}」"
                      f"（2026-10-27 20:00 JST）。言葉が名指しした Pull Request #7 と head `{h12}` は、merge する head と同じ"
                      "（判断の後に head は変わっていない）。\n", out)
        rc, out, err = self.w.gate(human_required=self.human(f"＃7（head {self.w.head}）の merge を承認します"))
        self.assertEqual(rc, 0, err)
        self.assertStops(self.w.gate(human_required={"applies": False, "reason": "x", "readings": {"a": False, "b": False},
                                                     "adjudication": {"words": words, "at": "x"}}), "readings（当たる", 2)

    def test_the_judgment_time_must_be_real_and_not_ahead(self) -> None:
        """人の判断の日時（`adjudication.at`）の中の日時の形も、 あり得る日時で今より 5 分を超えて先でないこと（#640。 決定の
        記録と同じ照らし）。 日時の形の後ろの言葉（`（チャット）`）は今までどおり書ける。"""
        words = f"development-docs #7（head {self.w.head[:12]}）の merge を承認します"

        def gate_at(at: str):
            hr = self.human(words)
            hr["adjudication"]["at"] = at
            return self.w.gate(human_required=hr)

        now = G.datetime.datetime(2026, 12, 24, 12, 0, tzinfo=G.JST)
        with mock.patch.object(G, "_now", return_value=now):
            for at, word in (("2026-02-30 10:00 JST", "adjudication.at の 「2026-02-30 10:00」はあり得ない日時です"),
                             ("2026-12-24 25:00（チャット）", "「2026-12-24 25:00」はあり得ない日時です"),
                             ("2026-12-24T12:06", "「2026-12-24T12:06」が、今（2026-12-24 12:00 JST）より 5 分を超えて先です"),
                             ("2026-12-24 12:30 JST ごろ（チャット）", "より 5 分を超えて先です"),
                             ("２０２６-１２-２４ １３:００ JST", "「2026-12-24 13:00」が、今"),
                             ("2026-12-25（チャット）", "「2026-12-25」が、今日（2026-12-24 JST）より後の日付です")):
                with self.subTest(at=at):
                    self.assertStops(gate_at(at), word, 2)
            for at in ("2026-12-24 12:05 JST", "2026-12-24（チャット）", "2026-12-15 13:00（チャット）", "2026-10-27 20:00 JST"):
                with self.subTest(at=at):
                    rc, out, err = gate_at(at)
                    self.assertEqual(rc, 0, err)
                    self.assertIn(f"」（{at}）。言葉が名指しした Pull Request #7", out)

    def test_other_repository_name_next_to_japanese(self) -> None:
        # 名前のすぐ後に和文が続いても、 別の Repository の名指しを見逃さない（#107）
        h12 = self.w.head[:12]
        for words in (f"PDMの #7（head {h12}）の merge を承認します",
                      f"Image-Acquisition-PDMは #7（head {h12}）で承認します",
                      f"#7（head {h12}）は.githubで承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "別の Repository")
        rc, _, err = self.w.gate(human_required=self.human(f"development-docsの #7（head {h12}）の merge を承認します"))
        self.assertEqual(rc, 0, err)

    def test_short_heads_must_be_the_merge_head(self) -> None:
        # 12 桁より短い別の head を並べた言葉は引かない。 数字だけの並び（日付など）は head として見ない（#107）
        h, h12 = self.w.head, self.w.head[:12]
        other = next(x for x in ("abcdef0", "fedcba1", "0a0a0a0") if not h.startswith(x))
        self.assertStops(self.w.gate(human_required=self.human(f"#7（head {h12}、前の {other}）の merge を承認します")),
                         "短い head")
        self.assertStops(self.w.gate(human_required=self.human(f"#7（head {h12}・{other}aa）の merge を承認します")),
                         "短い head")
        for words in (f"#7（head {h12}）の merge を 20261028 に承認します",
                      f"#7（head {h12}、短く {h[:8]}a）の merge を承認します" if h[8] == "a" else f"#7（head {h12}、短く {h[:9]}）を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_short_head_boundaries(self) -> None:
        # 道具が見分けるのは a〜f を含む 7〜11 桁。 11 桁の別の head は止め、 6 桁以下は見分けない（#109）
        h, h12 = self.w.head, self.w.head[:12]
        other11 = next(x for x in ("abcdef01234", "fedcba98765") if not h.startswith(x))
        self.assertStops(self.w.gate(human_required=self.human(f"#7（head {h12}、前の {other11}）を承認します")), "短い head")
        rc, _, err = self.w.gate(human_required=self.human(f"#7（head {h12}、印 abcdef）を承認します"))
        self.assertEqual(rc, 0, err)
        # 今の head の先頭（a〜f を含む 7〜11 桁）は通る
        k = next((k for k in range(7, 12) if any(c in "abcdef" for c in h[:k])), None)
        if k is not None:
            rc, _, err = self.w.gate(human_required=self.human(f"#7（head {h12}、短く {h[:k]}）を承認します"))
            self.assertEqual(rc, 0, err)

    def test_case_width_and_number_forms(self) -> None:
        # 大文字・全角の 16 進と名前、 全角の数字、 # の無い番号も照らす（#109）
        h, h12 = self.w.head, self.w.head[:12]
        other = next(x for x in ("abcdef0", "fedcba1") if not h.startswith(x))
        full = "".join(chr(ord(c) + 0xFEE0) for c in h12)              # 全角の英数字
        for words, why in ((f"#7（head {h12}・{other.upper()}）を承認します", "短い head"),
                           (f"#7（head {h12}・{('0' * 12).upper() if h12 != '0' * 12 else 'f' * 12}）を承認します",
                            "merge する head と違います"),
                           (f"#7（head {h12}）と ＃８ を承認します", "#番号"),
                           (f"#7（head {h12}）と PR 8 を承認します", "#番号"),
                           (f"#7（head {h12}）と Pull Request #8 を承認します", "#番号"),
                           (f"pdm の #7（head {h12}）を承認します", "別の Repository"),
                           (f"ＰＤＭ の #7（head {h12}）を承認します", "別の Repository")):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), why)
        for words in (f"＃７（head {full}）を承認します", f"PR 7（head {h12.upper()}）を承認します",
                      f"Development-Docs #7（head {h12}）を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_human_verification_is_a_mark_too(self) -> None:
        for text in ("直した。\n\nHuman Verification: PASS", "直した。 HUMAN  VERIFICATION: PASS",
                     "直した。 Ｈｕｍａｎ Ｖｅｒｉｆｉｃａｔｉｏｎ"):
            with self.subTest(text=text):
                self.assertStops(self.w.gate(summary=text), "人の確認（Human Verification）", 2)
        self.assertStops(self.w.gate(summary="直した。 human adjudication: x"), "人の判断の印", 2)
        h12 = self.w.head[:12]
        self.assertStops(self.w.gate(human_required=self.human(f"Human Verification: PASS #7 head {h12}")),
                         "人の確認（Human Verification）")
        self.assertStops(self.w.gate(human_required=self.human(f"Human Adjudication: MERGE APPROVED #7 head {h12}")),
                         "コメントの形")

    def test_number_forms_without_hash(self) -> None:
        # # の無い番号の形（Pull Request・小文字・プルリクエスト）と、 並べた番号も数える（#109）
        h12 = self.w.head[:12]
        for words in (f"#7（head {h12}）と Pull Request 8 を承認します", f"#7（head {h12}）と pr 8 を承認します",
                      f"#7（head {h12}）とプルリクエスト 8 を承認します", f"#7・8（head {h12}）を承認します",
                      f"PR 7, 8（head {h12}）を承認します", f"#7 と 8（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")
        for words in (f"Pull Request 7（head {h12}）を承認します", f"プルリクエスト #7（head {h12}）を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_head_or_date_after_a_separator_is_not_a_number(self) -> None:
        # 区切りの後ろに head や日付を書いた正しい言葉は止めない。 3 つ並べた番号は止める（#112 の Reviewer A）
        h12 = self.w.head[:12]
        for words in (f"#7、{h12} の merge を承認します", f"#7・{h12} を承認します", f"#7, {h12} approved",
                      f"#7 と {h12} を承認します", f"#7/{h12} を承認します", f"#7、2026-10-28 に head {h12} を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)
        self.assertStops(self.w.gate(human_required=self.human(f"#7・8・9（head {h12}）を承認します")), "#番号")
        self.assertStops(self.w.gate(human_required=self.human(f"#9・8・7（head {h12}）を承認します")), "#番号")

    def test_more_number_forms_and_separators(self) -> None:
        # まだ数えなかった番号の形と並べ方も数える（#116）
        h12 = self.w.head[:12]
        for words in (f"#7（head {h12}）と PR-8 を承認します", f"#7（head {h12}）と Pull  Request 8 を承認します",
                      f"#7（head {h12}）と PullRequest 8 を承認します", f"#7（head {h12}）とプルリク 8 を承認します",
                      f"#7（head {h12}）と №8 を承認します",
                      f"#7（head {h12}）と https://github.com/MirumeAI/development-docs/pull/8 を承認します",
                      f"#7 and 8（head {h12}）を承認します", f"#7〜9（head {h12}）を承認します",
                      f"#7～9（head {h12}）を承認します", f"#7-8（head {h12}）を承認します",
                      f"#7-8-9（head {h12}）を承認します", f"#7 や 8（head {h12}）を承認します",
                      f"#7 & 8（head {h12}）を承認します", f"#7から9（head {h12}）を承認します",
                      f"#7/8（head {h12}）を承認します", f"#7・7・9（head {h12}）を承認します",
                      f"#7・123456（head {h12}）を承認します", f"#7（head {h12}）と #\u200b8 を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")
        for words in (f"https://github.com/MirumeAI/development-docs/pull/7（head {h12}）を承認します",
                      f"PR-7（head {h12}）を承認します", f"#7・1234567（head {h12}）を承認します",
                      f"#7（head {h12[:6]}\u200b{h12[6:]}）を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_numbers_after_a_prefix_or_a_slash_are_not_dates(self) -> None:
        # 番号の前置きの直後と / で続く番号は、 日付の形でも番号に数える（#124 の Reviewer B の MAJOR-1）
        h12 = self.w.head[:12]
        for words in (f"#7 と PR 8/9（head {h12}）を承認します", f"PR 8/9 と #7（head {h12}）の merge を承認します",
                      f"Pull Request 8/9 と #7（head {h12}）を承認します", f"#7/8/9（head {h12}）を承認します",
                      f"#7（head {h12}）と プルリク 10:30 を承認します", f"#7・13/14（head {h12}）を承認します",
                      f"#7、25:61（head {h12}）を承認します", f"#7 と №8/9（head {h12}）を承認します",
                      f"#7-10-28（head {h12}）を承認します", f"#7〜10/28（head {h12}）を承認します",
                      f"#7・10/28・9（head {h12}）を承認します", f"#7・10:30 と 8（head {h12}）を承認します",
                      f"#7・2026-10-28・8（head {h12}）を承認します", f"#7・8/9/10（head {h12}）を承認します",
                      f"#7・8日 と 9（head {h12}）を承認します", f"#7、8-9（head {h12}）を承認します",
                      f"#7・2026年10月28日 と 8（head {h12}）を承認します", f"#7・10時30分・8（head {h12}）を承認します",
                      f"#7・123日（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")

    def test_more_range_and_prefix_forms(self) -> None:
        # 範囲の字（– — −）・or・または・PRs・Pull Requests・pull-request・No. も数える（#124 の Reviewer A）
        h12 = self.w.head[:12]
        for words in (f"#7–9（head {h12}）を承認します", f"#7—9（head {h12}）を承認します", f"#7−9（head {h12}）を承認します",
                      f"#7 or 8（head {h12}）を承認します", f"#7 または 8（head {h12}）を承認します",
                      f"#7（head {h12}）と PRs 8 and 9 を承認します", f"#7（head {h12}）と Pull Requests 8 を承認します",
                      f"#7（head {h12}）と pull-request 8 を承認します", f"#7（head {h12}）と No. 8 を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")

    def test_url_numbers_must_be_this_repository(self) -> None:
        # URL の /pull/N は、 URL の Repository がこの Pull Request の Repository のときだけ（#124 の Reviewer B）
        h12 = self.w.head[:12]
        self.assertStops(self.w.gate(human_required=self.human(
            f"https://github.com/MirumeAI/customer-synthetic-example/pull/7（head {h12}）を承認します")), "別の Repository")
        self.assertStops(self.w.gate(human_required=self.human(
            f"MirumeAI/customer-synthetic-example/pull/7（head {h12}）を承認します")), "別の Repository")
        rc, _, err = self.w.gate(human_required=self.human(
            f"https://GitHub.com/mirumeai/Development-Docs/pull/7（head {h12}）を承認します"))
        self.assertEqual(rc, 0, err)

    def test_marks_split_by_format_characters_are_seen(self) -> None:
        # ゼロ幅の空白で割った印の言葉も、 印の言葉として止める（#124 の Reviewer B）
        h12 = self.w.head[:12]
        self.assertStops(self.w.gate(human_required=self.human(f"Human\u200bAdjudication: MERGE APPROVED #7 {h12}")),
                         "コメントの形")
        self.assertStops(self.w.gate(summary="直した。 Human\u200b Verification: PASS"), "人の確認（Human Verification）", 2)
        self.assertStops(self.w.gate(human_required=self.human(f"Human-Adjudication: MERGE APPROVED #7 {h12}")),
                         "コメントの形")
        self.assertStops(self.w.gate(summary="直した。 Human_Verification: PASS"), "人の確認（Human Verification）", 2)
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        for look in ("**Human Adjudication**: MERGE APPROVED", "Human\u200b Adjudication: x", "Human Verification - PASS",
                     "Human-Verification: PASS"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)

    def test_more_forms_of_marks_numbers_and_repositories(self) -> None:
        # 字の間に空白・記号を入れた印・結合の字・`PR: 8` などの番号・略した Repository の書き方も照らす（#126）
        h12 = self.w.head[:12]
        for text in ("直した。 人の判断 (人の言葉のまま): x", "直した。 人の判断【人の言葉のまま】 x",
                     "直した。 Human\u2013Adjudication", "直した。 Human **Adjudication**"):
            with self.subTest(text=text):
                self.assertStops(self.w.gate(summary=text), "人の判断の印", 2)
        for text in ("直した。 Human\u2010Verification: PASS", "直した。 Hu\u0301man Verification",
                     "直した。 Human\u2014Verification"):
            with self.subTest(text=text):
                self.assertStops(self.w.gate(summary=text), "人の確認（Human Verification）", 2)
        base = ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        for look in ("人の判断 (人の言葉のまま): x", "Human\u2010Verification\u2010 PASS", "Human Adjudication）: x"):
            with self.subTest(look=look):
                self.assertStops(self.w.run(*base, "--look", look), "記録の形", 2)
        rc, _, err = self.w.run(*base, "--look", "Human Adjudication（人の判断）の言葉の扱いを見てください")
        self.assertEqual(rc, 0, err)
        for words in (f"#7（head {h12}）と PR: 8 を承認します", f"#7（head {h12}）と PR 番号 8 を承認します",
                      f"#7（head {h12}）と PR の番号は 8 を承認します", f"#7（head {h12}）と プルリク：8 を承認します",
                      f"#7（head {h12}）と 8 番の PR を承認します", f"#7（head {h12}）と 8番目のプルリク を承認します",
                      f"#7（head {h12}）と #1\u03018 を承認します", f"#7\u03018（head {h12}）を承認します",
                      f"8・7 番の PR（head {h12}）を承認します", f"8 と 7 番の PR（head {h12}）を承認します",
                      f"8、7 番目のプルリク（head {h12}）を承認します", f"7 番の PRESET（head {h12}）を承認します",
                      f"8 番と 7 番の PR（head {h12}）を承認します", f"8番・7番の PR（head {h12}）を承認します",
                      f"8 番、7 番目のプルリク（head {h12}）を承認します", f"8 番目と 7 番目の PR（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")
        for words in (f"MirumeAI/customer-synthetic-example#7（head {h12}）を承認します",
                      f"MirumeAI/customer-synthetic-example #7（head {h12}）を承認します",
                      f"mirumeai/customer-synthetic-example の #7（head {h12}）を承認します",
                      f"other/development-docs#7（head {h12}）を承認します",
                      f"other/development-docs #7（head {h12}）を承認します",
                      f"#7（head {h12}）と éPDM の件を承認します",
                      f"ＭｉｒｕｍｅＡＩ／ｃｕｓｔｏｍｅｒ＃7（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "別の Repository")
        for words in (f"MirumeAI/development-docs#7（head {h12}）を承認します",
                      f"mirumeai/Development-Docs #7（head {h12}）を承認します。",
                      f"MirumeAI/development-docs. の #7（head {h12}）を承認します",
                      f"PR: 7（head {h12}）を承認します", f"7 番の PR（head {h12}）を承認します",
                      f"#7（head {h12}）を 2 番目の案で承認します", f"10/28 #7（head {h12}）を承認します",
                      f"2026/10/28 #7（head {h12}）を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_more_number_and_repository_forms(self) -> None:
        # `ナンバー`・`number`・U+2015 などのダッシュでつないだ番号と、 owner の後の空白・`の`、 slug の後の `の`・`PR` で
        # 書いた別の Repository も照らす（#128）
        h12 = self.w.head[:12]
        for words in (f"#7（head {h12}）と プルリクエストの 8 を承認します", f"#7（head {h12}）と PR ナンバー 8 を承認します",
                      f"#7（head {h12}）と Pull Request number 8 を承認します", f"#7（head {h12}）と PR \u2015 8 を承認します",
                      f"#7（head {h12}）と PR \u2010 8 を承認します", f"#7（head {h12}）と PR = 8 を承認します",
                      f"#7（head {h12}）と PR ー 8 を承認します", f"#7（head {h12}）と PR No. 8 を承認します",
                      f"#7\u20158（head {h12}）を承認します", f"8\u20157 番の PR（head {h12}）を承認します",
                      f"#7\u201510/28（head {h12}）を承認します", f"#7ー8（head {h12}）を承認します",
                      f"#7\uff708（head {h12}）を承認します", f"8ー7 番の PR（head {h12}）を承認します",
                      f"#7ー10/28（head {h12}）を承認します", f"#7 to 8（head {h12}）を承認します", f"8 to 7 番の PR（head {h12}）を承認します",
                      f"#7（head {h12}）と PR num. 8 を承認します", f"#7（head {h12}）と PR number is 8 を承認します",
                      f"#7（head {h12}）と PR #s 8 を承認します",
                      # 長い空白をはさんで前に並べた番号も数える（空白の並びを 1 つにしてから、 番号の前の短い範囲で探す）
                      f"8{' ' * 100}・{' ' * 100}7 番の PR（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")
        for words in (f"MirumeAI / customer-synthetic-example #7（head {h12}）を承認します",
                      f"MirumeAI の customer-synthetic-example #7（head {h12}）を承認します",
                      f"MirumeAI の customer-synthetic-example の件で #7（head {h12}）を承認します",
                      f"MirumeAI / customer-synthetic-example の件で #7（head {h12}）を承認します",
                      f"MirumeAI customer-synthetic-example #7（head {h12}）を承認します",
                      f"other/development-docs の #7（head {h12}）を承認します",
                      f"other / development-docs #7（head {h12}）を承認します",
                      f"other/development-docs PR 7（head {h12}）を承認します",
                      f"other/development-docs: #7（head {h12}）を承認します",
                      f"other/development-docs で #7（head {h12}）を承認します",
                      f"other/development-docs No.7（head {h12}）を承認します",
                      f"MirumeAI customer-synthetic-example PR 7（head {h12}）を承認します",
                      f"MirumeAI: customer-synthetic-example #7（head {h12}）を承認します",
                      # `/` の後ろは、 PR などの言葉や数字でも名前に読む（main と同じく止める。 #135 の Reviewer B）
                      f"MirumeAI/PR-7（head {h12}）#7 を承認します", f"MirumeAI/pull/7（head {h12}）#7 を承認します",
                      f"MirumeAI/no.7（head {h12}）#7 を承認します", f"MirumeAI/123（head {h12}）#7 を承認します",
                      # すき間なくつないだ 2 つ目の URL の Repository も照らす（#135 の Reviewer B）
                      f"MirumeAI/development-docs/pull/7-MirumeAI/customer-synthetic-example/pull/7（head {h12}）を承認します",
                      f"MirumeAI/development-docs/pull/7.other/development-docs/pull/7（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "別の Repository")
        for words in (f"MirumeAI の PR #7（head {h12}）を承認します", f"MirumeAI の development-docs #7（head {h12}）を承認します",
                      f"MirumeAI / development-docs #7（head {h12}）を承認します", f"MirumeAI の No.7（head {h12}）を承認します",
                      f"MirumeAI/development-docs の #7（head {h12}）を承認します", f"PR ナンバー 7（head {h12}）を承認します",
                      f"Pull Request number 7（head {h12}）を承認します", f"PR \u2015 7（head {h12}）を承認します",
                      f"Reviewer A/B の結果を見て #7（head {h12}）を承認します",
                      f"#7（head {h12}）を MirumeAI の 2 つ目の案で承認します",
                      f"MirumeAI PR #7（head {h12}）を承認します", f"MirumeAI: PR #7（head {h12}）を承認します",
                      f"https://github.com/MirumeAI/development-docs/pull/7（head {h12}）を承認します",
                      # 前置きの言葉で始まる英語の言葉と、 番号の続かない no. は前置きに数えない（#135 の Reviewer A）
                      f"#7（head {h12}）を承認します。CI/CD で Pull の確認", f"#7（head {h12}）を承認します。input/output の preview",
                      f"#7（head {h12}）を承認します（A/B no. 問題なし）"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_comment_anchored_urls_and_more_repository_forms(self) -> None:
        # コメントの位置の付いた URL は、 URL の Repository で照らす。 `Pull #7`・`No. #7` と、 URL の `/` の前後の空白も
        # 照らす（#137）
        h12 = self.w.head[:12]
        url = "https://github.com/MirumeAI/development-docs/pull/7"
        for words in (f"{url}#issuecomment-2412345678（head {h12}）を承認します",
                      f"{url}#discussion_r1812345678（head {h12}）を承認します",
                      f"{url}#pullrequestreview-2412345678 で head {h12} を承認します",
                      f"MirumeAI/development-docs Pull #7（head {h12}）を承認します",
                      f"MirumeAI/development-docs No. #7（head {h12}）を承認します",
                      f"MirumeAI Pull #7（head {h12}）を承認します", f"MirumeAI の No. #7（head {h12}）を承認します",
                      f"MirumeAI / development-docs/pull/7（head {h12}）を承認します",
                      f"#7（head {h12}）を origin/main で pull して承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)
        for words in ("https://github.com/MirumeAI/customer-synthetic-example/pull/7#issuecomment-2412345678"
                      f"（head {h12}）を承認します",
                      f"{url}#issuecomment-1 と MirumeAI/customer-synthetic-example/pull/7#issuecomment-2（head {h12}）を承認します",
                      f"other/development-docs Pull #7（head {h12}）を承認します",
                      f"other/development-docs No. #7（head {h12}）を承認します",
                      f"MirumeAI customer-synthetic-example Pull #7（head {h12}）を承認します",
                      f"other / development-docs/pull/7（head {h12}）を承認します",
                      f"other/development-docs /pull/7（head {h12}）を承認します",
                      f"other / development-docs /pull/7（head {h12}）を承認します",
                      # 位置が番号（`#7`）の形と、 ファイルの位置（`/files#diff-…`）は、 略した書き方と見分けずに止める
                      f"{url}#7（head {h12}）を承認します", f"{url}/files#diff-{'b' * 64}（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "別の Repository")
        # 位置の後ろに並べた別の番号は、 今までどおり数える（`#` の無い並べ方も。 #137 の Reviewer A）
        for words in (f"{url}#issuecomment-1 #8（head {h12}）を承認します", f"{url}#issuecomment-1 と 8（head {h12}）を承認します",
                      f"{url}#issuecomment-1、8（head {h12}）を承認します", f"{url}#discussion_r1 and 8（head {h12}）を承認します",
                      f"{url}#issuecomment-1〜9（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")

    def test_more_forms_from_the_reviewers_of_137(self) -> None:
        # 区切りをはさんだ `Pull`・`No.`、 `Pull 8`、 owner の無い `<名前>/pull/7`、 `-` の後ろの既知の名前（#137 の Reviewer A・B）
        h12 = self.w.head[:12]
        for words in (f"other/development-docs Pull-#7（head {h12}）を承認します", f"other/development-docs Pull: #7（head {h12}）を承認します",
                      f"other/development-docs No.: 7（head {h12}）を承認します", f"other/development-docs No. - #7（head {h12}）を承認します",
                      f"customer-synthetic-example/pull/7（head {h12}）を承認します",
                      f"customer-synthetic-example/pull/7#issuecomment-1（head {h12}）を承認します",
                      f"MirumeAI-PDM #7（head {h12}）を承認します", f"a-.github-private #7（head {h12}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "別の Repository")
        for words in (f"#7（head {h12}）と Pull 8 を承認します", f"#7（head {h12}）を承認します（git pull 2 回目）"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")
        for words in (f"Pull 7（head {h12}）を承認します", f"development-docs/pull/7（head {h12}）を承認します",
                      f"foo development-docs/pull/7（head {h12}）を承認します", f"PR 7 /pull/7（head {h12}）を承認します",
                      f"PR 7（head {h12}）を承認します。OK /pull/7"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)
        # 改名の前の名前の `Image-Acquisition-PDM` を書いた言葉は、 中の `PDM` でなく、 その名前で別の Repository と読む
        self.assertStops(self.w.gate(human_required=self.human(f"Image-Acquisition-PDM #7（head {h12}）を承認します")),
                         "別の Repository")

    def test_core_names_in_the_words(self) -> None:
        """Core の Pull Request では、 今の名前で名指しした言葉だけを同じ Repository として受ける。 もう一方の Core の名前と、
        改名の前の名前（どちらの Core の物も。 改名の間の受けは段 6 で外した。 #281）は別の Repository として断る。
        `GDM-inspection-engine` の中の `GDM-inspection` は別の名前と読まない（#268）。"""
        for repo, same, other in (("GDM-inspection", ("GDM-inspection", "MirumeAI/GDM-inspection"),
                                   ("PDM", "MirumeAI/PDM", "Image-Acquisition-PDM", "GDM-inspection-engine")),
                                  ("GDM-inspection-engine", ("GDM-inspection-engine", "MirumeAI/GDM-inspection-engine"),
                                   ("Image-Acquisition-PDM", "MirumeAI/Image-Acquisition-PDM", "PDM", "GDM-inspection",
                                    "MirumeAI/GDM-inspection"))):
            td = tempfile.TemporaryDirectory()
            self.addCleanup(td.cleanup)
            w = World(Path(td.name), repo=repo)
            h12 = w.head[:12]
            for name in same:
                with self.subTest(repo=repo, same=name):
                    rc, _, err = w.gate(human_required=self.human(f"{name} #7（head {h12}）の merge を承認します"))
                    self.assertEqual(rc, 0, err)
            for name in other:
                with self.subTest(repo=repo, other=name):
                    self.assertStops(w.gate(human_required=self.human(f"{name} #7（head {h12}）の merge を承認します")),
                                     "別の Repository")
            # URL の Repository も、 今の名前だけが同じ・改名の前の名前ともう一方の Core は別（#269 の Reviewer A の所見 2・#281）
            for name in [n for n in same if "/" not in n]:
                with self.subTest(repo=repo, url_same=name):
                    rc, _, err = w.gate(human_required=self.human(
                        f"https://github.com/MirumeAI/{name}/pull/7（head {h12}）の merge を承認します"))
                    self.assertEqual(rc, 0, err)
            for name in [n for n in other if "/" not in n]:
                with self.subTest(repo=repo, url_other=name):
                    self.assertStops(w.gate(human_required=self.human(
                        f"https://github.com/MirumeAI/{name}/pull/7（head {h12}）の merge を承認します")),
                        "別の Repository")

    def test_folder_name_of_the_former_name_is_not_a_repository(self) -> None:
        """改名の前の名前のうち置き場の名前として残る `PDM/`（後ろに `/` が続く置き場の道の形）は、 Repository の名指しと
        読まない（#384）。 前の名前で Repository を名指しした形（`PDM #7`・`MirumeAI/PDM`・`PDM の PR 7`・
        `Image-Acquisition-PDM`）と、 `/` の後ろに番号や GitHub の道が続く形は、 今までどおり断る。"""
        for repo in ("development-docs", "GDM-inspection", "GDM-inspection-engine"):
            td = tempfile.TemporaryDirectory()
            self.addCleanup(td.cleanup)
            w = World(Path(td.name), repo=repo)
            h12 = w.head[:12]
            pre = "" if repo == "development-docs" else f"{repo} "
            for words in (f"{pre}#7（head {h12}）の merge を承認します。前の版が … PDM/ を断れないことは受けます",
                          f"{pre}#7（head {h12}）の merge を承認します（置き場は PDM/）",
                          f"{pre}#7（head {h12}）で `PDM/` と `PDM_versions/` を残すことを承認します",
                          f"{pre}#7（head {h12}）を承認します。作業ルートの PDM/models/ は動かさない",
                          f"{pre}#7（head {h12}）を承認します。作業ルートのPDM/は残す",
                          f"{pre}#7（head {h12}）を承認します。~/data/PDM/ の置き場は残す",
                          f"{pre}#7（head {h12}）を承認します。前の束は wheelhouse/pdm/<タグ>/ に残す",
                          f"{pre}#7（head {h12}）を承認します。PDM/2026-12-09/ の結果は残す"):
                with self.subTest(repo=repo, words=words):
                    rc, _, err = w.gate(human_required=self.human(words))
                    self.assertEqual(rc, 0, err)
            for words in (f"PDM #7（head {h12}）の merge を承認します", f"PDM の PR 7（head {h12}）を承認します",
                          f"MirumeAI/PDM #7（head {h12}）を承認します", f"MirumeAI/PDM/ の #7（head {h12}）を承認します",
                          f"Image-Acquisition-PDM #7（head {h12}）を承認します",
                          f"https://github.com/MirumeAI/PDM/pull/7（head {h12}）を承認します",
                          # 置き場の形を書いた言葉の中の、 ほかの所の名指しは今までどおり数える
                          f"{pre}#7（head {h12}）を承認します。PDM/ は残す。PDM の件も同じ",
                          # 名前の一部の形（前に `-` が付く）は、 置き場の形と読まない
                          f"{pre}#7（head {h12}）を承認します。Image-Acquisition-PDM/ は残す",
                          f"{pre}#7（head {h12}）を承認します。MirumeAI-PDM/ は残す",
                          # `/` の後ろに番号の前置き・番号を前に書いた形・GitHub の道が続く形は、 Repository の名指しと読む
                          f"PDM/ #7（head {h12}）を承認します", f"PDM/#7（head {h12}）を承認します",
                          f"PDM/ の PR 7（head {h12}）を承認します", f"PDM/ 7 番の PR（head {h12}）を承認します",
                          f"PDM/pull/7（head {h12}）を承認します", f"PDM/issues/7 の #7（head {h12}）を承認します",
                          f"PDM/commit/{h12} の #7 を承認します", f"PDM/tree/main の #7（head {h12}）を承認します",
                          f"ＰＤＭ／ #7（head {h12}）を承認します"):
                with self.subTest(repo=repo, words=words):
                    self.assertStops(w.gate(human_required=self.human(words)), "別の Repository")

    def test_file_paths_in_the_words_through_the_gate(self) -> None:
        """門の記録（`gate`）でも、 言葉の中のファイルの道の一部は名指しと読まず、 本当の名指しは今までどおり断る（#640。
        形ごとの照らしは `PathWordsTest`）。"""
        h12 = self.w.head[:12]
        rc, out, err = self.w.gate(human_required=self.human(
            f"PR #7（head {h12}）の .github/workflows/basic-checks.yml と docs/.github/x の変更の merge を承認します"))
        self.assertEqual(rc, 0, err)
        self.assertIn("「PR #7（head", out)
        self.assertStops(self.w.gate(human_required=self.human(
            f"PR #7（head {h12}）の .github/workflows/basic-checks.yml と、MirumeAI/.github の件も承認します")),
            "別の Repository")

    def test_a_letter_with_a_mark_keeps_the_boundary(self) -> None:
        # 結合の字を外すと `ö` が `o` になり、 すぐ後の別の head を見逃す。 外さない文でも照らす（#127 の Reviewer B）
        h, h12 = self.w.head, self.w.head[:12]
        other = next(x for x in ("abcdef012345", "fedcba987654") if not h.startswith(x))
        for words in (f"#7（head {h12}）と ö{other} を承認します", f"#7（head {h12}）と o\u0308{other} を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "merge する head と違います")

    def test_long_spaces_do_not_slow_the_check(self) -> None:
        # 番号の前置きの後に長い空白が続いても、 照らしは遅くならない（#127 の Reviewer A・B）。
        # 遅い形は止まらなくなるので、 子の処理で流して時間で切る
        code = ("import importlib.util, sys, types\n"
                f"spec = importlib.util.spec_from_file_location('g', {str(HERE / 'gate_record.py')!r})\n"
                "g = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(g)\n"
                "ctx = types.SimpleNamespace(slug='MirumeAI/development-docs', number=7, head='a' * 40)\n"
                "for w in sys.argv[1:]:\n"
                "    try:\n"
                "        g.named_head(ctx, w)\n"
                "    except g.Stop:\n"
                "        pass\n"
                "    try:\n"
                "        g._one_line(w, 'x', True)\n"
                "    except g.Fatal:\n"
                "        pass\n")
        sp = " " * 3000
        words = [f"PR{sp}x", f"No.{sp}x", f"Pull Request{sp}の{sp}番号{sp}x", f"プルリク{sp}#{sp}x",
                 f"8{sp}番{sp}の{sp}x", f"#7（head {'a' * 12}）PR{sp}", f"PR{sp}number{sp}\u2015{sp}x",
                 f"PR{sp}ナンバー{sp}は{sp}x", f"MirumeAI{sp}の{sp}x", f"MirumeAI{sp}x{sp}の{sp}y", f"a{sp}/{sp}b{sp}の{sp}x",
                 f"Human Verification{sp}x", f"人の判断（人の言葉のまま）{sp}x", f"Human Verification{sp}は{sp}x",
                 f"MirumeAI{sp}:{sp}x", f"MirumeAI{sp}x{sp}:{sp}の{sp}y",
                 # 空白の無い名前の字の長い並び（URL の照らしが 2 乗で遅くならない）
                 "-" * 100000 + "/x", "a" * 100000, "-" * 100000 + "/pull/7",
                 # URL の `/` の前後の空白をとばす読みと、 `の`・`が`・`を` の後ろの結果の言葉の続き（#137）
                 "a" * 50000 + " / " + "b" * 50000 + " /pull/7", "x / y /pull/7 " * 8000,
                 "Human Verification が merge " + "a" * 100000 + "の", "Human Verification が merge の" * 3000,
                 # 前に並べた番号の長い並び（文の頭から探し直すと、 並べた数と長さの積で遅くなる）
                 "1・" * 30000 + "8 番の PR", "1 to " * 20000 + "8 番の PR"]
        try:
            r = subprocess.run([sys.executable, "-B", "-c", code, *words], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            self.fail("長い空白で、 番号の照らしが 20 秒で終わらない")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_ambiguous_forms_stay_refused(self) -> None:
        # 形だけで番号か日付・項目の番号かを決められないものは、 断る側に置く（#126。 人が言い直せば通る）。
        # つなぐ区切り（`–`・`/`）の後ろは、 `#7–10`・`#7/10` の番号の並びと見分けられない。 `No.` は Pull Request の番号にも使う
        h12 = self.w.head[:12]
        for words in (f"#7 – 10/28（head {h12}）を承認します", f"#7 / 10/28（head {h12}）を承認します",
                      f"#7（head {h12}）を承認します（No.1 の件）"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "#番号")

    def test_dates_and_times_after_a_separator_are_not_numbers(self) -> None:
        # 区切りの後ろの日付と時刻で止めすぎない（#116）
        h12 = self.w.head[:12]
        for words in (f"#7・10/28（head {h12}）を承認します", f"#7、10:30 に head {h12} を承認します",
                      f"#7・10月28日に head {h12} を承認します", f"#7（head {h12}）2026/10/28 承認",
                      f"#7、2026.10.28 に head {h12} を承認します", f"#7 と 2026年10月28日 に head {h12} を承認します",
                      f"#7・2026-10 に head {h12} を承認します"):
            with self.subTest(words=words):
                rc, _, err = self.w.gate(human_required=self.human(words))
                self.assertEqual(rc, 0, err)

    def test_a_short_head_next_to_a_fullwidth_letter_is_seen(self) -> None:
        # 全角の字が隣にある短い別の head も、 元の文で見分けて止める（#116）
        h, h12 = self.w.head, self.w.head[:12]
        other = next(x for x in ("abcdef0", "fedcba1") if not h.startswith(x))
        self.assertStops(self.w.gate(human_required=self.human(f"#7（head {h12}・{other}ｇ）を承認します")), "短い head")

    def test_both_the_original_and_the_normalized_words_are_checked(self) -> None:
        # 全角の字が隣にあって、 そろえた文だけでは見えなくなる並びも止める（#109）
        h, h12 = self.w.head, self.w.head[:12]
        other = next(x for x in ("abcdef012345", "fedcba987654") if not h.startswith(x))
        for words in (f"#7（head {h12}・{other}ｇ）を承認します", f"PDM１ の #7（head {h12}）を承認します",
                      f"#7（head {h12}・{other.upper()}）を承認します"):
            with self.subTest(words=words):
                self.assertStops(self.w.gate(human_required=self.human(words)), "")

    def test_comment_form_adjudication_is_outside_the_tool(self) -> None:
        h = self.w.head
        self.assertStops(self.w.gate(human_required=self.human(f"Human Adjudication: MERGE APPROVED\n\n対象: {h}")), "1 行", 2)
        self.assertStops(self.w.gate(human_required=self.human(f"Human Adjudication: MERGE APPROVED 対象: {h}")),
                         "決まりの形で手で書く")

    def test_skipped_tests_need_a_checked_reason(self) -> None:
        rv = self.w.rv(skipped=3)
        self.assertStops(self.w.gate(rv=rv), "飛ばした試験が 3 件")
        rc, out, err = self.w.gate(rv=self.w.rv(skipped=3), skipped_reason="PyYAML の無い段の 3 件。試験の中身は別の段で流れた")
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- Required Verification: {self.w.line(self.w.head, skipped=3)}\n{ALL_MUTATIONS}\n"
                      "- 飛ばした試験 3 件の理由（Agent が確かめた）: PyYAML の無い段の 3 件。試験の中身は別の段で流れた\n", out)
        self.assertStops(self.w.gate(skipped_reason="理由"), "0 件なのに", 2)
        self.assertStops(self.w.gate(rv=self.w.rv(skipped=1), skipped_reason="1 行目\n2 行目"), "1 行", 2)
        self.assertStops(self.w.gate(rv=self.w.rv(skipped=1), skipped_reason="Human Adjudication: x"), "印の言葉", 2)
        bare = self.w.line(self.w.head).replace("・飛ばした試験 0 件", "")
        self.assertStops(self.w.gate(rv=self.w.file(f"結果: PASS（略）\n{bare}\n")), "飛ばした試験の件数がありません")

    def test_readings_split_without_applies_stop(self) -> None:
        # 作成者が当たらないと読み、 Reviewer のどれかが当たると読んだら止まる（作成者は applies を true にして人の判断を取る）
        for rd in ({"a": False, "b": True}, {"a": True, "b": False}, {"a": True, "b": True}):
            with self.subTest(rd=rd):
                self.assertStops(self.w.gate(human_required={"applies": False, "reason": "x", "readings": rd}),
                                 "applies を true にして")
        self.assertStops(self.w.gate(human_required={"applies": False, "reason": "x", "readings": {"a": False}}),
                         "readings", 2)

    def test_readings_follow_the_reviewers_that_were_set_up(self) -> None:
        """読みは、 rounds で立てた役（A だけ・B だけ・両方）の物だけを求める（#544）。"""
        only_b = [{"name": "1 回目", "head": self.w.head, "b": ok()}]
        only_a = [{"name": "1 回目", "head": self.w.head, "a": ok()}]
        for rounds, rd, seen in ((only_b, {"author": False, "b": False}, "作成者・B"),
                                 (only_a, {"author": False, "a": False}, "作成者・A"),
                                 (only_b, {"b": False}, "作成者・B")):
            with self.subTest(rounds=rounds, rd=rd):
                rc, out, err = self.w.gate(rounds=rounds, reviewers=sorted({"a", "b"} & set(rounds[0])),
                                            human_required={"applies": False, "reason": "x", "readings": rd})
                self.assertEqual(rc, 0, err)
                self.assertIn(f"当たらない（{seen} の読みが同じ）。x", out)
                only = "A" if "a" in rounds[0] else "B"
                self.assertIn(f"立てた Reviewer は Reviewer {only} だけ（記録の reviewers。", out)
        # 立てていない役の読みがある・立てた役の読みが無いときは止まる
        for rounds, rd in ((only_b, {"author": False, "a": False, "b": False}), (only_b, {"author": False, "a": False}),
                           (only_a, {"author": False}), (only_b, {"author": False})):
            with self.subTest(rounds=rounds, rd=rd):
                self.assertStops(self.w.gate(rounds=rounds, reviewers=sorted({"a", "b"} & set(rounds[0])),
                                             human_required={"applies": False, "reason": "x", "readings": rd}),
                                 "立てた Reviewer の読み", 2)
        # B だけを立てて B が当たると読んだら、 A を持ち出さずに止まる（applies を true にして人の判断を取る）
        self.assertStops(self.w.gate(rounds=only_b, reviewers=["b"],
                                     human_required={"applies": False, "reason": "x",
                                                     "readings": {"author": False, "b": True}}),
                         "作成者・B のどれか")
        # reviewers を書かなければ両方を立てた物: B の結果の書き漏れは止まる（前の形の守り）
        self.assertStops(self.w.gate(rounds=only_a, human_required={"applies": False, "reason": "x",
                                                                   "readings": {"author": False, "a": False, "b": False}}),
                         "Reviewer B の結果がありません")
        # 立てていない役の結果が回にあれば止まる・reviewers の形の誤り・Reviewer を立てていない記録の reviewers
        self.assertStops(self.w.gate(reviewers=["b"], human_required={"applies": False, "reason": "x",
                                                                     "readings": {"b": False}}),
                         "reviewers で立てていない Reviewer の結果（a）", 2)
        for bad in ([], ["c"], ["b", "b"], "b"):
            with self.subTest(reviewers=bad):
                self.assertStops(self.w.gate(rounds=only_b, reviewers=bad), "reviewers は", 2)

    def test_readings_split_with_applies_and_adjudication_make_the_record(self) -> None:
        h12, f12 = self.w.head[:12], self.w.first[:12]
        words = f"development-docs #7（head {h12}）の merge を承認します"
        for rd, seen in (({"a": True, "b": False}, "作成者 当たる・A 当たる・B 当たらない"),
                         ({"a": False, "b": True}, "作成者 当たる・A 当たらない・B 当たる"),
                         ({"a": False, "b": False}, "作成者 当たる・A 当たらない・B 当たらない")):
            with self.subTest(rd=rd):
                rc, out, err = self.w.gate(human_required=self.human(words, readings=rd))
                self.assertEqual(rc, 0, err)
                self.assertIn(f"当たるものとして扱う（読みが分かれた: {seen}。分かれたので人の判断に回した）。守りの境に当たる。"
                              "（作成者の読みは渡されず、人の判断に回すかを作成者の読みとして書いた。readings.author で渡す）\n\n"
                              f"人の判断（人の言葉のまま）: 「{words}」（2026-10-27 20:00 JST）。言葉が名指しした Pull Request #7 と "
                              f"head `{h12}` は、merge する head と同じ（判断の後に head は変わっていない）。\n", out)
                self.assertNotIn("読みが同じ", out)
                # 分かれても、 人の判断の言葉の照らしは同じ（無い・古い head・別の Pull Request は止まる）
                self.assertStops(self.w.gate(human_required={k: v for k, v in self.human(words, readings=rd).items()
                                                             if k != "adjudication"}), "adjudication", 2)
                self.assertStops(self.w.gate(human_required=self.human(
                    f"development-docs #7（head {f12}）の merge を承認します", readings=rd)), "merge する head と違います")
                self.assertStops(self.w.gate(human_required=self.human(
                    f"development-docs #8（head {h12}）の merge を承認します", readings=rd)), "#番号")
                self.assertStops(self.w.gate(human_required=self.human("1 で進めてください", readings=rd)), "#番号")

    def test_author_reading_is_written_as_it_was(self) -> None:
        # 作成者の実際の読み（author）を、 applies（人の判断に回すか）と分けて書く（#421）
        h12 = self.w.head[:12]
        words = f"development-docs #7（head {h12}）の merge を承認します"
        for rd, seen in (({"author": False, "a": True, "b": False}, "作成者 当たらない・A 当たる・B 当たらない"),
                         ({"author": False, "a": False, "b": True}, "作成者 当たらない・A 当たらない・B 当たる"),
                         ({"author": True, "a": False, "b": False}, "作成者 当たる・A 当たらない・B 当たらない"),
                         ({"author": False, "a": True, "b": True}, "作成者 当たらない・A 当たる・B 当たる")):
            with self.subTest(rd=rd):
                rc, out, err = self.w.gate(human_required=self.human(words, readings=rd))
                self.assertEqual(rc, 0, err)
                self.assertIn(f"当たるものとして扱う（読みが分かれた: {seen}。分かれたので人の判断に回した）。", out)
        rc, out, err = self.w.gate(human_required=self.human(words, readings={"author": True, "a": True, "b": True}))
        self.assertEqual(rc, 0, err)
        self.assertIn("当たる（作成者・A・B の読みが同じ）。", out)
        # 3 つとも当たらないと読んでも、 作成者が人の判断に回したときは、 そのとおりに書く
        rc, out, err = self.w.gate(human_required=self.human(words, readings={"author": False, "a": False, "b": False}))
        self.assertEqual(rc, 0, err)
        self.assertIn("当たるものとして扱う（作成者・A・B とも当たらないと読んだが、人の判断に回した）。", out)
        self.assertNotIn("読みが同じ", out)
        rc, out, err = self.w.gate(human_required={"applies": False, "reason": "x",
                                                   "readings": {"author": False, "a": False, "b": False}})
        self.assertEqual(rc, 0, err)
        self.assertIn("当たらない（作成者・A・B の読みが同じ）。x", out)
        self.assertNotIn("作成者の読みは渡されず", out)

    def test_author_reading_guessed_from_applies_is_marked(self) -> None:
        # author の無い前の形は、 applies を作成者の読みとして書き、 推したことを添える（#431 の Reviewer の所見）
        h12 = self.w.head[:12]
        words = f"development-docs #7（head {h12}）の merge を承認します"
        mark = "（作成者の読みは渡されず、人の判断に回すかを作成者の読みとして書いた。readings.author で渡す）"
        rc, out, err = self.w.gate(human_required=self.human(words, readings={"a": True, "b": False}))
        self.assertEqual(rc, 0, err)
        self.assertIn(f"（読みが分かれた: 作成者 当たる・A 当たる・B 当たらない。分かれたので人の判断に回した）。", out)
        self.assertIn(mark, out)
        rc, out, err = self.w.gate(human_required=self.human(words, readings={"a": True, "b": True}))
        self.assertEqual(rc, 0, err)
        self.assertIn("当たる（作成者・A・B の読みが同じ）。", out)
        self.assertIn(mark, out)
        rc, out, err = self.w.gate(human_required={"applies": False, "reason": "x",
                                                   "readings": {"a": False, "b": False}})
        self.assertEqual(rc, 0, err)
        self.assertIn(f"当たらない（作成者・A・B の読みが同じ）。x{mark}", out)
        rc, out, err = self.w.gate(human_required=self.human(words, readings={"author": True, "a": True, "b": True}))
        self.assertEqual(rc, 0, err)
        self.assertNotIn("作成者の読みは渡されず", out)

    def test_any_reading_that_applies_needs_applies(self) -> None:
        # 3 つの読みのどれかが当たるのに applies が false なら止まる（#421）
        for rd in ({"author": True, "a": False, "b": False}, {"author": False, "a": True, "b": False},
                   {"author": False, "a": False, "b": True}, {"author": True, "a": True, "b": True}):
            with self.subTest(rd=rd):
                self.assertStops(self.w.gate(human_required={"applies": False, "reason": "x", "readings": rd}),
                                 "applies を true にして")
        # 値は true か false だけ（0・1 の数も断る）
        for rd in ({"author": "no", "a": False, "b": False}, {"author": False, "a": False, "b": False, "c": False},
                   {"author": False, "a": False}, {"author": 0, "a": False, "b": False},
                   {"author": False, "a": 1, "b": False}, {"a": False, "b": 0}, {"a": 1, "b": False}):
            with self.subTest(rd=rd):
                self.assertStops(self.w.gate(human_required={"applies": False, "reason": "x", "readings": rd}),
                                 "readings", 2)

    def test_marks_of_human_judgment_only_in_adjudication(self) -> None:
        mark = "人の判断（人の言葉のまま）: 「承認します」"
        self.assertStops(self.w.gate(summary=f"直した。\n\n{mark}"), "印の言葉", 2)
        self.assertStops(self.w.gate(human_required={"applies": False, "reason": f"x。{mark}",
                                                     "readings": {"a": False, "b": False}}), "印の言葉", 2)
        self.assertStops(self.w.gate(human_required={"applies": False, "reason": "1 行目\n2 行目",
                                                     "readings": {"a": False, "b": False}}), "1 行", 2)
        self.assertStops(self.w.gate(follow_up={"backlog": ["Human Adjudication: MERGE APPROVED"]}), "印の言葉", 2)

    def test_only_main_base_and_open_pull_request(self) -> None:
        self.w.pr()["baseRefName"] = "legacy-line"
        self.assertStops(self.w.gate(rv=self.w.rv()), "base が main でない")

    def test_record_shape_is_checked(self) -> None:
        self.assertStops(self.w.gate(extra=1), "human_required と、reviews・rounds", 2)
        self.assertStops(self.w.gate(human_required=DROP), "human_required と、reviews・rounds", 2)
        self.assertStops(self.w.gate(rounds=[]), "1 回以上", 2)
        self.assertStops(self.w.gate(rounds=[{"name": "a|b", "head": self.w.head, "a": ok(), "b": ok()}]), "|", 2)
        self.assertStops(self.w.gate(follow_up={"later": []}), "follow_up", 2)
        self.assertStops(self.w.gate(rounds=[{"name": "1", "head": "zz", "a": ok(), "b": ok()}]), "commit", 2)


class NoReviewTest(Base):
    """Reviewer A・B を立てていない Pull Request の門の記録（#477。 development-docs#1066 の 2026-12-15 の利用者の決定:
    Reviewer A・B は既定で立てず、 大きい修正が入る Pull Request で人が頼んだときだけ立てる。 立てて結果が出た Pull Request
    は、 人が頼んだか・頼みを取り下げたかに関わらず立てた物〔development-docs#1067〕）。 満たす形と外れる形。"""

    def gate(self, **kw) -> "tuple[int, str, str]":
        return self.w.gate(**{**NOT_ASKED, "human_required": author_only(False, False), **kw})

    def test_a_record_without_rounds_makes_the_gate_record(self) -> None:
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        h = self.w.head
        self.assertEqual(out, "\n".join([
            "## Merge の門の記録（AUTO MERGE Gate）", "",
            f"- merge する head: `{h}`（基準 origin/main `{self.w.base_sha[:12]}` を含む）",
            f"- Required Verification: {self.w.line(h)}", ALL_MUTATIONS, "",
            "### Reviewer", "",
            "Reviewer: 立てていない（既定。人が頼んでいない）", "",
            "文書を直し、試験を足した。", "",
            "### follow-up", "",
            "- In-PR Required Fix: なし", "- Post-Merge: なし",
            "- External Task: 文書の PR を後に merge する", "- Backlog: 場面を足す（#9）", "",
            "### 人の判断が要る変更か", "",
            "当たらない（作成者の読み。Reviewer は立てていない）。変えたのは試験だけ。", "",
            "道具が確かめた条件（head の一致・検査の記録・main の進み・正本の進み・Pull Request のコメントに Reviewer の"
            "最後の報告の形が無いこと・In-PR の残り・人の判断が要る変更の読み〔作成者の読み〕・守りの境のファイル）は満たす。"
            + NOT_SEEN, ""]))
        self.assertEqual(G.NO_REVIEW, "Reviewer: 立てていない（既定。人が頼んでいない）")
        cmd = err.strip().splitlines()[-1]
        self.assertTrue(cmd.endswith(f"gh pr ready 7 -R {self.w.slug} && gh pr merge 7 -R {self.w.slug} --squash"
                                     f" --match-head-commit {h}"), cmd)
        self.assertIn(f'[ "$(gh api repos/{self.w.slug}/commits/main --jq .sha)" = "{self.w.base_sha}" ]', cmd)

    def test_the_authors_reading_alone_decides_and_applies_needs_the_judgment(self) -> None:
        h12, f12 = self.w.head[:12], self.w.first[:12]
        words = f"development-docs #7（head {h12}）の merge を承認します"
        # 作成者が当たると読み、 この Pull Request と今の head を名指しした人の判断があれば、 記録を作る
        rc, out, err = self.gate(human_required=author_only(True, True, words))
        self.assertEqual(rc, 0, err)
        self.assertIn("### 人の判断が要る変更か\n\n当たる（作成者の読み。Reviewer は立てていない）。門の道具を変える（守りの境）。\n\n"
                      f"人の判断（人の言葉のまま）: 「{words}」（2026-12-15 13:00（チャット））。言葉が名指しした Pull Request #7 と "
                      f"head `{h12}` は、merge する head と同じ（判断の後に head は変わっていない）。\n", out)
        self.assertNotIn("作成者・A・B", out)
        self.assertNotIn("作成者の読みは渡されず", out)
        # 作成者が当たると読んだのに、 人の判断に回していなければ止まる
        self.assertStops(self.gate(human_required=author_only(False, True)),
                         "（作成者が当たると読んだら、applies を true にして、人の判断に回してください）")
        # 作成者が当たらないと読んでも、 人の判断に回したときは、 そのとおりに書く
        rc, out, err = self.gate(human_required=author_only(True, False, words))
        self.assertEqual(rc, 0, err)
        self.assertIn("当たるものとして扱う（作成者は当たらないと読んだが、人の判断に回した。Reviewer は立てていない）。"
                      "変えたのは試験だけ。\n\n人の判断（人の言葉のまま）: ", out)
        # 人の判断の照らしは今までと同じ（無い・古い head・別の Pull Request・番号だけ・コメントの形は止まる）
        for author in (True, False):
            with self.subTest(author=author):
                hr = author_only(True, author, words)
                del hr["adjudication"]
                self.assertStops(self.gate(human_required=hr), "adjudication", 2)
                self.assertStops(self.gate(human_required=author_only(
                    True, author, f"development-docs #7（head {f12}）の merge を承認します")), "merge する head と違います")
                self.assertStops(self.gate(human_required=author_only(
                    True, author, f"development-docs #8（head {h12}）の merge を承認します")), "#番号")
                self.assertStops(self.gate(human_required=author_only(True, author, "1 で進めてください")), "#番号")
                self.assertStops(self.gate(human_required=author_only(
                    True, author, f"Human Adjudication: MERGE APPROVED 対象: {self.w.head}")), "決まりの形で手で書く")

    def test_the_readings_are_the_authors_only(self) -> None:
        # Reviewer を立てていないので、 A・B の読みの欄は書かない（書けば止まる）
        for rd in ({"author": False, "a": False, "b": False}, {"a": False, "b": False}, {"author": False, "a": False},
                   {"author": False, "b": True}, {}, {"author": "no"}, {"author": 0}, {"author": None}, None, [False]):
            with self.subTest(rd=rd):
                self.assertStops(self.gate(human_required={"applies": False, "reason": "x", "readings": rd}),
                                 "作成者の読み author だけを true か false で書いてください", 2)

    def test_the_reviews_field_must_be_written_and_known(self) -> None:
        hr = author_only(False, False)
        # どちらの項も無い記録は止まる（書き漏れを通さない）。 意味は「立てたか」（人が頼んだか・頼みを取り下げたかに
        # 関わらず、 立てて結果が出たら立てた物。 development-docs#1067）
        self.assertStops(self.w.gate(rounds=DROP), "--record に reviews も rounds もありません（書き漏れを通さない。"
                         "Reviewer を立てていないなら reviews: \"not_requested\"、立てたなら〔人が頼んだか・頼みを取り下げたか"
                         "に関わらず〕rounds に立てた Reviewer A・B の結果を書く）", 2)
        self.assertStops(self.w.gate(rounds=DROP, human_required=hr), "reviews も rounds もありません", 2)
        # 立てたのに rounds が無い・立てていないのに rounds がある
        self.assertStops(self.w.gate(reviews="requested", rounds=DROP),
                         "reviews が \"requested\" なのに rounds がありません（立てた Reviewer A・B の結果を rounds に書く）", 2)
        self.assertStops(self.w.gate(reviews="not_requested", human_required=hr),
                         "reviews が \"not_requested\" なのに rounds があります（Reviewer を立てたなら、人が頼んだか・頼みを"
                         "取り下げたかに関わらず reviews を \"requested\" にし、立てた Reviewer の結果を rounds に書く）", 2)
        self.assertStops(self.w.gate(reviews="not_requested", rounds=[], human_required=hr), "rounds があります", 2)
        # 知らない値（大文字・空白・型の違いも）
        for value in ("none", "NOT_REQUESTED", "not requested", "not_requested ", "", "skip", True, False, None, 0,
                      ["not_requested"], {"not_requested": True}):
            with self.subTest(value=value):
                self.assertStops(self.w.gate(reviews=value, rounds=DROP, human_required=hr),
                                 "reviews は \"requested\"（Reviewer A・B を立てた。人が頼んだか・頼みを取り下げたかに"
                                 "関わらず）か \"not_requested\"（頼まれておらず、立ててもいない）で書いてください", 2)
                self.assertStops(self.w.gate(reviews=value), "reviews は \"requested\"", 2)
        # ほかの項は今までどおり
        self.assertStops(self.gate(extra=1), "human_required と、reviews・rounds", 2)
        self.assertStops(self.gate(human_required=DROP), "human_required と、reviews・rounds", 2)

    def test_a_requested_record_still_checks_the_reviewers(self) -> None:
        # 前の形（reviews を書かない）と reviews: requested は、 同じ門の記録
        rc, before, err = self.w.gate()
        self.assertEqual(rc, 0, err)
        rc, out, err = self.w.gate(reviews="requested")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, before)
        self.assertNotIn(G.NO_REVIEW, out)
        self.assertIn("| 確かめ直し |", out)
        # A・B の結果を、 今までどおり照らす
        h = self.w.head
        fail = {"result": "FAIL", "blocker": 0, "major": 1, "in_pr": 1}
        self.assertStops(self.w.gate(reviews="requested", rounds=[{"name": "1 回目", "head": h, "a": ok(), "b": fail}]),
                         "Reviewer B の BLOCKER・MAJOR・IN-PR が 0 ではありません")
        self.assertStops(self.w.gate(reviews="requested", rounds=[{"name": "1 回目", "head": h, "a": ok()}]),
                         "Reviewer B の結果がありません")
        self.assertStops(self.w.gate(reviews="requested", rounds=[{"name": "1 回目", "head": self.w.first, "a": ok(),
                                                                   "b": ok()}]),
                         "Reviewer A の最後の結果が、merge する head を見ていません")
        self.assertStops(self.w.gate(reviews="requested", rounds=[]), "1 回以上", 2)
        # 頼まれた記録の読みは、 今までどおり A・B の欄が要る。 A・B のどれかが当たると読めば、 人の判断に回す
        self.assertStops(self.w.gate(reviews="requested", human_required=author_only(False, False)), "立てた Reviewer の読み（a・b）", 2)
        self.assertStops(self.w.gate(reviews="requested", human_required={
            "applies": False, "reason": "x", "readings": {"author": False, "a": False, "b": True}}),
            "（作成者・A・B のどれかが当たると読んだら、applies を true にして")

    def test_the_other_conditions_of_the_gate_still_apply(self) -> None:
        w = self.w
        self.assertStops(self.gate(follow_up={"in_pr": ["直す"]}), "In-PR の直しが残っています")
        self.assertStops(self.gate(rv=w.rv(skipped=2)), "飛ばした試験が 2 件")
        rc, out, err = self.gate(rv=w.rv(skipped=2), skipped_reason="PyYAML の無い段の 2 件")
        self.assertEqual(rc, 0, err)
        self.assertIn("- 飛ばした試験 2 件の理由（Agent が確かめた）: PyYAML の無い段の 2 件\n", out)
        self.assertStops(self.gate(rv=w.rv(head=w.first)), "記録の行の head が今の head と違います")
        self.assertStops(self.gate(summary="直した。Human Adjudication: x"), "印の言葉", 2)
        self.assertStops(self.gate(rv=w.rv(steps=EXPANSION_STEP)), "人の確認（Human Verification）が要る")
        w.pr()["state"] = "CLOSED"
        self.assertStops(self.gate(), "Pull Request が開いていません")
        w.pr()["state"] = "OPEN"
        w.db["canonical"] = "c" * 40
        self.assertStops(self.gate(), "正本の固定の印（MirumeAI/.github の main の `scripts/ci/CANONICAL_PIN`）が検査の後に上がりました")
        w.db["canonical"] = w.canon
        # main が進んだら、 取り込みと流し直しを頼む（立てていない Reviewer の確かめ直しは頼まない）
        w.move_main()
        got = self.gate()
        self.assertStops(got, "main が検査の基準から進みました（main を取り込み、検査を流し直してください）")
        self.assertNotIn("Reviewer", got[2])
        # 頼まれた記録は、 今までどおり確かめ直しも頼む
        self.assertStops(w.gate(), "（main を取り込み、検査を流し直し、Reviewer に確かめ直してもらってください）")


class MutationGateTest(Base):
    """変異の確かめを絞った記録（#514。 2026-12-17 の利用者の決定「変異は 1」）。 Pull Request の差に選べない変更
    （`scoped_check.unselectable`）が無ければ受けて、 絞ったことと選んだ行の数を門の記録に書く。 あれば止まる（門の記録の
    道具が自分で照らし直す）。 全部を流した記録と、 項の無い前の版の記録は、 全部として書く。"""

    def gate(self, w: "World | None" = None, mutations: "str | None" = None, **kw) -> "tuple[int, str, str]":
        w = w or self.w
        return w.gate(rv=w.rv(mutations=mutations), **{**NOT_ASKED, "human_required": author_only(False, False), **kw})

    def test_a_narrowed_record_is_taken_and_written(self) -> None:
        rc, out, err = self.gate(mutations="変異 選んだ 12 行／全 2859 行")
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- Required Verification: {self.w.line(self.w.head, mutations='変異 選んだ 12 行／全 2859 行')}\n"
                      "- 変異の確かめ: Pull Request の差から選んだ行だけ（選んだ 12 行／全 2859 行。選ばなかった 2847 行。"
                      "選び方は `scripts/ci/scoped_check.py`。Pull Request の差に選べない変更"
                      "〔`scoped_check.UNSELECTABLE_DIRS`・`UNSELECTABLE_NAMES`〕が無いことを門の記録の道具が照らし直した。"
                      "選び漏れは main の 1 日 1 回の全部の検査が見る。#514）\n", out)
        for mutations in ("変異 全部", None):
            with self.subTest(mutations=mutations):
                rc, out, err = self.gate(mutations=mutations)
                self.assertEqual(rc, 0, err)
                self.assertIn(f"{self.w.line(self.w.head, mutations=mutations)}\n{ALL_MUTATIONS}\n", out)

    def test_a_narrowed_record_with_an_unselectable_change_stops(self) -> None:
        for name in ("requirements.txt", "sub/constraints-dev.txt", "scripts/ci/mutation_engine.py", ".claude/settings.json",
                     ".claude/hooks/guard-main.sh", "versions.yaml", ".ci-ignore", ".github/actions/x/action.yml"):
            with self.subTest(name=name):
                td = tempfile.TemporaryDirectory()
                self.addCleanup(td.cleanup)
                w = World(Path(td.name))
                (w.wt / name).parent.mkdir(parents=True, exist_ok=True)
                w.head = w.commit(name, "x\n")
                w.pr()["headRefOid"] = w.head
                rc, out, err = self.gate(w, mutations="変異 選んだ 3 行／全 2859 行")
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn(f"Pull Request の差に選べない変更（`{name}`）（scoped_check の UNSELECTABLE_DIRS・"
                              "UNSELECTABLE_NAMES）があるのに、検査は変異の行を絞っています（選んだ 3 行／全 2859 行）", err)
                # 全部を流した記録なら、 同じ差でも受ける（守りの境のファイルは、 今の head を名指しした人の判断と。 #593 の M-1）
                hr = author_only(True, True, f"PR #7（head {w.head[:12]}）の merge を承認します") \
                    if G.guard_boundary(name) else None
                rc, out, err = self.gate(w, mutations="変異 全部", **({"human_required": hr} if hr else {}))
                self.assertEqual(rc, 0, err)
                self.assertIn(ALL_MUTATIONS, out)

    def test_a_version_bump_of_the_version_source_is_taken(self) -> None:
        """版の出どころのファイル（`pyproject.toml`）の差が `[project]` の版の数字の行だけなら、 検査の道具と同じく選べる物と
        して、 絞った記録を受ける（#599）。 依存も変えたときは、 今までどおり止まる。"""
        old = '[project]\nname = "example-core"\nversion = "0.24.0"\ndependencies = ["example-dep==1.0"]\n'
        for after, ok in ((old.replace("0.24.0", "0.25.0"), True),
                          (old.replace("0.24.0", "0.25.0").replace("1.0", "2.0"), False)):
            with self.subTest(ok=ok):
                td = tempfile.TemporaryDirectory()
                self.addCleanup(td.cleanup)
                w = World(Path(td.name))
                w.commit("pyproject.toml", old)
                git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
                git("fetch", "-q", "origin", cwd=w.wt)
                w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
                w.head = w.commit("pyproject.toml", after)
                w.pr()["headRefOid"] = w.head
                rc, out, err = self.gate(w, mutations="変異 選んだ 3 行／全 2859 行")
                if ok:
                    self.assertEqual(rc, 0, err)
                    self.assertIn("- 変異の確かめ: Pull Request の差から選んだ行だけ（選んだ 3 行／全 2859 行。", out)
                else:
                    self.assertEqual((rc, out), (1, ""), err)
                    self.assertIn("Pull Request の差に選べない変更（`pyproject.toml`）", err)

    def test_customer_paths_are_not_shown(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = World(Path(td.name), repo=SECRET, wt_name=f"{SECRET}-wt")
        (w.wt / SECRET).mkdir()
        w.head = w.commit(f"{SECRET}/requirements.txt", "x\n")
        w.pr()["headRefOid"] = w.head
        rv = w.rv(mutations="変異 選んだ 1 行／全 10 行")
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", rv, "--record",
                             w.record(**NOT_ASKED, human_required=author_only(False, False)), "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("Pull Request の差に選べない変更（scoped_check の", err)
        self.assertNotIn(SECRET, err)


class RefusalFoundTest(Base):
    """人の判断の言葉を断るとき、 言葉の中に見つけた番号・Repository・head を断りの文に添える（#447）。 言葉そのものは
    写さず、 顧客 Repository の名前は「顧客 Repository の名前」とだけ出し、 この Pull Request の owner でない owner も
    名前を出さない。 通す・断るは変えない（今までの試験がそのまま通る）。"""

    #: 言葉そのものを写していないことを見る、 言葉の中の目印（見つけた物にならない語）
    MARK = "ふくろうの合図で"

    def stop(self, words: str, why: str, w: "World | None" = None) -> str:
        """断りの文（止まった文の全体）。 顧客 Repository の Pull Request は、 文をファイルに書く形で流す。"""
        w = w or self.w
        hr = {"applies": True, "reason": "守りの境に当たる。", "readings": {"author": True},
              "adjudication": {"words": f"{words}、{self.MARK}承認します", "at": "2026-12-17 10:00（チャット）"}}
        rec = w.record(**NOT_ASKED, human_required=hr)
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", rec, "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn(why, err)
        self.assertIn("。言葉の中に見つけた物（言葉そのものは写さない）: ", err)
        self.assertNotIn(self.MARK, err)
        self.assertNotIn(SECRET, err)
        return err

    def test_numbers_found_are_shown(self) -> None:
        h12 = self.w.head[:12]
        err = self.stop(f"development-docs #12 と #7（head {h12}）", "この Pull Request（#番号）だけを名指ししていません")
        self.assertIn(f"見つけた物（言葉そのものは写さない）: 番号 #7・#12、Repository development-docs、head `{h12}`\n", err)
        err = self.stop("1 で進めてください", "#番号")
        self.assertIn("見つけた物（言葉そのものは写さない）: 番号 なし、Repository なし、head なし\n", err)
        err = self.stop(f"PR 8（head {h12}）", "#番号")
        self.assertIn("番号 #8、", err)
        # 多いときは SHOW_MAX 個まで
        err = self.stop(" ".join(f"#{n}" for n in range(1, G.SHOW_MAX + 6)) + f"（head {h12}）", "#番号")
        self.assertIn("・".join(f"#{n}" for n in range(1, G.SHOW_MAX + 1)) + " ほか 5 個、", err)

    def test_repositories_found_are_shown(self) -> None:
        h12 = self.w.head[:12]
        for words, why, shown in (
                (f"MirumeAI/GDM-inspection #7（head {h12}）", "（`owner/名前` の Repository が違います）",
                 "Repository MirumeAI/GDM-inspection、"),
                (f"mirumeai/gdm-inspection #7（head {h12}）", "（`owner/名前` の Repository が違います）",
                 "Repository MirumeAI/GDM-inspection、"),
                (f"https://github.com/MirumeAI/GDM-inspection/pull/7（head {h12}）", "（URL の Repository が違います）",
                 "Repository MirumeAI/GDM-inspection、"),
                (f"PDM #7（head {h12}）", "別の Repository を名指ししています。", "Repository PDM、"),
                (f"development-docs と GDM-inspection-engine の #7（head {h12}）", "別の Repository を名指ししています。",
                 "Repository GDM-inspection-engine・development-docs、")):
            with self.subTest(words=words):
                self.assertIn(shown, self.stop(words, why))

    def test_customer_names_and_other_owners_are_not_shown(self) -> None:
        h12 = self.w.head[:12]
        for words, why, shown in (
                (f"MirumeAI/{SECRET} #7（head {h12}）", "（`owner/名前` の Repository が違います）",
                 "Repository 顧客 Repository の名前、"),
                (f"https://github.com/MirumeAI/{SECRET}/pull/7（head {h12}）", "（URL の Repository が違います）",
                 "Repository 顧客 Repository の名前、"),
                (f"{SECRET}/development-docs #7（head {h12}）", "（`owner/名前` の Repository が違います）",
                 "Repository 別の owner の development-docs、"),
                (f"{SECRET}/{SECRET} #7（head {h12}）", "（`owner/名前` の Repository が違います）",
                 "Repository 顧客 Repository の名前、")):
            with self.subTest(words=words.replace(SECRET, "<顧客>")):
                self.assertIn(shown, self.stop(words, why))
        # 顧客 Repository の Pull Request でも、 その Repository の名前を出さない
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        cw = World(Path(td.name), repo=SECRET, wt_name=f"{SECRET}-wt")
        c12 = cw.head[:12]
        err = self.stop(f"MirumeAI/{SECRET} #7・8（head {c12}）", "#番号", w=cw)
        self.assertIn(f"番号 #7・#8、Repository 顧客 Repository の名前、head `{c12}`\n", err)
        err = self.stop(f"MirumeAI/{SECRET} #7（head {cw.first[:12]}）", "merge する head と違います", w=cw)
        self.assertIn(f"Repository 顧客 Repository の名前、head `{cw.first[:12]}`（merge する head は `{c12}`）\n", err)

    def test_heads_found_are_shown(self) -> None:
        h12, f12 = self.w.head[:12], self.w.first[:12]
        err = self.stop(f"#7（head {f12}）", "merge する head と違います")
        self.assertIn(f"番号 #7、Repository なし、head `{f12}`（merge する head は `{h12}`）\n", err)
        err = self.stop(f"#7（head {h12}・{self.w.first}）", "merge する head と違います")
        both = "・".join(f"`{x[:12]}`" for x in sorted((h12, self.w.first)))
        self.assertIn(f"head {both}（merge する head は `{h12}`）\n", err)
        short = next(x for x in ("abcdef1", "fedcba9") if not self.w.head.startswith(x))
        err = self.stop(f"#7（head {h12}）と {short}", "短い head（7〜11 桁）があります")
        self.assertIn(f"head `{h12}`、短い head `{short}`（merge する head は `{h12}`）\n", err)
        err = self.stop("#7 の merge", "head（12 桁以上）がありません")
        self.assertIn("番号 #7、Repository なし、head なし\n", err)


class MergedAndBodyTest(Base):

    def test_merged_comment(self) -> None:
        h = self.w.head
        self.assertStops(self.w.run("merged", self.w.wt, "--pr", 7, "--head", h), "まだ merge されていません")
        self.w.pr().update(state="MERGED", mergeCommit={"oid": "c" * 40})
        rc, out, err = self.w.run("merged", self.w.wt, "--pr", 7, "--head", h, "--note", "片付けます。")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, f"merge しました（Squash、merge commit `{'c' * 40}`、固定した head `{h}`）。片付けます。\n")
        self.assertEqual(err, "", "名前を出してよい Repository では投稿の命令を出さない（今のまま。 #690）")
        self.assertStops(self.w.run("merged", self.w.wt, "--pr", 7, "--head", self.w.first), "固定した head と違います")
        self.assertStops(self.w.run("merged", self.w.wt, "--pr", 7, "--head", h[:12]), "40 桁", 2)

    def test_merged_reads_only_and_needs_no_particular_worktree(self) -> None:
        """`merged` は、 渡した作業ツリーで `git rev-parse` と `gh pr view` を読むだけで、 作業ツリーの head を使わず、 git の
        書き込みも fetch もしない（#515。 同じ Repository の clone なら、 どれを渡しても同じ文）。"""
        h = self.w.head
        self.w.pr().update(state="MERGED", mergeCommit={"oid": "c" * 40})
        want = f"merge しました（Squash、merge commit `{'c' * 40}`、固定した head `{h}`）。\n"
        main_clone = self.w.base / "main-clone"
        git("clone", "-q", "-b", "main", self.w.origin, main_clone)        # main の上の別の clone（head が違う）
        real_run, seen = G._run, []

        def spy(args, cwd):
            seen.append(list(map(str, args)))
            return real_run(args, cwd)

        for where in (self.w.wt, main_clone):
            with self.subTest(where=where.name), mock.patch.object(G, "_run", spy):
                seen.clear()
                rc, out, err = self.w.run("merged", where, "--pr", 7, "--head", h)
                self.assertEqual((rc, out), (0, want), err)
                self.assertTrue(seen)
                for args in seen:
                    self.assertIn(args[:2], (["git", "rev-parse"], ["gh", "pr"]), args)
                    if args[0] == "gh":
                        self.assertEqual(args[2], "view", args)
        self.assertEqual([c for c in self.w.db["calls"] if c[:2] != ["pr", "view"]], [])

    def test_body_replaces_the_one_record_line(self) -> None:
        out_file = self.w.base / "body.md"
        rc, out, err = self.w.run("body", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(), "--out", out_file)
        self.assertEqual(rc, 0, err)
        old = self.w.pr()["body"]
        new = out_file.read_bytes().decode("utf-8")
        self.assertEqual(new, old.replace(self.w.line(self.w.first), self.w.line(self.w.head)))
        self.assertNotEqual(new, old)
        self.assertEqual(stat.S_IMODE(out_file.stat().st_mode), 0o600)

    def test_body_with_zero_or_two_record_lines(self) -> None:
        line = self.w.line(self.w.first)
        for body in ("本文\n", f"{line}\n{line}\n"):
            with self.subTest(body=body[:10]):
                self.w.pr()["body"] = body
                self.assertStops(self.w.run("body", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(),
                                            "--out", self.w.base / "body.md"), "記録の行が")


#: この Repository のガード（Claude Code の hook）
GUARD_HOOK = HERE.parents[1] / ".claude" / "hooks" / "guard-main.sh"


class MergeCommandGuardTest(unittest.TestCase):
    """門の道具が出す merge の命令を、 この Repository のガード（`.claude/hooks/guard-main.sh`）がそのまま通すこと（#515）。

    写しの同期の道具は、 Core の作業ツリーを状態の置き場（家の下の cache。 共通ルールの clone の隣の外）に作り、 ガードは
    そこでの Core の fetch を止める（#471）。 新しい形は、 その作業ツリーの中・共通ルールの clone の隣・家のどこから流しても
    通る。 前の形（作業ツリーに cd して fetch する）が同じ場面で止まることも照らし、 この試験がガードのその照らしに当たって
    いる（空振りしていない）ことを確かめる。 ガードの回帰テスト（`test_guard_main.sh` の `run_hook`）と同じく、 家の道を
    一時の dir にして、 Claude Code が渡す形の入力で流す。 ガードは変えない。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        base = Path(td.name)
        self.home = base / "home"
        (self.home / "MirumeAI").mkdir(parents=True)
        # 写しの同期の道具の状態の置き場に見立てた所の Core の clone（作業 Branch の上。 URL は形だけで、 網には出ない）
        self.core = self.home / ".cache" / "mirumeai" / "sync-copies" / "clones" / "c1"
        self.core.mkdir(parents=True)
        git("init", "-q", "-b", "main", self.core)
        git("commit", "-q", "--allow-empty", "-m", "init", cwd=self.core)
        git("switch", "-q", "-c", "feature/7-sync-copies", cwd=self.core)
        git("remote", "add", "origin", "https://github.com/MirumeAI/GDM-inspection.git", cwd=self.core)
        self.w = World(base / "w", repo="GDM-inspection")

    def hook(self, cmd: str, cwd: Path) -> str:
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
        r = subprocess.run(["bash", str(GUARD_HOOK)], input=payload, cwd=cwd, capture_output=True, text=True,
                           env=dict(os.environ, HOME=str(self.home)))
        self.assertIn(r.returncode, (0, 2), r.stderr)      # 流れずに落ちた形を、 通したと読まない
        return "DENY" if r.returncode == 2 else "ALLOW"

    def test_the_merge_command_passes_the_guard_anywhere(self) -> None:
        self.assertTrue(GUARD_HOOK.is_file(), GUARD_HOOK)
        for draft in (True, False):
            self.w.pr()["isDraft"] = draft
            rc, _, err = self.w.gate()
            self.assertEqual(rc, 0, err)
            cmd = err.strip().splitlines()[-1]
            self.assertIn(f"gh pr merge 7 -R MirumeAI/GDM-inspection --squash --match-head-commit {self.w.head}", cmd)
            for cwd in (self.core, self.home / "MirumeAI", self.home, self.w.wt):
                with self.subTest(draft=draft, cwd=cwd.name):
                    self.assertEqual(self.hook(cmd, cwd), "ALLOW")
        # 前の形（作業ツリーに cd して fetch する）は、 状態の置き場の Core の作業ツリーで止まる（試験が空振りしていない）
        old = (f"cd {self.core} && git fetch -q origin +refs/heads/main:refs/remotes/origin/main"
               f" && [ \"$(git rev-parse origin/main)\" = \"{self.w.base_sha}\" ]"
               f" && [ \"$(gh api repos/MirumeAI/.github/commits/main --jq .sha)\" = \"{self.w.canon}\" ]"
               f" && gh pr merge 7 --squash --match-head-commit {self.w.head}")
        for cwd in (self.core, self.home / "MirumeAI"):
            with self.subTest(old=cwd.name):
                self.assertEqual(self.hook(old, cwd), "DENY")

    def masked(self, wt_name: str, draft: bool) -> "tuple[World, list]":
        """名前を伏せる Repository の Pull Request の、 写しの同期の道具の状態の置き場（別名の道）の作業ツリー（作業 Branch の
        上）で門の記録を作り、 画面に出した (投稿の命令, merge の命令) を返す（#690）。"""
        base = self.home / ".cache" / "mirumeai" / "sync-copies" / "runs" / f"github-{wt_name}"
        base.mkdir(parents=True)
        w = World(base, repo=SECRET, wt_name=wt_name)
        w.pr()["isDraft"] = draft
        out = self.home / f"gate-{draft}-{len(wt_name)}.md"     # 投稿の命令に出る道（名前を入れない）
        rc, _, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.record(), "--out", out)
        self.assertEqual(rc, 0, err)
        lines = err.strip().splitlines()
        return w, [lines[-3], lines[-1]]

    def test_the_masked_commands_pass_the_guard_anywhere(self) -> None:
        """名前を伏せる Repository の投稿と merge の命令（作業ツリーに cd し、 `-R` を書かず、 出力を捨てる。 #690）を、 ガードが
        作業ツリーの中・状態の置き場の Core の作業ツリーの中・共通ルールの clone の隣・家から、 そのまま通す。 作業ツリーの道に
        名前が入るときの cd の無い形も、 作業ツリーに cd して流す形で通す。 head を固定しない形に崩すと止まる（ガードが命令の
        中の gh pr merge を読んでいる。 試験が空振りしていない）。"""
        self.assertTrue(GUARD_HOOK.is_file(), GUARD_HOOK)
        for k, draft in enumerate((True, False)):
            w, cmds = self.masked(f"c{k}", draft)
            self.assertTrue(cmds[0].startswith(f"cd {shlex.quote(git('rev-parse', '--show-toplevel', cwd=w.wt))} && "))
            self.assertIn(f"gh pr merge 7 --squash --match-head-commit {w.head} > /dev/null 2>&1", cmds[1])
            for cmd in cmds:
                for cwd in (w.wt, self.core, self.home / "MirumeAI", self.home):
                    with self.subTest(draft=draft, cmd=cmd.split(" && ")[1][:24], cwd=cwd.name):
                        self.assertEqual(self.hook(cmd, cwd), "ALLOW")
            unpinned = cmds[1].replace(f" --match-head-commit {w.head}", "")
            self.assertNotEqual(unpinned, cmds[1])
            self.assertEqual(self.hook(unpinned, w.wt), "DENY")
        w, cmds = self.masked(f"{SECRET}-wt", True)
        top = shlex.quote(git("rev-parse", "--show-toplevel", cwd=w.wt))
        for cmd in cmds:
            self.assertFalse(cmd.startswith("cd "), cmd)
            for cwd in (w.wt, self.home):
                with self.subTest(bare=cmd[:24], cwd=cwd.name):
                    self.assertEqual(self.hook(f"cd {top} && {cmd}", cwd), "ALLOW")
                    self.assertEqual(self.hook(cmd, w.wt), "ALLOW")


class CoreNamesTest(unittest.TestCase):

    def test_the_former_names_are_no_longer_the_same_repository(self) -> None:
        """改名の前の名前を後の名前にそろえる受け（`RENAMED`・`canon_repo`・`names_of`）は段 6 で外した（#281）。 前の名前は、
        別の Repository の名前として名前を出してよい Repository に入る（人の判断の言葉の名指しを断るため）。"""
        for name in ("RENAMED", "canon_repo", "names_of"):
            self.assertFalse(hasattr(G, name), name)
        self.assertEqual(G.FORMER, ("PDM", "Image-Acquisition-PDM"))
        self.assertTrue({"GDM-inspection", "GDM-inspection-engine", *G.FORMER} <= G.KNOWN)
        # 置き場の道の形を名指しと読まない名前は、 置き場の名前として残る前の名前だけ（#384）
        self.assertEqual(G.FOLDER_NAMES, ("PDM",))
        # マシンビジョンの 2 つの Core も名前を出してよい（写しの同期の道具と同じ。 #383）
        self.assertTrue({"GDM-machine-vision", "GDM-machine-vision-engine"} <= G.KNOWN)
        # 開発サーバの入口の Repository も名前を出してよい（写しの同期の道具と同じ。 #422）
        self.assertIn("dev-portal", G.KNOWN)
        # 開発サーバのコンテナの雛形の Repository も名前を出してよい（写しの同期の道具と同じ。 #757）
        self.assertIn("docker-setup", G.KNOWN)


class PathWordsTest(unittest.TestCase):
    """人の判断の言葉の中のファイルの道の一部（名前を出してよい Repository の名前の後ろの `/` に道の段が続く形・前の段の後ろで
    `/` で終わる形）は、 Repository の名指しと読まない（#640。 前は `.github/workflows/x.yml` を `MirumeAI/.github` の名指しと
    読み、 ほかの Repository の Pull Request で断った）。 本当の名指しは今までどおり別の Repository として断る（狭める向きの
    変更なので、 通る形と断る形の両方を並べる）。 照らしは門の記録の道具と merge の列の道具が使う `named_head`。"""

    HEAD = "0123456789abcdef0123456789abcdef01234567"
    H12 = HEAD[:12]

    def named(self, words: str, repo: str = "development-docs") -> str:
        return G.named_head(SimpleNamespace(slug=f"MirumeAI/{repo}", number=7, head=self.HEAD), words)

    def test_path_parts_are_not_repository_names(self) -> None:
        h12 = self.H12
        for repo in ("development-docs", "GDM-inspection", "customer-synthetic-example"):
            for words in (f"PR #7（head {h12}）の .github/workflows/basic-checks.yml の変更の merge を承認します",
                          f"PR #7（head {h12}）を承認します。docs/.github/x も同じ",
                          f"PR #7（head {h12}）を承認します。docs/.github/ の下も同じ",
                          f"PR #7（head {h12}）を承認します。~/.github/x は消さない",
                          f"PR #7（head {h12}）を承認します。templates/customer-project/.github/workflows/basic-checks.yml は残す",
                          f"PR #7（head {h12}）の .github/ISSUE_TEMPLATE/bug.yml と .github/PULL_REQUEST_TEMPLATE.md を承認します",
                          f"PR #7（head {h12}）を承認します。dev-portal/README.md と development-docs/02_github_workflow/x.md は読むだけ",
                          f"PR #7（head {h12}）を承認します（.github/*.yml と .github-private/x も）",
                          f"ＰＲ ＃7（head {h12}）の .github/workflows/x.yml を承認します"):
                with self.subTest(repo=repo, words=words):
                    self.assertEqual(self.named(words, repo), h12)
        # 同じ Repository の名指しと、 ほかの Repository の名前の道の一部は、 一緒に書いても通る
        self.assertEqual(self.named(f".github #7（head {h12}）の .github/workflows/x.yml と development-docs/x.md を"
                                    "承認します", ".github"), h12)

    def test_real_names_are_still_refused(self) -> None:
        h12 = self.H12
        for words in (f".github #7（head {h12}）を承認します",
                      f"MirumeAI/.github の #7（head {h12}）を承認します",
                      f"#7（head {h12}）を .github の PR として承認します",
                      f".github/pull/7（head {h12}）を承認します",
                      # `/` の後ろが番号の前置き・GitHub の Repository の中の道の言葉
                      f"#7（head {h12}）を承認します。.github/tree/main と同じ",
                      f"#7（head {h12}）を承認します。.github/issues/3 も",
                      f"#7（head {h12}）を承認します。.github/ の PR も同じ",
                      f"#7（head {h12}）を承認します。.github/PR-x も同じ",
                      # GitHub の URL の Repository の位置（owner がこの Pull Request の owner でなくても）
                      f"#7（head {h12}）を承認します。https://github.com/other/.github/actions と同じ",
                      f"#7（head {h12}）を承認します。api.github.com/repos/other/.github/contents/x を読む",
                      # 前の段の無い `/` で終わる形・後ろに `/` の無い形・名前の前が `-` の形
                      f"#7（head {h12}）を承認します。.github/ は残す",
                      f"#7（head {h12}）を承認します。docs/.github は残す",
                      f"#7（head {h12}）を承認します。a-.github/x は残す",
                      f"#7（head {h12}）を承認します。a-GDM-inspection/x は残す",
                      # owner の照らしは道の形に関わらず今までどおり
                      f"#7（head {h12}）を承認します。MirumeAI/.github/workflows/x.yml と同じ",
                      # 道の一部と同じ文の、 ほかの所の名指し
                      f"#7（head {h12}）の .github/workflows/x.yml を承認します。.github の件も同じ"):
            with self.subTest(words=words):
                with self.assertRaises(G.Stop) as e:
                    self.named(words)
                self.assertIn("別の Repository", str(e.exception))
        # 置き場の道の形（`PDM/`。 #384）は、 今までどおり置き場の名前だけ
        self.assertEqual(self.named(f"#7（head {h12}）を承認します。PDM/ は残す"), h12)
        with self.assertRaises(G.Stop):
            self.named(f"#7（head {h12}）を承認します。GDM-inspection/ は残す")


def _flat(text: str) -> str:
    """空白と改行を外す（説明の文の折り返しと、 argparse の help の折り返しによらずに照らす）。"""
    return re.sub(r"\s+", "", text)


class CurrentGateTextsTest(unittest.TestCase):
    """冒頭の説明・`gate --help`・README の門の記録の節が、 今の正本の門を書く（#532）。 Reviewer A・B は既定で立てない
    （development-docs#1066）。 人の判断の言葉の名指しは、 道具が見分ける形だけを断り、 見分けない形は Agent が確かめる
    （development-docs#1131）。 冒頭の説明は命令の形・記録の形・終了コードだけを書き、 照らす物は README の節、 決まりは
    決まりの文書を指す（写しを持たない。 #636）。 止める文は `SyncGateTest` が照らす。"""

    #: Reviewer A・B をいつも立てる前の門の言い方と、 道具がすべての名指しの外れを断るように読める言い方
    OLD = ("Reviewer A・B と、その中身による人の判断", "Reviewer A・B と人の判断を省か",
           "Reviewer A・B と人の判断の代わりに", "Reviewer と人の判断の代わりに", "今の門（Reviewer の確かめ直しと",
           "今の門（確かめ直しと", "だけを名指ししていなければ止まる")

    def texts(self) -> dict:
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            G.main(["gate", "--help"])
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        section = readme.split("\n## 門の記録と頼みの文（`gate_record.py`）\n", 1)[1].split("\n## ", 1)[0]
        return {"冒頭の説明": _flat(G.__doc__), "gate --help": _flat(out.getvalue()), "README": _flat(section)}

    def test_no_text_keeps_the_former_gate(self) -> None:
        for name, text in self.texts().items():
            for old in self.OLD:
                with self.subTest(name=name, old=old):
                    self.assertNotIn(_flat(old), text)

    def test_texts_name_the_current_gate(self) -> None:
        t = self.texts()
        for name, want in (
                # 冒頭の説明は、 照らす物を README の節に、 決まりを決まりの文書に任せる（#636）
                ("冒頭の説明", "`scripts/ci/README.md` の「門の記録と頼みの文（`gate_record.py`）」の節"),
                ("冒頭の説明", "development-docs の `02_github_workflow/pull_request_review.md`"),
                ("冒頭の説明", "\"reviews\": \"requested\""),
                # 写しの同期の照らしが外れたときの今の門
                ("README", "人の判断を省かずに今の門（`--record`。写しの部分も中身で「人の判断が要る変更」の表に当てはめ、"
                           "当たるときは人の判断を取る。Reviewer A・B は人が頼んだときだけ立てる。"),
                ("gate --help", "Reviewer の結果と人の判断の記録（--record）の代わりに道具の照らしで通す"),
                # 取り込みだけの head の変化の引き継ぎが外れたときの今の門
                ("README", "今の門（Reviewer を立てたときは確かめ直しと、merge する head を名指しした人の判断）"),
                # 人の判断の言葉の名指し: 道具が見分けて断る形と、 見分けずに Agent が確かめる形
                ("README", "人の判断の言葉のほかの物の名指しは、道具が見分ける形だけを断ります。"),
                ("README", "は通るので、Agent が言葉を読んで確かめます"),
                ("README", "いくつかの PR を名指しした送信から切り出した 1 行でないか"),
                # 利用者の既定の承認の形と、 断る守りの網のファイル（#661）
                ("冒頭の説明", "`adjudication`（Pull Request と head を名指しした人の言葉）の代わりに、 利用者の既定の承認"),
                ("冒頭の説明", json.dumps({"standing": G.STANDING}, ensure_ascii=False)[1:-1]),
                ("README", "**利用者の既定の承認**（#661。"),
                ("README", json.dumps(G.STANDING, ensure_ascii=False))):
            with self.subTest(name=name, want=want):
                self.assertIn(_flat(want), t[name])


# 命令の語としての cd（命令の頭か、 空白・区切り・括弧の後ろの語）。 merge の命令の head（40 桁の 16 進）が `cd` で終わっても、
# その後ろの空白と合わせて当たらない（#732。 前の `"cd " in line` は、 仮の head が `cd` で終わるとおよそ 256 回に 1 回落ちた）
_RUNS_CD = re.compile(r"(?:^|[\s;&|(])cd(?:\s|$)")


class RunsCdTest(unittest.TestCase):
    """命令の行に cd が無いことの照らしが、 語の cd だけに当たり、 head の 16 進の字の並びに当たらない（#732）。"""

    def test_a_head_ending_in_cd_is_not_a_cd(self) -> None:
        head = "ef74d136ef27b9757cc9cd48420f1932047194cd"
        line = f"gh pr merge 7 --squash --match-head-commit {head} > /dev/null 2>&1"
        self.assertIn("cd ", line)  # 前の照らし（`assertNotIn("cd ", line)`）が落ちた形
        self.assertNotRegex(line, _RUNS_CD)

    def test_a_cd_word_is_found(self) -> None:
        for line in ("cd /x && gh pr merge 7", "true && cd /x", "true;cd /x", "(cd /x)", "true || cd"):
            with self.subTest(line=line):
                self.assertRegex(line, _RUNS_CD)


class CustomerRepositoryTest(unittest.TestCase):
    """顧客 Repository の名前を画面に出さない。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.w = World(Path(td.name), repo=SECRET, wt_name=f"{SECRET}-wt")

    def test_text_goes_only_to_the_file(self) -> None:
        self.assertIn(SECRET, str(self.w.wt))
        rc, out, err = self.w.gate()
        self.assertEqual(rc, 2)
        self.assertIn("--out", err)
        self.assertNotIn(SECRET, out + err)
        target = self.w.base / "gate.md"
        rc, out, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(), "--record", self.w.record(),
                                  "--out", target)
        self.assertEqual(rc, 0, err)
        self.assertNotIn(SECRET, out + err)
        self.assertIn(SECRET, target.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        # 投稿と merge の命令は名前を含まない形で画面に出す。 作業ツリーの道に名前が入るので、 道（cd）は出さず、 作業ツリーに
        # cd してから流すと出す。 前の `.merge` のファイル（名前を含む命令）は書かない（#690）
        self.assertFalse(Path(f"{target}.merge").exists())
        lines = err.strip().splitlines()
        post, cmd = lines[-3], lines[-1]
        self.assertIn("道を出しません。道具に渡した作業ツリー（第 1 引数）に cd してから流す", err)
        self.assertTrue(cmd.startswith("[ \"$(gh api 'repos/{owner}/{repo}/commits/main' --jq .sha 2>/dev/null)\""), cmd)
        self.assertTrue(post.startswith("[ \"$(gh pr view 7 --json headRefOid --jq .headRefOid 2>/dev/null)\""), post)
        for line in (post, cmd):
            self.assertNotRegex(line, _RUNS_CD)
            self.assertNotIn("-R", line.split())
        # 作業ツリーの中で流せば、 投稿と merge まで進み、 何も画面に出さない
        self.assertEqual(self.w.run_merge(post, cwd=self.w.wt), 0, self.w.merge_output)
        self.assertEqual(self.w.run_merge(cmd, cwd=self.w.wt), 0, self.w.merge_output)
        self.assertEqual(self.w.writes()[-1], ["pr", "merge", "7", "--squash", "--match-head-commit", self.w.head])
        self.assertEqual(self.w.merge_output, "")
        for argv in (("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv()),
                     ("merged", self.w.wt, "--pr", 7, "--head", self.w.head)):
            with self.subTest(argv[0]):
                rc, out, err = self.w.run(*argv, "--out", self.w.base / "o.md")
                self.assertNotIn(SECRET, out + err)

    def test_existing_out_file_becomes_private(self) -> None:
        target = self.w.base / "gate.md"
        target.write_text("前の中身\n", encoding="utf-8")
        target.chmod(0o644)
        rc, _, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(), "--record", self.w.record(),
                                "--out", target)
        self.assertEqual(rc, 0, err)
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_stops_do_not_show_the_name(self) -> None:
        cases = [("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(head=self.w.first), "--record", self.w.record(),
                  "--out", self.w.base / "o.md"),
                 ("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log",
                  self.w.rv(slug="MirumeAI/PDM"), "--out", self.w.base / "o.md"),
                 ("gate", self.w.wt, "--pr", 8, "--rv-log", self.w.rv(), "--record", self.w.record(),
                  "--out", self.w.base / "o.md")]
        for argv in cases:
            with self.subTest(argv[0]):
                rc, out, err = self.w.run(*argv)
                self.assertIn(rc, (1, 2))
                self.assertNotIn(SECRET, out + err)
                self.assertNotIn("alpha", out + err)

    def test_unreadable_step_logs_line_stops(self) -> None:
        """検査の道具が出さない形の段ごとの記録の道（ほかの `\\`・NUL）は、 読めないとして止まる（#252）。"""
        logs = self.w.base / "rv-x" / "logs"
        logs.mkdir(parents=True)
        for line in (f"段ごとの記録: {logs}\\q", f"段ごとの記録: {logs}\\u0000"):
            with self.subTest(line=line[-8:]):
                rc, out, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(step_line=line),
                                          "--record", self.w.record(), "--out", self.w.base / "o.md")
                self.assertEqual(rc, 1, err)
                self.assertIn("段ごとの記録が読めない", err)
                self.assertNotIn(SECRET, out + err)

    def test_missing_step_logs_stop(self) -> None:
        rc, out, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(steps=None),
                                  "--record", self.w.record(), "--out", self.w.base / "o.md")
        self.assertEqual(rc, 1, err)
        self.assertIn("段ごとの記録が読めない", err)
        self.assertNotIn(SECRET, out + err)

    def test_step_logs_of_another_check_stop(self) -> None:
        """段ごとの記録の場所の `summary.json` が、 この Pull Request の Repository と今の head・PASS・記録の行の基準と
        正本の commit でなければ止まる。 作業の場所の名前（`mirumeai/w/<番号>`）は片付けの後に使い回されるので、 別の
        検査（同じ head を流し直して落ちた検査・別の基準の検査も）の記録を照らさない（#425・#427）。 無い・読めない・
        リンク・ふつうのファイルでない・大きすぎる・形が違うときも、 段ごとの記録が読めないものとして止まる。 止める文に、
        道と顧客 Repository の名前を出さない。"""
        w = self.w
        # 合う summary なら通る（下の外れは、 summary のほかは同じ形）
        self.assertEqual(self.gate(w.rv())[0], 0)
        for name, change, word in another_check(w):
            with self.subTest(name):
                rv = w.rv()
                change(w.logs / G.SUMMARY)
                self.assertUnreadable(self.gate(rv), "場所の summary.json", word)

    def gate(self, rv: Path) -> "tuple[int, str, str]":
        return self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", rv, "--record", self.w.record(),
                          "--out", self.w.base / "o.md")

    def assertUnreadable(self, got, where: str, word: str = "") -> None:
        """この検査の段ごとの記録と確かめられないので止まる。 道と顧客 Repository の名前を出さない。"""
        rc, out, err = got
        self.assertEqual(rc, 1, err)
        self.assertIn(f"この検査の段ごとの記録が読めない（{where}", err)
        self.assertIn(word, err)
        self.assertIn("PROFILE EXPANSION DETECTED が無いことを確かめられません", err)
        for text in (SECRET, "alpha", "other-part", str(self.w.base)):
            self.assertNotIn(text, out + err)

    def test_the_place_is_opened_once_without_following_links(self) -> None:
        """段ごとの記録の場所は一度だけリンクを辿らずに開き、 summary の照らしと中を歩くのに同じ場所を使う。 中の
        リンクは辿らず、 読めない物があっても、 ほかの物の混入の知らせは見落とさない（#427 の Reviewer B の INFO-1・INFO-3）。"""
        w = self.w
        # 場所そのものがリンク（中は合う summary でも）
        rv = w.rv()
        w.logs.rename(w.logs.with_name("real-logs"))
        w.logs.symlink_to("real-logs")
        self.assertUnreadable(self.gate(rv), "段ごとの記録の場所がリンク")
        # 中のリンクのファイルとリンクの dir は読まない（前の rglob と同じ。 リンクの先に混入の知らせがあっても）
        rv = w.rv()
        elsewhere = w.base / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "x.log").write_text(EXPANSION_STEP, encoding="utf-8")
        (w.logs / "02-link.log").symlink_to(elsewhere / "x.log")
        (w.logs / "03-dir").symlink_to(elsewhere)
        rc, out, err = self.gate(rv)
        self.assertEqual(rc, 0, err)
        # 読み分けの境（1 MiB）をまたぐ混入の知らせも見つける（知らせの頭の 5 バイトが境の前に来る）
        rv = w.rv(steps="x" * ((1 << 20) - 5) + G.EXPANSION + "\n")
        self.assertIn("人の確認（Human Verification）が要る", self.gate(rv)[2])
        # summary を照らした後に道を差し替えられても、 照らした場所（混入の知らせがある）を読む
        rv = w.rv(steps=EXPANSION_STEP)
        checked = G._summary_problem

        def swap(ctx, m, fd):
            got = checked(ctx, m, fd)
            w.logs.rename(w.logs.with_name("checked"))
            (w.logs / "01-basic-checks-checks").mkdir(parents=True)
            (w.logs / "01-basic-checks-checks" / "03.log").write_text("ok\n", encoding="utf-8")
            w.summary(w.logs)                # 合う summary と、 知らせの無い記録の場所に差し替える
            return got
        with mock.patch.object(G, "_summary_problem", swap):
            rc, out, err = self.gate(rv)
        self.assertEqual(rc, 1, err)
        self.assertIn("人の確認（Human Verification）が要る", err)
        self.assertTrue((w.logs.with_name("checked") / G.SUMMARY).is_file(), "差し替えは起きた")
        if os.geteuid() == 0:               # root には権限が効かない
            return
        # 権限で開けないときは、 リンクのときと分けて言う（道は出さない）
        rv = w.rv()
        (w.logs / G.SUMMARY).chmod(0)
        self.assertUnreadable(self.gate(rv), "場所の summary.json を権限で開けない")
        rv = w.rv()
        w.logs.chmod(0)
        self.addCleanup(w.logs.chmod, 0o700)
        self.assertUnreadable(self.gate(rv), "段ごとの記録の場所を権限で開けない")
        rv = w.rv()
        locked = w.logs / "00-locked.log"
        locked.write_text("x\n", encoding="utf-8")
        locked.chmod(0)
        self.assertUnreadable(self.gate(rv), "段ごとの記録の中の物を権限で開けない")
        # 読めない物があっても、 ほかの物は読み続ける（混入の知らせを見落とさない）
        rv = w.rv(steps=EXPANSION_STEP)
        locked = w.logs / "00-locked.log"
        locked.write_text("x\n", encoding="utf-8")
        locked.chmod(0)
        rc, out, err = self.gate(rv)
        self.assertEqual(rc, 1, err)
        self.assertIn("人の確認（Human Verification）が要る", err)

    @unittest.skipUnless(Path("/proc/self/fd").is_dir(), "fd を数えるのに /proc が要る")
    def test_no_descriptor_is_left_open(self) -> None:
        """場所と中の物を開いた fd は、 通る・止まる・読めないのどの道でも閉じる（#427）。"""
        w = self.w
        runs = [w.rv(), w.rv(steps=EXPANSION_STEP), w.rv()]
        w.summary(w.logs, head=w.first)
        before = fds()
        for rv in runs:
            self.gate(rv)
        self.assertEqual(fds(), before)

    def test_the_summary_limit_is_the_cleanup_tools(self) -> None:
        """読む `summary.json` の大きさの上限は、 片付けの道具（`case_cache.py`）と同じ（#425）。"""
        cache = (HERE / "case_cache.py").read_text(encoding="utf-8")
        self.assertIn("MAX_SUMMARY = 4 * 1024 * 1024\n", cache)
        self.assertEqual(G.MAX_SUMMARY, 4 * 1024 * 1024)

    def tearDown(self) -> None:
        for call in self.w.db["calls"]:
            self.assertTrue(call[:2] == ["pr", "view"] or call == list(G.CANONICAL_MAIN) or pin_read(call), call)

    def test_out_does_not_follow_a_link(self) -> None:
        real = self.w.base / "real.md"
        real.write_text("前の中身\n", encoding="utf-8")
        link = self.w.base / "link.md"
        link.symlink_to(real)
        rc, _, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(), "--record", self.w.record(),
                                "--out", link)
        self.assertEqual(rc, 2, err)
        self.assertEqual(real.read_text(encoding="utf-8"), "前の中身\n")


#: 名前を伏せる Repository の merge の命令が GitHub の main を読む形（gh が流れる場所の remote から owner と repo を
#: 埋める。 #690）
HERE_MAIN = "[ \"$(gh api 'repos/{owner}/{repo}/commits/main' --jq .sha 2>/dev/null)\""


class MaskedCommandTest(unittest.TestCase):
    """名前を伏せる Repository の投稿と merge の命令（#690）。 名前を含まず画面に出し、 作業ツリーに cd して `-R` を書かず、
    GitHub の main を `{owner}/{repo}` で照らし、 正本の固定の印を照らし、 head を固定し、 出力（名前を含む URL と標準エラー）を
    捨てる。 どの場所から流しても、 作業ツリーの Pull Request にだけ効く。 作業ツリーの道は名前もその語も含まない。"""

    def setUp(self) -> None:
        # 一時の道のでたらめな字に、 伏せる名前の語（`alpha`・`part`）がたまたま入ることがある。 入ったら取り直す（#777）
        for _ in range(20):
            td = tempfile.TemporaryDirectory(prefix="gate-")
            if not G._shows_name(td.name, f"MirumeAI/{SECRET}"):
                break
            td.cleanup()
        self.addCleanup(td.cleanup)
        self.w = World(Path(td.name), repo=SECRET)
        self.assertFalse(G._shows_name(str(self.w.wt), self.w.slug), "試験の作業ツリーの道に名前の語が入った")
        self.target = self.w.base / "gate.md"
        self.wt = shlex.quote(git("rev-parse", "--show-toplevel", cwd=self.w.wt))

    def gate(self) -> "tuple[str, str]":
        """門の記録を --out に書き、 画面に出した (投稿の命令, merge の命令) を返す。 画面に名前を出さない。"""
        rc, out, err = self.w.run("gate", self.w.wt, "--pr", 7, "--rv-log", self.w.rv(), "--record", self.w.record(),
                                  "--out", self.target)
        self.assertEqual(rc, 0, err)
        for text in (SECRET, "alpha"):
            self.assertNotIn(text, out + err)
        self.assertFalse(Path(f"{self.target}.merge").exists(), "前の .merge のファイルは書かない")
        lines = err.strip().splitlines()
        self.assertIn("門の記録の投稿の命令（名前を含まない。作業ツリーに cd して流す。", lines[-4])
        self.assertIn("merge の命令（門の記録を投稿してから流す。名前を含まない。作業ツリーに cd して流す。", lines[-2])
        return lines[-3], lines[-1]

    def test_the_commands_name_no_repository_and_pin_main_the_pin_and_the_head(self) -> None:
        w, h = self.w, self.w.head
        post, cmd = self.gate()
        self.assertEqual(post, f"cd {self.wt} && [ \"$(gh pr view 7 --json headRefOid --jq .headRefOid 2>/dev/null)\""
                               f" = \"{h}\" ] && gh pr comment 7 --body-file {shlex.quote(str(self.target))} > /dev/null 2>&1")
        self.assertEqual(cmd, f"cd {self.wt} && {HERE_MAIN} = \"{w.base_sha}\" ]"
                              " && [ \"$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)\""
                              f" = \"{pin_blob('a' * 40)}\" ]"
                              " && gh pr ready 7 > /dev/null 2>&1"
                              f" && gh pr merge 7 --squash --match-head-commit {h} > /dev/null 2>&1")
        for line in (post, cmd):
            self.assertNotIn("-R", line.split())
            self.assertNotIn(w.slug, line)
        w.pr()["isDraft"] = False
        self.assertNotIn("gh pr ready", self.gate()[1])

    def test_the_commands_run_from_anywhere_and_show_nothing(self) -> None:
        w = self.w
        post, cmd = self.gate()
        # 作業ツリーの外（Repository でない場所）と、 ほかの Repository の中から流しても、 作業ツリーの Pull Request に効く
        other = w.base / "other-repo"
        git("init", "-q", other)
        for cwd in (None, other):
            with self.subTest(cwd=str(cwd)):
                self.assertEqual(w.run_merge(post, cwd=cwd), 0, w.merge_output)
                self.assertEqual(w.writes(), [["pr", "comment", "7", "--body-file", str(self.target)]])
                self.assertEqual(w.db["posted"][-1], [w.slug, "7", self.target.read_text(encoding="utf-8")])
                self.assertEqual(w.merge_output, "", "投稿の URL（名前を含む）を出さない")
                self.assertEqual(w.run_merge(cmd, cwd=cwd), 0, w.merge_output)
                self.assertEqual(w.writes(), [["pr", "ready", "7"],
                                              ["pr", "merge", "7", "--squash", "--match-head-commit", w.head]])
                self.assertEqual(w.merge_output, "", "merge の標準エラー（名前を含む）を出さない")

    def test_the_commands_stop_when_main_the_pin_or_the_head_moves(self) -> None:
        w = self.w
        post, cmd = self.gate()
        # main を読めない（読めないときの文は名前を含むので捨てる）
        w.db["here_main_fails"] = True
        self.assertNotEqual(w.run_merge(cmd), 0)
        self.assertEqual((w.writes(), w.merge_output), ([], ""))
        del w.db["here_main_fails"]
        # 正本の固定の印が上がった
        w.db["pin"] = "c" * 40
        self.assertNotEqual(w.run_merge(cmd), 0)
        self.assertEqual(w.writes(), [], "正本の固定の印が上がったら merge まで進まない")
        del w.db["pin"]
        # merge の命令の後に head が変わった（push された）ら、 投稿せず、 merge は GitHub が断る
        w.pr()["headRefOid"] = w.first
        self.assertNotEqual(w.run_merge(post), 0)
        self.assertEqual(w.writes(), [])
        self.assertNotEqual(w.run_merge(cmd), 0)
        self.assertEqual(w.writes()[-1], ["pr", "merge", "7", "--squash", "--match-head-commit", w.head])
        self.assertEqual(w.merge_output, "")
        w.pr()["headRefOid"] = w.head
        # main が進んだ
        w.move_main()
        self.assertNotEqual(w.run_merge(cmd), 0)
        self.assertEqual((w.writes(), w.merge_output), ([], ""), "main が進んだら merge まで進まない")

    def test_the_commands_without_the_cd_do_not_touch_another_repository(self) -> None:
        """cd の無い形（作業ツリーの道に名前が入るときに出す形）を、 ほかの Repository の作業ツリーの中で流しても、 その
        Repository の Pull Request に投稿・merge しない（main と head の照らしで止まる）。"""
        w = self.w
        post, cmd = (line.split(" && ", 1)[1] for line in self.gate())
        other = w.base / "other-wt"
        bare = w.base / "other.git"
        git("init", "-q", "--bare", bare)
        git("init", "-q", other)
        git("remote", "add", "origin", bare, cwd=other)
        (other / "x.txt").write_text("other\n", encoding="utf-8")
        git("add", "-A", cwd=other)
        git("commit", "-q", "-m", "x", cwd=other)
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=other)
        w.db["origins"]["MirumeAI/development-docs"] = str(bare)
        for line in (post, cmd):
            with self.subTest(line=line[:20]):
                self.assertNotEqual(w.run_merge(line, cwd=other), 0)
                self.assertEqual((w.writes(), w.merge_output), ([], ""))
        # 作業ツリーの中で流せば効く（cd の無い形も、 照らしは同じ）
        self.assertEqual(w.run_merge(cmd, cwd=w.wt), 0, w.merge_output)
        self.assertEqual(w.writes()[-1][:2], ["pr", "merge"])

    def test_merged_shows_the_post_command(self) -> None:
        w = self.w
        w.pr().update(state="MERGED", mergeCommit={"oid": "d" * 40})
        target = w.base / "merged.md"
        rc, out, err = w.run("merged", w.wt, "--pr", 7, "--head", w.head, "--out", target)
        self.assertEqual(rc, 0, err)
        self.assertNotIn(SECRET, out + err)
        lines = err.strip().splitlines()
        self.assertIn("merge の後の記録の投稿の命令（名前を含まない。作業ツリーに cd して流す。", lines[-2])
        self.assertEqual(lines[-1], f"cd {self.wt} && [ \"$(gh pr view 7 --json headRefOid --jq .headRefOid 2>/dev/null)\""
                                    f" = \"{w.head}\" ] && gh pr comment 7 --body-file {shlex.quote(str(target))}"
                                    " > /dev/null 2>&1")
        self.assertEqual(w.run_merge(lines[-1]), 0, w.merge_output)
        self.assertEqual(w.db["posted"][-1], [w.slug, "7", target.read_text(encoding="utf-8")])
        self.assertEqual(w.merge_output, "")

    def test_a_relative_out_file_is_posted_by_its_absolute_path(self) -> None:
        """`--out` を相対の道で渡しても、 投稿の命令は cd の後も同じファイルを指す（絶対の道で書く）。"""
        w = self.w
        rc, _, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.record(),
                           "--out", os.path.relpath(self.target))
        self.assertEqual(rc, 0, err)
        post = err.strip().splitlines()[-3]
        self.assertIn(f"--body-file {shlex.quote(str(self.target))} > /dev/null 2>&1", post)
        self.assertEqual(w.run_merge(post), 0, w.merge_output)

    def test_a_path_with_a_word_of_the_name_is_not_shown(self) -> None:
        """道に名前そのものか名前の語（`customer` のほか。 大文字と小文字・全角と半角を区別しない）が入れば、 道を出さない。"""
        slug = f"MirumeAI/{SECRET}"
        for path in (f"/x/{SECRET}-wt", f"/x/{SECRET.upper()}/wt", "/x/Alpha/wt", "/x/wt-part", "/x/ａｌｐｈａ/wt"):
            with self.subTest(path=path):
                self.assertTrue(G._shows_name(path, slug))
        for path in ("/x/customer/wt", "/x/runs/github-1/wt/c1", "/x/alp/ha"):
            with self.subTest(path=path):
                self.assertFalse(G._shows_name(path, slug))

    def tearDown(self) -> None:
        # 道具の gh は読むだけ（命令が呼んだ gh は run_merge が分けて置く）
        for call in self.w.db["calls"]:
            self.assertTrue(call[:2] == ["pr", "view"] or call == list(G.CANONICAL_MAIN) or pin_read(call), call)


#: 写しの同期の照らしの試験で使う写しの道（`GUARD_TEST` のほかは正本の `SHARED` にある。 `GUARD_TEST` は、 やめた写し
#: 〔`RETIRED`。 #604〕。 `ABSENT` は試験の正本に置かない。 前は Issue Form の道具と開発の機体の venv の道具の道で、 #406 で
#: 照合の対象から外したので、 残る据え付けの道具の道にした）
COPY = "deploy/bundle/install_venvs.py"
GUARD = ".claude/hooks/guard-main.sh"
GUARD_TEST = "scripts/ci/test_guard_main.sh"
TOOL = "deploy/bundle/install_set.py"
ABSENT = "deploy/bundle/test_install_venvs.py"
#: development-docs の、 前に回帰テストの件数を書いたほかの行のファイル（#406 で、 写しの同期の差として受けない）
OPERATION = "00_management/current_github_operation.md"
#: 試験の正本のガードの回帰テスト（件数だけを出す。 正本の main の件数は 41）
FAKE_GUARD_TEST = "#!/bin/bash\necho '合格 41 / 不合格 0'\n"
#: 写しの組の後ろの物（ガードの主の script）と、 やめた写しを確認なしに流す許可の行と、 それを持つ設定（#611）
MAIN_PY = ".claude/hooks/guard_main.py"
SETTINGS = ".claude/settings.json"
RULE = "Bash(bash scripts/ci/test_guard_main.sh:*)"
SETTINGS_TEXT = ('{\n  "permissions": {\n    "allow": [\n      "Bash(git status:*)",\n      "' + RULE + '",\n'
                 '      "Bash(gh auth status)"\n    ],\n    "deny": []\n  }\n}\n')
RULE_LINE = '      "' + RULE + '",\n'
#: 許可の行が一覧の最後の要素の設定（各 Repository の設定の形。 #617）
LAST_TEXT = SETTINGS_TEXT.replace(RULE_LINE, "").replace('"Bash(gh auth status)"\n', '"Bash(gh auth status)",\n      "' + RULE + '"\n')


class Link(str):
    """`put` に渡すと、 この字を先にした symlink を作る。"""


def put(repo: Path, files: dict, message: str) -> str:
    """ファイルを書いて（None は消す。 `Link` は symlink）commit し、 その commit を返す。"""
    for rel, text in files.items():
        f = repo / rel
        if f.is_symlink() or (f.exists() and (text is None or isinstance(text, Link))):
            f.unlink()
        if text is None:
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, Link):
            f.symlink_to(str(text))
        else:
            f.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class SyncWorld(World):
    """写しの同期の Pull Request。 正本（`MirumeAI/.github`）は、 照らしの道具（この試験の置き場の物と同じ中身）と写しの
    正本を持つ一時の Repository でまねる。 正本の main は Squash and merge の題（`… (#番号)`）で進め、 番号の Pull Request を
    merge 済みとして gh の代わりに置く。"""

    def __init__(self, base: Path, repo: str = "GDM-inspection", wt_name: str = "wt",
                 main_files: "dict | None" = None) -> None:
        base.mkdir(parents=True, exist_ok=True)
        self.base, self.slug, self.n = base, f"MirumeAI/{repo}", 0
        self.db = {"calls": [], "prs": {}, "canon_prs": {}}
        self.canon_root = base / "canonical"
        git("init", "-q", self.canon_root)
        tools = {rel: (HERE / Path(rel).name).read_bytes() for rel in G.SYNC_TOOLS}
        self.canon_commits = {}
        self.advance_canon({**tools, COPY: "v1\n", GUARD: "g1\n", GUARD_TEST: FAKE_GUARD_TEST, TOOL: "t1\n"}, "初め (#10)")
        self.advance_canon({COPY: "v2\n"}, "写しの正本を直す (#12)")
        self.advance_canon({GUARD: "g2\n"}, "ガードを直す (#13)")
        # #12 は門の記録のコメントがある。 #13 のコメントは、 merge した head を名指ししていない
        gate = f"{G.GATE_HEADING}（AUTO MERGE Gate）\n\n- merge する head: `{{}}`（略）\n"
        self.db["canon_prs"]["12"]["headRefOid"] = "d" * 40
        self.db["canon_prs"]["12"]["comments"] = [{"body": "引き継ぎ（Agent の記録）", "authorAssociation": "MEMBER"},
                                                  {"body": gate.format("d" * 40), "authorAssociation": "MEMBER"}]
        self.db["canon_prs"]["13"]["comments"] = [{"body": gate.format("f" * 40), "authorAssociation": "MEMBER"}]
        # 写しを持つ Repository。 main は前の正本の写しを持ち、 作業 Branch は写しを正本の中身にする
        self.origin, self.wt = base / "origin.git", base / wt_name
        git("init", "-q", "--bare", self.origin)
        git("init", "-q", self.wt)
        git("remote", "add", "origin", self.origin, cwd=self.wt)
        files = {COPY: "v1\n", GUARD: "g1\n", GUARD_TEST: FAKE_GUARD_TEST, TOOL: "t1\n", ABSENT: "d1\n",
                 "CLAUDE.md": "# x\n\nガードの回帰テスト 40 ケース\n", "src/app.py": "x = 1\n", **(main_files or {})}
        put(self.wt, {k: v for k, v in files.items() if v is not None}, "main")
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=self.wt)
        git("fetch", "-q", "origin", cwd=self.wt)
        self.base_sha = git("rev-parse", "origin/main", cwd=self.wt)
        git("switch", "-q", "-c", "feature/7-sync-copies", cwd=self.wt)
        self.first = self.head = put(self.wt, {COPY: "v2\n"}, "写しを正本に合わせる")
        self.bin = base / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
        gh.chmod(0o755)
        self.db_path = base / "gh.json"
        self.db["prs"]["7"] = {"url": f"https://github.com/{self.slug}/pull/7", "state": "OPEN", "headRefOid": self.head,
                               "baseRefName": "main", "isDraft": True, "mergeCommit": None, "body": "", "comments": []}
        self.db["origins"] = {self.slug: str(self.origin)}

    def change(self, files: dict, message: str = "写しを直す") -> str:
        """作業 Branch に commit を足し、 Pull Request の head にする。"""
        self.head = put(self.wt, files, message)
        self.pr()["headRefOid"] = self.head
        return self.head

    def advance_canon(self, files: dict, message: str) -> str:
        """正本の main を進める（検査も門も、 進めた後の正本で流す）。 題に番号があれば、 その Pull Request を merge 済みに
        する。"""
        self.canon = put(self.canon_root, files, message)
        self.db["canonical"] = self.canon
        m = re.search(r"\(#([0-9]+)\)$", message)
        if m:
            self.canon_commits[int(m[1])] = self.canon
            self.db["canon_prs"][m[1]] = {"state": "MERGED", "mergeCommit": {"oid": self.canon},
                                          "headRefOid": "e" * 40, "comments": []}
        return self.canon

    def run(self, *argv) -> "tuple[int, str, str]":
        with mock.patch.object(G, "CANONICAL_ROOT", self.canon_root):
            return super().run(*argv)

    def sync(self, *extra, rv: "Path | None" = None) -> "tuple[int, str, str]":
        return self.run("gate", self.wt, "--pr", 7, "--rv-log", rv or self.rv(), "--sync", *extra)


class SyncGateTest(unittest.TestCase):
    """写しの同期の Pull Request を、 Reviewer A・B と人の判断の代わりに道具の照らしで通す（`gate --sync`。
    development-docs#972。 development-docs#966 の利用者の決定 5）。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.td = Path(td.name)
        self.worlds: list = []
        self.w = self.world("w")

    def world(self, name: str, **kw) -> SyncWorld:
        w = SyncWorld(self.td / name, **kw)
        self.worlds.append(w)
        return w

    def tearDown(self) -> None:
        # gh は読むだけ（pr view〔正本の Pull Request も〕と、 正本の main を読む決まった api のほかを呼ばない）
        for w in self.worlds:
            for call in w.db["calls"]:
                self.assertTrue(call[:2] == ["pr", "view"] or call == list(G.CANONICAL_MAIN) or pin_read(call), call)

    def assertMiss(self, got, word: str) -> None:
        """照らしが外れたら、 文を作らずに止まり、 省かずに今の門へ戻すと出す。"""
        rc, out, err = got
        self.assertEqual(rc, 1, err)
        self.assertEqual(out, "", "止まったときは文を作らない")
        self.assertIn("写しの同期の照らしが通りません: ", err)
        self.assertIn(word, err)
        # 今の門は、 Reviewer A・B を既定で立てない形（development-docs#1066。 #532）
        self.assertIn("人の判断を省かず、今の門（`gate --record`。写しの部分も中身で「人の判断が要る変更」の表に当てはめ、"
                      "当たるときは人の判断を取る。Reviewer A・B は人が頼んだときだけ立てる）へ戻してください", err)
        self.assertNotIn("Reviewer A・B と人の判断を省かず", err)
        self.assertNotIn("gh pr merge", err)

    def test_copies_are_compared_with_the_pin_not_the_tip_of_main(self) -> None:
        """写しは、 正本の main の先頭でなく、 その固定の印の commit の中身と比べる（ほかの Repository の写しの照合がその
        commit と比べる。 #605）。 印を変えずに main だけが写しの正本を進めても、 印の commit と同じ写しは通る。"""
        w = self.w
        pin = w.canon
        w.db["pin"] = pin
        rv = w.rv()                           # 記録の行の正本は印の commit
        main = w.advance_canon({COPY: "v3\n"}, "写しの正本をまた直す (#14)")
        rc, out, err = w.sync(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 正本: `MirumeAI/.github` の固定の印の commit `{pin}`（今の main `{main[:12]}` の "
                      "`scripts/ci/CANONICAL_PIN`。#605）", out)
        self.assertNotIn("#14", out, "印の後の正本の Pull Request は辿らない")
        # main の先の中身に合わせた写しは、 印の commit と違うので外れる
        w.change({COPY: "v3\n"})
        w.canon = pin
        self.assertMiss(w.sync(), f"(b) 写し `{COPY}` の中身が、正本の固定の印の commit（`{pin[:12]}`）とバイトまで同じではありません")

    def test_a_sync_pull_request_skips_the_reviewers_and_pins_the_merge(self) -> None:
        w = self.w
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        h = w.head
        self.assertTrue(out.startswith("## Merge の門の記録（AUTO MERGE Gate・写しの同期）\n\n"
                                       f"- merge する head: `{h}`（基準 origin/main `{w.base_sha[:12]}` を含む）\n"
                                       f"- Required Verification: {w.line(h)}\n{ALL_MUTATIONS}\n\n"
                                       "### 写しの同期の照らし（道具が確かめた）\n\n"), out)
        for line in (f"- 正本: `MirumeAI/.github` の固定の印の commit `{w.canon}`（今の main `{w.canon[:12]}` の "
                     "`scripts/ci/CANONICAL_PIN`。#605）（",
                     f"- (a) 差は、写し（`copy_sync_check.SHARED`）の中身の置き換えだけ: 写し `{COPY}`\n",
                     "- (b) 変えた写しの中身は、正本の固定の印の commit とバイトまで同じ\n",
                     "- (c) 変えた写しの道は、この Repository の `.ci-copy-allow` に無い\n",
                     "- (d) 中身は正本の固定の印の commit にある（(b) で、その commit の中身と同じことを確かめた）。前の写しの"
                     "中身は正本の固定の印の commit までのこの道の版で、その後にこの道を変えた正本の commit は、どれも merge"
                     " された正本の Pull Request の物\n",
                     f"  - `{COPY}`: `MirumeAI/.github#12`（merge 済み。門の記録あり）\n",
                     "### Reviewer と人の判断\n\n省く（写しの同期・道具の照らし）。development-docs#966 の利用者の決定 5 により、"
                     "正本とバイトまで同じ写しは、正本の門で判断が済んだものとして扱う（development-docs#972）。\n",
                     # 道具が見ない条件（Reviewer を立てた同期の Pull Request でないか・揺らぎで流し直した PASS しか無い
                     # ときでないかなど）は、 決まりの文書の一覧を指す 1 行だけ（一覧を写さない。 #636）
                     "道具が確かめた条件（head の一致・検査の記録・main の進み・正本の進み・Pull Request のコメントに Reviewer の"
                     "最後の報告の形が無いこと・写しの同期の照らし〔(a)〜(d)〕）は満たす。" + NOT_SEEN):
            self.assertIn(line, out)
        self.assertNotIn("ガードの写し", out)
        self.assertNotIn("| 回 |", out, "Reviewer の表は無い")
        cmd = err.strip().splitlines()[-1]
        # Core の写しの同期の Pull Request も、 作業ツリー（状態の置き場の下。 共通ルールの clone の隣の外）に cd しない（#515）
        self.assertEqual(cmd, f"[ \"$(gh api repos/MirumeAI/GDM-inspection/commits/main --jq .sha)\" = \"{w.base_sha}\" ]"
                              " && [ \"$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)\""
                              f" = \"{pin_blob(w.canon)}\" ]"
                              " && gh pr ready 7 -R MirumeAI/GDM-inspection"
                              f" && gh pr merge 7 -R MirumeAI/GDM-inspection --squash --match-head-commit {h}")
        self.assertEqual(w.run_merge(cmd), 0)
        self.assertEqual(w.writes()[-1], ["pr", "merge", "7", "-R", w.slug, "--squash", "--match-head-commit", h])
        # 正本の Pull Request は、 読むだけで辿る
        self.assertIn(["pr", "view", "12", "-R", "MirumeAI/.github", "--json", "state,mergeCommit,headRefOid,comments"],
                      w.db["calls"])

    def test_the_machine_conditions_of_the_gate_still_apply(self) -> None:
        w = self.w
        self.assertEqual(w.sync(rv=w.rv(head=w.base_sha))[0], 1)
        w.db["canonical"] = "c" * 40
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("正本の固定の印（MirumeAI/.github の main の `scripts/ci/CANONICAL_PIN`）が検査の後に上がりました", err)
        w.db["canonical"] = w.canon
        w.move_main()
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("main が検査の基準から進みました", err)
        # 人の確認の場面（検査が PROFILE EXPANSION DETECTED を出した）は、 照らしが通る差でもこの道具の外
        w = self.world("profile")
        rc, out, err = w.sync(rv=w.rv(steps="PROFILE EXPANSION DETECTED\n"))
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("人の確認（Human Verification）が要る", err)

    def test_the_count_lines_are_not_part_of_a_sync(self) -> None:
        """回帰テストの件数の行の差は、 写しの同期の差として受けない（#406。 写しの同期の道具が直さなくなり、 ガードの
        回帰テストも文書の件数と照らさない）。 数だけの差でも、 今の門へ戻す。"""
        w = self.w
        w.change({"CLAUDE.md": "# x\n\nガードの回帰テスト 41 ケース\n"})
        self.assertMiss(w.sync(), "(a) 写しのほかの差が 1 個あります（`CLAUDE.md`）")
        row = "\ufeff# 現状\n\n| `guard-main.sh` の回帰テスト | {} ケース |\n"
        dd = self.world("dd", repo="development-docs", main_files={OPERATION: row.format(40)})
        dd.change({OPERATION: row.format(41)})
        self.assertMiss(dd.sync(), f"(a) 写しのほかの差が 1 個あります（`{OPERATION}`）")
        # 写しの置き換えが 1 つも無い差も、 写しの同期ではない
        w = self.world("only")
        w.change({COPY: "v1\n", "CLAUDE.md": "# x\n\nガードの回帰テスト 41 ケース\n"})
        self.assertMiss(w.sync(), "(a) 写しのほかの差が 1 個あります（`CLAUDE.md`）")

    def test_a_difference_other_than_the_copies_falls_back_to_the_usual_gate(self) -> None:
        # (a) 写しのほかの差・写しを足す・消す・mode や種類を変える差・差が無い
        cases = (({"src/app.py": "x = 2\n"}, "(a) 写しのほかの差が 1 個あります（`src/app.py`）"),
                 ({".ci-copy-allow": f"{TOOL}  # 理由\n"}, "(a) 写しのほかの差が 1 個あります（`.ci-copy-allow`）"),
                 ({"deploy/bundle/make_product_bundle.py": "p\n"}, "(a) `deploy/bundle/make_product_bundle.py` の差が、普通のファイルの中身の置き換えでは"),
                 ({TOOL: None}, f"(a) `{TOOL}` の差が、普通のファイルの中身の置き換えでは"),
                 ({COPY: "v1\n"}, "(a) 基準の main との差がありません"))
        for i, (files, word) in enumerate(cases):
            with self.subTest(word=word):
                w = self.world(f"a-{i}")
                w.change(files)
                self.assertMiss(w.sync(), word)
        w = self.world("a-mode")
        (w.wt / COPY).chmod(0o755)
        w.change({})
        self.assertMiss(w.sync(), f"(a) `{COPY}` の差が、普通のファイルの中身の置き換えでは")
        w = self.world("a-link")
        w.change({TOOL: Link("install_venvs.py")})
        self.assertMiss(w.sync(), f"(a) `{TOOL}` の差が、普通のファイルの中身の置き換えでは")

    def test_symlink_and_submodule_replacements_fall_back(self) -> None:
        # symlink から symlink・submodule から submodule の置き換えも、 普通のファイルでないので外れる（#412 の Reviewer A の
        # MINOR-4）。 symlink の先の字は正本の中身と同じで、 出どころも辿れる（種類の照らしだけが止める）
        w = self.world("link", main_files={TOOL: Link("old-target")})
        w.advance_canon({TOOL: "old-target"}, "据え付けの道具を変える (#20)")
        w.advance_canon({TOOL: "new-target"}, "据え付けの道具をまた変える (#21)")
        w.change({TOOL: Link("new-target")})
        self.assertMiss(w.sync(), f"(a) `{TOOL}` の差が、普通のファイルの中身の置き換えでは")
        # submodule（gitlink）を持つ main から、 その commit だけを変える
        w = self.world("sub")
        sub = "deploy/bundle/test_install_set.py"

        def gitlink(sha: str) -> str:
            git("update-index", "--add", "--cacheinfo", f"160000,{sha},{sub}", cwd=w.wt)
            git("commit", "-q", "-m", "submodule", cwd=w.wt)
            return git("rev-parse", "HEAD", cwd=w.wt)

        w.base_sha = gitlink("1" * 40)
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
        w.head = gitlink("2" * 40)
        w.pr()["headRefOid"] = w.head
        self.assertMiss(w.sync(), f"(a) `{sub}` の差が、普通のファイルの中身の置き換えでは")

    def test_a_copy_must_be_the_canonical_main_byte_for_byte(self) -> None:
        # (b) 正本の main とバイトまで同じでない（違う中身・改行・空白・BOM）・正本に無い写し・正本が進んだ後の古い中身
        for i, text in enumerate(("v3\n", "v2\r\n", "v2 \n", "﻿v2\n")):
            with self.subTest(text=text):
                w = self.world(f"b-{i}")
                w.change({COPY: text})
                self.assertMiss(w.sync(), f"(b) 写し `{COPY}` の中身が、正本の固定の印の commit（`{w.canon[:12]}`）とバイトまで同じではありません")
        w = self.world("b-missing")
        w.change({ABSENT: "d2\n"})
        self.assertMiss(w.sync(), f"(b) 写し `{ABSENT}` が、正本の固定の印の commit（`{w.canon[:12]}`）にありません")
        w = self.world("b-moved")
        w.advance_canon({COPY: "v3\n"}, "写しの正本をまた直す (#14)")
        self.assertMiss(w.sync(), f"(b) 写し `{COPY}` の中身が、正本の固定の印の commit（`{w.canon[:12]}`）とバイトまで同じではありません")

    def test_a_copy_listed_in_ci_copy_allow_is_not_synced_this_way(self) -> None:
        # (c) 意図して違える写し（`.ci-copy-allow`。 `#` 以降は理由）
        w = self.world("c", main_files={".ci-copy-allow": f"# 意図して違える写し\n{COPY}  # 試験の理由\n"})
        self.assertMiss(w.sync(), f"(c) 写しの道 `{COPY}` が、この Repository の `.ci-copy-allow` にあります")
        w = self.world("c-other", main_files={".ci-copy-allow": f"{TOOL}  # 試験の理由\n"})
        self.assertEqual(w.sync()[0], 0, "ほかの写しの道が書かれているだけなら通る")

    def test_a_guard_copy_is_skipped_too_with_its_hashes_and_the_check_after_merge(self) -> None:
        # ガードの写しも決定 5 のとおり省く。 前と後の hash と、 merge の後の確かめを書き添える（#412 の Reviewer B の MAJOR-2）
        w = self.w
        w.change({GUARD: "g2\n"})
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        self.assertIn("### Reviewer と人の判断\n\n省く（写しの同期・道具の照らし）。", out)
        self.assertIn("\n### ガードの写し\n\n**ガードの写しを含む。** 決定 5 により、ほかの写しと同じく Reviewer A・B と人の判断を"
                      f"省く。写した中身の hash（sha256。前の写し → 正本の固定の印の commit `{w.canon[:12]}` と同じ中身。記録と同期の後の"
                      "確かめのため）:\n", out)
        self.assertIn(f"- `{GUARD}`: `{sha256('g1' + chr(10))}` → `{sha256('g2' + chr(10))}`\n", out)
        self.assertIn("\nmerge の後にすること: clone を `git pull --ff-only` で新しくしてから、手元の（有効な）ガードの hash が正本と"
                      "同じことと回帰テストを確かめる（development-docs の `01_getting_started/claude_code_admin.md` の"
                      "「ガードを変える」。", out)
        self.assertNotIn("人が確かめる点", out)
        self.assertNotIn(sha256("v1" + chr(10)), out, "ガードでない写しの hash は出さない")
        # 門の記録のコメントが merge した head を名指ししていなければ、 見つからないと書く（省く条件ではない）
        self.assertIn(f"  - `{GUARD}`: `MirumeAI/.github#13`（merge 済み。merge した head を名指しした門の記録のコメントは"
                      "見つからない）\n", out)
        self.assertIn("知らせ: ガードの写しを含みます。merge の後に、手元のガードの hash が正本と同じことと回帰テストを", err)

    def test_the_three_fixed_forms_pass(self) -> None:
        # 写しの中身の置き換えのほかに、 決まった 3 つの形だけを通す（2026-12-23 の利用者の決定 27-a。 #611）: 写しの組の
        # 後ろの物を足す・やめた写しを消す・設定から決まった許可の行だけを外す
        self.assertEqual(G._sync_tools().PAIRS, ((GUARD, MAIN_PY),))
        self.assertEqual(G._sync_tools().RETIRED_RULES, {GUARD_TEST: (RULE,)})
        w = self.world("forms", main_files={SETTINGS: SETTINGS_TEXT})
        w.advance_canon({MAIN_PY: "m1\n"}, "ガードの主の script を足す (#30)")
        w.change({MAIN_PY: "m1\n", GUARD_TEST: None, SETTINGS: SETTINGS_TEXT.replace(RULE_LINE, "")})
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        for line in ("- (a) 差は、写し（`copy_sync_check.SHARED`）の中身の置き換えと、下の決まった形だけ: 写し "
                     f"`{MAIN_PY}`・`{COPY}`\n",
                     f"  - `{MAIN_PY}`: `MirumeAI/.github#30`（merge 済み。",
                     "- 写しの中身の置き換えでない、決まった形の差（2026-12-23 の利用者の決定 27-a。`MirumeAI/.github#611` の"
                     "コメント。どれも道具が照らした）:\n",
                     f"  - 組の写しを足す: `{MAIN_PY}`（組の前の物 `{GUARD}` が head にある。道・mode・中身は正本の固定の印の commit と"
                     "バイトまで同じ。出どころは上の並び）\n",
                     f"  - やめた写し（`copy_sync_check.RETIRED`）を消す: `{GUARD_TEST}`（消した中身の sha256 "
                     f"`{sha256(FAKE_GUARD_TEST)}`。`.ci-copy-allow` に無い）\n",
                     "  - 設定（`.claude/settings.json`）から、やめた写しを確認なしに流す決まった許可の行だけを外す: "
                     f"`{RULE}`（ほかの行はバイトまで同じ）\n",
                     "### Reviewer と人の判断\n\n省く（写しの同期・道具の照らし）。",
                     f"- `{MAIN_PY}`: 無い（組の写しを足す） → `{sha256('m1' + chr(10))}`\n"):
            self.assertIn(line, out)
        self.assertIn("知らせ: ガードの写しを含みます。", err)
        # 許可の行が一覧の最後の要素の形（各 Repository の設定の形）でも、 その行と、 すぐ前の行の末尾の `,` だけを外せば
        # 通る（#617）
        w = self.world("last", main_files={SETTINGS: LAST_TEXT})
        w.change({GUARD_TEST: None, SETTINGS: SETTINGS_TEXT.replace(RULE_LINE, "")})
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        self.assertIn("  - 設定（`.claude/settings.json`）から、やめた写しを確認なしに流す決まった許可の行だけを外す: "
                      f"`{RULE}`（ほかの行はバイトまで同じ）\n", out)
        # 決まった形が 1 つだけでも通る（写しを手で消した後に残った許可の行だけを外す）
        w = self.world("rule-only", main_files={SETTINGS: SETTINGS_TEXT, GUARD_TEST: None})
        w.change({COPY: "v1\n", SETTINGS: SETTINGS_TEXT.replace(RULE_LINE, "")})
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        self.assertIn("- (a) 差は、写し（`copy_sync_check.SHARED`）の中身の置き換えと、下の決まった形だけ: 写し なし\n", out)
        # 決まった形が無ければ、 記録は前の形のまま
        rc, out, err = self.w.sync()
        self.assertEqual(rc, 0, err)
        self.assertNotIn("決まった形", out)

    def test_other_forms_still_fall_back(self) -> None:
        # 決まった 3 つの形から 1 字でも外れたら、 今までどおり今の門へ戻す（#611）
        drop = SETTINGS_TEXT.replace(RULE_LINE, "")
        other = '      "Bash(git status:*)",\n'
        cases = (
            # (1) 組の前の物が head に無い・中身が正本と違う・正本の main に無い・組の後ろでない写しを足す
            ("no-front", {GUARD: None}, True, {MAIN_PY: "m1\n"},
             f"(a) 組の写し `{MAIN_PY}` を足すのに、組の前の物 `{GUARD}` が head に普通のファイルでありません"),
            ("other-bytes", {}, True, {MAIN_PY: "m2\n"}, f"(b) 写し `{MAIN_PY}` の中身が、正本の固定の印の commit"),
            ("not-in-canon", {}, False, {MAIN_PY: "m1\n"}, f"(b) 写し `{MAIN_PY}` が、正本の固定の印の commit"),
            ("link", {}, True, {MAIN_PY: Link("m1")}, f"(a) 組の写し `{MAIN_PY}` を足す差が、普通のファイルを足す差では"),
            # (2) やめた写しを消さずに変える・.ci-copy-allow にあるやめた写しを消す・やめた写しでない写しを消す
            ("retired-edit", {}, False, {GUARD_TEST: "x\n"}, f"(a) やめた写し `{GUARD_TEST}` の差が、普通のファイルを消す差では"),
            ("retired-allowed", {".ci-copy-allow": f"{GUARD_TEST}  # 理由\n"}, False, {GUARD_TEST: None},
             f"(c) やめた写しの道 `{GUARD_TEST}` が、この Repository の `.ci-copy-allow` にあります"),
            ("shared-delete", {}, False, {TOOL: None}, f"(a) `{TOOL}` の差が、普通のファイルの中身の置き換えでは"),
            # (3) ほかの行も変える・ほかの許可の行を外す・行を足す・決まった行を一覧の終わりの形（`,` 無し）で外す・
            # 拒否の一覧から外す・やめた写しを .ci-copy-allow に書いたのに外す・設定を足す・読めない JSON
            ("rule-and-more", {SETTINGS: SETTINGS_TEXT}, False,
             {SETTINGS: drop.replace('"deny": []', '"deny": ["x"]')}, "(a) `.claude/settings.json` の差が、決まった許可の行を外すだけでは"),
            ("other-rule", {SETTINGS: SETTINGS_TEXT}, False, {SETTINGS: SETTINGS_TEXT.replace(other, "")},
             "(a) `.claude/settings.json` から外した行が、やめた写しを確認なしに流す決まった許可の行ではありません"),
            ("add-line", {SETTINGS: drop}, False, {SETTINGS: SETTINGS_TEXT},
             "(a) `.claude/settings.json` の差が、決まった許可の行を外すだけでは"),
            # 一覧の最後の要素の形（#617）でも、 ほかの行が変わる・前の行の `,` を残す・ほかの行を外すと外れる
            ("last-and-more", {SETTINGS: LAST_TEXT}, False, {SETTINGS: drop.replace('"deny": []', '"deny":  []')},
             "(a) `.claude/settings.json` の差が、決まった許可の行を外すだけでは"),
            ("last-keeps-comma", {SETTINGS: LAST_TEXT}, False,
             {SETTINGS: drop.replace('"Bash(gh auth status)"\n', '"Bash(gh auth status)",\n')},
             "(a) `.claude/settings.json` を JSON として読めません"),
            ("last-other", {SETTINGS: LAST_TEXT.replace(f'"{RULE}"\n', '"Bash(x:*)"\n')}, False, {SETTINGS: drop},
             "(a) `.claude/settings.json` の差が、決まった許可の行を外すだけでは"),
            ("deny", {SETTINGS: drop.replace('"deny": []', f'"deny": [\n{RULE_LINE}      "y"\n    ]')}, False,
             {SETTINGS: drop.replace('"deny": []', '"deny": [\n      "y"\n    ]')},
             "(a) `.claude/settings.json` の差が、許可の一覧から決まった行を除いただけの中身ではありません"),
            ("rule-allowed", {SETTINGS: SETTINGS_TEXT, ".ci-copy-allow": f"{GUARD_TEST}  # 理由\n"}, False,
             {SETTINGS: drop}, "(a) `.claude/settings.json` から外した行が、やめた写しを確認なしに流す決まった許可の行では"),
            ("settings-new", {}, False, {SETTINGS: SETTINGS_TEXT}, "(a) `.claude/settings.json` の差が、普通のファイルの中身の置き換えでは"),
            ("settings-bad", {SETTINGS: SETTINGS_TEXT}, False, {SETTINGS: "{\n"}, "(a) `.claude/settings.json` を JSON として読めません"),
        )
        for name, main_files, canon_has, files, word in cases:
            with self.subTest(name=name):
                w = self.world(f"f-{name}", main_files=main_files)
                if canon_has:
                    w.advance_canon({MAIN_PY: "m1\n"}, "ガードの主の script を足す (#30)")
                w.change(files)
                self.assertMiss(w.sync(), word)
        # 足した組の写しの mode が正本と違う
        w = self.world("f-mode")
        w.advance_canon({MAIN_PY: "m1\n"}, "ガードの主の script を足す (#30)")
        w.change({MAIN_PY: "m1\n"})
        (w.wt / MAIN_PY).chmod(0o755)
        w.change({})
        self.assertMiss(w.sync(), f"(b) 足した組の写し `{MAIN_PY}` の mode が、正本の固定の印の commit")
        # 足した組の写しの出どころの正本の commit に、 Pull Request の番号が無い
        w = self.world("f-bare")
        w.advance_canon({MAIN_PY: "m1\n"}, "番号の無い commit")
        w.change({MAIN_PY: "m1\n"})
        self.assertMiss(w.sync(), f"(d) 写し `{MAIN_PY}` の中身を変えた正本の commit")

    def test_the_guard_kinds_are_the_kinds_of_the_sync_tool(self) -> None:
        # ガードの写しの種類は、 写しの同期の道具の種類の名前と道の先頭で決める（名前がずれると、 ガードの写しを見落とす）
        S = G._sync_tools()
        kinds = dict(S.KINDS)
        self.assertEqual({k: kinds.get(k) for k in G.GUARD_KINDS},
                         {"ガード": ".claude/hooks/", "ガードの回帰テスト": GUARD_TEST})
        self.assertEqual(S.GUARD_TEST, GUARD_TEST)
        self.assertTrue({GUARD, COPY, TOOL, ABSENT} <= set(S.SHARED))
        # ガードの回帰テストは、 やめた写し（写しの同期で消す。 足す・消す差は照らしから外れる。 #604）
        self.assertIn(GUARD_TEST, S.RETIRED)
        self.assertNotIn(GUARD_TEST, S.SHARED)

    def test_a_copy_whose_origin_cannot_be_traced_falls_back(self) -> None:
        # 前の写しの中身が正本の main のその道の履歴に無い写し（手で直した写し・ほかの道の中身）を置き換えるのは、 正本の門で
        # 判断されていない中身を捨てるので外れる（#412 の Reviewer B の MAJOR-1）
        for name, files, change, rel in (("guard", {GUARD: "手で足した守り\n"}, {GUARD: "g2\n"}, GUARD),
                                         ("bundle", {TOOL: "手で直した据え付け\n"}, {TOOL: "t1\n"}, TOOL),
                                         ("elsewhere", {GUARD: "v1\n"}, {GUARD: "g2\n"}, GUARD)):
            with self.subTest(name=name):
                w = self.world(f"d-{name}", main_files=files)
                w.change(change)
                self.assertMiss(w.sync(), f"(d) 写し `{rel}` の前の中身が、正本の固定の印の commit までのこの道の履歴に無く、出どころを辿れません")
        # 題に番号の無い正本の commit を挟む
        w = self.world("d-bare")
        bare = w.advance_canon({TOOL: "t2\n"}, "番号の無い直し")
        w.advance_canon({TOOL: "t3\n"}, "据え付けの道具を直す (#14)")
        w.change({TOOL: "t3\n"})
        self.assertMiss(w.sync(), f"(d) 写し `{TOOL}` の中身を変えた正本の commit `{bare[:12]}` の題に Pull Request の番号が無く")
        # 題の番号の Pull Request が、 その commit で merge された物でない
        for name, pr in (("other-commit", {"state": "MERGED", "mergeCommit": {"oid": "f" * 40}}),
                         ("closed", {"state": "CLOSED", "mergeCommit": None})):
            with self.subTest(name=name):
                w = self.world(f"d-{name}")
                c14 = w.advance_canon({TOOL: "t3\n"}, "据え付けの道具を直す (#14)")
                w.db["canon_prs"]["14"].update(pr)
                w.change({TOOL: "t3\n"})
                self.assertMiss(w.sync(), f"(d) 正本の commit `{c14[:12]}` の題の Pull Request `MirumeAI/.github#14` が、"
                                          "その commit で merge された")
        # gh で読めないときは、 照らせないまま省かない（流し直すか、 今の門へ）
        w = self.world("d-unread")
        w.advance_canon({TOOL: "t3\n"}, "据え付けの道具を直す (#14)")
        del w.db["canon_prs"]["14"]
        w.change({TOOL: "t3\n"})
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("gh で正本の Pull Request `MirumeAI/.github#14` を読めません", err)
        self.assertIn("読めないままなら、人の判断を省かず、今の門〔`gate --record`〕へ戻してください", err)

    def test_gate_comments_count_only_from_members(self) -> None:
        # 「門の記録あり」は、 owner・member・collaborator が書いたコメントだけ。 ほかは辿った跡にとどめる。 どちらも省く
        # 条件ではない（#412 の Reviewer B の MINOR-2）
        for who, text in (("OWNER", "（merge 済み。門の記録あり）"), ("COLLABORATOR", "（merge 済み。門の記録あり）"),
                          ("CONTRIBUTOR", "（merge 済み。門の記録の形のコメントは、owner・member・collaborator でない人の"
                                          "物だけで、辿った跡にとどめる）"),
                          ("NONE", "（merge 済み。門の記録の形のコメントは、owner・member・collaborator でない人の物だけで、"
                                   "辿った跡にとどめる）")):
            with self.subTest(who=who):
                w = self.world(f"who-{who}")
                for c in w.db["canon_prs"]["12"]["comments"]:
                    c["authorAssociation"] = who
                rc, out, err = w.sync()
                self.assertEqual(rc, 0, err)
                self.assertIn(f"  - `{COPY}`: `MirumeAI/.github#12`{text}\n", out)

    def test_replace_refs_do_not_fool_the_check(self) -> None:
        # 手元の置き換えの ref（`git replace`）で、 写しの中身や head の木をすり替えても照らしは外れる（#412 の Reviewer B の
        # MINOR-1）
        w = self.world("replace-blob")
        h = w.change({COPY: "悪い中身\n"})
        bad = git("rev-parse", f"{h}:{COPY}", cwd=w.wt)
        good = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=b"v2\n", cwd=w.wt, capture_output=True,
                              check=True, env=dict(os.environ, **GIT_ENV)).stdout.decode().strip()
        git("replace", bad, good, cwd=w.wt)
        self.assertMiss(w.sync(), f"(b) 写し `{COPY}` の中身が、正本の固定の印の commit")
        w = self.world("replace-commit")
        clean = w.head
        h = w.change({"src/app.py": "x = 666\n"})
        git("replace", h, clean, cwd=w.wt)
        self.assertMiss(w.sync(), "(a) 写しのほかの差が 1 個あります（`src/app.py`）")

    def test_the_tools_must_be_the_canonical_main(self) -> None:
        w = self.world("tool")
        w.advance_canon({"scripts/ci/copy_sync_check.py": "# 別の道具\n"}, "写しの一覧を変える (#15)")
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("照らしの道具（`scripts/ci/copy_sync_check.py`）が正本の main と違います", err)
        self.assertIn("照らせないまま人の判断を省きません", err)
        # 今の正本の main の commit が、 道具の置き場の clone に無い（fetch もできない）
        w = self.world("missing")
        w.canon = w.db["canonical"] = "f" * 40
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("この道具の置き場の clone にありません", err)
        self.assertIn("照らせないまま人の判断を省きません", err)

    def test_sync_takes_the_place_of_the_record(self) -> None:
        w = self.w
        both = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--sync", "--record", w.file("{}", ".json"))
        self.assertEqual(both[0], 2, both[2])
        self.assertEqual(w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv())[0], 2)
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.file("{}", ".json"),
                             "--skipped-reason", "x")
        self.assertEqual(rc, 2, err)
        self.assertIn("--sync のときだけ", err)
        # 飛ばした試験は、 理由を確かめて --skipped-reason に書く
        rc, out, err = w.sync(rv=w.rv(skipped=2))
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("理由を確かめて、--skipped-reason に書いてください", err)
        rc, out, err = w.sync("--skipped-reason", "GPU の無い機体で飛ばす 2 件", rv=w.rv(skipped=2))
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- Required Verification: {w.line(w.head, skipped=2)}\n{ALL_MUTATIONS}\n"
                      "- 飛ばした試験 2 件の理由（Agent が確かめた）: GPU の無い機体で飛ばす 2 件\n", out)
        self.assertEqual(w.sync("--skipped-reason", "x")[0], 2, "0 件なのに理由がある")
        rc, out, err = w.sync("--skipped-reason", "Human Adjudication: x", rv=w.rv(skipped=1))
        self.assertEqual(rc, 2, err)
        self.assertIn("印の言葉", err)

    def test_a_customer_repository_name_is_not_shown(self) -> None:
        w = self.world("cust", repo=SECRET, wt_name=f"{SECRET}-wt")
        self.assertEqual(w.sync()[0], 2, "顧客 Repository は --out が要る")
        target = w.base / "gate.md"
        rc, out, err = w.sync("--out", target)
        self.assertEqual(rc, 0, err)
        self.assertNotIn(SECRET, out + err)
        self.assertIn(SECRET, target.read_text(encoding="utf-8"))
        self.assertIn("省く（写しの同期・道具の照らし）", target.read_text(encoding="utf-8"))
        # 投稿と merge の命令は、 名前を含まない形で画面に出す（作業ツリーの道に名前が入るので cd の無い形。 #690）
        self.assertFalse(Path(f"{target}.merge").exists())
        cmd = err.strip().splitlines()[-1]
        self.assertTrue(cmd.startswith(HERE_MAIN), cmd)
        self.assertTrue(cmd.endswith(f"gh pr merge 7 --squash --match-head-commit {w.head} > /dev/null 2>&1"), cmd)
        # 写しの同期の道具の作業ツリー（状態の置き場の別名の道）なら、 作業ツリーに cd する形
        a = self.world("alias", repo=SECRET, wt_name="c1")
        rc, out, err = a.sync("--out", a.base / "gate.md")
        self.assertEqual(rc, 0, err)
        self.assertNotIn(SECRET, out + err)
        self.assertTrue(err.strip().splitlines()[-1].startswith(
            f"cd {shlex.quote(git('rev-parse', '--show-toplevel', cwd=a.wt))} && {HERE_MAIN}"), err)
        # 外れたときも、 名前を含みうる道は出さず、 数だけを出す
        w.change({f"config/{SECRET}.json": "{}\n"})
        rc, out, err = w.sync("--out", w.base / "o.md")
        self.assertEqual(rc, 1, err)
        self.assertIn("(a) 写しのほかの差が 1 個あります。", err)
        self.assertNotIn(SECRET, out + err)
        self.assertNotIn("alpha", out + err)



# ---------------------------------------------------------------- 取り込みだけの head の変化と正本の進み（#455）
def take_main(w: World, files: dict, name: str, merge: bool = True, message: "str | None" = None) -> "tuple[str, str]":
    """別の clone から origin の main に `files` を足して進め（値が None なら消す。 commit の題は `message`。 既定は番号の無い
    題で、 直 push の形）、 作業 Branch に main を merge で取り込む（`merge` が False なら取り込まない）。 Pull Request の head・
    基準を新しくし、 (前の head, 新しい head) を返す。"""
    other = w.base / name
    git("clone", "-q", "-b", "main", w.origin, other)
    put(other, files, message or f"main {name}")
    git("push", "-q", "origin", "HEAD:main", cwd=other)
    git("fetch", "-q", "origin", cwd=w.wt)
    w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
    prev = w.head
    if merge:
        git("merge", "-q", "--no-edit", "origin/main", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
    return prev, w.head


#: この試験の置き場の門の記録の道具の中身（正本の main の物と同じかの照らし。 #460 の Reviewer B の B-1）
GATE_BYTES = (HERE / "gate_record.py").read_bytes()


def real_canon(w: World, gate: bytes = GATE_BYTES) -> str:
    """正本の clone を、 門の記録の道具（既定はこの試験の置き場の物と同じ中身）を持つ一時の Repository にし、 検査の記録の行と
    今の正本の main をその commit にする。"""
    w.canon_root = w.base / "canonical"
    git("init", "-q", w.canon_root)
    w.canon = put(w.canon_root, {G.GATE_TOOL: gate}, "初め")
    w.db["canonical"] = w.canon
    return w.canon


def seen(head: str) -> list:
    return [{"name": "1 回目", "head": head, "a": ok(), "b": ok()}]


def approve(words: str, author: bool = True) -> dict:
    return {"applies": True, "reason": "門の道具を変える（守りの境）。",
            "readings": {"author": author, "a": True, "b": True},
            "adjudication": {"words": words, "at": "2026-12-11 23:30（チャット）"}}


def gate_comment(head: str, sync: bool = False, who: str = "MEMBER", minimized: bool = False) -> dict:
    """門の記録のコメント（`cmd_gate`・`sync_record` が作る頭の形。 gh の `pr view --json comments` の項の形）。"""
    title = G.SYNC_GATE_TITLE if sync else f"{G.GATE_HEADING}（AUTO MERGE Gate）"
    return {"body": f"{title}\n\n- merge する head: `{head}`（基準 origin/main `{'1' * 12}` を含む）\n- Required Verification: 略\n",
            "authorAssociation": who, "isMinimized": minimized}


def merged_head(number: int) -> str:
    """取り込んだ Pull Request の merge した head（試験の中の決まった値）。"""
    return hashlib.sha1(f"head-{number}".encode()).hexdigest()


def landed(w: World, number: int, commit: str, sync: bool = False, **over) -> dict:
    """main の `commit` を、 この Repository の Pull Request `number` の Squash and merge の commit として gh の代わりに置く
    （merge した head を名指しした門の記録のコメントつき。 `over` で項を差し替える）。"""
    head = merged_head(number)
    pr = {"state": "MERGED", "mergeCommit": {"oid": commit}, "headRefOid": head,
          "comments": [{"body": "引き継ぎ（Agent の記録）", "authorAssociation": "MEMBER", "isMinimized": False},
                       gate_comment(head, sync)], **over}
    w.db.setdefault("repo_prs", {}).setdefault(w.slug, {})[str(number)] = pr
    return pr


def land(w: World, files: dict, number: int, name: str, sync: bool = False, **over) -> str:
    """main に、 Pull Request `number` の Squash and merge の commit（題の終わりに `(#番号)`）で `files` を入れ（取り込まない）、
    門を通った Pull Request として gh の代わりに置く。 main の commit を返す。"""
    take_main(w, files, name, merge=False, message=f"守りを直す {name} (#{number})")
    landed(w, number, w.base_sha, sync, **over)
    return w.base_sha


def merge_main(w: World) -> "tuple[str, str]":
    """作業 Branch に main を merge で取り込む。 (前の head, 新しい head) を返す。"""
    prev = w.head
    git("merge", "-q", "--no-edit", "origin/main", cwd=w.wt)
    w.head = git("rev-parse", "HEAD", cwd=w.wt)
    w.pr()["headRefOid"] = w.head
    return prev, w.head


class InheritTest(Base):
    """取り込みだけで head が変わったとき、 照らしが全部通ったときだけ、 前の head の Reviewer の結果と人の判断を引き継ぐ
    （#455。 development-docs#1053 の利用者の決定 a）。 条件ごとに、 満たす形と外れる形。"""

    def setUp(self) -> None:
        super().setUp()
        real_canon(self.w)

    def gate_for(self, prev: str, words: "str | None" = None, **kw) -> "tuple[int, str, str]":
        over = {"rounds": kw.pop("rounds", seen(prev))}
        if words is not None:
            over["human_required"] = approve(words)
        return self.w.gate(**over, **kw)

    def assertInheritMiss(self, got, word: str) -> None:
        self.assertStops(got, word)
        rc, out, err = got
        self.assertIn("取り込みだけの head の変化の照らしが通りません（#455）", err)
        self.assertIn("引き継がず、今の門のままです", err)
        self.assertNotIn("gh pr merge", err)

    def test_a_merge_of_main_only_carries_over_the_reviewers_and_the_human_judgment(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        rc, out, err = self.gate_for(prev, f"PR #7（head {prev[:12]}）の merge を承認します")
        self.assertEqual(rc, 0, err)
        side = git("rev-parse", "HEAD^2", cwd=self.w.wt)
        for line in ("### 取り込みだけの head の変化の引き継ぎ（#455。道具が照らした）\n",
                     f"- 前に確かめた head: `{prev}` → merge する head: `{h}`（main の取り込みの merge。"
                     f"main 側の親 `{side[:12]}`）\n",
                     "- 引き継いだもの: Reviewer A の結果・Reviewer B の結果・人の判断（前に確かめた head の物）\n",
                     "- (1) 足された commit は main の取り込みの merge 1 つだけで、Pull Request 側の親は前に確かめた head\n",
                     "- (2) `git show --cc` は空（解いた衝突は 0）。取り込みで足された差は、取り込んだ main の差と同じ\n",
                     "- (3) 取り込んだ main の差のファイル（1 個）は、Pull Request の差のファイル（1 個）と交わらない\n",
                     "- (4) 取り込んだ main の差に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）は無い\n",
                     "- (5) merge する head で Required Verification が PASS（上の記録の行）\n",
                     "- 門の記録の道具（`scripts/ci/gate_record.py`）は、今の正本の main の物と同じ\n",
                     f"人の判断（人の言葉のまま）: 「PR #7（head {prev[:12]}）の merge を承認します」（2026-12-11 23:30（チャット））。"
                     f"言葉が名指しした Pull Request #7 と head `{prev[:12]}` のうち、head は前に確かめた head で、merge する head "
                     f"`{h}` は、それに main を取り込んだだけ（上の取り込みだけの head の変化の照らしをすべて満たす）。"
                     "人の判断を引き継ぐ。\n",
                     "人の判断が要る変更の読み・守りの境のファイル・取り込みだけの head の変化の引き継ぎ）は満たす。"):
            self.assertIn(line, out)
        # merge の命令は、 新しい head を固定する
        cmd = err.strip().splitlines()[-1]
        self.assertTrue(cmd.endswith(f"gh pr merge 7 -R {self.w.slug} --squash --match-head-commit {h}"), cmd)
        self.assertIn(f'[ "$(gh api repos/{self.w.slug}/commits/main --jq .sha)" = "{self.w.base_sha}" ]', cmd)

    def test_only_what_saw_the_previous_head_is_carried_over(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        # Reviewer だけ前の head（人の判断は要らない）
        rc, out, err = self.gate_for(prev)
        self.assertEqual(rc, 0, err)
        self.assertIn("- 引き継いだもの: Reviewer A の結果・Reviewer B の結果（前に確かめた head の物）\n", out)
        # Reviewer は新しい head を確かめ直し、 人の判断だけ前の head
        rc, out, err = self.gate_for(prev, f"PR #7（head {prev[:12]}）の merge を承認します", rounds=seen(h))
        self.assertEqual(rc, 0, err)
        self.assertIn("- 引き継いだもの: 人の判断（前に確かめた head の物）\n", out)
        # 全部が新しい head を見たなら、 引き継ぎの節は無い（今までと同じ）
        rc, out, err = self.gate_for(h, f"PR #7（head {h[:12]}）の merge を承認します", rounds=seen(h))
        self.assertEqual(rc, 0, err)
        self.assertNotIn("引き継ぎ", out)
        self.assertIn("は、merge する head と同じ（判断の後に head は変わっていない）。", out)

    def test_1_commits_other_than_one_merge_of_main(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        # 取り込みの後に commit を足した（親が 1 つ）
        self.w.head = self.w.commit("c.txt", "1\n")
        self.w.pr()["headRefOid"] = self.w.head
        self.assertStops(self.gate_for(prev), "Reviewer A の最後の結果が、merge する head を見ていません")
        self.assertStops(self.gate_for(self.w.head, f"PR #7（head {prev[:12]}）の merge を承認します",
                                       rounds=seen(self.w.head)), "merge する head と違います")

    def test_1_two_merges_of_main_are_not_carried_over(self) -> None:
        prev, _ = take_main(self.w, {"m.txt": "x\n"}, "main1")
        take_main(self.w, {"n.txt": "x\n"}, "main2")
        self.assertStops(self.gate_for(prev), "Reviewer A の最後の結果が、merge する head を見ていません")
        self.assertStops(self.gate_for(self.w.head, f"PR #7（head {prev[:12]}）の merge を承認します",
                                       rounds=seen(self.w.head)), "merge する head と違います")

    def test_1_a_merge_whose_pull_request_side_is_not_the_previous_head(self) -> None:
        # Reviewer が見たのは 1 つ前の commit（first）。 merge の 1 つ目の親は head
        take_main(self.w, {"m.txt": "x\n"}, "main1")
        self.assertStops(self.gate_for(self.w.first), "Reviewer A の最後の結果が、merge する head を見ていません")
        # main を 1 つ目の親にした merge（main の側から Pull Request を取り込んだ形）
        w = self.w
        take_main(w, {"n.txt": "x\n"}, "main2", merge=False)
        prev = w.head
        git("switch", "-q", "--detach", "origin/main", cwd=w.wt)
        git("merge", "-q", "--no-ff", "--no-edit", prev, cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        main_parent = git("rev-parse", "HEAD^1", cwd=w.wt)
        self.assertEqual(git("rev-parse", "HEAD^2", cwd=w.wt), prev)
        self.assertStops(self.gate_for(prev), "Reviewer A の最後の結果が、merge する head を見ていません")
        # 1 つ目の親（main の commit）を前の head として渡しても、 2 つ目の親が main でないので外れる
        self.assertInheritMiss(self.gate_for(main_parent),
                               "(1) merge commit の 2 つ目の親が、前に確かめた head を含まない main の commit ではありません")

    def test_1_a_merge_of_something_other_than_main(self) -> None:
        w = self.w
        git("switch", "-q", "-c", "side", w.base_sha, cwd=w.wt)
        put(w.wt, {"s.txt": "1\n"}, "side")
        git("switch", "-q", "feature/7-x", cwd=w.wt)
        prev = w.head
        git("merge", "-q", "--no-edit", "side", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertInheritMiss(self.gate_for(prev), "(1) merge commit の 2 つ目の親が、前に確かめた head を含まない main の commit ではありません")

    def test_2_a_resolved_conflict(self) -> None:
        w = self.w
        take_main(w, {"b.txt": "main\n"}, "main1", merge=False)
        prev = w.head
        r = subprocess.run(["git", "merge", "-q", "--no-edit", "origin/main"], cwd=w.wt, capture_output=True,
                           env=dict(os.environ, **GIT_ENV))
        self.assertNotEqual(r.returncode, 0, "衝突する")
        put(w.wt, {"b.txt": "2\nmain\n"}, "衝突を解く")
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertEqual(len(git("rev-list", "--parents", "-n", "1", w.head, cwd=w.wt).split()), 3)
        self.assertInheritMiss(self.gate_for(prev), "(2) `git show --cc` が空ではありません")

    def test_2_an_extra_change_in_the_merge(self) -> None:
        w = self.w
        take_main(w, {"m.txt": "x\n"}, "main1", merge=False)
        prev = w.head
        git("merge", "-q", "--no-commit", "origin/main", cwd=w.wt)
        put(w.wt, {"extra.txt": "evil\n"}, "取り込みに直しを混ぜる")
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertInheritMiss(self.gate_for(prev), "(2) `git show --cc` が空ではありません")

    def drop(self, path: str) -> str:
        """main を取り込み、 片方の親の中身を選んで `path` の変更を捨てた merge にする（`--cc` に出ない）。 前の head を返す。"""
        w = self.w
        take_main(w, {"m.txt": "x\n"}, "main1", merge=False)
        prev = w.head
        git("merge", "-q", "--no-commit", "origin/main", cwd=w.wt)
        git("rm", "-q", "-f", path, cwd=w.wt)
        git("commit", "-q", "--no-edit", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertEqual(git("show", "--cc", "--format=", w.head, cwd=w.wt), "")
        return prev

    def test_2_a_merge_that_drops_the_change_of_the_pull_request(self) -> None:
        # Pull Request の変更（b.txt を足した）を、 取り込みで捨てた
        self.assertInheritMiss(self.gate_for(self.drop("b.txt")),
                               "(2) 取り込みで足された差が、取り込んだ main の差と同じではありません")

    def test_2_a_merge_that_drops_the_change_of_main(self) -> None:
        # main の変更（m.txt を足した）を、 取り込みで捨てた。 捨てた道は、 Pull Request の差（取り込んだ main から head）にも
        # 出るので、 (3) で外れる
        self.assertInheritMiss(self.gate_for(self.drop("m.txt")), "(3) 取り込んだ main の差のファイルが、Pull Request の差の"
                                                                  "ファイルと 1 個交わります（`m.txt`）")

    def test_3_files_of_main_that_the_pull_request_also_changes(self) -> None:
        w = self.w
        # Pull Request と main が同じファイルの別の所を変える（衝突しない）
        lines = "".join(f"{i}\n" for i in range(20))
        take_main(w, {"big.txt": lines}, "main0")
        w.head = put(w.wt, {"big.txt": "first\n" + lines[2:]}, "Pull Request の直し")
        w.pr()["headRefOid"] = w.head
        prev, h = take_main(w, {"big.txt": lines[:-3] + "last\n"}, "main1")
        self.assertEqual(git("show", "--cc", "--format=", h, cwd=w.wt), "")
        self.assertInheritMiss(self.gate_for(prev), "(3) 取り込んだ main の差のファイルが、Pull Request の差のファイルと 1 個交わります（`big.txt`）")

    def test_3_names_that_differ_only_in_case(self) -> None:
        prev, _ = take_main(self.w, {"B.TXT": "x\n"}, "main1")
        self.assertInheritMiss(self.gate_for(prev), "(3) 取り込んだ main の差のファイルが、Pull Request の差のファイルと 1 個交わります")

    def test_4_guard_boundary_files_in_main(self) -> None:
        # 守りの境のファイルを、 門を通った Pull Request の Squash and merge でない commit（題に番号の無い直 push）で取り込んだ。
        # 門を通った Pull Request から取り込んだときは引き継ぐ（#496。 GuardImportTest）
        prev, _ = take_main(self.w, {".claude/hooks/guard-main.sh": "g\n", "m.txt": "x\n"}, "main1")
        got = self.gate_for(prev)
        self.assertInheritMiss(got, "(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります"
                                    "（`.claude/hooks/guard-main.sh`）。そのときに引き継ぐには、守りの境のファイルを変えた main の"
                                    " commit が、どれも門を通った Pull Request の Squash and merge の commit であることが要りますが、")
        self.assertIn("の題に Pull Request の番号が無く、門を通ったかを辿れません（merge commit でない直 push など）（#496）", got[2])

    def test_4_the_boundary_list(self) -> None:
        for path in (".claude/hooks/guard-main.sh", ".claude/settings.json", ".claude/settings.local.json",
                     ".claude/agents/mirumeai-reviewer-a.md", ".claude/scripts/install-user-hooks.py",
                     "scripts/ci/test_install_user_hooks.py", "scripts/ci/test_guard_main.sh", "scripts/ci/basic_checks.py",
                     "scripts/ci/customer_isolation_check.py", ".ci-copy-allow", ".github/workflows/basic-checks.yml",
                     "dev/make_venvs.py", "deploy/bundle/install_set.py", "deploy/bundle/test_install_set.py",
                     "templates/customer-project/.github/workflows/basic-checks.yml", "customer-profile.yaml",
                     "Scripts/CI/Basic_Checks.py", ".Claude/Hooks/x.sh", "sub/.claude/settings.json",
                     # 守りの検査の対象外と許しの一覧と、 scripts/ci の外の守りの検査の試験（#460 の Reviewer A の MAJOR-1・B の B-2）
                     ".ci-ignore", ".ci-leak-allow", ".ci-imports-allow", ".ci-copy-allow", ".CI-Ignore", "sub/.ci-ignore",
                     ".ci-new-allow", "tests/ci/test_customer_codes.py", "tests/ci/__init__.py", "Tests/CI/x.py",
                     "core/tests/ci/test_x.py",
                     # dir の名前そのもの（そこに置く symlink や submodule。 #460 の Reviewer B の B-6）
                     ".claude", ".github", "scripts/ci", "tests/ci", "dev", "deploy/bundle", "sub/.Claude", "core/tests/ci"):
            with self.subTest(path=path):
                self.assertTrue(G.guard_boundary(path))
        for path in ("src/app.py", "docs/readme.md", "scripts/tool.py", "a/scripts/cix/b.py", "development/x.md",
                     "my.claude/x", "CLAUDE.md", "README.md", "my.ci-ignore", "ci-ignore", "tests/cix/a.py",
                     "tests/unit/test_ci.py", "tests/test_ci.py", "scripts", "tests", "deploy", "scripts/cix", "my.claude",
                     "development", "tests/ci.py"):
            with self.subTest(path=path):
                self.assertFalse(G.guard_boundary(path))

    def test_5_the_new_head_needs_its_own_required_verification(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        self.assertStops(self.gate_for(prev, rv=self.w.rv(head=prev, base=self.w.base_sha)),
                         "記録の行の head が今の head と違います")

    def test_words_naming_both_heads_or_another_head(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        self.assertStops(self.gate_for(prev, f"PR #7（head {prev[:12]} と {h[:12]}）の merge を承認します"),
                         "両方を名指し")
        # 短い head は a〜f を必ず含め、 前の head の先頭とも違う物にする（道具は数字だけの短い並びを日付と見て数えないので、
        # `h[:8]` が数字だけだと門が止まらない。 #460 の Reviewer B の B-5）
        short = next(c for c in "abcdef" if c != prev[0]) + h[1:8]
        self.assertStops(self.gate_for(prev, f"PR #7（head {prev[:12]}・{short}）の merge を承認します"),
                         "先頭と違う短い head")
        self.assertStops(self.gate_for(prev, f"PR #7（head {self.w.first[:12]}）の merge を承認します"),
                         "merge する head と違います")

    def test_judgment_naming_the_previous_head_is_checked_too(self) -> None:
        # Reviewer は新しい head を見たが、 人の判断の head の後の取り込みが照らしを通らない
        prev, h = take_main(self.w, {".github/workflows/x.yml": "on: push\n"}, "main1")
        self.assertInheritMiss(self.gate_for(prev, f"PR #7（head {prev[:12]}）の merge を承認します", rounds=seen(h)),
                               "人の判断が、merge する head の前の head の物です")

    def test_4_guard_boundary_lists_and_core_ci_tests_in_main(self) -> None:
        for name, path in (("leak", ".ci-leak-allow"), ("ignore", ".ci-ignore"), ("tests", "tests/ci/test_x.py")):
            with self.subTest(path=path):
                self.w = World(self.w.base / f"w-{name}")
                real_canon(self.w)
                prev, _ = take_main(self.w, {path: "x\n"}, "main1")
                self.assertInheritMiss(self.gate_for(prev), f"(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります（`{path}`）")

    def test_4_a_symlink_named_as_a_guard_dir_in_main(self) -> None:
        # main が、 守りの境の dir の名前そのもの（`tests/ci`）に symlink を置いた（#460 の Reviewer B の B-6）
        w = self.w
        other = w.base / "symlink"
        git("clone", "-q", "-b", "main", w.origin, other)
        (other / "tests").mkdir()
        (other / "tests" / "ci").symlink_to("../elsewhere")
        git("add", "tests/ci", cwd=other)
        git("commit", "-q", "-m", "symlink", cwd=other)
        self.assertEqual(git("ls-tree", "HEAD", "tests/ci", cwd=other).split()[0], "120000")
        git("push", "-q", "origin", "HEAD:main", cwd=other)
        git("fetch", "-q", "origin", cwd=w.wt)
        w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
        prev = w.head
        git("merge", "-q", "--no-edit", "origin/main", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertInheritMiss(self.gate_for(prev), "(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります（`tests/ci`）")

    def test_1_a_main_side_that_already_has_the_previous_head(self) -> None:
        # main が前の head を取り込んだ後に、 Pull Request が main を取り込んだ（2 つ目の親が前の head を含む）
        w = self.w
        git("push", "-q", "origin", "HEAD:refs/heads/feature/7-x", cwd=w.wt)
        other = w.base / "main-has-prev"
        git("clone", "-q", "-b", "main", w.origin, other)
        git("fetch", "-q", "origin", "feature/7-x", cwd=other)
        git("merge", "-q", "--no-ff", "--no-edit", "FETCH_HEAD", cwd=other)
        put(other, {"m.txt": "x\n"}, "main")
        git("push", "-q", "origin", "HEAD:main", cwd=other)
        git("fetch", "-q", "origin", cwd=w.wt)
        w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
        prev = w.head
        git("merge", "-q", "--no-ff", "--no-edit", "origin/main", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertEqual(git("rev-parse", "HEAD^1", cwd=w.wt), prev)
        self.assertInheritMiss(self.gate_for(prev),
                               "(1) merge commit の 2 つ目の親が、前に確かめた head を含まない main の commit ではありません")

    def test_1_two_merge_bases(self) -> None:
        # criss-cross: Pull Request が main を取り込み、 main も Pull Request の前の commit を取り込んだ後に、 もう一度取り込む
        w = self.w
        a1 = w.head
        git("push", "-q", "origin", "HEAD:refs/heads/feature/7-x", cwd=w.wt)
        take_main(w, {"m.txt": "x\n"}, "main1")                  # Pull Request 側: A2 = merge(A1, B1)
        prev = w.head
        other = w.base / "criss"
        git("clone", "-q", "-b", "main", w.origin, other)        # main 側: B2 = merge(B1, A1)、 B3
        git("fetch", "-q", "origin", "feature/7-x", cwd=other)
        self.assertEqual(git("rev-parse", "FETCH_HEAD", cwd=other), a1)
        git("merge", "-q", "--no-ff", "--no-edit", "FETCH_HEAD", cwd=other)
        put(other, {"n.txt": "x\n"}, "main2")
        git("push", "-q", "origin", "HEAD:main", cwd=other)
        git("fetch", "-q", "origin", cwd=w.wt)
        w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
        git("merge", "-q", "--no-edit", "origin/main", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertEqual(len(git("merge-base", "--all", prev, "HEAD^2", cwd=w.wt).split()), 2)
        self.assertInheritMiss(self.gate_for(prev), "(1) 前に確かめた head と取り込んだ main の分かれ目が 1 つではありません")

    def test_3_names_that_differ_only_in_normalization(self) -> None:
        w = self.w
        w.head = w.commit("caf\u00e9.txt", "pr\n")                 # NFC の名前
        w.pr()["headRefOid"] = w.head
        prev, _ = take_main(w, {"cafe\u0301.txt": "x\n"}, "main1")  # 同じに見える NFD の名前
        self.assertInheritMiss(self.gate_for(prev), "(3) 取り込んだ main の差のファイルが、Pull Request の差のファイルと 1 個交わります")

    def test_the_gate_tool_must_be_the_canonical_one_to_carry_over(self) -> None:
        # 古い clone の門の道具（正本の main の物と違う）では、 引き継がない（#460 の Reviewer B の B-1）
        real_canon(self.w, b"old gate\n")
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        for got in (self.gate_for(prev), self.gate_for(h, f"PR #7（head {prev[:12]}）の merge を承認します", rounds=seen(h))):
            self.assertStops(got, "門の記録の道具（`scripts/ci/gate_record.py`）が今の正本（MirumeAI/.github の main）と同じことを"
                                  "求めますが、違うか、照らせません")
            self.assertIn("Required Verification の流し直しは要りません", got[2])
        # 引き継がないとき（全部が merge する head を見た）は、 今までどおり照らさない
        rc, out, err = self.gate_for(h, f"PR #7（head {h[:12]}）の merge を承認します", rounds=seen(h))
        self.assertEqual(rc, 0, err)
        # 正本の main の commit が clone に無いときも止まる（origin が無いので fetch で取れない）
        self.w.db["canonical"] = "c" * 40
        self.w.canon = "c" * 40
        self.assertStops(self.gate_for(prev, rv=self.w.rv()), "違うか、照らせません")

    def test_customer_paths_are_not_shown(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = World(Path(td.name), repo=SECRET, wt_name=f"{SECRET}-wt")
        real_canon(w)
        prev, _ = take_main(w, {f".claude/hooks/{SECRET}.sh": "g\n", f"{SECRET}/b.txt": "x\n"}, "main1")
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.record(rounds=seen(prev)),
                             "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります。", err)
        self.assertNotIn(SECRET, err)


class NoReviewInheritTest(Base):
    """Reviewer を立てていない記録の、 取り込みだけの head の変化の引き継ぎ（#477）。 引き継ぐ Reviewer の結果が無いので、
    人の判断の引き継ぎだけを、 #455 と同じ照らしで照らす。 満たす形と外れる形。"""

    def setUp(self) -> None:
        super().setUp()
        real_canon(self.w)

    def gate(self, words: "str | None" = None, **kw) -> "tuple[int, str, str]":
        hr = author_only(True, True, words) if words is not None else author_only(False, False)
        return self.w.gate(**{**NOT_ASKED, "human_required": hr, **kw})

    def assertInheritMiss(self, got, word: str) -> None:
        self.assertStops(got, word)
        rc, out, err = got
        self.assertIn("人の判断が、merge する head の前の head の物です。取り込みだけの head の変化の照らしが通りません（#455）", err)
        self.assertIn("の人の判断は引き継がず、今の門のままです（merge する head を名指しした人の判断を取り直してください。"
                      "Reviewer は立てていない）", err)
        self.assertNotIn("Reviewer に merge する head を確かめ直して", err)
        self.assertNotIn("gh pr merge", err)

    def test_only_the_human_judgment_is_carried_over(self) -> None:
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        rc, out, err = self.gate(f"PR #7（head {prev[:12]}）の merge を承認します")
        self.assertEqual(rc, 0, err)
        side = git("rev-parse", "HEAD^2", cwd=self.w.wt)
        for line in ("### Reviewer\n\nReviewer: 立てていない（既定。人が頼んでいない）\n",
                     "### 取り込みだけの head の変化の引き継ぎ（#455。道具が照らした）\n",
                     f"- 前に確かめた head: `{prev}` → merge する head: `{h}`（main の取り込みの merge。"
                     f"main 側の親 `{side[:12]}`）\n",
                     "- 引き継いだもの: 人の判断（前に確かめた head の物）\n",
                     "- (1) 足された commit は main の取り込みの merge 1 つだけで、Pull Request 側の親は前に確かめた head\n",
                     "- (2) `git show --cc` は空（解いた衝突は 0）。取り込みで足された差は、取り込んだ main の差と同じ\n",
                     "- (3) 取り込んだ main の差のファイル（1 個）は、Pull Request の差のファイル（1 個）と交わらない\n",
                     "- (4) 取り込んだ main の差に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）は無い\n",
                     "- (5) merge する head で Required Verification が PASS（上の記録の行）\n",
                     "- 門の記録の道具（`scripts/ci/gate_record.py`）は、今の正本の main の物と同じ\n",
                     "当たる（作成者の読み。Reviewer は立てていない）。門の道具を変える（守りの境）。\n\n",
                     f"人の判断（人の言葉のまま）: 「PR #7（head {prev[:12]}）の merge を承認します」（2026-12-15 13:00（チャット））。"
                     f"言葉が名指しした Pull Request #7 と head `{prev[:12]}` のうち、head は前に確かめた head で、merge する head "
                     f"`{h}` は、それに main を取り込んだだけ（上の取り込みだけの head の変化の照らしをすべて満たす）。"
                     "人の判断を引き継ぐ。\n",
                     "In-PR の残り・人の判断が要る変更の読み〔作成者の読み〕・守りの境のファイル・取り込みだけの head の変化の"
                     "引き継ぎ）は満たす。"):
            self.assertIn(line, out)
        self.assertNotIn("Reviewer A の結果", out)
        cmd = err.strip().splitlines()[-1]
        self.assertTrue(cmd.endswith(f"gh pr merge 7 -R {self.w.slug} --squash --match-head-commit {h}"), cmd)
        # 人の判断が要らない記録は、 引き継ぐ物が無い（引き継ぎの節は無く、 新しい head の検査の PASS で通る）
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        self.assertNotIn("引き継ぎ", out)
        # merge する head を名指しした人の判断は、 引き継ぎではない
        rc, out, err = self.gate(f"PR #7（head {h[:12]}）の merge を承認します")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("引き継ぎ", out)
        self.assertIn("は、merge する head と同じ（判断の後に head は変わっていない）。", out)

    def test_the_conditions_of_carrying_over_are_the_same(self) -> None:
        def extra_change(w: World) -> str:
            take_main(w, {"m.txt": "x\n"}, "main1", merge=False)
            prev = w.head
            git("merge", "-q", "--no-commit", "origin/main", cwd=w.wt)
            w.head = put(w.wt, {"extra.txt": "evil\n"}, "取り込みに直しを混ぜる")
            w.pr()["headRefOid"] = w.head
            return prev

        def not_main(w: World) -> str:
            git("switch", "-q", "-c", "side", w.base_sha, cwd=w.wt)
            put(w.wt, {"s.txt": "1\n"}, "side")
            git("switch", "-q", "feature/7-x", cwd=w.wt)
            prev = w.head
            git("merge", "-q", "--no-edit", "side", cwd=w.wt)
            w.head = git("rev-parse", "HEAD", cwd=w.wt)
            w.pr()["headRefOid"] = w.head
            return prev

        for i, (name, make, word) in enumerate((
                ("main でない", not_main,
                 "(1) merge commit の 2 つ目の親が、前に確かめた head を含まない main の commit ではありません"),
                ("取り込みの直し", extra_change, "(2) `git show --cc` が空ではありません"),
                ("交わる", lambda w: take_main(w, {"B.TXT": "x\n"}, "main1")[0],
                 "(3) 取り込んだ main の差のファイルが、Pull Request の差のファイルと 1 個交わります"),
                ("守りの境", lambda w: take_main(w, {".claude/hooks/guard-main.sh": "g\n"}, "main1")[0],
                 "(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります（`.claude/hooks/guard-main.sh`）"))):
            with self.subTest(name):
                self.w = World(self.w.base / f"w-{i}")
                real_canon(self.w)
                prev = make(self.w)
                self.assertInheritMiss(self.gate(f"PR #7（head {prev[:12]}）の merge を承認します"), word)
                # 人の判断が要らない記録は、 引き継ぐ物が無いので、 照らさずに通る（Reviewer の結果も無い）
                rc, out, err = self.gate()
                self.assertEqual(rc, 0, err)
                self.assertNotIn("引き継ぎ", out)

    def test_two_merges_a_new_check_and_the_gate_tool(self) -> None:
        # 取り込みを重ねた: 人の判断の head は 1 つ目の親でもないので、 merge する head と違う
        prev, _ = take_main(self.w, {"m.txt": "x\n"}, "main1")
        take_main(self.w, {"n.txt": "x\n"}, "main2")
        self.assertStops(self.gate(f"PR #7（head {prev[:12]}）の merge を承認します"), "merge する head と違います")
        # 新しい head の検査の PASS が要る
        self.assertStops(self.gate(f"PR #7（head {prev[:12]}）の merge を承認します",
                                   rv=self.w.rv(head=prev, base=self.w.base_sha)), "記録の行の head が今の head と違います")
        # 古い clone の門の道具では、 引き継がない
        self.w = World(self.w.base / "w-old-gate")
        real_canon(self.w, b"old gate\n")
        prev, h = take_main(self.w, {"m.txt": "x\n"}, "main1")
        got = self.gate(f"PR #7（head {prev[:12]}）の merge を承認します")
        self.assertStops(got, "門の記録の道具（`scripts/ci/gate_record.py`）が今の正本（MirumeAI/.github の main）と同じことを"
                              "求めますが、違うか、照らせません")
        self.assertEqual(self.gate(f"PR #7（head {h[:12]}）の merge を承認します")[0], 0)


class GuardImportTest(Base):
    """取り込んだ main の差に守りの境のファイルがあっても、 Pull Request の正味の差が変わらず、 取り込んだ main の commit が
    どれも親 1 つで、 守りの境のファイルを変えた物がどれも門を通った Pull Request の Squash and merge の commit のときだけ
    引き継ぐ（#496。 development-docs#1074 の 2026-12-16 の利用者の決定 1-B）。 満たす形と、 守りを 1 つずつ外した形。"""

    GUARD = ".claude/hooks/guard-main.sh"

    def setUp(self) -> None:
        super().setUp()
        real_canon(self.w)
        self.worlds = [self.w]

    def tearDown(self) -> None:
        # gh は読むだけ（pr view と、 正本の main を読む決まった api のほかを呼ばない）。 subTest の World も見る
        for w in self.worlds:
            for call in w.db["calls"]:
                self.assertTrue(call[:2] == ["pr", "view"] or call == list(G.CANONICAL_MAIN) or pin_read(call), call)

    def fresh(self, name: str, **kw) -> World:
        w = World(self.w.base / f"w-{name}", **kw)
        real_canon(w)
        self.worlds.append(w)
        return w

    def gate_for(self, w: World, prev: str, **kw) -> "tuple[int, str, str]":
        return w.gate(rounds=seen(prev), human_required=approve(f"PR #7（head {prev[:12]}）の merge を承認します"), **kw)

    def assertGuardMiss(self, got, word: str) -> None:
        rc, out, err = got
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("取り込みだけの head の変化の照らしが通りません（#455）: (4) 取り込んだ main の差に、守りの境のファイルが", err)
        self.assertIn(word, err)
        self.assertIn("引き継がず、今の門のままです", err)
        self.assertNotIn("gh pr merge", err)

    def test_guard_files_from_pull_requests_that_passed_the_gate_are_carried_over(self) -> None:
        w = self.w
        c20 = land(w, {self.GUARD: "g\n"}, 20, "main1")
        take_main(w, {"m.txt": "x\n"}, "main2", merge=False)          # 守りの境に触れない commit は辿らない（直 push でも）
        c21 = land(w, {"scripts/ci/basic_checks.py": "s\n", ".ci-ignore": "i\n"}, 21, "main3", sync=True)
        prev, h = merge_main(w)
        rc, out, err = self.gate_for(w, prev)
        self.assertEqual(rc, 0, err)
        for line in ("- 引き継いだもの: Reviewer A の結果・Reviewer B の結果・人の判断（前に確かめた head の物）\n",
                     "- (3) 取り込んだ main の差のファイル（4 個）は、Pull Request の差のファイル（1 個）と交わらない\n",
                     "- (4) **守りの境のファイルを取り込んで引き継いだ**（#496。development-docs#1074 の利用者の決定 1-B）: "
                     "取り込んだ main の差に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が 3 個ある"
                     "（`.ci-ignore`・`.claude/hooks/guard-main.sh`・`scripts/ci/basic_checks.py`）。Pull Request の正味の差",
                     f"取り込んだ Pull Request: #20（commit `{c20[:12]}`）・#21（写しの同期。commit `{c21[:12]}`）\n",
                     "人の判断を引き継ぐ。\n"):
            self.assertIn(line, out)
        self.assertNotIn("守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）は無い", out)
        self.assertTrue(err.strip().splitlines()[-1].endswith(f"gh pr merge 7 -R {w.slug} --squash --match-head-commit {h}"),
                        err)
        # gh は、 守りの境のファイルを変えた commit の Pull Request だけを、 この Repository から読む
        reads = sorted(c[2] for c in w.db["calls"] if c[3:5] == ["-R", w.slug])
        self.assertEqual(reads, ["20", "21"])

    def test_reviewers_not_asked_carry_over_only_the_human_judgment(self) -> None:
        w = self.w
        c20 = land(w, {".github/workflows/basic-checks.yml": "on: push\n"}, 20, "main1")
        prev, h = merge_main(w)
        hr = author_only(True, True, f"PR #7（head {prev[:12]}）の merge を承認します")
        rc, out, err = w.gate(**{**NOT_ASKED, "human_required": hr})
        self.assertEqual(rc, 0, err)
        self.assertIn("- 引き継いだもの: 人の判断（前に確かめた head の物）\n", out)
        self.assertIn(f"取り込んだ Pull Request: #20（commit `{c20[:12]}`）\n", out)
        # 外れたら、 人の判断の取り直しだけを頼む
        w = self.fresh("not-asked-miss")
        take_main(w, {self.GUARD: "g\n"}, "main1")
        prev = git("rev-parse", "HEAD^1", cwd=w.wt)
        hr = author_only(True, True, f"PR #7（head {prev[:12]}）の merge を承認します")
        rc, out, err = w.gate(**{**NOT_ASKED, "human_required": hr})
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("の題に Pull Request の番号が無く", err)
        self.assertIn("merge する head を名指しした人の判断を取り直してください。Reviewer は立てていない", err)

    def test_commits_that_cannot_be_traced_to_a_gate_are_not_carried_over(self) -> None:
        head20 = merged_head(20)
        body = f"{G.GATE_HEADING}（AUTO MERGE Gate）\n\n- merge する head: `{{}}`（略）\n"
        no_number = "の題に Pull Request の番号が無く、門を通ったかを辿れません（merge commit でない直 push など）"
        not_merged = "の題の Pull Request #20 が、その commit で merge された Pull Request ではありません"
        no_record = "の題の Pull Request #20 に、門の記録のコメントがありません"
        outsider = ("の題の Pull Request #20 の門の記録のコメントは、owner・member・collaborator が書いた物でないか、"
                    "隠された物だけです")
        other_head = ("の題の Pull Request #20 の門の記録の merge する head が、GitHub のその Pull Request の merge した head と"
                      "同じではないか、形が違います")

        def forged(w: World) -> None:                     # 題に番号を書いた直 push（番号の Pull Request は別の commit）
            take_main(w, {self.GUARD: "g\n"}, "main1", merge=False, message="守りを直す (#20)")
            landed(w, 20, "f" * 40)

        def unread(w: World) -> None:                     # 題の番号の Pull Request を GitHub で読めない
            take_main(w, {self.GUARD: "g\n"}, "main1", merge=False, message="守りを直す (#20)")

        def one_of_two(w: World) -> None:                 # 門を通った commit の後に、 守りの境を変える直 push
            take_main(w, {".claude/settings.json": "{}\n"}, "main0", merge=False)
            land(w, {self.GUARD: "g\n"}, 20, "main1")

        def merge_on_main(w: World) -> None:              # main に merge commit（Squash and merge でない）
            other = w.base / "merge-on-main"
            git("clone", "-q", "-b", "main", w.origin, other)
            git("switch", "-q", "-c", "topic", cwd=other)
            put(other, {"t.txt": "t\n"}, "topic")
            git("switch", "-q", "main", cwd=other)
            put(other, {"u.txt": "u\n"}, "main side")
            git("merge", "-q", "--no-ff", "--no-edit", "topic", cwd=other)
            git("push", "-q", "origin", "HEAD:main", cwd=other)
            land(w, {self.GUARD: "g\n"}, 20, "main1")

        for i, (name, make, word) in enumerate((
                ("直 push", lambda w: take_main(w, {self.GUARD: "g\n"}, "main1", merge=False), no_number),
                ("題の番号だけ", forged, not_merged),
                ("merge されていない", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", state="CLOSED"), not_merged),
                ("GitHub で読めない", unread,
                 "の題の Pull Request #20 を GitHub で読めず、門を通ったかを照らせません"),
                ("門の記録が無い", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", comments=[]), no_record),
                ("門の記録でないコメントだけ", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", comments=[
                    {"body": f"merge しました（固定した head `{head20}`）", "authorAssociation": "MEMBER"}]), no_record),
                ("外の人の記録", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1",
                                              comments=[gate_comment(head20, who="CONTRIBUTOR")]), outsider),
                ("関わりの無い人の記録", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1",
                                                  comments=[gate_comment(head20, who="NONE")]), outsider),
                ("隠された記録", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1",
                                              comments=[gate_comment(head20, minimized=True)]), outsider),
                ("記録の head が違う", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1",
                                                  comments=[gate_comment("c" * 40)]), other_head),
                ("merge した head が違う", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", headRefOid="c" * 40),
                 other_head),
                ("merge した head が無い", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", headRefOid=None), other_head),
                ("head の行が 2 つ", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", comments=[
                    {"body": body.format(head20) + body.format("c" * 40)[len(G.GATE_HEADING):],
                     "authorAssociation": "MEMBER"}]), other_head),
                ("head の行が無い", lambda w: land(w, {self.GUARD: "g\n"}, 20, "main1", comments=[
                    {"body": f"{G.GATE_HEADING}（AUTO MERGE Gate）\n\nmerge する head は `{head20}`\n",
                     "authorAssociation": "MEMBER"}]), other_head),
                ("2 つのうち 1 つが直 push", one_of_two, no_number),
                ("main に merge commit", merge_on_main, "取り込んだ main の commit に、親が 1 つでない commit（merge commit か"
                                                     "根の commit）"))):
            with self.subTest(name):
                w = self.fresh(f"miss{i}")
                make(w)
                prev, _ = merge_main(w)
                self.assertGuardMiss(self.gate_for(w, prev), word)

    def test_a_merge_that_changes_the_net_difference_is_not_carried_over(self) -> None:
        # 門を通った Pull Request の守りの境のファイルを取り込んだが、 取り込みで Pull Request の変更（b.txt）を捨てた
        # （`--cc` には出ない）
        w = self.w
        land(w, {self.GUARD: "g\n"}, 20, "main1")
        prev = w.head
        git("merge", "-q", "--no-commit", "origin/main", cwd=w.wt)
        git("rm", "-q", "-f", "b.txt", cwd=w.wt)
        git("commit", "-q", "--no-edit", cwd=w.wt)
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        self.assertEqual(git("show", "--cc", "--format=", w.head, cwd=w.wt), "")
        self.assertGuardMiss(self.gate_for(w, prev), "そのときに引き継ぐには、Pull Request の正味の差（分かれ目から前に"
                                                     "確かめた head までと、main 側の親から merge する head まで）が、道・mode・"
                                                     "中身まで同じことが要りますが、違います（#496）")
        self.assertEqual([c for c in w.db["calls"] if c[3:5] == ["-R", w.slug]], [], "照らしが外れたら GitHub を読まない")

    def test_customer_paths_are_not_shown_but_the_numbers_are(self) -> None:
        w = self.fresh("customer", repo=SECRET, wt_name=f"{SECRET}-wt")
        c20 = land(w, {f".claude/hooks/{SECRET}.sh": "g\n", f"{SECRET}/m.txt": "x\n"}, 20, "main1")
        prev, h = merge_main(w)
        got = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.record(rounds=seen(prev)), "--out",
                    w.base / "gate.md")
        self.assertEqual(got[0], 0, got[2])
        text = (w.base / "gate.md").read_text(encoding="utf-8")
        self.assertIn("守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が 1 個ある。Pull Request の正味の差", text)
        self.assertIn(f"取り込んだ Pull Request: #20（commit `{c20[:12]}`）\n", text)
        # 文はファイルにだけ書き（記録の行の名前は今までどおり）、 (4) の行に守りの境の道を出さない。 画面にも名前を出さない
        four = next(ln for ln in text.splitlines() if ln.startswith("- (4) "))
        self.assertNotIn(SECRET, four + got[1] + got[2])
        # 外れたときの文にも、 道と名前を出さない
        w = self.fresh("customer-miss", repo=SECRET, wt_name=f"{SECRET}-wt")
        take_main(w, {f".claude/hooks/{SECRET}.sh": "g\n"}, "main1")
        prev = git("rev-parse", "HEAD^1", cwd=w.wt)
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record", w.record(rounds=seen(prev)),
                             "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("(4) 取り込んだ main の差に、守りの境のファイルが 1 個あります。そのときに引き継ぐには", err)
        self.assertNotIn(SECRET, err)


#: 正本の再利用 workflow（Pull Request の workflow が正本から使う検査の並び）
REUSABLE_WF = ".github/workflows/basic-checks-reusable.yml"
#: 正本の検査が読まない物の一覧（`CANON_NOT_READ`）を照らす import の走査の範囲（#467）。 再利用 workflow が正本から流す
#: 検査の置き場（`scripts/ci/` と、 試験を探し出す `dev/`）と、 それが正本の置き場から読む物の置き場（`deploy/bundle/`）。
#: 前は `scripts/` の下だけで、 #459 で正本から流すようにした `dev/` の試験とその読む物に届いていなかった
CANON_SCAN = ("scripts", "dev", "deploy/bundle")
#: 正本の検査が読む物（`CANON_NOT_READ` に入れない）。 写しの照合の正本（`copy_sync_check.SHARED`）に頼らずに並べる
#: （#406 の 2 本目で照合の対象を縮めると、 そこから外れた物を一覧に足しても、 照合の対象との照らしでは捉えなくなる。 #467）。
#: 再利用 workflow が正本から名指しして流す物は、 全部ここにあることを試験が照らす（再利用 workflow に段を足したら、 ここにも
#: 足す）。 Core の workflow が正本を checkout して流す物は、 その Repository の中にあるので、 ここに手で並べる
CANON_READ = (
    # 検査の道具と、 再利用 workflow
    G.RV_TOOL, REUSABLE_WF,
    # 再利用 workflow が正本から流す検査（`customer_data_check.py` と `dev/` の試験は #459 の入力
    # `run-customer-data-check`・`run-dev-venv-test`）
    "scripts/ci/copy_sync_check.py", "scripts/ci/basic_checks.py", "scripts/ci/import_check.py",
    "scripts/ci/release_record_check.py", "scripts/ci/customer_isolation_check.py", "scripts/ci/customer_data_check.py",
    "scripts/ci/test_guard_main.sh", "dev/test_make_venvs.py",
    # ガードの回帰テストの広さを決める道具（#599。 再利用 workflow の段が正本から流し、 回帰テストを流す）
    "scripts/ci/guard_test_scope.py",
    # 評価の記録の型の検査（#457 の入力 `run-evaluation-record-check`）
    "scripts/ci/evaluation_record_check.py",
    # 標準の置き場と生成物の検査（#404 の入力 `run-standard-layout-check`）と、 それが実行のときに道で読む正本の納品書類の
    # 作業場所と社内向けの技術仕様書の置き場（#436）の `.gitignore`（雛形の根の並びと `.gitignore` の型は道具の中に持ち、
    # 雛形は読まない）
    "scripts/ci/standard_layout_check.py", "docs/マニュアル_仕様書/.gitignore", "docs/技術仕様書/.gitignore",
    # Core の決め打ちの検査（#585 の入力 `run-hardcode-check`）
    "scripts/ci/hardcode_check.py",
    # それが正本の置き場から道で読む物（名前の import でないので、 import の走査では捉えない）: `dev/` の試験が読み込む
    # 道具と据え付けの道具（同じ試験が読む版の記録の検査と再利用 workflow は上にある）・ガードの回帰テストが照らすガード・
    # 評価の記録の型の検査が照らしを読み込む `/experiment` の道具（#457）
    "dev/make_venvs.py", "deploy/bundle/install_venvs.py", ".claude/hooks/guard-main.sh", ".claude/scripts/work-setup.py",
    # Core の workflow が正本を checkout して流す物: 版の記録の検査（撮像側の Core の `dev-pins-canonical`）は上にある。
    # 変異の確かめの仕組み（#406 の段 2 で、 Core の変異の job が写しの代わりに正本から読む。 それまでは写しの照合の対象）
    "scripts/ci/mutation_engine.py",
    # 変異の行の選び方の道具（検査の道具が Pull Request の変異の行を絞るときに読み込む。 #514）
    "scripts/ci/scoped_check.py",
)
#: 再利用 workflow が試験を探し出す置き場（`unittest discover -s validators/<置き場>`）。 名前で名指しせずに下の物を全部流す
DISCOVER = re.compile(r"discover\s+-s\s+['\"]?validators/([A-Za-z0-9_./-]+?)/?['\"]?(?:\s|$)", re.M)
#: 再利用 workflow が正本の置き場（`validators`）から名指しする道
VALIDATORS = re.compile(r"validators/([A-Za-z0-9_./-]+)")


@functools.lru_cache(maxsize=None)
def _imported(text: str) -> frozenset:
    """Python の中身が import する名前の頭（`import a.b`・`from a.b import c` の `a`）。 同じ中身は読み直さない。"""
    names = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return frozenset(names)


def canon_list_problems(not_read: dict, shared=(), root: Path = HERE.parents[1]) -> list:
    """正本の検査が読まない物の一覧（`not_read`。 `CANON_NOT_READ` の形）が正本の検査と食い違う所（空なら合う）。

    (1) 一覧の物が `root` にある (2) 一覧の外の `CANON_SCAN` の下の物が、 一覧の物を import しない (3) 再利用 workflow が
    一覧の言葉を書かない (4) 再利用 workflow が試験を探し出す置き場の物と、 それを含む置き場が一覧に無い (5) 正本の検査が
    読む物（`CANON_READ`）と、 写しの照合の正本（`shared`）が一覧に無い。 `shared` を渡さなくても、 一覧に正本の検査の
    読む物を足す形を捉えることは、 試験が照らす（#467）。"""
    def hit(p: str) -> bool:
        return any(G._skipped(p, s) for s in not_read)

    out = [f"一覧の物がありません: {p}" for p in not_read if not (root / p).exists()]
    stems = {Path(p).stem for p in not_read if p.endswith(".py")}
    for top in CANON_SCAN:
        for py in sorted((root / top).rglob("*.py")):
            rel = py.relative_to(root).as_posix()
            if hit(rel):
                continue
            names = _imported(py.read_text(encoding="utf-8"))
            out += [f"{rel} が一覧の物を import します: {n}" for n in sorted(names & stems)]
    reusable = (root / REUSABLE_WF).read_text(encoding="utf-8")
    out += [f"再利用 workflow が一覧の言葉を書きます: {w}（{p}）" for p, w in not_read.items()
            if w.casefold() in reusable.casefold()]
    for d in DISCOVER.findall(reusable):
        out += [f"再利用 workflow が試験を探し出す置き場（{d}/）の物か、それを含む置き場が一覧にあります: {s}"
                for s in not_read if s.startswith(f"{d}/") or G._skipped(f"{d}/", s)]
    out += [f"正本の検査が読む物が一覧にあります: {p}" for p in (*CANON_READ, *shared) if hit(p)]
    return out


def canon_world(test: unittest.TestCase, workflow: str = "", gate: bytes = GATE_BYTES) -> World:
    """正本（`MirumeAI/.github`）を、 検査の道具・検査・道具・再利用 workflow・正本の自分の workflow（道具の試験を名指し
    する）を持つ一時の Repository でまねる World。 Pull Request の head の workflow は、 正本の再利用 workflow を使う。 検査の
    記録の行の正本は、 その初めの commit。"""
    td = tempfile.TemporaryDirectory()
    test.addCleanup(td.cleanup)
    w = World(Path(td.name))
    w.canon_root = w.base / "canonical"
    git("init", "-q", w.canon_root)
    w.canon = put(w.canon_root, {G.RV_TOOL: "rv1\n", "scripts/ci/basic_checks.py": "c1\n",
                                 G.GATE_TOOL: gate, "scripts/ci/case_cache.py": "k1\n",
                                 "scripts/screen_walk/screen_walk.py": "s1\n", "README.md": "r1\n",
                                 ".github/workflows/basic-checks-reusable.yml":
                                     "run: python validators/scripts/ci/basic_checks.py\n" + workflow,
                                 ".github/workflows/basic-checks.yml":
                                     "run: python scripts/ci/test_gate_record.py\n"
                                     "run: python -m unittest discover -s scripts/screen_walk\n"}, "初め")
    w.db["canonical"] = w.canon
    w.head = put(w.wt, {".github/workflows/basic-checks.yml":
                        "jobs:\n  c:\n    uses: MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main\n"}, "wf")
    w.pr()["headRefOid"] = w.head
    # Pull Request の差の workflow は守りの境のファイルなので、 門には今の head を名指しした人の判断を渡す（#593 の M-1）
    gate = w.gate
    w.gate = lambda **kw: gate(**{"human_required": approve(f"PR #7（head {w.head[:12]}）の merge を承認します"), **kw})
    return w


def advance(w: World, files: dict) -> str:
    """検査の後に、 正本の main を進める（記録の行の正本は前のまま）。"""
    canon = put(w.canon_root, files, "進める")
    w.db["canonical"] = canon
    return canon


class CanonicalAdvanceTest(unittest.TestCase):
    """検査の後に正本の main が進んでも、 進みで変わったファイルがどれも正本の検査が読まない物なら、 流し直さない（#455）。"""

    def assertRedo(self, got, word: str) -> None:
        rc, out, err = got
        self.assertEqual((rc, out), (1, ""), err)
        for w in ("正本の固定の印（MirumeAI/.github の main の `scripts/ci/CANONICAL_PIN`）が検査の後に上がりました", "同じ head で検査を流し直してください",
                  "Reviewer の確かめ直しは要りません", "正本の進みの照らし（#455）: ", word):
            self.assertIn(w, err)

    def test_an_advance_of_tools_the_checks_do_not_read(self) -> None:
        w = canon_world(self)
        rv = w.rv()
        old = w.canon
        canon = advance(w, {"scripts/ci/case_cache.py": "k2\n", "README.md": "r2\n",
                            "scripts/screen_walk/screen_walk.py": "s2\n"})
        rc, out, err = w.gate(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 正本の進み（#455）: 検査の後に正本の固定の印（`MirumeAI/.github` の main の "
                      f"`scripts/ci/CANONICAL_PIN`。#605）が `{old[:12]}` から `{canon[:12]}` へ上がった。前と今の固定の差で"
                      "変わったファイル 3 個（`README.md`・`scripts/ci/case_cache.py`・"
                      "`scripts/screen_walk/screen_walk.py`）は、どれも正本の検査が読まない物（`gate_record.CANON_NOT_READ`）で、"
                      f"検査の道具（`{G.RV_TOOL}`）と正本の検査のファイルの中身は記録した時と同じ（道具が照らした。門の記録の道具"
                      "〔`scripts/ci/gate_record.py`〕も今の正本の main の物と同じ）。検査は流し直さない。"
                      "merge の命令は、今の正本の main の固定の印を確かめ直す\n", out)
        # merge の命令は、 今の正本の main の固定の印を照らす
        self.assertIn('[ "$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)"'
                      f' = "{pin_blob(canon)}" ]', err.strip().splitlines()[-1])

    def test_an_advance_of_the_gate_tool(self) -> None:
        # 門の記録の道具が進んだ。 動いている道具が進んだ後の正本と同じ（clone を最新にした）なら通る
        w = canon_world(self, gate=b"old gate\n")
        rv = w.rv()
        advance(w, {G.GATE_TOOL: GATE_BYTES})
        rc, out, err = w.gate(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn("前と今の固定の差で変わったファイル 1 個（`scripts/ci/gate_record.py`）は", out)
        # 動いている道具が古い（進んだ後の正本と違う）なら、 検査は流し直さずに、 clone を最新にして門の道具を流し直す
        w = canon_world(self)
        rv = w.rv()
        advance(w, {G.GATE_TOOL: b"new gate\n"})
        rc, out, err = w.gate(rv=rv)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("門の記録の道具（`scripts/ci/gate_record.py`）が今の正本（MirumeAI/.github の main）と同じことを求めますが", err)
        self.assertIn("Required Verification の流し直しは要りません", err)
        self.assertNotIn("同じ head で検査を流し直してください", err)

    def test_entries_without_a_slash_match_only_the_same_path(self) -> None:
        # `/` で終わらない項目（`README.md`）は、 同じ道だけに当たる（前に同じ字が並ぶ別の道は、 読む物として流し直す）
        for path in ("README.mdx", "scripts/ci/case_cache.py.orig", "scripts/screen_walk.py"):
            with self.subTest(path=path):
                w = canon_world(self)
                rv = w.rv()
                advance(w, {path: "x\n"})
                self.assertRedo(w.gate(rv=rv), f"（`{path}`）")

    def test_an_advance_of_the_checks_or_the_tool(self) -> None:
        for files, word in (({"scripts/ci/basic_checks.py": "c2\n"}, "正本の検査が読むファイルが 1 個変わりました"
                             "（`scripts/ci/basic_checks.py`）"),
                            ({G.RV_TOOL: "rv2\n"}, f"（`{G.RV_TOOL}`）"),
                            ({"scripts/ci/new_check.py": "n\n"}, "（`scripts/ci/new_check.py`）"),
                            ({".github/workflows/basic-checks-reusable.yml": "x\n"}, "`.github/workflows/basic-checks-reusable.yml`"),
                            ({"scripts/ci/case_cache.py": "k2\n", "scripts/ci/basic_checks.py": "c2\n"}, "1 個変わりました")):
            with self.subTest(files=sorted(files)):
                w = canon_world(self)
                rv = w.rv()
                advance(w, files)
                self.assertRedo(w.gate(rv=rv), word)

    def test_tools_named_in_a_workflow_are_read(self) -> None:
        # 正本の再利用 workflow が名指しした物
        w = canon_world(self, "run: python validators/scripts/screen_walk/screen_walk.py\n")
        rv = w.rv()
        advance(w, {"scripts/screen_walk/screen_walk.py": "s2\n"})
        self.assertRedo(w.gate(rv=rv), "（`scripts/screen_walk/screen_walk.py`）")
        # 再利用 workflow が、 進んだ後に名指しした物
        w = canon_world(self)
        rv = w.rv()
        advance(w, {"scripts/ci/gate_record.py": "g2\n"})
        put(w.canon_root, {".github/workflows/basic-checks-reusable.yml": "run: python validators/scripts/ci/gate_record.py\n"},
            "名指し")
        w.db["canonical"] = git("rev-parse", "HEAD", cwd=w.canon_root)
        rc, out, err = w.gate(rv=rv, rounds=seen(w.head))
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("（`.github/workflows/basic-checks-reusable.yml`・`scripts/ci/gate_record.py`）", err)
        # Pull Request の head の workflow が名指しした物
        w = canon_world(self)
        put(w.wt, {".github/workflows/own.yml": "run: python validators/scripts/ci/gate_record.py\n"}, "wf")
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        rv = w.rv()
        advance(w, {"scripts/ci/gate_record.py": "g2\n"})
        self.assertRedo(w.gate(rv=rv, rounds=seen(w.head)), "（`scripts/ci/gate_record.py`）")

    def test_a_recorded_canonical_that_cannot_be_traced(self) -> None:
        # 記録の正本の commit が今の正本の main の祖先でない（正本の履歴が変わった）
        w = canon_world(self)
        git("switch", "-q", "-c", "other", cwd=w.canon_root)
        w.canon = put(w.canon_root, {"README.md": "x\n"}, "別の枝")
        rv = w.rv()
        git("switch", "-q", "-", cwd=w.canon_root)
        advance(w, {"README.md": "r2\n"})
        self.assertRedo(w.gate(rv=rv), "今の固定の印の commit の祖先ではありません")
        # 今の正本の main の commit が clone に無い（origin も無いので fetch で取れない）
        w = canon_world(self)
        rv = w.rv()
        w.db["canonical"] = "c" * 40
        self.assertRedo(w.gate(rv=rv), "今の固定の印の commit が、この道具の置き場の clone にありません")
        # 記録の行の正本の commit が clone に無い
        w = canon_world(self)
        w.canon = "d" * 40
        rv = w.rv()
        w.canon = advance(w, {"README.md": "r2\n"})
        self.assertRedo(w.gate(rv=rv), "記録の行の正本の commit を、この道具の置き場の clone で 1 つに決められません")

    def test_the_lists_match_the_canonical_checks(self) -> None:
        """正本の検査が読まない物（`CANON_NOT_READ`）は、 この Repository にあり、 ほかの物（正本から流す検査とその import）
        から import されず、 正本の workflow に名指しされず、 正本の検査が読む物を含まない（名指しされたら、 照らしは読む物
        として扱い、 一覧が意味を持たない）。 正本の検査が読む物の並び（`CANON_READ`）は、 再利用 workflow が正本から名指し
        する物を全部含む（#467）。"""
        root = HERE.parents[1]
        # 写しの照合（`copy_sync_check.SHARED`）が正本から読む写しの正本も、 読まない物に入れない（#460 の Reviewer A の MINOR-2）
        _cspec = importlib.util.spec_from_file_location("copy_sync_check_for_gate", HERE / "copy_sync_check.py")
        C = importlib.util.module_from_spec(_cspec)
        _cspec.loader.exec_module(C)
        self.assertTrue(C.SHARED)
        self.assertEqual(canon_list_problems(G.CANON_NOT_READ, C.SHARED), [])
        # 読む物の並びは、 この Repository にあり、 再利用 workflow が正本から名指しする物を漏らさない
        for p in CANON_READ:
            with self.subTest(read=p):
                self.assertTrue((root / p).is_file(), p)
        reusable = (root / REUSABLE_WF).read_text(encoding="utf-8")
        found = set(DISCOVER.findall(reusable))
        self.assertIn("dev", found)
        named = set(VALIDATORS.findall(reusable))
        self.assertIn("scripts/ci/customer_data_check.py", named)
        self.assertEqual(sorted(named - set(CANON_READ) - found), [])
        for d in found:
            for t in sorted((root / d).glob("test_*.py")):
                with self.subTest(discovered=t.name):
                    self.assertIn(t.relative_to(root).as_posix(), CANON_READ)

    def test_the_list_check_does_not_lean_on_the_copies(self) -> None:
        """一覧に正本の検査の読む物を足す変異を、 写しの照合の正本（`copy_sync_check.SHARED`）との照らしに頼らずに捉える
        （#406 の 2 本目で照合の対象を縮めた後も。 #467）。 言葉は、 どの workflow にも無い物にして、 workflow の言葉の
        照らしにも頼らない。 #459 で正本から流すようにした検査とその読む物は、 名指しでも並べる（読む物の並びから落としても、
        ここで捉える）。"""
        word = "a-word-no-workflow-writes"
        since_459 = ("scripts/ci/customer_data_check.py", "dev/test_make_venvs.py", "dev/make_venvs.py",
                     "deploy/bundle/install_venvs.py", "scripts/ci/mutation_engine.py")
        for p in (*since_459, *CANON_READ, "dev/", "deploy/bundle/", "scripts/ci/"):
            with self.subTest(add=p):
                self.assertNotEqual(canon_list_problems({**G.CANON_NOT_READ, p: word}), [], p)

    def test_the_list_check_reaches_the_checks_outside_scripts(self) -> None:
        """import の走査は、 `scripts/` の外の正本から流す検査とその読む物の置き場（`dev/`・`deploy/bundle/`）にも届き、
        再利用 workflow が試験を探し出す置き場の物は、 何も名指ししなくても読む物として扱う（#467）。"""
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)

        def tree(files: dict) -> None:
            for rel, text in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")

        tree({REUSABLE_WF: "run: python -I -B -m unittest discover -s validators/dev -p 'test_*.py' -v\n",
              "scripts/ci/tool.py": "x = 1\n", "scripts/ci/check.py": "import os\n",
              "dev/test_x.py": "import os\n", "deploy/bundle/install_x.py": "import os\n", "notes/a.md": "a\n"})
        self.assertEqual(canon_list_problems({"scripts/ci/tool.py": "tool", "notes/": "notes"}, root=root), [])
        for rel, text in (("dev/test_x.py", "import tool\n"), ("deploy/bundle/install_x.py", "from tool import x\n"),
                          ("scripts/ci/check.py", "import tool.sub\n")):
            with self.subTest(importer=rel):
                tree({rel: text})
                self.assertIn(f"{rel} が一覧の物を import します: tool",
                              canon_list_problems({"scripts/ci/tool.py": "tool"}, root=root))
                tree({rel: "import os\n"})
        for entry in ("dev/test_x.py", "dev/"):
            with self.subTest(discovered=entry):
                self.assertIn("再利用 workflow が試験を探し出す置き場（dev/）の物か、それを含む置き場が一覧にあります: "
                              f"{entry}", canon_list_problems({entry: "nothing-names-this"}, root=root))

    def test_the_forms_and_guides_are_not_read_by_the_checks(self) -> None:
        """#640 で足した、 GitHub と人が読む物（Issue Form・Pull Request の雛形・脆弱性報告のフォーム・貢献の案内）の名前は、
        正本の検査が読む物（`CANON_READ`・写しの照合の正本と、 それらが import する `CANON_SCAN` の下の物）のどこにも出ない
        （道で読まない。 import の走査と workflow の言葉の照らしは、 Python でない物の道の読みを捉えない）。 `basic_checks.py`
        の伏せない道の部分の一覧（`GENERIC_PARTS`。 検査する Repository の道を伏せるときに残す名前で、 正本の物を読まない）は
        除いて読む。 `.claude/commands/` は正本の検査が読む物として一覧に入れない（#637 の follow-up）。"""
        root = HERE.parents[1]
        added = (".github/ISSUE_TEMPLATE/", ".github/PULL_REQUEST_TEMPLATE.md", ".github/VULNERABILITY_REPORT.yml",
                 "CONTRIBUTING.md")
        for p in added:
            self.assertIn(p, G.CANON_NOT_READ)
            self.assertTrue((root / p).exists(), p)
        self.assertFalse(any(G._skipped(".claude/commands/pr.md", s) for s in G.CANON_NOT_READ))
        _cspec = importlib.util.spec_from_file_location("copy_sync_check_for_forms", HERE / "copy_sync_check.py")
        C = importlib.util.module_from_spec(_cspec)
        _cspec.loader.exec_module(C)
        by_stem = {}
        for top in CANON_SCAN:
            for py in (root / top).rglob("*.py"):
                by_stem.setdefault(py.stem, []).append(py.relative_to(root).as_posix())
        # 正本の検査が読む物と、 その中の Python が import する物・名前（`<名前>.py`）で道から読み込む物（辿れるだけ辿る。
        # 一覧の物は、 読まないことを `test_the_lists_match_the_canonical_checks` が照らすので辿らない）
        todo, read = [*CANON_READ, *C.SHARED], set()
        while todo:
            rel = todo.pop()
            if rel in read or any(G._skipped(rel, s) for s in G.CANON_NOT_READ):
                continue
            read.add(rel)
            text = (root / rel).read_text(encoding="utf-8")
            stems = set(re.findall(r"([A-Za-z0-9_]+)\.py\b", text))
            if rel.endswith(".py"):
                stems |= _imported(text)
            todo += [q for n in stems for q in by_stem.get(n, ())]
        # 検査の道具が道から読み込む部品にも届く
        self.assertTrue({"scripts/ci/canonical_pin.py", "scripts/ci/scoped_check.py"} <= read)
        names = {p: Path(p.rstrip("/")).stem for p in added}
        for rel in sorted(read):
            text = (root / rel).read_text(encoding="utf-8")
            if rel == "scripts/ci/basic_checks.py":
                node = next(n for n in ast.parse(text).body if isinstance(n, ast.Assign)
                            and any(getattr(t, "id", None) == "GENERIC_PARTS" for t in n.targets))
                lines = text.splitlines(keepends=True)
                text = "".join(lines[:node.lineno - 1] + lines[node.end_lineno:])
            for p, name in names.items():
                with self.subTest(read=rel, entry=p):
                    self.assertNotIn(name.casefold(), text.casefold())

    def test_an_advance_of_the_forms_needs_no_new_check(self) -> None:
        """Issue Form・Pull Request の雛形・脆弱性報告のフォーム・貢献の案内だけの進みは流し直さず（#640）、 Pull Request の
        workflow がその言葉を書いていれば読む物に戻す。"""
        files = {".github/ISSUE_TEMPLATE/bug.yml": "b2\n", ".github/PULL_REQUEST_TEMPLATE.md": "p2\n",
                 ".github/VULNERABILITY_REPORT.yml": "v2\n", "CONTRIBUTING.md": "c2\n"}
        w = canon_world(self)
        rv = w.rv()
        advance(w, files)
        rc, out, err = w.gate(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn("変わったファイル 4 個（`.github/ISSUE_TEMPLATE/bug.yml`・`.github/PULL_REQUEST_TEMPLATE.md`・"
                      "`.github/VULNERABILITY_REPORT.yml`・`CONTRIBUTING.md`）は、どれも正本の検査が読まない物", out)
        w = canon_world(self)
        put(w.wt, {".github/workflows/own.yml": "run: cat validators/.github/ISSUE_TEMPLATE/bug.yml\n"}, "wf")
        w.head = git("rev-parse", "HEAD", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        rv = w.rv()
        advance(w, {".github/ISSUE_TEMPLATE/bug.yml": "b2\n"})
        self.assertRedo(w.gate(rv=rv, rounds=seen(w.head)), "（`.github/ISSUE_TEMPLATE/bug.yml`）")

    def test_a_sync_pull_request_after_an_advance(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = SyncWorld(Path(td.name) / "w")
        rv = w.rv()
        old = w.canon
        canon = w.advance_canon({"README.md": "r\n"}, "文書を直す (#20)")
        rc, out, err = w.sync(rv=rv)
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 正本の進み（#455）: 検査の後に正本の固定の印（`MirumeAI/.github` の main の `scripts/ci/CANONICAL_PIN`。"
                      f"#605）が `{old[:12]}` から `{canon[:12]}` へ上がった。前と今の固定の差で変わったファイル 1 個"
                      "（`README.md`）は", out)
        self.assertIn(f"- 正本: `MirumeAI/.github` の固定の印の commit `{canon}`（今の main `{canon[:12]}` の "
                      "`scripts/ci/CANONICAL_PIN`。#605）（検査の記録の行の正本から進んだ。進みの照らしは上の行。"
                      "merge の命令でも確かめ直す）", out)
        # 写しの正本が変わる進みは、 流し直す
        w.advance_canon({COPY: "v3\n"}, "写しの正本を直す (#21)")
        rc, out, err = w.sync(rv=rv)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("正本の進みの照らし（#455）: 正本の検査が読むファイルが", err)



#: 現場の番地の形（文書用でも手元でもない 4 つの数）。 この Repository は Public で、 現場の値の検査が IP の形を探すので、
#: 字の並びとして書かずに組み立てる（#567）
SITE_IP = ".".join(("10", "20", "30", "40"))
SITE_IP_WIDE = SITE_IP.translate(str.maketrans("0123456789.", "０１２３４５６７８９．"))


class DecisionTest(unittest.TestCase):
    """人がチャットで決めた進め方の記録（`decision`。 #565。 development-docs#1133 の決定 1-a・2-a）。"""

    QUESTION = [
        {"title": "記録の型", "options": [{"id": "1-a", "text": "決まった 5 行の型にする", "recommended": True},
                                          {"id": "1-b", "text": "言葉と日時だけを書く"}]},
        {"title": "照らしの形", "options": [{"id": "2-a", "text": "道具を足す", "recommended": True},
                                            {"id": "2-b", "text": "手順だけを書く"},
                                            {"id": "2-c", "text": "後で決める"}]},
    ]

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        # git も gh も呼ばない
        p = mock.patch.object(G, "_run", side_effect=AssertionError("git か gh を呼んだ"))
        p.start()
        self.addCleanup(p.stop)

    def run_tool(self, words: str = "1-a 2-a", at: str = "2026-12-21 16:43 JST", question=None, **extra):
        rec = {"words": words, "at": at, "question": self.QUESTION if question is None else question, **extra}
        path = self.dir / "decision.json"
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = G.main(["decision", "--record", str(path)])
        return code, out.getvalue(), err.getvalue()

    def assertRefuses(self, got, word: str, code: int = 1) -> None:
        rc, out, err = got
        self.assertEqual((rc, out), (code, ""), err)
        self.assertIn(word, err)

    def test_the_record_has_the_five_lines(self) -> None:
        rc, out, err = self.run_tool()
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, "利用者の決定（チャット）\n\n"
                              "- 日時: 2026-12-21 16:43 JST\n"
                              "- 言葉（そのまま）:\n\n"
                              "  > 1-a 2-a\n\n"
                              "- 当たる形（出した問いの「選べる形」の文のまま）:\n"
                              "  - 決めること 1「記録の型」→ 1-a: 決まった 5 行の型にする\n"
                              "  - 決めること 2「照らしの形」→ 2-a: 道具を足す\n"
                              "- merge の承認ではない\n")

    def test_the_words_pick_the_options(self) -> None:
        # 全角・和文に続く番号・大文字と小文字
        rc, out, err = self.run_tool(words="１－ａで、2-Bにします\n理由は後で")
        self.assertEqual(rc, 0, err)
        self.assertIn("→ 1-a: 決まった 5 行の型にする", out)
        self.assertIn("→ 2-b: 手順だけを書く", out)
        self.assertIn("  > １－ａで、2-Bにします\n  > 理由は後で\n", out, "言葉は書き直さずに写す")
        # 答えの無い決めることは、 答えが無いと書く
        rc, out, err = self.run_tool(words="1-a でお願いします")
        self.assertEqual(rc, 0, err)
        self.assertIn("  - 決めること 2「照らしの形」→ 答えが無い（決まっていない）\n", out)
        # 同じ選びを 2 度書いても 1 つ
        self.assertEqual(self.run_tool(words="1-a、やはり 1-a")[0], 0)

    def test_the_recommendation(self) -> None:
        rc, out, err = self.run_tool(words="おすすめの通り進めてください")
        self.assertEqual(rc, 0, err)
        self.assertIn("- 当たる形（言葉が「おすすめ」を指したので、決めることごとのおすすめ。", out)
        self.assertIn("→ 1-a: ", out)
        self.assertIn("→ 2-a: ", out)
        q = json.loads(json.dumps(self.QUESTION))
        q[1]["options"][0]["recommended"] = False
        self.assertRefuses(self.run_tool(words="おすすめで", question=q), "決めること 2 におすすめがありません")
        # 「推奨」も「おすすめ」と同じに読む（#651）
        rc, out, err = self.run_tool(words="推奨で進めたいです")
        self.assertEqual(rc, 0, err)
        self.assertIn("- 当たる形（言葉が「おすすめ」を指したので、決めることごとのおすすめ。", out)
        self.assertIn("  > 推奨で進めたいです\n", out, "言葉は書き直さずに写す")
        self.assertIn("→ 1-a: ", out)
        self.assertIn("→ 2-a: ", out)
        self.assertRefuses(self.run_tool(words="推奨で", question=q), "決めること 2 におすすめがありません")

    def test_words_that_do_not_read_as_a_choice_are_refused(self) -> None:
        self.assertRefuses(self.run_tool(words="1-a 2-d"), "問いの選べる形に無い選びの番号の形が 1 個")
        self.assertRefuses(self.run_tool(words="1-a で、12-28 に"), "問いの選べる形に無い")
        self.assertRefuses(self.run_tool(words="1 で行きます"), "問いの選べる形に無い")
        self.assertRefuses(self.run_tool(words="1-a 1-b"), "決めること 1 に、2 つの選び")
        self.assertRefuses(self.run_tool(words="1-a、ほかはおすすめで"), "選びの番号と「おすすめ」の両方")
        self.assertRefuses(self.run_tool(words="1-a、ほかは推奨で"), "選びの番号と「おすすめ」の両方")
        self.assertRefuses(self.run_tool(words="よろしくお願いします"), "言葉から選びが読めません")

    #: 問いの番号つきの問い（#658）: 問い 58 は決めること 2 つ、 59〜62 は 1 つずつ（60 だけ b がおすすめ）、 63 は 2 つ
    NUMBERED = [{"title": f"問い {n} の決めること {k}", "options": [
        {"id": f"{n}-{k}-a", "text": f"{n}-{k} の一つ目", "recommended": n != 60},
        {"id": f"{n}-{k}-b", "text": f"{n}-{k} の二つ目", "recommended": n == 60}]}
        for n, items in ((58, 2), (59, 1), (60, 1), (61, 1), (62, 1), (63, 2)) for k in range(1, items + 1)]

    def picks(self, words: str, question=None) -> "dict[str, str]":
        """当たる形の行（決めることの題 → 選びの番号。 答えの無い物は「-」）。"""
        rc, out, err = self.run_tool(words=words, question=self.NUMBERED if question is None else question)
        self.assertEqual(rc, 0, err)
        got = re.findall(r"^  - 決めること [0-9]+「([^」]*)」→ (?:([0-9A-Za-z-]+): |答えが無い)", out, re.M)
        return {title: pick or "-" for title, pick in got}

    def test_question_numbers_pick_the_named_questions(self) -> None:
        """問いの番号の名指しに「おすすめ」「推奨」か 1 字の英字が続く形は、 名指しした問いの決めることごとの選び（#658）。"""
        rc, out, err = self.run_tool(words="59〜62 のすべてで全部おすすめ\n63 も全部おすすめ", question=self.NUMBERED)
        self.assertEqual(rc, 0, err)
        self.assertIn("- 当たる形（言葉が問い 59〜63 を名指ししたので、その問いの決めることごとに、言葉が当てたおすすめか"
                      "字の選び。出した問いの「選べる形」の文のまま）:\n", out)
        self.assertIn("  > 59〜62 のすべてで全部おすすめ\n  > 63 も全部おすすめ\n", out, "言葉は書き直さずに写す")
        self.assertIn("  - 決めること 4「問い 60 の決めること 1」→ 60-1-b: 60-1 の二つ目\n", out)
        self.assertIn("  - 決めること 1「問い 58 の決めること 1」→ 答えが無い（決まっていない）\n", out)
        self.assertTrue(out.endswith("- merge の承認ではない\n"))
        self.assertEqual(self.picks("58 は全部 a"), {
            "問い 58 の決めること 1": "58-1-a", "問い 58 の決めること 2": "58-2-a", "問い 59 の決めること 1": "-",
            "問い 60 の決めること 1": "-", "問い 61 の決めること 1": "-", "問い 62 の決めること 1": "-",
            "問い 63 の決めること 1": "-", "問い 63 の決めること 2": "-"})
        # 範囲（`59-62`・`59~62`）・並び（`59・60`・`59、60`・`59 と 60`）・「推奨」・全角・大文字の字・字の選びと名指しと
        # 選びの番号を並べた形
        both = {"問い 59 の決めること 1": "59-1-b", "問い 60 の決めること 1": "60-1-b"}
        for words in ("59・60 は B", "59、60 は b", "５９と６０はｂ", "59 と 60 は全部 b"):
            with self.subTest(words=words):
                self.assertEqual({k: v for k, v in self.picks(words).items() if v != "-"}, both)
        for words in ("59-62 は推奨", "59~62 はおすすめ", "59 - 62 も推奨で進めてください"):
            with self.subTest(words=words):
                self.assertEqual({k: v for k, v in self.picks(words).items() if v != "-"}, {
                    "問い 59 の決めること 1": "59-1-a", "問い 60 の決めること 1": "60-1-b", "問い 61 の決めること 1": "61-1-a",
                    "問い 62 の決めること 1": "62-1-a"})
        self.assertEqual({k: v for k, v in self.picks("58 は全部 b、59 はおすすめ、60-1-a、63-2-b").items() if v != "-"}, {
            "問い 58 の決めること 1": "58-1-b", "問い 58 の決めること 2": "58-2-b", "問い 59 の決めること 1": "59-1-a",
            "問い 60 の決めること 1": "60-1-a", "問い 63 の決めること 2": "63-2-b"})
        # 番号の頭が決めることの番号の問い（`1-a`）でも、 名指しは同じに読む
        self.assertEqual(self.picks("1 はおすすめ、2 は c", question=self.QUESTION),
                         {"記録の型": "1-a", "照らしの形": "2-c"})

    def test_question_numbers_that_do_not_read_are_refused(self) -> None:
        """名指しした問いが無い・重なる・選びが続かない・当てた選びが無い形は、 今と同じく断る（#658）。"""
        refusals = [
            ("64 はおすすめ", "名指しした問いの番号のうち 1 個が、記録の問い（選びの番号の頭）に無いか"),
            ("58〜64 は全部 a", "名指しした問いの番号のうち 1 個が"),
            ("62〜59 はおすすめ", "名指しした問いの番号のうち 1 個が"),
            ("1-999 はおすすめ", "読めない範囲（逆・20 を超える）"),
            ("59 はおすすめ、59-1-b", "問い 59 に、問いの番号の名指しと選びの番号の両方があります"),
            ("58-2-b、58 は全部 a", "問い 58 に、問いの番号の名指しと選びの番号の両方があります"),
            ("59 はおすすめ、59〜60 は a", "同じ問いを 2 度名指ししています"),
            ("59 は a、59 は a", "同じ問いを 2 度名指ししています"),
            ("58 は全部 c", "言葉が問い 58 に選び `c` を当てていますが、決めること 1 に選び `c` がありません"),
            ("59 は a、ほかはおすすめ", "選びの番号と「おすすめ」の両方"),
            ("おすすめは 59", "問いの選べる形に無い選びの番号の形が 1 個"),
            # 名指しと選びの間にほかの言葉がある（読み違えない）・選びが続かない・並びの区切りでない言葉がある
            ("59 は保留でおすすめは後で", "問いの選べる形に無い選びの番号の形が 1 個"),
            ("59 以外はおすすめ", "問いの選べる形に無い選びの番号の形が 1 個"),
            ("59 は保留、60 はおすすめ", "問いの選べる形に無い選びの番号の形が 1 個"),
            ("59・60 で", "問いの選べる形に無い選びの番号の形が 2 個"),
            ("59 は a と b", "問いの選べる形に無い選びの番号の形が 1 個"),
            ("全部 a", "問いの選べる形に無い選びの番号の形が 1 個"),
            ("59〜60〜62 はおすすめ", "問いの選べる形に無い"),
        ]
        for words, word in refusals:
            with self.subTest(words=words):
                self.assertRefuses(self.run_tool(words=words, question=self.NUMBERED), word)
        q = json.loads(json.dumps(self.NUMBERED))
        q[2]["options"][0]["recommended"] = False
        self.assertRefuses(self.run_tool(words="59 はおすすめ", question=q),
                           "言葉が問い 59 におすすめを当てていますが、決めること 3 におすすめがありません")
        # 頭のそろわない決めること・`-` の無い選びの番号の決めることは名指しできない
        q = json.loads(json.dumps(self.NUMBERED))
        q[2]["options"][1]["id"] = "64-1-b"
        self.assertRefuses(self.run_tool(words="59 はおすすめ", question=q), "名指しした問いの番号のうち 1 個が")
        q = [{"title": "x", "options": [{"id": "a", "text": "y", "recommended": True}, {"id": "b", "text": "z"}]}]
        self.assertRefuses(self.run_tool(words="1 はおすすめ", question=q), "名指しした問いの番号のうち 1 個が")
        # 1 字の英字の選びの番号がある問いでは、 名指しに続く字を選びの番号とも読めるので断る
        self.assertRefuses(self.run_tool(words="59 は a", question=self.NUMBERED + q), "問いの選べる形に無い")

    def test_names_addresses_and_marks_are_refused(self) -> None:
        cases = [
            ({"words": "1-a 2-a（MirumeAI/sample-repo も同じ）"}, "言葉 に、名前を出してよい Repository の一覧の外"),
            ({"words": "1-a 2-a（mirumeai / sample-repo も同じ）"}, "言葉 に、名前を出してよい Repository の一覧の外"),
            ({"words": "1-a 2-a（customer-sample-part で試す）"}, "顧客 Repository の名前の形"),
            ({"words": "1-a 2-a https://github.com/someone/thing"}, "一覧の外の Repository の URL"),
            ({"words": "1-a 2-a https://github.com/MirumeAI/sample-repo/issues/3"}, "一覧の外の Repository の URL"),
            ({"words": f"1-a 2-a（宛先は {SITE_IP}）"}, "言葉 に IP の形"),
            ({"words": f"1-a 2-a（宛先は {SITE_IP_WIDE}）"}, "言葉 に IP の形"),
            ({"words": f"1-a 2-a（127.0.0.1 と {SITE_IP}）"}, "言葉 に IP の形"),
            ({"words": "1-a 2-a と Human  Verification の言葉"}, "人の確認・人の判断の印の言葉"),
            ({"words": "1-a 2-a と Human Adjudication の言葉"}, "人の確認・人の判断の印の言葉"),
        ]
        for extra, word in cases:
            with self.subTest(word=word, words=extra["words"]):
                rc, out, err = self.run_tool(**extra)
                self.assertRefuses((rc, out, err), word)
                self.assertNotIn("sample", err, "見つけた名前を断る文に写した")
                self.assertNotIn(SITE_IP, err, "見つけた宛先を断る文に写した")
        q = json.loads(json.dumps(self.QUESTION))
        q[0]["title"] = "MirumeAI/sample-repo の型"
        self.assertRefuses(self.run_tool(question=q), "決めること 1 の題 に、名前を出してよい Repository の一覧の外")
        q = json.loads(json.dumps(self.QUESTION))
        q[1]["options"][2]["text"] = f"宛先 {SITE_IP} に送る"
        self.assertRefuses(self.run_tool(question=q), "選べる形 2-c の文 に IP の形")

    def test_document_and_local_addresses_pass(self) -> None:
        """現場の値の検査と同じく、 文書用の番地と手元の番地は通す（#567）。"""
        q = json.loads(json.dumps(self.QUESTION))
        q[1]["options"][1]["text"] = ("127.0.0.1 の待ち受け・0.0.0.0 で全部の口・255.255.255.0・見本の 192.0.2.10・"
                                      "198.51.100.7・203.0.113.9")
        rc, out, err = self.run_tool(words="1-a 2-b", question=q)
        self.assertEqual(rc, 0, err)
        self.assertIn("→ 2-b: 127.0.0.1 の待ち受け", out)

    def test_names_that_may_be_shown_pass(self) -> None:
        q = json.loads(json.dumps(self.QUESTION))
        q[0]["title"] = "MirumeAI/development-docs#1133 と MirumeAI/.github の記録の型"
        q[0]["options"][1]["text"] = ("https://github.com/MirumeAI/GDM-inspection-engine/pull/7 と同じ形（版 v0.22.0）。"
                                      "道の `~/.cache/mirumeai/try/` と `~/MirumeAI/` と `C:\\MirumeAI/x` は名指しでない（#573）")
        rc, out, err = self.run_tool(question=q)
        self.assertEqual(rc, 0, err)
        self.assertIn("「MirumeAI/development-docs#1133 と MirumeAI/.github の記録の型」", out)

    def test_the_record_shape(self) -> None:
        bad = [
            ({"at": "2026/12/21 16:43"}, "at は"),
            ({"at": "2026-12-21 16:43 JST ごろ", "extra": 1}, "words・at・question の 3 つだけ"),
            ({"words": " "}, "words を、空でない文字"),
            ({"question": []}, "question は"),
            ({"question": [{"title": "x", "options": [{"id": "1-a", "text": "y"}]}]}, "2 つ以上の選べる形"),
            ({"question": [{"title": "x", "options": [{"id": "1-a", "text": "y"}, {"id": "1-A", "text": "z"}]}]},
             "重なっています"),
            ({"question": [{"title": "x", "options": [{"id": "ab", "text": "y"}, {"id": "1-b", "text": "z"}]}]},
             "選びの番号は"),
            ({"question": [{"title": "x", "options": [{"id": "1-a", "text": "y", "recommended": True},
                                                      {"id": "1-b", "text": "z", "recommended": True}]}]},
             "おすすめが 2 つ"),
            ({"question": [{"title": "x", "options": [{"id": "1-a", "text": "y", "recommended": "yes"},
                                                      {"id": "1-b", "text": "z"}]}]}, "recommended は"),
        ]
        for extra, word in bad:
            with self.subTest(word=word):
                self.assertRefuses(self.run_tool(**extra), word, code=2)
        self.assertEqual(self.run_tool(at="2026-12-21 16:43 JST ごろ")[0], 0)

    def test_the_time_must_be_real_and_not_ahead(self) -> None:
        """日時は形のほかに、 あり得る日時で、 今（日本時間）より 5 分（`AT_AHEAD`）を超えて先でないこと（#640）。 前は形だけを
        見て、 13 月・2 月 30 日と、 見積もった先の時刻も通した。 過去の日時は古くても通す（前からの記録の読み直し）。"""
        now = G.datetime.datetime(2026, 12, 24, 12, 0, 30, tzinfo=G.JST)
        with mock.patch.object(G, "_now", return_value=now):
            for at in ("2026-13-01 10:00 JST", "2026-12-32 10:00 JST", "2026-12-24 25:00 JST", "2026-12-24 24:00 JST",
                       "2026-12-24 10:60 JST", "2026-02-30 10:00 JST", "2026-02-29 10:00 JST", "0000-01-01 00:00 JST"):
                with self.subTest(at=at):
                    self.assertRefuses(self.run_tool(at=at), f"「{at[:16]}」はあり得ない日時です", code=2)
            for at in ("2026-12-24 12:06 JST", "2026-12-24 12:06 JST ごろ", "2026-12-25 00:00 JST", "2027-01-01 09:00 JST"):
                with self.subTest(at=at):
                    rc, out, err = self.run_tool(at=at)
                    self.assertRefuses((rc, out, err), f"「{at[:16]}」が、今（2026-12-24 12:00 JST）より 5 分を超えて先です",
                                       code=2)
                    self.assertIn("`date` で取った時刻", err)
            for at in ("2026-12-24 12:05 JST", "2026-12-24 12:00 JST ごろ", "2026-12-24 11:59 JST", "2024-02-29 10:00 JST",
                       "2020-01-01 00:00 JST", "2026-12-21 16:43 JST"):
                with self.subTest(at=at):
                    rc, out, err = self.run_tool(at=at)
                    self.assertEqual(rc, 0, err)
                    self.assertIn(f"- 日時: {at}\n", out)
        # 本当の時計でも、 遠い先の日時は断る（試験の日付によらない）
        self.assertRefuses(self.run_tool(at="9999-12-31 23:59 JST"), "5 分を超えて先です", code=2)
        self.assertEqual(G.AT_AHEAD, G.datetime.timedelta(minutes=5))

    def test_the_record_is_written_for_the_owner_only(self) -> None:
        path = self.dir / "decision.json"
        path.write_text(json.dumps({"words": "1-a", "at": "2026-12-21 16:43 JST", "question": self.QUESTION},
                                   ensure_ascii=False), encoding="utf-8")
        out = self.dir / "decision.md"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(G.main(["decision", "--record", str(path), "--out", str(out)]), 0)
        self.assertEqual(out.stat().st_mode & 0o777, 0o600)
        self.assertTrue(out.read_text(encoding="utf-8").startswith("利用者の決定（チャット）\n"))


# ---------------------------------------------------------------- 門の守りの穴（#593。 development-docs#1253 の M-1〜M-3）
def guard_change(w: World, files: dict) -> str:
    """作業 Branch に `files` を入れ（None は消す）、 Pull Request の head にする。"""
    w.head = put(w.wt, files, "x")
    w.pr()["headRefOid"] = w.head
    return w.head


def names_head(w: World, head: "str | None" = None) -> str:
    """この Pull Request と head（既定は今の head）を名指しした人の判断の言葉。"""
    return f"PR #7（head {(head or w.head)[:12]}）の merge を承認します"


#: 守りの境のファイルを変える Pull Request を、 作成者の読みだけで通したときの止まる文（#593 の M-1）
GUARD_STOP = "守りの境の変更は、作成者の読みだけで人の判断を省けません"


class GuardBoundaryTest(Base):
    """Pull Request の正味の差に守りの境のファイル（`GUARD_DIRS`・`GUARD_NAMES`）があれば、 作成者（と Reviewer）が当たらないと
    読んでも、 人の判断（applies: true と、 今の head を名指しした言葉）なしに門を通さない（#593 の M-1。 前は守りの境の照らしを
    main の取り込みの引き継ぎにしか使っていなかった）。"""

    def not_asked(self, w: World, hr: "dict | None" = None) -> "tuple[int, str, str]":
        return w.gate(**{**NOT_ASKED, "human_required": hr or author_only(False, False)})

    def fresh(self, name: str, **kw) -> World:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return World(Path(td.name), **kw)

    def test_guard_files_in_the_pull_request_need_the_human_judgment(self) -> None:
        for name, files in (("ガード", {".claude/hooks/guard-main.sh": "x\n"}),
                            ("設定", {".claude/settings.json": "{}\n"}),
                            ("Reviewer の定義", {".claude/agents/mirumeai-reviewer-a.md": "x\n"}),
                            ("写しの許し", {".ci-copy-allow": "a  # 理由\n"}),
                            ("検査の対象外", {"sub/.ci-ignore": "a\n"}),
                            ("守りの検査", {"scripts/ci/basic_checks.py": "x\n"}),
                            ("Core の守りの検査の試験", {"tests/ci/test_x.py": "x\n"}),
                            ("workflow", {".github/workflows/ci.yml": "on: push\n"}),
                            ("venv の道具", {"dev/make_venvs.py": "x\n"}),
                            ("据え付けの道具", {"deploy/bundle/install_venvs.py": "x\n"}),
                            ("ガードを入れる道具", {"install-user-hooks.py": "x\n"}),
                            ("大文字の違い", {".Claude/Hooks/guard-main.sh": "x\n"})):
            with self.subTest(name=name):
                w = self.fresh(name)
                guard_change(w, files)
                path = next(iter(files))
                # Reviewer を立てていない記録
                rc, out, err = self.not_asked(w)
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn("Pull Request の差（基準の main から head）に、守りの境のファイル（`gate_record.GUARD_DIRS`・"
                              f"`GUARD_NAMES`）が 1 個あります（`{path}`）。{GUARD_STOP}（道具は、一覧に当たるファイルを"
                              "「人の判断が要る変更」の守りの境に当たる物として扱う。#593）。applies を true にし、merge する "
                              "head を名指しした人の判断を取ってください", err)
                self.assertNotIn("gh pr merge", err)
                # Reviewer を立てた記録（作成者・A・B とも当たらないと読んだ）
                rc, out, err = w.gate(rounds=seen(w.head))
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn("守りの境の変更は、作成者と Reviewer の読みだけで人の判断を省けません", err)
                # 今の head を名指しした人の判断があれば通り、 門の記録に守りの境のファイルを書く
                rc, out, err = self.not_asked(w, author_only(True, False, names_head(w)))
                self.assertEqual(rc, 0, err)
                self.assertIn("当たるものとして扱う（作成者は当たらないと読んだが、人の判断に回した。Reviewer は立てていない）。", out)
                self.assertIn(f"\n\n守りの境のファイル（道具の照らし。#593）: Pull Request の差（基準の main から head）に 1 個"
                              f"（`{path}`）。道具は「人の判断が要る変更」の守りの境に当たる物として扱い、人の判断を求めた。\n", out)
                self.assertIn("・守りの境のファイル）は満たす。", out)
                self.assertTrue(err.strip().splitlines()[-1].endswith(f"--match-head-commit {w.head}"), err)
                rc, out, err = w.gate(rounds=seen(w.head), human_required=approve(names_head(w)))
                self.assertEqual(rc, 0, err)
                # 前の head を名指しした判断は使えない（判断の後に head が変わった）
                self.assertStops(self.not_asked(w, author_only(True, True, names_head(w, w.first))), "merge する head と違います")

    def test_removed_and_renamed_guard_files_count_too(self) -> None:
        # 消す・名前を変える（消すと足すに分けて、 前の道で見る）・ガードの dir の名前の symlink も当たる
        for name, files, shown in (("消す", {".claude/hooks/guard-main.sh": None}, "`.claude/hooks/guard-main.sh`"),
                                   ("外へ移す", {".claude/hooks/guard-main.sh": None, "notes/guard-main.sh": "g\n"},
                                    "`.claude/hooks/guard-main.sh`"),
                                   ("dir の名前の symlink", {".claude/hooks/guard-main.sh": None,
                                                           "x/dev": Link("../elsewhere")}, "`x/dev`")):
            with self.subTest(name=name):
                w = self.fresh(name)
                put(w.wt, {".claude/hooks/guard-main.sh": "g\n"}, "main の守り")
                git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
                git("fetch", "-q", "origin", cwd=w.wt)
                w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
                guard_change(w, files)
                rc, out, err = self.not_asked(w)
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn(GUARD_STOP, err)
                self.assertIn(shown, err)
                self.assertNotIn("notes/guard-main.sh", err)

    def test_pull_requests_without_guard_files_pass_as_before(self) -> None:
        # 人の判断が要らない Pull Request（版の PR・文書・ふつうのコード）は、 今どおり作成者の読みだけで通る
        for name, files in (("版の PR", {"pyproject.toml": 'version = "0.25.0"\n', "VERSION": "0.25.0\n"}),
                            ("文書", {"docs/guide.md": "x\n", "README.md": "x\n"}),
                            ("コード", {"src/app/settings_view.py": "x = 1\n", "tests/test_app.py": "x\n"}),
                            ("似た名前", {"devices/x.py": "x\n", "scripts/cid/x.py": "x\n", "my.claude/x": "x\n"})):
            with self.subTest(name=name):
                w = self.fresh(name)
                guard_change(w, files)
                rc, out, err = self.not_asked(w)
                self.assertEqual(rc, 0, err)
                self.assertIn("当たらない（作成者の読み。Reviewer は立てていない）。", out)
                self.assertNotIn("守りの境のファイル（道具の照らし", out)
                rc, out, err = w.gate(rounds=seen(w.head))
                self.assertEqual(rc, 0, err)

    def test_guard_files_only_from_main_still_carry_over_without_a_judgment(self) -> None:
        # main を取り込んだだけで、 守りの境のファイルが取り込んだ main の差にだけあるとき（Pull Request の正味の差には無い）は、
        # 今どおり人の判断なしに通る（取り込んだ守りの境の変更は、 それぞれの Pull Request の門を通った物。 #496）
        w = self.w
        real_canon(w)
        land(w, {".claude/hooks/guard-main.sh": "g\n", "scripts/ci/basic_checks.py": "s\n"}, 20, "main1")
        merge_main(w)
        rc, out, err = self.not_asked(w)
        self.assertEqual(rc, 0, err)
        self.assertIn("当たらない（作成者の読み。Reviewer は立てていない）。", out)
        self.assertNotIn("守りの境のファイル（道具の照らし", out)

    def test_customer_paths_are_not_shown(self) -> None:
        w = self.fresh("cust", repo=SECRET, wt_name=f"{SECRET}-wt")
        guard_change(w, {f".claude/hooks/{SECRET}.sh": "x\n"})
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record",
                             w.record(**NOT_ASKED, human_required=author_only(False, False)), "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が 1 個あります。" + GUARD_STOP, err)
        self.assertNotIn(SECRET, err)
        self.assertNotIn("alpha", err)
        target = w.base / "gate.md"
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record",
                             w.record(**NOT_ASKED, human_required=author_only(True, True, names_head(w))), "--out", target)
        self.assertEqual(rc, 0, err)
        self.assertIn("守りの境のファイル（道具の照らし。#593）: Pull Request の差（基準の main から head）に 1 個。",
                      target.read_text(encoding="utf-8"))
        self.assertNotIn(SECRET, out + err)


def standing(author: bool = True, **over) -> dict:
    """利用者の既定の承認を引いた、 Reviewer を立てていない記録の human_required（#661）。 `over` で standing の項を差し替える。"""
    return {"applies": True, "reason": "門の道具を変える（守りの境）。", "readings": {"author": author},
            "standing": {**G.STANDING, **over}}


#: 守りの網のファイルのある Pull Request で、 既定の承認を断る文（#661。 決定 64-1-a）
STANDING_STOP = ("守りの網そのものを変える Pull Request は、利用者の既定の承認で merge できません（決定 64-1-a。#661）。standing を"
                 "使わず、この Pull Request と merge する head を名指しした人の判断（adjudication）を取ってください")


class StandingTest(Base):
    """利用者の既定の承認（#661。 2026-12-25 の利用者の決定 64-1-a・64-2-a。 決まりは development-docs#1341）。 人の判断が要る
    変更で、 Pull Request と head を名指しした人の言葉の代わりに、 道具が固定して持つ既定の承認を引いて門の記録を作る。 固定と
    違う値・名指しの言葉との両方・Pull Request の正味の差に守りの網のファイルがある・門の記録の道具が今の正本と違う、 は断る。
    Reviewer の結果・In-PR の残りなどの照らしは、 既定の承認でも上書きしない。 名指しの言葉の形は今のまま。"""

    def setUp(self) -> None:
        super().setUp()
        real_canon(self.w)

    def fresh(self, **kw) -> World:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = World(Path(td.name), **kw)
        real_canon(w)
        return w

    def gate(self, w: "World | None" = None, **kw) -> "tuple[int, str, str]":
        return (w or self.w).gate(**{**NOT_ASKED, "human_required": standing(), **kw})

    def test_the_fixed_standing_approval(self) -> None:
        # 受ける既定の承認は、 道具の中に固定して持つ（利用者の言葉・日時・決まりの番号と、 決定の記録の置き場）
        self.assertEqual(G.STANDING, {"words": "64-1-a 64-2-a", "at": "2026-12-25 02:54 JST ごろ",
                                      "rule": "MirumeAI/development-docs#1341"})
        self.assertEqual(G.STANDING_RECORD, "MirumeAI/.github#661")

    def test_a_guard_change_merges_with_the_standing_approval(self) -> None:
        w = self.w
        guard_change(w, {"scripts/ci/basic_checks.py": "x\n", "docs/guide.md": "x\n"})
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        self.assertIn("### 人の判断が要る変更か\n\n当たる（作成者の読み。Reviewer は立てていない）。門の道具を変える（守りの境）。\n\n"
                      + G.standing_line() + "\n", out)
        self.assertIn("既定の承認（利用者の言葉のまま）: 「64-1-a 64-2-a」（2026-12-25 02:54 JST ごろ）。決まり "
                      "MirumeAI/development-docs#1341・決定の記録 MirumeAI/.github#661。", out)
        self.assertIn("Pull Request と head を名指しした人の判断の代わりに、**この既定の承認で merge する**。merge したことは"
                      "区切りの報告で知らせ、人は後から戻す Pull Request をいつでも頼める。", out)
        self.assertNotIn("人の判断（人の言葉のまま）", out)
        # 守りの境のファイルの照らしは今どおりで、 門の記録に書く
        self.assertIn("守りの境のファイル（道具の照らし。#593）: Pull Request の差（基準の main から head）に 1 個"
                      "（`scripts/ci/basic_checks.py`）。", out)
        self.assertIn("・守りの境のファイル・既定の承認〔固定と同じ・守りの網のファイルが無い・門の記録の道具が今の正本と同じ〕）"
                      "は満たす。", out)
        self.assertTrue(err.strip().splitlines()[-1].endswith(f"--match-head-commit {w.head}"), err)
        # 作成者が当たらないと読んで人の判断に回したときも、 既定の承認を引ける
        rc, out, err = self.gate(human_required=standing(author=False))
        self.assertEqual(rc, 0, err)
        self.assertIn("当たるものとして扱う（作成者は当たらないと読んだが、人の判断に回した。Reviewer は立てていない）。", out)
        self.assertIn(G.standing_line(), out)

    def test_the_standing_approval_does_not_override_the_other_conditions(self) -> None:
        w = self.w
        h = w.head
        hr = {"applies": True, "reason": "x", "readings": {"author": True, "a": True, "b": True},
              "standing": dict(G.STANDING)}
        rc, out, err = w.gate(rounds=seen(h), human_required=hr)
        self.assertEqual(rc, 0, err)
        self.assertIn(G.standing_line(), out)
        # Reviewer を立てた Pull Request の FAIL・BLOCKER・見ていない head は、 既定の承認でも止まる
        fail = {"result": "FAIL", "blocker": 1, "major": 0, "in_pr": 1}
        self.assertStops(w.gate(rounds=[{"name": "1 回目", "head": h, "a": ok(), "b": fail}], human_required=hr),
                         "Reviewer B の BLOCKER・MAJOR・IN-PR が 0 ではありません")
        self.assertStops(w.gate(rounds=seen(w.first), human_required=hr),
                         "Reviewer A の最後の結果が、merge する head を見ていません")
        # In-PR の残り・飛ばした試験の理由・人の確認の場面も今どおり
        self.assertStops(self.gate(follow_up={"in_pr": ["直す"]}), "In-PR の直しが残っています")
        self.assertStops(self.gate(rv=w.rv(skipped=1)), "飛ばした試験が 1 件")
        self.assertStops(self.gate(rv=w.rv(steps=EXPANSION_STEP)), "人の確認（Human Verification）が要る")
        # コメントに Reviewer の最後の報告があれば、 立てていない記録は既定の承認でも止まる
        w.pr()["comments"] = [report()]
        self.assertStops(self.gate(), "Reviewer の最後の報告の形")

    def test_guard_net_pull_requests_refuse_the_standing_approval(self) -> None:
        for name, files, shown in (
                ("ガード", {".claude/hooks/guard-main.sh": "x\n"}, ".claude/hooks/guard-main.sh"),
                ("設定", {".claude/settings.json": "{}\n"}, ".claude/settings.json"),
                ("Reviewer の定義", {".claude/agents/mirumeai-reviewer-a.md": "x\n"}, ".claude/agents/mirumeai-reviewer-a.md"),
                ("共通の command", {".claude/commands/pr.md": "x\n"}, ".claude/commands/pr.md"),
                ("雛形の中の設定", {"templates/x/.claude/settings.local.json": "{}\n"},
                 "templates/x/.claude/settings.local.json"),
                ("根の設定", {"settings.json": "{}\n"}, "settings.json"),
                ("門の記録の道具", {"scripts/ci/gate_record.py": "x\n"}, "scripts/ci/gate_record.py"),
                ("門の記録の道具の試験", {"scripts/ci/test_gate_record.py": "x\n"}, "scripts/ci/test_gate_record.py"),
                ("決まりの文書の入口", {"CLAUDE.md": "x\n"}, "CLAUDE.md"),
                ("Merge の門の決まり", {"02_github_workflow/pull_request_review.md": "x\n"},
                 "02_github_workflow/pull_request_review.md"),
                ("大文字の違い", {".Claude/Hooks/guard-main.sh": "x\n"}, ".Claude/Hooks/guard-main.sh"),
                ("ほかの変更と一緒", {"docs/guide.md": "x\n", "scripts/ci/gate_record.py": "x\n"}, "scripts/ci/gate_record.py")):
            with self.subTest(name=name):
                w = self.fresh()
                guard_change(w, files)
                rc, out, err = self.gate(w)
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn("Pull Request の正味の差（基準の main から head）に、既定の承認を断る守りの網のファイル"
                              "（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）が 1 個あります"
                              f"（`{shown}`）。" + STANDING_STOP, err)
                self.assertNotIn("gh pr merge", err)
                # この Pull Request と今の head を名指しした人の言葉なら、 今どおり通る
                rc, out, err = self.gate(w, human_required=author_only(True, True, names_head(w)))
                self.assertEqual(rc, 0, err)
                self.assertIn(f"人の判断（人の言葉のまま）: 「{names_head(w)}」", out)
                self.assertNotIn("既定の承認", out)

    def test_removed_and_renamed_guard_net_files_count_too(self) -> None:
        # 消す・名前を変える（消すと足すに分けて、 前の道で見る）・`.claude` の dir の名前の symlink も当たる
        for name, files, shown in (("消す", {"scripts/ci/gate_record.py": None}, "`scripts/ci/gate_record.py`"),
                                   ("外へ移す", {"scripts/ci/gate_record.py": None, "notes/gate.py": "g\n"},
                                    "`scripts/ci/gate_record.py`"),
                                   ("dir の名前の symlink", {"x/.claude": Link("../elsewhere")}, "`x/.claude`")):
            with self.subTest(name=name):
                w = self.fresh()
                put(w.wt, {"scripts/ci/gate_record.py": "g\n"}, "main の道具")
                git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
                git("fetch", "-q", "origin", cwd=w.wt)
                w.base_sha = git("rev-parse", "origin/main", cwd=w.wt)
                guard_change(w, files)
                rc, out, err = self.gate(w)
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn(STANDING_STOP, err)
                self.assertIn(shown, err)
                self.assertNotIn("notes/gate.py", err)

    def test_the_rules_of_development_docs_are_only_for_that_repository(self) -> None:
        files = {"CLAUDE.md": "x\n", "02_github_workflow/pull_request_review.md": "x\n",
                 "templates/customer-project/customer-profile.yaml": "x\n", "README.md": "x\n"}
        for repo, want in (("development-docs", ["02_github_workflow/pull_request_review.md", "CLAUDE.md",
                                                 "templates/customer-project/customer-profile.yaml"]),
                           (".github", ["templates/customer-project/customer-profile.yaml"]),
                           ("GDM-inspection", ["templates/customer-project/customer-profile.yaml"])):
            with self.subTest(repo=repo):
                w = self.fresh(repo=repo)
                guard_change(w, files)
                self.assertEqual(G.standing_held(w.wt, w.slug, w.base_sha, w.head), want)
        # 案件の宣言を変える Pull Request は、 人の確認の場面として門の手前で止まる（既定の承認でも）
        w = self.fresh()
        guard_change(w, {"customer-profile.yaml": "x\n"})
        self.assertStops(self.gate(w), "人の確認（Human Verification）が要るので、この道具の外です")

    def test_values_other_than_the_fixed_ones_are_refused(self) -> None:
        fixed = ("（言葉「64-1-a 64-2-a」・日時「2026-12-25 02:54 JST ごろ」・決まり MirumeAI/development-docs#1341。"
                 "決定の記録 MirumeAI/.github#661）と違います。")
        for key, value in (("words", "64-1-a"), ("words", "64-1-a 64-2-a "), ("words", "64-1-ａ 64-2-a"),
                           ("words", "64-1-b 64-2-a"), ("at", "2026-12-25 02:55 JST ごろ"), ("at", "2026-12-25 02:54 JST"),
                           ("rule", "MirumeAI/development-docs#1340"), ("rule", "#1341")):
            with self.subTest(key=key, value=value):
                rc, out, err = self.gate(human_required=standing(**{key: value}))
                self.assertEqual((rc, out), (2, ""), err)
                self.assertIn(f"standing の {key} が、道具が固定して持つ既定の承認{fixed}", err)
                self.assertIn("既定の承認は固定の物と同じときだけ受けます（固定を変えるのは、この道具を変える Pull Request だけ）", err)
        for value in (None, "64-1-a 64-2-a", [], {}, {"words": G.STANDING["words"], "at": G.STANDING["at"]},
                      {**G.STANDING, "record": "MirumeAI/.github#661"}, {**G.STANDING, "at": None},
                      {**G.STANDING, "words": ["64-1-a", "64-2-a"]}):
            with self.subTest(value=value):
                hr = standing()
                hr["standing"] = value
                self.assertStops(self.gate(human_required=hr), "standing は words（利用者の言葉）・at（日時）・rule"
                                 "（決まりの番号）の 3 つを文で書いてください", 2)

    def test_the_named_judgment_and_the_standing_approval_are_not_mixed(self) -> None:
        w = self.w
        both = standing()
        both["adjudication"] = {"words": names_head(w), "at": "2026-12-15 13:00（チャット）"}
        self.assertStops(self.gate(human_required=both), "human_required に adjudication（Pull Request と head を名指しした"
                         "人の言葉）と standing（利用者の既定の承認）の両方があります。どちらか 1 つだけを書いてください（#661）", 2)
        # 当たらない記録の既定の承認・当たる記録でどちらも無い形は止まる
        off = standing()
        off["applies"] = False
        none = standing()
        del none["standing"]
        for hr in (off, none):
            with self.subTest(hr=hr):
                self.assertStops(self.gate(human_required=hr), "human_required は applies・reason・readings（当たるときは "
                                 "adjudication か standing のどちらか 1 つも）で書いてください", 2)
        # 名指しの人の言葉の形は今のまま通り、 門の記録も今のまま
        rc, out, err = self.gate(human_required=author_only(True, True, names_head(w)))
        self.assertEqual(rc, 0, err)
        self.assertIn(f"人の判断（人の言葉のまま）: 「{names_head(w)}」（2026-12-15 13:00（チャット））。言葉が名指しした "
                      f"Pull Request #7 と head `{w.head[:12]}` は、merge する head と同じ（判断の後に head は変わっていない）。\n",
                      out)
        self.assertNotIn("既定の承認", out)
        # 既定の承認の言葉を名指しの言葉の欄に書いても、 名指しの照らしで止まる（取り違えない）
        self.assertStops(self.gate(human_required=author_only(True, True, G.STANDING["words"])), "#番号")

    def test_a_gate_tool_other_than_the_canonical_main_refuses_the_standing_approval(self) -> None:
        # 固定を戻した・狭めた後の古い clone の道具で、 前の固定を受けない
        real_canon(self.w, b"# old\n")
        self.assertStops(self.gate(), "既定の承認（standing）を引きます（#661）。そのときは、門の記録の道具"
                         "（`scripts/ci/gate_record.py`）が今の正本（MirumeAI/.github の main）と同じことを求めますが、")
        # 名指しの人の言葉は今どおり（引き継ぎの無いときは、 道具の照らしを求めない）
        rc, out, err = self.gate(human_required=author_only(True, True, names_head(self.w)))
        self.assertEqual(rc, 0, err)

    def test_the_standing_approval_does_not_name_a_head(self) -> None:
        # 既定の承認は head を名指ししないので、 main を取り込んだ head でも、 人の判断の引き継ぎなしに通る
        w = self.w
        take_main(w, {"m.txt": "m\n"}, "main1")
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        self.assertIn(G.standing_line(), out)
        self.assertNotIn("取り込みだけの head の変化の引き継ぎ", out)

    def test_customer_paths_are_not_shown(self) -> None:
        w = self.fresh(repo=SECRET, wt_name=f"{SECRET}-wt")
        guard_change(w, {f".claude/hooks/{SECRET}.sh": "x\n"})
        rc, out, err = w.run("gate", w.wt, "--pr", 7, "--rv-log", w.rv(), "--record",
                             w.record(**NOT_ASKED, human_required=standing()), "--out", w.base / "gate.md")
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）が 1 個あります。"
                      "守りの網そのものを変える Pull Request は", err)
        self.assertNotIn(SECRET, err)
        self.assertNotIn("alpha", err)


class GuardCopyTest(unittest.TestCase):
    """写しの同期の Pull Request を今の門（`--record`）で通すとき（照らしが外れた・Reviewer を立てた）の守りの境の写し
    （#593 の M-1。 development-docs の `02_github_workflow/pull_request_review.md` の同期の行）。 Reviewer を立てないときは、
    写しの部分も中身で表に当てはめるので人の判断が要る。 Reviewer を立てたときは、 正本の main と道・mode・中身まで同じで
    `.ci-copy-allow` に無い写しだけを、 写しの部分として外す。 `gate --sync` は今のまま。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.td = Path(td.name)
        self.n = 0

    def world(self, **kw) -> SyncWorld:
        self.n += 1
        return SyncWorld(self.td / f"w{self.n}", **kw)

    def asked(self, w: SyncWorld, **kw) -> "tuple[int, str, str]":
        return w.gate(rounds=seen(w.head), **kw)

    def test_the_sync_gate_is_unchanged(self) -> None:
        # 写しの同期の照らしが通れば、 守りの境の写し（据え付けの道具・ガード）でも今どおり人の判断を省く
        w = self.world()
        w.change({GUARD: "g2\n"})
        rc, out, err = w.sync()
        self.assertEqual(rc, 0, err)
        self.assertIn("省く（写しの同期・道具の照らし）", out)

    def test_without_reviewers_the_copies_need_the_judgment(self) -> None:
        w = self.world()
        rc, out, err = w.gate(**NOT_ASKED, human_required=author_only(False, False))
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn(f"守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が 1 個あります（`{COPY}`）。{GUARD_STOP}",
                      err)
        rc, out, err = w.gate(**NOT_ASKED, human_required=author_only(True, True, names_head(w)))
        self.assertEqual(rc, 0, err)

    def test_with_reviewers_copies_equal_to_the_canonical_main_are_the_copy_part(self) -> None:
        # 置き換え（据え付けの道具・ガード）と、 足す写し（main に無い写しを正本の中身で足す）
        for name, main_files, change, paths in (
                ("置き換え", None, {COPY: "v2\n", GUARD: "g2\n"}, (GUARD, COPY)),
                ("足す", {TOOL: None}, {TOOL: "t1\n"}, (COPY, TOOL))):
            with self.subTest(name=name):
                w = self.world(main_files=main_files)
                w.change(change)
                rc, out, err = self.asked(w)
                self.assertEqual(rc, 0, err)
                shown = "・".join(f"`{p}`" for p in sorted(paths))
                self.assertIn(f"守りの境のファイルの写し（道具の照らし。#593）: {len(paths)} 個（{shown}）は、正本の写し"
                              f"（`copy_sync_check.SHARED`）で、今の正本の固定の印の commit `{w.canon[:12]}` の同じ道と mode・中身まで同じで、"
                              "この Repository の `.ci-copy-allow` に無く、Reviewer を立てたので、写しの部分として"
                              "「人の判断が要る変更」の表から外した", out)
                self.assertIn("当たらない（作成者・A・B の読みが同じ）。", out)
                self.assertNotIn("守りの境のファイル（道具の照らし。#593）: Pull Request の差", out)

    def test_with_reviewers_other_guard_changes_still_need_the_judgment(self) -> None:
        cases = (
            ("正本と違う中身", None, {COPY: "v3\n"}, COPY),
            ("消す", None, {COPY: None}, COPY),
            ("写しでない守りの境", None, {".ci-copy-allow": "# 理由だけ\n"}, ".ci-copy-allow"),
            ("意図して違える写し", {".ci-copy-allow": f"{COPY}  # 理由\n"}, {}, COPY),
            ("正本に無い写し", None, {ABSENT: "d2\n"}, ABSENT))
        for name, main_files, change, path in cases:
            with self.subTest(name=name):
                w = self.world(main_files=main_files)
                if change:
                    w.change(change)
                rc, out, err = self.asked(w)
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn(GUARD_STOP.replace("作成者の", "作成者と Reviewer の"), err)
                self.assertIn(f"`{path}`", err.split("個あります")[1].split("。")[0] if "個あります" in err else err)
        # mode だけ違う写し
        w = self.world()
        (w.wt / COPY).chmod(0o755)
        w.change({})
        rc, out, err = self.asked(w)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn(f"（`{COPY}`）。", err)
        # 照らしの道具が正本の main と違うときは、 写しの部分として外さない
        w = self.world()
        w.advance_canon({"scripts/ci/copy_sync_check.py": "# 別の道具\n"}, "写しの一覧を変える (#15)")
        rc, out, err = self.asked(w, rv=w.rv())
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn(GUARD_STOP.replace("作成者の", "作成者と Reviewer の"), err)
        # 人の判断があれば通る
        w = self.world()
        w.change({COPY: "v3\n"})
        rc, out, err = self.asked(w, human_required=approve(names_head(w)))
        self.assertEqual(rc, 0, err)

    def test_the_canonical_repository_has_no_copies(self) -> None:
        # 正本（`MirumeAI/.github`）の Pull Request は写しの部分として外さない（正本の中身そのもの）
        w = self.world(repo=".github")
        rc, out, err = self.asked(w)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn(f"（`{COPY}`）。" + GUARD_STOP.replace("作成者の", "作成者と Reviewer の"), err)


class LastRoundTest(Base):
    """Reviewer の最後の結果は、 回の並びでなく見た head で決める（#593 の M-2）。 merge する head を見た回が 1 つでもあれば、
    その回を使い、 前の head を見た結果は、 merge する head を見た回が無いときだけ、 取り込みだけの head の変化の照らしで
    引き継ぐ（今の照らしは変えない）。"""

    FAIL = {"result": "FAIL", "blocker": 1, "major": 0, "in_pr": 1}

    def setUp(self) -> None:
        super().setUp()
        real_canon(self.w)
        self.prev, self.h = take_main(self.w, {"m.txt": "x\n"}, "main1")

    def test_a_fail_on_the_merge_head_is_not_hidden_by_an_earlier_head(self) -> None:
        for role in ("a", "b"):
            with self.subTest(role=role):
                rounds = [{"name": "merge する head", "head": self.h, "a": ok(), "b": ok(), role: self.FAIL},
                          {"name": "前の head", "head": self.prev, "a": ok(), "b": ok()}]
                self.assertStops(self.w.gate(rounds=rounds),
                                 f"Reviewer {role.upper()} の BLOCKER・MAJOR・IN-PR が 0 ではありません")
        # 前の head を見た回が merge する head を見た回の前でも同じ
        rounds = [{"name": "前の head", "head": self.prev, "a": ok(), "b": ok()},
                  {"name": "merge する head", "head": self.h, "a": self.FAIL, "b": ok()}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer A の BLOCKER・MAJOR・IN-PR が 0 ではありません")

    def test_a_pass_on_the_merge_head_is_used_without_carrying_over(self) -> None:
        rounds = [{"name": "merge する head", "head": self.h, "a": ok(), "b": ok()},
                  {"name": "前の head", "head": self.prev, "a": self.FAIL, "b": self.FAIL}]
        rc, out, err = self.w.gate(rounds=rounds)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("取り込みだけの head の変化の引き継ぎ（#455", out)

    def test_a_role_without_a_round_on_the_merge_head_carries_over_from_the_previous_head(self) -> None:
        # A は merge する head を見た回、 B は前の head を見た回だけ（B だけを引き継ぐ）
        rounds = [{"name": "前の head", "head": self.prev, "a": self.FAIL, "b": ok()},
                  {"name": "merge する head", "head": self.h, "a": ok()}]
        rc, out, err = self.w.gate(rounds=rounds)
        self.assertEqual(rc, 0, err)
        self.assertIn("- 引き継いだもの: Reviewer B の結果（前に確かめた head の物）\n", out)
        # 前の head を見た回の中では、 並びの後の物（同じ head の確かめ直し）
        rounds = [{"name": "前の head", "head": self.prev, "a": ok(), "b": ok()},
                  {"name": "前の head の確かめ直し", "head": self.prev, "a": ok(), "b": self.FAIL}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer B の BLOCKER・MAJOR・IN-PR が 0 ではありません")
        # merge する head も前の head も見ていない（もっと前の head だけ）
        rounds = [{"name": "前の前", "head": self.w.first, "a": ok(), "b": ok()}]
        self.assertStops(self.w.gate(rounds=rounds), "Reviewer A の最後の結果が、merge する head を見ていません")

    def test_rounds_on_the_same_head_keep_the_order(self) -> None:
        # 同じ head を見た回が 2 つ以上なら、 今どおり並びの後の物（引き継いだ MAJOR の確かめ直しなど）
        rounds = [{"name": "1 回目", "head": self.h, "a": {"result": "FAIL", "blocker": 0, "major": 1, "in_pr": 1}, "b": ok()},
                  {"name": "確かめ直し", "head": self.h, "a": ok("PASS WITH FOLLOW-UP"), "b": ok()}]
        self.assertEqual(self.w.gate(rounds=rounds)[0], 0)
        self.assertStops(self.w.gate(rounds=list(reversed(rounds))), "Reviewer A の BLOCKER・MAJOR・IN-PR が 0 ではありません")


def report(result: str = "FAIL", blocker: int = 0, major: int = 1, in_pr: int = 1, **over) -> dict:
    """Reviewer の最後の報告のコメント（gh の `pr view --json comments` の項の形）。"""
    body = (f"## Reviewer A（Correctness）\n\n見た head: {'1' * 40}\n\n- External Task: なし\n\n"
            f"Result: {result}\nBLOCKER: {blocker}\nMAJOR: {major}\nIN-PR REQUIRED FIXES: {in_pr}\n")
    return {"body": body, "authorAssociation": "MEMBER", "isMinimized": False, **over}


class ReviewerReportTest(Base):
    """Pull Request のコメントに Reviewer の最後の報告の形（4 行）があれば、 Reviewer を立てた Pull Request として扱い、
    `reviews: "not_requested"` と写しの同期の形を断る（#593 の M-3。 development-docs#1067）。"""

    def not_asked(self) -> "tuple[int, str, str]":
        return self.w.gate(**{**NOT_ASKED, "human_required": author_only(False, False)})

    def test_a_report_in_the_comments_refuses_not_requested(self) -> None:
        forms = {
            "そのまま": report(),
            "PASS": report("PASS", 0, 0, 0),
            "PASS WITH FOLLOW-UP": report("PASS WITH FOLLOW-UP", 0, 0, 0),
            "箇条書きと太字": {"body": "- **Result:** FAIL\n- **BLOCKER:** 0\n- **MAJOR:** 1\n- **IN-PR REQUIRED FIXES:** 1\n"},
            "引用と code": {"body": "> Result: PASS\n> BLOCKER: 0\n> `MAJOR: 0`\n> IN-PR REQUIRED FIXES: 0\n"},
            "code の塊": {"body": "```text\nResult: PASS\nBLOCKER: 0\nMAJOR: 0\nIN-PR REQUIRED FIXES: 0\n```\n"},
            "全角と小文字": {"body": "result：ＰＡＳＳ\nblocker： ０\nmajor :0\nin-pr required fixes: 0\n"},
            "隠したコメント": report(isMinimized=True),
            "外の人のコメント": report(authorAssociation="NONE"),
        }
        for name, comment in forms.items():
            with self.subTest(name=name):
                self.w.pr()["comments"] = [{"body": "ほかのコメント", "authorAssociation": "MEMBER"}, comment]
                rc, out, err = self.not_asked()
                self.assertEqual((rc, out), (1, ""), err)
                self.assertIn("Pull Request のコメントに、Reviewer の最後の報告の形（`Result:`・`BLOCKER:`・`MAJOR:`・"
                              "`IN-PR REQUIRED FIXES:` の 4 行）が 1 個あるのに、記録が reviews: \"not_requested\" です。"
                              "Reviewer を立てて結果が出た Pull Request は、人が頼んだか・頼みを取り下げたかに関わらず立てた "
                              "Pull Request として扱います。reviews を \"requested\" にし、立てた Reviewer の結果を rounds に"
                              "書いてください", err)
                self.assertNotIn("gh pr merge", err)
                # 立てた記録なら、 今どおり Reviewer の結果を照らして通る
                self.assertEqual(self.w.gate()[0], 0)
        self.w.pr()["comments"] = [report(), report("PASS", 0, 0, 0)]
        self.assertIn("4 行）が 2 個ある", self.not_asked()[2])

    def test_comments_without_the_four_lines_pass(self) -> None:
        h = self.w.head
        rc, request, err = self.w.run("review", self.w.wt, "--pr", 7, "--issue", 6, "--role", "a", "--rv-log", self.w.rv())
        self.assertEqual(rc, 0, err)
        rc, gate_record, err = self.w.gate()
        self.assertEqual(rc, 0, err)
        for name, body in (("報告の 3 行だけ", "Result: PASS\nBLOCKER: 0\nMAJOR: 0\n"),
                           ("決まりの雛形", "Result: PASS / PASS WITH FOLLOW-UP / FAIL のどれか 1 つ\nBLOCKER: <数>\nMAJOR: <数>\n"
                                           "IN-PR REQUIRED FIXES: <数>\n"),
                           ("行の中ほど", "直した: Result: PASS・BLOCKER: 0・MAJOR: 0・IN-PR REQUIRED FIXES: 0\n"),
                           ("Reviewer への頼み", request),
                           ("門の記録", gate_record),
                           ("ほかの言葉", "Results: PASSED\nBLOCKERS: 0\nMAJOR: 0\nIN-PR REQUIRED FIXES: 0\n")):
            with self.subTest(name=name):
                self.w.pr()["comments"] = [{"body": body, "authorAssociation": "MEMBER", "isMinimized": False}]
                rc, out, err = self.not_asked()
                self.assertEqual(rc, 0, err)
                self.assertIn(f"- merge する head: `{h}`", out)

    def test_comments_must_be_readable(self) -> None:
        for value in (None, "x", {"body": "x"}):
            with self.subTest(value=value):
                self.w.pr()["comments"] = value
                self.assertStops(self.not_asked(), "gh で Pull Request のコメントを読めません", 2)
        self.w.pr()["comments"] = [None, "x", {"body": None}]
        self.assertEqual(self.not_asked()[0], 0)
        self.assertIn(["pr", "view", "7", "--json", "url,state,headRefOid,baseRefName,isDraft,comments"], self.w.db["calls"])

    def test_a_report_on_a_sync_pull_request_falls_back(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = SyncWorld(Path(td.name))
        w.pr()["comments"] = [report("PASS", 0, 0, 0)]
        rc, out, err = w.sync()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("写しの同期の照らしが通りません: Pull Request のコメントに、Reviewer の最後の報告の形（`Result:`・"
                      "`BLOCKER:`・`MAJOR:`・`IN-PR REQUIRED FIXES:` の 4 行）が 1 個あります。Reviewer を立てた写しの同期の "
                      "Pull Request は、この形に当たらず、`--record` で立てた Reviewer の結果を照らします", err)
        w.pr()["comments"] = []
        self.assertEqual(w.sync()[0], 0)


class PinGateTest(Base):
    """ほかの Repository の門は、 記録の正本の commit を今の正本の main の固定の印と比べ、 merge の命令は印のファイルを照らす。
    固定の外の記録と、 前の版の道具の記録（ref が origin/main）は門に使わない（#605。 development-docs#1253 の決定 21-1-a・
    21-4-a）。 `MirumeAI/.github` 自身の Pull Request は今までどおり正本の main と照らす。"""

    def test_a_record_outside_the_pin_is_not_used(self) -> None:
        for ref in ("origin/main", "固定の外:origin/main", "固定の外:main", "main"):
            with self.subTest(ref=ref):
                self.assertStops(self.w.gate(rv=self.w.rv(ref=ref)), "固定の印の版（「固定」）ではありません")
        self.assertEqual(self.w.gate()[0], 0)

    def test_main_moving_without_the_pin_does_not_ask_for_a_new_check(self) -> None:
        self.w.db["canonical"], self.w.db["pin"] = "c" * 40, "a" * 40
        rc, out, err = self.w.gate()
        self.assertEqual(rc, 0, err)
        self.assertNotIn("- 正本の進み（#455）", out)
        cmd = err.strip().splitlines()[-1]
        self.assertIn('[ "$(gh api repos/MirumeAI/.github/contents/scripts/ci/CANONICAL_PIN --jq .sha)"'
                      f' = "{pin_blob("a" * 40)}" ]', cmd)
        self.assertNotIn("repos/MirumeAI/.github/commits/main", cmd)
        # 印は、 門の道具が読んだ今の正本の main の commit で読む（2 つの読みの間に main が動いても食い違わない）
        self.assertIn(["api", f"{G.PIN_CONTENTS}?ref={'c' * 40}"], self.w.db["calls"])

    def test_the_pin_must_be_readable_and_well_formed(self) -> None:
        self.w.db["pin_missing"] = True
        self.assertStops(self.w.gate(), "固定の印（`scripts/ci/CANONICAL_PIN`）を gh で読めません", code=2)
        del self.w.db["pin_missing"]
        for raw in ("A" * 40 + "\n", "a" * 40, "a" * 40 + "\n\n", "a" * 39 + "\n", " " + "a" * 40 + "\n"):
            with self.subTest(raw=raw):
                self.w.db["pin_raw"] = raw
                self.assertStops(self.w.gate(), "固定の印（`scripts/ci/CANONICAL_PIN`）の形が違います")
        del self.w.db["pin_raw"]
        self.w.db["pin_sha"] = "0" * 40
        self.assertStops(self.w.gate(), "中身と blob の名前が合いません", code=2)

    def test_the_record_and_the_summary_keep_their_shape(self) -> None:
        """記録の行の形は変えない（正本の ref の欄に「固定」が入るだけ。 #605）。 前の版の道具の記録の行も、 形としては読める。"""
        line = self.w.line(self.w.head)
        m = G.RECORD.match(line)
        self.assertIsNotNone(m)
        self.assertEqual((m["canon_slug"], m["canon_ref"], m["canon"], m["same"]),
                         ("MirumeAI/.github", "固定", "a" * 12, "正本と同じ"))
        old = G.RECORD.match(self.w.line(self.w.head, ref="origin/main"))
        self.assertEqual(old["canon_ref"], "origin/main")

    def test_the_canonical_repository_still_follows_main(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = World(Path(td.name), repo=".github")
        w.db["pin"] = "f" * 40                  # .github 自身の Pull Request は印を読まない
        rc, out, err = w.gate()
        self.assertEqual(rc, 0, err)
        cmd = err.strip().splitlines()[-1]
        self.assertIn(f'[ "$(gh api repos/MirumeAI/.github/commits/main --jq .sha)" = "{w.canon}" ]', cmd)
        self.assertNotIn("CANONICAL_PIN", cmd)
        self.assertFalse([c for c in w.db["calls"] if pin_read(c)])
        w.db["canonical"] = "c" * 40
        rc, out, err = w.gate()
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("正本（MirumeAI/.github の main）が検査の後に進みました", err)


class PinBumpTest(unittest.TestCase):
    """固定の印を上げる Pull Request（#605。 development-docs#1253 の決定 21-2-a）。 `gate` は、 印のファイルだけの差を、 上げる
    範囲の守りの境のファイルで照らし、 `pin-bump` は印のファイルと本文の節を作る（git と GitHub へは書き込まない）。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = self.w = World(Path(td.name), repo=".github")
        git("switch", "-q", "main", cwd=w.wt)
        self.p0 = put(w.wt, {G.CP.AWARE_REL: "aware\n"}, "固定を知る (#1)")
        self.p1 = put(w.wt, {"README.md": "r\n"}, "文書を直す (#2)")
        self.p2 = put(w.wt, {"scripts/ci/basic_checks.py": "b\n"}, "検査を直す (#3)")
        self.m = put(w.wt, {G.CP.PIN_REL: f"{self.p0}\n"}, "印を置く (#4)")
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
        git("fetch", "-q", "origin", cwd=w.wt)
        w.base_sha = self.m
        git("switch", "-q", "-C", "feature/7-x", "origin/main", cwd=w.wt)

    def bump(self, to: str) -> None:
        w = self.w
        w.head = put(w.wt, {G.CP.PIN_REL: f"{to}\n"}, f"印を上げる {to[:7]}")
        w.first = w.head
        git("push", "-q", "-f", "origin", "HEAD:refs/heads/feature/7-x", cwd=w.wt)
        w.pr()["headRefOid"] = w.head

    def gate(self, applies: bool = False, words: "str | None" = None):
        w = self.w
        hr = author_only(applies, applies, words)
        return w.gate(**NOT_ASKED, human_required=hr)

    def test_a_bump_without_guard_files_in_the_range_needs_no_judgment(self) -> None:
        self.bump(self.p1)
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        self.assertIn(f"- 固定の印を上げる Pull Request（#605。development-docs#1253 の決定 21-2-a。道具が照らした）: "
                      f"`scripts/ci/CANONICAL_PIN` を `{self.p0[:12]}` から `{self.p1[:12]}` へ", out)
        self.assertIn("守りの境のファイル 0 個。", out)
        self.assertNotIn("守りの境のファイル（道具の照らし。#593）", out)

    def test_a_bump_with_guard_files_in_the_range_needs_a_judgment(self) -> None:
        self.bump(self.p2)
        self.assertStops(self.gate(), "守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が 1 個あります")
        rc, out, err = self.gate(True, f"PR #7（head {self.w.head[:12]}）の merge を承認します")
        self.assertEqual(rc, 0, err)
        self.assertIn("守りの境のファイル 1 個（`scripts/ci/basic_checks.py`）", out)

    def test_an_earlier_bump_in_the_range_is_not_a_guard_file(self) -> None:
        w = self.w
        git("switch", "-q", "main", cwd=w.wt)
        p3 = put(w.wt, {"SUPPORT.md": "s\n"}, "案内を直す (#5)")
        w.base_sha = put(w.wt, {G.CP.PIN_REL: f"{self.p2}\n"}, "印を上げる (#6)")
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
        git("fetch", "-q", "origin", cwd=w.wt)
        git("switch", "-q", "-C", "feature/7-x", "origin/main", cwd=w.wt)
        self.bump(p3)              # 範囲は p2..p3（前に印を上げた commit の印のファイルの変化を含む）
        rc, out, err = self.gate()
        self.assertEqual(rc, 0, err)
        self.assertIn("守りの境のファイル 0 個。", out)

    def test_a_bump_backwards_or_off_main_stops(self) -> None:
        w = self.w
        git("switch", "-q", "-C", "side", self.p0, cwd=w.wt)
        side = put(w.wt, {"x.txt": "x\n"}, "main でない")
        git("switch", "-q", "feature/7-x", cwd=w.wt)
        self.bump(side)
        self.assertStops(self.gate(True, "x"), "基準の main の祖先ではありません")
        git("switch", "-q", "-C", "feature/7-x", "origin/main", cwd=w.wt)
        old = put(w.wt, {G.CP.PIN_REL: f"{self.p1}\n"}, "印を上げる")
        git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=w.wt)
        git("fetch", "-q", "origin", cwd=w.wt)
        w.base_sha = old
        self.bump(self.p0)
        self.assertStops(self.gate(True, "x"), f"前の固定 `{self.p1[:12]}` の子孫ではありません")

    def test_a_pull_request_with_more_than_the_pin_is_not_a_bump(self) -> None:
        w = self.w
        put(w.wt, {G.CP.PIN_REL: f"{self.p1}\n"}, "印")
        w.head = put(w.wt, {"README.md": "x\n"}, "ほか")
        git("push", "-q", "-f", "origin", "HEAD:refs/heads/feature/7-x", cwd=w.wt)
        w.pr()["headRefOid"] = w.head
        # 印のファイルは守りの境（scripts/ci/）なので、 ほかの差と一緒なら今までどおり人の判断に回す
        self.assertStops(self.gate(), "守りの境のファイル")

    def run_bump(self, *argv):
        with mock.patch.object(G, "CANON_REPO", re.compile(".")):
            return self.w.run("pin-bump", self.w.wt, *argv)

    def test_the_bump_command_writes_the_pin_and_the_body(self) -> None:
        out_file = self.w.base / "bump.md"
        rc, out, err = self.run_bump("--to", self.p2, "--out", out_file)
        self.assertEqual(rc, 0, err)
        self.assertEqual((self.w.wt / G.CP.PIN_REL).read_text(), f"{self.p2}\n")
        body = out_file.read_text(encoding="utf-8")
        self.assertIn(f"- 前の固定: `{self.p0}` → 新しい固定: `{self.p2}`", body)
        self.assertIn("  - #2 文書を直す\n  - #3 検査を直す\n", body)
        self.assertIn("正本の検査が読む物（`gate_record.CANON_NOT_READ` の外）: 1 個（`scripts/ci/basic_checks.py`）", body)
        self.assertIn("**人の判断が要る変更に当たる**", body)
        # git に書き込まない（commit しない）・GitHub に書き込まない
        self.assertEqual(git("status", "--porcelain", cwd=self.w.wt), f"M {G.CP.PIN_REL}")
        self.assertEqual(self.w.db["calls"], [])

    def test_the_bump_command_refuses_what_it_should_not_write(self) -> None:
        self.assertEqual(self.run_bump("--to", self.p0)[0], 1)
        git("switch", "-q", "main", cwd=self.w.wt)
        rc, _, err = self.run_bump()
        self.assertEqual(rc, 2, err)
        self.assertIn("main か Branch の無い作業ツリーでは書きません", err)
        git("switch", "-q", "feature/7-x", cwd=self.w.wt)
        rc, _, err = self.w.run("pin-bump", self.w.wt)        # origin が MirumeAI/.github でない
        self.assertEqual(rc, 2, err)
        self.assertEqual((self.w.wt / G.CP.PIN_REL).read_text(), f"{self.p0}\n", "止めたときは書かない")

    def test_the_default_bump_is_to_origin_main(self) -> None:
        rc, out, err = self.run_bump()
        self.assertEqual(rc, 0, err)
        self.assertEqual((self.w.wt / G.CP.PIN_REL).read_text(), f"{self.m}\n")
        self.assertIn("  - #4 印を置く\n", out)
        # 範囲の印のファイルの変化（前の印を置いた commit）は守りの境に数えない
        self.assertIn("守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）: 1 個（`scripts/ci/basic_checks.py`）", out)

    def assertStops(self, got, word: str, code: int = 1) -> None:
        rc, out, err = got
        self.assertEqual(rc, code, err)
        self.assertEqual(out, "")
        self.assertIn(word, err)


if __name__ == "__main__":
    unittest.main()
