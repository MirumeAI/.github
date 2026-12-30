#!/usr/bin/env python3
"""`org_audit.py` の判定が正しいことを確かめる。

**ネットワークを使わない。** 監査の入口（`gh api`）は差し替えて、
所見の組み立てだけを見る。 CI で毎回 Organization を叩くと、 権限や
Plan の状態で結果が変わり、 テストが信用できなくなる。

ここで確かめるのは 3 つの区別が崩れないこと。

  FINDING    標準と違い、 直せるもの
  EXCEPTION  Plan / 権限の制約で実施できないもの（**省略ではない**）
  UNKNOWN    確かめられなかったもの（**推測で埋めない**）

実際に混ざりかけた: Plan 制約の 403 を UNKNOWN にも数えていたため、
同じ事実が Exception と UNKNOWN の両方に出ていた。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import org_audit as A                                      # noqa: E402


#: 決めた値（Core と同じ）。
GOOD = {"group": "platform"}


def _props(**kw):
    """GOOD を元に一部を変える。 None を渡すとその Property を外す。"""
    d = dict(GOOD)
    for k, v in kw.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    return d


def _repo(**kw):
    """監査結果 1 件ぶんの形。 既定は「問題なし」。"""
    d = {
        "private": True,
        "archived": False,
        "default_branch": "main",
        "properties": dict(GOOD),
        "files": {f: True for f in A.REQUIRED_FILES},
        "protection": None,
        "required_checks": None,
        "plan_limited": [],
    }
    d.update(kw)
    return d


def _schema(values=A.GROUPS, required=True, default="customer"):
    return {A.PROPERTY: {"required": required, "default": default,
                         "values": list(values)}}


def _org(**kw):
    """既定は分類 `group` が決めた値の並びで定義済み。"""
    d = {"plan": "team", "properties": _schema(),
         "issue_types": [], "issue_fields": [], "teams": {}}
    d.update(kw)
    return d


def _codes(findings):
    return sorted(f["code"] for f in findings)


class TheThreeKindsStaySeparateTest(unittest.TestCase):
    """**所見 / Exception / UNKNOWN を混ぜない。**"""

    def test_a_plan_limit_is_an_exception_not_a_finding(self) -> None:
        repos = {"r": _repo(plan_limited=["branch_protection"])}
        findings, exceptions = A.classify(_org(), repos, {})
        self.assertEqual(findings, [],
                         "Plan 制約を所見に混ぜています（直せないものです）")
        self.assertEqual(len(exceptions), 1)
        self.assertEqual(exceptions[0]["capability"], "branch_protection")
        self.assertIn("GitHub Pro", exceptions[0]["reason"])

    def test_a_plan_403_is_not_also_unknown(self) -> None:
        """**同じ事実を 2 度数えないこと。**

        403 は「確かめられなかった」ではなく「機能が無い」という確定事実。
        両方に出していたので、 UNKNOWN が 5 件に膨らんでいた。
        """
        gh = A.Gh()
        gh.bin = "/nonexistent"        # 実行はしない。 分岐だけを見る

        class _R:
            returncode = 1
            stdout = ""
            stderr = ("gh: Upgrade to GitHub Pro or make this repository "
                      "public to enable this feature. (HTTP 403)")

        import subprocess
        orig = subprocess.run
        subprocess.run = lambda *a, **k: _R()
        try:
            self.assertIsNone(gh.get("/x", "テスト"))
        finally:
            subprocess.run = orig
        self.assertEqual(gh.unknown, [],
                         "Plan 制約を UNKNOWN にも数えています")

    def test_another_error_is_unknown(self) -> None:
        """Plan 以外の失敗は UNKNOWN に残すこと（黙って消さない）。"""
        gh = A.Gh()
        gh.bin = "/nonexistent"

        class _R:
            returncode = 1
            stdout = ""
            stderr = 'gh: Not Found (HTTP 404)'

        import subprocess
        orig = subprocess.run
        subprocess.run = lambda *a, **k: _R()
        try:
            gh.get("/x", "Ruleset の実値")
        finally:
            subprocess.run = orig
        self.assertEqual(len(gh.unknown), 1)
        self.assertIn("Ruleset の実値", gh.unknown[0])
        self.assertIn("404", gh.unknown[0])

    def test_no_gh_is_unknown_not_ok(self) -> None:
        gh = A.Gh()
        gh.bin = None
        self.assertIsNone(gh.get("/x", "Plan"))
        self.assertIn("gh コマンドが無い", gh.unknown[0])


class ItFindsWhatMattersTest(unittest.TestCase):

    def test_a_missing_claude_md_is_critical(self) -> None:
        """**Agent の入口が無いのは Critical。**

        他の必須ファイルより重い。 無いと Agent が repo の見方を持たない。
        """
        files = {f: True for f in A.REQUIRED_FILES}
        files["CLAUDE.md"] = False
        findings, _ = A.classify(_org(), {"r": _repo(files=files)}, {})
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], A.CRITICAL)
        self.assertEqual(findings[0]["code"], "missing_required_file")

    def test_a_missing_workflow_is_only_a_warning(self) -> None:
        files = {f: True for f in A.REQUIRED_FILES}
        files[".github/workflows/basic-checks.yml"] = False
        findings, _ = A.classify(_org(), {"r": _repo(files=files)}, {})
        self.assertEqual(findings[0]["severity"], A.WARNING)

    def test_no_pr_required_is_critical(self) -> None:
        repos = {"r": _repo(private=False, required_checks=["x"],
                            protection={"pr_required": False, "approvals": 0,
                                        "force_push_blocked": True,
                                        "deletion_blocked": True})}
        findings, _ = A.classify(_org(), repos, {})
        codes = [f["code"] for f in findings]
        self.assertIn("no_pr_required", codes)
        self.assertEqual(
            next(f for f in findings if f["code"] == "no_pr_required")["severity"],
            A.CRITICAL)

    def test_zero_required_checks_is_found(self) -> None:
        """**CI が動くことと、 merge を止めることは別。**

        実測で `.github` がこの状態だった（保護はあるが必須チェック 0 件）。
        """
        repos = {"r": _repo(private=False, required_checks=[],
                            protection={"pr_required": True, "approvals": 0,
                                        "force_push_blocked": True,
                                        "deletion_blocked": True})}
        findings, _ = A.classify(_org(), repos, {})
        self.assertIn("no_required_checks", [f["code"] for f in findings])

    def test_a_missing_group_is_found(self) -> None:
        findings, _ = A.classify(_org(), {"r": _repo(properties={})}, {})
        self.assertEqual(_codes(findings), ["missing_property"])
        self.assertIn("group", findings[0]["message"])

    def test_an_archived_repo_is_skipped(self) -> None:
        """archived は棚卸し対象外。 所見で埋めない。"""
        findings, _ = A.classify(
            _org(), {"r": _repo(archived=True, files={}, properties={})}, {})
        self.assertEqual(findings, [])


class ItSpeaksTheGroupVocabularyTest(unittest.TestCase):
    """**分類は `group` の 1 つで、 決めた値の並びで書く。**

    Organization の分類が前の 8 つから `group` に替わったので、 2026-11-19 に
    決まりと道具を合わせた（MirumeAI/.github#195）。 今の割り当てで所見が
    0 件になること、 決めた並びの外の値と前の 8 つの言葉が通らないことを
    確かめる。
    """

    #: 今の割り当て。 名前は伏せている（このリポジトリは Public）。
    TARGET = {
        "core-a": (True, "platform"),
        "core-b": (True, "platform"),
        "customer-a": (True, "customer"),
        "customer-b": (True, "customer"),
        "customer-c": (True, "customer"),
        ".github": (False, "infrastructure"),
        "docs": (True, "infrastructure"),
        "docs-private": (True, "infrastructure"),
    }

    def test_the_decided_values(self) -> None:
        self.assertEqual(A.PROPERTY, "group")
        self.assertEqual(set(A.GROUPS), {
            "tools", "research", "infrastructure", "customer", "platform"})

    def test_the_current_assignment_has_no_findings(self) -> None:
        """**今の値で、 監査の所見が 0 件になること。**

        適用後の確認はこれで行う。 目で表と見比べると見落とす。
        """
        repos = {name: _repo(private=private, properties={"group": g})
                 for name, (private, g) in self.TARGET.items()}
        findings, _ = A.classify(_org(), repos, {})
        self.assertEqual(findings, [])

    def test_every_decided_value_is_accepted(self) -> None:
        for g in A.GROUPS:
            name = "customer-a" if g == "customer" else "r"
            with self.subTest(group=g):
                findings, _ = A.classify(_org(), {name: _repo(
                    properties={"group": g})}, {})
                self.assertEqual(findings, [])

    def test_a_value_outside_the_decided_list_is_found(self) -> None:
        """前の 8 つの言葉（`product-core` など）も、 決めた並びの外。"""
        for w in ("product-core", "customer-project", "documentation",
                  "Customer", ""):
            with self.subTest(value=w):
                findings, _ = A.classify(_org(), {"r": _repo(
                    properties={"group": w})}, {})
                code = "missing_property" if not w else "unknown_value"
                self.assertEqual(_codes(findings), [code])
                self.assertEqual(findings[0]["severity"], A.WARNING)

    def test_the_old_properties_alone_do_not_count(self) -> None:
        """前の 8 つの値だけがあって `group` が無ければ、 未設定と数える。"""
        findings, _ = A.classify(_org(), {"r": _repo(properties={
            "repo_type": "product-core", "lifecycle": "active"})}, {})
        self.assertEqual(_codes(findings), ["missing_property"])

    def test_an_undefined_group_is_counted_once(self) -> None:
        """**直すものは 1 つ。** 3 件の Repository に同じ所見を並べない。"""
        repos = {n: _repo(properties={}) for n in ("a", "b", "c")}
        findings, _ = A.classify(_org(properties={}), repos, {})
        self.assertEqual(_codes(findings), ["missing_property_definition"])
        self.assertTrue(findings[0]["repo"].startswith("(org)"))

    def test_the_old_definitions_do_not_stand_in_for_group(self) -> None:
        old = {k: {"required": True, "values": []}
               for k in ("repo_type", "lifecycle", "data_classification")}
        findings, _ = A.classify(_org(properties=old), {}, {})
        self.assertEqual(_codes(findings), ["missing_property_definition"])

    def test_a_drift_in_the_choices_is_found(self) -> None:
        """Organization の選べる値が、 決めた並びと違えば知らせる。"""
        for values, lack, extra in (
                ([g for g in A.GROUPS if g != "customer"], "customer", "なし"),
                ([*A.GROUPS, "archive"], "なし", "archive")):
            with self.subTest(values=values):
                findings, _ = A.classify(
                    _org(properties=_schema(values)), {}, {})
                self.assertEqual(_codes(findings), ["property_values_drift"])
                self.assertIn(f"無い: {lack}", findings[0]["message"])
                self.assertIn(f"多い: {extra}", findings[0]["message"])

    def test_group_must_be_required_with_the_customer_default(self) -> None:
        """既定が customer なので、 値を決めずに作った Repository も顧客の
        Repository と同じ厳しさで照らせる。 変わったら知らせる。"""
        for kw in ({"required": False}, {"default": "platform"},
                   {"default": None}):
            with self.subTest(**kw):
                findings, _ = A.classify(
                    _org(properties=_schema(**kw)), {}, {})
                self.assertEqual(_codes(findings), ["property_default_drift"])
                self.assertEqual(findings[0]["severity"], A.WARNING)

    def test_the_definition_is_read_from_the_api(self) -> None:
        """**監査は分類の定義を API から読む。** 必須・既定値・選べる値を
        決め打ちにしない（#197。#196 の Reviewer A）。"""
        for required, default, values, want in (
                (True, "customer", list(A.GROUPS), []),
                (False, "customer", list(A.GROUPS), ["property_default_drift"]),
                (True, "platform", list(A.GROUPS), ["property_default_drift"]),
                (True, None, list(A.GROUPS), ["property_default_drift"]),
                (True, "customer", ["customer", "platform"],
                 ["property_values_drift"])):
            with self.subTest(required=required, default=default,
                              values=values):
                gh = A.Gh()

                def fake(path, why, required=required, default=default,
                         values=values):
                    if path.endswith("/properties/schema"):
                        p = {"property_name": "group", "required": required,
                             "allowed_values": values}
                        if default is not None:
                            p["default_value"] = default
                        return [p]
                    return {} if path == f"/orgs/{A.ORG}" else []
                gh.get = fake
                org = A.audit_org(gh)
                self.assertEqual(org["properties"], {"group": {
                    "required": required, "default": default,
                    "values": values}})
                findings, _ = A.classify(org, {}, {})
                self.assertEqual(_codes(findings), want)

    def test_missing_keys_in_the_definition_count_as_drift(self) -> None:
        """定義の鍵が無い・空のときは、 所見を出す側へ倒す（#199。 #198 の
        Reviewer B）。 API の応答の形が変わっても、 違いを隠さない。"""
        base = {"property_name": "group", "required": True,
                "default_value": "customer", "allowed_values": list(A.GROUPS)}
        for drop, over, want in (
                ("required", {}, ["property_default_drift"]),
                ("default_value", {}, ["property_default_drift"]),
                ("allowed_values", {}, ["property_values_drift"]),
                (None, {"allowed_values": None}, ["property_values_drift"]),
                (None, {"allowed_values": []}, ["property_values_drift"])):
            p = {k: v for k, v in base.items() if k != drop}
            p.update(over)
            with self.subTest(drop=drop, over=over):
                gh = A.Gh()
                gh.get = (lambda p: lambda path, why: [p]
                          if path.endswith("/properties/schema")
                          else ({} if path == f"/orgs/{A.ORG}" else []))(p)
                findings, _ = A.classify(A.audit_org(gh), {}, {})
                self.assertEqual(_codes(findings), want)

    def test_an_unreadable_schema_is_not_called_missing(self) -> None:
        """**取れないことを「無い」と言わない。** 値はそれでも見る。"""
        findings, _ = A.classify(
            _org(properties=None), {"r": _repo(properties={})}, {})
        self.assertEqual(_codes(findings), ["missing_property"])
        findings, _ = A.classify(
            _org(properties=None), {"r": _repo()}, {})
        self.assertEqual(findings, [])

    def test_a_version_in_a_property_is_found(self) -> None:
        """**版の正本は versions.yaml。** Property にも書くと 2 つになる。"""
        findings, _ = A.classify(_org(), {"r": _repo(
            properties=_props(core_version="1.2.0"))}, {})
        self.assertEqual(_codes(findings), ["second_source_of_truth"])


