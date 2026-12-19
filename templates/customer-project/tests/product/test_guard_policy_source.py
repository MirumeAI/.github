"""門番の設定の元と見本の照らし（`guard_policy.py`。 起動の前の確かめ `precheck`）の試験。

土台が渡す確かめた値（`repo` と、 `_doc` を除いた元 `policy_data`）の代わりに小さな値を渡し、 比べ方（`_doc` と
`allow_ports` のほかが同じか）と、 違う項目の名前だけを出して値を出さないことを照らす。 Core を読み込まない。 正本は
MirumeAI/development-docs の `04_environment/inspection_system_operation.md` の「門番の設定の元」の照らしの項。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from case_package import guard_policy as G      # noqa: E402

#: この Repository の見本（雛形の見本から作った元は、 照らしを通る）
REAL = json.loads((ROOT / G.SAMPLE).read_text(encoding="utf-8"))

#: 照らしの試験に使う小さな見本（値は文書用）
SAMPLE = {
    "_doc": ["見本の説明"],
    "app_name": "GDM プラットフォーム",
    "allow_ports": [],
    "roles": {"view_exact": [], "operator_exact": ["/api/alpha"], "operator_prefixes": [],
              "demo_exact": [], "demo_prefixes": [], "demo_login": ""},
    "features": [{"prefixes": ["/api/beta"], "feature": "f"}],
}


def source_of(sample: dict) -> dict:
    """人が見本から作った元を、 土台が確かめた値にした物（`_doc` を除く）。"""
    return json.loads(json.dumps({k: v for k, v in sample.items() if k != "_doc"}))


class _Repo:
    """見本を置いた一時の Repository。"""

    def __init__(self, sample: "dict | None" = None, raw: "bytes | None" = None) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        path = self.root / G.SAMPLE
        path.parent.mkdir(parents=True)
        if raw is not None:
            path.write_bytes(raw)
        elif sample is not None:
            path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")

    def plan(self, source: dict) -> SimpleNamespace:
        return SimpleNamespace(repo=self.root, policy_data=source)

    def close(self) -> None:
        self._td.cleanup()


class PrecheckTest(unittest.TestCase):

    def setUp(self) -> None:
        self.repo = _Repo(SAMPLE)
        self.addCleanup(self.repo.close)

    def check(self, source: dict) -> "list[str]":
        return G.precheck(self.repo.plan(source))

    def test_a_source_made_from_the_sample_passes(self) -> None:
        self.assertEqual(self.check(source_of(SAMPLE)), [])

    def test_only_allow_ports_may_differ(self) -> None:
        """`allow_ports` は機体ごとの値なので比べない（`_doc` は土台が除く）。"""
        source = source_of(SAMPLE)
        source["allow_ports"] = ["8000", "8001"]
        self.assertEqual(self.check(source), [])
        del source["allow_ports"]
        self.assertEqual(self.check(source), [])

    def test_each_difference_is_named(self) -> None:
        def changed(change) -> dict:
            s = source_of(SAMPLE)
            change(s)
            return s
        cases = (
            ("roles", changed(lambda s: s["roles"]["operator_exact"].append("/api/opened"))),
            ("roles", changed(lambda s: s["roles"].update(demo_login="demo"))),
            ("features", changed(lambda s: s["features"].pop())),
            ("app_name", changed(lambda s: s.update(app_name="別の名前"))),
            ("app_name", changed(lambda s: s.pop("app_name"))),
            ("extra", changed(lambda s: s.update(extra=1))),
        )
        for name, source in cases:
            with self.subTest(name=name, source=source):
                found = self.check(source)
                self.assertEqual(len(found), 1, found)
                self.assertIn(f"違う項目: {name}", found[0])

    def test_values_are_not_shown(self) -> None:
        """違う項目の名前だけを出し、 値（開いた入口・名前）は出さない。"""
        source = source_of(SAMPLE)
        source["roles"]["operator_exact"] = ["/api/value-not-to-show"]
        source["roles"]["demo_login"] = "account-not-to-show"
        found = "\n".join(self.check(source))
        self.assertIn("roles", found)
        for value in ("/api/value-not-to-show", "account-not-to-show", "/api/alpha"):
            self.assertNotIn(value, found)

    def test_many_differences_are_cut(self) -> None:
        source = source_of(SAMPLE)
        source.update({f"extra{i:02d}": i for i in range(G.SHOWN + 3)})
        found = self.check(source)
        self.assertEqual(len(found), 1)
        self.assertIn("ほか 3 項目", found[0])

    def test_an_empty_source_is_refused(self) -> None:
        self.assertTrue(self.check({}))

    def test_the_sample_is_read_from_the_repository(self) -> None:
        """見本は渡された Repository から読む（流す場所によらない）。"""
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as other:
            os.chdir(other)
            try:
                self.assertEqual(self.check(source_of(SAMPLE)), [])
            finally:
                os.chdir(cwd)


class TypeTest(unittest.TestCase):
    """値は型まで比べる（Python の `==` は `True == 1 == 1.0` と見る。 MirumeAI/.github#561）。"""

    def test_same_sees_the_type(self) -> None:
        for a, b in ((True, 1), (1, 1.0), (False, 0), (0, 0.0), ("1", 1), (None, False), ([], {}), ([1], [True]),
                     ({"a": 1}, {"a": 1.0}), ([[1]], [[1.0]]), ({"a": [False]}, {"a": [0]}), ([1, 2], [1]),
                     ({"a": 1}, {"a": 1, "b": 2})):
            with self.subTest(a=a, b=b):
                self.assertFalse(G.same(a, b))
                self.assertFalse(G.same(b, a))
        for a in (True, 1, 1.0, "x", None, [], {}, [1, "a", None], {"a": [True, {"b": 1.5}]}):
            with self.subTest(a=a):
                self.assertTrue(G.same(a, a))
                self.assertTrue(G.same(a, json.loads(json.dumps(a))))

    def test_a_type_difference_is_refused(self) -> None:
        sample = dict(SAMPLE, extra={"flag": True, "count": 1, "list": [1]})
        repo = _Repo(sample)
        self.addCleanup(repo.close)
        for change in ({"flag": 1, "count": 1, "list": [1]}, {"flag": True, "count": 1.0, "list": [1]},
                       {"flag": True, "count": 1, "list": [True]}):
            source = source_of(sample)
            source["extra"] = change
            with self.subTest(change=change):
                found = G.precheck(repo.plan(source))
                self.assertEqual(len(found), 1, found)
                self.assertIn("違う項目: extra", found[0])
        self.assertEqual(G.precheck(repo.plan(source_of(sample))), [])


