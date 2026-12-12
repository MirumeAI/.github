#!/usr/bin/env python3
"""`copy_sync_check.py` が、 複製のずれを見つけることを確かめる。

**複製である以上、 また drift する。** 実際に 3 回起きた。

  ・`basic_checks.py` の改善が 1 Repository にしか入らず、 残り 5 件は
    `.env` や拡張子の無いファイルの鍵を検出できなかった
  ・`import_check.py` の修正が 1 Repository にしか入らなかった
  ・`CLAUDE.md` の件数が 5 Repository で実測とずれていた

どれも人が気づけない形だった。 見つける側が壊れたら元に戻るので、
壊れていないことを実行で確かめる。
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
import unittest
import unittest.mock
from pathlib import Path

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 前の正本を読むつもりの git が、 受け継いだ GIT_DIR の指すほかの Repository を
# 読む（移りの扱いの試験。 #406）。 子の処理にも渡らない
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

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
            f = tgt / "scripts/ci/basic_checks.py"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn("scripts/ci/basic_checks.py", out)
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

    def test_the_leak_check_is_covered(self) -> None:
        """**混入検査も対象であること。**

        これだけ対象外だった。 script の中に「対象外にするファイル」の表を
        持っており、 中身が Repository ごとに違ったためである。 表を
        `.ci-leak-allow` へ出して同一にした（PDM #61 / IA-PDM #106）。
        """
        self.assertIn("scripts/ci/customer_data_check.py", C.SHARED)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / "scripts/ci/customer_data_check.py"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn("scripts/ci/customer_data_check.py", out)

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

    def test_the_form_tool_copies_are_still_compared(self) -> None:
        """**Issue Form の道具の写しは、 消すまで照合すること**（#409 の Reviewer B の B-1）。

        個人の設定にもリンクで置くが、 各 Repository の `.claude/settings.json` は、 その Repository の写しを
        確認なしに流す許可を持つ。 照合から外すと、 写しが黙ってずれても気づけない。
        """
        rel = ".claude/scripts/issue-form.sh"
        self.assertIn(rel, C.SHARED)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            can, tgt = base / "can", base / "tgt"
            _canonical_tree(can)
            _canonical_tree(tgt)
            f = tgt / rel
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            code, out = self._run(tgt, can)
            self.assertEqual(code, 1, out[-400:])
            self.assertIn(rel, out)

    def test_the_mutation_engine_is_covered(self) -> None:
        """**変異の確かめの仕組みとその試験も対象であること**（#206）。

        前は各 Core が同じ仕組みを手で写して持ち、 直しが片方にだけ入るずれが
        起きえた。 Core の `mutation_check.py` は名前が同じで中身（変異の表）が
        違うので、 対象に入れない。
        """
        self.assertNotIn("scripts/ci/mutation_check.py", C.SHARED)
        for rel in ("scripts/ci/mutation_engine.py",
                    "scripts/ci/test_mutation_engine.py"):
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

    def test_the_dev_venv_tool_is_covered(self) -> None:
        """**開発の機体の venv の道具とその試験も対象であること**（#237）。

        案件と同じ道（`dev/`）に正本を置き、 案件の写しを照らす。 案件ごとに手で写して直すと、
        守りの直しが片方にだけ入る。
        """
        for rel in ("dev/make_venvs.py", "dev/test_make_venvs.py"):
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

    def test_only_the_guard_and_the_form_tool_are_compared_under_claude(self) -> None:
        """**`.claude/` の下で照合するのは、 ガードと Issue Form の道具の写しだけであること**（#405・#409）。

        共通の command（と、 個人の設定に置く道具）は、 個人の設定のリンクで配るので写さない。 Issue Form の道具は、
        今ある写しを消すまで照合する（上の試験）。 `.claude/settings.json` は Repository ごとに違えるので写さない
        （下の試験）。 新しい command を足しても、 ここに足さない。
        """
        under = sorted(rel for rel in C.SHARED if rel.startswith(".claude/"))
        self.assertEqual(under, [".claude/hooks/guard-main.sh", ".claude/scripts/issue-form.sh"])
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
            f = tgt / "scripts/ci/basic_checks.py"
            f.write_bytes(f.read_bytes() + b"\n# drift\n")
            (tgt / ".ci-copy-allow").write_text(
                "scripts/ci/basic_checks.py  # 理由をここに書く\n",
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


#: #459 の前の正本（移りの扱いが名指しする前の中身の在りか）
BEFORE = "377deae18dd0"

#: #459 が中身を変えた照合の対象の道（移りの扱いが効くのは、 これだけ）
CHANGED_BY_THE_PR = {
    "scripts/ci/test_guard_main.sh", "scripts/ci/customer_data_check.py", "scripts/ci/test_customer_data.py",
    "scripts/ci/mutation_engine.py", "scripts/ci/test_mutation_engine.py", "dev/make_venvs.py",
    "dev/test_make_venvs.py",
}


def _history() -> bool:
    """#459 の前の正本を読めるか（浅い clone では読めない）。"""
    if shutil.which("git") is None:
        return False
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{BEFORE}^{{commit}}"],
                       capture_output=True)
    return r.returncode == 0


