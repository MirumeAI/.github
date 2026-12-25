#!/usr/bin/env python3
"""承認済みの Pull Request を、 Repository ごとの 1 本の列で、 main の取り込み・正本の検査・門の記録の文の用意まで進める（#606）。

    python3 <.github の clone>/scripts/ci/merge_queue.py plan --queue <列の JSON> [--replace] [--out <ファイル>]
    python3 <.github の clone>/scripts/ci/merge_queue.py next --repo <owner/名前> [--notified] [--out <ファイル>]
    python3 <.github の clone>/scripts/ci/merge_queue.py drop --repo <owner/名前> --pr <番号> --reason <文>
    python3 <.github の clone>/scripts/ci/merge_queue.py status --repo <owner/名前> [--out <ファイル>]

なぜ作るのか。 承認済みの Pull Request を merge するとき、 先の Pull Request の merge で main が進むと、 次の Pull Request は
main を取り込み、 新しい head で正本の検査を流し直し、 門の記録の道具の取り込みだけの head の変化の引き継ぎ（`gate_record.py
gate` の (1)〜(5)）が通ったときだけ、 人の判断（と、 立てたときは Reviewer の結果）を引き継ぐ。 これを手で順に回していて、
取り込みを 2 回してしまう（引き継げなくなる）・同じ Repository の検査が重なる・main が途中で動いて merge の命令が止まる、 が
起きた。 MirumeAI/development-docs#1253 の 2026-12-23 16:20 JST ごろの利用者の決定 22-1-a〜22-4-a で作った。

**道具が GitHub に書くのは、 作業 Branch への main の取り込みの push だけ**（22-1-a）。 門の記録の投稿と merge はしない。
道具が用意した門の記録の文と merge の命令を、 Agent が中身を確かめてから流す（決まりは変えない。 development-docs の
`02_github_workflow/pull_request_review.md` の「Merge の門」）。 `gh` は `pr view` で読むだけ。 `--admin` を使わない。
main へ push しない（作業 Branch へ、 force でない push だけ）。

子の命令:

  plan（読むだけ。 列の状態を利用者の cache に書く）
      列の JSON（下）の Pull Request ごとに、 今の head・人の判断の日時と名指しの head・Reviewer の結果・main を含むかを出し、
      列に入れられない Pull Request は理由を出して外す。 照らしは門の記録の道具の物を使い、 ここに二重に書かない（門の記録の
      JSON の読み `gate_record.load_record`・人の判断の名指し `gate_record.named_head`）。 外す物:
        ・門の記録の JSON を読めない・形が違う
        ・Pull Request が開いていない・base が main でない・fork の Branch・作業ツリーの head と Branch が Pull Request と違う・
          作業ツリーに commit していない変更がある
        ・In-PR の直しが残る
        ・人の判断が要る変更なのに、 言葉が Pull Request と head を名指ししていない（名指しの head が今の head でも、 その
          1 つ目の親〔取り込みだけの head の変化〕でもない）・日時を読めない
        ・利用者の既定の承認（`standing`。 #661）なのに、 Pull Request の正味の差に既定の承認を断る守りの網のファイル
          （`gate_record.standing_held`）がある。 既定の承認の Pull Request は、 人の判断の要らない物と同じ順に並べる
        ・Reviewer を立てたのに、 立てた役の結果が今の head にもその 1 つ目の親にも無い・BLOCKER・MAJOR・IN-PR が 0 でない
      列の順（22-2-a）: 人の判断の日時の古い順。 人の判断が要らない Pull Request は、 人の判断のある物の後に Pull Request の
      番号の順。 `MirumeAI/.github` の Pull Request で、 正本の検査が読む物（`gate_record.CANON_NOT_READ` の外）を変える物は、
      どれよりも後（先に merge すると、 ほかの Repository の列の検査が古くなるため）。
      同じ Repository の列の状態に、 取り込みか検査に進んだ Pull Request（済み・外した・取りやめのほか）があれば、
      `--replace` が無いと止まる（流している列を黙って作り直さない）。

  next（列を進める）
      列の先頭の Pull Request だけを、 次の順で進める。 前の `next` が門の記録の文を用意した Pull Request が merge されて
      いれば、 merge の後の記録の文（`gate_record.py merged` と同じ `cmd_merged`。 固定した head は用意した head）を列の
      状態の置き場に用意して（名前を伏せる Repository ではその投稿の命令も。 下の「名前を伏せる Repository の命令」。
      用意できなければ知らせて進む）済みにして次へ、 まだ開いていれば待つ（終了コード 3）。
        1. main が、 確かめた head（人が名指しした head・Reviewer が見た head）の基準から進んでいれば、 作業 Branch に main を
           1 回だけ取り込む merge commit を作って push する。 確かめた head の後に既に main の取り込みがあり、 main がまた
           進んでいれば、 2 回目の取り込みは引き継げないので止める。 衝突したら取り込みをやめて（`git merge --abort`）止める
        2. 新しい head で正本の検査（`run_required_verification.py`）を流す（列の JSON の `wheelhouse` があれば `--wheelhouse` で
           渡す。 #665）。 同じ Repository の列は 1 本だけ（下の錠）なので、 同じ列の検査は重ならない。 FAIL なら止める。
           **揺らぎの流し直しを道具は自分でしない**（3 つの条件を Pull Request に書いて流し直すのは Agent。 列の JSON の
           `rv_log` か、 列に入れ直して渡す）
        3. 顧客 Repository（`gate_record.KNOWN` に無い物）の列は、 案件のセッションへ merge の前に知らせたことを示す
           `--notified` が無ければ、 ここで待つ（終了コード 3。 知らせてから `--notified` で流し直すと、 検査を流し直さずに 4 へ）
        4. 門の記録の道具（`gate_record.py gate` の `--record`）で、 門の記録の文と head を固定した merge の命令を列の状態の
           置き場に用意する（道具は照らしを緩めない。 引き継ぎの照らしが外れたら止まり、 人の判断の取り直しと、 立てたときは
           Reviewer の確かめ直しを求める）。 名前を伏せる Repository では、 門の記録の投稿の命令も用意する（下）
      止まった Pull Request は、 その Pull Request だけ列から外し（理由を状態に残す）、 次の Pull Request へ進む（22-3-a。 止まった
      Pull Request で main は動いていないので、 次の Pull Request の引き継ぎは崩れない）。 1 回の `next` は、 1 つの Pull Request の
      文を用意したら終わる（投稿と merge は Agent。 merge の後に、 もう一度 `next`）。
      `MirumeAI/.github` の列で、 正本の検査が読む物を変える Pull Request に進む前に、 同じ利用者のほかの Repository の列に
      済んでいない Pull Request があれば待つ（終了コード 3。 22-2-a）。

  drop（列から外す）: Agent が merge しないと決めた Pull Request などを、 理由をつけて外す（取り込みの push は戻さない）。
  status（読むだけ）: 列の状態を出す。

列の JSON（plan に渡す。 1 つの列は 1 つの Repository）:

    [
      {"pr": 12,                        Pull Request の番号
       "worktree": "<作業ツリーの道>",     Pull Request の作業 Branch の作業ツリー（取り込みの merge commit をここで作る）
       "record": "<門の記録の JSON>",     `gate_record.py gate --record` に渡す JSON（同じ形。 人の判断の言葉と日時・Reviewer の結果）
       "rv_log": "<検査の出力>",          任意。 取り込みが要らなかったときに使う、 今の head の正本の検査の出力
       "wheelhouse": "<束の置き場>"},     任意。 列の検査に `--wheelhouse` で渡す、 約束の配布物の束の置き場（下）
      ...
    ]

`rv_log` は、 取り込みが要らず（head が main を含む）、 記録の行の head と基準が今の head と main に合うときだけ使い、 ほかは
検査を流す（正本の進みなどの照らしは門の記録の道具が行う）。

`wheelhouse`（#665）は、 再利用 workflow の製品の job を有効にした顧客 Repository の Pull Request で、 作業ツリーが案件の
フォルダの直下に無いときに、 利用者の承認を受けた正本の置き場（案件のフォルダの `wheelhouse/`。 #648 の決定 58-1-a・58-6-a）
を渡す。 `next` が流す正本の検査に `--wheelhouse <束の置き場>` で渡す（読むだけ。 無ければ今までどおり渡さず、 検査の道具が
作業ツリーの隣の `wheelhouse/` を探す）。 置き場が dir でなければ、 その Pull Request を列に入れない・外す。 **置き場の道は、
列の状態のファイル（本人だけが読める物）のほか、 出力・知らせ・外す理由・門の記録の文に出さない**（案件のフォルダの名前が
入るため）。

**列を流す時**（22-4-a）: 決まった時（1 日 2 回）に、 その時に承認済みの Pull Request を並べて流す（検査の重なりを時で分ける）。
道具は時を強いない。 決まりの正本は development-docs の `02_github_workflow/pull_request_review.md`。

**錠と状態**: 同じ Repository の列は、 同じ利用者の中で 1 本だけ（利用者の cache の `mirumeai/merge-queue/<Repository の
hash>/lock` の flock。 取れなければ止まる）。 列の状態（`state.json`）・検査の出力・門の記録の文と merge の命令は、 同じ置き場に
本人だけが読める形（dir 700・ファイル 600）で置く。 置き場の名前は Repository の名前の hash（顧客 Repository の名前を道に出さない）。
環境変数 `MIRUME_MQ_DIR` で置き場を変えられる（試験用）。

顧客 Repository の列は、 `plan` と `status` の文を画面に出さず `--out` のファイルに書き、 `next` の出力に Repository の名前と
git・gh の出力を出さない。

**名前を伏せる Repository の命令**（#693）: 名前を伏せる Repository（`gate_record.KNOWN` に無い物）の列では、 門の記録の
投稿の命令（`gate-<番号>.post`）と merge の後の記録の投稿の命令（`merged-<番号>.post`）を、 門の記録の道具と同じ関数
（`gate_record.post_command`。 #690）で、 同じ名前を含まない形（作業ツリーに `cd` し〔作業ツリーの道に名前かその語が
入るときは `cd` を付けない〕、 `-R` を書かず、 Pull Request の head を照らしてから投稿し、 出力を捨てる）で書く。 merge の
命令（`gate-<番号>.merge`）は、 門の記録の道具が同じ形で作る。 Agent は、 ファイルの中の命令を出た文字のまま 1 回に 1 つ
ずつ順に流す（`bash <ファイル>` で流さない。 ガードがファイルの中の書き込みを読めない）。 名前を伏せない Repository の
投稿は今のまま（命令を用意しない）。

終了コード: 0 文を用意した・列が終わった・読むだけの命令ができた ／ 1 列の Pull Request を 1 つ以上外した（残りは続けた。
ほかの結果より先）／ 2 流せない（引数・ファイル・錠・git・gh）／ 3 待つ（用意した文の merge・案件のセッションへの知らせ・
ほかの列）。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

# 流す人の環境の、 Repository の場所を決める git の変数を外す（MirumeAI/.github#292。 正本の道具の決まりの形）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gate_record as G  # noqa: E402

#: 正本の検査の道具（列が新しい head で流す）
RV_TOOL = HERE / "run_required_verification.py"
#: 正本（共通の道具の置き場）。 この Repository の列だけ、 正本の検査が読む物を変える Pull Request を最後にする
CANONICAL = G.CANONICAL
#: 置き場を変える環境変数（試験用）
DIR_ENV = "MIRUME_MQ_DIR"
#: 列の状態の形の版
VERSION = 1
#: 列の Pull Request の状態
PENDING, VERIFIED, PREPARED, MERGED, STOPPED, DROPPED = "pending", "verified", "prepared", "merged", "stopped", "dropped"
#: 終わった状態（列を進めない）
DONE = (MERGED, STOPPED, DROPPED)
SHOWN = {PENDING: "待つ", VERIFIED: "検査済み（知らせ待ち）", PREPARED: "文を用意した（投稿と merge は Agent）",
         MERGED: "済み", STOPPED: "外した", DROPPED: "取りやめ"}
#: 人の判断の日時（`adjudication.at`）の頭。 日本時間の `YYYY-MM-DD HH:MM`（後ろの ` JST`・` ごろ` は見ない）
AT = re.compile(r"^\s*([0-9]{4})-([0-9]{2})-([0-9]{2})[ T]([0-9]{2}):([0-9]{2})(?![0-9])")
#: 取り込みの merge commit の文
MERGE_MESSAGE = "main を取り込む（merge の列。確かめた head に 1 回だけ）"
#: 列の JSON の 1 件の欄
ENTRY_KEYS = {"pr", "worktree", "record", "rv_log", "wheelhouse"}

#: 終了コード
OK, STOPPED_SOME, FATAL, WAIT = 0, 1, 2, 3


class Fatal(Exception):
    """流せない（終了コード 2）。"""


class EntryStop(Exception):
    """列の 1 つの Pull Request が止まった（その Pull Request だけ外して続ける。 22-3-a）。"""


# ---------------------------------------------------------------- git と gh
def _run(args: list, cwd: Path, env: "dict | None" = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env)
    except OSError:
        raise Fatal(f"{args[0]} を動かせません（道と、{args[0]} が入っているかを確かめてください）") from None


def _git(wt: Path, *args: str) -> str:
    r = _run(["git", *args], wt)
    if r.returncode != 0:
        raise Fatal(f"git {args[0]} が失敗しました")
    return r.stdout.strip()


def _ok(wt: Path, *args: str) -> bool:
    return _run(["git", *args], wt).returncode == 0


def pr_view(wt: Path, number: int, slug: "str | None" = None) -> dict:
    """Pull Request を読む（`gh pr view` だけ。 GitHub へ書き込まない）。"""
    args = ["gh", "pr", "view", str(number)]
    if slug:
        args += ["-R", slug]
    args += ["--json", "url,state,headRefOid,headRefName,baseRefName,isCrossRepository,mergeCommit"]
    r = _run(args, wt)
    if r.returncode != 0:
        raise Fatal(f"gh で Pull Request #{number} を読めません（番号・認証・作業ツリーの origin を確かめてください）")
    try:
        pr = json.loads(r.stdout)
    except ValueError:
        raise Fatal("gh の出力を読めません") from None
    m = G.PR_URL.match(str(pr.get("url") or "")) if isinstance(pr, dict) else None
    if not m or int(m.group(2)) != number:
        raise Fatal(f"Pull Request #{number} の URL を読めません")
    pr["slug"] = m.group(1)
    return pr


def fetch_main(wt: Path) -> str:
    if _run(["git", *G.FETCH_MAIN], wt).returncode != 0:
        raise Fatal("origin の main を fetch できません")
    return _git(wt, "rev-parse", "origin/main")


def parents(wt: Path, commit: str) -> list:
    return _git(wt, "rev-list", "--parents", "-n", "1", commit).split()[1:]


def contains(wt: Path, ancestor: str, head: str) -> bool:
    return _ok(wt, "merge-base", "--is-ancestor", ancestor, head)


def masked(slug: str) -> bool:
    return slug.split("/", 1)[1] not in G.KNOWN


def shown_repo(slug: str) -> str:
    return "顧客 Repository" if masked(slug) else slug


# ---------------------------------------------------------------- 置き場と錠
def base_dir() -> Path:
    if os.environ.get(DIR_ENV):
        return Path(os.environ[DIR_ENV])
    cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(cache) / "mirumeai" / "merge-queue"


def _own_dir(path: Path, create: bool) -> Path:
    """本人の・リンクでない・700 の dir（無ければ 700 で作る。 権限は変えない）。"""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        if not create:
            raise Fatal("列の状態がありません（先に plan を流してください）") from None
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            pass
        os.chmod(path, 0o700, follow_symlinks=False)
        st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise Fatal("列の状態の置き場が、本人だけが読める dir（700。リンクでない）ではありません（権限は変えません）")
    return path


def queue_dir(slug: str, create: bool) -> Path:
    """Repository の列の置き場（名前は Repository の名前の hash。 顧客 Repository の名前を道に出さない）。"""
    base = _own_dir(base_dir(), create)
    key = hashlib.sha256(slug.casefold().encode("utf-8")).hexdigest()[:16]
    return _own_dir(base / key, create)


class Lock:
    """同じ Repository の列は、 同じ利用者の中で 1 本だけ（flock。 取れなければ止まる。 process が終われば OS が外す）。"""

    def __init__(self, qdir: Path) -> None:
        self.path = qdir / "lock"
        self.fd = None

    def __enter__(self) -> "Lock":
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError:
            raise Fatal("列の錠を開けません") from None
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            os.close(self.fd)
            self.fd = None
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                raise Fatal("同じ Repository の列が、ほかの process で流れています（終わってから流してください）") from None
            raise Fatal("列の錠を取れません") from None
        return self

    def __exit__(self, *exc) -> None:
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None


def write_private(path: Path, text: str) -> None:
    """本人だけが読める形（0600）で、 一時のファイルから置き換えて書く（link は辿らない）。"""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        raise Fatal("列の状態の置き場に書けません") from None


def load_state(qdir: Path) -> "dict | None":
    p = qdir / "state.json"
    if not p.exists():
        return None
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Fatal("列の状態（state.json）を読めません") from None
    if not isinstance(st, dict) or st.get("version") != VERSION or not isinstance(st.get("entries"), list):
        raise Fatal("列の状態（state.json）の形が違います")
    return st


def save_state(qdir: Path, st: dict) -> None:
    st["updated"] = time.strftime("%Y-%m-%d %H:%M:%S %z")
    write_private(qdir / "state.json", json.dumps(st, ensure_ascii=False, indent=2) + "\n")


def emit(text: str, out: "str | None", hide: bool) -> None:
    """文を出す。 顧客 Repository の文は画面に出さず、 `--out` に書く（`gate_record` と同じ扱い）。"""
    if out:
        try:
            fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(text)
        except OSError:
            raise Fatal("--out のファイルに書けません") from None
        print(f"書きました: {out}")
        return
    if hide:
        raise Fatal("顧客 Repository の文は画面に出しません。--out でファイルに書いてください")
    sys.stdout.write(text)


# ---------------------------------------------------------------- plan
def parse_at(text: str) -> "str | None":
    """人の判断の日時を、 並べられる形（`YYYY-MM-DD HH:MM`）にする。 読めなければ None。"""
    m = AT.match(text or "")
    if not m:
        return None
    y, mo, d, h, mi = (int(x) for x in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31 and h <= 23 and mi <= 59):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}"


def read_queue(path: str) -> list:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Fatal("列の JSON（--queue）を読めません") from None
    if not isinstance(data, list) or not data:
        raise Fatal("列の JSON は、Pull Request の欄（pr・worktree・record と任意の rv_log・wheelhouse）の並びで書いてください")
    seen = set()
    for i, e in enumerate(data):
        if not isinstance(e, dict) or not {"pr", "worktree", "record"} <= set(e) or not set(e) <= ENTRY_KEYS \
                or type(e["pr"]) is not int or e["pr"] < 1 \
                or not all(isinstance(e[k], str) and e[k] for k in set(e) - {"pr"}):
            raise Fatal(f"列の JSON の {i} 番目は、pr（番号）・worktree・record（と任意の rv_log・wheelhouse）で書いてください")
        if e["pr"] in seen:
            raise Fatal(f"列の JSON に Pull Request #{e['pr']} が 2 つあります")
        seen.add(e["pr"])
    return data


def worktree_problem(wt: Path, pr: dict) -> "str | None":
    """作業ツリーが Pull Request の作業 Branch の head で、 commit していない変更が無いか。"""
    if _git(wt, "rev-parse", "HEAD") != pr["headRefOid"]:
        return "作業ツリーの head が Pull Request の head と違う（push していない commit か、古い作業ツリー）"
    r = _run(["git", "symbolic-ref", "-q", "--short", "HEAD"], wt)
    if r.returncode != 0 or r.stdout.strip() != pr["headRefName"]:
        return "作業ツリーの Branch が Pull Request の作業 Branch と違う"
    if _git(wt, "status", "--porcelain", "--ignore-submodules=none"):
        return "作業ツリーに commit していない変更がある"
    return None


def pr_problem(pr: dict) -> "str | None":
    if pr.get("state") != "OPEN":
        return "Pull Request が開いていない"
    if pr.get("baseRefName") != "main":
        return "base が main でない（列の外）"
    if pr.get("isCrossRepository"):
        return "fork の Branch の Pull Request（列の外）"
    branch = str(pr.get("headRefName") or "")
    if not branch or branch in ("main", "master") or branch.startswith(("refs/", "-")):
        return "作業 Branch の名前が使えない（main へ push しない）"
    return None


def reads_canon(wt: Path, main: str, head: str) -> bool:
    """`MirumeAI/.github` の Pull Request が、 正本の検査が読む物（`CANON_NOT_READ` の外）を変えるか。"""
    base = _git(wt, "merge-base", main, head)
    files = [p for p in _git(wt, "diff", "--no-renames", "--name-only", "-z", base, head).split("\0") if p]
    return any(not any(G._skipped(p, s) for s in G.CANON_NOT_READ) for p in files)


def house_of(path: "str | None") -> "str | None":
    """列の JSON の束の置き場（#665）を絶対の道にする（無ければ None）。 dir でなければ EntryStop（道は出さない）。"""
    if not path:
        return None
    house = os.path.abspath(path)
    if not os.path.isdir(house):
        raise EntryStop("束の置き場（列の JSON の wheelhouse）が dir でない（道は出さない。置き場を確かめて列に入れ直す）")
    return house