class ItGuardsThePublicBoundaryTest(unittest.TestCase):
    """**Public への混入は取り消せない。** 分類・名前と公開範囲を照らす。"""

    def _find(self, name, private, group):
        props = {} if group is None else {"group": group}
        findings, _ = A.classify(_org(), {name: _repo(
            private=private, properties=props)}, {})
        return findings

    def test_customer_group_on_a_public_repo_is_critical(self) -> None:
        f = self._find("r", False, "customer")
        self.assertEqual(_codes(f), ["public_customer_repo"])
        self.assertEqual(f[0]["severity"], A.CRITICAL)

    def test_a_public_customer_repo_is_critical_whatever_its_group(self) -> None:
        """分類を付け忘れた・違う値の顧客の Repository も、 名前で見つける。"""
        for group in ("customer", "infrastructure", None, "unknown"):
            with self.subTest(group=group):
                f = self._find("customer-a", False, group)
                crit = [x for x in f if x["severity"] == A.CRITICAL]
                self.assertEqual(_codes(crit), ["public_customer_repo"])
        f = self._find("customer-a", False, "customer")
        self.assertEqual(len(f), 1, "同じ Repository に Critical を 2 つ並べない")
        self.assertIn("customer-", f[0]["message"])
        self.assertIn("group=customer", f[0]["message"])

    def test_a_customer_repo_needs_the_customer_group(self) -> None:
        f = self._find("customer-a", True, "platform")
        self.assertEqual(_codes(f), ["customer_repo_group"])
        self.assertEqual(f[0]["severity"], A.WARNING)

    def test_only_the_listed_repo_may_be_public(self) -> None:
        """**ほかは Private のはず。** Core は案件の長期 Branch を、 文書は顧客
        Repository の名前を持つ（前の `data_classification=internal` の Warning
        の代わり。 #195 の Reviewer A・B）。"""
        self.assertEqual(A.PUBLIC_OK, (".github",))
        self.assertEqual(self._find(".github", False, "infrastructure"), [])
        for name, group in (("core-a", "platform"), ("docs", "infrastructure"),
                            ("my-customer-a", "tools"), (".github-x", None)):
            with self.subTest(name=name):
                f = self._find(name, False, group)
                self.assertIn("public_unexpected", _codes(f))
                hit = next(x for x in f if x["code"] == "public_unexpected")
                self.assertEqual(hit["severity"], A.WARNING)

    def test_the_name_is_read_without_case(self) -> None:
        f = self._find("Customer-A", False, "infrastructure")
        crit = [x for x in f if x["severity"] == A.CRITICAL]
        self.assertEqual(_codes(crit), ["public_customer_repo"])
        self.assertEqual(_codes(self._find("CUSTOMER-a", True, "platform")),
                         ["customer_repo_group"])

    def test_an_archived_public_repo_is_still_watched(self) -> None:
        """archived でも Public なら中身は読める。 公開範囲だけは照らす。"""
        for name, group, code, sev in (
                ("customer-a", None, "public_customer_repo", A.CRITICAL),
                ("r", "customer", "public_customer_repo", A.CRITICAL),
                ("core-a", "platform", "public_unexpected", A.WARNING)):
            with self.subTest(name=name):
                findings, _ = A.classify(_org(), {name: _repo(
                    archived=True, private=False, files={},
                    properties={} if group is None else {"group": group})}, {})
                self.assertEqual(_codes(findings), [code])
                self.assertEqual(findings[0]["severity"], sev)
        findings, _ = A.classify(_org(), {"customer-a": _repo(
            archived=True, files={}, properties={"group": "platform"})}, {})
        self.assertEqual(findings, [], "archived の Private は照らさない")

    def test_a_private_repo_may_hold_customer_data(self) -> None:
        self.assertEqual(self._find("customer-a", True, "customer"), [])
        self.assertEqual(self._find("Customer-B", True, "customer"), [])

    def test_the_customer_group_needs_a_customer_name(self) -> None:
        """**値を決めずに作った Repository を見つける。** 既定値が customer なので、
        前の分類の unclassified の役目を名前で持つ（#199）。"""
        f = self._find("r", True, "customer")
        self.assertEqual(_codes(f), ["customer_group_name"])
        self.assertEqual(f[0]["severity"], A.WARNING)
        f = self._find("r", False, "customer")
        self.assertEqual(_codes(f), ["public_customer_repo"],
                         "Public なら Critical だけを出す")
        findings, _ = A.classify(_org(), {"r": _repo(
            archived=True, files={}, properties={"group": "customer"})}, {})
        self.assertEqual(findings, [], "archived の Private は照らさない")


