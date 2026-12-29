#!/usr/bin/env python3
"""開発の標準の 8 章の物差しを、 GitHub と正本の道具から読むだけで数える（MirumeAI/development-docs#967。 #518）。

**なぜ要るか。** 開発の標準（development-docs の `01_getting_started/development_standard.md`）の 8 章は、 標準化が
できたかを毎月 1 回、 同じ数え方で見ると決めた（2026-12-10 の利用者の決定。 development-docs#958）。 前の数え（#958 の
2026-12-10・12-11 の調べ）は、 その時の一時の script と題の語の目安で、 数え方が残らなかった。 そこで数え方をこの道具に
書き、 道具で数える。 **数え方は下の `ROWS`（8 章の表の行と 1 対 1）に、 何を・どこから・どの期間で数えるかを書く。**
数え方を変えたら `METHOD` を上げる（前の月の値と比べるときに、 同じ数え方かを JSON で見分ける）。

    python3 scripts/platform/standard_metrics.py --month 2026-12 [--json <道>] [--markdown <道>]
    python3 scripts/platform/standard_metrics.py --from 2026-12-01 --to 2026-12-17 [...]
        1 か月の中の期間（日本の時刻の日で、 両端を含む）を数え、 物差しごとの値と数え方の版を 1 つの JSON に、 人が読む
        表を Markdown に書く（道を渡さなければ、 Markdown を標準出力に出す）。 期間の終わりが流した時より後なら、 流した
        時までを数え、 月の途中と書く。 Organization の Repository を GitHub から読むので、 数分かかる。

**GitHub には書き込まない。** `gh api <道>`（GET。 値を渡す旗・方法の旗・入力の旗を付けない）だけを使い、 道の形も照らす
（`GhReader`）。 数を記録する所（development-docs#967 のコメントか、 development-docs の記録の置き場）は、 この道具の外で
プラットフォームのセッションが書く。

**数えられない物差しは数えない。** 決まった数え方が無い・GitHub と正本の道具から読めない物は、 値を出さずに「数えない」と
理由を出す（目安の数で埋めない）。 一部だけ数えられる物差しは、 数えた所と数えない所を分けて出す。

**顧客 Repository は記号と数だけで出す。** 名前・道・題・Branch の名前・値は、 JSON にも表にも出さない。 記号は、
写しの同期の道具（`scripts/ci/sync_copies.py`）が付けて、 一度付けたら変えない別名（`aliases.json` の `c<数>`。 既定は
`~/.cache/mirumeai/sync-copies/aliases.json`。 この Repository の外の手元のファイルで、 Public に入れない）を読むだけにする
（名前の abc 順で付けると、 Repository が増えたときに記号が動き、 月ごとの値を比べられない）。 別名の無い顧客 Repository が
あれば、 自分で付けずに止まる（写しの同期の道具の `plan` を流すと付く）。 名前を出してよい Repository は、 写しの同期の道具が
名前を出す物（`KNOWN`）と正本だけ（`CORES`・`INFRA`。 試験が比べる）で、 そのどちらでもない Repository があれば止まる
（数え方の表に足すまで、 どの種類か決めない）。 書き出す前に、 読んだ顧客 Repository の名前・題・Branch の名前・記録の名前が
出力に入っていないかを照らし、 入っていれば書かずに止まる（`LeakError`）。

終了コード: 0 は書けた、 2 は数えられない（引数の誤り・GitHub を読めない・別名が無い・知らない Repository・出力に名前が入る）。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import base64
import calendar
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    """この Repository の `scripts/ci/` の検査を道で読み込む（名前の import にしない。 依存の宣言漏れの検査は、 同じ置き場の
    物のほかを外の依存と読むため。 評価の記録の型の検査が `work-setup.py` を読む形と同じ）。"""
    spec = importlib.util.spec_from_file_location(f"_{name}_for_standard_metrics", HERE.parent / "ci" / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


#: 評価の記録の型の検査（照らしは `work-setup.py` の `check_record`）と、 標準の置き場と生成物の検査（数の 1 行の JSON）
ERC = _load("evaluation_record_check")
SLC = _load("standard_layout_check")

ORG = "MirumeAI"
#: 出す JSON の形の版（形を変えたら上げる）
SCHEMA = 1
#: 数え方の版（`ROWS` の数え方・分け方の表を変えたら上げる）
METHOD = 1
#: 期間の日の区切り（日本の時刻）
JST = timezone(timedelta(hours=9))
STANDARD = "development-docs の 01_getting_started/development_standard.md の 8 章"

#: 名前を出してよい Repository（顧客の名前ではない）。 写しの同期の道具の `KNOWN` と正本（試験が比べる）
CORES = ("GDM-inspection", "GDM-inspection-engine", "GDM-machine-vision", "GDM-machine-vision-engine")
INFRA = ("development-docs", ".github", ".github-private", "dev-portal", "docker-setup")
#: 決まりの文書の Repository
RULES_REPO = "development-docs"
#: 顧客 Repository の名前の頭（標準の置き場の検査・Organization 監査と同じ）
CUSTOMER_PREFIX = SLC.CUSTOMER_PREFIX
#: 写しの同期の道具の別名（その道具の状態の置き場。 この Repository の外）
DEFAULT_ALIASES = Path.home() / ".cache" / "mirumeai" / "sync-copies" / "aliases.json"
CUSTOMER_ALIAS = re.compile(r"^c[1-9][0-9]*$")

# ---------------------------------------------------------------- 8 章の表の行と数え方（1 対 1）
#: 物差しの行。 `name` は 8 章の表の「物差し」の列の言葉のまま。 `what`・`where`・`period` が数え方
ROWS = (
    {"row": 1, "id": "mainline_share",
     "name": "merge した Pull Request のうち、本筋（製品・Core の機能と実験）の割合",
     "what": "期間の中に既定の Branch へ merge した Pull Request を、下の分け方（CATEGORY_ORDER）で 1 つの種類に分け、"
             "本筋の数を全部の数で割る。変えたファイルを読み切れない Pull Request（3000 を超える）は、分けずに両方から除き、数を出す",
     "where": "Organization の全部の Repository（保管だけの物を除く）の Pull Request の一覧と変えたファイル（GitHub）",
     "period": "merge した時（日本の時刻）が期間の初めの日の 0 時から終わりの日の次の日の 0 時の前まで"},
    {"row": 2, "id": "sync_prs",
     "name": "写しの同期の Pull Request の数（月）",
     "what": "1 と同じ Pull Request のうち、写しの同期の種類（Branch の名前が写しの同期の道具の形 `feature/<番号>-sync-copies`）の数",
     "where": "1 と同じ", "period": "1 と同じ"},
    {"row": 3, "id": "rules_prs",
     "name": "決まりの文書を変える Pull Request の数（月）",
     "what": "1 と同じ Pull Request のうち、写しの同期でなく、development-docs の決まりの文書（`00_`〜`05_` の下と根の `.md`）を"
             " 1 つでも変えた物の数",
     "where": "1 と同じ", "period": "1 と同じ"},
    {"row": 4, "id": "claude_md_chars",
     "name": "development-docs の `CLAUDE.md` の大きさ",
     "what": "`CLAUDE.md` の字の数（UTF-8 として読んだ文字の数。改行を含み、頭の BOM は数えない。#958・#963 の字の数と同じ数え方）",
     "where": "development-docs の既定の Branch の、期間の終わりの時の最後の commit の `CLAUDE.md`（GitHub）",
     "period": "期間の終わりの時の状態"},
    {"row": 5, "id": "evaluation_records_conforming",
     "name": "評価の記録のうち、2 章の型どおりの物",
     "what": "顧客 Repository の `evaluation/` の下の記録（置き場の説明 `evaluation/README.md` を除く全部のファイル。評価の記録の型の"
             "検査と同じ）を、評価の記録の型の照らし（`work-setup.py` の `check_record`）に通し、外れの無い物の数を全部の数で割る",
     "where": "顧客 Repository の既定の Branch の、期間の終わりの時の最後の commit の木と中身（GitHub）",
     "period": "期間の終わりの時の状態"},
    {"row": 6, "id": "unowned_over_7_days",
     "name": "7 日を超えて残る、持ち主の分からない物（Branch・作業ツリー・作業の場所）",
     "what": "Branch: 既定の Branch でなく、開いた Pull Request の head でなく、Core の長期 Branch の記録"
             "（`scripts/ci/branch_sync_base.json` の名前。決まりで残す物）にも無い Branch のうち、先の commit が期間の終わりの時"
             "（月の途中は流した時）より 7 日を超えて前の物の数。作業ツリー・作業の場所は数えない（下の理由）",
     "where": "Organization の全部の Repository の Branch・開いた Pull Request・Core の長期 Branch の記録（GitHub。流した時の状態）",
     "period": "流した時の状態（GitHub は前の時の Branch の並びを返さないので、期間の終わりから 2 日を超えて流すと数えない）"},
    {"row": 7, "id": "copied_code_between_customers",
     "name": "顧客 Repository の間で写しあう、同じ役目のコード",
     "what": "数えない", "where": "—", "period": "—"},
    {"row": 8, "id": "generalized",
     "name": "汎用化した件数（顧客 Repository から Core か雛形へ、月）",
     "what": "development-docs の改善依頼の Issue（題が `[Feature] 改善依頼`）のうち、期間の中に済んだ（completed）として閉じ、"
             "期間の終わりまでに merge した Core の Pull Request か、雛形（`.github` の `templates/`）を変えた `.github` の Pull Request"
             "から名指し（GitHub の cross-referenced）された物の数。Core の Issue に寄せて閉じた・道具や決まりで済んだ物は数えない",
     "where": "development-docs の Issue と、その時系列の参照（GitHub）",
     "period": "閉じた時（日本の時刻）が期間の中"},
    {"row": 9, "id": "standard_deviations",
     "name": "標準から外れた所（標準の検査の数え）",
     "what": "顧客 Repository ごとに、標準の置き場と生成物の検査（`scripts/ci/standard_layout_check.py`）の数の 1 行の JSON"
             "（`standard-layout-counts:`。形の版 1）を同じ関数で作って読み、根の置き場の外れ・雛形にあって無い物・`docs/` の 2 段目の"
             "外れ・生成物を足す。移る間の前の形の置き場と、決まりが認める物は外れに数えない（検査の扱いと同じ）。事業の雛形の無い"
             "案件は根の 2 つを数えない（検査が数えない）",
     "where": "顧客 Repository の既定の Branch の、期間の終わりの時の最後の commit の木（GitHub）",
     "period": "期間の終わりの時の状態"},
)

#: 数えない物差しと所の理由
NOT_COUNTED = {
    7: "同じ役目のコードかどうかは中身を読んで決める判断で、決まった数え方が無い（写した物か、別々に書いて似た物かを数から"
       "分けられない。development-docs#958 の 2026-12-11 の調べの「確かめていない所」）。起動の土台と組み立て器を Core の公開の"
       "面に置く形（#444・development-docs#1032）ができたら、案件に残る写しを照らす決まった形を決めて数える",
    "6-worktrees": "作業ツリーと作業の場所は、案件のフォルダと利用者の cache の中の物で、GitHub と正本の道具から読めない（この道具は"
                   "案件のフォルダを開かない）。数は週 1 回の片付けの一覧（`scripts/ci/case_cleanup.py`・`case_cache.py`）が出す",
    "6-stale": "Branch は今の状態しか GitHub から読めず、期間の終わりから 2 日を超えた後では、期間の終わりの状態に戻せない",
}

#: Pull Request の種類（1 つの Pull Request は、 上から順に最初に当たった 1 つ）
CATEGORY_ORDER = ("sync", "version", "product", "rules", "tools", "docs", "empty")
CATEGORY_LABEL = {
    "sync": "写しの同期", "version": "Release と版", "product": "本筋（製品・Core の機能と実験）",
    "rules": "決まりの文書", "tools": "道具と検査", "docs": "文書", "empty": "変えたファイルなし",
}
#: 写しの同期の道具が作る Branch の名前（`sync_copies.py` の `feature/<Issue 番号>-sync-copies`）
SYNC_BRANCH = re.compile(r"^feature/[0-9]+-sync-copies$")
#: development-docs の決まりの文書（`00_`〜`05_` の下と、 根の `.md`〔`CLAUDE.md`・`README.md`・`CONTRIBUTING.md` など〕）
RULE_DOC = re.compile(r"^(?:0[0-5]_[^/]+/.+|[^/]+\.md)$")
#: 製品の Repository（Core と顧客）の版の選びとリリースの物。 根の版のファイルは、 足した時（Repository を作った時など）を除く
VERSION_ROOT = frozenset({"VERSION", "versions.yaml", "versions.dev.yaml"})
VERSION_LOCK = re.compile(r"^[^/]+\.lock\.json$")
RELEASE_DIRS = ("releases/", "release/")
#: 製品の Repository の道具と検査の置き場（根の `.` で始まる物も）
TOOL_PREFIXES = (".github/", ".claude/", "scripts/", "tests/ci/", "deploy/bundle/", "dev/")
#: 製品の Repository の文書（`docs/` の下・根の `.md`・案件の開発の要点 `dev/README.md`）
DOC_FILES = frozenset({"dev/README.md"})
#: 変えたファイルを読む上限（GitHub の Pull Request のファイルの一覧は 3000 まで）
FILES_PAGES = 30

#: 改善依頼の Issue の題（開発の標準の 5 章: `[Feature] 改善依頼: <要約>`）
REQUEST_TITLE = re.compile(r"^\[Feature\]\s*改善依頼")
#: Branch の物差しの 7 日と、 流してよい期間の終わりからの日
STALE_DAYS = 7
SNAPSHOT_GRACE = timedelta(days=2)
#: Core の長期 Branch の記録（決まりで残す Branch。 名前が鍵）
LEGACY_RECORD = "scripts/ci/branch_sync_base.json"
#: 標準の置き場と生成物の検査の数の行で読む形の版
LAYOUT_SCHEMA = 1
#: 標準から外れた所に足す数（`standard_layout_check.count` の鍵）
LAYOUT_DEVIATIONS = ("root_outside", "root_missing", "docs_outside", "generated")
#: 外れに数えないが出す数
LAYOUT_REFERENCE = ("root_transitional", "root_allowed", "generated_excepted")
#: 出力の照らしで照らす字の短さの下限（既定の Branch の名前は照らす字に入れない）
LEAK_MIN = 6


class CannotCount(Exception):
    """数えられない（終了コード 2）。"""


class LeakError(CannotCount):
    """出力に、 読んだ顧客 Repository の名前・題・Branch の名前・記録の名前が入る。"""


class NotFound(Exception):
    """GitHub が 404・409（空の Repository）を返した。"""


# ---------------------------------------------------------------- GitHub を読むだけ
#: 読む道の形（`repos/…`・`orgs/…` と問いの部分だけ。 旗に見える物・空白を通さない）
GH_PATH = re.compile(r"^(?:repos|orgs)/[A-Za-z0-9._/-]+(?:\?[A-Za-z0-9._=&:%+,/-]*)?$")


class GhReader:
    """`gh api <道>`（GET）だけで読む。 値を渡す旗（`-f`・`-F`・`--input`）と方法の旗（`-X`・`--method`）を付けない。"""

    def __init__(self, gh: str = "gh") -> None:
        self.gh = gh

    @staticmethod
    def command(gh: str, path: str) -> "list[str]":
        if not GH_PATH.fullmatch(path) or ".." in path:
            raise CannotCount(f"読む道の形が違います（{_where(path)}）")
        return [gh, "api", path]

    def get(self, path: str):
        try:
            r = subprocess.run(self.command(self.gh, path), capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise CannotCount(f"gh を動かせません（{type(e).__name__}）") from None
        if r.returncode != 0:
            if re.search(r"\(HTTP (404|409)\)", r.stderr):
                raise NotFound(path)
            raise CannotCount(f"GitHub を読めません（{_where(path)}）")
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise CannotCount(f"GitHub の答えを読めません（{_where(path)}）") from None


def _where(path: str) -> str:
    """止める文に出す道（問いの部分と Repository の名前を除く。 顧客 Repository の名前を標準エラーにも出さない）。"""
    return re.sub(r"^repos/[^/?]+/[^/?]+", "repos/…", path.split("?", 1)[0])[:80]


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _z(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pages(gh, path: str, stop=None, limit: int = 1000):
    """`per_page=100` の一覧を、 頁の数が 100 未満になるまで（か `stop(頁)` が真になるまで）読む。"""
    out = []
    for page in range(1, limit + 1):
        items = gh.get(f"{path}&page={page}")
        if not isinstance(items, list):
            raise CannotCount(f"GitHub の答えの形が違います（{_where(path)}）")
        out += items
        if len(items) < 100 or (stop is not None and stop(items)):
            return out
    raise CannotCount(f"頁が多すぎます（{_where(path)}）")


# ---------------------------------------------------------------- 期間
@dataclass
class Period:
    first: date
    last: date
    start: datetime
    end: datetime           # 数える終わり（含まない。 流した時より後なら流した時）
    whole_month: bool
    running: bool           # 流した時が期間の終わりより前（月の途中）


def make_period(first: date, last: date, now: datetime) -> Period:
    if last < first:
        raise CannotCount("期間の終わりが初めより前です")
    if (first.year, first.month) != (last.year, last.month):
        raise CannotCount("期間は 1 か月の中にしてください（1 か月分を 1 つの JSON にする）")
    start = datetime(first.year, first.month, first.day, tzinfo=JST)
    nominal = datetime(last.year, last.month, last.day, tzinfo=JST) + timedelta(days=1)
    if now <= start:
        raise CannotCount("期間の初めが流した時より後です")
    days = calendar.monthrange(first.year, first.month)[1]
    return Period(first, last, start, min(nominal, now), first.day == 1 and last.day == days, now < nominal)


# ---------------------------------------------------------------- Repository と記号
@dataclass
class Repo:
    name: str
    label: str              # 出す名前（顧客は記号）
    kind: str               # core・rules・infra・customer
    default: str
    customer: bool = False


def load_aliases(path: Path) -> dict:
    """写しの同期の道具の別名（名前 → 記号）。 読むだけ。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CannotCount("別名のファイルがありません（写しの同期の道具の plan を流すと作られます。 --aliases で道を渡せます）")\
            from None
    except (OSError, ValueError):
        raise CannotCount("別名のファイルを読めません") from None
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise CannotCount("別名のファイルの形が違います")
    if len(set(data.values())) != len(data):
        raise CannotCount("別名のファイルに同じ記号が 2 つあります")
    return data