def evaluate(e: dict, wt: Path, pr: dict, main: str) -> dict:
    """列に入れられるかを照らし、 列の欄を作る。 入れられなければ EntryStop（理由）。"""
    why = pr_problem(pr) or worktree_problem(wt, pr)
    if why:
        raise EntryStop(why)
    house = house_of(e.get("wheelhouse"))
    try:
        rec = G.load_record(e["record"], wt)
    except G.Fatal as x:
        raise EntryStop(f"門の記録の JSON: {x}") from None
    if rec.get("follow_up", {}).get("in_pr"):
        raise EntryStop("In-PR の直しが残っている")
    head = pr["headRefOid"]
    ps = parents(wt, head)
    prev = ps[0] if len(ps) == 2 else None
    inherited = False
    # Reviewer を立てたなら、 立てた役ごとの最後の結果が今の head か 1 つ目の親を見て 0・0・0（門の照らしと同じ決め方）
    if rec["reviews"] == G.REQUESTED:
        for role in rec["reviewers"]:
            letter = G.ROLES[role][0]
            here = [r[role] for r in rec["rounds"] if role in r and r["head"] == head]
            there = [r[role] for r in rec["rounds"] if role in r and prev is not None and r["head"] == prev]
            if here:
                x = here[-1]
            elif there:
                x, inherited = there[-1], True
            else:
                raise EntryStop(f"Reviewer {letter} の結果が、今の head もその 1 つ目の親も見ていない（確かめ直しを頼む）")
            if any(x[k] for k in G.COUNTS):
                raise EntryStop(f"Reviewer {letter} の BLOCKER・MAJOR・IN-PR が 0 でない")
    hr = rec["human_required"]
    at = named = None
    standing = hr["applies"] and "standing" in hr
    if standing:
        # 利用者の既定の承認（#661。 値は `load_record` が照らした）。 名指しの head は無い。 Pull Request の正味の差に守りの網の
        # ファイルがあれば、 門の記録の道具と同じく断る（道は出さない。 顧客 Repository の道は名前を含みうる）
        if G.standing_held(wt, pr["slug"], _git(wt, "merge-base", main, head), head):
            raise EntryStop("既定の承認: Pull Request の正味の差に、既定の承認を断る守りの網のファイルがある（この Pull Request "
                            "と head を名指しした人の判断を取る）")
    elif hr["applies"]:
        adj = hr["adjudication"]
        try:
            named = G.named_head(SimpleNamespace(slug=pr["slug"], number=int(e["pr"]), head=head), adj["words"], prev)
        except G.Stop as x:
            raise EntryStop(f"人の判断: {x}") from None
        if not head.startswith(named):
            inherited = True
        at = parse_at(adj["at"])
        if at is None:
            raise EntryStop("人の判断の日時を読めない（YYYY-MM-DD HH:MM の形で書く）")
    return {"pr": int(e["pr"]), "worktree": str(wt), "record": str(Path(e["record"]).resolve()),
            "rv_log": str(Path(e["rv_log"]).resolve()) if e.get("rv_log") else None,
            # 束の置き場（#665）。 列の状態にだけ書き、 出力・知らせ・門の記録の文に出さない
            "wheelhouse": house,
            "branch": pr["headRefName"], "plan_head": head,
            # 確かめた head: 人の判断と Reviewer の結果を引き継ぐ元の head（取り込みはこの head に 1 回だけ）
            "checked_head": prev if inherited else head,
            "at": at, "named": named, "standing": standing, "reviews": rec["reviews"], "has_main": contains(wt, main, head),
            "reads_canon": pr["slug"].casefold() == CANONICAL.casefold() and reads_canon(wt, main, head),
            "status": PENDING, "reason": None, "queue_head": None, "rv_head": None, "gate": None, "merge": None,
            # 名前を伏せる Repository の投稿の命令のファイル（#693）と、 merge の後の記録の文のファイル
            "post": None, "merged_record": None, "merged_post": None}


