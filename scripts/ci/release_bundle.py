#!/usr/bin/env python3
"""Product Release の配布物の束を、 Core の GitHub の Release に載せる写しを作り（#684）、 Release から取って照らす（#681）。

決まりの正本は development-docs の `03_customer_development/release_and_deployment.md` の「Release の配布物」
（「載せる形」「取る側」と「手順」の 8。 2026-12-25 の利用者の決定 621-3-a・621-4-a・621-6-a・621-7-a。
development-docs#621）。

    python3 release_bundle.py stage --core <Core の鍵> --tag vX.Y.Z --bundle <置いた束> --core-repo <Core の clone> \\
        --records-dir <Core の releases/> --record <Core の releases/vX.Y.Z.json> \\
        --version-source {pyproject,VERSION} --first-version X.Y.Z [--main-ref origin/main] --out <まだ無い dir>
    python3 release_bundle.py fetch --repo <顧客 Repository の clone か作業ツリー> [--core <Core の鍵>]...
    python3 release_bundle.py verify --core <Core の鍵> --tag vX.Y.Z --record <Core の releases/vX.Y.Z.json> \\
        [--work <一時の置き場を作る dir>]
    python3 release_bundle.py resume --core <Core の鍵> --tag vX.Y.Z --out <stage の出力の dir>

  Core の鍵は `gdm_inspection_engine`（撮像側。 MirumeAI/GDM-inspection-engine）と `gdm_inspection`（判定側。
  MirumeAI/GDM-inspection）。 どちらの子の命令も `--from-dir <dir>` で、 GitHub の Release の代わりに手元の dir の
  ファイルを Release の物として読む（試験と、 網に出ない確かめのため。 手元の dir は下書きでなく、 物はどれも載せ終えた形と
  して読む。 fetch では `--core` を 1 つだけ渡す）。

載せる形（621-6-a）: Release の物は、 束の `SHA256SUMS` に載った各ファイル（束の中の道を、 英数字と `.`・`_`・`-` だけで、
頭と終わりが英数字の名前に写した物。 `/` とほかの文字〔`+` など〕は `.` に替える。 `upload_name`）と、 そのままの名前の
`SHA256SUMS`・`release.json` だけ。 写しを作るのは stage。

stage（プラットフォームのセッションが、 記録の PR の merge の後、 Release の日のうちに。 手順 8 の 1・2。 621-7-a）:
  1. 読む物: 置いた束（正本。 読むだけで変えない）・その Core の記録の dir と、 その中のこの版の記録（Core の clone の
     `--main-ref` の木の `releases/vX.Y.Z.json` とバイトまで同じでなければ止める）・Core の clone（識別の確かめ）
  2. 作る前に束を照らす（どれかに落ちたら何も作らない。 `check_bundle`）: make_venvs.py の --release と同じ束の照らし
     （`release_sums`。 行の形・道・リンク・余分な物・各ファイルの sha256・撮像側の 2 つの lock・判定側の本体の wheel）・
     取る側と同じ道の決まり・載った物を持たない dir が無い・`SHA256SUMS` の sha256 と行の数が記録の `sha256sums_sha256`・
     `files` と同じ・`release.json` の `version`・`tag`・`tag_object`・`commit`・`wheel`・`wheel_sha256`・
     `sha256sums_sha256`・`files` が記録と同じ・本体の wheel の行が記録の `wheel_sha256`
  3. 名前を写す（`upload_names`）: 写した名前が重なる・`SHA256SUMS` か `release.json` と同じになる（どちらも大文字と小文字を
     区別せずに、 GitHub が続く `.` を 1 つにした名前〔`github_name`〕でも数える。 #729）・頭か終わりが英数字にならない物が
     あれば、 何も作らない
  4. 限り（`check_limits`。 621-4-a）: 載せる物が 1000 個まで・各ファイルが 2 GiB 未満。 空の物は取る側が落とすので、
     載せずに止める
  5. 出力の dir（まだ無い dir。 本人だけが読み書きできる形で作る）に、 確かめの道具（`release_identity_check.py check`
     に `--records-dir`・`--record`・`--notes-out`）でノート（`notes.md`）を書かせ（`OK:` の行が出たときだけ続ける。
     621-5-a）、 `assets/` に名前を替えた写し（コピー。 リンクにしない）を作って、 照らした sha256 と照らし直す。
     途中で落ちたら出力の dir を残さない
  6. 出す物: 載せる物の数・合計の大きさ・`SHA256SUMS` の sha256 と、 人（Core の maintainer）が出力の dir の中で 1 回だけ
     流す `gh release create` の命令の案（`--repo`・`--verify-tag`〔remote にタグが無ければ作らずに止める〕・題
     `Product Release vX.Y.Z`・`--notes-file notes.md`・`assets/` の全部。 出力の dir の中からの相対の道。 `command_plan`）と、
     同じ命令を端末から切り離して流し、 出力と終わりの行を出力の dir の中のログ（`release.log`）に書き足す形（`detached`。
     #728）。 道具は命令を流さない。 命令が途中で止まったら、 流し直さずに resume で照らして続ける

取る側（621-6-a）: 取った物は名前に頼らず、 取った物の sha256 で `SHA256SUMS` の道に戻す（`match_assets`）。
`SHA256SUMS` と `release.json` だけは名前で取る。 `SHA256SUMS` の行と取った物（`SHA256SUMS`・`release.json` を除く）が
sha256 で 1 対 1 に合わなければ（どの行にも無い sha256 の物・足りない物・余る物）、 何も置かずに止める。 同じ sha256 の行が
2 つ以上あれば、 その数だけの物を求める。 名前が写し方のとおりでない物も sha256 で戻し、 その数を出す（`renamed`）。

fetch（案件のセッションが、 自分の案件のフォルダに。 621-3-a）:
  1. 顧客 Repository の `versions.yaml` を、 開発の venv の道具（`dev/make_venvs.py`）の --release と同じ読み方で読み
     （strict の読み方・形の版 3・撮像側の起動の土台の行の形。 `versions.dev.yaml` は読まない。 `pins`）、 Core の節の
     `tag`・`commit`・`sha256sums_sha256`・`wheel_sha256` のどれかが無い・形が違えば、 取らずに止める。 案件のフォルダは
     `--repo` の親（make_venvs.py と同じ。 `--repo` の Git の dir が案件のフォルダの中に無ければ止める）。 `--core` を
     渡さなければ、 両方の Core
  2. 置き場（`wheelhouse/<Core の置き場>/<タグ>/`。 前の名前の置き場も探す）に既にあれば、 取らず・書き換えず、
     make_venvs.py の --release と同じ照らし（`release_side`）を流すだけ（違えば止める）。 前の名前と新しい名前の両方の
     置き場にあれば止める。 無ければ、 新しい名前の置き場に置く（v0.10.0 までの版は前の名前の置き場の版で、 Release に
     載らない〔前の版には遡らない〕ので、 置かずに止める）
  3. 取る前に Release を読み、 タグが違う・下書きのまま・物の状態が載せ終えた形（`uploaded`）でない物・空の物・
     1 ファイル 2 GiB 以上の物・1000 個を超える形なら止める（621-4-a・621-7-a。 `check_meta`）
  4. 本人だけが読み書きできる一時の置き場（`wheelhouse/` の下の `.` で始まる名前の dir）に Release の全部の物を取り、
     取った物が読んだ一覧と同じ（名前・大きさ・普通のファイル）か・`SHA256SUMS` の sha256 が `sha256sums_sha256` と同じか・
     sha256 で 1 対 1 に合うかを照らしてから束の中の道に並べ（道は相対で、 `..`・`.`・空の段・頭の `/`・制御の字・
     `\\` を含まない）、 make_venvs.py の --release と同じ照らし（release.json の tag・commit・本体の wheel と
     `wheel_sha256`・束の全部のファイルと `SHA256SUMS`。 余分な物・リンクを断る）を流す
  5. 置き場へ名前を替えて置き、 置いた所で同じ照らしを流してから、 書き込みの権限と others の権限を外す（dir 550・
     ファイル 440）。 どこかで落ちたら、 置いた物とこの道具が作った dir を消して止める（一時の置き場はいつも消す）

verify（プラットフォームのセッションが、 人が Release を作って載せた直後に。 手順 8 の 4。 621-7-a）:
  Release の全部の物を本人だけの一時の置き場（`--work` の下。 既定はシステムの一時の置き場）に取り、 その Core の `main`
  の記録 `releases/vX.Y.Z.json`（`release_identity_check.py` と同じ読み方。 配布物の鍵と本体の wheel の名前と sha256 が
  要る）と照らす: 上の 3 と、 物の数が記録の `files` + 2・`SHA256SUMS` の sha256 が記録の `sha256sums_sha256`・sha256 で
  1 対 1・`SHA256SUMS` の行の数が `files`・`release.json` の `version`・`tag`・`tag_object`・`commit`・`wheel`・
  `wheel_sha256`・`sha256sums_sha256`・`files` が記録と同じ・本体の wheel の行（`wheelhouse/<wheel>`）の sha256 が
  `wheel_sha256`。 どこにも置かず、 取った物は照らした後に消す（落ちても消す）。 版の PR のコメントに写せる行（タグ・
  物の数・`SHA256SUMS` の sha256・名前が写し方と違う物の数・合否）を出す。 落ちても Release を直さない（直し方は人に
  聞く。 手順 8 の 5）

resume（stage の命令〔人が流す `gh release create`〕が途中で止まり、 Release が下書きのまま一部の物だけを載せて残ったときに。
#728。 development-docs#1448 の 2-a・3-a）: Release を読むだけで照らし、 続きの命令の案を出す。 Release を作らない・載せない・
公開しない・消さない。
  1. stage の出力の dir の写し（`assets/`）を照らす（`read_copies`）: 物が `SHA256SUMS` の各行の写した名前と
     `SHA256SUMS`・`release.json` とちょうど同じ普通のファイル・各物の sha256 が行と同じ・`release.json` の `tag` が照らす
     タグで、 `sha256sums_sha256` と `files` が `SHA256SUMS` と同じ・空の物と限りを超える物が無い。 写した名前を GitHub の
     名前（`github_name`。 GitHub は続く `.` を 1 つにする）にしても重ならない（stage の 3 と同じ照らし）
  2. Release の一覧（`gh api --paginate repos/<持ち主>/<Core>/releases`。 下書きは `releases/tags/<タグ>` では返らない。
     下書きは push の権限のある人にだけ見える）から、 同じタグの物が、 下書きちょうど 1 つ（公開した物・下書きかが分からない
     物が無い）で、 題が `Product Release vX.Y.Z`・pre-release でない（stage の命令の案で作った形）こと（`pick_draft`）
  3. 下書きの物の一覧（`gh api --paginate .../releases/<下書き>/assets`）が、 どれも載せ終えた形（`uploaded`）・写しの名前か
     その GitHub の名前・写しと同じ大きさ・GitHub が digest（`sha256:<hex>`）を返す物は写しの sha256 と同じで、 同じ写しの
     物が 2 つ無いこと（`check_draft_assets`。 digest で照らした数と大きさだけで照らした数を出す）
  4. どれかに外れたら、 命令の案を出さずに止まる（終了コード 1。 消す・差し替える〔`--clobber`〕案は出さない。 人が確かめる）。
     通れば、 足りない物があれば足りない物だけを載せる `gh release upload` の案（載せ終えたら、 もう一度 resume で照らす）、
     そろっていれば下書きを公開する `gh release edit --tag vX.Y.Z --verify-tag --draft=false` の案（`--latest` を付けない。
     stage の命令が載せ終えた後に送る公開の要求と同じ形で、 latest の扱いも同じになる。 公開した後に verify で照らす）を、
     端末から切り離して `release.log` に書き足す形と一緒に出す。 案は「足す → resume をもう一度 → 公開」の順

GitHub に書かない。 この道具が流す gh は、 `gh release view`（`--json tagName,isDraft,assets`）と
`gh release download`（取るだけ）の 2 つ（`GhRelease`）と、 resume の `gh api --paginate`（Release の一覧と物の一覧を
読む GET だけ。 `GhApi`）だけ。 Release を作る・変える・消すのは Core の maintainer（人）。 stage は gh を流さない
（流すのは、 Core の clone の `git show` と確かめの道具だけ）。

**道と顧客の値を出さない。** 出すのは Core の鍵・`vX.Y.Z` の形のタグ・数・sha256・案件のフォルダの中の相対の置き場だけ。
照らしの道具（make_venvs.py）の文に入る手元の道は、 `<案件のフォルダ>` などの記号に替えて出す（`Redact`）。
終了コード: 0 合格、 1 不合格（照らしに落ちた。 何も置いていない）、 2 使い方の誤り。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレス・手元の道をここに書かない。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

# 流す人の環境の Repository の場所の git の変数を外す（hook や `git rebase -x` から流すと、 案件のフォルダの照らしと
# 確かめの道具が、 受け継いだ GIT_DIR の Repository を読む。 #292。 認証と名前の変数は残す）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _path in (str(HERE), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import release_identity_check as ric  # noqa: E402
from dev import make_venvs as mv  # noqa: E402

#: Core の Repository の持ち主（Release を読む所は `<持ち主>/<Core の clone の名前>`。 名前は make_venvs.py の CORES）
ORG = "MirumeAI"
#: 名前で取る 2 つの物（束の根の `SHA256SUMS` と、 その sha256 を持つ `release.json`。 `SHA256SUMS` には載らない）
SUMS, RECORD = "SHA256SUMS", "release.json"
SPECIAL = (SUMS, RECORD)
SPECIAL_LOWER = tuple(name.lower() for name in SPECIAL)
#: GitHub の Release の限り（K-5。 621-4-a）: 1 ファイルはこの大きさ未満・1 つの Release の物はこの数まで
#: （試験は小さい値を差し込む）
MAX_SIZE = 2 * 1024 ** 3
MAX_COUNT = 1000
#: 置き場の名前が新しい名前になった版（development-docs#687 の名前の対応表。 これより前の版は前の名前の置き場の版）
NEW_PLACE_FROM = (0, 11, 0)
#: 写した名前の形（英数字と `.`・`_`・`-` だけで、 頭と終わりが英数字。 GitHub が替える文字を避ける）と、 残す字
NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
_KEEP = re.compile(r"[A-Za-z0-9._-]")
#: 束の中の道と物の名前に置かない字（制御の字と `\\`。 道の段の区切りは `/` だけ）
BAD_CHARS = re.compile(r"[\x00-\x1f\x7f\\]")
#: verify で、 Release の `release.json` と記録で同じでなければならない鍵
RECORD_KEYS = ("version", "tag", "tag_object", "commit", "wheel", "wheel_sha256", "sha256sums_sha256", "files")
#: `gh release view` で読む欄
VIEW_FIELDS = "tagName,isDraft,assets"
#: 置いた束の権限（書き込みと others を外す。 持ち主と群は読める）
DIR_MODE, FILE_MODE = 0o550, 0o440


class Fail(Exception):
    """照らしに落ちた。 文には道と顧客の値を入れない（Core の鍵・タグ・数・sha256 だけ）。"""


class Usage(Exception):
    """使い方の誤り（終了コード 2）。"""


# ---------------------------------------------------------------- 名前の写し方・限り・sha256 の照らし（#684 と同じ 1 つの実装）

def upload_name(rel: str) -> str:
    """束の中の道 → Release に載せる名前（621-6-a）。 英数字と `.`・`_`・`-` のほかの字（`/`・`+` など）を `.` に替える。
    頭か終わりが英数字にならなければ Fail（替えずに止める）。"""
    name = "".join(c if _KEEP.fullmatch(c) else "." for c in rel)
    if not NAME_RE.fullmatch(name):
        raise Fail("束の中の道を写した名前の頭か終わりが英数字にならない物がある")
    return name


def expected_name(rel: str) -> "str | None":
    """写し方のとおりの名前（写せない道なら None）。 取る側で、 名前が写し方と違う物を数えるのに使う。"""
    try:
        return upload_name(rel)
    except Fail:
        return None


#: GitHub が Release の物の名前で 1 つにする、 続く `.`（束の中の `<dir>/.gitkeep` の写した名前 `<dir>..gitkeep` が、 載せると
#: `<dir>.gitkeep` になった。 2026-12-28）
DOTS = re.compile(r"\.{2,}")


def github_name(name: str) -> str:
    """写した名前（`upload_name`）の物を載せたときに、 GitHub が付ける名前。 写した名前は英数字と `.`・`_`・`-` だけで、 頭と
    終わりが英数字なので、 GitHub が替えるのは続く `.` だけ（1 つにする）。 stage の名前の重なり（`upload_names`。 #729）と
    resume の名前の照らし（`name_index`。 #728）が使う。"""
    return DOTS.sub(".", name)


