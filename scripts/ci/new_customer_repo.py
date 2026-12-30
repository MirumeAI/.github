#!/usr/bin/env python3
"""顧客案件の Repository を作る。 **Organization の Owner か、 作ることを許された member が実行する。**

作業者（`developers` の member）も、 顧客 Repository だけを、 この道具でだけ作る（2026-12-29 の
利用者の決定 a。 MirumeAI/development-docs#1477）。 GitHub は作る権利を Team ごとにも名前ごとにも
絞れず、 GitHub Free では member の作成を Private だけにも絞れない。 そこで、 Organization の設定は
member が Public と Private の両方を作れる形のままにし、 顧客 Repository はこの道具でだけ（Private で）
作る決まりで止める（2026-12-29 の利用者の決定 NR3-1-b・NR3-2-d。 MirumeAI/.github#753）。 削除・移譲と
公開の切り替えは Owner だけに絞る。 外の協力者の招待は Free では絞れないので、 手順 7 が作った人の
直の権限を外す。 並びに無い Public の Repository と外の協力者のいる Repository は、 Organization 監査
`org_audit.py` が見つける。

既定は**計画を表示するだけ**で、 何も変えない（読み取りで確かめるだけ）。

    python3 scripts/ci/new_customer_repo.py customer-<会社>-<部品>           # 計画
    python3 scripts/ci/new_customer_repo.py customer-<会社>-<部品> --apply   # 作る
    python3 scripts/ci/new_customer_repo.py customer-<会社>-<部品> --check   # 確かめる

なぜ 1 本にするのか。 手で作ると 10 前後の手作業があり、 漏れても
気づきにくい。 2026-10-01 に手順を試すと、 次の状態だった。

  ・雛形の README にある取り出しのコマンドが、 書かれたとおりでは動かない
  ・雛形に Claude Code 一式が無く、 main を守る hook を手で写していた
  ・Team の権限、 Squash だけにする設定、 Dependabot Alerts は、 新しい
    Repository に自動では付かない

`--apply` が行うこと（済んだものは飛ばす）:

  1. Repository を作る（Private。 分類の値も作る要求に入れる）
  2. 分類（Custom Properties の `group`）を customer にする
  3. Merge を Squash だけにし、 merge 後に Branch を消す
  4. Team の権限を付ける
  5. Dependabot Alerts を有効にする
  6. 最初の中身を **Pull Request** にする（main へ直接入れない）
  7. 直の協力者の権限を外す（流した人は最後に。 権限は Team だけに残す。 member が
     作ると、 作った人に直の admin が付きうる。 途中で止まって `--resume` するときに
     権限が要るので、 最後に置く）

Required Verification（正本の検査を手元で流す）が PASS し、 宣言（`customer-profile.yaml`）が雛形の値の
無い初期形のままであることを人が確かめたら（この最初の中身の Pull Request だけは、 作成者が自分で確かめてよい。
MirumeAI/development-docs#1485 の WK-1-a。 値を足す・変える後の Pull Request は今どおり作成者と別の人）、
人が Squash and merge し、 そのあと
`--check` を実行する（読み取りだけ。 この Repository について Organization
監査も行う）。
途中で止まったら、 原因を直して `--apply --resume` で続きから実行する。

最初の中身の `customer-profile.yaml`（顧客の間の混入の検査の宣言）は、
**値の無い初期形**で、 状態は人の確認待ち。 混入の照合
（`run-isolation-check`）は false で始める。 値を推測して書かない（人が
案件の資料と照らして確かめる）。 作るときに確かめるのは、 宣言の状態の行
（確認待ちの 1 つだけ）と workflow の入力（false か、 渡さない）で、 違えば
作らずに止める。 宣言の値が空であることは、 この Repository の CI の試験が守る。

**Claude Code からは `--apply` を実行できない。** Repository の設定は人が
変える（development-docs の D5）。 hook は `gh api` の書き込みを止めるが、
この script の中で呼ぶ `gh` は見えないので、 ここでも止める。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
案件の題名・案件の名前・製品のパッケージの Python の名前は、 実行時に受け取る Repository の
名前から作る（題名は `--title` で変えられる。 ほかの 2 つは変えない）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数（`git rev-parse --local-env-vars` の名前）を外す
# （MirumeAI/.github#292）。 hook や `git rebase -x` から流すと、 名指しした Repository でなく、 受け継いだ
# GIT_DIR の指すほかの Repository を読み書きする。 名前は全部外す（git も local の転送でほかの Repository の処理を
# 起こすときに全部外す）。 環境で渡した設定（`git -c`・GIT_CONFIG_COUNT）も外す（git は submodule には運ぶが、 道具は
# 運ばない。 設定は設定のファイルで渡す）。 認証と名前の変数（GIT_SSH_COMMAND・GIT_ASKPASS・GIT_CONFIG_GLOBAL など）は残す
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import org_audit                                           # noqa: E402

ORG = org_audit.ORG

#: 雛形の場所（この Repository の中）。
TEMPLATE = "templates/customer-project"

#: 雛形の中で、 案件の名前に置き換える文字列。 **案件の名前は、 撮像側と PDM が案件を
#: 引く鍵**（開発の設定のファイルの名前・`setup_customer.sh` が配る名前）。 空白を含めない
#: （#181。 前は題名を入れていたので、 既定で空白が入った）。
PLACEHOLDER = "<案件の名前>"

#: 雛形の中で、 案件の題名（README の見出しなど、 人が読む名前）に置き換える文字列。
TITLE_PLACEHOLDER = "<案件の題名>"

#: 雛形の中で、 製品のパッケージの Python の名前（案件の名前の `-` を `_` にした物）に置き換える文字列。
#: 中身と、 道 `src/<この文字列>/` を置き換える。 雛形のままでも Python として読める名前にする
#: （正本の検査が雛形のコードの構文を見るため）。
PACKAGE_PLACEHOLDER = "case_package"
PACKAGE_DIR = f"src/{PACKAGE_PLACEHOLDER}/"

#: `customer-<会社>-<部品>`。 英小文字・数字・ハイフンだけ。
NAME_RE = re.compile(r"^customer-[a-z0-9]+(?:-[a-z0-9]+)+$")

#: 納品書類の作業場所で Git に入れない物（#393）。 作業場所の README は雛形に置く（案件に依らない一般の文）。
#: この型を雛形にも置くと、 正本と雛形の両方にあるので作れない（`build_tree`）。
DOCS_GITIGNORE = "docs/マニュアル_仕様書/.gitignore"

#: 正本から写すもの。 **雛形に複製を置かない。** 置くと正本と雛形の 2 つに
#: なり、 片方だけが直る。 すべて照合の対象（`copy_sync_check.SHARED`）
#: なので、 写した後のずれは新しい Repository の正本の検査（Required Verification）が見つける。
#: 共通の command は写さない（照合の対象でもない。 各自の個人の設定に、 正本へのリンクで置く。
#: `.claude/scripts/install-org-commands.py`。 #405）。 Issue Form の道具も同じく写さない（照合の対象でもない）。
#: 検査の道具も写さない（再利用 workflow と Required Verification が正本から流し、 手元も `.github` の clone から
#: 流す。 #406）。 写すのはガードとその試験と、 Repository の中に要るファイルだけ
FROM_CANONICAL = (
    ".claude/hooks/guard-main.sh",
    ".claude/hooks/guard_main.py",           # ガードの主の script（入口と組で写す。 #597）
    # ガードの回帰テストは写さない（やめた写し。 copy_sync_check.RETIRED。 #604）
    DOCS_GITIGNORE,
)

#: 照合の対象のうち、 顧客案件へ写さないもの。 **理由を書く。** 照合の
#: 対象を足したら、 写すか（`FROM_CANONICAL`）ここかを決める（テストが
#: 確かめる）。
NOT_FOR_CUSTOMER = {
    # 据え付けの道具（#237）。 据え付けの計画のある案件が、 自分の Pull Request で写す（写した後は
    # 照合が見る）。 雛形から作ったばかりの案件は、 まだ機体も Core の版の選択も無く、 雛形の製品の
    # パッケージには道具が doctor を呼ぶ `python -m` の入口（`__main__.py`）も無い
    "deploy/bundle/install_venvs.py":
        "据え付けの道具。 据え付けの計画のある案件が写す（雛形の製品のパッケージには python -m の入口が無い）",
    "deploy/bundle/make_product_bundle.py":
        "据え付けの道具（製品の束を作る）。 上と同じく、 据え付けの計画のある案件が写す",
    "deploy/bundle/install_set.py":
        "据え付けの道具（機体へ運ぶ一式）。 上と同じく、 据え付けの計画のある案件が写す",
    "deploy/bundle/test_install_venvs.py":
        "据え付けの道具の試験。 道具と一緒に写す",
    "deploy/bundle/test_install_set.py":
        "据え付けの道具の試験。 道具と一緒に写す",
    # 社内向けの技術仕様書の置き場の `.gitignore`（#436。 2026-12-19 の利用者の決定 a）。 雛形に技術仕様書の置き場は無い
    "docs/技術仕様書/.gitignore":
        "社内向けの技術仕様書の置き場の .gitignore。 技術仕様書を作る案件が、 置き場を作るときに自分の Pull Request で写す"
        "（雛形から作るときには写さない。 #436 の 2026-12-19 の利用者の決定 a）",
}

#: `.claude/settings.json` は**正本から作る**。 顧客案件はライセンス
#: ファイル（`*.lic`）の読み書きも拒否する（雛形の CLAUDE.md の「守ること」の、 ライセンスファイルを置かない項目）。
#: 照合の対象に入れていないのは、 この差が意図したものだから
#: （`copy_sync_check.py`）。 既存の顧客案件と同じ中身になることを
#: 2026-10-01 に確かめた。
SETTINGS = ".claude/settings.json"
SETTINGS_EXTRA_DENY = ("Read(**/*.lic)", "Edit(**/*.lic)")

#: 依存の宣言漏れの検査（`import_check.py`）の許し。 **作る。** 雛形の製品のパッケージの起動の命令と組み立て器
#: （`src/<パッケージ>/launch.py`・`assembly.py`）は撮像側の Core の公開の面を読み込むが、 Core の名前は `pyproject.toml` に
#: 書かない決まりで（development-docs の `03_customer_development/recipes_and_machines.md` の「製品のパッケージの入れ方」。
#: 宣言漏れの網は保つ）、 読み込む Core の名前は、 この許しに理由つきで書く（#444）。 雛形の根の並びの外の、 決まりが根に
#: 置くのを認める物（`standard_layout_check.ALLOWED_ROOT`）なので、 雛形には置かない
IMPORTS_ALLOW = ".ci-imports-allow"
IMPORTS_ALLOW_TEXT = (
    "# 撮像側の Core の公開の面（起動の土台・組み立ての部品）。 製品のパッケージの起動の命令と組み立て器\n"
    "# （src/ の下の launch.py・assembly.py）が読み込む。 Core の名前は pyproject.toml に書かない決まりなので\n"
    "# （Core は venv に Product Release の束から入れる）、 ここに書く\n"
    "mirumeai_gdm_inspection_engine\n")

#: 呼び出し側の workflow と、 顧客の間の混入の検査の宣言（どちらも雛形にある）。
WORKFLOW = ".github/workflows/basic-checks.yml"
PROFILE = "customer-profile.yaml"
#: 製品のパッケージの宣言（雛形にある）。
PYPROJECT = "pyproject.toml"
#: 宣言の初期形の状態の行。 **人の確認の前に VERIFIED で作らない。**
UNVERIFIED = "# 状態: REQUIRES HUMAN VERIFICATION"

#: main に無ければならないもの（`--check` が確かめる）。 hook・設定・CI が
#: 無いと、 main を守る壁が無いまま始まる。 宣言が無いと、 混入の検査を
#: 始める手順に入れない。 製品のパッケージの宣言が無いと、 その試験（workflow の product の job）が流れない。
MUST_HAVE = ("CLAUDE.md", SETTINGS, WORKFLOW, PROFILE, PYPROJECT, *FROM_CANONICAL)

#: Team と権限（As-Is Inventory の D12）。 既存の顧客案件と同じ。
TEAMS = (("developers", "push"), ("maintainers", "admin"))

#: Repository の設定。 既存の顧客案件と同じ（2026-10-01 実測）。
#: **新しい Repository の既定では merge commit と rebase も通る。**
REPO_SETTINGS = {
    "allow_squash_merge": True,
    "allow_merge_commit": False,
    "allow_rebase_merge": False,
    "delete_branch_on_merge": True,
    "has_wiki": False,
    "has_projects": False,
}

#: 分類（Custom Properties）。 Organization の分類は `group` の 1 つで、
#: 顧客案件の Repository は `customer`（稼働しても変えない。 稼働しているかは
#: 配置の記録で読む。 MirumeAI/.github#195）。 値が監査の決めた並びにあり、
#: 監査の所見が出ないことはテストが確かめる。
PROPERTIES = {org_audit.PROPERTY: org_audit.CUSTOMER_GROUP}

#: 最初の中身を入れる Branch。 Issue は作らない（雛形から機械的に作る
#: 中身で、 判断を含まない）。
BRANCH = "feature/initial-setup"
PR_TITLE = "初期設定: 雛形と Claude Code 一式を入れる"

OK, NG, UNKNOWN, NOTE = "OK", "NG", "不明", "注"


class ApiError(Exception):
    """`gh api` が失敗した。 **推測で続けない。**"""


class SourceError(Exception):
    """正本（この Repository の clone）から中身を作れない。"""


def _text(b) -> str:
    return b.decode("utf-8", "replace") if isinstance(b, bytes) else (b or "")


def _reason(out: str, err: str) -> str:
    """失敗の理由。 応答の message（と細目）と、 gh の最後の行。"""
    parts = []
    try:
        body = json.loads(out)
        parts.append(body.get("message", ""))
        parts += [e.get("message", "") for e in body.get("errors") or []
                  if isinstance(e, dict)]
    except (ValueError, AttributeError):
        pass
    lines = err.strip().splitlines()
    if lines:
        parts.append(lines[-1])
    return " / ".join(p for p in parts if p)[:400] or "理由が分からない"


def _run_gh(args: list, data: "bytes | None"):
    gh = shutil.which("gh")
    if gh is None:
        raise ApiError("gh コマンドがありません（2.94.0 以降を入れてください）")
    return subprocess.run([gh, *args], input=data, capture_output=True)


class Api:
    """`gh api` の薄い包み。

    **書き込みは `send` だけ。** 計画の表示と `--check` は `get` しか
    呼ばない（テストが確かめる）。
    """

    def __init__(self, run=_run_gh) -> None:
        self._run = run

    def _call(self, method: str, path: str, body=None) -> tuple:
        args = ["api", "-X", method, path]
        data = None
        if body is not None:
            args += ["--input", "-"]
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        r = self._run(args, data)
        return r.returncode, _text(r.stdout), _text(r.stderr)

    @staticmethod
    def _json(method: str, path: str, out: str):
        if not out.strip():
            return None                  # 204 No Content
        try:
            return json.loads(out)
        except ValueError:
            raise ApiError(f"{method} {path}: 応答が JSON ではない") from None

    def get(self, path: str) -> tuple:
        """`("ok", 値)` か `("missing", None)`（404）。 ほかの失敗は ApiError。"""
        code, out, err = self._call("GET", path)
        if code == 0:
            return "ok", self._json("GET", path, out)
        if "(HTTP 404)" in err:
            return "missing", None
        raise ApiError(f"GET {path}: {_reason(out, err)}")

    def send(self, method: str, path: str, body=None):
        code, out, err = self._call(method, path, body)
        if code != 0:
            raise ApiError(f"{method} {path}: {_reason(out, err)}")
        return self._json(method, path, out)


class Source:
    """最初の中身の出どころ。 この Repository の clone の commit。

    **作業ツリーではなく commit から読む。** commit していない変更や、
    Windows での改行の変換が混ざると、 照合（byte の比較）で必ず落ちる。
    """

    def __init__(self, root: Path = ROOT, rev: str = "HEAD") -> None:
        self.root, self.rev = Path(root), rev

    def _git(self, *args: str) -> bytes:
        r = subprocess.run(["git", "-C", str(self.root), *args],
                           capture_output=True)
        if r.returncode != 0:
            raise SourceError(f"git {' '.join(args)}: "
                              + _text(r.stderr).strip()[:200])
        return r.stdout

    def commit(self) -> str:
        return self._git("rev-parse", f"{self.rev}^{{commit}}").decode().strip()

    def files(self, *paths: str) -> dict:
        """`{パス: (mode, 中身)}`。 フォルダを渡すと、 中のファイルすべて。"""
        out = {}
        raw = self._git("ls-tree", "-r", "-z", self.rev, "--", *paths)
        for rec in raw.split(b"\0"):
            if not rec:
                continue
            meta, path = rec.split(b"\t", 1)
            mode, kind, sha = meta.decode().split()
            if kind == "blob":
                out[path.decode("utf-8")] = (mode,
                                             self._git("cat-file", "blob", sha))
        return out


@dataclass
class Plan:
    name: str
    title: str
    properties: dict
    commit: str          # 中身を取った正本の commit
    tree: dict           # {パス: (mode, 中身)}
    origin: dict         # {パス: "雛形" | "正本" | "作る"}

    @property
    def case(self) -> str:
        """案件の名前（Core が案件を引く鍵）。"""
        return case_name(self.name)

    @property
    def package(self) -> str:
        """製品のパッケージの Python の名前。"""
        return python_name(self.name)

    @property
    def description(self) -> str:
        """Repository の説明（About）。 組み立てた README の冒頭の 1 文と同じ言葉にする
        （About と README がずれないように、 README から取る。 #769）。"""
        return readme_lead(self.tree["README.md"][1].decode("utf-8"))

    def count(self, origin: str) -> int:
        return sum(1 for o in self.origin.values() if o == origin)


