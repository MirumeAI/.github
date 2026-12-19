"""門番の設定の元を、 この Repository の見本と比べる（起動の前の確かめ `precheck`）。

撮像側の起動の土台は、 設定の置き場所の直下の門番の設定の元 `gdm_guard_policy.json`（Git の外。 人が見本から作って置く）を
読んで形を照らすが、 この Repository の見本 `config/gdm-inspection-engine/gdm_guard_policy.json`（レビューと案件の試験を
通る物）とは比べない。 実際に効く門番の設定が、 レビューした見本と食い違うのを防ぐため、 起動の前の確かめで、 元と見本を
JSON として比べ、 `_doc` と `allow_ports`（機体ごとの値）のほかが同じことを求める。 値は型まで比べる（`true` と `1`、
`1` と `1.0` を同じと見ない。 入れ子の中も。 MirumeAI/.github#561）。 違えば、 違う項目の名前だけを出して起こさない（値は
出さない）。 正本は MirumeAI/development-docs の `04_environment/inspection_system_operation.md` の
「門番の設定の元」の照らしの項。

- 土台は、 元を照らした後に、 確かめた値（`Plan`）の写しを渡して呼ぶ。 使うのは Repository の道（`repo`）と、 `_doc` を
  除いた元（`policy_data`）だけ。 Core を読み込まない
- 元を直すのは人（見本を変えたら、 人が同じ中身で元も置き直す）。 ここは元も見本も書き換えない
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

#: 見本の道（Repository の根から）
SAMPLE = Path("config") / "gdm-inspection-engine" / "gdm_guard_policy.json"
#: 比べない項目（説明と、 機体ごとの別ポートの許し）
IGNORED = frozenset({"_doc", "allow_ports"})
#: 見本を読む大きさの上限
MAX_BYTES = 1 << 20
#: 知らせに並べる項目の名前の数の上限
SHOWN = 10

_MISSING = object()


def read_sample(repo: Path) -> dict:
    """見本を読む。 読めないときは、 理由の文の `ValueError`。"""
    path = Path(repo) / SAMPLE
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise ValueError(f"門番の設定の見本がありません: {SAMPLE}") from None
    except OSError as e:
        raise ValueError(f"門番の設定の見本を読めません（{type(e).__name__}）: {SAMPLE}") from None
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"門番の設定の見本が普通のファイルでありません（リンクも断る）: {SAMPLE}")
    if st.st_size > MAX_BYTES:
        raise ValueError(f"門番の設定の見本が大きすぎます: {SAMPLE}")
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
        doc = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        raise ValueError(f"門番の設定の見本を JSON として読めません: {SAMPLE}") from None
    if not isinstance(doc, dict):
        raise ValueError(f"門番の設定の見本が JSON の鍵と値の形でありません: {SAMPLE}")
    return doc


def same(a: object, b: object) -> bool:
    """JSON の値として、 型まで同じか（object と array は入れ子の中も。 Python の `==` は `True == 1 == 1.0` と見るので
    使わない）。"""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def differences(source: dict, sample: dict) -> "list[str]":
    """元と見本で値の違う項目の名前（`_doc` と `allow_ports` のほか。 片方にだけある項目も違いに数える。 値は型まで
    比べる）。"""
    keys = (set(source) | set(sample)) - IGNORED
    return sorted(str(k) for k in keys if not same(source.get(k, _MISSING), sample.get(k, _MISSING)))


def precheck(plan) -> "list[str]":
    """土台の差し込みの口 `precheck`。 断る理由の並びを返す（空なら通す）。"""
    try:
        sample = read_sample(plan.repo)
    except ValueError as e:
        return [str(e)]
    source = dict(plan.policy_data)
    if not source:
        return ["門番の設定の元を確かめた値が空です（土台が元を照らす前に呼ばれたか、 元が空）"]
    names = differences(source, sample)
    if not names:
        return []
    shown = "・".join(names[:SHOWN]) + (f" ほか {len(names) - SHOWN} 項目" if len(names) > SHOWN else "")
    return [f"門番の設定の元が、 Repository の見本 {SAMPLE} と食い違います（違う項目: {shown}。 `_doc` と allow_ports の"
            "ほかを同じにします）。 人が見本から元を置き直してから起こします"]
