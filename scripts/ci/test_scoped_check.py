#!/usr/bin/env python3
"""`scoped_check.py`（変えた所に関わる試験と変異の行だけを、 正本の検査の前に手元で先に流す道具）のテスト。

守ること:
  ・選び方: 変えた試験、 変えたファイルを import する試験（間の module・関数の中の import・相対の import・
    `importlib.import_module`・パッケージの `__init__.py`・消した module も）、 変えたファイルの名前を中に書く試験を選び、
    関わらない試験を選ばない。 commit していない変更と、 追跡していないファイルも変えた物に数える
  ・変異の行: 変えたファイルを壊す行・変えた試験が捉える行・表に足した行を選び、 ほかを選ばない
  ・選べない変更（workflow・依存の固定・ガード・変異の仕組み・CI の一覧・混入の宣言）では、 何も流さず（venv も作らない）、
    正本の検査を全部流すよう出して終了コード 3。 `--all-tests` なら止まらない
  ・流す: 選んだ試験と変異の行が通れば 0、 試験が落ちる・変異が通ってしまう・時間の上限で 1。 落ちた物の終わりの行を出す。
    選ばなかった落ちる試験は流さない
  ・出力の終わりは、 Required Verification ではないという文。 正本の検査の記録の行（`RECORD_PASS`）は出さない
  ・作業ツリーを変えない（git の状態と、 `__pycache__` を作らない）
  ・venv は workflow の install の行で作って使い回し、 行が読むファイルが変われば作り直して前の物を消す
  ・写しを持たない Core の表（仕組みを `MIRUMEAI_DOT_GITHUB` の正本の clone から読む。 #509）も、 変異の行を選んで流し、
    試験と変異の行に、 この道具の clone の根を渡す。 表に足した行も選ぶ。 写しも読み方の名前も無い表（仕組みを分ける前の
    形）は、 今までどおり選ばない。 写しのある表には渡さない
  ・静的な照らし（#673）: workflow の ruff の行と `python scripts/ci/<名前>.py` の行を、 変えた所によらず（既定で）流し、
    落ちたら NG と数えて終了コード 1。 流す行は workflow の行から決まる。 秘密・網・env・条件・置き場所・continue-on-error の
    段と、 長い段・行の前の環境変数・変数と式・シェルでつないだ行は流さず、 理由を出す。 `--no-static` なら流さない

試しの Repository は一時の dir の架空の物（名前はどれも架空）。 venv は試験を流す Python から作る（pip は入れない。
install の行の試験だけ pip を入れ、 手元の物だけを使う〔`--no-index`〕）。
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

# 流す人の環境の GIT_ で始まる変数を外す（MirumeAI/.github#289）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("scoped_check", HERE / "scoped_check.py")
S = importlib.util.module_from_spec(_spec)
sys.modules["scoped_check"] = S
_spec.loader.exec_module(S)
rv = S.rv
VER = f"{sys.version_info[0]}.{sys.version_info[1]}"

WORKFLOW = f"""\
name: checks
on: pull_request
permissions:
  contents: read
jobs:
  product:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "{VER}"
      - name: 入れる
        run: python -m pip install --quiet --no-index pip
      - name: 試験
        run: |
          python -m unittest tests.test_core
          python -m unittest tests.test_app tests.test_page
          python -m unittest tests.test_other
          python -m unittest tests.test_fail
          python -m unittest tests.test_slow
          python -m unittest tests.test_tracked
          python -m unittest tests.test_loader
          python scripts/check_tree.py
  mutation:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "{VER}"
      - name: 変異
        run: python scripts/ci/mutation_check.py --part 1/1