#: GitHub の Repository の説明（About）の字数の上限。
DESCRIPTION_MAX = 350


def readme_lead(text: str) -> str:
    """README の冒頭の 1 文（最初の見出しの次の段落の、 最初の「。」まで）。 無ければ空の文字。"""
    seen_heading = False
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not seen_heading:
            seen_heading = line.startswith("# ")
            continue
        if not line:
            continue
        if line.startswith("#"):
            return ""
        end = line.find("。")
        return line[:end + 1] if end >= 0 else line
    return ""


def check_name(name: str) -> None:
    if not NAME_RE.match(name):
        raise ValueError(f"Repository の名前 {name!r} は customer-<会社>-<部品>"
                         " の形にしてください（英小文字・数字・ハイフン）")


def default_title(name: str) -> str:
    """`customer-example-part` → `example part`（既存の案件と同じ付け方）。"""
    return name[len("customer-"):].replace("-", " ")


def case_name(name: str) -> str:
    """`customer-example-part` → `example-part`。

    撮像側の `scripts/setup_customer.sh` が `--name` を付けないときに使う名前と同じ
    （Repository の名前から `customer-` を外したもの）。 名前の形（`NAME_RE`）なので、
    英小文字・数字・ハイフンだけで、 Core の案件の名前に使える。
    """
    return name[len("customer-"):]


