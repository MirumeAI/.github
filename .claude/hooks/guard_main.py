#!/usr/bin/env python3
"""MirumeAI のガードの主（MirumeAI/.github#597）。

入口の `.claude/hooks/guard-main.sh` が `python3 -I -X utf8 <この script> -` で流す。 標準入力で Claude Code の
PreToolUse の JSON を受け、 標準出力の 1 行目に `@@GUARD@@ALLOW`（通す）か `@@GUARD@@DENY`（拒否。 2 行目から理由）を
書く。 入口は、 この 2 つの形のほか（python3 が落ちた・何も出さない・途中で落ちた）をすべて拒否にする。

**設計の前提: ここは「うっかり」を止める壁であって、 敵対的な回避を完全に塞ぐものではない。** ターミナルから直接
叩けば素通りする。 それでも、 書き方を少し変えただけで抜けることは無いようにする。

作り（段 4 の決めること 11-a。 MirumeAI/development-docs#1253）:
  1. 1 つの読み手（Lex）: 命令の文を bash と同じ形で読む（引用・逃がし・heredoc・向け先・管・`;`・`&&`・`||`・括弧・
     置換）。 heredoc の本文は、 それを読む命令に結び付ける。 bash と読み方を合わせきれない形（閉じない引用・読めない
     終わりの印・語の後ろの `(` など）は「読めない形」として止める
  2. 1 つの書き込みの見分けの表（git_cls・gh_cls）: git・gh の命令を「書く・読む」に分ける。 知らない子命令（組み込み
     でない子命令・別名・拡張）は書き込みと見る。 読めない語は、 子命令や旗の形を変えうる所にあれば書き込みと見る
  3. 方針: 場所（作業 Branch か・読み込み元の clone か・Core の置き場か）と見分けの結果から、 止めるかを決める
     （check_git・check_gh・scan_effective）。 読めない形（包み・括弧・置換・管・&・||・制御の語・複数の行など）の中に
     書き込みがあれば、 場所を読み解かずに止める（#472。 2026-12-15 の人の決定 2-A）

守る物（今までのガードと同じ。 段 1 の .github #596 の G-1〜G-5 を含む）:
  - 作業 Branch（`feature/`・`fix/`・`experiment/` で始まる名前）でない Branch への commit・push・付け替え・削除
    （development-docs #220）
  - Product Release のタグ（人が打つ）・GitHub Release・Repository の設定・gh api の書き込み・head を固定しない merge・
    gist への書き出し（読む形の list・view のほか。 #481 の決定 481-3-a）
  - Core の置き場（development-docs#1064）・読み込み元の clone（#594 の G-2。 その作業ツリーの中のファイルへの Edit・Write と
    shell の書き込みも。 利用者の選択 10-a）・効いているガードと設定（G-3）・外から渡す git の設定（G-4）・門の印の行（G-5）・
    案件のフォルダの versions.dev.yaml（#574）
  - 引用しない変数のある git・gh（段 4 の決めること 12-a。 空白で割れて別の子命令や旗になりうるので「引用で囲む」と
    知らせる。 引用した変数は 1 語なので、 読むだけの命令なら通す）
  - gh api は、 REST は旗（-X・--method・-f・-F・--field・--raw-field・--input）で、 graphql は query の中の
    mutation の語で書き込みと見る（段 4 の決めること 13-a。 道に mutation の綴りを含む読み出しは止めない）

判断できないとき（読めない形・内部の失敗）は拒否する。 標準の module だけを使う（-I で起動するので、 作業の場所の
module と PYTHON* の環境変数を読まない）。
"""
import ast
import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import sys

OUT_ALLOW = '@@GUARD@@ALLOW'
OUT_DENY = '@@GUARD@@DENY'
FOOTER = 'Issue 番号付きの作業 Branch を作り、 Pull Request 経由で変更してください。'

HOME = os.environ.get('HOME', '')
CPD = os.environ.get('CLAUDE_PROJECT_DIR', '')


class Deny(Exception):
    """拒否する（why は理由、 hint は直し方）"""

    def __init__(self, why, hint=''):
        super().__init__(why)
        self.why, self.hint = why, hint


class Unreadable(Exception):
    """bash と同じに読めない形（閉じない引用・括弧・読めない heredoc の印など）"""


# ------------------------------------------------------------------ 文言
TAG_HINT_NEW = ('新しい Product Release のタグは、 Core の maintainer（人）が自分のターミナルで打ちます。 Agent は命令の案と'
                '確かめだけを出してください。')
TAG_HINT_KEEP = ('タグは消さない・動かさない（LEGACY を含む）。 Agent は、 タグの push・削除・付け替えの命令も、 その案も'
                 '出しません。')
RELEASE_HINT = ('GitHub Release を作って配布物を載せるのは、 タグと同じく Core の maintainer（人）だけです。 Agent は命令の案と'
                '確かめまでで、 載せるときは、 載せる写しを作る道具（MirumeAI/.github の scripts/ci/release_bundle.py の stage）が'
                '出す `gh release create` の命令の案と写し・ノートを人に渡し、 人が自分のターミナルで流します。 載せた物は、 人も'
                '差し替えない・消さない（決まりは MirumeAI/development-docs の release_and_deployment.md の「Release の配布物」。 '
                '#621）。 Release を読む・取る命令（list・view・download）は止めません。')
CORE_HINT = ('Core を変えるのはプラットフォームのセッションだけです（MirumeAI/development-docs#1064）。 Core の不具合は Core の '
             'Issue に、 足りない差し込みの口は development-docs の改善依頼に書き、 プラットフォームのセッションに知らせて'
             'ください。 プラットフォームのセッションは、 共通ルールの clone の隣（家の下の MirumeAI/）で作業してください。')
RS_HINT = ('読み込み元の clone（家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定のフックが指すガードの '
           'clone）は main のまま変えず、 `git -C <道> pull --ff-only` だけで最新にします（個人の設定のフックがこの clone の'
           'ガードを流し、 共通ルールもここから読むため）。 直すときは、 その clone の中で '
           '`python3 ~/.claude/scripts/work-setup.py worktree <Issue 番号> <feature|fix|experiment> <短い説明>` で Issue ごとの'
           '作業ツリーを作り、 そこで直して Pull Request にしてください。')
FIND_HINT = ('find の根（探す道）を変数や置換で書かず、 道を書き下してください（`find /home/<名前>/<dir> -name __pycache__ '
             '-type d -prune -exec rm -rf {} +`）。 いくつかの dir で消すときは、 dir ごとに道を書き下した別の Bash に分けて'
             '流してください（2026-12-23 の利用者の決定 28-a）。')
GUARD_HINT = ('効いているガードと設定（家の .claude/、 読み込み元の clone・いまのセッションの project・作業 Branch でない '
              'checkout の .claude/settings*.json と .claude/hooks/）は、 shell の命令でも書き換えません。 ガードの変更は '
              'MirumeAI/.github の Pull Request で案を出し（案は作業 Branch の作業ツリーの写しへ）、 人の承認と merge の後に'
              '正本から写して同期してください。')
CFG_HINT = ('git の設定を命令の外から渡さず（GIT_CONFIG_*・HOME・XDG_CONFIG_HOME・-c include.*・-c branch.<名前>.merge・'
            '--config-env など）、 書き込みは子命令と送り先を書き下して流してください。')
HV_HINT = ('人の判断・人の確認の記録の行（Human Verification・Human Adjudication の印で始まる行）は、 人が自分で書きます。 '
           'Agent は GitHub のどこにも書きません（文案は人に直接渡す）。')
SW_HINT = 'Branch を切り替える命令と書き込みは、 別の命令に分けて流してください。'
CX_HINT = '書き込みは、 包みや括弧を使わない単純な形（cd と && でつないだ並び）で、 別の命令に分けて流してください。'
QUOTE_HINT = ('引用しない変数・置換・{a,b} は空白で割れて、 別の子命令や旗になりえます。 "$d" のように二重引用で囲んで'
              'ください（段 4 の決めること 12-a）。')
PUSH_HINT = 'push は `git push origin <作業 Branch>` の形で流してください。'
UHEAD_HINT = ('命令の名前（頭の語）を変数や置換で書かず、 道を書き下してください（`"$V/bin/python"` のように最後の部分を字で'
              '書けば、 その名前で読みます）。 for などで命令を替えて流すときは、 命令ごとに別の Bash に分け、 包みや括弧を'
              '使わない単純な形（cd と && でつないだ並び）で流してください（決定 23-2-a）。')
API_HINT = 'Repository の内容や設定を API で直接変更しないでください。'
GIST_HINT = ('gist（公開の物を含む）へ書き出さないでください。 gist を読む形（`gh gist list`・`gh gist view`）は通します'
             '（MirumeAI/.github#481 の利用者の決定 481-3-a）。')
SUBW_HINT = ('git・gh の子命令（push・merge など）を変数や置換で書かず、 字で書き下してください（for などで命令を替えて流す'
             'ときは、 命令ごとに別の Bash に分けてください）。')
RECORD_HINT = ('Issue・ラベル・Project を消す・ほかの Repository へ移す操作は、 門が引く決定の記録を失うので、 人が自分で'
               '行ってください（Agent は命令の案と理由だけを出します。 MirumeAI/.github#770）。')
TOKEN_HINT = ('資格情報（token）を命令の出力に出さないでください（会話の記録に残ります）。 gh の認証の状態は '
              '`gh auth status`（token を出さない形）で確かめてください（MirumeAI/.github#770）。')
EXT_HINT = ('gh の拡張は、 外の Repository のコードを手元で流すので、 入れるのは人が行ってください（入れてある拡張を見る '
            '`gh extension list` は止めません。 MirumeAI/.github#770）。')


def is_work(b):
    """作業 Branch の形か（`feature/`・`fix/`・`experiment/` の後に 1 字以上）。 これ以外の Branch は守る"""
    return bool(re.match(r'(?:feature|fix|experiment)/.', b or '', re.S))


def prefix_of(a, full, n):
    """a が full の略（n 文字以上の頭）か。 git は紛れの無い長い旗の略を受け付ける（--tag・--del など）"""
    return len(a) >= n and full.startswith(a)


# ------------------------------------------------- ファイル編集の保護（Edit・Write・MultiEdit・NotebookEdit）
def check_file(ti):
    """Claude の Edit・Write で、 ガード（.claude/hooks/）と settings.json・settings.local.json を書き換えさせない。
    settings.local.json に disableAllHooks を書くと個人設定のガードまで止まるため、 同じく守る。 道は照らす前に正規化
    する（区切り・逆斜線・「.」「..」・大文字小文字・各部分の末尾の空白と点。 Windows は末尾の空白と点を落として同じ
    ファイルにする）。 案件のフォルダの versions.dev.yaml も書かせない（#574）"""
    p = raw = str(ti.get('file_path') or ti.get('notebook_path') or '')
    if p:
        p = posixpath.normpath(p.replace('\\', '/')).lower()
        p = '/'.join(x.rstrip(' .') or x for x in p.split('/'))
    # **案件のフォルダに versions.dev.yaml を書かせない**（MirumeAI/development-docs#1209 の決定 4-a と 1-a。 #574）。
    # 家の下の MirumeAI/ と試しの置き場（~/.cache/mirumeai/try/）の下は通す（実の道で比べる）。 同じ場所の
    # versions.yaml が core_set: machine_vision の行を持てば通す（マシンビジョンの実機 PC の例外）。 家の道が
    # 分からないときは止める。 shell の命令で作る形は見分けない（決まりの「止められない物」）
    if p and p.rsplit('/', 1)[-1] == 'versions.dev.yaml':
        ok = False
        if HOME:
            real = os.path.realpath(os.path.abspath(os.path.expanduser(raw.replace('\\', '/'))))
            tops = (os.path.join(HOME, 'MirumeAI'), os.path.join(HOME, '.cache', 'mirumeai', 'try'))
            if any(real.startswith(os.path.realpath(t).rstrip('/') + '/') for t in tops):
                ok = True
            else:
                try:
                    with open(os.path.join(os.path.dirname(real), 'versions.yaml'), encoding='utf-8') as f:
                        ok = any(re.fullmatch(r'core_set:[ \t]*machine_vision[ \t]*(#.*)?', ln.rstrip('\r\n')) for ln in f)
                except (OSError, UnicodeDecodeError, ValueError):
                    pass
        if not ok:
            raise Deny('案件のフォルダの versions.dev.yaml の書き込み: ' + p,
                       '案件のフォルダには versions.dev.yaml を置きません（管理者も作業者も。 MirumeAI/development-docs#1209 の'
                       '決定 4-a）。 Release していない Core を製品と試すのは、 プラットフォームのセッションが '
                       '~/.cache/mirumeai/try/ の下で行います。 マシンビジョンの実機 PC の組（同じ場所の versions.yaml が '
                       'core_set: machine_vision）は通します。')
    # **読み込み元の clone の作業ツリーの中は、 Edit・Write で書かせない**（#594。 2026-12-23 の利用者の選択 10-a）。
    # 読み込み元の clone は、 家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定のフックが指すガードの
    # clone（rs_roots。 実の道で比べる）。 そこから作った作業ツリーは当たらない
    if p and HOME:
        ab = os.path.normpath(os.path.abspath(os.path.expanduser(raw.replace('\\', '/'))))
        for real in (ab, os.path.realpath(ab)):
            if any(real == r or real.startswith(r.rstrip('/') + '/') for r in rs_roots()):
                raise Deny('読み込み元の clone の作業ツリーのファイルの書き換え: ' + p, RS_HINT)
    # Edit・Write はどの .claude/ の物も止める（shell の命令は、 効いている物への書き込みだけを止める。 scan_effective）
    if ('/.claude/hooks/' in p or p.startswith('.claude/hooks/')
            or p.endswith(('/.claude/settings.json', '/.claude/settings.local.json'))
            or p in ('.claude/settings.json', '.claude/settings.local.json')):
        raise Deny('ガード設定の書き換え: ' + p,
                   'ガードの変更は MirumeAI/.github の Pull Request で案を出し、人の承認と merge の後に正本から写して同期してください。')


# ------------------------------------------------------------------ 1 つの読み手（Lex）
# 命令の文を bash と同じ形で読み、 命令の並び（Cmd）にする。 語（Word）は引用を外した値と、 次の印を持つ:
#   rd:    読めるか（引用・逃がし・家の道〔引用の外の頭の `~`・`~/`、 `$HOME`・`${HOME}`〕のほかの展開・置換が無い）
#   bare:  引用しない展開（`$x`・`${x}`・`$(…)`・逆引用符・`{a,b}`）があるか。 空白で割れて別の語になりうる（12-a）
#   lead:  語の頭の字が展開から来るか（旗になりうる）
# 読めない語の値には、 展開を書いたままの字（`$X` など）を残す（作業 Branch の名前などの照らしに当たらない）。
# 命令の並びは、 前の区切り（sep）・後ろの区切り（after）・括弧と制御の語の深さ（depth）・書き先の向け先（wt）・
# heredoc（hds）・置換の中の文（subs）を持つ。 文の全体の印（flags）は、 読めない形の照らし（#472 の 2-A）に使う:
# lines（複数の行・行の継ぎ）・bg（&）・pipe・or（||）・group（括弧）・subst（置換）・ansi（$'…'）・control（;;）・
# renamed（命令の名前が指す物を替える形）
META = frozenset(' \t\n;&|()<>')
REDIR_OP = re.compile(r'(<<<|<<-|<<|<>|<&|>&|>>|>\||<|>)')
FD_PREFIX = re.compile(r'[0-9]{1,9}(?=[<>])')        # 10 桁からは fd でなく語（bash は int に収まらない数を語にする）
FD_DUP = re.compile(r'[0-9]+-?|-')
HD_DELIM = re.compile(r'''(?:'(?P<q>[A-Za-z_]+)'|"(?P<dq>[A-Za-z_]+)"|\\(?P<b>[A-Za-z_]+)|(?P<u>[A-Za-z_]+))''')
MSG_HEAD = re.compile(r'''\$\(cat[ \t]+<<(?P<strip>-?)[ \t]*(?P<q>['"])(?P<d>[A-Za-z_]+)(?P=q)[ \t]*\n''')
MSG_CLOSE = re.compile(r'[ \t]*\)"')
VAR = re.compile(r'\$(?:[A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-])')
SIMPLE_PARAM = re.compile(r'[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*#?$!-]')
BRACE = re.compile(r'\{[^}\s]*(?:,|\.\.)[^}\s]*\}')
ASSIGN = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\[[^]]*\])?\+?=', re.S)
WRITE_OPS = {'>', '>>', '>|', '<>', '&>', '>&'}       # 書き先を取る向け先（`>&` は fd の数でない先のとき。 #594 の G-3）
OPEN_CTL = {'if', 'while', 'until', 'for', 'select', 'case', '{'}
CLOSE_CTL = {'fi', 'done', 'esac', '}'}
CONTROL = {'if', 'then', 'else', 'elif', 'fi', 'while', 'until', 'do', 'done', 'for', 'case', 'esac', 'select',
           'function', '[[', ']]', '{', '}', 'coproc'}
LEAD_CTL = {'then', 'do', 'else', 'elif', 'if', 'while', 'until', '{', '}', 'function', 'coproc'}   # 頭から外す制御の語
RENAME_HEADS = {'alias', 'hash', 'enable', 'source', '.', 'unalias'}
RENAME_WORD = re.compile(r'BASH_CMDS|BASH_ALIASES|^PATH(?:\+?=|$)')   # 命令の名前が指す物を替える代入
SUBSHELL_AFTER = {'do', 'then', 'else', 'elif', 'if', 'while', 'until', 'time', '!', '{'}   # 後ろに ( の命令を置ける予約語
CX_FLAGS = {'lines', 'bg', 'pipe', 'or', 'group', 'subst', 'ansi', 'control'}


class Word:
    __slots__ = ('raw', 'value', 'rd', 'bare', 'lead', 'quoted', 'subs', 'msg', 'alts', 'freed')

    def __init__(self, raw, value, rd=True, bare=False, lead=False, quoted=False, subs=(), msg=False):
        self.raw, self.value, self.rd, self.bare, self.lead = raw, value, rd, bare, lead
        self.quoted, self.subs, self.msg = quoted, list(subs), msg
        self.alts = None                           # for の頭が字の値だけの変数を値ごとに広げた値の並び（#631）
        self.freed = False                         # その変数のために引用しない語から外した語（#635）

    def __repr__(self):
        return 'W(%r%s)' % (self.value, '' if self.rd else '?')


def plain_words(vals):
    """読めた値の並びから語の並び（別名の中身・旗の値など）"""
    return [Word(v, v) for v in vals]


class Heredoc:
    __slots__ = ('delim', 'quoted', 'strip', 'whole', 'body', 'cmd', 'msg')

    def __init__(self, delim, quoted, strip, whole):
        self.delim, self.quoted, self.strip, self.whole = delim, quoted, strip, whole
        self.body, self.cmd, self.msg = None, None, False


class Cmd:
    __slots__ = ('words', 'sep', 'after', 'depth', 'wt', 'hds', 'subs', 'hs', 'rin')

    def __init__(self, words, sep, depth, wt, hds, subs, hs, rin=()):
        self.words, self.sep, self.after, self.depth = words, sep, '', depth
        self.wt, self.hds, self.subs, self.hs = wt, hds, subs, hs
        self.rin = list(rin)                       # 標準入力の向け先（`< <ファイル>` の語。 #614）


def close_of(s, i, close):
    """s[i] が開きの次の位置のとき、 対の閉じ（close は ')' か '}'）の位置（引用・逃がし・入れ子を見る）"""
    opener = '(' if close == ')' else '{'
    depth, st, n = 1, 0, len(s)
    while i < n:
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