def sums_lines(data: bytes) -> "list[tuple[str, str]]":
    """`SHA256SUMS` の行（sha256, 束の中の道）。 make_venvs.py の束の照らし（`bundle_sums`）と同じ行の形（`<64 桁>  <道>`）と
    道の決まり（頭の `/`・`..`・`.`・空の段・`SHA256SUMS` と `release.json`・同じ道の 2 度書きを断る）に、 制御の字と `\\`
    を断ることを足す（取った物を、 この道に並べるため）。 空の行は読み飛ばす。 行が 1 つも無ければ Fail。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Fail("SHA256SUMS が UTF-8 の文字として読めない") from None
    out: "list[tuple[str, str]]" = []
    seen: "set[str]" = set()
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m = mv.SUMS_LINE.fullmatch(line)
        rel = m.group(2) if m else ""
        steps = rel.split("/")
        if (not m or rel.startswith("/") or ".." in steps or "." in steps or "" in steps or rel in SPECIAL
                or rel in seen or BAD_CHARS.search(rel)):
            raise Fail(f"SHA256SUMS の {n} 行目の形が違う（`<64 桁>  <束の中の相対の道>` で、 道に `..`・`.`・空の段・"
                       "頭の `/`・制御の字・`\\` を含まず、 SHA256SUMS と release.json と同じ道の 2 度書きでない）")
        seen.add(rel)
        out.append((m.group(1), rel))
    if not out:
        raise Fail("SHA256SUMS に行が無い")
    return out


class Matched(NamedTuple):
    """`match_assets` の答え。"""
    digest: str                       # SHA256SUMS の sha256
    lines: "list[tuple[str, str]]"    # SHA256SUMS の行（sha256, 束の中の道）
    pairs: "dict[str, str]"           # 束の中の道 → 物の名前
    renamed: int                      # 名前が写し方のとおりでなかった物の数


def match_assets(assets: "dict[str, Path]", want_sums: str) -> Matched:
    """取った物（名前 → 普通のファイル）を、 名前に頼らず sha256 で `SHA256SUMS` の道に戻す（621-6-a）。

    `SHA256SUMS`・`release.json` は名前で取る（無ければ Fail）。 `SHA256SUMS` の sha256 が want_sums と違えば Fail。 ほかの物を
    sha256 で行と組み、 どの行にも無い sha256 の物・足りない物（同じ sha256 の行の数より物が少ない）・余る物（多い）が 1 つでも
    あれば、 その数を言って Fail。 同じ sha256 の行が 2 つ以上あれば、 写し方のとおりの名前の物を先に組み、 残りを名前の順に組む。
    """
    absent = [name for name in SPECIAL if name not in assets]
    if absent:
        raise Fail(f"Release に {'・'.join(absent)} が無い（名前で取る物）")
    data = assets[SUMS].read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != want_sums:
        raise Fail(f"Release の SHA256SUMS の sha256（{digest[:12]}）が、 照らす値（{want_sums[:12]}）と違う")
    lines = sums_lines(data)
    want: "dict[str, list[str]]" = defaultdict(list)
    for sha, rel in lines:
        want[sha].append(rel)
    have: "dict[str, list[str]]" = defaultdict(list)
    for name in sorted(assets):
        if name not in SPECIAL:
            have[mv.sha256_file(assets[name])].append(name)
    stray = sum(len(names) for sha, names in have.items() if sha not in want)
    short = sum(max(0, len(rels) - len(have.get(sha, ()))) for sha, rels in want.items())
    over = sum(max(0, len(have[sha]) - len(rels)) for sha, rels in want.items() if sha in have)
    if stray or short or over:
        raise Fail(f"Release の物が、 SHA256SUMS の行と sha256 で 1 対 1 に合わない（どの行にも無い sha256 の物 {stray} 個・"
                   f"足りない物 {short} 個・余る物 {over} 個）")
    pairs: "dict[str, str]" = {}
    renamed = 0
    for sha, rels in want.items():
        left = list(have[sha])
        rest = []
        for rel in rels:
            name = expected_name(rel)
            if name in left:
                left.remove(name)
                pairs[rel] = name
            else:
                rest.append(rel)
        for rel, name in zip(rest, sorted(left)):
            pairs[rel] = name
            renamed += 1
    return Matched(digest, lines, pairs, renamed)


def safe_asset_name(name: object) -> bool:
    """手元の dir に取ってよい物の名前（空・`.`・`..`・`/`・制御の字・`\\` を含む名前を断る）。 写し方のとおりかは問わない。"""
    return isinstance(name, str) and name not in ("", ".", "..") and "/" not in name and not BAD_CHARS.search(name)


def check_meta(meta: object, tag: str) -> "list[dict]":
    """取る前の Release の一覧（`gh release view --json tagName,isDraft,assets` の形）を照らし、 物の一覧を返す。

    タグが違う・下書きのまま（か、 下書きかが分からない）・物が無い・1000 個を超える・取ってよくない名前か同じ名前・
    状態が載せ終えた形（`uploaded`）でない物・空の物（大きさが 1 以上の数でない）・2 GiB 以上の物があれば Fail。"""
    if not isinstance(meta, dict) or meta.get("tagName") != tag:
        raise Fail(f"{tag}: Release のタグが、 取るタグと違う")
    if meta.get("isDraft") is not False:
        raise Fail(f"{tag}: Release が下書きのまま（か、 下書きかが分からない。 公開した Release だけを取る）")
    assets = meta.get("assets")
    if not isinstance(assets, list) or not assets or not all(isinstance(x, dict) for x in assets):
        raise Fail(f"{tag}: Release に物が無い（か、 物の一覧の形が読めない）")
    if len(assets) > MAX_COUNT:
        raise Fail(f"{tag}: Release の物が {len(assets)} 個で、 限りの {MAX_COUNT} 個を超える")
    names = [x.get("name") for x in assets]
    if not all(safe_asset_name(n) for n in names) or len(set(names)) != len(names):
        raise Fail(f"{tag}: Release の物の名前に、 手元の dir に取れない名前か、 同じ名前がある")
    open_ = sum(1 for x in assets if x.get("state") != "uploaded")
    empty = sum(1 for x in assets if type(x.get("size")) is not int or x["size"] <= 0)
    big = sum(1 for x in assets if type(x.get("size")) is int and x["size"] >= MAX_SIZE)
    if open_ or empty or big:
        raise Fail(f"{tag}: Release の物に、 載せ終えた形（uploaded）でない物 {open_} 個・空の物 {empty} 個・"
                   f"限りの大きさ（{MAX_SIZE} バイト未満）を超える物 {big} 個がある")
    return assets


def collect(top: Path, what: str = "取った物") -> "dict[str, Path]":
    """dir の直下の物（名前 → 道）。 普通のファイルでない物（リンク・dir など）があれば Fail（文の頭は what）。"""
    out: "dict[str, Path]" = {}
    for entry in sorted(os.scandir(top), key=lambda e: e.name):
        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
            raise Fail(f"{what}に、 普通のファイルでない物（リンク・dir など）がある")
        out[entry.name] = Path(entry.path)
    return out


def check_downloaded(top: Path, assets: "list[dict]") -> "dict[str, Path]":
    """取った物（dir の直下）が、 取る前に読んだ一覧と、 名前と大きさで同じか。 違えば Fail（取る間に Release が替わった）。"""
    got = collect(top)
    want = {x["name"]: x["size"] for x in assets}
    if set(got) != set(want):
        raise Fail(f"取った物が、 取る前に読んだ Release の物の一覧と違う（足りない物 {len(set(want) - set(got))} 個・"
                   f"余る物 {len(set(got) - set(want))} 個）")
    differ = sum(1 for name, path in got.items() if os.lstat(path).st_size != want[name])
    if differ:
        raise Fail(f"取った物の大きさが、 取る前に読んだ Release の物の一覧と違う物が {differ} 個ある")
    return got


# ---------------------------------------------------------------- Release を読む所（gh を呼ぶのはここだけ）

class GhRelease:
    """Core の GitHub の Release（`gh release view` と `gh release download` だけを流す。 書かない）。"""

    def __init__(self, gh: str, repo: str, tag: str) -> None:
        self.gh, self.repo, self.tag = gh, repo, tag

    def _run(self, *args: str) -> "subprocess.CompletedProcess[str]":
        return subprocess.run([self.gh, "release", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env={**os.environ, "GH_PROMPT_DISABLED": "1"})

    def meta(self) -> object:
        r = self._run("view", self.tag, "--repo", self.repo, "--json", VIEW_FIELDS)
        if r.returncode != 0:
            raise Fail(f"{self.tag}: Release を読めない（無い・読む権限が無い・網に出られない）")
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise Fail(f"{self.tag}: Release の一覧の形が読めない") from None

    def download(self, dest: Path) -> None:
        r = self._run("download", self.tag, "--repo", self.repo, "--dir", str(dest))
        if r.returncode != 0:
            raise Fail(f"{self.tag}: Release の物を取れない")


class DirRelease:
    """手元の dir のファイルを Release の物として読む（`--from-dir`。 試験と、 網に出ない確かめ）。 下書きでなく、 物はどれも
    載せ終えた形として読む。 取るときは写す（元の dir を変えない）。"""

    def __init__(self, src: Path, tag: str) -> None:
        self.src, self.tag = src, tag

    def _files(self) -> "dict[str, Path]":
        if self.src.is_symlink() or not self.src.is_dir():
            raise Fail("--from-dir が dir でない（かリンク）")
        return collect(self.src)

    def meta(self) -> object:
        return {"tagName": self.tag, "isDraft": False,
                "assets": [{"name": name, "size": os.lstat(path).st_size, "state": "uploaded"}
                           for name, path in self._files().items()]}

    def download(self, dest: Path) -> None:
        for name, path in self._files().items():
            shutil.copyfile(path, dest / name)


def open_source(a: argparse.Namespace, key: str, tag: str) -> "GhRelease | DirRelease":
    """Core（鍵）のそのタグの Release を読む物（試験が差し替える）。"""
    if a.from_dir:
        return DirRelease(Path(a.from_dir), tag)
    return GhRelease(a.gh, f"{ORG}/{mv.CORES[key]}", tag)


# ---------------------------------------------------------------- 手元の道を出さない・置き場の権限

class Redact:
    """出す文の中の手元の道を、 記号に替える（長い道から）。 替えるのは絶対の道の形だけ（短い相対の道の字で、 ほかの語を
    替えないため。 道具は渡された道を絶対の道にしてから使う）。"""

    def __init__(self) -> None:
        self.pairs: "list[tuple[str, str]]" = []

    def add(self, path: "str | Path | None", label: str) -> None:
        if not path:
            return
        for text in {os.path.abspath(path), str(Path(path).resolve())}:
            if text and text not in ("/", "."):
                self.pairs.append((text, label))
        self.pairs.sort(key=lambda x: -len(x[0]))

    def __call__(self, text: str) -> str:
        for path, label in self.pairs:
            text = text.replace(path, label)
        return text


def freeze(top: Path) -> None:
    """置いた束の書き込みの権限と others の権限を外す（dir 550・ファイル 440。 深い物から）。"""
    for path in sorted(top.rglob("*"), key=lambda p: len(p.parts), reverse=True) + [top]:
        mode = os.lstat(path).st_mode
        if stat.S_ISDIR(mode):
            os.chmod(path, DIR_MODE)
        elif stat.S_ISREG(mode):
            os.chmod(path, FILE_MODE)
        else:
            raise Fail("置いた束に、 普通のファイルでも dir でもない物がある")


def thaw(top: Path) -> None:
    """この道具が作った物を消せるように、 dir に書き込みの権限を戻す（リンクは辿らない）。"""
    if not os.path.lexists(top) or os.path.islink(top):
        return
    os.chmod(top, 0o700)
    for path in list(top.rglob("*")):
        if stat.S_ISDIR(os.lstat(path).st_mode):
            os.chmod(path, 0o700)


def remove(top: Path) -> None:
    """この道具が作った dir を消す。"""
    try:
        thaw(top)
    except OSError:
        pass
    shutil.rmtree(top, ignore_errors=True)


def make_dirs(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)


def lay_out(stage: Path, got: "dict[str, Path]", m: Matched) -> None:
    """取った物を、 束の中の道（SHA256SUMS の行）に名前を替えて並べる（同じ置き場の中で動かすだけ。 写さない）。"""
    make_dirs(stage)
    for name in SPECIAL:
        os.rename(got[name], stage / name)
    for _sha, rel in m.lines:
        target = stage.joinpath(*rel.split("/"))
        make_dirs(target.parent)
        if os.path.lexists(target):
            raise Fail("束の中の道が、 ほかの道と重なる")
        os.rename(got[m.pairs[rel]], target)


# ---------------------------------------------------------------- fetch

def pins(repo: Path, keys: "tuple[str, ...]") -> "dict[str, dict[str, str]]":
    """versions.yaml の Core の節の tag・commit・sha256sums_sha256・wheel_sha256（Core の鍵 → 値）。 make_venvs.py の
    --release の `release_pins` と同じ読み方で、 渡した Core だけを照らす（無い・形が違えば止める。 照らさずに取る形は作らない）。
    versions.dev.yaml は読まない。"""
    path = repo / "versions.yaml"
    if not path.is_file():
        raise Fail("versions.yaml がありません（versions.yaml の Release の版の配布物を取る）")
    sections = mv._versions_yaml_sections(path)
    mv.launch_lines(path)
    out = {}
    for key in keys:
        sel = {f: (sections.get(key, {}).get(f) or "").split("#", 1)[0].strip().strip("'\"") for f in mv.RELEASE_FIELDS}
        if not mv.RELEASE_TAG.fullmatch(sel["tag"]) or not mv.HEX40.fullmatch(sel["commit"]):
            raise Fail(f"versions.yaml の {key} の節に、 Product Release の tag（vX.Y.Z）と 40 桁の commit がありません"
                       "（Release の版を選んでから取る）")
        for f in ("sha256sums_sha256", "wheel_sha256"):
            if not mv.HEX64.fullmatch(sel[f]):
                raise Fail(f"versions.yaml の {key} の節に、 64 桁の {f} がありません（Core の記録 releases/vX.Y.Z.json から"
                           "写す。 照らさずに取る形は作らない）")
        out[key] = sel
    return out


def fetch_one(a: argparse.Namespace, case: Path, key: str, sel: "dict[str, str]", say) -> None:
    """Core 1 つの束を、 置き場に既にあれば照らすだけ、 無ければ Release から取って照らして置く（頭の説明の fetch の 2〜5）。"""
    tag = sel["tag"]
    wheelhouse = case / "wheelhouse"
    places = mv.bundle_places(wheelhouse, key)
    for path in (wheelhouse, *places):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise Fail(f"{key}: 置き場の dir（wheelhouse/ か wheelhouse/{path.name}/）がリンクか、 dir でない")
    found = mv.tagged_bundles(places, tag)
    if len(found) > 1:
        raise Fail(f"{key}: {tag} の束が、 置き場の前の名前と新しい名前の両方にある（どちらを使うか決められない。"
                   " 人が確かめて 1 つにしてから流す）")
    if found:
        side = mv.release_side(case, key, sel)
        say(f"{key}: {tag} は置き場（wheelhouse/{found[0].parent.name}/{tag}/）に既にあり、 取らずに versions.yaml と照らした"
            f"（書き換えない。 SHA256SUMS の sha256 {side['digest']}）")
        return
    ver = ric.parse_tag(tag)
    if ver is None or ver < NEW_PLACE_FROM:
        raise Fail(f"{key}: {tag} は前の名前の置き場の版で、 Release に載らない（前の版には遡らない。 置かずに止める）")
    place = places[0]
    dest = place / tag
    src = open_source(a, key, tag)
    assets = check_meta(src.meta(), tag)
    made: "list[Path]" = []
    placed = False
    try:
        if not wheelhouse.exists():
            wheelhouse.mkdir(mode=0o750)
            made.append(wheelhouse)
        work = Path(tempfile.mkdtemp(prefix=f".{place.name}-{tag}.fetch-", dir=wheelhouse))
        try:
            got_dir = work / "assets"
            got_dir.mkdir(mode=0o700)
            src.download(got_dir)
            got = check_downloaded(got_dir, assets)
            m = match_assets(got, sel["sha256sums_sha256"])
            stage = work / "wheelhouse" / place.name / tag
            lay_out(stage, got, m)
            mv.release_side(work, key, sel)          # 置く前に、 --release と同じ照らし（一時の置き場を案件のフォルダとして）
            if not place.exists():
                place.mkdir(mode=0o750)
                made.append(place)
            if os.path.lexists(dest):
                raise Fail(f"{key}: {tag} の置き場が、 照らしの間に現れた（置いた物は書き換えない。 流し直して照らす）")
            os.rename(stage, dest)
            placed = True
            side = mv.release_side(case, key, sel)   # 置いた所で照らす（sha256sum -c --strict と同じ照らしを含む）
            freeze(dest)
        finally:
            remove(work)
    except BaseException:
        if placed:
            remove(dest)
        for path in reversed(made):
            try:
                path.rmdir()
            except OSError:
                pass
        raise
    say(f"{key}: {tag} を Release から取り、 照らして wheelhouse/{place.name}/{tag}/ に置いた（物 {len(assets)} 個・"
        f"SHA256SUMS の sha256 {side['digest']}・名前が写し方と違う物 {m.renamed} 個。 書き込みと others の権限を外した）")


def cmd_fetch(a: argparse.Namespace, say, red: Redact) -> int:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise Fail("root で流さない")
    repo = Path(a.repo).resolve()
    if not repo.is_dir():
        raise Fail("--repo が dir でない（案件のフォルダの中の顧客 Repository の clone か作業ツリーを渡す）")
    case = repo.parent
    red.add(repo, "<顧客 Repository>")
    red.add(case, "<案件のフォルダ>")
    mv.check_case(case, repo)
    keys = tuple(a.core) if a.core else tuple(mv.CORES)
    sels = pins(repo, keys)
    for key in keys:
        fetch_one(a, case, key, sels[key], say)
    say(f"OK: {'・'.join(keys)} の束は versions.yaml と照らした物が置き場にある")
    return 0


# ---------------------------------------------------------------- verify

def parse_json(raw: bytes) -> dict:
    """release.json の JSON の表（同じ鍵が 2 つある物は読まない）。 読めなければ Fail。"""
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=ric._unique_keys)
    except (UnicodeDecodeError, ValueError):
        raise Fail("release.json が JSON として読めない（形が崩れている）") from None
    if not isinstance(data, dict):
        raise Fail("release.json が JSON の表ではない")
    return data


def read_bundle_record(path: Path, tag: str) -> "tuple[dict, str, str]":
    """その版の記録（`releases/vX.Y.Z.json`。 release_identity_check.py と同じ読み方）を読み、 （記録, 本体の wheel の名前,
    wheel_sha256）を返す。 記録の版が照らすタグと違う・配布物の鍵が無い・本体の wheel の名前か 64 桁の wheel_sha256 が無ければ
    Fail（verify と stage の 1 つの実装）。"""
    rtag, rec = ric.read_record(path)
    if rtag != tag:
        raise Fail(f"{tag}: --record の記録の版（{rtag}）が、 照らすタグと違う")
    wheel, wsha = rec.get("wheel"), rec.get("wheel_sha256")
    if not all(k in rec for k in ric.RECORD_BUNDLE_KEYS) or not isinstance(wheel, str) or not wheel.endswith(".whl") \
            or "/" in wheel or not isinstance(wsha, str) or not mv.HEX64.fullmatch(wsha):
        raise Fail(f"{tag}: 記録に配布物（sha256sums_sha256・files・本体の wheel の名前と 64 桁の wheel_sha256）が無い")
    return rec, wheel, wsha


def record_differs(data: dict, rec: dict) -> "list[str]":
    """束の `release.json` の値のうち、 記録と違う鍵（`RECORD_KEYS`。 型も照らし、 true を 1 と読まない）。"""
    return [k for k in RECORD_KEYS if type(data.get(k)) is not type(rec[k]) or data.get(k) != rec[k]]


def check_wheel_line(lines: "list[tuple[str, str]]", wheel: str, wsha: str, tag: str) -> None:
    """`SHA256SUMS` に、 本体の wheel の行（`wheelhouse/<記録の wheel>`）が記録の wheel_sha256 であるか。"""
    if (wsha, f"wheelhouse/{wheel}") not in lines:
        raise Fail(f"{tag}: SHA256SUMS に、 本体の wheel の行（wheelhouse/<記録の wheel>）が記録の wheel_sha256 で無い")


def cmd_verify(a: argparse.Namespace, say, red: Redact) -> int:
    red.add(a.record, "<記録>")
    red.add(a.work, "<一時の置き場>")
    red.add(a.from_dir, "<手元の dir>")
    if ric.parse_tag(a.tag) is None:
        raise Usage("--tag は vX.Y.Z の形で渡す")
    rec, wheel, wsha = read_bundle_record(Path(os.path.abspath(a.record)), a.tag)
    src = open_source(a, a.core, a.tag)
    assets = check_meta(src.meta(), a.tag)
    if len(assets) != rec["files"] + 2:
        raise Fail(f"{a.tag}: Release の物の数（{len(assets)}）が、 記録の files と SHA256SUMS・release.json の数"
                   f"（{rec['files'] + 2}）と違う")
    work = Path(tempfile.mkdtemp(prefix="release-verify-", dir=a.work or None))
    red.add(work, "<一時の置き場>")
    try:
        got_dir = work / "assets"
        got_dir.mkdir(mode=0o700)
        src.download(got_dir)
        got = check_downloaded(got_dir, assets)
        m = match_assets(got, rec["sha256sums_sha256"])
        if len(m.lines) != rec["files"]:
            raise Fail(f"{a.tag}: SHA256SUMS の行の数（{len(m.lines)}）が、 記録の files（{rec['files']}）と違う")
        differ = record_differs(parse_json(got[RECORD].read_bytes()), rec)
        if differ:
            raise Fail(f"{a.tag}: Release の release.json の {'・'.join(differ)} が、 記録と違う")
        check_wheel_line(m.lines, wheel, wsha, a.tag)
    finally:
        remove(work)
    say(f"tag={a.tag}")
    say(f"assets={len(assets)}")
    say(f"sha256sums_sha256={m.digest}")
    say(f"renamed={m.renamed}")
    say(f"OK: Release の物 {len(assets)} 個は、 記録 releases/{a.tag}.json と sha256 で同じ（どこにも置かず、 取った物は消した）")
    return 0


# ---------------------------------------------------------------- stage（#684）

#: 出力の dir の中の、 載せる写しの dir とノートの名前（命令の案は、 この 2 つを出力の dir の中からの相対の道で書く）
OUT_ASSETS, OUT_NOTES = "assets", "notes.md"


def main_record(core: Path, ref: str, tag: str) -> bytes:
    """Core の clone の `ref`（既定 origin/main）の木の記録 `releases/<tag>.json` の中身（読むだけ）。 無ければ Fail。"""
    if not ref or ref.startswith("-"):
        raise Usage("--main-ref は参照の名前で渡す")
    r = subprocess.run(["git", "-C", str(core), "show", f"{ref}:releases/{tag}.json"], capture_output=True,
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise Fail(f"{tag}: Core の clone の --main-ref の木に記録 releases/{tag}.json が無い（記録の PR の merge の後、"
                   " main を取り込んでから流す）")
    return r.stdout


def check_bundle(bundle: Path, key: str, tag: str, rec: dict, wheel: str,
                 wsha: str) -> "tuple[list[tuple[str, str]], str]":
    """置いた束（正本。 読むだけ）を、 作る前に照らし、 （`SHA256SUMS` の行, 照らした `release.json` の sha256）を返す
    （#684 の 2）。

    make_venvs.py の --release と同じ束の照らし（`release_sums`。 行の形・道・リンク・余分な物・各ファイルの sha256・撮像側の
    2 つの lock・判定側の本体の wheel）に、 取る側と同じ道の決まり（`sums_lines`）・載った物を持たない dir を断ること・
    `SHA256SUMS` の sha256 と行の数が記録と同じこと・`release.json` の値が記録と同じこと・本体の wheel の行を足す。"""
    if bundle.is_symlink() or not bundle.is_dir():
        raise Fail(f"{key}: --bundle が dir でない（かリンク）")
    digest = mv.release_sums(bundle, key)
    if digest != rec["sha256sums_sha256"]:
        raise Fail(f"{tag}: 束の SHA256SUMS の sha256（{digest[:12]}）が、 記録の sha256sums_sha256（"
                   f"{rec['sha256sums_sha256'][:12]}）と違う")
    data = (bundle / SUMS).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise Fail(f"{tag}: 束の SHA256SUMS が、 照らす間に替わった")
    lines = sums_lines(data)
    if len(lines) != rec["files"]:
        raise Fail(f"{tag}: 束の SHA256SUMS の行の数（{len(lines)}）が、 記録の files（{rec['files']}）と違う")
    listed = {rel for _sha, rel in lines}
    holders = {"/".join(rel.split("/")[:n]) for rel in listed for n in range(1, rel.count("/") + 1)}
    empty = sum(1 for path in bundle.rglob("*") if path.is_dir() and path.relative_to(bundle).as_posix() not in holders)
    if empty:
        raise Fail(f"{tag}: 束に、 SHA256SUMS に載った物を持たない dir が {empty} 個ある")
    raw = (bundle / RECORD).read_bytes()
    differ = record_differs(parse_json(raw), rec)
    if differ:
        raise Fail(f"{tag}: 束の release.json の {'・'.join(differ)} が、 記録と違う")
    check_wheel_line(lines, wheel, wsha, tag)
    return lines, hashlib.sha256(raw).hexdigest()


def upload_names(lines: "list[tuple[str, str]]", tag: str) -> "list[tuple[str, str, str]]":
    """載せる物の（sha256, 束の中の道, 載せる名前）。 `SHA256SUMS`・`release.json` はそのままの名前で頭に置く（sha256 は空）。
    写した名前が重なる・`SHA256SUMS` か `release.json` と同じになる（どちらも大文字と小文字を区別せず、 GitHub が続く `.` を
    1 つにした名前〔`github_name`〕でも数える。 resume の `name_index` と同じ規則。 #729）・頭か終わりが英数字にならなければ
    Fail（#684 の 3）。"""
    out = [("", name, name) for name in SPECIAL]
    seen: "set[str]" = set()
    special = clash = 0
    for sha, rel in lines:
        name = upload_name(rel)
        # GitHub の名前の小文字で数える（写した名前の小文字で重なる物は、 GitHub の名前の小文字でも重なるので、 これ 1 つで
        # 両方を数える。 `SHA256SUMS`・`release.json` には続く `.` が無いので、 GitHub の名前で同じになる物も数える。 #729）
        folded = github_name(name).lower()
        if folded in SPECIAL_LOWER:
            special += 1
        elif folded in seen:
            clash += 1
        seen.add(folded)
        out.append((sha, rel, name))
    if special or clash:
        raise Fail(f"{tag}: 写した名前が SHA256SUMS か release.json と同じになる物 {special} 個・ほかの物と重なる物 {clash} 個が"
                   "ある（大文字と小文字を区別せずに、 GitHub が続く `.` を 1 つにした名前でも数える）")
    return out