class ItKeepsTheFormTypesUsableTest(unittest.TestCase):
    """**Form の `type:` が Organization に無いと、 黙って種別なしに戻る。**

    Form に存在しない種別を書いたときの挙動は公式文書に無い。 種別の名前を
    Organization 側で変えたり無効にしたりしても、 Form はそのまま残る。
    """

    def test_a_type_missing_in_the_org_is_found(self) -> None:
        local = {"form_types": {"experiment.yml": "Experiment",
                                "feature.yml": "Feature"}}
        findings, _ = A.classify(
            _org(issue_types=["Task", "Bug", "Feature"]), {}, local)
        self.assertEqual(_codes(findings), ["form_type_missing"])
        self.assertIn("experiment.yml", findings[0]["message"])

    def test_nothing_is_claimed_when_the_types_are_unknown(self) -> None:
        """**取れないことを「無い」と言わない。**"""
        local = {"form_types": {"experiment.yml": "Experiment"}}
        findings, _ = A.classify(_org(issue_types=None), {}, local)
        self.assertEqual(findings, [])

    def test_a_disabled_type_is_not_usable(self) -> None:
        """無効にした種別は、 一覧にあっても Form から使えない。"""
        gh = A.Gh()

        def fake(path, why):
            if path.endswith("/issue-types"):
                return [{"name": "Feature", "is_enabled": True},
                        {"name": "Experiment", "is_enabled": False}]
            return {} if path == f"/orgs/{A.ORG}" else []
        gh.get = fake
        self.assertEqual(A.audit_org(gh)["issue_types"], ["Feature"])

    def test_the_types_are_read_from_the_real_forms(self) -> None:
        got = A._form_types(HERE.parents[1])
        self.assertLessEqual({"bug.yml", "experiment.yml", "feature.yml"},
                             set(got))
        self.assertNotIn("config.yml", got, "config.yml は Form ではない")
        self.assertEqual(got["feature.yml"], "Feature")