def order_key(x: dict) -> tuple:
    """列の順（22-2-a）: 正本の検査が読む物を変える .github の Pull Request は最後。 人の判断の日時の古い順。 人の判断が
    要らない Pull Request は、 人の判断のある物の後に番号の順。"""
    return (x["reads_canon"], x["at"] is None, x["at"] or "", x["pr"])


def cmd_plan(a) -> int:
    items = read_queue(a.queue)
    found = []
    for e in items:
        wt = Path(e["worktree"])
        try:
            wt = Path(_git(wt, "rev-parse", "--show-toplevel"))
        except Fatal:
            raise Fatal(f"Pull Request #{e['pr']} の作業ツリーを読めません") from None
        found.append((e, wt, pr_view(wt, e["pr"])))
    slugs = {pr["slug"].casefold() for _, _, pr in found}
    if len(slugs) != 1:
        raise Fatal("1 つの列は 1 つの Repository です（Repository ごとに列の JSON を分けてください）")
    slug = found[0][2]["slug"]
    hide = masked(slug)
    if hide and not a.out:
        raise Fatal("顧客 Repository の文は画面に出しません。--out でファイルに書いてください")
    qdir = queue_dir(slug, create=True)
    with Lock(qdir):
        old = load_state(qdir)
        busy = [x["pr"] for x in (old or {}).get("entries", [])
                if x.get("status") in (VERIFIED, PREPARED) or (x.get("status") == PENDING and x.get("queue_head"))]
        if busy and not a.replace:
            raise Fatal("この Repository の列に、取り込みか検査に進んだ Pull Request があります（"
                        + "・".join(f"#{n}" for n in busy) + "）。済ませるか drop で外してから流すか、--replace で作り直して"
                        "ください（取り込みの push は戻りません）")
        main = fetch_main(found[0][1])
        entries, out = [], []
        for e, wt, pr in found:
            try:
                entries.append(evaluate(e, wt, pr, main))
            except EntryStop as x:
                out.append({"pr": int(e["pr"]), "worktree": str(wt), "record": e["record"], "status": STOPPED,
                            "reason": f"列に入れない: {x}", "plan_head": pr.get("headRefOid"), "reads_canon": False,
                            "at": None})
        entries.sort(key=order_key)
        st = {"version": VERSION, "repository": slug, "masked": hide, "main": main,
              "planned": time.strftime("%Y-%m-%d %H:%M:%S %z"), "entries": entries + out}
        save_state(qdir, st)
    emit(render(st), a.out, hide)
    return OK


