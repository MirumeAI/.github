#!/usr/bin/env python3
"""案件のフォルダに残る作業の跡（作業ツリー・手元の Branch・GitHub の Branch・`.cache/` の物）を数えて一覧のファイルに
書き、 人が一覧から名指しした作業ツリーと手元の Branch だけを消す。

    python3 scripts/ci/case_cleanup.py <案件のフォルダ>                        # 一覧にする（何も消さない）
    python3 scripts/ci/case_cleanup.py <案件のフォルダ> --remove <名前> ...     # 名指しした物を消す（何度でも）
    python3 scripts/ci/case_cleanup.py <案件のフォルダ> --out <ファイル>        # 一覧を書く所を替える

なぜ要るのか。 案件のフォルダに、 merge した・取りやめた作業ツリーと Branch が残り、 消してよいかをセッションごとに
手で確かめていた（development-docs #958）。 開発の標準の 4 章「片付け」の週 1 回の一覧を、 この道具で作る（#402）。
`.cache/` の片付けは今までどおり `case_cache.py` が受け持ち、 この道具はそれを見るだけで流して数を出す。

見るもの:

  1. **Repository**。 案件のフォルダの直下の dir のうち `.git` を持つ物（clone と作業ツリー）から、 git の共通の dir
     ごとに Repository を集める。 下の「見ない置き場」の名前の dir は、 中を見ない（`.git` も探さない）。 symlink は
     辿らない。 直下の clone を「案件のフォルダの clone」、 直下の作業ツリーの持ち主で外にある clone を「外の clone」と呼ぶ
  2. **作業ツリー**（`git worktree list`）。 案件のフォルダの中の作業ツリーを、 Branch の Pull Request の状態（merge
     済み・閉じた・開いている・無い・読めない）・commit していない変更と Git の外の物（追跡していない物・無視された物）
     の数・push の状態とともに並べる。 push の状態は、 Branch の先が Pull Request の head か、 その祖先なら「push
     済み」とする（merge の後は GitHub の Branch が消えるので、 手元の remote の Branch とは比べない）。 clone
     そのもの（main の作業ツリー）は数えない。 案件のフォルダの clone の、 案件のフォルダの外の作業ツリーと、 見ない置き場・clone の中の作業ツリー
     （組が読む `.venvs/src/` の Core の作業ツリーなど）は、 数えるだけで名前を書かず、 中で git を流さない
  3. **手元の Branch**（案件のフォルダの clone の物）。 作業 Branch の形（`feature/`・`fix/`・`experiment/` で始まる。
     ガードの作業 Branch と同じ）の物を、 Pull Request と push の状態とともに並べる。 ほかの形の Branch（`main` など）は
     守る物として数えるだけ（名前を書かない）
  4. **GitHub の Branch**（案件のフォルダの clone の Repository。 読むだけ）。 作業 Branch の形の物を、 Pull Request の
     状態と、 Branch の先が Pull Request の head と同じかとともに並べる。 **この道具は消さない**（消すのは人）
  5. **`.cache/`**。 `case_cache.py <案件のフォルダ>` を見るだけで流し（決まりは今のまま）、 その出力を一覧に入れ、
     数を出す。 消すのは今までどおり `case_cache.py --apply`

見ない置き場（並べず・開かず・消さない）: 作業ルート（`*_data`・`*_data_try`）・`config/`・`.secrets/`・`.state/`・
`.venvs/`・`weights/`（事前学習の重み）・`wheelhouse/`・`.tools/`・`.claude/`・`.cache/`（`.cache/` は case_cache.py
が見る）。 clone（main の作業ツリー）は対象にしない（pull・Branch の切り替え・消すことをせず、 中で `git status` も
流さない）。 作業ツリーの `git status` は index を書かない形（`GIT_OPTIONAL_LOCKS=0`）で流す。

消す物（`--remove <名前>`。 名前は一覧の 1 列目。 **人が一覧から選んだ物だけを渡す。 Agent は自分で選ばない**）:

  ・作業ツリー（`wt:<案件のフォルダからの道>`）: 案件のフォルダの中にあり、 Branch の Pull Request が merge 済みか
    閉じていて（開いた Pull Request が無い）、 push 済み（上の 2）で、 commit していない変更が無く、 Git の外の物
    （追跡していない物と、 `.gitignore` で無視された物。 作業ツリーの中で組んだ渡す版など）も無く、 lock されておらず、
    dir がある物。 Git の外の物は `git status --porcelain --ignored` で数だけを見る（中は開かない）。 `git worktree
    remove` は無視された物を `--force` 無しでも消すので、 この道具が先に止める。 変更を status に出さなくする印
    （assume-unchanged・skip-worktree。 `git ls-files -v`）の付いたファイル・submodule・fsmonitor・根より下の `.git`
    という名の物（名前だけをたどる。 中は開かない）・作業ツリーだけの Git の記録（作業ツリーだけの ref・途中で止まった
    操作・作業ツリーの reflog にだけある commit。 #442）・作業ツリーごとの git dir の中の読めない物と symlink（git が黙って読み飛ばす）があるときと、 `git status` が警告（読めない dir など。 その中は
    status に出ない）を出したときも、 同じ理由で消さない（警告の文は名前が入るので出さない。 #440）。 一覧を作ってから消すまで（gh への
    問いの間）に変わりうるので、 `git worktree remove` の直前に、 作業ツリーの記録（Branch・先・lock）・dir・変更と
    Git の外の物を見直し、 何かあれば消さない（手元の Branch の「先が変わった」の見直しと同じ）。 外すのは `git
    worktree remove`（`--force` を付けないので、 変更が残れば git も断る）。 Branch は残る（下で名指しして消す）。
    外の clone の作業ツリーは、 その clone の作業ツリーの記録も外れる
  ・手元の Branch（`br:<clone の名前>:<Branch>`）: 案件のフォルダの clone の作業 Branch の形の物で、 上と同じ Pull
    Request と push の条件を満たし、 どの作業ツリーでも使っていない物。 同じ `--remove` の作業ツリーを先に外してから
    読み直し、 消す直前に Branch の先が一覧と同じかを確かめて `git branch -D` で消す（作業ツリーと Branch を一度に
    名指しできる）
  ・ほかは消さない。 GitHub の Branch（`gh:`）・作業 Branch の形でない Branch・Pull Request の無い物・開いた Pull
    Request の物・変更か Git の外の物の残る作業ツリー・push していない commit のある物・読めない物は、 理由（Git の外の
    物は数も）を一覧に書いて残し、 標準出力には理由の種類ごとの数を出す。 ガードや許可の判定で止まった消し方（作業
    Branch でない Branch の削除など）を、 この道具で回さない（人に名指しで頼む。 development-docs の開発の標準の 4 章）

名指しの承認で消す物の控えと照らし（`--count-leftovers`・`--remove-leftovers`。 #432。 development-docs#1016・#1021）。
検査の作業の場所の残りのうち、 片付けの道具（case_cache.py）が消さず、 案件の責任者が名指しして承認したときだけ Agent が
消す物を、 この道具が数えて控え、 控えと照らして消す（Agent が手で数えて照らすと、 確かめる shell 自身を process に
数える・時刻の細かさを誤るなどが入りうるため）。 利用者ごとの物で、 中を開かないとどの案件の物か分けられないので、
案件では分けない。 どちらの形も、 作業ツリー・Branch を見ず、 gh を呼ばない。

  ・前の形の検査の作業の場所: システムの一時の置き場（`TMPDIR`、 無ければ `/tmp`）の直下だけを見て（下へは降りない）、
    前の版の検査の道具が作った名前の形（`mirume-rv-` と 8 字。 `tempfile.mkdtemp` の形）の、 symlink でない本人の dir
  ・止めた検査の残り: 利用者の cache の下の `mirumeai/w/<数>` のうち、 流れている検査が無いときに、 `logs/summary.json`
    が無い、 symlink でない本人の dir（置き場の `mirumeai/`・`w/` も symlink でない本人の dir のときだけ見る）

`--count-leftovers` は、 数えて控える（何も消さない）。 控えは案件のフォルダの `.cache/rv-leftovers.txt`（本人だけが
読める 600。 case_cache.py の決まった物の並びに入れた）に、 数えた時刻・置き場・1 つずつの名前と同一性（dev・inode と、
作られた時刻〔birth〕のナノ秒の値。 birth が取れない所では ctime のナノ秒の値）を書き、 前の控えを置き換える（同じ秒に
数え直すときは、 次の秒まで待つ。 時刻で控えを見分けるため）。 Linux の Python の `os.stat` には birth が無いので
`stat -c '%.9W'` で読み、 `秒.9 桁` の形で 0 でないときだけ取れたとする（GNU の coreutils が取れない所で出す
`0.000000000` は字でなく数として 0 と読み、 ほかの作りの `stat` が出す小数の無い形・`-` も取れないと読む）。 ctime は lstat の値。 標準出力には、
前の形の物は数と数えた時刻だけ（名前は出さない）、 止めた検査の残りは数・番号（顧客の名前を含まない）・数えた時刻と、
承認の文の形を出す。 名前の形の違う物・symlink・dir でない物・ほかの利用者の物・同一性を読めない物は、 控えずに数だけを
出す。 流れている検査があるか確かめられない・あるときは、 止めた検査の残りを数えない（流れている検査の物と分けられない）。

`--remove-leftovers <数えた時刻>` は、 人が承認した物だけを消す。 渡すのは、 承認の文にある数えた時刻と、 前の形の物の数
（`--tmp <数>`。 控えの数と同じときだけ）か、 止めた検査の残りの番号（`--w <番号>`。 何度でも。 控えにある物だけ）。
**Agent は自分で選ばない**（人が承認の文に書いた時刻・数・番号だけを渡す）。 道具は次の順に確かめる。

  1. 控えが本人の普通のファイル（symlink でない）で、 この道具の控えの形で、 時刻・数・番号が渡した物と合い、 置き場が
     今と同じ。 外れたら何も消さない（控えは残す）
  2. 流れている検査が無い: 本人の `run_required_verification.py` の process（引数の道具の名前そのもので見分けるので、
     確かめる shell 自身を数えない）と、 検査の道具の錠（利用者の cache の `mirumeai/rv-locks/` の錠と、 前の版の
     `mirumeai/required-verification.lock`。 読むだけの形で開き、 待たずに共有の flock を試し、 すぐ外す。 中は読まず
     書かない）。 どちらかがある・確かめられないなら何も消さない（控えは残す。 終わってから流し直す）
  3. 控えを消す（1 回で使い切る。 この後で止まっても、 同じ控えでは消せない。 残った物は数え直して新しい承認を頼む）
  4. 承認した 1 つずつについて、 消す直前に、 流れている検査が無いこと・まだあること・symlink でない本人の dir で
     同一性が控えと同じこと・（止めた検査の残りは）`logs/summary.json` がまだ無いこと・中に本人が入れない dir・
     ほかの利用者の dir・別の file system が無いことを確かめ、 中を開かずに消す（名前の形でまとめて消さない）

消した数と、 消さなかった数（無くなっていた・同一性が変わった・止めた検査の残りでない・中に消せない物がある・消し切れ
なかった・流れている検査が始まった）を出す。

出す物と出さない物。 **作業ツリー・Branch・Repository の名前は、 一覧のファイル（本人だけが読める 600）にだけ書く。**
標準出力には数と一覧のファイルの置き場（案件のフォルダからの道）だけを出す。 一覧の名前は GitHub（Issue・Pull Request・
コメント・commit の文）・報告・引き継ぎに写さない（写すのは数だけ。 名前に顧客 Repository の名前が入りうる）。 一覧は
既定で案件のフォルダの `.cache/case-cleanup.txt`（`case_cache.py` の決まった物の並びに入れた）に書き、 前の一覧を
置き換える（`.cache/` が無ければ本人だけの 700 で作る。 `.cache/` か一覧が symlink・ほかの利用者の物なら書かない）。
`--out` は、 道（字の上の形と、 置き場のリンクを解いた形）に見ない置き場の名前（`.cache` を除く）がある所を断る。
既にあるファイルは、 頭の行がこの道具の一覧のときだけ置き換える（既定の置き場も同じ）。 一覧を書く先は、 見る・
消す前に確かめ、 使えなければ何も見ず・何も消さずに止める（書く時にも確かめ直す）。

gh は読むだけ（`gh pr list --head <Branch> --state all` と `gh api --method GET repos/<owner>/<repo>/branches`）。
git は、 `--remove` のときの `git worktree remove`・`git branch -D` のほかは読むだけ。

終了コード: 0 一覧を書いた（名指しした物をすべて消した）・控えを書いた（承認した物をすべて消した） ／ 1 名指しした物
に消さなかった物がある・`.cache/` を見られなかった・承認した物に消さなかった物がある・流れている検査があって消さなかった
／ 2 案件のフォルダが無い・引数の誤り・一覧か控えを書けない（書く先が初めから使えなければ、 何も消さない）・控えが使えない
（無い・形が違う・時刻・数・番号・置き場が合わない。 何も消さない）。

このリポジトリは **Public**。 顧客名・社内の道をここに書かない。
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import importlib.util
import io
import json
import os
import re
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# Repository の場所の git の変数を外す（hook や `git rebase -x` から流すと、 名指しした Repository でなく、 受け継いだ
# GIT_DIR の物を読み書きする。 MirumeAI/.github#292）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent


def _load_case_cache():
    """`.cache/` を見る道具（同じ置き場の case_cache.py）。"""
    if "case_cache" in sys.modules:
        return sys.modules["case_cache"]
    spec = importlib.util.spec_from_file_location("case_cache", HERE / "case_cache.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["case_cache"] = mod             # dataclass が自分の module を引くため
    spec.loader.exec_module(mod)
    return mod


CC = _load_case_cache()

#: 一覧のファイル（案件のフォルダの `.cache/` の直下。 case_cache.py の KNOWN にも入れる）
LIST_NAME = "case-cleanup.txt"
#: 一覧の頭の行の初め。 既にあるファイルは、 これで始まるときだけ置き換える
HEADER = "# 案件のフォルダの片付けの一覧（MirumeAI/.github の scripts/ci/case_cleanup.py。"
#: 並べず・開かず・消さない、 案件のフォルダの直下の名前（と、 下の終わりの形の名前）
SKIP = frozenset({".cache", ".claude", ".secrets", ".state", ".tools", ".venvs", "config", "weights", "wheelhouse"})
#: 作業ルート（`<名前>_data`・試しの `<名前>_data_try`。 試しの venv は今は案件のフォルダの外で作る〔#571〕が、 前の形の物も並べない）
SKIP_SUFFIXES = ("_data", "_data_try")
#: 作業 Branch の形（ガード `.claude/hooks/guard-main.sh` の is_work と同じ）。 これだけを消せる
WORK_BRANCH = re.compile(r"(?:feature|fix|experiment)/.+", re.S)
#: origin の URL から GitHub の Repository（owner/repo）を読む
GITHUB = re.compile(r"(?:https://(?:[^@/]+@)?github\.com/|ssh://git@github\.com/|git@github\.com:)"
                    r"(?P<slug>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?")
SHA = re.compile(r"[0-9a-f]{40}")
#: Pull Request の状態（数える順）
STATES = ("merged", "closed", "open", "none", "unknown")
LABEL = {"merged": "merge 済み", "closed": "閉じた", "open": "開いている", "none": "無い", "unknown": "読めない"}
#: 1 つの Branch の名前で読む Pull Request の数の上限（届いたら読めないとする）
PR_LIMIT = 100
GH_TIMEOUT = 60
GIT_TIMEOUT = 300

#: 名指しの承認で消す物の控え（案件のフォルダの `.cache/` の直下。 case_cache.py の KNOWN にも入れる。 #432）
NOTE_NAME = "rv-leftovers.txt"
#: 控えの頭の行の初め。 既にあるファイルは、 これで始まるときだけ置き換え・読む
NOTE_HEADER = "# 名指しの承認で消す物の控え（MirumeAI/.github の scripts/ci/case_cleanup.py。"
#: 控えのファイルの大きさの上限（これより大きければ読まない）
NOTE_MAX = 16 * 1024 * 1024
#: 前の版の検査の道具（`tempfile.mkdtemp(prefix="mirume-rv-")`。 MirumeAI/.github#424 の merge より前）が、 システムの
#: 一時の置き場の直下に作った作業の場所の名前の頭と形（形の違う物は控えない）
TMP_PREFIX = "mirume-rv-"
TMP_NAME = re.compile(r"mirume-rv-[a-z0-9_]{8}")
#: 止めた検査の残りの名前の形（`mirumeai/w/<数>`。 case_cache.py と同じ）
W_NAME = CC.WORK_PARENTS["w"]
#: 検査の道具の錠（run_required_verification.py の LOCK_ENV・SLOT_DIR と、 錠と番号札の名前。 前の版の 1 本ずつの錠は
#: 錠の置き場の親の required-verification.lock〔#371 で使わなくなった〕）
LOCK_ENV = "MIRUME_RV_LOCK_DIR"
LOCK_DIR = "rv-locks"
LOCK_NAME = re.compile(r"\.?required-verification-.*\.lock(?:\.tmp)?", re.S)
OLD_LOCK = "required-verification.lock"
#: 同一性を読む `stat` の命令を待つ秒
STAT_TIMEOUT = 60
#: 数えた時刻の形（`--remove-leftovers` に渡す。 控えに書く形と同じ）
WHEN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}")
#: 消さなかった理由の種類（出す順）
NOT_REMOVED = ("無くなっていた", "同一性が変わった", "止めた検査の残りでない", "中に消せない物がある", "消し切れなかった",
               "流れている検査が始まった")


def skipped(name: str) -> bool:
    """見ない置き場の名前か。"""
    return name in SKIP or name.endswith(SKIP_SUFFIXES)


# ------------------------------------------------------------------ git と gh
def _git(where, *args: str, stdin: "bytes | None" = None) -> "subprocess.CompletedProcess | None":
    """git を流す（index を書かない・聞き返さない）。 流せなければ None。"""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    feed = {"stdin": subprocess.DEVNULL} if stdin is None else {"input": stdin}
    try:
        return subprocess.run(["git", "-C", os.fspath(where), *args], capture_output=True, env=env,
                              timeout=GIT_TIMEOUT, **feed)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _ok(p: "subprocess.CompletedProcess | None") -> bool:
    return p is not None and p.returncode == 0


def _out(p: subprocess.CompletedProcess) -> str:
    return os.fsdecode(p.stdout)


class GitHub:
    """Pull Request と GitHub の Branch を gh で読む（読むだけ。 同じ問いは 1 回）。"""

    def __init__(self) -> None:
        self.pulls: dict = {}
        self.heads: dict = {}
        self.broken = ""                # gh が使えない理由（その後は問わない）

    def _run(self, args: list) -> "tuple[bytes | None, str]":
        if self.broken:
            return None, self.broken
        env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
        try:
            p = subprocess.run(["gh", *args], capture_output=True, env=env, stdin=subprocess.DEVNULL,
                               timeout=GH_TIMEOUT)
        except FileNotFoundError:
            self.broken = "gh が使えない（gh が無い）"
            return None, self.broken
        except subprocess.TimeoutExpired:
            return None, f"gh が {GH_TIMEOUT} 秒で答えない"
        except OSError as e:
            self.broken = f"gh が使えない（{CC._why(e)}）"
            return None, self.broken
        if p.returncode:
            # 誤りの文は出さない（Repository の名前が入る）。 種類だけにする
            err = os.fsdecode(p.stderr)
            if "auth login" in err or "authentication" in err.lower() or "HTTP 401" in err:
                self.broken = "gh が使えない（認証）"
                return None, self.broken
            if "HTTP 404" in err or "Could not resolve to a Repository" in err:
                return None, "GitHub の Repository を読めない（無いか、 読む権限が無い）"
            return None, f"gh が誤りを返した（終了コード {p.returncode}）"
        return p.stdout, ""

    def prs(self, slug: str, branch: str) -> "tuple[list | None, str]":
        """Branch の名前を head にする、 この Repository の Pull Request（番号・state・head）。"""
        key = (slug.lower(), branch)
        if key not in self.pulls:
            self.pulls[key] = self._prs(slug, branch)
        return self.pulls[key]

    def _prs(self, slug: str, branch: str) -> "tuple[list | None, str]":
        out, why = self._run(["pr", "list", "-R", slug, "--head", branch, "--state", "all", "--limit", str(PR_LIMIT),
                              "--json", "number,state,headRefOid,isCrossRepository"])
        if out is None:
            return None, why
        try:
            data = json.loads(os.fsdecode(out))
        except ValueError:
            data = None
        if not isinstance(data, list) or len(data) >= PR_LIMIT:
            return None, "gh の答えが読めない"
        prs = []
        for p in data:
            if not isinstance(p, dict) or not isinstance(p.get("isCrossRepository"), bool):
                return None, "gh の答えが読めない（Pull Request の形）"
            if p["isCrossRepository"]:
                continue                    # ほかの Repository（fork）からの Pull Request
            num, state, head = p.get("number"), p.get("state"), p.get("headRefOid")
            if (not isinstance(num, int) or isinstance(num, bool) or state not in ("OPEN", "CLOSED", "MERGED")
                    or not isinstance(head, str) or not SHA.fullmatch(head)):
                return None, "gh の答えが読めない（Pull Request の番号・state・head）"
            prs.append((num, state, head))
        return prs, ""

    def branches(self, slug: str) -> "tuple[list | None, str]":
        """GitHub の Branch（名前と先）。"""
        key = slug.lower()
        if key not in self.heads:
            self.heads[key] = self._branches(slug)
        return self.heads[key]

    def _branches(self, slug: str) -> "tuple[list | None, str]":
        out, why = self._run(["api", "--method", "GET", f"repos/{slug}/branches?per_page=100", "--paginate",
                              "--jq", ".[] | [.name, .commit.sha] | @tsv"])
        if out is None:
            return None, why
        rows = []
        for line in os.fsdecode(out).split("\n"):
            if not line:
                continue
            name, tab, sha = line.rpartition("\t")
            if not tab or not name or not SHA.fullmatch(sha):
                return None, "gh の答えが読めない（GitHub の Branch）"
            rows.append((name, sha))
        return rows, ""


def judge(prs: list, tip: str, ancestor) -> "tuple[str, str, str, str]":
    """Pull Request の状態・番号・消さない理由の種類と文（消せる形なら ""）。 開いた物があれば開いている。 merge 済みか
    閉じた物は、 Branch の先がその head かその祖先（ancestor(先, head)）なら push 済み。"""
    if not prs:
        return "none", "", "PR が無い", "Pull Request が無い（残す物が無いことを人が確かめる）"
    opened = sorted(n for n, state, _ in prs if state == "OPEN")
    if opened:
        return "open", f"#{opened[-1]}", "PR が開いている", f"Pull Request #{opened[-1]} が開いている"
    for n, state, head in sorted(prs, reverse=True):
        if head == tip or ancestor(tip, head):
            return ("merged" if state == "MERGED" else "closed"), f"#{n}", "", ""
    n, state, _ = max(prs)
    return (("merged" if state == "MERGED" else "closed"), f"#{n}", "push していない commit",
            f"Branch の先が Pull Request #{n} の head でも、 その祖先でもない（push していない commit の見込み）")


# ------------------------------------------------------------------ 見る
@dataclass
class Tree:
    path: str                       # 道（git の書いた形を字の上で整えた物。 リンクは辿らない）
    head: str
    branch: str                     # "" なら detached
    locked: bool = False
    prunable: bool = False


@dataclass
class Repo:
    probe: Path                     # 見つけた dir（git を流す所）
    common: str = ""                # git の共通の dir
    root: str = ""                  # main の作業ツリー（clone）。 bare なら ""
    branch: str = ""                # main の作業ツリーの Branch
    rel: str = ""                   # 案件のフォルダの clone なら、 その名前
    slug: str = ""                  # GitHub の owner/repo（読めなければ ""）
    trees: list = field(default_factory=list)
    error: str = ""

    def place(self) -> str:
        """git の書き込みを流す所。"""
        return self.root or self.common


@dataclass
class Item:
    kind: str                       # wt（作業ツリー）・br（手元の Branch）・gh（GitHub の Branch）
    name: str                       # 一覧の 1 列目（--remove に渡す名前）
    repo: Repo
    branch: str = ""
    tip: str = ""
    state: str = "unknown"
    pr: str = ""
    code: str = ""                  # 消さない理由の種類（"" なら消せる）
    why: str = ""                   # 消さない理由
    path: str = ""                  # 作業ツリーの道
    changes: str = ""               # 作業ツリーの変更と Git の外の物（なし・数・読めない・dir が無い）
    tracked: int = 0                # commit していない変更の数
    outer: int = 0                  # Git の外の物（追跡していない物・無視された物）の数

    def stop(self, code: str, why: str) -> None:
        if not self.code:
            self.code, self.why = code, why


@dataclass
class Scan:
    repos: list = field(default_factory=list)
    trees: list = field(default_factory=list)
    branches: list = field(default_factory=list)
    remote: list = field(default_factory=list)
    outside: int = 0                # 案件のフォルダの clone の、 外の作業ツリー
    hidden: int = 0                 # 見ない置き場・clone の中の作業ツリー
    kept_local: int = 0             # 作業 Branch の形でない手元の Branch
    kept_remote: int = 0            # 作業 Branch の形でない GitHub の Branch
    unread: list = field(default_factory=list)


def _bases(case: Path) -> list:
    """案件のフォルダの道（渡した形と、 リンクを解いた形）。"""
    return list(dict.fromkeys([os.path.normpath(os.path.abspath(case)), os.path.realpath(case)]))


def find_repos(case: Path, s: Scan) -> None:
    """案件のフォルダの直下の clone と作業ツリーから、 Repository を集める（見ない置き場の中は見ない）。"""
    try:
        names = sorted(os.listdir(case))
    except OSError as e:
        s.unread.append(f"案件のフォルダを読めない（{CC._why(e)}）")
        return
    seen: dict = {}
    for name in names:
        if skipped(name):
            continue
        p = case / name
        st = CC._lstat(p)
        if st is None or not stat.S_ISDIR(st.st_mode) or CC._lstat(p / ".git") is None:
            continue
        r = _git(p, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if not _ok(r):
            s.unread.append(f"{CC._show(name)}: git の Repository として読めない")
            continue
        common = os.path.realpath(_out(r).rstrip("\n"))
        if common not in seen:
            seen[common] = Repo(probe=p, common=common)
            s.repos.append(seen[common])
    bases = _bases(case)
    for repo in s.repos:
        read_trees(repo)
        if repo.root and os.path.dirname(repo.root) in bases:
            repo.rel = os.path.basename(repo.root)
        r = _git(repo.probe, "config", "--get", "remote.origin.url")
        m = GITHUB.fullmatch(_out(r).strip()) if _ok(r) else None
        if m and all(part.strip(".") for part in m["slug"].split("/")):
            repo.slug = m["slug"]


def read_trees(repo: Repo) -> None:
    """`git worktree list --porcelain -z` を読む。 初めの物（main の作業ツリーか bare）は trees に入れない。"""
    r = _git(repo.probe, "worktree", "list", "--porcelain", "-z")
    if not _ok(r):
        repo.error = "git worktree list を読めない"
        return
    recs, cur = [], None
    for f in r.stdout.split(b"\0"):
        if not f:
            if cur is not None:
                recs.append(cur)
            cur = None
            continue
        key, _, val = f.partition(b" ")
        if key == b"worktree":
            if cur is not None:
                recs.append(cur)
            cur = {"worktree": os.fsdecode(val)}
        elif cur is not None:
            cur[key.decode("ascii", "replace")] = os.fsdecode(val)
    if cur is not None:
        recs.append(cur)
    if not recs:
        repo.error = "git worktree list を読めない"
        return
    # 道は字の上だけで整える（見ない置き場の中の作業ツリーの道を、 realpath で辿って調べない）
    repo.root = "" if "bare" in recs[0] else os.path.normpath(recs[0]["worktree"])
    repo.branch = _local(recs[0].get("branch", ""))
    for rec in recs[1:]:
        repo.trees.append(Tree(path=os.path.normpath(rec["worktree"]), head=rec.get("HEAD", ""),
                               branch=_local(rec.get("branch", "")),
                               locked="locked" in rec, prunable="prunable" in rec))


def _under(path: str, top: str) -> str:
    """path が top の下なら top からの相対（字の上だけで比べる）、 そうでなければ ""。"""
    return path[len(top) + 1:] if path.startswith(top + os.sep) and len(path) > len(top) + 1 else ""


def _local(ref: str) -> str:
    """refs/heads/<名前> の名前（ほかの形なら ""）。"""
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ""


def locate(bases: list, path: str, clones: list) -> "tuple[str, str]":
    """作業ツリーの場所と、 案件のフォルダからの相対: in（案件のフォルダの中）・out（外）・hidden（見ない置き場か
    clone の中）。 bases は案件のフォルダの道（渡した形とリンクを解いた形）。 道は辿らない。"""
    for base in bases:
        rel = _under(path, base)
        if rel:
            break
    else:
        return "out", ""
    if skipped(rel.split(os.sep)[0]) or any(path == c or _under(path, c) for c in clones):
        return "hidden", rel
    return "in", rel


def _ancestor(repo: Repo):
    def check(a: str, b: str) -> bool:
        return bool(SHA.fullmatch(a or "")) and _ok(_git(repo.probe, "merge-base", "--is-ancestor", a, b))
    return check


def _pr_state(item: Item, gh: GitHub, ancestor) -> None:
    """Pull Request の状態を item に入れる（消さない理由も）。"""
    if not item.repo.slug:
        item.stop("PR を読めない", "origin が GitHub の Repository でない（Pull Request を読めない）")
        return
    prs, why = gh.prs(item.repo.slug, item.branch)
    if prs is None:
        item.stop("PR を読めない", f"Pull Request を読めない（{why}）")
        return
    item.state, item.pr, code, text = judge(prs, item.tip, ancestor)
    if code:
        item.stop(code, text)


def tree_item(rel: str, repo: Repo, t: Tree, gh: GitHub) -> Item:
    rel = rel.replace(os.sep, "/")
    it = Item(kind="wt", name="wt:" + CC._show(rel), repo=repo, branch=t.branch, tip=t.head, path=t.path)
    if not t.branch:
        it.stop("Branch が無い", "Branch が無い（detached）")
    else:
        _pr_state(it, gh, _ancestor(repo))
    check_tree(it, t)
    return it


def check_tree(it: Item, t: Tree) -> None:
    """lock・dir・commit していない変更と Git の外の物を見て、 item に入れる（消さない理由も）。"""
    if t.locked:
        it.stop("lock", "lock されている（git worktree lock）")
    st = CC._lstat(t.path)
    if t.prunable or st is None or not stat.S_ISDIR(st.st_mode):
        it.changes = "dir が無い"
        it.stop("dir が無い", "dir が無い（git worktree prune で外す。 この道具は外さない）")
        return
    # fsmonitor の下では status 自体が変更を見落としうるので、 status より先に見る（#440）
    f = _git(t.path, "config", "--get", "core.fsmonitor")             # 無ければ終了コード 1
    if f is None or f.returncode not in (0, 1):
        it.changes = "読めない"
        it.stop("変更を読めない", "git config を読めない")
        return
    if f.returncode == 0 and fsmonitor_on(t.path):
        it.changes = "fsmonitor 1"
        it.stop("変更を読めない", "fsmonitor 1 がある（中は開かない。 人が確かめて片付ける）")
        return
    r = _git(t.path, "status", "--porcelain", "-z", "--untracked-files=normal", "--ignored")
    if not _ok(r):
        it.changes = "読めない"
        it.stop("変更を読めない", "git status を読めない")
        return
    if r.stderr.strip():
        # 読めない dir などの中は status に出ないまま、 git worktree remove が外しかける。 警告の文（名前が入る）は出さない（#440）
        it.changes = "読めない所がある"
        it.stop("変更を読めない", "git status が警告を出した（読めない dir など。 中は開かない。 人が確かめて片付ける）")
        return
    m = _git(t.path, "ls-files", "-v", "-z")
    s = _git(t.path, "ls-files", "-s", "-z")
    if not _ok(m) or not _ok(s) or m.stderr.strip() or s.stderr.strip():
        it.changes = "読めない"
        it.stop("変更を読めない", "git ls-files を読めない")
        return
    nested = nested_git(t.path)
    if nested is None:
        it.changes = "読めない"
        it.stop("変更を読めない", "作業ツリーの形を読めない（中は開かない。 人が確かめて片付ける）")
        return
    # 読めない reflog や ref の dir は git が黙って読み飛ばすので、 作業ツリーだけの記録の前に git dir が読めるかを見る（#442）
    gd = _git(t.path, "rev-parse", "--absolute-git-dir")
    if not _ok(gd) or gd.stderr.strip() or not _out(gd).rstrip("\n"):
        it.changes = "読めない"
        it.stop("変更を読めない", "作業ツリーの git dir を読めない（人が確かめて片付ける）")
        return
    if unreadable_in(_out(gd).rstrip("\n")):
        it.changes = "読めない所がある"
        it.stop("変更を読めない", "作業ツリーの git dir に読めない物か symlink がある（読めない reflog や ref は git が黙って読み飛ばす。"
                " 中は開かない。 人が確かめて片付ける）")
        return
    records = worktree_records(t.path)
    if records is None:
        it.changes = "読めない"
        it.stop("変更を読めない", "作業ツリーの Git の記録を読めない（人が確かめて片付ける）")
        return
    wrefs, ops, lost = records
    tracked, untracked, ignored = status_counts(r.stdout)
    hidden = hidden_marks(m.stdout)
    links = sum(1 for x in s.stdout.split(b"\0") if x.startswith(b"160000 "))
    it.tracked, it.outer = tracked + hidden + wrefs + ops + lost, untracked + ignored
    found = [f"{what} {n}" for what, n in (("commit していない変更", tracked), ("追跡していない物", untracked),
                                           ("無視された物", ignored), ("status に出ない印の付いたファイル", hidden),
                                           ("submodule", links), ("入れ子の .git", int(nested)),
                                           ("作業ツリーだけの ref", wrefs), ("途中で止まった git の操作", ops),
                                           ("作業ツリーの reflog にだけある commit", lost)) if n]
    it.changes = "・".join(found) or "なし"
    if found:
        # git worktree remove は、 無視された物（.gitignore で外した物）・変更を status に出さなくする印
        # （assume-unchanged・skip-worktree）の付いたファイルの変更・初期化していない submodule の dir の物・Git が
        # Repository と見なさない入れ子の .git を、 --force が無くても消す。 どれも中は開かない（#440）
        it.stop("変更が残る" if (tracked or hidden or wrefs or ops or lost) else
                "Git の外の物が残る" if (untracked or ignored) else "変更を読めない",
                f"{it.changes} がある（中は開かない。 人が確かめて片付ける）")


# 途中で止まった git の操作の印（作業ツリーごとの git dir に置かれ、 `git worktree remove` が消す。 #442）
IN_PROGRESS = ("rebase-apply", "rebase-merge", "MERGE_HEAD", "MERGE_AUTOSTASH", "CHERRY_PICK_HEAD", "REVERT_HEAD",
               "BISECT_START", "BISECT_LOG", "sequencer", "NOTES_MERGE_PARTIAL", "NOTES_MERGE_REF")


def fsmonitor_on(path: str) -> bool:
    """core.fsmonitor があるとき、 fsmonitor を使うか。 git と同じく真偽で読み（`config --get --type=bool`）、 `false`
    と読めたときだけ False。 真偽で読めない値（hook の道）と、 値の無い形（真）は使う（#442）。"""
    b = _git(path, "config", "--get", "--type=bool", "core.fsmonitor")
    return not _ok(b) or bool(b.stderr.strip()) or _out(b).strip() != "false"


