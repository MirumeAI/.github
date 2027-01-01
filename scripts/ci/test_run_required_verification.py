#!/usr/bin/env python3
"""`run_required_verification.py` が、 workflow と同じ段を流し、 PASS を偽らないことを確かめる。

**merge の前提が、 この道具の「PASS」になる。** 段を黙って飛ばす・落ちた段を
通す・知らない書き方を読み流すと、 確かめていない head が merge される。
手で組み立てていた頃は、 段の抜けと、 PyYAML が無いまま試験が飛ばされた
「OK」が実際に起きた。 見つける側が壊れていないことを、 小さな Repository で
実際に流して確かめる。
"""
from __future__ import annotations

import fcntl
import importlib.util
import io
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)
# 機械の全部の利用者が分け合う置き場（#726）も外す。 流す人の環境にあっても、 試験は本物の置き場の錠を取らない・待たない
# （分け合う置き場の試験は、 試験ごとの一時の置き場を渡す。 SharedPlaceTest）
os.environ.pop("MIRUME_SHARED_DIR", None)

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "run_required_verification.py"
PYVER = "%d.%d" % sys.version_info[:2]
#: 同じ利用者の検査を重ねないロックの置き場を変える環境変数（#219。 道具の LOCK_ENV と同じことを試験で確かめる）
LOCK_ENV = "MIRUME_RV_LOCK_DIR"
#: venv の cache の置き場を変える環境変数（#600。 道具の VENV_CACHE_ENV と同じことを試験で確かめる）
VENV_CACHE_ENV = "MIRUME_RV_VENV_CACHE"
#: 再利用 workflow の製品の job が、 製品の試験と案件の追加の試験の段に渡す正本の根の道の環境変数と、 追加の試験の置き場の
#: 入力と、 その値を段に渡す環境変数（#795。 RW-1-a）
DOT_ENV = "MIRUMEAI_DOT_GITHUB"
EXTRA_INPUT = "product-extra-test-dirs"
EXTRA_ENV = "PRODUCT_EXTRA_TEST_DIRS"

_spec = importlib.util.spec_from_file_location("run_required_verification", RUNNER)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

#: 道具の優先度を下げる関数の本物（#415）。 同じ process で main() を呼ぶ試験が、 試験の process（とその後に流す
#: 道具）の優先度を下げないよう、 試験の中の R._lower_priority は今の値を返すだけの物に替える。 段の process の
#: 優先度は、 道具を別の process で流す試験（DefaultWorkAndNiceTest）で確かめ、 本物は同じ試験が直に呼ぶ
_REAL_LOWER_PRIORITY = R._lower_priority
R._lower_priority = lambda target: (os.nice(0), os.nice(0))


def _git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], capture_output=True, text=True, check=True).stdout.strip()


def _write(r: Path, files: dict) -> None:
    for rel, text in files.items():
        p = r / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text), encoding="utf-8")


def _repo(root: Path, base: dict, change: dict, name: str = "target", main_after: dict | None = None) -> Path:
    """main に base、 枝 pr に change を commit した Repository（main_after は枝の後に main へ足す）。"""
    r = root / name
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _write(r, base)
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "--allow-empty", "-m", "base")
    _git(r, "switch", "-q", "-c", "pr")
    _write(r, change)
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "--allow-empty", "-m", "change")
    if main_after:
        _git(r, "switch", "-q", "main")
        _write(r, main_after)
        _git(r, "add", "-A")
        _git(r, "commit", "-q", "-m", "main moved")
        _git(r, "switch", "-q", "pr")
    return r


def _state(repo: Path) -> tuple:
    return (_git(repo, "status", "--porcelain", "--ignored"), _git(repo, "for-each-ref"),
            _git(repo, "rev-parse", "HEAD"), _git(repo, "config", "--list", "--local"))


def _alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/status").read_text().split("State:")[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")


@unittest.skipIf(R.yaml is None, "PyYAML が要る（CI では先の段で入れる）")
class E2E(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)  # 最後に消す（後で足す片付けは、 先に動く）
        self.root = Path(self._tmp.name)
        self.runs = 0
        # 同じ利用者の検査を重ねないロック（#219）は、 試験ごとの一時の置き場で取る。 本物の利用者の置き場に
        # 触れない（流している本物の検査を待たない・止めない）。 子の process にも渡る（os.environ を写す）
        from unittest import mock
        self.lock_dir = self.root / "lock"
        # venv の cache（#600）も試験ごとの一時の置き場に置く（本物の利用者の cache に作らない・使わない）
        self.venv_cache = self.root / "venv-cache"
        patcher = mock.patch.dict(os.environ, {LOCK_ENV: str(self.lock_dir), VENV_CACHE_ENV: str(self.venv_cache)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_it(self, target: Path, *extra, canonical: Path | None = None, env: dict | None = None):
        self.runs += 1
        self.work = self.root / f"work-{self.runs}"
        cmd = [sys.executable, "-B", str(RUNNER), str(target), "--head", "pr", "--base", "main",
               "--canonical", str(canonical or target), "--canonical-ref", "main",
               "--python", f"{PYVER}={sys.executable}", "--work", str(self.work), *extra]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                              env=dict(os.environ, **(env or {})))

    def wf(self, body: str, name: str = "w.yml") -> dict:
        return {f".github/workflows/{name}": body}

    def assertRefused(self, p, word: str):
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(word, p.stderr)
        self.assertNotIn("job", p.stdout)
        self.assertFalse(self.work.exists(), "止めるときは何も流さない")


class PassAndRecordTest(E2E):

    def test_pass_prints_record_with_counts_and_leaves_source_alone(self):
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              unit:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v4
                  - uses: actions/setup-python@v5
                    with: {{python-version: "{PYVER}"}}
                  - name: 試験
                    run: python -m unittest discover -s tests -v
            """), {"tests/test_a.py": """\
            import unittest
            class T(unittest.TestCase):
                def test_ok(self): pass
                @unittest.skip("見本")
                def test_skip(self): pass
            """})
        before = _state(t)
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(R.RECORD_PASS, p.stdout)
        self.assertIn("試験 2 件・飛ばした試験 1 件", p.stdout)
        self.assertIn(_git(t, "rev-parse", "pr")[:12], p.stdout)
        self.assertIn("を含む: はい", p.stdout)
        self.assertIn("正本と違う", p.stdout, "正本に無い道具で流したことを記録に出す")
        self.assertEqual(before, _state(t), "元の clone を変えてはいけない")

    def test_the_step_logs_carry_the_repository_and_head_for_the_gate_tool(self):
        """段ごとの記録の場所の `summary.json` は、 記録の行の Repository（GitHub の名前の大小のまま）・head・PASS・
        基準・正本の commit を持ち、 門の記録の道具（`gate_record.py`）がこの検査の物と読む。 別の head・別の基準・
        別の正本の commit の検査の物とは読まない（#425。 #427 の Reviewer A の MINOR-1）。"""
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})
        # 門の記録の道具は、 Repository を Pull Request の URL の名前（大小のまま）で照らす。 書く側が大小を変えると
        # 合わなくなるので、 大文字を含む GitHub の URL の origin で流す（取りには行かない）
        slug = "MirumeAI/Sample-Target"
        _git(t, "remote", "add", "origin", f"https://github.com/{slug}.git")
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        gspec = importlib.util.spec_from_file_location("gate_record", HERE / "gate_record.py")
        G = importlib.util.module_from_spec(gspec)
        gspec.loader.exec_module(G)
        line = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        m = G.RECORD.match(line[-1])
        self.assertIsNotNone(m, line)
        self.assertEqual(m["slug"], slug, "記録の行の Repository は、 GitHub の名前の大小のまま")
        logs = Path(G._unshow(G.STEP_LOGS.search(p.stdout)["dir"]))
        self.assertEqual(logs, self.work / "logs")
        head = _git(t, "rev-parse", "pr")
        main = _git(t, "rev-parse", "main")
        self.assertTrue(head.startswith(m["head"]))
        ours = types.SimpleNamespace(slug=slug, head=head)       # 門の記録の道具の ctx（Pull Request の URL の名前）
        fd = os.open(logs, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertIsNone(G._summary_problem(ours, m, fd))
            self.assertIn("head が違う", G._summary_problem(types.SimpleNamespace(slug=slug, head=main), m, fd))
            self.assertIn("Repository が違う",
                          G._summary_problem(types.SimpleNamespace(slug=slug.lower(), head=head), m, fd))
            for key, other in (("base", head[:12]), ("canon", "0" * 12)):
                shifted = G.RECORD.match(line[-1][:m.start(key)] + other + line[-1][m.end(key):])
                self.assertEqual(shifted[key], other)
                self.assertIn("記録の行と違う", G._summary_problem(ours, shifted, fd))
        finally:
            os.close(fd)

    def test_python_of_the_workflow_is_used_in_a_fresh_venv(self):
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v4
                  - uses: actions/setup-python@v5
                    with: {{python-version: "{PYVER}"}}
                  - run: |
                      python -c "import sys; assert sys.prefix != sys.base_prefix, 'venv でない'"
                      test "$(python -c 'import sys; print(*sys.version_info[:2], sep=".")')" = "{PYVER}"
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_head_without_base_is_marked_in_the_record(self):
        t = _repo(self.root, {**self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), **self.wf("""\
            on: {pull_request: {paths: ["docs/**"]}}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
            """, name="docs.yml")}, {"src/a.py": "x"}, main_after={"docs/new.md": "x"})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("を含む: いいえ", p.stdout)
        self.assertIn("main を取り込んで流し直して", p.stdout)
        # main の側の変更（docs/）は、 この PR の変更に数えない（merge-base からの差）
        self.assertIn("docs.yml（paths に合う変更が無い）", p.stdout)


def _fake_venv(path: Path) -> Path:
    """venv の形の小さな木（python は今の interpreter へのリンク。 写した先でも venv として動く）。 道 path を作った時の道に持つ。"""
    real = os.path.realpath(sys.executable)
    lib = path / "lib" / f"python{PYVER}" / "site-packages"
    (lib / "__pycache__").mkdir(parents=True)
    (path / "bin").mkdir()
    (path / "bin" / "python").symlink_to(real)
    (path / "lib64").symlink_to("lib")
    (path / "pyvenv.cfg").write_text(f"home = {os.path.dirname(real)}\ninclude-system-site-packages = false\n"
                                     f"command = {real} -m venv {path}\n", encoding="utf-8")
    (path / "bin" / "pip").write_text(f"#!{path}/bin/python\nimport sys\n", encoding="utf-8")
    (path / "bin" / "pip").chmod(0o755)
    (path / "bin" / "activate").write_text(f'VIRTUAL_ENV="{path}"\nexport VIRTUAL_ENV\n', encoding="utf-8")
    (path / "bin" / "tool").write_bytes(b"\x7fELF" + os.fsencode(str(path)) + b"\0bin")   # 頭の行の無い物は替えない
    (lib / "mod.py").write_text("X = 1\n", encoding="utf-8")
    (lib / "secret.cfg").write_text("mode\n", encoding="utf-8")
    (lib / "secret.cfg").chmod(0o600)
    (lib / "__pycache__" / "mod.cpython.pyc").write_bytes(b"old " + os.fsencode(str(path)))
    return path


class VenvCacheLinesTest(unittest.TestCase):
    """**venv の cache に使う install の行は、 決まった形の物だけ**（#600）。 shell や pip が違って読みうる形（展開・引用の外の
    記号・道・URL・入れる物を変える旗）は使わず、 段の先頭の行だけを使う。"""

    def test_the_leading_install_lines_of_the_cores_are_read(self):
        engine = ("python -m pip install --quiet -r requirements.txt \\\n"
                  "  -r .claude/skills/mirumeai-docs/scripts/requirements.txt -r requirements-build.txt httpx cryptography\n"
                  "python scripts/ci/mutation_check.py --part 1/16\n")
        self.assertEqual(R._vc_install_lines(engine), [[
            "python", "-m", "pip", "install", "--quiet", "-r", "requirements.txt", "-r",
            ".claude/skills/mirumeai-docs/scripts/requirements.txt", "-r", "requirements-build.txt", "httpx",
            "cryptography"]])
        gdm = ('# 注釈\n\npython -m pip install --quiet -c scripts/ci/constraints.txt opencv-python-headless numpy\n'
               'python -m pip install --quiet "setuptools>=70.1" \'uvicorn[standard]==0.40.0\'\npython -m unittest x\n')
        self.assertEqual(R._vc_install_lines(gdm), [
            ["python", "-m", "pip", "install", "--quiet", "-c", "scripts/ci/constraints.txt", "opencv-python-headless",
             "numpy"],
            ["python", "-m", "pip", "install", "--quiet", "setuptools>=70.1", "uvicorn[standard]==0.40.0"]])
        self.assertEqual(R._vc_install_lines("python3 -m pip install --quiet --no-index pip"),
                         [["python3", "-m", "pip", "install", "--quiet", "--no-index", "pip"]])

    def test_lines_after_another_line_are_not_read(self):
        text = "python -m pip install ruff\npython -m ruff check .\npython -m pip install cryptography\n"
        self.assertEqual(R._vc_install_lines(text), [["python", "-m", "pip", "install", "ruff"]])
        self.assertEqual(R._vc_install_lines("echo x\npython -m pip install ruff\n"), [])

    def test_shapes_that_the_shell_or_pip_could_read_differently_are_not_used(self):
        for line in ("python -m pip install --quiet $(grep -E '^PyYAML==' requirements.txt)",
                     'python -m pip install "$PKG"', "python -m pip install `cat x`", "python -m pip install numpy>=1",
                     "python -m pip install numpy*", "python -m pip install -e .", "python -m pip install ./pkg",
                     "python -m pip install git+https://example.invalid/x.git", "python -m pip install 'x @ https://e.invalid/x'",
                     "python -m pip install -U x", "python -m pip install --upgrade x", "python -m pip install --index-url u x",
                     "python -m pip install x; echo y", "python -m pip install x && echo y", "python -m pip install a'b'",
                     "python -m pip install -r /abs/req.txt", "python -m pip install -r ../req.txt", "python -m pip install",
                     "python -m pip install -r", "pip install x", "python -m pip download x", "python -m pip install ~/x",
                     "python -m pip install 'x' \\\n  y", "PIP_INDEX_URL=u python -m pip install x"):
            with self.subTest(line=line):
                self.assertEqual(R._vc_install_lines(line + "\n"), [])


class VenvCacheFilesAndKeyTest(unittest.TestCase):
    """**鍵は、 入れる物（Python・行の語・-r と -c が読むファイルの中身・作業の dir・環境変数）で決まる**（#600）。 変われば
    鍵が変わり、 作り直す。 job ごとに違う道は伏せ、 同じ物は同じ鍵になる。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name) / "ws"
        (self.ws / "sub").mkdir(parents=True)
        _write(self.ws, {"requirements.txt": "# 注釈\nnumpy==2.2.6  # 版\n-r sub/more.txt\n--constraint c.txt\n"
                                             'opencv-python==4.13.0.90; sys_platform == "linux"\nuvicorn[standard]==0.40.0\n',
                         "sub/more.txt": "httpx\n", "c.txt": "numpy<3\n"})
        self.lines = R._vc_install_lines("python -m pip install -q -r requirements.txt cryptography\n")

    def test_files_and_nested_files_are_hashed(self):
        files = R._vc_files(self.lines, self.ws, self.ws)
        self.assertEqual([f[0] for f in files], ["requirements.txt", "sub/more.txt", "c.txt"])
        before = R._vc_files(self.lines, self.ws, self.ws)
        (self.ws / "sub" / "more.txt").write_text("httpx==0.28.1\n", encoding="utf-8")
        after = R._vc_files(self.lines, self.ws, self.ws)
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1], "入れ子のファイルの中身も鍵に入れる")

    def test_files_that_pip_could_read_differently_are_refused(self):
        outside = Path(self._tmp.name) / "outside.txt"
        outside.write_text("numpy\n", encoding="utf-8")
        for text in ("-e .\n", "--index-url https://e.invalid/simple\n", "numpy==${V}\n", "x @ https://e.invalid/x.whl\n",
                     "./local\n", "https://e.invalid/x.whl\n", "-r ../outside.txt\n", "-r missing.txt\n", "numpy --hash=sha256:00\n"):
            with self.subTest(text=text):
                (self.ws / "requirements.txt").write_text(text, encoding="utf-8")
                self.assertIsNone(R._vc_files(self.lines, self.ws, self.ws))
        (self.ws / "requirements.txt").unlink()
        (self.ws / "requirements.txt").symlink_to(outside)
        self.assertIsNone(R._vc_files(self.lines, self.ws, self.ws), "symlink は辿らない")

    def test_the_key_changes_with_what_is_installed(self):
        ident = {"interp": "/x/python3.10", "real": "/x/python3.10", "size": 1, "mtime_ns": 2, "info": ["3.10.1"]}
        files = R._vc_files(self.lines, self.ws, self.ws)
        env = [["MIRUMEAI_DOT_GITHUB", "<job>/ws/.d"]]
        key = R._vc_key("deps", ident, self.lines, files, ".", env)
        self.assertRegex(key, r"^[0-9a-f]{32}$")
        self.assertEqual(key, R._vc_key("deps", dict(ident), [list(x) for x in self.lines], [list(f) for f in files], ".",
                                        [list(e) for e in env]))
        changed_files = [[files[0][0], "0" * 64], *files[1:]]
        for other in (R._vc_key("base", ident, self.lines, files, ".", env),
                      R._vc_key("deps", dict(ident, info=["3.10.2"]), self.lines, files, ".", env),
                      R._vc_key("deps", dict(ident, mtime_ns=3), self.lines, files, ".", env),
                      R._vc_key("deps", ident, [self.lines[0] + ["httpx"]], files, ".", env),
                      R._vc_key("deps", ident, self.lines, changed_files, ".", env),
                      R._vc_key("deps", ident, self.lines, files, "sub", env),
                      R._vc_key("deps", ident, self.lines, files, ".", [["PIP_INDEX_URL", "u"]])):
            self.assertNotEqual(key, other)

    def test_the_job_dir_is_hidden_and_the_values_of_the_tool_are_left_out(self):
        def env(job):
            return {"MIRUMEAI_DOT_GITHUB": f"{job}/ws/.d", "HOME": f"{job}/home", "TMPDIR": f"{job}/temp",
                    "GITHUB_SHA": "a" * 40 if "1" in job else "b" * 40, "OMP_NUM_THREADS": "1" if "1" in job else "4",
                    "PATH": f"{job}/venv/bin:/usr/bin", "PIP_CACHE_DIR": "/c/pip",
                    R.LOAD_ENV: f"{Path(job).parent}/logs/{R.LOAD_FILE}"}   # 検査ごとの測りのファイル（#607）
        one = R._vc_env(env("/w/1/job-01"), Path("/w/1/job-01"))
        self.assertEqual(one, R._vc_env(env("/w/2/job-05"), Path("/w/2/job-05")))
        self.assertEqual(one, [["MIRUMEAI_DOT_GITHUB", "<job>/ws/.d"], ["PIP_CACHE_DIR", "/c/pip"]])


class VenvCacheCopyTest(unittest.TestCase):
    """**cache の venv は、 写しながら一覧と照らし、 job の道に替えて新しいファイルとして写す**（#600）。 違う物は写さず、
    `__pycache__` は写さず、 job が写しを変えても cache は変わらない。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.src = _fake_venv(self.root / "t-x" / "v")
        self.manifest = R._vc_manifest(self.src)
        self.dst = self.root / "job-01" / "venv-x"
        self.dst.parent.mkdir()

    def copy(self):
        return R._vc_copy(self.src, self.manifest, str(self.src), self.dst)

    def test_the_copy_points_at_the_job_and_skips_the_compiled_files(self):
        self.assertIsNone(self.copy())
        self.assertEqual((self.dst / "bin" / "pip").read_text(encoding="utf-8").splitlines()[0], f"#!{self.dst}/bin/python")
        self.assertIn(f'VIRTUAL_ENV="{self.dst}"', (self.dst / "bin" / "activate").read_text(encoding="utf-8"))
        self.assertIn(f"-m venv {self.dst}", (self.dst / "pyvenv.cfg").read_text(encoding="utf-8"))
        self.assertEqual((self.dst / "bin" / "tool").read_bytes(), (self.src / "bin" / "tool").read_bytes(),
                         "頭の行の無い物は替えない")
        site = self.dst / "lib" / f"python{PYVER}" / "site-packages"
        self.assertFalse((site / "__pycache__").exists(), "作った時の道を持つ __pycache__ は写さない")
        self.assertEqual(os.readlink(self.dst / "lib64"), "lib")
        self.assertEqual(stat.S_IMODE(os.stat(site / "secret.cfg").st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.dst / "bin" / "pip").st_mode), 0o755)

    def test_the_job_changes_only_its_copy(self):
        self.assertIsNone(self.copy())
        site = self.dst / "lib" / f"python{PYVER}" / "site-packages"
        self.assertNotEqual(os.stat(site / "mod.py").st_ino,
                            os.stat(self.src / "lib" / f"python{PYVER}" / "site-packages" / "mod.py").st_ino)
        with open(site / "mod.py", "a", encoding="utf-8") as f:
            f.write("Y = 2\n")
        (site / "new.py").write_text("", encoding="utf-8")
        (self.dst / "bin" / "activate").unlink()
        self.assertEqual(R._vc_manifest(self.src), self.manifest, "job が写しを変えても cache は変わらない")

    def test_a_changed_or_added_or_missing_file_is_not_copied(self):
        site = self.src / "lib" / f"python{PYVER}" / "site-packages"
        for name, change, undo in (
                ("中身", lambda: (site / "mod.py").write_text("X = 2\n", encoding="utf-8"),
                 lambda: (site / "mod.py").write_text("X = 1\n", encoding="utf-8")),
                ("足した物", lambda: (site / "extra.py").write_text("", encoding="utf-8"),
                 lambda: (site / "extra.py").unlink()),
                ("消した物", lambda: (site / "secret.cfg").rename(self.root / "keep.cfg"),
                 lambda: (self.root / "keep.cfg").rename(site / "secret.cfg")),
                ("mode", lambda: (site / "secret.cfg").chmod(0o644), lambda: (site / "secret.cfg").chmod(0o600)),
                ("リンクの先", lambda: ((self.src / "lib64").unlink(), (self.src / "lib64").symlink_to("bin")),
                 lambda: ((self.src / "lib64").unlink(), (self.src / "lib64").symlink_to("lib")))):
            with self.subTest(name=name):
                change()
                try:
                    self.assertIsNotNone(self.copy())
                    self.assertFalse(os.path.lexists(self.dst), "違う物を写したら、 写した物を消す")
                finally:
                    undo()
        self.assertIsNone(self.copy(), "戻せば写せる")


class VenvCacheLifecycleTest(unittest.TestCase):
    """**無い・古い・壊れた cache は作り直し、 同じ鍵は 1 つの job だけが作り、 古い物と多すぎる物は消す**（#600）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.vc = {"root": self.root / "cache"}
        self.vc["root"].mkdir(mode=0o700)
        self.fh = open(self.root / "step.log", "wb")
        self.addCleanup(self.fh.close)
        self.made = 0
        self.key = "a" * 32

    def make(self, venv: Path) -> bool:
        self.made += 1
        _fake_venv(venv)
        return True

    def obtain(self, n: int, key: "str | None" = None, make=None) -> str:
        dst = self.root / f"job-{n}" / "venv"
        dst.parent.mkdir(exist_ok=True)
        return R._vc_obtain(self.vc, key or self.key, make or self.make, dst, self.fh,
                            [R._Limit(R.LoadMeter(1), 60.0, "段")], {})

    def entry(self, key: "str | None" = None) -> Path:
        return self.vc["root"] / (key or self.key)

    def test_it_is_made_once_and_then_copied(self):
        self.assertEqual(self.obtain(1), "built")
        self.assertEqual(self.obtain(2), "hit")
        self.assertEqual(self.made, 1)
        self.assertTrue((self.root / "job-2" / "venv" / "bin" / "pip").is_file())
        self.assertEqual([p.name for p in self.vc["root"].iterdir() if p.is_dir()], [self.key], "作る途中の置き場を残さない")

    def test_an_old_venv_is_made_again(self):
        self.obtain(1)
        meta = json.loads((self.entry() / "meta.json").read_text(encoding="utf-8"))
        meta["built"] = time.time() - R.VENV_CACHE_TTL - 1
        (self.entry() / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        self.assertEqual(self.obtain(2), "rebuilt")
        self.assertEqual(self.made, 2)

    def test_a_broken_venv_is_thrown_away_and_made_again(self):
        self.obtain(1)
        mod = self.entry() / "v" / "lib" / f"python{PYVER}" / "site-packages" / "mod.py"
        mod.write_text("X = 9\n", encoding="utf-8")
        self.assertEqual(self.obtain(2), "rebuilt")
        self.assertEqual(self.made, 2)
        self.assertEqual(mod.read_text(encoding="utf-8"), "X = 1\n")
        self.assertIn("壊れているので捨てて作り直します", (self.root / "step.log").read_text(encoding="utf-8"))

    def test_a_failed_make_leaves_nothing_and_falls_back(self):
        self.assertEqual(self.obtain(1, make=lambda venv: False), "fallback")
        self.assertEqual(list(self.vc["root"].iterdir()), [self.vc["root"] / f"{self.key}.lock"])
        self.assertFalse(os.path.lexists(self.root / "job-1" / "venv"))

    def test_the_cache_is_not_changed_by_the_job(self):
        self.obtain(1)
        self.obtain(2)
        site = self.root / "job-2" / "venv" / "lib" / f"python{PYVER}" / "site-packages"
        (site / "mod.py").write_text("X = 3\n", encoding="utf-8")
        (site / "planted.py").write_text("", encoding="utf-8")
        stored = json.loads((self.entry() / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(R._vc_manifest(self.entry() / "v"), stored)
        self.assertEqual(self.obtain(3), "hit")

    def test_a_job_waits_for_another_that_makes_it(self):
        fd = R._vc_lock(self.vc["root"], self.key)
        fcntl.flock(fd, fcntl.LOCK_EX)

        def other():
            time.sleep(1.5)
            R._vc_build(self.vc["root"], self.key, self.make, {})
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        t = threading.Thread(target=other)
        t.start()
        try:
            self.assertEqual(self.obtain(1, make=lambda venv: self.fail("待たずに作った")), "hit")
        finally:
            t.join()

    def test_a_job_that_waited_for_a_failed_make_does_not_make_it_again(self):
        fd = R._vc_lock(self.vc["root"], self.key)
        fcntl.flock(fd, fcntl.LOCK_EX)
        threading.Timer(1.5, lambda: (fcntl.flock(fd, fcntl.LOCK_UN), os.close(fd))).start()
        self.assertEqual(self.obtain(1, make=lambda venv: self.fail("作り直した")), "fallback")
        self.assertIn("ほかの job が作れなかった", (self.root / "step.log").read_text(encoding="utf-8"))

    def test_old_and_extra_venvs_are_removed_but_not_those_in_use(self):
        keys = [f"{i:032x}" for i in range(1, 7)]
        for i, k in enumerate(keys):
            self.assertIsNone(R._vc_build(self.vc["root"], k, self.make, {}))
            lock = self.vc["root"] / f"{k}.lock"
            lock.touch()
            os.utime(lock, (time.time() - 100 + i, time.time() - 100 + i))      # 後の物ほど新しく使った
        meta = json.loads((self.entry(keys[5]) / "meta.json").read_text(encoding="utf-8"))
        meta["built"] = time.time() - R.VENV_CACHE_TTL - 1                     # いちばん新しく使ったが、 古い
        (self.entry(keys[5]) / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        busy = R._vc_lock(self.vc["root"], keys[0])                              # いちばん前に使ったが、 使っている
        fcntl.flock(busy, fcntl.LOCK_SH)
        (self.vc["root"] / "t-left").mkdir()
        os.utime(self.vc["root"] / "t-left", (0, 0))
        try:
            with mock.patch.object(R, "VENV_CACHE_KEEP", 3):
                R._vc_prune(self.vc["root"], keys[1])
        finally:
            os.close(busy)
        left = sorted(p.name for p in self.vc["root"].iterdir() if p.is_dir())
        self.assertEqual(left, sorted([keys[0], keys[1], keys[3], keys[4]]),
                         "古い物・多すぎる物（使った時の古い順）を消し、 使っている物と作った物は残す")


class VenvCacheTest(E2E):
    """**検査の job は、 cache の venv を写して流れ、 段の命令と結果と記録の行は変わらない**（#600）。 入れる物が変われば
    作り直し、 job が venv を変えても cache は変わらず、 `--no-venv-cache` なら今までどおり作る。"""

    WF = f"""\
        on: pull_request
        jobs:
          j:
            runs-on: ubuntu-latest
            steps:
              - uses: actions/checkout@v4
              - uses: actions/setup-python@v5
                with: {{python-version: "{PYVER}"}}
              - name: 入れて試す
                run: |
                  python -m pip install --quiet --no-index -r requirements.txt
                  python -c "import sys, pip; assert sys.prefix != sys.base_prefix and sys.prefix == '$VIRTUAL_ENV'"
                  echo job > "$VIRTUAL_ENV/planted_by_job.txt"
                  printf x >> "$VIRTUAL_ENV/bin/activate"
              - name: 後の段
                run: python -m pip install --quiet --no-index pip
        """

    def entries(self) -> dict:
        root = self.venv_cache
        return {p.name: json.loads((p / "manifest.json").read_text(encoding="utf-8"))
                for p in root.iterdir() if p.is_dir() and R._VC_KEY.fullmatch(p.name)} if root.is_dir() else {}

    def step_log(self) -> str:
        """この回の段の記録の全部。"""
        return "".join(p.read_text(encoding="utf-8") for p in sorted((self.work / "logs").glob("*/*.log")))

    def test_the_second_run_copies_and_a_new_requirement_makes_a_new_one(self):
        t = _repo(self.root, self.wf(self.WF), {"requirements.txt": "pip\n"})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("venv の cache: 使います", p.stdout)
        self.assertIn("元の venv は 写した 0・作った 1", p.stdout)
        self.assertIn("依存を入れた venv は 写した 0・作った 1", p.stdout)
        record = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1)
        self.assertNotIn("cache", record[0], "記録の行は変えない")
        first = self.entries()
        self.assertEqual(len(first), 2)

        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("元の venv は 写した 1・作った 0", p.stdout)
        self.assertIn("依存を入れた venv は 写した 1・作った 0", p.stdout)
        self.assertIn("venv の cache: 写した（鍵", self.step_log())
        for name, manifest in self.entries().items():
            self.assertEqual(R._vc_manifest(self.venv_cache / name / "v"), manifest, "job が venv を変えても cache は変わらない")
            self.assertNotIn("planted_by_job.txt", manifest)

        _write(t, {"requirements.txt": "pip  # 同じ物でも、 中身が変われば作り直す\n"})
        _git(t, "commit", "-q", "-am", "requirements")
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("元の venv は 写した 1・作った 0", p.stdout)
        self.assertIn("依存を入れた venv は 写した 0・作った 1", p.stdout)
        self.assertEqual(len(self.entries()), 3)

    def test_without_the_cache_the_venv_is_made_as_before(self):
        t = _repo(self.root, self.wf(self.WF), {"requirements.txt": "pip\n"})
        p = self.run_it(t, "--no-venv-cache")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("venv の cache: 使いません（--no-venv-cache）", p.stdout)
        self.assertNotIn("venv の cache（#600）", p.stdout)
        self.assertFalse(self.venv_cache.exists(), "cache を作らない")
        self.assertNotIn("venv の cache", self.step_log())

    def test_a_cache_place_that_others_can_use_is_not_used(self):
        self.venv_cache.mkdir(mode=0o755)
        self.venv_cache.chmod(0o755)
        t = _repo(self.root, self.wf(self.WF), {"requirements.txt": "pip\n"})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("この利用者だけの dir〔700〕ではありません", p.stdout)
        self.assertEqual(list(self.venv_cache.iterdir()), [], "使わない置き場に作らない")
        self.assertEqual(stat.S_IMODE(self.venv_cache.stat().st_mode), 0o755, "権限は変えない")


class WorkDirIsPrivateTest(E2E):
    """**作業の場所は本人だけが読める形**（#231）。 中に検査する Repository の clone・venv・仮の HOME が入る。"""

    WF = """\
        on: pull_request
        jobs:
          j:
            runs-on: ubuntu-latest
            steps:
              - uses: actions/checkout@v4
              - name: ok
                run: echo ok
        """

    def _run_at(self, work: Path):
        t = _repo(self.root, self.wf(self.WF), {}, name=f"target-{work.name}")
        old = os.umask(0o002)       # グループに書ける umask でも、 作る場所は 700 になる
        try:
            return self.run_it(t, "--work", str(work))   # 後の --work が先の物に勝つ
        finally:
            os.umask(old)

    def test_new_work_is_made_private_even_under_setgid_parent(self):
        parent = self.root / "shared"
        parent.mkdir()
        os.chmod(parent, 0o2775)    # 上のフォルダの setgid と群の権限を、 新しい dir が受け継がない
        work = parent / "w"
        p = self._run_at(work)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(stat.S_IMODE(work.stat().st_mode) & 0o7077, 0, oct(work.stat().st_mode))
        self.assertEqual(stat.S_IMODE(parent.stat().st_mode), 0o2775, "既にある上のフォルダの権限は変えない（#264）")

    def test_existing_work_open_to_group_or_others_is_refused_without_changing_it(self):
        for mode in (0o770, 0o705, 0o701, 0o710):      # グループだけ・others だけのどちらでも止める
            with self.subTest(mode=oct(mode)):
                work = self.root / f"open-{mode:o}"
                work.mkdir()
                os.chmod(work, mode)
                p = self._run_at(work)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn("グループか others の権限", p.stderr)
                self.assertEqual(stat.S_IMODE(work.stat().st_mode), mode, "権限は変えない")
                self.assertEqual(list(work.iterdir()), [], "止めるときは何も置かない")

    def test_new_work_under_missing_parents_is_made_private(self):
        """足りない上のフォルダも、 umask と上のフォルダの setgid によらず 700 で作る。 既にある物の権限は変えない（#264）。"""
        top = self.root / "group-top"
        top.mkdir()
        os.chmod(top, 0o2775)
        work = top / "not" / "yet" / "w"                # 上のフォルダもまだ無い
        p = self._run_at(work)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for d in (work, top / "not" / "yet", top / "not"):
            with self.subTest(dir=str(d.relative_to(self.root))):
                self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700, oct(d.stat().st_mode))
        self.assertEqual(stat.S_IMODE(top.stat().st_mode), 0o2775, "既にある上のフォルダの権限は変えない")

    def test_missing_parents_are_made_even_when_umask_removes_reading(self):
        """umask が本人の読みと実行を外しても、 作った上のフォルダを先に 700 にしてから下を作る（#264）。 その
        umask では clone を置けないので、 作るところだけを直に呼ぶ。"""
        work = self.root / "strict" / "deep" / "w"
        old = os.umask(0o577)                           # mkdir の 700 が 200 になる（下を作れない）
        try:
            self.assertIsNone(R._claim_work(work))
        finally:
            os.umask(old)
        for d in (work, work.parent, work.parent.parent):
            with self.subTest(dir=str(d.relative_to(self.root))):
                self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700, oct(d.stat().st_mode))

    def _assert_cannot_make(self, p, wanted: str, path: Path):
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(wanted, p.stderr)
        self.assertIn(f"（{path}: ", p.stderr, "作れなかった道を、 理由の前に出す")
        self.assertNotIn("道具の中の誤り", p.stderr)
        self.assertNotIn("結果:", p.stdout, "何も流さない")
        self.assertNotRegex(p.stdout, r"の job \S+: ", "job を流していない")

    def test_a_file_on_the_way_to_work_stops_with_the_path_and_reason(self):
        """上の道にファイルがあると、 上のフォルダを作れない。 「道具の中の誤り」でなく、 道と理由を出して止める（#243）。"""
        blocker = self.root / "a-file"
        blocker.write_text("x", encoding="utf-8")
        # ファイルが親そのもの・もっと上（名前は試験の Repository の名前にもなるので分ける）。 作れなかった道は、
        # 親そのものならそのファイル、 もっと上ならファイルの下に作ろうとした道
        for work, path in ((blocker / "w1", blocker), (blocker / "deeper" / "w2", blocker / "deeper")):
            with self.subTest(work=str(work.relative_to(self.root))):
                p = self._run_at(work)
                self._assert_cannot_make(p, "の上のフォルダを作れません", path)
        self.assertEqual(blocker.read_text(encoding="utf-8"), "x", "ファイルは変えない")

    def test_line_breaking_chars_in_work_are_escaped_in_the_last_line(self):
        """終わりの行（段ごとの記録）の道も、 行を崩す字と `\\` を escape して出す。 結果の行の後に、 記録の行に
        似た行を作らない（#252。 PR #251 の Reviewer B の MINOR-3）。"""
        parent = self.root / "e\u2028f\\g"
        parent.mkdir()
        p = self._run_at(parent / "w")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("\u2028", p.stdout, "生の行を崩す字を出さない")
        last = [ln for ln in p.stdout.split("\n") if ln.startswith("段ごとの記録: ")]
        self.assertEqual(last, [f"段ごとの記録: {self.root}/e\\u2028f\\\\g/w/logs"])
        self.assertTrue((parent / "w" / "logs" / "summary.json").is_file())

    def test_line_breaking_chars_in_work_are_escaped_in_the_stop_line(self):
        """止めの行の `--work` の道と作れなかった道は、 どちらも行を崩す字を escape して出す（#243。 PR #251 の Reviewer A・B）。"""
        blocker = self.root / "a\u2028b"
        blocker.write_text("x", encoding="utf-8")
        p = self._run_at(blocker / "w5")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("の上のフォルダを作れません", p.stderr)
        self.assertNotIn("\u2028", p.stderr, "生の行を崩す字を出さない")
        self.assertEqual(p.stderr.count("a\\u2028b"), 2, "--work の道と作れなかった道の 2 か所で escape する")
        used = self.root / "c\u2028d"              # 既にある使えない作業の場所（ロックの前の照らしで止まる）
        used.mkdir()
        os.chmod(used, 0o700)
        (used / "keep.txt").write_text("前の結果", encoding="utf-8")
        p = self._run_at(used)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("空ではありません", p.stderr)
        self.assertNotIn("\u2028", p.stderr, "生の行を崩す字を出さない")
        self.assertIn("c\\u2028d", p.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root は書けない dir にも書ける")
    def test_unwritable_parent_stops_with_the_path_and_reason(self):
        """本人が書けない上のフォルダ。 上のフォルダを作るところでも、 作業の場所を作るところでも、 道と理由を出して止める（#243）。"""
        ro = self.root / "read-only"
        ro.mkdir()
        os.chmod(ro, 0o500)
        self.addCleanup(os.chmod, ro, 0o700)
        cases = ((ro / "sub" / "w1", "の上のフォルダを作れません", ro / "sub"),
                 (ro / "w2", "を作れません", ro / "w2"))
        for work, wanted, path in cases:
            with self.subTest(work=str(work.relative_to(self.root))):
                p = self._run_at(work)
                self._assert_cannot_make(p, wanted, path)
                self.assertIn("--work の", p.stderr)
        self.assertEqual(list(ro.iterdir()), [], "何も作らない")

    def test_a_parent_that_appears_at_the_same_time_is_left_as_is(self):
        """上のフォルダを作る直前に、 ほかが同じ道に dir を作ったときは、 その dir の権限を変えずに使う（#264。 PR #267 の
        Reviewer A の MINOR-1）。 作る処理を差し替えて、 同じ時に現れた形を作る。"""
        from unittest import mock
        work = self.root / "race" / "w"
        real_mkdir = os.mkdir

        def mkdir_after_another(path, mode=0o777):
            if Path(path) == work.parent and not os.path.lexists(path):
                real_mkdir(path, 0o755)             # ほかが先に作った
                os.chmod(path, 0o755)
            return real_mkdir(path, mode)

        with mock.patch.object(R.os, "mkdir", side_effect=mkdir_after_another):
            self.assertIsNone(R._claim_work(work))
        self.assertEqual(stat.S_IMODE(work.parent.stat().st_mode), 0o755, "同じ時に現れた物の権限は変えない")
        self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o700)

    @unittest.skipIf(os.geteuid() == 0, "root は読めない dir も読める")
    def test_unreadable_own_work_stops_as_cannot_check(self):
        """読めない本人の dir（mode 300・000）は、 空と確かめられないので「--work の … を確かめられません」で止める。
        「道具の中の誤り」にせず、 権限は変えない（#264。 PR #263 の Reviewer A）。"""
        for mode in (0o300, 0o000):
            with self.subTest(mode=oct(mode)):
                work = self.root / f"unreadable-{mode:o}"
                work.mkdir()
                os.chmod(work, mode)
                self.addCleanup(os.chmod, work, 0o700)
                p = self._run_at(work)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f"--work の {work} を確かめられません（", p.stderr)
                self.assertNotIn("道具の中の誤り", p.stderr)
                self.assertNotRegex(p.stdout, r"の job \S+: ", "job を流していない")
                self.assertEqual(stat.S_IMODE(work.stat().st_mode), mode, "権限は変えない")

    def test_existing_private_empty_work_is_used(self):
        work = self.root / "mine"
        work.mkdir()
        os.chmod(work, 0o700)
        p = self._run_at(work)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o700)

    def test_existing_private_work_with_contents_is_refused_and_left_as_is(self):
        work = self.root / "used"
        work.mkdir()
        os.chmod(work, 0o700)
        (work / "keep.txt").write_text("前の結果", encoding="utf-8")
        p = self._run_at(work)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("空ではありません", p.stderr)
        self.assertEqual([x.name for x in work.iterdir()], ["keep.txt"], "中身は変えない")
        self.assertEqual((work / "keep.txt").read_text(encoding="utf-8"), "前の結果")

    def test_work_of_another_user_is_refused(self):
        """持ち主の照らし。 別の利用者の dir は試験では作れないので、 照らしの関数を直に呼び、 この利用者の番号だけを替える。"""
        from unittest import mock
        work = self.root / "theirs"
        work.mkdir()
        os.chmod(work, 0o700)
        self.assertIsNone(R._work_problem(work))
        with mock.patch.object(R.os, "getuid", return_value=os.getuid() + 1):
            self.assertIn("持ち主", R._work_problem(work) or "")

    def test_relative_work_is_taken_from_the_current_dir(self):
        """相対の道の `--work` は、 流した dir から決める（段は clone の中で流すので、 そのままでは段が落ちていた）。"""
        t = _repo(self.root, self.wf(self.WF), {}, name="target-rel")
        cmd = [sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
               "--canonical", str(t), "--canonical-ref", "main",
               "--python", f"{PYVER}={sys.executable}", "--work", "rel-work"]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(stat.S_IMODE((self.root / "rel-work").stat().st_mode), 0o700)


