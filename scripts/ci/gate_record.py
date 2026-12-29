#!/usr/bin/env python3
"""Reviewer への頼み・Merge の門の記録・merge の後の記録・Pull Request の本文の記録の行・決定の記録を、
Required Verification の記録と git・Pull Request の状態から作る。 **文を作るだけで、 GitHub へ書き込まない**
（`gh` は `pr view` と、 正本の main とその固定の印を読む決まった `api` の GET だけ）。 投稿・本文の差し替え・merge は、
Agent が中身を確かめてから行う。

    python3 scripts/ci/gate_record.py review <作業ツリー> --pr <番号> --issue <番号> --role a|b
        --rv-log <検査の出力> [--look <見てほしいこと>] [--human <作成者の判定>]
        [--prev <前の head> --fixed <直したこと> ...] [--out <ファイル>]
    python3 scripts/ci/gate_record.py gate <作業ツリー> --pr <番号> --rv-log <検査の出力>
        (--record <JSON> | --sync [--skipped-reason <理由>]) [--out <ファイル>]
    python3 scripts/ci/gate_record.py merged <作業ツリー> --pr <番号> --head <40 桁> [--note <文>] [--out <ファイル>]
    python3 scripts/ci/gate_record.py body <作業ツリー> --pr <番号> --rv-log <検査の出力> --out <ファイル>
    python3 scripts/ci/gate_record.py decision --record <JSON> [--out <ファイル>]
    python3 scripts/ci/gate_record.py pin-bump <.github の作業ツリー> [--to <commit>] --out <ファイル>

`gate --record` の JSON。 Reviewer を立てていない Pull Request（既定）は `reviews` を `"not_requested"` にし、 `rounds` と
A・B の読みを書かない。 立てた Pull Request は `"requested"` にし、 立てた役の結果を `rounds` に、 読みを `readings` に書く
（A だけ・B だけなら `"reviewers": ["b"]` のように立てた役も書く）。 `adjudication` は `applies` が true のときだけ書く:

    {"reviews": "requested",
     "rounds": [{"name": "1 回目", "head": "<commit>",
                 "a": {"result": "PASS | PASS WITH FOLLOW-UP | FAIL", "blocker": 0, "major": 0, "in_pr": 0}, "b": {...}}],
     "summary": "直したこと（任意）",
     "skipped_reason": "飛ばした試験の理由（記録の行の飛ばした試験が 0 でないときだけ。 0 なら書かない。 1 行）",
     "follow_up": {"in_pr": [], "post_merge": [], "external": [], "backlog": []},
     "human_required": {"applies": true, "reason": "当たる理由（1 行）", "readings": {"author": true, "a": false, "b": false},
                        "adjudication": {"words": "人の言葉のまま（1 行）", "at": "日時"}}}

`applies` が true のときは、 `adjudication`（Pull Request と head を名指しした人の言葉）の代わりに、 利用者の既定の承認
`"standing": {"words": "64-1-a 64-2-a", "at": "2026-12-25 02:54 JST ごろ", "rule": "MirumeAI/development-docs#1341"}` を
書ける（#661。 2026-12-25 の利用者の決定 64-1-a・64-2-a）。 値は道具が固定して持つ `STANDING` と同じときだけ受け、 両方は
書けない。 Pull Request の正味の差に守りの網のファイル（`STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）があれば、
既定の承認を断り、 今どおり `adjudication` を求める。

`decision --record` の JSON（人がチャットで選んだ進め方を決まった 5 行の型に組み立てる。 Pull Request も git も読まない）:

    {"words": "1-a 2-a",                      人が自分で書いた言葉（そのまま。 要約・言い換えをしない）
     "at": "2026-12-21 16:43 JST",            日時（日本時間。 末尾に「 ごろ」を付けてよい）
     "question": [{"title": "<決めることの題>", "options": [{"id": "1-a", "text": "<出した文のまま>", "recommended": true}]}]}

選びの番号（`id`）は、 問いの中で重ならない、 数字を含む形（`1`・`1-a`・`6-1-a`・`A1`）か 1 字の英字。 おすすめは
決めることごとに 1 つまで。 言葉の「推奨」は「おすすめ」と同じに読む（#651）。 言葉の中の問いの番号（選びの番号の頭の
共通の部分。 `59-1-a` の `59`）の名指し（`59`・範囲の `59〜62`・`59-62`・並びの `59・60`）に、 `DECISION_FILLER` の言葉
（「は」「も」「全部」など）だけを挟んで「おすすめ」「推奨」か 1 字の英字（`a`）が続く形は、 名指しした問いの決めることごとの
おすすめか、 選びの番号の最後がその字の選びにする（「59〜62 のすべてで全部おすすめ」「63 も全部おすすめ」「58 は全部 a」。
#658）。 名指しした問いが記録に無い・範囲が逆か決めることの数の上限を超える・同じ問いを 2 度名指しする・名指しした問いに
選びの番号もある・名指しに続く選びが無い・当てた選びが無い・名指しに結ばない「おすすめ」がほかの選びと並ぶ形は断る。
決定の記録は merge の承認ではなく、 門の記録（`gate`）の人の判断の読み方は変えない。 当たる形の決め方と断る形は、 開発の
手順の「報告の形」。 人の判断と決定の記録の `at` の中の日時の形（`YYYY-MM-DD HH:MM`・`YYYY-MM-DD`）は、 あり得る日時で、 今
（日本時間）より 5 分を超えて先でないこと（`at_problem`）。

終了コード: 0 文を作った ／ 1 門の条件を満たさない（止まる）／ 2 流せない（引数・ファイル・git・gh）。

道具が照らす物・照らさない物と止まる形は `scripts/ci/README.md` の「門の記録と頼みの文（`gate_record.py`）」の節、
決まり（Merge の門・人の判断が要る変更・名指しの決まり・同期の行・取り込みだけの head の変化の引き継ぎ）の正本は
development-docs の `02_github_workflow/pull_request_review.md`、 決定の記録の型は同じ Repository の開発の手順の「報告の形」。
顧客 Repository（`KNOWN` に無いもの）の文は画面に出さず `--out` に書き、 止まったときの文にも名前と git・gh の出力を出さない。
その投稿と merge の命令は、 名前を含まない形（作業ツリーに `cd` し、 `-R` を書かず、 出力を捨てる）で画面に出す（#690）。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import argparse
import datetime
import errno
import fnmatch
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import unicodedata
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

RECORD_PASS = "GitHub Actions unavailable — canonical verification PASS"

#: 正本の検査の道具（`run_required_verification.py`）が出す記録の行の形
RECORD = re.compile(
    re.escape(RECORD_PASS)
    + r"（(?P<slug>[^ （）]+) head (?P<head>[0-9a-f]{12})"
    r"・基準 (?P<base_ref>[^ ]+) (?P<base>[0-9a-f]{12}) を含む: (?P<has>はい|いいえ)"
    r"・正本の道具 (?P<canon_slug>[^ ]+) (?P<canon_ref>[^ ]+) (?P<canon>[0-9a-f]{12})・道具 [0-9a-f]{12}（(?P<same>正本と同じ|正本と違う)）・.+）$")

#: 両 Core の改名の前の名前。 別の Repository の名前として扱う（記録の行の Repository なら Pull Request と違うとして
#: 止まり、 人の判断の言葉にあれば別の Repository の名指しとして断る。 #281）
FORMER = ("PDM", "Image-Acquisition-PDM")
#: 改名の前の名前のうち、 置き場の名前としても残る物（GDM-inspection の作業ルートの `PDM/`。 GDM-inspection の
#: `docs/public_api.md` の「名前」の、 前の名前のまま変えない物）。 Core の Pull Request の人の判断の言葉に自然に入るので、
#: 置き場の道の形（下の `FOLDER`）は Repository の名指しと読まない（#384）
FOLDER_NAMES = ("PDM",)
#: 名前を出してよい Repository（顧客の名前ではない。 写しの同期の道具 `sync_copies.py` と同じ）。 **ここに無いものは顧客
#: Repository として扱う**
KNOWN = {"development-docs", ".github", ".github-private", "GDM-inspection", "GDM-inspection-engine",
         "GDM-machine-vision", "GDM-machine-vision-engine", "dev-portal", "docker-setup", *FORMER}

#: 検査の道具が出す、 段ごとの記録の場所
STEP_LOGS = re.compile(r"^段ごとの記録: (?P<dir>/.+)$", re.M)
#: 検査の道具が段ごとの記録の場所の直下に書く、 検査の Repository と head を持つファイル（#425）
SUMMARY = "summary.json"
#: 読む `summary.json` の大きさの上限（片付けの道具 `case_cache.MAX_SUMMARY` と同じ）
MAX_SUMMARY = 4 * 1024 * 1024
#: 行を崩しうる字の種類（検査の道具と同じ）
BREAKING = ("Cc", "Cf", "Zl", "Zp", "Cs")
#: 検査の道具（`run_required_verification._show`）が escape した字の形。 `\\` は `\`、 `\uXXXX`・
#: `\UXXXXXXXX` は行を崩しうる字。 段ごとの記録の道は、 この形で出る（#252）
SHOWN = re.compile(r"\\(\\|u[0-9a-f]{4}|U[0-9a-f]{8})")


def _unshow(text: str) -> "str | None":
    """検査の道具が escape して出した道を戻す。 検査の道具が出さない形（ほかの `\\` の使い方・escape
    していない行を崩す字・行を崩さない字の escape）は、 読めないとして None を返す（#252）。"""
    out, i = [], 0
    while i < len(text):
        m = SHOWN.match(text, i) if text[i] == "\\" else None
        if text[i] == "\\" and not m:
            return None
        if m is None:
            c, i = text[i], i + 1
            if unicodedata.category(c) in BREAKING:
                return None
        elif m[1] == "\\":
            c, i = "\\", m.end()
        else:
            n = int(m[1][1:], 16)
            if (n > 0x10FFFF or (m[1][0] == "U") != (n > 0xFFFF)     # `\\U` は U+FFFF を超える字だけ
                    or unicodedata.category(chr(n)) not in BREAKING):
                return None
            c, i = chr(n), m.end()
        out.append(c)
    return "".join(out)


PROFILE = "customer-profile.yaml"
EXPANSION = "PROFILE EXPANSION DETECTED"
#: main を追う ref を、 clone の refspec によらず更新する
FETCH_MAIN = ("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")

RESULTS = ("PASS", "PASS WITH FOLLOW-UP", "FAIL")
COUNTS = ("blocker", "major", "in_pr")
#: `--record` の `reviews` の値。 `requested` は立てた（人が頼んだかに関わらず、 立てて結果が出た物）、 `not_requested` は
#: 頼まれておらず立ててもいない。 書かないときは `rounds` があれば立てた物として読み（前の形）、 どちらも無ければ止める
REQUESTED, NOT_REQUESTED = "requested", "not_requested"
#: Reviewer を立てていない記録の門の記録に書く行
NO_REVIEW = "Reviewer: 立てていない（既定。人が頼んでいない）"
#: Reviewer の最後の報告の 4 行（development-docs の `02_github_workflow/pull_request_review.md` の「Reviewer の出力」の形。
#: 報告は Pull Request にコメントで残す）。 4 行ともそろったコメントを、 Reviewer を立てた跡と見る（`reviewer_reports`。
#: #593 の M-3）。 行の頭の空白と Markdown の印（`-`・`*`・`>`・`#`・`|`・`` ` ``・`_`）は飛ばし、 全角の字は NFKC で
#: そろえ、 大文字と小文字を区別しない。 雛形の `BLOCKER: <数>` のような数の無い行は当てない
REPORT_FORM = "`Result:`・`BLOCKER:`・`MAJOR:`・`IN-PR REQUIRED FIXES:` の 4 行"
REPORT_LINES = tuple(re.compile(r"^[\s>*_`#|-]*" + name + r"[\s*_`]*:[\s*_`]*" + value, re.M | re.I)
                     for name, value in (("Result", r"(?:PASS|FAIL)(?![A-Za-z])"), ("BLOCKER", "[0-9]+"),
                                         ("MAJOR", "[0-9]+"), (r"IN-PR\s*REQUIRED\s*FIXES", "[0-9]+")))

#: Reviewer の役割（雛形の 1 行目の名前と「見てほしいこと」）
ROLES = {
    "a": ("A", "Correctness", "Issue の要求との一致・実装の正しさ・回帰・試験・範囲・文書の整合"),
    "b": ("B", "Security / Safety", "顧客データの露出・秘密と資格情報・危ない権限・迂回の道・"
          "workflow と GitHub の安全・危ない副作用・顧客の間の混入、人の判断が要る変更に当たるか"),
}
RECHECK_LOOK = "前の所見が直ったか・変わった所に新しい問題が無いか"
TAIL = ("顧客の名前と値は、報告に写さないでください。GitHub への操作は読むだけにしてください。\n"
        "最後に、見た head、follow-up の 4 つの分類、Result と BLOCKER・MAJOR・IN-PR REQUIRED FIXES の数を出してください。\n")

#: 人の判断の印の言葉と人の確認の言葉。 人の判断の欄（adjudication）のほかに書かせない（人の確認の言葉は、 人の判断の欄にも書かせない）
MARKS = ("人の判断（人の言葉のまま）", "Human Adjudication", "Human Verification")
#: 番号の区切りに使うダッシュ（`-`・U+2010〜U+2015 の `‐`〜`―`・`−`・長音の `ー`〔半角の `ｰ` は NFKC で `ー`〕）。
#: 文字の集まり（`[...]`）の中に置く形
DASHES = "\\-\u2010-\u2015\u2212\u30fc"
#: 人の言葉の中の Pull Request の番号（`#7`・`PR 7`・`PR-7`・`PR ― 7`・`PR: 7`・`PR = 7`・`PR 番号 7`・`PR ナンバー 7`・
#: `Pull 7`・`Pull Request 7`・`Pull Request number 7`・`PR number is 7`・`PR #s 7`・`プルリク 7`・`№7`・URL の `/pull/7`。 元の文と
#: NFKC にそろえた文の両方で照らす）。 空白の並びは、 字をはさまずに 2 つ続けない（長い空白で照らしが遅くならないように）
NUMBER = re.compile(r"(?:(?:#|№|/pull/)\s*|(?<![A-Za-z])(?:PRs?|Pull[\s-]*Requests?|Pull|プルリク(?:エスト)?|No\.)"
                    r"\s*(?:の\s*)?(?:(?:番号|ナンバー|numbers?|num\.?|no\.?)\s*(?:(?:[はが]|is)\s*)?)?"
                    r"(?:(?:#s?|[:=" + DASHES + r"])\s*)?)([0-9]+)", re.I)
#: 番号を前に書いた形（`8 番の PR`・`8 番目のプルリク`）
NUMBER_BEFORE = re.compile(r"(?<![0-9A-Za-z])([0-9]+)\s*番目?\s*(?:の\s*)?(?:PRs?|Pull[\s-]*Requests?|プルリク)"
                           r"(?![A-Za-z])", re.I)
#: 番号を前に書いた形の前に並べた番号（`7・8 番の PR`・`7 番と 8 番の PR` の 7）。 番号の前から 1 つずつたどる
#: （`$` は番号の前）。 前の番号の後の `番`（`番目`）の有無は問わない
BEFORE_MORE = re.compile(r"(?<![0-9A-Za-z])([0-9]{1,6})\s*(?:番目?\s*)?(?:[・、,/&~〜" + DASHES + r"]|と|および|及び|や|から|"
                         r"または|(?:and|or|to)(?![A-Za-z]))\s*$", re.I)
#: 番号の前置き（Repository の名前の後ろに来ると、 その名前を Pull Request の Repository と読む）
#: 後ろに境を置く（`pr…`・`pull` で始まる英語の言葉と、 番号の続かない `pull`・`no.` を前置きに数えない。 #135 の Reviewer A）。
#: `Pull #7`・`No. #7`・`Pull-#7`・`No.: 7` のように、 区切りや `#` をはさんで番号が続く形も前置き（#137）
PR_WORDS = (r"(?:[#№]|PRs?(?![A-Za-z])|Pull[\s-]*Requests?(?![A-Za-z])|Pull(?=[\s:=" + DASHES + r"]*[#№0-9])|プルリク"
            r"|No\.(?=[\s:=" + DASHES + r"]*(?:#\s*)?[0-9]))")
#: GitHub の略した書き方（`MirumeAI/<名前>#7`・`<owner> / <名前> #7`・`<owner>/<名前> の #7`・`<owner>/<名前>: #7`・
#: `<owner>/<名前> で PR 7`・`<owner>/<名前> No.7`・`<owner>/<名前> Pull #7`・`<owner>/<名前> No. #7`）。
#: Repository がこの Pull Request の Repository でなければ止める
SLUG_NUMBER = re.compile(r"(?<![\w.-])([A-Za-z0-9_.-]+)\s*/\s*([A-Za-z0-9_.-]+)\s*(?::\s*)?(?:[のでに]\s*)?" + PR_WORDS,
                         re.ASCII | re.I)
#: `/` の後ろが名指しの続き（空白・`:`・`の`・`で`・`に` をはさんだ番号の前置き・番号を前に書いた形・GitHub の Repository の
#: 中の道の言葉）の形。 下の `FOLDER` と `PATH_GOES_ON` の `/` の後ろに当てる
NAMING_AFTER_SLASH = (r"\s*(?::\s*)?(?:[のでに]\s*)?(?:" + PR_WORDS + r"|[0-9]+\s*番|"
                      r"(?:pulls?|issues|tree|blob|commits?|compare|releases|tags|branches)(?![A-Za-z0-9_.-]))")
#: 置き場の道の形（`FOLDER_NAMES` の名前のすぐ後ろに `/` が続く形。 `PDM/`・`~/PDM/models/`・`wheelhouse/pdm/<タグ>/`）。
#: 人の判断の言葉の中のこの形は、 Repository の名指しに数えない（#384）。 次の形は置き場と読まず、 今までどおり名指しとして断る:
#: 名前の前が英数字・`_`・`.`・`-` の形（`a-PDM/`・`Image-Acquisition-PDM/`。 名前の一部と読む）と、 `/` の後ろに（空白・`:`・
#: `の`・`で`・`に` をはさんでも）番号の前置き（`PR_WORDS`）・番号を前に書いた形（`7 番の PR`）・GitHub の Repository の中の
#: 道の言葉（`pull`・`issues`・`tree`・`blob`・`commit` など）が続く形（`PDM/ #7`・`PDM/pull/7`・`PDM/commit/<head>`）。
#: `/` の前の owner の照らし（`MirumeAI/PDM/`）と URL の照らし（`…/PDM/pull/7`）は、 この形に関わらず今までどおり
FOLDER = re.compile(r"(?<![\w.-])(?:" + "|".join(map(re.escape, FOLDER_NAMES)) + r")/(?!" + NAMING_AFTER_SLASH + ")",
                    re.ASCII | re.I)
#: 道の一部の形（#640）。 名前を出してよい Repository の名前が道の 1 つの段で、 すぐ後ろの `/` に次の段の字が続く形
#: （`.github/workflows/basic-checks.yml`・`docs/.github/x`・`~/.github/x`）と、 前の段の `/` の後ろで `/` で終わる形
#: （`docs/.github/`）は、 人の判断の言葉の中の Repository の名指しに数えない（`_path_part`）。 次の形は今までどおり名指しと
#: して断る: 名前の前が `-` の形（`a-GDM-inspection/x`。 名前の一部と読む。 `FOLDER` と同じ）・`/` の後ろが名指しの続き
#: （`NAMING_AFTER_SLASH`。 `.github/pull/7`・`.github/tree/main`）・GitHub の URL の Repository の位置（`GITHUB_REPO_AT`。
#: `github.com/<owner>/.github/actions`）・前の段の無い `/` で終わる形（`.github/`）・後ろに `/` の無い形（`docs/.github`）。
#: `/` の前の owner の照らし（`MirumeAI/.github/x`）と URL の照らしは、 この形に関わらず今までどおり
PATH_GOES_ON = re.compile(r"/(?!" + NAMING_AFTER_SLASH + r")(?P<next>[A-Za-z0-9_.*-])?", re.ASCII | re.I)
#: GitHub の URL の Repository の位置の前（`github.com/<owner>/`・`api.github.com/repos/<owner>/`。 名前の前の短い範囲に当てる）
GITHUB_REPO_AT = re.compile(r"github\.com\s*/\s*(?:repos\s*/\s*)?[A-Za-z0-9_.-]+\s*/\s*$", re.ASCII | re.I)
#: 道の段の字（名前の前の段の終わりの字）
SEGMENT_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.*-")
#: owner の後に `の`・`:`・空白で続く言葉のうち、 名前として読まないもの（`MirumeAI の PR #7`・`MirumeAI の No.7` の
#: `PR`・`No.7` と、 数字だけの言葉）。 `/` で続く形（`MirumeAI/PR-7`）には当てない（main と同じく止める）
NOT_A_NAME = re.compile(r"(?:prs?|pull|no\.?|nums?\.?|numbers?)[0-9._-]*|[0-9._-]+", re.ASCII | re.I)
#: コメントの位置の付いた URL（`…/pull/7#issuecomment-…`・`#discussion_r…`・`#pullrequestreview-…`）の `/pull/7#`。
#: 略した書き方（`<owner>/<名前>#7`）の形にも当たるが、 Repository と読まない（URL の Repository は `_pull_slugs` で照らす。 #137）
PULL_ANCHOR = re.compile(r"/pull/[0-9]+#[A-Za-z]", re.I)
#: URL の番号の後ろの位置（`#issuecomment-1`）。 並べた番号（`…/pull/7#issuecomment-1 と 8` の 8）を探す前に飛ばす（#137 の Reviewer A）
URL_ANCHOR = re.compile(r"#[A-Za-z][A-Za-z0-9_-]*")
#: 番号のすぐ後に並べた番号（`#7・8`・`PR 7, 8`・`#7 と 8`・`#7 and 8`・`#7〜9`・`#7-8`・`#7 や 8`・`#7 & 8`）。
#: 7 桁以上の数字（数字だけの head の先頭）と、 すぐ後に英字が続くもの（head の先頭）は番号に数えない
MORE_NUMBER = re.compile(r"\s*(?P<sep>[・、,/&~〜" + DASHES + r"]|と|および|及び|や|から|または|(?:and|or|to)(?![A-Za-z]))"
                         r"\s*#?\s*([0-9]{1,6})(?![0-9A-Za-z])", re.I)
#: 区切りの後ろで、 並べた番号に数えない日付と時刻（`10/28`・`2026-10-28`・`10:30`・`10月28日` など）。
#: 月は 1〜12・日は 1〜31・時は 0〜23・分は 0〜59 のときだけ日付と時刻とみなす（`13/14` は番号に数える）。
#: 番号の前置き（`#`・`PR` など）の直後と、 `/` で続く番号（`#7/8/9`）は、 日付として扱わない
DATE_TIME = re.compile(r"(?:(?:19|20)[0-9]{2}[-/.](?P<ym>[0-9]{1,2})(?:[-/.](?P<yd>[0-9]{1,2}))?"
                       r"|(?P<m>[0-9]{1,2})/(?P<d>[0-9]{1,2})|(?P<h>[0-9]{1,2}):(?P<mi>[0-9]{2})(?::[0-9]{2})?)(?![0-9])"
                       r"|(?=[0-9]{1,4}[年月日時分])(?:[0-9]{4}年)?(?:[0-9]{1,2}月)?(?:[0-9]{1,2}日)?(?:[0-9]{1,2}時)?"
                       r"(?:[0-9]{1,2}分)?")   # 和文の日付と時刻は、 年・月・日・時・分の続きを 1 つとして飛ばす
#: 番号を範囲や続きとしてつなぐ区切り。 この後ろの数字は、 日付の形でも番号に数える（`#7/8/9`・`#7-8-9`）
CHAIN_SEPS = set("/~〜-\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u30fc")


def _date_time_end(text: str, pos: int) -> "int | None":
    """`pos` から始まる数字が本当の日付・時刻の形なら、 その終わりの位置（区切りの後ろの数字を番号に数えないため）。"""
    m = DATE_TIME.match(text, pos)
    if not m or m.end() == pos:
        return None
    g = {k: int(v) for k, v in m.groupdict().items() if v is not None}
    month, day = g.get("ym", g.get("m")), g.get("yd", g.get("d", 1))
    if month is not None and not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    if "h" in g and not (g["h"] <= 23 and g["mi"] <= 59):
        return None
    return m.end()
