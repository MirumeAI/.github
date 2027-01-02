#!/usr/bin/env python3
"""`new_customer_repo.py` が、 手作業で漏れていたものを漏らさないことを確かめる。

**ネットワークを使わない。** `gh` は差し替える。 Organization を叩くと、
権限や状態で結果が変わり、 テストが信用できなくなる（org_audit と同じ）。

確かめること:

  ・作った最初の中身が、 新しい Repository の最初の CI（再利用 workflow と
    同じ検査）を通る。 雛形と正本のどちらかが崩れると、 そこで落ちる
  ・計画の表示と `--check` は書き込まない
  ・Claude Code の中からは `--apply` できない（D5）
  ・main へ直接入れない（Branch を作り、 Pull Request にする）
  ・Repository を作る要求に、 分類の値を入れる（明示の値を要する分類があると、
    GitHub は値の無い要求を断る。 #179）
  ・照合の対象のうち、 顧客案件へ写さないものには理由がある
  ・案件の題名と案件の名前（Core が案件を引く鍵）を、 README・CLAUDE.md・開発の設定の
    ファイルの名前の所に分けて入れる（#181）。 製品のパッケージの Python の名前を、 中身と
    道 `src/<パッケージ>/` に入れる（#216）
  ・作った Repository の製品のパッケージの試験（workflow の `product` の job）が通る。 雛形の起動の命令と組み立て器の
    骨組みの試験（Core の部品を同じ口の小さな偽物に置き換える。 #444）も、 作った Repository で流せる
  ・顧客の間の混入の検査の宣言は、 値の無い初期形（状態は人の確認待ち）で始まり、
    混入の照合は有効にしない。 初期形のままでは検査が合格にならない
  ・架空の案件で、 混入の検査を有効にする順（development-docs の「有効にする順」。 雛形の README が指す）どおりに、 宣言の下書き → 報告だけの形 →
    VERIFIED → 有効化 → CI と同じ検査 まで通る（合成の E2E）

混入の検査を流す試験には PyYAML が要る。 CI（環境変数 CI がある）で無ければ、
飛ばさずに落とす。

GitHub の検査では、 環境変数 `NEW_REPO_TEST_PART`（`heavy`・`rest`）で組を分けて 2 つの job で流す（#483。
下の `load_tests`）。 無いときは全部を流す。
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試験が一時の Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く。 子の処理にも渡らない（git の名前と設定は、 試験の中で自分で置く）
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    os.environ.pop(_name, None)
# この試験の中で流すガードの回帰テスト（作った Repository の最初の CI の段と、 `--check` の監査が数える件数）は、 一部の
# 件（件の組の 1 つと、 呼び手の設定を照らす件）だけを流す（MirumeAI/.github#486。 前は全部を 5 回流し直した）。 ここで
# 確かめるのは、 作った Repository の配線（hook の置き場と .claude/settings.json のフック）と最初の CI が通ることで、
# hook と回帰テストは正本と 1 バイトも違わない（TheFirstContentTest）。 全部の件の合否は、 正本の検査の最上段の段が確かめる
os.environ["GUARD_TEST_PART"] = "1/40"

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import copy_sync_check as C                                # noqa: E402
import new_customer_repo as N                              # noqa: E402
import org_audit as A                                      # noqa: E402

try:
    import yaml
except ImportError:          # CI では入れる（.github/workflows/basic-checks.yml）
    yaml = None

#: 顧客の間の混入の検査（宣言と設定を照らす）。
ISOLATION = HERE / "customer_isolation_check.py"

#: 架空の案件。 **実在の顧客名を使わない**（この Repository は Public）。
NAME = "customer-example-part"
REPO = f"/repos/MirumeAI/{NAME}"
PR_LIST = f"{REPO}/pulls?state=all&head=MirumeAI:{N.BRANCH}"
DIRECT = f"{REPO}/collaborators?affiliation=direct&per_page=100"
OUTSIDE = f"{REPO}/collaborators?affiliation=outside&per_page=100"
PLAN_LIMIT = ("Upgrade to GitHub Pro or make this repository public to "
              "enable this feature.")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=str(cwd), check=True, capture_output=True)


def _commit_tree(dst: Path) -> None:
    _git(dst, "init", "-q")
    _git(dst, "add", "-A")
    _git(dst, "commit", "-q", "-m", "x")


def _worktree_source(base: Path) -> N.Source:
    """作業ツリーの今の中身を commit した clone。

    **Source は commit から読む。** commit していない変更（このテストを
    書き換えている最中など）も確かめられるように、 写して commit する。
    実行権限も写す（hook は 100755）。
    """
    dst = base / "canonical"
    files = [p for p in (ROOT / N.TEMPLATE).rglob("*") if p.is_file()]
    files += [ROOT / rel for rel in (*N.FROM_CANONICAL, N.SETTINGS)]
    for f in files:
        out = dst / f.relative_to(ROOT)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, out)
    _commit_tree(dst)
    return N.Source(dst)


def _materialize(tree: dict, dst: Path) -> None:
    """最初の中身を、 新しい Repository の clone の形に置く。"""
    for rel, (mode, data) in tree.items():
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if mode == "100755":
            p.chmod(0o755)
    _commit_tree(dst)


_TMP = tempfile.TemporaryDirectory()
SRC = _worktree_source(Path(_TMP.name))
PLAN = N.make_plan(NAME, None, N.PROPERTIES, SRC)


def _source_with(changes: dict) -> N.Source:
    """雛形の一部を変えた正本の clone。 `{雛形の中の道: 中身（None は消す）}`。"""
    dst = Path(tempfile.mkdtemp(dir=_TMP.name)) / "canonical"
    shutil.copytree(SRC.root, dst, ignore=shutil.ignore_patterns(".git"))
    for rel, text in changes.items():
        p = dst / N.TEMPLATE / rel
        if text is None:
            p.unlink()
        else:
            p.write_text(text, encoding="utf-8")
    _commit_tree(dst)
    return N.Source(dst)


def _need_yaml(test: unittest.TestCase) -> None:
    if yaml is None:
        if os.environ.get("CI"):
            test.fail("PyYAML がありません（CI では入れる）")
        test.skipTest("PyYAML がありません")


def _reusable_steps(test: unittest.TestCase) -> list:
    """再利用 workflow の段が流す検査（`(python|bash, scripts/ci/...)`）。 **一覧は workflow から読む。**

    1 行の `run:` と、 複数行の `run: |` の中の引数の無い呼び出し（Pull Request でない流し方。 基準の
    commit を渡さない形。 #173）を拾う。 雛形の既定では流れない段（既定が false の入力の条件の段。
    `run-isolation-check` は有効にした後の照合として別に流す。 `run-customer-data-check` は Core だけ。
    `run-dev-venv-test` は Core の版を選んだ案件だけ。 #406）は拾わない。
    """
    _need_yaml(test)
    wf = yaml.safe_load((ROOT / ".github/workflows/basic-checks-reusable.yml").read_text(encoding="utf-8"))
    inputs = (wf.get("on") or wf.get(True) or {})["workflow_call"]["inputs"]
    off = [name for name, spec in inputs.items() if spec.get("default") is False]
    test.assertIn("run-isolation-check", off)
    steps = []
    for job in wf["jobs"].values():
        for st in job.get("steps", []):
            if any(f"inputs.{name}" in str(st.get("if", "")) for name in off):
                continue
            for line in str(st.get("run", "")).splitlines():
                # 引数は正本の置き場の道だけを受ける（ガードの回帰テストの広さを決める道具が、 流す回帰テストの道を受ける。 #599）
                m = re.fullmatch(r"\s*(python|bash) validators/(scripts/ci/\S+)((?:\s+validators/scripts/ci/\S+)*)\s*", line)
                if m:
                    steps.append((m.group(1), m.group(2), *(a[len("validators/"):] for a in m.group(3).split())))
    return steps


def _isolation(root: Path, *args: str, env: "dict | None" = None) -> tuple:
    """混入の検査を、 作った Repository に流す。 `(終了コード, 出力)`。"""
    r = subprocess.run([sys.executable, "-B", str(ISOLATION), *args],
                       env=dict(os.environ, CI_ROOT=str(root), **(env or {})),
                       cwd=str(root), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def _head(root: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(root), check=True,
                          capture_output=True, text=True).stdout.strip()


#: 架空の案件の値（合成の E2E）。 **実行するときに組み立てる。** IP は文書用の網
#: （RFC 5737）、 ほかは `EXAMPLE`・`example` を含む形（test_customer_isolation.py と同じ決まり）。
EX_FLOW = "example-flow-" + "new"
EX_IP = "192.0.2." + str(30)
EX_SERIAL = "EXAMPLE-SN-" + "0100"
EX_TRIGGER = "trig_example_" + "new_top"
EX_CAMERA = "camera_" + "example"
#: 架空の据え付けた機体の記号（新しい形の機体の設定 `machines/<記号>.yaml` の名前）
EX_MACHINE = "EX-" + "01"
EX_VALUES = (EX_FLOW, EX_IP, EX_SERIAL, EX_TRIGGER, EX_CAMERA)

#: 雛形のレシピと、 開発の機体の設定の見本（新しい形を既定にした。 #721。 MirumeAI/development-docs#630 の C5）
CASE = "recipes/case.yaml"
DEV_EXAMPLE = "machines/dev.example.yaml"


def _fill_case(text: str) -> str:
    """雛形のレシピの骨組みに、 架空の案件の値を書き込む（注釈はそのまま）。

    人が骨組みを開いて書くのと同じく、 決まった行（人が決めて書く値の空の行）を書き換え、 カメラの役・撮像のトリガ・面を
    足す。 1 か所ずつ確かめる。 機体の値（カメラの IP と製造番号）は書かない（`_ex_machine` の機体の設定に書く）。
    """
    reps = (
        (r"^  flow:$", f"  flow: {EX_FLOW}"),
        (r"^  plc:\n    enabled:$", "  plc:\n    enabled: false"),
        (r"^  nas:\n    enabled:$", "  nas:\n    enabled: false"),
        (r"^  ai:\n    enabled:$", "  ai:\n    enabled: true\n"
                                     f"  camera:\n    {EX_CAMERA}: {{}}\n"
                                     f"  shot:\n    {EX_CAMERA}:\n      triggers: [{EX_TRIGGER}]\n"
                                     f"  face_dict:\n    {EX_TRIGGER}: 上面"),
    )
    for pat, new in reps:
        text, n = re.subn(pat, new, text, flags=re.M)
        assert n == 1, (pat, n)
    return text


def _ex_machine() -> str:
    """架空の据え付けた機体の設定（新しい形。 カメラの個体の値は機体の値なので、 ここに書く）。"""
    return ("schema_version: 1\n"
            f"machine:\n  symbol: {EX_MACHINE}\n  kind: installed\n"
            "work_root: /srv/example/work\n"
            f"profile:\n  camera:\n    {EX_CAMERA}:\n      ip_address: {EX_IP}\n"
            f'      serial_number: "{EX_SERIAL}"\n')


def _fill_dev_example(text: str, work: Path) -> str:
    """開発の機体の設定の見本を写した物に、 この機体の値を書き込む（development-docs の外観検査の準備の §6 のとおり。
    注釈はそのまま）。 空の行と `/path/to/` の行を、 決まった行ごとに書き換える。 1 か所ずつ確かめる。"""
    reps = (
        (r"^  symbol:$", "  symbol: DEV-01"),
        (r"^work_root: /path/to/work_root$", f"work_root: {work / 'part_data'}"),
        (r"^weights_root: /path/to/weights$", f"weights_root: {work / 'weights'}"),
        (r"^  ui:$", "  ui: 18080"),
        (r"^  gdm:$", "  gdm: 18081"),
    )
    for pat, new in reps:
        text, n = re.subn(pat, new, text, flags=re.M)
        assert n == 1, (pat, n)
    return text


def _fill_profile(text: str, profile: str) -> str:
    """雛形の初期形に、 架空の案件の値を書き込む（注釈と状態の行はそのまま）。 `profile` は構成の名前（新しい形では
    レシピの `case.name`）。

    人が雛形を開いて書くのと同じく、 決まった行を書き換える。 1 か所ずつ確かめる。
    """
    reps = (
        (r"^(  flow:)[ \t]*(#.*)?$", rf"\1 {EX_FLOW}  \2"),
        (r"^  profiles: \[\]", f"  profiles: [{profile}]"),
        (r"^  plc:[ \t]*$", "  plc: false"),
        (r"^  nas:[ \t]*$", "  nas: false"),
        (r"^  ai:[ \t]*$", "  ai: true"),
        (r"^  cameras: \[\]", f'  cameras: [{{id: {EX_CAMERA}, ip: {EX_IP}, serial: "{EX_SERIAL}"}}]'),
        (r"^triggers: \[\]", f"triggers: [{EX_TRIGGER}]"),
        (r"^faces: \[\]", f"faces: [{EX_TRIGGER}]"),
    )
    for pat, new in reps:
        text, n = re.subn(pat, new, text, flags=re.M)
        assert n == 1, (pat, n)
    return text


def tearDownModule() -> None:
    _TMP.cleanup()


class _R(SimpleNamespace):
    pass


class FakeGh:
    """`gh api` の代わり。 呼ばれた順に `(method, path, body)` を残す。

    応答は `(method, path)` ごとに `(HTTP の状態, 値)` で持つ。 並べると
    呼ばれるたびに 1 つ進む（最後のものが残る）。 **持っていない呼び出しは
    失敗にする。** 想定外の書き込みを見逃さないため。

    Repository を作る要求は、 **GitHub と同じく断る**: 分類の定義で明示の値を
    要する（`require_explicit_values`）ものが要求に無ければ 422（#179。 既定値が
    あっても当てない）。 偽の応答だけでは、 この断りを見逃した。
    """

    def __init__(self, routes: dict) -> None:
        self.routes = {k: list(v) if isinstance(v, list) else [v]
                       for k, v in routes.items()}
        self.calls = []

    def _explicit_missing(self, body: "dict | None") -> list:
        schema = self.routes.get(("GET", "/orgs/MirumeAI/properties/schema"))
        if not schema or schema[0][0] >= 300:
            return []
        given = (body or {}).get("custom_properties") or {}
        return [p["property_name"] for p in schema[0][1] or []
                if p.get("require_explicit_values")
                and given.get(p["property_name"]) in (None, "")]

    def __call__(self, args: list, data: "bytes | None"):
        assert args[:2] == ["api", "-X"], args
        method, path = args[2], args[3]
        body = json.loads(data.decode("utf-8")) if data else None
        self.calls.append((method, path, body))
        seq = self.routes.get((method, path))
        if not seq:
            return _R(returncode=1, stdout=b"",
                      stderr=f"gh: 想定外の呼び出し {method} {path} (HTTP 599)"
                      .encode())
        if (method, path) == ("POST", "/orgs/MirumeAI/repos"):
            missing = self._explicit_missing(body)
            if missing:
                msg = (f"Property '{missing[0]}' requires an explicit value "
                       "to be set")
                return _R(returncode=1,
                          stdout=json.dumps({"message": msg}).encode(),
                          stderr=f"gh: {msg} (HTTP 422)".encode())
        status, value = seq.pop(0) if len(seq) > 1 else seq[0]
        if status < 300:
            out = b"" if value is None else json.dumps(value).encode()
            return _R(returncode=0, stdout=out, stderr=b"")
        msg = value if isinstance(value, str) else (
            "Not Found" if status == 404 else "error")
        return _R(returncode=1,
                  stdout=json.dumps({"message": msg}).encode(),
                  stderr=f"gh: {msg} (HTTP {status})".encode())

    def writes(self) -> list:
        return [c for c in self.calls if c[0] != "GET"]


def _schema(explicit: bool = False) -> list:
    """Organization の分類の定義（今の Organization と同じ）。

    `group` は必須で既定値は customer、 明示の値は要らない（2026-11-19 の
    実測。 #195）。 `explicit` で明示の値を要する形にできる（#179 の断り）。
    """
    return [{"property_name": "group",
             "allowed_values": ["tools", "research", "infrastructure",
                                "customer", "platform"],
             "default_value": "customer",
             "required": True,
             "require_explicit_values": explicit}]


def _fresh(sha: str = "") -> dict:
    """まだ Repository が無い Organization（読み取り）。"""
    return {
        ("GET", "/user"): (200, {"login": "owner"}),
        ("GET", "/orgs/MirumeAI/memberships/owner"):
            (200, {"role": "admin", "state": "active"}),
        ("GET", "/repos/MirumeAI/.github/git/ref/heads/main"):
            (200, {"object": {"sha": sha or SRC.commit()}}),
        ("GET", REPO): (404, None),
        ("GET", "/orgs/MirumeAI/teams/developers"): (200, {"slug": "developers"}),
        ("GET", "/orgs/MirumeAI/teams/maintainers"):
            (200, {"slug": "maintainers"}),
        ("GET", "/orgs/MirumeAI/properties/schema"): (200, _schema()),
    }


def _writes_ok() -> dict:
    """`--apply` の書き込みと、 その途中の読み取りへの応答。"""
    return {
        ("POST", "/orgs/MirumeAI/repos"):
            (201, {"name": NAME, "default_branch": "main"}),
        ("PATCH", f"{REPO}/properties/values"): (204, None),
        ("PATCH", REPO): (200, {}),
        ("PUT", f"/orgs/MirumeAI/teams/developers/repos/MirumeAI/{NAME}"):
            (204, None),
        ("PUT", f"/orgs/MirumeAI/teams/maintainers/repos/MirumeAI/{NAME}"):
            (204, None),
        ("PUT", f"{REPO}/vulnerability-alerts"): (204, None),
        ("GET", f"{REPO}/contents/CLAUDE.md?ref=main"): (404, None),
        ("GET", PR_LIST): (200, []),
        ("GET", f"{REPO}/git/ref/heads/{N.BRANCH}"): (404, None),
        # 作った直後は、 最初の commit がまだ見えないことがある
        ("GET", f"{REPO}/git/ref/heads/main"):
            [(409, "Git Repository is empty."),
             (200, {"object": {"sha": "b" * 40}})],
        ("GET", f"{REPO}/git/commits/" + "b" * 40):
            (200, {"tree": {"sha": "c" * 40}}),
        ("POST", f"{REPO}/git/trees"): (201, {"sha": "d" * 40}),
        ("POST", f"{REPO}/git/commits"): (201, {"sha": "e" * 40}),
        ("POST", f"{REPO}/git/refs"): (201, {}),
        ("POST", f"{REPO}/pulls"):
            (201, {"html_url": f"https://github.com/MirumeAI/{NAME}/pull/1"}),
        # Owner が作ると直の協力者は付かない（2026-12-29 に今ある 14 件で読んだ）
        ("GET", DIRECT): (200, []),
    }


def _created(**repo_over) -> dict:
    """作って最初の Pull Request を merge した後（`--check` と監査が読む）。"""
    repo = {"name": NAME, "private": True, "archived": False,
            "default_branch": "main", **N.REPO_SETTINGS, **repo_over}
    props = [{"property_name": k, "value": v} for k, v in N.PROPERTIES.items()]
    claude = base64.b64encode(PLAN.tree["CLAUDE.md"][1]).decode()
    r = {
        ("GET", REPO): (200, repo),
        ("GET", f"{REPO}/teams"):
            (200, [{"slug": "developers", "permission": "push"},
                   {"slug": "maintainers", "permission": "admin"}]),
        ("GET", f"{REPO}/vulnerability-alerts"): (204, None),
        ("GET", f"{REPO}/git/trees/main?recursive=1"):
            (200, {"tree": [{"path": p, "type": "blob"} for p in PLAN.tree]}),
        ("GET", f"{REPO}/properties/values"): (200, props),
        # ここから Organization 監査（org_audit.py）が読むもの
        ("GET", "/orgs/MirumeAI"): (200, {"plan": {"name": "free"}}),
        ("GET", "/orgs/MirumeAI/properties/schema"): (200, _schema()),
        ("GET", "/orgs/MirumeAI/issue-types"):
            (200, [{"name": t, "is_enabled": True}
                   for t in ("Task", "Bug", "Feature", "Experiment")]),
        ("GET", "/orgs/MirumeAI/issue-fields"): (200, []),
        ("GET", "/orgs/MirumeAI/teams"):
            (200, [{"slug": "developers"}, {"slug": "maintainers"}]),
        ("GET", "/orgs/MirumeAI/teams/developers/repos"): (200, [{"name": NAME}]),
        ("GET", "/orgs/MirumeAI/teams/maintainers/repos"):
            (200, [{"name": NAME}]),
        ("GET", "/orgs/MirumeAI/repos?per_page=100"): (200, [repo]),
        ("GET", "/orgs/MirumeAI/properties/values"):
            (200, [{"repository_name": NAME, "properties": props}]),
        ("GET", f"{REPO}/branches/main/protection"): (403, PLAN_LIMIT),
        ("GET", f"{REPO}/contents/CLAUDE.md?ref=main"):
            (200, {"content": claude}),
        ("GET", DIRECT): (200, []),
        ("GET", OUTSIDE): (200, []),
    }
    for f in A.REQUIRED_FILES:
        r[("GET", f"{REPO}/contents/{f}")] = (200, {"content": ""})
    return r


def _main(args: list, fake: FakeGh, env: "dict | None" = None) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = N.main(args, env=env or {}, api=N.Api(fake), src=SRC,
                      sleep=lambda s: None)
    return code, out.getvalue() + err.getvalue()


class NameTest(unittest.TestCase):

    def test_the_form_of_the_name(self) -> None:
        for good in ("customer-example-part", "customer-a1-b2-c3"):
            N.check_name(good)
        for bad in ("example-part", "customer-example", "Customer-example-part",
                    "customer-example_part", "customer-example-part-",
                    "customer--part", "customer-例-part"):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                N.check_name(bad)

    def test_the_title_is_made_from_the_name(self) -> None:
        """既存の案件と同じ付け方（Repository の名前から作る）。"""
        self.assertEqual(N.default_title(NAME), "example part")
        self.assertEqual(PLAN.title, "example part")

    def test_the_case_name_is_what_setup_customer_uses(self) -> None:
        """**案件の名前は、 撮像側の setup_customer.sh の既定と同じ**（#181）。

        Core が案件を引く鍵（開発の設定のファイルの名前）なので、 空白を入れない。
        期待値は script の定数から取らない。
        """
        self.assertEqual(N.case_name(NAME), "example-part")
        self.assertEqual(PLAN.case, "example-part")
        self.assertNotIn(" ", PLAN.case)

    def test_the_python_name(self) -> None:
        """製品のパッケージの Python の名前は、 案件の名前の `-` を `_` にした物（#216）。 Python の名前にならない
        （数字で始まる）なら作らない。"""
        self.assertEqual(N.python_name(NAME), "example_part")
        self.assertEqual(PLAN.package, "example_part")
        self.assertEqual(N.python_name("customer-a1-b2-c3"), "a1_b2_c3")
        with self.assertRaises(ValueError) as cm:
            N.make_plan("customer-3d-part", None, N.PROPERTIES, SRC)
        self.assertIn("'3d_part'", str(cm.exception))


class TheFirstContentTest(unittest.TestCase):
    """最初の中身に、 手で写していたものが漏れなく入ること。"""

    def test_every_template_file_is_there(self) -> None:
        """雛形のファイルはすべて入る。 製品のパッケージの道 `src/case_package/` は Python の名前にする（#216）。"""
        tpl = {p.relative_to(ROOT / N.TEMPLATE).as_posix()
               for p in (ROOT / N.TEMPLATE).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        for rel in ("CLAUDE.md", "pyproject.toml", "src/case_package/__init__.py", "src/case_package/cli.py",
                    "src/case_package/cores.py", "src/case_package/launch.py", "src/case_package/assembly.py",
                    "src/case_package/drift.py", "src/case_package/__main__.py", "tests/product/core_fakes.py"):
            self.assertIn(rel, tpl)
        # 目標の形に無い置き場と、 案件を受ける前の記録（2026-11-26 の利用者の選択 1-a）は置かない
        self.assertFalse({"app/README.md", "manifests/README.md", "quick-diagnosis/README.md", "poc/README.md"} & tpl)
        pkg = "src/case_package/"
        made = {"src/example_part/" + r[len(pkg):] if r.startswith(pkg) else r for r in tpl}
        self.assertLessEqual(made, set(PLAN.tree))
        self.assertEqual([p for p in PLAN.tree if "case_package" in p], [])

    def test_the_guard_comes_from_the_canonical(self) -> None:
        """**hook と検査の道具は正本と 1 バイトも違わない。**

        Plan 制約で branch protection が使えない Private な Repository では、
        hook が main を守る唯一の機械的な壁になる。 雛形に無かったので、
        手で写さないと壁が無いまま始まっていた。
        """
        for rel in N.FROM_CANONICAL:
            with self.subTest(file=rel):
                self.assertEqual(PLAN.tree[rel][1], (ROOT / rel).read_bytes())
        self.assertEqual(PLAN.tree[".claude/hooks/guard-main.sh"][0], "100755")

    def test_the_commands_are_not_copied(self) -> None:
        """**共通の command と Issue Form の道具は写さない**（#405）。 各自の個人の設定に、 正本へのリンクで置く
        （`.claude/scripts/install-org-commands.py`）。 写すと、 写しの同期の Pull Request が command の直しのたびに出る。
        Issue Form の道具は、 今ある Repository の写しを段 2 で消し、 照合の対象からも外した（#406）。"""
        self.assertNotIn(".claude/scripts/issue-form.sh", N.FROM_CANONICAL)
        self.assertNotIn(".claude/scripts/issue-form.sh", C.SHARED)
        self.assertEqual([rel for rel in PLAN.tree if rel.startswith((".claude/commands/", ".claude/scripts/"))], [])
        self.assertEqual(sorted(rel for rel in PLAN.tree if rel.startswith(".claude/")),
                         [".claude/hooks/guard-main.sh", ".claude/hooks/guard_main.py", N.SETTINGS])   # ガードは入口と主の組（#597）

    def test_tools_that_are_not_copied_are_not_run_without_asking(self) -> None:
        """**写さない検査の道具を、 確認なしに流す許可を持ち込まない**（#406）。 写さない道に後から物を置くと、 照合の対象から
        外した後は、 何も照らさずに確認なしで流れる。 照合の対象から外した道（機械チェック・Issue Form の道具・開発の
        機体の venv の道具など）も、 写す物のほかなので持ち込まない。 ガードの回帰テストも、 やめた写し（写さない。 #604）
        なので、 許可を持ち込まない。"""
        allow = json.loads(PLAN.tree[N.SETTINGS][1])["permissions"]["allow"]
        canon = json.loads((ROOT / N.SETTINGS).read_text(encoding="utf-8"))["permissions"]["allow"]
        dropped = [r for r in canon if r not in allow]
        self.assertEqual(sorted(dropped), sorted(r for r in canon if N.unwritten_tool_rule(r)))
        self.assertIn("Bash(python3 scripts/ci/basic_checks.py:*)", dropped)
        self.assertIn("Bash(bash .claude/scripts/issue-form.sh:*)", dropped)
        self.assertIn("Bash(bash scripts/ci/test_guard_main.sh:*)", dropped)
        self.assertNotIn("scripts/ci/test_guard_main.sh", PLAN.tree)
        for rule in allow:
            m = N._RUN_RULE.fullmatch(rule)
            if m and m.group(1).startswith((".claude/", "scripts/", "dev/", "deploy/")):
                with self.subTest(rule=rule):
                    self.assertIn(m.group(1), PLAN.tree, "確認なしに流す道具は、 作った中身にある物だけ")
        self.assertTrue(N.unwritten_tool_rule("Bash(bash scripts/ci/test_guard_main.sh:*)"))
        self.assertTrue(N.unwritten_tool_rule("Bash(python3 dev/make_venvs.py:*)"))
        self.assertTrue(N.unwritten_tool_rule("Bash(bash .claude/scripts/issue-form.sh:*)"))
        self.assertTrue(N.unwritten_tool_rule("Bash(python3 scripts/ci/release_record_check.py:*)"))
        self.assertTrue(N.unwritten_tool_rule("Bash(python3 scripts/ci/gate_record.py:*)"))
        self.assertFalse(N.unwritten_tool_rule("Bash(python3 scripts/ci/basic_checks.py --x:*)"))

    def test_the_imports_allow_names_the_public_face(self) -> None:
        """**依存の宣言漏れの検査の許しは作る。 雛形の骨組みが読み込む Core の公開の面の名前だけを書く**（#444）。 Core の名前を
        `pyproject.toml` に書かない決まりの代わりに、 許しを理由つきで書く（網は保ち、 ほかの名前は許さない）。"""
        self.assertFalse((ROOT / N.TEMPLATE / N.IMPORTS_ALLOW).exists())
        self.assertEqual(PLAN.origin[N.IMPORTS_ALLOW], "作る")
        text = PLAN.tree[N.IMPORTS_ALLOW][1].decode("utf-8")
        names = [ln for ln in text.splitlines() if ln.split("#")[0].strip()]
        self.assertEqual(names, ["mirumeai_gdm_inspection_engine"])
        # 骨組みが読み込む Core の一番上の名前は、 許しに書いた物だけ
        tops = set()
        for rel, (_, data) in PLAN.tree.items():
            if rel.startswith("src/") and rel.endswith(".py"):
                tops |= set(re.findall(r"(?m)^\s*from (mirumeai_[a-z_]+)[ .]", data.decode("utf-8")))
                tops |= set(re.findall(r"(?m)^\s*import (mirumeai_[a-z_]+)", data.decode("utf-8")))
        self.assertEqual(tops, set(names))

    def test_they_are_not_copied_into_the_template(self) -> None:
        """**雛形に複製を置かない。** 正本と雛形の 2 つにすると、 片方だけ直る。"""
        for rel in (*N.FROM_CANONICAL, N.SETTINGS):
            with self.subTest(file=rel):
                self.assertFalse((ROOT / N.TEMPLATE / rel).exists())

    def test_the_name_is_filled_in(self) -> None:
        for rel in ("README.md", "CLAUDE.md"):
            self.assertIn("example part", PLAN.tree[rel][1].decode("utf-8"))
        for rel, (_, data) in PLAN.tree.items():
            with self.subTest(file=rel):
                self.assertNotIn(N.PLACEHOLDER.encode("utf-8"), data)
                self.assertNotIn(N.TITLE_PLACEHOLDER.encode("utf-8"), data)
                self.assertNotIn(b"case_package", data)
        # 配布物と命令の名前は案件の名前、 Python の名前は `_` の形（#216）
        pyproject = PLAN.tree["pyproject.toml"][1].decode("utf-8")
        for line in ('name = "example-part"\n', '"example-part" = "example_part.cli:main"\n',
                     'version = {attr = "example_part.__version__"}\n', 'include = ["example_part*"]\n'):
            self.assertIn(line, pyproject)
        self.assertIn('PROG = "example-part"\n', PLAN.tree["src/example_part/cli.py"][1].decode("utf-8"))
        self.assertIn("from example_part import cores", PLAN.tree["tests/product/test_pyproject.py"][1].decode("utf-8"))

    def test_file_names_get_the_case_name_not_the_title(self) -> None:
        """**ファイルの名前の所には案件の名前、 見出しには題名**（#181）。

        前は題名を両方に入れたので、 開発の設定のファイルの名前の例に空白が入った。
        """
        dev = PLAN.tree["dev/README.md"][1].decode("utf-8")
        self.assertIn("dev/config/gdm-inspection-engine/example-part.json", dev)
        for rel, (_, data) in PLAN.tree.items():
            with self.subTest(file=rel):
                self.assertNotIn("/example part.json", data.decode("utf-8"))
        self.assertTrue(PLAN.tree["README.md"][1].decode("utf-8")
                        .startswith("# example part\n"))
        body = N.pr_body(PLAN)
        self.assertIn("案件の名前（開発の設定のファイルの名前・Core が案件を引く鍵）は `example-part`", body)
        self.assertIn("案件の名前（`example-part`）", body)
        code, out = _main([NAME], FakeGh(_fresh()))
        self.assertEqual(code, 0, out)
        self.assertIn("案件の題名  example part\n", out)
        self.assertIn("案件の名前  example-part（", out)
        self.assertIn("Python の名前  example_part（", out)
        self.assertIn("製品のパッケージの Python の名前は `example_part`（`src/example_part/`）", body)

    def test_claude_md_gets_the_title_and_the_case_name_apart(self) -> None:
        """**雛形の CLAUDE.md も、 題名と案件の名前を分けて入れる**（#181）。

        CLAUDE.md は Claude Code が毎回読む。 案件の名前（Core が案件を引く鍵）の所に
        題名（空白を含みうる）が入ると、 Agent が開発の設定のファイルの名前を誤る。
        題名を `--title` で変えても、 案件の名前は変わらない。 期待値は script の定数から取らない。
        """
        titled = N.make_plan(NAME, "Example Line", N.PROPERTIES, SRC)
        for title, plan in (("example part", PLAN), ("Example Line", titled)):
            with self.subTest(title=title):
                claude = plan.tree["CLAUDE.md"][1].decode("utf-8")
                self.assertIn(f"\n{title} 向けの**顧客固有差分**", claude)
                self.assertIn(f" = {title} の検査システム\n", claude)
                case = [ln for ln in claude.splitlines() if ln.startswith("案件の名前（")]
                self.assertEqual(len(case), 1, case)
                self.assertTrue(case[0].endswith("）は `example-part` です。"), case[0])
                self.assertIn("`dev/config/gdm-inspection-engine/example-part.json`", claude)
                self.assertIn("\n製品のパッケージの Python の名前は `example_part` です（`src/example_part/`）。\n", claude)
                # Repository の説明は、 組み立てた README の冒頭の 1 文と同じ言葉（#769）。
                # 期待値は script の関数から取らず、 README の見出しの次の段落を字で切り出す
                readme = plan.tree["README.md"][1].decode("utf-8").splitlines()
                head = readme.index(f"# {title}")
                para = next(ln for ln in readme[head + 1:] if ln.strip())
                lead = para[:para.index("。") + 1]
                self.assertEqual(plan.description, lead)
                self.assertTrue(plan.description.startswith(f"{title} の案件だけの差分"), plan.description)
                self.assertLessEqual(len(plan.description), 350)
        # 題名を変えたら、 既定の題名はどこにも残らない
        self.assertNotIn("example part", titled.tree["CLAUDE.md"][1].decode("utf-8"))

    def test_template_docs_put_the_new_dir_names_first(self) -> None:
        """**雛形の説明は、 設定の置き場の新しい名前を今の形として先に書く**（#277。 development-docs#687）。

        新しく作る Repository は両 Core の v0.10.0 からの版を選ぶので、 前の名前で始める理由が無い。 前の名前は、
        使わない物として後に添える（互換の期間に読んだ前の名前の置き場は段 6 で外した。 #281）。
        """
        new = ("config/gdm-inspection-engine/", "config/gdm-inspection/", "dev/config/gdm-inspection-engine/",
               "gdm_guard_policy.json")
        old = ("config/image-acquisition/", "config/pdm/", "dev/config/image-acquisition/", "pdm_guard_policy.json")
        for rel, which in (("config/README.md", (0, 1, 3)), ("dev/README.md", (2,)), ("CLAUDE.md", (0, 1, 2, 3))):
            text = PLAN.tree[rel][1].decode("utf-8")
            with self.subTest(file=rel):
                for i in which:
                    self.assertIn(new[i], text)
                    self.assertIn(old[i], text)
                    self.assertLess(text.index(new[i]), text.index(old[i]), new[i])
                self.assertRegex(text, "使(わない|いません)")
                self.assertNotIn("移る間だけ読", text)

    def test_template_config_readme_ties_the_names_to_the_selected_versions(self) -> None:
        """雛形の `config/README.md` は、 新しい名前の置き場に置くのは `versions.yaml` で両 Core の v0.10.0 からの版を選んで
        からだと書く（前の版の Core はこの置き場を読まない。 #279。 #278 の Reviewer B の MINOR-1）。"""
        text = PLAN.tree["config/README.md"][1].decode("utf-8")
        self.assertIn("`versions.yaml` で両 Core の `v0.10.0` からの版を選んでから", text)

    def test_the_guard_policy_sample_opens_nothing(self) -> None:
        """**雛形の門番の設定の見本は閉じた最小の形**（#557。 development-docs#1187 の 2026-12-20 の利用者の決定 1a）。

        名指ししていない入口は管理者専用になるので、 開く入口の並びと `allow_ports` が空なら、 どの入口も開かず、
        別ポートも許さない。 入口を開くのは、 案件の Pull Request の人の判断（守りの境）。 ライセンスの機能名の並びは
        外さない（外すと、 入口ごとの機能の照らしが無くなる）。 作った中身に入り、 前の名前の見本は入らない。
        """
        made = json.loads(PLAN.tree["config/gdm-inspection-engine/gdm_guard_policy.json"][1].decode("utf-8"))
        self.assertEqual(made["allow_ports"], [])
        roles = made["roles"]
        for key in ("view_exact", "operator_exact", "operator_prefixes", "demo_exact", "demo_prefixes"):
            with self.subTest(key=key):
                self.assertEqual(roles[key], [])
        self.assertEqual(roles["demo_login"], "")
        self.assertTrue(made["features"])
        for rule in made["features"]:
            with self.subTest(rule=rule):
                self.assertTrue(rule["feature"])
                self.assertTrue(rule["prefixes"])
        self.assertIn("tests/product/test_guard_policy_sample.py", PLAN.tree)
        self.assertFalse([p for p in PLAN.tree if p.endswith("pdm_guard_policy.json")])

    def test_settings_add_only_the_license_rule(self) -> None:
        """`.claude/settings.json` は、 正本に `*.lic` の拒否を足し、 写さない検査の道具を確認なしに流す許可の行を外した
        だけ（#406）。

        期待値は script の定数から取らない（取ると、 定数を空にしても通る）。
        """
        canon = json.loads((ROOT / N.SETTINGS).read_text(encoding="utf-8"))
        made = json.loads(PLAN.tree[N.SETTINGS][1].decode("utf-8"))
        self.assertEqual(made["permissions"]["deny"],
                         canon["permissions"]["deny"]
                         + ["Read(**/*.lic)", "Edit(**/*.lic)"])
        made["permissions"]["deny"] = canon["permissions"]["deny"]
        unwritten = ("Bash(bash scripts/ci/basic_checks.py:*)", "Bash(python3 scripts/ci/basic_checks.py:*)",
                     "Bash(python3 scripts/ci/import_check.py:*)", "Bash(bash .claude/scripts/issue-form.sh:*)",
                     "Bash(bash scripts/ci/test_guard_main.sh:*)")       # ガードの回帰テストも写さない（#604）
        self.assertEqual(made["permissions"]["allow"],
                         [r for r in canon["permissions"]["allow"] if r not in unwritten])
        made["permissions"]["allow"] = canon["permissions"]["allow"]
        self.assertEqual(made, canon, "拒否の追加と許可の行を外したほかにも違いがある")

    def test_the_template_points_here(self) -> None:
        """雛形の README は、 作り方としてこの script を示す。"""
        readme = (ROOT / N.TEMPLATE / "README.md").read_text(encoding="utf-8")
        self.assertIn("scripts/ci/new_customer_repo.py", readme)

    def test_the_template_readme_follows_the_common_form(self) -> None:
        """雛形の README は、 どの事業でも同じ見出しの並び（development-docs の「README の書式」の
        顧客 Repository の型）で、 60 行に収まる（#233）。 事業に依る所は「仕組み」と「構成」に寄せる。"""
        readme = (ROOT / N.TEMPLATE / "README.md").read_text(encoding="utf-8")
        heads = [line[3:].strip() for line in readme.splitlines() if line.startswith("## ")]
        self.assertEqual(heads, ["目的", "仕組み", "構成", "始め方", "詳しい文書"])
        self.assertLessEqual(len(readme.splitlines()), 60)
        # ほかの所（.gitignore・宣言と workflow の注釈・雛形の CLAUDE.md・作る道具の知らせ）が名指しする小見出し
        subs = [line[4:].strip() for line in readme.splitlines() if line.startswith("### ")]
        self.assertIn("Core の置き方", subs)
        self.assertIn("顧客の間の混入の検査を始める", subs)
        # 構成の表に、 納品書類の作業場所の行がある（#393）
        self.assertIn("| `docs/マニュアル_仕様書/` | 納品書類", readme)

    def test_the_docs_workspace_skeleton_is_there(self) -> None:
        """**納品書類の作業場所の骨組み**（#393）: 雛形の README と、 正本とバイトで同じ `.gitignore`。

        README は案件に依らない一般の文で、 作り方の正本（種類と置き場・スキル・撮像側の Core の README）と、
        Git に入れない物の正本（`.gitignore`・顧客のデータ・一時の置き場）を指し、 案件が書く節を空けておく。
        """
        readme_rel = "docs/マニュアル_仕様書/README.md"
        self.assertEqual(N.DOCS_GITIGNORE, "docs/マニュアル_仕様書/.gitignore")
        self.assertIn(N.DOCS_GITIGNORE, N.FROM_CANONICAL)
        self.assertEqual(PLAN.tree[N.DOCS_GITIGNORE], ("100644", (ROOT / N.DOCS_GITIGNORE).read_bytes()))
        self.assertEqual(PLAN.origin[N.DOCS_GITIGNORE], "正本")
        self.assertEqual(PLAN.origin[readme_rel], "雛形")
        self.assertFalse((ROOT / N.TEMPLATE / N.DOCS_GITIGNORE).exists())
        readme = PLAN.tree[readme_rel][1].decode("utf-8")
        self.assertIn("example part の顧客に渡す文書", readme)
        for needle in ("03_customer_development/case_documents.md", "`customer_repository_structure.md`（目標構造）の `docs/` の行",
                       "スキル `mirumeai-docs`", "`.claude/skills/mirumeai-docs/`",
                       "`products/gdm-inspection-engine/references/product_docs.md`", "`--product gdm-inspection-engine`",
                       "`MirumeAI/.github` の同じ道", "根の `.gitignore` に足します", "`git add -f` で入れません",
                       "`03_customer_development/data_and_models.md`", "`.cache/docs-build/`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, readme)
        # 撮像側の Core の作業場所の README は、 撮像側から外した（GDM-inspection-engine#1121）ので指さない
        self.assertNotIn("`docs/マニュアル_仕様書/README.md`", readme)
        heads = [line[3:].strip() for line in readme.splitlines() if line.startswith("## ")]
        self.assertEqual(heads, ["作り方の正本", "Git に入れない物", "この案件の形"])


#: 作業場所のどこでも外す拡張子（#393。 2026-12-10 の利用者の選択 2-a: 画像・PDF・zip・Word・Excel・PowerPoint）。
#: 期待値は `.gitignore` から取らない
DOCS_IGNORED_EXTS = ("png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff", "webp", "heic", "heif", "avif", "jfif", "emf",
                     "svg", "pdf", "zip", "docx", "doc", "xlsx", "xls", "pptx", "ppt", "docm", "dotx", "dotm", "xlsm",
                     "xlsb", "xltx", "pptm", "potx", "ppsx")
#: 納品書類の作業場所（`docs/マニュアル_仕様書/`）の中の道で、 `.gitignore` が外す物。 拡張子は小文字・大文字・頭だけ
#: 大文字のどれも（`素材/images/` の外で）。 下の作業場所（`前の形/`）・`素材/images/` の下の README と撮影の一覧の
#: ほかの物・完成版の下の dir・Office の一時のファイルも外れる
DOCS_IGNORED = (
    *(f"{d}/見本.{form(e)}" for e in DOCS_IGNORED_EXTS
      for d, form in (("原稿", str.lower), ("共有", str.upper), ("素材", str.capitalize))),
    "素材/images/manual/01_top.png", "素材/images/manual/メモ.txt", "素材/images/spec/説明.md",
    "素材/images/manual/下/撮影の一覧.yml",
    "共有/~$資料.md",
    "完成版/操作マニュアル.docx", "完成版/メモ.txt", "完成版/下/x.md",
    "持ち出し/一式.zip", "持ち出し/メモ.txt",
    "前の形/素材/images/manual/01.png", "前の形/素材/images/manual/メモ.txt", "前の形/完成版/y.txt",
    "前の形/持ち出し/z.md", "前の形/下/持ち出し/z.md",
)
#: 外さない物（`git add -A` で入る）。 原稿と素材の Markdown・撮影の一覧・README・組み立ての道具
DOCS_KEPT = (
    "素材/README.md", "素材/画面.md", "素材/画面の一覧.yaml", "素材/images/README.md",
    "素材/images/manual/README.md", "素材/images/manual/撮影の一覧.yaml", "素材/images/spec/README.md",
    "素材/images/manual/下/README.md",
    "原稿/手順書.md", "原稿/仕様書.md", "共有/質問と依頼.md", "完成版/README.md",
    "build.sh", "道具/make_figures.py",
    "前の形/原稿/手順書.md", "前の形/素材/images/manual/README.md", "前の形/素材/images/manual/撮影の一覧.yaml",
    "前の形/完成版/README.md",
)


class TheDocsWorkspaceIgnoresTest(unittest.TestCase):
    """**作った Repository で、 納品書類の作業場所の `.gitignore` が型どおりに効くこと**（#393）。

    `git check-ignore` で型を照らし（追跡している README と `.gitignore` も `--no-index` で照らす）、 `git ls-files
    --others --exclude-standard` で、 `git add -A` が入れる物がちょうど外さない物だけであることを確かめる。
    作業場所の外（`docs/` の直下・`tests/` の小さなダミー）には効かない。
    """

    def test_the_patterns_work_in_the_made_repository(self) -> None:
        ws = Path(N.DOCS_GITIGNORE).parent.as_posix()
        outside = ("docs/図.png", "tests/data/見本.png")
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            for rel in (*(f"{ws}/{r}" for r in (*DOCS_IGNORED, *DOCS_KEPT)), *outside):
                p = tgt / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x\n")
            tracked = (f"{ws}/README.md", N.DOCS_GITIGNORE)
            asked = [*(f"{ws}/{r}" for r in (*DOCS_IGNORED, *DOCS_KEPT)), *tracked, *outside]
            r = subprocess.run(["git", "-C", str(tgt), "check-ignore", "--no-index", "-z", "--stdin"],
                               input="\0".join(asked).encode("utf-8"), capture_output=True)
            self.assertIn(r.returncode, (0, 1), r.stderr.decode("utf-8", "replace"))
            ignored = {f for f in r.stdout.decode("utf-8").split("\0") if f}
            self.assertEqual(ignored, {f"{ws}/{r}" for r in DOCS_IGNORED})
            r = subprocess.run(["git", "-C", str(tgt), "ls-files", "-z", "--others", "--exclude-standard"],
                               capture_output=True, check=True)
            added = {f for f in r.stdout.decode("utf-8").split("\0") if f}
            self.assertEqual(added, {f"{ws}/{r}" for r in DOCS_KEPT} | set(outside))


#: 社内向けの技術仕様書の置き場の `.gitignore`（#436。 2026-12-19 の利用者の決定 a: 許す物を並べる形）
TECH_GITIGNORE = "docs/技術仕様書/.gitignore"
#: 技術仕様書の置き場の中の道で、 通す物（dir の下も）。 原稿と素材の Markdown（拡張子が小文字か全部大文字）と組み立ての道具
#: （`.py`）。 置き場の中のどの `素材/images/` も、 下は README.md だけ（2026-12-19 の利用者の決定 C。 下の dir の物にも当たり、
#: `素材/` の外の `images/` には当たらない。 戻す dir は 1 段だけ）。 期待値は `.gitignore` から取らない
TECH_KEPT = ("README.md", "原稿/処理.md", "原稿/大文字.MD", "素材/説明.md", "素材/images/README.md",
             "素材/images/manual/README.md", "前の版/素材/images/README.md", "前の版/素材/images/manual/README.md",
             "原稿/images/説明.md", "道具/make_figures.py", "前の版/原稿/a.md")
#: 外す物。 画像・PDF・Office の資料・zip と、 md・py のほかの文字の形（yaml・json・txt・sh・svg）・頭だけ大文字の `.Md`・
#: 下の dir の `.gitignore`・Python の生成物と、 `素材/images/` の下の README.md のほか（md・MD・py・撮影の一覧も）・
#: `素材/images/<dir>/` の下の dir の物（README も。 今その置き場を持つ案件の形より緩めない）
TECH_IGNORED = ("原稿/fig.png", "素材/写真.JPG", "素材/図.svg", "素材/data.yaml", "素材/値.json", "メモ.txt",
                "道具/build.sh", "原稿/混ざり.Md", "完成版/技術仕様書_v1.docx", "完成版/技術仕様書_v1.pdf", "一式.zip",
                "~$下書き.docx", "下/.gitignore", "道具/__pycache__/x.cpython-310.pyc",
                "素材/images/x.md", "素材/images/manual/説明.md", "素材/images/manual/README.MD", "素材/images/manual/a.png",
                "素材/images/manual/make.py", "素材/images/manual/撮影の一覧.yaml", "素材/images/manual/下/README.md",
                "素材/images/manual/下/x.md", "前の版/素材/images/x.md", "前の版/素材/images/manual/下/README.md")


class TheTechSpecPlaceIsNotMadeTest(unittest.TestCase):
    """**雛形から作るときには、 社内向けの技術仕様書の置き場も、 その `.gitignore` も写さないこと。 技術仕様書を作る案件が
    写しを足すと、 許す物を並べる形のとおりに効くこと**（#436。 2026-12-19 の利用者の決定 a: 置くのは技術仕様書を作る
    案件だけ。 すべてを外し、 dir・md・py と、 このファイルだけを通す。 どの `素材/images/` も下は README.md だけ〔決定 C〕）。

    作った最初の中身に `docs/技術仕様書/` の下の物が無い。 写しを足した木で、 通す物と外す物を `git check-ignore` で照らし、
    `git add -A` が入れる物がちょうど通す物と写しだけ。 納品書類の作業場所と `docs/` の直下には効かない。
    """

    def test_it_is_not_copied_when_made(self) -> None:
        self.assertNotIn(TECH_GITIGNORE, N.FROM_CANONICAL)
        self.assertIn(TECH_GITIGNORE, N.NOT_FOR_CUSTOMER)
        self.assertIn(TECH_GITIGNORE, C.SHARED)
        self.assertFalse([rel for rel in PLAN.tree if rel.startswith("docs/技術仕様書/")])
        self.assertFalse((ROOT / N.TEMPLATE / "docs" / "技術仕様書").exists())

    def test_the_copy_works_once_a_case_adds_it(self) -> None:
        place = Path(TECH_GITIGNORE).parent.as_posix()
        ws = Path(N.DOCS_GITIGNORE).parent.as_posix()
        outside = ("docs/図.png", "docs/素材/data.yaml", "tests/data/見本.png")
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            (tgt / TECH_GITIGNORE).parent.mkdir(parents=True)
            (tgt / TECH_GITIGNORE).write_bytes((ROOT / TECH_GITIGNORE).read_bytes())
            for rel in (*(f"{place}/{r}" for r in (*TECH_IGNORED, *TECH_KEPT)), *outside):
                p = tgt / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x\n")
            asked = [*(f"{place}/{r}" for r in (*TECH_IGNORED, *TECH_KEPT)), TECH_GITIGNORE, *outside]
            r = subprocess.run(["git", "-C", str(tgt), "check-ignore", "--no-index", "-z", "--stdin"],
                               input="\0".join(asked).encode("utf-8"), capture_output=True)
            self.assertIn(r.returncode, (0, 1), r.stderr.decode("utf-8", "replace"))
            ignored = {f for f in r.stdout.decode("utf-8").split("\0") if f}
            self.assertEqual(ignored, {f"{place}/{r}" for r in TECH_IGNORED})
            r = subprocess.run(["git", "-C", str(tgt), "ls-files", "-z", "--others", "--exclude-standard"],
                               capture_output=True, check=True)
            added = {f for f in r.stdout.decode("utf-8").split("\0") if f}
            self.assertEqual(added, {f"{place}/{r}" for r in TECH_KEPT} | set(outside) | {TECH_GITIGNORE})
            # 納品書類の作業場所（作るときに写した写し）の同じ道は、 技術仕様書の写しを足しても今のまま外れる
            r = subprocess.run(["git", "-C", str(tgt), "check-ignore", "--no-index", "-q", f"{ws}/{DOCS_IGNORED[0]}"],
                               capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))


class ItPassesTheFirstCITest(unittest.TestCase):
    """**作った中身が、 新しい Repository の最初の CI を通ること。**

    検査の一覧は再利用 workflow から読む。 ここに一覧を書くと、 workflow に
    検査を足しても、 ここでは確かめないまま合格になる（`test_copy_sync.py`
    の見本で実際に起きた）。
    """

    def test_every_step_of_the_reusable_workflow_passes(self) -> None:
        steps = _reusable_steps(self)
        self.assertGreaterEqual(len(steps), 5, steps)
        self.assertIn(("python", "scripts/ci/release_record_check.py"), steps)
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            env = dict(os.environ, CI_ROOT=str(tgt), CANONICAL_ROOT=str(ROOT))
            for prog, script, *args in steps:
                with self.subTest(script=script):
                    r = subprocess.run(
                        [*([sys.executable, "-B"] if prog == "python" else ["bash"]),
                         str(ROOT / script), *(str(ROOT / x) for x in args)],
                        env=env, cwd=str(tgt), capture_output=True, text=True)
                    out = r.stdout + r.stderr
                    self.assertEqual(r.returncode, 0, out[-1200:])
                    if script.endswith("copy_sync_check.py"):
                        # 照合を飛ばして合格、 になっていないこと
                        self.assertIn(f"照合: {len(N.FROM_CANONICAL)} ファイル",
                                      out)

    def test_the_product_job_passes(self) -> None:
        """**製品のパッケージの試験（workflow の `product` の job）が、 作った Repository で通る**（#216）。

        job は守りの検査（checks）の後に、 3.10 で、 PyYAML だけを入れて `tests/product/` を流す。 流すのは
        workflow に書いた命令そのもの（pip は流さず、 この試験の Python の PyYAML を使う）。 約束の配布物のある版を選ぶまでの
        形なので、 再利用 workflow の製品の job（入力 `run-product-tests`）は有効にせず、 移る形を注で示す（#648）。
        """
        _need_yaml(self)
        text = PLAN.tree[N.WORKFLOW][1].decode("utf-8")
        wf = yaml.safe_load(text)
        self.assertEqual(sorted(wf["jobs"]), ["checks", "product"])
        self.assertEqual(wf["jobs"]["checks"]["with"], {"run-isolation-check": False})
        for line in ("      #   run-product-tests: true\n", "      #   product-python-version: >-\n", "      #     3.12\n"):
            self.assertIn(line, text)
        job = wf["jobs"]["product"]
        self.assertEqual(job["needs"], "checks")
        self.assertEqual([s.get("uses") for s in job["steps"] if "uses" in s],
                         ["actions/checkout@v4", "actions/setup-python@v5"])
        self.assertEqual(job["steps"][1]["with"], {"python-version": "3.10"})
        runs = [s["run"] for s in job["steps"] if "run" in s]
        self.assertEqual(runs, ["python -m pip install --quiet pyyaml==6.0.3",
                                "python -m unittest discover -s tests/product -v"])
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            r = subprocess.run([sys.executable, "-B", *runs[1].split()[1:]], cwd=str(tgt),
                               capture_output=True, text=True)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-2000:])
            ran = re.search(r"^Ran (\d+) tests? in ", out, re.M)
            self.assertTrue(ran and int(ran.group(1)) >= 10, out[-600:])
            self.assertNotIn("skipped", out)
            # 雛形の守りの試験がそろっている（外すと、 どの案件にも当てはまる守りが抜ける）
            self.assertEqual(sorted(p.name for p in (tgt / "tests/product").glob("test_*.py")),
                             ["test_contract.py", "test_doctor.py", "test_drift.py", "test_guard_policy_sample.py",
                              "test_guard_policy_source.py", "test_launch.py", "test_main.py", "test_no_core_import.py",
                              "test_pyproject.py", "test_screen_calls.py"])
            # 偽物は、 約束の配布物のある版を選ぶまでの雛形の物と、 選び手（#648。 雛形の偽物は全部の案件が移るまで残す）
            for name in ("core_fakes.py", "core_testing.py"):
                self.assertTrue((tgt / "tests/product" / name).is_file(), name)

    def test_the_note_gives_the_checks_job_the_chosen_python(self) -> None:
        """**約束の配布物のある版を選んだ形で、 checks の job も選んだ束の Python で流れ、 3.11 からの標準の部品を落とさない**
        （#819。 MirumeAI/development-docs#1732）。

        雛形の注の 5 行を checks の with に当てると、 checks の job の Python（`python-version`）が製品の job の Python
        （`product-python-version`）と同じ 3.12 になる。 依存の宣言漏れの照らし（`import_check.py`）は、 流す Python の標準の部品の
        表で見分けるので、 作った Repository に `tomllib` を import するファイルを足すと、 注の版では落ちず、 既定の 3.10 では
        落ちる（注の `python-version` が要る理由）。 3.10 の既定の呼び出し側は変わらない（再利用 workflow の既定は 3.10 のまま）。
        """
        _need_yaml(self)
        text = PLAN.tree[N.WORKFLOW][1].decode("utf-8")
        lines = text.splitlines()
        start = next(i for i, line in enumerate(lines) if "ここに次の 5 行を足す" in line)
        first = next(i for i in range(start, len(lines)) if lines[i] == "      #")
        note = []
        for line in lines[first + 1:]:
            if line == "      #":
                break
            self.assertTrue(line.startswith("      #   "), line)
            note.append(line[len("      #   "):])
        self.assertEqual(len(note), 5, note)
        wf = yaml.safe_load(text)
        chosen = {**wf["jobs"]["checks"]["with"], **yaml.safe_load("\n".join(note))}
        self.assertIs(chosen["run-product-tests"], True)
        self.assertEqual(chosen["product-python-version"], "3.12")
        self.assertEqual(chosen["python-version"], chosen["product-python-version"],
                         "checks の job の Python が製品の job の Python と違う（#819）")
        reusable = yaml.safe_load((ROOT / ".github/workflows/basic-checks-reusable.yml").read_text(encoding="utf-8"))
        inputs = reusable[True]["workflow_call"]["inputs"]          # YAML 1.1 では on が真になる
        self.assertEqual(inputs["python-version"]["default"], "3.10", "3.10 の既定の呼び出し側が変わった")
        pythons = {v: shutil.which(f"python{v}") for v in (chosen["python-version"], inputs["python-version"]["default"])}
        if not all(pythons.values()):
            self.skipTest(f"照らす Python がありません: {sorted(v for v, p in pythons.items() if not p)}")
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            subprocess.run(["git", "init", "-q"], cwd=str(tgt), check=True)
            (tgt / "tests/product/test_reads_toml.py").write_text(
                "import tomllib\n\n\ndef load(data: bytes) -> dict:\n    return tomllib.loads(data.decode())\n",
                encoding="utf-8")
            env = {**os.environ, "CI_ROOT": str(tgt)}
            got = {}
            for v, py in pythons.items():
                r = subprocess.run([py, "-I", str(ROOT / "scripts/ci/import_check.py")], cwd=str(tgt), env=env,
                                   capture_output=True, text=True)
                got[v] = (r.returncode, r.stdout + r.stderr)
        code, out = got[chosen["python-version"]]
        self.assertEqual(code, 0, out[-800:])
        code, out = got[inputs["python-version"]["default"]]
        self.assertEqual(code, 1, out[-800:])
        self.assertIn("tomllib: tests/product/test_reads_toml.py:1", out)

    def test_the_product_tests_follow_the_chosen_contract(self) -> None:
        """**約束の配布物のある版を選んだら、 製品の試験はその約束の配布物で流れ、 無ければ落ちる**（#648。 決定 58）。

        作った Repository で撮像側の v0.28.1（雛形の撮像側の範囲の下限 `BASE_SINCE`。 v0.28.0 は配布物の束から入れた判定の venv に
        問えない。 MirumeAI/GDM-inspection-engine#1382。 #699）と判定側の v0.28.0 を選び、 雛形の `tests/product/` を流す。 約束の
        配布物が無ければ、 雛形の偽物に戻さずに落ちる。 試験の作り物の約束の配布物（雛形の偽物を、 約束の配布物の名前と形で
        出す物。 Core のコードを写さない）を入れると、 その偽物で流れて通り、 入った版（Core ごと）・公開の面の表・部品の名指しの
        鍵の照らし・判定の venv に問う形（`AssembleRequest.ai_python`）に外れると落ちる。 判定側で足した群（受けの表に無い鍵）の
        名指しは、 問う形の版では落とさない（#699）。 製品の画面に書いた道は、 両 Core の公開の表の和と製品の口の範囲
        （`SPACES`）の中なら通り、 外れたら落ちる（#736）。 本物の束の約束の配布物で通るかは、 作成者が正本の検査の道具の
        `--wheelhouse` で確かめる（Pull Request の本文）。"""
        _need_yaml(self)
        a40, sums = "a" * 40, "b" * 64
        chosen = ("schema_version: 3\n"
                  "gdm_inspection_engine:\n  repository: MirumeAI/GDM-inspection-engine\n"
                  f"  tag: v0.28.1\n  commit: {a40}\n  sha256sums_sha256: {sums}\n"
                  "gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n"
                  f"  tag: v0.28.0\n  commit: {a40}\n  sha256sums_sha256: {sums}\n")
        unset = "    DIST_IA: None,\n    DIST_PDM: None,\n"
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            (tgt / "versions.yaml").write_text(chosen, encoding="utf-8")
            cores = tgt / "src/example_part/cores.py"
            text = cores.read_text(encoding="utf-8")
            self.assertEqual(text.count(unset), 1)
            cores.write_text(text.replace(unset, "    DIST_IA: ('0.28.1', '0.29'),\n    DIST_PDM: ('0.28.0', '0.29'),\n"),
                             encoding="utf-8")
            assembly = tgt / "src/example_part/assembly.py"
            parts = "PARTS = ra.Parts(dist=PROG, names={})\n"
            self.assertEqual(assembly.read_text(encoding="utf-8").count(parts), 1)

            def run(house: "Path | None") -> "tuple[int, str]":
                env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
                if house is not None:
                    env["PYTHONPATH"] = str(house)
                r = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests/product"],
                                   cwd=str(tgt), env=env, capture_output=True, text=True)
                return r.returncode, r.stdout + r.stderr

            code, out = run(None)
            self.assertNotEqual(code, 0, out[-2000:])
            self.assertIn("mirumeai-gdm-inspection-engine-contract が入っていません", out)
            base = Path(td) / "houses"
            code, out = run(_fake_contracts(base / "ok"))
            self.assertEqual(code, 0, out[-2000:])
            self.assertNotIn("skipped", out)
            # 判定側で足した群（受けの表に無い鍵）の名指しは、 判定の venv に問う形の版では落とさない（#699）
            added = 'PARTS = ra.Parts(dist=PROG, names={"web_extensions": ("p1",)})\n'
            assembly.write_text(assembly.read_text(encoding="utf-8").replace(parts, added), encoding="utf-8")
            code, out = run(_fake_contracts(base / "added", designations=("extra_checks",)))
            self.assertEqual(code, 0, out[-2000:])
            self.assertNotIn("skipped", out)
            current = added
            for name, house, keys, needle in (
                    ("撮像側の版", _fake_contracts(base / "old", engine="0.28.0"), None,
                     "mirumeai-gdm-inspection-engine-contract の版が versions.yaml と違います"),
                    ("判定側の版", _fake_contracts(base / "judge", judge="0.28.1"), None,
                     "mirumeai-gdm-inspection-contract の版が versions.yaml と違います"),
                    ("公開の面", _fake_contracts(base / "public", drop=("Plan",)), None, "test_the_public_face_table"),
                    ("問わない版の名指しの鍵", _fake_contracts(base / "keys", designations=("extra_checks",), asks=False),
                     added, "test_the_part_designations"),
                    ("問わない版", _fake_contracts(base / "unasked", asks=False), None,
                     "test_the_chosen_version_asks_the_judge_venv"),
                    ("名指しの鍵の形", _fake_contracts(base / "shape"),
                     'PARTS = ra.Parts(dist=PROG, names={"Web-Extensions": ("p1",)})\n', "test_the_part_designations")):
                with self.subTest(name=name):
                    want = keys or parts
                    assembly.write_text(assembly.read_text(encoding="utf-8").replace(current, want), encoding="utf-8")
                    current = want
                    code, out = run(house)
                    self.assertNotEqual(code, 0, out[-2000:])
                    self.assertIn(needle, out)
            # 製品の画面が書く道（#736）: 両 Core の公開の表の和と、 製品の口の範囲（SPACES）の中なら通り、 外れたら落ちる
            assembly.write_text(assembly.read_text(encoding="utf-8").replace(current, parts), encoding="utf-8")
            screens = tgt / "tests/product/test_screen_calls.py"
            unset_spaces = 'SPACES: "tuple[str, ...]" = ()\n'
            self.assertEqual(screens.read_text(encoding="utf-8").count(unset_spaces), 1)
            screen = tgt / "src/example_part/static/screen.html"
            screen.parent.mkdir(parents=True)
            both = '<script>fetch("/api/engine_public"); fetch("/api/judge_public");</script>\n'
            screen.write_text(both, encoding="utf-8")
            house = _fake_contracts(base / "screens")
            code, out = run(house)
            self.assertEqual(code, 0, out[-2000:])
            self.assertNotIn("skipped", out)
            screen.write_text(both + '<script>fetch("/api/example_part/items");</script>\n', encoding="utf-8")
            code, out = run(house)
            self.assertNotEqual(code, 0, out[-2000:])
            self.assertIn("test_the_screens_call_only_public_routes", out)
            self.assertIn("/api/example_part/items", out)
            screens.write_text(screens.read_text(encoding="utf-8").replace(
                unset_spaces, 'SPACES: "tuple[str, ...]" = ("/api/example_part",)\n'), encoding="utf-8")
            code, out = run(house)
            self.assertEqual(code, 0, out[-2000:])

    def test_the_range_test_holds_both_ends(self) -> None:
        """**雛形の範囲の試験は、 選んだ版を含むだけでなく、 下限が選んだ版と同じ MAJOR.MINOR の版（「.0」から選んだ版まで。
        MirumeAI/development-docs#1192 の決定 2a。 #563）・上限が次の 2 つ目の数かも照らす**（#246）。

        作った Repository で Core を選び（`versions.yaml`）、 `cores.py` の範囲をいくつかの形に書いて、 雛形の
        `tests/product/test_doctor.py` の `VersionsTest` を流す。 広すぎる範囲・下限か上限がずれた範囲を落とし、 範囲を
        広げる Pull Request の形（上限を 1 段だけ上げる）は受ける。
        """
        _need_yaml(self)
        a40 = "a" * 40
        chosen = ("schema_version: 3\n"
                  "gdm_inspection_engine:\n  repository: MirumeAI/GDM-inspection-engine\n"
                  f"  tag: v0.12.0\n  commit: {a40}\n"
                  "gdm_inspection:\n  repository: MirumeAI/GDM-inspection\n"
                  f"  tag: v1.3.2\n  commit: {a40}\n")
        unset = "    DIST_IA: None,\n    DIST_PDM: None,\n"
        cases = {
            (("0.12.0", "0.13"), ("1.3.2", "1.4")): None,
            (("0.1.0", "1.0"), ("1.3.2", "1.4")): "範囲の下限は、 選んだ版と同じ 0.12 の版（ふつうは 0.12.0）にします",
            (("0.12.0", "1.0"), ("1.3.2", "1.4")): "範囲の上限は、 次の 2 つ目の数 0.13（範囲を広げる Pull Request ではその次の 0.14）にします",
            # 範囲を広げる Pull Request（versions.yaml は前の版のまま。 上限を 1 段だけ上げる）は受ける。 2 段は落とす
            (("0.12.0", "0.14"), ("1.3.2", "1.5")): None,
            (("0.12.0", "0.15"), ("1.3.2", "1.4")): "範囲の上限は、 次の 2 つ目の数 0.13（範囲を広げる Pull Request ではその次の 0.14）にします",
            # 下限は選んだ版と同じ MAJOR.MINOR の「.0」から選んだ版まで（#1192 の決定 2a）。 PATCH の選び直しで範囲を直さない
            (("0.12.0", "0.13"), ("1.3.0", "1.4")): None,
            (("0.12.0", "0.13"), ("1.3.1", "1.4")): None,
            (("0.12.0", "0.13"), ("1.2.0", "1.4")): "範囲の下限は、 選んだ版と同じ 1.3 の版（ふつうは 1.3.0）にします",
            (("0.12.0", "0.13"), ("1.3.5", "1.4")): "選んだ版 1.3.2 が範囲の外です",
            (("0.12.0", "0.13"), ("1.3.2", "1.3.3")): "範囲の上限は、 次の 2 つ目の数 1.4（範囲を広げる Pull Request ではその次の 1.5）にします",
        }
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            cores = tgt / "src/example_part/cores.py"
            text = cores.read_text(encoding="utf-8")
            self.assertEqual(text.count(unset), 1)
            (tgt / "versions.yaml").write_text(chosen, encoding="utf-8")
            for (ia, pdm), needle in cases.items():
                with self.subTest(ia=ia, pdm=pdm):
                    cores.write_text(text.replace(unset, f"    DIST_IA: {ia!r},\n    DIST_PDM: {pdm!r},\n"),
                                     encoding="utf-8")
                    r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                                        "tests.product.test_doctor.VersionsTest"], cwd=str(tgt),
                                       capture_output=True, text=True)
                    out = r.stdout + r.stderr
                    self.assertIn("Ran 1 test", out)
                    if needle is None:
                        self.assertEqual(r.returncode, 0, out[-2000:])
                    else:
                        self.assertNotEqual(r.returncode, 0, out[-2000:])
                        self.assertIn(needle, out)


    def test_the_launch_test_holds_the_base_version(self) -> None:
        """**雛形の骨組みの試験は、 撮像側の範囲の下限が、 起動の土台と組み立ての部品の口と守りがそろった版より前なら落とす**
        （#444）。 作った Repository で `cores.py` の撮像側の範囲を書き、 雛形の `tests/product/test_launch.py` の
        `RangeTest` を、 その Repository の根から名指しで流す（偽物の置き場を読み込めることも確かめる。 偽物の選び手は
        `versions.yaml` を PyYAML で読む。 #648）。"""
        _need_yaml(self)
        unset = "    DIST_IA: None,\n"
        cases = {("0.19.0", "0.20"): "より前です", ("0.12.0", "0.13"): "より前です", ("0.20.0", "0.21"): "より前です",
                 ("0.27.0", "0.28"): "より前です", ("0.28.0", "0.29"): "より前です", ("0.28.1", "0.29"): None,
                 ("0.29.0", "0.30"): None}
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            cores = tgt / "src/example_part/cores.py"
            text = cores.read_text(encoding="utf-8")
            self.assertEqual(text.count(unset), 1)
            self.assertIn('BASE_SINCE = "0.28.1"\n', text)
            for ia, needle in cases.items():
                with self.subTest(ia=ia):
                    cores.write_text(text.replace(unset, f"    DIST_IA: {ia!r},\n"), encoding="utf-8")
                    r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                                        "tests.product.test_launch.RangeTest"], cwd=str(tgt),
                                       capture_output=True, text=True)
                    out = r.stdout + r.stderr
                    self.assertIn("Ran 3 tests", out)
                    if needle is None:
                        self.assertEqual(r.returncode, 0, out[-2000:])
                    else:
                        self.assertNotEqual(r.returncode, 0, out[-2000:])
                        self.assertIn(needle, out)


