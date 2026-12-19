"""`python -m case_package`（開発の venv の道具〔`MirumeAI/.github` の `dev/make_venvs.py`〕が `doctor` を呼ぶ形）。

命令 `<案件の名前>` と同じ入口（`cli.main`）を呼ぶだけにする。 Core は読み込まない（起動の土台を読み込むのは
`serve`・`stop`・`status` のときの `cli.main` の中だけ。 `tests/product/test_no_core_import.py`）。
"""
from case_package.cli import main

raise SystemExit(main())
