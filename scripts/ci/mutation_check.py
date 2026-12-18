#!/usr/bin/env python3
"""この Repository の道具の守りを 1 つずつ壊して、 その道具の試験が落ちることを確かめる変異の表（#509）。

形は各 Core の変異の表（Core の `scripts/ci/mutation_check.py`）と同じで、 仕組みは同じ置き場の正本
`mutation_engine.py` を使う。 仕組み自身を壊す行（`mutation_engine.ENGINE_MUTATIONS`）は、 ここでなく
`python scripts/ci/mutation_engine.py self` が流す。

ここに置くのは、 次の行:

  ・Core が検査の道具の写しを持たなくなって（#406 の段 2）、 Core の表から外れた、 現場の値の混入の検査
    （`customer_data_check.py`）の守りを壊す行。 前は両 Core の表が、 Core の写しに当てていた（判定側の表の 7 行と、
    撮像側の表にだけあった 1 行。 撮像側の表のほかの行は、 判定側の行と同じ壊し方なので、 判定側の行の形で 1 つにした）
  ・開発の venv の道具（`dev/make_venvs.py`）の、 管理者の試しの venv（--try）と組の作業ツリーの守りを壊す行（#470）と、
    組の venv を配布物から入れる形（--release）の守りを壊す行（#520）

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
    # ---- 開発の venv の道具の試しの venv（--try）と組の作業ツリー（#470） ----
    # 壊すのは「照らせない試しの束を置かない・入れない」「置いた物を書き換えない」「作る直前に照らし直す」「Core を hash で
    # 配布物から入れる」「入れた後に置いた wheel を指すか照らす」「組の印から照らせないと止める（#318）」「.venvs/src/ に作業ツリーを
    # 新しく作らない（決定 6-A）」の守り。 試験は dev/test_make_venvs.py（偽の束と命令。 pip を流さない）
    ("venv の道具: 試しの束の SHA256SUMS の sha256 を --try-sums の錨と照らさない",
     "dev/make_venvs.py",
     "    if anchor is not None and digest != anchor[0]:",
     "    if False:",
     "dev.test_make_venvs.TrialChecks.test_the_anchor_is_checked"),
    ("venv の道具: 束の中の SHA256SUMS に載っていないファイルを通す",
     "dev/make_venvs.py",
     "        if path.is_file() and rel not in unlisted and rel not in listed:",
     "        if False:",
     "dev.test_make_venvs.TrialChecks.test_the_listing_is_checked"),
    ("venv の道具: 束の中のリンクを断らない",
     "dev/make_venvs.py",
     '            raise Stop(f"{what}にリンクがあります: {path.relative_to(release).as_posix()}（{release}）")',
     "            pass",
     "dev.test_make_venvs.TrialChecks.test_the_listing_is_checked"),
    ("venv の道具: release.json のある束を試しの束として受ける",
     "dev/make_venvs.py",
     '    if "release.json" in listed or os.path.lexists(bundle / "release.json"):',
     "    if False:",
     "dev.test_make_venvs.TrialChecks.test_the_listing_is_checked"),
    ("venv の道具: try.json の commit を開発の版の commit と照らさない",
     "dev/make_venvs.py",
     '    if rec.get("commit") != pin or bundle.name != f"{core}-{pin[:12]}":',
     "    if False:",
     "dev.test_make_venvs.TrialChecks.test_the_record_is_checked"),
    ("venv の道具: try.json の形の版の真偽（true）を 1 として受ける",
     "dev/make_venvs.py",
     '    if type(rec.get("schema_version")) is not int or rec["schema_version"] != TRY_SCHEMA:',
     '    if rec.get("schema_version") != TRY_SCHEMA:',
     "dev.test_make_venvs.TrialChecks.test_the_record_is_checked"),
    ("venv の道具: 試しの束の wheelhouse/ に記録の wheel のほかの物があっても通す",
     "dev/make_venvs.py",
     "    if (house.is_symlink() or not house.is_dir() or sorted(p.name for p in house.iterdir()) != [wheel]",
     "    if (house.is_symlink() or not house.is_dir() or wheel not in sorted(p.name for p in house.iterdir())",
     "dev.test_make_venvs.TrialChecks.test_the_record_is_checked"),
    ("venv の道具: Nuitka で組んだ印（build.compiled が true）の束を受ける",
     "dev/make_venvs.py",
     '    if not isinstance(build, dict) or build.get("compiled") is not False:',
     "    if not isinstance(build, dict):",
     "dev.test_make_venvs.TrialChecks.test_the_record_is_checked"),
    ("venv の道具: try.json の gdm_lock を束の lock と照らさない",
     "dev/make_venvs.py",
     '        if rec.get("gdm_lock") != lock:',
     "        if False:",
     "dev.test_make_venvs.TrialChecks.test_the_record_is_checked"),
    ("venv の道具: 祖先の束の SHA256SUMS の sha256 を try.json の base と照らさない",
     "dev/make_venvs.py",
     '    if digest != base["sha256sums_sha256"]:',
     "    if False:",
     "dev.test_make_venvs.TrialChecks.test_the_base_is_checked"),
    ("venv の道具: 祖先の束の release.json の commit を try.json の base と照らさない",
     "dev/make_venvs.py",
     '    if data["tag"] != base["tag"] or data["commit"] != base["commit"]:',
     '    if data["tag"] != base["tag"]:',
     "dev.test_make_venvs.TrialChecks.test_the_base_is_checked"),
    ("venv の道具: 使う PDM の束の SHA256SUMS の sha256 を撮像側の lock と照らさない（組合せ）",
     "dev/make_venvs.py",
     '    if (data["tag"] != lock["tag"] or digest != lock["sha256sums_sha256"]',
     '    if (data["tag"] != lock["tag"]',
     "dev.test_make_venvs.TrialChecks.test_the_combination_is_checked dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: Release していない commit に --try-sums が無くても試しの束を探す",
     "dev/make_venvs.py",
     '    if anchor is None:\n        raise Stop(f"{SAY[key]}の開発の版',
     '    if False:\n        raise Stop(f"{SAY[key]}の開発の版',
     "dev.test_make_venvs.TrialChecks.test_the_arguments_are_checked"),
    ("venv の道具: 置いた試しの束があっても --try-from の束を写しに行く（置いた物を照らさない）",
     "dev/make_venvs.py",
     "    if os.path.lexists(top / name):",
     "    if False:",
     "dev.test_make_venvs.TrialMain.test_a_placed_bundle_is_never_rewritten"),
    ("venv の道具: 写した試しの束を錨で照らし直さない",
     "dev/make_venvs.py",
     '        again, _ = check_try(dest, key, side["pin"], side["anchor"])',
     "        again = rec",
     "dev.test_make_venvs.TrialMain.test_the_copy_is_checked_again"),
    ("venv の道具: 試しの venv を作る直前に束を照らし直さない",
     "dev/make_venvs.py",
     "            p = again()                    # venv を作る直前（消す前）に、 置いた所から全部を照らし直す",
     "            pass",
     "dev.test_make_venvs.TrialMain.test_it_rechecks_right_before_making dev.test_make_venvs.ReleaseGroup.test_it_rechecks_right_before_making"),
    ("venv の道具: 試しの束の Core の wheel を hash で照らさずに入れる",
     "dev/make_venvs.py",
     '    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps", "-r", str(lock)]',
     '    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--no-deps", "-r", str(lock)]',
     "dev.test_make_venvs.TrialMain.test_makes_from_a_try_bundle_and_a_release"),
    ("venv の道具: 入れた Core の direct_url.json が置いた wheel を指すかを照らさない",
     "dev/make_venvs.py",
     '        if not isinstance(direct, dict) or direct.get("url") != want or not isinstance(info, dict) \\',
     "        if not isinstance(direct, dict) \\",
     "dev.test_make_venvs.TrialMain.test_the_installed_cores_are_checked"),
    ("venv の道具: 組の venv に印が無くても試しを作る（#318）",
     "dev/make_venvs.py",
     '        if venv.is_symlink() or not mark.is_file():\n            raise Stop(f"組の .venvs/{name} に、',
     '        if False:\n            raise Stop(f"組の .venvs/{name} に、',
     "dev.test_make_venvs.TrialMain.test_group_marks_are_checked"),
    ("venv の道具: 組の Core の作業ツリーが無くても止めない（決定 6-A）",
     "dev/make_venvs.py",
     "        if missing and not opts.check:",
     "        if False:",
     "dev.test_make_venvs.GroupTrees.test_a_missing_tree_is_not_made"),
    # ---- 開発の venv の道具の組の venv を配布物から入れる形（--release。 #520） ----
    # 壊すのは「versions.yaml の値が無ければ入れない」「versions.yaml の行を起動の土台の形で照らす（#538）」「束と本体の wheel を
    # versions.yaml の値と照らす」「印に配布物から入れた組と書く」「作業ツリーから入れた組から移る前に人に聞くよう言って止まる」
    # 「配布物から入れた組を作業ツリーの形へ戻さない」
    # 「組の 2 つの venv の入れ方をそろえる」の守り。 束の組合せと作る直前の照らし直しは、 上の試しの行が両方の試験で照らす
    ("venv の道具: --release で versions.yaml の sha256sums_sha256・wheel_sha256 が無くても入れる",
     "dev/make_venvs.py",
     "            if not HEX64.fullmatch(sel[f]):",
     "            if False:",
     "dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: --release で versions.yaml の行を撮像側の Core の起動の土台の形で照らさない（#538）",
     "dev/make_venvs.py",
     "    launch_lines(path)\n",
     "\n",
     "dev.test_make_venvs.ReleaseGroup.test_the_lines_are_read_as_the_launch_base_reads_them"),
    ("venv の道具: --release で束の release.json の commit を versions.yaml と照らさない",
     "dev/make_venvs.py",
     '    if data["tag"] != sel["tag"] or data["commit"] != sel["commit"]:',
     '    if data["tag"] != sel["tag"]:',
     "dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: --release で束の SHA256SUMS の sha256 を versions.yaml の sha256sums_sha256 と照らさない",
     "dev/make_venvs.py",
     '    if digest != sel["sha256sums_sha256"]:',
     "    if False:",
     "dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: --release で本体の wheel の sha256 を versions.yaml の wheel_sha256 と照らさない",
     "dev/make_venvs.py",
     ' or sha256_file(path) != sel["wheel_sha256"]\n',
     "\n",
     "dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: --release で束の release.json の wheel_sha256 を versions.yaml の wheel_sha256 と照らさない",
     "dev/make_venvs.py",
     '            or data.get("wheel_sha256") != sel["wheel_sha256"]):',
     "            ):",
     "dev.test_make_venvs.ReleaseGroup.test_the_releases_are_checked"),
    ("venv の道具: --release の組の印に、 配布物から入れた組（install: release）と書かない",
     "dev/make_venvs.py",
     ' INSTALL_KEY: RELEASE_INSTALL,\n',
     "\n",
     "dev.test_make_venvs.ReleaseGroup.test_makes_the_group_from_the_releases"),
    ("venv の道具: 作業ツリーから入れた組を --release で見つけても、 移り方（人に聞く）を言わない",
     "dev/make_venvs.py",
     "            if name in moving:",
     "            if False:",
     "dev.test_make_venvs.ReleaseGroup.test_the_group_of_worktrees_says_how_to_move"),
    ("venv の道具: 配布物から入れた組を、 --release なしで作業ツリーの形の道へ流す",
     "dev/make_venvs.py",
     "        if moved:",
     "        if False:",
     "dev.test_make_venvs.ReleaseGroup.test_a_moved_group_is_not_turned_back"),
    ("venv の道具: --release --only で、 もう片方の組の venv が作業ツリーの形でも止めない",
     "dev/make_venvs.py",
     '        if other not in only and release_marked(p["venvs"] / other) is False:',
     "        if False:",
     "dev.test_make_venvs.ReleaseGroup.test_both_venvs_of_the_group_have_one_form"),
]

#: 変異の確かめに渡すこの Repository の設定（秒の表は無い。 行が少ないので分けて流さない）
TABLE = engine.Table(rows=tuple(MUTATIONS), root=ROOT, seconds=HERE / engine.SECONDS_NAME)


if __name__ == "__main__":
    sys.exit(engine.main(sys.argv[1:], TABLE))
