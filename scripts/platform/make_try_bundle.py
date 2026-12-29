#!/usr/bin/env python3
"""Release していない Core の commit から、 プラットフォームの試しの venv に入れる「試しの束」を作る（MirumeAI/.github#470）。

**プラットフォームのセッションの道具。** 共通ルールの clone の隣（`~/MirumeAI/`）の Core の作業ツリーで、 試す commit から
Core の wheel を 1 つ作り、 記録（`try.json`）と `SHA256SUMS` を付けた束を `--out` の下に作る（2026-12-17 の利用者の決定
1-B・3-A）。 試しの venv は、 プラットフォームのセッションだけが、 案件のフォルダの外の試しの置き場
（`~/.cache/mirumeai/try/<作業の名前>/`）に作る（MirumeAI/development-docs#1209 の 2026-12-21 の利用者の決定 1-a。 #571）。
束をその置き場へ写すのもプラットフォームのセッションで、 開発の venv の道具（`dev/make_venvs.py --try`）が、 この道具が
出す `SHA256SUMS` の sha256（錨）と照らしてから写す（決定 2-A・4-A。 写す側は MirumeAI/.github#470 の 2 本目）。 案件の
フォルダへは写さない。 決まりの正本は MirumeAI/development-docs の
`03_customer_development/customer_repository_structure.md` の「プラットフォームの試しの venv」と、
`01_getting_started/development_standard.md` の 1 章の置き場。

    python3 -I -B scripts/platform/make_try_bundle.py --tree ~/MirumeAI/<Core>-<Issue 番号> --commit <40 桁>
        --out ~/MirumeAI/try-bundles [--python <Python の道>]

**機体へは配らない。** 試しの束は開発の機体の試しの venv だけで使い、 据え付けた機体と顧客に見せる機体へ出さない。
`release.json` を置かないので、 据え付けの道具（`deploy/bundle/install_venvs.py` の `check_bundle`）は試しの束を受けない。

作る前の照らし（どれか 1 つでも外れたら、 何も作らずに止める。 終了コード 1）:
  - `--commit` が 40 桁の小文字の 16 進
  - `--tree` が `~/MirumeAI/` の直下の Git の作業ツリーの根（リンクでない）で、 origin の URL（`insteadOf` を当てた後の物。
    全部）が `MirumeAI/GDM-inspection` か `MirumeAI/GDM-inspection-engine` の 1 つを指す（Core はこれで決める。 CORES）
  - `--tree` の HEAD が `--commit` で、 追跡しているファイルに commit していない変更が無い
  - `--commit` が origin の Branch（`refs/remotes/origin/` の下）のどれかにある（取りに行かない。 無ければ止める）
  - `--commit` が Release のタグ（`vX.Y.Z` の形のタグ）の commit でない（Release した版は Release の束を使う）
  - `--commit` のいちばん近い祖先の `vX.Y.Z` のタグが 1 つに決まり（ほかのどの候補の祖先でもない候補の commit が 1 つで、
    そこにある `vX.Y.Z` のタグが 1 つ）、 注釈つきのタグで、 origin の main の `releases/<タグ>.json` が在り、 その
    `tag`・`version`・`commit`（タグの commit）・`tag_object`（タグの物）が同じで、 `sha256sums_sha256`・`wheel_sha256` が
    64 桁（依存は、 この祖先の Product Release の束から入れる。 記録の `base`）
  - 組み立ての道具の版を固定したファイルが commit に在り、 どの行も `名前==版`（撮像側は `requirements-build.txt`、 判定側は
    `scripts/release_env/pip-constraints.txt` から `nuitka` を除いた物）。 Core の組み立ての道具（撮像側の
    `scripts/build_wheel.py`）が commit に在る。 判定側は、 commit の `src/` と組み立てに読むファイルにリンクと submodule が無い
  - 撮像側: commit の `gdm_inspection.lock.json` が、 撮像側の `scripts/check_gdm_lock.py` の `load_lock` と同じ決まりに合い
    （GDM の節は新しい名前 `gdm_inspection` を先に、 無ければ前の名前 `pdm` を読む。 両方あって中身が違えば止める）、 前の名前の
    `pdm.lock.json` が無く、 `docs/env_names.tsv` が在る。 判定側の約束の配布物の置き場 `gdm_inspection_contract/` が commit に
    在れば（MirumeAI/GDM-inspection-engine#1308 の後の撮像側。 #692）、 dir で、 hash つきの一覧 `requirements.txt` と、 そこに
    書いた wheel 1 つだけの普通のファイル（リンクでない）で、 一覧が撮像側の `scripts/gdm_contract.py` と同じ決まりの 1 行・版が
    lock の GDM の版と同じ・wheel の sha256 が一覧と同じ（無ければ今のまま）
  - 組み立ての Python の版が決まる（MirumeAI/.github#632・MirumeAI/development-docs#1073 の段 1）: 判定側は、 祖先の Release の
    記録（`releases/<タグ>.json`）の `build.python` と本体の wheel の札（cpXY-cpXY。 `build.python` の無い前の記録は札だけ）。
    撮像側は、 commit の lock が選ぶ判定側の wheel の札（祖先の撮像側の Release の記録の `build.python` があれば同じでなければ
    止める。 依存は祖先の束から入れるので、 版が違うと試しの venv を組めない）。 受ける版は 3.12（`PYTHONS`。 3.10 は段 6〔#765〕で外した）
  - 判定側の commit の依存の lock（`requirements-lock.txt`。 MirumeAI/.github#642）: lock に書いた wheel の CPython の版に縛られた
    abi の札（cpXY）が 2 つ以上の版なら止める。 1 つの版で、 それが祖先の Release の版と違えば（例: 3.12 に移した commit と 3.10 の
    祖先の Release）、 組み立ての Python はその版にし、 依存を commit の lock から取って束に載せる（下の「依存を載せる」。 祖先の
    束の依存は使わない）。 lock が無い・札が無い・祖先と同じ版なら今までのまま（依存は載せない）。 依存を載せるときは、 lock が
    判定側の lock の道具（`scripts/update_requirements_lock.py`）の書く形（`#` の注・空行・https の取り先の行と、 `# <wheel の
    名前>`・`<名前>==<版> \\`・`    --hash=sha256:<64 桁>` の組。 組の名前と版が wheel の名前と同じで、 同じ名前が 2 度出ない）
    でなければ止める。 撮像側は lock を読まない（撮像側の版の移りは段 3 で決める）
  - `--python` がその版（渡さなければ PATH の `python<版>`。 例: python3.12。 無ければ、 何を入れればよいかを出して止める。
    この道具は Python を入れない）
  - `--out` が `--tree` の中でなく、 Git の作業ツリーの中でなく、 家の下なら `~/MirumeAI/` の下（案件のフォルダに書かない）。
    出す所 `--out/<Core>-<12 桁>` がまだ無い
  - この道具が、 置き場の Git の HEAD の中身と同じ（記録の `build.tool_commit` を正しくするため）

作り方（一時の dir の中で作り、 終わったら一時の dir を消す）:
  - 組み立ての venv を `--python` で作り、 固定した道具を index から入れる（`--isolated`・`--only-binary=:all:`。 pip の
    環境変数と設定のファイルを読まない。 依存と Core は入れない）
  - 撮像側: commit の木の `scripts/build_wheel.py` をそのまま流す（追跡しているファイルだけを写し、 中身を照らして作る）
  - 判定側: commit の木を `git archive` で写し（`build_release.sh` の `SKIP_NUITKA=1` の形と同じく
    `src/mirumeai_gdm_inspection/cli/compile.py` を除く）、 `python -m build --wheel --no-isolation` で純な wheel を作る
    （Nuitka で組まない。 決定 1-B。 Nuitka の形は Release の組み立てで確かめる）
  - 作った wheel を照らす: 1 つだけ・名前が Core の配布物の名前・CPython の版に縛られた abi の札（cpXY）なら組み立ての版・
    `METADATA` の Name と Version が名前と同じ・中身が Core の
    名前空間の下と `<名前>-<版>.dist-info/` の下だけ・名前空間の下のどのファイルも commit の木の同じ道のファイルとバイトまで
    同じ（組んだ物・作業ツリーの物が入らない。 記録の `build.compiled` が false）
  - 依存を載せる（判定側の lock の版が祖先と違うときだけ。 #642）: 組み立ての venv の pip で、 commit の lock を
    `pip download --require-hashes --no-deps --only-binary=:all:` で取る（`--isolated`。 判定側の束の組み立て
    `build_release.sh` が依存を取る形と同じ。 取り先は lock の取り先の行）。 取った物が lock の組と 1 対 1（ファイルの名前と
    sha256。 余分・足りない・wheel でない物を断る）で、 abi の札に別の版の物が無いことを照らす

出す物（`--out/<Core>-<commit の 12 桁>/`。 書き込みの権限を外す。 消すときは、 プラットフォームのセッションが権限を戻して消す）:
  wheelhouse/<Core の wheel>   試す commit から作った物だけ（依存は入れない）
  try.json                     記録（下）
  gdm_inspection.lock.json     撮像側だけ。 commit の木の物の写し（組合せの正本）
  docs/env_names.tsv           撮像側だけ。 commit の木の物の写し（Release の束と同じ物）
  gdm_inspection_contract/     約束の配布物を載せた撮像側の束だけ（commit に置き場があるとき）。 commit の木の一覧
                               `requirements.txt` と wheel 1 つの写し（#692）
  requirements-lock.txt        依存を載せた判定側の束だけ。 commit の木の lock の写し
  deps/<依存の wheel>          依存を載せた判定側の束だけ。 lock の組の wheel（lock と 1 対 1）
  README.md                    束の説明（開発の機体の試しの venv だけで使う）
  SHA256SUMS                   SHA256SUMS のほかの全部（`<sha256>  <道>`。 try.json も載る）

try.json: `schema_version`（1。 依存を載せた束は 2、 約束の配布物を載せた撮像側の束は 3）・`kind`（`try`）・`core`（CORES の値）・`repository`・`commit`・`tree`
（40 桁）・`version`・`wheel`・`wheel_sha256`・`base`（`tag`・`commit`・`sha256sums_sha256`・`wheel_sha256`・`ahead`〔祖先の
タグの commit から試す commit までの commit の数。 1 以上〕）・撮像側だけ `gdm_lock`（lock の GDM の節）・依存を載せた束だけ
`deps`（`lock`〔`requirements-lock.txt`〕・`lock_sha256`・`python`〔lock の版の X.Y〕・`wheels`〔組の数〕。 開発の venv の道具の
`--try` は、 判定の venv の依存を祖先の束でなくここから入れ、 venv の Python をこの版にする。 祖先の束〔`base`〕は組合せの照らしに
使う）・約束の配布物を載せた撮像側の束だけ `gdm_contract`（一覧の `wheel`・`version`・`wheel_sha256`。 開発の venv の道具の
`--try` は、 2 つの venv にこの wheel を一覧の hash で入れ、 祖先の束の lock の同じ名前の行は使わない。 #692）・`build`（`tool`・`tool_commit`・`core_tool`・`core_tool_blob`・`compiled`〔false〕・`python`・`built_at`）。 形の版を
分けるのは、 `deps`・`gdm_contract` を読まない前の道具が、 依存を祖先の束から入れずに・約束の配布物を入れずに断るため。

標準出力は次の 3 行だけ（顧客の名前を含まない。 Core の Issue のコメントに写して残し、 試しの venv を作るときに開発の
venv の道具の `--try-sums` に渡す）。 進みと大きさは
標準エラーに出す。

    try_bundle=<Core>-<commit の 12 桁>
    commit=<40 桁>
    sha256sums_sha256=<束の SHA256SUMS の sha256>

**しないこと**: 案件のフォルダを読む・書く、 Core の clone と作業ツリーの checkout を動かす、 取りに行く（fetch）、 タグを打つ、
GitHub に書く。 index から取るのは、 組み立ての venv に入れる固定した道具と、 依存を載せるときの commit の lock の依存（hash で
照らす）だけ（Core の名前は取らない）。 Core の木の組み立ての
道具（撮像側の `scripts/build_wheel.py` と、 判定側の `setup.py`・`pyproject.toml` を読む setuptools）は Core のコードとして
流れる（中身を読んでから流す。 箱ではない）。

終了コード: 0 作った ／ 1 照らしで止めた・作れない ／ 2 引数の誤り。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve()
#: この道具の置き場の Git の根からの道（記録の `build.tool`）
TOOL = "scripts/platform/make_try_bundle.py"
#: 共通ルールの clone の隣（プラットフォームのセッションが Core の clone と作業ツリーを置く所）と家
HOME = Path.home()
PLATFORM_ROOT = HOME / "MirumeAI"
ORG = "MirumeAI"

#: Core（開発の venv の道具の CORES の値。 clone の名前）ごとの決まり
CORES = {
    "GDM-inspection-engine": {
        "key": "gdm_inspection_engine", "dist": "mirumeai-gdm-inspection-engine",
        "package": "mirumeai_gdm_inspection_engine", "src": "",
        "pins": "requirements-build.txt", "core_tool": "scripts/build_wheel.py", "skip_pins": (),
    },
    "GDM-inspection": {
        "key": "gdm_inspection", "dist": "mirumeai-gdm-inspection",
        "package": "mirumeai_gdm_inspection", "src": "src/",
        "pins": "scripts/release_env/pip-constraints.txt", "core_tool": "scripts/release_env/pip-constraints.txt",
        "skip_pins": ("nuitka",),
    },
}
ENGINE, GDM = "GDM-inspection-engine", "GDM-inspection"
#: 判定側の組み立てで写しから除く物（`build_release.sh` の段 3 の後と同じ。 組み立ての時だけの道具）
GDM_DROP = ("src/mirumeai_gdm_inspection/cli/compile.py",)
#: 判定側の組み立てが読む、 `src/` の外の物（リンクと submodule が無いことを照らす）
GDM_READS = ("pyproject.toml", "setup.py", "README.md")
#: 撮像側の lock（`scripts/check_gdm_lock.py` の LOCK_NAME・OLD_LOCK_NAME・KEYS と同じ）と、 束に写す名前の一覧
LOCK_NAME, OLD_LOCK_NAME = "gdm_inspection.lock.json", "pdm.lock.json"
LOCK_KEYS = ("version", "tag", "tag_object", "commit", "wheel", "wheel_sha256", "sha256sums_sha256")
#: 撮像側の lock の中の GDM の節の名前（新しい名前 → 前の名前。 `scripts/check_gdm_lock.py` の SECTIONS と同じ）。 撮像側は
#: v0.24.0 から新しい名前で書く（MirumeAI/development-docs#1226 の表 N13）。 新しい名前を先に、 無ければ前の名前を読み、 両方
#: あって中身が違えば止める（同じ中身なら通す。 MirumeAI/.github#591）
LOCK_SECTIONS = ("gdm_inspection", "pdm")
ENV_NAMES = "docs/env_names.tsv"
#: 撮像側の lock が選べる判定側の配布物（撮像側の `gdm_internal.DISTS`）
LOCK_DISTS = ("mirumeai-gdm-inspection",)
SCHEMA = 1
#: 撮像側の、 判定側の約束の配布物（両 Core の共有の層。 MirumeAI/GDM-inspection-engine#1308）の置き場・一覧・一覧の要る 1 行
#: （撮像側の `scripts/gdm_contract.py` の HOUSE・LIST_NAME・LINE と同じ）と、 約束の配布物を載せた撮像側の束の形の版（開発の
#: venv の道具の TRY_CONTRACT_SCHEMA と同じ。 gdm_contract を読まない前の道具が、 約束の配布物を入れずに断る）。 #692
CONTRACT_HOUSE = "gdm_inspection_contract"
CONTRACT_LIST_NAME = "requirements.txt"
CONTRACT_LIST = f"{CONTRACT_HOUSE}/{CONTRACT_LIST_NAME}"
CONTRACT_LINE = re.compile(rf"\./{CONTRACT_HOUSE}/(?P<wheel>mirumeai_gdm_inspection_contract-(?P<version>[0-9]+\.[0-9]+"
                           r"\.[0-9]+)-py3-none-any\.whl) --hash=sha256:(?P<sha256>[0-9a-f]{64})")
CONTRACT_SCHEMA = 3
#: 組み立ての Python として受ける版（開発の venv の道具と据え付けの道具の PYTHONS と同じ。 MirumeAI/.github#632。 3.10 は
#: 全部の案件が 3.12 へ移った後の段 6〔#765〕で外した）
PYTHONS = ((3, 12),)
#: Release の記録の build.python（X.Y.Z。 X.Y も読む）と、 CPython の版に縛られた wheel の札（cpXY。 後ろの印も版で読む）
PY_RECORD = re.compile(r"([0-9]+)\.([0-9]+)(?:\.[0-9]+)?")
CP_TAG = re.compile(r"cp([0-9])([0-9]+)[a-z]*")
#: 判定側の commit の依存の lock（`scripts/build_release.sh` の LOCK_FILE の既定。 判定側の `scripts/update_requirements_lock.py`
#: が書く）と、 依存を載せた束の依存の wheel の置き場・try.json の形の版（依存を載せない束は SCHEMA。 #642。 開発の venv の道具の
#: TRY_DEPS_LOCK・TRY_DEPS_DIR・TRY_DEPS_SCHEMA と同じ）
DEPS_LOCK = "requirements-lock.txt"
DEPS_DIR = "deps"
DEPS_SCHEMA = 2
#: lock の組の 3 行（`# <wheel の名前>`・`<名前>==<版> \`・`    --hash=sha256:<64 桁>`）と、 組の外で受ける取り先の行（https だけ）。
#: 開発の venv の道具の DEPS_WHEEL・DEPS_PIN・DEPS_HASH・DEPS_INDEX と同じ（往復の試験が、 2 つの読み方の答えを並べて照らす）
DEPS_WHEEL = re.compile(r"# ([A-Za-z0-9][A-Za-z0-9_.]*)-([0-9][0-9A-Za-z.+!_]*)(?:-[0-9][0-9A-Za-z_.]*)?"
                        r"-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+\.whl")
DEPS_PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][0-9A-Za-z.+!_]*) \\")
DEPS_HASH = re.compile(r"    --hash=sha256:([0-9a-f]{64})")
DEPS_INDEX = re.compile(r"--(?:extra-)?index-url https://[^\s\\]+")

HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
RELEASE_TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")
XYZ = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][0-9A-Za-z.!+_-]*)")
#: origin の URL（`https://github.com/MirumeAI/<名前>(.git)` と `git@github.com:MirumeAI/<名前>(.git)`）
REMOTE = re.compile(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)"
                    r"(?:\.git)?/?")


class Refuse(RuntimeError):
    """作らずに止める理由。"""


def git_env() -> "dict[str, str]":
    """git に渡す環境（Repository の場所と中身の読み方を変える GIT_ の名前を外し、 置き換えの ref を効かせない）。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    return env


