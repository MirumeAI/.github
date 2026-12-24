"""撮像側の Core の起動の土台（`product_launch`）と組み立ての部品（`recipe_assembly`）の偽物の選び手。

案件の製品の試験は、 Core の部品を偽物に置き換え、 案件の分（製品の宣言・差し込みの口・案件だけの照らし）だけを照らす
（MirumeAI/development-docs#1032 の 2026-12-18 の利用者の決定 3。 決まりの正本は development-docs の
`03_customer_development/customer_specific_development.md` の「案件の試験と Core」）。 偽物の出どころは `versions.yaml` で
決める（MirumeAI/.github#648。 2026-12-25 の利用者の決定 58）:

- **撮像側に約束の配布物のある版（v0.25.0 から）を選んだとき**: その版の撮像側の約束の配布物の偽物
  （`mirumeai_gdm_inspection_engine_contract.testing`）。 Core が本体と同じ版で配る物で、 名前・欄・既定・鍵の表が本物と同じ
  なので、 骨組みが選んだ版の口の形に合うかも照らせる。 選んだ各 Core の約束の配布物（判定側も、 その版を選んだら）が
  読めなければ、 偽物に戻さずに止める（`ContractMissing`。 約束の配布物で照らす試験を、 雛形の偽物で通さない）。 入れ方は、
  検査では再利用 workflow の製品の job（入力 `run-product-tests`。 正本の検査の道具が束を `versions.yaml` の
  `sha256sums_sha256` から照らして入れる）、 手元では選んだ版の束の `contract/` の wheel（`tests/README.md`）
- **選ぶまで（未選択と、 約束の配布物の無い前の版）**: 雛形の偽物 `core_fakes.py`（全案件が移るまで残す。
  MirumeAI/development-docs#1242 の A3 の決まり: 2 つ先の MINOR 以上で外す）

試験は `installed()` の中で骨組みのモジュール（`CASE_MODULES`）を読み込み直す。 型（`Product`・`Parts` など）はどちらの
出どころにもある名前だけを出す。 Core の内部を読み込まず、 Core のコードを写さない。
"""
from __future__ import annotations

import importlib
import re
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

try:
    import yaml
except ImportError:          # 無ければ、 versions.yaml を読む所で止まる（飛ばさない。 製品のパッケージの依存）
    yaml = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core_fakes                           # noqa: E402

#: 約束の配布物のある最初の版（両 Core の Product Release の束に `contract/` があるのは v0.25.0 から。 正本の検査の道具と
#: 版の記録の照らしの `CONTRACT_SINCE` と同じ）
CONTRACT_SINCE = (0, 25, 0)
#: `versions.yaml` の Core の節の鍵 → 約束の配布物の import の名前と配布物の名前。 撮像側を先に
CONTRACTS = {
    "gdm_inspection_engine": ("mirumeai_gdm_inspection_engine_contract", "mirumeai-gdm-inspection-engine-contract"),
    "gdm_inspection": ("mirumeai_gdm_inspection_contract", "mirumeai-gdm-inspection-contract"),
}
#: 偽物の出どころを決める Core（起動の土台と組み立ての部品を持つ撮像側）
ENGINE = "gdm_inspection_engine"
#: 骨組みの、 起動の土台と組み立ての部品を読み込むモジュール（偽物を入れた中で読み込み直す。 `core_fakes.CASE_MODULES` と同じ）
CASE_MODULES = ("case_package.launch", "case_package.assembly", "case_package.drift")
_TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")


class ContractMissing(ImportError):
    """約束の配布物のある版を選んだのに、 その約束の配布物が入っていない。"""