def python_name(name: str) -> str:
    """`customer-example-part` → `example_part`（製品のパッケージの Python の名前。 配布物と命令の名前は案件の名前）。"""
    return case_name(name).replace("-", "_")


#: 確認なしに流す許可の行のうち、 道具を名指しする形（`Bash(<bash か python3> <道>:*)`）
_RUN_RULE = re.compile(r"Bash\((?:bash|python3?) ([^ :()]+):\*\)")


def unwritten_tool_rule(rule: str) -> bool:
    """顧客案件へ写さない道具を、 確認なしに流す許可の行か（#406）。 写す物（`FROM_CANONICAL`）のほかの道を名指しする行は
    どれも当たる（照合の対象で写さない道具も、 照合の対象から外した正本から流す道具〔検査の道具・Issue Form の道具など〕も）。
    写さない道に後から物を置くと、 確認なしに流れ、 照合の対象でない道は何も照らさない。 正本の設定（この Repository の
    正本の道具を流す行）から、 顧客案件の設定へは持ち込まない。"""
    m = _RUN_RULE.fullmatch(rule)
    return bool(m) and m.group(1) not in FROM_CANONICAL


def customer_settings(canonical: bytes) -> bytes:
    """顧客案件の `.claude/settings.json`。 正本に `*.lic` の拒否を足し、 写さない道具を確認なしに流す許可の行を外す。"""
    d = json.loads(canonical.decode("utf-8"))
    d["permissions"]["allow"] = [r for r in d["permissions"].get("allow", []) if not unwritten_tool_rule(r)]
    deny = d["permissions"]["deny"]
    for rule in SETTINGS_EXTRA_DENY:
        if rule not in deny:
            deny.append(rule)
    return (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


#: workflow の中で、 混入の照合について書いてよい行（false の 1 行。 後ろの注釈は可だが、
#: 注釈に引用符を書かない〔前の行で開いた引用符を注釈の中で閉じて、 続きを書けるため〕）。
_ISOLATION_OFF = re.compile(r"[ \t]*run-isolation-check:[ \t]*false[ \t]*(?:#[^'\"]*)?")


def _isolation_may_be_on(text: str) -> "str | None":
    """workflow が混入の照合を有効にしうるか。 有効にしうるなら理由を、 そうでなければ None を返す。
    **迷ったら有効とみなす**（作らない側に倒す）。

    PyYAML に頼らない（Owner の手元に無いことがある）。 注釈の行のほかで
    `isolation` を含む行（大文字と小文字を問わない）は、 `run-isolation-check: false`
    の 1 行の形でなければならない。 true・yes・式・空・流れの形（`{…}`）・引用符の鍵・
    明示の鍵（`?`）・大文字の鍵などは、 すべて有効とみなす。 注釈の行のほかの行に
    `\\` があれば、 それも有効とみなす（エスケープや行の継ぎで語を隠して書けるため。
    雛形の workflow に `\\` は無い）。 決まった false の 1 行のほかで非 ASCII の字を
    含む行も、 有効とみなす（見た目の似た字で `isolation` を書いた鍵を見逃さないため。
    雛形の workflow の注釈でない行に非 ASCII の字は無い。 #111）。 注釈でない行の引用符と
    括弧（`'`・`"`・`{`・`}`・`[`・`]`）も、 有効とみなす（引用符の文字列を複数行に分けて
    `#` で始まる行を値の中に隠せる・流れの形で鍵を書けるため。 雛形の注釈でない行には無い）。
    注釈の行は、 ASCII の空白の後の `#` だけで見分ける（非 ASCII の空白は YAML では空白でない）。
    """
    for ln in text.lstrip("\ufeff").splitlines():
        if ln.lstrip(" \t").startswith("#"):
            continue
        if "\\" in ln:
            return "注釈でない行に \\ がある"
        if _ISOLATION_OFF.fullmatch(ln):
            continue
        if not ln.isascii():
            return "注釈でない行に非 ASCII の字がある"
        if any(c in ln for c in "'\"{}[]"):
            return "注釈でない行に引用符か括弧がある"
        if "isolation" in ln.casefold():
            return "run-isolation-check: false の 1 行の形でない isolation の行がある"
    return None


def check_isolation_defaults(tree: dict) -> None:
    """**混入の検査を、 人の確認の前に始めない。** 雛形がこの形でなければ止める。

    - 宣言（`customer-profile.yaml`）があり、 状態の行は人の確認待ちの 1 つだけ
      （VERIFIED で作らない。 値は人が案件の資料と照らして確かめてから書く）
    - 雛形のどの workflow でも、 混入の照合を有効にしていない（false か、 渡さない）
    """
    if PROFILE not in tree:
        raise SourceError(f"雛形に {PROFILE} がありません（混入の検査を始める手順に入れない）")
    status = [ln.strip() for ln in tree[PROFILE][1].decode("utf-8", "replace").splitlines()
              if re.match(r"[ \t]*#[ \t]*状態[ \t]*[:：]", ln)]
    if status != [UNVERIFIED]:
        raise SourceError(f"雛形の {PROFILE} は、 状態の行が「{UNVERIFIED[2:]}」の 1 つだけ"
                          "で始めます（人の確認の前に VERIFIED で作らない）")
    if WORKFLOW not in tree:
        raise SourceError(f"雛形に {WORKFLOW} がありません")
    # 拡張子の大文字と小文字は区別しない（`.YML` も確かめる。 #111）
    flows = sorted(rel for rel in tree
                   if rel.startswith(".github/workflows/") and rel.lower().endswith((".yml", ".yaml")))
    for rel in flows:
        why = _isolation_may_be_on(tree[rel][1].decode("utf-8", "replace"))
        if why:
            raise SourceError(f"雛形の {rel} は、 混入の照合を有効にしうる形です（{why}）。 混入の照合を"
                              "有効にして始めません（run-isolation-check は false。 人の確認の後に true にする）")


def build_tree(src: Source, title: str, case: str, package: str) -> tuple:
    """最初の中身。 `({パス: (mode, 中身)}, {パス: 出どころ})`。"""
    tree, origin = {}, {}
    for path, (mode, data) in src.files(TEMPLATE).items():
        rel = path[len(TEMPLATE) + 1:]
        if rel.startswith(PACKAGE_DIR):
            rel = f"src/{package}/" + rel[len(PACKAGE_DIR):]
        data = data.replace(TITLE_PLACEHOLDER.encode("utf-8"), title.encode("utf-8"))
        data = data.replace(PLACEHOLDER.encode("utf-8"), case.encode("utf-8"))
        data = data.replace(PACKAGE_PLACEHOLDER.encode("utf-8"), package.encode("utf-8"))
        tree[rel], origin[rel] = (mode, data), "雛形"
    canon = src.files(*FROM_CANONICAL, SETTINGS)
    for rel in (*FROM_CANONICAL, SETTINGS):
        if rel not in canon:
            raise SourceError(f"正本に {rel} がありません")
        if rel in tree:
            # どちらが正しいか決められない。 黙って片方を選ばない
            raise SourceError(f"{rel} が雛形と正本の両方にあります")
    for rel in FROM_CANONICAL:
        tree[rel], origin[rel] = canon[rel], "正本"
    tree[SETTINGS] = ("100644", customer_settings(canon[SETTINGS][1]))
    origin[SETTINGS] = "作る"
    if IMPORTS_ALLOW in tree:
        raise SourceError(f"{IMPORTS_ALLOW} が雛形にあります（作る道具が作る物です）")
    tree[IMPORTS_ALLOW] = ("100644", IMPORTS_ALLOW_TEXT.encode("utf-8"))
    origin[IMPORTS_ALLOW] = "作る"
    for rel in ("README.md", "CLAUDE.md", PYPROJECT, f"src/{package}/__init__.py"):
        if rel not in tree:
            raise SourceError(f"雛形に {rel} がありません")
    check_isolation_defaults(tree)
    lead = readme_lead(tree["README.md"][1].decode("utf-8", "replace"))
    if not lead:
        raise SourceError("雛形の README.md に、 見出しの次の冒頭の 1 文がありません"
                          "（Repository の説明は、 この文から作ります）")
    if len(lead) > DESCRIPTION_MAX:
        raise SourceError(f"雛形の README.md の冒頭の 1 文が {len(lead)} 字で、 Repository の説明の"
                          f"上限 {DESCRIPTION_MAX} 字を超えます")
    for rel, (_, data) in tree.items():
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise SourceError(f"{rel} が UTF-8 のテキストではない"
                              "（API で送れない）") from None
    return tree, origin


def make_plan(name: str, title: "str | None", properties: dict,
              src: Source) -> Plan:
    check_name(name)
    title = (title if title is not None else default_title(name)).strip()
    if not title or "\n" in title or "<" in title or ">" in title:
        raise ValueError("案件の題名は 1 行で、 < と > を含めないでください")
    package = python_name(name)
    if not package.isidentifier():
        raise ValueError(f"製品のパッケージの Python の名前 {package!r} は英字で始めてください"
                         "（Repository の名前の customer- の次を英字で始める）")
    tree, origin = build_tree(src, title, case_name(name), package)
    return Plan(name, title, dict(properties), src.commit(), tree, origin)


# --------------------------------------------------------------------------
# 計画（読み取りだけ）


def preflight(api: Api, plan: Plan, resume: bool) -> tuple:
    """読み取りだけで確かめる。 `([(状態, 説明)], 既にある Repository)`。

    **確かめられなかったものは「不明」にする。** 推測で OK にしない。
    """
    res = []

    def add(st, msg):
        res.append((st, msg))

    try:
        _, me = api.get("/user")
        login = (me or {}).get("login", "?")
        add(OK, f"gh でログインしている（{login}）")
    except ApiError as e:
        add(NG, f"gh でログインしていない: {e}")
        return res, None                 # これより先は確かめられない

    # 流す人の Organization の役。 member の作成を許す設定は Owner の資格でだけ
    # 読めるので、 ここでは読まない（許されていなければ、 手順 1 で GitHub が断る）
    try:
        st, m = api.get(f"/orgs/{ORG}/memberships/{login}")
        m = m or {}
        if st == "missing":
            add(NG, f"{ORG} の member でない")
        elif m.get("state") != "active":
            add(NG, f"{ORG} への招待がまだ承認されていない")
        elif m.get("role") == "admin":
            add(OK, f"{ORG} の Owner")
        else:
            add(OK, f"{ORG} の member（作れるのは、 Owner が Organization の設定で member に"
                    " Private の作成を許したときだけ。 許されていなければ手順 1 で断られる）")
    except ApiError as e:
        add(UNKNOWN, f"{ORG} での役を確かめられない: {e}")

    # 照合（byte の比較）は main の正本と比べる。 古い clone から写すと、
    # 最初の Pull Request の Required Verification で必ず落ちる
    try:
        _, ref = api.get(f"/repos/{ORG}/.github/git/ref/heads/main")
        latest = ((ref or {}).get("object") or {}).get("sha") or ""
        if latest == plan.commit:
            add(OK, f"正本の clone が main の最新と同じ（{plan.commit[:7]}）")
        else:
            add(NG, f"正本の clone（{plan.commit[:7]}）が main の最新"
                    f"（{latest[:7] or '?'}）と違う。"
                    " git switch main && git pull で揃えてください")
    except ApiError as e:
        add(UNKNOWN, f"main の最新を確かめられない: {e}")

    repo = None
    try:
        st, got = api.get(f"/repos/{ORG}/{plan.name}")
        if st == "missing":
            add(OK, f"{ORG}/{plan.name} はまだ無い")
        elif resume:
            repo = got
            add(OK, f"{ORG}/{plan.name} は既にある（--resume で続きから行う）")
        else:
            repo = got
            add(NG, f"{ORG}/{plan.name} は既にある。 前回の --apply が途中で"
                    "止まったときだけ --resume を付けてください")
    except ApiError as e:
        add(UNKNOWN, f"{ORG}/{plan.name} の有無を確かめられない: {e}")

    for slug, _ in TEAMS:
        try:
            st, _ = api.get(f"/orgs/{ORG}/teams/{slug}")
            add(OK if st == "ok" else NG,
                f"Team {slug} が" + ("ある" if st == "ok" else "無い"))
        except ApiError as e:
            add(UNKNOWN, f"Team {slug} を確かめられない: {e}")

    try:
        _, schema = api.get(f"/orgs/{ORG}/properties/schema")
        defined = {p["property_name"]: p for p in schema or []}
        bad = []
        for key, value in plan.properties.items():
            p = defined.get(key)
            if p is None:
                bad.append(f"{key} が Organization に定義されていない")
            elif p.get("allowed_values") and value not in p["allowed_values"]:
                bad.append(f"{key}={value} が選べる値に無い")
        add(NG if bad else OK, "分類の値が Organization の定義にある"
            if not bad else "分類: " + "、 ".join(bad))
    except ApiError as e:
        add(UNKNOWN, f"分類の定義を確かめられない: {e}")
    return res, repo


def _label(st: str) -> str:
    """状態を 4 桁にそろえる（全角は 2 桁に数える）。"""
    width = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in st)
    return st + " " * max(0, 4 - width)


