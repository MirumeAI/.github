#!/usr/bin/env python3
"""`release_bundle.py` が、 置いた束から載せる写しを作り（#684）、 Core の GitHub の Release の物を名前に頼らず sha256 で
束に戻し（#681）、 照らしに落ちたら何も作らず・置かずに止まることを確かめる（development-docs#621 の 621-3-a・621-4-a・
621-6-a・621-7-a）。

GitHub に出ない。 Release の代わりに手元の dir（`--from-dir`）か、 その dir を読む偽の Release（下書き・物の状態を
差し替える）を渡す。 gh を呼ぶ所は、 命令の並びだけを偽の `subprocess.run` で確かめる。 大きさと数の限りは、 小さい値を
差し込んで確かめる（大きなファイルを作らない）。 作る物は一時の dir の中だけ。

    fetch:  値が無い・違う・余分な物・足りない物・名前の替わった物・同じ sha256 の行・道の崩れた物・置き場が既にある
            （同じ・違う）・両方の置き場・前の名前の置き場の版・下書き・状態・空の物・限り・取る間の替わり・置いた後の権限・
            道を出さない
    verify: 記録と同じ・記録と違う・物の数・下書き・状態・空の物・どこにも置かない（落ちても）
    stage:  写し・ノート・命令の案（--verify-tag）・往復（verify と fetch）・束の照らしに落ちる各形・記録の値・main の記録・
            名前の重なりと特別な名前（GitHub が続く `.` を 1 つにした名前でも。 #729）・限りと空の物・識別の確かめに落ちる・
            出力の dir・写す間の替わり・gh を流さない・道を出さない・切り離す形と resume への案内（#728）
    resume: そろった下書き（公開の案）・足りない物がある下書き（足りない物だけを載せる案。 物の無い下書きも）・下書きが無い・
            同じタグの下書きが 2 つ・公開した物がある（下書きかが分からない物も）・stage の形でない下書き・載せ終えていない物・
            写しに無い物・大きさの違い・digest の違いと読めない digest（digest の無い物は大きさだけ）・同じ写しの物が 2 つ・
            GitHub の名前で重なる写し（名前の索引も）・stage の形でない写し（Release を読まない）・読む gh だけ・読めない一覧
            （#728）。
            gh は偽の `subprocess.run` で差し替え、 本物の GitHub に要求を送らない。 切り離す形は、 引数を書き出すだけの偽の
            gh を手元で流して、 ログに出力と終わりの行が書き足されることを確かめる
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

# 流す人の環境の GIT_ で始まる変数を外す（test_release_identity.py と同じ。 MirumeAI/.github#289）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import release_bundle as rb  # noqa: E402

mv = rb.mv
FAKE_ID = "zzfakecaseidentifier"  # 案件の名前の代わり（実在しない語）
IA, PDM = "gdm_inspection_engine", "gdm_inspection"
REPO_IA = "MirumeAI/GDM-inspection-engine"
TAG = "v0.27.0"
COMMIT = {IA: "1" * 40, PDM: "3" * 40}
TAG_OBJECT = {IA: "2" * 40, PDM: "4" * 40}
GIT_ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wheel_name(key: str, version: str) -> str:
    if key == IA:
        return f"mirumeai_gdm_inspection_engine-{version}-py3-none-any.whl"
    return f"mirumeai_gdm_inspection-{version}-cp312-cp312-linux_x86_64.whl"


def bundle_files(key: str = IA, tag: str = TAG) -> dict:
    """束の中の道 → 中身（`SHA256SUMS`・`release.json` のほか）。 dir を持ち、 名前に `+` のある wheel を含む。"""
    files = {f"wheelhouse/{wheel_name(key, tag[1:])}": f"core wheel {key}".encode(),
             "wheelhouse/torch-2.3.1+cu121-cp312-cp312-linux_x86_64.whl": b"torch bytes",
             "configs.template/a/b.yaml": b"x: 1\n",
             "contract/c-0.27.0-py3-none-any.whl": b"contract wheel"}
    if key == IA:
        files["requirements-web.lock"] = b"web lock\n"
        files["requirements-guard.lock"] = b"guard lock\n"
    return files


def sums_text(files: dict) -> bytes:
    return "".join(f"{sha(data)}  {rel}\n" for rel, data in sorted(files.items())).encode("utf-8")


def record_for(key: str, tag: str, files: dict, sums: bytes) -> dict:
    wheel = wheel_name(key, tag[1:])
    return {"schema_version": 1, "product": mv.CORES[key].lower(), "version": tag[1:], "tag": tag,
            "tag_object": TAG_OBJECT[key], "commit": COMMIT[key], "wheel": wheel,
            "wheel_sha256": sha(files[f"wheelhouse/{wheel}"]), "sha256sums_sha256": sha(sums), "files": len(files)}


def make_bundle(top: Path, key: str = IA, tag: str = TAG, files: "dict | None" = None, edit=None) -> dict:
    """束（`SHA256SUMS`・`release.json` と中身）を top に作り、 release.json の中身を返す。 edit は release.json を変える。"""
    files = bundle_files(key, tag) if files is None else files
    for rel, data in files.items():
        (top / rel).parent.mkdir(parents=True, exist_ok=True)
        (top / rel).write_bytes(data)
    sums = sums_text(files)
    (top / "SHA256SUMS").write_bytes(sums)
    rec = record_for(key, tag, files, sums)
    if edit:
        edit(rec)
    (top / "release.json").write_text(json.dumps(rec), encoding="utf-8")
    return rec


def to_assets(bundle: Path, out: Path, name=rb.upload_name) -> Path:
    """束を、 Release に載る形（写した名前の物と、 そのままの名前の SHA256SUMS・release.json）の平らな dir に写す。"""
    out.mkdir()
    for _sha, rel in rb.sums_lines((bundle / "SHA256SUMS").read_bytes()):
        shutil.copyfile(bundle / rel, out / name(rel))
    for special in ("SHA256SUMS", "release.json"):
        shutil.copyfile(bundle / special, out / special)
    return out


def versions_text(recs: dict, drop: "tuple[str, str] | None" = None) -> str:
    """versions.yaml（形の版 3）。 drop=(Core の鍵, 欄) の欄を書かない。"""
    lines = ["schema_version: 3"]
    for key in (IA, PDM):
        rec = recs[key]
        lines.append(f"{key}:")
        for field, value in (("repository", f"MirumeAI/{mv.CORES[key]}"), ("tag", rec["tag"]), ("commit", rec["commit"]),
                             ("sha256sums_sha256", rec["sha256sums_sha256"]), ("wheel_sha256", rec["wheel_sha256"])):
            if drop != (key, field):
                lines.append(f"  {field}: {value}")
    return "\n".join(lines) + "\n"


def tree_of(top: Path) -> dict:
    """dir の中の道 → 中身（dir は None）。"""
    return {p.relative_to(top).as_posix(): (None if p.is_dir() else p.read_bytes()) for p in sorted(top.rglob("*"))}


def run(argv: list) -> "tuple[int, str]":
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = rb.main(argv)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


class FakeRelease(rb.DirRelease):
    """手元の dir を読み、 Release の一覧（下書き・物の状態・大きさ）を差し替えられる偽の Release。 取った回数を数える。"""

    def __init__(self, src: Path, tag: str, edit=None) -> None:
        super().__init__(src, tag)
        self.edit = edit
        self.downloads = 0

    def meta(self) -> object:
        data = super().meta()
        if self.edit:
            self.edit(data)
        return data

    def download(self, dest: Path) -> None:
        self.downloads += 1
        super().download(dest)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.addCleanup(rb.thaw, Path(self.td.name))       # 権限を外した置き場を消せるように（後に登録した物が先に回る）
        self.root = Path(self.td.name)
        old = os.umask(0)                                   # 作る物の権限を流す人の umask に頼らずに確かめる
        self.addCleanup(os.umask, old)
        self.bundles = {}
        self.recs = {}
        for key in (IA, PDM):
            top = self.root / f"bundle-{key}"
            top.mkdir()
            self.recs[key] = make_bundle(top, key)
            self.bundles[key] = top

    def assets(self, key: str = IA, name=rb.upload_name, label: str = "") -> Path:
        return to_assets(self.bundles[key], self.root / f"assets-{key}{label}", name)


class NameAndMatchTest(Base):
    """名前の写し方と、 sha256 で道に戻す照らし（#684 と同じ 1 つの実装）。"""

    def got(self, top: Path) -> dict:
        return rb.collect(top)

    def test_names_are_written_with_letters_digits_and_three_marks(self) -> None:
        self.assertEqual(rb.upload_name("wheelhouse/torch-2.3.1+cu121-cp312-cp312-linux_x86_64.whl"),
                         "wheelhouse.torch-2.3.1.cu121-cp312-cp312-linux_x86_64.whl")
        self.assertEqual(rb.upload_name("configs.template/a/b.yaml"), "configs.template.a.b.yaml")
        self.assertEqual(rb.upload_name("a/.b"), "a..b")
        for rel in ("_x", "x-", ".b", "x/", "日本"):
            with self.subTest(rel=rel), self.assertRaises(rb.Fail):
                rb.upload_name(rel)

    def test_renamed_assets_go_back_to_their_paths_by_sha256(self) -> None:
        names = {}
        top = self.assets(name=lambda rel: names.setdefault(rel, f"renamed-{len(names)}.bin"))
        m = rb.match_assets(self.got(top), self.recs[IA]["sha256sums_sha256"])
        self.assertEqual(m.renamed, len(names))
        self.assertEqual(m.pairs, {rel: names[rel] for rel in names})
        m = rb.match_assets(self.got(self.assets(label="-same")), self.recs[IA]["sha256sums_sha256"])
        self.assertEqual(m.renamed, 0)

    def test_the_sums_must_be_the_anchor(self) -> None:
        with self.assertRaisesRegex(rb.Fail, "照らす値"):
            rb.match_assets(self.got(self.assets()), "0" * 64)

    def test_both_named_assets_are_needed(self) -> None:
        for special in ("SHA256SUMS", "release.json"):
            with self.subTest(special=special):
                top = self.assets(label=special)
                (top / special).unlink()
                with self.assertRaisesRegex(rb.Fail, "名前で取る物"):
                    rb.match_assets(self.got(top), self.recs[IA]["sha256sums_sha256"])

    def test_stray_missing_and_surplus_assets_are_counted(self) -> None:
        top = self.assets(label="stray")
        (top / "stray.bin").write_bytes(b"not in the sums")
        with self.assertRaisesRegex(rb.Fail, "どの行にも無い sha256 の物 1 個・足りない物 0 個・余る物 0 個"):
            rb.match_assets(self.got(top), self.recs[IA]["sha256sums_sha256"])
        top = self.assets(label="short")
        (top / "configs.template.a.b.yaml").unlink()
        with self.assertRaisesRegex(rb.Fail, "どの行にも無い sha256 の物 0 個・足りない物 1 個・余る物 0 個"):
            rb.match_assets(self.got(top), self.recs[IA]["sha256sums_sha256"])
        top = self.assets(label="over")
        shutil.copyfile(top / "configs.template.a.b.yaml", top / "copy.yaml")
        with self.assertRaisesRegex(rb.Fail, "どの行にも無い sha256 の物 0 個・足りない物 0 個・余る物 1 個"):
            rb.match_assets(self.got(top), self.recs[IA]["sha256sums_sha256"])

    def test_lines_with_the_same_sha256_need_as_many_assets(self) -> None:
        files = {**bundle_files(), "contract/dup1.txt": b"same", "contract/dup2.txt": b"same"}
        top = self.root / "dup"
        top.mkdir()
        rec = make_bundle(top, files=files)
        assets = to_assets(top, self.root / "dup-assets")
        m = rb.match_assets(self.got(assets), rec["sha256sums_sha256"])
        self.assertEqual({m.pairs["contract/dup1.txt"], m.pairs["contract/dup2.txt"]},
                         {"contract.dup1.txt", "contract.dup2.txt"})
        self.assertEqual(m.renamed, 0)
        (assets / "contract.dup2.txt").unlink()
        with self.assertRaisesRegex(rb.Fail, "足りない物 1 個"):
            rb.match_assets(self.got(assets), rec["sha256sums_sha256"])
        shutil.copyfile(assets / "contract.dup1.txt", assets / "a.txt")
        shutil.copyfile(assets / "contract.dup1.txt", assets / "b.txt")
        with self.assertRaisesRegex(rb.Fail, "余る物 1 個"):
            rb.match_assets(self.got(assets), rec["sha256sums_sha256"])

    def test_broken_paths_in_the_sums_are_refused(self) -> None:
        for bad in ("../evil", "/abs/evil", "a//evil", "./evil", "a/./evil", "a\\evil", "release.json", "SHA256SUMS"):
            with self.subTest(bad=bad), self.assertRaisesRegex(rb.Fail, "行目の形が違う"):
                rb.sums_lines(f"{'0' * 64}  {bad}\n".encode())
        with self.assertRaisesRegex(rb.Fail, "行目の形が違う"):
            rb.sums_lines(f"{'0' * 64}  a\n{'1' * 64}  a\n".encode())
        with self.assertRaisesRegex(rb.Fail, "行が無い"):
            rb.sums_lines(b"\n")


