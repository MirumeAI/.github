"""製品のパッケージ（`src/`）と試しの道具のコード（`experiments/`）が Core のモジュールを、 公開の面の表の物のほかに読み込まないこと。

決まり（MirumeAI/development-docs の `03_customer_development/customer_specific_development.md` の「Core の入口」）:
Core の内部を直に import しない。 使うのは各 Core の `docs/public_api.md` の公開の面と差し込みの群だけ。 表は Core（親の
パッケージ）ごとに `<親> → <モジュール> → 公開の名前` の形で持ち、 置き場ごとに受ける表を決める（`PLACES`）。 骨組みが使うのは、
撮像側の起動の土台（`product_launch`）と組み立ての部品（`recipe_assembly`）だけなので（`launch.py`・`assembly.py`・`drift.py`）、
`src/` の表（`SRC_FACES`）は撮像側の表（`PUBLIC`）だけ。 試しの道具のコード（`experiments/<Issue 番号>/`。
MirumeAI/development-docs#1214 の 2026-12-22 の利用者の決定 1-a・2-a）の表（`EXPERIMENT_FACES`）も、 始めは同じ物。
表の物を `from <親> import <モジュール> [as <別名>]` の形で読み込み、 別名の後に表の名前だけを書く（`<別名>.<名前>`）ことを
受け、 ほかの次を断る:

  ・Core のモジュールの `import`・`from … import`（表の外のモジュール・ほかの形・表の外の名前・別名をそのまま使うこと）
  ・名前を後から決めて読み込む仕組み（`importlib`・`runpy`・`pkgutil` の読み込み、 `exec`・`eval`・`compile`・
    `__import__` の呼び出し、 `sys.path`・`sys.modules` に触れること〔別名の `sys`・`from sys import *` も〕）
  ・Core のモジュールの名前を書いた文字（`-m` で起こす形と `モジュール:属性` の形を含む）

もう 1 つ、 `doctor` と `--version` が Core と起動の命令のモジュールを読み込まないことを、 動かして照らす（Core の無い
環境でも、 Core の版の確かめに使えるように）。 公開の面のほかの物を使うときは、 その Core の `docs/public_api.md` にある
名前だけを、 使う Pull Request で、 使う置き場の表に足す（判定側〔`mirumeai_gdm_inspection`〕の「Python の部品」の物は、
親ごと足す）。 `experiments/` が無い Repository では、 その置き場は照らす物が無いだけで通る。
"""
from __future__ import annotations

import ast
import importlib
import importlib.abc
import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

#: Core の一番上のモジュールの名前（GDM の名前・改名の前の名前・その前の名前。 MirumeAI/development-docs#687）
CORE_TOPS = frozenset({"mirumeai_gdm_inspection_engine", "mirumeai_gdm_inspection", "mirumeai_ia", "web", "control",
                       "pdm_guard", "mirumeai_auth", "mirumeai_pdm", "pdm"})
DYNAMIC_MODULES = frozenset({"importlib", "runpy", "pkgutil"})
DYNAMIC_CALLS = frozenset({"exec", "eval", "compile", "__import__"})
SYS_TABLES = frozenset({"path", "modules"})
#: Core のモジュールの名前を頭に持つ文字（`.`・`:` で続くか、 それだけ）
CORE_NAME = re.compile(r"(?:%s)(?:[.:]|$)" % "|".join(sorted(CORE_TOPS)))

