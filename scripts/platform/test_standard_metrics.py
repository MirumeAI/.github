#!/usr/bin/env python3
"""物差しを数える道具（`standard_metrics.py`）の試験（MirumeAI/development-docs#967。 #518）。

**ネットワークを使わない。** GitHub の答えは、 道ごとの作り物の JSON（`FakeGh`）に差し替える。 知らない道を読んだら
落ちる（数え方が読む所を黙って増やさない）。 確かめること: 物差しごとの数え方・期間の境（日本の時刻）・頁の読み終わり・
顧客 Repository の名前と題・Branch の名前・記録の名前と道を出さないこと・記号は別名のファイルから読み、 付けないこと・
数えられない物差しと所を推し量らないこと・GitHub へは `gh api <道>` だけで読むこと。

作り物の顧客 Repository の名前・題は、 実在しない物（`customer-example-*`・`題に入れた語*`）にする。
"""
from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import standard_metrics as M  # noqa: E402

JST = M.JST
ORG = M.ORG
NOW = datetime(2026, 12, 17, 18, 0, tzinfo=JST)
NF = object()   # 404 を返す道の印

ALPHA = "customer-example-alpha"   # 記号 c2（名前の abc 順では先でも、 別名のファイルのとおり）
BETA = "customer-example-beta"     # 記号 c1
ALIASES = {ALPHA: "c2", BETA: "c1", "customer-example-old": "c3", "GDM-machine-vision": "o1"}
#: 出力に出てはいけない字（作り物の顧客 Repository の題・Branch の名前・記録の名前）
SECRETS = ("題に入れた語ALPHA", "題に入れた語BETA", "feature/7-secret-branch-alpha", "2026-12-01_秘密の題.md",
           "2026-12-02_秘密の題その2.md", "feature/9-old-secret-branch")

GOOD_RECORD = """# 評価

## 目的

成功条件を決める。

## データの版

Dataset A1・sha256:""" + "a" * 64 + """

## 条件

Baseline と同じ。

## 結果

成功条件を満たした。

## 結論

採用。理由は結果のとおり。

## 次

なし。
"""


def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def pr(number: int, merged: "str | None", head: str, title: str = "題", base: str = "main",
       updated: "str | None" = None) -> dict:
    return {"number": number, "title": title, "merged_at": merged, "updated_at": updated or merged or "2026-12-10T00:00:00Z",
            "head": {"ref": head}, "base": {"ref": base}}


class FakeGh:
    """道ごとの作り物の答え。 知らない道は落ちる。"""

    def __init__(self, answers: dict) -> None:
        self.answers = answers
        self.asked: "list[str]" = []

    def get(self, path: str):
        self.asked.append(path)
        M.GhReader.command("gh", path)      # 道の形の照らしも同じに通す
        if path not in self.answers:
            raise AssertionError(f"知らない道を読んだ: {path}")
        v = self.answers[path]
        if v is NF:
            raise M.NotFound(path)
        return json.loads(json.dumps(v))


def pulls_path(repo: str, page: int = 1) -> str:
    return f"repos/{ORG}/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={page}"


def files_path(repo: str, n: int, page: int = 1) -> str:
    return f"repos/{ORG}/{repo}/pulls/{n}/files?per_page=100&page={page}"


def until(repo: str, end: str = "2026-12-17T08:59:59Z") -> str:
    return f"repos/{ORG}/{repo}/commits?sha=main&until={end}&per_page=1"