def pip_env() -> "dict[str, str]":
    """組み立てに流す命令の環境（PIP_・_PIP_・PYTHON・GIT_ で始まる名前を外し、 pip の設定のファイルを読まない。 開発の
    venv の道具の pip_env と同じ形に、 git の名前も外す）。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PIP_", "_PIP_", "PYTHON", "GIT_"))}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INPUT="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    return env


def git(tree: Path, *args: str, check: bool = True, text: bool = True) -> "subprocess.CompletedProcess":
    r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args], capture_output=True, text=text,
                       env=git_env(), timeout=300)
    if check and r.returncode != 0:
        err = r.stderr if text else r.stderr.decode("utf-8", "replace")
        raise Refuse(f"git {args[0]} が通りません: {err.strip()[:300]}")
    return r


def git_out(tree: Path, *args: str) -> str:
    return git(tree, *args).stdout.strip()


def blob(tree: Path, rev: str, path: str) -> "bytes | None":
    """commit `rev` の道 `path` の普通のファイルの中身（無い・普通のファイルでなければ None）。"""
    r = git(tree, "ls-tree", "-z", rev, "--", path, check=False)
    entries = [e for e in r.stdout.split("\0") if e]
    if r.returncode != 0 or len(entries) != 1:
        return None
    meta, _, name = entries[0].partition("\t")
    mode, kind, oid = meta.split()
    if name != path or kind != "blob" or mode not in ("100644", "100755"):
        return None
    return git(tree, "cat-file", "blob", oid, text=False).stdout


def blob_id(data: bytes) -> str:
    """中身の Git の blob の名前（sha1）。"""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def note(msg: str) -> None:
    print(f"[make_try_bundle] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- 作る前の照らし

def inside(path: Path, top: Path) -> bool:
    return path == top or top in path.parents


def check_tree(tree: Path) -> "tuple[Path, str]":
    """`--tree` を照らし、 （解いた道, Core）を返す。"""
    if tree.is_symlink() or not tree.is_dir():
        raise Refuse(f"--tree がリンクか、 dir でありません: {tree}")
    real = tree.resolve()
    if real.parent != PLATFORM_ROOT.resolve():
        raise Refuse(f"--tree は共通ルールの clone の隣（{PLATFORM_ROOT}）の直下の作業ツリーにします: {real}")
    top = git(real, "rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != real:
        raise Refuse(f"--tree が Git の作業ツリーの根でありません: {real}")
    urls = git(real, "remote", "get-url", "--all", "origin", check=False).stdout.split()
    repos = set()
    for url in urls:
        m = REMOTE.fullmatch(url)
        repos.add((m.group(1), m.group(2)) if m else ("", url))
    cores = {name for org, name in repos if org == ORG and name in CORES}
    if not urls or len(repos) != 1 or len(cores) != 1:
        raise Refuse(f"--tree の origin が、 {ORG}/{ENGINE} か {ORG}/{GDM} の 1 つを指していません")
    return real, cores.pop()


def check_head(tree: Path, commit: str) -> None:
    head = git_out(tree, "rev-parse", "--verify", "HEAD^{commit}")
    if head != commit:
        raise Refuse(f"--tree の HEAD（{head[:12]}）が --commit（{commit[:12]}）でありません（checkout はこの道具では動かさない）")
    if git_out(tree, "status", "--porcelain=v1", "--untracked-files=no", "--ignore-submodules=none"):
        raise Refuse("--tree の追跡しているファイルに、 commit していない変更があります")
    on = [r for r in git_out(tree, "for-each-ref", "--contains", commit, "--format=%(refname)",
                             "refs/remotes/origin/").splitlines() if r and r != "refs/remotes/origin/HEAD"]
    if not on:
        raise Refuse(f"--commit（{commit[:12]}）が origin の Branch にありません（push してから作る。 この道具は取りに行かない）")


def release_tags(tree: Path) -> "list[dict]":
    """`vX.Y.Z` の形のタグ（名前・種類・タグの物・commit）。 ほかの名前のタグは見ない（名前も出さない）。"""
    out = []
    fmt = "%(refname)%00%(objecttype)%00%(objectname)%00%(*objecttype)%00%(*objectname)"
    for line in git_out(tree, "for-each-ref", f"--format={fmt}", "refs/tags/").splitlines():
        ref, kind, obj, peeled_kind, peeled = line.split("\0")
        name = ref[len("refs/tags/"):]
        if not RELEASE_TAG.fullmatch(name):
            continue
        if kind == "tag":
            out.append({"tag": name, "annotated": True, "tag_object": obj,
                        "commit": peeled if peeled_kind == "commit" else None})
        else:
            out.append({"tag": name, "annotated": False, "tag_object": None, "commit": obj if kind == "commit" else None})
    return out


def find_base(tree: Path, commit: str) -> "tuple[dict, tuple[int, int] | None]":
    """いちばん近い祖先の Release のタグと、 origin の main の `releases/<タグ>.json` を照らした記録（`base`）と、 その Release の
    Python の版（release_python。 読めなければ None）。"""
    tags = release_tags(tree)
    if any(t["commit"] == commit for t in tags):
        raise Refuse("--commit が Release のタグ（vX.Y.Z）の commit です（Release した版は Release の束を使う）")
    anc = [t for t in tags if t["commit"]
           and git(tree, "merge-base", "--is-ancestor", t["commit"], commit, check=False).returncode == 0]
    if not anc:
        raise Refuse("--commit の祖先に Release のタグ（vX.Y.Z）がありません（依存を入れる祖先の束を決められない）")
    near = git_out(tree, "merge-base", "--independent", *sorted({t["commit"] for t in anc})).split()
    if len(near) != 1:
        raise Refuse(f"いちばん近い祖先の Release のタグが 1 つに決まりません（候補の commit が {len(near)} 個）")
    on = [t for t in anc if t["commit"] == near[0]]
    if len(on) != 1:
        raise Refuse(f"いちばん近い祖先の Release のタグの commit に、 タグが {len(on)} 個あります")
    t = on[0]
    if not t["annotated"]:
        raise Refuse(f"いちばん近い祖先の Release のタグ {t['tag']} が注釈つきのタグでありません")
    if git(tree, "rev-parse", "--verify", "-q", "refs/remotes/origin/main^{commit}", check=False).returncode != 0:
        raise Refuse("origin の main がありません（Release の記録を読めない）")
    data = blob(tree, "refs/remotes/origin/main", f"releases/{t['tag']}.json")
    if data is None:
        raise Refuse(f"origin の main に releases/{t['tag']}.json がありません")
    try:
        rel = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refuse(f"releases/{t['tag']}.json を読めません") from None
    if not isinstance(rel, dict):
        raise Refuse(f"releases/{t['tag']}.json の形が違います")
    want = {"tag": t["tag"], "version": t["tag"][1:], "commit": t["commit"], "tag_object": t["tag_object"]}
    for k, v in want.items():
        if rel.get(k) != v:
            raise Refuse(f"releases/{t['tag']}.json の {k} が、 タグと違います")
    for k in ("sha256sums_sha256", "wheel_sha256"):
        if not isinstance(rel.get(k), str) or not HEX64.fullmatch(rel[k]):
            raise Refuse(f"releases/{t['tag']}.json の {k} が 64 桁の sha256 でありません")
    # タグの commit は --commit の真の祖先（同じ commit は上で断った）なので、 1 以上
    ahead = int(git_out(tree, "rev-list", "--count", f"{t['commit']}..{commit}"))
    return ({"tag": t["tag"], "commit": t["commit"], "sha256sums_sha256": rel["sha256sums_sha256"],
             "wheel_sha256": rel["wheel_sha256"], "ahead": ahead}, release_python(rel, f"releases/{t['tag']}.json"))


def wheel_python(name: str) -> "tuple[int, int] | None":
    """wheel のファイルの名前の、 python の札と abi の札がどちらも同じ版の cpXY 1 つのときの版（X, Y）。 ほかは None。"""
    parts = name[:-4].split("-") if name.endswith(".whl") else []
    py, abi = (CP_TAG.fullmatch(parts[-3]), CP_TAG.fullmatch(parts[-2])) if len(parts) >= 5 else (None, None)
    if py is None or abi is None or py.groups() != abi.groups():
        return None
    return int(py.group(1)), int(py.group(2))


def py_text(version: "tuple[int, ...]") -> str:
    return ".".join(map(str, version))


def release_python(rel: dict, where: str) -> "tuple[int, int] | None":
    """Release の記録の Python の版（#632）: `build.python`（X.Y.Z）と本体の wheel の札（cpXY-cpXY）。 両方あって違う・
    `build.python` の形が違えば止める。 どちらも無い（撮像側の py3-none-any の wheel で、 前の記録）なら None。"""
    build, recorded = rel.get("build"), None
    if isinstance(build, dict) and "python" in build:
        m = PY_RECORD.fullmatch(build["python"]) if isinstance(build["python"], str) else None
        if m is None:
            raise Refuse(f"{where} の build.python が Python の版（X.Y.Z）でありません")
        recorded = (int(m.group(1)), int(m.group(2)))
    tagged = wheel_python(rel["wheel"]) if isinstance(rel.get("wheel"), str) else None
    if recorded is not None and tagged is not None and recorded != tagged:
        raise Refuse(f"{where} の build.python（{py_text(recorded)}）が、 本体の wheel の札（{py_text(tagged)}）と違います")
    return recorded or tagged


def normalize(name: str) -> str:
    """配布物の名前の正しい形（PEP 503）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def abi_pythons(name: str) -> "set[tuple[int, int]]":
    """wheel のファイルの名前の abi の札のうち、 CPython の版に縛られた物（cpXY）の版の集まり（abi3・none は入れない。 開発の
    venv の道具の abi_pythons と同じ）。"""
    parts = name[:-4].split("-") if name.endswith(".whl") else []
    if len(parts) < 5:
        return set()
    return {(int(m.group(1)), int(m.group(2))) for m in map(CP_TAG.fullmatch, parts[-2].split(".")) if m}