def _show_results(results: list) -> None:
    for st, msg in results:
        print(f"  {_label(st)}  {msg}")


def _properties_line(props: dict) -> str:
    return " ".join(f"{k}={v}" for k, v in props.items())


def show_plan(plan: Plan) -> None:
    print("--apply で行うこと")
    print("  1. Repository を作る（Private。 分類の値も作る要求に入れる）")
    print("  2. 分類（Custom Properties の `group`）を customer にする")
    print(f"       {_properties_line(plan.properties)}")
    print("  3. Merge を Squash だけにし、 merge 後に Branch を消す")
    print("  4. Team の権限: "
          + ", ".join(f"{s}={p}" for s, p in TEAMS))
    print("  5. Dependabot Alerts を有効にする")
    print(f"  6. 最初の中身を Pull Request にする（Branch {BRANCH}。"
          " main へ直接入れない）")
    print("  7. 直の協力者の権限を外す（流した人は最後に。 権限は Team だけに残す）")
    print()
    print(f"最初の中身（{len(plan.tree)} ファイル）")
    for kind, note in (("雛形", f"{TEMPLATE}/ から。 案件の題名と名前、 Python の名前を入れる"),
                       ("正本", "この Repository から写す。 照合の対象"),
                       ("作る", f"{SETTINGS} は正本に {' と '.join(SETTINGS_EXTRA_DENY)}"
                                f" の拒否を足す。 {IMPORTS_ALLOW} は読み込む Core の公開の面の名前")):
        paths = sorted(p for p, o in plan.origin.items() if o == kind)
        print(f"  {kind}  {len(paths)} 件（{note}）")
        for p in paths:
            print(f"        {p}")
    print()
    print(f"顧客の間の混入の検査: {PROFILE} は値の無い初期形（状態は人の確認待ち）で、"
          " run-isolation-check は false で始める（始め方は雛形の README）")