HEX_TOKEN = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{12,40}(?![0-9A-Za-z])")
#: 12 桁より短い 16 進の並び。 a〜f を含むものだけを head として照らす（数字だけの日付・時刻は除く）
SHORT_HEX = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,11}(?![0-9A-Za-z])")
#: 記録の行の、 飛ばした試験の件数
SKIPPED = re.compile(r"・飛ばした試験 ([0-9]+) 件・")
#: 記録の行の、 変異の確かめの形（#514。 検査の道具の `MutationScope.note`）。 Pull Request の head の検査は、 変異の行を
#: Pull Request の差から選んだ行に絞る（「選んだ N 行／全 M 行」）。 この項の無い記録は前の版の道具の物で、 全部を流している
MUTATIONS = re.compile(r"・変異 (?:(?P<all>全部)|選んだ (?P<picked>[0-9]+) 行／全 (?P<total>[0-9]+) 行)・")
#: 正本（共通の検査の道具の置き場）。 記録の行の正本の commit を、 merge の前の今の正本の main と照らす
#: （RV の後に正本が進んだら、 その記録は門に使わない。 development-docs#762 の 2-a。 #311）
CANONICAL = "MirumeAI/.github"


def repo_main(slug: str) -> tuple:
    """`slug`（`<owner>/<名前>`）の GitHub の main の commit を読む gh の引数（merge の命令が、 作業ツリーに依らずに main の
    進みを照らす。 #515）。"""
    return ("api", f"repos/{slug}/commits/main", "--jq", ".sha")


CANONICAL_MAIN = repo_main(CANONICAL)

HERE = Path(__file__).resolve().parent


def _canonical_pin_module():
    """固定の印の部品（`canonical_pin.py`。 この道具と同じ置き場。 検査の道具が読む物と同じ。 #605）。"""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import canonical_pin
    return canonical_pin


CP = _canonical_pin_module()
#: 正本の main の固定の印のファイルを読む gh の引数（merge の命令は `--jq .sha` で blob を照らす。 #605）
PIN_CONTENTS = f"repos/{CANONICAL}/contents/{CP.PIN_REL}"
PIN_SHA = ("api", PIN_CONTENTS, "--jq", ".sha")
#: 写しの同期の照らし（`gate --sync`）で、 正本の中身を読む clone（この道具の置き場。 試験は差し替える）
CANONICAL_ROOT = HERE.parents[1]
#: 写しの同期の照らしが、 正本の main と同じであることを求める道具（照らしそのもの・写しの一覧と `.ci-copy-allow` の
#: 読み方・写しの種類を持つ。 古い道具で照らして省かないため）
SYNC_TOOLS = ("scripts/ci/gate_record.py", "scripts/ci/copy_sync_check.py", "scripts/ci/sync_copies.py")
#: 照らしが通ったときに、 門の記録に書く Reviewer A・B と人の判断の扱い（development-docs#972）
SYNC_SKIP = "省く（写しの同期・道具の照らし）"
#: 門の記録の終わりに書く、 道具が見ない条件の参照（一覧は決まりの文書にだけ置く）
NOT_SEEN = ("道具が見ない条件（development-docs の `02_github_workflow/pull_request_review.md` の「Merge の門」・同期の行）を満たし、"
            "人の確認が要る場面（`03_customer_development/customer_isolation_check.md` の「要る場面」）に当たらないことを"
            "Agent が確かめてから、head を固定して Squash and merge する。")
#: 門の記録に、 前と後の中身の hash と merge の後の確かめを書き添える写しの種類（`sync_copies.KINDS` の名前。
#: 決定 5 のとおり省く。 development-docs#972）
GUARD_KINDS = ("ガード", "ガードの回帰テスト")
#: 写しのファイルとして受ける mode（普通のファイル。 symlink・submodule は受けない）
REGULAR = ("100644", "100755")
#: 正本の Pull Request の門の記録のコメントの見出し（下の `cmd_gate` が作る記録の頭）
GATE_HEADING = "## Merge の門の記録"
#: 写しの同期の門の記録の見出し（`sync_record` が作る記録の頭）
SYNC_GATE_TITLE = f"{GATE_HEADING}（AUTO MERGE Gate・写しの同期）"
#: 門の記録の、 merge する head の行（`cmd_gate`・`sync_record` が作る形。 取り込んだ Pull Request の門を辿るときに読む。 #496）
GATE_HEAD = re.compile(r"^- merge する head: `([0-9a-f]{40})`", re.M)
#: Squash and merge の commit の題の終わりの Pull Request の番号（`sync_copies.PR_SUFFIX` と同じ形）
SQUASH_SUFFIX = re.compile(r"\(#([0-9]+)\)\s*$")

#: 守りの境のファイル。 **決まりの文（Merge の門の 6）はこの一覧を指す**ので、「人の判断が要る変更」の表の守りの境の行を
#: 変えたら同じ時に直す。 表の行より広く取る（`.ci-*` の許しの一覧と Core の `tests/ci/` も）。 道のどの段の下でも〔dir の名前
#: そのものの道も〕・NFC・大文字小文字を区別せずに当て、 名前は glob も書け、 名前の変更は前と後の両方の道で見る
GUARD_DIRS = (".claude/", ".github/", "scripts/ci/", "tests/ci/", "dev/", "deploy/bundle/")
GUARD_NAMES = ("install-user-hooks.py", "test_install_user_hooks.py", "test_guard_main.sh", ".ci-*", ".ci-copy-allow",
               ".ci-ignore", ".ci-leak-allow", ".ci-imports-allow", PROFILE, "settings.json", "settings.local.json")
#: 利用者の既定の承認（2026-12-25 の利用者の決定 64-1-a・64-2-a。 決まりは MirumeAI/development-docs#1341、 決定の記録は
#: `STANDING_RECORD`）。 人の判断が要る変更の merge の承認を、 Pull Request と head を名指しした人の言葉
#: （`human_required.adjudication`）の代わりに、 この既定の承認（`human_required.standing`）で済ませる。 記録の物が、 この
#: 固定の物と言葉・日時・決まりの番号まで同じときだけ受ける。 **固定を変える（戻す・狭める・言葉を替える）のは、 この道具を
#: 変える Pull Request だけ**で、 それは下の守りの網のファイルなので、 既定の承認を使えず、 名指しの人の承認が要る
STANDING = {"words": "64-1-a 64-2-a", "at": "2026-12-25 02:54 JST ごろ", "rule": "MirumeAI/development-docs#1341"}
#: 既定の承認の決定の記録の置き場（門の記録に書く）
STANDING_RECORD = "MirumeAI/.github#661"
#: 既定の承認を断り、 今どおり Pull Request と head を名指しした人の言葉を求める、 Pull Request の正味の差のファイル（守りの
#: 網そのもの。 決定 64-1-a）: ガードと設定（`.claude/` の下と `settings.json`・`settings.local.json`）・この道具とその試験・
#: 案件の宣言（作成者と別の人の確かめが要る）。 当て方は `GUARD_DIRS`・`GUARD_NAMES` と同じ（道のどの段でも〔dir の名前
#: そのものの道も〕・NFC・大文字と小文字を区別しない・名前の変更は前と後の両方の道）
STANDING_DIRS = (".claude/",)
STANDING_NAMES = ("settings.json", "settings.local.json", "gate_record.py", "test_gate_record.py", PROFILE)
#: Repository ごとに足す守りの網のファイルの名前（同じ当て方）: development-docs の決まりの文書で、 Merge の門と既定の承認の
#: 範囲を書いた所（`02_github_workflow/pull_request_review.md` と `CLAUDE.md`）
STANDING_RULES = {"MirumeAI/development-docs": ("CLAUDE.md", "pull_request_review.md")}
#: 正本の検査が読まない物（人と Agent の道具とその試験・人の読む文書）。 正本の進みがこれだけなら検査を流し直さない（#455）。
#: **ここに無い物は全部、 読む物として扱う**。 値は、 workflow に書かれていたらその物を読む物に戻す言葉。 正本から流す検査が
#: ここの物を読まないことは試験が照らす（#467）ので、 読むように変える・検査を足す Pull Request は同じ時にここから外す
CANON_NOT_READ = {
    "scripts/ci/gate_record.py": "gate_record", "scripts/ci/test_gate_record.py": "gate_record",
    "scripts/ci/case_cache.py": "case_cache", "scripts/ci/test_case_cache.py": "case_cache",
    "scripts/ci/case_cleanup.py": "case_cleanup", "scripts/ci/test_case_cleanup.py": "case_cleanup",
    "scripts/ci/case_mutation.py": "case_mutation", "scripts/ci/test_case_mutation.py": "case_mutation",
    "scripts/ci/org_audit.py": "org_audit", "scripts/ci/test_org_audit.py": "org_audit",
    "scripts/ci/sync_copies.py": "sync_copies", "scripts/ci/test_sync_copies.py": "sync_copies",
    "scripts/ci/new_customer_repo.py": "new_customer_repo", "scripts/ci/test_new_customer_repo.py": "new_customer_repo",
    "scripts/ci/test_scoped_check.py": "test_scoped_check",
    "scripts/ci/merge_queue.py": "merge_queue", "scripts/ci/test_merge_queue.py": "merge_queue",
    "scripts/ci/README.md": "README.md",
    # 固定の印（#605）。 検査の道具は印を origin の main から読み、 固定の commit の木の印は読まない（前と今の固定の差に
    # 印のファイルの変化〔印を上げた commit〕があっても、 固定の版の検査は変わらない）
    "scripts/ci/CANONICAL_PIN": "CANONICAL_PIN",
    "scripts/screen_walk/": "screen_walk",
    "scripts/platform/": "scripts/platform",
    "templates/": "templates/",
    "README.md": "README.md", "CLAUDE.md": "CLAUDE.md", "SECURITY.md": "SECURITY.md", "SUPPORT.md": "SUPPORT.md",
    # GitHub と人が読む Issue Form・Pull Request の雛形・脆弱性報告のフォームと、 貢献の案内（#640）。 読むのは手元の道具
    # （Issue の本文の照らし・写しの同期・顧客案件を作る道具）とこの Repository の自分の試験だけで、 正本から流す検査は
    # 読まない（試験 `CanonicalAdvanceTest` が、 正本の検査の読む物に名前が出ないことを照らす）
    ".github/ISSUE_TEMPLATE/": "ISSUE_TEMPLATE", ".github/PULL_REQUEST_TEMPLATE.md": "PULL_REQUEST_TEMPLATE",
    ".github/VULNERABILITY_REPORT.yml": "VULNERABILITY_REPORT", "CONTRIBUTING.md": "CONTRIBUTING",
}
#: Pull Request の workflow が使う、 正本の再利用 workflow の名前
REUSABLE = re.compile(r"MirumeAI/\.github/\.github/workflows/([A-Za-z0-9_.-]+)@", re.I)
#: 正本の進みの照らしで、 中身が同じことを門の記録に名指しする検査の道具
RV_TOOL = "scripts/ci/run_required_verification.py"
#: 門の記録の道具（この道具）の正本の道。 引き継ぎか正本の進みの照らしを使うときは、 動いているこの道具が今の正本の main の
#: 物と同じことを照らす（古い clone の道具の照らしで、 確かめ直しと人の判断の取り直しを代えない。 #460 の Reviewer B の B-1。
#: `--sync` の `SYNC_TOOLS` と同じ形）
GATE_TOOL = "scripts/ci/gate_record.py"
#: 門の記録・止める文に並べる道の数の上限
SHOW_MAX = 20

FOLLOW = (("in_pr", "In-PR Required Fix"), ("post_merge", "Post-Merge"),
          ("external", "External Task"), ("backlog", "Backlog"))
HEX = re.compile(r"^[0-9a-f]{7,40}$")
FULL = re.compile(r"^[0-9a-f]{40}$")
PR_URL = re.compile(r"^https://github\.com/([^/\s]+/[^/\s]+)/pull/([0-9]+)$")


class Stop(Exception):
    """門の条件を満たさない（終了コード 1）。"""


class Fatal(Exception):
    """流せない（終了コード 2）。"""


class SyncMiss(Stop):
    """写しの同期の照らしが通らない（人の判断を省かずに今の門へ戻す。 終了コード 1）。 今の門は development-docs の
    `02_github_workflow/pull_request_review.md` の「Merge の門」と同期の行（Reviewer A・B は既定で立てない。
    development-docs#1066。 #532）。"""

    def __init__(self, why: str) -> None:
        super().__init__(f"写しの同期の照らしが通りません: {why}。人の判断を省かず、今の門（`gate --record`。写しの部分も"
                         "中身で「人の判断が要る変更」の表に当てはめ、当たるときは人の判断を取る。Reviewer A・B は人が頼んだ"
                         "ときだけ立てる）へ戻してください")


# ---------------------------------------------------------------- git と gh
def _run(args: list, cwd: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    except OSError:
        raise Fatal(f"{args[0]} を動かせません（作業ツリーの道と、{args[0]} が入っているかを確かめてください）") from None


def _git(wt: Path, *args: str) -> str:
    r = _run(["git", *args], wt)
    if r.returncode != 0:
        raise Fatal(f"git {args[0]} が失敗しました")
    return r.stdout.strip()


def _commit(wt: Path, ref: str, what: str) -> str:
    """7〜40 桁の commit を、 作業ツリーの 40 桁に直す。"""
    if not isinstance(ref, str) or not HEX.match(ref):
        raise Fatal(f"{what} は 7〜40 桁の commit で書いてください")
    r = _run(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], wt)
    if r.returncode != 0:
        raise Fatal(f"{what} の commit が作業ツリーにありません（短すぎて 1 つに決まらないときも）")
    return r.stdout.strip()


def _one_line(text, what: str, mention_ok: bool = False) -> str:
    """空でない 1 行。 印の言葉を断る（`mention_ok` なら、 記録の形〔`Human Verification:` など〕だけを断る）。"""
    if not isinstance(text, str) or not text.strip() or "\n" in text or "\r" in text:
        raise Fatal(f"{what} は空でない 1 行の文で書いてください")
    if mention_ok:
        # 頼む文は GitHub に載せないので、 印の言葉に触れるのはよい。 記録の形（印の言葉の後に、 記号だけをはさんで
        # 区切り〔`:`・`=`・ダッシュ・矢印・`|`・かぎ括弧など〕か結果の言葉〔`PASS`・`承認` など〕が来る）だけを断る
        if re.search(_mark_re() + RECORD_AFTER_MARK, _norm(text)):
            raise Fatal(f"{what} に、人の判断・人の確認の記録の形（`Human Adjudication:`・`Human Verification:` など）を"
                        "書かないでください（言葉に触れるだけなら書けます。触れるだけで止まったときは、"
                        "`が完了したかを確かめる`・`の完了を待つか` のように言い直してください。"
                        "`scripts/ci/README.md` の「門の記録と頼みの文（`gate_record.py`）」の節）")
        return text.strip()
    return _no_mark(text.strip(), what)


#: 記録の形の区切り（`:`・`=`・ダッシュ・矢印・`|`・かぎ括弧・`✓` などの印）と、 結果の言葉
RECORD_SEP = (r"[:=>|「『\"“" + DASHES + r"\u2190-\u21ff\u2794-\u27bf\u27f0-\u27ff\u2900-\u297f\u2b00-\u2bff"
              r"\u25b6\u25ba\u2611\u2705\u2713-\u2718\u274c]")
RESULT_WORD = r"(?:pass|fail|ok|lgtm|approv|merge|done|verified|済|合格|承認|完了|確認済|確認した)"
#: `の`・`が`・`を` の後ろで見る結果の言葉（`確認しました` も見るため `確認`）。 どの言葉も、 ほかの言葉の頭にならない
#: （短い言葉で照らし直して、 名詞として触れる形の見分けを外さないように）
RESULT_WORD_AFTER = r"(?:pass|fail|ok|lgtm|approv|merge|done|verified|済|合格|承認|完了|確認)"
#: `を` の後ろで、 結果をまだ得ていないと言う言葉（`待つ`・`求める`・`頼む`・`お願いする`・`要する`・`要求する`・
#: `要請する`・`依頼する`・`仰ぐ`・`必要とする`）。 一覧に無い言葉（`を確認した`・`を得た`・`を受けた`・`を見た`・
#: `を確かめた` など）は断る側に置く。 `頼`・`要`・`仰` は、 同じ字で始まる別の言葉（`頼りに`・`頼って`・`要約`・`仰せ`）を
#: 通さないよう、 活用の字まで見る。 名詞の `頼み`（`頼みに`・`頼みとして`・`頼みの綱`）と `要するに` も断る（#139・#141 と、
#: その Reviewer A・B）。 `を` の側とそろえ、 間の空白 1 つ（`頼み に`・`要する に`）も見る（#143）。 `頼みに行く`・`頼みにくい`・
#: `要するには` も止まる（迷ったら断る側。 `頼む`・`要する` と言い直せば通る）
WO_MENTION = (r"(?:お?(?:待|求|頼(?:み(?! ?[にとの])|[まむめもん])|願)|要(?:す(?!る ?に)|[さしせ])|要求|要請|依頼"
              r"|仰[いがぎぐげご]|必要)")
#: 結果の言葉に名詞として触れる形（英語の語尾の後のすぐ後に `の`、 `を` と WO_MENTION、 または送り仮名の後に問いの `か`）。
#: #137・#139。 問いの `か` は、 後ろが文の終わり・ひらがなでない字・`を`・`は`・`も`・`どうか` のときだけ（`から`・
#: `ばかり`・`かつ` の `か` を問いと読まない。 #137 の Reviewer A・B）
MENTION = (r"[a-z]* ?(?:の|を(?= ?" + WO_MENTION + r")"
           r"|[\u3041-\u309f]*か(?:どうか)?(?=$|[^\u3041-\u309f]|[をはも]))")
#: 頼む文で、 印の言葉の後に来ると記録の形とみなすもの（`_norm` した文に当てる。 `Human Verification: PASS`・
#: `Human Verification → PASS`・`Human Verification = PASS`・`Human Verification PASS`・`Human Verification ✓`・
#: `Human Verification は PASS`・`Human Verification の結果: PASS`・`Human Verification's result: PASS`・
#: `Human Verification が済んだ`・`Human Verification を確認した`・`人の判断（人の言葉のまま）「x」`）。
#: `の`・`が`・`を` の後ろの結果の言葉は、 名詞として触れる形（MENTION。 `Human Adjudication が merge の前に要るか`・
#: `Human Verification の完了を待つか`・`Human Verification が完了したか`）だけを通す（`が完了しています`・`が PASS なので`・
#: `の承認を受けた` は断る。 #137 の Reviewer A・B と #139）。 迷ったら断る側に置く
RECORD_AFTER_MARK = (r"[\W_]*?(?:(?:s[\W_]*?)?(?:(?:は|is)[\W_]*?)?(?:" + RECORD_SEP + "|" + RESULT_WORD + ")"
                     r"|(?:(?:の|が|を|s)[\W_]*?)?(?:結果|result)[\W_]*?(?:(?:は|が|is)[\W_]*?)?"
                     r"(?:" + RECORD_SEP + "|" + RESULT_WORD + ")"
                     r"|(?:s[\W_]*?)?(?:の|が|を)[\W_]*?(?:(?:は|が|is)[\W_]*?)?"
                     r"(?:" + RECORD_SEP + "|" + RESULT_WORD_AFTER + "(?!" + MENTION + ")))")

#: 外さない結合の字（かなの濁点・半濁点。 `プルリク` などの字を変えないため）
KEEP_MARKS = {"\u3099", "\u309a"}


def _bare(text: str, form: str, strip: bool = True) -> str:
    """書式の字（Cf。 ゼロ幅の空白など）を外して、 `form` で正規化する（番号・head・印の言葉を、 見えない字で割って
    隠せないように）。 `strip` なら結合の字（Mn・Me）も外す（上に重なる字で割って隠せないように）。 結合の字は、
    分けてから外す（`u` と U+0301 が `ú` の 1 字に合わさって残らないように）。"""
    t = "".join(c for c in text if unicodedata.category(c) != "Cf")
    if strip:
        t = "".join(c for c in unicodedata.normalize("NFD", t)
                    if unicodedata.category(c) not in ("Mn", "Me") or c in KEEP_MARKS)
    return unicodedata.normalize(form, t)


def _norm(text: str) -> str:
    """印の言葉を照らす形（NFKC・大文字と小文字を区別しない・空白を 1 つに）。"""
    return re.sub(r"\s+", " ", _bare(text, "NFKC")).casefold()


def _mark_re(marks=MARKS) -> str:
    """印の言葉を探す正規表現（`_norm` した文に当てる）。 印の言葉の字（文字と数字）だけを並べ、 字の間の空白・記号・
    括弧の有無を問わない（`人の判断 (人の言葉のまま)`・`Human–Verification`・`Human **Adjudication**` も印）。"""
    return "(?:" + "|".join(r"[\W_]*".join(re.escape(c) for c in _norm(m) if c.isalnum()) for m in marks) + ")"


def _no_mark(text: str, what: str) -> str:
    t = _norm(text)
    if re.search(_mark_re(("Human Verification",)), t):
        raise Fatal(f"{what} に人の確認（Human Verification）の言葉を書かないでください"
                    "（人の確認は、人が自分で Pull Request に書く記録で、門の記録に写さない）")
    if re.search(_mark_re(), t):
        raise Fatal(f"{what} に人の判断の印の言葉を書かないでください（人の判断は adjudication にだけ書く）")
    return text


class Ctx:
    """作業ツリーと Pull Request。 Pull Request は `gh pr view` で読むだけ。"""

    def __init__(self, worktree: str, number: int, fields: str, out: "str | None") -> None:
        self.wt = Path(_git(Path(worktree), "rev-parse", "--show-toplevel"))
        self.head = _git(self.wt, "rev-parse", "HEAD")
        self.number = number
        r = _run(["gh", "pr", "view", str(number), "--json", f"url,{fields}"], self.wt)
        if r.returncode != 0:
            raise Fatal("gh で Pull Request を読めません（番号・認証・作業ツリーの origin を確かめてください）")
        try:
            self.pr = json.loads(r.stdout)
        except ValueError:
            raise Fatal("gh の出力を読めません") from None
        m = PR_URL.match(str(self.pr.get("url") or ""))
        if not m or int(m.group(2)) != number:
            raise Fatal("Pull Request の URL を読めません")
        self.slug = m.group(1)
        self.masked = self.slug.split("/", 1)[1] not in KNOWN
        self.canon_adv = None           # 正本の進みの照らしが通ったときの結果（#455）
        self.pin_bump = None            # 固定の印を上げる Pull Request の照らしの結果（#605）
        if self.masked and not out:
            raise Fatal("顧客 Repository の文は画面に出しません。--out でファイルに書いてください")

    def need_open(self) -> None:
        if self.pr.get("state") != "OPEN":
            raise Stop("Pull Request が開いていません")