def read_deps_lock(data: bytes, where: str) -> "list[tuple[str, str, str, str]]":
    """判定側の依存の lock の組（wheel のファイルの名前, 名前, 版, sha256）の並び（#642）。 lock の道具の書く形だけを受ける:
    組（DEPS_WHEEL・DEPS_PIN・DEPS_HASH の 3 行）と、 組の外の `#` の注（`.whl` で終わらない物）・空行・https の取り先の行
    （DEPS_INDEX）。 ほかの行・組の名前と版が wheel の名前と違う・同じ名前か wheel が 2 度・組が無ければ止める（開発の venv の
    道具の read_deps_lock と同じ決まり）。"""
    try:
        lines = data.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        raise Refuse(f"{where} を読めません") from None
    if lines and lines[-1] == "":
        lines.pop()
    out, names, files, i = [], set(), set(), 0
    while i < len(lines):
        line = lines[i]
        wheel = DEPS_WHEEL.fullmatch(line)
        if wheel is None:
            if not (line == "" or (line.startswith("#") and not line.endswith(".whl")) or DEPS_INDEX.fullmatch(line)):
                raise Refuse(f"{where} の {i + 1} 行目が、 lock の道具の書く形でありません")
            i += 1
            continue
        pin = DEPS_PIN.fullmatch(lines[i + 1]) if i + 1 < len(lines) else None
        digest = DEPS_HASH.fullmatch(lines[i + 2]) if i + 2 < len(lines) else None
        if pin is None or digest is None:
            raise Refuse(f"{where} の {i + 1} 行目からの組が、 `# <wheel>`・`<名前>==<版> \\`・`    --hash=sha256:<64 桁>` でありません")
        filename, name = line[2:], normalize(pin.group(1))
        if normalize(wheel.group(1)) != name or wheel.group(2) != pin.group(2):
            raise Refuse(f"{where} の {i + 1} 行目からの組の名前と版が、 wheel の名前と違います: {filename}")
        if name in names or filename in files:
            raise Refuse(f"{where} に、 同じ名前の組が 2 度あります: {name}")
        names.add(name)
        files.add(filename)
        out.append((filename, pin.group(1), pin.group(2), digest.group(1)))
        i += 3
    if not out:
        raise Refuse(f"{where} に組がありません")
    return out