"""

TABLE = '''\
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import mutation_engine as engine  # noqa: E402

MUTATIONS = [
    ("核の守り", "src/pkg/core.py", "    if x < 0:\\n", "    if False:\\n", "tests.test_core"),
    ("画面の言葉", "src/pkg/pages/page.html", "hello", "bye", "tests.test_page"),
    ("ほかの値", "src/pkg/other.py", "X = 1\\n", "X = 2\\n", "tests.test_other"),
]

TABLE = engine.Table(rows=tuple(MUTATIONS), root=ROOT, seconds=HERE / "mutation_seconds.json")

if __name__ == "__main__":
    sys.exit(engine.main(sys.argv[1:], TABLE))
'''

#: 写しを持たない Core の表（#509）。 仕組みを `MIRUMEAI_DOT_GITHUB` の正本の clone から、 module の名前 `mutation_engine` で読む
TABLE_CANONICAL = TABLE.replace("import sys\n", "import importlib.util\nimport os\nimport sys\n", 1).replace(
    "sys.path.insert(0, str(HERE))\n\nimport mutation_engine as engine  # noqa: E402\n",
    "_path = Path(os.environ[\"MIRUMEAI_DOT_GITHUB\"]) / \"scripts\" / \"ci\" / \"mutation_engine.py\"\n"
    "_spec = importlib.util.spec_from_file_location(\"mutation_engine\", _path)\n"
    "engine = importlib.util.module_from_spec(_spec)\n"
    "sys.modules[\"mutation_engine\"] = engine\n"
    "_spec.loader.exec_module(engine)\n")

#: 写しを持たない表の試験（Core の表の試験の形。 渡された正本の clone の根が、 この道具の clone の根か〔@CANONICAL@ を置き換える〕）
TEST_TABLE = textwrap.dedent("""\
    import os
    import sys
    import unittest
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[1]


    class T(unittest.TestCase):
        def test_the_table_reads_the_canonical_engine(self):
            self.assertEqual(os.environ["MIRUMEAI_DOT_GITHUB"], @CANONICAL@)
            sys.path.insert(0, str(ROOT / "scripts" / "ci"))
            import mutation_check
            self.assertEqual(len(mutation_check.TABLE.rows), 3)
            self.assertEqual(Path(mutation_check.engine.__file__).resolve(),
                             Path(@CANONICAL@, "scripts", "ci", "mutation_engine.py").resolve())
    """)

FILES = {
    ".github/workflows/checks.yml": WORKFLOW,
    "scripts/ci/mutation_check.py": TABLE,
    "scripts/check_tree.py": "print('ok')\n",
    "src/pkg/__init__.py": "",
    "src/pkg/core.py": "def add(a, b):\n    return a + b\n\n\ndef guard(x):\n    if x < 0:\n        raise ValueError(x)\n"
                       "    return x\n",
    "src/pkg/app.py": "from . import core\n\n\ndef run():\n    return core.add(1, 2)\n",
    "src/pkg/other.py": "X = 1\n",
    "src/pkg/loader.py": "import importlib\n\n\ndef load(name):\n    return importlib.import_module(name)\n\n\n"
                         "def other():\n    return importlib.import_module(\"pkg.other\")\n",
    "tests/test_loader.py": "import unittest\n\nfrom pkg.loader import other\n\n\nclass T(unittest.TestCase):\n"
                            "    def test_x(self):\n        self.assertEqual(other().X, 1)\n",
    "src/pkg/pages/page.html": "<p>hello</p>\n",
    "tests/__init__.py": "import sys\nfrom pathlib import Path\n\n"
                         "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n",
    "tests/test_core.py": textwrap.dedent("""\
        import unittest

        from pkg import core


        class T(unittest.TestCase):
            def test_add(self):
                self.assertEqual(core.add(1, 2), 3)

            def test_guard(self):
                with self.assertRaises(ValueError):
                    core.guard(-1)
        """),
    "tests/test_app.py": textwrap.dedent("""\
        import unittest


        class T(unittest.TestCase):
            def test_run(self):
                from pkg.app import run
                self.assertEqual(run(), 3)
        """),
    "tests/test_page.py": textwrap.dedent("""\
        import unittest
        from pathlib import Path

        ROOT = Path(__file__).resolve().parents[1]


        class T(unittest.TestCase):
            def test_words(self):
                self.assertIn("hello", (ROOT / "src" / "pkg" / "pages" / "page.html").read_text())
        """),
    "tests/test_other.py": textwrap.dedent("""\
        import importlib
        import unittest


        class T(unittest.TestCase):
            def test_x(self):
                self.assertEqual(importlib.import_module("pkg.other").X, 1)
        """),
    "tests/test_fail.py": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_no(self):\n"
                          "        self.fail('わざと落ちる')\n",
    "results/README.md": "無視の設定に当たるが追跡している\n",
    "tests/test_tracked.py": textwrap.dedent("""\
        import subprocess
        import unittest
        from pathlib import Path

        ROOT = Path(__file__).resolve().parents[1]


        class T(unittest.TestCase):
            def test_tracked(self):
                r = subprocess.run(["git", "ls-files", "--error-unmatch", "results/README.md"], cwd=ROOT,
                                   capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr)
        """),
    "tests/test_extra.py": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n",
    "tests/test_slow.py": "import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_slow(self):\n"
                          "        time.sleep(60)\n",
}


def git(root: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", *args], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(f"git {args}: {p.stderr}")
    return p.stdout


class Base(unittest.TestCase):
    """試しの Repository（main に全部を commit し、 作業の Branch で変える）と、 一時の cache・錠の置き場。"""

    venv: Path

    @classmethod
    def setUpClass(cls) -> None:
        if rv.yaml is None:
            raise AssertionError("PyYAML が要ります（workflow の段で入れる）")
        cls._venv_td = tempfile.TemporaryDirectory()
        cls.venv = Path(cls._venv_td.name) / "v"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(cls.venv)], check=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._venv_td.cleanup()

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.td = Path(td.name)
        self.root = self.td / "repo"
        self.root.mkdir()
        for rel, text in FILES.items():
            self.write(rel, text)
        shutil.copy2(HERE / "mutation_engine.py", self.root / "scripts/ci/mutation_engine.py")
        (self.root / ".gitignore").write_text("__pycache__/\nresults/\n", encoding="utf-8")
        git(self.root, "-c", "init.defaultBranch=main", "init", "-q")
        git(self.root, "add", "-A")
        git(self.root, "add", "-f", "results/README.md")
        git(self.root, "commit", "-q", "-m", "初め")
        git(self.root, "checkout", "-q", "-b", "work")
        env = {"XDG_CACHE_HOME": str(self.td / "cache"), "MIRUME_RV_LOCK_DIR": str(self.td / "locks"),
               "MIRUME_RV_SLOTS": "4"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)

        def restore():
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(restore)

    def write(self, rel: str, text: str) -> None:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "変える")

    def run_tool(self, *args: str, venv: bool = True, base: str = "main") -> tuple:
        argv = [str(self.root), "--base", base, "--canonical-ref", "HEAD", "--nice", "0", "--jobs", "2", *args]
        if venv and "--list" not in args:
            argv += ["--venv", str(self.venv)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = S.main(argv)
        text = out.getvalue() + err.getvalue()
        self.assertNotIn(rv.RECORD_PASS, text)
        self.assertEqual(out.getvalue().rstrip().splitlines()[-1], S.NOT_RV, text)
        return code, text

    @staticmethod
    def picked(text: str) -> set:
        """出力の選んだ試験の file。"""
        out, on = set(), False
        for ln in text.splitlines():
            if ln.startswith("workflow が流す試験:"):
                on = True
                continue
            if on and ln.startswith("  ") and not ln.startswith("    "):
                out.add(ln.strip())
            elif on and not ln.startswith(" "):
                on = False
        return out

    @staticmethod
    def rows(text: str) -> set:
        """出力の選んだ変異の行の説明。"""
        return {ln.split(": ", 1)[1] for ln in text.splitlines() if ln.startswith("  行 ")}


class SelectTest(Base):
    def test_a_changed_module_selects_the_tests_that_import_it(self) -> None:
        self.write("src/pkg/core.py", FILES["src/pkg/core.py"] + "\n# 直した\n")
        self.commit()
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        # test_app は関数の中で pkg.app を import し、 pkg.app は相対の import で core を読む
        self.assertEqual(self.picked(text), {"tests/test_core.py", "tests/test_app.py"}, text)
        self.assertEqual(self.rows(text), {"核の守り"}, text)
        self.assertIn("src/pkg/app.py を import", text)
        self.assertIn("結果: 選んだだけです", text)

    def test_an_uncommitted_page_selects_the_test_that_names_it(self) -> None:
        self.write("src/pkg/pages/page.html", "<p>hello</p>\n<p>more</p>\n")       # commit しない
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertIn("commit していない変更: あり", text)
        self.assertEqual(self.picked(text), {"tests/test_page.py"}, text)
        self.assertEqual(self.rows(text), {"画面の言葉"}, text)
        self.assertIn("「page.html」を中に書いている", text)

    def test_a_changed_test_and_a_new_row(self) -> None:
        self.write("tests/test_other.py", FILES["tests/test_other.py"] + "\n# 直した\n")
        table = TABLE.replace('    ("ほかの値",', '    ("足した行", "src/pkg/core.py", "return a + b", "return a - b",'
                              ' "tests.test_core"),\n    ("ほかの値",')
        self.write("scripts/ci/mutation_check.py", table)
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), {"tests/test_other.py"}, text)
        self.assertEqual(self.rows(text), {"足した行", "ほかの値"}, text)
        self.assertIn("表に足した・直した行", text)
        self.assertIn("変えた試験 tests/test_other.py が捉える", text)

    def test_a_deleted_module_and_a_package_init(self) -> None:
        (self.root / "src/pkg/other.py").unlink()
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        # test_other は名前を中に書き、 test_loader は製品のコード（loader）の import_module を通して読む
        self.assertEqual(self.picked(text), {"tests/test_other.py", "tests/test_loader.py"}, text)
        self.assertIn("src/pkg/loader.py を import（pkg.loader） ← src/pkg/other.py を import（pkg.other）", text)
        git(self.root, "checkout", "-q", "--", "src/pkg/other.py")
        self.write("src/pkg/__init__.py", "# パッケージの初め\n")
        code, text = self.run_tool("--list")
        self.assertEqual(self.picked(text), {"tests/test_core.py", "tests/test_app.py", "tests/test_other.py",
                                             "tests/test_loader.py"}, text)
        git(self.root, "checkout", "-q", "--", "src/pkg/__init__.py")
        # 試験のパッケージの初めを変えると、 その下の試験の全部（`python -m unittest tests.x` は tests を読み込む）
        self.write("tests/__init__.py", FILES["tests/__init__.py"] + "# 直した\n")
        code, text = self.run_tool("--list")
        self.assertEqual(self.picked(text), {f for f in FILES if f.startswith("tests/test_")} - {"tests/test_extra.py"},
                         text)                         # test_extra は workflow が流さない

    def test_an_untracked_test_helper_is_followed(self) -> None:
        self.write("tests/test_other.py", FILES["tests/test_other.py"].replace(
            "import unittest\n", "import unittest\n\nfrom tests import helper  # noqa: F401\n", 1))
        self.commit()
        self.write("tests/helper.py", "WORD = 'hello'\n")                    # 追跡していない（変えたのはこれだけ）
        code, text = self.run_tool("--list", base="work")
        self.assertIn("変えたファイル: 1", text)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), {"tests/test_other.py"}, text)

    def test_nothing_related_runs_nothing(self) -> None:
        self.write("docs/note.md", "メモ\n")
        self.commit()
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), set(), text)
        self.assertIn("関わる試験も変異の行も見つからない変えたファイル: 1", text)
        self.assertIn("結果: 流す物がありません", text)


class CanonicalEngineTest(Base):
    """写しを持たない Core の表（#509）。 main の版から、 表の置き場に仕組みの写しを置かず、 表が `MIRUMEAI_DOT_GITHUB` で
    正本の仕組みを読む。 道具は、 仕組みを自分の clone の物で読み、 試験と変異の行に自分の clone の根を渡す。"""

    def setUp(self) -> None:
        super().setUp()
        git(self.root, "checkout", "-q", "main")
        (self.root / "scripts/ci/mutation_engine.py").unlink()
        self.write("scripts/ci/mutation_check.py", TABLE_CANONICAL)
        self.write("tests/test_table.py", TEST_TABLE.replace("@CANONICAL@", repr(str(HERE.parents[1]))))
        line = "          python -m unittest tests.test_loader\n"
        self.write(".github/workflows/checks.yml", WORKFLOW.replace(line, line + "          python -m unittest tests.test_table\n"))
        self.commit()
        git(self.root, "checkout", "-q", "-B", "work")

    def test_the_rows_run_with_the_tools_engine(self) -> None:
        self.write("src/pkg/core.py", FILES["src/pkg/core.py"] + "\n# 直した\n")
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertIn("写しを持たないので、 この道具の clone の物を読みます", text)
        self.assertNotIn("仕組みを分ける前の形", text)
        self.assertEqual(self.rows(text), {"核の守り"}, text)
        self.assertIn("変異の行 1（scripts/ci の表。 組 1/1）", text)
        self.assertIn("結果: PASS（先に流した範囲だけ）（試験 2 のうち落ちた 0・変異の組 1 のうち落ちた 0）", text)
        self.assertFalse((self.root / "scripts/ci/mutation_engine.py").exists())     # 作業ツリーに仕組みを置かない

    def test_the_table_test_gets_the_tools_clone(self) -> None:
        self.write("tests/test_table.py", (self.root / "tests/test_table.py").read_text(encoding="utf-8") + "# 直した\n")
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), {"tests/test_table.py"}, text)
        self.assertIn("python -m unittest tests.test_table", text)
        self.assertIn("結果: PASS（先に流した範囲だけ）（試験 1 のうち落ちた 0", text)

    def test_a_row_added_to_the_table_is_selected(self) -> None:
        table = TABLE_CANONICAL.replace('    ("ほかの値",', '    ("足した行", "src/pkg/core.py", "return a + b",'
                                        ' "return a - b", "tests.test_core"),\n    ("ほかの値",')
        self.write("scripts/ci/mutation_check.py", table)
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.rows(text), {"足した行"}, text)
        self.assertIn("表に足した・直した行", text)
        self.assertNotIn("基準の版の変異の表", text)

    def test_a_table_without_the_copy_or_the_name_is_not_read(self) -> None:
        """仕組みの写しも `MIRUMEAI_DOT_GITHUB` の読み方も無い表（仕組みを分ける前の形）は、 今までどおり選ばない。"""
        self.write("scripts/ci/mutation_check.py", TABLE)
        self.write("src/pkg/core.py", FILES["src/pkg/core.py"] + "\n# 直した\n")
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertIn("仕組みを分ける前の形", text)
        self.assertNotIn("写しを持たないので", text)
        self.assertEqual(self.rows(text), set(), text)


class UnselectableTest(Base):
    def test_unselectable_changes_stop_before_running(self) -> None:
        for rel in (".github/workflows/checks.yml", "requirements.txt", "scripts/ci/constraints.txt",
                    ".claude/hooks/guard-main.sh", ".claude/settings.json", "scripts/ci/mutation_engine.py",
                    ".ci-ignore", "pyproject.toml", "customer-profile.yaml", "versions.yaml"):
            with self.subTest(rel=rel):
                path = self.root / rel
                before = path.read_text(encoding="utf-8") if path.exists() else None
                self.write(rel, (before or "") + "\n# 変える\n")
                code, text = self.run_tool(venv=False)
                self.assertEqual(code, 3, text)
                self.assertIn(f"  {rel}（", text)
                self.assertIn("正本の検査（run_required_verification.py）を全部流してください", text)
                self.assertFalse((self.td / "cache").exists(), text)          # venv を作らない
                self.assertNotIn("流します:", text)
                if before is None:
                    path.unlink()
                else:
                    path.write_text(before, encoding="utf-8")

    def test_all_tests_does_not_stop_and_runs_every_named_test(self) -> None:
        self.write("requirements.txt", "example-package==1.0\n")
        code, text = self.run_tool("--all-tests", "--timeout", "5")
        self.assertEqual(code, 1, text)                     # test_fail が落ち、 test_slow が時間の上限で止まる
        self.assertIn("注意: 選べない変更が 1 あります", text)
        self.assertEqual(len(self.picked(text)), 8, text)
        self.assertIn("NG", text)
        self.assertIn("わざと落ちる", text)
        self.assertNotIn("変異の行 ", text.split("流します:")[1].split("\n", 1)[1])


#: 版の出どころのファイルの試し（#599。 判定側の Core の形を小さくした物）
PYPROJECT = ('[build-system]\nrequires = ["setuptools>=61"]\n\n[project]\nname = "example-core"\n'
             '# 版の出どころ\nversion = "0.24.0"\ndependencies = [\n    "example-dep==1.0",\n]\n\n'
             '[tool.example]\nversion = "1"\n')


class VersionOnlyTest(Base):
    """**版の出どころのファイル（`pyproject.toml`）の差が `[project]` の版の数字の行だけなら、 選べない変更にせず、 ほかの
    ファイルと同じく選ぶ**（#599）。 依存・ほかの表・行の数・注釈を変えたとき、 足した・消したときは、 今までどおり選べない。"""

    def test_only_the_version_line_of_the_project_table_is_selectable(self) -> None:
        old = PYPROJECT.encode()
        new = old.replace(b'version = "0.24.0"', b'version = "0.25.0"')
        self.assertTrue(S.version_only(old, new, b"project"))
        self.assertTrue(S.version_only(old.replace(b"\n", b"\r\n"), new.replace(b"\n", b"\r\n"), b"project"))
        for what, after in (
                ("依存", old.replace(b"example-dep==1.0", b"example-dep==2.0")),
                ("版と依存", new.replace(b"example-dep==1.0", b"example-dep==2.0")),
                ("ほかの表の version", old.replace(b'version = "1"', b'version = "2"')),
                ("行を足す", new + "# 足した\n".encode()),
                ("注釈を付けた版の行", old.replace(b'version = "0.24.0"', 'version = "0.25.0"  # 版'.encode())),
                ("字下げした版の行", old.replace(b'version = "0.24.0"', b'  version = "0.25.0"')),
                ("版の出どころを変える", old.replace(b'version = "0.24.0"', b'version = {file = ["VERSION"]}')),
                ("中身が同じ", old)):
            with self.subTest(what=what):
                self.assertFalse(S.version_only(old, after, b"project"))
        # 終わりに改行の無いファイルの後ろに行を足す（重なる所は版の行だけが違う）
        self.assertFalse(S.version_only(old.rstrip(b"\n"), new.rstrip(b"\n") + "\n# 足した".encode(), b"project"))
        self.assertFalse(S.version_only(None, new, b"project"))
        self.assertFalse(S.version_only(old, None, b"project"))
        # 引用の名前の表の後の行は、 名前の分からない表として読む
        quoted = old.replace(b"[tool.example]", b'["project"]')
        self.assertFalse(S.version_only(quoted, quoted.replace(b'version = "1"', b'version = "2"'), b"project"))
        # 版の行が [project.optional-dependencies] などの下の表にあるときも選べない
        sub = old.replace(b"[tool.example]", b"[project.urls]")
        self.assertFalse(S.version_only(sub, sub.replace(b'version = "1"', b'version = "2"'), b"project"))

    def test_unselectable_reads_the_contents_only_for_the_version_source(self) -> None:
        old = PYPROJECT.encode()
        new = old.replace(b'version = "0.24.0"', b'version = "0.25.0"')
        both = {"pyproject.toml": (old, new), "sub/pyproject.toml": (old, new), "requirements.txt": (b"a\n", b"b\n")}
        got = S.unselectable(["pyproject.toml", "sub/pyproject.toml", "requirements.txt"], lambda p: both[p])
        self.assertEqual(got, [("requirements.txt", "依存の固定")])
        # 中身を読まなければ、 名前だけで選べない（今までどおり）
        self.assertEqual(len(S.unselectable(["pyproject.toml"])), 1)
        self.assertEqual(len(S.unselectable(["pyproject.toml"], lambda p: (old, old.replace(b"1.0", b"2.0")))), 1)

    def test_the_readers_read_regular_files_of_commits_and_the_tree(self) -> None:
        self.write("pyproject.toml", PYPROJECT)
        self.commit()
        base = git(self.root, "rev-parse", "HEAD").strip()
        self.write("pyproject.toml", PYPROJECT.replace("0.24.0", "0.25.0"))
        self.commit()
        head = git(self.root, "rev-parse", "HEAD").strip()
        before, after = S.rev_reader(self.root, base, head)("pyproject.toml")
        self.assertEqual((before, after), (PYPROJECT.encode(), PYPROJECT.replace("0.24.0", "0.25.0").encode()))
        self.assertIsNone(S.git_blob(self.root, base, "no-such.toml"))
        self.assertIsNone(S.git_blob(self.root, base, "src"))                       # dir は読まない
        os.remove(self.root / "pyproject.toml")
        os.symlink("README.md", self.root / "pyproject.toml")
        self.commit()
        self.assertIsNone(S.git_blob(self.root, "HEAD", "pyproject.toml"))          # symlink は読まない
        self.assertEqual(S.worktree_reader(self.root, base)("pyproject.toml"), (PYPROJECT.encode(), None))

    def test_a_version_bump_selects_like_other_files_and_a_dependency_change_stops(self) -> None:
        self.write("pyproject.toml", PYPROJECT)
        self.commit()
        git(self.root, "branch", "-f", "main", "HEAD")
        self.write("pyproject.toml", PYPROJECT.replace("0.24.0", "0.25.0"))
        self.commit()
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertNotIn("選べない変更があります", text)
        self.write("pyproject.toml", PYPROJECT.replace("0.24.0", "0.25.0").replace("example-dep==1.0", "example-dep==2.0"))
        code, text = self.run_tool(venv=False)
        self.assertEqual(code, 3, text)
        self.assertIn("  pyproject.toml（依存とパッケージの設定）", text)


