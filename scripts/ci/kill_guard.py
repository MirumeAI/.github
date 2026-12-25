"""試験の venv に置く、 `kill(-1)` にあたる合図を断る守り（#667）。

`os.kill(-1, 合図)` と `os.killpg(1, 合図)`（`killpg` は中で `kill(-pgrp)` を呼ぶので、 どちらも `kill(-1)`）は、 流した利用者
の全部の処理（tmux の server・ssh の接続・ほかの Claude Code のセッション・検査の道具そのもの）に届く。 試験で
`subprocess.Popen` を偽物（`unittest.mock.MagicMock`）に替えると、 偽物の `pid` は数に直すと 1 になる。

正本の検査（`run_required_verification.py`）と先に流す検査（`scoped_check.py`）は、 試験を流す venv の site-packages に、
この中身を `_mirumeai_kill_guard.py` として、 読み込む 1 行を `_mirumeai_kill_guard.pth` として置く（段ごとに置き直す。
`sitecustomize` は上書きしない）。 その venv の Python は、 起動の時に `os.kill`・`os.killpg` を包み、 番号を数に直してから
照らして、 合図 0（届くかを見るだけ）のほかは `PermissionError` で断る。 ほかの番号は今までどおり送る。

守りは Python の中の呼び出しだけを断る（shell の `kill -1` は断らない）。 根の直しは、 それぞれの Repository で合図を送る所が
番号を照らすこと。 このファイルは標準の部品だけを読む（置いた venv のどの Python でも読める形）。
"""
from __future__ import annotations

import operator

#: venv の site-packages に置く名前
MODULE = "_mirumeai_kill_guard"
#: 置いたことの印（包みを 2 度重ねない）
MARK = "_mirumeai_kill_guard"


def _number(value: object) -> "int | None":
    """番号を数に直す（偽物も `__index__` で直る）。 直せない値は None（本物の呼び出しに任せる）。"""
    try:
        return operator.index(value)
    except TypeError:
        return None


def install(osmod) -> bool:
    """`osmod`（`os`）の `kill`・`killpg` を包む。 包んだら真（もう包んであれば偽）。"""
    if getattr(osmod, MARK, False):
        return False
    real_kill, real_killpg = osmod.kill, osmod.killpg

    def kill(pid, sig, /):
        if sig != 0 and _number(pid) == -1:
            raise PermissionError("検査の守り: kill(-1, 合図) は、 流した利用者の全部の処理に届くので送りません"
                                  "（MirumeAI/.github#667）")
        return real_kill(pid, sig)

    def killpg(pgid, sig, /):
        if sig != 0 and _number(pgid) == 1:
            raise PermissionError("検査の守り: killpg(1, 合図) は kill(-1, 合図) と同じで、 流した利用者の全部の処理に届くので"
                                  "送りません（MirumeAI/.github#667）")
        return real_killpg(pgid, sig)

    kill.__wrapped__, killpg.__wrapped__ = real_kill, real_killpg
    osmod.kill, osmod.killpg = kill, killpg
    setattr(osmod, MARK, True)
    return True


def place(venv) -> list:
    """venv（`<venv>/lib/python*/site-packages`）に守りを置き直し、 置いた site-packages の並びを返す。

    中身が同じなら書かない。 違うときは同じ dir の一時のファイルに書いてから入れ替える（同じ venv を使い回すほかの検査と
    重なっても、 半分だけの中身を読ませない）。 置き場が無い venv では何もしない（空の並び）。
    """
    import contextlib
    import os
    import tempfile
    from pathlib import Path

    text = Path(__file__).read_text(encoding="utf-8")
    done = []
    for sp in sorted(Path(venv).glob("lib/python*/site-packages")):
        if sp.is_symlink() or not sp.is_dir():
            continue
        for name, body in ((f"{MODULE}.py", text), (f"{MODULE}.pth", f"import {MODULE}\n")):
            dst = sp / name
            if dst.is_file() and not dst.is_symlink() and dst.read_text(encoding="utf-8") == body:
                continue
            fd, tmp = tempfile.mkstemp(dir=sp, prefix=f".{name}.")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(body)
                os.chmod(tmp, 0o644)
                os.replace(tmp, dst)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
                raise
        done.append(sp)
    return done


if __name__ == MODULE:                                  # venv の .pth から読まれたとき（道具の試験の読み込みでは包まない）
    import os as _os
    install(_os)
