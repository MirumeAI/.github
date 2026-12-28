#!/usr/bin/env python3
"""`rv_slot.py`（手元の試験を、 正本の検査と同じ枠を取って流す道具。 #599）の試験。

守ること:
  ・命令を流して、 その終了コードと標準出力をそのまま返す（道具の行は標準エラー）。 流す間は枠を持つ
  ・枠が空くまで待ち（何を待っているかを出す）、 `--no-wait` なら流さずに 125、 `--wait-limit` を超えたら流さずに 125
  ・`--slots N` は、 N 個が全部取れるまで流さない
  ・ほかの検査には、 持ち主が「手元の試験（rv_slot.py）」と見え、 命令は書かない。 錠の部品は正本の検査の道具の物を使い、
    写さない
  ・nice を正本の検査と同じ既定で下げ、 `--nice` の値を命令が受け継ぐ
  ・命令が残した後ろの処理を止める。 止められたら命令の組を止めて枠を返す（128 + 合図の番号）
  ・環境を変えずに命令へ渡す（正本の検査の道具の読み込みが外す GIT_ の変数も）
  ・引数の誤り・枠の数を超える `--slots`・使えない枠の数の環境変数は 125、 見つからない命令は 127
  ・`count` は、 流れている正本の検査の上の層の数だけを出す。 包みの shell・名前が命令の文に入っただけの process・
    上の層の検査の子孫（試験の中で起こす検査）は数えない（#619）
  ・機械の全部の利用者が分け合う置き場（`MIRUME_SHARED_DIR`。 #726）を渡すと、 その下の錠で枠を取り、 ほかの利用者の
    検査は使っている枠の数だけを出す。 使えない形の置き場では、 利用者ごとに戻さずに流さずに 125

錠の置き場は試験ごとの一時の置き場（`MIRUME_RV_LOCK_DIR`・`MIRUME_SHARED_DIR`）で、 本物の利用者の置き場と、 本物の
分け合う置き場に触れない。
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "rv_slot.py"
sys.path.insert(0, str(HERE))

import run_required_verification as R  # noqa: E402
import rv_slot as S  # noqa: E402

#: 子の process が、 枠のロックのうち取れない（ほかが持つ）物を数えて出す
COUNT_HELD = (
    "import fcntl, os\n"
    "d = os.path.join(os.environ['MIRUME_RV_LOCK_DIR'], 'rv-locks')\n"
    "n = 0\n"
    "for i in range(int(os.environ['MIRUME_RV_SLOTS'])):\n"
    "    fd = os.open(os.path.join(d, 'required-verification-slot-%d.lock' % i), os.O_RDWR)\n"
    "    try:\n"
    "        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "    except BlockingIOError:\n"
    "        n += 1\n"
    "    finally:\n"
    "        os.close(fd)\n"
    "print(n)\n")
#: ほかの検査の持ち主の記録（架空の Repository）
OTHER = {"repository": "ExampleOrg/tool-a", "head": "a" * 40, "started": "2026-12-23 10:00:00", "pid": 1}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.locks = self.root / "locks"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("MIRUME_RV_") and k != R.SHARED_ENV}
        self.env.update(MIRUME_RV_LOCK_DIR=str(self.locks), MIRUME_RV_SLOTS="2", MIRUME_RV_WAIT_REPORT="1")
        self.held: list = []
        self.addCleanup(self.release_all)

    def run_tool(self, *args: str, env: "dict | None" = None, timeout: int = 120) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(TOOL), *args], env=env or self.env, capture_output=True,
                              text=True, timeout=timeout)

    def start(self, *args: str) -> tuple:
        out, err = self.root / f"out-{time.monotonic_ns()}", self.root / f"err-{time.monotonic_ns()}"
        fo, fe = open(out, "w", encoding="utf-8"), open(err, "w", encoding="utf-8")
        self.addCleanup(fo.close)
        self.addCleanup(fe.close)
        proc = subprocess.Popen([sys.executable, "-B", str(TOOL), *args], env=self.env, stdout=fo, stderr=fe)

        def finish():
            if proc.poll() is None:
                proc.kill()
            proc.wait(30)
        self.addCleanup(finish)
        return proc, err

    def slot_file(self, i: int) -> Path:
        d = self.locks / "rv-locks"
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        return d / f"required-verification-slot-{i}.lock"

    def hold(self, i: int, info: dict = OTHER) -> int:
        """枠 i を、 ほかの検査として持つ（この試験の process の flock。 持ち主の記録も書く）。"""
        fd = os.open(self.slot_file(i), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps(info).encode("utf-8"), 0)
        self.held.append(fd)
        return fd

    def release(self, fd: int) -> None:
        if fd in self.held:
            self.held.remove(fd)
            os.close(fd)

    def release_all(self) -> None:
        for fd in list(self.held):
            self.release(fd)

    def wait_for(self, cond, what: str, proc=None, err: "Path | None" = None, limit: float = 60) -> None:
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if cond():
                return
            if proc is not None and proc.poll() is not None:
                break
            time.sleep(0.1)
        self.fail(f"{what} を待てませんでした: {err.read_text(encoding='utf-8') if err else ''}")


class RunTest(Base):
    def test_the_command_runs_and_its_code_and_output_come_back(self) -> None:
        p = self.run_tool("run", "--", sys.executable, "-c",
                          "import sys; print('出力'); sys.stderr.write('誤り\\n'); sys.exit(3)")
        self.assertEqual(p.returncode, 3, p.stderr)
        self.assertEqual(p.stdout, "出力\n")              # 道具の行は標準出力に混ぜない
        self.assertIn("誤り", p.stderr)
        self.assertIn("正本の検査と分け合う枠: 1 を取った（枠 2・ほかの検査が使っている枠 0）", p.stderr)

    def test_the_slots_are_held_while_the_command_runs(self) -> None:
        for args, want in (((), "1"), (("--slots", "2"), "2")):
            with self.subTest(args=args):
                p = self.run_tool("run", *args, "--", sys.executable, "-c", COUNT_HELD)
                self.assertEqual((p.returncode, p.stdout.strip()), (0, want), p.stderr)
        # 終わったら返す（どの枠も取れる）
        for i in range(2):
            self.release(self.hold(i))

    def test_it_waits_for_a_free_slot(self) -> None:
        mark = self.root / "ran"
        fds = [self.hold(0), self.hold(1)]
        proc, err = self.start("run", "--", "touch", str(mark))
        self.wait_for(lambda: "同じ利用者の別の検査が流れているので、 終わるまで待ちます（ExampleOrg/tool-a・head aaaaaaaaaaaa"
                      in err.read_text(encoding="utf-8"), "枠の待ちの知らせ", proc, err)
        self.wait_for(lambda: "まだ待っています" in err.read_text(encoding="utf-8"), "まだ待っている知らせ", proc, err)
        self.assertFalse(mark.exists(), "枠が空く前に流した")
        self.release(fds[1])
        self.assertEqual(proc.wait(60), 0, err.read_text(encoding="utf-8"))
        self.assertTrue(mark.exists())

    def test_no_wait_and_the_wait_limit_stop_without_running(self) -> None:
        mark = self.root / "ran"
        self.hold(0)
        self.hold(1)
        p = self.run_tool("run", "--no-wait", "--", "touch", str(mark))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertIn("--no-wait なので待たずに止めます", p.stderr)
        p = self.run_tool("run", "--wait-limit", "2", "--", "touch", str(mark))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertIn("待ちの上限（--wait-limit 2 秒）を超えたので止めます", p.stderr)
        self.assertFalse(mark.exists())
        self.assertNotIn("命令を流します", p.stderr)

    def test_all_n_slots_are_taken_before_running(self) -> None:
        """`--slots 2` は、 1 つしか空いていなければ流さない（空いた分だけで流し始めない）。"""
        mark = self.root / "ran"
        fd = self.hold(0)
        p = self.run_tool("run", "--slots", "2", "--no-wait", "--", "touch", str(mark))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertFalse(mark.exists(), "枠が 1 つだけで流した")
        proc, err = self.start("run", "--slots", "2", "--", "touch", str(mark))
        self.wait_for(lambda: "終わるまで待ちます" in err.read_text(encoding="utf-8"), "枠の待ちの知らせ", proc, err)
        time.sleep(2)
        self.assertFalse(mark.exists(), "枠が 1 つだけで流した")
        self.release(fd)
        self.assertEqual(proc.wait(60), 0, err.read_text(encoding="utf-8"))
        self.assertTrue(mark.exists())
        self.assertIn("正本の検査と分け合う枠: 2 を取った", err.read_text(encoding="utf-8"))

    def test_others_see_the_holder_without_the_command(self) -> None:
        go = self.root / "go"
        proc, err = self.start("run", "--", sys.executable, "-c",
                               f"import os, time\nwhile not os.path.exists({str(go)!r}): time.sleep(0.1)\n")
        self.wait_for(lambda: "命令を流します" in err.read_text(encoding="utf-8"), "命令の始まり", proc, err)
        records = [self.slot_file(i).read_text(encoding="utf-8") for i in range(2)]
        mine = [json.loads(r) for r in records if r]
        self.assertEqual([m["repository"] for m in mine], [S.HOLDER])
        self.assertNotIn("head", mine[0])
        self.assertNotIn(str(go), "".join(records))
        fd = os.open(self.slot_file(0), os.O_RDWR)
        try:
            self.assertIn(S.HOLDER, R._holder(fd, "ExampleOrg/tool-a"))
        finally:
            os.close(fd)
        go.touch()
        self.assertEqual(proc.wait(60), 0, err.read_text(encoding="utf-8"))

    def test_the_priority_is_lowered_like_the_canonical_check(self) -> None:
        show = [sys.executable, "-c", "import os; print(os.nice(0))"]
        p = self.run_tool("run", "--", *show)
        self.assertEqual((p.returncode, int(p.stdout)), (0, max(os.nice(0), R.DEFAULT_NICE)), p.stderr)
        p = self.run_tool("run", "--nice", "19", "--", *show)
        self.assertEqual((p.returncode, int(p.stdout)), (0, 19), p.stderr)
        self.assertEqual(S._parser().parse_args(["run"]).nice, R.DEFAULT_NICE)

    def test_the_environment_is_passed_unchanged(self) -> None:
        env = dict(self.env, GIT_DIR=str(self.root / "no-repo"), EXAMPLE_VALUE="値")
        p = self.run_tool("run", "--", sys.executable, "-c",
                          "import os; print(os.environ['GIT_DIR']); print(os.environ['EXAMPLE_VALUE'])", env=env)
        self.assertEqual((p.returncode, p.stdout), (0, f"{self.root / 'no-repo'}\n値\n"), p.stderr)


class StopTest(Base):
    @staticmethod
    def alive(pid: int) -> bool:
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (OSError, IndexError):
            return False
        return state != "Z"

    def test_what_the_command_leaves_behind_is_stopped(self) -> None:
        pidfile = self.root / "pid"
        p = self.run_tool("run", "--", "bash", "-c", f'sleep 120 >/dev/null 2>&1 & echo $! > "{pidfile}"')
        self.assertEqual(p.returncode, 0, p.stderr)
        pid = int(pidfile.read_text())
        self.wait_for(lambda: not self.alive(pid), "後ろの処理の終わり", limit=15)

    def test_a_stopped_tool_stops_the_command_and_gives_the_slot_back(self) -> None:
        pidfile = self.root / "pid"
        proc, err = self.start("run", "--slots", "2", "--", sys.executable, "-c",
                               f"import os, time\nopen({str(pidfile)!r}, 'w').write(str(os.getpid()))\ntime.sleep(120)\n")
        self.wait_for(lambda: pidfile.exists() and pidfile.read_text(), "命令の始まり", proc, err)
        pid = int(pidfile.read_text())
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(60), 128 + signal.SIGTERM, err.read_text(encoding="utf-8"))
        self.assertIn("命令の process の組を止めて、 枠を返します", err.read_text(encoding="utf-8"))
        self.wait_for(lambda: not self.alive(pid), "命令の終わり", limit=15)
        for i in range(2):
            self.release(self.hold(i))  # 返した（取れる）

    def test_a_tool_stopped_while_waiting_runs_nothing(self) -> None:
        mark = self.root / "ran"
        self.hold(0)
        self.hold(1)
        proc, err = self.start("run", "--", "touch", str(mark))
        self.wait_for(lambda: "終わるまで待ちます" in err.read_text(encoding="utf-8"), "枠の待ちの知らせ", proc, err)
        proc.send_signal(signal.SIGINT)
        self.assertEqual(proc.wait(60), 128 + signal.SIGINT, err.read_text(encoding="utf-8"))
        self.assertIn("命令を流す前。 何も流していません", err.read_text(encoding="utf-8"))
        self.assertFalse(mark.exists())
        self.assertFalse([n for n in os.listdir(self.locks / "rv-locks") if n.startswith(R.TICKET_PREFIX)], "番号札を残した")


class SharedTest(Base):
    """機械の全部の利用者が分け合う置き場（#726）。 ほかの利用者の検査は、 記録の利用者の番号を差し替えてまねる。"""

    def setUp(self) -> None:
        super().setUp()
        self.root = Path(os.path.realpath(self.root))
        self.locks = self.root / "locks"
        self.shared = self.root / "shared"
        self.shared.mkdir()
        os.chmod(self.shared, 0o2770)
        if not self.shared.stat().st_mode & stat.S_ISGID:
            self.skipTest("この file system では dir に setgid を置けない")
        self.env.update({R.SHARED_ENV: str(self.shared), "MIRUME_RV_LOCK_DIR": str(self.locks)})

    def pool_file(self, i: int) -> Path:
        d = self.shared / R.SLOT_DIR
        d.mkdir(exist_ok=True)
        os.chmod(d, R.SHARED_POOL_MODE)
        return d / f"{R.SLOT_PREFIX}{i}.lock"

    def other_holds(self, i: int) -> int:
        """枠 i を、 ほかの利用者の検査として持つ（この試験の process の flock。 記録の利用者の番号だけが違う）。"""
        fd = os.open(self.pool_file(i), os.O_RDWR | os.O_CREAT, 0o660)
        os.fchmod(fd, 0o660)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps({"uid": os.geteuid() + 1, "pid": 4242, "started": "2026-12-28 09:00:00"}).encode(), 0)
        self.held.append(fd)
        return fd

    def test_the_slot_is_taken_in_the_shared_place(self) -> None:
        count = COUNT_HELD.replace("os.environ['MIRUME_RV_LOCK_DIR']", "os.environ['MIRUME_SHARED_DIR']")
        p = self.run_tool("run", "--", sys.executable, "-c", count)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "1"), p.stderr)
        self.assertIn("正本の検査と分け合う枠（この機械の全部の利用者）: 1 を取った（枠 2・ほかの検査が使っている枠 0"
                      "〔うちほかの利用者の検査 0〕）", p.stderr)
        self.assertEqual(stat.S_IMODE((self.shared / R.SLOT_DIR).stat().st_mode), R.SHARED_POOL_MODE)
        self.assertFalse(self.locks.exists(), "利用者ごとの置き場に錠を置いた")

    def test_other_users_are_shown_only_by_count(self) -> None:
        self.other_holds(0)
        self.other_holds(1)
        mark = self.root / "ran"
        p = self.run_tool("run", "--no-wait", "--", "touch", str(mark))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertIn("流せません: この機械の別の検査が流れています（ほかの利用者の検査が使っている枠 2）", p.stderr)
        for word in ("4242", "09:00:00", str(self.root)):
            self.assertNotIn(word, p.stderr)
        self.assertFalse(mark.exists())

    def test_a_shared_place_of_a_wrong_shape_stops_without_running(self) -> None:
        os.chmod(self.shared, 0o2777)
        mark = self.root / "ran"
        p = self.run_tool("run", "--", "touch", str(mark))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertIn(f"流せません: 正本の検査の錠を取れません（{R.SHARED_ENV} の置き場に others が書けます", p.stderr)
        self.assertNotIn(str(self.root), p.stderr)
        self.assertFalse(mark.exists())
        self.assertFalse(self.locks.exists(), "利用者ごとの置き場に戻した")
        self.assertEqual(stat.S_IMODE(self.shared.stat().st_mode), 0o2777, "権限を変えた")