class WorkflowTest(Base):
    """workflow を変えたとき: 試験の行（と前からある install の行）だけなら選び、 ほかを変えたら選べない。"""

    def test_registering_an_existing_test_selects_it(self) -> None:
        self.write(".github/workflows/checks.yml", WORKFLOW.replace(
            "          python scripts/check_tree.py\n", "          python scripts/check_tree.py\n"
            "          python -m unittest tests.test_extra\n"))
        self.commit()                                       # 試験の file は変えず、 workflow に流す行だけを足す
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), {"tests/test_extra.py"}, text)
        self.assertIn("workflow で流し方を足した・変えた試験", text)

    def test_registering_a_new_test_is_selectable(self) -> None:
        self.write("tests/test_new.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n"
                                        "        pass\n")
        self.write(".github/workflows/checks.yml", WORKFLOW.replace(
            "          python scripts/check_tree.py\n",
            "          python scripts/check_tree.py\n      - name: 足した試験\n        run: |\n"
            "          python -m pip install --quiet --no-index pip\n          python -m unittest tests.test_new\n"))
        self.commit()
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), {"tests/test_new.py"}, text)
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertIn("python -m unittest tests.test_new", text)

    def test_other_workflow_changes_stop(self) -> None:
        for old, new in (("timeout-minutes: 10", "timeout-minutes: 11"),
                         ("          python scripts/check_tree.py\n", "          python scripts/check_tree.py --all\n"),
                         ("        run: python -m pip install --quiet --no-index pip\n",
                          "        run: python -m pip install --quiet --no-index setuptools\n"),
                         ("--part 1/1", "--part 1/2"),
                         ("      - name: 試験\n", "      - name: 試験\n        env:\n          X: '1'\n")):
            with self.subTest(new=new):
                git(self.root, "checkout", "-q", "-B", "work", "main")
                self.write(".github/workflows/checks.yml", WORKFLOW.replace(old, new, 1))
                self.commit()
                code, text = self.run_tool(venv=False)
                self.assertEqual(code, 3, text)
                self.assertIn(".github/workflows/checks.yml（workflow の、 試験の行と前からある install の行のほかの所）", text)

    def test_an_uncommitted_or_other_workflow_stops(self) -> None:
        self.write(".github/workflows/checks.yml", WORKFLOW + "# 注釈だけ\n")
        code, text = self.run_tool(venv=False)
        self.assertEqual(code, 3, text)
        self.assertIn("workflow の commit していない変更", text)
        self.commit()
        code, text = self.run_tool("--list")                 # commit すれば、 注釈だけの変更は選べる
        self.assertEqual(code, 0, text)
        self.write(".github/workflows/release.yml", "name: release\non:\n  push:\n    tags: ['v*']\njobs: {}\n")
        self.commit()
        code, text = self.run_tool(venv=False)
        self.assertEqual(code, 3, text)
        self.assertIn("Pull Request で動く workflow でない", text)


