#!/usr/bin/env python3
"""開発の機体で、案件の組の画面に Agent の合言葉でログインし、決めた段を押して確かめる共通の道具（#445）。

顧客 Repository は **画面の段**（案件ごとの画面の並びと、組の起動の記録の読み方）だけを持ち、この道具を
この Repository の clone から流す（写さない。MirumeAI/development-docs#1032 の決定 4）。案件のフォルダの
Playwright の venv で流す:

    <案件のフォルダ>/.tools/playwright-<版>/venv/bin/python -I -B <この Repository の clone>/scripts/screen_walk/screen_walk.py \\
        --case-steps <顧客 Repository>/dev/<画面の段>.py \\
        --work-root <作業ルート> --secret <案件のフォルダ>/.secrets/<名前> [--steps all|<段,段>] [画面の段の引数]

Playwright の置き場（`<案件のフォルダ>/.tools/playwright-<版>/`。`--playwright-dir` の既定は、流す python の venv の
一つ上）は、案件のフォルダの中に、コンテナの OS の部品に頼らない形で作る（#796）:

- `venv/`: `playwright==<版>` を入れた Python の venv（この道具を流す python）
- `browsers/`: Playwright のブラウザ（chromium）。`PLAYWRIGHT_BROWSERS_PATH=<置き場>/browsers` と
  `PLAYWRIGHT_SKIP_BROWSER_GC=1`（共にするほかの版を消さない）を付けて、`venv/bin/python -m playwright install` で入れる
- `libs/`: ブラウザが読む共有ライブラリの conda の環境（micromamba などで conda-forge から作る）。道具は
  `libs/lib` だけを `LD_LIBRARY_PATH` に渡すので、コンテナの OS に無い物はここに入れる。並びに **`nss`・`nspr`**
  （libnss3・libnssutil3・libnspr4）を含める（コンテナの作り直しで OS の物が無くなると、ブラウザが起きずに
  `TargetClosedError` で止まる）。入れた後、`LD_LIBRARY_PATH=<置き場>/libs/lib ldd <ブラウザの実行ファイル>` に
  `not found` の行が無いことを確かめる
- `fonts.conf`: 日本語の字体を指す fontconfig の設定（道具が `FONTCONFIG_FILE` に渡す）

道具は、`browsers/` と `fonts.conf` が無い置き場では始めない。

画面の段のファイルは、関数 `case_tool(sw)` を持つ（`sw` はこの道具の module。画面の段のファイルは、この道具を
import しない）。`case_tool` は `CaseTool` を返す。決まりは `CaseTool` の説明にある。

**画面の段のファイルはコードとして、この道具と同じ処理の中で、流す人の権限のまま流れる**（合言葉のファイルを読める
権限で、読み込んだときに中身がまるごと流れる）。下の守りは、うっかりを止める壁で、画面の段のコードを閉じ込める箱では
ない。画面の段は、ブラウザの文脈・ログイン・段・直の要求を、`run.new_context`・`run.login`・`run.step`・`run.close`・
`run.direct` だけで扱う（`run.browser` から直に文脈を作らない・`ctx.request` で送らない〔ブラウザの中の門を通らない〕・
合言葉のファイルを自分で読まない・`sw` の関数を差し替えない・流れと門の値〔`run.sess`・`run.gate`・`run.proxy`・
`run.group` など〕を付け替えない・`sw.Session` を自分で作って `sw.login` を呼ばない）。画面の段のファイルを変える
Pull Request は、秘密と認証の守りに触れる変更として見る。

この道具が受け持つこと（画面の段では書かない）:

- 画面の段のファイル: そのファイルと置き場（親の dir）と上の置き場（根から親までの dir）を、根から 1 つずつ、前に開いた
  dir を基点にリンクを辿らずに開き（道の途中のリンクは、中身を読んでその先を同じ形で開く。リンクを置いた dir も照らす。
  sticky の dir の中のリンクは辿らない。道の終わりのリンクは断る）、開いた物の上で照らしてから、照らした中身をそのまま
  流す（照らした後に道が入れ替わっても、照らした物を流す）。段のファイルとその置き場は本人の物で、本人のほかの人が書き
  込める形が無いこと。上の置き場は本人か root の物で、本人のほかの人が書き込める形が無いこと（sticky の dir は書き込める
  人を見ない）。形を読めないとき・扱いが分からないときも止める
- 画面の段のファイルの読み込み（import）: 道具を読み込んだときの読み込みの道（`-I` で流すので Python と venv の
  置き場）の外の物（段のファイルが `sys.path` に足した置き場の物）は、`.py` のファイルと `__init__.py` のある置き場
  だけを、段のファイルと同じ照らしをしてから照らした中身で流す（バイトコードは読まない）。ほかの形（バイトコードだけ・
  拡張のモジュール・zip・`__init__.py` の無い置き場）と、照らしで外れた物は止める。読み込む前に止めたら始めず、流れの
  間に止めたら通らない扱いにする（段のファイルが誤りを受け止めても）。止まったときは、知らせの文の道のファイルを本人
  だけが書ける形に置くか、画面の段のファイルにまとめる
- 合言葉: 受け取るのはファイルの道だけ（`--secret`。値は命令行・環境変数で受けない）。本人の持ち物で、群と others の
  権限が無いこと（ファイル 0600・置き場 0700。親の setgid は許す）を確かめてから読む。値は出さず、命令行・子の処理の
  環境・ログ・記録に載せない。ログインの段は画面の写しを撮らず、写しは認証の画面でないときと、合言葉の入力欄が
  どれも伏せ字のときだけ撮る。trace と HAR は取らない
- ログイン: 1 つの流れで 1 度だけ（2 度目は送らずに止める）。1 度失敗したら試し直さずに止め、失敗の印
  （`<案件のフォルダ>/.cache/screen-walk/LOGIN_FAILED`）を残す。印があるうちは流さず、送る前にも印を照らす（人が
  確かめて消す）。送った後は、合図で止められたときも含めて、どの止まり方でも印を残し、通らなかったときはログインの
  画面の合言葉の欄を空にする。ログアウトを確かめて終われなかったときも印を残す。ログインの送り口への送りは、道具が
  送る間のほかは門が止める。パスワードの変更を求められたら、変えずに止める。管理者でない利用者では押さない
- ログアウト: 終わりと、途中で落ちたとき・止められたとき（SIGTERM・SIGHUP・SIGINT）に、控えたセッションで、
  ブラウザに頼らず（urllib・proxy なし・この組の口だけ・転送に付いていかない）ログアウトし、取り消されたかを確かめる。確かめられないと、
  人に知らせる文を出して終了コード 3 で止まる。セッションの有無は、ログインを送った文脈からだけ読む（読めなければ
  確かめられない扱い）。ブラウザの状態（cookie など）は残さない。後片付けの間に来た合図は記録だけにする
- ブラウザの要求: この組の口（起動の記録の口）だけに通す。画面の段が、さらに狭める決め方（読むだけの口に限るなど）を
  渡せる。門は 2 つ重ねる（MirumeAI/.github#461）: ブラウザの中の門（route）と、道具が同じ処理の中に持つ手元の門
  （forward proxy。`GateProxy`）。画面の文脈の網の要求は、組の口へのものも、すべて手元の門を通す（proxy を通さずに
  送る口を作らない）。手元の門は、ブラウザの中の門と同じ決め方（画面の段の決め方・ログインの送り口を閉じる守り）を
  すべての送りに当て（門〔route〕を通らない送り〔転送の先・先読み〔speculation rules〕・ダウンロードのリンクなど〕にも
  当たる）、通った物だけを組の口へ送る（転送には付いていかず、返りは届いた分から流し続けて渡す）。手元の門が断った送りは、
  記録して通らない扱いにする（組の口のほかへの送りは `outside`）。`CONNECT`（https・ws の通り道）はどれも断って記録する。
  手元の門は、流れごとに作る無作為の資格（Playwright の proxy の設定で渡す）の無い送りを、決め方を当てずに断る（手元の
  ほかの処理から使えなくする。どこにも送らず、記録しない）。手元の門は流れの終わりに止める。手元の門に繋がらない要求は
  網の段で止まり、通らない扱いにする。窓の WebSocket は通さない（どこへも繋がず、通らない扱いにする。門に通せない
  Playwright〔`route_web_socket` の無い版〕では、作った文脈を閉じて止める）。HTTP でない送りと、ブラウザの側から出て
  門（route）を通らない送りの口は、手元の門と重ねて塞ぐ: Worker・SharedWorker・WebSocketStream・RTCPeerConnection・
  WebTransport・fetchLater・navigator.sendBeacon と、keepalive の fetch・Request は、初めの script で使えなくする（service
  worker は文脈で止め、WebRTC の UDP と fetchLater はブラウザの起動の引数でも止める）。画面が使おうとした送りは断られ、
  どこにも届かない。断りの記録は、できる限りのもの: 記録に残れば通らない扱いにするが、離れる文書と同じ origin の文書が
  後に無いとき（組のもう 1 つの口へ移ったとき・最後の窓を閉じたときなど）や、保存〔localStorage〕が使えない文書・画面が
  保存を消したとき・画面が記録の受け渡しを妨げたときなどは、記録に残らないことがある。
  止めた要求は、組の口なら道だけ、ほかは scheme と host と port だけを記録に残す（問い合わせの値・cookie・URL の利用者名と
  合言葉の部分は残さない）。画面の確かめ（confirm・alert・prompt）は受けない（断って印を残し、通らない扱いにする）。
  門番の状態は、ブラウザの `ctx.request` でなく、直の要求で読む
- Playwright を動かす前に、環境を決めた名前だけに入れ替える（`DEBUGP`・`DEBUG`・`PWDEBUG`・`NODE_OPTIONS` などを消す）
- 写し・記録・一時の置き場は本人だけのもの（流す間は umask 077）。写しと結果（`walk.json`）は作業ルートの
  `app_run/screen_walk/<時刻>-<PID>/` に置く（顧客のデータ）。写しの見出しの利用者の名前は伏せる
- 組: 画面の段が決めた組を、道具自身が照らし直す（口がこの機械の http の口〔`http://127.0.0.1:<番号>`〕で、
  起動の記録が今の記録で、開発の機体の組で、記録の作業ルートが渡した作業ルートと同じで、口の番号が記録の待ち受けの
  番号に入り、記録のどの役の処理も PID の印と合って組の印を持つ）。外れたら始める前に止める。照らした組は写し取って
  固め（変えられない形）、門・直の要求・ログイン・記録はその写しを使う。読む起動の記録は 2 つの形（どちらも同じ照らしを
  通し、形ごとの照らしを足す。MirumeAI/.github#539）:
  - 撮像側の Core の製品の起動の土台（`mirumeai_gdm_inspection_engine.product_launch`。MirumeAI/GDM-inspection-engine#1021）
    の記録: 画面の段が組の `config_root`（設定の置き場所）を渡し、その親の `.state/serve/` の `state/run_id`・
    `state/<役>.pid`・`runs/<run_id>.json`。記録の形の版は 1（撮像側の v0.19.0）と 2（`paths` に `repo` と `machine` を
    足した形。MirumeAI/GDM-inspection-engine#1094）だけを読み、`mode` が `dev`・`usable_as_validation` が偽・記録の
    `run_id` が状態の印と同じ・`paths` の `config_root` と `serve_home` が渡した設定の置き場所とその serve の置き場と
    同じことを照らす（版 1 は `repo`・`machine` を持たず、版 2 は両方を絶対の道で持つ）
  - 前の案件の起動の命令の記録: 作業ルートの `app_run/state/run_id`・`app_run/state/<役>.pid`・
    `app_run/runs/<run_id>.json`。`dev` が真で `mode` が `demo`（開発の機体のデモの組）であることを照らす
- 作業ルート・合言葉のファイル・起動の記録の設定の置き場所と起動の土台の serve の置き場は、案件のフォルダ（画面の段の
  ファイルがある Git の作業ツリーの 1 つ上。引数では動かせない。印を避けて流し直せないように）の中に限る（設定の置き場所と
  serve の置き場は、記録を読む前に照らす）。ブラウザの一時の置き場とログインの失敗の印は、案件のフォルダの
  `.cache/screen-walk/` に置く

道具が照らさない前提（流す人が守る。外れた機体では流さない）:

- `-I` で流す（`-I` の無い流しは止める）。読み込みの道は、道具を読み込んだときの物（Python と venv の置き場）を
  そのまま信じる
- Python の置き場・Playwright の venv（site-packages の `.pth` と、そこから読み込む物は `-I` でも流れる）・この
  Repository の clone（道具そのもの）は、本人と root のほかの人が書き込めない所に置く（道具は、自分と自分を流す Python を
  照らせない）
- 本人のほかの人の見つけ方は、利用者の名簿（`pwd`）と群の名簿（`grp`）の答えだけ。名簿が全部の利用者を出さない形
  （一覧を切った名簿のサービスなど）と、群の合言葉で群に入れる形では、本人のほかの人を見落としうる
- 画面の段のファイルは、ほかのファイルを import 文（と `importlib.import_module`）のほかの形（`exec`・`runpy`・
  importlib の読み手を直に使う形など）で読み込んで流さない。段のファイルが開いて読む物（設定のファイルなど）は照らさない
  （読むなら、段のファイルと同じ置き場の本人だけが書ける所に置く）
- root は照らしの外（どこでも書ける）

合言葉の扱いの正本は development-docs の `03_customer_development/customer_repository_structure.md` の
「Agent のログインの合言葉（`.secrets/`）」。

終了コード: 0 = 通った・1 = 段のどれかが通らなかった・2 = 始める前に止めた・3 = ログアウトを確かめられない
"""
from __future__ import annotations

import argparse
import base64
import errno
import grp
import hmac
import http.client
import http.server
import importlib.machinery
import json
import os
import pwd
import re
import secrets
import shutil
import signal
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, Callable, Mapping, Optional
from urllib.parse import urlsplit