class FetchTest(Base):
    """案件のフォルダの wheelhouse/ に置く形（fetch）。"""

    def setUp(self) -> None:
        super().setUp()
        self.case = self.root / f"{FAKE_ID}-case"
        self.repo = self.case / f"customer-{FAKE_ID}"
        self.repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, env=GIT_ENV, capture_output=True)
        self.write_versions()

    def write_versions(self, drop=None, recs=None) -> None:
        (self.repo / "versions.yaml").write_text(versions_text(recs or self.recs, drop), encoding="utf-8")

    def fetch(self, *extra: str, source=None) -> "tuple[int, str]":
        argv = ["fetch", "--repo", str(self.repo), *extra]
        if source is None:
            return run(argv)
        with mock.patch.object(rb, "open_source", lambda a, key, tag: source[key] if isinstance(source, dict) else source):
            return run(argv)

    def placed(self, key: str = IA, place: "str | None" = None) -> Path:
        return self.case / "wheelhouse" / (place or mv.BUNDLE_DIRS[key][0]) / TAG

    def assert_nothing_placed(self, out: str) -> None:
        self.assertFalse((self.case / "wheelhouse").exists(), out)

    def test_it_places_the_checked_bundle_and_removes_write_and_others(self) -> None:
        code, out = self.fetch("--core", IA, "--from-dir", str(self.assets()))
        self.assertEqual(code, 0, out)
        dest = self.placed()
        self.assertEqual(tree_of(dest), tree_of(self.bundles[IA]))
        for path in [dest, *dest.rglob("*")]:
            mode = stat.S_IMODE(os.lstat(path).st_mode)
            self.assertEqual(mode & 0o222, 0, path.name)    # 書き込みの権限を外した
            self.assertEqual(mode & 0o007, 0, path.name)    # others の権限を外した
            self.assertTrue(mode & 0o400, path.name)
        self.assertEqual(sorted(p.name for p in (self.case / "wheelhouse").iterdir()), ["gdm-inspection-engine"])
        self.assertIn(f"SHA256SUMS の sha256 {self.recs[IA]['sha256sums_sha256']}", out)
        self.assertIn("名前が写し方と違う物 0 個", out)
        self.assertIn("OK:", out)
        self.assertNotIn(FAKE_ID, out)
        self.assertNotIn(str(self.root), out)

    def test_both_cores_are_fetched_by_default(self) -> None:
        src = {key: FakeRelease(self.assets(key), TAG) for key in (IA, PDM)}
        code, out = self.fetch(source=src)
        self.assertEqual(code, 0, out)
        for key in (IA, PDM):
            self.assertEqual(tree_of(self.placed(key)), tree_of(self.bundles[key]))

    def test_renamed_assets_are_placed_by_sha256_and_counted(self) -> None:
        names = {}
        top = self.assets(name=lambda rel: names.setdefault(rel, f"asset{len(names)}.bin"))
        code, out = self.fetch("--core", IA, "--from-dir", str(top))
        self.assertEqual(code, 0, out)
        self.assertEqual(tree_of(self.placed()), tree_of(self.bundles[IA]))
        self.assertIn(f"名前が写し方と違う物 {len(names)} 個", out)

    def test_a_missing_value_stops_before_reading_the_release(self) -> None:
        for field in ("tag", "commit", "sha256sums_sha256", "wheel_sha256"):
            with self.subTest(field=field):
                self.write_versions(drop=(IA, field))
                src = FakeRelease(self.assets(label=field), TAG)
                with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
                    code, out = run(["fetch", "--repo", str(self.repo), "--core", IA])
                self.assertEqual(code, 1, out)
                self.assertIn(field, out)
                self.assertEqual(src.downloads, 0)
                self.assert_nothing_placed(out)

    def test_wrong_values_place_nothing(self) -> None:
        cases = {
            "sums": lambda r: r.update(sha256sums_sha256="0" * 64),
            "commit": lambda r: r.update(commit="9" * 40),
            "wheel": lambda r: r.update(wheel_sha256="0" * 64),
            "tag": lambda r: r.update(tag="v0.28.0"),
        }
        for label, edit in cases.items():
            with self.subTest(label=label):
                recs = {key: dict(rec) for key, rec in self.recs.items()}
                edit(recs[IA])
                self.write_versions(recs=recs)
                code, out = self.fetch("--core", IA, "--from-dir", str(self.assets(label=label)))
                self.assertEqual(code, 1, out)
                self.assert_nothing_placed(out)
                self.assertNotIn(FAKE_ID, out)

    def test_a_release_json_that_differs_places_nothing(self) -> None:
        top = self.root / "other"
        top.mkdir()
        rec = make_bundle(top, edit=lambda r: r.update(commit="9" * 40))
        recs = {**self.recs, IA: rec}
        self.write_versions(recs={**recs, IA: {**rec, "commit": COMMIT[IA]}})
        real, moved = os.rename, []

        def rename(src, dst, *args, **kw):
            moved.append(Path(dst))
            return real(src, dst, *args, **kw)

        with mock.patch.object(rb.os, "rename", rename):
            code, out = self.fetch("--core", IA, "--from-dir", str(to_assets(top, self.root / "other-assets")))
        self.assertEqual(code, 1, out)
        self.assertIn("release.json", out)
        self.assertTrue(moved)                                   # 一時の置き場には並べた
        self.assertNotIn(self.placed(), moved)                   # 置き場へは名前を替えていない（置く前に照らした）
        self.assert_nothing_placed(out)
        self.assertNotIn(FAKE_ID, out)

    def test_a_link_among_the_assets_places_nothing(self) -> None:
        top = self.assets(label="link")
        os.symlink(top / "requirements-web.lock", top / "link.lock")
        code, out = self.fetch("--core", IA, "--from-dir", str(top))
        self.assertEqual(code, 1, out)
        self.assertIn("普通のファイルでない物", out)
        self.assert_nothing_placed(out)

    def test_a_linked_wheelhouse_is_not_written(self) -> None:
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        (self.case / "wheelhouse").symlink_to(elsewhere)
        code, out = self.fetch("--core", IA, "--from-dir", str(self.assets()))
        self.assertEqual(code, 1, out)
        self.assertIn("リンク", out)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_the_repo_must_be_inside_the_case(self) -> None:
        shutil.rmtree(self.repo / ".git")
        outside = self.root / "outside.git"
        subprocess.run(["git", "init", "-q", "--separate-git-dir", str(outside), str(self.repo)], check=True,
                       env=GIT_ENV, capture_output=True)
        with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
            code, out = self.fetch("--core", IA)
        self.assertEqual(code, 1, out)
        self.assert_nothing_placed(out)
        self.assertNotIn(FAKE_ID, out)

    def test_extra_and_missing_assets_place_nothing(self) -> None:
        top = self.assets(label="extra")
        (top / "extra.bin").write_bytes(b"extra")
        code, out = self.fetch("--core", IA, "--from-dir", str(top))
        self.assertEqual(code, 1, out)
        self.assertIn("どの行にも無い sha256 の物 1 個", out)
        self.assert_nothing_placed(out)
        top = self.assets(label="missing")
        (top / "requirements-web.lock").unlink()
        code, out = self.fetch("--core", IA, "--from-dir", str(top))
        self.assertEqual(code, 1, out)
        self.assertIn("足りない物 1 個", out)
        self.assert_nothing_placed(out)

    def test_a_broken_path_places_nothing_anywhere(self) -> None:
        files = bundle_files()
        top = self.root / "broken"
        top.mkdir()
        for rel, data in files.items():
            (top / rb.upload_name(rel)).write_bytes(data)
        (top / "evil").write_bytes(b"evil")
        sums = sums_text(files) + f"{sha(b'evil')}  ../evil\n".encode()
        (top / "SHA256SUMS").write_bytes(sums)
        rec = record_for(IA, TAG, files, sums)
        (top / "release.json").write_text(json.dumps(rec), encoding="utf-8")
        self.write_versions(recs={**self.recs, IA: rec})
        code, out = self.fetch("--core", IA, "--from-dir", str(top))
        self.assertEqual(code, 1, out)
        self.assertIn("行目の形が違う", out)
        self.assert_nothing_placed(out)
        self.assertFalse((self.case / "evil").exists())

    def test_an_existing_place_is_only_checked(self) -> None:
        dest = self.placed()
        shutil.copytree(self.bundles[IA], dest)
        before = tree_of(dest)
        with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
            code, out = self.fetch("--core", IA)
        self.assertEqual(code, 0, out)
        self.assertIn("既にあり", out)
        self.assertEqual(tree_of(dest), before)
        (dest / "configs.template" / "a" / "b.yaml").write_bytes(b"x: 2\n")
        before = tree_of(dest)
        with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
            code, out = self.fetch("--core", IA)
        self.assertEqual(code, 1, out)
        self.assertEqual(tree_of(dest), before)
        self.assertNotIn(FAKE_ID, out)

    def test_both_places_stop(self) -> None:
        for place in mv.BUNDLE_DIRS[IA]:
            shutil.copytree(self.bundles[IA], self.placed(place=place))
        with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
            code, out = self.fetch("--core", IA)
        self.assertEqual(code, 1, out)
        self.assertIn("両方", out)

    def test_a_version_of_the_former_places_is_not_placed(self) -> None:
        top = self.root / "old"
        top.mkdir()
        rec = make_bundle(top, tag="v0.10.0")
        self.write_versions(recs={**self.recs, IA: rec})
        with mock.patch.object(rb, "open_source", side_effect=AssertionError("Release を読んだ")):
            code, out = self.fetch("--core", IA)
        self.assertEqual(code, 1, out)
        self.assertIn("前の名前の置き場の版", out)
        self.assert_nothing_placed(out)

    def test_a_draft_an_open_or_an_empty_asset_stops_before_downloading(self) -> None:
        def state(m):
            m["assets"][0]["state"] = "open"

        def empty(m):
            m["assets"][0]["size"] = 0

        cases = {"draft": lambda m: m.update(isDraft=True), "unknown draft": lambda m: m.pop("isDraft"),
                 "state": state, "empty": empty, "tag": lambda m: m.update(tagName="v0.26.0"),
                 "no assets": lambda m: m.update(assets=[])}
        for label, edit in cases.items():
            with self.subTest(label=label):
                src = FakeRelease(self.assets(label=label.replace(" ", "-")), TAG, edit)
                code, out = self.fetch("--core", IA, source=src)
                self.assertEqual(code, 1, out)
                self.assertEqual(src.downloads, 0)
                self.assert_nothing_placed(out)

    def test_the_limits_stop_before_downloading(self) -> None:
        src = FakeRelease(self.assets(label="size"), TAG)
        biggest = max(x["size"] for x in src.meta()["assets"])
        with mock.patch.object(rb, "MAX_SIZE", biggest):
            code, out = self.fetch("--core", IA, source=src)
        self.assertEqual(code, 1, out)
        self.assertIn("限りの大きさ", out)
        with mock.patch.object(rb, "MAX_SIZE", biggest + 1):
            code, out = self.fetch("--core", IA, source=FakeRelease(self.assets(label="size-ok"), TAG))
        self.assertEqual(code, 0, out)
        remove = self.placed()
        rb.remove(remove)
        n = len(src.meta()["assets"])
        with mock.patch.object(rb, "MAX_COUNT", n - 1):
            code, out = self.fetch("--core", IA, source=src)
        self.assertEqual(code, 1, out)
        self.assertIn(f"限りの {n - 1} 個", out)
        self.assertEqual(src.downloads, 0)
        with mock.patch.object(rb, "MAX_COUNT", n):
            code, out = self.fetch("--core", IA, source=FakeRelease(self.assets(label="count-ok"), TAG))
        self.assertEqual(code, 0, out)

    def test_assets_that_change_while_downloading_place_nothing(self) -> None:
        src = FakeRelease(self.assets(label="change"), TAG)
        meta = src.meta()

        def grown(dest: Path) -> None:
            rb.DirRelease.download(src, dest)
            (dest / "late.bin").write_bytes(b"late")

        with mock.patch.object(src, "meta", lambda: meta), mock.patch.object(src, "download", grown):
            code, out = self.fetch("--core", IA, source=src)
        self.assertEqual(code, 1, out)
        self.assertIn("取る前に読んだ", out)
        self.assert_nothing_placed(out)

    def test_a_failed_check_at_the_place_removes_what_was_placed(self) -> None:
        real = mv.release_side
        calls = []

        def second_fails(case, key, sel):
            calls.append(case)
            if len(calls) == 2:
                raise mv.Stop(f"置いた所の照らしに落ちた: {case}")
            return real(case, key, sel)

        with mock.patch.object(mv, "release_side", second_fails):
            code, out = self.fetch("--core", IA, "--from-dir", str(self.assets()))
        self.assertEqual(code, 1, out)
        self.assertEqual(calls[1], self.case)
        self.assert_nothing_placed(out)
        self.assertNotIn(FAKE_ID, out)
        self.assertIn("<案件のフォルダ>", out)

    def test_from_dir_needs_one_core(self) -> None:
        code, out = self.fetch("--from-dir", str(self.assets()))
        self.assertEqual(code, 2, out)


