"""門番の設定の見本 `config/gdm-inspection-engine/gdm_guard_policy.json` の形を照らす。

撮像側の起動の土台は、 設定の置き場所の直下の門番の設定の元 `gdm_guard_policy.json`（Git の外）が無いと起こさない。
元は、 人がこの見本から作って置く（Agent は置かず、 中身も権限も変えない）。 見本の形が崩れていると、 元も崩れて
起こす段で止まるか、 書き違えた鍵が黙って読まれず、 開くつもりの入口が管理者専用のまま・閉じるつもりの入口が
開いたままになる。 ここでは、 撮像側の門番が断る形（書式の正本は撮像側の `configs/gdm_guard_policy.example.json`）を、
Core を import せずに小さく照らす。 入口を開いてよいかは決めない（入口を開く・`allow_ports` を広げる変更は、 守りの
境として人の判断が要る）。 正本は MirumeAI/development-docs の `04_environment/inspection_system_operation.md` の
「門番の設定の元」。
"""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "config" / "gdm-inspection-engine" / "gdm_guard_policy.json"
#: 前の名前の門番の設定（使わない。 混入の検査も止める）
FORMER = ROOT / "config" / "gdm-inspection-engine" / "pdm_guard_policy.json"

#: 撮像側の門番が読む鍵（`_` で始まる鍵は説明として読まれない）
TOP_KEYS = ("app_name", "allow_ports", "roles", "features")
EXACT_KEYS = ("view_exact", "operator_exact", "demo_exact")
PREFIX_KEYS = ("operator_prefixes", "demo_prefixes")
ROLE_KEYS = (*EXACT_KEYS, *PREFIX_KEYS, "demo_login")
FEATURE_KEYS = ("prefixes", "feature")


def _named(d: dict) -> "list[str]":
    """説明でない鍵（`_` で始まらない鍵）。"""
    return [k for k in d if not str(k).startswith("_")]


def problems(data: object) -> "list[str]":
    """門番の設定の形の誤りを並べる。 **空なら誤り無し。**"""
    if not isinstance(data, dict):
        return ["全体が JSON の object でない"]
    out: "list[str]" = []
    out += [f"知らない鍵（書き違いは黙って読まれない）: {k}" for k in _named(data) if k not in TOP_KEYS]
    out += [f"鍵が無い: {k}" for k in ("allow_ports", "roles", "features") if k not in data]
    if "app_name" in data and not isinstance(data["app_name"], str):
        out.append("app_name: 文字でない")
    ports = data.get("allow_ports", [])
    if not isinstance(ports, list):
        out.append("allow_ports: 並びでない")
    else:
        out += [f"allow_ports: 数字の字でない: {p!r}" for p in ports if not (isinstance(p, str) and p.isdigit())]
    roles = data.get("roles", {})
    if not isinstance(roles, dict):
        out.append("roles: object でない")
        roles = {}
    out += [f"roles: 知らない鍵（書き違いは黙って読まれない）: {k}" for k in _named(roles) if k not in ROLE_KEYS]
    for key in (*EXACT_KEYS, *PREFIX_KEYS):
        items = roles.get(key, [])
        if not isinstance(items, list) or not all(isinstance(p, str) for p in items):
            out.append(f"roles.{key}: 文字の並びでない")
            continue
        for p in items:
            if not p.startswith("/"):
                out.append(f"roles.{key}: '/' で始まらない: {p}")
            elif key in PREFIX_KEYS and not p.endswith("/"):
                out.append(f"roles.{key}: '/' で終わらない（前方一致が広がる）: {p}")
    if "/" in (roles.get("demo_prefixes") or []):
        out.append("roles.demo_prefixes: '/' はすべての入口をデモの役に開くので書けない")
    login = roles.get("demo_login", "")
    if not (isinstance(login, str) and login == login.strip()):
        out.append("roles.demo_login: 前後に空白の無い 1 つの文字で書く（空なら名指しなし）")
    view, operator = roles.get("view_exact"), roles.get("operator_exact")
    if isinstance(view, list) and isinstance(operator, list):
        both = sorted({p for p in view if isinstance(p, str)} & {p for p in operator if isinstance(p, str)})
        out += [f"view_exact と operator_exact の両方にある: {p}" for p in both]
    features = data.get("features", [])
    if not isinstance(features, list):
        out.append("features: 並びでない")
        features = []
    for rule in features:
        if not isinstance(rule, dict):
            out.append(f"features: object でない: {rule!r}")
            continue
        out += [f"features: 知らない鍵: {k}" for k in _named(rule) if k not in FEATURE_KEYS]
        if not (isinstance(rule.get("feature"), str) and rule["feature"]):
            out.append(f"features: feature が空: {rule}")
        prefixes = rule.get("prefixes")
        if not (isinstance(prefixes, list) and prefixes
                and all(isinstance(p, str) and p.startswith("/") for p in prefixes)):
            out.append(f"features: prefixes が空か、 '/' で始まらない: {rule}")
    return out


