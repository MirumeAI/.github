"""起動の命令 `<案件の名前> serve`・`stop`・`status` の骨組み。

共通の部分（命令の形・書かない確かめと守り・組み立て器を呼ぶ順・子の起こし方と見守り・止め方）は、 撮像側の Core の起動の
土台 `mirumeai_gdm_inspection_engine.product_launch` が持つ。 ここには案件の分（製品の宣言と差し込みの口 `PRODUCT`）だけを
書き、 土台の確かめを写さない。 命令・守り・終了コードの正本は撮像側の `docs/public_api.md` の「製品の起動の土台」。

    <案件の名前> serve --recipes <Repository>/recipes --machine <機体の設定> --config-root <設定の置き場所>
                       [--host 127.0.0.1] [--venvs <venv の置き場>] [--check]
    <案件の名前> stop --config-root <設定の置き場所>
    <案件の名前> status --config-root <設定の置き場所>

- `cli.py` は、 この 3 つの命令のときだけ、 このモジュールを読み込む（`doctor` は Core を読み込まない）
- 雛形の宣言は、 土台に要る 4 つ（名前・機体の設定の読み方・組み立て器・組める Core の版の範囲）と、 起動の前の確かめ
  （`precheck`。 門番の設定の元を、 この Repository の見本と比べる `guard_policy.py`。 土台は元の形を照らすが、 見本とは
  比べないため。 MirumeAI/.github#559）。 土台が受け持つのは開発の機体（`kind: dev`）だけになる（据え付けた機体の照らしの
  口 `installed_check` が無いため）
- 子に受け継がせる名前（`pass_env`）・据え付けた機体の照らしの口（`installed_check`）は、 入口と守りに触れる。 足す・
  変える Pull Request では、 人の判断が要る変更（守りの境）かを決まりの表で読む（製品の画面と API は、 案件の設定の
  `ui_extensions` で名指しする。 土台の前の項目 `ui_app` は、 撮像側の MirumeAI/GDM-inspection-engine#1525 で外れた）
- 土台がまだ持たない照らし（撮像側の `docs/public_api.md` の「この版の土台が持たない守り」）が要る案件は、 案件の起動の前の
  確かめ（`precheck`）に置く（乗せ替えで守りを弱めない）。 口の形は撮像側の公開の面の「差し込みの口」の表
- 流す人の環境は、 `os.environ` をそのまま土台に渡す（土台は渡された写しだけを読み、 子には許す名前だけを渡す）
- Core の内部は import しない。 撮像側の `create_app` で組み立てたアプリも製品アプリも、 uvicorn などに直に渡して起動しない
  （起こすのは土台）
"""
from __future__ import annotations

import os

from mirumeai_gdm_inspection_engine import product_launch

from case_package import assembly, cores, guard_policy
from case_package.cli import PROG

#: 製品の宣言と差し込みの口（名前は `pyproject.toml` の `[project] name`。 組める Core の版の範囲は `cores.py` の表を
#: そのまま渡す。 起動の前の確かめは、 門番の設定の元と見本の照らし。 案件だけの照らしを足すときは、 これを外さずに
#: 並べて呼ぶ）
PRODUCT = product_launch.Product(
    name=PROG,
    read_machine=assembly.read_machine,
    assemble=assembly.assemble,
    core_ranges=cores.RANGES,
    precheck=guard_policy.precheck,
)


def main(argv: "list[str]") -> int:
    """`serve`・`stop`・`status` を土台に渡す（`argv` は命令の名前から）。 終了コードは土台の物のまま返す。"""
    return product_launch.main(argv, PRODUCT, os.environ)