def worktree_records(path: str) -> "tuple[int, int, int] | None":
    """作業ツリーだけが持つ Git の記録を数える（#442）: 作業ツリーだけの ref（refs/worktree・refs/bisect・refs/rewritten）・途中で
    止まった操作の印・作業ツリーの HEAD の reflog にだけあり、 ref からも Branch の reflog からも辿れない commit
    （detached HEAD で作り、 Branch に戻った後の物。 amend や reset の前の commit は Branch の reflog に残るので数えない。
    Branch の reflog と ref から辿れる祖先も数えない。 手の手順〔development-docs の §7〕と同じ読み）。
    どれも `git worktree remove` が消し、 外すとどこからも辿れなくなる。 読めなければ None。"""
    refs = _git(path, "for-each-ref", "--format=%(refname)", "refs/worktree", "refs/bisect", "refs/rewritten")
    gp = _git(path, "rev-parse", *[a for p in IN_PROGRESS for a in ("--git-path", p)])
    head = _git(path, "log", "-g", "--format=%H", "HEAD")
    heads = _git(path, "for-each-ref", "--format=%(refname)", "refs/heads")
    if not all(_ok(x) and not x.stderr.strip() for x in (refs, gp, heads, head)):
        return None
    marks = _out(gp).splitlines()
    if len(marks) != len(IN_PROGRESS):
        return None
    wrefs = len(_out(refs).split())
    ops = sum(1 for p in marks if os.path.lexists(os.path.join(path, p)))
    seen, names = set(_out(head).split()), _out(heads).split()
    if not seen:
        return wrefs, ops, 0
    every = _git(path, "for-each-ref", "--format=%(objectname)")
    if not _ok(every) or every.stderr.strip():
        return None
    kept = set(_out(every).split())
    if names:
        # reflog の無い Branch は、 git が何も出さずに終了コード 0 で返す。 読めなければ止まる
        b = _git(path, "log", "-g", "--format=%H", "--stdin", stdin=b"".join(os.fsencode(n) + b"\n" for n in names))
        if not _ok(b) or b.stderr.strip():
            return None
        kept |= set(_out(b).split())
    # Branch の reflog と ref の祖先も除く（それらは作業ツリーを外しても残る）。 --not を使わず、 全部を標準入力で渡す
    feed = "".join(f"{c}\n" for c in sorted(seen)) + "".join(f"^{c}\n" for c in sorted(kept))
    r = _git(path, "rev-list", "--count", "--ignore-missing", "--stdin", stdin=feed.encode())
    if not _ok(r) or r.stderr.strip() or not _out(r).strip().isdigit():
        return None
    return wrefs, ops, int(_out(r).strip())