# --------------------------------------------------------------------------
# 作る


def properties_to_set(api: Api, plan: Plan, resume: bool) -> tuple:
    """入れる値と、 変えずに残す値。

    **続きから行うときは、 入っている値を上書きしない**（空と既定値だけを
    埋める）。 前回の後に人が直した値を、 黙って戻さないため。
    """
    if not resume:
        return dict(plan.properties), {}
    _, now = api.get(f"/repos/{ORG}/{plan.name}/properties/values")
    current = {p["property_name"]: p.get("value") for p in now or []}
    _, schema = api.get(f"/orgs/{ORG}/properties/schema")
    defaults = {p["property_name"]: p.get("default_value")
                for p in schema or []}
    todo, kept = {}, {}
    for key, value in plan.properties.items():
        cur = current.get(key)
        if cur == value:
            continue
        if cur in (None, "") or cur == defaults.get(key):
            todo[key] = value
        else:
            kept[key] = cur
    return todo, kept


def _wait_for_branch(api: Api, name: str, base: str, sleep,
                     tries: int = 10) -> str:
    """作った直後は、 最初の commit がまだ見えないことがある。"""
    last = "404"
    for _ in range(tries):
        try:
            st, ref = api.get(f"/repos/{ORG}/{name}/git/ref/heads/{base}")
            if st == "ok":
                return ref["object"]["sha"]
        except ApiError as e:
            last = str(e)
        sleep(2)
    raise ApiError(f"{base} の最初の commit が見えない（{last}）")


