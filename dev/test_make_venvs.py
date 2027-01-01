"""開発の機体の venv を作る道具（dev/make_venvs.py）の試験。

偽の案件（Core の clone・配布物・この Repository の版の選択と宣言）で、版の選び方・入れる前の照らし・入れる命令の形・印と
守り・入れた後の確かめを照らす。venv は作らず、pip は流さない（命令を記録する偽物で照らす）。git は仮の clone に本物を流す。
案件に依らない共通の試験（正本は MirumeAI/.github の同じ道。MirumeAI/.github#237）。製品のパッケージの宣言は 2 つの形（部品と
extra を宣言する案件・何も宣言しない案件）で照らす。案件の Repository（`CI_ROOT`）の物を照らす試験は、案件の Repository を渡したときだけ流す（正本では、
雛形から作った最初の中身を、新しい案件を作る道具の試験が照らす）。据え付けの道具と同じ読み方かを照らす試験は、据え付けの道具を
持つ Repository でだけ流す。プラットフォームの試しの venv（--try。#470・#571）は、試しの束を作る道具（MirumeAI/.github の
scripts/platform/make_try_bundle.py）と同じ形の偽の束で照らす（この試験はその置き場を読まない。作った束を受ける往復の試験は
scripts/platform/test_try_round_trip.py）。

    python3 -I -B -m unittest discover -s dev -p 'test_*.py' -v
    CI_ROOT=<案件の Repository> python3 -I -B -m unittest discover -s <.github の clone>/dev -p 'test_*.py' -v   # 案件を照らす（#406）
"""
from __future__ import annotations

import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
#: 照らす案件の Repository。案件は試験を写さず、正本の試験を `CI_ROOT=<案件の Repository>` で流す（再利用 workflow の
#: 入力 `run-dev-venv-test`。MirumeAI/.github#406）。無ければ、この試験を置いた木（正本か、消すまでの写し）
CASE_REPO = Path(os.environ.get("CI_ROOT") or REPO).resolve()
#: 案件の Repository を `CI_ROOT` で渡したか（渡したのに案件でなければ、案件の試験を飛ばさずに落とす）
CASE_GIVEN = bool(os.environ.get("CI_ROOT"))
#: 照らす木が案件の Repository か（根に versions.yaml と pyproject.toml がある。正本〔MirumeAI/.github〕には無い）
IN_CASE = (CASE_REPO / "versions.yaml").is_file() and (CASE_REPO / "pyproject.toml").is_file()
NOT_IN_CASE = "案件の Repository でない（正本では、新しい案件を作る道具の試験が雛形から作った中身を照らす）"
#: 試験が読む versions.yaml（案件の Repository ではその物。 正本では雛形の物を読み、 案件の中でだけ流れる試験にしない。
#: #282 で戻り値の形を替えたのに、 案件の中でだけ流れた試験の読み方が前の形のまま残った。 #285）
VERSIONS_YAML = CASE_REPO / "versions.yaml" if IN_CASE else REPO / "templates" / "customer-project" / "versions.yaml"
#: 据え付けの道具（読み方を同じにする相手。案件の Repository は持たないことがある）
INSTALL_VENVS = REPO / "deploy" / "bundle" / "install_venvs.py"
NO_INSTALL = "据え付けの道具（deploy/bundle/install_venvs.py）を持たない Repository"
#: 記録の検査（versions.yaml の形の版ごとの Core の節の鍵を同じ表で持つ相手）
RECORD_CHECK = REPO / "scripts" / "ci" / "release_record_check.py"
NO_RECORD_CHECK = "記録の検査（scripts/ci/release_record_check.py）を持たない Repository"
#: 再利用 workflow（正本にだけある）と、案件がこの試験を流す入力・段（#406）
REUSABLE = REPO / ".github" / "workflows" / "basic-checks-reusable.yml"
REUSABLE_INPUT = "run-dev-venv-test"
PORT_STEP = "開発の機体の venv の道具の試験"
_CALLS_REUSABLE = re.compile(r"^\s*(?:-\s*)?uses:\s*MirumeAI/\.github/\.github/workflows/basic-checks-reusable\.yml@", re.M)
_INPUT_ON = re.compile(rf"^\s*{REUSABLE_INPUT}:\s*true\s*(?:#.*)?$", re.M)
#: 案件が自分の段で試験を流す形（写しを消すまで）
_RUNS_TESTS = re.compile(r"^\s*(?:-\s*)?(?:run:\s*)?python3?\s.*-m unittest discover -s (?:\S*/)?dev -p '?(?:test_\*\.py|test_make_venvs\.py)'?",
                         re.M)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MV = _load("make_venvs", HERE / "make_venvs.py")
_A, _B, _C = "a" * 40, "b" * 40, "c" * 40
#: Core の名前（MirumeAI/development-docs#687 の名前の対応表）。 道具の定数をこの表と照らし、偽の命令もこの表で答える。
#: 撮像側の lock と束の release.json の中の GDM の節の名前は、 新しい名前 `gdm_inspection` を先に、 無ければ前の名前 `pdm`
#: （撮像側の公開の面。 撮像側は v0.24.0 から新しい名前で書く。 MirumeAI/development-docs#1226 の表 N13。 MirumeAI/.github#591）
NEW = {"ia_clone": "GDM-inspection-engine", "pdm_clone": "GDM-inspection", "ia_package": "mirumeai_gdm_inspection_engine",
       "pdm_package": "mirumeai_gdm_inspection", "ia_dist": "mirumeai-gdm-inspection-engine",
       "pdm_dist": "mirumeai-gdm-inspection", "head": "mirumeai_gdm_inspection.", "lock": "gdm_inspection.lock.json",
       "lock_sections": ("gdm_inspection", "pdm"), "lock_tool": "scripts/check_gdm_lock.py",
       "ia_key": "gdm_inspection_engine", "pdm_key": "gdm_inspection"}
#: 段 6 で外した前の名前（MirumeAI/.github#281。 互換の期間〔#270・#274〕は受けた）。 道具が受けないことを照らす
FORMER = {"ia_clone": "Image-Acquisition-PDM", "pdm_clone": "PDM", "ia_package": "mirumeai_ia", "pdm_package": "mirumeai_pdm",
          "ia_dist": "mirumeai-image-acquisition", "pdm_dist": "mirumeai-pdm", "head": "mirumeai_pdm.",
          "lock": "pdm.lock.json", "lock_tool": "scripts/check_pdm_lock.py", "ia_key": "image_acquisition_pdm",
          "pdm_key": "pdm"}
_HASH = " --hash=sha256:" + "a" * 64
#: 配布物の束の置き場の新しい名前（MirumeAI/.github#274。 development-docs#687 の名前の対応表で決めた物）。 前の名前の置き場
#: （ia・pdm）は、 v0.10.0 までの束を読むために残す（#281）。 道具の定数をこの表と照らす
NEW_PLACES = {"ia": "gdm-inspection-engine", "pdm": "gdm-inspection"}


#: 偽の案件の製品のパッケージ（部品と extra を宣言する形。PDM の差し込みの群でない群の登録は照らさない）
PARTS_PYPROJECT = """\
[build-system]
requires = ["setuptools==84.2.1", "wheel==0.48.0"]
build-backend = "setuptools.build_meta"

[project]
name = "fake-case"
dynamic = ["version"]
dependencies = ["PyYAML>=6.0,<7"]

[project.optional-dependencies]
parts = [
  "numpy==2.2.6",   # 判定の venv の lock の版
]

[project.scripts]
fake-case = "fake_case.cli:main"

[project.entry-points."mirumeai_gdm_inspection.extra_checks"]
check_a = "fake_case.parts.checks"

[project.entry-points."mirumeai_gdm_inspection.extract_methods"]
method_b = "fake_case.parts.methods:B"
method_a = "fake_case.parts.methods:A"

[project.entry-points."other.group"]
x = "fake_case.other"

[tool.setuptools.dynamic]
version = {attr = "fake_case.__version__"}
"""
_CHECKS, _METHODS = "mirumeai_gdm_inspection.extra_checks", "mirumeai_gdm_inspection.extract_methods"
_CHECK = ["check_a", "fake_case.parts.checks"]
_METHOD_A, _METHOD_B = ["method_a", "fake_case.parts.methods:A"], ["method_b", "fake_case.parts.methods:B"]
PARTS = {_CHECKS: [_CHECK], _METHODS: [_METHOD_A, _METHOD_B]}
#: 撮像側の公開の面の差し込みの群の頭（撮像側の docs/public_api.md の「差し込みの群」）と、 見本の群（製品の画面と API の群）。
#: 撮像側の頭は、 `.` を外した判定側の頭（mirumeai_gdm_inspection）で始まる（#803）
_ENGINE_HEAD = "mirumeai_gdm_inspection_engine."
_ENGINE_WEB, _ENGINE_CAMERAS = _ENGINE_HEAD + "web_extensions", _ENGINE_HEAD + "cameras"
#: 判定側の群と撮像側の群の両方に登録する、 偽の案件の製品のパッケージ
ENGINE_PYPROJECT = PARTS_PYPROJECT + (f'\n[project.entry-points."{_ENGINE_WEB}"]\nsample_ui = "fake_case.web:extend"\n'
                                      f'\n[project.entry-points."{_ENGINE_CAMERAS}"]\nsample_cam = "fake_case.cam"\n')
ENGINE_PARTS = {**PARTS, _ENGINE_WEB: [["sample_ui", "fake_case.web:extend"]], _ENGINE_CAMERAS: [["sample_cam", "fake_case.cam"]]}

#: 偽の案件の製品のパッケージ（部品も extra も宣言しない形）
PLAIN_PYPROJECT = """\
[project]
name = "plain-case"
dynamic = ["version"]
dependencies = ["PyYAML>=6.0,<7"]

[project.scripts]
"plain-case" = "plain_case.cli:main"
"""
#: 形 → (配布物の名前, Python の名前, 根の pyproject.toml, 部品の登録, extra)
SHAPES = {"parts": ("fake-case", "fake_case", PARTS_PYPROJECT, PARTS, ["parts"]),
          "plain": ("plain-case", "plain_case", PLAIN_PYPROJECT, {}, [])}


def git(*args, cwd=None):
    base = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "-c", "init.defaultBranch=main",
            "-c", "commit.gpgsign=false"]
    return subprocess.run(base + [str(a) for a in args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit_all(clone, message="x"):
    git("add", "-A", cwd=clone)
    git("commit", "-q", "-m", message, cwd=clone)
    return git("rev-parse", "HEAD", cwd=clone)


def write_sums(release):
    """偽の撮像側の配布物の SHA256SUMS（SHA256SUMS と release.json のほかの全部）を書き、その sha256 を返す。"""
    rows = []
    for path in sorted(release.rglob("*")):
        rel = path.relative_to(release).as_posix()
        if path.is_file() and not path.is_symlink() and rel not in ("SHA256SUMS", "release.json"):
            rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}\n")
    (release / "SHA256SUMS").write_text("".join(rows), encoding="utf-8")
    return hashlib.sha256((release / "SHA256SUMS").read_bytes()).hexdigest()


def ia_bundle(release, commit, web=("numpy==2.2.6",), guard=("cryptography==50.0.2",), tag="v1", version="1.0.0",
              dist=NEW["ia_dist"], python="3.12.9"):
    """偽の撮像側の配布物（release.json と 2 つの lock と撮像側の wheel。どちらの lock も撮像側自身〔dist〕の行を持つ）。
    release.json の build.python は、 束を組んだ Python（None なら書かない。 #632）。"""
    release.mkdir(parents=True, exist_ok=True)
    record = {"tag": tag, "commit": commit, "version": version}
    if python is not None:
        record["build"] = {"tool": "scripts/build_release_bundle.py", "python": python}
    (release / "release.json").write_text(json.dumps(record), encoding="utf-8")
    own = f"{dist}=={version}"
    for name, rows in (("requirements-web.lock", web), ("requirements-guard.lock", guard)):
        (release / name).write_text("# 注釈\n" + "".join(r + _HASH + "\n" for r in (*rows, own)), encoding="utf-8")
    (release / "wheelhouse").mkdir(exist_ok=True)
    (release / "wheelhouse" / f"{dist.replace('-', '_')}-{version}-py3-none-any.whl").write_bytes(b"wheel")
    write_sums(release)
    return release


def fake_venv_python(venv):
    """偽の venv の実行できる bin/python と、 その本体の置き場（bin/）を home に書いた pyvenv.cfg（venv の Python の置き場の
    照らし〔home_problem。 #652〕に合う形）。 bin/python の道を返す。"""
    py = venv / "bin" / "python"
    py.parent.mkdir(parents=True, exist_ok=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    py.chmod(0o755)
    (venv / "pyvenv.cfg").write_text(f"home = {py.parent.resolve()}\ninclude-system-site-packages = false\n", encoding="utf-8")
    return py


def real_venv(venv, python):
    """`python -m venv` が作る形の venv（bin/<名前> は渡した Python の道〔辿らない絶対の道〕へのリンク、 bin/python と
    bin/python3 はそのリンクへの相対のリンク、 pyvenv.cfg の home は渡した道の置き場）。 venv を作る命令は流さない（#652）。"""
    exe = Path(os.path.abspath(python))
    (venv / "bin").mkdir(parents=True, exist_ok=True)
    (venv / "bin" / exe.name).symlink_to(exe)
    for name in ("python", "python3"):
        if name != exe.name:
            (venv / "bin" / name).symlink_to(exe.name)
    (venv / "pyvenv.cfg").write_text(f"home = {exe.parent}\ninclude-system-site-packages = false\nversion = 3.12.9\n",
                                     encoding="utf-8")
    return venv


def installs(calls):
    return [c for c in calls if "pip" in c and "install" in c]


def core_named(arg):
    """pip の引数が Core の配布物を名前で書いた物か（書き方の違い・extra・版を吸収する。PDM の前の名前 `pdm` も）。"""
    head = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", arg)
    return bool(head) and MV.normalize(head.group(0)) in set(MV.CORE_DISTS)


class Tmp(unittest.TestCase):
    """一時のフォルダと偽の案件の部品（試験は持たない）。`shape` は製品のパッケージの宣言の形。"""

    shape = "parts"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "repo"

    def write(self, rel, text):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    @property
    def dist(self):
        return SHAPES[self.shape][0]

    @property
    def package(self):
        return SHAPES[self.shape][1]

    @property
    def parts(self):
        return SHAPES[self.shape][3]

    def product(self, version="0.1.0"):
        """偽の製品のパッケージ（根の pyproject.toml と `src/<Python の名前>/__init__.py`）。"""
        self.write("repo/pyproject.toml", SHAPES[self.shape][2])
        self.write(f"repo/src/{self.package}/__init__.py", f'"""偽物。"""\n\n__version__ = "{version}"\n')

    def versions(self, ia=_A, pdm=_B, dev=None, ia_sums=None):
        """この Repository の versions.yaml（形の版 3）。"""
        sums = f'  sha256sums_sha256: "{ia_sums}"  # 束の SHA256SUMS の sha256\n' if ia_sums else ""
        text = ("schema_version: 3\n# 注釈 commit: " + _C + "\n"
                f"gdm_inspection_engine:\n  repository: MirumeAI/GDM-inspection-engine\n  tag: v1\n  commit: {ia}\n{sums}"
                f"gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n  tag: v2\n  commit: {pdm}\n")
        self.write("repo/versions.yaml", text)
        if dev is not None:
            self.write("repo/versions.dev.yaml", dev)
        return self.repo

    def release(self, tag, commit, version="1.0.0", place="pdm"):
        self.write(f"wheelhouse/{place}/{tag}/release.json", json.dumps({"tag": tag, "commit": commit, "version": version}))
        return self.tmp / "wheelhouse" / place / tag

    def clone(self, name, n=1):
        """仮の clone（n 個の commit）と、その commit の並び。"""
        clone = self.tmp / name
        git("init", "-q", clone)
        commits = []
        for i in range(n):
            (clone / "f.txt").write_text(f"{i}\n", encoding="utf-8")
            commits.append(commit_all(clone, str(i)))
        return clone, commits


# ---------------------------------------------------------------- 宣言の読み方

try:
    import tomllib                                                  # Python 3.11 から。3.10 では読み手の照らしだけ流す
except ImportError:
    tomllib = None


def toml_shape(value):
    """tomllib の結果を、この読み手の形（文字列と表と並びのほかは SCALAR）にする。"""
    if isinstance(value, dict):
        return {k: toml_shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [toml_shape(v) for v in value]
    return value if isinstance(value, str) else MV.SCALAR


def _without_docs(node):
    """関数と class の説明の文を外した写し（説明の言い回しは道具ごとに違ってよい。照らすのは中身）。"""
    node = copy.deepcopy(node)
    for n in ast.walk(node):
        if (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)
                and isinstance(n.body[0].value.value, str)):
            n.body = n.body[1:] or [ast.Pass()]
    return node


def top_defs(path, names):
    """ファイルの一番上の段の、名指しした関数・class・代入の中身（ast の文字列）。"""
    out = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
            out[node.name] = ast.dump(_without_docs(node))
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id in names):
            out[node.targets[0].id] = ast.dump(node.value)
    return out


#: 据え付けの道具と同じ形でなければならない物（読み手・versions.yaml の strict の読み方・pip の環境・宣言の名前の決まり）
SAME_AS_INSTALL = ("TomlError", "_TOML_BARE", "_TOML_CTRL", "_TOML_ESCAPES", "_TOML_TIME", "_TOML_SCALAR", "SCALAR", "_Toml",
                   "read_toml", "PLAIN_KEY", "STRICT_VALUE", "STRICT_CHARS", "strict_text", "strict_line", "pip_env",
                   "normalize", "PARTS_GROUP", "FORMER_PARTS_GROUP", "PRODUCT_NAME", "DECL_NAME",
                   # 撮像側の差し込みの群の頭と、 頭の区別（MirumeAI/.github#803・#805）
                   "ENGINE_PARTS_GROUP", "PARTS_HEADS", "parts_head",
                   # versions.yaml の形の版と前の Core の鍵（MirumeAI/.github#281）、 配布物の束の置き場の旧新の名前（#274）
                   "VERSIONS_SCHEMA", "FORMER_KEYS", "versions_schema", "BUNDLE_DIRS", "bundle_places", "tagged_bundles",
                   # venv の Python の版を束の記録から読む決まり（#632）
                   "PYTHONS", "OS_PYTHONS", "PY_RECORD", "CP_TAG", "record_python", "wheel_python", "abi_pythons",
                   "other_pythons", "py_text", "bundle_python", "missing_python")


class Declaration(Tmp):
    """案件に依る所を根の pyproject.toml から読む（read_declaration。development-docs #549 の決定 D）。"""

    def test_both_shapes_are_read(self):
        for shape, (dist, package, _text, parts, extras) in SHAPES.items():
            with self.subTest(shape=shape):
                self.shape = shape
                self.product()
                d = MV.read_declaration(self.repo)
                self.assertEqual(d, {"name": dist, "package": package, "extras": extras, "parts": parts})
                self.assertEqual(MV.product_version(self.repo, package), "0.1.0")

    def test_malformed_declarations_stop(self):
        self.product()
        good = SHAPES["parts"][2]
        cases = {
            "[project] が無い": ("[tool.x]\nname = \"x\"\n", r"\[project\] がありません"),
            "name が無い": ("[project]\nversion = \"1\"\n", "使えない字"),
            "数字で始まる name": ("[project]\nname = \"1x\"\n", "使えない字"),
            "点のある name": ("[project]\nname = \"a.b\"\n", "使えない字"),
            "extra が並びでない": (good.replace("parts = [\n  \"numpy==2.2.6\",   # 判定の venv の lock の版\n]",
                                                "parts = \"numpy\""), "optional-dependencies"),
            "群が空": (good + "\n[project.entry-points.\"mirumeai_gdm_inspection.empty\"]\n", "mirumeai_gdm_inspection.empty"),
            "群の名前が空": (good + "\n[project.entry-points.\"mirumeai_gdm_inspection.\"]\na = \"b\"\n", "mirumeai_gdm_inspection."),
            "入口が文字列でない": (good + "\n[project.entry-points.\"mirumeai_gdm_inspection.x\"]\na = 1\n", "mirumeai_gdm_inspection.x"),
            "読めない TOML": ("[project\n", "pyproject.toml を読めません"),
            "複数行の文字列": ("[project]\nname = \"x\"\ndescription = \"\"\"a\nb\"\"\"\n", "pyproject.toml を読めません"),
            "同じ鍵を 2 度": ("[project]\nname = \"x\"\nname = \"y\"\n", "pyproject.toml を読めません"),
        }
        for label, (text, words) in cases.items():
            with self.subTest(label):
                self.write("repo/pyproject.toml", text)
                with self.assertRaisesRegex(MV.Stop, words):
                    MV.read_declaration(self.repo)
        (self.repo / "pyproject.toml").write_bytes(b"[project]\nname = \"\xff\"\n")
        with self.assertRaisesRegex(MV.Stop, "UTF-8"):
            MV.read_declaration(self.repo)
        target = self.write("elsewhere.toml", good)
        (self.repo / "pyproject.toml").unlink()
        (self.repo / "pyproject.toml").symlink_to(target)
        with self.assertRaisesRegex(MV.Stop, "根に pyproject.toml がありません"):
            MV.read_declaration(self.repo)
        (self.repo / "pyproject.toml").unlink()
        with self.assertRaisesRegex(MV.Stop, "根に pyproject.toml がありません"):
            MV.read_declaration(self.repo)

    def test_the_product_version(self):
        self.product()
        (self.repo / "src" / "fake_case" / "__init__.py").write_text('"""版が無い。"""\n', encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "__version__ がありません"):
            MV.product_version(self.repo, "fake_case")
        shutil.rmtree(self.repo / "src")
        with self.assertRaisesRegex(MV.Stop, "読めません"):
            MV.product_version(self.repo, "fake_case")

    @unittest.skipIf(tomllib is None, "tomllib の無い Python（3.10）。読み手は据え付けの道具と同じ形かを下の試験で照らす")
    def test_it_reads_like_tomllib(self):
        for shape, (_d, _p, text, _parts, _extras) in SHAPES.items():
            with self.subTest(shape=shape):
                self.assertEqual(MV.read_toml(text), toml_shape(tomllib.loads(text)))
        if IN_CASE:
            text = (CASE_REPO / "pyproject.toml").read_text(encoding="utf-8")
            self.assertEqual(MV.read_toml(text), toml_shape(tomllib.loads(text)))

    @unittest.skipUnless(INSTALL_VENVS.is_file(), NO_INSTALL)
    def test_the_reading_is_the_one_of_the_install_tool(self):
        """TOML の読み手・versions.yaml の strict の読み方・pip の環境・宣言の名前の決まりは、据え付けの道具と同じ形（説明の
        文のほかは同じ中身）。宣言は同じ物を読む（部品の登録の名前・extra・名前）。"""
        mine = top_defs(HERE / "make_venvs.py", SAME_AS_INSTALL)
        theirs = top_defs(INSTALL_VENVS, SAME_AS_INSTALL)
        self.assertEqual(sorted(mine), sorted(SAME_AS_INSTALL))
        self.assertEqual(sorted(theirs), sorted(SAME_AS_INSTALL))
        for name in SAME_AS_INSTALL:
            with self.subTest(name):
                self.assertEqual(mine[name], theirs[name])
        iv = _load("install_venvs_for_dev", INSTALL_VENVS)
        for shape in SHAPES:
            with self.subTest(shape=shape):
                self.shape = shape
                self.product()
                a, b = MV.read_declaration(self.repo), iv.read_declaration(self.repo)
                self.assertEqual((a["name"], a["package"], a["extras"]), (b["name"], b["package"], b["extras"]))
                self.assertEqual({g: [n for n, _v in rows] for g, rows in a["parts"].items()}, b["parts"])
        # 撮像側の差し込みの群（#803）も、 据え付けの道具と同じ物を読む（#805）
        self.shape = "parts"
        self.product()
        self.write("repo/pyproject.toml", ENGINE_PYPROJECT)
        a, b = MV.read_declaration(self.repo), iv.read_declaration(self.repo)
        self.assertEqual({g: [n for n, _v in rows] for g, rows in a["parts"].items()}, b["parts"])
        self.assertEqual(sorted(b["parts"]), sorted([_CHECKS, _METHODS, _ENGINE_WEB, _ENGINE_CAMERAS]))

    @unittest.skipUnless(IN_CASE, NOT_IN_CASE)
    def test_the_repository_declaration_is_read(self):
        """この Repository の根の pyproject.toml を、宣言の読み方で読め、Python の名前のパッケージに版と `doctor` を呼ぶ
        `python -m` の入口がある。"""
        d = MV.read_declaration(CASE_REPO)
        self.assertRegex(MV.product_version(CASE_REPO, d["package"]), r"\S")
        self.assertTrue((CASE_REPO / "src" / d["package"] / "__main__.py").is_file(), d["package"])


class TheGivenCase(unittest.TestCase):
    """`CI_ROOT` で渡した案件の Repository（#406）。渡したのに案件でない木なら、案件の試験を飛ばして合格にせず落とす。案件の
    workflow がこの試験を流すことも照らす（前は案件に置いた試験の写しを、案件の段が流していた）。"""

    def test_the_given_root_is_a_case(self):
        if CASE_GIVEN and not IN_CASE:
            self.fail(f"CI_ROOT（{CASE_REPO.name}）が案件の Repository ではありません（根に versions.yaml と pyproject.toml が"
                      "ありません）。案件の試験を飛ばして合格にしません")

    @unittest.skipUnless(IN_CASE, NOT_IN_CASE)
    def test_the_case_workflow_runs_these_tests(self):
        """案件の workflow が、再利用 workflow の呼び出しの `run-dev-venv-test: true` か、この試験を流す段を持つ。入力を false に
        した呼び出しでは、この試験そのものが流れないので、ここは流れている呼び出しの形を照らす。"""
        found = []
        for wf in sorted((CASE_REPO / ".github" / "workflows").glob("*.y*ml")):
            body = "\n".join(ln for ln in wf.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#"))
            if _RUNS_TESTS.search(body) or (_CALLS_REUSABLE.search(body) and _INPUT_ON.search(body)):
                found.append(wf.name)
        self.assertTrue(found, f"案件の workflow が、venv の道具の試験を流していません（再利用 workflow の呼び出しの "
                               f"{REUSABLE_INPUT}: true か、この試験を流す段）")


@unittest.skipUnless(REUSABLE.is_file(), "再利用 workflow は正本にだけある")
class ThePortStepTest(Tmp):
    """**再利用 workflow の、この試験を流す段の形**（#406）。混入の検査の段と同じく、入力が true のときだけ、`CI_ROOT` を呼び
    出し側に向け、`-I -B` で、呼び出し側のガードを流す段より前で流す。入力の既定は false。"""

    def test_the_step_of_the_reusable_workflow(self):
        text = REUSABLE.read_text(encoding="utf-8")
        lines = text.splitlines()
        uses = [i for i, ln in enumerate(lines) if "validators/dev" in ln and not ln.strip().startswith("#")]
        self.assertEqual(len(uses), 1, "再利用 workflow の中でこの試験を流す段は 1 つだけ")
        start = max(i for i in range(uses[0] + 1) if lines[i].strip().startswith("- name:"))
        step = [ln.strip() for ln in lines[start:uses[0] + 1] if ln.strip() and not ln.strip().startswith("#")]
        self.assertEqual(step, [f"- name: {PORT_STEP}",
                                f"if: ${{{{ inputs.{REUSABLE_INPUT} }}}}",
                                "env:",
                                "CI_ROOT: ${{ github.workspace }}/target",
                                "run: python -I -B -m unittest discover -s validators/dev -p 'test_*.py' -v"])
        m = re.search(rf"^      {REUSABLE_INPUT}:\n(?:        .*\n)*?        default: (\S+)\n", text, re.M)
        self.assertIsNotNone(m, f"入力 {REUSABLE_INPUT} の宣言")
        self.assertEqual(m.group(1), "false")
        guard = [i for i, ln in enumerate(lines) if ln.strip() == "- name: guard-main.sh の回帰テスト"]
        self.assertEqual(len(guard), 1)
        self.assertLess(uses[0], guard[0], "呼び出し側の hook を流す段より前に置く（その後の段は書き換えられた環境で動きうる）")

    def fake_case(self, workflow):
        self.product()
        self.versions()
        self.write(f"repo/src/{self.package}/__main__.py", '"""偽物。"""\n')
        self.write("repo/.github/workflows/basic-checks.yml", workflow)
        return self.repo

    def run_case_tests(self, root):
        """この試験の、案件を照らす試験だけを、CI_ROOT を root にして流す（段と同じ `-I -B`）。"""
        env = {k: v for k, v in os.environ.items() if k != "CI_ROOT"}
        env["CI_ROOT"] = str(root)
        r = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(HERE), "-p",
                            "test_make_venvs.py", "-k", "TheGivenCase", "-k", "test_the_repository_declaration_is_read",
                            "-v"], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_a_given_case_runs_the_case_tests(self):
        call = ("on:\n  pull_request:\njobs:\n  checks:\n"
                "    uses: MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main\n"
                f"    with:\n      {REUSABLE_INPUT}: true\n")
        root = self.fake_case(call)
        rc, out = self.run_case_tests(root)
        self.assertEqual(rc, 0, out[-1500:])
        self.assertIn("Ran 3 tests", out)
        self.assertNotIn("skipped", out)
        # 呼び出しが入力を true にしていない案件は落ちる
        self.write("repo/.github/workflows/basic-checks.yml", call.replace("true", "false"))
        rc, out = self.run_case_tests(root)
        self.assertNotEqual(rc, 0, out[-1500:])
        self.assertIn("venv の道具の試験を流していません", out)
        # 写しを消すまでの形（自分の段で試験を流す）は、流している形
        self.write("repo/.github/workflows/basic-checks.yml",
                   "on:\n  pull_request:\njobs:\n  dev:\n    steps:\n"
                   "      - run: python -I -B -m unittest discover -s dev -p 'test_*.py' -v\n")
        self.assertEqual(self.run_case_tests(root)[0], 0)

    def test_a_given_root_that_is_not_a_case_fails(self):
        for name, files in (("empty", {}), ("no-versions", {"pyproject.toml": "[project]\nname = 'x'\n"})):
            with self.subTest(name=name):
                root = self.tmp / name
                root.mkdir()
                for rel, text in files.items():
                    (root / rel).write_text(text, encoding="utf-8")
                rc, out = self.run_case_tests(root)
                self.assertNotEqual(rc, 0, out[-1500:])
                self.assertIn("案件の Repository ではありません", out)


# ---------------------------------------------------------------- 版の選び方

#: versions.yaml の strict の読み方が止めたときの文（どの照らしで止めたか）
_STRICT_STOP = ("字下げは 2 つの空白|鍵は字のまま|値は `:` の後に空白|見出しの行には、 値を書かない|字下げにタブ|使えない字"
                "|文書の区切りの印")


def strict_bad(text):
    """YAML では同じ鍵・別の深さ・文字列の中になり、道具と YAML の読み手が別の値を読みうる versions.yaml。
    text は gdm_inspection_engine の節に `  commit: <_A>` の行を持つ versions.yaml。"""
    line = f"  commit: {_A}\n"
    c = _C
    head = ('"gdm_inspection_engine":', "'gdm_inspection_engine':", "gdm_inspection_engine :", "? gdm_inspection_engine\n:",
            "!!str gdm_inspection_engine:", "&a gdm_inspection_engine:", '"gdm\\x5Finspection_engine":',
            "gdm\\x5Finspection_engine:", "\xa0gdm_inspection_engine:", "\u3000gdm_inspection_engine:", "---\ngdm_inspection_engine:")
    inner = (f"  commit : {c}", f'  "commit": {c}', f"  !!str commit: {c}", f"  &b commit: {c}", f"   commit: {c}",
             f" commit: {c}", f"\tcommit: {c}", f"  \tcommit: {c}", f"  extra:\n    commit: {c}", f"  - commit: {c}", "  <<: *x",
             f"  \xa0commit: {c}", f"  commit:{c}", f"  commit:\t{c}", f"  commit: [{c}]", f"  commit: {{a: {c}}}",
             "  commit: |", "  commit: >", f"  commit: &x {c}", "  commit: *x", f"  commit: !!str {c}", f'  commit: "{c}" "x"',
             f"  commit: {c}#x", '  repository: "x/y', "  repository: 'x/y", "  repository: x y")
    out = [text + f"{h}\n  commit: {c}\n" for h in head]
    out += [text.replace(line, line + i + "\n") for i in inner]
    # Core の節の見出しの行で流れの形と引用符を始め、字下げした行を YAML では文字列の中に隠す
    out.append(text.replace("gdm_inspection_engine:\n", 'gdm_inspection_engine: {repository: "x\n')
               .replace(line, line + f'  repository: y", commit: {c}}}\n'))
    # 複数行の引用符を一番上の字下げの行で閉じ、後ろの行を YAML では同じ節の続きにする
    out.append(text.replace(line, f'  repository: "x/y\n{line}zz: 1"\n  commit: {c}\n'))
    out.append(text + f'zz:\n  a: "x\ngdm_inspection_engine:\n# "\n  commit: {c}\n')
    # Core の節の見出しの行の字のままの値
    out.append(text.replace("gdm_inspection_engine:\n", "gdm_inspection_engine: x\n"))
    # YAML の読み手によって行の区切りになる字・制御の字・BOM（注釈の後ろの行が、読み手によって注釈の中に隠れる）
    out += [text.replace(line, line + f"  # 注釈{ch}  commit: {c}\n")
            for ch in ("\x85", "\u2028", "\u2029", "\x0b", "\x0c", "\x1c", "\x00", "\x80", "\x9b", "\x9f")]
    out.append("\ufeff" + text)
    return out


def dev_strict_bad():
    """道具が止める versions.dev.yaml と、止めたときの文の並び（黙って読み飛ばして versions.yaml の版に落とさない形。#283・
    #296・#300）。記録の検査の試験も、この並びを読み込んで、記録の検査がどれも断ることを照らす（MirumeAI/.github#335）。"""
    return ((f"other:\n  gdm_inspection: {_C}\n", "知らない鍵 other"),
            (f"schema_version: 1\n  gdm_inspection: {_C}\n", "2 行目: 字下げした行"),
            (f"schema_version: 1\n\tgdm_inspection: {_C}\n", "2 行目: 字下げした行"),
            (f'"gdm_inspection": {_C}\n', "1 行目: 鍵は字のまま"),
            (f"'gdm_inspection': {_C}\n", "1 行目: 鍵は字のまま"),
            (f"gdm_inspection : {_C}\n", "1 行目: 鍵は字のまま"),
            (f"? gdm_inspection\n: {_C}\n", "1 行目: 鍵は字のまま"),
            (f"{{gdm_inspection: {_C}}}\n", "1 行目: 鍵は字のまま"),
            # 流れの形は、 形の版を中に持ち YAML として読めても止める（MirumeAI/.github#335）
            (f"{{gdm_inspection: {_C}, schema_version: 1}}\n", "1 行目: 鍵は字のまま"),
            (f"{{schema_version: 1, gdm_inspection: {_C}}}\n", "1 行目: 鍵は字のまま"),
            (f"gdm_inspecton: {_C}\n", "知らない鍵 gdm_inspecton"),
            (f"gdm_inspection: [{_C}]\n", "1 行目: 値は"),
            (f"gdm_inspection:{_C}\n", "1 行目: 値は"),
            (f"schema_version: 1\nschema_version: 1\n", "schema_version が 2 つ"),
            # 形の版は字のままの 1 だけ（無い・真偽・小数・引用符・別の版・別の書き方を止める。
            # versions.yaml の版と同じ字のままの読み方。 記録の検査も断る。 MirumeAI/.github#300・#328）
            (f"gdm_inspection: {_C}\n", "schema_version がありません"),
            (f"schema_version: true\ngdm_inspection: {_C}\n", "schema_version が 1 ではありません"),
            (f"schema_version: 1.0\ngdm_inspection: {_C}\n", "schema_version が 1 ではありません"),
            (f'schema_version: "1"\ngdm_inspection: {_C}\n', "schema_version が 1 ではありません"),
            (f"schema_version: 2\ngdm_inspection: {_C}\n", "schema_version が 1 ではありません"),
            (f"schema_version: 0x1\ngdm_inspection: {_C}\n", "schema_version が 1 ではありません"),
            (f"schema_version:\ngdm_inspection: {_C}\n", "schema_version が 1 ではありません"),
            # タブ・ASCII でない空白だけの行は読み飛ばさない（YAML の読み手が断る・字として読む。 #296）
            (f"schema_version: 1\n\t\ngdm_inspection: {_C}\n", "2 行目: 字下げした行"),
            (f"schema_version: 1\n\xa0\ngdm_inspection: {_C}\n", "2 行目: 字下げした行"),
            (f"schema_version: 1\n\u3000\ngdm_inspection: {_C}\n", "2 行目: 字下げした行"),
            # 文書の区切りの印は、 印だと名指して止める（#296）
            (f"---\nschema_version: 1\ngdm_inspection: {_C}\n", "1 行目: 文書の区切りの印"),
            (f"schema_version: 1\ngdm_inspection: {_C}\n...\n", "3 行目: 文書の区切りの印"),
            (f"gdm_inspection: {_C}\u2028gdm_inspection_engine: {_C}\n", "使えない字"),
            ("\ufeff" + f"gdm_inspection: {_C}\n", "使えない字"))


class Pins(Tmp):
    """開発の版の commit: versions.dev.yaml にあればそれ、無ければ versions.yaml。"""

    def test_pins_from_versions_yaml(self):
        pins, source = MV.read_pins(self.versions())
        self.assertEqual(pins, {"gdm_inspection_engine": _A, "gdm_inspection": _B})
        self.assertEqual(set(source.values()), {"versions.yaml"})

    def test_lines_of_ascii_spaces_are_skipped_in_versions_dev_yaml(self):
        """versions.dev.yaml の空の行と ASCII の空白だけの行は、 versions.yaml の読み方と同じに読み飛ばす（MirumeAI/.github#296）。"""
        repo = self.versions(dev=f"schema_version: 1\n   \n\ngdm_inspection: {_C}\n  \n")
        pins, source = MV.read_pins(repo)
        self.assertEqual(pins["gdm_inspection"], _C)
        self.assertEqual(source["gdm_inspection"], "versions.dev.yaml")

    def test_dev_pins_win_and_a_missing_one_falls_back(self):
        repo = self.versions(dev=f"schema_version: 1\ngdm_inspection: {_C}  # 試す直し\n")
        pins, source = MV.read_pins(repo)
        self.assertEqual(pins, {"gdm_inspection_engine": _A, "gdm_inspection": _C})
        self.assertEqual(source, {"gdm_inspection_engine": "versions.yaml", "gdm_inspection": "versions.dev.yaml"})

    def test_unselected_versions_stop(self):
        with self.assertRaisesRegex(MV.Stop, "gdm_inspection の commit が versions.dev.yaml にも versions.yaml（gdm_inspection の節）"):
            MV.read_pins(self.versions(pdm="null"))
        with self.assertRaises(MV.Stop):
            MV.read_pins(self.versions(pdm="abc"))           # 40 桁でない

    def test_versions_dev_yaml_is_read_strictly(self):
        self.versions()
        dev = self.repo / "versions.dev.yaml"
        dev.write_text("schema_version: 1\ngdm_inspection: abc\n", encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "40 桁"):
            MV.read_pins(self.repo)
        dev.write_text(f"gdm_inspection: {_C}\ngdm_inspection: {_A}\n", encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "2 つ"):
            MV.read_pins(self.repo)
        # 黙って読み飛ばして versions.yaml の版に落とさない形（#283）。 この道具はどれも止める。 記録の検査の `--dev-pin` も、
        # 行をこの道具と同じ strict の読み方で照らし（#306）、 どれも断る（記録の検査の試験がこの並びを読み込んで照らす。 #328・#335）
        for text, words in dev_strict_bad():
            with self.subTest(text=text):
                dev.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, words):
                    MV.read_pins(self.repo)
        # 字のままの書き方は読む（注釈・空の行・引用符で閉じた値・注釈つきの値・注釈つきの形の版）
        dev.write_text(f"# 開発中の固定\nschema_version: 1  # 形の版\n\ngdm_inspection: \"{_C}\"  # 注釈\n", encoding="utf-8")
        self.assertEqual(MV.read_pins(self.repo)[0]["gdm_inspection"], _C)

    def test_versions_yaml_value(self):
        repo = self.versions(ia_sums="c" * 64)
        self.assertEqual(MV.versions_yaml_value(repo / "versions.yaml", "gdm_inspection_engine", "sha256sums_sha256"),
                         "c" * 64)
        self.assertIsNone(MV.versions_yaml_value(repo / "versions.yaml", "gdm_inspection", "sha256sums_sha256"))

    def test_versions_yaml_refuses_a_repeated_key_or_section(self):
        """Core の節で同じ鍵が 2 度ある・Core の節が 2 つあるときは止める（版を選ぶ所と照らす所が別の行を拾いうるため）。
        YAML では同じ鍵・別の深さ・文字列の中になる書き方も止める。Core でない節の重なりは見ない。"""
        repo = self.versions()
        text = (repo / "versions.yaml").read_text(encoding="utf-8")
        for bad in (text.replace(f"  commit: {_A}\n", f"  commit: {_A}\n  commit: {_C}\n"),
                    text + f"gdm_inspection_engine:\n  commit: {_C}\n",
                    text.replace(f"  commit: {_A}\n", f'  commit: {_A}\n  sha256sums_sha256: "{"c" * 64}"\n'
                                                       f'  sha256sums_sha256: "{"d" * 64}"\n')):
            (repo / "versions.yaml").write_text(bad, encoding="utf-8")
            with self.assertRaisesRegex(MV.Stop, "2 つあります"):
                MV.read_pins(repo)
            with self.assertRaisesRegex(MV.Stop, "2 つあります"):
                MV.versions_yaml_value(repo / "versions.yaml", "gdm_inspection_engine", "sha256sums_sha256")
        for bad in strict_bad(text):
            with self.subTest(bad=bad[len(text) - 60:]):
                (repo / "versions.yaml").write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, _STRICT_STOP):
                    MV.read_pins(repo)
        (repo / "versions.yaml").write_text(text + "other:\n  a: 1\nother:\n  a: 2\n", encoding="utf-8")
        self.assertEqual(MV.read_pins(repo)[0]["gdm_inspection_engine"], _A)

    @unittest.skipUnless(INSTALL_VENVS.is_file(), NO_INSTALL)
    def test_the_two_tools_read_versions_yaml_in_the_same_form(self):
        """据え付けの道具と開発の道具は、versions.yaml の 1 行を同じ形で照らす（strict_line）。止める例はどちらも止め、
        受ける例はどちらも同じ Core の節の値を読む。"""
        iv = _load("install_venvs_for_pins", INSTALL_VENVS)
        repo = self.versions()
        path = repo / "versions.yaml"
        text = path.read_text(encoding="utf-8")
        for bad in strict_bad(text):
            with self.subTest(bad=bad[len(text) - 60:]):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, _STRICT_STOP):
                    MV._versions_yaml_sections(path)
                with self.assertRaisesRegex(iv.Stop, _STRICT_STOP):
                    iv.sections(path, strict=tuple(iv.CORES))
        good = ("# 頭の注釈\n\nschema_version: 3  # 版\n" + text.split("\n", 1)[1]
                .replace("  repository: MirumeAI/GDM-inspection\n", "  repository: 'MirumeAI/GDM-inspection'   \n  # 節の中の注釈\n\n")
                .replace("gdm_inspection_engine:\n", "gdm_inspection_engine:  # 注釈\n")
                + "other:\n  a: null\n  b: ~\n  c:\n")
        path.write_text(good, encoding="utf-8")
        mv_got = {sec: {k: MV.versions_yaml_value(path, sec, k) for k in keys}
                  for sec, keys in MV._versions_yaml_sections(path).items()}
        iv_got = {sec: dict(keys) for sec, keys in iv.sections(path, strict=tuple(iv.CORES)).items() if sec in iv.CORES}
        self.assertEqual(mv_got, iv_got)
        self.assertEqual(mv_got["gdm_inspection"]["repository"], "MirumeAI/GDM-inspection")

    def test_document_markers_are_named_by_both_tools(self):
        """一番上の `---`・`...` の行（文書の区切りの印）は、 どちらの道具も印だと名指して止める（MirumeAI/.github#296）。 字下げ
        した `...` と、 印に続く字は印でない（ほかの形の照らしが止める）。"""
        iv = _load("install_venvs_for_marks", INSTALL_VENVS) if INSTALL_VENVS.is_file() else None
        repo = self.versions()
        path = repo / "versions.yaml"
        text = path.read_text(encoding="utf-8")
        for bad, n in (("---\n" + text, 1), ("--- # 頭\n" + text, 1), ("---   \n" + text, 1), (text + "...\n", None),
                       (text + "... # 終わり\n", None)):
            n = n or len(bad.splitlines())
            with self.subTest(bad=bad[:12] + "…" + bad[-12:]):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, f"{n} 行目: 文書の区切りの印"):
                    MV._versions_yaml_sections(path)
                if iv is not None:
                    with self.assertRaisesRegex(iv.Stop, f"{n} 行目: 文書の区切りの印"):
                        iv.sections(path, strict=tuple(iv.CORES))
        for bad in ("---x\n" + text, text.replace("  commit:", "  ...\n  commit:", 1)):
            with self.subTest(not_a_mark=bad[:12]):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaises(MV.Stop) as cm:
                    MV._versions_yaml_sections(path)
                self.assertNotIn("文書の区切りの印", str(cm.exception))

    def test_the_repository_versions_yaml_is_read_in_the_strict_form(self):
        """この Repository の versions.yaml（正本では雛形の物）は、字のままの書き方だけを受ける読み方で、両 Core の節が読める
        （正本でも流す。#285）。"""
        self.assertTrue(VERSIONS_YAML.is_file(), VERSIONS_YAML)
        got = MV._versions_yaml_sections(VERSIONS_YAML)
        self.assertEqual(set(got), set(MV.CORES))
        self.assertTrue(all(got.values()), "Core の節がありません")


