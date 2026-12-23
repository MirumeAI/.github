#!/usr/bin/env python3
"""ガードの回帰テスト（`test_guard_main.sh`）を、 呼び手に合わせた広さで流す（再利用 workflow の段「guard-main.sh の回帰テスト」。
#599。 MirumeAI/development-docs#1253 の 2026-12-23 の利用者の決定 14-a の段 1）。

    CI_ROOT=<呼び手の根> CANONICAL_ROOT=<正本の根> CALLER_REPOSITORY=<呼び手の Repository>
        python3 guard_test_scope.py <流す回帰テストの道>

ガードの件の全部（1,000 件を超える）は、 正本のガード（MirumeAI/.github の `.claude/hooks/guard-main.sh`）に対して、 正本の
Repository の検査（`.github/workflows/basic-checks.yml` の basics の段。 再利用 workflow を使わない）が流す。 ほかの Repository の
再利用 workflow の段で同じ件を全部流し直すと、 文書だけの Pull Request でも検査の大半を占めた（2026-12-23 に、 混んだ機械で
development-docs の 561 秒のうち 478 秒・撮像側の Core で 100 秒）。 呼び手のガードが正本のガードとバイトまで同じなら、 件の
結果は正本の物と同じ（写しの照合の段 `copy_sync_check.py` も、 同じことを照らす）。

決め方（どちらも回帰テストを `CI_ROOT` の呼び手に流す。 回帰テストの組の印〔`GUARD_TEST_`・`_GUARD_TEST_` で始まる環境変数〕は、
受け継がずに決め直す）:

  ・**全部の件を流す**: 呼び手が MirumeAI/.github（`CALLER_REPOSITORY`。 大文字と小文字は区別しない）・呼び手の根が正本の根と
    同じ・呼び手のガードが正本のガードとバイトまで同じでない（入口 `guard-main.sh` と主の script `guard_main.py` の組の
    どちらかが、 無い・symlink・普通のファイルでない・中身が違う。 写しの照合を `.ci-copy-allow` で外した物も。 #597）・正本の
    ガードを読めない
  ・**呼び手の設定の件だけを流す**（それ以外）: 呼び手の `.claude/settings.json` のガードのフックを、 書かれた命令のまま流して、
    ふつうの命令を通し・main への push とガードの書き換えを拒否し・ガードのファイルが無いときも拒否すること、 フックが Bash と
    Edit に 1 つずつあること（回帰テストの always_begin から always_end までの件）。 設定は Repository ごとに違うので写しの照合の
    対象でなく（`copy_sync_check.SHARED`）、 ここでだけ照らす。 回帰テストの一部だけ流す形（`GUARD_TEST_PART`）で、 件の組の
    数を件の数より大きくして最後の組を選び（`CALLER_PART`）、 件の組からは何も選ばない。 組に分けない（どの組も準備の全部を
    流すので、 呼び手の設定の件だけなら 1 つで流す）。 最後の行は全部の件数として数えない形（「一部だけ」）になる

終了コードは回帰テストの物（0 合格・1 不合格・2 流せない）。 環境変数が無い・回帰テストが無いときは 2。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: 正本の Repository（ここが呼び手なら、 全部の件を流す）
CANONICAL_SLUG = "MirumeAI/.github"
#: ガードの道（呼び手と正本の根から）。 入口と主の script の組で比べる（#597）
HOOK = ".claude/hooks/guard-main.sh"
MAIN = ".claude/hooks/guard_main.py"
#: 呼び手の設定の件だけを流す形（回帰テストの `GUARD_TEST_PART=<番>/<数>`。 上限の 9999/9999）。 件の通し番号を数で割った
#: 余りが番−1 の件を選ぶので、 件の数（今は 1,000 件台）より大きい数の最後の番は、 件の組から何も選ばない
CALLER_PART = "9999/9999"
#: 呼び手の設定の件だけを流すときの組の数（回帰テストの `GUARD_TEST_JOBS`）
CALLER_JOBS = "1"


def _plain(p: Path) -> bool:
    """symlink でない普通のファイルか。"""
    return p.is_file() and not p.is_symlink()


def scope(target: Path, canonical: Path, caller: str) -> tuple:
    """("all" か "caller", 理由)。"""
    if caller.casefold() == CANONICAL_SLUG.casefold():
        return "all", f"呼び手が {CANONICAL_SLUG}"
    if target.resolve() == canonical.resolve():
        return "all", "呼び手の根が正本の根と同じ"
    # ガードは入口と主の script の組（#597）。 どちらかが正本と違えば、 全部の件を流す
    for rel, name in ((HOOK, "ガード"), (MAIN, "ガードの主の script")):
        t, c = target / rel, canonical / rel
        if not _plain(c):
            return "all", f"正本の{name}を読めない"
        if not _plain(t):
            return "all", f"呼び手の{name}が無いか、 symlink か普通のファイルでない"
        if t.read_bytes() != c.read_bytes():
            return "all", f"呼び手の{name}が正本の{name}と違う"
    return "caller", "呼び手のガードが正本のガードとバイトまで同じ（入口と主の script の組）"


def test_env(kind: str, base: "dict | None" = None) -> dict:
    """回帰テストを流す環境（組の印は受け継がない。 呼び手の設定の件だけなら、 その形の印を渡す）。"""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not k.startswith(("GUARD_TEST_", "_GUARD_TEST_"))}
    if kind == "caller":
        env.update(GUARD_TEST_PART=CALLER_PART, GUARD_TEST_JOBS=CALLER_JOBS)
    return env


def main(argv: "list | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("流せません: 流す回帰テストの道を 1 つ渡してください", file=sys.stderr)
        return 2
    test = Path(args[0])
    target, canonical = os.environ.get("CI_ROOT"), os.environ.get("CANONICAL_ROOT")
    if not target or not canonical:
        print("流せません: CI_ROOT（呼び手の根）と CANONICAL_ROOT（正本の根）を渡してください", file=sys.stderr)
        return 2
    if not _plain(test):
        print("流せません: 回帰テストがありません", file=sys.stderr)
        return 2
    kind, why = scope(Path(target), Path(canonical), os.environ.get("CALLER_REPOSITORY", ""))
    if kind == "caller":
        print(f"ガードの回帰テスト: 呼び手の設定の件だけを流します（{why}。 全部の件は {CANONICAL_SLUG} の検査が正本の"
              "ガードに流します。 #599）", flush=True)
    else:
        print(f"ガードの回帰テスト: 全部の件を流します（{why}）", flush=True)
    code = subprocess.run(["bash", str(test)], env=test_env(kind)).returncode
    return 128 - code if code < 0 else code


if __name__ == "__main__":
    sys.exit(main())