def _before(rel: str) -> bytes:
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE}:{rel}"], capture_output=True, check=True)
    return r.stdout


class TheTransitionTest(unittest.TestCase):
    """**移りの扱い**（#406。 2026-12-12 の利用者の決定 a）。

    #459 が中身を変えた道に限り、 写しが #459 の前の正本の中身と同じなら受ける。 段 2 の Pull Request が merge
    するまで、 写しを持つ Repository の照合が落ちないため。 前の中身でも今の中身でもない写しと、 #459 が変えて
    いない道には効かないこと。 .github の 2 本目（`SHARED` を縮める Pull Request）で、 この扱いとこの試験を外す。
    """

    def _main(self, target: Path, canonical: Path, previous: dict) -> tuple:
        """表を差し替えて、 照合を同じ process で流す。"""
        out, err = io.StringIO(), io.StringIO()
        env = dict(os.environ, CI_ROOT=str(target), CANONICAL_ROOT=str(canonical))
        with unittest.mock.patch.dict(os.environ, env, clear=True), \
                unittest.mock.patch.object(C, "PREVIOUS", previous), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = C.main()
        return code, out.getvalue() + err.getvalue()

    def _trees(self, base: Path) -> tuple:
        can, tgt = base / "can", base / "tgt"
        _canonical_tree(can)
        _canonical_tree(tgt)
        return can, tgt

    def test_a_copy_of_the_previous_canonical_passes(self) -> None:
        """前の中身の写しを受けること（受けたことを出す）。"""
        rel, old = "dev/make_venvs.py", b"# the previous canonical\n"
        with tempfile.TemporaryDirectory() as td:
            can, tgt = self._trees(Path(td))
            (tgt / rel).write_bytes(old)
            code, out = self._main(tgt, can, {rel: C.blob_hash(old)})
            self.assertEqual(code, 0, out[-400:])
            self.assertIn("移りの扱い: 前の正本（#459 の前）の中身の写し 1 件", out)
            self.assertIn(f"  {rel}", out)
            self.assertIn("移りの間だけ受ける前の正本の中身を含む", out)

    def test_a_copy_that_is_neither_previous_nor_current_fails(self) -> None:
        """前の中身でも今の中身でもない写しを断ること。"""
        rel, old = "dev/make_venvs.py", b"# the previous canonical\n"
        with tempfile.TemporaryDirectory() as td:
            can, tgt = self._trees(Path(td))
            for other in (old + b"# drift\n", (can / rel).read_bytes() + b"\n# drift\n"):
                with self.subTest(other=other[-20:]):
                    (tgt / rel).write_bytes(other)
                    code, out = self._main(tgt, can, {rel: C.blob_hash(old)})
                    self.assertEqual(code, 1, out[-400:])
                    self.assertIn("NG: 正本とずれている複製 1 件", out)
                    self.assertIn(f"  {rel}", out)
                    self.assertNotIn("移りの扱い:", out)

    def test_a_path_the_pr_did_not_change_gets_no_transition(self) -> None:
        """#459 が変えていない道には効かないこと（ほかの道の前の中身と同じ写しでも断る）。"""
        named, other, old = "dev/make_venvs.py", "scripts/ci/basic_checks.py", b"# the previous canonical\n"
        with tempfile.TemporaryDirectory() as td:
            can, tgt = self._trees(Path(td))
            (tgt / other).write_bytes(old)
            code, out = self._main(tgt, can, {named: C.blob_hash(old)})
            self.assertEqual(code, 1, out[-400:])
            self.assertIn(f"  {other}", out)
            self.assertNotIn("移りの扱い:", out)
        for rel in set(C.SHARED) - CHANGED_BY_THE_PR:
            with self.subTest(file=rel):
                self.assertNotIn(rel, C.PREVIOUS)

    def test_the_table_names_only_the_paths_the_pr_changed(self) -> None:
        """表は #459 が変えた照合の対象の道だけを、 blob の hash で名指しすること（広げない）。"""
        self.assertEqual(set(C.PREVIOUS), CHANGED_BY_THE_PR)
        for rel, digest in C.PREVIOUS.items():
            with self.subTest(file=rel):
                self.assertIn(rel, C.SHARED)
                self.assertRegex(digest, r"\A[0-9a-f]{40}\Z")
                # 今の正本の中身を前の中身として名指ししていない（名指しは、 正本が変えた道だけ）
                self.assertNotEqual(C.blob_hash((ROOT / rel).read_bytes()), digest)

    @unittest.skipIf(shutil.which("git") is None, "git が無い")
    def test_the_hash_is_the_git_blob_hash(self) -> None:
        for data in (b"", b"a\n", "日本語\r\n".encode("utf-8")):
            with self.subTest(data=data):
                r = subprocess.run(["git", "hash-object", "--stdin"], input=data, capture_output=True, check=True)
                self.assertEqual(C.blob_hash(data), r.stdout.decode().strip())

    @unittest.skipUnless(_history(), "#459 の前の正本を読めない（浅い clone）")
    def test_the_real_previous_copies_pass_and_nowhere_else(self) -> None:
        """表の hash が #459 の前の正本の中身と合い、 その写しを受けること。 同じ中身をほかの道に置けば断ること。"""
        with tempfile.TemporaryDirectory() as td:
            can, tgt = self._trees(Path(td))
            for rel in sorted(C.PREVIOUS):
                old = _before(rel)
                self.assertEqual(C.blob_hash(old), C.PREVIOUS[rel], rel)
                (tgt / rel).write_bytes(old)
            r = subprocess.run([sys.executable, "-B", str(CHECKER)], capture_output=True, text=True,
                               env=dict(os.environ, CI_ROOT=str(tgt), CANONICAL_ROOT=str(can)))
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-600:])
            self.assertIn(f"中身の写し {len(C.PREVIOUS)} 件を受けました", out)
            # 前の中身を、 #459 が変えていない道（ガード）に置けば断る
            (tgt / ".claude/hooks/guard-main.sh").write_bytes(_before("scripts/ci/test_guard_main.sh"))
            r = subprocess.run([sys.executable, "-B", str(CHECKER)], capture_output=True, text=True,
                               env=dict(os.environ, CI_ROOT=str(tgt), CANONICAL_ROOT=str(can)))
            self.assertEqual(r.returncode, 1, (r.stdout + r.stderr)[-600:])
            self.assertIn(".claude/hooks/guard-main.sh", r.stderr)


class ItIsWiredIntoTheReusableWorkflowTest(unittest.TestCase):
    """**呼ばれていなければ意味が無い。**"""

    def test_the_workflow_calls_it(self) -> None:
        wf = (ROOT / ".github" / "workflows"
              / "basic-checks-reusable.yml").read_text(encoding="utf-8")
        self.assertIn("copy_sync_check.py", wf)
        self.assertIn("CANONICAL_ROOT", wf)


if __name__ == "__main__":
    unittest.main()
