#!/usr/bin/env python3
"""標準の置き場と生成物の検査（`standard_layout_check.py`）の試験（#404）。

守ること:
  ・顧客 Repository で、 Pull Request が足したファイルのうち、 生成物の形（PDF・Office の文書・圧縮・モデルの重み）か、
    雛形の根の `.gitignore` と正本の `docs/マニュアル_仕様書/.gitignore`・`docs/技術仕様書/.gitignore`（#436）が外す形の物を
    止める（終了コード 1）。 照らす Repository の `.gitignore` は読まない（技術仕様書の置き場の写しを置く前の案件でも、
    正本の型で照らす）
  ・Pull Request が根に足した、 雛形・顧客案件を作る道具が足す物・決まりが認める物の外の置き場を止める（移る間の前の形の
    置き場も、 新しく足すのは止める）。 雛形の試しの道具のコードの置き場（`experiments/`。 #586）を足しても止めず、 その中に
    足した生成物の形と正本の `.gitignore` が外す形と、 その中だけは画像と数の配列も止める（置き場の外は今どおり止めない）
  ・今ある外れ（基準にある物）は止めずに数える。 基準にある生成物を変えた Pull Request も止めない。 消した物は見ない。
    名前を変えた物は新しい名前で見る。 スキルの `assets/` の物は数えない（例外の一覧）
  ・差は、 基準と HEAD の共通の祖先から（基準が先に進んでも、 基準の側の外れを数えない）。 GitHub の Pull Request の浅い
    merge の commit の checkout では、 基準そのものから
  ・事業の雛形が無い案件（`versions.yaml` の `core_set: machine_vision`）は、 根の並びを数えるだけ（生成物は止める）。 宣言を
    変える Pull Request では緩めない
  ・根の開発の版の固定（`versions.dev.yaml`。 #705）は、 Pull Request が足した物・変えた物（中身と mode）と、 宣言を変えて
    決まりの例外の外にした物を止める（替え方の言葉を出す）。 基準から変えずにある物は止めずに知らせ、 根の置き場の外れに
    数える。 決まりの例外（マシンビジョンの案件。 基準と HEAD の両方の宣言が `core_set: machine_vision`）では止めず、
    宣言を変えて緩めない。 根の外の同じ名前は見ない
  ・顧客 Repository でない木（名前が `customer-` で始まらない）と、 名前が分からない木では照らさない（終了コード 0）。 名前は
    `GITHUB_REPOSITORY`、 無ければ origin の GitHub の URL から読む
  ・基準が無い（Pull Request でない）ときは止めずに数えるだけ。 数は 1 行の JSON で、 名前・道を入れない
  ・基準を読めない・引数の誤り・正本の `.gitignore` が無いときは、 合格と言わない（終了コード 2）
  ・雛形の根の並びと根の `.gitignore` の型が、 道具の持つ物と同じ（雛形を変えたら道具も直す）
  ・再利用 workflow の入力（既定 true）と段の形。 段の命令そのものを、 浅い merge の commit の checkout で流しても照らす

本物の Repository には触れない（一時フォルダに Repository を作って流す）。 顧客の名前は作り物の一般の名前だけを使う。
"""
from __future__ import annotations

import os

# 流す人の環境の GIT_ で始まる変数を外す（受け継いだ GIT_DIR などで、 一時の Repository でなくほかの Repository に効かない
# ように。 MirumeAI/.github#289）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)

import contextlib                                           # noqa: E402
import importlib.util                                       # noqa: E402
import io                                                   # noqa: E402
import json                                                 # noqa: E402
import re                                                   # noqa: E402
import subprocess                                           # noqa: E402
import sys                                                  # noqa: E402
import tempfile                                             # noqa: E402
import textwrap                                             # noqa: E402
import unittest                                             # noqa: E402
from pathlib import Path                                    # noqa: E402
from unittest import mock                                   # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
TOOL = HERE / "standard_layout_check.py"
TEMPLATE = ROOT / "templates" / "customer-project"
REUSABLE = ROOT / ".github" / "workflows" / "basic-checks-reusable.yml"
INPUT = "run-standard-layout-check"
STEP = "- name: 標準の置き場と生成物"
#: 作り物の顧客 Repository とほかの Repository の名前（一般の名前だけ）
CUSTOMER = "MirumeAI/customer-example-part"
OTHER = "MirumeAI/GDM-inspection"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ENV = {k: v for k, v in os.environ.items() if k != "GITHUB_REPOSITORY"}
ENV.update(GIT_ENV)
MV = "schema_version: 4\ncore_set: machine_vision\n"
#: 開発の版の固定（根の名前と、 中身の作り物。 #705）
DEV_PIN = "versions.dev.yaml"
DEV_TEXT = "schema_version: 1\n"
#: 今ある外れ（生成物 1・移る間の前の形の置き場 1・docs/ の 2 段目の外れ 1）と、 決まりが認める物を持つ基準。 決まりが認める物は
#: 機械チェックの対象外の許し（前は開発の版の固定だったが、 main に入れない物になった。 #705）
BASE_FILES = {"README.md": "# 案件\n", "versions.yaml": "schema_version: 3\n", "src/x.py": "X = 1\n",
              "docs/マニュアル_仕様書/README.md": "# 作業場所\n", "docs/old.pdf": "%PDF-1.4\n",
              "plugins/README.md": "# 前の形\n", ".ci-ignore": "# 対象外\n",
              "evaluation/README.md": "# 評価\n"}
COUNT_KEYS = {"schema", "customer", "template", "tracked", "root_entries", "root_outside", "root_transitional",
              "root_allowed", "root_missing", "docs_outside", "generated", "generated_documents", "generated_archives",
              "generated_weights", "generated_experiment_images", "generated_experiment_arrays", "generated_ignored_form",
              "generated_excepted", "pr_checked", "pr_stopped_generated", "pr_stopped_root", "pr_changed_existing"}


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True, text=True, env=ENV)
    return r.stdout.strip()