class ArgumentTest(Base):
    def test_wrong_arguments_stop_with_125(self) -> None:
        for args in (("run", "true"), ("run", "--"), ("run", "--slots", "0", "--", "true"), ("run", "--slots", "3", "--", "true"),
                     ("run", "--nice", "20", "--", "true"), ("run", "--nice", "-1", "--", "true"),
                     ("run", "--wait-limit", "0", "--", "true"), ("run", "--slots", "x", "--", "true"), ("--", "true"),
                     ("other", "--", "true")):
            with self.subTest(args=args):
                p = self.run_tool(*args)
                self.assertEqual(p.returncode, S.TOOL_FAIL, p.stdout + p.stderr)
                self.assertIn("流せません", p.stderr)
                self.assertEqual(p.stdout, "")
        p = self.run_tool("run", "--", "true", env=dict(self.env, MIRUME_RV_SLOTS="x"))
        self.assertEqual(p.returncode, S.TOOL_FAIL, p.stderr)
        self.assertIn("MIRUME_RV_SLOTS は 1 以上の数にしてください", p.stderr)

    def test_a_missing_command_is_127(self) -> None:
        p = self.run_tool("run", "--", str(self.root / "no-such-command"))
        self.assertEqual(p.returncode, S.NOT_FOUND, p.stderr)
        self.assertIn("命令が見つかりません", p.stderr)

    def test_the_help(self) -> None:
        p = self.run_tool("run", "--help")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("--slots", p.stdout)