#: 記録の形の版（walk.json の schema_version）
RECORD_SCHEMA = 1
#: この道具の名前（記録の tool）
TOOL_NAME = "scripts/screen_walk/screen_walk.py"
#: Playwright を動かす処理に残す環境の名前（ほかは消す。DEBUGP・DEBUG・PWDEBUG・NODE_OPTIONS・
#  PLAYWRIGHT_NODEJS_PATH などが、送る中身を出したり、別の物を動かしたりするため）
ENV_KEEP = ("PATH", "HOME", "LANG", "LC_ALL")
SECRET_MAX_BYTES = 4096
RUN_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9]+")
LOCAL_HOSTS = {"127.0.0.1": "127.0.0.1", "localhost": "127.0.0.1", "0.0.0.0": "127.0.0.1"}
SESSION_COOKIE = "mirumeai_session"
#: 門番の状態（/auth/state）の管理者の役割の値
ROLE_ADMIN = "ADMIN"
#: 門番が画面の見出しに差し込む、ログインした利用者の名前の欄（写しでは伏せる）
USER_BADGE = '[data-hdr="user"]'
#: 合言葉の入力欄（写しを撮る前に、どれも伏せ字かを確かめる）
SECRET_FIELDS = "#p, input[type=password], input[autocomplete$=password]"
#: 起動の皮が組の処理に渡す印
RUN_MARK = "MIRUME_APP_RUN_ID"
#: 撮像側の Core の製品の起動の土台の serve の置き場（設定の置き場所の親の下。撮像側の `product_launch` の `SERVE_HOME`）
SERVE_HOME = (".state", "serve")
#: 読む起動の土台の記録の形の版 → `paths` に要る道の鍵（1 は撮像側の v0.19.0。2 は `repo` と `machine` を足した形。
#: MirumeAI/GDM-inspection-engine#1094）。ここに無い版は読まずに止める。どれかの版が要る鍵は、要らない版の記録にあっても止める
SERVE_SCHEMAS: "Mapping[int, tuple[str, ...]]" = MappingProxyType({1: (), 2: ("repo", "machine")})
#: ログインが通らなかった印（キャッシュの置き場の screen-walk/ の下。人が確かめて消す）
LOGIN_FAILED = "LOGIN_FAILED"
LOGIN_PATH = "/auth/login"
VIEWPORT = {"width": 1440, "height": 1000}


class Stop(Exception):
    """始める前に止める（終了コード 2）。文に合言葉の値を入れない。"""


class StepFailed(Exception):
    """段が通らなかった（終了コード 1）。

    2 つ目の引数は記録に残す細目。`notice` は、段が通らなかったときに人に知らせる文（同じ文は 1 度だけ標準エラーに出す）。
    """

    def __init__(self, *args: Any, notice: "str | None" = None) -> None:
        super().__init__(*args)
        self.notice = notice


class LogoutUnconfirmed(Exception):
    """ログアウトを確かめられない（終了コード 3）。"""


class Interrupted(BaseException):
    """SIGTERM・SIGHUP で止められた（finally のログアウトを通すため、例外にする）。"""


# ------------------------------------------------------------------ 合言葉

class Secret:
    """合言葉（利用者の名前と合言葉）。表示しても値を出さない。"""

    __slots__ = ("_user", "_password")

    def __init__(self, user: str, password: str) -> None:
        self._user = user
        self._password = password

    def __repr__(self) -> str:
        return "Secret(<伏せた>)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("合言葉は写せません")

    def fill(self, page) -> None:
        page.fill("#u", self._user)
        page.fill("#p", self._password)


def _private(st: os.stat_result) -> bool:
    """本人の持ち物で、群と others の権限が無い（setgid などの特別な印は見ない）。"""
    return st.st_uid == os.geteuid() and stat.S_IMODE(st.st_mode) & 0o077 == 0


def read_secret(path: Path) -> Secret:
    """合言葉のファイルを、持ち主と権限を確かめてから読む。文に値を入れない。"""
    if not path.is_absolute():
        raise Stop(f"合言葉のファイルは絶対の道で渡してください: {path}")
    try:
        pst = os.lstat(path.parent)
    except OSError:
        raise Stop(f"合言葉の置き場を見られません: {path.parent}") from None
    if not stat.S_ISDIR(pst.st_mode):
        raise Stop(f"合言葉の置き場がフォルダでない（リンクを含む）: {path.parent}")
    if not _private(pst):
        raise Stop(f"合言葉の置き場が本人だけのものでない（持ち主か群・others の権限）: {path.parent}"
                   "。人が直してください（dir 0700）")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise Stop(f"合言葉のファイルを開けません（無い・リンク・読めない）: {path}") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Stop(f"合言葉のファイルが普通のファイルでない: {path}")
        if not _private(st):
            raise Stop(f"合言葉のファイルが本人だけのものでない（持ち主か群・others の権限）: {path}"
                       "。読まずに止めます。人が直してください（0600）")
        if st.st_size > SECRET_MAX_BYTES:
            raise Stop(f"合言葉のファイルが大きすぎます: {path}")
        data = b""
        while len(data) <= SECRET_MAX_BYTES:
            chunk = os.read(fd, SECRET_MAX_BYTES + 1 - len(data))
            if not chunk:
                break
            data += chunk
    finally:
        os.close(fd)
    if len(data) > SECRET_MAX_BYTES:
        raise Stop(f"合言葉のファイルが大きすぎます: {path}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Stop(f"合言葉のファイルが UTF-8 でない: {path}") from None
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in lines]
    if len(lines) != 2 or not all(lines):
        raise Stop(f"合言葉のファイルは 2 行（利用者の名前・合言葉）にしてください: {path}")
    return Secret(lines[0], lines[1])


# ------------------------------------------------------------------ 組

@dataclass(frozen=True)
class Group:
    """画面を開く組。origins は役の名前 → 口（`http://127.0.0.1:<番号>`）。login はログインする口（どれかの役の口）。

    record は起動の記録の道（起動の土台の組は `<config_root の親>/.state/serve/runs/<run_id>.json`、前の起動の命令の組は
    `<作業ルート>/app_run/runs/<run_id>.json`）。config_root は起動の記録の設定の置き場所（絶対の道。起動の土台の組では
    要る: 道具は serve の置き場をここから決める。前の起動の命令の組では、記録にあれば渡す）。info は画面の段が記録に残す値
    （commit など）。画面の段の find_group は dict で渡す。道具が照らした後の組は、origins と info を変えられない形に
    写し取った物。
    """
    run_id: str
    record: Path
    origins: "Mapping[str, str]"
    login: str
    config_root: "Path | None" = None
    info: "Mapping[str, Any]" = field(default_factory=dict)


@dataclass(frozen=True)
class RunRecord:
    """起動の記録を読んで、共通の照らしを通した物（画面の段が自分の照らしを足す）。config_root は、起動の土台の記録を
    読んだときに渡した設定の置き場所（前の起動の命令の記録では None）。"""
    run_id: str
    path: Path
    rec: "dict[str, Any]"
    origins: "dict[str, str]"
    pids: "dict[str, int]"
    config_root: "Path | None" = None


def run_marked(pid: int, run_id: str) -> bool:
    """その PID の処理が、この組の印（MIRUME_APP_RUN_ID=<run_id>）を持つか。環境の中身は出さない。"""
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            env = f.read()
    except OSError:
        return False
    return f"{RUN_MARK}={run_id}".encode() in env.split(b"\0")