def nested_git(root: str) -> "bool | None":
    """作業ツリーの根より下に `.git` という名の物があるか（名前だけをたどる。 中は開かず、 symlink はたどらない）。
    たどれない dir があれば None。"""
    todo = [root]
    while todo:
        d = todo.pop()
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    if e.name.lower() == ".git":                       # core.ignorecase の下の .GIT なども（#442）
                        if d != root or e.name != ".git":
                            return True
                        continue
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
        except OSError:
            return None
    return False


def unreadable_in(root: str) -> bool:
    """作業ツリーごとの git dir の中に、 読めない物（読めないファイル・入れない dir）か symlink があるか（#442）。
    読めない reflog や ref の dir は、 git が終了コード 0 で黙って読み飛ばすので、 ほかの確かめに出ない。 git は
    この dir に symlink を作らず、 symlink の先の読めない物も同じく読み飛ばすので、 symlink があれば止まる。
    中は開かず、 symlink はたどらない。"""
    todo = [root]
    while todo:
        d = todo.pop()
        if not os.access(d, os.R_OK | os.X_OK):
            return True
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    if e.is_symlink():
                        return True
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                    elif not os.access(e.path, os.R_OK):
                        return True
        except OSError:
            return True
    return False


def hidden_marks(data: bytes) -> int:
    """`git ls-files -v -z` のうち、 変更を status に出さなくする印（assume-unchanged は小文字・skip-worktree は S）の
    付いたファイルの数。"""
    return sum(1 for f in data.split(b"\0") if f[1:2] == b" " and (f[:1] == b"S" or f[:1].islower()))


