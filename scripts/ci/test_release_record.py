#!/usr/bin/env python3
"""`release_record_check.py` が、 記録の食い違いを見つけることを確かめる。

**項目の有無だけでは足りない。** 記録どうしが食い違っていても、 書いて
あるように見えてしまう。 どれも「必要になった瞬間まで気づけない」形。

    deployed_release  に書いた版が release/ に無い
    rollback_release  に書いた版が無い（**戻せない**）
    rollback_release  が deployed_release と同じ（戻す先が今の版）
    release_id        がファイル名と違う（どちらが正しいか分からない）
"""
from __future__ import annotations

import json
import os
import re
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
CHECKER = HERE / "release_record_check.py"

#: 採用したモデルの版と、 学習用・評価用の Dataset の ID・数・大きさ・manifest の sha256（P1-07）。
RELEASE_NEW = f"""schema_version: 1
release_id: PJ999-R2026.10.1
software: {{versions_ref: versions.yaml, versions_commit: abc1234}}
inspection: {{version: PJ999-M2026.10.1, model_sha256: "{'c' * 64}", model_files: 156,
             model_bytes: 5400000000, config_commit: abc1234, calibration: 良品100枚}}
dataset:
  training: {{id: DS-PJ999-v3, files: 1200, bytes: 2100000000, manifest_sha256: "{'a' * 64}"}}
  evaluation: {{id: DS-PJ999-eval-v2, files: 300, bytes: 500000000, manifest_sha256: "{'b' * 64}"}}
runtime: {{os: Ubuntu 22.04, python: "3.10"}}
hardware: {{cameras: 5}}
validation: {{report: r.md, acceptance: a.md, smoke_test: 確認済}}
"""
RELEASE_OLD = RELEASE_NEW.replace("PJ999-R2026.10.1", "PJ999-R2026.09.2")
DEPLOYMENT = """schema_version: 1
deployed_at: 2026-10-04T09:30:00+09:00
target: {site: site-a, line: line-1, device: dev-1}
deployed_release: PJ999-R2026.10.1
rollback_release: PJ999-R2026.09.2
smoke_test: {result: PASS, checked: [起動して判定が出る, PLCへ判定が返る]}
verified: {release_hash_matches_manifest: true, operator: 担当者}
"""


def _needs_yaml() -> bool:
    try:
        import yaml                                        # noqa: F401
        return False
    except ImportError:
        return True


class _Records(unittest.TestCase):
    """正しい組を置いて、 1 か所ずつ崩す。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "release").mkdir()
        (self.root / "deployment").mkdir()
        self.new = self.root / "release" / "PJ999-R2026.10.1.yaml"
        self.old = self.root / "release" / "PJ999-R2026.09.2.yaml"
        self.dep = self.root / "deployment" / "line-1-2026-10-04.yaml"
        self.new.write_text(RELEASE_NEW, encoding="utf-8")
        self.old.write_text(RELEASE_OLD, encoding="utf-8")
        self.dep.write_text(DEPLOYMENT, encoding="utf-8")
        # **README は記録ではない。** 対象に入れると必ず落ちる。
        (self.root / "release" / "README.md").write_text("# r\n",
                                                         encoding="utf-8")
        (self.root / "deployment" / "README.md").write_text("# d\n",
                                                            encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_check(self, root: "Path | None" = None) -> tuple:
        env = dict(os.environ, CI_ROOT=str(root or self.root))
        r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class ReleaseDataTest(_Records):
    """System Release の記録の、 採用したモデルと Dataset（P1-07）。 1 か所ずつ崩す。"""

    def test_bad_model_and_dataset_entries_are_rejected(self) -> None:
        a = "a" * 64
        cases = [
            ("モデルの版の形", ("version: PJ999-M2026.10.1", "version: inspection-v12"), "inspection.version"),
            ("モデルの版の案件の記号", ("version: PJ999-M2026.10.1", "version: PJ998-M2026.10.1"),
             "inspection.version の案件の記号"),
            ("モデルの sha256", (f'model_sha256: "{"c" * 64}"', "model_sha256: deadbeef"), "inspection.model_sha256"),
            ("モデルのファイルの数", ("model_files: 156", "model_files: 0"), "inspection.model_files"),
            ("真偽を数として読まない", ("model_bytes: 5400000000", "model_bytes: true"), "inspection.model_bytes"),
            ("古い形の Dataset",
             (f'training: {{id: DS-PJ999-v3, files: 1200, bytes: 2100000000, manifest_sha256: "{a}"}}',
              "training: DS-v3"), "dataset.training は"),
            ("学習用に評価用の ID", ("id: DS-PJ999-v3", "id: DS-PJ999-eval-v3"), "dataset.training.id"),
            ("評価用の案件の記号", ("id: DS-PJ999-eval-v2", "id: DS-PJ998-eval-v2"), "dataset.evaluation.id の案件の記号"),
            ("Dataset のファイルの数", ("files: 300", "files: -1"), "dataset.evaluation.files"),
            ("数として読まれる sha256", (f'manifest_sha256: "{a}"', "manifest_sha256: 1234"),
             "dataset.training.manifest_sha256"),
            ("Dataset の欄が無い", ("files: 1200, ", ""), "dataset.training.files がありません"),
            ("使わない古い欄", ("dataset:\n", "dataset:\n  manifest_sha256: cafebabe\n"),
             "dataset.manifest_sha256 は使いません"),
            ("学習用の案件の記号", ("id: DS-PJ999-v3", "id: DS-PJ998-v3"), "dataset.training.id の案件の記号"),
            # **release_id が決まった形でないと、 案件の記号の照らしが黙って外れる**ので、 記録ごと止める
            ("release_id の月が 1 桁", ("release_id: PJ999-R2026.10.1", "release_id: PJ999-R2026.1.1"),
             "release_id が決まった形"),
            ("release_id の記号が小文字", ("release_id: PJ999-R2026.10.1", "release_id: pj999-R2026.10.1"),
             "release_id が決まった形"),
        ]
        for what, (old, new), msg in cases:
            with self.subTest(what):
                self.assertEqual(RELEASE_NEW.count(old), 1, f"置き換える所が 1 つに定まらない: {old}")
                self.new.write_text(RELEASE_NEW.replace(old, new), encoding="utf-8")
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(msg, out)
        self.new.write_text(RELEASE_NEW, encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)

    def test_the_messages_do_not_show_the_values(self) -> None:
        """形の違う欄に道や対応表を書いても、 知らせの文に出さない（欄の名前と決まった形だけを言う）。"""
        mark = "ZZ-MARK-NOT-SHOWN"
        for old in ("version: PJ999-M2026.10.1", "id: DS-PJ999-v3", "release_id: PJ999-R2026.10.1"):
            with self.subTest(old):
                key = old.split(":")[0]
                self.new.write_text(RELEASE_NEW.replace(old, f"{key}: {mark}"), encoding="utf-8")
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                lines = [ln for ln in out.splitlines() if "決まった形" in ln]
                self.assertTrue(lines, out)
                self.assertFalse([ln for ln in lines if mark in ln], "形の違う値を知らせの文に出した")


#: 渡した納品書類の任意の節（#502。 development-docs#970 の 14-A）。 名前に印を入れ、 知らせの文に値を出さないことを照らす
DOC_MARK = "ZZDOCMARK"
DELIVERED_OK = f"""delivered_documents:
  - {{name: {DOC_MARK}仕様書, version: 1, zip_sha256: "{'d' * 64}"}}
  - {{name: {DOC_MARK}仕様書, version: 2, zip_sha256: "{'e' * 64}"}}
  - {{name: {DOC_MARK}マニュアル, version: 1, zip_sha256: "{'0' * 64}"}}
"""


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class DeliveredDocumentsTest(_Records):
    """System Release の任意の節 `delivered_documents`（渡した zip ごとの文書の名前・版・zip の sha256）の形。"""

    def test_a_release_without_the_section_still_passes(self) -> None:
        self.assertNotIn("delivered_documents", RELEASE_NEW)
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_a_correct_section_passes(self) -> None:
        self.new.write_text(RELEASE_NEW + DELIVERED_OK, encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertNotIn(DOC_MARK, out)

    def test_bad_sections_are_rejected_without_the_values(self) -> None:
        sha = f'"{"d" * 64}"'
        one = lambda body: f"delivered_documents:\n  - {{{body}}}\n"  # noqa: E731
        cases = [
            ("並びでない", f"delivered_documents: {DOC_MARK}\n", "delivered_documents は、渡した zip ごとに"),
            ("空の並び", "delivered_documents: []\n", "delivered_documents は、渡した zip ごとに"),
            ("値の無い節", "delivered_documents:\n", "delivered_documents は、渡した zip ごとに"),
            ("項目が辞書でない", f"delivered_documents:\n  - {DOC_MARK}\n",
             "delivered_documents[0] は name・version・zip_sha256 を持つ形"),
            ("置き場の道の鍵", one(f"name: 仕様書, version: 1, zip_sha256: {sha}, path: {DOC_MARK}/x.zip"),
             "delivered_documents[0] に決まりの外の鍵があります"),
            ("名前に道の区切り", one(f"name: {DOC_MARK}/仕様書, version: 1, zip_sha256: {sha}"),
             "delivered_documents[0].name は文書の名前"),
            ("名前に逆斜線", one(f"name: '{DOC_MARK}\\仕様書', version: 1, zip_sha256: {sha}"),
             "delivered_documents[0].name は文書の名前"),
            ("名前に改行", one(f'name: "{DOC_MARK}\\n仕様書", version: 1, zip_sha256: {sha}'),
             "delivered_documents[0].name は文書の名前"),
            ("名前の前後の空白", one(f'name: " {DOC_MARK}", version: 1, zip_sha256: {sha}'),
             "delivered_documents[0].name は文書の名前"),
            ("名前が数", one(f"name: 2026, version: 1, zip_sha256: {sha}"), "delivered_documents[0].name は文書の名前"),
            ("名前が無い", one(f"version: 1, zip_sha256: {sha}"), "delivered_documents[0].name は文書の名前"),
            ("版が 0", one(f"name: {DOC_MARK}, version: 0, zip_sha256: {sha}"), "delivered_documents[0].version は文書の版"),
            ("版が文字", one(f"name: {DOC_MARK}, version: '1', zip_sha256: {sha}"),
             "delivered_documents[0].version は文書の版"),
            ("版が真偽", one(f"name: {DOC_MARK}, version: true, zip_sha256: {sha}"),
             "delivered_documents[0].version は文書の版"),
            ("版が無い", one(f"name: {DOC_MARK}, zip_sha256: {sha}"), "delivered_documents[0].version は文書の版"),
            ("sha256 が大文字", one(f"name: {DOC_MARK}, version: 1, zip_sha256: \"{'D' * 64}\""),
             "delivered_documents[0].zip_sha256 は渡した zip の 64 桁"),
            ("sha256 が数", one(f"name: {DOC_MARK}, version: 1, zip_sha256: {'1' * 64}"),
             "delivered_documents[0].zip_sha256 は渡した zip の 64 桁"),
            ("sha256 が短い", one(f"name: {DOC_MARK}, version: 1, zip_sha256: \"{'d' * 63}\""),
             "delivered_documents[0].zip_sha256 は渡した zip の 64 桁"),
            ("sha256 が無い", one(f"name: {DOC_MARK}, version: 1"), "delivered_documents[0].zip_sha256 は渡した zip の 64 桁"),
            ("同じ名前と版が 2 つ", DELIVERED_OK + f"  - {{name: {DOC_MARK}仕様書, version: 2, zip_sha256: {sha}}}\n",
             "delivered_documents[3] と同じ文書の名前と版の項目が、前にもあります"),
        ]
        for what, section, msg in cases:
            with self.subTest(what):
                self.new.write_text(RELEASE_NEW + section, encoding="utf-8")
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(f"PJ999-R2026.10.1.yaml: {msg}", out)
                self.assertNotIn(DOC_MARK, out, "節の値を知らせの文に出した")
        self.new.write_text(RELEASE_NEW, encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)

    def test_a_dev_reference_in_the_section_names_the_field(self) -> None:
        """開発の機体だけの設定を指す値は、 今までどおり断り、 欄の名前（節の決まった鍵）だけを出す。"""
        sha = f'"{"d" * 64}"'
        self.new.write_text(RELEASE_NEW + f"delivered_documents:\n  - {{name: MIRUME_DEV_CONFIG, version: 1, zip_sha256: {sha}}}\n",
                            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.10.1.yaml: delivered_documents[0].name が、開発の機体だけの設定", out)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class ItFindsTheMismatchesTest(_Records):

    def test_a_correct_pair_passes(self) -> None:
        code, out = self.run_check()
        self.assertEqual(code, 0, out[-400:])
        self.assertIn("release 2 件", out)
        self.assertIn("deployment 1 件", out)

    def test_a_deployed_release_that_does_not_exist(self) -> None:
        self.dep.write_text(
            DEPLOYMENT.replace("deployed_release: PJ999-R2026.10.1",
                               "deployed_release: PJ999-R9999.99.9"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("deployed_release", out)
        self.assertIn("release/ にありません", out)

    def test_a_rollback_release_that_does_not_exist(self) -> None:
        """**戻せない状態を通さないこと。**"""
        self.dep.write_text(
            DEPLOYMENT.replace("rollback_release: PJ999-R2026.09.2",
                               "rollback_release: PJ999-R0000.00.0"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("rollback_release", out)

    def test_a_rollback_equal_to_the_deployed_release(self) -> None:
        """戻す先が今の版では、 戻せていない。"""
        self.dep.write_text(
            DEPLOYMENT.replace("rollback_release: PJ999-R2026.09.2",
                               "rollback_release: PJ999-R2026.10.1"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("同じです", out)

    def test_a_missing_rollback_release(self) -> None:
        self.dep.write_text(
            "\n".join(ln for ln in DEPLOYMENT.splitlines()
                      if "rollback_release" not in ln) + "\n",
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("rollback_release がありません", out)

    def test_an_id_that_disagrees_with_the_filename(self) -> None:
        """どちらが正しいか分からなくなる。"""
        self.new.write_text(
            RELEASE_NEW.replace("release_id: PJ999-R2026.10.1",
                                "release_id: PJ999-RCHIGAU"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("ファイル名と違います", out)

    def test_a_free_text_smoke_result(self) -> None:
        self.dep.write_text(
            DEPLOYMENT.replace("result: PASS", "result: たぶん大丈夫"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("smoke_test.result", out)

    def test_an_unknown_schema_version(self) -> None:
        """**知らない形式を黙って受け付けないこと。**"""
        self.new.write_text(
            RELEASE_NEW.replace("schema_version: 1", "schema_version: 7"),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("知らない形式", out)

    def test_a_schema_version_that_only_equals_1_is_refused(self) -> None:
        """**真偽・小数・文字の版を、 等しいだけで版 1 として通さないこと**（`True == 1`・`1.0 == 1`。 #230）。"""
        for value in ("true", "yes", "1.0", '"1"'):
            for path, text in ((self.new, RELEASE_NEW), (self.dep, DEPLOYMENT)):
                with self.subTest(value=value, record=path.parent.name):
                    self.new.write_text(RELEASE_NEW, encoding="utf-8")
                    self.dep.write_text(DEPLOYMENT, encoding="utf-8")
                    path.write_text(text.replace("schema_version: 1", f"schema_version: {value}"),
                                    encoding="utf-8")
                    code, out = self.run_check()
                    self.assertEqual(code, 1, out)
                    self.assertIn("知らない形式", out)

    def test_other_spellings_of_the_integer_version_are_that_version(self) -> None:
        """YAML が整数の 1 と読む書き方（`01`・`0x1`）は、 版 1 と同じに受ける（値が同じ版を指し、 型の取り違えが起きないため。
        Issue の変更内容の「真偽でない int」のとおりの決め。 #230 の Reviewer A・B の Backlog）。"""
        for value in ("01", "0x1"):
            for path, text in ((self.new, RELEASE_NEW), (self.dep, DEPLOYMENT)):
                with self.subTest(value=value, record=path.parent.name):
                    self.new.write_text(RELEASE_NEW, encoding="utf-8")
                    self.dep.write_text(DEPLOYMENT, encoding="utf-8")
                    path.write_text(text.replace("schema_version: 1", f"schema_version: {value}"),
                                    encoding="utf-8")
                    code, out = self.run_check()
                    self.assertEqual(code, 0, out)

    def test_a_missing_field_inside_a_section(self) -> None:
        self.new.write_text(
            RELEASE_NEW.replace(", calibration: 良品100枚", ""),
            encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("inspection.calibration", out)

    def test_a_broken_yaml_is_reported_not_crashed(self) -> None:
        self.new.write_text("schema_version: 1\n  : : :\n", encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("読めません", out)


class ItDoesNothingWhereThereAreNoRecordsTest(unittest.TestCase):

    def _run(self, root: Path) -> tuple:
        env = dict(os.environ, CI_ROOT=str(root))
        r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_no_folders_is_a_no_op(self) -> None:
        """Core や platform では何もしないこと。"""
        with tempfile.TemporaryDirectory() as td:
            code, out = self._run(Path(td))
            self.assertEqual(code, 0, out[-300:])
            self.assertIn("無いので何もしません", out)

    def test_empty_folders_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "release").mkdir()
            (root / "deployment").mkdir()
            code, out = self._run(root)
            self.assertEqual(code, 0, out[-300:])


class ItNeverClaimsOkWithoutYamlTest(_Records):
    """**検査できないのに「合格」と言わないこと。**

    PyYAML が入っていない環境では記録を読めない。 そこで 0 を返すと、
    記録が壊れていても Pull Request が緑になる。 **黙って通るのが
    いちばん悪い。**

    PyYAML が入った環境でもこの経路を確かめるため、 import を塞いだ
    python で実行する（`sys.meta_path`）。
    """

    BLOCKER = """import sys
class _B:
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] == 'yaml':
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _B())
"""

    def _run_without_yaml(self, root: Path) -> tuple:
        with tempfile.TemporaryDirectory() as site:
            (Path(site) / "sitecustomize.py").write_text(
                self.BLOCKER, encoding="utf-8")
            env = dict(os.environ, CI_ROOT=str(root), PYTHONPATH=site)
            r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                               capture_output=True, text=True, env=env)
            return r.returncode, r.stdout + r.stderr

    def test_records_present_but_unreadable_is_not_ok(self) -> None:
        code, out = self._run_without_yaml(self.root)
        self.assertEqual(code, 2, out[-400:])
        self.assertIn("検査できません", out)
        self.assertNotIn("OK:", out)

    def test_no_records_without_yaml_is_fine(self) -> None:
        """記録が無ければ、 読めなくても困らない。"""
        for f in (self.new, self.old, self.dep):
            f.unlink()
        code, out = self._run_without_yaml(self.root)
        self.assertEqual(code, 0, out[-400:])