def world() -> dict:
    """Core 1・development-docs・.github・顧客 Repository 2（と保管だけの 1）の Organization。 期間は 2026-12-01〜12-17、
    流した時は 2026-12-17 18:00（日本の時刻）。"""
    a: dict = {}
    a[f"orgs/{ORG}/repos?type=all&per_page=100&page=1"] = [
        {"name": n, "archived": False, "default_branch": "main"}
        for n in ("GDM-inspection", "development-docs", ".github", ALPHA, BETA)] + [
        {"name": "customer-example-old", "archived": True, "default_branch": "main"}]
    # ---- merge した Pull Request と変えたファイル
    prs = {
        "GDM-inspection": [
            (pr(10, "2026-12-05T01:00:00Z", "feature/9-x"), [("src/pkg/a.py", "modified"), ("docs/a.md", "modified")]),
            (pr(11, "2026-12-05T02:00:00Z", "feature/10-sync-copies"), [("scripts/ci/basic_checks.py", "modified")]),
            (pr(12, "2026-12-05T03:00:00Z", "feature/11-v"), [("VERSION", "modified")]),
            (pr(13, "2026-12-05T04:00:00Z", "feature/12-t"), [("scripts/ci/mutation_check.py", "modified")]),
            (pr(14, None, "feature/13-closed", updated="2026-12-06T00:00:00Z"), None),           # merge していない
            (pr(15, "2026-11-30T14:59:59Z", "feature/14-early", updated="2026-12-02T00:00:00Z"), None),  # 期間の前
        ],
        "development-docs": [
            (pr(20, "2026-12-03T00:00:00Z", "feature/19-rule"), [("01_getting_started/x.md", "modified")]),
            (pr(21, "2026-12-03T01:00:00Z", "feature/20-claude"), [("CLAUDE.md", "modified"), ("docs/a.md", "modified")]),
            (pr(22, "2026-12-03T02:00:00Z", "feature/21-sync-copies"), [("CLAUDE.md", "modified")]),
            (pr(23, "2026-12-03T03:00:00Z", "feature/22-doc"), [("docs/guide.md", "modified")]),
        ],
        ".github": [
            (pr(30, "2026-12-04T00:00:00Z", "feature/29-tool"), [("scripts/ci/x.py", "modified"), ("CLAUDE.md", "modified")]),
        ],
        ALPHA: [
            (pr(40, "2026-12-07T00:00:00Z", "feature/7-secret-branch-alpha", title="題に入れた語ALPHA"),
             [("src/pkg/serve.py", "modified"), ("tests/test_a.py", "modified")]),
            (pr(41, "2026-12-07T01:00:00Z", "feature/40-select", title="題に入れた語ALPHA2"),
             [("versions.yaml", "modified"), ("src/pkg/cores.py", "modified")]),
            (pr(42, "2026-12-07T02:00:00Z", "feature/41-sync-copies"), [("scripts/ci/basic_checks.py", "modified")]),
            (pr(43, "2026-12-07T03:00:00Z", "experiment/42-eval"), [("evaluation/2026-12-01_秘密の題.md", "added")]),
        ],
        BETA: [
            (pr(50, "2026-12-08T00:00:00Z", "feature/49-docs", title="題に入れた語BETA"),
             [("docs/マニュアル_仕様書/原稿.md", "modified")]),
        ],
    }
    for repo, items in prs.items():
        a[pulls_path(repo)] = [p for p, _ in items]
        for p, fs in items:
            if fs is not None:
                a[files_path(repo, p["number"])] = [{"filename": f, "status": s} for f, s in fs]
    # ---- 期間の終わりの時の commit と木
    for repo in ("development-docs", ALPHA, BETA):
        a[until(repo)] = [{"sha": f"{repo[-4:]}sha"}]
    a[f"repos/{ORG}/development-docs/contents/CLAUDE.md?ref=docssha"] = {"content": b64("\ufeffあいう\nえお\n")}
    a[f"repos/{ORG}/{ALPHA}/git/trees/lphasha?recursive=1"] = {"truncated": False, "tree": [
        {"path": "src", "type": "tree"}, {"path": "src/pkg/a.py", "type": "blob", "mode": "100644", "sha": "s1"},
        {"path": "evaluation/README.md", "type": "blob", "mode": "100644", "sha": "s2"},
        {"path": "evaluation/2026-12-01_秘密の題.md", "type": "blob", "mode": "100644", "sha": "good"},
        {"path": "evaluation/sub/2026-12-02_秘密の題その2.md", "type": "blob", "mode": "100644", "sha": "bad"},
        {"path": "evaluation/2026-12-03_link.md", "type": "blob", "mode": "120000", "sha": "lnk"},
        {"path": "docs/秘密の置き場/a.md", "type": "blob", "mode": "100644", "sha": "s3"},
        {"path": "docs/manual.pdf", "type": "blob", "mode": "100644", "sha": "s4"},
        {"path": "secretdir/x.txt", "type": "blob", "mode": "100644", "sha": "s5"},
        {"path": "versions.yaml", "type": "blob", "mode": "100644", "sha": "va"},
    ]}
    a[f"repos/{ORG}/{ALPHA}/git/blobs/good"] = {"encoding": "base64", "content": b64(GOOD_RECORD)}
    a[f"repos/{ORG}/{ALPHA}/git/blobs/bad"] = {"encoding": "base64", "content": b64("# 型の外\n")}
    a[f"repos/{ORG}/{ALPHA}/git/blobs/va"] = {"encoding": "base64", "content": b64("schema_version: 3\n")}
    a[f"repos/{ORG}/{BETA}/git/trees/betasha?recursive=1"] = {"truncated": False, "tree": [
        {"path": "versions.yaml", "type": "blob", "mode": "100644", "sha": "vb"},
        {"path": "releases/x.json", "type": "blob", "mode": "100644", "sha": "s6"},
        {"path": "docs/x.docx", "type": "blob", "mode": "100644", "sha": "s7"},
    ]}
    a[f"repos/{ORG}/{BETA}/git/blobs/vb"] = {"encoding": "base64",
                                             "content": b64("schema_version: 4\ncore_set: machine_vision\n")}
    # ---- Branch（流した時の状態）
    old, new = "2026-12-09T00:00:00Z", "2026-12-12T00:00:00Z"   # 流した時の 7 日前は 2026-12-10T09:00:00Z
    br = {
        "GDM-inspection": [("main", "m"), ("legacy_line", "l1"), ("feature/1-old", "o1"), ("feature/2-new", "n1"),
                           ("feature/3-open", "p1"), ("feature/4-forked", "f1")],
        "development-docs": [("main", "m")],
        ".github": [("main", "m"), ("feature/5-old", "o2")],
        ALPHA: [("main", "m"), ("feature/9-old-secret-branch", "o3")],
        BETA: [("main", "m")],
    }
    dates = {"l1": old, "o1": old, "n1": new, "p1": old, "f1": old, "o2": old, "o3": old}
    for repo, bs in br.items():
        a[f"repos/{ORG}/{repo}/branches?per_page=100&page=1"] = [{"name": n, "commit": {"sha": s}} for n, s in bs]
        for n, s in bs:
            if s in dates:
                a[f"repos/{ORG}/{repo}/commits/{s}"] = {"commit": {"committer": {"date": dates[s]}}}
        a[f"repos/{ORG}/{repo}/pulls?state=open&per_page=100&page=1"] = []
    a[f"repos/{ORG}/GDM-inspection/pulls?state=open&per_page=100&page=1"] = [
        {"head": {"ref": "feature/3-open", "repo": {"full_name": f"{ORG}/GDM-inspection"}}},
        {"head": {"ref": "feature/4-forked", "repo": {"full_name": "someone/GDM-inspection"}}}]
    a[f"repos/{ORG}/GDM-inspection/contents/scripts/ci/branch_sync_base.json?ref=main"] = {
        "content": b64(json.dumps({"legacy_line": "0" * 40}))}
    # ---- 改善依頼
    a[f"repos/{ORG}/development-docs/issues?state=closed&since=2026-11-30T15:00:00Z&per_page=100&page=1"] = [
        {"number": 100, "title": "[Feature] 改善依頼: 共通の口", "state_reason": "completed", "closed_at": "2026-12-10T00:00:00Z"},
        {"number": 101, "title": "[Feature] 改善依頼: 雛形", "state_reason": "completed", "closed_at": "2026-12-11T00:00:00Z"},
        {"number": 102, "title": "[Feature] 改善依頼: 道具", "state_reason": "completed", "closed_at": "2026-12-11T00:00:00Z"},
        {"number": 103, "title": "[Feature] 改善依頼: 寄せた", "state_reason": "not_planned", "closed_at": "2026-12-11T00:00:00Z"},
        {"number": 104, "title": "[Feature] 改善依頼: 前の月", "state_reason": "completed", "closed_at": "2026-11-30T14:00:00Z"},
        {"number": 105, "title": "[Feature] ほかの Issue", "state_reason": "completed", "closed_at": "2026-12-11T00:00:00Z"},
        {"number": 106, "title": "[Feature] 改善依頼: 案件で済んだ", "state_reason": "completed",
         "closed_at": "2026-12-11T00:00:00Z"},
        {"number": 107, "title": "PR", "pull_request": {}, "closed_at": "2026-12-11T00:00:00Z"},
    ]

    def xref(repo: str, n: int, merged: "str | None") -> dict:
        return {"event": "cross-referenced", "source": {"issue": {
            "number": n, "repository": {"full_name": f"{ORG}/{repo}"}, "pull_request": {"merged_at": merged}}}}

    tl = f"repos/{ORG}/development-docs/issues/{{}}/timeline?per_page=100&page=1"
    a[tl.format(100)] = [xref("GDM-inspection", 60, "2026-12-09T00:00:00Z"), {"event": "closed"}]
    a[tl.format(101)] = [xref(".github", 61, "2026-12-09T00:00:00Z")]
    a[tl.format(102)] = [xref(".github", 62, "2026-12-09T00:00:00Z"), xref("GDM-inspection", 63, None),
                         xref("GDM-inspection", 64, "2026-12-18T00:00:00Z")]
    a[tl.format(106)] = [xref(ALPHA, 65, "2026-12-09T00:00:00Z")]
    a[files_path(".github", 61)] = [{"filename": "templates/customer-project/README.md", "status": "modified"}]
    a[files_path(".github", 62)] = [{"filename": "scripts/ci/x.py", "status": "modified"}]
    return a


