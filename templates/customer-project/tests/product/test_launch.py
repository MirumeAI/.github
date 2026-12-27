"""起動の命令（`launch.py`）と組み立て器（`assembly.py`）の骨組みの試験。

撮像側の Core の起動の土台と組み立ての部品は、 偽物（`core_testing.py` が選ぶ、 約束の配布物か雛形の `core_fakes.py`）に置き換え、 案件の分（製品の宣言・
部品の名指しの宣言・案件だけの照らし〔人が決めて書く値を書いたか〕・命令の渡し方・組める版の範囲）だけを照らす（MirumeAI/development-docs#1032 の
2026-12-18 の利用者の決定 3）。 土台と部品そのものの振る舞いは撮像側の Core の試験に任せ、 本物の Core と組んだ確かめは、
組を進めて起こし直すときの止める前の照らし（`<案件の名前> serve --check`）で行う。
"""
from __future__ import annotations

import dataclasses
import io
import os
import re
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / "src"
for _p in (SRC, HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import core_testing                         # noqa: E402
from case_package import cli, cores         # noqa: E402

#: `pyproject.toml` の `[project] name`（製品の配布物の名前）
PROJECT_NAME = re.search(r'(?m)^name = "([^"]*)"$', (ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)


#: 人が決めて書いた形のレシピの `profile`（作った値。 案件の値ではない。 雛形の照らし `check_decided` を通す最小の形）
DECIDED = {"flow": "example", "plc": {"enabled": False}, "nas": {"enabled": False}, "ai": {"enabled": True}}
#: 雛形の `recipes/case.yaml` の骨組みの `profile`（人が書く前の空）
SKELETON = {"flow": None, "plc": {"enabled": None}, "nas": {"enabled": None}, "ai": {"enabled": None}}


def decided(fake: core_testing.Fakes, profile: "dict | None" = None) -> None:
    """偽物の部品が読む案件に、 渡した `profile`（既定は人が決めて書いた形）を持たせる。"""
    fake.case = dataclasses.replace(fake.case, profile=dict(DECIDED if profile is None else profile))


def request(dry: bool = True) -> core_testing.AssembleRequest:
    """土台が組み立て器に渡す物（偽物の値。 土台はいつも判定の venv の python を渡す）。"""
    m = core_testing.Fakes().machine
    return core_testing.AssembleRequest(repo=Path("/fake/repo"), recipes=Path("/fake/repo/recipes"),
                                        machine_path=m.path, config_root=Path("/fake/config"),
                                        machine=m.for_launch(), dry=dry, ai_python=Path("/fake/.venvs/ai/bin/python"))


class DeclarationTest(unittest.TestCase):
    """製品の宣言は、 土台に要る 4 つを、 この製品のパッケージの物で渡す。"""

    def test_the_product(self) -> None:
        with core_testing.installed():
            from case_package import assembly, launch
            product = launch.PRODUCT
            self.assertIsInstance(product, core_testing.Product)
            # 名前は命令と配布物の名前（土台は命令・記録・unit の見分けに使う）
            self.assertEqual(product.name, cli.PROG)
            self.assertEqual(product.name, PROJECT_NAME)
            self.assertIs(product.read_machine, assembly.read_machine)
            self.assertIs(product.assemble, assembly.assemble)
            # 組める版の範囲は `cores.py` の表そのもの（`doctor` と土台で同じ表を照らす。 2 つに分けない）
            self.assertIs(product.core_ranges, cores.RANGES)
            # 起動の前の確かめは、 門番の設定の元を見本と比べる物（外すと、 見本と食い違う元でも起こす。 MirumeAI/.github#559）
            from case_package import guard_policy
            self.assertIs(product.precheck, guard_policy.precheck)

    def test_the_parts(self) -> None:
        """部品の名指しの宣言は、 この製品の配布物の名前で書く（ほかの配布物の部品を名指しさせない）。"""
        with core_testing.installed():
            from case_package import assembly
            self.assertIsInstance(assembly.PARTS, core_testing.Parts)
            self.assertEqual(assembly.PARTS.dist, PROJECT_NAME)


class AssembleTest(unittest.TestCase):
    """組み立て器は、 部品で読み、 案件だけの照らしを流してから、 部品に書かせる。"""

    def test_it_reads_checks_and_hands_over(self) -> None:
        for dry in (True, False):
            with self.subTest(dry=dry), core_testing.installed() as fake:
                from case_package import assembly
                decided(fake)
                req = request(dry)
                with mock.patch.object(assembly, "check_case", wraps=assembly.check_case) as check:
                    self.assertIs(assembly.assemble(req), fake.assembled)
                check.assert_called_once_with(fake.case, fake.machine, fake.products)
                self.assertEqual(fake.calls, [("load_case", req.recipes, assembly.PARTS),
                                              ("load_machine", req.machine_path),
                                              ("load_products", req.recipes),
                                              ("assemble", req, fake.case, fake.machine, fake.products)])

    def test_case_checks_stop_before_the_parts_write(self) -> None:
        """案件だけの照らしが断ったら、 部品に書かせない（断りは土台が受けて起動しない）。"""
        with core_testing.installed() as fake:
            from case_package import assembly
            with mock.patch.object(assembly, "check_case", side_effect=core_testing.RecipeError("試験")):
                with self.assertRaises(core_testing.RecipeError):
                    assembly.assemble(request(dry=False))
            self.assertEqual(fake.names(), ["load_case", "load_machine", "load_products"])

    def test_it_reads_the_machine_with_the_parts(self) -> None:
        with core_testing.installed() as fake:
            from case_package import assembly
            path = Path("/fake/machine.yaml")
            self.assertEqual(assembly.read_machine(path), fake.machine.for_launch())
            self.assertEqual(fake.calls, [("load_machine", path)])


class DecidedTest(unittest.TestCase):
    """**人が決めて書く値（検査の性質と、 PLC・NAS・AI を使うか）を書くまで、 組み立てない**（MirumeAI/.github#721）。

    雛形の `recipes/case.yaml` は値の無い骨組みで、 Core はこれらの既定を持たない。 書かずに起動すると、 撮像側が検査を
    始めるときまで止まらないので、 案件だけの照らしが組み立ての前に断る（土台は起動しない）。 値の中身と形は Core と
    混入の検査が照らす。"""

    def refused(self, profile: dict) -> str:
        """`check_case` が断った文（断らなければ落ちる）。"""
        with core_testing.installed() as fake:
            from case_package import assembly
            decided(fake, profile)
            with self.assertRaises(core_testing.RecipeError) as cm:
                assembly.check_case(fake.case, fake.machine, fake.products)
        return str(cm.exception)

    def test_the_skeleton_is_refused(self) -> None:
        text = self.refused(SKELETON)
        self.assertIn("recipes/case.yaml", text)
        self.assertIn("profile.flow", text)

    def test_the_skeleton_stops_the_assembly_before_the_parts_write(self) -> None:
        """骨組みのままでは、 部品に書かせない（`serve` も上書きの前の照らしも、 ここで止まる）。"""
        with core_testing.installed() as fake:
            from case_package import assembly
            decided(fake, SKELETON)
            with self.assertRaises(core_testing.RecipeError):
                assembly.assemble(request(dry=False))
            self.assertEqual(fake.names(), ["load_case", "load_machine", "load_products"])

    def test_the_decided_values_pass(self) -> None:
        inspection = {"judge": "example", "unit": "objects", "improve": False, "versioning": "history"}
        for profile in (DECIDED, {**{k: v for k, v in DECIDED.items() if k != "flow"}, "inspection": inspection},
                        {**DECIDED, "plc": {"enabled": True}, "nas": {"enabled": True}, "ai": {"enabled": False}}):
            with self.subTest(profile=sorted(profile)), core_testing.installed() as fake:
                from case_package import assembly
                decided(fake, profile)
                self.assertIsNone(assembly.check_case(fake.case, fake.machine, fake.products))

    def test_the_kind_of_inspection(self) -> None:
        """検査の性質は `flow` か `inspection` のどちらか一方だけで、 空にしない。"""
        without = {k: v for k, v in DECIDED.items() if k != "flow"}
        for name, profile, key in (
                ("どちらも無い", without, "どちらか一方"),
                ("両方ある", {**DECIDED, "inspection": {"judge": "example"}}, "どちらか一方"),
                ("flow が空", {**DECIDED, "flow": None}, "profile.flow が空"),
                ("flow が空白", {**DECIDED, "flow": " "}, "profile.flow が空"),
                ("inspection が空", {**without, "inspection": {}}, "profile.inspection が空"),
                ("inspection が null", {**without, "inspection": None}, "profile.inspection が空")):
            with self.subTest(name=name):
                self.assertIn(key, self.refused(profile))

    def test_the_capabilities(self) -> None:
        """PLC・NAS・AI のどれも、 `enabled` を真偽で書く（書かない・null・字・数・節が対応表でない、 を断る）。"""
        for cap in ("plc", "nas", "ai"):
            for name, section in (("節が無い", None), ("enabled が無い", {}), ("null", {"enabled": None}),
                                  ("字", {"enabled": "true"}), ("数", {"enabled": 1}), ("対応表でない", True)):
                with self.subTest(cap=cap, name=name):
                    profile = {k: v for k, v in DECIDED.items() if k != cap}
                    if section is not None:
                        profile[cap] = section
                    text = self.refused(profile)
                    self.assertIn(f"profile.{cap}.enabled", text)
                    self.assertNotIn("true", text.replace("true か false", ""))     # 書いた値を文に入れない


class CommandTest(unittest.TestCase):
    """`serve`・`stop`・`status` は、 引数をそのまま土台に渡し、 土台の終了コードを返す。 `doctor` は土台を読み込まない。"""

    def test_the_launch_commands_go_to_the_base(self) -> None:
        for argv in (["serve", "--recipes", "/fake/repo/recipes", "--machine", "/fake/machine.yaml",
                      "--config-root", "/fake/config", "--check"],
                     ["serve", "--help"], ["stop", "--config-root", "/fake/config"],
                     ["status", "--config-root", "/fake/config"]):
            for code in (0, 1, 2, 78):
                with self.subTest(argv=argv[0], code=code), core_testing.installed() as fake:
                    fake.code = code
                    self.assertEqual(cli.main(list(argv)), code)
                    from case_package import launch
                    self.assertEqual(fake.names(), ["main"])
                    _, got_argv, product, env = fake.calls[0]
                    self.assertEqual(got_argv, argv)
                    self.assertIs(product, launch.PRODUCT)
                    # 流す人の環境は os.environ をそのまま渡す（土台は渡された写しだけを読む）
                    self.assertIs(env, os.environ)

    def test_other_commands_do_not_go_to_the_base(self) -> None:
        with core_testing.installed() as fake, mock.patch.object(cli, "doctor", return_value=0):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(cli.main(["doctor"]), 0)
                self.assertEqual(cli.main([]), 2)
                for argv in (["--version"], ["--help"], ["--judge-venv"], ["serves"]):
                    with self.assertRaises(SystemExit):
                        cli.main(argv)
            self.assertEqual(fake.calls, [])
            self.assertNotIn("case_package.launch", sys.modules)
        self.assertIn("serve", out.getvalue())          # 一覧には出す

    def test_the_names_of_the_launch_commands(self) -> None:
        """土台に渡す命令は、 土台が持つ 3 つだけ（ほかの命令を土台に渡さない・土台の命令を案件が持たない）。"""
        self.assertEqual(cli.LAUNCH_COMMANDS, ("serve", "stop", "status"))


def engine_low_problem(rng: "tuple[str, str] | None") -> "str | None":
    """撮像側の範囲の下限が、 骨組みが呼ぶ土台と部品の口と守りがそろった版より前なら理由（未選択は None。 土台が断る）。"""
    if rng is None:
        return None
    if cores.in_range(rng[0], "0", cores.BASE_SINCE):
        return (f"{cores.DIST_IA} の範囲の下限 {rng[0]} は、 起動の土台と組み立ての部品の口と守りがそろった版"
                f" {cores.BASE_SINCE} より前です")
    return None


class RangeTest(unittest.TestCase):
    """組める Core の版の範囲を、 骨組みが呼ぶ土台と部品の口に合わせる。"""

    def test_the_engine_range_starts_at_the_base(self) -> None:
        self.assertIsNone(engine_low_problem(cores.RANGES[cores.DIST_IA]))

    def test_the_base_version(self) -> None:
        """土台と部品の版は、 正式の版で、 `v0.28.1` より前にしない（下げると、 雛形が持たない照らしを土台も持たない版と、
        上書きの命令が渡す判定の venv の python〔`AssembleRequest.ai_python`。 `v0.28.0` から〕を受けない版と、 配布物の束から
        入れた判定の venv に問えない `v0.28.0`〔MirumeAI/GDM-inspection-engine#1382。 直しは `v0.28.1`〕を受ける。
        MirumeAI/.github#699）。"""
        self.assertTrue(cores.in_range(cores.BASE_SINCE, cores.BASE_SINCE, "999"))
        self.assertFalse(cores.in_range(cores.BASE_SINCE, "0", "0.28.1"))

    def test_the_reader_sees_an_old_engine(self) -> None:
        """照らし方を壊すと、 上の照らしが黙って緩む。"""
        for rng, bad in ((None, False), (("0.27.0", "0.28"), True), (("0.20.0", "0.21"), True), (("0.12.0", "0.14"), True),
                         (("0.28.0", "0.29"), True), ((cores.BASE_SINCE, "0.29"), False), (("0.29.0", "0.30"), False),
                         (("1.0.0", "1.1"), False)):
            with self.subTest(rng=rng):
                self.assertIs(engine_low_problem(rng) is not None, bad)


if __name__ == "__main__":
    unittest.main()