def proc_parent(pid: int) -> "int | None":
    """処理の親の PID（/proc/<pid>/stat。名前に空白や括弧があっても、最後の ')' の後から読む）。"""
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return int(text[text.rfind(")") + 2:].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def serve_home(config_root: Path) -> Path:
    """起動の土台の serve の置き場（設定の置き場所の親の `.state/serve/`。作業ルートの外）。"""
    return config_root.parent.joinpath(*SERVE_HOME)


def check_record(rec: Any, record: Path, run_id: str, work_root: Path, config_root: "Path | None") -> None:
    """起動の記録の中身の照らし（read_run_record と道具の照らし直しが同じに流す）。外れたら Stop。

    どちらの形でも: 「起動した」で終わっていない・記録の作業ルートが渡した作業ルートと同じ。config_root が None なら
    前の起動の命令の記録で、開発の機体のデモの組（`dev` が真・`mode` が demo）。config_root があれば起動の土台の記録で、
    形の版が `SERVE_SCHEMAS` の物・記録の `run_id` が状態の印と同じ・開発の機体の組（`mode` が dev・
    `usable_as_validation` が偽）・`paths` の `config_root` と `serve_home` が渡した設定の置き場所とその serve の置き場と
    同じ・版で決まる道（`repo`・`machine`）が、その版なら絶対の道であり、その版でなければ無い。
    """
    if not isinstance(rec, dict) or rec.get("result") != "started" or "ended" in rec:
        raise Stop(f"起動の記録が「起動した」でない（終わっている）: {record}")
    paths = rec.get("paths") if isinstance(rec.get("paths"), dict) else {}
    if config_root is None:
        if rec.get("dev") is not True or rec.get("mode") != "demo":
            raise Stop(f"開発の機体のデモの組でない（前の起動の命令の組は、開発の機体のデモの組だけを相手にする）: {record}")
    else:
        version = rec.get("schema_version")
        want = SERVE_SCHEMAS.get(version) if _int(version) else None
        if want is None:
            raise Stop(f"起動の土台の記録の形の版が違う（{'・'.join(map(str, SERVE_SCHEMAS))} だけを読む）: {record}")
        if rec.get("run_id") != run_id:
            raise Stop(f"起動の土台の記録の組の名前が、状態の印（state/run_id）と合わない: {record}")
        if rec.get("mode") != "dev" or rec.get("usable_as_validation") is not False:
            raise Stop(f"開発の機体の組でない（起動の土台の組は、mode が dev の組だけを相手にする）: {record}")
        if paths.get("config_root") != str(config_root) or paths.get("serve_home") != str(serve_home(config_root)):
            raise Stop(f"起動の土台の記録の設定の置き場所が、画面の段が決めた設定の置き場所と違う: {record}")
        for key in sorted({k for keys in SERVE_SCHEMAS.values() for k in keys}):
            have = paths.get(key)
            if key in want and not (isinstance(have, str) and os.path.isabs(have)):
                raise Stop(f"起動の土台の記録（形の版 {version}）の paths に {key} の絶対の道が無い: {record}")
            if key not in want and key in paths:
                raise Stop(f"起動の土台の記録（形の版 {version}）の paths に、その版に無い {key} がある: {record}")
    if paths.get("work_root") != str(work_root):
        raise Stop(f"起動の記録の作業ルートが違う: {record}")


def read_run_record(work_root: Path, *, roles: "dict[str, str]", alive=run_marked,
                    start_hint: str = "先に起動の命令で組を起こしてください",
                    config_root: "Path | None" = None) -> RunRecord:
    """組の起動の記録を読み、共通の照らしを流す。

    config_root（設定の置き場所の絶対の道）を渡すと、撮像側の Core の製品の起動の土台の記録（設定の置き場所の親の
    `.state/serve/` の `state/run_id` と `runs/<run_id>.json`。PID の印は `state/<役>.pid`）を読む。渡さなければ、前の
    起動の命令の記録（作業ルートの `app_run/state/run_id` と `app_run/runs/<run_id>.json`。PID の印は
    `app_run/state/<役>.pid`）を読む。roles は役の名前 → 記録の `listen` の口の番号の鍵（例
    `{"ui": "ui_port", "gdm": "gdm_port"}`）。照らすこと: 記録の名前の形・記録の中身（`check_record`）・役ごとの PID が
    PID の印と合い、組の印を持つ・待ち受けがこの機械の口・口の番号が役ごとに違う。
    """
    if config_root is None:
        run = work_root / "app_run"
    elif not isinstance(config_root, Path) or not config_root.is_absolute():
        raise Stop(f"設定の置き場所は絶対の道（Path）で渡してください: {config_root}")
    else:
        run = serve_home(config_root)
    try:
        run_id = (run / "state" / "run_id").read_text(encoding="utf-8").strip()
    except OSError:
        raise Stop(f"組が動いていません（{run}/state/run_id が無い）。{start_hint}") from None
    if not RUN_ID.fullmatch(run_id):
        raise Stop(f"起動の記録の名前が読めません: {run}/state/run_id")
    path = run / "runs" / f"{run_id}.json"
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise Stop(f"起動の記録を読めません: {path}") from None
    check_record(rec, path, run_id, work_root, config_root)
    pids_rec = rec.get("pids") if isinstance(rec.get("pids"), dict) else {}
    pids: "dict[str, int]" = {}
    for name in roles:
        pid = pids_rec.get(name)
        try:
            have = int((run / "state" / f"{name}.pid").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            raise Stop(f"組の {name} の PID の印が読めません（{run}/state/{name}.pid）") from None
        if not _int(pid) or pid != have or not alive(pid, run_id):
            raise Stop(f"組の {name} が動いていません（起動の記録の PID と合わない・止まっている・組の印が無い）")
        pids[name] = pid
    listen = rec.get("listen") if isinstance(rec.get("listen"), dict) else {}
    host = LOCAL_HOSTS.get(str(listen.get("host") or ""))
    if host is None:
        raise Stop("組の待ち受けがこの機械の口でない（127.0.0.1・localhost・0.0.0.0 だけを開く）")
    origins: "dict[str, str]" = {}
    for name, key in roles.items():
        p = listen.get(key)
        if not _int(p) or not 0 < p < 65536:
            raise Stop(f"起動の記録の {key} が読めません")
        origins[name] = f"http://{host}:{p}"
    if len(set(origins.values())) != len(origins):
        raise Stop("起動の記録の組の口が重なっています")
    return RunRecord(run_id, path, rec, origins, pids, config_root)


# ------------------------------------------------------------------ 環境・口・確かめ

def clean_environ(environ: "dict[str, str]", browsers: Path, tmp: Path) -> "dict[str, str]":
    """Playwright を動かす処理の環境（決めた名前だけ）。"""
    env = {k: environ[k] for k in ENV_KEEP if k in environ}
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    env["TMPDIR"] = str(tmp)
    return env


def browser_env(env: "dict[str, str]", pw_dir: Path) -> "dict[str, str]":
    """ブラウザの処理の環境（案件のフォルダの共有ライブラリと字体だけを足す）。"""
    out = {k: env[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR") if k in env}
    out["LD_LIBRARY_PATH"] = str(pw_dir / "libs" / "lib")
    out["FONTCONFIG_FILE"] = str(pw_dir / "fonts.conf")
    return out


def _origin(url: str) -> str:
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def held_where(url: str, origins: "tuple[str, ...]") -> str:
    """止めた要求の記録に残す場所: 組の口なら道だけ、ほかは scheme と host と port だけ（問い合わせの値・URL の
    利用者名と合言葉の部分は残さない）。WebSocket（ws・wss）は http・https に読み替えて組の口と照らす。"""
    u = urlsplit(url)
    http_like = {"ws": "http", "wss": "https"}.get(u.scheme, u.scheme)
    if f"{http_like}://{u.netloc}" in origins:
        return u.path
    try:
        host, port = u.hostname or "", u.port
    except ValueError:
        host, port = u.hostname or "", None
    if ":" in host:
        host = f"[{host}]"
    return f"{u.scheme}://{host}" + (f":{port}" if port is not None else "")


def origin_verdict(method: str, url: str, origins: "tuple[str, ...]", login_open: bool) -> "str | None":
    """既定の決め方: この組の口（と data:・blob:・about:）だけを通す。通すなら None、止めるなら理由の種類。"""
    u = urlsplit(url)
    if u.scheme in ("data", "blob", "about"):
        return None
    if _origin(url) not in origins:
        return "other-origin"
    return None


class Gate:
    """ブラウザの要求を決めた形だけに通す（ブラウザの中の門。ctx.route に渡す。手元の門〔`GateProxy`〕も同じ決め方を
    使う）。止めた要求は道だけを残す（問い合わせの値は残さない）。

    verdict は (method, url, origins, login_open) から、通すなら None・止めるなら理由の種類を返す関数。
    どの決め方でも、組の口でない要求と、ログインを送る間のほかのログインの送り口への送りは止める（画面の段の決め方が
    通しても）。決め方は、ブラウザの中の門と手元の門の両方から（手元の門からは別の thread で）呼ばれる。決め方を呼ぶ間と
    記録に足す間は、錠（lock）で 1 つずつにする。
    """

    #: ログインの送り口。道具がログインを送る間（login_open）のほかは、どの決め方でも止める
    LOGIN = LOGIN_PATH

    def __init__(self, origins: "tuple[str, ...]", held: "list | None" = None, verdict=None) -> None:
        self.origins = tuple(origins)
        self.login_open = False
        self.held = held if held is not None else []
        self.verdict = verdict or origin_verdict
        self.told: "set[str]" = set()          # 記録した断りの印（重なりを除く。印は記録に残さない）
        self.lock = threading.Lock()

    def why(self, method: str, url: str) -> "str | None":
        # 組の口の照らしは、この関数の中に持つ（module の関数の名前で引かない。画面の段が差し替えても外れない）
        from urllib.parse import urlsplit as split
        with self.lock:
            u = split(url)
            if u.scheme not in ("data", "blob", "about") and f"{u.scheme}://{u.netloc}" not in self.origins:
                return "other-origin"
            if not self.login_open and method not in ("GET", "HEAD") and u.path.rstrip("/") == self.LOGIN:
                return "login-closed"
            try:
                got = self.verdict(method, url, self.origins, self.login_open)
            except Exception:   # noqa: BLE001 - 決め方の誤りは止める側に倒す
                return "verdict-error"
            return got

    def __call__(self, route) -> None:
        req = route.request
        why = self.why(req.method, req.url)
        if why is None:
            route.continue_()
            return
        with self.lock:
            self.held.append({"why": why, "method": req.method, "where": held_where(req.url, self.origins)})
        route.abort()

    def proxied(self, why: str, method: str, where: str) -> None:
        """手元の門（`GateProxy`）が断った送りを記録する（`via: proxy`。どの理由でも通らない扱いにする）。"""
        with self.lock:
            self.held.append({"why": why, "method": method, "where": where, "via": PROXY_VIA})

    def websocket(self, ws) -> None:
        """WebSocket は、どの決め方でも通さない（ctx.route_web_socket に渡す）。記録だけにする。

        `connect_to_server` を呼ばないので、組の口へもほかの口へも繋がらない（画面には、どこへも繋がらない WebSocket が
        残る）。扱いの中では、Playwright の待つ形の API（`ws.close()` など）を呼ばない（同期の API では、扱いの中で
        呼ぶと戻らず、流れが止まる）。
        """
        try:
            url = str(ws.url)
        except Exception:   # noqa: BLE001 - 読めなくても止める
            url = ""
        with self.lock:
            self.held.append({"why": "websocket", "method": "WEBSOCKET", "where": held_where(url, self.origins)})

    def failed(self, request) -> None:
        """手元の門（文脈の proxy）に繋がらずに止まった要求を記録する（ctx.on("requestfailed") に渡す）。

        画面の文脈の要求は、どれも手元の門を通る。手元の門に繋がらない（止めた後・作り損ねた後など）ときは、要求は網の
        段で止まり、どこにも送られない。止まった物は、通らない扱いにする。
        """
        try:
            failure = str(request.failure or "")
            if NO_EXIT_FAILURE not in failure:
                return
            entry = {"why": "outside", "method": str(request.method), "where": held_where(str(request.url), self.origins)}
        except Exception:   # noqa: BLE001 - 読めなくても、要求は網の段で止まっている
            entry = {"why": "outside", "method": "?", "where": "?"}
        with self.lock:
            self.held.append(entry)

    def blocked(self, message) -> None:
        """初めの script で使えなくした口を、画面が使おうとした（ctx.on("console") に渡す）。記録して通らない扱いにする。

        知らせ（「頭 + 断りの印 + ":" + 口の名前」）は、初めの script が画面の script より先に控えた console から来る。
        同じ断りの知らせが 2 度来ることがある（離れる途中の文書の分を、同じ origin のほかの文書が出す）ので、断りの印で
        重なりを除く。記録には、決めた口の名前だけを残す（印は残さない）。
        """
        try:
            text = message.text
            if not isinstance(text, str) or not text.startswith(BLOCKED_MARK):
                return
        except Exception:   # noqa: BLE001 - 読めない知らせは、使えなくした口の知らせでない
            return
        ident, _, name = text[len(BLOCKED_MARK):].rpartition(":")
        with self.lock:
            if ident:
                if ident in self.told:            # 同じ断りの 2 度目の知らせ（離れる途中の文書の分を、ほかの文書が出した）
                    return
                self.told.add(ident)
            self.held.append({"why": "blocked-api", "method": "API", "where": name if name in BLOCKED_NAMES else "?"})


#: 網の段で止まった要求の失敗の文（文脈の proxy〔手元の門〕に繋がらない）
NO_EXIT_FAILURE = "ERR_PROXY_CONNECTION_FAILED"
#: 画面の文脈で使えなくする口（手元の門と重ねて守る。HTTP でない送りは手元の門に掛からない）。どれも門（route・
#  route_web_socket）を通らずに送る:
#  Worker・SharedWorker（中の WebSocket に門の差し替えが入らない。service worker は文脈の service_workers="block" で
#  止める）・WebSocketStream（門の差し替えは WebSocket だけ）・RTCPeerConnection（UDP は門にも proxy にも掛からない。
#  起動の引数 CHROMIUM_ARGS でも止める）・WebTransport・fetchLater（ブラウザの側から送る。起動の引数でも止める）
BLOCKED_APIS = ("Worker", "SharedWorker", "WebSocketStream", "RTCPeerConnection", "webkitRTCPeerConnection",
                "WebTransport", "fetchLater")
#: 画面の文脈で使えなくする navigator の口（Navigator.prototype の持ち物）。sendBeacon（門〔route〕を通らずに送る
#  ことがある）
BLOCKED_NAVIGATOR = ("sendBeacon",)
#: keepalive の送り（fetch・Request の keepalive: true。門を通らずに送ることがある）を断ったときの知らせの名前（画面が
#  どの時に使っても断る）
KEEPALIVE = "keepalive"
#: 知らせの名前として記録に残す物（ほかは "?"）
BLOCKED_NAMES = BLOCKED_APIS + BLOCKED_NAVIGATOR + (KEEPALIVE,)
#: 使えなくした口を画面が使おうとしたときの知らせ（console）の頭
BLOCKED_MARK = "mirumeai-screen-walk-blocked:"
#: 画面の文脈の初めの script。BLOCKED_APIS（窓の持ち物）と BLOCKED_NAVIGATOR（Navigator.prototype の持ち物）を、呼ぶと
#  知らせて断る形に置き換える。fetch と Request は呼び出しの入口だけを包む: fetch は送る前に元の Request で要求を作って
#  keepalive を照らし、立っていれば知らせて断る（ほかの送りは、作った要求を元の fetch に渡す）。Request は作った後に
#  keepalive を照らし、立っていれば知らせて断る（Request.prototype.constructor も包んだ物にする）。どれも置き換え直せない
#  形にし、使う元の口・照らしの getter・知らせの console と localStorage の口は、画面の script より先に控える。strict に
#  して、画面の関数が `.caller` で中の関数を取れないようにする
NO_OTHER_CHANNELS = """(() => {
  "use strict";
  const names = %s, navNames = %s, mark = %s, keepaliveName = %s;
  const tell = console.warn.bind(console);
  const call = Function.prototype.call.bind(Function.prototype.call);
  // 知らせは「頭 + 断りの印 + ":" + 口の名前」。離れる途中の文書（移った・開いた側に閉じられた）の console は道具に
  // 届かないので、断るたびに同じ origin の localStorage にも残し、同じ origin のほかの文書（移った先・開いた側）が、
  // 出来たときと storage の知らせで console に出して消す。道具は断りの印で重なりを除く。記録はできる限りのもの: 同じ
  // origin の文書が後に無いとき・localStorage が使えない文書・画面が localStorage を消したときは、記録に残らないことが
  // ある（送りはどれも断る）
  const store = (() => { try { return globalThis.localStorage; } catch (e) { return null; } })();
  const SP = Storage.prototype, random = Math.random, floor = Math.floor, startsWith = String.prototype.startsWith;
  const getItem = SP.getItem, setItem = SP.setItem, removeItem = SP.removeItem, keyAt = SP.key;
  const lengthOf = Object.getOwnPropertyDescriptor(SP, "length").get;
  let seq = 0;
  const sweep = () => {
    if (!store) return;
    try {
      const keys = [];
      for (let i = call(lengthOf, store) - 1; i >= 0; i--) {
        const key = call(keyAt, store, i);
        if (key !== null && call(startsWith, key, mark)) keys.push(key);
      }
      for (const key of keys) {
        const name = call(getItem, store, key);
        call(removeItem, store, key);
        if (name !== null) tell(key + ":" + name);
      }
    } catch (e) {}
  };
  sweep();
  addEventListener("storage", sweep, true);
  const refuse = (name) => {
    const key = mark + (++seq) + "-" + floor(call(random, Math) * 1e12);
    try { tell(key + ":" + name); } catch (e) {}
    if (store) { try { call(setItem, store, key, name); } catch (e) {} }
    return new TypeError(name + " is disabled while the screen walk runs");
  };
  const lock = (owner, name, value, enumerable) => {
    try {
      Object.defineProperty(owner, name, {value: value, writable: false, configurable: false, enumerable: enumerable});
    } catch (e) {}
  };
  for (const name of names) {
    lock(globalThis, name, function () { throw refuse(name); }, false);
  }
  for (const name of navNames) {
    lock(Navigator.prototype, name, function () { throw refuse(name); }, true);
  }
  const nativeFetch = globalThis.fetch, NativeRequest = globalThis.Request, PromiseReject = Promise.reject.bind(Promise);
  const keepaliveOf = Object.getOwnPropertyDescriptor(NativeRequest.prototype, "keepalive").get;
  const construct = Reflect.construct;
  const Request = new Proxy(NativeRequest, {
    construct(target, args, newTarget) {
      const request = construct(target, args, newTarget);
      if (call(keepaliveOf, request)) throw refuse(keepaliveName);
      return request;
    },
  });
  lock(globalThis, "Request", Request, false);
  lock(NativeRequest.prototype, "constructor", Request, false);
  lock(globalThis, "fetch", function fetch(input) {
    if (arguments.length === 0) return call(nativeFetch, globalThis);   // 元のとおり、引数が足りないと断る
    let request;
    try {
      request = new NativeRequest(input, arguments[1]);
    } catch (e) {
      return PromiseReject(e);
    }
    if (call(keepaliveOf, request)) {
      return PromiseReject(refuse(keepaliveName));
    }
    return call(nativeFetch, globalThis, request);
  }, true);
})();""" % (json.dumps(list(BLOCKED_APIS)), json.dumps(list(BLOCKED_NAVIGATOR)), json.dumps(BLOCKED_MARK),
             json.dumps(KEEPALIVE))
#: ブラウザの起動の引数。WebRTC の UDP を proxy を通さずに送らない（proxy は UDP を運ばないので、UDP は送られない）。
#  fetchLater を使えなくする（初めの script と重ねて守る）。`--disable-features` は使わない（Playwright が既定で渡す
#  `--disable-features` の並びを置き換え、既定で止めている機能が戻るため）。`--enable-features` も同じ理由で使わない
CHROMIUM_ARGS = ("--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-blink-features=FetchLaterAPI")


#: 手元の門が断った送りの記録の印（`held` の `via`。どの理由でも通らない扱いにする）
PROXY_VIA = "proxy"
#: 手元の門の資格を求める知らせ（407 の Proxy-Authenticate）
PROXY_REALM = 'Basic realm="screen-walk"'
#: 手元の門が組の口へ繋ぐ時間の上限・組の口とブラウザの 1 度の読み書きを待つ時間の上限（秒。流し続ける返りは、
#  届くたびに数え直す）
PROXY_CONNECT_TIMEOUT = 15
PROXY_IO_TIMEOUT = 300
#: 手元の門が組の口へ渡さない見出し（繋ぎごとの物と proxy の物。Connection に名前を書いた見出しも渡さない）。返りから
#  ブラウザへも渡さない
HOP_HEADERS = frozenset({"connection", "keep-alive", "proxy-authorization", "proxy-authenticate", "proxy-connection",
                         "te", "trailer", "transfer-encoding", "upgrade"})
#: 手元の門が読む要求の行と見出しの行の長さの上限・本文と返りを渡す 1 度の大きさ
PROXY_LINE_MAX = 65536
PROXY_PIECE = 65536


def connect_where(target: str) -> str:
    """CONNECT の行き先の記録（host と port だけ。読めなければ "?"）。"""
    try:
        u = urlsplit("//" + target)
        host, port = u.hostname or "", u.port
    except ValueError:
        return "?"
    if not host:
        return "?"
    if ":" in host:
        host = f"[{host}]"
    return host + (f":{port}" if port is not None else "")


class _ProxyServer(socketserver.ThreadingTCPServer):
    """手元の門の待ち受け（この機械の口の空いた番号。ほかの処理が同じ口で待ち受けられないよう、口の使い回しを許さない）。"""

    allow_reuse_address = False
    daemon_threads = True
    block_on_close = False

    def __init__(self, owner: "GateProxy") -> None:
        self.owner = owner
        super().__init__(("127.0.0.1", 0), _ProxyHandler)

    def process_request(self, request, client_address):
        t = threading.Thread(target=self.process_request_thread, args=(request, client_address), daemon=True)
        if not self.owner.keep(request, t):
            self.shutdown_request(request)
            return
        t.start()

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.owner.drop(request)

    def handle_error(self, request, client_address):   # noqa: D102 - 誤りの文（道・問い合わせを含みうる）を出さない
        pass


class _ProxyHandler(http.server.BaseHTTPRequestHandler):
    """手元の門の 1 つの繋ぎ（ブラウザから。HTTP/1.1 で、同じ繋ぎに続けて来る要求も読む）。"""

    protocol_version = "HTTP/1.1"
    timeout = PROXY_IO_TIMEOUT
    disable_nagle_algorithm = True           # 見出しと本文を分けて書いても待たない（組の口への繋ぎは http.client が同じにする）

    def log_message(self, *a):   # noqa: D102 - 要求の行（問い合わせの値を含む）を出さない
        pass

    def handle_expect_100(self):   # noqa: D102 - 資格と決め方を照らす前に「続けて」を返さない
        return True

    def handle_one_request(self):   # noqa: D102
        try:
            self.raw_requestline = self.rfile.readline(PROXY_LINE_MAX + 1)
            if not self.raw_requestline or len(self.raw_requestline) > PROXY_LINE_MAX:
                self.close_connection = True
                return
            if not self.parse_request():
                self.close_connection = True
                return
            self.server.owner.serve(self)
            self.wfile.flush()
        except (OSError, ValueError, http.client.HTTPException):
            self.close_connection = True

    def reply(self, code: int, headers: "tuple[tuple[str, str], ...]" = ()) -> None:
        """本文の無い返りを返して、この繋ぎを閉じる（読んでいない本文を次の要求と読まないため）。"""
        self.send_response_only(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True


def _read_exact(rfile, n: int, write) -> None:
    """rfile から n バイトを、決めた大きさずつ読んで write に渡す（足りなければ ValueError）。"""
    while n > 0:
        piece = rfile.read(min(n, PROXY_PIECE))
        if not piece:
            raise ValueError("本文が途中で終わった")
        write(piece)
        n -= len(piece)


def _copy_chunked(rfile, write) -> None:
    """chunked の本文を読み、chunked のまま write に渡す（trailer は渡さない）。形が読めなければ ValueError。"""
    while True:
        line = rfile.readline(PROXY_LINE_MAX + 1)
        if not line or len(line) > PROXY_LINE_MAX:
            raise ValueError("chunk の大きさの行が読めない")
        size_text = line.split(b";", 1)[0].strip()
        if not re.fullmatch(rb"[0-9A-Fa-f]{1,16}", size_text):
            raise ValueError("chunk の大きさが読めない")
        size = int(size_text, 16)
        if size == 0:
            while True:                            # trailer は読み捨てる
                t = rfile.readline(PROXY_LINE_MAX + 1)
                if not t or len(t) > PROXY_LINE_MAX:
                    raise ValueError("trailer が読めない")
                if t in (b"\r\n", b"\n"):
                    break
            write(b"0\r\n\r\n")
            return
        write(b"%x\r\n" % size)
        _read_exact(rfile, size, write)
        if rfile.readline(3) not in (b"\r\n", b"\n"):
            raise ValueError("chunk の終わりが読めない")
        write(b"\r\n")


class GateProxy:
    """組の口への送りも照らす手元の門（forward proxy。この処理の中で、この機械の口の空いた番号で待ち受ける）。

    画面の文脈の proxy に渡し（`settings`）、ブラウザの要求は組の口へのものもすべてここを通す。ブラウザの中の門（route）と
    同じ決め方（`Gate.why`。画面の段の決め方・ログインの送り口を閉じる守り）を、すべての送りに当てる（門〔route〕を
    通らない送り〔転送の先・先読み・ダウンロードのリンクなど〕にも当たる）:

    - 通る物だけを、組の口へ送る（`http://127.0.0.1:<組の口の番号>` だけに繋ぐ。転送〔3xx〕には付いていかず、そのまま
      ブラウザへ返す。返りは、届いた分から流し続けて渡す。proxy の見出しは組の口へ渡さない）
    - 断った物は組の口へ送らず、403 を返し、記録して（`Gate.proxied`。`via: proxy`）通らない扱いにする。組の口のほかへの
      送りは `outside`、ほかは決め方の理由の種類で残す。記録は `held_where` の形（組の口なら道だけ。問い合わせの値・
      cookie は残さない）
    - `CONNECT`（https・ws の通り道）は、どれも断って記録する（行き先の host と port だけ）
    - 無作為の資格（流れごとに作り、Playwright の proxy の設定で渡す Basic の資格）の無い送りは、決め方を当てずに 407 を
      返す（どこにも送らず、記録しない。手元のほかの処理から使えなくするため。ブラウザは資格を付けて送り直す）

    `close()` で止める（待ち受けを閉じ、続いている繋ぎを切り、扱いの thread の終わりを待つ）。資格は表示しない。
    """

    def __init__(self, gate: Gate) -> None:
        self.gate = gate
        self.user = secrets.token_hex(16)
        self.password = secrets.token_hex(24)
        self._auth = ("Basic " + base64.b64encode(f"{self.user}:{self.password}".encode("ascii")).decode("ascii"))
        self._lock = threading.Lock()
        self._socks: "set[socket.socket]" = set()
        self._threads: "list[threading.Thread]" = []
        self.closed = False
        self.server = _ProxyServer(self)
        self.port = self.server.server_address[1]
        self._serving = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self._serving.start()

    def __repr__(self) -> str:
        return f"GateProxy(port={self.port}, closed={self.closed})"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("手元の門は写せません")

    def settings(self) -> dict:
        """画面の文脈の proxy の設定。どの口への要求も（この機械の口〔loopback〕と組の口も）この門を通す。

        Chromium は、この機械の口を既定で proxy を通さずに送るので、`<-loopback>` で外す（Playwright の版の振る舞いに
        頼らず、自分で書く）。proxy を通さずに送る口は書かない。
        """
        return {"server": f"http://127.0.0.1:{self.port}", "bypass": "<-loopback>",
                "username": self.user, "password": self.password}

    # -------------------------------------------------- 繋ぎの控え（止めるときに切る）

    def keep(self, sock: socket.socket, thread: "threading.Thread | None" = None) -> bool:
        with self._lock:
            if self.closed:
                return False
            self._socks.add(sock)
            if thread is not None:
                self._threads = [t for t in self._threads if t.is_alive()] + [thread]
            return True

    def drop(self, sock: socket.socket) -> None:
        with self._lock:
            self._socks.discard(sock)

    def close(self) -> None:
        """止める（何度呼んでもよい）。待ち受けを閉じ、続いている繋ぎ（ブラウザから・組の口へ）を切る。"""
        with self._lock:
            if self.closed:
                return
            self.closed = True
            socks = list(self._socks)
            threads = list(self._threads)
        try:
            self.server.shutdown()
        finally:
            self.server.server_close()
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        deadline = time.monotonic() + 5
        for t in [self._serving, *threads]:
            t.join(max(0.0, deadline - time.monotonic()))

    # -------------------------------------------------- 1 つの要求

    def authorized(self, headers) -> bool:
        got = headers.get_all("Proxy-Authorization") or []
        return len(got) == 1 and hmac.compare_digest(got[0].strip().encode("utf-8", "replace"),
                                                     self._auth.encode("ascii"))

    def serve(self, h: _ProxyHandler) -> None:
        method, target = h.command, h.path
        if not self.authorized(h.headers):
            h.reply(407, (("Proxy-Authenticate", PROXY_REALM),))
            return
        if method == "CONNECT":
            self.gate.proxied("connect", method, connect_where(target))
            h.reply(403)
            return
        try:
            u = urlsplit(target)
            port = u.port
        except ValueError:
            u, port = None, None
        if u is None or not u.scheme or not u.netloc:   # 絶対の URL でない（ブラウザは proxy へこの形で送らない）
            self.gate.proxied("outside", method, "?")
            h.reply(403)
            return
        if u.scheme != "http":
            self.gate.proxied("outside", method, held_where(target, self.gate.origins))
            h.reply(403)
            return
        why = self.gate.why(method, target)
        if why is not None:
            self.gate.proxied("outside" if why == "other-origin" else why, method, held_where(target, self.gate.origins))
            h.reply(403)
            return
        if f"http://{u.netloc}" not in self.gate.origins or u.hostname != "127.0.0.1" or port is None:
            self.gate.proxied("outside", method, held_where(target, self.gate.origins))   # 決め方が通しても、組の口のほかへは繋がない
            h.reply(403)
            return
        self.forward(h, method, u.netloc, port, (u.path or "/") + (f"?{u.query}" if u.query else ""))

    def forward(self, h: _ProxyHandler, method: str, netloc: str, port: int, path: str) -> None:
        """通った要求を組の口へ送り、返りを流し続けて渡す（転送には付いていかない）。"""
        te = [v.strip().lower() for v in h.headers.get_all("Transfer-Encoding") or []]
        cl = h.headers.get_all("Content-Length") or []
        if te and (te != ["chunked"] or cl) or len(set(cl)) > 1 or (cl and not re.fullmatch(r"[0-9]{1,18}", cl[0].strip())):
            h.reply(400)                           # 本文の長さの形が読めない（2 つの読み方が出来る形は送らない）
            return
        named = {n.strip().lower() for v in h.headers.get_all("Connection") or [] for n in v.split(",")}
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=PROXY_CONNECT_TIMEOUT)
        try:
            try:
                conn.connect()
            except OSError:
                h.reply(502)
                return
            if not self.keep(conn.sock):
                h.reply(502)
                return
            conn.sock.settimeout(PROXY_IO_TIMEOUT)
            try:
                conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
                for k, v in h.headers.items():
                    low = k.lower()
                    if low in HOP_HEADERS or low in named or low in ("host", "content-length", "expect"):
                        continue
                    conn.putheader(k, v)
                conn.putheader("Host", netloc)
                conn.putheader("Connection", "close")
                if te:
                    conn.putheader("Transfer-Encoding", "chunked")
                elif cl:
                    conn.putheader("Content-Length", str(int(cl[0])))
                conn.endheaders()
                if te:
                    _copy_chunked(h.rfile, conn.send)
                elif cl:
                    _read_exact(h.rfile, int(cl[0]), conn.send)
            except (OSError, ValueError, http.client.HTTPException):
                h.reply(502)
                return
            try:
                resp = conn.getresponse()
            except (OSError, http.client.HTTPException):
                h.reply(502)
                return
            self.relay(h, method, resp)
        finally:
            if conn.sock is not None:
                self.drop(conn.sock)
            conn.close()

    @staticmethod
    def relay(h: _ProxyHandler, method: str, resp: http.client.HTTPResponse) -> None:
        """組の口の返りを、届いた分からブラウザへ渡す（長さの形は組の口の形に合わせ、繋ぎごとの見出しは渡さない）。"""
        if 100 <= resp.status < 200:               # 繋ぎを替える返り（Upgrade は渡していない）は渡さない
            h.reply(502)
            return
        named = {n.strip().lower() for v in resp.headers.get_all("Connection") or [] for n in v.split(",")}
        h.send_response_only(resp.status, resp.reason)
        for k, v in resp.getheaders():
            low = k.lower()
            if low in HOP_HEADERS or low in named or low == "content-length":
                continue
            h.send_header(k, v)
        if method == "HEAD" or resp.status == 304:     # 本文の無い返り（長さは GET の本文の長さのまま渡す）
            length = resp.headers.get("Content-Length")
            if length is not None:
                h.send_header("Content-Length", length.strip())
            h.end_headers()
            return
        if resp.status == 204:
            h.end_headers()
            return
        chunked = resp.chunked and h.request_version == "HTTP/1.1"
        if resp.length is not None:
            h.send_header("Content-Length", str(resp.length))
        elif chunked:
            h.send_header("Transfer-Encoding", "chunked")
        else:                                      # 閉じて終わりを知らせる返り
            h.send_header("Connection", "close")
            h.close_connection = True
        h.end_headers()
        left = resp.length
        while left is None or left > 0:
            piece = resp.read1(PROXY_PIECE if left is None else min(left, PROXY_PIECE))
            if not piece:
                break
            if left is not None:
                left -= len(piece)
            h.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece) if chunked else piece)
        if left:                                   # 組の口が途中で閉じた。ブラウザにも途中で終わったと分かるように閉じる
            h.close_connection = True
            return
        if chunked:
            h.wfile.write(b"0\r\n\r\n")


class Dialogs:
    """画面の確かめ（confirm・alert・prompt）。どれも受けず、断って印を残す。"""

    def __init__(self) -> None:
        self.refused: list = []

    def __call__(self, dialog) -> None:
        self.refused.append(f"{dialog.type}: {dialog.message}")
        dialog.dismiss()


def parse_steps(text: str, steps: "tuple[str, ...]", not_in_all: "tuple[str, ...]" = ()) -> "list[str]":
    """`--steps` を読む。`all` は not_in_all を除いた段。名指しは決めた段の並びに並べ直す。"""
    if text == "all":
        return [s for s in steps if s not in not_in_all]
    want = [s.strip() for s in text.split(",") if s.strip()]
    bad = [s for s in want if s not in steps]
    if bad or not want:
        raise Stop(f"--steps は all か {','.join(steps)} の組み合わせ（読めない: {','.join(bad) or '空'}）")
    return [s for s in steps if s in want]


def private_dir(path: Path) -> Path:
    """本人だけのフォルダ（700）。無い親も 700 で作る（`mkdir(parents=True)` は親を umask のまま作るので、流す間の
    umask によらない）。前から在る親の権限は変えない。"""
    missing = []
    p = path
    while not os.path.lexists(p) and p != p.parent:
        missing.append(p)
        p = p.parent
    for d in reversed(missing):
        try:
            os.mkdir(d, 0o700)
        except FileExistsError:
            continue
        os.chmod(d, 0o700)
    if path.is_symlink() or not path.is_dir():
        raise Stop(f"本人だけのフォルダにできません（フォルダでない・リンク）: {path}")
    os.chmod(path, 0o700)
    return path


# ------------------------------------------------------------------ 置き場の前後の照らし

def tree_state(root: Path, skip: "tuple[str, ...]" = ()) -> "dict[str, tuple]":
    """フォルダの中の形（相対の道 → 種類・大きさ・mtime・権限）。リンクはたどらない。根の skip は見ない。"""
    out: "dict[str, tuple]" = {}

    def odd(e: OSError) -> None:
        raise e

    for dirpath, dirnames, filenames in os.walk(root, onerror=odd):
        d = Path(dirpath)
        if d == root:
            dirnames[:] = [n for n in dirnames if n not in skip]
            filenames = [n for n in filenames if n not in skip]
        for name in dirnames + filenames:
            p = d / name
            st = os.lstat(p)
            kind = stat.S_IFMT(st.st_mode)
            out[p.relative_to(root).as_posix()] = (
                kind, st.st_size if stat.S_ISREG(st.st_mode) else 0, st.st_mtime_ns, stat.S_IMODE(st.st_mode))
    return out


def tree_changes(before: "dict[str, tuple]", after: "dict[str, tuple]") -> dict:
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
    return {"added": len(added), "removed": len(removed), "changed": len(changed),
            "paths": (added + removed + changed)[:20]}


def snapshot(places: "dict[str, tuple[Path, tuple[str, ...]]]") -> "dict[str, dict[str, tuple]]":
    return {name: tree_state(root, skip) for name, (root, skip) in places.items()}


# ------------------------------------------------------------------ 記録

@dataclass
class Walk:
    out: Path
    steps: list = field(default_factory=list)
    shot_no: int = 0

    def shot(self, page, name: str) -> str:
        """画面の写し。認証の画面と、合言葉の入力欄が伏せ字でない画面は撮らない。利用者の名前は伏せる。"""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name or ""):
            raise StepFailed("写しの名前は英数字・_・- だけにしてください")
        if urlsplit(page.url).path.startswith("/auth/"):
            raise StepFailed("認証の画面は写しを撮りません")
        if page.locator(SECRET_FIELDS).evaluate_all("es => es.filter(e => e.type !== 'password').length"):
            raise StepFailed("合言葉の入力欄が伏せ字でないので、写しを撮りません")
        self.shot_no += 1
        fn = f"{self.shot_no:02d}-{name}.png"
        page.screenshot(path=str(self.out / fn), full_page=True, mask=[page.locator(USER_BADGE)])
        return fn


def text(page, sel: str) -> str:
    return (page.locator(sel).inner_text() or "").strip()


def visible(page, sel: str) -> bool:
    return page.locator(sel).is_visible()


def wait(page, js: str, timeout_s: float) -> None:
    page.wait_for_function(js, timeout=timeout_s * 1000, polling=500)


# ------------------------------------------------------------------ 組への直の要求（ブラウザに頼らない）

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """転送に付いていかない（3xx は付いていかずに HTTPError にする。見出しを転送の先へ送らない）。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):   # noqa: D102
        return None


def direct(method: str, url: str, headers: "dict[str, str]", *, origins, timeout: float = 15) -> bytes:
    """この組の口へ、proxy を通さずに送る（ログアウトと後片付け。ブラウザが落ちていても動く）。

    送る先は、この機械の http の口で、origins（この組の口）のどれかに限る。転送（3xx）には付いていかない
    （urllib.error.HTTPError。OSError として、呼ぶ側では「確かめられない」扱い）。
    """
    u = urlsplit(url)
    if u.scheme != "http" or u.hostname not in LOCAL_HOSTS or _origin(url) not in tuple(origins):
        raise ValueError("この機械のこの組の口でない")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    req = urllib.request.Request(url, data=b"" if method == "POST" else None, headers=headers, method=method)
    with opener.open(req, timeout=timeout) as resp:   # noqa: S310 - この組の口だけ
        return resp.read()


class Session:
    """門番のログインの状態。道具が持ち、どの道の後片付けからも読む。token は表示しない。"""

    __slots__ = ("origin", "fail_mark", "attempted", "token", "token_known", "logout", "ctx")

    def __init__(self, origin: str, fail_mark: "Path | None" = None) -> None:
        self.origin = origin
        self.fail_mark = fail_mark
        self.attempted = False         # ログインの「送る」を押したか
        self.token: "str | None" = None
        self.token_known = False       # 押した後に cookie を読めたか（読めないと、セッションの有無が分からない）
        self.logout: "str | None" = None
        self.ctx = None                # ログインを送った文脈（セッションの有無はこの文脈からだけ読む）

    def __repr__(self) -> str:
        return f"Session(attempted={self.attempted}, logout={self.logout!r})"

    __str__ = __repr__

    def capture(self, ctx) -> None:
        """ブラウザの cookie からセッションの token を控える（値は出さない）。"""
        cookies = ctx.cookies(self.origin)
        self.token = next((c.get("value") for c in cookies if c.get("name") == SESSION_COOKIE), None) or None
        self.token_known = True

    def mark_failed(self, why: str = "ログインが通らなかった") -> None:
        if self.fail_mark is None:
            return
        try:
            self.fail_mark.write_text(
                f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {why}。"
                " 人が確かめてから、このファイルを消す\n", encoding="utf-8")
        except OSError:
            pass


def logout_direct(origin: str, token: str) -> None:
    """控えたセッションでログアウトし、そのセッションが取り消されたかを確かめる。"""
    hdr = {"Accept": "application/json", "Cookie": f"{SESSION_COOKIE}={token}"}
    try:
        direct("POST", origin + "/auth/logout", hdr, origins=(origin,))
    except (OSError, ValueError):
        raise LogoutUnconfirmed("ログアウトの要求が通りませんでした") from None
    try:
        st = json.loads(direct("GET", origin + "/auth/state", hdr, origins=(origin,)).decode("utf-8"))
    except (OSError, ValueError):
        raise LogoutUnconfirmed("ログアウトの後の状態を読めませんでした") from None
    if not isinstance(st, dict) or st.get("user"):
        raise LogoutUnconfirmed("ログアウトの後も、前のセッションでログインした状態のまま")


def end_session(sess: Session, ctx=None) -> None:
    """ログアウトして確かめる。どの道からも呼んでよく、済んでいれば何もしない。

    押した後の cookie をまだ読めていないときは、ログインを送った文脈（sess.ctx）からだけ読む（ほかの文脈からは
    読まない）。読めなければ「確かめられない」として扱う。cookie は、ログインを送った文脈と渡した文脈（ctx）から消す。
    ログアウトそのものは urllib で送る。
    """
    if sess.logout is not None:
        return
    if not sess.attempted:
        sess.logout = "not_logged_in"
        return
    if not sess.token_known and sess.ctx is not None:
        try:
            sess.capture(sess.ctx)
        except Exception:   # noqa: BLE001 - ブラウザが落ちている
            pass
    for c in (sess.ctx, ctx):
        if c is not None:
            try:
                c.clear_cookies()
            except Exception:   # noqa: BLE001
                pass
    if not sess.token_known:
        sess.logout = "unconfirmed: セッションの有無を読めない"
        return
    if not sess.token:
        sess.logout = "no_session"       # ログインが通らなかった（cookie が無い）
        return
    try:
        logout_direct(sess.origin, sess.token)
        sess.logout = "confirmed"
    except LogoutUnconfirmed as e:
        sess.logout = f"unconfirmed: {e}"
    except Exception as e:   # noqa: BLE001
        sess.logout = f"unconfirmed: {type(e).__name__}"
    finally:
        if sess.logout is not None:
            sess.token = None


# ------------------------------------------------------------------ ログイン

def auth_state(ctx, origin: str) -> dict:
    """門番の状態を、この組の口へ直に読む（文脈の cookie を付ける。proxy を通さず、転送に付いていかない）。

    `ctx.request` は使わない（ブラウザの中の門を通らず、転送に付いていく。画面の文脈では、手元の門が断る）。
    """
    hdr = {"Accept": "application/json"}
    try:
        jar = "; ".join(f"{c['name']}={c['value']}" for c in ctx.cookies(origin + "/auth/state")
                        if isinstance(c.get("name"), str) and isinstance(c.get("value"), str))
    except Exception:   # noqa: BLE001 - ブラウザが落ちている
        raise StepFailed("門番の状態を読めません（文脈の cookie を読めない）") from None
    if jar:
        hdr["Cookie"] = jar
    try:
        body = direct("GET", origin + "/auth/state", hdr, origins=(origin,))
    except urllib.error.HTTPError as e:
        raise StepFailed(f"門番の状態を読めません（{e.code}）") from None
    except Exception as e:   # noqa: BLE001 - 届かない・この組の口でない・口の形の誤り
        raise StepFailed(f"門番の状態を読めません（{type(e).__name__}）") from None
    try:
        st = json.loads(body.decode("utf-8"))
    except ValueError:
        raise StepFailed("門番の状態の形が読めません") from None
    if not isinstance(st, dict):
        raise StepFailed("門番の状態の形が読めません")
    return st


def login(ctx, page, origin: str, secret_path: Path, sess: Session, gate: "Gate | None" = None) -> dict:
    """ログイン画面の入力欄に入れて送る。写しを撮らず、失敗の文に値を入れない。

    押した後に通らなかったときは、理由によらず失敗の印を残す（人が確かめるまで流し直さない）。
    `/auth/login` の POST は、送る間だけ門を開ける。1 つのセッションで送るのは 1 度だけ。失敗の印があれば送らない。
    """
    if sess.attempted or sess.logout is not None:
        raise StepFailed("この流れのログインは、もう送ったか終えました。2 度目は送らずに止めます")
    if sess.fail_mark is not None and os.path.lexists(sess.fail_mark):
        raise StepFailed("前にログインが通らなかった印があります。送らずに止めます。人が確かめてください")
    st = auth_state(ctx, origin)
    lic = st.get("license") or {}
    if not isinstance(lic, dict) or not lic.get("usable") or st.get("needs_setup") or st.get("user"):
        raise StepFailed("ログインの前の状態が違います（ライセンスが使えない・初めの設定が要る・"
                         "もうログインしている）。押さずに止めます。人が確かめてください")
    secret = read_secret(secret_path)
    filled = False
    try:
        page.goto(origin + LOGIN_PATH)
        page.wait_for_selector("#go", state="visible", timeout=30000)
        if _origin(page.url) != origin or urlsplit(page.url).path != LOGIN_PATH:
            raise StepFailed("ログインの画面（ログインする組の口の）にいません。入れずに止めます")
        if page.locator("#p").get_attribute("type") != "password":
            raise StepFailed("合言葉の入力欄が伏せ字でない。入れずに止めます")
        secret.fill(page)
        filled = True
        del secret
        if page.locator("#p").get_attribute("type") != "password":
            raise StepFailed("合言葉の入力欄が伏せ字でなくなった。送らずに止めます")
        sess.ctx = ctx
        sess.attempted = True
        if gate is not None:
            gate.login_open = True
        try:
            page.click("#go")
            wait(page, "() => location.pathname !== '/auth/login'"
                       " || !document.getElementById('err').hidden", 30)
        finally:
            if gate is not None:
                gate.login_open = False
        sess.capture(ctx)
    except StepFailed:
        _after_failed_login(page, sess, filled)
        raise
    except Exception as e:   # Playwright の文（呼び出しの記録。入れた値を含みうる）を出さない
        _after_failed_login(page, sess, filled)
        raise StepFailed(f"ログインの段で止まりました（{type(e).__name__}）。試し直しません") from None
    except BaseException:   # 合図（Interrupted）など。送った後なら、どの止まり方でも印を残す
        _after_failed_login(page, sess, filled)
        raise
    try:
        if _origin(page.url) != origin:
            raise StepFailed("ログインの後の画面が、ログインした組の口の外です。試し直さずに止めます。人に知らせてください")
        path = urlsplit(page.url).path
        if path == LOGIN_PATH:
            raise StepFailed("ログインできませんでした。試し直さずに止めます。人に知らせてください")
        if path == "/auth/password":
            raise StepFailed("パスワードの変更を求められました。変えずに止めます。人に知らせてください")
        user = auth_state(ctx, origin).get("user") or {}
        if not isinstance(user, dict) or not user:
            raise StepFailed("ログインした状態になりませんでした。試し直さずに止めます")
        if user.get("must_change_password"):
            raise StepFailed("パスワードの変更を求められました。変えずに止めます。人に知らせてください")
        if user.get("role") != ROLE_ADMIN:
            raise StepFailed("ログインした利用者が管理者でない。押さずに止めます")
    except BaseException:
        _after_failed_login(page, sess, True)
        raise
    return {"role": ROLE_ADMIN}


def _after_failed_login(page, sess: Session, filled: bool) -> None:
    """ログインが通らなかった後: 送った後なら失敗の印を残し、ログインの画面に残った合言葉の欄を空にする。"""
    if sess.attempted:
        sess.mark_failed()
    if filled:
        try:
            if urlsplit(page.url).path == LOGIN_PATH:
                page.fill("#p", "", timeout=5000)
        except Exception:   # noqa: BLE001 - 空にできなくても、止まる道を変えない
            pass


# ------------------------------------------------------------------ 段

def run_step(walk: Walk, name: str, fn) -> bool:
    """段を 1 つ流し、記録に残す（割り込まれても、始めた段は記録に残る）。"""
    t0 = time.monotonic()
    entry: dict = {"step": name, "ok": False}
    walk.steps.append(entry)
    print(f"[walk] {name}: 始めます", flush=True)
    try:
        got = fn()
        if got is not None:
            if not isinstance(got, dict):
                raise StepFailed("段の返す値が辞書でない")
            entry.update({k: v for k, v in got.items() if k not in ("step", "ok", "error", "elapsed")})
        entry["ok"] = True
    except StepFailed as e:
        entry["error"] = str(e.args[0]) if e.args else "通らない"
        if len(e.args) > 1:
            entry["detail"] = e.args[1]
        if e.notice:
            entry["notice"] = e.notice
    except Exception as e:   # noqa: BLE001 - 段の失敗として残し、後片付けへ進む
        entry["error"] = f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"
    finally:
        entry["elapsed"] = round(time.monotonic() - t0, 1)
    print(f"[walk] {name}: {'通った' if entry['ok'] else '通らない: ' + entry['error']}", flush=True)
    return entry["ok"]


def close(ctx) -> None:
    try:
        ctx.clear_cookies()
        ctx.close()
    except Exception:   # noqa: BLE001 - ブラウザが落ちている
        pass


@dataclass
class Run:
    """画面の段の walk に渡す、流している 1 回の状態。"""
    args: argparse.Namespace
    group: Group
    secret_path: Path
    steps: "list[str]"
    walk: Walk
    pw_dir: Path
    sess: Session
    gate: Gate
    record: dict
    failing_held: "tuple[str, ...]"
    login_allowed: bool = True
    login_called: bool = False
    browser: Any = None
    state: dict = field(default_factory=dict)
    dialogs: list = field(default_factory=list)
    proxy: "GateProxy | None" = None

    def new_context(self):
        """ブラウザの文脈（要求は門を通し、WebSocket は断り、画面の確かめは受けない。ダウンロード・service worker と、
        門を通らずに送る口〔BLOCKED_APIS〕は止める。網の要求は、組の口へのものも、すべて手元の門〔`GateProxy`〕を通し、
        同じ決め方で照らす）。

        門に WebSocket を通せない Playwright では、作った文脈を閉じて止める（StepFailed）。
        """
        if self.proxy is None:
            try:
                self.proxy = GateProxy(self.gate)
            except OSError as e:
                raise StepFailed(f"手元の門（proxy）を作れません（{type(e).__name__}）。文脈を作らずに止めます") from None
        d = Dialogs()
        self.dialogs.append(d)
        ctx = self.browser.new_context(viewport=VIEWPORT, locale="ja-JP", accept_downloads=False,
                                       service_workers="block", proxy=self.proxy.settings())
        try:
            ws_route = getattr(ctx, "route_web_socket", None)
            if ws_route is None:
                raise StepFailed("この Playwright は門に WebSocket を通せません（route_web_socket が無い版）。"
                                 "新しい版の Playwright の venv で流してください")
            ctx.set_default_timeout(60000)
            ctx.add_init_script(NO_OTHER_CHANNELS)
            ctx.route("**/*", lambda route: self.gate(route))
            ws_route(lambda _url: True, lambda ws: self.gate.websocket(ws))
            ctx.on("requestfailed", lambda request: self.gate.failed(request))
            ctx.on("console", lambda message: self.gate.blocked(message))
            ctx.on("dialog", d)
        except BaseException:
            close(ctx)
            raise
        return ctx

    def release(self) -> None:
        """手元の門を止める（ブラウザを閉じた後に呼ぶ。止めた後に断った送りは、もう来ない）。"""
        if self.proxy is not None:
            self.proxy.close()

    def troubled(self) -> bool:
        """画面の確かめを断った・通らない扱いの要求を止めた。"""
        return any(d.refused for d in self.dialogs) or bool(self.failing())

    def failing(self) -> list:
        """通らない扱いの止めた要求。手元の門が断った物（`via: proxy`）は、どの理由でも通らない扱いにする。"""
        return [h for h in self.gate.held
                if h.get("why") in self.failing_held or h.get("via") == PROXY_VIA
                or h.get("why") in ("verdict-error", "login-closed", "websocket", "outside", "blocked-api")]

    def step(self, name: str, fn) -> bool:
        ok = run_step(self.walk, name, fn)
        return ok and not self.troubled()

    def login(self, ctx, page) -> dict:
        """ログインする。1 つの流れで 1 度だけ（2 度目は送らずに止める）。画面の段の needs_login が偽で始めた流れでは、
        送らずに止める。"""
        if not self.login_allowed:
            raise StepFailed("この流れはログインしない形で始めました（画面の段の needs_login が偽）。送らずに止めます")
        if self.login_called:
            raise StepFailed("この流れのログインは 1 度だけです。2 度目は送らずに止めます")
        self.login_called = True
        return login(ctx, page, self.group.login, self.secret_path, self.sess, self.gate)

    def close(self, ctx, *, logout: bool = False) -> None:
        """文脈を閉じる。logout ならその前にログアウトして確かめる（ブラウザに頼らない）。ログインを送った文脈なら、
        閉じる前にセッションの有無を読む（閉じた後は読めない）。"""
        if ctx is self.sess.ctx and not self.sess.token_known:
            try:
                self.sess.capture(ctx)
            except Exception:   # noqa: BLE001 - 読めなければ「確かめられない」のまま
                pass
        if logout:
            end_session(self.sess, ctx)
        close(ctx)

    def direct(self, method: str, url: str, headers: "dict[str, str] | None" = None) -> bytes:
        return direct(method, url, headers or {"Accept": "application/json"}, origins=self.group.origins.values())


@dataclass(frozen=True)
class CaseTool:
    """画面の段のファイルの `case_tool(sw)` が返す、案件ごとの決まり。

    - description: `--help` の説明
    - steps: 段の名前の並び（`--steps` で名指しできる。`login` は道具の名前なので使えない）
    - find_group(work_root) -> Group: 起動の記録から組を決める（`read_run_record` で共通の照らしを流し、案件の照らしを足す）。
      起動の土台の組は、`read_run_record` に設定の置き場所（`config_root`）を渡し、組の `record` と `config_root` に
      読んだ記録の道と同じ設定の置き場所を入れる（`RunRecord.path`・`RunRecord.config_root`）。道具が照らし直し、写し
      取って固めた組を、ほかの hook と `run.group` に渡す
    - walk(run: Run): 画面を押す（`run.new_context`・`run.login`・`run.step`・`run.close` を使う。`run.login` は
      1 つの流れで 1 度だけ。ログインの前に `run.close(ctx, logout=True)` を呼ぶと、その流れのセッションを終えた
      扱いになり、その後の `run.login` は送らずに止まる。ログアウトつきで閉じるのは、ログインの後にする）
    - not_in_all: `all` に入れない段（名指しのときだけ流す）
    - add_arguments(parser): 案件の引数を足す（`--case-steps`・`--work-root`・`--secret`・`--steps`・`--playwright-dir` は道具の物）
    - check_args(args): 案件の引数を照らす（外れたら Stop）
    - needs_login(steps) -> bool: その段の並びでログインするか（既定はいつもする）。偽で始めた流れでは `run.login` が
      送らずに止まる。合言葉のファイルの照らしと、失敗の印を残す道は、どちらでも効く
    - preflight(args, work_root, group, steps): 始める前の案件の照らし（外れたら Stop）
    - verdict: ブラウザの要求の決め方（`origin_verdict` と同じ形。組の口でない要求は、どの決め方でも止める）。ブラウザの
      中の門と手元の門の両方から呼ばれる（手元の門からは別の thread で。同じ要求で 2 度呼ばれうる）ので、引数だけで
      決める関数にする（Playwright の API を呼ばない）。手元の門が止めた要求は、failing_held に依らず通らない扱いになる
    - failing_held: 止めた要求のうち、通らない扱いにする理由の種類
    - watched(work_root, group) -> {名前: (根, 根の下で見ない名前)}: 流す前と後に形を照らす置き場（既定は照らさない）
    - record_fields(args) -> dict: 記録に足す値（合言葉の値は入れない）
    - finish(run) -> list[str]: 終わりと、落ちたとき・止められたときの後片付け（ブラウザに頼らない。`run.direct` を使う）。
      返した文は人に知らせ、1 つでもあれば通らない扱いにする
    """
    description: str
    steps: "tuple[str, ...]"
    find_group: Callable[[Path], Group]
    walk: Callable[[Run], None]
    not_in_all: "tuple[str, ...]" = ()
    add_arguments: "Optional[Callable[[argparse.ArgumentParser], None]]" = None
    check_args: "Optional[Callable[[argparse.Namespace], None]]" = None
    needs_login: Callable[["list[str]"], bool] = lambda steps: True
    preflight: "Optional[Callable[[argparse.Namespace, Path, Group, list], None]]" = None
    verdict: "Optional[Callable[[str, str, tuple, bool], Optional[str]]]" = None
    failing_held: "tuple[str, ...]" = ("write",)
    watched: "Optional[Callable[[Path, Group], dict]]" = None
    record_fields: "Optional[Callable[[argparse.Namespace], dict]]" = None
    finish: "Optional[Callable[[Run], list]]" = None


# ------------------------------------------------------------------ 画面の段のファイル

def _repo_root(start: Path) -> "Path | None":
    """start を含む Git の作業ツリーの根（`.git` のある所）。"""
    for p in (start, *start.parents):
        if os.path.lexists(p / ".git"):
            return p
    return None


@dataclass(frozen=True)
class Lookup:
    """書き手の照らし（`writable_by_others`）が読む口: 開いた物の stat・群の名簿・利用者の一覧・拡張属性（試験が差し替える）。"""
    fstat: Callable = os.fstat
    getgrgid: Callable = grp.getgrgid
    getpwnam: Callable = pwd.getpwnam
    getpwuid: Callable = pwd.getpwuid
    getpwall: Callable = pwd.getpwall
    getxattr: "Optional[Callable]" = getattr(os, "getxattr", None)
    listxattr: "Optional[Callable]" = getattr(os, "listxattr", None)


#: POSIX の ACL の拡張属性（Linux の形: 頭の 4 バイトが版〔2〕、その後に 8 バイトの項目〔種類・権限・番号〕が並ぶ）
ACL_ACCESS = "system.posix_acl_access"
ACL_DEFAULT = "system.posix_acl_default"
_ACL_VERSION = 2
_ACL_USER_OBJ, _ACL_USER, _ACL_GROUP_OBJ, _ACL_GROUP, _ACL_MASK, _ACL_OTHER = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
_ACL_WRITE = 0x02


def _group_only_self(gid: int, look: Lookup) -> bool:
    """群が本人の主の群で、本人のほかの利用者がいないか（名簿と利用者の一覧の両方で見る。読めないときは、いる扱い）。"""
    me = os.geteuid()
    try:
        if look.getpwuid(me).pw_gid != gid:
            return False
        if any(look.getpwnam(name).pw_uid != me for name in look.getgrgid(gid).gr_mem):
            return False
        return not any(p.pw_gid == gid and p.pw_uid != me for p in look.getpwall())
    except (KeyError, OSError):
        return False


def _acl_lets_others_write(data: bytes, gid: int, look: Lookup) -> bool:
    """ACL の中身が、本人のほかの人に書き込みを許すか（読めない形・知らない項目は許す扱い。上限〔mask〕は見ない）。"""
    if len(data) < 12 or (len(data) - 4) % 8 or struct.unpack_from("<I", data)[0] != _ACL_VERSION:
        return True
    me = os.geteuid()
    for off in range(4, len(data), 8):
        tag, perm, qid = struct.unpack_from("<HHI", data, off)
        if tag not in (_ACL_USER_OBJ, _ACL_USER, _ACL_GROUP_OBJ, _ACL_GROUP, _ACL_MASK, _ACL_OTHER):
            return True
        if tag in (_ACL_USER_OBJ, _ACL_MASK) or not perm & _ACL_WRITE:   # 持ち主（本人）と上限
            continue
        if tag == _ACL_USER and qid == me:
            continue
        if tag in (_ACL_GROUP_OBJ, _ACL_GROUP) and _group_only_self(gid if tag == _ACL_GROUP_OBJ else qid, look):
            continue
        return True
    return False


def writable_by_others(fd: int, look: "Lookup | None" = None, *, upper: bool = False) -> "str | None":
    """開いた物（fd。ファイルか dir）に、本人のほかの人が書き込める形があれば、その理由を返す。

    無ければ None。読めないとき・扱いが分からないときは、書き込める扱いにする。道で読み直さず、開いた物の上で照らす。
    upper は上の置き場（段のファイルの置き場より上の dir）の照らし: 持ち主は本人か root でよく、sticky の dir（中の物の
    名前を替えられるのは、その物の持ち主と dir の持ち主と root だけ）は、書き込める人を見ない（中の次の dir の持ち主は、
    その dir の照らしで見る）。
    """
    look = look or Lookup()
    try:
        st = look.fstat(fd)
    except OSError:
        return "持ち主と権限を読めない"
    if st.st_uid != os.geteuid() and not (upper and st.st_uid == 0):
        return "持ち主が本人か root でない" if upper else "持ち主が本人でない"
    if upper and stat.S_ISDIR(st.st_mode) and st.st_mode & stat.S_ISVTX:
        return None
    if st.st_mode & stat.S_IWOTH:
        return "ほかの人（others）が書ける"
    if st.st_mode & stat.S_IWGRP and not _group_only_self(st.st_gid, look):
        return "本人のほかの利用者がいる群か、本人の主でない群が書ける"
    if look.getxattr is None or look.listxattr is None:
        return "ACL を読めない"
    is_dir = stat.S_ISDIR(st.st_mode)
    try:
        listed = look.listxattr(fd)
    except OSError:
        return "ACL を読めない"
    if any(n.startswith("system.") and n not in (ACL_ACCESS, ACL_DEFAULT) for n in listed):
        return "扱いの分からない ACL がある"
    for name in (ACL_ACCESS, ACL_DEFAULT) if is_dir else (ACL_ACCESS,):
        try:
            data = look.getxattr(fd, name)
        except OSError as e:
            if e.errno == errno.ENODATA:
                continue
            return "ACL を読めない"
        if _acl_lets_others_write(bytes(data), st.st_gid, look):
            return "ACL が本人のほかの人に書き込みを許す"
    return None


#: 道を解くときに辿るリンクの数の上限（Linux の上限と同じ）
MAX_LINKS = 40


def _open_chain(where: str) -> "tuple[list[tuple[int, str]], tuple[int, str]]":
    """dir の道 where を、根から 1 つずつ、前に開いた dir の fd を基点にリンクを辿らずに開く。

    途中のリンクは、置いた dir の fd の上で中身を読み、その先を同じ形で開く（sticky の dir の中のリンクと、上限を超える
    リンクは辿らずに止める）。通った dir を全部（`..` で戻った物・リンクを置いた dir も）(fd, 解いた道) で開いた順に返し、
    where の本物を別に返す。照らしは呼ぶ側が、返した全部の fd の上で行う（どれも本人のほかの人が名前を替えられなければ、
    照らした後に道の途中が入れ替わることも無い）。開けないときは OSError（開いた fd は閉じる）。
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
    opened: "list[tuple[int, str]]" = []
    try:
        opened.append((os.open("/", flags), "/"))
        chain = [opened[0]]
        todo = [p for p in where.split("/") if p]
        links = 0
        while todo:
            name = todo.pop(0)
            if name == ".":
                continue
            if name == "..":
                if len(chain) > 1:
                    chain.pop()
                continue
            dfd, dpath = chain[-1]
            try:
                fd = os.open(name, flags | os.O_NOFOLLOW, dir_fd=dfd)
            except OSError as e:
                if e.errno not in (errno.ELOOP, errno.ENOTDIR):
                    raise
                if not stat.S_ISLNK(os.stat(name, dir_fd=dfd, follow_symlinks=False).st_mode):
                    raise
                links += 1
                if links > MAX_LINKS or os.fstat(dfd).st_mode & stat.S_ISVTX:
                    raise Stop(f"道の途中のリンクを辿りません（sticky の dir の中のリンクか、{MAX_LINKS} を超えるリンク）: "
                               f"{os.path.join(dpath, name)}。リンクを解いた道で渡してください") from None
                target = os.readlink(name, dir_fd=dfd)
                if target.startswith("/"):
                    del chain[1:]
                todo[:0] = [p for p in target.split("/") if p]
                continue
            opened.append((fd, os.path.join(dpath, name)))
            chain.append(opened[-1])
        return opened, chain[-1]
    except BaseException:
        for fd, _ in opened:
            os.close(fd)
        raise


def _read_checked(path: Path, look: "Lookup | None", what: str = "画面の段のファイル") -> bytes:
    """置き場（親の dir。道の先の本物）とそれより上の置き場（根からの dir。`_open_chain`）とファイルを開き、開いた物の
    上で書き手を照らしてから、同じ fd から中身を読む（照らした中身をそのまま流すため。道で読み直さず、ほかの形の中身も
    読まない）。照らす順は、置き場・ファイル・上の置き場（近い物から）。what は止める文の名前。"""
    try:
        opened, (dfd, _real) = _open_chain(str(path.parent))
    except OSError:
        raise Stop(f"{what}の置き場を読めません: {path.parent}") from None
    try:
        why = writable_by_others(dfd, look)
        if why:
            raise Stop(f"{what}の置き場（親の dir）が本人の物でないか、本人のほかの人が書き込める（{why}）: {path.parent}")
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=dfd)
        except OSError:
            raise Stop(f"{what}を開けません（リンクを含む）: {path}") from None
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise Stop(f"{what}が普通の .py のファイルでない（リンクを含む）: {path}")
            why = writable_by_others(fd, look)
            if why:
                raise Stop(f"{what}が本人の物でないか、本人のほかの人が書き込める（{why}）: {path}")
            for ufd, upath in reversed(opened):
                if ufd == dfd:
                    continue
                why = writable_by_others(ufd, look, upper=True)
                if why:
                    raise Stop(f"{what}の上の置き場が、本人か root の物でないか、本人のほかの人が書き込める（{why}）: "
                               f"{upath}。上の dir がどれも本人か root の物で、本人のほかの人が書き込めない（名前を替え"
                               "られない）所に置いてください")
            chunks = []
            while True:
                chunk = os.read(fd, 1 << 16)
                if not chunk:
                    return b"".join(chunks)
                chunks.append(chunk)
        except OSError:
            raise Stop(f"{what}を読めません: {path}") from None
        finally:
            os.close(fd)
    finally:
        for ofd, _ in opened:
            os.close(ofd)