class FailureIsNeverPassTest(E2E):

    def test_failed_step_fails_and_only_always_steps_continue(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v4
                  - name: 落ちる
                    run: exit 3
                  - name: 流れてはいけない
                    run: echo no
                  - name: いつも流す
                    if: always()
                    run: echo always-ran
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn(R.RECORD_PASS, p.stdout)
        self.assertIn("結果: FAIL", p.stdout)
        self.assertRegex(p.stdout, r"03 skipped\s+流れてはいけない")
        self.assertRegex(p.stdout, r"04 ok\s+いつも流す")

    def test_needed_job_failure_stops_dependent_job(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
              b:
                runs-on: ubuntu-latest
                needs: a
                steps:
                  - run: echo b
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("前の job が落ちたので流さない", p.stdout)

    def test_job_timeout_is_enforced(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                timeout-minutes: 0.05
                steps:
                  - run: sleep 60
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"01 timeout")

    def test_continue_on_error_github_path_and_step_timeout(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
                    continue-on-error: true
                  - run: |
                      mkdir -p "$RUNNER_TEMP/bin"
                      printf '#!/bin/sh\\necho from-path\\n' > "$RUNNER_TEMP/bin/my-tool"
                      chmod +x "$RUNNER_TEMP/bin/my-tool"
                      echo "$RUNNER_TEMP/bin" >> "$GITHUB_PATH"
                  - run: my-tool
                  - run: sleep 60
                    timeout-minutes: 0.05
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"01 failed（続けた）")
        self.assertRegex(p.stdout, r"03 ok")
        self.assertRegex(p.stdout, r"04 timeout")

    def test_background_process_is_stopped_after_the_step(self):
        pid_file = self.root / "pid"
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: sleep 300 & echo $! > "{pid_file}"
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pid = int(pid_file.read_text())
        for _ in range(50):
            if not _alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(_alive(pid), "段が終わったら、 後ろで動く子も止める")

class LoadMeterTest(unittest.TestCase):
    """時間の上限を延ばす倍は、 流している間の測りで決め、 混んでいなければ 1、 3 倍まで（#598）。 PyYAML は要らない。"""

    def meter(self, samples: list, cpus: int = 16, since: float = 0.0) -> dict:
        """(load average, 探りの遅れ) を順に測った meter の、 since から後の倍と根拠。"""
        from unittest import mock
        m = R.LoadMeter(cpus, every=0)
        for load, probe in samples:
            with mock.patch.object(R, "_load_average", return_value=load), \
                    mock.patch.object(R, "_probe_slowdown", return_value=probe):
                m.poll()
        self.assertEqual(len(m._samples), len(samples))
        return m.stretch(since)

    def test_the_factor_is_the_mean_over_the_samples(self):
        """回ごとの max(1, load average ÷ CPU, 探りの遅れ) の平均。 読めない値は 1 と見る。"""
        st = self.meter([(32.0, 1.0), (8.0, 2.5), (4.0, None), (None, 1.0)])
        self.assertAlmostEqual(st["factor"], (2.0 + 2.5 + 1.0 + 1.0) / 4)
        self.assertEqual(st["samples"], 4)
        self.assertEqual(st["cpus"], 16)
        self.assertAlmostEqual(st["load"], (32.0 + 8.0 + 4.0) / 3)
        self.assertAlmostEqual(st["probe"], (1.0 + 2.5 + 1.0) / 3)

    def test_a_quiet_machine_is_not_stretched(self):
        """load average が CPU の数以下で探りが待たなければ 1（今までの上限のまま）。 測りが無くても 1。"""
        self.assertEqual(self.meter([(4.0, 1.0), (16.0, 1.0), (0.5, None)])["factor"], 1.0)
        self.assertEqual(self.meter([])["factor"], 1.0)
        self.assertEqual(self.meter([(None, None)])["factor"], 1.0)

    def test_the_probe_alone_stretches(self):
        """nice 0 の処理に押された遅れは load average に出ないので、 探りの遅れだけでも延ばす。"""
        self.assertAlmostEqual(self.meter([(8.0, 2.0), (8.0, 2.0)])["factor"], 2.0)

    def test_the_factor_is_capped(self):
        """どれほど混んでいても STRETCH_MAX 倍まで（本当に止まった段も止まる）。"""
        self.assertEqual(R.STRETCH_MAX, 3.0)
        self.assertEqual(self.meter([(1600.0, 40.0), (160.0, None)])["factor"], R.STRETCH_MAX)

    def test_only_samples_after_the_start_count(self):
        """上限を数え始める前の測りは使わない（前の混み具合で後の段の上限を延ばさない）。"""
        m = R.LoadMeter(16, every=0)
        m._samples = [(100.0, 48.0, None), (200.0, 16.0, None)]
        self.assertEqual(m.stretch(150.0)["factor"], 1.0)
        self.assertEqual(m.stretch(150.0)["samples"], 1)
        self.assertAlmostEqual(m.stretch(50.0)["factor"], 2.0)

    def test_it_measures_once_per_interval(self):
        from unittest import mock
        m = R.LoadMeter(16, every=3600)
        with mock.patch.object(R, "_load_average", return_value=1.0) as load, \
                mock.patch.object(R, "_probe_slowdown", return_value=1.0):
            m.poll()
            m.poll()
        self.assertEqual(load.call_count, 1)
        self.assertEqual(len(m._samples), 1)

    def test_the_probe_counts_the_wait_for_the_cpu(self):
        """探りは (使った CPU の時間 + 走れる状態で CPU を待った時間) ÷ 使った CPU の時間。"""
        from unittest import mock
        with mock.patch.object(R, "_run_delay", side_effect=[0, int(2 * R.PROBE_CPU * 1e9)]):
            got = R._probe_slowdown()
        self.assertAlmostEqual(got, 3.0, delta=0.2)
        with mock.patch.object(R, "_run_delay", return_value=None):
            self.assertIsNone(R._probe_slowdown())
        real = R._probe_slowdown()          # 本物（Linux の schedstat が読めなければ None）
        if real is not None:
            self.assertGreaterEqual(real, 1.0)

    def test_the_samples_are_published_for_the_steps(self):
        """測るたびに、 回ごとの倍を段の中の子が読むファイルに書き、 変異の確かめの仕組みが同じ倍を読む（#607）。"""
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / R.LOAD_FILE
            m = R.LoadMeter(16, every=0, path=path)
            t0 = time.monotonic()
            for load, probe in [(32.0, 1.5), (8.0, 2.5)]:
                with mock.patch.object(R, "_load_average", return_value=load), \
                        mock.patch.object(R, "_probe_slowdown", return_value=probe):
                    m.poll()
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((doc["cap"], doc["cpus"]), (R.STRETCH_MAX, 16))
            self.assertEqual([r[1:] for r in doc["samples"]], [[2.0, 32.0, 1.5], [2.5, 8.0, 2.5]])
            self.assertFalse(path.with_name(path.name + ".tmp").exists())
            espec = importlib.util.spec_from_file_location("mutation_engine_for_rv", HERE / "mutation_engine.py")
            engine = importlib.util.module_from_spec(espec)
            espec.loader.exec_module(engine)
            self.assertEqual(engine.LOAD_ENV, R.LOAD_ENV)
            self.assertEqual(engine.STRETCH_MAX, R.STRETCH_MAX)
            with mock.patch.dict(os.environ, {R.LOAD_ENV: str(path)}):
                self.assertAlmostEqual(engine.time_stretch(t0)["factor"], m.stretch(t0)["factor"])
                self.assertAlmostEqual(engine.time_stretch(t0)["factor"], 2.25)
        self.assertIsNone(R.LoadMeter(16).path, "道を渡さない meter は書かない")

    def test_a_limit_is_stretched_and_recorded(self):
        m = R.LoadMeter(16, every=0)
        now = time.monotonic()
        m._samples = [(now - 5, 40.0, 1.2), (now - 1, 40.0, 1.2)]
        lim = R._Limit(m, 10.0, "job", t0=now - 12)
        allowed, st = lim.allowed()
        self.assertAlmostEqual(allowed, 25.0)
        self.assertAlmostEqual(lim.left(), 13.0, delta=1.0)
        rec = lim.record(12.0)
        self.assertEqual((rec["base"], rec["allowed"], rec["factor"], rec["over_base"], rec["samples"], rec["cpus"],
                          rec["load"], rec["probe"]), (10.0, 25.0, 2.5, True, 2, 16, 40.0, 1.2))
        self.assertEqual(R._limit_words("job の上限", rec),
                         "job の上限 10 秒 × 2.50 倍 = 25 秒（機械の混み具合で延ばした。 流している間の 2 回の測りの平均:"
                         " load average 40.0・CPU 16・探りの遅れ 1.20 倍）")
        self.assertIn("3 倍で頭打ち", R._limit_words("job の上限", {**rec, "factor": 3.0, "allowed": 30.0}))
        self.assertIn("（延ばさない。 流している間の 2 回の測りの平均", R._limit_words("段", {**rec, "factor": 1.0}))
        self.assertIn("まだ測っていない", R._limit_words("段", {**rec, "samples": 0}))


class LoadStretchTest(E2E):
    """**機械が混んでいる間は、 job と段の時間の上限を延ばして数える**（#598）。 試験の不合格は今までどおり FAIL で、
    本当に止まった段は延ばした上限（3 倍まで）で止まり、 枠を待った時間は数えない。 混み具合は決めて流す（同じ process）。"""

    def in_process(self, target: Path, load: float | None, probe: float | None, *extra) -> tuple:
        import contextlib
        import io
        from unittest import mock
        self.runs += 1
        self.work = self.root / f"work-{self.runs}"
        out = io.StringIO()
        t0 = time.monotonic()
        with mock.patch.object(R, "_cpus", return_value=16), \
                mock.patch.object(R, "_load_average", return_value=load), \
                mock.patch.object(R, "_probe_slowdown", return_value=probe), \
                mock.patch.object(R, "METER_EVERY", 0.2), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(target), "--head", "pr", "--base", "main", "--canonical", str(target),
                         "--canonical-ref", "main", "--python", f"{PYVER}={sys.executable}",
                         "--work", str(self.work), *extra])
        return rc, out.getvalue(), time.monotonic() - t0

    def summary(self) -> dict:
        return json.loads((self.work / "logs" / "summary.json").read_text(encoding="utf-8"))

    def one(self, run: str, job_minutes: float | None = None, step_minutes: float | None = None) -> Path:
        job = f"    timeout-minutes: {job_minutes}\n" if job_minutes else ""
        step = f"        timeout-minutes: {step_minutes}\n" if step_minutes else ""
        body = "".join(f"          {ln}\n" for ln in run.splitlines())
        return _repo(self.root, {".github/workflows/w.yml": (
            "on: pull_request\njobs:\n  j:\n    runs-on: ubuntu-latest\n" + job
            + f"    steps:\n      - run: |\n{body}" + step)}, {})

    def stopped_after(self, seconds: int) -> str:
        """seconds 秒眠る段。 止められたら、 始めてから止められるまでの秒を印に書く（止めた後に process の組の終わりを
        待つ時間を含めずに、 上限で止めた時を測る）。"""
        return (f'date +%s.%N > "{self.root}/start"\n'
                f'trap \'date +%s.%N > "{self.root}/stop"; exit 143\' TERM\n'
                f"sleep {seconds} &\nwait")

    def stopped_secs(self) -> float:
        return float((self.root / "stop").read_text()) - float((self.root / "start").read_text())

    def test_a_step_past_its_limit_on_a_busy_machine_passes(self):
        """load average 40（CPU 16）なら 2.5 倍。 上限 2.4 秒の job の 4 秒の段が通り、 延ばした倍と根拠を job の行と
        summary.json に出す。 記録の行（PR に書く行）の形は変えない。"""
        rc, out, _ = self.in_process(self.one("sleep 4", job_minutes=0.04), 40.0, 1.0)
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"w\.yml の job j: PASS（\d+ 秒。 job の上限 2 秒 × 2\.50 倍 = 6 秒（機械の混み具合で延ばした。"
                              r" 流している間の \d+ 回の測りの平均: load average 40\.0・CPU 16・探りの遅れ 1\.00 倍））")
        record = [ln for ln in out.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1, out)
        self.assertNotIn("倍", record[0])
        self.assertNotIn("load average", record[0])
        tl = self.summary()["jobs"][0]["time_limit"]
        self.assertEqual((tl["base"], tl["factor"], tl["allowed"], tl["over_base"], tl["cpus"], tl["load"]),
                         (2.4, 2.5, 6.0, True, 16, 40.0))
        self.assertGreater(tl["samples"], 0)

    def test_a_step_limit_is_stretched_too(self):
        rc, out, _ = self.in_process(self.one("sleep 4", step_minutes=0.04), 40.0, None)
        self.assertEqual(rc, 0, out)
        self.assertIn("段 01 の上限 2 秒 × 2.50 倍 = 6 秒（機械の混み具合で延ばした。", out)
        self.assertIn("探りの遅れ 測れない", out)
        tl = self.summary()["jobs"][0]["steps"][0]["time_limit"]
        self.assertEqual((tl["base"], tl["factor"], tl["over_base"]), (2.4, 2.5, True))

    def test_a_stuck_step_stops_at_the_capped_limit(self):
        """どれほど混んでいても、 止まった段は書いた上限の 3 倍で止まる（1.2 秒 × 3 = 3.6 秒）。"""
        rc, out, _ = self.in_process(self.one(self.stopped_after(15), job_minutes=0.02), 1600.0, 40.0)
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"01 timeout")
        self.assertIn("job の上限 1 秒 × 3.00 倍 = 4 秒（機械の混み具合で延ばした。", out)
        self.assertIn("3 倍で頭打ち", out)
        self.assertGreaterEqual(self.stopped_secs(), 3.3, out)
        self.assertLess(self.stopped_secs(), 8, out)
        log = next((self.work / "logs").glob("*/01.log")).read_text(encoding="utf-8")
        self.assertIn("時間の上限（job 1 秒 × 3.00 倍 = 4 秒（機械の混み具合で延ばした。", log)

    def test_a_quiet_machine_keeps_the_limit(self):
        """混んでいなければ延ばさない（2.4 秒で止まる）。 止めたときは、 延ばさなかったことと根拠を出す。"""
        rc, out, _ = self.in_process(self.one(self.stopped_after(15), job_minutes=0.04), 4.0, 1.0)
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"01 timeout")
        self.assertIn("job の上限 2 秒（延ばさない。 流している間の", out)
        self.assertLess(self.stopped_secs(), 4.0, out)
        self.assertEqual(self.summary()["jobs"][0]["time_limit"]["factor"], 1.0)

    def test_the_steps_get_the_samples(self):
        """段の process に、 測りのファイル（段ごとの記録の置き場の load.json）の道を渡す。 段の中の子が、 job と段の上限と
        同じ倍で延ばすのに読む（#607）。 外から受け継いだ値は通さない。"""
        from unittest import mock
        step = (f'echo "load=$MIRUME_RV_LOAD" > "{self.root}/seen"\nsleep 1\n'
                f'cp "$MIRUME_RV_LOAD" "{self.root}/copied.json"')
        with mock.patch.dict(os.environ, {R.LOAD_ENV: str(self.root / "outer.json")}):
            rc, out, _ = self.in_process(self.one(step), 40.0, 1.0)
        self.assertEqual(rc, 0, out)
        path = self.work / "logs" / R.LOAD_FILE
        self.assertEqual((self.root / "seen").read_text().strip(), f"load={path}")
        copied = json.loads((self.root / "copied.json").read_text(encoding="utf-8"))
        self.assertGreater(len(copied["samples"]), 0)
        self.assertEqual(copied["samples"][0][1:], [2.5, 40.0, 1.0])
        self.assertIn("段の中の変異の確かめの行ごとの上限も同じ倍で延ばします", out)

    def test_a_failing_test_is_still_a_failure_on_a_busy_machine(self):
        rc, out, took = self.in_process(self.one("exit 1", job_minutes=0.02), 1600.0, 40.0)
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"01 failed")
        self.assertNotRegex(out, r"\d\d timeout")
        self.assertNotIn(R.RECORD_PASS, out)
        self.assertLess(took, 30, out)

    def test_the_wait_for_a_slot_is_not_counted(self):
        """枠が 1 つなら 2 つの job を順に流す。 後の job は前の job の 2.5 秒を枠で待つが、 上限（4.2 秒）に数えない
        （数えると 5 秒を超えて止まる）。 待った秒は summary.json の waited に出す。"""
        from unittest import mock
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                timeout-minutes: 0.07
                steps:
                  - run: sleep 2.5
              b:
                runs-on: ubuntu-latest
                timeout-minutes: 0.07
                steps:
                  - run: sleep 2.5
            """), {})
        with mock.patch.dict(os.environ, {R.SLOTS_ENV: "1"}):
            rc, out, took = self.in_process(t, 4.0, 1.0, "--jobs", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("w.yml の job a: PASS", out)
        self.assertIn("w.yml の job b: PASS", out)
        self.assertGreaterEqual(took, 5.0, "枠が 1 つなので順に流す")
        waited = sorted(j["waited"] for j in self.summary()["jobs"])
        self.assertLess(waited[0], 1.5)
        self.assertGreaterEqual(waited[1], 2.4)


class RefusesWhatItCannotRunTest(E2E):
    """**知らない書き方は、 何も流す前に止める**（終了コード 2）。"""

    def _refused(self, body: str, word: str):
        t = _repo(self.root, self.wf(body), {})
        self.assertRefused(self.run_it(t), word)

    def test_unknown_action(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/cache@v4
            """, "actions/cache")

    def test_matrix(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                strategy: {matrix: {v: [1, 2]}}
                steps:
                  - run: echo
            """, "strategy")

    def test_defaults(self):
        self._refused("""\
            on: pull_request
            defaults: {run: {working-directory: sub}}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo
            """, "defaults")

    def test_unknown_expression(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo "${{ secrets.TOKEN }}"
            """, "secrets.TOKEN")

    def test_head_ref_is_not_guessed(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                if: github.head_ref != ''
                steps:
                  - run: exit 1
            """, "github.head_ref")

    def test_pull_request_target(self):
        self._refused("""\
            on: [pull_request_target]
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo
            """, "pull_request_target")

    def test_filter_must_be_a_list(self):
        self._refused("""\
            on: {pull_request: {branches: main}}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo
            """, "branches は文字の並び")

    def test_paths_outside_the_workspace(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v4
                    with: {path: /tmp/outside}
            """, "作業場所の外")
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo
                    working-directory: ../..
            """), {}, name="target2")
        self.assertRefused(self.run_it(t), "作業場所の外")

    def test_missing_python_version(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/setup-python@v5
                    with: {python-version: "9.9"}
            """), {})
        p = subprocess.run([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                            "--canonical", str(t), "--canonical-ref", "main"],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("Python 9.9 が見つかりません", p.stderr)

    def test_no_pull_request_workflow_is_not_pass(self):
        t = _repo(self.root, self.wf("""\
            on: {push: {tags: ["v*"]}}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("PASS とは言えません", p.stderr)


class FiltersTest(E2E):

    def _selected(self, on: str, change: dict, name: str, env: dict | None = None) -> int:
        t = _repo(self.root, self.wf(f"""\
            on: {on}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ran
            """), change, name=name)
        return self.run_it(t, env=env).returncode

    def test_filters_use_the_changed_files_and_the_base_branch(self):
        self.assertEqual(self._selected('{pull_request: {paths: ["docs/**", "!docs/skip.md"]}}',
                                        {"docs/skip.md": "x"}, "t1"), 2)
        self.assertEqual(self._selected('{pull_request: {paths: ["docs/**", "!docs/skip.md"]}}',
                                        {"docs/a/b.md": "x"}, "t2"), 0)
        self.assertEqual(self._selected('{pull_request: {paths-ignore: ["docs/**"]}}',
                                        {"docs/a.md": "x"}, "t3"), 2)
        self.assertEqual(self._selected('{pull_request: {paths-ignore: ["docs/**"]}}',
                                        {"docs/a.md": "x", "src/a.py": "x"}, "t4"), 0)
        self.assertEqual(self._selected('{pull_request: {branches: ["main"]}}', {}, "t5"), 0)
        self.assertEqual(self._selected('{pull_request: {branches: ["develop"]}}', {}, "t6"), 2)
        self.assertEqual(self._selected('{pull_request: {types: ["closed"]}}', {}, "t7"), 2)

    def test_non_ascii_names_match_the_filters(self):
        """ASCII でない名前のファイルの変更も paths に合い、 その名前の workflow も読む（#73）。

        git の既定（core.quotepath）では `"docs/\\343..."` の形で出て、 `docs/**` に合わず、
        その workflow が黙って「対象外」になっていた。 workflow の名前も同じ形で出て、
        `.yml` で終わらず読まれなかった。 **git の既定（引用する）を固定して流す**（流す人の設定で
        `core.quotepath=false` になっていると、 直す前の道具でも通ってしまう）。 固定は設定のファイル
        （`GIT_CONFIG_GLOBAL`。 系の設定は読まない）で渡す（道具は、 環境で渡した設定〔`GIT_CONFIG_COUNT`〕を
        Repository の場所の変数と一緒に外す。 MirumeAI/.github#292）。
        """
        conf = self.root / "quotepath.gitconfig"
        conf.write_text("[core]\n\tquotepath = true\n", encoding="utf-8")
        quote = {"GIT_CONFIG_GLOBAL": str(conf), "GIT_CONFIG_NOSYSTEM": "1"}
        self.assertEqual(self._selected('{pull_request: {paths: ["docs/**"]}}',
                                        {"docs/手順書/setup.sh": "x"}, "t8", env=quote), 0)
        self.assertEqual(self._selected('{pull_request: {paths: ["docs/手順書/**"]}}',
                                        {"docs/手順書/setup.sh": "x"}, "t9", env=quote), 0)
        self.assertEqual(self._selected('{pull_request: {paths-ignore: ["docs/手順書/**"]}}',
                                        {"docs/手順書/setup.sh": "x"}, "t10", env=quote), 2)
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ran
            """, name="検査.yml"), {"a.txt": "x"}, name="t11")
        p = self.run_it(t, "--list", env=quote)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("検査.yml", p.stdout)

    def test_workflow_names_that_break_the_output_are_refused(self):
        """制御文字を含む名前の workflow は、 流す前に止める（#73。 出力に記録の行に似た行を作れる）。"""
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ran
            """, name="a\nGitHub Actions unavailable.yml"), {"a.txt": "x"}, name="t12")
        p = self.run_it(t)
        self.assertRefused(p, "制御文字")


class NamesInTheOutputTest(E2E):
    """名前（workflow のファイル名・job・段）に行を崩しうる字があっても、 出力の 1 行に収まり、
    記録の行に似た行が独立しない（#77）。"""

    def test_names_are_escaped(self):
        fake = R.RECORD_PASS + "（偽の記録）"
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - name: "段\\u2028{fake}"
                    run: echo ran
                  - name: "向き\\u202e\\u0085{fake}"
                    run: echo ran
            """, name="b\u2029c.yml") | self.wf("on: push\njobs: {}\n", name="d\u2028e.yml"),
            {"a.txt": "x"}, name="t13")
        for extra in ((), ("--list",)):
            with self.subTest(extra=extra):
                p = self.run_it(t, *extra)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                lines = p.stdout.splitlines()                  # 復帰・U+0085・U+2028・U+2029 でも分ける
                forged = [ln for ln in lines if ln.lstrip().startswith(R.RECORD_PASS) and "偽の記録" in ln]
                self.assertEqual(forged, [], "記録の行に似た行が独立した")
                self.assertTrue(all(R.unicodedata.category(c) not in R.BREAKING for c in p.stdout
                                    if c not in "\n"), "行を崩しうる字が出力に残った")
                self.assertIn("b\\u2029c.yml", p.stdout)
                self.assertIn("対象外: d\\u2028e.yml", p.stdout)
                if not extra:
                    self.assertIn("段\\u2028" + R.RECORD_PASS, p.stdout)
                    self.assertIn("向き\\u202e\\u0085" + R.RECORD_PASS, p.stdout)
                    self.assertEqual(sum(ln.startswith(R.RECORD_PASS) for ln in lines), 1)

    def test_refusals_escape_names_too(self):
        """止まるときの文（stderr・終了コード 2）にも、 記録の行に似た行が独立しない（#77）。"""
        fake = R.RECORD_PASS + "（偽の記録）"
        cases = {
            "needs に無い job": self.wf(f"""\
                on: pull_request
                jobs:
                  j:
                    runs-on: ubuntu-latest
                    needs: ["n\\n{fake}"]
                    steps:
                      - run: echo ran
                """),
            "知らない鍵": self.wf(f"""\
                on: pull_request
                jobs:
                  j:
                    runs-on: ubuntu-latest
                    "k\\n{fake}": 1
                    steps:
                      - run: echo ran
                """),
            "流す workflow が無い": self.wf("on: push\njobs: {}\n", name=f"x\u2028{fake}.yml"),
        }
        for i, (name, files) in enumerate(cases.items()):
            with self.subTest(case=name):
                t = _repo(self.root, files, {"a.txt": "x"}, name=f"t14{i}")
                p = self.run_it(t)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                for out in (p.stdout, p.stderr):
                    self.assertEqual([ln for ln in out.splitlines() if ln.lstrip().startswith(R.RECORD_PASS)], [])

    def test_jobs_whose_headings_look_the_same_are_not_merged(self):
        """見出しが同じになる別の job（U+2028 のファイル名と、 文字どおり \\u2028 と書いたファイル名）を、
        1 つに数えない（結果の鍵は元の名前。 #77）。"""
        body = "on: pull_request\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo one\n"
        two = body + "      - run: echo two\n"
        t = _repo(self.root, self.wf(body, name="a\u2028.yml") | self.wf(two, name="a\\u2028.yml"),
                  {"a.txt": "x"}, name="t16")
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("workflow 2・job 2・段 3", p.stdout)

    def test_job_ids_that_yaml_reads_as_other_types_are_refused_with_a_reason(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              yes:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ran
            """), {"a.txt": "x"}, name="t17")
        self.assertRefused(self.run_it(t), "文字以外")

    def test_job_ids_must_be_the_github_form(self):
        """job の id は GitHub の形に限る。 `/` を含む id で、 再利用 workflow の中の job の鍵と重ねて、
        落ちた job の結果を上書きする道を閉じる（#77 の Reviewer B）。"""
        for i, jid in enumerate(('"a\\nb"', "'a\\u000ab'", '"x/y"', '"1abc"', '"a b"')):
            with self.subTest(jid=jid):
                t = _repo(self.root, self.wf(f"""\
                    on: pull_request
                    jobs:
                      {jid}:
                        runs-on: ubuntu-latest
                        steps:
                          - run: echo ran
                    """), {"a.txt": "x"}, name=f"t15{i}")
                p = self.run_it(t)
                self.assertRefused(p, "GitHub の形")
                self.assertEqual([ln for ln in p.stderr.splitlines() if ln.lstrip().startswith(R.RECORD_PASS)], [])

    def test_show_keeps_ordinary_names(self):
        self.assertEqual(R._show("検査 の job unit（3.10）"), "検査 の job unit（3.10）")
        self.assertEqual(R._show("a\tb\x7fc\ufeffd"), "a\\u0009b\\u007fc\\ufeffd")
        self.assertEqual(R._show("x\ud800y\U000e0001z"), "x\\ud800y\\U000e0001z")   # 孤立した surrogate・U+FFFF を超える書式の字


class EnvironmentTest(E2E):

    def test_home_is_isolated_and_only_listed_variables_are_passed(self):
        real_home = self.root / "real-home"
        real_home.mkdir()
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            env: {{A: from-workflow}}
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: |
                      test "$HOME" != "{real_home}"
                      test -z "${{GH_TOKEN:-}}${{SSH_AUTH_SOCK:-}}${{AWS_ACCESS_KEY_ID:-}}${{CLAUDE_X:-}}"
                      test -z "${{GIT_CONFIG_GLOBAL:-}}${{VSCODE_IPC_HOOK_CLI:-}}${{BROWSER:-}}${{https_proxy:-}}"
                      touch "$HOME/written-by-pr"
                      echo "FOO=bar" >> "$GITHUB_ENV"
                  - run: |
                      test "$FOO" = bar
                      test "${{{{ env.FOO }}}}" = bar
                      test "${{{{ env.A }}}}" = from-workflow
                      test -z "${{{{ env.HOME }}}}"
            """), {})
        p = self.run_it(t, env={"HOME": str(real_home), "GH_TOKEN": "dummy", "SSH_AUTH_SOCK": "/nowhere",
                                "AWS_ACCESS_KEY_ID": "dummy", "CLAUDE_X": "dummy",
                                "GIT_CONFIG_GLOBAL": "/nowhere", "VSCODE_IPC_HOOK_CLI": "/nowhere",
                                "BROWSER": "/nowhere", "https_proxy": "http://user:pass@proxy.invalid:1"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((real_home / "written-by-pr").exists(), "本物の HOME に書かせない")


class ReusableWorkflowTest(E2E):

    def _canonical(self) -> Path:
        return _repo(self.root, {
            "tool.txt": "canonical",
            ".github/workflows/basic-checks-reusable.yml": f"""\
                on:
                  workflow_call:
                    inputs:
                      python-version: {{type: string, default: "{PYVER}"}}
                      flag: {{type: boolean, default: false}}
                jobs:
                  checks:
                    runs-on: ubuntu-latest
                    steps:
                      - uses: actions/checkout@v4
                        with: {{path: target}}
                      - uses: actions/checkout@v4
                        with: {{repository: MirumeAI/.github, path: validators}}
                      - uses: actions/setup-python@v5
                        with: {{python-version: "${{{{ inputs.python-version }}}}"}}
                      - env: {{CI_ROOT: "${{{{ github.workspace }}}}/target"}}
                        run: |
                          test -f "$CI_ROOT/marker.txt"
                          test "$(cat validators/tool.txt)" = canonical
                      - name: 守りの段
                        if: ${{{{ inputs.flag }}}}
                        run: exit 1
                """}, {}, name="canonical")

    def _caller(self, name: str, with_: str = "") -> Path:
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              checks:
                uses: MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main
                {with_}
            """), {"marker.txt": "x"}, name=name)

    def test_reusable_workflow_runs_from_canonical_with_inputs(self):
        canon = self._canonical()
        p = self.run_it(self._caller("t1"), canonical=canon)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"05 skipped\s+守りの段")
        p = self.run_it(self._caller("t2", "with: {flag: true}"), canonical=canon)
        self.assertEqual(p.returncode, 1, "呼び出し側が true を渡したら、 守りの段が流れる")

    def _inner(self, x_run: str, y_if: str, x_if: str = "${{ true }}") -> Path:
        """中に x と y（needs: x）を持つ再利用 workflow（#360）。 y は流れると印を置く。"""
        return _repo(self.root, {
            "tool.txt": "canonical",
            ".github/workflows/two-reusable.yml": f"""\
                on:
                  workflow_call: {{}}
                jobs:
                  x:
                    runs-on: ubuntu-latest
                    if: {x_if}
                    steps:
                      - run: {x_run}
                  y:
                    runs-on: ubuntu-latest
                    needs: x
                    if: {y_if}
                    steps:
                      - run: touch "{self.root}/y.ran"
                """}, {}, name="canonical-two")

    def _two_caller(self, name: str, caller: str = "", after: str = "", pre_run: str = "echo pre") -> Path:
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              pre:
                runs-on: ubuntu-latest
                steps:
                  - run: {pre_run}
              checks:
                needs: pre
                uses: MirumeAI/.github/.github/workflows/two-reusable.yml@main
                {caller}
            {after}"""), {}, name=name)

    def _reader(self, want: str) -> str:
        """呼ぶ job の結果を読む job（always()）と、 条件の無い job（暗黙の success()。 流れると印を置く）。"""
        return f"""  after:
                runs-on: ubuntu-latest
                needs: checks
                if: ${{{{ always() }}}}
                steps:
                  - if: ${{{{ needs.checks.result != '{want}' }}}}
                    run: echo "result=${{{{ needs.checks.result }}}}"; exit 1
              plain:
                runs-on: ubuntu-latest
                needs: checks
                steps:
                  - run: touch "{self.root}/plain.ran"
            """

    def test_inner_always_job_runs_after_an_inner_failure(self):
        """中の x が落ちても、 中の `needs: x`・`if: always()` の y は流れ、 呼ぶ job の結果は failure（GitHub と同じ。
        MirumeAI/.github#374 で確かめた。 #360 の 1）。"""
        canon = self._inner("exit 1", "${{ always() }}")
        p = self.run_it(self._two_caller("t1", "", self._reader("failure")), "--jobs", "2", canonical=canon)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue((self.root / "y.ran").exists(), p.stdout)
        self.assertIn("の job after: PASS", p.stdout)
        self.assertFalse((self.root / "plain.ran").exists())

    def test_caller_condition_reads_the_callers_needs_once(self):
        """呼ぶ側の条件は、 呼ぶ側の needs で読む。 偽なら中の job は全部流れず、 呼ぶ job の結果は skipped（#360）。"""
        canon = self._inner("echo x", "${{ always() }}")
        p = self.run_it(self._two_caller("t1", "if: ${{ needs.pre.result != 'success' }}", self._reader("skipped")),
                        "--jobs", "2", canonical=canon)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("流さない（呼ぶ側の条件）", p.stdout)
        self.assertFalse((self.root / "y.ran").exists())
        self.assertFalse((self.root / "plain.ran").exists())

    def test_partly_skipped_inner_jobs_give_success(self):
        """中の job の一部だけが自分の条件で流れなかったとき、 呼ぶ job の結果は success で、 条件の無い後ろの job も
        流れる（MirumeAI/.github#374 で確かめた値。 #360 の 2）。"""
        canon = self._inner("echo x", "${{ false }}")
        p = self.run_it(self._two_caller("t1", "", self._reader("success")), "--jobs", "2", canonical=canon)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((self.root / "y.ran").exists())
        self.assertTrue((self.root / "plain.ran").exists(), p.stdout)

    def test_all_inner_jobs_skipped_by_their_own_condition_give_skipped(self):
        """中の job が全部、 自分の条件で流れなかったとき、 呼ぶ job の結果は skipped（#374 で確かめた値。 #360 の 2）。"""
        canon = self._inner("echo x", "${{ false }}", x_if="${{ false }}")
        p = self.run_it(self._two_caller("t1", "", self._reader("skipped")), "--jobs", "2", canonical=canon)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("の job after: PASS", p.stdout)
        self.assertFalse((self.root / "plain.ran").exists())

    def test_inner_jobs_do_not_see_the_callers_needs(self):
        """呼ぶ側が `if: always()` で、 呼ぶ側の needs が落ちたとき、 条件の無い中の job も流れる（中の job の暗黙の
        success() は、 呼ぶ側の needs を見ない。 #374 で確かめた。 #360）。"""
        canon = self._inner(f'touch "{self.root}/x.ran"', "${{ success() }}")
        p = self.run_it(self._two_caller("t1", "if: ${{ always() }}", self._reader("success"), pre_run="exit 1"),
                        "--jobs", "2", canonical=canon)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)   # pre が落ちた
        self.assertTrue((self.root / "x.ran").exists(), p.stdout)
        self.assertTrue((self.root / "y.ran").exists(), p.stdout)
        self.assertIn("の job after: PASS", p.stdout)

    def test_caller_inputs_are_not_guessed(self):
        canon = self._canonical()
        self.assertRefused(self.run_it(self._caller(
            "t1", "with: {flag: \"${{ github.event_name == 'pull_request' }}\"}"), canonical=canon), "式")
        self.assertRefused(self.run_it(self._caller("t2", "with: {flag: yes-please}"), canonical=canon),
                           "true / false")


    def test_reusable_inner_job_ids_must_be_the_github_form(self):
        """再利用 workflow の中の job の id も、 GitHub の形に限る（#77 の Reviewer B）。"""
        canon = _repo(self.root, {
            ".github/workflows/basic-checks-reusable.yml": """\
                on:
                  workflow_call: {}
                jobs:
                  "in/ner":
                    runs-on: ubuntu-latest
                    steps:
                      - run: echo ran
                """}, {}, name="canonical-bad")
        self.assertRefused(self.run_it(self._caller("t3"), canonical=canon), "GitHub の形")


