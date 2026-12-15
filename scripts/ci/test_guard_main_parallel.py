#!/usr/bin/env python3
"""ガードの回帰テスト（`test_guard_main.sh`）を組に分けて同時に流す形を確かめる（MirumeAI/.github#486）。

回帰テストは、 件を組に分けて、 組を同時に流す（組の数は `GUARD_TEST_JOBS`。 1 なら 1 件ずつ順に流す）。 ここでは、
組に分けても 1 件ずつ順に流したときと同じ件が同じ入力で 1 度ずつ流れ、 出す行（落ちた件の行・最後の行）と終了コードが
同じになること、 どれかの組が落ちる・終わりまで流れない・件の外で数えると全体が落ちることを照らす。

件の中身は、 速さのため偽の hook（入力の中身で答えを決め、 呼ばれた入力を記録に残す）で流す。 本物の hook の全件の合否は、
正本の検査の最上段（「guard-main.sh の回帰テスト」の段）が組に分けて流して確かめる。 一部だけ流す形
（`GUARD_TEST_PART`。 ほかの試験の中で、 呼び手の Repository の配線だけを確かめるとき）は、 本物の hook で照らす。
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = HERE / "test_guard_main.sh"
REAL_HOOK = ROOT / ".claude" / "hooks" / "guard-main.sh"
SETTINGS = ROOT / ".claude" / "settings.json"

_spec = importlib.util.spec_from_file_location("run_required_verification", HERE / "run_required_verification.py")
RV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RV)

#: 偽の hook。 入力（payload）・場所・環境の一部を、 一時の dir の名前を伏せて 1 行にまとめ、 その cksum で答えを決める
#: （同じ入力なら、 どの組で流しても同じ答え。 およそ 3 件に 1 件を拒否するので、 どの組にも落ちる件が出る）。 呼ばれた
#: 入力の cksum と、 流した組の印を記録に足す
STUB = r"""#!/bin/sh
p="$(cat)"
w="$(printf '%s\n%s\n%s\n' "$(pwd)" "$p" "$(env | grep -E '^(PATH|HOME|PYTHONPATH|PYTHONIOENCODING|CLAUDE_PROJECT_DIR|MIRUME_[A-Z_]*)=' | sort)" \
     | sed "s#$STUB_TMP/tmp\.[A-Za-z0-9]*#<W>#g")"