class ImportRefused(Stop, ImportError):
    """画面の段のファイルの読み込み（import）を止めた（`CaseImports`）。"""


class _CheckedLoader:
    """`CaseImports` が渡す読み手: 照らしてから、照らした中身を流す（バイトコードは読まない）。"""

    def __init__(self, imports: "CaseImports", origin: str):
        self.imports = imports
        self.origin = origin

    def create_module(self, spec):
        return None

    def exec_module(self, module) -> None:
        path = Path(self.origin)
        try:
            source = _read_checked(path, self.imports.look, "画面の段のファイルが読み込むファイル")
        except Stop as e:
            raise self.imports.refuse(f"{e}。読み込むファイルも、画面の段のファイルと同じく本人だけが書ける形に置くか、"
                                      "画面の段のファイルにまとめてください") from None
        exec(compile(source, str(path), "exec", dont_inherit=True), module.__dict__)   # noqa: S102 - 照らした中身


#: この道具を読み込んだときの読み込みの道（画面の段のファイルが足す前の物。`CaseImports` が信じる置き場）
START_PATH = tuple(os.path.normpath(p) for p in sys.path if isinstance(p, str) and os.path.isabs(p))


class CaseImports:
    """画面の段のファイルの読み込み（import）の道を絞る。`load_case` が `sys.meta_path` の先頭に置き、流れの間ずっと効く。

    この道具を読み込んだときの読み込みの道（`START_PATH`。`-I` で流すので、Python と venv の置き場）の下の物は、
    ふだんの読み手に任せる（前提: その置き場は本人と root だけが書ける）。その外の物（画面の段のファイルが読み込みの
    道に足した置き場の物）は、`.py` のファイルと `__init__.py` のある置き場だけを、画面の段のファイルと同じ照らし
    （`_read_checked`）をしてから、照らした中身で流す（バイトコードは読まない）。ほかの形（バイトコードだけ・拡張の
    モジュール・zip・`__init__.py` の無い置き場）は止める。止めた読み込みは refused に残し、始める前なら止め、流れの
    間なら通らない扱いにする。
    """

    #: 今効いている物（`install` が置く。流れの終わりに refused を読む）
    current: "CaseImports | None" = None

    def __init__(self, roots, look: "Lookup | None" = None):
        self.roots = tuple(roots)
        self.look = look
        self.refused: "list[str]" = []

    @classmethod
    def install(cls, look: "Lookup | None" = None) -> "CaseImports":
        sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, cls)]
        imports = cls(START_PATH, look)
        sys.meta_path.insert(0, imports)
        cls.current = imports
        return imports

    def trusted(self, place) -> bool:
        """place が信じる置き場（roots。`install` では `START_PATH`）の下か（字の上で見る。`..` は先に畳む）。"""
        p = os.path.normpath(os.fspath(place))
        return os.path.isabs(p) and any(p == r or p.startswith(r.rstrip("/") + "/") for r in self.roots)

    def refuse(self, msg: str) -> ImportRefused:
        self.refused.append(msg)
        return ImportRefused(msg)

    def find_spec(self, fullname, path=None, target=None):
        spec = None
        for finder in list(sys.meta_path):
            find = getattr(finder, "find_spec", None)
            if isinstance(finder, CaseImports) or find is None:
                continue
            spec = find(fullname, path, target)
            if spec is not None:
                break
        if spec is None or spec.loader in (importlib.machinery.BuiltinImporter, importlib.machinery.FrozenImporter):
            return spec
        origin = spec.origin if spec.has_location and isinstance(spec.origin, str) else None
        places = ([origin] if origin else []) + list(spec.submodule_search_locations or [])
        if places and all(self.trusted(p) for p in places):
            return spec
        package = spec.submodule_search_locations is not None
        if (origin and type(spec.loader) is importlib.machinery.SourceFileLoader and origin.endswith(".py")
                and (not package or os.path.basename(origin) == "__init__.py")):
            checked = importlib.machinery.ModuleSpec(fullname, _CheckedLoader(self, origin), origin=origin,
                                                     is_package=package)
            if package:
                checked.submodule_search_locations = [os.path.dirname(origin)]
            checked.has_location = True
            return checked
        raise self.refuse(f"画面の段のファイルが、照らせない形の物を読み込もうとしました（{fullname}: {origin or places}）。"
                          "読み込みの道の外から読み込めるのは、.py のファイルと __init__.py のある置き場だけです。"
                          ".py のファイルにするか、画面の段のファイルにまとめてください")