class ItComparesTheDocumentWithTheImplementationTest(unittest.TestCase):
    """**文章に書いた数字は、 実装が増えても変わらない。**

    実測で 5 Repository が「63 ケース」と書いていたが、 実行すると 65。
    人では気づけない種類の drift。 件数は文書に書かない（#406）ので、 書いていれば数が合っていても知らせる。
    """

    def test_a_written_count_is_found(self) -> None:
        local = {"guard_cases": 65, "documented_cases": {"a": 63, "b": 65}}
        findings, _ = A.classify(_org(), {}, local)
        self.assertEqual(sorted(f["repo"] for f in findings), ["a", "b"])
        by = {f["repo"]: f for f in findings}
        self.assertEqual({f["code"] for f in findings}, {"claude_md_count"})
        self.assertIn("63", by["a"]["message"])
        self.assertIn("実行すると 65", by["a"]["message"])
        self.assertNotIn("実行すると", by["b"]["message"])
        self.assertIn("件数は書かない", by["b"]["message"])

    def test_a_written_count_is_found_when_the_count_is_unknown(self) -> None:
        """実件数が分からなくても、 書いた件数は知らせる（数の正しさは言わない）。"""
        local = {"guard_cases": None, "documented_cases": {"a": 63}}
        findings, _ = A.classify(_org(), {}, local)
        self.assertEqual([f["repo"] for f in findings], ["a"])
        self.assertNotIn("実行すると", findings[0]["message"])

    def test_a_repo_without_a_number_is_not_flagged(self) -> None:
        local = {"guard_cases": 65, "documented_cases": {"a": None}}
        findings, _ = A.classify(_org(), {}, local)
        self.assertEqual(findings, [])

    def test_the_number_is_read_from_the_text(self) -> None:
        self.assertEqual(
            A._documented_case_count("が 65 ケースで検証している"), 65)
        self.assertEqual(A._documented_case_count("63ケース"), 63)
        self.assertIsNone(A._documented_case_count("件数の記載なし"))