def check_limits(bundle: Path, rows: "list[tuple[str, str, str]]", tag: str) -> int:
    """載せる物の数が限り以下で、 各ファイルが空でなく限りの大きさ未満か（#684 の 4。 621-4-a。 空の物は取る側が落とすので
    載せない）。 合計の大きさを返す。"""
    if len(rows) > MAX_COUNT:
        raise Fail(f"{tag}: 載せる物が {len(rows)} 個で、 限りの {MAX_COUNT} 個を超える（載せずに止める）")
    sizes = [os.lstat(bundle.joinpath(*rel.split("/"))).st_size for _sha, rel, _name in rows]
    empty = sum(1 for size in sizes if size <= 0)
    big = sum(1 for size in sizes if size >= MAX_SIZE)
    if empty or big:
        raise Fail(f"{tag}: 載せる物に、 空の物 {empty} 個・限りの大きさ（{MAX_SIZE} バイト未満）を超える物 {big} 個がある"
                   "（載せずに止める）")
    return sum(sizes)


def identity_notes(a: argparse.Namespace, key: str, core: Path, records: Path, record: Path, notes: Path) -> None:
    """確かめの道具（`release_identity_check.py check`）を記録つきで流し、 ノートを書かせる（#684 の 6。 621-5-a）。 `OK:` の
    行が出なければ Fail（道具の NG の行だけを出す。 道は呼ぶ側が記号に替える）。"""
    argv = [sys.executable, "-B", str(HERE / "release_identity_check.py"), "check", "--repo-root", str(core),
            "--tag", a.tag, "--version-source", a.version_source, "--first-version", a.first_version,
            "--main-ref", a.main_ref, "--product", mv.CORES[key], "--records-dir", str(records),
            "--record", str(record), "--notes-out", str(notes)]
    r = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    ok = r.returncode == 0 and any(line.startswith("OK: ") for line in r.stdout.splitlines())
    if not ok or not notes.is_file() or notes.is_symlink():
        said = [line for line in (r.stderr + r.stdout).splitlines() if line.startswith("NG: ")][:1]
        why = said[0][4:] if said else "理由の行なし"
        raise Fail(f"{a.tag}: 識別の確かめ（release_identity_check.py check）に落ちた（{why}）")