def load_case(path_text: str, *, look: "Lookup | None" = None) -> "tuple[CaseTool, Path, Path, str]":
    """画面の段のファイルを読み、(CaseTool, 顧客 Repository の根, 案件のフォルダ, 根からの道) を返す。

    画面の段のファイルとその置き場（親の dir）と上の置き場に本人のほかの人が書き込める形が無いことを、開いた物の上で
    確かめてから、照らした中身をそのまま流す（`_read_checked`・`writable_by_others`。look は試験が差し替える）。
    流す前に、読み込み（import）の道を絞る（`CaseImports`）。読み込みを止めたら、段のファイルがその誤りを受け止めても止める。
    """
    path = Path(path_text)
    if not path.is_absolute():
        raise Stop(f"--case-steps は絶対の道で渡してください: {path_text}")
    try:
        st = os.lstat(path)
    except OSError:
        raise Stop(f"画面の段のファイルがありません: {path}") from None
    if not stat.S_ISREG(st.st_mode) or path.suffix != ".py":
        raise Stop(f"画面の段のファイルが普通の .py のファイルでない（リンクを含む）: {path}")
    repo = _repo_root(path.parent.resolve())
    if repo is None:
        raise Stop(f"画面の段のファイルが Git の作業ツリーの中にありません: {path}")
    if repo.resolve() == Path(__file__).resolve().parents[2]:
        raise Stop("画面の段のファイルは顧客 Repository の物を渡してください（この Repository の物は流さない）")
    source = _read_checked(path, look)
    imports = CaseImports.install(look)
    mod = ModuleType("mirumeai_case_screen_steps")
    mod.__file__ = str(path)
    try:
        exec(compile(source, str(path), "exec", dont_inherit=True), mod.__dict__)   # noqa: S102 - 照らした中身
        maker = getattr(mod, "case_tool", None)
        if not callable(maker):
            raise Stop(f"画面の段のファイルに case_tool(sw) がありません: {path}")
        tool = maker(sys.modules[__name__])
    except Exception as e:   # noqa: BLE001 - 案件のファイルの誤り
        if imports.refused:                   # 止めた読み込みを先に知らせる
            raise Stop(imports.refused[0]) from None
        if isinstance(e, Stop):
            raise
        raise Stop(f"画面の段のファイルを読めません（{type(e).__name__}）: {path}") from None
    if imports.refused:                       # 段のファイルが読み込みの誤りを受け止めて続けた
        raise Stop(imports.refused[0])
    if not isinstance(tool, CaseTool):
        raise Stop(f"画面の段のファイルの case_tool(sw) が CaseTool を返しません: {path}")
    bad = [s for s in tool.steps if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", s) or s in ("login", "all")]
    if not tool.steps or bad or len(set(tool.steps)) != len(tool.steps):
        raise Stop(f"画面の段の名前が読めません（英小文字・数字・- だけ、login と all は使えない）: {','.join(bad) or '空'}")
    return tool, repo, repo.parent, path.resolve().relative_to(repo.resolve()).as_posix()


# ------------------------------------------------------------------ 流れ

def _git_commit(where: Path) -> "str | None":
    try:
        out = subprocess.run(["git", "-C", str(where), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10, check=True,
                             env={k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ})
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def abs_path(text_: str, what: str) -> Path:
    p = Path(text_)
    if not p.is_absolute():
        raise Stop(f"{what} は絶対の道で渡してください: {text_}")
    return p


def inside(path: Path, case: Path, what: str) -> None:
    try:
        path.resolve().relative_to(case.resolve())
    except ValueError:
        raise Stop(f"{what} が案件のフォルダ（{case}）の中にありません: {path}") from None


#: 合図の扱い。最初の 1 度だけ例外にし、後片付けの間とその後に来た合図は記録だけにする
SIGNALS: dict = {"raise": True, "seen": []}
HANDLED = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


def _on_signal(signum, _frame):
    name = signal.Signals(signum).name
    SIGNALS["seen"].append(name)
    if SIGNALS["raise"]:
        SIGNALS["raise"] = False
        raise Interrupted(name)


@contextmanager
def chromium(pw_dir: Path):
    """Playwright の Chromium を起こす（合図でブラウザを閉じさせない。後片付けは道具が順に行う）。"""
    from playwright.sync_api import sync_playwright   # 環境を入れ替えた後に読む

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=list(CHROMIUM_ARGS), env=browser_env(dict(os.environ), pw_dir),
                                    handle_sigint=False, handle_sigterm=False, handle_sighup=False)
        try:
            yield browser
        finally:
            try:
                browser.close()
            except Exception:   # noqa: BLE001
                pass


CASE_STEPS_HELP = "顧客 Repository の画面の段のファイル（絶対の道。案件のフォルダはその Repository の 1 つ上）"
#: 組の口の形（read_run_record が作る形。道具が照らし直す）
GROUP_ORIGIN = re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})")