def discover(gh, aliases: dict) -> "list[Repo]":
    repos = _pages(gh, f"orgs/{ORG}/repos?type=all&per_page=100")
    out, missing, unknown = [], 0, 0
    for r in repos:
        if r.get("archived"):
            continue
        name = r["name"]
        if name in CORES:
            out.append(Repo(name, name, "core", r["default_branch"]))
        elif name == RULES_REPO:
            out.append(Repo(name, name, "rules", r["default_branch"]))
        elif name in INFRA:
            out.append(Repo(name, name, "infra", r["default_branch"]))
        elif name.lower().startswith(CUSTOMER_PREFIX):
            alias = aliases.get(name)
            if alias is None or not CUSTOMER_ALIAS.fullmatch(alias):
                missing += 1
                continue
            out.append(Repo(name, alias, "customer", r["default_branch"], customer=True))
        else:
            unknown += 1
    if missing:
        raise CannotCount(f"記号（写しの同期の道具の別名 c<数>）の無い顧客 Repository が {missing} 件あります。 写しの同期の道具の"
                          " plan を流して別名を付けてから流してください（この道具は記号を付けません）")
    if unknown:
        raise CannotCount(f"数え方の表（CORES・INFRA）に無い、 顧客 Repository でない Repository が {unknown} 件あります。"
                          " どの種類かを決めて表に足してから流してください")
    return sorted(out, key=_order)