class CountTest(unittest.TestCase):
    """`count` は、 流れている正本の検査の上の層の数だけを出す（#619）。"""

    RV = "/w/scripts/ci/run_required_verification.py"

    def test_wrappers_and_checks_inside_a_check_are_not_counted(self) -> None:
        """1 本の検査（包みの shell → 検査 → 段の shell → 試験 → 試験の中の検査、 道具用の venv で流し直した検査）は 1。"""
        procs = {
            5: (1, ["bash", "-c", f"cd /w && nice -n 10 python3 {self.RV} --head x"]),
            10: (5, ["python3", "-u", self.RV, "--head", "x"]),
            11: (10, ["/c/required-verification-venv/bin/python3", self.RV, "--head", "x"]),
            20: (11, ["bash", "--noprofile", "--norc", "-eo", "pipefail", "/t/step.sh"]),
            21: (20, ["python3", "-m", "unittest", "scripts.ci.test_run_required_verification"]),
            22: (21, ["/usr/bin/python3", self.RV, "--work", "/t/w"]),
            30: (1, ["grep", "-c", "[r]un_required_verification.py /home"]),
            31: (1, ["python3", "-c", f"print('{self.RV}')"]),
            32: (1, ["bash", self.RV]),
        }
        self.assertEqual(S.top_checks(procs), [10])
        # 別の上の層の検査（親が検査でない）は数える。 親を辿れない（親が消えた）物も上の層
        procs[40] = (1, ["python3", "-X", "utf8", self.RV, "--head", "y"])
        procs[41] = (999, ["python3.12", self.RV])
        self.assertEqual(S.top_checks(procs), [10, 40, 41])

    def test_it_reads_the_real_processes(self) -> None:
        """本物の process で: 包みの shell の下の検査を 1 つと数え、 その子の検査を数えない。"""
        with tempfile.TemporaryDirectory() as td:
            tool = Path(td) / S.RV_NAME
            tool.write_text("import subprocess, sys, time\n"
                            "if sys.argv[1:] == ['top']:\n"
                            "    subprocess.Popen([sys.executable, __file__, 'child'])\n"
                            "time.sleep(30)\n", encoding="utf-8")
            wrap = subprocess.Popen(["bash", "-c", f'"{sys.executable}" "{tool}" top; true'], start_new_session=True)
            try:
                deadline = time.monotonic() + 20
                while True:
                    mine = {pid: v for pid, v in S._procs().items() if S._is_rv(v[1]) and str(tool) in v[1]}
                    if len(mine) == 2 or time.monotonic() > deadline:
                        break
                    time.sleep(0.1)
                self.assertEqual(len(mine), 2, mine)
                # 包みの shell から下だけで数える（この試験を正本の検査の中で流すと、 外の検査が親の並びにいて、 試験の
                # 検査は正しく上の層でなくなる）。 親の番号は /proc から読んだまま
                procs = S._procs()
                tree = {pid: v for pid, v in procs.items() if pid in mine or pid == wrap.pid}
                tops = S.top_checks(tree)
                self.assertEqual(len(tops), 1, mine)
                self.assertEqual(procs[tops[0]][0], wrap.pid, "上の層は、 包みの shell の子の検査")
            finally:
                os.killpg(wrap.pid, signal.SIGKILL)
                wrap.wait()

    def test_the_command_prints_one_number(self) -> None:
        r = subprocess.run([sys.executable, str(TOOL), "count"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"\A[0-9]+\n\Z")


class SharedPartsTest(unittest.TestCase):
    """錠の部品は正本の検査の道具の物を使い、 写さない（直しが片方にだけ入らない）。"""

    def test_the_lock_parts_are_not_copied(self) -> None:
        text = TOOL.read_text(encoding="utf-8")
        for word in ("fcntl", "flock", "SLOT_PREFIX", "TICKET_PREFIX", "rv-locks", "required-verification-"):
            self.assertNotIn(word, text)
        for part in ("rv._take_queue(", "rv._take_slots(", "rv._release_lock(", "rv._lower_priority(", "rv._kill_group("):
            self.assertIn(part, text)
        self.assertIn("import run_required_verification as rv", text)


if __name__ == "__main__":
    unittest.main()
