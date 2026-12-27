"""偽物の出どころの選び方（`core_testing.py`）と、 約束の配布物で照らす試験（MirumeAI/.github#648。 2026-12-25 の利用者の決定 58）。

- 選び方: `versions.yaml` で撮像側に約束の配布物のある版（v0.25.0 から）を選んだら、 その版の約束の配布物の偽物で流し、
  選ぶまでは雛形の偽物（`core_fakes.py`）で流す。 選んだ Core の約束の配布物が入っていなければ、 偽物に戻さずに止める
- 約束の配布物で照らす所: 入った約束の配布物の版が `versions.yaml` で選んだ版と同じか（両 Core）・Core の内部を読まない
  試験の公開の面の表（`test_no_core_import.PUBLIC`）が選んだ版の公開の名前の中か・選んだ版の組み立て器に渡す物が判定の
  venv の python（`AssembleRequest.ai_python`。 骨組みの上書きの命令が渡す）を持つか・部品の名指しの宣言（`assembly.PARTS`）の
  鍵を選んだ版の組み立てが受けるか。 約束の配布物のある版を選ぶまでは照らす相手が無い（`test_doctor.py` の版の試験と同じく、
  選んだ Core だけを照らす）
- 名指しの鍵の照らし（`designation_problems`。 MirumeAI/.github#699）: 鍵は名指しの鍵の形にし、 受けの表（`DESIGNATIONS`）に
  無い鍵は、 判定の venv に問う版（撮像側 v0.28.0 から）なら、 判定側で足した群の鍵として受ける（撮像側の写しを待たずに
  名指しできる。 照らすのは `serve`・`overwrite` の組み立てが判定の venv に問うた表で、 両方の表に無い鍵はそこで断られる）。
  問わない前の版では受けの表の鍵だけを受ける（試験は、 選んだ版の組み立てより広く通さない）
- 差し込みの群に部品を登録したら、 同じ Pull Request で、 その部品を約束の配布物の照らしで照らす試験を足す
  （`tests/README.md` の「約束の配布物で部品の形を照らす」）
"""
from __future__ import annotations

import dataclasses
import importlib.metadata
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    import yaml
except ImportError:          # 無ければ、 下の試験が落ちる（飛ばさない。 製品のパッケージの依存）
    yaml = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / "src"
