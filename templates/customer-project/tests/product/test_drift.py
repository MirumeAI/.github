"""作業ルートの製品の設定のずれを直す命令（`drift.py` の `draft`・`overwrite`）の骨組みの試験。

撮像側の Core の組み立ての部品は、 偽物（`core_testing.py` が選ぶ、 約束の配布物か雛形の `core_fakes.py`）に置き換え、 案件の分（命令の形・呼ぶ順・名指しした
製品だけを渡すこと・開発の機体だけで上書きすること・`--check` で書かないこと・何も書かずに流す組み立てにも判定の venv の
python を渡すこと・終了コード）だけを照らす（MirumeAI/development-docs#1032 の 2026-12-18 の利用者の決定 3）。 比べ方・控え・
上書きの形と、 判定の venv に問う照らしそのものは撮像側の Core の試験に任せる。
"""
from __future__ import annotations

import dataclasses
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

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

import core_testing                         # noqa: E402
from case_package import cli                # noqa: E402

RECIPES = "/fake/repo/recipes"
MACHINE = "/fake/machine.yaml"
CONFIG = "/fake/config"
CHECK_ARGS = ["overwrite", "--recipes", RECIPES, "--machine", MACHINE, "--config-root", CONFIG]
#: 人が決めて書いた形のレシピの `profile`（作った値。 上書きの前の照らしで流す組み立て器の、 人が決めて書く値の照らし
#: `assembly.check_decided` を通す最小の形。 `test_launch.DECIDED` と同じ）
DECIDED = {"flow": "example", "plc": {"enabled": False}, "nas": {"enabled": False}, "ai": {"enabled": True}}
#: 既定の判定の venv の python（`serve` の `--venvs` の既定と同じ: `--recipes` の親の親の `.venvs` の `ai`）
AI_PYTHON = Path("/fake/.venvs/ai/bin/python")


def product(name: str) -> core_testing.ProductRecipe:
    return core_testing.ProductRecipe(name=name, capture={}, extract=None, judge=None)


def run(argv: "list[str]") -> "tuple[int, str, str]":
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def writes(fake: core_testing.Fakes) -> "list[tuple]":
    """部品に書かせた呼び出し（`product_files` の `dry` が偽の物）。"""
    return [c for c in fake.calls if c[0] == "product_files" and c[3] is False]


class DraftTest(unittest.TestCase):
    """下書きは、 機体の設定の作業ルートから部品に作らせ、 標準出力に YAML で出すだけ（書かない）。"""

    def setUp(self) -> None:
        self.assertIsNotNone(yaml, "PyYAML が要ります（製品のパッケージの依存）")

    def test_it_prints_the_draft(self) -> None:
        with core_testing.installed() as fake:
            doc = {"schema_version": 1, "product": "p1", "capture": {"note": "日本語", "gain": 1.5, "flag": "yes"}}
            fake.drafted = core_testing.Draft(doc=doc, left_out=("odd_key",))
            code, out, err = run(["draft", "--machine", MACHINE, "--product", "p1"])
        self.assertEqual(code, 0, err)
        self.assertEqual(yaml.safe_load(out), doc)
        self.assertIn("日本語", out)                       # 字を逃がさずに書く
        self.assertIn("odd_key", err)
        self.assertNotIn("odd_key", out)                   # 標準出力は下書きだけ
        # 読むだけ: 機体の設定を読み、 部品に下書きを作らせる。 組み立て器も上書きも呼ばない
        self.assertEqual(fake.calls, [("load_machine", Path(MACHINE)), ("draft", fake.machine.work_root, "p1")])

    def test_the_draft_has_no_alias(self) -> None:
        """同じ物を 2 か所に持つ下書きでも、 錨と別名を書かない（部品の YAML の読み方は錨と別名を断る）。"""
        shared = {"x": 1, "y": 2}
        with core_testing.installed() as fake:
            fake.drafted = core_testing.Draft(doc={"capture": {"crop": shared}, "extract": {"crop": shared}})
            code, out, _ = run(["draft", "--machine", MACHINE, "--product", "p1"])
        self.assertEqual(code, 0)
        self.assertNotIn("&", out)
        self.assertNotIn("*", out)
        self.assertEqual(yaml.safe_load(out), {"capture": {"crop": shared}, "extract": {"crop": shared}})

    def test_refusals(self) -> None:
        for exc, code in ((core_testing.RecipeError("試験"), 78), (core_testing.AssemblyError("試験"), 1),
                          (OSError("試験"), 1)):
            with self.subTest(exc=type(exc).__name__), core_testing.installed() as fake:
                fake.recipe_assembly.draft = mock.Mock(side_effect=exc)
                got, out, err = run(["draft", "--machine", MACHINE, "--product", "p1"])
                self.assertEqual(got, code)
                self.assertEqual(out, "")
                self.assertIn("止めます", err)

    def test_the_shape_of_the_command(self) -> None:
        with core_testing.installed() as fake:
            for argv in (["draft"], ["draft", "--machine", MACHINE], ["draft", "--product", "p1"]):
                with self.subTest(argv=argv):
                    self.assertEqual(run(argv)[0], 2)
            self.assertEqual(fake.calls, [])