def _order(r: Repo):
    if r.customer:
        return (1, int(r.label[1:]), "")
    return (0, (CORES + (RULES_REPO,) + INFRA).index(r.name), r.name)


# ---------------------------------------------------------------- 1〜3: merge した Pull Request の分け方
def file_kind(repo_kind: str, path: str, status: str) -> str:
    """変えたファイル 1 つの種類。"""
    root = "/" not in path
    if repo_kind == "rules":
        if RULE_DOC.fullmatch(path):
            return "rules"
        return "docs" if path.startswith("docs/") else "tools"
    if repo_kind == "infra":
        return "docs" if root and path.endswith(".md") else "tools"
    # 製品の Repository（Core と顧客）
    if (path in VERSION_ROOT or VERSION_LOCK.fullmatch(path)) and status != "added":
        return "version"
    if path.startswith(RELEASE_DIRS) and path.rsplit("/", 1)[-1] != "README.md":
        return "version"
    if path in DOC_FILES or path.startswith("docs/") or (root and path.endswith(".md")):
        return "docs"
    if path.startswith(TOOL_PREFIXES) or (root and path.startswith(".")):
        return "tools"
    return "product"


def classify(repo_kind: str, head_ref: str, files: "list[dict]") -> str:
    """Pull Request 1 つの種類（`CATEGORY_ORDER` の上から最初に当たった物）。"""
    if SYNC_BRANCH.fullmatch(head_ref or ""):
        return "sync"
    kinds = {file_kind(repo_kind, f["filename"], f.get("status", "")) for f in files}
    for c in CATEGORY_ORDER[1:-1]:
        if c in kinds:
            return c
    return "empty"