#: 試験の作り物の約束の配布物の撮像側の偽物（雛形の偽物を、 約束の配布物の名前と形で出す。 Core のコードを写さない）。
#: `asks` が偽なら、 判定の venv に問う形（`AssembleRequest.ai_python`。 撮像側 v0.28.0 から）の無い前の版の形にする（#699）
FAKE_CONTRACT_TESTING = """\
import dataclasses
import types
from contextlib import contextmanager

import core_fakes as _f
import test_no_core_import as _t
from core_fakes import (PARENT, Fakes, Product, Machine, Assembled, Refused, Failed, RecipeError,
                        AssemblyError, Parts, Case, MachineConfig, ProductRecipe, ProductFiles, Draft)

product_launch = types.SimpleNamespace(__all__=sorted(_t.PUBLIC["product_launch"] - set({drop!r})))
recipe_assembly = types.SimpleNamespace(__all__=sorted(_t.PUBLIC["recipe_assembly"] - set({drop!r})))
if {asks!r}:
    AssembleRequest = _f.AssembleRequest
else:
    AssembleRequest = dataclasses.make_dataclass(
        "AssembleRequest", [(f.name, f.type) for f in dataclasses.fields(_f.AssembleRequest) if f.name != "ai_python"],
        frozen=True)


@contextmanager
def installed(forget=()):
    assert tuple(forget) == _f.CASE_MODULES, forget
    with _f.installed() as fakes:
        fakes.recipe_assembly.DESIGNATIONS = {designations!r}
        fakes.product_launch.AssembleRequest = AssembleRequest
        yield fakes
"""


