"""製品のパッケージが組める Core の版の範囲と、 その照らし。

正本は MirumeAI/development-docs の `03_customer_development/recipes_and_machines.md` の「製品のパッケージの入れ方」。

- 範囲はこの表だけに持つ。 `pyproject.toml` に Core の名前を書かない（`tests/product/test_pyproject.py`）
- 起動の命令（`launch.py`）は、 この表をそのまま撮像側の Core の起動の土台の口（`Product` の `core_ranges`）に渡す。 土台は
  `serve` の前に、 2 つの venv の Core を同じ比べ方で照らす（`doctor` はこの環境の Core を照らす）。 表を 2 つに分けない
- 撮像側の範囲の下限は、 骨組み（`launch.py`・`assembly.py`・`drift.py`）が呼ぶ起動の土台と組み立ての部品の口と守りがそろった版
  （`BASE_SINCE`）より前にしない（`tests/product/test_launch.py` が照らす）。 `BASE_SINCE` は、 ある PATCH の直しに頼る形
  （下の決まり）で `0.28.1` なので、 撮像側の範囲は `('0.28.1', '0.29')` から（判定側は「.0」のまま。 `BASE_SINCE` は判定側に
  当てない）
- 使う版の正本は `versions.yaml`。 Core を選ぶ Pull Request で、 選んだ版を含む範囲を書く（下限は選んだ版と同じ MAJOR.MINOR の
  「.0」。 ある PATCH の直しに頼るときだけ、 同じ MAJOR.MINOR の中で選んだ版まで上げてよい。 上限は次の 2 つ目の数。 範囲を広げる
  Pull Request だけ上限をその次の数まで。 MirumeAI/development-docs#1192 の 2026-12-20 の利用者の決定 2a。 PATCH の選び直しでは、
  この表を直さない。 `tests/product/test_doctor.py` が照らす）。 書くまでは未選択（None）で、 照らしは通さない
- 版は site-packages の dist-info の `METADATA` を文字として読む（Core を読み込まない）。 無い・2 つ以上・読めない・
  版の形が分からないときは止める。 比べ方は PEP 440（`<H` は H の開発の版と前の版を入れない）
- 照らしを飛ばす引数や環境変数は作らない
"""
from __future__ import annotations

import re
from pathlib import Path

#: 撮像側（GDM-inspection-engine）の配布物の名前
DIST_IA = "mirumeai-gdm-inspection-engine"
#: GDM-inspection の配布物の名前
DIST_PDM = "mirumeai-gdm-inspection"

#: 配布物 → （下限〔含む〕, 上限〔含まない〕）。 未選択は None（起動の土台も断る）
RANGES: "dict[str, tuple[str, str] | None]" = {
    DIST_IA: None,
    DIST_PDM: None,
}

#: 骨組みが呼ぶ撮像側の起動の土台（`product_launch`）と組み立ての部品（`recipe_assembly`）の口と守りがそろった、 撮像側の
#: 版。 土台と部品は `v0.19.0` で入り、 `v0.20.0` で、 前は案件の起動の命令が持っていた照らし（子が Core を読み込む所・
#: 子が動かすコードの置き場）と、 `stop`・`status` を開発の機体だけで流す守りが土台に入った。 雛形の骨組みの起動の前の
#: 確かめ（`precheck`）は門番の設定の元を見本と比べるだけで、 その照らしを持たないので、 土台に任せる（撮像側の
#: `docs/public_api.md` の「案件が照らしを外す条件」）。 `v0.28.0` で、 組み立ての部品が書く前に判定の venv に問う形
#: （組み立て器に渡す物の `AssembleRequest.ai_python`）が入り、 骨組みの上書きの命令（`drift.py`）は、 起動の土台と同じ判定の
#: venv の python を渡す（その口の無い前の版では動かない。 MirumeAI/.github#699）。 ただし `v0.28.0` は、 判定の venv に問う
#: 入口を `-m` で起こすので、 配布物の束から入れた（GDM の module が `.so` の）判定の venv に問えず、 組み立てと
#: `serve` が止まる（MirumeAI/GDM-inspection-engine#1382）。 直しは `v0.28.1` に入ったので、 下限はその PATCH の直しに頼る形
#: （頭の説明の決まり）で `v0.28.1` にする
BASE_SINCE = "0.28.1"

