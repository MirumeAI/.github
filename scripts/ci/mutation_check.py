#!/usr/bin/env python3
"""この Repository の道具の守りを 1 つずつ壊して、 その道具の試験が落ちることを確かめる変異の表（#509）。

形は各 Core の変異の表（Core の `scripts/ci/mutation_check.py`）と同じで、 仕組みは同じ置き場の正本
`mutation_engine.py` を使う。 仕組み自身を壊す行（`mutation_engine.ENGINE_MUTATIONS`）は、 ここでなく
`python scripts/ci/mutation_engine.py self` が流す。

ここに置くのは、 Core が検査の道具の写しを持たなくなって（#406 の段 2）、 Core の表から外れた行:

  ・現場の値の混入の検査（`customer_data_check.py`）の守りを壊す行。 前は両 Core の表が、 Core の写しに当てていた
    （判定側の表の 7 行と、 撮像側の表にだけあった 1 行。 撮像側の表のほかの行は、 判定側の行と同じ壊し方なので、
    判定側の行の形で 1 つにした）

実行（この Repository の CI の段が流す）:
    python scripts/ci/mutation_check.py

リポジトリは変更しない。 一時フォルダへ写して壊す。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import mutation_engine as engine  # noqa: E402

#: (説明, 対象ファイル, 置換前, 置換後, 落ちるべき検査)。 決まりは `mutation_engine.py` の頭の説明と同じ
MUTATIONS = [
    # ---- 現場の値の混入の検査（前は両 Core の表。 #509） ----
    # 壊すのは「現場の値を見つける」「値を出力しない」「追跡ファイルを黙って見落とさない」の守り
    ("混入の検査: 現場の IP（私用の範囲）を拾わない（前は撮像側の表だけにあった行）",
     "scripts/ci/customer_data_check.py",
     "        if _PRIVATE.match(ip):",
     "        if False:",
     "scripts.ci.test_customer_data.ItFindsSiteValuesTest.test_site_values_are_found"),
    ("混入の検査: 対象外の一覧を読み込まない（許可したファイルで落ちる）",
     "scripts/ci/customer_data_check.py",
     "    _ALLOW_CACHE = _allow(ROOT)",
     "    _ALLOW_CACHE = {}",
     "scripts.ci.test_customer_data.TheCommandLineTest.test_the_allow_file_is_read"),
    ("混入の検査: 見つけた IP を種類の文に入れて返す（値が出力に出る）",
     "scripts/ci/customer_data_check.py",
     '            found.add((_line(s, m.start()), "現場の IP らしきもの"))',
     '            found.add((_line(s, m.start()), f"現場の IP らしきもの {ip}"))',
     "scripts.ci.test_customer_data.ItFindsSiteValuesTest.test_the_line_is_reported"),
    ("混入の検査: 出力のファイルの道を伏せない（道の中の IP・シリアルが出る）",
     "scripts/ci/customer_data_check.py",
     '            print(f"  {kind}  file={_shown(rel)}  line={line}")',
     '            print(f"  {kind}  file={rel}  line={line}")',
     "scripts.ci.test_customer_data.TheCommandLineTest.test_found_values_are_not_printed"),
    ("混入の検査: 追跡ファイルの一覧を改行区切りで読む（追跡ファイルを黙って見ない）",
     "scripts/ci/customer_data_check.py",
     '    for args in (["git", "ls-files", "-z"],',
     '    for args in (["git", "ls-files"],',
     "scripts.ci.test_customer_data.TheCommandLineTest.test_every_tracked_path_is_read"),
    ("混入の検査: 重なって見つかった値をまとめずに伏せる（伏せ字の間から欠片が出る）",
     "scripts/ci/customer_data_check.py",
     "        if out and a < out[-1][1]:",
     "        if False:",
     "scripts.ci.test_customer_data.PathsInTheOutputAreRedactedTest.test_overlapping_values_become_one_mark"),
    ("混入の検査: 道を表示できる形に直してから伏せる（制御文字の隣の IP が出る）",
     "scripts/ci/customer_data_check.py",
     '    s = rel.encode("utf-8", "surrogateescape").decode("utf-8", "replace")\n',
     '    s = _printable(rel.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))\n',
     "scripts.ci.test_customer_data.PathsInTheOutputAreRedactedTest.test_values_next_to_underscores_dots_and_controls"),
    ("混入の検査: 引数の誤りに argparse の文を出す（位置の引数へ渡した中身が出る）",
     "scripts/ci/customer_data_check.py",
     '        self.exit(2, "NG: 引数が正しくありません（--help で使い方を見る）\\n")',
     "        self.exit(2, message)",
     "scripts.ci.test_customer_data.TheCommandLineTest.test_argument_errors_do_not_echo_values"),
]

#: 変異の確かめに渡すこの Repository の設定（秒の表は無い。 行が少ないので分けて流さない）
TABLE = engine.Table(rows=tuple(MUTATIONS), root=ROOT, seconds=HERE / engine.SECONDS_NAME)


if __name__ == "__main__":
    sys.exit(engine.main(sys.argv[1:], TABLE))