def command_plan(key: str, tag: str, names: "list[str]") -> str:
    """人（Core の maintainer）が出力の dir の中で 1 回だけ流す命令の案（#684 の 7）。 道具は流さない。 `--verify-tag` で、
    remote にタグが無ければ作らずに止める（gh にタグを作らせない）。"""
    argv = ["gh", "release", "create", tag, "--repo", f"{ORG}/{mv.CORES[key]}", "--verify-tag",
            "--title", f"Product Release {tag}", "--notes-file", OUT_NOTES, *[f"{OUT_ASSETS}/{n}" for n in names]]
    return shlex.join(argv)


#: 端末から切り離して流す形が、 命令の出力と始めと終わりの行を書き足すログ（出力の dir の中。 命令の案は出力の dir の中で
#: 流す。 `assets/` の外なので載せる物に混ざらない。 #728）
OUT_LOG = "release.log"
#: 切り離す形の前に出す説明の行
DETACHED_LABEL = (f"端末から切り離して流す形（大きい物を載せる間も端末がふさがらない。 出力の dir の中で流す。 出力は {OUT_LOG} に"
                  "書き足し、 終わると最後の行が「== 終わり（終了コード N）」になる。 前で流すなら上の 1 行）:")


def detached(command: str) -> str:
    """命令の案（1 行）を、 端末から切り離して流す形（#728。 development-docs#1448 の 3-a）。 新しい session で流すので、 端末を
    閉じても止まらない。 標準の入力は読まず、 出力と、 始めと終わり（終了コード）の行を、 出力の dir の中の `OUT_LOG` に書き足す。"""
    head = " ".join(shlex.split(command)[:3])
    inner = f'echo "== 始め（{head}）"; {command}; rc=$?; echo "== 終わり（終了コード $rc）"; exit $rc'
    return f"setsid sh -c {shlex.quote(inner)} >>{OUT_LOG} 2>&1 </dev/null &"