def changes_rules(repo_kind: str, files: "list[dict]") -> bool:
    return repo_kind == "rules" and any(RULE_DOC.fullmatch(f["filename"]) for f in files)


def merged_prs(gh, repo: Repo, period: Period) -> "tuple[list[dict], int]":
    """期間の中に既定の Branch へ merge した Pull Request と、 ほかの Branch へ merge した数。 一覧は更新の新しい順で、
    merge の時は更新の時より後にならないので、 頁の最後の更新が期間の初めより前になったら読み終える。"""
    items = _pages(gh, f"repos/{ORG}/{repo.name}/pulls?state=closed&sort=updated&direction=desc&per_page=100",
                   stop=lambda page: _ts(page[-1]["updated_at"]) < period.start)
    mine, other = [], 0
    for p in items:
        m = p.get("merged_at")
        if not m or not (period.start <= _ts(m) < period.end):
            continue
        if (p.get("base") or {}).get("ref") == repo.default:
            mine.append(p)
        else:
            other += 1
    return mine, other


def pr_files(gh, repo: Repo, number: int) -> "tuple[list[dict], bool]":
    out = []
    for page in range(1, FILES_PAGES + 1):
        items = gh.get(f"repos/{ORG}/{repo.name}/pulls/{number}/files?per_page=100&page={page}")
        if not isinstance(items, list):
            raise CannotCount("GitHub の答えの形が違います（変えたファイル）")
        out += items
        if len(items) < 100:
            return out, False
    return out, True


