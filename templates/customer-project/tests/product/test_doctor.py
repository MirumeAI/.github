"""命令 `doctor` と、 組める Core の版の範囲の照らし（`src/case_package/cores.py`）の試験。

Core を使わない（偽の dist-info だけ）。 PyYAML が要る（製品のパッケージの依存。 検査の `product` の job が入れる）。
"""
from __future__ import annotations

import io
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    import yaml
except ImportError:          # 無ければ、 下の試験が落ちる（飛ばさない）
    yaml = None

from case_package import cli, cores      # noqa: E402

IA, PDM = cores.DIST_IA, cores.DIST_PDM
#: 試験だけで使う範囲（表の値ではない）
TEST_RANGES = {IA: ("0.6.0", "0.7"), PDM: ("0.7.0", "0.8")}


def write_dist(site: Path, name: str, version: str, dirname: "str | None" = None) -> Path:
    d = site / (dirname or f"{name.replace('-', '_')}-{version}.dist-info")
    d.mkdir(parents=True)
    (d / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n本文\nVersion: 9\n",
                                encoding="utf-8")
    return d


class RangeTest(unittest.TestCase):
    """比べ方は PEP 440（`>=L` は L の開発の版と前の版を入れない。 `<H` は H の開発の版と前の版を入れない）。"""

    def test_the_ends_and_the_versions_between(self) -> None:
        cases = {
            "0.6.0": True, "0.6": True, "0.6.1": True, "0.6.1.dev0": True, "0.6.1rc1": True, "0.6.9.post1": True,
            "0.6.0+local.1": True, "0.5.9": False, "0.6.0.dev0": False, "0.6.0rc1": False, "0.7": False,
            "0.7.0": False, "0.7.0.dev0": False, "0.7.0a1": False, "0.7.0.post1": False, "0.70.0": False,
        }
        for version, inside in cases.items():
            with self.subTest(version=version):
                self.assertIs(cores.in_range(version, "0.6.0", "0.7"), inside)

    def test_unknown_forms_and_unstable_ends_stop(self) -> None:
        for version in ("", "v0.6.0", "0.6.0-dev0", "0.6.0.dev", "1!0.6.0", "0.6.x", "0.6.0+Local", "abc"):
            with self.subTest(version=version), self.assertRaises(cores.CoreVersionError):
                cores.in_range(version, "0.6.0", "0.7")
        for low, high in (("0.6.0.dev0", "0.7"), ("0.6.0", "0.7rc1")):
            with self.subTest(low=low, high=high), self.assertRaises(cores.CoreVersionError):
                cores.in_range("0.6.1", low, high)


class DoctorTest(unittest.TestCase):

    def setUp(self) -> None:
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        self.site = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.site, True)

    def doctor(self, judge: bool = False, ranges: "dict | None" = None) -> "tuple[int, str]":
        out = io.StringIO()
        with mock.patch.dict(cores.RANGES, ranges or TEST_RANGES), redirect_stdout(out), redirect_stderr(out):
            code = cli.doctor(judge_venv=judge, site_packages=self.site)
        return code, out.getvalue()

    def test_inside_the_ranges_ends_with_0(self) -> None:
        write_dist(self.site, IA, "0.6.1")
        code, out = self.doctor()
        self.assertEqual(code, 0, out)
        self.assertIn(f"{IA} 0.6.1（範囲 >=0.6.0,<0.7）", out)
        self.assertIn(f"{PDM}: この環境には入っていません", out)
        write_dist(self.site, PDM, "0.7.0")
        code, out = self.doctor(judge=True)
        self.assertEqual(code, 0, out)

    def test_it_stops_outside_missing_or_unselected(self) -> None:
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertIn(f"NG: {IA} が入っていません", out)
        write_dist(self.site, IA, "0.7.0.dev0")
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertIn("組める範囲（>=0.6.0,<0.7）の外", out)
        write_dist(self.site, PDM, "0.7.0")
        write_dist(self.site, PDM, "0.7.1", dirname="Mirumeai.GDM_Inspection-0.7.1.dist-info")
        self.assertIn("2 つあります", self.doctor()[1])          # --judge-venv が無くても照らす
        code, out = self.doctor(ranges={IA: None, PDM: None})
        self.assertEqual(code, 1, out)
        self.assertIn("範囲が未選択", out)

    def test_only_the_current_names_are_read(self) -> None:
        """版は今の配布物の名前で読む。 改名の前の名前（mirumeai-image-acquisition・mirumeai-pdm）で入った物は読まない
        （互換の期間〔MirumeAI/.github#270〕に読んだ形は段 6 で外した。 MirumeAI/.github#281）。"""
        self.assertFalse(hasattr(cores, "OLD_NAMES"))
        write_dist(self.site, "mirumeai-image-acquisition", "0.6.1")
        write_dist(self.site, "mirumeai-pdm", "0.7.0")
        code, out = self.doctor(judge=True)
        self.assertEqual(code, 1, out)
        self.assertIn(f"NG: {IA} が入っていません", out)
        self.assertIn(f"NG: {PDM} が入っていません", out)
        write_dist(self.site, IA, "0.6.1")
        write_dist(self.site, PDM, "0.7.0")
        code, out = self.doctor(judge=True)
        self.assertEqual(code, 0, out)

    def test_judge_venv_needs_pdm(self) -> None:
        write_dist(self.site, IA, "0.6.0")
        code, out = self.doctor(judge=True)
        self.assertEqual(code, 1, out)
        self.assertIn(f"NG: {PDM} が入っていません", out)

    def test_it_needs_pyyaml_6(self) -> None:
        write_dist(self.site, IA, "0.6.0")
        for ver in (None, "5.4.1"):
            with self.subTest(ver=ver), mock.patch.object(cli, "_yaml_version", return_value=ver):
                code, out = self.doctor()
                self.assertEqual(code, 1, out)
                self.assertIn("PyYAML の 6 の系列が要ります", out)

    def test_the_command(self) -> None:
        with mock.patch.object(cli, "doctor", return_value=0) as d:
            self.assertEqual(cli.main(["doctor"]), 0)
            self.assertEqual(cli.main(["doctor", "--judge-venv"]), 0)
        self.assertEqual(d.call_args_list, [mock.call(judge_venv=False), mock.call(judge_venv=True)])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main([]), 2)


