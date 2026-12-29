"""試しの束の往復の試験（MirumeAI/.github#470）: 試しの束を作る道具（make_try_bundle.py）で作り物の Core の木から作った束を、
開発の venv の道具（dev/make_venvs.py）の `--try` が、 錨（SHA256SUMS の sha256）で照らして案件のフォルダに写し、 祖先の
Product Release の束と組んで入れる。 束の形の取り決め（try.json・SHA256SUMS・撮像側の lock の写し）が、 作る側と受ける側で
食い違わないことを照らす。

作る側は test_make_try_bundle.py の Base（作り物の Core の木・注釈つきのタグ・組み立ての替え）を使う。 受ける側は、 作り物の
案件のフォルダ（版の選択・製品のパッケージの宣言・祖先の束をまねた物）と、 dev/test_make_venvs.py の命令の偽物（pip を流さない）を
使う。 この試験はこの Repository の検査だけが流す（scripts/platform/ は正本の検査が読まない物。 dev/ の試験はこの置き場を
読まない）。
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import make_try_bundle as mtb
import test_make_try_bundle as tmtb

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


#: 受ける側の試験（命令の偽物と、 偽の配布物の束を作る物を借りる）と、 その試験が読んだ開発の venv の道具
TMV = _load("test_make_venvs_for_round_trip", ROOT / "dev" / "test_make_venvs.py")
MV = TMV.MV
PDM_COMMIT = "b" * 40
PDM_WHEEL = "mirumeai_gdm_inspection-0.1.0-cp312-cp312-linux_x86_64.whl"


def git(cwd: Path, *args: str) -> str:
    return tmtb.g(cwd, *args)


class RoundTrip(tmtb.Base):
    """作った束を、 開発の venv の道具が受けて入れる。"""

    def setUp(self):
        super().setUp()
        self.case = self.base / "case"
        self.repo = self.case / "repo"
        self.repo.mkdir(parents=True)
        # 試しの置き場（#571）: 案件のフォルダの代わりの一時のフォルダを、 置き場の直下の 1 つとして扱う
        p = mock.patch.object(MV, "TRY_ROOT", self.base)
        p.start()
        self.addCleanup(p.stop)
        self.cores = {}
        self.addCleanup(lambda: TMV.writable(self.base))

    # ---- 作り物の案件のフォルダ
    def pdm_release(self, wheel: str = PDM_WHEEL) -> "tuple[Path, str]":
        """判定側の Product Release の束をまねた物（v0.1.0。 本体の wheel は wheel。 SHA256SUMS つき）と、 その SHA256SUMS の
        sha256。"""
        rel = self.case / "wheelhouse" / "gdm-inspection" / "v0.1.0"
        (rel / "wheelhouse").mkdir(parents=True)
        (rel / "wheelhouse" / wheel).write_bytes(b"pdm")
        (rel / "release.json").write_text(json.dumps({"tag": "v0.1.0", "commit": PDM_COMMIT, "version": "0.1.0"}),
                                          encoding="utf-8")
        return rel, TMV.write_sums(rel)

    def engine_release(self, pdm_sums: str, python: str = "3.12.9") -> "tuple[Path, str]":
        """撮像側の Product Release の束をまねた物（v0.1.0。 release.json の commit は後で書く。 build.python は python）と、 その
        SHA256SUMS の sha256。"""
        rel = TMV.ia_bundle(self.case / "wheelhouse" / "gdm-inspection-engine" / "v0.1.0", "0" * 40, tag="v0.1.0",
                            version="0.1.0", python=python)
        return rel, MV.check_sums(rel)

    def set_release(self, rel: Path, commit: str, pdm_sums: "str | None" = None) -> None:
        data = json.loads((rel / "release.json").read_text(encoding="utf-8"))
        data["commit"] = commit
        if pdm_sums:
            data["pdm"] = {"version": "0.1.0", "tag": "v0.1.0", "sha256sums_sha256": pdm_sums}
        (rel / "release.json").write_text(json.dumps(data), encoding="utf-8")

    def product(self, engine: str, pdm: str, dev: "dict[str, str]", engine_sums: str) -> None:
        (self.repo / "pyproject.toml").write_text(TMV.PLAIN_PYPROJECT, encoding="utf-8")
        (self.repo / "src" / "plain_case").mkdir(parents=True)
        (self.repo / "src" / "plain_case" / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        (self.repo / "versions.yaml").write_text(
            "schema_version: 3\n"
            f"gdm_inspection_engine:\n  repository: MirumeAI/GDM-inspection-engine\n  tag: v0.1.0\n  commit: {engine}\n"
            f"  sha256sums_sha256: {engine_sums}\n"
            f"gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n  tag: v0.1.0\n  commit: {pdm}\n", encoding="utf-8")
        (self.repo / "versions.dev.yaml").write_text(
            "schema_version: 1\n" + "".join(f"{k}: {v}\n" for k, v in dev.items()), encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, capture_output=True, env=tmtb.ENV)

    def fake_python(self, version: str = "3 12 9") -> str:
        py = self.base / "python-venvs"
        py.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
        py.chmod(0o755)
        return str(py)

    def make_bundle(self, tree: Path, commit: str) -> "tuple[str, str]":
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        lines = dict(line.split("=", 1) for line in stdout.splitlines())
        self.assertEqual(lines["commit"], commit)
        return lines["try_bundle"], lines["sha256sums_sha256"]

    def venvs(self, *args: str, python: str = "3 12 9") -> "tuple[int, str, str, list]":
        made = []

        def make(log):
            r = TMV.FakeTryRun(log, repo=self.repo, cores=self.cores)
            made.append(r)
            return r
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = MV.main(["--python", self.fake_python(python), "--try", "--try-from", str(self.out), *args], repo=self.repo,
                         make_runner=make)
        return rc, o.getvalue(), e.getvalue(), [c for r in made for c in r.calls]

    def check_placed(self, name: str) -> Path:
        placed = self.case / "wheelhouse" / "try" / name
        made = self.out / name
        files = sorted(p.relative_to(made).as_posix() for p in made.rglob("*") if p.is_file())
        self.assertEqual(sorted(p.relative_to(placed).as_posix() for p in placed.rglob("*") if p.is_file()), files)
        for rel in files:
            self.assertEqual((placed / rel).read_bytes(), (made / rel).read_bytes(), rel)
        return placed

    # ---- 試験
    def test_an_engine_bundle_is_placed_and_installed(self):
        pdm_rel, pdm_sums = self.pdm_release()
        lock = dict(tmtb.PDM_LOCK, commit=PDM_COMMIT, wheel=PDM_WHEEL, sha256sums_sha256=pdm_sums)
        eng_rel, eng_sums = self.engine_release(pdm_sums)
        tree, commit = self.core(mtb.ENGINE, extra={"gdm_inspection.lock.json": json.dumps({"schema_version": 1, "pdm": lock})},
                                 release={"sha256sums_sha256": eng_sums})
        self.set_release(eng_rel, self.c1, pdm_sums)
        name, anchor = self.make_bundle(tree, commit)
        self.product(self.c1, PDM_COMMIT, {"gdm_inspection_engine": commit}, eng_sums)
        rc, out, err, calls = self.venvs("--try-sums", f"gdm_inspection_engine={anchor}")
        self.assertEqual(rc, 0, out + err)
        placed = self.check_placed(name)
        record = json.loads((placed / "try.json").read_text(encoding="utf-8"))
        self.assertEqual((record["base"]["tag"], record["base"]["commit"], record["gdm_lock"]), ("v0.1.0", self.c1, lock))
        wheel = placed / "wheelhouse" / record["wheel"]
        for name_ in MV.VENVS:
            mark = json.loads((self.case / ".venvs" / "try" / name_ / MV.MARK).read_text(encoding="utf-8"))
            self.assertEqual((mark["complete"], mark["gdm_inspection_engine_try"], mark["gdm_inspection_engine_try_sums"],
                              mark["gdm_inspection_engine_try_version"]), (True, name, anchor, tmtb.VERSION))
            lockfile = self.case / ".venvs" / "try" / name_ / MV.TRY_LOCKS["gdm_inspection_engine"]
            self.assertEqual(lockfile.read_text(encoding="utf-8"),
                             f"{wheel.as_uri()} --hash=sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}\n")
        self.assertIn(str(lockfile), [c[-1] for c in calls])
        rc, out, err, calls = self.venvs("--try-sums", f"gdm_inspection_engine={'0' * 64}", "--check")
        self.assertEqual(rc, 1, out + err)                                    # 違う錨では、 置いた束も受けない
        self.assertIn("--try-sums の gdm_inspection_engine の値", err)

    def test_an_engine_bundle_with_the_contract_is_placed_and_installed(self):
        """約束の配布物を載せた撮像側の束（#692）: 作る側が写した置き場と gdm_contract を、 受ける側が照らして置き、 2 つの venv に
        置いた束の置き場から一覧の hash で入れる。"""
        pdm_rel, pdm_sums = self.pdm_release()
        lock = dict(tmtb.PDM_LOCK, commit=PDM_COMMIT, wheel=PDM_WHEEL, sha256sums_sha256=pdm_sums)
        eng_rel, eng_sums = self.engine_release(pdm_sums)
        tree, commit = self.core(mtb.ENGINE, extra={"gdm_inspection.lock.json": json.dumps({"schema_version": 1, "pdm": lock})},
                                 release={"sha256sums_sha256": eng_sums}, try_files=tmtb.contract_files())
        self.set_release(eng_rel, self.c1, pdm_sums)
        name, anchor = self.make_bundle(tree, commit)
        self.product(self.c1, PDM_COMMIT, {"gdm_inspection_engine": commit}, eng_sums)
        rc, out, err, calls = self.venvs("--try-sums", f"gdm_inspection_engine={anchor}")
        self.assertEqual(rc, 0, out + err)
        placed = self.check_placed(name)
        record = json.loads((placed / "try.json").read_text(encoding="utf-8"))
        self.assertEqual(record["schema_version"], MV.TRY_CONTRACT_SCHEMA)
        sha = hashlib.sha256(tmtb.CONTRACT_WHEEL).hexdigest()
        for name_ in MV.VENVS:
            venv = self.case / ".venvs" / "try" / name_
            lockfile = venv / MV.GDM_CONTRACT_LOCK
            self.assertEqual(lockfile.read_text(encoding="utf-8"), f"{MV.GDM_CONTRACT_DIST}==0.1.0 --hash=sha256:{sha}\n")
            mine = [c for c in calls if c[0] == str(venv / "bin" / "python") and c[-1] == str(lockfile)]
            self.assertEqual(len(mine), 1)
            self.assertEqual(mine[0][mine[0].index("--find-links") + 1], str(placed / MV.GDM_CONTRACT_HOUSE))

    def test_a_gdm_bundle_is_placed_and_installed(self):
        pdm_rel, pdm_sums = self.pdm_release()
        tree, commit = self.core(mtb.GDM, release={"sha256sums_sha256": pdm_sums})
        self.set_release(pdm_rel, self.c1)
        pdm_sums = TMV.write_sums(pdm_rel)                                    # release.json は SHA256SUMS に載らない
        eng_rel, eng_sums = self.engine_release(pdm_sums)
        self.set_release(eng_rel, "e" * 40, pdm_sums)
        name, anchor = self.make_bundle(tree, commit)
        self.product("e" * 40, self.c1, {"gdm_inspection": commit}, eng_sums)
        rc, out, err, calls = self.venvs("--try-sums", f"gdm_inspection={anchor}", "--only", "ai")
        self.assertEqual(rc, 0, out + err)
        placed = self.check_placed(name)
        record = json.loads((placed / "try.json").read_text(encoding="utf-8"))
        self.assertNotIn("gdm_lock", record)
        ai = [c for c in calls if c[0].endswith("/try/ai/bin/python") and "install" in c]
        self.assertEqual(ai[0][-1], "mirumeai-gdm-inspection[web]==0.1.0")
        self.assertTrue(ai[1][-1].endswith(MV.TRY_LOCKS["gdm_inspection"]))
        mark = json.loads((self.case / ".venvs" / "try" / "ai" / MV.MARK).read_text(encoding="utf-8"))
        self.assertEqual((mark["gdm_inspection_try"], mark["gdm_inspection_try_version"], mark["gdm_inspection_release"]),
                         (name, tmtb.VERSION, "v0.1.0"))

    def test_a_gdm_bundle_with_deps_is_placed_and_installed(self):
        """依存を載せた判定側の束（#642。 3.12 の lock の commit と 3.10 の祖先の Release）: 作る側が載せた lock の写しと deps/ を、
        受ける側が照らして置き、 判定の venv を 3.12 で、 依存を束の deps/ から lock の hash で入れる（祖先の束から入れない）。
        この仕組みは受ける版が 2 つある間だけ働くので、 2 つの道具の受ける版を前の移りの 2 つ（3.10・3.12）に替えて試す（段 6
        〔#765〕の後の受ける版は 3.12 だけ。 次の版の移りに残す仕組み）。"""
        for tool in (mtb, MV):
            p = mock.patch.object(tool, "PYTHONS", ((3, 10), (3, 12)))
            p.start()
            self.addCleanup(p.stop)
        wheel_310 = "mirumeai_gdm_inspection-0.1.0-cp310-cp310-linux_x86_64.whl"
        pdm_rel, pdm_sums = self.pdm_release(wheel_310)
        tree, commit = self.core(mtb.GDM, release={"sha256sums_sha256": pdm_sums, "wheel": wheel_310,
                                                   "build": {"python": "3.10.22"}},
                                 try_files={"requirements-lock.txt": tmtb.lock_text(tmtb.DEPS_312)})
        self.set_release(pdm_rel, self.c1)
        pdm_sums = TMV.write_sums(pdm_rel)
        eng_rel, eng_sums = self.engine_release(pdm_sums, python="3.12.20")
        self.set_release(eng_rel, "e" * 40, pdm_sums)
        self.py_answer, self.gdm_tags = "3.12.9", "cp312-cp312-linux_x86_64"
        name, anchor = self.make_bundle(tree, commit)
        self.product("e" * 40, self.c1, {"gdm_inspection": commit}, eng_sums)
        rc, out, err, calls = self.venvs("--try-sums", f"gdm_inspection={anchor}", "--only", "ai", python="3 12 9")
        self.assertEqual(rc, 0, out + err)
        placed = self.check_placed(name)
        record = json.loads((placed / "try.json").read_text(encoding="utf-8"))
        self.assertEqual((record["schema_version"], record["deps"]["python"]), (2, "3.12"))
        ai = [c for c in calls if c[0].endswith("/try/ai/bin/python") and "install" in c]
        self.assertEqual(ai[0][ai[0].index("--find-links") + 1], str(placed / "deps"))
        self.assertEqual(sorted(Path(ai[0][-1]).read_text(encoding="utf-8").splitlines()),
                         sorted(f"{n}=={v} --hash=sha256:{d}"
                                for _, n, v, d in mtb.read_deps_lock((placed / "requirements-lock.txt").read_bytes(), "lock")))
        self.assertTrue(ai[1][-1].endswith(MV.TRY_LOCKS["gdm_inspection"]))
        self.assertFalse([a for c in ai for a in c if a.startswith("mirumeai-gdm-inspection[web]")])
        mark = json.loads((self.case / ".venvs" / "try" / "ai" / MV.MARK).read_text(encoding="utf-8"))
        self.assertEqual((mark["python"], mark["gdm_inspection_try"]), ("3.12.9", name))