class Releases(Tmp):
    """使う配布物の選び方: 開発の版と同じ commit の物。開発中の固定のときだけ、祖先のいちばん近い物。"""

    def test_the_release_is_found_by_commit_and_none_or_two_stop(self):
        self.release("v1", _A, "1.0.0")
        self.release("v2", _B, "2.0.0")
        rel, data, ahead = MV.find_release([self.tmp / "wheelhouse" / "pdm"], _B)
        self.assertEqual((rel.name, data["version"], ahead), ("v2", "2.0.0", 0))
        with self.assertRaisesRegex(MV.Stop, "配布物の無い版は入れない"):
            MV.find_release([self.tmp / "wheelhouse" / "pdm"], _C)
        self.release("v1-copy", _A)
        with self.assertRaisesRegex(MV.Stop, "2 つ"):
            MV.find_release([self.tmp / "wheelhouse" / "pdm"], _A)

    def test_the_nearest_ancestor_release_is_used_for_an_unreleased_commit(self):
        """同じ commit の配布物が無ければ、祖先の commit の配布物のうち、いちばん近い物を使う（clone を渡したときだけ。
        開発中の固定）。祖先でない（別の枝の）配布物は使わない。祖先の配布物が無ければ止める。"""
        clone, commits = self.clone("GDM-inspection", 4)
        git("checkout", "-q", "-b", "side", commits[1], cwd=clone)
        (clone / "g.txt").write_text("side\n", encoding="utf-8")
        side = commit_all(clone, "side")
        wh = self.tmp / "wheelhouse" / "pdm"
        self.release("v0", commits[0], "0.0.0")
        self.release("v1", commits[1], "1.0.0")
        self.release("vside", side, "9.0.0")
        rel, data, ahead = MV.find_release([wh], commits[3], clone)
        self.assertEqual((rel.name, data["version"], ahead), ("v1", "1.0.0", 2))
        self.assertEqual(MV.find_release([wh], commits[1], clone)[2], 0)
        with self.assertRaisesRegex(MV.Stop, "配布物の無い版は入れない"):
            MV.find_release([wh], commits[3])                 # clone を渡さなければ、同じ commit だけ
        for d in ("v0", "v1"):
            shutil.rmtree(wh / d)
        with self.assertRaisesRegex(MV.Stop, "祖先の commit"):
            MV.find_release([wh], commits[3], clone)

    def test_missing_tagged_or_equally_near_stop(self):
        """clone に commit が無い（取り直しを勧めず、 人に聞く案内）・Release のタグの commit なのに配布物が無い・同じ近さの物が
        2 つ、で止める。"""
        clone, commits = self.clone("GDM-inspection", 3)
        wh = self.tmp / "wheelhouse" / "pdm"
        self.release("v0", commits[0], "0.0.0")
        with self.assertRaisesRegex(MV.Stop, "fetch もしない決まり.*人に聞く") as cm:
            MV.find_release([wh], _A, clone)
        self.assertNotIn("fetch origin", str(cm.exception))
        git("tag", "v0.2.0", commits[2], cwd=clone)
        with self.assertRaisesRegex(MV.Stop, r"Release（v0\.2\.0）"):
            MV.find_release([wh], commits[2], clone)
        self.assertEqual(MV.find_release([wh], commits[1], clone)[2], 1)
        self.release("v0-copy", commits[0], "0.0.0")
        with self.assertRaisesRegex(MV.Stop, "2 つ"):
            MV.find_release([wh], commits[1], clone)

    def test_a_malformed_or_unknown_release_commit(self):
        """release.json の commit は 40 桁の hex だけを受ける（末尾に改行のある値は選ばない）。clone に無い commit の配布物は、
        祖先かを確かめられないので止める（祖先でないと見て飛ばさない）。配布物の記録に版が無ければ止める。"""
        clone, (head,) = self.clone("GDM-inspection")
        wh = self.tmp / "wheelhouse" / "pdm"
        self.write("wheelhouse/pdm/v1/release.json", json.dumps({"tag": "v1", "commit": head + "\n", "version": "1.0.0"}))
        with self.assertRaisesRegex(MV.Stop, "祖先の commit の Product Release の配布物"):
            MV.find_release([wh], head, clone)
        self.release("v0", _A, "0.0.0")
        with self.assertRaisesRegex(MV.Stop, "確かめられません"):
            MV.find_release([wh], head, clone)
        self.write("wheelhouse/pdm/v0/release.json", json.dumps({"tag": "v0", "commit": _A}))
        with self.assertRaisesRegex(MV.Stop, "版がありません"):
            MV.find_release([wh], _A)

    def test_the_ia_release_is_found_like_the_pdm_one(self):
        ia_bundle(self.tmp / "wheelhouse" / "ia" / "v1", _A)
        rel, _data, ahead = MV.find_release([self.tmp / "wheelhouse" / "ia"], _A, what="撮像側")
        self.assertEqual((rel.name, ahead), ("v1", 0))
        with self.assertRaisesRegex(MV.Stop, "撮像側の版.*配布物の無い版は入れない"):
            MV.find_release([self.tmp / "wheelhouse" / "ia"], _B, what="撮像側")

    def test_wheel_versions(self):
        wh = self.tmp / "wh2"
        wh.mkdir()
        for name in ("torch-2.10.0+cu128-cp310-cp310-manylinux_2_28_x86_64.whl",
                     "PyYAML-6.0.3-cp310-cp310-manylinux2014_x86_64.whl", "notes.txt"):
            (wh / name).write_bytes(b"")
        self.assertEqual(MV.wheel_versions(wh), {"torch": "2.10.0+cu128", "pyyaml": "6.0.3"})


class VersionsForm(Tmp):
    """versions.yaml の形の版と Core の節の鍵（MirumeAI/.github#281。 development-docs#687 の段 6）: 形の版 3 の鍵
    （gdm_inspection_engine・gdm_inspection）だけを読む。 互換の期間（#274）に受けた形の版 2 と前の鍵（image_acquisition_pdm・
    pdm）は受けず、 黙って読み飛ばさずに止める。 versions.dev.yaml の鍵も同じ。"""

    def test_the_tables_are_the_decided_names(self):
        self.assertEqual(MV.CORES, {NEW["ia_key"]: NEW["ia_clone"], NEW["pdm_key"]: NEW["pdm_clone"]})
        self.assertEqual((MV.IA_KEY, MV.PDM_KEY), (NEW["ia_key"], NEW["pdm_key"]))
        self.assertEqual(MV.VERSIONS_SCHEMA, 3)
        self.assertEqual(MV.FORMER_KEYS, (FORMER["ia_key"], FORMER["pdm_key"]))

    def bad_forms(self):
        """形の版と Core の節の鍵が決まらない・前の形の versions.yaml と、 止めたときの文。"""
        repo = self.versions()
        v3 = (repo / "versions.yaml").read_text(encoding="utf-8")
        v2 = (v3.replace("schema_version: 3", "schema_version: 2")
              .replace("\ngdm_inspection_engine:\n", "\nimage_acquisition_pdm:\n").replace("\ngdm_inspection:\n", "\npdm:\n"))
        unknown = "versions.yaml の schema_version が 3 ではありません"
        former = "versions.yaml に、 前の Core の鍵（{}）があります（段 6 で外しました"
        return {
            "形の版が無い": (v3.replace("schema_version: 3\n", ""), unknown),
            "知らない形の版": (v3.replace("schema_version: 3", "schema_version: 4"), unknown),
            "古い形の版": (v3.replace("schema_version: 3", "schema_version: 1"), unknown),
            "引用符の形の版": (v3.replace("schema_version: 3", 'schema_version: "3"'), unknown),
            "空の形の版": (v3.replace("schema_version: 3", "schema_version:"), unknown),
            "形の版が 2 つ": (v3 + "schema_version: 3\n", "schema_version が 2 つ"),
            "前の形（形の版 2 と前の鍵）": (v2, unknown + "（Core の節の鍵を決められません。 形の版 2"
                                             "〔前の鍵 image_acquisition_pdm・pdm〕は段 6 で外しました）"),
            "前の鍵の形の版 3": (v2.replace("schema_version: 2", "schema_version: 3"),
                              former.format("image_acquisition_pdm・pdm")),
            "形の版 3 に撮像側の前の鍵": (v3 + f"image_acquisition_pdm:\n  commit: {_C}\n", former.format("image_acquisition_pdm")),
            "形の版 3 に PDM の前の鍵": (v3 + f"pdm:\n  commit: {_C}\n", former.format("pdm")),
            "前の鍵の見出しの行の値": (v3 + "pdm: x\n", former.format("pdm")),
            "新しい鍵の見出しの行の値": (v3.replace("gdm_inspection_engine:\n", "gdm_inspection_engine: x\n"),
                                        "見出しの行には、 値を書かない"),
        }

    def test_unknown_or_former_forms_stop(self):
        repo = self.versions()
        path = repo / "versions.yaml"
        for label, (text, words) in self.bad_forms().items():
            with self.subTest(label):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, re.escape(words)):
                    MV.read_pins(repo)
                with self.assertRaisesRegex(MV.Stop, re.escape(words)):
                    MV.versions_yaml_value(path, NEW["ia_key"], "sha256sums_sha256")

    def test_former_keys_in_versions_dev_yaml_stop(self):
        """開発の固定の鍵も今の鍵。 前の鍵を書けば、 黙って読み飛ばして versions.yaml の版に落とさずに止める（今の鍵と一緒に
        書いても）。 字下げした行は、 前の鍵でも止める（#283）。"""
        for text in (f"schema_version: 1\n{FORMER['pdm_key']}: {_C}\n", f"schema_version: 1\n{FORMER['ia_key']}: {_C}\n",
                     f"schema_version: 1\n{NEW['pdm_key']}: {_C}\n{FORMER['ia_key']}: {_A}\n"):
            with self.subTest(text=text):
                repo = self.versions(dev=text)
                with self.assertRaisesRegex(MV.Stop, "versions.dev.yaml の (image_acquisition_pdm|pdm) は前の鍵なので読みません"
                                                     "（段 6 で替えました。 Core の鍵は gdm_inspection_engine・gdm_inspection"):
                    MV.read_pins(repo)
        repo = self.versions(dev=f"schema_version: 1\n  {FORMER['pdm_key']}: {_C}\n")
        with self.assertRaisesRegex(MV.Stop, "2 行目: 字下げした行は書けません"):
            MV.read_pins(repo)

    @unittest.skipUnless(INSTALL_VENVS.is_file(), NO_INSTALL)
    def test_the_two_tools_read_the_forms_alike(self):
        """据え付けの道具も、 形の版 3 の Core の節を同じに読み、 同じ書き方を同じ文で止める。 Core の鍵は同じ。"""
        iv = _load("install_venvs_for_keys", INSTALL_VENVS)
        self.assertEqual(set(iv.CORES), set(MV.CORES))
        repo = self.versions(ia_sums="c" * 64)
        path = repo / "versions.yaml"
        mv_got = {core: {k: MV.versions_yaml_value(path, core, k) for k in keys}
                  for core, keys in MV._versions_yaml_sections(path).items()}
        iv_got = {core: dict(keys) for core, keys in iv.versions_sections(path).items()}
        self.assertEqual(mv_got, iv_got)
        for label, (text, words) in self.bad_forms().items():
            with self.subTest(label):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(MV.Stop) as mv_stop:
                    MV._versions_yaml_sections(path)
                with self.assertRaises(iv.Stop) as iv_stop:
                    iv.versions_sections(path)
                self.assertIn(words, str(mv_stop.exception))
                self.assertIn(words, str(iv_stop.exception))

    @unittest.skipUnless(RECORD_CHECK.is_file(), NO_RECORD_CHECK)
    def test_the_keys_are_the_ones_of_the_record_check(self):
        """記録の検査と同じ鍵・形の版・前の鍵・Repository の名前（記録の検査が受ける versions.yaml を、 この道具も同じ Core の
        節として読む）。"""
        rr = _load("release_record_check_for_keys", RECORD_CHECK)
        self.assertEqual(list(rr.VERSIONS_CORES), list(MV.CORES))
        self.assertEqual(rr.VERSIONS_CORES, {k: f"MirumeAI/{n}" for k, n in MV.CORES.items()})
        self.assertEqual(rr.FORMER_KEYS, MV.FORMER_KEYS)
        # 形の版 4（Core の組の宣言。 #317）は記録の検査だけが受け、 この道具は形の版 3 の外観検査の組だけを扱う
        # （形の版 4 の versions.yaml では止まる）。 外観検査の組の鍵は形の版 3 と同じ
        self.assertEqual(set(rr.VERSIONS_SCHEMAS) - {1, 4}, {MV.VERSIONS_SCHEMA})
        self.assertEqual(rr.CORE_SETS["inspection"], rr.VERSIONS_CORES)
        self.assertEqual(rr.VERSIONS_DEV_SCHEMAS, (MV.VERSIONS_DEV_SCHEMA,))     # versions.dev.yaml の形の版（#300）


class BundlePlaces(Tmp):
    """配布物の束の置き場は、 新しい名前と前の名前の両方（MirumeAI/.github#274）。 同じ Core の同じタグの束が両方に在れば、
    どちらを使うか決められないので止める。"""

    def places(self, core=NEW["pdm_key"]):
        return MV.bundle_places(self.tmp / "wheelhouse", core)

    def test_the_places_are_the_new_and_the_old_names(self):
        """前の名前の置き場（ia・pdm）は、 そこに置いた v0.10.0 までの束を読むために段 6 でも残す（#281）。"""
        self.assertEqual(MV.BUNDLE_DIRS, {NEW["ia_key"]: (NEW_PLACES["ia"], "ia"), NEW["pdm_key"]: (NEW_PLACES["pdm"], "pdm")})
        wh = self.tmp / "wheelhouse"
        self.assertEqual(self.places(), [wh / NEW_PLACES["pdm"], wh / "pdm"])
        self.assertEqual(self.places("gdm_inspection_engine"), [wh / NEW_PLACES["ia"], wh / "ia"])

    def test_a_release_in_either_place_is_found(self):
        old = self.release("v1", _A, "1.0.0")
        new = self.release("v2", _B, "2.0.0", place=NEW_PLACES["pdm"])
        self.assertEqual(MV.find_release(self.places(), _A)[:2], (old, {"tag": "v1", "commit": _A, "version": "1.0.0"}))
        self.assertEqual(MV.find_release(self.places(), _B)[0], new)
        ia = ia_bundle(self.tmp / "wheelhouse" / NEW_PLACES["ia"] / "v1", _C)
        self.assertEqual(MV.find_release(self.places("gdm_inspection_engine"), _C, what="撮像側")[0], ia)
        with self.assertRaisesRegex(MV.Stop, "配布物の無い版は入れない"):
            MV.find_release(self.places(), _C)                  # ほかの Core の置き場は見ない

    def test_the_nearest_ancestor_is_found_across_the_places(self):
        clone, commits = self.clone("GDM-inspection", 4)
        self.release("v1", commits[0])
        self.release("v2", commits[1], place=NEW_PLACES["pdm"])
        rel, _data, ahead = MV.find_release(self.places(), commits[3], clone)
        self.assertEqual((rel, ahead), (self.tmp / "wheelhouse" / NEW_PLACES["pdm"] / "v2", 2))
        shutil.rmtree(rel)
        self.release("v2", commits[1])
        self.release("v3", commits[2], place=NEW_PLACES["pdm"])
        rel, _data, ahead = MV.find_release(self.places(), commits[3], clone)
        self.assertEqual((rel, ahead), (self.tmp / "wheelhouse" / NEW_PLACES["pdm"] / "v3", 1))

    def test_the_same_tag_in_both_places_stops(self):
        """使う配布物と同じタグの dir がほかの置き場にも在れば止める（同じ中身でも・違う commit でも・読めなくても・リンクでも）。
        ほかのタグが在るのは止めない。"""
        new = self.release("v2", _B, place=NEW_PLACES["pdm"])
        self.release("v1", _A)                                  # ほかのタグは止めない
        self.assertEqual(MV.find_release(self.places(), _B)[0], new)
        twin = self.release("v2", _B)
        with self.assertRaisesRegex(MV.Stop, "配布物 v2 が、 置き場の前の名前と新しい名前の両方に在ります"):
            MV.find_release(self.places(), _B)
        self.release("v2", _C)
        with self.assertRaisesRegex(MV.Stop, "配布物 v2 が、 置き場の前の名前と新しい名前の両方に在ります"):
            MV.find_release(self.places(), _B)
        (twin / "release.json").unlink()
        with self.assertRaisesRegex(MV.Stop, "両方に在ります"):
            MV.find_release(self.places(), _B)
        twin.rmdir()
        twin.symlink_to(new)
        with self.assertRaisesRegex(MV.Stop, "両方に在ります"):
            MV.find_release(self.places(), _B)
        twin.unlink()
        twin.symlink_to(self.tmp / "nowhere")
        with self.assertRaisesRegex(MV.Stop, "両方に在ります"):
            MV.find_release(self.places(), _B)
        twin.unlink()
        # 前の名前の置き場の物を使うときも同じ
        shutil.rmtree(new)
        old = self.release("v2", _B)
        (new).mkdir()
        with self.assertRaisesRegex(MV.Stop, "両方に在ります"):
            MV.find_release(self.places(), _B)
        new.rmdir()
        self.assertEqual(MV.find_release(self.places(), _B)[0], old)

    def test_the_same_tag_in_both_places_stops_the_ancestor_search_too(self):
        clone, commits = self.clone("GDM-inspection", 3)
        self.release("v1", commits[0], place=NEW_PLACES["pdm"])
        self.release("v1", commits[1])
        with self.assertRaisesRegex(MV.Stop, "両方に在ります"):
            MV.find_release(self.places(), commits[2], clone)


class IaBundle(Tmp):
    """撮像側の配布物の照らし: SHA256SUMS・versions.yaml の sha256sums_sha256・lock の形。"""

    def test_check_sums(self):
        """入れる前に SHA256SUMS で照らし、SHA256SUMS そのものの sha256 を返す: 中身が違う・載っていないファイル・載って
        いるのに無いファイル・リンク・配布物の外を指す道・重なり・lock が載っていない・読めない、で止める。"""
        rel = ia_bundle(self.tmp / "ia" / "v1", _A)
        self.assertEqual(MV.check_sums(rel), hashlib.sha256((rel / "SHA256SUMS").read_bytes()).hexdigest())
        whl = next((rel / "wheelhouse").glob("*.whl"))
        whl.write_bytes(b"changed")
        with self.assertRaisesRegex(MV.Stop, "sha256 が SHA256SUMS と違います"):
            MV.check_sums(rel)
        write_sums(rel)
        (rel / "wheelhouse" / "extra-1.0-py3-none-any.whl").write_bytes(b"")
        with self.assertRaisesRegex(MV.Stop, "載っていないファイル"):
            MV.check_sums(rel)
        (rel / "wheelhouse" / "extra-1.0-py3-none-any.whl").unlink()
        (rel / "notes.txt").write_text("x", encoding="utf-8")          # wheel と lock のほかの余分なファイルも断る
        with self.assertRaisesRegex(MV.Stop, "載っていないファイル"):
            MV.check_sums(rel)
        (rel / "notes.txt").unlink()
        sums = (rel / "SHA256SUMS").read_text(encoding="utf-8")
        (rel / "SHA256SUMS").write_text(sums + "a" * 64 + "  gone.txt\n", encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "ファイルがありません"):
            MV.check_sums(rel)
        first = sums.splitlines()[0]
        for bad in ("a" * 64 + "  ../x", "a" * 64 + "  /etc/hostname", "a" * 64 + "  ./x", "a" * 64 + "  wheelhouse//x",
                    "abc  x", "a" * 64 + " *x", "a" * 64 + "  SHA256SUMS", "a" * 64 + "  release.json", first):
            with self.subTest(bad=bad):
                (rel / "SHA256SUMS").write_text(sums + bad + "\n", encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, "行目の形が違います"):
                    MV.check_sums(rel)
        write_sums(rel)
        (rel / "wheelhouse" / "link.whl").symlink_to(rel / "requirements-web.lock")
        with self.assertRaisesRegex(MV.Stop, "リンク"):
            MV.check_sums(rel)
        (rel / "wheelhouse" / "link.whl").unlink()
        (rel / "requirements-guard.lock").unlink()
        write_sums(rel)
        with self.assertRaisesRegex(MV.Stop, "requirements-guard.lock が載っていません"):
            MV.check_sums(rel)
        (rel / "SHA256SUMS").write_bytes(b"\xff\xfe")
        with self.assertRaisesRegex(MV.Stop, "読めません"):
            MV.check_sums(rel)
        (rel / "SHA256SUMS").unlink()
        with self.assertRaisesRegex(MV.Stop, "SHA256SUMS がありません"):
            MV.check_sums(rel)

    def test_ia_sums_pin(self):
        """SHA256SUMS そのものを versions.yaml の sha256sums_sha256 と照らすのは、版を versions.yaml から選んだときと、配布物の
        commit が versions.yaml の撮像側の commit と同じとき（値が無い・64 桁でなければ止める）。ほかは照らす値が無い。"""
        data = {"commit": _A, "tag": "v1"}
        self.versions(ia=_A, ia_sums="d" * 64)
        self.assertEqual(MV.ia_sums_pin(self.repo, data, always=False), "d" * 64)
        self.versions(ia=_A)
        with self.assertRaisesRegex(MV.Stop, "64 桁の sha256sums_sha256 がありません"):
            MV.ia_sums_pin(self.repo, data, always=False)
        self.versions(ia=_A, ia_sums="abc")
        with self.assertRaisesRegex(MV.Stop, "64 桁"):
            MV.ia_sums_pin(self.repo, data, always=False)
        self.versions(ia=_C)
        self.assertIsNone(MV.ia_sums_pin(self.repo, data, always=False))
        with self.assertRaisesRegex(MV.Stop, "sha256sums_sha256 がありません"):
            MV.ia_sums_pin(self.repo, data, always=True)          # versions.yaml から選んだときはいつも照らす
        (self.repo / "versions.yaml").unlink()
        self.assertIsNone(MV.ia_sums_pin(self.repo, data, always=False))

    def test_bundle_lock(self):
        """lock: どの行も `名前==版 --hash=sha256:…` で、撮像側自身の行があること（外して返す）。形の違う行・2 度出る名前・
        ほかの Core の名前・オプションの行は止める。門番の lock は PDM の配布物と食い違う版を止める。"""
        rel = ia_bundle(self.tmp / "ia" / "v1", _A, web=("numpy==2.2.6", "PyYAML==6.0.3"))
        self.assertEqual([(n, v) for n, v, _l in MV.bundle_lock(rel, "web")], [("numpy", "2.2.6"), ("pyyaml", "6.0.3")])
        two = "x==1" + _HASH + " --hash=sha256:" + "b" * 64
        own = "mirumeai-gdm-inspection-engine==1.0.0" + _HASH
        (rel / "requirements-web.lock").write_text(two + "\n" + own + "\n", encoding="utf-8")
        self.assertEqual(MV.bundle_lock(rel, "web"), [("x", "1", two)])
        for lines, words in (([f"numpy==2.2.6{_HASH}"], "撮像側自身"),
                             (["numpy==2.2.6", own], "形が違う"), ([f"numpy>=2{_HASH}", own], "形が違う"),
                             (["numpy==2.2.6 --hash=md5:abc", own], "形が違う"),
                             ([f"numpy===2.2.6{_HASH}", own], "形が違う"), ([f"numpy==2.2.6,>=0{_HASH}", own], "形が違う"),
                             ([f"numpy==${{VER}}{_HASH}", own], "形が違う"), (["-r other.txt", own], "形が違う"),
                             (["--index-url https://example.invalid/simple", own], "形が違う"),
                             ([f"numpy==2.2.6{_HASH} --index-url https://example.invalid/simple", own], "形が違う"),
                             ([f"numpy==2.2.6{_HASH} \\", own], "形が違う"),
                             ([f'numpy==2.2.6; sys_platform == "linux"{_HASH}', own], "形が違う"),
                             ([f"numpy[extra]==2.2.6{_HASH}", own], "形が違う"),
                             ([f"-r==x{_HASH}", own], "形が違う"), ([f"--no-binary==numpy{_HASH}", own], "形が違う"),
                             ([f"numpy==2.2.6{_HASH}", f"NumPy==2.2.6{_HASH}", own], "2 度"),
                             ([f"mirumeai-pdm==2.0.0{_HASH}", own], "Core の配布物"),
                             ([f"mirumeai_gdm_inspection==2.0.0{_HASH}", own], "Core の配布物"),
                             ([f"pdm==2.0.0{_HASH}", own], "Core の配布物"),
                             # 段 6 で外した前の名前の撮像側自身の行は、 撮像側自身と見ない（#281）
                             ([f"mirumeai-image-acquisition==1.0.0{_HASH}"], "撮像側自身（mirumeai-gdm-inspection-engine）の行が無い"),
                             ([f"Mirumeai_Image.Acquisition==1.0.0{_HASH}", own], "Core の配布物")):
            with self.subTest(lines=lines):
                (rel / "requirements-web.lock").write_text("\n".join(lines) + "\n", encoding="utf-8")
                with self.assertRaisesRegex(MV.Stop, words):
                    MV.bundle_lock(rel, "web")
        self.assertEqual(MV.bundle_lock(rel, "ai", {"cryptography": "50.0.2", "torch": "2.10.0"})[0][0], "cryptography")
        with self.assertRaisesRegex(MV.Stop, "PDM の配布物の 49.0.0"):
            MV.bundle_lock(rel, "ai", {"cryptography": "49.0.0"})
        (rel / "requirements-web.lock").unlink()
        with self.assertRaisesRegex(MV.Stop, "読めません"):
            MV.bundle_lock(rel, "web")