class _FakeGh:
    """`Gh` と同じ形（`get` と `unknown`）。 道ごとの値を返し、 無い道は取れなかったとする。"""

    def __init__(self, routes: dict) -> None:
        self.routes, self.unknown = routes, []

    def get(self, path: str, why: str):
        if path not in self.routes:
            self.unknown.append(f"{why}: Not Found (HTTP 404)")
            return None
        return self.routes[path]


#: 2026-12-29 に読んだ Organization の値（member の作成は不可。 削除・移譲と外の協力者の招待は member にもできる）
TODAY = {A.MEMBER_PUBLIC: False, A.MEMBER_PRIVATE: False, A.MEMBER_VISIBILITY: False,
         A.MEMBER_DELETE: True, A.MEMBER_INVITE: True}
#: 作業者も Private の顧客 Repository を作れるようにした後の形（MirumeAI/development-docs#1477）
DECIDED = {**TODAY, A.MEMBER_PRIVATE: True, A.MEMBER_DELETE: False, A.MEMBER_INVITE: False}


class ItKeepsMemberCreationToPrivateCustomerReposTest(unittest.TestCase):
    """**作業者が作るのは Private の顧客 Repository だけ**（2026-12-29 の利用者の決定 a・NR3-1-b・NR3-2-d）。

    GitHub は作る権利を Team ごとにも名前ごとにも絞れず、 Free では Private だけにも絞れない。
    Public も作れる形は人が受け入れ（Exception）、 並びに無い Public を Critical で見つける（#753）。
    作った人が admin のうちに効く物は Owner だけに絞る。
    """

    @staticmethod
    def _find(mp: dict) -> list:
        findings, _ = A.classify(_org(member_privileges=mp), {}, {})
        return findings

    def test_today_and_the_decided_form_have_no_findings(self) -> None:
        self.assertEqual(self._find(TODAY), [])
        self.assertEqual(self._find(DECIDED), [])

    def test_each_opening_is_critical(self) -> None:
        for change, code in (({A.MEMBER_VISIBILITY: True}, "member_visibility_change"),
                             ({A.MEMBER_DELETE: True}, "member_delete_with_creation")):
            with self.subTest(code=code):
                findings = self._find({**DECIDED, **change})
                self.assertEqual(_codes(findings), [code])
                self.assertEqual(findings[0]["severity"], A.CRITICAL)
                self.assertEqual(findings[0]["repo"], "(org) MirumeAI")

    def test_invites_are_a_plan_limit_outside_enterprise_cloud(self) -> None:
        """**招待を Owner だけに絞れるのは GitHub Enterprise Cloud だけ**（MirumeAI/.github#749）。

        ほかの Plan では直せないので、 所見でなく Exception に数える（所見 / Exception を混ぜない）。
        """
        mp = {**DECIDED, A.MEMBER_INVITE: True}
        for plan in ("free", "team", None):
            with self.subTest(plan=plan):
                findings, exceptions = A.classify(_org(plan=plan, member_privileges=mp), {}, {})
                self.assertEqual(findings, [])
                caps = [e for e in exceptions if e["capability"] == "outside_collaborator_invites"]
                self.assertEqual(len(caps), 1, exceptions)
                self.assertIn("Enterprise Cloud", caps[0]["reason"])
        findings, exceptions = A.classify(_org(plan="enterprise", member_privileges=mp), {}, {})
        self.assertEqual(_codes(findings), ["member_invite_with_creation"])
        self.assertEqual(findings[0]["severity"], A.CRITICAL)
        self.assertFalse([e for e in exceptions if e["capability"] == "outside_collaborator_invites"])
        # member が作れないうちは、 招待ができても数えない（admin は管理者チームと Owner だけ）
        findings, exceptions = A.classify(_org(plan="free", member_privileges=TODAY), {}, {})
        self.assertFalse([e for e in exceptions if e["capability"] == "outside_collaborator_invites"])

    def test_visibility_is_found_even_when_members_cannot_create(self) -> None:
        self.assertEqual(_codes(self._find({**TODAY, A.MEMBER_PUBLIC: True, A.MEMBER_VISIBILITY: True})),
                         ["member_visibility_change"])

    def test_public_creation_is_the_accepted_decision(self) -> None:
        """**人が受け入れた形は所見でなく Exception**（理由に決定の場所。 #753）。"""
        for mp in ({**DECIDED, A.MEMBER_PUBLIC: True}, {**TODAY, A.MEMBER_PUBLIC: True}):
            with self.subTest(private=mp[A.MEMBER_PRIVATE]):
                findings, exceptions = A.classify(_org(plan="free", member_privileges=mp), {}, {})
                self.assertEqual(findings, [])
                got = [e for e in exceptions if e["capability"] == "member_public_creation"]
                self.assertEqual(len(got), 1, exceptions)
                self.assertIn("MirumeAI/development-docs#1477", got[0]["reason"])
                self.assertIn("NR3-1-b", got[0]["reason"])
        _, exceptions = A.classify(_org(member_privileges=DECIDED), {}, {})
        self.assertFalse([e for e in exceptions if e["capability"] == "member_public_creation"])

    def test_an_unexpected_public_repo_is_critical_while_members_can_create_public(self) -> None:
        """**作業者が誤って Public を作ったら強く出す。** 読めない・作れないときは今どおり Warning。"""
        public = {**DECIDED, A.MEMBER_PUBLIC: True}
        for mp, sev in ((public, A.CRITICAL), (DECIDED, A.WARNING), ({}, A.WARNING),
                        ({k: None for k in A.MEMBER_PRIVILEGES}, A.WARNING)):
            for archived in (False, True):
                with self.subTest(mp=mp.get(A.MEMBER_PUBLIC), archived=archived):
                    findings, _ = A.classify(_org(member_privileges=mp), {"new-repo": _repo(
                        private=False, archived=archived,
                        properties={"group": "tools"})}, {})
                    hit = [f for f in findings if f["code"] == "public_unexpected"]
                    self.assertEqual(len(hit), 1, findings)
                    self.assertEqual(hit[0]["severity"], sev)
                    self.assertEqual("作業者が誤って" in hit[0]["message"], sev == A.CRITICAL)
        # 並びの中の Public（.github）と、 顧客の Public（前から Critical）は変わらない
        findings, _ = A.classify(_org(member_privileges=public), {".github": _repo(
            private=False, properties={"group": "infrastructure"})}, {})
        self.assertFalse([f for f in findings if f["code"] == "public_unexpected"])
        findings, _ = A.classify(_org(member_privileges=public), {"customer-a-b": _repo(private=False)}, {})
        self.assertEqual([f["severity"] for f in findings if f["code"] == "public_customer_repo"], [A.CRITICAL])

    def test_what_cannot_be_read_is_unknown_not_a_finding(self) -> None:
        """Owner でない資格では応答に入らない。 **推測で埋めない。**"""
        self.assertEqual(self._find({k: None for k in A.MEMBER_PRIVILEGES}), [])
        gh = _FakeGh({"/orgs/MirumeAI": {"plan": {"name": "free"}}})
        out = A.audit_org(gh)
        self.assertEqual(out["member_privileges"], {k: None for k in A.MEMBER_PRIVILEGES})
        self.assertEqual(len([u for u in gh.unknown if "member の権限" in u]), 1, gh.unknown)
        gh = _FakeGh({"/orgs/MirumeAI": {"plan": {"name": "free"}, **DECIDED}})
        self.assertEqual(A.audit_org(gh)["member_privileges"], DECIDED)
        self.assertFalse([u for u in gh.unknown if "member の権限" in u], gh.unknown)

    def test_an_unread_organization_is_counted_once(self) -> None:
        gh = _FakeGh({})
        A.audit_org(gh)
        self.assertEqual(len([u for u in gh.unknown if u.startswith("Organization の")]), 1, gh.unknown)

    def test_a_direct_collaborator_is_found(self) -> None:
        """**権限は Team だけに付ける。** 作った人に直の admin が残っていれば出す。"""
        for direct, codes in ((None, []), (0, []), (1, ["direct_collaborator"])):
            with self.subTest(direct=direct):
                findings, _ = A.classify(_org(), {"r": _repo(direct=direct)}, {})
                self.assertEqual(_codes(findings), codes)
        findings, _ = A.classify(_org(), {"r": _repo(direct=2, archived=True)}, {})
        self.assertEqual(findings, [], "archived は棚卸し対象外")

    def test_the_count_is_read_for_each_repository(self) -> None:
        name = "customer-example-part"
        base = f"/repos/MirumeAI/{name}"
        routes = {"/orgs/MirumeAI/repos?per_page=100": [{"name": name, "private": True,
                                                         "default_branch": "main"}],
                  "/orgs/MirumeAI/properties/values": [],
                  f"{base}/collaborators?affiliation=direct&per_page=100": [{"login": "worker"}],
                  f"{base}/collaborators?affiliation=outside&per_page=100": [{"login": "guest"}, {"login": "x"}]}
        got = A.audit_repos(_FakeGh(routes))[name]
        self.assertEqual((got["direct"], got["outside"]), (1, 2))
        del routes[f"{base}/collaborators?affiliation=outside&per_page=100"]
        gh = _FakeGh(routes)
        self.assertIsNone(A.audit_repos(gh)[name]["outside"])
        self.assertTrue([u for u in gh.unknown if u.startswith(f"{name} の外の協力者")], gh.unknown)
        del routes[f"{base}/collaborators?affiliation=direct&per_page=100"]
        gh = _FakeGh(routes)
        self.assertIsNone(A.audit_repos(gh)[name]["direct"])
        self.assertTrue([u for u in gh.unknown if u.startswith(f"{name} の直の協力者")], gh.unknown)