#: 試験の作り物の約束の配布物の公開の HTTP の表と画面の照らし（両 Core。 表は口 1 つだけ。 照らしは、 引用符で囲んだ `/api/`
#: の下の道が、 表・`also`・`spaces` のどれかの中かだけを見る小さな物で、 Core のコードを写さない。 MirumeAI/.github#736）
FAKE_CONTRACT_HTTP = """\
import re
import types
from pathlib import Path

PUBLIC_HTTP = (types.SimpleNamespace(path={path!r}),)


def check_screen_calls(files, *, spaces=(), also=()):
    known = {{row.path for row in PUBLIC_HTTP + tuple(also)}}
    seen, outside = [], []
    for f in files:
        for path in re.findall("[\\\\x22\\\\x27](/api/[^\\\\x22\\\\x27?]*)", Path(f).read_text(encoding="utf-8")):
            seen.append((str(f), path))
            if path not in known and not any(path == s or path.startswith(s + "/") for s in spaces):
                outside.append(path)
    if outside:
        raise ValueError("公開の表に無い道: " + " ".join(outside))
    return seen
"""


def _fake_contracts(dst: Path, engine: str = "0.28.1", judge: str = "0.28.0", drop: tuple = (),
                    designations: tuple = ("extra_checks", "extract_methods", "web_extensions"),
                    asks: bool = True) -> Path:
    """試験の作り物の両 Core の約束の配布物の置き場（PYTHONPATH に渡す。 版は dist-info の METADATA。 `engine` は撮像側・
    `judge` は判定側の版）。"""
    for name, version in (("mirumeai_gdm_inspection_engine_contract", engine), ("mirumeai_gdm_inspection_contract", judge)):
        (dst / name).mkdir(parents=True)
        (dst / name / "__init__.py").write_text("", encoding="utf-8")
        info = dst / f"{name}-{version}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name.replace('_', '-')}\nVersion: {version}\n\n",
                                       encoding="utf-8")
    (dst / "mirumeai_gdm_inspection_engine_contract" / "testing.py").write_text(
        FAKE_CONTRACT_TESTING.format(drop=drop, designations=designations, asks=asks), encoding="utf-8")
    for name, path in (("mirumeai_gdm_inspection_engine_contract", "/api/engine_public"),
                       ("mirumeai_gdm_inspection_contract", "/api/judge_public")):
        (dst / name / "http.py").write_text(FAKE_CONTRACT_HTTP.format(path=path), encoding="utf-8")
    return dst