def put(repo: Path, files: dict, message: str, remove: tuple = ()) -> str:
    """ファイルを書いて（消して）commit し、 commit を返す。 中身が bytes なら、 そのまま書く。"""
    for rel in remove:
        git(repo, "rm", "-q", "-r", rel)
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run_tool(root: Path, *args: str, name: "str | None" = CUSTOMER) -> subprocess.CompletedProcess:
    env = dict(ENV, CI_ROOT=str(root))
    if name is not None:
        env["GITHUB_REPOSITORY"] = name
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], capture_output=True, text=True, env=env,
                          cwd=str(root))


def counts(r: subprocess.CompletedProcess) -> dict:
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("standard-layout-counts: ")]
    if len(lines) != 1:
        raise AssertionError(f"数の行が 1 つではない: {r.stdout}")
    return json.loads(lines[0].split(": ", 1)[1])


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    """基準の main（今ある外れと、 決まりが認める物を持つ）と、 そこから分かれた Pull Request の Branch。"""

    base_files = BASE_FILES

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.base = put(self.repo, dict(self.base_files), "基準")
        git(self.repo, "switch", "-q", "-c", "pr")

    def check(self, *args: str, name: "str | None" = CUSTOMER) -> subprocess.CompletedProcess:
        return run_tool(self.repo, *(args or ("--base-ref", self.base)), name=name)

    def assert_pass(self, r: subprocess.CompletedProcess) -> dict:
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("結果: PASS", r.stdout)
        self.assertNotIn("NG: ", r.stdout)
        return counts(r)

    def assert_fail(self, r: subprocess.CompletedProcess, generated: int, roots: int) -> dict:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"結果: FAIL（Pull Request が足した外れ: 生成物 {generated}・根の置き場 {roots}）", r.stdout)
        c = counts(r)
        self.assertEqual((c["pr_stopped_generated"], c["pr_stopped_root"]), (generated, roots))
        return c