class Places(Tmp):
    """印・リンク・作業ツリー・案件のフォルダ・命令の環境の守り。"""

    def test_an_empty_place_is_never_inside(self):
        """読み込み元が空（パッケージが無い）のときは「中にある」と見ない。空の道は今のフォルダに解けるので、作業ツリーの中
        から流しても、無いパッケージを作業ツリーから読んだと見誤らない。"""
        top = self.tmp / "top"
        (top / "src").mkdir(parents=True)
        self.assertTrue(MV._inside(str(top / "src" / "m.py"), top))
        self.assertFalse(MV._inside(str(self.tmp / "m.py"), top))
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(top / "src")
        self.assertTrue(MV._inside(".", top))                # 空でない「今のフォルダ」は中にある
        self.assertFalse(MV._inside("", top))                # 空は、今のフォルダが中でも中と見ない

    def test_venv_state_and_marks(self):
        venvs = self.tmp / ".venvs"
        want = {"tool": "dev/make_venvs.py", "venv": "web", "product_name": "fake-case"}
        web = venvs / "web"
        self.assertEqual(MV.venv_state(web, want), "none")
        web.mkdir(parents=True)
        with self.assertRaisesRegex(MV.Stop, "この道具が作った venv ではありません"):
            MV.venv_state(web, want)                # 印の無い物は、作り直さず止める（消さない）
        MV.write_mark(web, want, complete=False)
        self.assertEqual(MV.venv_state(web, want), "partial")
        MV.write_mark(web, want, complete=True)
        self.assertEqual(MV.venv_state(web, want), "same")
        self.assertEqual(MV.venv_state(web, {**want, "venv": "x"}), "other")
        (web / MV.MARK).write_text("{壊れた", encoding="utf-8")
        self.assertEqual(MV.venv_state(web, want), "partial")         # 印を書く途中で落ちた物

    def test_the_mark_names_the_product(self):
        """印に製品のパッケージの名前を残し、名前の違う venv（別の製品の物）は、途中でも別の版でも止める（--rebuild でも
        消さない）。名前の無い前の形の印は、ほかが今の計画と同じときだけ受ける。"""
        want = {"tool": "dev/make_venvs.py", "venv": "web", "product_name": "fake-case"}
        web = self.tmp / ".venvs" / "web"
        web.mkdir(parents=True)
        for complete in (True, False):
            MV.write_mark(web, {**want, "product_name": "other-product"}, complete=complete)
            with self.subTest(complete=complete), self.assertRaisesRegex(MV.Stop, "別の製品のパッケージ（other-product）"):
                MV.venv_state(web, want)
        old = {k: v for k, v in want.items() if k != "product_name"}
        MV.write_mark(web, old, complete=True)
        self.assertEqual(MV.venv_state(web, want), "same")
        MV.write_mark(web, old, complete=False)
        self.assertEqual(MV.venv_state(web, want), "partial")
        MV.write_mark(web, {**old, "venv": "x"}, complete=True)
        with self.assertRaisesRegex(MV.Stop, "前の形の印"):
            MV.venv_state(web, want)

    def test_only_marked_venvs_directly_under_venvs_are_removed(self):
        venvs = self.tmp / ".venvs"
        for name in ("web", "other"):
            (venvs / name).mkdir(parents=True)
            MV.write_mark(venvs / name, {}, complete=True)
        (venvs / "ai").mkdir()                      # 印が無い
        for path in (venvs / "other", venvs / "ai", self.tmp / "web"):
            with self.assertRaisesRegex(MV.Stop, "消せません"):
                MV.remove_venv(path, venvs)
        MV.remove_venv(venvs / "web", venvs)
        self.assertFalse((venvs / "web").exists())
        self.assertTrue((venvs / "ai").exists())

    def test_links(self):
        link = self.tmp / ".venv"
        self.assertEqual(MV.ensure_link(link, "../../web", dry=True), "made")
        self.assertFalse(link.is_symlink())         # dry は作らない
        self.assertEqual(MV.ensure_link(link, "../../web", dry=False), "made")
        self.assertEqual(MV.ensure_link(link, "../../web", dry=False), "ok")
        with self.assertRaisesRegex(MV.Stop, "別の所"):
            MV.ensure_link(link, "../../ai", dry=False)
        (self.tmp / ".venv-ai").mkdir()
        with self.assertRaisesRegex(MV.Stop, "リンクでなく"):
            MV.ensure_link(self.tmp / ".venv-ai", "../../ai", dry=False)

    def test_worktrees(self):
        clone, (first, second) = self.clone("GDM-inspection", 2)
        dest = self.tmp / ".venvs" / "src" / "GDM-inspection-x"
        self.assertEqual(MV.worktree_state(clone, dest, first), "none")
        with self.assertRaisesRegex(MV.Stop, "fetch もしない決まり.*人に聞く") as cm:
            MV.worktree_state(clone, dest, _A)
        self.assertNotIn("fetch origin", str(cm.exception))
        git("worktree", "add", "-q", "--detach", dest, first, cwd=clone)
        self.assertEqual(MV.worktree_state(clone, dest, first), "ok")
        with self.assertRaisesRegex(MV.Stop, "開発の版と違います"):
            MV.worktree_state(clone, dest, second)
        (dest / "f.txt").write_text("変えた\n", encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "変更があります"):
            MV.worktree_state(clone, dest, first)
        self.assertEqual(git("rev-parse", "HEAD", cwd=clone), second)   # clone の checkout は動かない
        with self.assertRaisesRegex(MV.Stop, "clone がありません"):
            MV.worktree_state(self.tmp / "none", self.tmp / ".venvs" / "src" / "none", first)
        other = self.tmp / ".venvs" / "src" / "GDM-inspection-y"
        other.mkdir(parents=True)
        with self.assertRaisesRegex(MV.Stop, "別の物があります"):
            MV.worktree_state(clone, other, first)

    def test_the_case_folder_holds_the_git_dir(self):
        """案件のフォルダ（この Repository の親）の中に、この Repository の Git の dir（作業ツリーなら元の clone の物）が
        なければ止める。"""
        self.product()
        git("init", "-q", self.repo)
        commit_all(self.repo)
        MV.check_case(self.tmp, self.repo)                              # 案件のフォルダの中の clone
        tree = self.tmp / "repo-1"
        git("worktree", "add", "-q", "--detach", tree, cwd=self.repo)
        MV.check_case(self.tmp, tree)                                   # その作業ツリー
        other = self.tmp / "other-case"
        other.mkdir()
        far = other / "repo-x"
        git("worktree", "add", "-q", "--detach", far, cwd=self.repo)   # ほかの案件のフォルダに置いた作業ツリー
        with self.assertRaisesRegex(MV.Stop, "案件のフォルダ.*の中にありません"):
            MV.check_case(other, far)
        plain = self.tmp / "plain"
        plain.mkdir()
        with self.assertRaisesRegex(MV.Stop, "Git の Repository ではありません"):
            MV.check_case(self.tmp, plain)
        shutil.copytree(self.repo, other / "copy", symlinks=True)       # 写した木は、写した先の案件のフォルダの物
        MV.check_case(other, other / "copy")

    def test_every_command_gets_a_narrowed_environment(self):
        """どの命令にも、PIP_・_PIP_・PYTHON で始まる名前を外し、pip の設定のファイルを読まない環境を渡す（据え付けの道具の
        pip_env と同じ形。命令の形で pip を見分けない）。--check（記録のファイルが無い）で落ちたときは、記録の道を書かない。"""
        seen = []

        def fake(cmd, **kw):
            seen.append((cmd, kw.get("env")))
            return subprocess.CompletedProcess(cmd, 1 if "fail" in cmd else 0, "", "落ちた")
        outer = {"PIP_TARGET": "/elsewhere", "PIP_FIND_LINKS": "/x", "PIP_CONFIG_FILE": "/my.conf", "PYTHONPATH": "/p",
                 "PYTHONHOME": "/h", "_PIP_STANDALONE_CERT": "/ca.pem", "HOME": "/home/u", "PATH": "/usr/bin"}
        venv = self.tmp / "v"
        py = venv / "bin" / "python"
        with mock.patch.dict(MV.os.environ, outer, clear=True), mock.patch.object(MV.subprocess, "run", side_effect=fake):
            run = MV.Runner(None)
            run(MV._pip(py) + ["--no-deps", "-e", "/repo"])
            run(MV._bundle_install(py, self.tmp / "rel", self.tmp / "lock"))
            run(["python3.10", "-I", "-m", "venv", str(venv)])
            run([str(py), "-I", "-m", "pip", "--disable-pip-version-check", "check"])
            run([str(py), "-I", "-c", "print(1)"])
            run(MV.doctor_command("ai", venv, "fake_case"))
            with self.assertRaises(MV.Stop) as cm:
                run(["fail"])
        self.assertNotIn("全体は", str(cm.exception))
        self.assertEqual(len(seen), 7)
        for cmd, env in seen:
            self.assertIsNotNone(env, cmd)
            self.assertFalse([k for k in env if k.startswith(("PYTHON", "_PIP_"))], cmd)
            self.assertEqual({k: v for k, v in env.items() if k.startswith("PIP_")},
                             {"PIP_CONFIG_FILE": os.devnull, "PIP_NO_INPUT": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}, cmd)
            self.assertEqual((env["HOME"], env["PATH"]), ("/home/u", "/usr/bin"))
        self.assertEqual(MV._pip(py)[:4], [str(py), "-I", "-m", "pip"])

    def test_the_runner_writes_the_log(self):
        log = self.tmp / "log.txt"
        run = MV.Runner(log)
        self.assertEqual(run([sys.executable, "-I", "-c", "print('出力')"], capture=True), "出力\n")
        with self.assertRaisesRegex(MV.Stop, "全体は"):
            run([sys.executable, "-I", "-c", "import sys; sys.exit('落ちた')"])
        text = log.read_text(encoding="utf-8")
        self.assertIn("出力", text)
        self.assertIn("落ちた", text)

    def test_the_tool_is_not_shipped(self):
        """機体へ配る deploy/ は、開発の venv を作る道具を名指ししない。"""
        top = CASE_REPO / "deploy"
        hits = [f for f in top.rglob("*") if f.is_file()
                and "make_venvs" in f.read_text(encoding="utf-8", errors="replace")] if top.is_dir() else []
        self.assertEqual(hits, [])


# ---------------------------------------------------------------- 入れる命令と確かめ（命令は流さない）

class FakeRun:
    """命令を流さずに記録する偽物。venv を作る命令は、そのフォルダと実行できる偽の bin/python を作る。照らしの命令には、
    合う答え（作業ツリーとこの Repository から読まれる道・入っている版・clone の宣言のままの製品のパッケージの記録）を返す。"""

    def __init__(self, log=None, ia=None, pdm=None, repo=None, records=None, venv_fails=False, check_fails=False,
                 unmet=None, have=None):
        self.log, self.calls = log, []
        self.ia, self.pdm, self.repo = ia, pdm, repo
        #: 記録の答えを変える物（venv の python の道と今までの命令 → 記録の並び。None を返せば clone の宣言のまま）
        self.records = records
        self.venv_fails, self.check_fails = venv_fails, check_fails
        #: 配布物の名前 → 満たされない依存の文の並び
        self.unmet = unmet or {}
        self.have = have if have is not None else {"numpy": "2.2.6", "cryptography": "50.0.2"}

    def current(self):
        decl = MV.read_declaration(self.repo)
        return [[MV.product_version(self.repo, decl["package"]), decl["parts"]]]

    def __call__(self, cmd, cwd=None, capture=False):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        text = " ".join(cmd)
        if "-m" in cmd and cmd[cmd.index("-m") + 1] == "venv":
            if self.venv_fails:
                raise MV.Stop("落ちました: python -I -m venv …（Error: ensurepip が無い）")
            fake_venv_python(Path(cmd[-1]))
            return ""
        if self.check_fails and "pip" in cmd and cmd[-1] == "check":
            raise MV.Stop("落ちました: python -I -m pip check …（mirumeai-gdm-inspection requires fastapi, which is not installed.）")
        if MV.RECORDS_MARK in text:
            got = self.records(cmd[0], self.calls) if self.records else None
            return json.dumps(got if got is not None else self.current())
        if "Requirement" in text:
            return json.dumps(self.unmet.get(cmd[-2], []), ensure_ascii=False)
        if "importlib.metadata as m, json;" in text:
            return json.dumps(self.have)
        if "find_spec" in text:
            module = cmd[-1]
            if module == NEW["pdm_package"]:
                return str(self.pdm / "src" / module / "__init__.py")
            if module == NEW["ia_package"]:
                return str(self.ia / module / "__init__.py")
            return str(self.repo / "src" / module / "__init__.py")
        return ""


class Commands(Tmp):
    """入れる命令の形: Core を名前で index から取らない・Core と製品のパッケージは依存なしの editable・撮像側の依存は撮像側の
    配布物の lock から hash で照らして index なしで・入れる前に配布物を照らす・入れた後に照らす。"""

    def setUp(self):
        super().setUp()
        self.ia, self.pdm = self.tmp / "IA", self.tmp / "PDM"
        self.rel = self.tmp / "wheelhouse" / "pdm" / "v2"
        self.product()
        self.iarel = ia_bundle(self.tmp / "wheelhouse" / "ia" / "v1", _A)

    def p(self, names=MV.VENVS):
        return {"release": self.rel, "data": {"version": "2.0.0"}, "ia_release": self.iarel,
                "ia_digest": MV.check_sums(self.iarel), "locks": {n: MV.bundle_lock(self.iarel, n) for n in names},
                "want": {n: {"venv": n} for n in names}}

    def assert_lock_install(self, c, lock, text_in):
        """撮像側の配布物の lock から、index なし・hash で照らし・依存なし・設定を読まずに入れる命令。"""
        for flag in ("--isolated", "--no-index", "--require-hashes", "--no-deps", "--only-binary=:all:"):
            self.assertIn(flag, c)
        self.assertEqual(c[c.index("--find-links") + 1], str(self.iarel / "wheelhouse"))
        self.assertEqual(Path(c[c.index("-r") + 1]), lock)
        text = lock.read_text(encoding="utf-8")
        self.assertIn(text_in + " --hash=sha256:", text)
        self.assertNotIn(NEW["ia_dist"], text)                    # 撮像側は作業ツリーから editable

    def assert_core_only_from_the_release(self, calls):
        """Core の名前を引数に書く pip install は、いつも配布物の wheel だけから（-e の作業ツリーの道は名前でない）。index から
        取るのは editable の組み立ての道具だけ。どの pip も -I で流す。"""
        named = 0
        for c in installs(calls):
            self.assertEqual(c[1:4], ["-I", "-m", "pip"], c)
            if "-e" not in c:
                self.assertIn("--no-index", c, c)
            if any(core_named(a) for a in c[c.index("install") + 1:]):
                named += 1
                for flag in ("--isolated", "--no-index", "--only-binary=:all:"):
                    self.assertIn(flag, c, c)
        return named

    def test_build_ai(self):
        venv = self.tmp / ".venvs" / "ai"
        venv.mkdir(parents=True)
        lock = MV.write_lock(venv, "ai", MV.bundle_lock(self.iarel, "ai"))
        run = FakeRun()
        MV.build_ai(venv, self.ia, self.pdm, self.repo, self.rel, "2.0.0", self.iarel, lock, run)
        inst = installs(run.calls)
        self.assertEqual(inst[0][-1], "mirumeai-gdm-inspection[web]==2.0.0")
        self.assertEqual(inst[0][inst[0].index("--find-links") + 1], str(self.rel / "wheelhouse"))
        editables = [c for c in inst if "-e" in c]
        self.assertEqual([c[c.index("-e") + 1] for c in editables], [str(self.pdm), str(self.ia), str(self.repo)])
        for c in editables:
            self.assertIn("--no-deps", c)
        guard = [c for c in inst if "-r" in c]
        self.assertEqual(len(guard), 1)
        self.assertEqual(lock, venv / ".mirume-ia-guard.lock")
        self.assert_lock_install(guard[0], lock, "cryptography==50.0.2")
        at = inst.index(guard[0])
        self.assertEqual(inst[at - 1][inst[at - 1].index("-e") + 1], str(self.ia))   # 撮像側の後、製品のパッケージの前
        self.assertEqual(inst[-1][inst[-1].index("-e") + 1], str(self.repo))         # 製品のパッケージは最後
        self.assertEqual(self.assert_core_only_from_the_release(run.calls), 1)

    def test_build_web(self):
        venv = self.tmp / ".venvs" / "web"
        venv.mkdir(parents=True)
        lock = MV.write_lock(venv, "web", MV.bundle_lock(self.iarel, "web"))
        run = FakeRun()
        MV.build_web(venv, self.ia, self.repo, self.iarel, lock, run)
        inst = installs(run.calls)
        self.assertEqual(lock, venv / ".mirume-ia-web.lock")
        self.assert_lock_install(inst[0], lock, "numpy==2.2.6")
        self.assertEqual([c[c.index("-e") + 1] for c in inst if "-e" in c], [str(self.ia), str(self.repo)])
        for c in inst[1:]:
            self.assertIn("--no-deps", c)
        self.assertEqual(self.assert_core_only_from_the_release(run.calls), 0)

    def test_create_checks_the_release_before_making_the_venv(self):
        """判定の venv は、作る前に PDM の配布物を撮像側の lock と照らす。venv の dir と途中の印を、venv を作る命令より先に
        置く。撮像側の配布物が SHA256SUMS と合わない・計画の時から替わったときは、何も作らずに止まる。"""
        venv = self.tmp / ".venvs" / "ai"
        p = self.p(("ai",))
        want = p["want"]["ai"]
        seen = []

        class Run(FakeRun):
            def __call__(self, cmd, cwd=None, capture=False):
                if "venv" in [str(c) for c in cmd]:
                    seen.append(MV.venv_state(venv, want))           # venv を作る段の前に、dir と途中の印がある
                return super().__call__(cmd, cwd, capture)
        run = Run()
        MV.create("ai", venv, "py", p, self.ia, self.pdm, self.repo, run)
        self.assertEqual(run.calls[0], ["py", "-I", "-B", str(self.ia / "scripts" / "check_gdm_lock.py"), "--bundle",
                                        str(self.rel)])
        self.assertEqual(run.calls[1], ["py", "-I", "-m", "venv", str(venv)])
        self.assertEqual(seen, ["partial"])
        self.assertEqual(MV.venv_state(venv, want), "partial")       # 確かめの前の印は途中
        self.assertTrue((venv / ".mirume-ia-guard.lock").is_file())   # 入れる lock は venv の中
        # 撮像側の配布物が SHA256SUMS と合わない・計画の時から替わったときは、venv を作らずに止まる（Web の venv も）
        for change, words in ((lambda: (self.iarel / "requirements-web.lock").write_text("changed\n", encoding="utf-8"),
                               "SHA256SUMS と違います"),
                              (lambda: write_sums(self.iarel), "計画の時から替わりました")):
            change()
            for name in MV.VENVS:
                with self.subTest(words=words, venv=name):
                    other = self.tmp / ".venvs2" / name
                    run = FakeRun()
                    with self.assertRaisesRegex(MV.Stop, words):
                        MV.create(name, other, "py", {**p, "want": {name: want}, "locks": {name: []}}, self.ia, self.pdm,
                                  self.repo, run)
                    self.assertEqual(run.calls, [])
                    self.assertFalse(other.exists())

    def test_a_failure_while_making_the_venv_leaves_a_partial_mark(self):
        """venv を作る段で落ちても、dir に途中の印が残る（--rebuild で消して作り直せる。印の無い dir は消さない）。"""
        for name in MV.VENVS:
            with self.subTest(venv=name):
                venv = self.tmp / ".venvs" / name
                p = self.p((name,))
                run = FakeRun(venv_fails=True)
                with self.assertRaisesRegex(MV.Stop, "venv"):
                    MV.create(name, venv, "py", p, self.ia, self.pdm, self.repo, run)
                self.assertEqual(MV.venv_state(venv, p["want"][name]), "partial")
                self.assertEqual(installs(run.calls), [])
                MV.remove_venv(venv, venv.parent)                       # この道具の印があるので消せる
                self.assertFalse(venv.exists())

    def test_a_failed_check_turns_the_mark_back_to_partial(self):
        venv = self.tmp / ".venvs" / "web"
        venv.mkdir(parents=True)
        want = {"venv": "web"}
        MV.write_mark(venv, want, complete=True)
        with self.assertRaisesRegex(MV.Stop, "途中に戻しました"):
            MV.finish("web", venv, want, ["合わない"])
        self.assertEqual(MV.venv_state(venv, want), "partial")       # --rebuild で作り直せる
        MV.finish("web", venv, want, [])
        self.assertEqual(MV.venv_state(venv, want), "same")

    def test_doctor_runs_the_product_module_of_each_venv(self):
        """Core の版の範囲を、その venv の製品のパッケージの命令 `doctor`（`python -I -m <Python の名前> doctor`。判定の venv
        は --judge-venv）で照らす。範囲の表は製品のパッケージだけが持ち、この道具は写さない。"""
        for name, judge in (("web", False), ("ai", True)):
            for fails in (False, True):
                with self.subTest(venv=name, fails=fails):
                    calls = []

                    def run(cmd, cwd=None, capture=False):
                        calls.append([str(c) for c in cmd])
                        if fails:
                            raise MV.Stop("落ちました: py -I -m fake_case doctor …（NG: mirumeai-gdm-inspection 0.10.0 は、範囲の外）")
                        return ""

                    venv = self.tmp / name
                    bad = MV.core_ranges(name, venv, "fake_case", run)
                    self.assertEqual(calls, [[str(venv / "bin" / "python"), "-I", "-m", "fake_case", "doctor"]
                                             + (["--judge-venv"] if judge else [])])
                    if fails:
                        self.assertEqual(len(bad), 1)
                        self.assertIn("組める範囲に入りません（python -m fake_case doctor）", bad[0])
                        self.assertIn("0.10.0", bad[0])
                    else:
                        self.assertEqual(bad, [])

    def test_verify(self):
        """入れた後の確かめ（2 つの宣言の形で）: 配布物の版のまま・作業ツリーから読まれる・記録が clone の宣言と同じ・doctor・
        判定の venv では製品の extra（宣言したときだけ）。撮像側の lock と PDM の版の照らし（--installed）は、開発の版が
        配布物と同じ commit のときだけ。"""
        wh = self.rel / "wheelhouse"
        wh.mkdir(parents=True)
        for name in ("numpy-2.2.6-cp310-cp310-linux_x86_64.whl", "mirumeai_gdm_inspection-2.0.0-cp310-cp310-linux_x86_64.whl"):
            (wh / name).write_bytes(b"")
        ai, web = self.tmp / ".venvs" / "ai", self.tmp / ".venvs" / "web"
        guard = {"cryptography": "50.0.2"}
        for shape in SHAPES:
            self.shape = shape
            self.product()
            extras = SHAPES[shape][4]

            def fake(**kw):
                return FakeRun(ia=self.ia, pdm=self.pdm, repo=self.repo, **kw)
            for exact in (True, False):
                with self.subTest(shape=shape, exact=exact):
                    run = fake()
                    self.assertEqual(MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel, run, exact=exact,
                                               lock=guard), [])
                    self.assertEqual(any("--installed" in c for c in run.calls), exact)
                    self.assertTrue(any(c[-2:] == ["doctor", "--judge-venv"] and self.package in c for c in run.calls))
                    self.assertTrue(any(MV._UNMET in c and c[-2:] == [MV.PDM_DIST, "web"] for c in run.calls))
                    self.assertTrue(any(MV._UNMET in c and c[-2:] == [MV.IA_DIST, "guard"] for c in run.calls))
                    self.assertEqual([c[-1] for c in run.calls if MV._UNMET in c and c[-2] == self.dist], extras)
            with self.subTest(shape=shape, what="合わない"):
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel, fake(check_fails=True), exact=False,
                                lock=guard)
                self.assertEqual(len(bad), 1, bad)
                self.assertIn("pip check", bad[0])
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel,
                                fake(unmet={MV.IA_DIST: ["x が無い"], MV.PDM_DIST: ["fastapi が無い"]}), exact=False, lock=guard)
                self.assertEqual(len(bad), 2, bad)
                self.assertIn("[guard]", bad[0])
                self.assertIn("[web] を含む", bad[1])
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel,
                                fake(unmet={self.dist: ["numpy が無い"]}), exact=False, lock=guard)
                self.assertEqual(bad, [f"製品のパッケージの extra（[parts]）の依存が、 配布物から入れた物で満たされません: numpy が無い"]
                                 if extras else [])
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel, fake(have={"numpy": "9.9.9"}),
                                exact=False, lock=guard)
                self.assertTrue(any("numpy 2.2.6 が、 入っている版（9.9.9）" in b for b in bad), bad)
                self.assertTrue(any("requirements-guard.lock の cryptography==50.0.2" in b for b in bad), bad)
                elsewhere = FakeRun(ia=self.tmp / "elsewhere", pdm=self.tmp / "elsewhere", repo=self.repo)
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel, elsewhere, lock=guard)
                self.assertTrue(any("撮像側が作業ツリーから読まれません" in b for b in bad), bad)
                self.assertTrue(any("PDM のパッケージが作業ツリーの src から読まれません" in b for b in bad), bad)
                other = self.tmp / "other-repo"
                stray = FakeRun(ia=self.ia, pdm=self.pdm, repo=other)
                stray.current = lambda: FakeRun(repo=self.repo).current()
                bad = MV.verify("ai", ai, self.ia, self.pdm, self.repo, self.rel, stray, lock=guard)
                self.assertTrue(any("製品のパッケージがこの Repository から読まれません" in b for b in bad), bad)
                # Web の venv: lock の版・記録の版。--judge-venv なし・[web] の撮像側の依存・製品の extra は照らさない
                stale = fake(records=lambda py, calls: [["0.0.9", self.parts], ["0.1.0", self.parts]])
                bad = MV.verify("web", web, self.ia, self.pdm, self.repo, None, stale,
                                lock={"numpy": "2.2.6", "fastapi": "0.128.0"})
                self.assertEqual(len(bad), 2, bad)
                self.assertIn("fastapi==0.128.0", bad[0])
                self.assertIn("記録の版（0.0.9・0.1.0）", bad[1])
                self.assertTrue(any(c[-1] == "doctor" for c in stale.calls))
                self.assertTrue(any(MV._UNMET in c and c[-2:] == [MV.IA_DIST, "web"] for c in stale.calls))
                self.assertFalse(any(MV._UNMET in c and c[-2] in (MV.PDM_DIST, self.dist) for c in stale.calls))

    def test_product_records(self):
        """製品のパッケージの記録の照らし（2 つの宣言の形で）: venv の記録（editable では venv と clone の src/ の 2 つ）の版と、
        mirumeai_gdm_inspection. で始まる群の登録を、clone の __version__ と根の pyproject.toml の宣言と照らす。古い登録・宣言に無い
        群の登録・入口の違い・版の違い（記録が 2 つまで）は入れ直せば直る。記録が無い・形が違う・3 つ以上で版が食い違う・
        宣言と版を読めないときは、入れ直しでは直らない。"""
        def problem(out, repo=None):
            return MV.product_problem(Path("py"), repo or self.repo, lambda cmd, capture=False: out)

        for shape in SHAPES:
            self.shape = shape
            self.product()
            parts = self.parts
            other = {"mirumeai_gdm_inspection.other": [["x", "y:z"]]}
            cases = {
                json.dumps([["0.1.0", parts]]): None,
                json.dumps([["0.1.0", parts], ["0.1.0", parts]]): None,                   # venv と src の 2 つ（同じ版）
                json.dumps([["0.1.0", {**parts, **other}]]): True,                       # 宣言に無い群の登録
                json.dumps([["0.1.0", parts], ["0.1.0", {**parts, **other}]]): True,     # 片方だけ古い
                json.dumps([["0.1.0", parts], ["0.0.9", parts]]): True,                  # 片方だけ入れ直した
                json.dumps([["0.0.9", parts]]): True,                                    # 版を上げた後に入れ直していない
                json.dumps([["0.1.0.dev0", parts]]): True,
                json.dumps([["0.1.0", parts], ["0.0.9", parts], ["0.0.8", parts]]): False,   # 記録が 3 つ
                json.dumps([]): False, "": False, "{}": False, "[壊れた": False,
                json.dumps([["0.1.0", [["a", "b"]]]]): False,                            # 記録の形が違う
                json.dumps([["0.1.0", {"g": [["a"]]}]]): False,
            }
            if parts:
                cases.update({
                    json.dumps([["0.1.0", {}]]): True,                                   # 登録を足す前に入れた
                    json.dumps([["0.1.0", {_CHECKS: [_CHECK]}]]): True,                  # 群が記録に無い
                    json.dumps([["0.1.0", {**parts, _METHODS: [_METHOD_A]}]]): True,     # 名前が足りない
                    json.dumps([["0.1.0", {**parts, _CHECKS: [["check_a", "x.y"]]}]]): True,   # 入口が違う
                })
            for out, fixable in cases.items():
                with self.subTest(shape=shape, out=out):
                    got = problem(out)
                    self.assertEqual(got if got is None else got[1], fixable)
            with self.subTest(shape=shape, what="文"):
                got = problem(json.dumps([["0.1.0", {**parts, **other}]]))
                self.assertIn("mirumeai_gdm_inspection.other", got[0])
                got = problem(json.dumps([["0.0.9", parts]]))
                self.assertIn("clone の版（0.1.0）", got[0])
                self.assertIn("2 つの venv で一緒に入れ直す", got[0])
                self.assertIn("記録が 3 つあり", problem(json.dumps([["0.1.0", parts], ["0.0.9", parts], ["0.0.8", parts]]))[0])
            with self.subTest(shape=shape, what="宣言"):
                calls = []
                self.assertIsNone(MV.product_problem(Path("py"), self.repo, lambda cmd, capture=False:
                                                     calls.append(cmd) or json.dumps([["0.1.0", parts]])))
                # 撮像側の頭（#803）と前の頭も渡し、 前の頭の群への登録を古い登録と見る（#281 の Reviewer A・B）
                self.assertEqual(calls[0][4:], [self.dist, NEW["head"], _ENGINE_HEAD, FORMER["head"]])
                got = problem(json.dumps([["0.1.0", {**parts, f"{FORMER['head']}extra_checks": [["check_a", "x.y"]]}]]))
                self.assertEqual(got[1], True)
                self.assertIn(f"{FORMER['head']}extra_checks", got[0])
                self.product("0.2.0")                                                     # 版を上げた
                self.assertEqual(problem(json.dumps([["0.1.0", parts]]))[1], True)
                (self.repo / "src" / self.package / "__init__.py").write_text('"""版が無い。"""\n', encoding="utf-8")
                got = problem(json.dumps([["0.1.0", parts]]))
                self.assertEqual(got[1], False)
                self.assertIn("__version__", got[0])
                self.product()
                (self.repo / "pyproject.toml").unlink()
                got = problem(json.dumps([["0.1.0", parts]]))
                self.assertEqual(got[1], False)
                self.assertIn("pyproject.toml", got[0])
        # 部品を宣言した案件で、宣言を変えた（入口を替えた）ら、古い記録は入れ直せば直る
        self.shape = "parts"
        self.product()
        (self.repo / "pyproject.toml").write_text(PARTS_PYPROJECT.replace("methods:A", "methods:A2"), encoding="utf-8")
        self.assertEqual(problem(json.dumps([["0.1.0", PARTS]]))[1], True)

    def test_records_read_the_real_metadata(self):
        """記録の照らし（`_RECORDS`）を、偽の記録に本物の Python で流す。venv の記録（dist-info）と clone の src/ の記録
        （egg-info）の両方を読み、名前の書き方の違いは吸収し、mirumeai_gdm_inspection. で始まる群の登録だけを群ごとに読み、ほかの群と
        ほかの配布物の登録は見ない。配布物の名前は、どの Python にも入りえない名前にする（流す Python に左右されない）。"""
        site, repo = self.tmp / "site", self.tmp / "product"
        repo.mkdir()
        (repo / "pyproject.toml").write_text(PARTS_PYPROJECT.replace('"fake-case"', '"mirumeai-test-product"'),
                                             encoding="utf-8")
        (repo / "src" / "mirumeai_test_product").mkdir(parents=True)
        (repo / "src" / "mirumeai_test_product" / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        checks = "[mirumeai_gdm_inspection.extra_checks]\ncheck_a = fake_case.parts.checks\n"
        methods = ("[mirumeai_gdm_inspection.extract_methods]\nmethod_a = fake_case.parts.methods:A\n"
                   "method_b = fake_case.parts.methods:B\n")
        group = checks + "\n" + methods

        def record(dirname, name, version, entry_points):
            d = site / dirname
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
            meta = "METADATA" if dirname.endswith(".dist-info") else "PKG-INFO"
            (d / meta).write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8")
            (d / "entry_points.txt").write_text(entry_points, encoding="utf-8")

        def run(cmd, capture=False):
            env = dict(os.environ, PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
            return subprocess.run([sys.executable, "-B"] + [str(c) for c in cmd[1:] if c != "-I"], env=env,
                                  capture_output=True, text=True, check=True).stdout

        self.assertEqual(MV.product_problem(Path("py"), repo, run)[1], False)          # 記録が無い
        record("mirumeai_test_product-0.1.0.dist-info", "mirumeai-test-product", "0.1.0",
               group + "\n[console_scripts]\nmirumeai-test-product = fake_case.cli:main\n\n[other.group]\nx = y\n")
        record("other_parts-1.0.dist-info", "other-parts", "1.0", "[mirumeai_gdm_inspection.extra_checks]\nother = other.x\n")
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))
        record("mirumeai_test_product.egg-info", "Mirumeai_Test.Product", "0.1.0", "")
        self.assertEqual(MV.product_problem(Path("py"), repo, run)[1], True)           # src の記録だけ古い
        record("mirumeai_test_product.egg-info", "Mirumeai_Test.Product", "0.1.0", checks)
        got = MV.product_problem(Path("py"), repo, run)                                # 群の 1 つだけ古い
        self.assertEqual(got[1], True)
        self.assertIn(_METHODS, got[0])
        self.assertNotIn(_CHECKS, got[0])
        record("mirumeai_test_product.egg-info", "Mirumeai_Test.Product", "0.1.0", group)
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))
        record("mirumeai_test_product.egg-info", "Mirumeai_Test.Product", "0.1.0", group + "\n[mirumeai_gdm_inspection.web_x]\na = b\n")
        self.assertIn("mirumeai_gdm_inspection.web_x", MV.product_problem(Path("py"), repo, run)[0])   # 宣言に無い群の登録
        record("mirumeai_test_product.egg-info", "Mirumeai_Test.Product", "0.0.9", group)
        got = MV.product_problem(Path("py"), repo, run)                                # 版が食い違う（入れ直せば直る）
        self.assertEqual(got[1], True)
        self.assertIn("0.0.9・0.1.0", got[0])

    def test_unmet_reads_the_extra_requirements(self):
        """依存の照らし（`_UNMET`）を、偽の dist-info に本物の Python で流す。extra の組の依存は渡した組だけ、ほかの組と
        当たらない marker の依存は見ない。名前の書き方の違いは吸収する。照らす依存は、どの Python にも入りえない名前にする。"""
        if not (importlib.util.find_spec("packaging") or importlib.util.find_spec("pip")):
            self.skipTest("packaging も pip も無い Python")
        site = self.tmp / "site"

        def dist(name, version, requires=()):
            d = site / f"{name.replace('-', '_')}-{version}.dist-info"
            d.mkdir(parents=True)
            lines = ["Metadata-Version: 2.1", f"Name: {name}", f"Version: {version}"]
            (d / "METADATA").write_text("\n".join(lines + [f"Requires-Dist: {r}" for r in requires]) + "\n", encoding="utf-8")

        dist("mirumeai-gdm-inspection", "2.0.1.dev0", ["mirumeai-test-base>=2", 'Mirumeai_Test.Web>=0.100; extra == "web"',
                                            'mirumeai-test-dev; extra == "dev"',
                                            'mirumeai-test-win; sys_platform == "win32"'])
        dist("mirumeai-test-base", "2.2.6")

        def run(cmd, capture=False):
            env = dict(os.environ, PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
            return subprocess.run([sys.executable, "-B"] + [str(c) for c in cmd[1:] if c != "-I"], env=env,
                                  capture_output=True, text=True, check=True).stdout

        self.assertEqual(MV.unmet(Path("py"), "mirumeai-gdm-inspection", "", run), [])
        self.assertEqual(MV.unmet(Path("py"), "mirumeai-gdm-inspection", "web", run), ["Mirumeai_Test.Web が無い"])
        dist("mirumeai-test-web", "0.99.0")
        self.assertEqual(MV.unmet(Path("py"), "mirumeai-gdm-inspection", "web", run),
                         ["Mirumeai_Test.Web 0.99.0 が >=0.100 に合わない"])
        shutil.rmtree(site / "mirumeai_test_web-0.99.0.dist-info")
        dist("mirumeai-test-web", "0.110.0")
        self.assertEqual(MV.unmet(Path("py"), "mirumeai-gdm-inspection", "web", run), [])


# ---------------------------------------------------------------- 入口（main）を通す

class CaseTmp(Tmp):
    """偽の案件のフォルダを作る土台（試験は持たない）。"""

    def case(self, pdm_in_lock=None, trees=True):
        """偽の案件のフォルダ（2 つの clone・この Repository〔案件のフォルダの中の clone〕・配布物）。撮像側の lock は PDM の
        配布物の commit を選ぶ。versions.yaml の撮像側の節は SHA256SUMS の sha256 を持つ。 `trees` なら、 開発の版の Core の
        作業ツリーを .venvs/src/ に置く（移る間の今の組の形。 この道具は作業ツリーを新しく作らない。 決定 6-A・#470）。"""
        pdm, (pdm_commit,) = self.clone(NEW["pdm_clone"])
        ia = self.tmp / NEW["ia_clone"]
        git("init", "-q", ia)
        # lock の GDM の節は、 今の Release の lock の形（前の名前 pdm）。 新しい名前は FormerNames の試験（#591）
        (ia / NEW["lock"]).write_text(json.dumps({"pdm": {"commit": pdm_in_lock or pdm_commit}}), encoding="utf-8")
        ia_commit = commit_all(ia)
        self.product()
        ia_bundle(self.tmp / "wheelhouse" / "ia" / "v1", ia_commit)
        self.versions(ia=ia_commit, pdm=pdm_commit, ia_sums=MV.check_sums(self.tmp / "wheelhouse" / "ia" / "v1"))
        git("init", "-q", self.repo)
        self.release("v2", pdm_commit, "2.0.0")
        self.write(f"wheelhouse/pdm/v2/wheelhouse/{NEW['pdm_dist'].replace('-', '_')}-2.0.0-cp312-cp312-linux_x86_64.whl", "")
        self.ia_commit, self.pdm_commit = ia_commit, pdm_commit
        if trees:
            self.tree(NEW["ia_clone"], ia_commit)
            self.tree(NEW["pdm_clone"], pdm_commit)
        return ia_commit, pdm_commit

    def tree(self, name, commit):
        """今ある作業ツリー（人か前の道具が作った物）を .venvs/src/<clone の名前>-<12 桁> に置く。"""
        dest = self.tmp / ".venvs" / "src" / f"{name}-{commit[:12]}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "-q", "--detach", dest, commit, cwd=self.tmp / name)
        return dest

    def assertNoVenvs(self):
        """組の venv も試しの置き場も作っていない（.venvs/src/ の今ある作業ツリーのほか）。"""
        venvs = self.tmp / ".venvs"
        self.assertEqual(sorted(p.name for p in venvs.iterdir()) if venvs.exists() else [],
                         ["src"] if (venvs / "src").exists() else [])

    def fake_python(self, version="3 12 9"):
        py = self.tmp / "python3.12"
        py.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
        py.chmod(0o755)
        return str(py)

    def use_python(self, pdm="cp312", pdm_build="3.12.16", ia_build="3.12.9", deps=()):
        """偽の案件のフォルダの束（case）を、 PDM の本体の wheel の札 pdm（cpXY）・PDM と撮像側の記録の build.python（None
        なら書かない）・PDM の wheelhouse に足す wheel deps の形にする（release.json は SHA256SUMS に載らない。 #632）。"""
        house = self.tmp / "wheelhouse" / "pdm" / "v2"
        for wheel in (house / "wheelhouse").glob("*.whl"):
            wheel.unlink()
        for name in (f"{NEW['pdm_dist'].replace('-', '_')}-2.0.0-{pdm}-{pdm}-linux_x86_64.whl", *deps):
            self.write(f"wheelhouse/pdm/v2/wheelhouse/{name}", "")
        for rj, build in ((house / "release.json", pdm_build), (self.tmp / "wheelhouse" / "ia" / "v1" / "release.json", ia_build)):
            data = json.loads(rj.read_text(encoding="utf-8"))
            data.pop("build", None)
            if build is not None:
                data["build"] = {"python": build}
            rj.write_text(json.dumps(data), encoding="utf-8")

    def runner(self, cls=FakeRun, ia=None, pdm=None, place=None, **kw):
        """main に渡す偽の命令の作り方（作業ツリーとこの Repository から読まれる道を答える）と、作った物の並び。
        place は置き場（既定は組の .venvs。 試しは .venvs/try）。"""
        trees = (place or self.tmp / ".venvs") / "src"
        made = []

        def make(log):
            r = cls(log, ia=trees / f"{NEW['ia_clone']}-{(ia or self.ia_commit)[:12]}",
                    pdm=trees / f"{NEW['pdm_clone']}-{(pdm or self.pdm_commit)[:12]}", repo=self.repo, **kw)
            made.append(r)
            return r
        return make, made

    def main(self, *args, run=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = MV.main(list(args), repo=self.repo, make_runner=run or self.runner()[0])
        return rc, out.getvalue(), err.getvalue()

    def worktrees(self):
        return [git("worktree", "list", "--porcelain", cwd=self.tmp / n).count("worktree ")
                for n in (NEW["ia_clone"], NEW["pdm_clone"])]

    def stops(self, words, *only):
        """--check でも作るときも、 words を言って、 何も作る前に止まる（venv も作業ツリーも作らない）。"""
        py = self.fake_python()
        for extra in ((), ("--check",)):
            rc, out, err = self.main("--python", py, *only, *extra)
            self.assertEqual(rc, 1, out + err)
            self.assertIn(words, err)
            self.assertNoVenvs()
            self.assertEqual(self.worktrees(), [2, 2])

    def mark(self, name):
        return json.loads((self.tmp / ".venvs" / name / MV.MARK).read_text(encoding="utf-8"))

    def set_partial(self, name):
        MV.write_mark(self.tmp / ".venvs" / name, {k: v for k, v in self.mark(name).items() if k != "complete"},
                      complete=False)

    def advance(self, name):
        """clone に 1 つ commit を足し、その commit を返す。"""
        clone = self.tmp / name
        (clone / "next.txt").write_text("next\n", encoding="utf-8")
        return commit_all(clone, "next")

    def linked_python(self, py):
        """py（偽の Python）を指すリンク（PATH のリンクの Python の形）を、 案件のフォルダの外の置き場に置いて返す（#652）。"""
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        link = Path(place.name).resolve() / "bin" / "python3.12"
        link.parent.mkdir()
        link.symlink_to(py)
        return str(link)

    def made_from(self, venv, python):
        """印のある venv を、 python（リンクの Python）から `python -m venv` で作った形にする（bin/ の python と pyvenv.cfg を
        替える。 印はそのまま。 #652）。"""
        for path in (venv / "bin").glob("python*"):
            path.unlink()
        (venv / "pyvenv.cfg").unlink()
        real_venv(venv, python)

    def venv_calls(self, made):
        """venv を作る命令の、 Python と venv の道の並び。"""
        return [(c[0], c[-1]) for r in made for c in r.calls if c[1:4] == ["-I", "-m", "venv"]]

    def says_home(self, out, label, link, py):
        """venv の Python の置き場が合わない理由（どの python を辿った本体が、 どの home に無いか）を出した（#652）。"""
        self.assertIn(f"{label}: {MV.STATE_TEXT['home']}: bin/python を辿った本体 {py} が、 pyvenv.cfg の home"
                      f"（{Path(link).parent}）にありません", out)


class PlanTests:
    """計画（何も作らない）。両方の宣言の形で流す。"""

    def test_plan(self):
        ia, pdm = self.case()
        with self.assertRaisesRegex(MV.Stop, "Python 3.12"):
            MV.plan(self.tmp, self.repo, self.fake_python("3 10 20"), MV.VENVS)
        p = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
        self.assertEqual(p["venvs"], self.tmp / ".venvs")
        self.assertEqual(p["trees"], {"gdm_inspection_engine": self.tmp / ".venvs" / "src" / f"{NEW['ia_clone']}-{ia[:12]}",
                                      "gdm_inspection": self.tmp / ".venvs" / "src" / f"{NEW['pdm_clone']}-{pdm[:12]}"})
        self.assertEqual(p["release"], self.tmp / "wheelhouse" / "pdm" / "v2")
        self.assertEqual((p["want"]["ai"]["gdm_inspection_release"], p["want"]["ai"]["gdm_inspection_version"]),
                         ("v2", "2.0.0"))
        self.assertEqual((p["want"]["ai"]["gdm_inspection"], p["want"]["web"]["gdm_inspection_engine"]), (pdm, ia))
        self.assertEqual(p["want"]["web"]["schema"], 2)                    # 印の形の版（段 6 で鍵を替えた。 #281）
        self.assertEqual(p["want"]["web"]["product"], str(self.repo))      # 製品のパッケージを入れる木を印に残す
        self.assertEqual(p["want"]["web"]["product_name"], self.dist)
        self.assertEqual(p["package"], self.package)
        self.assertNotIn("gdm_inspection", p["want"]["web"])               # Web の venv は PDM の版で作り直さない
        self.assertEqual((p["want"]["web"]["gdm_inspection_engine_release"], p["want"]["ai"]["gdm_inspection_engine_version"],
                          p["ia_ahead"]), ("v1", "1.0.0", 0))
        self.assertFalse({"image_acquisition_pdm", "pdm", "ia_release", "ia_version", "pdm_release", "pdm_version"}
                         & {k for w in p["want"].values() for k in w})      # 前の印の鍵は書かない
        self.assertEqual(set(p["locks"]), set(MV.VENVS))
        self.assertEqual(p["ia_sums"], p["ia_digest"])                     # versions.yaml の値と照らした
        self.assertNoVenvs()                   # 計画は何も作らない
        # Web だけなら PDM を探さない
        self.assertIsNone(MV.plan(self.tmp, self.repo, self.fake_python("3 12 0"), ("web",))["release"])

    def test_the_venv_python_is_read_from_the_bundles(self):
        """venv の Python（#632）: 使う PDM の配布物の記録（build.python。 無い前の束は本体の wheel の札）の版で、 3.12 を受ける
        （3.10 は段 6〔#765〕で外した）。 --python が無ければ PATH の python<版>。 Web だけなら撮像側の配布物の build.python。 食い違い・受けない版・
        別の版の wheel・版の Python が無い・版の違う Python は、 何も作る前に止まる。"""
        self.case()
        p = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)       # build.python の無い前の形の 3.12 の束（札で決める）
        self.assertEqual((p["python"], p["want"]["ai"]["python"]), (self.fake_python(), "3.12.9"))
        self.assertIn("PDM の配布物 v2 は Python 3.12 で組んだ物", p["why"])
        for pdm_build in ("3.12.16", None):
            with self.subTest(pdm_build=pdm_build):
                self.use_python(pdm_build=pdm_build)
                p = MV.plan(self.tmp, self.repo, self.fake_python("3 12 9"), MV.VENVS)
                self.assertEqual({w["python"] for w in p["want"].values()}, {"3.12.9"})
                with mock.patch.object(MV.shutil, "which", lambda n: self.fake_python("3 12 9") if n == "python3.12" else None):
                    self.assertEqual(MV.plan(self.tmp, self.repo, None, MV.VENVS)["python"], self.fake_python("3 12 9"))
                with mock.patch.object(MV.shutil, "which", lambda n: None), \
                        self.assertRaisesRegex(MV.Stop, r"Python 3\.12 がありません（PATH に python3\.12 が無い。 PDM の配布物 v2 は"
                                                        r" Python 3\.12 で組んだ物）.*python3\.12 と python3\.12-venv の package。"
                                                        r" Python 3\.12 は Ubuntu 24\.04 の標準の python3"):
                    MV.plan(self.tmp, self.repo, None, MV.VENVS)
                with self.assertRaisesRegex(MV.Stop, r"Python 3\.12 で流してください（今は 3\.10\.20。 PDM の配布物 v2 は"):
                    MV.plan(self.tmp, self.repo, self.fake_python("3 10 20"), MV.VENVS)
        # Web だけなら撮像側の配布物の build.python で決める（無ければ止まる）
        self.use_python(pdm="cp310", pdm_build="3.10.22", ia_build="3.12.9")
        p = MV.plan(self.tmp, self.repo, self.fake_python("3 12 9"), ("web",))
        self.assertEqual((p["want"]["web"]["python"], p["why"]), ("3.12.9", "撮像側の配布物 v1 は Python 3.12 で組んだ物"))
        for kw, only, says in (
                ({"ia_build": "3.10.20"}, MV.VENVS, "撮像側の配布物 v1 は Python 3.10 で組んだ物で、 PDM の配布物 v2 の Python 3.12"
                                                     " と違います"),
                ({"ia_build": None}, ("web",), "撮像側の配布物 v1 の release.json に build.python が無く、 Web の venv の Python の"
                                               "版を決められません"),
                ({"ia_build": "3.11.4"}, ("web",), "撮像側の配布物 v1 は Python 3.11 の束です（venv の Python として受ける版は"
                                                   " 3.12）"),
                ({"ia_build": "3.10.20"}, ("web",), "撮像側の配布物 v1 は Python 3.10 の束です（venv の Python として受ける版は"
                                                    " 3.12）"),
                ({"pdm": "cp310", "pdm_build": "3.10.22", "ia_build": "3.10.20"}, MV.VENVS,
                 "PDM の配布物 v2 は Python 3.10 の束です（venv の Python として受ける版は 3.12）"),
                ({"pdm": "cp311", "pdm_build": "3.11.4", "ia_build": None}, MV.VENVS, "PDM の配布物 v2 は Python 3.11 の束です"),
                ({"pdm_build": "3.10.22"}, MV.VENVS, "PDM の配布物 v2 の release.json の build.python（3.10）が、 本体の wheel の札"
                                                     "（3.12）と違います"),
                ({"deps": ("numpy-2.2.6-cp310-cp310-linux_x86_64.whl",)}, MV.VENVS,
                 "PDM の配布物 v2 に、 Python 3.12 でない wheel があります: numpy-2.2.6-cp310-cp310-linux_x86_64.whl")):
            with self.subTest(says):
                self.use_python(**kw)
                with self.assertRaisesRegex(MV.Stop, re.escape(says)):
                    MV.plan(self.tmp, self.repo, self.fake_python("3 12 9"), only)
        self.use_python(deps=("cryptography-50.0.2-cp38-abi3-manylinux_2_28_x86_64.whl", "six-1.17.0-py2.py3-none-any.whl"))
        self.assertEqual(MV.plan(self.tmp, self.repo, self.fake_python("3 12 9"), MV.VENVS)["want"]["ai"]["python"], "3.12.9")
        self.assertNoVenvs()

    def test_the_declaration_is_checked_before_anything(self):
        self.case()
        (self.repo / "pyproject.toml").write_text("[project]\nname = \"1x\"\n", encoding="utf-8")
        with self.assertRaisesRegex(MV.Stop, "使えない字"):
            MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
        self.product()
        (self.repo / "src" / self.package / "__init__.py").unlink()
        with self.assertRaisesRegex(MV.Stop, "__init__.py"):
            MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)

    def test_the_ia_release_is_checked_in_the_plan(self):
        """撮像側の配布物: 計画で選び、SHA256SUMS と versions.yaml の値と照らし、lock を照らす。合わなければ何も作る前に
        止まる。門番の lock が PDM の配布物の wheel と同じ名前を違う版で固定していれば止まる（Web だけなら照らさない）。"""
        self.case()
        whl = next((self.tmp / "wheelhouse" / "ia" / "v1" / "wheelhouse").glob("*.whl"))
        orig = whl.read_bytes()
        whl.write_bytes(b"x")
        with self.assertRaisesRegex(MV.Stop, "SHA256SUMS と違います"):
            MV.plan(self.tmp, self.repo, self.fake_python(), ("web",))
        whl.write_bytes(orig)
        self.write("wheelhouse/pdm/v2/wheelhouse/cryptography-49.0.0-cp310-abi3-manylinux_2_28_x86_64.whl", "")
        with self.assertRaisesRegex(MV.Stop, "PDM の配布物の 49.0.0"):
            MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
        self.assertEqual(set(MV.plan(self.tmp, self.repo, self.fake_python(), ("web",))["locks"]), {"web"})

    def test_a_dev_pin_of_the_ia_uses_the_nearest_release(self):
        """開発中の固定で Release していない撮像側の commit を選ぶと、祖先のいちばん近い配布物を使う。その配布物が
        versions.yaml の commit の物なら、SHA256SUMS を versions.yaml の値と照らす。"""
        self.case()
        newer = self.advance(NEW["ia_clone"])
        self.write("repo/versions.dev.yaml", f"schema_version: 1\ngdm_inspection_engine: {newer}\n")
        p = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
        self.assertEqual((p["ia_release"].name, p["ia_ahead"], p["ia_sums"]), ("v1", 1, p["ia_digest"]))
        self.write("repo/versions.yaml", re.sub(r'sha256sums_sha256: "[0-9a-f]{64}"', f'sha256sums_sha256: "{"1" * 64}"',
                                                (self.repo / "versions.yaml").read_text(encoding="utf-8")))
        with self.assertRaisesRegex(MV.Stop, "sha256sums_sha256.*と違います"):
            MV.plan(self.tmp, self.repo, self.fake_python(), ("web",))

    def test_a_release_not_chosen_by_the_lock_is_refused(self):
        self.case(pdm_in_lock=_A)
        with self.assertRaisesRegex(MV.Stop, "の配布物ではありません"):
            MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)

    def test_links_to_venvs_are_refused(self):
        self.case(trees=False)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.tmp / ".venvs").symlink_to(elsewhere)
        with self.assertRaisesRegex(MV.Stop, "リンク"):
            MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)