# ---------------------------------------------------------------- 検査の記録の行
def _read_log(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise Fatal("検査の出力（--rv-log）を読めません") from None


def read_record(path: str) -> "re.Match":
    """検査の出力から、 PASS の記録の行を 1 つだけ取り出す。"""
    text = _read_log(path)
    if re.search(r"^結果: FAIL", text, re.M):
        raise Stop("検査の出力に FAIL があります（落ちた検査の出力は門に使えません）")
    lines = {ln.strip() for ln in text.splitlines() if ln.strip().startswith(RECORD_PASS)}
    if not lines:
        raise Stop("検査の出力に PASS の記録の行がありません（流せなかった検査は門に使えません）")
    if len(lines) > 1:
        raise Stop("検査の出力に違う記録の行が 2 つ以上あります（1 回分の出力を渡してください）")
    m = RECORD.match(lines.pop())
    if not m:
        raise Stop("記録の行の形が、正本の検査の道具の形と違います")
    return m


def check_record(ctx: Ctx, m: "re.Match") -> None:
    """記録の行が、 作業ツリーと Pull Request の今の head の、 使える検査であること。"""
    if ctx.pr.get("headRefOid") != ctx.head:
        raise Stop("作業ツリーの head が Pull Request の head と違います（push していない commit か、古い作業ツリー）")
    if m["slug"] != ctx.slug:
        raise Stop("記録の行の Repository が Pull Request と違います")
    if not ctx.head.startswith(m["head"]):
        raise Stop("記録の行の head が今の head と違います（今の head で検査を流し直してください）")
    if m["base_ref"] != f"origin/{ctx.pr.get('baseRefName')}":
        raise Stop("記録の行の基準が Pull Request の base と違います")
    if m["has"] != "はい":
        raise Stop("記録の行の head が基準を含みません（main を取り込んで流し直してください）")
    if m["same"] != "正本と同じ":
        raise Stop("記録の行の道具が正本と違います（正本の clone を最新にして流し直してください）")
    if m["canon_slug"] != CANONICAL:
        raise Stop(f"記録の行の正本が {CANONICAL} ではありません")
    if ctx.slug != CANONICAL and m["canon_ref"] != CP.PIN_WORD:
        raise Stop(f"記録の行の正本の道具が、固定の印の版（「{CP.PIN_WORD}」）ではありません（固定の外の道具で流した記録と、前の版の"
                   "検査の道具の記録は、門に使いません。#605。development-docs#1253 の決定 21-4-a）。.github の clone を"
                   " `git pull --ff-only` で最新にし、`--canonical-ref` を渡さずに流し直してください")


def canonical_main(wt: Path) -> str:
    """今の正本の main の commit（40 桁）。 読めなければ止める（照らせないまま門を通さない）。"""
    r = _run(["gh", *CANONICAL_MAIN], wt)
    sha = r.stdout.strip() if r.returncode == 0 else ""
    if not FULL.match(sha):
        raise Fatal(f"今の正本（{CANONICAL} の main）を gh で読めません")
    return sha


def canonical_pin(wt: Path, main: str) -> "tuple[str, str]":
    """今の正本の main（`main`）の固定の印の commit（40 桁）と、 印のファイルの blob（merge の命令が照らす）。 GitHub の
    contents を `gh api` で、 その main の commit で読む（読むだけ）。 読めない・形が違えば止める（#605）。"""
    import base64
    r = _run(["gh", "api", f"{PIN_CONTENTS}?ref={main}"], wt)
    try:
        info = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        info = None
    if not isinstance(info, dict) or info.get("type") != "file" or info.get("encoding") != "base64" \
            or not isinstance(info.get("content"), str) or not isinstance(info.get("sha"), str):
        raise Fatal(f"今の正本（{CANONICAL} の main）の固定の印（`{CP.PIN_REL}`）を gh で読めません")
    try:
        data = base64.b64decode("".join(info["content"].split()), validate=True)
        pin = CP.parse(data)
    except (ValueError, CP.PinError):
        raise Stop(f"今の正本の main の固定の印（`{CP.PIN_REL}`）の形が違います（40 桁の commit と改行 1 つ）") from None
    if CP.blob_sha(data) != info["sha"]:
        raise Fatal(f"今の正本の main の固定の印（`{CP.PIN_REL}`）の中身と blob の名前が合いません")
    return pin, info["sha"]


def canonical_state(ctx: "Ctx") -> dict:
    """門が照らす正本（#605）。 `main` は今の正本の main の commit（門と照らしの道具はこれと同じことを照らす）。 `ref` は
    記録と比べる commit（ほかの Repository は今の main の固定の印の commit、 `MirumeAI/.github` 自身は main）。"""
    main = canonical_main(ctx.wt)
    if ctx.slug == CANONICAL:
        return {"main": main, "ref": main, "pinned": False, "blob": None}
    pin, blob = canonical_pin(ctx.wt, main)
    return {"main": main, "ref": pin, "pinned": True, "blob": blob}


def _canon_name(st: dict) -> str:
    """門の記録と止める文の、 比べた正本の呼び方。"""
    return "正本の固定の印の commit" if st["pinned"] else "正本の main"


def _open_why(e: OSError) -> str:
    """開けなかった理由の言い方（道は出さない）。 リンクと権限を分ける（#427 の Reviewer B の INFO-3）。"""
    if e.errno == errno.ELOOP:          # O_NOFOLLOW で開いた物の最後がリンク
        return "がリンク"
    if e.errno in (errno.EACCES, errno.EPERM):
        return "を権限で開けない"
    return "を開けない"


def _same_commit(full, short: str) -> bool:
    """summary の 40 桁の commit が、 記録の行の頭（12 桁）と合うか。"""
    return isinstance(full, str) and FULL.fullmatch(full) is not None and full.startswith(short)


def _summary_problem(ctx: Ctx, m: "re.Match", logs_fd: int) -> "str | None":
    """段ごとの記録の場所が、 この検査の物と確かめられない理由（確かめられたら None。 #425）。

    検査の道具は、 段ごとの記録の場所の直下に `summary.json`（検査の Repository・head・結果・基準・正本の commit）を
    書いてから、 その場所を出力の終わりの行に出す。 作業の場所の名前（`mirumeai/w/<番号>`）は片付けの後に使い回される
    ので、 中の `summary.json` を、 門の記録の対象（Pull Request の Repository と今の head。 記録の行の Repository と
    head は `check_record` で照らし済み）と、 記録の行（PASS・基準・正本の commit）と照らす。 同じ Repository と head を
    流し直した別の検査（落ちた検査・別の基準の検査）の記録も読まない。 `logs_fd`（開いた場所）の直下の物を、 リンクを
    辿らずに、 ふつうのファイルだけを上限まで読む（片付けの道具 `case_cache._read_nofollow` と同じ読み方）。 理由の文に、
    道と Repository の名前を入れない。"""
    try:
        # O_NONBLOCK: FIFO などで待たない（ふつうのファイルでなければ、 下で読まずに断る）
        fd = os.open(SUMMARY, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=logs_fd)
    except FileNotFoundError:
        return f"{SUMMARY} が無い"
    except OSError as e:
        return f"{SUMMARY} {_open_why(e)}"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):      # dir・FIFO など
            return f"{SUMMARY} がふつうのファイルでない"
        chunks, size = [], 0
        while size <= MAX_SUMMARY:                      # 上限を 1 バイト超えるまでしか読まない
            chunk = os.read(fd, MAX_SUMMARY + 1 - size)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        data = b"".join(chunks)
    except OSError:
        return f"{SUMMARY} を読めない"
    finally:
        os.close(fd)
    if len(data) > MAX_SUMMARY:
        return f"{SUMMARY} が大きすぎる"
    try:
        summary = json.loads(data.decode("utf-8"))      # 検査の道具は UTF-8 で書く（#121）
    except (ValueError, RecursionError):
        summary = None
    if not isinstance(summary, dict):
        return f"{SUMMARY} の形が違う"
    if summary.get("repository") != ctx.slug:
        return f"{SUMMARY} の Repository が違う（別の検査の場所）"
    if summary.get("head") != ctx.head:
        return f"{SUMMARY} の head が違う（別の検査の場所）"
    if summary.get("passed") is not True:
        return f"{SUMMARY} の検査が PASS でない（別の検査の場所）"
    if not _same_commit(summary.get("base"), m["base"]):
        return f"{SUMMARY} の基準が記録の行と違う（別の検査の場所）"
    if not _same_commit(summary.get("canonical"), m["canon"]):
        return f"{SUMMARY} の正本の commit が記録の行と違う（別の検査の場所）"
    return None


def _has_word(fd: int, word: bytes) -> bool:
    """開いたファイルに word があるか（少しずつ読む。 読み分けの境をまたぐ word も見つける）。"""
    tail = b""
    while True:
        chunk = os.read(fd, 1 << 20)
        if not chunk:
            return False
        buf = tail + chunk
        if word in buf:
            return True
        tail = buf[-(len(word) - 1):]


def _expansion_in(logs_fd: int) -> "tuple[bool, str | None]":
    """開いた段ごとの記録の場所（`logs_fd`）の中を、 リンクを辿らずに歩いて、 混入の知らせを探す（#427 の Reviewer B の
    INFO-1。 summary を照らした場所と同じ物を読む）。 (見つけたか, 読めない物があったときの理由)。 リンク・FIFO など
    ふつうのファイルでない物は読まない（前の `rglob` と同じ）。 開いた fd は全部閉じる。"""
    word = EXPANSION.encode()
    errors: list = []
    walk = os.fwalk(".", dir_fd=logs_fd, follow_symlinks=False, onerror=errors.append)
    try:
        for _, _, files, sub in walk:
            for name in sorted(files):
                try:
                    if not stat.S_ISREG(os.stat(name, dir_fd=sub, follow_symlinks=False).st_mode):
                        continue            # リンク・FIFO などは読まない
                    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=sub)
                except FileNotFoundError:
                    continue                # 歩く間に消えた
                except OSError as e:
                    errors.append(e)        # 読めない物があっても、 ほかの物は読み続ける（知らせを見落とさない）
                    continue
                try:
                    if stat.S_ISREG(os.fstat(fd).st_mode) and _has_word(fd, word):
                        return True, None
                except OSError as e:
                    errors.append(e)
                finally:
                    os.close(fd)
    except OSError as e:
        errors.append(e)
    finally:
        walk.close()                        # 途中で抜けても、 歩く間に開いた dir の fd を閉じる
    return False, (f"段ごとの記録の中の物{_open_why(errors[0])}" if errors else None)