class ItFindsOutsideCollaboratorsTest(unittest.TestCase):
    """**外の協力者は使わない。** 招待を絞れない Plan の補いとして、 Repository ごとに出す（#749）。"""

    def test_a_customer_repository_is_critical(self) -> None:
        for name, props in (("r", {"group": "customer"}), ("customer-a-b", {"group": "customer"})):
            with self.subTest(name=name):
                findings, _ = A.classify(_org(), {name: _repo(properties=props, outside=1)}, {})
                f = [x for x in findings if x["code"] == "outside_collaborator"]
                self.assertEqual(len(f), 1, findings)
                self.assertEqual(f[0]["severity"], A.CRITICAL)
                self.assertIn("顧客の値", f[0]["message"])

    def test_another_repository_is_a_warning(self) -> None:
        findings, _ = A.classify(_org(), {"r": _repo(outside=2)}, {})
        self.assertEqual(_codes(findings), ["outside_collaborator"])
        self.assertEqual(findings[0]["severity"], A.WARNING)

    def test_none_or_unread_is_not_a_finding(self) -> None:
        for outside in (None, 0):
            with self.subTest(outside=outside):
                findings, _ = A.classify(_org(), {"r": _repo(outside=outside)}, {})
                self.assertEqual(findings, [])


#: 決まりどおりの画面の設定（作る道具の REPO_SETTINGS と同じ）
GOOD_SETTINGS = {**A.MERGE_SETTINGS, **A.TAB_SETTINGS}