class VerifyTest(Base):
    """載せた後に取り直して記録と照らす形（verify。 どこにも置かない）。"""

    def setUp(self) -> None:
        super().setUp()
        self.records = self.root / "releases"
        self.records.mkdir()
        self.record = self.records / f"{TAG}.json"
        self.write_record(dict(self.recs[IA], storage=f"wheelhouse/gdm-inspection-engine/{TAG}/"))
        self.work = self.root / "work"
        self.work.mkdir()

    def write_record(self, rec: dict) -> None:
        self.record.write_text(json.dumps(rec), encoding="utf-8")

    def verify(self, *extra: str, source=None) -> "tuple[int, str]":
        argv = ["verify", "--core", IA, "--tag", TAG, "--record", str(self.record), "--work", str(self.work), *extra]
        if source is None:
            return run(argv)
        with mock.patch.object(rb, "open_source", lambda a, key, tag: source):
            return run(argv)

    def assert_left_nothing(self) -> None:
        self.assertEqual(list(self.work.iterdir()), [])

    def test_the_release_that_matches_the_record_passes_and_nothing_is_kept(self) -> None:
        code, out = self.verify("--from-dir", str(self.assets()))
        self.assertEqual(code, 0, out)
        n = self.recs[IA]["files"] + 2
        self.assertIn(f"tag={TAG}\nassets={n}\nsha256sums_sha256={self.recs[IA]['sha256sums_sha256']}\nrenamed=0\n", out)
        self.assertIn("OK:", out)
        self.assert_left_nothing()
        self.assertNotIn(str(self.root), out)

    def test_a_release_json_that_differs_from_the_record_fails(self) -> None:
        for key, value in (("tag_object", "9" * 40), ("files", True), ("wheel", "x.whl")):
            with self.subTest(key=key):
                top = self.root / f"other-{key}"
                top.mkdir()
                make_bundle(top, edit=lambda r: r.update({key: value}))
                code, out = self.verify("--from-dir", str(to_assets(top, self.root / f"other-assets-{key}")))
                self.assertEqual(code, 1, out)
                self.assertIn(key, out)
                self.assert_left_nothing()

    def test_the_record_values_are_the_anchor(self) -> None:
        cases = {"sha256sums_sha256": "0" * 64, "wheel_sha256": "0" * 64}
        for key, value in cases.items():
            with self.subTest(key=key):
                self.write_record(dict(self.recs[IA], **{key: value}))
                code, out = self.verify("--from-dir", str(self.assets(label=key)))
                self.assertEqual(code, 1, out)
                self.assert_left_nothing()
        self.write_record(dict(self.recs[IA], files=self.recs[IA]["files"] + 1))
        src = FakeRelease(self.assets(label="files"), TAG)
        code, out = self.verify(source=src)
        self.assertEqual(code, 1, out)
        self.assertIn("Release の物の数", out)
        self.assertEqual(src.downloads, 0)                       # 数は取る前に照らす
        self.write_record({k: v for k, v in self.recs[IA].items() if k != "wheel_sha256"})
        code, out = self.verify("--from-dir", str(self.assets(label="no-wheel")))
        self.assertEqual(code, 1, out)
        self.assertIn("記録に配布物", out)

    def test_the_wheel_line_must_have_the_wheel_sha256(self) -> None:
        top = self.root / "wheel-line"
        top.mkdir()
        rec = make_bundle(top, edit=lambda r: r.update(wheel_sha256="0" * 64))   # release.json と記録は同じ値で、 行と違う
        self.write_record(rec)
        code, out = self.verify("--from-dir", str(to_assets(top, self.root / "wheel-line-assets")))
        self.assertEqual(code, 1, out)
        self.assertIn("本体の wheel の行", out)
        self.assert_left_nothing()

    def test_values_of_another_type_differ(self) -> None:
        files = {f"wheelhouse/{wheel_name(IA, TAG[1:])}": b"only the wheel"}
        top = self.root / "one"
        top.mkdir()
        rec = make_bundle(top, files=files)
        self.assertEqual(rec["files"], 1)
        self.write_record(rec)
        other = self.root / "one-bool"
        other.mkdir()
        make_bundle(other, files=files, edit=lambda r: r.update(files=True))
        sums = (top / "SHA256SUMS").read_bytes()
        self.assertEqual((other / "SHA256SUMS").read_bytes(), sums)
        code, out = self.verify("--from-dir", str(to_assets(other, self.root / "one-bool-assets")))
        self.assertEqual(code, 1, out)
        self.assertIn("files", out)
        code, out = self.verify("--from-dir", str(to_assets(top, self.root / "one-assets")))
        self.assertEqual(code, 0, out)

    def test_extra_assets_fail_even_with_the_same_count(self) -> None:
        top = self.assets(label="swap")
        (top / "configs.template.a.b.yaml").unlink()
        (top / "other.bin").write_bytes(b"other")
        code, out = self.verify("--from-dir", str(top))
        self.assertEqual(code, 1, out)
        self.assertIn("どの行にも無い sha256 の物 1 個・足りない物 1 個", out)
        self.assert_left_nothing()

    def test_a_draft_an_open_or_an_empty_asset_fails(self) -> None:
        def state(m):
            m["assets"][-1]["state"] = "starter"

        def empty(m):
            m["assets"][-1]["size"] = 0

        for label, edit in {"draft": lambda m: m.update(isDraft=True), "state": state, "empty": empty}.items():
            with self.subTest(label=label):
                src = FakeRelease(self.assets(label=label), TAG, edit)
                code, out = self.verify(source=src)
                self.assertEqual(code, 1, out)
                self.assertEqual(src.downloads, 0)

    def test_the_tag_must_be_the_record(self) -> None:
        code, out = run(["verify", "--core", IA, "--tag", "v0.26.0", "--record", str(self.record),
                         "--from-dir", str(self.assets())])
        self.assertEqual(code, 1, out)
        code, out = run(["verify", "--core", IA, "--tag", "0.27.0", "--record", str(self.record),
                         "--from-dir", str(self.assets(label="2"))])
        self.assertEqual(code, 2, out)


