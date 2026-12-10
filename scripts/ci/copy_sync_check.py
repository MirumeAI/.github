#!/usr/bin/env python3
"""手元用の複製が、 正本とずれていないことを確かめる。

validator の正本は `MirumeAI/.github`。 CI は再利用 workflow 経由でそれを
実行するが、 各 Repository には手元実行用の複製（`scripts/ci/`）が残って
いる。 **複製である以上、 また drift する。**

実際に起きたこと（どれも人が気づけない形だった）:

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

#: 全 Repository で同じであるべきファイル。
#:
#: **`.claude/settings.json` は入れない。** Repository ごとの差分が
#: 意図的であることを実測で確認している（顧客 Repository は `.lic` を
#: deny に追加、 docs Repository は持たない script の許可を除外）。
#:
#: **共通の command（`.claude/commands/`）も入れない。** 各 Repository に写さず、 各自の個人の設定に、
#: この Repository の clone の正本へのリンクで置く（`.claude/scripts/install-org-commands.py`。
#: development-docs#966 の利用者の決定 1-(c)・3。 #405）。 写しの同期の Pull Request の多くが command
#: だけの物だった。 今ある写しは、 各 Repository の Pull Request で消す（消すまでは照合しない）。
SHARED = (
    "scripts/ci/basic_checks.py",
    "scripts/ci/import_check.py",
    "scripts/ci/test_guard_main.sh",
    # Plan 制約で branch protection が使えない Repository では、
    # これが main を守る唯一の機械的な壁になる。 **ずれてよいものではない。**
    ".claude/hooks/guard-main.sh",
    # 対象外にするファイルを `.ci-leak-allow` へ出したので、 script 本体は
    # 全 Repository で同一になった。 **中に表を持たせていた間は照合できず、
    # ここだけ drift が野放しだった。**
    "scripts/ci/customer_data_check.py",
    # 上の検査の試験。 Core は手で写して `tests/ci/` に持ち、 確かめを足した所が
    # Repository ごとにずれていた（#206）。 どの Repository の木でも流れる形にして
    # 写しにした。 Repository に固有の確かめは、 その Repository の試験に置く。
    "scripts/ci/test_customer_data.py",
    # 顧客案件の起動の道具が、 開発の固定（`versions.dev.yaml`）の形を確かめるために
    # `--dev-pin` で呼ぶ（#166）。 起動の道具が決まりを shell で写していた間は、
    # 正本の決まりが変わっても写しが黙って追いつかなかった。
    "scripts/ci/release_record_check.py",
    # 変異の確かめの仕組みとその試験（#206）。 前は各 Core が `mutation_check.py` の中に
    # 同じ仕組みを手で写して持ち、 直しが片方にだけ入るずれが起きえた。 各 Core の
    # `mutation_check.py` には、 変異の表と Core の設定と入口だけを置く（名前が両 Core に
    # あって中身が違うので、 `mutation_check.py` はここに入れない）。
    "scripts/ci/mutation_engine.py",
    "scripts/ci/test_mutation_engine.py",
    # Issue を作る手順の道具。 種別の対応（#38）では、 正本を直した後に 5 件へ 1 件ずつ同期した。 command と
    # 同じく個人の設定にリンクで置き（#405）、 新しい案件には写さない（`new_customer_repo.NOT_FOR_CUSTOMER`）が、
    # 各 Repository の Claude Code の設定が、 写しを確認なしに流す許可を持つので、 今ある写しは、 消すまで照合する
    # （#409 の Reviewer B の B-1）。
    ".claude/scripts/issue-form.sh",
    # 据え付けの道具とその試験（#237。 決定 P1: 案件と同じ道に正本を置く）。 最初の案件が
    # 自分の写しを持ち、 2 件目からは手で写して直すと、 守り（hash の照らし・git と pip の
    # 環境の絞り）の直しが片方にだけ入る。 案件に依る所は案件の根の `pyproject.toml` から読む。
    "deploy/bundle/install_venvs.py",
    "deploy/bundle/make_product_bundle.py",
    "deploy/bundle/install_set.py",
    "deploy/bundle/test_install_venvs.py",
    "deploy/bundle/test_install_set.py",
    # 開発の機体の venv の道具とその試験（#237 の 2 つ目。 決定 P1）。 案件ごとに手で写した物が
    # 2 つあり、 守り（配布物の照らし・lock の読み方・印・環境の絞り）の直しが片方にだけ入っていた。
    # 案件に依る所は案件の根の `pyproject.toml` から読む（据え付けの道具と同じ読み手）。
    "dev/make_venvs.py",
    "dev/test_make_venvs.py",
    # 納品書類の作業場所で Git に入れない物（#393。 2026-12-10 の利用者の選択 2-a）。 撮像側の Core の作業場所の
    # 雛形の物は完成版と持ち出しだけを外していて、 素材の顧客の画像が Git に入りえた。 案件ごとに書くと、 外す物の
    # 直しが一部の案件にだけ入る。 案件だけの物は、 案件の根の `.gitignore` に足す。 今ある案件へは、 案件ごとの
    # Pull Request で足す（利用者の選択 1-a。 写しを持たない Repository は照合しない）
    "docs/マニュアル_仕様書/.gitignore",
)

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