def check_human_verification(ctx: Ctx, rv_log: str, m: "re.Match") -> None:
    """人の確認が要る Pull Request でないこと（要るものは、 この道具の外）。 `m` は記録の行（`read_record`）。"""
    base = _git(ctx.wt, "merge-base", "origin/main", ctx.head)
    changed = _git(ctx.wt, "diff", "--no-renames", "--name-only", "-z", base, ctx.head).split("\0")
    if any(Path(c).name == PROFILE for c in changed if c):
        raise Stop(f"{PROFILE} を変える Pull Request は、人の確認（Human Verification）が要るので、この道具の外です")
    found = STEP_LOGS.search(_read_log(rv_log))
    shown = _unshow(found["dir"]) if found else None
    logs_fd, why = None, None
    if shown is not None:
        try:
            # 場所を一度だけ、 リンクを辿らずに開き、 summary の照らしと中を歩くのに同じ fd を使う（読む間に道を
            # 差し替えられても、 照らした場所と違う場所を読まない。 #427 の Reviewer B の INFO-1）
            logs_fd = os.open(shown, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except (FileNotFoundError, NotADirectoryError, ValueError):
            # 無い（dir でない・NUL を含む道も）。 Linux は、 リンクを O_DIRECTORY|O_NOFOLLOW で開くと ENOTDIR を返す
            # ので、 リンクは見分けて、 無いものとして扱わない
            try:
                if stat.S_ISLNK(os.lstat(shown).st_mode):
                    why = "段ごとの記録の場所がリンク"
            except (OSError, ValueError):
                pass
        except OSError as e:
            why = f"段ごとの記録の場所{_open_why(e)}"
    if logs_fd is None and why is None:
        if ctx.masked:
            raise Stop("検査の段ごとの記録が読めないので、PROFILE EXPANSION DETECTED が無いことを確かめられません（検査を流し直してください）")
        return              # 顧客 Repository でなければ、 混入の検査（宣言との照合）は流れない
    try:
        if why is None:
            problem = _summary_problem(ctx, m, logs_fd)
            why = f"場所の {problem}" if problem is not None else None
        if why is None:
            # 別の検査の段ごとの記録は読まない（その場所に混入の知らせがあっても、 無くても、 この検査の物ではない）
            hit, why = _expansion_in(logs_fd)
            if hit:
                raise Stop(f"検査が {EXPANSION} を出しています。人の確認（Human Verification）が要るので、この道具の外です")
    finally:
        if logs_fd is not None:
            os.close(logs_fd)
    if why is not None:
        if ctx.masked:
            raise Stop(f"この検査の段ごとの記録が読めない（{why}）ので、PROFILE EXPANSION DETECTED が無いことを"
                       "確かめられません（検査を流し直してください）")
        # 顧客 Repository でなければ、 段ごとの記録の場所が無いときと同じく止めない（混入の検査は流れない）
        ctx.notes.append(f"知らせ: 検査の段ごとの記録を読めませんでした（{why}）。顧客 Repository でないので"
                         "止めません（混入の検査は顧客 Repository でだけ流れる）")


def _scoped_check():
    """変異の行の選び方の道具（`scoped_check.py`。 この道具と同じ置き場。 検査の道具が絞るときに読む物と同じ）。"""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import scoped_check
    return scoped_check


def mutation_line(ctx: Ctx, m: "re.Match", main: str) -> str:
    """記録の行の変異の確かめの形を読み、 門の記録の行を返す（#514）。 変異を絞った記録は、 Pull Request の差（main から
    head まで。 main は記録の基準と同じことを照らした後）に選べない変更（`scoped_check.unselectable`。 依存の固定・ガードと
    設定・変異の仕組み・CI の一覧・混入の宣言・Core の版の選び・workflow の部品）があれば受けない（検査の道具が選べない変更で
    全部を流すことを、 ここで照らし直す。 道は顧客 Repository では出さない）。 版の出どころのファイル（`pyproject.toml`）の差が
    版の数字の行だけの物は、 検査の道具と同じく、 main と head の中身を読んで選べる物にする（`scoped_check.rev_reader`。 #599）。"""
    got = MUTATIONS.search(m.group(0))
    if got is None or got["all"]:
        return "- 変異の確かめ: 全部（検査が変異の表の全部の行を流した）"
    picked, total = int(got["picked"]), int(got["total"])
    changed = [p for p in _git(ctx.wt, "diff", "--no-renames", "--name-only", "-z", main, ctx.head).split("\0") if p]
    sc = _scoped_check()
    stop = sc.unselectable(changed, sc.rev_reader(ctx.wt, main, ctx.head))   # 版の数字の行だけの差は選べる（#599）
    if stop:
        raise Stop(f"Pull Request の差に選べない変更{_shown([p for p, _w in stop], ctx.masked)}"
                   "（scoped_check の UNSELECTABLE_DIRS・UNSELECTABLE_NAMES）があるのに、検査は変異の行を絞っています"
                   f"（選んだ {picked} 行／全 {total} 行）。今の正本の検査の道具で流し直してください（選べない変更があれば"
                   "全部を流します。--all-mutations でも全部）")
    return (f"- 変異の確かめ: Pull Request の差から選んだ行だけ（選んだ {picked} 行／全 {total} 行。選ばなかった "
            f"{total - picked} 行。選び方は `scripts/ci/scoped_check.py`。Pull Request の差に選べない変更"
            "〔`scoped_check.UNSELECTABLE_DIRS`・`UNSELECTABLE_NAMES`〕が無いことを門の記録の道具が照らし直した。"
            "選び漏れは main の 1 日 1 回の全部の検査が見る。#514）")


# ---------------------------------------------------------------- review
def cmd_review(a) -> "tuple[Ctx, str]":
    ctx = Ctx(a.worktree, a.pr, "state,headRefOid,baseRefName", a.out)
    ctx.need_open()
    check_record(ctx, m := read_record(a.rv_log))
    letter, title, look = ROLES[a.role]
    if (a.role == "b") != (a.human is not None):
        raise Fatal("作成者の「人の判断が要る変更」の判定（--human）は、Reviewer B にだけ必ず渡します")
    lines = []
    if a.prev:
        prev = _commit(ctx.wt, a.prev, "前の head（--prev）")
        if prev == ctx.head:
            raise Fatal("前の head が今の head と同じです（確かめ直しは head が変わったときに頼みます）")
        if not a.fixed:
            raise Fatal("確かめ直しには、直したこと（--fixed）を 1 つ以上渡してください")
        lines += [f"- 確かめ直し: 前の head {prev}。変わった所は {ctx.wt} で git diff {prev[:12]}..HEAD",
                  "- 直したこと:", *(f"  - {_one_line(x, '--fixed', True)}" for x in a.fixed)]
        look = RECHECK_LOOK + ("・人の判断が要る変更に当たるか" if a.role == "b" else "")
    elif a.fixed:
        raise Fatal("--fixed は確かめ直し（--prev）のときだけ使えます")
    if a.look is not None:
        look += "。" + _one_line(a.look, "--look", True)
    head = [f"Reviewer {letter}（{title}）として、{ctx.slug} #{ctx.number}（Issue #{a.issue}）を"
            "読み取りだけでレビューしてください。",
            f"- head: {ctx.head}",
            f"- 差分: {ctx.wt} で git diff origin/{ctx.pr['baseRefName']}...HEAD",
            f"- Required Verification: {m.group(0)}",
            f"- 見てほしいこと: {look}"]
    if a.role == "b":
        head.append(f"- 作成者の「人の判断が要る変更」の判定: {_one_line(a.human, '--human', True)}")
    return ctx, "\n".join(head + lines) + "\n" + TAIL


# ---------------------------------------------------------------- gate
def _review(x, where: str) -> dict:
    if not isinstance(x, dict) or set(x) != {"result", *COUNTS}:
        raise Fatal(f"{where} は result・blocker・major・in_pr の 4 つで書いてください")
    if x["result"] not in RESULTS:
        raise Fatal(f"{where} の result は {' / '.join(RESULTS)} のどれかです（略さない）")
    for k in COUNTS:
        if type(x[k]) is not int or x[k] < 0:
            raise Fatal(f"{where} の {k} は 0 以上の整数です")
    # BLOCKER と MAJOR は必ず In-PR に数える。 FAIL は In-PR が 1 以上（正本の「Reviewer の出力」）
    if x["in_pr"] < x["blocker"] + x["major"]:
        raise Fatal(f"{where} の in_pr が BLOCKER と MAJOR の数より少ない（報告を写し直してください）")
    if (x["result"] == "FAIL") != (x["in_pr"] > 0):
        raise Fatal(f"{where} の result と in_pr が合いません（FAIL は in_pr が 1 以上）")
    return x


#: 日本時間
JST = datetime.timezone(datetime.timedelta(hours=9), "JST")
#: 人の判断と決定の記録の日時で、 今より先として受ける幅（#640）。 記録の日時は、 人の言葉を受けた時に `date` で取った分までの
#: 時刻か、 それより前の「 ごろ」で（秒を切り捨てるので、 取った時計では今より先にならない）、 ふつうは道具を流す同じ機械の
#: 時計で取る。 先になりうるのは、 別の機械（案件の機体など）の時計で取ったときのずれだけなので、 その数分を受ける幅にする。
#: これより先の日時（見積もった時刻。 2026-12-22 に Agent が 3 回書きかけた）は断る
AT_AHEAD = datetime.timedelta(minutes=5)
#: 日時の文の中の、 日時の形（`YYYY-MM-DD HH:MM`・`YYYY-MM-DDTHH:MM`〔merge の列の道具 `merge_queue.AT` と同じ〕と、 日付だけの
#: `YYYY-MM-DD`）。 前後に数字が続く並びは日時と読まない
AT_SHAPE = re.compile(r"(?<![0-9])([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[ T]([0-9]{2}):([0-9]{2}))?(?![0-9])")


def _now() -> datetime.datetime:
    """今の日本時間（試験は差し替える）。"""
    return datetime.datetime.now(JST)


def at_problem(text: str) -> "str | None":
    """日時の文（`text`）の中の日時の形（`AT_SHAPE`。 全角の数字も NFKC でそろえて読む）のどれかが、 あり得ない日時
    （13 月・32 日・25 時・60 分・2 月 30 日など）か、 今（日本時間）より `AT_AHEAD` を超えて先なら、 その理由（無ければ None）。
    日付だけの形は、 今の日付より後の日付を先として断る。 日時の形の無い文と、 過去の日時は照らさずに通す（前からの記録の
    読み直しを壊さない。 #640）。 理由の文には、 見つけた日時の形だけを写す。"""
    now = _now()
    for m in AT_SHAPE.finditer(unicodedata.normalize("NFKC", text)):
        y, mo, d = (int(x) for x in m.groups()[:3])
        try:
            if m[4] is None:
                ahead = datetime.date(y, mo, d) > (now + AT_AHEAD).date()
            else:
                ahead = datetime.datetime(y, mo, d, int(m[4]), int(m[5]), tzinfo=JST) > now + AT_AHEAD
        except ValueError:
            return f"「{m[0]}」はあり得ない日時です（月・日・時・分の範囲と、その月の日の数を確かめてください）"
        if ahead:
            what = (f"今日（{now:%Y-%m-%d} JST）より後の日付" if m[4] is None else
                    f"今（{now:%Y-%m-%d %H:%M} JST）より {int(AT_AHEAD.total_seconds() // 60)} 分を超えて先")
            return f"「{m[0]}」が、{what}です（記録の日時は、人の言葉を受けた時に `date` で取った時刻を書く）"
    return None


def load_record(path: str, wt: Path) -> dict:
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Fatal("--record の JSON を読めません") from None
    if not isinstance(rec, dict) or not set(rec) <= {"reviews", "reviewers", "rounds", "summary", "skipped_reason",
                                                     "follow_up", "human_required"} \
            or "human_required" not in rec:
        raise Fatal("--record は human_required と、reviews・rounds（と任意の summary・skipped_reason・follow_up）で"
                    "書いてください")
    # Reviewer を立てたか（#477。 人が頼んだか・頼みを取り下げたかに関わらず、 立てて結果が出たら立てた物。
    # development-docs#1067）。 書かないときは、 rounds があれば立てた物（前の形）。 どちらも無ければ止める
    if "reviews" not in rec and "rounds" not in rec:
        raise Fatal(f"--record に reviews も rounds もありません（書き漏れを通さない。Reviewer を立てていないなら "
                    f"reviews: \"{NOT_REQUESTED}\"、立てたなら〔人が頼んだか・頼みを取り下げたかに関わらず〕rounds に"
                    "立てた Reviewer A・B の結果を書く）")
    reviews = rec.get("reviews", REQUESTED)
    if type(reviews) is not str or reviews not in (REQUESTED, NOT_REQUESTED):
        raise Fatal(f"reviews は \"{REQUESTED}\"（Reviewer A・B を立てた。人が頼んだか・頼みを取り下げたかに関わらず）か "
                    f"\"{NOT_REQUESTED}\"（頼まれておらず、立ててもいない）で書いてください")
    rec["reviews"] = reviews
    if reviews == NOT_REQUESTED and "rounds" in rec:
        raise Fatal(f"reviews が \"{NOT_REQUESTED}\" なのに rounds があります（Reviewer を立てたなら、人が頼んだか・頼みを"
                    f"取り下げたかに関わらず reviews を \"{REQUESTED}\" にし、立てた Reviewer の結果を rounds に書く）")
    if reviews == REQUESTED and "rounds" not in rec:
        raise Fatal(f"reviews が \"{REQUESTED}\" なのに rounds がありません（立てた Reviewer A・B の結果を rounds に書く）")
    rounds = rec.get("rounds", [])
    if reviews == REQUESTED and (not isinstance(rounds, list) or not rounds):
        raise Fatal("rounds に Reviewer の結果を 1 回以上書いてください")
    for i, r in enumerate(rounds):
        where = f"rounds[{i}]"
        if not isinstance(r, dict) or not set(r) <= {"name", "head", "a", "b"} \
                or not {"name", "head"} <= set(r) or not ({"a", "b"} & set(r)):
            raise Fatal(f"{where} は name・head と、a・b の少なくとも 1 つで書いてください")
        if "|" in _one_line(r["name"], f"{where}.name"):
            raise Fatal(f"{where}.name に | を使わないでください")
        r["head"] = _commit(wt, r["head"], f"{where}.head")
        for role in ("a", "b"):
            if role in r:
                _review(r[role], f"{where}.{role}")
    # 立てた Reviewer（#544）。 決まりの Merge の門の 3・4 は役ごとなので、 A だけ・B だけも立てられる。 書かなければ
    # 前の形のとおり A と B の両方を立てた物（立てた役の結果の書き漏れを、 結果が無いとして止めるため）。 rounds に
    # 立てていない役の結果があれば止める
    if "reviewers" in rec and reviews == NOT_REQUESTED:
        raise Fatal(f"reviews が \"{NOT_REQUESTED}\" なのに reviewers があります（立てた Reviewer は reviews を "
                    f"\"{REQUESTED}\" にして書く）")
    roles = rec.get("reviewers", ["a", "b"]) if reviews == REQUESTED else []
    if reviews == REQUESTED and (not isinstance(roles, list) or not roles or len(set(roles)) != len(roles)
                                 or not set(roles) <= {"a", "b"}):
        raise Fatal("reviewers は、 立てた Reviewer を \"a\"・\"b\" の重ならない list で書いてください（例 [\"b\"]。"
                    "書かなければ両方）")
    rec["reviewers"] = sorted(roles)
    for i, r in enumerate(rounds):
        extra = sorted({"a", "b"} & set(r) - set(roles))
        if extra:
            raise Fatal(f"rounds[{i}] に、 reviewers で立てていない Reviewer の結果（{'・'.join(extra)}）があります")
    summary = rec.get("summary", "")
    if not isinstance(summary, str):
        raise Fatal("summary は文で書いてください")
    _no_mark(summary, "summary")
    if "skipped_reason" in rec:
        rec["skipped_reason"] = _one_line(rec["skipped_reason"], "skipped_reason")
    follow = rec.get("follow_up", {})
    if not isinstance(follow, dict) or not set(follow) <= {k for k, _ in FOLLOW}:
        raise Fatal("follow_up は in_pr・post_merge・external・backlog で書いてください")
    for k, v in follow.items():
        if not isinstance(v, list):
            raise Fatal(f"follow_up.{k} は文の list で書いてください")
        follow[k] = [_one_line(x, f"follow_up.{k}") for x in v]
    hr = rec["human_required"]
    if not isinstance(hr, dict) or type(hr.get("applies")) is not bool:
        raise Fatal("human_required.applies は true か false で書いてください")
    # 当たるときの人の判断は、 名指しの人の言葉（adjudication）か利用者の既定の承認（standing。 #661）のどちらか 1 つ
    if hr["applies"] and {"adjudication", "standing"} <= set(hr):
        raise Fatal("human_required に adjudication（Pull Request と head を名指しした人の言葉）と standing（利用者の既定の"
                    "承認）の両方があります。どちらか 1 つだけを書いてください（#661）")
    how = "standing" if "standing" in hr and "adjudication" not in hr else "adjudication"
    if set(hr) != {"applies", "reason", "readings", *((how,) if hr["applies"] else ())}:
        raise Fatal("human_required は applies・reason・readings（当たるときは adjudication か standing のどちらか 1 つも）で"
                    "書いてください")
    hr["reason"] = _one_line(hr["reason"], "human_required.reason")
    rd = hr["readings"]
    if reviews == NOT_REQUESTED:
        # Reviewer を立てていないので、 読みは作成者の物だけ（A・B の読みの欄は無い。 #477）
        if not isinstance(rd, dict) or set(rd) != {"author"} or type(rd["author"]) is not bool:
            raise Fatal(f"Reviewer を立てていない記録（reviews: \"{NOT_REQUESTED}\"）の human_required.readings は、"
                        "作成者の読み author だけを true か false で書いてください（A・B の読みの欄は書かない）")
    else:
        # 読みを求める Reviewer は、 立てた役（reviewers）だけ（#544）
        want = set(rec["reviewers"])
        if not isinstance(rd, dict) or set(rd) not in (want, want | {"author"}) \
                or any(type(v) is not bool for v in rd.values()):
            raise Fatal("human_required.readings は、 立てた Reviewer の読み（" + "・".join(rec["reviewers"])
                        + "）と任意の author（作成者の読み）を、 true か false で書いてください（立てていない Reviewer の"
                        "読みは書かない）")
    if hr["applies"] and how == "standing":
        # 利用者の既定の承認は、 道具が固定して持つ物（`STANDING`）と言葉・日時・決まりの番号まで同じときだけ受ける（#661）
        st = hr["standing"]
        if not isinstance(st, dict) or set(st) != set(STANDING) or any(type(v) is not str for v in st.values()):
            raise Fatal("standing は words（利用者の言葉）・at（日時）・rule（決まりの番号）の 3 つを文で書いてください"
                        "（値は道具が固定して持つ既定の承認 `gate_record.STANDING` と同じ）")
        diff = [k for k in STANDING if st[k] != STANDING[k]]
        if diff:
            raise Fatal(f"standing の {'・'.join(diff)} が、道具が固定して持つ既定の承認（言葉「{STANDING['words']}」・日時"
                        f"「{STANDING['at']}」・決まり {STANDING['rule']}。決定の記録 {STANDING_RECORD}）と違います。既定の承認は"
                        "固定の物と同じときだけ受けます（固定を変えるのは、この道具を変える Pull Request だけ）")
    elif hr["applies"]:
        adj = hr["adjudication"]
        if not isinstance(adj, dict) or set(adj) != {"words", "at"}:
            raise Fatal("adjudication は words（人の言葉のまま。1 行）と at（日時）で書いてください")
        for k in ("words", "at"):
            if not isinstance(adj[k], str) or not adj[k].strip() or "\n" in adj[k] or "\r" in adj[k]:
                raise Fatal(f"adjudication.{k} は空でない 1 行の文で書いてください")
        why = at_problem(adj["at"])     # 日時の形の所は、 あり得る日時で今より先でないこと（#640）
        if why is not None:
            raise Fatal(f"adjudication.at の {why}")
    return rec


#: Repository の owner と名前の字
NAME_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")


def _back(text: str, pos: int, chars) -> int:
    """`pos` の前の、 `chars` の字の並びの始まり。"""
    while pos > 0 and text[pos - 1] in chars:
        pos -= 1
    return pos


def _pull_slugs(text: str) -> "list[tuple[str, str]]":
    """URL の `<owner>/<名前>/pull/<番号>`（host の無い形も）の `(<owner>, <名前>)`。 `/pull/` の位置ごとに、 前の 2 つの
    区切りを後ろから読む（前に境の無い正規表現は、 名前の字の長い並びで並びの長さの 2 乗に遅くなり、 前に境を置くと、
    すき間なくつないだ 2 つ目の URL〔`…/pull/7-<owner>/<名前>/pull/7`〕の Repository を見ない。 #135 の Reviewer B）。
    `/` の前後の空白（`<owner> / <名前>/pull/7`・`<owner>/<名前> /pull/7`）はとばして読む。 owner の無い `<名前>/pull/7`
    （`/pull/` のすぐ前の名前）は owner を空にする（名前だけで照らす。 #137 の Reviewer B）。"""
    out = []
    for m in re.finditer(r"/pull/[0-9]+", text, re.I):
        name_end = _back(text, m.start(), " ")
        i = _back(text, name_end, NAME_CHARS)
        k = _back(text, i, " ")
        if i == name_end:
            continue
        if k and text[k - 1] == "/":
            owner_end = _back(text, k - 1, " ")
            j = _back(text, owner_end, NAME_CHARS)
            if j < owner_end:
                out.append((text[j:owner_end], text[i:name_end]))
                continue
        if name_end == m.start():
            out.append(("", text[i:name_end]))
    return out


def _path_part(text: str, start: int, end: int) -> bool:
    """`text[start:end]` の名前が、 道の一部の形（`PATH_GOES_ON` の説明）か（#640）。"""
    if start and text[start - 1] == "-":
        return False                    # 名前の一部（`a-GDM-inspection/x`）
    m = PATH_GOES_ON.match(text, end)
    if m is None:
        return False                    # 後ろに `/` が無い・`/` の後ろが名指しの続き
    if GITHUB_REPO_AT.search(text, max(0, start - 100), start):
        return False                    # GitHub の URL の Repository の位置
    if m["next"]:
        return True                     # `/` の後ろに次の段が続く
    # `/` で終わる形は、 前の段の `/` の後ろのときだけ（`docs/.github/`。 `.github/` は名指しのまま）
    return start >= 2 and text[start - 1] == "/" and text[start - 2] in SEGMENT_CHARS


def _names_repository(text: str, name: str) -> bool:
    """文が Repository の名前 `name` を名指ししているか。 区切りは ASCII で見る（Unicode の \\w だと、 名前のすぐ後に和文が
    続くと見逃す）。 名前の前の `-` は境に数える（`a-PDM`。 #137 の Reviewer A・B）。 置き場の名前として残る前の名前の、
    置き場の道の形（`FOLDER`。 `PDM/`。 #384）と、 どの名前も道の一部の形（`_path_part`。 `.github/workflows/x.yml`・
    `docs/.github/x`。 #640）は名指しに数えない。 1 つの文の中のほかの所の名指しは、 今までどおり数える。"""
    return any(not ((name in FOLDER_NAMES and FOLDER.match(text, m.start())) or _path_part(text, m.start(), m.end()))
               for m in re.finditer(rf"(?<![\w.]){re.escape(name)}(?![\w-])", text, re.ASCII | re.I))


def named_head(ctx: Ctx, words: str, prev: "str | None" = None) -> str:
    """人の言葉が、 この Pull Request と今の head だけを名指ししていること。 名指しした head を返す。

    `prev`（merge する head が main の取り込みの merge のときの 1 つ目の親）を渡したら、 今の head の代わりに `prev` だけを
    名指しした言葉も受ける（取り込みだけの head の変化の引き継ぎ。 照らしは呼ぶ側の `inherit_check`。 #455）。 今の head と
    `prev` の両方を名指しした言葉は受けない（1 つの言葉で名指しするのは 1 つの head）。

    元の文と、 全角を NFKC で半角にそろえた文の **両方** で（それぞれ結合の字を外した文と外さない文で）、
    番号・head・Repository の名前を探して合わせる（そろえた文だけで探すと、 全角の字が隣に来て見えなくなる並びがある）。 16 進と
    Repository の名前は大文字と小文字を区別しない。"""
    if re.search(_mark_re(("Human Verification",)), _norm(words)):
        raise Stop("人の判断の言葉に、人の確認（Human Verification）の言葉があります（人の確認は、人が自分で Pull Request に書く記録で、この道具の外）")
    if re.search(_mark_re(), _norm(words)):
        raise Stop("人の判断の言葉が Pull Request のコメントの形（Human Adjudication の印）です。この道具の外なので、決まりの形で手で書く")
    # 書式の字（Cf）は外してから照らす。 結合の字（Mn・Me）は、 外した文と外さない文の両方で照らす（外すと、 上に
    # 重ねて番号や head を割る形が見える。 外さないと、 `ö` のような字が head や名前の前の境のまま残る）
    # 空白の並びは 1 つにする（前に並べた番号を、 番号の前の短い範囲だけで探せるように）
    texts = tuple(dict.fromkeys(re.sub(r"\s+", " ", _bare(words, form, strip))
                                for form in ("NFC", "NFKC") for strip in (False, True)))
    nums = set()
    for t in texts:
        for m in NUMBER_BEFORE.finditer(t):
            nums.add(int(m[1]))
            end = m.start(1)
            # 前に並べた番号（`8・7 番の PR` の 8）。 番号の前の短い範囲だけで探す（文の頭から探し直すと、 並べた番号の
            # 数と長さの積で遅くなる。 空白の並びは 1 つにしたので、 番号と区切りは 32 字に収まる。 #135 の Reviewer A・B）
            while (more := BEFORE_MORE.search(t, max(0, end - 32), end)):
                nums.add(int(more[1]))
                end = more.start(1)
        for m in NUMBER.finditer(t):
            nums.add(int(m[1]))
            pos = m.end()
            if m[0][:6].casefold() == "/pull/" and (anchor := URL_ANCHOR.match(t, pos)):
                pos = anchor.end()
            while (more := MORE_NUMBER.match(t, pos)):
                # 区切りの後ろの日付・時刻（`#7・10/28`）は番号に数えず、 飛ばして続きを見る（`#7・10/28・9` の 9 は数える）。
                # つなぐ区切りで続く番号（`#7/8/9`）は日付にしない
                end = _date_time_end(t, more.start(2)) if more["sep"] not in CHAIN_SEPS else None
                if end is None:
                    nums.add(int(more[2]))
                    end = more.end()
                pos = end
    # 照らす前に、 言葉の中に見つけた物（番号・Repository・head）を全部集める。 断るときは、 見つけた物を断りの文に添える
    # （#447。 直す所をすぐ分かるように。 言葉そのものは写さず、 顧客 Repository の名前は名前を出さない。 `_found`）。
    # 照らしの条件と順は前と同じ（集めるだけで、 通す・断るは変えない）
    owner, repo = ctx.slug.split("/", 1)
    # URL の `<owner>/<名前>/pull/<番号>` の Repository
    urls = [p for t in texts for p in _pull_slugs(t)]
    # 略した書き方（`<owner>/<名前>#7`）と、 この Pull Request の owner の下の名前（`MirumeAI/<名前>`・`MirumeAI / <名前>`・
    # `MirumeAI の <名前>`・`MirumeAI: <名前>`・`MirumeAI <名前> #7`・`MirumeAI <名前> PR 7`）
    at_owner = rf"(?<![\w.-]){re.escape(owner)}"
    named = []
    for t in texts:
        # 数字だけの owner と名前（`10/28 #7` の日付）と、 コメントの位置の付いた URL の `/pull/7#` は、 Repository と読まない
        named += [(m[1], m[2]) for m in SLUG_NUMBER.finditer(t)
                  if not re.fullmatch(r"[0-9._-]+", m[1] + m[2]) and not PULL_ANCHOR.match(t, m.start(1) - 1)]
        named += [(owner, n) for n in re.findall(at_owner + r"\s*/\s*([A-Za-z0-9_.-]+)", t, re.ASCII | re.I)]
        named += [(owner, n) for n in re.findall(
            at_owner + r"(?:\s*[:の]\s*|\s+(?=[A-Za-z0-9_.-]+\s*(?::\s*)?(?:の\s*)?" + PR_WORDS + r"))([A-Za-z0-9_.-]+)",
            t, re.ASCII | re.I) if not NOT_A_NAME.fullmatch(n)]
    # 名前を出してよい Repository の名前（この Pull Request の Repository も。 照らすのはほかの名前だけ）
    names = [n for n in sorted(KNOWN) if any(_names_repository(t, n) for t in texts)]
    heads = sorted({h for t in texts for h in HEX_TOKEN.findall(t.lower())})
    shorts = list(dict.fromkeys(s for t in texts for s in SHORT_HEX.findall(t.lower()) if re.search("[a-f]", s)))
    found = _found(nums, [*urls, *named, *(("", n) for n in names)], heads, shorts, owner)

    # URL の番号は、 URL の Repository がこの Pull Request の Repository と同じときだけ（別の Repository の判断は引かない）
    if any((f"{o}/{n}" if o else n).casefold() != (ctx.slug if o else repo).casefold() for o, n in urls):
        raise Stop("人の判断の言葉が、別の Repository を名指ししています（URL の Repository が違います）" + found)
    if any(f"{o}/{n}".rstrip(".").casefold() != ctx.slug.casefold() for o, n in named):
        raise Stop("人の判断の言葉が、別の Repository を名指ししています（`owner/名前` の Repository が違います）" + found)
    if nums != {ctx.number}:
        raise Stop("人の判断の言葉が、この Pull Request（#番号）だけを名指ししていません（番号だけの答え・別の Pull Request の判断は引かない。"
                   "Pull Request のコメントの形の人の判断は、この道具の外なので決まりの形で手で書く）" + found)
    if any(n != repo for n in names):
        raise Stop("人の判断の言葉が、別の Repository を名指ししています" + found)
    if not heads:
        raise Stop("人の判断の言葉に head（12 桁以上）がありません" + found)
    target = next((t for t in (ctx.head, prev) if t and all(t.startswith(h) for h in heads)), None)
    merge_head = f"（merge する head は `{ctx.head[:12]}`）"
    if target is None:
        if prev and all(ctx.head.startswith(h) or prev.startswith(h) for h in heads):
            raise Stop("人の判断の言葉が、merge する head と、その前の head の両方を名指ししています（1 つの言葉で名指しするのは"
                       "1 つの head）" + found + merge_head)
        raise Stop("人の判断の言葉が名指しした head が、merge する head と違います（判断の後に head が変わったら、人の判断を取り直してください）"
                   + found + merge_head)
    if any(not target.startswith(s) for s in shorts):
        raise Stop("人の判断の言葉に、merge する head の先頭と違う短い head（7〜11 桁）があります（別の head を並べた言葉は引かない）"
                   + found + merge_head)
    return max(heads, key=len)


def _repo_shown(o: str, n: str, owner: str) -> str:
    """断りの文に出す Repository（#447）。 名前を出してよい Repository（`KNOWN`）は今の綴りで出し、 ほかは
    「顧客 Repository の名前」とだけ出す（顧客 Repository として扱う物の名前を出さない）。 owner は、 この Pull Request の
    owner と同じときだけ出し、 ほかの owner は名前を出さない（顧客の名前かもしれないため）。"""
    known = next((k for k in sorted(KNOWN) if k.casefold() == n.rstrip(".").casefold()), None)
    if known is None:
        return "顧客 Repository の名前"
    if not o:
        return known
    return f"{owner}/{known}" if o.casefold() == owner.casefold() else f"別の owner の {known}"


def _found(nums: set, repos: list, heads: list, shorts: list, owner: str) -> str:
    """人の判断の言葉を断る文に添える、 言葉の中に見つけた物（#447）。 番号（`#<数>`）・Repository（`_repo_shown`）・head の頭
    （12 桁）・短い head（a〜f を含む 7〜11 桁）を並べる。 言葉そのものは写さない。 それぞれ `SHOW_MAX` 個まで。"""
    def cut(items: list) -> str:
        items = list(dict.fromkeys(items))
        if not items:
            return "なし"
        more = f" ほか {len(items) - SHOW_MAX} 個" if len(items) > SHOW_MAX else ""
        return "・".join(items[:SHOW_MAX]) + more

    shown = list(dict.fromkeys(_repo_shown(o, n, owner) for o, n in repos))
    # 名前だけの物は、 同じ名前を owner 付きで出すなら重ねない（URL の中の名前も、 名前として見つかるため）
    shown = [s for s in shown if "/" in s or " " in s or not any(x.endswith((f"/{s}", f" {s}")) for x in shown)]
    parts = [f"番号 {cut([f'#{x}' for x in sorted(nums)])}",
             f"Repository {cut(shown)}",
             f"head {cut([f'`{h[:12]}`' for h in heads])}"]
    if shorts:
        parts.append(f"短い head {cut([f'`{s}`' for s in shorts])}")
    return "。言葉の中に見つけた物（言葉そのものは写さない）: " + "、".join(parts)


def _cell(x: "dict | None") -> str:
    if x is None:
        return "—"
    return f"{x['result']}（BLOCKER {x['blocker']}・MAJOR {x['major']}・IN-PR {x['in_pr']}）"


# ---------------------------------------------------------------- 写しの同期の照らし（gate --sync）
#: 照らしの git の大域の旗。 手元の置き換えの ref（`refs/replace/`）で、 照らす中身と木をすり替えさせない
NO_REPLACE = ("--no-replace-objects",)
#: 門の記録のコメントとして数える、 コメントを書いた人の Organization との関わり（ほかの人の物は辿った跡にとどめる）
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")


def _sync_tools():
    """写しの一覧・`.ci-copy-allow` の読み方・写しの種類を、 写しの同期の道具から読む（`--sync` のときだけ）。"""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import sync_copies                                     # noqa: E402（写しの一覧は copy_sync_check から読む）
    return sync_copies


def _git_out(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    """置き換えの ref を効かせない git（出力はバイト）。"""
    try:
        return subprocess.run(["git", *NO_REPLACE, *args], cwd=cwd, capture_output=True)
    except OSError:
        raise Fatal("git を動かせません") from None


def _blob(cwd: Path, ref: str) -> "bytes | None":
    """`ref`（`<commit>:<道>` か blob）の中身のバイト。 読めなければ None。"""
    r = _git_out(cwd, "cat-file", "blob", ref)
    return r.stdout if r.returncode == 0 else None


def _has_commit(root: Path, commit: str) -> bool:
    return _git_out(root, "cat-file", "-e", f"{commit}^{{commit}}").returncode == 0


def _diff_entries(wt: Path, base: str, head: str) -> list:
    """基準から head までの差（`(道, 前の mode, 後の mode, 前の blob, 後の blob, 種類)`）。 名前の変更は足すと消すに分ける。
    設定（`diff.*`）に左右されない plumbing で読み、 submodule の差も隠さない。"""
    r = _git_out(wt, "diff-tree", "-r", "-z", "--no-renames", "--no-abbrev", "--ignore-submodules=none", base, head)
    if r.returncode != 0:
        raise Fatal("git diff-tree が失敗しました")
    items = r.stdout.split(b"\0")
    out = []
    for i in range(0, len(items) - 1, 2):
        meta = items[i].decode("ascii", "replace")
        parts = meta[1:].split(" ") if meta.startswith(":") else []
        if len(parts) != 5:
            raise Fatal("git diff-tree の出力を読めません")
        out.append((items[i + 1].decode("utf-8", "surrogateescape"), *parts))
    return out


def _origins(canon: str, rel: str, old: "str | None", prefix) -> "list | None":
    """写しの前の中身（blob の `old`）の版から正本の main までに、 正本の main でその道を変えた commit を古い順に並べる
    （`(題の Pull Request の番号か None, commit)`。 `sync_copies.Canonical.origins` と同じ辿り方）。 前の中身が正本の
    main のその道の履歴に無い（手で直した写しなど）か、 履歴を読めなければ None。 `old` が None（組の写しを足す。 前の
    中身が無い）なら、 その道を変えた正本の main の commit を全部並べる（1 つも無ければ None。 #611）。"""
    log = _git_out(CANONICAL_ROOT, "log", "--first-parent", "--format=%H%x00%s", canon, "--", rel)
    if log.returncode != 0:
        return None
    found = []
    for ln in log.stdout.decode("utf-8", "replace").splitlines():
        commit, _, subject = ln.partition("\0")
        cur = _git_out(CANONICAL_ROOT, "rev-parse", "--verify", "-q", f"{commit}:{rel}").stdout.decode().strip()
        if old is not None and cur == old:
            return list(reversed(found))
        m = prefix.search(subject)
        found.append((int(m[1]) if m else None, commit))
    return list(reversed(found)) if old is None and found else None


def _dropped_rules(before: bytes, after: bytes, rules) -> list:
    """設定（`.claude/settings.json`）の差が、 決まった許可の行（`rules`。 写しの同期の道具の `RETIRED_RULES`）を 1 行ずつ
    外しただけか（#611。 決定 27-a の (3)）。 外した行を返す。 ほかの行は 1 字でも違えば、 外した行が `"<行>",` だけの行で
    ない・決まった行でない・同じ行を 2 回外した・外した後の中身が許可の一覧から行を除いただけでなければ SyncMiss。 一覧の
    最後の要素の形（外した 1 行が `"<行>"` だけの行で、 ほかの変化はすぐ前の行の末尾の `,` を外しただけ）も受ける
    （(3) の中の形。 #617）。"""
    name = "`.claude/settings.json`"
    try:
        b_txt, a_txt = before.decode("utf-8"), after.decode("utf-8")
        b_json, a_json = json.loads(b_txt), json.loads(a_txt)
    except (UnicodeDecodeError, ValueError):
        raise SyncMiss(f"(a) {name} を JSON として読めません") from None
    bl, al = b_txt.splitlines(keepends=True), a_txt.splitlines(keepends=True)
    out = []
    # 一覧の最後の要素の形（#617）: 外した 1 行が `"<行>"` だけの行（後ろに `,` が無い）で、 ほかの変化は、 すぐ前の行の
    # 末尾の `,` を外しただけ（前と後で、 その 2 行のほかの行はバイトまで同じ）
    for k in range(1, len(bl)) if len(bl) == len(al) + 1 else ():
        tail = re.fullmatch(r"(.*),([ \t]*\r?\n)", bl[k - 1], re.S)
        rule = next((r for r in rules if re.fullmatch(r"[ \t]*" + re.escape(json.dumps(r)) + r"[ \t]*\r?\n", bl[k])), None)
        if tail and rule is not None and al[k - 1] == tail[1] + tail[2] and bl[:k - 1] == al[:k - 1] \
                and bl[k + 1:] == al[k:]:
            out = [rule]
            break
    if not out:
        dropped, j = [], 0
        for line in bl:                                    # 後の行の並びが、 前の行の並びから行を外しただけか
            if j < len(al) and al[j] == line:
                j += 1
            else:
                dropped.append(line)
        if j != len(al) or not dropped:
            raise SyncMiss(f"(a) {name} の差が、決まった許可の行を外すだけではありません（ほかの行も変わる）")
        for line in dropped:
            rule = next((r for r in rules if re.fullmatch(r"[ \t]*" + re.escape(json.dumps(r)) + r",[ \t]*\r?\n", line)),
                        None)
            if rule is None or rule in out:
                raise SyncMiss(f"(a) {name} から外した行が、やめた写しを確認なしに流す決まった許可の行ではありません")
            out.append(rule)
    want = json.loads(json.dumps(b_json))
    perms = want.get("permissions") if isinstance(want, dict) else None
    if not isinstance(perms, dict) or not isinstance(perms.get("allow"), list):
        raise SyncMiss(f"(a) {name} に許可の一覧がありません")
    perms["allow"] = [r for r in perms["allow"] if r not in out]
    if a_json != want:
        raise SyncMiss(f"(a) {name} の差が、許可の一覧から決まった行を除いただけの中身ではありません")
    return out


def _pr_trace(ctx: Ctx, number: int, commit: str, cache: dict) -> str:
    """(d) 正本の Pull Request が、 正本の main のこの commit で merge された物であること（gh は `pr view` で読むだけ）。
    外れたら SyncMiss。 merge した head を名指しした門の記録のコメントは、 辿った跡として記録の文にする（省く条件では
    ない。 書いた人が owner・member・collaborator のときだけ「門の記録あり」と書く）。"""
    name = f"`{CANONICAL}#{number}`"
    if number not in cache:
        r = _run(["gh", "pr", "view", str(number), "-R", CANONICAL, "--json",
                  "state,mergeCommit,headRefOid,comments"], ctx.wt)
        try:
            info = json.loads(r.stdout) if r.returncode == 0 else None
        except ValueError:
            info = None
        if not isinstance(info, dict):
            raise Stop(f"gh で正本の Pull Request {name} を読めません（流し直してください。読めないままなら、人の判断を"
                       "省かず、今の門〔`gate --record`〕へ戻してください）")
        cache[number] = info
    info = cache[number]
    if info.get("state") != "MERGED" or (info.get("mergeCommit") or {}).get("oid") != commit:
        raise SyncMiss(f"(d) 正本の commit `{commit[:12]}` の題の Pull Request {name} が、その commit で merge された"
                       "Pull Request ではなく、写しの中身の出どころを辿れません")
    head = str(info.get("headRefOid") or "")
    comments = info.get("comments") if isinstance(info.get("comments"), list) else []
    gates = [c for c in comments if isinstance(c, dict) and FULL.match(head)
             and str(c.get("body") or "").startswith(GATE_HEADING) and f"`{head}`" in str(c.get("body"))]
    if any(c.get("authorAssociation") in TRUSTED for c in gates):
        return f"{name}（merge 済み。門の記録あり）"
    if gates:
        return (f"{name}（merge 済み。門の記録の形のコメントは、owner・member・collaborator でない人の物だけで、"
                "辿った跡にとどめる）")
    return f"{name}（merge 済み。merge した head を名指しした門の記録のコメントは見つからない）"


def check_sync(ctx: Ctx, main: str, st: dict) -> dict:
    """写しの同期の Pull Request の照らし（(a)〜(d)）。 1 つでも外れたら SyncMiss で止める。 写しの中身は `st["ref"]`（ほかの
    Repository では固定の印の commit。 #605）と比べ、 照らしの道具は今の正本の main（`st["main"]`）と同じことを照らす。"""
    S = _sync_tools()
    canon, name = st["ref"], _canon_name(st)
    for want in dict.fromkeys((st["main"], canon)):
        if not _has_commit(CANONICAL_ROOT, want):
            _run(["git", *FETCH_MAIN], CANONICAL_ROOT)
            if not _has_commit(CANONICAL_ROOT, want):
                raise Stop("今の正本（MirumeAI/.github の main か、その固定の印）の commit が、この道具の置き場の clone に"
                           "ありません（clone を最新にして流し直してください。照らせないまま人の判断を省きません）")
    for rel in SYNC_TOOLS:
        if (HERE / Path(rel).name).read_bytes() != _blob(CANONICAL_ROOT, f"{st['main']}:{rel}"):
            raise Stop(f"照らしの道具（`{rel}`）が正本の main と違います（正本の clone を最新にして、その clone の道具で"
                       "流し直してください。照らせないまま人の判断を省きません）")
    if _git_out(ctx.wt, "merge-base", "--is-ancestor", main, ctx.head).returncode != 0:
        raise SyncMiss("(a) head が基準の main を含みません（置き換えの ref を効かせずに読んだ履歴）")

    entries = _diff_entries(ctx.wt, main, ctx.head)
    # (a) 差は、 写しの中身の置き換えだけ（前に受けた回帰テストの件数の行は受けない。 #406）。 ほかに受けるのは、 決まった
    # 3 つの形だけ（2026-12-23 の利用者の決定 27-a。 #611）: 写しの組の後ろの物を足す（前の物が head にある）・やめた写しを
    # 消す・設定から、 やめた写しを確認なしに流す決まった許可の行だけを外す
    pairs = dict((back, front) for front, back in S.PAIRS)
    retired, settings = set(S.RETIRED), S.SETTINGS
    if not entries:
        raise SyncMiss("(a) 基準の main との差がありません")
    others = [e[0] for e in entries if e[0] not in S.SHARED and e[0] not in retired and e[0] != settings]
    if others:
        # 顧客 Repository の道は、 名前を含みうるので数だけを出す
        shown = "" if ctx.masked else "（" + "・".join(f"`{p}`" for p in others) + "）"
        raise SyncMiss(f"(a) 写しのほかの差が {len(others)} 個あります{shown}")
    for path, src, dst, _, _, status in entries:
        if path in pairs and status == "A":
            if dst not in REGULAR:
                raise SyncMiss(f"(a) 組の写し `{path}` を足す差が、普通のファイルを足す差ではありません")
            front = _git_out(ctx.wt, "ls-tree", ctx.head, "--", pairs[path]).stdout.decode("utf-8", "replace").split()[:1]
            if front != [] and front[0] in REGULAR:
                continue
            raise SyncMiss(f"(a) 組の写し `{path}` を足すのに、組の前の物 `{pairs[path]}` が head に普通のファイルでありません")
        if path in retired:
            if status != "D" or src not in REGULAR:
                raise SyncMiss(f"(a) やめた写し `{path}` の差が、普通のファイルを消す差ではありません")
            continue
        if status != "M" or src != dst or dst not in REGULAR:
            raise SyncMiss(f"(a) `{path}` の差が、普通のファイルの中身の置き換えではありません（足す・消す・種類や mode を変える）")
    allow = S.allowed(_blob(ctx.wt, f"{ctx.head}:{S.ALLOW_FILE}"))
    copies, traces, cache, added, removed, rules = [], {}, {}, [], [], []
    for path, _, _, old, new, status in entries:
        if path in retired:
            # (2) やめた写しを消す（意図して残す写しは消さない）
            if path in allow:
                raise SyncMiss(f"(c) やめた写しの道 `{path}` が、この Repository の `{S.ALLOW_FILE}` にあります")
            gone = _blob(ctx.wt, old)
            if gone is None:
                raise Fatal("git で差の中身を読めません")
            removed.append((path, hashlib.sha256(gone).hexdigest()))
            continue
        if path == settings:
            # (3) 設定から、 やめた写し（`.ci-copy-allow` に無い物）を確認なしに流す決まった許可の行だけを外す
            before, after = _blob(ctx.wt, old), _blob(ctx.wt, new)
            if before is None or after is None:
                raise Fatal("git で差の中身を読めません")
            known = [r for rel in S.RETIRED if rel not in allow for r in S.RETIRED_RULES.get(rel, ())]
            rules += _dropped_rules(before, after, known)
            continue
        before, after = (None if status == "A" else _blob(ctx.wt, old)), _blob(ctx.wt, new)
        if (before is None and status != "A") or after is None:
            raise Fatal("git で差の中身を読めません")
        # (b) 正本の今の main（ほかの Repository は今の固定の印の commit。 #605）とバイトまで同じ
        want = _blob(CANONICAL_ROOT, f"{canon}:{path}")
        if want is None:
            raise SyncMiss(f"(b) 写し `{path}` が、{name}（`{canon[:12]}`）にありません")
        if after != want:
            raise SyncMiss(f"(b) 写し `{path}` の中身が、{name}（`{canon[:12]}`）とバイトまで同じではありません")
        if status == "A":
            # (1) 組の写しを足す: 道・mode も正本（の固定の印の commit）と同じ
            mode = _git_out(CANONICAL_ROOT, "ls-tree", canon, "--", path).stdout.decode("utf-8", "replace").split()[:1]
            dst = next(e[2] for e in entries if e[0] == path)
            if mode != [dst]:
                raise SyncMiss(f"(b) 足した組の写し `{path}` の mode が、{name}（`{canon[:12]}`）と同じではありません")
        # (c) 意図して違える写しではない
        if path in allow:
            raise SyncMiss(f"(c) 写しの道 `{path}` が、この Repository の `{S.ALLOW_FILE}` にあります"
                           "（意図して違える写しは、同期で変えない）")
        # (d) 出どころ: 前の写しの中身が正本の main のこの道の版で、 その後にこの道を変えた正本の commit が、 どれも
        # merge された正本の Pull Request の物（置き換えて捨てる中身と、 写す中身の門を辿れる）
        found = _origins(canon, path, None if status == "A" else old, S.PR_SUFFIX)
        if found is None and status == "A":
            raise SyncMiss(f"(d) 足した組の写し `{path}` の出どころを、{name} までのこの道の履歴から辿れません")
        if found is None:
            raise SyncMiss(f"(d) 写し `{path}` の前の中身が、{name} までのこの道の履歴に無く、出どころを辿れません"
                           "（手で直した写しなど。置き換えて捨てる中身は、正本の門で判断されていない）")
        for number, commit in found:
            if number is None:
                raise SyncMiss(f"(d) 写し `{path}` の中身を変えた正本の commit `{commit[:12]}` の題に Pull Request の番号が無く、"
                               "出どころを辿れません")
        traces[path] = [_pr_trace(ctx, number, commit, cache) for number, commit in found]
        kind = next((k for k, start in S.KINDS if path.startswith(start)), "共通のファイル")
        copies.append((path, old, kind, "" if before is None else hashlib.sha256(before).hexdigest(),
                       hashlib.sha256(after).hexdigest()))
        if status == "A":
            added.append((path, pairs[path]))
    return {"copies": copies, "traces": traces,
            "guards": [c for c in copies if c[2] in GUARD_KINDS],
            "added": added, "removed": removed, "rules": rules}


def sync_record(ctx: Ctx, m: "re.Match", skipped: int, reason: "str | None", st: dict, s: dict, mut: str) -> str:
    """照らしが通った写しの同期の Pull Request の門の記録（mut は変異の確かめの行。 `mutation_line`）。"""
    held = "・".join(f"`{p}`" for p, *_ in s["copies"])
    canon, name = st["ref"], _canon_name(st)
    where = (f"`{CANONICAL}` の固定の印の commit `{canon}`（今の main `{st['main'][:12]}` の `{CP.PIN_REL}`。#605）"
             if st["pinned"] else f"`{CANONICAL}` の main `{canon}`")
    out = [SYNC_GATE_TITLE, "",
           f"- merge する head: `{ctx.head}`（基準 origin/main `{m['base']}` を含む）",
           f"- Required Verification: {m.group(0)}", mut, *canonical_line(ctx.canon_adv),
           *([f"- 飛ばした試験 {skipped} 件の理由（Agent が確かめた）: {reason}"] if skipped else []), "",
           "### 写しの同期の照らし（道具が確かめた）", "",
           f"- 正本: {where}（"
           + ("検査の記録の行の正本から進んだ。進みの照らしは上の行" if ctx.canon_adv else "検査の記録の行の正本と同じ")
           + "。merge の命令でも確かめ直す）",
           (f"- (a) 差は、写し（`copy_sync_check.SHARED`）の中身の置き換えだけ: 写し {held}"
            if not (s.get("added") or s.get("removed") or s.get("rules")) else
            f"- (a) 差は、写し（`copy_sync_check.SHARED`）の中身の置き換えと、下の決まった形だけ: 写し {held or 'なし'}"),
           f"- (b) 変えた写しの中身は、{name} とバイトまで同じ",
           "- (c) 変えた写しの道は、この Repository の `.ci-copy-allow` に無い",
           f"- (d) 中身は{name} にある（(b) で、その commit の中身と同じことを確かめた）。前の写しの中身は"
           f"{name} までのこの道の版で、その後にこの道を変えた正本の commit は、どれも merge された正本の Pull Request の物",
           f"- 写しの中身を変えた正本の Pull Request（前の写しの版から{name} まで。古い順。gh で読むだけで辿った。"
           "門の記録のコメントは辿った跡で、省く条件には入れない）:"]
    out += [f"  - `{path}`: {'・'.join(s['traces'][path]) or 'なし'}" for path, *_ in s["copies"]]
    if s.get("added") or s.get("removed") or s.get("rules"):
        out += ["- 写しの中身の置き換えでない、決まった形の差（2026-12-23 の利用者の決定 27-a。"
                "`MirumeAI/.github#611` のコメント。どれも道具が照らした）:"]
        out += [f"  - 組の写しを足す: `{path}`（組の前の物 `{front}` が head にある。道・mode・中身は{name} と"
                "バイトまで同じ。出どころは上の並び）" for path, front in s.get("added", [])]
        out += [f"  - やめた写し（`copy_sync_check.RETIRED`）を消す: `{path}`（消した中身の sha256 `{digest}`。"
                "`.ci-copy-allow` に無い）" for path, digest in s.get("removed", [])]
        out += [f"  - 設定（`.claude/settings.json`）から、やめた写しを確認なしに流す決まった許可の行だけを外す: `{rule}`"
                "（ほかの行はバイトまで同じ）" for rule in s.get("rules", [])]
    out += ["", "### Reviewer と人の判断", "",
            f"{SYNC_SKIP}。development-docs#966 の利用者の決定 5 により、正本とバイトまで同じ写しは、正本の門で判断が"
            "済んだものとして扱う（development-docs#972）。"]
    if s["guards"]:
        out += ["", "### ガードの写し", "",
                "**ガードの写しを含む。** 決定 5 により、ほかの写しと同じく Reviewer A・B と人の判断を省く。写した中身の hash"
                f"（sha256。前の写し → {name} `{canon[:12]}` と同じ中身。記録と同期の後の確かめのため）:",
                *(f"- `{path}`: {f'`{before}`' if before else '無い（組の写しを足す）'} → `{after}`"
                  for path, _, _, before, after in s["guards"]),
                "",
                "merge の後にすること: clone を `git pull --ff-only` で新しくしてから、手元の（有効な）ガードの hash が正本と"
                "同じことと回帰テストを確かめる（development-docs の `01_getting_started/claude_code_admin.md` の"
                "「ガードを変える」。個人設定のガードは development-docs の clone のファイルを指すので、development-docs の"
                "同期の Pull Request の merge の後に新しくなる）。"]
    out += ["", "道具が確かめた条件（head の一致・検査の記録・main の進み・正本の進み・Pull Request のコメントに Reviewer の"
            "最後の報告の形が無いこと・写しの同期の照らし〔(a)〜(d)〕）は満たす。" + NOT_SEEN]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- 引き継ぎと正本の進み（#455）
def _shown(paths, masked: bool) -> str:
    """道の並び（門の記録と止める文に出す形）。 顧客 Repository の道は、 名前を含みうるので出さない。"""
    if masked or not paths:
        return ""
    paths = sorted(paths)
    more = f"・ほか {len(paths) - SHOW_MAX} 個" if len(paths) > SHOW_MAX else ""
    return "（" + "・".join(f"`{p}`" for p in paths[:SHOW_MAX]) + more + "）"


def _fold(path: str) -> str:
    """名前を比べる形（NFC にそろえてから、 大文字と小文字をそろえる。 #460 の Reviewer B の B-3）。"""
    return unicodedata.normalize("NFC", path).casefold()


def _under(path: str, prefixes, names) -> bool:
    """道が、 どれかの dir の下（道のどの段からでも）か、 その dir の名前そのもの（そこに置く symlink や submodule。 道の
    後ろに `/` を足してから当てる。 #460 の Reviewer B の B-6）か、 どれかの名前（glob の形も）のファイル（NFC にそろえ、
    大文字と小文字を区別しない）。"""
    p = "/" + _fold(path)
    base = p.rsplit("/", 1)[-1]
    return any(f"/{_fold(d)}" in p + "/" for d in prefixes) or any(fnmatch.fnmatchcase(base, _fold(n)) for n in names)


def guard_boundary(path: str) -> bool:
    """守りの境のファイルか（`GUARD_DIRS`・`GUARD_NAMES`）。"""
    return _under(path, GUARD_DIRS, GUARD_NAMES)


def standing_held(wt: Path, slug: str, base: str, head: str) -> list:
    """利用者の既定の承認（`STANDING`）を断る、 Pull Request の正味の差（`base` から `head`。 取り込みだけの head の変化の
    照らしと同じ `_diff_entries` で、 名前の変更は前と後の両方の道）の守りの網のファイル（`STANDING_DIRS`・
    `STANDING_NAMES` と、 Pull Request の Repository の `STANDING_RULES`）。 1 つでもあれば、 今どおり Pull Request と head を
    名指しした人の言葉が要る（決定 64-1-a。 #661）。"""
    names = STANDING_NAMES + next((v for k, v in STANDING_RULES.items() if k.casefold() == slug.casefold()), ())
    return sorted({e[0] for e in _diff_entries(wt, base, head) if _under(e[0], STANDING_DIRS, names)})


def standing_line() -> str:
    """門の記録の、 既定の承認で merge する行（#661）。"""
    return (f"既定の承認（利用者の言葉のまま）: 「{STANDING['words']}」（{STANDING['at']}）。決まり {STANDING['rule']}・決定の記録 "
            f"{STANDING_RECORD}。道具が固定して持つ既定の承認と同じで、Pull Request の正味の差（基準の main から head）に、"
            "既定の承認を断る守りの網のファイル（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）は無い。"
            "Pull Request と head を名指しした人の判断の代わりに、**この既定の承認で merge する**。merge したことは区切りの"
            "報告で知らせ、人は後から戻す Pull Request をいつでも頼める。既定の承認の外の物（据え付けた機体・本番・データを"
            "動かす・消す操作とタグ）は道具が見ない条件で、当たるときはこの形を使わない。")


def _tree_entry(root: Path, commit: str, path: str) -> "tuple[str, str] | None":
    """`commit` の木の `path` の (mode, object)。 無い・読めなければ None（置き換えの ref を効かせない）。"""
    r = _git_out(root, "ls-tree", "-z", "--full-tree", commit, "--", path)
    if r.returncode != 0:
        return None
    for item in filter(None, r.stdout.split(b"\0")):
        meta, _, name = item.partition(b"\t")
        parts = meta.decode("ascii", "replace").split()
        if len(parts) == 3 and name.decode("utf-8", "surrogateescape") == path:
            return parts[0], parts[2]
    return None


def _canonical_copies_readable(st: dict) -> bool:
    """今の正本の main と、 写しと比べる commit（ほかの Repository は固定の印の commit。 #605）が道具の置き場の clone にあり
    （無ければ origin の main を fetch する）、 写しの照らしの道具（`SYNC_TOOLS`）が今の正本の main と同じか。 照らせなければ偽
    （写しの部分として外さない）。"""
    for want in dict.fromkeys((st["main"], st["ref"])):
        if not _has_commit(CANONICAL_ROOT, want):
            _run(["git", *FETCH_MAIN], CANONICAL_ROOT)
            if not _has_commit(CANONICAL_ROOT, want):
                return False
    return all((HERE / Path(rel).name).read_bytes() == _blob(CANONICAL_ROOT, f"{st['main']}:{rel}") for rel in SYNC_TOOLS)


def pin_bump_check(ctx: Ctx, main: str, entries: list) -> "dict | None":
    """`MirumeAI/.github` の Pull Request の正味の差が固定の印のファイルの中身の置き換えだけなら、 印を上げる Pull Request
    として照らす（#605。 21-2-a）。 新しい固定が、 前の固定（基準の main の印）の子孫で、 基準の main の祖先で、 固定を知る
    commit でなければ止める。 返すのは、 上げる範囲（前の固定から新しい固定まで）の守りの境のファイルと、 範囲の commit の
    数（印のファイルだけの Pull Request でなければ None）。"""
    if ctx.slug != CANONICAL or len(entries) != 1:
        return None
    path, src, dst, old_blob, new_blob, status = entries[0]
    if path != CP.PIN_REL:
        return None
    if status != "M" or src != dst or dst not in REGULAR:
        raise Stop(f"固定の印（`{CP.PIN_REL}`）の差が、普通のファイルの中身の置き換えではありません（足す・消す・mode を変える）")
    try:
        old, new = CP.parse(_blob(ctx.wt, old_blob)), CP.parse(_blob(ctx.wt, new_blob))
    except CP.PinError as e:
        raise Stop(f"固定の印を上げる Pull Request の印の形が違います（{e}）") from None
    if old == new:
        raise Stop("固定の印を上げる Pull Request の印が、前の固定と同じです")
    for c in (old, new):
        if not _has_commit(ctx.wt, c):
            raise Stop(f"固定の印の commit `{c[:12]}` が作業ツリーの clone にありません（origin の main を fetch してください）")
    if not _ancestor(ctx.wt, old, new):
        raise Stop(f"新しい固定 `{new[:12]}` が、前の固定 `{old[:12]}` の子孫ではありません（印を戻す・枝を替える Pull Request は"
                   "この形で通しません）")
    if not _ancestor(ctx.wt, new, main):
        raise Stop(f"新しい固定 `{new[:12]}` が、基準の main の祖先ではありません")
    if _blob(ctx.wt, f"{new}:{CP.AWARE_REL}") is None:
        raise Stop(f"新しい固定 `{new[:12]}` は、固定を知らない commit です（`{CP.AWARE_REL}` が無い）")
    changed = sorted({e[0] for e in _diff_entries(ctx.wt, old, new)})     # 名前の変更は前と後の両方の道（--no-renames）
    count = _git_out(ctx.wt, "rev-list", "--count", "--first-parent", f"{old}..{new}").stdout.decode().strip()
    return {"old": old, "new": new, "guards": range_guards(changed), "files": len(changed),
            "commits": int(count or 0)}


def range_guards(changed: list) -> list:
    """上げる範囲の差の守りの境のファイル（#605。 21-2-a）。 範囲の中の印のファイルの変化（前に印を上げた Pull Request）は
    数えない（それ自身の門を通っていて、 固定の版の検査は固定の commit の木の印を読まない。 `CANON_NOT_READ`）。"""
    return [p for p in changed if guard_boundary(p) and p != CP.PIN_REL]


def pin_bump_line(pb: dict) -> list:
    """門の記録の、 固定の印を上げる Pull Request の行。"""
    return [f"- 固定の印を上げる Pull Request（#605。development-docs#1253 の決定 21-2-a。道具が照らした）: `{CP.PIN_REL}` を "
            f"`{pb['old'][:12]}` から `{pb['new'][:12]}` へ（新しい固定は前の固定の子孫・基準の main の祖先・固定を知る commit）。"
            f"上げる範囲の main の commit {pb['commits']} 個・変わったファイル {pb['files']} 個のうち、守りの境のファイル "
            f"{len(pb['guards'])} 個{_shown(pb['guards'], False)}。守りの境の照らしは、印のファイルの代わりに上げる範囲の差に当てた"]


def pr_guards(ctx: Ctx, main: str, st: dict, asked: bool) -> "tuple[list, list]":
    """Pull Request の正味の差（基準の main から merge する head。 main は head の祖先）の、 守りの境のファイル
    （`guard_boundary`。 名前の変更は消すと足すに分けて前と後の両方の道）。 返すのは (人の判断が要る物, 写しの部分として
    外した物)（#593 の M-1。 前は守りの境の照らしを main の取り込みの引き継ぎにしか使わず、 作成者が当たらないと読めば
    守りの境の Pull Request も人の判断なしに門を通った）。

    写しの同期の決まり（development-docs の `02_github_workflow/pull_request_review.md` の同期の行の、 照らしが外れて今の門へ
    戻したとき）のとおり、 Reviewer を立てたとき（`asked`）だけ、 正本の写し（`copy_sync_check.SHARED`）を足すか置き換えて、
    今の正本の main の同じ道と mode・中身まで同じで、 この Repository の `.ci-copy-allow` に無い物を、 写しの部分として外す
    （写す中身を入れた正本の Pull Request の門の記録と、 Reviewer がこの 3 つを確かめたことは、 道具が見ない条件）。 正本
    （`MirumeAI/.github`）の Pull Request・照らしの道具が正本の main と違う・今の正本の main を読めないときは外さない。
    Reviewer を立てないときは、 写しの部分も中身で「人の判断が要る変更」の表に当てはめるので外さない。 `gate --sync` は
    この照らしを使わない（照らしが通れば、 正本の門で判断が済んだ物として人の判断を省く。 決まりの同期の行）。"""
    whole = _diff_entries(ctx.wt, main, ctx.head)
    # 固定の印を上げる Pull Request は、 印のファイルの代わりに上げる範囲の差を照らす（#605。 21-2-a）
    ctx.pin_bump = pin_bump_check(ctx, main, whole)
    if ctx.pin_bump is not None:
        return list(ctx.pin_bump["guards"]), []
    entries = [e for e in whole if guard_boundary(e[0])]
    if not entries:
        return [], []
    copies = set()
    canon = st["ref"]
    if asked and ctx.slug != CANONICAL and _canonical_copies_readable(st):
        S = _sync_tools()
        allow = S.allowed(_blob(ctx.wt, f"{ctx.head}:{S.ALLOW_FILE}"))
        for path, _, dst, _, new, status in entries:
            if status in ("A", "M") and dst in REGULAR and path in S.SHARED and path not in allow \
                    and _tree_entry(CANONICAL_ROOT, canon, path) == (dst, new):
                copies.add(path)
    paths = sorted({e[0] for e in entries})
    return [p for p in paths if p not in copies], sorted(copies)


def _parents(wt: Path, commit: str) -> list:
    r = _git_out(wt, "rev-list", "--parents", "-n", "1", commit)
    if r.returncode != 0:
        raise Fatal("git rev-list が失敗しました")
    return r.stdout.decode("ascii", "replace").split()[1:]


def _ancestor(wt: Path, a: str, b: str) -> bool:
    return _git_out(wt, "merge-base", "--is-ancestor", a, b).returncode == 0


def _main_commits(wt: Path, base: str, side: str) -> list:
    """分かれ目 `base` から main 側の親 `side` までの commit（`(commit, 親の並び, 題)`。 古い順）。"""
    r = _git_out(wt, "log", "--no-show-signature", "--reverse", "--format=%H%x00%P%x00%s", f"{base}..{side}")
    if r.returncode != 0:
        raise Fatal("git log が失敗しました")
    out = []
    for ln in r.stdout.decode("utf-8", "surrogateescape").splitlines():
        parts = ln.split("\0", 2)
        if len(parts) != 3 or not FULL.match(parts[0]):
            raise Fatal("git log の出力を読めません")
        out.append((parts[0], parts[1].split(), parts[2]))
    return out


def _guard_imports(ctx: Ctx, base: str, side: str, miss) -> list:
    """(4b)〜(4d) 取り込んだ main の差に守りの境のファイルがあるとき（#496。 development-docs#1074 の利用者の決定 1-B）、
    分かれ目から main 側の親までの commit がどれも親 1 つで、 そのうち守りの境のファイルを変えた物が、 どれも門を通った
    この Repository の Pull Request の Squash and merge の commit であること（題の終わりの番号の Pull Request が merge 済みで、
    merge commit がその commit で、 merge した head を名指しした門の記録のコメント〔owner・member・collaborator が書いた、
    隠されていない物〕がある）。 gh は `pr view` で読むだけ。 外れたら・照らせなければ `miss`（引き継がない）。 返すのは
    `(番号, commit, 写しの同期か)` の並び（古い順）。"""
    commits = _main_commits(ctx.wt, base, side)
    odd = [c for c, parents, _ in commits if len(parents) != 1]
    if odd:
        miss(f"取り込んだ main の commit に、親が 1 つでない commit（merge commit か根の commit）`{odd[0][:12]}` があり、"
             "Squash and merge だけの取り込みと辿れません")
    found, cache = [], {}
    for commit, parents, subject in commits:
        if not any(guard_boundary(e[0]) for e in _diff_entries(ctx.wt, parents[0], commit)):
            continue
        at = f"守りの境のファイルを変えた main の commit `{commit[:12]}`"
        m = SQUASH_SUFFIX.search(subject)
        if not m:
            miss(f"{at} の題に Pull Request の番号が無く、門を通ったかを辿れません（merge commit でない直 push など）")
        number = int(m[1])
        if number not in cache:
            r = _run(["gh", "pr", "view", str(number), "-R", ctx.slug, "--json",
                      "state,mergeCommit,headRefOid,comments"], ctx.wt)
            try:
                info = json.loads(r.stdout) if r.returncode == 0 else None
            except ValueError:
                info = None
            if not isinstance(info, dict):
                miss(f"{at} の題の Pull Request #{number} を GitHub で読めず、門を通ったかを照らせません")
            cache[number] = info
        info = cache[number]
        if info.get("state") != "MERGED" or (info.get("mergeCommit") or {}).get("oid") != commit:
            miss(f"{at} の題の Pull Request #{number} が、その commit で merge された Pull Request ではありません"
                 "（直 push か、題の番号が違う）")
        head = str(info.get("headRefOid") or "")
        comments = info.get("comments") if isinstance(info.get("comments"), list) else []
        gates = [c for c in comments if isinstance(c, dict) and str(c.get("body") or "").startswith(GATE_HEADING)]
        trusted = [c for c in gates if c.get("authorAssociation") in TRUSTED and not c.get("isMinimized")]
        named = [c for c in trusted if GATE_HEAD.findall(str(c.get("body"))) == [head]]     # 行は 40 桁だけを取る
        if not gates:
            miss(f"{at} の題の Pull Request #{number} に、門の記録のコメントがありません")
        if not trusted:
            miss(f"{at} の題の Pull Request #{number} の門の記録のコメントは、owner・member・collaborator が書いた物でないか、"
                 "隠された物だけです")
        if not named:
            miss(f"{at} の題の Pull Request #{number} の門の記録の merge する head が、GitHub のその Pull Request の merge した "
                 "head と同じではないか、形が違います")
        found.append((number, commit, any(str(c.get("body")).startswith(SYNC_GATE_TITLE) for c in named)))
    return found


def inherit_check(ctx: Ctx, prev: str, why_needed: str, asked: bool = True) -> dict:
    """取り込みだけの head の変化の照らし（#455。 development-docs#1053 の利用者の決定 a）。 前に確かめた head `prev`
    から merge する head までが、 main を取り込んだだけで、 次の (1)〜(4) をすべて満たすこと（(5) 新しい head の Required
    Verification の PASS は、 門の記録の行の照らしで済む）。 1 つでも外れたら Stop（引き継がず、 今の門のまま）。

      (1) 足された commit が main の取り込みの merge 1 つだけ: merge する head の親が 2 つで、 1 つ目（Pull Request 側）が
          `prev`、 2 つ目が main の commit（今の origin/main の祖先）で `prev` を含まない。 分かれ目は 1 つ
      (2) `git show --cc` が空（解いた衝突が 0）。 加えて、 取り込みで足された差（`prev` から head）が、 取り込んだ main の
          差（分かれ目から 2 つ目の親）と、 道・mode・中身まで同じ（片方の親の中身を選んで main の変更を捨てた取り込みも、
          `--cc` には出ないので、 ここで外す）
      (3) 取り込んだ main の差のファイルが、 Pull Request の差のファイル（分かれ目から `prev` と、 2 つ目の親から head）と
          交わらない（NFC にそろえ、 大文字と小文字を区別しない）
      (4) 取り込んだ main の差に、 守りの境のファイル（`GUARD_DIRS`・`GUARD_NAMES`）が無い。 あるときは、 次をすべて満たす
          ときだけ引き継ぐ（#496。 development-docs#1074 の利用者の決定 1-B）: (4a) Pull Request の正味の差（分かれ目から
          `prev` と、 2 つ目の親から head）が、 道・mode・中身まで同じ・(4b)〜(4d) 取り込んだ main の commit がどれも親 1 つで、
          守りの境のファイルを変えた物が、 どれも門を通った Pull Request の Squash and merge の commit（`_guard_imports`）

    `asked` が偽（Reviewer を立てていない記録。 #477）なら、 引き継ぐのは人の判断だけで、 止める文も人の判断の取り直しだけを
    頼む（照らす (1)〜(4) は同じ）。
    """
    def miss(why: str) -> "NoReturn":
        if asked:
            what, redo = ("結果と人の判断", "Reviewer に merge する head を確かめ直してもらい、人の判断が要るなら、merge する "
                          "head を名指しした判断を取り直してください")
        else:
            what, redo = "人の判断", "merge する head を名指しした人の判断を取り直してください。Reviewer は立てていない"
        raise Stop(f"{why_needed}。取り込みだけの head の変化の照らしが通りません（#455）: {why}。前の head `{prev[:12]}` の"
                   f"{what}は引き継がず、今の門のままです（{redo}）")

    h = ctx.head
    parents = _parents(ctx.wt, h)
    if len(parents) != 2:
        miss("(1) merge する head が、親が 2 つの merge commit ではありません")
    if parents[0] != prev:
        miss("(1) merge commit の 1 つ目の親（Pull Request 側）が、前に確かめた head ではありません")
    side = parents[1]
    if not _ancestor(ctx.wt, side, "refs/remotes/origin/main") or _ancestor(ctx.wt, prev, side):
        miss("(1) merge commit の 2 つ目の親が、前に確かめた head を含まない main の commit ではありません")
    r = _git_out(ctx.wt, "merge-base", "--all", prev, side)
    bases = r.stdout.decode("ascii", "replace").split() if r.returncode == 0 else []
    if len(bases) != 1:
        miss("(1) 前に確かめた head と取り込んだ main の分かれ目が 1 つではありません")
    base = bases[0]
    cc = _git_out(ctx.wt, "show", "--cc", "--format=", "--no-color", "--no-ext-diff", "--no-textconv",
                  "--no-show-signature", "--ignore-submodules=none", h)
    if cc.returncode != 0:
        raise Fatal("git show --cc が失敗しました")
    if cc.stdout.strip():
        miss("(2) `git show --cc` が空ではありません（解いた衝突か、取り込みのほかの直しがあります）")
    taken = _diff_entries(ctx.wt, base, side)
    main_files = {e[0] for e in taken}
    pr_before, pr_after = _diff_entries(ctx.wt, base, prev), _diff_entries(ctx.wt, side, h)
    pr_files = {e[0] for e in pr_before} | {e[0] for e in pr_after}
    folded = {_fold(p) for p in pr_files}
    both = [p for p in main_files if _fold(p) in folded]
    if both:
        miss(f"(3) 取り込んだ main の差のファイルが、Pull Request の差のファイルと {len(both)} 個交わります"
             + _shown(both, ctx.masked))
    guards = sorted(p for p in main_files if guard_boundary(p))
    said = f"(4) 取り込んだ main の差に、守りの境のファイルが {len(guards)} 個あります" + _shown(guards, ctx.masked)
    if guards and pr_before != pr_after:
        miss(f"{said}。そのときに引き継ぐには、Pull Request の正味の差（分かれ目から前に確かめた head までと、main 側の親から "
             "merge する head まで）が、道・mode・中身まで同じことが要りますが、違います（#496）")
    if _diff_entries(ctx.wt, prev, h) != taken:
        miss("(2) 取り込みで足された差が、取り込んだ main の差と同じではありません（取り込みのほかの直しがあります）")
    merged = _guard_imports(ctx, base, side, lambda why: miss(
        f"{said}。そのときに引き継ぐには、守りの境のファイルを変えた main の commit が、どれも門を通った Pull Request の "
        f"Squash and merge の commit であることが要りますが、{why}（#496）")) if guards else []
    return {"prev": prev, "side": side, "base": base, "main_files": len(main_files), "pr_files": len(pr_files),
            "guards": guards, "merged": merged}


def guard_line(chk: dict, masked: bool) -> str:
    """門の記録の、 取り込みだけの head の変化の引き継ぎの (4) の行。 守りの境のファイルを取り込んで引き継いだときは、 そのことと
    取り込んだ Pull Request の番号を書く（#496）。"""
    if not chk["guards"]:
        return "- (4) 取り込んだ main の差に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）は無い"
    prs = "・".join(f"#{n}（{'写しの同期。' if sync else ''}commit `{c[:12]}`）" for n, c, sync in chk["merged"])
    return (f"- (4) **守りの境のファイルを取り込んで引き継いだ**（#496。development-docs#1074 の利用者の決定 1-B）: 取り込んだ main "
            f"の差に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が {len(chk['guards'])} 個ある"
            f"{_shown(chk['guards'], masked)}。Pull Request の正味の差（分かれ目から前に確かめた head までと、main 側の親から merge "
            "する head まで）は、道・mode・中身まで同じ。取り込んだ main の commit はどれも親が 1 つで、守りの境のファイルを変えた"
            "物は、どれも門の記録（owner・member・collaborator が書いた物）の merge する head が GitHub の merge した head と同じ "
            f"Pull Request の Squash and merge の commit（GitHub を読むだけで辿った）。取り込んだ Pull Request: {prs}")


def check_gate_tool(canon: str, why: str) -> None:
    """動いている門の記録の道具が、 今の正本の main（`canon`）の `GATE_TOOL` と同じこと。 違えば Stop（検査の流し直しは
    要らない。 clone を最新にして、 その clone の門の道具で流し直す）。 正本は、 この道具の置き場の clone から読む（今の
    正本の main の commit が無ければ、 origin の main を fetch する）。"""
    if not _has_commit(CANONICAL_ROOT, canon):
        _run(["git", *FETCH_MAIN], CANONICAL_ROOT)
    if (HERE / Path(GATE_TOOL).name).read_bytes() != _blob(CANONICAL_ROOT, f"{canon}:{GATE_TOOL}"):
        raise Stop(f"{why}。そのときは、門の記録の道具（`{GATE_TOOL}`）が今の正本（{CANONICAL} の main）と同じことを求めますが、"
                   "違うか、照らせません（#455）。正本の clone を最新にして、その clone の門の道具で流し直してください"
                   "（Required Verification の流し直しは要りません）")


def _tree_texts(root: Path, commit: str, top: str) -> str:
    """`commit` の `top` の下のファイルの中身をつないだ文（読めない物は飛ばす。 言葉を探すだけ）。"""
    r = _git_out(root, "ls-tree", "-r", "-z", "--name-only", commit, "--", top)
    if r.returncode != 0:
        raise Fatal("git ls-tree が失敗しました")
    out = []
    for rel in filter(None, r.stdout.split(b"\0")):
        data = _blob(root, f"{commit}:{rel.decode('utf-8', 'surrogateescape')}")
        if data is not None:
            out.append(data.decode("utf-8", "replace"))
    return "\n".join(out)


def _skipped(path: str, entry: str) -> bool:
    """`CANON_NOT_READ` の項目に当たるか（`/` で終わる項目はその下の物、 ほかは同じ道だけ）。"""
    return path == entry or (entry.endswith("/") and path.startswith(entry))


def canonical_advance(ctx: Ctx, short: str, canon: str, main: "str | None" = None) -> dict:
    """検査の後に正本の main が進んだとき（#455）、 進みで変わったファイルが、 どれも正本の検査が読まない物
    （`CANON_NOT_READ`）であること。 そのときだけ、 検査の道具（`RV_TOOL`）と正本の検査のファイルの中身が記録した時と同じと
    して、 検査を流し直さない。 外れたら Stop（今のまま、 同じ head で流し直す）。 正本は、 この道具の置き場の clone から読む
    （今の正本の main の commit が無ければ、 origin の main を fetch する）。"""
    pinned = main is not None              # ほかの Repository の記録（固定の印の commit と比べる。 #605）
    if main is None:
        main = canon
    if pinned:
        redo = (f"正本の固定の印（{CANONICAL} の main の `{CP.PIN_REL}`）が検査の後に上がりました（正本の clone を最新にし、"
                "同じ head で検査を流し直してください。head が変わらなければ、Reviewer の確かめ直しは要りません。#605）")
    else:
        redo = (f"正本（{CANONICAL} の main）が検査の後に進みました（正本の clone を最新にし、同じ head で検査を流し直してください。"
                "head が変わらなければ、Reviewer の確かめ直しは要りません。development-docs#762）")

    def miss(why: str) -> "NoReturn":
        raise Stop(f"{redo}。正本の進みの照らし（#455）: {why}")

    root = CANONICAL_ROOT
    if not _has_commit(root, canon):
        _run(["git", *FETCH_MAIN], root)
        if not _has_commit(root, canon):
            miss(("今の固定の印の commit" if pinned else "今の正本の main の commit") + " が、この道具の置き場の clone にありません")
    r = _git_out(root, "rev-parse", "--verify", "-q", f"{short}^{{commit}}")
    old = r.stdout.decode("ascii", "replace").strip() if r.returncode == 0 else ""
    if not FULL.match(old):
        miss("検査の記録の行の正本の commit を、この道具の置き場の clone で 1 つに決められません")
    if not _ancestor(root, old, canon):
        miss("検査の記録の行の正本の commit が、" + ("今の固定の印の commit" if pinned else "今の正本の main")
             + " の祖先ではありません")
    changed = [e[0] for e in _diff_entries(root, old, canon)]
    # workflow に書かれた言葉の物は、 検査が読む物に戻す（Pull Request の head の `.github/` の下と、 head が使う正本の
    # 再利用 workflow の前と後。 正本の自分の workflow は、 正本の Pull Request の検査だけが流すので見ない）
    mine = _tree_texts(ctx.wt, ctx.head, ".github")
    used = sorted(set(REUSABLE.findall(mine)))
    theirs = [_blob(root, f"{c}:.github/workflows/{n}") or b"" for c in (old, canon) for n in used]
    words = "\n".join([mine, *(t.decode("utf-8", "replace") for t in theirs)]).casefold()
    skip = {p: w for p, w in CANON_NOT_READ.items() if w.casefold() not in words}
    read = [p for p in changed if not any(_skipped(p, s) for s in skip)]
    if read:
        miss(f"正本の検査が読むファイルが {len(read)} 個変わりました" + _shown(read, False))
    if _blob(root, f"{old}:{RV_TOOL}") != _blob(root, f"{canon}:{RV_TOOL}"):
        miss(f"検査の道具（`{RV_TOOL}`）の中身が変わりました")     # 上で外れるが、 名指しの照らしとして残す
    check_gate_tool(main, ("検査の後に正本の固定の印が上がり" if pinned else "検査の後に正本の main が進み")
                    + "、変わったのが正本の検査が読まない物だけなので、流し直さずに通そうとしました")
    return {"old": old, "canon": canon, "changed": changed, "pinned": pinned}


def canonical_line(adv: "dict | None") -> list:
    """正本の進みの照らしが通ったときの、 門の記録の行。"""
    if adv is None:
        return []
    what = (f"正本の固定の印（`{CANONICAL}` の main の `{CP.PIN_REL}`。#605）が `{adv['old'][:12]}` から `{adv['canon'][:12]}` へ"
            "上がった。前と今の固定の差で" if adv.get("pinned") else
            f"正本（`{CANONICAL}` の main）が `{adv['old'][:12]}` から `{adv['canon'][:12]}` へ進んだ。進みで")
    return [f"- 正本の進み（#455）: 検査の後に{what}"
            f"変わったファイル {len(adv['changed'])} 個{_shown(adv['changed'], False)}は、どれも正本の検査が"
            f"読まない物（`gate_record.CANON_NOT_READ`）で、検査の道具（`{RV_TOOL}`）と正本の検査のファイルの中身は記録した時と"
            f"同じ（道具が照らした。門の記録の道具〔`{GATE_TOOL}`〕も今の正本の main の物と同じ）。検査は流し直さない。merge の命令は、"
            + ("今の正本の main の固定の印を確かめ直す" if adv.get("pinned") else "今の正本の main を確かめ直す")]


def reviewer_reports(ctx: Ctx) -> int:
    """Pull Request のコメントのうち、 Reviewer の最後の報告の 4 行（`REPORT_LINES`）をそろえて持つ物の数（#593 の M-3）。
    書いた人と、 隠されたかは問わない（報告は Agent が人のアカウントで投稿する。 頼みを取り下げても・古い報告を隠しても、
    出た結果は門に残る。 development-docs#1067）。 コメントを読めなければ止める（照らせないまま通さない）。"""
    comments = ctx.pr.get("comments")
    if not isinstance(comments, list):
        raise Fatal("gh で Pull Request のコメントを読めません")
    found = 0
    for c in comments:
        body = unicodedata.normalize("NFKC", str(c.get("body") or "")) if isinstance(c, dict) else ""
        if all(p.search(body) for p in REPORT_LINES):
            found += 1
    return found


def cmd_gate(a) -> "tuple[Ctx, str, str]":
    ctx = Ctx(a.worktree, a.pr, "state,headRefOid,baseRefName,isDraft,comments", a.out)
    ctx.notes = []
    ctx.need_open()
    if ctx.pr.get("baseRefName") != "main":
        raise Stop("base が main でない Pull Request（LEGACY の長期 Branch など）は、この道具の外です（決まりの形で手で書く）")
    check_record(ctx, m := read_record(a.rv_log))
    if a.sync:
        rec = None
        reason = _one_line(a.skipped_reason, "--skipped-reason") if a.skipped_reason is not None else None
        where = "--skipped-reason"
    else:
        if a.skipped_reason is not None:
            raise Fatal("--skipped-reason は --sync のときだけ使えます（--record では JSON の skipped_reason に書く）")
        rec = load_record(a.record, ctx.wt)
        reason = rec.get("skipped_reason")
        where = "--record の skipped_reason"
    sk = SKIPPED.search(m.group(0))
    if sk is None:
        raise Stop("記録の行に飛ばした試験の件数がありません（正本の検査の道具の記録の行を渡してください）")
    skipped = int(sk[1])
    if skipped and reason is None:
        raise Stop(f"検査で飛ばした試験が {skipped} 件あります。理由を確かめて、{where} に書いてください"
                   "（正本は「0 でなければ理由を確かめる」）")
    if not skipped and reason is not None:
        raise Fatal("飛ばした試験が 0 件なのに、skipped_reason があります")

    # main が検査の基準から進んでいないか（進んでいたら、 取り込み・流し直し・確かめ直し）
    if _run(["git", *FETCH_MAIN], ctx.wt).returncode != 0:
        raise Fatal("origin の main を fetch できません")
    main = _git(ctx.wt, "rev-parse", "origin/main")
    # Reviewer を立てたか（#477。 人が頼んだか・頼みを取り下げたかに関わらず。 --sync は前のまま）
    asked = rec is None or rec["reviews"] == REQUESTED
    if not main.startswith(m["base"]):
        raise Stop("main が検査の基準から進みました（main を取り込み、検査を流し直し"
                   + ("、Reviewer に確かめ直してもらってください）" if asked else "てください）"))
    if _run(["git", "merge-base", "--is-ancestor", main, ctx.head], ctx.wt).returncode != 0:
        raise Stop("head が main を含みません")
    # 正本が検査の後に進んでいないか（進んでいたら、 正本の clone を最新にして流し直す。 #311）
    # 進んでいても、 進みで変わったファイルがどれも正本の検査が読まない物なら、 流し直さない（#455）
    # 変異を絞った記録は、 Pull Request の差に選べない変更が無いときだけ受ける（#514）
    mut = mutation_line(ctx, m, main)
    # ほかの Repository は、 記録の正本の commit を今の正本の main の固定の印と比べる（印を変えずに main が進んでも、
    # 流し直さない。 印を上げた後は、 前と今の固定の差に進みの照らし。 #605）
    st = canonical_state(ctx)
    canon = st["main"]
    ctx.canon_adv = None if st["ref"].startswith(m["canon"]) else \
        canonical_advance(ctx, m["canon"], st["ref"], canon if st["pinned"] else None)
    check_human_verification(ctx, a.rv_log, m)
    # Pull Request のコメントに Reviewer の最後の報告の形があれば、 Reviewer を立てた Pull Request として扱い、 立てていない
    # 記録と写しの同期の形を断る（#593 の M-3。 development-docs#1067 の「Reviewer を立てた Pull Request の扱い」）
    reports = reviewer_reports(ctx)
    if reports and a.sync:
        raise SyncMiss(f"Pull Request のコメントに、Reviewer の最後の報告の形（{REPORT_FORM}）が {reports} 個あります。"
                       "Reviewer を立てた写しの同期の Pull Request は、この形に当たらず、`--record` で立てた Reviewer の結果を"
                       "照らします（development-docs#1067。#593）")
    if reports and not asked:
        raise Stop(f"Pull Request のコメントに、Reviewer の最後の報告の形（{REPORT_FORM}）が {reports} 個あるのに、記録が "
                   f"reviews: \"{NOT_REQUESTED}\" です。Reviewer を立てて結果が出た Pull Request は、人が頼んだか・頼みを"
                   f"取り下げたかに関わらず立てた Pull Request として扱います。reviews を \"{REQUESTED}\" にし、立てた Reviewer の"
                   "結果を rounds に書いてください（development-docs#1067。#593）。コメントがこの Pull Request の Reviewer の報告"
                   "でないとき（ほかの Pull Request の報告の誤った投稿など）は、進めずに人に知らせてください")
    if a.sync:
        s = check_sync(ctx, main, st)
        if s["guards"]:
            ctx.notes.append("知らせ: ガードの写しを含みます。merge の後に、手元のガードの hash が正本と同じことと回帰テストを"
                             "確かめてください（門の記録の「ガードの写し」）")
        return ctx, sync_record(ctx, m, skipped, reason, st, s, mut), merge_command(ctx, main, st)

    # Reviewer ごとの最後の結果が、 merge する head を見て 0・0・0 であること（Reviewer を立てたときだけ。 立てていない
    # 記録は rounds が無く、 照らす結果も無い。 #477）。 最後の結果は、 回の並びでなく見た head で決める（#593 の M-2。 前は
    # 並びの最後の回で決め、 merge する head の FAIL の後に前の head の PASS を並べると通った）: merge する head を見た回が
    # 1 つでもあれば、 その回（2 つ以上なら並びの後の物）。 merge する head が main の取り込みの merge なら、 1 つ目の親
    # （取り込む前の head）を見た回は、 merge する head を見た回が無いときだけ、 取り込みだけの head の変化の照らしが
    # 通ったときに引き継ぐ。 それを名指しした人の判断も同じ（#455）
    ps = _parents(ctx.wt, ctx.head)
    prev = ps[0] if len(ps) == 2 else None
    inherited = []
    for role in (rec["reviewers"] if asked else ()):         # 立てた役だけ（#544）
        letter = ROLES[role][0]
        mine = [r for r in rec["rounds"] if role in r]
        if not mine:
            raise Stop(f"Reviewer {letter} の結果がありません")
        here = [r[role] for r in mine if r["head"] == ctx.head]
        there = [r[role] for r in mine if prev is not None and r["head"] == prev]
        if here:
            x = here[-1]
        elif there:
            x = there[-1]
            inherited.append(f"Reviewer {letter} の結果")
        else:
            raise Stop(f"Reviewer {letter} の最後の結果が、merge する head を見ていません（確かめ直してもらってください。"
                       "取り込みだけの head の変化で引き継げるのは、merge する head〔main の取り込みの merge〕の 1 つ目の"
                       "親を見た結果だけ。#455）")
        if any(x[k] for k in COUNTS):
            raise Stop(f"Reviewer {letter} の BLOCKER・MAJOR・IN-PR が 0 ではありません（直して確かめ直してもらってください）")
    follow = rec.get("follow_up", {})
    if follow.get("in_pr"):
        raise Stop("In-PR の直しが残っています")
    hr = rec["human_required"]
    rd = hr["readings"]
    if asked:
        seen = {"作成者": rd.get("author", hr["applies"]),            # author が無い前の形は applies
                **{role.upper(): rd[role] for role in ("a", "b") if role in rd}}   # 立てた役だけ（#544）
    else:
        seen = {"作成者": rd["author"]}         # Reviewer を立てていないので、 作成者の読みだけ（#477）
    split = len(set(seen.values())) > 1
    guessed = "" if "author" in rd else \
        "（作成者の読みは渡されず、人の判断に回すかを作成者の読みとして書いた。readings.author で渡す）"
    if any(seen.values()) and not hr["applies"]:
        raise Stop("人の判断が要る変更かの読みに「当たる」があります（" + ("・".join(seen) + " のどれか" if asked else "作成者")
                   + "が当たると読んだら、applies を true にして、人の判断に回してください）")
    # Pull Request の正味の差に守りの境のファイルがあれば、 読みに関わらず人の判断に回す（#593 の M-1。 決まりの
    # 「人の判断が要る変更」の守りの境の行。 一覧は表の行より広く取る）
    guards, copies = pr_guards(ctx, main, st, asked)
    if guards and not hr["applies"]:
        raise Stop(f"Pull Request の差（基準の main から head）に、守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）が "
                   f"{len(guards)} 個あります{_shown(guards, ctx.masked)}。守りの境の変更は、作成者"
                   + ("と Reviewer の" if asked else "の") + "読みだけで人の判断を省けません（道具は、一覧に当たるファイルを"
                   "「人の判断が要る変更」の守りの境に当たる物として扱う。#593）。applies を true にし、merge する head を"
                   "名指しした人の判断を取ってください（守りの網のファイル〔`STANDING_DIRS`・`STANDING_NAMES`・"
                   "`STANDING_RULES`〕が無ければ、利用者の既定の承認〔standing〕でもよい。#661）")
    # 利用者の既定の承認（#661。 決定 64-1-a）: Pull Request の正味の差に守りの網のファイルがあれば断り、 名指しの人の言葉を
    # 求める。 Reviewer の結果・In-PR・読み・守りの境の照らし（上）は、 既定の承認でも今どおり
    standing = hr["applies"] and "standing" in hr
    if standing:
        held = standing_held(ctx.wt, ctx.slug, main, ctx.head)
        if held:
            raise Stop(f"Pull Request の正味の差（基準の main から head）に、既定の承認を断る守りの網のファイル"
                       f"（`gate_record.STANDING_DIRS`・`STANDING_NAMES`・`STANDING_RULES`）が {len(held)} 個あります"
                       f"{_shown(held, ctx.masked)}。守りの網そのものを変える Pull Request は、利用者の既定の承認で merge "
                       "できません（決定 64-1-a。#661）。standing を使わず、この Pull Request と merge する head を名指しした"
                       "人の判断（adjudication）を取ってください")
        # 固定を変えた（戻した・狭めた）後の古い clone の道具で、 前の固定を受けない
        check_gate_tool(canon, "既定の承認（standing）を引きます（#661）")
    named = named_head(ctx, hr["adjudication"]["words"], prev) if hr["applies"] and not standing else ""
    if named and not ctx.head.startswith(named):
        inherited.append("人の判断")
    chk = None
    if inherited:
        why = "・".join(inherited) + "が、merge する head の前の head の物です"
        chk = inherit_check(ctx, prev, why, asked)
        check_gate_tool(canon, why + "（取り込みだけの head の変化の引き継ぎ）")

    out = ["## Merge の門の記録（AUTO MERGE Gate）", "",
           f"- merge する head: `{ctx.head}`（基準 origin/main `{m['base']}` を含む）",
           f"- Required Verification: {m.group(0)}", mut, *canonical_line(ctx.canon_adv),
           *(pin_bump_line(ctx.pin_bump) if ctx.pin_bump else []),
           *([f"- 飛ばした試験 {skipped} 件の理由（Agent が確かめた）: {reason}"] if skipped else []), "",
           "### Reviewer", ""]
    if asked:
        out += ["| 回 | 見た head | Reviewer A（Correctness） | Reviewer B（Security / Safety） |", "|---|---|---|---|"]
        out += [f"| {r['name']} | {r['head'][:12]} | {_cell(r.get('a'))} | {_cell(r.get('b'))} |" for r in rec["rounds"]]
        if rec["reviewers"] != ["a", "b"]:
            only = "・".join(f"Reviewer {ROLES[r][0]}" for r in rec["reviewers"])
            out += ["", f"立てた Reviewer は {only} だけ（記録の reviewers。立てていない Reviewer の欄は空。#544）"]
    else:
        out += [NO_REVIEW]
    if rec.get("summary", "").strip():
        out += ["", rec["summary"].strip()]
    if chk:
        out += ["", "### 取り込みだけの head の変化の引き継ぎ（#455。道具が照らした）", "",
                f"- 前に確かめた head: `{chk['prev']}` → merge する head: `{ctx.head}`（main の取り込みの merge。"
                f"main 側の親 `{chk['side'][:12]}`）",
                f"- 引き継いだもの: {'・'.join(inherited)}（前に確かめた head の物）",
                "- (1) 足された commit は main の取り込みの merge 1 つだけで、Pull Request 側の親は前に確かめた head",
                "- (2) `git show --cc` は空（解いた衝突は 0）。取り込みで足された差は、取り込んだ main の差と同じ",
                f"- (3) 取り込んだ main の差のファイル（{chk['main_files']} 個）は、Pull Request の差のファイル"
                f"（{chk['pr_files']} 個）と交わらない",
                guard_line(chk, ctx.masked),
                "- (5) merge する head で Required Verification が PASS（上の記録の行）",
                f"- 門の記録の道具（`{GATE_TOOL}`）は、今の正本の main の物と同じ"]
    out += ["", "### follow-up", ""]
    out += [f"- {label}: {'・'.join(follow.get(k, [])) or 'なし'}" for k, label in FOLLOW]
    out += ["", "### 人の判断が要る変更か", ""]
    if hr["applies"]:
        if not asked:
            head_line = (f"当たる（作成者の読み。Reviewer は立てていない）。{hr['reason']}" if rd["author"] else
                         f"当たるものとして扱う（作成者は当たらないと読んだが、人の判断に回した。Reviewer は立てていない）。"
                         f"{hr['reason']}")
        elif split:
            yn = {True: "当たる", False: "当たらない"}
            said = "・".join(f"{k} {yn[v]}" for k, v in seen.items())
            head_line = f"当たるものとして扱う（読みが分かれた: {said}。分かれたので人の判断に回した）。{hr['reason']}"
        elif not any(seen.values()):
            head_line = f"当たるものとして扱う（{'・'.join(seen)} とも当たらないと読んだが、人の判断に回した）。{hr['reason']}"
        else:
            head_line = f"当たる（{'・'.join(seen)} の読みが同じ）。{hr['reason']}"
        if standing:
            out += [head_line + guessed, "", standing_line()]
        else:
            adj = hr["adjudication"]
            if ctx.head.startswith(named):
                same = "は、merge する head と同じ（判断の後に head は変わっていない）。"
            else:
                same = (f"のうち、head は前に確かめた head で、merge する head `{ctx.head}` は、それに main を取り込んだだけ"
                        "（上の取り込みだけの head の変化の照らしをすべて満たす）。人の判断を引き継ぐ。")
            out += [head_line + guessed, "",
                    f"人の判断（人の言葉のまま）: 「{adj['words'].strip()}」（{adj['at'].strip()}）。"
                    f"言葉が名指しした Pull Request #{ctx.number} と head `{named}` {same}"]
    elif asked:
        out += [f"当たらない（{'・'.join(seen)} の読みが同じ）。{hr['reason']}" + guessed]
    else:
        out += [f"当たらない（作成者の読み。Reviewer は立てていない）。{hr['reason']}"]
    if guards:
        out += ["", f"守りの境のファイル（道具の照らし。#593）: Pull Request の差（基準の main から head）に {len(guards)} 個"
                f"{_shown(guards, ctx.masked)}。道具は「人の判断が要る変更」の守りの境に当たる物として扱い、人の判断を求めた。"]
    if copies:
        out += ["", f"守りの境のファイルの写し（道具の照らし。#593）: {len(copies)} 個{_shown(copies, ctx.masked)}は、正本の写し"
                f"（`copy_sync_check.SHARED`）で、今の{_canon_name(st)} `{st['ref'][:12]}` の同じ道と mode・中身まで同じで、この Repository の "
                "`.ci-copy-allow` に無く、Reviewer を立てたので、写しの部分として「人の判断が要る変更」の表から外した"
                "（development-docs の `02_github_workflow/pull_request_review.md` の同期の行。写す中身を入れた正本の Pull Request の"
                "門の記録と、Reviewer がこの 3 つを確かめたことは、道具が見ない条件）。"]
    out += ["", "道具が確かめた条件（head の一致・検査の記録・main の進み・正本の進み・"
            + ("Reviewer A・B の最後の結果・In-PR の残り・人の判断が要る変更の読み" if asked else
               "Pull Request のコメントに Reviewer の最後の報告の形が無いこと・In-PR の残り・人の判断が要る変更の読み〔作成者の読み〕")
            + "・守りの境のファイル" + ("・取り込みだけの head の変化の引き継ぎ" if chk else "")
            + ("・既定の承認〔固定と同じ・守りの網のファイルが無い・門の記録の道具が今の正本と同じ〕" if standing else "")
            + "）は満たす。" + NOT_SEEN]
    return ctx, "\n".join(out) + "\n", merge_command(ctx, main, st)


def merge_command(ctx: Ctx, main: str, st: dict) -> str:
    """head を固定した merge の命令（main と正本の main が門の記録の後に進んでいたら、 merge まで進まない形）。

    作業ツリーに `cd` せず、 git を流さない（#515）。 Pull Request の Repository の main と正本の main は `gh api` で
    GitHub から読み、 `gh pr ready`・`gh pr merge` は `-R` で Pull Request の Repository を名指しする。 写しの同期の
    道具が状態の置き場に作る Core の作業ツリー（共通ルールの clone の隣の外）でも、 ガード（#471。 そこでの Core の
    fetch を止める）と食い違わず、 どの場所からでもそのまま流せる。 ほかの Repository の Pull Request は、 正本の main の
    先頭の代わりに、 正本の main の固定の印のファイルの blob が門の時と同じことを照らす（印を変えずに main が進んでも
    merge できる。 #605）。 名前を伏せる Repository の命令は、 名前を含まない形（`masked_merge_command`。 #690）。"""
    repo = shlex.quote(ctx.slug)
    ready = f"gh pr ready {ctx.number} -R {repo} && " if ctx.pr.get("isDraft") else ""
    canon = (f"[ \"$(gh {' '.join(map(shlex.quote, PIN_SHA))})\" = \"{st['blob']}\" ]" if st["pinned"] else
             f"[ \"$(gh {' '.join(map(shlex.quote, CANONICAL_MAIN))})\" = \"{st['main']}\" ]")
    if ctx.masked:
        return masked_merge_command(ctx, main, canon)
    return (f"[ \"$(gh {' '.join(map(shlex.quote, repo_main(ctx.slug)))})\" = \"{main}\" ]"
            f" && {canon}"
            f" && {ready}gh pr merge {ctx.number} -R {repo} --squash --match-head-commit {ctx.head}")


# ---------------------------------------------------------------- 名前を伏せる Repository の命令（#690）
#: 名前を伏せる Repository の命令が、 Pull Request の Repository の GitHub の main を読む gh の引数。 owner と repo は、 gh が
#: 流す場所（作業ツリー）の remote から埋める（命令に Repository の名前を書かない）
HERE_MAIN = ("api", "repos/{owner}/{repo}/commits/main", "--jq", ".sha")
#: 名前を伏せる Repository の gh の書き込みの出力を捨てる形（`gh pr comment` の URL・`gh pr merge` の標準エラーは
#: Repository の名前を含む）
QUIET = "> /dev/null 2>&1"


def _shows_name(path: str, slug: str) -> bool:
    """道に、 名前を伏せる Repository の名前か、 その名前の語（英数字の続き。 `customer` は除く）が入るか（大文字と小文字・
    全角と半角を区別しない）。 入る道は画面に出さない（#690）。"""
    name = slug.split("/", 1)[1].casefold()
    text = unicodedata.normalize("NFKC", path).casefold()
    return name in text or any(w in text for w in re.split(r"[^0-9a-z]+", name) if w and w != "customer")


def _here(ctx: Ctx) -> str:
    """名前を伏せる Repository の命令の頭（作業ツリーへの `cd`。 #690）。 作業ツリーの道に Repository の名前かその語が入る
    ときは、 道を画面に出さないので頭を付けない（作業ツリーに cd してから流す。 `where_to_run`）。"""
    return "" if _shows_name(str(ctx.wt), ctx.slug) else f"cd {shlex.quote(str(ctx.wt))} && "


def where_to_run(ctx: Ctx) -> str:
    """名前を伏せる Repository の命令を流す所の説明（#690）。"""
    if _here(ctx):
        return "作業ツリーに cd して流す"
    return ("作業ツリーの道に Repository の名前かその語が入るので、道を出しません。道具に渡した作業ツリー（第 1 引数）に cd "
            "してから流す〔`cd <作業ツリー> && ` を前に付けて 1 つの命令にする〕")


def masked_merge_command(ctx: Ctx, main: str, canon: str) -> str:
    """名前を伏せる Repository の head を固定した merge の命令（#690）。 Repository の名前を書かず、 画面に出せる。

    作業ツリーに `cd` し（`_here`）、 `-R` を書かない。 Pull Request の Repository の GitHub の main は、 gh が作業ツリーの
    remote から owner と repo を埋める `gh api`（`HERE_MAIN`。 読めないときの標準エラーも捨てる）で照らし、 正本の固定の印の
    照らし（`canon`）は名前を伏せない Repository と同じ。 `gh pr ready`・`gh pr merge` の出力は捨てる（`QUIET`）。 違う
    Repository の中で流しても、 その main が門の時の main と違うので merge まで進まず、 進んでも head の固定で GitHub が断る。
    git を流さないので、 ガード（#471）とも食い違わない。"""
    ready = f"gh pr ready {ctx.number} {QUIET} && " if ctx.pr.get("isDraft") else ""
    return (f"{_here(ctx)}[ \"$(gh {' '.join(map(shlex.quote, HERE_MAIN))} 2>/dev/null)\" = \"{main}\" ]"
            f" && {canon}"
            f" && {ready}gh pr merge {ctx.number} --squash --match-head-commit {ctx.head} {QUIET}")


def post_command(ctx: Ctx, head: str, path: str) -> str:
    """名前を伏せる Repository の Pull Request に、 道具が書いた文（`--out` のファイル）を投稿する命令（#690）。 作業ツリーに
    `cd` し（`_here`）、 `-R` を書かず、 Pull Request の head が `head` と同じときだけ投稿して（違う Repository の中で流しても、
    ほかの Pull Request に投稿しない）、 出力を捨てる。 ファイルは絶対の道で書く（`cd` の後も同じファイル）。"""
    view = ("pr", "view", str(ctx.number), "--json", "headRefOid", "--jq", ".headRefOid")
    return (f"{_here(ctx)}[ \"$(gh {' '.join(view)} 2>/dev/null)\" = \"{head}\" ]"
            f" && gh pr comment {ctx.number} --body-file {shlex.quote(os.path.abspath(path))} {QUIET}")


# ---------------------------------------------------------------- merged・body
def cmd_merged(a) -> "tuple[Ctx, str]":
    if not FULL.match(a.head):
        raise Fatal("--head は固定した head の 40 桁で書いてください")
    ctx = Ctx(a.worktree, a.pr, "state,headRefOid,mergeCommit", a.out)
    if ctx.pr.get("state") != "MERGED":
        raise Stop("Pull Request はまだ merge されていません")
    if ctx.pr.get("headRefOid") != a.head:
        raise Stop("merge された head が、固定した head と違います")
    oid = (ctx.pr.get("mergeCommit") or {}).get("oid") or ""
    if not FULL.match(oid):
        raise Fatal("merge commit を読めません")
    note = _one_line(a.note, "--note") if a.note is not None else ""
    return ctx, f"merge しました（Squash、merge commit `{oid}`、固定した head `{a.head}`）。{note}\n"


def cmd_body(a) -> "tuple[Ctx, str]":
    ctx = Ctx(a.worktree, a.pr, "state,headRefOid,baseRefName,body", a.out)
    ctx.need_open()
    check_record(ctx, m := read_record(a.rv_log))
    parts = str(ctx.pr.get("body") or "").splitlines(keepends=True)
    idx = [i for i, ln in enumerate(parts) if ln.strip().startswith(RECORD_PASS)]
    if len(idx) != 1:
        raise Stop(f"本文の記録の行が {len(idx)} 個です（1 つのときだけ差し替えます。無いときは手で足す）")
    old = parts[idx[0]]
    parts[idx[0]] = m.group(0) + old[len(old.rstrip("\r\n")):]
    return ctx, "".join(parts)


# ---------------------------------------------------------------- 固定の印を上げる（#605）
CANON_REPO = re.compile(r"github\.com[:/]" + re.escape(CANONICAL) + r"(?:\.git)?/?$")


def cmd_pin_bump(a) -> "tuple[None, str]":
    """固定の印を上げる Pull Request の印のファイルと本文の節を作る（#605。 development-docs#1253 の決定 21-2-a・21-3-a）。
    `.github` の作業ツリー（main でない Branch）の印のファイルを書き換えるだけで、 commit・push・GitHub への書き込みはしない。"""
    wt = Path(_git(Path(a.worktree), "rev-parse", "--show-toplevel"))
    if not CANON_REPO.search(_git(wt, "remote", "get-url", "origin")):
        raise Fatal(f"{CANONICAL} の作業ツリーを渡してください")
    if _git(wt, "rev-parse", "--abbrev-ref", "HEAD") in ("main", "HEAD"):
        raise Fatal("main か Branch の無い作業ツリーでは書きません（Issue の作業 Branch の作業ツリーを渡してください）")
    if _run(["git", *FETCH_MAIN], wt).returncode != 0:
        raise Fatal("origin の main を fetch できません")
    main = _git(wt, "rev-parse", "origin/main")
    try:
        old = CP.parse(_blob(wt, f"{main}:{CP.PIN_REL}"))
    except CP.PinError as e:
        raise Stop(f"origin の main の固定の印を読めません（{e}）") from None
    r = _git_out(wt, "rev-parse", "--verify", "-q", f"{a.to or main}^{{commit}}")
    new = r.stdout.decode("ascii", "replace").strip() if r.returncode == 0 else ""
    if not FULL.match(new):
        raise Fatal("--to の commit を 1 つに決められません")
    if new == old:
        raise Stop(f"固定の印は、もう `{new[:12]}` です（上げる物がありません）")
    if not _ancestor(wt, old, new):
        raise Stop(f"新しい固定 `{new[:12]}` が、今の固定 `{old[:12]}` の子孫ではありません")
    if not _ancestor(wt, new, main):
        raise Stop(f"新しい固定 `{new[:12]}` が、origin の main の祖先ではありません")
    if _blob(wt, f"{new}:{CP.AWARE_REL}") is None:
        raise Stop(f"新しい固定 `{new[:12]}` は、固定を知らない commit です（`{CP.AWARE_REL}` が無い）")
    log = _git_out(wt, "log", "--first-parent", "--reverse", "--format=%H%x00%s", f"{old}..{new}")
    if log.returncode != 0:
        raise Fatal("git log が失敗しました")
    prs, bare = [], 0
    for ln in log.stdout.decode("utf-8", "replace").splitlines():
        commit, _, subject = ln.partition("\0")
        mm = SQUASH_SUFFIX.search(subject)
        if mm:
            prs.append(f"#{mm.group(1)} {_one_line(subject[:mm.start()].strip(), 'commit の題', mention_ok=True)}")
        else:
            bare += 1
    changed = sorted({e[0] for e in _diff_entries(wt, old, new)})
    read = [p for p in changed if not any(_skipped(p, s) for s in CANON_NOT_READ)]
    guards = range_guards(changed)
    target = wt / CP.PIN_REL
    if target.is_symlink() or not target.is_file():
        raise Fatal(f"作業ツリーの `{CP.PIN_REL}` が普通のファイルではありません")
    target.write_bytes(CP.render(new))
    out = [f"### 固定の印を上げる（`{CP.PIN_REL}`。#605）", "",
           f"- 前の固定: `{old}` → 新しい固定: `{new}`（新しい固定は前の固定の子孫・origin の main `{main[:12]}` の祖先・固定を"
           "知る commit。道具が照らした）",
           f"- 上げる範囲の main の commit: {len(prs) + bare} 個（first-parent）。入った Pull Request（古い順）:"]
    out += [f"  - {x}" for x in prs] or ["  - なし"]
    if bare:
        out += [f"  - 題に Pull Request の番号が無い commit: {bare} 個（直 push などで門を辿れない。人に知らせる）"]
    out += [f"- 変わったファイル: {len(changed)} 個。正本の検査が読む物（`gate_record.CANON_NOT_READ` の外）: {len(read)} 個"
            f"{_shown(read, False)}。"
            + ("上げた後、ほかの Repository の門の前の記録は、同じ head で検査の流し直しが要る（門の記録の道具が止める）"
               if read else "どれも読まない物なので、ほかの Repository の門の前の記録は流し直さずに通る（門の記録の道具が、"
               "Pull Request ごとの workflow の言葉も見て照らす）"),
            f"- 守りの境のファイル（`gate_record.GUARD_DIRS`・`GUARD_NAMES`）: {len(guards)} 個{_shown(guards, False)}。"
            + ("**人の判断が要る変更に当たる**（上げる範囲に守りの境のファイルがある。development-docs#1253 の決定 21-2-a）"
               if guards else "人の判断が要る変更に当たらない（上げる範囲に守りの境のファイルが無い。21-2-a）"),
            "- 門の記録の道具（`gate`）が、印のファイルだけの差を印を上げる Pull Request として照らし直す"]
    return None, "\n".join(out) + "\n"


# ---------------------------------------------------------------- 決定の記録（#565）
#: 日時の形（日本時間）。 形のほかに、 あり得る日時で今より先でないことを `at_problem` で照らす（#640）
DECISION_AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} JST(?: ごろ)?")
#: 選びの番号の形の並び（英数字を `-` でつないだ 1 つの並び）
DECISION_TOKEN = re.compile(r"(?<![0-9A-Za-z-])[0-9A-Za-z]+(?:-[0-9A-Za-z]+)*(?![0-9A-Za-z])", re.ASCII)
#: IP の形（4 つの数）
DECISION_IP = re.compile(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])", re.ASCII)
#: 通す IP の番地の頭（現場の値の検査 `customer_data_check.py` と同じ: 文書用の番地と、 手元・すべての口・同報の番地。 #567）
DECISION_IP_ALLOW = ("192.0.2.", "198.51.100.", "203.0.113.", "127.", "0.0.0.0", "255.")
#: 顧客 Repository の名前の形（`customer-<会社>-<部品>`）
DECISION_CUSTOMER = re.compile(r"(?<![0-9A-Za-z_.-])customer-[0-9A-Za-z_]+-[0-9A-Za-z_]+", re.ASCII | re.I)
#: GitHub の URL の `<owner>/<名前>`
DECISION_URL = re.compile(r"github\.com\s*/\s*([0-9A-Za-z_.-]+)\s*/\s*([0-9A-Za-z_.-]+)", re.ASCII | re.I)
#: 決めることの数の上限
DECISION_MAX = 20
#: おすすめの言葉（「推奨」も同じに読む。 #651）
RECOMMENDED = ("おすすめ", "推奨")
#: 問いの番号の名指しの形（#658。 `59` と、 範囲の `59-62`。 選びの番号の形に当たる物は選びの番号と読む）
DECISION_NAMED = re.compile(r"([0-9]+)(?:-([0-9]+))?", re.ASCII)
#: 名指しの並びの区切り（`59・60`・`59、60`・`59 と 60`。 空白だけも）と、 範囲の区切り（`59〜62`・`59~62`。 #658）
DECISION_LIST_SEP = re.compile(r"\s*(?:[・、,]|と)?\s*")
DECISION_RANGE_SEP = re.compile(r"\s*[〜~-]\s*")
#: 問いの番号の名指しと、 それに続く選び（おすすめ・1 字の英字）の間に挟んでよい言葉（#658。 「59〜62 のすべてで全部
#: おすすめ」「63 も全部おすすめ」「58 は全部 a」）。 ほかの言葉を挟んだら名指しと選びを結ばない（「59 は保留でおすすめは
#: 後で」を、 59 をおすすめと読み違えない）
DECISION_FILLER = re.compile(r"(?:\s|は|も|の|で|を|に|が|番|すべて|全て|全部|いずれも|どれも|とも)*")