for _p in (SRC, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import core_fakes                           # noqa: E402
import core_testing                         # noqa: E402
import test_no_core_import                  # noqa: E402

#: 選び手が出す型の名前（どちらの出どころにもある物）
NAMES = ("Fakes", "Product", "Machine", "AssembleRequest", "Assembled", "Refused", "Failed", "RecipeError",
         "AssemblyError", "Parts", "Case", "MachineConfig", "ProductRecipe", "ProductFiles", "Draft")
ENGINE, GDM = "gdm_inspection_engine", "gdm_inspection"
#: 部品の名指しの鍵の形（撮像側の組み立ての部品が `load_case` で照らす形と同じ決まり。 英小文字で始まる英小文字・数字・`_` の
#: 32 字まで。 両 Core の差し込みの群の名前の決まり）
DESIGNATION_KEY = re.compile(r"[a-z][a-z0-9_]{0,31}")


def versions(engine: "str | None", gdm: "str | None") -> str:
    """試験の `versions.yaml`（形の版 3。 tag が None なら未選択）。"""
    def node(key: str, repo: str, tag: "str | None") -> str:
        return (f"{key}:\n  repository: MirumeAI/{repo}\n  tag: {tag or 'null'}\n"
                f"  commit: {'a' * 40 if tag else 'null'}\n")
    return ("schema_version: 3\n\n" + node(ENGINE, "GDM-inspection-engine", engine) + "\n"
            + node(GDM, "GDM-inspection", gdm))


def asks_the_judge_venv(product_launch) -> bool:
    """選んだ版の起動の土台の組み立て器に渡す物（`AssembleRequest`）が、 判定の venv の python（`ai_python`。 撮像側 v0.28.0
    から）を持つか（持つ版の組み立ては、 書く前に判定の venv に問い、 問うた表で名指しを照らす）。"""
    return "ai_python" in {f.name for f in dataclasses.fields(product_launch.AssembleRequest)}


def designation_problems(names, designations, asks: bool) -> "list[str]":
    """部品の名指しの宣言の鍵（`names`）のうち、 選んだ版の組み立てが受けない物の理由の並び（無ければ空）。 鍵は名指しの鍵の
    形にする。 受けの表（`designations`）に無い鍵は、 判定の venv に問う版（`asks`）なら判定側で足した群の鍵として受け、 問わない
    前の版では断る。"""
    out = []
    for key in names:
        if not isinstance(key, str) or not DESIGNATION_KEY.fullmatch(key):
            out.append(f"{key!r}: 名指しの鍵の形（英小文字で始まる英小文字・数字・_ の 32 字まで）でありません")
        elif key not in designations and not asks:
            out.append(f"{key}: 選んだ版の受けの表（DESIGNATIONS）に無い鍵です（判定の venv に問う形〔撮像側 v0.28.0 から〕の"
                       "無い版では、 判定側で足した群を名指しできません）")
    return out


def missing(name: str):
    """入っていない配布物を読んだときと同じ断り（名前は一番上のパッケージ）。"""
    top = name.split(".")[0]
    raise ModuleNotFoundError(f"No module named {top!r}", name=top)


class ChoiceTest(unittest.TestCase):
    """偽物の出どころは `versions.yaml` で決め、 選んだ約束の配布物が無ければ止める（どちらの出どころでも流れる）。"""

    def test_the_versions_with_the_contract(self) -> None:
        both = (ENGINE, GDM)
        for (engine, gdm), want in {(None, None): (), ("v0.24.0", "v0.24.0"): (), ("v0.25.0", "v0.25.0"): both,
                                    ("v0.26.0", "v0.26.0"): both, ("v0.26.0", None): (ENGINE,),
                                    ("v0.24.9", "v0.25.0"): (GDM,), ("v1.0.0", "v1.2.3"): both,
                                    ("v0.3.0", "v0.100.0"): (GDM,)}.items():
            with self.subTest(engine=engine, gdm=gdm):
                self.assertEqual(core_testing.contract_cores(versions(engine, gdm)), want)

    def test_an_odd_tag_stops(self) -> None:
        """tag の形が違えば、 未選択や前の版と読み違えて雛形の偽物に戻さない。"""
        for tag in ("v0.26", "0.26.0", "v0.26.0-rc1", "26"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                core_testing.contract_cores(versions(tag, None))
        with self.assertRaises(ValueError):
            core_testing.contract_cores("- schema_version\n")

    def test_the_chosen_contracts_are_read(self) -> None:
        read: "list[str]" = []

        def load(name: str):
            read.append(name)
            return SimpleNamespace(name=name)
        got = core_testing.load_contracts((ENGINE, GDM), load)
        self.assertEqual(read, ["mirumeai_gdm_inspection_engine_contract", "mirumeai_gdm_inspection_contract"])
        self.assertEqual({k: v.name for k, v in got.items()}, dict(zip((ENGINE, GDM), read)))
        read.clear()
        self.assertEqual(core_testing.load_contracts((), load), {})
        self.assertEqual(read, [])

    def test_a_missing_contract_stops(self) -> None:
        """選んだ Core の約束の配布物が入っていなければ止める（約束の配布物で照らす試験を、 雛形の偽物で通さない）。"""
        for key, dist in ((ENGINE, "mirumeai-gdm-inspection-engine-contract"), (GDM, "mirumeai-gdm-inspection-contract")):
            with self.subTest(core=key):
                with self.assertRaises(core_testing.ContractMissing) as cm:
                    core_testing.load_contracts((key,), missing)
                self.assertIn(dist, str(cm.exception))
                self.assertIn("run-product-tests", str(cm.exception))

    def test_a_broken_contract_is_not_taken_for_a_missing_one(self) -> None:
        """入っているのに中が読めない（中の依存が無い・偽物の置き場が無い）ときは、 その誤りのまま止める。"""
        for name in ("fastapi", "mirumeai_gdm_inspection_engine_contract.web_extension"):
            def load(_name: str, name=name):
                raise ModuleNotFoundError(f"No module named {name!r}", name=name)
            with self.subTest(name=name):
                with self.assertRaises(ModuleNotFoundError) as cm:
                    core_testing.load_contracts((ENGINE,), load)
                self.assertNotIsInstance(cm.exception, core_testing.ContractMissing)

    def test_this_run(self) -> None:
        """この Repository の `versions.yaml` で選んだ物で流す（撮像側に約束の配布物のある版を選んだら、 その偽物）。"""
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        chosen = core_testing.contract_cores((ROOT / "versions.yaml").read_text(encoding="utf-8"))
        self.assertEqual(core_testing.CHOSEN, chosen)
        self.assertEqual(tuple(core_testing.LOADED), chosen)
        self.assertIs(core_testing.CONTRACT, ENGINE in chosen)
        if core_testing.CONTRACT:
            source = sys.modules["mirumeai_gdm_inspection_engine_contract.testing"]
            self.assertIs(core_testing.contract(ENGINE, "testing"), source)
        else:
            source = core_fakes
        self.assertIs(core_testing.SOURCE, source)
        for name in NAMES:
            with self.subTest(name=name):
                self.assertIs(getattr(core_testing, name), getattr(source, name))
        for key, (name, _dist) in core_testing.CONTRACTS.items():
            with self.subTest(core=key):
                if key in chosen:
                    self.assertIs(core_testing.contract(key), sys.modules[name])
                else:
                    with self.assertRaises(KeyError):        # 選んでいない Core の約束の配布物は渡さない
                        core_testing.contract(key)

    def test_installed_reloads_the_skeleton(self) -> None:
        """偽物を入れた中で骨組みを読み込み直し、 出るときに外す（偽物を読んだ物を、 ほかの試験に残さない）。"""
        with core_testing.installed() as fake:
            self.assertIsInstance(fake, core_testing.Fakes)
            from case_package import launch
            self.assertIsInstance(launch.PRODUCT, core_testing.Product)
        for name in core_testing.CASE_MODULES:
            with self.subTest(module=name):
                self.assertNotIn(name, sys.modules)
        self.assertEqual(core_testing.CASE_MODULES, core_fakes.CASE_MODULES)


class ContractTest(unittest.TestCase):
    """選んだ版の約束の配布物と照らす（約束の配布物のある版を選んだ Core だけ。 選ぶまでは照らす相手が無い）。"""

    def test_the_installed_contracts_are_the_chosen_versions(self) -> None:
        """入った約束の配布物は `versions.yaml` で選んだ版と同じで、 選んでいない約束の配布物は入っていない（両 Core）。"""
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        data = yaml.safe_load((ROOT / "versions.yaml").read_text(encoding="utf-8"))
        for key, (_name, dist) in core_testing.CONTRACTS.items():
            with self.subTest(core=key):
                try:
                    got = importlib.metadata.version(dist)
                except importlib.metadata.PackageNotFoundError:
                    got = None
                if key in core_testing.CHOSEN:
                    self.assertEqual(got, data[key]["tag"][1:], f"{dist} の版が versions.yaml と違います")
                else:
                    self.assertIsNone(got, f"{dist} {got} が入っていますが、 versions.yaml はその約束の配布物のある版を"
                                           "選んでいません")

    def test_the_public_face_table_is_in_the_chosen_version(self) -> None:
        """Core の内部を読まない試験の公開の面の表は、 選んだ版の公開の名前（約束の配布物の偽物が持つ、 本物の `__all__` と
        同じ名前）の中だけ（表に Core の内部の名前を書いて、 製品のパッケージに読ませない）。"""
        if not core_testing.CONTRACT:                       # 撮像側の約束の配布物のある版を選ぶまでは、 照らす相手が無い
            return
        engine = core_testing.SOURCE
        self.assertEqual(test_no_core_import.PUBLIC_PARENT, engine.PARENT)
        for module, names in test_no_core_import.PUBLIC.items():
            with self.subTest(module=module):
                self.assertEqual(names - set(getattr(engine, module).__all__), set())

    def test_the_chosen_version_asks_the_judge_venv(self) -> None:
        """選んだ版の組み立て器に渡す物は、 判定の venv の python（`ai_python`）を持つ（骨組みの上書きの命令が渡す。 持たない
        前の版は、 撮像側の範囲の下限〔`cores.py` の `BASE_SINCE`〕より前。 MirumeAI/.github#699）。"""
        if not core_testing.CONTRACT:
            return
        with core_testing.installed() as fake:
            self.assertTrue(asks_the_judge_venv(fake.product_launch),
                            "選んだ版の AssembleRequest に ai_python がありません（判定の venv に問う形は撮像側 v0.28.0 から）")

    def test_the_part_designations_are_in_the_chosen_version(self) -> None:
        """部品の名指しの宣言（`assembly.PARTS`）の鍵を、 選んだ版の組み立てが受ける（受けの表〔`DESIGNATIONS`〕の鍵と、 判定の
        venv に問う版では判定側で足した群の鍵。 上の `designation_problems`）。"""
        if not core_testing.CONTRACT:
            return
        with core_testing.installed() as fake:
            from case_package import assembly
            self.assertEqual(designation_problems(assembly.PARTS.names, fake.recipe_assembly.DESIGNATIONS,
                                                  asks_the_judge_venv(fake.product_launch)), [])


class DesignationTest(unittest.TestCase):
    """名指しの鍵の照らし（`designation_problems`）と、 判定の venv に問う版の見分け（`asks_the_judge_venv`）。 どちらの偽物の
    出どころでも流れる（MirumeAI/.github#699）。"""

    TABLE = ("extra_checks", "web_extensions")

    def test_a_group_added_on_the_judge_side(self) -> None:
        """判定側で足した群（受けの表に無い鍵）の名指しは、 問う版では落とさず、 問わない前の版では落とす。"""
        names = {"web_extensions": ("p1",), "added_group": ("p2",)}
        self.assertEqual(designation_problems(names, self.TABLE, asks=True), [])
        got = designation_problems(names, self.TABLE, asks=False)
        self.assertEqual(len(got), 1)
        self.assertIn("added_group", got[0])
        self.assertEqual(designation_problems({"web_extensions": ("p1",)}, self.TABLE, asks=False), [])

    def test_the_shape_of_the_keys(self) -> None:
        """名指しの鍵の形でない鍵は、 問う版でも落とす（組み立ての部品が読む時に断る形を、 試験で通さない）。"""
        for key in ("Web_extensions", "1group", "added-group", "", "a" * 33, " added", 7):
            with self.subTest(key=key):
                self.assertEqual(len(designation_problems({key: ("p1",)}, self.TABLE, asks=True)), 1)
        self.assertEqual(designation_problems({"a" * 32: ("p1",), "g_2": ("p1",)}, self.TABLE, asks=True), [])

    def test_the_reader_of_the_ask(self) -> None:
        """`ai_python` の有無で見分ける。 雛形の偽物は問う版の形（撮像側 v0.28.0 の口）を持つ。"""
        old = dataclasses.make_dataclass("AssembleRequest", [(f.name, f.type) for f in
                                                             dataclasses.fields(core_fakes.AssembleRequest)
                                                             if f.name != "ai_python"], frozen=True)
        self.assertFalse(asks_the_judge_venv(SimpleNamespace(AssembleRequest=old)))
        self.assertTrue(asks_the_judge_venv(SimpleNamespace(AssembleRequest=core_fakes.AssembleRequest)))


if __name__ == "__main__":
    unittest.main()
