#!/usr/bin/env bash
# 保護 Branch への直接 commit / push などを拒否する PreToolUse hook の入口（MirumeAI/.github#597）。
#
# 標準入力で Claude Code から JSON を受け取り、 同じ dir の主の script（guard_main.py）に渡す。 拒否する場合は
# 終了コード 2 と標準エラーの理由を返す。 判定はすべて主の script が行う（読み手・書き込みの見分けの表・方針。
# 主の script の頭の説明）。 ここは、 主を動かせないときに拒否するだけ:
#   - bash が古い（4.4 より前。 古い版を装う MIRUME_GUARD_ASSUME_BASH は低くする向きにだけ効く）
#   - python3 が無い・主の script が無い・python3 が落ちた・決まった形の出力を返さない
#   - そのほか、 0 と 2 のほかの終わり方（下の trap）
#
# **設計の前提: ここは「うっかり」を止める壁であって、 敵対的な回避を完全に塞ぐものではない。**

set -uo pipefail

# **判断できないまま終わったら、 拒否する。** 決まった終わり方は 0（通す）と 2（拒否）だけ。 それ以外で終わると、
# Claude Code は 2 以外を「拒否ではない」として通してしまう。
trap '_rc=$?; if [ "$_rc" -ne 0 ] && [ "$_rc" -ne 2 ]; then
  echo "MirumeAI 開発ルールにより拒否しました: ガードが判断できないまま終わった（終了コード $_rc）" >&2
  exit 2
fi' EXIT

deny() {
  echo "MirumeAI 開発ルールにより拒否しました: $1" >&2
  [ -n "${2:-}" ] && echo "$2" >&2
  echo "Issue 番号付きの作業 Branch を作り、 Pull Request 経由で変更してください。" >&2
  exit 2
}

# bash 4.4 より古い版では拒否する（前のガードと同じ要件。 macOS の既定は 3.2）。 試験では MIRUME_GUARD_ASSUME_BASH
# （例 4.3）で古い版を装える。 **低くする向きにだけ効く**（高い版を書いても、 本当の版より新しくはならない）
_bv_major="${BASH_VERSINFO[0]}"; _bv_minor="${BASH_VERSINFO[1]}"
case "${MIRUME_GUARD_ASSUME_BASH:-}" in
  [0-9]*.[0-9]*)
    _am="${MIRUME_GUARD_ASSUME_BASH%%.*}"; _an="${MIRUME_GUARD_ASSUME_BASH#*.}"; _an="${_an%%.*}"
    case "$_am$_an" in
      *[!0-9]*) ;;
      *) if [ "$_am" -lt "$_bv_major" ] || { [ "$_am" -eq "$_bv_major" ] && [ "$_an" -lt "$_bv_minor" ]; }; then
           _bv_major="$_am"; _bv_minor="$_an"
         fi ;;
    esac ;;
esac
if [ "$_bv_major" -lt 4 ] || { [ "$_bv_major" -eq 4 ] && [ "$_bv_minor" -lt 4 ]; }; then
  deny "bash $_bv_major.$_bv_minor ではコマンドを正しく検査できない（4.4 以上が要る）" \
       "新しい bash を PATH の先に置いてください（macOS では Homebrew の bash）。"
fi

# 試験のためだけの入口: 内部の失敗を起こし、 上の trap が拒否に替えることを確かめる。 **拒否の向きにしか効かない。**
[ -z "${MIRUME_GUARD_TEST_INTERNAL_ERROR:-}" ] || exit 3

# python3 が無い環境では判定できない。 **素通しせず拒否する。**
command -v python3 >/dev/null 2>&1 \
  || deny "python3 が無く、 コマンドを検査できない" "python3 を入れるか、 この操作を手元のターミナルで行ってください。"

_here="${BASH_SOURCE[0]%/*}"
[ "$_here" != "${BASH_SOURCE[0]}" ] || _here=.
_main="$_here/guard_main.py"
[ -f "$_main" ] || deny "ガードの主の script が無い（$_main）" \
  "ガードの入口と主の script（.claude/hooks/guard_main.py）は組で置きます。 正本（MirumeAI/.github）から写してください。"

# python3 は -I で起動する（作業の場所の module と PYTHON* の環境変数を読まない。 主の script の dir も
# module の道に入れない）。 -S で site を読まない（site-packages の .pth の中の命令を流さない。 主の script は標準の
# module だけで動く。 #603 の Reviewer B の MINOR-1）。 入出力は -X utf8 で UTF-8 にそろえる（環境の文字コードが cp932
# などでも同じ判定にする）。 最後の引数の - は、 判定する入力を標準入力から読む印
_out="$(python3 -I -S -X utf8 "$_main" - 2>/dev/null)"; _prc=$?

# **python3 が在っても、 動いているとは限らない**（例: Windows の Store の代わりの python3 は何も出さずに終わる）。
# 決まった印で始まる出力のときだけ、 その答えに従う。
case "$_out" in
  '@@GUARD@@ALLOW')
    [ "$_prc" -eq 0 ] && exit 0
    deny "python3 が途中で落ちた（終了コード $_prc）" "python3 -c 'print(1)' が動くかを確かめてください。" ;;
  '@@GUARD@@DENY'$'\n'*)
    printf '%s\n' "${_out#*$'\n'}" >&2
    exit 2 ;;
esac
deny "python3 の出力を読めない（python3 が正しく動いていない）" "python3 -c 'print(1)' が動くかを確かめてください。"