def cmd_stage(a: argparse.Namespace, say, red: Redact, plan=print) -> int:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise Fail("root で流さない")
    key, tag = a.core, a.tag
    if ric.parse_tag(tag) is None:
        raise Usage("--tag は vX.Y.Z の形で渡す")
    bundle, out, core, records, record = (Path(os.path.abspath(x)) for x in (a.bundle, a.out, a.core_repo, a.records_dir,
                                                                              a.record))
    for path, label in ((bundle, "<束>"), (out, "<出力の dir>"), (core, "<Core の clone>"), (records, "<記録の dir>"),
                        (record, "<記録>")):
        red.add(path, label)
    if record.resolve().parent != records.resolve():
        raise Usage("--record は --records-dir の中の記録を渡す")
    rec, wheel, wsha = read_bundle_record(record, tag)
    if main_record(core, a.main_ref, tag) != record.read_bytes():
        raise Fail(f"{tag}: --record の記録が、 Core の clone の --main-ref の木の記録と違う（main の記録から作る）")
    lines, record_sha = check_bundle(bundle, key, tag, rec, wheel, wsha)
    rows = upload_names(lines, tag)
    total = check_limits(bundle, rows, tag)
    if os.path.lexists(out):
        raise Fail("--out が既にある（まだ無い dir を渡す。 前の写しは書き換えない）")
    if not out.parent.is_dir():
        raise Fail("--out の親の dir が無い")
    root = bundle.resolve()
    if out.parent.resolve() == root or root in out.parent.resolve().parents:
        raise Fail("--out が束の中にある（正本の束には書かない）")
    out.mkdir(mode=0o700)                     # 本人だけが読み書きできる形（umask は権限を減らすだけ）
    try:
        identity_notes(a, key, core, records, record, out / OUT_NOTES)
        os.chmod(out / OUT_NOTES, 0o600)
        house = out / OUT_ASSETS
        house.mkdir(mode=0o700)
        want = {SUMS: rec["sha256sums_sha256"], RECORD: record_sha}     # 照らした物の sha256（写す間に替わった物を落とす）
        differ = 0
        for sha, rel, name in rows:
            source = bundle.joinpath(*rel.split("/"))
            if source.is_symlink() or not source.is_file():
                raise Fail(f"{tag}: 束の物が、 照らす間にリンクか普通のファイルでない物に替わった")
            target = house / name
            shutil.copyfile(source, target)       # 写す（リンクにしない。 正本は読むだけ）
            os.chmod(target, 0o600)
            if mv.sha256_file(target) != (sha or want[rel]):
                differ += 1
        if differ:
            raise Fail(f"{tag}: 写した物の sha256 が、 束の SHA256SUMS と違う物が {differ} 個ある（写し直す）")
    except BaseException:
        remove(out)
        raise
    names = [name for _sha, _rel, name in rows]
    say(f"core={key}")
    say(f"tag={tag}")
    say(f"assets={len(rows)}")
    say(f"total_size={total}")
    say(f"sha256sums_sha256={rec['sha256sums_sha256']}")
    say(f"OK: {tag} の束を照らし、 載せる写し {len(rows)} 個（合計 {total} バイト）と {OUT_NOTES} を出力の dir に作った"
        "（正本の束は変えていない。 Release は作っていない）")
    say("命令の案（Core の maintainer〔人〕が、 出力の dir の中で 1 回だけ流す。 道具は流さない。 載せた後に verify で照らす）:")
    command = command_plan(key, tag, names)
    plan(command, flush=True)    # 道の記号に替えない（命令の案は道を持たない。 名前を崩さない）
    say(DETACHED_LABEL)
    plan(detached(command), flush=True)   # stage の切り離す形（#728）
    say("途中で止まったら（Release が下書きのまま残る）、 同じ命令を流し直さず、 resume で照らして続ける（同じタグの 2 つ目の"
        "下書きを作らない）")
    return 0


