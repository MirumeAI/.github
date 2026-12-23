#!/usr/bin/env bash
# 保護 Branch への直接 commit / push を拒否する PreToolUse hook。
#
# 標準入力で Claude Code から JSON を受け取り、 拒否する場合は終了コード 2 と
# 標準エラーの理由を返す。
#
# **設計の前提: ここは「うっかり」を止める壁であって、 敵対的な回避を
# 完全に塞ぐものではない。** ターミナルから直接叩けば素通りする。
# それでも、 書き方を少し変えただけで抜けることは無いようにする。
#
# 判定の考え方:
#   - 先頭の飾り (env / command / bash -c / 絶対パス / VAR=val / 括弧) を剥がす
#   - 区切る前に、 bash が命令の引数として渡さない物を外す: 出力・入力の向け先（`2>&1`・
#     `>/dev/null` など）と、 python3 がコードとして読む heredoc の本文（#400）と、 cat などが data として
#     読む heredoc の本文（#420）。 bash と読み方が食い違うおそれのある形や、 下の区切りが中身を読めない
#     命令があるときは、 何も外さない（前と同じ読み方。 下の simple・clean）
#   - `;` `&&` `||` `|` `&` と改行で区切って、 1つずつ見る（向け先の `>&`・`<&`・`&>` の & では区切らず、
#     命令の名前の前の向け先も飾りとして剥がす。 何も外さない形でも、 向け先で命令を見落とさない）。
#     引用の中の区切りで割れた git・gh は、 引用が閉じる所までをつないだ物も見る（足すだけ）。
#     cd は前と同じくすべて追い、 git は前の読み方が使う場所と、 確かでない cd（管の中・& で後ろに回した物
#     など）を追わなかったときの場所でも調べる（止める側に足すだけ。 下の「cd の先」）
#   - `git -C <dir>` と `cd <dir> &&` を追って、 **どの Repository に対する
#     操作か**を特定してから Branch を調べる
#   - 判断できないときは **拒否側へ倒す** (通してしまうより止めるほうが安い)。
#     古い bash・python3 の失敗・途中で落ちたときも、 黙って通さず拒否する
#   - **Product Release のタグは人（Core の maintainer）が打つ。** Agent の
#     `git tag` の作成・削除・付け替えと、 タグの push・削除を止める
#     （一覧と確かめは通す。 人が自分のターミナルで打つタグは止めない）
#   - **効いているガードと設定・読み込み元の clone は、 shell の命令でも git でも書き換えさせない**（#594）。
#     読み込み元の clone の作業ツリーの中のファイルは、 Edit・Write でも書き換えさせない（利用者の選択 10-a）。
#     どこが「効いている」かは、 下の「効いているガードと設定・読み込み元の clone・外から渡す git の設定・門の印の行」。
#     外から渡す git の設定（GIT_CONFIG_* など）があるときの git の書き込みと、 門の決まりの裏打ち
#     （`Human Verification:`・`Human Adjudication:` で始まる行を書く gh・git の文と、 head を固定しない gh pr merge）も止める
#
# **守るのは、 作業 Branch の形でない Branch すべて**（development-docs #220）。 作業 Branch は
# `feature/`・`fix/`・`experiment/` で始まる名前（Issue 番号つき。 開発の手順の Branch の名前）。
# main・LEGACY の長期 Branch・demo などは、 名前を書かずにまとめて守る（長期 Branch の名前には
# 案件の名前が入るので、 Public の正本には書けない）。 守る Branch を環境変数で変える形は無くした
# （変えると main が守られなくなっていた。 development-docs #200）。

set -uo pipefail

# **判断できないまま終わったら、 拒否する。** 決まった終わり方は 0（通す）と 2（拒否）だけ。
# それ以外（未定義の変数で落ちた・python3 が落ちた など）で終わると、 Claude Code は
# 2 以外を「拒否ではない」として通してしまう（bash 4.3 で、 引数の無い `git push` が
# 終了コード 1 で落ちて通ることを確かめた。 2026-10-22）。
trap '_rc=$?; if [ "$_rc" -ne 0 ] && [ "$_rc" -ne 2 ]; then
  echo "MirumeAI 開発ルールにより拒否しました: ガードが判断できないまま終わった（終了コード $_rc）" >&2
  exit 2
fi' EXIT

# 作業 Branch の形か。 これ以外の Branch は守る
is_work() { case "$1" in feature/?*|fix/?*|experiment/?*) return 0 ;; *) return 1 ;; esac; }

deny() {
  echo "MirumeAI 開発ルールにより拒否しました: $1" >&2
  [ -n "${2:-}" ] && echo "$2" >&2
  echo "Issue 番号付きの作業 Branch を作り、 Pull Request 経由で変更してください。" >&2
  exit 2
}

# **bash 4.4 より古いと、 判定の途中で落ちる**（空の配列と set -u。 macOS の既定は 3.2）。
# 落ちても上の trap で拒否になるが、 何が足りないかを言ってから止める。
# 試験では MIRUME_GUARD_ASSUME_BASH（例 4.3）で古い版を装える。 **低くする向きにだけ効く**
# （高い版を書いても、 本当の版より新しくはならない）。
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

# 試験のためだけの入口: 内部の失敗を起こし、 上の trap が拒否に替えることを確かめる。
# **拒否の向きにしか効かない。**
[ -z "${MIRUME_GUARD_TEST_INTERNAL_ERROR:-}" ] || exit 3

RS_HINT="読み込み元の clone（家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定のフックが指すガードの clone）は main のまま変えず、 \`git -C <道> pull --ff-only\` だけで最新にします（個人の設定のフックがこの clone のガードを流し、 共通ルールもここから読むため）。 直すときは、 その clone の中で \`python3 ~/.claude/scripts/work-setup.py worktree <Issue 番号> <feature|fix|experiment> <短い説明>\` で Issue ごとの作業ツリーを作り、 そこで直して Pull Request にしてください。"
TAG_HINT_NEW="新しい Product Release のタグは、 Core の maintainer（人）が自分のターミナルで打ちます。 Agent は命令の案と確かめだけを出してください。"
TAG_HINT_KEEP="タグは消さない・動かさない（LEGACY を含む）。 Agent は、 タグの push・削除・付け替えの命令も、 その案も出しません。"
RELEASE_HINT="GitHub Release は、 人も Agent も手で作らない・変えない・消さない。 今は GitHub Actions を使わないので、 CI も Release を作りません（作る仕組みは後で決める）。"
# gh の組み込みの命令（下の Python の GH_TOP と同じ。 ほかは別名か拡張）
GH_TOP_LIST="agent-task alias api attestation auth browse cache codespace completion config copilot discussion extension gist gpg-key help issue label licenses org pr preview project release repo ruleset run search secret skill ssh-key status variable version workflow"

# $1 が $2 の略（$3 文字以上の頭）か。 git は紛れの無い旗の略を受け付ける（--tag・--del など）
prefix_of() { [ "${#1}" -ge "$3" ] && [ "${2#"$1"}" != "$2" ]; }

# ------------------------------------------------- Core の置き場（development-docs#1064）
# **外観検査の 2 つの Core（GDM-inspection・GDM-inspection-engine）を変えるのは、 プラットフォームの
# セッションだけ。** その作業は共通ルールの clone の隣（家の下の MirumeAI/。 開発の標準の 1 章）で行う。
# 案件のフォルダなど、 その外では次を止める:
#   - Core の clone を作る（git clone・gh repo clone。 作る先がその外のとき）
#   - Core の作業ツリーを作る・動かす（git worktree add・move）
#   - Core の Repository の commit を作る・送る・取る（commit・merge・rebase・cherry-pick・revert・am・
#     pull・push・fetch・remote update。 案件のフォルダの今ある Core の clone は、 組が読む作業ツリーの元
#     なので fetch もしない）。 Core の Repository の URL へ、 その外から push するのも止める
# 止めない物: 読むだけの操作（status・log・show・diff など）・Core の Issue と Pull Request の操作（gh issue・
# gh pr）・マシンビジョンの Core（#1064 の決定の外）・案件の顧客 Repository・片付けの worktree remove と prune
# （消すのは人が名指しして承認した物だけ。 決まりの文で守る）。
# Core の Repository かは、 Repository の remote の URL（url と pushurl）で見分ける。 置き場は、 作業ツリーの
# 根と共通の .git の**実の道**（リンクを辿った後）の両方が、 家の下の MirumeAI/ の下かで見分ける。
# -C・cd の先と作る先の頭の `~`・`$HOME`・`${HOME}`（とその下）は家の道として読む。 Core の前の名前（GitHub が今の
# Core へ転送する）も Core と読む。
# -C や cd の先が読めない（ほかの $ のある道など）ときは、 Core の Repository かを決められないので、 Core の照らしは
# 通し、 ほかの項目と同じく決まりの文に任せる（そのような場所の commit は、 下の Branch の照らしが Branch を読めずに
# 止める。 送り先を名指しした push は、 送り先の Branch の照らしだけで決まる。 fetch・pull・clone などは通る）。
# Core と分かっていて、 作る先や動かす先が読めないときは止める。
CORE_HINT="Core を変えるのはプラットフォームのセッションだけです（MirumeAI/development-docs#1064）。 Core の不具合は Core の Issue に、 足りない差し込みの口は development-docs の改善依頼に書き、 プラットフォームのセッションに知らせてください。 プラットフォームのセッションは、 共通ルールの clone の隣（家の下の MirumeAI/）で作業してください。"

# $1 が外観検査の Core の Repository を指すか（URL・scp の形・gh の owner/repo の形。 前の名前も）
core_url() {
  local u; u="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  while [ "${u%/}" != "$u" ]; do u="${u%/}"; done
  u="${u%.git}"
  while [ "${u%/}" != "$u" ]; do u="${u%/}"; done
  case "$u" in
    mirumeai/gdm-inspection|*/mirumeai/gdm-inspection|*:mirumeai/gdm-inspection) return 0 ;;
    mirumeai/gdm-inspection-engine|*/mirumeai/gdm-inspection-engine|*:mirumeai/gdm-inspection-engine) return 0 ;;
    # 前の名前（GitHub が今の Core へ転送する）も Core と読む
    mirumeai/pdm|*/mirumeai/pdm|*:mirumeai/pdm) return 0 ;;
    mirumeai/image-acquisition-pdm|*/mirumeai/image-acquisition-pdm|*:mirumeai/image-acquisition-pdm) return 0 ;;
  esac
  return 1
}

# $1 の道の Repository が、 remote の URL で Core を指すか
repo_is_core() {
  local line
  while IFS= read -r line; do
    core_url "${line#* }" && return 0
  done < <(git -C "$1" config --local --get-regexp '^remote\..*\.(url|pushurl)$' 2>/dev/null)
  return 1
}

# $1 の実の道（無い所もリンクを辿れる所まで辿る）。 読めなければ空
real_of() { python3 -I -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1" 2>/dev/null || true; }

# $1 の道が、 家の下の MirumeAI/ の下か（どちらも実の道で比べる。 MirumeAI/ そのものは含まない）
under_core_home() {
  local h p
  [ -n "${HOME:-}" ] || return 1
  h="$(real_of "$HOME/MirumeAI")"; p="$(real_of "$1")"
  [ -n "$h" ] && [ -n "$p" ] || return 1
  case "$p/" in "$h"/?*) return 0 ;; esac
  return 1
}

# $1 の道の Repository の作業ツリーの根と共通の .git が、 どちらも家の下の MirumeAI/ の下か
repo_in_core_home() {
  local top common
  top="$(git -C "$1" rev-parse --show-toplevel 2>/dev/null)" || return 1
  common="$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 1
  [ -n "$top" ] && [ -n "$common" ] || return 1
  under_core_home "$top" && under_core_home "$common"
}

# 命令の中の道を、 $2（-C か cd の先）から見た道にする。 頭の `~`・`$HOME`・`${HOME}` は家の道として読む。
# 読めない（ほかに $・` がある・空）ときは空
place_of() {
  local p="$1" base="$2"
  case "$p" in "~") p="${HOME:-}" ;; "~/"*) p="${HOME:-}/${p#\~/}" ;; esac
  case "$p" in '$HOME'|'${HOME}') p="${HOME:-}" ;; '$HOME/'*) p="${HOME:-}/${p#'$HOME/'}" ;; '${HOME}/'*) p="${HOME:-}/${p#'${HOME}/'}" ;; esac
  case "$p" in *'$'*|*'`'*|"") printf ''; return ;; esac
  case "$base" in *'$'*|*'`'*) printf ''; return ;; esac
  case "$p" in /*) printf '%s' "$p" ;; *) printf '%s/%s' "$base" "$p" ;; esac
}

# -C・cd の先の道を、 Core の照らしに使う形にする（頭の `~`・`$HOME`・`${HOME}` を家の道として読む。 ほかに $・` が
# 残れば、 読めないのでそのまま〔dir として見つからないので、 Core の照らしは決まりの文に任せる〕）
core_base() {
  local p="$1"
  case "$p" in "~") p="${HOME:-}" ;; "~/"*) p="${HOME:-}/${p#\~/}" ;; esac
  case "$p" in '$HOME'|'${HOME}') p="${HOME:-}" ;; '$HOME/'*) p="${HOME:-}/${p#'$HOME/'}" ;; '${HOME}/'*) p="${HOME:-}/${p#'${HOME}/'}" ;; esac
  printf '%s' "$p"
}

# 作る clone の名前の既定（git clone・gh repo clone と同じく、 末尾の / と .git を外した最後の部分）
clone_default_dir() {
  local u="$1"
  while [ "${u%/}" != "$u" ]; do u="${u%/}"; done
  u="${u%.git}"; u="${u##*/}"; u="${u##*:}"
  printf '%s' "$u"
}

# 作る先 $1（place_of の結果）が家の下の MirumeAI/ の下でなければ止める
core_dest_check() {
  local what="$1" dest="$2"
  [ -n "$dest" ] || deny "$what（作る先の道を読めない）" "$CORE_HINT"
  under_core_home "$dest" || deny "$what（共通ルールの clone の隣の外に作る）" "$CORE_HINT"
}

# $1 が git の組み込みの子命令か（git は別名より組み込みを先に使う）。 一覧を取れない git では偽（別名を解く側・
# 止める側へ倒す。 #472）
_GIT_BUILTINS=""                             # 一覧を 1 度だけ取る（同じ処理の中で git は替わらない）
is_git_builtin() {
  [ -n "$_GIT_BUILTINS" ] || _GIT_BUILTINS=" $(git --list-cmds=builtins 2>/dev/null | tr '\n' ' ') "
  case "$_GIT_BUILTINS" in *" $1 "*) return 0 ;; esac
  return 1
}
# git の組み込みの子命令の一覧を取れるか（取れない git では、 別名を解く前の子命令でも調べる。 #472）
git_builtins_known() { [ -n "$(git --list-cmds=builtins 2>/dev/null)" ]; }
# $1 が git の別名なら中身を出して 0。 別名でない・組み込みの子命令なら 1（#472）。 別名は、 命令の文の
# `-c alias.<名前>=…`（後の物が勝つ）と、 その場所の Repository・家・機械の設定から読む
git_alias() {
  local n v k
  n="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  v=""
  for ((k=${#CLI_AN[@]}-1; k>=0; k--)); do
    if [ "${CLI_AN[$k]}" = "alias.$n" ]; then v="${CLI_AV[$k]}"; break; fi
  done
  if [ -z "$v" ]; then
    if [ -d "$TARGET" ]; then
      v="$(git -C "$TARGET" config --get "alias.$n" 2>/dev/null || true)"
    else
      v="$(git -C / config --get "alias.$n" 2>/dev/null || true)"   # 場所を読めないときは家と機械の設定だけ
    fi
  fi
  [ -n "$v" ] || return 1
  is_git_builtin "$1" && return 1
  printf '%s' "$v"
}

# ---------------------------------------------------------------- 入力
# python3 が無い環境では判定できない。 **素通しせず拒否する。**
# 通してしまうと、 ガードが無いことに誰も気づかないまま進んでしまう。
if ! command -v python3 >/dev/null 2>&1; then
  deny "python3 が無く、 コマンドを検査できない" \
       "python3 を入れるか、 この操作を手元のターミナルで行ってください。"
fi

# python3 は -I で起動する。 作業の場所の module と PYTHON* の環境変数を読まない
# （作業の場所に標準と同じ名前のファイル、 たとえば json.py があると、 それを読んで判定が変わる）。
# 入出力は -X utf8 で UTF-8 にそろえる（環境の文字コードが cp932 などだと、「—」のような
# 文字で落ちて、 正しい命令まで拒否してしまう。 -I なので PYTHONIOENCODING は効かない）。
CMD="$(python3 -I -X utf8 -c '
import json, posixpath, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("@@PARSE_ERROR@@"); sys.exit(0)
ti = d.get("tool_input") or {}
name = d.get("tool_name") or ""
if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
    # 道は、 照らす前に正規化する（区切り・逆斜線・「.」「..」・大文字小文字・
    # 各部分の末尾の空白と点。 Windows は末尾の空白と点を落として同じファイルにする）。
    # 同じファイルを別の書き方で指しても、 下の保護から外れないように
    p = raw = str(ti.get("file_path") or ti.get("notebook_path") or "")
    if p:
        p = posixpath.normpath(p.replace("\\", "/")).lower()
        p = "/".join(x.rstrip(" .") or x for x in p.split("/"))
    # **案件のフォルダに versions.dev.yaml を書かせない**（MirumeAI/development-docs#1209 の決定 4-a と 1-a。 #574）。
    # 家の下の MirumeAI/ と試しの置き場（~/.cache/mirumeai/try/）の下は通す（実の道で比べる）。 同じ場所の
    # versions.yaml が core_set: machine_vision の行を持てば通す（マシンビジョンの実機 PC の例外）。 家の道が
    # 分からないときは止める。 shell の命令で作る形は見分けない（決まりの「止められない物」）
    tag = "@@FILE@@"
    if p and p.rsplit("/", 1)[-1] == "versions.dev.yaml":
        import os, re
        home = os.environ.get("HOME") or ""
        tag = "@@DEVYAML@@"
        if home:
            real = os.path.realpath(os.path.abspath(os.path.expanduser(raw.replace("\\", "/"))))
            tops = (os.path.join(home, "MirumeAI"), os.path.join(home, ".cache", "mirumeai", "try"))
            if any(real.startswith(os.path.realpath(t).rstrip("/") + "/") for t in tops):
                tag = "@@FILE@@"
            else:
                try:
                    with open(os.path.join(os.path.dirname(real), "versions.yaml"), encoding="utf-8") as f:
                        if any(re.fullmatch(r"core_set:[ \t]*machine_vision[ \t]*(#.*)?", ln.rstrip("\r\n")) for ln in f):
                            tag = "@@FILE@@"
                except (OSError, UnicodeDecodeError, ValueError):
                    pass
    # **読み込み元の clone の作業ツリーの中は、 Edit・Write で書かせない**（#594。 2026-12-23 の利用者の選択 10-a）。
    # 読み込み元の clone は、 家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定のフックが指す
    # ガードの clone（下の命令の照らしの _rs_roots と同じ。 実の道で比べる）。 そこから作った作業ツリーは当たらない
    import os, re
    home = os.environ.get("HOME") or ""
    if p and home and tag == "@@FILE@@":
        roots = {os.path.realpath(os.path.join(home, "MirumeAI", n)) for n in ("development-docs", ".github")}
        for n in ("settings.json", "settings.local.json"):
            try:
                with open(os.path.join(home, ".claude", n), encoding="utf-8", errors="replace") as f:
                    t = f.read(1 << 20)
            except OSError:
                continue
            for m in re.finditer(r"([^\s\"\x27`;|&<>()=\\]+)/\.claude/hooks/", t):
                q = m.group(1)
                for k in ("${HOME}", "$HOME", "~"):
                    if q == k or q.startswith(k + "/"):
                        q = home + q[len(k):]
                        break
                if q.startswith("/"):
                    roots.add(os.path.realpath(q))
        ab = os.path.normpath(os.path.abspath(os.path.expanduser(raw.replace("\\", "/"))))
        for real in (ab, os.path.realpath(ab)):
            if any(real == r or real.startswith(r.rstrip("/") + "/") for r in roots):
                tag = "@@RSFILE@@"
    print(tag + p)
else:
    print("@@CMD@@" + str(ti.get("command") or ""))
' 2>/dev/null)" || deny "python3 で入力を読めない" "python3 -c 'print(1)' が動くかを確かめてください。"

# **python3 が在っても、 動いているとは限らない**（例: Windows の Store の代わりの python3 は
# 何も出さずに終わる）。 決まった印で始まる出力のときだけ先へ進む。
case "$CMD" in
  "@@PARSE_ERROR@@") deny "入力を解釈できない" "" ;;
  "@@FILE@@"*|"@@CMD@@"*|"@@DEVYAML@@"*|"@@RSFILE@@"*) ;;
  *) deny "python3 の出力を読めない（python3 が正しく動いていない）" "python3 -c 'print(1)' が動くかを確かめてください。" ;;
esac