#: 撮像側の公開の面の親と、 モジュール → 公開の名前（撮像側の `docs/public_api.md` の「Python の部品」の
#: `product_launch`・`recipe_assembly` の行）。 モジュールの中のほかの名前（土台の部品のモジュールなど）は内部で、 断る
PUBLIC_PARENT = "mirumeai_gdm_inspection_engine"
PUBLIC = {
    "product_launch": frozenset({"Product", "Machine", "AssembleRequest", "Assembled", "Plan", "Refused", "Failed",
                                 "main"}),
    "recipe_assembly": frozenset({
        "RecipeError", "AssemblyError", "Parts", "Case", "MachineConfig", "ProductRecipe", "Written", "ProductFiles",
        "Draft", "load_yaml", "load_case", "load_machine", "load_products", "check_product", "profile_of",
        "machine_values", "write_configs", "product_files", "draft", "assemble", "SCHEMA_VERSION", "CASE_TOP",
        "CASE_KEYS", "CASE_HEAD", "MACHINE_TOP", "MACHINE_REQUIRED", "MACHINE_KEYS", "MACHINE_KINDS", "PORT_KEYS",
        "MACHINE_ONLY", "MACHINE_OVERRIDE", "DEV_ONLY", "ASSEMBLED", "DESIGNATIONS", "PRODUCT_TOP", "CAPTURE_KEYS",
        "NOT_IN_RECIPE_TOP", "NOT_IN_RECIPE_PATHS", "OPT_PROFILE_KEYS", "GENERATED_DOC", "RECORD"}),
}
#: 置き場ごとに受ける公開の面の表（Core の親 → モジュール → 公開の名前）。 製品のパッケージ（`src/`）は撮像側の上の表だけ
SRC_FACES = {PUBLIC_PARENT: PUBLIC}
#: 試しの道具のコード（`experiments/`）が受ける表。 始めは製品のパッケージと同じ物。 判定側の公開の面（判定側の
#: `docs/public_api.md` の「Python の部品」の `mirumeai_gdm_inspection.runtime` など）は、 使う Pull Request で、 そこにある
#: 名前だけを親ごと `"mirumeai_gdm_inspection": {"<モジュール>": frozenset({...})}` の形でここに足す（表の試験も一緒に直す）
EXPERIMENT_FACES = {PUBLIC_PARENT: PUBLIC}
#: 照らす置き場（根からの道）→ そこで受ける表。 置き場が無い Repository では、 その置き場は照らす物が無いだけ
PLACES = {"src": SRC_FACES, "experiments": EXPERIMENT_FACES}
#: 起動の命令と組み立て器と、 ずれを直す命令のモジュール（起動の土台と組み立ての部品を読み込む。 `doctor` は読み込まない）
LAUNCH_MODULES = ("case_package.launch", "case_package.assembly", "case_package.drift")


def _docstrings(tree) -> "set[int]":
    """説明の文字（モジュール・クラス・関数の頭の文字）の id。 名前の説明を断らないため。"""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                out.add(id(first.value))
    return out


def _public_imports(tree, faces) -> "dict[str, frozenset[str]]":
    """表の形で読み込んだ公開の面の別名 → 書いてよい名前。"""
    bound: "dict[str, frozenset[str]]" = {}
    for n in ast.walk(tree):
        if _is_public_import(n, faces):
            for a in n.names:
                bound[a.asname or a.name] = faces[n.module][a.name]
    return bound


def _is_public_import(n, faces) -> bool:
    """`from <表の親> import <その親の表のモジュール> [as <別名>]`（並べて書いてもよい）か。"""
    return isinstance(n, ast.ImportFrom) and n.level == 0 and n.module in faces and bool(n.names) \
        and all(a.name in faces[n.module] for a in n.names)