class StoppedTest(Base):
    """Pull Request が足した外れを止める。"""

    def test_a_pr_without_deviations_passes_and_counts_the_existing_ones(self) -> None:
        put(self.repo, {"src/x.py": "X = 2\n", "evaluation/2026-12-17_a.md": "# 記録\n"}, "外れを足さない")
        c = self.assert_pass(self.check())
        self.assertIn(f"基準からの差〔{self.base[:12]} から HEAD〕", self.check().stdout)
        want_missing = len(set(TEMPLATE_ROOT_ON_DISK) | {".claude"}) - 5          # scripts は道具が作らない（#604）
        self.assertEqual(c, {"schema": 1, "customer": True, "template": True, "tracked": 9, "root_entries": 7,
                             "root_outside": 0, "root_transitional": 1, "root_allowed": 1, "root_missing": want_missing,
                             "docs_outside": 1, "generated": 1, "generated_documents": 1, "generated_archives": 0,
                             "generated_weights": 0, "generated_experiment_images": 0,
                             "generated_experiment_arrays": 0, "generated_ignored_form": 0, "generated_excepted": 0,
                             "pr_checked": True, "pr_stopped_generated": 0, "pr_stopped_root": 0,
                             "pr_changed_existing": 0})

    def test_added_generated_files_are_stopped(self) -> None:
        put(self.repo, {"docs/マニュアル_仕様書/原稿/manual.PDF": "x", "release/bundle.tar.gz": "x",
                        "src/model/w.onnx": "x", "tests/data.Xlsx": "x", "src/y.py": "Y = 1\n"}, "生成物")
        r = self.check()
        c = self.assert_fail(r, 4, 0)
        self.assertIn("NG: docs/マニュアル_仕様書/原稿/manual.PDF\n  - 生成物の形（PDF・Office の文書）（Git に入れない。"
                      " 開発の標準の 3 章）\n  - 正本の .gitignore", r.stdout)
        self.assertIn("NG: release/bundle.tar.gz\n  - 生成物の形（圧縮）", r.stdout)
        self.assertIn("NG: src/model/w.onnx\n  - 生成物の形（モデルの重み）", r.stdout)
        self.assertIn("NG: tests/data.Xlsx\n  - 生成物の形（PDF・Office の文書）", r.stdout)
        self.assertNotIn("src/y.py", r.stdout)
        self.assertNotIn("docs/old.pdf", r.stdout, "今ある外れは名前を出さず、 数えるだけ")
        self.assertEqual((c["generated"], c["generated_documents"], c["generated_archives"], c["generated_weights"]),
                         (5, 3, 1, 1))

    def test_files_the_canonical_gitignores_exclude_are_stopped(self) -> None:
        put(self.repo, {"src/__pycache__/x.cpython-310.pyc": "x", "config/.env": "x",
                        "docs/マニュアル_仕様書/素材/images/photo.md": "x", "docs/マニュアル_仕様書/原稿/fig.png": "x",
                        "docs/マニュアル_仕様書/完成版/x.md": "x", "src/case.egg-info/PKG-INFO": "x"}, "外す形")
        r = self.check()
        c = self.assert_fail(r, 6, 0)
        for rel in ("src/__pycache__/x.cpython-310.pyc", "config/.env", "docs/マニュアル_仕様書/素材/images/photo.md",
                    "docs/マニュアル_仕様書/原稿/fig.png", "docs/マニュアル_仕様書/完成版/x.md", "src/case.egg-info/PKG-INFO"):
            self.assertIn(f"NG: {rel}\n  - 正本の .gitignore（雛形の根・納品書類の作業場所・技術仕様書の置き場）が外す形",
                          r.stdout)
        self.assertEqual(c["generated_ignored_form"], 6)

    def test_files_the_tech_spec_gitignore_excludes_are_stopped(self) -> None:
        """社内向けの技術仕様書の置き場（`docs/技術仕様書/`）に足した、 正本の `.gitignore` が外す形の物も止める（#436）。
        正本は許す物を並べる形（すべてを外し、 dir・md・py と、 その `.gitignore` だけを通す）なので、 画像・PDF・Office の
        資料のほか、 yaml・json・txt・sh・svg と、 頭だけ大文字の `.Md`・下の dir の `.gitignore` も止める。 置き場の中のどの
        `素材/images/` も、 下は README.md だけを通し、 戻す dir は 1 段だけ（2026-12-19 の利用者の決定 C）なので、 その下の
        README のほかの md・png と、 `素材/images/<dir>/` の下の dir の README も止める。 dir の下の md・py と、 写しそのもの（案件が置き場を作る Pull Request で足す）は止めない。 案件が写しを置いて
        いなくても、 正本の型で照らす。 置き場の外（`docs/` の直下）には効かない。"""
        added = ("docs/技術仕様書/原稿/fig.png", "docs/技術仕様書/素材/data.yaml", "docs/技術仕様書/素材/値.json",
                 "docs/技術仕様書/メモ.txt", "docs/技術仕様書/道具/build.sh", "docs/技術仕様書/素材/図.svg",
                 "docs/技術仕様書/原稿/混ざり.Md", "docs/技術仕様書/下/.gitignore",
                 "docs/技術仕様書/素材/images/x.md", "docs/技術仕様書/素材/images/manual/説明.md",
                 "docs/技術仕様書/素材/images/manual/a.png", "docs/技術仕様書/素材/images/manual/下/README.md",
                 "docs/技術仕様書/前の版/素材/images/x.md")
        kept = ("docs/技術仕様書/.gitignore", "docs/技術仕様書/README.md", "docs/技術仕様書/原稿/処理.md",
                "docs/技術仕様書/原稿/大文字.MD", "docs/技術仕様書/前の版/原稿/a.md", "docs/技術仕様書/道具/make_figures.py",
                "docs/技術仕様書/素材/images/README.md", "docs/技術仕様書/素材/images/manual/README.md",
                "docs/技術仕様書/前の版/素材/images/README.md", "docs/y.yaml")
        put(self.repo, {rel: "x" for rel in (*added, *kept)}, "技術仕様書の置き場")
        r = self.check()
        c = self.assert_fail(r, len(added), 0)
        for rel in added:
            self.assertIn(f"NG: {rel}\n  - 正本の .gitignore（雛形の根・納品書類の作業場所・技術仕様書の置き場）が外す形",
                          r.stdout)
        for rel in kept:
            self.assertNotIn(f"NG: {rel}\n", r.stdout)
        self.assertEqual(c["generated_ignored_form"], len(added))
        # 技術仕様書の置き場は docs/ の 2 段目の外れでない（外れは今ある docs/old.pdf と、 足した docs/y.yaml の 2 つだけ）
        self.assertEqual(c["docs_outside"], 2)
        # 組み上がった物（PDF・Office の文書）は、 生成物の形と正本の .gitignore の両方で止める
        put(self.repo, {"docs/技術仕様書/完成版/技術仕様書_v1.docx": "x"}, "組み上がった物")
        r = self.check()
        self.assert_fail(r, len(added) + 1, 0)
        self.assertIn("NG: docs/技術仕様書/完成版/技術仕様書_v1.docx\n  - 生成物の形（PDF・Office の文書）（Git に入れない。"
                      " 開発の標準の 3 章）\n  - 正本の .gitignore", r.stdout)

    def test_what_the_canonical_gitignores_keep_passes(self) -> None:
        put(self.repo, {"config/.env.example": "x", "docs/マニュアル_仕様書/素材/images/README.md": "x",
                        "docs/マニュアル_仕様書/素材/images/撮影の一覧.yaml": "x", "docs/マニュアル_仕様書/完成版/README.md": "x",
                        "docs/x.png": "x", "src/build/x.py": "x", "src/static/logo.png": "x"}, "外さない形")
        c = self.assert_pass(self.check())
        self.assertEqual(c["generated_ignored_form"], 0)

    def test_the_target_gitignore_does_not_change_it(self) -> None:
        # 照らす Repository の .gitignore で外す形を戻しても、 正本の形で照らす（Pull Request が外す形を変えて通さない）
        put(self.repo, {".gitignore": "!*.pyc\n!__pycache__/\n", "docs/マニュアル_仕様書/.gitignore": "",
                        "src/__pycache__/a.pyc": "x", "docs/マニュアル_仕様書/原稿/fig.jpg": "x"}, "外す形を戻す")
        self.assert_fail(self.check(), 2, 0)

    def test_new_root_places_are_stopped(self) -> None:
        put(self.repo, {"notes/x.md": "x", "Docs/y.md": "x", "LICENSE": "x", "app/main.py": "x",
                        "plugins/b.py": "x", "deploy/README.md": "x", ".claude/settings.json": "{}",
                        "scripts/ci/test_guard_main.sh": "x", ".ci-imports-allow": "x", ".ci-copy-allow": "x"}, "根")
        r = self.check()
        self.assert_fail(r, 0, 5)
        # scripts は、 前はガードの回帰テストの写しの置き場として通していた。 写しをやめたので、 ほかの外の置き場と同じ（#604）
        for n in ("Docs", "LICENSE", "notes", "scripts"):
            self.assertIn(f"NG: {n}（根に足した、 雛形と決まりの外の置き場。 開発の標準の 1 章）", r.stdout)
        self.assertIn("NG: app（根に足した、 移る間の前の形の置き場（今ある物を移すまで残すだけで、 新しく足さない）", r.stdout)
        for n in ("plugins", "deploy", ".claude", ".ci-imports-allow", ".ci-copy-allow"):
            self.assertNotIn(f"NG: {n}", r.stdout)

    def test_the_experiment_code_place(self) -> None:
        """試しの道具のコードの置き場（`experiments/<Issue 番号>/`。 #586。 MirumeAI/development-docs#1214 の 2026-12-22 の
        利用者の決定 1-a）は、 根に足しても止めない（雛形の根の並びにある）。 その中に足した生成物の形（モデルの重み・PDF と
        Office の文書・圧縮）と、 正本の `.gitignore` が外す形は、 ほかの置き場と同じに止める。 この置き場の下だけは、 画像と
        数の配列も止める（下の dir も。 2026-12-22 の利用者の決定 3-a）。 置き場の外の画像と数の配列は今どおり止めない。"""
        put(self.repo, {"experiments/README.md": "# 試し\n", "experiments/586/README.md": "# 586\n",
                        "experiments/586/run.py": "X = 1\n", "src/static/photo.PNG": "x",
                        "tests/product/data/sample.npy": "x", "evaluation/fig.jpg": "x",
                        "docs/experiments/plot.png": "x", "src/experiments/table.npz": "x"}, "試しのコードと外の画像")
        r = self.check()
        c = self.assert_pass(r)
        self.assertEqual((c["root_outside"], c["generated_experiment_images"], c["generated_experiment_arrays"]),
                         (0, 0, 0))
        put(self.repo, {"experiments/586/best.pt": "x", "experiments/586/model.ONNX": "x",
                        "experiments/586/report.pdf": "x", "experiments/586/out.zip": "x",
                        "experiments/586/__pycache__/run.cpython-310.pyc": "x",
                        "experiments/586/fig.PNG": "x", "experiments/586/out/photo.jpeg": "x",
                        "experiments/586/a.tiff": "x", "experiments/586/b.bmp": "x",
                        "experiments/586/feat.npy": "x", "experiments/586/out/feats.NPZ": "x"}, "試しの出力")
        r = self.check()
        c = self.assert_fail(r, 11, 0)
        for rel, why in (("experiments/586/best.pt", "生成物の形（モデルの重み）"),
                         ("experiments/586/model.ONNX", "生成物の形（モデルの重み）"),
                         ("experiments/586/report.pdf", "生成物の形（PDF・Office の文書）"),
                         ("experiments/586/out.zip", "生成物の形（圧縮）"),
                         ("experiments/586/__pycache__/run.cpython-310.pyc",
                          "正本の .gitignore（雛形の根・納品書類の作業場所・技術仕様書の置き場）が外す形"),
                         ("experiments/586/fig.PNG", "生成物の形（画像。 experiments/ の下）"),
                         ("experiments/586/out/photo.jpeg", "生成物の形（画像。 experiments/ の下）"),
                         ("experiments/586/a.tiff", "生成物の形（画像。 experiments/ の下）"),
                         ("experiments/586/b.bmp", "生成物の形（画像。 experiments/ の下）"),
                         ("experiments/586/feat.npy", "生成物の形（数の配列。 experiments/ の下）"),
                         ("experiments/586/out/feats.NPZ", "生成物の形（数の配列。 experiments/ の下）")):
            self.assertIn(f"NG: {rel}\n  - {why}（Git に入れない。 開発の標準の 3 章）", r.stdout)
        for rel in ("experiments/README.md", "experiments/586/README.md", "experiments/586/run.py", "experiments（",
                    "src/static/photo.PNG", "tests/product/data/sample.npy", "evaluation/fig.jpg",
                    "docs/experiments/plot.png", "src/experiments/table.npz"):
            self.assertNotIn(f"NG: {rel}", r.stdout)
        self.assertEqual((c["generated_experiment_images"], c["generated_experiment_arrays"], c["generated_weights"]),
                         (4, 2, 2))
        self.assertIn("画像。 experiments/ の下 4・数の配列。 experiments/ の下 2", r.stdout)

    def test_a_changed_existing_generated_file_is_counted_not_stopped(self) -> None:
        put(self.repo, {"docs/old.pdf": "%PDF-1.4 作り直した\n"}, "今ある生成物を作り直す")
        r = self.check()
        c = self.assert_pass(r)
        self.assertEqual((c["pr_changed_existing"], c["generated"]), (1, 1))
        self.assertIn("参考: Pull Request が変えた、 基準にある生成物 1", r.stdout)

    def test_a_renamed_generated_file_is_stopped_by_its_new_name(self) -> None:
        git(self.repo, "mv", "docs/old.pdf", "docs/new.pdf")
        put(self.repo, {}, "名前だけを変える")
        r = self.check()
        self.assert_fail(r, 1, 0)
        self.assertIn("NG: docs/new.pdf", r.stdout)
        self.assertNotIn("old.pdf", r.stdout)

    def test_deleted_files_are_not_checked(self) -> None:
        put(self.repo, {}, "今ある外れを消す", remove=("docs/old.pdf", "plugins"))
        c = self.assert_pass(self.check())
        self.assertEqual((c["generated"], c["root_transitional"], c["docs_outside"], c["pr_changed_existing"]),
                         (0, 0, 0, 0))

    def test_skill_assets_are_excepted(self) -> None:
        put(self.repo, {".claude/skills/example-docs/assets/template.docx": "x",
                        ".claude/skills/example-docs/assets/style.dotx": "x"}, "スキルの素材")
        c = self.assert_pass(self.check())
        self.assertEqual((c["generated"], c["generated_excepted"]), (1, 2))
        put(self.repo, {".claude/skills/example-docs/out.docx": "x"}, "assets の外")
        self.assert_fail(self.check(), 1, 0)

    def test_the_base_moving_on_is_not_counted(self) -> None:
        put(self.repo, {"src/y.py": "Y = 1\n"}, "Pull Request")
        git(self.repo, "switch", "-q", "main")
        moved = put(self.repo, {"extra/x.md": "x", "docs/マニュアル_仕様書/完成版/m.pdf": "x"}, "main が進む")
        git(self.repo, "switch", "-q", "pr")
        r = self.check("--base-ref", moved)
        self.assert_pass(r)
        self.assertIn(f"〔{self.base[:12]} から HEAD〕", r.stdout)
        self.assert_pass(self.check("--base-ref", moved[:7]))

    def test_names_that_look_like_pathspec_magic(self) -> None:
        # `:` で始まる名前を git の pathspec の印と読ませない（読ませると git が止まり、 後ろの道を照らせない）
        put(self.repo, {":(icase)x/a.md": "x", "src/__pycache__/b.pyc": "x"}, "印に見える名前")
        r = self.check()
        self.assert_fail(r, 1, 1)
        self.assertIn("NG: src/__pycache__/b.pyc\n  - 正本の .gitignore", r.stdout)
        self.assertIn("NG: :(icase)x（根に足した", r.stdout)

    def test_control_characters_in_names_do_not_make_lines(self) -> None:
        put(self.repo, {"src/a\nNG: x.pdf": "x", "src/b\n結果: PASS.zip": "x"}, "制御文字の名前")
        r = self.check()
        self.assert_fail(r, 2, 0)
        self.assertIn("NG: src/a?NG: x.pdf\n", r.stdout)
        self.assertIn("NG: src/b?結果: PASS.zip", r.stdout)
        self.assertNotIn("\n結果: PASS", r.stdout)
        self.assertNotIn("\nNG: x.pdf", r.stdout)