def find_subs(text):
    """文の中の、 bash が流す置換の中の文（`$(…)`・逆引用符。 引用しない heredoc の本文や `${…}` の中）"""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '\\':
            i += 2
            continue
        if c == '`':
            j = i + 1
            while j < n and text[j] != '`':
                j += 2 if text[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            out.append(re.sub(r'\\([`$\\])', r'\1', text[i + 1:j]))
            i = j + 1
            continue
        if text.startswith('$(', i):
            k = close_of(text, i + 2, ')')
            if text.startswith('$((', i):
                out += find_subs(text[i + 3:k])
            else:
                out.append(text[i + 2:k])
            i = k + 1
            continue
        i += 1
    return out


class Lex:
    """命令の文を bash と同じ形で読む。 top: 命令の文の頂の段か（元の文をそのまま読む所。 置換・包み・eval などの
    中の文では、 commit・gh の文を heredoc で渡すふだんの形〔許しの一覧〕を data と読まない）"""

    def __init__(self, s, top=False):
        self.s, self.n, self.top = s, len(s), top
        self.cmds, self.flags, self.hds = [], set(), []
        self.words, self.wt, self.chds, self.csubs, self.chs, self.cin = [], [], [], [], [], []
        self.sep, self.depth, self.cmd_depth = '', 0, 0
        self.pending = []
        self.skip_target, self.rop = False, ''
        self.i = 0
        self._wreset()
        self.run()

    # ---- 語
    def _wreset(self):
        self.cur, self.rd, self.bare, self.lead, self.quoted = [], True, False, None, False
        self.wsubs, self.started, self.wstart, self.msgw = [], False, self.i, False

    def add(self, text, dyn=False):
        if self.lead is None and (text or dyn):
            self.lead = dyn
        self.cur.append(text)

    def dyn(self, text, quoted, subs=()):
        self.rd = False
        if not quoted:
            self.bare = True
        self.add(text, True)
        self.wsubs.extend(subs)

    def begin(self, i):
        if not self.started:
            self.started, self.wstart = True, i
            if not self.words and not self.wt and not self.chds and not self.skip_target:
                self.cmd_depth = self.depth

    def end_word(self, i):
        if not self.started:
            return
        w = Word(self.s[self.wstart:i], ''.join(self.cur), self.rd, self.bare, bool(self.lead), self.quoted,
                 self.wsubs, self.msgw)
        self.csubs.extend(self.wsubs)
        if self.skip_target:
            self.skip_target = False
            if self.rop in WRITE_OPS:
                self.wt.append((self.rop, w))
            elif self.rop == '<<<':
                self.chs.append(w)                 # here-string（命令の標準入力の文）
            elif self.rop == '<':
                self.cin.append(w)                 # 標準入力のファイル（shell に流し込む文。 #614）
        else:
            if w.rd and not w.quoted and not any(not ASSIGN.match(x.value) for x in self.words):
                v = w.value
                if v in OPEN_CTL:
                    self.depth += 1
                elif v in CLOSE_CTL:
                    self.depth = max(0, self.depth - 1)
                    self.cmd_depth = self.depth
                if v in RENAME_HEADS:
                    self.flags.add('renamed')
            if RENAME_WORD.search(w.value):
                self.flags.add('renamed')
            self.words.append(w)
        self._wreset()

    def end_cmd(self, nsep):
        self.end_word(self.i)
        if self.skip_target:
            raise Unreadable                       # 向け先の先が無い（bash の構文の誤り）
        if self.words or self.wt or self.chds or self.csubs or self.chs or self.cin:
            c = Cmd(self.words, self.sep, self.cmd_depth, self.wt, self.chds, self.csubs, self.chs, self.cin)
            c.after = nsep
            for h in self.chds:
                h.cmd = c
            self.cmds.append(c)
            self.sep = nsep
        elif nsep == '\n' and self.sep in ('|', '|&', '&&', '||'):
            pass                                   # 管・&&・|| の後の改行は、 命令を続ける
        elif nsep in ('\n', ';') and self.sep in ('', ';', '\n'):
            pass
        else:
            self.sep = nsep if nsep else self.sep
        self.words, self.wt, self.chds, self.csubs, self.chs, self.cin = [], [], [], [], [], []
        self.cmd_depth = self.depth

    # ---- 展開と引用
    def dollar(self, i, quoted):
        s, n = self.s, self.n
        if s[i] == '`':
            j = i + 1
            while j < n and s[j] != '`':
                j += 2 if s[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            self.flags.add('subst')
            self.dyn(s[i:j + 1], quoted, [re.sub(r'\\([`$\\])', r'\1', s[i + 1:j])])
            return j + 1
        nx = s[i + 1:i + 2]
        if nx == '(':
            k = close_of(s, i + 2, ')')
            self.flags.add('subst')
            if s.startswith('$((', i):
                self.rd = False                    # 算術の結果は数（割れない）
                self.add(s[i:k + 1], True)
                self.wsubs.extend(find_subs(s[i + 3:k]))
            else:
                self.dyn(s[i:k + 1], quoted, [s[i + 2:k]])
            return k + 1
        if nx == '{':
            k = close_of(s, i + 2, '}')
            inner = s[i + 2:k]
            if inner == 'HOME' and HOME:
                self.add(HOME)
                return k + 1
            if not SIMPLE_PARAM.fullmatch(inner):
                self.flags.add('subst')            # 値の置き換え（${x:-…} など）
            self.dyn(s[i:k + 1], quoted, find_subs(inner))
            return k + 1
        if nx == "'" and not quoted:              # $'…'（中の \' は閉じではない）
            j = i + 2
            while j < n and s[j] != "'":
                j += 2 if s[j] == '\\' else 1
            if j >= n:
                raise Unreadable
            self.flags.add('ansi')
            self.quoted = True
            self.dyn(s[i:j + 1], True)
            return j + 1
        if nx == '"' and not quoted:              # $"…"（訳の引用）は二重引用と同じに読む
            return self.dq(i + 1)
        if s.startswith('$HOME', i) and not re.match(r'[A-Za-z0-9_]', s[i + 5:i + 6]) and HOME:
            self.add(HOME)
            return i + 5
        m = VAR.match(s, i)
        if m:
            self.dyn(m.group(0), quoted)
            return m.end()
        self.add('$')
        return i + 1

    def dq(self, i):
        """二重引用（i は開きの位置）。 閉じの次の位置を返す"""
        s, n, q0 = self.s, self.n, i
        self.quoted = True
        i += 1
        while True:
            if i >= n:
                raise Unreadable
            d = s[i]
            if d == '"':
                return i + 1
            if d == '\\' and i + 1 < n:
                nx = s[i + 1]
                if nx == '\n':
                    i += 2
                    continue
                if nx in '$`"\\':
                    self.add(nx)
                    i += 2
                    continue
                self.add('\\')
                i += 1
                continue
            if d == '$':
                e = self.msg_inline(i, q0)
                if e is not None:                  # 許しの一覧の形（本文は data。 引用の閉じまで読んだ）
                    return e
            if d in '`$':
                i = self.dollar(i, True)
                continue
            self.add(d)
            i += 1

    # ---- commit・gh の文を heredoc で渡すふだんの形（許しの一覧。 頂の段だけ）
    def msg_inline(self, i, q0):
        """許しの一覧の命令の、 文を値に取る旗の値を `"$(cat <<'EOF'` の heredoc で渡す形なら、 引用の閉じの後ろの
        位置（違えば None）。 次をすべて満たすときだけ: 引用の頭が `$(`・旗は一覧の物（`--message=` の形も）・終わりの印は
        全体を 1 つの引用で囲んだ英字と _ だけ・`<<` の行の後ろが空・本文のどの行も終わりの印で始まらない
        （<<- では頭のタブを外して見る）・終わりの印の行の次の行が置換の閉じと引用の閉じ（`)"`）・本文が - で始まらない"""
        s = self.s
        if not self.top or self.pending or i != q0 + 1:
            return None
        word = ''.join(self.cur)
        prev = self.words[-1] if self.words else None
        if not word and prev is not None and prev.rd:
            flag = prev.value
        elif word.startswith('--') and word.endswith('='):
            flag = word[:-1]
        else:
            return None
        c = msg_cmd(self.words)
        if c is None or flag not in c[0]:
            return None
        m = MSG_HEAD.match(s, i)
        if not m:
            return None
        d, strip, j, first, body = m.group('d'), m.group('strip'), m.end(), True, []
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
            body.append(line)
        e = MSG_CLOSE.match(s, j)
        if not e:
            return None
        self.add('\n'.join(body))
        self.msgw = True
        return e.end()

    def msg_heredoc(self, hd):
        """heredoc hd が、 許しの一覧の命令の、 標準入力から文を読む旗（`git commit -F -` など）の物か。 終わりの印は
        全体を 1 つの引用で囲んだ英字と _ だけで、 本文のどの行も終わりの印で始まらないときだけ"""
        if not self.top or not hd.whole or hd.cmd is None:
            return False
        c = msg_cmd(hd.cmd.words)
        if c is None:
            return False
        for line in hd.body.split('\n'):
            if (line.lstrip('\t') if hd.strip else line).startswith(hd.delim):
                return False
        vals = [w.value for w in hd.cmd.words]
        have = set(zip(vals, vals[1:])) | {(v,) for v in vals}
        return any(f in have for f in c[1])

    def bodies(self, i):
        """改行の位置 i の次から、 待っている heredoc の本文を読む。 次の位置を返す"""
        s, n = self.s, self.n
        for hd in self.pending:
            lines = []
            while True:
                if i >= n:
                    raise Unreadable               # 終わりの印が無い
                j = s.find('\n', i)
                line = s[i:] if j < 0 else s[i:j]
                i = n if j < 0 else j + 1
                if not hd.quoted:                  # 引用しない印では、 行末の \ で行がつながる
                    while len(line) - len(line.rstrip('\\')) & 1:
                        if i >= n:
                            raise Unreadable
                        j = s.find('\n', i)
                        line = line[:-1] + (s[i:] if j < 0 else s[i:j])
                        i = n if j < 0 else j + 1
                if (line.lstrip('\t') if hd.strip else line) == hd.delim:
                    break
                lines.append(line)
            hd.body = '\n'.join(lines)
        self.pending = []
        return i

    # ---- 読む
    def run(self):
        s, n = self.s, self.n
        i = 0
        while i < n:
            self.i = i
            c = s[i]
            if not self.started and c == '#':
                j = s.find('\n', i)
                i = n if j < 0 else j
                continue
            if c in ' \t':
                self.end_word(i)
                i += 1
                continue
            if c == '\\' and i + 1 < n and s[i + 1] == '\n':
                self.flags.add('lines')
                i += 2
                continue
            if c == '\n':
                self.end_cmd('\n')
                i += 1
                pend = self.pending
                msg = False
                if pend:
                    i = self.bodies(i)
                    msg = all(self.msg_heredoc(h) for h in pend)
                    for h in pend:
                        h.msg = self.msg_heredoc(h)
                if not (msg and not s[i:].strip()):
                    self.flags.add('lines')
                continue
            if c == ';':
                self.end_cmd(';')
                i += 1
                if i < n and s[i] in ';&':
                    self.flags.add('control')      # ;; ;& ;;&（case の区切り）
                while i < n and s[i] in ';&':
                    i += 1
                continue
            if c == '&':
                if s.startswith('&&', i):
                    self.end_cmd('&&')
                    i += 2
                    continue
                if s.startswith('&>', i):
                    self.end_word(i)
                    i += 3 if s.startswith('&>>', i) else 2
                    self.skip_target, self.rop = True, '&>'
                    continue
                self.flags.add('bg')
                self.end_cmd('&')
                i += 1
                continue
            if c == '|':
                if s.startswith('||', i):
                    self.flags.add('or')
                    self.end_cmd('||')
                    i += 2
                    continue
                self.flags.add('pipe')
                self.end_cmd('|&' if s.startswith('|&', i) else '|')
                i += 2 if s.startswith('|&', i) else 1
                continue
            if c in '<>' and s[i + 1:i + 2] == '(':
                k = close_of(s, i + 2, ')')        # <(…)・>(…)（置換の道。 割れない）
                self.begin(i)
                self.flags |= {'subst', 'group'}
                self.rd = False
                self.add(s[i:k + 1], True)
                self.wsubs.append(s[i + 2:k])
                i = k + 1
                continue
            if c in '<>' or (c.isdigit() and not self.started and FD_PREFIX.match(s, i)):
                self.end_word(i)
                if self.skip_target:
                    raise Unreadable
                fd = FD_PREFIX.match(s, i) if c.isdigit() else None
                if fd:
                    i = fd.end()
                m = REDIR_OP.match(s, i)
                op = m.group(1)
                i = m.end()
                if op in ('<&', '>&'):
                    f = FD_DUP.match(s, i)
                    if f and (f.end() >= n or s[f.end()] in META):
                        i = f.end()
                        continue
                if op in ('<<', '<<-'):
                    while i < n and s[i] in ' \t':
                        i += 1
                    # 終わりの印は、 全体を 1 つの引用で囲んだ英字と _・頭を逃がした英字と _（`\EOF`）・引用の無い英字と _
                    # だけを読む。 ほかの形は bash と読み方を合わせきれないので、 読めない文とする（止める側）
                    d = HD_DELIM.match(s, i)
                    if not d or (d.end() < n and s[d.end()] not in ' \t\n;&|<>()'):
                        raise Unreadable
                    hd = Heredoc(d.group('q') or d.group('dq') or d.group('b') or d.group('u'), d.group('u') is None,
                                 op == '<<-', bool(d.group('q') or d.group('dq')))
                    if not self.words and not self.wt and not self.chds:
                        self.cmd_depth = self.depth
                    self.chds.append(hd)
                    self.hds.append(hd)
                    self.pending.append(hd)
                    i = d.end()
                    continue
                self.skip_target, self.rop = True, op
                continue
            if c == '(':
                sofar = [w.value for w in self.words if w.rd and not w.quoted] + ([''.join(self.cur)] if self.started else [])
                if (self.words or self.started) and len(sofar) == len(self.words) + (1 if self.started else 0) \
                        and all(v in SUBSHELL_AFTER for v in sofar):
                    self.end_word(i)               # 予約語（do・then・time など）の後の ( は括弧の命令の始まり
                    self.flags.add('group')
                    self.end_cmd('(')
                    self.depth += 1
                    self.cmd_depth = self.depth
                    i += 1
                    continue
                if self.started or self.words:
                    w = ''.join(self.cur) if self.started else None
                    if self.started and ASSIGN.fullmatch(w or ''):
                        k = close_of(s, i + 1, ')')     # 配列の代入 a=(…)
                        self.flags.add('group')
                        self.rd = False
                        self.add(s[i:k + 1], True)
                        i = k + 1
                        continue
                    fm = re.match(r'\([ \t]*\)', s[i:])
                    words_before = len(self.words) + (1 if self.started else 0)
                    if fm and words_before == 1:        # 関数の定義 f()・f ()
                        self.end_word(i)
                        self.flags |= {'group', 'renamed'}
                        i += fm.end()
                        self.end_cmd(';')
                        continue
                    head = self.words[0].value if self.words else w
                    if head == 'for' and not self.started and s.startswith('((', i):
                        k = close_of(s, i + 1, ')')     # for ((…; …; …))（算術の繰り返し）
                        self.begin(i)
                        self.flags.add('control')
                        self.rd = False
                        self.add(s[i:k + 1], True)
                        i = k + 1
                        continue
                    if head == '[[':
                        self.begin(i)
                        self.add('(')
                        i += 1
                        continue
                    raise Unreadable               # 語の後ろの ( は、 bash では構文の誤り
                self.flags.add('group')
                self.end_cmd('(')
                self.depth += 1
                self.cmd_depth = self.depth
                i += 1
                continue
            if c == ')':
                if self.words and self.words[0].value == '[[' and self.depth == 0:
                    self.begin(i)
                    self.add(')')
                    i += 1
                    continue
                self.flags.add('group')
                self.end_cmd(')')
                self.depth = max(0, self.depth - 1)
                self.cmd_depth = self.depth
                i += 1
                continue
            # 語の字
            self.begin(i)
            if c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise Unreadable
                self.quoted = True
                self.add(s[i + 1:j])
                i = j + 1
                continue
            if c == '"':
                i = self.dq(i)
                continue
            if c == '\\':
                self.quoted = True
                if i + 1 < n:
                    self.add(s[i + 1])
                i += 2
                continue
            if c in '`$':
                i = self.dollar(i, False)
                continue
            if c == '~' and not self.cur and self.rd:
                if i + 1 == n or s[i + 1] in '/ \t;&|<>()\n':
                    if HOME:
                        self.add(HOME)
                        i += 1
                        continue
                self.rd = False                    # ~<名前> の形・家の分からない ~ は読まない
            if c == '{':
                m = BRACE.match(s, i)
                if m:                              # {a,b}・{1..3} の展開（1 つの語を幾つにも分ける）
                    self.dyn(m.group(0), False)
                    i = m.end()
                    continue
            self.add(c)
            i += 1
        self.i = n
        if self.pending:
            raise Unreadable
        self.end_cmd('')


_PARSED = {}


def parse(s, top=False):
    """Lex の結果（同じ文を何度も読まないよう覚えておく。 読めない文は Unreadable）"""
    key = (s, top)
    r = _PARSED.get(key)
    if r is None:
        if len(_PARSED) > 256:
            _PARSED.clear()
        try:
            r = Lex(s, top)
        except Unreadable:
            r = False
        except RecursionError:
            r = False
        _PARSED[key] = r
    if r is False:
        raise Unreadable
    return r


# ------------------------------------------------------------------ 命令の頭
PREFIXES = {'env', 'command', 'builtin', 'sudo', 'nohup', 'time', 'xargs', 'stdbuf', 'nice', 'setsid', 'exec',
            '!', 'timeout', 'flock', 'unbuffer', 'chronic', 'ionice'}
#: 前に付ける命令の、 値を取る旗（値も飛ばす）
PREFIX_VAL = {
    'env': {'-u', '--unset', '-C', '--chdir'},
    'sudo': {'-u', '-g', '-h', '-p', '-C', '-D', '-r', '-t', '-U', '-T', '--user', '--group', '--host', '--prompt',
             '--chdir', '--role', '--type', '--other-user', '--close-from', '--command-timeout'},
    'nice': {'-n', '--adjustment'},
    'ionice': {'-c', '-n', '-p', '-P', '-u', '--class', '--classdata'},
    'stdbuf': {'-i', '-o', '-e', '--input', '--output', '--error'},
    'timeout': {'-s', '--signal', '-k', '--kill-after'},
    'flock': {'-w', '--timeout', '--wait', '-E', '--conflict-exit-code'},
    'xargs': {'-I', '-n', '-P', '-d', '-L', '-s', '-a', '-E', '--max-args', '--max-procs', '--delimiter',
              '--max-lines', '--max-chars', '--arg-file', '--eof', '--replace', '--process-slot-var'},
    'exec': {'-a'},
    'time': {'-f', '-o', '--format', '--output'},
}
#: 文を -c・標準入力で受けて流す shell（bash 系のほか、 一覧の外だった fish・csh 系・pwsh など。 #614）
SHELLS = {'sh', 'bash', 'zsh', 'dash', 'ksh', 'ash', 'mksh', 'rbash', 'yash', 'posh', 'oksh', 'loksh', 'lksh', 'pdksh',
          'ksh93', 'hush', 'fish', 'tcsh', 'csh', 'elvish', 'nu', 'xonsh', 'pwsh', 'powershell', 'osh', 'ysh'}
#: 引数の文を shell の文として受けて流す命令（ほかの利用者として・繰り返し・端末を開いて・終わるときに流す。 #614）
CODE_HEADS = {'su', 'runuser', 'script', 'flock', 'watch', 'trap', 'tmux', 'screen', 'parallel', 'entr', 'xterm',
              'uxterm', 'gnome-terminal', 'konsole', 'x-terminal-emulator', 'kitty', 'alacritty', 'urxvt', 'rxvt',
              'terminator', 'xfce4-terminal', 'tilix', 'foot', 'wezterm', 'lxterminal', 'mate-terminal'}
#: 標準入力から shell の文を読んで流す命令（at・batch。 #614）
STDIN_CODE_HEADS = {'at', 'batch'}
MOVES = {'cd', 'pushd', 'popd'}
EXPORTS = {'export', 'declare', 'typeset', 'readonly', 'local'}
#: 引数に git・gh の語があっても、 それを命令として流さない命令（find -exec・parallel などは流す側）
DATA_HEADS = {'echo', 'printf', 'grep', 'egrep', 'fgrep', 'rg', 'cat', 'head', 'tail', 'wc', 'sort', 'uniq',
              'cut', 'tr', 'ls', 'test', '[', 'true', 'false', ':', 'diff', 'cmp', 'jq', 'column', 'sleep',
              'mkdir', 'touch', 'date', 'pwd', 'basename', 'dirname', 'realpath', 'readlink', 'stat', 'file',
              'od', 'which', 'type', 'printenv', 'cd', 'pushd', 'popd', 'export', 'unset', 'local', 'read'}
PIPE_OK = ('cat', 'head', 'tail', 'grep', 'wc', 'tee')     # 受けた物を命令として流さない管の先
QUIET = PIPE_OK + ('echo', 'printf', 'true')                # 引数も受けた物も命令として流さない命令（#420）
DATA_LOOK = QUIET + ('cd', 'mkdir', 'ls')                   # 上に加えて、 ファイルを命令として流さない命令（#420）
HD_PYTHON = re.compile(r'python3?(?:\.[0-9]+)?')
HD_FLAGS = re.compile(r'-[BEIOPSsuq]+')                     # python3 の値を取らない旗（-c・-m・-W・-X は外さない側）
REMOTE_SHELLS = {'ssh'}                                     # 引数を（別の機械の）shell の命令として流す
SSH_VAL = set('BbcDEeFIiJLlmOopQRSWw')                       # ssh の値を取る短い旗


def base(v):
    return v.lstrip('\\').rsplit('/', 1)[-1]


def strip_head(words):
    """命令の頭の飾り（代入・前に付ける命令とその旗・頭の制御の語）を外した語と、 外した代入の名前と、 制御の語が
    あったか"""
    i, envs, ctl, n = 0, [], False, len(words)
    while i < n:
        w = words[i]
        v = w.value
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*\+?=.*', v, re.S) and not v.startswith('='):
            envs.append(v.split('=', 1)[0].rstrip('+'))
            i += 1
            continue
        if w.rd and not w.quoted and v in LEAD_CTL:
            ctl = True
            i += 1
            continue
        b = base(v) if w.rd else v
        if w.rd and b in PREFIXES:
            start = i
            i += 1
            if b == 'xargs':
                ctl = True                         # 標準入力から足す引数を読めない（包みと同じに扱う）
            vals = PREFIX_VAL.get(b, ())
            split = None
            while i < n and words[i].rd and words[i].value.startswith('-') and words[i].value != '-':
                f = words[i].value
                i += 1
                if f == '--':
                    break
                if b == 'env' and (f in ('-S', '--split-string') or f.startswith(('-S', '--split-string='))):
                    if f in ('-S', '--split-string'):
                        split = words[i] if i < n else Word('', '')
                        i += 1
                    else:
                        split = Word(f, f[2:] if f.startswith('-S') else f.split('=', 1)[1])
                    break
                if f in vals and i < n:
                    i += 1
            if split is not None:                  # env -S '<命令>'（文を語に割って流す。 包みと同じに扱う）
                ctl = True
                if not split.rd:
                    return [split] + words[i:], envs, ctl
                try:
                    parts = shlex.split(split.value)
                except ValueError:
                    return [Word(split.raw, split.value, rd=False)] + words[i:], envs, ctl
                words = plain_words(parts) + list(words[i:])
                n, i = len(words), 0
                continue
            if b == 'timeout' and i < n and re.fullmatch(r'[0-9.]+[smhd]?', words[i].value):
                i += 1
            if b == 'flock' and i < n:
                if i + 1 < n and words[i + 1].rd and (words[i + 1].value in ('-c', '--command')
                                                      or words[i + 1].value.startswith('--command=')):
                    i = start                      # `flock <ファイル> -c <文>` は文を shell で流す（code_words が読む。 #614）
                    break
                i += 1
            continue
        break
    ws = words[i:]
    if ws and ws[0].rd and ws[0].value in CONTROL:
        ctl = True
    return ws, envs, ctl


def head_name(w):
    """命令の語 w の名前（最後の部分）。 読めなければ None。 道の頭だけが展開の語（`$V/bin/python` など）は、 最後の部分が
    字だけなら、 その名前と読む（git・gh かどうかは名前で決まる）"""
    if w.rd:
        return base(w.value)
    if '/' in w.value:
        tail = w.value.rsplit('/', 1)[1]
        if tail and not re.search(r'[$`{}*?\[\]\\\'"]', tail):
            return tail
    return None


def head_of(ws):
    """命令の名前（読めなければ None）"""
    return head_name(ws[0]) if ws else None


# ------------------------------------------------------------------ 1 つの書き込みの見分けの表（git・gh）
# 読めない形（#472 の 2-A）の照らしは、 この表で「書き込み」と見た命令が文のどこか（置換・包み・shell に渡す heredoc の
# 中も）にあるかを見る。 場所ごとの照らし（check_git・check_gh）も、 同じ子命令の読み方（git_parts・gh_words）を使う
GIT_WRITE = {'commit', 'merge', 'rebase', 'cherry-pick', 'revert', 'am', 'push', 'update-ref', 'send-pack',
             'http-push'}
GIT_GLOBAL_ARG = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--super-prefix', '--attr-source',
                  '--config-env'}
GIT_GLOBAL_NOARG = {'-p', '--paginate', '-P', '--no-pager', '--no-replace-objects', '--no-lazy-fetch',
                    '--no-optional-locks', '--no-advice', '--bare', '--literal-pathspecs', '--glob-pathspecs',
                    '--noglob-pathspecs', '--icase-pathspecs', '--exec-path', '--version', '-v', '--help', '-h',
                    '--html-path', '--man-path', '--info-path'}
GIT_GLOBAL_EQ = ('--git-dir=', '--work-tree=', '--namespace=', '--super-prefix=', '--attr-source=', '--exec-path=')
GIT_ENVS = {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY'}
GH_TOP = {'agent-task', 'alias', 'api', 'attestation', 'auth', 'browse', 'cache', 'codespace', 'completion',
          'config', 'copilot', 'discussion', 'extension', 'gist', 'gpg-key', 'help', 'issue', 'label', 'licenses',
          'org', 'pr', 'preview', 'project', 'release', 'repo', 'ruleset', 'run', 'search', 'secret', 'skill',
          'ssh-key', 'status', 'variable', 'version', 'workflow'}   # gh の組み込みの命令（ほかは別名か拡張）
GH_BOOL = {'-h', '--help', '--version'}          # gh の値を取らない頭の旗（ほかの旗は、 cobra と同じく値を取ると見る）
#: 2 つ目の語が命令の語でない gh の命令（api の道・search の種類・browse の道など。 読めない 2 つ目の語を止めない。 #614）
GH_ARG2 = {'api', 'search', 'browse', 'help', 'status', 'completion', 'version', 'co'}
_BUILTINS = []


def git_builtins():
    """git の組み込みの子命令の集まり（取れなければ None。 そのときは止める側へ倒す）"""
    if not _BUILTINS:
        try:
            r = subprocess.run(['git', '--list-cmds=builtins'], capture_output=True, text=True, timeout=10)
            b = set(r.stdout.split()) if r.returncode == 0 else set()
        except Exception:
            b = set()
        _BUILTINS.append(b or None)
    return _BUILTINS[0]


def is_git_builtin(name):
    b = git_builtins()
    return b is not None and name in b


def git_split_vals(vals):
    """git の後ろの語（読めた値）の並びの (子命令, その後ろ)。 子命令が無ければ ('', [])"""
    i = 0
    while i < len(vals):
        v = vals[i]
        if v in GIT_GLOBAL_ARG:
            i += 2
            continue
        if v.startswith('-'):
            i += 1
            continue
        return v, vals[i + 1:]
    return '', []


#: git の子命令・別名・外の命令になりうる名前（ほかの語〔文書の文など〕は、 git が「git の命令でない」と止める）
SUB_NAME = re.compile(r'[A-Za-z][A-Za-z0-9_.-]*')


def git_sub_write(sub, rest, aliases, depth=0):
    """子命令 sub（後ろは語 rest）が書き込みか"""
    if depth > 8:
        return True
    if not SUB_NAME.fullmatch(sub):
        return False
    if sub in GIT_WRITE:
        return True
    if sub == 'branch':
        for w in rest:
            v = w.value
            if not w.rd:
                return True
            if v in ('-d', '-D', '--delete', '-m', '-M', '--move', '-c', '-C', '--copy', '-f', '--force') \
                    or v.startswith(('--del', '--mov', '--cop', '--forc')) \
                    or (v.startswith('-') and not v.startswith('--') and re.search(r'[dDmMcCf]', v)):
                return True
        return False
    if sub == 'tag':
        listing, skip, named = False, False, False
        for w in rest:
            v = w.value
            if skip:
                skip = False
                continue
            if not w.rd:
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
    if is_git_builtin(sub):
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
        return git_sub_write(w[0], plain_words(w[1:]) + list(rest), aliases, depth + 1)
    return True                                   # 設定の別名か外の子命令かもしれない（場所を読まないので解けない）


def git_write(args):
    """git の後ろの語の並びが書き込みか。 子命令や旗の形を変えうる所（全体の旗・子命令の位置）の読めない語は書き込みと
    見る。 全体の旗の値（`-C "$d"` など）は、 引用してあれば 1 つの値なので、 読めなくても子命令を変えない（12-a）"""
    aliases, i = {}, 0
    while i < len(args):
        w = args[i]
        v = w.value
        if w.rd and v in GIT_GLOBAL_ARG:
            if i + 1 >= len(args):
                return True
            nv = args[i + 1]
            if not nv.rd:
                if nv.bare or v == '--config-env':
                    return True
            else:
                kv = nv.value
                if v == '-c' and kv.lower().startswith('alias.') and '=' in kv:
                    k, val = kv.split('=', 1)
                    aliases[k[6:].lower()] = val
                if v == '--config-env' and kv.lower().startswith('alias.'):
                    return True
            i += 2
            continue
        if not w.rd:
            return True
        if v.startswith(GIT_GLOBAL_EQ):
            i += 1
            continue
        if v.startswith('--config-env='):
            if v[13:].lower().startswith('alias.'):
                return True
            i += 1
            continue
        if v in GIT_GLOBAL_NOARG:
            i += 1
            continue
        if v.startswith('-'):
            return True
        return git_sub_write(v, args[i + 1:], aliases)
    return False


def gh_words(args):
    """gh の後ろの語の並びから、 命令の語の (値, 位置) の並びと、 旗か命令かを決められない語があったか。 cobra と同じく、
    子命令の前と間の旗を値ごと飛ばす（`=` の無い長い旗と 2 字の短い旗は、 GH_BOOL でなければ次の語を値と見る）。
    `--` の後は命令の語でない（#594 の G-1。 `gh -R o/r release create` は release の create）"""
    out, i, unsure = [], 0, False
    while i < len(args):
        w = args[i]
        v = w.value
        if w.rd and v == '--':
            break
        if not w.rd and w.lead:
            if len(out) < 2:
                unsure = True                      # 子命令の前の、 頭が展開の語（旗にも命令の語にもなりうる）
            out.append((v, i))
        elif w.rd and v.startswith('-'):
            if '=' not in v and v not in GH_BOOL and (v.startswith('--') or len(v) == 2):
                i += 1
        else:
            out.append((v, i))
        i += 1
    return out, unsure


API_VAL_LONG = {'--method', '--field', '--raw-field', '--input', '--jq', '--template', '--cache', '--hostname',
                '--header', '--preview', '--repo'}
API_VAL_SHORT = set('XfFHpqtR')


def gh_api_write(args, strict=True):
    """gh api の後ろの語の並びが書き込みなら理由（違えば ''。 段 4 の決めること 13-a）。 REST は旗（-X・--method・-f・-F・
    --field・--raw-field・--input）だけで書き込みと見る（GET では書き込みを送れない）。 graphql は query の中の
    mutation の語で見る（query を読めない・ファイルから読む・--input で渡すときは書き込みと見る）。 頭が展開の語
    （`"$EP"` など）は旗になりうるので書き込みと見る"""
    flags, endpoint, i = [], None, 0
    while i < len(args):
        w = args[i]
        v = w.value
        if not w.rd and w.lead:
            # 頭が展開の語は旗（-XPOST など）になりうる。 読めない形の照らし（2-A）では止め、 単純な命令では、 引用しない
            # 語（`{-XPOST,x}`・`$X`）だけを止める（引用した語は前と同じく旗で見る）
            if strict or w.bare:
                return '読めない引数（旗になりうる: ' + v + '）'
            i += 1
            continue
        if w.rd and v == '--':
            i += 1
            continue
        if w.rd and v.startswith('--'):
            name, eq, val = v.partition('=')
            valw = None
            if name in API_VAL_LONG and not eq:
                valw = args[i + 1] if i + 1 < len(args) else Word('', '')
                i += 1
            flags.append((name, val if eq else (valw.value if valw else ''), valw.rd if valw else True))
        elif w.rd and v.startswith('-') and v != '-':
            j = 1
            while j < len(v):
                ch = v[j]
                if ch in API_VAL_SHORT:
                    if j + 1 < len(v):
                        flags.append(('-' + ch, v[j + 1:], True))
                    else:
                        valw = args[i + 1] if i + 1 < len(args) else Word('', '')
                        flags.append(('-' + ch, valw.value, valw.rd))
                        i += 1
                    break
                if not ch.isalpha():
                    break
                flags.append(('-' + ch, '', True))
                j += 1
        elif endpoint is None:
            endpoint = w
        i += 1
    ep = endpoint.value.lower() if endpoint is not None else ''
    if endpoint is not None and not endpoint.rd:
        ep = re.sub(r'\$\{?[A-Za-z_0-9@*#?$!-]*\}?|\$\(.*?\)|`.*?`', '', ep)
    # GraphQL と見るのは、 道の `?`・`#` の後ろを落として、 ちょうど `graphql`（`/graphql`・API の host の `/graphql` も）の
    # ときだけ（前は道の最後の部分で見て、 `repos/…/graphql` や `…#/graphql` の REST の書き込みを GraphQL と読んで
    # -X を見なかった。 #603 の Reviewer B の MAJOR-2）
    path = ep.split('#', 1)[0].split('?', 1)[0].rstrip('/')
    graphql = (path in ('graphql', '/graphql') or re.fullmatch(r'https?://[^/?#]+(?:/api)?/graphql', path) is not None
               or (endpoint is not None and not endpoint.rd and 'graphql' in ep))
    if not graphql:
        for name, val, rd in flags:
            if name in ('-X', '--method', '-f', '-F', '--field', '--raw-field', '--input'):
                return 'gh api の書き込みの旗 (' + name + ')'
        return ''
    if endpoint is not None and not endpoint.rd:
        return 'graphql の読めない道'
    for name, val, rd in flags:                    # GraphQL は POST（gh の既定）と GET だけ。 ほかの方法は書き込みと見る
        if name in ('-X', '--method') and (not rd or val.upper() not in ('POST', 'GET')):
            return 'gh api graphql の方法（' + name + ' ' + val + '）'
    from urllib.parse import unquote
    if 'mutation' in unquote(endpoint.value).lower():
        return 'gh api graphql の mutation'
    for name, val, rd in flags:
        if name == '--input':
            return 'gh api graphql の --input（query を読めない）'
        if name in ('-f', '-F', '--field', '--raw-field'):
            k, eq, q = val.partition('=')
            if not rd:
                return 'gh api graphql の読めない値'
            if k.lower() != 'query':
                if name in ('-F', '--field') and q.startswith('@'):
                    return 'gh api graphql のファイルから読む値'
                continue
            if name in ('-F', '--field') and q.startswith('@'):
                return 'gh api graphql のファイルから読む query'
            if 'mutation' in q.lower():
                return 'gh api graphql の mutation'
    return ''


def gh_write(args):
    """gh の後ろの語の並びが書き込みの類か（命令の語を読めない・旗になりうる語は、 その類なら書き込みと見る）"""
    if not args:
        return False
    cmds, unsure = gh_words(args)
    if not cmds:
        return any(not w.rd for w in args)
    sub, si = cmds[0]
    if not args[si].rd:
        return True
    unread = any(not w.rd for w in args)
    s2 = cmds[1][0] if len(cmds) > 1 else ''
    s2u = len(cmds) > 1 and not args[cmds[1][1]].rd
    allv = [w.value for w in args]
    if sub == 'alias':                            # 別名を作る（gh の命令の名前が指す物を替える。 #594）
        return s2u or unsure or s2 in ('set', 'import') or (len(cmds) < 2 and unread)
    if sub == 'api':
        if any(w.bare for w in args[si + 1:]):
            return True                            # 引用しない変数は割れて旗（-X など）になりうる（12-a）
        return bool(gh_api_write(args[si + 1:]))
    if sub == 'repo':
        if s2u or unsure or (len(cmds) < 2 and unread):
            return True
        if s2 in ('edit', 'delete', 'archive', 'rename', 'set-default', 'create', 'new', 'fork', 'unarchive'):
            return True
        if s2 in ('deploy-key', 'autolink'):
            if len(cmds) > 2 and not args[cmds[2][1]].rd:
                return True
            return (cmds[2][0] if len(cmds) > 2 else '') not in ('list', 'ls', 'view', '')
        if s2 == 'clone':
            return unread                          # 作る先・元を読めない clone（Core の置き場を決められない）
        if s2 == 'sync':
            skip = False
            for w in args[cmds[1][1] + 1:]:
                if skip:
                    skip = False
                    continue
                if w.rd and w.value in ('-b', '--branch', '-s', '--source', '-R', '--repo'):
                    skip = True
                elif not (w.rd and w.value.startswith('-')):
                    return True
        return False
    if sub in ('secret', 'variable', 'ruleset'):
        return True
    if sub == 'gist':                              # gist への書き出し（読む形だけ通す。 #481 の決定 481-3-a）
        return s2u or unsure or (len(cmds) < 2 and unread) or s2 not in ('list', 'ls', 'view', '')
    if sub == 'release':
        if s2u or unsure or (len(cmds) < 2 and unread):
            return True
        return s2 in ('create', 'new', 'delete', 'delete-asset', 'edit', 'upload')
    if sub == 'workflow':
        return s2u or unsure or (len(cmds) < 2 and unread) or s2 in ('run', 'enable', 'disable')
    if sub == 'pr':
        if any(v == '--admin' or v.startswith('--admin=') for v in allv):
            return True
        if s2u or unsure:
            return True
        return (unread and 'merge' in allv) or (s2 == 'merge' and gh_merge_unpinned(allv))
    return False


def gh_flag_on(vals, short, long):
    """gh の真偽の旗（short・long）が立っているか（`--force`・`-f`・`--force=true`。 `--force=false` は立っていない。
    短い旗を束ねた形〔`-tf` など〕も、 その字を含めば立っていると見る。 #770）"""
    for v in vals:
        if v == '--':
            break
        if v in (short, long):
            return True
        if v.startswith(long + '='):
            if v[len(long) + 1:].lower() not in ('false', '0', 'f'):
                return True
        elif len(v) > 2 and v.startswith('-') and not v.startswith('--') and short[1] in v[1:]:
            return True
    return False


def gh_merge_unpinned(vals):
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


def msg_cmd(words):
    """命令の語の並びが許しの一覧の命令なら、 その (文を値に取る旗, 標準入力から文を読む旗の形)。 違えば None。
    頭の飾り（代入・前に付ける命令）が無く、 語がすべて読めるときだけ"""
    ws = strip_head(words)[0]
    if len(ws) != len(words) or not ws or any(not w.rd for w in ws):
        return None
    vals = [w.value for w in ws]
    if vals[0] == 'git':
        return MSG_ALLOW.get(('git', git_split_vals(vals[1:])[0]))
    return MSG_ALLOW.get(tuple(vals[:3]))




def _join_words(ws):
    """語の並びを、 空白でつないだ 1 つの文の語にする（watch・pwsh -Command などが引数をつないで流す形。 読めない語が
    あれば読めない語）"""
    return Word(' '.join(w.raw for w in ws), ' '.join(w.value for w in ws), rd=all(w.rd for w in ws))


def _argv_text(ws):
    """語の並び（命令と引数。 shell を通さずに流す形）を、 同じ語に読める shell の文にする（読めない語は `"$__x"`。 #614）"""
    return ' '.join(shlex.quote(w.value) if w.rd else '"$__x"' for w in ws)


def shell_code(args, name=''):
    """shell の命令の後ろの語から、 -c の文の語（-lc・-ec などのまとまりも）と、 流す script の位置（旗の後ろ）。 bash と同じく、
    -c は旗をすべて読んだ後の最初の旗でない語（`--` の後ろも）を文にとる（`bash -c -- '<文>'`・`bash -c -e '<文>'`。 前は -c の
    すぐ後ろの語を文と読んだ。 #614）。 -c が無ければ None。 -s（標準入力から読む）か、 script の無いときは、 位置を語の数に
    する（標準入力から文を読む）。 fish の -C・--command・--init-command、 pwsh の -Command（後ろの語をつないだ文）・
    -EncodedCommand（読めない文）も文と見る。 旗の所の読めない語は -c の文と同じに扱う"""
    j, c, s, n = 0, False, False, len(args)
    pw = name in ('pwsh', 'powershell')
    while j < n:
        w = args[j]
        v = w.value
        if not w.rd:
            return w, j
        if pw and v.startswith('-') and len(v) > 1:
            lv = v.lstrip('-').lower()
            if lv in ('c', 'cwa') or (len(lv) >= 2 and ('command'.startswith(lv) or 'commandwithargs'.startswith(lv))):
                return (_join_words(args[j + 1:]) if j + 1 < n else Word('', '', rd=False)), j
            if lv in ('e', 'ec') or (len(lv) >= 2 and 'encodedcommand'.startswith(lv)):
                return Word(v, v, rd=False), j
            if lv in ('f',) or (len(lv) >= 2 and 'file'.startswith(lv)):
                return None, j + 1
            j += 2 if lv in ('configurationname', 'config', 'custompipename', 'executionpolicy', 'ex', 'ep',
                             'inputformat', 'inp', 'if', 'outputformat', 'o', 'of', 'settingsfile', 'settings',
                             'windowstyle', 'w', 'workingdirectory', 'wd') else 1
            continue
        if v in ('--', '-'):
            j += 1
            break
        if v.startswith('--'):
            nm, eq, val = v.partition('=')
            if nm in ('--command', '--commands', '--init-command'):
                if eq:
                    return Word(w.raw, val), j
                return (args[j + 1] if j + 1 < n else Word('', '', rd=False)), j
            j += 2 if v in ('--rcfile', '--init-file') else 1
            continue
        if v.startswith(('-', '+')) and len(v) > 1:
            if v[0] == '-' and 'c' in v[1:]:
                c = True
            if v[0] == '-' and 's' in v[1:]:
                s = True
            if name == 'fish' and v[0] == '-' and 'C' in v[1:]:
                return (args[j + 1] if j + 1 < n else Word('', '', rd=False)), j
            j += 2 if v[-1] in 'oO' else 1
            continue
        break
    if c:
        return (args[j] if j < n else Word('', '', rd=False)), j
    if s:
        return None, n
    return None, j


def _c_flag(w):
    """語が、 -c を含む短い旗のまとまり（`-c`・`-lc`・`-ec`）か"""
    return w.rd and re.fullmatch(r'-[A-Za-z]*c[A-Za-z]*', w.value) is not None


def wrapped_code(args, guess=False):
    """知らない命令の引数の中の、 shell の名前（`SHELLS`。 道の最後の部分で見る）の後ろの -c の文の語（`busybox sh -c "<文>"`・
    `docker exec c sh -c "<文>"`・`strace -f sh -c "<文>"` など。 git・gh の語と同じく、 命令が中で流す包みとして中身を照らす。
    #603 の Reviewer B の MAJOR-1）。 shell の名前の後ろに -c の文が無ければ None（読めない語は -c の文と同じに扱う。
    `shell_code`）。 道の頭だけが展開の語（`"$V/bin/bash"`）は最後の部分の名前で見る。 guess なら、 名前を読めない語
    （`$SHELL`・`"$(command -v bash)"`）の後ろに -c の旗がある形の、 読める文も返す（#614）"""
    for j, w in enumerate(args):
        nm = head_name(w)
        if nm in SHELLS:
            code, _ = shell_code(args[j + 1:], nm)
            if code is not None:
                return code
        elif guess and nm is None and not w.rd and j + 1 < len(args) and _c_flag(args[j + 1]):
            code, _ = shell_code(args[j + 1:])
            if code is not None and code.rd:
                return code
    return None


def stdin_shell(ws):
    """命令（頭の飾りを外した語 ws）が、 標準入力から shell の文を読む形か: 頭が shell で、 -c も script も無いか -s がある・
    知らない命令の引数の shell で同じ形（`strace -f bash`・`docker exec -i c sh`）・at と batch・-c の無い su・runuser・
    script（#614）"""
    h = head_of(ws)
    if h is None:
        return False
    args = ws[1:]
    if h in SHELLS:
        code, j = shell_code(args, h)
        return code is None and j >= len(args)
    if h in STDIN_CODE_HEADS:
        return True
    if h in ('su', 'runuser', 'script'):
        return not code_words(h, args)
    if h in DATA_HEADS or h in MOVES or h in ('git', 'gh', 'eval') or h in REMOTE_SHELLS or h in CODE_HEADS:
        return False
    for j, w in enumerate(args):
        nm = head_name(w)
        if w.rd and nm in SHELLS:
            code, k = shell_code(args[j + 1:], nm)
            if code is None and k >= len(args) - j - 1:
                return True
    return False


#: parallel の値を取る旗（命令の語の前）
PARALLEL_VAL = {'-j', '--jobs', '-S', '--sshlogin', '-a', '--arg-file', '--colsep', '-d', '--delimiter', '-E', '-I',
                '--replace', '-n', '--max-args', '-N', '--joblog', '--results', '--tmpdir', '--timeout', '--workdir',
                '--wd', '-L', '--max-lines', '-P', '--max-procs', '--halt', '--memfree', '--load', '--delay', '--retries',
                '--env', '--basefile', '--return', '--transfer-file', '--ssh', '--sshloginfile', '--tag-string'}
TERMINALS = CODE_HEADS - {'su', 'runuser', 'script', 'flock', 'watch', 'trap', 'tmux', 'screen', 'parallel', 'entr'}


def code_words(h, args):
    """CODE_HEADS の命令（頭 h・後ろの語 args）が shell の文として流す語の (語, 確かに文か) の並び（#614）: su・runuser・
    script・flock の -c・--command、 watch の後ろの語（-x の無いとき。 つないだ文）、 trap の最初の語（ほかに signal の語が
    あるとき）、 端末の -e・-x・--command・--・-- の後ろ（つないだ文）、 parallel の命令の語（::: の前。 つないだ文）、 entr の
    -s、 tmux・screen の旗でない語（どれが文か読まないので、 確かでない文として、 読めない語を文と見ない）"""
    out, n = [], len(args)
    if h in ('su', 'runuser', 'script', 'flock'):
        k = 0
        while k < n:
            w = args[k]
            v = w.value
            if w.rd and v in ('-c', '--command', '--session-command'):
                out.append((args[k + 1] if k + 1 < n else Word('', '', rd=False), True))
                k += 2
                continue
            if w.rd and v.startswith(('--command=', '--session-command=')):
                out.append((Word(w.raw, v.split('=', 1)[1]), True))
            elif w.rd and re.fullmatch(r'-[A-Za-z]+', v) and 'c' in v[1:]:
                i = v.index('c', 1)
                if i + 1 < len(v):
                    out.append((Word(v[i + 1:], v[i + 1:]), True))
                else:
                    out.append((args[k + 1] if k + 1 < n else Word('', '', rd=False), True))
                    k += 1
            k += 1
        return out
    if h == 'watch':
        k = 0
        while k < n:
            w = args[k]
            v = w.value
            if not w.rd:
                break
            if v == '--':
                k += 1
                break
            if v in ('-x', '--exec'):
                return []                          # 引数の形で流す（git・gh の語の照らしが見る）
            if v.startswith('-'):
                k += 2 if v in ('-n', '--interval', '-q', '--equexit') else 1
                continue
            break
        return [(_join_words(args[k:]), True)] if k < n else []
    if h == 'trap':
        pos = [w for w in args if not (w.rd and w.value == '--')]
        if not pos or (pos[0].rd and pos[0].value in ('-p', '-l', '-P', '-')) or len(pos) < 2:
            return []
        return [(pos[0], True)]
    if h == 'entr':
        return [(args[k + 1] if k + 1 < n else Word('', '', rd=False), True)
                for k, w in enumerate(args) if w.rd and w.value == '-s']
    if h == 'parallel':
        cmd, k = [], 0
        while k < n:
            w = args[k]
            v = w.value
            if w.rd and v in (':::', '::::', ':::+', '::::+'):
                break
            if w.rd and v.startswith('-') and not cmd:
                k += 2 if v in PARALLEL_VAL else 1
                continue
            cmd.append(w)
            k += 1
        return [(_join_words(cmd), True)] if cmd else []
    if h in ('tmux', 'screen'):
        prev = False
        for w in args:
            if w.rd and w.value.startswith('-'):
                prev = len(w.value) == 2
                continue
            if w.rd or not prev:
                out.append((w, False))
            prev = False
        return out
    if h in TERMINALS:
        for k, w in enumerate(args):
            if w.rd and w.value in ('-e', '-x', '--', '--command', '--execute'):
                return [(_join_words(args[k + 1:]), True)] if k + 1 < n else []
            if w.rd and w.value.startswith(('--command=', '--execute=')):
                return [(Word(w.raw, w.value.split('=', 1)[1]), True)]
        return []
    return []


def gitgh_word(w):
    """命令の引数の語 w が、 git・gh の命令の名前か（`git`・`gh` と、 道の最後の部分が git・gh の道〔`/usr/bin/git`〕。
    dir の道は除く。 #614）。 名前（'git'・'gh'）か None"""
    if not w.rd:
        return None
    v = w.value
    if v in ('git', 'gh'):
        return v
    b = base(v)
    if b in ('git', 'gh') and '/' in v and not os.path.isdir(os.path.expanduser(v)):
        return b
    return None


#: git が shell の文・命令として流す設定（-c <名前>=<値>。 値を文として照らす。 #614）
GIT_CODE_KEYS = re.compile(r'core\.(?:pager|editor|sshcommand|fsmonitor|askpass|gitproxy)|sequence\.editor|diff\.external'
                           r'|credential(?:\..*)?\.helper|gpg(?:\..*)?\.program|interactive\.difffilter'
                           r'|uploadpack\.packobjectshook|pager\..*|diff\..*\.(?:textconv|command)'
                           r'|filter\..*\.(?:clean|smudge|process)|merge\..*\.driver|(?:diff|merge)tool\..*\.cmd'
                           r'|remote\..*\.(?:uploadpack|receivepack)', re.S)
#: git が shell の文・命令として流す環境変数（命令の前の代入の値を文として照らす。 #614）
GIT_CODE_ENVS = {'GIT_PAGER', 'GIT_EDITOR', 'GIT_SEQUENCE_EDITOR', 'GIT_SSH_COMMAND', 'GIT_SSH', 'GIT_EXTERNAL_DIFF',
                 'GIT_ASKPASS', 'SSH_ASKPASS', 'PAGER', 'EDITOR', 'VISUAL', 'GIT_PROXY_COMMAND'}


def _flag_vals(ws, longs=(), shorts=(), attached_only=False):
    """語の並びの旗の値の語（`--x <値>`・`--x=<値>`・`-x <値>`・`-x<値>`。 attached_only なら `=`・詰めた形だけ）"""
    out = []
    for k, w in enumerate(ws):
        if not w.rd:
            continue
        v = w.value
        if v in longs or v in shorts:
            if not attached_only:
                out.append(ws[k + 1] if k + 1 < len(ws) else Word('', '', rd=False))
            continue
        for nm in longs:
            if v.startswith(nm + '='):
                out.append(Word(w.raw, v[len(nm) + 1:]))
        for s in shorts:
            if v.startswith(s) and len(v) > len(s) and not v.startswith('--'):
                out.append(Word(w.raw, v[len(s):]))
    return out


def git_code(args, pre=()):
    """git が shell の文・命令として流す語の並び（#614）: 命令を流す設定（GIT_CODE_KEYS）の -c の値・--config-env（読めない）・
    命令の前の GIT_PAGER などの代入の値・submodule foreach の文・bisect run の命令・difftool の -x・grep の -O<文>・rebase の
    -x・filter-branch の文・--upload-pack・--receive-pack・--exec の命令"""
    out = []
    for w in pre:
        m = re.match(r'([A-Za-z_][A-Za-z0-9_]*)=', w.raw)
        if m and m.group(1) in GIT_CODE_ENVS:
            out.append(Word(w.raw, w.value.split('=', 1)[1] if w.rd else w.raw, rd=w.rd))
    i, n = 0, len(args)
    while i < n:
        w = args[i]
        v = w.value
        if w.rd and v == '-c' and i + 1 < n:
            kv = args[i + 1]
            key, eq, val = (kv.value if kv.rd else kv.raw).partition('=')
            if GIT_CODE_KEYS.fullmatch(key.lower()):
                out.append(Word(kv.raw, val[1:] if val.startswith('!') else val, rd=kv.rd))
            i += 2
            continue
        if w.rd and (v == '--config-env' or v.startswith('--config-env=')):
            kv = v[len('--config-env='):] if '=' in v else (args[i + 1].value if i + 1 < n else '')
            if GIT_CODE_KEYS.fullmatch(kv.split('=', 1)[0].lower()):
                out.append(Word(kv, kv, rd=False))   # 値は環境変数から（読めない）
            i += 1 if '=' in v else 2
            continue
        if w.rd and v in GIT_GLOBAL_ARG:
            i += 2
            continue
        if w.rd and v.startswith('-'):
            i += 1
            continue
        break
    if i >= n or not args[i].rd:
        return out
    sub, rest = args[i].value, args[i + 1:]
    if sub == 'submodule':
        k = next((k for k, w in enumerate(rest) if w.rd and w.value == 'foreach'), None)
        if k is not None:
            cmd = rest[k + 1:]
            while cmd and cmd[0].rd and cmd[0].value in ('--recursive', '-q', '--quiet', '--'):
                cmd = cmd[1:]
            if cmd:
                out.append(_join_words(cmd))
    elif sub == 'bisect':
        if len(rest) > 1 and rest[0].rd and rest[0].value == 'run':
            t = _argv_text(rest[1:])
            out.append(Word(t, t))
    elif sub == 'difftool':
        out += _flag_vals(rest, ('--extcmd',), ('-x',))
    elif sub == 'grep':
        out += _flag_vals(rest, ('--open-files-in-pager',), ('-O',), attached_only=True)
    elif sub == 'rebase':
        out += _flag_vals(rest, ('--exec',), ('-x',))
    elif sub == 'filter-branch':
        out += _flag_vals(rest, ('--env-filter', '--tree-filter', '--index-filter', '--parent-filter', '--msg-filter',
                                 '--commit-filter', '--tag-name-filter'))
    if sub in ('fetch', 'pull', 'clone', 'ls-remote', 'archive', 'push', 'remote'):
        out += _flag_vals(rest, ('--upload-pack', '--receive-pack', '--exec'), ('-u',) if sub == 'clone' else ())
    return out


#: 命令の文を引数にとる、 読むだけの命令の旗（rg --pre など。 この旗のある命令は、 読むだけと見ない。 #614）
READ_EXEC = {'rg': ('--pre',), 'sort': ('--compress-program',), 'zip': ('-TT', '--unzip-command'),
             'tar': ('--to-command', '--use-compress-program', '-I', '--checkpoint-action', '--info-script', '-F',
                     '--new-volume-script')}
READ_EXEC['bsdtar'] = READ_EXEC['gtar'] = READ_EXEC['tar']


def read_exec(h, pairs):
    """読むだけの命令 h の語（(値, 読めたか) の並び）に、 命令を流す旗（READ_EXEC）があるか"""
    fl = READ_EXEC.get(h)
    if not fl:
        return False
    for v, r in pairs:
        if not r:
            continue
        for f in fl:
            if v == f or (f.startswith('--') and v.startswith(f + '=')) or (len(f) == 2 and v.startswith(f) and len(v) > 2):
                return True
    return False


def prefix_dirs(pre):
    """命令の頭の飾りの語 pre の、 env の -C・--chdir と sudo の -D・--chdir の移る先の語の並び（命令はその dir で流れる。
    #614）"""
    out, cur, i, n = [], '', 0, len(pre)
    while i < n:
        w = pre[i]
        v = w.value
        if w.rd and not v.startswith('-') and base(v) in PREFIXES:
            cur = base(v)
        elif w.rd and cur in ('env', 'sudo'):
            short = '-C' if cur == 'env' else '-D'
            if v in (short, '--chdir'):
                out.append(pre[i + 1] if i + 1 < n else Word('', '', rd=False))
                i += 2
                continue
            if v.startswith('--chdir='):
                out.append(Word(w.raw, v[len('--chdir='):]))
            elif v.startswith(short) and len(v) > 2:
                out.append(Word(w.raw, v[2:]))
        i += 1
    return out


def _stdin_wr(c, depth):
    """標準入力から文を読む shell（stdin_shell）の命令 c の (読めない形か, 書き込みか): 管とファイルの流し込み（/dev/null の
    ほか）は読めない文、 here-string はその文を読む（heredoc の本文は、 analyze の本文の照らしが読む。 #614）"""
    if c.sep in ('|', '|&') or any(not w.rd or w.value != '/dev/null' for w in c.rin):
        return True, True
    if c.hs:
        return True, any((not w.rd) or analyze(w.value, depth + 1).wr for w in c.hs)
    return False, False


def _sed_scan(p):
    """sed の文 p の (命令を流すか〔e の命令・s の e の旗〕, 書くファイルの並び〔w・W の命令・s の w の旗〕)。 文の形を
    読み切れない所は、 そこから後を見ない（#614）"""
    i, n, ex, wf = 0, len(p), False, []

    def to_eol(k):
        e = p.find('\n', k)
        return n if e < 0 else e

    while i < n:
        ch = p[i]
        if ch in ' \t\n;{}!':
            i += 1
            continue
        if ch.isdigit() or ch in '$,~+':           # 番地
            i += 1
            continue
        if ch == '/' or (ch == '\\' and i + 1 < n):
            d = '/' if ch == '/' else p[i + 1]
            j = i + 1 if ch == '/' else i + 2
            while j < n and p[j] != d:
                j += 2 if p[j] == '\\' else 1
            i = j + 1
            continue
        if ch in 'sy' and i + 1 < n and p[i + 1] not in '\\\n ' and not p[i + 1].isalnum():
            d, j, parts = p[i + 1], i + 2, 0
            while j < n and parts < 2:
                if p[j] == '\\':
                    j += 2
                    continue
                if p[j] == d:
                    parts += 1
                j += 1
            if ch == 's':
                m = re.match(r'[gpiImMe0-9]*', p[j:])
                fl = m.group(0)
                if 'e' in fl:
                    ex = True
                j += m.end()
                if j < n and p[j] == 'w':
                    k = to_eol(j)
                    wf.append(p[j + 1:k].strip())
                    j = k
            i = j
            continue
        if ch in 'aicrRbtTvq:QlLF#=dDgGhHnNpPxz':
            i = to_eol(i) if ch in 'aicrR:#' else i + 1
            if ch in 'btTvqQlL':                   # 名札・数の引数（; か改行まで）
                while i < n and p[i] not in ';\n}':
                    i += 1
            continue
        if ch in 'wW':
            k = to_eol(i)
            wf.append(p[i + 1:k].strip())
            i = k
            continue
        if ch == 'e':
            ex = True
            i = to_eol(i)
            continue
        break                                      # 読み切れない形（ここから後は見ない）
    return ex, [f for f in wf if f]


def _sed_progs(args):
    """sed の語（Word の並び）の文の並び（-e・--expression・-f の無いときの最初の旗でない語）"""
    progs, skip = [], False
    for k, w in enumerate(args):
        if skip:
            skip = False
            continue
        if w.rd and w.value in ('-e', '--expression'):
            if k + 1 < len(args):
                progs.append(args[k + 1])
            skip = True
        elif w.rd and w.value.startswith('--expression='):
            progs.append(Word(w.raw, w.value.split('=', 1)[1]))
        elif w.rd and w.value.startswith('-e') and len(w.value) > 2:
            progs.append(Word(w.raw, w.value[2:]))
    if not progs and not any(w.rd and (w.value in ('-f', '--file') or w.value.startswith(('--file=', '-f')))
                             for w in args):
        first = next((w for w in args if not (w.rd and w.value.startswith('-'))), None)
        if first is not None:
            progs.append(first)
    return progs


def exec_code(h, args):
    """読むだけの命令が、 引数の文を shell で流す語の並び（tar の --to-command・--checkpoint-action=exec=・zip の -TT と
    --unzip-command・sed の e〔流す文を読めないので、 読めない語〕。 #614）"""
    out = []
    if h in ('tar', 'bsdtar', 'gtar'):
        out += _flag_vals(args, ('--to-command',))
        for w in _flag_vals(args, ('--checkpoint-action',)):
            if w.value.startswith('exec='):
                out.append(Word(w.raw, w.value[5:], rd=w.rd))
            elif not w.rd:
                out.append(w)
    elif h == 'zip':
        out += _flag_vals(args, ('--unzip-command', '-TT'))
    elif h == 'sed':
        for w in _sed_progs(args):
            if _sed_scan(_sed_text(w))[0]:
                out.append(Word(w.raw, w.value, rd=False))
    return out


def _sed_text(w):
    """sed の文の語 w の字（読めない語は、 展開の所を数に置き換える。 `sed -n "${n}p"`・`"$((s+1)),$((s+5))p"` の番地。
    展開の値で命令の字を作る形は、 わざと組む形として見ない〔#481〕。 #614）"""
    if w.rd:
        return w.value
    t = w.raw
    for _ in range(4):
        t2 = re.sub(r'\$\(\([^()]*\)\)|\$\([^()]*\)|\$\{[^{}]*\}|\$[A-Za-z_][A-Za-z0-9_]*|\$[0-9@*#?$!-]|`[^`]*`', '1', t)
        if t2 == t:
            break
        t = t2
    return re.sub(r'''['"]''', '', t)


#: `--` の後ろの語を命令と見ない命令（`--` は旗の終わりの印。 #614）
NOT_DD = {'cp', 'mv', 'ln', 'install', 'rsync', 'scp', 'rm', 'unlink', 'shred', 'truncate', 'touch', 'chmod', 'chown',
          'chgrp', 'chattr', 'setfacl', 'rmdir', 'tee', 'dd', 'find', 'kill', 'pkill', 'pgrep', 'set', 'exec', 'getopt',
          'getopts', 'trap', 'tmux', 'screen', 'watch', 'su', 'runuser', 'script', 'flock', 'parallel'} | TERMINALS


def dd_rest(h, ws):
    """知らない道具（`python3 <道具> run -- <命令>`・`uv run -- <命令>` など）の `--` の後ろの、 命令として流しうる語の文。 無ければ
    None（#614）"""
    if h in DATA_HEADS or h in READ_HEADS or h in NOT_DD or h in SHELLS or h in MOVES or h in ('git', 'gh', 'eval') \
            or h in REMOTE_SHELLS:
        return None
    for k in range(1, len(ws)):
        w = ws[k]
        if w.rd and w.value == '--':
            rest = ws[k + 1:]
            # 後ろの最初の語が命令の名前（git・gh・shell と、 PATH にある物・実行できるファイル）のときだけ命令と見る（`<道具> --
            # "$x" a.md` のような、 旗の終わりの印の後ろの引数は命令と見ない）
            if not rest or not rest[0].rd or rest[0].value.startswith('-'):
                return None
            v = rest[0].value
            if not (v in ('git', 'gh') or base(v) in SHELLS or base(v) in CODE_HEADS or shutil.which(v)):
                return None
            ws2 = strip_head(rest)[0]               # 頭の飾り（nice・timeout など）の後ろの命令の名前を読めない形
            if not ws2 or head_of(ws2) is None:     # （`-- nice -n 15 $PY x.py`）は、 命令として照らさない
                return None
            return ' '.join(shlex.quote(x.value) if x.rd else x.raw for x in rest)
    return None


def remote_code(args):
    """ssh の後ろの語から、 別の機械で流す命令の文（読めなければ None。 命令が無ければ ''）"""
    j = 0
    while j < len(args):
        w = args[j]
        if not w.rd:
            return None
        v = w.value
        if v == '--':
            j += 1
            break
        if v.startswith('-') and len(v) > 1:
            j += 2 if (v[-1] in SSH_VAL and len(v) == 2) else 1
            continue
        break
    rest = args[j + 1:]
    if any(not w.rd for w in rest):
        return None
    return ' '.join(w.value for w in rest)


# ------------------------------------------------------------------ 読めない形と書き込み（#472 の 2-A）
class Analysis:
    __slots__ = ('lx', 'cx', 'wr', 'uhead')

    def __init__(self, lx, cx, wr, uhead=''):
        self.lx, self.cx, self.wr, self.uhead = lx, cx, wr, uhead   # uhead: 読めない命令の頭（止める文に出す）


_ANALYZED = {}


#: for の頭の値に使える字（空白・glob の字・引用・展開の字を含まない。 引用しなくても 1 語のまま割れない。 #631）
LOOP_VAL = re.compile(r'[A-Za-z0-9_./@%+,:=~-]+')


def _bare_names(raw, quoted_too=False):
    """語の引用しない展開の名前の並び（`$NAME`・`${NAME}` だけ）。 ほかの形の引用しない展開（置換・`${x:-…}`・`$1`・
    `{a,b}` など）があれば None。 quoted_too なら、 二重引用の中の展開も同じに数える"""
    out, q, i, n = [], '', 0, len(raw)
    while i < n:
        ch = raw[i]
        if q == "'":
            q = '' if ch == "'" else q
        elif ch == '\\':
            i += 2
            continue
        elif ch == '"':
            q = '' if q == '"' else '"'
        elif q == '' and ch == "'":
            q = "'"
        elif ch == '`' and (q == '' or quoted_too):
            return None
        elif ch == '$' and (q == '' or (quoted_too and q == '"')):
            m = re.match(r'\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})', raw[i:])
            if not m:
                return None
            out.append(m.group(1) or m.group(2))
            i += len(m.group(0))
            continue
        elif ch == '{' and q == '' and re.match(r'\{[^{}]*(?:,|\.\.)[^{}]*\}', raw[i:]):
            return None
        i += 1
    return out


#: 変数の名前を語に取って、 その変数を替える・外へ渡す命令（`read r`・`printf -v r`・`export r` など。 #635）
VAR_HEADS = {'read', 'mapfile', 'readarray', 'getopts', 'declare', 'typeset', 'local', 'export', 'readonly', 'unset',
             'let', 'printf', 'eval', 'select', 'for', 'source', '.'}


def var_changed(lx, name, keep=None):
    """変数 name を、 文のどこかで替えうる・外へ渡しうるか（代入・`read r`・`while read r`・`do read r`・`printf -v r`・
    `mapfile r`・`export r`・算術の `r++`・`${r:=…}` など。 頭の制御の語〔do・while など〕の後ろの命令も見る）。 名前だけの
    語は、 替える命令の語として見る（止める側）。 keep: 数えない語（for の名前の語。 #635 の Reviewer B の MAJOR-3）"""
    e = re.escape(name)
    form = re.compile(r'(?:\+\+|--)' + e + r'|' + e + r'(?:\[[^]]*\])?(?:\+\+|--|[-+*/%&|^]?=.*)?|-v' + e, re.S)
    ident = re.compile(r'(?<![A-Za-z0-9_${])' + e + r'(?![A-Za-z0-9_])')
    dflt = re.compile(r'\$\{' + e + r'(?:\[[^]]*\])?:?=')
    for c in lx.cmds:
        ws, envs, ctl = strip_head(c.words)
        if name in envs:
            return True
        h = head_of(ws)
        for w in c.words:
            if w is keep:
                continue
            v = w.value if w.rd else w.raw
            if form.fullmatch(v) or dflt.search(w.raw) or (h in VAR_HEADS and not v.startswith('-') and ident.search(v)):
                return True                    # 旗の語（`read -r l` の -r）は名前と見ない（`printf -vr` は form が見る）
    return False


def var_indirect(lx):
    """文に、 変数を名前を介して読む・替える語（`${!x}`・`printf -v $n`・`read $n`・`declare -n`・`export $n` など、 変数の
    名前を取る命令の読めない語）・IFS を替える命令・source・`.`・eval があるか（for の変数の値を、 その名前を書かずに読む・
    替える・語の割り方を替える。 #635 の Reviewer B の MINOR-4）"""
    ifs = re.compile(r'(?<![A-Za-z0-9_${])IFS(?![A-Za-z0-9_])')
    for c in lx.cmds:
        ws, envs, ctl = strip_head(c.words)
        if (not ws and 'IFS' in envs) or (head_of(ws) in VAR_HEADS and any(ifs.search(w.raw) for w in ws[1:])) \
                or any(re.search(r'\$\{IFS:?=', w.raw) for w in c.words):
            return True                            # IFS を替える（`IFS= read …` のような命令だけの代入は、 その命令だけに効く）
    for c in lx.cmds:
        if any('${!' in w.raw for w in list(c.words) + [w for op, w in c.wt] + list(c.hs)):
            return True
        ws = strip_head(c.words)[0]
        h = head_of(ws)
        if h in ('source', '.', 'eval'):
            return True
        if h in VAR_HEADS and h not in ('for', 'select'):
            args = ws[1:]
            if h == 'printf':
                vs = [k for k, w in enumerate(args) if w.rd and w.value.startswith('-v')]
                if any(not (args[k].value != '-v' or (k + 1 < len(args) and args[k + 1].rd)) for k in vs) \
                        or any(not w.rd and w.raw.startswith('-v') for w in args):
                    return True
            elif any(not w.rd for w in args) or any(w.rd and re.fullmatch(r'-[A-Za-z]*n[A-Za-z]*', w.value) for w in args):
                return True
    return False


def loop_body(lx, k):
    """lx.cmds[k]（for の頭の命令）の本文の命令の位置の範囲（do から done の前まで）"""
    d0, j = lx.cmds[k].depth, k + 1
    while j < len(lx.cmds) and lx.cmds[j].depth > d0:
        j += 1
    return range(k + 1, j)


def safe_loop_vars(lx):
    """for の頭の値がどれも字の値（LOOP_VAL）の変数を、 その for の本文の命令の語の引用しない展開から外す（`for r in a .github;
    do git -C ~/MirumeAI/$r status; done` の `$r` は割れない 1 語。 引用した変数と同じに見る。 #631）。 外すのは、 語の展開が
    その変数だけで、 値ごとに広げた値（alts）がどれも 1 語に読めて、 旗の形（`-` で始まる語・値）でも git の `-c`・
    `--config-env` の値でもなく、 引用しない glob の字の無い語だけ。 値を読めない for（置換・glob の字・`in` の無い形）・
    同じ名前の for が 2 つ・文のどこかで替える変数（var_changed）・別名や関数を作る文（renamed）・eval のある文は外さない
    （12-a のまま止める）。 -C の値の基の場所を読めない・-C を重ねた形は、 場所を読む所（check_bash）で引用しない語に戻す
    （#635 の Reviewer B の MAJOR-3）。 引用した語（`"$r"`）も alts を持つ（-C の値を値ごとに読む）"""
    if 'renamed' in lx.flags or var_indirect(lx):
        return
    loops = {}
    for k, c in enumerate(lx.cmds):
        ws = strip_head(c.words)[0]
        if ws and ws[0].rd and not ws[0].quoted and ws[0].value == 'eval':
            return
        if len(ws) >= 3 and ws[0].rd and ws[0].value == 'for' and ws[1].rd and ws[2].rd and ws[2].value == 'in':
            vals = ws[3:]
            ok = bool(vals) and all(w.rd and LOOP_VAL.fullmatch(w.value) and not w.quoted for w in vals)
            n = ws[1].value
            loops[n] = (ok and n not in loops, k, ws[1], [w.value for w in vals])   # 同じ名前の for が 2 つなら外さない
    for n, (ok, k, nw, values) in loops.items():
        if not ok or var_changed(lx, n, nw):
            continue
        for j in loop_body(lx, k):
            ws = lx.cmds[j].words
            if not _plain_head(strip_head(ws)[0]):
                continue                           # 道の付いた・引用した命令の名前（`~/x/git`）の語は外さない（MINOR-2）
            for i, w in enumerate(ws):
                if w.rd or w.raw.startswith('-') or (w.bare and glob_word(w)):
                    continue
                if i and ws[i - 1].rd and ws[i - 1].value in ('-c', '--config-env'):
                    continue                       # git の設定の値（外から渡す設定）は字の値でも引用しない語のまま
                got = _bare_names(w.raw, True)
                if not got or set(got) != {n}:
                    continue                       # ほかの変数・置換を含む語は値を作れない
                alts = []
                for v in values:
                    t = re.sub(r'\$(?:' + n + r'(?![A-Za-z0-9_])|\{' + n + r'\})', v, w.raw)
                    try:
                        parts = shlex.split(t)
                    except ValueError:
                        parts = []
                    if len(parts) != 1 or parts[0].startswith('-'):
                        alts = None
                        break
                    a = parts[0]
                    if HOME and (t == '~' or t.startswith('~/')):     # 引用しない頭の ~ は家の道
                        a = HOME + a[1:]
                    alts.append(a)
                if alts is None:
                    continue
                w.alts = alts
                if w.bare:
                    w.bare, w.freed = False, True


def analyze(text, depth=0, top=False):
    """(読めない形か, 書き込みがあるか)。 置換・包み・shell に渡す heredoc の中も読む。 読めない文は、 書き込みの
    ある読めない形と見る（止める側）"""
    key = (text, depth > 0, top)
    if key in _ANALYZED:
        return _ANALYZED[key]
    if depth > 6:
        return Analysis(None, True, True)
    try:
        lx = parse(text, top)
    except Unreadable:
        r = Analysis(None, True, True)
        _ANALYZED[key] = r
        return r
    safe_loop_vars(lx)
    cx = bool(lx.flags & CX_FLAGS)
    wr, uhead = False, ''
    for k, c in enumerate(lx.cmds):
        for t in c.subs:
            sa = analyze(t, depth + 1)
            wr, uhead = sa.wr or wr, uhead or sa.uhead
        ws, envs, ctl = strip_head(c.words)
        if ctl:
            cx = True
        if not ws:
            continue
        h = head_name(ws[0])
        if h is None:
            cx, wr = True, True                    # 読めない命令の頭（中身が git かもしれない）
            uhead = uhead or ws[0].raw[:60]
            continue
        args = ws[1:]
        if h in MOVES:
            continue
        pre = c.words[:len(c.words) - len(ws)]
        if h == 'git':
            wr = git_write(args) or wr
            for code in git_code(args, pre):       # git が流す文（-c core.pager=… など）は中身を照らす（#614）
                if not code.rd or analyze(code.value, depth + 1).wr:
                    cx = wr = True
        elif h == 'gh':
            wr = gh_write(args) or wr
        elif h in SHELLS:
            code, j = shell_code(args, h)
            if code is not None:
                cx = True
                wr = (not code.rd) or analyze(code.value, depth + 1).wr or wr
            elif j >= len(args):                   # 標準入力（管・here-string・ファイルの流し込み）で shell に渡す文
                scx, swr = _stdin_wr(c, depth)
                cx, wr = cx or scx, wr or swr
        elif h == 'eval':
            cx = True
            if any(not w.rd for w in args):
                wr = True
            else:
                wr = analyze(' '.join(w.value for w in args), depth + 1).wr or wr
        elif h in REMOTE_SHELLS:
            code = remote_code(args)
            if code is None or code:
                cx = True
                wr = code is None or analyze(code, depth + 1).wr or wr
        elif h not in DATA_HEADS:
            for j, w in enumerate(args):           # find -exec・parallel などに渡した git・gh（道の付いた名前も。 #614）
                g = gitgh_word(w)
                if g:
                    cx = True                      # 命令が中で流す git・gh（包みと同じに扱う）
                    rest = args[j + 1:]
                    wr = (git_write(rest) if g == 'git' else gh_write(rest)) or wr
            code = wrapped_code(args)              # 命令が中で流す shell の文（`<命令> sh -c "<文>"`。 包みと同じに扱う）
            if code is not None:
                cx = True
                wr = (not code.rd) or analyze(code.value, depth + 1).wr or wr
            else:
                code = wrapped_code(args, guess=True)   # 名前を読めない shell の -c の文（`strace -f $SHELL -c …`。 #614）
                if code is not None and analyze(code.value, depth + 1).wr:
                    cx = wr = True
                if stdin_shell(ws):                # 包みの shell に標準入力で渡す文（`… | strace -f bash`。 #614）
                    scx, swr = _stdin_wr(c, depth)
                    cx, wr = cx or scx, wr or swr
            for code, sure in (code_words(h, args) if h in CODE_HEADS else ()):
                if not code.rd:                    # 文を受けて流す命令（su -c・watch・trap・tmux など。 #614）
                    cx, wr = cx or sure, wr or sure
                    continue
                sa = analyze(code.value, depth + 1)
                if sa.lx is None and not sure:
                    continue                       # 文か確かでない語（tmux の名前など）で、 読めない物は文と見ない
                if sa.wr:
                    cx = wr = True
            if h in STDIN_CODE_HEADS and any(w.rd and w.value.startswith('-f') for w in args):
                cx = wr = True                     # at -f <ファイル>（読めない文）
            for code in exec_code(h, args):        # tar --to-command・zip -TT・sed の e の文（#614）
                if not code.rd or analyze(code.value, depth + 1).wr:
                    cx = wr = True
            rest = dd_rest(h, ws)                  # 道具の `--` の後ろの命令（#614）
            if rest is not None and analyze(rest, depth + 1).wr:
                cx = wr = True
    for hd in lx.hds:                              # shell に渡す本文は命令の文として読む
        ws = strip_head(hd.cmd.words)[0] if hd.cmd else []
        h = head_of(ws) or ''
        if h in SHELLS or h == 'eval' or not ws or stdin_shell(ws):
            wr = analyze(hd.body, depth + 1).wr or wr
        elif not hd.quoted:                        # 展開される本文の置換は、 本文を渡す前に流れる
            try:
                for t in find_subs(hd.body):
                    wr = analyze(t, depth + 1).wr or wr
            except Unreadable:
                wr = True
    r = Analysis(lx, cx, wr, uhead)
    _ANALYZED[key] = r
    return r


# ------------------------------------------------------------------ git の場所の補助
def git_run(args, cwd=None):
    try:
        r = subprocess.run(['git'] + args, capture_output=True, text=True, timeout=10, cwd=cwd)
        return r.returncode, r.stdout
    except Exception:
        return 1, ''


def gitc(target, *a):
    """git -C <target> …（target が読めない・無い dir なら失敗）"""
    if target is None:
        return 1, ''
    return git_run(['-C', target] + list(a))


def cur_branch(t):
    rc, o = gitc(t, 'symbolic-ref', '--quiet', '--short', 'HEAD')
    if rc == 0:
        return o.strip()
    rc, o = gitc(t, 'rev-parse', '--abbrev-ref', 'HEAD')
    return o.strip() if rc == 0 else ''


def upstream(t):
    rc, o = gitc(t, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}')
    return o.strip() if rc == 0 else ''


def git_config(t, key):
    rc, o = gitc(t, 'config', '--get', key)
    return o.strip() if rc == 0 else ''


def isdir(p):
    return p is not None and os.path.isdir(p)


# ------------------------------------------------- Core の置き場（development-docs#1064）
# **外観検査の 2 つの Core（GDM-inspection・GDM-inspection-engine）を変えるのは、 プラットフォームの
# セッションだけ。** その作業は共通ルールの clone の隣（家の下の MirumeAI/。 開発の標準の 1 章）で行う。
# 案件のフォルダなど、 その外では次を止める:
#   - Core の clone を作る（git clone・gh repo clone。 作る先がその外のとき）
#   - Core の作業ツリーを作る・動かす（git worktree add・move）
#   - Core の Repository の commit を作る・送る・取る（commit・merge・rebase・cherry-pick・revert・am・
#     pull・push・fetch・remote update。 案件のフォルダの今ある Core の clone は、 組が読む作業ツリーの元
#     なので fetch もしない）。 Core の Repository の URL へ、 その外から push するのも止める
# 止めない物: 読むだけの操作・Core の Issue と Pull Request の操作（gh issue・gh pr）・マシンビジョンの Core（#1064 の
# 決定の外）・案件の顧客 Repository・片付けの worktree remove と prune（消すのは人が名指しして承認した物だけ。 決まりの
# 文で守る）。 Core の Repository かは、 Repository の remote の URL（url と pushurl）で見分ける。 置き場は、 作業ツリーの
# 根と共通の .git の**実の道**（リンクを辿った後）の両方が、 家の下の MirumeAI/ の下かで見分ける。 Core の前の名前
# （GitHub が今の Core へ転送する）も Core と読む。 -C・cd の先が読めないときは、 Core の Repository かを決められないので、
# Core の照らしは通し、 ほかの項目と同じく決まりの文に任せる（そのような場所の commit は、 Branch の照らしが Branch を
# 読めずに止める）。 Core と分かっていて、 作る先や動かす先が読めないときは止める
CORE_NAMES = ('mirumeai/gdm-inspection', 'mirumeai/gdm-inspection-engine', 'mirumeai/pdm',
              'mirumeai/image-acquisition-pdm')


def core_url(u):
    """u が外観検査の Core の Repository を指すか（URL・scp の形・gh の owner/repo の形。 前の名前も）"""
    u = u.lower().rstrip('/')
    if u.endswith('.git'):
        u = u[:-4]
    u = u.rstrip('/')
    return any(u == n or u.endswith('/' + n) or u.endswith(':' + n) for n in CORE_NAMES)


def repo_is_core(p):
    if not isdir(p):
        return False
    rc, o = gitc(p, 'config', '--local', '--get-regexp', r'^remote\..*\.(url|pushurl)$')
    return any(core_url(line.split(' ', 1)[1] if ' ' in line else '') for line in o.splitlines())


def under_core_home(p):
    """p の道が、 家の下の MirumeAI/ の下か（どちらも実の道で比べる。 MirumeAI/ そのものは含まない）"""
    if not HOME or not p:
        return False
    h = os.path.realpath(os.path.join(HOME, 'MirumeAI'))
    q = os.path.realpath(p)
    return (q + '/').startswith(h + '/') and len(q) > len(h)


def repo_in_core_home(p):
    rc, top = gitc(p, 'rev-parse', '--show-toplevel')
    rc2, common = gitc(p, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    if rc or rc2 or not top.strip() or not common.strip():
        return False
    return under_core_home(top.strip()) and under_core_home(common.strip())


def place_of(p, base):
    """命令の中の道を、 base（-C か cd の先）から見た道にする。 頭の `~`・`$HOME`・`${HOME}` は家の道として読む。
    読めない（ほかに $・` がある・空）ときは空"""
    if p == '~':
        p = HOME
    elif p.startswith('~/'):
        p = HOME + '/' + p[2:]
    for k in ('$HOME', '${HOME}'):
        if p == k:
            p = HOME
        elif p.startswith(k + '/'):
            p = HOME + '/' + p[len(k) + 1:]
    if '$' in p or '`' in p or not p:
        return ''
    if base is None or '$' in base or '`' in base:
        return ''
    return p if p.startswith('/') else base + '/' + p


def clone_default_dir(u):
    u = u.rstrip('/')
    if u.endswith('.git'):
        u = u[:-4]
    return u.rsplit('/', 1)[-1].rsplit(':', 1)[-1]


def core_dest_check(what, dest):
    if not dest:
        raise Deny(what + '（作る先の道を読めない）', CORE_HINT)
    if not under_core_home(dest):
        raise Deny(what + '（共通ルールの clone の隣の外に作る）', CORE_HINT)


# ---- 読み込み元の clone（#594 の G-2）
def rs_roots():
    """読み込み元の clone の根（実の道）。 家の下の MirumeAI/development-docs・MirumeAI/.github と、 個人の設定の
    フックが指すガードの clone（家の .claude/settings.json・settings.local.json の `<道>/.claude/hooks/`）"""
    if not HOME:
        return []
    out = {os.path.realpath(os.path.join(HOME, 'MirumeAI', n)) for n in ('development-docs', '.github')}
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
                out.add(os.path.realpath(p))
    return sorted(out)


RS = rs_roots()


def in_rs(p):
    """p の道の Repository の作業ツリーの根が、 読み込み元の clone か（その clone から作った作業ツリーは当たらない）"""
    if not RS or not isdir(p):
        return False
    rc, top = gitc(p, 'rev-parse', '--show-toplevel')
    return rc == 0 and top.strip() in RS


def rs_change(s, rest):
    """子命令 s（後ろは引数）が、 作業ツリー・HEAD・その元になる設定（upstream・remote）を変えうるか。 通すのは、
    fetch（今の Branch を書き換える -u を除く）・引数の無い pull --ff-only・読むだけの命令・作業ツリーの追加と片付け"""
    if s in ('checkout', 'switch'):
        return len(rest) > 0
    if s in ('restore', 'reset', 'read-tree', 'checkout-index', 'update-index', 'mv', 'rm', 'add', 'stage', 'am',
             'cherry-pick', 'revert', 'merge', 'rebase', 'commit', 'bisect', 'filter-branch', 'mergetool',
             'send-pack', 'http-push'):
        return True
    if s == 'clean':
        for a in rest:
            if a in ('--dry-run', '-n'):
                return False
            if a.startswith('--'):
                continue
            if a.startswith('-') and 'n' in a:
                return False
        return True
    if s == 'stash':
        return (rest[0] if rest else '') not in ('list', 'show')
    if s == 'apply':
        ok = False
        for a in rest:
            if a in ('--check', '--stat', '--numstat', '--summary'):
                ok = True
            elif a in ('--apply', '--index', '--cached', '-3', '--3way', '--intent-to-add', '-N'):
                return True
        return not ok
    if s == 'sparse-checkout':
        return (rest[0] if rest else '') != 'list'
    if s == 'submodule':
        return (rest[0] if rest else '') not in ('', 'status', 'summary')
    if s == 'replace':
        r0 = rest[0] if rest else ''
        return not (r0 in ('', '-l', '--list') or r0.startswith('--format='))
    if s == 'symbolic-ref':
        pos = 0
        for a in rest:
            if a in ('-d', '--delete'):
                return True
            if not a.startswith('-'):
                pos += 1
        return pos >= 2
    if s == 'pull':                                # 引数の無い pull --ff-only（出力の旗だけを足せる）のほかは止める
        ok = False
        for a in rest:
            if a == '--ff-only':
                ok = True
            elif a in ('-q', '--quiet', '-v', '--verbose', '--progress', '--no-progress', '--stat', '--no-stat', '-n',
                       '--no-rebase', '--prune', '-p', '--no-tags', '-4', '-6', '--ipv4', '--ipv6',
                       '--no-recurse-submodules'):
                pass
            else:
                return True
        return not ok
    if s == 'fetch':                               # 今の Branch を書き換えうる -u（--update-head-ok）だけを止める
        for a in rest:
            if a.startswith('--update-h'):
                return True
            if a.startswith('--'):
                continue
            if a.startswith('-') and 'u' in a:
                return True
        return False
    if s == 'config':                              # 書き込みの形（読む形〔--get など・get・list・名前だけ〕のほか）
        pos, rd, wr, skip = 0, False, False, False
        for a in rest:
            if skip:
                skip = False
                continue
            if a in ('--get', '--get-all', '--get-regexp', '--get-urlmatch', '--get-color', '--get-colorbool', '-l',
                     '--list'):
                rd = True
            elif a in ('--add', '--replace-all', '--unset', '--unset-all', '--rename-section', '--remove-section', '-e',
                       '--edit'):
                wr = True
            elif a in ('-f', '--file', '--blob', '--type', '--default', '--comment', '--value'):
                skip = True
            elif a.startswith('-'):
                pass
            else:
                pos += 1
                if pos == 1:
                    if a in ('get', 'list'):
                        rd = True
                    elif a in ('set', 'unset', 'rename-section', 'remove-section', 'edit'):
                        wr = True
        return wr or (not rd and pos >= 2)
    if s == 'remote':
        for a in rest:
            if a.startswith('-'):
                continue
            return a in ('add', 'rename', 'remove', 'rm', 'set-head', 'set-branches', 'set-url')
        return False
    if s == 'branch':
        return any(a in ('-u', '--set-upstream-to', '--unset-upstream', '--set-upstream')
                   or a.startswith('--set-upstream-to=') for a in rest)
    return git_builtins() is not None and not is_git_builtin(s)   # 組み込みでない子命令（中身を読めない）


def git_alias(name, target, cli):
    """name が git の別名なら中身（別名でない・組み込みの子命令なら None）。 別名は、 命令の文の `-c alias.<名前>=…`
    （後の物が勝つ）と、 その場所の Repository・家・機械の設定から読む"""
    n = name.lower()
    v = ''
    for k, val in reversed(cli):
        if k == 'alias.' + n:
            v = val
            break
    if not v:
        v = git_config(target if isdir(target) else '/', 'alias.' + n)
    if not v or is_git_builtin(name):
        return None
    return v


# ------------------------------------------------------------------ 方針: git の命令を場所ごとに照らす
COMMIT_FAMILY = ('commit', 'merge', 'rebase', 'cherry-pick', 'revert', 'am')


def cval(w):
    """照らしに使う語の値。 読めない語は頭に $ を付ける（作業 Branch の名前・道の照らしに当たらない）"""
    return w.value if w.rd else '$' + w.value


def _alts_unread(args, place):
    """git の全体の旗の -C の値のうち、 for の頭の値ごとに広げた値（alts）で道を作れない語の並び: その後ろにも -C がある
    （重ねた形）・前の -C か場所を読めず、 値が相対の道（`cd $X` の後の `-C $r`・`-C "$W" -C $r`）。 #635"""
    out, target, seen, i, n = [], place, None, 0, len(args)
    while i < n:
        t = cval(args[i])
        if t == '-C':
            nv = args[i + 1] if i + 1 < n else None
            if nv is not None:
                if seen is not None:
                    out.append(seen)                # alts の値の後ろに -C を重ねた
                    seen = None
                if not nv.rd:
                    if nv.freed and nv.alts is not None:
                        if target is None and any(not a.startswith('/') for a in nv.alts):
                            out.append(nv)
                        else:
                            seen = nv
                    target = None
                elif nv.value.startswith('/'):
                    target = os.path.normpath(nv.value)
                elif target is not None:
                    target = os.path.normpath(os.path.join(target, nv.value))
            i += 2
            continue
        if t in GIT_GLOBAL_ARG:
            i += 2
            continue
        if t.startswith('-'):
            i += 1
            continue
        break
    return out


def check_git(args, envs, place, switched, exported, mode='live'):
    """git の後ろの語 args を、 場所 place（None は読めない場所）で照らす。 止めるなら Deny。 mode: live（今流れる命令）・
    dead（移れない cd の後ろの並び）・str（python のコードの、 shell の命令を流す関数の文字列）・raw（後で流れうる本文・コードの
    命令の形の行・ほかの命令の引数の git。 名指しした書き込みと今の場所の Branch だけを照らす）。 dead・str・raw は、 前の
    読み方〔読み手 B〕と同じく、 場所を読めないことと前の命令の切り替えでは止めない。 raw は読み込み元の clone の照らしもしない"""
    if git_builtins() is None:
        # 組み込みの一覧を取れない git では、 git が別名より先に使う組み込みを見分けられない。 別名を解く前の
        # 子命令でも先に調べる（解いた子命令と元の子命令の両方。 #472）
        _check_git(args, envs, place, switched, exported, False, mode)
    _check_git(args, envs, place, switched, exported, True, mode)


def _check_git(args, envs, place, switched, exported, resolve, mode='live'):
    target = place
    cli = []                                       # 命令の文の `-c alias.<名前>=<中身>`（#472）
    other = ''                                     # --git-dir・--work-tree・GIT_DIR などで別の Repository を指した
    alt_targets = []                               # 読めない -C の値を、 for の頭の値ごとに広げた道（#631）
    if any(e in GIT_ENVS for e in envs) or exported & GIT_ENVS:
        other = 'GIT_DIR'
    i, n = 0, len(args)
    while i < n:
        w = args[i]
        t = cval(w)
        # git 全体の旗（-C・-c・--git-dir・--work-tree など）は、 **子命令の前だけ**
        if t == '-C':
            nv = args[i + 1] if i + 1 < n else None
            if nv is not None:
                if not nv.rd:
                    # for の頭が字の値だけの変数の値は、 値ごとに読む（読み込み元の clone を指す値があれば下で止める。 #631）
                    base_t = target
                    alt_targets += [os.path.normpath(a if a.startswith('/') else os.path.join(base_t, a))
                                    for a in (nv.alts or []) if a.startswith('/') or base_t is not None]
                    target = None
                elif nv.value.startswith('/'):
                    target = os.path.normpath(nv.value)
                elif target is not None:
                    target = os.path.normpath(os.path.join(target, nv.value))
            i += 2
            continue
        if t == '-c':
            kvw = args[i + 1] if i + 1 < n else Word('', '')
            kv = cval(kvw).lower()
            if kv.startswith('push.followtags'):
                raise Deny('タグの push (git -c push.followTags)', TAG_HINT_KEEP)
            if kv.startswith('push.default=') and kv not in ('push.default=simple', 'push.default=current',
                                                             'push.default=upstream'):
                raise Deny('設定で送り先が決まる push (git -c ' + kv + ')', '対象: ' + str(target))
            if re.match(r'remote\..*\.push=', kv, re.S):
                raise Deny('設定で送り先が決まる push (git -c remote.<名前>.push)', '対象: ' + str(target))
            if re.match(r'alias\..*=', kv, re.S):
                cli.append((kv.split('=', 1)[0], cval(kvw).split('=', 1)[1]))
            if kv.startswith('core.worktree='):    # 作業ツリーを別の場所にする（--work-tree と同じに扱う。 #614）
                other = '-c core.worktree'
            i += 2
            continue
        if t in ('--git-dir', '--work-tree'):
            other = t
            i += 2
            continue
        if t.startswith(('--git-dir=', '--work-tree=')):
            other = t.split('=', 1)[0]
            i += 1
            continue
        if t in ('--namespace', '--super-prefix', '--attr-source'):
            i += 2
            continue
        if t.startswith(('--namespace=', '--super-prefix=', '--attr-source=', '--exec-path=')):
            i += 1
            continue
        if t == '--config-env' or t.startswith('--config-env='):   # --config-env=<名前>=<環境変数>
            if t == '--config-env':
                kv = cval(args[i + 1]) if i + 1 < n else ''
                i += 2
            else:
                kv = t[len('--config-env='):]
                i += 1
            kn = kv.split('=', 1)[0].lower()
            if kn in ('push.followtags', 'push.default') or re.fullmatch(r'remote\..*\.push|branch\..*\.merge', kn, re.S):
                raise Deny('設定を外から渡す push の設定 (git --config-env ' + kn + ')', '対象: ' + str(target))
            if kn.startswith('alias.'):
                raise Deny('設定を外から渡す git の別名 (git --config-env ' + kn + ')', '対象: ' + str(target))
            continue
        if t in GIT_GLOBAL_NOARG:
            i += 1
            continue
        if t.startswith('-'):                      # **読めない全体の旗は止める**（値を子命令と取り違える）
            raise Deny('読めない git 全体の旗 (' + t + ')', '対象: ' + str(target))
        break
    # **子命令の位置の読めない語は止める**（`S=push; git $S origin main`・`git "$SUB" …`。 中身が書き込みかもしれない。 #614）
    if i < n and not args[i].rd and mode != 'raw':
        raise Deny('子命令を読めない git（' + args[i].raw[:60] + '）', SUBW_HINT)
    ARGS = [cval(w) for w in args[i:]]
    sub = ARGS[0] if ARGS else ''
    rest = ARGS[1:]
    if sub and not SUB_NAME.fullmatch(sub) and (args[i].rd if i < n else True):
        return                                     # git の子命令になりえない語（git は「git の命令でない」と止める）
    # --git-dir・--work-tree で別の Repository を指すと、 ガードは今の場所の Branch を見てしまう。 書き込みは止める。
    # git は別名をその Repository の設定から読むので、 組み込みでない子命令も止める（#472）
    if other and mode != 'raw':
        if sub and not is_git_builtin(sub):
            raise Deny('git ' + other + ' を付けた組み込みでない子命令 (' + sub + ')', '-C <道> で Repository を指してください。')
        if sub in ('commit', 'merge', 'rebase', 'cherry-pick', 'revert', 'am', 'push', 'branch', 'update-ref', 'tag',
                   'reset', 'switch', 'checkout', 'pull', 'fetch', 'remote', 'worktree'):
            raise Deny('git ' + other + ' を付けた ' + sub + '（対象の Repository を確かに読めない）',
                       '-C <道> で Repository を指してください。')
    # ---- git の別名を解く（#472）。 shell で流す別名（! で始まる）・旗で始まる別名・中身を読めない別名は止める
    if sub and resolve:
        hops = 0
        while True:
            av = git_alias(sub, target, cli)
            if av is None:
                break
            hops += 1
            if hops > 8:
                raise Deny('git の別名が深すぎる (' + sub + ')', '対象: ' + str(target))
            if av.startswith('!'):
                raise Deny('中身を読めない git の別名 (' + sub + ' は shell の命令)', '対象: ' + str(target))
            try:
                aw = shlex.split(av)
            except ValueError:
                raise Deny('中身を読めない git の別名 (' + sub + ')', '対象: ' + str(target))
            if not aw or aw[0].startswith('-'):
                raise Deny('中身を読めない git の別名 (' + sub + ')', '対象: ' + str(target))
            ARGS = aw + rest
            sub, rest = ARGS[0], ARGS[1:]
    # 場所を読めない（$ のある先・家の道に直せない先・cd -・積んでいない popd・条件の後の移動の後）か、 同じ文の前の
    # 命令が今の Branch を切り替えうるなら、 今の Branch を動かす書き込みは止める（読むだけの操作と、 送り先を名指し
    # した push は下のとおり）
    nb = nh = ''
    if mode != 'live':
        pass                                       # 走らない並び・後で流れうる本文は、 今の場所と切り替えで止めない
    elif target is None:
        nb, nh = '場所を読めない', '道を書き下してください。'
    if switched and mode == 'live':
        nb, nh = 'Branch を切り替えうる命令の後の', SW_HINT
    if nb:
        if sub in COMMIT_FAMILY:
            raise Deny(nb + ' ' + sub, nh)
        if sub == 'branch':
            for a in rest:
                if a in ('-m', '-M', '--move', '-c', '-C', '--copy') or a.startswith(('--mov', '--cop')):
                    raise Deny(nb + ' branch の名前の変更・写し', nh)
    # ---- 読み込み元の clone の作業ツリーと HEAD（#594 の G-2）
    rs_here = (target is not None and mode != 'raw' and in_rs(target)) \
        or (mode != 'raw' and any(in_rs(a) for a in alt_targets))
    if sub and (rs_here or (other and mode != 'raw')) and rs_change(sub, rest):
        if rs_here:
            raise Deny('読み込み元の clone の作業ツリー・HEAD・設定を変える git ' + sub, RS_HINT)
        raise Deny('git ' + other + ' を付けた ' + sub + '（対象の Repository を確かに読めない）',
                   '-C <道> で Repository を指してください。')
    # ---- 送り先を読まずに送る push（#594）
    if sub in ('send-pack', 'http-push'):
        raise Deny('送り先の Branch を読めない git ' + sub, PUSH_HINT)
    if sub and not is_git_builtin(sub) and 'push' in rest:   # 組み込みでない子命令（git subtree など）の push
        raise Deny('組み込みでない子命令の push (git ' + sub + ' push)', PUSH_HINT)
    joined = ' ' + ' '.join(rest) + ' '
    CT = target
    # ---- Core の置き場（development-docs#1064）
    if sub == 'clone':
        # git clone [旗] <元> [<作る先>]。 値を取る旗は値を飛ばし、 読めない旗は、 元が Core なら止める
        src = dst = sep = unk = ''
        skip = ''
        for a in rest:
            if skip == '1':
                skip = ''
                continue
            if skip == 'sep':
                sep, skip = a, ''
                continue
            if a == '--separate-git-dir':
                skip = 'sep'
            elif a.startswith('--separate-git-dir='):
                sep = a[len('--separate-git-dir='):]
            elif a in ('-o', '--origin', '-b', '--branch', '-u', '--upload-pack', '--reference', '--reference-if-able',
                       '--depth', '--shallow-since', '--shallow-exclude', '-c', '--config', '--template', '-j', '--jobs',
                       '--filter', '--server-option', '--bundle-uri', '--ref-format', '--revision'):
                skip = '1'
            elif a.startswith('--') and '=' in a:
                pass
            elif a in ('-l', '--local', '--no-hardlinks', '-s', '--shared', '--dissociate', '-q', '--quiet', '-v',
                       '--verbose', '--progress', '-n', '--no-checkout', '--bare', '--mirror', '--sparse',
                       '--single-branch', '--no-single-branch', '--no-tags', '--tags', '--recurse-submodules',
                       '--shallow-submodules', '--no-shallow-submodules', '--remote-submodules',
                       '--no-remote-submodules', '--also-filter-submodules', '--reject-shallow', '--no-reject-shallow',
                       '--'):
                pass
            elif a.startswith('-'):
                unk = a
            elif not src:
                src = a
            elif not dst:
                dst = a
        is_core = False
        if src:
            if core_url(src):
                is_core = True
            else:
                sp = src[7:] if src.startswith('file://') else src
                if '://' not in sp and not re.search(r'@.*:', sp):
                    sp = place_of(sp, CT)
                    if sp and os.path.isdir(sp) and repo_is_core(sp):
                        is_core = True
        if is_core:
            if unk:
                raise Deny('読めない git clone の旗 (' + unk + ') での Core の clone', CORE_HINT)
            core_dest_check('Core の clone を作る (git clone)', place_of(dst or clone_default_dir(src), CT))
            if sep:
                core_dest_check('Core の clone の .git を置く (git clone --separate-git-dir)', place_of(sep, CT))
    elif sub == 'worktree':
        wsub = rest[0] if rest else ''
        if wsub in ('add', 'move') and isdir(CT) and repo_is_core(CT):
            if not repo_in_core_home(CT):
                raise Deny('共通ルールの clone の隣の外にある Core の Repository での git worktree ' + wsub, CORE_HINT)
            pos, skip, unk = [], False, ''
            for a in rest[1:]:
                if skip:
                    skip = False
                    continue
                if a in ('-b', '-B', '--reason'):
                    skip = True
                elif a.startswith('--reason=') or a in (
                        '-f', '--force', '--detach', '--checkout', '--no-checkout', '--lock', '--orphan', '--track',
                        '--no-track', '--guess-remote', '--no-guess-remote', '-q', '--quiet', '--relative-paths',
                        '--no-relative-paths', '--'):
                    pass
                elif a.startswith('-'):
                    unk = a
                else:
                    pos.append(a)
            if unk:
                raise Deny('読めない git worktree の旗 (' + unk + ') での Core の作業ツリー', CORE_HINT)
            wp = (pos[0] if pos else '') if wsub == 'add' else (pos[1] if len(pos) > 1 else '')
            core_dest_check('Core の作業ツリーを作る・動かす (git worktree ' + wsub + ')', place_of(wp, CT))
    elif sub in COMMIT_FAMILY + ('pull', 'push', 'fetch', 'remote'):
        rsub = ''
        if sub == 'remote':
            rsub = next((a for a in rest if not a.startswith('-')), '')
        if sub != 'remote' or rsub == 'update':
            if isdir(CT) and repo_is_core(CT) and not repo_in_core_home(CT):
                raise Deny('共通ルールの clone の隣の外にある Core の Repository での git ' + sub, CORE_HINT)
        if sub == 'push':
            for a in rest:
                if core_url(a) and not (isdir(CT) and repo_in_core_home(CT)):
                    raise Deny('共通ルールの clone の隣の外から Core の Repository への push', CORE_HINT)
    if sub in COMMIT_FAMILY:
        # 枝の外（HEAD）と Repository の外は、 Branch を動かさないので通す（push の先で見る）
        b = cur_branch(CT)
        if b and b != 'HEAD' and not is_work(b):
            raise Deny("作業 Branch でない '" + b + "' の上での " + sub, '対象: ' + str(CT))
        # `rebase <upstream> <branch>`（--root では `rebase --root <branch>`）は <branch> に切り替えて書き換える（#472）
        if sub == 'rebase':
            pos, skip, root = [], False, False
            for a in rest:
                if skip:
                    skip = False
                    continue
                if a in ('--onto', '-s', '--strategy', '-X', '--strategy-option', '-x', '--exec', '-C'):
                    skip = True
                elif a == '--root':
                    root = True
                elif a.startswith('-'):
                    pass
                else:
                    pos.append(a)
            rb = (pos[0] if pos else '') if root else (pos[1] if len(pos) > 1 else '')
            if rb and not is_work(rb[11:] if rb.startswith('refs/heads/') else rb):
                raise Deny("作業 Branch でない '" + rb + "' を書き換える rebase", '対象: ' + str(CT))
    elif sub == 'push':
        check_push(rest, CT, switched and mode == 'live')
    elif sub == 'tag':
        check_tag(rest)
    elif sub == 'update-ref':
        lj = joined.lower()                        # 大文字と小文字を区別しない機械では refs/HEADS/main も main を指す
        if 'refs/tags/' in lj:
            raise Deny('タグの付け替え・削除 (git update-ref)', TAG_HINT_KEEP)
        for a in rest:
            if prefix_of(a, '--stdin', 3):         # git は --s・--st の短い略も --stdin として受け付ける
                raise Deny('まとめての付け替え (git update-ref ' + a + ')', '対象: ' + str(CT))
        ref, skip = '', False
        for a in rest:
            if skip:
                skip = False
                continue
            if a == '-m':
                skip = True
                continue
            if a.startswith('-'):
                continue
            ref = a
            break
        lr = ref.lower()
        if lr.startswith('refs/heads/'):
            if not is_work(ref[11:]):
                raise Deny("作業 Branch でない '" + ref[11:] + "' の付け替え (git update-ref)", '対象: ' + str(CT))
        elif lr.startswith('refs/remotes/'):
            raise Deny('追跡用の ref の付け替え (git update-ref refs/remotes/…)', '対象: ' + str(CT))
        elif ref and not lr.startswith('refs/') and not is_work(ref):
            raise Deny("作業 Branch でない '" + ref + "' の付け替え (git update-ref)", '対象: ' + str(CT))
    elif sub == 'branch':
        check_branch(rest, CT)


def check_push(rest, CT, switched):
    deleting = False
    for a in rest:                                 # force / 全体上書き / 削除 は refspec を問わず拒否
        if a in ('--force', '--force-with-lease', '--force-if-includes', '--mirror', '--all', '--branches', '--prune') \
                or a.startswith(('--force=', '--force-with-lease=')):
            raise Deny('force push または一括上書き (' + a + ')', '対象: ' + str(CT))
        if a.startswith('-') and not a.startswith('--') and 'f' in a:
            raise Deny('force push (' + a + ')', '対象: ' + str(CT))
        if a in ('--delete', '-d'):
            deleting = True
        if a.startswith('+'):
            raise Deny('force push (refspec の先頭 +: ' + a + ')', '対象: ' + str(CT))
    for a in rest:                                 # 旗の略（--m・--mirr・--al・--pru・--forc・--force-w など）も止める
        if a.startswith('--'):
            nm = a.split('=', 1)[0]
            if prefix_of(nm, '--mirror', 3) or prefix_of(nm, '--all', 4) or prefix_of(nm, '--prune', 5) \
                    or prefix_of(nm, '--branches', 4) or prefix_of(nm, '--force', 5) \
                    or prefix_of(nm, '--force-with-lease', 9) or prefix_of(nm, '--force-if-includes', 9):
                raise Deny('force push または一括上書き (' + a + ')', '対象: ' + str(CT))
    # ---- タグの push・削除は人が行う（Product Release のタグ）
    tag_del = False
    for a in rest:
        if a.startswith('--'):
            if prefix_of(a, '--tags', 4) or prefix_of(a, '--follow-tags', 5):
                raise Deny('タグの push (' + a + ')', TAG_HINT_KEEP)
            if prefix_of(a, '--delete', 4):
                tag_del = True
        elif a.startswith('-') and 'd' in a:
            tag_del = True
    for a in rest:
        if a.startswith('-') or '://' in a or a.startswith('git@'):
            continue
        tsrc, tdst = a.split(':', 1)[0], a.rsplit(':', 1)[-1]
        tsrc, tdst = tsrc[1:] if tsrc.startswith('+') else tsrc, tdst[1:] if tdst.startswith('+') else tdst
        for nm in (tsrc, tdst):
            if not nm:
                continue
            if nm.startswith(('refs/tags/', 'tags/')):
                raise Deny('タグの push・削除 (' + nm + ')', TAG_HINT_KEEP)
            if '*' in nm:                          # ワイルドカードの refspec は、 手元のタグや保護 Branch も送る
                raise Deny('ワイルドカードの refspec の push (' + nm + ')', TAG_HINT_KEEP)
            if gitc(CT, 'show-ref', '--verify', '--quiet', 'refs/tags/' + nm)[0] == 0:
                raise Deny('タグの push・削除 (' + nm + ')', TAG_HINT_KEEP)
        if (tag_del or a.startswith(':')) and (re.match(r'v[0-9].*\.[0-9]', tdst, re.S)
                                               or re.match(r'.*/v[0-9].*\.[0-9]', tdst, re.S)
                                               or tdst.startswith('archive/')):
            raise Deny('タグの削除 (' + tdst + ')', TAG_HINT_KEEP)
    # 送り先の Branch が作業 Branch の形か（refs/heads/・src:dst・:dst の削除・HEAD も見る）。 引数の並びは
    # `git push [<送り先>] [<refspec>...]`。 --repo を付けたときは全部を refspec として見る（多めに止める側）
    pos, skip, repo_given = [], False, False
    for a in rest:
        if skip:
            skip = False
            continue
        if a in ('-o', '--push-option', '--receive-pack', '--exec'):
            skip = True
            continue
        if a == '--repo':
            skip, repo_given = True, True
            continue
        if a.startswith('--repo='):
            repo_given = True
            continue
        if a.startswith('-'):
            continue
        pos.append(a)
    refspecs = pos if repo_given else pos[1:]
    if switched:                                   # 前の命令が今の Branch を切り替えうるとき（#472）
        if not refspecs:
            raise Deny('Branch を切り替えうる命令の後の、 送り先を書かない push', SW_HINT)
        for a in refspecs:
            if (a[1:] if a.startswith('+') else a) in ('HEAD', '@'):
                raise Deny('Branch を切り替えうる命令の後の、 今の Branch を送る push (' + a + ')', SW_HINT)
    del_flag = deleting or tag_del
    for a in refspecs:
        r = a[1:] if a.startswith('+') else a
        if ':' in r:
            src, dst = r.split(':', 1)
            if dst in ('HEAD', '@', 'refs/heads/HEAD'):
                raise Deny('送り先に HEAD という名前の Branch（' + a + '）', '対象: ' + str(CT))
        else:
            src = dst = r
            if dst in ('HEAD', '@'):
                if del_flag:                       # --delete HEAD は、 相手の refs/heads/HEAD を消す（今の Branch ではない）
                    raise Deny('HEAD という名前の Branch の削除（' + a + '）', '対象: ' + str(CT))
                dst = cur_branch(CT)
        if dst.startswith('refs/heads/'):
            dst = dst[11:]
        elif dst.startswith('refs/'):
            raise Deny('Branch でない ref への push (' + dst + ')', '対象: ' + str(CT) + ' / 指定: ' + a)
        # Branch の名前に書けない字（空白・制御文字・~^:?*[\・..・@{）を含む先は、 作業 Branch の形に見えても通さない
        if re.search(r'[\s\x00-\x1f\x7f~^:?*\[\\]|\.\.|@\{', dst):
            raise Deny('push の先が Branch の名前に書けない字を含む（' + a + '）', '対象: ' + str(CT))
        if not dst or dst == 'HEAD':
            raise Deny('push の先の Branch が分からない（' + a + '）', '対象: ' + str(CT))
        if not is_work(dst):
            if del_flag or not src:
                raise Deny("作業 Branch でない '" + dst + "' の削除", '対象: ' + str(CT))
            raise Deny("作業 Branch でない '" + dst + "' への push", '対象: ' + str(CT) + ' / 指定: ' + a)
    if not refspecs:                               # refspec を明示していない場合は現在の Branch と upstream を見る
        pd = git_config(CT, 'push.default')
        if pd not in ('', 'simple', 'current', 'upstream'):
            raise Deny('設定で送り先が決まる push（push.default=' + pd + '）', '対象: ' + str(CT))
        if gitc(CT, 'config', '--get-regexp', r'^remote\..*\.push$')[0] == 0:
            raise Deny('設定で送り先が決まる push（remote.<名前>.push）', '対象: ' + str(CT))
        c, u, ub = cur_branch(CT), upstream(CT), ''
        um = git_config(CT, 'branch.' + c + '.merge')   # 送り先の Branch は設定から読む（追跡用の ref が無くても）
        if um:
            ub = um[11:] if um.startswith('refs/heads/') else um
            u = u or um
        else:
            ub = u.split('/', 1)[1] if '/' in u else u
        if not c or c == 'HEAD' or not is_work(c) or (u and not is_work(ub)):
            raise Deny('作業 Branch でない Branch への push',
                       '対象: ' + str(CT) + ' / 現在: ' + (c or '不明') + ' / upstream: ' + (u or '未設定'))


def check_tag(rest):
    """タグは人が打つ（Product Release のタグ）。 名前を付けてよいのは、 一覧（-l / --list / -n / --contains /
    --no-contains / --points-at / --merged / --no-merged）と、 確かめ（-v / --verify）のときだけ。 並べ方・形の旗は
    一覧にしないので、 名前と並べると git はタグを作る。 作る・消す・付け替える旗と、 知らない旗は止める"""
    listing, write, npos, skip = False, '', 0, False
    for a in rest:
        if skip:
            skip = False
            continue
        if a in ('-l', '--list', '-v', '--verify', '-n') or re.fullmatch(r'-n[0-9]+.*', a, re.S) \
                or a.startswith(('--contains=', '--no-contains=', '--points-at=', '--merged=', '--no-merged=')):
            listing = True
        elif a in ('--contains', '--no-contains', '--points-at', '--merged', '--no-merged'):
            listing, skip = True, True
        elif a.startswith(('--sort=', '--format=', '--column=', '--color=')) or a in (
                '--column', '--no-column', '--color', '--no-color', '-i', '--ignore-case', '--omit-empty'):
            pass
        elif a in ('--sort', '--format'):
            skip = True
        elif a == '--':
            pass
        elif a.startswith('--'):
            write = a
        elif a.startswith('-'):
            if re.search(r'[asumFfde]', a):
                write = a
            elif re.search(r'[lvn]', a):
                listing = True
            else:
                write = a
        else:
            npos += 1
    if write:
        if write in ('--delete', '--force') or (write.startswith('-') and not write.startswith('--')
                                                and re.search(r'[df]', write)):
            raise Deny('タグの削除・付け替え (git tag ' + write + ')', TAG_HINT_KEEP)
        raise Deny('タグの作成 (git tag ' + write + ')', TAG_HINT_NEW)
    if npos and not listing:
        raise Deny('タグの作成 (git tag <名前>)', TAG_HINT_NEW)


def check_branch(rest, CT):
    """付け替え（-f）・名前の変更と写し（-m・-c）・削除（-d）だけを見る。 一覧などは通す"""
    mode = ''
    for a in rest:
        if a in ('-f', '--force'):
            mode = mode or 'force'
        elif a in ('-d', '-D', '--delete'):
            mode = 'del'
        elif a in ('-m', '-M', '--move', '-c', '-C', '--copy'):
            mode = mode if mode == 'del' else 'move'
        elif a.startswith('--'):
            nm = a.split('=', 1)[0]                # git は紛れの無い長い旗の略を受け付ける（--del・--mov・--cop・--forc）
            if prefix_of(nm, '--delete', 3):
                mode = 'del'
            elif prefix_of(nm, '--move', 4) or prefix_of(nm, '--copy', 5):
                mode = mode if mode == 'del' else 'move'
            elif prefix_of(nm, '--force', 6):
                mode = mode or 'force'
        elif a.startswith('-'):
            if re.search(r'[dD]', a):
                mode = 'del'
            elif re.search(r'[mMcC]', a):
                mode = 'move'
            elif 'f' in a:
                mode = mode or 'force'
    if not mode:
        return
    names = [a for a in rest if not a.startswith('-')]
    if mode == 'force':
        names = names[:1]                          # -f の 2 つ目は始まりの点
    if mode == 'move' and len(names) == 1:         # 引数 1 つの -m・-c は、 今の Branch の名前を変える・写す
        b = cur_branch(CT)
        if b and b != 'HEAD' and not is_work(b):
            raise Deny("作業 Branch でない '" + b + "' の名前の変更 (git branch)", '対象: ' + str(CT))
    for nm in names:
        nm = nm[11:] if nm.startswith('refs/heads/') else nm
        if not is_work(nm):
            raise Deny("作業 Branch でない '" + nm + "' の付け替え・削除 (git branch)", '対象: ' + str(CT))


# ------------------------------------------------------------------ 方針: gh の命令を照らす
def check_gh(args, place, mode='live'):
    vals = [cval(w) for w in args]
    ghc, ghx, skip = [], [], False                 # 命令の語と、 その後ろの位置
    for j, a in enumerate(vals):
        if skip:
            skip = False
            continue
        if a == '--':
            break
        if a in ('-h', '--help', '--version') or (a.startswith('--') and '=' in a):
            continue
        if a.startswith('--') or (len(a) == 2 and a.startswith('-')):
            skip = True
            continue
        if a.startswith('-'):
            continue
        ghc.append(a)
        ghx.append(j + 1)
    g1, g2, g3 = (ghc + ['', '', ''])[:3]
    if g1 and not SUB_NAME.fullmatch(g1) and not g1.startswith('$'):
        return                                     # gh の命令・別名・拡張になりえない語（gh は「知らない命令」と止める）
    # **命令の語の位置の読めない語は止める**（`gh "$C" merge …`・`gh pr "$ACT" …`。 中身が書き込みかもしれない。 api・search
    # などの 2 つ目の語は道・問いなので除く。 #614）
    if mode != 'raw' and (g1.startswith('$') or (g2.startswith('$') and g1 not in GH_ARG2)):
        raise Deny('命令の語を読めない gh（' + (g1 if g1.startswith('$') else g2)[1:61] + '）', SUBW_HINT)
    gr2 = vals[ghx[1]:] if len(ghx) > 1 else []
    if g1 == 'pr' and any(a == '--admin' or a.startswith('--admin=') for a in vals):
        raise Deny('gh pr merge --admin による保護の迂回')
    # 読み込み元の clone の Branch を切り替える（#594 の G-2）
    if place is not None and mode != 'raw' and in_rs(place):
        if (g1, g2) in (('pr', 'checkout'), ('pr', 'co'), ('repo', 'sync')) or g1 == 'co':
            raise Deny('読み込み元の clone の作業ツリー・HEAD を変える gh ' + g1 + ' ' + g2, RS_HINT)
        if (g1, g2) == ('issue', 'develop'):
            for a in vals:
                if a in ('-c', '--checkout'):
                    raise Deny('読み込み元の clone の作業ツリー・HEAD を変える gh issue develop ' + a, RS_HINT)
        if g1 and g1 not in GH_TOP:
            raise Deny('読み込み元の clone での gh の別名・拡張 (' + g1 + ')', RS_HINT)
    if g1 == 'alias' and g2 in ('set', 'import'):
        raise Deny('gh alias ' + g2 + ' による gh の命令の名前の書き換え', 'gh の別名を作らず、 命令を書き下してください。')
    if g1 == 'api':
        why = gh_api_write(args[ghx[0]:] if ghx else [], strict=False)
        if why:
            raise Deny('gh api による書き込み（' + why + '）', API_HINT)
    elif g1 == 'repo':
        if g2 == 'clone':                          # gh repo clone <repo> [<作る先>] [-- <git の旗>]
            src = dst = ''
            skip = False
            for a in gr2:
                if skip:
                    skip = False
                    continue
                if a == '--':
                    break
                if a in ('-u', '--upstream-remote-name'):
                    skip = True
                elif a.startswith('-'):
                    pass
                elif not src:
                    src = a
                elif not dst:
                    dst = a
            if src and core_url(src):
                core_dest_check('Core の clone を作る (gh repo clone)', place_of(dst or clone_default_dir(src), place))
        if g2 in ('edit', 'delete', 'archive', 'rename', 'set-default', 'unarchive'):
            raise Deny('gh repo ' + g2 + ' による Repository 設定の変更', 'Visibility やアーカイブの変更は人が行ってください。')
        if g2 in ('create', 'new', 'fork'):        # Repository を作る・fork するのは人（#472）
            raise Deny('gh repo ' + g2 + ' による Repository の作成', 'Repository を作る・fork するのは人が行ってください。')
        if g2 in ('deploy-key', 'autolink') and g3 not in ('list', 'ls', 'view', ''):
            raise Deny('gh repo ' + g2 + ' ' + g3 + ' による Repository 設定の変更', 'Repository の鍵と設定の変更は人が行ってください。')
        if g2 == 'sync':                           # 名指しした Repository の同期は、 GitHub の上の Branch を書き換える
            skip = False
            for a in gr2:
                if skip:
                    skip = False
                    continue
                if a in ('-b', '--branch', '-s', '--source', '-R', '--repo'):
                    skip = True
                elif a.startswith('-'):
                    pass
                else:
                    raise Deny('gh repo sync による GitHub の上の Repository の同期 (' + a + ')',
                               'GitHub の上の Branch は Pull Request で変えてください。')
    elif g1 in ('secret', 'variable', 'ruleset'):
        raise Deny('gh ' + g1 + ' による設定の変更')
    elif g1 == 'gist':
        # gist（公開の物を含む）への書き出し。 作る・直す・消す・名前を替える・clone など、 読む形（list・view）でない物は
        # 作業 Branch の上でも止める（MirumeAI/.github#481 の利用者の決定 481-3-a）
        if g2 not in ('list', 'ls', 'view', ''):
            raise Deny('gh gist ' + g2 + ' による gist への書き出し', GIST_HINT)
    elif g1 == 'release':
        if g2 in ('create', 'new', 'delete', 'delete-asset', 'edit', 'upload'):
            raise Deny('gh release ' + g2, RELEASE_HINT)
    elif g1 == 'workflow':
        if g2 in ('run', 'enable', 'disable'):
            raise Deny('gh workflow ' + g2)
    # 記録を消す・移す命令・資格情報を出す命令・外の物を入れる命令は、 作業 Branch の上でも止める（MirumeAI/.github#770。
    # MirumeAI/development-docs#1540 の決定 AU-1-a。 `gh cache delete`・`gh run cancel` は止めない線の外）
    elif g1 == 'issue' and g2 in ('delete', 'transfer'):
        raise Deny('gh issue ' + g2 + ' による Issue の削除・移動', RECORD_HINT)
    elif g1 == 'label' and (g2 == 'delete' or (g2 == 'clone' and gh_flag_on(gr2, '-f', '--force'))):
        raise Deny('gh label ' + g2 + (' --force' if g2 == 'clone' else '') + ' によるラベルの削除・上書き', RECORD_HINT)
    elif g1 == 'project' and g2 == 'delete':
        raise Deny('gh project delete による Project の削除', RECORD_HINT)
    elif g1 == 'auth' and (g2 == 'token' or (g2 == 'status' and gh_flag_on(gr2, '-t', '--show-token'))):
        raise Deny('gh auth ' + g2 + ' による資格情報の出力', TOKEN_HINT)
    elif g1 in ('extension', 'extensions', 'ext') and g2 == 'install':
        raise Deny('gh ' + g1 + ' install による gh の拡張の導入', EXT_HINT)
    elif g1 == 'pr' and g2 == 'merge':
        # GitHub Actions の check の結果では merge を止めない（2026-10-19 の人の判断）。 保護の迂回（--admin。 上）と、
        # head を固定しない merge（`--match-head-commit` が無い。 #594 の G-5）を止める
        if gh_merge_unpinned(vals):
            raise Deny('head を固定しない gh pr merge（--match-head-commit が無い）',
                       'merge は、 Required Verification が PASS した head を `--match-head-commit <40 桁の head>` で'
                       '固定して流してください（Merge の門）。')


def may_switch(h, args):
    """今の Branch を切り替えうる命令か（git の checkout・switch など・組み込みでない子命令〔別名かもしれない〕、
    gh pr checkout・gh の別名と拡張）"""
    if any(not w.rd for w in args):
        return True
    vals = [w.value for w in args]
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
    sub, rest = git_split_vals(vals)
    if not sub or not SUB_NAME.fullmatch(sub):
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
    return git_builtins() is None or not is_git_builtin(sub)


# ------------------------------------------------------------------ 場所を追う（git・gh ごとの場所）
# 命令の並びを流れる順にたどり、 git・gh ごとに、 流れうる場所の集まりを決める:
#   - 今の shell で確かに流れる cd・pushd・popd（頂の段・括弧と制御の語の外・管と & の外）は、 場所を移す。 移れない
#     （dir が無い）ときは、 その && の並びの残りは走らない。 条件の後の移動（`test -d X && cd X`）の後の文では、
#     場所を読めない物とする（前と同じ）
#   - そのほかの移動（管・&・括弧・置換・包み・heredoc の本文・Python の本文と文字列の中）は、 移る先を場所の集まりに
#     足す（止める側に足すだけ）
# 前の命令が今の Branch を切り替えうるか（switched）も数える（#472）。 調べる (場所, git・gh) の組が CHECK_MAX を
# 超えたら止める（調べる数を抑え、 判断できない形として拒否する）
CHECK_MAX = 64
RAW_MAX = 512                                      # 後で流れうる本文とコードの行の組の上限
SHELL_CALL = re.compile(r'system|popen|subprocess|check_output|check_call|getoutput|spawn|exec', re.I)
STRLIT = re.compile(r'''("""|\'\'\')(.*?)\1|(["'])((?:\\.|[^\\\n])*?)\3''', re.S)   # Python の文字列
OLD_SEP = re.compile(r'\s*(?:\|\||&&|[;|]|(?<!(?<!\\)[<>])&(?!>)|\n)\s*')


#: 文の中の変数の代入の値の候補（名前 → 字の値の並び。 check_bash が文ごとに作る。 #614）
ENV = [{}]
CAND_MAX = 16
TOKEN = re.compile(r'''(?:[^\s'"`;&|<>()]|'[^']*'|"(?:\\.|[^"\\])*")+''')


def _sub_paths(inner, env, depth):
    """置換の中の文 inner が出しうる道の候補（文の中の道の形の語〔/・~ で始まる物。 変数は env で広げる〕。 #614）"""
    out = []
    for m in TOKEN.finditer(inner):
        for v in _cands(m.group(0), env, depth + 1):
            if v.startswith(('/', '~')) and v not in out:
                out.append(v)
    return out[:CAND_MAX]


def _cands(raw, env, depth=0):
    """語の書いたままの字 raw を、 文の中の変数の代入の候補（env。 家の道の HOME も）と、 置換の中の道の形の値で広げた字の並び。
    広げられない展開（候補の無い変数・道の形の値の無い置換・`${x:-…}`・`$1` など）が残れば []（#614）"""
    if depth > 3:
        return []
    alts, i, n, q = [''], 0, len(raw), ''
    while i < n:
        ch = raw[i]
        if q == "'":
            if ch == "'":
                q = ''
            else:
                alts = [a + ch for a in alts]
            i += 1
            continue
        if ch == '\\' and i + 1 < n:
            alts = [a + raw[i + 1] for a in alts]
            i += 2
            continue
        if ch == '"':
            q = '' if q == '"' else '"'
            i += 1
            continue
        if ch == "'":
            q = "'"
            i += 1
            continue
        vals = None
        if ch == '$':
            m = re.match(r'\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})', raw[i:])
            if m:
                nm = m.group(1) or m.group(2)
                vals = [HOME] if nm == 'HOME' and HOME else env.get(nm)
                i += len(m.group(0))
            elif raw.startswith('$(', i) and not raw.startswith('$((', i):
                try:
                    k = close_of(raw, i + 2, ')')
                except Unreadable:
                    return []
                vals = _sub_paths(raw[i + 2:k], env, depth)
                i = k + 1
            else:
                return []
        elif ch == '`':
            k = raw.find('`', i + 1)
            if k < 0:
                return []
            vals = _sub_paths(raw[i + 1:k], env, depth)
            i = k + 1
        else:
            alts = [a + ch for a in alts]
            i += 1
            continue
        if not vals:
            return []
        alts = [a + v for a in alts for v in vals][:CAND_MAX]
    return alts


def _assigns(lx, env=None):
    """文の中の変数の代入（`x=…`・命令の前の `x=… <命令>`・`export x=…` などと、 for・select の頭の値）の値の候補（名前 → 字の
    値の並び）。 値を読めない代入は、 _cands で広げた値を候補にする（#614）"""
    out = {k: list(v) for k, v in (env or {}).items()}
    for c in lx.cmds:
        ws = strip_head(c.words)[0]
        if ws and ws[0].rd and ws[0].value in ('for', 'select') and len(ws) >= 3 and ws[1].rd and ws[2].rd \
                and ws[2].value == 'in':
            got = []
            for w in ws[3:]:
                got += [w.value] if w.rd else _cands(w.raw, out)
            if got:
                out[ws[1].value] = list(dict.fromkeys(out.get(ws[1].value, []) + got))[:CAND_MAX]
            continue
        items = ws[1:] if ws and head_of(ws) in EXPORTS else c.words[:len(c.words) - len(ws)]
        for w in items:
            m = re.match(r'([A-Za-z_][A-Za-z0-9_]*)\+?=', w.raw)
            if not m:
                continue
            got = _cands(w.raw[m.end():], out)
            if got:
                out[m.group(1)] = list(dict.fromkeys(out.get(m.group(1), []) + got))[:CAND_MAX]
    return out


def _word_cands(w):
    """読めない語 w の値の候補（for の頭の値で広げた値〔alts〕か、 文の中の代入で広げた値。 #614）"""
    if w.alts:
        return list(w.alts)
    return _cands(w.raw, ENV[0])


class St:
    def __init__(self, places):
        self.places = set(places)
        self.old = None
        self.stack = []
        self.dead = self.nonmove = self.cond_moved = self.uncertain = False
        self.chain = set(places)
        self.switched = False
        self.exported = set()
        self.items = []
        self.root = None
        self.restore = None
        self.cdpath = False
        self.raw = 0
        self.str = 0


def do_move(h, args, st):
    """移動の後の (場所の集まり, 移れたか)。 移れない（dir が無い）ときは、 移ろうとした先の集まりを返す"""
    a = [w for w in args if not (w.rd and w.value in ('-L', '-P', '-e', '-@', '--'))]
    if h == 'popd':
        if st.stack and not args:
            return st.stack.pop(), True
        return {None}, True
    if h == 'pushd' and (not a or (a[0].rd and a[0].value[:1] in '+-')):
        return {None}, True
    if not a:
        return ({HOME} if HOME else {None}), True
    if not a[0].rd:
        # 読めない移る先は読めない場所（None）とし、 for の頭の値か文の中の代入で広げた値の dir も場所に足す（for の中の
        # `cd $d` の後の git も、 値ごとに読み込み元の clone などを照らす。 #614）
        new = {None}
        for v in _word_cands(a[0]):
            if HOME and (v == '~' or v.startswith('~/')):
                v = HOME + v[1:]
            for p in st.places:
                if p is None and not v.startswith('/'):
                    continue
                q = os.path.normpath(os.path.join(p or '/', v))
                if os.path.isdir(q):
                    new.add(q)
        return new, True
    v = a[0].value
    if v == '-' and h == 'cd':
        return (set(st.old) if st.old is not None else {None}), True
    if GLOB.search(a[0].raw.replace('\\', '')) and not a[0].quoted:
        return {None}, True                        # glob の先（bash が名前を広げる）は読めない
    new, want = set(), set()
    for p in st.places:
        if p is None and not v.startswith('/'):
            new.add(None)
            continue
        q = os.path.normpath(os.path.join(p or '/', v))
        want.add(q)
        if os.path.isdir(q):
            new.add(q)
    if (st.cdpath or os.environ.get('CDPATH')) and not v.startswith(('/', './', '../')) and v not in ('.', '..'):
        new.add(None)                              # CDPATH で探す先は読めない
    if new and h == 'pushd':
        st.stack.append(set(st.places))
    return (new, True) if new else (want, False)


def record(h, args, envs, st):
    eff = set(st.places)
    if st.uncertain:
        eff.add(None)
    mode = 'raw' if st.raw else 'str' if st.str else 'dead' if st.dead else 'live'
    st.items.append((h, list(args), list(envs), frozenset(eff), st.switched, frozenset(st.exported), mode))
    if mode in ('live', 'dead') and may_switch(h, args):
        st.switched = True


def sub_walk(text, st, depth, nosubs=False):
    try:
        lx = parse(text)
    except Unreadable:
        return False                               # 読めない文は、 読めない形と書き込みの照らしが止める
    saved = ENV[0]
    ENV[0] = _assigns(lx, saved)                   # 中の文の変数の代入の値の候補も足す（#614）
    try:
        walk(lx, st, False, depth + 1, nosubs)
    finally:
        ENV[0] = saved
    return True


def successors_ok(cmds, k):
    """管の後ろの段が、 すべて受けた物を命令として流さない命令（PIPE_OK）か"""
    j = k
    while j < len(cmds) and cmds[j].after in ('|', '|&'):
        j += 1
        if j >= len(cmds) or (head_of(strip_head(cmds[j].words)[0]) or '') not in PIPE_OK:
            return False
    return True


def reads_code(args):
    """python3 が標準入力（heredoc の本文）をコードとして読む形か（`python3`・`python3 -`・`python3 -u - 引数`）"""
    for w in args:
        if not w.rd:
            return False
        if w.value == '-':
            return True
        if not HD_FLAGS.fullmatch(w.value):
            return False
    return True


def walk(lx, st, cert, depth=0, nosubs=False):
    """命令の並びをたどり、 git・gh の命令を場所とともに st.items に足す。 cert: 今の shell の頂の段か。 nosubs: 後で
    流れうる本文とコードの行（置換・包みの中は見ない。 前の読み方と同じく、 行の命令の頭だけを見る）"""
    if depth > 8:
        raise Deny('命令の入れ子が深すぎる', CX_HINT)
    cmds = lx.cmds
    for k, c in enumerate(cmds):
        lvl = cert and c.depth == 0
        cur = lvl and c.sep not in ('|', '|&') and c.after not in ('|', '|&', '&')
        if lvl and c.sep in ('', ';', '\n', '&', '(', ')'):
            if st.dead:
                st.places = st.restore             # 移れなかった cd の後の文は、 元の場所で流れる
            if st.cond_moved:
                st.uncertain = True
                st.places |= st.chain
            st.dead = st.nonmove = st.cond_moved = False
            st.chain = set(st.places)
        if lvl and c.sep == '||':
            st.dead, st.nonmove = False, True
        if not nosubs:
            for t in c.subs:
                sub_walk(t, st, depth)
        ws, envs, ctl = strip_head(c.words)
        h = head_of(ws)
        args = ws[1:]
        if 'CDPATH' in envs or (h in EXPORTS and any(w.value.startswith('CDPATH') for w in args)):
            st.cdpath = True                       # CDPATH で cd の先が替わる
        if h is None:
            if lvl:
                st.nonmove = True
            for hd in c.hds:
                body_walk(hd, c, k, ws, '', lx, st, depth)
            continue
        if h in MOVES:
            new, ok = do_move(h, args, st)
            if cur:
                if st.nonmove:                     # 条件の後の移動（その前の場所を、 文の終わりで集まりに足す）
                    if not st.cond_moved:
                        st.chain = set(st.places)
                    st.cond_moved = True
                if not ok:
                    # 移れない（dir が無い）。 この先の && の並びは bash では走らないが、 同じ文の中で作る dir かもしれない
                    # ので、 移ろうとした先で調べる（文の終わりで元の場所に戻す）
                    if not st.dead:
                        st.restore = st.places
                    st.dead = True
                    st.old, st.places = st.places, new
                    continue
                if st.uncertain and None not in new and args and args[-1].rd and args[-1].value.startswith('/'):
                    st.uncertain = False           # 絶対の道へ確かに移った
                st.old, st.places = st.places, new
            elif ok:
                st.places = st.places | new
            continue
        if lvl:
            st.nonmove = True
        if h in EXPORTS:
            for w in args:
                if w.rd and w.value.split('=', 1)[0] in GIT_ENVS:
                    st.exported.add(w.value.split('=', 1)[0])
        pre = c.words[:len(c.words) - len(ws)]
        dirs = prefix_dirs(pre)
        saved = None
        if dirs:                                   # env -C・--chdir、 sudo -D の命令は、 その dir で流れる（#614）
            saved = st.places
            st.places = {_chdir_place(p, dirs) for p in st.places}
        try:
            walk_cmd(c, k, ws, h, args, envs, pre, lx, st, depth, nosubs)
        finally:
            if saved is not None:
                st.places = saved


def _chdir_place(p, dirs):
    """場所 p から、 移る先の語の並び dirs（prefix_dirs）を順に移った場所（読めなければ None。 文の中の代入の値がちょうど
    1 つなら、 その値で読む。 #614）"""
    for w in dirs:
        if w.rd:
            v = w.value
        else:
            cs = _word_cands(w)
            if len(cs) != 1:
                return None
            v = cs[0]
        if HOME and (v == '~' or v.startswith('~/')):
            v = HOME + v[1:]
        if not v.startswith('/') and p is None:
            return None
        p = os.path.normpath(os.path.join(p or '/', v))
    return p


def walk_cmd(c, k, ws, h, args, envs, pre, lx, st, depth, nosubs):
    """walk の 1 つの命令（移動でない物）の git・gh と、 中で流す文をたどる"""
    if h in ('git', 'gh'):
        record(h, args, envs + [e for e in st.exported], st)
        if h == 'git' and not nosubs:
            for code in git_code(args, pre):       # git が流す文（-c core.pager=…・submodule foreach など。 #614）
                if code.rd:
                    sub_walk(code.value, st, depth)
    elif nosubs:
        pass
    elif h in SHELLS:
        code, j = shell_code(args, h)
        if code is not None and code.rd:
            sub_walk(code.value, st, depth)
        elif code is None and j >= len(args):
            for w in c.hs:                         # here-string で shell に渡す文
                if w.rd:
                    sub_walk(w.value, st, depth)
    elif h == 'eval':
        if all(w.rd for w in args):
            sub_walk(' '.join(w.value for w in args), st, depth)
    elif h in REMOTE_SHELLS:
        code = remote_code(args)
        if code:
            rs = St({None})
            rs.items = st.items
            sub_walk(code, rs, depth)
    elif h not in DATA_HEADS:
        for j, w in enumerate(args):               # find -exec・parallel などに渡した git・gh（命令の引数なので、
            g = gitgh_word(w)                      # 名指しした書き込みだけを照らす。 道の付いた名前も。 #614）
            if g:
                st.raw += 1
                try:
                    record(g, args[j + 1:], envs, st)
                finally:
                    st.raw -= 1
                break
        code = wrapped_code(args, guess=True)      # 命令が中で流す shell の文（`<命令> sh -c "<文>"`）は、 頭が shell の命令と
        if code is not None and code.rd:           # 同じくたどる（読み込み元の clone の照らしも。 #603 の Reviewer B の MAJOR-1）
            sub_walk(code.value, st, depth)
        elif code is None and stdin_shell(ws):
            for w in c.hs:                         # 包みの shell に here-string で渡す文（#614）
                if w.rd:
                    sub_walk(w.value, st, depth)
        for code, sure in (code_words(h, args) if h in CODE_HEADS else ()):
            if code.rd:                            # 文を受けて流す命令（su -c・watch・trap・tmux など。 #614）
                sub_walk(code.value, st, depth)
        for code in exec_code(h, args):
            if code.rd:
                sub_walk(code.value, st, depth)
        rest = dd_rest(h, ws)                      # 道具の `--` の後ろの命令（#614）
        if rest is not None:
            sub_walk(rest, st, depth)
    if nosubs:
        pass
    elif HD_PYTHON.fullmatch(h) and c.hs and reads_code(args):
        for w in c.hs:                             # here-string で python に渡すコード
            if w.rd:
                code_scan(w.value, st, depth)
    if not nosubs and HD_PYTHON.fullmatch(h):      # python の -c のコードの中の shell の命令（`-X utf8 -c` などの旗の
        pa = _py_args(_pairs(args, False))         # 後ろも。 #614）
        if pa is not None and pa[0] == 'c' and pa[1][1]:
            code_scan(pa[1][0], st, depth)
        elif pa is None:
            for j, w in enumerate(args):
                if w.rd and w.value == '-c' and j + 1 < len(args) and args[j + 1].rd:
                    code_scan(args[j + 1].value, st, depth)
                    break
    if not nosubs and (h in ('perl', 'ruby', 'node', 'nodejs') or h in ('awk', 'gawk', 'mawk')):
        for code in _lang_codes(h, args):          # perl・ruby・node・awk のコードの中の shell の命令（#614）
            other_scan(code, st, depth, _lang(h))
    for hd in c.hds:
        body_walk(hd, c, k, ws, h, lx, st, depth)


def body_walk(hd, c, k, ws, h, lx, st, depth):
    """heredoc の本文を、 それを読む命令の種類で扱う: shell・eval（と命令の語の無い物）に渡す本文は命令の文として、
    許しの一覧の文（git commit -F - など）と、 cat などが data として読む本文（#420 の DATA_OK）は読まない。 python3 が
    コードとして読む本文は、 Python のコードとして（その中の shell の命令を）読む。 ほかの本文（後で流れうる物）は、
    本文の行を命令として調べる（前と同じ）"""
    if hd.body is None:
        return
    if st.raw:                                     # 後で流れうる本文の中の heredoc も、 行の命令の頭だけを見る
        shell_lines(hd.body, st, depth, raw=True)
        return
    renamed = 'renamed' in st.root.flags
    if not ws or h in SHELLS or h == 'eval' or stdin_shell(ws):
        sub_walk(hd.body, st, depth)
        return
    if hd.msg and not renamed:
        return
    if h in ('perl', 'ruby', 'node', 'nodejs') and not any(w.rd and not w.value.startswith('-') for w in ws[1:]):
        other_scan(hd.body, st, depth, _lang(h))             # 標準入力から読む perl などのコードの中の shell の命令（#614）
    ok = successors_ok(lx.cmds, k)
    expanded = not hd.quoted and ('$' in hd.body or '`' in hd.body)
    if not renamed and ok and not expanded:
        if HD_PYTHON.fullmatch(h) and reads_code(ws[1:]):
            code_scan(hd.body, st, depth)
            return
        if DATA_OK[0] and h in PIPE_OK:
            return
    if not hd.quoted:
        try:
            for t in find_subs(hd.body):
                sub_walk(t, st, depth)
        except Unreadable:
            pass
    shell_lines(hd.body, st, depth, raw=True)


def shell_lines(text, st, depth, raw=False):
    """shell に流れうる文（後で流れうる heredoc の本文・Python の文字列）の命令を調べる。 文の全体を読めなければ行ごとに
    読み、 行を読めなければ前の読み方（区切りで割って語に分ける）で、 git・gh の命令を拾う"""
    st.raw += raw
    try:
        try:
            walk(parse(text), st, False, depth + 1, nosubs=raw)
            return
        except Unreadable:
            pass
        st.raw += 1                                # 読めない文は、 前の読み方で行の命令の頭だけを拾う
        try:
            for line in text.split('\n'):
                try:
                    walk(parse(line), st, False, depth + 1, nosubs=True)
                except Unreadable:
                    for seg in OLD_SEP.split(re.sub(r'[(){}]', ' ', line)):
                        old_seg(seg, st, False)
        finally:
            st.raw -= 1
    finally:
        st.raw -= raw


def old_seg(seg, st, code):
    """読めない行の 1 つの区切りを、 前の読み方（shlex か空白で割る）で語に分け、 git・gh・cd を拾う。 code: Python の
    行（`git(…)` の関数の呼び出しの形は除く）"""
    seg = seg.strip()
    if not seg:
        return
    if code and re.match(r'(?:git|gh|cd)\s*\(', seg):
        return
    try:
        toks = shlex.split(seg)
    except ValueError:
        toks = seg.split()
    ws, envs, ctl = strip_head(plain_words(toks))
    if not ws:
        return
    h = base(ws[0].value)
    if h in ('git', 'gh'):
        record(h, ws[1:], envs, st)
    elif h == 'cd' and len(ws) > 1:
        new, ok = do_move('cd', ws[1:], st)
        if ok:
            st.places |= new


def code_scan(code, st, depth):
    """Python のコード（python3 の heredoc の本文・-c の文）の中の shell の命令を調べる: 行の頭の git・gh・cd（文書や
    script に書く命令の例も含む）と、 shell の命令を流す関数（system・subprocess など）を書いたコードの文字列の中身。
    元の順で調べる（後ろの cd を前の git に効かせない）"""
    events, pos, starts = [], 0, []
    for line in code.split('\n'):
        events.append((pos, 0, line))
        starts.append(pos)
        pos += len(line) + 1
    if SHELL_CALL.search(code):
        for m in STRLIT.finditer(code):
            g = 2 if m.group(1) else 4
            events.append((m.start(g), 1, m.group(g)))
        # list の形で命令を流す呼び出し（`subprocess.run(['git', 'push', …])`・`os.execvp('git', [...])` など）と、 字を
        # つないだ文（`os.system('git push origin ' + b)`）は、 同じ語に読める shell の文にして調べる（読めない語は `"$__x"`。 #614）
        for line_no, col, text in (_py_cmds(code) or ()):
            p = (starts[line_no - 1] if 0 < line_no <= len(starts) else 0) + col
            events.append((p, 1, text))
    for p, kind, text in sorted(events, key=lambda e: (e[0], e[1])):
        if kind == 0:                              # コードの行（命令の例など。 後で流れうる本文と同じに見る）
            st.raw += 1
            try:
                walk(parse(text), st, False, depth + 1, nosubs=True)
            except Unreadable:
                old_seg(text, st, True)
            finally:
                st.raw -= 1
        else:                                      # shell の命令を流す関数のコードの文字列（前の読み方と同じく、
            st.str += 1                            # 今の場所と切り替えでは止めない）
            try:
                shell_lines(text, st, depth)
            finally:
                st.str -= 1


# ---- コードの中から流す命令（#614。 本文 4 の list の形・#635 の Reviewer B の External の python の中の shell の命令）
PY_RUN = {'run', 'call', 'check_call', 'check_output', 'Popen'}
PY_SHELL_FN = {'system', 'popen', 'getoutput', 'getstatusoutput', 'create_subprocess_shell'}
UNREAD = '"$__x"'                                  # 読めない語（引用した 1 語）


def _py_consts(tree):
    """コードの中で 1 回だけ字の値（str・int）を代入した名前と、 字の値の tuple・list を回す for の名前の、 値の並び（#614）"""
    stores, out = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            stores[node.id] = stores.get(node.id, 0) + 1
        elif isinstance(node, ast.arg):
            stores[node.arg] = stores.get(node.arg, 0) + 2
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (str, int)) \
                and not isinstance(node.value.value, bool):
            out[node.targets[0].id] = [str(node.value.value)]
        elif isinstance(node, ast.For) and isinstance(node.target, ast.Name) and isinstance(node.iter, (ast.Tuple, ast.List)) \
                and node.iter.elts and all(isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                                           and not isinstance(e.value, bool) for e in node.iter.elts):
            out[node.target.id] = [str(e.value) for e in node.iter.elts][:CAND_MAX]
    return {k: v for k, v in out.items() if stores.get(k) == 1}


def _py_alts(e, consts, depth=0):
    """式 e の字の値の候補の並び（字・_py_consts の名前・それを埋めた f-string と + と、 `os.path.expanduser('~/…')` など）。
    読めなければ None"""
    if depth > 4:
        return None
    if isinstance(e, ast.Constant) and isinstance(e.value, (str, int)) and not isinstance(e.value, bool):
        return [str(e.value)]
    if isinstance(e, ast.Name) and e.id in consts:
        return list(consts[e.id])
    if isinstance(e, ast.JoinedStr):
        alts = ['']
        for v in e.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                got = [v.value]
            elif isinstance(v, ast.FormattedValue) and v.format_spec is None:
                got = _py_alts(v.value, consts, depth + 1)
            else:
                got = None
            if got is None:
                return None
            alts = [a + g for a in alts for g in got][:CAND_MAX]
        return alts
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
        a, b = _py_alts(e.left, consts, depth + 1), _py_alts(e.right, consts, depth + 1)
        if a is None or b is None:
            return None
        return [x + y for x in a for y in b][:CAND_MAX]
    s = _py_lit(e)                                 # `os.path.expanduser('~/…')`・`Path('…')` も字の値
    return [os.path.expanduser(s)] if s is not None else None


def _py_text(n, consts=None):
    """shell の文の式 n（字・f-string・字の + と %・.format）の文（読めない所は `"$__x"`。 _py_consts の名前でちょうど 1 つの
    値に読める所は、 その値。 字の所が無ければ None）"""
    consts = consts or {}
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return n.value
    if isinstance(n, ast.JoinedStr):
        out = []
        for v in n.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                out.append(v.value)
                continue
            got = _py_alts(v.value, consts) if isinstance(v, ast.FormattedValue) and v.format_spec is None else None
            out.append(got[0] if got and len(got) == 1 else UNREAD)
        return ''.join(out)
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _py_text(n.left, consts), _py_text(n.right, consts)
        if a is None and b is None:
            return None
        if a is None:
            got = _py_alts(n.left, consts)
            a = got[0] if got and len(got) == 1 else UNREAD
        if b is None:
            got = _py_alts(n.right, consts)
            b = got[0] if got and len(got) == 1 else UNREAD
        return a + b
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
        a = _py_text(n.left, consts)
        return None if a is None else re.sub(r'%[-#0 +]*[0-9.]*[a-zA-Z]', UNREAD, a)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'format':
        a = _py_text(n.func.value, consts)
        return None if a is None else re.sub(r'\{[^{}]*\}', UNREAD, a)
    return None


def _py_word(e, consts=None):
    """命令の引数の要素の式 e の語の候補の並び（字は引用した語・読めない式は `"$__x"`。 * の要素は ''〔数の読めない語。
    `subprocess.run(["git", *a])` の手伝いの関数は、 前のとおり子命令の無い git と読む〕）"""
    if isinstance(e, ast.Starred):
        return ['']
    got = _py_alts(e, consts or {})
    return [shlex.quote(g) for g in got] if got else [UNREAD]


def _py_argv(n, assigns, consts=None, depth=0):
    """命令と引数の list の式 n の、 語ごとの候補の並び（list・tuple・その + と、 1 回だけ代入した名前。 読めなければ None）"""
    if isinstance(n, (ast.List, ast.Tuple)):
        return [_py_word(e, consts) for e in n.elts]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _py_argv(n.left, assigns, consts, depth + 1), _py_argv(n.right, assigns, consts, depth + 1)
        if a is None and b is None:
            return None
        return (a or []) + (b or [])               # 読めない側（`['git'] + args`）は、 * の要素と同じに語を足さない
    if isinstance(n, ast.Name) and depth < 4 and len(assigns.get(n.id, ())) == 1:
        return _py_argv(assigns[n.id][0], assigns, consts, depth + 1)
    return None


def _argv_texts(words):
    """語ごとの候補の並びの、 組ごとの文（組が CAND_MAX を超えるなら、 候補の多い語から読めない語にする）"""
    words = [list(w) for w in words]
    while True:
        n = 1
        for w in words:
            n *= max(1, len(w))
        if n <= CAND_MAX:
            break
        k = max(range(len(words)), key=lambda i: len(words[i]))
        words[k] = [UNREAD]
    texts = ['']
    for w in words:
        texts = [(t + ' ' + x if t and x else t or x) for t in texts for x in w]
    return [t for t in texts if t]


def _py_cmds(code):
    """python のコードが流す命令の (行, 列, shell の文) の並び（#614）: subprocess の run・call・check_call・check_output・Popen
    （list の形は語を引用して並べた文。 shell=True は文。 cwd= は `cd <道> && ` を頭に付ける）・os.system・os.popen・
    subprocess.getoutput など（字をつないだ文の読めない所は `"$__x"`）・os.exec*・os.spawn*・os.posix_spawn*・pty.spawn・
    asyncio の create_subprocess_exec と create_subprocess_shell。 コードを読めなければ None"""
    try:
        tree = ast.parse(code)
    except Exception:
        return None
    assigns = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            assigns.setdefault(node.targets[0].id, []).append(node.value)
    consts = _py_consts(tree)
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ''
        mod = _py_name(f.value) if isinstance(f, ast.Attribute) else ''
        a = list(node.args)
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        v, t = None, None                          # v: 語ごとの候補の並び（list の形）、 t: shell の文
        if name in PY_SHELL_FN and a:
            t = _py_text(a[0], consts)
        elif name in PY_RUN and (a or 'args' in kw) and (mod.endswith('subprocess') or mod == '' or name == 'Popen'
                                                         or isinstance(a[0] if a else kw['args'], (ast.List, ast.Tuple))):
            x = a[0] if a else kw['args']
            sh = kw.get('shell')
            if sh is not None and not (isinstance(sh, ast.Constant) and not sh.value):
                t = _py_text(x, consts)
                if t is None:
                    v = _py_argv(x, assigns, consts)
                    v = v[:1] if v else None   # shell=True の list は、 1 つ目の要素が文
            else:
                v = _py_argv(x, assigns, consts)
                if v is None and _py_text(x, consts) is not None:
                    v = [[shlex.quote(_py_text(x, consts))]]   # 字の 1 語は命令の名前だけ
        elif mod == 'os' and name in ('execv', 'execve', 'execvp', 'execvpe', 'posix_spawn', 'posix_spawnp') and len(a) > 1:
            v = _py_argv(a[1], assigns, consts)
        elif mod == 'os' and name in ('execl', 'execle', 'execlp', 'execlpe') and len(a) > 1:
            v = [_py_word(e, consts) for e in a[1:]]
        elif mod == 'os' and name in ('spawnv', 'spawnve', 'spawnvp', 'spawnvpe') and len(a) > 2:
            v = _py_argv(a[2], assigns, consts)
        elif mod == 'os' and name in ('spawnl', 'spawnle', 'spawnlp', 'spawnlpe') and len(a) > 2:
            v = [_py_word(e, consts) for e in a[2:]]
        elif mod == 'pty' and name == 'spawn' and a:
            v = _py_argv(a[0], assigns, consts)
        elif name == 'create_subprocess_exec' and a:
            v = [_py_word(e, consts) for e in a]
        texts = _argv_texts(v) if v else ([t] if t is not None else [])
        cw = kw.get('cwd')
        pre = ''
        if cw is not None:
            s = _py_lit(cw)
            pre = 'cd ' + (shlex.quote(s) if s is not None else UNREAD) + ' && '
        for t in texts:
            out.append((getattr(node, 'lineno', 1), getattr(node, 'col_offset', 0), pre + t))
    return out


#: perl・ruby・node・awk の命令を流す呼び出しの名前（括弧の形）
OTHER_CALL = re.compile(r'(?<![A-Za-z0-9_$])(system|exec|execSync|execFile|execFileSync|spawn|spawnSync|fork|popen|popen2'
                        r'|popen2e|popen3|capture2|capture2e|capture3|qx)\s*\(')
NODE_ARGV = {'execFile', 'execFileSync', 'spawn', 'spawnSync', 'fork'}


def _split_top(s):
    """s を、 括弧と引用の外の , で割る"""
    out, depth, q, cur, i = [], 0, '', [], 0
    while i < len(s):
        ch = s[i]
        if q:
            cur.append(ch)
            if ch == '\\' and i + 1 < len(s):
                cur.append(s[i + 1])
                i += 2
                continue
            if ch == q:
                q = ''
        elif ch in '\'"`':
            q = ch
            cur.append(ch)
        elif ch in '([{':
            depth += 1
            cur.append(ch)
        elif ch in ')]}':
            depth -= 1
            cur.append(ch)
        elif ch == ',' and depth == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    if ''.join(cur).strip():
        out.append(''.join(cur))
    return out


LIT = re.compile(r'''"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)\'|`((?:\\.|[^`\\])*)`''', re.S)


def _lit_arg(a, lang):
    """引数の式 a の (字, 字だけか)。 字の無い式は (None, False)。 perl の "…" の中の変数・ruby の #{…} は読めない所"""
    a = a.strip()
    ms = list(LIT.finditer(a))
    if not ms:
        return None, False
    only = len(ms) == 1 and ms[0].start() == 0 and ms[0].end() == len(a)
    parts, last = [], 0
    for m in ms:
        if a[last:m.start()].strip(' \t\n.+'):     # 字の間の、 つなぐ印でない物（変数など）
            parts.append(UNREAD)
        s = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
        if m.group(3) is not None:                 # node の逆引用符の文（${…} は読めない所。 ほかの言語は字のまま）
            if lang != 'node':
                s = m.group(0)
            elif '${' in s:
                s, only = re.sub(r'\$\{[^}]*\}', UNREAD, s), False
        if m.group(1) is not None and lang == 'perl' and re.search(r'[$@][A-Za-z_{]', s):
            s, only = re.sub(r'[$@](?:\{[^}]*\}|[A-Za-z_][A-Za-z0-9_]*)', UNREAD, s), False
        if m.group(1) is not None and lang == 'ruby' and '#{' in s:
            s, only = re.sub(r'#\{[^}]*\}', UNREAD, s), False
        parts.append(s)
        last = m.end()
    if a[last:].strip(' \t\n.+'):
        parts.append(UNREAD)
    return ''.join(parts), only


def _other_cmds(code, lang):
    """perl・ruby・node・awk のコードが流す命令の shell の文の並び（#614）: system・exec・spawn・execSync・execFile・Open3 の
    capture など（引数が 1 つなら文、 いくつかか node の execFile・spawn なら語を引用して並べた文。 読めない所は
    `"$__x"`）・perl と ruby の括弧の無い system・exec と逆引用符・qx・%x・awk の `| "<文>"` と `"<文>" | getline`"""
    out = []
    for m in OTHER_CALL.finditer(code):
        try:
            k = close_of(code, m.end(), ')')
        except Unreadable:
            out.append(UNREAD)
            continue
        args = []
        for a in _split_top(code[m.end():k]):
            a = a.strip()
            if a.startswith('{') or not a:
                continue                           # 環境・旗の hash
            if a.startswith('[') and a.endswith(']'):
                args += [x.strip() for x in _split_top(a[1:-1]) if x.strip()]
            else:
                args.append(a)
        if not args:
            continue
        if m.group(1) in NODE_ARGV or len(args) > 1:
            ws = []
            for a in args:
                s, only = _lit_arg(a, lang)
                ws.append(shlex.quote(s) if s is not None and only else UNREAD)
            out.append(' '.join(ws))
        else:
            s, only = _lit_arg(args[0], lang)
            out.append(s if s is not None else UNREAD)
    if lang in ('perl', 'ruby'):
        for m in re.finditer(r'''(?<![A-Za-z0-9_$])(?:system|exec)\s+(["'][^;\n]*)''', code):
            args = [a for a in _split_top(m.group(1)) if a.strip()]
            if len(args) > 1:                      # 括弧の無い list の形（`system "git", "push"`）
                out.append(' '.join(shlex.quote(s) if s is not None and only else UNREAD
                                    for s, only in (_lit_arg(a, lang) for a in args)))
            elif args:
                out.append(_lit_arg(args[0], lang)[0] or UNREAD)
        for m in re.finditer(r'`((?:\\.|[^`\\])*)`|\b(?:qx|%x)\s*[({]([^)}]*)[)}]', code):
            out.append(m.group(1) if m.group(1) is not None else m.group(2))
    if lang == 'awk':
        for m in re.finditer(r'\|\s*"((?:\\.|[^"\\])*)"|"((?:\\.|[^"\\])*)"\s*\|\s*getline', code):
            out.append(m.group(1) if m.group(1) is not None else m.group(2))
    return out


def _lang_codes(h, args):
    """perl・ruby・node のコードの旗（-e・-ne・--eval など）の値と、 awk の文（-f の無いときの最初の旗でない語・-e・--source）"""
    out = []
    if h in ('awk', 'gawk', 'mawk'):
        if any(w.rd and (w.value in ('-f', '--file') or w.value.startswith(('-f', '--file='))) for w in args):
            return out
        out += [w.value for w in _flag_vals(args, ('--source',), ('-e',)) if w.rd]
        if not out:
            skip = False
            for w in args:
                if skip:
                    skip = False
                    continue
                if w.rd and w.value in ('-F', '-v', '--field-separator', '--assign', '-i', '--include'):
                    skip = True
                    continue
                if w.rd and w.value.startswith('-'):
                    continue
                if w.rd:
                    out.append(w.value)
                break
        return out
    for k, w in enumerate(args):
        if not w.rd:
            continue
        v = w.value
        if v in ('-e', '-E', '-p', '--eval', '--print') \
                or (v.startswith('-') and not v.startswith('--') and len(v) > 2 and v[-1] in 'eE'):
            if k + 1 < len(args) and args[k + 1].rd:
                out.append(args[k + 1].value)
        elif v.startswith(('--eval=', '--print=')):
            out.append(v.split('=', 1)[1])
    return out


def _lang(h):
    return 'awk' if h in ('awk', 'gawk', 'mawk') else 'node' if h in ('node', 'nodejs') else h


def other_scan(code, st, depth, lang='perl'):
    """perl・ruby・node・awk のコードが流す命令（_other_cmds）を、 python の文字列と同じく調べる（今の場所と切り替えでは
    止めない。 #614）"""
    for text in _other_cmds(code, lang):
        st.str += 1
        try:
            shell_lines(text, st, depth)
        finally:
            st.str -= 1


# ------------------------------------------------------------------ data として読む heredoc の本文（#420）
# cat など（PIPE_OK）が本文を data として読み、 後ろの管の先も PIPE_OK で、 本文が展開されず、 文の全体が DATA_OK
# （命令の頭がすべて、 ファイルも命令として流さない命令で、 後で流れうる道を書かず、 書き先がすべて文書の拡張子の素の道）
# のとき、 本文の行を命令として読まない。 ほかのときは、 前と同じく本文の行を命令として調べる
RUNS_LATER = re.compile(r'(?:^|[/=])(?:\.git|\.husky|\.claude|[^/=]*hooks)(?:/|$)'
                        r'|(?:^|[/=])\.(?:bashrc|bash_profile|bash_login|bash_logout|bash_aliases|profile|zshrc|zprofile'
                        r'|zshenv|zlogin|envrc|mcp\.json|claude\.json)$', re.I)
GLOB = re.compile(r'[*?\[]')
DOC_TARGET = re.compile(r'[A-Za-z0-9_./-]*[A-Za-z0-9_-]\.(?:md|markdown|rst|log|csv|tsv)', re.I)
DATA_OK = [False]


def data_ok(lx):
    if lx.flags & {'subst', 'ansi', 'group', 'control', 'renamed'}:
        return False
    for c in lx.cmds:
        ws, envs, ctl = strip_head(c.words)
        if ctl:
            return False
        if ws:
            if not ws[0].rd or ws[0].quoted or ws[0].value not in DATA_LOOK:
                return False
        for w in c.words + [t for op, t in c.wt]:
            if '$' in w.raw:
                return False
            v = re.sub(r'''['"\\]''', '', w.raw)
            if RUNS_LATER.search(v) or GLOB.search(v):
                return False
        targets = [t for op, t in c.wt]
        if ws and ws[0].value == 'tee':
            targets += [w for w in ws[1:] if not w.value.startswith('-')]
        for t in targets:
            if t.quoted or not t.rd or not DOC_TARGET.fullmatch(t.value):
                return False
    return True


# ---- 効いているガードと設定・読み込み元の clone・外から渡す git の設定・門の印の行（#594） ----
# 命令の文の全体（置換・包み・shell に渡す heredoc の中も）を読み、 次を止める理由を決める:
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
#     .claude/hooks/・settings*.json も止める（上の check_file）
#   - G-2 の一部: 読み込み元の clone の作業ツリーの中（.git も。 共通ルールの CLAUDE.md などの決まりの文書を含む）への
#     shell の書き込み（2026-12-23 の利用者の選択 10-a。 Edit・Write は上の check_file で止める）。 中で何を書くか読めない
#     道具とスクリプトの引数の道と、 道具が書く __pycache__ は見分けない
#   - G-3 の一部: 個人の設定のフックを入れる・外す道具（install-user-hooks.py）を、 見るだけの形でなく流す
#   - G-4: 外から渡す git の設定（GIT_CONFIG_*・HOME・XDG_CONFIG_HOME の代入と export、 -c include.*・includeIf.*・
#     branch.<名前>.merge・remote・pushRemote・remote.pushDefault、 --config-env）があるときの git の書き込み
#   - G-5: `Human Verification:`・`Human Adjudication:` で始まる行（頭の空白・引用の > ・箇条の印・太字の印は飛ばす）を、
#     gh の pr・issue の comment・create・edit、 pr review・merge の本文と題と、 git commit の文に書く形（値・読める
#     本文のファイル・同じ文の heredoc の本文）
# 道が読めない（$ のある道・移った先を読めない後の相対の道）ときは、 同じ文の中の変数の代入の値と、 置換の中の道の形の語で
# 広げられる道は広げて照らし（#614）、 広げられない道は当てない（誤って止めない側。 決まりの文に任せる）
CFG_NAMES = re.compile(r'GIT_CONFIG(?:_COUNT|_KEY_\w*|_VALUE_\w*|_PARAMETERS|_GLOBAL|_SYSTEM)?|HOME|XDG_CONFIG_HOME')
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
#: 道の部分としての .claude・.git（`.github`・`.gitignore` の字の中の `.git` は当てない。 #631）
#: 名前の末尾の点・空白（`.claude.`）は、 Edit・Write の保護と同じく同じ名前と見る（#635 の Reviewer B の MINOR-1）
DOT_COMP = re.compile(r'(?:^|[/{}=])\.(?:claude|git)[. ]*(?:/|$)', re.I)
#: 道の形の文字列の値（空白や文の字を含まない。 here-doc の本文や -c の文の中の文章の道の字は、 この形でない。 #631）
PATH_SHAPED = re.compile(r'[A-Za-z0-9_./~${}:@+-]+')
SCAN_MAX = 256                                     # 調べる書き先の数の上限（超えたら止める）
_scan_n = [0]
HV_SEEN, CFG_EXT = [False], ['']
_GT = {}


def _rp(p):
    try:
        return os.path.realpath(p)
    except Exception:
        return p


def _git_tb(d):
    """d（ある dir）の Git の作業ツリーの根（実の道）と今の Branch（枝の外・読めなければ ''）。 Git の外は (None, '')"""
    if d not in _GT:
        r = (None, '')
        rc, top = git_run(['-C', d, 'rev-parse', '--show-toplevel'])
        if rc == 0 and top.strip():
            rc2, b = git_run(['-C', d, 'symbolic-ref', '--quiet', '--short', 'HEAD'])
            r = (_rp(top.strip()), b.strip() if rc2 == 0 else '')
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
    return top is None or not is_work(br)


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


class GlobPath(str):
    """引用しない glob の字（`*`・`?`・`[`）がある語の値（bash が名前を広げるので、 書いたままの道ではない。 #614）"""
    __slots__ = ()


def glob_word(w):
    """語に、 引用しない glob の字があるか（`'…'`・`"…"` の中と `\\` の後ろの字は数えない）"""
    raw, q, i = w.raw, '', 0
    while i < len(raw):
        ch = raw[i]
        if q == "'":
            q = '' if ch == "'" else q
        elif ch == '\\':
            i += 2
            continue
        elif q == '"':
            q = '' if ch == '"' else q
        elif ch in '\'"':
            q = ch
        elif ch in '*?[':
            return True
        i += 1
    return False


def _glob_dir(p):
    """glob の語の、 glob の字の無い頭の dir（`~/MirumeAI/*/x` → `~/MirumeAI`。 頭から glob の字なら今の dir）"""
    keep = []
    for part in p.split('/'):
        if GLOB.search(part):
            break
        keep.append(part)
    d = '/'.join(keep)
    return d or ('/' if p.startswith('/') else '.')


def _glob_hit(p, cwd):
    """glob の書き先は、 glob の字の前の dir が、 効いているガード・設定と読み込み元の clone を中に持つか・その中なら当てる
    （名前を広げた先は読めない。 読めない物は止める。 #614）"""
    d = _glob_dir(p)
    r = _anc(d, cwd, True)
    return (r[0], r[1] + '（書き先 ' + p[:80] + ' の glob の字の前の dir ' + d + '）') if r else None


def _hit(p, cwd):
    """書き先の語 p が当たる守り（_prot。 書いたままの道と、 リンクを辿った道で見る）"""
    if isinstance(p, GlobPath):
        return _glob_hit(p, cwd)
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
    if isinstance(p, GlobPath):
        return _glob_hit(p, cwd)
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


def _py_args(args):
    """python の語を CPython の読み方で読む。 旗は、 最初の旗でない語（流す script）・`-`・`--` の次の語・`-c`・`-m`（まとめた
    旗の終わりも。 `-Bc`）で終わり、 その後ろは script・モジュール・コードの引数で、 python の旗でない（前は後ろの語の `-m`・`-c`
    も python の旗と読み、 script の道を書き先と読んで止めた。 #596 から移した止めすぎ。 #597）。 `-W`・`-X`・
    `--check-hash-based-pycs` は値を取る。 (形, 値, 後ろの語) を返す。 形は 'c'・'m'・'script'・'-'・''（旗だけ）、 値は
    (字, 読めたか)。 旗の所に読めない語があれば None"""
    i, n = 0, len(args)
    while i < n:
        v, r = args[i]
        if not r:
            return None
        if v == '--':
            if i + 1 < n:
                return ('script', args[i + 1], args[i + 2:]) if args[i + 1][1] else None
            return ('', None, [])
        if v == '-':
            return ('-', None, args[i + 1:])
        if v.startswith('--'):
            i += 2 if v == '--check-hash-based-pycs' else 1
            continue
        if not v.startswith('-'):
            return ('script', (v, r), args[i + 1:])
        nxt = i + 1
        for j in range(1, len(v)):
            ch = v[j]
            if ch not in 'cmWX':
                continue
            if j + 1 < len(v):
                val = (v[j + 1:], True)
            elif i + 1 < n:
                val, nxt = args[i + 1], i + 2
            else:
                return ('', None, [])               # 値の無い旗（python が断る）
            if ch in 'cm':
                return (ch, val, args[nxt:])
            break
        i = nxt
    return ('', None, [])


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


def _gen(words, cwd, loose=False):
    """読むだけの命令でない命令の語が指す道（--旗=道 の道も）。 .claude・.git を含む語だけを見る。 中で何を書くか読めない
    命令（道具・スクリプト）の引数の道は、 読み込み元の clone の作業ツリーの中の物でも、 .claude・.git を含まなければ
    当てない（その clone の中で道具を流すときの誤検知を増やさない。 #594）。 loose: 字の .claude・.git を含む語をすべて
    見る（`.github` の字も。 本文が読むだけと言い切れない for の頭の語。 #631 の前の読み方。 #635）"""
    out = []
    for w in words:
        for p in ([w, w.split('=', 1)[1]] if w.startswith('-') and '=' in w else [w]):
            lw = p.lower()
            if ('.claude' in lw or '.git' in lw) if loose else DOT_COMP.search(p):
                out.append(_hit(p, cwd))           # 道の部分の .claude・.git（`.github` の字では当てない。 #631）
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
            out += _lits(code[max(0, m.start() - 200):m.start()])[-1:]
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


#: 手元の道を 1 つ目の引数に取る open の類の module（`io.open(道, mode)` など。 ほかの受け手の `.open(mode)` は Path の形）
PY_OPEN_MODS = {'io', 'codecs', 'gzip', 'bz2', 'lzma', 'tarfile', 'builtins', 'os'}
PY_OS_W = {'remove', 'unlink', 'rename', 'renames', 'replace', 'symlink', 'link', 'chmod', 'lchmod', 'truncate', 'rmdir',
           'removedirs', 'chown', 'lchown', 'utime', 'mkfifo', 'mknod'}


class DirPath(str):
    """中へ広げて書く dir の書く先（`shutil.unpack_archive(…, <dir>)`・`<tar>.extractall(<dir>)` など。 _anc で照らす。 #614）"""
    __slots__ = ()


class AnyBase(str):
    """移る先を読めない chdir（`os.chdir(os.environ['HOME'])` など）の後の相対の書く先（#614）"""
    __slots__ = ()


def _like(t, s):
    """書く先 t と同じ種類（DirPath か）の字 s"""
    return DirPath(s) if isinstance(t, DirPath) else s
PY_METH_W = {'write_text', 'write_bytes', 'unlink', 'touch', 'chmod', 'lchmod', 'rmdir', 'symlink_to', 'hardlink_to'}
PY_MODE = re.compile(r'[rbtUwax+]{1,4}')


def _py_name(n):
    """式 n が名前と属性だけの並びなら、 点でつないだ名前（`os.path.expanduser`）。 違えば ''"""
    parts = []
    while isinstance(n, ast.Attribute):
        parts.append(n.attr)
        n = n.value
    if isinstance(n, ast.Name):
        parts.append(n.id)
        return '.'.join(reversed(parts))
    return ''


def _py_lit(n, depth=0):
    """書く先の式が、 ちょうど 1 つの字の値（`'…'`・`Path('…')`・`os.path.expanduser('…')` と、 その後ろの `.expanduser()`・
    `.resolve()`・`.absolute()`）なら、 その字。 違えば None（`p + '.tmp'`・f-string・`os.path.join(…)`・変数・`$` のある
    字など。 #635 の Reviewer B の MAJOR-2）"""
    while isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and not n.args and not n.keywords \
            and n.func.attr in ('expanduser', 'resolve', 'absolute'):
        n = n.func.value
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        s = n.value
    elif isinstance(n, ast.Call) and len(n.args) == 1 and not n.keywords and depth < 2 \
            and _py_name(n.func).rsplit('.', 1)[-1] in ('Path', 'PosixPath', 'PurePath', 'PurePosixPath', 'expanduser',
                                                         'abspath', 'realpath', 'normpath'):
        s = _py_lit(n.args[0], depth + 1)
    else:
        return None
    if not s or '$' in s or '`' in s or '\0' in s:
        return None
    return s


def _py_writes(code):
    """python のコードの書く呼び出し（open の類の書く mode・os・shutil の書く関数・Path の書くメソッド・1 つの引数の
    `.replace(…)`）の書く先の並び（_py_lit で読めた字か、 読めなければ None）。 コードを python として読めなければ None を
    返す（#635 の Reviewer B の MAJOR-2）。 コードが場所を変える（chdir・fchdir）ときは、 相対の書く先を読めない物（None）とし、
    移る先が字の値なら、 その道で広げた書く先も足す（MAJOR-5）"""
    try:
        tree = ast.parse(code)
    except Exception:
        return None
    out, bases = [], []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f, a = node.func, list(node.args)
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        star = any(isinstance(x, ast.Starred) for x in a) or any(k.arg is None for k in node.keywords)
        if isinstance(f, ast.Attribute):
            name, recv = f.attr, f.value
        elif isinstance(f, ast.Name):
            name, recv = f.id, None
        else:
            continue
        mod = _py_name(recv) if recv is not None else ''
        tg = None
        if name in ('chdir', 'fchdir'):           # os.chdir・os.fchdir・contextlib.chdir（場所を変える。 #635 の MAJOR-5）
            bases.append(None if star or name == 'fchdir' or not a else _py_lit(a[0]))
            continue
        if name.endswith('open') and (recv is None or mod in PY_OPEN_MODS or name != 'open'):
            m = a[1] if len(a) > 1 else kw.get('mode', kw.get('flags'))
            if (m is None and not star) and not (mod == 'os' and name == 'open'):
                continue                           # mode の無い open は読む
            if isinstance(m, ast.Constant) and isinstance(m.value, str) and not re.search(r'[wax+]', m.value):
                continue
            tg = [a[0] if a else kw.get('file', kw.get('name', kw.get('filename', kw.get('path'))))]
        elif name == 'open':                       # Path(…).open(mode)。 1 つ目の引数が字でない形（`webbrowser.open(url)`・
            m = kw.get('mode', a[0] if a else None)   # `Image.open(p)` など）は、 mode= で渡すときのほかは読む形と見る
            if (m is None and not star) or (a and m is a[0] and not isinstance(m, ast.Constant)):
                continue
            if isinstance(m, ast.Constant) and not (isinstance(m.value, str) and PY_MODE.fullmatch(m.value)
                                                    and re.search(r'[wax+]', m.value)):
                continue
            tg = [recv]
        elif mod == 'os' and name in PY_OS_W:
            tg = [a[0] if a else kw.get('path', kw.get('src'))]
            if name in ('rename', 'renames', 'replace', 'symlink', 'link'):
                tg.append(a[1] if len(a) > 1 else kw.get('dst'))
        elif mod == 'shutil' and (name.startswith('copy') or name in ('move', 'rmtree', 'chown')):
            if name.startswith('copy'):            # 写す元は変えない（写す先だけ）
                tg = [a[1] if len(a) > 1 else kw.get('dst')]
            elif name == 'move':
                tg = [a[0] if a else kw.get('src'), a[1] if len(a) > 1 else kw.get('dst')]
            else:
                tg = [a[0] if a else kw.get('path')]
        elif recv is not None and mod not in ('os', 'shutil') and name in PY_METH_W:
            tg = [recv]
        elif recv is not None and mod not in ('os', 'shutil') and (name == 'rename' or (
                name == 'replace' and len(a) == 1 and not node.keywords)):
            tg = [recv, a[0] if a else kw.get('target')]   # Path の rename・replace（str.replace は 2 つの引数）
        elif name in ('unpack_archive', 'extractall', 'extract') and (name != 'extract' or len(a) > 1 or 'path' in kw):
            # 書庫を dir の中へ広げる（ast の書く呼び出しの表に無かった。 #635 の Reviewer B の External。 #614）。 dir の
            # 無い extractall・unpack_archive は今の dir
            d = (a[1] if len(a) > 1 else kw.get('extract_dir')) if name == 'unpack_archive' else \
                (a[0] if a else kw.get('path')) if name == 'extractall' else (a[1] if len(a) > 1 else kw.get('path'))
            if star:
                out.append(None)
            elif d is None:
                out.append(DirPath('.'))
            else:
                s = _py_lit(d)
                out.append(DirPath(s) if s is not None else None)
            continue
        elif name == 'urlretrieve' and (len(a) > 1 or 'filename' in kw):
            tg = [a[1] if len(a) > 1 else kw.get('filename')]
        else:
            continue
        out += [None if (star or t is None) else _py_lit(t) for t in tg]
    if bases:                                      # 場所を変えるコードの相対の書く先は、 shell の場所では読めない
        rel = [t for t in out if t is not None and not t.startswith(('/', '~'))]
        keep = [t for t in out if t is None or t.startswith(('/', '~'))]
        joined = [_like(t, os.path.join(b, t)) for b in bases if b is not None for t in rel]
        if None in bases:
            # 移る先を読めない chdir があれば、 相対の書く先（字の値の chdir で広げた相対の道も）は、 どこの道か読めない物
            # として、 .claude・.git の部分を持つかで照らす（_code_hit。 #614）
            joined = [AnyBase(x) if not x.startswith(('/', '~')) else x for x in joined]
            rel_out = [AnyBase(t) for t in rel]
        else:
            rel_out = []
        out = keep + [None] * bool(rel) + rel_out + joined
    return out


def _home_path(p):
    """頭の ${HOME}・$HOME を家の道にする"""
    for k in ('${HOME}', '$HOME'):
        if p == k or p.startswith(k + '/'):
            return (HOME or k) + p[len(k):]
    return p


def _code_hit(code, cwd, py, lang='perl'):
    """python・perl・ruby・node・awk のコードが、 効いているガードと設定（と読み込み元の clone）へ書くか。 python は、 書く
    呼び出しの書く先の値で見て（_py_writes。 ちょうど 1 つの字の値だけを読めたとする）、 書く先を読めない呼び出しがあるときは、
    コードの中の道の形の値（.claude・.git の部分を持つ物）も書く先と見る（読めない物は止める）。 文章の中の道の字（here-doc の
    本文や -c の文の中の説明など）は書く先と見ない（#631）。 python として読めないコードは、 前の読み方（コードの中の
    .claude・.git の字をすべて書く先と見る）で見る（#635 の Reviewer B の MAJOR-2）。 コードが流す shell の命令（python の
    subprocess・os.system など〔_py_cmds〕、 perl・ruby・node・awk の system など〔_other_cmds〕）は、 shell の命令の文として
    照らす（#635 の Reviewer B の External。 #614）"""
    if py:
        cmds = _py_cmds(code)
        texts = [t for _, _, t in cmds] if cmds is not None else \
            [m.group(2) if m.group(1) else m.group(4) for m in STRLIT.finditer(code)] if SHELL_CALL.search(code) else []
    else:
        texts = _other_cmds(code, lang)
    for t in texts:
        x = scan(t, cwd, 1)
        if x:
            return x[0], x[1] + '（コードが流す shell の命令）'
    targets = _py_writes(code) if py else None
    if targets is not None and not targets and CODE_WRITE.search(code):
        targets = [None]                           # 書く呼び出しの形の字があるのに、 書く呼び出しを読めない（止める側）
    if not targets and not (CODE_WRITE if py else OTHER_WRITE).search(code):
        return None
    if targets is not None:                        # python として読めたとき（読めなければ前の読み方。 #635）
        unk = any(isinstance(p, AnyBase) for p in targets)
        for p in targets:
            if isinstance(p, AnyBase):             # 移る先を読めない chdir の後の相対の書く先（#614）
                if DOT_COMP.search(p):
                    return 'guard', '移る先を読めない chdir の後の、 .claude・.git の部分を持つ相対の書く先（' + p[:80] + '）'
                continue
            if p is not None:
                for q in [p] + [x.group(0) for x in PATH_LIT.finditer(p) if x.group(0) != p]:
                    q = _home_path(q)
                    r = _anc(q, cwd, True) if isinstance(p, DirPath) else _hit(q, cwd)
                    if r:
                        return r
        if None in targets:
            for s in _lits(code):
                if unk and PATH_SHAPED.fullmatch(s) and DOT_COMP.search(s) and not s.startswith(('/', '~', '$')):
                    return 'guard', '移る先を読めない chdir の後の、 .claude・.git の部分を持つ相対の道（' + s[:80] + '）'
                if PATH_SHAPED.fullmatch(s) and DOT_COMP.search(s):
                    for x in PATH_LIT.finditer(s):
                        r = _hit(_home_path(x.group(0)), cwd)
                        if r:
                            return r
            # 読み込み元の clone の作業ツリーの中へ書く呼び出しの道は、 前の読み方（書く呼び出しの括弧の中の値・メソッドの形の
            # 直前の値。 `open(p + '.tmp', 'w')`・`p = Path('CLAUDE.md'); p.write_text(…)`）でも見る（#594。 #635）
            for p in (_write_lits(code, True) if RS else ()):
                r = _hit(p, cwd)
                if r and r[0] == 'rs':
                    return r
        if re.search(r'''['"]\.claude['"]''', code) and re.search(r'settings|hooks', code):
            return 'guard', 'つないだ道の .claude の設定・フックへのコードの書き込み'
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
            b = os.path.basename(s.rstrip('/')) or '.'
            into = os.path.join(d, b)
            if bulk:
                a = _absp(d, cwd)
                inside = not whole and not s.endswith(('/', '/.')) and a is not None and os.path.isdir(a)
                r = _anc(into if inside else d, cwd, True)
            else:
                r = _hit(d, cwd) or (None if whole else _hit(into, cwd))
            if r:
                return r
    return None


def _runs_write(x, args):
    """命令 x（頭の名前）を流すと書きうるか（読むだけの命令でない・sed と perl の -i・awk の inplace。 find -exec と、
    find の出力を渡す先の見分け。 #614）"""
    vals = [v for v, r in args]
    return x not in READ_HEADS or (x in ('sed', 'perl') and _inplace(x, args)) \
        or (x in ('awk', 'gawk', 'mawk') and 'inplace' in vals)


def _finds_in(text):
    """文の中の find の命令の語の組（(値, 読めたか) の並び）。 読めない文は空（#614）"""
    try:
        lx = parse(text)
    except Unreadable:
        return []
    out = []
    for c in lx.cmds:
        ws = strip_head(c.words)[0]
        if ws and head_of(ws) == 'find':
            out.append(_pairs(ws[1:]))
    return out


def _find_roots_hit(args, cwd):
    """find の探す根を、 消す・書く先として照らす（-delete・-exec などの形と、 find の出力を消す命令へ渡す形）"""
    roots, k, unread = [], 0, False           # 探す根（頭の -H・-L・-P・-D・-O の旗の後、 式の前の語）
    while k < len(args):
        v, r = args[k]
        if r and v in ('-H', '-L', '-P'):
            k += 1
            continue
        if r and v == '-D':
            k += 2
            continue
        if r and v.startswith('-O'):
            k += 1
            continue
        if not r or isinstance(v, GlobPath):   # 読めない根（`$w`・`"$D"`・置換・glob の字のある道。 読める頭に
            unread = unread or v                 # 続く物も）。 今の dir を根と読まない（#597）
            k += 1
            continue
        if v.startswith(('-', '(', '!', ')')):
            break
        roots.append(v)
        k += 1
    x = _first(_anc(p, cwd) for p in (roots or ([] if unread else ['.'])))
    if x:
        return x
    if unread:
        # 根に読めない部分を含む find の消す・書く形は止める（読み込み元の clone の作業ツリーや効いているガード・設定の
        # 中を消しうる。 2026-12-23 の利用者の決定 28-a。 #603 の Reviewer B の MINOR-2。 glob の字は #614）
        return 'find', '根（' + unread[:60] + '）を読めない find の消す・書く形'
    if cwd is None and any(not p.startswith(('/', '~')) for p in (roots or ['.'])):
        # 今の場所が読めない（変数の先へ移った）ときの相対の根（根の無い find は今の dir）も止める（#614）
        return 'find', '今の場所（cd の先）を読めない find の消す・書く形'
    return None


def _git_out_hit(args, cwd):
    """git が引数のファイルへ書く形（--output〔log・diff・show など〕・format-patch の -o・--output-directory・archive の -o・
    bundle create・書く形の config -f・--file）の書き先の当たり。 -C の後ろの相対の道は -C の先で読む（#614。 #635 の
    Reviewer B の External の `git log --output`）"""
    g, i, n = cwd, 0, len(args)
    while i < n:
        v, r = args[i]
        if r and v == '-C' and i + 1 < n:
            g = _absp(args[i + 1][0], g) if args[i + 1][1] else None
            i += 2
            continue
        if r and v in GIT_GLOBAL_ARG:
            i += 2
            continue
        if r and v.startswith('-'):
            i += 1
            continue
        break
    if i >= n or not args[i][1]:
        return None
    sub, rest = args[i][0], args[i + 1:]
    outs = _opt_val(rest, ('--output',))
    if sub == 'format-patch':
        outs += [os.path.join(d, '0001.patch') for d in _opt_val(rest, ('-o', '--output-directory'))]
    elif sub == 'archive':
        outs += _opt_val(rest, ('-o',))
    elif sub == 'bundle':
        pos = _pos(rest)
        if len(pos) > 1 and pos[0] == 'create':
            outs.append(pos[1])
    elif sub == 'config':
        fs = _opt_val(rest, ('-f', '--file'))
        if fs and rs_change('config', [v for v, r in rest]):
            outs += fs
    return _first(_hit(p, g) for p in outs)


def _g3_cmd(h, head, args, cwd, loose=False):
    """1 つの命令の書き込みが、 効いているガードと設定（と読み込み元の clone の .git）に当たるか。 loose は _gen へ渡す"""
    vals = [v for v, r in args]
    # 個人の設定のフックを入れる・外す道具（見るだけの --dry-run・--help と、 効いていない --settings の先は通す）
    for v, r in [(head, True)] + list(args):
        if r and v.rsplit('/', 1)[-1] == 'install-user-hooks.py':
            if any(x in vals for x in ('--dry-run', '-h', '--help')):
                return None
            st = _opt_val(args, ('--settings',))
            if st and not any(_hit(p, cwd) for p in st):
                return None
            return 'guard', '個人の設定のフックを入れる・外す道具（install-user-hooks.py）'
    if h == 'git':
        return _git_out_hit(args, cwd)
    if h == 'gh' or h in MOVES:
        return None
    if read_exec(h, args):                         # 命令を流す旗のある読む命令（rg --pre・tar --to-command など）は、
        r = _gen([v for v, r in args if r], cwd)   # 中で何を書くか読めない道具と同じに、 引数の道を見る（#614）
        if r:
            return r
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
        paths = _pos(args, valued)
        # chmod・chown・chgrp・chattr の最初の語は mode・持ち主・群・属性で、 道ではない（#597。 前は `chmod 2770 $d` の
        # 2770 を道と読んだ）。 --reference で写す形と、 旗の形の mode（`chmod -x f`）と、 頭の語を読めないときは、 そのまま
        if h in ('chmod', 'chown', 'chgrp', 'chattr') and paths and not _opt_val(args, ('--reference',)) \
                and not any(v.startswith('--reference=') for v, r in args if r) \
                and not (h == 'chmod' and any(r and re.fullmatch(r'-[rwxXst]+', v) for v, r in args)) \
                and not (h == 'chattr' and any(r and re.fullmatch(r'-[a-zA-Z]+', v) and not v.startswith(('-R', '-V', '-f'))
                                               for v, r in args)):
            first = next(((v, r) for v, r in args if not (r and v.startswith('-') and v != '-')), None)
            if first is not None and first[1] and paths[0] == first[0]:
                paths = paths[1:]
        return _first((_anc(p, cwd) if rec else _hit(p, cwd)) for p in paths)
    if h == 'dd':
        return _first(_hit(v[3:], cwd) for v, r in args if r and v.startswith('of='))
    if h in ('sed', 'perl') and _inplace(h, args):
        return _first(_hit(p, cwd) for p in _pos(args, ('-e', '--expression', '-f', '--file', '-l', '--line-length',
                                                         '-E', '-I', '-M', '-m')))
    if h == 'sed':                                 # sed の w・W の命令と s の w の旗が書くファイル（#614）
        for w in _sed_progs([Word(v, v, rd=r) for v, r in args]):
            for f in (_sed_scan(w.value)[1] if w.rd else ()):
                r = _hit(_home_path(f), cwd)
                if r:
                    return r[0], r[1] + '（sed の w の書き先）'
    if h in ('awk', 'gawk', 'mawk'):
        if 'inplace' in vals:
            return _first(_hit(p, cwd) for p in _pos(args, ('-i', '-f', '-v', '-F')))
        prog = _pos(args, ('-i', '-f', '-v', '-F'))[:1] if not _opt_val(args, ('-f',)) else []
        return _first(_code_hit(p, cwd, False, 'awk') for p in prog)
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
                if '/' in vals[k + 1]:                 # 道の付いた命令の名前は、 読むだけの表で引かない（#614）
                    x = ''
                if x not in READ_HEADS or (x in ('sed', 'perl') and _inplace(x, rest)) \
                        or (x in ('awk', 'gawk', 'mawk') and 'inplace' in vals):
                    bad = True
        if not bad:
            return None
        return _find_roots_hit(args, cwd)
    if h == 'zip':
        return _first(_hit(p, cwd) for p in _pos(args, ('-b', '-n', '-t', '-tt', '-x', '-i'))[:1])
    if HD_PYTHON.fullmatch(h):
        pa = _py_args(args)
        if pa is None:                              # 旗の所に読めない語（どこまでが python の旗か読めない）: 前の読み方
            code = _opt_val(args, ('-c',))
            if code:
                return _code_hit(code[0], cwd, True)
            pos = _pos(args, ('-W', '-X', '-m', '--check-hash-based-pycs'))
            mod = _opt_val(args, ('-m',))
            if mod:
                return _first(_hit(p, cwd) for p in pos[1:2]) if mod[0] == 'json.tool' else _gen(pos, cwd)
            return _gen(pos[1:], cwd)
        kind, val, rest = pa
        if kind == 'c' and val[1]:
            return _code_hit(val[0], cwd, True)
        pos = _pos(rest)
        if kind == 'm' and val[1] and val[0] == 'json.tool':
            return _first(_hit(p, cwd) for p in pos[1:2])
        return _gen(pos, cwd)                       # 流す script そのものは読むだけ。 後ろの語は script・モジュールの引数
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
            return _first(_code_hit(c, cwd, False, _lang(h)) for c in code)   # 後ろのファイルは読むだけ（-i は上で見た）
        return _gen(_pos(args, ('-I', '-M', '-m', '-r', '--require'))[1:], cwd)
    if h in SHELLS:
        return _gen(_pos(args, ('-o', '-O', '+o', '+O', '--rcfile', '--init-file'))[1:], cwd)
    if h in READ_HEADS:
        return None
    return _gen([v for v, r in args if r], cwd, loose)   # 読むだけの命令でない命令の引数の道（流す命令の名前そのものは見ない）


def _hv_cmd(h, args, cwd):
    """門の印の行（G-5）を、 gh の本文・題か git commit の文の値か、 読める本文のファイルに書く命令か"""
    vals = [v for v, r in args]
    b0 = cwd
    if h == 'gh':
        cmds = gh_words(plain_words(vals))[0]
        if tuple(c for c, _ in cmds[:2]) not in HV_GH:
            return None
        texts, files = ('-b', '--body', '-t', '--title', '--subject'), ('-F', '--body-file')
    elif h == 'git':
        if git_split_vals(vals)[0] != 'commit':
            return None
        for d in _opt_val(args[:next((k for k, (v, r) in enumerate(args) if v == 'commit'), 0)], ('-C',)):
            b0 = _absp(d, b0)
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
        for b in dict.fromkeys((b0, cwd, os.getcwd())):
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
            i += 2
            continue
        if v == '--config-env' or v.startswith('--config-env='):
            return '--config-env'
        if v in GIT_GLOBAL_ARG:
            i += 2
            continue
        if v.startswith('-'):
            i += 1
            continue
        break
    return ''


def _pairs(ws, glob=True):
    """語の (値, 読めたか)。 引用しない glob の字がある語の値は GlobPath（書き先の照らしが glob として見る。 #614）。
    glob が偽なら、 glob の字も名前の字として見る（for の頭の語の並びなど、 書き先でない語）"""
    return [((GlobPath(w.value) if glob and w.rd and glob_word(w) else w.value), w.rd) for w in ws]


def _move1(h, args, cwd, old, stack):
    """移動の後の (場所, 移れたか)。 場所が読めないときは None（G-3 の照らしの場所の読み方）"""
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
        return cwd, False
    if h == 'pushd':
        stack.append(cwd)
    return p, True


#: for の変数を読むだけに使うと言い切れる命令（引数の道へ書く旗が無く、 中で命令を流さない。 #635 の Reviewer B の MAJOR-1）
RO_USE = {'cat', 'head', 'tail', 'grep', 'egrep', 'fgrep', 'rg', 'wc', 'ls', 'stat', 'sha1sum', 'sha224sum', 'sha256sum',
          'sha384sum', 'sha512sum', 'md5sum', 'b2sum', 'cksum', 'sum', 'cmp', 'diff', 'od', 'hexdump', 'strings', 'nl',
          'tac', 'rev', 'cut', 'tr', 'column', 'comm', 'realpath', 'readlink', 'basename', 'dirname', 'test', '[', '[[',
          'echo', 'printf', 'true', 'false', ':', 'du', 'jq', 'namei', 'lsattr', 'getfacl'}
#: その変数を使う文の管の後ろに置いてよい命令（受けた物を道や命令として使わない。 sed・awk は _sed_safe・_awk_safe）
PIPE_RO = RO_USE | {'sort', 'uniq', 'less', 'more', 'paste', 'xxd', 'fold', 'base64'}   # tee は受けた物をファイルに残す
#: 読むだけの git の子命令（引数の道へ書かない。 書く旗〔--output・-o・-O〕は別に見る）
GIT_RO = {'status', 'show', 'log', 'diff', 'rev-parse', 'ls-files', 'ls-tree', 'cat-file', 'describe', 'rev-list',
          'merge-base', 'show-ref', 'for-each-ref', 'blame', 'shortlog', 'grep', 'whatchanged', 'name-rev', 'diff-tree',
          'diff-files', 'diff-index', 'check-ignore', 'check-attr', 'cherry', 'ls-remote', 'show-branch', 'var',
          'count-objects', 'verify-commit', 'verify-tag', 'range-diff', 'hash-object'}
#: 読み込み元の clone でも通す、 その Repository の中だけを変える git の子命令（fetch・pull --ff-only。 rs_change が見る）
GIT_RS_OK = {'fetch', 'pull'}
FIND_WR = {'-delete', '-fprint', '-fprint0', '-fprintf', '-fls', '-exec', '-execdir', '-ok', '-okdir'}
BRANCH_LIST = {'--show-current', '-a', '--all', '-r', '--remotes', '-v', '-vv', '--verbose', '-l', '--list', '--no-color',
               '--color', '--column', '--no-column', '-q', '--quiet', '-i', '--ignore-case', '--omit-empty'}


def _git_reads(args, ref, heads):
    """git の後ろの語 args が、 変数（ref）の値を読むだけに使う形か: 読むだけの子命令（GIT_RO と、 一覧だけの branch・tag・
    worktree・stash・remote・reflog・submodule・読む形の config）で、 書く旗が無く、 変数の語が旗でも -c の値でもなく、 ほかの
    読めない語が無い。 fetch・pull（rs_change が通す形だけ）は、 変数が -C の値だけで、 その語が値ごとの道（alts）を持ち
    （場所の照らしが読み込み元の clone を値ごとに見る）、 for の頭の値に .claude・.git の部分が無いときだけ。 heads: for の頭の
    値の並び"""
    i, n, cval_ref = 0, len(args), []
    while i < n:
        w = args[i]
        if w.rd and w.value in GIT_GLOBAL_ARG:
            if w.value in ('-c', '--config-env') and i + 1 < n and ref.search(args[i + 1].raw):
                return False
            if w.value == '-C' and i + 1 < n and ref.search(args[i + 1].raw):
                cval_ref.append(args[i + 1])
            i += 2
            continue
        if not w.rd:
            return False
        if w.value.startswith('-'):
            i += 1
            continue
        break
    else:
        return True
    sub, rest = args[i].value, args[i + 1:]
    vals = [x.value for x in rest]
    if any(not x.rd for x in rest):
        if sub in GIT_RS_OK or any(x.raw.startswith('-') or not ref.search(x.raw) for x in rest if not x.rd):
            return False
    if any(x.rd and (x.value.startswith(('--output', '-O')) or x.value == '-o') for x in rest):
        return False
    if sub in GIT_RO:
        return not (sub == 'hash-object' and any(v in ('-w', '--stdin-paths') for v in vals))
    pos = [v for v in vals if not v.startswith('-')]
    if sub == 'branch':
        return all(v in BRANCH_LIST or v.startswith(('--format=', '--sort=', '--contains', '--no-contains', '--merged',
                                                     '--no-merged', '--points-at', '--color=', '--column='))
                   for v in vals if v.startswith('-')) and (not pos or any(v in ('-l', '--list') for v in vals))
    if sub == 'tag':
        return not pos or any(v in ('-l', '--list') for v in vals)
    if sub == 'worktree':
        return bool(pos) and pos[0] == 'list'
    if sub in ('stash', 'remote', 'config', 'submodule'):
        return not rs_change(sub, vals)
    if sub == 'reflog':
        return not pos or pos[0] == 'show'
    if sub in GIT_RS_OK:
        return not rs_change(sub, vals) and bool(cval_ref) and all(w.alts for w in cval_ref) \
            and not any(DOT_COMP.search(h) or '.claude' in h.lower() for h in heads)
    return False


def _gh_reads(args, ref):
    """gh の後ろの語 args が、 変数（ref）の値を読むだけに使う形か（pr・issue などの view・list・status・diff・checks と
    api・search。 手元のファイルへ書かない。 変数の語が旗でない）"""
    cmds, unsure = gh_words(args)
    if unsure or not cmds or not args[cmds[0][1]].rd:
        return False
    s1 = cmds[0][0]
    s2 = cmds[1][0] if len(cmds) > 1 and args[cmds[1][1]].rd else ''
    if not (s1 in ('api', 'search') or (s1 in ('pr', 'issue', 'run', 'release', 'repo', 'workflow', 'label')
                                        and s2 in ('view', 'list', 'status', 'diff', 'checks'))):
        return False
    return not any(ref.search(w.raw) and w.raw.startswith('-') for w in args)


def _sed_safe(args):
    """sed の語 args が、 ファイルを書かず命令を流さない形か（-i・-f・`w`・`W`・`e`・`r`・`R` の無い、 s・p・d・q・n・= と
    番地だけの文。 s の旗は g・p・i・I・m・M・数だけ）"""
    pairs = [(w.value, w.rd) for w in args]
    if _inplace('sed', pairs) or _has(pairs, 'f', ('--file',)):
        return False
    progs, skip = [], False
    for k, w in enumerate(args):
        if skip:
            skip = False
            continue
        if w.rd and w.value in ('-e', '--expression'):
            if k + 1 >= len(args) or not args[k + 1].rd:
                return False
            progs.append(args[k + 1].value)
            skip = True
        elif w.rd and w.value.startswith('--expression='):
            progs.append(w.value.split('=', 1)[1])
        elif w.rd and w.value.startswith('-e') and len(w.value) > 2:
            progs.append(w.value[2:])
    if not progs:
        first = next((w for w in args if not (w.rd and w.value.startswith('-'))), None)
        if first is None or not first.rd:
            return first is None
        progs.append(first.value)
    for p in progs:
        rest, i = [], 0
        while i < len(p):
            ch = p[i]
            if ch == 's' and i + 1 < len(p) and not p[i + 1].isalnum() and p[i + 1] not in '\\\n ':
                d, j, parts = p[i + 1], i + 2, 0
                while j < len(p) and parts < 2:
                    if p[j] == '\\':
                        j += 2
                        continue
                    if p[j] == d:
                        parts += 1
                    j += 1
                if parts < 2:
                    return False
                m = re.match(r'[gpiImM0-9]*', p[j:])
                i = j + m.end()
                continue
            if ch == '/':                          # /re/ の番地
                j = i + 1
                while j < len(p) and p[j] != '/':
                    j += 2 if p[j] == '\\' else 1
                i = j + 1
                continue
            rest.append(ch)
            i += 1
        if not re.fullmatch(r'[\s0-9,$;!{}pdqnNP=~+-]*', ''.join(rest)):
            return False
    return True


def _awk_safe(args):
    """awk の語 args が、 ファイルを書かず命令を流さない形か（-f・inplace の無い、 `>`・`|`・system・getline・close・fflush の
    無い文）"""
    if any(w.rd and (w.value in ('-f', '--file', '-i', '--include', '-E', '--exec') or w.value.startswith('-f'))
           for w in args):
        return False
    skip = False
    for w in args:
        if skip:
            skip = False
            continue
        if w.rd and w.value in ('-F', '-v', '--field-separator', '--assign'):
            skip = True
            continue
        if w.rd and w.value.startswith('-'):
            continue
        return w.rd and not re.search(r'[>|]|\b(?:system|getline|close|fflush)\b', w.value)
    return True


def _plain_head(ws):
    """命令の名前の語が、 道の付かない・引用しない・逃がしの無い名前か（`~/scratch/cat`・`./cat`・`\\cat`・`"cat"` は、 読むだけの
    表で引かない。 #635 の Reviewer B の MINOR-2）"""
    return bool(ws) and ws[0].rd and not ws[0].quoted and ws[0].raw == ws[0].value and '/' not in ws[0].value


def _use_ok(h, ws, ref, heads):
    """命令（頭 h・語 ws）が、 変数（ref）を読むだけに使う形か"""
    if not _plain_head(ws):
        return False
    if h in RO_USE:
        return not (h == 'printf' and any(w.rd and w.value.startswith('-v') for w in ws[1:]))
    if h == 'find':
        return not (any(w.rd and w.value in FIND_WR for w in ws[1:])
                    or any(not w.rd and not ref.search(w.raw) for w in ws[1:]))
    if h == 'sed':
        return _sed_safe(ws[1:])
    if h in ('awk', 'gawk', 'mawk'):
        return _awk_safe(ws[1:])
    if h == 'git':
        return _git_reads(ws[1:], ref, heads)
    if h == 'gh':
        return _gh_reads(ws[1:], ref)
    return False


def _reads_only(lx, ref, heads, depth=0):
    """文 lx の中で、 変数（ref。 for の変数と、 それを代入した変数・`set --` の位置の変数）を使う所がどれも読むだけと言い
    切れるか: 使う命令が _use_ok で、 変数の語が旗でない。 向け先・here-string・heredoc の本文（引用の有無によらない）・命令の
    前に付ける代入と語（`F=$f cmd`・`xargs`）・`>(…)` に変数が無い。 管の後ろは PIPE_RO と、 書かない sed・awk だけ
    （xargs・shell・while read などで渡さない）。 置換の中も同じに読む。 代入だけの命令（`a=$(… $f …)`）は、 その変数も
    同じに追う（_for_reads_only）。 #635"""
    if depth > 4 or 'renamed' in lx.flags or '>(' in lx.s:
        return False
    for hd in lx.hds:
        if hd.body is None or ref.search(hd.body):
            return False
    for c in lx.cmds:
        if any(ref.search(w.raw) for op, w in c.wt) or any(ref.search(w.raw) for w in c.hs):
            return False
        ws, envs, ctl = strip_head(c.words)
        pre = c.words[:len(c.words) - len(ws)]
        if ws and any(ref.search(w.raw) for w in pre):
            return False
        h = head_of(ws)
        if c.sep in ('|', '|&') and (any(w.rd and base(w.value) in PREFIXES for w in pre) or not _plain_head(ws) or not (
                h in PIPE_RO or (h == 'sed' and _sed_safe(ws[1:])) or (h in ('awk', 'gawk', 'mawk') and _awk_safe(ws[1:])))):
            return False
        if h == 'set' and any(w.rd and (w.value == 'allexport' or re.fullmatch(r'-[A-Za-z]*a[A-Za-z]*', w.value))
                              for w in ws[1:]):
            return False                           # 変数を外へ渡す（set -a）
        for t in c.subs:
            if ref.search(t):
                try:
                    if not _reads_only(parse(t), ref, heads, depth + 1):
                        return False
                except Unreadable:
                    return False
        uses = [w for w in ws if ref.search(w.raw)]
        if any(w.value != '/dev/null' for op, w in c.wt) and (uses or not ws or h in ('done', 'fi', 'esac')):
            return False                           # 変数の値を含みうる出力をファイルに残す（後で道として渡しうる）
        if not uses or (h == 'set' and ws[1:2] and ws[1].rd and ws[1].value == '--'):
            continue                               # 代入だけの命令・`set -- $r`（_for_reads_only が追う）
        if any(w.raw.startswith('-') for w in uses) or not _use_ok(h, ws, ref, heads):
            return False
    return True


def _var_ref(names, pos):
    """変数の名前の並びと位置の変数（`$1`・`$@` など）を使う所の形"""
    alt = '|'.join(re.escape(n) for n in sorted(names)) + (r'|[1-9@*]' if pos else '')
    return re.compile(r'\$\{?[#!]?(?:' + alt + r')(?![A-Za-z0-9_])')


def _for_reads_only(lx, ws):
    """for・select の変数（`for f in …` の f）を、 文のどこでも読むだけに使うと言い切れるか（言い切れれば頭の語を書き先と
    見ない。 #631）。 頭の値が旗の形・変数を替える・外へ渡す文（var_changed）・読むだけと言い切れない使い方（_reads_only）
    は言い切れない（頭の語を前のとおり照らす。 #635 の Reviewer B の MAJOR-1）。 代入だけの命令でその変数を含む値を代入した
    変数（`a=$(git show HEAD:$f | sha256sum)`）と、 `set -- $r` の後の位置の変数も、 同じに追う（間接の代入 `g=$f; cp … $g`
    は、 g の使い方で止める）"""
    name = ws[1].value if len(ws) > 1 and ws[1].rd else ''
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
        return False
    heads = [w.value for w in ws[3:] if w.rd]
    if any(h.startswith('-') for h in heads) or var_changed(lx, name, ws[1]) or var_indirect(lx):
        return False
    names, pos = {name}, False
    while True:
        ref, more = _var_ref(names, pos), False
        for c in lx.cmds:
            cws, envs, ctl = strip_head(c.words)
            if not cws:
                for w in c.words:
                    m = re.match(r'([A-Za-z_][A-Za-z0-9_]*)\+?=', w.raw)
                    if m and ref.search(w.raw) and m.group(1) not in names:
                        names.add(m.group(1))
                        more = True
            elif not pos and head_of(cws) == 'set' and any(ref.search(w.raw) for w in cws[1:]):
                pos = more = True
        if not more:
            break
    for n in names - {name}:                       # 追う変数を外へ渡す・替える命令（export a・read a など）
        e = re.compile(r'(?<![A-Za-z0-9_${])' + re.escape(n) + r'(?![A-Za-z0-9_])')
        for c in lx.cmds:
            cws, envs, ctl = strip_head(c.words)
            if (cws and n in envs) or (head_of(cws) in VAR_HEADS and any(e.search(w.raw) for w in cws[1:])):
                return False
    return _reads_only(lx, ref, heads)


def scan(text, cwd, depth=0, top=False):
    """命令の文を読み、 上の G-3・G-2 の .git・G-5 の止める理由（(種類, 文)）を返す。 G-4 と G-5 の印は控える。
    読めない文は、 読めない形の照らしが止めるので、 ここでは見ない"""
    if depth > 6:
        return None
    try:
        lx = parse(text, top)
    except Unreadable:
        return None
    saved = ENV[0]
    ENV[0] = _assigns(lx, saved)                   # 文の中の変数の代入の値の候補（読めない書き先を広げる。 #614）
    try:
        return _scan(lx, cwd, depth)
    finally:
        ENV[0] = saved


def _expand_args(words, args):
    """読めない語を値の候補（_word_cands）で広げた語の組の並び（広げる語が無ければ空。 組は CAND_MAX まで。 #614）"""
    idx = []
    for k, (w, (v, r)) in enumerate(zip(words, args)):
        if not r:
            cs = _word_cands(w)
            if cs:
                idx.append((k, cs))
    if not idx:
        return []
    combos = [list(args)]
    for k, cs in idx:
        g = glob_word(words[k])                    # 引用しない glob の字が元の語にあるときだけ glob と見る
        combos = [cb[:k] + [(GlobPath(v) if g and GLOB.search(v) else v, True)] + cb[k + 1:] for cb in combos for v in cs]
        combos = combos[:CAND_MAX]
    return combos


def _g3_wide(h, head, ws, args, cwd, loose=False):
    """_g3_cmd を、 道の付いた読む命令（`~/x/cat`。 読むだけと見ない。 #635 の Reviewer B の External）と、 読めない語を文の中の
    値の候補で広げた語の組（`x=<道>; cp … $x`・`cp … $(echo <道>)`）でも照らす（#614）"""
    plain = _plain_head(ws)
    x = _g3_cmd(h, head, args, cwd, loose)
    if not x and h in READ_HEADS and not plain:
        x = _gen([v for v, r in args if r], cwd, loose)
    if x:
        return x
    for a2 in _expand_args(ws[1:], args):
        x = _g3_cmd(h, head, a2, cwd, loose)
        if not x and h in READ_HEADS and not plain:
            x = _gen([v for v, r in a2 if r], cwd, loose)
        if x:
            return x[0], x[1] + '（変数・置換を文の中の値で広げた書き先）'
    return None


def _scan(lx, cwd, depth):
    old, stack, pipe_find, cw_of = None, [], None, {}
    vcwd = False                                   # 今の場所を、 変数の値から読んだか（find の相対の根は読めない場所のまま。 #614）
    for c in lx.cmds:
        if c.sep not in ('|', '|&'):
            pipe_find = None
        for op, w in c.wt:
            if w.rd:
                x = _hit(GlobPath(w.value) if glob_word(w) else w.value, cwd)
                if x:
                    return x[0], x[1] + 'への向け先'
            else:                                  # 読めない向け先は、 文の中の値の候補で広げて見る（#614）
                for v in _word_cands(w):
                    x = _hit(GlobPath(v) if glob_word(w) and GLOB.search(v) else v, cwd)
                    if x:
                        return x[0], x[1] + 'への向け先（変数・置換を文の中の値で広げた道）'
        for st in c.subs:
            x = scan(st, cwd, depth + 1)
            if x:
                return x
        ws, envs, ctl = strip_head(c.words)
        pre = c.words[:len(c.words) - len(ws)]
        ccwd = cwd                                 # env -C・--chdir、 sudo -D の命令は、 その dir で流れる（#614）
        for w in prefix_dirs(pre):
            if w.rd:
                ccwd = _absp(w.value, ccwd)
            else:
                cs = _word_cands(w)
                ccwd = _absp(cs[0], ccwd) if len(cs) == 1 else None
        cw_of[id(c)] = ccwd
        for e in envs:
            if CFG_NAMES.fullmatch(e):
                CFG_EXT[0] = CFG_EXT[0] or e
        h = head_of(ws)
        # find の出力を、 管の先の xargs で消す・書く命令へ渡す形は、 find の根を消す先として照らす（#614）
        if pipe_find is not None and c.sep in ('|', '|&') \
                and any(w.rd and base(w.value) == 'xargs' for w in c.words[:len(c.words) - len(ws)]) and ws \
                and (h is None or _runs_write(h, _pairs(ws[1:]))):
            x = _find_roots_hit(*pipe_find)
            if x:
                return x[0], x[1] + '（find の出力を xargs で渡す命令）'
        if h is None:
            continue
        head = ws[0].value
        args = _pairs(ws[1:], h not in CONTROL)     # for の頭の語の並びなどは書き先でない
        if h == 'find':
            pipe_find = (args, None if vcwd else ccwd)
        # 置換の中の find の出力を、 消す・書く命令の引数にする形（`rm -rf $(find …)`。 #614）
        if c.subs and h not in DATA_HEADS and h not in CONTROL and _runs_write(h, args):
            for t in c.subs:
                for fargs in _finds_in(t):
                    x = _find_roots_hit(fargs, None if vcwd else cwd)
                    if x:
                        return x[0], x[1] + '（置換の中の find の出力を渡す命令）'
        if h in MOVES:
            # 移る先の読めない語は、 頂の段（括弧・制御の語の外）で、 文の中の値がちょうど 1 つの、 今ある dir なら、 その値で
            # 読む（#614。 括弧の中の cd は外の命令の場所を変えない・まだ無い dir は前のとおり読めない場所）
            a2 = []
            for w, (v, r) in zip(ws[1:], args):
                cs = [] if r or c.depth else _word_cands(w)
                if len(cs) == 1 and HOME and (cs[0] == '~' or cs[0].startswith('~/')):
                    cs = [HOME + cs[0][1:]]
                if len(cs) == 1 and not (cwd is not None or cs[0].startswith('/')):
                    cs = []
                if len(cs) == 1 and not os.path.isdir(os.path.join(cwd or '/', cs[0])):
                    cs = []
                a2.append((cs[0], True) if len(cs) == 1 else (v, r))
            new, ok = _move1(h, a2, cwd, old, stack)
            if ok:
                old, cwd = cwd, new
                vcwd = a2 != args or (vcwd and new is not None and not any(r and v.startswith('/') for v, r in args))
            continue
        if h in EXPORTS:
            for v, r in args:
                if r and CFG_NAMES.fullmatch(v.split('=', 1)[0]):
                    CFG_EXT[0] = CFG_EXT[0] or v.split('=', 1)[0]
        codes = []                                 # この命令が中で流す文（照らす場所は ccwd）
        if h == 'git':
            cg = _cfg_git(args)
            if cg:
                CFG_EXT[0] = CFG_EXT[0] or cg
            codes += git_code(ws[1:], pre)         # -c core.pager=…・submodule foreach などの文（#614）
        if h in SHELLS:                          # 包みの中身（-c の文。 -lc・-ec などのまとまりも）と here-string の文
            code, j = shell_code(ws[1:], h)
            codes += ([code] if code is not None else []) + list(c.hs)
        elif h not in DATA_HEADS:                # 知らない命令が中で流す shell の文（`<命令> sh -c "<文>"`。 #603 の
            code = wrapped_code(ws[1:], guess=True)   # Reviewer B の MAJOR-1。 名前を読めない shell も。 #614）
            if code is not None:
                codes.append(code)
            elif stdin_shell(ws):
                codes += c.hs                      # 包みの shell に here-string で渡す文（#614）
            if h in CODE_HEADS:
                codes += [w for w, sure in code_words(h, ws[1:])]
            codes += exec_code(h, ws[1:])
            rest = dd_rest(h, ws)                  # 道具の `--` の後ろの命令（#614）
            if rest is not None:
                codes.append(Word(rest, rest))
            if h not in ('find', 'git', 'gh'):   # 知らない包みの引数として渡した find（`busybox find …`。 #614）
                for j, (v, r) in enumerate(args):
                    if r and base(v) == 'find':
                        x = _g3_cmd('find', v, args[j + 1:], None if vcwd else ccwd)
                        if x:
                            return x
                        break
        for code in codes:
            if code.rd:
                x = scan(code.value, ccwd, depth + 1)
                if x:
                    return x
        if h == 'eval' and all(r for v, r in args):
            x = scan(' '.join(v for v, r in args), cwd, depth + 1)
            if x:
                return x
        if h in ('for', 'select'):               # for の頭の語は、 文がその変数を読むだけに使うと言い切れれば書き先と
            # 見ない（#631）。 言い切れなければ、 前のとおり .claude・.git の字の語を書き先と見る（#635 の Reviewer B の MAJOR-1）。
            # 置換（`$( )`・逆引用符・`<( )`）・包み・eval・shell に渡す本文の中の for（depth が 1 から）は、 出力が書く命令の
            # 引数・向け先・代入・標準入力になりうるので、 いつも前のとおり照らす（#614 の find と同じ考え。 MAJOR-4）
            x = None if depth == 0 and _for_reads_only(lx, ws) else _g3_wide(h, head, ws, args, cwd, loose=True)
        elif h in CONTROL:                       # ほかの制御の語の頭（case・[[ など）は、 書く命令でない
            x = None
        else:
            x = _g3_wide(h, head, ws, args, None if vcwd and h == 'find' else ccwd) or _hv_cmd(h, args, ccwd)
        if x:
            return x
    for hd in lx.hds:                              # shell に渡す本文は命令の文として、 python などに渡す本文はコードとして
        ws = strip_head(hd.cmd.words)[0] if hd.cmd else []
        h = head_of(ws) or ''
        # 本文は、 その命令の時の場所（env -C の先も。 #614）と、 前のとおりの文の終わりの場所の両方で照らす
        for hcwd in dict.fromkeys(([cw_of.get(id(hd.cmd), cwd)] if hd.cmd else []) + [cwd]):
            if h in SHELLS or h == 'eval' or not ws or stdin_shell(ws):
                x = scan(hd.body, hcwd, depth + 1)
            elif HD_PYTHON.fullmatch(h):
                x = _code_hit(hd.body, hcwd, True)
            elif h in ('perl', 'ruby', 'node', 'nodejs'):
                x = _code_hit(hd.body, hcwd, False, _lang(h))
            else:
                x = None
            if x:
                return x
    return None


# ------------------------------------------------------------------ 命令の文を照らす
def check_bash(cmd):
    A = analyze(cmd, top=True)
    ENV[0] = _assigns(A.lx) if A.lx is not None else {}   # 文の中の変数の代入の値の候補（#614）
    if A.lx is None:                               # 読めない文は、 書き込みのある読めない形として扱う
        raise Deny('読めない形の命令の中の git・gh の書き込み（包み・括弧・置換・管・複数の行などを含む）', CX_HINT)
    # 効いているガードと設定・読み込み元の clone の .git・門の印の行・外から渡す git の設定（#594）
    try:
        why = scan(cmd, os.getcwd(), top=True)
        if not why and HV_SEEN[0] and HV.search(cmd):
            why = ('hv', '門の印の行を書く gh・git の文（同じ文の本文）')
        if not why and CFG_EXT[0] and A.wr:
            why = ('cfg', '外から渡す git の設定（' + CFG_EXT[0] + '）のある命令の文の書き込み')
    except Deny:
        raise
    except Exception:                              # 読み方が落ちたら止める（判断できないときは拒否する）
        why = ('guard', '書き先を読めない（読み方の中の失敗）')
    if why:
        kind, text = why
        if kind == 'guard':
            raise Deny('shell の命令による書き換え: ' + text, GUARD_HINT)
        if kind == 'rs':
            raise Deny('shell の命令による書き換え: ' + text, RS_HINT)
        if kind == 'find':
            raise Deny('shell の命令による書き換え: ' + text, FIND_HINT)
        if kind == 'cfg':
            raise Deny(text, CFG_HINT)
        raise Deny(text, HV_HINT)
    # git・gh ごとの場所を決める（命令は流れる順にたどる）
    DATA_OK[0] = data_ok(A.lx)
    st = St({os.getcwd()})
    st.root = A.lx
    walk(A.lx, st, True)
    # for の頭の値で引用しない語から外した -C の値で、 値ごとの道を作れない物（-C を重ねた形・基の場所を読めない相対の
    # 値）は、 引用しない語に戻す（12-a のまま止める。 #635 の Reviewer B の MAJOR-3）
    wr_more = False
    for h, args, envs, places, switched, exported, mode in st.items:
        if h == 'git' and mode != 'raw' and any(w.freed for w in args):
            back = [w for p in places for w in _alts_unread(args, p)]
            for w in back:
                w.bare = True
            wr_more = wr_more or (bool(back) and git_write(args))
    # 読めない形（包み・括弧の中の命令・命令の置換・管・&・||・制御の語・複数の行など）の中の書き込みは、 場所を
    # 読み解かずに止める（#472。 2026-12-15 の人の決定 2-A）。 引用しない変数・置換・{a,b} のある git・gh は、 空白で
    # 割れて別の子命令や旗になりうるので、 書き込みと見て止め、 引用で囲むよう知らせる（段 4 の決めること 12-a。
    # 引用した変数は 1 語なので、 読むだけの命令なら通す）
    if A.cx and (A.wr or wr_more):
        for h, args, envs, places, switched, exported, mode in st.items:
            bare = [w.raw for w in args if w.bare]
            if mode == 'raw':
                continue
            if bare and (git_write(args) if h == 'git' else gh_write(args)):
                raise Deny('読めない形の中の、 引用しない変数・置換のある ' + h + ' の命令（' + ' '.join(bare)[:80] + '）',
                           QUOTE_HINT)
        if A.uhead:
            raise Deny('読めない命令の頭（' + A.uhead + '）のある命令の文（中身が git・gh かもしれない）', UHEAD_HINT)
        raise Deny('読めない形の命令の中の git・gh の書き込み（包み・括弧・置換・管・複数の行などを含む）', CX_HINT)
    # 場所ごとに照らす
    total = sum(len(it[3]) for it in st.items if it[6] != 'raw')
    raws = sum(len(it[3]) for it in st.items if it[6] == 'raw')
    if total > CHECK_MAX or raws > RAW_MAX:
        raise Deny('調べる git・gh が多すぎる（場所との組が ' + str(CHECK_MAX) + ' を超えた）', '命令を分けてください。')
    for h, args, envs, places, switched, exported, mode in st.items:
        for p in sorted(places, key=lambda x: (x is None, x or '')):
            if h == 'git':
                check_git(args, envs, p, switched, exported, mode)
            else:
                check_gh(args, p, mode)


def main():
    out = sys.stdout
    try:
        try:
            d = json.load(sys.stdin)
            if not isinstance(d, dict):
                raise ValueError
        except Exception:
            raise Deny('入力を解釈できない')
        ti = d.get('tool_input') or {}
        if not isinstance(ti, dict):
            raise Deny('入力を解釈できない')
        name = d.get('tool_name') or ''
        if name in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit'):
            check_file(ti)
        else:
            cmd = ti.get('command')
            cmd = '' if cmd is None else str(cmd)
            if cmd:
                check_bash(cmd)
    except Deny as e:
        lines = ['MirumeAI 開発ルールにより拒否しました: ' + e.why]
        if e.hint:
            lines.append(e.hint)
        lines.append(FOOTER)
        out.write(OUT_DENY + '\n' + '\n'.join(x.replace('\r', ' ') for x in lines) + '\n')
        return
    except BaseException as e:                     # 思わぬ失敗では止める（判断できないときは拒否する）
        out.write(OUT_DENY + '\nMirumeAI 開発ルールにより拒否しました: ガードの中の失敗（' + type(e).__name__ + '）\n'
                  + FOOTER + '\n')
        return
    out.write(OUT_ALLOW + '\n')


if __name__ == '__main__':
    main()