def commit_message(plan: Plan) -> str:
    return (f"{PR_TITLE}\n\n"
            f"MirumeAI/.github の {plan.commit[:12]} から、"
            " scripts/ci/new_customer_repo.py で作った。\n")


def pr_body(plan: Plan) -> str:
    return f"""## 関連Issue

なし。雛形から機械的に作る初期設定で、判断を含まないため Issue を作っていない。

## 変更目的

顧客案件の雛形と Claude Code 一式を入れ、標準のフロー（Issue → Branch → Required Verification → Pull Request → Review）で開発を始められるようにする。

## 変更内容

`MirumeAI/.github` の `{plan.commit[:12]}` から、`scripts/ci/new_customer_repo.py` で作った。

- 雛形（`{TEMPLATE}/`）{plan.count("雛形")} ファイル。案件の題名は「{plan.title}」、案件の名前（開発の設定のファイルの名前・Core が案件を引く鍵）は `{plan.case}`、製品のパッケージの Python の名前は `{plan.package}`（`src/{plan.package}/`）
- Claude Code のガード（入口と主の script）と、納品書類の作業場所の `.gitignore` の {plan.count("正本")} ファイル。正本から写した（照合の対象なので、ずれると正本の検査が止まる。検査の道具は写さず、正本から流す。MirumeAI/.github#406）
- `{SETTINGS}`。正本に `*.lic` の拒否を足し、写さない検査の道具を確認なしに流す許可の行を外して作った
- `{IMPORTS_ALLOW}`。製品のパッケージの起動の命令と組み立て器が読み込む撮像側の Core の公開の面の名前（Core の名前は `pyproject.toml` に書かない決まりなので、依存の宣言漏れの検査の許しに書く）
- `{PROFILE}`（顧客の間の混入の検査の宣言）は値の無い初期形で、状態は人の確認待ち。混入の照合はまだ動かない（`run-isolation-check: false`）。始め方は `README.md` の「顧客の間の混入の検査を始める」

## 確認結果

- [ ] Required Verification（`MirumeAI/.github` の `scripts/ci/run_required_verification.py` を手元で流す）が PASS した（記録の行を書く）
- [ ] `{PROFILE}` が雛形の値の無い初期形のままである（人が確かめる。この最初の中身の Pull Request だけは作成者が自分で確かめてよい〔MirumeAI/development-docs#1485 の WK-1-a〕。値を足さない）
- [ ] merge した後に `python3 scripts/ci/new_customer_repo.py {plan.name} --check` を実行し、NG が無い

## 影響範囲

この Repository だけ。

## 顧客差分・Coreへの影響（該当する場合）

- 対象Component: Customer only
- 分類: 対象外

## Reviewerに確認してほしい点

案件の題名（「{plan.title}」）と案件の名前（`{plan.case}`）・Python の名前（`{plan.package}`）、`README.md` の「始め方」。
"""


def open_pull_request(api: Api, plan: Plan, base: str, sleep) -> tuple:
    """最初の中身を Pull Request にする。 `(説明, URL)`。

    **main へ直接入れない。** Branch を作って Pull Request にし、 Required
    Verification を通してから人が merge する。
    """
    name = plan.name
    st, _ = api.get(f"/repos/{ORG}/{name}/contents/CLAUDE.md?ref={base}")
    if st == "ok":
        return "最初の中身は既に main にある（飛ばした）", None
    _, prs = api.get(f"/repos/{ORG}/{name}/pulls?state=all&head={ORG}:{BRANCH}")
    if prs:
        pr = prs[0]
        if pr.get("state") == "closed" and not pr.get("merged_at"):
            raise ApiError("最初の Pull Request が merge されずに閉じられている:"
                           f" {pr.get('html_url')}。 開き直してください")
        return "Pull Request は既にある（飛ばした）", pr.get("html_url")
    st, _ = api.get(f"/repos/{ORG}/{name}/git/ref/heads/{BRANCH}")
    if st != "ok":
        head = _wait_for_branch(api, name, base, sleep)
        _, base_commit = api.get(f"/repos/{ORG}/{name}/git/commits/{head}")
        entries = [{"path": p, "mode": m, "type": "blob",
                    "content": d.decode("utf-8")}
                   for p, (m, d) in sorted(plan.tree.items())]
        tree = api.send("POST", f"/repos/{ORG}/{name}/git/trees",
                        {"base_tree": base_commit["tree"]["sha"],
                         "tree": entries})
        commit = api.send("POST", f"/repos/{ORG}/{name}/git/commits",
                          {"message": commit_message(plan),
                           "tree": tree["sha"], "parents": [head]})
        api.send("POST", f"/repos/{ORG}/{name}/git/refs",
                 {"ref": f"refs/heads/{BRANCH}", "sha": commit["sha"]})
    pr = api.send("POST", f"/repos/{ORG}/{name}/pulls",
                  {"title": PR_TITLE, "head": BRANCH, "base": base,
                   "body": pr_body(plan)})
    return "Pull Request を作った", pr.get("html_url")


