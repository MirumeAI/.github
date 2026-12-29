"""試しの束を作る道具（make_try_bundle.py）の試験（MirumeAI/.github#470）。

作り物の Core の木（撮像側と判定側）と注釈つきのタグを一時の git に作り、 家と共通ルールの clone の隣を一時の dir に替えて
流す。 組み立ての venv（index から道具を入れる）は作らず、 この試験の Python で代える。 撮像側は作り物の木の
`scripts/build_wheel.py`（標準の部品だけの小さな物）を道具がそのまま流し、 判定側の `python -m build` は、 写した木から
wheel を作る作り物に替える。 origin は GitHub の URL のまま取りに行かず、 origin の Branch は手で置く。
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import make_try_bundle as mtb

#: 試験が替える前の、 判定側の wheel を作る関数と依存を取る関数（Base は作り物に替える。 依存は網に出ずに置く）
REAL_BUILD_GDM = mtb.build_gdm
REAL_FETCH_DEPS = mtb.fetch_deps

ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
      "-c", "init.defaultBranch=main", "-c", "core.hooksPath=/dev/null"]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
VERSION = "0.1.1.dev0"
TOOL_COMMIT = "c" * 40
PDM_LOCK = {"version": "0.1.0", "tag": "v0.1.0", "tag_object": "a" * 40, "commit": "b" * 40,
            "wheel": "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl",
            "wheel_sha256": "d" * 64, "sha256sums_sha256": "e" * 64}

#: 作り物の撮像側の木の wheel を作る道具（本物と同じく、 追跡しているファイルだけから作り、 道・sha256・commit の 3 行を出す）
FAKE_BUILD_WHEEL = r'''
import hashlib, subprocess, sys, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PKG = "mirumeai_gdm_inspection_engine"
out = Path(sys.argv[1]).resolve()
files = [n for n in subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", PKG], capture_output=True, text=True,
                                   check=True).stdout.split("\0") if n]
wheel = out / f"{PKG}-0.1.1.dev0-py3-none-any.whl"
with zipfile.ZipFile(wheel, "w") as z:
    for n in files:
        z.writestr(n, (ROOT / n).read_bytes())
    z.writestr(f"{PKG}-0.1.1.dev0.dist-info/METADATA", "Metadata-Version: 2.1\nName: mirumeai-gdm-inspection-engine\n"
               "Version: 0.1.1.dev0\n")
commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                        check=True).stdout.strip()
print("組み立ての進み")
print(f"{wheel}\nsha256={hashlib.sha256(wheel.read_bytes()).hexdigest()}\ncommit={commit}")
'''


def g(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *ID, "-C", str(cwd), *args], capture_output=True, text=True, env=ENV)
    if r.returncode != 0:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


def put(root: Path, files: "dict[str, str | bytes]", msg: str) -> str:
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode("utf-8")
        p.write_bytes(data)
    g(root, "add", "-A")
    g(root, "commit", "-q", "-m", msg)
    return g(root, "rev-parse", "HEAD")


#: 3.12 の判定側の commit の lock の依存の作り物（wheel のファイルの名前 → 中身。 CPython の版に縛られた札・abi3・none と、 版に
#: local の印のある物。 #642）
DEPS_312 = {"fastapi-0.162.5-py3-none-any.whl": b"fastapi",
            "numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl": b"numpy",
            "watchfiles-1.3.0-cp310-abi3-manylinux_2_17_x86_64.whl": b"watchfiles",
            "torch-2.10.0+cu128-cp312-cp312-manylinux_2_28_x86_64.whl": b"torch",
            "typing_extensions-4.16.0-py3-none-any.whl": b"typing"}
DEPS_310 = {"fastapi-0.162.5-py3-none-any.whl": b"fastapi",
            "numpy-2.2.6-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl": b"numpy310"}


def lock_text(files: "dict[str, bytes]", head: str = "", entry=None) -> str:
    """判定側の lock の道具（`scripts/update_requirements_lock.py`）の書く形の lock（頭の注・取り先の行・組）。 entry を渡すと、
    組の 3 行をそれで作る（形を崩す試験）。"""
    lines = ["# requirements.txt から作った、 推移の依存まで版と hash で固定した一覧（#897）。 手で直さない。",
             "# requirements.txt sha256: " + "0" * 64, "--index-url https://pypi.org/simple",
             "--extra-index-url https://download.pytorch.org/whl/cu128", *([head] if head else []), ""]
    for name, data in sorted(files.items()):
        dist, version = name.split("-")[:2]
        rows = [f"# {name}", f"{re.sub(r'[-_.]+', '-', dist).lower()}=={version} \\",
                f"    --hash=sha256:{hashlib.sha256(data).hexdigest()}"]
        lines += entry(rows) if entry else rows
    return "\n".join(lines) + "\n"


def write_wheel(path: Path, files: "dict[str, bytes]", meta_name: str, meta_version: str, meta_extra: str = "",
                metadata: bool = True) -> Path:
    dist = path.name.split("-")[0]
    version = path.name.split("-")[1]
    with zipfile.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
        if metadata:
            z.writestr(f"{dist}-{version}.dist-info/METADATA",
                       f"Metadata-Version: 2.1\nName: {meta_name}\nVersion: {meta_version}\n{meta_extra}")
    return path


class Base(unittest.TestCase):
    """一時の家（`home/`）・共通ルールの clone の隣（`home/MirumeAI/`）・出す所（`out/`。 家の外）を作り、 道具の
    家と置き場と、 組み立ての venv と道具の版の照らしを替える。"""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name).resolve()
        self.home = self.base / "home"
        self.platform = self.home / "MirumeAI"
        self.platform.mkdir(parents=True)
        self.out = self.base / "out"
        self.pins_seen = []
        self.stage_seen = []
        #: 偽の組み立ての Python が答える版と、 作り物の判定側の wheel の札（#632。 既定は 3.12 の束の形。 3.10 は段 6〔#765〕で外した）
        self.py_answer = "3.12.9"
        self.gdm_tags = "cp312-cp312-linux_x86_64"
        #: 偽の依存の取り方が置く物（wheel のファイルの名前 → 中身。 None なら lock の組のとおり）と、 取りに来た lock の中身（#642）
        self.fetch_files = None
        self.fetch_seen = []

        def build_env(python, pins, work):
            self.pins_seen.append(list(pins))
            return Path(sys.executable)

        for name, value in (("HOME", self.home), ("PLATFORM_ROOT", self.platform),
                            ("make_build_env", build_env), ("tool_identity", lambda: TOOL_COMMIT),
                            ("build_gdm", self.fake_build_gdm), ("fetch_deps", self.fake_fetch_deps)):
            p = mock.patch.object(mtb, name, value)
            p.start()
            self.addCleanup(p.stop)

    # ---- 作り物の Core
    def core(self, core: str, *, name: str = "", extra: "dict | None" = None, release: "dict | None" = None,
             try_files: "dict | None" = None, lightweight_old: bool = True) -> "tuple[Path, str]":
        """作り物の Core の作業ツリーを作り、 （木, 試す commit）を返す。 c0（祖先の軽いタグ v0.0.1）→ c1（注釈つきの
        v0.1.0）→ c2（origin の main に releases/v0.1.0.json を足す。 試す commit）。"""
        tree = self.platform / (name or f"{core}-1")
        tree.mkdir()
        g(tree, "init", "-q", "-b", "main")
        g(tree, "remote", "add", "origin", f"https://github.com/MirumeAI/{core}.git")
        files = dict(self.engine_files() if core == mtb.ENGINE else self.gdm_files())
        files.update(extra or {})
        c0 = put(tree, {"README.md": "c0\n"}, "c0")
        if lightweight_old:
            g(tree, "tag", "v0.0.1", c0)
        c1 = put(tree, files, "c1")
        g(tree, "tag", "-a", "v0.1.0", "-m", "v0.1.0", c1)
        tag_object = g(tree, "rev-parse", "refs/tags/v0.1.0")
        rel = {"tag": "v0.1.0", "version": "0.1.0", "commit": c1, "tag_object": tag_object,
               "sha256sums_sha256": "1" * 64, "wheel_sha256": "2" * 64,
               "wheel": ("mirumeai_gdm_inspection_engine-0.1.0-py3-none-any.whl" if core == mtb.ENGINE
                         else "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl"),
               "build": {"python": "3.12.9" if core == mtb.ENGINE else "3.12.16"}}
        rel.update(release or {})
        rel = {k: v for k, v in rel.items() if v is not None}
        c2 = put(tree, {"releases/v0.1.0.json": json.dumps(rel), **(try_files or {})}, "c2")
        g(tree, "update-ref", "refs/remotes/origin/main", c2)
        self.tag_object, self.c1 = tag_object, c1
        return tree, c2

    def engine_files(self) -> dict:
        return {"mirumeai_gdm_inspection_engine/__init__.py": "X = 1\n",
                "mirumeai_gdm_inspection_engine/web/page.html": "<p>ok</p>\n",
                "requirements-build.txt": "# 道具\nsetuptools==84.2.1\nwheel==0.48.0\n",
                "scripts/build_wheel.py": FAKE_BUILD_WHEEL,
                "gdm_inspection.lock.json": json.dumps({"schema_version": 1, "pdm": PDM_LOCK}, indent=2) + "\n",
                "docs/env_names.tsv": "MIRUME_X\tpublic\n"}

    def gdm_files(self) -> dict:
        return {"src/mirumeai_gdm_inspection/__init__.py": "Y = 1\n",
                "src/mirumeai_gdm_inspection/cli/compile.py": "# 組み立ての時だけ\n",
                "src/mirumeai_gdm_inspection/webapp/pages/a.html": "<p>a</p>\n",
                "pyproject.toml": "[project]\nname = \"mirumeai-gdm-inspection\"\n", "setup.py": "# setup\n",
                "scripts/release_env/pip-constraints.txt": "pip==26.2.1\nwheel==0.48.0\nbuild==1.6.1\n"
                                                           "setuptools==84.0.0\nnuitka==4.3.1\n"}

    def fake_build_gdm(self, py, stage, made):
        """判定側の `python -m build` の代わり: 写した木の `src/mirumeai_gdm_inspection/` から wheel を作る。"""
        files = {}
        for p in sorted((stage / "src").rglob("*")):
            if p.is_file():
                files[p.relative_to(stage / "src").as_posix()] = p.read_bytes()
        self.stage_seen.append(sorted(p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()))
        return write_wheel(made / f"mirumeai_gdm_inspection-{VERSION}-{self.gdm_tags}.whl", files,
                           "mirumeai-gdm-inspection", VERSION)

    def fake_fetch_deps(self, py, lock, dest):
        """依存を取る命令（pip download）の代わり（#642）: 網に出ず、 lock の組の wheel（`self.fetch_files` を渡せばその物）を置く。"""
        self.fetch_seen.append(lock.read_bytes())
        files = self.fetch_files
        if files is None:
            files = {}
            for name in re.findall(r"^# (\S+\.whl)$", lock.read_text(encoding="utf-8"), re.M):
                files[name] = (DEPS_312 | DEPS_310)[name]
        for name, data in files.items():
            if isinstance(data, Path):
                (dest / name).symlink_to(data)
            else:
                (dest / name).write_bytes(data)

    def answering_python(self) -> str:
        """組み立ての Python の版を答える偽物（`self.py_answer` を出す。 組み立ての venv は替えてあるので、 版の照らしだけに使う）。"""
        py = self.base / "fake-build-python"
        py.write_text(f"#!/bin/sh\necho {self.py_answer}\n", encoding="utf-8")
        py.chmod(0o755)
        return str(py)

    # ---- 流す
    def run_tool(self, tree: Path, commit: str, out: "Path | None" = None, *extra: str) -> "tuple[int, str, str]":
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            code = mtb.main(["--tree", str(tree), "--commit", commit, "--out", str(out or self.out),
                             "--python", self.answering_python(), *extra])
        return code, o.getvalue(), e.getvalue()

    def refused(self, tree: Path, commit: str, words: str, out: "Path | None" = None, before_build: bool = True) -> str:
        """止まったこと・止めた理由・出す所に何も無いこと（作る前の照らしなら、 組み立ての venv も作っていないこと）。"""
        code, stdout, stderr = self.run_tool(tree, commit, out)
        self.assertEqual(code, 1, stderr)
        self.assertEqual(stdout, "")
        self.assertIn("作りません", stderr)
        self.assertIn(words, stderr)
        target = out or self.out
        self.assertFalse(target.exists() and any(target.iterdir()), "止めたのに出す所に物がある")
        if before_build:
            self.assertEqual(self.pins_seen, [], "作る前の照らしの前に組み立てを始めた")
        return stderr