class TheTwoToolsReadTheLockAlike(unittest.TestCase):
    """依存の lock の読み方（#642）: 試しの束を作る道具と開発の venv の道具が、 同じ lock に同じ答え（組の並びか、 断るか）を出し、
    lock の行の形・abi の札の読み方・名前の正規化・束の中の名前と形の版が同じ。"""

    GOOD = tmtb.lock_text(tmtb.DEPS_312)

    def answers(self, data: bytes):
        out = []
        for read, error in ((mtb.read_deps_lock, mtb.Refuse), (MV.read_deps_lock, MV.Stop)):
            try:
                out.append(read(data, "lock"))
            except error:
                out.append("断る")
        return out

    def test_same_answers(self):
        torch = "torch-2.10.0+cu128-cp312-cp312-manylinux_2_28_x86_64.whl"
        texts = [self.GOOD, self.GOOD.rstrip("\n"), self.GOOD.replace("\n\n", "\n"), self.GOOD + "\n",
                 tmtb.lock_text(tmtb.DEPS_312, head="--trusted-host example.invalid"),
                 tmtb.lock_text(tmtb.DEPS_312, head="--index-url http://example.invalid/simple"),
                 tmtb.lock_text(tmtb.DEPS_312, head="# note.whl"), tmtb.lock_text(tmtb.DEPS_312, head="-r other.txt"),
                 tmtb.lock_text(tmtb.DEPS_312, entry=lambda r: r[:2]),
                 tmtb.lock_text(tmtb.DEPS_312, entry=lambda r: [r[0], r[1].replace("==", "===", 1), r[2]]),
                 tmtb.lock_text(tmtb.DEPS_312, entry=lambda r: [r[0], r[1], r[2].upper()]),
                 tmtb.lock_text(tmtb.DEPS_312, entry=lambda r: [r[0], r[1].replace(" \\", ""), r[2]]),
                 self.GOOD.replace("torch==2.10.0+cu128", "torch==2.10.0"),
                 self.GOOD.replace(f"# {torch}", "# torch-2.10.0+cu128.whl"),
                 tmtb.lock_text({**tmtb.DEPS_312, "numpy-2.2.7-cp312-cp312-manylinux_2_17_x86_64.whl": b"n"}),
                 tmtb.lock_text({}), b"\xff".decode("latin-1")]
        answers = [self.answers(t.encode("utf-8") if t != "\xff" else b"\xff") for t in texts]
        for text, (made, read) in zip(texts, answers):
            with self.subTest(text=text[-120:]):
                self.assertEqual(made, read)
        self.assertEqual(answers[0][0], answers[1][0])                     # 最後の改行の有無は組を変えない
        self.assertEqual(len(answers[0][0]), len(tmtb.DEPS_312))
        self.assertEqual([a[0] == "断る" for a in answers],
                         [False] * 4 + [True] * 13)

    def test_same_rules(self):
        names = ("DEPS_WHEEL", "DEPS_PIN", "DEPS_HASH", "DEPS_INDEX", "abi_pythons", "normalize")
        self.assertEqual(TMV.top_defs(ROOT / "scripts" / "platform" / "make_try_bundle.py", names),
                         TMV.top_defs(ROOT / "dev" / "make_venvs.py", names))
        self.assertEqual((mtb.DEPS_LOCK, mtb.DEPS_DIR, mtb.DEPS_SCHEMA, mtb.SCHEMA),
                         (MV.TRY_DEPS_LOCK, MV.TRY_DEPS_DIR, MV.TRY_DEPS_SCHEMA, MV.TRY_SCHEMA))


