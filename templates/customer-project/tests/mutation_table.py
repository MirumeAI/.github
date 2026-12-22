"""この案件の変異の表（守りを 1 つ壊すと、 その守りの試験が落ちることを確かめる）。

**通っている試験が、 守りを何も確かめていないことがある。** 守りを足した・直した Pull Request で、 その守りを壊す行を
ここに足し、 正本（`MirumeAI/.github`）の clone の道具で流す。 道具と変異の確かめの仕組みは写さない（`MirumeAI/.github#446`）:

    <案件の試験の依存を入れた python> <.github の clone>/scripts/ci/case_mutation.py --repo <この Repository>
    <同じ python> <.github の clone>/scripts/ci/case_mutation.py --repo <この Repository> --list   # 表を照らすだけ

行は Core の変異の表と同じ形 `(説明, 壊すファイル, 置換前, 置換後, 落ちるべき試験)` の 5 つの字:

  ・説明: 1 行。 どの守りをどう壊すか（行ごとに違える）。 顧客の名前と値を書かない（道具の出力と Pull Request の本文に出る）
  ・壊すファイル: 根からの道（`src/case_package/...` など）。 正本の写し（`.claude/hooks/`・`scripts/ci/`・`deploy/bundle/`
    の写しなど）は壊さない（写しの守りは正本の表で確かめる）
  ・置換前: 壊すファイルの中にそのまま 1 つある字。 置換後: 守りを外した字で、 当てても読める形（空にするなら `pass` など）
  ・落ちるべき試験: `python -m unittest` の名前（例 `tests.product.test_launch.DeclarationTest.test_the_product`。 空白で
    区切って複数書ける）か、 `script:<根からの道>`（`.sh` は bash、 `.py` は python で流す）

道具はこのファイルを実行せず、 字と括弧のデータとして読む。 頭の説明の文と `MUTATIONS = [...]` のほかを書かない（import・
変数・f 文字列・関数を使わない）。 壊すのは一時の写しの上だけで、 この Repository は書き換えない。 細部は道具の頭の説明。
"""

MUTATIONS = [
    # 書き方の例（守りを足した Pull Request で、 この形の行を足す）:
    # ("<守りの名前>: <壊し方>",
    #  "src/case_package/<ファイル>.py",
    #  "<ファイルの中にそのまま 1 つある字>\n",
    #  "<当てても読める、 守りを外した字>\n",
    #  "tests.product.<試験のファイル>.<クラス>.<試験>"),

    # Core の内部を読まない試験の、 試しの道具のコードの置き場（experiments/）の照らし（MirumeAI/.github#586）
    ("Core の内部を読まない試験: 試しの道具のコードの置き場を、 照らす置き場から外す",
     "tests/product/test_no_core_import.py",
     'PLACES = {"src": SRC_FACES, "experiments": EXPERIMENT_FACES}\n',
     'PLACES = {"src": SRC_FACES}\n',
     "tests.product.test_no_core_import.NoCoreImportTest.test_the_places_are_read_with_their_tables"),
    ("Core の内部を読まない試験: 置き場の下の dir の .py を拾わない",
     "tests/product/test_no_core_import.py",
     '    files = sorted(base.rglob("*.py")) if base.is_dir() else []\n',
     '    files = sorted(base.glob("*.py")) if base.is_dir() else []\n',
     "tests.product.test_no_core_import.NoCoreImportTest.test_the_places_are_read_with_their_tables"),
    ("Core の内部を読まない試験: 置き場の表でなく、 製品のパッケージの表で照らす",
     "tests/product/test_no_core_import.py",
     "    faces = PLACES[place]\n",
     "    faces = SRC_FACES\n",
     "tests.product.test_no_core_import.NoCoreImportTest.test_the_places_are_read_with_their_tables"),
    ("Core の内部を読まない試験: 試しの道具のコードの表に、 判定側の部品を使う Pull Request の外で足す",
     "tests/product/test_no_core_import.py",
     "EXPERIMENT_FACES = {PUBLIC_PARENT: PUBLIC}\n",
     'EXPERIMENT_FACES = {PUBLIC_PARENT: PUBLIC, "mirumeai_gdm_inspection": {"runtime": frozenset({"open_runner"})}}\n',
     "tests.product.test_no_core_import.NoCoreImportTest.test_the_tables_of_each_place"),
]