def lock_python(data: bytes, where: str) -> "tuple[int, int] | None":
    """判定側の依存の lock の Python の版（#642）: lock に書いた wheel の名前（`# <名前>.whl` の行）の、 CPython の版に縛られた
    abi の札（cpXY）の版。 札が無ければ None。 2 つ以上の版があれば止める（1 つの Python で作った lock でない）。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refuse(f"{where} を読めません") from None
    found = set()
    for line in text.split("\n"):
        if DEPS_WHEEL.fullmatch(line):
            found |= abi_pythons(line[2:])
    if len(found) > 1:
        raise Refuse(f"{where} の wheel の札に、 Python の版が {len(found)} つあります（{'・'.join(map(py_text, sorted(found)))}）")
    return found.pop() if found else None


def build_version(core: str, base: dict, base_python: "tuple[int, int] | None", copies: "dict[str, bytes]",
                  deps_python: "tuple[int, int] | None" = None) -> "tuple[tuple[int, int], str, bool]":
    """組み立ての Python の版と、 それを決めた物の文と、 依存を載せるか（#632・#642）。 判定側は祖先の Release の記録の版で、
    commit の依存の lock の版（deps_python）がそれと違えば lock の版にして依存を載せる。 撮像側は commit の lock が選ぶ判定側の
    wheel の札の版で、 祖先の撮像側の Release の記録の版があれば同じでなければ止める（依存は祖先の束から入れるので、 版が違うと
    試しの venv を組めない）。 受けない版（PYTHONS の外）・決められないときも止める。"""
    with_deps = False
    if core == ENGINE:
        lock = load_lock(copies[LOCK_NAME])
        version = wheel_python(lock["wheel"])
        why = f"commit の {LOCK_NAME} が選ぶ判定側の束 {lock['tag']} は Python {py_text(version)} の物"
        if base_python is not None and base_python != version:
            raise Refuse(f"祖先の撮像側の Release {base['tag']} は Python {py_text(base_python)} で組んだ束で、 {why}です（依存は"
                         "祖先の束から入れるので、 試しの venv を組めません）")
    else:
        if base_python is None:
            raise Refuse(f"祖先の Release の記録 releases/{base['tag']}.json から Python の版を読めません（build.python も、"
                         " 本体の wheel の札 cpXY-cpXY もありません）")
        version = base_python
        why = f"祖先の Release {base['tag']} は Python {py_text(version)} で組んだ物"
        if deps_python is not None and deps_python != base_python:
            version, with_deps = deps_python, True
            why = (f"commit の {DEPS_LOCK} は Python {py_text(deps_python)} の物（祖先の Release {base['tag']} は Python "
                   f"{py_text(base_python)}。 依存は commit の lock から取って束に載せる）")
    if version not in PYTHONS:
        raise Refuse(f"{why}です（組み立ての Python として受ける版は {'・'.join(map(py_text, PYTHONS))}）")
    return version, why, with_deps


def commit_deps(tree: Path, commit: str, core: str) -> "tuple[bytes, tuple[int, int] | None] | None":
    """判定側の commit の依存の lock（中身, Python の版）。 撮像側と、 lock の無い commit は None（#642）。"""
    if core != GDM:
        return None
    data = blob(tree, commit, DEPS_LOCK)
    if data is None:
        if git(tree, "cat-file", "-e", f"{commit}:{DEPS_LOCK}", check=False).returncode == 0:
            raise Refuse(f"commit の {DEPS_LOCK} が普通のファイルでありません（リンクなど）")
        return None
    return data, lock_python(data, f"commit の {DEPS_LOCK}")