def run(answers: dict, argv: "list[str] | None" = None, now: datetime = NOW, aliases: dict = ALIASES):
    """道具を流し、 終了コード・JSON・Markdown・標準エラーを返す。"""
    with tempfile.TemporaryDirectory() as td:
        al = Path(td) / "aliases.json"
        al.write_text(json.dumps(aliases), encoding="utf-8")
        js, md = Path(td) / "m.json", Path(td) / "m.md"
        err = io.StringIO()
        gh = FakeGh(answers)
        with contextlib.redirect_stderr(err):
            rc = M.main((argv or ["--from", "2026-12-01", "--to", "2026-12-17"])
                        + ["--aliases", str(al), "--json", str(js), "--markdown", str(md), "--workers", "2"],
                        gh=gh, now=now)
        out_js = json.loads(js.read_text(encoding="utf-8")) if js.exists() else None
        out_md = md.read_text(encoding="utf-8") if md.exists() else None
        return rc, out_js, out_md, err.getvalue(), gh


def metric(res: dict, row: int) -> dict:
    return next(m for m in res["metrics"] if m["row"] == row)


class RowsTest(unittest.TestCase):
    def test_rows_are_the_nine_rows_of_chapter_8_with_a_method_each(self):
        self.assertEqual([r["row"] for r in M.ROWS], list(range(1, 10)))
        self.assertEqual(len({r["id"] for r in M.ROWS}), 9)
        for r in M.ROWS:
            with self.subTest(row=r["row"]):
                for k in ("name", "what", "where", "period"):
                    self.assertTrue(r[k].strip())
        self.assertIn(7, M.NOT_COUNTED)

    def test_shown_names_are_the_names_the_sync_tool_shows(self):
        """名前を出してよい Repository は、 写しの同期の道具が名前を出す物（`KNOWN`）と正本だけ（道具は読み込まず、 字から読む）。"""
        tree = ast.parse((HERE.parent / "ci" / "sync_copies.py").read_text(encoding="utf-8"))
        known = next(ast.literal_eval(n.value) for n in tree.body
                     if isinstance(n, ast.Assign) and [t.id for t in n.targets if isinstance(t, ast.Name)] == ["KNOWN"])
        self.assertEqual(set(M.CORES) | set(M.INFRA), set(known) | {".github"})