def _node(key: str, repo: str, tag="null", commit="null", more: str = "") -> str:
    """versions.yaml の Core の節を、 写しの道具の strict の読み方で読めるブロックの形で書く（#306。 前は流れの形で書いた）。
    more は節に足す項目を `, 鍵: 値` で続けた字（節の中の 2 つの空白で字下げした行にする）。"""
    lines = [f"{key}:", f"  repository: {repo}", f"  tag: {tag}", f"  commit: {commit}"]
    for item in filter(None, (i.strip() for i in more.split(","))):
        k, _, v = item.partition(":")
        lines.append(f"  {k.strip()}: {v.strip()}")
    return "\n".join(lines) + "\n"


def _more(text: str, commit: str, more: str) -> str:
    """text の `commit: <commit>` の節に、 項目（`, 鍵: 値` で続けた字）を足す。"""
    old = f"  commit: {commit}\n"
    assert text.count(old) == 1, old
    return text.replace(old, _node("x", "r", commit=commit, more=more).split("\n", 3)[3])


VERSIONS_UNSELECTED = ("schema_version: 3\n" + _node("gdm_inspection_engine", "MirumeAI/GDM-inspection-engine")
                       + _node("gdm_inspection", "MirumeAI/GDM-inspection"))
#: Core の写しを渡す環境の変数（今の名前と、 段 6 で替えた前の名前。 #281）。 試験の外の環境から持ち込まない
CORE_ROOT_NAMES = ("CORE_ROOT_GDM_INSPECTION_ENGINE", "CORE_ROOT_GDM_INSPECTION",
                   "CORE_ROOT_IMAGE_ACQUISITION_PDM", "CORE_ROOT_PDM", "CORE_ROOT_GDM_MACHINE_VISION",
                   "CORE_ROOT_GDM_MACHINE_VISION_ENGINE")


def _versions(ia=(None, None), pdm=(None, None), extra="") -> str:
    def v(x):
        return "null" if x is None else x
    return ("schema_version: 3\n"
            + _node("gdm_inspection_engine", "MirumeAI/GDM-inspection-engine", v(ia[0]), v(ia[1]))
            + _node("gdm_inspection", "MirumeAI/GDM-inspection", v(pdm[0]), v(pdm[1])) + extra)


def _mv(tag=None, commit=None, extra_node="", core_set="machine_vision", extra="", engine=None) -> str:
    """schema 4 のマシンビジョンの組の versions.yaml（#317）。 engine は engine の節の (tag, commit)（None なら節を書かない。
    #351）。"""
    def v(x):
        return "null" if x is None else x
    eng = ("" if engine is None else
           _node("gdm_machine_vision_engine", "MirumeAI/GDM-machine-vision-engine", v(engine[0]), v(engine[1])))
    return ("schema_version: 4\n"
            f"core_set: {core_set}\n"
            + _node("gdm_machine_vision", "MirumeAI/GDM-machine-vision", v(tag), v(commit), extra_node) + eng + extra)


def _v2(text: str) -> str:
    """_versions の形の versions.yaml を、 段 6 で外した前の形（形の版 2 の前の鍵と前の Repository の名前）で書いた物（#281）。"""
    # 置き換える所がそれぞれ 1 つあることを確かめる（材料の書き方を変えて、 黙って前の鍵が入らなくならないように。
    # #327 の Reviewer A の所見 1）
    for old, new in (("schema_version: 3\n", "schema_version: 2\n"),
                     ("\ngdm_inspection_engine:\n", "\nimage_acquisition_pdm:\n"), ("\ngdm_inspection:\n", "\npdm:\n"),
                     ("repository: MirumeAI/GDM-inspection-engine\n", "repository: MirumeAI/Image-Acquisition-PDM\n"),
                     ("repository: MirumeAI/GDM-inspection\n", "repository: MirumeAI/PDM\n")):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


#: 前の形の Core の節（未選択。 段 6 で外した前の鍵と前の Repository の名前。 #281）
_IA_OLD = _node("image_acquisition_pdm", "MirumeAI/Image-Acquisition-PDM")
_PDM_OLD = _node("pdm", "MirumeAI/PDM")


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class VersionsYamlTest(unittest.TestCase):
    """`versions.yaml` は選択だけ。 **形の違う選択を黙って受け付けない**（P1-04）。"""

    A40, B40 = "a" * 40, "b" * 40

    def _run(self, text: str, env_extra: "dict | None" = None) -> tuple:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "versions.yaml").write_text(text, encoding="utf-8")
            env = dict(os.environ, CI_ROOT=td, **(env_extra or {}))
            for k in CORE_ROOT_NAMES:
                if not (env_extra and k in env_extra):
                    env.pop(k, None)
            r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                               capture_output=True, text=True, env=env)
            return r.returncode, r.stdout + r.stderr

    def test_unselected_passes(self) -> None:
        code, out = self._run(VERSIONS_UNSELECTED)
        self.assertEqual(code, 0, out)
        self.assertIn("versions.yaml: 未選択", out)

    def test_the_template_passes(self) -> None:
        tpl = (HERE.parents[1] / "templates" / "customer-project" / "versions.yaml")
        code, out = self._run(tpl.read_text(encoding="utf-8"))
        self.assertEqual(code, 0, out)
        self.assertIn("versions.yaml: 未選択", out)

    def test_a_selection_passes_the_form_and_says_what_it_did_not_check(self) -> None:
        code, out = self._run(_versions(("v0.12.3", self.A40), ("v0.4.0", self.B40)))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine v0.12.3・gdm_inspection v0.4.0", out)
        self.assertIn("Core の写しを CORE_ROOT_GDM_INSPECTION_ENGINE・CORE_ROOT_GDM_INSPECTION に渡したときだけ照らす", out)

    def test_the_bundle_and_wheel_hashes_are_optional_and_checked(self) -> None:
        """Core の節の配布物の束の hash（sha256sums_sha256）と本体の wheel の sha256（wheel_sha256）は任意。 書くなら 64 桁の
        小文字の 16 進で、 選んだ Core にだけ書ける（#204）。"""
        # 引用符で囲まない字のまま書く（撮像側の Core の起動の土台が読む形。 #538）。 数字だけの 64 桁は YAML が数と読むので、
        # 16 進の字を混ぜる
        h1, h2 = "1" * 63 + "a", "f" * 64
        ok = _more(_more(_versions(("v0.12.3", self.A40), ("v0.4.0", self.B40)), self.A40,
                         f", sha256sums_sha256: {h1}, wheel_sha256: {h2}"), self.B40, f", sha256sums_sha256: {h2}")
        self.assertIn("sha256sums_sha256", ok)
        code, out = self._run(ok)
        self.assertEqual(code, 0, out)
        bad = {
            "大文字": h2.upper(),
            "短い": "f" * 63,
            "長い": "f" * 65,
            "16 進でない": "g" * 64,
            "数として読まれる": "1" * 64,
            "null": None,
        }
        for label, value in bad.items():
            with self.subTest(value=label):
                v = "null" if value is None else value
                text = _more(_versions(("v0.12.3", self.A40)), self.A40, f", wheel_sha256: {v}")
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                self.assertIn("gdm_inspection_engine.wheel_sha256 は 64 桁の小文字の 16 進", out)
        code, out = self._run(VERSIONS_UNSELECTED.replace(
            "commit: null\ngdm_inspection:", f"commit: null\n  sha256sums_sha256: {h1}\ngdm_inspection:"))
        self.assertEqual(code, 1, out)
        self.assertIn("未選択の gdm_inspection_engine に sha256sums_sha256 は書けません", out)
        code, out = self._run(_more(_versions(("v0.12.3", self.A40)), self.A40, f", bundle_sha256: {h1}"))
        self.assertEqual(code, 1, out)
        self.assertIn("知らない項目", out)

    def test_a_version_with_the_contract_needs_the_bundle_hash(self) -> None:
        """約束の配布物の在る版（v0.25.0 から）を選んだ外観検査の Core には sha256sums_sha256 が要る（正本の検査が製品の job に
        入れる約束の配布物を照らす錨。 #648 の決定 58-4-a）。 前の版と、 マシンビジョンの組の Core は今までどおり任意。"""
        h = "1" * 63 + "a"
        need = "は約束の配布物の在る版（v0.25.0 から）なので、 sha256sums_sha256"
        both = _versions(("v0.25.0", self.A40), ("v0.25.0", self.B40))
        for label, text, missing in (
                ("どちらにも無い", both, ("gdm_inspection_engine", "gdm_inspection")),
                ("判定側に無い", _more(both, self.A40, f", sha256sums_sha256: {h}"), ("gdm_inspection",)),
                ("撮像側に無い", _more(both, self.B40, f", sha256sums_sha256: {h}"), ("gdm_inspection_engine",)),
                ("後の版", _versions(("v1.0.0", self.A40)), ("gdm_inspection_engine",)),
                ("wheel_sha256 だけ", _more(_versions(("v0.26.0", self.A40)), self.A40, f", wheel_sha256: {h}"),
                 ("gdm_inspection_engine",)),
                ("形の版 4 の外観検査の組", both.replace("schema_version: 3\n", "schema_version: 4\ncore_set: inspection\n"),
                 ("gdm_inspection_engine", "gdm_inspection"))):
            with self.subTest(label):
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                for key in missing:
                    self.assertIn(f"versions.yaml: {key} の v", out)
                self.assertEqual(out.count(need), len(missing), out)
        for label, text in (
                ("両方に書いた", _more(_more(both, self.A40, f", sha256sums_sha256: {h}"), self.B40,
                                       f", sha256sums_sha256: {h}")),
                ("前の版", _versions(("v0.24.0", self.A40), ("v0.24.0", self.B40))),
                ("マシンビジョンの組", _mv("v1.0.0", self.A40))):
            with self.subTest(label):
                code, out = self._run(text)
                self.assertEqual(code, 0, out)
                self.assertNotIn(need, out)

    def test_the_former_forms_are_refused(self) -> None:
        """PDM→GDM の名前替えの互換の期間に受けた形（形の版 2 の前の鍵・前の Repository の名前）は、 段 6 で外した。 書けば
        止め、 前の鍵には今の鍵を知らせる（#281。 development-docs#687）。 選んだ物でも止める。"""
        chosen = _versions(("v0.12.3", self.A40), ("v0.4.0", self.B40))
        cases = {
            _v2(_versions()): ("schema_version の 2 は知らない形式です",
                               "schema 2（前の鍵 image_acquisition_pdm・pdm）は段 6 で外しました"),
            _v2(chosen): ("schema_version の 2 は知らない形式です",),
            _versions() + _IA_OLD: ("選択のほかの項目があります（image_acquisition_pdm）",
                                    "前の鍵 image_acquisition_pdm・pdm は段 6 で外しました"),
            chosen + _PDM_OLD: ("選択のほかの項目があります（pdm）",),
            _versions().replace("MirumeAI/GDM-inspection-engine", "MirumeAI/Image-Acquisition-PDM"):
                ("gdm_inspection_engine.repository は MirumeAI/GDM-inspection-engine です",),
            chosen.replace("repository: MirumeAI/GDM-inspection\n", "repository: MirumeAI/PDM\n"):
                ("gdm_inspection.repository は MirumeAI/GDM-inspection です",),
            "schema_version: 3\n" + _IA_OLD + _PDM_OLD:
                ("versions.yaml: gdm_inspection_engine の節がありません", "versions.yaml: gdm_inspection の節がありません",
                 "選択のほかの項目があります（image_acquisition_pdm, pdm）"),
        }
        for text, needles in cases.items():
            with self.subTest(text=text):
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                for needle in needles:
                    self.assertIn(needle, out)

    def test_the_version_is_read_as_written(self) -> None:
        """形の版は字のまま（一番上の行に 1 度だけ、 注釈と空白を外した字が版の数字そのもの）。 YAML が同じ数と読む別の
        書き方・2 度書き（YAML は黙って後の値を読む）・流れの形は、 写しの道具（字のまま読む）が止めるので、 記録の検査も
        受けない（#276。 古い形の 1 も同じ。 #230）。"""
        chosen = _versions(("v0.12.3", self.A40), ("v0.4.0", self.B40))
        for line in ("schema_version: 3  # 形の版\n", "schema_version: 3 # 注釈 # 2 つ\n"):
            with self.subTest(ok=line):
                code, out = self._run(chosen.replace("schema_version: 3\n", line))
                self.assertEqual(code, 0, out)
        # `:` の後の 2 つ以上の空白は、 字のままの版の照らしは通るが、 撮像側の Core の起動の土台の形で断る（#538）
        code, out = self._run(chosen.replace("schema_version: 3\n", "schema_version:   3\n"))
        self.assertEqual(code, 1, out)
        self.assertIn("versions.yaml の 1 行目: 撮像側の Core の起動の土台が読めない形です", out)
        self.assertNotIn("字のままの 3 で書きます", out)
        for written in ("0x3", "+3", "03", "3_", "!!int 3", "!!int '3'", "&v 3"):
            with self.subTest(written=written):
                code, out = self._run(chosen.replace("schema_version: 3\n", f"schema_version: {written}\n"))
                self.assertEqual(code, 1, out)
                self.assertIn("字のままの 3 で書きます", out)
                self.assertNotIn("知らない形式", out)          # YAML の読みでは版 3（字のままの照らしだけが断る）
        others = {
            "2 度書き（YAML は後の 3 を読む）": "schema_version: 4\n" + chosen,
            "同じ版の 2 度書き": chosen + "schema_version: 3\n",
            "流れの形": "{" + ", ".join(chosen.strip().split("\n")) + "}\n",
            "引用符の鍵": chosen.replace("schema_version: 3\n", '"schema_version": 3\n'),
            "? の鍵": chosen.replace("schema_version: 3\n", "? schema_version\n: 3\n"),
            ": の前の空白": chosen.replace("schema_version: 3\n", "schema_version : 3\n"),
            # `:` の前に空白を入れた行も 2 度書きに数える（YAML は後の値を読む。 #305 の Reviewer B の MINOR 3）
            ": の前の空白の行との 2 度書き": "schema_version : 4\n" + chosen,
            ": の前の空白の別の書き方との 2 度書き": chosen.replace("schema_version: 3\n", "schema_version : 0x3\n")
                + "schema_version: 3\n",
            "頭の BOM": "\ufeff" + chosen,
        }
        for label, text in others.items():
            with self.subTest(label=label):
                code, out = self._run(text)
                self.assertEqual(code, 1, (label, out))
                self.assertIn("字のままの 3 で書きます", out)
        code, out = self._run("schema_version: 0x1\npdm: {repository: MirumeAI/PDM}\n")
        self.assertEqual(code, 1, out)
        self.assertIn("字のままの 1 で書きます", out)
        self.assertNotIn("古い形", out)
        # 古い形の 1 を、 `:` の前に空白を入れた 2 度書きで通さない（YAML は後の 1 を読む。 #305 の Reviewer B の MINOR 3）
        code, out = self._run("schema_version : 3\nschema_version: 1\npdm: {repository: MirumeAI/PDM}\n")
        self.assertEqual(code, 1, out)
        self.assertIn("字のままの 1 で書きます", out)
        self.assertNotIn("古い形", out)

    def test_the_old_form_is_read_but_not_judged(self) -> None:
        code, out = self._run("schema_version: 1\npdm:\n  repository: MirumeAI/PDM\n")
        self.assertEqual(code, 0, out)
        self.assertIn("schema_version 1（古い形", out)

    def test_the_lines_are_read_as_the_copy_tools_read_them(self) -> None:
        """ファイル全体の行を、 写しの道具（dev/make_venvs.py・deploy/bundle/install_venvs.py）と同じ strict の読み方で照らす。
        YAML では文字列の中になる行を字のままの照らしが拾う形・YAML が同じ鍵と読む別の書き方・文書の区切りと指示の行・
        行の区切りになる字は、 道具が止めるので受けない（古い形の 1 も。 #306。 #305 の Reviewer A・B の Backlog）。"""
        chosen = _versions(("v0.12.3", self.A40), ("v0.4.0", self.B40))
        cases = {
            # 本物の鍵を引用符で書き、 ほかの鍵の複数行の引用符の値の中に `schema_version: 1` の行を置く（#305 の B の MINOR 1）
            "文字列の中の版の行": '"schema_version": 0x1\nnote: "a\n\nschema_version: 1\n"\npdm:\n  repository: MirumeAI/PDM\n',
            "流れの形の古い形": "schema_version: 1\npdm: {repository: MirumeAI/PDM}\n",
            "流れの形の選択": chosen.replace("gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n",
                                         "gdm_inspection: {repository: MirumeAI/GDM-inspection}\n"),
            "文書の区切り（頭）": "---\n" + chosen,
            "文書の終わり": chosen + "...\n",
            "%YAML の指示": "%YAML 1.1\n---\n" + chosen,
            "NEL": chosen.replace("tag: v0.12.3", "tag: v0.12.3\x85"),
            "U+2028": chosen + "# 注釈\u2028\n",
            "引用符の Core の鍵": chosen.replace("\ngdm_inspection:\n", '\n"gdm_inspection":\n'),
            "節の見出しの値": chosen.replace("\ngdm_inspection:\n", "\ngdm_inspection: x\n"),
            # 節のすべての行を 4 つの空白で字下げ（YAML は読む。 道具は止める）
            "4 つの空白の字下げ": chosen.replace("\n  ", "\n    "),
            "節の中の 2 度書き": chosen.replace("  tag: v0.12.3\n", "  tag: v9.9.9\n  tag: v0.12.3\n"),
            "節の 2 度書き": chosen + _node("gdm_inspection", "MirumeAI/GDM-inspection"),
            "複数行の値": chosen.replace("  tag: v0.12.3\n", "  tag: >\n    v0.12.3\n"),
            "アンカー": chosen.replace("  tag: v0.12.3\n", "  tag: &t v0.12.3\n"),
            "字下げのタブ": chosen.replace("  tag: v0.12.3", "\ttag: v0.12.3"),
        }
        for label, text in cases.items():
            with self.subTest(label=label):
                code, out = self._run(text)
                self.assertEqual(code, 1, (label, out))
                self.assertNotIn("古い形", out)
                self.assertNotIn("versions.yaml: 未選択", out)
        # 理由を名指す（ほかの照らしが同じ行を断っても、 何を直すかが分かるように）。 YAML として読めない物は、 先に YAML の
        # 読みが断る（読めないと言う）ので、 ここでは YAML では読める物だけを並べる
        named = {
            "文書の区切り（頭）": "versions.yaml の 1 行目: 文書の区切りの印（`---`・`...`）は書けません",
            "文書の終わり": "文書の区切りの印（`---`・`...`）は書けません",
            "4 つの空白の字下げ": "versions.yaml の 3 行目: 字下げは 2 つの空白で書いてください",
            "引用符の Core の鍵": "鍵は字のまま",
            "節の中の 2 度書き": "versions.yaml の gdm_inspection_engine の節に tag が 2 つあります",
            "節の 2 度書き": "versions.yaml に gdm_inspection が 2 つあります",
            "NEL": "使えない字（U+0085",
        }
        for label, needle in named.items():
            with self.subTest(named=label):
                self.assertIn(needle, self._run(cases[label])[1])
        # 注釈・空の行・値の後の注釈は受ける（道具と同じ。 引用符で閉じた値は、 道具の strict の読み方は受けるが、 形の版 3 では
        # 撮像側の Core の起動の土台の形で断る。 下の test_the_lines_are_read_as_the_launch_base_reads_them。 #538）
        ok = ("# 選択\n\n" + chosen.replace("  tag: v0.12.3\n", "  tag: v0.12.3  # 版\n")
              .replace("\ngdm_inspection:\n", "\ngdm_inspection:  # GDM\n"))
        code, out = self._run(ok)
        self.assertEqual(code, 0, out)

    def test_the_lines_are_read_as_the_launch_base_reads_them(self) -> None:
        """形の版 3 の行は、 strict の読み方に加えて、 撮像側の Core の起動の土台の行の形（`_LAUNCH_LINE`）でなければ断る。
        引用符で囲んだ値・`:` の後の 2 つ以上の空白・行の終わりの空白は、 strict の読み方と YAML は受けるが、 起動の土台は
        組を起こす前に断る（#538）。 どれも、 ほかの照らしは通る（この照らしだけが断る）形で並べる。"""
        h = "0123456789abcdef" * 4
        chosen = _more(_versions(("v0.12.3", self.A40), ("v0.4.0", self.B40)), self.A40, f", sha256sums_sha256: {h}")
        sums = f"  sha256sums_sha256: {h}\n"
        self.assertEqual(chosen.count(sums), 1)
        n = chosen.splitlines().index(sums.rstrip("\n")) + 1
        tag_n = chosen.splitlines().index("  tag: v0.12.3") + 1
        head_n = chosen.splitlines().index("gdm_inspection:") + 1
        cases = {
            "二重の引用符の hash": (chosen.replace(sums, f'  sha256sums_sha256: "{h}"\n'), n),
            "引用符の hash と注釈": (chosen.replace(sums, f"  sha256sums_sha256: '{h}'  # 束\n"), n),
            "引用符の tag": (chosen.replace("  tag: v0.12.3\n", "  tag: 'v0.12.3'\n"), tag_n),
            "`:` の後の 2 つの空白": (chosen.replace(sums, f"  sha256sums_sha256:  {h}\n"), n),
            "行の終わりの空白": (chosen.replace(sums, f"  sha256sums_sha256: {h} \n"), n),
            "見出しの行の終わりの空白": (chosen.replace("\ngdm_inspection:\n", "\ngdm_inspection: \n"), head_n),
        }
        for label, (text, line) in cases.items():
            with self.subTest(label=label):
                self.assertNotEqual(text, chosen)
                code, out = self._run(text)
                self.assertEqual(code, 1, (label, out))
                self.assertIn(f"versions.yaml の {line} 行目: 撮像側の Core の起動の土台が読めない形です", out)
                # ほかの照らしは通る形（この照らしだけが断る）
                self.assertIn("NG: 1 件", out)
        # 今の形（字のままの値・注釈・空の行・空白だけの行・字下げした注釈・見出しの行の注釈）は受ける
        ok = ("# 選択\n\n" + chosen.replace("  tag: v0.12.3\n", "  tag: v0.12.3  # 版\n  # 節の中の注釈\n   \n")
              .replace("\ngdm_inspection:\n", "\ngdm_inspection:  # GDM\n"))
        code, out = self._run(ok)
        self.assertEqual(code, 0, out)
        # 起動の土台が読まない形の版（古い形の 1・マシンビジョンの組の 4）は、 今までどおり strict の読み方だけで照らす
        for label, text in (("形の版 1", "schema_version: 1\npdm:\n  repository: 'MirumeAI/PDM'\n"),
                            ("形の版 4", _mv("v1.0.0", self.A40, f", wheel_sha256: '{h}'"))):
            with self.subTest(label=label):
                code, out = self._run(text)
                self.assertEqual(code, 0, out)
                self.assertNotIn("起動の土台", out)

    def test_bad_selections_are_rejected(self) -> None:
        h1 = "1" * 63 + "a"
        cases = {
            "schema_version: 5\n": "知らない形式",   # 4 は schema 4（#317）
            # 等しいだけの版は受けない（版 1 として選択を確かめずに通す・版 3 として読む のどちらも。 #230）
            "schema_version: true\n": "知らない形式",
            "schema_version: yes\n": "知らない形式",
            "schema_version: 1.0\n": "知らない形式",
            "schema_version: \"1\"\n": "知らない形式",
            _versions(("v0.12.3", self.A40)).replace("schema_version: 3\n", "schema_version: 3.0\n"): "知らない形式",
            _versions(("v0.12.3", self.A40)).replace("schema_version: 3\n", "schema_version: '3'\n"): "知らない形式",
            "schema_version: 3\n": "versions.yaml: gdm_inspection_engine の節がありません",
            _versions(extra="migration:\n  status: x\n"): "選択のほかの項目",
            _versions(("v0.12.3", None)): "gdm_inspection_engine.commit は 40 桁",
            _versions((None, self.A40)): "gdm_inspection_engine.tag は Product Release のタグ",
            _versions(("v0.12.3.dev0", self.A40)): "gdm_inspection_engine.tag は Product Release のタグ",
            _versions(("v0.12.3", self.A40.upper())): "commit は 40 桁",
            _versions(pdm=("v0.4.0", self.B40)): "PDM だけを選べません（PDM は撮像側のタグの gdm_inspection.lock.json に従います）",
            _versions().replace("repository: MirumeAI/GDM-inspection\n", "repository: MirumeAI/Other\n"):
                "gdm_inspection.repository は MirumeAI/GDM-inspection です",
            _versions().replace("repository: MirumeAI/GDM-inspection\n", "repository: MirumeAI/GDM-inspection-engine\n"):
                "gdm_inspection.repository は",
            _versions().replace("commit: null\ngdm_inspection:", "commit: null\n  ref: main\ngdm_inspection:"):
                "gdm_inspection_engine に知らない項目",
            _more(_versions(("v0.12.3", self.A40)), self.A40, ", wheel_sha256: x"):
                "gdm_inspection_engine.wheel_sha256 は 64 桁の小文字の 16 進",
            _versions().replace("commit: null\ngdm_inspection:", f"commit: null\n  sha256sums_sha256: {h1}\ngdm_inspection:"):
                "未選択の gdm_inspection_engine に sha256sums_sha256 は書けません",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)