def count_prs(gh, repos: "list[Repo]", period: Period, workers: int, seen: "set[str]") -> "tuple[dict, dict, dict]":
    by_repo: dict = {}
    total = {c: 0 for c in CATEGORY_ORDER}
    extra = {"not_classified": 0, "other_base": 0, "rules_prs": 0}
    jobs = []
    for repo in repos:
        prs, other = merged_prs(gh, repo, period)
        extra["other_base"] += other
        for p in prs:
            if repo.customer:
                seen.update(s for s in (p.get("title"), (p.get("head") or {}).get("ref")) if s)
            jobs.append((repo, p))
        by_repo[repo.label] = {c: 0 for c in CATEGORY_ORDER}
    with ThreadPoolExecutor(max(1, workers)) as ex:
        files = list(ex.map(lambda j: pr_files(gh, j[0], j[1]["number"]), jobs))
    for (repo, p), (fs, truncated) in zip(jobs, files):
        if truncated:
            extra["not_classified"] += 1
            continue
        cat = classify(repo.kind, (p.get("head") or {}).get("ref", ""), fs)
        by_repo[repo.label][cat] += 1
        total[cat] += 1
        if cat != "sync" and changes_rules(repo.kind, fs):
            extra["rules_prs"] += 1
    return total, by_repo, extra


# ---------------------------------------------------------------- 4・5・9: 期間の終わりの時の木
def end_commit(gh, repo: Repo, period: Period) -> "str | None":
    try:
        items = gh.get(f"repos/{ORG}/{repo.name}/commits?sha={repo.default}"
                       f"&until={_z(period.end - timedelta(seconds=1))}&per_page=1")
    except NotFound:
        return None
    return items[0]["sha"] if items else None


def blob_bytes(gh, repo: Repo, sha: str) -> bytes:
    b = gh.get(f"repos/{ORG}/{repo.name}/git/blobs/{sha}")
    if b.get("encoding") != "base64":
        raise CannotCount("GitHub の中身の形が違います")
    return base64.b64decode(b["content"])


def claude_md_chars(gh, repo: Repo, period: Period) -> "int | None":
    sha = end_commit(gh, repo, period)
    if sha is None:
        return None
    try:
        c = gh.get(f"repos/{ORG}/{repo.name}/contents/CLAUDE.md?ref={sha}")
    except NotFound:
        return None
    text = base64.b64decode(c["content"]).decode("utf-8")
    return len(text[1:] if text.startswith("\ufeff") else text)


def tree_at_end(gh, repo: Repo, period: Period) -> "list[dict] | None":
    """期間の終わりの時の木の項目（dir を除く）。 木が無い・GitHub が全部を返さない（truncated）ときは None。"""
    sha = end_commit(gh, repo, period)
    if sha is None:
        return []
    t = gh.get(f"repos/{ORG}/{repo.name}/git/trees/{sha}?recursive=1")
    if t.get("truncated"):
        return None
    return [e for e in t.get("tree", []) if e.get("type") != "tree"]


def check_records(gh, repo: Repo, entries: "list[dict]", check_record, seen: "set[str]") -> "tuple[int, int]":
    """評価の記録の数と型どおりの数。 記録は 1 つずつ一時の dir に同じ名前で置き、 型の照らしに渡す（リンクはリンクとして、
    submodule は dir として置く。 照らしが「普通のファイルではない」とする）。"""
    records = [e for e in entries if ERC.is_record(e["path"])]
    ok = 0
    with tempfile.TemporaryDirectory(prefix="standard-metrics-") as td:
        for i, e in enumerate(records):
            name = e["path"].rsplit("/", 1)[-1]
            seen.add(name)
            d = Path(td) / str(i)
            d.mkdir()
            p = d / name
            if e.get("mode") == "120000":
                p.symlink_to("missing")
            elif e.get("type") == "commit":
                p.mkdir()
            else:
                p.write_bytes(blob_bytes(gh, repo, e["sha"]))
            if not check_record(p):
                ok += 1
    return ok, len(records)


def layout_counts(gh, repo: Repo, entries: "list[dict]") -> dict:
    """標準の置き場と生成物の検査の数（その検査の関数で作った 1 行の JSON を読む）。"""
    paths = [e["path"] for e in entries]
    core_set = None
    for e in entries:
        if e["path"] == "versions.yaml" and e.get("type") == "blob":
            text = blob_bytes(gh, repo, e["sha"]).decode("utf-8", "replace")
            found = {m.group(2) for m in SLC._CORE_SET.finditer(text)}
            core_set = found.pop() if len(found) == 1 else None
    template = core_set not in SLC.NO_TEMPLATE_CORE_SETS
    try:
        ignored = SLC.ignored_by_canon(sorted(set(paths)))
    except SLC.CannotCheck as e:
        raise CannotCount(f"標準の置き場と生成物の検査の照らしを使えません: {e}") from None
    data = {"customer": True, "template": template, **SLC.count(paths, template, ignored)}
    data.update(pr_checked=False, pr_stopped_generated=None, pr_stopped_root=None, pr_changed_existing=None)
    return parse_layout_line(SLC.counts_line(data))