class OverwriteTest(unittest.TestCase):
    """上書きは、 開発の機体で、 案件の組み立て器を何も書かずに流して照らした後に、 名指しした製品だけを部品に上書きさせる。"""

    def setUp(self) -> None:
        self.ctx = core_testing.installed()
        self.fake = self.ctx.__enter__()
        self.addCleanup(self.ctx.__exit__, None, None, None)
        self.fake.products = (product("p1"), product("p2"))
        self.fake.case = dataclasses.replace(self.fake.case, profile=dict(DECIDED))

    def test_it_checks_then_overwrites_only_the_named(self) -> None:
        fake = self.fake

        def files(names, dry, overwrite):
            if dry:
                return core_testing.ProductFiles(overwritten=["configs/fewshot/p1.json"])
            return core_testing.ProductFiles(overwritten=["configs/fewshot/p1.json"],
                                             backups=[Path("/fake/config/backups/t/configs/fewshot/p1.json")])
        fake.files = files
        code, out, err = run([*CHECK_ARGS, "--product", "p1", "--product", "p1"])
        self.assertEqual(code, 0, err)
        from case_package import assembly
        # 先に案件の組み立て器を何も書かずに流す（重なり・案件だけの照らし。 土台と同じ物を組み立て器に渡す）
        self.assertEqual(fake.names()[:6], ["load_machine", "load_case", "load_machine", "load_products", "assemble",
                                            "load_products"])
        req = fake.calls[4][1]
        self.assertEqual(req, core_testing.AssembleRequest(repo=Path("/fake/repo"), recipes=Path(RECIPES),
                                                           machine_path=Path(MACHINE), config_root=Path(CONFIG),
                                                           machine=fake.machine.for_launch(), dry=True,
                                                           ai_python=AI_PYTHON))
        self.assertEqual(fake.calls[1], ("load_case", Path(RECIPES), assembly.PARTS))
        # その後に部品を呼ぶ: 全部の製品で見るだけ → 名指しの製品で見るだけ → 名指しの製品だけを書かせる
        work = fake.machine.work_root
        self.assertEqual(fake.calls[6:], [
            ("product_files", work, ("p1", "p2"), True, ("p1",), Path(CONFIG)),
            ("product_files", work, ("p1",), True, ("p1",), Path(CONFIG)),
            ("product_files", work, ("p1",), False, ("p1",), Path(CONFIG)),
        ])
        self.assertIn("上書きした: configs/fewshot/p1.json", out)
        self.assertIn("控え: /fake/config/backups/t/configs/fewshot/p1.json", out)

    def test_check_writes_nothing(self) -> None:
        """`--check` は何も書かない。 名指しは要らない。 ずれか書いたと確かめられない設定があれば 78。"""
        fake = self.fake
        for drift, foreign, code in (({}, (), 0), ({"configs/capture/p2.json": ["crop.x", "gain"]}, (), 78),
                                     ({}, ("configs/machine.json",), 78)):
            with self.subTest(drift=drift, foreign=foreign):
                fake.calls.clear()
                fake.assembled = core_testing.Assembled(profile=Path(CONFIG, "configs/profiles/case-a.json"),
                                                        foreign=foreign)
                fake.files = lambda names, dry, overwrite, d=drift: core_testing.ProductFiles(drift=dict(d))
                got, out, err = run([*CHECK_ARGS, "--check"])
                self.assertEqual(got, code, err)
                self.assertEqual(writes(fake), [])
                self.assertEqual([c for c in fake.calls if c[0] == "product_files"],
                                 [("product_files", fake.machine.work_root, ("p1", "p2"), True, (), Path(CONFIG))])
                for rel, keys in drift.items():
                    self.assertIn(f"{rel}: {', '.join(keys)}", out)
                for rel in foreign:
                    self.assertIn(rel, out)

    def test_the_dry_assembly_asks_the_judge_venv(self) -> None:
        """何も書かずに流す組み立てにも、 起動の土台と同じ判定の venv の python を渡す（渡さないと、 組み立ての部品は判定側の
        表に問わずに受けの表で照らし、 知らせるだけになる。 MirumeAI/.github#699）。 venv の置き場は `--venvs`（既定は
        `serve` と同じ）。"""
        fake = self.fake
        for extra, want in (([], AI_PYTHON), (["--venvs", "/elsewhere/venvs"], Path("/elsewhere/venvs/ai/bin/python"))):
            for mode in (["--check"], ["--product", "p1"]):
                with self.subTest(extra=extra, mode=mode):
                    fake.calls.clear()
                    code, _, err = run([*CHECK_ARGS, *extra, *mode])
                    self.assertEqual(code, 0, err)
                    asked = [c[1] for c in fake.calls if c[0] == "assemble"]
                    self.assertEqual(len(asked), 1)
                    self.assertIs(asked[0].dry, True)
                    self.assertEqual(asked[0].ai_python, want)

    def test_check_shows_what_it_would_overwrite(self) -> None:
        fake = self.fake
        fake.files = lambda names, dry, overwrite: core_testing.ProductFiles(overwritten=["configs/capture/p1.json"])
        code, out, _ = run([*CHECK_ARGS, "--check", "--product", "p1"])
        self.assertEqual(code, 0)
        self.assertIn("上書きする: configs/capture/p1.json", out)
        self.assertEqual(writes(fake), [])

    def test_it_needs_a_named_product(self) -> None:
        code, _, err = run(CHECK_ARGS)
        self.assertEqual(code, 2)
        self.assertIn("--product", err)
        self.assertEqual(self.fake.calls, [])

    def test_only_on_a_dev_machine(self) -> None:
        """据え付けた機体と顧客に見せる機体では、 照らす前に断る（その上書きは、 配置の決まりに従う人の操作）。"""
        fake = self.fake
        for kind in ("installed", "shown"):
            for extra in (["--product", "p1"], ["--check"]):
                with self.subTest(kind=kind, extra=extra):
                    fake.calls.clear()
                    fake.machine = core_testing.MachineConfig(
                        path=Path(MACHINE), symbol="m1", kind=kind, work_root=Path("/fake/work"), weights_root=None,
                        ui_port=18080, gdm_port=18081, extra_origins=(), profile={})
                    code, _, err = run([*CHECK_ARGS, *extra])
                    self.assertEqual(code, 78)
                    self.assertIn("kind: dev", err)
                    self.assertEqual(fake.names(), ["load_machine"])

    def test_case_checks_stop_before_the_parts(self) -> None:
        """案件の組み立て器が断ったら、 部品に作業ルートを見させず、 書かせない。"""
        from case_package import assembly
        with mock.patch.object(assembly, "check_case", side_effect=core_testing.RecipeError("試験")):
            code, _, err = run([*CHECK_ARGS, "--product", "p1"])
        self.assertEqual(code, 78)
        self.assertIn("試験", err)
        self.assertNotIn("product_files", self.fake.names())

    def test_a_named_file_it_cannot_overwrite(self) -> None:
        """名指しした製品のファイルが上書きできない形（リンクなど）なら、 何も書かずに断る。"""
        fake = self.fake
        fake.files = lambda names, dry, overwrite: core_testing.ProductFiles(
            drift={"configs/capture/p1.json": ["（リンクになっています）"]})
        code, _, err = run([*CHECK_ARGS, "--product", "p1"])
        self.assertEqual(code, 78)
        self.assertIn("configs/capture/p1.json", err)
        self.assertEqual(writes(fake), [])

    def test_other_drift_does_not_stop_the_named(self) -> None:
        """ほかの製品のずれは、 名指しの上書きを止めない（残るずれとして出す）。"""
        fake = self.fake

        def files(names, dry, overwrite):
            if names == ("p1", "p2"):
                return core_testing.ProductFiles(drift={"configs/capture/p2.json": ["gain"]},
                                                 overwritten=["configs/capture/p1.json"])
            return core_testing.ProductFiles(overwritten=["configs/capture/p1.json"])
        fake.files = files
        code, out, _ = run([*CHECK_ARGS, "--product", "p1"])
        self.assertEqual(code, 0)
        self.assertIn("configs/capture/p2.json: gain", out)
        self.assertEqual([c[2] for c in writes(fake)], [("p1",)])

    def test_refusals_from_the_parts(self) -> None:
        for exc, code in ((core_testing.RecipeError("試験"), 78), (core_testing.AssemblyError("試験"), 1),
                          (OSError("試験"), 1)):
            with self.subTest(exc=type(exc).__name__):
                self.fake.recipe_assembly.product_files = mock.Mock(side_effect=exc)
                got, _, err = run([*CHECK_ARGS, "--product", "p1"])
                self.assertEqual(got, code)
                self.assertIn("止めます", err)

    def test_relative_paths_become_absolute(self) -> None:
        """部品の重なりの照らしと判定の venv に、 絶対の道で渡す（流す所からの相対を絶対にする）。"""
        code, _, err = run(["overwrite", "--recipes", "repo/recipes", "--machine", "machine.yaml", "--config-root",
                            "config", "--check"])
        self.assertEqual(code, 0, err)
        req = self.fake.calls[4][1]
        for p in (req.repo, req.recipes, req.machine_path, req.config_root, req.ai_python):
            self.assertTrue(p.is_absolute(), p)
        self.assertEqual(req.recipes, Path("repo/recipes").absolute())
        self.assertEqual(req.repo, Path("repo").absolute())
        self.assertEqual(req.ai_python, Path(".venvs/ai/bin/python").absolute())
        self.fake.calls.clear()
        code, _, err = run([*CHECK_ARGS, "--venvs", "venvs", "--check"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.fake.calls[4][1].ai_python, Path("venvs/ai/bin/python").absolute())


class CommandTest(unittest.TestCase):
    """ずれを直す命令は `drift.py` へ渡し、 起動の土台へは渡さない。 `doctor` は `drift.py` を読み込まない。"""

    def test_the_names(self) -> None:
        self.assertEqual(cli.DRIFT_COMMANDS, ("draft", "overwrite"))
        self.assertEqual(set(cli.DRIFT_COMMANDS) & set(cli.LAUNCH_COMMANDS), set())

    def test_they_go_to_drift_not_to_the_base(self) -> None:
        for argv in (["draft", "--machine", MACHINE, "--product", "p1"], [*CHECK_ARGS, "--check"]):
            with self.subTest(argv=argv[0]), core_testing.installed() as fake:
                from case_package import drift
                with mock.patch.object(drift, "main", return_value=78) as m:
                    self.assertEqual(cli.main(list(argv)), 78)
                m.assert_called_once_with(argv)
                self.assertNotIn("main", fake.names())        # 起動の土台の main は呼ばない

    def test_the_list_shows_them(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out), self.assertRaises(SystemExit):
            cli.main(["--help"])
        for name in cli.DRIFT_COMMANDS:
            self.assertIn(name, out.getvalue())


if __name__ == "__main__":
    unittest.main()