_A40, _B40 = "a" * 40, "b" * 40
#: 形の違う `versions.dev.yaml`。 記録の検査と `--dev-pin` の入口の両方が、 この表で断ることを確かめる（#166）。
BAD_DEV_PINS = {
    "知らない Core": f"schema_version: 1\nother: {_A40}\n",
    "Core と一緒の知らない項目": f"schema_version: 1\ngdm_inspection: {_B40}\nmachine: M01\n",
    "Branch の名前": "schema_version: 1\ngdm_inspection: main\n",
    "短い commit": "schema_version: 1\ngdm_inspection: abc1234\n",
    "大文字": f"schema_version: 1\ngdm_inspection: {'A' * 40}\n",
    "null": "schema_version: 1\ngdm_inspection: null\n",
    "タグ": "schema_version: 1\ntag: v1.0.0\n",
    "Core が無い": "schema_version: 1\n",
    "schema が無い": f"gdm_inspection: {_B40}\n",
    "知らない schema": f"schema_version: 2\ngdm_inspection: {_B40}\n",
    # 等しいだけの版は受けない（#230）
    "schema が真偽": f"schema_version: true\ngdm_inspection: {_B40}\n",
    "schema が yes": f"schema_version: yes\ngdm_inspection: {_B40}\n",
    "schema が小数": f"schema_version: 1.0\ngdm_inspection: {_B40}\n",
    "schema が文字": f"schema_version: \"1\"\ngdm_inspection: {_B40}\n",
    # YAML が 1 と読む別の書き方と 2 度書きは、 開発の venv の道具（字のまま読む）が止めるので受けない（#276。 前は受けた。 #230）
    "版の 16 進の書き方": f"schema_version: 0x1\ngdm_inspection: {_B40}\n",
    "版の符号つきの書き方": f"schema_version: +1\ngdm_inspection: {_B40}\n",
    "版の型の印つきの書き方": f"schema_version: !!int 1\ngdm_inspection: {_B40}\n",
    "版の 2 度書き": f"schema_version: 2\ngdm_inspection: {_B40}\nschema_version: 1\n",
    "版の鍵の後の空白": f"schema_version : 1\ngdm_inspection: {_B40}\n",
    "版の鍵の後の空白の行との 2 度書き": f"schema_version : 2\ngdm_inspection: {_B40}\nschema_version: 1\n",
    "空": "",
    "list": "[]\n",
    "読めない YAML": "schema_version: 1\ngdm_inspection: [\n",
    "数だけの commit": "schema_version: 1\ngdm_inspection: " + "1" * 40 + "\n",
    # 段 6 で替えた前の鍵は受けない（黙って読み飛ばすと、 起動の道具が versions.yaml の版に落ちる。 #281）
    "前の鍵（PDM）": f"schema_version: 1\npdm: {_B40}\n",
    "前の鍵（撮像側）": f"schema_version: 1\nimage_acquisition_pdm: {_A40}\n",
    "前の鍵と今の鍵": f"schema_version: 1\ngdm_inspection_engine: {_A40}\npdm: {_B40}\n",
}
#: 形どおりの `versions.dev.yaml` と、 入口が標準出力に出す行。
GOOD_DEV_PINS = {
    "両方": (f"schema_version: 1\ngdm_inspection_engine: {_A40}\ngdm_inspection: {_B40}\n",
             f"gdm_inspection_engine={_A40}\ngdm_inspection={_B40}\n"),
    "PDM だけ": (f"schema_version: 1\ngdm_inspection: {_B40}\n", f"gdm_inspection={_B40}\n"),
    "撮像側だけ・引用符・注釈": (f"# 開発の固定\nschema_version: 1\ngdm_inspection_engine: \"{_A40}\"  # 注釈\n",
                         f"gdm_inspection_engine={_A40}\n"),
    "書いた順が逆": (f"gdm_inspection: {_B40}\ngdm_inspection_engine: {_A40}\nschema_version: 1\n",
                f"gdm_inspection_engine={_A40}\ngdm_inspection={_B40}\n"),
    "版の注釈": (f"schema_version: 1  # 形の版\ngdm_inspection: {_B40}\n", f"gdm_inspection={_B40}\n"),
}


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class VersionsDevFileTest(unittest.TestCase):
    """開発中の固定の `versions.dev.yaml`（#153）。 **System Release は参照しない。**"""

    A40, B40 = "a" * 40, "b" * 40

    def _run(self, dev: "str | None", versions: str = VERSIONS_UNSELECTED) -> tuple:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "versions.yaml").write_text(versions, encoding="utf-8")
            if dev is not None:
                (Path(td) / "versions.dev.yaml").write_text(dev, encoding="utf-8")
            env = dict(os.environ, CI_ROOT=td)
            for k in CORE_ROOT_NAMES:
                env.pop(k, None)
            r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                               capture_output=True, text=True, env=env)
            return r.returncode, r.stdout + r.stderr

    def test_the_lines_are_read_as_the_dev_tool_reads_them(self) -> None:
        """versions.dev.yaml も、 開発の venv の道具と同じ strict の読み方で照らす（字下げした行・文書の区切り・行の区切りの
        字・アンカーなど。 #306）。"""
        cases = {
            # 字下げした行（YAML は入れ子の節と読む。 道具は止める）
            "字下げした行": f"schema_version: 1\ngdm_inspection: {self.B40}\nx:\n  y: z\n",
            "文書の区切り": f"---\nschema_version: 1\ngdm_inspection: {self.B40}\n",
            "%YAML の指示": f"%YAML 1.1\n---\nschema_version: 1\ngdm_inspection: {self.B40}\n",
            "U+2028": f"schema_version: 1\ngdm_inspection: {self.B40}\n# a\u2028\n",
            "アンカー": f"schema_version: 1\ngdm_inspection: &c {self.B40}\n",
        }
        for label, text in cases.items():
            with self.subTest(label=label):
                code, out = self._run(text)
                self.assertEqual(code, 1, (label, out))
        self.assertIn("versions.dev.yaml の 4 行目: 字下げした行は書けません", self._run(cases["字下げした行"])[1])
        self.assertIn("versions.dev.yaml の 1 行目: 文書の区切りの印", self._run(cases["文書の区切り"])[1])

    def test_commits_pass_and_are_told_as_not_deployable(self) -> None:
        code, out = self._run(f"schema_version: 1\ngdm_inspection_engine: {self.A40}\n"
                              f"gdm_inspection: {self.B40}\n")
        self.assertEqual(code, 0, out)
        self.assertIn("System Release と配置には使えません", out)

    def test_it_is_not_a_selection(self) -> None:
        code, out = self._run(f"schema_version: 1\ngdm_inspection: {self.B40}\n")
        self.assertEqual(code, 0, out)
        self.assertIn("versions.yaml: 未選択", out)

    def test_alone_it_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "versions.dev.yaml").write_text("schema_version: 1\ngdm_inspection: main\n",
                                                        encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(CHECKER)], capture_output=True, text=True,
                               env=dict(os.environ, CI_ROOT=td))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_bad_forms_are_refused(self) -> None:
        for label, text in BAD_DEV_PINS.items():
            code, out = self._run(text)
            self.assertEqual(code, 1, (label, out))

    def test_the_former_keys_are_refused_with_the_current_ones(self) -> None:
        """Core の鍵は versions.yaml の形の版 3 と同じ。 段 6 で替えた前の鍵は、 黙って読み飛ばさず、 今の鍵を知らせて断る
        （#281。 前は前の鍵だけを受けた。 #274）。"""
        code, out = self._run(f"schema_version: 1\nimage_acquisition_pdm: {self.A40}\npdm: {self.B40}\n")
        self.assertEqual(code, 1, out)
        self.assertIn("Core の commit のほかの項目があります（image_acquisition_pdm, pdm）。 前の鍵 image_acquisition_pdm・pdm は"
                      "段 6 で外しました（Core の鍵は gdm_inspection_engine・gdm_inspection）", out)
        code, out = self._run(f"schema_version: 1\nother: {self.A40}\n")
        self.assertEqual(code, 1, out)
        self.assertNotIn("段 6", out)

    def test_the_section_in_versions_yaml_stays_refused(self) -> None:
        code, out = self._run(None, _versions(extra=f"development:\n  gdm_inspection: {self.B40}\n"))
        self.assertEqual(code, 1, out)
        self.assertIn("選択のほかの項目", out)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class SystemReleaseRefersOnlyToVersionsTest(_Records):
    """System Release は versions.yaml だけを参照する（#153）。"""

    def test_the_dev_file_is_refused(self) -> None:
        self.new.write_text(RELEASE_NEW.replace("versions_ref: versions.yaml",
                                                "versions_ref: versions.dev.yaml"), encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("software.versions_ref は versions.yaml です", out)

    def test_versions_yaml_passes(self) -> None:
        code, out = self.run_check()
        self.assertEqual(code, 0, out)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class DevConfigIsNotReferencedTest(_Records):
    """System Release と配置の記録は、 開発の機体だけの設定（dev/・MIRUME_DEV_CONFIG）を指さない（#156）。"""

    PLACE = "example-" + "hidden-place"

    def test_references_are_refused_without_showing_the_value(self) -> None:
        cases = {
            "validation.report": (self.new, RELEASE_NEW.replace(
                "report: r.md", f"report: dev/config/image-acquisition/{self.PLACE}.json")),
            "inspection.calibration": (self.new, RELEASE_NEW.replace(
                "calibration: 良品100枚", f"calibration: ./dev/{self.PLACE}.md")),
            "target.line": (self.dep, DEPLOYMENT.replace(
                "line: line-1", f"line: /srv/{self.PLACE}/dev/config/x.json")),
            "smoke_test.checked[1]": (self.dep, DEPLOYMENT.replace(
                "PLCへ判定が返る", f"MIRUME_DEV_CONFIG={self.PLACE}")),
            "target の鍵": (self.dep, DEPLOYMENT.replace(
                "device: dev-1", f"dev/{self.PLACE}: {{x: dev/config/{self.PLACE}}}")),
            "target.<*>": (self.dep, DEPLOYMENT.replace(
                "device: dev-1", f"{self.PLACE}: /srv/x/dev/config")),
            "target.site": (self.dep, DEPLOYMENT.replace(
                "site: site-a", "site: cp -r ./dev /srv/x")),
            "validation.acceptance": (self.new, RELEASE_NEW.replace(
                "acceptance: a.md", "acceptance: ../dev/x.md")),
        }
        for needle, (path, text) in cases.items():
            with self.subTest(needle=needle):
                self.new.write_text(RELEASE_NEW, encoding="utf-8")
                self.dep.write_text(DEPLOYMENT, encoding="utf-8")
                path.write_text(text, encoding="utf-8")
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(f"{needle}", out)
                self.assertIn("開発の機体だけの設定", out)
                self.assertNotIn(self.PLACE, out)

    def test_schema_2_deployment_records_are_also_seen(self) -> None:
        (self.root / "deployment" / "M01-0001.yaml").write_text(json.dumps(
            {"schema_version": 2, "record_id": "M01-0001", "machine": "M01", "sequence": 1,
             "supersedes": None, "status": "LEGACY",
             "recorded_by": {"role": "Deployment Owner", "account": "someone"},
             "observed": {"note": "MIRUME_DEV_CONFIG"}}), encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("observed.<*> が、開発の機体だけの設定", out)

    def test_device_paths_and_similar_names_pass(self) -> None:
        self.dep.write_text(DEPLOYMENT.replace(
            "device: dev-1", "device: /dev/video0, note: my-dev/config/ devconfig mydev/x "
            "X_MIRUME_DEV_CONFIG_Y https://example.dev/config/x /srv/dev/x"), encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class VersionsSchema4Test(unittest.TestCase):
    """schema 4: 製品が使う Core の組を宣言し、 その組の節だけを書く（#317）。"""

    A40 = "a" * 40

    def _run(self, text: str, env_extra: "dict | None" = None) -> tuple:
        return VersionsYamlTest._run(self, text, env_extra)

    def test_machine_vision_unselected_and_selected(self) -> None:
        code, out = self._run(_mv())
        self.assertEqual(code, 0, out)
        self.assertIn("versions.yaml: 未選択", out)
        code, out = self._run(_mv("v1.0.0", self.A40, f", wheel_sha256: {'ab' * 32}"))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_machine_vision v1.0.0", out)
        self.assertIn("CORE_ROOT_GDM_MACHINE_VISION に渡したときだけ照らす", out)

    def test_machine_vision_engine_section(self) -> None:
        """engine の節（#351）: 無ければ未選択として読んで知らせ、 書けば Core と一緒に選べる。 engine だけは選べない。"""
        code, out = self._run(_mv("v1.0.0", self.A40))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_machine_vision_engine の節がありません（未選択として読みます", out)
        code, out = self._run(_mv("v1.0.0", self.A40, engine=(None, None)))
        self.assertEqual(code, 0, out)
        self.assertNotIn("gdm_machine_vision_engine の節がありません", out)
        code, out = self._run(_mv("v1.0.0", self.A40, engine=("v0.1.0", "b" * 40)))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_machine_vision v1.0.0・gdm_machine_vision_engine v0.1.0", out)
        self.assertIn("CORE_ROOT_GDM_MACHINE_VISION・CORE_ROOT_GDM_MACHINE_VISION_ENGINE に渡したときだけ照らす", out)
        cases = {
            _mv(engine=("v0.1.0", "b" * 40)): "gdm_machine_vision を選ばずに gdm_machine_vision_engine だけを選べません",
            _mv(engine=("v0.1.0", None)): "gdm_machine_vision_engine.commit は 40 桁の commit SHA にします",
            _mv(engine=(None, None)).replace("MirumeAI/GDM-machine-vision-engine", "MirumeAI/GDM-machine-vision"):
                "gdm_machine_vision_engine.repository は MirumeAI/GDM-machine-vision-engine です",
            _mv() + "gdm_machine_vision_engine:\n": "gdm_machine_vision_engine の節がありません",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)

    def test_the_inspection_set_reads_like_schema_3(self) -> None:
        text = _versions(("v0.12.3", self.A40), ("v0.4.0", "b" * 40)).replace(
            "schema_version: 3\n", "schema_version: 4\ncore_set: inspection\n")
        code, out = self._run(text)
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine v0.12.3・gdm_inspection v0.4.0", out)
        code, out = self._run(text.replace("\ngdm_inspection:\n", "\ngdm_inspection_x:\n"))
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_inspection の節がありません", out)

    def test_refusals(self) -> None:
        ia = _node("gdm_inspection_engine", "MirumeAI/GDM-inspection-engine")
        cases = {
            _mv(core_set="both"): "schema 4 は core_set に Core の組（inspection / machine_vision）を書きます",
            _mv().replace("core_set: machine_vision\n", ""): "schema 4 は core_set に",
            _mv(core_set="1"): "schema 4 は core_set に",
            # 流れの形は、 写しの道具と同じ strict の読み方が断る（#306）
            _mv(core_set="[machine_vision]"): "流れの形",
            _mv(extra=ia): "gdm_inspection_engine はこの Core の組の節ではありません",
            _mv().replace("gdm_machine_vision:", "gdm_machine_visio:"): "gdm_machine_vision の節がありません",
            _mv().replace("MirumeAI/GDM-machine-vision", "MirumeAI/GDM-inspection"):
                "gdm_machine_vision.repository は MirumeAI/GDM-machine-vision です",
            _mv("v1.0.0", None): "gdm_machine_vision.commit は 40 桁の commit SHA にします",
            _mv("1.0.0", self.A40): "gdm_machine_vision.tag は Product Release のタグ",
            _mv(extra_node=f", wheel_sha256: {'ab' * 32}"): "未選択の gdm_machine_vision に wheel_sha256 は書けません",
            _mv("v1.0.0", self.A40, ", lock: x"): "gdm_machine_vision に知らない項目があります（lock）",
            _versions().replace("schema_version: 3\n", "schema_version: 3\ncore_set: inspection\n"):
                "core_set は schema 4 だけに書きます",
            _mv().replace("schema_version: 4", "schema_version: 0x4"): "字のままの 4 で書きます",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self._run(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)


@unittest.skipIf(_needs_yaml() or shutil.which("git") is None, "PyYAML か git が無い")
class MachineVisionAgainstCoreCopyTest(unittest.TestCase):
    """schema 4 のマシンビジョンの組を Core の写しと照らす: タグ・commit と、 書いた hash を Core の記録と（#317）。"""

    def git(self, root: Path, *args: str) -> str:
        return VersionsAgainstCoreCopiesTest.git(self, root, *args)

    def commit(self, root: Path, name: str, body: str) -> str:
        return VersionsAgainstCoreCopiesTest.commit(self, root, name, body)

    def setUp(self) -> None:
        self.GIT_ENV = VersionsAgainstCoreCopiesTest.GIT_ENV
        self._tmp = tempfile.TemporaryDirectory()
        self.mv = Path(self._tmp.name) / "mv"
        self.mv.mkdir()
        self.git(self.mv, "init", "-q")
        self.c1 = self.commit(self.mv, "a.txt", "1\n")
        self.git(self.mv, "tag", "-a", "v1.0.0", "-m", "Product Release v1.0.0")
        rec = {"tag": "v1.0.0", "commit": self.c1, "wheel_sha256": "ab" * 32, "sha256sums_sha256": "cd" * 32}
        (self.mv / "releases").mkdir()
        self.commit(self.mv, "releases/v1.0.0.json", json.dumps(rec))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_mv(self, text: str) -> tuple:
        return VersionsYamlTest._run(self, text, {"CORE_ROOT_GDM_MACHINE_VISION": str(self.mv)})

    def test_a_matching_selection_passes(self) -> None:
        code, out = self.run_mv(_mv("v1.0.0", self.c1, f", wheel_sha256: {'ab' * 32}, sha256sums_sha256: {'cd' * 32}"))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_machine_vision v1.0.0（タグ・commit を Core の写しで照らした）", out)
        self.assertIn("gdm_machine_vision の配布物の hash（sha256sums_sha256・wheel_sha256）を Core の記録（HEAD）と照らした", out)

    def test_mismatches_are_rejected(self) -> None:
        cases = {
            _mv("v1.0.0", "f" * 40): "gdm_machine_vision.commit が v1.0.0 の指す commit と違います",
            _mv("v1.0.1", self.c1): "gdm_machine_vision の v1.0.1 が Core の写しに注釈つきの",
            _mv("v1.0.0", self.c1, f", wheel_sha256: {'ef' * 32}"):
                "gdm_machine_vision.wheel_sha256 が Core の記録 releases/v1.0.0.json の wheel_sha256 と違います",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self.run_mv(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)


@unittest.skipIf(_needs_yaml() or shutil.which("git") is None, "PyYAML か git が無い")
class VersionsAgainstCoreCopiesTest(unittest.TestCase):
    """Core の写しを渡したとき、 タグ・commit と、 PDM の行と撮像側の lock を照らす。"""

    GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def git(self, root: Path, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false",
                            "-c", "tag.gpgsign=false", *args], capture_output=True, text=True,
                           env=dict(os.environ, **self.GIT_ENV), check=True)
        return r.stdout.strip()

    def commit(self, root: Path, name: str, body: str) -> str:
        (root / name).write_text(body, encoding="utf-8")
        self.git(root, "add", name)
        self.git(root, "commit", "-q", "-m", name)
        return self.git(root, "rev-parse", "HEAD")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.pdm, self.ia = base / "pdm", base / "ia"
        for r in (self.pdm, self.ia):
            r.mkdir()
            self.git(r, "init", "-q")
        self.p1 = self.commit(self.pdm, "a.txt", "1\n")
        self.git(self.pdm, "tag", "-a", "v0.12.3", "-m", "Product Release v0.12.3")
        self.p2 = self.commit(self.pdm, "a.txt", "2\n")
        self.git(self.pdm, "tag", "-a", "v0.12.4", "-m", "Product Release v0.12.4")
        self.git(self.pdm, "tag", "v1.2.5")                      # 注釈なし
        self.i1 = self.commit(self.ia, "a.txt", "1\n")
        self.git(self.ia, "tag", "-a", "v0.1.0", "-m", "Product Release v0.1.0")  # lock 無し
        lock = ('{"schema_version": 1, "pdm": {"version": "0.12.3", "tag": "v0.12.3", '
                f'"tag_object": "{"c" * 40}", "commit": "{self.p1}", '
                '"wheel": "mirumeai_gdm_inspection-0.12.3-cp310-cp310-linux_x86_64.whl", '
                f'"wheel_sha256": "{"d" * 64}", "sha256sums_sha256": "{"e" * 64}"}}}}\n')
        self.lock = lock
        # v0.2.0 は前の名前の lock（pdm.lock.json）だけ（段 6 で読まなくした。 #281）。 v0.3.0 は今の名前の lock だけ。
        # v0.5.0 は今の名前の lock と、 違う PDM を選ぶ前の名前の lock（前の名前は読まないので、 今の名前の lock に従う）
        self.i2 = self.commit(self.ia, "pdm.lock.json", lock)
        self.git(self.ia, "tag", "-a", "v0.2.0", "-m", "Product Release v0.2.0")
        self.git(self.ia, "rm", "-q", "pdm.lock.json")
        self.i3 = self.commit(self.ia, "gdm_inspection.lock.json", lock)
        self.git(self.ia, "tag", "-a", "v0.3.0", "-m", "Product Release v0.3.0")
        self.i5 = self.commit(self.ia, "pdm.lock.json", lock.replace(self.p1, self.p2).replace('"v0.12.3"', '"v0.12.4"'))
        self.git(self.ia, "tag", "-a", "v0.5.0", "-m", "Product Release v0.5.0")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_with_cores(self, text: str, env: "dict | None" = None) -> tuple:
        return VersionsYamlTest._run(self, text, env or {"CORE_ROOT_GDM_INSPECTION_ENGINE": str(self.ia),
                                                         "CORE_ROOT_GDM_INSPECTION": str(self.pdm)})

    def test_a_matching_selection_passes(self) -> None:
        code, out = self.run_with_cores(_versions(("v0.3.0", self.i3), ("v0.12.3", self.p1)))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine v0.3.0・gdm_inspection v0.12.3（タグ・commit・lock を Core の写しで照らした）", out)
        code, out = self.run_with_cores(_versions(("v0.3.0", self.i3)))
        self.assertEqual(code, 0, out)
        # 前の名前の lock が違う PDM を選んでいても、 読まない（今の名前の lock に従う。 #281）
        code, out = self.run_with_cores(_versions(("v0.5.0", self.i5), ("v0.12.3", self.p1)))
        self.assertEqual(code, 0, out)

    def test_the_inspection_set_of_schema_4_checks_the_lock_too(self) -> None:
        """形の版 4 の外観検査の組も、 形の版 3 と同じにタグ・commit・撮像側の lock を照らす（#317）。"""
        def v4(text: str) -> str:
            return text.replace("schema_version: 3\n", "schema_version: 4\ncore_set: inspection\n")
        code, out = self.run_with_cores(v4(_versions(("v0.3.0", self.i3), ("v0.12.3", self.p1))))
        self.assertEqual(code, 0, out)
        self.assertIn("（タグ・commit・lock を Core の写しで照らした）", out)
        code, out = self.run_with_cores(v4(_versions(("v0.3.0", self.i3), ("v0.12.4", self.p2))))
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_inspection の行が撮像側の v0.3.0 の gdm_inspection.lock.json（v0.12.3）と違います", out)

    def test_mismatches_are_rejected(self) -> None:
        cases = {
            _versions(("v0.3.0", self.i1), ("v0.12.3", self.p1)):
                "gdm_inspection_engine.commit が v0.3.0 の指す commit と違います",
            _versions(("v0.3.0", self.i3), ("v0.12.4", self.p2)):
                "gdm_inspection の行が撮像側の v0.3.0 の gdm_inspection.lock.json（v0.12.3）と違います",
            _versions(("v0.5.0", self.i5), ("v0.12.4", self.p2)):
                "gdm_inspection の行が撮像側の v0.5.0 の gdm_inspection.lock.json（v0.12.3）と違います",
            _versions(("v0.3.0", self.i3), ("v1.2.5", self.p2)): "gdm_inspection の v1.2.5 が Core の写しに注釈つきの",
            _versions(("v0.1.0", self.i1), ("v0.12.3", self.p1)): "撮像側の v0.1.0 の commit に gdm_inspection.lock.json が無く",
            # 前の名前の lock（pdm.lock.json）しか無いタグは、 組合せを確かめられない（段 6 で読まなくした。 #281）
            _versions(("v0.2.0", self.i2), ("v0.12.3", self.p1)): "撮像側の v0.2.0 の commit に gdm_inspection.lock.json が無く",
            _versions(("v0.9.9", self.i3)): "注釈つきのタグとしてありません",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self.run_with_cores(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
                self.assertNotIn("照らした", out)          # 合わないときは「照らした」と言わない（#272）

    def test_a_lock_without_the_gdm_section_is_not_read(self) -> None:
        """撮像側のタグの lock に、 GDM の組合せの節（`pdm`。 lock の中の鍵の名前は Core が決める）が辞書で無ければ、 組合せを
        確かめられないので止める（#272。 #271 の Reviewer A の INFO）。"""
        forms = {"節が無い": '{"schema_version": 1}\n', "節が文字": '{"schema_version": 1, "pdm": "v0.12.3"}\n',
                 "節が null": '{"schema_version": 1, "pdm": null}\n', "一覧": '[{"pdm": {}}]\n', "JSON でない": "pdm: x\n"}
        for n, (label, body) in enumerate(forms.items()):
            with self.subTest(form=label):
                tag = f"v0.6.{n}"
                commit = self.commit(self.ia, "gdm_inspection.lock.json", body)
                self.git(self.ia, "tag", "-a", tag, "-m", f"Product Release {tag}")
                code, out = self.run_with_cores(_versions((tag, commit), ("v0.12.3", self.p1)))
                self.assertEqual(code, 1, out)
                self.assertIn(f"versions.yaml: 撮像側の {tag} の gdm_inspection.lock.json を読めません", out)
                self.assertNotIn("照らした", out)

    def test_the_gdm_section_is_read_by_the_new_and_the_former_name(self) -> None:
        """lock の GDM の節を、 新しい名前 `gdm_inspection` を先に、 無ければ前の名前 `pdm` で読む（#589。
        MirumeAI/development-docs#1226 の表 N13）。 両方あって中身が同じなら通し、 違えば止める（どちらを信じるか
        決められない）。 前の名前だけの lock は上の試験のとおり今どおり通る。"""
        section = json.loads(self.lock)["pdm"]
        other = dict(section, version="0.12.4", tag="v0.12.4", commit=self.p2)
        done = "gdm_inspection v0.12.3（タグ・commit・lock を Core の写しで照らした）"
        mixed = "の GDM の節が、 新しい名前 gdm_inspection と前の名前 pdm で違います"
        forms = {
            "新しい名前だけ": ({"gdm_inspection": section}, 0, done),
            "両方が同じ": ({"gdm_inspection": section, "pdm": section}, 0, done),
            "両方が違う": ({"gdm_inspection": section, "pdm": other}, 1, mixed),
            "両方が違う（前の名前が合う）": ({"gdm_inspection": other, "pdm": section}, 1, mixed),
            "新しい名前の節が違う版": ({"gdm_inspection": other}, 1,
                                       "gdm_inspection の行が撮像側の v0.7.4 の gdm_inspection.lock.json（v0.12.4）と違います"),
        }
        for n, (label, (sections, want, needle)) in enumerate(forms.items()):
            with self.subTest(form=label):
                tag = f"v0.7.{n}"
                body = json.dumps({"schema_version": 1, **sections}) + "\n"
                commit = self.commit(self.ia, "gdm_inspection.lock.json", body)
                self.git(self.ia, "tag", "-a", tag, "-m", f"Product Release {tag}")
                code, out = self.run_with_cores(_versions((tag, commit), ("v0.12.3", self.p1)))
                self.assertEqual(code, want, out)
                self.assertIn(needle, out)
                if want:
                    self.assertNotIn("照らした", out)

    def test_the_former_variable_names_stop(self) -> None:
        """段 6 で替えた前の変数の名前（CORE_ROOT_IMAGE_ACQUISITION_PDM・CORE_ROOT_PDM）で Core の写しを渡すと、 黙って
        照らさずに進めずに止める（今の名前と一緒に渡しても。 #281）。"""
        text = _versions(("v0.3.0", self.i3), ("v0.12.3", self.p1))
        former = {"CORE_ROOT_IMAGE_ACQUISITION_PDM": str(self.ia), "CORE_ROOT_PDM": str(self.pdm)}
        now = {"CORE_ROOT_GDM_INSPECTION_ENGINE": str(self.ia), "CORE_ROOT_GDM_INSPECTION": str(self.pdm)}
        for env, named in ((former, "CORE_ROOT_IMAGE_ACQUISITION_PDM・CORE_ROOT_PDM"),
                           ({"CORE_ROOT_PDM": str(self.pdm)}, "CORE_ROOT_PDM"),
                           ({**now, "CORE_ROOT_IMAGE_ACQUISITION_PDM": str(self.ia)}, "CORE_ROOT_IMAGE_ACQUISITION_PDM")):
            with self.subTest(env=sorted(env)):
                code, out = self.run_with_cores(text, env)
                self.assertEqual(code, 1, out)
                self.assertIn(f"Core の写しを前の名前の変数（{named}）で渡しています", out)
                self.assertNotIn("照らした", out)

    def record(self, root: Path, tag: str, commit: str, **hashes: str) -> str:
        """Core の main（この写しでは HEAD）に、 その版の記録 `releases/<tag>.json` を置く（タグの後に置く形）。"""
        (root / "releases").mkdir(exist_ok=True)
        body = json.dumps({"schema_version": 1, "tag": tag, "commit": commit, **hashes})
        return self.commit(root, f"releases/{tag}.json", body + "\n")

    def with_hashes(self, ia: "dict | None" = None, pdm: "dict | None" = None) -> str:
        """撮像側 v0.3.0・GDM v0.12.3 を選び、 Core の節に配布物の hash を書いた versions.yaml（値は引用符で囲まない。 撮像側の
        Core の起動の土台が読む形。 #538）。"""
        text = _versions(("v0.3.0", self.i3), ("v0.12.3", self.p1))
        for commit, hs in ((self.i3, ia), (self.p1, pdm)):
            if hs:
                text = _more(text, commit, "".join(f", {k}: {v}" for k, v in hs.items()))
        return text

    def test_the_hashes_are_checked_against_the_core_records(self) -> None:
        """**Core の写しを渡したとき、 versions.yaml に書いた配布物の hash を、 Core の記録 `releases/<tag>.json` の同じ
        名前の鍵と照らす。 GDM は撮像側の lock とも照らす**（#246）。 記録は写しの origin/main（無ければ HEAD）から読む。
        hash を書いていない Core には記録を求めない。"""
        ia_h = {"sha256sums_sha256": "a" * 64, "wheel_sha256": "b" * 64}
        lock_h = {"sha256sums_sha256": "e" * 64, "wheel_sha256": "d" * 64}       # setUp の lock の値
        # 記録が無い（hash を書いたときだけ求める）
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h))
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_inspection_engine に sha256sums_sha256・wheel_sha256 を書いたのに、 Core の写しの HEAD に"
                      "記録 releases/v0.3.0.json がありません", out)
        # 記録のタグか commit が選択と違う
        self.record(self.ia, "v0.3.0", self.i1, **ia_h)
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h))
        self.assertEqual(code, 1, out)
        self.assertIn("記録 releases/v0.3.0.json のタグか commit が、 gdm_inspection_engine の選択と違います", out)
        self.assertNotIn("を Core の記録", out)                      # 止めた Core は「照らした」と出さない
        # 記録のタグだけが選択と違う（commit は同じ）
        self.commit(self.ia, "releases/v0.3.0.json",
                    json.dumps({"schema_version": 1, "tag": "v0.3.1", "commit": self.i3, **ia_h}) + "\n")
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h))
        self.assertEqual(code, 1, out)
        self.assertIn("記録 releases/v0.3.0.json のタグか commit が、 gdm_inspection_engine の選択と違います", out)
        # 合う記録（GDM の記録は lock と同じ値）
        self.record(self.ia, "v0.3.0", self.i3, **ia_h)
        self.record(self.pdm, "v0.12.3", self.p1, **lock_h)
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h, pdm=lock_h))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine の配布物の hash（sha256sums_sha256・wheel_sha256）を Core の記録（HEAD）と照らした",
                      out)
        self.assertIn("gdm_inspection の配布物の hash（sha256sums_sha256・wheel_sha256）を Core の記録（HEAD）と照らした", out)
        # hash を書かない Core は照らさない（片方だけ書いても通る）
        code, out = self.run_with_cores(self.with_hashes(ia={"wheel_sha256": "b" * 64}))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine の配布物の hash（wheel_sha256）を Core の記録（HEAD）と照らした", out)
        self.assertNotIn("gdm_inspection の配布物の hash", out)
        # 記録と違う hash
        cases = {
            self.with_hashes(ia={**ia_h, "wheel_sha256": "c" * 64}):
                "gdm_inspection_engine.wheel_sha256 が Core の記録 releases/v0.3.0.json の wheel_sha256 と違います",
            self.with_hashes(pdm={**lock_h, "sha256sums_sha256": "f" * 64}):
                "gdm_inspection.sha256sums_sha256 が Core の記録 releases/v0.12.3.json の sha256sums_sha256 と違います",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                code, out = self.run_with_cores(text)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
                self.assertNotIn("を Core の記録（", out)
        # GDM の記録が lock と違う値でも、 lock と違う hash は止める（組合せの正本は撮像側の lock）
        self.record(self.pdm, "v0.12.3", self.p1, **{**lock_h, "wheel_sha256": "f" * 64})
        code, out = self.run_with_cores(self.with_hashes(pdm={**lock_h, "wheel_sha256": "f" * 64}))
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_inspection.wheel_sha256 が撮像側の v0.3.0 の gdm_inspection.lock.json の wheel_sha256 と違います",
                      out)
        self.assertNotIn("Core の記録 releases/v0.12.3.json の wheel_sha256 と違います", out)
        self.assertNotIn("gdm_inspection の配布物の hash", out)          # lock と違えば「照らした」と出さない
        # 写しに origin/main があれば、 HEAD でなく origin/main の記録を読む（記録を置く前の commit を指すと、 無い）
        self.git(self.ia, "update-ref", "refs/remotes/origin/main", self.i5)
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h))
        self.assertEqual(code, 1, out)
        self.assertIn("Core の写しの refs/remotes/origin/main に記録 releases/v0.3.0.json がありません", out)
        self.git(self.ia, "update-ref", "refs/remotes/origin/main", "HEAD")
        code, out = self.run_with_cores(self.with_hashes(ia=ia_h))
        self.assertEqual(code, 0, out)
        self.assertIn("gdm_inspection_engine の配布物の hash（sha256sums_sha256・wheel_sha256）を Core の記録"
                      "（refs/remotes/origin/main）と照らした", out)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class DeploymentV2AndVerificationTest(unittest.TestCase):
    """配置の記録 schema 2 と検証の記録（P1-05）。 正しい組を置いて、 1 か所ずつ崩す。

    **今の状態は機体ごとに通し番号が一番大きい記録。** 抜け・枝分かれ・指す先の無い記録・
    項目と全体の結果の食い違いを、 書いた瞬間に止める。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for d in ("release", "deployment", "validation"):
            (self.root / d).mkdir()
        (self.root / "release" / "PJ999-R2026.10.1.yaml").write_text(RELEASE_NEW, encoding="utf-8")
        self.legacy = {"schema_version": 2, "record_id": "M01-0001", "machine": "M01", "sequence": 1,
                       "supersedes": None, "status": "LEGACY",
                       "recorded_by": {"role": "Deployment Owner", "account": "someone"},
                       "observed": {"working_copies": [{"repository": "core", "commit": "f" * 40, "modified": False}]}}
        self.active = {"schema_version": 2, "record_id": "M01-0002", "machine": "M01", "sequence": 2,
                       "supersedes": "M01-0001", "status": "ACTIVE",
                       "recorded_by": {"role": "Deployment Owner", "account": "someone"},
                       "deployed_release": "PJ999-R2026.10.1", "rollback_to": "M01-0001",
                       "config_commit": "a" * 40,
                       "artifacts": [{"name": "pdm", "version": "0.4.0", "sha256": "b" * 64}],
                       "model_sha256": "c" * 64}
        self.vr = {"schema_version": 1, "verification_id": "VR-PJ999-2026-001", "scope": "deployment",
                   "target": {"deployment": "M01-0002"}, "machine": "M01",
                   "protocol": {"id": "SMOKE", "version": 1}, "environment": "real-machine",
                   "date": "2026-10-20", "verifier": {"role": "Deployment Owner", "account": "someone"},
                   "result": "PASS", "cases": [{"id": "C1", "result": "PASS"}], "evidence": [],
                   "supersedes": None}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def put(self, folder: str, name: str, data: dict) -> None:
        # JSON は YAML として読める
        (self.root / folder / f"{name}.yaml").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def run_with(self, deployments=None, verifications=None) -> tuple:
        for d in (deployments if deployments is not None else [self.legacy, self.active]):
            self.put("deployment", d.get("_file", d.get("record_id")), {k: v for k, v in d.items() if k != "_file"})
        for v in (verifications if verifications is not None else [self.vr]):
            self.put("validation", v.get("_file", v.get("verification_id")), {k: x for k, x in v.items() if k != "_file"})
        env = dict(os.environ, CI_ROOT=str(self.root))
        r = subprocess.run([sys.executable, "-B", str(CHECKER)], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_a_correct_set_passes_and_says_the_current_state(self) -> None:
        code, out = self.run_with()
        self.assertEqual(code, 0, out)
        self.assertIn("機体 1 台・今の状態 LEGACY 0・ACTIVE 1・RETIRED 0", out)
        self.assertIn("対象 × 手順 1 組・VERIFIED 1・FAILED 0・NOT VERIFIED 0", out)

    def test_bad_deployment_records_are_rejected(self) -> None:
        cases = {
            "通し番号に抜け": [self.legacy, self.active, dict(self.legacy, record_id="M02-0002", machine="M02", sequence=2, supersedes="M02-0001")],
            "record_id は M01-0002": [self.legacy, dict(self.active, record_id="M01-0007", _file="M01-0002")],
            "ファイル名は record_id と同じ": [self.legacy, dict(self.active, _file="m01-second")],
            "supersedes は M01-0001": [self.legacy, dict(self.active, supersedes=None)],
            "status は": [self.legacy, dict(self.active, status="RUNNING")],
            "LEGACY の記録には observed": [dict(self.legacy, observed={}), self.active],
            "deployed_release が release/ にありません": [self.legacy, dict(self.active, deployed_release="PJ999-R2099.01.1")],
            "rollback_to は同じ機体の前の記録": [self.legacy, dict(self.active, rollback_to="M01-0002")],
            "config_commit は 40 桁": [self.legacy, dict(self.active, config_commit="abc")],
            "artifacts は name・version・sha256": [self.legacy, dict(self.active, artifacts=[{"name": "pdm", "version": "0.4.0"}])],
            "model_sha256 は 64 桁": [self.legacy, dict(self.active, model_sha256="c" * 63)],
            "smoke_test は書きません": [self.legacy, dict(self.active, smoke_test={"result": "PASS"})],
            "machine は中立の機体の記号": [dict(self.legacy, machine="line-1", record_id="line-1-0001", _file="line-1-0001")],
            "recorded_by に role と account": [dict(self.legacy, recorded_by={"role": "x"}), self.active],
            "rolled_back_from は同じ機体の前の記録": [self.legacy, dict(self.active, rolled_back_from="M09-0001")],
            # 等しいだけの版 2 は schema 2 として読まない（#230）
            "schema_version の 2.0 は知らない形式": [self.legacy, dict(self.active, schema_version=2.0)],
        }
        for needle, deps in cases.items():
            with self.subTest(needle=needle):
                for f in (self.root / "deployment").glob("*.yaml"):
                    f.unlink()
                code, out = self.run_with(deployments=deps, verifications=[])
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)

    def test_bad_verification_records_are_rejected(self) -> None:
        second = dict(self.vr, verification_id="VR-PJ999-2026-002", supersedes="VR-PJ999-2026-001")
        cases = {
            "result が項目の結果と合いません（項目からは FAIL）": [dict(self.vr, cases=[{"id": "C1", "result": "PASS"}, {"id": "C2", "result": "FAIL"}])],
            "target.deployment が deployment/ の schema 2 の記録にありません": [dict(self.vr, target={"deployment": "M01-0009"})],
            "machine が配置の記録の機体と違います": [dict(self.vr, machine="M02")],
            "置き換える記録が 2 つ": [self.vr, second, dict(second, verification_id="VR-PJ999-2026-003")],
            "置き換えられていない記録が 2 つ": [self.vr, dict(self.vr, verification_id="VR-PJ999-2026-002")],
            "前の番号の検証の記録": [dict(self.vr, supersedes="VR-PJ999-2026-002"), dict(second, supersedes=None)],
            "evidence は type: file": [dict(self.vr, evidence=[{"type": "file", "path": "../outside.txt"}])],
            "verification_id は VR-": [dict(self.vr, verification_id="VR-1", _file="VR-1")],
            "ファイル名は verification_id と同じ": [dict(self.vr, _file="vr-first")],
            "verifier に role と account": [dict(self.vr, verifier={"account": "someone"})],
            "protocol に id と version": [dict(self.vr, protocol={"id": "SMOKE"})],
            "date は YYYY-MM-DD": [dict(self.vr, date="20 Oct")],
            "schema_version は 1 にします": [dict(self.vr, schema_version=True)],
        }
        for needle, vrs in cases.items():
            with self.subTest(needle=needle):
                for f in (self.root / "validation").glob("*.yaml"):
                    f.unlink()
                code, out = self.run_with(verifications=vrs)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)

    def test_the_newest_record_decides_the_state(self) -> None:
        (self.root / "validation" / "evidence.txt").write_text("ok\n", encoding="utf-8")
        failed = dict(self.vr, verification_id="VR-PJ999-2026-002", supersedes="VR-PJ999-2026-001", result="FAIL",
                      cases=[{"id": "C1", "result": "FAIL"}], evidence=[{"type": "file", "path": "validation/evidence.txt"},
                                                                       {"type": "storage", "id": "DS-1", "sha256": "d" * 64}])
        partial = dict(self.vr, verification_id="VR-PJ999-2026-003", protocol={"id": "FULL", "version": "2"},
                       result="PARTIAL", cases=[{"id": "C1", "result": "PASS"}, {"id": "C2", "result": "PARTIAL"}])
        code, out = self.run_with(verifications=[self.vr, failed, partial])
        self.assertEqual(code, 0, out)
        self.assertIn("対象 × 手順 2 組・VERIFIED 0・FAILED 1・NOT VERIFIED 1", out)


#: 新しい形の照らし（#173）の値。 出力に出ないことを確かめる名前を含む。
CC1, CC2 = "1a" * 20, "2b" * 20
WHEEL = "e" * 64
PRODUCT = "SECRETPRODUCT"
DRIFT_KEY = "judge.secretkey"


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class NewFormProductAndDriftTest(unittest.TestCase):
    """新しい形（根に recipes/case.yaml がある）の System Release の製品のパッケージと、 配置の記録のずれ（#173）。

    **ずれを残したまま、 次の System Release を作らない。** 照らすのは、 基準の commit に無かった（この
    Pull Request で足した）System Release だけで、 足した後の配置の記録は止めない。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for d in ("release", "deployment", "recipes"):
            (self.root / d).mkdir()
        (self.root / "recipes" / "case.yaml").write_text("schema_version: 1\n", encoding="utf-8")
        (self.root / "recipes" / "products").mkdir()
        (self.root / "recipes" / "products" / f"{PRODUCT}.yaml").write_text("product: x\n", encoding="utf-8")
        # RELEASE_NEW と同じ中身（JSON で書くので、 YAML として読める）
        base = {"schema_version": 1, "release_id": "PJ999-R2026.10.1",
                "software": {"versions_ref": "versions.yaml", "versions_commit": "abc1234"},
                "inspection": {"version": "PJ999-M2026.10.1", "model_sha256": "c" * 64, "model_files": 156,
                               "model_bytes": 5400000000, "config_commit": "abc1234", "calibration": "良品100枚"},
                "dataset": {"training": {"id": "DS-PJ999-v3", "files": 1200, "bytes": 2100000000,
                                         "manifest_sha256": "a" * 64},
                            "evaluation": {"id": "DS-PJ999-eval-v2", "files": 300, "bytes": 500000000,
                                           "manifest_sha256": "b" * 64}},
                "runtime": {"os": "Ubuntu 22.04", "python": "3.10"}, "hardware": {"cameras": 5},
                "validation": {"report": "r.md", "acceptance": "a.md", "smoke_test": "確認済"}}
        self.r1 = dict(base, inspection=dict(base["inspection"], config_commit=CC1),
                       product_package={"name": "customer-product", "version": "0.1.0", "wheel_sha256": WHEEL})
        self.r2 = dict(self.r1, release_id="PJ999-R2026.11.1",
                       inspection=dict(base["inspection"], config_commit=CC2),
                       product_package={"name": "customer-product", "version": "0.2.0", "wheel_sha256": "f" * 64})
        self.legacy = {"schema_version": 2, "record_id": "M01-0001", "machine": "M01", "sequence": 1,
                       "supersedes": None, "status": "LEGACY",
                       "recorded_by": {"role": "Deployment Owner", "account": "someone"},
                       "observed": {"working_copies": [{"repository": "core", "commit": "f" * 40, "modified": False}]}}
        self.active = {"schema_version": 2, "record_id": "M01-0002", "machine": "M01", "sequence": 2,
                       "supersedes": "M01-0001", "status": "ACTIVE",
                       "recorded_by": {"role": "Deployment Owner", "account": "someone"},
                       "deployed_release": "PJ999-R2026.10.1", "rollback_to": "M01-0001",
                       "config_commit": CC1,
                       "artifacts": [{"name": "pdm", "version": "0.4.0", "sha256": "b" * 64},
                                     {"name": "Customer_Product", "version": "0.1.0", "sha256": WHEEL}],
                       "model_sha256": "c" * 64,
                       "recipe_drift": {"compared_commit": CC1, "products": {}}}
        # 同じ System Release のまま、 次のレシピの commit と比べた記録（ずれの確かめ）
        self.check = dict(self.active, record_id="M01-0003", sequence=3, supersedes="M01-0002",
                          recipe_drift={"compared_commit": CC2, "products": {}})

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, releases, deployments) -> None:
        for folder in ("release", "deployment"):
            for f in (self.root / folder).glob("*.yaml"):
                f.unlink()
        for r in releases:
            (self.root / "release" / f"{r['release_id']}.yaml").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        for d in deployments:
            (self.root / "deployment" / f"{d['record_id']}.yaml").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def run_check(self, *args: str) -> tuple:
        env = dict(os.environ, CI_ROOT=str(self.root))
        r = subprocess.run([sys.executable, "-B", str(CHECKER), *args], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def git(self, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True,
                           env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid"))
        return r.stdout.strip()

    def base_with(self, releases, deployments) -> str:
        """基準の commit（この記録を置いた木）を作り、 その commit を返す。"""
        self.write(releases, deployments)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        return self.git("rev-parse", "HEAD")

    def test_a_correct_set_passes_and_says_what_it_did_not_check(self) -> None:
        self.write([self.r1], [self.legacy, self.active, self.check])
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("基準と比べる照らし（足した・書き換えた System Release・配置の記録の書き換え）: "
                      "していません（--base-ref がありません）", out)
        self.assertIn("ずれ（recipe_drift）: 一番新しい記録にずれが残る機体 0 台", out)

    def test_bad_product_packages_are_rejected_without_the_values(self) -> None:
        pkg = self.r1["product_package"]
        cases = {
            "product_package は name・version・wheel_sha256 を持つ形": dict(self.r1, product_package="customer-product"),
            "product_package に決まりの外の鍵": dict(self.r1, product_package=dict(pkg, extra="x")),
            "product_package.name は配布の名前": dict(self.r1, product_package=dict(pkg, name="-bad name")),
            "product_package.version は版を引用符で囲んだ文字": dict(self.r1, product_package=dict(pkg, version=1.1)),
            "product_package.wheel_sha256 は wheel の 64 桁": dict(self.r1, product_package=dict(pkg, wheel_sha256="E" * 64)),
            "inspection.config_commit は、レシピと機体の設定の 40 桁": dict(self.r1, inspection=dict(self.r1["inspection"], config_commit="abc1234")),
        }
        for needle, rel in cases.items():
            with self.subTest(needle=needle):
                self.write([rel], [self.legacy])
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
                self.assertNotIn("customer-product", out)

    def test_the_old_form_does_not_take_a_product_package(self) -> None:
        (self.root / "recipes" / "case.yaml").unlink()
        self.write([self.r1], [self.legacy])
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("product_package は、新しい形（recipes/case.yaml がある Repository）の System Release にだけ", out)

    def test_bad_drift_records_are_rejected_without_names_or_values(self) -> None:
        old_form_release = dict(self.r1, release_id="PJ999-R2026.09.2")
        del old_form_release["product_package"]
        on_old = dict(self.active, deployed_release="PJ999-R2026.09.2",
                      artifacts=[{"name": "pdm", "version": "0.4.0", "sha256": "b" * 64}])
        drift = lambda **kw: dict(self.active, recipe_drift=dict(self.active["recipe_drift"], **kw))  # noqa: E731
        cases = {
            "配った記録には recipe_drift を書きます": [self.legacy, {k: v for k, v in self.active.items() if k != "recipe_drift"}],
            "recipe_drift は、製品のパッケージのある System Release を配った ACTIVE の記録にだけ":
                [dict(self.legacy, recipe_drift={"compared_commit": CC1, "products": {}}), self.active],
            "ACTIVE の記録にだけ書きます": [self.legacy, dict(on_old, recipe_drift={"compared_commit": CC1, "products": {}})],
            "recipe_drift は compared_commit・products だけを持つ形": [self.legacy, drift(note="x")],
            "recipe_drift.compared_commit は、比べたレシピの 40 桁": [self.legacy, drift(compared_commit="abc")],
            "recipe_drift.products は、ずれた製品ごとの鍵の名前の対応": [self.legacy, drift(products=[DRIFT_KEY])],
            "ずれの無い製品は書かない": [self.legacy, drift(products={PRODUCT: []})],
            "値は書かない）の重ならない並び": [self.legacy, drift(products={PRODUCT: [DRIFT_KEY + "=0.5"]})],
            "値は書かない": [self.legacy, drift(products={PRODUCT: ["0.5"]})],
            "重ならない並び": [self.legacy, drift(products={PRODUCT: [DRIFT_KEY, DRIFT_KEY]})],
            "製品の名前が、ファイルの名前にできる形ではありません": [self.legacy, drift(products={"a/" + PRODUCT: [DRIFT_KEY]})],
            "artifacts に、配った System Release の製品のパッケージの wheel":
                [self.legacy, dict(self.active, artifacts=[{"name": "customer-product", "version": "0.1.1", "sha256": WHEEL}])],
        }
        for needle, deps in cases.items():
            with self.subTest(needle=needle):
                self.write([self.r1, old_form_release], deps)
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
                self.assertNotIn(PRODUCT, out)
                self.assertNotIn("secretkey", out)

    def test_drift_is_told_by_machine_without_names(self) -> None:
        self.write([self.r1], [self.legacy, dict(self.active, recipe_drift={"compared_commit": CC1,
                                                                            "products": {PRODUCT: [DRIFT_KEY, "capture.exposure_us", "extract.roi[0]"]}})])
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("一番新しい記録にずれが残る機体 1 台（M01）", out)
        self.assertNotIn(PRODUCT, out)
        self.assertNotIn("secretkey", out)

    def test_a_drift_check_keeps_the_deployed_state(self) -> None:
        cases = {
            "rollback_to を前の": dict(self.check, rollback_to="M01-0002"),
            "artifacts を前の": dict(self.check, artifacts=self.active["artifacts"] + [{"name": "x", "version": "1", "sha256": "d" * 64}]),
            "config_commit を前の": dict(self.check, config_commit=CC2),
            "model_sha256 を前の": dict(self.check, model_sha256="d" * 64),
        }
        for needle, chk in cases.items():
            with self.subTest(needle=needle):
                self.write([self.r1], [self.legacy, self.active, chk])
                code, out = self.run_check()
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
                self.assertIn("ずれの確かめ", out)

    def test_a_rollback_goes_to_another_release(self) -> None:
        """戻した記録は、 戻す前と違う System Release を配る（同じ System Release への「戻し」で、 確かめの照らしを逃れない）。"""
        deploy_r2 = dict(self.active, record_id="M01-0003", sequence=3, supersedes="M01-0002",
                         deployed_release="PJ999-R2026.11.1", rollback_to="M01-0002", config_commit=CC2,
                         artifacts=[{"name": "customer-product", "version": "0.2.0", "sha256": "f" * 64}],
                         recipe_drift={"compared_commit": CC2, "products": {}})
        back = dict(self.active, record_id="M01-0004", sequence=4, supersedes="M01-0003",
                    rolled_back_from="M01-0003", rollback_to="M01-0001")
        self.write([self.r1, self.r2], [self.legacy, self.active, deploy_r2, back])
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        same = dict(self.check, rolled_back_from="M01-0002", rollback_to="M01-0002", config_commit=CC2)
        self.write([self.r1], [self.legacy, self.active, same])
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("戻した記録（rolled_back_from）は、戻す前の記録と違う System Release を配ります", out)

    def test_a_release_added_while_a_machine_drifts_is_refused(self) -> None:
        cases = {
            "前の commit と比べた記録だけ": [self.legacy, self.active],
            "ずれが残る": [self.legacy, self.active,
                         dict(self.check, recipe_drift={"compared_commit": CC2, "products": {PRODUCT: [DRIFT_KEY]}})],
            "別の commit と比べた": [self.legacy, self.active, dict(self.check, recipe_drift={"compared_commit": "3c" * 20, "products": {}})],
        }
        for label, deps in cases.items():
            with self.subTest(label=label):
                base = self.base_with([self.r1], deps)
                self.write([self.r1, self.r2], deps)
                code, out = self.run_check("--base-ref", base)
                self.assertEqual(code, 1, out)
                self.assertIn("PJ999-R2026.11.1.yaml: 機体 M01 の一番新しい配置の記録（M01-", out)
                self.assertIn("ずれの無い記録ではありません", out)
                self.assertNotIn(PRODUCT, out)
        # ずれの確かめ（次のレシピの commit と比べて、 ずれ無し）が前の Pull Request で入っていれば通る
        base = self.base_with([self.r1], [self.legacy, self.active, self.check])
        self.write([self.r1, self.r2], [self.legacy, self.active, self.check])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 1 件", out)

    def test_the_drift_check_comes_before_the_release(self) -> None:
        """ずれの確かめの記録は、 System Release を足す Pull Request より前に入れる（配置の記録の Pull Request で人が確かめる）。"""
        base = self.base_with([self.r1], [self.legacy, self.active])
        self.write([self.r1, self.r2], [self.legacy, self.active, self.check])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.11.1.yaml: 機体 M01 の一番新しい配置の記録（M01-0003）が、この Pull Request で足した記録です", out)
        self.assertIn("M01-0003.yaml: System Release を足す・書き換える Pull Request に足せる配置の記録は", out)

    def test_an_added_release_needs_a_product_package(self) -> None:
        base = self.base_with([self.r1], [self.legacy, self.active, self.check])
        bare = {k: v for k, v in self.r2.items() if k != "product_package"}
        self.write([self.r1, bare], [self.legacy, self.active, self.check])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.11.1.yaml: 新しい形で足す・書き換える System Release には product_package", out)

    def test_only_added_releases_are_checked(self) -> None:
        # 基準にあった System Release は照らさない（足した後に書いた、 ずれの残る記録を止めない）
        drifted = dict(self.check, recipe_drift={"compared_commit": CC2, "products": {PRODUCT: [DRIFT_KEY]}})
        base = self.base_with([self.r1, self.r2], [self.legacy, self.active])
        self.write([self.r1, self.r2], [self.legacy, self.active, drifted])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 0 件", out)
        # 前の形の System Release を配った機体と、 LEGACY の機体は照らさない（移すときに人が照らす）
        old_form_release = {k: v for k, v in dict(self.r1, release_id="PJ999-R2026.09.2").items() if k != "product_package"}
        on_old = dict(self.active, deployed_release="PJ999-R2026.09.2",
                      artifacts=[{"name": "pdm", "version": "0.4.0", "sha256": "b" * 64}])
        del on_old["recipe_drift"]
        m02 = dict(self.legacy, record_id="M02-0001", machine="M02")
        base = self.base_with([old_form_release, self.r1], [self.legacy, on_old, m02])
        self.write([old_form_release, self.r1, self.r2], [self.legacy, on_old, m02])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 1 件", out)

    def test_a_rewritten_release_is_checked_like_an_added_one(self) -> None:
        """まだ配っていない System Release を作り直しても、 製品のパッケージかレシピの commit を変えれば照らす。"""
        base = self.base_with([self.r1, self.r2], [self.legacy, self.active])
        cases = {
            "レシピの commit を変えた": (dict(self.r2, inspection=dict(self.r2["inspection"], config_commit="3c" * 20)),
                                    "PJ999-R2026.11.1.yaml: 機体 M01 の一番新しい配置の記録（M01-0002）"),
            "製品のパッケージを変えた": (dict(self.r2, product_package=dict(self.r2["product_package"], version="0.2.1")),
                                    "PJ999-R2026.11.1.yaml: 機体 M01 の一番新しい配置の記録（M01-0002）"),
            "製品のパッケージを消した": ({k: v for k, v in self.r2.items() if k != "product_package"},
                                    "新しい形で足す・書き換える System Release には product_package"),
            "配置に使った System Release を変えた": (dict(self.r1, inspection=dict(self.r1["inspection"], config_commit="3c" * 20)),
                                             "PJ999-R2026.10.1.yaml: 配置に使った System Release の product_package・inspection.config_commit は変えません"),
        }
        for label, (rel, needle) in cases.items():
            with self.subTest(label=label):
                rels = [rel, self.r2] if rel["release_id"] == self.r1["release_id"] else [self.r1, rel]
                self.write(rels, [self.legacy, self.active])
                code, out = self.run_check("--base-ref", base)
                self.assertEqual(code, 1, out)
                self.assertIn(needle, out)
        # ずれの照らしが頼らない欄だけを直したときは、 照らさない
        self.write([self.r1, dict(self.r2, hardware={"cameras": 6})], [self.legacy, self.active])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 0 件", out)
        # 名前を変えた System Release は、 足した物として照らす
        moved = dict(self.r2, release_id="PJ999-R2026.11.2")
        self.write([self.r1, moved], [self.legacy, self.active])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.11.2.yaml: 機体 M01 の一番新しい配置の記録（M01-0002）", out)

    def test_deployment_records_are_only_added(self) -> None:
        """新しい形では、 基準にあった配置の記録を書き換えない・消さない（ずれの記録を書き換えて逃れない）。"""
        drifted = dict(self.check, recipe_drift={"compared_commit": CC2, "products": {PRODUCT: [DRIFT_KEY]}})
        base = self.base_with([self.r1], [self.legacy, self.active, drifted])
        for label, deps in {"書き換えた": [self.legacy, self.active, self.check], "消した": [self.legacy, self.active]}.items():
            with self.subTest(label=label):
                self.write([self.r1], deps)
                code, out = self.run_check("--base-ref", base)
                self.assertEqual(code, 1, out)
                self.assertIn("deployment/M01-0003.yaml: 配置の記録は足すだけです", out)
        # 足すのはよい
        nxt = dict(self.check, record_id="M01-0004", sequence=4, supersedes="M01-0003")
        self.write([self.r1], [self.legacy, self.active, drifted, nxt])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        # 前の形は変えない（書き換えを照らさない）
        (self.root / "recipes" / "case.yaml").unlink()
        old = {k: v for k, v in self.r1.items() if k != "product_package"}
        on_old = {k: v for k, v in dict(self.active, artifacts=[{"name": "pdm", "version": "0.4.0", "sha256": "b" * 64}]).items()
                  if k != "recipe_drift"}
        base = self.base_with([old], [self.legacy, on_old])
        self.write([old], [self.legacy, dict(on_old, model_sha256="d" * 64)])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)

    def test_product_names_of_added_records_are_the_cases(self) -> None:
        """足した記録のずれの製品の名前は、 この案件のレシピ（recipes/products/）の製品。 名前は出さない。"""
        base = self.base_with([self.r1], [self.legacy, self.active])
        other = dict(self.check, recipe_drift={"compared_commit": CC2, "products": {"OTHERPRODUCT": [DRIFT_KEY]}})
        self.write([self.r1], [self.legacy, self.active, other])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("M01-0003.yaml: recipe_drift.products に、この案件のレシピ（recipes/products/）に無い製品の名前", out)
        self.assertNotIn("OTHERPRODUCT", out)
        # 基準にあった記録は照らさない（後でレシピから外した製品の、 前の記録を止めない）
        mine = dict(self.check, recipe_drift={"compared_commit": CC2, "products": {PRODUCT: [DRIFT_KEY]}})
        base = self.base_with([self.r1], [self.legacy, self.active, mine])
        (self.root / "recipes" / "products" / f"{PRODUCT}.yaml").unlink()
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)

    def test_delivered_documents_can_be_added_to_a_deployed_release(self) -> None:
        """渡した納品書類の節（#502）は、 書き換えた System Release に入らない（配った後に渡した文書も書ける）。"""
        base = self.base_with([self.r1], [self.legacy, self.active])
        docs = [{"name": f"{DOC_MARK}仕様書", "version": 1, "zip_sha256": "d" * 64}]
        self.write([dict(self.r1, delivered_documents=docs)], [self.legacy, self.active])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 0 件", out)
        self.assertNotIn(DOC_MARK, out)
        # 新しい形でも、 形の違う節は断る
        self.write([dict(self.r1, delivered_documents=[dict(docs[0], storage=f"{DOC_MARK}/x")])], [self.legacy, self.active])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.10.1.yaml: delivered_documents[0] に決まりの外の鍵があります", out)
        self.assertNotIn(DOC_MARK, out)

    def test_the_exception_deployment_records_its_own_release_in_the_same_pull_request(self) -> None:
        """例外の配置の手順 4: 配った System Release そのものの記録は、 System Release と同じ Pull Request で入れてよい。"""
        # 1 台目: 足す System Release を配った記録だけ
        base = self.base_with([], [self.legacy])
        self.write([self.r1], [self.legacy, self.active])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 1 件", out)
        # 2 台目: ほかの機体のずれの確かめは前の Pull Request で入れておく
        m02_legacy = dict(self.legacy, record_id="M02-0001", machine="M02")
        m02_r2 = dict(self.active, record_id="M02-0002", machine="M02", supersedes="M02-0001", rollback_to="M02-0001",
                      deployed_release="PJ999-R2026.11.1", config_commit=CC2,
                      artifacts=[{"name": "customer-product", "version": "0.2.0", "sha256": "f" * 64}],
                      recipe_drift={"compared_commit": CC2, "products": {}})
        base = self.base_with([self.r1], [self.legacy, self.active, self.check, m02_legacy])
        self.write([self.r1, self.r2], [self.legacy, self.active, self.check, m02_legacy, m02_r2])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        base = self.base_with([self.r1], [self.legacy, self.active, m02_legacy])
        self.write([self.r1, self.r2], [self.legacy, self.active, m02_legacy, m02_r2])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.11.1.yaml: 機体 M01 の一番新しい配置の記録（M01-0002）", out)
        self.assertNotIn("機体 M02", out)

    def test_a_release_pull_request_adds_only_its_own_deployments(self) -> None:
        """System Release を足す Pull Request で、 人が確かめていない記録を足して機体を照らしから外さない。"""
        base = self.base_with([self.r1], [self.legacy, self.active, self.check])
        retired = {k: v for k, v in dict(self.legacy, record_id="M01-0004", sequence=4, supersedes="M01-0003",
                                         status="RETIRED").items() if k != "observed"}
        for label, extra, rels in (("RETIRED", retired, [self.r1, self.r2]),
                                   ("ずれの確かめ", dict(self.check, record_id="M01-0004", sequence=4, supersedes="M01-0003"),
                                    [self.r1, self.r2])):
            with self.subTest(label=label):
                self.write(rels, [self.legacy, self.active, self.check, extra])
                code, out = self.run_check("--base-ref", base)
                self.assertEqual(code, 1, out)
                self.assertIn("M01-0004.yaml: System Release を足す・書き換える Pull Request に足せる配置の記録は", out)

    def test_a_rollback_is_from_the_previous_record(self) -> None:
        """戻した記録の rolled_back_from は前の記録（今の状態から戻す）。 ほかの記録に向けて、 確かめの照らしを逃れない。"""
        same = dict(self.check, rolled_back_from="M01-0001", rollback_to="M01-0002", config_commit=CC2)
        self.write([self.r1], [self.legacy, self.active, same])
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("戻した記録の rolled_back_from は、前の記録（supersedes）にします", out)

    def test_a_deployed_release_is_found_by_its_name_without_the_suffix(self) -> None:
        """拡張子を変えても、 配置に使った System Release の 2 つの欄を変えれば断る。"""
        base = self.base_with([self.r1], [self.legacy, self.active])
        (self.root / "release" / "PJ999-R2026.10.1.yaml").unlink()
        moved = dict(self.r1, inspection=dict(self.r1["inspection"], config_commit="3c" * 20))
        (self.root / "release" / "PJ999-R2026.10.1.yml").write_text(json.dumps(moved, ensure_ascii=False), encoding="utf-8")
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("PJ999-R2026.10.1.yml: 配置に使った System Release の product_package・inspection.config_commit は変えません", out)
        # 中身を変えずに拡張子だけを変えたときは、 照らさない
        (self.root / "release" / "PJ999-R2026.10.1.yml").write_text(json.dumps(self.r1, ensure_ascii=False), encoding="utf-8")
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertIn("足した・書き換えた System Release の照らし: 0 件", out)

    def test_removing_every_record_is_still_compared(self) -> None:
        """記録を全部消しても、 基準と比べて「足すだけ」を照らす。"""
        base = self.base_with([self.r1], [self.legacy, self.active])
        self.write([], [])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertIn("deployment/M01-0001.yaml: 配置の記録は足すだけです", out)
        self.assertIn("deployment/M01-0002.yaml: 配置の記録は足すだけです", out)

    def test_removing_every_folder_and_versions_is_still_compared(self) -> None:
        """記録のフォルダと versions.yaml を全部消しても、 新しい形で基準があれば比べる（「何もしません」に入らない）。"""
        (self.root / "versions.yaml").write_text("schema_version: 2\n", encoding="utf-8")
        base = self.base_with([self.r1], [self.legacy, self.active])
        for name in ("release", "deployment"):
            shutil.rmtree(self.root / name)
        (self.root / "versions.yaml").unlink()
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 1, out)
        self.assertNotIn("何もしません", out)
        self.assertIn("deployment/M01-0002.yaml: 配置の記録は足すだけです", out)
        # 基準を渡さないときは、 前と同じく何もしない
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("何もしません", out)

    def test_schema_1_does_not_deploy_a_product_package(self) -> None:
        old = {k: v for k, v in dict(self.r1, release_id="PJ999-R2026.09.2").items() if k != "product_package"}
        self.write([self.r1, old], [])
        (self.root / "deployment" / "line-1-2026-10-04.yaml").write_text(DEPLOYMENT, encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("製品のパッケージのある System Release を配った記録は schema 2 で書きます", out)

    def test_an_unreadable_base_is_not_ok(self) -> None:
        self.base_with([self.r1], [self.legacy, self.active])
        self.write([self.r1, self.r2], [self.legacy, self.active, self.check])
        code, out = self.run_check("--base-ref", "0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(code, 2, out)
        self.assertIn("確かめられません: 基準の commit を読めない", out)
        self.assertNotIn("OK:", out)

    def test_errors_and_an_unreadable_base_are_both_told(self) -> None:
        self.base_with([self.r1], [self.legacy, self.active])
        self.write([self.r1, self.r2], [self.legacy, dict(self.active, model_sha256="x")])
        code, out = self.run_check("--base-ref", "0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(code, 1, out)
        self.assertIn("model_sha256 は 64 桁", out)
        self.assertIn("確かめていません: 基準の commit を読めない", out)

    def test_a_bad_base_ref_is_wrong_usage(self) -> None:
        self.write([self.r1], [self.legacy, self.active])
        for args in (["--base-ref"], ["--base-ref", "HEAD"], ["--base-ref", "--x"], ["--base-ref", "abc"],
                     ["--base-ref", "a" * 41], ["--base", "a" * 40]):
            with self.subTest(args=args):
                code, out = self.run_check(*args)
                self.assertEqual(code, 2, out)
                self.assertIn("使い方", out)

    def test_the_old_form_is_not_judged_by_the_base(self) -> None:
        (self.root / "recipes" / "case.yaml").unlink()
        old = {k: v for k, v in self.r1.items() if k != "product_package"}
        base = self.base_with([old], [])
        self.write([old, {k: v for k, v in self.r2.items() if k != "product_package"}], [])
        code, out = self.run_check("--base-ref", base)
        self.assertEqual(code, 0, out)
        self.assertNotIn("基準と比べる照らし", out)
        self.assertNotIn("書き換えた System Release の照らし", out)


class ItIsWiredIntoTheReusableWorkflowTest(unittest.TestCase):

    def test_the_workflow_calls_it(self) -> None:
        wf = (HERE.parents[1] / ".github" / "workflows"
              / "basic-checks-reusable.yml").read_text(encoding="utf-8")
        self.assertIn("release_record_check.py", wf)

    def test_the_workflow_gives_the_base_commit(self) -> None:
        """足した System Release を見分けるのに、 基準の commit を渡す（式は run の中に書かず、 環境変数で）。"""
        wf = (HERE.parents[1] / ".github" / "workflows"
              / "basic-checks-reusable.yml").read_text(encoding="utf-8")
        step = wf[wf.index("- name: 版と配置の記録"):]
        step = step[:step.index("\n      - name:", 1)]
        self.assertIn("BASE_SHA: ${{ github.event.pull_request.base.sha }}", step)
        self.assertIn('release_record_check.py --base-ref "$BASE_SHA"', step)
        self.assertNotIn("${{", step.split("run:", 1)[1])
        # 基準を取りに行くのは、 新しい形（recipes/case.yaml がある）で、 基準が手元に無いときだけ
        cond = step.index('[ -e "$CI_ROOT/recipes/case.yaml" ]')
        self.assertLess(cond, step.index('cat-file -e "$BASE_SHA^{commit}"'))
        self.assertLess(step.index('cat-file -e "$BASE_SHA^{commit}"'), step.index('git -C "$CI_ROOT" fetch'))
        self.assertEqual(step.count("fetch"), 1)


def _tool(rel: str):
    """写しの道具（この Repository の根からの道）を読み込む。 無い Repository（雛形から作る案件）では None。"""
    import importlib.util
    path = HERE.parents[1] / rel
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_strict_" + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _checker():
    """記録の検査を読み込む（試験をどこから流しても、 この試験と同じ所の物）。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_strict_release_record_check", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class StrictReadingMatchesTheCopyToolsTest(unittest.TestCase):
    """**記録の検査の strict の読み方を、 写しの道具の strict_text・strict_line と分けない**（#306）。 道具がある Repository
    （正本と、 写しを持つ案件）で、 形の字が同じで、 同じ行と字を同じに断ることを並べて照らす。"""

    TEXTS = ["\ufeffa: b", "a: b\x85", "a: b\u2028c", "a: b\x0b", "a: b\x1f", "a: b\x7f", "a: b\x9f", "a: b\x00",
             "a: b\x0c", "a: b\r\nc: d", "a: b\tc", "a: b\n\tc: d", "a: é"]
    LINES = [
        ("schema_version: 3", None), ("schema_version: '3'", None), ('schema_version: "3"  # x', None),
        ("schema_version:", None), ("schema_version:  # x", None), ("schema_version: 3 # x", None),
        ("schema_version: 3#x", None), ("schema_version : 3", None), ('"schema_version": 3', None),
        ("? schema_version", None), ("schema_version: {a: 1}", None), ("schema_version: [1]", None),
        ("schema_version: &a 3", None), ("schema_version: !!int 3", None), ("schema_version: >", None),
        ("schema_version: 'a", None), ("schema_version:3", None), ("Schema_version: 3", None),
        ("---", None), ("--- x", None), ("...", None), ("... x", None), ("%YAML 1.1", None), ("-x: 1", None),
        ("gdm_inspection:", None), ("gdm_inspection: x", None), ("gdm_inspection:  # x", None), ("pdm: x", None),
        ("  tag: v0.12.3", "gdm_inspection"), ("  tag: v0.12.3", None), ("   tag: v1", "gdm_inspection"),
        ("    tag: v1", "gdm_inspection"), (" tag: v1", "gdm_inspection"), ("  tag: 'v0.12.3'", "gdm_inspection"),
        ("  commit: null", "gdm_inspection"), ("  tag: v1\u3000", "gdm_inspection"), ("  \u3000tag: v1", "gdm_inspection"),
        ("  gdm_inspection: x", "gdm_inspection"), ("  tag: a b", "gdm_inspection"), ("  tag: a:b", "gdm_inspection"),
    ]
    HEADS = ("gdm_inspection_engine", "gdm_inspection", "pdm")

    def tools(self) -> list:
        mods = [m for m in (_tool("dev/make_venvs.py"), _tool("deploy/bundle/install_venvs.py")) if m is not None]
        if not mods:
            self.skipTest("写しの道具の無い Repository")
        return mods

    def test_the_forms_are_the_same(self) -> None:
        rrc = _checker()
        for mod in self.tools():
            with self.subTest(tool=mod.__name__):
                self.assertEqual(rrc._STRICT_KEY.pattern, mod.PLAIN_KEY.pattern)
                self.assertEqual(rrc._STRICT_VALUE.pattern, mod.STRICT_VALUE.pattern)
                self.assertEqual(rrc._STRICT_CHARS.pattern, mod.STRICT_CHARS.pattern)

    def test_the_same_lines_and_chars_are_refused(self) -> None:
        rrc = _checker()
        for mod in self.tools():
            for text in self.TEXTS:
                with self.subTest(tool=mod.__name__, text=text):
                    try:
                        mod.strict_text("v", text)
                        tool_ok = True
                    except mod.Stop:
                        tool_ok = False
                    self.assertEqual(rrc._STRICT_CHARS.search(text) is None, tool_ok)
            for line, section in self.LINES:
                with self.subTest(tool=mod.__name__, line=line, section=section):
                    try:
                        mod.strict_line("v", 1, line, section, self.HEADS)
                        tool_ok = True
                    except mod.Stop:
                        tool_ok = False
                    self.assertEqual(rrc._strict_line("v", 1, line, section, self.HEADS) is None, tool_ok)


#: 撮像側の Core の製品の起動の土台（`mirumeai_gdm_inspection_engine/launch_base/cores.py`）の `_LINE` の字（v0.19.0。 #538）。
#: Core は Private なので、 試験は Core を読まずに字を凍らせる。 起動の土台の形が変わったら、 Core の Release に合わせてここと
#: 記録の検査の `_LAUNCH_LINE`・開発の venv の道具の `LAUNCH_LINE` を同じ時に直す
LAUNCH_BASE_LINE = r"(?P<indent>(?:  )?)(?P<key>[a-z_][a-z0-9_]*):(?: (?P<value>[A-Za-z0-9_./+~-]+))?(?: +#.*)?"


class LaunchLineMatchesTheLaunchBaseTest(unittest.TestCase):
    """**形の版 3 の versions.yaml の行を、 撮像側の Core の起動の土台と同じ形で照らす**（#538）。 記録の検査の `_LAUNCH_LINE` と、
    開発の venv の道具（ある Repository だけ）の `--release` の `LAUNCH_LINE` が、 起動の土台の `_LINE` と同じ字で、 同じ行を
    同じに断る。"""

    LINES = ["schema_version: 3", "schema_version: 3  # 版", "gdm_inspection:", "gdm_inspection:  # GDM",
             "  tag: v0.12.3", "  tag: v0.12.3 # x", "  tag: null", "  commit: ~", "  repository: MirumeAI/GDM-inspection",
             "  tag: 'v0.12.3'", '  tag: "v0.12.3"', "  tag:  v0.12.3", "  tag: v0.12.3 ", "gdm_inspection: ", "  tag:",
             "  tag: v0.12.3#x", "   tag: v1", " tag: v1", "\ttag: v1", "  tag:\tv1", "  0tag: v1", "Tag: v1", "  tag: a b",
             "  tag: a:b", "  tag: é", "---", "  # 注釈", "   ", ""]

    def test_the_form_is_the_launch_base_form(self) -> None:
        rrc = _checker()
        self.assertEqual(rrc._LAUNCH_LINE.pattern, LAUNCH_BASE_LINE)
        mod = _tool("dev/make_venvs.py")
        if mod is not None:
            self.assertEqual(mod.LAUNCH_LINE.pattern, rrc._LAUNCH_LINE.pattern)

    def test_the_same_lines_are_refused(self) -> None:
        rrc = _checker()
        base = re.compile(LAUNCH_BASE_LINE)
        mod = _tool("dev/make_venvs.py")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "versions.yaml"
            for line in self.LINES:
                with self.subTest(line=line):
                    # 起動の土台の読み方（`read_versions`）: 空白だけの行と注釈の行を読み飛ばし、 ほかは `_LINE` に合うか
                    want = not line.strip() or line.lstrip(" ").startswith("#") or bool(base.fullmatch(line))
                    self.assertEqual(rrc._launch_problem("v", line) is None, want)
                    if mod is not None:
                        path.write_text(line + "\n", encoding="utf-8")
                        try:
                            mod.launch_lines(path)
                            tool_ok = True
                        except mod.Stop:
                            tool_ok = False
                        self.assertEqual(tool_ok, want)
        # 引用符の値は、 strict の読み方は受けるが、 起動の土台の形では断る（#538 の食い違い）
        self.assertIsNone(rrc._strict_line("v", 1, "  tag: 'v0.12.3'", "gdm_inspection", ("gdm_inspection",)))
        self.assertIsNotNone(rrc._launch_problem("v", "  tag: 'v0.12.3'"))


class WholeFileReadingMatchesTheCopyToolsTest(unittest.TestCase):
    """**ファイル全体の決まりも、 写しの道具と分けない**（#328。 #327 の Reviewer A の所見 2・3、 Reviewer B の MINOR 1）。
    1 行の照らし（上の試験）のほかに、 字下げのタブ・`versions.dev.yaml` の字下げした行・同じ鍵の 2 度書き・読み飛ばす
    行を、 道具がある Repository で同じファイルを道具と記録の検査の両方に読ませて照らす。 道具の試験が持つ「道具が止める
    versions.yaml」の並び（`dev/test_make_venvs.py` の `strict_bad`）も、 記録の検査がどれも断ることを照らす。"""

    A, C = "a" * 40, "c" * 40
    #: どちらの道具も受ける versions.yaml（gdm_inspection_engine の節に `  commit: <A>` の行を持つ）
    BASE = ("schema_version: 3\n"
            "gdm_inspection_engine:\n  repository: MirumeAI/GDM-inspection-engine\n  tag: v0.12.3\n"
            f"  commit: {'a' * 40}\n"
            "gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n  tag: v0.12.3\n"
            f"  commit: {'b' * 40}\n")
    #: どちらの道具も受ける versions.dev.yaml
    DEV_BASE = f"schema_version: 1\ngdm_inspection: {'c' * 40}\n"

    def files(self) -> list:
        """(versions.yaml か versions.dev.yaml, 中身)。 道具の 1 行の照らしは通り、 ファイル全体の決まりだけが分かれる形。"""
        b, line = self.BASE, f"  commit: {self.A}\n"
        d = self.DEV_BASE
        yaml_texts = [
            b,                                                                  # 受ける
            b.replace(line, line + "   \n\n  # 注釈\n"),                       # ASCII の空白だけの行・注釈は読み飛ばす
            b.replace(line, "\t" + line[2:]),                                   # 字下げのタブ
            b.replace(line, " \t" + line[2:]),
            b.replace(line, line + "\t\n"),                                     # タブだけの行
            b.replace(line, line + "\xa0\n"),                                   # ASCII でない空白だけの行
            b.replace(line, line + f"  commit: {self.C}\n"),                    # 節の中の 2 度書き
            b + f"gdm_inspection_engine:\n  commit: {self.C}\n",               # 節の 2 度書き
            b + "schema_version: 3\n",                                          # 形の版の 2 度書き
        ]
        dev_texts = [
            d,                                                                  # 受ける
            d.replace("\ngdm", "\n   \n\n# 注釈\ngdm"),                        # ASCII の空白だけの行・注釈は読み飛ばす
            d.replace("\ngdm", "\n  gdm"),                                      # 字下げした行
            d.replace("\ngdm", "\n\tgdm"),
            d.replace("\ngdm", "\n\xa0gdm"),
            d + "\t\n",                                                         # タブだけの行
            d + "\u3000\n",                                                     # ASCII でない空白だけの行
            d + f"gdm_inspection: {self.A}\n",                                  # 2 度書き
            d + "schema_version: 1\n",
        ]
        return [("versions.yaml", t) for t in yaml_texts] + [("versions.dev.yaml", t) for t in dev_texts]

    def tool_reads(self) -> list:
        """(道具の名前, versions.yaml か versions.dev.yaml, 道具の読み方)。 道具の無い Repository では飛ばす。"""
        out = []
        mv, iv = _tool("dev/make_venvs.py"), _tool("deploy/bundle/install_venvs.py")
        if mv is not None:
            out += [("make_venvs", "versions.yaml", mv._versions_yaml_sections, mv.Stop),
                    ("make_venvs", "versions.dev.yaml", mv._versions_dev_yaml, mv.Stop)]
        if iv is not None:
            out.append(("install_venvs", "versions.yaml", iv.versions_sections, iv.Stop))
        if not out:
            self.skipTest("写しの道具の無い Repository")
        return out

    #: 止めた理由の分け方（止める照らしが重なるとき〔字下げのタブは 1 行の照らしでも止まる〕も、 どの決まりで止めたかを揃える）
    WHY = ("字下げにタブ", "字下げした行", "2 つあります", "字下げは 2 つの空白", "鍵は字のまま", "値は", "使えない字",
           "文書の区切り")

    def why(self, text: str) -> str:
        return next((w for w in self.WHY if w in text), text)

    def rrc_problem(self, rrc, name: str, text: str) -> "str | None":
        if name == "versions.yaml":
            return rrc._strict_problem(name, text, rrc._VERSIONS_HEADS, nested=True)
        return rrc._strict_problem(name, text, (), nested=False)

    def rrc_refuses(self, rrc, name: str, text: str) -> bool:
        return self.rrc_problem(rrc, name, text) is not None

    def test_the_whole_file_rules_are_the_same(self) -> None:
        rrc = _checker()
        reads = self.tool_reads()
        with tempfile.TemporaryDirectory() as td:
            for tool, name, read, stop in reads:
                for i, (fname, text) in enumerate(self.files()):
                    if fname != name:
                        continue
                    path = Path(td) / f"{i}-{name}"
                    path.write_text(text, encoding="utf-8")
                    with self.subTest(tool=tool, name=name, text=text):
                        try:
                            read(path)
                            tool_why = None
                        except stop as e:
                            tool_why = self.why(str(e))
                        found = self.rrc_problem(rrc, name, text)
                        self.assertEqual(found and self.why(found), tool_why)

    def test_the_versions_dev_yaml_the_tool_refuses_are_refused(self) -> None:
        """道具の試験の `dev_strict_bad`（道具が止める versions.dev.yaml の並び。 黙って読み飛ばして versions.yaml の版に
        落とさない形と、 字のままの 1 でない形の版）を読み込み、 道具がどれも止め、 記録の検査（`--dev-pin` と同じ照らし）も
        どれも断ることを照らす。 道具の試験に形を足すと、 ここでも照らす（#335）。"""
        mv = _tool("dev/make_venvs.py")
        tests = _tool("dev/test_make_venvs.py")
        if mv is None or tests is None:
            self.skipTest("開発の機体の venv の道具の試験の無い Repository")
        # 道具とその試験があるのに並びが無いときは、 飛ばさずに落とす（名前を変えて黙って照らさなくなるのを止める。 #341）
        self.assertTrue(hasattr(tests, "dev_strict_bad"), "道具の試験に並び dev_strict_bad がありません")
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML が無い環境では記録を読めない")
        rrc = _checker()
        self.assertEqual(tests._C, self.C)
        texts = [text for text, _ in tests.dev_strict_bad()]
        self.assertGreater(len(texts), 25)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "versions.dev.yaml"

            def tool_refuses(text: str) -> bool:
                path.write_text(text, encoding="utf-8")
                try:
                    mv._versions_dev_yaml(path)
                except mv.Stop:
                    return True
                return False

            def rrc_refuses(text: str) -> bool:
                path.write_text(text, encoding="utf-8")
                errors: list = []
                rrc._check_versions_dev(path, errors, [], yaml)
                return errors != []

            self.assertFalse(tool_refuses(self.DEV_BASE))
            self.assertFalse(rrc_refuses(self.DEV_BASE))
            # 形の版の行の無い形は、 形の版が無いことだけで断りうる。 形の版の行を前に足しても道具が止める形は、
            # 足した形でも断ることを照らす（形の版が無いことのほかの照らしで断る。 YAML として読めない形も含む。
            # YAML として読める流れの形は、 形の版を中に持つ形を並びが持つ）
            more = ["schema_version: 1\n" + text for text in texts if "schema_version" not in text]
            more = [text for text in more if tool_refuses(text)]
            self.assertGreater(len(more), 10)
            for text in texts + more:
                with self.subTest(text=text):
                    self.assertTrue(tool_refuses(text))
                    self.assertTrue(rrc_refuses(text))

    def test_the_versions_yaml_the_tool_tests_refuse_are_refused(self) -> None:
        """道具の試験の `strict_bad`（道具が止める versions.yaml の並び）を、 記録の検査もどれも断る。"""
        tests = _tool("dev/test_make_venvs.py")
        if tests is None:
            self.skipTest("開発の機体の venv の道具の試験の無い Repository")
        # 試験があるのに並びが無いときは、 飛ばさずに落とす（#341）
        self.assertTrue(hasattr(tests, "strict_bad"), "道具の試験に並び strict_bad がありません")
        rrc = _checker()
        self.assertEqual(tests._A, self.A)
        self.assertFalse(self.rrc_refuses(rrc, "versions.yaml", self.BASE))
        bad = tests.strict_bad(self.BASE)
        self.assertGreater(len(bad), 40)
        for text in bad:
            with self.subTest(text=text[len(self.BASE) - 60:]):
                self.assertTrue(self.rrc_refuses(rrc, "versions.yaml", text))


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class VersionsDevCoreSetTest(unittest.TestCase):
    """versions.dev.yaml が受ける Core の鍵は、 同じ dir の versions.yaml の組で決める（#351）。"""

    A40, B40 = "a" * 40, "b" * 40

    def _run(self, dev: str, versions: str) -> tuple:
        return VersionsDevFileTest._run(self, dev, versions)

    def test_machine_vision_keys_follow_the_core_set(self) -> None:
        mv_dev = f"schema_version: 1\ngdm_machine_vision: {self.A40}\ngdm_machine_vision_engine: {self.B40}\n"
        code, out = self._run(mv_dev, _mv())
        self.assertEqual(code, 0, out)
        self.assertIn("開発中の固定", out)
        code, out = self._run(mv_dev, VERSIONS_UNSELECTED)
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_machine_vision・gdm_machine_vision_engine は versions.yaml の Core の組の鍵ではありません", out)
        code, out = self._run(f"schema_version: 1\ngdm_inspection: {self.A40}\n", _mv())
        self.assertEqual(code, 1, out)
        self.assertIn("gdm_inspection は versions.yaml の Core の組の鍵ではありません", out)
        # core_set が字でない（リスト）versions.yaml の隣でも、 落ちずに外観検査の組の鍵で照らす（versions.yaml の誤りは別に知らせる）
        code, out = self._run(f"schema_version: 1\ngdm_inspection: {self.A40}\n", _mv().replace("core_set: machine_vision", "core_set: [machine_vision]"))
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("流れの形", out)

    def test_dev_pin_gives_the_machine_vision_commits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "versions.yaml").write_text(_mv(), encoding="utf-8")
            f = Path(td) / "versions.dev.yaml"
            f.write_text(f"schema_version: 1\ngdm_machine_vision_engine: {self.B40}\ngdm_machine_vision: {self.A40}\n",
                         encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(CHECKER), "--dev-pin", str(f)], capture_output=True, text=True,
                               cwd=td, env=dict(os.environ, CI_ROOT=td))
        self.assertEqual((r.returncode, r.stdout),
                         (0, f"gdm_machine_vision={self.A40}\ngdm_machine_vision_engine={self.B40}\n"), r.stderr)


@unittest.skipIf(_needs_yaml(), "PyYAML が無い環境では記録を読めない")
class DevPinEntryTest(unittest.TestCase):
    """`--dev-pin` の入口（#166）。 `versions.dev.yaml` の 1 ファイルだけを、 記録の検査と同じ決まりで確かめる。"""

    def setUp(self) -> None:
        self.td = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def _entry(self, *args: str) -> tuple:
        r = subprocess.run([sys.executable, "-B", str(CHECKER), *args], capture_output=True, text=True,
                           cwd=self.td, env=dict(os.environ, CI_ROOT=str(self.td)))
        return r.returncode, r.stdout, r.stderr

    def _pin(self, text: str) -> tuple:
        f = self.td / "versions.dev.yaml"
        f.write_text(text, encoding="utf-8")
        return self._entry("--dev-pin", str(f))

    def _whole(self, text: str) -> int:
        """記録の検査（すべての記録を見る方）の終了コード。 versions.yaml は未選択で置く。"""
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "versions.yaml").write_text(VERSIONS_UNSELECTED, encoding="utf-8")
            (Path(td) / "versions.dev.yaml").write_text(text, encoding="utf-8")
            env = dict(os.environ, CI_ROOT=td)
            for k in CORE_ROOT_NAMES:
                env.pop(k, None)
            return subprocess.run([sys.executable, "-B", str(CHECKER)], capture_output=True,
                                  text=True, env=env).returncode

    def test_good_forms_pass_and_give_the_checked_commits(self) -> None:
        for label, (text, want) in GOOD_DEV_PINS.items():
            code, out, err = self._pin(text)
            self.assertEqual((code, out), (0, want), (label, err))
            self.assertIn("System Release と配置には使えません", err, label)

    def test_bad_forms_are_refused_without_any_value(self) -> None:
        for label, text in BAD_DEV_PINS.items():
            code, out, err = self._pin(text)
            self.assertEqual((code, out), (1, ""), (label, err))
            self.assertIn("NG:", err, label)

    def test_it_judges_the_same_as_the_record_check(self) -> None:
        """**決まりを 2 つに分けない。** どの形も、 入口と記録の検査で合否が同じ。"""
        texts = {**{k: v for k, (v, _) in GOOD_DEV_PINS.items()}, **BAD_DEV_PINS}
        for label, text in texts.items():
            self.assertEqual(self._pin(text)[0], self._whole(text), label)

    def test_only_the_given_file_is_read(self) -> None:
        """ほかの記録（壊れた release/・versions.yaml）があっても、 渡したファイルだけを見る。"""
        (self.td / "release").mkdir()
        (self.td / "release" / "X.yaml").write_text("release_id: [\n", encoding="utf-8")
        (self.td / "versions.yaml").write_text("schema_version: 9\n", encoding="utf-8")
        text, want = GOOD_DEV_PINS["両方"]
        code, out, err = self._pin(text)
        self.assertEqual((code, out), (0, want), err)
        self.assertNotIn("release", err)

    def test_a_missing_file_is_refused(self) -> None:
        code, out, err = self._entry("--dev-pin", str(self.td / "versions.dev.yaml"))
        self.assertEqual((code, out), (1, ""), err)
        self.assertIn("ありません", err)
        code, out, err = self._entry("--dev-pin", str(self.td))
        self.assertEqual((code, out), (1, ""), err)

    def test_wrong_usage_is_not_checked(self) -> None:
        f = self.td / "versions.dev.yaml"
        f.write_text(GOOD_DEV_PINS["両方"][0], encoding="utf-8")
        for args in (["--dev-pin"], ["--dev-pin", ""], ["--dev-pin", str(f), str(f)],
                     ["--dev-pin", "--x"], ["--devpin", str(f)], ["versions.dev.yaml"]):
            code, out, err = self._entry(*args)
            self.assertEqual((code, out), (2, ""), (args, err))
            self.assertIn("使い方", err, args)


if __name__ == "__main__":
    unittest.main()
