"""この案件の製品のパッケージ。

命令は `doctor`（`cli.py`）と、 撮像側の Core の起動の土台を呼ぶ起動の命令 `serve`・`stop`・`status`（`launch.py`）と、
作業ルートの製品の設定のずれを直す命令 `draft`・`overwrite`（`drift.py`。 撮像側の組み立ての部品を呼ぶ）。
組み立て器は、 撮像側の Core の組み立ての部品を呼ぶ骨組み（`assembly.py`）。 組める Core の版の範囲は `cores.py`。 形の正本は
MirumeAI/development-docs の `03_customer_development/customer_repository_structure.md` と `recipes_and_machines.md` の
「製品のパッケージの入れ方」、 土台と部品の口の正本は撮像側の `docs/public_api.md` の「製品の起動の土台」「組み立ての部品」。
**Core の内部は import しない**（使うのは各 Core の公開の面と差し込みの群だけ。 `tests/product/test_no_core_import.py`）。
"""

__version__ = "0.1.0"