class ClassifyTest(unittest.TestCase):
    CASES = (
        ("core", "feature/1-x", [("src/pkg/a.py", "modified"), ("docs/a.md", "modified")], "product"),
        ("core", "feature/1-sync-copies", [("src/pkg/a.py", "modified")], "sync"),
        ("core", "feature/1-sync-copies-x", [("scripts/ci/a.py", "modified")], "tools"),
        ("core", "feature/1-v", [("VERSION", "modified"), ("tests/test_v.py", "modified")], "version"),
        ("core", "feature/1-l", [("gdm_inspection.lock.json", "modified"), ("tests/t.py", "modified")], "version"),
        ("core", "feature/1-r", [("releases/v1.json", "added")], "version"),
        ("customer", "feature/1-s", [("versions.yaml", "modified"), ("src/p/serve.py", "modified")], "version"),
        ("customer", "feature/1-init", [("versions.yaml", "added"), ("src/p/a.py", "added")], "product"),
        ("customer", "feature/1-init", [("release/README.md", "added"), ("src/p/a.py", "added")], "product"),
        ("customer", "feature/1-init", [("release/README.md", "added"), ("CLAUDE.md", "added")], "product"),
        ("customer", "feature/1-init", [("CLAUDE.md", "added")], "docs"),
        ("customer", "feature/1-d", [("dev/README.md", "modified")], "docs"),
        ("customer", "feature/1-d", [("dev/make_venvs.py", "modified"), ("dev/README.md", "modified")], "tools"),
        ("customer", "feature/1-c", [("tests/ci/test_x.py", "modified")], "tools"),
        ("customer", "feature/1-c", [(".ci-leak-allow", "modified")], "tools"),
        ("customer", "experiment/1-e", [("evaluation/2026-12-01_a.md", "added")], "product"),
        ("customer", "feature/1-t", [("tests/test_x.py", "modified")], "product"),
        ("rules", "feature/1-r", [("03_customer_development/a.md", "modified"), ("scripts/x.py", "modified")], "rules"),
        ("rules", "feature/1-r", [("CONTRIBUTING.md", "modified")], "rules"),
        ("rules", "feature/1-r", [("docs/guide/a.md", "modified")], "docs"),
        ("rules", "feature/1-r", [(".claude/skills/a/SKILL.md", "modified")], "tools"),
        ("infra", "feature/1-i", [("CLAUDE.md", "modified"), ("scripts/ci/x.py", "modified")], "tools"),
        ("infra", "feature/1-i", [("README.md", "modified")], "docs"),
        ("infra", "feature/1-i", [], "empty"),
    )

    def test_the_table(self):
        for kind, head, files, want in self.CASES:
            with self.subTest(kind=kind, head=head, files=files):
                fs = [{"filename": f, "status": s} for f, s in files]
                self.assertEqual(M.classify(kind, head, fs), want)

    def test_rules_prs_are_only_the_rule_documents_of_development_docs(self):
        f = [{"filename": "CLAUDE.md", "status": "modified"}]
        self.assertTrue(M.changes_rules("rules", f))
        self.assertFalse(M.changes_rules("infra", f))
        self.assertFalse(M.changes_rules("customer", f))
        self.assertFalse(M.changes_rules("rules", [{"filename": "docs/a.md", "status": "modified"}]))