class MainTests:
    """引数と流れ（両方の宣言の形で流す）: --check は何も作らない・印の無い venv は消さない・別の版の venv は --rebuild なしでは
    消さない・製品のパッケージの記録が古ければ入れ直す・pip の出力は案件のフォルダの .cache/make_venvs/。"""

    def test_check_makes_nothing(self):
        self.case()
        rc, out, err = self.main("--python", self.fake_python(), "--check")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("何も作っていません", out)
        self.assertNoVenvs()
        self.assertFalse((self.tmp / ".cache").exists())
        self.assertEqual(self.worktrees(), [2, 2])

    def test_making_with_fake_commands(self):
        """偽の命令で作る: 作業ツリーを .venvs/src に作り（clone の checkout は動かさない）、pip の出力を .cache/make_venvs/ に
        書き、印を「今の計画と同じ」にし、作業ツリーに venv のリンクを置く。2 度目は確かめだけ。Core を名前で入れるのは
        配布物から入れる 1 回だけ。"""
        ia, pdm = self.case()
        heads = [git("rev-parse", "HEAD", cwd=self.tmp / n) for n in (NEW["ia_clone"], NEW["pdm_clone"])]
        make, made = self.runner()
        rc, out, err = self.main("--python", self.fake_python(), run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("versions.yaml の sha256sums_sha256 と照らしました", out)
        self.assertEqual(self.worktrees(), [2, 2])
        self.assertEqual([git("rev-parse", "HEAD", cwd=self.tmp / n) for n in (NEW["ia_clone"], NEW["pdm_clone"])], heads)
        self.assertEqual(made[-1].log.parent, self.tmp / ".cache" / "make_venvs")
        want = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)["want"]
        for name in MV.VENVS:
            self.assertEqual(MV.venv_state(self.tmp / ".venvs" / name, want[name]), "same")
            self.assertEqual(self.mark(name)["product_name"], self.dist)
        trees = self.tmp / ".venvs" / "src"
        self.assertEqual(os.readlink(trees / f"{NEW['ia_clone']}-{ia[:12]}" / ".venv"), "../../web")
        self.assertEqual(os.readlink(trees / f"{NEW['ia_clone']}-{ia[:12]}" / ".venv-ai"), "../../ai")
        self.assertEqual(os.readlink(trees / f"{NEW['pdm_clone']}-{pdm[:12]}" / ".venv"), "../../ai")
        calls = made[-1].calls
        self.assertEqual(sum(1 for c in installs(calls) for a in c[c.index("install") + 1:] if core_named(a)), 1)
        for c in installs(calls):
            self.assertEqual(c[1:4], ["-I", "-m", "pip"], c)
            if "-e" not in c:
                for flag in ("--isolated", "--no-index", "--only-binary=:all:"):
                    self.assertIn(flag, c, c)
        self.assertEqual([c[-1] for c in calls if MV._UNMET in c and c[-2] == self.dist], SHAPES[self.shape][4])
        n = len(made)
        rc, out, err = self.main("--python", self.fake_python(), run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([c for r in made[n:] for c in installs(r.calls)], [])        # 2 度目は入れない

    def test_marks_stop_the_tool(self):
        self.case()
        py = self.fake_python()
        web = self.tmp / ".venvs" / "web"
        web.mkdir(parents=True)
        rc, _, err = self.main("--python", py, "--only", "web")
        self.assertEqual(rc, 1)
        self.assertIn("この道具が作った venv ではありません", err)            # 印の無い物は消さない
        self.assertTrue(web.exists())
        MV.write_mark(web, {"venv": "web", "old": True, "product_name": self.dist}, complete=True)
        rc, _, err = self.main("--python", py, "--only", "web")
        self.assertEqual(rc, 1)
        self.assertIn("--rebuild", err)                                        # 別の版の物は --rebuild なしでは消さない
        self.assertTrue((web / MV.MARK).is_file())
        rc, _, _ = self.main("--python", py, "--only", "web", "--check")
        self.assertEqual(rc, 1)                                                # --check も作り直しが要ると知らせる
        self.assertTrue((web / MV.MARK).is_file())
        self.assertEqual(self.worktrees(), [2, 2])

    def test_arguments(self):
        self.case()
        py = self.fake_python()
        with mock.patch.object(MV.os, "geteuid", return_value=0):
            rc, _, err = self.main("--python", py, "--check")
        self.assertEqual(rc, 1)
        self.assertIn("root", err)
        rc, _, err = self.main("--python", py, "--check", "--rebuild")
        self.assertEqual(rc, 1)
        self.assertIn("一緒に使えません", err)
        rc, _, err = self.main("--python", self.fake_python("3 10 20"), "--check")
        self.assertEqual(rc, 1)
        self.assertIn("Python 3.12", err)
        rc, _, err = self.main("--python", str(self.tmp / "無い"), "--check")
        self.assertEqual(rc, 1)
        self.assertIn("Python を流せません", err)
        rc, _, err = self.main("--python", self.fake_python("x y"), "--check")
        self.assertEqual(rc, 1)
        self.assertIn("Python の版を読めません", err)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            MV.main(["--python", py, "--only", "gui"], repo=self.repo)
        self.assertNoVenvs()

    def test_the_repository_is_given_with_repo(self):
        """正本の clone から流す（#406）: `--repo` に案件の Repository を渡せば、道具を置いた木でなくそちらを読み、同じに
        確かめる。案件の Repository でない木（正本の根）を、--repo なしで案件の Repository として読まない。"""
        self.case()
        py = self.fake_python()
        rc, want, err = self.main("--python", py, "--check")
        self.assertEqual(rc, 0, want + err)
        canon = self.tmp / "canon-clone"
        canon.mkdir()
        run = self.runner()[0]
        for args, repo in ((["--repo", str(self.repo)], canon), (["--repo", str(self.repo)], self.repo)):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = MV.main(["--python", py, "--check", *args], repo=repo, make_runner=run)
            self.assertEqual((rc, out.getvalue()), (0, want), err.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = MV.main(["--python", py, "--check"], repo=canon, make_runner=run)
        self.assertEqual(rc, 1)
        self.assertIn("--repo に案件の Repository", err.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err := io.StringIO()):
            rc = MV.main(["--python", py, "--check", "--repo", str(self.tmp / "無い")], repo=canon, make_runner=run)
        self.assertEqual(rc, 1)
        self.assertIn("フォルダではありません", err.getvalue())
        self.assertNoVenvs()
        self.assertEqual(canon.parent, self.tmp)

    def test_rebuild_replaces_other_and_partial_venvs(self):
        """--rebuild: 別の版で作った venv と途中で止まった venv（この道具の印のある物）を消して作り直す。"""
        self.case()
        py = self.fake_python()
        make, made = self.runner()
        self.assertEqual(self.main("--python", py, run=make)[0], 0)
        web, ai = self.tmp / ".venvs" / "web", self.tmp / ".venvs" / "ai"
        self.set_partial("web")
        MV.write_mark(ai, {**{k: v for k, v in self.mark("ai").items() if k != "complete"}, "python": "3.12.0"},
                      complete=True)
        for venv in (web, ai):
            (venv / "残り.txt").write_text("前の物\n", encoding="utf-8")
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("--rebuild", err)
        self.assertTrue((web / "残り.txt").exists() and (ai / "残り.txt").exists())
        n = len(made)
        rc, out, err = self.main("--python", py, "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/web を消しました", out)
        self.assertIn(".venvs/ai を消しました", out)
        self.assertFalse((web / "残り.txt").exists() or (ai / "残り.txt").exists())
        self.assertEqual(len([c for r in made[n:] for c in r.calls if c[1:4] == ["-I", "-m", "venv"]]), 2)
        self.assertTrue(self.mark("web")["complete"] and self.mark("ai")["complete"])
        self.assertEqual(self.mark("ai")["python"], "3.12.9")

    def test_rebuild_after_a_failure_while_making_the_venv(self):
        self.case()
        py = self.fake_python()
        rc, out, err = self.main("--python", py, "--only", "web", run=self.runner(venv_fails=True)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIs(self.mark("web")["complete"], False)
        rc, out, err = self.main("--python", py, "--only", "web")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("途中で止まった", err)
        rc, out, err = self.main("--python", py, "--only", "web", "--rebuild")
        self.assertEqual(rc, 0, out + err)
        self.assertIs(self.mark("web")["complete"], True)

    def test_a_failed_pip_check_or_unmet_extra_stops(self):
        """pip check が落ちる・[web] を含む PDM の依存か製品の extra の依存が満たされないときは、印を途中に戻して止まる。"""
        self.case()
        py = self.fake_python()
        cases = [({"check_fails": True}, "pip check"), ({"unmet": {MV.PDM_DIST: ["fastapi が無い"]}}, "[web] を含む")]
        if SHAPES[self.shape][4]:
            cases.append(({"unmet": {self.dist: ["numpy が無い"]}}, "extra（[parts]）"))
        for kw, words in cases:
            with self.subTest(words=words):
                shutil.rmtree(self.tmp / ".venvs" / "ai", ignore_errors=True)      # 作業ツリー（.venvs/src）は残す
                rc, out, err = self.main("--python", py, "--only", "ai", run=self.runner(**kw)[0])
                self.assertEqual(rc, 1, out + err)
                self.assertIn(words, out)
                self.assertIn("途中に戻しました", err)
                self.assertIs(self.mark("ai")["complete"], False)

    def test_the_lock_is_compared_only_for_the_release_commit(self):
        """開発の版が配布物と同じ commit なら、作るときも --check も撮像側の lock と照らす（--installed）。開発中の固定で
        Release していない commit を選んだら、祖先の配布物の依存で作り、lock とは照らさずに知らせ、印に配布物のタグを残す。"""
        self.case()
        py = self.fake_python()
        for extra in ((), ("--check",)):
            make, made = self.runner()
            rc, out, err = self.main("--python", py, "--only", "ai", *extra, run=make)
            self.assertEqual(rc, 0, out + err)
            self.assertTrue(any("--installed" in c for c in made[-1].calls), extra)
        ahead = self.advance(NEW["pdm_clone"])
        self.write("repo/versions.dev.yaml", f"schema_version: 1\ngdm_inspection: {ahead}\n")
        self.tree(NEW["pdm_clone"], ahead)                                   # 今ある作業ツリー（道具は作らない。 決定 6-A）
        make, made = self.runner(pdm=ahead)
        rc, out, err = self.main("--python", py, "--only", "ai", "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("1 commit 先", out + err)
        self.assertFalse(any("--installed" in c for c in made[-1].calls))
        self.assertEqual((self.mark("ai")["gdm_inspection"], self.mark("ai")["gdm_inspection_release"], self.mark("ai")["complete"]),
                         (ahead, "v2", True))
        make, made = self.runner(pdm=ahead)
        rc, out, err = self.main("--python", py, "--only", "ai", "--check", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertFalse(any("--installed" in c for c in made[-1].calls))

    def test_the_lock_is_compared_on_the_ancestor_path_too(self):
        """祖先の配布物を使う道でも、撮像側の開発の版の lock が選ぶ配布物でなければ、何も作る前に止まる。"""
        self.case()
        ahead = self.advance(NEW["pdm_clone"])
        clone = self.tmp / NEW["ia_clone"]
        (clone / NEW["lock"]).write_text(json.dumps({"pdm": {"commit": _A}}), encoding="utf-8")
        ia = commit_all(clone, "lock")
        self.write("repo/versions.dev.yaml", f"schema_version: 1\ngdm_inspection_engine: {ia}\ngdm_inspection: {ahead}\n")
        for extra in ((), ("--check",)):
            rc, out, err = self.main("--python", self.fake_python(), "--only", "ai", *extra)
            self.assertEqual(rc, 1, extra)
            self.assertIn("の配布物ではありません", err)
            self.assertNoVenvs()

    def test_the_ia_release_and_its_ancestor_through_main(self):
        """出荷の組合せで同じ commit の撮像側の配布物が無ければ止める。開発中の固定なら、祖先のいちばん近い配布物で作り、
        知らせ、印に配布物のタグを残す（その配布物が versions.yaml の commit の物でなければ、SHA256SUMS は照らさずに知らせる）。"""
        self.case()
        py = self.fake_python()
        ahead = self.advance(NEW["ia_clone"])
        text = (self.repo / "versions.yaml").read_text(encoding="utf-8")
        self.write("repo/versions.yaml", text.replace(self.ia_commit, ahead))
        rc, _, err = self.main("--python", py, "--only", "web", "--check")
        self.assertEqual(rc, 1)
        self.assertIn("祖先の配布物へ回るのは開発中の固定だけ", err)
        self.write("repo/versions.dev.yaml", f"schema_version: 1\ngdm_inspection_engine: {ahead}\n")
        self.tree(NEW["ia_clone"], ahead)                                    # 今ある作業ツリー（道具は作らない。 決定 6-A）
        rc, out, err = self.main("--python", py, "--only", "web", run=self.runner(ia=ahead)[0])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("1 commit 先", out)
        self.assertIn("照らす値が無いので照らしていません", out)
        self.assertEqual((self.mark("web")["gdm_inspection_engine"], self.mark("web")["gdm_inspection_engine_release"]),
                         (ahead, "v1"))

    def test_the_sha256sums_is_checked_against_versions_yaml(self):
        """使う撮像側の配布物が versions.yaml の commit の物なら、SHA256SUMS そのものの sha256 を versions.yaml の値と照らす。
        値が無ければ何も作らずに止め、違えば venv を作らない。"""
        self.case()
        py = self.fake_python()
        text = (self.repo / "versions.yaml").read_text(encoding="utf-8")
        self.write("repo/versions.yaml", "".join(l for l in text.splitlines(True) if "sha256sums_sha256" not in l))
        rc, _, err = self.main("--python", py, "--only", "web", "--check")
        self.assertEqual(rc, 1)
        self.assertIn("64 桁の sha256sums_sha256 がありません", err)
        self.write("repo/versions.yaml", re.sub(r'sha256sums_sha256: "[0-9a-f]{64}"', f'sha256sums_sha256: "{"b" * 64}"', text))
        rc, _, err = self.main("--python", py, "--only", "web")
        self.assertEqual(rc, 1)
        self.assertIn("と違います", err)
        self.assertNoVenvs()

    def test_the_ancestor_is_only_for_a_dev_pin(self):
        self.case()
        ahead = self.advance(NEW["pdm_clone"])
        text = (self.repo / "versions.yaml").read_text(encoding="utf-8").replace(self.pdm_commit, ahead)
        self.write("repo/versions.yaml", text)
        rc, _, err = self.main("--python", self.fake_python(), "--only", "ai", "--check")
        self.assertEqual(rc, 1)
        self.assertIn("祖先の配布物へ回るのは開発中の固定だけ", err)

    def test_a_stale_record_is_reinstalled(self):
        """作った venv の製品のパッケージの記録が古ければ（登録を変える前に入れた）、venv は作り直さずに製品のパッケージだけを
        依存なしの editable で、2 つの venv で一緒に入れ直す。--check は入れ直さずに知らせる。"""
        self.case()
        py = self.fake_python()
        make, made = self.runner()
        self.assertEqual(self.main("--python", py, run=make)[0], 0)
        repo = str(self.repo)
        stale_parts = {**self.parts, "mirumeai_gdm_inspection.gone": [["old", "x:y"]]}

        def records(venv_py, calls):
            again = any(c[0] == venv_py and c[-1] == repo for c in installs(calls))
            return None if again else [["0.1.0", stale_parts]]

        n = len(made)
        rc, out, err = self.main("--python", py, "--check", run=self.runner(records=records)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("この道具が入れ直します", out)
        self.assertIn("mirumeai_gdm_inspection.gone", out)
        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("製品のパッケージを入れ直します", out)
        inst = installs(made[-1].calls)
        self.assertEqual(len(inst), 2, inst)
        for c in inst:
            self.assertEqual(c[-3:], ["--no-deps", "-e", repo])
        self.assertFalse(any(c[1:4] == ["-I", "-m", "venv"] for c in made[-1].calls))     # venv は作り直さない

    def test_a_version_bump_reinstalls_the_product_in_both_venvs(self):
        """製品のパッケージの版を上げた後: --check は版の食い違いを知らせて何も入れない。--check なしは、venv を作り直さずに、
        製品のパッケージだけを 2 つの venv で一緒に入れ直す。--only で片方だけのときに、もう片方（この道具の印がある物）の記録が
        clone と合わなければ、入れずに止まる（venv も消さない）。"""
        self.case()
        py = self.fake_python()
        self.assertEqual(self.main("--python", py)[0], 0)
        self.product("0.2.0")
        repo = str(self.repo)
        parts = self.parts

        def records(venv_py, calls):
            again = any(c[0] == venv_py and c[-1] == repo for c in installs(calls))
            return [["0.2.0" if again else "0.1.0", parts]]

        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, "--check", run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("clone の版（0.2.0）と違います", out)
        self.assertEqual(installs(made[-1].calls), [])
        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 0, out + err)
        inst = installs(made[-1].calls)
        self.assertEqual(sorted(c[0] for c in inst), sorted(str(self.tmp / ".venvs" / n / "bin" / "python") for n in MV.VENVS))
        self.assertNotIn("--only を付けずに", out + err)
        self.product("0.3.0")
        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, "--only", "ai", run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/web の製品のパッケージの記録が clone と合いません", err)
        self.assertIn("--only を付けずに流して", err)
        self.assertEqual(installs(made[-1].calls), [])
        self.set_partial("ai")
        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, "--only", "ai", "--rebuild", run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/web の製品のパッケージの記録が clone と合いません", err)
        self.assertTrue((self.tmp / ".venvs" / "ai" / MV.MARK).is_file(), "止めたのに venv を消した")
        self.product("0.1.0")
        rc, out, err = self.main("--python", py, "--only", "ai", "--rebuild")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/ai を作ります", out)

    def test_only_unfixable_problems_are_not_reinstalled(self):
        """直らない問題（記録が 3 つ以上）だけのときは入れ直さず、確かめが落ちて印を途中に戻す。"""
        self.case()
        py = self.fake_python()
        self.assertEqual(self.main("--python", py)[0], 0)
        parts = self.parts
        make, made = self.runner(records=lambda venv_py, calls: [["0.1.0", parts], ["0.0.9", parts], ["0.0.8", parts]])
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("記録が 3 つあり", out)
        self.assertEqual(installs(made[-1].calls), [])
        self.assertIs(self.mark("web")["complete"], False)

    def test_a_venv_made_from_a_linked_python_is_made_again(self):
        """venv は、 リンクの Python でなく、 リンクを辿った本体から作る（#652）。 リンクの Python から作った印のある venv
        （pyvenv.cfg の home がリンクの置き場）は、 印が今の計画と同じでも作り直しが要る物: --check は理由を出して合わないと
        言い、 --rebuild を付けなければ止まり（venv を消さない）、 --rebuild はその venv だけを作り直す。"""
        self.case()
        py = self.fake_python()
        link = self.linked_python(py)
        make, made = self.runner()
        rc, out, err = self.main("--python", link, run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"venv の Python: {py}（", out)
        venvs = self.tmp / ".venvs"
        self.assertEqual(self.venv_calls(made), [(py, str(venvs / n)) for n in MV.VENVS])
        self.made_from(venvs / "ai", link)
        for extra in (("--check",), ()):
            with self.subTest(extra=extra):
                make, made = self.runner()
                rc, out, err = self.main("--python", link, *extra, run=make)
                self.assertEqual(rc, 1, out + err)
                self.says_home(out, ".venvs/ai", link, py)
                self.assertIn(".venvs/web: 今の計画と同じ", out)
                self.assertEqual((self.venv_calls(made), installs([c for r in made for c in r.calls])), ([], []))
                self.assertTrue((venvs / "ai" / MV.MARK).is_file())
        self.assertIn(f".venvs/ai は{MV.STATE_TEXT['home']}物です（--rebuild で、 この道具が作った venv だけを作り直します）", err)
        make, made = self.runner()
        rc, out, err = self.main("--python", link, "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/ai を消しました", out)
        self.assertNotIn(".venvs/web を消しました", out)
        self.assertEqual(self.venv_calls(made), [(py, str(venvs / "ai"))])
        self.assertEqual(self.main("--python", link, "--check")[0], 0)

    def test_one_stale_venv_reinstalls_both(self):
        self.case()
        py = self.fake_python()
        self.assertEqual(self.main("--python", py)[0], 0)
        repo = str(self.repo)
        ai = str(self.tmp / ".venvs" / "ai" / "bin" / "python")
        stale = {**self.parts, "mirumeai_gdm_inspection.gone": [["old", "x:y"]]}

        def records(venv_py, calls):
            if venv_py == ai and not any(c[0] == ai and c[-1] == repo for c in installs(calls)):
                return [["0.1.0", stale]]
            return None

        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("もう片方の venv の製品のパッケージの記録が clone と合わない", out)
        self.assertIn(".venvs/ai: 製品のパッケージの部品の登録", out)            # 自分の問題の文を出す
        self.assertEqual(len(installs(made[-1].calls)), 2)

    def test_a_missing_or_broken_python_stops_without_a_traceback(self):
        """印が「今の計画と同じ」なのに venv の python が無い・流せないときは、--check でも作るときも、traceback でなく
        理由を言って止まる（venv は消さない）。--only で外した venv も同じ。"""
        self.case()
        py = self.fake_python()
        self.assertEqual(self.main("--python", py)[0], 0)
        ai = self.tmp / ".venvs" / "ai" / "bin" / "python"
        ai.unlink()
        parts = self.parts
        for extra in (("--check",), (), ("--only", "web")):
            with self.subTest(extra=extra):
                # --only のときは、流す venv の記録を古くして、もう片方（印がある）の記録を照らす所を通す
                old = (lambda venv_py, calls: [["0.0.9", parts]]) if "--only" in extra else None
                rc, out, err = self.main("--python", py, *extra, run=self.runner(records=old)[0])
                self.assertEqual(rc, 1, out + err)
                self.assertIn(".venvs/ai にこの道具の印があるのに python がありません", err)
                self.assertNotIn("Traceback", err)
                self.assertTrue((self.tmp / ".venvs" / "ai" / MV.MARK).is_file())
        ai.write_text("#!/bin/sh\n", encoding="utf-8")
        ai.chmod(0o755)

        class Gone(FakeRun):
            def __call__(self, cmd, cwd=None, capture=False):
                if str(cmd[0]) == str(ai):
                    raise FileNotFoundError(2, "No such file or directory", str(ai))
                return super().__call__(cmd, cwd, capture)
        rc, out, err = self.main("--python", py, "--check", run=self.runner(cls=Gone)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/ai の確かめを流せません（FileNotFoundError", err)
        rc, out, err = self.main("--python", py, run=self.runner(cls=Gone)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/ai の python を流せません", err)
        self.assertNotIn("Traceback", err)

    def test_the_venv_of_another_product_is_kept(self):
        self.case()
        py = self.fake_python()
        self.assertEqual(self.main("--python", py, "--only", "web")[0], 0)
        MV.write_mark(self.tmp / ".venvs" / "web", {**{k: v for k, v in self.mark("web").items() if k != "complete"},
                                                    "product_name": "other-product"}, complete=False)
        rc, out, err = self.main("--python", py, "--only", "web", "--rebuild")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("別の製品のパッケージ（other-product）", err)
        self.assertEqual(self.mark("web")["product_name"], "other-product")

    def test_a_tree_outside_the_case_folder_is_refused(self):
        self.case()
        outside = tempfile.TemporaryDirectory(dir=self.tmp.parent)    # 案件のフォルダ（tmp）の外
        self.addCleanup(outside.cleanup)
        shutil.rmtree(self.repo / ".git")
        git("init", "-q", "--separate-git-dir", Path(outside.name) / "g", self.repo)
        rc, out, err = self.main("--python", self.fake_python(), "--check")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("案件のフォルダ", err)
        self.assertNoVenvs()


# ---------------------------------------------------------------- 段 6 で外した前の名前（MirumeAI/.github#281）

class FormerNames(Tmp):
    """両 Core の名前を GDM の名前に替える間（MirumeAI/.github#270・#274）に受けた前の名前は、 段 6 で外した
    （development-docs#687）。 今の名前だけを使い、 前の名前は受けない（黙って読み飛ばさずに止めるか、 合わないと言う）。"""

    def test_the_names_are_the_ones_of_the_table(self):
        for attr, key in (("IA_PACKAGE", "ia_package"), ("PDM_PACKAGE", "pdm_package"), ("IA_DIST", "ia_dist"),
                          ("PDM_DIST", "pdm_dist"), ("PARTS_GROUP", "head"), ("IA_LOCK_FILE", "lock"),
                          ("IA_LOCK_SECTIONS", "lock_sections"), ("IA_LOCK_TOOL", "lock_tool")):
            with self.subTest(attr):
                self.assertEqual(getattr(MV, attr), NEW[key])
        self.assertEqual(MV.FORMER_PARTS_GROUP, FORMER["head"])
        self.assertEqual(MV.FORMER_DISTS, {FORMER["ia_dist"]: "撮像側", FORMER["pdm_dist"]: "PDM"})
        self.assertEqual(set(MV.CORE_DISTS), {NEW["ia_dist"], NEW["pdm_dist"], FORMER["ia_dist"], FORMER["pdm_dist"], "pdm"})
        # 旧新の名前から選ぶ表と関数は外した
        for name in ("VERSIONS_KEYS", "VERSIONS_HEADS", "versions_keys", "core_keys", "core_clones", "lock_tool",
                     "tree_modules", "pdm_dist", "installed_as", "PARTS_GROUPS", "IA_DISTS", "PDM_DISTS", "IA_PACKAGES",
                     "PDM_PACKAGES", "IA_LOCK_FILES", "IA_LOCK_KEYS", "IA_LOCK_TOOLS"):
            with self.subTest(name):
                self.assertFalse(hasattr(MV, name))

    def lock_clone(self, files):
        """撮像側の偽の clone（files: ファイルの名前 → 中身）と、 その commit。"""
        clone = self.tmp / "lock-clone"
        shutil.rmtree(clone, ignore_errors=True)
        git("init", "-q", clone)
        (clone / "f.txt").write_text("x\n", encoding="utf-8")
        for name, data in files.items():
            (clone / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return clone, commit_all(clone)

    def test_the_lock_of_the_former_name_is_not_read(self):
        """撮像側の lock は、 今の名前のファイル（gdm_inspection.lock.json）だけを読む（中の GDM の節の名前は下の試験）。 前の
        名前のファイル（pdm.lock.json）は、 在っても見ず、 それしか無ければ止める。"""
        clone, commit = self.lock_clone({NEW["lock"]: {"pdm": {"commit": _B}}, FORMER["lock"]: {"pdm": {"commit": _A}}})
        self.assertEqual(MV.lock_commit(clone, commit), _B)
        for files, words in (({FORMER["lock"]: {"pdm": {"commit": _A}}}, "gdm_inspection.lock.json が無く"),
                             ({}, "gdm_inspection.lock.json が無く"),
                             ({NEW["lock"]: {"other": {"commit": _B}}}, "gdm_inspection.lock.json から PDM の commit を読めません"),
                             ({NEW["lock"]: "{壊れた"}, "から PDM の commit を読めません"),
                             ({NEW["lock"]: {"pdm": {"commit": "abc"}}}, "から PDM の commit を読めません")):
            with self.subTest(files=sorted(files)):
                clone, commit = self.lock_clone(files)
                with self.assertRaisesRegex(MV.Stop, words):
                    MV.lock_commit(clone, commit)

    def test_the_gdm_section_is_read_by_the_new_and_the_former_name(self):
        """撮像側の lock（開発の版の commit の lock・試しの束の lock）と、 撮像側の Product Release の束の release.json の GDM の
        節を、 新しい名前 gdm_inspection を先に、 無ければ前の名前 pdm で読む（撮像側は v0.24.0 から新しい名前で書く。
        MirumeAI/development-docs#1226 の表 N13。 MirumeAI/.github#591）。 新しい名前だけ・両方が同じ・前の名前だけ（今の
        Release）は通り、 両方あって中身が違えば（どちらの向きも）止める。 試しの束の lock の形は、 schema_version 1 と、 どちらか
        一方か両方の節だけを受ける。"""
        wheel = f"{NEW['pdm_dist'].replace('-', '_')}-{{}}-cp312-cp312-linux_x86_64.whl"
        section = {"version": "2.0.0", "tag": "v2.0.0", "tag_object": "8" * 40, "commit": _B, "wheel": wheel.format("2.0.0"),
                   "wheel_sha256": "9" * 64, "sha256sums_sha256": "a" * 64}
        other = dict(section, version="2.0.1", tag="v2.0.1", commit=_C, wheel=wheel.format("2.0.1"))
        mixed = "の GDM の節が、 新しい名前 gdm_inspection と前の名前 pdm で違います"
        forms = {
            "新しい名前だけ": ({"gdm_inspection": section}, None),
            "両方が同じ": ({"gdm_inspection": section, "pdm": dict(section)}, None),
            "前の名前だけ": ({"pdm": section}, None),
            "両方が違う": ({"gdm_inspection": section, "pdm": other}, mixed),
            "両方が違う（前の名前が合う）": ({"gdm_inspection": other, "pdm": section}, mixed),
        }
        pdm = {"data": {"tag": "v2.0.0", "commit": _B}, "digest": "a" * 64, "release": Path("v2.0.0")}
        for label, (sections, says) in forms.items():
            lock = {"schema_version": 1, **sections}
            clone, commit = self.lock_clone({NEW["lock"]: lock})
            calls = {
                "lock_commit": (lambda: MV.lock_commit(clone, commit), _B),
                "gdm_lock": (lambda: MV.gdm_lock(json.dumps(lock).encode("utf-8"), "試しの束 x "), section),
                "check_combination": (lambda: MV.check_combination(
                    {"mode": "release", "data": {"tag": "v1.0.0", **sections}, "release": Path("v1.0.0")}, pdm), section),
            }
            for at, (call, want) in calls.items():
                with self.subTest(form=label, at=at):
                    if says is None:
                        self.assertEqual(call(), want)
                    else:
                        with self.assertRaises(MV.Stop) as e:
                            call()
                        self.assertIn(says, str(e.exception))
        # 試しの束の lock の形: どちらの節も無い・ほかの鍵がある（新しい名前の節と一緒でも）なら止める
        for lock in ({"schema_version": 1}, {"schema_version": 1, "gdm_inspection": section, "other": section},
                     {"schema_version": 1, "pdm": section, "other": section}):
            with self.subTest(lock=sorted(lock)):
                with self.assertRaises(MV.Stop) as e:
                    MV.gdm_lock(json.dumps(lock).encode("utf-8"), "試しの束 x ")
                self.assertIn("schema_version 1 と GDM の節（gdm_inspection。 前の名前 pdm）だけを持つ形でありません",
                              str(e.exception))
        # 撮像側の束の release.json に、 どちらの節も無ければ止める
        with self.assertRaises(MV.Stop) as e:
            MV.check_combination({"mode": "release", "data": {"tag": "v1.0.0"}, "release": Path("v1.0.0")}, pdm)
        self.assertIn("release.json の GDM の節（gdm_inspection。 前の名前 pdm）が無いか形が違います", str(e.exception))

    def test_the_lock_wheel_is_of_an_accepted_python(self):
        """撮像側の lock が選ぶ判定側の wheel の札は、 受ける版（3.12）の cpXY-cpXY（#632。 3.10 は段 6〔#765〕で外した）。 ほかの
        版・ほかの札は止める。"""
        def section(tags):
            return {"version": "2.0.0", "tag": "v2.0.0", "tag_object": "8" * 40, "commit": _B,
                    "wheel": f"{NEW['pdm_dist'].replace('-', '_')}-2.0.0-{tags}-linux_x86_64.whl",
                    "wheel_sha256": "9" * 64, "sha256sums_sha256": "a" * 64}
        for tags in ("cp312-cp312",):
            with self.subTest(tags):
                lock = {"schema_version": 1, "gdm_inspection": section(tags)}
                self.assertEqual(MV.gdm_lock(json.dumps(lock).encode("utf-8"), "試しの束 x "), section(tags))
        for tags in ("cp310-cp310", "cp311-cp311", "cp312-abi3", "py3-none", "cp310-cp312"):
            with self.subTest(tags), self.assertRaisesRegex(MV.Stop, "の値の形が違います"):
                MV.gdm_lock(json.dumps({"schema_version": 1, "gdm_inspection": section(tags)}).encode("utf-8"), "試しの束 x ")

    def test_the_pdm_wheel_of_the_former_name_is_not_installed(self):
        """PDM の配布物は今の名前（mirumeai-gdm-inspection）で入れる。 配布物の wheelhouse にその wheel が無ければ（前の名前の
        wheel しか無くても）止める。"""
        wh = self.tmp / "wh"
        wh.mkdir()
        with self.assertRaisesRegex(MV.Stop, "mirumeai-gdm-inspection の wheel がありません"):
            MV.pdm_wheel(wh)
        (wh / "mirumeai_pdm-2.0.0-cp310-cp310-linux_x86_64.whl").write_bytes(b"")
        with self.assertRaisesRegex(MV.Stop, "前の名前の配布物の束は入れません"):
            MV.pdm_wheel(wh)
        (wh / "mirumeai_gdm_inspection-2.0.0-cp310-cp310-linux_x86_64.whl").write_bytes(b"")
        MV.pdm_wheel(wh)
        self.product()
        venv, run = self.tmp / "venv", FakeRun()
        MV.build_ai(venv, self.tmp / "ia", self.tmp / "pdm", self.repo, self.tmp / "rel", "2.0.0", self.tmp / "iarel",
                    venv / "l", run)
        self.assertEqual(installs(run.calls)[0][-1], f"{NEW['pdm_dist']}[web]==2.0.0")

    def test_former_part_groups_stop(self):
        """差し込みの群は今の頭（mirumeai_gdm_inspection.）だけを読む。 前の頭（mirumeai_pdm.）の群を書いた宣言は、 黙って
        読み飛ばさずに止める（GDM は段 6〔v0.11.0〕から前の頭の群を読まないので、 部品が登録されない。 据え付けの道具も同じ。
        #284）。"""
        self.product()
        iv = _load("install_venvs_for_groups", INSTALL_VENVS) if INSTALL_VENVS.is_file() else None
        for text, group in ((PARTS_PYPROJECT.replace(f'"{_METHODS}"', f'"{FORMER["head"]}extract_methods"'), "extract_methods"),
                            (PARTS_PYPROJECT + f'\n[project.entry-points."{FORMER["head"]}web_extensions"]\nweb = "fake_case.w:x"\n',
                             "web_extensions")):
            with self.subTest(group=group):
                self.write("repo/pyproject.toml", text)
                words = (f'"{FORMER["head"]}{group}"] は前の頭の群です（段 6 で外しました。 GDM は段 6〔v0.11.0〕から前の頭の群を読まないので、 '
                         f'{NEW["head"]}{group} で書く）')
                with self.assertRaisesRegex(MV.Stop, re.escape(words)):
                    MV.read_declaration(self.repo)
                if iv is not None:
                    with self.assertRaisesRegex(iv.Stop, re.escape(words)):
                        iv.read_declaration(self.repo)
        self.write("repo/pyproject.toml", PARTS_PYPROJECT + '\n[project.entry-points."mirumeai_pdmx.y"]\na = "b"\n')
        self.assertEqual(MV.read_declaration(self.repo)["parts"], PARTS)         # 前の頭でない群は見ない

    def test_records_under_the_former_head_are_stale(self):
        """記録の照らし（_RECORDS）は、 段 6 で外した前の頭（mirumeai_pdm.）の群の登録も読み、 宣言に無い群の登録として古いと
        見る（入れ直せば直る。 宣言は前の頭の群を持たない。 GDM の v0.10.0 は前の頭の群も読むので、 見逃さない。 #281 の
        Reviewer A・B）。 本物の Python で、 偽の記録に流す。"""
        site, repo = self.tmp / "site", self.tmp / "product"
        (repo / "src" / "mirumeai_test_product").mkdir(parents=True)
        (repo / "pyproject.toml").write_text(PARTS_PYPROJECT.replace('"fake-case"', '"mirumeai-test-product"'), encoding="utf-8")
        (repo / "src" / "mirumeai_test_product" / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        d = site / "mirumeai_test_product-0.1.0.dist-info"
        d.mkdir(parents=True)
        (d / "METADATA").write_text("Metadata-Version: 2.1\nName: mirumeai-test-product\nVersion: 0.1.0\n", encoding="utf-8")
        group = (f"[{_CHECKS}]\ncheck_a = fake_case.parts.checks\n\n[{_METHODS}]\nmethod_a = fake_case.parts.methods:A\n"
                 "method_b = fake_case.parts.methods:B\n")

        def run(cmd, capture=False):
            env = dict(os.environ, PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
            return subprocess.run([sys.executable, "-B"] + [str(c) for c in cmd[1:] if c != "-I"], env=env,
                                  capture_output=True, text=True, check=True).stdout

        (d / "entry_points.txt").write_text(group, encoding="utf-8")
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))
        (d / "entry_points.txt").write_text(group + f"\n[{FORMER['head']}extract_methods]\nmethod_a = fake_case.parts.methods:A\n",
                                            encoding="utf-8")
        got = MV.product_problem(Path("py"), repo, run)
        self.assertEqual(got[1], True)
        self.assertIn(f"{FORMER['head']}extract_methods", got[0])
        (d / "entry_points.txt").write_text(group + "\n[mirumeai_pdmx.y]\na = b:C\n", encoding="utf-8")
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))          # 前の頭でない群は見ない

    def test_former_dists_in_a_venv_are_refused(self):
        """入れた後の確かめは、 今の名前の配布物・import の名前・lock の道具だけで照らし、 前の名前の配布物
        （mirumeai-pdm・mirumeai-image-acquisition）が venv に入っていれば合わない（前と新しい配布物が混ざった venv）。"""
        self.product()
        ia, pdm, rel = self.tmp / "ia", self.tmp / "pdm", self.tmp / "rel"
        (rel / "wheelhouse").mkdir(parents=True)
        have = {"numpy": "2.2.6", "cryptography": "50.0.2", NEW["ia_dist"]: "1.0.0", NEW["pdm_dist"]: "2.0.1.dev0"}
        run = FakeRun(ia=ia, pdm=pdm, repo=self.repo, have=have)
        self.assertEqual(MV.verify("ai", self.tmp / "ai", ia, pdm, self.repo, rel, run, lock={}), [])
        calls = run.calls
        self.assertTrue(any(MV._UNMET in c and c[-2:] == [NEW["pdm_dist"], "web"] for c in calls))
        self.assertTrue(any(MV._UNMET in c and c[-2:] == [NEW["ia_dist"], "guard"] for c in calls))
        self.assertTrue(any(c[3:] == [str(ia / NEW["lock_tool"]), "--installed"] for c in calls))
        self.assertEqual([c[-1] for c in calls if "find_spec" in " ".join(c)][:2], [NEW["pdm_package"], NEW["ia_package"]])
        # 前の頭は、 前の頭の群への登録を古いと見るためだけに記録の照らしに渡す（#281 の Reviewer A・B）。 ほかの命令には、
        # 前の名前を渡さない
        records = [c for c in calls if MV.RECORDS_MARK in " ".join(c)]
        self.assertEqual([c[-3:] for c in records], [[NEW["head"], _ENGINE_HEAD, FORMER["head"]]])
        former = [v for k, v in FORMER.items() if k not in ("pdm_clone", "pdm_key")]
        self.assertEqual([c for c in calls if c not in records and any(v in a for v in former for a in c)], [])
        for extra, words in (({FORMER["pdm_dist"]: "2.0.0"}, "PDM の前の名前の配布物 mirumeai-pdm が入っています"),
                             ({FORMER["ia_dist"]: "1.0.0"}, "撮像側の前の名前の配布物 mirumeai-image-acquisition が入っています")):
            for name in MV.VENVS:
                with self.subTest(extra=extra, venv=name):
                    run = FakeRun(ia=ia, pdm=pdm, repo=self.repo, have={**have, **extra})
                    bad = MV.verify(name, self.tmp / name, ia, pdm, self.repo, rel if name == "ai" else None, run, lock={})
                    self.assertTrue(any(words in b for b in bad), bad)

    def test_a_mark_of_the_former_keys_needs_a_rebuild(self):
        """Core の鍵を段 6 で替える前の印（形の版 1。 鍵 image_acquisition_pdm・ia_*・pdm・pdm_*）は、 この道具が読めないので
        作り直しが要る（'former'。 --rebuild で消して作り直す）。 途中の印は途中、 別の製品の印は前の印でも止める（消さない）。"""
        web = self.tmp / ".venvs" / "web"
        web.mkdir(parents=True)
        want = {"tool": "dev/make_venvs.py", "schema": MV.SCHEMA, "venv": "web", "product_name": "fake-case",
                NEW["ia_key"]: _A, f"{NEW['ia_key']}_release": "v1", f"{NEW['ia_key']}_version": "1.0.0"}
        former = {"tool": "dev/make_venvs.py", "schema": 1, "venv": "web", "product_name": "fake-case",
                  FORMER["ia_key"]: _A, "ia_release": "v1", "ia_version": "1.0.0"}
        self.assertEqual(MV.SCHEMA, 2)
        MV.write_mark(web, want, complete=True)
        self.assertEqual(MV.venv_state(web, want), "same")
        MV.write_mark(web, former, complete=True)
        self.assertEqual(MV.venv_state(web, want), "former")
        MV.write_mark(web, {**former, "schema": MV.SCHEMA}, complete=True)
        self.assertEqual(MV.venv_state(web, want), "other")             # 形の版が今でも、 鍵が違えば別の計画
        MV.write_mark(web, former, complete=False)
        self.assertEqual(MV.venv_state(web, want), "partial")
        MV.write_mark(web, {**former, "product_name": "other-product"}, complete=True)
        with self.assertRaisesRegex(MV.Stop, "別の製品のパッケージ（other-product）"):
            MV.venv_state(web, want)
        self.assertIn("作り直しが要る", MV.STATE_TEXT["former"])
        # 作り直しが要る今（venv の Python の置き場が pyvenv.cfg の home と合わない venv も。 #652）
        self.assertEqual(MV.REBUILD_STATES, ("other", "partial", "former", "home"))


class VenvHome(Tmp):
    """venv の Python の置き場（#652）: venv は、 渡した・PATH の Python のリンクを辿った本体から作る。 印のある venv は、
    撮像側の起動の土台と同じに、 bin/python と bin/ の python で始まるリンクを辿った本体の置き場が pyvenv.cfg の home で
    なければ作り直しが要る物（`home`）。 偽の Python の本体（base/bin/python3.12）と、 それを指すリンク（links/python3.12）で
    照らす。"""

    def setUp(self):
        super().setUp()
        self.py = self.tmp / "base" / "bin" / "python3.12"
        self.py.parent.mkdir(parents=True)
        self.py.write_text("#!/bin/sh\necho 3 12 9\n", encoding="utf-8")
        self.py.chmod(0o755)
        self.links = self.tmp / "links"
        self.links.mkdir()
        self.link = self.links / "python3.12"
        self.link.symlink_to(self.py)
        self.want = {"tool": "dev/make_venvs.py", "schema": MV.SCHEMA, "venv": "web", "product_name": "fake-case"}
        self.why = "PDM の配布物 v2 は Python 3.12 で組んだ物"

    def venv(self, python, name, complete=True, mark=None):
        """python から `python -m venv` で作った形の、 この道具の印のある venv。"""
        venv = real_venv(self.tmp / name, python)
        MV.write_mark(venv, mark or self.want, complete=complete)
        return venv

    def test_the_venv_python_is_the_file_behind_the_links(self):
        """--python のリンク・PATH の python<版> のリンク・名前だけの --python は、 リンクを辿った本体にする（版の照らしは
        本体で。 本体はそのまま）。 名前だけで PATH に無ければ止まる。"""
        real = str(self.py)
        self.assertEqual(MV.choose_python(str(self.link), (3, 12), self.why), (real, (3, 12, 9)))
        two = self.tmp / "two"
        two.mkdir()
        (two / "python3").symlink_to(os.path.relpath(self.link, two))      # 相対のリンクの先がまたリンク
        self.assertEqual(MV.choose_python(str(two / "python3"), (3, 12), self.why)[0], real)
        self.assertEqual(MV.choose_python(real, (3, 12), self.why)[0], real)
        with mock.patch.object(MV.shutil, "which", lambda n: str(self.link) if n == "python3.12" else None):
            self.assertEqual(MV.choose_python(None, (3, 12), self.why)[0], real)
            self.assertEqual(MV.choose_python("python3.12", (3, 12), self.why)[0], real)
            with self.assertRaisesRegex(MV.Stop, "Python を流せません: python9"):
                MV.choose_python("python9", (3, 12), self.why)
        with self.assertRaisesRegex(MV.Stop, r"Python 3\.10 で流してください（今は 3\.12\.9"):
            MV.choose_python(str(self.link), (3, 10), self.why)

    def test_a_venv_made_from_a_link_needs_a_rebuild(self):
        """リンクの Python から作った venv（home がリンクの置き場）は、 印が今の計画と同じでも違っても `home`。 本体から作った
        venv は今のとおり（same・other）。 途中の印・前の鍵の印は今のとおり。 印の無い venv は止める（触れない）。"""
        bad = self.venv(self.link, "bad")
        self.assertEqual(MV.home_problem(bad), f"bin/python を辿った本体 {self.py} が、 pyvenv.cfg の home（{self.links}）"
                                               "にありません")
        self.assertEqual(MV.venv_state(bad, self.want), "home")
        self.assertEqual(MV.venv_state(bad, {**self.want, "venv": "x"}), "home")
        self.assertIn("home", MV.REBUILD_STATES)
        self.assertEqual(MV.state_text(bad, "home"), f"{MV.STATE_TEXT['home']}: {MV.home_problem(bad)}")
        self.assertEqual(MV.state_text(bad, "other"), MV.STATE_TEXT["other"])
        good = self.venv(self.py, "good")
        self.assertIsNone(MV.home_problem(good))
        self.assertEqual(MV.venv_state(good, self.want), "same")
        self.assertEqual(MV.venv_state(good, {**self.want, "venv": "x"}), "other")
        self.assertEqual(MV.venv_state(self.venv(self.link, "partial", complete=False), self.want), "partial")
        former = self.venv(self.link, "former", mark={**self.want, "schema": 1})
        self.assertEqual(MV.venv_state(former, self.want), "former")
        with self.assertRaisesRegex(MV.Stop, "この道具が作った venv ではありません"):
            MV.venv_state(real_venv(self.tmp / "unmarked", self.link), self.want)

    def test_every_python_of_the_venv_and_the_cfg_are_checked(self):
        """bin/ の python で始まるリンクのどれかの本体が home に無い・pyvenv.cfg が無い・home の行が 1 つでないなら `home`。
        python で始まる名前のリンクでないファイルは照らさない。 bin/python が無い venv は照らさない（印があるのに python が
        無いと、 今のとおり venv_python が止める）。"""
        good = self.venv(self.py, "good")
        (good / "bin" / "python-tool").write_text("#!/bin/sh\n", encoding="utf-8")        # リンクでない物は照らさない
        self.assertEqual(MV.venv_state(good, self.want), "same")
        other = self.tmp / "other" / "python3"
        other.parent.mkdir()
        other.write_text("#!/bin/sh\n", encoding="utf-8")
        (good / "bin" / "python3").unlink()
        (good / "bin" / "python3").symlink_to(other)
        self.assertEqual(MV.home_problem(good), f"bin/python3 を辿った本体 {other} が、 pyvenv.cfg の home（{self.py.parent}）"
                                                "にありません")
        self.assertEqual(MV.venv_state(good, self.want), "home")
        twice = f"home = {self.py.parent}\nhome = {self.py.parent}\n"
        for n, (text, says) in enumerate(((None, "pyvenv.cfg がありません（か読めません）"),
                                          (twice, "pyvenv.cfg の home の行が 1 つでありません（2 行）"),
                                          ("include-system-site-packages = false\n",
                                           "pyvenv.cfg の home の行が 1 つでありません（0 行）"))):
            with self.subTest(says=says):
                venv = self.venv(self.py, f"cfg{n}")
                if text is None:
                    (venv / "pyvenv.cfg").unlink()
                else:
                    (venv / "pyvenv.cfg").write_text(text, encoding="utf-8")
                self.assertEqual((MV.home_problem(venv), MV.venv_state(venv, self.want)), (says, "home"))
        gone = self.venv(self.link, "gone")
        (gone / "bin" / "python").unlink()
        self.assertIsNone(MV.home_problem(gone))
        self.assertEqual(MV.venv_state(gone, self.want), "same")
        with self.assertRaisesRegex(MV.Stop, "印があるのに python がありません"):
            MV.venv_python(self.tmp, "gone")


#: 試しの試験の commit（案件のフォルダの Core の clone に無い。 試しは clone を読まない）: 撮像側と PDM の Product Release の
#: commit と、 Release していない試す commit
_R_IA, _R_PDM, _T_IA, _T_PDM = "1" * 40, "2" * 40, "3" * 40, "4" * 40
_KEYS = (NEW["ia_key"], NEW["pdm_key"])
#: 試しの束の Core の版
TRY_VERSIONS = {NEW["ia_key"]: "1.0.1.dev0", NEW["pdm_key"]: "2.0.1.dev0"}
#: 試しの束を置く案件のフォルダの中の所と、 試しが作ってよい所（案件のフォルダからの道の頭）
TRY_PLACES = ("wheelhouse/try/", ".venvs/try/", ".cache/make_venvs/try/")


def core_wheel(path, dist, version, meta_name=None, meta_version=None):
    """偽の Core の wheel（パッケージの __init__.py と METADATA）。"""
    us = dist.replace("-", "_")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{us}/__init__.py", "X = 1\n")
        z.writestr(f"{us}-{version}.dist-info/METADATA",
                   f"Metadata-Version: 2.1\nName: {meta_name or dist}\nVersion: {meta_version or version}\n")
    return path


def sign(bundle):
    """試しの束の SHA256SUMS（SHA256SUMS のほかの全部。 try.json も載る）を書き、 その sha256（錨）を返す。"""
    rows = []
    for path in sorted(bundle.rglob("*")):
        rel = path.relative_to(bundle).as_posix()
        if path.is_file() and not path.is_symlink() and rel != "SHA256SUMS":
            rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}\n")
    (bundle / "SHA256SUMS").write_text("".join(rows), encoding="utf-8")
    return anchor_of(bundle)


def anchor_of(bundle):
    return hashlib.sha256((bundle / "SHA256SUMS").read_bytes()).hexdigest()


def deps_lock_text(files, head=""):
    """判定側の lock の道具の書く形の lock（頭の注・取り先の行・`# <wheel>`・`<名前>==<版> \\`・`    --hash=sha256:` の組。 #642）。"""
    lines = ["# requirements.txt から作った一覧。 手で直さない。", "# requirements.txt sha256: " + "0" * 64,
             "--index-url https://pypi.org/simple", "--extra-index-url https://download.pytorch.org/whl/cu128",
             *([head] if head else []), ""]
    for name, data in sorted(files.items()):
        dist, version = name.split("-")[:2]
        lines += [f"# {name}", f"{MV.normalize(dist)}=={version} \\", f"    --hash=sha256:{hashlib.sha256(data).hexdigest()}"]
    return "\n".join(lines) + "\n"


def writable(root):
    """書き込みの権限を外した束（この道具が置いた物）を、 試験が変える・消すために戻す。"""
    for path in [root, *root.rglob("*")]:
        if not path.is_symlink():
            path.chmod(path.stat().st_mode | 0o200)


class FakeTryRun(FakeRun):
    """試しの venv の命令の偽物。 入れる命令から、 venv ごとに入った Core（版と direct_url）を覚え、 Core の記録の照らし
    （CORE_RECORD）に答える（`core_record` は答えを替える物: (venv の python, 配布物, 答え) → 答え）。 入った Core は、 試験の
    流しをまたいで `cores`（試験が持つ）に覚える。"""

    def __init__(self, *args, core_record=None, cores=None, **kw):
        super().__init__(*args, **kw)
        self.cores, self.core_record = ({} if cores is None else cores), core_record

    def __call__(self, cmd, cwd=None, capture=False):
        cmd = [str(c) for c in cmd]
        text = " ".join(cmd)
        got = self.cores.setdefault(cmd[0], {})
        if "pip" in cmd and "install" in cmd and "-e" not in cmd:
            if "-r" in cmd:
                for line in Path(cmd[cmd.index("-r") + 1]).read_text(encoding="utf-8").splitlines():
                    if line.startswith("file:"):
                        url = line.split()[0]
                        dist, version = url.rsplit("/", 1)[1].split("-")[:2]
                        got[MV.normalize(dist)] = {"version": version, "direct_url": {"url": url, "archive_info": {}}}
                    m = re.match(r"([A-Za-z0-9._-]+)==(\S+)", line.strip())
                    if m and MV.normalize(m.group(1)) in (NEW["ia_dist"], MV.GDM_CONTRACT_DIST):
                        got[MV.normalize(m.group(1))] = {"version": m.group(2), "direct_url": None}
            else:
                m = re.fullmatch(r"(mirumeai-gdm-inspection)\[web\]==(\S+)", cmd[-1])
                if m:
                    got[m.group(1)] = {"version": m.group(2), "direct_url": None}
        if MV.CORE_RECORD_MARK in text:
            self.calls.append(cmd)
            dist, package = cmd[-2], cmd[-1]
            info = got.get(dist)
            out = {"found": 0} if info is None else {
                "found": 1, "version": info["version"], "direct_url": info["direct_url"], "record": True, "bad_record": [],
                "origin": str(Path(cmd[0]).parent.parent / "lib" / "python3.10" / "site-packages" / package / "__init__.py")}
            if self.core_record:
                out = self.core_record(cmd[0], dist, out) or out
            return json.dumps(out)
        if "importlib.metadata as m, json;" in text:
            self.calls.append(cmd)
            return json.dumps({**self.have, **{d: i["version"] for d, i in got.items()}})
        return super().__call__(cmd, cwd, capture)


class TrialCase(CaseTmp):
    """試し（--try）の試験の土台: 組の形の versions.yaml（両 Core の Product Release）・新しい名前の置き場の 2 つの Product
    Release の束（SHA256SUMS つき。 撮像側の release.json は PDM の束を選ぶ pdm の節を持つ）・開発の固定と、 案件のフォルダの外の
    試しの束（make_try_bundle.py と同じ形）。 案件のフォルダの Core の clone は在る（移る間）が、 試しは git を流さない。"""

    shape = "plain"

    def setUp(self):
        super().setUp()
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        self.bundles = Path(out.name).resolve() / "try-bundles"
        self.bundles.mkdir()
        self.addCleanup(writable, self.bundles)
        self.addCleanup(lambda: writable(self.tmp) if self.tmp.exists() else None)
        self.git_calls, self.cores = [], {}
        real = MV.git

        def recorded(cwd, *args, **kw):
            self.git_calls.append(Path(cwd))
            return real(cwd, *args, **kw)
        p = mock.patch.object(MV, "git", recorded)
        p.start()
        self.addCleanup(p.stop)
        # 試しの置き場（#571）: 一時のフォルダ（--repo の親）を、 その直下の 1 つとして扱う
        p = mock.patch.object(MV, "TRY_ROOT", self.tmp.parent)
        p.start()
        self.addCleanup(p.stop)

    def trial_case(self, ia="try", pdm="release", py=None):
        """py（例: (3, 12)）を渡すと、 2 つの Product Release の束をその版で組んだ形（PDM の本体の wheel の札と両方の
        build.python）にする。 渡さなければ、 PDM の記録に build.python が無い前の形の束（3.12 の札で決める。 #632。 3.10 の札は
        段 6〔#765〕で外した）。"""
        self.py = py or (3, 12)
        tag = f"cp{self.py[0]}{self.py[1]}"
        self.product()
        wh = self.tmp / "wheelhouse"
        self.pdm_rel = wh / NEW_PLACES["pdm"] / "v2.0.0"
        (self.pdm_rel / "wheelhouse").mkdir(parents=True)
        record = {"tag": "v2.0.0", "commit": _R_PDM, "version": "2.0.0"}
        if py is not None:
            record["build"] = {"python": f"{py[0]}.{py[1]}.16"}
        (self.pdm_rel / "release.json").write_text(json.dumps(record), encoding="utf-8")
        (self.pdm_rel / "wheelhouse" / f"{NEW['pdm_dist'].replace('-', '_')}-2.0.0-{tag}-{tag}-linux_x86_64.whl").write_bytes(b"p")
        (self.pdm_rel / "wheelhouse" / "fastapi-1.0.0-py3-none-any.whl").write_bytes(b"d")
        self.pdm_sums = write_sums(self.pdm_rel)
        self.ia_rel = ia_bundle(wh / NEW_PLACES["ia"] / "v1.0.0", _R_IA, tag="v1.0.0", version="1.0.0",
                                python=f"{self.py[0]}.{self.py[1]}.20")
        rj = json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))
        rj["pdm"] = {"version": "2.0.0", "tag": "v2.0.0", "sha256sums_sha256": self.pdm_sums}
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        self.ia_sums = MV.check_sums(self.ia_rel)
        self.versions(ia=_R_IA, pdm=_R_PDM, ia_sums=self.ia_sums)
        dev = "".join(f"{k}: {c}\n" for k, c, mode in ((NEW["ia_key"], _T_IA, ia), (NEW["pdm_key"], _T_PDM, pdm))
                      if mode == "try")
        if dev:
            self.write("repo/versions.dev.yaml", "schema_version: 1\n" + dev)
        git("init", "-q", self.repo)
        self.clones = [self.clone(NEW["ia_clone"])[0], self.clone(NEW["pdm_clone"])[0]]
        self.modes = {NEW["ia_key"]: ia, NEW["pdm_key"]: pdm}
        self.anchors = {k: self.try_bundle(k) for k, mode in self.modes.items() if mode == "try"}
        self.fake_python()

    def name(self, key):
        return f"{MV.CORES[key]}-{(_T_IA if key == NEW['ia_key'] else _T_PDM)[:12]}"

    def src(self, key):
        return self.bundles / self.name(key)

    def placed(self, key):
        return self.tmp / "wheelhouse" / "try" / self.name(key)

    def try_bundle(self, key, tags="py3-none-any", deps=None, deps_python="3.12", deps_lock=None, contract=None,
                   contract_version="2.0.0"):
        """案件のフォルダの外の試しの束（試しの束を作る道具と同じ形。 wheel の札は tags）を作り直し、 錨を返す。 deps（依存の
        wheel のファイルの名前 → 中身）を渡すと、 依存を載せた束（#642。 lock の写し〔deps_lock を渡せばその文〕・deps/・形の版 2 と
        try.json の deps。 deps の python は deps_python）にする。 contract（判定側の約束の配布物の wheel の中身）を渡すと、 約束の
        配布物を載せた束（#692。 置き場 gdm_inspection_contract/ に一覧と版 contract_version の wheel・形の版 3 と gdm_contract）にする。"""
        ia = key == NEW["ia_key"]
        bundle = self.src(key)
        if bundle.exists():
            writable(bundle)
            shutil.rmtree(bundle)
        (bundle / "wheelhouse").mkdir(parents=True)
        dist, version = MV.DISTS[key], TRY_VERSIONS[key]
        wheel = core_wheel(bundle / "wheelhouse" / f"{dist.replace('-', '_')}-{version}-{tags}.whl", dist, version)
        rec = {"schema_version": 1, "kind": "try", "core": MV.CORES[key], "repository": f"MirumeAI/{MV.CORES[key]}",
               "commit": _T_IA if ia else _T_PDM, "tree": "6" * 40, "version": version, "wheel": wheel.name,
               "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
               "base": {"tag": "v1.0.0" if ia else "v2.0.0", "commit": _R_IA if ia else _R_PDM,
                        "sha256sums_sha256": self.ia_sums if ia else self.pdm_sums, "wheel_sha256": "5" * 64, "ahead": 2},
               "build": {"tool": "scripts/platform/make_try_bundle.py", "tool_commit": "7" * 40, "compiled": False,
                         "python": f"{self.py[0]}.{self.py[1]}.20", "built_at": "2026-12-17T00:00:00Z"}}
        if ia:
            cp = f"cp{self.py[0]}{self.py[1]}"
            lock = {"version": "2.0.0", "tag": "v2.0.0", "tag_object": "8" * 40, "commit": _R_PDM,
                    "wheel": f"{NEW['pdm_dist'].replace('-', '_')}-2.0.0-{cp}-{cp}-linux_x86_64.whl",
                    "wheel_sha256": "9" * 64, "sha256sums_sha256": self.pdm_sums}
            (bundle / NEW["lock"]).write_text(json.dumps({"schema_version": 1, "pdm": lock}), encoding="utf-8")
            (bundle / "docs").mkdir()
            (bundle / "docs" / "env_names.tsv").write_text("MIRUME_X\tpublic\n", encoding="utf-8")
            rec["gdm_lock"] = lock
        if deps is not None:
            text = deps_lock_text(deps) if deps_lock is None else deps_lock
            (bundle / MV.TRY_DEPS_LOCK).write_text(text, encoding="utf-8")
            (bundle / MV.TRY_DEPS_DIR).mkdir()
            for name, data in deps.items():
                (bundle / MV.TRY_DEPS_DIR / name).write_bytes(data)
            rec["schema_version"] = 2
            rec["deps"] = {"lock": "requirements-lock.txt", "lock_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                           "python": deps_python, "wheels": len(deps)}
        if contract is not None:
            name = f"mirumeai_gdm_inspection_contract-{contract_version}-py3-none-any.whl"
            house = bundle / MV.GDM_CONTRACT_HOUSE
            house.mkdir()
            (house / name).write_bytes(contract)
            sha = hashlib.sha256(contract).hexdigest()
            (house / MV.GDM_CONTRACT_LIST_NAME).write_text(f"# 一覧\n./{MV.GDM_CONTRACT_HOUSE}/{name} --hash=sha256:{sha}\n",
                                                           encoding="utf-8")
            rec["schema_version"] = 3
            rec["gdm_contract"] = {"wheel": name, "version": contract_version, "wheel_sha256": sha}
        (bundle / "README.md").write_text("# 試しの束\n", encoding="utf-8")
        (bundle / "try.json").write_text(json.dumps(rec), encoding="utf-8")
        anchor = sign(bundle)
        for path in sorted(bundle.rglob("*"), key=lambda p: len(p.parts), reverse=True) + [bundle]:
            path.chmod(path.stat().st_mode & ~0o222)                       # 試しの束を作る道具と同じく書き込みを外す
        return anchor

    def edit(self, key, change, resign=True):
        """試しの束の try.json を change(記録) で替え（resign なら SHA256SUMS を書き直して錨を替える）、 錨を返す。"""
        bundle = self.src(key)
        writable(bundle)
        rec = json.loads((bundle / "try.json").read_text(encoding="utf-8"))
        change(rec)
        (bundle / "try.json").write_text(json.dumps(rec), encoding="utf-8")
        if resign:
            self.anchors[key] = sign(bundle)
        return self.anchors[key]

    def trial_runner(self, cls=FakeTryRun, **kw):
        made = []

        def make(log):
            r = cls(log, repo=self.repo, cores=self.cores, **kw)
            made.append(r)
            return r
        return make, made

    def trial_python(self, version=None):
        """束の版（trial_case の py）の偽の Python（version を渡すと、 その答えの物）。"""
        return self.fake_python(version or f"{self.py[0]} {self.py[1]} 9")

    def trial(self, *args, run=None, anchors=None, try_from=True, python=None):
        anchors = self.anchors if anchors is None else anchors
        extra = [x for k, v in anchors.items() for x in ("--try-sums", f"{k}={v}")]
        if try_from:
            extra += ["--try-from", str(self.bundles)]
        return self.main("--python", self.trial_python(python), "--try", *extra, *args, run=run or self.trial_runner()[0])

    def snapshot(self):
        """案件のフォルダの中の全部の道と中身（dir は None）。"""
        out = {}
        for path in sorted(self.tmp.rglob("*")):
            rel = path.relative_to(self.tmp).as_posix() + ("/" if path.is_dir() and not path.is_symlink() else "")
            out[rel] = None if rel.endswith("/") else (os.readlink(path) if path.is_symlink() else path.read_bytes())
        return out

    def assertNothingTried(self, made=None):
        """置かず・入れず・作らない（試しの置き場も試しの束の置き場も無く、 命令を 1 つも流していない）。"""
        self.assertFalse((self.tmp / ".venvs" / MV.TRY).exists())
        self.assertFalse((self.tmp / "wheelhouse" / "try").exists())
        self.assertFalse((self.tmp / ".cache").exists())
        if made is not None:
            self.assertEqual([c for r in made for c in r.calls], [])

    def assertClonesUntouched(self):
        for clone in self.clones:
            self.assertFalse([c for c in self.git_calls if c == clone or clone in c.parents], "Core の clone に git を流した")
            self.assertEqual(git("worktree", "list", "--porcelain", cwd=clone).count("worktree "), 1)
        self.assertFalse((self.tmp / ".venvs" / "src").exists())
        self.assertFalse((self.tmp / ".venvs" / MV.TRY / "src").exists())

    def stops_before_placing(self, words, *args, check=True, **kw):
        """作るときも --check でも、 words を言って、 置かず・入れずに止まる。"""
        for extra in ((), ("--check",)) if check else ((),):
            make, made = self.trial_runner()
            rc, out, err = self.trial(*args, *extra, run=make, **kw)
            self.assertEqual(rc, 1, out + err)
            self.assertIn(words, err)
            self.assertNothingTried(made)

    def mark(self, name):
        return json.loads((self.tmp / ".venvs" / MV.TRY / name / MV.MARK).read_text(encoding="utf-8"))


#: 判定側の約束の配布物の作り物の wheel の中身（#692。 偽の命令は入れないので中身は何でもよい）
_CONTRACT_WHEEL = b"gdm-contract-wheel"


def contract_files(data=_CONTRACT_WHEEL, version="2.0.0", listed=None):
    """撮像側の木の約束の配布物の置き場（道 → 中身）: 一覧（listed を渡せばその文）と版 version の wheel（#692）。"""
    name = f"mirumeai_gdm_inspection_contract-{version}-py3-none-any.whl"
    text = listed if listed is not None else (f"# 一覧\n./{MV.GDM_CONTRACT_HOUSE}/{name} "
                                              f"--hash=sha256:{hashlib.sha256(data).hexdigest()}\n")
    return {f"{MV.GDM_CONTRACT_HOUSE}/{MV.GDM_CONTRACT_LIST_NAME}": text.encode("utf-8"),
            f"{MV.GDM_CONTRACT_HOUSE}/{name}": data}


class GdmContractTree(CaseTmp):
    """作業ツリーの組の判定側の約束の配布物（#692。 MirumeAI/GDM-inspection-engine#1308）: 撮像側の開発の版の commit に置き場が
    あれば、 何も作る前に照らし、 2 つの venv に作業ツリーの置き場から一覧の hash で入れ、 祖先の束の lock の同じ名前の行は使わない。
    置き場の無い commit は今のまま。"""

    shape = "plain"
    HAVE = {"numpy": "2.2.6", "cryptography": "50.0.2", MV.GDM_CONTRACT_DIST: "2.0.0"}

    def contract_case(self, files=None, bundle_contract=True):
        """撮像側の開発の版を、 約束の配布物の置き場（files。 既定は合う物）と版を持つ lock の commit にし（versions.dev.yaml。
        祖先の束 v1 を使う）、 開発の版の作業ツリーを置く。 bundle_contract なら、 祖先の束の 2 つの lock に約束の配布物の前の版の
        行を書く（外して使う物）。"""
        _, pdm = self.case(trees=False)
        if bundle_contract:
            row = f"{MV.GDM_CONTRACT_DIST}==1.9.0"
            ia_bundle(self.tmp / "wheelhouse" / "ia" / "v1", self.ia_commit, web=("numpy==2.2.6", row),
                      guard=("cryptography==50.0.2", row))
            self.versions(ia=self.ia_commit, pdm=pdm, ia_sums=MV.check_sums(self.tmp / "wheelhouse" / "ia" / "v1"))
        clone = self.tmp / NEW["ia_clone"]
        (clone / NEW["lock"]).write_text(json.dumps({"pdm": {"commit": pdm, "version": "2.0.0"}}), encoding="utf-8")
        for rel, data in (contract_files() if files is None else files).items():
            path = clone / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.newer = commit_all(clone, "contract")
        self.write("repo/versions.dev.yaml", f"schema_version: 1\ngdm_inspection_engine: {self.newer}\n")
        self.ia_tree = self.tree(NEW["ia_clone"], self.newer)
        self.tree(NEW["pdm_clone"], pdm)
        return self.newer

    def test_the_contract_of_the_engine_commit_is_installed_in_both_venvs(self):
        self.contract_case()
        make, made = self.runner(ia=self.newer, have=self.HAVE)
        rc, out, err = self.main("--python", self.fake_python(), run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"判定側の約束の配布物: 撮像側の開発の版の {MV.GDM_CONTRACT_LIST} の 2.0.0", out)
        calls = [c for r in made for c in installs(r.calls)]
        sha = hashlib.sha256(_CONTRACT_WHEEL).hexdigest()
        for name in MV.VENVS:
            venv = self.tmp / ".venvs" / name
            lock = venv / MV.GDM_CONTRACT_LOCK
            self.assertEqual(lock.read_text(encoding="utf-8"), f"{MV.GDM_CONTRACT_DIST}==2.0.0 --hash=sha256:{sha}\n")
            mine = [c for c in calls if c[0] == str(venv / "bin" / "python") and c[-1] == str(lock)]
            self.assertEqual(len(mine), 1, calls)
            for flag in ("--isolated", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps"):
                self.assertIn(flag, mine[0])
            self.assertEqual(mine[0][mine[0].index("--find-links") + 1], str(self.ia_tree / MV.GDM_CONTRACT_HOUSE))
            self.assertNotIn(MV.GDM_CONTRACT_DIST, (venv / MV.VENV_LOCKS[name]).read_text(encoding="utf-8"),
                             "祖先の束の lock の約束の配布物の行は使わない")
            self.assertTrue(self.mark(name)["complete"])
        rc, out, err = self.main("--python", self.fake_python(), "--check", run=self.runner(ia=self.newer, have=self.HAVE)[0])
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/web の確かめ: 合う", out)
        have = {k: v for k, v in self.HAVE.items() if k != MV.GDM_CONTRACT_DIST}
        rc, out, err = self.main("--python", self.fake_python(), "--check", run=self.runner(ia=self.newer, have=have)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"撮像側の開発の版の {MV.GDM_CONTRACT_LIST} の {MV.GDM_CONTRACT_DIST}==2.0.0 が、 入っている版（無い）と違います",
                      out)

    def test_an_engine_commit_without_the_house_is_as_before(self):
        """置き場の無い撮像側の commit は、 束の lock の約束の配布物の行をそのまま使い、 置き場から入れない。"""
        self.contract_case(files={})
        p = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
        self.assertIsNone(p["contract"])
        for name in MV.VENVS:
            self.assertIn(MV.GDM_CONTRACT_DIST, [d for d, _, _ in p["locks"][name]])
        make, made = self.runner(ia=self.newer, have={**self.HAVE, MV.GDM_CONTRACT_DIST: "1.9.0"})
        rc, out, err = self.main("--python", self.fake_python(), "--only", "web", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertFalse((self.tmp / ".venvs" / "web" / MV.GDM_CONTRACT_LOCK).exists())

    def test_a_contract_that_does_not_check_stops_before_anything(self):
        """置き場が照らしに外れれば、 作るときも --check でも、 何も作る前に止まる。"""
        sha = hashlib.sha256(_CONTRACT_WHEEL).hexdigest()
        good = contract_files()
        wheel = f"{MV.GDM_CONTRACT_HOUSE}/mirumeai_gdm_inspection_contract-2.0.0-py3-none-any.whl"
        cases = (
            ("wheel の sha256", {**good, wheel: b"other"}, "の sha256 が、 gdm_inspection_contract/requirements.txt と違います"),
            ("版", contract_files(version="1.9.0"), "の版 1.9.0 が、 gdm_inspection.lock.json の GDM の版（2.0.0）と違います"),
            ("一覧の形", contract_files(listed=f"./{wheel} --hash=sha256:{sha}\n./{wheel} --hash=sha256:{sha}\n"),
             "の 1 行だけを持つ形でありません"),
            ("余分なファイル", {**good, f"{MV.GDM_CONTRACT_HOUSE}/extra.txt": b"x"}, "1 つだけの普通のファイル"),
            ("一覧が無い", {wheel: _CONTRACT_WHEEL}, "gdm_inspection_contract/requirements.txt がありません"),
            ("置き場がファイル", {MV.GDM_CONTRACT_HOUSE: b"x"}, "gdm_inspection_contract が dir でありません"))
        for label, files, words in cases:
            with self.subTest(label):
                self.tearDown_case()
                self.contract_case(files=files)
                self.stops(words)

    def test_a_wheel_link_in_the_commit_is_refused(self):
        _, pdm = self.case(trees=False)
        clone = self.tmp / NEW["ia_clone"]
        (clone / NEW["lock"]).write_text(json.dumps({"pdm": {"commit": pdm, "version": "2.0.0"}}), encoding="utf-8")
        files = contract_files()
        for rel, data in files.items():
            (clone / rel).parent.mkdir(parents=True, exist_ok=True)
            if rel.endswith(".whl"):
                (clone / "elsewhere.whl").write_bytes(data)
                (clone / rel).symlink_to("../elsewhere.whl")
            else:
                (clone / rel).write_bytes(data)
        newer = commit_all(clone, "link")
        with self.assertRaisesRegex(MV.Stop, "1 つだけの普通のファイル（リンクでない）でありません"):
            MV.tree_contract(clone, newer)

    def tearDown_case(self):
        """subTest ごとに、 一時のフォルダの中身を消して作り直す（作業ツリーの登録ごと）。"""
        for path in list(self.tmp.iterdir()):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()


class TrialMain(TrialCase):
    """プラットフォームの試しの venv（--try。 #470・#571）: 照らしてから試しの束を試しの置き場の wheelhouse/try/ に写し、 Core を配布物から
    入れる（editable でなく、 名前で index から取らない）。 Core の clone と作業ツリーに触れず、 試しの置き場の中で閉じる。"""

    def made_calls(self, made):
        return [c for r in made for c in r.calls]

    def test_a_case_folder_makes_no_trial(self):
        """試しの venv は、 試しの置き場の下でだけ作り、 案件のフォルダでは何も作る前に止まる（#571。 development-docs#1209 の決定 1-a）。"""
        self.trial_case()
        before = self.snapshot()
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        for args in ((), ("--check",)):
            with self.subTest(args=args), mock.patch.object(MV, "TRY_ROOT", Path(other.name)):
                make, made = self.trial_runner()
                rc, out, err = self.trial(*args, run=make)
                self.assertNotEqual(rc, 0, out + err)
                self.assertIn("案件のフォルダでは作りません", out + err)
                self.assertEqual(self.made_calls(made), [], "止まる前に命令を流した")
        self.assertEqual(self.snapshot(), before, "止まる前に何か作った")
        self.assertFalse(MV.in_try_place(self.tmp / "repo"), "置き場の直下の下は、 置き場の直下ではない")
        self.assertTrue(MV.in_try_place(self.tmp))

    def test_try_bundles_on_releases_made_with_312(self):
        """3.12 で組んだ Product Release の束（#632）: 祖先の束の記録の版の Python で、 試しの束を置いて入れる（印の python は
        その版）。 版の違う Python・別の版の札の試しの wheel では、 置かず・入れずに止まる。"""
        self.trial_case(ia="try", pdm="try", py=(3, 12))
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make, python="3 10 20")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("Python 3.12 で流してください（今は 3.10.20。 PDM の配布物 v2.0.0 は Python 3.12 で組んだ物）", err)
        self.assertNothingTried(made)
        pdm = NEW["pdm_key"]
        self.anchors[pdm] = self.try_bundle(pdm, tags="cp310-cp310-linux_x86_64")
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"試しの束 に、 Python 3.12 でない wheel があります: {MV.DISTS[pdm].replace('-', '_')}-"
                      f"{TRY_VERSIONS[pdm]}-cp310-cp310-linux_x86_64.whl", err)
        self.assertNothingTried(made)
        self.anchors[pdm] = self.try_bundle(pdm, tags="cp312-cp312-linux_x86_64")
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"venv の Python: {self.trial_python()}（PDM の配布物 v2.0.0 は Python 3.12 で組んだ物）", out)
        self.assertEqual({self.mark(n)["python"] for n in MV.VENVS}, {"3.12.9"})
        self.assertEqual({c[0] for c in self.made_calls(made) if c[1:4] == ["-I", "-m", "venv"]}, {self.trial_python()})

    def test_a_trial_venv_made_from_a_linked_python_is_made_again(self):
        """試しの venv も、 リンクの Python から作った印のある venv は作り直しが要る物（#652）: --check は理由を出して合わないと
        言い、 --rebuild を付けなければ止まり、 --rebuild はその venv だけを作り直す。 リンクを渡しても、 本体から作る。"""
        self.trial_case()
        self.assertEqual(self.trial()[0], 0)
        py = self.trial_python()
        link = self.linked_python(py)
        ai = self.tmp / ".venvs" / MV.TRY / "ai"
        self.made_from(ai, link)
        for extra in (("--check",), ()):
            with self.subTest(extra=extra):
                make, made = self.trial_runner()
                rc, out, err = self.trial(*extra, run=make)
                self.assertEqual(rc, 1, out + err)
                self.says_home(out, ".venvs/try/ai", link, py)
                self.assertIn(".venvs/try/web: 今の計画と同じ", out)
                self.assertEqual(self.venv_calls(made), [])
                self.assertTrue((ai / MV.MARK).is_file())
        make, made = self.trial_runner()
        anchors = [x for k, v in self.anchors.items() for x in ("--try-sums", f"{k}={v}")]
        rc, out, err = self.main("--python", link, "--try", *anchors, "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/try/ai を消しました", out)
        self.assertEqual(self.venv_calls(made), [(py, str(ai))])
        self.assertEqual(self.trial("--check")[0], 0)

    def test_makes_from_a_try_bundle_and_a_release(self):
        """撮像側は試しの束・PDM は Product Release の束: 置いて照らして入れ、 印に試しの束を残す。 2 度目は確かめだけ。"""
        self.trial_case()
        key = NEW["ia_key"]
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("試しの束を照らして置きました", out)
        dest = self.placed(key)
        self.assertEqual(sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()),
                         sorted(p.relative_to(self.src(key)).as_posix() for p in self.src(key).rglob("*") if p.is_file()))
        for p in [dest, *dest.rglob("*")]:
            self.assertEqual(p.stat().st_mode & 0o222, 0, f"置いた束に書き込みの権限が残っている: {p}")
            if p.is_file():
                self.assertEqual(p.read_bytes(), (self.src(key) / p.relative_to(dest)).read_bytes())
        for name in MV.VENVS:
            mark = self.mark(name)
            self.assertIs(mark["complete"], True)
            self.assertEqual((mark["place"], mark[key], mark[f"{key}_try"], mark[f"{key}_try_sums"], mark[f"{key}_try_version"],
                              mark[f"{key}_release"]),
                             ("try", _T_IA, self.name(key), self.anchors[key], TRY_VERSIONS[key], "v1.0.0"))
        self.assertEqual((self.mark("ai")[NEW["pdm_key"]], self.mark("ai")[f"{NEW['pdm_key']}_release"]), (_R_PDM, "v2.0.0"))
        self.assertNotIn(f"{NEW['pdm_key']}_try", self.mark("ai"))
        calls = self.made_calls(made)
        self.assertEqual(made[-1].log.parent, self.tmp / ".cache" / "make_venvs" / "try")
        inst = installs(calls)
        self.assertEqual([c[-1] for c in inst if "-e" in c], [str(self.repo)] * 2)           # editable は製品のパッケージだけ
        self.assertEqual([a for c in inst for a in c[c.index("install") + 1:] if core_named(a)], [f"{NEW['pdm_dist']}[web]==2.0.0"])
        tries = [c for c in inst if c[-1].endswith(MV.TRY_LOCKS[key])]
        self.assertEqual(len(tries), 2)
        for c in tries:
            for flag in ("--isolated", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps"):
                self.assertIn(flag, c, c)
            wheel = dest / "wheelhouse" / json.loads((dest / "try.json").read_text(encoding="utf-8"))["wheel"]
            self.assertEqual(Path(c[-1]).read_text(encoding="utf-8"),
                             f"{wheel.as_uri()} --hash=sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}\n")
        for c in inst:
            if "-e" not in c:
                for flag in ("--isolated", "--no-index", "--only-binary=:all:"):
                    self.assertIn(flag, c, c)
        self.assertClonesUntouched()
        n = len(made)
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("置いてあります", out)
        self.assertEqual(installs([c for r in made[n:] for c in r.calls]), [])           # 2 度目は入れない
        rc, out, err = self.trial("--check", try_from=False)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/try/ai の確かめ: 合う", out)

    def test_both_cores_from_try_bundles(self):
        """両方の Core が試しの束: 判定の venv は PDM の祖先の束から入れてから、 試しの PDM の wheel に入れ替える。"""
        self.trial_case(pdm="try")
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        for key in _KEYS:
            self.assertTrue(self.placed(key).is_dir())
            self.assertEqual(self.mark("ai")[f"{key}_try_version"], TRY_VERSIONS[key])
        ai = [c for c in installs(self.made_calls(made)) if c[0].endswith("/try/ai/bin/python")]
        self.assertEqual(ai[0][-1], f"{NEW['pdm_dist']}[web]==2.0.0")
        self.assertTrue(ai[1][-1].endswith(MV.TRY_LOCKS[NEW["pdm_key"]]))
        self.assertNotIn(f"{NEW['pdm_key']}_try", self.mark("web"))
        self.assertClonesUntouched()

    def test_a_release_engine_with_a_try_gdm(self):
        """撮像側は Product Release の束（束の lock を撮像側自身の行ごと hash で）・PDM は試しの束。 組合せは撮像側の
        release.json の pdm の節と照らす。"""
        self.trial_case(ia="release", pdm="try")
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        inst = installs(self.made_calls(made))
        self.assertIn(str(self.ia_rel / "requirements-guard.lock"), [c[-1] for c in inst])
        self.assertFalse([c for c in inst if c[-1].endswith(MV.TRY_LOCKS[NEW["ia_key"]])])
        self.assertEqual(self.mark("web")[f"{NEW['ia_key']}_release"], "v1.0.0")
        rj = json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))
        writable(self.ia_rel)
        rj["pdm"]["sha256sums_sha256"] = "0" * 64
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        shutil.rmtree(self.tmp / ".venvs" / MV.TRY / "ai")
        rc, out, err = self.trial("--only", "ai")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("release.json の pdm の節が選ぶ束", err)

    def test_a_try_engine_whose_lock_has_the_new_name(self):
        """撮像側の試しの束の lock の GDM の節が、 新しい名前 gdm_inspection だけでも置いて照らして入れる（撮像側は v0.24.0 から
        新しい名前で書く。 MirumeAI/.github#591）。"""
        self.trial_case()
        key = NEW["ia_key"]
        b = self.src(key)
        writable(b)
        lock = json.loads((b / NEW["lock"]).read_text(encoding="utf-8"))
        (b / NEW["lock"]).write_text(json.dumps({"schema_version": 1, "gdm_inspection": lock["pdm"]}), encoding="utf-8")
        self.anchors[key] = sign(b)
        rc, out, err = self.trial()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.mark("ai")[f"{key}_try_version"], TRY_VERSIONS[key])

    def test_a_release_engine_whose_record_has_the_new_name(self):
        """撮像側の Product Release の束の release.json の GDM の節が、 新しい名前 gdm_inspection だけでも置いて照らして入れ
        （MirumeAI/.github#591）、 両方の名前の節が違えば止める。"""
        self.trial_case(ia="release", pdm="try")
        writable(self.ia_rel)
        rj = json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))
        rj["gdm_inspection"] = rj.pop("pdm")
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        rc, out, err = self.trial()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.mark("web")[f"{NEW['ia_key']}_release"], "v1.0.0")
        rj["pdm"] = dict(rj["gdm_inspection"], sha256sums_sha256="0" * 64)
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        shutil.rmtree(self.tmp / ".venvs" / MV.TRY / "ai")
        rc, out, err = self.trial("--only", "ai")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("release.json の GDM の節が、 新しい名前 gdm_inspection と前の名前 pdm で違います", err)

    def test_try_makes_into_its_place_only(self):
        """試しは、 試しの置き場（.venvs/try/）・試しの束の置き場（wheelhouse/try/）・pip の出力（.cache/make_venvs/try/）の
        ほかを作らず変えない（組の venv・Product Release の束・Core の clone・この Repository の版の選択。 #313・#470）。"""
        self.trial_case(pdm="try")
        for name in MV.VENVS:                                                  # 組の venv（別の木から入れた物）
            (self.tmp / ".venvs" / name).mkdir(parents=True)
            MV.write_mark(self.tmp / ".venvs" / name, {"venv": name, "product": str(self.tmp / "group-tree")}, complete=True)
        before = self.snapshot()
        rc, out, err = self.trial()
        self.assertEqual(rc, 0, out + err)
        after = self.snapshot()
        changed = sorted(k for k in set(before) | set(after) if before.get(k, 0) != after.get(k, 0))
        self.assertTrue(changed)
        self.assertEqual([k for k in changed if not k.startswith(TRY_PLACES) and k not in ("wheelhouse/try/", ".cache/",
                                                                                            ".cache/make_venvs/")], [])
        self.assertEqual([k for k in changed if k in before], [])                    # 前から在る物は変えない
        self.assertClonesUntouched()

    def test_check_does_not_place(self):
        self.trial_case()
        before = self.snapshot()
        rc, out, err = self.trial("--check")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("--check なので写しません", out)
        self.assertEqual(self.snapshot(), before)
        rc, out, err = self.trial("--check", try_from=False)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("--try-from に", err)

    def test_a_placed_bundle_is_never_rewritten(self):
        """置いた束が錨と合わなくなったら、 作るときも --rebuild でも --check でも止まり、 置いた物を書き換えない（作り直した
        束を同じ置き場に置かない）。"""
        self.trial_case()
        key = NEW["ia_key"]
        self.assertEqual(self.trial("--only", "web")[0], 0)
        readme = self.placed(key) / "README.md"
        readme.chmod(0o644)
        readme.write_text("# 書き換えた\n", encoding="utf-8")
        for extra in ((), ("--rebuild",), ("--check",)):
            with self.subTest(extra=extra):
                rc, out, err = self.trial("--only", "web", *extra)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("この道具が書き換えません。 --rebuild でも", err)
                self.assertEqual(readme.read_text(encoding="utf-8"), "# 書き換えた\n")
        readme.write_text("# 試しの束\n", encoding="utf-8")
        readme.chmod(0o444)
        self.edit(key, lambda r: r["build"].update(built_at="2026-12-18T00:00:00Z"))   # 作り直した束（錨が替わる）
        rc, out, err = self.trial("--only", "web", "--rebuild")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("この道具が書き換えません", err)
        self.assertNotIn("2026-12-18", (self.placed(key) / "try.json").read_text(encoding="utf-8"))

    def test_it_rechecks_right_before_making(self):
        """各 venv を作る直前に、 置いた所から全部を照らし直す: Web の venv を作った後に PDM の束が替わったら、 判定の venv を
        作らずに止まる。"""
        self.trial_case()
        rel = self.pdm_rel

        class Tamper(FakeTryRun):
            def __call__(self, cmd, cwd=None, capture=False):
                if [str(c) for c in cmd[1:4]] == ["-I", "-m", "venv"] and str(cmd[-1]).endswith("/try/web"):
                    whl = next((rel / "wheelhouse").glob("fastapi-*"))
                    whl.write_bytes(b"x")
                return super().__call__(cmd, cwd, capture)
        rc, out, err = self.trial(run=self.trial_runner(cls=Tamper)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("SHA256SUMS と違います", err)
        self.assertTrue((self.tmp / ".venvs" / MV.TRY / "web").exists())
        self.assertFalse((self.tmp / ".venvs" / MV.TRY / "ai").exists())

    def test_the_copy_is_checked_again(self):
        """写した物を錨でもう一度照らす: 照らした後・写す前に元の束が替わったら、 置かずに（作った置き場を消して）止まる。"""
        self.trial_case()
        key = NEW["ia_key"]
        real, seen = MV.check_try, []

        def check(bundle, *args):
            got = real(bundle, *args)
            seen.append(bundle)
            if bundle == self.src(key) and seen.count(bundle) == 2:              # 置く所の照らしの後（写す前）
                writable(bundle)
                (bundle / "README.md").write_text("# 写す前に替えた\n", encoding="utf-8")
            return got
        with mock.patch.object(MV, "check_try", check):
            rc, out, err = self.trial()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("sha256 が SHA256SUMS と違います", err)
        self.assertFalse(self.placed(key).exists())
        self.assertFalse((self.tmp / ".venvs" / MV.TRY).exists())

    def test_the_installed_cores_are_checked(self):
        """入れた後の確かめ: Core の記録が 1 つでない・版が違う・editable・試しの束の wheel を指さない・RECORD が合わない・venv の
        外から読まれるときは、 印を途中に戻して止まる。"""
        self.trial_case()
        ia = NEW["ia_dist"]
        cases = [
            (lambda o: {**o, "found": 2}, "記録が 1 つでありません"),
            (lambda o: {**o, "version": "1.0.0"}, "使う束の版（1.0.1.dev0）と違います"),
            (lambda o: {**o, "direct_url": {"url": "file:///else.whl", "dir_info": {"editable": True}}}, "editable か dir"),
            (lambda o: {**o, "direct_url": {"url": "file:///else.whl", "archive_info": {}}}, "direct_url.json が、 置いた"),
            (lambda o: {**o, "bad_record": [f"{NEW['ia_package']}/__init__.py"]}, "RECORD が無いか"),
            (lambda o: {**o, "origin": "/elsewhere/x/__init__.py"}, "venv の中から読まれません"),
        ]
        for change, words in cases:
            with self.subTest(words=words):
                shutil.rmtree(self.tmp / ".venvs" / MV.TRY / "web", ignore_errors=True)
                make, _ = self.trial_runner(core_record=lambda py, dist, out: change(out) if dist == ia else None)
                rc, out, err = self.trial("--only", "web", run=make)
                self.assertEqual(rc, 1, out + err)
                self.assertIn(words, out)
                self.assertIn("途中に戻しました", err)
                self.assertIs(self.mark("web")["complete"], False)

    def test_group_marks_are_checked(self):
        """組の venv の印から組が読む木を照らせないとき（印が無い・読めない・product が無い）と、 この木が組の木のときは、 --check
        でも何も作る前に止まる（#313・#318）。"""
        self.trial_case()
        web = self.tmp / ".venvs" / "web"
        web.mkdir(parents=True)
        for mark, words in ((None, "組の .venvs/web に、 この道具の印がありません"), ("{", ".venvs/web の印を読めません"),
                            (json.dumps({"venv": "web"}), "印に、 製品のパッケージを読む木（product）がありません"),
                            (json.dumps({"venv": "web", "product": 1}), "印に、 製品のパッケージを読む木（product）がありません"),
                            (json.dumps({"venv": "web", "product": str(self.repo)}), "組の .venvs/web が製品のパッケージを読む木です")):
            with self.subTest(words=words):
                if mark is not None:
                    (web / MV.MARK).write_text(mark, encoding="utf-8")
                self.stops_before_placing(words)
        (web / MV.MARK).write_text(json.dumps({"venv": "web", "product": str(self.tmp / "group-tree")}), encoding="utf-8")
        self.assertEqual(self.trial("--check")[0], 0)

    def test_links_in_the_places_are_refused(self):
        self.trial_case()
        other = self.tmp / "elsewhere"
        other.mkdir()
        for link in (self.tmp / ".venvs", self.tmp / ".venvs" / MV.TRY, self.tmp / "wheelhouse" / "try"):
            with self.subTest(link=link.name):
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(other)
                rc, out, err = self.trial()
                self.assertEqual(rc, 1, out + err)
                self.assertIn("がリンクです", err)
                self.assertEqual(list(other.iterdir()), [])
                link.unlink()
                if (self.tmp / ".venvs").exists():
                    shutil.rmtree(self.tmp / ".venvs")

    def test_remove_only_in_its_own_place(self):
        group, trial = self.tmp / ".venvs", self.tmp / ".venvs" / MV.TRY
        for place in (group, trial):
            (place / "web").mkdir(parents=True)
            MV.write_mark(place / "web", {"venv": "web"}, complete=True)
        with self.assertRaises(MV.Stop):
            MV.remove_venv(group / "web", trial)                                # 試しの置き場として組の venv を消さない
        with self.assertRaises(MV.Stop):
            MV.remove_venv(trial / "web", group)
        self.assertTrue((group / "web").exists() and (trial / "web").exists())
        self.assertEqual((MV.where(group), MV.where(trial)), (".venvs", ".venvs/try"))


class TrialGdmContract(TrialCase):
    """約束の配布物を載せた撮像側の試しの束（#692）: 2 つの venv に試しの束の置き場から一覧の hash で入れ、 祖先の束の lock の
    同じ名前の行は使わない。 照らしに外れれば、 作るときも --check でも、 置かず・入れずに止まる。"""

    def contract_case(self):
        """撮像側は試しの束（約束の配布物つき）・PDM は Product Release の束。 祖先の撮像側の束の 2 つの lock に約束の配布物の
        前の版の行を書く（外して使う物）。"""
        self.trial_case(ia="try", pdm="release")
        self.key = NEW["ia_key"]
        row = f"{MV.GDM_CONTRACT_DIST}==1.9.0"
        writable(self.ia_rel)
        self.ia_rel = ia_bundle(self.tmp / "wheelhouse" / NEW_PLACES["ia"] / "v1.0.0", _R_IA, tag="v1.0.0", version="1.0.0",
                                python=f"{self.py[0]}.{self.py[1]}.20", web=("numpy==2.2.6", row),
                                guard=("cryptography==50.0.2", row))
        rj = json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))
        rj["pdm"] = {"version": "2.0.0", "tag": "v2.0.0", "sha256sums_sha256": self.pdm_sums}
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        self.ia_sums = MV.check_sums(self.ia_rel)
        self.versions(ia=_R_IA, pdm=_R_PDM, ia_sums=self.ia_sums)
        self.anchors[self.key] = self.try_bundle(self.key, contract=_CONTRACT_WHEEL)

    def test_a_try_engine_with_the_contract_installs_it_in_both_venvs(self):
        self.contract_case()
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make)
        self.assertEqual(rc, 0, out + err)
        placed = self.placed(self.key)
        sha = hashlib.sha256(_CONTRACT_WHEEL).hexdigest()
        calls = [c for r in made for c in installs(r.calls)]
        for name in MV.VENVS:
            venv = self.tmp / ".venvs" / MV.TRY / name
            lock = venv / MV.GDM_CONTRACT_LOCK
            self.assertEqual(lock.read_text(encoding="utf-8"), f"{MV.GDM_CONTRACT_DIST}==2.0.0 --hash=sha256:{sha}\n")
            mine = [c for c in calls if c[0] == str(venv / "bin" / "python") and c[-1] == str(lock)]
            self.assertEqual(len(mine), 1, calls)
            for flag in ("--isolated", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps"):
                self.assertIn(flag, mine[0])
            self.assertEqual(mine[0][mine[0].index("--find-links") + 1], str(placed / MV.GDM_CONTRACT_HOUSE))
            self.assertNotIn(MV.GDM_CONTRACT_DIST, (venv / MV.VENV_LOCKS[name]).read_text(encoding="utf-8"),
                             "祖先の束の lock の約束の配布物の行は使わない")
            self.assertTrue(self.mark(name)["complete"])
        self.assertClonesUntouched()
        rc, out, err = self.trial("--check", try_from=False)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/try/web の確かめ: 合う", out)

    def test_the_installed_contract_must_be_the_list_version(self):
        """入れた後の確かめ: 入っている約束の配布物の版が一覧と違えば合わない（#692）。"""
        self.contract_case()
        rc, out, err = self.trial("--only", "web")
        self.assertEqual(rc, 0, out + err)
        py = str(self.tmp / ".venvs" / MV.TRY / "web" / "bin" / "python")
        self.cores[py][MV.GDM_CONTRACT_DIST]["version"] = "1.0.0"           # 入れた後に別の版に替わった形
        rc, out, err = self.trial("--only", "web", "--check", try_from=False)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"撮像側の試しの束の {MV.GDM_CONTRACT_LIST} の {MV.GDM_CONTRACT_DIST}==2.0.0 が、 入っている版（1.0.0）と"
                      "違います", out)

    def test_a_contract_that_does_not_check_stops_before_placing(self):
        self.contract_case()
        house = self.src(self.key) / MV.GDM_CONTRACT_HOUSE

        def files(change):
            def go():
                b = self.src(self.key)
                writable(b)
                change(b / MV.GDM_CONTRACT_HOUSE)
                self.anchors[self.key] = sign(b)
            return go

        def record(change):
            return lambda: self.edit(self.key, change)
        wheel = house / "mirumeai_gdm_inspection_contract-2.0.0-py3-none-any.whl"
        cases = (
            ("記録が一覧と違う", record(lambda r: r["gdm_contract"].update(wheel_sha256="0" * 64)),
             "の try.json の gdm_contract が、 束の gdm_inspection_contract/requirements.txt と違います"),
            ("記録の形", record(lambda r: r["gdm_contract"].update(extra="x")), "の gdm_contract の形が違います"),
            ("形の版", record(lambda r: r.update(schema_version=1)), "の schema_version が整数の 3 でありません"),
            ("記録が無い", record(lambda r: (r.pop("gdm_contract"), r.update(schema_version=1))),
             "gdm_inspection_contract/ がありますが、 try.json に gdm_contract がありません"),
            ("wheel の中身", files(lambda h: wheel.write_bytes(b"other")), "の sha256 が、 gdm_inspection_contract/requirements.txt と違います"),
            ("余分なファイル", files(lambda h: (h / "extra.txt").write_text("x", encoding="utf-8")), "1 つだけでありません"),
            ("一覧の形", files(lambda h: (h / MV.GDM_CONTRACT_LIST_NAME).write_text("# 空\n", encoding="utf-8")),
             "の 1 行だけを持つ形でありません"))
        for label, change, words in cases:
            with self.subTest(label):
                self.anchors[self.key] = self.try_bundle(self.key, contract=_CONTRACT_WHEEL)
                change()
                self.stops_before_placing(words)

    def test_the_contract_version_must_be_the_lock_version(self):
        self.contract_case()
        self.anchors[self.key] = self.try_bundle(self.key, contract=_CONTRACT_WHEEL, contract_version="1.9.0")
        self.stops_before_placing("の版 1.9.0 が、 束の gdm_inspection.lock.json の GDM の版 2.0.0 と違います")

    def test_only_an_engine_bundle_carries_the_contract(self):
        self.trial_case(ia="release", pdm="try")
        pdm = NEW["pdm_key"]
        self.anchors[pdm] = self.try_bundle(pdm, contract=_CONTRACT_WHEEL)
        self.stops_before_placing("の gdm_contract がありますが、 撮像側の束でありません")