h="$(printf '%s' "$w" | cksum | cut -d' ' -f1)"
printf '%s %s\n' "$h" "${_GUARD_TEST_SHARD:-none}" >> "$STUB_LOG"
[ $((h % 3)) -eq 0 ] && exit 2
exit 0
"""

#: 入力（payload）を作る python3 の代わり（速さのため。 回帰テストは件ごとに python3 で入力を作る）。 入力を作る呼び出し
#: （script に tool_name がある）にだけ、 道具と命令をつないだ文を返す。 ほかの呼び出しは本物の python3 に渡す
FAKE_PY = """#!/bin/sh
case "$2" in *tool_name*) printf '%s|%s' "$3" "$4"; exit 0;; esac
exec {real} "$@"
"""

#: 本物の hook を包み、 設定のフックから呼ばれた（CLAUDE_PROJECT_DIR がある）`ls` だけを拒否する hook。 回帰テストの
#: 「Bash: ふつうの命令」の件（呼び手の設定を照らす件。 一部だけ流すときも流れる）だけが落ちる
FLIP_LS = """#!/bin/sh
p="$(cat)"
if [ -n "${{CLAUDE_PROJECT_DIR:-}}" ] && [ "$p" = '{{"tool_name": "Bash", "tool_input": {{"command": "ls"}}}}' ]; then exit 2; fi
printf '%s' "$p" | exec bash {real}
"""

_NG = re.compile(r"^  NG  ", re.M)
_SUMMARY = re.compile(r"^合格 (\d+) / 不合格 (\d+)$", re.M)
_PART_SUMMARY = re.compile(r"^合格 (\d+) / 不合格 (\d+)（一部だけ: ", re.M)


class _Caller:
    """呼び手の Repository（`CI_ROOT`）と一時の置き場。 hook は渡した物、 設定は正本の `.claude/settings.json`。"""

    def __init__(self, hook: str, *, fake_python: bool = False, script: "str | None" = None) -> None:
        self._td = tempfile.TemporaryDirectory()
        base = Path(self._td.name)
        self.root = base / "caller"
        (self.root / ".claude" / "hooks").mkdir(parents=True)
        h = self.root / ".claude" / "hooks" / "guard-main.sh"
        h.write_text(hook, encoding="utf-8")
        h.chmod(0o755)
        shutil.copy(SETTINGS, self.root / ".claude" / "settings.json")
        self.tmp = base / "t"                    # 回帰テストの一時の dir の置き場（偽の hook が名前を伏せる）
        self.tmp.mkdir()
        self.log = base / "calls.log"
        self.script = SCRIPT
        if script is not None:                   # 書き換えた回帰テスト（組の落ち方を照らす）
            self.script = base / "test_guard_main.sh"
            self.script.write_text(script, encoding="utf-8")
        self.path = os.environ.get("PATH", "")
        if fake_python:
            d = base / "py"
            d.mkdir()
            (d / "python3").write_text(FAKE_PY.format(real=shutil.which("python3")), encoding="utf-8")
            (d / "python3").chmod(0o755)
            self.path = f"{d}{os.pathsep}{self.path}"

    def close(self) -> None:
        self._td.cleanup()

    def run(self, jobs: "int | None", part: "str | None" = None, log: "Path | None" = None,
            extra: "dict | None" = None) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("GUARD_TEST_", "_GUARD_TEST_")) and k != "TMPDIR"}
        env.update(CI_ROOT=str(self.root), TMPDIR=str(self.tmp), PATH=self.path, STUB_TMP=str(self.tmp),
                   STUB_LOG=str(log or self.log))
        if jobs is not None:
            env["GUARD_TEST_JOBS"] = str(jobs)
        if part is not None:
            env["GUARD_TEST_PART"] = part
        env.update(extra or {})
        return subprocess.run(["bash", str(self.script)], env=env, capture_output=True, text=True, timeout=900)


def _same_lines(out: str) -> str:
    """組の数の行（組の数だけが違う）を除き、 長い文の件の落ちた行の CPU の秒（測った値）を伏せた出力。"""
    return "\n".join(re.sub(r"・CPU [0-9.]+ 秒（", "・CPU <秒> 秒（", ln)
                     for ln in out.splitlines() if not ln.startswith("組の数: "))


def _inject(after: str, line: str) -> str:
    """回帰テストの、 `after` の行（1 つだけある）の後に行を足した写し。"""
    text = SCRIPT.read_text(encoding="utf-8")
    lines = text.split("\n")
    hits = [i for i, ln in enumerate(lines) if ln == after]
    assert len(hits) == 1, (after, hits)
    lines.insert(hits[0] + 1, line)
    return "\n".join(lines)


#: 組の処理を始めた直後（試しの Repository を作る前。 どの件より前）と、 最後の件（呼び手の設定を照らす件の終わり）の後
AFTER_SETUP = "trap 'rm -rf \"$WORK\"' EXIT"
LAST_CASE = "always_end"


class SplitRunsMatchOneByOneTest(unittest.TestCase):
    """**組に分けても、 1 件ずつ順に流したときと同じ件が同じ入力で 1 度ずつ流れ、 出す行と終了コードが同じ。**"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.caller = _Caller(STUB, fake_python=True)
        logs = {n: cls.caller.root.parent / f"calls.{n}.log" for n in (1, 2, 3, 8)}

        def go(n: int):
            return n, cls.caller.run(n, log=logs[n])
        with ThreadPoolExecutor(max_workers=4) as ex:
            cls.runs = dict(ex.map(go, logs))
        cls.calls = {n: logs[n].read_text(encoding="utf-8").splitlines() if logs[n].exists() else []
                     for n in logs}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.caller.close()

    def test_one_by_one_is_the_reference(self) -> None:
        r = self.runs[1]
        self.assertIn("組の数: 1（", r.stdout)
        m = _SUMMARY.findall(r.stdout)
        self.assertEqual(len(m), 1, r.stdout[-600:])
        passed, failed = map(int, m[0])
        self.assertGreater(passed, 100)
        self.assertGreater(failed, 100, "偽の hook で落ちる件が出ていない")
        self.assertEqual(len(_NG.findall(r.stdout)), failed)
        self.assertEqual(r.returncode, 1)
        self.assertEqual({c.split()[1] for c in self.calls[1]}, {"none"})

    def test_every_split_gives_the_same_output_and_status(self) -> None:
        ref = self.runs[1]
        for n in (2, 3, 8):
            with self.subTest(jobs=n):
                r = self.runs[n]
                self.assertIn(f"組の数: {n}（", r.stdout)
                self.assertEqual(_same_lines(r.stdout), _same_lines(ref.stdout))
                self.assertEqual(r.returncode, ref.returncode)

    def test_every_case_ran_once_with_the_same_input(self) -> None:
        """hook が呼ばれた入力（場所・payload・環境。 一時の dir の名前を伏せた物）の並びが、 順を除いて同じ。"""
        ref = sorted(c.split()[0] for c in self.calls[1])
        self.assertGreater(len(ref), 800)
        for n in (2, 3, 8):
            with self.subTest(jobs=n):
                self.assertEqual(sorted(c.split()[0] for c in self.calls[n]), ref)

    def test_every_split_ran_cases_and_got_both_answers(self) -> None:
        """どの組も件を流し、 どの組でも偽の hook の答えが分かれた（どの組にも落ちた件があり、 その行も出ている。 上の照らし）。"""
        for n in (2, 3, 8):
            with self.subTest(jobs=n):
                shards = {}
                for c in self.calls[n]:
                    h, s = c.split()
                    shards.setdefault(s, []).append(int(h) % 3 == 0)
                self.assertEqual(sorted(shards), sorted(f"{i}/{n}" for i in range(n)))
                for s, denied in shards.items():
                    self.assertTrue(any(denied) and not all(denied), s)


