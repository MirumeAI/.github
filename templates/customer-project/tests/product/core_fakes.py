"""撮像側の Core の起動の土台（`product_launch`）と組み立ての部品（`recipe_assembly`）の、 同じ口の小さな偽物。

案件の製品の試験は、 Core の部品をこの偽物に置き換え、 案件の分（製品の宣言・差し込みの口・案件だけの照らし）だけを照らす
（MirumeAI/development-docs#1032 の 2026-12-18 の利用者の決定 3。 決まりの正本は development-docs の
`03_customer_development/customer_specific_development.md` の「案件の試験と Core」）。 土台と部品そのものの振る舞いは撮像側の
Core の試験に任せ、 本物の Core と組んだ確かめは、 組を進めて起こし直すときの止める前の照らし（`serve --check`）で行う。

- 偽物が持つのは、 骨組み（`launch.py`・`assembly.py`・`drift.py`）が使う名前と口の形（項目の名前と既定・引数の並び）だけ。
  呼ばれた物を `Fakes.calls` に残し、 答えは `Fakes` の属性で替えられる。 Core のコードを写さず、 Core のモジュールを読み込まない
- 口の形は、 撮像側の `docs/public_api.md` の「製品の起動の土台」「組み立ての部品」の表と例に合わせる（`versions.yaml` で
  選んだ版の公開の面。 骨組みが呼ぶ口がそろった版〔`cores.py` の `BASE_SINCE`〕の形）。 Core の版を上げて口が変わったら、
  同じ Pull Request でここも直す（撮像側 v0.28.0 で `AssembleRequest.ai_python` と `Case.parts` を足した。 MirumeAI/.github#699）
- 案件が土台と部品のほかの口（`precheck`・`ui_app`・`Plan`・`profile_of` など）を使うときは、 ここに同じ形で足す
- 使うのは、 `versions.yaml` で約束の配布物のある版（v0.25.0 から）を選ぶまで（試験は選び手 `core_testing.py` から使う。
  選んだ後は撮像側の約束の配布物の偽物。 MirumeAI/.github#648）。 全部の案件が移るまで残す（MirumeAI/development-docs#1242
  の A3 の決まり: 2 つ先の MINOR 以上で外す）
"""
from __future__ import annotations

import sys
import types
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Mapping, Sequence
from unittest import mock

#: 偽物を置く名前（撮像側の公開の面のモジュール）
PARENT = "mirumeai_gdm_inspection_engine"
LAUNCH = f"{PARENT}.product_launch"
ASSEMBLY = f"{PARENT}.recipe_assembly"
#: 骨組みの、 起動の土台と組み立ての部品を読み込むモジュール（偽物を入れた中で読み込み直す）
CASE_MODULES = ("case_package.launch", "case_package.assembly", "case_package.drift")


# ---------------------------------------------------------------------------- 起動の土台（product_launch）の口

class Refused(Exception):
    """決まりで断った（土台の終了コード 78）。"""


class Failed(Exception):
    """起動できない（土台の終了コード 1）。"""


@dataclass(frozen=True)
class Machine:
    kind: str
    work_root: Path
    ui_port: int
    gdm_port: int
    data_root: "Path | None" = None
    dataset: "str | None" = None
    weights_root: "Path | None" = None
    symbol: "str | None" = None


@dataclass(frozen=True)
class AssembleRequest:
    repo: Path
    recipes: Path
    machine_path: Path
    config_root: Path
    machine: Machine
    dry: bool
    #: 判定の venv の python（撮像側 v0.28.0 から。 組み立ての部品が判定側の表に問う。 起動の土台が渡す。 MirumeAI/.github#699）
    ai_python: "Path | None" = None


@dataclass(frozen=True)
class Assembled:
    profile: Path
    foreign: "tuple[str, ...]" = ()
    drift: "tuple[str, ...]" = ()
    written: "tuple[str, ...]" = ()
    changed: "tuple[str, ...]" = ()


@dataclass(frozen=True)
class Product:
    """製品の宣言と差し込みの口（項目の名前と既定は土台と同じ。 知らない項目を渡すと TypeError）。"""
    name: str
    read_machine: Callable
    assemble: Callable
    core_ranges: Mapping
    ui_app: "str | None" = None
    precheck: "Callable | None" = None
    child_selection: "Callable | None" = None
    record_items: "Callable | None" = None
    units: "tuple[str, ...]" = ()
    installed_check: "Callable | None" = None
    pass_env: "tuple[str, ...]" = ()


# ---------------------------------------------------------------------------- 組み立ての部品（recipe_assembly）の口

class RecipeError(ValueError):
    """レシピか機体の設定が決まりに合わない。"""


class AssemblyError(RuntimeError):
    """書けない（書いたと確かめられない設定など）。"""


@dataclass(frozen=True)
class Parts:
    dist: str
    names: "Mapping[str, Sequence[str]]" = field(default_factory=dict)


@dataclass(frozen=True)
class Case:
    name: str
    title: "str | None"
    description: "str | None"
    profile: dict
    #: `load_case` に渡した部品の名指しの宣言（撮像側 v0.28.0 から）
    parts: "Parts | None" = None


@dataclass(frozen=True)
class MachineConfig:
    path: Path
    symbol: str
    kind: str
    work_root: Path
    weights_root: "Path | None"
    ui_port: int
    gdm_port: int
    extra_origins: "tuple[str, ...]"
    profile: dict

    def for_launch(self) -> Machine:
        """偽物の値（同じ名前の項目を写すだけ。 本物の組み方は撮像側の試験が照らす）。"""
        return Machine(kind=self.kind, work_root=self.work_root, ui_port=self.ui_port, gdm_port=self.gdm_port,
                       weights_root=self.weights_root, symbol=self.symbol)