def load_lock(data: bytes) -> dict:
    """撮像側の lock の GDM の節（撮像側の `scripts/check_gdm_lock.py` の `load_lock` と同じ決まり）。 節は新しい名前を先に、
    無ければ前の名前を読む（LOCK_SECTIONS。 どちらか一方か両方の節と schema_version だけを受け、 ほかの鍵は断る）。 両方あって
    中身が違えば、 どちらを信じるか決められないので断る（同じ中身なら通す）。"""
    try:
        lock = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refuse(f"{LOCK_NAME} を読めません") from None
    if (not isinstance(lock, dict) or lock.get("schema_version") != 1 or not set(lock) & set(LOCK_SECTIONS)
            or set(lock) - {"schema_version", *LOCK_SECTIONS}):
        raise Refuse(f"{LOCK_NAME} が schema_version 1 と GDM の節（{LOCK_SECTIONS[0]}。 前の名前 {LOCK_SECTIONS[1]}）だけを"
                     "持つ形でありません")
    found = [lock[k] for k in LOCK_SECTIONS if k in lock]
    if any(f != found[0] for f in found[1:]):
        raise Refuse(f"{LOCK_NAME} の GDM の節が、 新しい名前 {LOCK_SECTIONS[0]} と前の名前 {LOCK_SECTIONS[1]} で違います"
                     "（どちらを信じるか決められません）")
    pdm = found[0]
    if not isinstance(pdm, dict) or set(pdm) != set(LOCK_KEYS) or not all(isinstance(pdm[k], str) for k in LOCK_KEYS):
        raise Refuse(f"{LOCK_NAME} の GDM の節が {', '.join(LOCK_KEYS)} の文字だけを持つ形でありません")
    if not XYZ.fullmatch(pdm["version"]):
        raise Refuse(f"{LOCK_NAME} の version が X.Y.Z でありません")
    if pdm["tag"] != f"v{pdm['version']}":
        raise Refuse(f"{LOCK_NAME} の tag が v<version> でありません")
    # wheel の札は、 受ける版（PYTHONS）の cpXY-cpXY（#632）
    if pdm["wheel"] not in {f"{d.replace('-', '_')}-{pdm['version']}-cp{x}{y}-cp{x}{y}-linux_x86_64.whl"
                            for d in LOCK_DISTS for x, y in PYTHONS}:
        raise Refuse(f"{LOCK_NAME} の wheel の名前が版と合いません")
    for k in ("tag_object", "commit"):
        if not HEX40.fullmatch(pdm[k]):
            raise Refuse(f"{LOCK_NAME} の {k} が 40 桁の hash でありません")
    for k in ("wheel_sha256", "sha256sums_sha256"):
        if not HEX64.fullmatch(pdm[k]):
            raise Refuse(f"{LOCK_NAME} の {k} が 64 桁の sha256 でありません")
    return pdm


def read_pins(tree: Path, commit: str, core: str) -> "list[str]":
    """組み立ての venv に入れる、 版を固定した道具の行（`名前==版`）。"""
    spec = CORES[core]
    data = blob(tree, commit, spec["pins"])
    if data is None:
        raise Refuse(f"組み立ての道具の版を固定したファイル {spec['pins']} が commit にありません")
    pins = []
    for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = PIN.fullmatch(line)
        if not m:
            raise Refuse(f"{spec['pins']} の {n} 行目が `名前==版` の形でありません")
        if m.group(1).lower() not in spec["skip_pins"]:
            pins.append(line)
    if not pins:
        raise Refuse(f"{spec['pins']} に組み立ての道具がありません")
    return pins


