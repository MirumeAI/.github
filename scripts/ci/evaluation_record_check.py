#!/usr/bin/env python3
"""顧客 Repository の評価の記録（`evaluation/<YYYY-MM-DD>_<題>.md`）が、 開発の標準の 2 章の型に合うかを照らす（#457）。

**なぜ要るか。** 型の照らしは `/experiment` の道具（`.claude/scripts/work-setup.py check`。 #403）にだけあり、 手元で
流すだけだった。 今ある顧客 Repository の記録は、 型どおりの物が 1 つも無かった（MirumeAI/development-docs#958 の調べ。
#457 の Pull Request で数え直して 10 件のうち 0 件）。 道具で骨組みを作っても、 照らさなければ型はそろわない。 そこで
同じ照らしを共通の検査にし、 再利用 workflow の入力 `run-evaluation-record-check` で、 Required Verification が流す。

**照らしは 1 つ。** 型の照らしそのもの（名前・6 つの見出しの並び・中身・データの版・結論の値と、 書かない物の一部
〔IPv4・決まった頭の手元の絶対の道・作業ルートの道・manifest の行〕）は `work-setup.py` の `check_record` で、 ここは
それを道で読み込んで呼ぶだけ（二重に書かない）。 照らしを `work-setup.py` の側に置くのは、 その道具が個人の設定に写しで
置かれることがあり（`install-org-commands.py --copy`）、 写しはこの置き場の物を読めないから。 照らしを変えると、 手元の
`check` とこの検査の両方が変わる（`work-setup.py` は正本の検査が読む物になる。 `gate_record.CANON_NOT_READ` に入れない）。

    python3 evaluation_record_check.py --base-ref <基準の commit>
        Pull Request が足した・変えた `evaluation/` の下のファイルを照らす。 差は、 基準と HEAD の共通の祖先から HEAD へ
        （共通の祖先を読めなければ基準そのものから。 GitHub の Pull Request の checkout は merge の commit 1 つだけで、
        その merge の commit と基準の差が Pull Request の差になる）。 名前の変更は、 消すと足すに分けて、 新しい名前の側を
        照らす。 消したファイルは照らさない。 **変えていない記録は読まない**（今ある型どおりでない記録で、 記録を変えない
        Pull Request を落とさない）。
    python3 evaluation_record_check.py --all
        `evaluation/` の下の追跡しているファイルを全部照らす（移りの数え・手元の確かめ用。 workflow では流さない）。
    python3 evaluation_record_check.py
        基準が無い（Pull Request でない）ので照らさず、 そう出す（終了コード 0）。

`evaluation/` の下のファイルは、 置き場の説明（`evaluation/README.md`）のほかは全部、 記録として照らす（下のフォルダの
物・`.md` でない物も。 置き場に記録のほかの物を置かない決まり〔雛形の `evaluation/README.md`〕を、 名前の形で捉える）。

出す物は、 ファイルの Repository の中の道と、 外れた所の行の番号と種類だけ（記録の中身は出さない。 道の制御文字は `?` に
する）。 見つけられない物（製造番号・顧客の名前・ほかの案件の値など）は、 記録の Pull Request で作成者〔Reviewer B を立てた
ときは Reviewer B も〕が見る（`/experiment` の 7）。

終了コード: 0 は OK（照らす物が無いときも）、 1 は型から外れた記録がある、 2 は照らせない（引数の誤り・基準を読めない・
git が動かない・照らしの道具が無い）。

見る Repository は `CI_ROOT`（無ければ今いる所）。 呼び出し側の中身はデータとして読むだけで、 実行しない。

このリポジトリは **Public**。 ここに顧客名・社内 URL・IP アドレスを書かない。
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

# 流す人の環境の、 Repository の場所を決める git の変数を外す（受け継いだ GIT_DIR などで、 CI_ROOT でない Repository を
# 見てしまわないように。 work-setup.py と同じ）
for _name in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
              "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
              "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
              "GIT_COMMON_DIR"):
    os.environ.pop(_name, None)

#: 型の照らしの実装（`/experiment` の道具。 この Repository の根からの道）
WORK_SETUP = Path(__file__).resolve().parents[2] / ".claude" / "scripts" / "work-setup.py"
#: 記録の置き場と、 その中で照らさない置き場の説明
EVAL_DIR = "evaluation"
NOT_RECORDS = frozenset({"evaluation/README.md"})
#: 基準の commit（版の記録の検査の `--base-ref` と同じ形。 オプションと取り違えない）
_HEX_REF = re.compile(r"[0-9a-f]{7,40}")
USAGE = ("使い方: evaluation_record_check.py [--base-ref <基準の commit> | --all]\n"
         "  基準を渡さなければ照らしません（Pull Request でないとき）")
STANDARD = "development-docs の 01_getting_started/development_standard.md の 2 章"


class CannotCheck(Exception):
    pass


def _git(root: Path, *args: str) -> "tuple[int, bytes]":
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    except OSError:
        raise CannotCheck("git を動かせません") from None
    return r.returncode, r.stdout


def _paths(out: bytes) -> "list[str]":
    return [os.fsdecode(p) for p in out.split(b"\0") if p]


def _shown(rel: str) -> str:
    """出力に出す道（制御文字と、 UTF-8 でない名前の字を `?` にして、 行を偽らせない）。"""
    return "".join("?" if ord(c) < 0x20 or ord(c) == 0x7F or 0xD800 <= ord(c) <= 0xDFFF else c for c in rel)


def load_check_record():
    """`work-setup.py` の `check_record`（型の照らしの 1 つの実装）。 無ければ照らせない。"""
    if not WORK_SETUP.is_file():
        raise CannotCheck(f"型の照らしの道具がありません（{WORK_SETUP.name}）")
    spec = importlib.util.spec_from_file_location("_work_setup_for_evaluation_check", WORK_SETUP)
    if spec is None or spec.loader is None:
        raise CannotCheck(f"型の照らしの道具を読めません（{WORK_SETUP.name}）")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check_record


def is_record(rel: str) -> bool:
    return rel.startswith(f"{EVAL_DIR}/") and rel not in NOT_RECORDS


def changed_records(root: Path, base: str) -> "tuple[list[str], str]":
    """基準からの差で、 足した・変えた記録（Repository の中の道）と、 差の起点の commit。"""
    rc, _ = _git(root, "cat-file", "-e", f"{base}^{{commit}}")
    if rc != 0:
        raise CannotCheck("基準の commit を読めません（Pull Request の基準を取れたか確かめる）")
    rc, _ = _git(root, "rev-parse", "--verify", "-q", "HEAD^{commit}")
    if rc != 0:
        raise CannotCheck("HEAD を読めません")
    rc, mb = _git(root, "merge-base", base, "HEAD")
    start = mb.decode("ascii", "replace").strip() if rc == 0 and mb.strip() else base
    rc, out = _git(root, "diff", "--name-only", "--no-renames", "--diff-filter=d", "-z", start, "HEAD",
                   "--", f"{EVAL_DIR}/")
    if rc != 0:
        raise CannotCheck("基準からの差を読めません")
    return sorted(p for p in _paths(out) if is_record(p)), start


def all_records(root: Path) -> "list[str]":
    rc, out = _git(root, "ls-files", "-z", "--", f"{EVAL_DIR}/")
    if rc != 0:
        raise CannotCheck("追跡しているファイルを読めません（git の Repository か確かめる）")
    return sorted(p for p in _paths(out) if is_record(p))


def main(argv: "list[str] | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(os.environ.get("CI_ROOT", ".")).resolve()
    if not args:
        print("基準が無い（Pull Request でない）ので、 評価の記録は照らしません（Pull Request では --base-ref で基準を渡す）")
        return 0
    # **知らない引数で、 黙って照らしを飛ばさない**（基準は commit の 16 進 7〜40 字だけ）
    if args == ["--all"]:
        mode = "all"
    elif len(args) == 2 and args[0] == "--base-ref" and _HEX_REF.fullmatch(args[1]):
        mode = "base"
    else:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        check_record = load_check_record()
        if mode == "all":
            records = all_records(root)
            scope = "evaluation/ の下の追跡している記録の全部"
        else:
            records, start = changed_records(root, args[1])
            scope = f"基準からの差（{start[:12]} から HEAD）で足した・変えた記録"
    except CannotCheck as e:
        print(f"照らせません: {e}", file=sys.stderr)
        return 2
    print(f"評価の記録の型（{STANDARD}。 照らしは /experiment の道具の check と同じ）")
    print(f"照らす記録: {len(records)} 件（{scope}。 {', '.join(sorted(NOT_RECORDS))} を除く）")
    bad = 0
    for rel in records:
        problems = check_record(root / rel)
        if problems:
            bad += 1
            print(f"NG: {_shown(rel)}")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"OK: {_shown(rel)}")
    if bad:
        print(f"結果: FAIL（型から外れた記録 {bad} 件 / {len(records)} 件）")
        print(f"  記録を型に合わせる（型の正本は {STANDARD}。 雛形の evaluation/README.md にも見出しの表がある）。"
              " 手元では `python3 ~/.claude/scripts/work-setup.py check <記録のファイル>` で同じ照らしを流せる")
        return 1
    print(f"結果: PASS（{len(records)} 件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