class RunTest(Base):
    def status(self) -> tuple:
        return (git(self.root, "status", "--porcelain", "--ignored"), git(self.root, "rev-parse", "HEAD"))

    def test_selected_tests_and_rows_pass(self) -> None:
        self.write("src/pkg/core.py", FILES["src/pkg/core.py"] + "\n# 直した\n")
        before = self.status()
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertIn("OK", text)
        self.assertIn("python -m unittest tests.test_core", text)
        self.assertIn("変異の行 1（scripts/ci の表。 組 1/1）", text)
        self.assertIn("結果: PASS（先に流した範囲だけ）（試験 2 のうち落ちた 0・変異の組 1 のうち落ちた 0）", text)
        self.assertNotIn("わざと落ちる", text)                # 選ばなかった落ちる試験は流さない
        self.assertNotIn("写しを持たないので", text)          # 写しのある表には MIRUMEAI_DOT_GITHUB を渡さない（#509）
        self.assertEqual(self.status(), before)              # 作業ツリーを変えない
        self.assertEqual(list(self.root.rglob("__pycache__")), [])

    def test_a_failing_selected_test_fails(self) -> None:
        self.write("tests/test_fail.py", FILES["tests/test_fail.py"] + "\n# 直した\n")
        code, text = self.run_tool()
        self.assertEqual(code, 1, text)
        self.assertIn("NG", text)
        self.assertIn("        | ", text)
        self.assertIn("わざと落ちる", text)
        self.assertIn("結果: FAIL", text)

    def test_a_surviving_mutation_fails(self) -> None:
        self.write("tests/test_core.py", FILES["tests/test_core.py"].replace(
            "        with self.assertRaises(ValueError):\n            core.guard(-1)\n",
            "        self.assertEqual(core.guard(1), 1)\n"))
        code, text = self.run_tool()
        self.assertEqual(code, 1, text)
        self.assertIn("通ってしまった", text)
        self.assertIn("変異の組 1 のうち落ちた 1", text)

    def test_a_test_over_the_time_limit_fails(self) -> None:
        self.write("tests/test_slow.py", FILES["tests/test_slow.py"] + "\n# 直した\n")
        code, text = self.run_tool("--timeout", "3")
        self.assertEqual(code, 1, text)
        self.assertIn("時間切れ", text)
        self.assertIn("時間の上限（3 秒）を過ぎたので止めました", text)

    def test_a_tracked_but_ignored_file_stays_tracked_in_the_copy(self) -> None:
        self.write("tests/test_tracked.py", FILES["tests/test_tracked.py"] + "\n# 直した\n")
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertIn("OK", text)
        self.assertIn("tests.test_tracked", text)

    def test_fail_fast_does_not_start_the_rest(self) -> None:
        self.write("tests/test_fail.py", FILES["tests/test_fail.py"] + "\n# 直した\n")
        self.write("tests/test_slow.py", FILES["tests/test_slow.py"] + "\n# 直した\n")
        code, text = self.run_tool("--fail-fast", "--jobs", "1", "--timeout", "30")
        self.assertEqual(code, 1, text)
        self.assertIn("--fail-fast: 落ちた物が出たので、 まだ始めていない 1 を流していません", text)
        self.assertNotIn("tests.test_slow\n", text.split("流します:")[1])

    def test_no_mutations(self) -> None:
        self.write("src/pkg/core.py", FILES["src/pkg/core.py"] + "\n# 直した\n")
        code, text = self.run_tool("--no-mutations")
        self.assertEqual(code, 0, text)
        self.assertNotIn("変異の表（", text)
        self.assertIn("変異の行 0", text)