# ---------------------------------------------------------------- resume（#728）

#: GitHub が Release の物に返す digest の形（sha256 だけを照らす。 ほかの形は読めない digest として止める）
DIGEST_RE = re.compile(r"sha256:([0-9a-f]{64})")
#: Release の一覧と物の一覧の 1 ページの数（GitHub の上限）
PER_PAGE = 100


class Copy(NamedTuple):
    """stage の出力の dir の写し 1 つ。"""
    name: str       # 写した名前（`assets/` の中の名前。 載せる命令の案はこの名前で書く）
    size: int
    sha256: str


def read_copies(out: Path, tag: str) -> "list[Copy]":
    """stage の出力の dir の写し（`assets/`）を読み、 stage が作った形かを照らす（頭の説明の resume の 1）。 返すのは stage が
    載せる順（`upload_names`。 `SHA256SUMS`・`release.json` が頭）。 外れたら Fail（Release を読む前に止める）。"""
    house = out / OUT_ASSETS
    if out.is_symlink() or not out.is_dir() or house.is_symlink() or not house.is_dir():
        raise Fail("--out が stage の出力の dir でない（dir でない・リンク・assets/ が無い）")
    files = collect(house, "出力の dir の写し")
    absent = [name for name in SPECIAL if name not in files]
    if absent:
        raise Fail(f"出力の dir の assets/ に {'・'.join(absent)} が無い（stage の出力の dir を渡す）")
    data = files[SUMS].read_bytes()
    rec = parse_json(files[RECORD].read_bytes())
    if rec.get("tag") != tag:
        raise Fail(f"{tag}: 出力の dir の release.json のタグが、 照らすタグと違う（そのタグの stage の出力の dir を渡す）")
    lines = sums_lines(data)
    if rec.get("sha256sums_sha256") != hashlib.sha256(data).hexdigest() or type(rec.get("files")) is not int \
            or rec["files"] != len(lines):
        raise Fail(f"{tag}: 出力の dir の SHA256SUMS が、 release.json の sha256sums_sha256・files と合わない")
    rows = upload_names(lines, tag)
    names = {name for _sha, _rel, name in rows}
    short, extra = len(names - set(files)), len(set(files) - names)
    if short or extra:
        raise Fail(f"{tag}: 出力の dir の assets/ が、 stage の写しの形と違う（足りない物 {short} 個・余る物 {extra} 個）")
    if len(rows) > MAX_COUNT:
        raise Fail(f"{tag}: 写しが {len(rows)} 個で、 限りの {MAX_COUNT} 個を超える")
    copies: "list[Copy]" = []
    differ = bad = 0
    for sha, _rel, name in rows:
        size = os.lstat(files[name]).st_size
        actual = mv.sha256_file(files[name])
        if sha and actual != sha:
            differ += 1
        if size <= 0 or size >= MAX_SIZE:
            bad += 1
        copies.append(Copy(name, size, actual))
    if differ or bad:
        raise Fail(f"{tag}: 出力の dir の写しに、 sha256 が SHA256SUMS と違う物 {differ} 個・空か限りの大きさ（{MAX_SIZE} バイト"
                   f"未満）を超える物 {bad} 個がある（この写しで続けない。 人が確かめる）")
    return copies


