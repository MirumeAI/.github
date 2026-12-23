#!/usr/bin/env python3
"""各 Repository に置く写しが、 正本とずれていないことを確かめる。

写しの正本は `MirumeAI/.github`。 検査の道具は写さず、 再利用 workflow と Required Verification が
正本から流す（#406）。 写しとして各 Repository に置くのは、 ガード（入口と主の script の組）・据え付けの道具と
その試験・納品書類の作業場所と社内向けの技術仕様書の置き場の `.gitignore` だけ（一覧は下の `SHARED`。 版の記録の
検査の写しは、 各案件で消した後に外した。 #406。 ガードの回帰テストの写しは、 やめた写し〔下の `RETIRED`〕にした。 #604）。
**写しである以上、 また drift する。**

前に写しだった物で、 実際に起きたこと（どれも人が気づけない形だった）:

  ・`basic_checks.py` の改善が 1 Repository にしか入らず、 残り 5 件は
    `.env` や拡張子の無いファイルに書かれた鍵を検出できなかった
  ・`import_check.py` の修正が 1 Repository にしか入らなかった
  ・`CLAUDE.md` の件数が 5 Repository で実測とずれていた

再利用 workflow は呼び出し側と正本の**両方を checkout している**ので、
照合はそこで行える。

    CANONICAL_ROOT=validators CI_ROOT=target python3 copy_sync_check.py

意図して違える場合は、 呼び出し側の `.ci-copy-allow` に理由つきで書く
（`.ci-ignore` / `.ci-imports-allow` と同じ考え方）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

#: 写しを持つ Repository で、 正本と同じであるべきファイル（持っていない Repository では照合しない）。
#:
#: **`.claude/settings.json` は入れない。** Repository ごとの差分が
#: 意図的であることを実測で確認している（顧客 Repository は `.lic` を
#: deny に追加、 docs Repository は持たない script の許可を除外）。
#:
#: **共通の command（`.claude/commands/`）も入れない。** 各 Repository に写さず、 各自の個人の設定に、
#: この Repository の clone の正本へのリンクで置く（`.claude/scripts/install-org-commands.py`。
#: development-docs#966 の利用者の決定 1-(c)・3。 #405）。 写しの同期の Pull Request の多くが command
#: だけの物だった。
#:
#: **検査の道具・Issue Form の道具・開発の機体の venv の道具も入れない**（#406。 development-docs#966 の利用者の
#: 決定 1-(c)・2・4）。 写さず、 正本から流す: 機械チェック・依存の宣言・現場の値の混入の検査とその試験は再利用
#: workflow と Required Verification が、 変異の確かめの仕組みとその試験は Core の変異の job が正本を取って
#: （`MIRUMEAI_DOT_GITHUB`）、 Issue Form の道具は各自の個人の設定のリンクで、 開発の機体の venv の道具は
#: この Repository の clone から `--repo` で、 その試験は再利用 workflow の入力 `run-dev-venv-test` で流す。 各
#: Repository の写しと、 それを確認なしに流す設定の許可の行は、 段 2 の Repository ごとの Pull Request で消した
#: （許可の行が残るうちに外すと、 確認なしに流れる道を照合しなくなるので、 全部の Repository の段 2 の後に外した。
#: 外す前に、 どの Repository の main にも、 外した道の写しと、 それを確認なしに流す許可の行が残っていないことを、
#: 読むだけで確かめた）。 新しい顧客案件の設定は、 写す道具のほかを確認なしに流す許可の行を持ち込まない
#: （`new_customer_repo.unwritten_tool_rule`）。
SHARED = (
    # ガードの回帰テスト（scripts/ci/test_guard_main.sh）は、 下の RETIRED へ移した（#604）
    # Plan 制約で branch protection が使えない Repository では、
    # これが main を守る唯一の機械的な壁になる。 **ずれてよいものではない。**
    ".claude/hooks/guard-main.sh",
    # ガードの主の script（入口 guard-main.sh が隣の物を流す。 #597。 段 4 の決めること 11-a の組の写し）。 入口を持つ
    # Repository は主も持たなければならない（下の PAIRS。 主が無いと、 入口は全部の命令を拒否する）
    ".claude/hooks/guard_main.py",
    # 版の記録の検査（`scripts/ci/release_record_check.py`）は、 #166 から顧客案件の起動の道具が `--dev-pin` で呼ぶ
    # ために写していたが、 撮像側の Core の起動の土台が開発の版の読み方を自分で持つ直し（MirumeAI/GDM-inspection-engine
    # #1028。 v0.19.0）の後に案件が乗せ替え、 各案件の写しを消したので外した（#406 の利用者の決定 3。 外す前に、 どの
    # 顧客 Repository の main にも写しが残っていないことを、 読むだけで確かめた）。 正本から流す（再利用 workflow と
    # Required Verification）
    # 据え付けの道具とその試験（#237。 決定 P1: 案件と同じ道に正本を置く）。 最初の案件が
    # 自分の写しを持ち、 2 件目からは手で写して直すと、 守り（hash の照らし・git と pip の
    # 環境の絞り）の直しが片方にだけ入る。 案件に依る所は案件の根の `pyproject.toml` から読む。
    "deploy/bundle/install_venvs.py",
    "deploy/bundle/make_product_bundle.py",
    "deploy/bundle/install_set.py",
    "deploy/bundle/test_install_venvs.py",
    "deploy/bundle/test_install_set.py",
    # 納品書類の作業場所で Git に入れない物（#393。 2026-12-10 の利用者の選択 2-a）。 撮像側の Core の作業場所の
    # 雛形の物は完成版と持ち出しだけを外していて、 素材の顧客の画像が Git に入りえた。 案件ごとに書くと、 外す物の
    # 直しが一部の案件にだけ入る。 案件だけの物は、 案件の根の `.gitignore` に足す。 今ある案件へは、 案件ごとの
    # Pull Request で足す（利用者の選択 1-a。 写しを持たない Repository は照合しない）。 道具でなく、 その Repository の
    # 中に要るファイルなので、 照合に残す（#406 の利用者の決定。 2026-12-12）
    "docs/マニュアル_仕様書/.gitignore",
    # 社内向けの技術仕様書の置き場で Git に入れない物（#436。 2026-12-19 の利用者の決定 a）。 許す物を並べる形（すべてを
    # 外し、 dir・md・py と、 このファイルだけを通す。 どの 素材/images/ も下は README.md だけで、 戻す dir は 1 段だけ〔決定 C〕。 納品書類の作業場所の
    # 正本とは形が違う）。 案件が置き場ごとに書いていた
    # （development-docs の案件の文書の種類と置き場）ので、 通す物の直しが一部の案件にだけ入りえた。 置くのは技術仕様書を
    # 作る案件だけで、 雛形から作る案件には写さない（`new_customer_repo.NOT_FOR_CUSTOMER`）。 写しを持たない Repository は、
    # ほかの写しと同じに照合しない
    "docs/技術仕様書/.gitignore",
)

#: 組で持つ写し（前の物を持つ Repository は、 後ろの物も持つ。 #597）。 ガードの入口は主の script が無いと全部の命令を
#: 拒否するので、 入口だけを持つ Repository を照合で止める
PAIRS = ((".claude/hooks/guard-main.sh", ".claude/hooks/guard_main.py"),)

#: やめた写し（前は各 Repository へ写していたが、 正本の検査だけが使うようになった物）。 照合しない。 写しの同期の道具は、
#: これを持つ Repository の同期の Pull Request で、 写しを消す（`sync_copies.py`）。 ガードの回帰テストの全部の件は、 正本の
#: Repository の検査が正本のガードに流し、 ほかの Repository の再利用 workflow の段は正本の回帰テストを呼び手に流す（#599。
#: 写しは使わない）ので、 2026-12-23 の利用者の決定 25-a で、 次の写しの同期の波で消す（MirumeAI/development-docs#1253。 #604）
RETIRED = ("scripts/ci/test_guard_main.sh",)

ALLOW_FILE = ".ci-copy-allow"


def _allowed(root: Path) -> set:
    """意図して違えるもの。 **理由を書かせる**（`#` 以降が理由）。"""
    f = root / ALLOW_FILE
    if not f.is_file():
        return set()
    out = set()
    for ln in f.read_text(encoding="utf-8").splitlines():
        path = ln.split("#")[0].strip()
        if path:
            out.add(path)
    return out


def main() -> int:
    target = Path(os.environ.get("CI_ROOT", ".")).resolve()
    canonical = Path(os.environ.get("CANONICAL_ROOT", "")).resolve() \
        if os.environ.get("CANONICAL_ROOT") else None
    if canonical is None or not canonical.is_dir():
        print("CANONICAL_ROOT が指定されていません。"
              " 正本（MirumeAI/.github）の場所を渡してください。", file=sys.stderr)
        return 2
    if target == canonical:
        # 正本そのもの。 比べる相手がいない。
        print("正本そのものなので照合しません。")
        return 0

    allow = _allowed(target)
    checked, differ, missing = 0, [], []
    for rel in SHARED:
        if rel in allow:
            continue
        t, c = target / rel, canonical / rel
        if not t.is_file():
            continue                     # 持っていない Repository では何もしない
        if not c.is_file():
            missing.append(rel)
            continue
        checked += 1
        if t.read_bytes() != c.read_bytes():
            differ.append(rel)

    print(f"照合: {checked} ファイル"
          + (f" / 対象外 {len(allow)}" if allow else ""))
    unpaired = [b for a, b in PAIRS if (target / a).is_file() and not (target / b).is_file()]
    if unpaired:
        print(f"\nNG: 組の写しが欠けています（{', '.join(unpaired)}）。 正本から組で取ってください", file=sys.stderr)
        return 1
    if missing:
        print(f"\n正本に無いファイルがあります: {', '.join(missing)}",
              file=sys.stderr)
        return 1
    if differ:
        print(f"\nNG: 正本とずれている複製 {len(differ)} 件", file=sys.stderr)
        for rel in differ:
            print(f"  {rel}", file=sys.stderr)
        print("\n  正本から取り直してください:", file=sys.stderr)
        print("    gh api repos/MirumeAI/.github/contents/<path>"
              " --jq .content | base64 -d > <path>", file=sys.stderr)
        print(f"  意図して違える場合は、 理由を書いて {ALLOW_FILE} へ"
              " 追加してください。", file=sys.stderr)
        return 1
    print("OK: 複製は正本と同じです")
    return 0


if __name__ == "__main__":
    sys.exit(main())