def _says_recommended(words: str) -> bool:
    """言葉がおすすめを指すか（「おすすめ」か「推奨」がある）。"""
    t = _bare(words, "NFKC")
    return any(w in t for w in RECOMMENDED)


def _choice_like(token: str) -> bool:
    """選びの番号の形か（数字を含む並びと、 1 字の英字）。"""
    return bool(re.search(r"[0-9]", token)) or len(token) == 1


def _question_of(d: dict) -> "int | None":
    """決めることの問いの番号（選びの番号の頭の共通の部分。 `59-1-a` の `59`。 #658）。 `-` の無い選びの番号がある・頭が
    そろわない・頭が数字でないときは None（名指しできない）。"""
    heads = {o["id"].split("-")[0] for o in d["options"]}
    if len(heads) != 1 or any("-" not in o["id"] for o in d["options"]):
        return None
    head = heads.pop()
    return int(head) if head.isdigit() else None


def _read_words(words: str, where: dict) -> dict:
    """言葉を、 選びの番号（`picks`）・問いの番号の名指しと選び（`named`: [(範囲の並び, "rec" か 1 字の英字)]）・名指しに
    結ばない「おすすめ」「推奨」（`bare_rec`）・読めない番号の形の数（`unread`）に分ける（#658）。 名指しは、 番号（`59`）・
    範囲（`59〜62`・`59-62`）・並び（`59・60`）の後に、 `DECISION_FILLER` の言葉だけを挟んで「おすすめ」「推奨」か 1 字の
    英字が続く形だけ。 選びの続かない名指しは読めない番号の形に数える。"""
    t = _bare(words, "NFKC")
    events = [(m.start(), m.end(), m[0]) for m in DECISION_TOKEN.finditer(t) if _choice_like(m[0])]
    events += [(m.start(), m.end(), None) for w in RECOMMENDED for m in re.finditer(re.escape(w), t)]
    events.sort(key=lambda e: e[0])
    out: dict = {"picks": [], "named": [], "bare_rec": False, "unread": 0}
    group: "dict | None" = None             # 選びを待つ名指し: {"spans": [(始め, 終わり)], "end": 位置, "n": 番号の形の数}
    for start, end, tok in events:
        between = t[group["end"]:start] if group is not None else ""
        if tok is None:                     # 「おすすめ」「推奨」
            if group is not None and DECISION_FILLER.fullmatch(between):
                out["named"].append((group["spans"], "rec"))
            else:
                out["unread"] += group["n"] if group is not None else 0
                out["bare_rec"] = True
            group = None
            continue
        cf = tok.casefold()
        m = None if cf in where else DECISION_NAMED.fullmatch(tok)
        if m:
            span = (int(m[1]), int(m[2] or m[1]))
            if group is not None and DECISION_RANGE_SEP.fullmatch(between) and span[0] == span[1] \
                    and group["spans"][-1][0] == group["spans"][-1][1]:
                group["spans"][-1] = (group["spans"][-1][0], span[0])
            elif group is not None and DECISION_LIST_SEP.fullmatch(between):
                group["spans"].append(span)
            else:
                out["unread"] += group["n"] if group is not None else 0
                group = {"spans": [span], "n": 0}
            group["end"], group["n"] = end, group["n"] + 1
            continue
        if group is not None and len(tok) == 1 and tok.isalpha() and cf not in where \
                and DECISION_FILLER.fullmatch(between):
            out["named"].append((group["spans"], cf))
            group = None
            continue
        out["unread"] += group["n"] if group is not None else 0
        group = None
        if cf in where:
            out["picks"].append(cf)
        else:
            out["unread"] += 1
    out["unread"] += group["n"] if group is not None else 0
    return out