#: 正規化された PEP 440 の版（epoch は受けない）: 数の並び・前の版（a・b・rc）・後の版・開発の版・局所の印
_VERSION = re.compile(r"(?P<release>[0-9]+(?:\.[0-9]+)*)"
                      r"(?:(?P<pre>a|b|rc)(?P<pre_n>[0-9]+))?"
                      r"(?:\.post(?P<post>[0-9]+))?"
                      r"(?:\.dev(?P<dev>[0-9]+))?"
                      r"(?:\+(?P<local>[a-z0-9]+(?:\.[a-z0-9]+)*))?")
_PRE = {"a": 0, "b": 1, "rc": 2}
#: 開発の版でない物の並びの位置（どの開発の版の番号より大きい）
_NOT_DEV = 1 << 62


class CoreVersionError(Exception):
    """Core の版を読めない・形が分からない・範囲の外（通さずに止める）。"""


class CoreMissing(CoreVersionError):
    """Core が入っていない。"""


def _parse(text: str) -> "tuple[tuple, tuple[int, ...], bool]":
    """版の文字を、 並べる鍵・数の並び（末尾の 0 を落とした物）・開発の版か前の版かに分ける。"""
    m = _VERSION.fullmatch(text)
    if m is None:
        raise CoreVersionError(f"版の形が分かりません: {text!r}")
    release = tuple(int(x) for x in m.group("release").split("."))
    while len(release) > 1 and release[-1] == 0:
        release = release[:-1]
    pre, dev, post = m.group("pre"), m.group("dev"), m.group("post")
    if pre is None and post is None and dev is not None:
        pre_key: tuple = (-1, 0)                    # 開発の版だけの物は、 その版の前の版より前に並ぶ
    elif pre is None:
        pre_key = (3, 0)
    else:
        pre_key = (_PRE[pre], int(m.group("pre_n")))
    key = (release, pre_key, -1 if post is None else int(post), _NOT_DEV if dev is None else int(dev))
    return key, release, (pre is not None or dev is not None)


def in_range(version: str, low: str, high: str) -> bool:
    """`version` が `>=low,<high` に入るか（PEP 440。 局所の印は見ない）。 形が分からなければ CoreVersionError。"""
    key, release, unstable = _parse(version)
    low_key, _, low_unstable = _parse(low)
    high_key, high_release, high_unstable = _parse(high)
    if low_unstable or high_unstable:
        raise CoreVersionError("範囲の端は、 開発の版でも前の版でもない版で書きます")
    if key < low_key or not key < high_key:
        return False
    return not (unstable and release == high_release)


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed_version(site_packages: Path, dist: str) -> str:
    """site-packages に入っている配布物の版（dist-info の `METADATA` を文字として読む。 名前は今の名前だけ）。"""
    want = _norm(dist)
    try:
        infos = sorted(p for p in Path(site_packages).glob("*.dist-info") if _norm(p.name.split("-", 1)[0]) == want)
    except OSError as e:
        raise CoreVersionError(f"{dist}: site-packages を読めません（{type(e).__name__}）") from None
    if not infos:
        raise CoreMissing(f"{dist} が入っていません")
    if len(infos) > 1:
        raise CoreVersionError(f"{dist} の記録（dist-info）が {len(infos)} つあります（1 つにしてください）")
    name = version = ""
    try:
        for line in (infos[0] / "METADATA").read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                break
            if line.startswith("Name:") and not name:
                name = line.split(":", 1)[1].strip()
            elif line.startswith("Version:") and not version:
                version = line.split(":", 1)[1].strip()
    except OSError as e:
        raise CoreVersionError(f"{dist} の記録を読めません（{type(e).__name__}）") from None
    if _norm(name) != want:
        raise CoreVersionError(f"{dist} の記録の名前が違います（{name or '無い'}）")
    if not version:
        raise CoreVersionError(f"{dist} の版を読めません")
    return version


def check(site_packages: Path, dists: "tuple[str, ...]") -> "tuple[list[str], list[str]]":
    """名指しした Core の版を照らす。 （合った物の行, 合わない物の行）。"""
    ok, bad = [], []
    for dist in dists:
        rng = RANGES.get(dist)
        if rng is None:
            bad.append(f"{dist}: 組める版の範囲が未選択です（versions.yaml で Core を選ぶ Pull Request で、"
                       " cores.py の RANGES に書く）")
            continue
        try:
            version = installed_version(site_packages, dist)
            if in_range(version, *rng):
                ok.append(f"{dist} {version}（範囲 >={rng[0]},<{rng[1]}）")
            else:
                bad.append(f"{dist} {version} は、 この製品のパッケージが組める範囲（>={rng[0]},<{rng[1]}）の外です")
        except CoreVersionError as e:
            bad.append(str(e))
    return ok, bad
