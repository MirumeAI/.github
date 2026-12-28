#!/usr/bin/env python3
"""手元の試験を、 正本の検査（`run_required_verification.py`）と同じ枠を取って流す（#599。 MirumeAI/development-docs#1253 の
2026-12-23 の利用者の決定 14-a の段 1）。

    python3 <.github の clone>/scripts/ci/rv_slot.py run [--slots N] [--nice N] [--no-wait] [--wait-limit 秒] -- <命令> [引数...]
    python3 <.github の clone>/scripts/ci/rv_slot.py count      # 流れている正本の検査の上の層の数（#619）

正本の検査は、 同じ利用者の検査で CPU の枠（使える CPU の数 − 2）を分け合う（#358）。 ところが agent が検査の外で流す手元の
試験（`python3 -m unittest …`・`bash scripts/ci/test_guard_main.sh` など）は枠に数えられず、 枠を使い切った検査と重なって
機械が混み（load average が 30 を超えた）、 検査の段が時間の上限で落ちた（#598）。 この道具は、 渡した命令 1 つのために正本の
検査と同じ枠を取り、 取れるまで待ってから命令を流し、 命令が終わったら返す。

  ・枠は、 正本の検査の道具の部品（番号札と順番のロック `_take_queue`・枠のロック `_take_slots`・外す `_drop`・
    `_release_lock`）で取り、 ここに写さない。 置き場・枠の数・待つ間の知らせの間隔の環境変数（`MIRUME_RV_LOCK_DIR`・
    `MIRUME_RV_SLOTS`・`MIRUME_RV_WAIT_REPORT`）も同じ。 正本の検査と同じく、 来た順に番号札を取って並び、 先に着いた検査を
    追い越さず、 待っている間は流している検査が枠を足さない
  ・`--slots N`（既定 1。 1 から枠の数まで）は、 N 個の枠が**全部**取れるまで待つ（命令が N 個の CPU を使うとき。 正本の
    検査と違い、 空いた分だけでは流し始めない）。 取ったら順番のロックを外す。 流している間は枠を足さず・返さない
  ・機械の全部の利用者が分け合う置き場（環境変数 `MIRUME_SHARED_DIR`。 #726）を渡すと、 正本の検査と同じく、 その下の錠で
    機械の全部の利用者の検査と手元の試験が同じ枠を分け合う（置き場の照らしも、 正本の検査の道具の部品 `_pool_dir_fd` の物。
    使えない形なら、 利用者ごとに戻さずに 125 で止める）。 ほかの利用者の検査は、 使っている枠の数だけを出す
  ・同じ Repository のロックは取らない（手元の試験は、 検査する Repository を持たない）
  ・優先度は、 正本の検査と同じく nice 10 まで下げる（`--nice`。 0 から 19。 今の値がそれ以上なら変えない。 0 なら下げない）
  ・命令は、 この道具を流した環境（道具が正本の検査の道具を読み込む前の物）と今の dir のまま、 新しい process の組で流す。
    命令が終わったら、 組に残った後ろの処理も止める（枠を返した後に CPU を使わせない）。 流している間に止められたとき
    （Ctrl-C・SIGTERM・SIGHUP）は、 命令の組を止めてから枠を返す
  ・待つ間は、 枠を持つ検査（Repository・head・始めた時刻。 別の顧客 Repository と GitHub の外の clone は名前を出さない）と
    待った時間を出す（正本の検査と同じ）。 `--no-wait` なら待たずに、 `--wait-limit` の上限を超えたら、 命令を流さずに止める。
    ほかの検査には、 この道具が持つ枠を「手元の試験（rv_slot.py）」と出す（命令と道は書かない）
  ・この道具の出す行は、 標準エラーに出す（命令の標準出力に混ぜない）
  ・`count` は、 今流れている正本の検査の**上の層の数**だけを、 標準出力に 1 行の数で出す（#619）。 数えるのは、
    `run_required_verification.py` を script として流している python の process のうち、 親の process の並び（親・
    その親…）に同じ python の process が無い物。 包みの shell（`bash -c "… run_required_verification.py …"`）・
    命令の文に名前が入っただけの process（`grep`・`python3 -c`）と、 上の層の検査の子孫（試験の中で道具が起こす
    道具・道具用の venv で流し直した process）は数えない。 `ps -eo args | grep -c "[r]un_required_verification.py /home"`
    は、 これらも数えて、 1 本の検査が 3〜4 と出た（2026-12-23）

終了コード: 命令の終了コード（命令が合図で止まったら 128 + 合図の番号）。 この道具が流せないとき（引数・枠の数・錠の置き場・
`--no-wait`・`--wait-limit`）は 125、 命令を始められないときは 126（動かせない）か 127（見つからない）。 命令を流す前に
止められたら 128 + 合図の番号。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

#: 命令を流す環境（正本の検査の道具は、 読み込むと GIT_ で始まる Repository の場所の変数を外すので、 その前に写す）
_ENV = dict(os.environ)

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_required_verification as rv  # noqa: E402

#: この道具が流せない・命令を動かせない・命令が見つからないときの終了コード（`env`・`nice` と同じ）
TOOL_FAIL, NOT_EXEC, NOT_FOUND = 125, 126, 127
#: ほかの検査に出す、 この道具の持つ枠の持ち主の名前（命令と道は書かない）
HOLDER = "手元の試験（rv_slot.py）"
#: 止める合図
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class _Stopped(Exception):
    """止める合図を受けた。"""

    def __init__(self, signum: int):
        super().__init__(signum)
        self.signum = signum


class _Args(argparse.ArgumentParser):
    def error(self, message: str):
        self.print_usage(sys.stderr)
        print(f"流せません: {message}", file=sys.stderr)
        raise SystemExit(TOOL_FAIL)


def _parser() -> argparse.ArgumentParser:
    ap = _Args(prog="rv_slot.py", description="手元の試験を、 正本の検査と同じ枠を取って流す（命令は -- の後に書く）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="枠を取るまで待ってから命令を流し、 終わったら返す")
    run.add_argument("--slots", type=int, default=1, metavar="N",
                     help="取る枠の数（既定 1。 1 から枠の数まで。 N 個が全部取れるまで待つ）")
    run.add_argument("--nice", type=int, default=rv.DEFAULT_NICE, metavar="N",
                     help=f"この道具と命令の nice の値を N にする（既定 {rv.DEFAULT_NICE}。 0 から {rv.NICE_MAX}。 今の値が N 以上なら"
                          "変えない。 0 なら下げない）")
    run.add_argument("--no-wait", action="store_true", help="枠が空いていなければ、 待たずに止める（終了コード 125）")
    run.add_argument("--wait-limit", type=int, default=None, metavar="秒",
                     help="待つ時間の上限（1 以上の秒）。 超えたら命令を流さずに止める（終了コード 125）")
    sub.add_parser("count", help="流れている正本の検査の上の層の数を出す（包みの shell と、 検査の中で起こす検査は数えない）")
    return ap


#: 数える正本の検査の道具の script の名前（`count`。 #619）
RV_NAME = "run_required_verification.py"
#: python の旗のうち、 次の引数を値に取る物（値を script の道と読まない）
_PY_VALUE_FLAGS = ("-W", "-X")


def _procs(root: Path = Path("/proc")) -> dict:
    """{process の番号: (親の番号, 引数の並び)}（Linux の /proc から読む）。 読めない・途中で消えた process は飛ばす。"""
    got = {}
    for d in root.iterdir():
        if not d.name.isdigit():
            continue
        try:
            argv = [x.decode("utf-8", "replace") for x in (d / "cmdline").read_bytes().split(b"\0") if x]
            # stat の 2 つ目（名前）は括弧の中に空白と括弧を含みうるので、 最後の「)」の後ろから読む
            ppid = int((d / "stat").read_text(encoding="utf-8", errors="replace").rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        got[int(d.name)] = (ppid, argv)
    return got


def _is_rv(argv: list) -> bool:
    """python の process で、 script として正本の検査の道具を流しているか（`python3 [旗…] <道>/run_required_verification.py …`）。
    `-c`・`-m` で流す物と、 python でない process（包みの shell・grep など）は当たらない。"""
    if not argv or not Path(argv[0]).name.startswith("python"):
        return False
    skip = False
    for x in argv[1:]:
        if skip:
            skip = False
            continue
        if x in ("-c", "-m"):
            return False
        if x in _PY_VALUE_FLAGS:
            skip = True
            continue
        if x.startswith("-"):
            continue
        return Path(x).name == RV_NAME
    return False


def top_checks(procs: dict) -> list:
    """上の層の正本の検査の process の番号（並べた物）。 親の process の並びに正本の検査の process がある物（検査の中で
    起こした検査・道具用の venv で流し直した process）は数えない。"""
    rv = {pid for pid, (_, argv) in procs.items() if _is_rv(argv)}
    tops = []
    for pid in sorted(rv):
        seen, up = {pid}, procs[pid][0]
        while up in procs and up not in seen:
            if up in rv:
                break
            seen.add(up)
            up = procs[up][0]
        else:
            tops.append(pid)
    return tops


def main(argv: "list | None" = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["count"]:
        _parser().parse_args(argv)
        print(len(top_checks(_procs())))
        return 0
    if "--" not in argv:
        if any(x in ("-h", "--help") for x in argv):
            _parser().parse_args(argv)
        print("流せません: 流す命令は -- の後に書いてください（例: rv_slot.py run -- python3 -m unittest …）", file=sys.stderr)
        return TOOL_FAIL
    cut = argv.index("--")
    a, command = _parser().parse_args(argv[:cut]), argv[cut + 1:]
    if not command:
        print("流せません: -- の後に流す命令がありません", file=sys.stderr)
        return TOOL_FAIL
    if not 0 <= a.nice <= rv.NICE_MAX:
        print(f"流せません: --nice は 0 から {rv.NICE_MAX} の整数にしてください（優先度は上げません）", file=sys.stderr)
        return TOOL_FAIL
    if a.wait_limit is not None and a.wait_limit < 1:
        print("流せません: --wait-limit は 1 以上（秒）にしてください", file=sys.stderr)
        return TOOL_FAIL
    try:
        total = rv._slot_total()
        state = {"wait_report": rv._wait_report(), "wait_limit": a.wait_limit}
    except OSError as e:
        print(f"流せません: {rv._show(e)}", file=sys.stderr)
        return TOOL_FAIL
    if not 1 <= a.slots <= total:
        print(f"流せません: --slots は 1 から枠の数 {total} までにしてください", file=sys.stderr)
        return TOOL_FAIL
    try:
        before, now = rv._lower_priority(a.nice)
    except OSError as e:
        print(f"流せません: 優先度を下げられません（{rv._show(e.strerror or e)}。 下げずに流すときは --nice 0）", file=sys.stderr)
        return TOOL_FAIL
    print(f"優先度: nice {before} → {now}（--nice {a.nice}。 命令も同じ）" if now != before
          else f"優先度: nice {now}（変えません。 --nice {a.nice}）", file=sys.stderr, flush=True)
    old = {s: signal.getsignal(s) for s in SIGNALS}
    hold = {"defer": False, "pending": None}    # 命令を始める間と片付ける間は、 合図を後で扱う（組を残さない）

    def stop(signum, _frame):
        if hold["defer"]:
            hold["pending"] = hold["pending"] or signum
            return
        raise _Stopped(signum)

    for s in SIGNALS:
        signal.signal(s, stop)
    try:
        return _run(a, command, state, total, hold)
    except _Stopped as e:
        print("\n止めました（命令を流す前。 何も流していません）", file=sys.stderr)
        return 128 + e.signum
    finally:
        rv._release_lock(state)         # どの終わり方でも外す（process が終われば OS も外す）
        for s, h in old.items():
            signal.signal(s, h)


def _run(a, command: list, state: dict, total: int, hold: dict) -> int:
    info = {"repository": HOLDER, "pid": os.getpid(), "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        with contextlib.redirect_stdout(sys.stderr):         # 待つ間の知らせも標準エラーに出す
            if not rv._take_queue(state, info, not a.no_wait):
                return TOOL_FAIL
            took = rv._take_slots(state, info, a.slots, not a.no_wait, exact=True)
            if took is None:
                return TOOL_FAIL
    except OSError as e:
        print(f"流せません: 正本の検査の錠を取れません（{rv._show(e.strerror or e)}。 置き場は"
              f"{rv._lock_place_words(repo=False)}）", file=sys.stderr)
        return TOOL_FAIL
    queue = rv._queue_path()
    for e in list(state.get("locks", [])):
        if e["path"] == queue:
            rv._drop(state, e["fd"])    # 順番のロックを外す（後から来た検査は、 空いた枠を取れる）
    got, _total, others = took
    where = "" if rv._shared_root() is None else "（この機械の全部の利用者）"     # #726
    print(f"正本の検査と分け合う枠{where}: {got} を取った（枠 {total}・ほかの検査が使っている枠 {others}"
          f"{rv._users_note(state)}）。 命令を流します", file=sys.stderr, flush=True)
    hold["defer"] = True
    try:
        proc = subprocess.Popen(command, env=_ENV, start_new_session=True)
    except FileNotFoundError:
        print(f"流せません: 命令が見つかりません: {rv._show(command[0])}", file=sys.stderr)
        return NOT_FOUND
    except OSError as e:
        print(f"流せません: 命令を動かせません: {rv._show(command[0])}（{rv._show(e.strerror or e)}）", file=sys.stderr)
        return NOT_EXEC
    finally:
        hold["defer"] = False
    signum = hold["pending"]
    code = None
    if signum is None:
        try:
            code = proc.wait()
        except _Stopped as e:
            signum = e.signum
    # 命令の組を止める（命令が終わった後も、 残した後ろの処理を止める。 枠を返した後に CPU を使わせない）。 片付ける間に
    # 重ねて届いた合図で、 片付けを途中で止めない
    hold["defer"] = True
    rv._kill_group(proc.pid)
    proc.wait()
    signum = signum or hold["pending"]
    if code is None or signum is not None:
        print("\n止めました（命令の process の組を止めて、 枠を返します）", file=sys.stderr)
        return 128 + signum
    return 128 - code if code < 0 else code


if __name__ == "__main__":
    sys.exit(main())