class DuplicateKeysTest(E2E):
    """**同じ鍵が 2 回ある workflow は、 何も流す前に止める**（#131）。

    YAML の読み手の既定は後の値で黙って上書きするので、 同じ job の id を 2 回書くと、
    先の落ちる job が消えて PASS の記録が出ていた。
    """

    def _refused(self, body: str, word: str = "同じ鍵が 2 回あります"):
        t = _repo(self.root, self.wf(body), {})
        p = self.run_it(t)
        self.assertRefused(p, word)
        self.assertNotIn(R.RECORD_PASS, p.stdout)

    def test_a_job_written_twice_does_not_hide_the_failing_one(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """)

    def test_a_key_written_twice_in_a_step_is_refused(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
                    run: echo ok
            """)

    def test_a_top_level_key_written_twice_is_refused(self):
        self._refused("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """)

    def test_a_reusable_workflow_with_a_key_written_twice_is_refused(self):
        canon = _repo(self.root, self.wf("""\
            on: {workflow_call: {}}
            jobs:
              c:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
              c:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """, "common.yml"), {}, name="canon")
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              common:
                uses: MirumeAI/.github/.github/workflows/common.yml@main
            """), {})
        p = self.run_it(t, canonical=canon)
        self.assertRefused(p, "同じ鍵が 2 回あります")
        self.assertIn("common.yml", p.stderr)

    def test_broken_yaml_stops_without_a_traceback(self):
        t = _repo(self.root, self.wf("on: pull_request\njobs: [\n"), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("workflow を読めません", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_on_and_quoted_on_hide_nothing(self):
        """`on:` は YAML 1.1 で True になり、 `"on":` とは別の鍵に読める。 GitHub では同じ鍵。"""
        t = _repo(self.root, {
            ".github/workflows/new.yml": """\
                on: pull_request
                "on": push
                jobs:
                  j:
                    runs-on: ubuntu-latest
                    steps:
                      - run: exit 1
                """,
            ".github/workflows/ci.yml": """\
                on: pull_request
                jobs:
                  ok:
                    runs-on: ubuntu-latest
                    steps:
                      - run: echo ok
                """}, {})
        p = self.run_it(t)
        self.assertRefused(p, "同じ鍵が 2 回あります: 'on'")
        self.assertNotIn(R.RECORD_PASS, p.stdout)

    def test_a_job_written_twice_through_a_merge_key_is_refused(self):
        self._refused("""\
            on: pull_request
            jobs:
              <<: {j: {runs-on: ubuntu-latest, steps: [{run: exit 1}]}}
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """, "合わせる鍵（<<）は使えません")

    def test_merge_keys_are_refused_in_every_form(self):
        for text in (
                # 合わせる中で鍵が重なる
                "on: pull_request\njobs:\n  <<: {j: {runs-on: x, steps: [{run: exit 1}]}, "
                "j: {runs-on: x, steps: [{run: echo}]}}\n",
                # <<: を 2 回書く
                "on: pull_request\njobs:\n  <<: {j: {runs-on: x, steps: [{run: exit 1}]}}\n"
                "  <<: {j: {runs-on: x, steps: [{run: echo}]}}\n",
                # 段の中で、 合わせた run を明示の run が上書きする
                "on: pull_request\njobs:\n  j:\n    runs-on: x\n    steps:\n"
                "      - <<: {run: exit 1}\n        run: echo ok\n"):
            with self.subTest(text=text), self.assertRaises(R.Unsupported) as cm:
                R._load_yaml(text, "w.yml")
            self.assertRegex(str(cm.exception), "合わせる鍵|同じ鍵が 2 回")

    def test_values_that_cannot_be_read_stop_without_a_traceback(self):
        for text in ("on: pull_request\njobs: !!int abc\n", "on: pull_request\nx: 2026-02-30\n"):
            with self.subTest(text=text), self.assertRaises(R.Unsupported):
                R._load_yaml(text, "w.yml")

    def test_distinct_keys_and_whole_node_aliases_still_load(self):
        d = R._load_yaml(textwrap.dedent("""\
            on: pull_request
            x: &steps [{run: echo}]
            jobs:
              a: {runs-on: ubuntu-latest, steps: *steps}
              b: {runs-on: ubuntu-latest, steps: *steps}
            """), "w.yml")
        self.assertEqual(sorted(d["jobs"]), ["a", "b"])
        self.assertEqual(d["jobs"]["b"]["steps"], [{"run": "echo"}])


class Backlog121Test(E2E):
    """#114・#133 の Reviewer の Backlog（#121）。"""

    def test_a_non_string_inner_job_id_asks_for_quotes(self):
        canon = _repo(self.root, self.wf("""\
            on: {workflow_call: {}}
            jobs:
              1:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ran
            """, "common.yml"), {}, name="canon")
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              common:
                uses: MirumeAI/.github/.github/workflows/common.yml@main
            """), {})
        self.assertRefused(self.run_it(t, canonical=canon), "引用符で囲んでください")

    def test_a_lone_surrogate_in_a_step_name_is_written_to_the_summary(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - name: "a\\ud800b"
                    run: echo ok
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(R.RECORD_PASS, p.stdout)
        self.assertIn("a\\ud800b", p.stdout)
        import json
        summary = json.loads((self.work / "logs" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["jobs"][0]["steps"][0]["name"], "a\ud800b")

    def test_explicit_yaml_types_are_refused(self):
        for text in ("on: !!omap [{pull_request: {}}]\njobs: {}\n",
                     "on: pull_request\njobs: !!omap [{j: {runs-on: x}}]\n",
                     "on: pull_request\nx: !!pairs [{a: 1}]\n",
                     "on: pull_request\nx: !!set {a: null}\n",
                     "on: pull_request\nx: !!binary aGk=\n"):
            with self.subTest(text=text):
                with self.assertRaises(R.Unsupported) as cm:
                    R._load_yaml(text, "w.yml")
                self.assertIn("YAML の型", str(cm.exception))
        # 型の推し量り（真偽値・数・日付）は今までどおり読む
        d = R._load_yaml("on: pull_request\nx: {a: true, b: 1, c: 2026-10-31}\n", "w.yml")
        self.assertEqual(d["x"]["a"], True)

    def test_a_backslash_is_shown_apart_from_an_escaped_character(self):
        self.assertEqual(R._show("a\\b"), "a\\\\b")
        self.assertNotEqual(R._show("x\\u2028y"), R._show("x y"))
        self.assertEqual(R._show("x y"), "x\\u2028y")

    def test_an_unexpected_error_stops_on_one_line_without_a_traceback(self):
        import contextlib
        import io
        from unittest import mock
        err = io.StringIO()
        with mock.patch.object(R, "_bootstrap_yaml", side_effect=RuntimeError("壊れた\n" + R.RECORD_PASS)), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = R.main([str(self.root)])
        self.assertEqual(rc, 2)
        text = err.getvalue()
        self.assertIn("道具の中の誤り", text)
        self.assertNotIn("Traceback", text)
        self.assertEqual(len(text.strip().splitlines()), 1, "1 行で止まる（記録の行を作らない）")

    def test_an_unexpected_error_after_jobs_started_is_a_fail_not_unrunnable(self):
        # 落ちた job の後の誤りを「流せない（2）」にすると、 FAIL が代えのきく側に隠れる（#134 の B）
        import contextlib
        import io
        import re
        from unittest import mock
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
              b:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})
        failed = {"status": "failure", "steps": [{"n": 1, "name": "x", "result": "failed", "secs": 0.0,
                                                  "ran": 0, "skipped_tests": 0}]}
        # パスワードに encode していない @ があっても、 host の前の最後の @ まで伏せる
        broken = RuntimeError("壊れた https://u:se@cret@example.invalid/x\n" + R.RECORD_PASS)
        for name, effects in (("落ちた job の後", [failed, broken]), ("最初の job で", [broken])):
            with self.subTest(name):
                out, err = io.StringIO(), io.StringIO()
                # mock の job は job の場所を作らないので、 片付けも止めて、 入れた誤りが起きるようにする
                with mock.patch.object(R, "_run_job", side_effect=effects), mock.patch.object(R, "_rmtree"), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    # 1 つずつ流す（mock の返す値の順は、 job を流す順に頼る）
                    rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t),
                                 "--canonical-ref", "main", "--jobs", "1", "--work", str(self.root / f"work-{name}")])
                text = out.getvalue() + err.getvalue()
                self.assertEqual(rc, 1, text)
                self.assertRegex(text, r"(?m)^結果: FAIL（job を流し始めた後に道具の中の誤りで止めました: RuntimeError: 壊れた")
                self.assertNotRegex(text, rf"(?m)^\s*{re.escape(R.RECORD_PASS)}")
                self.assertNotIn("Traceback", text)
                self.assertNotIn("cret", text, "URL の資格情報を出さない")


def _meet(me: str, other: str, at: Path, wait_s: int = 20) -> str:
    """job の段: 自分が始まった印を置き、 相手の印を待つ（来れば together、 来なければ alone）。
    待ち合わせで重なりを確かめる（短い待ちの時間で確かめない）。"""
    return (f'touch "{at}/{me}.started"; r=alone; for i in $(seq {wait_s * 10}); do '
            f'if [ -e "{at}/{other}.started" ]; then r=together; break; fi; sleep 0.1; done; '
            f'echo $r > "{at}/{me}.result"')


@unittest.skipIf(R.yaml is None, "PyYAML が要る（CI では先の段で入れる）")
class OwnWorkflowSummaryTest(unittest.TestCase):
    """この Repository の検査の、 必須の検査 `checks` がまとめの job の形を保つ（#357）。

    分けた job を足して `checks` の needs に入れ忘れると、 GitHub ではその job が落ちても必須の検査が通る。
    `if: always()` を外す・判定を緩めると、 前の job が落ちたときに `checks` が skipped になり、 必須の検査を満たす。"""

    def setUp(self):
        self.wf = R.yaml.safe_load((HERE.parents[1] / ".github" / "workflows" / "basic-checks.yml")
                                   .read_text(encoding="utf-8"))
        self.jobs = self.wf["jobs"]
        self.checks = self.jobs["checks"]

    def test_checks_needs_every_other_job(self):
        needs = self.checks["needs"]
        self.assertEqual(sorted([needs] if isinstance(needs, str) else needs),
                         sorted(k for k in self.jobs if k != "checks"))

    def test_checks_always_runs_and_keeps_its_name(self):
        self.assertEqual(self.checks["if"], "${{ always() }}")
        self.assertNotIn("name", self.checks)          # 必須の検査の名前は job の id（checks）
        for k, job in self.jobs.items():               # ほかの job の表示名が checks だと、 同じ名前の検査が 2 つになる
            if k != "checks":
                self.assertNotEqual(str(job.get("name", k)).strip().lower(), "checks", k)

    def test_checks_fails_unless_every_job_succeeded(self):
        gate = self.checks["steps"][0]
        others = sorted(k for k in self.jobs if k != "checks")
        cond = gate["if"]
        self.assertTrue(cond.startswith("${{ ") and cond.endswith(" }}"), cond)
        # 順によらず照らす（job を足すときに並べ直しを求めない。 #360 の Issue のコメント）
        terms = cond[4:-3].split(" || ")
        self.assertEqual(sorted(terms), [f"needs.{k}.result != 'success'" for k in others])
        self.assertEqual(len(terms), len(set(terms)))
        self.assertEqual(gate["run"].strip().splitlines()[-1], "exit 1")

    @staticmethod
    def _problems(jobs: dict, load) -> list:
        """continue-on-error（job・段。 呼ばれる側の job と段も）と、 呼ばれる側の job の条件を挙げる（#360）。

        呼ばれる側の job が自分の条件で流れなくても、 GitHub は呼ぶ job を success にする（MirumeAI/.github#374）。
        まとめの判定（!= 'success'）で気づけないので、 呼ばれる側の job に条件を置かない。 load は呼ばれる側の
        jobs を返す（照らせるよう、 この Repository の中の再利用 workflow だけを認める）。"""
        out = []
        for name, job in jobs.items():
            if "uses" in job and not job["uses"].startswith("./.github/workflows/"):
                out.append(f"{name}: この Repository の中の再利用 workflow だけ")
                continue
            inner = load(job["uses"]) if "uses" in job else {}
            for jname, j in [(name, job), *((f"{name}/{n}", j) for n, j in inner.items())]:
                if "continue-on-error" in j:
                    out.append(f"{jname}: continue-on-error")
                out += [f"{jname}: 段の continue-on-error" for st in j.get("steps", []) if "continue-on-error" in st]
                if j is not job and "if" in j:
                    out.append(f"{jname}: 呼ばれる側の job の条件")
                if j is not job and "uses" in j:     # 入れ子は奥を照らさないので認めない
                    out.append(f"{jname}: 呼ばれる側の job がさらに再利用 workflow を呼ぶ")
        return out

    def test_no_continue_on_error_and_no_condition_in_called_jobs(self):
        load = lambda uses: R.yaml.safe_load((HERE.parents[1] / uses[2:]).read_text(encoding="utf-8"))["jobs"]
        self.assertEqual(self._problems(self.jobs, load), [])

    def test_problems_finds_each_shape(self):
        """上の照らしが、 それぞれの形を見つける（#360）。"""
        ok = {"runs-on": "u", "steps": [{"run": "true"}]}
        cases = {
            "job": ({"a": {**ok, "continue-on-error": True}}, {}),
            "段": ({"a": {"runs-on": "u", "steps": [{"run": "true", "continue-on-error": True}]}}, {}),
            "外の再利用": ({"c": {"uses": "MirumeAI/.github/.github/workflows/z.yml@main"}}, {}),
            "呼ばれる側の条件": ({"c": {"uses": "./.github/workflows/z.yml"}}, {"x": {**ok, "if": "false"}}),
            "呼ばれる側の段": ({"c": {"uses": "./.github/workflows/z.yml"}},
                               {"x": {"runs-on": "u", "steps": [{"run": "true", "continue-on-error": True}]}}),
            "呼ばれる側の job": ({"c": {"uses": "./.github/workflows/z.yml"}}, {"x": {**ok, "continue-on-error": True}}),
            "入れ子": ({"c": {"uses": "./.github/workflows/z.yml"}}, {"x": {"uses": "./.github/workflows/w.yml"}}),
        }
        for what, (jobs, inner) in cases.items():
            with self.subTest(what):
                self.assertEqual(len(self._problems(jobs, lambda _u, i=inner: i)), 1)
        self.assertEqual(self._problems({"a": ok, "c": {"uses": "./.github/workflows/z.yml"}}, lambda _u: {"x": ok}),
                         [])


@unittest.skipIf(R.yaml is None, "PyYAML が要る（CI では先の段で入れる）")
class OwnWorkflowRunsEachTestOnceTest(unittest.TestCase):
    """この Repository の検査で、 どの試験と検査も、 どれか 1 つの job の段でちょうど 1 度流れる（#499）。

    検査全体の秒はいちばん長い job で決まるので、 長い job の段をほかの job へ分ける・移す（#357・#483・#499）。 そのときに
    段を落とすと、 試験が流れないまま必須の検査（checks）が通る。 2 つの job に写すと、 同じ試験を 2 度流して秒が延びる。
    Repository の試験のファイル（`test_*.py`・`test_*.sh`。 雛形の下は案件の Repository で流すので除く）は、 どれも段の
    命令で名指しされるか、 置いた dir を `unittest discover -s` で流す段 1 つで流れる。 試験のファイルでない検査
    （`CHECKS`）も、 段 1 つで流れる。 組で分けて流す試験（`SPLIT`。 #483）は、 組ごとに別の段で 1 度ずつ（組の分け方
    そのものは、 その試験のファイルの TheSplitForCITest が照らす）。"""

    ROOT = HERE.parents[1]
    WORKFLOW = ".github/workflows/basic-checks.yml"
    #: 組で分けて流す試験と、 組を選ぶ環境変数と組（test_new_customer_repo.py の PART_ENV・PARTS。 #483）
    SPLIT = {"scripts/ci/test_new_customer_repo.py": ("NEW_REPO_TEST_PART", ("heavy", "rest"))}
    #: 試験のファイルでない、 段で流す検査（命令の言葉の並び）
    CHECKS = (("scripts/ci/basic_checks.py",), ("scripts/ci/import_check.py",), ("scripts/ci/customer_data_check.py",),
              ("scripts/ci/mutation_engine.py", "self"), ("scripts/ci/mutation_check.py",))
    #: 表を `--part K/N` で分けて流してよい検査（変異の表。 組ごとに別の job で 1 度ずつ。 #654）
    PARTED = {"scripts/ci/mutation_check.py"}
    #: 試験のファイルを探さない dir（雛形は案件の Repository で流す。 ほかは Git の中・cache・venv）
    SKIP_DIRS = {"templates", ".git", "__pycache__", "node_modules", ".venv", "venv"}

    @classmethod
    def files_of(cls, root: Path) -> list:
        """Repository の試験のファイル（根からの道）。"""
        out = []
        for d, dirs, files in os.walk(root):
            dirs[:] = sorted(x for x in dirs if x not in cls.SKIP_DIRS)
            for f in sorted(files):
                if f.startswith("test_") and f.endswith((".py", ".sh")):
                    out.append(Path(d, f).relative_to(root).as_posix())
        return out

    @staticmethod
    def _lines(step: dict) -> list:
        """段の命令を、 行ごとの言葉の並びにする（空の行・注釈の行は除く）。"""
        import shlex
        return [shlex.split(ln) for ln in str(step.get("run", "")).splitlines()
                if ln.strip() and not ln.strip().startswith("#")]

    @staticmethod
    def _part(words: list) -> "str | None":
        """段の命令の `--part K/N`（`--part=K/N`）の値（無ければ None）。"""
        for i, w in enumerate(words):
            if w == "--part" and i + 1 < len(words):
                return words[i + 1]
            if w.startswith("--part="):
                return w.split("=", 1)[1]
        return None

    @classmethod
    def problems(cls, jobs: dict, files: list) -> list:
        """段の数え方の誤り（無ければ空）。 jobs は workflow の jobs、 files は試験のファイルの道。"""
        runs = {}                       # 流す物 → [(job, 組を選ぶ環境変数の値の辞書)]
        for job, spec in jobs.items():
            for step in spec.get("steps", []):
                env = step.get("env") or {}
                for words in cls._lines(step):
                    named = set()
                    if "discover" in words and "-s" in words[:-1]:
                        named.add("discover:" + words[words.index("-s") + 1].rstrip("/"))
                    named.update(w for w in words if w in files)
                    named.update(" ".join(c) for c in cls.CHECKS
                                 if any(tuple(words[i:i + len(c)]) == c for i in range(len(words))))
                    for n in named:
                        runs.setdefault(n, []).append(
                            (job, {**env, "--part": cls._part(words)} if n in cls.PARTED else env))
        out = []
        for f in files:
            where = runs.get(f, []) + runs.get("discover:" + str(Path(f).parent.as_posix()), [])
            if f in cls.SPLIT:
                var, parts = cls.SPLIT[f]
                got = sorted(str(env.get(var)) for _, env in where)
                if got != sorted(parts):
                    out.append(f"{f}: 組（{var}）ごとに 1 度ずつ流れていない: {got}")
                elif len({job for job, _ in where}) != len(where):
                    out.append(f"{f}: 組を同じ job で流している")
            elif len(where) != 1:
                out.append(f"{f}: {len(where)} 度流れる（{', '.join(job for job, _ in where) or 'どの job でも流れない'}）")
        for c in cls.CHECKS:
            n = " ".join(c)
            where = runs.get(n, [])
            if n in cls.PARTED and any(env.get("--part") is not None for _, env in where):
                got = sorted(str(env.get("--part")) for _, env in where)
                totals = {g.partition("/")[2] for g in got}
                want = None
                if len(totals) == 1 and next(iter(totals)).isdigit():
                    want = sorted(f"{k}/{next(iter(totals))}" for k in range(1, int(next(iter(totals))) + 1))
                if got != want:
                    out.append(f"{n}: 組（--part）ごとに 1 度ずつ流れていない: {got}")
                elif len({job for job, _ in where}) != len(where):
                    out.append(f"{n}: 組を同じ job で流している")
            elif len(where) != 1:
                out.append(f"{n}: {len(where)} 度流れる")
        dirs = {str(Path(f).parent.as_posix()) for f in files}
        for n, where in runs.items():
            if n.startswith("discover:"):
                if n[len("discover:"):] not in dirs:
                    out.append(f"{n}: 試験のファイルの無い dir を流す")
                elif len(where) != 1:
                    out.append(f"{n}: {len(where)} 度流れる")
        return out

    def setUp(self):
        self.jobs = R.yaml.safe_load((self.ROOT / self.WORKFLOW).read_text(encoding="utf-8"))["jobs"]
        self.files = self.files_of(self.ROOT)

    def test_every_test_and_check_runs_exactly_once(self):
        self.assertIn("scripts/ci/test_run_required_verification.py", self.files)
        self.assertIn("deploy/bundle/test_install_set.py", self.files)
        self.assertFalse([f for f in self.files if f.startswith("templates/")])
        self.assertEqual(self.problems(self.jobs, self.files), [])

    def test_problems_finds_each_shape(self):
        """上の照らしが、 段を落とす・2 度流す・組を欠く・新しい試験を流さない形を見つける。"""
        import copy

        def without(words: str) -> dict:
            jobs = copy.deepcopy(self.jobs)
            for spec in jobs.values():
                spec["steps"] = [s for s in spec.get("steps", []) if words not in str(s.get("run", ""))]
            return jobs

        def twice(words: str) -> dict:
            jobs = copy.deepcopy(self.jobs)
            step = next(s for spec in jobs.values() for s in spec.get("steps", []) if words in str(s.get("run", "")))
            jobs["checks"]["steps"].append(copy.deepcopy(step))
            return jobs

        def part(jobs: dict, value: str) -> list:
            return [s for spec in jobs.values() for s in spec.get("steps", [])
                    if (s.get("env") or {}).get("NEW_REPO_TEST_PART") == value]

        no_heavy = copy.deepcopy(self.jobs)
        for spec in no_heavy.values():
            spec["steps"] = [s for s in spec.get("steps", []) if s not in part(no_heavy, "heavy")]
        two_heavy = copy.deepcopy(self.jobs)
        two_heavy["checks"]["steps"].extend(copy.deepcopy(part(two_heavy, "heavy")))
        cases = {
            "試験の段を落とす": (without("test_run_required_verification.py"), self.files),
            "試験の段を 2 つの job で流す": (twice("test_release_record.py"), self.files),
            "discover の段を落とす": (without("-s deploy/bundle"), self.files),
            "discover の段を 2 度流す": (twice("-s scripts/screen_walk"), self.files),
            "検査の段を落とす": (without("mutation_engine.py self"), self.files),
            "検査の段を 2 度流す": (twice("basic_checks.py"), self.files),
            "組の 1 つを落とす": (no_heavy, self.files),
            "組の 1 つを 2 度流す": (two_heavy, self.files),
            "変異の表の組の 1 つを落とす": (without("mutation_check.py --part 2/2"), self.files),
            "変異の表の組の 1 つを 2 度流す": (twice("mutation_check.py --part 1/2"), self.files),
            "段の無い新しい試験": (self.jobs, [*self.files, "scripts/ci/test_not_wired.py"]),
        }
        for what, (jobs, files) in cases.items():
            with self.subTest(what):
                self.assertTrue(self.problems(jobs, files), what)
        # 組を同じ job で流す（heavy の段を rest の job へ移す）
        same = copy.deepcopy(self.jobs)
        moved = part(same, "heavy")
        for spec in same.values():
            spec["steps"] = [s for s in spec.get("steps", []) if s not in moved]
        rest_job = next(k for k, spec in same.items() if any(s in part(same, "rest") for s in spec.get("steps", [])))
        same[rest_job]["steps"].extend(moved)
        self.assertEqual([p for p in self.problems(same, self.files) if "同じ job" in p],
                         ["scripts/ci/test_new_customer_repo.py: 組を同じ job で流している"])


class OwnWorkflowPinsRuffTest(unittest.TestCase):
    """この Repository の検査は ruff を、 入れる行で版を固定して入れる（`ruff==<数.数…>`。 #700。 範囲・`*`・版の無い物・
    札の付いた版は固定に数えない）。 固定しないと、 新しい版が足した規則の所見で、 どの head の検査も同時に落ちる（判定側では
    2026-12-10 の 0.17.7 で起きた。 MirumeAI/GDM-inspection#1053）。 正本の検査の道具は workflow の段の行をそのまま流すので、
    固定は workflow の行で閉じる。"""

    WORKFLOW = HERE.parents[1] / ".github" / "workflows" / "basic-checks.yml"

    @staticmethod
    def pinned(line: str) -> bool:
        import re
        return re.search(r"(?:^|\s)ruff==[0-9]+(?:\.[0-9]+)*(?:\s|$)", line) is not None

    def test_the_workflow_pins_ruff(self):
        import re
        lines = [ln.strip() for ln in self.WORKFLOW.read_text(encoding="utf-8").splitlines()
                 if re.search(r"\bpip install\b.*\bruff\b", ln) and not ln.strip().startswith("#")]
        self.assertGreater(len(lines), 0, "workflow が ruff を入れていない")
        for line in lines:
            with self.subTest(line=line):
                self.assertTrue(self.pinned(line), "ruff の版を固定していない")

    def test_only_an_exact_version_counts(self):
        self.assertTrue(self.pinned("python -m pip install --quiet ruff==0.17.8"))
        for bad in ("python -m pip install --quiet ruff", "python -m pip install --quiet ruff>=0.17",
                    "python -m pip install --quiet ruff==0.17.*", "python -m pip install --quiet ruff==0.17.8rc1"):
            with self.subTest(bad=bad):
                self.assertFalse(self.pinned(bad))


class ParallelJobsTest(E2E):
    """待ち合わせの無い job は `--jobs` まで同時に流す（#149）。 `needs` の順と結果の表示の順は変えない。"""

    def setUp(self):
        super().setUp()
        # 同時に流すのは枠の数まで（#358）。 機械の CPU の数によらず同時に流せるよう、 枠を決めておく
        from unittest import mock
        patcher = mock.patch.dict(os.environ, {R.SLOTS_ENV: "8"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def two(self, at: Path | None = None, wait_s: int = 20) -> Path:
        """待ち合わせる 2 つの job。 印は at（既定 self.root）に置く。"""
        at = at or self.root
        return _repo(at, self.wf(f"""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: {_meet("a", "b", at, wait_s)}
              b:
                runs-on: ubuntu-latest
                steps:
                  - run: {_meet("b", "a", at, wait_s)}
            """), {})

    def test_independent_jobs_run_at_the_same_time(self):
        p = self.run_it(self.two(), "--jobs", "2")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((self.root / "a.result").read_text().strip(), "together")
        self.assertEqual((self.root / "b.result").read_text().strip(), "together")

    def in_process(self, target: Path, *extra, cpus: int, mem: int | None) -> tuple:
        """CPU の数と空きメモリを決めて、 同じ process で流す（既定の `--jobs` を機械によらずに確かめる。 #219）。"""
        import contextlib
        import io
        from unittest import mock
        self.runs += 1
        out = io.StringIO()
        with mock.patch.object(R, "_cpus", return_value=cpus), \
                mock.patch.object(R, "_available_memory", return_value=mem), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(target), "--head", "pr", "--base", "main", "--canonical", str(target),
                         "--canonical-ref", "main", "--python", f"{PYVER}={sys.executable}",
                         "--work", str(self.root / f"work-{self.runs}"), *extra])
        return rc, out.getvalue()

    def test_the_default_runs_jobs_at_the_same_time(self):
        rc, out = self.in_process(self.two(), cpus=16, mem=64 * 1024 ** 3)
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.root / "a.result").read_text().strip(), "together")
        self.assertIn("同時に流す job の数: 2（--jobs の既定。 使える CPU 16 − 2 = 14・空きメモリ 64.0 GiB", out)
        self.assertIn("job ごとに 8 に絞ります", out)

    def test_the_default_runs_one_at_a_time_on_a_small_machine(self):
        """CPU が少ない・空きメモリが少ない機械では、 既定で 1 つずつ流す（スレッドも絞らない）。"""
        for name, cpus, mem in (("CPU", 3, 64 * 1024 ** 3), ("メモリ", 16, R.JOB_MEMORY * 3 // 2)):
            with self.subTest(name):
                at = self.root / f"small-{self.runs}"
                at.mkdir()
                rc, out = self.in_process(self.two(at, wait_s=3), cpus=cpus, mem=mem)
                self.assertEqual(rc, 0, out)
                self.assertIn("同時に流す job の数: 1（--jobs の既定", out)
                self.assertEqual((at / "a.result").read_text().strip(), "alone")
                self.assertNotIn("に絞ります", out)

    def test_the_default_shows_the_cpus_of_this_machine(self):
        """mock なしでも、 決めた数と根拠（この機械の使える CPU の数）を出す。 記録の行には出さない。"""
        p = self.run_it(self.two())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"（--jobs の既定。 使える CPU {len(os.sched_getaffinity(0))} − 2 = ", p.stdout)
        record = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1, p.stdout)
        self.assertNotIn("CPU", record[0])
        self.assertNotIn("jobs", record[0])

    def test_an_explicit_jobs_is_used_as_given(self):
        """`--jobs N` を渡せば、 今までどおりその数。 既定の根拠の行は出さない。"""
        rc, out = self.in_process(self.two(), "--jobs", "2", cpus=1, mem=None)   # 既定なら 1 つずつになる機械（枠は setUp で 8）
        self.assertEqual(rc, 0, out)
        self.assertNotIn("--jobs の既定", out)
        self.assertEqual((self.root / "a.result").read_text().strip(), "together")

    def test_jobs_1_runs_one_at_a_time(self):
        p = self.run_it(self.two(), "--jobs", "1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((self.root / "a.result").read_text().strip(), "alone",
                         "1 つずつなら、 a が終わるまで b は始まらない")

    def test_needs_and_the_order_of_the_output_are_kept(self):
        """b は a の後（needs）。 c は a と同時に流れ、 先に終わっても、 表示は plan の順（a・b・c）。"""
        at = self.root
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: {_meet("a", "c", at)}; for i in $(seq 200); do [ -e "{at}/c.done" ] && break; sleep 0.1; done; touch "{at}/a.done"
              b:
                runs-on: ubuntu-latest
                needs: a
                steps:
                  - run: test -e "{at}/a.done"
              c:
                runs-on: ubuntu-latest
                steps:
                  - run: {_meet("c", "a", at)}; touch "{at}/c.done"
            """), {})
        p = self.run_it(t, "--jobs", "3")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((at / "a.result").read_text().strip(), "together")
        out = p.stdout
        self.assertLess(out.index("の job a: PASS"), out.index("の job b: PASS"))
        self.assertLess(out.index("の job b: PASS"), out.index("の job c: PASS"))

    def test_a_failed_job_still_stops_its_dependents(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: exit 1
              b:
                runs-on: ubuntu-latest
                needs: a
                steps:
                  - run: echo b
              c:
                runs-on: ubuntu-latest
                steps:
                  - run: echo c
            """), {})
        p = self.run_it(t, "--jobs", "3")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("の job b: 前の job が落ちたので流さない", p.stdout)
        self.assertIn("の job c: PASS", p.stdout)

    def summary_wf(self, a_run: str, b_run: str = "echo b", name: str = "target") -> Path:
        """a・b を同時に流し、 checks がその後に必ず流れて、 どちらかが success でなければ落ちる形（#357）。"""
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: {a_run}
              b:
                runs-on: ubuntu-latest
                steps:
                  - run: {b_run}
              checks:
                runs-on: ubuntu-latest
                needs: [a, b]
                if: ${{{{ always() }}}}
                steps:
                  - name: 分けた job がすべて通ったか
                    if: ${{{{ needs.a.result != 'success' || needs.b.result != 'success' }}}}
                    run: echo "a=${{{{ needs.a.result }}}} b=${{{{ needs.b.result }}}}"; exit 1
                  - run: echo "まとめ a=${{{{ needs.a.result }}}}"
            """), {}, name=name)

    def test_the_summary_job_reads_the_results_of_needs(self):
        """needs.<job>.result を読む（#357）。 全部が通れば checks も通り、 1 つが落ちれば checks も落ちる。"""
        p = self.run_it(self.summary_wf("echo a"), "--jobs", "3")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("の job checks: PASS", p.stdout)
        for at, a_run, b_run in (("a", "exit 1", "echo b"), ("b", "echo a", "exit 1")):
            with self.subTest(at):
                p = self.run_it(self.summary_wf(a_run, b_run, name=f"t-{at}"), "--jobs", "3")
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                block = p.stdout[p.stdout.index("の job checks: "):]
                self.assertTrue(block.startswith("の job checks: FAIL"), p.stdout)   # 流れて落ちる（流さないのではない）
                self.assertRegex(block, r"01 failed +分けた job がすべて通ったか")

    def test_needs_result_is_skipped_when_a_need_did_not_run(self):
        """前の job が流れなかった（skipped）ときの result は skipped（#357）。"""
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                if: false
                steps:
                  - run: echo a
              checks:
                runs-on: ubuntu-latest
                needs: a
                if: ${{ always() }}
                steps:
                  - if: ${{ needs.a.result == 'skipped' }}
                    run: exit 1
            """), {})
        p = self.run_it(t, "--jobs", "2")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("の job checks: FAIL", p.stdout)

    def test_no_job_ran_says_so(self):
        """全部の job が条件で流れないときは、 道具の中の誤りでなく、 理由の分かる文で FAIL にする（#360 の 3）。"""
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                if: false
                steps:
                  - run: echo a
            """), {})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("job が 1 つも流れませんでした", p.stdout)
        self.assertNotIn("道具の中の誤り", p.stdout + p.stderr)

    def test_needs_of_a_job_not_in_needs_is_refused_before_running(self):
        """needs に書いていない job の結果は、 知らない値として流す前に止める（黙って空にしない。 #357）。"""
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo a
              b:
                runs-on: ubuntu-latest
                steps:
                  - run: echo b
              checks:
                runs-on: ubuntu-latest
                needs: a
                if: ${{ always() }}
                steps:
                  - if: ${{ needs.b.result != 'success' }}
                    run: exit 1
            """), {})
        p = self.run_it(t, "--jobs", "2")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("知らない値: needs.b.result", p.stdout + p.stderr)
        self.assertNotIn("の job a: PASS", p.stdout)

    def test_job_concurrency_runs_one_at_a_time(self):
        """job ごとの concurrency があれば、 GitHub が同じ組を同時に流さないので、 1 つずつ流す（#149 の B）。"""
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                concurrency: one
                steps:
                  - run: {_meet("a", "b", self.root, 5)}
              b:
                runs-on: ubuntu-latest
                concurrency: one
                steps:
                  - run: {_meet("b", "a", self.root, 5)}
            """), {})
        p = self.run_it(t, "--jobs", "3")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("job ごとの concurrency があるので", p.stdout)
        self.assertEqual((self.root / "a.result").read_text().strip(), "alone")

    def threads(self, env: str = "") -> Path:
        at = self.root
        step = f"""- run: echo "${{OMP_NUM_THREADS:-none}} ${{OPENCV_FOR_THREADS_NUM:-none}}" > "{at}/$NAME.threads\""""
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            {env}
            jobs:
              a:
                runs-on: ubuntu-latest
                env: {{NAME: a}}
                steps:
                  {step}
              b:
                runs-on: ubuntu-latest
                env: {{NAME: b}}
                steps:
                  {step}
            """), {})

    def test_threads_are_limited_when_jobs_run_together(self):
        """同時に流すときは、 計算の部品のスレッドを「CPU の数 ÷ 同時に流す数」に絞る。"""
        p = self.run_it(self.threads(), "--jobs", "2")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        want = str(max(1, len(os.sched_getaffinity(0)) // 2))
        self.assertEqual((self.root / "a.threads").read_text().split(), [want, want])
        self.assertIn(f"job ごとに {want} に絞ります", p.stdout)

    def test_threads_use_the_number_of_jobs_that_can_run_together(self):
        """--jobs が job の数より多いときは、 同時に流れる数（job の数）で割る。"""
        p = self.run_it(self.threads(), "--jobs", "8")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        want = str(max(1, len(os.sched_getaffinity(0)) // 2))
        self.assertEqual((self.root / "b.threads").read_text().split(), [want, want])

    def test_threads_are_not_limited_one_at_a_time(self):
        p = self.run_it(self.threads(), "--jobs", "1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((self.root / "a.threads").read_text().split(), ["none", "none"])
        self.assertNotIn("に絞ります", p.stdout)

    def test_the_workflow_env_wins_over_the_limit(self):
        p = self.run_it(self.threads('env: {OMP_NUM_THREADS: "1"}'), "--jobs", "2")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((self.root / "a.threads").read_text().split()[0], "1")

    def test_cpus_without_sched_getaffinity(self):
        """`sched_getaffinity` の無い OS（macOS など）でも、 CPU の数を読める。"""
        from unittest import mock
        real = os.sched_getaffinity
        del os.sched_getaffinity
        self.addCleanup(setattr, os, "sched_getaffinity", real)
        with mock.patch.object(os, "cpu_count", return_value=7):
            self.assertEqual(R._cpus(), 7)
        with mock.patch.object(os, "cpu_count", return_value=None):
            self.assertEqual(R._cpus(), 1)

    def test_one_at_a_time_does_not_read_the_cpus(self):
        """1 つずつ流すときは、 CPU の数を読まない（読めなくても流せる）。"""
        import contextlib
        import io
        from unittest import mock
        t = self.threads()
        out = io.StringIO()
        with mock.patch.object(R, "_cpus", side_effect=RuntimeError("読まない")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t), "--canonical-ref", "main",
                         "--jobs", "1", "--list"])
        self.assertEqual(rc, 0, out.getvalue())

    def test_jobs_must_be_positive(self):
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo a
            """), {})
        self.work = self.root / "work-0"
        p = subprocess.run([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                            "--canonical", str(t), "--canonical-ref", "main", "--jobs", "0",
                            "--work", str(self.work)], capture_output=True, text=True, timeout=120)
        self.assertRefused(p, "--jobs は 1 以上")