class NotStoppedTest(Base):
    """止めずに数えるだけの形と、 照らさない形。"""

    def test_without_a_base_it_only_counts(self) -> None:
        put(self.repo, {"src/w.pt": "x", "notes/x.md": "x"}, "基準の無い流し方")
        r = run_tool(self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("基準が無い（Pull Request でない）ので、 Pull Request が足した外れは照らしません", r.stdout)
        self.assertIn("結果: PASS（照らす Pull Request の変更なし）", r.stdout)
        c = counts(r)
        self.assertEqual((c["pr_checked"], c["pr_stopped_generated"], c["pr_stopped_root"], c["pr_changed_existing"]),
                         (False, None, None, None))
        self.assertEqual((c["generated"], c["generated_weights"], c["root_outside"]), (2, 1, 1))

    def test_other_repositories_are_not_checked(self) -> None:
        put(self.repo, {"src/w.pt": "x", "notes/x.md": "x"}, "外れ")
        for name in (OTHER, "MirumeAI/development-docs", "MirumeAI/.github", "MirumeAI/example-customer-x"):
            with self.subTest(name=name):
                r = self.check(name=name)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("顧客 Repository でない（名前が customer- で始まらない）ので、 照らしません", r.stdout)
                self.assertEqual(counts(r), {"schema": 1, "customer": False})
                self.assertNotIn("結果:", r.stdout)
        self.assertEqual(self.check(name="MirumeAI/Customer-Example-Part").returncode, 1, "名前の大文字と小文字を問わない")

    def test_the_name_from_origin(self) -> None:
        put(self.repo, {"src/w.pt": "x"}, "外れ")
        git(self.repo, "remote", "add", "origin", "git@github.com:MirumeAI/customer-example-part.git")
        r = self.check(name=None)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        git(self.repo, "remote", "set-url", "origin", "https://github.com/MirumeAI/GDM-inspection.git")
        self.assertEqual(counts(self.check(name=None)), {"schema": 1, "customer": False})
        # GITHUB_REPOSITORY があれば、 そちらを使う（Required Verification と GitHub の workflow が渡す）
        self.assertEqual(self.check(name=CUSTOMER).returncode, 1)

    def test_without_a_name_it_says_so(self) -> None:
        put(self.repo, {"src/w.pt": "x"}, "外れ")
        r = self.check(name=None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Repository の名前が分からない（GITHUB_REPOSITORY も origin の GitHub の URL も無い）ので、 照らしません",
                      r.stdout)
        self.assertEqual(counts(r), {"schema": 1, "customer": None})

    def test_the_counts_line_has_only_numbers(self) -> None:
        put(self.repo, {"src/w.pt": "x", "notes/a.md": "x"}, "外れ")
        r = self.check()
        line = [ln for ln in r.stdout.splitlines() if ln.startswith("standard-layout-counts: ")]
        self.assertEqual(len(line), 1)
        c = json.loads(line[0][len("standard-layout-counts: "):])
        self.assertEqual(set(c), COUNT_KEYS)
        self.assertEqual(c["schema"], 1)
        for k, v in c.items():
            with self.subTest(key=k):
                self.assertTrue(v is None or isinstance(v, (bool, int)), (k, v))
        for word in ("notes", "w.pt", "plugins", "old.pdf", "customer-", "example"):
            self.assertNotIn(word, line[0])


class MachineVisionTest(Base):
    """事業の雛形が無い案件（`versions.yaml` の `core_set: machine_vision`）は、 根の並びを数えるだけ。"""

    base_files = dict(BASE_FILES, **{"versions.yaml": MV})

    def test_root_places_are_only_counted(self) -> None:
        put(self.repo, {"releases/x.md": "x", "src/y.py": "x"}, "根の置き場")
        r = self.check()
        c = self.assert_pass(r)
        self.assertIn("事業の雛形: なし（versions.yaml の core_set が machine_vision〔マシンビジョン〕", r.stdout)
        self.assertEqual((c["template"], c["root_entries"], c["root_outside"], c["root_transitional"],
                          c["root_allowed"], c["root_missing"]), (False, 8, None, None, None, None))
        self.assertIn("今ある外れ（HEAD の木。 数えるだけで止めません）: 根の置き場 8・", r.stdout)

    def test_generated_files_are_still_stopped(self) -> None:
        put(self.repo, {"releases/x.pdf": "x"}, "生成物")
        self.assert_fail(self.check(), 1, 0)

    def test_the_declaration_in_quotes_and_with_a_note(self) -> None:
        put(self.repo, {"versions.yaml": "schema_version: 4\ncore_set: \"machine_vision\"  # 組\n", "x/y": "x"}, "宣言")
        self.assert_pass(self.check())


class DeclarationTest(Base):
    """宣言を変えて照らしを緩めない。"""

    def test_switching_to_a_set_without_a_template_does_not_relax_the_pr(self) -> None:
        put(self.repo, {"versions.yaml": MV, "releases/x.md": "x"}, "組を変える")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn("事業の雛形: あり", r.stdout)
        # 基準の無い流し方（main の数え）では、 HEAD の宣言で数える
        self.assertFalse(counts(run_tool(self.repo))["template"])

    def test_unknown_or_ambiguous_sets_keep_the_template(self) -> None:
        for text in ("schema_version: 4\ncore_set: inspection\n", "schema_version: 4\ncore_set: other\n",
                     "core_set: machine_vision\ncore_set: inspection\n", "  core_set: machine_vision\n"):
            with self.subTest(text=text):
                git(self.repo, "switch", "-q", "main")
                git(self.repo, "branch", "-q", "-D", "pr")
                git(self.repo, "switch", "-q", "-c", "pr")
                put(self.repo, {"versions.yaml": text}, "宣言")
                self.assertTrue(counts(run_tool(self.repo))["template"])


#: 開発の版の固定を止めた行（理由の前まで）と替え方
DEV_NG = f"NG: {DEV_PIN}（根の開発の版の固定。 "
DEV_HOW = "顧客 Repository の main に入れず、 試す Issue の作業ツリーだけで使う〔この Pull Request から外す〕"
DEV_KEPT = f"参考: 根の開発の版の固定（{DEV_PIN}）が基準からあります（今ある外れなので止めません。"
DEV_EXCEPTED = f"根の開発の版の固定（{DEV_PIN}）: あり。 決まりの例外（versions.yaml の core_set が machine_vision"


class DevPinTest(Base):
    """根の開発の版の固定（`versions.dev.yaml`）を、 顧客 Repository の main に入れない（#705）。 基準には無い。"""

    def test_an_added_dev_pin_is_stopped(self) -> None:
        put(self.repo, {DEV_PIN: DEV_TEXT, "src/y.py": "Y = 1\n"}, "開発の版の固定を足す")
        r = self.check()
        c = self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が足した。 {DEV_HOW}。 development-docs の"
                      " 03_customer_development/customer_specific_development.md の「開発中の固定」）", r.stdout)
        self.assertEqual(r.stdout.count("NG: "), 1, "根の置き場の照らしと 2 度数えない")
        self.assertEqual((c["root_outside"], c["root_allowed"]), (1, 1), "決まりが認める物でなく、 外れに数える")

    def test_a_dev_pin_folder_or_link_is_stopped_too(self) -> None:
        put(self.repo, {f"{DEV_PIN}/a.yaml": DEV_TEXT}, "置き場の形")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が足した。", r.stdout)
        git(self.repo, "rm", "-q", "-r", DEV_PIN)
        os.symlink("versions.yaml", self.repo / DEV_PIN)
        put(self.repo, {}, "リンクの形")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が足した。", r.stdout)

    def test_the_same_name_outside_the_root_is_not_this_check(self) -> None:
        put(self.repo, {f"dev/{DEV_PIN}": DEV_TEXT, f"evaluation/{DEV_PIN}": DEV_TEXT}, "根の外")
        r = self.check()
        self.assert_pass(r)
        self.assertNotIn(DEV_PIN, r.stdout)

    def test_switching_to_the_exception_set_does_not_relax_the_pr(self) -> None:
        put(self.repo, {"versions.yaml": MV, DEV_PIN: DEV_TEXT}, "組を変えて開発の版の固定を足す")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が足した。", r.stdout)
        self.assertNotIn(DEV_EXCEPTED, r.stdout)