def status_counts(data: bytes) -> "tuple[int, int, int]":
    """`git status --porcelain -z --ignored` の、 commit していない変更・追跡していない物・無視された物の数
    （dir ごと無視・追跡していない物は 1 つに数える）。"""
    tracked = untracked = ignored = 0
    fields = data.split(b"\0")
    i = 0
    while i < len(fields):
        f = fields[i]
        i += 1
        if len(f) < 4:
            continue
        xy = f[:2]
        if xy == b"??":
            untracked += 1
        elif xy == b"!!":
            ignored += 1
        else:
            tracked += 1
            if b"R" in xy or b"C" in xy:
                i += 1                  # 名前を変えた物は、 次の欄が元の道
    return tracked, untracked, ignored


def scan(case: Path, gh: GitHub) -> Scan:
    """作業ツリー・手元の Branch・GitHub の Branch を見る（何も変えない）。"""
    s = Scan()
    find_repos(case, s)
    bases = _bases(case)
    clones = [r.root for r in s.repos if r.rel]
    remote_seen = set()
    for repo in s.repos:
        if repo.error:
            s.unread.append(f"{CC._show(repo.rel or repo.probe.name)}: {repo.error}")
            continue
        used = {}                       # Branch → 使っている作業ツリー
        for t in repo.trees:
            place, rel = locate(bases, t.path, clones)
            if place == "in":
                it = tree_item(rel, repo, t, gh)
                s.trees.append(it)
                label = it.name
            else:
                s.outside += place == "out" and bool(repo.rel)
                s.hidden += place == "hidden"
                label = "ほかの作業ツリー（数えるだけの物）"
            if t.branch:
                used[t.branch] = label
        if not repo.rel:
            continue                    # 外の clone の Branch は、 その clone の置き場で見る
        if repo.branch:
            used.setdefault(repo.branch, "clone（main の作業ツリー）")
        local_branches(repo, used, gh, s)
        if repo.slug and repo.slug.lower() not in remote_seen:
            remote_seen.add(repo.slug.lower())
            remote_branches(repo, gh, s)
    return s