def _named_text(numbers: "list[int]") -> str:
    """名指しした問いの番号の並び（続く番号は `59〜62` にまとめる）。"""
    runs: "list[list[int]]" = []
    for n in sorted(numbers):
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    return "・".join(f"{r[0]}〜{r[-1]}" if len(r) > 1 else str(r[0]) for r in runs)


def _decision_text(value, what: str) -> str:
    if type(value) is not str or not value.strip():
        raise Fatal(f"--record の {what} を、空でない文字で書いてください")
    return value


def _decision_refusals(text: str, what: str) -> None:
    """言葉・題・選べる形の文に、 写してはならない形が無いこと（見つけた物は断る文に写さない）。"""
    t = _bare(text, "NFKC")
    if re.search(_mark_re(), _norm(text)):
        raise Stop(f"{what} に人の確認・人の判断の印の言葉があります（決定の記録は、人の確認でも merge の判断でもない）")
    if any(not m[0].startswith(DECISION_IP_ALLOW) for m in DECISION_IP.finditer(t)):
        raise Stop(f"{what} に IP の形があります（決定の記録に写さない。文書用の番地と手元の番地は通す）")
    known = {k.casefold() for k in KNOWN}
    if DECISION_CUSTOMER.search(t):
        raise Stop(f"{what} に顧客 Repository の名前の形（customer-<会社>-<部品>）があります（決定の記録に写さない）")
    for m in DECISION_URL.finditer(t):
        if m[1].casefold() != "mirumeai" or m[2].rstrip(".").casefold() not in known:
            raise Stop(f"{what} に、名前を出してよい Repository の一覧の外の Repository の URL があります（決定の記録に写さない）")
    # 道の一部（`~/.cache/mirumeai/try/`・`~/MirumeAI/` など。 前の字が道の区切り）は、 Repository の名指しと読まない（#573）
    for n in re.findall(r"(?<![0-9A-Za-z_./~\\-])MirumeAI\s*/\s*([0-9A-Za-z_.-]+)", t, re.ASCII | re.I):
        if n.rstrip(".").casefold() not in known:
            raise Stop(f"{what} に、名前を出してよい Repository の一覧の外の Repository の名前があります（決定の記録に写さない）")