class OnePartTest(unittest.TestCase):
    """**一部だけ流す形（`GUARD_TEST_PART`）は、 本物の hook で、 組に分けても同じに流れ、 呼び手の設定を照らす件を必ず流す。**"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.real = _Caller(REAL_HOOK.read_text(encoding="utf-8"))
        cls.flip = _Caller(FLIP_LS.format(real=REAL_HOOK))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.real.close()
        cls.flip.close()

    def test_a_part_passes_alike_split_or_not(self) -> None:
        one, split = self.real.run(1, "2/40"), self.real.run(4, "2/40")
        for r in (one, split):
            self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-400:])
            self.assertIn(f"検証する hook: {self.real.root}/.claude/hooks/guard-main.sh", r.stdout)
            self.assertIn("一部だけ流す: 件の組 2/40", r.stdout)
            self.assertEqual(_SUMMARY.findall(r.stdout), [], "一部だけの行を、 全部の件数の形で出した")
            m = _PART_SUMMARY.findall(r.stdout)
            self.assertEqual(len(m), 1, r.stdout[-400:])
            self.assertEqual(m[0][1], "0")
            self.assertGreater(int(m[0][0]), 20)
        self.assertEqual(_same_lines(one.stdout), _same_lines(split.stdout))

    def test_one_failing_case_in_one_split_fails_the_whole_and_is_named(self) -> None:
        """設定のフックから呼ばれた `ls` だけを拒否する hook では、 その 1 件だけが落ち、 全体が落ちる（1 件ずつでも組でも）。"""
        for n in (1, 4):
            with self.subTest(jobs=n):
                r = self.flip.run(n, "3/40")
                self.assertEqual(r.returncode, 1, r.stdout[-800:])
                self.assertEqual(_NG.findall(r.stdout), ["  NG  "], r.stdout[-800:])
                self.assertIn("  NG  期待=ALLOW 実際=DENY   [.claude/settings.json] Bash: ふつうの命令", r.stdout)
                self.assertEqual(_PART_SUMMARY.findall(r.stdout)[0][1], "1")

    def test_the_caller_hook_is_the_one_tested(self) -> None:
        """呼び手の hook が何でも通す物なら、 一部だけでも落ちる（正本の hook を見ていない）。"""
        allow = _Caller("#!/bin/sh\ncat >/dev/null\nexit 0\n")
        try:
            r = allow.run(2, "1/40")
        finally:
            allow.close()
        self.assertEqual(r.returncode, 1)
        self.assertGreater(len(_NG.findall(r.stdout)), 5, r.stdout[-800:])

    def test_the_caller_settings_are_checked_in_every_part(self) -> None:
        """呼び手の設定にガードのフックが無ければ、 どの一部でも落ちる。"""
        bare = _Caller(REAL_HOOK.read_text(encoding="utf-8"))
        try:
            (bare.root / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
            for part in ("1/40", "17/40"):
                with self.subTest(part=part):
                    r = bare.run(3, part)
                    self.assertEqual(r.returncode, 1)
                    self.assertIn(".claude/settings.json のガードのフックの数（Bash 0・Edit 0。", r.stdout)
        finally:
            bare.close()


class AFailingSplitFailsTheWholeTest(unittest.TestCase):
    """**組が終わりまで流れない・件の数がずれる・件の外で数えると、 全体が落ち、 そう出す。**"""

    def _run(self, script: str, jobs: int = 3, hook: "str | None" = None, part: str = "1/30"):
        c = _Caller(hook or REAL_HOOK.read_text(encoding="utf-8"), script=script)
        try:
            return c.run(jobs, part)
        finally:
            c.close()

    def test_the_unchanged_copy_passes(self) -> None:
        r = self._run(_inject(AFTER_SETUP, ""))
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-400:])

    def test_a_split_that_is_killed(self) -> None:
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "1/3" ] || kill -9 $$'))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertIn("  NG  組 2/3 が終わりまで流れなかった（終了コード 137）", r.stdout)
        self.assertIn("  NG  流した件の数が違う（", r.stdout)

    def test_a_split_that_ends_with_another_status(self) -> None:
        """数えた結果を書いた後でも、 組が決まった終了コード（3）で終わらなければ落ちる。"""
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "1/3" ] || trap \'rm -rf "$WORK"; exit 7\' EXIT'))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertIn("  NG  組 2/3 が終わりまで流れなかった（終了コード 7）", r.stdout)

    def test_two_splits_that_run_the_same_cases(self) -> None:
        """2 つの組が同じ件を流したと数えたら落ちる（組 2 が、 組 1 の流す最初の件も流したと数える）。"""
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "1/3" ] || _RAN=" 1"'))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertIn("  NG  同じ件を 2 つの組で流した（件 ", r.stdout)

    def test_a_split_that_stops_early_with_zero(self) -> None:
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "2/3" ] || exit 0'))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertIn("  NG  組 3/3 が終わりまで流れなかった（終了コード 0）", r.stdout)

    def test_the_failed_lines_stay_when_the_first_split_stops(self) -> None:
        """見出しと件の位置を出す組 1 が止まっても、 ほかの組の落ちた件の行は出る。"""
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "0/3" ] || kill -9 $$'),
                      hook="#!/bin/sh\ncat >/dev/null\nexit 0\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("  NG  組 1/3 が終わりまで流れなかった", r.stdout)
        self.assertIn("  NG  期待=DENY  実際=ALLOW", r.stdout)

    def test_counting_outside_a_case(self) -> None:
        """件の外で数えると（組の数だけ重なる）、 組ではそう出して落ちる（前の件を流した組のほかの組が、 そう出す）。"""
        r = self._run(_inject(AFTER_SETUP, "PASS=$((PASS+1))"))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        for i in (1, 2, 3):
            self.assertIn(f"  NG  組 {i}/3 で、 件の外で合格・不合格を 1 回数えた", r.stdout)
        r = self._run(_inject(LAST_CASE, "PASS=$((PASS+1))"))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertEqual(len(re.findall(r"^  NG  組 \d/3 で、 件の外で合格・不合格を 1 回数えた", r.stdout, re.M)), 2,
                         r.stdout[-800:])

    def test_a_split_that_counts_cases_differently(self) -> None:
        r = self._run(_inject(AFTER_SETUP, '[ "${_GUARD_TEST_SHARD:-}" != "1/3" ] || _mine'))
        self.assertEqual(r.returncode, 1, r.stdout[-800:])
        self.assertIn("  NG  組の数えた件の数が違う（", r.stdout)


class SettingsTest(unittest.TestCase):
    """**組の数と一部の値の誤りは、 何も流さずに止まる。 組の印を外から渡しても、 0 で終わらない。**"""

    def setUp(self) -> None:
        self.c = _Caller("#!/bin/sh\ncat >/dev/null\nexit 0\n")

    def tearDown(self) -> None:
        self.c.close()

    def test_bad_values_stop(self) -> None:
        rec = str(self.c.tmp)
        cases = [{"GUARD_TEST_JOBS": v} for v in ("0", "65", "x", "", "08", " 2", "2 ")]
        cases += [{"GUARD_TEST_PART": v} for v in ("0/3", "4/3", "1/0", "", "1", "1/3/5", "01/3", "a/b")]
        # 組の印は、 2 つがそろい、 番が組の数より小さく、 置き場があるときだけ受ける
        cases += [{"_GUARD_TEST_SHARD": "0/2"}, {"_GUARD_TEST_REC": rec},
                  {"_GUARD_TEST_SHARD": "2/2", "_GUARD_TEST_REC": rec},
                  {"_GUARD_TEST_SHARD": "00/2", "_GUARD_TEST_REC": rec},
                  {"_GUARD_TEST_SHARD": "0/2", "_GUARD_TEST_REC": rec + "/no_such_dir"}]
        for extra in cases:
            with self.subTest(**extra):
                r = self.c.run(None, extra=extra)
                self.assertEqual(r.returncode, 2, (r.stdout[-300:], r.stderr[-300:]))
                self.assertNotIn("== ", r.stdout, "止まらずに流した")
                self.assertNotIn("合格", r.stdout)

    def test_a_split_mark_from_outside_never_passes(self) -> None:
        """組の印をそろえて外から渡すと、 組として流れ、 最後の行を出さず、 終了コード 3 で終わる。"""
        rec = self.c.tmp / "rec"
        rec.mkdir()
        r = self.c.run(None, "1/200", extra={"_GUARD_TEST_SHARD": "0/1", "_GUARD_TEST_REC": str(rec)})
        self.assertEqual(r.returncode, 3, r.stdout[-300:])
        self.assertNotIn("合格", r.stdout)
        self.assertNotIn("検証する hook", r.stdout)

    def test_the_default_follows_the_cpus_up_to_eight(self) -> None:
        bin_ = self.c.root.parent / "bin"
        bin_.mkdir()
        for said, want in (("3", "3"), ("64", "8"), ("abc", "1")):
            with self.subTest(nproc=said):
                (bin_ / "nproc").write_text(f"#!/bin/sh\necho {said}\n", encoding="utf-8")
                (bin_ / "nproc").chmod(0o755)
                r = self.c.run(None, "1/200", extra={"PATH": f"{bin_}{os.pathsep}{self.c.path}"})
                self.assertIn(f"組の数: {want}（", r.stdout)
                self.assertEqual(len(_PART_SUMMARY.findall(r.stdout)), 1, r.stdout[-300:])


class TheCountIsReadAsBeforeTest(unittest.TestCase):
    """**Required Verification の道具は、 全部を流した最後の行だけを件数として読む**（一部だけの行は数えない）。"""

    def test_the_tool_reads_the_whole_and_not_a_part(self) -> None:
        whole = "検証する hook: x\n組の数: 8（GUARD_TEST_JOBS。 1 なら 1 件ずつ順に流す）\n== a ==\n\n合格 894 / 不合格 0\n"
        part = whole.replace("合格 894 / 不合格 0", "合格 30 / 不合格 0（一部だけ: 件の組 1/40 と呼び手の設定の件。 全部の件数ではない）")
        self.assertEqual(RV._counts(whole)[0], 894)
        self.assertEqual(RV._counts(part)[0], 0)
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('echo "合格 $1 / 不合格 $2（一部だけ: ', text)
        self.assertIn('else echo "合格 $1 / 不合格 $2"; fi', text)


class TheWholeRunsAtTheTopTest(unittest.TestCase):
    """**検査の段は、 回帰テストを一部だけにしない**（一部の値と組の印を workflow に書かない）。"""

    def test_no_workflow_runs_a_part(self) -> None:
        files = sorted((ROOT / ".github" / "workflows").glob("*.yml")) + sorted(
            (ROOT / "templates").rglob("*.yml"))
        self.assertTrue(files)
        for f in files:
            with self.subTest(file=str(f.relative_to(ROOT))):
                self.assertNotIn("GUARD_TEST_PART", f.read_text(encoding="utf-8"))
                self.assertNotIn("_GUARD_TEST_", f.read_text(encoding="utf-8"))

    def test_the_workflow_runs_this_test(self) -> None:
        wf = (ROOT / ".github" / "workflows" / "basic-checks.yml").read_text(encoding="utf-8")
        self.assertIn("run: bash scripts/ci/test_guard_main.sh\n", wf)
        self.assertIn("run: python scripts/ci/test_guard_main_parallel.py\n", wf)


if __name__ == "__main__":
    unittest.main()