class VenvTest(Base):
    def test_the_venv_is_built_reused_and_replaced(self) -> None:
        self.write("constraints-ci.txt", "")
        lines = ["python -m pip install --quiet --no-index -c constraints-ci.txt pip"]
        held: list = []
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        env = rv._base_env(self.td / "cache")
        def done() -> None:                                # 検査の終わり（錠を外す）
            for fd in held:
                os.close(fd)
            held.clear()

        d1, s1, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.assertEqual(s1, "作った")
        self.assertTrue((d1 / "bin" / "python").exists())
        done()
        d2, s2, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.assertEqual((d2, s2), (d1, "使い回した"))
        d2b, s2b, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.assertEqual((d2b, s2b), (d1, "使い回した"))      # 使っている間も、 ほかの検査が同時に使える
        done()
        self.write("constraints-ci.txt", "pip\n")          # 行が読むファイルが変わると作り直し、 前の物を消す
        d3, s3, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.assertEqual(s3, "作った")
        self.assertNotEqual(d3, d1)
        self.assertFalse(d1.exists())

    def test_a_venv_in_use_is_not_removed(self) -> None:
        held: list = []
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        env = rv._base_env(self.td / "cache")
        self.write("constraints-ci.txt", "")
        lines = ["python -m pip install --quiet --no-index -c constraints-ci.txt pip"]
        d1, _, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.write("constraints-ci.txt", "pip\n")
        d2, _, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        self.assertNotEqual(d1, d2)
        self.assertTrue(d1.exists())                       # 錠を持っている（使っている）物は消さない

    def test_a_venv_being_built_elsewhere_is_waited_for_and_shared(self) -> None:
        held: list = []
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        env = rv._base_env(self.td / "cache")
        self.write("constraints-ci.txt", "")
        lines = ["python -m pip install --quiet --no-index -c constraints-ci.txt pip"]
        d, _, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held)
        for fd in held:
            os.close(fd)
        held.clear()
        mark = d / S.VENV_MARK
        saved = mark.read_bytes()
        mark.unlink()                                      # ほかの検査が作っている途中（印が無く、 排他の錠を持つ）
        other = os.open(str(d) + ".lock", os.O_RDWR)
        self.addCleanup(os.close, other)
        S.fcntl.flock(other, S.fcntl.LOCK_EX)
        with self.assertRaises(S.Stop) as cm:              # 作り終わらなければ、 上限まで待って止まる
            S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held, wait_limit=2)
        self.assertIn("作り終えるのを", str(cm.exception))
        mark.write_bytes(saved)                            # 作り終えて共有の錠に替えた
        S.fcntl.flock(other, S.fcntl.LOCK_SH)
        d2, s2, _ = S.ensure_venv("local/example", VER, sys.executable, lines, self.root, env, held, wait_limit=10)
        self.assertEqual((d2, s2), (d, "使い回した"))

    def test_a_failing_install_line_stops(self) -> None:
        held: list = []
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        env = rv._base_env(self.td / "cache")
        with self.assertRaises(S.Stop) as cm:
            S.ensure_venv("local/example", VER, sys.executable, ["false"], self.root, env, held)
        self.assertIn("venv を作れません", str(cm.exception))
        self.assertEqual([p for p in S.cache_root().iterdir() if p.is_dir()], [])