def apply(api: Api, plan: Plan, repo, resume: bool, sleep=time.sleep) -> int:
    """作る。 **済んだものは飛ばす**（途中で止まっても続きから行える）。"""
    name = plan.name
    state = {"repo": repo, "url": None}

    def create():
        if state["repo"] is not None:
            return "既にある（飛ばした）"
        state["repo"] = api.send("POST", f"/orgs/{ORG}/repos", {
            "name": name,
            "description": plan.description,
            "private": True,
            "has_issues": True,
            "has_wiki": False,
            "has_projects": False,
            # 最初の commit が無いと Branch も Pull Request も作れない
            "auto_init": True,
            # 分類に「明示の値を要する」（require_explicit_values）ものがある
            # と、 作る要求の中に値が無ければ GitHub は作らずに 422 で断る
            # （既定値があっても当てない。 #179）。 計画の値を全部ここで渡し、
            # 手順 2 でも同じ値を入れる
            "custom_properties": dict(plan.properties),
        })
        return "作った（Private）"

    def classify():
        todo, kept = properties_to_set(api, plan, resume)
        if todo:
            api.send("PATCH", f"/repos/{ORG}/{name}/properties/values",
                     {"properties": [{"property_name": k, "value": v}
                                     for k, v in todo.items()]})
        msg = f"{len(todo)} 件を入れた" if todo else "入っている（飛ばした）"
        if kept:
            msg += "。 入っていた値を変えていない: " + _properties_line(kept)
        return msg

    def merge_settings():
        api.send("PATCH", f"/repos/{ORG}/{name}", dict(REPO_SETTINGS))
        return "Squash だけ、 merge 後に Branch を消す"

    def teams():
        for slug, perm in TEAMS:
            api.send("PUT", f"/orgs/{ORG}/teams/{slug}/repos/{ORG}/{name}",
                     {"permission": perm})
        return ", ".join(f"{s}={p}" for s, p in TEAMS)

    def dependabot():
        api.send("PUT", f"/repos/{ORG}/{name}/vulnerability-alerts")
        return "有効にした"

    def pull_request():
        base = (state["repo"] or {}).get("default_branch") or "main"
        msg, state["url"] = open_pull_request(api, plan, base, sleep)
        return msg

    def direct():
        # 権限は Team だけに付ける。 member が作ると作った人に直の admin が付きうるので外す。
        # 流した人を最後に外す（先に外すと、 ほかの人を外す権限が無くなる）
        _, me = api.get("/user")
        login = (me or {}).get("login")
        _, got = api.get(f"/repos/{ORG}/{name}/collaborators?affiliation=direct&per_page=100")
        logins = [c.get("login") for c in got or [] if c.get("login")]
        if not logins:
            return "直の協力者はいない（飛ばした）"
        order = sorted(x for x in logins if x != login) + [x for x in logins if x == login]
        for who in order:
            api.send("DELETE", f"/repos/{ORG}/{name}/collaborators/{who}")
        return (f"{len(order)} 人の直の権限を外した（権限は Team だけ）"
                + ("。 流した人の直の権限も外した" if login in logins else ""))

    steps = (("Repository", create), ("分類", classify),
             ("Merge の設定", merge_settings), ("Team の権限", teams),
             ("Dependabot Alerts", dependabot), ("最初の中身", pull_request),
             ("直の権限", direct))
    print("作ります")
    for i, (label, step) in enumerate(steps, 1):
        try:
            msg = step()
        except ApiError as e:
            print(f"  {i}/{len(steps)}  NG  {label}: {e}")
            print("\n止まりました。 原因を直してから、 --apply --resume を付けて"
                  "続きから実行してください。 済んだ手順は飛ばします。")
            return 1
        print(f"  {i}/{len(steps)}  OK  {label}: {msg}")
    print()
    if state["url"]:
        print(f"Pull Request: {state['url']}")
    print(f"Required Verification が PASS し、 {PROFILE} が雛形の値の無い初期形のままであることを確かめたら"
          "（この最初の中身の Pull Request だけは、 作成者が自分で確かめてよい。 MirumeAI/development-docs#1485 の"
          " WK-1-a）、 Squash and merge し、 次を実行してください（読み取りだけ）:")
    print(f"    python3 scripts/ci/new_customer_repo.py {name} --check")
    return 0


# --------------------------------------------------------------------------
# 確かめる（読み取りだけ）


class _AuditGh:
    """`org_audit.Gh` と同じ形（`get` と `unknown`）。 **読み取りだけ。**"""

    def __init__(self, api: Api) -> None:
        self.api, self.unknown = api, []

    def get(self, path: str, why: str):
        try:
            st, data = self.api.get(path)
        except ApiError as e:
            # Plan の制約は「機能が無い」という確定事実（org_audit と同じ）
            if org_audit.Gh._PLAN_MSG not in str(e):
                self.unknown.append(f"{why}: {e}")
            return None
        if st == "missing":
            self.unknown.append(f"{why}: Not Found (HTTP 404)")
            return None
        return data

    def enabled(self, path: str, why: str):
        """`org_audit.Gh.enabled` と同じ形（204 は有効・404 は無効・ほかは確かめられない）。"""
        try:
            st, _ = self.api.get(path)
        except ApiError as e:
            if org_audit.Gh._PLAN_MSG not in str(e):
                self.unknown.append(f"{why}: {e}")
            return None
        return st != "missing"


def audit_one(api: Api, name: str) -> tuple:
    """Organization 監査のうち、 この Repository の分。

    `(所見, Exception, 不明, 監査の一覧にあったか)`。 判定は
    `org_audit.py` そのものを使う（判定を 2 つにしない）。
    """
    gh = _AuditGh(api)
    org = org_audit.audit_org(gh)
    repos = org_audit.audit_repos(gh)
    local = org_audit.collect_local(ROOT, repos, gh)
    findings, exceptions = org_audit.classify(org, repos, local)
    return ([f for f in findings if f["repo"] == name],
            [e for e in exceptions if e["repo"] == name],
            [u for u in gh.unknown if u.startswith(f"{name} ")],
            name in repos)