def local_branches(repo: Repo, used: dict, gh: GitHub, s: Scan) -> None:
    r = _git(repo.probe, "for-each-ref", "--format=%(objectname)%00%(refname)", "refs/heads/")
    if not _ok(r):
        s.unread.append(f"{CC._show(repo.rel)}: 手元の Branch を読めない")
        return
    for line in _out(r).split("\n"):
        sha, sep, ref = line.partition("\0")
        if not sep or not ref.startswith("refs/heads/"):
            continue
        branch = ref[len("refs/heads/"):]
        if not WORK_BRANCH.fullmatch(branch):
            s.kept_local += 1
            continue
        it = Item(kind="br", name=f"br:{CC._show(repo.rel)}:{CC._show(branch)}", repo=repo, branch=branch, tip=sha)
        _pr_state(it, gh, _ancestor(repo))
        if branch in used:
            it.stop("使っている", f"{used[branch]} が使っている（作業ツリーなら先に外す）")
        s.branches.append(it)


def remote_branches(repo: Repo, gh: GitHub, s: Scan) -> None:
    rows, why = gh.branches(repo.slug)
    if rows is None:
        s.unread.append(f"{CC._show(repo.rel)} の GitHub の Branch: {why}")
        return
    for branch, sha in rows:
        if not WORK_BRANCH.fullmatch(branch):
            s.kept_remote += 1
            continue
        it = Item(kind="gh", name=f"gh:{repo.slug}:{CC._show(branch)}", repo=repo, branch=branch, tip=sha)
        _pr_state(it, gh, lambda a, b: False)       # GitHub の Branch は、 先が Pull Request の head と同じときだけ
        s.remote.append(it)


# ------------------------------------------------------------------ 消す
def _tree_now(repo: Repo, path: str) -> "Tree | None":
    """作業ツリーの今の記録（clone の置き場で git worktree list を読み直す）。 無い・読めなければ None。"""
    now = Repo(probe=Path(repo.place()))
    read_trees(now)
    if now.error:
        return None
    return next((t for t in now.trees if t.path == path), None)


def _remove_tree(it: Item) -> "tuple[str, str]":
    """作業ツリーを外す。 (理由の種類, 理由)。 外せたら ("", "")。"""
    if it.code:
        return it.code, it.why
    # 一覧を作ってから消すまで（gh への問いの間）に、 commit・変更・Git の外の物・lock ができうる。 git worktree remove
    # は無視された物を --force 無しでも消すので、 直前に見直す（手元の Branch の「先が変わった」の見直しと同じ）
    t = _tree_now(it.repo, it.path)
    if t is None or t.branch != it.branch or t.head != it.tip:
        return "先が変わった", "作業ツリーの Branch か先が一覧を作った時と違う（消す直前の見直し。 消さない）"
    again = Item(kind="wt", name=it.name, repo=it.repo, branch=t.branch, tip=t.head, path=t.path)
    check_tree(again, t)
    if again.code:
        return again.code, f"{again.why}（消す直前の見直し）"
    r = _git(it.repo.place(), "worktree", "remove", it.path)      # --force を付けない（変更が残れば git も断る）
    if not _ok(r):
        return "git が断った", "git worktree remove が断った（変更・lock・submodule など）"
    if os.path.lexists(it.path):
        return "git が断った", "git worktree remove の後も dir が残っている"
    return "", ""