class SampleReadTest(unittest.TestCase):
    """見本が無い・読めない・形が違うときは、 比べずに断る。"""

    def refused(self, repo: _Repo) -> "list[str]":
        try:
            return G.precheck(repo.plan(source_of(SAMPLE)))
        finally:
            repo.close()

    def test_no_sample(self) -> None:
        found = self.refused(_Repo())
        self.assertEqual(len(found), 1)
        self.assertIn("見本がありません", found[0])

    def test_not_json(self) -> None:
        for raw in (b"{", b"\xff\xfe", b"[]", b'"text"'):
            with self.subTest(raw=raw):
                self.assertTrue(self.refused(_Repo(raw=raw)))

    def test_a_link_is_refused(self) -> None:
        repo = _Repo()
        try:
            real = repo.root / "elsewhere.json"
            real.write_text(json.dumps(SAMPLE), encoding="utf-8")
            os.symlink(real, repo.root / G.SAMPLE)
            found = G.precheck(repo.plan(source_of(SAMPLE)))
        finally:
            repo.close()
        self.assertEqual(len(found), 1)
        self.assertIn("普通のファイルでありません", found[0])

    def test_too_large(self) -> None:
        found = self.refused(_Repo(raw=b" " * (G.MAX_BYTES + 1) + b"{}"))
        self.assertTrue(found)


class RealSampleTest(unittest.TestCase):

    def test_a_source_made_from_this_sample_passes(self) -> None:
        """この Repository の見本から作った元は通る（見本を変えたら、 人が同じ中身で元も置き直す）。"""
        plan = SimpleNamespace(repo=ROOT, policy_data=source_of(REAL))
        self.assertEqual(G.precheck(plan), [])

    def test_the_ignored_names(self) -> None:
        self.assertEqual(G.IGNORED, frozenset({"_doc", "allow_ports"}))


if __name__ == "__main__":
    unittest.main()
