#!/usr/bin/env python3
"""顧客 Repository の置き場と Git に入れる物が、 開発の標準から外れていないかを照らし、 外れを数える（#404）。

**なぜ要るか。** 開発の標準（development-docs の `01_getting_started/development_standard.md`）は、 顧客 Repository の根の
並びを事業の雛形と目標構造のとおりにし（1 章）、 生成物（PDF・docx などの組み上がった物）を Git に入れない（3 章）と
決めたが、 外れを見つける道具が無く、 文で守らせていた。 2026-12-17 の調べ（顧客 Repository 5 件の main）では、 生成物
1 件と、 決まりに無い根の置き場 1 件があった。 そこで、 **Pull Request が足した外れだけを止め、 今ある外れは数える**
（2026-12-17 の利用者の決定。 #404）。 数は、 物差し（開発の標準の 8 章の「標準から外れた所」。 道具は
development-docs#967）が読む 1 行の JSON で出す。

    python3 standard_layout_check.py --base-ref <基準の commit>
        Pull Request の差（基準と HEAD の共通の祖先から HEAD へ。 共通の祖先を読めなければ基準そのものから。 GitHub の
        Pull Request の checkout は merge の commit 1 つだけで、 その merge の commit と基準の差が Pull Request の差になる）で、
        次を止める（終了コード 1）。 名前の変更は、 消すと足すに分けて新しい名前の側を見る。 消したファイルは見ない。
          ・足したファイルのうち、 生成物の形（PDF と Office の文書・圧縮・モデルの重み。 試しの道具のコードの置き場
            `experiments/` の下では、 画像と数の配列も。 #586）か、 雛形の根の `.gitignore` と
            正本の `docs/マニュアル_仕様書/.gitignore`・`docs/技術仕様書/.gitignore` が外す形に当たる物（例外の一覧に当たる
            物を除く。 技術仕様書の置き場の物は、 写しを置く前の案件でも、 正本の型で照らす。 #436）
          ・根に足した置き場（基準の根に無い名前）のうち、 雛形の根・顧客案件を作る道具が足す物・決まりが認める物の外の物
            （事業の雛形がある案件だけ。 下の「事業の雛形」）
          ・根の開発の版の固定（`versions.dev.yaml`）のうち、 Pull Request が足した物・変えた物と、 宣言を変えて例外の外に
            した物（下の「開発の版の固定」）
        **今ある外れは止めない。** 基準にある生成物を変えた（作り直した）ファイルも、 Pull Request が足した外れではない
        ので止めずに数える（開発の標準の 3 章: 今 Git にある生成物は、 外すまで今の決まり〔原稿を直したら作り直す〕の
        まま）。 そのあと、 下の数を出す。
    python3 standard_layout_check.py
        基準が無い（Pull Request でない）ので止める照らしはせず、 そう出し、 下の数だけを出す（終了コード 0）。

**数えるだけの物**（HEAD の木。 止めない）: 根の置き場の外れ（雛形・道具・認める物・移る間の物の外）・移る間の前の形の
置き場・雛形にあって無い物・`docs/` の 2 段目の外れ（標準の 3 章の表の 2 つの置き場の外）・生成物（形ごと）・例外に
当たって数えなかった物。 数は、 標準出力の `standard-layout-counts: ` で始まる 1 行の JSON（`schema` の版と数だけ。
名前・道・値を入れない）。 物差しの道具はこの行を読む。

**顧客 Repository だけで照らす。** 見分けは Repository の名前（`customer-` で始まる。 顧客案件の Repository の名前の決まり
`customer-<会社>-<部品>`。 Organization 監査と Required Verification の道具も同じ頭で見分ける）。 名前は環境変数
`GITHUB_REPOSITORY`（GitHub の workflow と Required Verification の両方が、 検査する Repository の `<owner>/<名前>` を
渡す）から読み、 無ければ `CI_ROOT` の origin の GitHub の URL から読む（Required Verification がその変数を作るのと
同じ読み方）。 顧客 Repository でない木（Core・development-docs・この Repository など）と、 名前が分からない木では、
照らさずにそう出す（終了コード 0）。 Pull Request の中身では名前を変えられない。

**事業の雛形**: 雛形は事業ごとに持つ（開発の標準の 1 章。 今は外観検査の形だけで、 事業ごとの雛形は
development-docs#964）。 `versions.yaml` が雛形の無い事業の Core の組を宣言する案件（形の版 4 の `core_set:
machine_vision`。 development-docs の `customer_specific_development.md` の「マシンビジョンの Core（形の版 4）」）は、 根の
並びを数えるだけにする（根に足した置き場を止めず、 外れと無い物を数えない。 生成物の照らしは事業によらないので当てる）。
Pull Request では、 基準と HEAD の両方の宣言が雛形の無い組のときだけそうする（宣言を変えて照らしを緩めない）。

**開発の版の固定**（`versions.dev.yaml`。 #705）: 決まりは「顧客 Repository の `main` には入れない。 試す Issue の作業ツリーだけ
に置く」（development-docs の `03_customer_development/customer_specific_development.md` の「開発中の固定」と
`customer_repository_structure.md` の「プラットフォームの試しの venv」。 試しの venv を作る道具は作業ツリーのファイルを読み、
commit を要らない）。 そこで、 根の `versions.dev.yaml` を決まりが認める物（`ALLOWED_ROOT`）に入れず、 Pull Request が足した物・
変えた物（mode・種類・中身のどれか）と、 基準では例外だったのに宣言を変えて例外の外にした物を止める（事業の雛形の有無に
よらない）。 基準から変えずにある物は、 今ある外れとして止めずに知らせ、 根の置き場の外れに数える（事業の雛形がある
案件。 雛形の無い案件は根の並びを数えるだけ）。 決まりの例外はマシンビジョンの案件（`versions.yaml` の形の版 4 の
`core_set: machine_vision`。 目標構造の「マシンビジョンの案件の例外」）で、 雛形の見分けと同じく、 Pull Request では基準と
HEAD の両方の宣言がその組のときだけ外す（宣言を変えて緩めない）。

**例外の一覧**はこの道具の中に置き、 それぞれに決まりの文書の根拠を書く（全部の顧客 Repository に同じに効く決まりで、
Repository ごとの許しのファイルにすると、 外れを足す Pull Request がその許しも足せる。 この道具は顧客 Repository に写さず
正本から流すので、 一覧を変えるのはこの Repository の Pull Request〔守りの境。 人の判断が要る変更〕だけ）。

雛形（`templates/customer-project/`）は実行のときに読まない。 正本の検査は雛形の下を読まない物として扱う
（`gate_record.CANON_NOT_READ` の `templates/`）ので、 読むと、 雛形を変えた後に流し直さない検査の結果が変わる。 雛形の根の
並びと根の `.gitignore` の型は、 ここに同じ物を持ち、 雛形と同じであることをこの Repository の試験が照らす（雛形を変えたら、
同じ変更でここも直す）。 正本の `docs/マニュアル_仕様書/.gitignore` と `docs/技術仕様書/.gitignore`（#436）は、 実行のときに
この道具の置き場から読む（どちらかが無ければ照らせない）。

出す物は、 止めたファイルの Repository の中の道（制御文字は `?`）と種類、 数だけ（中身は読まない）。

終了コード: 0 は OK（照らす物が無いとき・顧客 Repository でないときも）、 1 は Pull Request が足した外れがある、 2 は
照らせない（引数の誤り・基準を読めない・git が動かない・正本の `.gitignore` が無い）。

見る Repository は `CI_ROOT`（無ければ今いる所）。 呼び出し側の中身はデータとして読むだけで、 実行しない。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数を外す（受け継いだ GIT_DIR などで、 CI_ROOT でない Repository を
# 見てしまわないように。 work-setup.py・evaluation_record_check.py と同じ）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

#: 正本の納品書類の作業場所の `.gitignore`（この Repository の根からの道。 実行のときに読む）
DOCS_GITIGNORE_REL = "docs/マニュアル_仕様書/.gitignore"
DOCS_GITIGNORE = Path(__file__).resolve().parents[2] / DOCS_GITIGNORE_REL
#: 正本の社内向けの技術仕様書の置き場の `.gitignore`（#436。 2026-12-19 の利用者の決定 a。 許す物を並べる形で、 すべてを外し、
#: dir・md・py と、 そのファイルだけを通す。 どの 素材/images/ も下は README.md だけで、 戻す dir は 1 段だけ〔決定 C〕。 一時の Repository の同じ道に置けば、
#: git の照らしでそのとおりに効く。 実行のときに読む）
TECH_GITIGNORE_REL = "docs/技術仕様書/.gitignore"
TECH_GITIGNORE = Path(__file__).resolve().parents[2] / TECH_GITIGNORE_REL

#: 雛形（`templates/customer-project/`）の根の並び（試験が雛形と比べる）。 `experiments` は試しの道具のコードの置き場
#: （#586。 MirumeAI/development-docs#1214 の 2026-12-22 の利用者の決定 1-a。 中の生成物の形は、 ほかの置き場と同じに止め、
#: 画像と数の配列も止める〔下の `PLACE_KINDS`〕）
TEMPLATE_ROOT = frozenset({
    ".github", ".gitignore", "CLAUDE.md", "README.md", "acceptance", "config", "customer-profile.yaml", "deploy",
    "deployment", "dev", "docs", "evaluation", "experiments", "machines", "pyproject.toml", "recipes", "release",
    "requirements", "src", "tests", "validation", "versions.yaml"})
#: 顧客案件の Repository を作る道具（`new_customer_repo.py`）が、 雛形のほかに正本から写し・作る物の根（ガードと
#: 設定。 `FROM_CANONICAL`・`SETTINGS`。 試験が比べる。 前はガードの回帰テストの写しの `scripts` もあったが、 写しを
#: やめた。 MirumeAI/.github#604）
TOOL_ROOT = frozenset({".claude"})
#: 雛形の根の `.gitignore` の型の行（注と空の行を除いた並び。 試験が雛形と比べる）
TEMPLATE_IGNORE = (
    "/PDM/", "/Image-Acquisition-PDM/", "/GDM-inspection/", "/GDM-inspection-engine/",
    "__pycache__/", "*.py[cod]", "*.egg-info/", "/build/", "/dist/",
    "*.lic", ".env", ".env.*", "!.env.example", "*.key", "*.pem", "*.p12", "*.pfx", "secrets/")

#: 例外の一覧: 決まりの文書が根に置くのを認めている物（雛形の外）。 **決まりの文書を変えてから足す**。 開発の版の固定
#: （`versions.dev.yaml`）は、 決まりが顧客 Repository の `main` に入れないと決めたので（2026-12-17 の利用者の決定。
#: development-docs の `customer_specific_development.md` の「開発中の固定」）、 ここに置かず、 下の `DEV_PIN` で照らす（#705）
ALLOWED_ROOT = {
    ".ci-ignore":
        "機械チェックの対象外（basic_checks.py が根から読む）。 development-docs の 00_management/records/as_is_inventory.md"
        " の D7（Repository ごとの検査の対象外は、 script の外の許しのファイルに理由つきで書く）",
    ".ci-imports-allow": "依存の宣言の対象外（import_check.py が根から読む）。 同じく D7",
    ".ci-copy-allow": "写しの照合の対象外（copy_sync_check.py が根から読む）。 同じく D7",
    ".ci-leak-allow": "現場の値の混入の検査の対象外（customer_data_check.py が根から読む）。 同じく D7",
}
#: 例外の一覧: 移る間の前の形の置き場（development-docs の 03_customer_development/customer_repository_structure.md の
#: 「移る間の扱い」の表。 今ある機体が使う間だけ残し、 行き先は src/<パッケージ>/）。 今あれば外れに数えず別に数え、
#: **新しく足すのは止める**（表は、 今ある物を移すまで残す扱いで、 足すことは認めていない）
TRANSITIONAL_ROOT = {
    "app": "製品アプリの前の置き場（雛形からは外した。 MirumeAI/.github#217）",
    "plugins": "差し込む部品の前の置き場（雛形からは外した。 MirumeAI/.github#175）",
}
#: 例外の一覧: 生成物の形でも数えない置き場（開発の標準の 3 章: スキルの assets/ にある docx の型は素材で、 生成物では
#: ない）
EXCEPTED_GENERATED = re.compile(r"\.claude/skills/[^/]+/assets/")

#: 生成物の形（拡張子。 大文字と小文字を問わない）。 2026-12-17 の調べの並びから、 素材や試験の材料にもなる形（画像・
#: 数の配列・ログなど）を除き、 組み上がった物だけに絞った
GENERATED_KINDS = (
    ("documents", "PDF・Office の文書", (".pdf", ".doc", ".docx", ".docm", ".dotx", ".dotm", ".xls", ".xlsx", ".xlsm",
                                        ".xlsb", ".xltx", ".ppt", ".pptx", ".pptm", ".potx", ".ppsx")),
    ("archives", "圧縮", (".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz")),
    ("weights", "モデルの重み", (".pt", ".pth", ".onnx", ".ckpt", ".safetensors", ".engine", ".tflite")),
)
#: 置き場の下だけで生成物とする形（置き場の頭・形の名前・呼び方・拡張子。 大文字と小文字を問わない）。 試しの道具のコードの
#: 置き場（`experiments/`）はコードと README だけを置き（MirumeAI/development-docs#1214 の決定 1-a）、 試しの出力は作業ルートに
#: 置くので、 ほかの置き場では素材や試験の材料にもなる形（画像・数の配列）も、 この置き場の下だけは止める（2026-12-22 の
#: 利用者の決定 3-a。 #586）。 ほかの置き場の扱いは変えない
EXPERIMENTS_PLACE = "experiments/"
PLACE_KINDS = (
    (EXPERIMENTS_PLACE, "experiment_images", "画像。 experiments/ の下",
     (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif", ".avif", ".jfif")),
    (EXPERIMENTS_PLACE, "experiment_arrays", "数の配列。 experiments/ の下", (".npy", ".npz")),
)
#: 生成物の形の名前と呼び方（数の行の鍵 `generated_<名前>` と出力の並び）
KIND_TITLES = tuple((key, title) for key, title, _ in GENERATED_KINDS) \
    + tuple((key, title) for _, key, title, _ in PLACE_KINDS)
IGNORED_FORM ="正本の .gitignore（雛形の根・納品書類の作業場所・技術仕様書の置き場）が外す形"

#: `docs/` の 2 段目の置き場（開発の標準の 3 章の表: 納品書類と社内向けの技術仕様書）
DOCS_PLACES = frozenset({"マニュアル_仕様書", "技術仕様書"})

#: 雛形の無い事業の Core の組（`versions.yaml` の形の版 4 の `core_set`）
NO_TEMPLATE_CORE_SETS = {"machine_vision": "マシンビジョン"}

#: 開発の版の固定（根の名前。 #705）。 顧客 Repository の `main` に入れず、 試す Issue の作業ツリーだけで使う（development-docs の
#: `03_customer_development/customer_specific_development.md` の「開発中の固定」と、 `customer_repository_structure.md` の
#: 「プラットフォームの試しの venv」）
DEV_PIN = "versions.dev.yaml"
#: 根の開発の版の固定を `main` に置いてよい Core の組（決まりの例外。 目標構造の「マシンビジョンの案件の例外」: 「`main` に
#: 入れない」をこの組に当てない）。 雛形の有無の見分け（`NO_TEMPLATE_CORE_SETS`）と別の決まりなので、 別に持つ
DEV_PIN_CORE_SETS = {"machine_vision": "マシンビジョン"}
DEV_PIN_RULE = "development-docs の 03_customer_development/customer_specific_development.md の「開発中の固定」"
_CORE_SET = re.compile(r"^core_set:[ \t]*([\"']?)([A-Za-z0-9_-]+)\1[ \t]*(?:#.*)?$", re.M)

#: 顧客 Repository の名前の頭（`new_customer_repo.NAME_RE`・`org_audit.CUSTOMER_PREFIX` と同じ）
CUSTOMER_PREFIX = "customer-"
_GITHUB_URL = re.compile(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$")

#: 数の 1 行の頭と形の版（物差しの道具が読む。 形を変えたら版を上げる）
COUNTS_PREFIX = "standard-layout-counts: "
SCHEMA = 1

#: 基準の commit（版の記録の検査の `--base-ref` と同じ形。 オプションと取り違えない）
_HEX_REF = re.compile(r"[0-9a-f]{7,40}")
USAGE = ("使い方: standard_layout_check.py [--base-ref <基準の commit>]\n"
         "  基準を渡さなければ、 止める照らしはせず数だけを出します（Pull Request でないとき）")
STANDARD = "development-docs の 01_getting_started/development_standard.md の 1 章・3 章"


class CannotCheck(Exception):
    pass


def _git(root: Path, *args: str, stdin: "bytes | None" = None, env: "dict | None" = None) -> "tuple[int, bytes]":
    try:
        r = subprocess.run(["git", "-C", str(root), *args], input=stdin, capture_output=True, env=env)
    except OSError:
        raise CannotCheck("git を動かせません") from None
    return r.returncode, r.stdout


def _shown(rel: str) -> str:
    """出力に出す道（制御文字と、 UTF-8 でない名前の字を `?` にして、 行を偽らせない）。"""
    return "".join("?" if ord(c) < 0x20 or ord(c) == 0x7F or 0xD800 <= ord(c) <= 0xDFFF else c for c in rel)


def repository_name(root: Path) -> "str | None":
    """検査する Repository の `<owner>/<名前>`（`GITHUB_REPOSITORY`、 無ければ origin の GitHub の URL）。 分からなければ None。"""
    name = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if name:
        return name
    rc, out = _git(root, "remote", "get-url", "origin")
    m = _GITHUB_URL.search(os.fsdecode(out).strip()) if rc == 0 else None
    return f"{m.group(1)}/{m.group(2)}" if m else None


def is_customer(name: str) -> bool:
    return name.rsplit("/", 1)[-1].lower().startswith(CUSTOMER_PREFIX)


def generated_kind(rel: str) -> "str | None":
    """生成物の形なら、 形の名前（`GENERATED_KINDS` の 1 つ目か、 置き場の下なら `PLACE_KINDS` の 2 つ目）。"""
    low = rel.rsplit("/", 1)[-1].lower()
    for key, _, suffixes in GENERATED_KINDS:
        if low.endswith(suffixes):
            return key
    for place, key, _, suffixes in PLACE_KINDS:
        if rel.startswith(place) and low.endswith(suffixes):
            return key
    return None


def excepted(rel: str) -> bool:
    """生成物の形でも数えない置き場か（例外の一覧）。"""
    return EXCEPTED_GENERATED.match(rel) is not None


def _canon_gitignores() -> "tuple[tuple[str, Path, str], ...]":
    """正本の置き場ごとの `.gitignore`（Repository の中の道・正本の道・呼び方）。 試験が道を差し替えられるよう、 呼ぶ時に組む。"""
    return ((DOCS_GITIGNORE_REL, DOCS_GITIGNORE, "納品書類の作業場所"),
            (TECH_GITIGNORE_REL, TECH_GITIGNORE, "社内向けの技術仕様書の置き場"))


def ignored_by_canon(paths: "list[str]") -> "set[str]":
    """正本の `.gitignore`（雛形の根の型と、 納品書類の作業場所・技術仕様書の置き場の正本）が外す道。 3 つを同じ置き場に
    置いた一時の Repository で `git check-ignore` を引く（ファイルそのものは置かない。 道の途中の dir は dir として照らされる）。
    この機械の git の設定（共通の除外のファイルなど）は読まない。 照らす Repository の `.gitignore` も読まない（Pull Request が
    外す形を変えても、 写しを置いていなくても、 照らしは変わらない）。"""
    canon = _canon_gitignores()
    for rel, path, what in canon:
        if not path.is_file():
            raise CannotCheck(f"正本の{what}の .gitignore がありません（{rel}）")
    if not paths:
        return set()
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with tempfile.TemporaryDirectory(prefix="standard-layout-") as td:
        tmp = Path(td)
        (tmp / "template").mkdir()
        repo = tmp / "repo"
        rc, _ = _git(tmp, "init", "-q", f"--template={tmp / 'template'}", str(repo), env=env)
        if rc != 0:
            raise CannotCheck("照らしの一時の Repository を作れません")
        (repo / ".gitignore").write_text("\n".join(TEMPLATE_IGNORE) + "\n", encoding="utf-8")
        for rel, path, _ in canon:
            place = repo / rel
            place.parent.mkdir(parents=True)
            place.write_bytes(path.read_bytes())
        # 道の頭に `./` を付ける（`:` で始まる名前を pathspec の印と読ませない。 出る道にも付く）
        rc, out = _git(repo, "-c", f"core.excludesFile={tmp / 'none'}", "check-ignore", "--no-index", "--stdin", "-z",
                       stdin=b"".join(b"./" + os.fsencode(p) + b"\0" for p in paths), env=env)
    if rc not in (0, 1):
        raise CannotCheck("正本の .gitignore と照らせません")
    return {os.fsdecode(p)[2:] for p in out.split(b"\0") if p}


def tracked(root: Path, rev: str) -> "list[str]":
    """`rev` の木の全部の道（ファイル・リンク・submodule）。"""
    rc, out = _git(root, "ls-tree", "-r", "-z", "--full-tree", "--name-only", rev)
    if rc != 0:
        raise CannotCheck(f"木を読めません（{rev[:12]}）")
    return [os.fsdecode(p) for p in out.split(b"\0") if p]


def top_names(root: Path, rev: str) -> "set[str]":
    rc, out = _git(root, "ls-tree", "-z", "--full-tree", "--name-only", rev)
    if rc != 0:
        raise CannotCheck(f"木を読めません（{rev[:12]}）")
    return {os.fsdecode(p) for p in out.split(b"\0") if p}


def core_set(root: Path, rev: str) -> "str | None":
    """`rev` の `versions.yaml` が宣言する Core の組（形の版 4 の `core_set`。 無い・1 つに決まらなければ None）。"""
    rc, out = _git(root, "cat-file", "blob", f"{rev}:versions.yaml")
    if rc != 0:
        return None
    found = {m.group(2) for m in _CORE_SET.finditer(out.decode("utf-8", "replace"))}
    return found.pop() if len(found) == 1 else None


def has_versions(root: Path, rev: str) -> bool:
    return _git(root, "cat-file", "-e", f"{rev}:versions.yaml")[0] == 0


def pr_changes(root: Path, base: str) -> "tuple[str, list[str], list[str]]":
    """差の起点の commit と、 足したファイル・変えたファイル（基準にある物）。"""
    rc, _ = _git(root, "cat-file", "-e", f"{base}^{{commit}}")
    if rc != 0:
        raise CannotCheck("基準の commit を読めません（Pull Request の基準を取れたか確かめる）")
    rc, _ = _git(root, "rev-parse", "--verify", "-q", "HEAD^{commit}")
    if rc != 0:
        raise CannotCheck("HEAD を読めません")
    rc, mb = _git(root, "merge-base", base, "HEAD")
    start = mb.decode("ascii", "replace").strip() if rc == 0 and mb.strip() else base
    rc, out = _git(root, "diff", "--name-status", "--no-renames", "--diff-filter=d", "-z", start, "HEAD")
    if rc != 0:
        raise CannotCheck("基準からの差を読めません")
    parts = [os.fsdecode(p) for p in out.split(b"\0")]
    added, changed = [], []
    for status, rel in zip(parts[0::2], parts[1::2]):
        (added if status == "A" else changed).append(rel)
    return start, sorted(added), sorted(changed)


def has_template(root: Path, start: "str | None") -> "tuple[bool, str | None]":
    """事業の雛形がある案件か（無ければ、 宣言した Core の組）。 Pull Request では、 基準と HEAD の両方の宣言が雛形の無い組の
    ときだけ、 雛形が無いとする（基準に versions.yaml が無いときは HEAD の宣言で決める）。"""
    head = core_set(root, "HEAD")
    if head not in NO_TEMPLATE_CORE_SETS:
        return True, None
    if start is not None and has_versions(root, start) and core_set(root, start) != head:
        return True, None
    return False, head


def root_entry(root: Path, rev: str, name: str) -> "str | None":
    """`rev` の木の根の `name` の項（mode・種類・object の並び。 無ければ None）。 名前は字のまま照らす。"""
    rc, out = _git(root, "--literal-pathspecs", "ls-tree", "-z", "--full-tree", rev, "--", name)
    if rc != 0:
        raise CannotCheck(f"木を読めません（{rev[:12]}）")
    for item in out.split(b"\0"):
        meta, _, path = item.partition(b"\t")
        if path == os.fsencode(name):
            return meta.decode("ascii", "replace")
    return None


def dev_pin_excepted(root: Path, start: "str | None") -> "str | None":
    """根の開発の版の固定を `main` に置いてよい組なら、 その組（決まりの例外。 無ければ None）。 Pull Request では、 基準と HEAD
    の両方の宣言が例外の組のときだけ（基準に versions.yaml が無いときは HEAD の宣言で決める。 `has_template` と同じ読み方）。"""
    head = core_set(root, "HEAD")
    if head not in DEV_PIN_CORE_SETS:
        return None
    if start is not None and has_versions(root, start) and core_set(root, start) != head:
        return None
    return head


def dev_pin_state(root: Path, start: "str | None") -> "tuple[str | None, str | None]":
    """HEAD の根の開発の版の固定の扱い: (止める理由, 知らせ)。 HEAD に無ければ (None, None)。 止めるのは、 Pull Request が
    足した物・変えた物と、 基準では例外の組の物だったのに宣言を変えて例外の外にした物。 基準から変えずにある物は止めずに
    知らせる（今ある外れ）。"""
    head = root_entry(root, "HEAD", DEV_PIN)
    if head is None:
        return None, None
    declared = dev_pin_excepted(root, start)
    if declared is not None:
        return None, (f"根の開発の版の固定（{DEV_PIN}）: あり。 決まりの例外（versions.yaml の core_set が {declared}"
                      f"〔{DEV_PIN_CORE_SETS[declared]}の案件〕。 目標構造の「マシンビジョンの案件の例外」）なので、 止めません")
    def kept(where: str) -> str:
        return (f"参考: 根の開発の版の固定（{DEV_PIN}）が{where}あります（今ある外れなので止めません。 顧客 Repository の"
                f" main に入れない物なので、 外す。 {DEV_PIN_RULE}）")

    if start is None:
        return None, kept("")
    base = root_entry(root, start, DEV_PIN)
    if base is None:
        return "Pull Request が足した", None
    if base != head:
        return "Pull Request が変えた", None
    if core_set(root, start) in DEV_PIN_CORE_SETS:
        return "基準では決まりの例外の組の物だったが、 Pull Request が versions.yaml の宣言を変えて例外の外にした", None
    return None, kept("基準から")


def count(paths: "list[str]", template: bool, ignored: "set[str]") -> dict:
    """HEAD の木の外れの数（名前・道を入れない）。"""
    roots = {p.split("/", 1)[0] for p in paths}
    out: dict = {"tracked": len(paths), "root_entries": len(roots)}
    if template:
        known = TEMPLATE_ROOT | TOOL_ROOT
        out.update(root_outside=len(roots - known - set(ALLOWED_ROOT) - set(TRANSITIONAL_ROOT)),
                   root_transitional=len(roots & set(TRANSITIONAL_ROOT)),
                   root_allowed=len(roots & set(ALLOWED_ROOT)),
                   root_missing=len(known - roots))
    else:
        out.update(root_outside=None, root_transitional=None, root_allowed=None, root_missing=None)
    docs_second = {unicodedata.normalize("NFC", p.split("/")[1]) for p in paths
                   if p.startswith("docs/") and p.count("/") >= 1}
    out["docs_outside"] = len(docs_second - DOCS_PLACES)
    kinds = {key: 0 for key, _ in KIND_TITLES}
    kinds["ignored_form"] = 0
    skipped = 0
    for p in paths:
        kind = generated_kind(p) or ("ignored_form" if p in ignored else None)
        if kind is None:
            continue
        if excepted(p):
            skipped += 1
            continue
        kinds[kind] += 1
    out["generated"] = sum(kinds.values())
    out.update({f"generated_{k}": v for k, v in kinds.items()})
    out["generated_excepted"] = skipped
    return out


def counts_line(data: dict) -> str:
    return COUNTS_PREFIX + json.dumps({"schema": SCHEMA, **data}, ensure_ascii=True, separators=(",", ":"))


def main(argv: "list[str] | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(os.environ.get("CI_ROOT", ".")).resolve()
    # **知らない引数で、 黙って照らしを飛ばさない**（基準は commit の 16 進 7〜40 字だけ）
    if args and not (len(args) == 2 and args[0] == "--base-ref" and _HEX_REF.fullmatch(args[1])):
        print(USAGE, file=sys.stderr)
        return 2
    base = args[1] if args else None
    print(f"標準の置き場と生成物（{STANDARD}。 雛形と正本の .gitignore と照らす）")
    try:
        name = repository_name(root)
        if name is None or not is_customer(name):
            why = ("Repository の名前が分からない（GITHUB_REPOSITORY も origin の GitHub の URL も無い）" if name is None
                   else f"顧客 Repository でない（名前が {CUSTOMER_PREFIX} で始まらない）")
            print(f"{why}ので、 照らしません")
            print(counts_line({"customer": None if name is None else False}))
            return 0
        start = added = changed = None
        if base is not None:
            start, added, changed = pr_changes(root, base)
        template, declared = has_template(root, start)
        paths = tracked(root, "HEAD")
        ignored = ignored_by_canon(sorted(set(paths) | set(added or ())))
        new_roots = sorted(top_names(root, "HEAD") - top_names(root, start)) if start is not None else []
        dev_stop, dev_note = dev_pin_state(root, start)
    except CannotCheck as e:
        print(f"照らせません: {e}", file=sys.stderr)
        return 2

    if template:
        print("事業の雛形: あり（根の並びを雛形と照らす）")
    else:
        print(f"事業の雛形: なし（versions.yaml の core_set が {declared}〔{NO_TEMPLATE_CORE_SETS[declared]}〕。"
              " 事業ごとの雛形は development-docs#964。 根の並びは数えるだけにする）")
    stopped_files: "list[tuple[str, list[str]]]" = []
    stopped_roots: "list[str]" = []
    kept = 0
    if start is None:
        print("基準が無い（Pull Request でない）ので、 Pull Request が足した外れは照らしません"
              "（Pull Request では --base-ref で基準を渡す）。 数だけを出します")
    else:
        print(f"照らす Pull Request の変更: 足したファイル {len(added)}・変えたファイル {len(changed)}"
              f"（基準からの差〔{start[:12]} から HEAD〕。 消したファイルは見ない）")
        for rel in added:
            if excepted(rel):
                continue
            why = []
            kind = generated_kind(rel)
            if kind is not None:
                why.append("生成物の形（" + dict(KIND_TITLES)[kind] + "）")
            if rel in ignored:
                why.append(IGNORED_FORM)
            if why:
                stopped_files.append((rel, why))
        kept = sum(1 for rel in changed
                   if not excepted(rel) and (generated_kind(rel) is not None or rel in ignored))
        if template:
            known = TEMPLATE_ROOT | TOOL_ROOT | set(ALLOWED_ROOT)
            # 開発の版の固定は、 雛形の有無によらず下の専用の照らしで止める（同じ物を 2 度数えない）
            stopped_roots = [n for n in new_roots if n not in known and n != DEV_PIN]
        for rel, why in stopped_files:
            print(f"NG: {_shown(rel)}")
            for w in why:
                print(f"  - {w}（Git に入れない。 開発の標準の 3 章）")
        for n in stopped_roots:
            what = "移る間の前の形の置き場（今ある物を移すまで残すだけで、 新しく足さない）" if n in TRANSITIONAL_ROOT \
                else "雛形と決まりの外の置き場"
            print(f"NG: {_shown(n)}（根に足した、 {what}。 開発の標準の 1 章）")
        if dev_stop is not None:
            print(f"NG: {DEV_PIN}（根の開発の版の固定。 {dev_stop}。 顧客 Repository の main に入れず、 試す Issue の"
                  f"作業ツリーだけで使う〔この Pull Request から外す〕。 {DEV_PIN_RULE}）")
    stopped_dev = 0 if dev_stop is None else 1
    stopped_root_count = len(stopped_roots) + stopped_dev

    data = {"customer": True, "template": template, **count(paths, template, ignored)}
    data.update(pr_checked=start is not None,
                pr_stopped_generated=len(stopped_files) if start is not None else None,
                pr_stopped_root=stopped_root_count if start is not None else None,
                pr_changed_existing=kept if start is not None else None)
    gen = "・".join(f"{t} {data['generated_' + k]}" for k, t in KIND_TITLES)
    root_text = (f"根の置き場の外れ {data['root_outside']}・移る間の前の形の置き場 {data['root_transitional']}・"
                 f"雛形にあって無い物 {data['root_missing']}" if template else f"根の置き場 {data['root_entries']}")
    print(f"今ある外れ（HEAD の木。 数えるだけで止めません）: {root_text}・docs/ の 2 段目の外れ {data['docs_outside']}・"
          f"生成物 {data['generated']}（{gen}・{IGNORED_FORM} {data['generated_ignored_form']}。"
          f" 例外〔スキルの assets/〕で数えなかった物 {data['generated_excepted']}）")
    if kept:
        print(f"参考: Pull Request が変えた、 基準にある生成物 {kept}（今ある外れなので止めません。 外すまでは今の決まりの"
              "まま。 開発の標準の 3 章）")
    if dev_note is not None:
        print(dev_note)
    print(counts_line(data))
    if stopped_files or stopped_root_count:
        print(f"結果: FAIL（Pull Request が足した外れ: 生成物 {len(stopped_files)}・根の置き場 {stopped_root_count}）")
        print("  生成物は Git の外に置き、 Git には原稿・素材・組み立ての道具だけを入れる。 根に置き場が要るときは、"
              " 先に雛形と目標構造を直すよう改善依頼で頼む（開発の標準の 1 章・5 章）")
        return 1
    print("結果: PASS" + ("" if start is not None else "（照らす Pull Request の変更なし）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