class PeriodTest(unittest.TestCase):
    def test_month_and_running(self):
        p = M.make_period(date(2026, 11, 1), date(2026, 11, 30), datetime(2026, 12, 1, 9, tzinfo=JST))
        self.assertTrue(p.whole_month)
        self.assertFalse(p.running)
        self.assertEqual(p.end, datetime(2026, 12, 1, tzinfo=JST))
        p = M.make_period(date(2026, 12, 1), date(2026, 12, 17), NOW)
        self.assertFalse(p.whole_month)
        self.assertTrue(p.running)
        self.assertEqual(p.end, NOW)

    def test_bad_periods_stop(self):
        for a, b in ((date(2026, 11, 2), date(2026, 11, 1)), (date(2026, 11, 30), date(2026, 12, 1))):
            with self.subTest(a=a, b=b), self.assertRaises(M.CannotCount):
                M.make_period(a, b, NOW)
        with self.assertRaises(M.CannotCount):
            M.make_period(date(2026, 12, 18), date(2026, 12, 20), NOW)

    def test_merged_at_boundaries_in_japan_time(self):
        """期間の初めの日の 0 時（日本の時刻）は入り、 その 1 秒前は入らない。 終わりの日の次の日の 0 時は入らない。"""
        p = M.make_period(date(2026, 11, 1), date(2026, 11, 30), datetime(2026, 12, 1, 9, tzinfo=JST))
        items = [pr(1, "2026-10-31T15:00:00Z", "a"), pr(2, "2026-10-31T14:59:59Z", "b"),
                 pr(3, "2026-11-30T14:59:59Z", "c"), pr(4, "2026-11-30T15:00:00Z", "d"),
                 pr(5, "2026-11-10T00:00:00Z", "e", base="other")]
        gh = FakeGh({pulls_path("r"): items})
        got, other = M.merged_prs(gh, M.Repo("r", "r", "core", "main"), p)
        self.assertEqual([x["number"] for x in got], [1, 3])
        self.assertEqual(other, 1)

    def test_pages_are_read_until_a_page_ends_before_the_period(self):
        p = M.make_period(date(2026, 11, 1), date(2026, 11, 30), datetime(2026, 12, 1, 9, tzinfo=JST))
        page1 = [pr(1000 + i, None, "x", updated="2026-11-20T00:00:00Z") for i in range(100)]
        page2 = [pr(7, "2026-11-02T00:00:00Z", "y", updated="2026-11-02T00:00:00Z")] + [
            pr(2000 + i, None, "x", updated="2026-10-01T00:00:00Z") for i in range(99)]
        gh = FakeGh({pulls_path("r", 1): page1, pulls_path("r", 2): page2})
        got, _ = M.merged_prs(gh, M.Repo("r", "r", "core", "main"), p)
        self.assertEqual([x["number"] for x in got], [7])
        self.assertEqual(gh.asked, [pulls_path("r", 1), pulls_path("r", 2)])

    def test_files_beyond_the_limit_are_not_classified(self):
        gh = FakeGh({files_path("r", 1, k): [{"filename": f"f{k}-{i}", "status": "added"} for i in range(100)]
                     for k in range(1, M.FILES_PAGES + 1)})
        fs, truncated = M.pr_files(gh, M.Repo("r", "r", "core", "main"), 1)
        self.assertTrue(truncated)
        self.assertEqual(len(fs), 100 * M.FILES_PAGES)


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.rc, self.js, self.md, self.err, self.gh = run(world())
        self.assertEqual(self.rc, 0, self.err)

    def test_the_values(self):
        js = self.js
        m1 = metric(js, 1)
        # Core: 10 本筋・11 同期・12 版・13 道具 / development-docs: 20・21 決まり・22 同期・23 文書 / .github: 30 道具 /
        # ALPHA: 40 本筋・41 版・42 同期・43 本筋（評価の記録） / BETA: 50 文書
        self.assertEqual(m1["detail"]["by_category"],
                         {"sync": 3, "version": 2, "product": 3, "rules": 2, "tools": 2, "docs": 2, "empty": 0})
        self.assertEqual((m1["detail"]["mainline"], m1["detail"]["total"]), (3, 14))
        self.assertEqual(m1["value"], round(3 / 14, 4))
        self.assertEqual(metric(js, 2)["value"], 3)
        self.assertEqual(metric(js, 3)["value"], 2)            # 同期の 22 は CLAUDE.md を変えても数えない
        self.assertEqual(metric(js, 4)["value"], len("あいう\nえお\n"))
        m5 = metric(js, 5)
        self.assertEqual(m5["detail"]["by_repository"], {"c1": {"conforming": 0, "records": 0},
                                                         "c2": {"conforming": 1, "records": 3}})
        self.assertEqual(m5["value"], round(1 / 3, 4))
        m6 = metric(js, 6)
        self.assertEqual(m6["status"], "partly_counted")
        self.assertEqual(m6["value"], 4)                       # Core の old と fork・.github の old・ALPHA の old
        self.assertEqual(m6["detail"]["by_repository"]["GDM-inspection"],
                         {"branches": 5, "open_pr_heads": 1, "legacy": 1, "stale": 2})
        self.assertEqual(m6["not_counted"][0]["part"], "作業ツリー・作業の場所")
        m7 = metric(js, 7)
        self.assertEqual((m7["status"], m7["value"]), ("not_counted", None))
        m8 = metric(js, 8)
        self.assertEqual((m8["value"], m8["detail"]["issues"]), (2, [100, 101]))
        self.assertEqual(m8["detail"]["closed_completed"], 4)
        m9 = metric(js, 9)
        lay = m9["detail"]["by_repository"]
        self.assertTrue(lay["c2"]["template"])
        self.assertEqual(lay["c2"]["root_outside"], 1)        # secretdir
        self.assertEqual(lay["c2"]["docs_outside"], 2)        # docs/秘密の置き場・docs/manual.pdf（2 段目の物）
        self.assertEqual(lay["c2"]["generated"], 1)           # docs/manual.pdf
        self.assertFalse(lay["c1"]["template"])               # core_set: machine_vision
        self.assertIsNone(lay["c1"]["root_outside"])
        self.assertEqual(lay["c1"]["generated"], 1)
        self.assertEqual(m9["detail"]["not_counted_parts"], {"c1": ["root_outside", "root_missing"]})
        self.assertEqual(m9["value"], lay["c1"]["deviations"] + lay["c2"]["deviations"])
        self.assertEqual(lay["c2"]["deviations"], 1 + lay["c2"]["root_missing"] + 2 + 1)

    def test_symbols_come_from_the_alias_file_and_names_are_not_written(self):
        self.assertEqual(self.js["repositories"]["customers"], ["c1", "c2"])
        text = json.dumps(self.js, ensure_ascii=False) + self.md
        for s in (ALPHA, BETA, "example-alpha", "example-beta", "customer-example-old", "secretdir", "秘密の置き場",
                  "manual.pdf", "x.docx", "src/pkg", *SECRETS):
            with self.subTest(s=s):
                self.assertNotIn(s, text)
        self.assertIn("| c1 |", self.md)
        self.assertIn("| c2 |", self.md)
        self.assertIn("GDM-inspection", self.md)

    def test_the_markdown_has_one_line_per_row_and_the_not_counted_reasons(self):
        lines = [ln for ln in self.md.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()]
        self.assertEqual([int(ln.split("|")[1]) for ln in lines], list(range(1, 10)))
        self.assertIn("数えない（", lines[6])
        self.assertNotRegex(lines[6], r"\| 7 \| [^|]+\| [0-9]")
        self.assertIn("月の途中", self.md)
        self.assertIn("作業ツリー・作業の場所は数えない", lines[5])

    def test_only_reads(self):
        """読む道はどれも `repos/`・`orgs/` の GET の形。"""
        for p in self.gh.asked:
            self.assertRegex(p, M.GH_PATH)