class StoppedTest(E2E):
    """SIGTERM で止めると、 流している段の process を止め、 次の段を始めず、 job の clone・venv・仮の HOME（`job-*`）を消す（#149）。
    作業の場所と段ごとの記録 `logs/` は残り、 `summary.json` と記録の行は出ない（#429）。"""

    def test_sigterm_stops_the_running_steps_and_cleans_up(self):
        at = self.root
        body = "\n".join(f"""\
              {n}:
                runs-on: ubuntu-latest
                steps:
                  - run: sleep 300 & echo $! > "{at}/{n}.pid"; wait
                  - if: always()
                    run: touch "{at}/{n}.after"
            """ for n in ("a", "b"))
        t = _repo(self.root, self.wf("on: pull_request\njobs:\n" + textwrap.indent(textwrap.dedent(body), "  ")), {})
        self.work = self.root / "work-term"
        proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                                 "--canonical", str(t), "--canonical-ref", "main", "--jobs", "2",
                                 "--work", str(self.work)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            pids = {}
            for _ in range(1200):         # 2 つの段が始まるまで（始まらなければ、 下で落ちる）
                for n in ("a", "b"):
                    f = at / f"{n}.pid"
                    if n not in pids and f.exists() and f.read_text().strip():
                        pids[n] = int(f.read_text())
                if len(pids) == 2 or proc.poll() is not None:
                    break
                time.sleep(0.1)
            self.assertEqual(sorted(pids), ["a", "b"], "2 つの job の段が同時に始まらない")
            proc.send_signal(signal.SIGTERM)
            out, err = proc.communicate(timeout=120)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        self.assertEqual(proc.returncode, 128 + signal.SIGTERM, out + err)
        self.assertIn("止めました", err)
        self.assertNotIn(R.RECORD_PASS, out)
        for n, pid in pids.items():
            for _ in range(50):
                if not _alive(pid):
                    break
                time.sleep(0.1)
            self.assertFalse(_alive(pid), f"{n} の段の process が残った")
            self.assertFalse((at / f"{n}.after").exists(), "止めた後に次の段を始めた")
        self.assertEqual(sorted(x.name for x in self.work.iterdir() if x.name.startswith("job-")), [],
                         "job の作業の場所を消していない")
        # 作業の場所と段ごとの記録は残り、 summary.json と `段ごとの記録:` の行は出ない（#429。 説明と合わせる）
        self.assertTrue((self.work / "logs").is_dir(), "段ごとの記録が残っていない")
        self.assertFalse((self.work / "logs" / "summary.json").exists(), "止めたのに summary.json を書いた")
        self.assertNotIn("段ごとの記録:", out)

    def test_a_previous_stop_does_not_carry_over(self):
        """同じ process で前に止めても、 次の main() は段を流す（止めた印を持ち越さない）。"""
        import contextlib
        import io
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})
        R._stop_all()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t), "--canonical-ref", "main",
                         "--work", str(self.root / "work-again")])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn(R.RECORD_PASS, out.getvalue())

    def test_a_second_signal_does_not_cut_the_cleanup_short(self):
        """1 回目の合図の後に、 すぐ 2 回目（SIGTERM・SIGINT）が届いても、 段を止めて `job-*` を消し終える。"""
        for second in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(second=second.name):
                at = self.root / second.name
                at.mkdir()
                # 作業の場所を大きくして、 消している間に 2 回目が届くようにする
                t = _repo(at, self.wf(f"""\
                    on: pull_request
                    jobs:
                      a:
                        runs-on: ubuntu-latest
                        steps:
                          - run: |
                              mkdir -p "$HOME/many" && cd "$HOME/many" && seq 20000 | xargs touch
                              sleep 300 & echo $! > "{at}/a.pid"; wait
                    """), {})
                self.work = at / "work"
                proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                                         "--canonical", str(t), "--canonical-ref", "main", "--work", str(self.work)],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    pid = None
                    for _ in range(1200):
                        f = at / "a.pid"
                        if f.exists() and f.read_text().strip():
                            pid = int(f.read_text())
                            break
                        if proc.poll() is not None:
                            break
                        time.sleep(0.1)
                    self.assertIsNotNone(pid, "段が始まらない")
                    proc.send_signal(signal.SIGTERM)
                    # 片付けの間（job の作業の場所が残っている間）、 2 回目を送り続ける。 どこで届いても、
                    # 途中でやめないこと。 消し終えたら送るのをやめる（道具の終わりの処理の中で届かせない）
                    for _ in range(12000):
                        if proc.poll() is not None or not any(self.work.glob("job-*")):
                            break
                        proc.send_signal(second)
                        time.sleep(0.01)
                    out, err = proc.communicate(timeout=120)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                # 2 つの合図が Python に渡る前に重なると、 番号の小さい SIGINT を先に受ける（どちらで止めても正しい）
                self.assertIn(proc.returncode, {128 + signal.SIGTERM, 128 + second}, out + err)
                self.assertIn("止めました", err)
                self.assertNotIn("Traceback", err)
                for _ in range(50):
                    if not _alive(pid):
                        break
                    time.sleep(0.1)
                self.assertFalse(_alive(pid), "段の process が残った")
                self.assertEqual([x.name for x in self.work.iterdir() if x.name.startswith("job-")], [],
                                 "2 回目の合図で、 job の作業の場所を消すのを途中でやめた")


class DefaultJobsTest(unittest.TestCase):
    """`--jobs` の既定は、 使える CPU の数 − 2 と、 空きメモリ ÷ 1 job の見込み の小さい方。 1 以上で、 plan の job の数まで（#219）。"""

    G = 1024 ** 3

    def default(self, cpus: int, mem, n_jobs: int) -> tuple:
        from unittest import mock
        with mock.patch.object(R, "_cpus", return_value=cpus), \
                mock.patch.object(R, "_available_memory", return_value=mem):
            return R._default_jobs(n_jobs)

    def test_the_smaller_of_cpus_and_memory_up_to_the_plan(self):
        per = R.JOB_MEMORY
        cases = (((16, 64 * self.G, 20), 14),        # CPU で決まる（2 つ残す）
                 ((16, 64 * self.G, 12), 12),        # plan の job の数まで
                 ((16, 5 * per + 1, 20), 5),         # 空きメモリで決まる
                 ((16, per - 1, 20), 1),             # 空きメモリが 1 job に足りなくても 1
                 ((2, 64 * self.G, 20), 1),          # CPU が 2 以下でも 1
                 ((3, 64 * self.G, 20), 1),
                 ((8, None, 20), 6),                 # 空きメモリが読めなければ CPU だけ
                 ((16, 64 * self.G, 1), 1))
        for args, want in cases:
            with self.subTest(args=args):
                self.assertEqual(self.default(*args)[0], want)

    def test_the_reason_names_the_cpus_and_the_memory(self):
        _, why = self.default(16, 54 * self.G, 20)
        self.assertIn("使える CPU 16 − 2 = 14", why)
        self.assertIn(f"空きメモリ 54.0 GiB ÷ {R.JOB_MEMORY / self.G:g} GiB = {54 * self.G // R.JOB_MEMORY}", why)
        _, why = self.default(16, None, 20)
        self.assertIn("空きメモリは読めない", why)

    def test_available_memory_is_read_from_meminfo(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "meminfo"
            f.write_text("MemTotal:       65768900 kB\nMemFree:  1 kB\nMemAvailable:   56413276 kB\n")
            self.assertEqual(R._available_memory(f), 56413276 * 1024)
            for text in ("MemTotal: 1 kB\n", "MemAvailable: x kB\n", "MemAvailable: 5 MB\n", "MemAvailable:\n", ""):
                with self.subTest(text=text):
                    f.write_text(text)
                    self.assertIsNone(R._available_memory(f))
            self.assertIsNone(R._available_memory(Path(d) / "none"))

    def test_this_machine_can_be_read(self):
        if Path("/proc/meminfo").exists():
            self.assertGreater(R._available_memory(), 0)
        n, _ = R._default_jobs(1000)
        self.assertGreaterEqual(n, 1)


def _hold(me: str, at: Path) -> str:
    """job の段: 始まった印（段の process の組の番号）を置き、 at/release が来るまで待つ（最大 120 秒）。"""
    return (f'echo $$ > "{at}/{me}.started"; for i in $(seq 1200); do [ -e "{at}/release" ] && break; '
            f'sleep 0.1; done; touch "{at}/{me}.done"')


class LockTest(E2E):
    """同じ利用者の検査を重ねない（#219）。 2 本目は 1 本目の終わりを待ち、 `--no-wait` なら止まる。 止めた・落ちた
    ときにロックを残さない。 ロックは試験ごとの一時の置き場（E2E の setUp）で取る。"""

    def setUp(self):
        super().setUp()
        self.addCleanup(self.cleanup_steps)
        # 枠を 1 つにして、 別の Repository の検査も 1 本ずつにする（枠を分け合う形は SlotTest。 #358）
        from unittest import mock
        patcher = mock.patch.dict(os.environ, {R.SLOTS_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def cleanup_steps(self):
        """後ろに残った段（道具を SIGKILL した試験など）を止める。"""
        (self.root / "release").touch()
        for f in self.root.glob("*.started"):
            try:
                os.killpg(int(f.read_text()), signal.SIGKILL)
            except (ValueError, ProcessLookupError, PermissionError):
                pass

    def start(self, name: str, run: str, *extra, origin: str | None = None):
        """1 つの job の検査を後ろで流し始める。 出力（stdout と stderr）はファイルに書く。 origin は架空の
        GitHub の Repository（例 `ExampleOrg/tool-a`）。 渡さなければ GitHub の外の clone（`local/<name>`）。"""
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: {run}
            """), {}, name=name)
        if origin:
            _git(t, "remote", "add", "origin", f"https://github.com/{origin}.git")
        log = self.root / f"{name}.out"
        fh = open(log, "w", encoding="utf-8")
        self.addCleanup(fh.close)
        proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                                 "--canonical", str(t), "--canonical-ref", "main",
                                 "--python", f"{PYVER}={sys.executable}", "--work", str(self.root / f"work-{name}"),
                                 *extra], stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(self.finish, proc)
        return proc, log, _git(t, "rev-parse", "pr")

    @staticmethod
    def finish(proc):
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    def wait_for(self, cond, what: str, proc=None, log: Path | None = None, timeout: float = 120):
        """cond を待つ。 **proc が終わったら、 上限まで待たずに落とす**（壊した版で上限まで待たない）。"""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return
            if proc is not None and proc.poll() is not None:
                if cond():
                    return
                shown = log.read_text(encoding="utf-8") if log else ""
                self.fail(f"{what} が起きないまま、 検査が終わった（終了コード {proc.returncode}）\n{shown}")
            time.sleep(0.1)
        self.fail(f"{what} が起きない")

    def wait_until_waiting_or_done(self, proc, log: Path) -> None:
        """proc が終わるか、 ほかの検査を待ち始めるまで待つ。"""
        self.wait_for(lambda: proc.poll() is not None or "終わるまで待ちます" in log.read_text(encoding="utf-8"),
                      "終わるか待ち始める", proc, log)

    def first(self, origin: str | None = None):
        """1 本目: 段が始まり、 at/release まで終わらない検査。"""
        proc, log, head = self.start("first", _hold("first", self.root), origin=origin)
        self.wait_for(lambda: (self.root / "first.started").exists() and (self.root / "first.started").read_text().strip(),
                      "1 本目の段の始まり", proc, log)
        return proc, log, head

    def lock_file(self) -> Path:
        """ほかの検査が流れている印にする錠（枠 0。 この組では枠は 1 つ。 前の版の道具のロックは #371 で外した）。"""
        return R._slot_path(0)

    def hold_lock(self, record: bytes) -> int:
        """試験の process で枠の錠を持つ（record を持ち主の記録として書く）。 閉じれば外れる。"""
        import fcntl
        fd = os.open(self.lock_file(), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.ftruncate(fd, 0)
            os.pwrite(fd, record, 0)
        except BaseException:
            os.close(fd)
            raise
        return fd

    def assertLockIsFree(self):
        import fcntl
        fd = os.open(self.lock_file(), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # 取れなければ BlockingIOError で落ちる
        finally:
            os.close(fd)

    def test_the_lock_env_is_the_one_the_tests_use(self):
        self.assertEqual(R.LOCK_ENV, LOCK_ENV)
        self.assertEqual(R._lock_base(), self.lock_dir)

    def test_the_default_place_is_under_the_cache_of_the_user(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.root / "c")}):
            os.environ.pop(R.LOCK_ENV)
            self.assertEqual(R._lock_base(), self.root / "c" / "mirumeai")

    def test_a_second_run_waits_for_the_first(self):
        at = self.root
        first, _, head1 = self.first(origin="ExampleOrg/tool-a")
        second, log2, _ = self.start(
            "second", f'if [ -e "{at}/first.done" ]; then echo after; else echo before; fi > "{at}/second.order"',
            origin="ExampleOrg/tool-b")
        self.wait_for(lambda: "終わるまで待ちます" in log2.read_text(encoding="utf-8"), "2 本目の待ちの知らせ",
                      second, log2)
        time.sleep(1.5)                     # 待ちの間に、 2 本目の job が始まらないこと
        self.assertIsNone(second.poll())
        self.assertFalse((at / "second.order").exists(), "1 本目が終わる前に 2 本目の job が始まった")
        self.assertFalse((at / "work-second").exists(), "待つ間に作業の場所を作った")
        text = log2.read_text(encoding="utf-8")
        waiting = [ln for ln in text.splitlines() if "終わるまで待ちます" in ln]
        self.assertEqual(len(waiting), 1, text)
        self.assertIn(f"（ExampleOrg/tool-a・head {head1[:12]}・", waiting[0])
        self.assertRegex(waiting[0], r"・\d{4}-\d\d-\d\d \d\d:\d\d:\d\d に始めた・process \d+）")
        self.assertIn("--no-wait", waiting[0])
        self.assertNotIn(str(self.root), waiting[0], "道を出さない")
        self.assertNotIn("同時に流す job の数", text, "待つ前に同時に流す数を決めた")
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0)
        self.assertEqual(second.wait(120), 0, log2.read_text(encoding="utf-8"))
        self.assertEqual((at / "second.order").read_text().strip(), "after")
        text = log2.read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^待ち終えました（\d+ 秒）$")
        self.assertRegex(text, rf"(?m)^{R.RECORD_PASS}（")
        # 同時に流す数（既定）は、 待ち終えた後に、 その時の空きメモリで決める（#219 の Reviewer A）
        self.assertLess(text.index("待ち終えました"), text.index("同時に流す job の数: 1（--jobs の既定"))
        self.assertLockIsFree()
        self.assertEqual(self.lock_file().read_bytes(), b"", "終わったら持ち主の記録を消す")

    def test_no_wait_stops_while_another_runs(self):
        """`--no-wait` なら待たずに止まる。 持ち主が別の顧客 Repository なら、 その名前を出さない（架空の名前で確かめる）。"""
        at = self.root
        first, _, head1 = self.first(origin="ExampleOrg/customer-alpha-part")
        second, log2, _ = self.start("second", f'touch "{at}/second.ran"', "--no-wait",
                                     origin="ExampleOrg/customer-beta-part")
        self.wait_until_waiting_or_done(second, log2)
        self.assertEqual(second.poll(), 2, log2.read_text(encoding="utf-8"))
        text = log2.read_text(encoding="utf-8")
        self.assertRegex(text, rf"(?m)^流せません: 同じ利用者の別の検査が流れています（顧客 Repository・head {head1[:12]}・"
                               r".*）。 --no-wait なので待たずに止めます$")
        self.assertNotIn("alpha", text, "別の顧客 Repository の名前を出した")
        self.assertNotIn("終わるまで待ちます", text)
        self.assertNotIn(R.RECORD_PASS, text)
        self.assertFalse((at / "second.ran").exists())
        self.assertFalse((at / "work-second").exists(), "止めるときは作業の場所を作らない")
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0)

    def test_the_lock_is_not_left_when_the_run_is_stopped(self):
        """流している検査を SIGTERM で止めると、 すぐ次の検査が流せる。"""
        at = self.root
        first, log1, _ = self.first()
        first.send_signal(signal.SIGTERM)
        self.assertEqual(first.wait(120), 128 + signal.SIGTERM, log1.read_text(encoding="utf-8"))
        self.assertLockIsFree()
        second, log2, _ = self.start("second", "echo ok", "--no-wait")
        self.assertEqual(second.wait(120), 0, log2.read_text(encoding="utf-8"))
        self.assertFalse((at / "first.done").exists())

    def test_the_lock_is_not_left_when_the_tool_dies(self):
        """道具が落ちても（SIGKILL。 後片付けの処理は動かない）、 OS がロックを外す。 段の process は、 道具が止まらず
        後ろに残っても、 ロックを持たない（fd は子に渡らない）。"""
        at = self.root
        first, _, _ = self.first()
        step = int((at / "first.started").read_text())
        first.kill()
        first.wait(120)
        self.assertTrue(_alive(step), "段の process が残っていない（この試験の前提）")
        self.assertLockIsFree()
        second, log2, _ = self.start("second", "echo ok", "--no-wait")
        self.assertEqual(second.wait(120), 0, log2.read_text(encoding="utf-8"))

    def test_stopping_a_waiting_run_leaves_the_holder_alone(self):
        """待っている検査を止めても（SIGTERM・Ctrl-C）、 traceback を出さず、 何も流さず、 持ち主の記録を消さない。"""
        at = self.root
        first, _, head1 = self.first()
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(sig=sig.name):
                name = f"waiter-{sig.name}"
                w, logw, _ = self.start(name, f'touch "{at}/{name}.ran"')
                self.wait_for(lambda: "終わるまで待ちます" in logw.read_text(encoding="utf-8"), "待ちの知らせ", w, logw)
                w.send_signal(sig)
                self.assertEqual(w.wait(120), 128 + sig, logw.read_text(encoding="utf-8"))
                text = logw.read_text(encoding="utf-8")
                self.assertIn("止めました（job を流す前。 何も流していません）", text)
                self.assertNotIn("Traceback", text)
                self.assertFalse((at / f"{name}.ran").exists())
                self.assertFalse((at / f"work-{name}").exists())
        third, log3, _ = self.start("third", "echo ok", "--no-wait")
        self.wait_until_waiting_or_done(third, log3)
        self.assertEqual(third.poll(), 2, log3.read_text(encoding="utf-8"))
        # GitHub の外の clone（local/<フォルダの名前>）の持ち主は、 名前を出さずに「手元の clone」と出す
        self.assertIn(f"（手元の clone・head {head1[:12]}・", log3.read_text(encoding="utf-8"),
                      "待っていた検査が、 持ち主の記録を消した")
        self.assertNotIn("local/first", log3.read_text(encoding="utf-8"))
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0)

    def test_work_that_appears_while_waiting_is_checked_again(self):
        """ロックを待つ間に同じ道へ開いた dir が現れても、 照らし直して止める（#231。 待つ前の照らしだけでは抜ける）。"""
        held = [self.hold_lock(b"{}")]

        def release():
            while held:
                os.close(held.pop())
        self.addCleanup(release)                         # 途中で落ちても、 持たせたロックを閉じる
        work = self.root / "late-work"
        proc, log, _ = self.start("late", "echo ok", "--work", str(work))   # 後の --work が先の物に勝つ
        self.wait_for(lambda: "終わるまで待ちます" in log.read_text(encoding="utf-8"), "ロックを待ち始める", proc, log)
        work.mkdir()
        os.chmod(work, 0o770)
        release()                                        # ロックを外して、 道具に進ませる
        self.assertEqual(proc.wait(120), 2, log.read_text(encoding="utf-8"))
        self.assertIn("グループか others の権限", log.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o770, "権限は変えない")
        self.assertEqual(list(work.iterdir()), [], "止めるときは何も置かない")
        self.assertLockIsFree()

    def test_existing_unusable_work_stops_without_waiting_for_the_lock(self):
        """既にある使えない作業の場所は、 ロックを待たずに止める（#231。 待ってから止めると、 ほかの検査の終わりまで待たせる）。"""
        fd = self.hold_lock(b"{}")
        self.addCleanup(os.close, fd)
        work = self.root / "open-work"
        work.mkdir()
        os.chmod(work, 0o770)
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {}, name="early")
        proc, log = self.run_bg([str(t), "--python", f"{PYVER}={sys.executable}", "--work", str(work)], "early")
        self.assertEqual(proc.poll(), 2, log.read_text(encoding="utf-8"))
        self.assertIn("グループか others の権限", log.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o770, "権限は変えない")
        self.assertEqual(list(work.iterdir()), [], "止めるときは何も置かない")

    def test_list_and_refusals_do_not_take_the_lock(self):
        """`--list` と、 流す前に止まるとき（知らない書き方）は、 ロックを待たない。"""
        fd = self.hold_lock(b"{}")
        self.addCleanup(os.close, fd)
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - uses: example/unknown@v1
            """), {})
        proc, log = self.run_bg([str(t), "--work", str(self.root / "work-x")], "refused")
        self.assertEqual(proc.poll(), 2, log.read_text(encoding="utf-8"))
        self.assertIn("流せません", log.read_text(encoding="utf-8"))
        self.assertFalse((self.root / "work-x").exists())
        ok = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {}, name="ok")
        proc, log = self.run_bg([str(ok), "--list"], "list")
        self.assertEqual(proc.poll(), 0, log.read_text(encoding="utf-8"))
        self.assertIn("同時に流す job の数: 1（--jobs の既定", log.read_text(encoding="utf-8"))

    def run_bg(self, args: list, name: str):
        """道具を後ろで流し、 終わるか待ち始めるまで待つ（待ち始めたら、 上限まで待たずに落とす）。"""
        log = self.root / f"{name}.out"
        fh = open(log, "w", encoding="utf-8")
        self.addCleanup(fh.close)
        target = args[0]
        proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), target, "--head", "pr", "--base", "main",
                                 "--canonical", target, "--canonical-ref", "main", *args[1:]],
                                stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(self.finish, proc)
        self.wait_until_waiting_or_done(proc, log)
        self.assertIsNotNone(proc.poll(), "ロックを待った\n" + log.read_text(encoding="utf-8"))
        return proc, log

    def test_the_name_of_the_holder_is_shown_only_when_it_is_safe(self):
        """待つ・止まるときの知らせに、 別の顧客の顧客 Repository の名前と、 GitHub の外の clone のフォルダの名前を
        出さない（同じ利用者が別の顧客の検査を流すと、 ある顧客の検査の記録に載る。 #219 の Reviewer B）。 名前は架空。"""
        import json
        cases = (("ExampleOrg/customer-alpha-part", "ExampleOrg/customer-beta-part", "顧客 Repository"),
                 ("ExampleOrg/Customer-Alpha-Part", "ExampleOrg/tool-a", "顧客 Repository"),
                 ("ExampleOrg/customer-alpha-part", "ExampleOrg/customer-alpha-part", "ExampleOrg/customer-alpha-part"),
                 ("ExampleOrg/tool-a", "ExampleOrg/customer-beta-part", "ExampleOrg/tool-a"),
                 ("ExampleOrg/tool-a", "ExampleOrg/tool-b", "ExampleOrg/tool-a"),
                 ("local/alpha-case-folder", "ExampleOrg/tool-a", "手元の clone"),
                 ("local/alpha-case-folder", "local/alpha-case-folder", "local/alpha-case-folder"))
        for holder, own, want in cases:
            with self.subTest(holder=holder, own=own):
                self.assertEqual(R._holder_repo(holder, own), want)
                fd = self.hold_lock(json.dumps({"repository": holder, "head": "b" * 40}).encode())
                try:
                    shown = R._holder(fd, own)
                finally:
                    os.close(fd)
                self.assertTrue(shown.startswith(f"{want}・head {'b' * 12}"), shown)
                if want != holder:
                    self.assertNotIn("alpha", shown.lower())

    def test_the_default_is_decided_after_taking_the_lock(self):
        """既定の同時に流す数は、 ロックを取った後の空きメモリで決める（待つ間に空きメモリが変わる。 #219 の
        Reviewer A）。 空きメモリの mock は、 道具がロックを持つ間だけ多い値を返す。"""
        import contextlib
        import fcntl
        import io
        from unittest import mock
        t = ParallelJobsTest.two(self, self.root, wait_s=3)

        def memory():
            try:
                fd = os.open(self.lock_dir / R.SLOT_DIR / f"{R.SLOT_PREFIX}0.lock", os.O_RDWR)
            except FileNotFoundError:
                return R.JOB_MEMORY                       # まだロックを取っていない: 1 つずつの空き
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fd, fcntl.LOCK_UN)
                return R.JOB_MEMORY                       # 誰もロックを持っていない: 1 つずつの空き
            except BlockingIOError:
                return 64 * 1024 ** 3                     # 道具が枠を持っている: 同時に流せる空き
            finally:
                os.close(fd)

        out = io.StringIO()
        os.environ[R.SLOTS_ENV] = "2"           # setUp の 1 を上書き（patch.dict が元に戻す）
        with mock.patch.object(R, "_cpus", return_value=16), mock.patch.object(R, "_available_memory", side_effect=memory), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t), "--canonical-ref", "main",
                         "--python", f"{PYVER}={sys.executable}", "--work", str(self.root / "work-after")])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("同時に流す job の数: 2（--jobs の既定", out.getvalue())
        self.assertEqual((self.root / "a.result").read_text().strip(), "together")

    def test_the_record_of_the_holder_cannot_break_the_output(self):
        """持ち主の記録は同じ利用者のほかの process が書くもの。 行を崩す字・形の違う値・読めない記録でも、
        記録の行に似た行を作らず、 道や値をそのまま出さない。"""
        import json
        ok = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})
        records = {
            "崩す字": json.dumps({"repository": "x\n" + R.RECORD_PASS + "（", "head": "/home/user/secret",
                                 "started": "now\nx", "pid": "1"}).encode(),
            "読めない": b"\xff\xfe not json",
            "長い": json.dumps({"repository": "r" * 3000, "head": "a" * 40}).encode(),
        }
        for name, record in records.items():
            with self.subTest(name):
                fd = self.hold_lock(record)
                try:
                    p = self.run_it(ok, "--no-wait")
                finally:
                    os.close(fd)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertNotRegex(p.stdout + p.stderr, rf"(?m)^\s*{R.RECORD_PASS}")
                self.assertNotIn("/home/user", p.stderr)
                line = [ln for ln in p.stderr.splitlines() if "別の検査が流れています" in ln]
                self.assertEqual(len(line), 1, p.stderr)
                self.assertLess(len(line[0]), 400)
                if name == "崩す字":
                    self.assertIn("x\\u000a" + R.RECORD_PASS, line[0])
                    self.assertIn("head は不明・始めた時刻は不明）", line[0])
                if name == "読めない":
                    self.assertIn("ロックを持つ検査の記録を読めません", line[0])
                if name == "長い":
                    self.assertIn("r" * 100 + f"・head {'a' * 12}・", line[0])
                    self.assertNotIn("r" * 101, line[0])

    def test_the_lock_is_held_while_jobs_run_and_released_after_an_unexpected_error(self):
        """job を流す間は持ち主の記録を書いてロックを持ち、 道具の中の誤りで止まっても外す（同じ process で
        次の main() も流せる）。"""
        import contextlib
        import fcntl
        import io
        import json
        from unittest import mock
        t = _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})
        seen = {}

        def broken(*_args, **_kw):
            # job の間は、 同じ Repository のロックと枠を持って記録を書き、 順番のロックは外している（#358）
            for path in (R._repo_lock_path("local/target"), R._slot_path(0)):
                fd = os.open(path, os.O_RDWR)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    seen[path.name] = json.loads(os.pread(fd, 4096, 0))
                finally:
                    os.close(fd)
            seen["queue_free"] = R._queue_path().read_bytes() == b""
            qfd = os.open(R._queue_path(), os.O_RDWR)
            try:
                fcntl.flock(qfd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # 順番のロックは外している
            finally:
                os.close(qfd)
            raise RuntimeError("壊れた")

        out = io.StringIO()
        with mock.patch.object(R, "_run_job", side_effect=broken), mock.patch.object(R, "_rmtree"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t), "--canonical-ref", "main",
                         "--jobs", "1", "--work", str(self.root / "work-broken")])
        self.assertEqual(rc, 1, out.getvalue())
        self.assertTrue(seen.pop("queue_free"))
        self.assertEqual(len(seen), 2, seen)
        for rec in seen.values():
            self.assertEqual(rec.get("repository"), "local/target")
            self.assertEqual(rec.get("head"), _git(t, "rev-parse", "pr"))
            self.assertEqual(rec.get("pid"), os.getpid())
        self.assertLockIsFree()
        for f in [f for f in self.lock_dir.rglob("*") if f.is_file()]:
            self.assertEqual(f.read_bytes(), b"", f.name)
            fd = os.open(f, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(t), "--head", "pr", "--base", "main", "--canonical", str(t), "--canonical-ref", "main",
                         "--python", f"{PYVER}={sys.executable}", "--no-wait", "--work", str(self.root / "work-again")])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertLockIsFree()

    def ok_repo(self) -> Path:
        return _repo(self.root, self.wf("""\
            on: pull_request
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo ok
            """), {})

    def test_the_lock_file_is_only_for_the_user(self):
        """作るときも、 前からあるときも、 この利用者だけが読み書きできる形にする。"""
        t = self.ok_repo()
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lock = self.lock_file()
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)
        lock.chmod(0o644)
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)

    def test_a_planted_link_is_not_followed(self):
        """ロックの道に置いた symlink・hard link の先のファイルを、 切り詰めない（流さずに止める）。"""
        t = self.ok_repo()
        lock = self.lock_file()
        for kind in ("symlink", "hardlink"):
            with self.subTest(kind):
                victim = self.root / f"victim-{kind}"
                victim.write_text("大事な中身")
                if kind == "symlink":
                    lock.symlink_to(victim)
                else:
                    os.link(victim, lock)
                p = self.run_it(t)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn("流せません: 同じ利用者の検査の錠を取れません", p.stderr)
                self.assertNotIn(R.RECORD_PASS, p.stdout)
                self.assertEqual(victim.read_text(), "大事な中身")
                self.assertFalse(self.work.exists())
                lock.unlink()