class DevPinExistingTest(Base):
    """基準に今ある根の開発の版の固定（外観検査の組）は、 止めずに知らせて数える。 足した・変えた物は止める（#705）。"""

    base_files = dict(BASE_FILES, **{DEV_PIN: DEV_TEXT})

    def test_an_unchanged_one_is_counted_not_stopped(self) -> None:
        put(self.repo, {"src/y.py": "Y = 1\n"}, "触らない")
        r = self.check()
        c = self.assert_pass(r)
        self.assertIn(DEV_KEPT, r.stdout)
        self.assertEqual(c["root_outside"], 1)
        # 基準の無い流し方（main の数え）でも知らせる
        r = run_tool(self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"参考: 根の開発の版の固定（{DEV_PIN}）があります（今ある外れなので止めません。", r.stdout)

    def test_a_changed_one_is_stopped(self) -> None:
        put(self.repo, {DEV_PIN: DEV_TEXT + "# 変える\n"}, "中身を変える")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が変えた。 {DEV_HOW}。", r.stdout)
        self.assertNotIn(DEV_KEPT, r.stdout)

    def test_a_mode_change_is_stopped(self) -> None:
        git(self.repo, "update-index", "--chmod=+x", DEV_PIN)
        git(self.repo, "commit", "-q", "-m", "mode を変える")
        r = self.check()
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が変えた。", r.stdout)

    def test_removing_it_passes(self) -> None:
        put(self.repo, {}, "外す", remove=(DEV_PIN,))
        r = self.check()
        c = self.assert_pass(r)
        self.assertNotIn(DEV_PIN, r.stdout)
        self.assertEqual(c["root_outside"], 0)


