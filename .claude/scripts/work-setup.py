#!/usr/bin/env python3
"""作業の置き場を、 開発の標準の形で作る（`/branch`・`/experiment` が呼ぶ。 #454・#403）。

**なぜ要るか。** 開発の標準（development-docs の `01_getting_started/development_standard.md`）は、 1 Issue に 1 つの
作業ツリー（clone の隣の `<clone の名前>-<Issue 番号>/`）で作業し、 実験の出力を作業ルートの
`experiments/<Issue 番号>/` に、 評価の記録を顧客 Repository の `evaluation/<YYYY-MM-DD>_<題>.md` に 6 つの見出しで
置くと決めている。 前は作る道具が無く、 セッションごとに clone の中で Branch を切り替えたり、 出力を別の置き場に
出したり、 記録の形がそろわなかった（development-docs #958 の 2 回目の調べ）。 この道具が、 同じ形で作る。

子の命令:
  worktree <Issue 番号> <feature|fix|experiment> <短い説明>
      この checkout の clone の隣に、 作業ツリー `<clone の名前>-<Issue 番号>/` と Branch
      `<頭>/<Issue 番号>-<短い説明>` を、 origin の main から作る。 **clone の checkout（Branch と作業中のファイル）は
      動かさない**（組が editable で読む checkout を切り替えないため）。
  experiment-dir <Issue 番号> [--work-root <作業ルート>]
      案件のフォルダの作業ルート（clone の隣の `<名前>_data/`。 名指しするときは `<名前>_data_try/` も）に、 実験の
      出力の置き場 `experiments/<Issue 番号>/` を、 本人だけが読み書きできる形（700）で作る。 既にあれば、 中には
      触らない。 名前がその形でない所（clone・作業ツリー・`.cache/`・`.secrets/`・`config/`・`.venvs/` など）と、
      Git の作業ツリーの中では作らない。
  record <Issue 番号> <題> [--date YYYY-MM-DD]
      Experiment の作業ツリー（Branch が `experiment/<Issue 番号>-`）の `evaluation/<日付>_<題>.md` に、 評価の記録の
      6 つの見出しの骨組みを作る。 既にあれば作らない。
  check <記録のファイル>...
      評価の記録が型（名前・6 つの見出しの並び・中身・データの版・結論の値）に合い、 書かない物の一部（IPv4・決まった
      頭の手元の絶対の道・作業ルートの道・manifest の行）が無いかを照らす。 当たった所は行の番号と種類だけを出し、
      中身は出さない。 製造番号・顧客の名前・ほかの案件の値などは見つけられない（記録の Pull Request は作成者〔Reviewer B
      を立てたときは Reviewer B も〕が見る）。
  remove-check <作業ツリーの根>
      Issue ごとの作業ツリーを `git worktree remove` で外す前の 4 つの確かめ（development-docs の開発の手順
      `02_github_workflow/github_rules.md` の 7 章「片付ける」の 1〜4）を、 1 つの命令で流す（#534）。 7 章の確かめは
      `;`・`for`・管・`$( )` でつないだ形で、 ガードが Agent の命令として止める形を含むため、 同じ命令をこの道具が
      shell を通さずに流す。 当たった物を確かめの番号ごとに出し、 どれにも当たらず、 どの命令も標準エラーに何も
      出さず、 思わぬ終了コードで終わらなかったときだけ「外してよい」と出す。 **読むだけで、 作業ツリーも Branch も
      消さない・外さない**（外すのは人か Agent が別の命令で。 index も書かない。 fsmonitor の hook を流さない）。
      clone（主の作業ツリー）・作業ツリーの根でない所・`.venvs/` の下では、 何も流さずに止まる。 7 章の確かめに無い物
      （origin に送っていない commit・stash など）は見ない。

`worktree`・`experiment-dir`・`record`・`remove-check` は、 今いる checkout（`remove-check` は渡した作業ツリー）か元の
clone が `.venvs/` の下（組の venv が読む物）なら、 何もせずに止まる。

**Core の作業ツリーは、 共通ルールの clone の隣（`~/MirumeAI/`）でだけ作る。** `worktree` は、 元の clone の remote が外観検査の
2 つの Core（`MirumeAI/GDM-inspection`・`MirumeAI/GDM-inspection-engine` と、 その前の名前。 CORE_REPOS）なら、 その clone が `~/MirumeAI/` の
直下に無いとき、 何も作らずに止まる（Core を変えるのはプラットフォームのセッションだけで、 案件のフォルダに Core のソースを
置かない。 2026-12-15 の利用者の決定。 MirumeAI/development-docs#1064・MirumeAI/.github#468）。 Core かは remote の URL
（`git remote get-url --all` と `--push --all`。 `insteadOf` を当てた後の物）の最後の 2 つの名前で見る。 手元の道を remote に
した clone のように URL で見分けられない物は、 この照らしでは止まらない（ガードと決まりの文で止める）。 マシンビジョンの Core は
決定の外なので、 扱いが決まるまで照らさない。

**消さない・動かさない。** どの子の命令も、 既にある物を消す・動かす・上書きすることはしない。 あれば止まるか、
そのまま使う。 作業ルートのデータには触らない（`experiments/` の下に Issue 番号のフォルダを作るだけ）。

終了コード: 0 は OK（`remove-check` は外してよい）、 1 は止めた（番号・説明・題・日付の形の誤りと、 照らしの NG と、
`remove-check` の当たり・標準エラー・思わぬ終了コードを含む）、 2 は引数の並びの誤り
（子の命令や Branch の頭が無い・知らない引数・`-` で始まる値など、 引数の読み取りが受けない物）。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数を外す（受け継いだ GIT_DIR などで、 ほかの Repository を
# 見てしまわないように。 install-org-commands.py と同じ）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

KINDS = ("feature", "fix", "experiment")
#: 作業ツリーを共通ルールの clone の隣（PLATFORM_DIR）でだけ作る Core の Repository（`<Organization>/<名前>` の小文字）。
#: 前の名前（GDM の名前に替える前。 GitHub が今の名前へ転送する）の remote を持つ古い clone も Core として見る
CORE_REPOS = ("mirumeai/gdm-inspection", "mirumeai/gdm-inspection-engine", "mirumeai/pdm", "mirumeai/image-acquisition-pdm")
#: 共通ルールの clone の隣（家の下の名前）。 プラットフォームのセッションが Core の clone と作業ツリーを置く所
PLATFORM_DIR = "MirumeAI"
ISSUE_RE = re.compile(r"[1-9][0-9]{0,6}")
DESC_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
DESC_MAX = 50
TITLE_MAX = 60
TITLE_BAD = re.compile(r"[\x00-\x1f\x7f/\\<>:\"|?*\s]")
RECORD_NAME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_(.+)\.md")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
WORK_ROOT_RE = re.compile(r"[^.][^/\\]*_data(?:_try)?")
FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")

#: 評価の記録の見出し（開発の標準の 2 章。 この順で、 これだけ）と、 骨組みに置く書くことの案内
HEADINGS = (
    ("目的", "何を決めるための評価か。 Issue の目的と成功条件を、 結果を見る前に写す"),
    ("データの版", "Dataset の ID・ファイルの数と大きさ・manifest の sha256（`sha256:<64 桁>`。 取れないときだけ"
                   " `測っていない（<理由>）`）。 データの置き場の実際の道・manifest そのもの・ファイルの一覧は書かない"),
    ("条件", "Baseline と変えたこと・固定したモデルの版・評価の条件"),
    ("結果", "評価指標の数と、 成功条件との比べ。 採らなかった結果も残す"),
    ("結論", "採用・不採用・続ける のどれかで始め、 理由を書く"),
    ("次", "次にすること。 2 件目の案件でも要りそうな物は、 development-docs に改善依頼の Issue〔顧客の名前と値を書かない〕を書く"),
)
PLACEHOLDER = "（記入:"
CONCLUSIONS = ("採用", "不採用", "続ける")
LEAD_RE = re.compile(r"^(?:[-*+>|]\s*|\*\*|__)*")   # 箇条書き・引用・表・太字の印は飛ばして見る
SHA_RE = re.compile(r"sha256:[0-9a-f]{64}")
NOT_MEASURED = "測っていない（"
#: 記録に書かない物（当たったら行の番号と種類だけを出す）
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
FORBIDDEN = (
    ("IPv4 の住所", re.compile(rf"(?<![\d.]){_OCTET}(?:\.{_OCTET}){{3}}(?![\d.])")),
    # 前が英数字・`.`・`~`・`/`・`-` のとき（URL・Repository の中の道）は見ない。 日本語の字の直後は見る
    ("手元の絶対の道", re.compile(r"(?<![A-Za-z0-9_.~/-])(?:/home/|/Users/|/root/|/mnt/|/media/|/data/|/srv/|/opt/"
                                 r"|/tmp/|~/|[A-Za-z]:[\\/])")),
    ("作業ルートの道（名前に案件が出る）", re.compile(r"[\w.-]+_data(?:_try)?[/\\]")),
    ("manifest・ファイルの一覧の行", re.compile(r"^\s*[0-9a-f]{64}\s+\S")),
)


class Stop(Exception):
    pass


def _git(cwd: Path, *args: str) -> "tuple[int, str]":
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True)
    except OSError:
        raise Stop("git を動かせません") from None
    return r.returncode, os.fsdecode(r.stdout).strip()


def find_clone(cwd: Path) -> Path:
    """この checkout（clone か、 その作業ツリー）の、 元の clone の根。"""
    rc, inside = _git(cwd, "rev-parse", "--is-inside-work-tree")
    if rc != 0 or inside != "true":
        raise Stop(f"git の checkout の中ではありません: {cwd}")
    rc, common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0 or not common:
        raise Stop("この checkout の clone を決められません")
    common_dir = Path(common)
    if common_dir.name != ".git" or not common_dir.is_dir() or common_dir.is_symlink():
        raise Stop("clone の形（根に .git のフォルダがある）でないので、 作業ツリーの置き場を決められません")
    return common_dir.parent


def check_not_venvs(cwd: Path, clone: Path) -> None:
    """今いる checkout と元の clone が、 組の venv が読む物（`.venvs/` の下）でないか。"""
    rc, top = _git(cwd, "rev-parse", "--show-toplevel")
    here = Path(top) if rc == 0 and top else cwd
    if ".venvs" in here.resolve().parts or ".venvs" in clone.resolve().parts:
        raise Stop("組の venv が読む checkout（`.venvs/` の下）では作りません。 人に聞く")


def remote_repos(clone: Path) -> "set[str]":
    """clone の remote の URL（取る側と送る側の全部）の、 最後の 2 つの名前（`<Organization>/<名前>` の小文字。 `.git` を外す）。"""
    rc, names = _git(clone, "remote")
    if rc != 0:
        raise Stop("この clone の remote を読めません")
    found: "set[str]" = set()
    for name in names.splitlines():
        for args in (("get-url", "--all", name), ("get-url", "--push", "--all", name)):
            rc, urls = _git(clone, "remote", *args)
            if rc != 0:
                raise Stop("この clone の remote の URL を読めません")
            for url in urls.splitlines():
                u = url.strip().rstrip("/")
                if u.lower().endswith(".git"):
                    u = u[:-4]
                parts = [x for x in re.split(r"[/:\\]", u) if x]
                if len(parts) >= 2:
                    found.add(f"{parts[-2]}/{parts[-1]}".lower())
    return found


def check_core_place(clone: Path) -> None:
    """外観検査の Core の clone なら、 共通ルールの clone の隣（`~/MirumeAI/`）の直下にあるときだけ作業ツリーを作る。"""
    if not remote_repos(clone) & set(CORE_REPOS):
        return
    try:
        platform = (Path.home() / PLATFORM_DIR).resolve()
        here = clone.resolve().parent
    except (OSError, RuntimeError):
        here, platform = None, None
    if here is None or here != platform:
        raise Stop("Core の作業ツリーは、 プラットフォームのセッションが共通ルールの clone の隣（~/MirumeAI/）の Core の clone から"
                   "作ります。 案件のフォルダでは作りません（案件のセッションは Core の Issue で知らせる。"
                   " MirumeAI/development-docs#1064）")


def check_issue(issue: str) -> str:
    if not ISSUE_RE.fullmatch(issue):
        raise Stop(f"Issue 番号の形ではありません: {issue!r}")
    return issue


# ------------------------------------------------------------------ worktree

def make_worktree(cwd: Path, issue: str, kind: str, desc: str) -> "tuple[Path, str]":
    check_issue(issue)
    if kind not in KINDS:
        raise Stop(f"Branch の頭は {', '.join(KINDS)} のどれかです（Feature → feature・Bug → fix・Experiment → "
                   f"experiment）: {kind!r}")
    if not DESC_RE.fullmatch(desc) or len(desc) > DESC_MAX:
        raise Stop(f"短い説明は英小文字・数字とハイフン（{DESC_MAX} 字まで。 例: camera-reconnect）にします: {desc!r}")
    branch = f"{kind}/{issue}-{desc}"
    clone = find_clone(cwd)
    check_not_venvs(cwd, clone)
    check_core_place(clone)
    target = clone.parent / f"{clone.name}-{issue}"
    if target.exists() or target.is_symlink():
        raise Stop(f"作業ツリーの置き場に、 既に物があります: {target}（同じ Issue の作業ツリーなら、 それを使う。"
                   " 違う物なら消さずに人に聞く）")
    rc, _ = _git(clone, "check-ref-format", "--branch", branch)
    if rc != 0:
        raise Stop(f"Branch の名前の形ではありません: {branch}")
    rc, same = _git(clone, "for-each-ref", "--format=%(refname:short)",
                    f"refs/heads/feature/{issue}-*", f"refs/heads/fix/{issue}-*", f"refs/heads/experiment/{issue}-*")
    if rc != 0:
        raise Stop("手元の Branch を数えられません")
    if same:
        raise Stop(f"この Issue の Branch が、 手元に既にあります（{len(same.splitlines())} 本）。"
                   " 1 Issue = 1 Branch。 その作業ツリーを使うか、 人に聞く")
    rc, remote = _git(clone, "ls-remote", "--heads", "origin")
    if rc != 0:
        raise Stop("origin の Branch を確かめられません（ネットワークか origin の設定を確かめる）")
    mine = re.compile(rf"\trefs/heads/(?:{'|'.join(KINDS)})/{issue}-")
    if any(mine.search(ln) for ln in remote.splitlines()):
        raise Stop(f"origin に、 この Issue の Branch が既にあります。 1 Issue = 1 Branch。 その Branch の作業ツリーを"
                   "使うか、 人に聞く")
    rc, _ = _git(clone, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
    if rc != 0:
        raise Stop("origin の main を取れません")
    rc, _ = _git(clone, "worktree", "add", "-q", "--no-track", "-b", branch, str(target), "refs/remotes/origin/main")
    if rc != 0:
        raise Stop(f"作業ツリーを作れません: {target}")
    return target, branch


# ------------------------------------------------------------------ experiment-dir

def _plain_dir(p: Path) -> bool:
    return p.is_dir() and not p.is_symlink()


def make_experiment_dir(cwd: Path, issue: str, work_root: "str | None") -> "tuple[Path, bool]":
    check_issue(issue)
    clone = find_clone(cwd)
    check_not_venvs(cwd, clone)
    case = clone.parent
    if work_root:
        given = Path(work_root)
        if not given.is_absolute():
            given = cwd / given
        if given.is_symlink() or not given.is_dir():
            raise Stop(f"作業ルートがフォルダではありません（リンクは受けない）: {given}")
        wr = given.resolve()
        if wr.parent != case.resolve() or not WORK_ROOT_RE.fullmatch(wr.name):
            raise Stop(f"作業ルートとして受けるのは、 案件のフォルダの直下の `<名前>_data/`（管理者の試しは "
                       f"`<名前>_data_try/`）だけです: {given}")
    else:
        found = sorted(p for p in case.iterdir() if p.name.endswith("_data") and _plain_dir(p))
        if len(found) != 1:
            raise Stop(f"案件のフォルダの作業ルート（`<名前>_data/`）を 1 つに決められません（{len(found)} 個）。"
                       " --work-root で名指しする")
        wr = found[0]
    made = False
    exp = wr / "experiments"
    for p in (exp, exp / issue):
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise Stop(f"実験の出力の置き場が、 フォルダではありません（リンクは受けない）。 消さずに人に聞く: {p}")
        rc, inside = _git(p if p.exists() else p.parent, "rev-parse", "--is-inside-work-tree")
        if rc == 0 and inside == "true":
            raise Stop(f"Git の作業ツリーの中には、 実験の出力の置き場を作りません（出力が commit に入りうる）: {p}")
        if not p.exists():
            p.mkdir(mode=0o700)
            os.chmod(p, 0o700)
            made = True
    return exp / issue, made


# ------------------------------------------------------------------ record

def record_text(issue: str, title: str) -> str:
    parts = [f"# {title}", "", f"Experiment の Issue: #{issue}", ""]
    for head, note in HEADINGS:
        parts += [f"## {head}", "", f"{PLACEHOLDER} {note}）", ""]
    return "\n".join(parts)


def make_record(cwd: Path, issue: str, title: str, day: "str | None") -> Path:
    check_issue(issue)
    if not title or len(title) > TITLE_MAX or TITLE_BAD.search(title) or title[0] in ".-":
        raise Stop(f"題は {TITLE_MAX} 字までで、 空白・/ \\ < > : \" | ? * と制御の文字を含めず、 . か - で始めません")
    if day is None:
        day = date.today().isoformat()
    try:
        if not DATE_RE.fullmatch(day):
            raise ValueError(day)
        date.fromisoformat(day)
    except ValueError:
        raise Stop(f"日付の形（YYYY-MM-DD）ではありません: {day!r}") from None
    rc, top = _git(cwd, "rev-parse", "--show-toplevel")
    if rc != 0 or not top:
        raise Stop(f"git の checkout の中ではありません: {cwd}")
    check_not_venvs(cwd, find_clone(cwd))
    rc, branch = _git(cwd, "branch", "--show-current")
    if not branch.startswith(f"experiment/{issue}-"):
        raise Stop(f"Experiment の作業ツリー（Branch が experiment/{issue}-）で流します。 今の Branch: "
                   f"{branch or '枝の外'}（作業ツリーは `worktree {issue} experiment <説明>` で作る）")
    ev = Path(top) / "evaluation"
    if not _plain_dir(ev):
        raise Stop("この Repository に evaluation/ のフォルダがありません（顧客 Repository の雛形の形か確かめる）")
    path = ev / f"{day}_{title}.md"
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(record_text(issue, title))
    except FileExistsError:
        raise Stop(f"同じ名前の記録が既にあります: {path.name}") from None
    return path


# ------------------------------------------------------------------ check

def check_record(path: Path) -> "list[str]":
    """型から外れた所（行の番号と種類だけ。 中身は出さない）。 空なら OK。"""
    out: "list[str]" = []
    m = RECORD_NAME_RE.fullmatch(path.name)
    if not m:
        out.append("名前が `<YYYY-MM-DD>_<題>.md` の形ではない")
    else:
        try:
            date.fromisoformat(m.group(1))
        except ValueError:
            out.append("名前の日付が正しい日付ではない")
    if path.is_symlink() or not path.is_file():
        return out + ["普通のファイルではない"]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return out + ["UTF-8 の文字として読めない"]
    heads = []
    fence = None
    for i, ln in enumerate(lines):
        m = FENCE_RE.match(ln)
        if m and (fence is None or m.group(1)[0] == fence):
            fence = None if fence else m.group(1)[0]
        elif fence is None and ln.startswith("## "):
            heads.append((i, ln[3:].strip()))
    want = [h for h, _ in HEADINGS]
    if [h for _, h in heads] != want:
        out.append(f"`##` の見出しが、 {'・'.join(want)} の 6 つをこの順で並べた形ではない")
    else:
        bounds = [i for i, _ in heads] + [len(lines)]
        for k, head in enumerate(want):
            body = [ln.strip() for ln in lines[bounds[k] + 1:bounds[k + 1]] if ln.strip()]
            if not body:
                out.append(f"`## {head}` の中身が空")
            elif head == "結論" and not LEAD_RE.sub("", body[0]).startswith(CONCLUSIONS):
                out.append("`## 結論` が 採用・不採用・続ける のどれかで始まらない")
            elif head == "データの版" and not any(SHA_RE.search(b) or NOT_MEASURED in b for b in body):
                out.append("`## データの版` に `sha256:<64 桁>` も `測っていない（<理由>）` も無い")
    for n, ln in enumerate(lines, 1):
        if PLACEHOLDER in ln:
            out.append(f"{n} 行: 骨組みの「{PLACEHOLDER}」が残っている")
        for kind, rx in FORBIDDEN:
            if rx.search(ln):
                out.append(f"{n} 行: 記録に書かない物（{kind}）")
    return out


# ------------------------------------------------------------------ remove-check

#: 途中で止まった操作の印（7 章の確かめの 4。 作業ツリーごとの git dir に置かれ、 `git worktree remove` が消す）
IN_PROGRESS = ("rebase-apply", "rebase-merge", "MERGE_HEAD", "MERGE_AUTOSTASH", "CHERRY_PICK_HEAD", "REVERT_HEAD",
               "BISECT_START", "BISECT_LOG", "sequencer", "NOTES_MERGE_PARTIAL", "NOTES_MERGE_REF")
#: 作業ツリーだけの ref の置き場（7 章の確かめの 4）
WORKTREE_REFS = ("refs/worktree", "refs/bisect", "refs/rewritten")
#: 変更を status に出さなくする印（assume-unchanged は小文字・skip-worktree は S。 7 章の確かめの 2 の grep と同じ）
MARK_RE = re.compile(r"^([a-z]|S) ")
#: 1 つの所に並べる行の数の上限（印は `core.ignoreStat=true` の下で全部のファイルに付く）。 1 の行は全部出す
SHOW_MAX = 20
#: 命令 1 つの時間の上限（秒）。 過ぎたら流せなかったとして止まる
PROBE_TIMEOUT = 300


class Probe:
    """7 章の確かめの命令を shell を通さずに流し、 標準エラーと思わぬ終了コードを集める（読むだけ）。

    git には index を書かせず（`GIT_OPTIONAL_LOCKS=0`）、 fsmonitor の hook と daemon を動かさない
    （`-c core.fsmonitor=false`。 fsmonitor を使うかは、 上書きせずに config を読んで確かめの 3 で見る。 上書きで git は
    全部を見て回るので、 変更を知らせない hook の下の変更も 1 に出る）。"""

    def __init__(self, wt: str) -> None:
        self.wt = wt
        self.errors: "list[str]" = []
        self.env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")

    def run(self, what: str, cmd: "list[str]", ok: "tuple[int, ...]" = (0,), feed: "str | None" = None) -> "str | None":
        """流した標準出力。 標準エラーに出た・思わぬ終了コード・流せないときは errors に書き、 None を返す。"""
        try:
            r = subprocess.run(cmd, capture_output=True, env=self.env, timeout=PROBE_TIMEOUT,
                               input=None if feed is None else os.fsencode(feed),
                               stdin=subprocess.DEVNULL if feed is None else None)
        except (OSError, subprocess.TimeoutExpired) as ex:
            self.errors.append(f"{what}: 流せない（{type(ex).__name__}）")
            return None
        err = os.fsdecode(r.stderr).splitlines()
        bad = False
        if any(ln.strip() for ln in err):
            shown = [ln for ln in err if ln.strip()]
            self.errors.append(f"{what}: 標準エラーに {len(shown)} 行")
            self.errors += [f"    {ln}" for ln in shown[:SHOW_MAX]]
            if len(shown) > SHOW_MAX:
                self.errors.append(f"    ほか {len(shown) - SHOW_MAX} 行")
            bad = True
        if r.returncode not in ok:
            self.errors.append(f"{what}: 終了コード {r.returncode}")
            bad = True
        return None if bad else os.fsdecode(r.stdout)

    def git(self, what: str, *args: str, ok: "tuple[int, ...]" = (0,), feed: "str | None" = None,
            raw_config: bool = False) -> "str | None":
        pre = [] if raw_config else ["-c", "core.fsmonitor=false"]
        return self.run(what, ["git", "-C", self.wt, *pre, *args], ok=ok, feed=feed)


def _venvs_in(*paths: str) -> bool:
    return any(".venvs" in Path(p).parts for p in paths)


def remove_target(cwd: Path, given: str) -> "tuple[str, str]":
    """渡した道が、 外してよいかを確かめる作業ツリー（clone から作った作業ツリーの根）か。 (作業ツリー, git dir)。"""
    p = Path(given)
    wt = os.path.abspath(p if p.is_absolute() else cwd / p)
    if _venvs_in(wt, os.path.realpath(wt)):
        raise Stop("組の venv が読む物（`.venvs/` の下）では流しません。 人に聞く（開発の手順の 7 章・2 章の注）")
    if not os.path.isdir(wt):
        raise Stop(f"フォルダではありません: {wt}")
    rc, inside = _git(Path(wt), "rev-parse", "--is-inside-work-tree")
    if rc != 0 or inside != "true":
        raise Stop(f"git の作業ツリーではありません: {wt}")
    rc, top = _git(Path(wt), "rev-parse", "--show-toplevel")
    if rc != 0 or not top or os.path.realpath(top) != os.path.realpath(wt):
        raise Stop(f"作業ツリーの根を渡します（中の dir では、 確かめの 2 と 3 が作業ツリーの一部しか見ない）: {wt}")
    rc, gd = _git(Path(wt), "rev-parse", "--absolute-git-dir")
    rc2, common = _git(Path(wt), "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0 or rc2 != 0 or not gd or not common:
        raise Stop("この作業ツリーの git dir を読めません（人に聞く）")
    if os.path.realpath(gd) == os.path.realpath(common):
        raise Stop("clone（主の作業ツリー）です。 この子の命令は、 clone から作った作業ツリーを `git worktree remove` で"
                   "外す前の確かめだけを流します（clone は `git worktree remove` で外せない）")
    clone = Path(common).parent if Path(common).name == ".git" else Path(common)
    if _venvs_in(str(clone), os.path.realpath(clone)):
        raise Stop("組の venv が読む clone（`.venvs/` の下）の作業ツリーでは流しません。 人に聞く（開発の手順の 7 章・2 章の注）")
    return wt, gd


def _listed(lines: "list[str]", limit: "int | None") -> "list[str]":
    shown = lines if limit is None else lines[:limit]
    out = [f"    {ln}" for ln in shown]
    if len(lines) > len(shown):
        out.append(f"    ほか {len(lines) - len(shown)} 行")
    return out


def remove_check(cwd: Path, given: str) -> "tuple[list[str], bool]":
    """開発の手順の 7 章の、 作業ツリーを外す前の 4 つの確かめを流す。 (出す行, 外してよいか)。 読むだけ。"""
    wt, gd = remove_target(cwd, given)
    pr = Probe(wt)
    out = [f"作業ツリー: {wt}（手元の道。 ここに出る道と名前は、 報告・引き継ぎ・Issue と Pull Request に写さない）"]
    hits: "list[str]" = []

    # 1. Git の外の物と commit していない変更
    st = pr.git("1 の git status", "status", "--porcelain", "--ignored", "--untracked-files=normal")
    lines = [ln for ln in (st or "").splitlines() if ln]
    if lines:
        hits.append("1")
        ign = sum(1 for ln in lines if ln.startswith("!! "))
        unt = sum(1 for ln in lines if ln.startswith("?? "))
        out.append(f"1. Git の外の物と commit していない変更: {len(lines)} 行（`!!` Git で外した物 {ign}・"
                   f"`??` 追跡していない物 {unt}・commit していない変更 {len(lines) - ign - unt}）")
        out += _listed(lines, None)
    else:
        out.append("1. Git の外の物と commit していない変更: なし" if st is not None else
                   "1. Git の外の物と commit していない変更: 読めない（下の標準エラー）")

    # 2. 変更を status に出さなくする印（assume-unchanged・skip-worktree）
    lv = pr.git("2 の git ls-files -v", "ls-files", "-v")
    marked = [ln for ln in (lv or "").splitlines() if MARK_RE.match(ln)]
    if marked:
        hits.append("2")
        out.append(f"2. 変更を status に出さなくする印の付いたファイル: {len(marked)} 個（印は外さず、 中は開かない）")
        out += _listed(marked, SHOW_MAX)
    else:
        out.append("2. 変更を status に出さなくする印の付いたファイル: なし" if lv is not None else
                   "2. 変更を status に出さなくする印の付いたファイル: 読めない（下の標準エラー）")

    # 3. 作業ツリーの形（detached HEAD・submodule・fsmonitor・根より下の .git）
    shape: "list[str]" = []
    head = pr.git("3 の git symbolic-ref", "symbolic-ref", "-q", "HEAD", ok=(0, 1))
    if head is not None and not head.strip():
        shape.append("detached HEAD（その上の commit は、 外すとどの Branch からも辿れなくなる）")
    ls = pr.git("3 の git ls-files -s", "ls-files", "-s")
    subs = [ln for ln in (ls or "").splitlines() if ln.startswith("160000 ")]
    if subs:
        shape.append(f"submodule {len(subs)} 個")
    fsm = pr.git("3 の git config core.fsmonitor", "config", "--get", "--type=bool", "core.fsmonitor", ok=(0, 1),
                 raw_config=True)
    if fsm is not None and fsm.strip() not in ("", "false"):
        shape.append("fsmonitor を使う（変更を知らせない hook の下の変更は 1 にも 2 にも出ない）")
    for what, args, found in (
            ("3 の find（根より下の .git）", ["-mindepth", "2", "-iname", ".git"], "根より下の `.git`（名前は出さない）"),
            ("3 の find（根の直下の .git の大文字小文字違い）",
             ["-mindepth", "1", "-maxdepth", "1", "-iname", ".git", "!", "-name", ".git"],
             "根の直下の、 大文字小文字だけが違う `.git`（名前は出さない）")):
        f = pr.run(what, ["find", "-H", wt, *args, "-printf", ".git がある\n", "-quit"])
        if f and f.strip():
            shape.append(found)
    if shape:
        hits.append("3")
        out.append("3. 作業ツリーの形: " + "・".join(shape))
        out += _listed(subs, SHOW_MAX)
    else:
        rest = "（下の標準エラーで読めなかった物がある）" if pr.errors else ""
        out.append(f"3. 作業ツリーの形: Branch の上（{(head or '').strip() or '読めない'}）・submodule なし・fsmonitor なし・"
                   f"根より下の .git なし{rest}")

    # 4. 作業ツリーだけが持つ Git の記録
    recs: "list[str]" = []
    f = pr.run("4 の find（git dir の読めない物と symlink）",
               ["find", "-H", gd, "(", "!", "-readable", "-o", "-type", "d", "!", "-executable", "-o", "-type", "l", ")",
                "-printf", "読めない物がある\n", "-quit"])
    if f and f.strip():
        recs.append("作業ツリーごとの git dir に読めない物か symlink がある（中は開かない。 読めない reflog や ref は、"
                    " 下の確かめに黙って出ない）")
    refs = pr.git("4 の git for-each-ref（作業ツリーだけの ref）", "for-each-ref", "--format=%(refname)", *WORKTREE_REFS)
    names = [ln for ln in (refs or "").splitlines() if ln]
    if names:
        recs.append(f"作業ツリーだけの ref {len(names)} 個（消さない）")
    paths = pr.git("4 の git rev-parse --git-path", "rev-parse", "--path-format=absolute",
                   *[a for p in IN_PROGRESS for a in ("--git-path", p)])
    if paths is not None:
        marks = paths.splitlines()
        if len(marks) != len(IN_PROGRESS):
            pr.errors.append("4 の git rev-parse --git-path: 印の道の数が合わない")
        else:
            ops = [p for p, m in zip(IN_PROGRESS, marks) if os.path.lexists(m)]
            if ops:
                recs.append(f"途中で止まった操作の印 {'・'.join(ops)}（--abort や bisect reset を流さない）")
    count = lost_commits(pr)
    if count is not None and count != 0:
        recs.append(f"作業ツリーの HEAD の reflog にだけある commit {count} 個（ref と reflog を消さない）")
    if recs:
        hits.append("4")
        out.append("4. 作業ツリーだけが持つ Git の記録: " + "・".join(recs))
        out += _listed(names, SHOW_MAX)
    else:
        shown = "読めない" if count is None else str(count)
        out.append(f"4. 作業ツリーだけが持つ Git の記録: 読めない物と symlink なし・作業ツリーだけの ref なし・途中で止まった操作なし・"
                   f"HEAD の reflog にだけある commit {shown}")

    if pr.errors:
        out.append("標準エラー・思わぬ終了コード（その確かめは読めていない。 読めない・入れない dir の中は 1 にも 3 にも出ない）:")
        out += [ln if ln.startswith("    ") else f"  {ln}" for ln in pr.errors]
    else:
        out.append("標準エラー: なし")

    if not hits and not pr.errors:
        out.append(f"判定: 当たる物はありません。 `git worktree remove {wt}` で外してよい（--force は付けない。"
                   " この道具は外さない）")
        return out, True
    which = "・".join(hits + (["標準エラー"] if pr.errors else []))
    out.append(f"判定: 外さずに止まる（当たった所: {which}。 開発の手順の 7 章）")
    if "1" in hits:
        out.append("  - 1: commit していない変更は戻さず、 commit するか人に聞く。 `!!`・`??` の物は名前で確かめ（ファイルは"
                   "開かない）、 自分が作ったと記録で確かめられる一時の物だけを消してから、 流し直す。 組み上がった文書・"
                   "顧客のデータとその写し・ほかの物は消さずに人に聞く")
    if set(hits) - {"1"} or pr.errors:
        out.append("  - 2・3・4・標準エラー: 外すかは人が決める。 人の答えの前に外さない（印は外さず、 権限も変えず、 印の"
                   "付いたファイルと読めない dir の中は開かない。 途中の操作をやめず、 ref と reflog を消さない）")
    return out, False


def lost_commits(pr: Probe) -> "int | None":
    """作業ツリーの HEAD の reflog にだけあり、 Branch の reflog と ref から辿れない commit の数（7 章の確かめの 4 の
    最後の命令と同じ: HEAD の reflog の commit から、 Branch ごとの reflog と全部の ref を除いて数える）。 読めなければ None。"""
    head = pr.git("4 の git log -g HEAD", "log", "-g", "--format=%H", "HEAD")
    heads = pr.git("4 の git for-each-ref refs/heads", "for-each-ref", "--format=%(refname)", "refs/heads")
    every = pr.git("4 の git for-each-ref", "for-each-ref", "--format=^%(objectname)")
    if head is None or heads is None or every is None:
        return None
    feed = [head]
    for ref in heads.split():
        logs = pr.git("4 の git log -g（Branch の reflog）", "log", "-g", "--format=^%H", ref)
        if logs is None:
            return None
        feed.append(logs)
    feed.append(every)
    text = "".join(x if not x or x.endswith("\n") else x + "\n" for x in feed)
    n = pr.git("4 の git rev-list --count", "rev-list", "--count", "--ignore-missing", "--stdin", feed=text)
    if n is None or not n.strip().isdigit():
        if n is not None:
            pr.errors.append("4 の git rev-list --count: 数でない")
        return None
    return int(n.strip())


# ------------------------------------------------------------------ main

def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description="作業の置き場を、 開発の標準の形で作る（/branch・/experiment が呼ぶ）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worktree", help="clone の隣に作業ツリーと Branch を作る（checkout は動かさない）")
    w.add_argument("issue")
    w.add_argument("kind", choices=KINDS)
    w.add_argument("desc")
    e = sub.add_parser("experiment-dir", help="作業ルートに experiments/<Issue 番号>/ を作る")
    e.add_argument("issue")
    e.add_argument("--work-root")
    r = sub.add_parser("record", help="evaluation/ に評価の記録の骨組みを作る")
    r.add_argument("issue")
    r.add_argument("title")
    r.add_argument("--date")
    c = sub.add_parser("check", help="評価の記録が型に合うかを照らす")
    c.add_argument("files", nargs="+")
    x = sub.add_parser("remove-check",
                       help="作業ツリーを外す前の 4 つの確かめ（開発の手順の 7 章）を 1 つの命令で流す（読むだけ。 外さない）",
                       description="作業ツリーを `git worktree remove` で外す前の 4 つの確かめ（development-docs の開発の"
                                   "手順の 7 章「片付ける」）を流し、 当たった物を確かめの番号ごとに出す。 当たる物が無く、"
                                   " どの命令も標準エラーに何も出さないときだけ、 外してよいと出す（終了コード 0。 当たれば 1）。"
                                   " 読むだけで、 作業ツリーも Branch も消さない。")
    x.add_argument("worktree", help="外す前に確かめる作業ツリーの根（clone から作った物。 clone そのものは受けない）")
    a = ap.parse_args(argv)
    cwd = Path.cwd()
    try:
        if a.cmd == "worktree":
            target, branch = make_worktree(cwd, a.issue, a.kind, a.desc)
            print(f"作業ツリー: {target}（手元の道なので、 報告・引き継ぎ・Issue と Pull Request に写さない）")
            print(f"Branch: {branch}（origin の main から。 push は `git push -u origin {branch}`）")
            print("clone の checkout は動かしていません。 片付け: merge した時・取りやめた時に、 作ったセッションが"
                  "作業ツリーと手元の Branch を消す（開発の標準の 4 章）")
        elif a.cmd == "experiment-dir":
            path, made = make_experiment_dir(cwd, a.issue, a.work_root)
            print(f"実験の出力の置き場: {path}（{'作った' if made else '既にある。 中には触っていない'}）")
            print("この道は手元の道なので、 記録・Issue・Pull Request に書かない。 中の物を消す・動かすのは人だけ")
        elif a.cmd == "record":
            path = make_record(cwd, a.issue, a.title, a.date)
            print(f"評価の記録の骨組み: evaluation/{path.name}（「{PLACEHOLDER}」の所を書き、 check で確かめる）")
        elif a.cmd == "remove-check":
            lines, removable = remove_check(cwd, a.worktree)
            print("\n".join(lines))
            return 0 if removable else 1
        else:
            bad = 0
            for f in a.files:
                problems = check_record(Path(f))
                name = Path(f).name
                if problems:
                    bad += 1
                    print(f"NG: {name}")
                    for p in problems:
                        print(f"  - {p}")
                else:
                    print(f"OK: {name}")
            return 1 if bad else 0
    except Stop as ex:
        print(f"止めました: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