def check(api: Api, plan: Plan, audit=audit_one) -> int:
    """作った結果を確かめる。 **書き込まない。**"""
    name = plan.name
    print(f"{ORG}/{name} を確かめます（読み取りだけ）\n")
    st, repo = api.get(f"/repos/{ORG}/{name}")
    if st == "missing":
        print(f"  {_label(NG)}  {ORG}/{name} が無い")
        return 1
    res = []

    def add(st, msg):
        res.append((st, msg))

    add(OK if repo.get("private") else NG,
        "Private" if repo.get("private") else "Private ではない")
    wrong = [f"{k}={repo.get(k)}" for k, v in REPO_SETTINGS.items()
             if repo.get(k) != v]
    add(NG if wrong else OK, "Merge は Squash だけ、 merge 後に Branch を消す"
        + (f"（違う: {', '.join(wrong)}）" if wrong else ""))

    _, teams = api.get(f"/repos/{ORG}/{name}/teams")
    have = {t["slug"]: t.get("permission") for t in teams or []}
    wrong = [f"{s}={have.get(s, 'なし')}" for s, p in TEAMS if have.get(s) != p]
    add(NG if wrong else OK, "Team の権限: "
        + ", ".join(f"{s}={p}" for s, p in TEAMS)
        + (f"（違う: {', '.join(wrong)}）" if wrong else ""))

    st, _ = api.get(f"/repos/{ORG}/{name}/vulnerability-alerts")
    add(OK if st == "ok" else NG,
        "Dependabot Alerts が" + ("有効" if st == "ok" else "無効"))

    base = repo.get("default_branch") or "main"
    _, tree = api.get(f"/repos/{ORG}/{name}/git/trees/{base}?recursive=1")
    paths = {e["path"] for e in (tree or {}).get("tree", [])
             if e.get("type") == "blob"}
    missing = [p for p in MUST_HAVE if p not in paths]
    if not missing:
        add(OK, f"Claude Code 一式・検査の workflow・宣言・製品のパッケージの宣言が {base} にある（{len(MUST_HAVE)} ファイル）")
    elif "CLAUDE.md" in missing:
        add(NG, f"Claude Code 一式と検査の workflow が {base} に無い"
                "（最初の Pull Request がまだ merge されていない）")
    else:
        # 製品のパッケージの骨組みは #216 で雛形に入れた。 それより前の雛形で作った Repository に無いのは正しい
        note = ("（前の雛形で作った Repository には製品のパッケージの骨組みが無いのが正しい。 足すかは人が決める）"
                if PYPROJECT in missing else "")
        # 納品書類の作業場所の骨組みは #393 で雛形に入れた。 今ある案件へは、 案件ごとの Pull Request で足す
        # （2026-12-10 の利用者の選択 1-a。 写しの同期の道具は、 写しを持たない Repository に足さない）
        if DOCS_GITIGNORE in missing:
            note += ("（#393 より前の雛形で作った Repository には納品書類の作業場所の骨組みが無い。"
                     " 案件ごとの Pull Request で足す）")
        add(NG, f"{base} に無い: {', '.join(missing)}{note}")

    _, now = api.get(f"/repos/{ORG}/{name}/properties/values")
    current = {p["property_name"]: p.get("value") for p in now or []}
    differ = {k: current.get(k) for k, v in plan.properties.items()
              if current.get(k) != v}
    if differ:
        add(NOTE, f"分類が作ったときの値と違う: {_properties_line(differ)}"
                  "（正しさは監査が見る）")

    findings, exceptions, unknown, listed = audit(api, name)
    if not listed:
        add(UNKNOWN, "Organization 監査の一覧に無い（監査できない）")
    for f in findings:
        add(NG, f"監査 [{f['severity']}] {f['message']}")
    for u in unknown:
        add(UNKNOWN, f"監査で確かめられない: {u}")
    if listed and not findings:
        note = (f"（Exception {len(exceptions)} 件: Plan の制約。"
                " 省略ではない）" if exceptions else "")
        add(OK, "Organization 監査の所見なし" + note)

    _show_results(res)
    print()
    bad = [r for r in res if r[0] in (NG, UNKNOWN)]
    print("問題ありません。" if not bad else
          f"NG または不明が {len(bad)} 件あります。")
    return 1 if bad else 0


# --------------------------------------------------------------------------


def main(argv=None, env=None, api: "Api | None" = None,
         src: "Source | None" = None, sleep=time.sleep) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", help="Repository の名前（customer-<会社>-<部品>）")
    ap.add_argument("--title", help="案件の題名（README の見出しなど）。 既定は Repository の名前から"
                                    "作る（customer-example-part → example part）。 案件の名前"
                                    "（Core が引く鍵）はいつも Repository の名前から作る（→ example-part）")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true",
                      help="作る（Organization の Owner か、 作ることを許された member が実行する）")
    mode.add_argument("--check", action="store_true",
                      help="作った結果を確かめる（読み取りだけ）")
    ap.add_argument("--resume", action="store_true",
                    help="--apply が途中で止まったとき、 続きから行う")
    a = ap.parse_args(argv)
    env = os.environ if env is None else env

    if a.resume and not a.apply:
        ap.error("--resume は --apply と一緒に使います")
    if a.apply and env.get("CLAUDECODE"):
        print("--apply は Claude Code の中からは実行できません。 Repository の"
              "設定は人が変えます（development-docs の D5）。\n"
              "ターミナルで、 Organization の Owner か、 作ることを許された member が"
              "実行してください。",
              file=sys.stderr)
        return 2

    props = dict(PROPERTIES)
    try:
        plan = make_plan(a.name, a.title, props,
                         src if src is not None else Source())
    except (ValueError, SourceError) as e:
        print(f"NG: {e}", file=sys.stderr)
        return 2

    api = api if api is not None else Api()
    try:
        if a.check:
            return check(api, plan)
        results, repo = preflight(api, plan, a.resume)
        if not a.apply:
            print(f"{ORG}/{plan.name} を作る計画です。 まだ何も変えていません。\n")
        print(f"  案件の題名  {plan.title}")
        print(f"  案件の名前  {plan.case}（開発の設定のファイルの名前・Core が案件を引く鍵）")
        print(f"  Python の名前  {plan.package}（製品のパッケージ。 src/{plan.package}/）")
        print(f"  説明        {plan.description}")
        print(f"  中身の出どころ  {ORG}/.github の {plan.commit[:7]}\n")
        print("確かめたこと（読み取りだけ）")
        _show_results(results)
        print()
        blocked = any(st != OK for st, _ in results)
        if not a.apply:
            show_plan(plan)
            print()
            print("NG または不明があるので、 このままでは --apply できません。"
                  if blocked else
                  "問題が無ければ、 --apply を付けて実行してください"
                  "（Organization の Owner か、 作ることを許された member）。")
            return 1 if blocked else 0
        if blocked:
            print("NG または不明があるので、 何も変えずに止めました。")
            return 1
        return apply(api, plan, repo, a.resume, sleep)
    except ApiError as e:
        print(f"NG: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