class DevPinMachineVisionTest(Base):
    """決まりの例外（マシンビジョンの案件。 基準と HEAD の両方の宣言が `core_set: machine_vision`）は止めない。 宣言を変えて
    例外の外にした物は止める（#705）。"""

    base_files = dict(BASE_FILES, **{"versions.yaml": MV, DEV_PIN: DEV_TEXT})

    def from_new_base(self, remove: tuple) -> str:
        """main に、 remove の物を外した基準を作り、 そこから分かれた Pull Request の Branch に移る。 基準を返す。"""
        git(self.repo, "switch", "-q", "main")
        base = put(self.repo, {}, "基準を変える", remove=remove)
        git(self.repo, "switch", "-q", "-c", "pr-from-new-base")
        return base

    def test_changing_passes(self) -> None:
        put(self.repo, {DEV_PIN: DEV_TEXT + "# 変える\n"}, "中身を変える")
        r = self.check()
        self.assert_pass(r)
        self.assertIn(DEV_EXCEPTED, r.stdout)
        # 基準の無い流し方（main の数え）でも、 HEAD の宣言で例外と知らせる
        self.assertIn(DEV_EXCEPTED, run_tool(self.repo).stdout)

    def test_adding_passes(self) -> None:
        base = self.from_new_base((DEV_PIN,))
        put(self.repo, {DEV_PIN: DEV_TEXT}, "開発の版の固定を足す")
        r = self.check("--base-ref", base)
        self.assert_pass(r)
        self.assertIn(f"〔{base[:12]} から HEAD〕", r.stdout)
        self.assertIn(DEV_EXCEPTED, r.stdout)

    def test_switching_away_from_the_set_is_stopped(self) -> None:
        put(self.repo, {"versions.yaml": "schema_version: 3\n"}, "組を外観検査に変える")
        r = self.check()
        c = self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}基準では決まりの例外の組の物だったが、 Pull Request が versions.yaml の宣言を変えて"
                      f"例外の外にした。 {DEV_HOW}。", r.stdout)
        self.assertNotIn(DEV_EXCEPTED, r.stdout)
        self.assertEqual(c["pr_stopped_root"], 1)

    def test_a_base_without_versions_yaml_uses_the_head_declaration(self) -> None:
        # 基準に versions.yaml が無い（宣言が無かった）ときは、 HEAD の宣言で決める（`has_template` と同じ読み方）
        bare = self.from_new_base(("versions.yaml", DEV_PIN))
        put(self.repo, {"versions.yaml": MV, DEV_PIN: DEV_TEXT}, "宣言と開発の版の固定を足す")
        r = self.check("--base-ref", bare)
        self.assert_pass(r)
        self.assertIn(DEV_EXCEPTED, r.stdout)
        # 外観検査の組を宣言したら止める
        put(self.repo, {"versions.yaml": "schema_version: 3\n"}, "外観検査の組")
        r = self.check("--base-ref", bare)
        self.assert_fail(r, 0, 1)
        self.assertIn(f"{DEV_NG}Pull Request が足した。", r.stdout)