def _load_install_tool(name: str):
    """据え付けの道具（`deploy/bundle/`。 案件の写しの正本）を名前を指して読む。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"_t_{name}", ROOT / "deploy" / "bundle" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheInstallToolsFitTheTemplateTest(unittest.TestCase):
    """**据え付けの道具の既定が、 雛形から作った案件に合うこと**（#237）。

    道具は案件に依る所を案件の根の `pyproject.toml` から読み、 機体に置く根の物の既定の並び
    （`install_set.TREE_TOP`）を持つ。 雛形の根に物を足したのに並びを直し忘れると、 機体に置く
    物が黙って欠ける（逆に、 開発の機体だけの物が入る）。 道具の写しは案件の Repository にあり、
    そこには雛形が無いので、 ここで照らす。
    """

    #: 開発の機体だけの根の物（期待値は道具の定数から取らない）
    DEV_ONLY = {".claude", "dev", "experiments"}
    #: 雛形の根にあるが、 既定の並びにも開発の機体だけの物にも入れない物。 機体に要るかを案件が決め、 要るなら根の
    #: `pyproject.toml` の install-set-extra に書く（据え付けの道具の試験の、 案件が足す物の例も `docs`）。 #393 で
    #: 雛形に納品書類の作業場所（`docs/マニュアル_仕様書/`）を足した。 今ある案件には、 install-set-extra に `docs` を
    #: 書いて機体へ運ぶ物があり、 どちらかの並びに入れると、 その案件の一式を作る道具が止まる（並べ方を変えるかは
    #: 道具の Pull Request で決める）。 #444 で、 作る道具が依存の宣言漏れの検査の許し（`.ci-imports-allow`）を作るように
    #: した。 CI の検査だけが読み、 機体では使わないので、 既定の並びに入れない。 #586 で雛形に足した試しの道具のコードの
    #: 置き場（`experiments/`。 MirumeAI/development-docs#1214 の決定 1-a）は、 開発の機体で流し機体では使わないので、
    #: #809 で開発の機体だけの物（`install_set.DEV_ONLY`）に入れた（install-set-extra に書いても断る）
    CASE_DECIDES = {"docs", N.IMPORTS_ALLOW}
    #: 前の雛形から作った案件の根にあり、 今の最初の中身に無いが、 既定の並びに残す物。 `scripts` は、 ガードの回帰テストの
    #: 写しの置き場だった（MirumeAI/.github#604 で写さなくなり、 今ある案件の写しも写しの同期で消す）。 既定の並びは木に
    #: 無い物を入れないので、 残しても一式は変わらない。 案件が `scripts/` にほかの物を置いて機体へ運んでいるかもしれず、
    #: 外すと機体に置く物が変わるので、 外すかは据え付けの道具の Pull Request で決める
    FORMER = {"scripts"}

    def test_the_default_list_is_the_root_of_the_first_content(self) -> None:
        """既定の並びは、 雛形から作った最初の中身の根の物から、 開発の機体だけの物と、 案件が決める物を除いた物。
        案件が決める物は、 install-set-extra に書ける。"""
        IS = _load_install_tool("install_set")
        roots = {rel.split("/", 1)[0] for rel in PLAN.tree}
        self.assertLessEqual(self.DEV_ONLY | self.CASE_DECIDES, roots)
        self.assertFalse(self.FORMER & roots)
        self.assertEqual(sorted(IS.TREE_TOP), sorted((roots | self.FORMER) - self.DEV_ONLY - self.CASE_DECIDES))
        self.assertEqual(set(IS.DEV_ONLY), self.DEV_ONLY)
        for name in sorted(self.CASE_DECIDES):
            with self.subTest(name=name):
                self.assertEqual(IS.tree_list({"install_set_extra": [name]}), IS.TREE_TOP + (name,))

    def test_the_first_content_is_read_by_the_install_tools(self) -> None:
        """最初の中身の `pyproject.toml` を道具の読み方で読め（案件の名前と Python の名前。 extra・部品の登録・
        一式に足す物は無い）、 `versions.yaml` は道具の読む字のままの書き方で、 形の版 3 の Core の節の鍵（#274）。"""
        IV = _load_install_tool("install_venvs")
        IS = _load_install_tool("install_set")
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td)
            for rel in ("pyproject.toml", "versions.yaml"):
                (tgt / rel).write_bytes(PLAN.tree[rel][1])
            declaration = IV.read_declaration(tgt)
            self.assertEqual(declaration, {"name": "example-part", "package": "example_part", "extras": [],
                                           "parts": {}, "install_set_extra": [],
                                           "build_requires": ["setuptools==84.2.1", "wheel==0.48.0"], "build_wheels": {}})
            # 組み立ての道具は、 製品の束を作る道具が読める形（版を固定した 名前==版）で書いてある
            PB = _load_install_tool("make_product_bundle")
            self.assertTrue(all(PB.BUILD_PIN.fullmatch(r) for r in declaration["build_requires"]))
            self.assertIn(f"src/{declaration['package']}/__init__.py", PLAN.tree)
            self.assertEqual(IS.tree_list(declaration), IS.TREE_TOP)
            got = IV.versions_sections(tgt / "versions.yaml")
            self.assertEqual(set(got), set(IV.CORES))
            self.assertEqual(set(got), {"gdm_inspection_engine", "gdm_inspection"})       # 形の版 3 の鍵（#281）

    def test_the_workflow_runs_the_install_tool_tests(self) -> None:
        """**呼ばれていなければ意味が無い。** 正本の検査が、 据え付けの道具の試験を道具と同じ形（`-I -B`）で流す。"""
        wf = (ROOT / ".github/workflows/basic-checks.yml").read_text(encoding="utf-8")
        self.assertIn("python -I -B -m unittest discover -s deploy/bundle -p 'test_*.py'", wf)