def _parser(tool: "CaseTool | None") -> argparse.ArgumentParser:
    """引数の読み手。tool が None なら、画面の段の無い形（--help と引数の誤りを出すため）。"""
    ap = argparse.ArgumentParser(
        description=tool.description if tool is not None else "開発の機体で、案件の組の画面を確かめる共通の道具",
        epilog=None if tool is not None else "画面の段の説明と引数は、--case-steps を渡して --help で出す")
    ap.add_argument("--case-steps", required=True, help=CASE_STEPS_HELP)
    ap.add_argument("--work-root", required=True, help="作業ルート（起動の記録がある所。案件のフォルダの中の絶対の道）")
    ap.add_argument("--secret", required=True, help="合言葉のファイル（案件のフォルダの中の絶対の道。値は渡さない）")
    ap.add_argument("--steps", default="all",
                    help="all か段の組み合わせ（カンマ区切り）" if tool is None else
                    f"all（{','.join(tool.not_in_all) or 'すべて'}{'を除く' if tool.not_in_all else ''}）か "
                    f"{','.join(tool.steps)} の組み合わせ")
    ap.add_argument("--playwright-dir", default=str(Path(sys.prefix).resolve().parent),
                    help="Playwright の置き場（既定はこの Python の venv の 1 つ上）")
    if tool is not None and tool.add_arguments is not None:
        _hook("add_arguments", tool.add_arguments, ap)
    return ap