class StopsTest(unittest.TestCase):
    def test_a_customer_without_a_symbol_stops_and_writes_nothing(self):
        rc, js, md, err, _ = run(world(), aliases={ALPHA: "c2"})
        self.assertEqual((rc, js, md), (2, None, None))
        self.assertIn("記号", err)
        self.assertNotIn(BETA, err)

    def test_a_symbol_that_is_not_a_customer_symbol_stops(self):
        rc, js, _, _, _ = run(world(), aliases={ALPHA: "c2", BETA: "o3"})
        self.assertEqual((rc, js), (2, None))

    def test_duplicate_symbols_stop(self):
        rc, js, _, _, _ = run(world(), aliases={ALPHA: "c1", BETA: "c1"})
        self.assertEqual((rc, js), (2, None))

    def test_an_unknown_repository_stops(self):
        a = world()
        a[f"orgs/{ORG}/repos?type=all&per_page=100&page=1"].append(
            {"name": "unknown-example", "archived": False, "default_branch": "main"})
        rc, js, _, err, _ = run(a)
        self.assertEqual((rc, js), (2, None))
        self.assertNotIn("unknown-example", err)

    def test_the_leak_check_stops(self):
        with self.assertRaises(M.LeakError):
            M.leak_check(["…題に入れた語ALPHA…"], {"題に入れた語ALPHA"})
        M.leak_check(["mainline_share"], {"main"})            # 短い字は照らさない

    def test_a_leak_in_the_output_stops_and_writes_nothing(self):
        """読んだ顧客 Repository の名前・題・Branch の名前・記録の名前が出力に入りかけたら、 何も書かずに止まる。"""
        orig = M.render_markdown
        for word in ("題に入れた語BETA", "feature/7-secret-branch-alpha", ALPHA, "example-beta", "customer-example-old",
                     "feature/9-old-secret-branch", "2026-12-02_秘密の題その2.md"):
            with self.subTest(word=word):
                with mock.patch.object(M, "render_markdown", lambda res, w=word: orig(res) + w + "\n"):
                    rc, js, md, err, _ = run(world())
                self.assertEqual((rc, js, md), (2, None, None))
                self.assertNotIn(word, err)

    def test_branches_are_not_counted_long_after_the_period(self):
        a = world()
        for repo in ("development-docs", ALPHA, BETA):
            a[until(repo, "2026-11-30T14:59:59Z")] = a.pop(until(repo))
        a[f"repos/{ORG}/development-docs/contents/CLAUDE.md?ref=docssha"] = {"content": b64("x")}
        a[f"repos/{ORG}/development-docs/issues?state=closed&since=2026-10-31T15:00:00Z&per_page=100&page=1"] = []
        for k in [k for k in a if "/pulls?state=closed" in k]:
            a[k] = []
        rc, js, _, err, gh = run(a, argv=["--month", "2026-11"], now=datetime(2026, 12, 3, 0, 1, tzinfo=JST))
        self.assertEqual(rc, 0, err)
        m6 = metric(js, 6)
        self.assertEqual((m6["status"], m6["value"]), ("not_counted", None))
        self.assertFalse(any("/branches?" in p for p in gh.asked))
        rc, js, _, err, _ = run(a, argv=["--month", "2026-11"], now=datetime(2026, 12, 2, 23, 59, tzinfo=JST))
        self.assertEqual(metric(js, 6)["status"], "partly_counted", err)

    def test_a_truncated_tree_is_not_counted(self):
        a = world()
        a[f"repos/{ORG}/{BETA}/git/trees/betasha?recursive=1"] = {"truncated": True, "tree": []}
        rc, js, _, err, _ = run(a)
        self.assertEqual(rc, 0, err)
        for row in (5, 9):
            m = metric(js, row)
            self.assertEqual(m["status"], "partly_counted")
            self.assertEqual(m["not_counted"][0]["part"], "c1")
            self.assertNotIn("c1", m["detail"]["by_repository"])

    def test_bad_arguments_stop(self):
        for argv in (["--from", "2026-12-01"], ["--month", "2026-12", "--to", "2026-12-02"], ["--month", "12-2026"]):
            with self.subTest(argv=argv):
                rc, js, _, _, _ = run(world(), argv=argv)
                self.assertEqual((rc, js), (2, None))