def _load_dev_venv_tool():
    """開発の機体の venv の道具（`dev/make_venvs.py`。 案件へ写さず、 正本から流す。 #406）を道を指して読む。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_t_make_venvs", ROOT / "dev" / "make_venvs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheDevVenvToolWaitsForTheCoreVersionsTest(unittest.TestCase):
    """**開発の機体の venv の道具は、 雛形から作った案件には写さないこと**（#237。 #406 からは、 どの案件にも写さず、
    `.github` の clone から `--repo` で流す）。

    道具は案件に依る所を案件の根の `pyproject.toml` から読み、 Core の版を `versions.yaml` から選ぶ。
    雛形から作った最初の中身は宣言を読めるが、 Core の版がまだ無いので、 道具は venv を作らずに止まる。
    道具の試験は案件の Repository を `CI_ROOT` にして流れ、 そこには雛形が無いので、 ここで照らす。
    """

    def test_the_first_content_is_read_but_has_no_core_versions(self) -> None:
        MV = _load_dev_venv_tool()
        self.assertNotIn("dev/make_venvs.py", N.FROM_CANONICAL)
        self.assertNotIn("dev/make_venvs.py", PLAN.tree)
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td)
            for rel in ("pyproject.toml", "versions.yaml"):
                (tgt / rel).write_bytes(PLAN.tree[rel][1])
            declaration = MV.read_declaration(tgt)
            self.assertEqual(declaration, {"name": "example-part", "package": "example_part", "extras": [], "parts": {}})
            self.assertIn(f"src/{declaration['package']}/__init__.py", PLAN.tree)
            # 道具は venv を作った後に `python -I -m <Python の名前> doctor` を流すので、 `__main__.py` が要る（#550）
            self.assertIn(f"src/{declaration['package']}/__main__.py", PLAN.tree)
            self.assertEqual(set(MV.CORES), set(MV._versions_yaml_sections(tgt / "versions.yaml")))
            with self.assertRaisesRegex(MV.Stop, "Core の版を選んでから流す"):
                MV.read_pins(tgt)

    def test_the_workflow_runs_the_dev_venv_tool_tests(self) -> None:
        """**呼ばれていなければ意味が無い。** 正本の検査が、 開発の機体の venv の道具の試験を `-I -B` で流す。"""
        wf = (ROOT / ".github/workflows/basic-checks.yml").read_text(encoding="utf-8")
        self.assertIn("python -I -B -m unittest discover -s dev -p 'test_*.py'", wf)


class EverySharedFileIsDecidedTest(unittest.TestCase):

    def test_copied_files_are_compared(self) -> None:
        """写すものはすべて照合の対象（写した後のずれを CI が見つける）。"""
        self.assertLessEqual(set(N.FROM_CANONICAL), set(C.SHARED))

    def test_the_rest_has_a_reason(self) -> None:
        """**照合の対象を足したら、 顧客案件へ写すかを決めること。**

        決めないまま足すと、 新しい案件にだけ入らず、 照合でも見つからない
        （持っていないファイルは照合しない）。
        """
        self.assertEqual(set(C.SHARED) - set(N.FROM_CANONICAL),
                         set(N.NOT_FOR_CUSTOMER))
        for rel, why in N.NOT_FOR_CUSTOMER.items():
            with self.subTest(file=rel):
                self.assertTrue(why.strip())


class TheRulesAreWrittenOutTest(unittest.TestCase):
    """**運用の決まりを、 script の定数とは別にここへ書く。**

    script の定数どうしを比べるだけでは、 定数を書き換えても通ってしまう。
    """

    def test_squash_only_and_delete_the_branch(self) -> None:
        """Merge は Squash and merge だけ（CLAUDE.md）。 merge 後に Branch を消す。"""
        for key, value in (("allow_squash_merge", True),
                           ("allow_merge_commit", False),
                           ("allow_rebase_merge", False),
                           ("delete_branch_on_merge", True)):
            with self.subTest(key=key):
                self.assertIs(N.REPO_SETTINGS[key], value)

    def test_the_teams(self) -> None:
        """Team は 2 つ（development-docs の D12）。"""
        self.assertEqual(dict(N.TEAMS),
                         {"developers": "push", "maintainers": "admin"})

    def test_the_classification(self) -> None:
        """分類は group=customer だけ（稼働しても変えない。 #195）。"""
        self.assertEqual(N.PROPERTIES, {"group": "customer"})


class TheClassificationPassesTheAuditTest(unittest.TestCase):
    """分類の値と組が、 監査の規則に合うこと。 判定は org_audit そのもの。"""

    def _findings(self, props: dict) -> list:
        repo = {"private": True, "archived": False, "default_branch": "main",
                "properties": props,
                "files": {f: True for f in A.REQUIRED_FILES},
                "protection": None, "required_checks": None,
                "plan_limited": []}
        org = {"plan": "free",
               "properties": {p["property_name"]: {
                   "required": p["required"], "default": p["default_value"],
                   "values": p["allowed_values"]}
                   for p in _schema()},
               "issue_types": None, "issue_fields": [],
               "teams": {s: [] for s, _ in N.TEAMS}}
        findings, _ = A.classify(org, {NAME: repo}, {})
        return [f["code"] for f in findings if f["repo"] == NAME]

    def test_the_planned_value_has_no_findings(self) -> None:
        self.assertEqual(self._findings(dict(N.PROPERTIES)), [])

    def test_another_group_is_found(self) -> None:
        """顧客案件の Repository の group を変えると、 監査が見つける。"""
        self.assertEqual(self._findings({"group": "platform"}),
                         ["customer_repo_group"])