class CannotCheckTest(Base):
    """照らせないときは、 合格と言わない（終了コード 2）。"""

    def test_wrong_arguments(self) -> None:
        for args in (("--base-ref",), ("--base-ref", "main"), ("--base-ref", "-x"), ("--base-ref", self.base, "x"),
                     ("--all",), ("--bogus",), (self.base,)):
            with self.subTest(args=args):
                r = run_tool(self.repo, *args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("使い方: standard_layout_check.py", r.stderr)
                self.assertNotIn("結果:", r.stdout)

    def test_a_base_it_cannot_read(self) -> None:
        r = run_tool(self.repo, "--base-ref", "0" * 40)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("照らせません: 基準の commit を読めません", r.stderr)
        self.assertNotIn("結果:", r.stdout)

    def test_outside_git(self) -> None:
        plain = self.tmp / "plain"
        plain.mkdir()
        for args in ((), ("--base-ref", self.base)):
            with self.subTest(args=args):
                r = run_tool(plain, *args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("照らせません", r.stderr)

    def test_without_the_canonical_gitignore(self) -> None:
        for attr, what in (("DOCS_GITIGNORE", "照らせません: 正本の納品書類の作業場所の .gitignore がありません"
                                              "（docs/マニュアル_仕様書/.gitignore）"),
                           ("TECH_GITIGNORE", "照らせません: 正本の社内向けの技術仕様書の置き場の .gitignore がありません"
                                              "（docs/技術仕様書/.gitignore）")):
            with self.subTest(attr=attr):
                mod = load(f"_standard_layout_without_{attr.lower()}", TOOL)
                setattr(mod, attr, self.tmp / "missing" / ".gitignore")
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.dict(os.environ, {"CI_ROOT": str(self.repo), "GITHUB_REPOSITORY": CUSTOMER}), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = mod.main(["--base-ref", self.base])
                self.assertEqual(rc, 2)
                self.assertIn(what, err.getvalue())
                self.assertNotIn("結果:", out.getvalue())


TEMPLATE_ROOT_ON_DISK = sorted(os.listdir(TEMPLATE))


class SameAsTheTemplateTest(unittest.TestCase):
    """道具の持つ雛形の並びと型が、 雛形と同じ（雛形は実行のときに読まないので、 ここで比べる）。 顧客案件を作る道具が足す
    物の根と、 作った最初の中身に外れが無いことは、 その道具の試験（`test_new_customer_repo.py` の TheStandardLayoutTest）が
    照らす（ここから、 正本の検査が読まない物〔`gate_record.CANON_NOT_READ`〕の道具を import しない）。"""

    def setUp(self) -> None:
        self.mod = load("_standard_layout_same", TOOL)

    def test_the_root_of_the_template(self) -> None:
        self.assertEqual(set(self.mod.TEMPLATE_ROOT), set(TEMPLATE_ROOT_ON_DISK))

    def test_the_patterns_of_the_root_gitignore(self) -> None:
        lines = (TEMPLATE / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(self.mod.TEMPLATE_IGNORE, tuple(ln for ln in lines if ln.strip() and not ln.startswith("#")))

    def test_the_canonical_docs_gitignore_is_read_from_this_repository(self) -> None:
        self.assertEqual(self.mod.DOCS_GITIGNORE, ROOT / "docs" / "マニュアル_仕様書" / ".gitignore")
        self.assertTrue(self.mod.DOCS_GITIGNORE.is_file())
        # 社内向けの技術仕様書の置き場の正本も（#436）。 置き場の名前は `docs/` の 2 段目の置き場の 1 つ
        self.assertEqual(self.mod.TECH_GITIGNORE, ROOT / "docs" / "技術仕様書" / ".gitignore")
        self.assertTrue(self.mod.TECH_GITIGNORE.is_file())
        self.assertIn(Path(self.mod.TECH_GITIGNORE_REL).parent.name, self.mod.DOCS_PLACES)


def _step(text: str) -> str:
    """再利用 workflow の、 この検査の段（次の段の前まで）。"""
    at = text.index(STEP)
    nxt = text.find("\n      - name:", at + 1)
    return text[at:] if nxt < 0 else text[at:nxt]


def _run_block(step: str) -> str:
    """段の `run: |` の中身（字下げを外した shell の命令）。"""
    return textwrap.dedent(step.split("run: |\n", 1)[1]).rstrip("\n") + "\n"


class ItIsWiredIntoTheReusableWorkflowTest(unittest.TestCase):
    """再利用 workflow の入力（既定 true。 顧客 Repository でない Repository では照らす物が無い。 止めるときは呼び出し側が
    false を渡す）と、 段の形。"""

    def setUp(self) -> None:
        self.text = REUSABLE.read_text(encoding="utf-8")

    def test_the_input_is_on_by_default(self) -> None:
        m = re.search(rf"^      {INPUT}:\n((?:        .*\n)+)", self.text, re.M)
        self.assertIsNotNone(m, f"入力 {INPUT} の宣言")
        block = m.group(1)
        self.assertIn("        type: boolean\n", block)
        self.assertIn("        required: false\n", block)
        self.assertIn("        default: true\n", block)

    def test_the_step(self) -> None:
        step = _step(self.text)
        self.assertIn(f"if: ${{{{ inputs.{INPUT} }}}}", step)
        self.assertIn("CI_ROOT: ${{ github.workspace }}/target", step)
        self.assertIn("BASE_SHA: ${{ github.event.pull_request.base.sha }}", step)
        self.assertNotIn("GITHUB_REPOSITORY", step, "Repository の名前は、 GitHub と Required Verification が渡す物を使う")
        run = step.split("run: |", 1)[1]
        self.assertNotIn("${{", run, "式を run の中に書かない（環境変数で渡す）")
        self.assertIn('python validators/scripts/ci/standard_layout_check.py --base-ref "$BASE_SHA"', run)
        self.assertLess(run.index('cat-file -e "$BASE_SHA^{commit}"'), run.index('git -C "$CI_ROOT" fetch'))
        self.assertEqual(run.count("fetch"), 1)
        self.assertEqual(self.text.count(f"inputs.{INPUT}"), 1)

    def test_the_step_comes_before_the_guard_test(self) -> None:
        # 呼び出し側の hook を流す段（ガードの回帰テスト）より前（hook は Pull Request の中身なので、 その後の段は書き換えられた
        # 環境で動きうる）
        self.assertLess(self.text.index(STEP), self.text.index("- name: guard-main.sh の回帰テスト"))


class TheStepOnAShallowMergeCheckoutTest(unittest.TestCase):
    """段の命令そのものを、 GitHub の Pull Request の checkout の形（merge の commit 1 つだけの浅い clone）で流す。 基準を取り、
    基準からの差（Pull Request の差）だけを止める。 Required Verification の形（head の深い clone）は StoppedTest。"""

    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.origin = self.tmp / "origin"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        git(self.origin, "config", "uploadpack.allowReachableSHA1InWant", "true")
        self.base = put(self.origin, dict(BASE_FILES), "基準")
        self.ws = self.tmp / "ws"
        self.ws.mkdir()
        os.symlink(ROOT, self.ws / "validators")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        os.symlink(sys.executable, self.bin / "python")
        self.script = _run_block(_step(REUSABLE.read_text(encoding="utf-8")))

    def merge_checkout(self, files: dict) -> Path:
        """Pull Request の Branch に files を足し、 外れを足して進んだ基準と合わせた merge の commit を、 浅い clone で取り出す。"""
        git(self.origin, "switch", "-q", "-c", "pr", self.base)
        put(self.origin, files, "Pull Request")
        git(self.origin, "switch", "-q", "main")
        put(self.origin, {"extra/m.pdf": "x"}, "main が進む（外れを足す）")
        git(self.origin, "switch", "-q", "-c", "merge")
        git(self.origin, "merge", "-q", "--no-ff", "-m", "merge", "pr")
        git(self.origin, "switch", "-q", "main")
        target = self.ws / "target"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "merge", self.origin.as_uri(), str(target)],
                       check=True, capture_output=True, env=ENV)
        return target

    def run_step(self, base: str, name: str = CUSTOMER) -> subprocess.CompletedProcess:
        env = dict(ENV, CI_ROOT=str(self.ws / "target"), BASE_SHA=base, GITHUB_REPOSITORY=name,
                   PATH=str(self.bin) + os.pathsep + os.environ.get("PATH", ""))
        return subprocess.run(["bash", "-e", "-c", self.script], cwd=str(self.ws), capture_output=True, text=True,
                              env=env)

    def test_it_takes_the_base_and_stops_only_the_pr(self) -> None:
        target = self.merge_checkout({"docs/マニュアル_仕様書/完成版/x.docx": "x", "notes/a.md": "x"})
        base = git(self.origin, "rev-parse", "main")
        self.assertNotEqual(subprocess.run(["git", "-C", str(target), "cat-file", "-e", f"{base}^{{commit}}"],
                                           capture_output=True, env=ENV).returncode, 0, "基準が初めから手元にある")
        r = self.run_step(base)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"〔{base[:12]} から HEAD〕", r.stdout, "浅い clone では共通の祖先を読めないので、 基準そのものから")
        self.assertIn("NG: docs/マニュアル_仕様書/完成版/x.docx", r.stdout)
        self.assertIn("NG: notes（根に足した", r.stdout)
        self.assertNotIn("extra", r.stdout.split("今ある外れ")[0], "基準の側で足した外れは止めない")
        self.assertIn("結果: FAIL（Pull Request が足した外れ: 生成物 1・根の置き場 1）", r.stdout)

    def test_a_pr_without_deviations_passes(self) -> None:
        self.merge_checkout({"src/y.py": "Y = 1\n"})
        r = self.run_step(git(self.origin, "rev-parse", "main"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("結果: PASS", r.stdout)
        self.assertEqual(counts(r)["generated"], 2)

    def test_other_repositories_pass(self) -> None:
        self.merge_checkout({"notes/a.pdf": "x"})
        r = self.run_step(git(self.origin, "rev-parse", "main"), name=OTHER)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("顧客 Repository でない", r.stdout)

    def test_without_a_base_it_does_not_stop(self) -> None:
        self.merge_checkout({"notes/a.pdf": "x"})
        r = self.run_step("")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Pull Request が足した外れは照らしません", r.stdout)

    def test_a_base_it_cannot_take(self) -> None:
        self.merge_checkout({"src/y.py": "Y = 1\n"})
        r = self.run_step("0" * 40)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("基準の commit を取れませんでした", r.stdout)
        self.assertIn("照らせません: 基準の commit を読めません", r.stderr)


if __name__ == "__main__":
    unittest.main()
