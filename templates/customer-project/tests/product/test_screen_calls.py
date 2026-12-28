"""製品の画面が書く道の照らし（MirumeAI/.github#736。 MirumeAI/development-docs#1329 の決定 59-6-a・59-7-a）。

製品の画面が呼んでよいのは、 自分が載る Core の公開の HTTP・自分の製品の口・もう一方の Core の公開の HTTP（判定側へは門番を
通す）だけ（両 Core の `docs/public_api.md` の「呼んでよい口」）。 Core の内部の口と門番の口は呼ばない。 この試験は、 製品の
パッケージ（`src/` の下）の画面のファイル（`SCREEN_SUFFIXES`）に書いた道を、 選んだ版の約束の配布物の照らし
`check_screen_calls`（両 Core の `http`。 両 Core の `v0.27.0` から）で照らす:

- 照らす表: 公開の HTTP の表のある版（`HTTP_SINCE` から）を選んだ Core の表の和。 撮像側の照らしに判定側の表を `also` で
  渡す（撮像側を選ばずに判定側だけを選ばないので、 判定側だけのときは判定側の照らし）。 片方だけ選んだら、 その Core の表
  だけで照らす（選んでいない Core の口を呼ぶ画面は落ちる）
- 製品の口: 製品の部品が足した経路の名前の範囲は、 下の `SPACES` に書く（足す関数で経路を足したら、 同じ Pull Request で
  足す。 Core の名前の範囲・門番の範囲・根は、 照らしが断る）
- どちらの Core も表のある版を選ぶまでは、 照らす相手が無い（雛形の偽物では照らさない。 `test_contract.py` の照らしと同じ）

照らしは推し量り（拾うのは引用符で囲んだ道と、 それを置いた定数に道を足した形だけで、 組み立てた道と答えが返す URL は
見ない）。 サーバの側で要求ごとに止める仕組みは無い。
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    import yaml
except ImportError:          # 無ければ、 下の試験が落ちる（飛ばさない。 製品のパッケージの依存）
    yaml = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core_testing                         # noqa: E402

#: 製品の部品が足した経路の名前の範囲（`/api/<名前>` など）。 製品の画面と API の足す関数で経路を足したら、 同じ Pull
#: Request でここに足す（足していない範囲の道を画面に書くと、 この試験が落ちる）
SPACES: "tuple[str, ...]" = ()
#: 照らす画面のファイルの拡張子（製品のパッケージの下）
SCREEN_SUFFIXES = (".html", ".htm", ".js", ".mjs")
#: 公開の HTTP の表と照らし（約束の配布物の `http`）のある最初の版（両 Core 同じ）
HTTP_SINCE = (0, 27, 0)
_TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")


def http_cores(text: str) -> "tuple[str, ...]":
    """`versions.yaml` の中身で、 公開の HTTP の表のある版を選んだ Core の節の鍵（撮像側を先に）。 未選択と前の版は入れない。
    tag の形が違えば ValueError（`core_testing.contract_cores` と同じ読み方）。"""
    if yaml is None:
        raise ImportError("PyYAML がありません（製品のパッケージの依存）")
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("versions.yaml を読めません")
    out = []
    for key in core_testing.CONTRACTS:
        node = data.get(key)
        tag = node.get("tag") if isinstance(node, dict) else None
        if tag is None:
            continue
        m = _TAG.fullmatch(tag) if isinstance(tag, str) else None
        if m is None:
            raise ValueError(f"versions.yaml の {key} の tag の形が違います（vX.Y.Z）")
        if tuple(int(x) for x in m.groups()) >= HTTP_SINCE:
            out.append(key)
    return tuple(out)


def screen_files(root: Path) -> "list[Path]":
    """製品のパッケージ（`root` の `src/`）の下の画面のファイル（`SCREEN_SUFFIXES`）。 無ければ空。"""
    base = root / "src"
    if not base.is_dir():
        return []
    return sorted(p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in SCREEN_SUFFIXES)


def check(cores: "tuple[str, ...]", files, spaces, load=core_testing.contract) -> "list[tuple[str, str]]":
    """`cores`（公開の HTTP の表のある版を選んだ Core。 先の物の照らしで流す）の表の和と `spaces` で、 `files` に書いた道を
    照らす。 照らした（ファイル, 道）の並びを返す。 外れた道があれば、 照らしの断り（`ScreenCallError`。 `ValueError` の子）。
    `cores` が空なら照らさずに空を返す。"""
    if not cores:
        return []
    own = load(cores[0], "http")
    also = tuple(row for key in cores[1:] for row in load(key, "http").PUBLIC_HTTP)
    return own.check_screen_calls(files, spaces=spaces, also=also)


class ScreenCallsTest(unittest.TestCase):
    """この Repository の製品の画面を、 選んだ版の約束の配布物で照らす。"""

    def test_the_screens_call_only_public_routes(self) -> None:
        """製品の画面が書いた道は、 選んだ Core の公開の HTTP の表の和か、 製品の口（`SPACES`）の中だけ。"""
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        cores = http_cores((ROOT / "versions.yaml").read_text(encoding="utf-8"))
        if not cores:                       # 公開の HTTP の表のある版を選ぶまでは、 照らす相手が無い
            return
        try:
            check(cores, screen_files(ROOT), SPACES)
        except ValueError as e:
            self.fail(f"製品の画面が、 公開でない口を呼んでいます: {e}")


class ReaderTest(unittest.TestCase):
    """選んだ版の読み方・画面のファイルの拾い方・照らしの渡し方。 どの版を選んでいても流れる。"""

    def versions(self, engine: "str | None", gdm: "str | None") -> str:
        def node(key: str, tag: "str | None") -> str:
            return f"{key}:\n  tag: {tag or 'null'}\n"
        return "schema_version: 3\n" + node("gdm_inspection_engine", engine) + node("gdm_inspection", gdm)

    def test_the_versions_with_the_table(self) -> None:
        self.assertIsNotNone(yaml, "PyYAML がありません（製品のパッケージの依存）")
        engine, gdm = "gdm_inspection_engine", "gdm_inspection"
        for (e, g), want in {(None, None): (), ("v0.26.0", "v0.26.0"): (), ("v0.27.0", "v0.27.0"): (engine, gdm),
                             ("v0.28.1", "v0.26.0"): (engine,), ("v0.28.1", None): (engine,),
                             ("v0.26.9", "v0.27.0"): (gdm,), ("v1.0.0", "v0.100.0"): (engine, gdm)}.items():
            with self.subTest(engine=e, gdm=g):
                self.assertEqual(http_cores(self.versions(e, g)), want)
        for tag in ("v0.27", "0.27.0", "v0.27.0-rc1"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                http_cores(self.versions(tag, None))

    def test_the_screen_files(self) -> None:
        """`src/` の下の画面のファイルだけを、 下の dir も拾う（`src/` の外と、 ほかの拡張子は拾わない）。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(screen_files(root), [])
            for rel in ("src/pkg/static/a.html", "src/pkg/static/js/b.js", "src/pkg/c.mjs", "src/pkg/D.HTM",
                        "src/pkg/e.py", "src/pkg/f.css", "docs/g.html", "tests/h.js"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("", encoding="utf-8")
            got = [p.relative_to(root).as_posix() for p in screen_files(root)]
            self.assertEqual(got, ["src/pkg/D.HTM", "src/pkg/c.mjs", "src/pkg/static/a.html", "src/pkg/static/js/b.js"])

    def test_the_tables_are_joined(self) -> None:
        """先の Core の照らしに、 後の Core の公開の表を `also` で渡し、 製品の口をそのまま渡す。 選んでいなければ照らさない。"""
        calls: list = []

        def checker(name: str):
            def check_screen_calls(files, *, spaces=(), also=()):
                calls.append((name, tuple(files), tuple(spaces), tuple(also)))
                return [("f", "/api/x")]
            return check_screen_calls

        mods = {key: SimpleNamespace(check_screen_calls=checker(key), PUBLIC_HTTP=(f"{key}-row",))
                for key in ("e", "g")}

        def load(key: str, module: str):
            self.assertEqual(module, "http")
            return mods[key]
        self.assertEqual(check(("e", "g"), ["s.html"], ("/api/p",), load), [("f", "/api/x")])
        self.assertEqual(calls, [("e", ("s.html",), ("/api/p",), ("g-row",))])
        calls.clear()
        check(("g",), ["s.html"], (), load)
        self.assertEqual(calls, [("g", ("s.html",), (), ())])
        calls.clear()
        self.assertEqual(check((), ["s.html"], (), load), [])
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