# ------------------------------------------------- ファイル編集の保護
# **Claude の Edit / Write で、ガード（.claude/hooks/）と settings.json・settings.local.json を書き換えさせない。**
# 道は入力を読むときに正規化してある（小文字・「/」の区切り）。
# settings.local.json に disableAllHooks を書くと、個人設定のガードまで止まるため、同じく守る。
# ガードの変更は MirumeAI/.github の Pull Request で案を出し、人の承認（Human Adjudication）と
# merge の後に、正本（.github の main）から写して同期する。人が手でファイルを写す必要はない。
# Edit・Write はどの .claude/ の物も止める。 shell の命令は、 効いている物（家・読み込み元の clone・いまのセッションの
# project・作業 Branch でない checkout の物）への書き込みだけを止め、 作業 Branch の作業ツリーの写しへの写し（案を
# Pull Request にする道）は通す（#594。 下の「効いているガードと設定・読み込み元の clone…」）。 読み込み元の clone の
# 作業ツリーの中は、 Edit・Write も shell の命令も、 どのファイルでも止める（上の入力の読み方の @@RSFILE@@。 #594）。
case "$CMD" in
  "@@RSFILE@@"*)
    deny "読み込み元の clone の作業ツリーのファイルの書き換え: ${CMD#@@RSFILE@@}" "$RS_HINT" ;;
  "@@DEVYAML@@"*)
    deny "案件のフォルダの versions.dev.yaml の書き込み: ${CMD#@@DEVYAML@@}" \
         "案件のフォルダには versions.dev.yaml を置きません（管理者も作業者も。 MirumeAI/development-docs#1209 の決定 4-a）。 Release していない Core を製品と試すのは、 プラットフォームのセッションが ~/.cache/mirumeai/try/ の下で行います。 マシンビジョンの実機 PC の組（同じ場所の versions.yaml が core_set: machine_vision）は通します。" ;;
  "@@FILE@@"*)
    f="${CMD#@@FILE@@}"
    case "$f" in
      */.claude/hooks/*|*/.claude/settings.json|*/.claude/settings.local.json|.claude/hooks/*|.claude/settings.json|.claude/settings.local.json)
        deny "ガード設定の書き換え: $f" \
             "ガードの変更は MirumeAI/.github の Pull Request で案を出し、人の承認と merge の後に正本から写して同期してください。" ;;
    esac
    exit 0 ;;
esac

CMD="${CMD#@@CMD@@}"
[ -n "$CMD" ] || exit 0

# ------------------------------------------------------------ 前処理
# 飾りを剥がし、 1行1コマンドへ分解する。
SEGMENTS="$(python3 -I -X utf8 - "$CMD" <<'PY'
import bisect, os, re, shlex, subprocess, sys

raw = sys.argv[1]

# ---- 出力・入力の向け先と heredoc の本文を外す（#400） ----
# 下の区切りは引用も向け先も見ないので、 `2>&1` を `2>` と `1` に割り、 `>/dev/null` や heredoc の本文の
# 行を命令の引数・命令として読んでいた（作業 Branch への push や Python のコードを止めていた）。
# ここでは bash と同じ読み方で語と区切りを読み、 bash が引数として渡さない物だけを外してから、
# 前と同じ区切りへ渡す（外した後の判定は、 向け先と本文を書かなかった命令への前の判定と同じ）。
# 外すのは次の 3 つだけ:
#   - 向け先（`2>&1`・`>/dev/null`・`> log`・`&>log`・`<in`・`<<<x` など）。 先が単純な語のとき。
#     heredoc の印（`<<'EOF'`）も外す（本文は残し、 次の条件に当たらなければ前と同じく調べる）
#   - heredoc の本文。 python3 が本文をコードとして読み（`python3 -`・`python3` だけ）、 後ろの管の先が
#     出力を流すだけの命令で、 本文が展開されない（区切りの印が引用か、 本文に $ と ` が無い）とき。
#     本文が shell として流れる形（`bash <<EOF`・`sh -s <<EOF`・`| bash` へつなぐ形・`python3 -c` などで
#     本文を data として読む形）は外さず、 前と同じく本文の行を命令として調べる。 外す本文でも、
#     前の読み方が判定に使う区切り（飾りを剥がした頭が git・gh・cd の物）は、 元の順で残して調べる
#     （下の _kept。 Python の関数の呼び出しの形 `git(…)` だけを除く）
#   - heredoc の本文。 cat など（PIPE_OK）が本文を data として読み、 後ろの管の先も PIPE_OK で、 本文が
#     展開されず、 終わりの印で閉じ、 文の全体が DATA_OK（_data_ok。 命令の頭がすべて、 ファイルも命令として
#     流さない命令で、 後で流れうる道を書かず、 書き先がすべて文書の拡張子の素の道）のとき。 本文の行はすべて外す（#420。 本文は文書などの data で、
#     書いた後に流す形は文の中に無い）。 ほかのときは、 前と同じく本文の行を命令として調べる
# 外すのは、 元の命令の全体を bash と同じに読めて、 下の区切りが中身を読める単純な命令の並びのときだけ
# （simple）。 読み方が食い違うおそれのある形（Bail: 逆引用符・二重引用符の中の $(…)・行の継ぎ・$[…]・
# 閉じない引用・読めない区切りの印など）と、 括弧・`$(…)`・`{ }`・if などの複合の命令・展開（$x・${x}・
# {a,b}）・eval・xargs・命令の名前を替える alias・hash・enable が 1 つでもあれば、 何も外さない（前と
# 同じ読み方）。 外さない heredoc の本文（shell に流れうる）も、 同じく単純な命令の並びでなければ、
# 何も外さない。 前の読み方が読めない命令がほかにあると、 向け先の語や本文の行がたまたま止めていた形が、
# 外すと通ってしまうため。
# 括弧の後ろ（印と本文の間も）の heredoc の印は Bail する（`$(…)` の中では、 bash は印で始まり `)` を
# 含む行も本文の終わりと読む）
HD_FLAGS = re.compile(r'-[BEIOPSsuq]+')            # python3 の値を取らない旗（-c・-m・-W・-X は外さない側）
HD_PYTHON = re.compile(r'python3?(?:\.[0-9]+)?')
PIPE_OK = ('cat', 'head', 'tail', 'grep', 'wc', 'tee')   # 受けた物を命令として流さない管の先
QUIET = PIPE_OK + ('echo', 'printf', 'true')       # 引数も受けた物も命令として流さない命令（#420）
DATA_LOOK = QUIET + ('cd', 'mkdir', 'ls')          # 上に加えて、 ファイルを命令として流さない命令（#420）
BRANCH_ONLY = ('commit', 'merge', 'rebase', 'cherry-pick', 'revert', 'am')   # 下の判定が今の Branch だけを見る子命令
# 書いた物が後で命令として流れうる道（Git の hook・Claude Code と MCP の設定・shell の起動のファイル）。 語にあれば
# data の本文を外さない（#420）。 大文字と小文字を区別しない機械でも同じファイルになるので、 区別せずに見る。
# Repository ごとに決める hook の置き場（githooks・git-hooks など）も、 名前が hooks で終わる dir として見る
RUNS_LATER = re.compile(r'(?:^|[/=])(?:\.git|\.husky|\.claude|[^/=]*hooks)(?:/|$)'
                        r'|(?:^|[/=])\.(?:bashrc|bash_profile|bash_login|bash_logout|bash_aliases|profile|zshrc|zprofile'
                        r'|zshenv|zlogin|envrc|mcp\.json|claude\.json)$', re.I)   # = の後ろは代入の値の道
GLOB = re.compile(r'[*?\[]')                       # 道を読みきれない語（glob。 語にあれば data の本文を外さない）
# data の本文を外してよい書き先（文書の拡張子で終わる素の道）。 並べた置き場を避ける形ではなく、 許す形で決める
# （名前の書き方の違い〔終わりの点や空白を落とす機械など〕や、 並べていない置き場で抜けないように。 #420）
DOC_TARGET = re.compile(r'[A-Za-z0-9_./-]*[A-Za-z0-9_-]\.(?:md|markdown|rst|log|csv|tsv)', re.I)
DATA_OK = False                                    # data の本文を外してよい文か（下で元の文から決める。 _data_ok）
SAFE = re.compile(r'[A-Za-z0-9_./~-]+')           # 外してよい向け先の先（引用・展開・区切りが無い語）
DELIM = re.compile(r'''([A-Za-z0-9_.-]+)|'([A-Za-z0-9_.-]+)'|"([A-Za-z0-9_.-]+)"|\\([A-Za-z0-9_.-]+)''')
PARAM = re.compile(r'''\$\{[^\s"'`$(){}\\;&|<>]*\}''')
RESERVED = {'if', 'then', 'else', 'elif', 'fi', 'do', 'done', 'case', 'esac', 'while', 'until',
            'for', 'select', 'function', 'coproc', 'time', '{', '}', '!', '[[', ']]'}
ASSIGN = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\+?=')
OPS = re.compile(r'(?P<r>[0-9]*(?:<<<|<<-|<<|<>|<&|<\(|<|>>|>&|>\||>\(|>)|&>>|&>)'
                 r'|(?P<p>\|&|\|(?!\|))|(?P<s>\|\||&&|&|;;&|;;|;&|;)|(?P<g>[()])')
META = frozenset(' \t\n;&|()<>')
RENAME = re.compile(r'BASH_CMDS|BASH_ALIASES|^PATH(?:\+?=|$)')   # 命令の名前が指す物を替える代入
SHELL_CALL = re.compile(r'system|popen|subprocess|check_output|check_call|getoutput|spawn|exec', re.I)
STRLIT = re.compile(r'''("""|\'\'\')(.*?)\1|(["'])((?:\\.|[^\\\n])*?)\3''', re.S)   # Python の文字列


class Bail(Exception):
    """bash と読み方が食い違うおそれのある形。 そのときは何も外さない"""


def _esc(s, i):
    # \ の次の文字。 行の継ぎ（\ と改行）と文の終わりは読まない（bash は行をつなぐ）
    if s[i + 1:i + 2] in ('', '\n'):
        raise Bail
    return i + 2


def _param(s, i):
    m = PARAM.match(s, i)
    if not m:
        raise Bail
    return m.end()


def _dq(s, i):
    """二重引用の中（i は開きの次）。 (閉じの次の位置, 展開（$）があるか)。 中の $(…)・`…`・$[…] は読まない"""
    dyn = False
    while i < len(s):
        c = s[i]
        if c == '"':
            return i + 1, dyn
        if c == '\\':
            i = _esc(s, i); continue
        if c == '`' or (c == '$' and s[i + 1:i + 2] in ('(', '[')):
            raise Bail
        if c == '$':
            dyn = True
            if s[i + 1:i + 2] == '{':
                i = _param(s, i); continue
        i += 1
    raise Bail


def _word(s, i):
    """1 つの語（i から）。 (終わりの位置, 引用・逃がし・展開の無い素の語か, 展開（$・{ }）があるか)"""
    plain, dyn = True, False
    while i < len(s):
        c = s[i]
        if c in META:
            break
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise Bail
            i = j + 1; plain = False; continue
        if c == '"':
            i, d = _dq(s, i + 1); plain = False; dyn = dyn or d; continue
        if c == '\\':
            i = _esc(s, i); plain = False; continue
        if c == '`':
            raise Bail
        if c in '{}':                              # {a,b} の展開は、 1 つの語を幾つにも分ける
            dyn = True
        if c == '$':
            plain = False
            nx = s[i + 1:i + 2]
            if nx != "'":
                dyn = True
            if nx == "'":                          # $'…'（中の \' は閉じではない）
                j = i + 2
                while True:
                    if j >= len(s):
                        raise Bail
                    if s[j] == '\\':
                        j = _esc(s, j); continue
                    if s[j] == "'":
                        break
                    j += 1
                i = j + 1; continue
            if nx == '"':
                i = _dq(s, i + 2)[0]; continue
            if nx == '[':                          # $[…] は算術（中の << は heredoc ではない）
                raise Bail
            if nx == '{':
                i = _param(s, i); continue
            # $( は、 $ までを語にし、 ( を区切りとして読む（複合の命令として扱う）
        i += 1
    return i, plain, dyn


def _body(s, i, hd, toks):
    """heredoc の本文（i は本文の頭）。 終わりの印の行までを読み、 次の位置を返す"""
    start, lines = i, []
    while i < len(s):
        j = s.find('\n', i)
        e = len(s) if j < 0 else j
        line = s[i:e]
        if (line.lstrip('\t') if hd['strip'] else line) == hd['delim']:
            hd['body'], hd['closed'] = '\n'.join(lines), True
            toks.append(('body', start, len(s) if j < 0 else j + 1, hd))
            return len(s) if j < 0 else j + 1
        if not hd['quoted'] and line.endswith('\\'):
            raise Bail                             # 引用しない印では、 行末の \ で行がつながる
        lines.append(line)
        i = e + 1
    hd['body'], hd['closed'] = '\n'.join(lines), False   # 終わりの印が無い: 文の終わりまでが本文
    toks.append(('body', start, len(s), hd))
    return len(s)


_LEXED = {}


def lex(s):
    """_lex の結果（同じ文を何度も読まないよう覚えておく。 返した並びは書き換えない）"""
    r = _LEXED.get(s)
    if r is None:
        if len(_LEXED) > 32:
            _LEXED.clear()
        r = _LEXED[s] = _lex(s)
    return r


def _lex(s):
    """語と区切りの並び・途中で止めたか・複合の命令があるか"""
    # head: 命令の頭か（bash が予約語と読む所）。 代入の語と向け先の後も頭のままと見る（広めに取る）
    toks, pend, cx, i, head = [], [], False, 0, True
    try:
        while i < len(s):
            c = s[i]
            if c in ' \t':
                i += 1; continue
            if c == '\n':
                toks.append(('sep', i, i + 1, '\n'))
                head = True
                i += 1
                for hd in pend:                    # heredoc の本文は、 その行の次の行から順に
                    i = _body(s, i, hd, toks)
                pend = []
                continue
            if c == '#':                           # 語の頭の # から行の終わりまでは注釈
                j = s.find('\n', i)
                i = len(s) if j < 0 else j
                continue
            m = OPS.match(s, i)
            if m:
                if m.group('r'):
                    op = m.group(0).lstrip('0123456789')
                    fd = m.group(0)[:len(m.group(0)) - len(op)]
                    if op in ('<(', '>(') or len(fd) >= 10:
                        raise Bail                 # int に収まらない数字は、 bash は fd と読まず引数にする（10 桁から読まない）
                    if op in ('<<', '<<-'):
                        if cx:
                            raise Bail
                        j = m.end()
                        while j < len(s) and s[j] in ' \t':
                            j += 1
                        d = DELIM.match(s, j)
                        if not d or (d.end() < len(s) and s[d.end()] not in META):
                            raise Bail
                        hd = {'delim': next(g for g in d.groups() if g), 'quoted': d.group(1) is None,
                              'strip': op == '<<-', 'body': None}
                        toks.append(('heredoc', i, d.end(), hd))
                        pend.append(hd)
                        i = d.end(); continue
                    toks.append(('redir', i, m.end(), op))
                elif m.group('p'):
                    toks.append(('pipe', i, m.end(), m.group(0)))
                    head = True
                else:
                    if m.group('g'):
                        cx = True
                    toks.append(('sep', i, m.end(), m.group(0)))
                    head = True
                i = m.end()
                if cx and pend:
                    raise Bail                     # heredoc の印の後の括弧（$( の中では本文の終わりの読み方が違う）
                continue
            e, plain, dyn = _word(s, i)
            w = s[i:e]
            at = head
            if plain and head and w in RESERVED:   # 閉じの語（} fi done esac）は必ず命令の頭に来る
                cx = True
                if pend:
                    raise Bail
            elif not (toks and toks[-1][0] == 'redir') and not ASSIGN.match(w):
                head = False
            toks.append(('w', i, e, plain, dyn, at))
            i = e
    except Bail:
        return toks, True, cx
    return toks, False, cx


def _words(stage, s):
    """1 つの段の語（向け先とその先・heredoc の印を除く）。 素でない語は None"""
    out, skip = [], False
    for t in stage:
        if skip:
            skip = False
            if t[0] == 'w':
                continue
        if t[0] == 'redir':
            skip = True
        elif t[0] == 'w':
            out.append(s[t[1]:t[2]] if t[3] else None)
    return out


def _reads_code(words):
    """python3 が標準入力（heredoc の本文）をコードとして読む形か（`python3`・`python3 -`・`python3 -u - 引数`）"""
    if not words or words[0] is None or not HD_PYTHON.fullmatch(words[0].rsplit('/', 1)[-1]):
        return False
    for w in words[1:]:
        if w == '-':
            return True
        if w is None or not HD_FLAGS.fullmatch(w):
            return False
    return True


def _heads(toks, s):
    """命令の頭の語（前の代入と向け先の先を除く。 heredoc の本文の中は見ない）の区切りの並び"""
    return [t for k, t in enumerate(toks) if t[0] == 'w' and t[5] and not ASSIGN.match(s[t[1]:t[2]])
            and not (k and toks[k - 1][0] == 'redir')]


def _write_targets(toks, s):
    """書き先の語の位置の並び（出力の向け先〔>・>>・>|・<>・&>・&>>、 fd の数か - でない >&・<& の先〕と、 tee の
    選択肢でない引数）。 向け先の後ろに語が無ければ -1（書き先を読めない）"""
    out, tee = [], False
    for k, t in enumerate(toks):
        if t[0] in ('sep', 'pipe'):
            tee = False
        elif t[0] == 'redir':
            op = t[3]
            nxt = toks[k + 1] if k + 1 < len(toks) else None
            if op in ('<', '<<<'):
                continue                           # 読むだけ
            if nxt is None or nxt[0] != 'w':
                out.append(-1)
            elif op in ('>&', '<&') and re.fullmatch(r'[0-9]+-?|-', s[nxt[1]:nxt[2]]):
                continue                           # fd の写し・閉じ
            else:
                out.append(k + 1)
        elif t[0] == 'w':
            w = s[t[1]:t[2]]
            if t[5]:
                tee = w == 'tee'
            elif tee and not (k and toks[k - 1][0] == 'redir') and not w.startswith('-'):
                out.append(k)
    return out


def _doc_target(toks, s, k):
    """書き先の語が、 文書の拡張子（DOC_TARGET）で終わる素の道か"""
    return k >= 0 and toks[k][3] and bool(DOC_TARGET.fullmatch(s[toks[k][1]:toks[k][2]]))


def _data_ok(s):
    """本文を data として読む命令（cat など）の heredoc の本文を外してよい文か（#420）。 文のすべての命令の頭が、
    引数・受けた物・ファイルを命令として流さない命令（DATA_LOOK。 素の名前だけ）で、 後で流れうる道（RUNS_LATER）と
    道を読みきれない語（GLOB と $）を語に書かず、 書き先（出力の向け先と tee の引数）がすべて文書の拡張子で終わる
    素の道（DOC_TARGET）のとき（書き先が無い〔画面に出すだけ〕のも外す）。 書いた本文を同じ文の中で流しうる形（bash・sh・./x・make・git・gh
    などが同じ文にある）は、 前と同じく本文の行を命令として調べる。 包み（bash -c など）の中身も、 元の文の頭で見る"""
    try:
        toks, bailed, cx = lex(s)
        if bailed or cx:
            return False
        if any(not t[3] or s[t[1]:t[2]] not in DATA_LOOK for t in _heads(toks, s)):
            return False
        raw = [s[t[1]:t[2]] for t in toks if t[0] == 'w']
        if any('$' in w for w in raw):             # $'…' の逃がしなど、 道を読みきれない語
            return False
        words = [re.sub(r'''['"\\]''', '', w) for w in raw]
        if any(RUNS_LATER.search(w) or GLOB.search(w) for w in words):
            return False
        return all(_doc_target(toks, s, k) for k in _write_targets(toks, s))
    except Exception:
        return False                               # 思わぬ失敗では外さない（前と同じ読み方）


def _sure(ts, s):
    """引用の中の ; | & と改行で割れる語がある命令（ts はその区切り）を、 下の区切りが割って読んでも判定が変わらないか
    （#420）。 頭（前の代入を除く）が QUIET の命令（下の判定は見ない）と、 割れた語より前に素の語だけで書いた
    `git [-C <道>]… <BRANCH_ONLY>`（下の判定は -C の道の今の Branch だけを見る）。 ほかの命令は、 割って読むと
    判定が変わりうるので、 前と同じく行の向け先を外さない"""
    ws = [t for t in ts if t[0] not in ('sep', 'pipe', 'body')]
    i = 0
    while i < len(ws) and ws[i][0] == 'w' and ws[i][3] and ASSIGN.match(s[ws[i][1]:ws[i][2]]):
        i += 1
    w = [s[t[1]:t[2]] if t[0] == 'w' and t[3] else None for t in ws[i:]]
    if w[:1] and w[0] in QUIET:
        return True
    if w[:1] != ['git']:
        return False
    j = 1
    while j + 1 < len(w) and w[j] == '-C' and w[j + 1] is not None:
        j += 2
    return j < len(w) and w[j] in BRANCH_ONLY


def _skippable_bodies(toks, s):
    """読み飛ばしてよい heredoc の本文の (本文の区切り, python3 のコードか) の並び（toks は止めずに終わりまで読んだ
    並び）。 python3 がコードとして読む本文と、 DATA_OK のときに PIPE_OK の命令が data として読み、 終わりの印で
    閉じた本文（#420）"""
    pipes, cur, cont = [], [[]], False
    for t in toks:
        if t[0] == 'body':
            continue
        if t[0] == 'pipe':
            cur.append([]); cont = True; continue
        if t[0] == 'sep':
            if cont and t[3] == '\n':              # 行末の | の後は、 本文の後ろの命令へつながる
                continue
            pipes.append(cur); cur, cont = [[]], False; continue
        cur[-1].append(t); cont = False
    if not cont:
        pipes.append(cur)                          # | で終わるときの最後の並びは、 後ろが読めていない
    ok = []
    for p in pipes:
        ws = [_words(st, s) for st in p]
        for k, st in enumerate(p):
            code = _reads_code(ws[k])
            if not code and not (DATA_OK and ws[k] and ws[k][0] in PIPE_OK):
                continue
            if any(not w or w[0] is None or w[0].rsplit('/', 1)[-1] not in PIPE_OK for w in ws[k + 1:]):
                continue
            for t in st:
                hd = t[3] if t[0] == 'heredoc' else None
                if hd and hd['body'] is not None and (hd['quoted'] or not any(x in hd['body'] for x in '$`')) \
                        and (code or hd['closed']):
                    ok.append((hd, code))
    return [(t, c) for t in toks if t[0] == 'body' for h, c in ok if t[3] is h]


def _opaque(t, s):
    """下の区切りが中身を読めない語（展開（$・{a,b}）・引数を外から受ける eval・xargs・python3 などの
    名前が指す物を替えうる alias・hash・enable・source・命令の頭の `.`・BASH_CMDS・BASH_ALIASES・PATH の
    書き換え）と、 引用しない heredoc の本文の展開"""
    if t[0] == 'w':
        w = re.sub(r'''['"\\$]''', '', s[t[1]:t[2]])
        return bool(t[4] or w.rsplit('/', 1)[-1] in ('eval', 'xargs', 'alias', 'hash', 'enable', 'source')
                    or (t[5] and w == '.') or RENAME.search(w))
    if t[0] == 'body':
        hd = t[3]
        return not hd['quoted'] and ('$' in hd['body'] or '`' in hd['body'])
    return False


def simple(s, depth=0):
    """文の全体を bash と同じに読めて、 単純な命令の並び（複合の命令・展開・_opaque の語が無い）か。
    外さない heredoc の本文（shell に流れうる。 下の区切りが命令として読む）も、 同じく単純な並びか"""
    try:
        toks, bailed, cx = lex(s)
        if bailed or cx or any(_opaque(t, s) for t in toks):
            return False
        skip = [u for u, _ in _skippable_bodies(toks, s)]
        return all(depth < 4 and simple(t[3]['body'], depth + 1) for t in toks
                   if t[0] == 'body' and not any(t is u for u in skip))
    except Exception:
        return False


def _cmd_head(orig, c):
    """前の読み方が判定に使う区切りか（飾りを剥がした頭が git・gh・cd）。 ただし、 区切りがそのまま頭の語と `(` で
    始まる物（Python の関数の呼び出し `git("-c", …)`。 shell では書けない形）は除く（#400 の 2）。 頭の前に
    飾り（代入・env など）がある区切りは除かない（飾りの中の字で、 本物の頭の区切りを除かない）"""
    head = (lead(c) or [''])[0]
    if head not in ('git', 'gh', 'cd'):
        return False
    return not re.match(r'\s*' + head + r'\s*\(', orig)


def _kept(body):
    """読み飛ばす Python の本文のうち、 命令として調べる所（本文の shell の文字列を os.system などで流す形を
    止める）。 前の読み方が判定に使う区切り（下の segments で割り、 lead で飾りを剥がした頭が git・gh・cd の
    物。 cd は後ろの git の対象の Repository を決める）を、 元の順でそのまま残す（前と同じ広さ。 _cmd_head
    が除く Python の関数の呼び出しの形だけは残さない）。 本文が
    shell の命令を流す関数（system・subprocess など）を書くときは、 Python の文字列の中身も同じく区切り、
    飾りを剥がした頭が git・gh の区切りを足す（前より広い。 足すのは git・gh だけで、 cd は足さない:
    足すと、 後ろの命令の対象の Repository が前と変わる）。 (本文の中の位置, 行) の並びを返す"""
    out = [(a, c.strip()) for a, c in segments(body) if _cmd_head(body[a:a + len(c)], c)]
    if SHELL_CALL.search(body):
        for m in STRLIT.finditer(body):
            g = 2 if m.group(1) else 4
            text = m.group(g)
            out += [(m.start(g) + a, c.strip()) for a, c in segments(text)
                    if _cmd_head(text[a:a + len(c)], c) and lead(c)[0] != 'cd']
    return [(a, c + '\n') for a, c in sorted(out)]


def clean(s):
    """bash が引数として渡さない向け先と、 読み飛ばしてよい heredoc の本文を外した文と、 外した後の位置から
    元の位置を引く表（(後の位置, 元の位置) の並び。 本文の行は、 本文の中の元の位置）"""
    keep = (s, [(0, 0)])
    try:
        if not simple(s):                          # 包みの中身（bash -c の文字列）も、 ここで見る
            return keep
        toks = lex(s)[0]
        # 下の区切りは、 引用の中の ; | & と改行でも割る。 その形の語がある命令も、 同じ理由で向け先を
        # 外さない。 その行に、 割って読むと判定が変わりうる命令（_sure でない命令）があるときは、 前と同じく
        # その行のすべての向け先を外さない。 割って読んでも判定が変わらない命令（_sure）だけの行では、 ほかの
        # 命令の向け先は外す（#420。 下の区切りは引用の外の区切りで必ず割るので、 割れた切れ端はその命令の中に
        # 収まる）。 命令は引用の外の区切り（; && || & | |& と改行）で、 行は引用の外の改行で数える
        lines, cmds, ln, cn, by_cmd = [], [], 0, 0, {}
        for t in toks:
            lines.append(ln)
            cmds.append(cn)
            by_cmd.setdefault(cn, []).append(t)
            if t[0] in ('sep', 'pipe'):
                cn += 1
                ln += t[3] == '\n'
        bad = {c for c, ts in by_cmd.items()       # 引用・逃がしの中にだけ書ける
               if any(t[0] == 'w' and any(ch in s[t[1]:t[2]] for ch in ';&|\n') for t in ts)}
        unsure = {c for c in bad if not _sure(by_cmd[c], s)}
        held = {lines[k] for k in range(len(toks)) if cmds[k] in unsure}
        cuts = []
        for k, t in enumerate(toks):
            if cmds[k] in bad or lines[k] in held:
                continue
            if t[0] == 'heredoc':                  # heredoc の印も引数ではない（本文は下で見る）
                cuts.append((t[1], t[2], ' '))
                continue
            if t[0] != 'redir' or k + 1 >= len(toks):
                continue
            nx = toks[k + 1]
            if nx[0] != 'w' or not nx[3] or not SAFE.fullmatch(s[nx[1]:nx[2]]):
                continue                           # 先が引用・逃がしを含む語は外さない（前と同じ）
            cuts.append((t[1], nx[2], ' '))
        cuts += [(t[1], t[2], _kept(t[3]['body']) if code else []) for t, code in _skippable_bodies(toks, s)]
        out, pmap, pos, n = [], [], 0, 0
        for a, b, rep in sorted(cuts, key=lambda x: x[:2]):
            if a < pos:
                continue
            pmap.append((n, pos))
            out.append(s[pos:a])
            n += a - pos
            for off, r in ([(0, rep)] if isinstance(rep, str) else rep):
                pmap.append((n, a + off))
                out.append(r)
                n += len(r)
            pos = b
        pmap.append((n, pos))
        return ''.join(out) + s[pos:], pmap
    except Exception:
        return keep                                # 思わぬ失敗では外さない（前と同じ読み方）

# bash -c '...' / sh -c "..." / eval '...' の中身を取り出す (入れ子も追う)
def unwrap(text, depth=0):
    if depth > 4:
        return [text]
    out = []
    m = re.search(r'\b(?:ba|z|da|k)?sh\s+-[a-z]*c\s+(.+)$|(?<![\w-])eval\s+(.+)$', text)
    if m:
        inner = m.group(1) or m.group(2)
        try:
            parts = shlex.split(inner)
            if parts:
                out.extend(unwrap(parts[0], depth + 1))
        except ValueError:
            out.append(inner)
        out.append(text[:m.start()])
        return out
    return [text]

SEP = re.compile(r'\s*(?:\|\||&&|[;|]|(?<!(?<!\\)[<>])&(?!>)|\n)\s*')   # 向け先の >&・<&・&> の & では区切らない
                                                    # （逃がした \> \< の後の & は区切る）
REDIR_TOK = re.compile(r'(?:[0-9]+|\{[A-Za-z_][A-Za-z0-9_]*\})?(?:<<<|<<-|<<|<>|<&|>&|>>|>\||<|>)|&>>?')


MAIN_SEP = re.compile(r'\s*(?:\|\||&&|[;|&]|\n)\s*')      # 前の読み方の区切り（& はどこでも割る）


def _shape(t):
    """t を bash と同じに読んだ（lex）、 命令の頭の語の位置の集まり・区切りの印の (位置, 印) の並び・途中で
    読めなくなったか（読めない形が来たら、 その前の語までを読む）"""
    toks, bailed, _ = lex(t)
    return ({x[1] for x in toks if x[0] == 'w' and x[5]},
            [(x[1], x[3]) for x in toks if x[0] in ('sep', 'pipe')], bailed)


def _alone(shape, o):
    """元の文の位置 o で始まる命令が、 今の shell で確かに流れるか（shape は _shape）。 命令の頭の語で始まり
    （注釈・heredoc の本文・引用の中の字は頭にならない）、 前の区切りが管でなく、 後ろの区切りが管・& でない
    とき。 管の中の命令と、 & で後ろに回した命令は、 bash の既定では別の shell で流れる（lastpipe では管の
    最後の段が今の shell で流れる）。 読めた所より後ろ（頭の語が無い）と、 後ろの区切りを読めていないときは、
    確かでない"""
    heads, seps, bailed = shape
    if o not in heads:
        return False
    i = bisect.bisect_left(seps, (o,))
    if i == len(seps) and bailed:
        return False
    before = seps[i - 1][1] if i else ''
    after = seps[i][1] if i < len(seps) else ''
    return before not in ('|', '|&') and after not in ('|', '|&', '&')


UNGROUP = re.compile(r'\$\{HOME\}|[(){}]')


def _ungroup(t):
    """括弧・波括弧を空白にする（長さは変えない）。 ${HOME} は割らずに残す（割ると `$`・`HOME` の 2 つの語に
    なり、 下の Core の照らしが家の道として読めない。 #471）"""
    return UNGROUP.sub(lambda m: m.group(0) if len(m.group(0)) > 1 else ' ', t)


def _main_cds(t):
    """前の読み方（main のガード: & でも割り、 向け先も外さない）が追う cd の (元の位置, 先) の並び"""
    u, out, pos = _ungroup(t), [], 0
    for m in list(MAIN_SEP.finditer(u)) + [None]:
        c = u[pos:m.start() if m else len(u)]
        if 'cd' in c:
            toks = _lead(c)
            if toks[:1] == ['cd'] and len(toks) > 1 and toks[1]:
                out.append((pos + len(c) - len(c.lstrip()), toks[1]))
        if m:
            pos = m.end()
    return out


def segments(t):
    """括弧・波括弧を外し、 区切りで分けた (頭の位置, 区切り) の並び（外しても長さは変わらない。 ${HOME} は残す）"""
    t = _ungroup(t)
    out, pos = [], 0
    for m in SEP.finditer(t):
        out.append((pos, t[pos:m.start()]))
        pos = m.end()
    out.append((pos, t[pos:]))
    return out


JOIN_MAX = 1 << 16                                 # つなぐために読む字の数の上限（文の全体で）


def _quote_state(s, i, j, st):
    """s[i:j] を引用の状態 st から読んだ後の状態（shlex（posix）と同じ読み方。 0: 外・1: '…' の中・
    2: "…" の中・3: \\ の後・4: "…" の中の \\ の後）。 0 で終われば引用が閉じている"""
    for ch in s[i:j]:
        if st == 0:
            st = 3 if ch == '\\' else 1 if ch == "'" else 2 if ch == '"' else 0
        elif st == 1:
            st = 0 if ch == "'" else 1
        elif st == 2:
            st = 0 if ch == '"' else 4 if ch == '\\' else 2
        elif st == 3:
            st = 0
        else:
            st = 2
    return st


AMP_REDIR = re.compile(r'&>>?[ \t]*[A-Za-z0-9_./~-]+(?=\s|$)')   # &>・&>> の向け先（先が単純な語）


def _drop_amp(c):
    """引用の外の `&>`・`&>>` の向け先を外した区切り（前の区切りは & で割ったので、 この向け先を git・gh の
    引数として読まなかった。 & で割らなくなった後も、 引数として読まない）。 引用の状態は前から 1 度だけたどる"""
    out, last, st, pos = [], 0, 0, 0
    for m in AMP_REDIR.finditer(c):
        st, pos = _quote_state(c, pos, m.start(), st), m.start()
        if st == 0:
            out += [c[last:m.start()], ' ']
            last = m.end()
    return ''.join(out) + c[last:]


def lead(c):
    """1 つの区切りの語（_lead）。 頭が git・gh なら、 引用の外の &>・&>> の向け先を引数から外す"""
    toks = _lead(c)
    if toks and toks[0] in ('git', 'gh') and '&>' in c:
        toks = _lead(_drop_amp(c))
    return toks


def _lead(c, cd_ok=False):
    """1 つの区切りの語。 先頭の飾りを剥がし、 頭の語は名前だけにする（空なら []）。 cd_ok は、 命令の
    名前の前の向け先を剥がした cd も返す"""
    c = c.strip()
    if not c:
        return []
    try:
        toks = shlex.split(c)
    except ValueError:
        toks = c.split()
    # 先頭の飾りを剥がす: VAR=val / env / command / builtin / \ / 絶対パス / sudo / nohup / time / xargs
    i, redir = 0, False
    while i < len(toks):
        t = toks[i]
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', t):
            i += 1; continue
        r = REDIR_TOK.match(t)
        if r:                                      # 命令の名前の前の向け先（先が離れていれば先も）
            i += 2 if r.end() == len(t) else 1
            redir = True
            continue
        base = t.lstrip('\\').rsplit('/', 1)[-1]
        if base in ('env', 'command', 'builtin', 'sudo', 'nohup', 'time', 'xargs',
                    'stdbuf', 'nice', 'setsid', 'exec'):
            i += 1
            # env の -i や -u NAME を飛ばす
            while i < len(toks) and toks[i].startswith('-'):
                if toks[i] in ('-u',) and i + 1 < len(toks):
                    i += 2
                else:
                    i += 1
            continue
        break
    toks = toks[i:]
    if toks:
        toks[0] = toks[0].lstrip('\\').rsplit('/', 1)[-1]
        if redir and toks[0] == 'cd' and not cd_ok:
            return []                              # 前と同じく cd と読まない（向け先を剥がしたときだけ）
    return toks


# ---- cd の先（git を調べる場所） ----
# 下の区切りは、 前と同じく cd をすべて追う（管の中・& で後ろに回した cd も追う）。 git の区切りは、 その
# 場所に加えて、 次の場所でも調べる（止める側に足すだけ。 区切りの後ろに cd と git の組を足す）:
#   - 前の読み方（& でも割り、 向け先も外さない）が、 その位置で追っていた cd の先（向け先を外した後と
#     前で、 cd の読み方が変わっても、 前が止めた形を通さない）
#   - 確かな cd（今の shell で流れる cd。 元の文を bash と同じに読み、 命令の頭の語で始まる cd）の先と、
#     その後ろの確かでない cd の先のどれでも。 確かでない cd: 管・& の中の cd（bash の既定では別の shell
#     で流れ、 lastpipe では管の最後の段が今の shell で流れる）・heredoc の本文の行（Python の本文も、
#     `cat`・`bash` などに渡す本文も）・注釈と引用の中・読めない形の所より後ろ・命令の名前の前の向け先の後ろの
#     cd（前と同じく追わないが、 bash は追う）。 cd の先のほかの読み方（引数の前の向け先を剥がした先と、
#     引用の中の区切りで割れた道を、 引用が閉じる所までつないだ先）も、 確かでない cd の先として足す
# 足す組が CD_MAX を超えたら、 止める（調べる数を抑え、 判断できない形として拒否する）
CD_MAX = 64


def _joined(u, segs, k):
    """区切り k の引用が閉じないとき、 同じ行で引用が閉じる所までをつないだ文（無ければ None）。 引用の
    状態は前から 1 度だけたどり、 読む字の数が文の全体で JOIN_MAX を超えたら、 つながない"""
    global budget
    a, c = segs[k]
    if len(c) > budget:
        return None
    budget -= len(c)
    st, pos = _quote_state(u, a, a + len(c), 0), a + len(c)
    for j in range(k + 1, len(segs)):
        if st == 0:
            break
        end = segs[j][0] + len(segs[j][1])
        if end - pos > budget or '\n' in u[pos:end]:
            break
        budget -= end - pos
        st, pos = _quote_state(u, pos, end, st), end
        if st == 0:
            return u[a:end]
    return None


def _dest(toks):
    """cd の語の並びから、 bash が移る先（向け先を剥がした最初の語。 無ければ ''）"""
    i = 1
    while i < len(toks):
        r = REDIR_TOK.match(toks[i])
        if not r:
            return toks[i]
        i += 2 if r.end() == len(toks[i]) else 1
    return ''


def _add(toks):
    if len(seen) > CD_MAX:
        return                                     # 上限を超えた（止める。 これより先は数えない）
    for d in sorted({mt, base, *unc} - {w0}):
        if (d, tuple(toks)) not in seen:
            seen.add((d, tuple(toks)))
            extra.extend((['cd', d], toks))


chunks, extra, seen = [], [], set()
mt = w0 = base = '.'                               # 前の読み方の場所・下の区切りの場所・確かな cd の先
unc = set()                                        # 確かな cd の後ろの、 確かでない cd の先
DATA_OK = _data_ok(raw)                            # 包みの中身も、 元の文の頭で決める（#420）
RAW_SIMPLE = simple(raw)
budget = JOIN_MAX
for t in unwrap(raw):
    # 向け先と読み飛ばしてよい heredoc の本文を外す（#400）。 包みの中身の取り出しは前と同じ文で行い、
    # 取り出した後の 1 つずつに効かせる（外した後の文で探すと、 探し当てる所がずれる）。 元の文の全体が
    # 単純な命令の並びのときだけ（包みが切り取った後ろの `eval $x` なども見る）
    mcds, mi, t0, shape = _main_cds(t), 0, t, None
    t, pmap = clean(t) if RAW_SIMPLE else (t, [(0, 0)])
    starts = [x[0] for x in pmap]
    segs, u = segments(t), _ungroup(t)
    for k, (a, c) in enumerate(segs):
        toks = lead(c)
        x = a + len(c) - len(c.lstrip())           # 区切りの頭の、 外す前の文の中の位置
        n0, o0 = pmap[bisect.bisect_right(starts, x) - 1]
        o = o0 + x - n0
        while mi < len(mcds) and mcds[mi][0] <= o:
            mt = mcds[mi][1]
            mi += 1
        cd = toks if toks[:1] == ['cd'] else _lead(c, True) if not toks and 'cd' in c else []
        if cd[:1] == ['cd'] and len(cd) > 1 and cd[1]:
            if shape is None:
                shape = _shape(t0)
            if toks and _alone(shape, o):
                base, unc = cd[1], set()
            else:
                unc.add(cd[1])
            if toks:
                w0 = cd[1]
            v = _joined(u, segs, k)
            unc |= {_dest(cd), _dest(_lead(v, True)) if v else ''} - {cd[1], ''}
        chunks.append(toks)
        if toks[:1] == ['git']:
            _add(toks)
        # 引用の中の区切りで割れた git・gh の区切り（引用が閉じない）は、 その後ろの引数を読めない。
        # 同じ行で引用が閉じる所までをつないだ物も調べる（足すだけ。 割った区切りも前と同じく見る）
        if (toks or [''])[0] in ('git', 'gh'):
            v = _joined(u, segs, k)
            if v:
                chunks.append(lead(v))
    while mi < len(mcds):
        mt = mcds[mi][1]
        mi += 1

if len(seen) > CD_MAX:
    extra = [['@@CD_MAX@@']]


# ---- 読めない形は止める（#472。 2026-12-15 の人の決定 2-A） ----
# 上の区切り（前のガードと同じ読み方）とは別に、 命令の文の全体を bash に近く読み、 次を決める:
#   - 読めない形か（包み〔shell の -c・eval・$'…'〕・括弧の中の命令・命令の置換・管・&・||・制御の語・
#     複数の行・条件の後の移動・読めない命令の頭のどれかがある）
#   - git の書き込み（下のガードが調べる子命令）か gh の書き込み（下のガードが止める類）が、 文のどこか
#     （置換の中・包みの中・shell に渡す heredoc の中も）にあるか
# 読めない形で書き込みがあれば、 下で場所を読み解かずに止める。 読める形（移動と `&&`・`;` の並び）だけは、
# 移った先を実際の dir で追い、 git・gh ごとの場所を下に渡す
GIT_WRITE = {'commit', 'merge', 'rebase', 'cherry-pick', 'revert', 'am', 'push', 'update-ref', 'send-pack', 'http-push'}
WRITE_OPS = {'>', '>>', '>|', '<>', '&>', '>&'}    # 書き先を取る向け先（`>&` は fd の数でない先のとき。 #594 の G-3）
GIT_GLOBAL_ARG = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--super-prefix', '--attr-source',
                  '--config-env'}
GIT_GLOBAL_NOARG = {'-p', '--paginate', '-P', '--no-pager', '--no-replace-objects', '--no-lazy-fetch',
                    '--no-optional-locks', '--no-advice', '--bare', '--literal-pathspecs', '--glob-pathspecs',
                    '--noglob-pathspecs', '--icase-pathspecs', '--exec-path', '--version', '-v', '--help', '-h',
                    '--html-path', '--man-path', '--info-path'}
SHELLS = {'sh', 'bash', 'zsh', 'dash', 'ksh', 'ash', 'mksh'}
PREFIXES = {'env', 'command', 'builtin', 'sudo', 'nohup', 'time', 'xargs', 'stdbuf', 'nice', 'setsid', 'exec',
            '!', 'timeout', 'flock', 'unbuffer', 'chronic', 'ionice'}
DATA_HEADS = {'echo', 'printf', 'grep', 'egrep', 'fgrep', 'rg', 'cat', 'head', 'tail', 'wc', 'sort', 'uniq',
              'cut', 'tr', 'ls', 'test', '[', 'true', 'false', ':', 'diff', 'cmp', 'jq', 'column', 'sleep',
              'mkdir', 'touch', 'date', 'pwd', 'basename', 'dirname', 'realpath', 'readlink', 'stat', 'file',
              'od', 'which', 'type', 'printenv', 'cd', 'pushd', 'popd', 'export', 'unset', 'local', 'read'}
CONTROL = {'if', 'then', 'else', 'elif', 'fi', 'while', 'until', 'do', 'done', 'for', 'case', 'esac', 'select',
           'function', '[[', ']]', '{', '}', 'coproc'}
MOVES = {'cd', 'pushd', 'popd'}
GIT_ENVS = {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY'}
GITGH = re.compile(r'(?<![\w.-])(?:git|gh)(?![\w.-])')
HOME = os.environ.get('HOME', '')
_BUILTINS = []


def _builtins():
    """git の組み込みの子命令の集まり（取れなければ None。 そのときは止める側へ倒す）"""
    if not _BUILTINS:
        try:
            r = subprocess.run(['git', '--list-cmds=builtins'], capture_output=True, text=True, timeout=10)
            b = set(r.stdout.split()) if r.returncode == 0 else set()
        except Exception:
            b = set()
        _BUILTINS.append(b or None)
    return _BUILTINS[0]


class Unreadable(Exception):
    """bash と同じに読めない（閉じない引用・括弧など）"""


def _close(s, i, close):
    """s[i] が開きの次の位置のとき、 対の閉じ（close は ')' か '}'）の位置（引用・逃がし・入れ子を見る）"""
    opener = '(' if close == ')' else '{'
    depth, st = 1, 0
    while i < len(s):
        c = s[i]
        if st == 1:
            if c == "'":
                st = 0
        elif st == 2:
            if c == '\\':
                i += 1
            elif c == '"':
                st = 0
        elif c == '\\':
            i += 1
        elif c == "'":
            st = 1
        elif c == '"':
            st = 2
        elif c == opener:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise Unreadable


class _Lex:
    """命令の文を bash に近く読む。 cmds: [(前の区切り, [(語, 読めるか)], 置換の中の文の並び)]・flags・
    heredocs: [(命令の番号, 本文, 終わりの印を引用したか)]。 語は引用を外し、 家の道（引用の外の頭の `~`・
    `~/`、 `$HOME`・`${HOME}`）を値に直す。 ほかの展開・置換を含む語は読めない語。 top: 命令の文の頂の段か
    （元の文をそのまま読む所。 置換・包み・eval などの中の文は、 bash と写しが同じとは限らない）"""

    def __init__(self, s, top=False):
        self.s, self.n, self.top = s, len(s), top
        self.cmds, self.flags, self.heredocs = [], set(), []
        self.words, self.subs, self.sep = [], [], ''
        self.cur, self.rd, self.started, self.skip_target = [], True, False, False
        self.pending = []
        self.rop, self.wtargets = '', {}           # 今の向け先の印と、 命令の番号ごとの書き先の語（#594 の G-3）
        self.run()

    def end_word(self):
        if self.started:
            if self.skip_target:
                self.skip_target = False
                if self.rop in WRITE_OPS:
                    self.wtargets.setdefault(len(self.cmds), []).append((''.join(self.cur), self.rd))
            else:
                self.words.append((''.join(self.cur), self.rd))
        self.cur, self.rd, self.started = [], True, False

    def end_cmd(self, nsep):
        self.end_word()
        if self.words or self.subs:
            self.cmds.append((self.sep, self.words, self.subs))
            self.sep = nsep
        elif nsep in ('\n', ';') and self.sep in ('', ';', '\n'):
            pass
        else:
            self.sep = nsep if nsep else self.sep
        self.words, self.subs = [], []

    def dollar(self, i, quoted):
        s, n = self.s, self.n
        if s[i] == '`':
            j = i + 1
            while j < n and s[j] != '`':
                j += 2 if s[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            self.subs.append(s[i + 1:j]); self.flags.add('subst'); self.rd = False
            return j + 1
        nx = s[i + 1:i + 2]
        if nx == '(':
            k = _close(s, i + 2, ')')
            if not s.startswith('$((', i):
                self.subs.append(s[i + 2:k])
            self.flags.add('subst'); self.rd = False
            return k + 1
        if nx == '{':
            k = _close(s, i + 2, '}')
            if s[i + 2:k] == 'HOME' and HOME:
                self.cur.append(HOME); return k + 1
            self.flags.add('subst'); self.rd = False
            return k + 1
        if nx == "'" and not quoted:
            j = i + 2
            while j < n and s[j] != "'":
                j += 2 if s[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            self.flags.add('ansi'); self.rd = False
            return j + 1
        if s.startswith('$HOME', i) and not re.match(r'[A-Za-z0-9_]', s[i + 5:i + 6]) and HOME:
            self.cur.append(HOME); return i + 5
        m = re.match(r'\$(?:[A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-])', s[i:])
        if m:
            self.rd = False; return i + m.end()
        self.cur.append('$'); return i + 1

    def msg_inline(self, i, q0):
        """許しの一覧の命令の、 文を値に取る旗の値を `"$(cat <<'EOF'` の heredoc で渡す形なら、 引用の閉じの後ろの
        位置（違えば None）。 次をすべて満たすときだけ: 引用の頭が `$(`・旗は一覧の物（`--message=` の形も）・終わりの印は
        全体を 1 つの引用で囲んだ英字と _ だけ・`<<` の行の後ろが空・本文のどの行も終わりの印で始まらない
        （<<- では頭のタブを外して見る）・終わりの印の行の次の行が置換の閉じと引用の閉じ（`)"`）・本文が - で始まらない"""
        s = self.s
        if not self.top or self.pending or i != q0 + 1:
            return None
        word = ''.join(self.cur)
        prev = self.words[-1] if self.words else ('', False)
        if not word and prev[1]:
            flag = prev[0]
        elif word.startswith('--') and word.endswith('='):
            flag = word[:-1]
        else:
            return None
        c = _msg_cmd(self.words)
        if c is None or flag not in c[0]:
            return None
        m = MSG_HEAD.match(s, i)
        if not m:
            return None
        d, strip, j, first = m.group('d'), m.group('strip'), m.end(), True
        while True:
            k = s.find('\n', j)
            if k < 0:
                return None
            line = s[j:k].lstrip('\t') if strip else s[j:k]
            j = k + 1
            if line == d:
                break
            if line.startswith(d) or (first and line.startswith('-')):
                return None
            first = False
        e = MSG_CLOSE.match(s, j)
        return e.end() if e else None

    def msg_heredoc(self, p, body):
        """待っていた heredoc p（本文 body）が、 許しの一覧の命令の、 標準入力から文を読む旗（`git commit -F -` など）
        の物か。 終わりの印は全体を 1 つの引用で囲んだ英字と _ だけで、 本文のどの行も終わりの印で始まらないときだけ"""
        idx, delim, quoted, strip, whole = p
        if not self.top or not whole or idx >= len(self.cmds):
            return False
        c = _msg_cmd(self.cmds[idx][1])
        if c is None:
            return False
        for line in body.split('\n'):
            if (line.lstrip('\t') if strip else line).startswith(delim):
                return False
        vals = [v for v, r in self.cmds[idx][1]]
        have = set(zip(vals, vals[1:])) | {(v,) for v in vals}
        return any(f in have for f in c[1])

    def heredoc_bodies(self, i):
        """改行の位置 i の次から、 待っている heredoc の本文を読む。 次の位置を返す"""
        s = self.s
        for idx, delim, quoted, strip, whole in self.pending:
            body = []
            while True:
                if i >= self.n:
                    raise Unreadable
                j = s.find('\n', i)
                line = s[i:] if j < 0 else s[i:j]
                i = self.n if j < 0 else j + 1
                if (line.lstrip('\t') if strip else line) == delim:
                    break
                body.append(line)
            self.heredocs.append((idx, '\n'.join(body), quoted))
        self.pending = []
        return i

    def run(self):
        s, n = self.s, self.n
        i = 0
        while i < n:
            c = s[i]
            if not self.started and c == '#':
                j = s.find('\n', i)
                i = n if j < 0 else j
                continue
            if c in ' \t':
                self.end_word(); i += 1; continue
            if c == '\\' and i + 1 < n and s[i + 1] == '\n':
                self.flags.add('lines'); i += 2; continue
            if c == '\n':
                self.end_cmd('\n'); i += 1
                pend, msg = self.pending, False
                if pend:
                    i = self.heredoc_bodies(i)
                    msg = all(self.msg_heredoc(p, b[1]) for p, b in zip(pend, self.heredocs[-len(pend):]))
                if not (msg and not s[i:].strip()):
                    self.flags.add('lines')
                continue
            if c == ';':
                self.end_cmd(';'); i += 1
                while i < n and s[i] in ';&':      # ;; ;& ;;&（case の区切り。 case は頭の語で見る）
                    i += 1
                continue
            if c == '&':
                if s.startswith('&&', i):
                    self.end_cmd('&&'); i += 2; continue
                if s.startswith('&>', i):
                    self.end_word(); i += 3 if s.startswith('&>>', i) else 2
                    self.skip_target, self.rop = True, '&>'; continue
                self.flags.add('bg'); self.end_cmd('&'); i += 1; continue
            if c == '|':
                if s.startswith('||', i):
                    self.flags.add('or'); self.end_cmd('||'); i += 2; continue
                self.flags.add('pipe'); self.end_cmd('|'); i += 2 if s.startswith('|&', i) else 1; continue
            if c in '()':
                self.flags.add('group'); self.end_cmd(c); i += 1; continue
            if c in '<>' or (c.isdigit() and not self.started and re.match(r'[0-9]+[<>]', s[i:])):
                self.end_word()
                m = re.match(r'[0-9]*(<<<|<<-|<<|<>|<&|>&|>>|>\||<|>)', s[i:])
                op = m.group(1)
                i += m.end()
                if op in ('<&', '>&'):
                    f = re.match(r'[0-9]+-?|-', s[i:])
                    if f:
                        i += f.end()
                        continue
                if op in ('<<', '<<-'):
                    while i < n and s[i] in ' \t':
                        i += 1
                    # 終わりの印は、 全体を 1 つの引用で囲んだ英字と _・頭を逃がした英字と _（`\EOF`）・引用の無い英字と _
                    # だけを読む。 ほかの形は bash と読み方を合わせきれないので、 読めない文とする（止める側）
                    d = HD_DELIM.match(s, i)
                    if not d or (d.end() < n and s[d.end()] not in ' \t\n;&|<>()'):
                        raise Unreadable
                    quoted = d.group('u') is None
                    self.pending.append((len(self.cmds), d.group('q') or d.group('dq') or d.group('b') or d.group('u'),
                                         quoted, op == '<<-', bool(d.group('q') or d.group('dq'))))
                    i = d.end()
                    continue
                if s.startswith('(', i):
                    self.flags.add('group')
                self.skip_target, self.rop = True, op
                continue
            self.started = True
            if c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise Unreadable
                self.cur.append(s[i + 1:j]); i = j + 1; continue
            if c == '"':
                q0 = i
                i += 1
                while True:
                    if i >= n:
                        raise Unreadable
                    d = s[i]
                    if d == '"':
                        i += 1; break
                    if d == '\\' and i + 1 < n:
                        self.cur.append(s[i + 1]); i += 2; continue
                    if d == '$':
                        e = self.msg_inline(i, q0)
                        if e is not None:          # 許しの一覧の形（本文は data。 引用の閉じまで読んだ）
                            self.cur.append('MSG'); i = e; break
                    if d in '`$':
                        i = self.dollar(i, True); continue
                    self.cur.append(d); i += 1
                continue
            if c == '\\':
                if i + 1 < n:
                    self.cur.append(s[i + 1])
                i += 2; continue
            if c in '`$':
                i = self.dollar(i, False); continue
            if c == '~' and not self.cur and self.rd:
                if i + 1 == n or s[i + 1] in '/ \t;&|<>()\n':
                    if HOME:
                        self.cur.append(HOME); i += 1; continue
                self.rd = False                    # ~<名前> の形・家の分からない ~ は読まない
            if c == '{' and re.match(r'\{[^}\s]*(?:,|\.\.)[^}\s]*\}', s[i:]):
                self.rd = False                    # {a,b}・{1..3} の展開
            self.cur.append(c); i += 1
        if self.pending:
            raise Unreadable
        self.end_cmd('')


# commit・gh の文を heredoc で渡すふだんの形の許しの一覧（命令: (文を値に取る旗, 標準入力から文を読む旗の形)）。
# ここに無い命令と旗の heredoc は data にしない（読めない形の照らしに回す）
MSG_STDIN_GH = (('-F', '-'), ('--body-file', '-'), ('--body-file=-',))
MSG_ALLOW = {
    ('git', 'commit'): ({'-m', '--message'}, (('-F', '-'), ('--file', '-'), ('--file=-',), ('-F-',))),
    ('gh', 'pr', 'create'): ({'-t', '--title', '-b', '--body'}, MSG_STDIN_GH),
    ('gh', 'pr', 'edit'): ({'-t', '--title', '-b', '--body'}, MSG_STDIN_GH),
    ('gh', 'issue', 'create'): ({'-t', '--title', '-b', '--body'}, MSG_STDIN_GH),
    ('gh', 'pr', 'comment'): ({'-b', '--body'}, MSG_STDIN_GH),
    ('gh', 'issue', 'comment'): ({'-b', '--body'}, MSG_STDIN_GH),
}
HD_DELIM = re.compile(r'''(?:'(?P<q>[A-Za-z_]+)'|"(?P<dq>[A-Za-z_]+)"|\\(?P<b>[A-Za-z_]+)|(?P<u>[A-Za-z_]+))''')   # 読む終わりの印
MSG_HEAD = re.compile(r'''\$\(cat[ \t]+<<(?P<strip>-?)[ \t]*(?P<q>['"])(?P<d>[A-Za-z_]+)(?P=q)[ \t]*\n''')
MSG_CLOSE = re.compile(r'[ \t]*\)"')
GH_TOP = {'agent-task', 'alias', 'api', 'attestation', 'auth', 'browse', 'cache', 'codespace', 'completion',
          'config', 'copilot', 'discussion', 'extension', 'gist', 'gpg-key', 'help', 'issue', 'label', 'licenses',
          'org', 'pr', 'preview', 'project', 'release', 'repo', 'ruleset', 'run', 'search', 'secret', 'skill',
          'ssh-key', 'status', 'variable', 'version', 'workflow'}   # gh の組み込みの命令（ほかは別名か拡張）


def _msg_cmd(words):
    """命令の語の並びが許しの一覧の命令なら、 その (文を値に取る旗, 標準入力から文を読む旗の形)。 違えば None。
    頭の飾り（代入・前に付ける命令）が無く、 語がすべて読めるときだけ"""
    ws = _strip_head(words)[0]
    if len(ws) != len(words) or not ws or any(not r for v, r in ws):
        return None
    vals = [v for v, r in ws]
    if vals[0] == 'git':
        return MSG_ALLOW.get(('git', _git_split(vals[1:])[0]))
    return MSG_ALLOW.get(tuple(vals[:3]))


def _git_split(vals):
    """git の後ろの語（読めた値）の並びの (子命令, その後ろ)。 子命令が無ければ ('', [])"""
    i = 0
    while i < len(vals):
        v = vals[i]
        if v in GIT_GLOBAL_ARG:
            i += 2; continue
        if v.startswith('-'):
            i += 1; continue
        return v, vals[i + 1:]
    return '', []


def _body_subs(body):
    """引用しない終わりの印の heredoc の本文で、 bash が流す置換の中の文（`$(…)`・逆引用符）"""
    out, i, n = [], 0, len(body)
    while i < n:
        c = body[i]
        if c == '\\':
            i += 2; continue
        if c == '`':
            j = i + 1
            while j < n and body[j] != '`':
                j += 2 if body[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            out.append(body[i + 1:j]); i = j + 1; continue
        if body.startswith('$(', i):
            k = _close(body, i + 2, ')')
            if not body.startswith('$((', i):
                out.append(body[i + 2:k])
            i = k + 1; continue
        i += 1
    return out


def _strip_head(words):
    """命令の頭の飾り（代入・前に付ける命令とその旗）を外した語と、 外した代入の名前"""
    i, envs = 0, []
    while i < len(words):
        v, r = words[i]
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', v, re.S):
            envs.append(v.split('=', 1)[0]); i += 1; continue
        b = v.rsplit('/', 1)[-1] if r else v
        if r and b in PREFIXES:
            i += 1
            while i < len(words) and words[i][1] and words[i][0].startswith('-'):
                i += 2 if b == 'env' and words[i][0] == '-u' else 1
            if b == 'timeout' and i < len(words) and re.fullmatch(r'[0-9.]+[smhd]?', words[i][0]):
                i += 1
            if b == 'flock' and i < len(words):
                i += 1
            continue
        break
    return words[i:], envs


def _git_sub_write(sub, rest, aliases, depth=0):
    if depth > 8:
        return True
    if sub in GIT_WRITE:
        return True
    if sub == 'branch':
        for v, r in rest:
            if not r:
                return True
            if v in ('-d', '-D', '--delete', '-m', '-M', '--move', '-c', '-C', '--copy', '-f', '--force') \
                    or v.startswith(('--del', '--mov', '--cop', '--forc')) \
                    or (v.startswith('-') and not v.startswith('--') and re.search(r'[dDmMcCf]', v)):
                return True
        return False
    if sub == 'tag':
        listing, skip, named = False, False, False
        for v, r in rest:
            if skip:
                skip = False; continue
            if not r:
                return True
            if v in ('-l', '--list', '-v', '--verify') or re.fullmatch(r'-n[0-9]*', v) \
                    or v.startswith(('--contains=', '--no-contains=', '--points-at=', '--merged=', '--no-merged=')):
                listing = True
            elif v in ('--contains', '--no-contains', '--points-at', '--merged', '--no-merged'):
                listing, skip = True, True
            elif v in ('--sort', '--format'):
                skip = True
            elif v.startswith(('--sort=', '--format=', '--column', '--no-column', '--color', '--no-color')) \
                    or v in ('-i', '--ignore-case', '--omit-empty', '--'):
                pass
            elif v.startswith('-'):
                return True
            else:
                named = True
        return named and not listing
    b = _builtins()
    if b is not None and sub in b:
        return False
    a = aliases.get(sub.lower())
    if a is not None:
        if a.startswith('!'):
            return True
        try:
            w = shlex.split(a)
        except ValueError:
            return True
        if not w or w[0].startswith('-'):
            return True
        return _git_sub_write(w[0], [(x, True) for x in w[1:]] + rest, aliases, depth + 1)
    return True                                   # 設定の別名か外の子命令かもしれない（場所を読まないので解けない）


def _git_write(args):
    """git の後ろの語の並びが、 下のガードが調べる書き込みか（読めない語があれば書き込みと見る）"""
    aliases, i = {}, 0
    while i < len(args):
        v, r = args[i]
        if not r:
            return True
        if v in GIT_GLOBAL_ARG:
            if i + 1 >= len(args) or not args[i + 1][1]:
                return True
            kv = args[i + 1][0]
            if v == '-c' and kv.lower().startswith('alias.') and '=' in kv:
                k, val = kv.split('=', 1)
                aliases[k[6:].lower()] = val
            if v == '--config-env' and kv.lower().startswith('alias.'):
                return True
            i += 2; continue
        if v.startswith(('--git-dir=', '--work-tree=', '--namespace=', '--super-prefix=', '--attr-source=',
                         '--exec-path=')):
            i += 1; continue
        if v.startswith('--config-env='):
            if v[13:].lower().startswith('alias.'):
                return True
            i += 1; continue
        if v in GIT_GLOBAL_NOARG:
            i += 1; continue
        if v.startswith('-'):
            return True
        return _git_sub_write(v, args[i + 1:], aliases)
    return False


GH_BOOL = {'-h', '--help', '--version'}          # gh の値を取らない頭の旗（ほかの旗は、 cobra と同じく値を取ると見る）


def _gh_cmds(vals):
    """gh の後ろの語の並びから、 命令の語（と、 その位置）の並び。 cobra と同じく、 子命令の前と間の旗を値ごと
    飛ばす（`=` の無い長い旗と 2 字の短い旗は、 GH_BOOL でなければ次の語を値と見る）。 `--` の後は命令の語でない
    （#594 の G-1。 `gh -R o/r release create` は release の create）"""
    out, i = [], 0
    while i < len(vals):
        v = vals[i]
        if v == '--':
            break
        if v.startswith('-'):
            if '=' not in v and v not in GH_BOOL and (v.startswith('--') or len(v) == 2):
                i += 1
        else:
            out.append((v, i))
        i += 1
    return out


def _gh_merge_unpinned(vals):
    """gh pr merge の語（vals）が、 head を固定しない merge か（`--match-head-commit` の値が無い。 自動の merge を
    外すだけの `--disable-auto` は merge しないので除く。 #594 の G-5）"""
    if '--disable-auto' in vals:
        return False
    for k, v in enumerate(vals):
        if v == '--match-head-commit' and k + 1 < len(vals) and vals[k + 1]:
            return False
        if v.startswith('--match-head-commit=') and len(v) > len('--match-head-commit='):
            return False
    return True


def _gh_write(args):
    """gh の後ろの語の並びが、 下のガードが止める書き込みの類か（読めない引数は、 その類なら書き込みと見る）"""
    if not args:
        return False
    allv = [v for v, r in args]
    cmds = _gh_cmds(allv)
    if not cmds:
        return any(not r for v, r in args)        # 旗だけ（読めない語があれば止める側）
    sub, si = cmds[0]
    if not args[si][1]:
        return True
    rest = args[si + 1:]
    vals = [v for v, r in rest]
    unread = any(not r for v, r in args)
    s2 = cmds[1][0] if len(cmds) > 1 else ''
    if sub == 'alias':                            # 別名を作る（gh の命令の名前が指す物を替える。 #594）
        return unread or s2 in ('set', 'import')
    if sub == 'api':
        if unread:
            return True
        for v in vals:
            if v.startswith(('-X', '--method', '-f', '-F', '--field', '--raw-field', '--input')):
                return True
            if v.startswith('-') and not v.startswith('--') and re.search(r'[XfF]', re.sub(r'[^A-Za-z].*', '', v[1:])):
                return True
        return 'graphql' in vals and any('mutation' in v for v in vals)
    if sub == 'repo':
        if unread:
            return True
        if s2 in ('edit', 'delete', 'archive', 'rename', 'set-default', 'create', 'new', 'fork', 'unarchive'):
            return True
        if s2 in ('deploy-key', 'autolink'):
            return (cmds[2][0] if len(cmds) > 2 else '') not in ('list', 'ls', 'view', '')
        if s2 == 'sync':
            skip = False
            for v in allv[cmds[1][1] + 1:]:
                if skip:
                    skip = False; continue
                if v in ('-b', '--branch', '-s', '--source'):
                    skip = True
                elif v in ('-R', '--repo'):
                    skip = True
                elif not v.startswith('-'):
                    return True
        return False
    if sub in ('secret', 'variable', 'ruleset'):
        return True
    if sub == 'release':
        if len(cmds) > 1 and not args[cmds[1][1]][1]:
            return True
        if len(cmds) < 2 and unread:
            return True
        return s2 in ('create', 'new', 'delete', 'delete-asset', 'edit', 'upload')
    if sub == 'workflow':
        return unread or s2 in ('run', 'enable', 'disable')
    if sub == 'pr':
        if any(v == '--admin' or v.startswith('--admin=') for v in allv):
            return True
        return (unread and 'merge' in allv) or (s2 == 'merge' and _gh_merge_unpinned(allv))
    return False


def _analyze(text, depth=0):
    """(読めない形か, 書き込みがあるか, 命令の並び)。 置換・包み・shell に渡す heredoc の中も読む"""
    if depth > 6:
        return True, True, []
    try:
        lx = _Lex(text, top=(depth == 0))
    except Unreadable:
        return True, True, []                     # 読めない文は、 書き込みがあると見る（止める側）
    cmds, flags = lx.cmds, lx.flags
    cx = bool(flags & {'lines', 'bg', 'pipe', 'or', 'group', 'subst', 'ansi'})
    wr = False
    for k, (sep, words, subs) in enumerate(cmds):
        for sub_text in subs:
            wr = _analyze(sub_text, depth + 1)[1] or wr
        ws, envs = _strip_head(words)
        if not ws:
            continue
        head, hr = ws[0]
        if not hr:
            cx, wr = True, True                   # 読めない命令の頭（中身が git かもしれない）
            continue
        h = head.rsplit('/', 1)[-1]
        args = ws[1:]
        if h in CONTROL:
            cx = True
        if h in MOVES:
            continue
        if h == 'git':
            wr = _git_write(args) or wr
        elif h == 'gh':
            wr = _gh_write(args) or wr
        elif h in SHELLS:
            code, j = None, 0
            while j < len(args):
                v, r = args[j]
                if not r:
                    code = (v, False); break
                if v.startswith(('-', '+')) and not v.startswith('--'):
                    if 'c' in v[1:]:
                        code = args[j + 1] if j + 1 < len(args) else ('', False)
                        break
                    j += 2 if v[-1] in 'oO' else 1; continue
                if v.startswith('--'):
                    j += 2 if v in ('--rcfile', '--init-file') else 1; continue
                break
            if code is not None:
                cx = True
                if not code[1]:
                    wr = True
                else:
                    wr = _analyze(code[0], depth + 1)[1] or wr
            elif j >= len(args) and sep == '|':
                cx, wr = True, True               # 管から shell に渡す文（読めない）
        elif h == 'eval':
            cx = True
            if any(not r for v, r in args):
                wr = True
            else:
                wr = _analyze(' '.join(v for v, r in args), depth + 1)[1] or wr
        elif h not in DATA_HEADS:
            for j, (v, r) in enumerate(args):     # find -exec・parallel などに渡した git・gh
                if r and v in ('git', 'gh'):
                    cx = True                     # 命令が中で流す git・gh（包みと同じに扱う）
                    rest = args[j + 1:]
                    wr = (_git_write(rest) if v == 'git' else _gh_write(rest)) or wr
    for idx, body, quoted in lx.heredocs:          # shell に渡す本文は命令の文として読む
        if idx < len(cmds):
            ws = _strip_head(cmds[idx][1])[0]
            h = ws[0][0].rsplit('/', 1)[-1] if ws and ws[0][1] else ''
            if h in SHELLS or h == 'eval' or not ws:
                wr = _analyze(body, depth + 1)[1] or wr
            elif not quoted:                       # 展開される本文の置換は、 本文を渡す前に流れる
                try:
                    for t in _body_subs(body):
                        wr = _analyze(t, depth + 1)[1] or wr
                except Unreadable:
                    wr = True
    return cx, wr, cmds


def _may_switch(h, args):
    """今の Branch を切り替えうる命令か（git の checkout・switch など・組み込みでない子命令〔別名かもしれない〕、
    gh pr checkout・gh の別名と拡張）"""
    if any(not r for v, r in args):
        return True
    vals = [v for v, r in args]
    if h == 'gh':
        k = 0
        while k < len(vals) and (vals[k] in ('-R', '--repo') or vals[k].startswith('--repo=')):
            k += 1 if '=' in vals[k] else 2
        if k >= len(vals):
            return False
        if vals[k].startswith('-'):
            return True                           # 頭の旗の後ろの命令は読まない
        if vals[k] not in GH_TOP:
            return True
        if vals[k] == 'pr':                       # merge は Branch を消すときに既定の Branch へ切り替える
            return any(v in ('checkout', 'co', 'merge') for v in vals[k + 1:])
        return vals[k] == 'issue' and 'develop' in vals[k + 1:]
    sub, rest = _git_split(vals)
    if not sub:
        return False
    pos = [v for v in rest if not v.startswith('-')]
    if sub in ('checkout', 'switch', 'bisect', 'submodule'):
        return True
    if sub == 'rebase':                           # <upstream> <branch> の形・--root・途中の rebase を終える形
        return len(pos) > 1 or any(v in ('--root', '--abort', '--quit', '--continue', '--skip') for v in rest)
    if sub == 'symbolic-ref':
        return len(pos) > 1
    if sub == 'stash':
        return pos[:1] == ['branch']
    b = _builtins()
    return b is None or sub not in b


def _move(h, args, cwd, old, stack):
    """移動の後の (場所, 移れたか)。 場所が読めないときは None"""
    if h == 'popd':
        if stack and not args:
            return stack.pop(), True
        return None, True
    a = [x for x in args if not (x[1] and x[0] in ('-L', '-P', '-e', '-@', '--'))]
    if h == 'pushd' and (not a or (a[0][1] and a[0][0][:1] in '+-')):
        return None, True
    if not a:
        return (HOME or None), True
    t, tr = a[0]
    if not tr:
        return None, True
    if t == '-' and h == 'cd':
        return old, True
    if cwd is None and not t.startswith('/'):
        return None, True
    p = os.path.normpath(os.path.join(cwd or '/', t))
    if not os.path.isdir(p):
        return cwd, False                         # 移れない（この先の && の並びは走らない）
    if h == 'pushd':
        stack.append(cwd)
    return p, True


def _place_lines(cmds):
    """読める形の命令の並びで、 git・gh ごとに場所（絶対の道か、 読めないとき None）と語を出す"""
    out = []
    cwd, old, stack = os.getcwd(), None, []
    dead, nonmove, cond_moved, uncertain = False, False, False, False
    switched = False                              # 前の命令が今の Branch を切り替えうる
    for sep, words, subs in cmds:
        if sep in ('', ';'):
            if cond_moved:
                uncertain = True
            dead, nonmove, cond_moved = False, False, False
        ws, envs = _strip_head(words)
        h = ws[0][0].rsplit('/', 1)[-1] if ws else ''
        if dead:
            if h in ('git', 'gh') and _may_switch(h, ws[1:]):
                switched = True                   # 走らないと読んだ並びの中の切り替えも数える（止める側）
            continue
        if not ws:
            nonmove = True
            continue
        args = ws[1:]
        if h in MOVES:
            if nonmove:
                cond_moved = True
            new, ok = _move(h, args, cwd, old, stack)
            if not ok:
                dead = True
                continue
            if new is not None and uncertain and args and args[-1][1] and args[-1][0].startswith('/'):
                uncertain = False                 # 絶対の道へ確かに移った
            old, cwd = cwd, new
            continue
        nonmove = True
        if h not in ('git', 'gh'):
            continue
        target = None if (cwd is None or uncertain) else cwd
        toks, k = [h], 0
        if h == 'git' and any(e in GIT_ENVS for e in envs):
            toks.append('--git-dir=@env')
        while h == 'git' and k < len(args):
            v, r = args[k]
            if r and v == '-C' and k + 1 < len(args):
                t, tr = args[k + 1]
                target = None if (not tr or target is None) else os.path.normpath(os.path.join(target, t))
                k += 2; continue
            if r and v in GIT_GLOBAL_ARG and k + 1 < len(args):
                toks += [v, args[k + 1][0] if args[k + 1][1] else '$']; k += 2; continue
            if r and v.startswith('-'):
                toks.append(v); k += 1; continue
            break
        toks += [v if r else '$' + v for v, r in args[k:]]
        out.append(['@@AT@@', target if target is not None else '@@UNREADABLE@@', '1' if switched else '0'])
        out.append(toks)
        if _may_switch(h, args):
            switched = True
    return out


# ---- 効いているガードと設定・読み込み元の clone・外から渡す git の設定・門の印の行（#594） ----
# 命令の文の全体（置換・包み・shell に渡す heredoc の中も）を読み、 次を止める理由を決める（下の bash が拒否する）:
#   - G-3: 効いているガードと設定への shell の書き込み（向け先・tee・sed -i・cp・mv・ln・install・rsync・rm・chmod・
#     dd・python などのコードの書き込み・読むだけの命令でない命令が指す道）。 「効いている」物は、 Claude Code が読むか、
#     個人の設定のフックが流す物:
#       - 家の .claude/（settings.json・settings.local.json・hooks/）
#       - 読み込み元の clone（家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定のフックが指す
#         ガードの clone）の .claude/settings.json・settings.local.json・hooks/（Branch によらない）
#       - いまのセッションの project（CLAUDE_PROJECT_DIR）の同じ物
#       - 作業 Branch（feature/・fix/・experiment/）でない checkout（main・枝の外など）と、 Git の外の dir の同じ物
#         （そこで起動したセッションが読む）
#     効いていない（Pull Request のために shell で直してよい）のは、 作業 Branch の checkout の中の写しで、 上の家・
#     読み込み元の clone・いまのセッションの project でない物だけ。 Claude の Edit・Write は、 前と同じく、 どの
#     .claude/hooks/・settings*.json も止める（上の「ファイル編集の保護」）
#   - G-2 の一部: 読み込み元の clone の作業ツリーの中（.git も。 共通ルールの CLAUDE.md などの決まりの文書を含む）への
#     shell の書き込み（2026-12-23 の利用者の選択 10-a。 Edit・Write は上の「ファイル編集の保護」で止める）。 中で何を
#     書くか読めない道具とスクリプトの引数の道と、 道具が書く __pycache__ は見分けない
#   - G-3 の一部: 個人の設定のフックを入れる・外す道具（install-user-hooks.py）を、 見るだけの形でなく流す
#   - G-4: 外から渡す git の設定（GIT_CONFIG_*・HOME・XDG_CONFIG_HOME の代入と export、 -c include.*・includeIf.*・
#     branch.<名前>.merge・remote・pushRemote・remote.pushDefault、 --config-env）があるときの git の書き込み
#   - G-5: `Human Verification:`・`Human Adjudication:` で始まる行（頭の空白・引用の > ・箇条の印・太字の印は飛ばす）を、
#     gh の pr・issue の comment・create・edit、 pr review・merge の本文と題と、 git commit の文に書く形（値・読める
#     本文のファイル・同じ文の heredoc の本文）
# 道が読めない（$ のある道・移った先を読めない後の相対の道）ときは、 当てない（誤って止めない側。 決まりの文に任せる）
CPD = os.environ.get('CLAUDE_PROJECT_DIR', '')
CFG_NAMES = re.compile(r'GIT_CONFIG(?:_COUNT|_KEY_\w*|_VALUE_\w*|_PARAMETERS|_GLOBAL|_SYSTEM)?|HOME|XDG_CONFIG_HOME')
EXPORTS = {'export', 'declare', 'typeset', 'readonly', 'local'}
HV = re.compile(r'^[ \t]*(?:>[ \t]*)*(?:[-*+][ \t]+)?(?:\*\*|__)?human[ \t]+(?:verification|adjudication)[ \t]*'
                r'(?:\*\*|__)?[ \t]*[:：]', re.I | re.M)
HV_GH = {('pr', 'comment'), ('issue', 'comment'), ('pr', 'create'), ('pr', 'edit'), ('issue', 'create'),
         ('issue', 'edit'), ('pr', 'review'), ('pr', 'merge')}
# 道を読むだけの命令（指す道を書き換えない。 書き込みの旗がある sed・awk・sort・uniq・find などは下で別に見る）
READ_HEADS = {'cat', 'bat', 'batcat', 'less', 'more', 'head', 'tail', 'grep', 'egrep', 'fgrep', 'rg', 'ag', 'ack',
              'wc', 'ls', 'tree', 'stat', 'file', 'sha1sum', 'sha224sum', 'sha256sum', 'sha384sum', 'sha512sum',
              'md5sum', 'b2sum', 'cksum', 'sum', 'shasum', 'cmp', 'diff', 'diff3', 'sdiff', 'colordiff', 'delta', 'od',
              'xxd', 'hexdump', 'strings', 'jq', 'nl', 'tac', 'rev', 'cut', 'tr', 'column', 'paste', 'join', 'comm',
              'realpath', 'readlink', 'basename', 'dirname', 'pwd', 'test', '[', '[[', 'echo', 'printf', 'true',
              'false', ':', 'which', 'type', 'whereis', 'shellcheck', 'du', 'df', 'lsattr', 'getfacl', 'namei',
              'sleep', 'date', 'printenv', 'id', 'whoami', 'unset', 'read', 'set', 'source', '.', 'mkdir', 'code',
              'sed', 'awk', 'gawk', 'mawk', 'sort', 'uniq', 'find', 'tar', 'bsdtar', 'gtar', 'unzip', 'yq', 'curl',
              'wget', 'dd', 'zip'} | EXPORTS
CODE_WRITE = re.compile(r'''open\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*,\s*(?:mode\s*=\s*)?[rbtRBT]?['"][rbt]*[wax+]'''
                      r'''|\.open\s*\(\s*(?:mode\s*=\s*)?['"][rbt]*[wax+]'''
                      r'''|\bos\.(?:remove|unlink|rename|renames|replace|symlink|link|chmod|lchmod|truncate|rmdir|removedirs)\s*\('''
                      r'''|\bshutil\.(?:copy\w*|move|rmtree|chown)\s*\('''
                      r'''|\.(?:write_text|write_bytes|unlink|rename|symlink_to|hardlink_to|touch|chmod|rmdir)\s*\('''
                      r'''|\bjson\.dump\s*\(''')
OTHER_WRITE = re.compile(r'>|\b(?:write\w*|unlink\w*|rename\w*|symlink\w*|chmod\w*|copy\w*|move|rmtree|truncate|rm|rmSync|'
                         r'appendFile\w*|FileUtils)\b')
PATH_LIT = re.compile(r'(?:~|\$\{?HOME\}?)?[A-Za-z0-9_./~-]*\.(?:claude|git)(?![A-Za-z0-9_-])[A-Za-z0-9_./-]*')
SCAN_MAX = 256                                     # 調べる書き先の数の上限（超えたら止める）
_scan_n = [0]
HV_SEEN, CFG_EXT = [False], ['']


def _rp(p):
    try:
        return os.path.realpath(p)
    except Exception:
        return p


def _is_work(b):
    return bool(re.match(r'(?:feature|fix|experiment)/.', b or ''))


def _rs_roots():
    """読み込み元の clone の根（実の道）。 家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定の
    フックが指すガードの clone（家の .claude/settings.json・settings.local.json の `<道>/.claude/hooks/`）"""
    if not HOME:
        return []
    out = {_rp(os.path.join(HOME, 'MirumeAI', n)) for n in ('development-docs', '.github')}
    for n in ('settings.json', 'settings.local.json'):
        try:
            with open(os.path.join(HOME, '.claude', n), encoding='utf-8', errors='replace') as f:
                t = f.read(1 << 20)
        except OSError:
            continue
        for m in re.finditer(r'''([^\s"'`;|&<>()=\\]+)/\.claude/hooks/''', t):
            p = m.group(1)
            for k in ('${HOME}', '$HOME', '~'):
                if p == k or p.startswith(k + '/'):
                    p = HOME + p[len(k):]
                    break
            if p.startswith('/'):
                out.add(_rp(p))
    return sorted(out)


RS = _rs_roots()
_GT = {}


def _git_tb(d):
    """d（ある dir）の Git の作業ツリーの根（実の道）と今の Branch（枝の外・読めなければ ''）。 Git の外は (None, '')"""
    if d not in _GT:
        r = (None, '')
        try:
            p = subprocess.run(['git', '-C', d, 'rev-parse', '--show-toplevel'], capture_output=True, text=True,
                               timeout=10)
            if p.returncode == 0 and p.stdout.strip():
                b = subprocess.run(['git', '-C', d, 'symbolic-ref', '--quiet', '--short', 'HEAD'],
                                   capture_output=True, text=True, timeout=10)
                r = (_rp(p.stdout.strip()), b.stdout.strip() if b.returncode == 0 else '')
        except Exception:
            pass
        _GT[d] = r
    return _GT[d]


def _effective(D):
    """D（.claude を持つ dir）の設定とフックが効いているか（上の「効いている」物）"""
    r = _rp(D)
    if (HOME and r == _rp(HOME)) or r in RS or (CPD and r == _rp(CPD)):
        return True
    e = r
    while e != '/' and not os.path.isdir(e):
        e = os.path.dirname(e)
    top, br = _git_tb(e)
    return top is None or not _is_work(br)


def _prot(q):
    """絶対の道 q が、 効いているガードと設定（.claude そのもの・settings.json・settings.local.json・hooks/ とその下）
    か、 読み込み元の clone の作業ツリーの中（.git も。 #594 の利用者の選択 10-a）なら理由。 違えば None。 ガードと設定の
    名前は Edit・Write の保護と同じく、 大文字と小文字と、 各部分の末尾の空白と点を見ない"""
    comps = q.split('/')
    for k in range(1, len(comps)):
        c = comps[k].lower().rstrip(' .') or comps[k]
        if c != '.claude':
            continue
        D = '/'.join(comps[:k]) or '/'
        rest = [x.lower().rstrip(' .') or x for x in comps[k + 1:] if x]
        if (not rest or rest[0] == 'hooks' or (len(rest) == 1 and rest[0] in ('settings.json', 'settings.local.json'))) \
                and _effective(D):
            return 'guard', '効いているガード・設定（' + q + '）'
    if any(q == r or q.startswith(r.rstrip('/') + '/') for r in RS):
        return 'rs', '読み込み元の clone の作業ツリー（' + q + '）'
    return None


def _absp(p, cwd):
    """命令の語の道を絶対の道にする（頭の ~/ は家の道。 相対の道で、 移った先を読めないときは None）"""
    if not p:
        return None
    if p == '~' or p.startswith('~/'):
        if not HOME:
            return None
        p = HOME + p[1:]
    if p.startswith('/'):
        return os.path.normpath(p)
    if cwd is None:
        return None
    return os.path.normpath(os.path.join(cwd, p))


def _hit(p, cwd):
    """書き先の語 p が当たる守り（_prot。 書いたままの道と、 リンクを辿った道で見る）"""
    a = _absp(p, cwd)
    if a is None:
        return None
    _scan_n[0] += 1
    if _scan_n[0] > SCAN_MAX:
        return 'guard', '調べる書き先が多すぎる（' + str(SCAN_MAX) + ' を超えた）'
    for q in dict.fromkeys((a, _rp(a), os.path.join(_rp(os.path.dirname(a)), os.path.basename(a)))):
        r = _prot(q)
        if r:
            return r
    return None


def _anc(p, cwd, deep=False):
    """dir の語 p が、 効いている .claude（家・読み込み元の clone・いまのセッションの project の物。 deep なら p の
    すぐ下の物も）を中に持つか、 p そのものが当たるか（まとめて写す・消す・広げる先と元）"""
    a = _absp(p, cwd)
    if a is None:
        return None
    r = _rp(a)
    pre = '/' if r == '/' else r + '/'
    for c in [HOME] + RS + [CPD]:
        if c and (_rp(c).rstrip('/') + '/.claude/').startswith(pre):
            return 'guard', '効いているガード・設定を中に持つ dir（' + a + '）'
    if deep and os.path.isdir(os.path.join(r, '.claude')) and _effective(r):
        return 'guard', '効いているガード・設定を中に持つ dir（' + a + '）'
    return _hit(p, cwd)


def _pos(args, valued=()):
    """旗でない読めた語の並び（valued の旗の値は飛ばす。 `--` の後はすべて語）"""
    out, i, dd = [], 0, False
    while i < len(args):
        v, r = args[i]
        if not dd and r and v == '--':
            dd = True
        elif not dd and r and v.startswith('-') and v != '-':
            if v in valued:
                i += 1
        elif r:
            out.append(v)
        i += 1
    return out


def _has(args, shorts='', longs=()):
    """短い旗のまとまりに shorts の字があるか、 長い旗が longs のどれか（= の形も）か"""
    for v, r in args:
        if not r or v in ('-', '--') or not v.startswith('-'):
            continue
        if v.startswith('--'):
            if v.split('=', 1)[0] in longs:
                return True
        elif any(ch in v[1:] for ch in shorts):
            return True
    return False


def _opt_val(args, names):
    """旗 names の値（`-t DIR`・`--target-directory=DIR`・`-tDIR`）の並び"""
    out = []
    for i, (v, r) in enumerate(args):
        if not r:
            continue
        for n in names:
            if v == n:
                if i + 1 < len(args) and args[i + 1][1]:
                    out.append(args[i + 1][0])
            elif n.startswith('--') and v.startswith(n + '='):
                out.append(v[len(n) + 1:])
            elif not n.startswith('--') and len(n) == 2 and v.startswith(n) and len(v) > 2 and not v.startswith('--'):
                out.append(v[2:])
    return out


def _first(rs):
    return next((r for r in rs if r), None)


def _inplace(h, args):
    """sed・perl の、 ファイルをその場で書き換える旗（-i・-i.bak・--in-place。 値を取らない旗のまとまりの中の -i
    〔sed -ni・perl -pi など〕も）があるか。 値を取る旗の値の中の i（perl -Mstrict など）は見ない"""
    pre = r'-[nrEsuz]*i' if h == 'sed' else r'-[nplawsuUtTWX]*i'
    return any(r and (v == '--in-place' or v.startswith('--in-place=') or re.match(pre, v)) for v, r in args)


def _gen(words, cwd):
    """読むだけの命令でない命令の語が指す道（--旗=道 の道も）。 .claude・.git を含む語だけを見る。 中で何を書くか読めない
    命令（道具・スクリプト）の引数の道は、 読み込み元の clone の作業ツリーの中の物でも、 .claude・.git を含まなければ
    当てない（その clone の中で道具を流すときの誤検知を増やさない。 #594）"""
    out = []
    for w in words:
        for p in ([w, w.split('=', 1)[1]] if w.startswith('-') and '=' in w else [w]):
            lw = p.lower()
            if '.claude' in lw or '.git' in lw:
                out.append(_hit(p, cwd))
    return _first(out)


def _lits(text):
    """text の中の文字列の値のうち、 道に見える物（/ か . を含む。 開く形の 'w' や 'utf-8' などは除く）"""
    out = []
    for m in STRLIT.finditer(text):
        s = m.group(2) if m.group(1) else m.group(4)
        if s and ('/' in s or '.' in s) and not re.fullmatch(r'[rwxabtU+]{1,4}', s):
            out.append(s)
    return out


def _write_lits(code, py):
    """コードの中の、 書く呼び出しが書く先に見える文字列の値。 python では、 関数の形（open(…, 'w')・os.remove(…)・
    shutil.copy(…) など）はその呼び出しの括弧の中、 メソッドの形（Path(…).write_text(…) など）は直前の 200 字の最後の
    値。 python でないコード（perl・ruby・node・awk）は、 書き込みの形があればコードの中のすべての値"""
    if not py:
        return _lits(code)
    out = []
    for m in CODE_WRITE.finditer(code):
        if m.group(0).startswith('.'):
            before = _lits(code[max(0, m.start() - 200):m.start()])
            out += before[-1:]
            continue
        i = code.find('(', m.start())
        if i < 0:
            continue
        depth, j, cut = 0, i, []                  # cut: 括弧のすぐ中の , の位置（引数の区切り）
        while j < len(code) and j - i < 4000:
            if code[j] == '(':
                depth += 1
            elif code[j] == ')':
                depth -= 1
                if depth == 0:
                    break
            elif code[j] == ',' and depth == 1:
                cut.append(j)
            j += 1
        # shutil.copy・copy2・copyfile・copytree は、 写す元を変えない（写す先の引数だけを見る）
        start = cut[0] if m.group(0).startswith('shutil.copy') and cut else i
        out += _lits(code[start:j + 1])
    return out


def _code_hit(code, cwd, py):
    """python・perl・ruby・node・awk のコードが、 効いているガードと設定へ書くか（コードの中の道と書き込みの形で見る）"""
    if not (CODE_WRITE if py else OTHER_WRITE).search(code):
        return None
    for m in PATH_LIT.finditer(code):
        p = m.group(0)
        for k in ('${HOME}', '$HOME'):
            if p == k or p.startswith(k + '/'):
                p = (HOME or k) + p[len(k):]
                break
        r = _hit(p, cwd)
        if r:
            return r
    for p in (_write_lits(code, py) if RS else ()):  # 読み込み元の clone の作業ツリーの中へ書く呼び出しの道（#594）
        r = _hit(p, cwd)
        if r:
            return r
    if py and re.search(r'''['"]\.claude['"]''', code) and re.search(r'settings|hooks', code):
        return 'guard', 'つないだ道の .claude の設定・フックへのコードの書き込み'
    return None


def _cp_like(h, args, cwd):
    """cp・install・mv・ln・rsync・scp の書き先（と、 mv の動かす元）の当たり"""
    valued = {'cp': ('-S', '--suffix', '-t', '--target-directory'),
              'mv': ('-S', '--suffix', '-t', '--target-directory'),
              'ln': ('-S', '--suffix', '-t', '--target-directory'),
              'install': ('-m', '--mode', '-o', '--owner', '-g', '--group', '-S', '--suffix', '-t',
                          '--target-directory'),
              'rsync': ('-e', '--rsh', '--exclude', '--include', '-f', '--filter', '--exclude-from',
                        '--include-from', '--files-from', '--rsync-path', '-T', '--temp-dir', '--log-file',
                        '--partial-dir', '-B', '--block-size', '-M', '--remote-option', '--chown', '--chmod',
                        '--backup-dir', '--compare-dest', '--copy-dest', '--link-dest'),
              'scp': ('-P', '-i', '-o', '-F', '-c', '-l', '-S', '-J')}[h]
    pos = _pos(args, valued)
    if h == 'install' and _has(args, 'd', ('--directory',)):
        return _first(_hit(p, cwd) for p in pos)
    tdir = _opt_val(args, ('-t', '--target-directory')) if h in ('cp', 'mv', 'ln', 'install') else []
    whole = h in ('cp', 'mv', 'ln', 'install') and _has(args, 'T', ('--no-target-directory',))
    bulk = h == 'rsync' or (h in ('cp', 'mv') and _has(args, 'rRa', ('--recursive', '--archive'))) \
        or (h == 'scp' and _has(args, 'r'))
    if tdir:
        dests, srcs = tdir, pos
    elif h == 'ln' and len(pos) == 1:
        dests, srcs = ['.'], pos
    elif len(pos) >= 2:
        dests, srcs = pos[-1:], pos[:-1]
    else:
        return None
    if h == 'mv':                                   # 動かす元も変わる（消える）
        r = _first(_anc(s, cwd) for s in srcs)
        if r:
            return r
    for d in dests:
        for s in srcs:
            base = os.path.basename(s.rstrip('/')) or '.'
            into = os.path.join(d, base)
            if bulk:
                a = _absp(d, cwd)
                inside = not whole and not s.endswith(('/', '/.')) and a is not None and os.path.isdir(a)
                r = _anc(into if inside else d, cwd, True)
            else:
                r = _hit(d, cwd) or (None if whole else _hit(into, cwd))
            if r:
                return r
    return None


def _g3_cmd(h, head, args, cwd):
    """1 つの命令の書き込みが、 効いているガードと設定（と読み込み元の clone の .git）に当たるか"""
    vals = [v for v, r in args]
    # 個人の設定のフックを入れる・外す道具（見るだけの --dry-run・--help と、 効いていない --settings の先は通す）
    for k, (v, r) in enumerate([(head, True)] + list(args)):
        if r and v.rsplit('/', 1)[-1] == 'install-user-hooks.py':
            if any(x in vals for x in ('--dry-run', '-h', '--help')):
                return None
            st = _opt_val(args, ('--settings',))
            if st and not any(_hit(p, cwd) for p in st):
                return None
            return 'guard', '個人の設定のフックを入れる・外す道具（install-user-hooks.py）'
    if h in ('git', 'gh') or h in MOVES:
        return None
    if h == 'tee':
        return _first(_hit(p, cwd) for p in _pos(args, ('--output-error',)))
    if h in ('cp', 'mv', 'ln', 'install', 'rsync', 'scp'):
        return _cp_like(h, args, cwd)
    if h in ('rm', 'unlink', 'shred', 'truncate', 'touch', 'chmod', 'chown', 'chgrp', 'chattr', 'setfacl', 'rmdir'):
        valued = ('-s', '--size', '-r', '--reference', '-n', '--iterations', '--random-source') \
            if h in ('truncate', 'shred') else ('-d', '--date', '-t', '-r', '--reference') if h == 'touch' \
            else ('-m', '-M', '-x', '-X', '--modify', '--remove', '--set', '--set-file') if h == 'setfacl' \
            else ('--reference', '--from')
        rec = h not in ('truncate', 'shred', 'touch', 'unlink', 'rmdir') and _has(args, 'rR', ('--recursive',))
        return _first((_anc(p, cwd) if rec else _hit(p, cwd)) for p in _pos(args, valued))
    if h == 'dd':
        return _first(_hit(v[3:], cwd) for v, r in args if r and v.startswith('of='))
    if h in ('sed', 'perl') and _inplace(h, args):
        return _first(_hit(p, cwd) for p in _pos(args, ('-e', '--expression', '-f', '--file', '-l', '--line-length',
                                                         '-E', '-I', '-M', '-m')))
    if h in ('awk', 'gawk', 'mawk'):
        if 'inplace' in vals:
            return _first(_hit(p, cwd) for p in _pos(args, ('-i', '-f', '-v', '-F')))
        prog = _pos(args, ('-i', '-f', '-v', '-F'))[:1] if not _opt_val(args, ('-f',)) else []
        return _first(_code_hit(p, cwd, False) for p in prog)
    if h == 'sort':
        return _first(_hit(p, cwd) for p in _opt_val(args, ('-o', '--output')))
    if h == 'uniq':
        return _first(_hit(p, cwd) for p in _pos(args, ('-f', '-s', '-w', '--skip-fields', '--skip-chars',
                                                         '--check-chars'))[1:2])
    if h == 'yq' and _has(args, 'i', ('--inplace',)):
        return _first(_hit(p, cwd) for p in _pos(args))
    if h in ('curl', 'wget'):
        return _first(_hit(p, cwd) for p in _opt_val(args, ('-o', '--output') if h == 'curl'
                                                        else ('-O', '--output-document', '-o', '--output-file')))
    if h in ('tar', 'bsdtar', 'gtar'):
        first = next((v for v, r in args if r), '')
        if _has(args, 'x', ('--extract', '--get')) or (first and not first.startswith('-') and 'x' in first):
            return _first(_anc(d, cwd, True) for d in _opt_val(args, ('-C', '--directory')))
        return None
    if h == 'unzip':
        return _first(_anc(d, cwd, True) for d in _opt_val(args, ('-d',)))
    if h == 'find':                              # 消す・書く旗か、 読むだけでない命令を -exec などで流すとき
        bad = any(v in ('-delete', '-fprint', '-fprint0', '-fprintf', '-fls') for v in vals)
        for k, v in enumerate(vals):
            if v in ('-exec', '-execdir', '-ok', '-okdir') and k + 1 < len(vals):
                x = vals[k + 1].rsplit('/', 1)[-1]
                rest = args[k + 2:]
                if x not in READ_HEADS or (x in ('sed', 'perl') and _inplace(x, rest)) \
                        or (x in ('awk', 'gawk', 'mawk') and 'inplace' in vals):
                    bad = True
        if not bad:
            return None
        roots, k = [], 0                          # 探す根（頭の -H・-L・-P・-D・-O の旗の後、 式の前の語）
        while k < len(args):
            v, r = args[k]
            if r and v in ('-H', '-L', '-P'):
                k += 1; continue
            if r and v == '-D':
                k += 2; continue
            if r and v.startswith('-O'):
                k += 1; continue
            if not r or v.startswith(('-', '(', '!', ')')):
                break
            roots.append(v); k += 1
        return _first(_anc(p, cwd) for p in (roots or ['.']))
    if h == 'zip':
        return _first(_hit(p, cwd) for p in _pos(args, ('-b', '-n', '-t', '-tt', '-x', '-i'))[:1])
    if HD_PYTHON.fullmatch(h):
        code = _opt_val(args, ('-c',))
        if code:
            return _code_hit(code[0], cwd, True)
        pos = _pos(args, ('-W', '-X', '-m', '--check-hash-based-pycs'))
        mod = _opt_val(args, ('-m',))
        if mod:
            return _first(_hit(p, cwd) for p in pos[1:2]) if mod[0] == 'json.tool' else _gen(pos, cwd)
        return _gen(pos[1:], cwd)                   # 流すスクリプトそのものは読むだけ
    if h in ('perl', 'ruby', 'node', 'nodejs'):     # コードの旗（-e・-ne・-lane などのまとまりの終わりの e も）の後ろはコード
        code = []
        for k, (v, r) in enumerate(args):
            if not r:
                continue
            if v in ('-e', '-E', '-p', '--eval', '--print') \
                    or (v.startswith('-') and not v.startswith('--') and len(v) > 2 and v[-1] in 'eE'):
                if k + 1 < len(args) and args[k + 1][1]:
                    code.append(args[k + 1][0])
            elif v.startswith(('--eval=', '--print=')):
                code.append(v.split('=', 1)[1])
        if code:
            return _first(_code_hit(c, cwd, False) for c in code)   # 後ろのファイルは読むだけ（-i は上で見た）
        return _gen(_pos(args, ('-I', '-M', '-m', '-r', '--require'))[1:], cwd)
    if h in SHELLS:
        return _gen(_pos(args, ('-o', '-O', '+o', '+O', '--rcfile', '--init-file'))[1:], cwd)
    if h in READ_HEADS:
        return None
    return _gen([v for v, r in args if r], cwd)     # 読むだけの命令でない命令の引数の道（流す命令の名前そのものは見ない）


def _hv_cmd(h, args, cwd):
    """門の印の行（G-5）を、 gh の本文・題か git commit の文の値か、 読める本文のファイルに書く命令か"""
    vals = [v for v, r in args]
    base = cwd
    if h == 'gh':
        cmds = _gh_cmds(vals)
        if tuple(c for c, _ in cmds[:2]) not in HV_GH:
            return None
        texts, files = ('-b', '--body', '-t', '--title', '--subject'), ('-F', '--body-file')
    elif h == 'git':
        if _git_split(vals)[0] != 'commit':
            return None
        for d in _opt_val(args[:next((k for k, (v, r) in enumerate(args) if v == 'commit'), 0)], ('-C',)):
            base = _absp(d, base)
        texts, files = ('-m', '--message'), ('-F', '--file')
    else:
        return None
    HV_SEEN[0] = True
    for t in _opt_val(args, texts):
        if HV.search(t):
            return 'hv', '門の印の行を書く ' + h + ' の文'
    for f in _opt_val(args, files):
        if f == '-':
            continue                              # 標準入力の本文は、 同じ文の heredoc の本文として下で見る
        for b in dict.fromkeys((base, cwd, os.getcwd())):
            p = _absp(f, b)
            if p and os.path.isfile(p):
                try:
                    with open(p, encoding='utf-8', errors='replace') as fh:
                        if HV.search(fh.read(1 << 20)):
                            return 'hv', '門の印の行を書く ' + h + ' の文（' + f + '）'
                except OSError:
                    pass
                break
    return None


def _cfg_git(args):
    """git の全体の旗の、 外から渡す設定（G-4）の名前。 無ければ ''"""
    i = 0
    while i < len(args):
        v, r = args[i]
        if not r:
            return ''
        if v == '-c' and i + 1 < len(args):
            k = args[i + 1][0].split('=', 1)[0].lower()
            if not args[i + 1][1] or k.startswith(('include.', 'includeif.')) or k == 'remote.pushdefault' \
                    or (k.startswith('branch.') and k.endswith(('.merge', '.remote', '.pushremote'))):
                return '-c ' + (k if args[i + 1][1] else '$…')
            i += 2; continue
        if v == '--config-env' or v.startswith('--config-env='):
            return '--config-env'
        if v in GIT_GLOBAL_ARG:
            i += 2; continue
        if v.startswith('-'):
            i += 1; continue
        break
    return ''


def _scan(text, cwd, depth=0):
    """命令の文を読み、 上の G-3・G-2 の .git・G-5 の止める理由（(種類, 文)）を返す。 G-4 と G-5 の印は控える。
    読めない文は、 _analyze が書き込みのある読めない形として止めるので、 ここでは見ない"""
    if depth > 6:
        return None
    try:
        lx = _Lex(text, top=(depth == 0))
    except Unreadable:
        return None
    old, stack = None, []
    for k, (sep, words, subs) in enumerate(lx.cmds):
        for v, r in lx.wtargets.get(k, ()):
            if r:
                x = _hit(v, cwd)
                if x:
                    return x[0], x[1] + 'への向け先'
        for st in subs:
            x = _scan(st, cwd, depth + 1)
            if x:
                return x
        ws, envs = _strip_head(words)
        for e in envs:
            if CFG_NAMES.fullmatch(e):
                CFG_EXT[0] = CFG_EXT[0] or e
        if not ws or not ws[0][1]:
            continue
        head = ws[0][0]
        h = head.rsplit('/', 1)[-1]
        args = ws[1:]
        if h in MOVES:
            new, ok = _move(h, args, cwd, old, stack)
            if ok:
                old, cwd = cwd, new
            continue
        if h in EXPORTS:
            for v, r in args:
                if r and CFG_NAMES.fullmatch(v.split('=', 1)[0]):
                    CFG_EXT[0] = CFG_EXT[0] or v.split('=', 1)[0]
        if h == 'git':
            c = _cfg_git(args)
            if c:
                CFG_EXT[0] = CFG_EXT[0] or c
        if h in SHELLS:                          # 包みの中身（-c の文。 -lc・-ec などのまとまりも。 _analyze と同じ読み方）
            j = 0
            while j < len(args) and args[j][1]:
                v = args[j][0]
                if v.startswith(('-', '+')) and not v.startswith('--'):
                    if 'c' in v[1:]:
                        if j + 1 < len(args) and args[j + 1][1]:
                            x = _scan(args[j + 1][0], cwd, depth + 1)
                            if x:
                                return x
                        break
                    j += 2 if v[-1] in 'oO' else 1; continue
                if v.startswith('--'):
                    j += 2 if v in ('--rcfile', '--init-file') else 1; continue
                break
        if h == 'eval' and all(r for v, r in args):
            x = _scan(' '.join(v for v, r in args), cwd, depth + 1)
            if x:
                return x
        x = _g3_cmd(h, head, args, cwd) or _hv_cmd(h, args, cwd)
        if x:
            return x
    for k, ts in lx.wtargets.items():              # 命令の語の無い向け先だけの文（`> 道`）
        if k >= len(lx.cmds):
            x = _first(_hit(v, cwd) for v, r in ts if r)
            if x:
                return x[0], x[1] + 'への向け先'
    for idx, body, quoted in lx.heredocs:          # shell に渡す本文は命令の文として、 python などに渡す本文はコードとして
        ws = _strip_head(lx.cmds[idx][1])[0] if idx < len(lx.cmds) else []
        h = ws[0][0].rsplit('/', 1)[-1] if ws and ws[0][1] else ''
        if h in SHELLS or h == 'eval' or not ws:
            x = _scan(body, cwd, depth + 1)
        elif HD_PYTHON.fullmatch(h):
            x = _code_hit(body, cwd, True)
        elif h in ('perl', 'ruby', 'node', 'nodejs'):
            x = _code_hit(body, cwd, False)
        else:
            x = None
        if x:
            return x
    return None


LINES = ['\x1f'.join(toks) for toks in chunks + extra if toks]
try:
    SEG_CX, SEG_WR, CMDS = _analyze(raw)
except Exception:                                 # 読み方が落ちたら、 書き込みのある読めない形として扱う
    SEG_CX, SEG_WR, CMDS = True, True, []
PLACE = [] if SEG_CX else ['\x1f'.join(x.replace('\n', ' ').replace('\x1f', ' ') for x in toks)
                           for toks in _place_lines(CMDS)]
try:
    DENY_WHY = _scan(raw, os.getcwd()) or ('', '')
    if not DENY_WHY[0] and HV_SEEN[0] and HV.search(raw):
        DENY_WHY = ('hv', '門の印の行を書く gh・git の文（同じ文の本文）')
    if not DENY_WHY[0] and CFG_EXT[0] and SEG_WR:
        DENY_WHY = ('cfg', '外から渡す git の設定（' + CFG_EXT[0] + '）のある命令の文の書き込み')
except Exception:                                 # 読み方が落ちたら止める（判断できないときは拒否する）
    DENY_WHY = ('guard', '書き先を読めない（読み方の中の失敗）')
print('@@SEG@@' + '\x1f'.join([str(int(SEG_CX)), str(int(SEG_WR)), str(len(LINES))]
                              + [x.replace('\n', ' ').replace('\x1f', ' ') for x in DENY_WHY] + RS))
for ln in LINES + PLACE:
    print(ln)
PY
)" || deny "python3 で命令を分けられない" "python3 -c 'print(1)' が動くかを確かめてください。"

case "$SEGMENTS" in
  "@@SEG@@"*) ;;
  *) deny "python3 の出力を読めない（命令を分けられない）" "python3 -c 'print(1)' が動くかを確かめてください。" ;;
esac
# 頭の行: 読めない形か・書き込みがあるか・前と同じ読み方の行の数（#472）・止める理由の種類と文（#594。 無ければ空）・
# 読み込み元の clone の根（実の道。 #594 の G-2）。 残りが行の並び
SEG_HEAD="${SEGMENTS%%$'\n'*}"
case "$SEGMENTS" in *$'\n'*) SEG_BODY="${SEGMENTS#*$'\n'}" ;; *) SEG_BODY="" ;; esac
IFS=$'\x1f' read -r -a SEG_F <<< "${SEG_HEAD#@@SEG@@}"
SEG_CX="${SEG_F[0]:-}"; SEG_WR="${SEG_F[1]:-}"; SEG_NRAW="${SEG_F[2]:-}"
SEG_DK="${SEG_F[3]:-}"; SEG_DT="${SEG_F[4]:-}"; RS_ROOTS=("${SEG_F[@]:5}")
case "$SEG_CX$SEG_WR" in [01][01]) ;; *) deny "python3 の出力を読めない（頭の行）" "" ;; esac
case "$SEG_NRAW" in ''|*[!0-9]*) deny "python3 の出力を読めない（頭の行）" "" ;; esac

GUARD_HINT="効いているガードと設定（家の .claude/、 読み込み元の clone・いまのセッションの project・作業 Branch でない checkout の .claude/settings*.json と .claude/hooks/）は、 shell の命令でも書き換えません。 ガードの変更は MirumeAI/.github の Pull Request で案を出し（案は作業 Branch の作業ツリーの写しへ）、 人の承認と merge の後に正本から写して同期してください。"
# 上の Python が決めた止める理由（#594。 G-3・G-2 の .git・G-4・G-5）
case "$SEG_DK" in
  "") ;;
  guard) deny "shell の命令による書き換え: $SEG_DT" "$GUARD_HINT" ;;
  rs) deny "shell の命令による書き換え: $SEG_DT" "$RS_HINT" ;;
  cfg) deny "$SEG_DT" "git の設定を命令の外から渡さず（GIT_CONFIG_*・HOME・XDG_CONFIG_HOME・-c include.*・-c branch.<名前>.merge・--config-env など）、 書き込みは子命令と送り先を書き下して流してください。" ;;
  hv) deny "$SEG_DT" "人の判断・人の確認の記録の行（Human Verification・Human Adjudication の印で始まる行）は、 人が自分で書きます。 Agent は GitHub のどこにも書きません（文案は人に直接渡す）。" ;;
  *) deny "python3 の出力を読めない（頭の行の理由）" "" ;;
esac

# ---- 読み込み元の clone（#594 の G-2）----
# 個人の設定のフックは、 読み込み元の clone（家の下の MirumeAI/development-docs・MirumeAI/.github と、 フックが指す
# ガードの clone。 上の Python が実の道で渡す）のガードを流し、 共通ルールもそこから読む。 その作業ツリーと HEAD を
# レビューを通っていない中身に替える git の命令を止める（作業ツリーの根が読み込み元の clone と同じ物だけ。 その
# clone から作った作業ツリーは当たらない）。 通すのは、 fetch（今の Branch を書き換える -u を除く）・引数の無い
# pull --ff-only・読むだけの命令・作業ツリーの追加と片付け（worktree）など
# $1 の道の Repository の作業ツリーの根が、 読み込み元の clone か
in_rs() {
  local top x
  [ "${#RS_ROOTS[@]}" -gt 0 ] && [ -d "$1" ] || return 1
  top="$(git -C "$1" rev-parse --show-toplevel 2>/dev/null)" || return 1
  [ -n "$top" ] || return 1
  for x in "${RS_ROOTS[@]}"; do
    [ -n "$x" ] && [ "$top" = "$x" ] && return 0
  done
  return 1
}
# 子命令 $1（後ろは引数）が、 作業ツリー・HEAD・その元になる設定（upstream・remote）を変えうるか
rs_change() {
  local s="$1" a pos=0 rd=0 wr=0 skip=0 ok=0
  shift
  case "$s" in
    checkout|switch) [ "$#" -gt 0 ] ;;
    restore|reset|read-tree|checkout-index|update-index|mv|rm|add|stage|am|cherry-pick|revert|merge|rebase|commit\
      |bisect|filter-branch|mergetool|send-pack|http-push) return 0 ;;
    clean)
      for a in "$@"; do case "$a" in --dry-run|-n) return 1 ;; --*) ;; -*n*) return 1 ;; esac; done
      return 0 ;;
    stash) case "${1:-}" in list|show) return 1 ;; esac; return 0 ;;
    apply)
      for a in "$@"; do
        case "$a" in
          --check|--stat|--numstat|--summary) ok=1 ;;
          --apply|--index|--cached|-3|--3way|--intent-to-add|-N) return 0 ;;
        esac
      done
      [ "$ok" = 0 ] ;;
    sparse-checkout) [ "${1:-}" != "list" ] ;;
    submodule) case "${1:-}" in ""|status|summary) return 1 ;; esac; return 0 ;;
    replace) case "${1:-}" in ""|-l|--list|--format=*) return 1 ;; esac; return 0 ;;
    symbolic-ref)
      for a in "$@"; do case "$a" in -d|--delete) return 0 ;; -*) ;; *) pos=$((pos+1)) ;; esac; done
      [ "$pos" -ge 2 ] ;;
    pull)                                    # 引数の無い pull --ff-only（出力の旗だけを足せる）のほかは止める
      for a in "$@"; do
        case "$a" in
          --ff-only) ok=1 ;;
          -q|--quiet|-v|--verbose|--progress|--no-progress|--stat|--no-stat|-n|--no-rebase|--prune|-p|--no-tags\
            |-4|-6|--ipv4|--ipv6|--no-recurse-submodules) ;;
          *) return 0 ;;
        esac
      done
      [ "$ok" = 0 ] ;;
    fetch)                                   # 今の Branch を書き換えうる -u（--update-head-ok）だけを止める
      for a in "$@"; do
        case "$a" in --update-head-ok|--update-head-o*|--update-h*) return 0 ;; --*) ;; -*u*) return 0 ;; esac
      done
      return 1 ;;
    config)                                  # 書き込みの形（読む形〔--get など・get・list・名前だけ〕のほか）
      for a in "$@"; do
        if [ "$skip" = 1 ]; then skip=0; continue; fi
        case "$a" in
          --get|--get-all|--get-regexp|--get-urlmatch|--get-color|--get-colorbool|-l|--list) rd=1 ;;
          --add|--replace-all|--unset|--unset-all|--rename-section|--remove-section|-e|--edit) wr=1 ;;
          -f|--file|--blob|--type|--default|--comment|--value) skip=1 ;;
          -*) ;;
          *) pos=$((pos+1))
             if [ "$pos" = 1 ]; then
               case "$a" in get|list) rd=1 ;; set|unset|rename-section|remove-section|edit) wr=1 ;; esac
             fi ;;
        esac
      done
      [ "$wr" = 1 ] || { [ "$rd" = 0 ] && [ "$pos" -ge 2 ]; } ;;
    remote)
      for a in "$@"; do
        case "$a" in
          -*) ;;
          add|rename|remove|rm|set-head|set-branches|set-url) return 0 ;;
          *) return 1 ;;
        esac
      done
      return 1 ;;
    branch)
      for a in "$@"; do
        case "$a" in -u|--set-upstream-to|--set-upstream-to=*|--unset-upstream|--set-upstream) return 0 ;; esac
      done
      return 1 ;;
    *)                                       # 組み込みでない子命令（git lfs pull など。 中身を読めない）
      if git_builtins_known && ! is_git_builtin "$s"; then return 0; fi
      return 1 ;;
  esac
}

# 下の区切り（前のガードと同じ読み方）の git・gh を、 前のガードと同じ場所で調べる。 そのうえで、 読める形の
# 命令の文では、 上の読み方（移った先を実際の dir で追った場所）でも調べる（どちらかで止まれば止める。 #472）
check_seg() {
  # 組み込みの一覧を取れない git では、 git が別名より先に使う組み込みを見分けられない。 別名を解く前の子命令でも
  # 先に調べる（解いた子命令と元の子命令の両方。 どちらかで止まれば止める。 #472）
  if [ -z "${CS_NO_ALIAS:-}" ] && [ "$prog" = "git" ] && ! git_builtins_known; then
    CS_NO_ALIAS=1 check_seg "$@"
  fi
  # ---- 対象 Repository を決める ----
  TARGET="${1:-.}"
  MODE="$2"
  SWITCHED="${3:-0}"                          # 同じ文の前の命令が今の Branch を切り替えうる（#472）
  SW_HINT="Branch を切り替える命令と書き込みは、 別の命令に分けて流してください。"
  ARGS=()
  CLI_AN=(); CLI_AV=()                       # 命令の文の `-c alias.<名前>=<中身>`（#472）
  OTHER_REPO=""                              # --git-dir・--work-tree を付けた（対象の Repository を確かに読めない）
  i=1
  while [ $i -lt ${#TOK[@]} ]; do
    t="${TOK[$i]}"
    # git 全体の旗（-C・-c・--git-dir・--work-tree など）は、 **子命令の前だけ**。 子命令の後ろの
    # -C・-c（`git branch -C`・`git commit -C` など）は子命令の旗なので、 ARGS に残す
    if [ "$prog" = "git" ] && [ ${#ARGS[@]} -eq 0 ]; then
      case "$t" in
        -C) TARGET="${TOK[$((i+1))]:-.}"; i=$((i+2)); continue ;;
        -c)                                  # git -c key=val
          kv="$(printf '%s' "${TOK[$((i+1))]:-}" | tr '[:upper:]' '[:lower:]')"
          case "$kv" in
            push.followtags*) deny "タグの push (git -c push.followTags)" "$TAG_HINT_KEEP" ;;
            push.default=simple|push.default=current|push.default=upstream) ;;
            push.default=*) deny "設定で送り先が決まる push (git -c $kv)" "対象: $TARGET" ;;
            remote.*.push=*) deny "設定で送り先が決まる push (git -c remote.<名前>.push)" "対象: $TARGET" ;;
            alias.*=*) av="${TOK[$((i+1))]:-}"; CLI_AN+=("${kv%%=*}"); CLI_AV+=("${av#*=}") ;;
          esac
          i=$((i+2)); continue ;;
        # 値を取る全体の旗。 値を離した形（--git-dir <道>）も読み、 値を子命令と取り違えない
        --git-dir|--work-tree) OTHER_REPO="$t"; i=$((i+2)); continue ;;
        --git-dir=*|--work-tree=*) OTHER_REPO="${t%%=*}"; i=$((i+1)); continue ;;
        --namespace|--super-prefix|--attr-source) i=$((i+2)); continue ;;
        --namespace=*|--super-prefix=*|--attr-source=*|--exec-path=*) i=$((i+1)); continue ;;
        --config-env|--config-env=*)            # --config-env=<名前>=<環境変数>
          if [ "$t" = "--config-env" ]; then kv="${TOK[$((i+1))]:-}"; i=$((i+2)); else kv="${t#--config-env=}"; i=$((i+1)); fi
          kn="$(printf '%s' "${kv%%=*}" | tr '[:upper:]' '[:lower:]')"
          case "$kn" in
            push.followtags|push.default|remote.*.push|branch.*.merge)
              deny "設定を外から渡す push の設定 (git --config-env $kn)" "対象: $TARGET" ;;
            alias.*)
              deny "設定を外から渡す git の別名 (git --config-env $kn)" "対象: $TARGET" ;;
          esac
          continue ;;
        # 値を取らない全体の旗（git の説明書の一覧）
        -p|--paginate|-P|--no-pager|--no-replace-objects|--no-lazy-fetch|--no-optional-locks|--no-advice\
          |--bare|--literal-pathspecs|--glob-pathspecs|--noglob-pathspecs|--icase-pathspecs|--exec-path\
          |--version|-v|--help|-h|--html-path|--man-path|--info-path)
          i=$((i+1)); continue ;;
        # **読めない全体の旗は止める**（値を取る旗を読み違えると、 値を子命令と取り違える）
        -*) deny "読めない git 全体の旗 ($t)" "対象: $TARGET" ;;
      esac
    fi
    ARGS+=("$t"); i=$((i+1))
  done
  sub="${ARGS[0]:-}"
  rest=("${ARGS[@]:1}")
  # --git-dir・--work-tree で別の Repository を指すと、 ガードは今の場所の Branch を見てしまう。 書き込みは止める。
  # git は別名をその Repository の設定から読むので、 組み込みでない子命令も止める（#472）
  if [ "$prog" = "git" ] && [ -n "$OTHER_REPO" ]; then
    if [ -n "$sub" ] && ! is_git_builtin "$sub"; then
      deny "git $OTHER_REPO を付けた組み込みでない子命令 ($sub)" "-C <道> で Repository を指してください。"
    fi
    case "$sub" in
      commit|merge|rebase|cherry-pick|revert|am|push|branch|update-ref|tag|reset|switch|checkout|pull|fetch|remote|worktree)
        deny "git $OTHER_REPO を付けた $sub（対象の Repository を確かに読めない）" "-C <道> で Repository を指してください。" ;;
    esac
  fi
  # ---- git の別名を解く（#472）----
  # 別名で commit・push などを呼ぶ形も、 git と同じに中身へ置き換えてから下で調べる。 shell で流す別名
  # （! で始まる）・旗で始まる別名・中身を読めない別名は止める
  if [ "$prog" = "git" ] && [ -n "$sub" ] && [ -z "${CS_NO_ALIAS:-}" ]; then
    hops=0
    while av="$(git_alias "$sub")"; do
      hops=$((hops+1))
      [ "$hops" -le 8 ] || deny "git の別名が深すぎる ($sub)" "対象: $TARGET"
      case "$av" in
        '!'*) deny "中身を読めない git の別名 ($sub は shell の命令)" "対象: $TARGET" ;;
      esac
      sw="$(printf '%s' "$av" | python3 -I -X utf8 -c 'import shlex,sys
try:
    w = shlex.split(sys.stdin.read())
except ValueError:
    sys.exit(3)
print("@@W@@" + "\x1f".join(w))' 2>/dev/null)" || deny "中身を読めない git の別名 ($sub)" "対象: $TARGET"
      case "$sw" in
        "@@W@@"?*) sw="${sw#@@W@@}" ;;
        *) deny "中身を読めない git の別名 ($sub)" "対象: $TARGET" ;;
      esac
      IFS=$'\x1f' read -r -a AW <<< "$sw"
      case "${AW[0]:-}" in
        ""|-*) deny "中身を読めない git の別名 ($sub)" "対象: $TARGET" ;;
      esac
      ARGS=("${AW[@]}" "${rest[@]}")
      sub="${ARGS[0]}"
      rest=("${ARGS[@]:1}")
    done
  fi
  # 上の読み方で場所を読めない（$ のある先・家の道に直せない先・cd -・積んでいない popd・条件の後の移動の後）か、
  # 同じ文の前の命令が今の Branch を切り替えうる（checkout・switch など・組み込みでない子命令・gh pr checkout）
  # なら、 今の Branch を動かす書き込みは止める（読むだけの操作と、 送り先を名指しした push は下のとおり）
  if [ "$prog" = "git" ] && [ "$MODE" = "joined" ]; then
    nb=""
    if [ "$TARGET" = "@@UNREADABLE@@" ]; then nb="場所を読めない"; nh="道を書き下してください。"; fi
    if [ "$SWITCHED" = "1" ]; then nb="Branch を切り替えうる命令の後の"; nh="$SW_HINT"; fi
    if [ -n "$nb" ]; then
      case "$sub" in
        commit|merge|rebase|cherry-pick|revert|am)
          deny "$nb $sub" "$nh" ;;
        branch)
          for a in "${rest[@]}"; do
            case "$a" in
              -m|-M|--move|-c|-C|--copy|--mov*|--cop*)
                deny "$nb branch の名前の変更・写し" "$nh" ;;
            esac
          done ;;
      esac
    fi
  fi
  # ---- 読み込み元の clone の作業ツリーと HEAD（#594 の G-2）----
  # --git-dir・--work-tree・GIT_DIR などで別の Repository を指したときも、 対象を確かに読めないので、 同じ子命令を止める
  RS_HERE=""
  if [ "$TARGET" != "@@UNREADABLE@@" ] && in_rs "$(core_base "$TARGET")"; then RS_HERE=1; fi
  if [ "$prog" = "git" ] && [ -n "$sub" ] && { [ -n "$RS_HERE" ] || [ -n "$OTHER_REPO" ]; } && rs_change "$sub" "${rest[@]}"; then
    if [ -n "$RS_HERE" ]; then
      deny "読み込み元の clone の作業ツリー・HEAD・設定を変える git $sub" "$RS_HINT"
    fi
    deny "git $OTHER_REPO を付けた $sub（対象の Repository を確かに読めない）" "-C <道> で Repository を指してください。"
  fi
  # ---- 送り先を読まずに送る push（#594）----
  if [ "$prog" = "git" ]; then
    case "$sub" in
      send-pack|http-push) deny "送り先の Branch を読めない git $sub" "push は \`git push origin <作業 Branch>\` の形で流してください。" ;;
    esac
    # 組み込みでない子命令（git subtree など。 別名は上で解いた）の push
    if [ -n "$sub" ] && ! is_git_builtin "$sub"; then
      for a in "${rest[@]}"; do
        [ "$a" = "push" ] && deny "組み込みでない子命令の push (git $sub push)" "push は \`git push origin <作業 Branch>\` の形で流してください。"
      done
    fi
  fi
  joined=" ${rest[*]} "

  cur_branch() { git -C "$TARGET" symbolic-ref --quiet --short HEAD 2>/dev/null \
                   || git -C "$TARGET" rev-parse --abbrev-ref HEAD 2>/dev/null || echo ""; }
  upstream()   { git -C "$TARGET" rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' 2>/dev/null || echo ""; }

  if [ "$prog" = "git" ]; then
    # ---- Core の置き場（development-docs#1064。 上の「Core の置き場」）----
    CT="$(core_base "$TARGET")"   # Core の照らしに使う -C・cd の先（`~` を家の道として読む）
    case "$sub" in
      clone)
        # git clone [旗] <元> [<作る先>]。 値を取る旗は値を飛ばし、 読めない旗は、 元が Core なら止める
        src=""; dst=""; sep=""; unk=""; skip=0
        for a in "${rest[@]}"; do
          if [ "$skip" = "1" ]; then skip=0; continue; fi
          if [ "$skip" = "sep" ]; then sep="$a"; skip=0; continue; fi
          case "$a" in
            --separate-git-dir) skip=sep ;;
            --separate-git-dir=*) sep="${a#--separate-git-dir=}" ;;
            -o|--origin|-b|--branch|-u|--upload-pack|--reference|--reference-if-able|--depth|--shallow-since\
              |--shallow-exclude|-c|--config|--template|-j|--jobs|--filter|--server-option|--bundle-uri|--ref-format|--revision)
              skip=1 ;;
            --*=*) ;;
            -l|--local|--no-hardlinks|-s|--shared|--dissociate|-q|--quiet|-v|--verbose|--progress|-n|--no-checkout\
              |--bare|--mirror|--sparse|--single-branch|--no-single-branch|--no-tags|--tags|--recurse-submodules\
              |--shallow-submodules|--no-shallow-submodules|--remote-submodules|--no-remote-submodules\
              |--also-filter-submodules|--reject-shallow|--no-reject-shallow) ;;
            --) ;;
            -*) unk="$a" ;;
            *) if [ -z "$src" ]; then src="$a"; elif [ -z "$dst" ]; then dst="$a"; fi ;;
          esac
        done
        is_core=0
        if [ -n "$src" ]; then
          if core_url "$src"; then is_core=1
          else
            sp="${src#file://}"
            case "$sp" in
              *://*|*@*:*) ;;
              *) sp="$(place_of "$sp" "$CT")"
                 if [ -n "$sp" ] && [ -d "$sp" ] && repo_is_core "$sp"; then is_core=1; fi ;;
            esac
          fi
        fi
        if [ "$is_core" = "1" ]; then
          [ -z "$unk" ] || deny "読めない git clone の旗 ($unk) での Core の clone" "$CORE_HINT"
          [ -n "$dst" ] || dst="$(clone_default_dir "$src")"
          core_dest_check "Core の clone を作る (git clone)" "$(place_of "$dst" "$CT")"
          [ -z "$sep" ] || core_dest_check "Core の clone の .git を置く (git clone --separate-git-dir)" "$(place_of "$sep" "$CT")"
        fi ;;
      worktree)
        wsub="${rest[0]:-}"
        case "$wsub" in
          add|move)
            if [ -d "$CT" ] && repo_is_core "$CT"; then
              repo_in_core_home "$CT" \
                || deny "共通ルールの clone の隣の外にある Core の Repository での git worktree $wsub" "$CORE_HINT"
              # add: 1 つ目の位置の引数が作る先。 move: 2 つ目が動かす先
              pos=(); skip=0; unk=""
              for a in "${rest[@]:1}"; do
                if [ "$skip" = "1" ]; then skip=0; continue; fi
                case "$a" in
                  -b|-B|--reason) skip=1 ;;
                  --reason=*) ;;
                  -f|--force|--detach|--checkout|--no-checkout|--lock|--orphan|--track|--no-track|--guess-remote\
                    |--no-guess-remote|-q|--quiet|--relative-paths|--no-relative-paths) ;;
                  --) ;;
                  -*) unk="$a" ;;
                  *) pos+=("$a") ;;
                esac
              done
              [ -z "$unk" ] || deny "読めない git worktree の旗 ($unk) での Core の作業ツリー" "$CORE_HINT"
              if [ "$wsub" = "add" ]; then wp="${pos[0]:-}"; else wp="${pos[1]:-}"; fi
              core_dest_check "Core の作業ツリーを作る・動かす (git worktree $wsub)" "$(place_of "$wp" "$CT")"
            fi ;;
        esac ;;
      commit|merge|rebase|cherry-pick|revert|am|pull|push|fetch|remote)
        rsub=""
        if [ "$sub" = "remote" ]; then
          for a in "${rest[@]}"; do case "$a" in -*) ;; *) rsub="$a"; break ;; esac; done
        fi
        if [ "$sub" != "remote" ] || [ "$rsub" = "update" ]; then
          if [ -d "$CT" ] && repo_is_core "$CT" && ! repo_in_core_home "$CT"; then
            deny "共通ルールの clone の隣の外にある Core の Repository での git $sub" "$CORE_HINT"
          fi
        fi
        if [ "$sub" = "push" ]; then
          for a in "${rest[@]}"; do
            if core_url "$a" && ! { [ -d "$CT" ] && repo_in_core_home "$CT"; }; then
              deny "共通ルールの clone の隣の外から Core の Repository への push" "$CORE_HINT"
            fi
          done
        fi ;;
    esac
    case "$sub" in
      commit|merge|rebase|cherry-pick|revert|am)
        # 枝の外（HEAD）と Repository の外は、 Branch を動かさないので通す（push の先で見る）
        b="$(cur_branch)"
        if [ -n "$b" ] && [ "$b" != "HEAD" ] && ! is_work "$b"; then
          deny "作業 Branch でない '$b' の上での $sub" "対象: $TARGET"
        fi
        # `rebase <upstream> <branch>`（--root では `rebase --root <branch>`）は <branch> に切り替えて書き換える（#472）
        if [ "$sub" = "rebase" ]; then
          rb_pos=(); rb_skip=0; rb_root=0
          for a in "${rest[@]}"; do
            if [ "$rb_skip" = "1" ]; then rb_skip=0; continue; fi
            case "$a" in
              --onto|-s|--strategy|-X|--strategy-option|-x|--exec|-C) rb_skip=1 ;;
              --root) rb_root=1 ;;
              -*) ;;
              *) rb_pos+=("$a") ;;
            esac
          done
          if [ "$rb_root" = "1" ]; then rb_b="${rb_pos[0]:-}"; else rb_b="${rb_pos[1]:-}"; fi
          if [ -n "$rb_b" ] && ! is_work "${rb_b#refs/heads/}"; then
            deny "作業 Branch でない '$rb_b' を書き換える rebase" "対象: $TARGET"
          fi
        fi ;;
      push)
        # force / 全体上書き / 削除 は refspec を問わず拒否
        for a in "${rest[@]}"; do
          case "$a" in
            --force|--force=*|--force-with-lease|--force-with-lease=*|--force-if-includes|--mirror|--all|--branches|--prune)
              deny "force push または一括上書き ($a)" "対象: $TARGET" ;;
            -*f*) case "$a" in --*) ;; *) deny "force push ($a)" "対象: $TARGET" ;; esac ;;
            --delete|-d) DEL=1 ;;
            +*) deny "force push (refspec の先頭 +: $a)" "対象: $TARGET" ;;
          esac
        done
        # 旗の略（--m・--mirr・--al・--pru・--forc・--force-w など）も止める。
        # git は紛れの無い長い旗の略を受け付ける。 --mirror の略は全部のタグも送る
        for a in "${rest[@]}"; do
          case "$a" in
            --*)
              nm="${a%%=*}"
              if prefix_of "$nm" --mirror 3 || prefix_of "$nm" --all 4 || prefix_of "$nm" --prune 5 \
                 || prefix_of "$nm" --branches 4 \
                 || prefix_of "$nm" --force 5 || prefix_of "$nm" --force-with-lease 9 \
                 || prefix_of "$nm" --force-if-includes 9; then
                deny "force push または一括上書き ($a)" "対象: $TARGET"
              fi ;;
          esac
        done
        # ---- タグの push・削除は人が行う（Product Release のタグ）----
        #   名前だけの refspec は、 手元のタグを指していれば止める。 削除で、
        #   版のタグの形（v の後に数字）のものは、 手元に無くても止める。
        #   旗の略（--tag・--follow・--del など）と、 refspec の短い形
        #   （tags/<名前>・:tags/<名前>）も見る。 削除で、 版のタグの形
        #   （v数字.数字…・<接頭辞>/v数字.数字…・archive/…）のものは、
        #   手元に無くても止める。
        tag_del=0
        for a in "${rest[@]}"; do
          case "$a" in
            --*)
              if prefix_of "$a" --tags 4 || prefix_of "$a" --follow-tags 5; then
                deny "タグの push ($a)" "$TAG_HINT_KEEP"
              fi
              if prefix_of "$a" --delete 4; then tag_del=1; fi ;;
            -*d*) tag_del=1 ;;
          esac
        done
        for a in "${rest[@]}"; do
          case "$a" in -*|*://*|git@*) continue ;; esac
          tsrc="${a%%:*}"; tdst="${a##*:}"; tsrc="${tsrc#+}"; tdst="${tdst#+}"
          for n in "$tsrc" "$tdst"; do
            [ -n "$n" ] || continue
            case "$n" in
              refs/tags/*|tags/*) deny "タグの push・削除 ($n)" "$TAG_HINT_KEEP" ;;
              # ワイルドカードの refspec（refs/*:refs/* など）は、 手元のタグや保護 Branch も送る
              *'*'*) deny "ワイルドカードの refspec の push ($n)" "$TAG_HINT_KEEP" ;;
            esac
            if git -C "$TARGET" show-ref --verify --quiet "refs/tags/$n" 2>/dev/null; then
              deny "タグの push・削除 ($n)" "$TAG_HINT_KEEP"
            fi
          done
          is_del="$tag_del"
          case "$a" in :*) is_del=1 ;; esac
          if [ "$is_del" = "1" ]; then
            case "$tdst" in
              v[0-9]*.[0-9]*|*/v[0-9]*.[0-9]*|archive/*)
                deny "タグの削除 ($tdst)" "$TAG_HINT_KEEP" ;;
            esac
          fi
        done
        # 送り先の Branch が作業 Branch の形か（refs/heads/・src:dst・:dst の削除・HEAD も見る）。
        # 引数の並びは `git push [<送り先>] [<refspec>...]`。 1 つ目の位置の引数は送り先
        # （remote の名前か URL）で、 Branch と取り違えない。 --repo を付けたときも git は 1 つ目を
        # 送り先と読むが、 ここでは念のため全部を refspec として見る（多めに止める側に倒す）。
        # 値を取る旗（-o・--push-option・--receive-pack・--exec・--repo）の値は飛ばす
        pos=(); skip=0; repo_given=0
        for a in "${rest[@]}"; do
          if [ "$skip" = "1" ]; then skip=0; continue; fi
          case "$a" in
            -o|--push-option|--receive-pack|--exec) skip=1; continue ;;
            --repo) skip=1; repo_given=1; continue ;;
            --repo=*) repo_given=1; continue ;;
            -*) continue ;;
          esac
          pos+=("$a")
        done
        if [ "$repo_given" = "1" ]; then refspecs=("${pos[@]}"); else refspecs=("${pos[@]:1}"); fi
        # 同じ文の前の命令が今の Branch を切り替えうるときは、 今の Branch を送る push（送り先を書かない・HEAD・@）を
        # 止める（#472）
        if [ "$MODE" = "joined" ] && [ "$SWITCHED" = "1" ]; then
          [ "${#refspecs[@]}" -gt 0 ] || deny "Branch を切り替えうる命令の後の、 送り先を書かない push" "$SW_HINT"
          for a in "${refspecs[@]}"; do
            case "${a#+}" in
              HEAD|@) deny "Branch を切り替えうる命令の後の、 今の Branch を送る push ($a)" "$SW_HINT" ;;
            esac
          done
        fi
        del_flag=0
        if [ "${DEL:-0}" = "1" ] || [ "$tag_del" = "1" ]; then del_flag=1; fi
        for a in "${refspecs[@]}"; do
          r="${a#+}"
          case "$r" in
            *:*) src="${r%%:*}"; dst="${r#*:}"
                 case "$dst" in HEAD|@|refs/heads/HEAD) deny "送り先に HEAD という名前の Branch（$a）" "対象: $TARGET" ;; esac ;;
            *) src="$r"; dst="$r"
               case "$dst" in
                 HEAD|@)
                   # --delete HEAD は、 相手の refs/heads/HEAD を消す（今の Branch ではない）
                   if [ "$del_flag" = "1" ]; then deny "HEAD という名前の Branch の削除（$a）" "対象: $TARGET"; fi
                   dst="$(cur_branch)" ;;
               esac ;;
          esac
          case "$dst" in
            refs/heads/*) dst="${dst#refs/heads/}" ;;
            refs/*) deny "Branch でない ref への push ($dst)" "対象: $TARGET / 指定: $a" ;;
          esac
          # Branch の名前に書けない字（空白・制御文字・~^:?*[\・..・@{）を含む先は、 作業 Branch の形に
          # 見えても通さない（引用の切れ端などを Branch の名前と読み違えたとき）
          case "$dst" in
            *[[:space:][:cntrl:]~^:?*[\\]*|*..*|*@\{*)
              deny "push の先が Branch の名前に書けない字を含む（$a）" "対象: $TARGET" ;;
          esac
          if [ -z "$dst" ] || [ "$dst" = "HEAD" ]; then
            deny "push の先の Branch が分からない（$a）" "対象: $TARGET"
          fi
          if ! is_work "$dst"; then
            if [ "$del_flag" = "1" ] || [ -z "$src" ]; then
              deny "作業 Branch でない '$dst' の削除" "対象: $TARGET"
            fi
            deny "作業 Branch でない '$dst' への push" "対象: $TARGET / 指定: $a"
          fi
        done
        # refspec を明示していない場合は現在の Branch と upstream を見る
        if [ "${#refspecs[@]}" = "0" ]; then
          pd="$(git -C "$TARGET" config --get push.default 2>/dev/null || true)"
          case "$pd" in
            ""|simple|current|upstream) ;;
            *) deny "設定で送り先が決まる push（push.default=$pd）" "対象: $TARGET" ;;
          esac
          if git -C "$TARGET" config --get-regexp '^remote\..*\.push$' >/dev/null 2>&1; then
            deny "設定で送り先が決まる push（remote.<名前>.push）" "対象: $TARGET"
          fi
          c="$(cur_branch)"; u="$(upstream)"; ub=""
          # 送り先の Branch は設定（branch.<名前>.merge）から読む。 追跡用の ref が無くても飛ばさない
          um="$(git -C "$TARGET" config --get "branch.$c.merge" 2>/dev/null || true)"
          if [ -n "$um" ]; then ub="${um#refs/heads/}"; u="${u:-$um}"; else ub="${u#*/}"; fi
          if [ -z "$c" ] || [ "$c" = "HEAD" ] || ! is_work "$c" || { [ -n "$u" ] && ! is_work "$ub"; }; then
            deny "作業 Branch でない Branch への push" "対象: $TARGET / 現在: ${c:-不明} / upstream: ${u:-未設定}"
          fi
        fi ;;
      tag)
        # ---- タグは人が打つ（Product Release のタグ）----
        #   名前を付けてよいのは、 一覧（-l / --list / -n / --contains /
        #   --no-contains / --points-at / --merged / --no-merged）と、 確かめ
        #   （-v / --verify）のときだけ。 並べ方・形の旗（--sort / --format / -i /
        #   --column / --color / --omit-empty）は一覧にしないので、 名前と並べると
        #   git はタグを作る。 作る・消す・付け替える旗と、 知らない旗は止める。
        tag_list=0; tag_write=""; tag_pos=0; skip_next=0
        for a in "${rest[@]}"; do
          if [ "$skip_next" = "1" ]; then skip_next=0; continue; fi
          case "$a" in
            -l|--list|-v|--verify|-n|-n[0-9]*|--contains=*|--no-contains=*|--points-at=*|--merged=*|--no-merged=*)
              tag_list=1 ;;
            --contains|--no-contains|--points-at|--merged|--no-merged)
              tag_list=1; skip_next=1 ;;
            --sort=*|--format=*|--column|--column=*|--no-column|--color|--color=*|--no-color|-i|--ignore-case|--omit-empty)
              ;;
            --sort|--format)
              skip_next=1 ;;
            --) ;;
            --*) tag_write="$a" ;;
            -*)
              case "$a" in
                *[asumFfde]*) tag_write="$a" ;;
                *[lvn]*) tag_list=1 ;;
                *) tag_write="$a" ;;
              esac ;;
            *) tag_pos=$((tag_pos+1)) ;;
          esac
        done
        if [ -n "$tag_write" ]; then
          case "$tag_write" in
            --delete|--force|-*[df]*) deny "タグの削除・付け替え (git tag $tag_write)" "$TAG_HINT_KEEP" ;;
            *) deny "タグの作成 (git tag $tag_write)" "$TAG_HINT_NEW" ;;
          esac
        fi
        if [ "$tag_pos" -gt 0 ] && [ "$tag_list" = "0" ]; then
          deny "タグの作成 (git tag <名前>)" "$TAG_HINT_NEW"
        fi ;;
      update-ref)
        # 大文字と小文字を区別しない機械（Windows・macOS）では refs/HEADS/main も main を指す
        lj="$(printf '%s' "$joined" | tr '[:upper:]' '[:lower:]')"
        case "$lj" in
          *refs/tags/*) deny "タグの付け替え・削除 (git update-ref)" "$TAG_HINT_KEEP" ;;
        esac
        for a in "${rest[@]}"; do
          # git は --s・--st の短い略も --stdin として受け付ける
          if prefix_of "$a" --stdin 3; then deny "まとめての付け替え (git update-ref $a)" "対象: $TARGET"; fi
        done
        # 1 つ目の位置の引数が、 付け替える ref（-m の値は飛ばす）
        ref=""; skip=0
        for a in "${rest[@]}"; do
          if [ "$skip" = "1" ]; then skip=0; continue; fi
          case "$a" in -m) skip=1; continue ;; -*) continue ;; esac
          ref="$a"; break
        done
        lr="$(printf '%s' "$ref" | tr '[:upper:]' '[:lower:]')"
        case "$lr" in
          refs/heads/*) is_work "${ref:11}" || deny "作業 Branch でない '${ref:11}' の付け替え (git update-ref)" "対象: $TARGET" ;;
          refs/remotes/*) deny "追跡用の ref の付け替え (git update-ref refs/remotes/…)" "対象: $TARGET" ;;
          ""|refs/*) ;;
          *) is_work "$ref" || deny "作業 Branch でない '$ref' の付け替え (git update-ref)" "対象: $TARGET" ;;
        esac ;;
      branch)
        # 付け替え（-f）・名前の変更と写し（-m・-c）・削除（-d）だけを見る。 一覧などは通す
        mode=""
        for a in "${rest[@]}"; do
          case "$a" in
            -f|--force) [ -n "$mode" ] || mode=force ;;
            -d|-D|--delete) mode=del ;;
            -m|-M|--move|-c|-C|--copy) [ "$mode" = del ] || mode=move ;;
            --*)
              # git は紛れの無い長い旗の略を受け付ける（--del・--mov・--cop・--forc など）
              nm="${a%%=*}"
              if prefix_of "$nm" --delete 3; then mode=del
              elif prefix_of "$nm" --move 4 || prefix_of "$nm" --copy 5; then [ "$mode" = del ] || mode=move
              elif prefix_of "$nm" --force 6; then [ -n "$mode" ] || mode=force
              fi ;;
            -*) case "$a" in *[dD]*) mode=del ;; *[mMcC]*) mode=move ;; *f*) [ -n "$mode" ] || mode=force ;; esac ;;
          esac
        done
        if [ -n "$mode" ]; then
          names=()
          for a in "${rest[@]}"; do case "$a" in -*) ;; *) names+=("$a") ;; esac; done
          [ "$mode" = "force" ] && names=("${names[@]:0:1}")   # -f の 2 つ目は始まりの点
          if [ "$mode" = "move" ] && [ "${#names[@]}" = "1" ]; then
            # 引数 1 つの -m・-c は、 今の Branch の名前を変える・写す
            b="$(cur_branch)"
            if [ -n "$b" ] && [ "$b" != "HEAD" ] && ! is_work "$b"; then
              deny "作業 Branch でない '$b' の名前の変更 (git branch)" "対象: $TARGET"
            fi
          fi
          for n in "${names[@]}"; do
            n="${n#refs/heads/}"
            is_work "$n" || deny "作業 Branch でない '$n' の付け替え・削除 (git branch)" "対象: $TARGET"
          done
        fi ;;
    esac
  fi

  if [ "$prog" = "gh" ]; then
    # 命令の語（cobra と同じく、 子命令の前と間の旗を値ごと飛ばす。 `=` の無い長い旗と 2 字の短い旗は、 -h・--help・
    # --version のほかは次の語を値と見る。 `--` の後は命令の語でない。 #594 の G-1）。 g1・g2・g3 が命令の語、
    # GR1・GR2 がそれぞれ g1・g2 の後ろの引数
    GHC=(); GHX=(); ghs=0; j=0
    for a in "${ARGS[@]}"; do
      j=$((j+1))
      if [ "$ghs" = "1" ]; then ghs=0; continue; fi
      case "$a" in
        --) break ;;
        -h|--help|--version|--*=*) ;;
        --*|-?) ghs=1 ;;
        -*) ;;
        *) GHC+=("$a"); GHX+=("$j") ;;
      esac
    done
    g1="${GHC[0]:-}"; g2="${GHC[1]:-}"; g3="${GHC[2]:-}"
    GR1=("${ARGS[@]:${GHX[0]:-${#ARGS[@]}}}")
    GR2=("${ARGS[@]:${GHX[1]:-${#ARGS[@]}}}")
    sub="$g1"; rest=("${GR1[@]}"); joined=" ${ARGS[*]} "
    # 保護の迂回（--admin。 `--admin=true` の形も）は、 命令の語によらず止める
    for a in "${ARGS[@]}"; do
      case "$a" in --admin|--admin=*) [ "$g1" != "pr" ] || deny "gh pr merge --admin による保護の迂回" "" ;; esac
    done
    # 読み込み元の clone の Branch を切り替える（#594 の G-2）
    if [ -n "$RS_HERE" ]; then
      case "$g1 $g2" in
        "pr checkout"|"pr co"|"repo sync"|co\ *|"co")
          deny "読み込み元の clone の作業ツリー・HEAD を変える gh $g1 $g2" "$RS_HINT" ;;
        "issue develop")
          for a in "${ARGS[@]}"; do case "$a" in -c|--checkout) deny "読み込み元の clone の作業ツリー・HEAD を変える gh issue develop $a" "$RS_HINT" ;; esac; done ;;
      esac
      case " $GH_TOP_LIST " in *" $g1 "*) ;; *) [ -z "$g1" ] || deny "読み込み元の clone での gh の別名・拡張 ($g1)" "$RS_HINT" ;; esac
    fi
    case "$sub" in
      alias)
        case "$g2" in set|import) deny "gh alias $g2 による gh の命令の名前の書き換え" "gh の別名を作らず、 命令を書き下してください。" ;; esac ;;
      api)
        for a in "${rest[@]}"; do
          case "$a" in
            -X*|--method*|-f*|-F*|--field*|--raw-field*|--input*)
              deny "gh api による書き込み ($a)" \
                   "Repository の内容や設定を API で直接変更しないでください。" ;;
            --*) ;;
            -*)
              # 短い旗のまとまり（-iXPOST など）の頭の英字に X・f・F があれば止める
              lead="${a#-}"; lead="${lead%%[!A-Za-z]*}"
              case "$lead" in
                *[XfF]*) deny "gh api による書き込み ($a)" \
                           "Repository の内容や設定を API で直接変更しないでください。" ;;
              esac ;;
          esac
        done
        # mutation の語は、 GraphQL の呼び出し（引数に graphql の語がある）か、 引数を読みきれない形（展開・置き換え・
        # 引用・逃がし・% の符号・glob と、 元の文の {owner}・{repo}・{branch} でない { }）のときだけ見る。 REST の
        # 読み出しの道の中の同じ綴りの語では止めない（#420）
        case "$joined" in
          *mutation*)
            lj="$(printf '%s' "$joined" | tr '[:upper:]' '[:lower:]')"
            lr="$(printf '%s' "$CMD" | tr '[:upper:]' '[:lower:]')"
            lr="${lr//\{owner\}/}"; lr="${lr//\{repo\}/}"; lr="${lr//\{branch\}/}"
            case "$lj" in
              *graphql*|*[\$\`\'\"\\%*?[]*) deny "gh api graphql の mutation" "" ;;
            esac
            case "$lr" in
              *[{}]*) deny "gh api graphql の mutation（元の文に { } がある）" "" ;;
            esac ;;
        esac ;;
      repo)
        # ---- Core の置き場（development-docs#1064）: gh repo clone <repo> [<作る先>] [-- <git の旗>] ----
        if [ "$g2" = "clone" ]; then
          CT="$(core_base "$TARGET")"
          src=""; dst=""; skip=0
          for a in "${GR2[@]}"; do
            if [ "$skip" = "1" ]; then skip=0; continue; fi
            case "$a" in
              --) break ;;
              -u|--upstream-remote-name) skip=1 ;;
              -*) ;;
              *) if [ -z "$src" ]; then src="$a"; elif [ -z "$dst" ]; then dst="$a"; fi ;;
            esac
          done
          if [ -n "$src" ] && core_url "$src"; then
            [ -n "$dst" ] || dst="$(clone_default_dir "$src")"
            core_dest_check "Core の clone を作る (gh repo clone)" "$(place_of "$dst" "$CT")"
          fi
        fi
        case "$g2" in
          edit|delete|archive|rename|set-default|unarchive)
            deny "gh repo $g2 による Repository 設定の変更" \
                 "Visibility やアーカイブの変更は人が行ってください。" ;;
          # Repository を作る・fork するのは人（#472。 Public の境と Organization の外への写しを変えうる）
          create|new|fork)
            deny "gh repo $g2 による Repository の作成" \
                 "Repository を作る・fork するのは人が行ってください。" ;;
          # Repository の鍵（deploy-key）と自動のリンク（autolink）の変更も、 設定の変更と同じく人が行う
          deploy-key|autolink)
            case "$g3" in
              list|ls|view|"") ;;
              *) deny "gh repo $g2 $g3 による Repository 設定の変更" \
                      "Repository の鍵と設定の変更は人が行ってください。" ;;
            esac ;;
          # 引数で名指しした Repository の同期は、 GitHub の上の Branch を書き換える。 手元の clone の同期
          # （引数の無い形）は git pull と同じなので通す
          sync)
            sskip=0
            for a in "${GR2[@]}"; do
              if [ "$sskip" = "1" ]; then sskip=0; continue; fi
              case "$a" in
                -b|--branch|-s|--source|-R|--repo) sskip=1 ;;
                -*) ;;
                *) deny "gh repo sync による GitHub の上の Repository の同期 ($a)" \
                        "GitHub の上の Branch は Pull Request で変えてください。" ;;
              esac
            done ;;
        esac ;;
      secret|variable|ruleset)
        deny "gh $sub による設定の変更" "" ;;
      release)
        # 子命令の前と間に -R / --repo を置く形（上の命令の語の読み方）と、 作成の別名（new）も見る
        case "$g2" in
          create|new|delete|delete-asset|edit|upload) deny "gh release $g2" "$RELEASE_HINT" ;;
        esac ;;
      workflow)
        case "$g2" in
          run|enable|disable) deny "gh workflow $g2" "" ;;
        esac ;;
      pr)
        # GitHub Actions の check の結果では merge を止めない（2026-10-19 の人の判断）。
        #   Actions は merge の前提ではない（動かないときもある）。 merge の条件
        #   （exact head・Required Verification・Reviewer）は決まりで守る。 ここでは、 保護の迂回（--admin。 上）と、
        #   head を固定しない merge（`--match-head-commit` が無い。 #594 の G-5）を止める
        if [ "$g2" = "merge" ]; then
          pinned=0; mprev=""
          for a in "${ARGS[@]}"; do
            case "$a" in
              --disable-auto) pinned=1 ;;
              --match-head-commit=?*) pinned=1 ;;
            esac
            if [ "$mprev" = "--match-head-commit" ] && [ -n "$a" ]; then pinned=1; fi
            mprev="$a"
          done
          [ "$pinned" = "1" ] || deny "head を固定しない gh pr merge（--match-head-commit が無い）" \
            "merge は、 Required Verification が PASS した head を \`--match-head-commit <40 桁の head>\` で固定して流してください（Merge の門）。"
        fi
        ;;
    esac
  fi
}

# 読めない形（包み・括弧の中の命令・命令の置換・管・&・||・制御の語・複数の行など）の中の書き込みは、 場所を
# 読み解かずに止める（#472。 2026-12-15 の人の決定 2-A）
if [ "$SEG_CX" = "1" ] && [ "$SEG_WR" = "1" ]; then
  deny "読めない形の命令の中の git・gh の書き込み（包み・括弧・置換・管・複数の行などを含む）" \
       "書き込みは、 包みや括弧を使わない単純な形（cd と && でつないだ並び）で、 別の命令に分けて流してください。"
fi

# cd で移動した先を追う（`cd X && git push` に効かせる）
CWD_OVERRIDE=""
k=0
JT=""
while IFS= read -r line; do
  k=$((k+1))
  [ -n "$line" ] || continue
  IFS=$'\x1f' read -r -a TOK <<< "$line"
  prog="${TOK[0]:-}"

  if [ "$k" -gt "$SEG_NRAW" ]; then
    # 上の読み方の行: 場所の行（@@AT@@）の次に、 その場所の git・gh の行が来る
    if [ "$prog" = "@@AT@@" ]; then
      JT="${TOK[1]:-}"
      JSW="${TOK[2]:-}"
      case "$JSW" in 0|1) ;; *) deny "命令を読めない（場所の行）" "" ;; esac
      continue
    fi
    case "$prog" in
      git|gh) [ -n "$JT" ] || deny "命令を読めない（場所の無い行）" ""
              check_seg "$JT" joined "$JSW"
              JT="" ;;
      *) deny "命令を読めない（知らない行）" "" ;;
    esac
    continue
  fi

  if [ "$prog" = "@@CD_MAX@@" ]; then
    deny "cd の先を決められない git が多すぎる（調べる場所の数の上限を超えた）" "命令を分けてください。"
  fi
  # ---- cd の追跡 ----
  if [ "$prog" = "cd" ] && [ -n "${TOK[1]:-}" ]; then
    CWD_OVERRIDE="${TOK[1]}"
    continue
  fi

  case "$prog" in
    git) ;;
    gh)  ;;
    *) continue ;;
  esac
  check_seg "${CWD_OVERRIDE:-.}" raw 0
done <<< "$SEG_BODY"

exit 0