class StageTest(Base):
    """置いた束から、 載せる写し・ノート・命令の案を作る形（stage。 #684）。 Core の clone は一時の Repository で、 版の出どころ
    （VERSION）・注釈つきのタグ・main の木の記録を持つ（タグは試験の中で作る）。 束と出力の dir の道には案件の名前の代わりを
    入れ、 出力に出ないことを照らす。"""

    def setUp(self) -> None:
        super().setUp()
        self.core = self.root / "core"
        self.core.mkdir()
        self.git_env = {**GIT_ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        self.git("init", "-q", "-b", "main")
        (self.core / "VERSION").write_text(TAG[1:] + "\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "release")
        self.git("tag", "-a", TAG, "-m", "release")
        self.ids = {"tag_object": self.git("rev-parse", f"refs/tags/{TAG}"), "commit": self.git("rev-parse", "HEAD")}
        self.records = self.core / "releases"
        self.record = self.records / f"{TAG}.json"
        self.out = self.root / f"{FAKE_ID}-out"
        self.bundle = self.prepare()

    def git(self, *args: str) -> str:
        r = subprocess.run(["git", "-C", str(self.core), *args], capture_output=True, text=True, env=self.git_env,
                           check=True)
        return r.stdout.strip()

    def prepare(self, key: str = IA, files: "dict | None" = None, label: str = "", edit=None) -> Path:
        """束（タグの tag object と commit を持つ）と、 その記録を main の木に置く（記録の PR の merge の後の形）。"""
        top = self.root / f"{FAKE_ID}-bundle{label}"
        top.mkdir()
        rel = make_bundle(top, key, files=files, edit=lambda r: r.update(self.ids))
        self.rec = dict(rel, storage=f"wheelhouse/{mv.BUNDLE_DIRS[key][0]}/{TAG}/")
        if edit:
            edit(self.rec)
        self.records.mkdir(exist_ok=True)
        self.record.write_text(json.dumps(self.rec), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"record{label}")
        return top

    def stage(self, *extra: str, key: str = IA, bundle: "Path | None" = None, out: "Path | None" = None,
              record: "Path | None" = None) -> "tuple[int, str]":
        return run(["stage", "--core", key, "--tag", TAG, "--bundle", str(bundle or self.bundle),
                    "--core-repo", str(self.core), "--records-dir", str(self.records), "--record", str(record or self.record),
                    "--version-source", "VERSION", "--first-version", "0.3.0", "--main-ref", "main",
                    "--out", str(out or self.out), *extra])

    def copy_bundle(self, label: str) -> Path:
        top = self.root / f"{FAKE_ID}-bundle-{label}"
        shutil.copytree(self.bundle, top, symlinks=True)
        return top

    def modes(self, top: Path) -> dict:
        return {p.relative_to(top).as_posix(): stat.S_IMODE(os.lstat(p).st_mode) for p in [top, *top.rglob("*")]}

    def assert_made_nothing(self, code: int, out: str, bundle: "Path | None" = None, before: "dict | None" = None) -> None:
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.lexists(self.out), out)
        if bundle is not None and before is not None:
            self.assertEqual(tree_of(bundle), before)
        self.assertNotIn(FAKE_ID, out)
        self.assertNotIn(str(self.root), out)

    def plan_of(self, out: str) -> "list[str]":
        lines = out.splitlines()
        return shlex.split(lines[lines.index(next(x for x in lines if x.startswith("命令の案"))) + 1])

    def test_it_makes_the_copies_the_notes_and_the_plan(self) -> None:
        before, modes = tree_of(self.bundle), self.modes(self.bundle)
        code, out = self.stage()
        self.assertEqual(code, 0, out)
        self.assertEqual(tree_of(self.bundle), before)                     # 正本の束は読むだけ
        self.assertEqual(self.modes(self.bundle), modes)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["assets", "notes.md"])
        lines = rb.sums_lines((self.bundle / "SHA256SUMS").read_bytes())
        names = ["SHA256SUMS", "release.json", *[rb.upload_name(rel) for _sha, rel in lines]]
        house = self.out / "assets"
        self.assertEqual(sorted(p.name for p in house.iterdir()), sorted(names))
        for sha256, rel in lines:
            copy = house / rb.upload_name(rel)
            self.assertFalse(copy.is_symlink())
            self.assertEqual(sha(copy.read_bytes()), sha256)
        for special in ("SHA256SUMS", "release.json"):
            self.assertEqual((house / special).read_bytes(), (self.bundle / special).read_bytes())
        self.assertIn("wheelhouse.torch-2.3.1.cu121-cp312-cp312-linux_x86_64.whl", names)   # `/` と `+` を `.` に
        self.assertEqual(stat.S_IMODE(os.lstat(self.out).st_mode) & 0o777, 0o700)       # 群の setgid は受け継ぎうる
        self.assertEqual(stat.S_IMODE(os.lstat(house).st_mode) & 0o777, 0o700)
        for path in [*house.iterdir(), self.out / "notes.md"]:
            self.assertEqual(stat.S_IMODE(os.lstat(path).st_mode), 0o600, path.name)
        notes = (self.out / "notes.md").read_text(encoding="utf-8")
        self.assertIn(f"- tag: {TAG}", notes)
        self.assertIn("- product: GDM-inspection-engine", notes)
        self.assertIn(f"- tag object: {self.ids['tag_object']}", notes)
        self.assertIn(f"SHA256SUMS の sha256 {self.rec['sha256sums_sha256']}・ファイルの数 {self.rec['files']}", notes)
        self.assertNotIn(FAKE_ID, notes)
        total = sum((house / n).stat().st_size for n in names)
        for line in (f"assets={len(names)}", f"total_size={total}", f"sha256sums_sha256={self.rec['sha256sums_sha256']}"):
            self.assertIn(line, out.splitlines())
        want = ["gh", "release", "create", TAG, "--repo", "MirumeAI/GDM-inspection-engine", "--verify-tag",
                "--title", f"Product Release {TAG}", "--notes-file", "notes.md", *[f"assets/{n}" for n in names]]
        self.assertEqual(self.plan_of(out), want)
        self.assertNotIn(FAKE_ID, out)
        self.assertNotIn(str(self.root), out)

    def test_the_judging_side_names_its_own_repository(self) -> None:
        bundle = self.prepare(PDM, label="-pdm")
        code, out = self.stage(key=PDM, bundle=bundle)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.plan_of(out)[4:6], ["--repo", "MirumeAI/GDM-inspection"])

    def test_the_copies_go_back_through_verify_and_fetch(self) -> None:
        code, out = self.stage()
        self.assertEqual(code, 0, out)
        work = self.root / "work"
        work.mkdir()
        code, out = run(["verify", "--core", IA, "--tag", TAG, "--record", str(self.record), "--work", str(work),
                         "--from-dir", str(self.out / "assets")])
        self.assertEqual(code, 0, out)
        self.assertIn("renamed=0", out.splitlines())
        case = self.root / "case"
        repo = case / "customer"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=GIT_ENV, capture_output=True)
        (repo / "versions.yaml").write_text(versions_text({IA: self.rec, PDM: self.recs[PDM]}), encoding="utf-8")
        code, out = run(["fetch", "--repo", str(repo), "--core", IA, "--from-dir", str(self.out / "assets")])
        self.assertEqual(code, 0, out)
        self.assertEqual(tree_of(case / "wheelhouse" / "gdm-inspection-engine" / TAG), tree_of(self.bundle))

    def test_a_bundle_that_fails_the_checks_makes_nothing(self) -> None:
        def write(rel: str, data: bytes):
            return lambda top: (top / rel).write_bytes(data)

        def link(top: Path) -> None:
            (top / "wheelhouse" / "link.whl").symlink_to(top / "contract" / "c-0.27.0-py3-none-any.whl")

        def sums_line(text: str):
            return lambda top: (top / "SHA256SUMS").write_bytes((top / "SHA256SUMS").read_bytes() + text.encode())

        def release_json(**over):
            def edit(top: Path) -> None:
                data = json.loads((top / "release.json").read_text(encoding="utf-8"))
                data.update(over)
                (top / "release.json").write_text(json.dumps(data), encoding="utf-8")
            return edit

        cases = {
            "extra": (write("extra.txt", b"not listed"), "載っていない"),
            "missing": (lambda top: (top / "configs.template" / "a" / "b.yaml").unlink(), "ありません"),
            "changed": (write("contract/c-0.27.0-py3-none-any.whl", b"other bytes"), "sha256"),
            "link": (link, "リンク"),
            "parent": (sums_line(f"{'0' * 64}  ../evil\n"), "行目の形"),
            "empty-dir": (lambda top: (top / "emptydir" / "inner").mkdir(parents=True), "載った物を持たない dir が 2 個"),
            "release.json": (release_json(tag_object="9" * 40), "tag_object"),
            "release.json-type": (release_json(files=float(self.rec["files"])), "files"),
        }
        for label, (edit, said) in cases.items():
            with self.subTest(label=label):
                top = self.copy_bundle(label)
                edit(top)
                before = tree_of(top)
                code, out = self.stage(bundle=top)
                self.assert_made_nothing(code, out, top, before)
                self.assertIn(said, out)

    def test_the_record_values_are_the_anchor(self) -> None:
        cases = {
            "sums": (lambda r: r.update(sha256sums_sha256="0" * 64), "束の SHA256SUMS の sha256"),
            "files": (lambda r: r.update(files=r["files"] + 1), "行の数"),
        }
        for label, (edit, said) in cases.items():
            with self.subTest(label=label):
                bundle = self.prepare(label=f"-{label}", edit=edit)
                code, out = self.stage(bundle=bundle)
                self.assert_made_nothing(code, out)
                self.assertIn(said, out)

    def test_the_wheel_line_must_have_the_wheel_sha256(self) -> None:
        def edit(r: dict) -> None:
            r["wheel_sha256"] = "0" * 64
        bundle = self.prepare(label="-wheel", edit=edit)
        data = json.loads((bundle / "release.json").read_text(encoding="utf-8"))
        edit(data)
        (bundle / "release.json").write_text(json.dumps(data), encoding="utf-8")
        code, out = self.stage(bundle=bundle)
        self.assert_made_nothing(code, out)
        self.assertIn("本体の wheel の行", out)

    def test_the_record_must_be_the_record_of_main(self) -> None:
        self.record.write_text(json.dumps(dict(self.rec, note="not merged")), encoding="utf-8")
        code, out = self.stage()
        self.assert_made_nothing(code, out)
        self.assertIn("の木の記録と違う", out)
        self.git("checkout", "-q", "--", "releases")
        other = self.root / "elsewhere"
        other.mkdir()
        shutil.copyfile(self.record, other / self.record.name)
        code, out = self.stage(record=other / self.record.name)
        self.assertEqual(code, 2, out)
        self.assertFalse(os.path.lexists(self.out))
        another = self.records / "v0.28.0.json"
        another.write_text(json.dumps(dict(self.rec, tag="v0.28.0", version="0.28.0")), encoding="utf-8")
        code, out = self.stage(record=another)
        self.assert_made_nothing(code, out)
        self.assertIn("照らすタグと違う", out)
        code, out = self.stage("--main-ref=-x")                                   # 値として渡る形（git の旗にしない）
        self.assertEqual(code, 2, out)
        code, out = self.stage("--main-ref", "HEAD~1")                 # 記録の PR の merge の前の木
        self.assert_made_nothing(code, out)
        self.assertIn("の木に記録", out)

    def test_names_that_clash_or_match_the_special_names_make_nothing(self) -> None:
        z = "0" * 64
        for lines, said in (([(z, "a/b.txt"), (z, "a.b.txt")], "重なる"),
                            ([(z, "a/B.txt"), (z, "A.b.txt")], "重なる"),
                            ([(z, "sha256sums")], "SHA256SUMS か release.json と同じ"),
                            ([(z, "Release/JSON")], "SHA256SUMS か release.json と同じ"),
                            ([(z, "_a/x")], "頭か終わり")):
            with self.subTest(lines=lines), self.assertRaisesRegex(rb.Fail, said):
                rb.upload_names(lines, TAG)
        rows = rb.upload_names([(z, "a/b+c.whl")], TAG)
        self.assertEqual(rows, [("", "SHA256SUMS", "SHA256SUMS"), ("", "release.json", "release.json"),
                                (z, "a/b+c.whl", "a.b.c.whl")])
        files = {**bundle_files(), "contract/x.txt": b"one", "contract.x.txt": b"two"}
        bundle = self.prepare(files=files, label="-clash")
        before = tree_of(bundle)
        code, out = self.stage(bundle=bundle)
        self.assert_made_nothing(code, out, bundle, before)
        self.assertIn("重なる", out)

    def test_names_that_github_would_make_the_same_make_nothing(self) -> None:
        """GitHub は載せた物の名前の続く `.` を 1 つにする（#729）。 写した名前が続く `.` の数だけ違う物と、 GitHub の名前で
        SHA256SUMS か release.json と同じになる物は、 写しを作らずに止める。 重ならない物は、 写した名前のまま通る。"""
        z = "0" * 64
        for lines, said in (([(z, "x/.y"), (z, "x.y")], "ほかの物と重なる物 1 個"),          # x..y と x.y
                            ([(z, "x.y"), (z, "x/.y")], "ほかの物と重なる物 1 個"),          # 並びが逆でも
                            ([(z, "x/..y"), (z, "x/.y")], "ほかの物と重なる物 1 個"),        # x...y と x..y
                            ([(z, "X/.Y"), (z, "x.y")], "ほかの物と重なる物 1 個"),          # 大文字と小文字も
                            ([(z, "release/.json")], "SHA256SUMS か release.json と同じになる物 1 個"),
                            ([(z, "Release/..JSON")], "SHA256SUMS か release.json と同じになる物 1 個")):
            with self.subTest(lines=lines), self.assertRaisesRegex(rb.Fail, said):
                rb.upload_names(lines, TAG)
        rows = rb.upload_names([(z, "x/.y"), (z, "x.z"), (z, "y/.x")], TAG)
        self.assertEqual([name for _sha, _rel, name in rows[2:]], ["x..y", "x.z", "y..x"])
        files = {**bundle_files(), "contract/.x.txt": b"one"}                      # 重ならない物は通る
        bundle = self.prepare(files=files, label="-dots")
        code, out = self.stage(bundle=bundle)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.out / "assets" / "contract..x.txt").is_file())
        rb.remove(self.out)
        files = {**files, "contract.x.txt": b"two"}                                 # contract..x.txt と contract.x.txt
        bundle = self.prepare(files=files, label="-dots-clash")
        before = tree_of(bundle)
        code, out = self.stage(bundle=bundle)
        self.assert_made_nothing(code, out, bundle, before)
        self.assertIn("ほかの物と重なる物 1 個", out)
        self.assertIn("GitHub が続く `.` を 1 つにした名前でも", out)

    def test_the_limits_and_empty_files_make_nothing(self) -> None:
        count = self.rec["files"] + 2
        biggest = max(p.stat().st_size for p in self.bundle.rglob("*") if p.is_file())
        for label, patch, ok in (("count", {"MAX_COUNT": count - 1}, False), ("count-edge", {"MAX_COUNT": count}, True),
                                 ("size", {"MAX_SIZE": biggest}, False), ("size-edge", {"MAX_SIZE": biggest + 1}, True)):
            with self.subTest(label=label):
                with mock.patch.multiple(rb, **patch):
                    code, out = self.stage()
                if ok:
                    self.assertEqual(code, 0, out)
                    rb.remove(self.out)
                else:
                    self.assert_made_nothing(code, out)
                    self.assertIn("限り", out)
        bundle = self.prepare(files={**bundle_files(), "contract/empty.txt": b""}, label="-empty")
        code, out = self.stage(bundle=bundle)
        self.assert_made_nothing(code, out)
        self.assertIn("空の物 1 個", out)

    def test_a_failing_identity_check_makes_nothing(self) -> None:
        code, out = self.stage("--first-version", "0.28.0")
        self.assert_made_nothing(code, out)
        self.assertIn("識別の確かめ", out)
        code, out = self.stage("--version-source", "pyproject")
        self.assert_made_nothing(code, out)
        real = subprocess.run

        def no_ok_line(argv, **kw):
            if "release_identity_check.py" in str(argv[2:3]):
                Path(argv[argv.index("--notes-out") + 1]).write_text("notes\n", encoding="utf-8")
                return subprocess.CompletedProcess(argv, 0, "tag=v0.27.0\n", "")
            return real(argv, **kw)

        with mock.patch.object(rb.subprocess, "run", no_ok_line):
            code, out = self.stage()
        self.assert_made_nothing(code, out)

    def test_an_existing_out_or_an_out_inside_the_bundle_is_refused(self) -> None:
        self.out.mkdir()
        (self.out / "keep.txt").write_text("keep", encoding="utf-8")
        code, out = self.stage()
        self.assertEqual(code, 1, out)
        self.assertIn("既にある", out)
        self.assertEqual((self.out / "keep.txt").read_text(encoding="utf-8"), "keep")
        before = tree_of(self.bundle)
        code, out = self.stage(out=self.bundle / "wheelhouse" / "out")
        self.assertEqual(code, 1, out)
        self.assertEqual(tree_of(self.bundle), before)
        self.assertIn("束の中", out)
        code, out = self.stage(out=self.root / "no-parent" / "out")
        self.assertEqual(code, 1, out)

    def test_copies_that_differ_or_a_link_swapped_in_make_nothing(self) -> None:
        real_copy = shutil.copyfile

        def bad_copy(src, dst, **kw):
            real_copy(src, dst, **kw)
            if Path(dst).name == "configs.template.a.b.yaml":
                Path(dst).write_bytes(b"changed while copying")

        with mock.patch.object(rb.shutil, "copyfile", bad_copy):
            code, out = self.stage()
        self.assert_made_nothing(code, out)
        self.assertIn("写した物の sha256", out)
        for special in ("SHA256SUMS", "release.json"):
            def bad_special(src, dst, special=special, **kw):
                real_copy(src, dst, **kw)
                if Path(dst).name == special:
                    Path(dst).write_bytes(Path(dst).read_bytes() + b"\n")

            with self.subTest(special=special), mock.patch.object(rb.shutil, "copyfile", bad_special):
                code, out = self.stage()
            self.assert_made_nothing(code, out)
        real_limits = rb.check_limits
        target = self.bundle / "configs.template" / "a" / "b.yaml"
        twin = self.root / "twin.yaml"

        def swap(*args, **kw):
            total = real_limits(*args, **kw)
            real_copy(target, twin)
            target.unlink()
            target.symlink_to(twin)                      # 同じ中身のリンク（sha256 では見分けられない）
            return total

        with mock.patch.object(rb, "check_limits", swap):
            code, out = self.stage()
        self.assert_made_nothing(code, out)
        self.assertIn("リンク", out)

    def test_sums_that_change_while_checking_make_nothing(self) -> None:
        real = mv.release_sums

        def change(release, key):
            digest = real(release, key)
            (release / "SHA256SUMS").write_bytes((release / "SHA256SUMS").read_bytes() + b"\n")
            return digest

        with mock.patch.object(rb.mv, "release_sums", change):
            code, out = self.stage()
        self.assert_made_nothing(code, out)
        self.assertIn("照らす間に替わった", out)

    def test_relative_paths_are_used_as_absolute_paths(self) -> None:
        """相対の道で渡しても、 命令の案の名前を崩さず、 落ちたときの文に道を出さない。"""
        old = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old)
        rel = lambda p: os.path.relpath(p, self.root)            # noqa: E731
        code, out = self.stage(bundle=Path(rel(self.bundle)), out=Path(rel(self.out)), record=Path(rel(self.record)))
        self.assertEqual(code, 0, out)
        names = sorted(p.name for p in (self.out / "assets").iterdir())
        self.assertEqual(sorted(x[len("assets/"):] for x in self.plan_of(out)[11:]), names)
        rb.remove(self.out)
        top = self.copy_bundle("rel")
        (top / "extra.txt").write_bytes(b"not listed")
        code, out = self.stage(bundle=Path(rel(top)), out=Path(rel(self.out)))
        self.assert_made_nothing(code, out)

    def test_it_runs_no_gh(self) -> None:
        real = subprocess.run
        calls = []

        def spy(argv, **kw):
            calls.append([str(x) for x in argv])
            return real(argv, **kw)

        with mock.patch.object(rb.subprocess, "run", spy):
            code, out = self.stage()
        self.assertEqual(code, 0, out)
        self.assertEqual([c[0] for c in calls], ["git", sys.executable])
        self.assertEqual(calls[0][3:5], ["show", f"main:releases/{TAG}.json"])
        self.assertEqual(Path(calls[1][2]).name, "release_identity_check.py")
        self.assertEqual(calls[1][3], "check")
        for c in calls:
            self.assertNotIn("gh", [Path(x).name for x in c])

    def test_the_plan_has_a_detached_form_and_points_to_resume(self) -> None:
        """命令の案（前で流す 1 行）のあとに、 同じ命令を端末から切り離してログに書き足す形と、 止まったら resume で続ける
        案内を出す（#728）。"""
        code, out = self.stage()
        self.assertEqual(code, 0, out)
        assert_detached(self, out, self.plan_of(out))
        self.assertIn("resume で照らして続ける", out)