#: 静的な照らしの試し（#673）。 偽の ruff（`python -m ruff` は流す置き場の根の `ruff/` を読む。 印の字を書いた `.py` を
#: F401 として落とす）・落ちる形のある照らしの道具・網の段の照らし（流れたら落ちる）
FAKE_RUFF = textwrap.dedent("""\
    import sys
    from pathlib import Path

    print("偽の ruff:", " ".join(sys.argv[1:]))
    MARK = "UNUSED" + "_IMPORT"
    bad = sorted(str(p) for p in Path(".").rglob("*.py")
                 if "ruff" not in p.parts and MARK in p.read_text(encoding="utf-8", errors="replace"))
    for p in bad:
        print(f"{p}:1:1: F401 使わない import")
    sys.exit(1 if bad else 0)
    """)
STATIC_FILES = {
    "ruff/__init__.py": "",
    "ruff/__main__.py": FAKE_RUFF,
    "scripts/ci/tree_check.py": "import sys\nfrom pathlib import Path\n\nprint('照らし:', ' '.join(sys.argv[1:]))\n"
                                "if Path('BROKEN').exists():\n    print('照らし: BROKEN があります')\n    sys.exit(1)\n",
    "scripts/ci/remote_check.py": "import sys\n\nsys.exit('網の段の照らしが流れた')\n",
}
STATIC_STEPS = """\
      - name: ruff
        run: python -m ruff check --no-cache .
      - name: 照らし
        run: python scripts/ci/tree_check.py --strict
      - name: 網の照らし
        run: |
          git fetch --quiet origin || true
          python scripts/ci/remote_check.py
"""