def render(st: dict) -> str:
    lines = [f"merge の列（{shown_repo(st['repository'])}。main `{str(st.get('main', ''))[:12]}` で並べた）", ""]
    n = 0
    for x in st["entries"]:
        if x["status"] == STOPPED and str(x.get("reason") or "").startswith("列に入れない"):
            continue
        n += 1
        bits = [f"{n}. #{x['pr']} {SHOWN.get(x['status'], x['status'])}",
                f"head `{str(x.get('queue_head') or x.get('plan_head') or '')[:12]}`",
                f"確かめた head `{str(x.get('checked_head') or '')[:12]}`",
                f"人の判断 {x['at']}（名指し `{x['named']}`）" if x.get("at") else
                ("人の判断 利用者の既定の承認" if x.get("standing") else "人の判断 要らない"),
                "Reviewer 立てた" if x.get("reviews") == G.REQUESTED else "Reviewer 立てていない",
                f"main を含む: {'はい' if x.get('has_main') else 'いいえ（取り込む）'}"]
        if x.get("wheelhouse"):
            bits.append("束の置き場を --wheelhouse で渡す（道は出さない）")
        if x.get("reads_canon"):
            bits.append("正本の検査が読む物を変える（最後）")
        lines.append("・".join(bits))
        if x.get("reason"):
            lines.append(f"   理由: {x['reason']}")
        for k, label, when in (("gate", "門の記録の文", PREPARED), ("post", "門の記録の投稿の命令（名前を含まない）", PREPARED),
                               ("merge", "merge の命令", PREPARED), ("merged_record", "merge の後の記録の文", MERGED),
                               ("merged_post", "merge の後の記録の投稿の命令（名前を含まない）", MERGED)):
            if x.get(k) and x["status"] == when:
                lines.append(f"   {label}: {x[k]}")
    if not n:
        lines.append("（列に入れた Pull Request はありません）")
    skipped = [x for x in st["entries"] if x["status"] == STOPPED and str(x.get("reason") or "").startswith("列に入れない")]
    if skipped:
        lines += ["", "列に入れなかった Pull Request:"]
        lines += [f"- #{x['pr']}: {x['reason'][len('列に入れない: '):]}" for x in skipped]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- next