def detached_line(out: str) -> str:
    """出力の、 切り離す形の行（説明の行の次の行）。"""
    lines = out.splitlines()
    return lines[lines.index(next(x for x in lines if x.startswith("端末から切り離して流す形"))) + 1]


def assert_detached(test: unittest.TestCase, out: str, plan: "list[str]") -> None:
    """切り離す形が、 前で流す命令の案と同じ命令を setsid の新しい session で流し、 標準の入力を読まず、 出力の dir の中の
    release.log に書き足す形か。"""
    line = detached_line(out)
    words = shlex.split(line)
    test.assertEqual(words[:3], ["setsid", "sh", "-c"], line)
    test.assertIn(f"; {shlex.join(plan)}; rc=$?;", words[3])
    test.assertTrue(line.endswith(" >>release.log 2>&1 </dev/null &"), line)
    test.assertEqual(line, rb.detached(shlex.join(plan)))


class ResumeTest(Base):
    """stage の命令が途中で止まった下書きの続きを、 Release を読むだけで照らす形（resume。 #728）。 gh は偽の
    `subprocess.run` で差し替え、 Release の一覧（1 件ずつのページを続けた形）と下書きの物の一覧（2 つのページ）を返す。
    本物の GitHub に要求を送らない。 下書きの物の名前は GitHub の名前（続く `.` を 1 つにした物）にする。"""

    DRAFT = 7
    GITKEEP = "configs.template/x/.gitkeep"     # 写した名前に続く `.` ができる物

    def setUp(self) -> None:
        super().setUp()
        files = bundle_files(IA)
        files[self.GITKEEP] = b"keep\n"
        top = self.root / "bundle-resume"
        top.mkdir()
        make_bundle(top, IA, files=files)
        self.out = self.root / f"{FAKE_ID}-out"
        self.out.mkdir()
        to_assets(top, self.out / "assets")
        (self.out / "notes.md").write_text("notes\n", encoding="utf-8")
        lines = rb.sums_lines((top / "SHA256SUMS").read_bytes())
        self.names = ["SHA256SUMS", "release.json", *[rb.upload_name(rel) for _sha, rel in lines]]
        self.keep = rb.upload_name(self.GITKEEP)
        self.on_draft = [self.asset(n) for n in self.names]
        # そのタグの下書きを頭に置く（最後のページだけを読むと見つからない）。 ほかのタグの公開した物と下書きも混ぜる
        self.releases = [self.release(TAG, True), self.release("v0.26.0", False, 5), self.release("v0.28.0", True, 8)]
        self.calls: "list[list[str]]" = []
        self.fail_gh = False
        self.raw: "str | None" = None

    def asset(self, name: str, **over) -> dict:
        path = self.out / "assets" / name
        data = {"name": rb.github_name(name), "label": "", "size": path.stat().st_size, "state": "uploaded",
                "digest": f"sha256:{sha(path.read_bytes())}"}
        data.update(over)
        return data

    def release(self, tag: str, draft: object, rid: int = DRAFT, **over) -> dict:
        data = {"id": rid, "tag_name": tag, "draft": draft, "prerelease": False, "name": f"Product Release {tag}",
                "assets": []}
        data.update(over)
        return data

    def fake_run(self, argv, **kw):
        self.calls.append([str(x) for x in argv])
        if self.fail_gh:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 404")
        if argv[-1] == f"repos/{REPO_IA}/releases?per_page=100":
            text = self.raw if self.raw is not None else "".join(json.dumps([r]) for r in self.releases)
        elif argv[-1] == f"repos/{REPO_IA}/releases/{self.DRAFT}/assets?per_page=100":
            half = len(self.on_draft) // 2
            text = json.dumps(self.on_draft[:half]) + "\n" + json.dumps(self.on_draft[half:])
        else:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 404")
        return subprocess.CompletedProcess(argv, 0, text, "")

    def resume(self, *extra: str, key: str = IA) -> "tuple[int, str]":
        with mock.patch.object(rb.subprocess, "run", self.fake_run):
            return run(["resume", "--core", key, "--tag", TAG, "--out", str(self.out), *extra])

    def plan_of(self, out: str) -> "list[str]":
        lines = out.splitlines()
        return shlex.split(lines[lines.index(next(x for x in lines if x.startswith("命令の案"))) + 1])

    def assert_stopped(self, code: int, out: str, why: str) -> None:
        """止まった: 終了コード 1・理由の文・命令の案を出さない・道を出さない。"""
        self.assertEqual(code, 1, out)
        self.assertIn(why, out)
        self.assertEqual([x for x in out.splitlines() if x.startswith(("命令の案", "端末から", "gh ", "setsid "))], [], out)
        self.assertNotIn(FAKE_ID, out)
        self.assertNotIn(str(self.root), out)

    def fresh(self, label: str) -> Path:
        """出力の dir を写して、 写しを照らす先にする（壊す形ごとに）。"""
        top = self.root / f"{FAKE_ID}-out-{label}"
        shutil.copytree(self.root / f"{FAKE_ID}-out", top, symlinks=True)
        self.out = top
        return top / "assets"

    def test_a_complete_draft_shows_only_the_publish_plan(self) -> None:
        self.assertNotEqual(rb.github_name(self.keep), self.keep)          # GitHub の名前の替わる物を含む
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        n = len(self.names)
        for line in (f"core={IA}", f"tag={TAG}", f"assets={n}", f"uploaded={n}", "missing=0", f"checked_by_digest={n}",
                     "checked_by_size=0"):
            self.assertIn(line, out.splitlines())
        plan = self.plan_of(out)
        self.assertEqual(plan, ["gh", "release", "edit", TAG, "--repo", REPO_IA, "--tag", TAG, "--verify-tag",
                                "--draft=false"])
        assert_detached(self, out, plan)
        for word in ("--latest", "--clobber", "release upload", "delete"):
            self.assertNotIn(word, out)
        self.assertIn("公開した後に verify で照らす", out)
        self.assertNotIn(FAKE_ID, out)
        self.assertNotIn(str(self.root), out)

    def test_only_the_missing_assets_are_uploaded(self) -> None:
        present = self.names[:4]
        self.assertIn(self.keep, present)
        self.on_draft = [self.asset(n) for n in present]
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        missing = self.names[4:]
        for line in (f"assets={len(self.names)}", f"uploaded={len(present)}", f"missing={len(missing)}"):
            self.assertIn(line, out.splitlines())
        plan = self.plan_of(out)
        self.assertEqual(plan, ["gh", "release", "upload", TAG, "--repo", REPO_IA, *[f"assets/{x}" for x in missing]])
        assert_detached(self, out, plan)
        self.assertIn("もう一度 resume で照らす", out)
        for word in ("--clobber", "--draft=false", "--latest", "delete"):
            self.assertNotIn(word, out)
        # 載っていない、 GitHub の名前の替わる物は、 写しの名前で載せる
        self.on_draft = [self.asset(x) for x in self.names if x != self.keep]
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.plan_of(out)[6:], [f"assets/{self.keep}"])
        # 物の無い下書き（作った直後に止まった形）は、 全部を stage の順で載せる
        self.on_draft = []
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.plan_of(out)[6:], [f"assets/{x}" for x in self.names])
        self.assertIn("uploaded=0", out.splitlines())

    def test_no_draft_stops(self) -> None:
        for releases in ([self.release("v0.26.0", False, 5), self.release("v0.28.0", True, 8)], []):
            with self.subTest(releases=len(releases)):
                self.releases = releases
                code, out = self.resume()
                self.assert_stopped(code, out, "同じタグの下書きが無い")

    def test_two_drafts_of_the_tag_stop(self) -> None:
        self.releases.append(self.release(TAG, True, 9))
        code, out = self.resume()
        self.assert_stopped(code, out, "同じタグの下書きが 2 個ある")
        self.assertEqual(len(self.calls), 1)                                 # 物の一覧を読まない

    def test_a_published_release_of_the_tag_stops(self) -> None:
        for releases in ([self.release(TAG, False)], [self.release(TAG, True), self.release(TAG, False, 9)],
                         [self.release(TAG, None)], [self.release(TAG, "true")]):
            with self.subTest(draft=[r["draft"] for r in releases]):
                self.releases = releases
                code, out = self.resume()
                self.assert_stopped(code, out, "公開した（か、 下書きかが分からない）Release が")

    def test_the_draft_must_be_the_one_stage_made(self) -> None:
        for over in ({"name": "Release"}, {"name": None}, {"prerelease": True}, {"prerelease": None}):
            with self.subTest(over=over):
                self.releases = [self.release(TAG, True, **over)]
                code, out = self.resume()
                self.assert_stopped(code, out, "stage の命令の案で作った形でない")

    def test_an_asset_not_uploaded_stops(self) -> None:
        for state in ("starter", "open", None):
            with self.subTest(state=state):
                self.on_draft = [self.asset(n) for n in self.names]
                self.on_draft[3]["state"] = state
                code, out = self.resume()
                self.assert_stopped(code, out, "載せ終えた形（uploaded）でない物 1 個・写しに無い物 0 個")

    def test_an_asset_not_in_the_copies_stops(self) -> None:
        extra = dict(self.asset(self.names[3]), name="other-1.0-py3-none-any.whl")
        upper = dict(self.asset("SHA256SUMS"), name="sha256sums")             # 大文字と小文字だけが違う名前も
        for assets in ([*map(self.asset, self.names), extra], [*map(self.asset, self.names[1:]), upper],
                       [*map(self.asset, self.names[1:]), dict(self.asset("SHA256SUMS"), name=None)]):
            with self.subTest(names=[x["name"] for x in assets[-1:]]):
                self.on_draft = assets
                code, out = self.resume()
                self.assert_stopped(code, out, "写しに無い物 1 個")

    def test_a_size_that_differs_stops(self) -> None:
        for size in (lambda s: s + 1, lambda s: s - 1, str, lambda s: None):
            with self.subTest(size=size):
                self.on_draft = [self.asset(n) for n in self.names]
                self.on_draft[4]["size"] = size(self.on_draft[4]["size"])
                code, out = self.resume()
                self.assert_stopped(code, out, "大きさが写しと違う物 1 個")

    def test_a_digest_that_differs_stops_and_a_missing_digest_checks_the_size(self) -> None:
        for digest in ("sha256:" + "0" * 64, "sha256:" + sha(b"other"), "md5:" + "0" * 32,
                       "sha256:" + sha((self.out / "assets" / self.names[5]).read_bytes()).upper(), 1, ""):
            with self.subTest(digest=digest):
                self.on_draft = [self.asset(n) for n in self.names]
                self.on_draft[5]["digest"] = digest
                code, out = self.resume()
                self.assert_stopped(code, out, "digest が写しの sha256 と違う（か読めない）物 1 個")
        self.on_draft = [self.asset(n) for n in self.names]
        self.on_draft[5]["digest"] = None                                    # 前の物（digest を返さない）は大きさだけ
        del self.on_draft[6]["digest"]
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        for line in (f"checked_by_digest={len(self.names) - 2}", "checked_by_size=2", "missing=0"):
            self.assertIn(line, out.splitlines())

    def test_the_same_copy_twice_stops(self) -> None:
        self.on_draft = [*map(self.asset, self.names), dict(self.asset(self.keep), name=self.keep)]   # 写しの名前のままの物も
        code, out = self.resume()
        self.assert_stopped(code, out, "同じ写しの物 1 個")

    def test_copies_that_github_would_name_the_same_stop_before_reading(self) -> None:
        files = bundle_files(IA)
        files.update({"d/.gitkeep": b"1\n", "d.gitkeep": b"2\n"})           # d..gitkeep と d.gitkeep
        top = self.root / "bundle-clash"
        top.mkdir()
        make_bundle(top, IA, files=files)
        self.out = self.root / f"{FAKE_ID}-clash"
        self.out.mkdir()
        to_assets(top, self.out / "assets")
        self.on_draft = []
        code, out = self.resume()
        # 写しの照らし（read_copies）の、 stage と同じ名前の重なりの照らし（upload_names。 #729）で止まる
        self.assert_stopped(code, out, "ほかの物と重なる物 1 個がある（大文字と小文字を区別せずに、 GitHub が続く `.`")
        self.assertEqual(self.calls, [])

    def test_the_index_refuses_copies_that_github_would_name_the_same(self) -> None:
        """名前の索引（name_index）は、 写しの照らしを通った後にも、 GitHub の名前で重なる写しを断る（索引の前提。 #728）。"""
        z = "0" * 64
        for names in (["d..gitkeep", "d.gitkeep"], ["d.gitkeep", "d...gitkeep"], ["D..gitkeep", "d.gitkeep"]):
            with self.subTest(names=names), self.assertRaisesRegex(rb.Fail, "ほかの写しと重なる物が 1 個ある"):
                rb.name_index([rb.Copy(n, 1, z) for n in names], TAG)
        index = rb.name_index([rb.Copy("d..gitkeep", 1, z), rb.Copy("e.gitkeep", 1, z)], TAG)
        self.assertEqual(index, {"d..gitkeep": 0, "d.gitkeep": 0, "e.gitkeep": 1})

    def test_copies_that_are_not_what_stage_made_stop_before_reading(self) -> None:
        def alter(house: Path) -> None:
            (house / self.names[4]).write_bytes(b"other bytes")

        def extra(house: Path) -> None:
            (house / "extra.whl").write_bytes(b"extra")

        def drop(house: Path) -> None:
            (house / self.names[4]).unlink()

        def tag(house: Path) -> None:
            data = json.loads((house / "release.json").read_text(encoding="utf-8"))
            (house / "release.json").write_text(json.dumps(dict(data, tag="v0.27.1")), encoding="utf-8")

        def sums(house: Path) -> None:
            (house / "SHA256SUMS").write_bytes((house / "SHA256SUMS").read_bytes() + b"\n")

        def empty(house: Path) -> None:
            data = (house / "SHA256SUMS").read_text(encoding="utf-8").replace(
                sha((house / self.names[4]).read_bytes()), sha(b""))
            (house / self.names[4]).write_bytes(b"")
            (house / "SHA256SUMS").write_text(data, encoding="utf-8")
            rec = json.loads((house / "release.json").read_text(encoding="utf-8"))
            rec["sha256sums_sha256"] = sha(data.encode())
            (house / "release.json").write_text(json.dumps(rec), encoding="utf-8")

        def link_house(house: Path) -> None:
            shutil.move(str(house), str(house.parent / "real"))
            house.symlink_to(house.parent / "real")

        def link_copy(house: Path) -> None:
            (house / self.names[4]).unlink()
            (house / self.names[4]).symlink_to(house / self.names[5])

        def no_house(house: Path) -> None:
            shutil.rmtree(house)

        for label, edit, why in (("alter", alter, "sha256 が SHA256SUMS と違う物 1 個"),
                                 ("extra", extra, "足りない物 0 個・余る物 1 個"),
                                 ("drop", drop, "足りない物 1 個・余る物 0 個"),
                                 ("tag", tag, "release.json のタグが、 照らすタグと違う"),
                                 ("sums", sums, "release.json の sha256sums_sha256・files と合わない"),
                                 ("empty", empty, "空か限りの大きさ"),
                                 ("link-house", link_house, "stage の出力の dir でない"),
                                 ("link-copy", link_copy, "出力の dir の写しに、 普通のファイルでない物"),
                                 ("no-house", no_house, "stage の出力の dir でない")):
            with self.subTest(label=label):
                house = self.fresh(label)
                edit(house)
                self.calls = []
                code, out = self.resume()
                self.assert_stopped(code, out, why)
                self.assertEqual(self.calls, [])                              # Release を読まない

    def test_it_runs_only_the_reading_gh_api(self) -> None:
        code, out = self.resume("--gh", "gh-x")
        self.assertEqual(code, 0, out)
        listed = f"repos/{REPO_IA}/releases"
        self.assertEqual(self.calls, [["gh-x", "api", "--paginate", f"{listed}?per_page=100"],
                                      ["gh-x", "api", "--paginate", f"{listed}/{self.DRAFT}/assets?per_page=100"]])
        self.on_draft = self.on_draft[:2]
        self.calls = []
        code, out = self.resume()
        self.assertEqual(code, 0, out)
        writes = {"release", "-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"}
        for c in self.calls:
            self.assertEqual(c[:3], ["gh", "api", "--paginate"])
            self.assertEqual(writes & set(c), set(), c)
        # 判定側は自分の Repository を読む（偽の一覧には無いので、 読めずに止まる）
        self.calls = []
        code, out = self.resume(key=PDM)
        self.assert_stopped(code, out, "読めない")
        self.assertEqual(self.calls,
                         [["gh", "api", "--paginate", "repos/MirumeAI/GDM-inspection/releases?per_page=100"]])

    def test_unreadable_lists_stop(self) -> None:
        self.fail_gh = True
        code, out = self.resume()
        self.assert_stopped(code, out, "Release の一覧を読めない")
        self.fail_gh = False
        for raw, why in (("not json", "形が読めない"), ('{"message": "x"}', "配列でないページ"),
                         ("[1]", "Release の一覧の形が読めない"), ("[][", "形が読めない")):
            with self.subTest(raw=raw):
                self.raw = raw
                code, out = self.resume()
                self.assert_stopped(code, out, why)
        self.raw = None
        self.on_draft = ["x"]
        code, out = self.resume()
        self.assert_stopped(code, out, "下書きの物の一覧の形が読めない")


