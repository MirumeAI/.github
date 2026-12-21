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
PDM_WHEEL = "mirumeai_gdm_inspection-0.1.0-cp310-cp310-linux_x86_64.whl"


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
    def pdm_release(self) -> "tuple[Path, str]":
        """判定側の Product Release の束をまねた物（v0.1.0。 SHA256SUMS つき）と、 その SHA256SUMS の sha256。"""
        rel = self.case / "wheelhouse" / "gdm-inspection" / "v0.1.0"
        (rel / "wheelhouse").mkdir(parents=True)
        (rel / "wheelhouse" / PDM_WHEEL).write_bytes(b"pdm")
        (rel / "release.json").write_text(json.dumps({"tag": "v0.1.0", "commit": PDM_COMMIT, "version": "0.1.0"}),
                                          encoding="utf-8")
        return rel, TMV.write_sums(rel)

    def engine_release(self, pdm_sums: str) -> "tuple[Path, str]":
        """撮像側の Product Release の束をまねた物（v0.1.0。 release.json の commit は後で書く）と、 その SHA256SUMS の sha256。"""
        rel = TMV.ia_bundle(self.case / "wheelhouse" / "gdm-inspection-engine" / "v0.1.0", "0" * 40, tag="v0.1.0",
                            version="0.1.0")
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

    def fake_python(self) -> str:
        py = self.base / "python3.10"
        py.write_text("#!/bin/sh\necho 3 10 20\n", encoding="utf-8")
        py.chmod(0o755)
        return str(py)

    def make_bundle(self, tree: Path, commit: str) -> "tuple[str, str]":
        code, stdout, stderr = self.run_tool(tree, commit)
        self.assertEqual(code, 0, stderr)
        lines = dict(line.split("=", 1) for line in stdout.splitlines())
        self.assertEqual(lines["commit"], commit)
        return lines["try_bundle"], lines["sha256sums_sha256"]

    def venvs(self, *args: str) -> "tuple[int, str, str, list]":
        made = []

        def make(log):
            r = TMV.FakeTryRun(log, repo=self.repo, cores=self.cores)
            made.append(r)
            return r
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = MV.main(["--python", self.fake_python(), "--try", "--try-from", str(self.out), *args], repo=self.repo,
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


if __name__ == "__main__":
    unittest.main()