class ItChecksTheRepositoryScreensTest(unittest.TestCase):
    """**画面の設定（merge の方式・Branch の削除・tab・About・Alerts）を照らす**（MirumeAI/.github#771）。

    2026-12-30 に、 docker-setup だけ merge commit と rebase が通り、 Branch を消さず、 Alerts も無効だったのを
    監査が見落とした。 決まりがある物は Warning、 決まりの無い物は Info。 Critical は足さない。
    """

    def _find(self, **kw):
        findings, _ = A.classify(_org(), {"r": _repo(**kw)}, {})
        return findings

    def test_the_decided_form_has_no_findings(self) -> None:
        self.assertEqual(self._find(settings=dict(GOOD_SETTINGS), alerts=True, description="説明"), [])

    def test_unread_values_are_not_findings(self) -> None:
        """読めなかった値（None・鍵が無い）は所見にしない（入口が UNKNOWN に数えた）。"""
        self.assertEqual(self._find(), [])
        self.assertEqual(self._find(settings=None, alerts=None, description=None), [])
        self.assertEqual(self._find(settings={k: None for k in GOOD_SETTINGS}), [])

    def test_each_merge_setting_is_a_warning(self) -> None:
        for key, value in A.MERGE_SETTINGS.items():
            with self.subTest(key=key):
                findings = self._find(settings={**GOOD_SETTINGS, key: not value})
                self.assertEqual(_codes(findings), ["merge_settings_drift"])
                self.assertEqual(findings[0]["severity"], A.WARNING)
                self.assertIn(f"{key}={not value}", findings[0]["message"])

    def test_alerts_off_is_a_warning(self) -> None:
        findings = self._find(alerts=False)
        self.assertEqual(_codes(findings), ["dependabot_alerts_off"])
        self.assertEqual(findings[0]["severity"], A.WARNING)

    def test_tabs_and_an_empty_about_are_info(self) -> None:
        findings = self._find(settings={**GOOD_SETTINGS, "has_wiki": True, "has_projects": True})
        self.assertEqual(_codes(findings), ["unused_tabs"])
        self.assertEqual(findings[0]["severity"], A.INFO)
        self.assertIn("Wiki・Projects", findings[0]["message"])
        self.assertNotIn("Public", findings[0]["message"])
        public = self._find(private=False, settings={**GOOD_SETTINGS, "has_wiki": True}, properties={})
        self.assertIn("Public", [f for f in public if f["code"] == "unused_tabs"][0]["message"])
        findings = self._find(description="")
        self.assertEqual(_codes(findings), ["about_empty"])
        self.assertEqual(findings[0]["severity"], A.INFO)

    def test_no_screen_finding_is_critical(self) -> None:
        """`--exit-code` の結果を変えない。"""
        bad = {k: not v for k, v in GOOD_SETTINGS.items()}
        findings = self._find(settings=bad, alerts=False, description="")
        self.assertEqual(_codes(findings), ["about_empty", "dependabot_alerts_off",
                                            "merge_settings_drift", "unused_tabs"])
        self.assertFalse([f for f in findings if f["severity"] == A.CRITICAL])

    def test_archived_repositories_are_skipped(self) -> None:
        findings, _ = A.classify(_org(), {"r": _repo(archived=True, alerts=False, description="")}, {})
        self.assertEqual(findings, [])

    def test_the_values_are_read_for_each_repository(self) -> None:
        name = "example"
        base = f"/repos/MirumeAI/{name}"

        class _Flags(_FakeGh):
            def __init__(self, routes, flags):
                super().__init__(routes)
                self.flags = flags

            def enabled(self, path, why):
                if path not in self.flags:
                    self.unknown.append(f"{why}: 確かめられない")
                    return None
                return self.flags[path]

        routes = {"/orgs/MirumeAI/repos?per_page=100": [{"name": name, "private": True,
                                                         "default_branch": "main", "description": None}],
                  "/orgs/MirumeAI/properties/values": [],
                  base: {**GOOD_SETTINGS, "allow_merge_commit": True, "name": name}}
        got = A.audit_repos(_Flags(routes, {f"{base}/vulnerability-alerts": False}))[name]
        self.assertEqual(got["settings"], {**GOOD_SETTINGS, "allow_merge_commit": True})
        self.assertIs(got["alerts"], False)
        self.assertEqual(got["description"], "")
        # 取れなければ None（所見にしない）。 有効かを読む口の無い入口も、 確かめられないと数える
        del routes[base]
        gh = _FakeGh(routes)
        got = A.audit_repos(gh)[name]
        self.assertIsNone(got["settings"])
        self.assertIsNone(got["alerts"])
        self.assertTrue([u for u in gh.unknown if u.startswith(f"{name} の Dependabot Alerts")], gh.unknown)
        routes["/orgs/MirumeAI/repos?per_page=100"][0].pop("description")
        self.assertIsNone(A.audit_repos(_FakeGh(routes))[name]["description"])

    def test_enabled_reads_the_status(self) -> None:
        """204 は有効・404 は無効・ほかは UNKNOWN（黙って消さない）。 Plan の制約は数えない。"""
        import subprocess
        cases = ((0, "", True, 0), (1, "gh: Not Found (HTTP 404)", False, 0),
                 (1, "gh: Forbidden (HTTP 403)", None, 1),
                 (1, "gh: Upgrade to GitHub Pro to enable this feature. (HTTP 403)", None, 0))
        for code, err, want, unknown in cases:
            with self.subTest(err=err):
                gh = A.Gh()
                gh.bin = "/nonexistent"

                class _R:
                    returncode = code
                    stdout = ""
                    stderr = err

                orig = subprocess.run
                seen = []
                subprocess.run = lambda args, **k: (seen.append(args), _R())[1]
                try:
                    self.assertIs(gh.enabled("/x", "テスト"), want)
                finally:
                    subprocess.run = orig
                self.assertEqual(len(gh.unknown), unknown, gh.unknown)
                self.assertEqual(seen[0][1:4], ["api", "-X", "GET"])
        gh = A.Gh()
        gh.bin = None
        self.assertIsNone(gh.enabled("/x", "テスト"))
        self.assertIn("gh コマンドが無い", gh.unknown[0])

    def test_the_create_tool_uses_the_same_settings(self) -> None:
        """顧客 Repository を作る道具が入れる設定と、 監査の決めた値が同じ（判定を 2 つにしない）。"""
        import new_customer_repo as N
        self.assertEqual(N.REPO_SETTINGS, GOOD_SETTINGS)


class ItNeverWritesTest(unittest.TestCase):
    """**監査が設定を変えないこと。**

    変えてしまうと、 監査結果そのものが信用できなくなる。
    """

    def test_only_get_is_used(self) -> None:
        src = (HERE / "org_audit.py").read_text(encoding="utf-8")
        import re
        # コメントと docstring を外してから見る
        body = "\n".join(re.sub(r"#.*$", "", ln) for ln in src.splitlines())
        for bad in ('"-X", "POST"', '"-X", "PUT"', '"-X", "PATCH"',
                    '"-X", "DELETE"', '"--method"'):
            self.assertNotIn(bad, body, f"書き込みを使っています: {bad}")
        self.assertIn('"-X", "GET"', body, "GET を明示していません")

    def test_the_free_plan_is_reported_as_an_exception(self) -> None:
        _, exceptions = A.classify(_org(plan="free"), {}, {})
        self.assertTrue(any(e["capability"] == "org_rulesets"
                            for e in exceptions))

    def test_a_paid_plan_has_no_org_exception(self) -> None:
        _, exceptions = A.classify(_org(plan="team"), {}, {})
        self.assertEqual(exceptions, [])


if __name__ == "__main__":
    unittest.main()