@unittest.skipUnless(shutil.which("setsid") and shutil.which("sh") and shutil.which("bash"), "setsid が無い")
class DetachedTest(unittest.TestCase):
    """切り離す形が、 流した端末を待たずに戻り、 命令の出力と、 始めと終わり（終了コード）の行を、 流した dir の中のログに
    書き足すこと（#728）。 gh は引数を書き出すだけの偽の命令（PATH の頭に置く）で、 GitHub に出ない。 名前に空白と `'` の
    ある物で、 引用が崩れないことも確かめる。"""

    def run_detached(self, code: int) -> "list[str]":
        with tempfile.TemporaryDirectory() as td:
            top = Path(td)
            bin_dir = top / "bin"
            bin_dir.mkdir()
            fake = bin_dir / "gh"
            fake.write_text(f'#!/bin/sh\necho "args: $*"\nexit {code}\n', encoding="utf-8")
            fake.chmod(0o755)
            work = top / "out"
            work.mkdir()
            line = rb.detached(rb.upload_plan(IA, TAG, ["a b.whl", "c'd.whl"]))
            env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
            r = subprocess.run(["bash", "-c", line], cwd=work, env=env, capture_output=True, text=True, timeout=60,
                               stdin=subprocess.DEVNULL)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            log = work / "release.log"
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = log.read_text(encoding="utf-8") if log.exists() else ""
                if "== 終わり" in text:
                    break
                time.sleep(0.05)
            time.sleep(0.1)                         # 終わりの行の後の exit を待つ
            return text.splitlines()

    def test_it_writes_the_output_and_the_exit_code_to_the_log(self) -> None:
        self.assertEqual(self.run_detached(0), [
            "== 始め（gh release upload）", f"args: release upload {TAG} --repo {REPO_IA} assets/a b.whl assets/c'd.whl",
            "== 終わり（終了コード 0）"])
        self.assertEqual(self.run_detached(3)[-1], "== 終わり（終了コード 3）")