def load_decision(path: str) -> dict:
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Fatal("--record の JSON を読めません") from None
    if not isinstance(rec, dict) or set(rec) != {"words", "at", "question"}:
        raise Fatal("--record は words・at・question の 3 つだけで書いてください")
    _decision_text(rec["words"], "words")
    if type(rec["at"]) is not str or not DECISION_AT.fullmatch(rec["at"]):
        raise Fatal("--record の at は「2026-12-21 16:43 JST」の形（日本時間。末尾に「 ごろ」を付けてよい）で書いてください")
    why = at_problem(rec["at"])         # 形のほかに、 あり得る日時で今より先でないこと（#640）
    if why is not None:
        raise Fatal(f"--record の at の {why}")
    q = rec["question"]
    if type(q) is not list or not 1 <= len(q) <= DECISION_MAX:
        raise Fatal(f"--record の question は、決めることの並び（1〜{DECISION_MAX} 個）で書いてください")
    seen: "set[str]" = set()
    for i, d in enumerate(q, 1):
        if not isinstance(d, dict) or set(d) != {"title", "options"}:
            raise Fatal(f"--record の決めること {i} は title と options だけで書いてください")
        _decision_text(d["title"], f"決めること {i} の title")
        opts = d["options"]
        if type(opts) is not list or len(opts) < 2:
            raise Fatal(f"--record の決めること {i} の options は、2 つ以上の選べる形の並びで書いてください")
        recommended = 0
        for o in opts:
            if not isinstance(o, dict) or not {"id", "text"} <= set(o) <= {"id", "text", "recommended"}:
                raise Fatal(f"--record の決めること {i} の選べる形は id・text（と任意の recommended）で書いてください")
            oid = o["id"]
            if type(oid) is not str or not DECISION_TOKEN.fullmatch(oid) or not _choice_like(oid):
                raise Fatal(f"--record の決めること {i} の選びの番号は、数字を含む英数字（`1`・`1-a`・`A1`）か 1 字の英字にしてください")
            if oid.casefold() in seen:
                raise Fatal(f"--record の選びの番号 `{oid}` が重なっています（問いの中で重ならない番号にする）")
            seen.add(oid.casefold())
            _decision_text(o["text"], f"選べる形 {oid} の text")
            if "recommended" in o and type(o["recommended"]) is not bool:
                raise Fatal(f"--record の選べる形 {oid} の recommended は true か false で書いてください")
            recommended += bool(o.get("recommended"))
        if recommended > 1:
            raise Fatal(f"--record の決めること {i} のおすすめが {recommended} つあります（1 つまで）")
    return rec