class MakesBundleTest(Base):
    """照らしが全部通ると、 決めた形の束を作り、 書き込みの権限を外し、 3 行だけを出す。"""

    def check_common(self, tree: Path, commit: str, core: str, stdout: str, schema: int = 1) -> "tuple[Path, dict]":
        name = f"{core}-{commit[:12]}"
        bundle = self.out / name
        sums = (bundle / "SHA256SUMS").read_bytes()
        self.assertEqual(stdout, f"try_bundle={name}\ncommit={commit}\nsha256sums_sha256={hashlib.sha256(sums).hexdigest()}\n")
        listed = {}
        for line in sums.decode("utf-8").splitlines():
            m = re.fullmatch(r"([0-9a-f]{64})  (\S.*)", line)
            self.assertIsNotNone(m, line)
            listed[m.group(2)] = m.group(1)
        files = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        self.assertEqual(sorted(listed), [f for f in files if f != "SHA256SUMS"])
        for rel, digest in listed.items():
            self.assertEqual(hashlib.sha256((bundle / rel).read_bytes()).hexdigest(), digest, rel)
        self.assertFalse((bundle / "release.json").exists())
        for p in [bundle, *bundle.rglob("*")]:
            self.assertEqual(p.stat().st_mode & 0o222, 0, f"書き込みの権限が残っている: {p}")
        record = json.loads((bundle / "try.json").read_text(encoding="utf-8"))
        wheel = bundle / "wheelhouse" / record["wheel"]
        self.assertEqual([p.name for p in (bundle / "wheelhouse").iterdir()], [record["wheel"]])
        self.assertEqual(record["wheel_sha256"], hashlib.sha256(wheel.read_bytes()).hexdigest())
        self.assertEqual(record["schema_version"], schema)
        self.assertEqual(record["kind"], "try")
        self.assertEqual(record["core"], core)
        self.assertEqual(record["repository"], f"MirumeAI/{core}")
        self.assertEqual(record["commit"], commit)
        self.assertEqual(record["tree"], g(tree, "rev-parse", f"{commit}^{{tree}}"))
        self.assertEqual(record["version"], VERSION)
        self.assertEqual(record["base"], {"tag": "v0.1.0", "commit": self.c1, "sha256sums_sha256": "1" * 64,
                                          "wheel_sha256": "2" * 64, "ahead": 1})
        build = record["build"]
        self.assertEqual(build["tool"], "scripts/platform/make_try_bundle.py")
        self.assertEqual(build["tool_commit"], TOOL_COMMIT)
        self.assertEqual(build["core_tool"], mtb.CORES[core]["core_tool"])
        self.assertEqual(build["core_tool_blob"], g(tree, "rev-parse", f"{commit}:{mtb.CORES[core]['core_tool']}"))
        self.assertIs(build["compiled"], False)
        self.assertEqual(build["python"], self.py_answer)
        self.assertRegex(build["built_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn(commit, (bundle / "README.md").read_text(encoding="utf-8"))
        return bundle, record

    def test_engine_bundle(self):
        tree, commit = self.core(mtb.ENGINE)
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        bundle, record = self.check_common(tree, commit, mtb.ENGINE, stdout)
        files = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        self.assertEqual(files, ["README.md", "SHA256SUMS", "docs/env_names.tsv", "gdm_inspection.lock.json", "try.json",
                                 f"wheelhouse/mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl"])
        self.assertEqual((bundle / "gdm_inspection.lock.json").read_bytes(),
                         (tree / "gdm_inspection.lock.json").read_bytes())
        self.assertEqual((bundle / "docs/env_names.tsv").read_bytes(), (tree / "docs/env_names.tsv").read_bytes())
        self.assertEqual(record["gdm_lock"], PDM_LOCK)
        self.assertEqual(self.pins_seen, [["setuptools==84.2.1", "wheel==0.48.0"]])

    def test_engine_bundle_by_the_new_and_the_former_name(self):
        """撮像側の lock の GDM の節を、 新しい名前 gdm_inspection を先に、 無ければ前の名前 pdm で読む（撮像側は v0.24.0 から
        新しい名前で書く。 MirumeAI/development-docs#1226 の表 N13。 MirumeAI/.github#591）。 新しい名前だけ・両方が同じ lock でも
        束を作り、 記録の gdm_lock は GDM の節、 束の lock は commit の物の写し。 前の名前だけの lock（今の Release）は上の試験。
        両方が違う lock は作る前に止める（RefusesBeforeMakingTest）。"""
        for n, sections in enumerate(({"gdm_inspection": PDM_LOCK}, {"gdm_inspection": PDM_LOCK, "pdm": dict(PDM_LOCK)})):
            with self.subTest(sections=sorted(sections)):
                lock = json.dumps({"schema_version": 1, **sections}, indent=2) + "\n"
                tree, commit = self.core(mtb.ENGINE, name=f"e-{n}", try_files={"gdm_inspection.lock.json": lock})
                out = self.base / f"out-{n}"
                code, stdout, stderr = self.run_tool(tree, commit, out)
                self.assertEqual(code, 0, stderr)
                bundle = out / f"{mtb.ENGINE}-{commit[:12]}"
                record = json.loads((bundle / "try.json").read_text(encoding="utf-8"))
                self.assertEqual(record["gdm_lock"], PDM_LOCK)
                self.assertEqual((bundle / "gdm_inspection.lock.json").read_text(encoding="utf-8"), lock)

    def test_gdm_bundle(self):
        tree, commit = self.core(mtb.GDM)
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        bundle, record = self.check_common(tree, commit, mtb.GDM, stdout)
        files = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        self.assertEqual(files, ["README.md", "SHA256SUMS", "try.json",
                                 f"wheelhouse/mirumeai_gdm_inspection-{VERSION}-cp312-cp312-linux_x86_64.whl"])
        self.assertNotIn("gdm_lock", record)
        # nuitka は入れず、 写した木から組み立ての時だけの道具を除く
        self.assertEqual(self.pins_seen, [["pip==26.2.1", "wheel==0.48.0", "build==1.6.1", "setuptools==84.0.0"]])
        self.assertNotIn("src/mirumeai_gdm_inspection/cli/compile.py", self.stage_seen[0])
        self.assertIn("src/mirumeai_gdm_inspection/__init__.py", self.stage_seen[0])
        with zipfile.ZipFile(bundle / "wheelhouse" / record["wheel"]) as z:
            self.assertNotIn("mirumeai_gdm_inspection/cli/compile.py", z.namelist())

    def test_out_is_made_and_untracked_files_do_not_matter(self):
        tree, commit = self.core(mtb.ENGINE)
        (tree / "mirumeai_gdm_inspection_engine" / "stray.py").write_text("置き違えた物\n", encoding="utf-8")
        out = self.platform / "try-bundles"
        code, stdout, stderr = self.run_tool(tree, commit, out)
        self.assertEqual(code, 0, stderr)
        with zipfile.ZipFile(next((out / f"{mtb.ENGINE}-{commit[:12]}" / "wheelhouse").iterdir())) as z:
            self.assertNotIn("mirumeai_gdm_inspection_engine/stray.py", z.namelist())

    def test_git_env_of_the_caller_is_not_used(self):
        tree, commit = self.core(mtb.ENGINE)
        other = self.base / "other"
        other.mkdir()
        g(other, "init", "-q")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            code, _, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)


#: 判定側の約束の配布物の作り物（#692。 版は撮像側の lock の GDM の版 PDM_LOCK["version"]）
CONTRACT_WHEEL = b"gdm-contract-wheel"


def contract_files(data: bytes = CONTRACT_WHEEL, version: str = "0.1.0", listed: "str | None" = None) -> dict:
    """撮像側の commit の約束の配布物の置き場（道 → 中身）: 一覧（listed を渡せばその文）と版 version の wheel。"""
    name = f"mirumeai_gdm_inspection_contract-{version}-py3-none-any.whl"
    text = listed if listed is not None else (f"# 一覧\n./{mtb.CONTRACT_HOUSE}/{name} "
                                              f"--hash=sha256:{hashlib.sha256(data).hexdigest()}\n")
    return {mtb.CONTRACT_LIST: text, f"{mtb.CONTRACT_HOUSE}/{name}": data}


class GdmContractTest(Base):
    """撮像側の commit に判定側の約束の配布物の置き場があれば（MirumeAI/GDM-inspection-engine#1308 の後。 #692）、 照らして束に
    写し、 try.json に gdm_contract を書いて形の版を 3 にする。 置き場の無い commit は今のまま。"""

    def test_the_contract_of_the_commit_is_carried(self):
        tree, commit = self.core(mtb.ENGINE, try_files=contract_files())
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        bundle, record = MakesBundleTest.check_common(self, tree, commit, mtb.ENGINE, stdout, schema=3)
        name = "mirumeai_gdm_inspection_contract-0.1.0-py3-none-any.whl"
        files = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        self.assertIn(mtb.CONTRACT_LIST, files)
        self.assertIn(f"{mtb.CONTRACT_HOUSE}/{name}", files)
        self.assertEqual((bundle / mtb.CONTRACT_LIST).read_bytes(), (tree / mtb.CONTRACT_LIST).read_bytes())
        self.assertEqual((bundle / mtb.CONTRACT_HOUSE / name).read_bytes(), CONTRACT_WHEEL)
        self.assertEqual(record["gdm_contract"], {"wheel": name, "version": "0.1.0",
                                                  "wheel_sha256": hashlib.sha256(CONTRACT_WHEEL).hexdigest()})
        self.assertIn("判定側の約束の配布物を載せた束です", (bundle / "README.md").read_text(encoding="utf-8"))

    def test_a_commit_without_the_house_is_as_before(self):
        tree, commit = self.core(mtb.ENGINE)
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        bundle, record = MakesBundleTest.check_common(self, tree, commit, mtb.ENGINE, stdout, schema=1)
        self.assertNotIn("gdm_contract", record)
        self.assertFalse((bundle / mtb.CONTRACT_HOUSE).exists())

    def test_a_house_that_does_not_check_is_refused(self):
        sha = hashlib.sha256(CONTRACT_WHEEL).hexdigest()
        good = contract_files()
        wheel = f"{mtb.CONTRACT_HOUSE}/mirumeai_gdm_inspection_contract-0.1.0-py3-none-any.whl"
        cases = (
            ("wheel の sha256", {**good, wheel: b"other"}, "の sha256 が、 gdm_inspection_contract/requirements.txt と違います"),
            ("版", contract_files(version="0.0.9"), "の版 0.0.9 が、 gdm_inspection.lock.json の GDM の版 0.1.0 と違います"),
            ("一覧の形", contract_files(listed=f"./{wheel} --hash=sha256:{sha.upper()}\n"), "の 1 行だけを持つ形でありません"),
            ("一覧が 2 行", contract_files(listed=f"./{wheel} --hash=sha256:{sha}\n" * 2), "の 1 行だけを持つ形でありません"),
            ("余分なファイル", {**good, f"{mtb.CONTRACT_HOUSE}/extra.txt": "x\n"}, "1 つだけの普通のファイル"),
            ("一覧が無い", {wheel: CONTRACT_WHEEL}, "gdm_inspection_contract/requirements.txt がありません"),
            ("置き場がファイル", {mtb.CONTRACT_HOUSE: "x\n"}, "gdm_inspection_contract が dir でありません"))
        for n, (label, files, words) in enumerate(cases):
            with self.subTest(label):
                tree, commit = self.core(mtb.ENGINE, name=f"e-{n}", try_files=files)
                self.refused(tree, commit, words, out=self.base / f"out-{n}")

    def test_a_wheel_link_is_refused(self):
        tree, _ = self.core(mtb.ENGINE)
        files = contract_files()
        (tree / mtb.CONTRACT_HOUSE).mkdir()
        (tree / mtb.CONTRACT_LIST).write_text(files[mtb.CONTRACT_LIST], encoding="utf-8")
        wheel = next(k for k in files if k.endswith(".whl"))
        (tree / "elsewhere.whl").write_bytes(CONTRACT_WHEEL)
        (tree / wheel).symlink_to("../elsewhere.whl")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "1 つだけの普通のファイル（リンクでない）でありません")