class PinsTest(Base):
    """versions.yaml を make_venvs.py の --release と同じに読む。"""

    def setUp(self) -> None:
        super().setUp()
        self.repo = self.root / "repo"
        self.repo.mkdir()

    def test_the_pins_are_the_same_as_make_venvs(self) -> None:
        (self.repo / "versions.yaml").write_text(versions_text(self.recs), encoding="utf-8")
        self.assertEqual(rb.pins(self.repo, (IA, PDM)), mv.release_pins(self.repo))
        for drop in ((IA, "sha256sums_sha256"), (PDM, "wheel_sha256"), (IA, "tag")):
            with self.subTest(drop=drop):
                (self.repo / "versions.yaml").write_text(versions_text(self.recs, drop), encoding="utf-8")
                with self.assertRaises(mv.Stop):
                    mv.release_pins(self.repo)
                with self.assertRaises(rb.Fail):
                    rb.pins(self.repo, (IA, PDM))
        (self.repo / "versions.yaml").write_text(versions_text(self.recs).replace("schema_version: 3", "schema_version: 2"),
                                                 encoding="utf-8")
        with self.assertRaises(mv.Stop):
            rb.pins(self.repo, (IA,))
        # strict の読み方は受けるが、 撮像側の起動の土台が断る形（引用符で囲んだ値。 MirumeAI/.github#538）も同じに断る
        quoted = versions_text(self.recs).replace(f"  tag: {TAG}", f'  tag: "{TAG}"', 1)
        (self.repo / "versions.yaml").write_text(quoted, encoding="utf-8")
        with self.assertRaises(mv.Stop):
            mv.release_pins(self.repo)
        with self.assertRaises(mv.Stop):
            rb.pins(self.repo, (IA,))