def cmd_decision(a) -> "tuple[None, str]":
    """人がチャットで決めた進め方の記録（決まった 5 行の型）。 Pull Request も git も読まない。"""
    rec = load_decision(a.record)
    words, q = rec["words"], rec["question"]
    _decision_refusals(words, "言葉")
    for i, d in enumerate(q, 1):
        _decision_refusals(d["title"], f"決めること {i} の題")
        for o in d["options"]:
            _decision_refusals(o["text"], f"選べる形 {o['id']} の文")
    where = {o["id"].casefold(): (i, o) for i, d in enumerate(q) for o in d["options"]}
    read = _read_words(words, where)
    if read["unread"]:
        raise Stop(f"言葉の中に、問いの選べる形に無い選びの番号の形が {read['unread']} 個あります（日付の `12-28` なども"
                   "数える。問いの番号の名指し〔`59`・`59〜62`・`59-62`・`59・60`〕は、「は」「も」「全部」などだけを挟んで"
                   "「おすすめ」「推奨」か 1 字の英字が続く形だけを読む。言葉を書き直さず、人に選びの番号で答え直してもらう）")
    # 名指しした問いの番号（逆の範囲と、 決めることの数の上限を超える範囲は、 読めない範囲として下で断る）
    by_recommendation, named = False, sorted({n for spans, _ in read["named"] for a, b in spans
                                              if b - a < DECISION_MAX for n in range(a, b + 1)})
    if read["picks"] or read["named"]:
        if read["bare_rec"]:
            raise Stop("言葉に選びの番号と「おすすめ」の両方があります（どの決めることをおすすめで答えたか読めない。人に聞き直す）")
        picked: "dict[int, list]" = {}
        questions = [_question_of(d) for d in q]
        # 名指しした問いが記録に無い・範囲が逆か大きすぎる・同じ問いを 2 度名指しした形は断る（#658）
        absent = sum(1 for spans, _ in read["named"] for a, b in spans if a > b or b - a >= DECISION_MAX) + sum(
            1 for n in named if n not in questions)
        if absent:
            raise Stop(f"言葉が名指しした問いの番号のうち {absent} 個が、記録の問い（選びの番号の頭）に無いか、読めない範囲"
                       f"（逆・{DECISION_MAX} を超える）です（名指しした問いが無い。人に聞き直す）")
        if sum(len(range(a, b + 1)) for spans, _ in read["named"] for a, b in spans) != len(named):
            raise Stop("言葉が同じ問いを 2 度名指ししています（重なる。人に聞き直す）")
        for t in dict.fromkeys(read["picks"]):
            i, o = where[t]
            if questions[i] in named:
                raise Stop(f"問い {questions[i]} に、問いの番号の名指しと選びの番号の両方があります（重なる。人に聞き直す）")
            picked.setdefault(i, []).append(o)
        for spans, how in read["named"]:
            for i, d in enumerate(q):
                if not any(questions[i] is not None and a <= questions[i] <= b for a, b in spans):
                    continue
                if how == "rec":
                    opts = [o for o in d["options"] if o.get("recommended")]
                    what = "おすすめ"
                else:
                    opts = [o for o in d["options"] if o["id"].rsplit("-", 1)[-1].casefold() == how]
                    what = f"選び `{how}` "
                if not opts:
                    raise Stop(f"言葉が問い {questions[i]} に{what}を当てていますが、決めること {i + 1} に{what}がありません"
                               "（人に聞き直す）")
                picked.setdefault(i, []).extend(opts)
    elif _says_recommended(words):
        by_recommendation = True
        picked = {}
        for i, d in enumerate(q):
            rec_opts = [o for o in d["options"] if o.get("recommended")]
            if not rec_opts:
                raise Stop(f"言葉が「おすすめ」を指していますが、決めること {i + 1} におすすめがありません（人に聞き直す）")
            picked[i] = rec_opts
    else:
        raise Stop("言葉から選びが読めません（選びの番号の形も「おすすめ」もありません。人に選びの番号で答え直してもらう）")
    for i, opts in picked.items():
        if len(opts) > 1:
            raise Stop(f"決めること {i + 1} に、{len(opts)} つの選びがあります（1 つの決めることに 1 つ。人に聞き直す）")

    def item(text: str) -> str:
        return text.replace("\r\n", "\n").replace("\n", "\n    ")

    lines = ["利用者の決定（チャット）", "", f"- 日時: {rec['at']}", "- 言葉（そのまま）:", ""]
    lines += [f"  > {ln}" if ln else "  >" for ln in words.replace("\r\n", "\n").split("\n")]
    lines += ["", "- 当たる形（" + ("言葉が「おすすめ」を指したので、決めることごとのおすすめ。" if by_recommendation else "")
              + (f"言葉が問い {_named_text(named)} を名指ししたので、その問いの決めることごとに、言葉が当てたおすすめか"
                 "字の選び。" if named else "")
              + "出した問いの「選べる形」の文のまま）:"]
    for i, d in enumerate(q):
        head = f"  - 決めること {i + 1}「{item(d['title'])}」→ "
        if i in picked:
            o = picked[i][0]
            lines.append(head + f"{o['id']}: {item(o['text'])}")
        else:
            lines.append(head + "答えが無い（決まっていない）")
    lines += ["- merge の承認ではない", ""]
    return None, "\n".join(lines)


# ---------------------------------------------------------------- 出力
def _write(path: str, text: str) -> None:
    """本人だけが読める形（0600）で書く。 link は辿らない。 既にあるファイルも 0600 にする。"""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(text)
    except OSError:
        raise Fatal("--out のファイルに書けません") from None


def emit(ctx: Ctx, text: str, out: "str | None") -> None:
    if not out:
        sys.stdout.write(text)
        return
    _write(out, text)
    print(f"書きました: {out}")


def main(argv: "list | None" = None) -> int:
    ap = argparse.ArgumentParser(description="Reviewer への頼み・門の記録・merge の後の記録・本文の記録の行を作る（GitHub へは書き込まない）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, rv: bool) -> None:
        p.add_argument("worktree", help="Pull Request の head の作業ツリー")
        p.add_argument("--pr", type=int, required=True, help="Pull Request の番号")
        if rv:
            p.add_argument("--rv-log", required=True, help="正本の検査の道具の出力を書いたファイル")

    p = sub.add_parser("review", help="Reviewer A・B への頼み（初めと確かめ直し）")
    common(p, True)
    p.add_argument("--issue", type=int, required=True, help="Issue の番号")
    p.add_argument("--role", choices=("a", "b"), required=True)
    p.add_argument("--look", help="見てほしいことに足す文（1 行）")
    p.add_argument("--human", help="作成者の「人の判断が要る変更」の判定（B では必ず）")
    p.add_argument("--prev", help="確かめ直しのときの前の head")
    p.add_argument("--fixed", action="append", default=[], help="確かめ直しのときの直したこと（1 行ずつ。何度でも）")
    p.add_argument("--out", help="文を書くファイル（顧客 Repository では必ず）")
    p = sub.add_parser("gate", help="門の記録と、head を固定した merge の命令")
    common(p, True)
    way = p.add_mutually_exclusive_group(required=True)
    way.add_argument("--record", help="Reviewer の結果（立てていなければ reviews: not_requested）と follow-up の JSON")
    way.add_argument("--sync", action="store_true",
                     help="写しの同期の Pull Request を、Reviewer の結果と人の判断の記録（--record）の代わりに道具の照らしで通す"
                          "（development-docs#972）")
    p.add_argument("--skipped-reason", help="--sync のとき、検査で飛ばした試験の理由（1 行。Agent が確かめた物）")
    p.add_argument("--out", help="門の記録を書くファイル（顧客 Repository では必ず）")
    p = sub.add_parser("merged", help="merge の後のコメント")
    common(p, False)
    p.add_argument("--head", required=True, help="固定した head（40 桁）")
    p.add_argument("--note", help="後に足す文（1 行）")
    p.add_argument("--out", help="文を書くファイル（顧客 Repository では必ず）")
    p = sub.add_parser("body", help="本文の記録の行を、今の検査の記録の行に差し替えた本文")
    common(p, True)
    p.add_argument("--out", required=True, help="差し替えた本文を書くファイル")
    p = sub.add_parser("decision", help="人がチャットで決めた進め方の記録（決まった 5 行の型。#565）")
    p.add_argument("--record", required=True, help="言葉・日時・出した問いの JSON")
    p.add_argument("--out", help="記録を書くファイル")
    p = sub.add_parser("pin-bump", help="固定の印を上げる Pull Request の印のファイルと本文の節（#605。git と GitHub へは書き込まない）")
    p.add_argument("worktree", help="MirumeAI/.github の作業ツリー（Issue の作業 Branch）")
    p.add_argument("--to", help="新しい固定の commit（既定は origin の main）")
    p.add_argument("--out", help="本文の節を書くファイル")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "gate":
            ctx, text, cmd = cmd_gate(a)
            emit(ctx, text, a.out)
            for note in ctx.notes:
                print(note, file=sys.stderr)
            if ctx.masked:
                # 名前を伏せる Repository では、 名前を含まない形（作業ツリーで `-R` を書かず、 出力を捨てる）の投稿と merge の
                # 命令を画面に出す（#690。 ガードが読める単純な形。 前の `<--out>.merge` のファイルは書かない）
                print(f"門の記録の投稿の命令（名前を含まない。{where_to_run(ctx)}。-R を書かず、出力を捨てる。Pull Request の "
                      "head が門の head と違えば投稿しない）:", file=sys.stderr)
                print(post_command(ctx, ctx.head, a.out), file=sys.stderr)
                print(f"merge の命令（門の記録を投稿してから流す。名前を含まない。{where_to_run(ctx)}。-R を書かず、出力を"
                      "捨てる。main か正本の固定の印が進んでいたら止まる）:", file=sys.stderr)
                print(cmd, file=sys.stderr)
            else:
                print("merge の命令（門の記録を投稿してから流す。作業ツリーに cd しないので、どの場所からでも流せる。"
                      "main が進んでいたら止まる）:", file=sys.stderr)
                print(cmd, file=sys.stderr)
        else:
            ctx, text = {"review": cmd_review, "merged": cmd_merged, "body": cmd_body,
                         "decision": cmd_decision, "pin-bump": cmd_pin_bump}[a.cmd](a)
            emit(ctx, text, a.out)
            if a.cmd == "merged" and ctx.masked:
                # 名前を伏せる Repository では、 merge の後の記録の投稿の命令も名前を含まない形で出す（#690）
                print(f"merge の後の記録の投稿の命令（名前を含まない。{where_to_run(ctx)}。-R を書かず、出力を捨てる。"
                      "Pull Request の head が固定した head と違えば投稿しない）:", file=sys.stderr)
                print(post_command(ctx, a.head, a.out), file=sys.stderr)
    except Stop as e:
        print(f"止まりました: {e}", file=sys.stderr)
        return 1
    except Fatal as e:
        print(f"流せません: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