def rv_command(wt: Path, head: str, wheelhouse: "str | None") -> list:
    """正本の検査の道具の命令。 束の置き場（#665）があれば `--wheelhouse` で渡す。"""
    args = [sys.executable, str(RV_TOOL), str(wt), "--head", head]
    if wheelhouse:
        args += ["--wheelhouse", wheelhouse]
    return args


def run_rv(wt: Path, head: str, log: Path, wheelhouse: "str | None" = None) -> int:
    """正本の検査の道具を、 この道具を置いた clone から流し、 出力を本人だけが読めるファイルに書く。"""
    try:
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise Fatal("検査の出力のファイルを作れません") from None
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        try:
            return subprocess.run(rv_command(wt, head, wheelhouse), cwd=wt,
                                  stdout=f, stderr=subprocess.STDOUT).returncode
        except OSError:
            raise Fatal("正本の検査の道具を動かせません") from None


def usable_log(path: "str | None", head: str, main: str) -> bool:
    """列の JSON の `rv_log` を、 取り込みが要らなかった今の head に使えるか（記録の行の head と基準だけを見る。 ほかの
    照らしは門の記録の道具）。"""
    if not path:
        return False
    try:
        m = G.read_record(path)
    except (G.Stop, G.Fatal):
        return False
    return head.startswith(m["head"]) and main.startswith(m["base"]) and m["has"] == "はい"