def contract_list(data: bytes) -> dict:
    """撮像側の約束の配布物の一覧（CONTRACT_LIST）の 1 行（wheel・version・wheel_sha256）。 撮像側の `scripts/gdm_contract.py`
    の load_list と同じ決まり（UTF-8 で、 注釈と空の行のほかは CONTRACT_LINE の 1 行だけ）。 外れたら止める（#692）。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refuse(f"commit の {CONTRACT_LIST} を UTF-8 で読めません") from None
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    m = CONTRACT_LINE.fullmatch(lines[0]) if len(lines) == 1 else None
    if m is None:
        raise Refuse(f"commit の {CONTRACT_LIST} が、 注釈のほかに ./{CONTRACT_HOUSE}/mirumeai_gdm_inspection_contract-X.Y.Z-"
                     "py3-none-any.whl --hash=sha256:<64 桁の小文字> の 1 行だけを持つ形でありません")
    return {"wheel": m["wheel"], "version": m["version"], "wheel_sha256": m["sha256"]}


def commit_contract(tree: Path, commit: str, version: str) -> "dict[str, bytes]":
    """撮像側の commit の約束の配布物の置き場（CONTRACT_HOUSE）の、 束に写す物（道 → 中身。 一覧と wheel）。 置き場が無ければ空
    （一覧の前の撮像側。 今のまま）。 置き場が dir でない・一覧と、 そこに書いた wheel 1 つだけの普通のファイル（リンクでない）で
    ない・一覧の形が違う・版が commit の lock の GDM の版（version）と違う・wheel の sha256 が一覧と違えば止める（#692）。"""
    top = [e for e in git(tree, "ls-tree", "-z", commit, "--", CONTRACT_HOUSE).stdout.split("\0") if e]
    if not top:
        return {}
    meta, _, name = top[0].partition("\t")
    if len(top) != 1 or name != CONTRACT_HOUSE or meta.split()[1:2] != ["tree"]:
        raise Refuse(f"commit の {CONTRACT_HOUSE} が dir でありません")
    names = sorted(e.partition("\t")[2] for e in git(tree, "ls-tree", "-z", commit, "--", CONTRACT_HOUSE + "/").stdout.split("\0")
                   if e)
    data = blob(tree, commit, CONTRACT_LIST)
    if data is None:
        raise Refuse(f"commit に {CONTRACT_LIST} がありません（リンクでない普通のファイルに置く）")
    rec = contract_list(data)
    rel = f"{CONTRACT_HOUSE}/{rec['wheel']}"
    wheel = blob(tree, commit, rel)
    if names != sorted((CONTRACT_LIST, rel)) or wheel is None:
        raise Refuse(f"commit の {CONTRACT_HOUSE}/ が、 {CONTRACT_LIST_NAME} と、 そこに書いた wheel {rec['wheel']} 1 つだけの"
                     "普通のファイル（リンクでない）でありません")
    if rec["version"] != version:
        raise Refuse(f"commit の {CONTRACT_LIST} の版 {rec['version']} が、 {LOCK_NAME} の GDM の版 {version} と違います")
    if hashlib.sha256(wheel).hexdigest() != rec["wheel_sha256"]:
        raise Refuse(f"commit の {rel} の sha256 が、 {CONTRACT_LIST} と違います")
    return {CONTRACT_LIST: data, rel: wheel}


def check_sources(tree: Path, commit: str, core: str) -> "dict[str, bytes]":
    """Core ごとの、 commit に要る物を照らし、 束に写す物（道 → 中身）を返す。"""
    spec = CORES[core]
    if blob(tree, commit, spec["core_tool"]) is None:
        raise Refuse(f"Core の組み立ての道具 {spec['core_tool']} が commit にありません")
    copies = {}
    if core == ENGINE:
        if git(tree, "cat-file", "-e", f"{commit}:{OLD_LOCK_NAME}", check=False).returncode == 0:
            raise Refuse(f"commit に前の名前の lock {OLD_LOCK_NAME} があります")
        for name in (LOCK_NAME, ENV_NAMES):
            data = blob(tree, commit, name)
            if data is None:
                raise Refuse(f"commit に {name} がありません")
            copies[name] = data
        copies.update(commit_contract(tree, commit, load_lock(copies[LOCK_NAME])["version"]))
    else:
        r = git(tree, "ls-tree", "-r", "-z", commit, "--", "src", *GDM_READS)
        bad = [e.split("\t", 1)[1] for e in r.stdout.split("\0") if e and e.split()[0] in ("120000", "160000")]
        if bad:
            raise Refuse(f"判定側の組み立てが読む所に、 リンクか submodule があります: {bad[:5]}")
        for name in ("pyproject.toml", spec["src"] + spec["package"] + "/__init__.py"):
            if blob(tree, commit, name) is None:
                raise Refuse(f"commit に {name} がありません")
    return copies