class StaticRunTest(Base):
    """**workflow の静的な照らし（ruff の行と `python scripts/ci/<名前>.py` の行）を、 変えた所によらず流し、 落ちたら NG と
    数える**（#673）。 網を使う段の照らしは流さない。 `--no-static` なら流さない。 main の版から、 workflow に照らしの段を足す。"""

    def setUp(self) -> None:
        super().setUp()
        git(self.root, "checkout", "-q", "main")
        for rel, text in STATIC_FILES.items():
            self.write(rel, text)
        self.write(".github/workflows/checks.yml", WORKFLOW.replace("  mutation:\n", STATIC_STEPS + "  mutation:\n"))
        self.commit()
        git(self.root, "checkout", "-q", "-B", "work")

    def test_static_lines_run_whatever_the_change(self) -> None:
        self.write("docs/note.md", "メモ\n")
        self.commit()
        before = git(self.root, "status", "--porcelain", "--ignored")
        code, text = self.run_tool()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.picked(text), set(), text)
        self.assertIn("静的な照らし（workflow の ruff と scripts/ci の照らしの行。 変えた所によらず流す）: 2", text)
        self.assertIn("  python -m ruff check --no-cache .（checks.yml の job product の段「ruff」）", text)
        self.assertIn("  python scripts/ci/tree_check.py --strict（checks.yml の job product の段「照らし」）", text)
        self.assertIn("静的な照らしの形で流さない行: 1", text)
        self.assertIn("  python scripts/ci/remote_check.py（checks.yml の job product の段「網の照らし」。 網を使う段）", text)
        self.assertIn("試験でない行 3（流さない形の静的な照らし・", text)       # check_tree・git fetch・remote_check
        self.assertIn("OK", text)
        self.assertIn("python scripts/ci/tree_check.py --strict（静的な照らし）", text)
        self.assertNotIn("網の段の照らしが流れた", text)
        self.assertIn("結果: PASS（先に流した範囲だけ）（試験 0 のうち落ちた 0・変異の組 0 のうち落ちた 0・"
                      "静的な照らし 2 のうち落ちた 0）", text)
        self.assertEqual(git(self.root, "status", "--porcelain", "--ignored"), before)   # 作業ツリーを変えない

    def test_a_failing_static_line_is_ng(self) -> None:
        self.write("src/pkg/extra.py", "import os  # UNUSED_IMPORT\n")          # 追跡していない（関わる試験は無い）
        self.write("BROKEN", "")
        code, text = self.run_tool()
        self.assertEqual(code, 1, text)
        self.assertEqual(self.picked(text), set(), text)
        self.assertIn("src/pkg/extra.py:1:1: F401 使わない import", text)
        self.assertIn("照らし: BROKEN があります", text)
        self.assertIn("結果: FAIL（試験 0 のうち落ちた 0・変異の組 0 のうち落ちた 0・静的な照らし 2 のうち落ちた 2）", text)
        self.assertNotIn("網の段の照らしが流れた", text)

    def test_no_static_list_and_unselectable_changes(self) -> None:
        self.write("docs/note.md", "メモ\n")
        code, text = self.run_tool("--no-static")
        self.assertEqual(code, 0, text)
        self.assertIn("静的な照らし: 流しません（--no-static。 workflow の行 2）", text)
        self.assertIn("結果: 流す物がありません", text)
        self.write("BROKEN", "")
        code, text = self.run_tool("--list")
        self.assertEqual(code, 0, text)
        self.assertIn("  python scripts/ci/tree_check.py --strict（checks.yml の job product の段「照らし」）", text)
        self.assertIn("結果: 選んだだけです", text)
        self.assertNotIn("BROKEN があります", text)                          # --list は流さない
        self.write("requirements.txt", "example-package==1.0\n")
        code, text = self.run_tool(venv=False)
        self.assertEqual(code, 3, text)                                     # 選べない変更では、 静的な照らしも流さない
        self.assertNotIn("流します:", text)


def _job(steps: list, name: str = "product", minutes=10, workflow_env=None, **spec) -> dict:
    """`rv.plan_for` の job の形（静的な照らしの試し）。"""
    spec = {"runs-on": "ubuntu-latest", "steps": [{"uses": "actions/checkout@v4"}, *steps], **spec}
    if minutes is not None:
        spec["timeout-minutes"] = minutes
    return {"workflow": "checks.yml", "name": name, "spec": spec, "inputs": {}, "needs": [], "caller_if": None,
            "workflow_env": workflow_env or {}}


class _Plan:
    def __init__(self, jobs: list):
        self.jobs = jobs


class StaticLineTest(unittest.TestCase):
    """静的な照らしの形と、 流さない段と行の見分け（#673）。 流す行は workflow の行から決まり、 道具の名前の表を持たない。"""

    def test_ruff_and_tool_lines_are_static_and_other_lines_are_not(self) -> None:
        L = S.static_line
        self.assertEqual(L("python -m ruff check --no-cache ."),
                         {"what": "ruff", "argv": ["python", "-m", "ruff", "check", "--no-cache", "."], "why": None})
        self.assertEqual(L("ruff check --select F src/")["argv"], ["python", "-m", "ruff", "check", "--select", "F", "src/"])
        self.assertEqual(L("python3 -B ./scripts/ci/crosslayer_check.py --strict"),
                         {"what": "tool", "argv": ["python", "-B", "scripts/ci/crosslayer_check.py", "--strict"],
                          "why": None})
        self.assertIsNone(L("python scripts/ci/any_new_check.py 'a|b'")["why"])   # 名前の表は無い・引用の中の字はつながない
        for line in ("python scripts/ci/test_x.py", "python -m unittest tests.test_a", "bash scripts/ci/test_g.sh",
                     "python scripts/ci/mutation_check.py --part 1/2", "python scripts/ci/mutation_engine.py self",
                     "python scripts/experiments/check_records.py", "python scripts/ci/../x.py", "python /a/scripts/ci/x.py",
                     "python -m pip install ruff", "python -c 'print(1)'", "echo scripts/ci/x.py", "git fetch origin",
                     "python -m pyflakes .", "python scripts/ci/sub/x.py", "if [ -e x ]; then"):
            with self.subTest(line=line):
                self.assertIsNone(L(line))
        for line, why in (("X=1 python scripts/ci/x.py", "行の前の環境変数"),
                          ('python scripts/ci/x.py "$HOME/a"', "変数・式"),
                          ("python scripts/ci/x.py --sha ${{ github.sha }}", "変数・式"),
                          ("python scripts/ci/x.py `date`", "変数・式"),
                          ("python scripts/ci/x.py || true", "シェルでつないだ行"),
                          ("python scripts/ci/x.py && echo done", "シェルでつないだ行"),
                          ("python -m ruff check . > out.txt", "シェルでつないだ行")):
            with self.subTest(line=line):
                self.assertIn(why, L(line)["why"])

    def test_steps_with_secrets_the_network_env_conditions_or_long_limits_are_not_run(self) -> None:
        tool = "python scripts/ci/x.py"
        steps = [
            {"name": "流す", "run": tool},
            {"name": "ruff", "run": "python -m pip install --quiet ruff\npython -m ruff check --no-cache .\n"},
            {"name": "網", "run": f"git fetch --quiet origin 'refs/heads/*:refs/remotes/origin/*' || true\n{tool} --a\n"},
            {"name": "URL", "run": f"{tool} --b --from https://example.invalid/a\n"},
            {"name": "pip", "run": f"python -m pip download -d d example-package\n{tool} --c\n"},
            {"name": "秘密の run", "run": f'echo "${{{{ secrets.EXAMPLE }}}}" > token.txt\n{tool} --d\n'},
            {"name": "秘密の env", "env": {"T": "${{ secrets.EXAMPLE }}"}, "run": f"{tool} --e"},
            {"name": "env", "env": {"X": "1"}, "run": f"{tool} --f"},
            {"name": "条件", "if": "github.event_name == 'push'", "run": f"{tool} --g"},
            {"name": "置き場所", "working-directory": "sub", "run": f"{tool} --h"},
            {"name": "落ちても", "continue-on-error": True, "run": f"{tool} --i"},
            {"name": "長い段", "timeout-minutes": 30, "run": f"{tool} --j"},
            {"name": "変数", "run": f'{tool} "$HOME/a"'},
            {"name": "つなぐ", "run": f"{tool} --k | tee out.txt"},
        ]
        jobs = [_job(steps),
                _job([{"name": "同じ行", "run": tool}], name="other"),                   # 同じ版の同じ行は 1 つ
                _job([{"name": "上限の無い job", "run": f"{tool} --l"}], name="nolimit", minutes=None),
                _job([{"name": "条件の job", "run": f"{tool} --m"}], name="cond", **{"if": "always()"}),
                _job([{"name": "秘密の job", "run": f"{tool} --n"}], name="token", env={"GH_TOKEN": "x"}),
                _job([{"name": "workflow の env", "run": f"{tool} --o"}], name="wfenv", workflow_env={"Y": "1"}),
                dict(_job([{"name": "再利用", "run": f"{tool} --p"}], name="common/checks"), called=True)]
        wf = S.read_workflow(_Plan(jobs), set(), "3.10")
        self.assertEqual([x["argv"] for x in wf.static],
                         [["python", "scripts/ci/x.py"], ["python", "-m", "ruff", "check", "--no-cache", "."]])
        self.assertEqual(wf.static_hits, 3)
        self.assertEqual(wf.static[0]["where"], "checks.yml の job product の段「流す」")
        got = {where.rsplit("「", 1)[1].rstrip("」"): why for _line, where, why in wf.static_skipped}
        want = {"網": "網を使う段", "URL": "網を使う段", "pip": "網を使う段", "秘密の run": "秘密を使う段",
                "秘密の env": "秘密を使う段", "env": "env のある段", "条件": "条件のある段", "置き場所": "working-directory",
                "落ちても": "continue-on-error", "長い段": "長い段（時間の上限 30 分", "変数": "変数・式",
                "つなぐ": "シェルでつないだ行", "上限の無い job": "長い段（時間の上限 360 分", "条件の job": "条件のある段",
                "秘密の job": "秘密を使う段", "workflow の env": "env のある段"}
        self.assertEqual(set(got), set(want))                                # 再利用 workflow の段は読まない
        for name, why in want.items():
            with self.subTest(step=name):
                self.assertIn(why, got[name])