def pick_draft(releases: "list", tag: str) -> dict:
    """Release の一覧から、 そのタグの下書きをちょうど 1 つ選ぶ（頭の説明の resume の 2）。 公開した物（か、 下書きかが
    分からない物）がある・下書きが無い・2 つ以上・stage の命令の案で作った形（題・pre-release でない）でなければ Fail。"""
    if not all(isinstance(r, dict) for r in releases):
        raise Fail(f"{tag}: Release の一覧の形が読めない")
    same = [r for r in releases if r.get("tag_name") == tag]
    drafts = [r for r in same if r.get("draft") is True]
    published = len(same) - len(drafts)
    if published:
        raise Fail(f"{tag}: 同じタグに、 公開した（か、 下書きかが分からない）Release が {published} 個ある（続きは無い。 公開した"
                   " Release は verify で照らす。 下書きもあれば人が確かめる）")
    if not drafts:
        raise Fail(f"{tag}: 同じタグの下書きが無い（作る命令が下書きを作る前に止まったか、 載せるのに落ちて gh が下書きを"
                   "消したか、 読む人に下書きを読む権限〔push〕が無い。 人が確かめる）")
    if len(drafts) > 1:
        raise Fail(f"{tag}: 同じタグの下書きが {len(drafts)} 個ある（どれを続けるか決められない。 人が確かめる）")
    draft = drafts[0]
    if draft.get("name") != f"Product Release {tag}" or draft.get("prerelease") is not False:
        raise Fail(f"{tag}: 下書きが、 stage の命令の案で作った形でない（題が Product Release {tag} でないか、 pre-release。"
                   " 人が確かめる）")
    if type(draft.get("id")) is not int:
        raise Fail(f"{tag}: 下書きの形が読めない")
    return draft


def name_index(copies: "list[Copy]", tag: str) -> "dict[str, int]":
    """下書きの物の名前 → 写しの番号（写した名前と、 その GitHub の名前の両方）。 GitHub の名前にすると、 ほかの写しの名前か
    その GitHub の名前と重なる（大文字と小文字を区別せずに数える）写しがあれば Fail（どの写しの物か決められない）。
    resume では、 先に `read_copies` の `upload_names` が同じ規則で止める（#729）。 ここでも照らすのは、 索引が重なりの無い
    写しを前に置くため。"""
    index: "dict[str, int]" = {}
    folded: "dict[str, int]" = {}
    clash = 0
    for i, c in enumerate(copies):
        for key in dict.fromkeys((c.name, github_name(c.name))):
            if folded.setdefault(key.lower(), i) != i:
                clash += 1
            index[key] = i
    if clash:
        raise Fail(f"{tag}: 写した名前を GitHub の名前（続く `.` を 1 つにする）にすると、 ほかの写しと重なる物が {clash} 個ある"
                   "（大文字と小文字を区別せずに数える。 どの写しの物か決められない。 人が確かめる）")
    return index


def check_draft_assets(assets: object, copies: "list[Copy]", index: "dict[str, int]",
                       tag: str) -> "tuple[list[Copy], int, int]":
    """下書きの物の一覧を写しと照らし、 （足りない写し〔stage の順〕, digest で照らした数, 大きさだけで照らした数）を返す
    （頭の説明の resume の 3）。 載せ終えた形でない物・写しに無い物（名前は `name_index` の物とだけ、 大文字と小文字も区別して
    合わせる）・同じ写しの物が 2 つ・大きさか digest が写しと違う物（読めない digest も）が 1 つでもあれば、 その数を言って
    Fail。"""
    if not isinstance(assets, list) or not all(isinstance(x, dict) for x in assets):
        raise Fail(f"{tag}: 下書きの物の一覧の形が読めない")
    if len(assets) > MAX_COUNT:
        raise Fail(f"{tag}: 下書きの物が {len(assets)} 個で、 限りの {MAX_COUNT} 個を超える")
    seen: "set[int]" = set()
    open_ = stray = twice = size_differ = digest_differ = by_digest = by_size = 0
    for x in assets:
        if x.get("state") != "uploaded":
            open_ += 1
        name = x.get("name")
        i = index.get(name) if isinstance(name, str) else None
        if i is None:
            stray += 1
            continue
        if i in seen:
            twice += 1
            continue
        seen.add(i)
        if type(x.get("size")) is not int or x["size"] != copies[i].size:
            size_differ += 1
            continue
        digest = x.get("digest")
        if digest is None:
            by_size += 1
            continue
        m = DIGEST_RE.fullmatch(digest) if isinstance(digest, str) else None
        if not m or m.group(1) != copies[i].sha256:
            digest_differ += 1
        else:
            by_digest += 1
    if open_ or stray or twice or size_differ or digest_differ:
        raise Fail(f"{tag}: 下書きの物に、 載せ終えた形（uploaded）でない物 {open_} 個・写しに無い物 {stray} 個・同じ写しの物"
                   f" {twice} 個・大きさが写しと違う物 {size_differ} 個・digest が写しの sha256 と違う（か読めない）物 "
                   f"{digest_differ} 個がある（命令の案を出さない。 消す・差し替える案も出さない。 人が確かめる）")
    missing = [c for i, c in enumerate(copies) if i not in seen]
    return missing, by_digest, by_size


def json_pages(text: str, tag: str) -> list:
    """`gh api --paginate` の出力（ページごとの JSON の配列が続く形。 1 つの配列にまとまった形も受ける）を、 1 つの一覧に
    する。 読めない形・配列でないページは Fail。"""
    dec = json.JSONDecoder()
    out: list = []
    pos = 0
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            return out
        try:
            page, pos = dec.raw_decode(text, pos)
        except ValueError:
            raise Fail(f"{tag}: Release の一覧の形が読めない") from None
        if not isinstance(page, list):
            raise Fail(f"{tag}: Release の一覧の形が読めない（配列でないページ）")
        out.extend(page)