class TrialChecks(TrialCase):
    """試しの束の照らし（頭の説明の (1)〜(5) と引数）を 1 つずつ外した形: どれも、 作るときも --check でも、 置かず・入れずに
    止まる。"""

    def setUp(self):
        super().setUp()
        self.trial_case()
        self.key = NEW["ia_key"]

    def fresh(self):
        self.anchors[self.key] = self.try_bundle(self.key)
        return self.src(self.key)

    def test_the_anchor_is_checked(self):
        self.stops_before_placing("--try-sums の gdm_inspection_engine の値", anchors={self.key: "0" * 64})

    def test_the_listing_is_checked(self):
        """SHA256SUMS の行の形と道・載っていない物・リンク・sha256・release.json。"""
        def bad_line(b):
            (b / "SHA256SUMS").write_text((b / "SHA256SUMS").read_text(encoding="utf-8") + "x  y\n", encoding="utf-8")

        def parent(b):
            (b / "SHA256SUMS").write_text((b / "SHA256SUMS").read_text(encoding="utf-8") + f"{'0' * 64}  ../x\n",
                                          encoding="utf-8")

        def extra(b):
            (b / "extra.txt").write_text("x\n", encoding="utf-8")

        def link(b):
            (b / "link").symlink_to(b / "README.md")

        def changed(b):
            (b / "README.md").write_text("# 替えた\n", encoding="utf-8")

        def release(b):
            (b / "release.json").write_text("{}", encoding="utf-8")
            sign(b)

        for change, words, resign in ((bad_line, "行目の形が違います", True), (parent, "行目の形が違います", True),
                                      (extra, "載っていないファイルがあります", False), (link, "リンクがあります", False),
                                      (changed, "sha256 が SHA256SUMS と違います", False), (release, "release.json があります", True)):
            with self.subTest(words=words, change=change.__name__):
                b = self.fresh()
                writable(b)
                change(b)
                if resign:
                    self.anchors[self.key] = anchor_of(b)
                self.stops_before_placing(words)

    def test_the_record_is_checked(self):
        """try.json の形と中身。"""
        def meta(r):
            b = self.src(self.key)
            whl = b / "wheelhouse" / r["wheel"]
            core_wheel(whl, NEW["ia_dist"], TRY_VERSIONS[self.key], meta_name="other-dist")
            r["wheel_sha256"] = hashlib.sha256(whl.read_bytes()).hexdigest()

        def two_wheels(r):
            core_wheel(self.src(self.key) / "wheelhouse" / "mirumeai_gdm_inspection_engine-0.0.1-py3-none-any.whl",
                       NEW["ia_dist"], "0.0.1")

        for change, words in ((lambda r: r.update(schema_version=True), "schema_version が整数の 1 でありません"),
                              (lambda r: r.update(kind="release"), "kind が"),
                              (lambda r: r.update(core=MV.CORES[NEW["pdm_key"]]), "core か repository が"),
                              (lambda r: r.update(commit="5" * 40), "commit が、 開発の版の"),
                              (lambda r: r.update(version="9.9.9"), "wheel が、 mirumeai-gdm-inspection-engine の版"),
                              (lambda r: r.update(wheel_sha256="0" * 64), "wheel_sha256 が"),
                              (meta, "METADATA の Name・Version"),
                              (two_wheels, "wheelhouse/ が、 try.json の wheel 1 つだけでありません"),
                              (lambda r: r["base"].update(ahead=0), "base の形が違います"),
                              (lambda r: r["base"].update(ahead=True), "base の形が違います"),
                              (lambda r: r["build"].update(compiled=True), "build.compiled が"),
                              (lambda r: r["gdm_lock"].update(version="2.0.9"), "gdm_lock が、 束の gdm_inspection.lock.json")):
            with self.subTest(words=words):
                self.fresh()
                self.edit(self.key, change)
                self.stops_before_placing(words)

    def test_the_lock_rules_are_checked(self):
        """撮像側の束の lock が lock の決まりに合わなければ止まる（try.json の gdm_lock と同じでも）。"""
        for change, words in ((lambda p: p.update(tag="v9"), "の値の形が違います"),
                              (lambda p: p.update(extra="x"), "の文字だけを持つ形でありません")):
            with self.subTest(words=words):
                b = self.fresh()
                writable(b)
                lock = json.loads((b / NEW["lock"]).read_text(encoding="utf-8"))
                change(lock["pdm"])
                (b / NEW["lock"]).write_text(json.dumps(lock), encoding="utf-8")
                self.edit(self.key, lambda r: r.update(gdm_lock=lock["pdm"]))
                self.stops_before_placing(words)

    def test_the_base_is_checked(self):
        """祖先の束: 無い・release.json の commit が違う・SHA256SUMS の sha256 が違う・中身が SHA256SUMS と合わない。"""
        for change, words in ((lambda r: r["base"].update(tag="v9.9.9"), "祖先の Product Release の束（撮像側 v9.9.9）"),
                              (lambda r: r["base"].update(commit="5" * 40), "release.json の tag・commit が"),
                              (lambda r: r["base"].update(sha256sums_sha256="0" * 64), "base の sha256sums_sha256")):
            with self.subTest(words=words):
                self.fresh()
                self.edit(self.key, change)
                self.stops_before_placing(words)
        self.fresh()
        lock = self.ia_rel / "requirements-web.lock"
        text = lock.read_bytes()
        lock.write_bytes(text + b"\n")
        self.stops_before_placing("sha256 が SHA256SUMS と違います")
        lock.write_bytes(text)

    def test_the_combination_is_checked(self):
        """使う PDM の束が、 撮像側の試しの束の lock が選ぶ束でなければ止まる（tag・SHA256SUMS の sha256・commit）。"""
        for change in (lambda p: p.update(sha256sums_sha256="0" * 64), lambda p: p.update(commit="5" * 40)):
            with self.subTest():
                b = self.fresh()
                writable(b)
                lock = json.loads((b / NEW["lock"]).read_text(encoding="utf-8"))
                change(lock["pdm"])
                (b / NEW["lock"]).write_text(json.dumps(lock), encoding="utf-8")
                self.edit(self.key, lambda r: r.update(gdm_lock=lock["pdm"]))
                self.stops_before_placing("が選ぶ束", "--only", "ai")
        rc, out, err = self.trial("--only", "web")                              # Web の venv は PDM を使わない
        self.assertEqual(rc, 0, out + err)

    def test_the_arguments_are_checked(self):
        self.stops_before_placing("--try-sums gdm_inspection_engine=<64 桁> で渡してください", anchors={})
        self.stops_before_placing("Product Release の束を使います", anchors={**self.anchors, NEW["pdm_key"]: "0" * 64})
        self.stops_before_placing("流す venv（web）で使いません", "--only", "web",
                                  anchors={**self.anchors, NEW["pdm_key"]: "0" * 64})
        self.stops_before_placing("--try-from に", try_from=False)
        self.stops_before_placing("--try-sums は `<Core の鍵>=<64 桁", anchors={"pdm": "0" * 64})
        self.stops_before_placing("--try-sums は `<Core の鍵>=<64 桁", anchors={self.key: "A" * 64})
        rc, out, err = self.main("--python", self.fake_python(), "--try-sums", f"{self.key}={'0' * 64}")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("--try と一緒に使います", err)
        for where in (self.tmp / "無い", self.tmp / "wheelhouse"):
            rc, out, err = self.main("--python", self.fake_python(), "--try", "--try-sums", f"{self.key}={self.anchors[self.key]}",
                                     "--try-from", str(where))
            self.assertEqual(rc, 1, out + err)
            self.assertIn("--try-from の", err)
        self.assertNothingTried()