class ThePlanChangesNothingTest(unittest.TestCase):

    def test_it_only_reads(self) -> None:
        fake = FakeGh(_fresh())
        code, out = _main([NAME], fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(fake.writes(), [])
        self.assertIn("まだ何も変えていません", out)
        for word in ("Repository を作る", "分類", "Squash", "Team",
                     "Dependabot", "Pull Request", N.SETTINGS):
            self.assertIn(word, out)

    def test_an_old_clone_is_stopped(self) -> None:
        """古い clone から写すと、 最初の Pull Request の照合で必ず落ちる。"""
        code, out = _main([NAME], FakeGh(_fresh(sha="0" * 40)))
        self.assertEqual(code, 1, out)
        self.assertIn("git pull", out)

    def test_what_cannot_be_read_is_not_ok(self) -> None:
        """**確かめられなかったものを OK にしない。**"""
        routes = _fresh()
        del routes[("GET", "/orgs/MirumeAI/properties/schema")]
        code, out = _main([NAME], FakeGh(routes))
        self.assertEqual(code, 1, out)
        self.assertIn("不明", out)


class ApplyTest(unittest.TestCase):

    def _apply(self, routes: dict) -> tuple:
        fake = FakeGh(routes)
        code, out = _main([NAME, "--apply"], fake)
        return code, out, fake

    def test_it_does_everything_in_order(self) -> None:
        code, out, fake = self._apply({**_fresh(), **_writes_ok()})
        self.assertEqual(code, 0, out)
        w = fake.writes()
        self.assertEqual([(m, p) for m, p, _ in w], [
            ("POST", "/orgs/MirumeAI/repos"),
            ("PATCH", f"{REPO}/properties/values"),
            ("PATCH", REPO),
            ("PUT", f"/orgs/MirumeAI/teams/developers/repos/MirumeAI/{NAME}"),
            ("PUT", f"/orgs/MirumeAI/teams/maintainers/repos/MirumeAI/{NAME}"),
            ("PUT", f"{REPO}/vulnerability-alerts"),
            ("POST", f"{REPO}/git/trees"),
            ("POST", f"{REPO}/git/commits"),
            ("POST", f"{REPO}/git/refs"),
            ("POST", f"{REPO}/pulls"),
        ])
        create = w[0][2]
        self.assertIs(create["private"], True)
        self.assertIs(create["auto_init"], True)
        self.assertEqual(create["custom_properties"], N.PROPERTIES)
        self.assertEqual({p["property_name"]: p["value"]
                          for p in w[1][2]["properties"]}, N.PROPERTIES)
        self.assertEqual(w[2][2], N.REPO_SETTINGS)
        self.assertEqual([w[3][2], w[4][2]],
                         [{"permission": "push"}, {"permission": "admin"}])
        tree = w[6][2]
        self.assertEqual(tree["base_tree"], "c" * 40)
        self.assertEqual({e["path"] for e in tree["tree"]}, set(PLAN.tree))
        self.assertEqual(w[7][2]["parents"], ["b" * 40])
        self.assertIn(f"{NAME}/pull/1", out)
        self.assertIn("--check", out)
        self.assertIn("customer-profile.yaml が雛形の値の無い初期形のままであることを確かめたら", out)
        self.assertIn("作成者が自分で確かめてよい", out)

    def test_the_classification_goes_with_the_creation(self) -> None:
        """**作る要求に、 計画の分類の値を全部入れる**（#179）。 明示の値を要する
        定義に変わっても作れる。"""
        routes = {**_fresh(), **_writes_ok()}
        routes[("GET", "/orgs/MirumeAI/properties/schema")] = (
            200, _schema(explicit=True))
        fake = FakeGh(routes)
        code, out = _main([NAME, "--apply"], fake)
        self.assertEqual(code, 0, out)
        want = {"group": "customer"}
        w = fake.writes()
        self.assertEqual(w[0][2]["custom_properties"], want)
        self.assertEqual({p["property_name"]: p["value"]
                          for p in w[1][2]["properties"]}, want)

    def test_the_old_classification_options_are_gone(self) -> None:
        """前の分類の引数（`--domain`・`--criticality`）は無い（#195）。"""
        for opt in ("--domain", "--criticality"):
            with self.subTest(opt=opt), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                _main([NAME, opt, "x"], FakeGh(_fresh()))

    def test_the_fake_refuses_like_github(self) -> None:
        """偽の gh は、 明示の値を要する分類の無い作る要求を断る。 この断りが
        無いと、 上の試験は値を渡し忘れた道具でも通る。"""
        routes = {**_fresh(), **_writes_ok()}
        routes[("GET", "/orgs/MirumeAI/properties/schema")] = (
            200, _schema(explicit=True))
        fake = FakeGh(routes)
        body = json.dumps({"name": NAME, "private": True}).encode()
        r = fake(["api", "-X", "POST", "/orgs/MirumeAI/repos"], body)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"'group' requires an explicit value", r.stderr)
        self.assertIn(b"(HTTP 422)", r.stderr)
        body = json.dumps({"name": NAME, "private": True,
                           "custom_properties": {"group": ""}}).encode()
        r = fake(["api", "-X", "POST", "/orgs/MirumeAI/repos"], body)
        self.assertEqual(r.returncode, 1, "空の値でも通した")

    def test_it_never_writes_main(self) -> None:
        """**main へ直接入れない。** Branch を作り、 Pull Request にする。"""
        code, out, fake = self._apply({**_fresh(), **_writes_ok()})
        self.assertEqual(code, 0, out)
        w = fake.writes()
        self.assertEqual(w[8][2]["ref"], f"refs/heads/{N.BRANCH}")
        self.assertNotEqual(N.BRANCH, "main")
        self.assertEqual((w[9][2]["base"], w[9][2]["head"]), ("main", N.BRANCH))
        for method, path, _ in w:
            self.assertNotIn("/git/refs/heads/", path, (method, path))
            self.assertNotIn("/contents/", path, (method, path))

    def test_a_problem_found_first_changes_nothing(self) -> None:
        """確かめた時点で NG があれば、 何も変えずに止める。"""
        routes = {**_fresh(), **_writes_ok()}
        routes[("GET", "/orgs/MirumeAI/teams/maintainers")] = (404, None)
        code, out, fake = self._apply(routes)
        self.assertEqual(code, 1, out)
        self.assertEqual(fake.writes(), [])
        self.assertIn("何も変えずに止めました", out)

    def test_a_failed_step_tells_how_to_go_on(self) -> None:
        """途中で止まったら、 そこで止め、 続きから行う方法を出す。"""
        routes = {**_fresh(), **_writes_ok()}
        team = f"/orgs/MirumeAI/teams/developers/repos/MirumeAI/{NAME}"
        routes[("PUT", team)] = (403, "Must have admin rights to Repository.")
        code, out, fake = self._apply(routes)
        self.assertEqual(code, 1, out)
        self.assertEqual(fake.writes()[-1][1], team, "止まった後も書き込んだ")
        self.assertIn("--apply --resume", out)
        self.assertIn("Must have admin rights", out)

    def test_the_owner_has_no_direct_permission_to_drop(self) -> None:
        """Owner が作ると直の協力者は付かない。 手順 7 は読むだけで飛ばす。"""
        code, out, fake = self._apply({**_fresh(), **_writes_ok()})
        self.assertEqual(code, 0, out)
        self.assertNotIn("DELETE", [m for m, _, _ in fake.writes()])
        self.assertIn("7/7  OK  直の権限: 直の協力者はいない（飛ばした）", out)

    def test_a_member_drops_the_direct_permissions_last(self) -> None:
        """**作業者が作ると、 作った人に直の admin が付きうる**（MirumeAI/development-docs#1477）。

        権限は Team だけに残す。 流した人を最後に外す（先に外すと、 ほかの人を外す権限が無くなる）。
        手順 6 までの書き込みの後に外す（途中で止まって `--resume` するときに権限が要る）。
        """
        routes = {**_fresh(), **_writes_ok()}
        del routes[("GET", "/orgs/MirumeAI/memberships/owner")]
        routes[("GET", "/user")] = (200, {"login": "worker"})
        routes[("GET", "/orgs/MirumeAI/memberships/worker")] = (
            200, {"role": "member", "state": "active"})
        routes[("GET", DIRECT)] = (200, [{"login": "worker"}, {"login": "helper"}])
        for who in ("worker", "helper"):
            routes[("DELETE", f"{REPO}/collaborators/{who}")] = (204, None)
        code, out, fake = self._apply(routes)
        self.assertEqual(code, 0, out)
        self.assertIn("MirumeAI の member（作れるのは、 Owner が Organization の設定で", out)
        w = [(m, p) for m, p, _ in fake.writes()]
        self.assertEqual(w[-3:], [("POST", f"{REPO}/pulls"),
                                  ("DELETE", f"{REPO}/collaborators/helper"),
                                  ("DELETE", f"{REPO}/collaborators/worker")])
        self.assertIn("2 人の直の権限を外した（権限は Team だけ）。 流した人の直の権限も外した", out)

    def test_who_may_not_create_is_stopped_before_any_write(self) -> None:
        """member でない・招待を承認していない・役を読めない人は、 何も変えずに止める。"""
        for got, word in (((404, None), "の member でない"),
                          ((200, {"role": "member", "state": "pending"}), "招待がまだ承認されていない"),
                          ((500, "error"), "役を確かめられない")):
            with self.subTest(word=word):
                routes = {**_fresh(), **_writes_ok()}
                routes[("GET", "/orgs/MirumeAI/memberships/owner")] = got
                code, out, fake = self._apply(routes)
                self.assertEqual(code, 1, out)
                self.assertEqual(fake.writes(), [])
                self.assertIn(word, out)

    def test_a_refused_creation_tells_how_to_go_on(self) -> None:
        """member の作成を Owner が許していないと、 GitHub が手順 1 で断る。 そこで止める。"""
        routes = {**_fresh(), **_writes_ok()}
        routes[("POST", "/orgs/MirumeAI/repos")] = (
            403, "You need admin access to the organization before adding a repository to it.")
        code, out, fake = self._apply(routes)
        self.assertEqual(code, 1, out)
        self.assertEqual([m for m, _, _ in fake.writes()], ["POST"])
        self.assertIn("1/7  NG  Repository", out)

    def test_the_body_follows_the_pull_request_template(self) -> None:
        tpl = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8")
        self.assertEqual(re.findall(r"^## .+$", N.pr_body(PLAN), re.M),
                         re.findall(r"^## .+$", tpl, re.M))


class TheAgentCannotApplyTest(unittest.TestCase):
    """**Claude Code の中からは `--apply` できない**（D5。 設定は人が変える）。

    hook は `gh api` の書き込みを止めるが、 この script の中で呼ぶ `gh` は
    見えない。 ここで止めないと、 hook を素通りして設定を変えられる。
    """

    def test_apply_is_refused_before_any_call(self) -> None:
        fake = FakeGh({**_fresh(), **_writes_ok()})
        code, out = _main([NAME, "--apply"], fake, env={"CLAUDECODE": "1"})
        self.assertEqual(code, 2, out)
        self.assertEqual(fake.calls, [], "断る前に API を呼んでいる")
        self.assertIn("Claude Code", out)

    def test_the_plan_is_allowed(self) -> None:
        code, out = _main([NAME], FakeGh(_fresh()), env={"CLAUDECODE": "1"})
        self.assertEqual(code, 0, out)