def parse_layout_line(line: str) -> dict:
    """`standard-layout-counts: ` の 1 行を読む。 形の版が違えば CannotCount。"""
    if not line.startswith(SLC.COUNTS_PREFIX):
        raise CannotCount("標準の置き場と生成物の検査の数の行の形が違います")
    data = json.loads(line[len(SLC.COUNTS_PREFIX):])
    if data.get("schema") != LAYOUT_SCHEMA:
        raise CannotCount(f"標準の置き場と生成物の検査の数の行の形の版が {data.get('schema')} です（読めるのは {LAYOUT_SCHEMA}）")
    return data


def deviations(data: dict) -> "tuple[int, list[str]]":
    """外れの数と、 数えなかった所（事業の雛形の無い案件の根の 2 つ）。"""
    n, skipped = 0, []
    for k in LAYOUT_DEVIATIONS:
        v = data.get(k)
        if v is None:
            skipped.append(k)
        else:
            n += int(v)
    return n, skipped


# ---------------------------------------------------------------- 6: Branch
def branches(gh, repo: Repo, period: Period, now: datetime, seen: "set[str]") -> dict:
    names = _pages(gh, f"repos/{ORG}/{repo.name}/branches?per_page=100")
    opened = _pages(gh, f"repos/{ORG}/{repo.name}/pulls?state=open&per_page=100")
    heads = {(p.get("head") or {}).get("ref") for p in opened
             if ((p.get("head") or {}).get("repo") or {}).get("full_name") == f"{ORG}/{repo.name}"}
    legacy: "set[str]" = set()
    if repo.kind == "core":
        try:
            c = gh.get(f"repos/{ORG}/{repo.name}/contents/{LEGACY_RECORD}?ref={repo.default}")
            legacy = set(json.loads(base64.b64decode(c["content"]).decode("utf-8")))
        except NotFound:
            legacy = set()
    out = {"branches": 0, "open_pr_heads": 0, "legacy": 0, "stale": 0}
    limit = period.end - timedelta(days=STALE_DAYS)
    for b in names:
        name = b["name"]
        if name == repo.default:
            continue
        if repo.customer:
            seen.add(name)
        out["branches"] += 1
        if name in heads:
            out["open_pr_heads"] += 1
        elif name in legacy:
            out["legacy"] += 1
        else:
            c = gh.get(f"repos/{ORG}/{repo.name}/commits/{b['commit']['sha']}")
            if _ts(c["commit"]["committer"]["date"]) < limit:
                out["stale"] += 1
    return out


# ---------------------------------------------------------------- 8: 汎用化
def generalized(gh, period: Period) -> dict:
    issues = _pages(gh, f"repos/{ORG}/{RULES_REPO}/issues?state=closed&since={_z(period.start)}&per_page=100")
    reqs = [i for i in issues if "pull_request" not in i and REQUEST_TITLE.match(i.get("title", ""))]
    done = [i for i in reqs if i.get("state_reason") == "completed" and i.get("closed_at")
            and period.start <= _ts(i["closed_at"]) < period.end]
    hits, reasons = [], {}
    for i in sorted(done, key=lambda x: x["number"]):
        events = _pages(gh, f"repos/{ORG}/{RULES_REPO}/issues/{i['number']}/timeline?per_page=100")
        via = []
        for e in events:
            src = (e.get("source") or {}).get("issue") or {}
            merged = (src.get("pull_request") or {}).get("merged_at")
            repo = ((src.get("repository") or {}).get("full_name") or "").split("/", 1)
            if e.get("event") != "cross-referenced" or not merged or _ts(merged) >= period.end or len(repo) != 2:
                continue
            if repo[0] != ORG:
                continue
            if repo[1] in CORES:
                via.append(f"{repo[1]}#{src['number']}")
            elif repo[1] == ".github":
                fs, _ = pr_files(gh, Repo(".github", ".github", "infra", "main"), src["number"])
                if any(f["filename"].startswith("templates/") for f in fs):
                    via.append(f".github#{src['number']}（雛形）")
        if via:
            hits.append(i["number"])
            reasons[i["number"]] = sorted(set(via))
    return {"count": len(hits), "issues": hits, "via": {str(k): v for k, v in reasons.items()},
            "closed_completed": len(done),
            "closed_other": sum(1 for i in reqs if i.get("state_reason") != "completed" and i.get("closed_at")
                                and period.start <= _ts(i["closed_at"]) < period.end)}


# ---------------------------------------------------------------- まとめ
def _row(n: int) -> dict:
    r = next(x for x in ROWS if x["row"] == n)
    return {"row": n, "id": r["id"], "name": r["name"],
            "how": {"what": r["what"], "where": r["where"], "period": r["period"]}}