def check_out(out: Path, tree: Path, name: str) -> Path:
    """出す所を照らし、 束の道を返す（作らない）。"""
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise Refuse(f"--out がリンクか、 dir でありません: {out}")
    real = out.resolve()
    if inside(real, tree):
        raise Refuse("--out が --tree の中です")
    if inside(real, HOME.resolve()) and not inside(real, PLATFORM_ROOT.resolve()):
        raise Refuse(f"--out が家の下で {PLATFORM_ROOT} の外です（案件のフォルダに書かない。 写すのは案件のセッション）")
    probe = real
    while not probe.exists():
        probe = probe.parent
    r = subprocess.run(["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True,
                       env=git_env())
    if r.returncode == 0 and r.stdout.strip() == "true":
        raise Refuse("--out が Git の作業ツリーの中です")
    bundle = real / name
    if os.path.lexists(bundle):
        raise Refuse(f"出す所が既にあります（作り直した物を同じ置き場に置かない）: {bundle}")
    return bundle


def python_version(python: "str | None", want: "tuple[int, int]", why: str) -> "tuple[str, str]":
    """組み立ての Python の（道, 版〔`X.Y.Z`〕）。 python（`--python`）が無ければ PATH の python<版>。 見つからない・版が want で
    なければ止める（この道具は Python を入れない。 #632）。"""
    v = py_text(want)
    name = python or f"python{v}"
    exe = shutil.which(name) if os.sep not in name else name
    if not exe or not os.path.isfile(exe):
        if python:
            raise Refuse(f"Python が見つかりません: {python}")
        raise Refuse(f"Python {v} が見つかりません（PATH に python{v} が無い。 {why}）。 この道具は Python を入れません。"
                     f" Python {v} を入れて（conda-forge など）PATH に置くか、 --python で渡す")
    r = subprocess.run([exe, "-I", "-c", "import platform; print(platform.python_version())"], capture_output=True,
                       text=True, env=pip_env(), timeout=60)
    got = r.stdout.strip()
    if r.returncode != 0 or not XYZ.fullmatch(got) or tuple(int(x) for x in got.split(".")[:2]) != want:
        raise Refuse(f"--python は Python {v} にします（{got or '版を読めません'}。 {why}）")
    return exe, got


def tool_identity() -> str:
    """この道具の置き場の Git の HEAD（記録の `build.tool_commit`）。 道具に commit していない変更があれば止める。"""
    root = HERE.parents[2]
    r = git(root, "rev-parse", "--verify", "HEAD^{commit}", check=False)
    head = r.stdout.strip()
    if r.returncode != 0 or not HEX40.fullmatch(head):
        raise Refuse("この道具の置き場の Git の HEAD を読めません（記録の build.tool_commit を書けない）")
    if blob(root, head, TOOL) != HERE.read_bytes():
        raise Refuse("この道具に commit していない変更があります（記録の build.tool_commit が中身と合わない）")
    return head


# ---------------------------------------------------------------- 組み立て

def run(cmd: "list[str]", cwd: Path, what: str, timeout: int = 1800) -> str:
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=pip_env(), timeout=timeout)
    if r.returncode != 0:
        raise Refuse(f"{what}が通りません:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r.stdout


def make_build_env(python: str, pins: "list[str]", work: Path) -> Path:
    """組み立ての venv を作り、 固定した道具を入れて、 その python の道を返す。"""
    venv = work / "venv"
    run([python, "-I", "-m", "venv", str(venv)], work, "組み立ての venv を作る命令")
    py = venv / "bin" / "python"
    req = work / "build-tools.txt"
    req.write_text("".join(f"{p}\n" for p in pins), encoding="utf-8")
    run([str(py), "-I", "-m", "pip", "install", "--isolated", "--no-input", "--disable-pip-version-check", "--quiet",
         "--only-binary=:all:", "-r", str(req)], work, "組み立ての道具を入れる命令")
    return py


def build_engine(py: Path, tree: Path, commit: str, made: Path) -> Path:
    """撮像側: commit の木の `scripts/build_wheel.py` をそのまま流す。"""
    out = run([str(py), "-I", "-B", str(tree / CORES[ENGINE]["core_tool"]), str(made)], tree.parent,
              "撮像側の wheel を作る道具（scripts/build_wheel.py）").strip().splitlines()
    if len(out) < 3 or out[-1] != f"commit={commit}" or not out[-2].startswith("sha256="):
        raise Refuse("撮像側の wheel を作る道具の出力が、 3 行（道・sha256・commit）の形でないか、 commit が違います")
    wheel = Path(out[-3])
    if wheel.parent != made or not wheel.is_file() or out[-2] != f"sha256={sha256_file(wheel)}":
        raise Refuse("撮像側の wheel を作る道具が出した wheel の道か sha256 が違います")
    return wheel


def stage_tree(tree: Path, commit: str, stage: Path, work: Path) -> None:
    """commit の木を `stage` に写す（`git archive`。 普通のファイルと dir だけ。 判定側の組み立てで除く物を除く）。"""
    tar = work / "tree.tar"
    git(tree, "archive", "--format=tar", "-o", str(tar), commit)
    stage.mkdir()
    with tarfile.open(tar) as t:
        members = t.getmembers()
        for m in members:
            p = PurePosixPath(m.name)
            if p.is_absolute() or ".." in p.parts or not (m.isfile() or m.isdir()):
                raise Refuse(f"commit の木に、 写せない物があります（リンク・外を指す道など）: {m.name}")
        if hasattr(tarfile, "data_filter"):
            t.extractall(stage, members=members, filter="data")
        else:
            t.extractall(stage, members=members)
    for rel in GDM_DROP:
        (stage / rel).unlink(missing_ok=True)


def build_gdm(py: Path, stage: Path, made: Path) -> Path:
    """判定側: 写した commit の木から純な wheel を作る（Nuitka で組まない）。"""
    run([str(py), "-I", "-B", "-m", "build", "--wheel", "--no-isolation", "--outdir", str(made), str(stage)], stage,
        "判定側の wheel を作る命令（python -m build）")
    wheels = sorted(made.glob("*.whl"))
    if len(wheels) != 1:
        raise Refuse(f"判定側の作った wheel が 1 つでありません: {len(wheels)} 個")
    return wheels[0]


def fetch_deps(py: Path, lock: Path, dest: Path) -> None:
    """依存を載せる束（#642）: 組み立ての venv の pip で、 commit の lock の依存を dest に取る（判定側の `build_release.sh` が
    依存を取る形と同じ。 `--isolated` で pip の環境変数と利用者の設定を読まず、 lock の hash で照らし、 依存をたどらず、 源から
    組まない。 取り先は lock の取り先の行）。"""
    run([str(py), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "download", "--no-input", "--quiet",
         "--require-hashes", "--no-deps", "--only-binary=:all:", "-r", str(lock), "--dest", str(dest)], lock.parent,
        f"commit の {DEPS_LOCK} の依存を取る命令（pip download）", timeout=7200)


def check_deps(dest: Path, entries: "list[tuple[str, str, str, str]]") -> None:
    """取った依存が lock の組と 1 対 1（ファイルの名前と sha256。 余分・足りない・普通のファイルでない物を断る）であることを
    照らす（#642。 abi の札の版は、 作る前に lock の wheel の名前で照らしてある〔lock_python〕）。"""
    want = {filename: digest for filename, _, _, digest in entries}
    got = sorted(p.name for p in dest.iterdir())
    if got != sorted(want):
        extra, missing = sorted(set(got) - set(want)), sorted(set(want) - set(got))
        raise Refuse(f"取った依存が {DEPS_LOCK} の組と 1 対 1 でありません（余分 {extra[:3]}・足りない {missing[:3]}）")
    for name in got:
        path = dest / name
        if path.is_symlink() or not path.is_file():
            raise Refuse(f"取った依存が普通のファイルでありません: {name}")
        if sha256_file(path) != want[name]:
            raise Refuse(f"取った依存の sha256 が {DEPS_LOCK} と違います: {name}")


def check_wheel(wheel: Path, made: Path, tree: Path, commit: str, core: str,
                python: "tuple[int, int] | None" = None) -> str:
    """作った wheel を照らし、 版を返す。 python（組み立ての Python の版）を渡すと、 CPython の版に縛られた abi の札（cpXY）が
    その版でなければ止める（#632）。"""
    spec = CORES[core]
    if len(list(made.glob("*.whl"))) != 1 or wheel.parent != made:
        raise Refuse("作った wheel が 1 つでありません")
    dist = spec["dist"].replace("-", "_")
    m = re.fullmatch(rf"{re.escape(dist)}-([^-]+)-[^-]+-([^-]+)-[^-]+\.whl", wheel.name)
    if not m:
        raise Refuse(f"作った wheel の名前が {spec['dist']} の物でありません: {wheel.name}")
    abi = CP_TAG.fullmatch(m.group(2))
    if python is not None and abi is not None and (int(abi.group(1)), int(abi.group(2))) != python:
        raise Refuse(f"作った wheel の札が、 組み立ての Python {py_text(python)} の物でありません: {wheel.name}")
    version = m.group(1)
    info = f"{dist}-{version}.dist-info/"
    head = f"{spec['package']}/"
    want = {}
    listing = git(tree, "ls-tree", "-r", "-z", "--full-tree", commit, "--", spec["src"] + spec["package"]).stdout
    for entry in filter(None, listing.split("\0")):
        meta, _, path = entry.partition("\t")
        want[path[len(spec["src"]):]] = meta.split()[2]
    with zipfile.ZipFile(wheel) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        if len(names) != len(set(names)):
            raise Refuse("作った wheel に、 同じ名前の物が 2 つあります")
        for n in names:
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or not (n.startswith(head) or n.startswith(info)):
                raise Refuse(f"作った wheel に、 名前空間と配布物の記録の外の物があります: {n}")
            if n.startswith(head) and want.get(n) != blob_id(z.read(n)):
                raise Refuse(f"作った wheel の中身が、 commit の木の同じ道のファイルと違います（組んだ物か木に無い物）: {n}")
        if f"{head}__init__.py" not in names:
            raise Refuse(f"作った wheel に {head}__init__.py がありません")
        try:
            meta = z.read(f"{info}METADATA").decode("utf-8")
        except KeyError:
            raise Refuse("作った wheel に METADATA がありません") from None
    fields = {}
    for ln in meta.split("\n\n", 1)[0].splitlines():
        key, sep, value = ln.partition(": ")
        if sep and key in ("Name", "Version"):
            fields.setdefault(key, []).append(value.strip())
    names, versions = fields.get("Name", []), fields.get("Version", [])
    if len(names) != 1 or len(versions) != 1 or re.sub(r"[-_.]+", "-", names[0]).lower() != spec["dist"] \
            or versions[0] != version:
        raise Refuse("作った wheel の METADATA の Name か Version が、 wheel の名前と違います")
    return version


# ---------------------------------------------------------------- 束

README = """# 試しの束 {name}

Release していない Core（{repository}）の commit `{commit}` から作った、プラットフォームの試しの venv に入れる配布物です
（MirumeAI/.github の `scripts/platform/make_try_bundle.py` が作った物。MirumeAI/.github#470）。

- **開発の機体の試しの venv だけで使います。** 据え付けた機体と顧客に見せる機体へ出しません。`release.json` を置かないので、
  据え付けの道具はこの束を受けません
- 中身は `SHA256SUMS` に載っています（`SHA256SUMS` のほかの全部）。案件のフォルダの外の試しの置き場へ写すときは、開発の venv の
  道具の `--try` が、`SHA256SUMS` の sha256 を、プラットフォームのセッションが Core の Issue のコメントに残した値と照らしてから
  写します。案件のフォルダへは写しません（MirumeAI/development-docs#1209）
- 記録は `try.json` です（試す commit・wheel の sha256・依存を入れる祖先の Product Release の束〔`base`〕）
- Core の wheel は、試す commit の木から作った純な wheel です（Nuitka で組んでいない。`build.compiled` が false）
- 置いた後は書き換えません。作り直した物を同じ置き場に置きません
"""

#: 依存を載せた束の README に足す行（#642）
README_DEPS = """- **依存を載せた束です。** 試す commit の `requirements-lock.txt` は Python {python} の物で、祖先の Product Release
  （{base}。Python {base_python}）と版が違うので、依存は祖先の束でなく、その lock から取って `deps/` に載せました（lock の写しも
  載っています。`try.json` の `deps`）。開発の venv の道具の `--try` は、判定の venv の依存を `deps/` から lock の hash で照らして
  入れ、venv を Python {python} で作ります。祖先の束は組合せの照らしに使います
"""


#: 約束の配布物を載せた撮像側の束の README に足す行（#692）
README_CONTRACT = """- **判定側の約束の配布物を載せた束です。** 試す commit の `gdm_inspection_contract/`（hash つきの一覧と判定側
  {version} の約束の配布物の wheel）を写しました（`try.json` の `gdm_contract`）。開発の venv の道具の `--try` は、2 つの venv に
  この wheel を一覧の hash で照らして入れ、祖先の束の lock の同じ名前の行は使いません
"""


def write_bundle(bundle: Path, files: "dict[str, bytes]", wheel: Path, deps: "Path | None" = None) -> str:
    """束を作り、 書き込みの権限を外し、 `SHA256SUMS` の sha256 を返す。 deps（取った依存の dir）を渡すと、 その中の物を束の
    `deps/` に写す（#642）。 途中で落ちたら、 作った束を消す。"""
    try:
        bundle.parent.mkdir(exist_ok=True)
        os.mkdir(bundle)
    except FileExistsError:
        raise Refuse(f"出す所が既にあります（作り直した物を同じ置き場に置かない）: {bundle}") from None
    except OSError as e:
        raise Refuse(f"出す所を作れません: {e}") from None
    try:
        (bundle / "wheelhouse").mkdir()
        shutil.copyfile(wheel, bundle / "wheelhouse" / wheel.name)
        if deps is not None:
            (bundle / DEPS_DIR).mkdir()
            for path in sorted(deps.iterdir()):
                shutil.copyfile(path, bundle / DEPS_DIR / path.name)
        for rel, data in files.items():
            path = bundle / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        listed = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
        sums = "".join(f"{sha256_file(bundle / rel)}  {rel}\n" for rel in listed).encode("utf-8")
        (bundle / "SHA256SUMS").write_bytes(sums)
        for path in sorted(bundle.rglob("*"), key=lambda p: len(p.parts), reverse=True) + [bundle]:
            path.chmod(path.stat().st_mode & ~0o222)
        return hashlib.sha256(sums).hexdigest()
    except BaseException:
        for path in [bundle, *bundle.rglob("*")]:
            if path.is_dir() and not path.is_symlink():
                path.chmod(0o700)
        shutil.rmtree(bundle, ignore_errors=True)
        raise


def make(tree: Path, commit: str, out: Path, python: "str | None") -> "tuple[str, str]":
    """照らして作り、 （束の名前, SHA256SUMS の sha256）を返す。"""
    started = time.monotonic()
    tree, core = check_tree(tree)
    spec = CORES[core]
    name = f"{core}-{commit[:12]}"
    check_head(tree, commit)
    base, base_python = find_base(tree, commit)
    pins = read_pins(tree, commit, core)
    copies = check_sources(tree, commit, core)
    lock = commit_deps(tree, commit, core)
    want, why, with_deps = build_version(core, base, base_python, copies, lock[1] if lock else None)
    entries = read_deps_lock(lock[0], f"commit の {DEPS_LOCK}") if with_deps else None
    python, py_version = python_version(python, want, why)
    bundle = check_out(out, tree, name)
    tool_commit = tool_identity()
    note(f"{name}: 祖先の Release {base['tag']}（{base['ahead']} commit 先）。 組み立ての Python {py_version}（{why}）で"
         " 組み立ての venv を作ります")
    with tempfile.TemporaryDirectory(prefix="make_try_bundle-") as td:
        work = Path(td).resolve()
        made = work / "made"
        made.mkdir()
        py = make_build_env(python, pins, work)
        if core == ENGINE:
            wheel = build_engine(py, tree, commit, made)
        else:
            stage = work / "stage"
            stage_tree(tree, commit, stage, work)
            wheel = build_gdm(py, stage, made)
        version = check_wheel(wheel, made, tree, commit, core, want)
        deps = None
        if with_deps:
            deps, lockfile = work / DEPS_DIR, work / DEPS_LOCK
            deps.mkdir()
            lockfile.write_bytes(lock[0])
            note(f"{name}: 依存 {len(entries)} 個を commit の {DEPS_LOCK} から取ります（大きい物は時間がかかります）")
            fetch_deps(py, lockfile, deps)
            check_deps(deps, entries)
        record = {
            "schema_version": DEPS_SCHEMA if with_deps else SCHEMA, "kind": "try", "core": core,
            "repository": f"{ORG}/{core}", "commit": commit,
            "tree": git_out(tree, "rev-parse", f"{commit}^{{tree}}"), "version": version, "wheel": wheel.name,
            "wheel_sha256": sha256_file(wheel), "base": base,
        }
        if core == ENGINE:
            record["gdm_lock"] = load_lock(copies[LOCK_NAME])
        if CONTRACT_LIST in copies:                     # 約束の配布物を載せた撮像側の束（#692。 形の版 3）
            record["schema_version"] = CONTRACT_SCHEMA
            record["gdm_contract"] = contract_list(copies[CONTRACT_LIST])
        if with_deps:
            record["deps"] = {"lock": DEPS_LOCK, "lock_sha256": hashlib.sha256(lock[0]).hexdigest(),
                              "python": py_text(want), "wheels": len(entries)}
        record["build"] = {
            "tool": TOOL, "tool_commit": tool_commit, "core_tool": spec["core_tool"],
            "core_tool_blob": git_out(tree, "rev-parse", f"{commit}:{spec['core_tool']}"), "compiled": False,
            "python": py_version, "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        files = dict(copies)
        files["try.json"] = (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        readme = README.format(name=name, repository=f"{ORG}/{core}", commit=commit)
        if with_deps:
            files[DEPS_LOCK] = lock[0]
            readme += README_DEPS.format(python=py_text(want), base=base["tag"], base_python=py_text(base_python))
        if CONTRACT_LIST in copies:
            readme += README_CONTRACT.format(version=record["gdm_contract"]["version"])
        files["README.md"] = readme.encode("utf-8")
        sums = write_bundle(bundle, files, wheel, deps)
    size = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file())
    note(f"{name}: 作りました（{size} バイト・{time.monotonic() - started:.0f} 秒）")
    return name, sums


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="Release していない Core の commit から試しの束を作る（MirumeAI/.github#470）")
    ap.add_argument("--tree", required=True, help="~/MirumeAI/ の直下の Core の作業ツリー")
    ap.add_argument("--commit", required=True, help="試す commit（40 桁）")
    ap.add_argument("--out", required=True, help="束を作る置き場（この下に <Core>-<12 桁>/ を作る）")
    ap.add_argument("--python", help="組み立ての venv の Python（既定: 祖先の Release の記録〔撮像側は lock が選ぶ判定側の束。"
                    " 判定側は commit の requirements-lock.txt の版が祖先と違えばその版〕の版の PATH の python<版>。 例: python3.12）")
    args = ap.parse_args(argv)
    if not HEX40.fullmatch(args.commit):
        print("[make_try_bundle] --commit は 40 桁の小文字の 16 進にします", file=sys.stderr)
        return 2
    try:
        name, sums = make(Path(args.tree).expanduser(), args.commit, Path(args.out).expanduser(), args.python)
    except Refuse as e:
        print(f"[make_try_bundle] 作りません: {e}", file=sys.stderr)
        return 1
    print(f"try_bundle={name}\ncommit={args.commit}\nsha256sums_sha256={sums}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
