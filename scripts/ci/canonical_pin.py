#!/usr/bin/env python3
"""正本の検査の道具の版の固定の印（`scripts/ci/CANONICAL_PIN`）の形を決めて読む、 小さな部品（#605）。

MirumeAI/development-docs#1253 の 2026-12-23 の利用者の決定 21-1-a（`.github` の main に置く印のファイルで、 各
Repository の正本の検査が使う道具の commit を固定する）。 ほかの Repository の正本の検査（`run_required_verification.py`）は、
`.github` の clone の `origin/main` の印に書いた commit の道具と再利用 workflow で流れ、 記録の行の正本の ref が「固定」に
なる。 門の記録の道具（`gate_record.py`）は、 記録の正本の commit を今の main の印と比べ、 merge の命令は印のファイルが
門の時と同じことを照らす。 `.github` の main が印を変えずに進んでも、 ほかの Repository の門の前の記録は古くならない。

印は、 40 桁の小文字の 16 進の commit と改行 1 つだけのファイル（ほかの字・空白・2 行目・改行の無い形は受けない）。
上げるのは、 印のファイルだけを変える `.github` の Pull Request（本文と印は `gate_record.py pin-bump` が作る）。
`MirumeAI/.github` 自身の検査は、 今までどおり `origin/main` の道具で流れる（固定は、 ほかの Repository の検査の物）。

この部品は正本の検査が読む物（`gate_record.CANON_NOT_READ` に入れない）。 読むだけで、 git も GitHub も触らない。

このリポジトリは **Public**。 顧客名・社内 URL・IP アドレスをここに書かない。
"""
from __future__ import annotations

import hashlib
import re

#: 印のファイルの道（`MirumeAI/.github` の中）
PIN_REL = "scripts/ci/CANONICAL_PIN"
#: 記録の行の正本の ref の欄に書く言葉（印の commit の道具で流した印。 `正本の道具 MirumeAI/.github 固定 <commit 12 桁>`）
PIN_WORD = "固定"
#: `--canonical-ref` を渡して流した、 ほかの Repository の記録の ref の欄の頭（門に使わない。 21-4-a）
OUTSIDE_WORD = "固定の外:"
#: 固定を知る道具の印: 印の commit の木にこの部品があれば、 その commit の検査の道具は固定の形で流せる（最初の固定の前の
#: commit を印にしたときは、 検査の道具が止まる）
AWARE_REL = "scripts/ci/canonical_pin.py"
#: 印の中身の形（40 桁の小文字の 16 進と改行 1 つ）
FORM = re.compile(rb"[0-9a-f]{40}\n")
#: 印のファイルの大きさの上限（形のとおりなら 41 バイト。 大きな物を読み込まない）
MAX_BYTES = 64


class PinError(ValueError):
    """印の形が違う。"""


def parse(data: "bytes | None") -> str:
    """印の中身（bytes）から commit（40 桁）を取り出す。 無い・形が違えば PinError。"""
    if data is None:
        raise PinError("固定の印のファイルがありません")
    if len(data) > MAX_BYTES or not FORM.fullmatch(data):
        raise PinError("固定の印の形が違います（40 桁の小文字の 16 進の commit と改行 1 つだけ）")
    return data[:40].decode("ascii")


def render(commit: str) -> bytes:
    """commit（40 桁）を印の中身にする。 形が違えば PinError。"""
    data = f"{commit}\n".encode("ascii", "replace")
    parse(data)
    return data


def blob_sha(data: bytes) -> str:
    """git の blob の名前（sha1。 GitHub の contents の `sha` と同じ）。 merge の命令が、 印のファイルが門の時と同じことを
    照らすのに使う。"""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