def _remove_branch(it: Item, before: Item) -> "tuple[str, str]":
    """手元の Branch を消す。 (理由の種類, 理由)。 消せたら ("", "")。"""
    if it.code:
        return it.code, it.why
    if not WORK_BRANCH.fullmatch(it.branch):        # 守り（作業 Branch でない Branch はガードが止める消し方）
        return "作業 Branch でない", "作業 Branch の形でない（消さない）"
    ref = f"refs/heads/{it.branch}"
    r = _git(it.repo.probe, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    if not _ok(r) or _out(r).strip() != before.tip or it.tip != before.tip:
        return "先が変わった", "Branch の先が一覧を作った時と違う（消さない）"
    r = _git(it.repo.place(), "branch", "-D", it.branch)
    if not _ok(r):
        return "git が断った", "git branch -D が断った（どこかの作業ツリーで使っている など）"
    if _ok(_git(it.repo.probe, "rev-parse", "--verify", "--quiet", ref)):
        return "git が断った", "git branch -D の後も Branch が残っている"
    return "", ""


def remove(case: Path, s: Scan, names: list, gh: GitHub) -> list:
    """名指しされた物を消す。 作業ツリーを先に外し、 読み直してから手元の Branch を消す。 [(名前, 種類, 理由)]
    （種類が "" なら消した）。"""
    first = {it.name: it for it in s.trees + s.branches + s.remote}
    done: dict = {}
    for name in names:
        it = first.get(name)
        if it is None:
            done[name] = ("一覧に無い", "一覧に無い名前（一覧の 1 列目をそのまま渡す。 見ない置き場・案件のフォルダの外の"
                                       "物・作業 Branch の形でない Branch は一覧に無い）")
        elif it.kind == "gh":
            done[name] = ("GitHub の Branch", "GitHub の Branch はこの道具では消さない（消すのは人）")
        elif it.kind == "wt":
            done[name] = _remove_tree(it)
    wanted = [n for n in names if n not in done]
    if wanted:
        again = {it.name: it for it in scan(case, gh).branches}
        for name in wanted:
            it = again.get(name)
            done[name] = (_remove_branch(it, first[name]) if it is not None
                          else ("先が変わった", "読み直したら手元の Branch に無い"))
    return [(n, *done[n]) for n in names]


# ------------------------------------------------------------------ 一覧
def cache_part(case: Path) -> "tuple[str, str, bool]":
    """case_cache.py を見るだけで流す。 (出力, 標準出力に出す数の文, 読めたか)。"""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = CC.main([os.fspath(case)])
    except Exception as e:      # noqa: BLE001  .cache/ を見られなくても、 ほかの一覧は書く
        return buf.getvalue(), f".cache/: case_cache.py が途中で止まった（{type(e).__name__}。 一覧のファイルを見る）", False
    text = buf.getvalue()
    m = re.search(r"^検査の記録（\.cache/rv-logs/）: 記録 (\d+)・消せる (\d+)・残す (\d+)$", text, re.M)
    notices = _block_size(text, "知らせる物")
    if rc != 0 or m is None or notices is None:
        return text, f".cache/: case_cache.py の出力を読めない（終了コード {rc}。 一覧のファイルを見る）", False
    return text, (f".cache/: 検査の記録 {m[1]}（消せる {m[2]}・残す {m[3]}）・知らせる物 {notices}"
                  "（消すのは case_cache.py --apply）"), True


def _block_size(text: str, title: str) -> "int | None":
    """case_cache.py の出力の、 見出しの下の行の数（「なし」は 0）。 見出しが無ければ None。"""
    lines = text.split("\n")
    if f"{title}:" not in lines:
        return None
    n = 0
    for ln in lines[lines.index(f"{title}:") + 1:]:
        if not ln.startswith("  "):
            break
        n += ln != "  なし" and not ln.startswith("    ")
    return n


def _states(items: list) -> str:
    return "・".join(f"{LABEL[k]} {sum(it.state == k for it in items)}" for k in STATES)


def _row(it: Item) -> str:
    cols = [it.name, f"Pull Request: {LABEL[it.state]}" + (f" {it.pr}" if it.pr else "")]
    if it.kind == "wt":
        cols += [f"Branch: {CC._show(it.branch) if it.branch else '（detached）'}", f"変更: {it.changes}"]
        if not it.repo.rel:
            cols.append("持ち主の clone は案件のフォルダの外")
    if it.kind == "gh":
        cols.append("人が消してよい候補（Branch の先が Pull Request の head と同じ）" if not it.code
                    else f"残す見込み: {it.why}")
    else:
        cols.append("消せる" if not it.code else f"消さない: {it.why}")
    return "\t".join(cols)


def render(s: Scan, cache_text: str, results: list, when: str) -> str:
    out = [f"{HEADER} {when}）",
           "# 1 列目の名前・Branch・Repository の名前を、 GitHub・報告・引き継ぎに写さない（写すのは数だけ）。",
           "# 消すのは、 人がこの一覧から名指しした物だけ: case_cleanup.py <案件のフォルダ> --remove <名前> [--remove <名前> …]",
           "# 消せるのは、 判定が「消せる」の作業ツリー（wt:）と手元の Branch（br:）だけ。 GitHub の Branch（gh:）は"
           "この道具では消さない（消すのは人）。"]
    if results:
        out += ["", "## 消した物と消さなかった物（--remove）"]
        out += [f"{CC._show(n)}\t" + ("消した" if not code else f"消さない: {why}") for n, code, why in results]
    out += ["", f"## 作業ツリー（案件のフォルダの中）: {len(s.trees)}"]
    out += [_row(it) for it in s.trees]
    out.append(f"数えるだけ（名前を書かない）: 案件のフォルダの外 {s.outside}・見ない置き場と clone の中 {s.hidden}")
    out += ["", f"## 手元の Branch（案件のフォルダの clone）: {len(s.branches)}"]
    out += [_row(it) for it in s.branches]
    out.append(f"作業 Branch の形でない Branch（守る。 数えるだけ）: {s.kept_local}")
    out += ["", f"## GitHub の Branch（読むだけ。 この道具は消さない）: {len(s.remote)}"]
    out += [_row(it) for it in s.remote]
    out.append(f"作業 Branch の形でない Branch（守る。 数えるだけ）: {s.kept_remote}")
    out += ["", "## Repository"]
    out += [f"clone: {CC._show(r.rel)}\t" + (f"GitHub: {r.slug}" if r.slug else "GitHub の Repository でない")
            for r in s.repos if r.rel]
    out.append(f"外の clone（案件のフォルダの中の作業ツリーの持ち主。 道を書かない）: {sum(not r.rel for r in s.repos)}")
    out += [f"読めない: {u}" for u in s.unread]
    out += ["", "## .cache/（case_cache.py の見るだけの出力。 消すのは case_cache.py <案件のフォルダ> --apply）",
            cache_text.rstrip("\n")]
    return "\n".join(out) + "\n"


def _in_skipped(target: Path) -> bool:
    """`--out` の道に、 見ない置き場の名前（一覧の既定の置き場の `.cache` を除く）があるか。 字の上の形を先に見て、
    当たらなければ置き場のリンクを解いた形も見る。"""
    def hit(path: str) -> bool:
        return any(part != CC.CACHE and skipped(part) for part in Path(path).parts[1:])
    return hit(os.fspath(target)) or hit(os.path.join(os.path.realpath(target.parent), target.name))


def _is_list(target: Path, header: str = HEADER) -> bool:
    """既にあるファイルが、 この道具の一覧か（控えなら header に控えの頭。 頭の行で見る。 symlink を辿らない）。"""
    head = header.encode("utf-8")
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError:
        return False
    with os.fdopen(fd, "rb") as f:
        try:
            return stat.S_ISREG(os.fstat(f.fileno()).st_mode) and f.read(len(head)) == head
        except OSError:
            return False


def check_target(target: Path, make_parent: bool, out: bool, header: str = HEADER) -> str:
    """一覧を書く先が使えるか（見る・消す前と、 書く時に確かめる）。 使えなければ理由。 make_parent なら、 置き場が
    無くてよい（書く時に本人だけの 700 で作る）。 out なら `--out` に渡された所（見ない置き場の下を断る）。 控えを書く
    ときは header に控えの頭を渡す（既にあるファイルは、 その頭のときだけ置き換える）。"""
    if out and _in_skipped(target):
        return "一覧の置き場が使えない（見ない置き場の下）"
    parent = target.parent
    if make_parent and CC._lstat(parent) is None:
        # 置き場（案件のフォルダの .cache/）は書く時に作る。 ここでは案件のフォルダに作れるかだけを見る
        if not (os.path.isdir(parent.parent) and os.access(parent.parent, os.W_OK | os.X_OK)):
            return "一覧の置き場を作れない（案件のフォルダに書く権限が無い）"
        return ""
    why = CC._own_dir(parent)
    if why:
        return f"一覧の置き場が使えない（{why}）"
    if not os.access(parent, os.W_OK | os.X_OK):
        return "一覧の置き場が使えない（書く権限が無い）"
    st = CC._lstat(target)
    if st is not None:
        why = CC._own_file(st)
        if why:
            return f"一覧のファイルが使えない（{why}）"
        if not _is_list(target, header):
            return "一覧のファイルが使えない（この道具の一覧でない。 置き換えない）"
    return ""


def write_list(target: Path, text: str, make_parent: bool, out: bool, header: str = HEADER) -> str:
    """一覧（と控え）を本人だけが読める形（600）で書き、 前の物を置き換える。 書けなければ理由。"""
    why = check_target(target, make_parent, out, header)
    if why:
        return why
    parent = target.parent
    if make_parent and CC._lstat(parent) is None:
        try:
            os.mkdir(parent, 0o700)
        except OSError as e:
            return f"一覧の置き場を作れない（{CC._why(e)}）"
        why = CC._own_dir(parent)
        if why:
            return f"一覧の置き場が使えない（{why}）"
    tmp = parent / f".{target.name}.{os.getpid()}.tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as e:
        return f"一覧を書けない（{CC._why(e)}）"
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(text)
        os.replace(tmp, target)
    except OSError as e:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        return f"一覧を書けない（{CC._why(e)}）"
    return ""


# ------------------------------------------------------------------ 名指しの承認で消す物の控え（#432）
def _ns(text: str) -> "int | None":
    """`stat` の `%.9W` の値（秒.ナノ秒）を、 ナノ秒の数にする。 この形でなければ None（取れない・読めないとして扱う）。"""
    m = re.fullmatch(r"([0-9]+)\.([0-9]{9})", text)
    return int(m[1]) * 10 ** 9 + int(m[2]) if m else None


def _stat_line(path: str) -> "str | None":
    """`stat -c '%d:%i:%.9W'` の答え（dev・inode・作られた時刻。 symlink は辿らない）。 流せなければ None。"""
    try:
        p = subprocess.run(["stat", "-c", "%d:%i:%.9W", "--", path], capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=STAT_TIMEOUT, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.fsdecode(p.stdout) if p.returncode == 0 else None


def identity(path: str) -> "list | None":
    """dir の同一性 [dev, inode, 時刻の種類, ナノ秒の値]。 名前と inode は消して作り直すと同じになりうるので、 作られた
    時刻（birth）も控え、 取れなければ ctime を控える（#432）。 秒の値では同じ秒の中で作り直した物を見分けられないので、
    ナノ秒の値で比べる。 Linux の Python の os.stat には birth が無いので、 birth だけを `stat` の命令で読み、 dev・inode・
    ctime は lstat の物を使う。 birth は `秒.9 桁` の形で 0 でないときだけ取れたとする。 取れない所の答えは `stat` の作りで
    違い、 GNU の coreutils はエラーにせずに `0.000000000` を出し（字でなく数として 0 かを見る。 development-docs#1022 の
    Reviewer B の MINOR-4）、 ほかの作り（ubuntu-26.04 の `stat` など）は小数の無い形や `-` を出す。 どれも、 `stat` を流せない
    ときも、 取れないとして ctime を使う。 `stat` の答えの dev と inode が lstat と違えば None（読む間に入れ替わった）。
    lstat できなければ None。"""
    st = CC._lstat(path)
    if st is None:
        return None
    birth = None
    line = _stat_line(path)
    fields = (line or "").rstrip("\n").split(":", 2)
    if len(fields) == 3 and all(re.fullmatch(r"[0-9]+", x) for x in fields[:2]):
        if (int(fields[0]), int(fields[1])) != (st.st_dev, st.st_ino):
            return None
        birth = _ns(fields[2])
    if birth:                                   # None（取れない形・読めない）と 0（取れない）は ctime
        return [st.st_dev, st.st_ino, "birth", birth]
    return [st.st_dev, st.st_ino, "ctime", st.st_ctime_ns]


def _lock_base() -> Path:
    """検査の道具の錠の置き場の親（run_required_verification._lock_base と同じ）。"""
    return Path(os.environ.get(LOCK_ENV) or CC._user_cache() / "mirumeai")


def locks_held() -> "tuple[int, str]":
    """検査の道具の錠のうち、 持たれている物の数と、 確かめられないときの理由（"" なら確かめた）。 錠は読むだけの形で
    開き（symlink を辿らない）、 待たずに共有の flock を試して、 取れたらすぐ外す（中は読まず、 書かない）。"""
    base = _lock_base()
    files = []
    d = base / LOCK_DIR
    why = CC._own_dir(d)
    if why and why != "無い":
        return 0, f"錠の置き場（{LOCK_DIR}/）が使えない（{why}）"
    if not why:
        try:
            files += [d / n for n in sorted(os.listdir(d)) if LOCK_NAME.fullmatch(n)]
        except OSError as e:
            return 0, f"錠の置き場を読めない（{CC._why(e)}）"
    files.append(base / OLD_LOCK)
    held = 0
    for f in files:
        try:
            fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        except FileNotFoundError:
            continue                            # 消えた番号札と、 前の版の錠の無いとき
        except OSError as e:
            return held, f"錠を開けない（{CC._why(e)}）"
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != CC._uid():
                return held, "錠が、 この利用者の普通のファイルでない"
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                held += 1
                continue
            except OSError as e:
                return held, f"錠を試せない（{CC._why(e)}）"
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
    return held, ""


def running_now() -> "tuple[bool | None, str]":
    """流れている検査があるか: 本人の run_required_verification.py の process（引数の道具の名前そのもので見分けるので、
    確かめる shell 自身を数えない。 case_cache.checks_running）と、 検査の道具の錠。 (ある・無い・確かめられない〔None〕,
    出す文)。 数だけを出し、 命令の行は出さない（ほかの案件の命令の行には案件のフォルダの道が入る）。"""
    procs = CC.checks_running()
    held, why = locks_held()
    text = (f"検査の道具の process {'あり' if procs else 'なし' if procs is False else '確かめられない'}"
            f"・持たれている錠 {held}" + (f"（{why}）" if why else ""))
    if procs or held:
        return True, text
    if procs is None or why:
        return None, text
    return False, text


def tmp_root() -> str:
    """システムの一時の置き場（`TMPDIR`、 無ければ `/tmp`）。"""
    return os.path.abspath(os.environ.get("TMPDIR") or "/tmp")


def w_root() -> str:
    """止めた検査の残りの置き場（利用者の cache の下の `mirumeai/w`）。"""
    return os.fspath(CC._user_cache() / "mirumeai" / "w")


def stopped(top: str) -> "bool | None":
    """止めた検査の残りか: `logs/summary.json` が無い（`logs/` が無いときも）。 終わった検査の物なら False、 確かめられ
    なければ None（`logs/` が symlink・dir でない・ほかの利用者の物・入れない）。 lstat だけで、 中は開かない。"""
    try:
        lst = os.lstat(os.path.join(top, "logs"))
    except FileNotFoundError:
        return True
    except OSError:
        return None
    if not stat.S_ISDIR(lst.st_mode) or lst.st_uid != CC._uid():
        return None
    try:
        os.lstat(os.path.join(top, "logs", "summary.json"))
    except FileNotFoundError:
        return True
    except OSError:
        return None
    return False


@dataclass
class Leftovers:
    when: str
    tmp_root: str
    w_root: str
    tmp: list = field(default_factory=list)     # [[名前, dev, inode, 時刻の種類, ナノ秒の値]]
    w: list = field(default_factory=list)
    tmp_odd: int = 0                # mirume-rv- で始まるが、 形の違う名前・symlink・dir でない・ほかの利用者の物
    tmp_unread: int = 0             # 同一性を読めない
    tmp_why: str = ""               # 置き場を読めない理由
    w_why: str = ""                 # 止めた検査の残りを数えなかった理由
    w_done: int = 0                 # 終わった検査の物（logs/summary.json がある）
    w_unread: int = 0               # symlink・ほかの利用者の物・止めた検査の残りか確かめられない・同一性を読めない


def count_tmp(lo: Leftovers) -> None:
    """システムの一時の置き場の直下だけを見て（下へは降りない）、 前の形の検査の作業の場所を控える。"""
    try:
        names = sorted(os.listdir(lo.tmp_root))
    except OSError as e:
        lo.tmp_why = f"システムの一時の置き場を読めない（{CC._why(e)}）"
        return
    for name in names:
        if not name.startswith(TMP_PREFIX):
            continue
        p = os.path.join(lo.tmp_root, name)
        if not TMP_NAME.fullmatch(name) or CC._own_dir(p):
            lo.tmp_odd += 1
            continue
        ident = identity(p)
        if ident is None:
            lo.tmp_unread += 1
            continue
        lo.tmp.append([name, *ident])


def count_w(lo: Leftovers) -> None:
    """利用者の cache の下の `mirumeai/w/` の直下の、 止めた検査の残りを控える（流れている検査が無いときに呼ぶ）。"""
    root = Path(lo.w_root)
    for q in (root.parent, root):
        why = CC._own_dir(q)
        if why == "無い":
            return
        if why:
            lo.w_why = f"置き場の {q.name}/ が使えない（{why}。 見ない）"
            return
    try:
        names = sorted(os.listdir(root), key=lambda n: (len(n), n))
    except OSError as e:
        lo.w_why = f"置き場を読めない（{CC._why(e)}）"
        return
    for name in names:
        if not W_NAME.fullmatch(name):
            continue
        p = os.path.join(lo.w_root, name)
        if CC._own_dir(p):
            lo.w_unread += 1
            continue
        done = stopped(p)
        if done is False:
            lo.w_done += 1
            continue
        ident = identity(p) if done else None
        if ident is None:
            lo.w_unread += 1
            continue
        lo.w.append([name, *ident])


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _note_when(target: Path) -> str:
    """今ある控えの数えた時刻（読めなければ ""）。"""
    note, _, _ = read_note(target)
    return note["when"] if note else ""


def count_leftovers(case: Path) -> int:
    """数えて控える（何も消さない）。"""
    target = case / CC.CACHE / NOTE_NAME
    why = check_target(target, make_parent=True, out=False, header=NOTE_HEADER)
    if why:
        print(f"控えを書けません（何も数えません）: {why.replace('一覧', '控え')}", file=sys.stderr)
        return 2
    when = _now()
    old = _note_when(target)
    for _ in range(30):                         # 同じ秒に数え直すときは、 次の秒まで待つ（時刻で控えを見分ける）
        if when != old:
            break
        time.sleep(0.1)
        when = _now()
    else:
        print("控えを書けません: 時刻が進みません", file=sys.stderr)
        return 2
    lo = Leftovers(when=when, tmp_root=tmp_root(), w_root=w_root())
    count_tmp(lo)
    state, running = running_now()
    if state is False:
        count_w(lo)
        again, running = running_now()          # 数える間に始まった検査の物を、 止めた検査の残りと読まない
        if again is not False:
            state, lo.w = again, []
    if state is not False:
        lo.w_why = ("流れている検査がある" if state else "流れている検査があるか確かめられない") + \
            "。 流れている検査の物と分けられない"
    note = {"when": lo.when, "tmp_root": lo.tmp_root, "w_root": lo.w_root, "tmp": lo.tmp, "w": lo.w}
    text = (f"{NOTE_HEADER} {lo.when}）\n"
            "# 名前を GitHub・報告・引き継ぎに写さない。 消すのは、 案件の責任者が数えた時刻と数（番号）を名指しして"
            "承認したときだけ（case_cleanup.py --remove-leftovers）。 1 回の消す操作で使い切る。\n"
            + json.dumps(note, ensure_ascii=False) + "\n")
    why = write_list(target, text, make_parent=True, out=False, header=NOTE_HEADER)
    if why:
        print(f"控えを書けません: {why.replace('一覧', '控え')}", file=sys.stderr)
        return 2
    numbers = [x[0] for x in lo.w]
    print("===== 名指しの承認で消す物の控え（数えて控えるだけ。 何も消さない）")
    print(f"数えた時刻: {lo.when}")
    print(f"流れている検査: {running}")
    print("前の形の検査の作業の場所（システムの一時の置き場〔TMPDIR か /tmp。 道は出さない〕の直下の本人の"
          f" {TMP_PREFIX}* の dir）: {len(lo.tmp)} 個" + (f"（{lo.tmp_why}）" if lo.tmp_why else "")
          + f"。 控えない物: 名前の形の違う物・symlink・dir でない物・ほかの利用者の物 {lo.tmp_odd}・同一性を読めない物"
          f" {lo.tmp_unread}")
    print("止めた検査の残り（利用者の cache の mirumeai/w/ の、 logs/summary.json の無い本人の dir）: "
          + (f"数えない（{lo.w_why}）" if lo.w_why else
             f"{len(lo.w)} 個" + (f"（{'・'.join('w/' + n for n in numbers)}）" if numbers else "")
             + f"。 終わった検査の物 {lo.w_done}・控えない物（symlink・ほかの利用者の物・確かめられない物） {lo.w_unread}"))
    print(f"控え: 案件のフォルダの {CC.CACHE}/{NOTE_NAME}（名前と同一性。 本人だけが読める。 中を GitHub・報告・引き継ぎに"
          "写さない）")
    if lo.tmp or lo.w:
        print("承認の文の形（Agent が示し、 案件の責任者が確かめて自分で送る。 Agent が示した文そのもの・要約・「はい」や"
              "番号だけの答えは承認に数えない）:")
        if lo.tmp:
            print(f"  システムの一時の置き場の直下の本人の `{TMP_PREFIX}*` の dir のうち、 {lo.when} に数えた {len(lo.tmp)}"
                  " 個を、 どの案件の物かを分けずに消すことを承認します")
        if lo.w:
            print(f"  利用者の cache の下の `mirumeai/w/` の {' と '.join(numbers)}〔{lo.when} に確かめた止めた検査の残り"
                  f" {len(lo.w)} 個〕を、 どの案件の物かを分けずに消すことを承認します")
        print(f"承認の後に消す: case_cleanup.py <案件のフォルダ> --remove-leftovers {lo.when}"
              + (f" --tmp {len(lo.tmp)}" if lo.tmp else "") + "".join(f" --w {n}" for n in numbers)
              + "（承認の文にある物だけを渡す）")
    else:
        print("消す物はありません")
    return 0


def _entries(raw, pattern: "re.Pattern") -> "list | None":
    """控えの 1 つの種類の並び。 形が違えば None。"""
    if not isinstance(raw, list):
        return None
    out = []
    for x in raw:
        if (not isinstance(x, list) or len(x) != 5 or not isinstance(x[0], str) or not pattern.fullmatch(x[0])
                or any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in (x[1], x[2], x[4]))
                or x[3] not in ("birth", "ctime")):
            return None
        out.append(x)
    return out if len({x[0] for x in out}) == len(out) else None


def read_note(target: Path) -> "tuple[dict | None, os.stat_result | None, str]":
    """控えを読む（symlink を辿らない）。 (控え, stat, "")、 使えなければ (None, None, 理由)。"""
    st = CC._lstat(target)
    why = CC._own_file(st)
    if why:
        return None, None, "控えが無い" if why == "無い" else f"控えが使えない（{why}）"
    data = CC._read_nofollow(target, NOTE_MAX)
    if data is None:
        return None, None, "控えを読めない"
    lines = data.decode("utf-8", "replace").split("\n")
    if not lines[0].startswith(NOTE_HEADER) or len(lines) < 3:
        return None, None, "控えの形でない（この道具の控えでない）"
    try:
        note = json.loads(lines[2])
    except ValueError:
        note = None
    if not isinstance(note, dict):
        return None, None, "控えの形でない（読めない）"
    tmp, w = _entries(note.get("tmp"), TMP_NAME), _entries(note.get("w"), W_NAME)
    if (not isinstance(note.get("when"), str) or not WHEN.fullmatch(note["when"]) or tmp is None or w is None
            or not all(isinstance(note.get(k), str) and os.path.isabs(note[k]) for k in ("tmp_root", "w_root"))):
        return None, None, "控えの形でない（読めない）"
    return note, st, ""


def remove_one(root: str, entry: list, w: bool) -> str:
    """控えた 1 つを消す（中は開かない）。 消せたら ""、 消さなければ理由の種類。"""
    name, ident = entry[0], entry[1:]
    p = os.path.join(root, name)
    if CC._lstat(p) is None:
        return "無くなっていた"
    if CC._own_dir(p) or identity(p) != ident:
        return "同一性が変わった"
    if w and stopped(p) is not True:
        return "止めた検査の残りでない"
    if CC.blocked(Path(p)):
        return "中に消せない物がある"
    try:
        CC._rmtree(Path(p))
    except Exception:       # noqa: BLE001  思わぬ誤りでも止まらず、 ほかの物を続けて扱う（誤りの文は道が入るので出さない）
        return "消し切れなかった"
    return "消し切れなかった" if os.path.lexists(p) else ""


def remove_leftovers(case: Path, when: str, tmp_count: "int | None", numbers: list) -> int:
    """人が承認した物だけを、 控えと照らして消す。"""
    target = case / CC.CACHE / NOTE_NAME

    def refuse(why: str, rc: int = 2) -> int:
        print(f"消しません（何も消していません）: {why}", file=sys.stderr)
        return rc
    note, st, why = read_note(target)
    if note is None:
        return refuse(f"{why}。 数え直して（--count-leftovers）、 新しい承認を頼んでください")
    if note["when"] != when:
        return refuse("控えの数えた時刻が、 渡した時刻と違います（後に数え直した控えがある・違う時刻を渡した）。"
                      " 承認の文の時刻を渡すか、 数え直して新しい承認を頼んでください")
    if tmp_count is not None and tmp_count != len(note["tmp"]):
        return refuse("前の形の検査の作業の場所の数が、 控えの数と違います（承認は控えた物にだけ効きます）")
    known = {x[0]: x for x in note["w"]}
    if any(n not in known for n in numbers):
        return refuse("止めた検査の残りの番号に、 控えに無い物があります（承認は控えた物にだけ効きます）")
    if note["tmp_root"] != tmp_root() or note["w_root"] != w_root():
        return refuse("数えた時と置き場（TMPDIR・XDG_CACHE_HOME）が違います")
    state, running = running_now()
    if state is not False:
        return refuse(f"流れている検査が{'あります' if state else 'あるか確かめられません'}（{running}）。"
                      " 終わってから流し直してください（控えは残します）", 1)
    # 控えは 1 回で使い切る（消し始める前に消す。 この後で止まっても、 同じ控えでは消せない）
    now = CC._lstat(target)
    if not CC._same(now, st):
        return refuse("控えが読んだ後に入れ替わりました")
    try:
        os.unlink(target)
    except OSError as e:
        return refuse(f"控えを使い切れません（{CC._why(e)}）")
    todo = ([(note["tmp_root"], x, False) for x in note["tmp"]] if tmp_count is not None else []) + \
        [(note["w_root"], known[n], True) for n in numbers]
    counts = {k: 0 for k in NOT_REMOVED}
    gone = {"tmp": 0, "w": 0}
    for root, entry, w in todo:
        if w and any(CC._own_dir(q) for q in (Path(root).parent, Path(root))):
            counts["同一性が変わった"] += 1     # 置き場の mirumeai/・w/ が symlink・ほかの利用者の物になった
            continue
        state, _ = running_now()
        why = "流れている検査が始まった" if state is not False else remove_one(root, entry, w)
        if why:
            counts[why] += 1
        else:
            gone["w" if w else "tmp"] += 1
    left = sum(counts.values())
    print("===== 名指しの承認で消す物（控えで消す。 控えは使い切った）")
    print(f"数えた時刻: {when}")
    print(f"消した物: 前の形の検査の作業の場所 {gone['tmp']}・止めた検査の残り {gone['w']}")
    print(f"消さなかった物: {left}" + (f"（{'・'.join(f'{k} {v}' for k, v in counts.items() if v)}）" if left else ""))
    if left:
        print("残った物は、 数え直して（--count-leftovers）、 新しい承認を頼んでください")
    return 1 if left else 0


def _kinds(rows: list) -> str:
    counts: dict = {}
    for _, code, _ in rows:
        counts[code] = counts.get(code, 0) + 1
    return "・".join(f"{k} {v}" for k, v in counts.items())


def main(argv: "list | None" = None) -> int:
    ap = argparse.ArgumentParser(description="案件のフォルダの作業ツリー・Branch・cache を数えて一覧にし、"
                                             " 人が名指しした物だけを消す（既定は一覧だけ）")
    ap.add_argument("case", help="案件のフォルダ")
    ap.add_argument("--remove", action="append", default=[], metavar="名前",
                    help="一覧の 1 列目の名前（wt:・br:）を名指しして消す（何度でも。 人が一覧から選んだ物だけ）")
    ap.add_argument("--out", metavar="ファイル",
                    help=f"一覧を書くファイル（既定は案件のフォルダの {CC.CACHE}/{LIST_NAME}。 置き場は本人の dir）")
    ap.add_argument("--count-leftovers", action="store_true",
                    help="名指しの承認で消す検査の作業の場所の残りを数えて控える（何も消さない。 #432）")
    ap.add_argument("--remove-leftovers", metavar="数えた時刻",
                    help="控えと照らして、 人が承認した物だけを消す（--tmp か --w と一緒に。 承認の文の時刻を渡す）")
    ap.add_argument("--tmp", metavar="数", help="承認した前の形の検査の作業の場所の数（控えの数と同じときだけ消す）")
    ap.add_argument("--w", action="append", default=[], metavar="番号",
                    help="承認した止めた検査の残りの番号（何度でも。 控えにある物だけ）")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if any(not n for n in a.remove):
        print("引数の誤り: --remove には一覧の 1 列目の名前を渡してください", file=sys.stderr)
        return 2
    leftovers = a.count_leftovers or a.remove_leftovers is not None
    if leftovers and (a.remove or a.out):
        print("引数の誤り: --count-leftovers・--remove-leftovers は --remove・--out と一緒に渡せません", file=sys.stderr)
        return 2
    if a.count_leftovers and a.remove_leftovers is not None:
        print("引数の誤り: --count-leftovers と --remove-leftovers は一緒に渡せません", file=sys.stderr)
        return 2
    if (a.tmp is not None or a.w) and a.remove_leftovers is None:
        print("引数の誤り: --tmp・--w は --remove-leftovers と一緒に渡します", file=sys.stderr)
        return 2
    if a.remove_leftovers is not None:
        if not WHEN.fullmatch(a.remove_leftovers):
            print("引数の誤り: --remove-leftovers には控えの数えた時刻（--count-leftovers が出した形）を渡してください",
                  file=sys.stderr)
            return 2
        if a.tmp is None and not a.w:
            print("引数の誤り: --remove-leftovers には、 承認した数（--tmp）か番号（--w）を渡してください", file=sys.stderr)
            return 2
        if a.tmp is not None and not re.fullmatch(r"[1-9][0-9]{0,8}", a.tmp):
            print("引数の誤り: --tmp には承認した数（1 以上）を渡してください", file=sys.stderr)
            return 2
        if any(not W_NAME.fullmatch(n) for n in a.w):
            print("引数の誤り: --w には止めた検査の残りの番号を渡してください", file=sys.stderr)
            return 2
    case = Path(os.path.abspath(a.case))
    if not case.is_dir():
        print("案件のフォルダがありません（dir でない。 渡した道を確かめてください）", file=sys.stderr)
        return 2
    if a.count_leftovers:
        return count_leftovers(case)
    if a.remove_leftovers is not None:
        return remove_leftovers(case, a.remove_leftovers, int(a.tmp) if a.tmp is not None else None,
                                list(dict.fromkeys(a.w)))
    target = Path(os.path.abspath(a.out)) if a.out else case / CC.CACHE / LIST_NAME
    why = check_target(target, make_parent=not a.out, out=bool(a.out))
    if why:
        # 消した後で書けないと気づかないよう、 見る・消す前に止める
        print(f"一覧を書けません（何も見ず、 何も消しません）: {why}", file=sys.stderr)
        return 2
    names = list(dict.fromkeys(a.remove))
    gh = GitHub()
    s = scan(case, gh)
    results = []
    if names:
        results = remove(case, s, names, gh)
        s = scan(case, gh)
    cache_text, cache_line, cache_ok = cache_part(case)
    when = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    why = write_list(target, render(s, cache_text, results, when), make_parent=not a.out, out=bool(a.out))

    print(f"===== 案件のフォルダの片付けの一覧（{'--remove' if names else '見るだけ'}。 名前は一覧のファイルにだけ書く）")
    dirty, outer = sum(i.tracked > 0 for i in s.trees), sum(i.outer > 0 for i in s.trees)
    print(f"作業ツリー: {len(s.trees)}（Pull Request が {_states(s.trees)}）・消せる {sum(not i.code for i in s.trees)}"
          f"・変更の残る {dirty}・Git の外の物の残る {outer}。"
          f" 数えるだけ: 案件のフォルダの外 {s.outside}・見ない置き場と clone の中 {s.hidden}")
    print(f"手元の Branch: {len(s.branches)}（Pull Request が {_states(s.branches)}）・消せる "
          f"{sum(not i.code for i in s.branches)}。 作業 Branch の形でない {s.kept_local}")
    print(f"GitHub の Branch: {len(s.remote)}（Pull Request が {_states(s.remote)}）・人が消してよい候補 "
          f"{sum(not i.code for i in s.remote)}（この道具は消さない）。 作業 Branch の形でない {s.kept_remote}")
    print(f"Repository: 案件のフォルダの clone {sum(bool(r.rel) for r in s.repos)}・外の clone "
          f"{sum(not r.rel for r in s.repos)}・読めない物 {len(s.unread)}")
    print(cache_line)
    refused = [r for r in results if r[1]]
    if names:
        gone = [r for r in results if not r[1]]
        print(f"消した物: 作業ツリー {sum(n.startswith('wt:') for n, _, _ in gone)}・手元の Branch "
              f"{sum(n.startswith('br:') for n, _, _ in gone)} ／ 消さなかった物 {len(refused)}"
              + (f"（{_kinds(refused)}。 理由は一覧のファイル）" if refused else ""))
    if why:
        print(f"一覧を書けませんでした: {why}", file=sys.stderr)
        return 2
    print("一覧: " + (f"案件のフォルダの {CC.CACHE}/{LIST_NAME}" if not a.out else "--out に渡したファイル")
          + "（名前を GitHub・報告・引き継ぎに写さない。 写すのは数だけ）")
    return 1 if refused or not cache_ok else 0


if __name__ == "__main__":
    sys.exit(main())