def problems(text: str, faces: "dict[str, dict[str, frozenset[str]]]" = SRC_FACES) -> "list[str]":
    """源の中で断る所（`<中身>:<行>`。 行の順）。 受けるのは faces（置き場の表。 既定は製品のパッケージの表）の物だけ。"""
    tree = ast.parse(text)
    docs = _docstrings(tree)
    bound = _public_imports(tree, faces)
    named: "set[int]" = set()                   # 別名の後に表の名前を書いた所（別名の Name の id）
    found: "list[tuple[int, str]]" = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in bound:
            named.add(id(n.value))
            if n.attr not in bound[n.value.id]:
                found.append((n.lineno, f"{n.value.id}.{n.attr}"))
    for n in ast.walk(tree):
        if _is_public_import(n, faces):
            continue
        if isinstance(n, ast.Name) and n.id in bound and id(n) not in named:
            found.append((n.lineno, f"{n.id} をそのまま使う"))
        elif isinstance(n, ast.Import):
            for a in n.names:
                top = a.name.split(".")[0]
                if top in CORE_TOPS or top in DYNAMIC_MODULES:
                    found.append((n.lineno, f"import {a.name}"))
                elif a.name == "sys" and a.asname:
                    found.append((n.lineno, "import sys as"))
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            top = n.module.split(".")[0]
            if top in CORE_TOPS or top in DYNAMIC_MODULES:
                found.append((n.lineno, f"from {n.module}"))
            elif n.module == "sys" and any(a.name in SYS_TABLES or a.name == "*" for a in n.names):
                found.append((n.lineno, "from sys"))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC_CALLS:
            found.append((n.lineno, f"{n.func.id}()"))
        elif isinstance(n, ast.Attribute) and n.attr in SYS_TABLES and isinstance(n.value, ast.Name) \
                and n.value.id == "sys":
            found.append((n.lineno, f"sys.{n.attr}"))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs \
                and CORE_NAME.match(n.value.strip()):
            found.append((n.lineno, repr(n.value)))
    return [f"{what}:{line}" for line, what in sorted(found, key=lambda x: x[0])]


def place_hits(root: Path, place: str) -> "tuple[int, list[str]]":
    """置き場（根からの道）の下の .py の数（下の dir も）と、 その置き場の表で断る所（`<根からの道> <中身>:<行>`）。
    置き場が無ければ `(0, [])`。"""
    base = root / place
    files = sorted(base.rglob("*.py")) if base.is_dir() else []
    faces = PLACES[place]
    return len(files), [f"{f.relative_to(root).as_posix()} {hit}" for f in files
                        for hit in problems(f.read_text(encoding="utf-8"), faces)]


def _watched(name: str) -> bool:
    return name.split(".")[0] in CORE_TOPS or name in LAUNCH_MODULES


class _Refuse(importlib.abc.MetaPathFinder):
    """Core と起動の命令のモジュールを読み込もうとしたら、 名前を残して断る見張り。"""

    def __init__(self) -> None:
        self.asked: "list[str]" = []

    def find_spec(self, name, path=None, target=None):
        if _watched(name):
            self.asked.append(name)
            raise ImportError(f"試験の見張りが断りました: {name}")
        return None