def prepare_gate(x: dict, wt: Path, rv_log: str, qdir: Path) -> SimpleNamespace:
    """門の記録の道具（`gate --record`）で、 門の記録の文と merge の命令を作る（GitHub へは書かない）。 名前を伏せる
    Repository では、 門の記録の投稿の命令も、 門の記録の道具と同じ関数（`gate_record.post_command`）で同じ名前を含まない形
    に作る（#693。 門の head を照らしてから門の記録の文を投稿する。 merge の命令は門の記録の道具が同じ形で作る）。 返すのは
    文と命令のファイル（`gate`・`merge`・`post`〔名前を伏せない Repository は None〕）・流す所の説明（`where`）・知らせ。"""
    gate_path = qdir / f"gate-{x['pr']}.md"
    ns = argparse.Namespace(worktree=str(wt), pr=x["pr"], rv_log=rv_log, record=x["record"], sync=False,
                            skipped_reason=None, out=str(gate_path))
    ctx, text, cmd = G.cmd_gate(ns)
    write_private(gate_path, text)
    merge_path = qdir / f"gate-{x['pr']}.merge"
    write_private(merge_path, cmd + "\n")
    post = where = None
    if ctx.masked:
        post = qdir / f"gate-{x['pr']}.post"
        write_private(post, G.post_command(ctx, ctx.head, str(gate_path)) + "\n")
        where = G.where_to_run(ctx)
    return SimpleNamespace(gate=str(gate_path), merge=str(merge_path), post=str(post) if post else None, where=where,
                           notes=list(getattr(ctx, "notes", []) or []))


def prepare_merged(x: dict, qdir: Path) -> SimpleNamespace:
    """merge された Pull Request の merge の後の記録の文を、 門の記録の道具（`gate_record.py merged` と同じ `cmd_merged`。
    固定した head は用意した head）で列の置き場に作る（GitHub へは書かない）。 名前を伏せる Repository では、 その投稿の
    命令も、 門の記録の道具と同じ関数（`gate_record.post_command`）で同じ名前を含まない形に作る（#693。 固定した head を照らして
    から投稿する）。 作れなければ `gate_record` の Stop か Fatal（名前と git・gh の出力を含まない文）。"""
    path = qdir / f"merged-{x['pr']}.md"
    ns = argparse.Namespace(worktree=x["worktree"], pr=x["pr"], head=x["queue_head"], note=None, out=str(path))
    ctx, text = G.cmd_merged(ns)
    write_private(path, text)
    if not ctx.masked:
        return SimpleNamespace(record=str(path), post=None, where=None)
    post = qdir / f"merged-{x['pr']}.post"
    write_private(post, G.post_command(ctx, x["queue_head"], str(path)) + "\n")
    return SimpleNamespace(record=str(path), post=str(post), where=G.where_to_run(ctx))


def record_merged(x: dict, qdir: Path, say) -> None:
    """merge 済みにした Pull Request の merge の後の記録の文（と、 名前を伏せる Repository ではその投稿の命令）を用意して
    知らせる。 用意できなくても列は止めない（Pull Request は merge 済み。 Agent が門の記録の道具の merged で作る）。"""
    try:
        made = prepare_merged(x, qdir)
    except (G.Stop, G.Fatal) as e:
        say(f"#{x['pr']}: merge の後の記録の文を用意できませんでした（{e}）。門の記録の道具の merged で作ってください")
        return
    x["merged_record"], x["merged_post"] = made.record, made.post
    if made.post:
        say(f"#{x['pr']}: merge の後の記録の文（{made.record}）と、名前を含まない投稿の命令（{made.post}。{made.where}。"
            "-R を書かず、出力を捨てる。Pull Request の head が固定した head と違えば投稿しない）を用意しました。中身を"
            "確かめてから、ファイルの中の命令を出た文字のまま流してください（bash <ファイル> で流さない）")
    else:
        say(f"#{x['pr']}: merge の後の記録の文を用意しました（{made.record}。投稿は道具はしません）")