class RefusesBeforeMakingTest(Base):
    """作る前の照らしを 1 つずつ外すと、 何も作らずに止める。"""

    def test_commit_shape(self):
        tree, commit = self.core(mtb.ENGINE)
        code, stdout, stderr = self.run_tool(tree, commit.upper())
        self.assertEqual((code, stdout), (2, ""))
        self.assertFalse(self.out.exists())

    def test_tree_outside_platform_root(self):
        tree, commit = self.core(mtb.ENGINE)
        moved = self.home / "case" / tree.name
        moved.parent.mkdir()
        tree.rename(moved)
        self.refused(moved, commit, "直下の作業ツリー")

    def test_tree_symlink(self):
        tree, commit = self.core(mtb.ENGINE)
        link = self.platform / "link"
        link.symlink_to(tree)
        self.refused(link, commit, "リンク")

    def test_tree_not_top(self):
        tree, commit = self.core(mtb.ENGINE)
        self.refused(tree / "docs", commit, "直下の作業ツリー")

    def test_tree_inside_other_repo(self):
        tree, commit = self.core(mtb.ENGINE)
        g(self.platform, "init", "-q")
        inner = self.platform / "plain"
        inner.mkdir()
        self.refused(inner, commit, "Git の作業ツリーの根")

    def test_tree_not_git_top(self):
        tree, commit = self.core(mtb.ENGINE)
        inner = self.platform / "plain"
        inner.mkdir()
        self.refused(inner, commit, "Git の作業ツリーの根")

    def test_origin_not_core(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "remote", "set-url", "origin", "https://github.com/MirumeAI/other.git")
        self.refused(tree, commit, "origin")

    def test_origin_two_urls(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "remote", "set-url", "--add", "origin", "https://github.com/MirumeAI/other.git")
        self.refused(tree, commit, "origin")

    def test_origin_both_cores(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "remote", "set-url", "--add", "origin", "git@github.com:MirumeAI/GDM-inspection.git")
        self.refused(tree, commit, "origin")

    def test_origin_ssh_form(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "remote", "set-url", "origin", "git@github.com:MirumeAI/GDM-inspection-engine.git")
        code, _, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)

    def test_origin_other_org(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "remote", "set-url", "origin", "https://github.com/someone/GDM-inspection-engine.git")
        self.refused(tree, commit, "origin")

    def test_head_not_commit(self):
        tree, commit = self.core(mtb.ENGINE)
        self.refused(tree, self.c1, "HEAD")

    def test_dirty(self):
        tree, commit = self.core(mtb.ENGINE)
        (tree / "mirumeai_gdm_inspection_engine" / "__init__.py").write_text("X = 2\n", encoding="utf-8")
        self.refused(tree, commit, "commit していない変更")

    def test_not_on_origin(self):
        tree, _ = self.core(mtb.ENGINE)
        local = put(tree, {"mirumeai_gdm_inspection_engine/more.py": "Z = 1\n"}, "手元だけ")
        self.refused(tree, local, "origin の Branch にありません")

    def test_release_tag_commit(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "checkout", "-q", self.c1)
        self.refused(tree, self.c1, "Release のタグ")

    def test_no_ancestor_tag(self):
        tree, commit = self.core(mtb.ENGINE, lightweight_old=False)
        g(tree, "tag", "-d", "v0.1.0")
        self.refused(tree, commit, "祖先に Release のタグ")

    def test_nearest_tag_lightweight(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "tag", "v0.1.1", "HEAD")
        new = put(tree, {"mirumeai_gdm_inspection_engine/more.py": "Z = 1\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "注釈つき")

    def test_two_tags_on_nearest(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "tag", "-a", "v0.1.9", "-m", "v0.1.9", self.c1)
        self.refused(tree, commit, "タグが 2 個")

    def test_two_independent_nearest(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "checkout", "-q", "-b", "side", "HEAD~2")
        side = put(tree, {"side.txt": "s\n"}, "side")
        g(tree, "tag", "-a", "v0.2.0", "-m", "v0.2.0", side)
        g(tree, "checkout", "-q", "main")
        g(tree, "merge", "-q", "--no-ff", "-m", "merge", "side")
        merged = g(tree, "rev-parse", "HEAD")
        g(tree, "update-ref", "refs/remotes/origin/main", merged)
        self.refused(tree, merged, "1 つに決まりません")

    def test_release_record_missing(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "rm", "-q", "releases/v0.1.0.json")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "releases/v0.1.0.json がありません")

    def test_release_record_commit(self):
        tree, commit = self.core(mtb.ENGINE, release={"commit": "9" * 40})
        self.refused(tree, commit, "の commit が、 タグと違います")

    def test_release_record_tag_object(self):
        tree, commit = self.core(mtb.ENGINE, release={"tag_object": "9" * 40})
        self.refused(tree, commit, "の tag_object が、 タグと違います")

    def test_release_record_version(self):
        tree, commit = self.core(mtb.ENGINE, release={"version": "0.1.9"})
        self.refused(tree, commit, "の version が、 タグと違います")

    def test_release_record_sums(self):
        tree, commit = self.core(mtb.ENGINE, release={"sha256sums_sha256": "XYZ"})
        self.refused(tree, commit, "sha256sums_sha256 が 64 桁")

    def test_release_record_wheel_sha(self):
        tree, commit = self.core(mtb.ENGINE, release={"wheel_sha256": None})
        self.refused(tree, commit, "wheel_sha256 が 64 桁")

    def test_release_record_only_in_head(self):
        tree, commit = self.core(mtb.ENGINE)
        g(tree, "update-ref", "-d", "refs/remotes/origin/main")
        g(tree, "update-ref", "refs/remotes/origin/work", commit)
        self.refused(tree, commit, "origin の main がありません")

    def test_pins_missing(self):
        tree, commit = self.core(mtb.ENGINE, try_files={"requirements-build.txt": ""})
        self.refused(tree, commit, "組み立ての道具がありません")

    def test_pins_file_missing(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "rm", "-q", "requirements-build.txt")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "requirements-build.txt が commit にありません")

    def test_pins_shape(self):
        tree, commit = self.core(mtb.ENGINE, try_files={"requirements-build.txt": "setuptools>=64\n"})
        self.refused(tree, commit, "`名前==版` の形")

    def test_engine_core_tool_missing(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "rm", "-q", "scripts/build_wheel.py")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "scripts/build_wheel.py が commit にありません")

    def test_engine_old_lock(self):
        tree, commit = self.core(mtb.ENGINE, try_files={"pdm.lock.json": "{}\n"})
        self.refused(tree, commit, "前の名前の lock")

    def test_engine_env_names_missing(self):
        tree, _ = self.core(mtb.ENGINE)
        g(tree, "rm", "-q", "docs/env_names.tsv")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "docs/env_names.tsv がありません")

    def test_engine_lock_rules(self):
        cases = (
            ({"schema_version": 2, "pdm": PDM_LOCK}, "schema_version 1"),
            ({"schema_version": 1, "pdm": PDM_LOCK, "x": 1}, "schema_version 1"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "extra": "1"}}, "文字だけを持つ形"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "version": 1}}, "文字だけを持つ形"),
            ({"schema_version": 1, "pdm": [PDM_LOCK]}, "文字だけを持つ形"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "version": "0.1.0.dev0", "tag": "v0.1.0.dev0"}}, "X.Y.Z"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "tag": "v0.1.1"}}, "v<version>"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "wheel": "mirumeai_pdm-0.1.0-cp310-cp310-linux_x86_64.whl"}},
             "wheel の名前"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "commit": "b" * 39}}, "commit が 40 桁"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "tag_object": "A" * 40}}, "tag_object が 40 桁"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "wheel_sha256": "d" * 63}}, "wheel_sha256 が 64 桁"),
            ({"schema_version": 1, "pdm": {**PDM_LOCK, "sha256sums_sha256": "g" * 64}}, "sha256sums_sha256 が 64 桁"),
        )
        for n, (lock, words) in enumerate(cases):
            with self.subTest(words=words):
                tree, commit = self.core(mtb.ENGINE, name=f"e-{n}",
                                         try_files={"gdm_inspection.lock.json": json.dumps(lock)})
                self.refused(tree, commit, words)
        tree, commit = self.core(mtb.ENGINE, name="e-bad", try_files={"gdm_inspection.lock.json": "{"})
        self.refused(tree, commit, "を読めません")

    def test_engine_lock_by_the_new_and_the_former_name(self):
        """撮像側の lock の GDM の節が、 新しい名前 gdm_inspection と前の名前 pdm の両方にあって中身が違えば（どちらの向きも）、
        どちらを信じるか決められないので作る前に止める（MirumeAI/.github#591）。 lock の形は、 schema_version 1 と、 どちらか
        一方か両方の節だけを受け、 新しい名前の節も前の名前の節と同じ決まりで照らす。"""
        other = {**PDM_LOCK, "commit": "f" * 40}
        mixed = "の GDM の節が、 新しい名前 gdm_inspection と前の名前 pdm で違います"
        cases = (
            ({"schema_version": 1, "gdm_inspection": PDM_LOCK, "pdm": other}, mixed),
            ({"schema_version": 1, "gdm_inspection": other, "pdm": PDM_LOCK}, mixed),
            ({"schema_version": 1}, "schema_version 1 と GDM の節（gdm_inspection。 前の名前 pdm）だけを持つ形"),
            ({"schema_version": 1, "gdm_inspection": PDM_LOCK, "x": 1}, "schema_version 1 と GDM の節"),
            ({"schema_version": 2, "gdm_inspection": PDM_LOCK}, "schema_version 1 と GDM の節"),
            ({"schema_version": 1, "gdm_inspection": {**PDM_LOCK, "extra": "1"}}, "の GDM の節が version"),
            ({"schema_version": 1, "gdm_inspection": {**PDM_LOCK, "tag": "v0.1.1"}}, "v<version>"),
        )
        for n, (lock, words) in enumerate(cases):
            with self.subTest(n=n, words=words):
                tree, commit = self.core(mtb.ENGINE, name=f"e-{n}",
                                         try_files={"gdm_inspection.lock.json": json.dumps(lock)})
                self.refused(tree, commit, words)

    def test_gdm_link_in_src(self):
        tree, _ = self.core(mtb.GDM)
        os.symlink("/etc/hostname", tree / "src" / "mirumeai_gdm_inspection" / "link.txt")
        new = put(tree, {}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "リンクか submodule")

    def test_gdm_link_outside_src(self):
        tree, _ = self.core(mtb.GDM)
        os.symlink("/etc/hostname", tree / "docs-link")
        new = put(tree, {}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "写せない物", before_build=False)

    def test_gdm_pyproject_missing(self):
        tree, _ = self.core(mtb.GDM)
        g(tree, "rm", "-q", "pyproject.toml")
        new = put(tree, {"x.txt": "x\n"}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "pyproject.toml がありません")

    def test_python_of_another_version(self):
        """組み立ての Python が、 記録から決めた版でなければ止まる（#632）。"""
        tree, commit = self.core(mtb.ENGINE)
        self.py_answer = "3.10.20"
        self.refused(tree, commit, "--python は Python 3.12 にします（3.10.20。 commit の gdm_inspection.lock.json が選ぶ判定側の束"
                                   " v0.1.0 は Python 3.12 の物）")
        tree, commit = self.core(mtb.GDM)
        self.refused(tree, commit, "--python は Python 3.12 にします（3.10.20。 祖先の Release v0.1.0 は Python 3.12 で組んだ物）")

    def test_python_missing(self):
        tree, commit = self.core(mtb.ENGINE)
        code, _, stderr = self.run_tool(tree, commit, None, "--python", str(self.base / "no-python"))
        self.assertEqual(code, 1)
        self.assertIn("Python が見つかりません", stderr)

    def test_out_inside_tree(self):
        tree, commit = self.core(mtb.ENGINE)
        self.refused(tree, commit, "--tree の中", tree / "out")

    def test_out_in_home_outside_platform(self):
        tree, commit = self.core(mtb.ENGINE)
        self.refused(tree, commit, "家の下", self.home / "case" / "wheelhouse" / "try")

    def test_out_in_git_tree(self):
        tree, commit = self.core(mtb.ENGINE)
        other = self.base / "repo"
        other.mkdir()
        g(other, "init", "-q")
        self.refused(tree, commit, "Git の作業ツリーの中", other / "bundles")

    def test_out_symlink(self):
        tree, commit = self.core(mtb.ENGINE)
        real = self.base / "real-out"
        real.mkdir()
        link = self.base / "link-out"
        link.symlink_to(real)
        self.refused(tree, commit, "リンク", link)

    def test_bundle_exists(self):
        tree, commit = self.core(mtb.ENGINE)
        (self.out / f"{mtb.ENGINE}-{commit[:12]}").mkdir(parents=True)
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("既にあります", stderr)
        self.assertEqual(list((self.out / f"{mtb.ENGINE}-{commit[:12]}").iterdir()), [])
        self.assertEqual(self.pins_seen, [], "作る前の照らしの前に組み立てを始めた")