#: `versions.yaml` の形の版と Core の節の鍵（撮像側・GDM）。 互換の期間に正本の道具が受けた形の版 2 の前の鍵
#: （FORMER_KEYS）は段 6 で外した（MirumeAI/.github#281。 書けば正本の道具が止める）
VERSIONS_SCHEMA = 3
VERSIONS_KEYS = (("gdm_inspection_engine", IA), ("gdm_inspection", PDM))
FORMER_KEYS = ("image_acquisition_pdm", "pdm")


class VersionsTest(unittest.TestCase):

    def test_the_ranges_hold_the_chosen_versions(self) -> None:
        """`versions.yaml` で Core を選んだら、 範囲を書き、 選んだ版を含める。 範囲は `cores.py` の決まりのとおり、 下限を
        選んだ版と同じ MAJOR.MINOR の「.0」（PATCH の直しに頼るときだけ、 選んだ版まで上げてよい。 MirumeAI/development-docs#1192
        の決定 2a）、 上限を次の 2 つ目の数にする。 互換の無い次の版の開発の版と組んで確かめる「範囲を広げる Pull Request」
        （`versions.yaml` は前の版のまま）だけ、 上限をその次の数まで受ける（1 段だけ。 広すぎる範囲を通さない。
        MirumeAI/.github#246）。 形の版 3 の Core の節の鍵で書き、 前の鍵を書かない。"""
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        data = yaml.safe_load((ROOT / "versions.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], VERSIONS_SCHEMA)
        self.assertEqual(set(FORMER_KEYS) & set(data), set(), "前の Core の鍵があります")
        for key, dist in VERSIONS_KEYS:
            tag = data[key]["tag"]
            if tag is None:
                continue
            with self.subTest(core=key):
                rng = cores.RANGES[dist]
                self.assertIsNotNone(rng, f"{dist} を選んだのに範囲が未選択です")
                self.assertTrue(isinstance(tag, str) and tag.startswith("v"), tag)
                self.assertIsNone(range_problem(tag[1:], *rng), f"{dist} {tag}")


def range_problem(version: str, low: str, high: str) -> "str | None":
    """選んだ版 `version` と範囲（下限 `low`・上限 `high`）が `cores.py` の決まりの形か。 合わなければ理由の文（合えば None）。

    下限は、 選んだ版と同じ MAJOR.MINOR の「.0」から選んだ版まで（MirumeAI/development-docs#1192 の決定 2a）。 上限は次の
    2 つ目の数か、 範囲を広げる Pull Request だけその次の数（MirumeAI/.github#246）。"""
    if not cores.in_range(version, low, high):
        return f"選んだ版 {version} が範囲の外です"
    major, minor = version.split(".")[:2]
    if not re.fullmatch(rf"{re.escape(major)}\.{re.escape(minor)}\.[0-9]+", low):
        return f"範囲の下限は、 選んだ版と同じ {major}.{minor} の版（ふつうは {major}.{minor}.0）にします"
    nxt, wider = f"{major}.{int(minor) + 1}", f"{major}.{int(minor) + 2}"
    if high not in (nxt, wider):
        return f"範囲の上限は、 次の 2 つ目の数 {nxt}（範囲を広げる Pull Request ではその次の {wider}）にします"
    return None


class RangeRuleTest(unittest.TestCase):
    """範囲の決まりの形そのもの（雛形の `versions.yaml` は未選択なので、 例の版で照らす）。"""

    def test_the_lower_bound_is_the_minor_zero_up_to_the_chosen_version(self) -> None:
        for low in ("0.21.0", "0.21.1", "0.21.2"):
            with self.subTest(low=low):
                self.assertIsNone(range_problem("0.21.2", low, "0.22"))
        self.assertIsNone(range_problem("0.21.0", "0.21.0", "0.23"))          # 範囲を広げる Pull Request

    def test_other_shapes_are_refused(self) -> None:
        for low, high, needle in (("0.21.3", "0.22", "範囲の外"),            # 下限が選んだ版より上
                                  ("0.20.0", "0.22", "下限"),                # 前の MINOR
                                  ("0.21", "0.22", "下限"),                  # 3 つの数でない
                                  ("0.21.0", "0.24", "上限"),                # 広すぎる
                                  ("0.21.0", "0.21.5", "上限")):             # 次の 2 つ目の数でない
            with self.subTest(low=low, high=high):
                self.assertIn(needle, range_problem("0.21.2", low, high) or "")


if __name__ == "__main__":
    unittest.main()