def take_main(x: dict, wt: Path, head: str, main: str) -> str:
    """確かめた head に main を 1 回だけ取り込む merge commit を作り、 作業 Branch へ push する（force でない）。"""
    if head != x["checked_head"]:
        raise EntryStop("確かめた head の後に main の取り込みが既にあり、main がまた進んだ（2 回目の取り込みは引き継げない。"
                        "人の判断の取り直しと、立てたときは Reviewer の確かめ直しが要る）")
    env = dict(os.environ, GIT_MERGE_AUTOEDIT="no")
    r = _run(["git", "merge", "--no-ff", "--no-edit", "-m", MERGE_MESSAGE, "origin/main"], wt, env)
    if r.returncode != 0:
        _run(["git", "merge", "--abort"], wt)
        raise EntryStop("main の取り込みで衝突した（取り込みをやめた。衝突を解いた取り込みは引き継げないので、人に知らせる）")
    new = _git(wt, "rev-parse", "HEAD")
    if parents(wt, new) != [head, main]:
        raise EntryStop("取り込みの merge commit の親が、確かめた head と main ではない")
    branch = x["branch"]
    if not branch or branch in ("main", "master") or branch.startswith(("refs/", "-")):
        raise EntryStop("作業 Branch の名前が使えない（main へ push しない）")
    if _run(["git", "push", "-q", "origin", f"{new}:refs/heads/{branch}"], wt).returncode != 0:
        raise EntryStop("取り込みの merge commit を作業 Branch へ push できない（手元の作業 Branch に merge commit が残る。"
                        "force push はしない）")
    return new


def advance(x: dict, st: dict, qdir: Path, notified: bool, say) -> None:
    """列の先頭の Pull Request を、 取り込み・検査・門の記録の文の用意まで進める。 止まれば EntryStop。"""
    wt = Path(x["worktree"])
    pr = pr_view(wt, x["pr"], st["repository"])
    why = pr_problem(pr)
    if why:
        raise EntryStop(why)
    if pr["headRefName"] != x["branch"]:
        raise EntryStop("作業 Branch が列に入れた時と違う")
    head = pr["headRefOid"]
    if head not in {x["plan_head"], x.get("queue_head")}:
        raise EntryStop("列に入れた後に、道具の外で head が変わった（列に入れ直す）")
    why = worktree_problem(wt, pr)
    if why:
        raise EntryStop(why)
    main = fetch_main(wt)
    if not contains(wt, main, head):
        say(f"#{x['pr']}: main `{main[:12]}` を取り込みます（確かめた head `{x['checked_head'][:12]}` に 1 回だけ）")
        head = take_main(x, wt, head, main)
        x["queue_head"], x["rv_head"], x["status"] = head, None, PENDING
        save_state(qdir, st)
        say(f"#{x['pr']}: 取り込みの merge commit `{head[:12]}` を作業 Branch へ push しました")
    else:
        x["queue_head"] = head
    log = qdir / f"rv-{x['pr']}-{head[:12]}.log"
    if x.get("rv_head") == head and log.is_file():
        say(f"#{x['pr']}: head `{head[:12]}` の正本の検査は済んでいます（流し直さない）")
    elif head == x["plan_head"] and usable_log(x.get("rv_log"), head, main):
        log = Path(x["rv_log"])
        x["rv_head"] = head
        say(f"#{x['pr']}: 列の JSON の検査の出力（今の head と main の物）を使います")
    else:
        house = house_of(x.get("wheelhouse"))
        given = "。束の置き場を --wheelhouse で渡します（道は出しません）" if house else ""
        say(f"#{x['pr']}: head `{head[:12]}` で正本の検査を流します（出力: {log}{given}）")
        if run_rv(wt, head, log, house) != 0:
            raise EntryStop(f"正本の検査が PASS しない（出力: {log}。揺らぎの流し直しを道具はしない。Agent が 3 つの条件を"
                            "書いてから流し直し、列に入れ直す）")
        x["rv_head"] = head
    x["rv_log"] = str(log)
    x["status"] = VERIFIED
    save_state(qdir, st)
    if st["masked"] and not notified:
        say(f"#{x['pr']}: 顧客 Repository の列です。merge の前に案件のセッションへ知らせてから、--notified で流し直して"
            "ください（検査は流し直しません）")
        return
    try:
        made = prepare_gate(x, wt, str(log), qdir)
    except G.Stop as e:
        raise EntryStop(f"門の記録の道具: {e}") from None
    except G.Fatal as e:
        raise EntryStop(f"門の記録の道具が流せない: {e}") from None
    x["gate"], x["merge"], x["post"], x["status"] = made.gate, made.merge, made.post, PREPARED
    save_state(qdir, st)
    for n in made.notes:
        say(n)
    if made.post:
        # 名前を伏せる Repository（#693）: 投稿の命令と merge の命令は、 名前を含まない形（門の記録の道具と同じ関数）
        say(f"#{x['pr']}: 門の記録の文と、名前を含まない投稿の命令と merge の命令を用意しました（門の記録の文: {made.gate}・"
            f"投稿の命令: {made.post}・merge の命令: {made.merge}。{made.where}。-R を書かず、出力を捨てる）。道具は投稿も"
            " merge もしません。中身と道具が見ない条件を確かめてから、投稿の命令と merge の命令を、ファイルの中の命令を出た"
            "文字のまま 1 回に 1 つずつ順に流し（bash <ファイル> で流さない。ガードがファイルの中の書き込みを読めない）、"
            "merge の後に next で次へ進めてください")
        return
    say(f"#{x['pr']}: 門の記録の文と merge の命令を用意しました（門の記録の文: {made.gate}・merge の命令: {made.merge}）。"
        "道具は投稿も merge もしません。中身と道具が見ない条件を確かめてから、門の記録を投稿し、merge の命令を流し、"
        "merge の後に next で次へ進めてください")


def others_waiting(slug: str) -> int:
    """同じ利用者のほかの Repository の列で、 済んでいない Pull Request の数（読めない置き場は数えない）。"""
    base = base_dir()
    me = queue_dir(slug, create=False).name
    n = 0
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return 0
    for name in names:
        if name == me:
            continue
        p = base / name / "state.json"
        try:
            st = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        if isinstance(st, dict) and isinstance(st.get("entries"), list):
            n += sum(1 for x in st["entries"] if isinstance(x, dict) and x.get("status") not in DONE)
    return n