class NoCoreImportTest(unittest.TestCase):

    def test_src_reads_no_core_module(self) -> None:
        count, found = place_hits(ROOT, "src")
        self.assertTrue(count)
        self.assertEqual(found, [], "製品のパッケージが Core のモジュールを、 公開の面の表の外で読み込む（か、 読み込みうる"
                                    "形を使う）")

    def test_experiments_read_no_core_module(self) -> None:
        """試しの道具のコード（`experiments/<Issue 番号>/` の下の .py）も、 試しの表の外で Core を読み込まない。 置き場が
        無い・.py が無い Repository では、 照らす物が無いだけで通る。"""
        _, found = place_hits(ROOT, "experiments")
        self.assertEqual(found, [], "試しの道具のコードが Core のモジュールを、 公開の面の表の外で読み込む（か、 読み込み"
                                    "うる形を使う）")

    def test_the_places_are_read_with_their_tables(self) -> None:
        """置き場ごとに、 下の .py を全部（下の dir も）その置き場の表で照らす。 置き場が無ければ照らす物が無い（拾い方か
        表の当て方を壊すと、 上の照らしが黙って緩む）。"""
        self.assertEqual(set(PLACES), {"src", "experiments"})
        self.assertIs(PLACES["src"], SRC_FACES)
        self.assertIs(PLACES["experiments"], EXPERIMENT_FACES)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(place_hits(root, "experiments"), (0, []))
            exp = root / "experiments"
            (exp / "12" / "tool").mkdir(parents=True)
            (exp / "README.md").write_text("from mirumeai_gdm_inspection import runtime\n", encoding="utf-8")
            (exp / "12" / "run.py").write_text("from mirumeai_gdm_inspection_engine import recipe_assembly as ra\n"
                                               "CASE = ra.load_case\n", encoding="utf-8")
            (exp / "12" / "tool" / "judge.py").write_text("from mirumeai_gdm_inspection import runtime\n"
                                                          "OPEN = runtime.open_runner\n", encoding="utf-8")
            (exp / "12" / "tool" / "inner.py").write_text("from mirumeai_gdm_inspection_engine.recipe_assembly "
                                                          "import load_case\n", encoding="utf-8")
            count, found = place_hits(root, "experiments")
            self.assertEqual(count, 3)
            self.assertEqual([h.rsplit(":", 1)[0] for h in found],
                             ["experiments/12/tool/inner.py from mirumeai_gdm_inspection_engine.recipe_assembly",
                              "experiments/12/tool/judge.py from mirumeai_gdm_inspection"])
            # 置き場の表で照らす: 試しの表に判定側を足しても、 製品のパッケージの置き場は今の表のまま断る
            (root / "src" / "pkg").mkdir(parents=True)
            (root / "src" / "pkg" / "judge.py").write_bytes((exp / "12" / "tool" / "judge.py").read_bytes())
            wider = {**EXPERIMENT_FACES, "mirumeai_gdm_inspection": {"runtime": frozenset({"open_runner"})}}
            with mock.patch.dict(PLACES, {"experiments": wider}):
                self.assertEqual([h.rsplit(":", 1)[0] for h in place_hits(root, "experiments")[1]],
                                 ["experiments/12/tool/inner.py from mirumeai_gdm_inspection_engine.recipe_assembly"])
                self.assertEqual([h.rsplit(":", 1)[0] for h in place_hits(root, "src")[1]],
                                 ["src/pkg/judge.py from mirumeai_gdm_inspection"])

    def test_the_tables_of_each_place(self) -> None:
        """置き場ごとの表を決めた形と照らす（試しの道具のコードの表に Core かモジュールを足すと、 上の照らしが黙って緩む）。
        足すのは、 その Core の `docs/public_api.md` にある物だけを、 使う Pull Request で（この試験も一緒に直す）。"""
        self.assertEqual(SRC_FACES, {"mirumeai_gdm_inspection_engine": PUBLIC})
        self.assertEqual(EXPERIMENT_FACES, {"mirumeai_gdm_inspection_engine": PUBLIC})

    def test_a_table_holds_each_core(self) -> None:
        """表は Core（親）ごとに持て、 読み込みは親の表で照らす（判定側を足す Pull Request の形）。 親の表に無いモジュールと、
        ほかの親の表のモジュールを取り違えて受けない。"""
        judge = {"runtime": frozenset({"open_runner"})}
        faces = {**EXPERIMENT_FACES, "mirumeai_gdm_inspection": judge}
        src = ("from mirumeai_gdm_inspection import runtime\n"
               "from mirumeai_gdm_inspection_engine import product_launch\n"
               "OPEN = runtime.open_runner\n"
               "P = product_launch.Product\n")
        self.assertEqual(problems(src, faces), [])
        self.assertEqual([h.rsplit(":", 1)[0] for h in problems(src)],
                         ["from mirumeai_gdm_inspection"])
        bad = ("from mirumeai_gdm_inspection import runtime\n"
               "X = runtime.method_of\n"
               "from mirumeai_gdm_inspection import product_launch\n"
               "from mirumeai_gdm_inspection_engine import runtime as r\n")
        self.assertEqual([h.rsplit(":", 1)[0] for h in problems(bad, faces)],
                         ["runtime.method_of", "from mirumeai_gdm_inspection", "from mirumeai_gdm_inspection_engine"])

    def test_the_table_of_core_names(self) -> None:
        """名前の表を決めた集合と照らす（表から名前を消すと、 上の照らしが黙って緩む）。"""
        self.assertEqual(CORE_TOPS, {"mirumeai_gdm_inspection_engine", "mirumeai_gdm_inspection", "mirumeai_ia",
                                     "web", "control", "pdm_guard", "mirumeai_auth", "mirumeai_pdm", "pdm"})

    def test_the_table_of_public_names(self) -> None:
        """公開の面の表を決めた形と照らす（表にモジュールか名前を足すと、 上の照らしが黙って緩む）。 足すのは、 撮像側の
        `docs/public_api.md` にある物だけを、 使う Pull Request で（この試験も一緒に直す）。"""
        self.assertEqual(PUBLIC_PARENT, "mirumeai_gdm_inspection_engine")
        self.assertEqual(set(PUBLIC), {"product_launch", "recipe_assembly"})
        self.assertEqual(PUBLIC["product_launch"], {"Product", "Machine", "AssembleRequest", "Assembled", "Plan",
                                                    "Refused", "Failed", "main"})
        self.assertEqual(len(PUBLIC["recipe_assembly"]), 41)
        names = set().union(*PUBLIC.values())
        self.assertEqual([n for n in names if n.startswith("_")], [])
        # 公開の面のモジュールが読み込む内部の部品（土台の部品のモジュール・設定の読み方）は、 表に入れない
        self.assertEqual(names & {"children", "code_places", "cores", "installed_places", "places", "units", "launch",
                                  "auth_paths", "profiles", "product_launch"}, set())

    def test_the_public_face_is_read_by_its_names(self) -> None:
        """表の形の読み込みと、 別名の後の表の名前は受ける。 表の外の名前・別名をそのまま使うこと・ほかの読み込みの形は
        断る（受け方を広げると、 内部の部品が公開の面のモジュール越しに読める）。"""
        ok = ("from mirumeai_gdm_inspection_engine import product_launch\n"
              "from mirumeai_gdm_inspection_engine import recipe_assembly as ra\n"
              "PARTS = ra.Parts(dist='x', names={})\n"
              "def assemble(req: product_launch.AssembleRequest) -> product_launch.Assembled:\n"
              "    return ra.assemble(req, ra.load_case(req.recipes, PARTS), ra.load_machine(req.machine_path))\n"
              "READ = ra.MachineConfig.for_launch\n"
              "P = product_launch.Product(name='x', read_machine=READ, assemble=assemble, core_ranges={})\n")
        self.assertEqual(problems(ok), [])
        bad = ("from mirumeai_gdm_inspection_engine import product_launch, recipe_assembly as ra\n"
               "X = product_launch.children\n"
               "Y = ra.places.check_dirs\n"
               "Z = ra\n"
               "W = getattr(product_launch, 'cores')\n"
               "from mirumeai_gdm_inspection_engine import launch\n"
               "from mirumeai_gdm_inspection_engine import product_launch, web\n"
               "from mirumeai_gdm_inspection_engine import *\n"
               "from mirumeai_gdm_inspection_engine.product_launch import Product\n"
               "import mirumeai_gdm_inspection_engine.recipe_assembly\n"
               "from mirumeai_gdm_inspection_engine.recipe_assembly import load_case as product_launch\n")
        got = [h.rsplit(":", 1)[0] for h in problems(bad)]
        self.assertEqual(got, ["product_launch.children", "ra.places", "ra をそのまま使う",
                               "product_launch をそのまま使う", "from mirumeai_gdm_inspection_engine",
                               "from mirumeai_gdm_inspection_engine", "from mirumeai_gdm_inspection_engine",
                               "from mirumeai_gdm_inspection_engine.product_launch",
                               "import mirumeai_gdm_inspection_engine.recipe_assembly",
                               "from mirumeai_gdm_inspection_engine.recipe_assembly"])

    def test_doctor_reads_no_core(self) -> None:
        """`doctor` と `--version`（と命令の無いとき）は、 Core と起動の命令のモジュールを読み込まない。 製品のパッケージを
        読み込み直し、 その名前を読み込もうとしたら断る見張りを置いて流す（Core が入っていてもいなくても同じに照らす）。"""
        watch = _Refuse()
        own = [m for m in sys.modules if m == "case_package" or m.startswith("case_package.")]
        out = io.StringIO()
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "meta_path", [watch, *sys.meta_path]):
            for m in own:
                del sys.modules[m]
            cli = importlib.import_module("case_package.cli")
            with redirect_stdout(out), redirect_stderr(out):
                cli.main(["doctor"])
                cli.main(["doctor", "--judge-venv"])
                self.assertEqual(cli.main([]), 2)
                with self.assertRaises(SystemExit):
                    cli.main(["--version"])
            loaded = sorted(m for m in sys.modules if _watched(m))
        self.assertEqual(watch.asked, [], out.getvalue()[-600:])
        self.assertEqual(loaded, [])

    def test_the_watch_sees_a_launch_import(self) -> None:
        """見張りは、 起動の命令のモジュールと Core の読み込みを拾う（拾い方を壊すと、 上の照らしが黙って緩む）。"""
        watch = _Refuse()
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "meta_path", [watch, *sys.meta_path]):
            for name in (*LAUNCH_MODULES, "mirumeai_gdm_inspection_engine.product_launch", "pdm_guard.app"):
                sys.modules.pop(name, None)
                with self.subTest(name=name), self.assertRaises(ImportError):
                    importlib.import_module(name)
        self.assertEqual(watch.asked, [*LAUNCH_MODULES, "mirumeai_gdm_inspection_engine", "pdm_guard"])

    def test_the_reader_sees_the_known_ways(self) -> None:
        """断る形ごとに拾える（拾い方を壊すと、 上の照らしが黙って緩む）。 表のすべての名前を見本に入れる。"""
        src = ("'''説明の文字は mirumeai_ia.web を書いてもよい'''\n"
               "import mirumeai_ia.web.main\n"
               "from pdm import runtime\n"
               "import web.main\n"
               "from control.inspection import result\n"
               "import pdm_guard.app\n"
               "import mirumeai_auth\n"
               "from mirumeai_pdm import runtime\n"
               "import mirumeai_gdm_inspection_engine.launch\n"
               "from mirumeai_gdm_inspection import runtime\n"
               "import importlib\n"
               "from runpy import run_module\n"
               "import sys as s\n"
               "from sys import modules\n"
               "__import__('x')\n"
               "exec('x = 1')\n"
               "import sys\n"
               "sys.path.append('/x')\n"
               "CMD = ['python', '-m', 'mirumeai_ia.launch']\n"
               "APP = 'pdm_guard.app:app'\n"
               "CMD2 = ['python', '-m', 'mirumeai_gdm_inspection_engine.launch']\n"
               "NEAR = 'mirumeai_gdm_inspection_enginex'\n"
               "import pdmx\n"
               "NAME = 'webhook'\n"
               "from sys import argv\n")
        got = [h.rsplit(":", 1)[0] for h in problems(src)]
        self.assertEqual(got, ["import mirumeai_ia.web.main", "from pdm", "import web.main", "from control.inspection",
                               "import pdm_guard.app", "import mirumeai_auth", "from mirumeai_pdm",
                               "import mirumeai_gdm_inspection_engine.launch", "from mirumeai_gdm_inspection",
                               "import importlib",
                               "from runpy", "import sys as", "from sys", "__import__()", "exec()", "sys.path",
                               "'mirumeai_ia.launch'", "'pdm_guard.app:app'",
                               "'mirumeai_gdm_inspection_engine.launch'"])
        tops = {g.split()[-1].split(".")[0] for g in got if g.startswith(("import ", "from "))}
        self.assertTrue(CORE_TOPS <= tops, CORE_TOPS - tops)


if __name__ == "__main__":
    unittest.main()