class BuildPythonTest(Base):
    """組み立ての Python の版を記録から決める（#632。 MirumeAI/development-docs#1073 の段 1）: 判定側は祖先の Release の記録
    （build.python と本体の wheel の札）、 撮像側は commit の lock が選ぶ判定側の wheel の札。 受ける版は 3.12（段 1〜段 5 は
    3.10 も受け、 段 6〔#765〕で外した）。"""

    LOCK_312 = {**PDM_LOCK, "wheel": "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl"}

    def made(self, tree: Path, commit: str) -> dict:
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        name = stdout.splitlines()[0].split("=", 1)[1]
        return json.loads((self.out / name / "try.json").read_text(encoding="utf-8"))

    def test_gdm_bundles_of_the_accepted_version(self):
        """判定側: 祖先の Release の記録の版の Python で組み、 作った wheel の札もその版（記録に build.python が無い前の記録は
        本体の wheel の札で決める）。 前の 3.10 の祖先の Release は、 作る前に断る（段 6〔#765〕）。"""
        self.py_answer = "3.10.20"
        for n, build in enumerate(({"python": "3.10.22"}, None)):
            with self.subTest(build=build):
                tree, commit = self.core(mtb.GDM, name=f"g-310-{n}", release={
                    "wheel": "mirumeai_gdm_inspection-0.1.0-cp310-cp310-linux_x86_64.whl", "build": build})
                self.refused(tree, commit, "祖先の Release v0.1.0 は Python 3.10 で組んだ物です（組み立ての Python として受ける版は"
                                           " 3.12）")
        self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
        for n, build in enumerate(({"python": "3.12.16"}, None)):
            with self.subTest(build=build):
                tree, commit = self.core(mtb.GDM, name=f"g-312-{n}", release={
                    "wheel": "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl", "build": build})
                record = self.made(tree, commit)
                self.assertEqual((record["build"]["python"], record["wheel"]),
                                 ("3.12.9", f"mirumeai_gdm_inspection-{VERSION}-cp312-cp312-linux_x86_64.whl"))

    def test_engine_bundles_of_the_accepted_version(self):
        """撮像側: commit の lock が選ぶ判定側の wheel の札の版で組む。 祖先の撮像側の Release の記録の build.python があれば
        同じでなければ止める（依存は祖先の束から入れる）。 3.10 の判定側の wheel を選ぶ lock は下の試験で断る。"""
        lock = {"gdm_inspection.lock.json": json.dumps({"schema_version": 1, "gdm_inspection": self.LOCK_312})}
        tree, commit = self.core(mtb.ENGINE, name="e-mixed", extra=lock, release={"build": {"python": "3.10.20"}})
        self.py_answer = "3.12.9"
        self.refused(tree, commit, "祖先の撮像側の Release v0.1.0 は Python 3.10 で組んだ束で、 commit の gdm_inspection.lock.json"
                                   " が選ぶ判定側の束 v0.1.0 は Python 3.12 の物です（依存は祖先の束から入れるので、 試しの venv を"
                                   "組めません）")
        for n, build in enumerate(({"python": "3.12.9"}, None)):
            with self.subTest(build=build):
                tree, commit = self.core(mtb.ENGINE, name=f"e-312-{n}", extra=lock, release={"build": build})
                self.assertEqual(self.made(tree, commit)["gdm_lock"], self.LOCK_312)

    def test_records_that_do_not_decide_a_version_are_refused(self):
        """祖先の記録の build.python と札が違う・形が違う・どちらも無い・受けない版なら、 作る前に止まる。"""
        cases = (
            ({"build": {"python": "3.10.22"}}, "releases/v0.1.0.json の build.python（3.10）が、 本体の wheel の札（3.12）と違います"),
            ({"build": {"python": "3.12"}, "wheel": None}, "祖先の Release v0.1.0 は Python 3.12 で組んだ物"),
            ({"build": {"python": "py3.12"}}, "releases/v0.1.0.json の build.python が Python の版（X.Y.Z）でありません"),
            ({"build": None, "wheel": None}, "releases/v0.1.0.json から Python の版を読めません"),
            ({"build": None, "wheel": "mirumeai_gdm_inspection-0.1.0-py3-none-any.whl"}, "から Python の版を読めません"),
            ({"build": {"python": "3.11.9"}, "wheel": "mirumeai_gdm_inspection-0.1.0-cp311-cp311-linux_x86_64.whl"},
             "祖先の Release v0.1.0 は Python 3.11 で組んだ物です（組み立ての Python として受ける版は 3.12）"),
            ({"build": {"python": "3.10.22"}, "wheel": "mirumeai_gdm_inspection-0.1.0-cp310-cp310-linux_x86_64.whl"},
             "祖先の Release v0.1.0 は Python 3.10 で組んだ物です（組み立ての Python として受ける版は 3.12）"),
        )
        for n, (release, words) in enumerate(cases):
            with self.subTest(words=words):
                self.py_answer = "3.12.9"
                tree, commit = self.core(mtb.GDM, name=f"g-{n}", release=release)
                if "3.12 で組んだ物" in words:
                    self.py_answer = "3.10.20"
                    words = "--python は Python 3.12 にします（3.10.20。 " + words
                self.refused(tree, commit, words)

    def test_a_python_missing_from_path_says_what_to_install(self):
        """--python を渡さないと PATH の python<版>。 無ければ、 何を入れればよいかを出して作る前に止まる（入れない）。"""
        tree, commit = self.core(mtb.GDM, release={"wheel": "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl",
                                                   "build": {"python": "3.12.16"}})
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e), \
                mock.patch.object(mtb.shutil, "which", lambda n: None):
            code = mtb.main(["--tree", str(tree), "--commit", commit, "--out", str(self.out)])
        self.assertEqual(code, 1)
        self.assertIn("Python 3.12 が見つかりません（PATH に python3.12 が無い。 祖先の Release v0.1.0 は Python 3.12 で組んだ物）。"
                      " この道具は Python を入れません", e.getvalue())
        self.assertEqual(self.pins_seen, [])
        self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
        seen = []

        def which(n):
            seen.append(n)
            return self.answering_python() if n == "python3.12" else None
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(mtb.shutil, "which", which):
            self.assertEqual(mtb.main(["--tree", str(tree), "--commit", commit, "--out", str(self.out)]), 0)
        self.assertIn("python3.12", seen)

    def test_a_built_wheel_of_another_version_is_refused(self):
        """作った判定側の wheel の CPython の版に縛られた abi の札が、 組み立ての版でなければ止まる（束を残さない）。"""
        tree, commit = self.core(mtb.GDM)
        self.gdm_tags = "cp310-cp310-linux_x86_64"
        self.refused(tree, commit, "作った wheel の札が、 組み立ての Python 3.12 の物でありません", before_build=False)

    def test_the_lock_wheel_is_of_an_accepted_python(self):
        """撮像側の lock が選ぶ判定側の wheel の札は、 受ける版（3.12。 3.10 は段 6〔#765〕で外した）の cpXY-cpXY だけ。"""
        for n, tags in enumerate(("cp310-cp310", "cp311-cp311", "cp312-abi3", "cp310-cp312")):
            with self.subTest(tags=tags):
                lock = {**PDM_LOCK, "wheel": f"mirumeai_gdm_inspection-0.1.0-{tags}-linux_x86_64.whl"}
                tree, commit = self.core(mtb.ENGINE, name=f"e-{n}", try_files={
                    "gdm_inspection.lock.json": json.dumps({"schema_version": 1, "gdm_inspection": lock})})
                self.refused(tree, commit, "wheel の名前が版と合いません")