class ParseTest(unittest.TestCase):
    def test_lines(self) -> None:
        P = S.parse_line
        self.assertEqual(P("python -m pip install --quiet -r requirements.txt")["kind"], "install")
        got = P("python -m unittest tests.a.test_b tests.a.test_c.K.test_x")
        self.assertEqual((got["kind"], got["targets"]), ("unittest", ["tests.a.test_b", "tests.a.test_c.K.test_x"]))
        got = P('X="$GITHUB_WORKSPACE/a" python -m unittest -v tests.a.test_b')
        self.assertEqual((got["env"], got["opts"], got["targets"]), (True, ["-v"], ["tests.a.test_b"]))
        got = P("python -I -B -m unittest discover -s dev -p 'test_*.py' -v")
        self.assertEqual((got["kind"], got["start"], got["pattern"], got["flags"]),
                         ("discover", "dev", "test_*.py", ["-I", "-B"]))
        self.assertEqual(P("python scripts/ci/test_x.py")["argv"], ["python", "scripts/ci/test_x.py"])
        self.assertEqual(P("bash scripts/ci/test_guard_main.sh")["argv"], ["bash", "scripts/ci/test_guard_main.sh"])
        self.assertEqual(P("python scripts/ci/mutation_check.py --part 3/11")["table"], "core")
        self.assertEqual(P("python scripts/ci/mutation_engine.py self")["table"], "self")
        for other in ("python scripts/ci/crosslayer_check.py", "python -m ruff check .", "echo hi",
                      "python -c 'print(1)'", "if [ -e x ]; then", "MODS=$(find tests -name 'test_*.py')"):
            with self.subTest(line=other):
                self.assertEqual(P(other)["kind"], "other")
        self.assertEqual(P("python -m unittest $MODS")["targets"], ["$MODS"])
        self.assertEqual(S.logical_lines("a \\\n  b\n# 注釈\n\nc\n"), ["a    b", "c"])

    def test_module_files_and_unselectable(self) -> None:
        files = {"tests/a/test_b.py", "tests/a/__init__.py", "pkg/__init__.py"}
        self.assertEqual(S.module_file(files, "tests.a.test_b.K.test_x"), "tests/a/test_b.py")
        self.assertEqual(S.module_file(files, "pkg"), "pkg/__init__.py")
        self.assertIsNone(S.module_file(files, "tests.a.test_z"))
        got = dict(S.unselectable([".github/actions/a/action.yml", "src/a.py", "deep/requirements-dev.txt",
                                   "x/.ci-leak-allow", "scripts/ci/mutation_engine.py", "docs/settings.json",
                                   ".claude/settings.local.json", ".github/workflows/x.yml"]))
        # workflow は、 試験の行のほかを変えたかを、 前の workflow と比べて決める（WorkflowTest）
        self.assertEqual(set(got), {".github/actions/a/action.yml", "deep/requirements-dev.txt", "x/.ci-leak-allow",
                                    "scripts/ci/mutation_engine.py", ".claude/settings.local.json"})

    def test_rows_and_parts(self) -> None:
        rows = [["a", "x.py", "1", "2", "tests.t1"], ["b", "y.py", "1", "2", "tests.t2"],
                ["c", "z.py", "1", "2", "tests.t1"], ["d", "w.py", "1", "2", "script:scripts/t.sh"]]
        files = {"tests/t1.py", "tests/t2.py", "scripts/t.sh"}
        got = S.select_rows(rows, [rows[0], rows[1], rows[2]], {"y.py", "scripts/t.sh"}, files)
        self.assertEqual(sorted(got), [1, 3])
        self.assertIn("表に足した・直した行", got[3])
        self.assertIn("変えたファイル y.py を壊す", got[1])
        parts = S.split_rows(rows, [0, 1, 2, 3], 2)
        self.assertEqual(sorted(i for p in parts for i in p), [0, 1, 2, 3])
        self.assertTrue(any({0, 2} <= set(p) for p in parts))     # 同じ検査の行は同じ組


if __name__ == "__main__":
    unittest.main()
