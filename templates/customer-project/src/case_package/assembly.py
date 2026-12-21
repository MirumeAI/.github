"""組み立て器（レシピ `recipes/` と 1 つの機体の設定から、 撮像側が読む設定を作る）の骨組み。

共通の部分（守って読む・鍵の表と値の形の照らし・書き方・起動の土台へのつなぎ）は、 撮像側の Core の組み立ての部品
`mirumeai_gdm_inspection_engine.recipe_assembly` が持つ。 ここには案件の分（部品の名指しの宣言 `PARTS` と、 案件だけの
照らし `check_case`）だけを書き、 部品の確かめを写さない。 形と守りの正本は撮像側の `docs/public_api.md` の「組み立ての
部品」、 レシピと機体の設定の形の正本は MirumeAI/development-docs の `03_customer_development/recipes_and_machines.md`。

- 組み立て器は、 起動の命令（`launch.py`）が起動の土台に渡す口で、 土台が `serve` の中で呼ぶ（何も書かない dry の後に
  書く）。 単独の命令は持たない（上書きの命令 `overwrite` が、 上書きの前の照らしに何も書かずに流す。 `drift.py`）
- 新しい形（`recipes/case.yaml` と機体の設定）を当てるかは、 案件ごとに人が決める。 `recipes/case.yaml` が無いうちは、
  部品が読めずに止まり、 土台は起動しない（`README.md` の「始め方」）
- 部品がまだ持たない照らし（撮像側の `docs/public_api.md` の「この版の部品が持たない守り」）が要る案件は、
  `check_case` に足す。 断るときは `ra.RecipeError`（値を文に入れない。 鍵の道と理由だけ）
- Core の内部は import しない。 使うのは組み立ての部品と起動の土台の公開の名前だけ（`tests/product/test_no_core_import.py`）
"""
from __future__ import annotations

from pathlib import Path

from mirumeai_gdm_inspection_engine import product_launch
from mirumeai_gdm_inspection_engine import recipe_assembly as ra

from case_package.cli import PROG

#: 部品の名指しの宣言（製品の配布物の名前と、 名指しの鍵〔`extra_checks`・`extract_methods`・`web_extensions`〕ごとの、
#: この製品のパッケージが群に登録した名前）。 群に部品を登録したら（`pyproject.toml` の entry points）、 同じ Pull Request
#: で名前をここに足す。 宣言に無い名指しは、 部品が断る
PARTS = ra.Parts(dist=PROG, names={})


def check_case(case: ra.Case, machine: ra.MachineConfig, products: tuple[ra.ProductRecipe, ...]) -> None:
    """案件だけの照らし（読んだ後・書く前）。 雛形には無い。 断るときは `ra.RecipeError`。"""


def assemble(req: product_launch.AssembleRequest) -> product_launch.Assembled:
    """起動の土台の組み立て器の口（`Product.assemble`）。 読む → 案件だけの照らし → 部品が書く（`req.dry` なら書かない）。"""
    case = ra.load_case(req.recipes, PARTS)
    machine = ra.load_machine(req.machine_path)
    products = ra.load_products(req.recipes)
    check_case(case, machine, products)
    return ra.assemble(req, case, machine, products)


def read_machine(path: Path) -> product_launch.Machine:
    """起動の土台の機体の設定を読む口（`Product.read_machine`）。 部品が守って読み、 照らす。"""
    return ra.load_machine(path).for_launch()