class SlotTest(E2E):
    """同じ利用者の検査は、 同時に流す job の枠を分け合う（#358）。 別の Repository の検査は空いた枠で同時に流れ、
    同じ Repository の検査は重ねない。 多くの枠が要る検査が待つ間に、 後から来た検査が枠を取って追い越さない。
    LockTest の部品を借りる（継ぐと LockTest の試験も枠 2 で流れる）。"""

    cleanup_steps = LockTest.cleanup_steps
    start = LockTest.start
    finish = staticmethod(LockTest.finish)
    wait_for = LockTest.wait_for
    wait_until_waiting_or_done = LockTest.wait_until_waiting_or_done
    first = LockTest.first

    def setUp(self):
        super().setUp()
        self.addCleanup(self.cleanup_steps)
        from unittest import mock
        patcher = mock.patch.dict(os.environ, {R.SLOTS_ENV: "2"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_jobs(self, name: str, runs: list, *extra, origin: str | None = None):
        """job を len(runs) 個持つ検査を後ろで流し始める。"""
        body = "on: pull_request\njobs:\n" + "".join(
            f"  j{k}:\n    runs-on: ubuntu-latest\n    steps:\n      - run: {r}\n" for k, r in enumerate(runs))
        t = _repo(self.root, self.wf(body), {}, name=name)
        if origin:
            _git(t, "remote", "add", "origin", f"https://github.com/{origin}.git")
        log = self.root / f"{name}.out"
        fh = open(log, "w", encoding="utf-8")
        self.addCleanup(fh.close)
        proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                                 "--canonical", str(t), "--canonical-ref", "main",
                                 "--python", f"{PYVER}={sys.executable}", "--work", str(self.root / f"work-{name}"),
                                 *extra], stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(self.finish, proc)
        return proc, log

    def test_another_repository_runs_in_a_free_slot(self):
        """1 本目が枠を 1 つ使う間に、 別の Repository の 2 本目は空いた枠で同時に流れる。"""
        at = self.root
        first, log1, _ = self.first(origin="ExampleOrg/tool-a")
        second, log2, _ = self.start("second", f'touch "{at}/second.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(second.wait(120), 0, log2.read_text(encoding="utf-8"))
        self.assertTrue((at / "second.ran").exists())
        self.assertFalse((at / "first.done").exists(), "1 本目が終わる前に流れたこと")
        self.assertIn("同じ利用者の検査で分け合う枠: 1 を取った（枠 2・ほかの検査が使っている枠 1。",
                      log2.read_text(encoding="utf-8"))
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0, log1.read_text(encoding="utf-8"))

    def test_slots_left_over_are_given_back_while_the_last_job_runs(self):
        """2 つの job の検査で、 短い job が終わり長い job だけが残ったら、 余った枠を返す。 その間に、 別の
        Repository の 1 つの job の検査が流れる（多くの job の検査が、 最後の長い job の間も枠を丸ごと持たない）。"""
        import fcntl
        at = self.root
        big, logb = self.start_jobs("big", [f'touch "{at}/big.j0"', _hold("bigj1", at)], "--jobs", "2",
                                    origin="ExampleOrg/tool-a")
        self.wait_for(lambda: (at / "big.j0").exists() and (at / "bigj1.started").exists(), "2 つの job の始まり",
                      big, logb)

        def a_slot_is_free() -> bool:
            for k in range(2):
                fd = os.open(R._slot_path(k), os.O_RDWR)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return True
                except BlockingIOError:
                    pass
                finally:
                    os.close(fd)
            return False
        self.wait_for(a_slot_is_free, "余った枠を返す", big, logb)
        small, logs, _ = self.start("small", f'touch "{at}/small.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(small.wait(120), 0, logs.read_text(encoding="utf-8"))
        self.assertFalse((at / "bigj1.done").exists(), "長い job が終わる前に流れたこと")
        (at / "release").touch()
        self.assertEqual(big.wait(120), 0, logb.read_text(encoding="utf-8"))

    def test_the_same_repository_waits(self):
        """同じ Repository の検査は、 枠が空いていても重ねない（`--no-wait` なら止まる・待つなら終わりを待つ）。"""
        at = self.root
        first, _, head1 = self.first(origin="ExampleOrg/tool-a")
        quick, logq, _ = self.start("quick", f'touch "{at}/quick.ran"', "--no-wait", origin="ExampleOrg/tool-a")
        self.wait_until_waiting_or_done(quick, logq)
        self.assertEqual(quick.poll(), 2, logq.read_text(encoding="utf-8"))
        self.assertIn(f"流せません: 同じ Repository の別の検査が流れています（ExampleOrg/tool-a・head {head1[:12]}・",
                      logq.read_text(encoding="utf-8"))
        second, log2, _ = self.start("second", f'test -e "{at}/first.done" && touch "{at}/second.ran"',
                                     origin="ExampleOrg/tool-a")
        self.wait_for(lambda: "同じ Repository の別の検査が流れているので、 終わるまで待ちます" in log2.read_text(encoding="utf-8"),
                      "同じ Repository の待ちの知らせ", second, log2)
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0)
        self.assertEqual(second.wait(120), 0, log2.read_text(encoding="utf-8"))
        self.assertTrue((at / "second.ran").exists())
        self.assertFalse((at / "quick.ran").exists())

    def test_a_waiting_run_is_not_overtaken(self):
        """1 本目が枠を全部（2 つ）使う間、 2 本目は順番を持って枠を待つ。 その後に来た 3 本目は、 枠が空いても
        2 本目を追い越さない（順番のロックを待つ）。"""
        at = self.root
        first, log1 = self.start_jobs("first", [_hold("f0", at), _hold("f1", at)], "--jobs", "2",
                                      origin="ExampleOrg/tool-a")
        self.wait_for(lambda: (at / "f0.started").exists() and (at / "f1.started").exists(), "1 本目の 2 つの job",
                      first, log1)
        second, log2, _ = self.start("second", f'touch "{at}/second.ran"', origin="ExampleOrg/tool-b")
        self.wait_for(lambda: "同じ利用者の別の検査が流れているので、 終わるまで待ちます" in log2.read_text(encoding="utf-8"),
                      "2 本目の枠の待ち", second, log2)
        # 2 本目は、 枠を取った行を出してから順番のロックを外す。 3 本目の job が流れるのはその後
        third, log3, _ = self.start("third", f'grep -q "分け合う枠" "{log2}" && touch "{at}/third.ran"',
                                    origin="ExampleOrg/tool-c")
        self.wait_for(lambda: "終わるまで待ちます" in log3.read_text(encoding="utf-8"), "3 本目の待ち", third, log3)
        time.sleep(1.5)
        self.assertIsNone(second.poll())
        self.assertIsNone(third.poll(), "3 本目が 2 本目を追い越した\n" + log3.read_text(encoding="utf-8"))
        (at / "release").touch()
        for proc, log in ((first, log1), (second, log2), (third, log3)):
            self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertTrue((at / "third.ran").exists(), "3 本目は 2 本目の後に流れた")

    def test_a_run_starts_with_the_free_slots_and_grows(self):
        """枠 2 のうち 1 つを 1 本目が使う間、 3 つの job の 2 本目は空いた 1 つで流れ始め（1 つずつ）、 1 本目が
        終わると枠を足して 2 つを同時に流す。 持っている枠より多くは同時に流さない。"""
        at = self.root
        first, log1, _ = self.first(origin="ExampleOrg/tool-a")
        wait_pair = (f'for i in $(seq 200); do [ -e "{at}/g1.on" ] && [ -e "{at}/g2.on" ] && touch "{at}/together" '
                     f'&& break; sleep 0.1; done')
        big, logb = self.start_jobs("big", [_hold("g0", at), f'touch "{at}/g1.on"; {wait_pair}',
                                            f'touch "{at}/g2.on"; {wait_pair}'], origin="ExampleOrg/tool-b")
        self.wait_for(lambda: (at / "g0.started").exists(), "空いた 1 つの枠での始まり", big, logb)
        self.assertIn("同じ利用者の検査で分け合う枠: 1 を取った（枠 2・ほかの検査が使っている枠 1", logb.read_text(encoding="utf-8"))
        time.sleep(1.5)
        self.assertFalse((at / "g1.on").exists() or (at / "g2.on").exists(), "枠 1 つで 2 つ目の job を流した")
        (at / "release").touch()
        self.assertEqual(first.wait(120), 0, log1.read_text(encoding="utf-8"))
        self.assertEqual(big.wait(120), 0, logb.read_text(encoding="utf-8"))
        self.assertIn("空いた枠を足しました（持っている枠 2）", logb.read_text(encoding="utf-8"))
        self.assertTrue((at / "together").exists(), "足した枠で 2 つを同時に流していない")

    def test_a_lone_run_uses_the_free_slots_together(self):
        """ほかの検査が無ければ、 空いた枠の数まで同時に流す。"""
        at = self.root
        both = f'for i in $(seq 100); do [ -e "{at}/h0.on" ] && [ -e "{at}/h1.on" ] && touch "{at}/together" && break; sleep 0.1; done'
        proc, log = self.start_jobs("lone", [f'touch "{at}/h0.on"; {both}', f'touch "{at}/h1.on"; {both}'],
                                    origin="ExampleOrg/tool-b")
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertIn("同じ利用者の検査で分け合う枠: 2 を取った（枠 2・ほかの検査が使っている枠 0", log.read_text(encoding="utf-8"))
        self.assertTrue((at / "together").exists())

    def test_no_wait_stops_when_no_slot_is_free(self):
        """枠が全部使われていれば、 `--no-wait` は待たずに止まり、 何も流さない。"""
        at = self.root
        import fcntl
        holders = []
        for k in range(2):
            fd = os.open(R._slot_path(k), os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.pwrite(fd, b'{"repository": "ExampleOrg/tool-z", "head": "' + b"c" * 40 + b'"}', 0)
            holders.append(fd)
        self.addCleanup(lambda: [os.close(fd) for fd in holders])
        proc, log, _ = self.start("blocked", f'touch "{at}/blocked.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(proc.wait(120), 2, log.read_text(encoding="utf-8"))
        self.assertIn(f"流せません: 同じ利用者の別の検査が流れています（ExampleOrg/tool-z・head {'c' * 12}・",
                      log.read_text(encoding="utf-8"))
        self.assertFalse((at / "blocked.ran").exists())
        self.assertFalse((at / "work-blocked").exists())

    def test_an_explicit_jobs_is_bounded_by_the_slots(self):
        """`--jobs` を渡しても、 同時に流すのは持っている枠の数まで（枠の合計を超えない。 #358 の Reviewer A・B）。"""
        at = self.root
        all3 = " && ".join(f'[ -e "{at}/e{k}.on" ]' for k in range(3))
        runs = [f'touch "{at}/e{k}.on"; for i in $(seq 20); do {all3} && touch "{at}/three"; sleep 0.1; done; '
                f'rm -f "{at}/e{k}.on"' for k in range(3)]
        proc, log = self.start_jobs("given", runs, "--jobs", "3", "--no-wait")
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertIn("同じ利用者の検査で分け合う枠: 2 を取った", log.read_text(encoding="utf-8"))
        self.assertFalse((at / "three").exists(), "枠 2 つで 3 つの job を同時に流した")
        self.assertIn("同時に流す数 2 まで", log.read_text(encoding="utf-8"))
        self.assertIn("job を同時に 2 つまで流す", log.read_text(encoding="utf-8"))

    def test_the_new_lock_files_are_only_for_the_user(self):
        """新しい形の錠の dir は本人だけ（0700）。 そうでない dir・symlink の dir・置いた symlink と hard link の
        錠のファイルでは流さずに止め、 先のファイルを切り詰めない（#358 の Reviewer B）。"""
        ok = lambda name: self.start(name, f'touch "{self.root}/{name}.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        proc, log, _ = ok("fresh")
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        d = self.lock_dir / R.SLOT_DIR
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)
        for path in (R._queue_path(), R._slot_path(0), R._repo_lock_path("ExampleOrg/tool-b")):
            for kind in ("symlink", "hardlink"):
                with self.subTest(file=path.name, kind=kind):
                    victim = self.root / f"victim-{path.name}-{kind}"
                    victim.write_text("大事な中身")
                    path.unlink(missing_ok=True)
                    path.symlink_to(victim) if kind == "symlink" else os.link(victim, path)
                    name = f"x{abs(hash((path.name, kind))) % 10 ** 6}"
                    proc, log, _ = ok(name)
                    self.assertEqual(proc.wait(120), 2, log.read_text(encoding="utf-8"))
                    self.assertIn("流せません: 同じ利用者の検査の錠を取れません", log.read_text(encoding="utf-8"))
                    self.assertEqual(victim.read_text(), "大事な中身")
                    self.assertFalse((self.root / f"{name}.ran").exists())
                    path.unlink()
        d.chmod(0o750)
        proc, log, _ = ok("open-dir")
        self.assertEqual(proc.wait(120), 2, log.read_text(encoding="utf-8"))
        self.assertIn("この利用者だけの dir ではありません", log.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o750, "権限は変えない")
        d.chmod(0o700)
        real = self.root / "elsewhere"
        d.rename(real)
        d.symlink_to(real)
        proc, log, _ = ok("link-dir")
        self.assertEqual(proc.wait(120), 2, log.read_text(encoding="utf-8"))

    def test_a_lock_outside_the_place_is_not_opened(self):
        """錠の置き場（mirumeai/rv-locks）の外の道は開かず、 作らない（#371 の Reviewer B）。"""
        state = {}
        outside = self.root / "elsewhere" / "x.lock"
        with self.assertRaises(OSError):
            R._open_lock(state, outside)
        self.assertFalse(outside.parent.exists())
        self.assertEqual(state.get("locks", []), [])
        fd = R._open_lock(state, R._slot_path(0))
        self.assertEqual([e["fd"] for e in state["locks"]], [fd])
        R._drop(state, fd)
        os.close(state.pop("dir_fd"))

    def test_the_lock_of_the_old_tool_is_not_used(self):
        """前の版の道具のロック（1 本ずつの形）は持たず、 作らない（#371。 前の版の道具を使う検査は残っていない）。"""
        import fcntl
        old = self.lock_dir / "required-verification.lock"
        t = LockTest.ok_repo(self)
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(old.exists())
        self.lock_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(old, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # 前の版の取り方で持たれていても待たない
            p = self.run_it(t, "--no-wait")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        finally:
            os.close(fd)

    def test_the_slots_env_must_be_a_positive_number(self):
        for bad in ("0", "-1", "x", ""):
            with self.subTest(bad=bad):
                os.environ[R.SLOTS_ENV] = bad
                with self.assertRaises(OSError):
                    R._slot_total()
        os.environ.pop(R.SLOTS_ENV)
        from unittest import mock
        with mock.patch.object(R, "_cpus", return_value=16):
            self.assertEqual(R._slot_total(), 16 - R.SPARE_CPUS)
        with mock.patch.object(R, "_cpus", return_value=2):
            self.assertEqual(R._slot_total(), 1)

class SlotFollowupTest(E2E):
    """枠の残りの直し（#365）。 スレッドの絞りは job を流し始めるときの枠の様子で決め、 needs を待つ job の分の枠は
    持たず、 順番を待つ検査は来た順に取る。 錠は照らした dir の fd から開く。 SlotTest の部品を借りる（継ぐと
    SlotTest の試験も流れる）。"""

    cleanup_steps = LockTest.cleanup_steps
    start = LockTest.start
    finish = staticmethod(LockTest.finish)
    wait_for = LockTest.wait_for
    start_jobs = SlotTest.start_jobs

    def setUp(self):
        super().setUp()
        self.addCleanup(self.cleanup_steps)
        from unittest import mock
        patcher = mock.patch.dict(os.environ, {R.SLOTS_ENV: "2"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_wf(self, name: str, body: str, *extra, origin: str):
        t = _repo(self.root, self.wf("on: pull_request\njobs:\n" + body), {}, name=name)
        _git(t, "remote", "add", "origin", f"https://github.com/{origin}.git")
        log = self.root / f"{name}.out"
        fh = open(log, "w", encoding="utf-8")
        self.addCleanup(fh.close)
        proc = subprocess.Popen([sys.executable, "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main",
                                 "--canonical", str(t), "--canonical-ref", "main",
                                 "--python", f"{PYVER}={sys.executable}", "--work", str(self.root / f"work-{name}"),
                                 *extra], stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(self.finish, proc)
        return proc, log

    def hold_free_slots(self, n: int) -> list:
        """試験の process で、 空いている枠を n 個持つ（閉じれば外れる）。"""
        import fcntl
        held = []
        for k in range(R._slot_total()):
            if len(held) == n:
                break
            fd = os.open(R._slot_path(k), os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held.append(fd)
            except BlockingIOError:
                os.close(fd)
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        self.assertEqual(len(held), n, "空いている枠が足りない")
        return held

    def test_threads_follow_the_slots_when_a_job_starts(self):
        """needs で続く job は、 流し始めるときにほかの検査が使っている枠を除いた CPU で絞る（#365）。"""
        cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
        if cpus < 4:
            self.skipTest("CPU が 4 つ未満（絞りの数が変わらない）")
        os.environ[R.SLOTS_ENV] = "4"
        at = self.root
        body = (f"  j0:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo \"${{OMP_NUM_THREADS:-none}}\" > \"{at}/j0.threads\"; {_hold('j0', at)}\n"
                f"  j1:\n    runs-on: ubuntu-latest\n    needs: [j0]\n    steps:\n      - run: echo \"${{OMP_NUM_THREADS:-none}}\" > \"{at}/j1.threads\"\n")
        proc, log = self.start_wf("threads", body, "--jobs", "2", origin="ExampleOrg/tool-a")
        self.wait_for(lambda: (at / "j0.started").exists(), "1 つ目の job の始まり", proc, log)
        self.hold_free_slots(2)                     # 後から来た検査が枠を 2 つ使う
        (at / "release").touch()
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertEqual((at / "j0.threads").read_text().strip(), str(cpus // 2))
        self.assertEqual((at / "j1.threads").read_text().strip(), str(max(1, (cpus - 2) // 2)),
                         log.read_text(encoding="utf-8"))
        self.assertIn("job j1 から、 計算の部品のスレッドを job ごとに", log.read_text(encoding="utf-8"))

    def test_jobs_waiting_on_needs_do_not_keep_slots(self):
        """needs を待つ job だけが残るとき、 その分の枠を持たない。 その間に、 別の Repository の検査が流れる（#365）。"""
        at = self.root
        body = (f"  j0:\n    runs-on: ubuntu-latest\n    steps:\n      - run: {_hold('n0', at)}\n"
                f"  sum:\n    runs-on: ubuntu-latest\n    needs: [j0]\n    steps:\n      - run: echo ok\n")
        big, logb = self.start_wf("needs", body, "--jobs", "2", origin="ExampleOrg/tool-a")
        self.wait_for(lambda: (at / "n0.started").exists(), "1 つ目の job の始まり", big, logb)
        small, logs, _ = self.start("small", f'touch "{at}/small.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(small.wait(120), 0, logs.read_text(encoding="utf-8"))
        self.assertFalse((at / "n0.done").exists(), "1 つ目の job が終わる前に流れたこと")
        self.assertIn("同じ利用者の検査で分け合う枠: 1 を取った", logb.read_text(encoding="utf-8"))
        (at / "release").touch()
        self.assertEqual(big.wait(120), 0, logb.read_text(encoding="utf-8"))

    def test_waiting_runs_take_the_queue_in_order(self):
        """順番を待つ検査は、 来た順に順番のロックを取る（後から来た検査は、 先に来た検査の後に枠を取る。 #365）。"""
        at = self.root
        first, log1 = self.start_jobs("first", [_hold("q0", at), _hold("q1", at)], "--jobs", "2",
                                      origin="ExampleOrg/tool-a")
        self.wait_for(lambda: (at / "q0.started").exists() and (at / "q1.started").exists(), "1 本目の 2 つの job",
                      first, log1)
        waits = lambda log: "終わるまで待ちます" in log.read_text(encoding="utf-8")
        second, log2, _ = self.start("second", f'touch "{at}/second.ran"', origin="ExampleOrg/tool-b")
        self.wait_for(lambda: waits(log2), "2 本目の待ち", second, log2)
        third, log3, _ = self.start("third", f'touch "{at}/third.ran"', origin="ExampleOrg/tool-c")
        self.wait_for(lambda: waits(log3), "3 本目の待ち", third, log3)
        fourth, log4, _ = self.start("fourth", f'grep -q "分け合う枠" "{log3}" && touch "{at}/fourth.ran"',
                                     origin="ExampleOrg/tool-d")
        self.wait_for(lambda: waits(log4), "4 本目の待ち", fourth, log4)
        self.assertIn("先に来た別の検査が順番を待っています", log4.read_text(encoding="utf-8"))
        (at / "release").touch()
        for proc, log in ((first, log1), (second, log2), (third, log3), (fourth, log4)):
            self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertTrue((at / "fourth.ran").exists(), "4 本目が 3 本目を追い越した")
        self.assertEqual([p.name for p in (self.lock_dir / R.SLOT_DIR).iterdir() if p.name.startswith(R.TICKET_PREFIX)],
                         [], "番号札が残った")

    def test_a_ticket_left_by_a_stopped_run_does_not_block(self):
        """止められた検査が残した番号札（持ち主のいない札）は、 後から来た検査が消して進む（#365）。"""
        d = R._slot_dir()
        (d / f"{R.TICKET_PREFIX}{'0' * 20}-1.lock").write_text("")
        proc, log, _ = self.start("after", f'touch "{self.root}/after.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        self.assertFalse((d / f"{R.TICKET_PREFIX}{'0' * 20}-1.lock").exists())

    def live_ticket(self, name: str) -> int:
        """試験の process で、 生きている札（flock を持つ）を置く。"""
        import fcntl
        fd = os.open(R._slot_dir() / name, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.addCleanup(os.close, fd)
        return fd

    def test_odd_things_with_a_ticket_name_do_not_block(self):
        """札の名前の FIFO・dir では止まらず、 仮の札の残りは消す（#365 の Reviewer B の MINOR 1・2）。"""
        d = R._slot_dir()
        os.mkfifo(d / f"{R.TICKET_PREFIX}{'0' * 20}-1.lock")
        (d / f"{R.TICKET_PREFIX}{'0' * 19}1-2.lock").mkdir()
        tmp = d / f".{R.TICKET_PREFIX}{'0' * 20}-3.lock.tmp"
        tmp.write_text("")
        old = time.time() - R.TMP_TICKET_AGE - 5
        os.utime(tmp, (old, old))
        fresh = d / f".{R.TICKET_PREFIX}{'0' * 20}-4.lock.tmp"            # 作っている途中の別の検査の仮の札
        fresh.write_text("")
        proc, log, _ = self.start("after", f'touch "{self.root}/after.ran"', "--no-wait", origin="ExampleOrg/tool-b")
        self.assertEqual(proc.wait(60), 0, log.read_text(encoding="utf-8"))
        self.assertFalse(tmp.exists(), "持ち主のいない仮の札が残った")
        self.assertTrue(fresh.exists(), "作っている途中かもしれない新しい仮の札を消した")

    def test_slots_are_not_added_while_a_run_waits(self):
        """生きている札（順番を待つ検査）があるときは、 順番のロックが空いていても枠を足さない（#365 の Reviewer B の
        MINOR 3）。 持ち主のいない札は数えずに消す。"""
        from unittest import mock
        state = {"locks": []}
        try:
            stale = R._slot_dir() / f"{R.TICKET_PREFIX}{'0' * 20}-1.lock"
            stale.write_text("")
            with mock.patch.object(R, "_grab_free_slots", return_value=(1, 1)) as grab:
                R._grow_slots(state, {"repository": "local/x"}, 2)
                self.assertEqual(grab.call_count, 1, "待つ検査が無いのに足さなかった")
                self.assertFalse(stale.exists())
                self.live_ticket(f"{R.TICKET_PREFIX}{'0' * 20}-2.lock")
                R._grow_slots(state, {"repository": "local/x"}, 2)
                self.assertEqual(grab.call_count, 1, "順番を待つ検査があるのに枠を足した")
        finally:
            R._release_lock(state)

    def test_others_are_counted_only_with_the_queue_lock(self):
        """ほかの検査の枠を数えるのは、 順番のロックを取れたときだけ（枠を取る検査の邪魔をしない。 #365 の Reviewer A の
        MINOR 1）。 取れなければ None（前の値のまま）。"""
        import fcntl
        state = {"locks": []}
        try:
            self.hold_free_slots(1)
            self.assertEqual(R._others_using(state), 1)
            fd = os.open(R._queue_path(), os.O_RDWR | os.O_CREAT, 0o600)
            self.addCleanup(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.assertIsNone(R._others_using(state))
        finally:
            R._release_lock(state)

    def test_lock_files_are_opened_from_the_checked_dir(self):
        """錠のファイルは、 照らした dir の fd から開く（照らした後に名前の先を差し替えても、 照らした dir を使う。
        #365。 #358 の Reviewer B）。"""
        state = {}
        try:
            R._slot_dir_fd(state)
            d = R._slot_dir_path()
            moved = self.root / "moved"
            d.rename(moved)
            d.mkdir(mode=0o700)
            R._open_lock(state, R._queue_path())
            self.assertTrue((moved / R.QUEUE_NAME).exists())
            self.assertFalse((d / R.QUEUE_NAME).exists())
        finally:
            R._release_lock(state)
        self.assertNotIn("dir_fd", state)

    def test_list_stops_on_a_bad_slots_env(self):
        """枠の数の環境変数が数でないときは、 --list でも traceback を出さずに 1 行で止める（#365。 #364 の Reviewer B）。"""
        t = _repo(self.root, self.wf("on: pull_request\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
                                      "      - run: echo ok\n"), {})
        for bad in ("x", "\u00b2", "0"):           # ² は isdigit を通るが int にできない（#365 の Reviewer A）
            with self.subTest(bad=bad):
                p = self.run_it(t, "--list", env={R.SLOTS_ENV: bad})
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f"流せません: {R.SLOTS_ENV} は 1 以上の数にしてください", p.stderr)
                self.assertNotIn("Traceback", p.stderr)


class WaitReportTest(E2E):
    """ロックを待つ間に、 間隔ごとにまだ待っていることを出し、 `--wait-limit` で止まる（#413）。 3 つの待ち（同じ
    Repository・順番・枠）を、 試験の process が錠を持って起こす（本物の検査は流さない）。 錠は試験ごとの一時の置き場
    （E2E の setUp）で取り、 間隔は環境変数で 1 秒に縮める。 枠は 1 つ。 LockTest の部品を借りる。"""

    cleanup_steps = LockTest.cleanup_steps
    start = LockTest.start
    finish = staticmethod(LockTest.finish)
    wait_for = LockTest.wait_for
    ok_repo = LockTest.ok_repo

    ORIGIN = "ExampleOrg/tool-a"
    #: 待ちの種類 → 知らせの文の頭
    KINDS = {"repo": "同じ Repository の別の検査", "queue": "同じ利用者の別の検査", "slot": "同じ利用者の別の検査"}

    def setUp(self):
        super().setUp()
        self.addCleanup(self.cleanup_steps)
        from unittest import mock
        patcher = mock.patch.dict(os.environ, {R.SLOTS_ENV: "1", R.WAIT_REPORT_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.held = {}
        self.addCleanup(self.release_all)

    def lock_path(self, kind: str) -> Path:
        return {"repo": lambda: R._repo_lock_path(self.ORIGIN), "queue": R._queue_path,
                "slot": lambda: R._slot_path(0)}[kind]()

    def hold(self, kind: str) -> None:
        """試験の process で、 kind の錠を持つ（架空の持ち主の記録を書く）。 release で外す。"""
        import fcntl
        import json
        fd = os.open(self.lock_path(kind), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps({"repository": "ExampleOrg/tool-z", "head": "c" * 40,
                                  "started": "2026-12-10 10:00:00", "pid": 4242}).encode(), 0)
        self.held[kind] = fd

    def release(self, kind: str) -> None:
        os.close(self.held.pop(kind))

    def release_all(self) -> None:
        for kind in list(self.held):
            self.release(kind)

    def lines(self, log: Path, word: str) -> list:
        return [ln for ln in log.read_text(encoding="utf-8").splitlines() if word in ln]

    def assertCleanedUp(self, still_held: str) -> None:
        """番号札が残らず、 道具の取った錠が外れて持ち主の記録が消え、 試験が持つ錠の記録は残っている。"""
        import fcntl
        d = self.lock_dir / R.SLOT_DIR
        self.assertEqual([n for n in os.listdir(d) if R.TICKET_PREFIX in n], [], "番号札が残った")
        held = self.lock_path(still_held)
        for f in d.iterdir():
            if f == held:
                self.assertIn(b"tool-z", f.read_bytes(), "ほかの検査の持ち主の記録を消した")
                continue
            self.assertEqual(f.read_bytes(), b"", f"{f.name} に持ち主の記録が残った")
            fd = os.open(f, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # 取れなければ BlockingIOError で落ちる
            finally:
                os.close(fd)

    def test_the_constants_are_the_ones_the_tests_use(self):
        self.assertEqual(R.WAIT_REPORT_ENV, "MIRUME_RV_WAIT_REPORT")
        self.assertEqual(R.WAIT_REPORT, 300)
        self.assertEqual(R._wait_report(), 1)
        os.environ.pop(R.WAIT_REPORT_ENV)
        self.assertEqual(R._wait_report(), 300, "既定は 300 秒ごと")

    def test_still_waiting_is_shown_at_each_interval(self):
        """3 つの待ちのどれでも、 持ち主が変わらなくても、 間隔ごとにまだ待っていること（持ち主・待った時間）を出す。
        待っている間に、 ファイルに向けた出力から読める（flush する）。 錠が空けば流れる。 間隔は 2 秒にして、 確かめ直す
        1 秒ごとに出さないことも確かめる。"""
        import re
        os.environ[R.WAIT_REPORT_ENV] = "2"      # setUp の 1 を上書き（patch.dict が元に戻す）
        at = self.root
        for kind, what in self.KINDS.items():
            with self.subTest(kind=kind):
                self.hold(kind)
                name = f"report-{kind}"
                proc, log, _ = self.start(name, f'touch "{at}/{name}.ran"', origin=self.ORIGIN)
                self.wait_for(lambda: len(self.lines(log, "まだ待っています")) >= 2, "間隔ごとの知らせ", proc, log,
                              timeout=30)
                still = self.lines(log, "まだ待っています")
                for ln in still:
                    self.assertRegex(ln, rf"^{what}の終わりを、 まだ待っています（ExampleOrg/tool-z・head {'c' * 12}・"
                                         r"2026-12-10 10:00:00 に始めた・process 4242・待った時間 \d+ 秒）$")
                times = [int(re.search(r"待った時間 (\d+) 秒", ln).group(1)) for ln in still]
                self.assertGreaterEqual(times[0], 2, "間隔の前に出した")
                self.assertGreaterEqual(times[1] - times[0], 2, "間隔ごとでなく、 確かめ直すたびに出した")
                self.assertEqual(len(self.lines(log, "終わるまで待ちます")), 1, "持ち主は変わっていない")
                self.assertFalse((at / f"{name}.ran").exists())
                self.release(kind)
                self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
                text = log.read_text(encoding="utf-8")
                self.assertRegex(text, r"(?m)^待ち終えました（\d+ 秒）$")
                self.assertRegex(text, rf"(?m)^{R.RECORD_PASS}（")
                self.assertTrue((at / f"{name}.ran").exists())

    def test_the_wait_limit_stops_without_running_and_cleans_up(self):
        """3 つの待ちのどれでも、 `--wait-limit` を超えたら、 何も流さずに終了コード 2 で止まり、 記録の行を出さず、
        番号札と錠を残さない（ほかの検査の錠と記録には触れない）。"""
        import re
        at = self.root
        for kind, what in self.KINDS.items():
            with self.subTest(kind=kind):
                self.hold(kind)
                name = f"limit-{kind}"
                proc, log, _ = self.start(name, f'touch "{at}/{name}.ran"', "--wait-limit", "2", origin=self.ORIGIN)
                self.assertEqual(proc.wait(30), 2, log.read_text(encoding="utf-8"))
                text = log.read_text(encoding="utf-8")
                stop = self.lines(log, "待ちの上限")
                self.assertEqual(len(stop), 1, text)
                self.assertRegex(stop[0], rf"^流せません: {what}が流れています（ExampleOrg/tool-z・head {'c' * 12}・"
                                          r".*）。 待ちの上限（--wait-limit 2 秒）を超えたので止めます（待った時間の合計 \d+ 秒）$")
                self.assertGreaterEqual(int(re.search(r"合計 (\d+) 秒）$", stop[0]).group(1)), 2)
                self.assertIn("終わるまで待ちます", text)
                self.assertNotIn(R.RECORD_PASS, text)
                self.assertNotIn("Traceback", text)
                self.assertNotIn("分け合う枠", text, "枠を取った")
                self.assertFalse((at / f"{name}.ran").exists())
                self.assertFalse((at / f"work-{name}").exists(), "止めるときは作業の場所を作らない")
                self.assertCleanedUp(kind)
                self.release(kind)

    def test_the_wait_limit_is_for_the_sum_of_the_waits(self):
        """上限は 3 つの待ちの合計。 同じ Repository の錠を待った後に枠を待つと、 枠の待ちだけでは上限に届かなくても、
        合計が超えたら止まる。 合計で数えれば錠が空いてから 4〜5 秒、 枠の待ちだけで数えれば 12 秒ほどで止まるので、
        境の 9 秒の両側に 4 秒ほどの余裕を置く（混んだ機械で揺らがないように）。"""
        import re
        self.hold("repo")
        self.hold("slot")
        proc, log, _ = self.start("sum", f'touch "{self.root}/sum.ran"', "--wait-limit", "12", origin=self.ORIGIN)
        self.wait_for(lambda: self.lines(log, "同じ Repository の別の検査が流れているので"), "同じ Repository の待ち",
                      proc, log, timeout=30)
        time.sleep(8)
        self.release("repo")
        released = time.monotonic()
        self.assertEqual(proc.wait(30), 2, log.read_text(encoding="utf-8"))
        after = time.monotonic() - released
        text = log.read_text(encoding="utf-8")
        first = int(re.search(r"(?m)^待ち終えました（(\d+) 秒）$", text).group(1))
        self.assertGreaterEqual(first, 7, text)
        self.assertRegex(text, r"(?m)^流せません: 同じ利用者の別の検査が流れています（.*）。 待ちの上限（--wait-limit 12 秒）を"
                               r"超えたので止めます（待った時間の合計 \d+ 秒）$")
        self.assertLess(after, 9, "枠の待ちだけで上限まで待った（合計で数えていない）\n" + text)
        self.assertFalse((self.root / "sum.ran").exists())
        self.assertCleanedUp("slot")

    def test_a_lock_freed_before_the_limit_runs(self):
        """上限の前に錠が空けば、 いつもどおり流れて PASS の記録の行を出す。"""
        at = self.root
        self.hold("slot")
        proc, log, _ = self.start("freed", f'touch "{at}/freed.ran"', "--wait-limit", "60", origin=self.ORIGIN)
        self.wait_for(lambda: self.lines(log, "まだ待っています"), "間隔ごとの知らせ", proc, log, timeout=30)
        self.release("slot")
        self.assertEqual(proc.wait(120), 0, log.read_text(encoding="utf-8"))
        text = log.read_text(encoding="utf-8")
        self.assertNotIn("待ちの上限", text)
        self.assertRegex(text, rf"(?m)^{R.RECORD_PASS}（")
        self.assertTrue((at / "freed.ran").exists())

    def test_no_wait_comes_before_the_wait_limit(self):
        """`--no-wait` と `--wait-limit` を一緒に渡すと、 `--no-wait` が先（上限まで待たずに、 すぐ止まる）。"""
        self.hold("slot")
        t = self.ok_repo()
        began = time.monotonic()
        p = self.run_it(t, "--no-wait", "--wait-limit", "60")
        self.assertLess(time.monotonic() - began, 30, "上限まで待った")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertRegex(p.stderr, r"(?m)^流せません: 同じ利用者の別の検査が流れています（.*）。 --no-wait なので待たずに止めます$")
        self.assertNotIn("待ちの上限", p.stderr)
        self.assertNotIn("終わるまで待ちます", p.stdout)
        self.assertNotIn(R.RECORD_PASS, p.stdout)
        self.assertFalse(self.work.exists())
        self.assertCleanedUp("slot")

    def test_bad_values_stop_as_argument_errors(self):
        """`--wait-limit` が 1 以上の整数でない・間隔の環境変数が 1 以上の数でないときは、 待たず・流さずに 1 行で
        止める（`--list` でも。 traceback を出さない）。"""
        t = self.ok_repo()
        for bad in ("0", "-1", "x", "1.5", ""):
            for extra in ((), ("--list",)):
                with self.subTest(limit=bad, extra=extra):
                    p = self.run_it(t, f"--wait-limit={bad}", *extra)
                    self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                    self.assertIn("--wait-limit", p.stderr)
                    self.assertNotIn("Traceback", p.stderr)
                    self.assertEqual(p.stdout, "", "止める前に何かを出した")
                    self.assertFalse(self.work.exists())
        for bad in ("0", "x", "²", ""):
            for extra in ((), ("--list",)):
                with self.subTest(env=bad, extra=extra):
                    p = self.run_it(t, *extra, env={R.WAIT_REPORT_ENV: bad})
                    self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                    self.assertIn(f"流せません: {R.WAIT_REPORT_ENV} は 1 以上の数にしてください", p.stderr)
                    self.assertNotIn("Traceback", p.stderr)
                    self.assertFalse(self.work.exists())
        self.assertFalse((self.lock_dir / R.SLOT_DIR).exists(), "止めるときは錠の置き場を作らない")


#: 既定の作業の場所を、 別の process から同時に取る（#415）。 引数: 道具・置き場・始める合図のファイル・取る数
_CLAIM = """\
import importlib.util, sys, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("rv", sys.argv[1])
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
root, go = Path(sys.argv[2]), Path(sys.argv[3])
while not go.exists():
    time.sleep(0.005)
for _ in range(int(sys.argv[4])):
    work, why = r._claim_default_work(root)
    print(work.name if work else "ERR " + why, flush=True)
"""


class DefaultWorkAndNiceTest(E2E):
    """**引数を渡さずに流すと、 低い優先度で、 短い作業の場所で流れる**（#415）。 案件の包みが受け持っていた
    `nice` と短い `--work` を道具が受け持ち、 案件のセッションが包みなしで道具を直に流せるようにする。"""

    def setUp(self):
        super().setUp()
        # 利用者の cache は、 短い道の一時の dir に置く（既定の作業の場所の道は 44 バイトまで。 試験の一時の dir は、
        # 検査の道具の中で流すと job の一時の場所の下になって長いので、 /tmp の下に作る）
        self.short = Path(tempfile.mkdtemp(prefix="rv", dir="/tmp"))
        self.addCleanup(shutil.rmtree, self.short, True)
        self.cache = self.short / "c"
        self.cache.mkdir()

    def nice_repo(self, name: str = "target") -> Path:
        """段の process の nice の値と、 clone の置き場（GITHUB_WORKSPACE）を書き出す Repository。"""
        at = self.root
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: nice > "{at}/{name}.nice"; echo "$GITHUB_WORKSPACE" > "{at}/{name}.ws"
            """), {}, name=name)

    def run_default(self, target: Path, *extra, cache: Path | None = None, preexec=None):
        """`--work` も `--nice` も渡さずに流す（利用者の cache だけを試験の物にする）。"""
        cmd = [sys.executable, "-B", str(RUNNER), str(target), "--head", "pr", "--base", "main",
               "--canonical", str(target), "--canonical-ref", "main", "--python", f"{PYVER}={sys.executable}", *extra]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=600, preexec_fn=preexec,
                              env=dict(os.environ, XDG_CACHE_HOME=str(cache or self.cache)))

    def nice_of(self, name: str = "target") -> int:
        return int((self.root / f"{name}.nice").read_text(encoding="utf-8").strip())

    def test_default_runs_at_low_priority_in_a_short_private_work_place(self):
        """引数なしで、 段の process が nice 10（今の値がそれ以上ならその値）で流れ、 clone が利用者の cache の下の
        `mirumeai/w/1` に置かれる。 置き場と作業の場所は umask と上のフォルダの setgid によらず 700 で作り、 終わったら
        job の物を消して段ごとの記録（logs/）だけを残す。 2 回目は、 記録の残る 1 を避けて 2 を取る。"""
        parent = os.nice(0)
        want = max(parent, 10)                      # 既定は 10（道具の定数から作らない。 定数を変えたら落ちる）
        os.chmod(self.cache, 0o2775)                # 上のフォルダの setgid と群の権限を、 新しい dir が受け継がない
        t = self.nice_repo()
        old = os.umask(0o002)
        try:
            p = self.run_default(t)
        finally:
            os.umask(old)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(R.RECORD_PASS, p.stdout)
        self.assertEqual(self.nice_of(), want, "段の process の nice の値")
        if parent < 10:
            self.assertIn(f"優先度を下げて流します: nice {parent} → {want}（--nice 10。", p.stdout)
        else:
            self.assertIn(f"優先度: nice {parent}（変えません。 --nice 10）", p.stdout)
        work = self.cache / "mirumeai" / R.WORK_PARENT / "1"
        self.assertTrue((self.root / "target.ws").read_text(encoding="utf-8").startswith(f"{work}/job-"),
                        "clone を既定の作業の場所に置く")
        self.assertLessEqual(len(os.fsencode(str(work))), R.WORK_PATH_MAX)
        for d in (work, work.parent, work.parent.parent):
            with self.subTest(dir=str(d.relative_to(self.cache))):
                st = os.lstat(d)
                self.assertTrue(stat.S_ISDIR(st.st_mode), "リンクでない dir")
                self.assertEqual(stat.S_IMODE(st.st_mode), 0o700, oct(st.st_mode))
        self.assertEqual(stat.S_IMODE(self.cache.stat().st_mode), 0o2775, "既にある上のフォルダの権限は変えない")
        self.assertNotIn("注意: 既定の作業の場所の置き場", p.stdout, "作った置き場は本人だけ（知らせることは無い）")
        self.assertEqual(sorted(x.name for x in work.iterdir()), ["logs"], "job の clone・venv・仮の HOME を消していない")
        summary = json.loads((work / "logs" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["head"], _git(t, "rev-parse", "pr"), "片付けの道具が照らす記録")
        self.assertEqual([ln for ln in p.stdout.split("\n") if ln.startswith("段ごとの記録: ")],
                         [f"段ごとの記録: {work}/logs"])
        p = self.run_default(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"段ごとの記録: {work.parent}/2/logs", p.stdout)
        self.assertTrue((work / "logs" / "summary.json").is_file(), "前の検査の記録はそのまま")

    def test_an_existing_group_writable_place_is_used_and_numbers_taken_are_skipped(self):
        """umask 002 で案件の包みが作った置き場（グループに書ける setgid の dir）も使い（権限は変えない）、 そのことを
        1 行で知らせ（#415 の Reviewer B の MINOR-1）、 包みが取った番号は避ける。"""
        w = self.cache / "mirumeai" / R.WORK_PARENT
        w.mkdir(parents=True)
        for d in (w.parent, w):
            os.chmod(d, 0o2775)
        (w / "1").mkdir()
        p = self.run_default(self.nice_repo())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        notes = [ln for ln in p.stdout.splitlines() if ln.startswith("注意: 既定の作業の場所の置き場")]
        self.assertEqual(notes, ["注意: 既定の作業の場所の置き場の mirumeai/ にグループが書けます（使います）。"
                                 " w/ にグループが書けます（使います）。 作業の場所は本人だけの 700 で作ります"
                                 "（ほかの人と使うグループなら、 置き場を 755 か 700 にしてください）"], "1 行で知らせる")
        self.assertIn(f"段ごとの記録: {w}/2/logs", p.stdout)
        self.assertEqual(stat.S_IMODE((w / "2").stat().st_mode), 0o700)
        for d in (w.parent, w):
            self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o2775, "既にある置き場の権限は変えない")
        self.assertEqual(list((w / "1").iterdir()), [], "ほかの番号の中に触れない")

    def test_nice_sets_the_value_and_never_raises_the_priority(self):
        """`--nice N` は「N にする」形（足し算でない）。 今の値が N 以上なら変えない（優先度を上げない）。 `--nice 0`
        は下げない。"""
        parent = os.nice(0)
        start = min(parent + 3, R.NICE_MAX)
        cases = [("zero", ("--nice", "0"), None, parent),
                 ("started-lower", (), lambda: os.nice(3), max(start, R.DEFAULT_NICE))]
        if parent < R.NICE_MAX:
            cases.append(("max", ("--nice", str(R.NICE_MAX)), None, R.NICE_MAX))
        for name, extra, pre, want in cases:
            with self.subTest(case=name):
                p = self.run_default(self.nice_repo(name), *extra, preexec=pre)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(self.nice_of(name), want)
                if name == "zero":
                    self.assertIn(f"優先度: nice {parent}（変えません。 --nice 0）", p.stdout)

    def test_nice_out_of_range_is_refused_as_an_argument_error(self):
        """負の値（優先度を上げる）と 19 を超える値・整数でない値は、 待たず・流さず・何も作らずに止める（`--list` でも）。"""
        t = self.nice_repo()
        for bad in ("-1", "-20", "20", "x", "1.5", ""):
            for extra in ((), ("--list",)):
                with self.subTest(nice=bad, extra=extra):
                    p = self.run_default(t, f"--nice={bad}", *extra)
                    self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                    self.assertIn("--nice", p.stderr)
                    self.assertNotIn("Traceback", p.stderr)
                    self.assertEqual(p.stdout, "", "止める前に何かを出した")
        self.assertFalse((self.root / "target.nice").exists())
        self.assertFalse((self.cache / "mirumeai").exists(), "止めるときは作業の場所を作らない")
        self.assertFalse((self.lock_dir / R.SLOT_DIR).exists(), "止めるときは錠の置き場を作らない")

    def test_lower_priority_sets_the_value_and_never_raises(self):
        """本物の関数は、 今の値が N より小さいときだけ差の分だけ下げ、 N 以上なら nice を呼ばない（読むだけ）。 下げ
        られないときは、 流さずに止める（終了コード 2。 --nice 0 を案内する）。"""
        from unittest import mock
        self.assertEqual(R.DEFAULT_NICE, 10)
        for start, target, calls, result in ((0, 10, [0, 10], (0, 10)), (3, 10, [0, 7], (3, 10)),
                                             (13, 10, [0], (13, 13)), (5, 0, [0], (5, 5))):
            with self.subTest(start=start, target=target):
                now, seen = [start], []

                def fake(inc):
                    seen.append(inc)
                    now[0] = min(now[0] + inc, R.NICE_MAX)
                    return now[0]
                with mock.patch.object(R.os, "nice", side_effect=fake):
                    self.assertEqual(_REAL_LOWER_PRIORITY(target), result)
                self.assertEqual(seen, calls)
        import contextlib
        import io
        err = io.StringIO()
        with mock.patch.object(R, "_lower_priority", side_effect=PermissionError(1, "Operation not permitted")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = R.main([str(self.nice_repo()), "--head", "pr", "--base", "main"])
        self.assertEqual(rc, 2)
        self.assertIn("流せません: 優先度を下げられません（Operation not permitted。 下げずに流すときは --nice 0）",
                      err.getvalue())

    def test_two_claims_at_once_do_not_share_a_number(self):
        """番号は mkdir で取る。 一覧を読んだ後に、 同時に流した検査が同じ番号を先に取っても、 次の番号にする。 別の
        process から同時に取っても、 重ならず、 抜けもない。"""
        from unittest import mock
        root = self.short / "w"
        first, why = R._claim_default_work(root)
        self.assertIsNone(why)
        self.assertEqual(first, root / "1")
        with mock.patch.object(R.os, "listdir", return_value=[]):   # 1 は一覧に無いが、 もうある
            second, why = R._claim_default_work(root)
        self.assertIsNone(why)
        self.assertEqual(second, root / "2")
        go = self.short / "go"
        procs = [subprocess.Popen([sys.executable, "-B", "-c", _CLAIM, str(RUNNER), str(root), str(go), "10"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
        go.touch()
        names = []
        for proc in procs:
            out, err = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, err)
            names += out.split()
        self.assertEqual(sorted(names, key=int), [str(n) for n in range(3, 43)], "重なった・抜けた番号がある")
        for n in names:
            self.assertEqual(stat.S_IMODE((root / n).stat().st_mode), 0o700)

    def test_the_limit_comes_from_the_socket_path_limit(self):
        """上限の 44 バイトは、 ソケットの道の上限 107 バイトから、 その下で試験が足すいちばん長い道を引いた数。 44 バイトの
        作業の場所の下には、 その形のソケットを作れ、 45 バイトの置き場には作らない。 番号は上限に収まる桁まで。"""
        self.assertEqual(R.WORK_PATH_MAX, R.SOCKET_PATH_MAX - len(R.SOCKET_TAIL.encode("utf-8")))
        self.assertEqual(R.WORK_PATH_MAX, 44)
        base = os.path.realpath(self.short)
        k = R.WORK_PATH_MAX - len(base) - 3          # 置き場の道は 42 バイト、 作業の場所（`/1`）は 44 バイト
        root = Path(base) / ("a" * k)
        work, why = R._claim_default_work(root)
        self.assertIsNone(why)
        self.assertEqual(len(os.fsencode(str(work))), R.WORK_PATH_MAX)
        sock_path = str(work) + R.SOCKET_TAIL
        os.makedirs(os.path.dirname(sock_path))
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(sock_path)                       # 上限ちょうど（107 バイト）でも作れる
        with socket.socket(socket.AF_UNIX) as s, self.assertRaises(OSError):
            s.bind(sock_path + "x")                 # 1 バイト長いと作れない（試験が落ちた形）
        for n in range(2, 10):                      # 置き場の下は 1 桁まで。 9 まで取ると空いた番号が無い
            self.assertEqual(R._claim_default_work(root), (root / str(n), None))
        work, why = R._claim_default_work(root)
        self.assertIsNone(work)
        self.assertIn("空いた番号がありません", why)
        self.assertFalse((root / "10").exists())
        longer = Path(base) / ("b" * (k + 1))
        work, why = R._claim_default_work(longer)
        self.assertIsNone(work)
        self.assertIn(f"作業の場所の道が {R.WORK_PATH_MAX + 1} バイトになり、 上限（{R.WORK_PATH_MAX} バイト）を超えます", why)
        self.assertFalse(longer.exists(), "止めるときは置き場を作らない")

    def test_a_too_long_default_place_stops_before_anything(self):
        """既定の作業の場所の道（リンクをたどった形も）が上限を超えると、 ロックを待つ前に、 何も作らず何も流さずに止まる
        （終了コード 2）。 `--work` に短い道を渡せば流せる。"""
        at = self.root
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: touch "{at}/ran"
            """), {})
        real = self.short / ("y" * 40)
        real.mkdir()
        link = self.short / "l"                     # 道は短いが、 たどった先が長い
        link.symlink_to(real)
        for name, cache, made in (("long", self.short / ("x" * 40), self.short / ("x" * 40)), ("link", link, real)):
            with self.subTest(cache=name):
                p = self.run_default(t, cache=cache)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f"流せません: 既定の作業の場所の置き場 {cache}/mirumeai/{R.WORK_PARENT} の下の作業の場所の道が",
                              p.stderr)
                self.assertIn(f"上限（{R.WORK_PATH_MAX} バイト）を超えます", p.stderr)
                self.assertIn("--work に渡してください", p.stderr)
                self.assertNotIn("Traceback", p.stderr)
                self.assertNotIn("結果:", p.stdout, "何も流さない")
                self.assertFalse((at / "ran").exists())
                self.assertFalse((made / "mirumeai").exists(), "止めるときは何も作らない")
                self.assertFalse((self.lock_dir / R.SLOT_DIR).exists(), "ロックを待つ前に止める")
        p = self.run_it(t)                          # --work（短い道）を渡せば、 既定の置き場は使わない
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((at / "ran").exists())

    def ok_repo(self, name: str = "target") -> Path:
        at = self.root
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: touch "{at}/{name}.ran"
            """), {}, name=name)

    def test_a_place_others_can_write_is_refused_unless_sticky(self):
        """既にある置き場（`mirumeai/`・`w/`）に others が書けて sticky でなければ、 ロックの前に、 何も作らず何も流さずに
        止める（権限は変えない）。 sticky なら使い、 1 行で知らせる（#415 の Reviewer B の MINOR-1）。"""
        m = self.cache / "mirumeai"
        w = m / R.WORK_PARENT
        w.mkdir(parents=True)
        t = self.ok_repo()
        for which, mode in (("mirumeai", 0o777), ("mirumeai", 0o707), (R.WORK_PARENT, 0o777), (R.WORK_PARENT, 0o2757)):
            with self.subTest(place=which, mode=oct(mode)):
                d = m if which == "mirumeai" else w
                for x in (m, w):
                    os.chmod(x, 0o700)
                os.chmod(d, mode)
                p = self.run_default(t)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(f"流せません: 既定の作業の場所の置き場 {w} の {which}/ に others が書けます（sticky でないので",
                              p.stderr)
                self.assertEqual(stat.S_IMODE(d.stat().st_mode), mode, "権限は変えない")
                self.assertEqual(list(w.iterdir()), [], "何も作らない")
                self.assertFalse((self.root / "target.ran").exists(), "何も流さない")
                self.assertFalse((self.lock_dir / R.SLOT_DIR).exists(), "ロックを待つ前に止める")
        os.chmod(m, 0o755)
        os.chmod(w, 0o1777)                         # /tmp と同じ形。 ほかの人は、 本人の名前を消せない・替えられない
        p = self.run_default(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("注意: 既定の作業の場所の置き場の w/ に others が書けます（sticky なので使います）。", p.stdout)
        self.assertEqual(stat.S_IMODE((w / "1").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(w.stat().st_mode), 0o1777, "権限は変えない")
        self.assertTrue((self.root / "target.ran").exists())

    def test_a_place_swapped_for_a_link_before_it_is_opened_is_refused(self):
        """照らした後・開く前に `w/` が symlink に置き換わっても、 symlink を辿らずに開くので、 リンクの先に作らない。"""
        from unittest import mock
        root = self.short / "m" / R.WORK_PARENT
        root.mkdir(parents=True, mode=0o700)
        other = self.short / "other"
        other.mkdir(mode=0o700)
        real_make = R._make_private_dirs

        def swap(d, parents=True):
            real_make(d, parents)
            os.rename(root, self.short / "m" / "w-old")
            root.symlink_to(other)
        with mock.patch.object(R, "_make_private_dirs", side_effect=swap):
            work, why = R._claim_default_work(root)
        self.assertIsNone(work)
        self.assertIn("を開けません（", why)
        self.assertEqual(list(other.iterdir()), [], "リンクの先に作らない")

    def test_a_new_work_swapped_after_mkdir_is_refused_without_touching_the_swap(self):
        """mkdir の後に、 作った名前が symlink に置き換わっても、 その先の権限を変えずに止める。 700 にした後に置き場の
        道が別の dir に置き換わっても、 道の名前が作った物を指さないので止める（#415 の Reviewer B の MINOR-1）。"""
        from unittest import mock
        root = self.short / "m" / R.WORK_PARENT
        root.mkdir(parents=True, mode=0o700)
        other = self.short / "other"
        other.mkdir(mode=0o755)
        real_mkdir = os.mkdir

        def mkdir_then_link(name, mode=0o777, *, dir_fd=None):
            if dir_fd is None:
                return real_mkdir(name, mode)
            os.symlink(str(other), name, dir_fd=dir_fd)       # 作った名前が、 すぐ symlink に置き換わった形
        with mock.patch.object(R.os, "mkdir", side_effect=mkdir_then_link):
            work, why = R._claim_default_work(root)
        self.assertIsNone(work)
        self.assertIn("に作った作業の場所 1 が、 本人だけの dir ではありません", why)
        self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o755, "置き換えた先の権限を変えない")
        self.assertEqual(list(other.iterdir()), [])
        self.assertTrue((root / "1").is_symlink(), "置き換わった物は消さない")
        real_fchmod = os.fchmod

        def fchmod_then_swap(fd, mode):
            real_fchmod(fd, mode)
            os.rename(root, self.short / "m" / "w-old")      # 置き場の道を、 同じ番号を持つ別の dir に替える
            root.mkdir(mode=0o700)
            (root / "2").mkdir(mode=0o700)
        with mock.patch.object(R.os, "fchmod", side_effect=fchmod_then_swap):
            work, why = R._claim_default_work(root)
        self.assertIsNone(work)
        self.assertIn("に作った作業の場所 2 が、 本人だけの dir ではありません", why)

    def test_a_rerun_in_the_tool_venv_shows_the_value_before_lowering(self):
        """PyYAML の無い Python で流すと、 道具は道具用の venv で自分を流し直す。 流し直した process も、 流し直す前に
        下げた値（前 → 後）を出し（「変えません」と出さない）、 二重に下げない（#415 の Reviewer A の MINOR 1）。"""
        parent = os.nice(0)
        want = min(parent + 3, R.NICE_MAX)          # 「この値にする」形。 二重に下げると parent + 6 になる
        m = self.cache / "mirumeai"
        bin_dir = m / "required-verification-venv" / "bin"
        bin_dir.mkdir(parents=True)
        os.chmod(m, 0o700)
        log = self.root / "venv-python.log"
        fake = bin_dir / "python"                   # PyYAML のある Python へ渡すだけの道具用の venv の Python
        fake.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        fake.chmod(0o755)
        t = self.nice_repo()
        env = {k: v for k, v in os.environ.items() if k not in (R.BOOTSTRAP_ENV, R.NICE_BEFORE_ENV)}
        env["XDG_CACHE_HOME"] = str(self.cache)
        # -S で site-packages を外し、 PyYAML が無い Python として流す
        cmd = [sys.executable, "-S", "-B", str(RUNNER), str(t), "--head", "pr", "--base", "main", "--canonical", str(t),
               "--canonical-ref", "main", "--python", f"{PYVER}={sys.executable}", "--nice", str(want)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(str(RUNNER), log.read_text(encoding="utf-8"), "道具用の venv で流し直していない")
        self.assertEqual(self.nice_of(), want, "二重に下げた")
        if want > parent:
            self.assertIn(f"優先度を下げて流します: nice {parent} → {want}（--nice {want}。", p.stdout)
            self.assertNotIn("変えません", p.stdout)

    def test_the_value_before_the_rerun_is_used_only_when_it_is_sound(self):
        """流し直す前の値は、 流し直した印があり、 整数で、 nice の値の範囲で、 今の値より大きくないときだけ使う。
        読んだら消す（入れ子の検査や次の main() に持ち越さない）。"""
        from unittest import mock
        boot, before = R.BOOTSTRAP_ENV, R.NICE_BEFORE_ENV
        for env, want in (({before: "0"}, None), ({boot: "1", before: "0"}, 0), ({boot: "1", before: "-5"}, -5),
                          ({boot: "1", before: "10"}, 10), ({boot: "1", before: "11"}, None),
                          ({boot: "1", before: "-21"}, None), ({boot: "1", before: "x"}, None),
                          ({boot: "1", before: " 3"}, None), ({boot: "1", before: "100"}, None), ({boot: "1"}, None)):
            with self.subTest(env=env), mock.patch.dict(os.environ):
                for k in (boot, before):
                    os.environ.pop(k, None)
                os.environ.update(env)
                self.assertEqual(R._nice_before_bootstrap(10), want)
                self.assertNotIn(before, os.environ, "読んだら消す")

    def test_a_linked_or_odd_place_is_refused_without_touching_it(self):
        """置き場（`mirumeai/`・`mirumeai/w/`）がリンク・dir でない物なら、 何も流さずに止め、 リンクの先に作らない。"""
        at = self.root
        t = _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              j:
                runs-on: ubuntu-latest
                steps:
                  - run: touch "{at}/ran"
            """), {})
        other = self.short / "other"
        other.mkdir(mode=0o700)
        m = self.cache / "mirumeai"
        m.mkdir(mode=0o700)
        w = m / R.WORK_PARENT
        w.symlink_to(other)
        p = self.run_default(t)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(f"の {R.WORK_PARENT}/ がリンクです", p.stderr)
        w.unlink()
        w.write_text("x", encoding="utf-8")
        p = self.run_default(t)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(f"の {R.WORK_PARENT}/ が dir ではありません", p.stderr)
        w.unlink()
        m.rmdir()
        m.symlink_to(other)
        p = self.run_default(t)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("の mirumeai/ がリンクです", p.stderr)
        self.assertEqual(list(other.iterdir()), [], "リンクの先に作らない")
        self.assertFalse((at / "ran").exists())


class ExprAndGlobTest(unittest.TestCase):

    def test_expressions(self):
        ctx = {"github": {"event_name": "pull_request"}, "inputs": {"flag": True, "s": "Abc", "n": 2}, "env": {}}
        ex = R.Expr(ctx)
        self.assertTrue(ex.eval("github.event_name != 'push'"))
        self.assertTrue(ex.eval("inputs.s == 'abc'"))          # 文字は大文字小文字を区別しない
        self.assertFalse(ex.eval("!inputs.flag"))
        self.assertFalse(ex.eval("!inputs.n == true"))         # GitHub と同じく (!inputs.n) == true
        self.assertTrue(R._cond("${{ inputs.flag }}", ex))
        self.assertFalse(R._cond(None, R.Expr(ctx, "failure")))
        self.assertFalse(R._cond(None, R.Expr(ctx, "skipped")))
        self.assertTrue(R._cond("always()", R.Expr(ctx, "failure")))
        self.assertEqual(R._subst("a-${{ inputs.s }}-${{ inputs.flag }}", ex), "a-Abc-true")
        for bad in ("secrets.X", "hashFiles('x')", "github.head_ref"):
            with self.assertRaises(R.Unsupported):
                ex.eval(bad)

    def test_globs(self):
        self.assertTrue(R._matches("docs/a/b.md", ["docs/**"]))
        self.assertFalse(R._matches("a/b.md", ["*.md"]))
        self.assertTrue(R._matches("x.py", ["**/x.py"]))
        self.assertTrue(R._matches("a/b/x.py", ["**/x.py"]))
        self.assertFalse(R._matches("docs/skip.md", ["docs/**", "!docs/skip.md"]))
        with self.assertRaises(R.Unsupported):
            R._glob("docs/[ab].md")


#: 変異の表の試しの Repository（#514）。 3 行のうち「捉えない行」は試験が捉えない（流せば、 通ってしまって FAIL）。 全部を
#: 流したか、 選んだ行だけを流したかを、 その行の FAIL で見分ける
MUT_TABLE = '''\
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import mutation_engine as engine  # noqa: E402

MUTATIONS = [
    ("核の守り", "src/core.py", "    if x < 0:\\n", "    if False:\\n", "tests.test_core"),
    ("ほかの守り", "src/other.py", "X = 1\\n", "X = 2\\n", "tests.test_other"),
    ("捉えない行", "src/loose.py", "Y = 1\\n", "Y = 2\\n", "tests.test_loose"),
]

TABLE = engine.Table(rows=tuple(MUTATIONS), root=ROOT, seconds=HERE / "mutation_seconds.json")

if __name__ == "__main__":
    sys.exit(engine.main(sys.argv[1:], TABLE))
'''

#: 写しを持たない Core の表（仕組みを `MIRUMEAI_DOT_GITHUB` の正本の clone から読む。 #509）
MUT_TABLE_CANONICAL = MUT_TABLE.replace("import sys\n", "import importlib.util\nimport os\nimport sys\n", 1).replace(
    "sys.path.insert(0, str(HERE))\n\nimport mutation_engine as engine  # noqa: E402\n",
    "_path = Path(os.environ[\"MIRUMEAI_DOT_GITHUB\"]) / \"scripts\" / \"ci\" / \"mutation_engine.py\"\n"
    "_spec = importlib.util.spec_from_file_location(\"mutation_engine\", _path)\n"
    "engine = importlib.util.module_from_spec(_spec)\n"
    "sys.modules[\"mutation_engine\"] = engine\n"
    "_spec.loader.exec_module(engine)\n")

MUT_SRC = {
    "src/core.py": "def guard(x):\n    if x < 0:\n        raise ValueError(x)\n    return x\n",
    "src/other.py": "X = 1\n",
    "src/loose.py": "Y = 1\n",
    "tests/__init__.py": "import sys\nfrom pathlib import Path\n\n"
                         "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n",
    "tests/test_core.py": "import unittest\n\nimport core\n\n\nclass T(unittest.TestCase):\n"
                          "    def test_guard(self):\n        with self.assertRaises(ValueError):\n"
                          "            core.guard(-1)\n",
    "tests/test_other.py": "import unittest\n\nimport other\n\n\nclass T(unittest.TestCase):\n"
                           "    def test_x(self):\n        self.assertEqual(other.X, 1)\n",
    "tests/test_loose.py": "import unittest\n\nimport loose\n\n\nclass T(unittest.TestCase):\n"
                           "    def test_y(self):\n        self.assertTrue(hasattr(loose, 'Y'))\n",
}


def _mut_job(name: str, line: str, canonical: bool = False) -> str:
    """変異の job（段は install の行と変異の行だけ）。 canonical なら、 正本を取って `MIRUMEAI_DOT_GITHUB` で渡す（Core の形）。"""
    take = ("      - uses: actions/checkout@v4\n        with:\n          repository: MirumeAI/.github\n"
            "          path: .mirumeai-dot-github\n") if canonical else ""
    env = ("        env:\n          MIRUMEAI_DOT_GITHUB: ${{ github.workspace }}/.mirumeai-dot-github\n"
           if canonical else "")
    return (f"  {name}:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
            f"      - uses: actions/checkout@v4\n{take}"
            f"      - uses: actions/setup-python@v5\n        with:\n          python-version: \"{PYVER}\"\n"
            f"      - name: 守りを壊す（{name}）\n{env}        run: |\n"
            + "".join(f"          {ln}\n" for ln in line.splitlines()))


def _mut_workflow(lines=("python scripts/ci/mutation_check.py --part 1/2",
                         "python scripts/ci/mutation_check.py --part 2/2"), canonical: bool = False) -> str:
    out = (f"on: pull_request\njobs:\n  unit:\n    runs-on: ubuntu-latest\n    steps:\n"
           f"      - uses: actions/checkout@v4\n"
           f"      - uses: actions/setup-python@v5\n        with:\n          python-version: \"{PYVER}\"\n"
           f"      - run: python -m unittest tests.test_core tests.test_other tests.test_loose\n")
    return out + "".join(_mut_job(f"mutation-{k}", ln, canonical) for k, ln in enumerate(lines, 1))


class MutationScopeTest(E2E):
    """**Pull Request の head の検査では、 変異の確かめを、 変えた所に関わる行に絞る**（#514）。 選べない変更・`--all-mutations`・
    main の commit・基準が main でない・書き換えられない行の形・基準の版の表を読めないときは、 全部を流す。 記録の行に、
    絞ったか（「変異 選んだ N 行／全 M 行」か「変異 全部」）を出す。 渡す行の無い変異の job は流さずに PASS にする。"""

    def make(self, change: dict, workflow: "str | None" = None, table: str = MUT_TABLE, base_extra: "dict | None" = None,
             engine: bool = True) -> Path:
        """main に変異の表の Repository、 枝 pr に change を commit した Repository。 仕組みの写しは試験の文の整えを通さずに
        そのまま置く（`_write` は字下げをそろえる）。"""
        r = self.root / f"t{self.runs}-{len(list(self.root.iterdir()))}"
        r.mkdir()
        _git(r, "init", "-q", "-b", "main")
        _write(r, {**MUT_SRC, ".github/workflows/w.yml": workflow or _mut_workflow(),
                   "scripts/ci/mutation_check.py": table, **(base_extra or {})})
        if engine:
            shutil.copy2(HERE / "mutation_engine.py", r / "scripts/ci/mutation_engine.py")
        (r / ".gitignore").write_text("__pycache__/\n.mirumeai-dot-github/\n", encoding="utf-8")
        _git(r, "add", "-A")
        _git(r, "commit", "-q", "-m", "base")
        _git(r, "switch", "-q", "-c", "pr")
        _write(r, change)
        _git(r, "add", "-A")
        _git(r, "commit", "-q", "--allow-empty", "-m", "change")
        return r

    def step_log(self, job: str) -> str:
        """job の変異の段の記録（段ごとの記録の場所の、 job の名前の置き場の最後の段）。"""
        d = next(p for p in (self.work / "logs").iterdir() if p.name.endswith(f"-w-{job}"))
        return sorted(d.glob("*.log"))[-1].read_text(encoding="utf-8")

    def record(self, p) -> str:
        line = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(line), 1, p.stdout + p.stderr)
        return line[0]

    def test_a_pull_request_runs_only_the_rows_it_touches(self):
        t = self.make({"src/core.py": MUT_SRC["src/core.py"] + "# 直した\n"})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("変異の確かめ: Pull Request の差から選んだ行だけを流します（選んだ 1 行／全 3 行", p.stdout)
        self.assertIn("    行 1: 核の守り（変えたファイル src/core.py を壊す）", p.stdout)
        line = self.record(p)
        self.assertIn("・変異 選んだ 1 行／全 3 行・", line)
        # 渡す行の無い変異の job は流さずに PASS（段の記録も無い）。 流した job は、 選んだ行だけを流した
        self.assertIn("w.yml の job mutation-2: PASS（流さない。 変異の確かめを Pull Request の差から選んだ行に絞り", p.stdout)
        self.assertFalse([d for d in (self.work / "logs").iterdir() if d.name.endswith("-w-mutation-2")])
        log = self.step_log("mutation-1")
        self.assertIn("検査の道具が Pull Request の差から選んだ変異の行だけを流します（この段 1 行・選んだ行 1 行・表の全部 3 行", log)
        self.assertIn("核の守り", log)
        self.assertNotIn("捉えない行", log)
        summary = json.loads((self.work / "logs" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["mutations"], {"all": False, "why": "Pull Request の差から選んだ", "picked": 1, "total": 3})
        # 選ぶ置き場と選んだ行の置き場は、 job の物と同じく消す
        self.assertFalse([p for p in self.work.iterdir() if p.name.startswith("job-")])

    def assertAll(self, p, why: str):
        """全部を流した（捉えない行が通ってしまって FAIL。 記録の行は出ない）。"""
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"変異の確かめ: 全部を流します（{why}", p.stdout)
        self.assertNotIn(R.RECORD_PASS, p.stdout)
        self.assertIn("捉えない行", self.step_log("mutation-1"))
        self.assertIn("**通ってしまった**", self.step_log("mutation-1"))

    def test_everything_runs_on_unselectable_changes_the_flag_main_and_other_bases(self):
        touch = {"src/core.py": MUT_SRC["src/core.py"] + "# 直した\n"}
        t = self.make({**touch, "requirements.txt": "x==1\n"})
        self.assertAll(self.run_it(t), "選べない変更がある: requirements.txt〔依存の固定〕")
        t = self.make(touch)
        self.assertAll(self.run_it(t, "--all-mutations"), "--all-mutations")
        # main の commit（head が基準に含まれる）は、 引数なしでも全部（main の 1 日 1 回の全部の検査）
        self.assertAll(self.run_it(t, "--head", "main"), "head が main の commit")
        _git(t, "branch", "release", "main")
        self.assertAll(self.run_it(t, "--base", "release"), "基準が main でない（release）")

    def test_a_version_bump_of_the_version_source_is_selectable(self):
        """版の出どころのファイル（`pyproject.toml`）の差が `[project]` の版の数字の行だけなら、 選べない変更にせず、 ほかの
        ファイルと同じく選ぶ（#599）。 依存を変えたときは、 今までどおり全部を流す。"""
        old = '[project]\nname = "example-core"\nversion = "0.24.0"\ndependencies = [\n    "example-dep==1.0",\n]\n'
        new = old.replace("0.24.0", "0.25.0")
        t = self.make({"pyproject.toml": new}, base_extra={"pyproject.toml": old})
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("・変異 選んだ 0 行／全 3 行・", self.record(p))
        t = self.make({"pyproject.toml": new.replace("example-dep==1.0", "example-dep==2.0")},
                      base_extra={"pyproject.toml": old})
        self.assertAll(self.run_it(t), "選べない変更がある: pyproject.toml〔依存とパッケージの設定〕")

    def test_lines_it_cannot_rewrite_run_everything(self):
        touch = {"src/core.py": MUT_SRC["src/core.py"] + "# 直した\n"}
        wf = _mut_workflow(("python scripts/ci/mutation_check.py \\\n  --part 1/2",
                            "python scripts/ci/mutation_check.py --part 2/2"))
        t = self.make(touch, workflow=wf)
        self.assertAll(self.run_it(t), "変異の行を書き換えられない: w.yml の job mutation-1 の段 3（書き換えられない形の変異の行）")

    def test_a_changed_table_whose_base_cannot_be_read_runs_everything(self):
        broken = MUT_TABLE.replace("MUTATIONS = [", "MUTATIONS = [(", 1)
        t = self.make({"scripts/ci/mutation_check.py": MUT_TABLE}, table=broken)
        self.assertAll(self.run_it(t), "表 scripts/ci/mutation_check.py を変えたのに、 基準の版の表を読めない")

    def test_a_core_table_that_reads_the_canonical_engine(self):
        """写しを持たない Core の表（#509）も、 正本の新しい clone の仕組みで行を読んで選び、 段は正本を取って流す。"""
        canon = self.root / "canonical"
        canon.mkdir()
        _git(canon, "init", "-q", "-b", "main")
        (canon / "scripts/ci").mkdir(parents=True)
        shutil.copy2(HERE / "mutation_engine.py", canon / "scripts/ci/mutation_engine.py")
        _git(canon, "add", "-A")
        _git(canon, "commit", "-q", "-m", "canonical")
        t = self.make({"src/other.py": "X = 1\n# 直した\n"}, workflow=_mut_workflow(canonical=True),
                      table=MUT_TABLE_CANONICAL, engine=False)
        p = self.run_it(t, canonical=canon)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("・変異 選んだ 1 行／全 3 行・", self.record(p))
        self.assertIn("    行 2: ほかの守り（変えたファイル src/other.py を壊す）", p.stdout)
        logs = self.step_log("mutation-1") + (self.step_log("mutation-2") if any(
            d.name.endswith("-w-mutation-2") for d in (self.work / "logs").iterdir()) else "")
        self.assertIn("ほかの守り", logs)
        self.assertNotIn("捉えない行", logs)

    def test_a_job_without_rows_passes_for_the_jobs_that_need_it(self):
        """仕組み自身を壊す行（`mutation_engine.py self`）の job も絞る。 渡す行が 0 の job は流さずに success とし、 それを
        needs に書いたまとめの job の判定（`!= 'success'`）を落とさない。"""
        job = _mut_job("mutation_self", "python -m pip install --quiet --no-index pip\n"
                                        "python scripts/ci/mutation_engine.py self")
        wf = ("on: pull_request\njobs:\n" + job +
              "  checks:\n    needs: [mutation_self]\n    if: ${{ always() }}\n    runs-on: ubuntu-latest\n    steps:\n"
              "      - if: ${{ needs.mutation_self.result != 'success' }}\n        run: exit 1\n"
              "      - run: echo まとめ\n")
        t = self.make({"README.md": "読む物\n"}, workflow=wf)
        p = self.run_it(t)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rows = len(R._scope_module().me.ENGINE_MUTATIONS)
        self.assertIn(f"・変異 選んだ 0 行／全 {rows} 行・", self.record(p))
        self.assertIn("w.yml の job mutation_self: PASS（流さない。", p.stdout)
        self.assertIn("w.yml の job checks: PASS", p.stdout)


class MutationScopeUnitTest(unittest.TestCase):
    """変異の行の書き換えの形と、 選んだ行を流す段の照らし（#514）。"""

    def test_only_plain_lines_are_rewritten(self):
        sc = R._scope_module()
        ok = {"python scripts/ci/mutation_check.py": ("python", "core", "scripts/ci"),
              "python3 scripts/ci/mutation_check.py --part 3/11": ("python3", "core", "scripts/ci"),
              "python scripts/ci/mutation_check.py --part=2/4": ("python", "core", "scripts/ci"),
              "python scripts/ci/mutation_engine.py self": ("python", "self", "scripts/ci")}
        for line, want in ok.items():
            with self.subTest(line=line):
                self.assertEqual(R._strict_mutation(line, sc), want)
        for line in ("X=1 python scripts/ci/mutation_check.py", "python -u scripts/ci/mutation_check.py",
                     "python scripts/ci/mutation_check.py --part 1/2 --more", "python scripts/ci/mutation_check.py --part 0/2",
                     "python scripts/ci/mutation_check.py && true", "python scripts/ci/mutation_check.py ${{ inputs.x }}",
                     "python scripts/ci/mutation_engine.py seconds a.log", "python scripts/ci/other.py"):
            with self.subTest(line=line):
                self.assertIsNone(R._strict_mutation(line, sc))

    def test_picked_rows_go_to_as_few_lines_as_the_old_split_allows(self):
        """選んだ行は、 元の分け方の 1 つの変異の行の行の数（全部の行 ÷ 変異の行の数）を超えない最も少ない組にまとめ、 どの行も
        ちょうど 1 度渡す（少しの行を多くの job に散らさない）。"""
        sc = R._scope_module()
        rows = [[f"行 {i}", "src/a.py", "a", "b", f"tests.test_{i % 300}"] for i in range(2866)]
        for picked, lines, used in ((list(range(0, 3000, 300))[:10], 11, 1), (list(range(0, 2866, 4)), 11, 3),
                                    (list(range(2866)), 11, 11), ([5], 2, 1), ([], 11, 0), (list(range(30)), 1, 1)):
            with self.subTest(picked=len(picked), lines=lines):
                shares = R._shares(sc, rows, {i: ["理由"] for i in picked}, lines)
                self.assertEqual(len(shares), lines)
                self.assertEqual(sorted(i for s in shares for i in s), sorted(picked))
                self.assertEqual(sum(1 for s in shares if s), used)
                # 1 つの組は、 元の 1 つの変異の行の行の数（と、 同じ検査の行のまとまり 1 つ分）を超えない
                self.assertLessEqual(max(map(len, shares)), max(2866 // lines + 10, 0))

    def test_the_note_is_what_the_gate_reads(self):
        gspec = importlib.util.spec_from_file_location("gate_record", HERE / "gate_record.py")
        G = importlib.util.module_from_spec(gspec)
        gspec.loader.exec_module(G)
        for scope, want in ((R.MutationScope("--all-mutations"), (True, None, None)),
                            (R.MutationScope("x", narrowed=True, picked=12, total=2859), (False, "12", "2859"))):
            got = G.MUTATIONS.search(f"・道具 {'b' * 12}（正本と同じ）・{scope.note()}・workflow 1・")
            self.assertIsNotNone(got, scope.note())
            self.assertEqual((bool(got["all"]), got["picked"], got["total"]), want)

    def test_the_step_refuses_a_table_that_changed_after_selecting(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "scripts/ci").mkdir(parents=True)
            shutil.copy2(HERE / "mutation_engine.py", root / "scripts/ci/mutation_engine.py")
            (root / "scripts/ci/mutation_check.py").write_text(MUT_TABLE, encoding="utf-8")
            helper = root / "run_selected.py"
            helper.write_text(R.RUN_SELECTED, encoding="utf-8")
            row = ["核の守り", "src/core.py", "    if x < 0:\n", "    if False:\n", "tests.test_core"]

            def step(spec: dict) -> subprocess.CompletedProcess:
                f = root / "spec.json"
                f.write_text(json.dumps({"dir": "scripts/ci", "kind": "core", "picked": 1, **spec}), encoding="utf-8")
                return subprocess.run([sys.executable, "-B", str(helper), str(f)], cwd=root, capture_output=True,
                                      text=True, timeout=120)
            p = step({"total": 4, "rows": [[0, row]]})
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn("行の数が、 検査の道具が選んだ時と違います（3 と 4）", p.stdout)
            p = step({"total": 3, "rows": [[0, [*row[:4], "tests.test_other"]]]})
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn("1 行目が、 検査の道具が選んだ時と違います", p.stdout)
            p = step({"total": 3, "rows": [[5, row]]})
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            p = step({"total": 3, "rows": []})
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("この段で流す行はありません", p.stdout)


#: 読み込んだときに、 自分の umask を一時の場所（TMPDIR）の `table-umask` に書き足す変異の表（#527）。 検査の道具が変異の
#: 行を選ぶとき（PR のコードを動かす）と、 変異の段で表を読むときの umask を照らす
MUT_TABLE_UMASK = MUT_TABLE.replace("import sys\n", (
    "import os\nimport sys\n"
    "_u = os.umask(0)\nos.umask(_u)\n"
    "with open(os.path.join(os.environ['TMPDIR'], 'table-umask'), 'a', encoding='utf-8') as _f:\n"
    "    _f.write(f'{_u:03o}\\n')\n"), 1)


class JobUmaskTest(E2E):
    """**job の umask は 022 に決め、 流した人の shell の umask を受け継がない**（#527。 MirumeAI/development-docs#1050 の
    2026-12-17 の利用者の決定の 1 つ目）。 job の置き場は、 流す人の umask と上のフォルダの setgid によらず 755 で作る。
    決めた umask を、 流すときの行・記録の行・段ごとの記録の `summary.json` に出し、 道具が終わったら元に戻す。
    試験の process の umask は、 試験の中で決めて戻す（umask は process 全体の値。 development-docs の開発の手順の 4 章）。"""

    def umask(self, value: int) -> None:
        """この試験の process（と、 この後に流す道具）の umask を value にし、 試験の終わりに戻す。"""
        self.addCleanup(os.umask, os.umask(value))

    def now_umask(self) -> int:
        u = os.umask(0)
        os.umask(u)
        return u

    def test_steps_run_with_umask_022_whatever_the_caller_has(self):
        """流す人の umask が 077・002・000 でも、 段の process（shell と Python）の umask は 022 で、 段が作る物・checkout
        した物・venv・job の置き場（clone の置き場・仮の HOME・一時の場所・job-NN）は umask 022 の形になる。 流すときの行・
        記録の行・summary.json に出す。 流す人が 022 なら「同じ」と出す。"""
        gspec = importlib.util.spec_from_file_location("gate_record", HERE / "gate_record.py")
        G = importlib.util.module_from_spec(gspec)
        gspec.loader.exec_module(G)
        for caller in (0o077, 0o002, 0o000, 0o022):
            with self.subTest(caller=f"{caller:03o}"):
                out = self.root / f"out-{caller:03o}"
                out.mkdir()
                run = (
                    'umask > "OUT/umask"\n'
                    'python -c "import os; u = os.umask(0); print(format(u, \'03o\'))" > "OUT/py-umask"\n'
                    'touch "$TMPDIR/f"\nmkdir "$TMPDIR/d"\n'
                    'stat -c %a "$TMPDIR/f" "$TMPDIR/d" "$TMPDIR" "$HOME" "$GITHUB_WORKSPACE" '
                    '"$GITHUB_WORKSPACE/data.txt" "$VIRTUAL_ENV" "$(dirname "$TMPDIR")" > "OUT/modes"\n'
                ).replace("OUT", str(out))
                body = (f"on: pull_request\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
                        f"      - uses: actions/checkout@v4\n"
                        f"      - uses: actions/setup-python@v5\n        with:\n          python-version: \"{PYVER}\"\n"
                        f"      - run: |\n" + "".join(f"          {ln}\n" for ln in run.splitlines()))
                t = _repo(self.root, {".github/workflows/w.yml": body, "data.txt": "x\n"}, {},
                          name=f"target-{caller:03o}")
                old = os.umask(caller)
                try:
                    p = self.run_it(t)
                    self.assertEqual(self.now_umask(), caller)
                finally:
                    os.umask(old)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual((out / "umask").read_text(encoding="utf-8").strip(), "0022", "段の shell の umask")
                self.assertEqual((out / "py-umask").read_text(encoding="utf-8").strip(), "022", "段の Python の umask")
                self.assertEqual((out / "modes").read_text(encoding="utf-8").split(),
                                 ["644", "755", "755", "755", "755", "644", "755", "755"],
                                 "段が作った物・一時の場所・仮の HOME・clone の置き場・checkout した物・venv・job-NN")
                if caller == 0o022:
                    self.assertIn("umask: 022（流した人の shell と同じ。 job と段の process も同じ。", p.stdout)
                else:
                    self.assertIn(f"umask: job と段の process は 022 で流します（流した人の shell の {caller:03o} は"
                                  " 受け継ぎません。 job の clone の置き場・仮の HOME・一時の場所は 755）", p.stdout)
                line = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
                self.assertEqual(len(line), 1, p.stdout)
                self.assertIn("・umask 022・workflow 1・", line[0])
                # 門の記録の道具と写しの同期の道具が読む項は、 umask の項を足しても読める
                m = G.RECORD.match(line[0])
                self.assertIsNotNone(m, line[0])
                self.assertIsNotNone(G.MUTATIONS.search(line[0]), line[0])
                self.assertEqual(G.SKIPPED.search(line[0]).group(1), "0")
                summary = json.loads((self.work / "logs" / "summary.json").read_text(encoding="utf-8"))
                self.assertEqual((summary["umask"], summary["caller_umask"]), ("022", f"{caller:03o}"))

    def test_job_places_are_made_755_whatever_the_umask_and_a_setgid_parent(self):
        """job の置き場を作る関数は、 umask（077・002・000）と上のフォルダの setgid によらず、 ちょうど 755 で作る。
        既にある物は使わない（job の置き場はいつも新しい物）。"""
        for umask in (0o077, 0o002, 0o000):
            with self.subTest(umask=f"{umask:03o}"):
                parent = self.root / f"shared-{umask:03o}"
                parent.mkdir()
                os.chmod(parent, 0o2770)            # 本人の群で書ける setgid の置き場
                d = parent / "job-01"
                old = os.umask(umask)
                try:
                    R._job_dir(d)
                finally:
                    os.umask(old)
                self.assertEqual(stat.S_IMODE(os.lstat(d).st_mode), 0o755, oct(os.lstat(d).st_mode))
                self.assertEqual(stat.S_IMODE(parent.stat().st_mode), 0o2770, "上のフォルダの権限は変えない")
                with self.assertRaises(FileExistsError):
                    R._job_dir(d)

    def in_process(self, target: Path, *extra) -> tuple:
        import contextlib
        import io
        self.runs += 1
        self.work = self.root / f"work-{self.runs}"
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main([str(target), "--head", "pr", "--base", "main", "--canonical", str(target),
                         "--canonical-ref", "main", "--python", f"{PYVER}={sys.executable}",
                         "--work", str(self.work), *extra])
        return rc, out.getvalue()

    def mutation_repo(self) -> Path:
        """変異の行を選ぶ Repository（選ぶ処理と変異の段が、 表を読んだときの umask を一時の場所に書く）。"""
        return MutationScopeTest.make(self, {"src/core.py": MUT_SRC["src/core.py"] + "# 直した\n"},
                                      table=MUT_TABLE_UMASK)

    def test_mutation_selection_and_jobs_run_with_022_and_the_umask_is_given_back(self):
        """変異の行を選ぶ処理（PR のコードを動かす）も、 job の umask で流れる。 道具が終わったら（PASS でも、 流し始めた後の
        道具の中の誤りでも）、 流す人の umask に戻す。"""
        from unittest import mock
        self.umask(0o077)
        t = self.mutation_repo()
        rc, out = self.in_process(t, "--keep")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.now_umask(), 0o077, "道具が終わったら、 流す人の umask に戻す")
        self.assertIn("・変異 選んだ 1 行／全 3 行・umask 022・", out)
        self.assertEqual((self.work / R.MUTATION_SELECT_DIR / "temp" / "table-umask").read_text().split(), ["022"],
                         "変異の行を選ぶ処理の umask")
        seen = [x for d in self.work.glob("job-[0-9]*") if (d / "temp" / "table-umask").exists()
                for x in (d / "temp" / "table-umask").read_text().split()]
        self.assertTrue(seen, "変異の段が表を読んでいない")
        self.assertEqual(set(seen), {"022"}, "変異の段の umask")
        with mock.patch.object(R, "_select_mutations", side_effect=RuntimeError("壊れた")):
            rc, out = self.in_process(t)
        self.assertEqual(rc, 1, out)
        self.assertIn("job を流し始めた後に道具の中の誤りで止めました", out)
        self.assertEqual(self.now_umask(), 0o077, "道具の中の誤りで止まっても、 流す人の umask に戻す")

    def test_job_places_do_not_follow_the_process_umask(self):
        """道具が umask を決める順によらず（決める所を外しても）、 job の置き場（job-NN とその下・変異の行を選ぶ置き場と
        その下・選んだ行の置き場）は 755 で作る。 umask を決める所を、 流す人の umask のままにする物に替えて確かめる。"""
        from unittest import mock
        self.umask(0o077)
        t = self.mutation_repo()
        keep = lambda target: (self.now_umask(), self.now_umask())    # noqa: E731
        with mock.patch.object(R, "_set_umask", side_effect=keep):
            rc, out = self.in_process(t, "--keep")
        self.assertEqual(rc, 0, out)
        self.assertIn("umask: 077（流した人の shell と同じ。", out)
        self.assertIn("・umask 077・", out, "記録の行は、 決めた値を出す")
        sel = self.work / R.MUTATION_SELECT_DIR
        places = [sel, sel / "home", sel / "temp", self.work / R.MUTATION_ROWS_DIR]
        jobs = sorted(self.work.glob("job-[0-9]*"))
        self.assertTrue(jobs)
        for j in jobs:
            places += [j, j / "ws", j / "home", j / "temp"]
        for d in places:
            with self.subTest(place=str(d.relative_to(self.work))):
                self.assertEqual(stat.S_IMODE(os.lstat(d).st_mode), 0o755, oct(os.lstat(d).st_mode))


class CanonicalPinTest(E2E):
    """ほかの Repository の検査は、 正本の clone の origin/main の固定の印の commit の道具で流す（#605。 development-docs#1253 の
    決定 21-1-a・21-4-a）。 印の commit の `scripts/ci/` を利用者の cache の下に読むだけの形で取り出し、 そこの道具で流し直し、
    記録の行の正本の ref を「固定」にする。 `--canonical-ref` を渡したら固定の外（「固定の外:<ref>」）、 `MirumeAI/.github` 自身の
    検査は今までどおり origin/main。 印が無い・形が違う・祖先でない・固定を知らない commit・取り出した置き場の中身が違うときは、
    何も流さずに止まる。"""

    WF = """\
        on: pull_request
        jobs:
          j:
            runs-on: ubuntu-latest
            steps:
              - run: echo ok
        """

    def setUp(self):
        super().setUp()
        self.cache = self.root / "cache"
        self.target = _repo(self.root, self.wf(self.WF), {"a.txt": "1\n"})
        _git(self.target, "remote", "add", "origin", "https://github.com/MirumeAI/example.git")
        # 正本: 印の commit（p1。 検査の道具は手元の道具に 1 行足した物。 流し直したことを道具の版で見分ける）と、
        # 印を置いた commit（main）。 clone の origin/main が main
        src = self.root / "canon-src"
        src.mkdir()
        _git(src, "init", "-q", "-b", "main")
        for f in HERE.iterdir():
            if f.is_file() and f.name != "CANONICAL_PIN":
                dest = src / "scripts" / "ci" / f.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(f.read_bytes())
        tool = src / "scripts" / "ci" / "run_required_verification.py"
        tool.write_bytes(tool.read_bytes() + b"# pinned copy\n")
        self.pinned_blob = R._blob_sha(tool.read_bytes())
        _git(src, "add", "-A")
        _git(src, "commit", "-q", "-m", "道具")
        self.p1 = _git(src, "rev-parse", "HEAD")
        self.src = src
        self.set_pin(f"{self.p1}\n")

    def set_pin(self, text, at: str = "main") -> None:
        _git(self.src, "switch", "-q", at)
        (self.src / "scripts" / "ci" / "CANONICAL_PIN").write_text(text, encoding="utf-8")
        _git(self.src, "add", "-A")
        _git(self.src, "commit", "-q", "-m", "印")
        canon = self.root / "canon"
        if canon.exists():
            shutil.rmtree(canon)
        _git(self.root, "clone", "-q", str(self.src), str(canon))
        self.canon = canon

    def run_pinned(self, *extra, env: dict | None = None):
        self.runs += 1
        self.work = self.root / f"work-{self.runs}"
        cmd = [sys.executable, "-B", str(RUNNER), str(self.target), "--head", "pr", "--base", "main",
               "--canonical", str(self.canon), "--python", f"{PYVER}={sys.executable}", "--work", str(self.work), *extra]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                              env=dict(os.environ, XDG_CACHE_HOME=str(self.cache), **(env or {})))

    def tools(self) -> Path:
        return self.cache / "mirumeai" / R.PIN_TOOLS / self.p1

    def test_another_repository_runs_the_tools_of_the_pin(self):
        p = self.run_pinned()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"固定の印の commit {self.p1[:12]} の道具で流し直します", p.stdout)
        want = f"・正本の道具 MirumeAI/.github 固定 {self.p1[:12]}・道具 {self.pinned_blob[:12]}（正本と同じ）・"
        record = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1, p.stdout)
        self.assertIn(want, record[0], "流したのは印の commit の道具（手元の道具ではない）")
        logs = Path(p.stdout.strip().splitlines()[-1].split("段ごとの記録: ", 1)[1])
        summary = json.loads((logs / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["canonical_ref"], summary["canonical"]), ("固定", self.p1))
        # 取り出した置き場は本人だけ・読むだけ
        top = self.tools()
        self.assertEqual(stat.S_IMODE(os.lstat(top.parent).st_mode) & 0o077, 0)
        self.assertEqual(stat.S_IMODE(os.lstat(top).st_mode), 0o555)
        tool = top / "scripts" / "ci" / "run_required_verification.py"
        self.assertEqual(stat.S_IMODE(os.lstat(tool).st_mode), 0o444)
        self.assertEqual(R._blob_sha(tool.read_bytes()), self.pinned_blob)
        self.assertFalse(list(top.parent.glob(".tmp-*")), "一時の置き場を残さない")
        # 2 回目は、 取り出した置き場を照らして使う（取り出し直さない）
        before = os.lstat(tool).st_mtime_ns
        p = self.run_pinned()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.lstat(tool).st_mtime_ns, before)
        # 正本の main が印を変えずに進んでも、 同じ固定の道具で流れる
        _git(self.src, "switch", "-q", "main")
        (self.src / "README.md").write_text("x\n", encoding="utf-8")
        _git(self.src, "add", "-A")
        _git(self.src, "commit", "-q", "-m", "進む")
        _git(self.canon, "fetch", "-q", "origin")
        p = self.run_pinned()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(want, p.stdout)

    def test_a_passed_ref_is_outside_the_pin(self):
        p = self.run_pinned("--canonical-ref", "origin/main")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("・正本の道具 MirumeAI/.github 固定の外:origin/main ", p.stdout)
        self.assertIn("門の記録には使えません", p.stdout)
        self.assertNotIn("の道具で流し直します", p.stdout)
        self.assertFalse(self.tools().exists(), "固定の外では取り出さない")

    def test_the_canonical_repository_itself_is_not_pinned(self):
        _git(self.target, "remote", "set-url", "origin", "https://github.com/MirumeAI/.github.git")
        p = self.run_pinned()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("・正本の道具 MirumeAI/.github origin/main ", p.stdout)
        self.assertFalse(self.tools().exists())

    def test_a_pin_that_cannot_be_used_stops_before_anything_runs(self):
        cases = [("形", "A" * 40 + "\n", "固定の印の形が違います"),
                 ("改行なし", self.p1, "固定の印の形が違います"),
                 ("2 行", f"{self.p1}\n\n", "固定の印の形が違います"),
                 ("無い commit", "0" * 40 + "\n", "正本の clone にありません")]
        for name, text, word in cases:
            with self.subTest(name):
                self.set_pin(text)
                self.assertRefused(self.run_pinned(), word)
        # main の祖先でない（別の枝の commit）
        _git(self.src, "switch", "-q", "-c", "side", self.p1)
        (self.src / "x.txt").write_text("x\n", encoding="utf-8")
        _git(self.src, "add", "-A")
        _git(self.src, "commit", "-q", "-m", "枝")
        side = _git(self.src, "rev-parse", "HEAD")
        self.set_pin(f"{side}\n")
        _git(self.canon, "fetch", "-q", "origin", "side")
        self.assertRefused(self.run_pinned(), "祖先ではありません")
        # 固定を知らない commit（最初の固定の前）
        _git(self.src, "switch", "-q", "main")
        _git(self.src, "rm", "-q", "scripts/ci/canonical_pin.py")
        _git(self.src, "commit", "-q", "-m", "知らない")
        unaware = _git(self.src, "rev-parse", "HEAD")
        self.set_pin(f"{unaware}\n")
        self.assertRefused(self.run_pinned(), "固定の形を知りません")
        # 印が無い
        _git(self.src, "rm", "-q", "scripts/ci/CANONICAL_PIN")
        _git(self.src, "commit", "-q", "-m", "印を消す")
        _git(self.canon, "fetch", "-q", "origin")
        self.assertRefused(self.run_pinned(), "固定の印（scripts/ci/CANONICAL_PIN）がありません")

    def test_a_changed_tool_place_stops(self):
        self.assertEqual(self.run_pinned("--list").returncode, 0)
        tool = self.tools() / "scripts" / "ci" / "run_required_verification.py"
        tool.chmod(0o644)
        tool.write_bytes(tool.read_bytes() + b"# x\n")
        tool.chmod(0o444)
        self.assertRefused(self.run_pinned(), "印の commit")
        self.assertIn("の中身が印の commit と違います", self.run_pinned().stderr)
        tool.chmod(0o644)
        tool.write_bytes(tool.read_bytes()[: -len(b"# x\n")])
        self.assertIn("本人の読むだけの物ではありません", self.run_pinned().stderr, "書ける物は使わない")
        tool.chmod(0o444)
        self.assertEqual(self.run_pinned("--list").returncode, 0, "元に戻せば使う")
        extra = self.tools() / "scripts" / "ci" / "extra.py"
        os.chmod(extra.parent, 0o755)
        extra.write_text("x\n", encoding="utf-8")
        extra.chmod(0o444)
        os.chmod(extra.parent, 0o555)
        self.assertIn("は印の commit にありません", self.run_pinned().stderr)
        os.chmod(extra.parent, 0o755)
        extra.unlink()
        os.chmod(extra.parent, 0o555)
        tool.chmod(0o666)
        self.assertIn("本人の読むだけの物ではありません", self.run_pinned().stderr)
        tool.chmod(0o444)
        self.addCleanup(lambda: R._unlock_tree(self.tools().parent))

    def test_a_pin_changed_while_running_again_stops(self):
        p = self.run_pinned(env={R.PIN_EXEC_ENV: "f" * 40})
        self.assertRefused(p, "固定の印が流す間に変わりました")
        p = self.run_pinned(env={R.PIN_EXEC_ENV: self.p1})
        self.assertRefused(p, "道具が固定の版の置き場にありません")

    def tearDown(self):
        base = self.cache / "mirumeai" / R.PIN_TOOLS
        if base.exists():
            R._unlock_tree(base)


# ------------------------------------------------------------------ 約束の配布物（#648）
def _sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _wheel(path: Path, name: str, version: str, module: str, requires: tuple = ()) -> bytes:
    """pip が入れられる小さな純 Python の wheel（作り物。 名前の module 1 つと dist-info だけ）を作り、 中身を返す。"""
    import base64
    import hashlib
    import zipfile
    info = f"{name.replace('-', '_')}-{version}.dist-info"
    files = {f"{module}/__init__.py": f"NAME = {name!r}\n".encode(),
             f"{info}/METADATA": ("Metadata-Version: 2.1\n" f"Name: {name}\n" f"Version: {version}\n"
                                  + "".join(f"Requires-Dist: {r}\n" for r in requires)).encode(),
             f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    record = "".join(f"{k},sha256={base64.urlsafe_b64encode(hashlib.sha256(v).digest()).rstrip(b'=').decode()},{len(v)}\n"
                     for k, v in files.items()) + f"{info}/RECORD,,\n"
    files[f"{info}/RECORD"] = record.encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return path.read_bytes()


#: 作り物の束の名前（Core の名前のほかは一般の名前）
_ENGINE_CONTRACT = "mirumeai_gdm_inspection_engine_contract-{v}-py3-none-any.whl"
_GDM_CONTRACT = "mirumeai_gdm_inspection_contract-{v}-py3-none-any.whl"
_ENGINE_WHEEL = "mirumeai_gdm_inspection_engine-{v}-py3-none-any.whl"
_DEP_WHEEL = "example_dep-1.0-py3-none-any.whl"
_EC, _GC = "e1" * 20, "c2" * 20       # 数字だけの 40 桁は YAML が数と読むので、 16 進の字を混ぜる


def _seal(bundle: Path) -> str:
    """束の SHA256SUMS を、 載せる物（SHA256SUMS と release.json のほかの普通のファイル）から書き直し、 release.json の
    sha256sums_sha256 を合わせる。 SHA256SUMS の sha256 を返す。"""
    rels = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*")
                  if p.is_file() and not p.is_symlink() and p.name not in ("SHA256SUMS", "release.json"))
    data = "".join(f"{_sha((bundle / r).read_bytes())}  {r}\n" for r in rels).encode()
    (bundle / "SHA256SUMS").write_bytes(data)
    rj = bundle / "release.json"
    if rj.exists():
        rec = json.loads(rj.read_text(encoding="utf-8"))
        rec["sha256sums_sha256"] = _sha(data)
        rj.write_text(json.dumps(rec), encoding="utf-8")
    return _sha(data)


def _bundles(house: Path, py: str = PYVER, tag: str = "v0.26.0", requires: tuple = ()) -> dict:
    """作り物の束 2 つ（撮像側と判定側。 `house` は案件のフォルダの wheelhouse/ に当たる）。 撮像側の束は約束の配布物・Web の
    lock・依存の wheel 1 つ・撮像側自身の wheel、 判定側の束は約束の配布物。 返すのは versions.yaml の値（鍵 → (tag, commit,
    sha256sums_sha256)）。"""
    v = tag[1:]
    eng = house / "gdm-inspection-engine" / tag
    gdm = house / "gdm-inspection" / tag
    ec = _wheel(eng / "contract" / _ENGINE_CONTRACT.format(v=v), "mirumeai-gdm-inspection-engine-contract", v,
                "example_engine_contract", requires)
    dep = _wheel(eng / "wheelhouse" / _DEP_WHEEL, "example-dep", "1.0", "example_dep")
    own = _wheel(eng / "wheelhouse" / _ENGINE_WHEEL.format(v=v), "mirumeai-gdm-inspection-engine", v, "example_engine_body")
    (eng / "requirements-web.lock").write_text(
        f"# 作り物の Web の lock\nexample-dep==1.0 --hash=sha256:{_sha(dep)}\n"
        f"mirumeai-gdm-inspection-engine=={v} --hash=sha256:{_sha(own)}\n", encoding="utf-8")
    gc = _wheel(gdm / "contract" / _GDM_CONTRACT.format(v=v), "mirumeai-gdm-inspection-contract", v, "example_gdm_contract")
    out = {}
    for key, b, commit, wheel, data in (("gdm_inspection_engine", eng, _EC, _ENGINE_CONTRACT, ec),
                                        ("gdm_inspection", gdm, _GC, _GDM_CONTRACT, gc)):
        (b / "release.json").write_text(json.dumps(
            {"schema_version": 1, "tag": tag, "commit": commit, "version": v,
             "contract": {"wheel": wheel.format(v=v), "wheel_sha256": _sha(data)}, "build": {"python": f"{py}.1"}}),
            encoding="utf-8")
        out[key] = (tag, commit, _seal(b))
    return out


def _versions_text(chosen: dict) -> str:
    """versions.yaml（形の版 3）。 chosen は鍵 → (tag, commit, sha256sums_sha256 か None)。"""
    text = "schema_version: 3\n"
    for key, repo in (("gdm_inspection_engine", "MirumeAI/GDM-inspection-engine"), ("gdm_inspection", "MirumeAI/GDM-inspection")):
        tag, commit, sums = chosen.get(key, (None, None, None))
        text += (f"\n{key}:\n  repository: {repo}\n  tag: {tag or 'null'}\n  commit: {commit or 'null'}\n"
                 + (f"  sha256sums_sha256: {sums}\n" if sums else ""))
    return text


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipIf(R.yaml is None, "PyYAML が要る（CI では先の段で入れる）")
class ContractHouseTest(unittest.TestCase):
    """**約束の配布物と依存を、 versions.yaml の sha256sums_sha256 から照らし、 照らした物だけを写す**（#648。
    MirumeAI/.github#648 の 2026-12-25 の利用者の決定 58-1-a〜58-5-a）。 照らせなければ入れずに止め、 文に束の置き場の道を出さない。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        # 束の置き場の道に入る印（案件のフォルダの名前に当たる。 文に出さない）
        self.house = self.root / "case-folder-marker-x7" / "wheelhouse"
        self.chosen = _bundles(self.house)
        self.eng = self.house / "gdm-inspection-engine" / "v0.26.0"
        self.gdm = self.house / "gdm-inspection" / "v0.26.0"
        self.n = 0

    def build(self, versions: "str | None" = None, house: "Path | None | str" = "default", python: str = PYVER):
        self.n += 1
        dest = self.root / f"job-{self.n:02d}" / R.CONTRACT_DIR
        dest.parent.mkdir()
        got = R._contract_house(_versions_text(self.chosen) if versions is None else versions,
                                self.house if house == "default" else house, python, dest)
        return got, dest

    def refused(self, words: str, **kw) -> str:
        with self.assertRaises(R.ContractError) as cm:
            self.build(**kw)
        msg = str(cm.exception)
        self.assertIn(words, msg)
        self.assertNotIn("case-folder-marker-x7", msg, "束の置き場の道を文に出さない")
        return msg

    def test_the_checked_files_and_a_hashed_lock_are_written(self):
        got, dest = self.build()
        v = "0.26.0"
        self.assertEqual(sorted(p.name for p in dest.iterdir()),
                         sorted([R.CONTRACT_LOCK, _ENGINE_CONTRACT.format(v=v), _GDM_CONTRACT.format(v=v), _DEP_WHEEL]),
                         "撮像側自身の wheel と、 束のほかの物は写さない")
        lock = (dest / R.CONTRACT_LOCK).read_text(encoding="utf-8")
        rows = [ln for ln in lock.splitlines() if not ln.startswith("#")]
        self.assertEqual(sorted(ln.split(" ")[0] for ln in rows),
                         ["example-dep==1.0", f"mirumeai-gdm-inspection-contract=={v}",
                          f"mirumeai-gdm-inspection-engine-contract=={v}"])
        for ln in rows:
            name = [p.name for p in dest.iterdir() if p.name.startswith(ln.split("==")[0].replace("-", "_") + "-")]
            self.assertEqual(len(name), 1, ln)
            self.assertEqual(ln.split("--hash=sha256:")[1], _sha((dest / name[0]).read_bytes()))
        for p in dest.iterdir():
            self.assertFalse(p.is_symlink())
            self.assertEqual(stat.S_IMODE(p.stat().st_mode) & 0o022, 0)
        self.assertEqual(stat.S_IMODE(dest.stat().st_mode), R.JOB_DIR_MODE)
        self.assertNotEqual((dest / _DEP_WHEEL).stat().st_ino, (self.eng / "wheelhouse" / _DEP_WHEEL).stat().st_ino,
                            "新しく写す（job が書き換えても束は変わらない）")
        self.assertEqual(got["cores"], [("GDM-inspection-engine", "v0.26.0", self.chosen["gdm_inspection_engine"][2][:12]),
                                        ("GDM-inspection", "v0.26.0", self.chosen["gdm_inspection"][2][:12])])
        self.assertEqual(got["deps"], 1)
        note = R._contract_note(got)
        self.assertEqual(note, f"約束の配布物 GDM-inspection-engine v0.26.0 SHA256SUMS {self.chosen['gdm_inspection_engine'][2][:12]}"
                               f"／GDM-inspection v0.26.0 SHA256SUMS {self.chosen['gdm_inspection'][2][:12]}")

    def test_only_the_engine_may_be_chosen(self):
        """判定側を選ばない（未選択）ときは、 撮像側の約束の配布物と依存だけ。"""
        self.chosen.pop("gdm_inspection")
        got, dest = self.build()
        self.assertEqual([c[0] for c in got["cores"]], ["GDM-inspection-engine"])
        self.assertNotIn(_GDM_CONTRACT.format(v="0.26.0"), [p.name for p in dest.iterdir()])

    def test_the_anchor_and_the_record_must_match(self):
        """錨（versions.yaml の sha256sums_sha256）と SHA256SUMS、 release.json の食い違いの照らし（tag・commit・
        contract.wheel_sha256・build.python）のどれに外れても、 入れずに止める。"""
        eng = self.chosen["gdm_inspection_engine"]
        self.chosen["gdm_inspection_engine"] = (eng[0], eng[1], "f" * 64)
        self.refused("SHA256SUMS の sha256")
        self.chosen["gdm_inspection_engine"] = (eng[0], eng[1], None)
        self.refused("sha256sums_sha256（64 桁")
        self.chosen["gdm_inspection_engine"] = eng
        self.refused("製品の job の Python 3.99 と違います", python="3.99")
        rj = self.gdm / "release.json"
        orig = rj.read_text(encoding="utf-8")
        for label, change, words in (
                ("tag", {"tag": "v0.26.1"}, "tag・commit が versions.yaml と違います"),
                ("commit", {"commit": "d3" * 20}, "tag・commit が versions.yaml と違います"),
                ("contract.wheel_sha256", {"contract": {"wheel": _GDM_CONTRACT.format(v="0.26.0"), "wheel_sha256": "e" * 64}},
                 "contract.wheel_sha256 が SHA256SUMS と違います"),
                ("contract が無い", {"contract": None}, "約束の配布物（contract.wheel）がありません"),
                ("build.python が無い", {"build": {}}, "build.python（X.Y.Z）がありません"),
                ("sha256sums_sha256", {"sha256sums_sha256": "d" * 64}, "release.json の sha256sums_sha256 が SHA256SUMS と違います")):
            with self.subTest(label):
                rj.write_text(json.dumps({**json.loads(orig), **change}), encoding="utf-8")
                self.refused(words)
        rj.write_text(orig, encoding="utf-8")
        self.build()

    def test_files_that_differ_from_the_sums_are_not_given(self):
        """SHA256SUMS に載った後に変わった約束の配布物・依存の wheel・lock は、 写したバイトの照らしで止める。"""
        for label, rel, words in (("約束の配布物", f"contract/{_ENGINE_CONTRACT.format(v='0.26.0')}", "の sha256 が SHA256SUMS と違います"),
                                  ("依存の wheel", f"wheelhouse/{_DEP_WHEEL}", "の sha256 が SHA256SUMS と違います"),
                                  ("Web の lock", "requirements-web.lock", "requirements-web.lock の sha256 が SHA256SUMS と違います")):
            with self.subTest(label):
                p = self.eng / rel
                orig = p.read_bytes()
                p.write_bytes(orig + b"\n")
                self.refused(words)
                p.write_bytes(orig)

    def test_the_lock_gives_every_dependency_but_the_engine_itself(self):
        """依存の組は撮像側の束の Web の lock から撮像側自身の行を除いた全部（決定 58-3-a）。 撮像側自身の行が無い・ほかの Core の
        配布物の行・形の違う行・2 度出る名前・束に無い wheel は止める。"""
        lock = self.eng / "requirements-web.lock"
        orig = lock.read_text(encoding="utf-8")
        own = [ln for ln in orig.splitlines() if ln.startswith("mirumeai-gdm-inspection-engine==")][0]
        dep = [ln for ln in orig.splitlines() if ln.startswith("example-dep==")][0]
        for label, text, words in (
                ("撮像側自身の行が無い", orig.replace(own + "\n", ""), "撮像側自身（mirumeai-gdm-inspection-engine）の行がありません"),
                ("ほかの Core の配布物", orig + f"mirumeai-gdm-inspection==0.26.0 --hash=sha256:{'a' * 64}\n", "Core の配布物"),
                ("撮像側の約束の配布物を lock に",
                 orig + f"mirumeai-gdm-inspection-engine-contract==0.26.0 --hash=sha256:{'a' * 64}\n", "Core の配布物"),
                ("判定側の約束の配布物の束に無い wheel",
                 orig + f"mirumeai-gdm-inspection-contract==0.26.0 --hash=sha256:{'a' * 64}\n", "の hash の wheel がありません"),
                ("形の違う行", orig + "-e ./somewhere\n", "の形が違います"),
                ("2 度出る名前", orig + dep.replace("example-dep", "Example_Dep") + "\n", "が 2 度あります"),
                ("束に無い wheel", orig + f"other-dep==2.0 --hash=sha256:{'b' * 64}\n", "の hash の wheel がありません"),
                ("名前の違う wheel", orig.replace("example-dep==1.0", "another-dep==1.0"), "の名前か版が")):
            with self.subTest(label):
                lock.write_text(text, encoding="utf-8")
                self.chosen["gdm_inspection_engine"] = (*self.chosen["gdm_inspection_engine"][:2], _seal(self.eng))
                self.refused(words)
        lock.write_text(orig, encoding="utf-8")
        self.chosen["gdm_inspection_engine"] = (*self.chosen["gdm_inspection_engine"][:2], _seal(self.eng))
        self.build()

    def engine_lock_has_the_gdm_contract(self, data: bytes, version: str = "0.26.0") -> None:
        """撮像側の束の wheelhouse/ に判定側の約束の配布物（data）を置き、 Web の lock にその行を足して封をし直す（#692。
        撮像側の束は #1308 の後の版から、 判定側の約束の配布物を Web の lock に載せる）。"""
        name = _GDM_CONTRACT.format(v=version)
        (self.eng / "wheelhouse" / name).write_bytes(data)
        lock = self.eng / "requirements-web.lock"
        lock.write_text(lock.read_text(encoding="utf-8")
                        + f"mirumeai-gdm-inspection-contract=={version} --hash=sha256:{_sha(data)}\n", encoding="utf-8")
        self.chosen["gdm_inspection_engine"] = (*self.chosen["gdm_inspection_engine"][:2], _seal(self.eng))

    def test_the_gdm_contract_in_the_engine_lock_must_be_the_chosen_one(self):
        """撮像側の束の Web の lock の判定側の約束の配布物は、 選んだ判定側の束の約束の配布物と同じ版・sha256 のときだけ受け、
        1 つだけ写す（#692）。 違う物・判定側を選んでいないときは入れずに止める。"""
        gdm_wheel = (self.gdm / "contract" / _GDM_CONTRACT.format(v="0.26.0")).read_bytes()
        self.engine_lock_has_the_gdm_contract(gdm_wheel)
        got, dest = self.build()
        names = sorted(p.name for p in dest.iterdir())
        self.assertEqual(names, sorted([R.CONTRACT_LOCK, _ENGINE_CONTRACT.format(v="0.26.0"), _GDM_CONTRACT.format(v="0.26.0"),
                                        _DEP_WHEEL]))
        rows = [ln for ln in (dest / R.CONTRACT_LOCK).read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
        self.assertEqual([ln for ln in rows if ln.startswith("mirumeai-gdm-inspection-contract==")],
                         [f"mirumeai-gdm-inspection-contract==0.26.0 --hash=sha256:{_sha(gdm_wheel)}"], "1 行だけ")
        self.assertEqual((dest / _GDM_CONTRACT.format(v="0.26.0")).read_bytes(), gdm_wheel)
        self.assertEqual(got["deps"], 1, "判定側の約束の配布物は依存に数えない")
        # 判定側を選ばない: 照らせないので止める
        chosen = dict(self.chosen)
        self.chosen.pop("gdm_inspection")
        self.refused("判定側の約束の配布物の在る版を選んでいないので照らせません")
        self.chosen = chosen

    def test_a_gdm_contract_in_the_engine_lock_that_differs_is_refused(self):
        """撮像側の束の判定側の約束の配布物の版か中身が、 選んだ判定側の束の物と違えば止める（#692）。"""
        other = _wheel(self.root / "other" / _GDM_CONTRACT.format(v="0.25.0"), "mirumeai-gdm-inspection-contract", "0.25.0",
                       "example_gdm_contract")
        self.engine_lock_has_the_gdm_contract(other, "0.25.0")
        self.refused("選んだ判定側の束の約束の配布物と版か sha256 が違います")

    def test_a_gdm_contract_with_the_same_name_but_other_bytes_is_refused(self):
        """撮像側の束の判定側の約束の配布物が、 選んだ判定側の束の物と名前と版が同じで中身が違えば止める（#692）。"""
        other = _wheel(self.root / "other" / _GDM_CONTRACT.format(v="0.26.0"), "mirumeai-gdm-inspection-contract", "0.26.0",
                       "example_other_contract")
        self.engine_lock_has_the_gdm_contract(other)
        msg = self.refused("が 2 つの物に当たります")
        self.assertIn(_GDM_CONTRACT.format(v="0.26.0"), msg)

    def test_places_and_links_outside_the_bundle_are_refused(self):
        """読むのは `<置き場>/<Core の置き場>/<タグ>/` の下だけ。 リンク・リンクを通る道・SHA256SUMS の道の外への形は断る。"""
        outside = self.root / "outside.whl"
        target = self.eng / "contract" / _ENGINE_CONTRACT.format(v="0.26.0")
        outside.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(outside)
        self.refused("リンク")
        target.unlink()
        shutil.copyfile(outside, target)
        sums = self.eng / "SHA256SUMS"
        orig = sums.read_text(encoding="utf-8")
        for label, line in (("..", f"{'a' * 64}  ../x.whl\n"), ("絶対の道", f"{'a' * 64}  /x.whl\n"),
                            ("2 度", orig.splitlines()[0] + "\n"), ("release.json", f"{'a' * 64}  release.json\n")):
            with self.subTest(label):
                sums.write_text(orig + line, encoding="utf-8")
                self.chosen["gdm_inspection_engine"] = (*self.chosen["gdm_inspection_engine"][:2], _sha(sums.read_bytes()))
                self.refused("SHA256SUMS の")
        sums.write_text(orig, encoding="utf-8")

    def test_without_a_bundle_or_a_version_with_the_contract_nothing_is_given(self):
        """束が無い・置き場が無い・約束の配布物の在る版を選んでいないときは、 入れずに止める（飛ばして通さない）。"""
        self.refused("Product Release の束の置き場がありません", house=None)
        shutil.rmtree(self.gdm)
        self.refused("GDM-inspection v0.26.0 の束が置き場にありません（wheelhouse の gdm-inspection/v0.26.0/）")
        old = {k: ("v0.24.0", v[1], v[2]) for k, v in self.chosen.items()}
        self.refused("約束の配布物の在る版（v0.25.0 から）がありません", versions=_versions_text(old))
        self.refused("撮像側（gdm_inspection_engine）に約束の配布物の在る版を選んでいない",
                     versions=_versions_text({"gdm_inspection_engine": old["gdm_inspection_engine"],
                                              "gdm_inspection": self.chosen["gdm_inspection"]}))
        with self.assertRaises(R.ContractError) as cm:
            R._contract_house(None, self.house, PYVER, self.root / "unused")
        self.assertIn("head に versions.yaml がありません", str(cm.exception))

    def test_the_default_place_is_next_to_the_clone(self):
        """既定の置き場は、 検査する clone の隣の wheelhouse/（案件のフォルダの直下の clone のとき）。 無ければ無し。"""
        case = self.root / "case"
        (case / "repo").mkdir(parents=True)
        a = types.SimpleNamespace(wheelhouse=None, target=case / "repo")
        self.assertIsNone(R._wheelhouse(a))
        (case / "wheelhouse").mkdir()
        self.assertEqual(R._wheelhouse(a), case / "wheelhouse")
        a.wheelhouse = str(self.house)
        self.assertEqual(R._wheelhouse(a), self.house)

    def test_the_forms_are_those_of_the_dev_venv_tool_and_the_record_check(self):
        """lock と SHA256SUMS の行・build.python の形・束の置き場と本体の配布物の名前は、 開発の venv の道具と同じ（写して二重に
        持つ組なので、 ずれたら落ちる）。 約束の配布物の在る最初の版と Core は、 版の記録の照らしと同じ。"""
        root = HERE.parents[1]
        if not (root / "dev" / "make_venvs.py").is_file():
            self.skipTest("開発の venv の道具の無い置き場（正本の固定の版の取り出し）")
        mv = _load("make_venvs_for_rv", root / "dev" / "make_venvs.py")
        rrc = _load("release_record_check_for_rv", HERE / "release_record_check.py")
        self.assertEqual(R._LOCK_LINE.pattern, mv.LOCK_LINE.pattern)
        self.assertEqual(R._SUMS_LINE.pattern, mv.SUMS_LINE.pattern)
        self.assertEqual(R._PY_RECORD.pattern, mv.PY_RECORD.pattern)
        self.assertEqual(R.CONTRACT_UNLISTED, mv.SUMS_SELF)
        self.assertEqual(list(R.CONTRACT_CORES), list(mv.CORES))
        for key, (_repo, place, own, _contract) in R.CONTRACT_CORES.items():
            self.assertEqual(place, mv.BUNDLE_DIRS[key][0])
        self.assertEqual(R.CONTRACT_CORES["gdm_inspection_engine"][2], mv.IA_DIST)
        self.assertEqual(R.CONTRACT_CORES["gdm_inspection"][2], mv.PDM_DIST)
        self.assertEqual(R.CONTRACT_CORES["gdm_inspection_engine"][0], mv.CORES["gdm_inspection_engine"])
        self.assertEqual(R.CONTRACT_CORES["gdm_inspection"][0], mv.CORES["gdm_inspection"])
        self.assertEqual(R.CONTRACT_DEPS_LOCK, mv.IA_LOCKS["web"])
        for name in ("Mirumeai_GDM.Inspection", "a-b_c.d", "X"):
            self.assertEqual(R._dist(name), mv.normalize(name))
        self.assertEqual(R.CONTRACT_SINCE, rrc.CONTRACT_SINCE)
        self.assertEqual(tuple(R.CONTRACT_CORES), rrc.CONTRACT_KEYS)

    def test_the_reusable_workflow_has_the_product_job(self):
        """正本の再利用 workflow の製品の job（#648 の決定 58-2-a）: 入力で有効にし（既定は無効。 今の呼び出し側は変わらない）、
        checks の後に、 選んだ Python で、 照らした置き場から index を使わずに hash で入れ、 pip check と製品の試験を流す。 Python の
        入力の既定は checks の既定と同じ（有効にしない呼び出し側に別の版を求めない）。"""
        root = HERE.parents[1]
        wf = R._load_yaml((root / R.CONTRACT_WORKFLOW).read_text(encoding="utf-8"), "reusable")
        inputs = wf["on"]["workflow_call"]["inputs"]
        self.assertIs(inputs[R.CONTRACT_INPUT]["default"], False)
        self.assertEqual(inputs["product-python-version"]["default"], inputs["python-version"]["default"])
        job = wf["jobs"][R.CONTRACT_JOB]
        self.assertEqual(job["if"], "${{ inputs.%s }}" % R.CONTRACT_INPUT)
        self.assertEqual(job["needs"], "checks")
        setup = [s for s in job["steps"] if str(s.get("uses", "")).split("@")[0] == "actions/setup-python"]
        self.assertEqual([s["with"]["python-version"] for s in setup], ["${{ inputs.product-python-version }}"])
        runs = "\n".join(str(s.get("run", "")) for s in job["steps"])
        self.assertIn("--isolated --no-index --only-binary=:all: --require-hashes --no-deps", runs)
        self.assertIn(f'--find-links "${R.CONTRACT_ENV}" -r "${R.CONTRACT_ENV}/{R.CONTRACT_LOCK}"', runs)
        self.assertIn("python -m pip check", runs)
        self.assertIn("python -m unittest discover -s tests/product -v", runs)
        self.assertIn(f'if [ -z "${{{R.CONTRACT_ENV}:-}}" ]', runs, "渡されていなければ落ちる（GitHub Actions でも）")

    # ---- 製品の job の正本の道と案件の追加の試験（#795。 RW-1-a） ----

    def product_workflow(self) -> tuple:
        """正本の再利用 workflow と、 その製品の job。"""
        wf = R._load_yaml((HERE.parents[1] / R.CONTRACT_WORKFLOW).read_text(encoding="utf-8"), "reusable")
        return wf, wf["jobs"][R.CONTRACT_JOB]

    def extra_step(self, job: dict) -> dict:
        """追加の試験の段（入力の値を環境変数で受ける段。 ちょうど 1 つ）。"""
        hits = [s for s in job["steps"] if EXTRA_ENV in (s.get("env") or {})]
        self.assertEqual(len(hits), 1, "入力を環境変数で受ける段")
        return hits[0]

    def test_the_product_job_gives_the_canonical_and_runs_in_the_caller(self):
        """製品の job は、 checks の job と同じく呼び出し側を target に、 正本を validators に checkout し、 段は全部 target で流す。
        正本の根の道（MIRUMEAI_DOT_GITHUB）は、 製品の試験と追加の試験の段にだけ渡す（約束の配布物を入れる段と pip check の
        段には渡さず、 約束の配布物の置き場の道〔MIRUME_CONTRACT_HOUSE〕は今どおり道具が job に渡す）。"""
        wf, job = self.product_workflow()

        def checkouts(j):
            return [s.get("with") or {} for s in j["steps"] if str(s.get("uses", "")).split("@")[0] == "actions/checkout"]

        self.assertEqual(checkouts(job), [{"path": "target"}, {"repository": R.CANONICAL_SLUG, "path": "validators"}])
        self.assertEqual(checkouts(job), checkouts(wf["jobs"]["checks"]))
        runs = [s for s in job["steps"] if "run" in s]
        self.assertEqual([s.get("working-directory") for s in runs], ["target"] * len(runs))
        tests = [s for s in runs if "unittest discover" in s["run"]]
        self.assertEqual(len(tests), 2, "製品の試験と追加の試験")
        self.assertIn("python -m unittest discover -s tests/product -v", tests[0]["run"])
        self.assertIs(tests[1], self.extra_step(job))
        for s in tests:
            self.assertEqual(s["env"][DOT_ENV], "${{ github.workspace }}/validators", s["name"])
        for s in runs:
            self.assertNotIn(R.CONTRACT_ENV, s.get("env") or {}, "置き場の道は道具が job に渡す")
            if s not in tests:
                self.assertNotIn(DOT_ENV, s.get("env") or {}, s["name"])

    def test_the_extra_dirs_input_is_empty_by_default_and_reaches_the_step_by_env(self):
        """入力 product-extra-test-dirs は既定が空の字（今の呼び出し側では追加の試験の段が流れない）で、 値は環境変数で段に
        渡す。 製品の job のどの段の run にも式を書かない（値を命令の字として読ませない）。"""
        wf, job = self.product_workflow()
        inp = wf["on"]["workflow_call"]["inputs"][EXTRA_INPUT]
        self.assertEqual((inp["type"], inp["required"], inp["default"]), ("string", False, ""))
        step = self.extra_step(job)
        self.assertEqual(step["if"], "${{ inputs.%s != '' }}" % EXTRA_INPUT)
        self.assertEqual(step["env"][EXTRA_ENV], "${{ inputs.%s }}" % EXTRA_INPUT)
        self.assertEqual(json.dumps(wf["jobs"], ensure_ascii=False).count(f"inputs.{EXTRA_INPUT}"), 2,
                         "入力を読むのは、 追加の試験の段の条件と環境変数だけ")
        for s in job["steps"]:
            self.assertNotIn("${{", str(s.get("run", "")), s.get("name"))
        self.assertFalse(R._cond(step["if"], R.Expr({"inputs": {EXTRA_INPUT: ""}, "env": {}})), "既定では流れない")
        self.assertTrue(R._cond(step["if"], R.Expr({"inputs": {EXTRA_INPUT: "dev/tests"}, "env": {}})))

    def run_extra(self, value: str, fail: str = "") -> tuple:
        """追加の試験の段の命令を、 GitHub と同じ `bash -e` で、 偽の python（引数・今いる所・正本の道を 1 行に書き留め、
        置き場が fail なら落ちる）を PATH の先に置いて流す。 (結果, 書き留めた行の並び, 呼び出し側の根, 正本の道)。"""
        _wf, job = self.product_workflow()
        base = self.root / f"extra-{self.n}"
        self.n += 1
        target, bin_dir = base / "ws" / "target", base / "bin"
        for d in (target / "zz", bin_dir):
            d.mkdir(parents=True)        # target の下の dir は、 glob を広げたら名前が変わることを見る物
        log = base / "calls.txt"
        fake = bin_dir / "python"
        fake.write_text('#!/bin/bash\nprintf \'%s\\t\' "$PWD" "$MIRUMEAI_DOT_GITHUB" "$@" >> "$FAKE_LOG"\n'
                        'printf \'\\n\' >> "$FAKE_LOG"\n[ -n "$FAKE_FAIL" ] && [ "$5" = "$FAKE_FAIL" ] && exit 1\nexit 0\n',
                        encoding="utf-8")
        fake.chmod(0o755)
        script = base / "step.sh"
        script.write_text(self.extra_step(job)["run"], encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in (DOT_ENV, EXTRA_ENV)}
        env.update({"PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", ""), "FAKE_LOG": str(log),
                    "FAKE_FAIL": fail, DOT_ENV: str(base / "ws" / "validators"), EXTRA_ENV: value})
        p = subprocess.run(["bash", "-e", str(script)], cwd=str(target), env=env, capture_output=True, text=True,
                           timeout=60)
        calls = [ln.rstrip("\t").split("\t") for ln in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
        return p, calls, target, base / "ws" / "validators"

    def test_the_extra_step_refuses_bad_dirs_before_running_any(self):
        """..の段・頭の /・頭の -・空の段（// と終わりの /）・区切りのほかの制御の字・置き場の無い値は、 段が断って落とす。
        1 つでも断れば、 照らしを通った置き場も流さない。"""
        ctrl = "区切り（空白・タブ・改行）のほかの制御の字があります"
        cases = [("/abs/tests", "頭が / の道です"), ("-h", "頭が - の道です"), ("dev/../other", ".. の段があります"),
                 ("..", ".. の段があります"), ("dev/tests ../other", ".. の段があります"),
                 ("dev//tests", "空の段があります"), ("dev/tests/", "空の段があります"),
                 ("dev/te\rsts", ctrl), ("dev/te\x1bsts", ctrl), ("dev/te\x7fsts", ctrl), ("dev/tests\x01", ctrl),
                 (" ", "置き場が 1 つもありません"), ("\n\t ", "置き場が 1 つもありません")]
        for value, words in cases:
            with self.subTest(value=value):
                p, calls, _t, _v = self.run_extra(value)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn("product-extra-test-dirs を断ります: " + words, p.stdout)
                self.assertEqual(calls, [], "断った値では何も流さない")
                self.assertFalse([c for c in p.stdout if ord(c) < 0x20 and c != "\n"], "出力に制御の字を出さない")

    def test_the_extra_step_runs_each_dir_in_the_callers_root_with_the_canonical(self):
        """空白・タブ・改行で区切った置き場ごとに、 呼び出し側の根で、 正本の道を渡して、 決まった命令を流す（glob は広げない）。
        どれかが落ちても残りを流し、 落ちる。"""
        p, calls, target, dot = self.run_extra("dev/tests  tools/a..b\n\t*\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(calls, [[str(target), str(dot), "-m", "unittest", "discover", "-s", d, "-p", "test_*.py", "-v"]
                                 for d in ("dev/tests", "tools/a..b", "*")])
        self.assertIn("案件の追加の試験: dev/tests", p.stdout)
        p, calls, _t, _v = self.run_extra("dev/a dev/b", fail="dev/a")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual([c[6] for c in calls], ["dev/a", "dev/b"])


@unittest.skipIf(R.yaml is None, "PyYAML が要る（CI では先の段で入れる）")
class ContractJobTest(E2E):
    """**正本の再利用 workflow の製品の job にだけ、 照らした置き場の道 1 つを渡し、 照らせなければ PASS にしない**（#648）。
    正本の製品の job は、 この Repository の再利用 workflow の物をそのまま使う（checks の job は、 置き場の道が渡らないことだけを
    照らす小さな物に替える）。 束の置き場の道（案件のフォルダの名前に当たる印）は、 出力にも記録にも段の記録にも出さない。"""

    MARK = "case-folder-marker-q3"

    def setUp(self):
        super().setUp()
        self.house = self.root / self.MARK / "wheelhouse"

    def canonical(self) -> Path:
        if getattr(self, "_canon", None) is not None:
            return self._canon
        real = R._load_yaml((HERE.parents[1] / R.CONTRACT_WORKFLOW).read_text(encoding="utf-8"), "reusable")
        inputs = real["on"]["workflow_call"]["inputs"]
        wf = {"on": {"workflow_call": {"inputs": {k: inputs[k] for k in (R.CONTRACT_INPUT, "product-python-version",
                                                                          EXTRA_INPUT)}}},
              "jobs": {"checks": {"runs-on": "ubuntu-latest",
                                  "steps": [{"run": f'test -z "${{{R.CONTRACT_ENV}:-}}"'}]},
                       R.CONTRACT_JOB: real["jobs"][R.CONTRACT_JOB]}}
        self._canon = _repo(self.root, {".github/workflows/basic-checks-reusable.yml": R.yaml.safe_dump(
            wf, allow_unicode=True, sort_keys=False)}, {}, name="canonical")
        return self._canon

    def caller(self, versions: str, on: bool = True, name: str = "target", extra_dirs: "str | None" = None) -> Path:
        """呼び出し側。 製品の試験（と、 extra_dirs を渡したら、 入力 product-extra-test-dirs に渡す値の置き場ごとの追加の試験）は、
        約束の配布物と依存が入り、 呼び出し側の根で、 正本の checkout の根の道（MIRUMEAI_DOT_GITHUB。 #795）を受けることを照らす。"""
        test = f'''\
            import os
            import unittest
            from pathlib import Path


            class InstalledTest(unittest.TestCase):
                def test_the_contracts_and_the_dependency_are_installed(self):
                    import example_dep, example_engine_contract, example_gdm_contract  # noqa: F401
                    house = Path(os.environ["{R.CONTRACT_ENV}"])
                    self.assertEqual(house.name, "{R.CONTRACT_DIR}")
                    self.assertTrue(house.parent.name.startswith("job-"))
                    self.assertNotIn("{self.MARK}", str(house))
                    with self.assertRaises(ImportError):
                        import example_engine_body  # noqa: F401

                def test_it_runs_in_the_callers_root_with_the_canonical(self):
                    dot = Path(os.environ["{DOT_ENV}"]).resolve()
                    self.assertEqual(dot.name, "validators")
                    self.assertTrue((dot / "{R.CONTRACT_WORKFLOW}").is_file())
                    here = Path.cwd().resolve()
                    self.assertEqual(here.name, "target")
                    self.assertEqual(here.parent, dot.parent)
                    self.assertTrue((here / "versions.yaml").is_file())
            '''
        files = {"versions.yaml": versions, "tests/product/test_installed.py": test}
        extra = ""
        if extra_dirs is not None:
            extra = f"\n                  {EXTRA_INPUT}: {json.dumps(extra_dirs)}"
            for i, d in enumerate(extra_dirs.split()):
                files[f"{d}/test_extra_{i}.py"] = test
        return _repo(self.root, self.wf(f"""\
            on: pull_request
            jobs:
              checks:
                uses: MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main
                with:
                  {R.CONTRACT_INPUT}: {'true' if on else 'false'}
                  product-python-version: "{PYVER}"{extra}
            """), files, name=name)

    def hidden(self, p) -> None:
        """束の置き場の道を、 出力・段ごとの記録・summary.json に出していない。"""
        self.assertNotIn(self.MARK, p.stdout + p.stderr)
        for f in (self.work / "logs").rglob("*"):
            if f.is_file():
                self.assertNotIn(self.MARK, f.read_text(encoding="utf-8", errors="replace"), f.name)

    def test_the_checked_house_is_given_only_to_the_product_job(self):
        chosen = _bundles(self.house)
        p = self.run_it(self.caller(_versions_text(chosen)), "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"00 ok\s+約束の配布物と依存を照らして job の置き場に写す")
        e, g = chosen["gdm_inspection_engine"][2][:12], chosen["gdm_inspection"][2][:12]
        note = f"約束の配布物 GDM-inspection-engine v0.26.0 SHA256SUMS {e}／GDM-inspection v0.26.0 SHA256SUMS {g}"
        record = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1, p.stdout)
        self.assertIn(f"・umask 022・{note}・workflow 1・", record[0])
        self.assertIn("・試験 2 件・", record[0])
        self.assertIn("束の置き場: --wheelhouse で渡した物。 道は出しません", p.stdout)
        summary = json.loads((self.work / "logs" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual([c["tag"] for c in summary["contract"]], ["v0.26.0", "v0.26.0"])
        # 追加の試験の置き場を渡さない（既定の空の）呼び出し側では、 追加の試験の段は流れない（#795）
        self.assertRegex(p.stdout, r"06 ok\s+製品のパッケージの試験")
        self.assertRegex(p.stdout, r"07 skipped\s+案件の追加の試験")
        self.hidden(p)

    def test_the_extra_dirs_run_in_the_same_place_as_the_product_tests(self):
        """入力 product-extra-test-dirs で名指しした置き場の試験は、 製品の試験の後に、 同じ環境（約束の配布物と依存・呼び出し側の
        根・正本の checkout の根の道）で流れ、 試験の数に入る（#795）。"""
        chosen = _bundles(self.house)
        p = self.run_it(self.caller(_versions_text(chosen), extra_dirs="dev/tests tools/checks"),
                        "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"06 ok\s+製品のパッケージの試験")
        self.assertRegex(p.stdout, r"07 ok\s+案件の追加の試験")
        record = [ln for ln in p.stdout.splitlines() if ln.startswith(R.RECORD_PASS)]
        self.assertEqual(len(record), 1, p.stdout)
        self.assertIn("・試験 6 件・", record[0])
        self.hidden(p)

    def test_a_refused_extra_dir_is_never_a_pass(self):
        """断る置き場を名指ししたときは、 段が落ち、 PASS にならない（#795）。"""
        chosen = _bundles(self.house)
        p = self.run_it(self.caller(_versions_text(chosen), extra_dirs="dev/../tests"),
                        "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"07 failed\s+案件の追加の試験")
        self.assertNotIn(R.RECORD_PASS, p.stdout)

    def test_a_house_that_cannot_be_checked_is_never_a_pass(self):
        chosen = _bundles(self.house)
        eng = chosen["gdm_inspection_engine"]
        chosen["gdm_inspection_engine"] = (eng[0], eng[1], "f" * 64)
        p = self.run_it(self.caller(_versions_text(chosen)), "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"00 failed\s+約束の配布物と依存を照らして job の置き場に写す")
        self.assertIn("照らせないので入れません: GDM-inspection-engine v0.26.0 の束の SHA256SUMS の sha256", p.stdout)
        self.assertRegex(p.stdout, r"04 skipped\s+約束の配布物と依存を入れる")
        self.assertNotIn(R.RECORD_PASS, p.stdout)
        self.hidden(p)

    def test_a_version_without_the_contract_or_without_a_place_fails(self):
        """約束の配布物の無い版（v0.24.0 まで）を選んで製品の job を有効にした・束の置き場が無いときは落ちる（飛ばして通さない）。"""
        old = _bundles(self.house, tag="v0.24.0")
        p = self.run_it(self.caller(_versions_text(old)), "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("約束の配布物の在る版（v0.25.0 から）がありません", p.stdout)
        chosen = _bundles(self.house)
        p = self.run_it(self.caller(_versions_text(chosen), name="target2"), canonical=self.canonical())
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("束の置き場: 無し（製品の job は落ちます）", p.stdout)
        self.assertIn("Product Release の束の置き場がありません", p.stdout)

    def test_pip_check_stops_a_missing_dependency(self):
        """入れた約束の配布物が、 lock に無い依存を求めるときは pip check で落ちる。"""
        chosen = _bundles(self.house, requires=("missing-example-dep",))
        p = self.run_it(self.caller(_versions_text(chosen)), "--wheelhouse", str(self.house), canonical=self.canonical())
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"04 ok\s+約束の配布物と依存を入れる")
        self.assertRegex(p.stdout, r"05 failed\s+入れた物の依存が揃っているか")

    def test_a_caller_that_does_not_turn_it_on_is_unchanged(self):
        """製品の job を有効にしない呼び出し側は、 束の置き場が無くても今までどおり（何も照らさず、 何も渡さず、 何も出さない）。"""
        p = self.run_it(self.caller(_versions_text({}), on=False), canonical=self.canonical())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("約束の配布物", p.stdout)
        self.assertIn(f"checks/{R.CONTRACT_JOB}: 条件で流さない", p.stdout)

    def test_a_wheelhouse_that_is_not_a_dir_stops_without_the_path(self):
        p = self.run_it(self.caller(_versions_text({})), "--wheelhouse", str(self.root / self.MARK / "none"),
                        canonical=self.canonical())
        self.assertRefused(p, "--wheelhouse に渡した置き場が dir ではありません")
        self.assertNotIn(self.MARK, p.stdout + p.stderr)


class SharedPlaceTest(unittest.TestCase):
    """機械の全部の利用者が分け合う置き場（`MIRUME_SHARED_DIR`。 #726。 MirumeAI/development-docs#1449 の決定 E-3-a）。

    置き場は試験ごとの一時の置き場で、 本物の置き場に触れない。 本物の別の利用者は使わず、 この利用者の番号の見え方
    （`R._uid`）と、 錠の記録の利用者の番号を差し替えて、 ほかの利用者の物を照らす（ファイルの持ち主は、 この利用者のまま）。
    PyYAML が無くても流れる（同じ process で錠の部品を呼ぶ）。"""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(os.path.realpath(td.name))
        self.shared = self.root / "shared"
        self.shared.mkdir()
        os.chmod(self.shared, 0o2770)
        if not self.shared.stat().st_mode & stat.S_ISGID:
            self.skipTest("この file system では dir に setgid を置けない")
        self.lock_dir = self.root / "lock"
        patcher = mock.patch.dict(os.environ, {LOCK_ENV: str(self.lock_dir), R.SHARED_ENV: str(self.shared),
                                               R.SLOTS_ENV: "2", R.WAIT_REPORT_ENV: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        old = os.umask(0o022)           # 作る物の権限が umask によらないこと（道具が決める）
        self.addCleanup(os.umask, old)
        self.state: dict = {"locks": []}
        self.addCleanup(R._release_lock, self.state)
        self.fds: list = []
        self.addCleanup(lambda: [os.close(fd) for fd in self.fds])
        self.info = {"repository": "ExampleOrg/customer-alpha-part", "head": "a" * 40, "pid": os.getpid(),
                     "started": "2026-12-28 10:00:00"}
        self.other = os.geteuid() + 1  # 記録に書く、 ほかの利用者の番号

    @property
    def pool(self) -> Path:
        return self.shared / R.SLOT_DIR

    def place(self, name: str, mode: int = 0o660) -> Path:
        """錠の dir に、 名前 name のファイルを mode で置く（錠の dir は道具に作らせる）。"""
        R._pool_dir_fd(self.state)
        path = self.pool / name
        fd = os.open(path, os.O_RDWR | os.O_CREAT, mode)
        os.fchmod(fd, mode)
        os.close(fd)
        return path

    def other_holds(self, name: str, record: dict | None = None) -> int:
        """ほかの利用者の検査として、 錠 name の flock を持ち、 記録を書く（閉じれば外れる）。"""
        path = self.pool / name if (self.pool / name).exists() else self.place(name)
        fd = os.open(path, os.O_RDWR)
        self.fds.append(fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rec = record if record is not None else {"uid": self.other, "pid": 4242, "started": "2026-12-28 09:00:00"}
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps(rec).encode("utf-8"), 0)
        return fd

    def test_the_locks_are_shared_and_hold_no_names(self):
        """順番・番号札・枠の錠は分け合う置き場の下の 3770 の dir に、 群が読み書きの 660 で置き、 記録に Repository・head
        を書かない。 同じ Repository のロックは、 今までどおり利用者ごとの置き場に置く。"""
        self.assertTrue(R._take_queue(self.state, self.info, wait=False))
        self.assertEqual(R._take_slots(self.state, self.info, 2, wait=False), (2, 2, 0))
        st = self.pool.stat()
        self.assertEqual(stat.S_IMODE(st.st_mode), R.SHARED_POOL_MODE)
        self.assertEqual(st.st_gid, self.shared.stat().st_gid)
        names = sorted(os.listdir(self.pool))
        self.assertEqual(names, sorted([R.QUEUE_NAME, f"{R.SLOT_PREFIX}0.lock", f"{R.SLOT_PREFIX}1.lock"]),
                         "番号札を残した・ほかの物を置いた")
        for name in names:
            text = (self.pool / name).read_text(encoding="utf-8")
            self.assertEqual(stat.S_IMODE((self.pool / name).stat().st_mode), R.SHARED_FILE_MODE, name)
            self.assertEqual(set(json.loads(text)), {"uid", "pid", "started"}, name)
            self.assertNotIn("alpha", text)
            self.assertNotIn("a" * 40, text)
        self.assertFalse(self.lock_dir.exists(), "順番と枠の錠を、 利用者ごとの置き場に置いた")
        repo = R._repo_lock_path("ExampleOrg/customer-alpha-part")
        self.assertEqual(repo.parent, self.lock_dir / R.SLOT_DIR)
        self.assertTrue(R._take_lock(self.state, self.info, False, repo, same_repo=True))
        self.assertEqual(stat.S_IMODE(repo.parent.stat().st_mode), 0o700)
        self.assertIn("alpha", repo.read_text(encoding="utf-8"), "利用者ごとの置き場の記録は今までどおり")
        self.assertEqual(R._share_label(), "この機械の全部の利用者の検査で分け合う枠")
        R._release_lock(self.state)
        self.assertEqual((self.pool / f"{R.SLOT_PREFIX}0.lock").read_bytes(), b"", "外したら持ち主の記録を消す")

    def test_without_the_env_the_place_is_per_user(self):
        """置き場を渡さなければ、 今までどおり利用者ごとの置き場（利用者が 1 人の機械・GitHub Actions）。"""
        os.environ.pop(R.SHARED_ENV)
        self.assertEqual(R._pool_dir_path(), R._slot_dir_path())
        self.assertTrue(R._take_queue(self.state, self.info, wait=False))
        self.assertEqual(R._take_slots(self.state, self.info, 1, wait=False), (1, 2, 0))
        slot = self.lock_dir / R.SLOT_DIR / f"{R.SLOT_PREFIX}0.lock"
        self.assertEqual(json.loads(slot.read_text(encoding="utf-8"))["repository"], self.info["repository"])
        self.assertFalse(self.pool.exists())
        self.assertEqual((R._share_label(), R._users_note(self.state)), ("同じ利用者の検査で分け合う枠", ""))

    def refused(self, raw: str, word: str) -> None:
        state: dict = {"locks": []}
        with mock.patch.dict(os.environ, {R.SHARED_ENV: raw}):
            with self.assertRaises(OSError) as cm:
                R._pool_dir_fd(state)
            R._release_lock(state)
        self.assertIn(word, str(cm.exception))
        self.assertNotIn(str(self.root), str(cm.exception), "道を出した")
        self.assertNotIn("pool_fd", state)

    def test_the_shape_of_the_shared_place_is_checked(self):
        """分け合う形でない置き場は、 利用者ごとに戻さずに断り、 何も作らず、 権限を変えない。"""
        for mode, word in ((0o2777, "others が書けます"), (0o0770, "setgid"), (0o2750, "群が書けて")):
            with self.subTest(mode=oct(mode)):
                os.chmod(self.shared, mode)
                self.refused(str(self.shared), word)
                self.assertEqual(stat.S_IMODE(self.shared.stat().st_mode), mode, "権限を変えた")
                self.assertFalse(self.pool.exists(), "断る置き場に錠の dir を作った")
        os.chmod(self.shared, 0o2770)
        link = self.root / "link"
        link.symlink_to(self.shared)
        self.refused(str(link), "リンク")
        self.refused("shared", "絶対の道")
        self.refused(str(self.root / "none"), "ありません")
        up = self.root / "open"
        up.mkdir()
        (up / "shared").mkdir()
        os.chmod(up / "shared", 0o2770)
        os.chmod(up, 0o777)
        self.refused(str(up / "shared"), "上の dir に others が書けます")
        self.assertFalse((up / "shared" / R.SLOT_DIR).exists())
        os.chmod(up, 0o1777)                    # sticky なら、 ほかの人は置き場の名前を替えられない
        with mock.patch.dict(os.environ, {R.SHARED_ENV: str(up / "shared")}):
            R._pool_dir_fd(self.state)
            R._release_lock(self.state)
        self.assertTrue((up / "shared" / R.SLOT_DIR).is_dir())
        os.chmod(up, 0o700)
        with mock.patch.object(R, "_uid", return_value=self.other):
            self.refused(str(self.shared), "持ち主が、 root でもこの利用者でもありません")
        with mock.patch.object(R.os, "getgroups", return_value=[]), \
                mock.patch.object(R.os, "getegid", return_value=self.shared.stat().st_gid + 1):
            self.refused(str(self.shared), "群に、 この利用者が入っていません")
        self.assertFalse(self.pool.exists())
        os.chmod(self.shared, 0o3770)           # 置き場の sticky（3775 など）は使う
        R._pool_dir_fd(self.state)
        self.assertEqual(stat.S_IMODE(self.pool.stat().st_mode), R.SHARED_POOL_MODE)
        R._release_lock(self.state)

    def test_the_shape_of_the_lock_dir_is_checked(self):
        """置き場の下の錠の dir も照らす（symlink・others が書ける・群が読み書きできない物は使わず、 既にある物の権限は
        変えない）。"""
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        os.chmod(elsewhere, 0o3770)
        self.pool.symlink_to(elsewhere)
        self.refused(str(self.shared), "を開けません")
        self.assertEqual(os.listdir(elsewhere), [], "リンクの先に錠を作った")
        self.pool.unlink()
        self.pool.mkdir()
        for mode, word in ((0o3777, "others が書けます"), (0o2700, "群が読み書きできる setgid")):
            with self.subTest(mode=oct(mode)), mock.patch.object(R, "SHARED_SETTLE", 0.2):
                os.chmod(self.pool, mode)
                self.refused(str(self.shared), word)
                self.assertEqual(stat.S_IMODE(self.pool.stat().st_mode), mode, "既にある錠の dir の権限を変えた")
        os.chmod(self.pool, 0o2770)             # sticky の無い錠の dir も使う
        R._pool_dir_fd(self.state)

    def test_other_users_are_shown_only_by_count(self):
        """ほかの利用者の検査は、 名前・道・中身・process の番号を出さず、 使っている枠の数だけを出す。"""
        self.other_holds(f"{R.SLOT_PREFIX}0.lock")
        self.assertEqual(R._take_slots(self.state, self.info, 2, wait=False), (1, 2, 1))
        self.assertEqual(self.state["other_users"], 1)
        self.assertEqual(R._users_note(self.state), "〔うちほかの利用者の検査 1〕")
        R._release_lock(self.state)
        self.other_holds(f"{R.SLOT_PREFIX}1.lock")
        state: dict = {"locks": [], "wait_report": 1}
        err = io.StringIO()
        try:
            with mock.patch.object(sys, "stderr", err):
                self.assertIsNone(R._take_slots(state, self.info, 1, wait=False))
        finally:
            R._release_lock(state)
        text = err.getvalue()
        self.assertIn("流せません: この機械の別の検査が流れています（ほかの利用者の検査が使っている枠 2）。 --no-wait", text)
        for word in ("4242", "09:00:00", "alpha", str(self.root)):
            self.assertNotIn(word, text)
        fd = os.open(self.pool / f"{R.SLOT_PREFIX}0.lock", os.O_RDONLY)
        self.fds.append(fd)
        self.assertEqual(R._holder(fd, "ExampleOrg/tool-a"), R.OTHER_USERS)
        # 同じ利用者の記録は、 始めた時刻と process の番号まで出す（同じコンテナの process）
        mine = self.place("mine.lock")
        mine.write_text(json.dumps({"uid": os.geteuid(), "pid": 777, "started": "2026-12-28 11:00:00"}))
        fd = os.open(mine, os.O_RDONLY)
        self.fds.append(fd)
        self.assertEqual(R._holder(fd, "ExampleOrg/tool-a"), "この利用者の別の検査か手元の試験・2026-12-28 11:00:00 に始めた・process 777")
        # 読めない形の利用者の番号は、 ほかの利用者の物として扱う（中身を出さない）
        for uid in ("0", True, None, [os.geteuid()]):
            mine.write_text(json.dumps({"uid": uid, "pid": 777, "started": "2026-12-28 11:00:00"}))
            self.assertEqual(R._holder(fd, "ExampleOrg/tool-a"), R.OTHER_USERS, uid)

    def test_the_life_of_a_lock_of_another_user_is_read_only_from_flock(self):
        """ほかの利用者の錠の生死は flock だけで読み、 記録と番号札の名前の process の番号を読まない（その process は別の
        コンテナの番号の並びにあり、 `kill -0` は生きていても EPERM になる）。 どの錠にも合図を送らず、 ほかの利用者の生きた
        錠を外さず、 記録を書き換えない。"""
        here_pid = f"{R.TICKET_PREFIX}{'0' * 20}-{os.getpid()}.lock"         # process は生きている・flock は無い
        gone_pid = f"{R.TICKET_PREFIX}{'0' * 19}1-{2 ** 22 + 7}.lock"        # process は無い・flock を持つ
        self.place(here_pid)
        self.place(gone_pid)
        self.place(f"{R.SLOT_PREFIX}1.lock")
        self.other_holds(gone_pid)
        busy = self.other_holds(f"{R.SLOT_PREFIX}0.lock", {"uid": self.other, "pid": os.getpid(), "started": "x"})
        before = os.pread(busy, 4096, 0)
        eperm = PermissionError(1, "Operation not permitted")
        with mock.patch.object(R, "_uid", return_value=self.other + 1), \
                mock.patch("os.kill", side_effect=eperm) as kill, mock.patch("os.killpg", side_effect=eperm) as killpg:
            self.assertIs(R._ticket_alive(self.state, here_pid), False)
            self.assertFalse((self.pool / here_pid).exists(), "持ち主のいない札を消さなかった")
            self.assertIs(R._ticket_alive(self.state, gone_pid), True)
            self.assertTrue((self.pool / gone_pid).exists(), "生きている札を消した")
            self.assertEqual(R._grab_free_slots(self.state, self.info, 0), (0, 1))
            R._release_lock(self.state)
        kill.assert_not_called()
        killpg.assert_not_called()
        self.assertEqual(os.pread(busy, 4096, 0), before, "ほかの利用者の記録を書き換えた")
        probe = os.open(self.pool / f"{R.SLOT_PREFIX}0.lock", os.O_RDONLY)
        self.fds.append(probe)
        with self.assertRaises(BlockingIOError):    # ほかの利用者の錠は持たれたまま
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_the_order_is_kept_across_users(self):
        """ほかの利用者の生きている番号札（先に来た物）も数え、 その後に順番を取る。 持ち主がいなくなれば消して進む。"""
        older = f"{R.TICKET_PREFIX}{'0' * 20}-1.lock"
        self.place(older)
        fd = self.other_holds(older)
        mine = f"{R.TICKET_PREFIX}{'9' * 20}-2.lock"
        with mock.patch.object(R, "_uid", return_value=self.other):
            self.assertFalse(R._is_first(self.state, mine), "ほかの利用者の先に来た検査を追い越した")
            self.assertTrue(R._someone_waiting(self.state))
            self.fds.remove(fd)
            os.close(fd)
            self.assertTrue(R._is_first(self.state, mine))
        self.assertFalse((self.pool / older).exists())

    def test_a_lock_file_of_another_user_keeps_its_mode(self):
        """ほかの利用者の錠のファイルの権限は変えず、 群で読み書きできない物は使わない。 この利用者の物は 660 にする。
        symlink・hard link の錠のファイルは使わず、 先のファイルを切り詰めない。"""
        slot = self.place(f"{R.SLOT_PREFIX}0.lock", 0o640)
        with mock.patch.object(R, "_uid", return_value=self.other), mock.patch.object(R, "SHARED_SETTLE", 0.2):
            with self.assertRaises(OSError) as cm:
                R._open_lock(self.state, R._slot_path(0))
        self.assertIn("群で読み書きできて others が書けない形ではありません", str(cm.exception))
        self.assertEqual(stat.S_IMODE(slot.stat().st_mode), 0o640, "ほかの利用者の錠のファイルの権限を変えた")
        R._open_lock(self.state, R._slot_path(0))
        self.assertEqual(stat.S_IMODE(slot.stat().st_mode), R.SHARED_FILE_MODE)
        R._release_lock(self.state)
        victim = self.root / "victim"
        victim.write_text("大事な中身")
        slot.unlink()
        os.link(victim, slot)
        with self.assertRaises(OSError):
            R._open_lock(self.state, R._slot_path(0))
        slot.unlink()
        slot.symlink_to(victim)
        with self.assertRaises(OSError):
            R._open_lock(self.state, R._slot_path(0))
        self.assertEqual(victim.read_text(), "大事な中身")


if __name__ == "__main__":
    unittest.main()