class ResumeTest(unittest.TestCase):

    def test_an_existing_repository_needs_resume(self) -> None:
        routes = {**_fresh(), **_writes_ok()}
        routes[("GET", REPO)] = (200, {"name": NAME, "default_branch": "main"})
        fake = FakeGh(routes)
        code, out = _main([NAME, "--apply"], fake)
        self.assertEqual(code, 1, out)
        self.assertEqual(fake.writes(), [])
        self.assertIn("--resume", out)

    def test_resume_skips_what_is_done_and_keeps_values(self) -> None:
        """**入っている値を上書きしない。** 人が直した値を黙って戻さない。
        空なら入れ、 同じ値（既定値）なら飛ばす。"""
        for current, written, note in (
                ([], {"group": "customer"}, None),
                ([{"property_name": "group", "value": "customer"}], {}, None),
                ([{"property_name": "group", "value": "platform"}], {},
                 "group=platform")):
            with self.subTest(current=current):
                routes = {**_fresh(), **_writes_ok()}
                routes[("GET", REPO)] = (
                    200, {"name": NAME, "default_branch": "main"})
                routes[("GET", f"{REPO}/properties/values")] = (200, current)
                routes[("GET", PR_LIST)] = (200, [
                    {"state": "open", "merged_at": None,
                     "html_url": f"https://github.com/MirumeAI/{NAME}/pull/1"}])
                fake = FakeGh(routes)
                code, out = _main([NAME, "--apply", "--resume"], fake)
                self.assertEqual(code, 0, out)
                w = fake.writes()
                self.assertNotIn(("POST", "/orgs/MirumeAI/repos"),
                                 [(m, p) for m, p, _ in w])
                props = {p["property_name"]: p["value"]
                         for m, p_, b in w if p_.endswith("/properties/values")
                         for p in b["properties"]}
                self.assertEqual(props, written)
                if note:
                    self.assertIn(note, out)
                self.assertFalse([p for m, p, _ in w if m == "POST"],
                                 "Pull Request があるのに作り直した")

    def test_resume_needs_apply(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            N.main([NAME, "--resume"], env={}, api=N.Api(FakeGh({})), src=SRC)


class CheckTest(unittest.TestCase):

    @staticmethod
    def _check(routes: dict) -> tuple:
        """監査は省く（監査そのものは test_a_good_repository で通す）。"""
        fake = FakeGh(routes)
        out = io.StringIO()
        with redirect_stdout(out):
            code = N.check(N.Api(fake), PLAN,
                           audit=lambda api, name: ([], [], [], True))
        return code, out.getvalue(), fake

    def test_a_good_repository_passes_reading_only(self) -> None:
        """監査まで通して、 書き込みが 1 つも無いこと。"""
        fake = FakeGh(_created())
        code, out = _main([NAME, "--check"], fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(fake.writes(), [])
        self.assertIn("Organization 監査の所見なし", out)
        self.assertIn("問題ありません", out)

    def test_before_the_merge(self) -> None:
        """最初の Pull Request を merge する前は、 そう分かること。"""
        routes = _created()
        routes[("GET", f"{REPO}/git/trees/main?recursive=1")] = (
            200, {"tree": [{"path": "README.md", "type": "blob"}]})
        for f in A.REQUIRED_FILES:
            routes[("GET", f"{REPO}/contents/{f}")] = (404, None)
        code, out = _main([NAME, "--check"], FakeGh(routes))
        self.assertEqual(code, 1, out)
        self.assertIn("まだ merge されていない", out)
        self.assertIn("CLAUDE.md が無い", out)            # 監査も見つける

    def test_a_merge_commit_is_found(self) -> None:
        code, out, _ = self._check(_created(allow_merge_commit=True))
        self.assertEqual(code, 1, out)
        self.assertIn("allow_merge_commit=True", out)

    def test_dependabot_off_is_found(self) -> None:
        routes = _created()
        routes[("GET", f"{REPO}/vulnerability-alerts")] = (404, None)
        code, out, _ = self._check(routes)
        self.assertEqual(code, 1, out)
        self.assertIn("Dependabot Alerts が無効", out)

    def test_a_missing_team_is_found(self) -> None:
        routes = _created()
        routes[("GET", f"{REPO}/teams")] = (
            200, [{"slug": "maintainers", "permission": "admin"}])
        code, out, _ = self._check(routes)
        self.assertEqual(code, 1, out)
        self.assertIn("developers=なし", out)

    def test_a_missing_profile_is_found(self) -> None:
        """宣言が main に無いと、 混入の検査を始める手順に入れない。 製品のパッケージの宣言が無いときは、 前の雛形で
        作った Repository には無いのが正しいことも添える（#216）。"""
        for rel in ("customer-profile.yaml", "pyproject.toml", N.DOCS_GITIGNORE):
            with self.subTest(rel=rel):
                routes = _created()
                routes[("GET", f"{REPO}/git/trees/main?recursive=1")] = (
                    200, {"tree": [{"path": p, "type": "blob"} for p in PLAN.tree if p != rel]})
                code, out, _ = self._check(routes)
                self.assertEqual(code, 1, out)
                self.assertIn(f"main に無い: {rel}", out)
                note = "前の雛形で作った Repository には製品のパッケージの骨組みが無いのが正しい"
                (self.assertIn if rel == "pyproject.toml" else self.assertNotIn)(note, out)
                # 納品書類の作業場所の骨組みは、 今ある案件へ案件ごとの Pull Request で足す（#393。 利用者の選択 1-a）
                note = "納品書類の作業場所の骨組みが無い。 案件ごとの Pull Request で足す"
                (self.assertIn if rel == N.DOCS_GITIGNORE else self.assertNotIn)(note, out)

    def test_a_changed_group_is_found_by_the_audit(self) -> None:
        """group を customer から変えると、 監査の所見で NG になる（#195）。"""
        routes = _created()
        changed = [{"property_name": "group", "value": "platform"}]
        routes[("GET", f"{REPO}/properties/values")] = (200, changed)
        routes[("GET", "/orgs/MirumeAI/properties/values")] = (
            200, [{"repository_name": NAME, "properties": changed}])
        code, out = _main([NAME, "--check"], FakeGh(routes))
        self.assertEqual(code, 1, out)
        self.assertIn("分類が作ったときの値と違う: group=platform", out)
        self.assertIn("customer- で始まる）なのに group=platform", out)

    def test_a_direct_collaborator_is_found_by_the_audit(self) -> None:
        """作った人の直の admin が残っていれば、 監査の所見として出る（判定を 2 つにしない）。"""
        routes = _created()
        routes[("GET", DIRECT)] = (200, [{"login": "worker"}])
        code, out = _main([NAME, "--check"], FakeGh(routes))
        self.assertEqual(code, 1, out)
        self.assertIn("直の協力者が 1 人いる", out)
        self.assertEqual(out.count("直の協力者が"), 1, out)


class TheIsolationStartsOffTest(unittest.TestCase):
    """**混入の検査を、 人の確認の前に始めない。**

    作った直後は、 宣言が値の無い初期形（状態は人の確認待ち）で、 混入の照合は
    無効。 期待値は script の定数から取らない（取ると、 定数を書き換えても通る）。
    """

    PROFILE = "customer-profile.yaml"
    WORKFLOW = ".github/workflows/basic-checks.yml"

    def _profile_text(self, tree: dict = None) -> str:
        return (tree or PLAN.tree)[self.PROFILE][1].decode("utf-8")

    def test_the_profile_starts_unverified(self) -> None:
        status = [ln.strip() for ln in self._profile_text().splitlines()
                  if re.match(r"\s*#\s*状態\s*[:：]", ln)]
        self.assertEqual(status, ["# 状態: REQUIRES HUMAN VERIFICATION"])
        self.assertEqual(self._profile_text().count("REQUIRES HUMAN VERIFICATION"), 1,
                         "印の語を状態の行の外に書くと、 印が残っているかを見誤る")
        self.assertNotIn("状態: VERIFIED", self._profile_text(),
                         "文字で探すと、 確認待ちの初期形でも確かめ済みに見える")

    def test_the_profile_has_no_values(self) -> None:
        """**値を推測して書かない。** 識別子（IP・製造番号・番地・トリガ・面・宛先）は空。"""
        _need_yaml(self)
        p = yaml.safe_load(self._profile_text())
        self.assertEqual(p["schema_version"], 1)
        self.assertIsNone(p["project"]["flow"])
        self.assertNotIn("inspection", p["project"])
        self.assertEqual(p["project"]["profiles"], [])
        self.assertEqual(p["capabilities"], {"plc": None, "nas": None, "ai": None})
        self.assertEqual(p["equipment"], {"cameras": []})
        self.assertEqual(p["plc"], {"endpoints": [], "addresses": []})
        for key in ("endpoints", "triggers", "faces", "extensions"):
            with self.subTest(key=key):
                self.assertEqual(p[key], [])
        self.assertEqual(p["config_files"], {"extra": []})

    def test_the_empty_profile_never_passes(self) -> None:
        """**初期形のままでは合格にならない**（報告だけの形でも、 照らせずに 2）。"""
        _need_yaml(self)
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            for args in (("--report-only",), ()):
                with self.subTest(args=args):
                    code, out = _isolation(tgt, *args)
                    self.assertEqual(code, 2, out)
                    self.assertIn("結果: ERROR", out)
            # 設定（新しい形のレシピ）を書いても、 宣言が初期形のままなら合格にならない
            case = tgt / CASE
            case.write_text(_fill_case(case.read_text(encoding="utf-8")), encoding="utf-8")
            code, out = _isolation(tgt)
            self.assertEqual(code, 2, out)
            self.assertIn("ERROR [profile-schema]", out)
            for v in EX_VALUES:
                self.assertNotIn(v, out)

    def test_the_new_form_is_the_default(self) -> None:
        """**雛形から作る Repository は、 新しい形（レシピ `recipes/case.yaml` と、 開発の機体の設定の見本
        `machines/dev.example.yaml`）で始まる**（#721。 MirumeAI/development-docs#630 の C5 で、 前の 2026-11-26 の利用者の
        選択 1-a〔#216。 まだ雛形に置かない〕を改めた）。 外観検査の準備の §6（見本を写す）が、 作った Repository で通る。
        case.yaml があるので、 混入の検査と記録の検査は新しい形として照らす。"""
        self.assertEqual(sorted(p for p in PLAN.tree if p.startswith(("recipes/", "machines/"))),
                         ["machines/README.md", DEV_EXAMPLE, "recipes/README.md", CASE])

    def test_the_recipe_has_no_values(self) -> None:
        """**値を推測して書かない。** レシピは、 案件の名前（Repository の名前から作る）のほかは、 人が決めて書く値
        （検査の性質と、 PLC・NAS・AI を使うか。 Core が既定を持たない）の空の行だけ。 骨組みのままでは、 雛形の組み立て器
        （`check_decided`）と混入の検査が止まる。"""
        _need_yaml(self)
        recipe = yaml.safe_load(PLAN.tree[CASE][1].decode("utf-8"))
        self.assertEqual(recipe, {"schema_version": 1, "case": {"name": PLAN.case},
                                  "profile": {"flow": None, "plc": {"enabled": None}, "nas": {"enabled": None},
                                              "ai": {"enabled": None}}})
        self.assertEqual(PLAN.case, "example-part")
        self.assertNotIn(N.PLACEHOLDER.encode("utf-8"), PLAN.tree[CASE][1])

    def test_the_machine_example_has_no_values(self) -> None:
        """**見本には値を入れない**（IP・製造番号を書かない。 道は `/path/to/` の形。 デモの宣言とデータの起点を書かない。
        機体の記号とポートは空で、 写したままでは組み立ての部品が読まない）。 種類は開発の機体（`kind: dev`）。"""
        _need_yaml(self)
        example = yaml.safe_load(PLAN.tree[DEV_EXAMPLE][1].decode("utf-8"))
        self.assertEqual(example, {"schema_version": 1, "machine": {"symbol": None, "kind": "dev"},
                                   "work_root": "/path/to/work_root", "weights_root": "/path/to/weights",
                                   "ports": {"ui": None, "gdm": None}, "extra_origins": [], "profile": {}})

    def test_the_skeleton_is_whole(self) -> None:
        """**製品のパッケージの骨組みがそろっている**（#216）。 欠けていれば作らない。"""
        for rel in ("pyproject.toml", "src/case_package/__init__.py"):
            with self.subTest(rel=rel):
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({rel: None}))
                self.assertIn(rel.replace("case_package", "example_part"), str(cm.exception))

    def test_a_readme_without_a_lead_sentence_is_refused(self) -> None:
        """**Repository の説明は README の冒頭の 1 文から作る**（#769）。 冒頭の文が無い・GitHub の上限を
        超える雛形では作らずに止める（About と README がずれた形で作らない）。"""
        readme = (SRC.root / N.TEMPLATE / "README.md").read_text(encoding="utf-8")
        lines = readme.splitlines(keepends=True)
        head = next(i for i, ln in enumerate(lines) if ln.startswith("# "))
        lead = next(i for i in range(head + 1, len(lines)) if lines[i].strip())
        no_lead = "".join(lines[:lead] + lines[lead + 1:])
        too_long = "".join(lines[:lead] + ["あ" * 351 + "。\n"] + lines[lead + 1:])
        for name, text, word in (("冒頭の文が無い", no_lead, "冒頭の 1 文がありません"),
                                 ("上限を超える", too_long, "上限 350 字")):
            with self.subTest(name=name):
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({"README.md": text}))
                self.assertIn(word, str(cm.exception))

    def test_the_check_is_off_in_the_workflow(self) -> None:
        """呼び出し側の workflow は、 混入の照合を false で始める。 ほかは変えない。"""
        _need_yaml(self)
        wf = yaml.safe_load(PLAN.tree[self.WORKFLOW][1].decode("utf-8"))
        self.assertEqual(wf["jobs"]["checks"]["with"], {"run-isolation-check": False})
        self.assertEqual(wf["jobs"]["checks"]["uses"],
                         "MirumeAI/.github/.github/workflows/basic-checks-reusable.yml@main")
        self.assertEqual(wf["permissions"], {"contents": "read"})
        self.assertEqual(sorted(wf[True]), ["pull_request", "workflow_dispatch"])

    def test_a_template_that_starts_verified_is_refused(self) -> None:
        """**人の確認の前に VERIFIED で作らない。** 雛形がそうなっていたら作らずに止める。"""
        text = self._profile_text()
        for name, bad in (
                ("VERIFIED に直した", text.replace(
                    "# 状態: REQUIRES HUMAN VERIFICATION", "# 状態: VERIFIED（#1）")),
                ("状態の行が 2 つ", text.replace(
                    "# 状態: REQUIRES HUMAN VERIFICATION",
                    "# 状態: REQUIRES HUMAN VERIFICATION\n# 状態: VERIFIED（#1）")),
                ("状態の行が無い", text.replace(
                    "# 状態: REQUIRES HUMAN VERIFICATION\n", "")),
                ("宣言が無い", None)):
            with self.subTest(name=name):
                src = _source_with({self.PROFILE: bad})
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, src)
                self.assertIn(self.PROFILE, str(cm.exception))

    def test_a_template_that_turns_the_check_on_is_refused(self) -> None:
        """**混入の照合を有効にして作らない。** false のほかの書き方はすべて断る。"""
        wf = PLAN.tree[self.WORKFLOW][1].decode("utf-8")
        self.assertEqual(wf.count("run-isolation-check: false"), 1)
        for value in ("true", "True", "yes", "on", '"true"', "${{ true }}", ""):
            with self.subTest(value=value):
                src = _source_with({self.WORKFLOW: wf.replace(
                    "run-isolation-check: false", f"run-isolation-check: {value}")})
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, src)
                self.assertIn("run-isolation-check", str(cm.exception))
        flow = wf.replace("    with:\n      run-isolation-check: false\n",
                          "    with: {run-isolation-check: true}\n")
        self.assertNotEqual(flow, wf)
        with self.assertRaises(N.SourceError):
            N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: flow}))
        # 鍵の書き方を変えても、 決まった false の 1 行のほかは断る
        off = "    with:\n      run-isolation-check: false\n"
        self.assertEqual(wf.count(off), 1)
        for name, new in (
                ("明示の鍵", "    with:\n      ? run-isolation-check\n      : true\n"),
                ("エスケープした鍵", '    with:\n      "run\\x2disolation\\x2dcheck": true\n'),
                ("大文字の鍵", "    with:\n      RUN-ISOLATION-CHECK: true\n"),
                ("引用符の中の空白と # の後の鍵",
                 '    with: {note: "x #", run-isolation-check: true}\n'),
                ("isolation の字を \\x でエスケープした鍵",
                 '    with:\n      "run-\\x69solation-check": true\n'),
                ("isolation の字を \\u でエスケープした鍵",
                 '    with:\n      "run-\\u0069solation-check": true\n'),
                ("行の継ぎで割った明示の鍵",
                 '    with:\n      ? "run-iso\\\n        lation-check"\n      : true\n'),
                ("同じ行で false の後に true（行全体で照らす）",
                 '    with: {\n      run-isolation-check: false, run-isolation-check: true }\n')):
            with self.subTest(key=name):
                with self.assertRaises(N.SourceError):
                    N.make_plan(NAME, None, N.PROPERTIES,
                                _source_with({self.WORKFLOW: wf.replace(off, new)}))
        # 決まった false の行の後ろの注釈は、 そのまま作れる
        N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: wf.replace(
            off, "    with:\n      run-isolation-check: false  # 人の確認の後に true にする\n")}))
        # 注釈の中の true は、 入力ではない（false のまま作れる）。 行の頭の注釈と、
        # 字下げした注釈の両方
        for name, noted in (
                ("行の頭", "# run-isolation-check: true にするのは人の確認の後\n" + wf),
                ("字下げ", wf.replace("    with:\n",
                                      "    # run-isolation-check: true は人の確認の後\n"
                                      "    with:\n"))):
            with self.subTest(note=name):
                self.assertNotEqual(noted, wf)
                N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: noted}))

    def test_every_workflow_in_the_template_is_checked(self) -> None:
        """雛形の workflow は 1 つだけ。 足しても、 照合を有効にした workflow では作らない。"""
        flows = sorted(p for p in PLAN.tree if p.startswith(".github/workflows/"))
        self.assertEqual(flows, [self.WORKFLOW])
        wf = PLAN.tree[self.WORKFLOW][1].decode("utf-8")
        second = wf.replace("run-isolation-check: false", "run-isolation-check: true")
        with self.assertRaises(N.SourceError) as cm:
            N.make_plan(NAME, None, N.PROPERTIES,
                        _source_with({".github/workflows/second.yml": second}))
        self.assertIn("second.yml", str(cm.exception))
        # .yaml の 2 つ目と、 拡張子が大文字の workflow も確かめる（#111）
        for rel in (".github/workflows/second.yaml", ".github/workflows/second.YML",
                    ".github/workflows/second.Yaml"):
            with self.subTest(rel=rel):
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({rel: second}))
                self.assertIn(rel.rsplit("/", 1)[1], str(cm.exception))

    def test_a_lookalike_key_is_refused(self) -> None:
        """見た目の似た非 ASCII の字で isolation を書いた鍵も、 照合を有効にしうるとみなす（#111）。"""
        wf = PLAN.tree[self.WORKFLOW][1].decode("utf-8")
        for name, key in (("キリルの і", "run-\u0456solation-check"),
                          ("全角の字", "ｒｕｎ-isolation-check"),
                          ("キリルの о", "run-is\u043elation-check")):
            with self.subTest(key=name):
                bad = wf.replace("run-isolation-check: false", f"{key}: true")
                self.assertNotEqual(bad, wf)
                with self.assertRaises(N.SourceError):
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: bad}))
        # 引用符の複数行・決まった false の行の注釈の引用符・非 ASCII の空白の後の # で、
        # true にした鍵を隠す書き方も断る（#113 の Reviewer B）
        off = "    with:\n      run-isolation-check: false\n"
        self.assertEqual(wf.count(off), 1)
        for name, new in (
                ("引用符の複数行", '    with:\n      note: "a\n      # x", run-isolation-check: true\n'),
                ("false の行の注釈で引用符を閉じる",
                 '    with: {note: "a\n      run-isolation-check: false  # "  , run-isolation-check: true}\n'),
                ("非 ASCII の空白の後の #", "    with:\n      \u00a0# x: run-isolation-check: true\n"),
                ("流れの形の鍵", "    with: {run-isolation-check: true}\n")):
            with self.subTest(form=name):
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: wf.replace(off, new)}))
                self.assertIn("有効にしうる形", str(cm.exception))
        # 頭の BOM は外して読む（今の雛形の中身のまま作れる）
        N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: "\ufeff" + wf}))
        # 決まった false の行の後ろの、 和文の注釈はそのまま作れる（前と同じ）
        N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: wf.replace(
            "run-isolation-check: false", "run-isolation-check: false  # 人の確認の後に true")}))

    def test_each_refusal_names_its_reason(self) -> None:
        """断るときは、 場面ごとの理由を言う。 決まった false の行でも、 注釈に引用符があれば
        断る（前の行で開いた引用符を注釈の中で閉じて、 続きを書けるため。 #117）。"""
        wf = PLAN.tree[self.WORKFLOW][1].decode("utf-8")
        off = "    with:\n      run-isolation-check: false\n"
        self.assertEqual(wf.count(off), 1)
        for name, new, why in (
                ("false の行の注釈の二重引用符",
                 '    with:\n      run-isolation-check: false  # "after review"\n', "注釈でない行に引用符か括弧がある"),
                ("false の行の注釈の一重引用符",
                 "    with:\n      run-isolation-check: false  # 'after review'\n", "注釈でない行に引用符か括弧がある"),
                ("\\ のある行", '    with:\n      "run\\x2disolation\\x2dcheck": true\n', "注釈でない行に \\ がある"),
                ("非 ASCII の字", "    with:\n      run-іsolation-check: true\n", "注釈でない行に非 ASCII の字がある"),
                ("流れの形の false", "    with: {run-isolation-check: false}\n", "注釈でない行に引用符か括弧がある"),
                ("形でない isolation の行", "    with:\n      RUN-ISOLATION-CHECK: false\n",
                 "run-isolation-check: false の 1 行の形でない isolation の行がある")):
            with self.subTest(form=name):
                bad = wf.replace(off, new)
                self.assertNotEqual(bad, wf)
                with self.assertRaises(N.SourceError) as cm:
                    N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: bad}))
                self.assertIn(f"（{why}）", str(cm.exception))
        # 引用符の無い ASCII の注釈は、 決まった false の行のまま作れる
        N.make_plan(NAME, None, N.PROPERTIES, _source_with({self.WORKFLOW: wf.replace(
            off, "    with:\n      run-isolation-check: false  # after review\n")}))

    def test_the_plan_and_the_first_pull_request_say_so(self) -> None:
        code, out = _main([NAME], FakeGh(_fresh()))
        self.assertEqual(code, 0, out)
        self.assertIn("customer-profile.yaml は値の無い初期形", out)
        self.assertIn("run-isolation-check は false", out)
        body = N.pr_body(PLAN)
        self.assertIn("`customer-profile.yaml`", body)
        self.assertIn("（顧客の間の混入の検査の宣言）は値の無い初期形で、状態は人の確認待ち", body)
        self.assertIn("`run-isolation-check: false`", body)
        self.assertIn("雛形の値の無い初期形のままである（人が確かめる。この最初の中身の Pull Request だけは作成者が自分で確かめてよい", body)
        self.assertIn("顧客の間の混入の検査を始める",
                      PLAN.tree["README.md"][1].decode("utf-8"))