def cmd_next(a) -> int:
    qdir = queue_dir(a.repo, create=False)
    stopped = 0
    with Lock(qdir):
        st = load_state(qdir)
        if st is None:
            raise Fatal("列の状態がありません（先に plan を流してください）")
        if st["repository"].casefold() != a.repo.casefold():
            raise Fatal("列の状態の Repository が --repo と違います")
        st["masked"] = masked(st["repository"])

        def say(text: str) -> None:
            print(text, flush=True)

        def waiting() -> int:
            return STOPPED_SOME if stopped else WAIT

        for x in st["entries"]:
            if x["status"] in DONE:
                continue
            if x["status"] == PREPARED:
                pr = pr_view(Path(x["worktree"]), x["pr"], st["repository"])
                if pr.get("state") == "MERGED" and pr.get("headRefOid") == x.get("queue_head"):
                    x["status"], x["merged_commit"] = MERGED, (pr.get("mergeCommit") or {}).get("oid")
                    save_state(qdir, st)
                    say(f"#{x['pr']}: merge 済み（用意した head）")
                    record_merged(x, qdir, say)
                    save_state(qdir, st)
                    say(f"#{x['pr']}: 次へ進みます")
                    continue
                if pr.get("state") == "OPEN" and pr.get("headRefOid") == x.get("queue_head"):
                    files = "・".join(p for p in (x["gate"], x.get("post"), x["merge"]) if p)
                    say(f"#{x['pr']}: 用意した門の記録の文と merge の命令が、まだ流れていません（{files}）。"
                        "投稿と merge の後に next を流すか、merge しないなら drop で外してください")
                    return waiting()
                x["status"], x["reason"] = STOPPED, "文を用意した後に、head が変わったか、用意した head でない形で閉じた"
                save_state(qdir, st)
                say(f"#{x['pr']}: 外しました（{x['reason']}）")
                stopped += 1
                continue
            if x.get("reads_canon"):
                others = others_waiting(st["repository"])
                if others:
                    say(f"#{x['pr']}: 正本の検査が読む物を変える Pull Request は、ほかの Repository の列の後に進めます"
                        f"（ほかの列に済んでいない Pull Request が {others} 件）。済ませるか drop してから流してください")
                    return waiting()
            try:
                advance(x, st, qdir, a.notified, say)
            except EntryStop as e:
                x["status"], x["reason"] = STOPPED, str(e)
                save_state(qdir, st)
                say(f"#{x['pr']}: 外しました（{e}）。次の Pull Request へ進みます")
                stopped += 1
                continue
            if x["status"] == VERIFIED:
                return waiting()
            return STOPPED_SOME if stopped else OK
        say("列は終わりました（済み・外した・取りやめの Pull Request だけ）")
    return STOPPED_SOME if stopped else OK


# ---------------------------------------------------------------- drop・status
def cmd_drop(a) -> int:
    reason = G._one_line(a.reason, "--reason")
    qdir = queue_dir(a.repo, create=False)
    with Lock(qdir):
        st = load_state(qdir)
        if st is None or st["repository"].casefold() != a.repo.casefold():
            raise Fatal("列の状態がありません（Repository を確かめてください）")
        hit = [x for x in st["entries"] if x["pr"] == a.pr and x["status"] not in DONE]
        if not hit:
            raise Fatal(f"列に、済んでいない Pull Request #{a.pr} がありません")
        hit[0]["status"], hit[0]["reason"] = DROPPED, f"取りやめ: {reason}"
        save_state(qdir, st)
    print(f"#{a.pr} を列から外しました（取り込みの push は戻しません）")
    return OK


def cmd_status(a) -> int:
    qdir = queue_dir(a.repo, create=False)
    st = load_state(qdir)
    if st is None or st["repository"].casefold() != a.repo.casefold():
        raise Fatal("列の状態がありません（Repository を確かめてください）")
    emit(render(st), a.out, masked(st["repository"]))
    return OK


def main(argv: "list | None" = None) -> int:
    ap = argparse.ArgumentParser(description="承認済みの Pull Request を、Repository ごとの 1 本の列で、main の取り込み・正本の"
                                             "検査・門の記録の文の用意まで進める（投稿と merge はしない）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="列を並べる（読むだけ。列の状態を書く）")
    p.add_argument("--queue", required=True, help="列の JSON（pr・worktree・record と任意の rv_log の並び）")
    p.add_argument("--replace", action="store_true", help="取り込みか検査に進んだ列を作り直す")
    p.add_argument("--out", help="文を書くファイル（顧客 Repository では必ず）")
    p = sub.add_parser("next", help="列の先頭の Pull Request を、取り込み・検査・門の記録の文の用意まで進める")
    p.add_argument("--repo", required=True, help="列の Repository（owner/名前）")
    p.add_argument("--notified", action="store_true", help="顧客 Repository: merge の前に案件のセッションへ知らせた")
    p = sub.add_parser("drop", help="列から Pull Request を外す")
    p.add_argument("--repo", required=True, help="列の Repository（owner/名前）")
    p.add_argument("--pr", type=int, required=True, help="外す Pull Request の番号")
    p.add_argument("--reason", required=True, help="外す理由（1 行）")
    p = sub.add_parser("status", help="列の状態を出す（読むだけ）")
    p.add_argument("--repo", required=True, help="列の Repository（owner/名前）")
    p.add_argument("--out", help="文を書くファイル（顧客 Repository では必ず）")
    a = ap.parse_args(argv)
    if getattr(a, "repo", None) is not None and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", a.repo):
        print("流せません: --repo は owner/名前 で書いてください", file=sys.stderr)
        return FATAL
    try:
        return {"plan": cmd_plan, "next": cmd_next, "drop": cmd_drop, "status": cmd_status}[a.cmd](a)
    except (Fatal, G.Fatal) as e:
        print(f"流せません: {e}", file=sys.stderr)
        return FATAL
    except G.Stop as e:
        print(f"止まりました: {e}", file=sys.stderr)
        return FATAL


if __name__ == "__main__":
    sys.exit(main())