class PartsTest(unittest.TestCase):
    def test_layout_line_schema(self):
        line = M.SLC.counts_line({"customer": True})
        self.assertEqual(M.parse_layout_line(line)["schema"], M.LAYOUT_SCHEMA)
        with self.assertRaises(M.CannotCount):
            M.parse_layout_line(M.SLC.COUNTS_PREFIX + json.dumps({"schema": 2}))
        with self.assertRaises(M.CannotCount):
            M.parse_layout_line("counts: {}")

    def test_deviations_skip_what_the_check_does_not_count(self):
        d = {"root_outside": 1, "root_missing": 2, "docs_outside": 3, "generated": 4, "root_transitional": 9,
             "root_allowed": 9}
        self.assertEqual(M.deviations(d), (10, []))
        self.assertEqual(M.deviations({**d, "root_outside": None, "root_missing": None}), (7, ["root_outside", "root_missing"]))

    def test_claude_md_does_not_count_the_bom_and_counts_newlines(self):
        gh = FakeGh({until("development-docs"): [{"sha": "x"}],
                     f"repos/{ORG}/development-docs/contents/CLAUDE.md?ref=x": {"content": b64("\ufeffab\n")}})
        p = M.make_period(date(2026, 12, 1), date(2026, 12, 17), NOW)
        self.assertEqual(M.claude_md_chars(gh, M.Repo("development-docs", "development-docs", "rules", "main"), p), 3)

    def test_the_gh_command_is_a_plain_get(self):
        self.assertEqual(M.GhReader.command("gh", "repos/o/r/pulls?state=closed&per_page=100&page=1"),
                         ["gh", "api", "repos/o/r/pulls?state=closed&per_page=100&page=1"])
        for bad in ("-X", "--method=POST", "repos/o/r -f a=b", "repos/../x", "graphql", "repos/o/r?a=b c", "user"):
            with self.subTest(bad=bad), self.assertRaises(M.CannotCount):
                M.GhReader.command("gh", bad)
        seen = []

        def fake_run(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(returncode=1, stdout="", stderr="gh: Not Found (HTTP 404)")

        with mock.patch.object(M.subprocess, "run", fake_run):
            with self.assertRaises(M.NotFound):
                M.GhReader().get("repos/o/r/contents/a.json?ref=main")
        self.assertEqual(seen, [["gh", "api", "repos/o/r/contents/a.json?ref=main"]])
        for flag in ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"):
            self.assertNotIn(flag, seen[0])

    def test_a_gh_error_is_not_a_zero_and_does_not_name_the_repository(self):
        with mock.patch.object(M.subprocess, "run",
                               lambda cmd, **kw: mock.Mock(returncode=1, stdout="", stderr="gh: Bad credentials (HTTP 401)")):
            with self.assertRaises(M.CannotCount) as cm:
                M.GhReader().get(f"repos/{ORG}/{ALPHA}/branches?per_page=100&page=1")
        self.assertNotIn("example-alpha", str(cm.exception))
        self.assertIn("branches", str(cm.exception))
        with self.assertRaises(M.CannotCount) as cm:
            M.GhReader.command("gh", f"repos/{ORG}/{ALPHA}/a b")
        self.assertNotIn("example-alpha", str(cm.exception))
        a = world()
        a[f"repos/{ORG}/{BETA}/branches?per_page=100&page=1"] = {"message": "not a list"}
        rc, js, _, err, _ = run(a)
        self.assertEqual((rc, js), (2, None))
        self.assertNotIn("example-beta", err)


if __name__ == "__main__":
    unittest.main()