class TrialDeps(TrialCase):
    """依存を載せた PDM の試しの束（#642。 判定側の試す commit の lock の Python の版〔3.12〕が祖先の Release〔3.10〕と違うとき）:
    venv の Python は束の依存の版で決め、 判定の venv の PDM の依存は祖先の束でなく束の deps/ から lock の hash で入れる。 照らし
    （頭の説明の (6)）のどれかが外れたら、 作るときも --check でも、 置かず・入れずに止まる。"""

    #: 3.12 の lock の依存（CPython の版に縛られた札・none・版に local の印のある物）
    DEPS = {"fastapi-1.0.0-py3-none-any.whl": b"fastapi",
            "numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.whl": b"numpy",
            "torch-2.10.0+cu128-cp312-cp312-manylinux_2_28_x86_64.whl": b"torch"}
    PY = "3 12 9"

    def deps_case(self, ia_python="3.12.20", guard=("cryptography==50.0.2",)):
        """PDM は依存を載せた試しの束（祖先の束 v2.0.0 は 3.10 の札と記録）・撮像側は Product Release の束（build.python は
        ia_python。 門番の lock は guard）。 1 つの試験で 1 度だけ流す（作り直すのは set_ia と fresh）。"""
        self.trial_case(ia="release", pdm="try")
        self.key = NEW["pdm_key"]
        self.set_ia(ia_python, guard)
        self.fresh()

    def set_ia(self, ia_python="3.12.20", guard=("cryptography==50.0.2",)):
        """撮像側の Product Release の束を、 build.python と門番の lock を替えて作り直す（versions.yaml の sha256 も）。"""
        wh = self.tmp / "wheelhouse"
        writable(self.ia_rel)
        self.ia_rel = ia_bundle(wh / NEW_PLACES["ia"] / "v1.0.0", _R_IA, tag="v1.0.0", version="1.0.0", python=ia_python,
                                guard=guard)
        rj = json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))
        rj["pdm"] = {"version": "2.0.0", "tag": "v2.0.0", "sha256sums_sha256": self.pdm_sums}
        (self.ia_rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        self.ia_sums = MV.check_sums(self.ia_rel)
        self.versions(ia=_R_IA, pdm=_R_PDM, ia_sums=self.ia_sums)

    def fresh(self, deps=None, tags="cp312-cp312-linux_x86_64"):
        """依存を載せた PDM の試しの束を作り直す（deps を渡せばその依存、 tags は試しの wheel の札）。"""
        self.anchors[self.key] = self.try_bundle(self.key, tags=tags, deps=self.DEPS if deps is None else deps)

    def test_a_try_gdm_with_deps_is_installed_from_its_deps(self):
        """venv を束の依存の版（3.12）で作り、 判定の venv は束の deps/ から lock の hash で依存を入れてから試しの PDM の wheel を
        入れる（祖先の束の wheelhouse から <PDM の配布物>[web] を入れない。 祖先の束の 3.10 の札の wheel では止めない）。"""
        self.deps_case()
        make, made = self.trial_runner()
        rc, out, err = self.trial(run=make, python=self.PY)
        self.assertEqual(rc, 0, out + err)
        name = self.name(self.key)
        self.assertIn(f"（PDM の試しの束 {name}（依存を載せた束。 commit の requirements-lock.txt） は Python 3.12 で組んだ物）", out)
        self.assertIn("依存は試しの束の deps/ から（commit の requirements-lock.txt の 3 個。 Python 3.12。 hash を lock と照らし"
                      "ました）。 祖先の Product Release の束", out)
        placed = self.placed(self.key)
        self.assertEqual(sorted(p.name for p in (placed / "deps").iterdir()), sorted(self.DEPS))
        ai = [c for c in installs([c for r in made for c in r.calls]) if c[0].endswith("/try/ai/bin/python")]
        first = ai[0]
        for flag in ("--isolated", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps"):
            self.assertIn(flag, first, first)
        self.assertEqual(first[first.index("--find-links") + 1], str(placed / "deps"))
        lockfile = self.tmp / ".venvs" / MV.TRY / "ai" / MV.TRY_DEPS_LOCKS[self.key]
        self.assertEqual(first[-1], str(lockfile))
        self.assertEqual(lockfile.read_text(encoding="utf-8"),
                         "".join(f"{MV.normalize(n.split('-')[0])}=={n.split('-')[1]} --hash=sha256:"
                                 f"{hashlib.sha256(d).hexdigest()}\n" for n, d in sorted(self.DEPS.items())))
        self.assertTrue(ai[1][-1].endswith(MV.TRY_LOCKS[self.key]))
        self.assertFalse([a for c in ai for a in c if a.startswith(f"{NEW['pdm_dist']}[web]")])
        self.assertNotIn(str(self.pdm_rel / "wheelhouse"), [a for c in ai for a in c])
        for n in MV.VENVS:
            self.assertEqual(self.mark(n)["python"], "3.12.9")
        self.assertEqual((self.mark("ai")[f"{self.key}_try"], self.mark("ai")[f"{self.key}_release"]), (name, "v2.0.0"))
        self.assertClonesUntouched()
        rc, out, err = self.trial("--check", try_from=False, python=self.PY)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/try/ai の確かめ: 合う", out)

    def test_deps_need_an_engine_of_the_same_python(self):
        """撮像側の束が束の依存の版でなければ、 置かず・入れずに止まる（2 つの venv は同じ Python で作る）。 版の違う Python も。"""
        self.deps_case(ia_python="3.10.20")
        self.stops_before_placing(f"撮像側の配布物 v1.0.0 は Python 3.10 で組んだ物で、 PDM の試しの束 {self.name(self.key)}"
                                  "（依存を載せた束。 commit の requirements-lock.txt） の Python 3.12 と違います", python=self.PY)
        self.set_ia()
        self.stops_before_placing("Python 3.12 で流してください（今は 3.10.20。 PDM の試しの束", python="3 10 20")

    def test_the_gate_lock_is_checked_against_the_deps(self):
        """撮像側の門番の lock が、 束の依存と同じ名前を違う版で固定していれば止まる（祖先の束でなく束の依存の版と照らす）。"""
        self.deps_case(guard=("cryptography==50.0.2", "torch==2.9.0"))
        self.stops_before_placing("torch==2.9.0 が PDM の配布物の 2.10.0+cu128 と違う", python=self.PY)

    def test_the_installed_deps_are_the_lock_versions(self):
        """入れた後の確かめ: 判定の venv の依存の版を、 束の lock の版と照らす（lock のままでなければ、 印を途中に戻して止まる）。"""
        self.deps_case()
        make, _ = self.trial_runner(have={"numpy": "2.2.5", "cryptography": "50.0.2"})
        rc, out, err = self.trial("--only", "ai", run=make, python=self.PY)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("配布物の numpy 2.2.6 が、 入っている版（2.2.5）と違います（lock のままでない）", out)
        self.assertIs(self.mark("ai")["complete"], False)

    def redo(self, change):
        """置く前の束の中身を change(束) で替え、 SHA256SUMS を書き直して錨を替える。"""
        b = self.src(self.key)
        writable(b)
        change(b)
        self.anchors[self.key] = sign(b)

    def test_the_deps_are_checked(self):
        """deps と依存の照らし: 形の版・deps の形と python・lock の写しの sha256 と形と組の数・deps/ の wheel と lock の 1 対 1・
        sha256・別の版の札・試しの wheel の札・deps の無い束の lock の写し。"""
        numpy = "numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.whl"
        lock = "requirements-lock.txt"
        cases = (
            (lambda r: r.update(schema_version=1), "schema_version が整数の 2 でありません（依存〔deps〕を載せた束の形の版）"),
            (lambda r: r.update(schema_version=True), "schema_version が整数の 2 でありません"),
            (lambda r: r.pop("deps"), "schema_version が整数の 1 でありません"),
            (lambda r: (r.pop("deps"), r.update(schema_version=1)), f"{lock} がありますが、 try.json に deps がありません"),
            (lambda r: r["deps"].update(extra="x"), "deps の形が違います"),
            (lambda r: r["deps"].update(lock="other.txt"), "deps の形が違います"),
            (lambda r: r["deps"].update(lock_sha256="X" * 64), "deps の形が違います"),
            (lambda r: r["deps"].update(wheels="3"), "deps の形が違います"),
            (lambda r: r["deps"].update(python=3.12), "deps の形が違います"),
            (lambda r: r.update(deps=[]), "deps の形が違います"),
            (lambda r: r["deps"].update(python="3.11"), "deps の python（3.11）が、 受ける版（3.12）でありません"),
            (lambda r: r["deps"].update(python="3.10"), "deps の python（3.10）が、 受ける版（3.12）でありません"),
            (lambda r: r["deps"].update(python="3.12.9"), "deps の python（3.12.9）が、 受ける版"),
            (lambda r: r["deps"].update(lock_sha256="0" * 64), f"の {lock} の sha256 が、 try.json の deps の lock_sha256 と違います"),
            (lambda r: r["deps"].update(wheels=4), f"の {lock} の組の数（3）が、 try.json の deps の wheels（4）と違います"),
        )
        self.deps_case()
        for change, words in cases:
            with self.subTest(words=words):
                self.fresh()
                self.edit(self.key, change)
                self.stops_before_placing(words, python=self.PY)

        def other(b, text):
            (b / lock).write_text(text, encoding="utf-8")
            rec = json.loads((b / "try.json").read_text(encoding="utf-8"))
            rec["deps"]["lock_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            (b / "try.json").write_text(json.dumps(rec), encoding="utf-8")

        files = (
            (lambda b: (b / "deps" / "extra-1.0-py3-none-any.whl").write_bytes(b"x"),
             f"deps/ が、 {lock} の組の wheel と 1 対 1 でありません"),
            (lambda b: (b / "deps" / numpy).unlink(), f"deps/ が、 {lock} の組の wheel と 1 対 1 でありません"),
            (lambda b: (b / "deps" / numpy).write_bytes(b"changed"), f"deps/{numpy} の sha256 が、 {lock} の hash と違います"),
            (lambda b: (b / lock).unlink(), f"の SHA256SUMS に {lock} が載っていません"),
            (lambda b: other(b, deps_lock_text(self.DEPS, head="--trusted-host example.invalid")),
             f"{lock} の 5 行目が、 lock の道具の書く形でありません"),
            (lambda b: other(b, deps_lock_text(self.DEPS).replace("numpy==2.2.6", "numpy==2.2.7")),
             f"の名前と版が、 wheel の名前と違います: {numpy}"),
        )
        for change, words in files:
            with self.subTest(words=words):
                self.fresh()
                self.redo(change)
                self.stops_before_placing(words, python=self.PY)
        for deps, tags, words in (
                ({**self.DEPS, "pillow-12.3.0-cp310-cp310-manylinux_2_28_x86_64.whl": b"p"}, "cp312-cp312-linux_x86_64",
                 "deps/ に、 Python 3.12 でない wheel があります: pillow-12.3.0-cp310-cp310-manylinux_2_28_x86_64.whl"),
                (self.DEPS, "cp310-cp310-linux_x86_64", "の deps の python（3.12）の cpXY-cpXY でありません"),
                (self.DEPS, "py3-none-any", "の deps の python（3.12）の cpXY-cpXY でありません")):
            with self.subTest(words=words):
                self.fresh(deps, tags)
                self.stops_before_placing(words, python=self.PY)

    def test_deps_only_on_a_gdm_bundle(self):
        """依存を載せるのは PDM の試しの束だけ（撮像側の試しの束の deps は、 置かず・入れずに止まる）。"""
        self.trial_case()
        ia = NEW["ia_key"]
        self.anchors[ia] = self.try_bundle(ia, deps=self.DEPS)
        self.stops_before_placing("try.json に deps があります（依存を載せるのは PDM の試しの束だけ）")


class ReleaseCase(TrialCase):
    """組の venv を配布物から入れる（--release。 #520）の試験の土台: 試しの土台の 2 つの Product Release の束の release.json に
    本体の wheel とその sha256 を足し、 versions.yaml に両 Core の tag・commit・sha256sums_sha256・wheel_sha256 を書く（据え付けの
    道具が読む形）。 案件のフォルダの Core の clone は在る（移る間）が、 --release は git を流さない。"""

    def release_case(self, py=None):
        self.trial_case(ia="release", pdm="release", py=py)
        self.sels = {}
        for key, rel in ((NEW["ia_key"], self.ia_rel), (NEW["pdm_key"], self.pdm_rel)):
            rj = json.loads((rel / "release.json").read_text(encoding="utf-8"))
            wheel = next((rel / "wheelhouse").glob(f"{MV.DISTS[key].replace('-', '_')}-*.whl"))
            rj.update(wheel=wheel.name, wheel_sha256=hashlib.sha256(wheel.read_bytes()).hexdigest())
            (rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")       # release.json は SHA256SUMS に載らない
            self.sels[key] = {"tag": rj["tag"], "commit": rj["commit"], "sha256sums_sha256": anchor_of(rel),
                              "wheel_sha256": rj["wheel_sha256"]}
        self.release_versions()

    def release_versions(self, change=None):
        """versions.yaml（形の版 3。 change(値) で替える。 None の値は書かない）。"""
        sels = copy.deepcopy(self.sels)
        if change:
            change(sels)
        text = "schema_version: 3\n"
        for key in _KEYS:
            text += f"{key}:\n  repository: MirumeAI/{MV.CORES[key]}\n" + "".join(
                f"  {f}: {v}\n" for f, v in sels[key].items() if v is not None)
        self.write("repo/versions.yaml", text)

    def grouped(self, *args, run=None, python=None):
        return self.main("--python", self.trial_python(python), "--release", *args, run=run or self.trial_runner()[0])

    def mark(self, name):
        return json.loads((self.tmp / ".venvs" / name / MV.MARK).read_text(encoding="utf-8"))

    def worktree_group(self, *names):
        """作業ツリーから editable で入れた今の組の venv（印は完了。 --release の前の形）を置く。"""
        for name in names:
            venv = self.tmp / ".venvs" / name
            fake_venv_python(venv)
            MV.write_mark(venv, {"tool": "dev/make_venvs.py", "schema": MV.SCHEMA, "python": "3.10.20", NEW["ia_key"]: _R_IA,
                                 "product": str(self.repo), "product_name": self.dist, "venv": name}, complete=True)

    def stops_before_making(self, words, *args):
        """作るときも --check でも、 words を言って、 何も作らず変えずに（命令を 1 つも流さずに）止まる。"""
        for extra in ((), ("--check",)):
            before = self.snapshot()
            make, made = self.trial_runner()
            rc, out, err = self.grouped(*args, *extra, run=make)
            self.assertEqual(rc, 1, out + err)
            self.assertIn(words, err)
            self.assertEqual(self.snapshot(), before)
            self.assertEqual([c for r in made for c in r.calls], [])


class ReleaseGroup(ReleaseCase):
    """組の venv を versions.yaml の Release の版の配布物から入れる（--release。 #520）: 束を versions.yaml の値と照らしてから
    Core を editable でなく入れ、 印に入れた束の版と sha256 を書く。 Core の clone と .venvs/src/ を読まず・作らず・消さない。"""

    def test_the_group_from_releases_made_with_312(self):
        """3.12 で組んだ Product Release の束の組（#632）: 束の記録の版の Python で入れ、 印の python はその版。 版の違う Python
        では、 何も作らず変えずに止まる。"""
        self.release_case(py=(3, 12))
        self.trial_python("3 10 20")             # 版の違う偽の Python を先に置き、 止めた後の比べに偽の Python の中身を入れない
        before = self.snapshot()
        make, made = self.trial_runner()
        rc, out, err = self.grouped(run=make, python="3 10 20")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("Python 3.12 で流してください（今は 3.10.20。 PDM の配布物 v2.0.0 は Python 3.12 で組んだ物）", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([c for r in made for c in r.calls], [])
        make, made = self.trial_runner()
        rc, out, err = self.grouped(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual({self.mark(n)["python"] for n in MV.VENVS}, {"3.12.9"})
        self.assertEqual({c[0] for r in made for c in r.calls if c[1:4] == ["-I", "-m", "venv"]}, {self.trial_python()})

    def test_a_group_venv_made_from_a_linked_python_is_made_again(self):
        """配布物から入れた組（--release）も、 リンクの Python から作った印のある venv は作り直しが要る物（#652）: --check は
        理由を出して合わないと言い、 --rebuild を付けなければ止まり、 --rebuild はその venv だけを作り直す（本体から作る）。"""
        self.release_case(py=(3, 12))
        self.assertEqual(self.grouped()[0], 0)
        py = self.trial_python()
        link = self.linked_python(py)
        ai = self.tmp / ".venvs" / "ai"
        self.made_from(ai, link)
        for extra in (("--check",), ()):
            with self.subTest(extra=extra):
                make, made = self.trial_runner()
                rc, out, err = self.grouped(*extra, run=make)
                self.assertEqual(rc, 1, out + err)
                self.says_home(out, ".venvs/ai", link, py)
                self.assertIn(".venvs/web: 今の計画と同じ", out)
                self.assertEqual(self.venv_calls(made), [])
                self.assertTrue((ai / MV.MARK).is_file())
        make, made = self.trial_runner()
        rc, out, err = self.main("--python", link, "--release", "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/ai を消しました", out)
        self.assertEqual(self.venv_calls(made), [(py, str(ai))])
        self.assertEqual(self.grouped("--check")[0], 0)

    def test_makes_the_group_from_the_releases(self):
        self.release_case()
        make, made = self.trial_runner()
        rc, out, err = self.grouped(run=make)
        self.assertEqual(rc, 0, out + err)
        versions = {NEW["ia_key"]: "1.0.0", NEW["pdm_key"]: "2.0.0"}
        for name in MV.VENVS:
            mark = self.mark(name)
            self.assertIs(mark["complete"], True)
            self.assertEqual(mark["install"], "release")
            self.assertNotIn("place", mark)
            for key in (_KEYS if name == "ai" else (NEW["ia_key"],)):
                sel = self.sels[key]
                self.assertEqual((mark[key], mark[f"{key}_release"], mark[f"{key}_version"], mark[f"{key}_sums"],
                                  mark[f"{key}_wheel_sha256"]),
                                 (sel["commit"], sel["tag"], versions[key], sel["sha256sums_sha256"], sel["wheel_sha256"]))
        self.assertNotIn(NEW["pdm_key"], self.mark("web"))
        calls = [c for r in made for c in r.calls]
        self.assertEqual(made[-1].log.parent, self.tmp / ".cache" / "make_venvs")
        inst = installs(calls)
        self.assertEqual([c[-1] for c in inst if "-e" in c], [str(self.repo)] * 2)           # editable は製品のパッケージだけ
        self.assertEqual([a for c in inst for a in c[c.index("install") + 1:] if core_named(a)], [f"{NEW['pdm_dist']}[web]==2.0.0"])
        for lock in ("requirements-web.lock", "requirements-guard.lock"):          # 撮像側は束の lock を撮像側自身の行ごと hash で
            c = next(c for c in inst if c[-1] == str(self.ia_rel / lock))
            for flag in ("--require-hashes", "--no-deps"):
                self.assertIn(flag, c, c)
        for c in inst:
            if "-e" not in c:
                for flag in ("--isolated", "--no-index", "--only-binary=:all:"):
                    self.assertIn(flag, c, c)
        self.assertClonesUntouched()
        self.assertFalse((self.tmp / ".venvs" / MV.TRY).exists() or (self.tmp / "wheelhouse" / "try").exists())
        n = len(made)
        rc, out, err = self.grouped(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(installs([c for r in made[n:] for c in r.calls]), [])           # 2 度目は入れない
        rc, out, err = self.grouped("--check")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/ai の確かめ: 合う", out)

    def test_the_lines_are_read_as_the_launch_base_reads_them(self):
        """versions.yaml の行が撮像側の Core の起動の土台の形（LAUNCH_LINE）でなければ、 作るときも --check でも、 何も作らずに
        止まる（MirumeAI/.github#538）。 どれも strict の読み方は受け、 引用符と空白を外した値は束と合う（この照らしが無ければ
        組を作り、 起動の土台が起こす前に断る）形。"""
        self.release_case()
        ia, pdm = NEW["ia_key"], NEW["pdm_key"]
        for label, change in (("二重の引用符", lambda s: s[ia].update(sha256sums_sha256=f'"{s[ia]["sha256sums_sha256"]}"')),
                              ("一重の引用符と注釈",
                               lambda s: s[pdm].update(wheel_sha256=f"'{s[pdm]['wheel_sha256']}'  # 本体の wheel")),
                              ("引用符の tag", lambda s: s[ia].update(tag=f'"{s[ia]["tag"]}"')),
                              ("`:` の後の 2 つの空白", lambda s: s[pdm].update(commit=" " + s[pdm]["commit"])),
                              ("行の終わりの空白", lambda s: s[ia].update(wheel_sha256=s[ia]["wheel_sha256"] + " "))):
            with self.subTest(label=label):
                self.release_versions(change)
                with self.assertRaisesRegex(MV.Stop, "撮像側の Core の起動の土台が読めない形"):
                    MV.release_pins(self.repo)
                self.stops_before_making("撮像側の Core の起動の土台が読めない形")
        # 今の形（字のままの値・注釈・空の行・字下げした注釈）は受ける
        self.release_versions()
        path = self.repo / "versions.yaml"
        text = path.read_text(encoding="utf-8")
        path.write_text("# 版の選び\n\n" + text.replace("  tag: ", "  # 注釈\n  tag: ", 1).replace("\n", "  # 注釈\n", 1),
                        encoding="utf-8")
        self.assertEqual(MV.release_pins(self.repo), self.sels)

    def test_the_releases_are_checked(self):
        """versions.yaml の値・束・本体の wheel・組合せを 1 つずつ外すと、 作るときも --check でも、 何も作らずに止まる。"""
        self.release_case()
        ia, pdm = NEW["ia_key"], NEW["pdm_key"]
        for change, words in ((lambda s: s[ia].update(sha256sums_sha256=None), "64 桁の sha256sums_sha256 がありません"),
                              (lambda s: s[pdm].update(wheel_sha256=None), "64 桁の wheel_sha256 がありません"),
                              (lambda s: s[pdm].update(tag="null"), "Product Release の tag（vX.Y.Z）と 40 桁の commit"),
                              (lambda s: s[ia].update(tag="v9.9.9"), "Product Release の束（v9.9.9"),
                              (lambda s: s[ia].update(commit="5" * 40), "release.json の tag・commit"),
                              (lambda s: s[pdm].update(sha256sums_sha256="0" * 64), "versions.yaml の sha256sums_sha256"),
                              (lambda s: s[ia].update(wheel_sha256="0" * 64), "versions.yaml の wheel_sha256")):
            with self.subTest(words=words):
                self.release_versions(change)
                self.stops_before_making(words)
        self.release_versions()

        def rewrite(rel, change):
            rj = json.loads((rel / "release.json").read_text(encoding="utf-8"))
            change(rj)
            (rel / "release.json").write_text(json.dumps(rj), encoding="utf-8")
        for rel, change, words in ((self.ia_rel, lambda r: r.update(wheel_sha256="0" * 64), "versions.yaml の wheel_sha256"),
                                   (self.pdm_rel, lambda r: r.update(wheel="fastapi-1.0.0-py3-none-any.whl"), "本体の wheel が、"),
                                   (self.ia_rel, lambda r: r["pdm"].update(sha256sums_sha256="0" * 64),
                                    "release.json の pdm の節が選ぶ束")):
            with self.subTest(words=words):
                text = (rel / "release.json").read_bytes()
                rewrite(rel, change)
                self.stops_before_making(words)
                (rel / "release.json").write_bytes(text)
        whl = next((self.pdm_rel / "wheelhouse").glob("fastapi-*"))
        whl.write_bytes(b"x")
        self.stops_before_making("sha256 が SHA256SUMS と違います")
        whl.write_bytes(b"d")
        twin = self.tmp / "wheelhouse" / "pdm" / "v2.0.0"
        shutil.copytree(self.pdm_rel, twin)
        self.stops_before_making("両方に在ります")
        shutil.rmtree(twin)
        wheel = self.ia_rel / "wheelhouse" / json.loads((self.ia_rel / "release.json").read_text(encoding="utf-8"))["wheel"]
        wheel.write_bytes(b"other wheel")                              # SHA256SUMS ごと替えた束（本体の wheel だけが違う）
        new_sums = write_sums(self.ia_rel)
        self.release_versions(lambda s: s[ia].update(sha256sums_sha256=new_sums))
        self.stops_before_making("versions.yaml の wheel_sha256")
        wheel.write_bytes(b"wheel")
        write_sums(self.ia_rel)
        self.release_versions()
        rc, out, err = self.grouped("--check")
        self.assertEqual(rc, 0, out + err)

    def test_the_group_of_worktrees_says_how_to_move(self):
        """作業ツリーから入れた今の組は、 --rebuild が無ければ移り方を言って何も変えずに止まり（--check も知らせて 1）、 人が
        承知した後の --release --rebuild で作り直す。 .venvs/src/ と Core の clone は読まず・消さない。"""
        self.release_case()
        self.worktree_group(*MV.VENVS)
        src = self.tmp / ".venvs" / "src" / f"{NEW['ia_clone']}-{_R_IA[:12]}"
        src.mkdir(parents=True)
        (src / "keep.txt").write_text("x\n", encoding="utf-8")
        (src / ".venv").symlink_to("../../web")
        before = self.snapshot()
        rc, out, err = self.grouped()
        self.assertEqual(rc, 1, out + err)
        for words in ("配布物から入れる形に移っていません", "「移る順」の 4", "先に人に聞く", "--release --rebuild",
                      "人が名指しして承認した物だけを消す"):
            self.assertIn(words, err)
        self.assertEqual(self.snapshot(), before)
        rc, out, err = self.grouped("--check")
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/web: Core を .venvs/src/ の作業ツリーから入れた今の組", out)
        self.assertIn("--release --rebuild", out)
        self.assertEqual(self.snapshot(), before)
        rc, out, err = self.grouped("--rebuild")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([self.mark(n)["install"] for n in MV.VENVS], ["release", "release"])
        after = self.snapshot()
        self.assertEqual({k: v for k, v in after.items() if k.startswith(".venvs/src/")},
                         {k: v for k, v in before.items() if k.startswith(".venvs/src/")})
        self.assertFalse([c for c in self.git_calls for clone in self.clones if c == clone or clone in c.parents])

    def test_a_moved_group_is_not_turned_back(self):
        """配布物から入れた組は、 --release を付けずに流すと（--rebuild でも --check でも）、 Core の clone を読む前に止まる。"""
        self.release_case()
        self.assertEqual(self.grouped()[0], 0)
        before = self.snapshot()
        for extra in ((), ("--rebuild",), ("--check",), ("--only", "ai")):
            with self.subTest(extra=extra):
                rc, out, err = self.main("--python", self.fake_python(), *extra)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("Core を配布物から入れた組です（--release で作った）", err)
                self.assertEqual(self.snapshot(), before)
        self.assertClonesUntouched()

    def test_both_venvs_of_the_group_have_one_form(self):
        """--only で片方だけを流すとき、 もう片方が作業ツリーから入れた組なら、 何も作らずに止まる。"""
        self.release_case()
        self.worktree_group("ai")
        self.stops_before_making("組の 2 つの venv の Core の入れ方が食い違います", "--only", "web")
        shutil.rmtree(self.tmp / ".venvs" / "ai")
        rc, out, err = self.grouped("--only", "web")
        self.assertEqual(rc, 0, out + err)
        self.assertFalse((self.tmp / ".venvs" / "ai").exists())

    def test_versions_dev_yaml_is_not_read(self):
        """--release は versions.dev.yaml を読まず（組は Release の版だけ）、 在れば起動の土台が断ることを知らせる。"""
        self.release_case()
        self.write("repo/versions.dev.yaml", f"schema_version: 1\n{NEW['ia_key']}: {_T_IA}\n{NEW['pdm_key']}: {_T_PDM}\n")
        rc, out, err = self.grouped()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("--release は読みません", out)
        self.assertIn("この木から組を起こすと、 選んだ Core の照らしで断ります", out)
        self.assertEqual((self.mark("ai")[NEW["ia_key"]], self.mark("ai")[NEW["pdm_key"]]), (_R_IA, _R_PDM))

    def test_it_rechecks_right_before_making(self):
        """各 venv を作る直前に束を全部照らし直す: Web の venv を作った後に PDM の束が替わったら、 判定の venv を作らずに止まる。"""
        self.release_case()
        rel = self.pdm_rel

        class Tamper(FakeTryRun):
            def __call__(self, cmd, cwd=None, capture=False):
                if [str(c) for c in cmd[1:4]] == ["-I", "-m", "venv"] and str(cmd[-1]).endswith("/.venvs/web"):
                    next((rel / "wheelhouse").glob("fastapi-*")).write_bytes(b"x")
                return super().__call__(cmd, cwd, capture)
        rc, out, err = self.grouped(run=self.trial_runner(cls=Tamper)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("SHA256SUMS と違います", err)
        self.assertTrue((self.tmp / ".venvs" / "web").exists())
        self.assertFalse((self.tmp / ".venvs" / "ai").exists())

    def test_the_installed_cores_are_checked(self):
        """入れた後に、 Core の記録の版が束と違う・editable のときは、 印を途中に戻して止まる。"""
        self.release_case()
        for change, words in ((lambda o: {**o, "version": "9.9.9"}, "使う束の版（1.0.0）と違います"),
                              (lambda o: {**o, "direct_url": {"url": "file:///x", "dir_info": {"editable": True}}},
                               "editable か dir")):
            with self.subTest(words=words):
                shutil.rmtree(self.tmp / ".venvs" / "web", ignore_errors=True)
                make, _ = self.trial_runner(core_record=lambda py, dist, out: change(out) if dist == NEW["ia_dist"] else None)
                rc, out, err = self.grouped("--only", "web", run=make)
                self.assertEqual(rc, 1, out + err)
                self.assertIn(words, out)
                self.assertIn("途中に戻しました", err)
                self.assertEqual((self.mark("web")["complete"], self.mark("web")["install"]), (False, "release"))

    def test_a_stale_engine_registration_is_found_and_reinstalled(self):
        """#803 の再現: 組を --release で作った後に、 製品のパッケージの根の pyproject.toml に撮像側の差し込みの群（製品の画面と
        API）への登録を足した。 --release --check は、 venv の記録（venv の記録と clone の src/ の .egg-info の両方）に撮像側の群の
        登録が無いことを見つけて合わないと言い（終了コード 1。 入れ直さない）、 --release は venv を作り直さずに製品のパッケージ
        だけを 2 つの venv で入れ直す。 入れ直した後も src/ の .egg-info の登録が古いままなら、 確かめが落ちて印を途中に戻す
        （撮像側は、 名指しした配布物の editable の記録と .egg-info の登録が食い違うと止まる）。"""
        self.release_case()
        self.assertEqual(self.grouped()[0], 0)
        self.write("repo/pyproject.toml", PLAIN_PYPROJECT + f'\n[project.entry-points."{_ENGINE_WEB}"]\nsample_ui = "plain_case.web:extend"\n')
        repo = str(self.repo)
        want = {_ENGINE_WEB: [["sample_ui", "plain_case.web:extend"]]}

        def records(venv_py, calls):
            again = any(c[0] == venv_py and c[-1] == repo for c in installs(calls))
            return None if again else [["0.1.0", {}], ["0.1.0", {}]]          # venv の記録と src の .egg-info（登録を足す前）

        make, made = self.trial_runner(records=records)
        rc, out, err = self.grouped("--check", run=make)
        self.assertEqual(rc, 1, out + err)
        for name in MV.VENVS:
            self.assertIn(f".venvs/{name} の確かめ: 合わない", out)
        self.assertIn(f"群 {_ENGINE_WEB}", out)
        self.assertEqual(installs([c for r in made for c in r.calls]), [])
        make, made = self.trial_runner(records=records)
        rc, out, err = self.grouped(run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("製品のパッケージを入れ直します", out)
        inst = installs([c for r in made for c in r.calls])
        self.assertEqual(sorted(c[0] for c in inst), sorted(str(self.tmp / ".venvs" / n / "bin" / "python") for n in MV.VENVS))
        for c in inst:
            self.assertEqual(c[-3:], ["--no-deps", "-e", repo])
        self.assertFalse(any(c[1:4] == ["-I", "-m", "venv"] for r in made for c in r.calls))     # venv は作り直さない
        self.assertEqual(self.grouped("--check")[0], 0)
        # 入れ直しても src/ の .egg-info の登録が古いまま（venv の記録だけ新しい）なら、 確かめが落ちる
        self.write("repo/pyproject.toml", PLAIN_PYPROJECT + f'\n[project.entry-points."{_ENGINE_WEB}"]\nsample_ui = "plain_case.web:extend2"\n')
        new = {_ENGINE_WEB: [["sample_ui", "plain_case.web:extend2"]]}

        def egg_stays(venv_py, calls):
            again = any(c[0] == venv_py and c[-1] == repo for c in installs(calls))
            return [["0.1.0", new if again else want], ["0.1.0", want]]

        make, made = self.trial_runner(records=egg_stays)
        rc, out, err = self.grouped(run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("製品のパッケージを入れ直します", out)
        self.assertIn(f"群 {_ENGINE_WEB}", out)
        self.assertIn("途中に戻しました", err)

    def test_the_arguments_are_checked(self):
        self.release_case()
        rc, out, err = self.grouped("--try")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("--release（組の venv）と --try（試しの venv）は一緒に使えません", err)
        self.write("repo/versions.yaml", "schema_version: 4\ncore_set: machine_vision\n")
        rc, out, err = self.grouped()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("--release は外観検査の組の venv だけに使えます", err)
        self.assertFalse((self.tmp / ".venvs").exists() or (self.tmp / ".cache").exists())


# ---------------------------------------------------------------- 撮像側の差し込みの群（MirumeAI/.github#803）

class EngineGroups(Tmp):
    """製品のパッケージが撮像側の差し込みの群（頭 mirumeai_gdm_inspection_engine.。 撮像側の公開の面の「差し込みの群」）に登録した
    物も、 判定側の群と同じに宣言として読み、 venv の記録と照らす（#803）。 群の名前は表で持たず、 頭と名前の形で照らす。 頭は
    `.` まで含めた字で区別する（撮像側の頭は `.` を外した判定側の頭で始まる）。"""

    def test_the_heads(self):
        self.assertEqual(MV.ENGINE_PARTS_GROUP, _ENGINE_HEAD)
        self.assertEqual(MV.PARTS_HEADS, (NEW["head"], _ENGINE_HEAD))

    def test_engine_groups_are_declared(self):
        """撮像側の群の登録も、 群ごとに名前と入口の組の並びで読む（群の名前は表で持たないので、 見本に無い名前の群も読む）。
        形の違う撮像側の群は、 判定側の群と同じに止める。"""
        self.product()
        self.write("repo/pyproject.toml", ENGINE_PYPROJECT)
        self.assertEqual(MV.read_declaration(self.repo)["parts"], ENGINE_PARTS)
        extra = f'\n[project.entry-points."{_ENGINE_HEAD}new_kind"]\nsample_x = "fake_case.x:y"\n'
        self.write("repo/pyproject.toml", ENGINE_PYPROJECT + extra)
        self.assertEqual(MV.read_declaration(self.repo)["parts"],
                         {**ENGINE_PARTS, f"{_ENGINE_HEAD}new_kind": [["sample_x", "fake_case.x:y"]]})
        for label, text in (("群が空", f'\n[project.entry-points."{_ENGINE_HEAD}empty"]\n'),
                            ("群の名前が空", f'\n[project.entry-points."{_ENGINE_HEAD}"]\na = "b"\n'),
                            ("群の名前が _ で始まる", f'\n[project.entry-points."{_ENGINE_HEAD}_x"]\na = "b"\n'),
                            ("入口が文字列でない", f'\n[project.entry-points."{_ENGINE_HEAD}x"]\na = 1\n')):
            with self.subTest(label):
                self.write("repo/pyproject.toml", PARTS_PYPROJECT + text)
                with self.assertRaisesRegex(MV.Stop, re.escape(_ENGINE_HEAD) + ".*の形が違います"):
                    MV.read_declaration(self.repo)

    def test_the_heads_are_told_apart_by_the_dot(self):
        """撮像側の群を判定側の群と取り違えない（判定側の頭の `.` を外して照らすと、 撮像側の群が判定側の群の形の誤りで止まる）。
        `.` の無い似た名前の群は、 どちらの群としても読まない（撮像側の頭の `.` を外して照らすと読んでしまう）。"""
        self.product()
        for group in ("mirumeai_gdm_inspection_enginex.y", "mirumeai_gdm_inspection_engine_x.y", "mirumeai_gdm_inspection_engine",
                      "mirumeai_gdm_inspectionx.y", "mirumeai_gdm_inspection"):
            with self.subTest(group=group):
                self.write("repo/pyproject.toml", ENGINE_PYPROJECT + f'\n[project.entry-points."{group}"]\na = "b:c"\n')
                self.assertEqual(MV.read_declaration(self.repo)["parts"], ENGINE_PARTS)
        self.assertEqual({g: MV.parts_head(g) for g in (_CHECKS, _ENGINE_WEB, "mirumeai_gdm_inspection_enginex.y",
                                                        "mirumeai_gdm_inspectionx.y", "other.group")},
                         {_CHECKS: NEW["head"], _ENGINE_WEB: _ENGINE_HEAD, "mirumeai_gdm_inspection_enginex.y": None,
                          "mirumeai_gdm_inspectionx.y": None, "other.group": None})

    def test_the_records_read_both_heads(self):
        """記録の照らしの命令に、 判定側と撮像側の頭（と、 古いと見るための前の頭）を渡す。 撮像側の群の登録が無い・違う・宣言に
        無い撮像側の群の登録は、 入れ直せば直る古い登録と見る。"""
        self.product()
        self.write("repo/pyproject.toml", ENGINE_PYPROJECT)
        calls = []

        def problem(found):
            return MV.product_problem(Path("py"), self.repo, lambda cmd, capture=False: calls.append(cmd) or json.dumps(found))

        self.assertIsNone(problem([["0.1.0", ENGINE_PARTS], ["0.1.0", ENGINE_PARTS]]))
        self.assertEqual(calls[0][4:], [self.dist, NEW["head"], _ENGINE_HEAD, FORMER["head"]])
        without = {g: v for g, v in ENGINE_PARTS.items() if g != _ENGINE_WEB}
        for found in ([["0.1.0", PARTS]],                                                  # 撮像側の群の登録を足す前に入れた
                      [["0.1.0", ENGINE_PARTS], ["0.1.0", without]],                       # src の .egg-info だけ古い
                      [["0.1.0", {**ENGINE_PARTS, _ENGINE_WEB: [["sample_ui", "fake_case.web:old"]]}]],   # 入口が違う
                      [["0.1.0", {**ENGINE_PARTS, f"{_ENGINE_HEAD}gone": [["a", "b:c"]]}]]):  # 宣言に無い群の登録
            with self.subTest(found=found):
                got = problem(found)
                self.assertEqual(got[1], True)
                self.assertIn(_ENGINE_HEAD, got[0])
                self.assertNotIn(_CHECKS, got[0])

    def test_engine_records_read_the_real_metadata(self):
        """記録の照らし（`_RECORDS`）を、 偽の記録に本物の Python で流す: venv の記録（dist-info）と clone の src/ の記録（egg-info）
        の撮像側の群の登録も読み、 どちらかが宣言と違えば古いと見る。 `.` の無い似た名前の群の登録は見ない。"""
        site, repo = self.tmp / "site", self.tmp / "product"
        (repo / "src" / "mirumeai_test_product").mkdir(parents=True)
        (repo / "pyproject.toml").write_text(ENGINE_PYPROJECT.replace('"fake-case"', '"mirumeai-test-product"'), encoding="utf-8")
        (repo / "src" / "mirumeai_test_product" / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        judge = (f"[{_CHECKS}]\ncheck_a = fake_case.parts.checks\n\n[{_METHODS}]\nmethod_a = fake_case.parts.methods:A\n"
                 "method_b = fake_case.parts.methods:B\n")
        engine = f"\n[{_ENGINE_WEB}]\nsample_ui = fake_case.web:extend\n\n[{_ENGINE_CAMERAS}]\nsample_cam = fake_case.cam\n"

        def record(dirname, entry_points):
            d = site / dirname
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
            meta = "METADATA" if dirname.endswith(".dist-info") else "PKG-INFO"
            (d / meta).write_text("Metadata-Version: 2.1\nName: mirumeai-test-product\nVersion: 0.1.0\n", encoding="utf-8")
            (d / "entry_points.txt").write_text(entry_points, encoding="utf-8")

        def run(cmd, capture=False):
            env = dict(os.environ, PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
            return subprocess.run([sys.executable, "-B"] + [str(c) for c in cmd[1:] if c != "-I"], env=env,
                                  capture_output=True, text=True, check=True).stdout

        record("mirumeai_test_product-0.1.0.dist-info", judge + engine)
        record("mirumeai_test_product.egg-info", judge + engine)
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))
        record("mirumeai_test_product.egg-info", judge)                                  # src の .egg-info だけ古い
        got = MV.product_problem(Path("py"), repo, run)
        self.assertEqual(got[1], True)
        self.assertIn(_ENGINE_WEB, got[0])
        self.assertNotIn(_CHECKS, got[0])
        record("mirumeai_test_product.egg-info", judge + engine)
        record("mirumeai_test_product-0.1.0.dist-info", judge)                           # venv の記録だけ古い
        self.assertIn(_ENGINE_CAMERAS, MV.product_problem(Path("py"), repo, run)[0])
        record("mirumeai_test_product-0.1.0.dist-info", judge + engine + f"\n[{_ENGINE_HEAD}gone]\na = b:c\n")
        self.assertIn(f"{_ENGINE_HEAD}gone", MV.product_problem(Path("py"), repo, run)[0])     # 宣言に無い撮像側の群の登録
        record("mirumeai_test_product-0.1.0.dist-info",
               judge + engine + "\n[mirumeai_gdm_inspection_enginex.y]\na = b:c\n\n[mirumeai_gdm_inspection_engine]\na = b:c\n")
        self.assertIsNone(MV.product_problem(Path("py"), repo, run))                     # `.` の無い似た名前の群は見ない


class GroupTrees(CaseTmp):
    """組の venv の Core の作業ツリー（移る間。 決定 6-A・#438）: この道具は .venvs/src/ に作業ツリーを新しく作らず、 今ある
    作業ツリーでの入れ直しは通す。 commit の違う作業ツリーの案内は、 外す前の確かめを言う。"""

    def test_a_missing_tree_is_not_made(self):
        self.case(trees=False)
        py = self.fake_python()
        for extra in ((), ("--rebuild",), ("--only", "ai")):
            with self.subTest(extra=extra):
                make, made = self.runner()
                rc, out, err = self.main("--python", py, *extra, run=make)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("作業ツリーを新しく作りません", err)
                self.assertEqual(self.worktrees(), [1, 1])
                self.assertFalse((self.tmp / ".venvs").exists())
                self.assertEqual(installs([c for r in made for c in r.calls]), [])
        rc, out, err = self.main("--python", py, "--check")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("Core の作業ツリーがありません", out)
        self.tree(NEW["ia_clone"], self.ia_commit)                               # Web の venv は撮像側の作業ツリーだけを読む
        rc, out, err = self.main("--python", py, "--only", "web")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.worktrees(), [2, 1])

    def test_a_tree_of_another_commit_says_how_to_remove_it(self):
        ia, _ = self.case()
        newer = self.advance(NEW["ia_clone"])
        tree = self.tmp / ".venvs" / "src" / f"{NEW['ia_clone']}-{ia[:12]}"
        git("checkout", "-q", "--detach", newer, cwd=tree)
        rc, out, err = self.main("--python", self.fake_python(), "--only", "web")
        self.assertEqual(rc, 1, out + err)
        for words in ("作業ツリーの commit が開発の版と違います", f"git -C {tree} status --porcelain --ignored --untracked-files=normal",
                      "`--force` を付けずに", "この道具は作業ツリーを作り直しません"):
            self.assertIn(words, err)
        self.assertEqual(self.worktrees(), [2, 2])


class FormerNamesMain(CaseTmp):
    """入口（main）で、 段 6 で外した前の名前を受けないこと（MirumeAI/.github#281）。 前の鍵・前の形の versions.yaml・前の
    名前の lock と配布物は何も作る前に止まり、 前の名前の clone は読まず、 前の印の venv は作り直しが要ると知らせる。"""

    def test_former_keys_stop_before_anything(self):
        self.case()
        path = self.repo / "versions.yaml"
        text = path.read_text(encoding="utf-8")
        self.write("repo/versions.dev.yaml", f"schema_version: 1\n{FORMER['pdm_key']}: {self.pdm_commit}\n")
        self.stops("versions.dev.yaml の pdm は前の鍵なので読みません")
        (self.repo / "versions.dev.yaml").unlink()
        path.write_text(text.replace("schema_version: 3", "schema_version: 2")
                        .replace("\ngdm_inspection_engine:\n", "\nimage_acquisition_pdm:\n")
                        .replace("\ngdm_inspection:\n", "\npdm:\n"), encoding="utf-8")
        self.stops("versions.yaml の schema_version が 3 ではありません", "--only", "web")
        path.write_text(text + "pdm:\n  tag: v2\n", encoding="utf-8")
        self.stops("versions.yaml に、 前の Core の鍵（pdm）があります", "--only", "web")

    def test_clones_of_the_former_names_are_not_read(self):
        """案件のフォルダの clone は今の名前だけを読む。 前の名前の clone が隣に在っても見ない（作業ツリーは今の名前の clone から
        作る。 前の名前の clone には触らない）。"""
        ia, pdm = self.case()
        for name in (FORMER["ia_clone"], FORMER["pdm_clone"]):
            clone, _commits = self.clone(name)
        make, _made = self.runner()
        rc, out, err = self.main("--python", self.fake_python(), run=make)
        self.assertEqual(rc, 0, out + err)
        trees = self.tmp / ".venvs" / "src"
        self.assertEqual(sorted(p.name for p in trees.iterdir()),
                         sorted([f"{NEW['ia_clone']}-{ia[:12]}", f"{NEW['pdm_clone']}-{pdm[:12]}"]))
        for name in (FORMER["ia_clone"], FORMER["pdm_clone"]):
            self.assertEqual(git("worktree", "list", "--porcelain", cwd=self.tmp / name).count("worktree "), 1)

    def test_only_a_former_clone_is_not_enough(self):
        """今の名前の clone が無ければ、 前の名前の clone が在っても、 無いと言って止まる（前の名前の clone を代わりに読まない）。"""
        self.case(trees=False)
        (self.tmp / NEW["pdm_clone"]).rename(self.tmp / FORMER["pdm_clone"])
        for extra in ((), ("--check",)):
            rc, out, err = self.main("--python", self.fake_python(), "--only", "web", *extra)
            self.assertEqual(rc, 1, out + err)
            self.assertIn(f"Core の clone がありません: {self.tmp / NEW['pdm_clone']}", err)
            self.assertFalse((self.tmp / ".venvs").exists())

    def test_a_former_lock_or_pdm_wheel_stops_before_anything(self):
        """PDM の配布物に前の名前の wheel しか無い・撮像側の開発の版に前の名前の lock しか無いときは、 何も作る前に止まる。"""
        self.case()
        whl = next((self.tmp / "wheelhouse" / "pdm" / "v2" / "wheelhouse").glob("*.whl"))
        former = whl.rename(whl.with_name("mirumeai_pdm-2.0.0-cp310-cp310-linux_x86_64.whl"))
        self.stops("PDM の配布物の wheelhouse に mirumeai-gdm-inspection の wheel がありません")
        former.rename(whl)
        clone = self.tmp / NEW["ia_clone"]
        git("mv", NEW["lock"], FORMER["lock"], cwd=clone)
        ahead = commit_all(clone, "前の名前の lock だけ")
        self.write("repo/versions.dev.yaml", f"schema_version: 1\n{NEW['ia_key']}: {ahead}\n")
        self.stops(f"撮像側の開発の版（{ahead[:12]}）に gdm_inspection.lock.json が無く")

    def test_a_record_under_the_former_head_is_reinstalled(self):
        """作った venv の製品のパッケージの記録に前の頭（mirumeai_pdm.）の群の登録があれば、 古い登録として知らせ（--check）、
        製品のパッケージを 2 つの venv で入れ直す（#281 の Reviewer A・B）。"""
        self.case()                                                   # 部品を宣言した形（Tmp.shape の既定）
        py = self.fake_python()
        self.assertEqual(self.main("--python", py)[0], 0)
        repo = str(self.repo)
        stale = {**self.parts, f"{FORMER['head']}extract_methods": [["method_a", "fake_case.parts.methods:A"]]}

        def records(venv_py, calls):
            again = any(c[0] == venv_py and c[-1] == repo for c in installs(calls))
            return None if again else [["0.1.0", stale]]

        rc, out, err = self.main("--python", py, "--check", run=self.runner(records=records)[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"{FORMER['head']}extract_methods", out)
        make, made = self.runner(records=records)
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("製品のパッケージを入れ直します", out)
        self.assertEqual(len(installs(made[-1].calls)), 2)

    def test_a_venv_of_the_former_mark_needs_a_rebuild(self):
        """Core の鍵を段 6 で替える前の印の venv は、 作り直しが要ると言って止まる（--check も知らせる）。 --rebuild で、
        この道具が作った venv だけを消して作り直す（今の鍵の印になる）。"""
        self.case()
        py = self.fake_python()
        make, _made = self.runner()
        self.assertEqual(self.main("--python", py, run=make)[0], 0)
        rename = {NEW["ia_key"]: FORMER["ia_key"], f"{NEW['ia_key']}_release": "ia_release",
                  f"{NEW['ia_key']}_version": "ia_version", NEW["pdm_key"]: FORMER["pdm_key"],
                  f"{NEW['pdm_key']}_release": "pdm_release", f"{NEW['pdm_key']}_version": "pdm_version"}
        for name in MV.VENVS:
            mark = {rename.get(k, k): v for k, v in self.mark(name).items() if k != "complete"}
            MV.write_mark(self.tmp / ".venvs" / name, {**mark, "schema": 1}, complete=True)
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("Core の鍵を替える前の印で作った（この道具は前の印を読めないので、 作り直しが要る）物です（--rebuild で", err)
        rc, out, err = self.main("--python", py, "--check", run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(".venvs/web: Core の鍵を替える前の印で作った", out)
        self.assertIn("作り直しか直しが要ります", out)
        rc, out, err = self.main("--python", py, "--rebuild", run=make)
        self.assertEqual(rc, 0, out + err)
        for name in MV.VENVS:
            self.assertIn(f".venvs/{name} を消しました", out)
            mark = self.mark(name)
            self.assertEqual((mark["schema"], mark[NEW["ia_key"]], mark["complete"]), (2, self.ia_commit, True))
            self.assertFalse(set(rename.values()) & set(mark))


class BundlePlacesMain(CaseTmp):
    """入口（main）を、 配布物の束の新しい名前の置き場と、 前の名前の置き場（v0.10.0 までの束。 段 6 でも残す）で通す
    （MirumeAI/.github#274・#281）。 同じタグの束が両方の置き場に在れば、 何も作る前に止まる。"""

    def to_new_places(self):
        wh = self.tmp / "wheelhouse"
        for old, new in NEW_PLACES.items():
            (wh / old).rename(wh / new)

    def test_making_with_the_new_places(self):
        ia, pdm = self.case()
        self.to_new_places()
        make, _made = self.runner()
        rc, out, err = self.main("--python", self.fake_python(), run=make)
        self.assertEqual(rc, 0, out + err)
        wh = self.tmp / "wheelhouse"
        self.assertIn(f"撮像側の配布物: {wh / NEW_PLACES['ia'] / 'v1'}（v1。", out)
        self.assertIn(f"PDM の配布物: {wh / NEW_PLACES['pdm'] / 'v2'}（v2）", out)
        self.assertIn("versions.yaml の sha256sums_sha256 と照らしました", out)
        self.assertEqual((self.mark("ai")[NEW["ia_key"]], self.mark("ai")[NEW["pdm_key"]]), (ia, pdm))
        rc, out, err = self.main("--python", self.fake_python(), "--check", run=self.runner()[0])
        self.assertEqual(rc, 0, out + err)

    def test_either_place(self):
        """前と新しい名前の置き場の、 どちらでも同じ計画になる。"""
        ia, pdm = self.case()
        wh = self.tmp / "wheelhouse"
        for new_places in (True, False):
            with self.subTest(new_places=new_places):
                for old, new in NEW_PLACES.items():
                    src, dst = (wh / old, wh / new) if new_places else (wh / new, wh / old)
                    if src.exists():
                        src.rename(dst)
                plan = MV.plan(self.tmp, self.repo, self.fake_python(), MV.VENVS)
                self.assertEqual(plan["pins"], {NEW["ia_key"]: ia, NEW["pdm_key"]: pdm})
                self.assertEqual(plan["ia_release"], wh / (NEW_PLACES["ia"] if new_places else "ia") / "v1")
                self.assertEqual(plan["release"], wh / (NEW_PLACES["pdm"] if new_places else "pdm") / "v2")
                self.assertEqual(plan["ia_sums"], plan["ia_digest"])

    def test_a_release_in_both_places_stops_before_anything(self):
        self.case()
        self.to_new_places()
        wh = self.tmp / "wheelhouse"
        for short, words in (("pdm", "PDM の配布物 v2 が、 置き場の前の名前と新しい名前の両方に在ります"),
                             ("ia", "撮像側の配布物 v1 が、 置き場の前の名前と新しい名前の両方に在ります")):
            with self.subTest(short):
                tag = "v2" if short == "pdm" else "v1"
                shutil.copytree(wh / NEW_PLACES[short] / tag, wh / short / tag)
                self.stops(words)
                shutil.rmtree(wh / short)
                (wh / short / tag).mkdir(parents=True)             # 中身の無い同じタグの dir も
                self.stops(words)
                shutil.rmtree(wh / short)


class FakeMvRun:
    """マシンビジョンの組の命令を流さずに記録する偽物（#351）。 venv を作る命令は偽の bin/python を作り、 torch の照らしは
    torch が無い（`torch=False`）なら落とし、 import の照らしには clone の src/ の道を答える。"""

    def __init__(self, log=None, clones=None, torch=True, where=None):
        self.log, self.calls, self.clones, self.torch, self.where = log, [], clones or {}, torch, where

    def __call__(self, cmd, cwd=None, capture=False):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        if "-m" in cmd and cmd[cmd.index("-m") + 1] == "venv":
            fake_venv_python(Path(cmd[-1]))
            return ""
        if cmd[-1] == "import torch" and not self.torch:
            raise MV.Stop("落ちました: python -I -c import torch …（ModuleNotFoundError）")
        if "m.version('torch')" in " ".join(cmd):
            return "2.5.1+cu121\n"
        if "find_spec" in " ".join(cmd):
            if self.where is not None:
                return self.where
            key = next(k for k, v in MV.MV_PACKAGES.items() if v == cmd[-1])
            return str(self.clones[key] / "src" / cmd[-1] / "__init__.py")
        return ""


class MachineVisionMain(CaseTmp):
    """versions.yaml が形の版 4 の `core_set: machine_vision` のとき、 マシンビジョンの組の venv（.venvs/mv）を作る（#351 の
    利用者の決定 1-a）。"""

    def setUp(self):
        super().setUp()
        self.core, (self.c1,) = self.clone("GDM-machine-vision")
        self.engine, (self.e1,) = self.clone("GDM-machine-vision-engine")
        git("init", "-q", self.repo)
        self.mv_versions(core=self.c1, engine=self.e1)

    def fake_python(self, version="3 10 20"):
        """マシンビジョンの組の venv は Python 3.10 のまま（外観検査の 3.12 への移りの外。 #632）なので、 偽の Python の既定も
        3.10（外観検査の組の既定は段 6〔#765〕で 3.12 にした）。"""
        return super().fake_python(version)

    def mv_versions(self, core=None, engine=None, dev=None):
        def node(key, repo, commit):
            return (f"{key}:\n  repository: {repo}\n  tag: {'v0.1.0' if commit else 'null'}\n"
                    f"  commit: {commit or 'null'}\n")
        text = "schema_version: 4\ncore_set: machine_vision\n" + node("gdm_machine_vision", "MirumeAI/GDM-machine-vision", core)
        if engine is not False:
            text += node("gdm_machine_vision_engine", "MirumeAI/GDM-machine-vision-engine", engine)
        self.write("repo/versions.yaml", text)
        if dev is not None:
            self.write("repo/versions.dev.yaml", dev)

    def mv_runner(self, **kw):
        made = []

        def make(log):
            r = FakeMvRun(log, clones={"gdm_machine_vision": self.core, "gdm_machine_vision_engine": self.engine}, **kw)
            made.append(r)
            return r
        return make, made

    def installs(self, made):
        return [c for r in made for c in r.calls if "install" in c]

    def test_waits_for_torch_then_installs_the_two_clones_editable(self):
        py = self.fake_python()
        run, made = self.mv_runner(torch=False)
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("torch がありません", err)
        self.assertEqual(self.installs(made), [])               # torch の無いまま Core を入れない（PyPI の torch を入れない）
        self.assertEqual(self.mark("mv").get("waiting"), "torch")
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual(rc, 0, out + err)
        (cmd,) = self.installs(made)
        self.assertEqual(cmd[-4:], ["-e", f"{self.core}[web,depth]", "-e", str(self.engine)])
        pin = self.tmp / ".venvs" / "mv" / ".mirume-torch-constraint.txt"
        self.assertEqual(cmd[cmd.index("-c") + 1], str(pin))           # 人が入れた torch を pip に入れ替えさせない
        self.assertEqual(pin.read_text(encoding="utf-8"), "torch==2.5.1+cu121\n")
        self.assertEqual((self.mark("mv")["complete"], self.mark("mv")["cores"]),
                         (True, {"gdm_machine_vision": self.c1, "gdm_machine_vision_engine": self.e1}))
        self.assertFalse((self.tmp / ".venvs" / "src").exists())   # 作業ツリーを作らない
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual((rc, self.installs(made)), (0, []), out + err)   # 同じなら入れ直さない
        rc, out, err = self.main("--python", py, "--check", run=self.mv_runner()[0])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("確かめ: 合う", out)
        (self.tmp / ".venvs" / "mv" / "kept-by-human").write_text("torch\n", encoding="utf-8")
        rc, out, err = self.main("--python", py, "--rebuild", run=self.mv_runner()[0])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("--rebuild でも消しません", out)                 # 出来上がった venv と人の torch を消さない
        self.assertTrue((self.tmp / ".venvs" / "mv" / "kept-by-human").is_file())

    def test_an_mv_venv_made_from_a_linked_python_is_made_again(self):
        """マシンビジョンの組の venv も、 リンクを辿った本体から作り、 リンクの Python から作った印のある venv は作り直しが
        要る物（#652）: --check は理由を出して合わないと言い、 --rebuild を付けなければ、 venv を消さずに入れ直す形では直らない
        ので、 入れずに止まり、 --rebuild は venv を消して作り直す（人が入れた torch も入れ直しが要る）。"""
        py = self.fake_python()
        link = self.linked_python(py)
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", link, run=run)
        self.assertEqual(rc, 0, out + err)
        mv = self.tmp / ".venvs" / "mv"
        self.assertEqual(self.venv_calls(made), [(py, str(mv))])
        self.made_from(mv, link)
        for extra in (("--check",), ()):
            with self.subTest(extra=extra):
                run, made = self.mv_runner()
                rc, out, err = self.main("--python", link, *extra, run=run)
                self.assertEqual(rc, 1, out + err)
                self.says_home(out, ".venvs/mv", link, py)
                self.assertEqual((self.venv_calls(made), self.installs(made)), ([], []))
                self.assertTrue((mv / MV.MARK).is_file())
        self.assertIn("venv を消さずに入れ直しても直りません。 --rebuild で", err)
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", link, "--rebuild", run=run)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(".venvs/mv を消しました（この道具が作った、 途中・別の版・Python の置き場の合わない物", out)
        self.assertEqual(self.venv_calls(made), [(py, str(mv))])
        self.assertEqual(self.main("--python", link, "--check", run=self.mv_runner()[0])[0], 0)

    def test_a_new_commit_reinstalls_without_removing_the_venv(self):
        py = self.fake_python()
        self.assertEqual(self.main("--python", py, run=self.mv_runner()[0])[0], 0)
        (self.tmp / ".venvs" / "mv" / "kept-by-human").write_text("torch\n", encoding="utf-8")
        e2 = self.advance("GDM-machine-vision-engine")
        self.mv_versions(core=self.c1, engine=False, dev=f"schema_version: 1\ngdm_machine_vision_engine: {e2}\n")
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("venv を消さずに clone から入れ直します", out)
        self.assertEqual(len(self.installs(made)), 1)
        self.assertTrue((self.tmp / ".venvs" / "mv" / "kept-by-human").is_file())
        self.assertEqual(self.mark("mv")["cores"]["gdm_machine_vision_engine"], e2)

    def test_stops_before_making_anything(self):
        py = self.fake_python()
        cases = {
            "HEAD": lambda: self.mv_versions(core="c" * 40, engine=self.e1),
            "commit していない変更": lambda: (self.core / "f.txt").write_text("changed\n", encoding="utf-8"),
            "gdm_machine_vision_engine の commit が": lambda: self.mv_versions(core=self.c1, engine=False),
            "知らない鍵 gdm_inspection": lambda: self.mv_versions(
                core=self.c1, engine=self.e1, dev=f"schema_version: 1\ngdm_inspection: {self.c1}\n"),
            "core_set が 2 つあります": lambda: self.write(
                "repo/versions.yaml", (self.tmp / "repo/versions.yaml").read_text(encoding="utf-8") + "core_set: inspection\n"),
            "マシンビジョンの組の節でない鍵": lambda: self.write(
                "repo/versions.yaml", (self.tmp / "repo/versions.yaml").read_text(encoding="utf-8")
                + "gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n  tag: null\n  commit: null\n"),
        }
        for words, setup in cases.items():
            with self.subTest(words=words):
                setup()
                for extra in ((), ("--check",)):
                    rc, out, err = self.main("--python", py, *extra, run=self.mv_runner()[0])
                    self.assertEqual(rc, 1, out + err)
                    self.assertIn(words, err)
                self.assertFalse((self.tmp / ".venvs").exists())
                git("checkout", "-q", "--", ".", cwd=self.core)
                (self.repo / "versions.dev.yaml").unlink(missing_ok=True)
                self.mv_versions(core=self.c1, engine=self.e1)
        rc, out, err = self.main("--python", py, "--only", "web", run=self.mv_runner()[0])
        self.assertEqual(rc, 1)
        self.assertIn("--only は外観検査の組", err)
        # マシンビジョンの組の venv は Python 3.10 のまま（外観検査の 3.12 への移りの外。 #632）。 --python が無ければ PATH の
        # python3.10、 無ければ何を入れればよいかを出して止まる
        rc, out, err = self.main("--python", self.fake_python("3 12 1"), "--check", run=self.mv_runner()[0])
        self.assertEqual(rc, 1)
        self.assertIn("Python 3.10 で流してください（今は 3.12.1。 マシンビジョンの組の venv は Python 3.10", err)
        with mock.patch.object(MV.shutil, "which", lambda n: None):
            rc, out, err = self.main("--check", run=self.mv_runner()[0])
        self.assertEqual(rc, 1)
        self.assertIn("Python 3.10 がありません（PATH に python3.10 が無い", err)
        with mock.patch.object(MV.shutil, "which", lambda n: self.fake_python() if n == "python3.10" else None):
            rc, out, err = self.main("--check", run=self.mv_runner()[0])
        self.assertEqual(rc, 1, out + err)                                  # 作る前なので --check は合わない（venv が無い）
        self.assertIn("--check なので何も作っていません", out)
        self.assertFalse((self.tmp / ".venvs").exists())

    def test_places_stay_inside_the_case(self):
        outside = self.tmp.parent / (self.tmp.name + "-outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        (self.tmp / ".venvs").symlink_to(outside)
        rc, out, err = self.main("--python", self.fake_python(), run=self.mv_runner()[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("がリンクです", err)
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_venv_left_without_python_says_so(self):
        py = self.fake_python()
        self.assertEqual(self.main("--python", py, run=self.mv_runner(torch=False)[0])[0], 1)
        (self.tmp / ".venvs" / "mv" / "bin" / "python").unlink()      # venv を作る段で止まった形
        run, made = self.mv_runner()
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("venv を作る段で止まった物", err)      # torch の照らしの前に止める（traceback にしない）
        self.assertEqual(self.installs(made), [])

    def test_an_unreadable_torch_version_stops_before_installing(self):
        py = self.fake_python()

        class BadVersion(FakeMvRun):
            def __call__(self, cmd, cwd=None, capture=False):
                if "m.version('torch')" in " ".join(str(c) for c in cmd):
                    self.calls.append([str(c) for c in cmd])
                    return "2.5 --index-url x\n"
                return super().__call__(cmd, cwd, capture)
        made = []

        def make(log):
            r = BadVersion(log, clones={"gdm_machine_vision": self.core, "gdm_machine_vision_engine": self.engine})
            made.append(r)
            return r
        rc, out, err = self.main("--python", py, run=make)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("torch の版を読めません", err)
        self.assertEqual(self.installs(made), [])

    @unittest.skipUnless(RECORD_CHECK.is_file(), NO_RECORD_CHECK)
    def test_the_keys_are_the_ones_of_the_record_check(self):
        record = _load("release_record_check", RECORD_CHECK)
        self.assertEqual(list(MV.MV_CORES), list(record.CORE_SETS[MV.MV_CORE_SET]))

    def test_a_venv_made_by_hand_is_not_touched(self):
        venv = self.tmp / ".venvs" / "mv"
        venv.mkdir(parents=True)
        rc, out, err = self.main("--python", self.fake_python(), "--rebuild", run=self.mv_runner()[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("この道具が作った venv ではありません", err)
        self.assertTrue(venv.is_dir())

    def test_a_core_read_from_elsewhere_fails_the_check(self):
        py = self.fake_python()
        run, made = self.mv_runner(where=str(self.tmp / "site-packages" / "x" / "__init__.py"))
        rc, out, err = self.main("--python", py, run=run)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("clone の src/ から読まれません", out)
        self.assertFalse(self.mark("mv")["complete"])


class PlanParts(PlanTests, CaseTmp):
    shape = "parts"


class PlanPlain(PlanTests, CaseTmp):
    shape = "plain"


class MainParts(MainTests, CaseTmp):
    shape = "parts"


class MainPlain(MainTests, CaseTmp):
    shape = "plain"


if __name__ == "__main__":
    unittest.main()