class DepsFromTheCommitLockTest(Base):
    """判定側の commit の依存の lock の Python の版が祖先の Release と違うとき（例: 3.12 に移した commit と 3.10 の祖先の
    Release）、 その版で組み、 依存を commit の lock から取って束に載せる（#642）。 版が同じ・lock が無い commit は今のまま。

    この仕組みは受ける版が 2 つある間だけ働く。 段 6〔#765〕の後の受ける版は 3.12 だけなので、 次の版の移りに残す仕組みとして、
    受ける版を前の移りの 2 つ（3.10・3.12）に替え、 判定側の祖先の Release の既定を 3.10 の束にして試す。"""

    R310 = {"wheel": "mirumeai_gdm_inspection-0.1.0-cp310-cp310-linux_x86_64.whl", "build": {"python": "3.10.22"}}
    R312 = {"wheel": "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl", "build": {"python": "3.12.16"}}
    check_common = MakesBundleTest.check_common

    def setUp(self):
        super().setUp()
        p = mock.patch.object(mtb, "PYTHONS", ((3, 10), (3, 12)))
        p.start()
        self.addCleanup(p.stop)
        self.py_answer, self.gdm_tags = "3.10.20", "cp310-cp310-linux_x86_64"

    def core(self, core: str, **kw) -> "tuple[Path, str]":
        if core == mtb.GDM and kw.get("release") is None:
            kw["release"] = self.R310
        return super().core(core, **kw)

    def lock_core(self, text: str, name: str = "", release: "dict | None" = None) -> "tuple[Path, str]":
        return self.core(mtb.GDM, name=name, release=release, try_files={"requirements-lock.txt": text})

    def test_a_312_commit_on_a_310_release_carries_the_lock_deps(self):
        """3.12 の lock の commit と 3.10 の祖先の Release: 3.12 で組み、 lock の写しと lock の組の wheel を `deps/` に載せ、
        try.json の形の版を 2 にして deps を書く。 祖先の記録（base）は今と同じ。"""
        lock = lock_text(DEPS_312)
        tree, commit = self.lock_core(lock)
        self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        self.assertIn("組み立ての Python 3.12.9（commit の requirements-lock.txt は Python 3.12 の物（祖先の Release v0.1.0 は"
                      " Python 3.10。 依存は commit の lock から取って束に載せる））", stderr)
        bundle, record = self.check_common(tree, commit, mtb.GDM, stdout, schema=2)
        files = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        self.assertEqual(files, sorted(["README.md", "SHA256SUMS", "try.json", "requirements-lock.txt",
                                        f"wheelhouse/mirumeai_gdm_inspection-{VERSION}-cp312-cp312-linux_x86_64.whl",
                                        *(f"deps/{n}" for n in DEPS_312)]))
        for name, data in DEPS_312.items():
            self.assertEqual((bundle / "deps" / name).read_bytes(), data)
        self.assertEqual((bundle / "requirements-lock.txt").read_text(encoding="utf-8"), lock)
        self.assertEqual(record["deps"], {"lock": "requirements-lock.txt", "python": "3.12", "wheels": len(DEPS_312),
                                          "lock_sha256": hashlib.sha256(lock.encode("utf-8")).hexdigest()})
        self.assertEqual(record["build"]["python"], "3.12.9")
        self.assertEqual(self.fetch_seen, [lock.encode("utf-8")])
        self.assertIn("依存を載せた束です", (bundle / "README.md").read_text(encoding="utf-8"))
        self.assertIn("Python 3.12 で作ります", (bundle / "README.md").read_text(encoding="utf-8"))

    def test_a_310_commit_on_a_312_release_carries_the_lock_deps_too(self):
        """逆の向き（3.10 の lock の commit と 3.12 の祖先の Release）も、 lock の版で組んで依存を載せる。"""
        tree, commit = self.lock_core(lock_text(DEPS_310), release=self.R312)
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        _, record = self.check_common(tree, commit, mtb.GDM, stdout, schema=2)
        self.assertEqual((record["deps"]["python"], record["deps"]["wheels"]), ("3.10", 2))

    def test_a_lock_of_the_same_version_or_without_cp_tags_changes_nothing(self):
        """祖先と同じ版の lock・CPython の版に縛られた札の無い lock・lock の無い commit・撮像側の commit の lock は、 今の形
        （形の版 1。 依存を載せず、 取りに行かない）。"""
        pure = {k: v for k, v in DEPS_312.items() if "none-any" in k}
        for n, (core, text, release, answer, tags) in enumerate((
                (mtb.GDM, lock_text(DEPS_310), None, "3.10.20", "cp310-cp310-linux_x86_64"),
                (mtb.GDM, lock_text(DEPS_312), self.R312, "3.12.9", "cp312-cp312-linux_x86_64"),
                (mtb.GDM, lock_text(pure), None, "3.10.20", "cp310-cp310-linux_x86_64"),
                (mtb.GDM, None, None, "3.10.20", "cp310-cp310-linux_x86_64"),
                (mtb.ENGINE, lock_text(DEPS_312), None, "3.12.9", "cp312-cp312-linux_x86_64"))):
            with self.subTest(n=n):
                self.py_answer, self.gdm_tags = answer, tags
                files = {"requirements-lock.txt": text} if text else {}
                tree, commit = self.core(core, name=f"s-{n}", release=release, try_files=files)
                out = self.base / f"out-{n}"
                code, stdout, stderr = self.run_tool(tree, commit, out)
                self.assertEqual(code, 0, stderr)
                bundle = out / stdout.splitlines()[0].split("=", 1)[1]
                record = json.loads((bundle / "try.json").read_text(encoding="utf-8"))
                self.assertEqual(record["schema_version"], 1)
                self.assertNotIn("deps", record)
                self.assertFalse((bundle / "deps").exists() or (bundle / "requirements-lock.txt").exists())
                self.assertEqual(record["build"]["python"], answer)
        self.assertEqual(self.fetch_seen, [])

    def test_the_lock_python_must_be_one_accepted_version(self):
        """lock の札が 2 つの版・受けない版（3.11）なら、 作る前に止まる。"""
        mixed = {**DEPS_312, **{k: v for k, v in DEPS_310.items() if "cp310" in k}}
        mixed.pop("numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl")
        tree, commit = self.lock_core(lock_text(mixed), name="g-mixed")
        self.refused(tree, commit, "commit の requirements-lock.txt の wheel の札に、 Python の版が 2 つあります（3.10・3.12）")
        tree, commit = self.lock_core(lock_text({"numpy-2.2.6-cp311-cp311-manylinux_2_17_x86_64.whl": b"n"}), name="g-311")
        self.refused(tree, commit, "commit の requirements-lock.txt は Python 3.11 の物（祖先の Release v0.1.0 は Python 3.10。"
                                   " 依存は commit の lock から取って束に載せる）です（組み立ての Python として受ける版は 3.10・3.12）")

    def test_a_lock_not_in_the_written_form_is_refused(self):
        """依存を載せるときは、 lock が lock の道具の書く形でなければ、 作る前に止まる（ほかの行・取り先が https でない・組の
        名前と版が wheel の名前と違う・組の行が欠ける・同じ名前が 2 度）。"""
        torch = "torch-2.10.0+cu128-cp312-cp312-manylinux_2_28_x86_64.whl"
        cases = (
            (lock_text(DEPS_312, head="--trusted-host example.invalid"), "行目が、 lock の道具の書く形でありません"),
            (lock_text(DEPS_312, head="--extra-index-url http://example.invalid/simple"), "行目が、 lock の道具の書く形"),
            (lock_text(DEPS_312, head="-e ."), "行目が、 lock の道具の書く形でありません"),
            (lock_text(DEPS_312, head="# x.whl"), "行目が、 lock の道具の書く形でありません"),
            (lock_text(DEPS_312, entry=lambda r: [r[0], r[1].replace("numpy==", "numpy2=="), r[2]]),
             "の名前と版が、 wheel の名前と違います"),
            (lock_text(DEPS_312, entry=lambda r: [r[0], r[1].replace("==2.10.0+cu128", "==2.10.0"), r[2]]),
             f"の名前と版が、 wheel の名前と違います: {torch}"),
            (lock_text(DEPS_312, entry=lambda r: r[:2]), "からの組が"),
            (lock_text(DEPS_312, entry=lambda r: [r[0], r[1][:-2], r[2]]), "からの組が"),
            (lock_text(DEPS_312, entry=lambda r: [r[0], r[1], r[2] + " --hash=sha256:" + "0" * 64]), "からの組が"),
            (lock_text({**DEPS_312, "numpy-2.2.7-cp312-cp312-manylinux_2_17_x86_64.whl": b"n2"}), "同じ名前の組が 2 度あります"),
        )
        for n, (text, words) in enumerate(cases):
            with self.subTest(words=words, n=n):
                self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
                tree, commit = self.lock_core(text, name=f"g-{n}")
                self.refused(tree, commit, words)
        self.assertEqual(self.fetch_seen, [])

    def test_a_lock_that_is_not_a_plain_file_is_refused(self):
        tree, _ = self.core(mtb.GDM)
        os.symlink("requirements.txt", tree / "requirements-lock.txt")
        new = put(tree, {}, "c3")
        g(tree, "update-ref", "refs/remotes/origin/main", new)
        self.refused(tree, new, "commit の requirements-lock.txt が普通のファイルでありません")

    def test_the_fetched_deps_are_checked(self):
        """取った依存が lock の組と 1 対 1 でない（余分・足りない）・sha256 が違う・普通のファイルでなければ、 束を残さずに止まる。"""
        outside = self.base / "outside.whl"
        outside.write_bytes(b"numpy")
        numpy = "numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
        cases = (
            ({**DEPS_312, "extra-1.0-py3-none-any.whl": b"x"}, "1 対 1 でありません（余分 ['extra-1.0-py3-none-any.whl']"),
            ({k: v for k, v in DEPS_312.items() if k != numpy}, f"1 対 1 でありません（余分 []・足りない ['{numpy}']"),
            ({**DEPS_312, numpy: b"changed"}, f"取った依存の sha256 が requirements-lock.txt と違います: {numpy}"),
            ({**DEPS_312, numpy: outside}, f"取った依存が普通のファイルでありません: {numpy}"),
        )
        for n, (files, words) in enumerate(cases):
            with self.subTest(words=words):
                self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
                self.fetch_files = files
                tree, commit = self.lock_core(lock_text(DEPS_312), name=f"g-{n}")
                self.refused(tree, commit, words, before_build=False)

    def test_the_deps_are_fetched_with_hashes_from_the_index_of_the_lock(self):
        """依存を取る命令: 組み立ての venv の pip で、 pip の環境変数と設定を読まず（--isolated）、 lock の hash で照らし、 依存を
        たどらず、 源から組まずに、 lock を -r で渡して dest に取る（取り先は lock の行。 index を命令で替えない）。"""
        work = self.base / "work"
        work.mkdir()
        seen = work / "args.json"
        py = work / "python"
        py.write_text(f"#!{sys.executable}\nimport json, sys\nopen({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n",
                      encoding="utf-8")
        py.chmod(0o755)
        lock = work / "requirements-lock.txt"
        lock.write_text(lock_text(DEPS_312), encoding="utf-8")
        REAL_FETCH_DEPS(py, lock, work / "deps")
        args = json.loads(seen.read_text(encoding="utf-8"))
        self.assertEqual(args[:3], ["-I", "-m", "pip"])
        for flag in ("--isolated", "download", "--require-hashes", "--no-deps", "--only-binary=:all:"):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("-r") + 1], str(lock))
        self.assertEqual(args[args.index("--dest") + 1], str(work / "deps"))
        self.assertFalse([a for a in args if "index" in a or "find-links" in a])