#: 照らしの試験に使う、 誤りの無い小さな形（見本を読まずに作る。 見本が崩れても、 照らしの試験は照らしだけを見る）
GOOD = {
    "_doc": ["説明"],
    "app_name": "GDM プラットフォーム",
    "allow_ports": [],
    "roles": {"view_exact": [], "operator_exact": [], "operator_prefixes": [],
              "demo_exact": [], "demo_prefixes": [], "demo_login": ""},
    "features": [{"prefixes": ["/api/a"], "feature": "f"}],
}


def _with(change) -> dict:
    data = copy.deepcopy(GOOD)
    change(data)
    return data


class GuardPolicySampleTest(unittest.TestCase):

    def test_the_sample_is_there(self) -> None:
        raw = SAMPLE.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM なしの UTF-8 で書く")
        self.assertIsInstance(json.loads(raw.decode("utf-8")), dict)

    def test_the_sample_has_no_problem(self) -> None:
        self.assertEqual(problems(json.loads(SAMPLE.read_text(encoding="utf-8"))), [])

    def test_the_former_name_is_not_there(self) -> None:
        self.assertFalse(FORMER.exists())

    def test_good_forms_have_no_problem(self) -> None:
        """開いた入口を名指しした正しい形も通す（照らしは開いてよいかを決めない）。"""
        def opened(d: dict) -> None:
            d["allow_ports"] = ["8000"]
            d["roles"].update(view_exact=["/api/x"], operator_exact=["/api/y"], operator_prefixes=["/api/z/"],
                              demo_exact=["/api/d"], demo_prefixes=["/api/e/"], demo_login="demo")
        for data in (GOOD, _with(opened), _with(lambda d: d.pop("app_name"))):
            with self.subTest(data=data):
                self.assertEqual(problems(data), [])

    def test_each_problem_is_found(self) -> None:
        """崩れた形をそれぞれ見つける（通っている照らしが、 何も確かめていないことがないように）。"""
        cases = (
            ("全体が JSON の object でない", lambda d: None, []),
            ("知らない鍵", lambda d: d.update(allow_port=["8000"]), None),
            ("鍵が無い: roles", lambda d: d.pop("roles"), None),
            ("鍵が無い: features", lambda d: d.pop("features"), None),
            ("数字の字でない", lambda d: d.update(allow_ports=["80a"]), None),
            ("数字の字でない", lambda d: d.update(allow_ports=[8000]), None),
            ("roles: 知らない鍵", lambda d: d["roles"].update(operator_prefix=["/api/"]), None),
            ("'/' で始まらない", lambda d: d["roles"].update(view_exact=["api/x"]), None),
            ("'/' で終わらない", lambda d: d["roles"].update(operator_prefixes=["/api/x"]), None),
            ("'/' で終わらない", lambda d: d["roles"].update(demo_prefixes=["/api/x"]), None),
            ("すべての入口をデモの役に開く", lambda d: d["roles"].update(demo_prefixes=["/"]), None),
            ("文字の並びでない", lambda d: d["roles"].update(operator_exact="/api/x"), None),
            ("demo_login", lambda d: d["roles"].update(demo_login=" demo"), None),
            ("demo_login", lambda d: d["roles"].update(demo_login=["demo"]), None),
            ("両方にある", lambda d: d["roles"].update(view_exact=["/api/x"], operator_exact=["/api/x"]), None),
            ("feature が空", lambda d: d["features"][0].update(feature=""), None),
            ("prefixes が空", lambda d: d["features"][0].update(prefixes=[]), None),
            ("'/' で始まらない: {", lambda d: d["features"][0].update(prefixes=["api/a"]), None),
            ("features: 知らない鍵", lambda d: d["features"][0].update(prefix=["/api/"]), None),
            ("features: 並びでない", lambda d: d.update(features={}), None),
        )
        for word, change, whole in cases:
            data = whole if whole is not None else _with(change)
            with self.subTest(word=word, data=data):
                found = problems(data)
                self.assertTrue(found, "見つけなかった")
                self.assertIn(word, "\n".join(found))


if __name__ == "__main__":
    unittest.main()