class TheIsolationPathTest(unittest.TestCase):
    """**作った Repository が、 混入の検査を始める手順をそのまま通れること**（合成の E2E）。

    作った Repository は新しい形（#721）なので、 設定はレシピ（`recipes/case.yaml` の骨組みに書く）と、 据え付けた機体の
    設定（`machines/<記号>.yaml`）に書く。 開発の機体の設定の見本（`machines/dev.example.yaml`）は Git に残したまま照らされ、
    写して書いた開発の機体の設定は Git の外に置く（外観検査の準備の §6）。
    架空の案件で、 有効にする順（development-docs の「有効にする順」。 雛形の README が指す）どおりに進める: 作る → 設定と宣言の下書き →
    報告だけの形 → 人の確認（を模した状態の行の書き換え）→ VERIFIED → 有効化 →
    CI と同じ検査。 **値は出力に出ない**ことも見る。 人の確認そのものは試験では
    代われない（ここで行うのは、 確かめた後に人が直す行の書き換えだけ）。
    """

    def test_from_the_first_content_to_the_check_turned_on(self) -> None:
        _need_yaml(self)
        outs = []
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)                   # 作って、 最初の中身を merge した形
            base = _head(tgt)
            prof = tgt / "customer-profile.yaml"
            wf_path = tgt / ".github/workflows/basic-checks.yml"

            # 1・2. 設定と、 同じ変更で宣言の下書き（状態は確認待ちのまま）。 先に宣言だけを書いても、 レシピが骨組みの
            #       ままなら照らせずに止まる（人が決めて書く値が空。 合格にしない）
            prof.write_text(_fill_profile(prof.read_text(encoding="utf-8"), PLAN.case),
                            encoding="utf-8")
            code, out = _isolation(tgt, "--report-only")
            outs.append(out)
            self.assertEqual(code, 2, out)
            self.assertIn("ERROR [config-field]", out)
            self.assertIn(CASE, out)
            case = tgt / CASE
            case.write_text(_fill_case(case.read_text(encoding="utf-8")), encoding="utf-8")
            (tgt / "machines" / f"{EX_MACHINE}.yaml").write_text(_ex_machine(), encoding="utf-8")
            draft = yaml.safe_load(prof.read_text(encoding="utf-8"))
            self.assertEqual(draft["equipment"]["cameras"],
                             [{"id": EX_CAMERA, "ip": EX_IP, "serial": EX_SERIAL}])
            self.assertIn("# 状態: REQUIRES HUMAN VERIFICATION",
                          prof.read_text(encoding="utf-8"))
            _git(tgt, "add", "-A")
            _git(tgt, "commit", "-q", "-m", "draft")

            # 3. 報告だけの形。 基準（初期形）は今の決まりでは読めないので、 空の宣言と比べて
            #    すべてを増えたものとして数え、 知らせを出す（README のとおり。 #54）
            code, out = _isolation(tgt, "--report-only", "--base-ref", base)
            outs.append(out)
            self.assertEqual(code, 0, out)
            self.assertIn("結果: PASS", out)
            self.assertNotIn("NG [", out)
            self.assertIn("今の決まりでは読めません", out)
            self.assertIn("PROFILE EXPANSION DETECTED", out)
            self.assertNotIn("比べていません", out)
            # 雛形の説明のとおり、 置き場を新しい名前で置いた形で通る（前の名前の置き場は段 6 で外した。 #277・#281）
            self.assertNotIn("前の名前の置き場", out)

            # 4・5. 人が確かめた後に、 状態の行だけを VERIFIED に直す（値は変えない）
            text = prof.read_text(encoding="utf-8")
            verified = text.replace("# 状態: REQUIRES HUMAN VERIFICATION",
                                    "# 状態: VERIFIED（#2）")
            self.assertNotEqual(verified, text)
            self.assertEqual(yaml.safe_load(verified), draft, "値が変わった")
            prof.write_text(verified, encoding="utf-8")

            # 6. 有効にする（false → true の 1 か所だけ。 ほかは変えない）
            wf = wf_path.read_text(encoding="utf-8")
            on = wf.replace("run-isolation-check: false", "run-isolation-check: true")
            self.assertEqual(wf.count("run-isolation-check: false"), 1)
            before, after = yaml.safe_load(wf), yaml.safe_load(on)
            self.assertEqual(after["jobs"]["checks"]["with"], {"run-isolation-check": True})
            after["jobs"]["checks"]["with"] = before["jobs"]["checks"]["with"]
            self.assertEqual(after, before, "入力のほかも変わった")
            wf_path.write_text(on, encoding="utf-8")
            _git(tgt, "add", "-A")
            _git(tgt, "commit", "-q", "-m", "verified and on")

            # 7. CI と同じ検査。 再利用 workflow の段をすべてと、 有効にしたときだけ動く照合の段
            reusable = (ROOT / ".github/workflows/basic-checks-reusable.yml"
                        ).read_text(encoding="utf-8")
            steps = _reusable_steps(self)
            self.assertGreaterEqual(len(steps), 5, steps)
            self.assertIn(("python", "scripts/ci/release_record_check.py"), steps)
            env = dict(os.environ, CI_ROOT=str(tgt), CANONICAL_ROOT=str(ROOT))
            for prog, script, *args in steps:
                with self.subTest(script=script):
                    r = subprocess.run(
                        [*([sys.executable, "-B"] if prog == "python" else ["bash"]), str(ROOT / script),
                         *(str(ROOT / x) for x in args)],
                        env=env, cwd=str(tgt), capture_output=True, text=True)
                    outs.append(r.stdout + r.stderr)
                    self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-1200:])
            self.assertIn("if: ${{ inputs.run-isolation-check }}", reusable)
            self.assertIn('customer_isolation_check.py --base-ref "$BASE_SHA"', reusable)
            code, out = _isolation(tgt, "--base-ref", base)
            outs.append(out)
            self.assertEqual(code, 0, out)
            self.assertIn("結果: PASS", out)
            # 有効にした後の変更（宣言を変えない）は、 基準と比べて「変化なし」
            code, out = _isolation(tgt, "--base-ref", _head(tgt))
            outs.append(out)
            self.assertEqual(code, 0, out)
            self.assertIn("変化なし", out)

            # 8. 外観検査の準備の §6: 見本を案件のフォルダの config/<機体の記号>.yaml（Repository の外）に写して書いても、
            #    検査は変わらない。 書いた開発の機体の設定を Git の machines/ に置くと、 混入の検査が止める（M-dev）
            folder = Path(td)
            (folder / "config").mkdir()
            dev = folder / "config" / "DEV-01.yaml"
            dev.write_text(_fill_dev_example((tgt / DEV_EXAMPLE).read_text(encoding="utf-8"), folder),
                           encoding="utf-8")
            filled = yaml.safe_load(dev.read_text(encoding="utf-8"))
            self.assertEqual(filled["machine"], {"symbol": "DEV-01", "kind": "dev"})
            self.assertEqual(filled["ports"], {"ui": 18080, "gdm": 18081})
            self.assertTrue(Path(filled["work_root"]).is_absolute())
            self.assertNotIn("demo", filled["profile"])
            code, out = _isolation(tgt, "--base-ref", _head(tgt))
            outs.append(out)
            self.assertEqual(code, 0, out)
            in_git = tgt / "machines" / "DEV-01.yaml"
            in_git.write_text(dev.read_text(encoding="utf-8"), encoding="utf-8")
            code, out = _isolation(tgt)
            outs.append(out)
            self.assertEqual(code, 1, out)
            self.assertIn("NG [M-dev]", out)
            in_git.unlink()
        for out in outs:
            for v in EX_VALUES:
                self.assertNotIn(v, out, "値が出力に出た")

    def test_turning_it_on_too_early_does_not_pass(self) -> None:
        """**人の確認の前に有効にしても、 初期形のままでは CI が通らない**（赤くなる）。"""
        _need_yaml(self)
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            _materialize(PLAN.tree, tgt)
            base = _head(tgt)
            wf_path = tgt / ".github/workflows/basic-checks.yml"
            wf_path.write_text(wf_path.read_text(encoding="utf-8").replace(
                "run-isolation-check: false", "run-isolation-check: true"), encoding="utf-8")
            _git(tgt, "add", "-A")
            _git(tgt, "commit", "-q", "-m", "on too early")
            code, out = _isolation(tgt, "--base-ref", base)
            self.assertEqual(code, 2, out)
            self.assertIn("結果: ERROR", out)


class ItIsWiredIntoCITest(unittest.TestCase):
    """**呼ばれていなければ意味が無い。**"""

    def test_the_workflow_runs_this_test(self) -> None:
        wf = (ROOT / ".github/workflows/basic-checks.yml").read_text(
            encoding="utf-8")
        self.assertIn("scripts/ci/test_new_customer_repo.py", wf)


class TheStandardLayoutTest(unittest.TestCase):
    """**作った最初の中身が、 標準の置き場と生成物の検査（`standard_layout_check.py`。 #404）で外れ 0 になること。** その検査は
    雛形を実行のときに読まず、 雛形の根の並びと、 この道具が雛形のほかに足す物の根を中に持つので、 ここで比べる（雛形か
    `FROM_CANONICAL`・`SETTINGS` の根を変えたら、 検査も同じ変更で直す）。"""

    def setUp(self) -> None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_t_standard_layout", HERE / "standard_layout_check.py")
        self.S = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.S)

    def test_the_roots_this_tool_adds(self) -> None:
        tops = {p.split("/", 1)[0] for p in (*N.FROM_CANONICAL, N.SETTINGS)}
        template = set(os.listdir(ROOT / N.TEMPLATE))
        self.assertEqual(set(self.S.TOOL_ROOT), tops - template)
        self.assertEqual(set(self.S.TEMPLATE_ROOT), template)

    def test_the_first_pull_request_has_no_deviation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tgt = Path(td) / "target"
            tgt.mkdir()
            _git(tgt, "init", "-q")
            _git(tgt, "commit", "-q", "--allow-empty", "-m", "空の main")
            base = _head(tgt)
            for rel, (mode, data) in PLAN.tree.items():
                p = tgt / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            _git(tgt, "add", "-A")
            _git(tgt, "commit", "-q", "-m", "最初の中身")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(CI_ROOT=str(tgt), GITHUB_REPOSITORY=f"MirumeAI/{NAME}")
            r = subprocess.run([sys.executable, "-B", str(HERE / "standard_layout_check.py"), "--base-ref", base],
                               env=env, cwd=str(tgt), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            line = next(ln for ln in r.stdout.splitlines() if ln.startswith("standard-layout-counts: "))
            c = json.loads(line.split(": ", 1)[1])
            # 決まりが根に置くのを認める物は、 作る道具が作る依存の宣言漏れの検査の許し（`.ci-imports-allow`。 #444）だけ
            self.assertEqual((c["customer"], c["template"], c["root_outside"], c["root_missing"], c["root_allowed"],
                              c["docs_outside"], c["generated"], c["pr_stopped_generated"], c["pr_stopped_root"]),
                             (True, True, 0, 0, 1, 0, 0, 0, 0))


# ---------------------------------------------------------------- 組を分けて流す（#483）

#: GitHub の検査で、 この試験を 2 つの job に分けて流すための環境変数（#483）。 値は `heavy`（下の名指しの組だけ）か
#: `rest`（名指しの組のほか全部。 新しい組は既定でこちら）。 **無いときは全部を流す**（手元と、 ほかの道具が呼ぶとき）。
#: ほかの値（空の値も）と、 名指しの組がこのファイルに無いときは、 流さずに落とす（組の名前を変えたときに、 heavy が
#: 0 件で通らないように）。
PART_ENV = "NEW_REPO_TEST_PART"
PARTS = ("heavy", "rest")
#: 重い組。 時間の大半は、 中でガードの回帰テストを流す 5 件（手元で 1 件約 35 秒）で、 ここの 2 つの組がそのうち 2 件を
#: 持つ。 残りの 3 件は `CheckTest`（監査まで通す `--check`）にあり、 2 つの job の重さがそろうよう rest に置く
#: （`CheckTest` もここに足すと、 重い 5 件が全部 heavy に入り、 分けた意味が無くなる）。 秒は #486 の前の値で、 #486 から
#: 5 件の中の回帰テストは一部の件だけを流す（上の GUARD_TEST_PART）ので、 どれも数秒以内になった（手元で heavy 全体 4 秒）。
HEAVY = ("ItPassesTheFirstCITest", "TheIsolationPathTest")


def _flat(suite) -> list:
    """入れ子の TestSuite を、 試験の並びにする（順は変えない）。"""
    out = []
    for t in suite:
        out.extend(_flat(t) if isinstance(t, unittest.TestSuite) else [t])
    return out


def _test_classes(module) -> set:
    """このファイルで定めた試験の組の名前。"""
    return {n for n, c in vars(module).items()
            if isinstance(c, type) and issubclass(c, unittest.TestCase) and c.__module__ == module.__name__}


def _part_filter(classes: set, part: "str | None"):
    """流す組を選ぶ関数（組の名前 → 流すか）。 part が None（環境変数が無い）なら None（全部）。 誤りは ValueError。"""
    missing = [n for n in HEAVY if n not in classes]
    if missing:
        raise ValueError(f"{PART_ENV}: 重い組（HEAVY）がこのファイルにありません: {', '.join(missing)}")
    if part is None:
        return None
    if part not in PARTS:
        raise ValueError(f"{PART_ENV} の値は {' か '.join(PARTS)} です（無ければ全部を流す）: {part!r}")
    return (lambda name: name in HEAVY) if part == "heavy" else (lambda name: name not in HEAVY)


def load_tests(loader, tests, pattern):
    """unittest の load_tests。 `NEW_REPO_TEST_PART` で組を選ぶ（#483）。 誤りは、 unittest が落ちる試験 1 つに変える
    （ほかの試験は流さない）。"""
    pick = _part_filter(_test_classes(sys.modules[__name__]), os.environ.get(PART_ENV))
    if pick is None:
        return tests
    return loader.suiteClass(t for t in _flat(tests) if pick(type(t).__name__))


class TheSplitForCITest(unittest.TestCase):
    """**分けた 2 つの job で、 どの試験もちょうど 1 度ずつ流れること**（#483）。"""

    MOD = sys.modules[__name__]

    def _load(self, part: "str | None") -> tuple:
        """この環境変数の値で、 unittest と同じ形にこのファイルを読む。 `(loader の誤り, 試験の id, 組)`。"""
        env = {k: v for k, v in os.environ.items() if k != PART_ENV}
        if part is not None:
            env[PART_ENV] = part
        loader = unittest.TestLoader()
        with mock.patch.dict(os.environ, env, clear=True):
            suite = loader.loadTestsFromModule(self.MOD)
        return loader.errors, [t.id() for t in _flat(suite)], suite

    def test_heavy_and_rest_make_the_whole_without_overlap(self) -> None:
        errors, whole, _ = self._load(None)
        self.assertEqual(errors, [])
        parts = {}
        for part in PARTS:
            errors, ids, _ = self._load(part)
            self.assertEqual(errors, [], part)
            self.assertEqual(len(ids), len(set(ids)), part)
            parts[part] = set(ids)
        self.assertEqual(parts["heavy"] & parts["rest"], set())
        self.assertEqual(parts["heavy"] | parts["rest"], set(whole))
        self.assertEqual(len(parts["heavy"]) + len(parts["rest"]), len(whole))
        # 名指しの組は、 どれも heavy で 1 件以上流れる。 名指しの無い組（この組など）は rest に入る
        for name in HEAVY:
            self.assertTrue(any(f".{name}." in i for i in parts["heavy"]), name)
        self.assertTrue(all(i.split(".")[-2] in HEAVY for i in parts["heavy"]))
        self.assertTrue(any(".TheSplitForCITest." in i for i in parts["rest"]))

    def _fails_without_running(self, part: "str | None", words: str) -> None:
        errors, ids, suite = self._load(part)
        self.assertEqual(len(errors), 1, part)
        self.assertIn(words, errors[0])
        result = unittest.TestResult()
        suite.run(result)
        self.assertEqual((result.testsRun, len(result.errors)), (1, 1), part)   # 落ちる試験 1 つだけ
        self.assertFalse(any(i.split(".")[-2] in _test_classes(self.MOD) for i in ids), ids)

    def test_a_wrong_value_runs_nothing_and_fails(self) -> None:
        for part in ("", "all", "Heavy", "heavy,rest", " rest"):
            with self.subTest(part=part):
                self._fails_without_running(part, f"{PART_ENV} の値は")

    def test_a_heavy_name_not_in_this_file_fails(self) -> None:
        for part in (None, *PARTS):
            with self.subTest(part=part), mock.patch.object(self.MOD, "HEAVY", (*HEAVY, "NoSuchPartTest")):
                self._fails_without_running(part, "NoSuchPartTest")

    def test_the_workflow_runs_each_part_once_in_its_own_job(self) -> None:
        """正本の検査が、 同じ命令を heavy と rest で 1 度ずつ、 別の job で流し、 どちらの job もまとめの job が見る。"""
        _need_yaml(self)
        jobs = yaml.safe_load((ROOT / ".github/workflows/basic-checks.yml").read_text(encoding="utf-8"))["jobs"]
        me = "python scripts/ci/test_new_customer_repo.py"
        hits = [(k, s) for k, j in jobs.items() for s in j.get("steps", []) if me in str(s.get("run", ""))]
        self.assertEqual(sorted((s.get("env") or {}).get(PART_ENV) for _, s in hits), sorted(PARTS), hits)
        self.assertEqual({s["run"].strip() for _, s in hits}, {me})
        self.assertEqual(len({k for k, _ in hits}), len(hits), "1 つの job で 2 つを流すと分けた意味が無い")
        needs = jobs["checks"]["needs"]
        for k, _ in hits:
            self.assertIn(k, [needs] if isinstance(needs, str) else needs)


if __name__ == "__main__":
    unittest.main()