class TheTwoToolsReadTheContractAlike(unittest.TestCase):
    """約束の配布物の一覧の読み方（#692）: 試しの束を作る道具と開発の venv の道具が、 同じ一覧に同じ答え（1 行か、 断るか）を出し、
    置き場・一覧の名前・形の版が同じ。"""

    def answers(self, data: bytes):
        out = []
        for read, error in ((mtb.contract_list, mtb.Refuse), (lambda d: MV.gdm_contract_list(d, "束"), MV.Stop)):
            try:
                out.append(read(data))
            except error:
                out.append("断る")
        return out

    def test_same_answers(self):
        good = tmtb.contract_files()[mtb.CONTRACT_LIST]
        line = good.splitlines()[1]
        texts = [good, good.rstrip("\n"), "\n" + good + "\n# 後の注釈\n", "  # 字下げの注釈\n" + line + "\n",
                 line + "\n" + line + "\n", "# 注釈だけ\n", line.replace("./", "", 1), line.replace("sha256:", "sha256:A", 1),
                 line.replace("0.1.0", "0.1", 1), line + " # 行末の注釈", line.replace("py3-none-any", "cp312-cp312-linux_x86_64"),
                 " " + line]
        answers = [self.answers(t.encode("utf-8")) for t in texts] + [self.answers(b"\xff")]
        for text, (made, read) in zip(texts + ["\xff"], answers):
            with self.subTest(text=text):
                self.assertEqual(made, read)
        self.assertEqual([a[0] == "断る" for a in answers], [False] * 4 + [True] * 9)

    def test_same_rules(self):
        self.assertEqual((mtb.CONTRACT_HOUSE, mtb.CONTRACT_LIST_NAME, mtb.CONTRACT_LIST, mtb.CONTRACT_LINE.pattern,
                          mtb.CONTRACT_SCHEMA),
                         (MV.GDM_CONTRACT_HOUSE, MV.GDM_CONTRACT_LIST_NAME, MV.GDM_CONTRACT_LIST, MV.GDM_CONTRACT_LINE.pattern,
                          MV.TRY_CONTRACT_SCHEMA))


if __name__ == "__main__":
    unittest.main()
