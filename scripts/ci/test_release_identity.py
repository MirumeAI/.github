#!/usr/bin/env python3
"""`release_identity_check.py` が、 Product Release の識別の崩れを見つけることを確かめる。

**版の文字・注釈つきのタグ・commit が 1 対 1 に対応しないと、 同じ版を名乗る別のコードが
生まれる。** 実際に、 main に無いタグが main と同じ版を名乗っていた。 ここでは一時の
Repository に、 次の形を作って確かめる（どれも捨てる Repository の中だけのタグ）。

    軽量のタグ・main に無いタグ・版の出どころとの食い違い・開発の版・形の違うタグ
    前の Product Release に LEGACY を使わない・記録したタグと今のタグの食い違い（動いた）
    版を属性から読む形（製品のパッケージ。 #329）で、 読めない形を読まない
    各 Core の照らし合わせの記録（`releases/vX.Y.Z.json`）から照らす形（#680）: 記録ごとのタグの照らし・
    崩れた記録・記録から決める前の Product Release・ノートと記録の照らし・記録から書く配布物の行
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Callable
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
CHECKER = HERE / "release_identity_check.py"
sys.path.insert(0, str(HERE))
import release_identity_check as ric  # noqa: E402

FAKE_ID = "zzfakecaseidentifier"  # 案件の識別子の代わり（実在しない語）


class Repo:
    """一時の Repository。 設定は手元の設定から切り離す。"""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = {**os.environ, "HOME": str(root.parent), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        root.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True,
                           text=True, env=self.env, check=True)
        return r.stdout.strip()

    def commit(self, msg: str, files: dict) -> str:
        for rel, body in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(body, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def tag(self, name: str, annotated: bool = True, at: str = "HEAD") -> None:
        if annotated:
            self.git("tag", "-a", name, at, "-m", "release")
        else:
            self.git("tag", name, at)


def pyproject(v: str) -> str:
    return f'[build-system]\nrequires = ["setuptools"]\n\n[project]\nname = "x"\nversion = "{v}"\n'


def run(*args: str) -> "tuple[int, str]":
    r = subprocess.run([sys.executable, "-B", str(CHECKER), *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class PyprojectTest(unittest.TestCase):
    """PDM の形（版の出どころは pyproject.toml）。 LEGACY のタグも置く。"""

    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        self.r = Repo(Path(self.td.name) / "repo")
        r = self.r
        self.c1 = r.commit("first", {"pyproject.toml": pyproject("0.2.0")})
        r.tag("v0.2.0", annotated=False)                       # LEGACY: 軽量のタグ
        r.git("switch", "-q", "-c", "side")
        r.commit("side", {"pyproject.toml": pyproject("0.3.0")})
        r.tag("v0.3.0")                                        # LEGACY: main に無いタグ
        r.tag(f"{FAKE_ID}/v1.0.0")                              # LEGACY: 案件の接頭辞つき
        r.git("switch", "-q", "main")
        self.c2 = r.commit("subject-that-must-not-appear", {"pyproject.toml": pyproject("0.4.0")})
        r.tag("v0.4.0")                                        # 新しい形の最初
        self.obj2 = r.git("rev-parse", "refs/tags/v0.4.0")

    def tearDown(self) -> None:
        self.td.cleanup()

    def check(self, tag: str, *extra: str) -> "tuple[int, str]":
        return run("check", "--repo-root", str(self.r.root), "--tag", tag,
                   "--version-source", "pyproject", "--first-version", "0.4.0",
                   "--main-ref", "main", *extra)

    def release_json(self, rows: list) -> str:
        p = Path(self.td.name) / "releases.json"
        p.write_text(json.dumps(rows), encoding="utf-8")
        return str(p)

    def body(self, obj: str, commit: str) -> str:
        return f"## Product Release\n\n- tag object: {obj}\n- commit: {commit}\n"

    def test_first_new_style_release_passes_and_ignores_legacy(self) -> None:
        code, out = self.check("v0.4.0")
        self.assertEqual(code, 0, out)
        self.assertIn(f"commit={self.c2}", out)
        self.assertIn(f"tag_object={self.obj2}", out)
        self.assertIn("previous_tag=\n", out)                  # LEGACY は前の Release にしない

    def test_lightweight_tag_fails(self) -> None:
        self.r.commit("next", {"pyproject.toml": pyproject("0.4.1")})
        self.r.tag("v0.4.1", annotated=False)
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 1, out)
        self.assertIn("注釈つきのタグではない", out)

    def test_tag_not_on_main_fails(self) -> None:
        self.r.git("switch", "-q", "-c", "topic")
        self.r.commit("topic", {"pyproject.toml": pyproject("0.4.1")})
        self.r.tag("v0.4.1")
        self.r.git("switch", "-q", "main")
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 1, out)
        self.assertIn("main の祖先ではない", out)

    def test_version_mismatch_fails(self) -> None:
        self.r.commit("next", {"README": "x"})               # 版は 0.4.0 のまま
        self.r.tag("v0.4.1")
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 1, out)
        self.assertIn("違う", out)

    def test_dev_version_fails(self) -> None:
        self.r.commit("dev", {"pyproject.toml": pyproject("0.4.1.dev0")})
        self.r.tag("v0.4.1")
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 1, out)
        self.assertIn("開発の版", out)

    def test_other_tag_forms_fail_without_echoing_the_name(self) -> None:
        for bad in (f"{FAKE_ID}/v1.0.0", "v0.4.1rc1", "v0.4", "0.4.0", "v0.4.0.dev0"):
            code, out = self.check(bad)
            self.assertEqual(code, 1, (bad, out))
            self.assertNotIn(FAKE_ID, out)

    def test_other_ways_to_write_the_same_version_fail(self) -> None:
        """同じ版を名乗る別の書き方（先頭の 0・全角の数字）は、 形の違うタグとして落とす。"""
        for bad in ("v00.4.0", "v0.04.0", "v0.4.00", "v０.4.0"):
            self.r.tag(bad)
            code, out = self.check(bad)
            self.assertEqual(code, 1, (bad, out))
            self.assertIn("vX.Y.Z ではない", out)
        self.r.commit("odd", {"pyproject.toml": pyproject("0.04.1")})   # 版の出どころの書き方が違う
        self.r.tag("v0.4.1")
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 1, out)

    def test_versions_before_first_version_fail(self) -> None:
        code, out = self.check("v0.3.0")
        self.assertEqual(code, 1, out)
        self.assertIn("LEGACY", out)

    def test_previous_is_the_nearest_new_style_release(self) -> None:
        c3 = self.r.commit("next", {"pyproject.toml": pyproject("0.4.1")})
        self.r.tag("v0.4.1")
        code, out = self.check("v0.4.1")
        self.assertEqual(code, 0, out)
        self.assertIn(f"commit={c3}", out)
        self.assertIn("previous_tag=v0.4.0", out)

    def test_previous_needs_a_github_release_when_the_list_is_given(self) -> None:
        self.r.commit("next", {"pyproject.toml": pyproject("0.4.1")})
        self.r.tag("v0.4.1")
        code, out = self.check("v0.4.1", "--releases-json", self.release_json([]))
        self.assertEqual(code, 0, out)
        self.assertIn("previous_tag=\n", out)
        rows = [{"tag_name": "v0.4.0", "body": self.body(self.obj2, self.c2)}]
        code, out = self.check("v0.4.1", "--releases-json", self.release_json(rows))
        self.assertEqual(code, 0, out)
        self.assertIn("previous_tag=v0.4.0", out)
        self.assertIn("drift_checked=1", out)

    def test_drift_finds_a_moved_tag(self) -> None:
        rows = [{"tag_name": "v0.4.0", "body": self.body(self.obj2, self.c1)}]   # 記録と違う commit
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 1, out)
        self.assertIn("動いた", out)

    def test_drift_finds_a_missing_record_and_a_deleted_tag(self) -> None:
        rows = [{"tag_name": "v0.4.0", "body": "commit subjects only"}]
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 1, out)
        rows = [{"tag_name": "v0.4.5", "body": self.body(self.obj2, self.c2)}]
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 1, out)
        self.assertIn("タグが無い", out)

    def test_drift_ignores_legacy_releases(self) -> None:
        rows = [{"tag_name": "v0.3.0", "body": "old notes"}, {"tag_name": "v0.2.0", "body": ""},
                {"tag_name": "v0.4.0", "body": self.body(self.obj2, self.c2)}]
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 0, out)
        self.assertIn("1 件", out)

    def test_notes_carry_identity_only(self) -> None:
        notes = Path(self.td.name) / "notes.md"
        code, out = self.check("v0.4.0", "--product", "PDM", "--ci-run-url", "https://example.invalid/run/1",
                               "--notes-out", str(notes))
        self.assertEqual(code, 0, out)
        text = notes.read_text(encoding="utf-8")
        for key in ("- product: PDM", "- version: 0.4.0", "- tag: v0.4.0", f"- tag object: {self.obj2}",
                    f"- commit: {self.c2}", "- CI run: https://example.invalid/run/1", "- artifact:",
                    "- production:"):
            self.assertIn(key, text)
        self.assertNotIn("subject-that-must-not-appear", text)  # commit の件名を載せない
        self.assertNotIn(FAKE_ID, text)
        # 次の Release の drift が、 このノートの記録を読めること
        rows = [{"tag_name": "v0.4.0", "body": text}]
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 0, out)

    def test_preflight(self) -> None:
        c3 = self.r.commit("next", {"pyproject.toml": pyproject("0.4.1")})
        base = ("preflight", "--repo-root", str(self.r.root), "--version-source", "pyproject",
                "--first-version", "0.4.0", "--main-ref", "main")
        code, out = run(*base, "--tag", "v0.4.1", "--commit", c3)
        self.assertEqual(code, 0, out)
        self.assertIn("Core の maintainer（人）が打つ", out)
        code, out = run(*base, "--tag", "v0.4.0", "--commit", self.c2)
        self.assertEqual(code, 1, out)
        self.assertIn("もうある", out)
        code, out = run(*base, "--tag", "v0.4.2", "--commit", c3)
        self.assertEqual(code, 1, out)                         # 版が違う


#: 記録から鍵を外す印
DROP = object()


class RecordsTest(unittest.TestCase):
    """各 Core の照らし合わせの記録（`releases/vX.Y.Z.json`）から照らす形（#680。 development-docs#621 の
    621-1-a・621-5-a）。 記録は照らしの正本で、 Release のノートはその写し。

    一時の Repository に LEGACY の番号のタグ v0.3.0 と、 新しい形のタグ v0.4.0・v0.4.1・v0.4.2 を打ち、
    記録は v0.4.0 と v0.4.1 にだけ置く（v0.4.2 は配布物を作らなかった版の形）。 記録の置き場の道には
    案件の識別子の代わり（`FAKE_ID`）を入れ、 出力とノートに出ないことを照らす。
    """

    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        r = self.r = Repo(Path(self.td.name) / "repo")
        r.commit("legacy", {"pyproject.toml": pyproject("0.3.0")})
        r.tag("v0.3.0")                                        # LEGACY の番号
        self.c, self.obj = {}, {}
        for v in ("0.4.0", "0.4.1", "0.4.2"):
            self.c[v] = r.commit(f"release {v}", {"pyproject.toml": pyproject(v)})
            r.tag(f"v{v}")
            self.obj[v] = r.git("rev-parse", f"refs/tags/v{v}")
        self.dir = Path(self.td.name) / "releases"
        self.dir.mkdir()
        self.reset()

    def tearDown(self) -> None:
        self.td.cleanup()

    def reset(self) -> None:
        """記録の dir を、 v0.4.0 と v0.4.1 の正しい記録だけにする。"""
        for p in self.dir.iterdir():
            if p.is_dir() and not p.is_symlink():
                p.rmdir()
            else:
                p.unlink()
        self.write("0.4.0")
        self.write("0.4.1")

    def record(self, v: str, **over) -> dict:
        rec = {"schema_version": 1, "product": "x", "version": v, "tag": f"v{v}",
               "tag_object": self.obj.get(v, "1" * 40), "commit": self.c.get(v, "2" * 40),
               "wheel": f"x-{v}-py3-none-any.whl", "wheel_sha256": "a" * 64, "wheel_size": 10,
               "sha256sums_sha256": "b" * 64, "files": 88, "total_size": 100,
               "storage": f"wheelhouse/{FAKE_ID}/v{v}/", "deps": [f"{FAKE_ID}_dep-1.0-py3-none-any.whl"]}
        rec.update(over)
        for k in [k for k, val in over.items() if val is DROP]:
            del rec[k]
        return rec

    def write(self, v: str, name: "str | None" = None, raw: "str | bytes | None" = None,
              where: "Path | None" = None, **over) -> Path:
        p = (where or self.dir) / (name or f"v{v}.json")
        body = raw if raw is not None else json.dumps(self.record(v, **over))
        if isinstance(body, bytes):
            p.write_bytes(body)
        else:
            p.write_text(body, encoding="utf-8")
        return p

    def release_json(self, rows: list) -> str:
        p = Path(self.td.name) / "releases-list.json"
        p.write_text(json.dumps(rows), encoding="utf-8")
        return str(p)

    def body(self, v: str, **over) -> str:
        rec = {"tag_object": self.obj[v], "commit": self.c[v], **over}
        return f"## Product Release\n\n- tag object: {rec['tag_object']}\n- commit: {rec['commit']}\n"

    def drift(self, *extra: str) -> "tuple[int, str]":
        return run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                   "--records-dir", str(self.dir), *extra)

    def check(self, tag: str, *extra: str) -> "tuple[int, str]":
        return run("check", "--repo-root", str(self.r.root), "--tag", tag, "--version-source", "pyproject",
                   "--first-version", "0.4.0", "--main-ref", "main", *extra)

    def preflight(self, tag: str, commit: str, *extra: str) -> "tuple[int, str]":
        return run("preflight", "--repo-root", str(self.r.root), "--tag", tag, "--commit", commit,
                   "--version-source", "pyproject", "--first-version", "0.4.0", "--main-ref", "main", *extra)

    def test_drift_checks_every_record_and_names_the_unrecorded_tags(self) -> None:
        self.write("0.3.0", raw="{not json")                  # LEGACY の番号の記録は読まない
        (self.dir / "README.md").write_text("記録の説明\n", encoding="utf-8")   # .json でない物は読まない
        code, out = self.drift()
        self.assertEqual(code, 0, out)
        self.assertIn("records_checked=2\n", out)
        self.assertIn("unrecorded_tags=v0.4.2\n", out)          # 記録の無い新しい形のタグを見えるように出す
        self.assertIn("新しい形の記録 2 件", out)
        self.assertNotIn(FAKE_ID, out)
        # 記録を渡さないときは前のまま（照らす元が無いので 0 件）
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0")
        self.assertEqual((code, out.strip()), (0, "OK: 新しい形の Release 0 件のタグは、記録したとおり"))

    def test_drift_finds_a_moved_or_missing_tag(self) -> None:
        c3 = self.r.commit("light", {"pyproject.toml": pyproject("0.4.3")})
        self.r.tag("v0.4.3", annotated=False)
        cases = {
            "commit が違う": (lambda: self.write("0.4.1", commit=self.c["0.4.0"]), "動いた"),
            "tag object が違う": (lambda: self.write("0.4.1", tag_object=self.obj["0.4.0"]), "動いた"),
            "注釈つきでないタグ": (lambda: self.write("0.4.3", tag_object=c3, commit=c3), "動いた"),
            "タグが無い": (lambda: self.write("0.4.5"), "タグが無い"),
        }
        for name, (make, want) in cases.items():
            with self.subTest(case=name):
                self.reset()
                make()
                code, out = self.drift()
                self.assertEqual(code, 1, out)
                self.assertIn(want, out)
                self.assertNotIn(FAKE_ID, out)

    def test_drift_refuses_broken_records(self) -> None:
        good = self.record("0.4.1")
        dup = json.dumps({**good, "commit": self.c["0.4.0"]})[:-1] + f', "commit": "{self.c["0.4.1"]}"}}'
        outside = Path(self.td.name) / "outside"
        outside.mkdir()

        def link() -> None:
            (self.dir / "v0.4.1.json").unlink()
            os.symlink(self.write("0.4.1", where=outside), self.dir / "v0.4.1.json")

        cases = {
            "JSON でない": (lambda: self.write("0.4.1", raw="{not json"), "JSON として読めない"),
            "UTF-8 でない": (lambda: self.write("0.4.1", raw=b"\xff\xfe"), "JSON として読めない"),
            "表でない": (lambda: self.write("0.4.1", raw="[]"), "表ではない"),
            "同じ鍵が 2 つ": (lambda: self.write("0.4.1", raw=dup), "JSON として読めない"),
            "形の版が 2": (lambda: self.write("0.4.1", schema_version=2), "形の版"),
            "形の版が文字": (lambda: self.write("0.4.1", schema_version="1"), "形の版"),
            "形の版が無い": (lambda: self.write("0.4.1", schema_version=DROP), "形の版"),
            "tag が名前と違う": (lambda: self.write("0.4.1", tag="v0.4.0"), "ファイルの名前の版と合わない"),
            "tag に識別子": (lambda: self.write("0.4.1", tag=f"{FAKE_ID}/v0.4.1"), "ファイルの名前の版と合わない"),
            "version が名前と違う": (lambda: self.write("0.4.1", version="0.4.0"), "ファイルの名前の版と合わない"),
            "version が無い": (lambda: self.write("0.4.1", version=DROP), "ファイルの名前の版と合わない"),
            "tag_object が短い": (lambda: self.write("0.4.1", tag_object="abc"), "40 桁"),
            "commit が大文字": (lambda: self.write("0.4.1", commit=self.c["0.4.1"].upper()), "40 桁"),
            "commit が無い": (lambda: self.write("0.4.1", commit=DROP), "40 桁"),
            "配布物の片方だけ": (lambda: self.write("0.4.1", files=DROP), "配布物"),
            "ファイルの数が 0": (lambda: self.write("0.4.1", files=0), "配布物"),
            "ファイルの数が真偽": (lambda: self.write("0.4.1", files=True), "配布物"),
            "ファイルの数が文字": (lambda: self.write("0.4.1", files="88"), "配布物"),
            "sha256 の形": (lambda: self.write("0.4.1", sha256sums_sha256="b" * 63), "配布物"),
            "名前に rc": (lambda: self.write("0.4.1", name="v0.4.1rc1.json"), "vX.Y.Z.json の形でない"),
            "名前に識別子": (lambda: self.write("0.4.1", name=f"{FAKE_ID}-v0.4.1.json"), "vX.Y.Z.json の形でない"),
            "名前の先頭の 0": (lambda: self.write("0.4.1", name="v0.04.1.json"), "vX.Y.Z.json の形でない"),
            "大文字の拡張子": (lambda: self.write("0.4.1", name="v0.4.1.JSON"), "vX.Y.Z.json の形でない"),
            "リンク": (link, "普通のファイルではない"),
            "dir": (lambda: (self.dir / "v0.4.9.json").mkdir(), "普通のファイルではない"),
        }
        for name, (make, want) in cases.items():
            with self.subTest(case=name):
                self.reset()
                make()
                code, out = self.drift()
                self.assertEqual(code, 1, out)
                self.assertIn(want, out)
                self.assertNotIn(FAKE_ID, out)
                self.assertNotIn(str(self.dir), out)               # 記録の置き場の道を出さない

    def test_the_records_dir_must_be_a_dir(self) -> None:
        for name, path in {"無い": str(Path(self.td.name) / "none"),
                           "ファイル": str(self.write("0.4.0", where=Path(self.td.name))),
                           "空の道（今の dir を読まない）": ""}.items():
            with self.subTest(case=name):
                code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                                "--records-dir", path)
                self.assertEqual(code, 1, out)
                self.assertIn("記録の dir が無い", out)
        target = Path(self.td.name) / "linked"
        os.symlink(self.dir, target)
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--records-dir", str(target))
        self.assertEqual(code, 1, out)
        self.assertIn("記録の dir が無い", out)

    def test_check_and_preflight_check_the_records(self) -> None:
        c3 = self.r.commit("next", {"pyproject.toml": pyproject("0.4.3")})
        self.write("0.4.0", commit=self.c["0.4.1"])               # 前の版のタグが記録から動いた形
        for name, (code, out) in {
                "check": self.check("v0.4.2", "--records-dir", str(self.dir)),
                "preflight": self.preflight("v0.4.3", c3, "--records-dir", str(self.dir))}.items():
            with self.subTest(cmd=name):
                self.assertEqual(code, 1, out)
                self.assertIn("v0.4.0: タグが、 記録の tag object か commit と違う（動いた）", out)
        self.reset()
        code, out = self.check("v0.4.2", "--records-dir", str(self.dir))
        self.assertEqual(code, 0, out)
        self.assertIn("records_checked=2\n", out)
        self.assertIn("unrecorded_tags=v0.4.2\n", out)            # タグの後・記録を作る前の版
        code, out = self.preflight("v0.4.3", c3, "--records-dir", str(self.dir))
        self.assertEqual(code, 0, out)
        self.assertIn("records_checked=2\n", out)

    def test_previous_release_comes_from_the_records(self) -> None:
        c3 = self.r.commit("next", {"pyproject.toml": pyproject("0.4.3")})
        # 記録を渡さなければ、 前のまま（注釈つきの新しい形のタグ・Release の一覧を渡せば Release のあるタグ）
        self.assertIn("previous_tag=v0.4.1\n", self.check("v0.4.2")[1])
        self.assertIn("previous_tag=v0.4.2\n", self.preflight("v0.4.3", c3)[1])
        self.assertIn("previous_tag=\n", self.check("v0.4.2", "--releases-json", self.release_json([]))[1])
        # 記録を渡せば、 記録のあるタグから決める（Release の有無では決めない）
        for extra in ((), ("--releases-json", self.release_json([]))):
            with self.subTest(releases=bool(extra)):
                code, out = self.check("v0.4.2", "--records-dir", str(self.dir), *extra)
                self.assertEqual(code, 0, out)
                self.assertIn("previous_tag=v0.4.1\n", out)
                code, out = self.preflight("v0.4.3", c3, "--records-dir", str(self.dir), *extra)
                self.assertEqual(code, 0, out)
                self.assertIn("previous_tag=v0.4.1\n", out)       # 記録の無い v0.4.2 は前の Release にしない
        (self.dir / "v0.4.1.json").unlink()
        code, out = self.check("v0.4.2", "--records-dir", str(self.dir))
        self.assertEqual(code, 0, out)
        self.assertIn("previous_tag=v0.4.0\n", out)

    def test_release_notes_are_checked_against_the_records(self) -> None:
        legacy = [{"tag_name": "v0.3.0", "body": "old notes"}, {"tag_name": f"{FAKE_ID}/v1.0.0", "body": ""}]
        rows = legacy + [{"tag_name": "v0.4.0", "body": self.body("0.4.0")}]
        code, out = self.drift("--releases-json", self.release_json(rows))
        self.assertEqual(code, 0, out)
        self.assertIn("新しい形の記録 2 件", out)
        self.assertIn("新しい形の Release 1 件のノートも記録と同じ", out)    # Release の無い v0.4.1 は照らさない
        # 記録の無い新しい形の Release は落とす（記録を渡さなければ、 ノートとタグが同じなので通る）
        rows = legacy + [{"tag_name": "v0.4.2", "body": self.body("0.4.2")}]
        code, out = run("drift", "--repo-root", str(self.r.root), "--first-version", "0.4.0",
                        "--releases-json", self.release_json(rows))
        self.assertEqual(code, 0, out)
        code, out = self.drift("--releases-json", self.release_json(rows))
        self.assertEqual(code, 1, out)
        self.assertIn("v0.4.2: Release はあるが、 照らし合わせの記録（releases/v0.4.2.json）が無い", out)
        # ノートが記録と違う・ノートに記録が無い
        for name, body, want in (("commit が違う", self.body("0.4.0", commit=self.c["0.4.1"]), "照らし合わせの記録と違う"),
                                 ("tag object が違う", self.body("0.4.0", tag_object=self.obj["0.4.1"]),
                                  "照らし合わせの記録と違う"),
                                 ("記録が無い", "commit subjects only", "tag object か commit の記録が無い")):
            with self.subTest(case=name):
                code, out = self.drift("--releases-json", self.release_json([{"tag_name": "v0.4.0", "body": body}]))
                self.assertEqual(code, 1, out)
                self.assertIn(want, out)
                self.assertNotIn(FAKE_ID, out)

    def test_check_writes_the_artifact_line_from_the_record(self) -> None:
        notes = Path(self.td.name) / "notes.md"
        rec = str(self.dir / "v0.4.1.json")
        code, out = self.check("v0.4.1", "--records-dir", str(self.dir), "--record", rec, "--notes-out", str(notes))
        self.assertEqual(code, 0, out)
        text = notes.read_text(encoding="utf-8")
        self.assertIn(f"- artifact: SHA256SUMS の sha256 {'b' * 64}・ファイルの数 88\n", text)
        self.assertIn("- previous Product Release: v0.4.0", text)
        for leak in (FAKE_ID, "wheelhouse", "_dep-", "storage", "deps"):  # 置き場の道と依存の一覧は書かない
            self.assertNotIn(leak, text)
            self.assertNotIn(leak, out)
        # 次の Release の drift が、 このノートを記録と照らして読めること
        code, out = self.drift("--releases-json", self.release_json([{"tag_name": "v0.4.1", "body": text}]))
        self.assertEqual(code, 0, out)
        self.assertIn("Release 1 件", out)
        # 記録を渡さないノートの配布物の行は前のまま
        code, out = self.check("v0.4.1", "--notes-out", str(notes))
        self.assertEqual(code, 0, out)
        self.assertIn("- artifact: なし（成果物の形と置き場は P1-03 で決める）\n", notes.read_text(encoding="utf-8"))

    def test_the_record_must_be_the_checked_tag(self) -> None:
        other = Path(self.td.name) / "other"
        other.mkdir()

        def apart(**kw) -> "Callable[[], Path]":
            """記録の dir の外に、 案ごとの dir を作って記録を書く。"""
            def make() -> Path:
                where = Path(tempfile.mkdtemp(dir=other))
                return self.write("0.4.1", where=where, **kw)
            return make

        cases = {
            "別の版の記録": (lambda: self.dir / "v0.4.0.json", "確かめたタグと違う"),
            "commit が違う": (apart(commit=self.c["0.4.0"]), "確かめたタグと違う"),
            "tag object が違う": (apart(tag_object=self.obj["0.4.0"]), "確かめたタグと違う"),
            "dir の記録と違う": (apart(files=89), "記録の dir の同じ版の記録と違う"),
            "名前の形": (apart(name="record.json"), "vX.Y.Z.json の形ではない"),
            "崩れた記録": (apart(raw="{"), "JSON として読めない"),
            "空の道（渡さないのと同じにしない）": (lambda: "", "vX.Y.Z.json の形ではない"),
        }
        for name, (make, want) in cases.items():
            with self.subTest(case=name):
                code, out = self.check("v0.4.1", "--records-dir", str(self.dir), "--record", str(make()))
                self.assertEqual(code, 1, out)
                self.assertIn(want, out)
                self.assertNotIn(FAKE_ID, out)
        link = other / "linked" / "v0.4.1.json"
        link.parent.mkdir()
        os.symlink(self.dir / "v0.4.1.json", link)
        code, out = self.check("v0.4.1", "--records-dir", str(self.dir), "--record", str(link))
        self.assertEqual(code, 1, out)
        self.assertIn("普通のファイルではない", out)
        # 配布物の無い記録（前の版の記録の形）からは、 配布物の行を書かない
        self.write("0.4.1", sha256sums_sha256=DROP, files=DROP)
        code, out = self.check("v0.4.1", "--records-dir", str(self.dir), "--record", str(self.dir / "v0.4.1.json"))
        self.assertEqual(code, 1, out)
        self.assertIn("配布物（sha256sums_sha256 と files）が無い", out)

    def test_the_record_needs_the_records_dir(self) -> None:
        for extra in ((), ("--records-dir", "")):
            with self.subTest(records_dir=extra):
                code, out = self.check("v0.4.1", "--record", str(self.dir / "v0.4.1.json"), *extra)
                self.assertEqual(code, 2, out)
                self.assertIn("--record は --records-dir と一緒に渡す", out)

    def test_without_the_new_arguments_the_output_is_unchanged(self) -> None:
        gh_out = Path(self.td.name) / "github-output"
        c3 = self.r.commit("next", {"pyproject.toml": pyproject("0.4.3")})
        for out in (self.check("v0.4.2", "--github-output", str(gh_out))[1], self.preflight("v0.4.3", c3)[1],
                    gh_out.read_text(encoding="utf-8")):
            self.assertNotIn("records_checked", out)
            self.assertNotIn("unrecorded_tags", out)


def attr_pyproject(attr: str = "pkg.__version__", package_dir: "str | None" = None,
                   dynamic: str = '["version"]') -> str:
    """製品のパッケージの形: 版を `[tool.setuptools.dynamic]` の attr で読む。"""
    text = (f'[build-system]\nrequires = ["setuptools"]\n\n[project]\nname = "x"\ndynamic = {dynamic}\n'
            f'requires-python = ">=3.10"\n\n[tool.setuptools.dynamic]\nversion = {{attr = "{attr}"}}\n')
    if package_dir is not None:
        text += f'\n[tool.setuptools]\npackage-dir = {{"" = "{package_dir}"}}\n'
    return text


def init(v: str) -> str:
    return f'"""パッケージ。"""\n\n__version__ = "{v}"\n'


def _toml_module():
    """試験で tomllib の道を照らすための TOML を読む道具。 tomllib（3.11 から）が無い Python（正本の検査の 3.10）
    では、 pip が同梱する同じ形の tomli を借りる（道具そのものは借りない。 試験だけ）。 どちらも無ければ None。"""
    try:
        import tomllib
        return tomllib
    except ImportError:
        pass
    try:
        from pip._vendor import tomli
        return tomli
    except ImportError:
        return None


TOML = _toml_module()
#: tomllib の道を照らせるか
HAS_TOML = TOML is not None
#: 子の Python で道具を流すとき、 tomllib が無ければ借りた tomli を tomllib として置く前置き
TOML_SHIM = ("import sys\ntry:\n    import tomllib\nexcept ImportError:\n"
             "    from pip._vendor import tomli as _t\n    sys.modules['tomllib'] = _t\n")


def _toml_with(text: str):
    """`ric._toml` と同じ扱い（読めなければ {}）で、 TOML で読む。"""
    try:
        return TOML.loads(text)
    except Exception:
        return {}


class AttrVersionTest(unittest.TestCase):
    """版を属性から読む形（製品のパッケージ。 MirumeAI/.github#329）。

    tomllib で読む道と、 tomllib の無い道（`_toml` が None）の両方で照らす。 tomllib の無い道では、
    この形はいつも読めない（#332）。 正本の検査の Python 3.10 でも tomllib の道を照らせるよう、
    tomllib が無ければ pip が同梱する tomli を試験の中だけで借りる。 どちらも無ければ、 「読めない」同士を
    比べて中身の無いまま通らないよう、 組のどの試験も落とす（#343）。
    """

    def setUp(self) -> None:
        if not HAS_TOML:
            self.fail("TOML を読む道具（tomllib か、 pip が同梱する tomli）が無いので、 属性の形の試験を照らせない"
                      "（Python 3.11 以上か、 pip の入った Python で流す）")
        self.td = tempfile.TemporaryDirectory()
        self.n = 0
        if ric._toml("") is None:                         # tomllib の無い Python では借りた tomli で読む
            patcher = mock.patch.object(ric, "_toml", _toml_with)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        self.td.cleanup()

    def read(self, files: dict) -> "list[str]":
        """files の木の 1 commit の版を、 2 つの道で読む。"""
        self.n += 1
        r = Repo(Path(self.td.name) / f"r{self.n}")
        c = r.commit("one", files)
        got = [ric.declared_version(r.root, c, "pyproject")]
        with mock.patch.object(ric, "_toml", lambda text: None):
            got.append(ric.declared_version(r.root, c, "pyproject"))
        return got

    def assertReads(self, files: dict, want: str) -> None:
        got = self.read(files)
        self.assertEqual(got[0], want)
        self.assertEqual(got[1], "")                    # tomllib の無い道では読めない

    def test_reads_the_src_layout(self) -> None:
        self.assertReads({"pyproject.toml": attr_pyproject(), "src/pkg/__init__.py": init("1.2.3")}, "1.2.3")

    def test_reads_the_package_dir(self) -> None:
        self.assertReads({"pyproject.toml": attr_pyproject(package_dir="src"),
                          "src/pkg/__init__.py": init("1.2.3")}, "1.2.3")
        self.assertReads({"pyproject.toml": attr_pyproject(package_dir="lib/py"),
                          "lib/py/pkg/__init__.py": init("2.0.0")}, "2.0.0")

    def test_reads_the_root_layout_and_a_module_file(self) -> None:
        self.assertReads({"pyproject.toml": attr_pyproject(), "pkg/__init__.py": init("1.2.3")}, "1.2.3")
        self.assertReads({"pyproject.toml": attr_pyproject("pkg.sub.__version__"),
                          "src/pkg/sub.py": init("1.2.3")}, "1.2.3")

    def test_project_version_comes_first(self) -> None:
        # [project].version は属性の形より先で、 tomllib の無い道でも読む
        self.assertEqual(self.read({"pyproject.toml": pyproject("0.9.0"), "src/x/__init__.py": init("1.2.3")}),
                         ["0.9.0", "0.9.0"])

    def test_does_not_read_unclear_forms(self) -> None:
        cases = {
            "二つの候補": {"pyproject.toml": attr_pyproject(), "src/pkg/__init__.py": init("1.2.3"),
                         "pkg/__init__.py": init("1.2.3")},
            "package-dir の外だけ": {"pyproject.toml": attr_pyproject(package_dir="src"),
                                  "pkg/__init__.py": init("1.2.3")},
            "package-dir が上へ出る": {"pyproject.toml": attr_pyproject(package_dir="../src"),
                                    "pkg/__init__.py": init("1.2.3")},
            "ファイルが無い": {"pyproject.toml": attr_pyproject(), "src/other/__init__.py": init("1.2.3")},
            "属性の名前が違う": {"pyproject.toml": attr_pyproject("pkg.VERSION"),
                              "src/pkg/__init__.py": init("1.2.3") + "VERSION = __version__\n"},
            "dynamic に version が無い": {"pyproject.toml": attr_pyproject(dynamic='["readme"]'),
                                       "src/pkg/__init__.py": init("1.2.3")},
            "二度の代入": {"pyproject.toml": attr_pyproject(),
                          "src/pkg/__init__.py": init("1.2.3") + '__version__ = "1.2.4"\n'},
            "式": {"pyproject.toml": attr_pyproject(),
                  "src/pkg/__init__.py": '__version__ = "1.2." + "3"\n'},
            "中で書き換える": {"pyproject.toml": attr_pyproject(),
                            "src/pkg/__init__.py": init("1.2.3") + 'if True:\n    __version__ = "9.9.9"\n'},
            "import で上書き": {"pyproject.toml": attr_pyproject(),
                              "src/pkg/__init__.py": init("1.2.3") + "from ._v import *\n"},
            "読めない Python": {"pyproject.toml": attr_pyproject(),
                              "src/pkg/__init__.py": '__version__ = "1.2.3"\ndef (\n'},
            "except の as": {"pyproject.toml": attr_pyproject(),
                            "src/pkg/__init__.py": init("1.2.3") + "try:\n    pass\nexcept Exception as __version__:\n    pass\n"},
            "match の as": {"pyproject.toml": attr_pyproject(),
                           "src/pkg/__init__.py": init("1.2.3") + "match 1:\n    case int() as __version__:\n        pass\n"},
            "match の *": {"pyproject.toml": attr_pyproject(),
                          "src/pkg/__init__.py": init("1.2.3") + "match []:\n    case [*__version__]:\n        pass\n"},
            "match の **": {"pyproject.toml": attr_pyproject(),
                           "src/pkg/__init__.py": init("1.2.3") + "match {}:\n    case {**__version__}:\n        pass\n"},
            "globals() で書き換え": {"pyproject.toml": attr_pyproject(),
                                  "src/pkg/__init__.py": init("1.2.3") + 'globals()["__version__"] = "9.9.9"\n'},
        }
        for name, files in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.read(files), ["", ""])

    def test_reads_the_find_where(self) -> None:
        # `[tool.setuptools.packages.find] where` が 1 つなら、 そこだけを探す（根に古い写しがあっても）（#332）
        find = '\n[tool.setuptools.packages.find]\nwhere = ["src"]\ninclude = ["pkg*"]\n'
        self.assertReads({"pyproject.toml": attr_pyproject() + find, "src/pkg/__init__.py": init("1.2.3"),
                          "pkg/__init__.py": init("0.0.1")}, "1.2.3")
        self.assertReads({"pyproject.toml": attr_pyproject(package_dir="src") + find,
                          "src/pkg/__init__.py": init("1.2.3")}, "1.2.3")

    def test_does_not_read_other_declarations(self) -> None:
        # 置き場の宣言を読めない・ずれる形は、 既定（src と根）に戻らずに止まる（#332）
        files = {"src/pkg/__init__.py": init("1.2.3")}
        cases = {
            "where が 2 つ": attr_pyproject() + '\n[tool.setuptools.packages.find]\nwhere = ["src", "lib"]\n',
            "where が package-dir と違う": attr_pyproject(package_dir="src")
                                         + '\n[tool.setuptools.packages.find]\nwhere = ["lib"]\n',
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.read({"pyproject.toml": text, **files}), ["", ""])
        # 表にほかの鍵がある・文字列の packages は、 どちらの道でも止まる
        for name, text in {"packages の表にほかの鍵": attr_pyproject()
                           + '\n[tool.setuptools]\npackages = {find = {where = ["src"]}, x = 1}\n',
                           "packages が文字列": attr_pyproject() + '\n[tool.setuptools]\npackages = "pkg"\n'}.items():
            with self.subTest(case=name):
                self.assertEqual(self.read({"pyproject.toml": text, **files}), ["", ""])
        for extra in ("setup.py", "setup.cfg"):
            with self.subTest(case=extra):
                self.assertEqual(self.read({"pyproject.toml": attr_pyproject(), **files, extra: "\n"}), ["", ""])

    def test_without_a_toml_parser_the_attr_form_is_unreadable(self) -> None:
        # 置き場の宣言は色々に書けるので、 行を探す代わりの道では読まない（どの書き方でも空）（#332）
        for name, text in {"ふつうの形": attr_pyproject(),
                           "where": attr_pyproject() + '\n[tool.setuptools.packages.find]\nwhere = ["src"]\n',
                           "package-dir": attr_pyproject(package_dir="src")}.items():
            with self.subTest(case=name):
                with mock.patch.object(ric, "_toml", lambda text: None):
                    self.assertIsNone(ric.pyproject_attr_source(text))
        # [project].version の形（Core）は、 tomllib の無い道でも今までどおり読む
        self.assertEqual(self.read({"pyproject.toml": pyproject("0.9.0")}), ["0.9.0", "0.9.0"])

    def test_cli_without_tomllib_says_so(self) -> None:
        # tomllib を読めなくした Python で流すと、 読めないと止まり、 3.11 以上で流すよう添える
        r = Repo(Path(self.td.name) / "notoml")
        c = r.commit("first", {"pyproject.toml": attr_pyproject(), "src/pkg/__init__.py": init("1.0.0")})
        code = ("import runpy, sys; sys.modules['tomllib'] = None; "
                f"sys.argv = [{str(CHECKER)!r}, *sys.argv[1:]]; runpy.run_path({str(CHECKER)!r}, run_name='__main__')")
        p = subprocess.run([sys.executable, "-B", "-c", code, "preflight", "--tag", "v1.0.0", "--commit", c,
                            "--repo-root", str(r.root), "--version-source", "pyproject",
                            "--first-version", "1.0.0", "--main-ref", "main"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("Python 3.11 以上で流す", p.stdout + p.stderr)

    def test_keeps_reading_ordinary_forms(self) -> None:
        # 止める形を広げても、 ふつうの書き方（ほかの節〔package-data・data-files など〕の引用の鍵・並びの packages・
        # 複数行の配列）は読む（#332）
        text = attr_pyproject().replace(
            'requires-python = ">=3.10"\n',
            'requires-python = ">=3.10"\ndependencies = [\n    "numpy>=1.24",\n    "pillow",\n]\n'
            '\n[project.urls]\n"Bug Tracker" = "https://example.invalid/issues"\n') \
            + '\n[tool.setuptools]\npackages = ["pkg"]\n\n[tool.setuptools.package-data]\n"*" = ["*.json"]\n' \
            '\n[tool.setuptools.data-files]\n"share/x" = ["a.txt"]\n\n[tool.other]\n"a b" = 1\n'
        self.assertReads({"pyproject.toml": text, "src/pkg/__init__.py": init("1.2.3")}, "1.2.3")

    def test_refuses_dirs_that_leave_the_tree(self) -> None:
        # 上へ出る・絶対の道の根の dir は、 木を探す前に断る（断る所そのものを確かめる）（#332）
        for d in ("../src", "src/../..", "/src", "src/./pkg", "a//b"):
            for how in ("package-dir", "where"):
                with self.subTest(dir=d, how=how):
                    text = (attr_pyproject(package_dir=d) if how == "package-dir" else
                            attr_pyproject() + f'\n[tool.setuptools.packages.find]\nwhere = ["{d}"]\n')
                    self.assertIsNone(ric.pyproject_attr_source(text))
                    with mock.patch.object(ric, "_toml", lambda text: None):
                        self.assertIsNone(ric.pyproject_attr_source(text))

    def test_check_and_preflight_compare_the_attr_version(self) -> None:
        def run(*args: str) -> "tuple[int, str]":          # tomllib が無ければ借りた tomli を置いて流す
            code = TOML_SHIM + (f"import runpy\nsys.argv = [{str(CHECKER)!r}, *sys.argv[1:]]\n"
                                f"runpy.run_path({str(CHECKER)!r}, run_name='__main__')\n")
            p = subprocess.run([sys.executable, "-B", "-c", code, *args], capture_output=True, text=True)
            return p.returncode, p.stdout + p.stderr
        r = Repo(Path(self.td.name) / "cli")
        r.commit("first", {"pyproject.toml": attr_pyproject(), "src/pkg/__init__.py": init("1.0.0")})
        r.tag("v1.0.0")
        base = ("--repo-root", str(r.root), "--version-source", "pyproject",
                "--first-version", "1.0.0", "--main-ref", "main")
        code, out = run("check", "--tag", "v1.0.0", *base)
        self.assertEqual(code, 0, out)
        c2 = r.commit("dev", {"src/pkg/__init__.py": init("1.0.1.dev0")})
        code, out = run("preflight", "--tag", "v1.0.1", "--commit", c2, *base)
        self.assertEqual(code, 1, out)
        self.assertIn("開発の版", out)
        c3 = r.commit("release", {"src/pkg/__init__.py": init("1.0.1")})
        code, out = run("preflight", "--tag", "v1.0.1", "--commit", c3, *base)
        self.assertEqual(code, 0, out)
        code, out = run("preflight", "--tag", "v1.0.2", "--commit", c3, *base)
        self.assertEqual(code, 1, out)
        self.assertIn("が違う", out)


class VersionFileTest(unittest.TestCase):
    """Image-Acquisition-PDM の形（版の出どころは VERSION）。"""

    def test_version_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            r = Repo(Path(td) / "repo")
            r.commit("first", {"VERSION": "0.3.0\n"})
            r.tag("v0.3.0")
            args = ("check", "--repo-root", str(r.root), "--tag", "v0.3.0", "--version-source",
                    "VERSION", "--first-version", "0.3.0", "--main-ref", "main")
            self.assertEqual(run(*args)[0], 0)
            r.commit("two lines", {"VERSION": "0.3.1\nextra\n"})
            r.tag("v0.3.1")
            code, out = run("check", "--repo-root", str(r.root), "--tag", "v0.3.1", "--version-source",
                            "VERSION", "--first-version", "0.3.0", "--main-ref", "main")
            self.assertEqual(code, 1, out)


class ReleaseListTest(unittest.TestCase):

    def test_paginated_arrays_and_json_lines(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.json"
            p.write_text('[{"tag_name": "v1.0.0"}]\n[{"tag_name": "v1.0.1"}]', encoding="utf-8")
            self.assertEqual(len(ric.load_releases(str(p)) or []), 2)
            p.write_text('{"tag_name": "v1.0.0"}\n{"tag_name": "v1.0.1"}\n', encoding="utf-8")
            self.assertEqual(len(ric.load_releases(str(p)) or []), 2)
            p.write_text("", encoding="utf-8")
            self.assertEqual(ric.load_releases(str(p)), [])


class ItIsWiredIntoCiTest(unittest.TestCase):

    def test_the_workflow_runs_this_test(self) -> None:
        wf = (HERE.parents[1] / ".github" / "workflows" / "basic-checks.yml").read_text(encoding="utf-8")
        self.assertIn("test_release_identity.py", wf)


class TomlReaderGuardTest(unittest.TestCase):
    """TOML を読む道具が無いとき、 属性の形の試験が中身の無いまま通らない（#343）。"""

    def test_attr_tests_fail_without_a_toml_reader(self) -> None:
        names = unittest.TestLoader().getTestCaseNames(AttrVersionTest)
        self.assertGreater(len(names), 5)
        suite = unittest.TestSuite(AttrVersionTest(n) for n in names)
        result = unittest.TestResult()
        with mock.patch.object(sys.modules[__name__], "HAS_TOML", False):
            suite.run(result)
        self.assertEqual((len(result.failures), len(result.skipped), len(result.errors)), (len(names), 0, 0))
        self.assertIn("TOML を読む道具", result.failures[0][1])


if __name__ == "__main__":
    unittest.main()