class GhApi:
    """Core の GitHub の Release の一覧と物の一覧を読む（`gh api --paginate` の GET だけ。 書かない。 #728）。"""

    def __init__(self, gh: str, repo: str, tag: str) -> None:
        self.gh, self.repo, self.tag = gh, repo, tag

    def _get(self, path: str) -> list:
        r = subprocess.run([self.gh, "api", "--paginate", path], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, env={**os.environ, "GH_PROMPT_DISABLED": "1"})
        if r.returncode != 0:
            raise Fail(f"{self.tag}: Release の一覧を読めない（読む権限が無い・網に出られない）")
        return json_pages(r.stdout, self.tag)

    def releases(self) -> list:
        return self._get(f"repos/{self.repo}/releases?per_page={PER_PAGE}")

    def assets(self, release_id: int) -> list:
        return self._get(f"repos/{self.repo}/releases/{release_id}/assets?per_page={PER_PAGE}")


def open_api(a: argparse.Namespace, key: str) -> GhApi:
    """Core（鍵）の Release の一覧を読む物。"""
    return GhApi(a.gh, f"{ORG}/{mv.CORES[key]}", a.tag)


def upload_plan(key: str, tag: str, names: "list[str]") -> str:
    """足りない写しだけを下書きに載せる命令の案（出力の dir の中で流す。 `--clobber` を付けない。 道具は流さない）。"""
    return shlex.join(["gh", "release", "upload", tag, "--repo", f"{ORG}/{mv.CORES[key]}",
                       *[f"{OUT_ASSETS}/{n}" for n in names]])


def publish_plan(key: str, tag: str) -> str:
    """そろった下書きを公開する命令の案（道具は流さない）。 `--verify-tag` は `--tag` と一緒のときだけ効くので、 同じタグを
    `--tag` で渡す（remote にタグが無ければ公開せずに止まる）。 `--latest` を付けない（stage の `gh release create` が
    載せ終えた後に送る公開の要求と同じく `make_latest` を送らず、 latest の扱いを GitHub の既定のまま同じにする）。"""
    return shlex.join(["gh", "release", "edit", tag, "--repo", f"{ORG}/{mv.CORES[key]}", "--tag", tag, "--verify-tag",
                       "--draft=false"])


def cmd_resume(a: argparse.Namespace, say, red: Redact, plan=print) -> int:
    key, tag = a.core, a.tag
    if ric.parse_tag(tag) is None:
        raise Usage("--tag は vX.Y.Z の形で渡す")
    out = Path(os.path.abspath(a.out))
    red.add(out, "<出力の dir>")
    copies = read_copies(out, tag)                 # 写しを先に照らす（外れたら Release を読まない）
    index = name_index(copies, tag)
    api = open_api(a, key)
    draft = pick_draft(api.releases(), tag)
    missing, by_digest, by_size = check_draft_assets(api.assets(draft["id"]), copies, index, tag)
    have = len(copies) - len(missing)
    say(f"core={key}")
    say(f"tag={tag}")
    say(f"assets={len(copies)}")
    say(f"uploaded={have}")
    say(f"missing={len(missing)}")
    say(f"checked_by_digest={by_digest}")
    say(f"checked_by_size={by_size}")
    head = (f"OK: {tag} の下書きは 1 つで、 載った物 {have} 個はどれも載せ終えた形で写しと合う（digest で {by_digest} 個・大きさ"
            f"だけで {by_size} 個を照らした。 Release は変えていない）")
    if missing:
        say(f"{head}。 足りない物が {len(missing)} 個ある")
        say("命令の案（Core の maintainer〔人〕が、 出力の dir の中で流す。 道具は流さない。 足りない物だけを載せる。 載せ終えたら"
            "〔ログなら最後の行が終了コード 0〕、 もう一度 resume で照らす。 そろえば公開の命令の案を出す）:")
        command = upload_plan(key, tag, [c.name for c in missing])
    else:
        say(f"{head}。 写し {len(copies)} 個がそろった")
        say("命令の案（Core の maintainer〔人〕が、 出力の dir の中で、 この照らしの後に流す。 道具は流さない。 下書きを公開する。"
            " 公開した後に verify で照らす）:")
        command = publish_plan(key, tag)
    plan(command, flush=True)
    say(DETACHED_LABEL)
    plan(detached(command), flush=True)    # resume の切り離す形
    return 0


# ---------------------------------------------------------------- 入口

class _Parser(argparse.ArgumentParser):
    """引数の誤りに、 渡した値を返さない文を出す（値に手元の道が入りうる）。"""

    def error(self, message: str):  # noqa: D401
        self.exit(2, "NG: 引数が正しくありません（--help で使い方を見る）\n")


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(description="Product Release の配布物の束を、 Core の GitHub の Release に載せる写しを作り・取って照らし・"
                            "途中で止まった下書きの続きを照らす（#681・#684・#728）")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=_Parser)
    f = sub.add_parser("fetch", help="versions.yaml と照らして、 案件のフォルダの wheelhouse/ に置く")
    f.add_argument("--repo", required=True, help="案件のフォルダの中の顧客 Repository の clone か作業ツリー")
    f.add_argument("--core", action="append", choices=tuple(mv.CORES), help="取る Core の鍵（既定は両方。 重ねて渡せる）")
    s = sub.add_parser("stage", help="置いた束から、 Release に載せる写し・ノート・命令の案を作る（Release は作らない）")
    s.add_argument("--core", required=True, choices=tuple(mv.CORES), help="Core の鍵")
    s.add_argument("--tag", required=True, help="vX.Y.Z")
    s.add_argument("--bundle", required=True, help="置いた束の dir（正本。 読むだけ）")
    s.add_argument("--core-repo", required=True, help="その Core の clone（main を取り込んだ物。 識別の確かめに使う）")
    s.add_argument("--records-dir", required=True, help="その Core の記録の dir（releases/）")
    s.add_argument("--record", required=True, help="--records-dir の中の、 この版の記録 releases/vX.Y.Z.json")
    s.add_argument("--version-source", required=True, choices=("pyproject", "VERSION"),
                   help="Core の版の出どころ（Core の Release の確かめと同じ値）")
    s.add_argument("--first-version", required=True, help="Core の最初の新しい形の版（Core の Release の確かめと同じ値）")
    s.add_argument("--main-ref", default="origin/main", help="記録と識別を照らす main の参照（既定 origin/main）")
    s.add_argument("--out", required=True, help="作る出力の dir（まだ無い dir。 本人だけが読み書きできる形で作る）")
    v = sub.add_parser("verify", help="載せた Release の全部の物を取り直し、 Core の記録と照らす（どこにも置かない）")
    v.add_argument("--core", required=True, choices=tuple(mv.CORES), help="Core の鍵")
    v.add_argument("--tag", required=True, help="vX.Y.Z")
    v.add_argument("--record", required=True, help="その Core の main の記録 releases/vX.Y.Z.json")
    v.add_argument("--work", help="取った物の一時の置き場を作る dir（既定はシステムの一時の置き場）")
    r = sub.add_parser("resume", help="作る命令が途中で止まった下書きの Release を、 stage の写しと読むだけで照らし、 続きの"
                                      "命令の案を出す（Release は変えない。 #728）")
    r.add_argument("--core", required=True, choices=tuple(mv.CORES), help="Core の鍵")
    r.add_argument("--tag", required=True, help="vX.Y.Z")
    r.add_argument("--out", required=True, help="stage の --out に渡した出力の dir（写しを読むだけ）")
    for sp in (f, v):
        sp.add_argument("--from-dir", help="GitHub の Release の代わりに読む手元の dir（試験と、 網に出ない確かめ）")
    for sp in (f, v, r):
        sp.add_argument("--gh", default="gh", help="gh の命令（既定は PATH の gh）")
    a = p.parse_args(argv)
    red = Redact()

    def say(text: str) -> None:
        print(red(text), flush=True)

    try:
        if a.cmd == "fetch" and a.core and len(set(a.core)) != len(a.core):
            raise Usage("--core に同じ鍵を 2 度渡さない")
        if a.cmd == "fetch" and a.from_dir and len(a.core or ()) != 1:
            raise Usage("--from-dir は --core を 1 つだけ渡して使う")
        return {"fetch": cmd_fetch, "stage": cmd_stage, "verify": cmd_verify, "resume": cmd_resume}[a.cmd](a, say, red)
    except Usage as e:
        print(f"使い方の誤り: {e}", file=sys.stderr)
        return 2
    except (Fail, mv.Stop, ric.Fail) as e:
        print(f"NG: {red(str(e))}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"NG: 読めない・書けない入力（{type(e).__name__}）", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