class GhTest(Base):
    """gh を呼ぶのは、 読む 2 つの命令だけ（書かない）。"""

    def test_only_view_and_download_are_run(self) -> None:
        records = self.root / "releases"
        records.mkdir()
        (records / f"{TAG}.json").write_text(json.dumps(self.recs[IA]), encoding="utf-8")
        assets = self.assets()
        meta = json.dumps(rb.DirRelease(assets, TAG).meta())
        calls = []

        def fake_run(argv, **kw):
            calls.append(list(argv))
            if argv[2] == "download":
                rb.DirRelease(assets, TAG).download(Path(argv[argv.index("--dir") + 1]))
                return subprocess.CompletedProcess(argv, 0, "", "")
            return subprocess.CompletedProcess(argv, 0, meta, "")

        work = self.root / "work"
        work.mkdir()
        with mock.patch.object(rb.subprocess, "run", fake_run):
            code, out = run(["verify", "--core", IA, "--tag", TAG, "--record", str(records / f"{TAG}.json"),
                             "--work", str(work), "--gh", "gh-x"])
        self.assertEqual(code, 0, out)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], ["gh-x", "release", "view", TAG, "--repo", "MirumeAI/GDM-inspection-engine",
                                    "--json", "tagName,isDraft,assets"])
        self.assertEqual(calls[1][:6], ["gh-x", "release", "download", TAG, "--repo", "MirumeAI/GDM-inspection-engine"])
        self.assertEqual(calls[1][6], "--dir")
        self.assertEqual(list(work.iterdir()), [])

    def test_a_failing_gh_stops(self) -> None:
        with mock.patch.object(rb.subprocess, "run",
                               lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "HTTP 404")):
            with self.assertRaisesRegex(rb.Fail, "読めない"):
                rb.GhRelease("gh", "MirumeAI/GDM-inspection", TAG).meta()
            with self.assertRaisesRegex(rb.Fail, "取れない"):
                rb.GhRelease("gh", "MirumeAI/GDM-inspection", TAG).download(self.root)


if __name__ == "__main__":
    unittest.main()