def measure(gh, period: Period, now: datetime, aliases: dict, workers: int = 8) -> "tuple[dict, set[str]]":
    # 顧客 Repository の名前（頭を除いた物も）を、 出力の照らしの字に入れる。 別名のファイルから取る（数える顧客 Repository は
    # どれも別名を持つ〔無ければ discover が止まる〕。 保管だけの物も入る）
    seen: "set[str]" = {s for k in aliases if k.lower().startswith(CUSTOMER_PREFIX) for s in (k, k[len(CUSTOMER_PREFIX):])}
    repos = discover(gh, aliases)
    customers = [r for r in repos if r.customer]
    rows = []

    total, by_repo, extra = count_prs(gh, repos, period, workers, seen)
    counted = sum(total.values())
    m = _row(1)
    m.update(status="counted", unit="割合",
             value=round(total["product"] / counted, 4) if counted else None,
             detail={"mainline": total["product"], "total": counted, "by_category": total, "by_repository": by_repo,
                     "not_classified": extra["not_classified"], "merged_to_other_branches": extra["other_base"]})
    rows.append(m)
    m = _row(2)
    m.update(status="counted", unit="本", value=total["sync"], detail={})
    rows.append(m)
    m = _row(3)
    m.update(status="counted", unit="本", value=extra["rules_prs"], detail={})
    rows.append(m)

    dd = next((r for r in repos if r.name == RULES_REPO), None)
    chars = claude_md_chars(gh, dd, period) if dd else None
    m = _row(4)
    if chars is None:
        m.update(status="not_counted", value=None, unit="字", reason="期間の終わりの時の CLAUDE.md が GitHub にありません")
    else:
        m.update(status="counted", value=chars, unit="字", detail={})
    rows.append(m)

    check_record = ERC.load_check_record()
    rec, lay, lay_skipped, lay_none = {}, {}, {}, []
    for r in customers:
        entries = tree_at_end(gh, r, period)
        if entries is None:
            lay_none.append(r.label)
            continue
        ok, n = check_records(gh, r, entries, check_record, seen)
        rec[r.label] = {"conforming": ok, "records": n}
        data = layout_counts(gh, r, entries) if entries else None
        if data is not None:
            n_dev, skipped = deviations(data)
            lay[r.label] = {"deviations": n_dev, "template": data["template"],
                            **{k: data.get(k) for k in LAYOUT_DEVIATIONS + LAYOUT_REFERENCE}}
            if skipped:
                lay_skipped[r.label] = skipped
    m = _row(5)
    n_rec = sum(v["records"] for v in rec.values())
    n_ok = sum(v["conforming"] for v in rec.values())
    m.update(status="counted" if not lay_none else "partly_counted", unit="割合",
             value=round(n_ok / n_rec, 4) if n_rec else None,
             detail={"conforming": n_ok, "records": n_rec, "by_repository": rec})
    if lay_none:
        m["not_counted"] = [{"part": "・".join(lay_none), "reason": "GitHub が木の全部を返さない（truncated）"}]
    rows.append(m)

    m = _row(6)
    if now - period.end > SNAPSHOT_GRACE:
        m.update(status="not_counted", value=None, unit="件", reason=NOT_COUNTED["6-stale"])
    else:
        br = {r.label: branches(gh, r, period, now, seen) for r in repos}
        m.update(status="partly_counted", unit="件", value=sum(v["stale"] for v in br.values()), value_covers="Branch",
                 detail={"by_repository": br},
                 not_counted=[{"part": "作業ツリー・作業の場所", "reason": NOT_COUNTED["6-worktrees"]}])
    rows.append(m)

    m = _row(7)
    m.update(status="not_counted", value=None, unit="か所", reason=NOT_COUNTED[7])
    rows.append(m)

    g = generalized(gh, period)
    m = _row(8)
    m.update(status="counted", unit="件", value=g["count"], detail=g)
    rows.append(m)

    m = _row(9)
    m.update(status="counted" if not lay_none else "partly_counted", unit="か所",
             value=sum(v["deviations"] for v in lay.values()),
             detail={"by_repository": lay, "not_counted_parts": lay_skipped, "layout_schema": LAYOUT_SCHEMA})
    if lay_none:
        m["not_counted"] = [{"part": "・".join(lay_none), "reason": "GitHub が木の全部を返さない（truncated）"}]
    rows.append(m)

    result = {
        "schema": SCHEMA, "method": METHOD, "standard": STANDARD,
        "tool": "MirumeAI/.github の scripts/platform/standard_metrics.py",
        "period": {"from": period.first.isoformat(), "to": period.last.isoformat(), "timezone": "+09:00",
                   "whole_month": period.whole_month, "running": period.running,
                   "counted_until": period.end.isoformat(timespec="seconds")},
        "measured_at": now.isoformat(timespec="seconds"),
        "repositories": {"shown": [r.label for r in repos if not r.customer], "customers": [r.label for r in customers]},
        "metrics": rows,
    }
    return result, seen


# ---------------------------------------------------------------- 書き出し
def _pct(v) -> str:
    return "—" if v is None else f"{v * 100:.1f}%"


def _value(m: dict) -> str:
    if m["status"] == "not_counted":
        return f"数えない（{m['reason']}）"
    d = m.get("detail", {})
    if m["id"] == "mainline_share":
        s = f"{_pct(m['value'])}（本筋 {d['mainline']} / 全 {d['total']} 本）"
    elif m["id"] == "evaluation_records_conforming":
        s = f"{_pct(m['value'])}（型どおり {d['conforming']} / 全 {d['records']} 件）"
    elif m["id"] == "claude_md_chars":
        s = f"{m['value']:,} 字"
    elif m["id"] == "unowned_over_7_days":
        s = f"Branch {m['value']} 本"
    else:
        s = f"{m['value']} {m['unit']}"
    for nc in m.get("not_counted", []):
        s += f"。{nc['part']}は数えない（{nc['reason']}）"
    return s