class RefusesTheBuildTest(Base):
    """組み立ての道具の出力と、 作った wheel を照らし、 合わなければ束を残さずに止める。"""

    def test_engine_tool_reports_other_commit(self):
        bad = FAKE_BUILD_WHEEL.replace("commit={commit}", "commit={'0' * 40}")
        tree, commit = self.core(mtb.ENGINE, try_files={"scripts/build_wheel.py": bad})
        self.refused(tree, commit, "commit が違います", before_build=False)

    def test_engine_tool_reports_other_sha(self):
        bad = FAKE_BUILD_WHEEL.replace("sha256={hashlib.sha256(wheel.read_bytes()).hexdigest()}", "sha256={'0' * 64}")
        tree, commit = self.core(mtb.ENGINE, try_files={"scripts/build_wheel.py": bad})
        self.refused(tree, commit, "sha256 が違います", before_build=False)

    def test_engine_tool_fails(self):
        tree, commit = self.core(mtb.ENGINE, try_files={"scripts/build_wheel.py": "import sys\nsys.exit(1)\n"})
        self.refused(tree, commit, "が通りません", before_build=False)

    def test_engine_wheel_has_untracked_content(self):
        bad = FAKE_BUILD_WHEEL.replace("z.writestr(n, (ROOT / n).read_bytes())", "z.writestr(n, b'compiled')")
        tree, commit = self.core(mtb.ENGINE, try_files={"scripts/build_wheel.py": bad})
        self.refused(tree, commit, "commit の木の同じ道のファイルと違います", before_build=False)

    def wheel_case(self, files: dict, name: str = "", meta: "tuple[str, str]" = ("mirumeai-gdm-inspection-engine", VERSION),
                   twice: bool = False) -> str:
        tree, commit = self.core(mtb.ENGINE)
        made = self.base / "made"
        made.mkdir()
        wheel = write_wheel(made / (name or f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl"), files, *meta)
        if twice:
            write_wheel(made / f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-manylinux.whl", files, *meta)
        with self.assertRaises(mtb.Refuse) as cm:
            mtb.check_wheel(wheel, made, tree, commit, mtb.ENGINE)
        return str(cm.exception)

    def good(self) -> dict:
        return {"mirumeai_gdm_inspection_engine/__init__.py": b"X = 1\n"}

    def test_wheel_outside_namespace(self):
        self.assertIn("外の物", self.wheel_case({**self.good(), "other/x.py": b"x"}))

    def test_wheel_not_in_tree(self):
        self.assertIn("同じ道のファイルと違います",
                      self.wheel_case({**self.good(), "mirumeai_gdm_inspection_engine/extra.py": b"x"}))

    def test_wheel_without_init(self):
        self.assertIn("__init__.py がありません",
                      self.wheel_case({"mirumeai_gdm_inspection_engine/web/page.html": b"<p>ok</p>\n"}))

    def test_wheel_metadata_version(self):
        self.assertIn("METADATA", self.wheel_case(self.good(), meta=("mirumeai-gdm-inspection-engine", "9.9.9")))

    def test_wheel_metadata_name(self):
        self.assertIn("METADATA", self.wheel_case(self.good(), meta=("mirumeai-other", VERSION)))

    def test_wheel_name(self):
        self.assertIn("名前が", self.wheel_case(self.good(), name=f"mirumeai_other-{VERSION}-py3-none-any.whl"))

    def test_wheel_duplicate_names(self):
        tree, commit = self.core(mtb.ENGINE)
        made = self.base / "made"
        made.mkdir()
        wheel = write_wheel(made / f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl", self.good(),
                            "mirumeai-gdm-inspection-engine", VERSION)
        with zipfile.ZipFile(wheel, "a") as z, mock.patch("warnings.warn"):
            z.writestr("mirumeai_gdm_inspection_engine/__init__.py", b"X = 1\n")
        with self.assertRaises(mtb.Refuse) as cm:
            mtb.check_wheel(wheel, made, tree, commit, mtb.ENGINE)
        self.assertIn("2 つあります", str(cm.exception))

    def test_wheel_climbs_out_of_record(self):
        self.assertIn("外の物", self.wheel_case(
            {**self.good(), f"mirumeai_gdm_inspection_engine-{VERSION}.dist-info/../../evil.py": b"x"}))

    def test_wheel_without_metadata(self):
        tree, commit = self.core(mtb.ENGINE)
        made = self.base / "made"
        made.mkdir()
        wheel = write_wheel(made / f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl", self.good(),
                            "mirumeai-gdm-inspection-engine", VERSION, metadata=False)
        with self.assertRaises(mtb.Refuse) as cm:
            mtb.check_wheel(wheel, made, tree, commit, mtb.ENGINE)
        self.assertIn("METADATA がありません", str(cm.exception))

    def test_wheel_metadata_two_versions(self):
        tree, commit = self.core(mtb.ENGINE)
        made = self.base / "made"
        made.mkdir()
        wheel = write_wheel(made / f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl", self.good(),
                            "mirumeai-gdm-inspection-engine", VERSION, meta_extra="Version: 9.9.9\n")
        with self.assertRaises(mtb.Refuse) as cm:
            mtb.check_wheel(wheel, made, tree, commit, mtb.ENGINE)
        self.assertIn("METADATA", str(cm.exception))

    def test_two_wheels(self):
        self.assertIn("1 つでありません", self.wheel_case(self.good(), twice=True))

    def test_wheel_good(self):
        tree, commit = self.core(mtb.ENGINE)
        made = self.base / "made"
        made.mkdir()
        wheel = write_wheel(made / f"mirumeai_gdm_inspection_engine-{VERSION}-py3-none-any.whl", self.good(),
                            "mirumeai_gdm_inspection_engine", VERSION)
        self.assertEqual(mtb.check_wheel(wheel, made, tree, commit, mtb.ENGINE), VERSION)

    def test_gdm_build_leaves_nothing(self):
        tree, commit = self.core(mtb.GDM)

        def compiled(py, stage, made):
            return write_wheel(made / f"mirumeai_gdm_inspection-{VERSION}-cp312-cp312-linux_x86_64.whl",
                               {"mirumeai_gdm_inspection/__init__.py": b"\x7fELF"}, "mirumeai-gdm-inspection", VERSION)

        with mock.patch.object(mtb, "build_gdm", compiled):
            self.refused(tree, commit, "同じ道のファイルと違います", before_build=False)

    def test_bundle_removed_when_writing_fails(self):
        tree, commit = self.core(mtb.ENGINE)
        with mock.patch.object(mtb.shutil, "copyfile", side_effect=OSError("書けない")), \
                self.assertRaises(OSError):
            self.run_tool(tree, commit)
        self.assertEqual(list(self.out.iterdir()), [])

    def fake_python(self, wheels: int, code: int = 0) -> Path:
        """`python -m build ... --outdir <made> <stage>` の代わり: made に wheel を `wheels` 個置いて `code` で終わる。"""
        py = self.base / f"fake-python-{wheels}-{code}"
        py.write_text(f"#!{sys.executable}\nimport sys, zipfile\nfrom pathlib import Path\n"
                      "out = Path(sys.argv[sys.argv.index('--outdir') + 1])\n"
                      f"for i in range({wheels}):\n"
                      "    zipfile.ZipFile(out / f'mirumeai_gdm_inspection-0.1.{i}-cp312-cp312-linux_x86_64.whl', 'w').close()\n"
                      f"sys.exit({code})\n", encoding="utf-8")
        py.chmod(0o755)
        return py

    def test_build_gdm_counts_wheels(self):
        stage, made = self.base / "stage", self.base / "made"
        stage.mkdir()
        made.mkdir()
        self.assertEqual(REAL_BUILD_GDM(self.fake_python(1), stage, made).name,
                         "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl")
        for n, py in ((0, self.fake_python(0)), (2, self.fake_python(2))):
            with self.subTest(wheels=n):
                for w in made.glob("*.whl"):
                    w.unlink()
                with self.assertRaises(mtb.Refuse) as cm:
                    REAL_BUILD_GDM(py, stage, made)
                self.assertIn("1 つでありません", str(cm.exception))
        with self.assertRaises(mtb.Refuse) as cm:
            REAL_BUILD_GDM(self.fake_python(1, code=1), stage, made)
        self.assertIn("が通りません", str(cm.exception))


class ToolIdentityTest(unittest.TestCase):
    """記録の `build.tool_commit` は、 道具の置き場の HEAD の中身と道具が同じときだけ書く。"""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        g(self.root, "init", "-q")
        self.tool = self.root / mtb.TOOL
        self.head = put(self.root, {mtb.TOOL: "# 道具\n"}, "道具")

    def test_same(self):
        with mock.patch.object(mtb, "HERE", self.tool):
            self.assertEqual(mtb.tool_identity(), self.head)

    def test_changed(self):
        self.tool.write_text("# 変えた\n", encoding="utf-8")
        with mock.patch.object(mtb, "HERE", self.tool), self.assertRaises(mtb.Refuse):
            mtb.tool_identity()

    def test_not_in_git(self):
        with tempfile.TemporaryDirectory() as td:
            tool = Path(td).resolve() / mtb.TOOL
            tool.parent.mkdir(parents=True)
            tool.write_text("# 道具\n", encoding="utf-8")
            with mock.patch.object(mtb, "HERE", tool), self.assertRaises(mtb.Refuse) as cm:
                mtb.tool_identity()
        self.assertIn("HEAD を読めません", str(cm.exception))

    def test_not_tracked(self):
        other = self.root / "scripts" / "platform" / "copy"
        other.mkdir()
        copy = other / "make_try_bundle.py"
        copy.write_text("# 道具\n", encoding="utf-8")
        with mock.patch.object(mtb, "HERE", copy), self.assertRaises(mtb.Refuse):
            mtb.tool_identity()


class EnvTest(unittest.TestCase):
    """流す命令に、 pip と git の場所と読み方を変える名前を渡さない。"""

    def test_pip_env(self):
        with mock.patch.dict(os.environ, {"PIP_INDEX_URL": "http://x", "_PIP_X": "1", "PYTHONPATH": "/x",
                                          "GIT_DIR": "/x", "KEEP": "1"}):
            env = mtb.pip_env()
        self.assertEqual(env["PIP_CONFIG_FILE"], os.devnull)
        self.assertNotIn("PIP_INDEX_URL", env)
        self.assertNotIn("_PIP_X", env)
        self.assertNotIn("PYTHONPATH", env)
        self.assertNotIn("GIT_DIR", env)
        self.assertEqual(env["KEEP"], "1")

    def test_git_env(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": "/x", "GIT_INDEX_FILE": "/x"}):
            env = mtb.git_env()
        self.assertNotIn("GIT_DIR", env)
        self.assertNotIn("GIT_INDEX_FILE", env)
        self.assertEqual(env["GIT_NO_REPLACE_OBJECTS"], "1")


if __name__ == "__main__":
    unittest.main()