def contract_cores(text: str) -> "tuple[str, ...]":
    """`versions.yaml` の中身で、 約束の配布物のある版を選んだ Core の節の鍵（`CONTRACTS` の順）。 未選択（tag が null）と前の
    版は入れない。 tag の形が違えば ValueError（読み違えて偽物に戻さない）。 PyYAML が無ければ ImportError。"""
    if yaml is None:
        raise ImportError("PyYAML がありません（製品のパッケージの依存。 versions.yaml を読んで偽物を選ぶ）")
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("versions.yaml を読めません")
    out = []
    for key in CONTRACTS:
        node = data.get(key)
        tag = node.get("tag") if isinstance(node, dict) else None
        if tag is None:
            continue
        m = _TAG.fullmatch(tag) if isinstance(tag, str) else None
        if m is None:
            raise ValueError(f"versions.yaml の {key} の tag の形が違います（vX.Y.Z）")
        if tuple(int(x) for x in m.groups()) >= CONTRACT_SINCE:
            out.append(key)
    return tuple(out)


def load_contracts(chosen: "tuple[str, ...]", load: Callable = importlib.import_module) -> dict:
    """選んだ Core の約束の配布物（節の鍵 → 読み込んだパッケージ）。 入っていなければ ContractMissing。 入っているのに中が
    読めない（中の依存が無いなど）ときは、 その誤りのまま止める。"""
    out = {}
    for key in chosen:
        name, dist = CONTRACTS[key]
        try:
            out[key] = load(name)
        except ModuleNotFoundError as e:
            if e.name != name:
                raise
            raise ContractMissing(
                f"versions.yaml が約束の配布物のある版を選んだのに、 {dist} が入っていません（検査は再利用 workflow の製品の"
                " job〔入力 run-product-tests〕で流す。 手元では選んだ版の束の contract/ の wheel を入れる。 tests/README.md）"
            ) from None
    return out


#: この Repository の `versions.yaml` で約束の配布物のある版を選んだ Core と、 その約束の配布物
CHOSEN = contract_cores((ROOT / "versions.yaml").read_text(encoding="utf-8"))
LOADED = load_contracts(CHOSEN)


def contract(key: str, module: str = ""):
    """選んだ版の約束の配布物（`key` は `versions.yaml` の Core の節の鍵。 `module` を渡すとその中のモジュール。 例:
    `contract("gdm_inspection_engine", "web_extension").check_web_extension`・`contract("gdm_inspection").check_post_rule`）。
    約束の配布物のある版を選んでいない Core の物は渡さない（KeyError）。 部品の形を照らす試験は、 これで読む（名前を
    import の文に書かない。 依存の宣言漏れの検査が、 製品のパッケージの依存に無い名前として数えるため）。"""
    package = LOADED[key]
    return importlib.import_module(f"{package.__name__}.{module}") if module else package


#: 撮像側の約束の配布物の偽物で流すか（偽なら雛形の偽物 `core_fakes.py`）
CONTRACT = ENGINE in LOADED
#: 偽物の出どころ（撮像側の約束の配布物の `testing` か、 雛形の `core_fakes`）
SOURCE = contract(ENGINE, "testing") if CONTRACT else core_fakes

Fakes = SOURCE.Fakes
Product = SOURCE.Product
Machine = SOURCE.Machine
AssembleRequest = SOURCE.AssembleRequest
Assembled = SOURCE.Assembled
Refused = SOURCE.Refused
Failed = SOURCE.Failed
RecipeError = SOURCE.RecipeError
AssemblyError = SOURCE.AssemblyError
Parts = SOURCE.Parts
Case = SOURCE.Case
MachineConfig = SOURCE.MachineConfig
ProductRecipe = SOURCE.ProductRecipe
ProductFiles = SOURCE.ProductFiles
Draft = SOURCE.Draft


@contextmanager
def installed() -> Iterator:
    """偽物を撮像側の公開の面の名前で入れる。 中で読み込んだ骨組み（`CASE_MODULES`）は偽物を使い、 出るときに元に戻して
    骨組みのモジュールも外す。 中で `Fakes`（呼ばれた物の記録 `calls`・`names()` と、 属性で替える答え）を返す。"""
    if CONTRACT:
        with SOURCE.installed(forget=CASE_MODULES) as fakes:
            yield fakes
    else:
        with core_fakes.installed() as fakes:
            yield fakes
