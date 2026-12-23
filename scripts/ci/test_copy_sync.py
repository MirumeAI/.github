#!/usr/bin/env python3
"""`copy_sync_check.py` が、 複製のずれを見つけることを確かめる。

**複製である以上、 また drift する。** 前に写しだった検査の道具で、 実際に 3 回起きた。

  ・`basic_checks.py` の改善が 1 Repository にしか入らず、 残り 5 件は
    `.env` や拡張子の無いファイルの鍵を検出できなかった
  ・`import_check.py` の修正が 1 Repository にしか入らなかった
  ・`CLAUDE.md` の件数が 5 Repository で実測とずれていた

どれも人が気づけない形だった。 見つける側が壊れたら元に戻るので、
壊れていないことを実行で確かめる。
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKER = HERE / "copy_sync_check.py"
ROOT = HERE.parents[1]

_spec = importlib.util.spec_from_file_location("copy_sync_check", CHECKER)
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)


def _canonical_tree(dst: Path) -> None:
    """正本の見本を作る。

    **対象の一覧を `SHARED` から取る。** 見本の一覧を別に持っていたため、
    `SHARED` へ足しても見本は増えず、 足した分は照合されないまま
    「合格」と出ていた。 期待件数も直書きしてあり、 足すたびに落ちた。
    """
    for rel in C.SHARED:
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((ROOT / rel).read_bytes())


class ItFindsDriftTest(unittest.TestCase):

    def _run(self, target: Path, canonical: Path) -> tuple:
        env = dict(os.environ, CI_ROOT=str(target),
                   CANONICAL_ROOT=str(canonical))
        r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_identical_copies_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            code, out = self._run(tgt, can)
            self.assertEqual(code, 0, out[-400:])
            self.assertIn(f"照合: {len(C.SHARED)} ファイル", out)

    def test_one_changed_byte_fails(self) -> None:
        """**1 文字違えば止まること。** 見逃すと元に戻る。"""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / ".claude/hooks/guard_main.py"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn(".claude/hooks/guard_main.py", out)
            # **直し方を出すこと。** 止めるだけでは現場で直せない。
            self.assertIn("正本から取り直して", out)

    def test_the_hook_is_covered(self) -> None:
        """**hook も対象であること。**

        Plan 制約で branch protection が使えない Repository では、
        これが main を守る唯一の機械的な壁になる。
        """
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / ".claude/hooks/guard-main.sh"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn(".claude/hooks/guard-main.sh", out)

    def test_the_hook_without_its_main_script_fails(self) -> None:
        """**ガードの入口だけを持ち、 主の script を持たない Repository は止まること**（#597。 組の写し）。

        入口は隣の主の script を流し、 無ければ全部の命令を拒否する。 主だけを持つ形は、 入口を持たないので照らさない。
        """
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            (tgt / ".claude/hooks/guard_main.py").unlink()
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn("組の写しが欠けています（.claude/hooks/guard_main.py）", out)
            self.assertEqual(C.PAIRS, ((".claude/hooks/guard-main.sh", ".claude/hooks/guard_main.py"),))

    def test_every_compared_file_is_checked(self) -> None:
        """**照合の対象は、 どれも 1 文字のずれで止まること。** 見本は `SHARED` から作るので、 足した物も見る。"""
        for rel in C.SHARED:
            with self.subTest(file=rel), tempfile.TemporaryDirectory() as td:
                base = Path(td)
                can, tgt = base / "can", base / "tgt"
                _canonical_tree(can)
                _canonical_tree(tgt)
                f = tgt / rel
                f.write_bytes(f.read_bytes() + b"\n# drift\n")
                code, out = self._run(tgt, can)
                self.assertEqual(code, 1, out[-400:])
                self.assertIn(f"  {rel}", out)

    def test_the_commands_are_not_copied(self) -> None:
        """**共通の command は照合の対象でないこと**（#405）。

        各 Repository に写さず、 各自の個人の設定に、 この Repository の clone の正本へのリンクで置く
        （`.claude/scripts/install-org-commands.py`）。 照合の対象に残すと、 写しを消した後も、 写しの同期の
        Pull Request が command の直しのたびに出る（1 か月の同期の Pull Request のうち、 command だけの物が
        108 本だった。 development-docs#966）。
        """
        for rel in (".claude/commands/issue.md", ".claude/commands/pr.md", ".claude/commands/branch.md",
                    ".claude/commands/experiment.md", ".claude/commands/docs-sync.md",
                    ".claude/commands/customer-request.md", ".claude/scripts/work-setup.py"):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file(), f"{rel} の正本が無い")
                self.assertNotIn(rel, C.SHARED)

    def test_the_compared_files_are_the_guard_the_install_tools_and_the_kept_files(self) -> None:
        """**照合の対象は、 ガード（入口と主の script）・据え付けの道具とその試験・納品書類の作業場所と社内向けの技術仕様書の
        置き場の `.gitignore` だけであること**（#406 の完了条件と、 2026-12-12 の利用者の決定。 技術仕様書の置き場は #436 の
        2026-12-19 の利用者の決定 a。 ガードの回帰テストは、 2026-12-23 の利用者の決定 25-a で、 やめた写しにした。 #604）。

        版の記録の検査は、 撮像側の Core の起動の土台が開発の版の読み方を自分で持つ直し（MirumeAI/GDM-inspection-engine#1028）
        が Product Release に入り、 案件が乗せ替えて写しを消した後に外した（#406 の利用者の決定 3）。 足す・外すときは、
        ここも直す。
        """
        self.assertEqual(set(C.SHARED), {
            ".claude/hooks/guard-main.sh", ".claude/hooks/guard_main.py",
            "deploy/bundle/install_venvs.py", "deploy/bundle/make_product_bundle.py", "deploy/bundle/install_set.py",
            "deploy/bundle/test_install_venvs.py", "deploy/bundle/test_install_set.py",
            "docs/マニュアル_仕様書/.gitignore", "docs/技術仕様書/.gitignore",
        })
        self.assertEqual(len(C.SHARED), len(set(C.SHARED)))
        self.assertEqual(C.RETIRED, ("scripts/ci/test_guard_main.sh",))

    def test_a_retired_copy_is_not_compared(self) -> None:
        """**やめた写し（`RETIRED`）は、 持っていても、 ずれていても照合しないこと**（#604）。

        ガードの回帰テストの全部の件は正本の Repository の検査が流し、 ほかの Repository の再利用 workflow の段は正本の
        回帰テストを流す（#599）。 写しの同期の道具が各 Repository の写しを消すまで、 古い写しが残っても止めない。
        """
        for rel in C.RETIRED:
            with self.subTest(rel=rel):
                self.assertNotIn(rel, C.SHARED)
                self.assertTrue((ROOT / rel).is_file(), f"{rel} の正本が無い")
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            for rel in C.RETIRED:
                (tgt / rel).parent.mkdir(parents=True, exist_ok=True)
                (tgt / rel).write_bytes(b"# old copy\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 0, out[-400:])
            self.assertIn(f"照合: {len(C.SHARED)} ファイル", out)

    def test_the_tools_run_from_the_canonical_are_not_compared(self) -> None:
        """**正本から流す道具は、 照合の対象でないこと**（#406）。

        検査の道具（機械チェック・依存の宣言・現場の値の混入の検査とその試験）は再利用 workflow と Required
        Verification が、 変異の確かめの仕組みとその試験は Core の変異の job が、 正本から流す。 Issue Form の道具は
        個人の設定のリンクで（#405）、 開発の機体の venv の道具は `.github` の clone から流す。 各 Repository の写しと、
        それを確認なしに流す許可の行は段 2 で消した。 Core の `mutation_check.py` は、 名前が同じで中身（変異の表）が
        違うので、 前から対象に入れない。
        """
        for rel in ("scripts/ci/basic_checks.py", "scripts/ci/import_check.py", "scripts/ci/customer_data_check.py",
                    "scripts/ci/test_customer_data.py", "scripts/ci/mutation_engine.py",
                    "scripts/ci/test_mutation_engine.py", "scripts/ci/mutation_check.py",
                    ".claude/scripts/issue-form.sh", "dev/make_venvs.py", "dev/test_make_venvs.py"):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file(), f"{rel} の正本が無い")
                self.assertNotIn(rel, C.SHARED)

    def test_the_install_tools_are_covered(self) -> None:
        """**据え付けの道具とその試験も対象であること**（#237）。

        案件と同じ道（`deploy/bundle/`）に正本を置き、 案件の写しを照らす。 2 件目の案件が
        手で写して直すと、 守りの直しが片方にだけ入る。
        """
        for rel in ("deploy/bundle/install_venvs.py", "deploy/bundle/make_product_bundle.py",
                    "deploy/bundle/install_set.py", "deploy/bundle/test_install_venvs.py",
                    "deploy/bundle/test_install_set.py"):
            with self.subTest(file=rel), tempfile.TemporaryDirectory() as td:
                self.assertIn(rel, C.SHARED)
                base = Path(td)
                can, tgt = base / "can", base / "tgt"
                _canonical_tree(can)
                _canonical_tree(tgt)
                f = tgt / rel
                f.write_bytes(f.read_bytes() + b"\n# drift\n")
                code, out = self._run(tgt, can)
                self.assertEqual(code, 1, out[-400:])
                self.assertIn(rel, out)

    def test_the_docs_workspace_ignore_is_covered(self) -> None:
        """**納品書類の作業場所の `.gitignore` も対象であること**（#393）。

        顧客の画像・完成版・持ち出し・Office の資料を外す型。 案件ごとに書くと、 外す物の直しが
        一部の案件にだけ入る。 案件が外す行を消しても、 照合が止める（日本語の道でも読む）。
        """
        rel = "docs/マニュアル_仕様書/.gitignore"
        self.assertIn(rel, C.SHARED)
        self.assertTrue((ROOT / rel).is_file())
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / rel
            before = f.read_bytes()
            f.write_bytes(before.replace(b"*.[pP][nN][gG]\n", b""))
            self.assertNotEqual(f.read_bytes(), before)
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn(rel, out)

    def test_the_tech_spec_ignore_is_covered(self) -> None:
        """**社内向けの技術仕様書の置き場の `.gitignore` も対象であること**（#436。 2026-12-19 の利用者の決定 a）。

        写しを持つ Repository で、 通す行を消しても・通す行を足しても・すべてを外す行を消しても、 照合が止める（日本語の
        道でも読む）。
        """
        rel = "docs/技術仕様書/.gitignore"
        self.assertIn(rel, C.SHARED)
        self.assertTrue((ROOT / rel).is_file())
        for what, change in (("通す行を消す", lambda b: b.replace(b"!*.py\n", b"")),
                             ("通す行を足す", lambda b: b + b"!*.png\n"),
                             ("すべてを外す行を消す", lambda b: b.replace(b"\n*\n", b"\n", 1)),
                             ("素材/images/ の下を外す行を消す",
                              lambda b: b.replace("\n**/素材/images/**\n".encode("utf-8"), b"\n", 1)),
                             ("戻す dir を 1 段から全部の段にする",
                              lambda b: b.replace("!**/素材/images/*/\n".encode("utf-8"),
                                                  "!**/素材/images/**/\n".encode("utf-8"), 1))):
            with self.subTest(what=what), tempfile.TemporaryDirectory() as td:
                base = Path(td)
                can, tgt = base / "can", base / "tgt"
                _canonical_tree(can)
                _canonical_tree(tgt)
                f = tgt / rel
                before = f.read_bytes()
                f.write_bytes(change(before))
                self.assertNotEqual(f.read_bytes(), before)
                code, out = self._run(tgt, can)
                self.assertEqual(code, 1, out[-400:])
                self.assertIn(f"  {rel}", out)

    def test_a_repository_without_the_tech_spec_place_passes(self) -> None:
        """**技術仕様書を作らない案件（写しを持たない Repository）は、 照合で落ちないこと**（#436。 置くのは技術仕様書を
        作る案件だけ）。 置き場の dir だけがあって写しが無いときも、 ほかの写しと同じに照らさない（足すかは案件の
        Pull Request で決める。 写しの同期の道具も、 持たない写しを足さない）。"""
        rel = "docs/技術仕様書/.gitignore"
        for what, place in (("置き場が無い", None), ("置き場はあるが写しが無い", "docs/技術仕様書/README.md")):
            with self.subTest(what=what), tempfile.TemporaryDirectory() as td:
                base = Path(td)
                can, tgt = base / "can", base / "tgt"
                _canonical_tree(can)
                _canonical_tree(tgt)
                (tgt / rel).unlink()
                if place is None:
                    (tgt / rel).parent.rmdir()
                else:
                    (tgt / place).write_text("# 技術仕様書\n", encoding="utf-8")
                code, out = self._run(tgt, can)
                self.assertEqual(code, 0, out[-400:])
                self.assertIn(f"照合: {len(C.SHARED) - 1} ファイル", out)
                self.assertNotIn(rel, out)

    def test_the_tech_spec_ignore_lists_what_it_lets_in(self) -> None:
        """**技術仕様書の置き場の正本は、 許す物を並べる形であること**（#436。 2026-12-19 の利用者の決定 a）。 すべてを外し、
        dir・Markdown（`*.md`・`*.MD`）・組み立ての道具（`*.py`）・このファイルだけを通す。 置き場の中のどの `素材/images/` も、
        下は README.md だけを通す（納品書類の作業場所の正本と同じ考え。 2026-12-19 の利用者の決定 C。 git は最後に当たった型に
        従うので、 この 3 行は通す行の後ろに置く。 戻す dir は 1 段だけで、 今その置き場を持つ案件の形より緩めない）。 型の行（注と空の行のほか）は並びまで下のとおり（期待値はファイルから
        取らない。 通す形を足すのは、 この正本の Pull Request で決める）。 今その置き場を持つ案件の `.gitignore` と同じか
        それより強い守りで、 正本に置き換えても緩まない。 注釈は置き場を名指しする。"""
        rel = "docs/技術仕様書/.gitignore"
        lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        patterns = [ln for ln in lines if ln.strip() and not ln.startswith("#")]
        self.assertEqual(patterns, ["*", "!*/", "!*.md", "!*.MD", "!*.py", "!/.gitignore",
                                    "**/素材/images/**", "!**/素材/images/*/", "!**/素材/images/**/README.md"])
        self.assertIn("docs/技術仕様書/", lines[0])
        self.assertTrue(any("許す物を並べる形" in ln for ln in lines if ln.startswith("#")))
        self.assertTrue(any("決定 C" in ln for ln in lines if ln.startswith("#")))
        # 納品書類の作業場所の正本（外す物を並べる形）とは別の形（片方を写して直さない）
        docs = [ln for ln in (ROOT / "docs/マニュアル_仕様書/.gitignore").read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")]
        self.assertNotIn("*", docs)
        for rel in ("docs/マニュアル_仕様書/.gitignore", "docs/技術仕様書/.gitignore"):
            with self.subTest(file=rel):
                data = (ROOT / rel).read_bytes()
                self.assertFalse(data.startswith(b"\xef\xbb\xbf"), "BOM を付けない")
                self.assertTrue(data.endswith(b"\n"))

    def test_only_the_guard_is_compared_under_claude(self) -> None:
        """**`.claude/` の下で照合するのは、 ガードの写しだけであること**（#405・#406）。

        共通の command と、 個人の設定に置く道具（Issue Form の道具を含む）は、 個人の設定のリンクで配るので写さない
        （Issue Form の道具の今ある写しは、 段 2 で消した）。 `.claude/settings.json` は Repository ごとに違えるので写さない
        （下の試験）。 新しい command を足しても、 ここに足さない。
        """
        under = sorted(rel for rel in C.SHARED if rel.startswith(".claude/"))
        self.assertEqual(under, [".claude/hooks/guard-main.sh", ".claude/hooks/guard_main.py"])   # 入口と主の組（#597）
        for f in sorted((ROOT / ".claude" / "hooks").iterdir()):
            if f.is_file():
                with self.subTest(file=f.name):
                    self.assertIn(f".claude/hooks/{f.name}", C.SHARED, f"ガード {f.name} が照合の対象に無い")

    def test_settings_json_is_not_compared(self) -> None:
        """**`.claude/settings.json` は対象外。**

        Repository ごとの差分が意図的であることを実測で確認している
        （顧客 Repository は `.lic` を deny に追加、 docs Repository は
        持たない script の許可を除外）。
        """
        src = CHECKER.read_text(encoding="utf-8")
        head = src[:src.index("ALLOW_FILE")]
        self.assertNotIn('"settings.json"', head)
        self.assertNotIn(".claude/settings.json", head.split('SHARED = (')[1])

    def test_a_missing_file_is_skipped(self) -> None:
        """持っていない Repository では何もしないこと。"""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            tgt.mkdir()
            code, out = self._run(tgt, can)
            self.assertEqual(code, 0, out[-400:])
            self.assertIn("照合: 0 ファイル", out)

    def test_the_allow_list_needs_a_path(self) -> None:
        """`.ci-copy-allow` に書いたものは対象外になること。"""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / "deploy/bundle/install_set.py"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            (tgt / ".ci-copy-allow").write_text(
                "deploy/bundle/install_set.py  # 理由をここに書く\n",
                encoding="utf-8")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 0, out[-400:])
            self.assertIn("対象外 1", out)

    def test_the_canonical_itself_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            can = Path(td) / "can"
            _canonical_tree(can)
            code, out = self._run(can, can)
            self.assertEqual(code, 0, out[-400:])
            self.assertIn("正本そのもの", out)

    def test_no_canonical_root_is_an_error(self) -> None:
        """正本の場所が分からないときに「合格」と言わないこと。"""
        with tempfile.TemporaryDirectory() as td:
            env = {k: v for k, v in os.environ.items()
                   if k != "CANONICAL_ROOT"}
            env["CI_ROOT"] = td
            r = subprocess.run([sys.executable, "-B", str(CHECKER)],
                               capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 2)


class ItIsWiredIntoTheReusableWorkflowTest(unittest.TestCase):
    """**呼ばれていなければ意味が無い。**"""

    def test_the_workflow_calls_it(self) -> None:
        wf = (ROOT / ".github" / "workflows"
              / "basic-checks-reusable.yml").read_text(encoding="utf-8")
        self.assertIn("copy_sync_check.py", wf)
        self.assertIn("CANONICAL_ROOT", wf)


if __name__ == "__main__":
    unittest.main()