def _hook(name: str, fn, *args):
    """画面の段の hook を流す。Stop はそのまま、ほかの例外は始める前の止め（Stop）にする（文に値を入れない）。"""
    try:
        return fn(*args)
    except Stop:
        raise
    except Exception as e:   # noqa: BLE001 - 画面の段の誤り
        raise Stop(f"画面の段の {name} で止まりました（{type(e).__name__}）") from None


#: 起動の記録の pids の役の名前の形（PID の印のファイルの名前に使う）
ROLE_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")


def check_group(work_root: Path, group: "Group", *, case: Path, _alive=run_marked, _check=check_record) -> "Group":
    """画面の段が決めた組を、道具自身が照らし直し、照らした組を写し取って固めた物を返す。

    画面の段の find_group の誤りで、外の口や別の組へ行かないように照らす: 口がどれも `http://127.0.0.1:<番号>` の形・
    ログインする口が組の口・設定の置き場所（あれば）が案件のフォルダ（case）の中・起動の記録が今の記録（起動の土台の
    組は `<config_root の親>/.state/serve/runs/<state/run_id>.json` で、serve の置き場も案件のフォルダの中。前の起動の
    命令の組は `<作業ルート>/app_run/runs/<app_run/state/run_id>.json`。どちらの形かは画面の段が決めた記録の道で
    分け、どちらでもなければ止める）・記録の中身（`check_record`。「起動した」で終わっていない開発の機体の組で、作業
    ルートが同じなど）・記録のどの役の処理も PID の印（同じ置き場の `state/<役>.pid`）と合い、組の印を持つ・待ち受けが
    この機械の口・口の番号が記録の待ち受けの番号に入る。
    返す組の origins と info は変えられない形（照らした後に画面の段の hook が変えても、門・直の要求・記録は変わらない）。
    _alive は組の印の照らし、_check は記録の中身の照らし（定義の時に決まる。画面の段が module の関数を差し替えても
    変わらない）。
    """
    if not isinstance(group, Group) or not isinstance(group.origins, dict) or not group.origins \
            or not isinstance(group.info, dict) or not isinstance(group.run_id, str) \
            or not isinstance(group.login, str) or not isinstance(group.record, Path) \
            or not (group.config_root is None
                    or (isinstance(group.config_root, Path) and group.config_root.is_absolute())):
        raise Stop("画面の段の find_group が組（Group。record と config_root は Path〔config_root は絶対の道〕、"
                   "origins と info は dict）を返しません")
    origins = dict(group.origins)
    ports = []
    for name, origin in origins.items():
        m = GROUP_ORIGIN.fullmatch(origin) if isinstance(origin, str) else None
        if m is None or not 0 < int(m.group(1)) < 65536:
            raise Stop(f"組の口 {name} が、この機械の http の口（http://127.0.0.1:<番号>）でない")
        ports.append(int(m.group(1)))
    if len(set(ports)) != len(ports):
        raise Stop("組の口が重なっています")
    if group.login not in origins.values():
        raise Stop("ログインする口が、組の口でない")
    if group.config_root is not None:         # 記録を読む前に照らす（起動の土台の組は、ここから serve の置き場を決める）
        inside(group.config_root, case, "起動の記録の設定の置き場所")
    if group.record.parent == work_root / "app_run" / "runs":
        run, config_root = work_root / "app_run", None
    elif group.config_root is not None and group.record.parent == serve_home(group.config_root) / "runs":
        run, config_root = serve_home(group.config_root), group.config_root
        inside(run, case, "起動の土台の serve の置き場")
    else:
        raise Stop("画面の段が決めた起動の記録が、今の起動の記録でない（作業ルートの前の起動の命令の記録〔app_run/runs/〕"
                   "でも、設定の置き場所の起動の土台の記録〔設定の置き場所の親の .state/serve/runs/〕でもない。起動の土台の"
                   "組は、画面の段が組の config_root に設定の置き場所を入れる）")
    try:
        run_id = (run / "state" / "run_id").read_text(encoding="utf-8").strip()
    except OSError:
        raise Stop(f"組が動いていません（{run}/state/run_id が無い）") from None
    if not RUN_ID.fullmatch(run_id) or group.run_id != run_id:
        raise Stop("画面の段が決めた組が、今の起動の記録の組でない")
    record = run / "runs" / f"{run_id}.json"
    if group.record != record:
        raise Stop("画面の段が決めた起動の記録が、今の起動の記録でない")
    try:
        rec = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise Stop(f"起動の記録を読めません: {record}") from None
    _check(rec, record, run_id, work_root, config_root)
    pids = rec.get("pids")
    if not isinstance(pids, dict) or not pids:
        raise Stop(f"起動の記録に組の処理（pids）がありません: {record}")
    for name, pid in pids.items():
        if not isinstance(name, str) or not ROLE_NAME.fullmatch(name):
            raise Stop("起動の記録の pids の役の名前が読めません")
        try:
            have = int((run / "state" / f"{name}.pid").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            raise Stop(f"組の {name} の PID の印が読めません（{run}/state/{name}.pid）") from None
        if not _int(pid) or pid != have or not _alive(pid, run_id):
            raise Stop(f"組の {name} が動いていません（起動の記録の PID と合わない・止まっている・組の印が無い）")
    listen = rec.get("listen") if isinstance(rec.get("listen"), dict) else {}
    if LOCAL_HOSTS.get(str(listen.get("host") or "")) is None:
        raise Stop("組の待ち受けがこの機械の口でない（127.0.0.1・localhost・0.0.0.0 だけを開く）")
    listened = {v for k, v in listen.items() if k != "host" and _int(v)}
    if not set(ports) <= listened:
        raise Stop("組の口の番号が、起動の記録の待ち受けの番号に無い")
    return Group(run_id, record, MappingProxyType(origins), group.login, group.config_root,
                 MappingProxyType(dict(group.info)))


def _plain(v, depth: int = 0):
    """記録に書ける形にする（辞書の鍵を文字にし、深すぎる所は切る。値は json.dumps の default=str に任せる）。"""
    if depth > 40:
        return "…"
    if isinstance(v, Mapping):
        return {str(k): _plain(x, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x, depth + 1) for x in v]
    return v


def main(argv: "list[str] | None" = None, *, launch=None) -> int:
    """道具の入口。launch は (Playwright の置き場) からブラウザを渡す context manager（試験が差し替える）。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    first = argparse.ArgumentParser(add_help=False)
    first.add_argument("--case-steps", default=None)
    known, _ = first.parse_known_args(argv)
    if known.case_steps is None:
        _parser(None).parse_args(argv)        # --help か、引数の誤りを出して終わる
        return 2
    try:
        tool, repo, case, steps_rel = load_case(known.case_steps)
        ap = _parser(tool)
    except Stop as e:
        print(f"[walk] 止めます: {e}", file=sys.stderr)
        return 2
    args = ap.parse_args(argv)

    try:
        work_root = abs_path(args.work_root, "--work-root")
        secret_path = abs_path(args.secret, "--secret")
        pw_dir = abs_path(args.playwright_dir, "--playwright-dir")
        cache = case / ".cache"
        steps = parse_steps(args.steps, tool.steps, tool.not_in_all)
        if tool.check_args is not None:
            _hook("check_args", tool.check_args, args)
        if not case.is_dir():
            raise Stop(f"案件のフォルダがありません: {case}")
        inside(work_root, case, "作業ルート")
        inside(secret_path, case, "合言葉のファイル")
        if not (pw_dir / "browsers").is_dir() or not (pw_dir / "fonts.conf").is_file():
            raise Stop(f"Playwright の置き場が違います（browsers・fonts.conf が無い）: {pw_dir}")
        if not cache.is_dir() or cache.is_symlink():
            raise Stop(f"捨ててよい物の置き場がありません（リンクを含む）: {cache}")
        fail_mark = cache / "screen-walk" / LOGIN_FAILED
        group = check_group(work_root, _hook("find_group", tool.find_group, work_root), case=case)   # 以後は照らした写し
        if tool.preflight is not None:
            _hook("preflight", tool.preflight, args, work_root, group, steps)
        needs_login = bool(_hook("needs_login", tool.needs_login, steps))
        read_secret(secret_path)              # どの流れでも、置き場と権限を確かめる（値は捨てる）
        if needs_login and os.path.lexists(fail_mark):
            raise Stop(f"前にログインが通りませんでした（{fail_mark}）。人が確かめて、この印を消すまで流しません")
        places = _hook("watched", tool.watched, work_root, group) if tool.watched is not None else {}
        extra = _hook("record_fields", tool.record_fields, args) if tool.record_fields is not None else {}
        if not isinstance(places, dict) or not isinstance(extra, dict):
            raise Stop("画面の段の watched か record_fields が辞書を返しません")
        if CaseImports.current is not None and CaseImports.current.refused:   # hook が読み込みの誤りを受け止めて続けた
            raise Stop(CaseImports.current.refused[0])
        try:
            before = snapshot(places)
        except Exception as e:   # noqa: BLE001 - 画面の段の置き場の形の誤り
            raise Stop(f"照らす置き場の形を読めません（{type(e).__name__}）。前と後の照らしができないので始めません") from None
    except Stop as e:
        print(f"[walk] 止めます: {e}", file=sys.stderr)
        return 2

    mask = os.umask(0o077)                    # 写し・記録・一時の置き場を本人だけのものにする
    start_env = dict(os.environ)
    old_handlers = {sig: signal.getsignal(sig) for sig in HANDLED}
    SIGNALS["raise"], SIGNALS["seen"] = True, []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        out = private_dir(work_root / "app_run" / "screen_walk" / f"{stamp}-{os.getpid()}")
        tmp = Path(tempfile.mkdtemp(prefix="tmp-", dir=private_dir(cache / "screen-walk")))
    except (Stop, OSError) as e:
        os.umask(mask)
        print(f"[walk] 止めます: 記録か一時の置き場を作れません（{e if isinstance(e, Stop) else type(e).__name__}）",
              file=sys.stderr)
        return 2
    origins = tuple(group.origins.values())
    sess = Session(group.login, fail_mark)   # 失敗の印の道は、どの流れでも渡す
    record: dict = {"schema_version": RECORD_SCHEMA, "tool": TOOL_NAME, "tool_commit": _git_commit(Path(__file__).resolve().parent),
                    "steps_file": steps_rel, "customer_repository_commit": _git_commit(repo),
                    "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "run_id": group.run_id, "run_record": str(group.record), "origins": list(origins),
                    "group": dict(group.info), "steps_wanted": steps, "held": [], "refused_dialogs": []}
    record.update({k: v for k, v in extra.items() if k not in record})
    gate = Gate(origins, record["held"], tool.verdict)
    walk = Walk(out)
    run = Run(args, group, secret_path, steps, walk, pw_dir, sess, gate, record, tool.failing_held,
              login_allowed=needs_login)
    launch = launch or chromium
    print(f"[walk] 組 {group.run_id}（{'・'.join(origins)}）。写しと記録: {out}", flush=True)
    failed = False
    finish_msgs: list = []
    record_error = None
    failing: list = []
    unchanged, changes = True, {}
    try:
        os.environ.clear()
        os.environ.update(clean_environ(start_env, pw_dir / "browsers", tmp))
        for sig in HANDLED:
            signal.signal(sig, _on_signal)
        with launch(pw_dir) as browser:
            run.browser = browser
            record["browser"] = getattr(browser, "version", None)
            tool.walk(run)
    except (Interrupted, KeyboardInterrupt) as e:
        record["interrupted"] = str(e) or type(e).__name__
        failed = True
    except Exception as e:   # noqa: BLE001
        record["crashed"] = type(e).__name__
        failed = True
    finally:
        SIGNALS["raise"] = False              # ここからの合図は記録だけにする（後片付けを通す）
        end_session(sess)                     # まだ済んでいなければ、控えた token でログアウトして確かめる
        if sess.attempted and sess.logout != "confirmed" and sess.fail_mark is not None \
                and not os.path.lexists(sess.fail_mark):
            sess.mark_failed("ログインを送った後、ログアウトを確かめて終われなかった")
        if tool.finish is not None:
            try:
                finish_msgs = [str(m) for m in (tool.finish(run) or [])]
            except Exception as e:   # noqa: BLE001
                finish_msgs = [f"後片付けで止まりました（{type(e).__name__}）"]
        run.release()                         # ブラウザを閉じた後に、手元の門を止める
        shutil.rmtree(tmp, ignore_errors=True)
        os.environ.clear()
        os.environ.update(start_env)
        for sig, h in old_handlers.items():
            signal.signal(sig, h)
        os.umask(mask)
        code = 1
        record["finish"] = finish_msgs
        record["logout"] = sess.logout
        record["signals"] = SIGNALS["seen"]
        record["steps"] = walk.steps
        record["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            try:
                after = snapshot(places)
                changes = {name: tree_changes(before[name], after[name]) for name in before}
                changes = {name: c for name, c in changes.items() if c["added"] or c["removed"] or c["changed"]}
            except Exception as e:   # noqa: BLE001 - 照らせないときは変わった扱い
                changes = {"error": type(e).__name__}
            unchanged = not changes
            record["unchanged"] = unchanged
            if not unchanged:
                record["changes"] = changes
            record["refused_dialogs"] = [r for d in run.dialogs for r in d.refused]
            record["refused_imports"] = list(CaseImports.current.refused) if CaseImports.current is not None else []
            done = [s["step"] for s in walk.steps if s.get("ok")]
            wanted = (["login"] if needs_login else []) + steps
            failing = run.failing()
            if not (failed or not all(s.get("ok") for s in walk.steps) or [s for s in wanted if s not in done]
                    or record["refused_dialogs"] or record["refused_imports"] or failing or not unchanged
                    or finish_msgs):
                code = 0
        except Exception as e:   # noqa: BLE001 - 画面の段が流れの値を崩した。通らない扱いにする
            record_error = f"流れの結果を照らせません（{type(e).__name__}）"
        if sess.attempted and sess.logout not in ("confirmed", "no_session"):
            code = 3
        record["result"] = {0: "passed", 1: "failed", 3: "logout_unconfirmed"}[code]
        try:
            try:
                data = (json.dumps(_plain(record), ensure_ascii=False, indent=2, default=str) + "\n").encode("utf-8")
            except UnicodeError:              # UTF-8 に直せない文字（道の名前など）は、\u の形で残す
                data = (json.dumps(_plain(record), ensure_ascii=True, indent=2, default=str) + "\n").encode("ascii")
        except Exception as e:   # noqa: BLE001 - 画面の段の値が書けない。決めた値だけを残し、通らない扱いにする
            code = 3 if code == 3 else 1
            record["result"] = {1: "failed", 3: "logout_unconfirmed"}[code]
            record_error = f"記録の値を書けません（{type(e).__name__}）"
            data = (json.dumps({"schema_version": RECORD_SCHEMA, "tool": TOOL_NAME, "result": record["result"],
                                "logout": str(sess.logout), "record_error": record_error}, ensure_ascii=True, indent=2)
                    + "\n").encode("ascii")
        walk_json = out / "walk.json"
        try:
            fd = os.open(walk_json, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        except OSError as e:
            code = 3 if code == 3 else 1
            record["result"] = {1: "failed", 3: "logout_unconfirmed"}[code]
            record_error = f"記録（walk.json）を書けません（{type(e).__name__}）"
    try:
        _report(record, walk.steps, failing, finish_msgs, unchanged, changes)
    except Exception:   # noqa: BLE001 - 画面の段の値で知らせが崩れても、下の知らせと終了コードは残す
        print("[walk] 流れの知らせを出せませんでした。walk.json を見てください", file=sys.stderr)
    if sess.fail_mark is not None and sess.attempted and os.path.lexists(sess.fail_mark):
        print(f"[walk] ログインの失敗の印を残しました（{sess.fail_mark}）。人に知らせてください。"
              " 人が確かめて消すまで流しません", file=sys.stderr)
    if record_error:
        print(f"[walk] {record_error}。通らない扱いにします。人に知らせてください", file=sys.stderr)
    if code == 3:
        print(f"[walk] ログアウトを確かめられませんでした（{sess.logout}）。人に知らせてください。"
              " ログインしたままのセッションが残っているかもしれません", file=sys.stderr)
    print(f"[walk] 結果: {record['result']}（ログアウト: {sess.logout}）。記録: {walk_json}", flush=True)
    return code


def _report(record: dict, steps: list, failing: list, finish_msgs: list, unchanged: bool, changes: dict) -> None:
    """流れの知らせ（止めた要求・画面の確かめ・段の知らせ・後片付け・置き場の変化）を出す。"""
    if record["held"]:
        kinds = sorted({f"{h['why']} {h['method']} {h['where']}" for h in record["held"]})
        print(f"[walk] 止めた要求: {kinds}", flush=True)
    if failing:
        print("[walk] 画面が、通らない扱いの要求を送ろうとしたので止めました（段が通らない）。人に知らせてください",
              file=sys.stderr)
    if record["refused_dialogs"]:
        print(f"[walk] 画面の確かめを断りました（この道具はどの確かめも受けない）: {record['refused_dialogs']}", flush=True)
    for m in record.get("refused_imports") or []:
        print(f"[walk] 画面の段のファイルの読み込みを止めました（通らない扱い）: {m}", file=sys.stderr)
    for notice in dict.fromkeys(s["notice"] for s in steps if s.get("notice")):
        print(f"[walk] {notice}", file=sys.stderr)
    for m in finish_msgs:
        print(f"[walk] {m}。人に知らせてください", file=sys.stderr)
    if not unchanged:
        counts = {name: ({k: v for k, v in c.items() if k != "paths"} if isinstance(c, dict) else c)
                  for name, c in changes.items()}
        print(f"[walk] 照らす置き場の中が、流す前と変わりました（{counts}。道は walk.json）。人に知らせてください",
              file=sys.stderr)

if __name__ == "__main__":
    if not sys.flags.isolated:                # 読み込みの道を Python と venv の置き場だけにする（CaseImports の前提）
        print("[walk] 止めます: python に -I を付けて流してください（PYTHONPATH・利用者の site・今の dir を読み込みの道に"
              "入れないため）", file=sys.stderr)
        sys.exit(2)
    sys.exit(main())