@dataclass(frozen=True)
class ProductRecipe:
    name: str
    capture: dict
    extract: "dict | None"
    judge: "dict | None"


@dataclass
class ProductFiles:
    written: "list[str]" = field(default_factory=list)
    drift: "dict[str, list[str]]" = field(default_factory=dict)
    overwritten: "list[str]" = field(default_factory=list)
    backups: "list[Path]" = field(default_factory=list)


@dataclass(frozen=True)
class Draft:
    doc: dict
    left_out: "tuple[str, ...]" = ()


# ---------------------------------------------------------------------------- 偽物のモジュール

class Fakes:
    """偽物の 2 つのモジュール（`product_launch`・`recipe_assembly`）と、 呼ばれた物の記録（`calls`。 呼ばれた順の
    `(口の名前, 引数…)`）。 答え（`code`・`case`・`machine`・`products`・`assembled`・`drafted`・`files`）は属性で替えられる。
    `files` は `product_files` の答えを返す関数（渡された製品の名前の並び・`dry`・`overwrite` を受ける）。"""

    def __init__(self) -> None:
        self.calls: "list[tuple]" = []
        #: 土台の `main` が返す終了コード
        self.code = 0
        self.case = Case(name="case-a", title=None, description=None, profile={})
        self.machine = MachineConfig(path=Path("/fake/machine.yaml"), symbol="dev", kind="dev",
                                     work_root=Path("/fake/work"), weights_root=None, ui_port=18080, gdm_port=18081,
                                     extra_origins=(), profile={})
        self.products: "tuple[ProductRecipe, ...]" = ()
        self.assembled = Assembled(profile=Path("/fake/config/configs/profiles/case-a.json"))
        self.drafted = Draft(doc={"schema_version": 1, "product": "p1", "capture": {}})
        self.files: "Callable[[tuple[str, ...], bool, tuple[str, ...]], ProductFiles]" = \
            lambda names, dry, overwrite: ProductFiles()
        self.product_launch = _module(LAUNCH, Product=Product, Machine=Machine, AssembleRequest=AssembleRequest,
                                      Assembled=Assembled, Refused=Refused, Failed=Failed, main=self._main)
        self.recipe_assembly = _module(ASSEMBLY, RecipeError=RecipeError, AssemblyError=AssemblyError, Parts=Parts,
                                       Case=Case, MachineConfig=MachineConfig, ProductRecipe=ProductRecipe,
                                       ProductFiles=ProductFiles, Draft=Draft,
                                       load_case=self._load_case, load_machine=self._load_machine,
                                       load_products=self._load_products, assemble=self._assemble,
                                       product_files=self._product_files, draft=self._draft)

    def names(self) -> "list[str]":
        """呼ばれた口の名前（順に）。"""
        return [c[0] for c in self.calls]

    # 起動の土台
    def _main(self, argv: "Sequence[str]", product: Product, runner_env: "Mapping[str, str]") -> int:
        self.calls.append(("main", list(argv), product, runner_env))
        return self.code

    # 組み立ての部品
    def _load_case(self, recipes, parts: Parts) -> Case:
        self.calls.append(("load_case", recipes, parts))
        return self.case

    def _load_machine(self, path) -> MachineConfig:
        self.calls.append(("load_machine", path))
        return self.machine

    def _load_products(self, recipes) -> "tuple[ProductRecipe, ...]":
        self.calls.append(("load_products", recipes))
        return self.products

    def _assemble(self, request: AssembleRequest, case: Case, machine: MachineConfig,
                  products: "Sequence[ProductRecipe]" = ()) -> Assembled:
        self.calls.append(("assemble", request, case, machine, products))
        return self.assembled

    def _product_files(self, work_root, products: "Sequence[ProductRecipe]", *, dry: bool = False,
                       overwrite: "Sequence[str]" = (), backup_root=None) -> ProductFiles:
        names = tuple(p.name for p in products)
        self.calls.append(("product_files", work_root, names, dry, tuple(overwrite), backup_root))
        return self.files(names, dry, tuple(overwrite))

    def _draft(self, work_root, name: str) -> Draft:
        self.calls.append(("draft", work_root, name))
        return self.drafted


def _module(name: str, **items) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__dict__.update(items)
    return mod


def _forget() -> None:
    """骨組みのモジュールを読み込み直せるようにする（読み込んだ物と、 包みの同じ名前の属性を外す）。"""
    for name in CASE_MODULES:
        sys.modules.pop(name, None)
        package, _, attr = name.rpartition(".")
        if package in sys.modules:
            vars(sys.modules[package]).pop(attr, None)


@contextmanager
def installed() -> Iterator[Fakes]:
    """偽物を撮像側の公開の面の名前で入れる。 中で読み込んだ骨組み（`launch.py`・`assembly.py`・`drift.py`）は偽物を使う。
    出るときに元に戻し、 骨組みのモジュールも外す（偽物を読んだ物を、 ほかの試験に残さない）。"""
    fakes = Fakes()
    parent = _module(PARENT, product_launch=fakes.product_launch, recipe_assembly=fakes.recipe_assembly)
    with mock.patch.dict(sys.modules, {PARENT: parent, LAUNCH: fakes.product_launch,
                                       ASSEMBLY: fakes.recipe_assembly}):
        _forget()
        try:
            yield fakes
        finally:
            _forget()