def render_markdown(res: dict) -> str:
    p = res["period"]
    span = f"{p['from']}〜{p['to']}"
    note = "1 か月" if p["whole_month"] and not p["running"] else "月の途中"
    out = [f"# 物差し（開発の標準の 8 章）: {span}（{note}）", "",
           f"- 数えた所: {p['from']} 0 時から {p['counted_until']} の前まで（日本の時刻）。測った時: {res['measured_at']}",
           f"- 数え方の版: {res['method']}（形の版 {res['schema']}）。道具: {res['tool']}",
           "- 顧客 Repository は記号（写しの同期の道具の別名）で書き、名前・道・値は書かない", "",
           "| 行 | 物差し | 値 |", "|---|---|---|"]
    for m in res["metrics"]:
        out.append(f"| {m['row']} | {m['name']} | {_value(m)} |")
    out += ["", "## 数え方", ""]
    for m in res["metrics"]:
        h = m["how"]
        out.append(f"{m['row']}. **{m['name']}**: {h['what']}。どこから: {h['where']}。期間: {h['period']}")
    by = {m["id"]: m for m in res["metrics"]}
    d = by["mainline_share"]["detail"]
    out += ["", "## 1〜3 の内訳（Repository ごとの種類の数）", "",
            "| Repository | " + " | ".join(CATEGORY_LABEL[c] for c in CATEGORY_ORDER) + " | 計 |",
            "|---|" + "---|" * (len(CATEGORY_ORDER) + 1)]
    for label, cats in d["by_repository"].items():
        out.append(f"| {label} | " + " | ".join(str(cats[c]) for c in CATEGORY_ORDER) + f" | {sum(cats.values())} |")
    out.append("| 計 | " + " | ".join(str(d["by_category"][c]) for c in CATEGORY_ORDER) + f" | {d['total']} |")
    out += ["", f"分けられなかった Pull Request（変えたファイルを読み切れない）: {d['not_classified']} 本。"
                f" 既定の Branch でない所へ merge した Pull Request（数えない）: {d['merged_to_other_branches']} 本"]
    rec = by["evaluation_records_conforming"]["detail"]["by_repository"]
    lay = by["standard_deviations"]["detail"]["by_repository"]
    out += ["", "## 5・9 の内訳（顧客 Repository ごと）", "",
            "| 記号 | 評価の記録（型どおり / 全） | 事業の雛形 | 根の外れ | 雛形にあって無い物 | docs/ の 2 段目の外れ | 生成物 |"
            " 外れの計 | 移る間の前の形（数えない） | 決まりが認める物（数えない） |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for label in res["repositories"]["customers"]:
        r = rec.get(label)
        x = lay.get(label)
        cell = (lambda k: "—" if x is None or x.get(k) is None else str(x[k]))
        out.append(f"| {label} | " + (f"{r['conforming']} / {r['records']}" if r else "—") + " | "
                   + ("—" if x is None else ("あり" if x["template"] else "なし（根は数えない）")) + " | "
                   + " | ".join(cell(k) for k in ("root_outside", "root_missing", "docs_outside", "generated",
                                                  "deviations", "root_transitional", "root_allowed")) + " |")
    m6 = by["unowned_over_7_days"]
    if m6["status"] != "not_counted":
        out += ["", "## 6 の内訳（Repository ごとの Branch）", "",
                "| Repository | 既定でない Branch | 開いた Pull Request の head | Core の長期 Branch | 7 日を超えた残り |",
                "|---|---|---|---|---|"]
        for label, v in m6["detail"]["by_repository"].items():
            out.append(f"| {label} | {v['branches']} | {v['open_pr_heads']} | {v['legacy']} | {v['stale']} |")
    g = by["generalized"]["detail"]
    out += ["", "## 8 の内訳", "",
            f"- 期間の中に済んだとして閉じた改善依頼: {g['closed_completed']} 件（ほかの理由で閉じた物 {g['closed_other']} 件）",
            "- 数えた物: " + ("、".join(f"development-docs#{n}（{'・'.join(g['via'][str(n)])}）" for n in g["issues"])
                            if g["issues"] else "なし")]
    return "\n".join(out) + "\n"


def leak_check(texts: "list[str]", seen: "set[str]") -> None:
    """出力に、 読んだ顧客 Repository の名前・題・Branch の名前・記録の名前が入っていないか（入っていれば止まる。 何が
    入ったかは出さない）。 短すぎる字（`LEAK_MIN` 字未満）は照らさない（数え方の文の語に当たって止まらないため）。"""
    hits = sum(1 for s in seen if len(s) >= LEAK_MIN and any(s in t for t in texts))
    if hits:
        raise LeakError(f"出力に、 顧客 Repository の名前か題・Branch の名前・記録の名前が入りかけたので、 書かずに止めました（{hits} 件）")


def main(argv: "list[str] | None" = None, gh=None, now: "datetime | None" = None) -> int:
    ap = argparse.ArgumentParser(description="開発の標準の 8 章の物差しを、 GitHub と正本の道具から読むだけで数える")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--month", help="YYYY-MM（その月の全部）")
    g.add_argument("--from", dest="first", help="YYYY-MM-DD（--to と一緒に。 両端を含む）")
    ap.add_argument("--to", dest="last", help="YYYY-MM-DD")
    ap.add_argument("--aliases", type=Path, default=DEFAULT_ALIASES, help="写しの同期の道具の別名のファイル")
    ap.add_argument("--json", type=Path, help="JSON を書く道")
    ap.add_argument("--markdown", type=Path, help="Markdown を書く道（無ければ標準出力）")
    ap.add_argument("--workers", type=int, default=8, help="変えたファイルを同時に読む数")
    a = ap.parse_args(argv)
    now = now or datetime.now(JST)
    try:
        if a.month:
            if a.last or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", a.month):
                raise CannotCount("--month は YYYY-MM で、 --to と一緒に使いません")
            y, mo = map(int, a.month.split("-"))
            first, last = date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])
        else:
            if not a.last:
                raise CannotCount("--from には --to も渡してください")
            first, last = date.fromisoformat(a.first), date.fromisoformat(a.last)
        period = make_period(first, last, now)
        aliases = load_aliases(a.aliases)
        res, seen = measure(gh or GhReader(), period, now, aliases, a.workers)
        text_json = json.dumps(res, ensure_ascii=False, indent=1) + "\n"
        text_md = render_markdown(res)
        leak_check([text_json, text_md], seen)
    except (CannotCount, ValueError) as e:
        print(f"数えられません: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(text_json, encoding="utf-8")
    if a.markdown:
        a.markdown.write_text(text_md, encoding="utf-8")
    else:
        sys.stdout.write(text_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
