#!/usr/bin/env python3
"""Product Release の配布物の束を、 Core の GitHub の Release から取って照らす（#681）。

決まりの正本は development-docs の `03_customer_development/release_and_deployment.md` の「Release の配布物」
（「載せる形」「取る側」と「手順」の 8。 2026-12-25 の利用者の決定 621-3-a・621-4-a・621-6-a・621-7-a。
development-docs#621）。

    python3 release_bundle.py fetch --repo <顧客 Repository の clone か作業ツリー> [--core <Core の鍵>]...
    python3 release_bundle.py verify --core <Core の鍵> --tag vX.Y.Z --record <Core の releases/vX.Y.Z.json> \\
        [--work <一時の置き場を作る dir>]

  Core の鍵は `gdm_inspection_engine`（撮像側。 MirumeAI/GDM-inspection-engine）と `gdm_inspection`（判定側。
  MirumeAI/GDM-inspection）。 どちらの子の命令も `--from-dir <dir>` で、 GitHub の Release の代わりに手元の dir の
  ファイルを Release の物として読む（試験と、 網に出ない確かめのため。 手元の dir は下書きでなく、 物はどれも載せ終えた形と
  して読む。 fetch では `--core` を 1 つだけ渡す）。

載せる形（621-6-a）: Release の物は、 束の `SHA256SUMS` に載った各ファイル（束の中の道を、 英数字と `.`・`_`・`-` だけで、
頭と終わりが英数字の名前に写した物。 `/` とほかの文字〔`+` など〕は `.` に替える。 `upload_name`）と、 そのままの名前の
`SHA256SUMS`・`release.json` だけ。 写しを作るのは、 載せる写しを作る道具（#684）。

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

GitHub に書かない。 この道具が流す gh は、 `gh release view`（`--json tagName,isDraft,assets`）と
`gh release download`（取るだけ）の 2 つだけ（`GhRelease`）。 Release を作る・変える・消すのは Core の maintainer（人）。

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


def collect(top: Path) -> "dict[str, Path]":
    """dir の直下の物（名前 → 道）。 普通のファイルでない物（リンク・dir など）があれば Fail。"""
    out: "dict[str, Path]" = {}
    for entry in sorted(os.scandir(top), key=lambda e: e.name):
        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
            raise Fail("取った物に、 普通のファイルでない物（リンク・dir など）がある")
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
    """出す文の中の手元の道を、 記号に替える（長い道から）。"""

    def __init__(self) -> None:
        self.pairs: "list[tuple[str, str]]" = []

    def add(self, path: "str | Path | None", label: str) -> None:
        if not path:
            return
        for text in {str(path), os.path.abspath(path), str(Path(path).resolve())}:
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

def read_json(path: Path) -> dict:
    """JSON の表（同じ鍵が 2 つある物は読まない）。 読めなければ Fail。"""
    try:
        data = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=ric._unique_keys)
    except (UnicodeDecodeError, ValueError):
        raise Fail("Release の release.json が JSON として読めない（形が崩れている）") from None
    if not isinstance(data, dict):
        raise Fail("Release の release.json が JSON の表ではない")
    return data


def cmd_verify(a: argparse.Namespace, say, red: Redact) -> int:
    red.add(a.record, "<記録>")
    red.add(a.work, "<一時の置き場>")
    red.add(a.from_dir, "<手元の dir>")
    if ric.parse_tag(a.tag) is None:
        raise Usage("--tag は vX.Y.Z の形で渡す")
    rtag, rec = ric.read_record(Path(a.record))
    if rtag != a.tag:
        raise Fail(f"{a.tag}: --record の記録の版（{rtag}）が、 照らすタグと違う")
    wheel, wsha = rec.get("wheel"), rec.get("wheel_sha256")
    if not all(k in rec for k in ric.RECORD_BUNDLE_KEYS) or not isinstance(wheel, str) or not wheel.endswith(".whl") \
            or "/" in wheel or not isinstance(wsha, str) or not mv.HEX64.fullmatch(wsha):
        raise Fail(f"{a.tag}: 記録に配布物（sha256sums_sha256・files・本体の wheel の名前と 64 桁の wheel_sha256）が無い")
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
        data = read_json(got[RECORD])
        differ = [k for k in RECORD_KEYS if type(data.get(k)) is not type(rec[k]) or data.get(k) != rec[k]]
        if differ:
            raise Fail(f"{a.tag}: Release の release.json の {'・'.join(differ)} が、 記録と違う")
        if (wsha, f"wheelhouse/{wheel}") not in m.lines:
            raise Fail(f"{a.tag}: SHA256SUMS に、 本体の wheel の行（wheelhouse/<記録の wheel>）が記録の wheel_sha256 で無い")
    finally:
        remove(work)
    say(f"tag={a.tag}")
    say(f"assets={len(assets)}")
    say(f"sha256sums_sha256={m.digest}")
    say(f"renamed={m.renamed}")
    say(f"OK: Release の物 {len(assets)} 個は、 記録 releases/{a.tag}.json と sha256 で同じ（どこにも置かず、 取った物は消した）")
    return 0


# ---------------------------------------------------------------- 入口

class _Parser(argparse.ArgumentParser):
    """引数の誤りに、 渡した値を返さない文を出す（値に手元の道が入りうる）。"""

    def error(self, message: str):  # noqa: D401
        self.exit(2, "NG: 引数が正しくありません（--help で使い方を見る）\n")


def main(argv: "list[str] | None" = None) -> int:
    p = _Parser(description="Product Release の配布物の束を、 Core の GitHub の Release から取って照らす（#681）")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=_Parser)
    f = sub.add_parser("fetch", help="versions.yaml と照らして、 案件のフォルダの wheelhouse/ に置く")
    f.add_argument("--repo", required=True, help="案件のフォルダの中の顧客 Repository の clone か作業ツリー")
    f.add_argument("--core", action="append", choices=tuple(mv.CORES), help="取る Core の鍵（既定は両方。 重ねて渡せる）")
    v = sub.add_parser("verify", help="載せた Release の全部の物を取り直し、 Core の記録と照らす（どこにも置かない）")
    v.add_argument("--core", required=True, choices=tuple(mv.CORES), help="Core の鍵")
    v.add_argument("--tag", required=True, help="vX.Y.Z")
    v.add_argument("--record", required=True, help="その Core の main の記録 releases/vX.Y.Z.json")
    v.add_argument("--work", help="取った物の一時の置き場を作る dir（既定はシステムの一時の置き場）")
    for sp in (f, v):
        sp.add_argument("--from-dir", help="GitHub の Release の代わりに読む手元の dir（試験と、 網に出ない確かめ）")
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
        return {"fetch": cmd_fetch, "verify": cmd_verify}[a.cmd](a, say, red)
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
