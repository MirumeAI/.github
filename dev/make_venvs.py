#!/usr/bin/env python3
"""開発の機体で、 案件のフォルダの `.venvs/` に開発の venv を作る。

案件に依らない共通の道具（正本は MirumeAI/.github の同じ道。 MirumeAI/.github#237・MirumeAI/development-docs#549 の決定
A・D）。 **案件の Repository へ写さず、 正本の clone から `--repo <案件の Repository>` を付けて流す**（道具の版は正本の
`main` に合わせて動く。 MirumeAI/.github#406・MirumeAI/development-docs#966 の決定 4。 写しを消すまでは、 写しの根を
案件の Repository として読む）。 **機体へは配らない**（開発の機体だけの道具。
`deploy/`・`versions.yaml`・System Release から指さない。 据え付けた機体と顧客に見せる機体の venv は、 据え付けの道具
`deploy/bundle/install_venvs.py` が束から入れる）。

決まりの正本は MirumeAI/development-docs の `03_customer_development/customer_repository_structure.md`（「入れ方は 2 つ」と
案件のフォルダの表）と `recipes_and_machines.md`（「製品のパッケージの入れ方」）: 開発の機体では、 Core を開発の版の commit の
作業ツリーから editable で入れ、 製品のパッケージは依存を入れない形で入れる。 Core を名前で index から取らない。 入れた後に、
各 venv が lock のままかを確かめる。

案件に依る所は、 案件の Repository（`--repo` の clone か作業ツリー。 無ければ、 この道具を置いた木）の根の `pyproject.toml` から読む
（read_declaration。 決定 D）:
  [project].name                          製品のパッケージの配布物の名前。 `-` を `_` にした物が Python の名前（`python -I -m
                                          <Python の名前> doctor` で Core の版の範囲を照らす。 製品のパッケージに `__main__.py`
                                          が要る）。 版は `src/<Python の名前>/__init__.py` の `__version__`
  [project.optional-dependencies]         名前の全部が、 判定の venv で依存が満たされることを照らす extra（部品の依存。 この
                                          道具は入れない。 製品のパッケージは依存なしで入れ、 PDM の配布物から入った物で満たす）
  [project.entry-points."mirumeai_gdm_inspection.*"]（PARTS_GROUP）
                                          PDM の差し込みの群ごとの、 製品のパッケージが登録する名前と入口。 venv の記録の、
                                          PDM の群の頭で始まる群の登録が宣言と違えば（宣言に無い群の登録・宣言が無いときの
                                          登録も。 前の頭 "mirumeai_pdm.*" の群への登録も、 宣言に無い群の登録として見る）、
                                          製品のパッケージを入れ直す。 段 6 で外した前の頭の群を書いた宣言は止める
                                          （FORMER_PARTS_GROUP。 黙って読み飛ばさない）
  読み手は据え付けの道具と同じ、 標準の部品だけの小さな TOML の読み手（read_toml。 venv を作る Python 3.10 には tomllib が
  無く、 system の python3 でほかの部品を入れずに流すため。 試験が、 据え付けの道具の物と同じ形かを照らす）。 据え付けの
  道具は照らした一式の木の中の物だけを読むが、 この道具は開発の機体の道具なので、 流した木の物を読む（製品のパッケージも、
  その木から editable で入れる）。

版の選び方: 開発の版は `versions.dev.yaml`（任意）の commit、 無ければ `versions.yaml` の commit。 どちらも、 字のままの
書き方だけを受ける読み方で読む（strict_line。 据え付けの道具と同じ形。 versions.dev.yaml は MirumeAI/.github#283 から）。 versions.yaml は形の版 3 で、 Core の節の鍵は
`gdm_inspection_engine`（撮像側）・`gdm_inspection`（PDM）。 versions.dev.yaml の鍵も同じ（CORES の鍵。 記録の検査の
`--dev-pin` と同じ）。 PDM→GDM の名前替えの互換の期間に受けた形の版 2 と前の鍵 `image_acquisition_pdm`・`pdm` は、
development-docs#687 の段 6 で外した（MirumeAI/.github#281）。 形の版 3 でない・前の鍵を書いた versions.yaml と、 前の鍵を
書いた versions.dev.yaml は、 黙って読み飛ばさずに、 何も作る前に止める（versions_schema。 記録の検査と据え付けの道具と同じ扱い）。

作る物（案件のフォルダ = 案件の Repository の親。 案件の Repository の Git の dir〔作業ツリーなら元の clone の物〕がその中に
あるときだけ使う）:

  .venvs/src/GDM-inspection-engine-<12 桁>/   撮像側の作業ツリー（.venv → ../../web、 .venv-ai → ../../ai のリンクを置く）
  .venvs/src/GDM-inspection-<12 桁>/          PDM の作業ツリー（.venv → ../../ai のリンクを置く）
  .venvs/web   撮像側の配布物の Web の lock を index なしで → 撮像側・製品のパッケージを依存なしの editable で
  .venvs/ai    PDM の配布物から <PDM の配布物>[web] を index なしで → PDM・撮像側を依存なしの editable で → 撮像側の配布物の
               門番の lock を index なしで → 製品のパッケージを依存なしの editable で

管理者の試しの venv（--try）: **今は作らない**（`--check` だけを流す）。 案件のフォルダに Core のソースを置かない決まり
（2026-12-15 の利用者の決定。 MirumeAI/development-docs#1064）で、 試しの venv は、 プラットフォームのセッションが試す commit から
作った配布物を `wheelhouse/try/<Core>-<12 桁>/` から editable でなく入れる形に替わった。 下の形は Core の作業ツリーを
`.venvs/try/src/` に作るので、 配布物から入れる形に直すまで（MirumeAI/.github#468）、 `--try` は `--check` のほかは何も作る前に
止まる（TRIAL_STOP。 置き場と組の木の照らしの後、 Core の clone を読む前に止める。 マシンビジョンの組の `--try` は決定の
外なので今のまま）。 前の形: 上と同じ物を、 組と分けた置き場 `.venvs/try/`（`.venvs/try/src/`・`.venvs/try/web`・
`.venvs/try/ai`。 作業ツリーのリンクも同じ相対の形で置き場の中を指す）に作る。 組の `.venvs/web`・`.venvs/ai` には触れない。
試しは、 組の venv が製品のパッケージを読む木（組の印の `product`）と別の、 顧客 Repository の作業ツリー（Issue の作業ツリー）から
流す（製品のパッケージは流した木から editable で入り、 その木の `src/*.egg-info` を書く。 組の木から流すと何も作る前に止める）。
起こすときは顧客 Repository の起動の命令に `--venvs <案件のフォルダ>/.venvs/try`・`--config-root <案件のフォルダ>/config/try` と、
試しのポートと作業ルート（組と別の `<名前>_data_try/`）を持つ機体の設定（`config/try/` に置く）を渡す。 試しの
印には置き場（`place`）を足して組の印と見分け、 pip の出力は `.cache/make_venvs/try/` に書く（development-docs#779 の
利用者の選択。 作業ルートと設定の置き場所は 1-a。 #313）。

Core の名前（MirumeAI/development-docs#687 の名前の対応表）: 両 Core を GDM の名前に替える間（MirumeAI/.github#270・#274）に
受けた前の名前は、 段 6 で外した（MirumeAI/.github#281）。 今は次の名前だけを使う。
  案件のフォルダの clone       撮像側 GDM-inspection-engine・PDM GDM-inspection（前の名前の clone は読まない。 作業ツリーの
                               名前もこの名前で作る）
  import の名前                撮像側 mirumeai_gdm_inspection_engine・PDM mirumeai_gdm_inspection（作業ツリーから読まれるかを
                               照らす）
  配布物の名前                 撮像側 mirumeai-gdm-inspection-engine・PDM mirumeai-gdm-inspection。 PDM の配布物の wheelhouse に
                               この名前の wheel が無ければ、 何も作る前に止める（pdm_wheel）。 撮像側の配布物の lock は、 この
                               名前の行を撮像側自身と見る（前の名前の行は Core の配布物として止める。 CORE_DISTS）。 入れた
                               venv に前の名前の配布物が入っていれば、 確かめが落ちる（FORMER_DISTS）
  差し込みの群の頭             mirumeai_gdm_inspection.（前の頭 mirumeai_pdm. の群を宣言に書けば止める）
  撮像側の lock                gdm_inspection.lock.json（前の名前 pdm.lock.json は読まない。 中の PDM の節の名前は、 撮像側の
                               lock の形のまま pdm。 lock_commit）
  撮像側の lock を照らす道具   scripts/check_gdm_lock.py（前の名前 scripts/check_pdm_lock.py は使わない）
  道具の中の Core の名前       gdm_inspection_engine・gdm_inspection（versions.yaml の形の版 3 の鍵・versions.dev.yaml の鍵・
                               venv の印の鍵。 CORES の鍵）。 前の鍵 image_acquisition_pdm・pdm で書いた venv の印（形の版
                               SCHEMA の前の印）は読めないので、 作り直しが要ると言って止める（--rebuild で作り直す。 venv_state）
  配布物の置き場               撮像側 wheelhouse/gdm-inspection-engine/・PDM wheelhouse/gdm-inspection/。 前の名前の置き場
                               wheelhouse/ia/・wheelhouse/pdm/ も、 そこに置いた v0.10.0 までの束を読むために探す（置いた束は
                               書き換えない・消さない。 同じ Core の同じタグの束が両方に在れば止める。 find_release。 置き場の
                               名前は BUNDLE_DIRS の 1 か所に持つ。 MirumeAI/.github#274）

作業ツリーは `git worktree add --detach` で作る（案件のフォルダの clone の checkout は動かさない。 commit が clone に無ければ
止める。 この道具は取りに行かない）。

マシンビジョンの組（MirumeAI/.github#351 の利用者の決定 1-a）: versions.yaml が形の版 4 で `core_set: machine_vision` なら、
上の外観検査の組の代わりに、 venv を 1 つ（`.venvs/mv`。 --try では `.venvs/try/mv`）作る（main_mv）。 Core の鍵は
`gdm_machine_vision`・`gdm_machine_vision_engine`（versions.yaml の節と versions.dev.yaml の鍵。 versions.dev.yaml の形の版は
1 のまま、 受ける鍵を versions.yaml の組で決める）。 2 つの Core を案件のフォルダの clone（GDM-machine-vision・
GDM-machine-vision-engine）から直に editable で入れ（GDM-machine-vision は `[web,depth]`。 作業ツリーは作らない）、 clone の
HEAD が開発の版の commit と違えば止める（checkout は動かさない）。 torch は入れず、 無ければ機体の CUDA に合う物を人が先に
入れるよう言って止める（流し直すと続ける）。 入れた torch は、 その版を書いた縛りのファイル（`.venvs/mv/.mirume-torch-constraint.txt`）を
pip に渡して入れ替えさせない。 Core の commit が替わったときは venv を消さずに入れ直す。 配布物の束・lock・
製品のパッケージは扱わない（マシンビジョンの案件は配布物を作らず、 製品のパッケージは凍結）。 確かめは pip check・torch を
読めるか・2 つの Core が clone の src/ から読まれるか。 --only は使えない。

入れる前の照らし（どれか 1 つでも外れたら、 何も作らずに止める。 --check でも照らす）:
  - 撮像側の配布物（`wheelhouse/gdm-inspection-engine/<タグ>/` か、 v0.10.0 までの `wheelhouse/ia/<タグ>/`）と PDM の配布物
    （`wheelhouse/gdm-inspection/<タグ>/` か、 v0.10.0 までの `wheelhouse/pdm/<タグ>/`）は、 開発の版と同じ commit の物。
    開発中の固定（versions.dev.yaml）で Release していない commit を選んだときだけ、 祖先の commit のいちばん近い配布物の
    依存を使う（Core は作業ツリーから入れる）。 versions.yaml の版・Release のタグの commit は、 配布物が無ければ止める
  - 撮像側の配布物のファイルが `SHA256SUMS` と合う（行は `<sha256>  <道>`。 道は配布物の中の普通のファイル〔絶対の道・`..`・
    リンクを断る〕。 配布物の中のほかのファイルは、 どれも `SHA256SUMS` に載っている。 2 つの lock が載っている）。 版を
    versions.yaml から選んだとき・使う配布物の commit が versions.yaml の撮像側の commit と同じときは、 `SHA256SUMS` そのものの
    sha256 を versions.yaml の `sha256sums_sha256` と照らす（無い・違えば止める。 開発中の固定で別の commit の配布物を使う
    ときは照らす値が無いので、 照らさずに知らせる）。 venv を作る直前にもう一度照らし、 計画の時と違えば止める
  - 撮像側の配布物の lock は、 どの行も `名前==版 --hash=sha256:…` の形で、 撮像側自身の行がある（形の違う行・2 度出る名前・
    ほかの Core の名前・オプションの行は止める）。 判定の venv の門番の lock は、 PDM の配布物の wheel と同じ名前を違う版で
    固定しない（PDM の配布物の版を動かさない）
  - 使う PDM の配布物は、 撮像側の開発の版の lock（Git にある `gdm_inspection.lock.json`）が選ぶ物。 判定の venv を作る前に、
    撮像側の開発の版の lock を照らす道具（`scripts/check_gdm_lock.py`）の `--bundle` で配布物を照らす。 PDM の配布物の
    wheelhouse に PDM の配布物（`mirumeai-gdm-inspection`）の wheel がある

入れ方（pip は `python -I -m pip`。 venv を作る命令も `-I`。 流すどの命令にも、 `PIP_`・`_PIP_`・`PYTHON` で始まる名前を外し、
pip の設定のファイルを読まない環境〔`PIP_CONFIG_FILE=os.devnull`〕を渡す。 据え付けの道具の pip_env と同じ形）: Core を名前で
入れるのは、 判定の venv に PDM の配布物から入れる 1 回だけで、 配布物の wheelhouse の wheel だけから入れる（`--isolated`・
`--no-index`・`--only-binary=:all:`）。 撮像側の配布物の lock から入れるときも同じに、 `--require-hashes`・`--no-deps` を付け、
撮像側自身の行を外した lock を venv の中（`.mirume-ia-web.lock`・`.mirume-ia-guard.lock`）に書いて渡す。 editable の組み立ての
道具は、 各 pyproject.toml の build-system の要求を index から取る（組み立ての間だけ使い、 venv には残らない）。

入れた後の確かめ（合わなければ印を途中に戻して止める）: `pip check`・lock のまま（どちらの venv も撮像側の配布物の lock の版と、
開発の版の撮像側の依存〔Web の venv は [web]、 判定の venv は [guard]〕が満たされるか。 判定の venv は、 加えて PDM の配布物の
wheel の版〔PDM 自身は作業ツリーの editable なので除く〕と、 [web] を含む PDM の依存と、 製品の extra の依存。 開発の版が
配布物と同じ commit のときは、 撮像側の lock と PDM の版〔lock を照らす道具の `--installed`〕も）・Core と製品のパッケージが
作業ツリーとこの Repository から読まれるか・Core の前の名前の配布物が入っていないか・製品のパッケージの記録（版と
部品の登録）が clone の宣言と同じか・製品のパッケージの命令 `doctor`（判定の venv は `--judge-venv`。 Core の版が製品の
パッケージの組める範囲に入るか）が通るか。

使い方:

  python3 <.github の clone>/dev/make_venvs.py --repo <案件の Repository の clone> ...   正本から流す（下の形の前に
                                                                --repo を付ける。 #406）
  python3 dev/make_venvs.py --python <Python 3.10>             作る（もうあれば確かめるだけ。 製品のパッケージの記録の版か
                                                                部品の登録が clone と合わなければ、 製品のパッケージだけを、
                                                                流す venv のすべてで一緒に入れ直す）
  python3 dev/make_venvs.py --python <Python 3.10> --check     何も作らずに、 計画と、 今ある venv の確かめだけを出す
  python3 dev/make_venvs.py --python <Python 3.10> --rebuild   版の違う venv・途中で止まった venv（この道具の印のある物
                                                                だけ）を消して作り直す（マシンビジョンの組では、 今の計画と同じ
                                                                venv は消さないが、 別の版・途中の venv は人が入れた torch ごと
                                                                消す。 --rebuild を付けなければ、 別の版の venv は消さずに
                                                                入れ直す）
  python3 dev/make_venvs.py --python <Python 3.10> --try       管理者の試しの venv（.venvs/try/）。 今は --check を付けたときだけ
                                                                流せる（計画と確かめだけ）。 --check のほかは、 置き場と組の木を
                                                                照らした後に何も作らずに止まる（配布物から入れる形に直すまで。
                                                                #468。 マシンビジョンの組の --try は今のまま作る）
  --only web|ai                                                片方だけ（製品のパッケージを入れる・入れ直すときに、 もう片方の
                                                                記録が clone と合わなければ、 入れずに止まる）

印（`.mirume-dev-venv.json`）には、 製品のパッケージの名前と、 製品のパッケージを入れた木（この道具を流した木）の道を残す。
別の製品の venv は --rebuild でも消さない。 別の木から流すと「別の版で作った」になり、 --rebuild で入れ直す。 印は venv を作る
前に「途中」で置き、 確かめが通ったら「完了」にする（どの段で落ちても --rebuild で消して作り直せる）。

しないこと: `wheelhouse/` に書かない・clone の checkout を動かさない・印の無い venv（人や別の道具が作った物）を消さない・
ほかの案件のフォルダの venv に触れない（作る・入れ直す・消すのは、 この Repository の親の案件のフォルダの `.venvs/web`・
`.venvs/ai`〔マシンビジョンの組は `.venvs/mv`〕だけ。 --try では `.venvs/try/` の下の同じ名前だけ）・カメラの SDK を入れない。 root では流さない。 pip の出力は案件のフォルダの `.cache/make_venvs/` に書く
（捨ててよい物）。

開発サーバでは、 案件のフォルダの `.venvs/web`・`.venvs/ai` が常駐の組の venv になる。 --check を付けずに流すと、 記録が古い
製品のパッケージを入れ直し、 --rebuild では作り直すので、 その前に運用の決まり（development-docs の
`04_environment/inspection_system_operation.md`）のとおり人に聞く（--check は何も変えない）。 マシンビジョンの実機 PC では
`.venvs/mv` が組の venv で、 --try でも組と同じ案件のフォルダの 2 つの clone から入れる（clone の `src/*.egg-info` を書く）ので、
流す前に同じ文書の「マシンビジョンの実機 PC」のとおり人に聞く（人が作った組の venv には印が無いので、 道具は触れずに止まる）。

終了コード: 0 = 作った（か、 --check で合う）・1 = 止めた（理由を出す）か、 --check で合わない・作り直しが要る。
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
#: 道具の中の Core の名前（versions.yaml の形の版 3 の Core の節の鍵・versions.dev.yaml の鍵・venv の印の鍵）→ 案件のフォルダの
#: clone の名前（作業ツリーの名前の頭にも使う）。 撮像側・PDM の順。 段 6 で前の名前（鍵 image_acquisition_pdm・pdm、 clone
#: Image-Acquisition-PDM・PDM）から替えた（MirumeAI/.github#281。 development-docs#687）。 記録の検査
#: （scripts/ci/release_record_check.py）の VERSIONS_CORES の鍵と、 据え付けの道具の CORES の鍵と同じ（この道具の試験が並べて照らす）
CORES = {"gdm_inspection_engine": "GDM-inspection-engine", "gdm_inspection": "GDM-inspection"}
IA_KEY, PDM_KEY = "gdm_inspection_engine", "gdm_inspection"
#: versions.yaml の形の版（Core の節の鍵は CORES の鍵。 互換の期間に受けた形の版 2 は段 6 で外した）。 記録の検査と据え付けの
#: 道具と同じ
VERSIONS_SCHEMA = 3
#: versions.dev.yaml の形の版（字のままの `1` だけを受ける。 記録の検査の VERSIONS_DEV_SCHEMAS と同じ版。 MirumeAI/.github#300）
VERSIONS_DEV_SCHEMA = 1
#: 段 6 で替えた前の Core の鍵（versions.yaml の形の版 2・versions.dev.yaml の前の鍵）。 受けず、 書いてあれば止める（黙って
#: 読み飛ばすと、 versions.dev.yaml の固定が versions.yaml の版に落ちる。 versions_schema・_versions_dev_yaml）
FORMER_KEYS = ("image_acquisition_pdm", "pdm")
#: 案件のフォルダの `wheelhouse/` の下の、 各 Core の配布物の束の置き場の dir（道具の中の Core の名前 → 新しい名前・前の名前）。
#: 新しい名前は development-docs#687 の名前の対応表で決めた物（2026-11-30 の人の判断。 v0.11.0 の Release から使う。
#: MirumeAI/.github#274）。 置いた束は書き換えない・消さないので、 前の名前の置き場に置いた v0.10.0 までの束も読み続ける（段 6 でも
#: 残す。 MirumeAI/.github#281）。 同じ Core の同じタグの束が両方の置き場に在れば止める（find_release）。 据え付けの道具の同じ
#: 名前の表と同じ
BUNDLE_DIRS = {"gdm_inspection_engine": ("gdm-inspection-engine", "ia"), "gdm_inspection": ("gdm-inspection", "pdm")}
#: 撮像側と PDM の import の名前（作業ツリーから読まれるかを照らす。 読み込まずに場所だけを探す）
IA_PACKAGE = "mirumeai_gdm_inspection_engine"
PDM_PACKAGE = "mirumeai_gdm_inspection"
#: PDM と撮像側の配布物の名前（正規化した物）
PDM_DIST = "mirumeai-gdm-inspection"
IA_DIST = "mirumeai-gdm-inspection-engine"
#: 段 6 で外した、 両 Core の前の配布物の名前（正規化した物 → 文で言う Core）。 入れた venv に入っていれば合わない（前と新しい
#: 配布物が両方入った venv は、 同じ import の名前の物を 2 つの配布物が持ちうる。 前の名前だけなら、 開発の版の配布物でない）
FORMER_DISTS = {"mirumeai-image-acquisition": "撮像側", "mirumeai-pdm": "PDM"}
#: 撮像側の配布物の lock に書いてあれば止める Core の配布物の名前（正規化した物。 撮像側自身の行は外して使う）。 前の名前と、
#: `pdm`（mirumeai-pdm のさらに前の名前。 公開の index に同じ名前の別の物がある）も
CORE_DISTS = (PDM_DIST, IA_DIST, *FORMER_DISTS, "pdm")
#: 撮像側の commit にある、 PDM の組合せの lock のファイルの名前と、 その中の PDM の節の名前（撮像側の lock の形のまま `pdm`。
#: 撮像側の公開の面。 前の名前のファイル pdm.lock.json は段 6 で読まなくした。 lock_commit）
IA_LOCK_FILE = "gdm_inspection.lock.json"
IA_LOCK_KEY = "pdm"
#: 撮像側の、 PDM の配布物と入った版を lock と照らす道具（作業ツリーの根から）
IA_LOCK_TOOL = "scripts/check_gdm_lock.py"
#: venv に置く印（この道具が作った物の目印。 中身が今の計画と同じなら作り直さない）
MARK = ".mirume-dev-venv.json"
#: 印の形の版。 2 は段 6 で Core の鍵を替えた後の印（MirumeAI/.github#281）。 1 の印（前の鍵）は読めないので、 作り直しが要る
#: （venv_state の 'former'）
SCHEMA = 2
#: venv の Python（PDM の配布物の wheel は cp310）
PYTHON = (3, 10)
VENVS = ("web", "ai")
#: 管理者の試しの venv の置き場（案件のフォルダの .venvs/ の下。 組の .venvs/web・.venvs/ai と分ける。
#: development-docs#779 の利用者の選択。 #313）
TRY = "try"
#: マシンビジョンの組（versions.yaml の形の版 4 の `core_set: machine_vision`。 MirumeAI/.github#351 の利用者の決定 1-a）:
#: 道具の中の Core の名前 → 案件のフォルダの clone の名前。 versions.yaml の節の鍵・versions.dev.yaml の鍵も同じ
MV_CORE_SET = "machine_vision"
MV_SCHEMA = 4
MV_CORES = {"gdm_machine_vision": "GDM-machine-vision", "gdm_machine_vision_engine": "GDM-machine-vision-engine"}
#: import の名前（clone の src/ から読まれるかを照らす）と、 入れる extra
MV_PACKAGES = {"gdm_machine_vision": "mirumeai_gdm_machine_vision",
               "gdm_machine_vision_engine": "mirumeai_gdm_machine_vision_engine"}
MV_EXTRAS = {"gdm_machine_vision": "[web,depth]", "gdm_machine_vision_engine": ""}
#: マシンビジョンの組の venv（置き場の直下に 1 つ。 試しは .venvs/try/mv）と、 その印の形の版
MV_VENV = "mv"
MV_MARK_SCHEMA = 1


def where(venvs: Path) -> str:
    """置き場の名前（文に出す）: 組は .venvs、 試しは .venvs/try。"""
    return f".venvs/{TRY}" if venvs.name == TRY and venvs.parent.name == ".venvs" else ".venvs"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
#: Product Release のタグの形（`vX.Y.Z`）
RELEASE_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
#: 製品のパッケージが判定の venv で部品を登録する、 PDM の公開の面の「差し込みの群」の名前の頭（据え付けの道具と同じ）。
#: 群と名前は根の pyproject.toml の [project.entry-points."<頭><群の名前>"] から読む（read_declaration）。 互換の期間に読んだ
#: 前の頭（FORMER_PARTS_GROUP）は段 6 で外した（MirumeAI/.github#281）。 前の頭の群を宣言に書けば止める（GDM は段 6〔v0.11.0〕から
#: 前の頭の群を読まないので、 黙って読み飛ばすと部品が登録されない。 v0.10.0 は読んだ。 #284）
PARTS_GROUP = "mirumeai_gdm_inspection."
FORMER_PARTS_GROUP = "mirumeai_pdm."
#: 製品のパッケージの配布物の名前（根の pyproject.toml の [project].name）。 英字で始め、 英数字と _- だけ（`-` を `_` に
#: した物を Python の名前に使う。 据え付けの道具・雛形から案件を作る道具の決まりと同じ）
PRODUCT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
#: extra と差し込みの群に登録する名前（据え付けの道具と同じ）
DECL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class Stop(Exception):
    """止める理由（人に見せる文）。"""


def normalize(name: str) -> str:
    """配布物の名前の正規化（PEP 503）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 版の選び方

def _commit(value: str) -> "str | None":
    value = value.split("#", 1)[0].strip().strip("'\"")
    return value if HEX40.fullmatch(value) else None


PLAIN_KEY = re.compile(r"[a-z0-9_]+")
#: strict の読み方の値: 空・字のまま・同じ行で閉じた引用符のどれかで、 後ろに空白の後の注釈を受ける（注釈だけも受ける）
STRICT_VALUE = re.compile(r"""(?:(?:"[A-Za-z0-9_./+~-]*"|'[A-Za-z0-9_./+~-]*'|[A-Za-z0-9_./+~-]+)(?: +#.*)?|#.*)?""")


#: strict の読み方で断る字: 制御の字（タブ・改行・復帰のほか。 C1 の制御の字も）・YAML の読み手によって行の区切りになる字・BOM
STRICT_CHARS = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f\\u2028\\u2029\\ufeff]")


def strict_text(name: str, text: str) -> "list[str]":
    """strict の読み方の行。 断る字（STRICT_CHARS）があれば止める（Python の splitlines と YAML の読み手で行の区切りが
    分かれない・読み手が字を落とさないように）。"""
    bad = STRICT_CHARS.search(text)
    if bad:
        n = text.count("\n", 0, bad.start()) + 1
        raise Stop(f"{name} の {n} 行目: 使えない字（U+{ord(bad.group()):04X}。 制御の字・行の区切りの字・BOM）があります")
    return text.splitlines()


def strict_line(name: str, n: int, line: str, section: "str | None", heads: "tuple[str, ...]") -> None:
    """strict の読み方の 1 行（空の行と注釈の行は除く）が、 一番上の `鍵:`・2 つの空白で字下げした `鍵:` のどちらかで、 鍵は
    字のまま、 `:` の後は空か空白、 値は 1 行で閉じ（STRICT_VALUE）、 heads の節の見出しの行は値を持たないことを照らす。 ほかの
    書き方（引用符・`?`・タグ・アンカー・エスケープ・`:` の前の空白・ASCII でない空白・違う字下げ・流れの形・複数行の値）は、
    YAML では同じ鍵・別の深さ・文字列の中になりうるので止める（照らす値と YAML の読み手が読む値が食い違わないように）。
    文書の区切りの印（一番上の `---`・`...` の行）は、 印だと名指して止める（MirumeAI/.github#296）。
    据え付けの道具（deploy/bundle/install_venvs.py）の同じ名前の関数と同じ形（変えるときは両方を変える。 この道具の試験が、
    両方がある Repository で並べて照らす）。"""
    if line.rstrip(" ") in ("---", "...") or line.startswith(("--- ", "... ")):
        raise Stop(f"{name} の {n} 行目: 文書の区切りの印（`---`・`...`）は書けません（1 つのファイルに 1 つの文書だけ。"
                   " 印の行を消してください）")
    if not line.startswith(" "):
        body = line
    elif line.startswith("  ") and line[2:3] not in (" ", "\t") and section is not None:
        body = line[2:]
    else:
        raise Stop(f"{name} の {n} 行目: 字下げは 2 つの空白で書いてください（一番上の鍵の下の 1 段だけ）")
    key, sep, rest = body.partition(":")
    if not (sep and PLAIN_KEY.fullmatch(key)):
        raise Stop(f"{name} の {n} 行目: 鍵は字のまま（英小文字・数字・_ の後にすぐ `:`）で書いてください"
                   "（引用符・`?`・タグ・アンカー・エスケープ・`:` の前の空白を使わない）")
    value = rest.strip(" ")
    if (rest and not rest.startswith(" ")) or not STRICT_VALUE.fullmatch(value):
        raise Stop(f"{name} の {n} 行目: 値は `:` の後に空白を置き、 1 行で、 字のまま（英数字と _ . / + ~ -）か同じ行で閉じた"
                   "引用符で書いてください（流れの形・複数行・アンカー・タグを使わない）")
    if body is line and key in heads and value and not value.startswith("#"):
        raise Stop(f"{name} の {n} 行目: {key} の節の見出しの行には、 値を書かないでください（注釈だけ）")


def versions_schema(version: "str | None", written: "list[str]") -> None:
    """versions.yaml の形の版（一番上の `schema_version:` の後の字のまま。 無ければ None）と、 一番上に書いた鍵の並びを照らす。
    形の版 3（VERSIONS_SCHEMA）でない（引用符で書いた版も。 YAML では文字になり、 記録の検査が断る）・前の Core の鍵
    （FORMER_KEYS）を書いたときは、 どの節を読むか決められないので止める（黙って読み飛ばさない。 記録の検査と同じ扱い。
    MirumeAI/.github#281）。 据え付けの道具の同じ名前の関数と同じ形（変えるときは両方を変える。 この道具の試験が並べて照らす）。"""
    value = (version or "").split("#", 1)[0].strip(" ")
    if value != str(VERSIONS_SCHEMA):
        raise Stop(f"versions.yaml の schema_version が {VERSIONS_SCHEMA} ではありません（Core の節の鍵を決められません。 形の版 2"
                   f"〔前の鍵 {'・'.join(FORMER_KEYS)}〕は段 6 で外しました）")
    former = [k for k in FORMER_KEYS if k in written]
    if former:
        raise Stop(f"versions.yaml に、 前の Core の鍵（{'・'.join(former)}）があります（段 6 で外しました。 形の版 "
                   f"{VERSIONS_SCHEMA} の Core の節の鍵 {'・'.join(CORES)} だけで書く）")


def _versions_yaml_sections(path: Path) -> "dict[str, dict[str, str]]":
    """versions.yaml（形の版 3）の各 Core の節の鍵と値（道具の中の Core の名前 → `鍵: 値` の値の側。 値は注釈を外す前の字の
    まま）。 すべての行を strict_line で照らし、 Core の節が 2 つある・Core の節の中で同じ鍵が 2 度ある・schema_version が 2 つ
    あるときは止める（版を選ぶ所と照らす所が、 別の行を拾いうるため）。 形の版と前の鍵を versions_schema で照らす。"""
    sections, version, written, _ = _yaml_sections(path, CORES)
    versions_schema(version, written)
    return sections


def _yaml_sections(path: Path, cores) -> "tuple[dict[str, dict[str, str]], str | None, list[str], dict[str, str]]":
    """versions.yaml の Core の節（cores の鍵の節だけ）の鍵と値・schema_version の値（字のまま）・一番上に書いた鍵の並び・
    一番上の鍵の値（字のまま）。 照らし方は _versions_yaml_sections の説明のとおり（形の版は呼び手が照らす。 #351 で、
    マシンビジョンの組の節を読むために分けた）。"""
    sections: "dict[str, dict[str, str]]" = {}
    written: "list[str]" = []
    top: "dict[str, str]" = {}
    section = version = None
    for n, line in enumerate(strict_text("versions.yaml", path.read_text(encoding="utf-8")), 1):
        if not line.strip(" ") or line.lstrip(" ").startswith("#"):
            continue
        if "\t" in line[:len(line) - len(line.lstrip(" ")) + 1]:
            raise Stop(f"versions.yaml の {n} 行目: 字下げにタブがあります")
        strict_line("versions.yaml", n, line, section, tuple(cores))
        key, _, value = line.strip(" ").partition(":")
        if not line.startswith(" "):
            section = key
            written.append(key)
            if key == "core_set" and key in top:
                raise Stop("versions.yaml に core_set が 2 つあります")
            top.setdefault(key, value)
            if section == "schema_version":
                if version is not None:
                    raise Stop("versions.yaml に schema_version が 2 つあります")
                version = value
            if section in cores:
                if section in sections:
                    raise Stop(f"versions.yaml に {section} の節が 2 つあります")
                sections[section] = {}
            continue
        if section not in cores:
            continue
        if key in sections[section]:
            raise Stop(f"versions.yaml の {section} の節に {key} が 2 つあります")
        sections[section][key] = value
    return sections, version, written, top


def _versions_yaml(path: Path) -> "dict[str, str]":
    """versions.yaml（形の版 3）の各 Core の節の commit（道具の中の Core の名前 → commit）。 null・無い物は入れない。"""
    return {section: _commit(keys["commit"]) for section, keys in _versions_yaml_sections(path).items()
            if "commit" in keys and _commit(keys["commit"])}


def _versions_dev_yaml(path: Path, cores=CORES) -> "dict[str, str]":
    """versions.dev.yaml（schema 1。 一番上の鍵に、 Core ごとの 40 桁の commit だけ。 任意）の commit。 すべての行を versions.yaml
    と同じ strict の読み方（strict_text・strict_line）で照らし、 字下げした行・字のままでない鍵（引用符・`?` など。 YAML では
    同じ鍵になりうる）・知らない鍵（schema_version と Core の鍵のほか。 書き違えた Core の鍵も）・Core の値が 40 桁の commit で
    ない・同じ鍵が重なるときは、 黙って読み飛ばして versions.yaml の版に落とさずに止める（記録の検査の `--dev-pin` も、 知らない
    鍵と Core の値でない形を断る。 MirumeAI/.github#283）。 Core の鍵は CORES の鍵（versions.yaml の形の版 3 と同じ）で、 段 6 で
    替えた前の鍵（FORMER_KEYS）を書いたときも止める（MirumeAI/.github#281）。 形の版（schema_version）は字のままの `1`
    （VERSIONS_DEV_SCHEMA）だけを受け、 無い・ほかの字（真偽・小数・引用符・別の版）なら止める（MirumeAI/.github#300）。"""
    pins = {}
    seen = set()
    for n, line in enumerate(strict_text("versions.dev.yaml", path.read_text(encoding="utf-8")), 1):
        # 読み飛ばすのは空の行と ASCII の空白だけの行（versions.yaml の読み方と同じ。 タブ・ASCII でない空白だけの行は、
        # YAML の読み手が断る・字として読むので、 下で止める。 MirumeAI/.github#296）
        if not line.strip(" ") or line.lstrip(" ").startswith("#"):
            continue
        if line[0].isspace():
            raise Stop(f"versions.dev.yaml の {n} 行目: 字下げした行は書けません（タブ・ASCII でない空白で始まる行も。 一番上の"
                       "鍵と値だけ。 黙って読み飛ばさない）")
        strict_line("versions.dev.yaml", n, line, None, ())
        key, _, value = line.partition(":")
        if key in FORMER_KEYS:
            raise Stop(f"versions.dev.yaml の {key} は前の鍵なので読みません（段 6 で替えました。 Core の鍵は "
                       f"{'・'.join(cores)}。 黙って versions.yaml の版に落とさない）")
        if key != "schema_version" and key not in cores:
            raise Stop(f"versions.dev.yaml の {n} 行目: 知らない鍵 {key} です（書けるのは schema_version と Core の鍵 "
                       f"{'・'.join(cores)}〔versions.yaml の Core の組の鍵。 #351〕。 黙って versions.yaml の版に落とさない）")
        if key in seen:
            raise Stop(f"versions.dev.yaml に {key} が 2 つあります")
        seen.add(key)
        if key == "schema_version":
            if value.split("#", 1)[0].strip(" ") != str(VERSIONS_DEV_SCHEMA):
                raise Stop(f"versions.dev.yaml の schema_version が {VERSIONS_DEV_SCHEMA} ではありません（字のままの "
                           f"{VERSIONS_DEV_SCHEMA} だけを受けます。 黙って versions.yaml の版に落とさない）")
            continue
        if not _commit(value):
            raise Stop(f"versions.dev.yaml の {key} が 40 桁の commit ではありません")
        pins[key] = _commit(value)
    if "schema_version" not in seen:
        raise Stop(f"versions.dev.yaml に schema_version がありません（形の版 {VERSIONS_DEV_SCHEMA} を書きます）")
    return pins


def versions_yaml_value(path: Path, section: str, key: str) -> "str | None":
    """versions.yaml の Core の節の値（section は道具の中の Core の名前。 注釈と引用符を外す。 無ければ None。 同じ鍵が 2 度
    あれば止める）。"""
    value = _versions_yaml_sections(path).get(section, {}).get(key)
    if value is None:
        return None
    value = value.split("#", 1)[0].strip().strip("'\"")
    return value or None


def read_pins(repo: Path) -> "tuple[dict[str, str], dict[str, str]]":
    """各 Core の開発の版の commit と、 それを読んだファイルの名前。 versions.dev.yaml にあればそれ、 無ければ versions.yaml。"""
    dev = _versions_dev_yaml(repo / "versions.dev.yaml") if (repo / "versions.dev.yaml").is_file() else {}
    rel = _versions_yaml(repo / "versions.yaml") if (repo / "versions.yaml").is_file() else {}
    pins, source = {}, {}
    for key in CORES:
        if key in dev:
            pins[key], source[key] = dev[key], "versions.dev.yaml"
        elif key in rel:
            pins[key], source[key] = rel[key], "versions.yaml"
        else:
            raise Stop(f"{key} の commit が versions.dev.yaml にも versions.yaml（{key} の節）にもありません"
                       "（Core の版を選んでから流す）")
    return pins, source


# ---------------------------------------------------------------- Core の配布物

#: Core の clone に要る物が無いときに添える文（取り直しを勧めない。 案件のフォルダの Core の clone は移る間は変えない。 #468）
NOFETCH = ("案件のフォルダの Core の clone は、 移る間は変えず fetch もしない決まり〔MirumeAI/development-docs#1064〕。"
           " 要るときは人に聞く。 この道具は取りに行かない")


def lock_commit(ia_clone: Path, ia_commit: str) -> str:
    """撮像側の開発の版の commit の lock（Git にある値。 IA_LOCK_FILE）が選ぶ PDM の commit。 使う配布物の `release.json` の
    commit を、 これと照らす（配布物の中の記録だけでは、 撮像側と組む版かが分からない）。 前の名前の lock（pdm.lock.json）は
    読まない（段 6。 MirumeAI/.github#281）。"""
    text = git(ia_clone, "show", f"{ia_commit}:{IA_LOCK_FILE}", check=False)
    if not text:
        raise Stop(f"撮像側の開発の版（{ia_commit[:12]}）に {IA_LOCK_FILE} が無く、 PDM の commit を読めません（"
                   f"{NOFETCH}。 前の名前の lock しか無い版は、 段 6 の後のこの道具では使えません）")
    try:
        commit = json.loads(text)[IA_LOCK_KEY]["commit"]
    except (ValueError, KeyError, TypeError):
        commit = None
    if not isinstance(commit, str) or not HEX40.fullmatch(commit):
        raise Stop(f"撮像側の開発の版（{ia_commit[:12]}）の {IA_LOCK_FILE} から PDM の commit を読めません")
    return commit


def pdm_wheel(wheelhouse: Path) -> None:
    """PDM の配布物の wheelhouse に、 PDM の配布物（PDM_DIST）の wheel があること。 無ければ止める（前の名前の配布物
    mirumeai-pdm の wheel しか無い束は、 段 6 の後のこの道具では入れない。 MirumeAI/.github#281）。"""
    if PDM_DIST not in wheel_versions(wheelhouse):
        raise Stop(f"PDM の配布物の wheelhouse に {PDM_DIST} の wheel がありません（前の名前の配布物の束は入れません）: {wheelhouse}")


def former_dists(have: "dict[str, str]") -> "list[str]":
    """venv に入った配布物（have。 名前は正規化した物）のうち、 Core の前の名前の配布物（FORMER_DISTS）の文。"""
    return [f"{what}{' ' if what.isascii() else ''}の前の名前の配布物 {name} が入っています（段 6 で外した名前です。 前と新しい"
            "配布物が混ざった venv は、 同じ import の名前の物を 2 つの配布物が持ちうるので、 --rebuild で作り直す）"
            for name, what in FORMER_DISTS.items() if name in have]


def bundle_places(wheelhouse: Path, core: str) -> "list[Path]":
    """Core（道具の中の名前）の配布物の束の置き場（`wheelhouse` の下。 BUNDLE_DIRS の順で、 新しい名前を先に）。 据え付けの
    道具の同じ名前の関数と同じ形。"""
    return [wheelhouse / name for name in BUNDLE_DIRS[core]]


def tagged_bundles(places: "list[Path]", tag: str) -> "list[Path]":
    """置き場（bundle_places）のうち、 そのタグの束の dir が在る物（リンクも在ると数える）。 2 つあれば、 同じ Core の同じタグの
    束が前の名前と新しい名前の両方の置き場に在る（どちらを使うか決められない）。 据え付けの道具の同じ名前の関数と同じ形。"""
    return [place / tag for place in places if (place / tag).exists() or (place / tag).is_symlink()]


def find_release(places: "list[Path]", commit: str, clone: "Path | None" = None,
                 what: str = "PDM") -> "tuple[Path, dict, int]":
    """開発の版の Core（`what`。 PDM か撮像側）の commit に使う Product Release の配布物（置き場〔bundle_places。 前の名前と
    新しい名前の両方〕の `<タグ>/release.json` のある dir）と、 その記録と、 配布物の commit から開発の版までの commit の数
    （同じ commit なら 0）。

    同じ commit の配布物があればそれ（2 つあれば止める）。 無ければ、 `clone`（開発中の固定でその Core を選んだときだけ渡す）で、
    開発の版の祖先の commit の配布物のうち、 いちばん近い物（間の commit がいちばん少ない物）を使う。 clone に開発の版の
    commit が無い・開発の版が Release のタグの commit なのに配布物が無い・祖先の配布物が無い・同じ近さの物が 2 つある・祖先かを
    確かめられないときは止める。 使う配布物と同じタグの dir がほかの置き場にも在れば（中身を読めなくても・commit が違っても）、
    どちらを使うか決められないので止める（MirumeAI/.github#274）。"""
    w = f"{what} " if what.isascii() else what          # 「PDM の」・「撮像側の」
    where = "・".join(str(place) for place in places)
    found = []
    for place in places:
        for rj in sorted(place.glob("*/release.json")):
            try:
                data = json.loads(rj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and isinstance(data.get("commit"), str) and HEX40.fullmatch(data["commit"]):
                found.append((rj.parent, data))

    def single(rel: Path) -> None:
        """使う配布物と同じタグの dir が、 ほかの置き場にも在れば止める。"""
        twins = tagged_bundles(places, rel.name)
        if len(twins) > 1:
            raise Stop(f"{w}の配布物 {rel.name} が、 置き場の前の名前と新しい名前の両方に在ります: {'・'.join(map(str, twins))}"
                       "（どちらを使うか決められません。 人が確かめて 1 つにしてから流す）")

    exact = [(rel, data) for rel, data in found if data["commit"] == commit]
    for rel, _data in exact:
        single(rel)
    if len(exact) > 1:
        raise Stop(f"{w}の開発の版（{commit[:12]}）の配布物が {len(exact)} つあります: {', '.join(str(p) for p, _ in exact)}")
    if exact:
        rel, data, ahead = exact[0][0], exact[0][1], 0
    else:
        if clone is None:
            raise Stop(f"{w}の版（{commit[:12]}。 versions.yaml）の Product Release の配布物が {where} にありません"
                       "（配布物の無い版は入れない。 祖先の配布物へ回るのは開発中の固定だけ。 Release の配布物を置いてから流す）")
        if not git(clone, "cat-file", "-t", f"{commit}^{{commit}}", check=False):
            raise Stop(f"{w}の clone（{clone}）に、 開発の版の commit {commit[:12]} がありません（"
                       f"{NOFETCH}）")
        tags = [t for t in git(clone, "tag", "--points-at", commit, check=False).split() if RELEASE_TAG.fullmatch(t)]
        if tags:
            raise Stop(f"{w}の開発の版（{commit[:12]}）は Release（{', '.join(tags)}）の commit ですが、 その配布物が "
                       f"{where} にありません（Release した版は、 配布物を置いて〔写すときは sha256 で確かめて〕使う）")
        near = []
        for rel, data in found:
            r = subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", data["commit"], commit],
                               capture_output=True, text=True)
            if r.returncode == 1:
                continue                    # 祖先でない
            if r.returncode != 0:
                raise Stop(f"配布物 {rel.name} の commit が開発の版の祖先かを確かめられません: {r.stderr.strip()}")
            near.append((int(git(clone, "rev-list", "--count", f"{data['commit']}..{commit}")), rel, data))
        if not near:
            raise Stop(f"{w}の開発の版（{commit[:12]}）と、 その祖先の commit の Product Release の配布物が {where} に"
                       "ありません（配布物の無い版は入れない。 Release の配布物を置いてから流す）")
        near.sort(key=lambda x: x[0])
        if len(near) > 1 and near[0][0] == near[1][0]:
            raise Stop(f"{w}の開発の版（{commit[:12]}）にいちばん近い配布物が 2 つあります: {near[0][1]}・{near[1][1]}")
        ahead, rel, data = near[0]
    single(rel)
    if not isinstance(data.get("version"), str) or not data["version"]:
        raise Stop(f"配布物の記録に版がありません: {rel / 'release.json'}")
    return rel, data, ahead


def wheel_versions(wheelhouse: Path) -> "dict[str, str]":
    """wheelhouse の wheel の配布物の名前（正規化）→ 版。"""
    out = {}
    for whl in sorted(wheelhouse.glob("*.whl")):
        parts = whl.name[:-4].split("-")
        if len(parts) >= 5:
            out[normalize(parts[0])] = parts[1]
    return out


# ---------------------------------------------------------------- 撮像側の配布物

#: 撮像側の配布物の依存の lock（venv ごと。 配布物の根にある）
IA_LOCKS = {"web": "requirements-web.lock", "ai": "requirements-guard.lock"}
#: venv の中に写す lock（撮像側自身の行を外した物。 入れる命令に渡す）
VENV_LOCKS = {"web": ".mirume-ia-web.lock", "ai": ".mirume-ia-guard.lock"}
#: lock の 1 行（`名前==版 --hash=sha256:<64 桁>`。 hash は 1 つ以上。 名前は英数字で始まる物〔`-` で始まると pip が option と
#: して読む〕、 版は PEP 440 の字だけ〔`===`・`,`・`${…}`（pip が環境変数に置き換える）を通さない〕）
LOCK_LINE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9A-Za-z][0-9A-Za-z.+!_-]*)((?:\s+--hash=sha256:[0-9a-f]{64})+)")
#: SHA256SUMS の 1 行（`<64 桁>  <道>`）
SUMS_LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")
#: 配布物の中で、 SHA256SUMS に載らない物（SHA256SUMS そのものと、 その sha256 を持つ release.json）
SUMS_SELF = ("SHA256SUMS", "release.json")


def check_sums(release: Path) -> str:
    """撮像側の配布物を、 入れる前に `SHA256SUMS` と照らし、 `SHA256SUMS` そのものの sha256 を返す（照らした中身と返す sha256
    を同じ物にするため、 1 度だけ読む）。 どの行も `<sha256>  <道>` の形で、 道は配布物の中の普通のファイル（絶対の道・`..`・
    `.`・空の段・リンク・重なりを断る）で sha256 が同じ。 配布物の中のほかのファイル（`SHA256SUMS` と `release.json` を除く）は
    どれも載っている（載っていない余分なファイルとリンクを断る）。 2 つの lock が載っている。"""
    sums = release / "SHA256SUMS"
    try:
        if sums.is_symlink():
            raise OSError("リンク")
        data = sums.read_bytes()
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise Stop(f"撮像側の配布物の SHA256SUMS がありません（か読めません）: {sums}") from None
    for path in sorted(release.rglob("*")):
        if path.is_symlink():
            raise Stop(f"撮像側の配布物にリンクがあります: {path.relative_to(release).as_posix()}（{release}）")
    root = release.resolve()
    listed = set()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        m = SUMS_LINE.fullmatch(line)
        rel = m.group(2) if m else ""
        steps = rel.split("/")
        if (not m or rel.startswith("/") or ".." in steps or "." in steps or "" in steps or rel in SUMS_SELF
                or rel in listed):
            raise Stop(f"撮像側の配布物の SHA256SUMS の {n} 行目の形が違います: {sums}")
        path = release / rel
        if path.is_symlink() or not path.is_file() or not _inside(str(path), root):
            raise Stop(f"撮像側の配布物の SHA256SUMS に書いたファイルがありません（かリンクです）: {rel}（{release}）")
        if sha256_file(path) != m.group(1):
            raise Stop(f"撮像側の配布物のファイルの sha256 が SHA256SUMS と違います: {rel}（{release}）")
        listed.add(rel)
    for path in sorted(release.rglob("*")):
        rel = path.relative_to(release).as_posix()
        if path.is_file() and rel not in SUMS_SELF and rel not in listed:
            raise Stop(f"撮像側の配布物に、 SHA256SUMS に載っていないファイルがあります: {rel}（{release}）")
    for lock in IA_LOCKS.values():
        if lock not in listed:
            raise Stop(f"撮像側の配布物の SHA256SUMS に {lock} が載っていません（{release}）")
    return hashlib.sha256(data).hexdigest()


def ia_sums_pin(repo: Path, data: dict, always: bool) -> "str | None":
    """撮像側の配布物の `SHA256SUMS` そのものと照らす値（versions.yaml の撮像側の節の `sha256sums_sha256`）。 版を versions.yaml
    から選んだとき（`always`）と、 使う配布物の commit が versions.yaml の撮像側の commit と同じときに要る（無い・64 桁の sha256
    でなければ止める）。 開発中の固定で別の commit の配布物を使うときは、 照らす値が無いので None（照らさずに知らせる）。"""
    path = repo / "versions.yaml"
    shipped = _versions_yaml(path).get(IA_KEY) if path.is_file() else None
    if not always and shipped != data.get("commit"):
        return None
    want = versions_yaml_value(path, IA_KEY, "sha256sums_sha256") if path.is_file() else None
    if not want or not HEX64.fullmatch(want):
        raise Stop(f"versions.yaml の撮像側の節（{IA_KEY}）に、 64 桁の sha256sums_sha256 がありません（撮像側の配布物の"
                   " SHA256SUMS と"
                   "照らす値。 Core の記録 releases/vX.Y.Z.json から写す）")
    return want


def bundle_lock(release: Path, name: str, pdm_wheels: "dict[str, str] | None" = None) -> "list[tuple[str, str, str]]":
    """撮像側の配布物の venv の lock（`IA_LOCKS[name]`）を照らし、 撮像側自身の行を外した（配布物の名前・版・行）の並びを返す。
    どの行も `名前==版 --hash=sha256:…` の形で、 撮像側自身の行（IA_DIST）が 1 つだけあること（無い・形の違う行・2 度出る名前・
    ほかの Core の名前〔前の名前の撮像側自身も〕・オプションの行は止める）。 判定の venv の門番の lock は、
    PDM の配布物の wheel と同じ名前を違う版で固定していれば止める（依存なしで入れるので、 PDM の配布物の版を入れ替えてしまう。
    `pdm_wheels` は PDM の配布物の wheel の名前 → 版）。"""
    path = release / IA_LOCKS[name]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"撮像側の配布物の {path.name} を読めません（{type(e).__name__}）") from None
    out, seen, bad, own = [], set(), [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = LOCK_LINE.fullmatch(line)
        if not m:
            bad.append(f"{n} 行目の形が違う（`名前==版 --hash=sha256:…` でない）")
            continue
        dist, ver = normalize(m.group(1)), m.group(2)
        if dist in seen:
            bad.append(f"{dist} が 2 度ある")
            continue
        seen.add(dist)
        if dist == IA_DIST:
            own.append(dist)
            continue
        if dist in CORE_DISTS:
            bad.append(f"{n} 行目は Core の配布物 {dist}")
            continue
        if pdm_wheels is not None and dist in pdm_wheels and pdm_wheels[dist] != ver:
            bad.append(f"{dist}=={ver} が PDM の配布物の {pdm_wheels[dist]} と違う（PDM の配布物の版を入れ替えます）")
            continue
        out.append((dist, ver, line))
    if not own:
        bad.append(f"撮像側自身（{IA_DIST}）の行が無い")
    if bad:
        raise Stop(f"撮像側の配布物の {path.name} を使えません: {'・'.join(bad)}")
    return out


# ---------------------------------------------------------------- 小さな TOML の読み方（標準の部品だけ）
#
# 根の pyproject.toml を読む。 venv を作る Python 3.10 には tomllib が無く、 この道具は system の python3 でほかの部品を
# 入れずに流すので、 標準の部品だけで書く。 据え付けの道具（deploy/bundle/install_venvs.py）の読み手を字のまま写した物
# （TomlError・_TOML_*・SCALAR・_Toml・read_toml。 変えるときは両方を変える。 この道具の試験が、 両方がある Repository で
# 同じ形かを照らす）。 決まりは tomllib（TOML 1.0）と同じ形にし、 読めない書き方（複数行の文字列など）は止める。

class TomlError(ValueError):
    """読めない・形が違う TOML（人に見せる文。 何行目かを添える）。"""


_TOML_BARE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
#: 文字列と注釈で断る字（タブのほかの制御の字。 tomllib と同じ）
_TOML_CTRL = frozenset(chr(i) for i in range(32) if i != 9) | {chr(127)}
_TOML_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}
_TOML_TIME = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?"
#: 日付と時刻・時刻・数・真偽（tomllib と同じ順で照らす。 後ろの区切りは呼ぶ側が照らす）
_TOML_SCALAR = re.compile(
    "true|false"
    r"|[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    rf"(?:[Tt ]{_TOML_TIME}(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?"
    rf"|{_TOML_TIME}"
    r"|0(?:x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|b[01](?:_?[01])*|o[0-7](?:_?[0-7])*)"
    r"|[+-]?(?:0|[1-9](?:_?[0-9])*)(?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?"
    r"|[+-]?(?:inf|nan)")
#: 値を読まない字のままの物（日付・時刻・数・真偽）の印
SCALAR = object()


class _Toml:
    """read_toml の中身。 表は dict、 並びは list、 文字列は str、 ほかの字のままの物は SCALAR。"""

    def __init__(self, text: str):
        if text.startswith("﻿"):
            raise TomlError("1 行目: BOM があります")
        self.s, self.i = text.replace("\r\n", "\n"), 0
        self.data: dict = {}
        self.explicit: "set[tuple]" = set()      # 見出しか、 点でつないだ鍵で書いた表（もう見出しで書けない）
        self.frozen: "set[tuple]" = set()        # 行の中の表と並び（中にも、 後から足せない）
        self.pending: "list[tuple]" = []         # 今の節で点でつないだ鍵が書いた表（次の見出しで explicit にする）

    def fail(self, msg: str) -> TomlError:
        return TomlError(f"{self.s.count(chr(10), 0, self.i) + 1} 行目: {msg}")

    def peek(self, n: int = 1) -> str:
        return self.s[self.i:self.i + n]

    def skip_ws(self) -> None:
        while self.peek() in ("\t", " ") and self.peek():
            self.i += 1

    def skip_comment(self) -> None:
        if self.peek() == "#":
            end = self.s.find("\n", self.i)
            end = len(self.s) if end < 0 else end
            for j in range(self.i, end):
                if self.s[j] in _TOML_CTRL:
                    self.i = j
                    raise self.fail("注釈に使えない字があります")
            self.i = end

    def is_frozen(self, key: tuple) -> bool:
        return any(key[:n] in self.frozen for n in range(1, len(key) + 1))

    def nest(self, key: tuple, lists: bool = True, root: "dict | None" = None) -> dict:
        """key の表（無ければ作る）。 lists なら、 表の並びは最後の表をたどる。 表でない物にあたれば止める。"""
        cont = self.data if root is None else root
        for k in key:
            if k not in cont:
                cont[k] = {}
            cont = cont[k]
            if lists and isinstance(cont, list) and cont:
                cont = cont[-1]
            if not isinstance(cont, dict):
                raise self.fail(f"{'.'.join(key)} は表ではありません")
        return cont

    def parse(self) -> dict:
        header: tuple = ()
        while True:
            self.skip_ws()
            c = self.peek()
            if c == "":
                return self.data
            if c == "\n":
                self.i += 1
                continue
            if c == "[":
                self.explicit.update(self.pending)
                self.pending.clear()
                header = self.array_table() if self.peek(2) == "[[" else self.table()
                self.skip_ws()
            elif c in _TOML_BARE or c in "\"'":
                self.key_value(header)
                self.skip_ws()
            elif c != "#":
                raise self.fail("鍵・表の見出し・注釈のどれでもない行です")
            self.skip_comment()
            if self.peek() not in ("", "\n"):
                raise self.fail("1 つの行に 2 つ以上を書いています")

    def table(self) -> tuple:
        self.i += 1
        self.skip_ws()
        key = self.key()
        if self.peek() != "]":
            raise self.fail("表の見出しが ] で閉じていません")
        self.i += 1
        if key in self.explicit or self.is_frozen(key):
            raise self.fail(f"表 {'.'.join(key)} を 2 度書いています")
        self.explicit.add(key)
        self.nest(key)
        return key

    def array_table(self) -> tuple:
        self.i += 2
        self.skip_ws()
        key = self.key()
        if self.peek(2) != "]]":
            raise self.fail("表の並びの見出しが ]] で閉じていません")
        self.i += 2
        if self.is_frozen(key):
            raise self.fail(f"{'.'.join(key)} には後から足せません")
        # 新しい表の中は、 前の表で書いた表と行の中の物を書けるようにする（tomllib と同じ）
        self.explicit = {k for k in self.explicit if k[:len(key)] != key}
        self.frozen = {k for k in self.frozen if k[:len(key)] != key}
        self.explicit.add(key)
        cont = self.nest(key[:-1])
        if key[-1] in cont:
            if not isinstance(cont[key[-1]], list):
                raise self.fail(f"{'.'.join(key)} は表の並びではありません")
            cont[key[-1]].append({})
        else:
            cont[key[-1]] = [{}]
        return key

    def key_value(self, header: tuple) -> None:
        key, value = self.pair()
        for n in range(1, len(key)):
            if header + key[:n] in self.explicit:
                raise self.fail(f"表 {'.'.join(header + key[:n])} を点でつないだ鍵で書き直しています")
            self.pending.append(header + key[:n])
        if self.is_frozen(header + key[:-1]):
            raise self.fail(f"{'.'.join(header + key[:-1])} には後から足せません")
        nest = self.nest(header + key[:-1])
        if key[-1] in nest:
            raise self.fail(f"{'.'.join(header + key)} を 2 度書いています")
        if isinstance(value, (dict, list)):
            self.frozen.add(header + key)
        nest[key[-1]] = value

    def pair(self) -> "tuple[tuple, object]":
        key = self.key()
        if self.peek() != "=":
            raise self.fail("鍵の後に = がありません")
        self.i += 1
        self.skip_ws()
        return key, self.value()

    def key(self) -> tuple:
        parts = [self.key_part()]
        self.skip_ws()
        while self.peek() == ".":
            self.i += 1
            self.skip_ws()
            parts.append(self.key_part())
            self.skip_ws()
        return tuple(parts)

    def key_part(self) -> str:
        c = self.peek()
        if c and c in _TOML_BARE:
            start = self.i
            while self.peek() and self.peek() in _TOML_BARE:
                self.i += 1
            return self.s[start:self.i]
        if c in ("\"", "'") and c:
            return self.string()
        raise self.fail("鍵の書き方が違います")

    def string(self) -> str:
        quote = self.peek()
        if self.peek(3) == quote * 3:
            raise self.fail("複数行の文字列は読めません（1 行の文字列で書く）")
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if c == "":
                raise self.fail("文字列が閉じていません")
            if c == quote:
                self.i += 1
                return "".join(out)
            if c in _TOML_CTRL:
                raise self.fail("文字列に使えない字があります")
            if c == "\\" and quote == "\"":
                e = self.s[self.i + 1:self.i + 2]
                if e in ("u", "U"):
                    width = 4 if e == "u" else 8
                    digits = self.s[self.i + 2:self.i + 2 + width]
                    if len(digits) != width or any(d not in "0123456789abcdefABCDEF" for d in digits):
                        raise self.fail("文字列の \\u・\\U の後が 16 進ではありません")
                    code = int(digits, 16)
                    if not (code <= 0xD7FF or 0xE000 <= code <= 0x10FFFF):
                        raise self.fail("文字列の \\u・\\U が字ではありません")
                    out.append(chr(code))
                    self.i += 2 + width
                    continue
                if e not in _TOML_ESCAPES:
                    raise self.fail("文字列に読めない \\ があります")
                out.append(_TOML_ESCAPES[e])
                self.i += 2
                continue
            out.append(c)
            self.i += 1

    def value(self) -> object:
        c = self.peek()
        if c in ("\"", "'") and c:
            return self.string()
        if c == "[":
            return self.array()
        if c == "{":
            return self.inline_table()
        m = _TOML_SCALAR.match(self.s, self.i)
        if not m or not m.group():
            raise self.fail("値の書き方が違います")
        self.i = m.end()
        return SCALAR

    def skip_array_space(self) -> None:
        while True:
            start = self.i
            while self.peek() and self.peek() in " \t\n":
                self.i += 1
            self.skip_comment()
            if self.i == start:
                return

    def array(self) -> list:
        self.i += 1
        out: list = []
        self.skip_array_space()
        if self.peek() == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value())
            self.skip_array_space()
            c = self.peek()
            if c == "]":
                self.i += 1
                return out
            if c != ",":
                raise self.fail("並びが閉じていません（, か ] が要る）")
            self.i += 1
            self.skip_array_space()
            if self.peek() == "]":
                self.i += 1
                return out

    def inline_table(self) -> dict:
        self.i += 1
        out: dict = {}
        frozen: "set[tuple]" = set()
        self.skip_ws()
        if self.peek() == "}":
            self.i += 1
            return out
        while True:
            key, value = self.pair()
            if any(key[:n] in frozen for n in range(1, len(key) + 1)):
                raise self.fail(f"行の中の表の {'.'.join(key)} には後から足せません")
            nest = self.nest(key[:-1], lists=False, root=out)
            if key[-1] in nest:
                raise self.fail(f"行の中の表に {'.'.join(key)} が 2 度あります")
            nest[key[-1]] = value
            self.skip_ws()
            c = self.peek()
            if c == "}":
                self.i += 1
                return out
            if c != ",":
                raise self.fail("行の中の表が閉じていません（, か } が要る。 行をまたがない）")
            if isinstance(value, (dict, list)):
                frozen.add(key)
            self.i += 1
            self.skip_ws()


def read_toml(text: str) -> dict:
    """TOML の文を読む（tomllib と同じ決まりの、 この読み手が読める書き方だけ。 読めなければ TomlError）。"""
    try:
        return _Toml(text).parse()
    except RecursionError:
        raise TomlError("入れ子が深すぎます") from None


# ---------------------------------------------------------------- 製品のパッケージ（案件に依る所）

def read_declaration(repo: Path) -> dict:
    """根の pyproject.toml の、 案件に依る所（製品の名前・Python の名前・extra・部品の登録）。 形が違えば止める。 読み手と
    形の決まりは据え付けの道具の read_declaration と同じ（この道具は [tool.mirumeai] を読まない）。 部品の登録は、 群ごとに
    名前と入口の組の並びで返す（入口を変えたときも、 venv の登録が古いと分かるように）。 群は PARTS_GROUP の頭で始まる物。
    段 6 で外した前の頭（FORMER_PARTS_GROUP）の群を書いた宣言は止める（GDM は段 6〔v0.11.0〕から前の頭の群を読まないので、 黙って
    読み飛ばさない。 #284）。"""
    path = repo / "pyproject.toml"
    if path.is_symlink() or not path.is_file():
        raise Stop("根に pyproject.toml がありません（製品のパッケージの宣言を読む）")
    try:
        data = read_toml(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise Stop("pyproject.toml を UTF-8 で読めません") from None
    except OSError as e:
        raise Stop(f"pyproject.toml を読めません（{type(e).__name__}）") from None
    except TomlError as e:
        raise Stop(f"pyproject.toml を読めません（{e}）") from None
    project = data.get("project")
    if not isinstance(project, dict):
        raise Stop("pyproject.toml に [project] がありません")
    name = project.get("name")
    if not isinstance(name, str) or not PRODUCT_NAME.fullmatch(name):
        raise Stop("pyproject.toml の [project].name に、使えない字があります（英字で始まり、英数字と _- だけ）")
    extras = project.get("optional-dependencies", {})
    if not isinstance(extras, dict) or any(
            not DECL_NAME.fullmatch(k) or not isinstance(v, list) or not all(isinstance(x, str) for x in v)
            for k, v in extras.items()):
        raise Stop("pyproject.toml の [project.optional-dependencies] の形が違います（名前ごとに、要求の文字列の並び）")
    groups = project.get("entry-points", {})
    if not isinstance(groups, dict):
        raise Stop("pyproject.toml の [project.entry-points] の形が違います")
    parts: "dict[str, list[list[str]]]" = {}
    for group, table in groups.items():
        if group.startswith(FORMER_PARTS_GROUP):
            raise Stop(f"pyproject.toml の [project.entry-points.\"{group}\"] は前の頭の群です（段 6 で外しました。 GDM は段 6"
                       f"〔v0.11.0〕から前の頭の群を読まないので、 {PARTS_GROUP}{group[len(FORMER_PARTS_GROUP):]} で書く）")
        if not group.startswith(PARTS_GROUP):
            continue
        if not DECL_NAME.fullmatch(group[len(PARTS_GROUP):]) or not isinstance(table, dict) or not table or any(
                not DECL_NAME.fullmatch(k) or not isinstance(v, str) for k, v in table.items()):
            raise Stop(f"pyproject.toml の [project.entry-points.\"{group}\"] の形が違います（名前ごとに、入口の文字列）")
        parts[group] = sorted([k, v] for k, v in table.items())
    return {"name": name, "package": name.replace("-", "_"), "extras": sorted(extras), "parts": parts}


def product_version(repo: Path, package: str) -> str:
    """clone の製品のパッケージの版（`src/<パッケージ>/__init__.py` の `__version__`。 行で読む。 製品の束を作る道具と同じ
    読み方）。"""
    path = repo / "src" / package / "__init__.py"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"src/{package}/__init__.py を読めません（{type(e).__name__}）") from None
    version = re.search(r'(?m)^__version__ = "([^"]+)"$', text)
    if version is None:
        raise Stop(f"src/{package}/__init__.py に __version__ がありません")
    return version.group(1)


#: venv の中で、 名指しした配布物の記録（dist-info・egg-info）ごとに、 版と、 名指しした頭（2 つ目からの引数のどれか）で
#: 始まる群ごとの登録（群 → [名前, 入口] の並び）を JSON で出す。 editable で入れると、 venv の記録と、 clone の `src/` の
#: `.egg-info`（2 つの venv で分け合う）の 2 つが見える（PDM は同じ版の 2 つを 1 つと数え、 登録が食い違えば止める）。 1 行目は
#: 試験の偽物が見分ける印
RECORDS_MARK = "# make_venvs: records"
_RECORDS = RECORDS_MARK + """
import importlib.metadata as m, json, re, sys
want = re.sub(r"[-_.]+", "-", sys.argv[1]).lower()
heads = tuple(sys.argv[2:])
found = []
for d in m.distributions():
    if re.sub(r"[-_.]+", "-", d.metadata["Name"] or "").lower() == want:
        groups = {}
        for e in d.entry_points:
            if e.group.startswith(heads):
                groups.setdefault(e.group, []).append([e.name, e.value])
        found.append([d.version, {g: sorted(v) for g, v in groups.items()}])
print(json.dumps(found))
"""


def _records_shape(found) -> bool:
    return isinstance(found, list) and bool(found) and all(
        isinstance(r, list) and len(r) == 2 and isinstance(r[0], str) and isinstance(r[1], dict)
        and all(isinstance(g, str) and isinstance(v, list)
                and all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x) for x in v)
                for g, v in r[1].items())
        for r in found)


def product_problem(py: Path, repo: Path, run) -> "tuple[str, bool] | None":
    """venv の製品のパッケージの記録（版と部品の登録）が、 clone の宣言と合わないとき、 その文と、 入れ直せば直るか。 合えば
    None。 PDM は部品を配布物の登録から読むので、 登録を足した・変えた・外した後に入れ直さないと、 古い登録のまま動く。 照らす
    群は PARTS_GROUP と、 段 6 で外した前の頭（FORMER_PARTS_GROUP）で始まる群のすべて（宣言に無い群の登録も古いと見る。
    宣言は前の頭の群を持たないので、 前の頭の群への登録は、 いつも古い登録。 GDM の v0.10.0 は前の頭の群も読むので、 照らしを
    狭めない。 #281 の Reviewer A・B）。 PDM が残す部品の記録には配布物の
    版が入るので、 版を上げた後に入れ直さないと、 古い版の記録を残す。 editable の記録は 2 つの venv と clone の
    `src/*.egg-info` で分け合うので、 版の食い違いは、 2 つの venv で一緒に入れ直せば直る。"""
    try:
        decl = read_declaration(repo)
        version = product_version(repo, decl["package"])
    except Stop as e:
        return f"製品のパッケージの宣言（根の pyproject.toml と版）を読めません: {e}", False
    try:
        found = json.loads(run([str(py), "-I", "-c", _RECORDS, decl["name"], PARTS_GROUP, FORMER_PARTS_GROUP], capture=True)
                           or "null")
    except ValueError:
        found = None
    if not _records_shape(found):
        return "製品のパッケージの配布物の記録が venv にありません（か読めません）", False
    versions = sorted({v for v, _ in found})
    if versions != [version]:
        if len(found) > 2:
            return f"製品のパッケージの配布物の記録が {len(found)} つあり、 版が食い違います（PDM は止まります）", False
        return (f"製品のパッケージの配布物の記録の版（{'・'.join(versions)}）が、 clone の版（{version}）と違います（版を"
                "上げた後は、 製品のパッケージを 2 つの venv で一緒に入れ直す。 --check でなければ、 この道具が入れ直します）"), True
    want = decl["parts"]
    stale = sorted({g for _v, parts in found for g in set(parts) | set(want) if parts.get(g, []) != want.get(g, [])})
    if stale:
        return (f"製品のパッケージの部品の登録（群 {'・'.join(stale)}）が、 根の pyproject.toml と合いません（登録を足した・"
                "変えた・外したら、 製品のパッケージを入れ直す。 --check でなければ、 この道具が入れ直します）"), True
    return None


def venv_python(venvs: Path, name: str) -> Path:
    """この道具の印のある venv の python。 無い・流せない（リンクの先が消えた など）ときは、 traceback でなく理由を言って
    止める（venv は消さない）。"""
    py = venvs / name / "bin" / "python"
    if not os.access(py, os.X_OK):
        raise Stop(f"{where(venvs)}/{name} にこの道具の印があるのに python がありません（確かめられません。 印のある {where(venvs)}/{name} を"
                   "人が確かめて消してから、 作り直します）")
    return py


def _records(venvs: Path, name: str, repo: Path, run) -> "tuple[str, bool] | None":
    """venv の製品のパッケージの記録の照らし（product_problem）。 venv の python を流せないときは、 traceback でなく理由を
    言って止める。"""
    try:
        return product_problem(venvs / name / "bin" / "python", repo, run)
    except OSError as e:
        raise Stop(f"{where(venvs)}/{name} の python を流せません（{type(e).__name__}。 記録を照らせません。 印のある {where(venvs)}/{name} を"
                   "人が確かめて消してから、 作り直します）") from None


# ---------------------------------------------------------------- git と作業ツリー

def git(cwd: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Stop(f"git {' '.join(args)} が落ちました（{cwd}）: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def worktree_state(clone: Path, dest: Path, commit: str) -> str:
    """作業ツリーの今: 'ok'（その commit で、 追跡しているファイルに変更が無い）・'none'（まだ無い）。 合わなければ止める。"""
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or not (dest / ".git").exists():
            raise Stop(f"作業ツリーの場所に別の物があります: {dest}")
        if git(dest, "rev-parse", "HEAD") != commit:
            raise Stop(f"作業ツリーの commit が開発の版と違います: {dest}（作り直すときは、 人が venv のリンク"
                       f"（{dest}/.venv など。 リンクだけを rm で消す）を外し、 `git -C {clone} worktree remove {dest}` "
                       "で外してから流す）")
        if git(dest, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"):
            raise Stop(f"作業ツリーに commit していない変更があります: {dest}")
        return "ok"
    if not (clone / ".git").exists():
        raise Stop(f"Core の clone がありません: {clone}")
    if not git(clone, "cat-file", "-t", f"{commit}^{{commit}}", check=False):
        raise Stop(f"clone（{clone}）に commit {commit[:12]} がありません（{NOFETCH}）")
    return "none"


def check_case(case: Path, repo: Path) -> None:
    """案件のフォルダ（この Repository の親）が、 本当にこの Repository の案件のフォルダか。 この Repository の Git の dir
    （`git rev-parse --git-common-dir`。 作業ツリーなら元の clone の物）が、 その中に無ければ止める（別の場所へ写した木や、
    ほかの案件のフォルダの clone の作業ツリーから流して、 違う所に .venvs/ を作らない）。"""
    common = git(repo, "rev-parse", "--git-common-dir", check=False)
    if not common:
        raise Stop(f"{repo} は Git の Repository ではありません（案件のフォルダの中の clone か作業ツリーから流す）")
    path = Path(common) if Path(common).is_absolute() else repo / common
    if not _inside(str(path), case):
        raise Stop(f"この Repository の Git の dir（{path.resolve()}）が、 案件のフォルダ（{case}）の中にありません"
                   "（案件のフォルダの中の clone か、 その作業ツリーから流す）")


# ---------------------------------------------------------------- venv の印とリンク

def venv_state(venv: Path, want: dict) -> str:
    """venv の今: 'none'・'same'（印が今の計画と同じ）・'other'（この道具が別の計画で作った）・'partial'（途中で止まった）・
    'former'（Core の鍵を段 6 で替える前の印〔形の版が SCHEMA でない〕。 この道具は前の鍵を読めないので、 作り直しが要る。
    MirumeAI/.github#281）。 印の無い物（人や別の道具が作った物）は止める（消さない）。 印の製品のパッケージの名前
    （`product_name`）が今の物と違う venv（同じ案件のフォルダに置いた別の製品の物）も止める（--rebuild でも消さない）。 名前の
    無い前の形の印は、 ほかが今の計画と同じときだけ受け（流せば finish が名前を書き足す）、 違えば、 どの製品の物かを確かめ
    られないので止める。"""
    if not (venv.exists() or venv.is_symlink()):
        return "none"
    mark = venv / MARK
    if venv.is_symlink() or not mark.is_file():
        raise Stop(f"{venv} は、 この道具が作った venv ではありません（印 {MARK} が無い）。 消すかは人が決めます")
    try:
        have = json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "partial"                    # 印を書く途中で落ちた（中身を読めない）
    if not isinstance(have, dict):
        return "partial"
    name = have.get("product_name")
    if name is not None and name != want.get("product_name"):
        raise Stop(f"{venv} は、 別の製品のパッケージ（{name}）の venv です。 --rebuild でも消しません（消すかは人が決めます）")
    rest = {k: v for k, v in have.items() if k != "complete"}
    if name is None and "product_name" in want:
        if rest != {k: v for k, v in want.items() if k != "product_name"}:
            raise Stop(f"{venv} の印に製品のパッケージの名前がありません（前の形の印）。 どの製品の venv かを確かめられないので、"
                       " --rebuild でも消しません（この製品の物なら、 人が消してから流す）")
        rest = {**rest, "product_name": want["product_name"]}
    if have.get("complete") is not True:
        return "partial"
    if have.get("schema") != want.get("schema"):
        return "former"
    return "same" if rest == want else "other"


def write_mark(venv: Path, want: dict, complete: bool) -> None:
    (venv / MARK).write_text(json.dumps({**want, "complete": complete}, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")


def remove_venv(venv: Path, venvs: Path) -> None:
    """この道具の印のある venv だけを消す（置き場〔組の `.venvs/`・試しの `.venvs/try/`〕の直下の web・ai・mv に限る）。"""
    if venv.parent != venvs or venv.name not in (*VENVS, MV_VENV) or venv.is_symlink() or not (venv / MARK).is_file():
        raise Stop(f"消せません（この道具が作った {where(venvs)}/ の venv ではない）: {venv}")
    shutil.rmtree(venv)


def ensure_link(path: Path, target: str, dry: bool) -> str:
    """作業ツリーの venv のリンク（相対）。 別の物があれば止める（消さない）。"""
    if path.is_symlink():
        if os.readlink(path) == target:
            return "ok"
        raise Stop(f"{path} は別の所（{os.readlink(path)}）を指しています")
    if path.exists():
        raise Stop(f"{path} がリンクでなくあります（消すかは人が決めます）")
    if not dry:
        path.symlink_to(target)
    return "made"


def _inside(path: str, top: Path) -> bool:
    if not path:
        return False
    try:
        Path(path).resolve().relative_to(top.resolve())
        return True
    except (ValueError, OSError):
        return False


# ---------------------------------------------------------------- 入れる

def pip_env() -> "dict[str, str]":
    """道具が流す命令（pip・venv と、 入れた venv の照らし）に渡す環境（PIP_・_PIP_・PYTHON で始まる名前を外し、 pip の設定の
    ファイルを読まない。 pip の環境変数・設定のファイル・内部の名前〔_PIP_〕から、 入れる先・取る先・入れ方・信じる CA を
    変えさせず、 PYTHONPATH の上の物を「入っている」と見なさせない。 通信の名前〔REQUESTS_CA_BUNDLE・SSL_CERT_FILE・proxy
    など〕は、 網によって要るので外さない。 据え付けの道具の pip_env と同じ形）。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PIP_", "_PIP_", "PYTHON"))}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INPUT="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    return env


class Runner:
    """命令を流し、 出力を記録のファイルに書く（`log` が None なら書かない。 --check）。 どの命令にも、 絞った環境（pip_env）
    を渡す（命令の形で pip を見分けると、 見分けの漏れで絞らない環境の pip が流れうるため）。"""

    def __init__(self, log: "Path | None"):
        self.log = log

    def __call__(self, cmd: "list", cwd: "Path | None" = None, capture: bool = False) -> str:
        cmd = [str(c) for c in cmd]
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(f"\n$ {' '.join(cmd)}\n")
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, env=pip_env())
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(r.stdout + r.stderr)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
            where = f"。 全体は {self.log}" if self.log is not None else ""
            raise Stop(f"落ちました: {' '.join(cmd[:6])} …（{' / '.join(tail)}{where}）")
        return r.stdout if capture else ""


def _pip(py: Path, *general: str) -> "list[str]":
    """venv の pip で入れる命令の頭（`python -I -m pip`。 `general` は pip の全体の option）。"""
    return [str(py), "-I", "-m", "pip", *general, "--disable-pip-version-check", "install", "--no-input"]


def _bundle_install(py: Path, release: Path, lock: Path) -> "list[str]":
    """撮像側の配布物の wheelhouse から、 venv の中に写した lock のとおりに入れる命令（pip の環境変数と利用者の設定を読まず
    〔--isolated〕・index を使わず〔--no-index〕・源から組まず〔--only-binary〕・lock の hash で照らし〔--require-hashes〕・
    依存をたどらない〔--no-deps〕。 設定のファイルは、 環境の `PIP_CONFIG_FILE=os.devnull` で読まない）。"""
    return _pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(release / "wheelhouse"),
                                     "--require-hashes", "--no-deps", "-r", str(lock)]


def write_lock(venv: Path, name: str, lines: "list[tuple[str, str, str]]") -> Path:
    """撮像側自身の行を外した lock を venv の中に書く（入れる命令に渡す）。"""
    path = venv / VENV_LOCKS[name]
    path.write_text("".join(line + "\n" for _, _, line in lines), encoding="utf-8")
    return path


def build_web(venv: Path, ia: Path, repo: Path, ia_release: Path, lock: Path, run) -> None:
    """作った venv（空）に入れる。 撮像側の依存は撮像側の配布物の lock（撮像側自身の行を外した物）から index なしで、
    撮像側と製品のパッケージは依存なしの editable で。"""
    py = venv / "bin" / "python"
    run(_bundle_install(py, ia_release, lock))
    run(_pip(py) + ["--no-deps", "-e", str(ia)])
    run(_pip(py) + ["--no-deps", "-e", str(repo)])


def build_ai(venv: Path, ia: Path, pdm: Path, repo: Path, release: Path, version: str, ia_release: Path, lock: Path,
             run) -> None:
    """作った venv（空）に入れる。 配布物は、 venv を作る前に照らしてある（plan と create）。 順: PDM の配布物 → PDM・撮像側を
    依存なしの editable で → 門番の依存（撮像側の配布物の門番の lock。 PDM の配布物と食い違う物は計画の時に止めてある）→
    製品のパッケージを依存なしの editable で。 PDM の配布物の wheel が在ることは、 計画の時に照らしてある（pdm_wheel）。"""
    py = venv / "bin" / "python"
    # Core を名前で入れるのはここだけ: 配布物の wheelhouse の wheel だけから入れる（--isolated・--no-index・--only-binary）
    run(_pip(py, "--isolated") + ["--no-index", "--only-binary=:all:", "--find-links", str(release / "wheelhouse"),
                                  f"{PDM_DIST}[web]=={version}"])
    run(_pip(py) + ["--no-deps", "-e", str(pdm)])
    run(_pip(py) + ["--no-deps", "-e", str(ia)])
    run(_bundle_install(py, ia_release, lock))
    run(_pip(py) + ["--no-deps", "-e", str(repo)])


# ---------------------------------------------------------------- 確かめる

def installed(py: Path, run) -> "dict[str, str]":
    code = ("import importlib.metadata as m, json; "
            "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions() if d.metadata['Name']}))")
    return {normalize(k): v for k, v in json.loads(run([str(py), "-I", "-c", code], capture=True) or "{}").items()}


#: venv の中で、 配布物の依存（`extra` の組を含む）が入っている版で満たされるかを照らす（`pip check` は extra の組の依存を
#: 照らさないため）。 合わない依存の文の並びを JSON で出す
_UNMET = """import importlib.metadata as m, json, sys
try:
    from packaging.requirements import Requirement
except ImportError:
    from pip._vendor.packaging.requirements import Requirement
dist, extra = sys.argv[1], sys.argv[2]
bad = []
for text in m.requires(dist) or []:
    req = Requirement(text)
    if req.marker is not None and not req.marker.evaluate({"extra": extra}):
        continue
    try:
        have = m.version(req.name)
    except m.PackageNotFoundError:
        bad.append(req.name + " が無い")
        continue
    if not req.specifier.contains(have, prereleases=True):
        bad.append(req.name + " " + have + " が " + str(req.specifier) + " に合わない")
print(json.dumps(bad, ensure_ascii=False))
"""


def unmet(py: Path, dist: str, extra: str, run) -> "list[str]":
    """配布物 `dist` の依存（`extra` の組を含む）のうち、 venv に入っている版で満たされない物。"""
    return [str(x) for x in json.loads(run([str(py), "-I", "-c", _UNMET, dist, extra], capture=True) or "[]")]


def origin(py: Path, module: str, run) -> str:
    """venv の中で、 モジュールの居場所（読み込まずに探す。 無ければ空）。"""
    code = ("import importlib.util as u, sys; s = u.find_spec(sys.argv[1]); "
            "print(s.origin if s and s.origin else '')")
    return run([str(py), "-I", "-c", code, module], capture=True).strip()


def doctor_command(name: str, venv: Path, package: str) -> "list[str]":
    """製品のパッケージの命令 `doctor` を、 その venv の python で流す形（`python -I -m <Python の名前> doctor`。 判定の venv は
    `--judge-venv`。 据え付けの道具と同じ形）。"""
    return [str(venv / "bin" / "python"), "-I", "-m", package, "doctor"] + (["--judge-venv"] if name == "ai" else [])


def core_ranges(name: str, venv: Path, package: str, run) -> "list[str]":
    """venv の Core の版が、 製品のパッケージが組める範囲に入るか。 範囲の表は製品のパッケージだけが持つ（写さない）ので、
    その venv の命令 `doctor` で照らす。"""
    try:
        run(doctor_command(name, venv, package))
    except Stop as e:
        return [f"Core の版が、 製品のパッケージが組める範囲に入りません（python -m {package} doctor）: {e}"]
    return []


def verify(name: str, venv: Path, ia: Path, pdm: Path, repo: Path, release: "Path | None", run,
           exact: bool = True, lock: "dict[str, str] | None" = None) -> "list[str]":
    """入れた後の確かめ。 合わない所の文の一覧（空 = 合う）。 判定の venv の依存は配布物の版のままかを照らす（PDM 自身は
    作業ツリーの editable なので照らさない）。 `exact`（開発の版の PDM が配布物と同じ commit）のときだけ、 PDM の版を
    撮像側の lock と照らす（違う commit のときは開発中の固定で、 版は lock と違ってよい）。 `lock` は撮像側の配布物の lock
    （撮像側自身の行を外した物）の配布物の名前 → 版。 Core の前の名前の配布物（FORMER_DISTS）が入っていれば合わない。"""
    decl = read_declaration(repo)
    py = venv / "bin" / "python"
    bad = []
    try:
        run([str(py), "-I", "-m", "pip", "--disable-pip-version-check", "check"])
    except Stop as e:
        bad.append(f"依存が足りないか合いません（pip check）: {e}")
    have = installed(py, run)
    bad += former_dists(have)
    kind = "web" if name == "web" else "guard"
    for dist, ver in (lock or {}).items():
        if have.get(dist) != ver:
            bad.append(f"撮像側の配布物の {IA_LOCKS[name]} の {dist}=={ver} が、 入っている版（{have.get(dist, '無い')}）と違います")
    for why in unmet(py, IA_DIST, kind, run):
        bad.append(f"開発の版の撮像側の依存（[{kind}]）が、 配布物の lock から入れた物で満たされません: {why}")
    if name != "web":
        assert release is not None
        for dist, ver in wheel_versions(release / "wheelhouse").items():
            if dist != PDM_DIST and dist in have and have[dist] != ver:
                bad.append(f"配布物の {dist} {ver} が、 入っている版（{have[dist]}）と違います（lock のままでない）")
        for why in unmet(py, PDM_DIST, "web", run):
            bad.append(f"開発の版の PDM の依存（[web] を含む）が、 配布物から入れた物で満たされません: {why}")
        for extra in decl["extras"]:
            for why in unmet(py, decl["name"], extra, run):
                bad.append(f"製品のパッケージの extra（[{extra}]）の依存が、 配布物から入れた物で満たされません: {why}")
        if exact:
            try:
                run([str(py), "-I", "-B", str(ia / IA_LOCK_TOOL), "--installed"], cwd=ia)
            except Stop as e:
                bad.append(f"PDM の版が撮像側の lock と合いません: {e}")
        pdm_origin = origin(py, PDM_PACKAGE, run)
        if not _inside(pdm_origin, pdm / "src"):
            bad.append(f"PDM のパッケージが作業ツリーの src から読まれません（{PDM_PACKAGE}）: {pdm_origin or '（無い）'}")
    ia_origin = origin(py, IA_PACKAGE, run)
    if not _inside(ia_origin, ia):
        bad.append(f"撮像側が作業ツリーから読まれません（{IA_PACKAGE}）: {ia_origin or '（無い）'}")
    product = origin(py, decl["package"], run)
    if not _inside(product, repo / "src"):
        bad.append(f"製品のパッケージがこの Repository から読まれません: {product or '（無い）'}")
    problem = product_problem(py, repo, run)
    if problem is not None:
        bad.append(problem[0])
    bad += core_ranges(name, venv, decl["package"], run)
    return bad


def checked(name: str, venv: Path, ia: Path, pdm: Path, repo: Path, release: "Path | None", run,
            exact: bool = True, lock: "dict[str, str] | None" = None) -> "list[str]":
    """印のある venv で verify を流す。 venv の python が無い・流せない（OSError）ときは、 traceback でなく理由を言って
    止める（--check も同じ）。"""
    venv_python(venv.parent, name)
    try:
        return verify(name, venv, ia, pdm, repo, release, run, exact=exact, lock=lock)
    except OSError as e:
        raise Stop(f"{where(venv.parent)}/{name} の確かめを流せません（{type(e).__name__}: {e}。 印のある {where(venv.parent)}/{name} を人が確かめて"
                   "消してから、 作り直します）") from None


# ---------------------------------------------------------------- 計画と流れ

def python_version(python: str) -> "tuple[int, int, int]":
    try:
        r = subprocess.run([python, "-I", "-c", "import sys; print(*sys.version_info[:3])"], capture_output=True, text=True)
    except OSError:
        raise Stop(f"Python を流せません: {python}") from None
    if r.returncode != 0:
        raise Stop(f"Python を流せません: {python}")
    try:
        return tuple(int(x) for x in r.stdout.split())  # type: ignore[return-value]
    except ValueError:
        raise Stop(f"Python の版を読めません: {python}") from None


def group_tree(case: Path, repo: Path) -> None:
    """試し（--try）を、 組の venv が製品のパッケージを editable で読む木から流さない。 製品のパッケージの記録は venv と木の
    `src/*.egg-info` で分け合うので、 組の木で試しを入れる・入れ直すと、 組の venv に版の違う記録が見えうる（組が読む木の
    `src/` を変える操作は先に人に聞く決まり。 development-docs の CLAUDE.md の「作業を再開するとき」）。 組の印（`.venvs/web`・
    `.venvs/ai`）の `product` がこの木なら、 何も作る前に止める。 印を読めないときも、 照らせないので止める。"""
    here = repo.resolve()
    for name in VENVS:
        mark = case / ".venvs" / name / MARK
        if not mark.is_file():
            continue
        try:
            have = json.loads(mark.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            have = None
        if not isinstance(have, dict):
            raise Stop(f".venvs/{name} の印を読めません（組が読む木かを照らせないので、 試しを作りません）")
        product = have.get("product")
        if isinstance(product, str) and Path(product).resolve() == here:
            raise Stop(f"この木（{repo}）は組の .venvs/{name} が製品のパッケージを読む木です。 試しは、 組と別の顧客 Repository の"
                       "作業ツリー（例: 案件のフォルダの直下の Issue の作業ツリー）から流してください（組が読む src/*.egg-info を"
                       "書き換えないため）")


def place_checks(case: Path, repo: Path, trial: bool) -> Path:
    """置き場の照らし（Core の clone を読まない）。 組は .venvs/、 試し（--try）は .venvs/try/。 作業ツリー（src/）とリンク
    （../../web など）も置き場の中で閉じる。 試しは、 組が製品のパッケージを読む木から流さない（group_tree）。 置き場を返す。"""
    venvs = case / ".venvs" / TRY if trial else case / ".venvs"
    for path in dict.fromkeys((case / ".venvs", venvs, venvs / "src", venvs / "web", venvs / "ai")):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先を変えない）")
    if venvs.exists() and not _inside(str(venvs), case):
        raise Stop(f"{venvs} が案件のフォルダの外にあります")
    if trial:
        group_tree(case, repo)
    return venvs


def plan(case: Path, repo: Path, pyver: "tuple[int, int, int]", only: "tuple[str, ...]", trial: bool = False) -> dict:
    """作る物の計画（何も作らない）。 入れる前の照らしは、 ここで全部済ませる（--check でも流す）。"""
    if tuple(pyver[:2]) != PYTHON:
        raise Stop(f"Python {PYTHON[0]}.{PYTHON[1]} で流してください（今は {'.'.join(map(str, pyver))}。 PDM の配布物は cp310）")
    decl = read_declaration(repo)
    product_version(repo, decl["package"])
    check_case(case, repo)
    pins, source = read_pins(repo)
    venvs = place_checks(case, repo, trial)
    # 各 Core の clone（CORES の名前。 前の名前の clone は読まない）。 作業ツリーの名前は、 その clone の名前で作る
    clones = {key: case / name for key, name in CORES.items()}
    trees = {key: venvs / "src" / f"{clones[key].name}-{pins[key][:12]}" for key in CORES}
    # 撮像側の配布物: 依存は撮像側の Product Release の配布物の lock から入れる。 祖先の配布物へ回るのは、 開発中の固定で
    # 撮像側を選んだときだけ。 配布物のファイルを SHA256SUMS と照らし、 SHA256SUMS を versions.yaml の値と照らす
    ia_dev = source[IA_KEY] == "versions.dev.yaml"
    ia_release, ia_data, ia_ahead = find_release(bundle_places(case / "wheelhouse", IA_KEY), pins[IA_KEY],
                                                 clones[IA_KEY] if ia_dev else None, what="撮像側")
    ia_digest = check_sums(ia_release)
    ia_sums = ia_sums_pin(repo, ia_data, always=not ia_dev)
    if ia_sums is not None and ia_sums != ia_digest:
        raise Stop(f"撮像側の配布物 {ia_release.name} の SHA256SUMS の sha256（{ia_digest[:12]}）が、 versions.yaml の"
                   f" sha256sums_sha256（{ia_sums[:12]}）と違います（配布物を写し直すか、 版の選び方を確かめる）")
    release, data, ahead = None, {}, 0
    if "ai" in only:
        # 祖先の配布物へ回るのは、 開発中の固定（versions.dev.yaml）で PDM を選んだときだけ（versions.yaml の出荷の組合せは、
        # その配布物を置いて使う）
        dev_pin = source[PDM_KEY] == "versions.dev.yaml"
        release, data, ahead = find_release(bundle_places(case / "wheelhouse", PDM_KEY), pins[PDM_KEY],
                                            clones[PDM_KEY] if dev_pin else None)
        lock = lock_commit(clones[IA_KEY], pins[IA_KEY])
        if data["commit"] != lock:
            raise Stop(f"使う配布物 {release.name}（{data['commit'][:12]}）が、 撮像側の開発の版の lock（{IA_LOCK_FILE} の "
                       f"PDM {lock[:12]}）の配布物ではありません（撮像側と PDM の開発の版の組合せを合わせる）")
        pdm_wheel(release / "wheelhouse")      # PDM の配布物の wheel が無ければ、 何も作る前に止める
    locks = {name: bundle_lock(ia_release, name, wheel_versions(release / "wheelhouse") if name == "ai" else None)
             for name in only}
    # 印の鍵は道具の中の Core の名前（段 6 で前の鍵 image_acquisition_pdm・ia_*・pdm・pdm_* から替えた。 SCHEMA 2。 #281）
    common = {"tool": "dev/make_venvs.py", "schema": SCHEMA, "python": ".".join(map(str, pyver)),
              IA_KEY: pins[IA_KEY], "product": str(repo), "product_name": decl["name"],
              f"{IA_KEY}_release": ia_data.get("tag", ""), f"{IA_KEY}_version": ia_data.get("version", "")}
    if trial:
        common["place"] = TRY             # 試しの印（組の印と見分ける。 組の印は今のまま）
    want = {"web": {**common, "venv": "web"},
            "ai": {**common, "venv": "ai", PDM_KEY: pins[PDM_KEY], f"{PDM_KEY}_release": data.get("tag", ""),
                   f"{PDM_KEY}_version": data.get("version", "")}}
    return {"pins": pins, "source": source, "venvs": venvs, "clones": clones, "trees": trees, "release": release,
            "data": data, "ahead": ahead, "ia_release": ia_release, "ia_data": ia_data, "ia_ahead": ia_ahead, "ia_digest": ia_digest,
            "ia_sums": ia_sums, "locks": locks, "package": decl["package"], "want": {k: want[k] for k in only}}


def create(name: str, venv: Path, python: str, p: dict, ia: Path, pdm: Path, repo: Path, run) -> None:
    """venv を作って入れる。 作る前に、 撮像側の配布物をもう一度 SHA256SUMS と照らし（計画の時と同じ SHA256SUMS か）、 判定の
    venv は PDM の配布物の全部を撮像側の lock（lock を照らす道具の --bundle）と照らす。 venv の dir と途中の印（complete: false）を
    `python -m venv` より先に置き、 確かめが通ったら finish が書き換える（どの段で落ちても「途中で止まった」になり、 --rebuild で
    消して作り直せる。 印の無い dir は消さないので、 印を後に置くと、 venv を作る段で落ちた dir を人が消すまで止まる）。"""
    if check_sums(p["ia_release"]) != p["ia_digest"]:
        raise Stop(f"撮像側の配布物 {p['ia_release']} の SHA256SUMS が、 計画の時から替わりました（配布物を確かめてから流し直す）")
    if name == "ai":
        run([python, "-I", "-B", str(ia / IA_LOCK_TOOL), "--bundle", str(p["release"])], cwd=ia)
    venv.mkdir(parents=True)
    write_mark(venv, p["want"][name], complete=False)
    run([python, "-I", "-m", "venv", str(venv)])
    lock = write_lock(venv, name, p["locks"][name])
    if name == "web":
        build_web(venv, ia, repo, p["ia_release"], lock, run)
    else:
        build_ai(venv, ia, pdm, repo, p["release"], p["data"]["version"], p["ia_release"], lock, run)


def finish(name: str, venv: Path, want: dict, bad: "list[str]") -> None:
    """確かめの結果で印を書く。 通らなければ印を途中（complete: false）に戻して止める（次は「途中で止まった」になり、
    --rebuild で作り直せる。 印が「今の計画と同じ」のまま止まると、 --rebuild でも作り直されないため）。"""
    write_mark(venv, want, complete=not bad)
    if bad:
        raise Stop(f"{where(venv.parent)}/{name} の確かめが通りません（印を途中に戻しました。 直してから --rebuild で作り直す）")


#: 試しの venv を作らない理由（--check のほかの --try。 案件のフォルダに Core のソースを置かない決まり。 #468）
TRIAL_STOP = ("試しの venv（--try）は、 Core を配布物から入れる形に道具を直すまで新しく作りません（今の --try は Core の作業ツリーを"
              "案件のフォルダの .venvs/try/src/ に作るため。 案件のフォルダに Core のソースを置かない決まり。"
              " MirumeAI/development-docs#1064・MirumeAI/.github#468）。 --check は流せます")

STATE_TEXT = {"none": "まだ無い", "same": "今の計画と同じ", "other": "別の版で作った", "partial": "途中で止まった",
              "torch": "torch を入れるのを待っている（マシンビジョンの組）",
              "former": "Core の鍵を替える前の印で作った（この道具は前の印を読めないので、 作り直しが要る）"}
#: 作り直しが要る venv の今（--rebuild で、 この道具が作った venv だけを消して作り直す）
REBUILD_STATES = ("other", "partial", "former")


# ---------------------------------------------------------------- マシンビジョンの組（#351）

def core_set_of(repo: Path) -> "str | None":
    """versions.yaml の形の版 4 の Core の組（`core_set` の値。 形の版 4 でない・ファイルが無いときは None）。 一番上の行だけ
    を見て道を分ける（行の形と節の照らしは、 分けた先の読み方〔_versions_yaml_sections・mv_sections〕がする）。"""
    path = repo / "versions.yaml"
    if not path.is_file():
        return None
    top: "dict[str, str]" = {}
    for line in strict_text("versions.yaml", path.read_text(encoding="utf-8")):
        if not line.strip(" ") or line.startswith((" ", "#")):
            continue
        key, _, value = line.partition(":")
        top.setdefault(key, value.split("#", 1)[0].strip(" ").strip("'\""))
    return top.get("core_set") if top.get("schema_version") == str(MV_SCHEMA) else None


def mv_sections(path: Path) -> "dict[str, dict[str, str]]":
    """マシンビジョンの組の versions.yaml（形の版 4・core_set: machine_vision）の Core の節。 組の節でない鍵があれば止める。
    engine の節は無くてよい（未選択。 記録の検査と同じ。 #351）。"""
    sections, version, written, top = _yaml_sections(path, MV_CORES)
    if (version or "").split("#", 1)[0].strip(" ") != str(MV_SCHEMA):
        raise Stop(f"versions.yaml の schema_version が {MV_SCHEMA} ではありません（マシンビジョンの組は形の版 {MV_SCHEMA}）")
    if top.get("core_set", "").split("#", 1)[0].strip(" ").strip("'\"") != MV_CORE_SET:
        raise Stop(f"versions.yaml の core_set が {MV_CORE_SET} ではありません")
    extra = [k for k in written if k not in ("schema_version", "core_set", *MV_CORES)]
    if extra:
        raise Stop(f"versions.yaml に、 マシンビジョンの組の節でない鍵（{'・'.join(extra)}）があります"
                   f"（書けるのは schema_version・core_set と {'・'.join(MV_CORES)}）")
    if "gdm_machine_vision" not in sections:
        raise Stop("versions.yaml に gdm_machine_vision の節がありません")
    return sections


def read_mv_pins(repo: Path) -> "tuple[dict[str, str], dict[str, str]]":
    """マシンビジョンの組の 2 つの Core の開発の版の commit と、 それを読んだファイルの名前（versions.dev.yaml にあればそれ、
    無ければ versions.yaml。 versions.dev.yaml が受ける鍵はこの組の鍵だけ。 #351 の決定 1-a の ②）。"""
    sections = mv_sections(repo / "versions.yaml")
    dev = (_versions_dev_yaml(repo / "versions.dev.yaml", MV_CORES)
           if (repo / "versions.dev.yaml").is_file() else {})
    rel = {k: _commit(v["commit"]) for k, v in sections.items() if "commit" in v and _commit(v["commit"])}
    pins, source = {}, {}
    for key in MV_CORES:
        if key in dev:
            pins[key], source[key] = dev[key], "versions.dev.yaml"
        elif key in rel:
            pins[key], source[key] = rel[key], "versions.yaml"
        else:
            raise Stop(f"{key} の commit が versions.dev.yaml にも versions.yaml（{key} の節）にもありません"
                       "（マシンビジョンの組の venv には 2 つの Core が要ります。 開発中なら versions.dev.yaml に書く）")
    return pins, source


def _read_mark(venv: Path) -> dict:
    try:
        d = json.loads((venv / MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def mv_checked(venv: Path, clones: "dict[str, Path]", run) -> "list[str]":
    """マシンビジョンの組の venv の確かめ: 依存が満たされる（pip check）・torch を読める・2 つの Core が案件のフォルダの
    clone の src/ から読まれる。 合わない所の並びを返す（空なら合う）。"""
    py = venv / "bin" / "python"
    if not py.is_file():
        raise Stop(f"{where(venv.parent)}/{MV_VENV} に python がありません（印のある venv を人が確かめて消してから、 作り直す）")
    bad = []
    try:
        run([py, "-I", "-m", "pip", "check"])
    except Stop as e:
        bad.append(f"依存が満たされません（{e}）")
    try:
        run([py, "-I", "-c", "import torch"])
    except Stop:
        bad.append("torch を読めません")
    for key, clone in clones.items():
        try:
            where_ = run([py, "-I", "-c", "import importlib.util, sys; print(importlib.util.find_spec(sys.argv[1]).origin)",
                          MV_PACKAGES[key]], capture=True).strip()
        except Stop:
            where_ = ""
        if not _inside(where_, clone / "src"):
            bad.append(f"{MV_PACKAGES[key]} が {clone.name} の clone の src/ から読まれません（{where_ or '読めない'}）")
    return bad


def main_mv(opts, case: Path, repo: Path, make_runner, say) -> int:
    """マシンビジョンの組の venv（`.venvs/mv`。 --try では `.venvs/try/mv`）を作る（MirumeAI/.github#351 の利用者の決定 1-a）。
    2 つの Core を案件のフォルダの clone から直に editable で入れる（作業ツリーを作らない。 GDM-machine-vision は `[web,depth]`）。
    clone の HEAD が開発の版の commit と違う・commit していない変更があるときは、 何も作る前に止める（この道具は clone の
    checkout を動かさない）。 torch は入れない（PyPI の torch が機体の CUDA に合わない物で入るのを防ぐ）: 無ければ venv を
    作った所で止め、 人が機体の CUDA に合う torch を入れてから流し直すと続ける。 入れた torch は、 その版を書いた縛りの
    ファイルを pip に渡して入れ替えさせない（Core の求める版に合わなければ pip が断って止まる）。 Core の commit が替わったときは、 venv を
    消さずに clone から入れ直す（人が入れた torch を消さない。 消して作り直すのは --rebuild だけ）。 配布物の束・lock・
    製品のパッケージは扱わない（マシンビジョンの案件は配布物を作らず、 製品のパッケージは凍結。 development-docs#804）。
    pip の流し方（-I・PIP_ を外す・設定を読まない）は外観検査の組と同じで、 依存は index から取る。"""
    if opts.only:
        raise Stop("--only は外観検査の組の venv（web・ai）だけに使えます（マシンビジョンの組の venv は mv の 1 つ）")
    check_case(case, repo)
    pyver = python_version(opts.python)
    if tuple(pyver[:2]) != PYTHON:
        raise Stop(f"Python {PYTHON[0]}.{PYTHON[1]} で流してください（今は {'.'.join(map(str, pyver))}）")
    pins, source = read_mv_pins(repo)
    clones = {key: case / name for key, name in MV_CORES.items()}
    for key, clone in clones.items():
        if not (clone / ".git").exists():
            raise Stop(f"案件のフォルダに {clone.name} の clone がありません（{clone}）")
        head = git(clone, "rev-parse", "HEAD", check=False)
        if head != pins[key]:
            raise Stop(f"{clone.name} の clone の HEAD（{head[:12] or '読めない'}）が、 {source[key]} の commit"
                       f"（{pins[key][:12]}）と違います（この道具は clone の checkout を動かしません。 合わせるかは人が決めます）")
        if git(clone, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no", check=False):
            raise Stop(f"{clone.name} の clone に commit していない変更があります（editable で読む木なので、 片付けてから流す）")
        say(f"{clone.name}: {pins[key][:12]}（{source[key]}）→ clone から editable で入れる")
    venvs = case / ".venvs" / TRY if opts.trial else case / ".venvs"
    # 置き場は案件のフォルダの中で閉じる（外観検査の道の plan と同じ照らし。 リンクの先に作らない・消さない）
    for path in dict.fromkeys((case / ".venvs", venvs, venvs / MV_VENV)):
        if path.is_symlink():
            raise Stop(f"{path} がリンクです（案件のフォルダの中で完結させる。 リンクの先を変えない）")
    if venvs.exists() and not _inside(str(venvs), case):
        raise Stop(f"{venvs} が案件のフォルダの外にあります")
    label, venv = where(venvs), venvs / MV_VENV
    want = {"schema": MV_MARK_SCHEMA, "core_set": MV_CORE_SET, "cores": dict(pins)}
    st = venv_state(venv, want)
    if st == "partial" and _read_mark(venv).get("waiting") == "torch":
        st = "torch"
    say(f"{label}/{MV_VENV}: {STATE_TEXT[st]}")
    if opts.check:
        bad = mv_checked(venv, clones, make_runner(None)) if st == "same" else []
        say(f"{label}/{MV_VENV} の確かめ: {'合う' if st == 'same' and not bad else '合わない'}")
        for b in bad:
            say(f"  {b}")
        say("--check なので何も作っていません" + ("" if st == "same" and not bad else "（作るか直しが要ります）"))
        return 0 if st == "same" and not bad else 1
    logdir = case / ".cache" / "make_venvs" / TRY if opts.trial else case / ".cache" / "make_venvs"
    logdir.mkdir(parents=True, exist_ok=True)
    run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
    say(f"pip の出力: {run.log}")
    if opts.rebuild and st == "same":
        say(f"{label}/{MV_VENV} は今の計画と同じなので、 --rebuild でも消しません（人が入れた torch を消さない。 作り直すときは、"
            " 人が消してから流す）")
    elif opts.rebuild and st != "none":
        remove_venv(venv, venvs)
        say(f"{label}/{MV_VENV} を消しました（この道具が作った、 途中・別の版の物。 torch も入れ直しが要ります）")
        st = "none"
    if st == "none":
        venvs.mkdir(parents=True, exist_ok=True)
        venv.mkdir(parents=True)
        write_mark(venv, {**want, "waiting": "torch"}, complete=False)
        run([opts.python, "-I", "-m", "venv", str(venv)])
        say(f"{label}/{MV_VENV} を作りました")
        st = "torch"
    py = venv / "bin" / "python"
    if st != "same" and not py.is_file():
        raise Stop(f"{label}/{MV_VENV} に python がありません（venv を作る段で止まった物。 --rebuild で消して作り直す）")
    if st != "same":
        try:
            run([py, "-I", "-c", "import torch"])
        except Stop:
            write_mark(venv, {**want, "waiting": "torch"}, complete=False)
            raise Stop(f"{label}/{MV_VENV} に torch がありません。 この道具は torch を入れません（機体の CUDA に合う物を選ぶため）。"
                       f" 機体の CUDA に合う torch を人が先に入れてから（{py} -m pip install torch に、 CUDA に合う index を渡す）、"
                       " 流し直してください（作った venv はそのまま使います）") from None
        if st == "other":
            say(f"{label}/{MV_VENV}: Core の commit が替わったので、 venv を消さずに clone から入れ直します")
        write_mark(venv, want, complete=False)
        # 人が入れた torch を pip に入れ替えさせない（今の版に縛る。 Core の求める版に合わなければ、 pip が断って止まる）
        torch_version = run([py, "-I", "-c", "import importlib.metadata as m; print(m.version('torch'))"], capture=True).strip()
        if not re.fullmatch(r"[0-9A-Za-z.+!_-]+", torch_version or ""):
            raise Stop(f"{label}/{MV_VENV} の torch の版を読めません（{torch_version!r}）")
        pin = venv / ".mirume-torch-constraint.txt"
        pin.write_text(f"torch=={torch_version}\n", encoding="utf-8")
        say(f"torch {torch_version} はそのまま使います（pip に入れ替えさせない）")
        run(_pip(py) + ["-c", str(pin)] + [x for key in MV_CORES for x in ("-e", f"{clones[key]}{MV_EXTRAS[key]}")])
    bad = mv_checked(venv, clones, run)
    for b in bad:
        say(f"  合わない: {b}")
    finish(MV_VENV, venv, want, bad)
    say(f"{label}/{MV_VENV}: 確かめが通りました。 起こし方は 2 つの Core の README と、 顧客 Repository の dev/README.md")
    return 0


def main(argv: "list[str] | None" = None, repo: Path = REPO, make_runner=None) -> int:
    """命令の入口。 repo（この Repository）と make_runner（記録のファイル → 命令を流す物）は、 試験が差し替える。"""
    ap = argparse.ArgumentParser(description="案件のフォルダの .venvs/ に開発の venv を作る（開発の機体だけ）")
    ap.add_argument("--python", default=shutil.which("python3.10") or "",
                    help="venv を作る Python 3.10（既定は PATH の python3.10）")
    ap.add_argument("--repo", help="案件の Repository の clone か作業ツリー（既定は、 この道具を置いた木。 正本〔MirumeAI/.github〕"
                    "の clone から流すときに渡す。 #406）")
    ap.add_argument("--only", choices=VENVS, help="片方だけ")
    ap.add_argument("--check", action="store_true",
                    help="何も作らずに、 計画と今ある venv の確かめだけを出す（合わない・作り直しが要るときは終了コード 1）")
    ap.add_argument("--rebuild", action="store_true", help="版の違う・途中で止まった venv（この道具の印のある物）を作り直す")
    ap.add_argument("--try", dest="trial", action="store_true",
                    help="管理者の試しの venv（.venvs/try/）。 外観検査の組では、 今は --check を付けたときだけ流せる（配布物から入れる形に"
                    "直すまで作らない。 #468）。 マシンビジョンの組の --try は今のまま作る")
    opts = ap.parse_args(argv)
    make_runner = make_runner or Runner
    say = lambda text: print(f"[venvs] {text}", flush=True)  # noqa: E731
    try:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            raise Stop("root で流さないでください")
        if not opts.python:
            raise Stop("--python に Python 3.10 を渡してください（PATH に python3.10 がありません）")
        if opts.check and opts.rebuild:
            raise Stop("--check と --rebuild は一緒に使えません")
        if opts.repo:
            repo = Path(opts.repo).resolve()
            if not repo.is_dir():
                raise Stop(f"--repo の {repo} がフォルダではありません（案件の Repository の clone か作業ツリーを渡してください）")
        elif not (repo / "pyproject.toml").is_file() and not (repo / "versions.yaml").is_file():
            # 正本の clone から --repo なしで流した（正本の根を案件の Repository として読まない）
            raise Stop("この道具を置いた木は案件の Repository ではありません（正本の clone から流すときは、 --repo に案件の"
                       " Repository の clone か作業ツリーを渡してください）")
        case = repo.parent
        if core_set_of(repo) == MV_CORE_SET:
            return main_mv(opts, case, repo, make_runner, say)
        only = (opts.only,) if opts.only else VENVS
        if opts.trial and not opts.check:
            # 試しは作らない（TRIAL_STOP）。 Core の clone を読む照らし（配布物の探し・lock の読み）より前に止める（その照らしの
            # 止める文が、 案件のフォルダの Core の clone を取り直す操作を勧めないように）。 置き場と組の木の照らしだけを先に流す
            check_case(case, repo)
            place_checks(case, repo, trial=True)
            raise Stop(TRIAL_STOP)
        p = plan(case, repo, python_version(opts.python), only, trial=opts.trial)
        label = where(p["venvs"])
        for key in CORES:
            say(f"{p['clones'][key].name}: {p['pins'][key][:12]}（{p['source'][key]}）→ {p['trees'][key]}")
        say(f"撮像側の配布物: {p['ia_release']}（{p['ia_data'].get('tag')}。 SHA256SUMS と照らしました。 SHA256SUMS そのものは "
            + ("versions.yaml の sha256sums_sha256 と照らしました）" if p["ia_sums"] else
               "照らす値が無いので照らしていません。 versions.yaml の撮像側の commit の配布物ではないため）"))
        if p["ia_ahead"]:
            say(f"注意: 撮像側の開発の版は、 配布物 {p['ia_data'].get('tag')} から {p['ia_ahead']} commit 先です。 依存はこの配布物の"
                " lock から入れ、 撮像側は作業ツリーから入れます（開発中の固定。 機体へは配らない）")
        if p["release"] is not None:
            say(f"PDM の配布物: {p['release']}（{p['data'].get('tag')}）")
            if p["ahead"]:
                say(f"注意: PDM の開発の版は、 配布物 {p['data'].get('tag')} から {p['ahead']} commit 先です。 依存はこの配布物から入れ、"
                    " PDM の版は撮像側の lock と照らしません（開発中の固定。 機体へは配らない）")
        ia, pdm = p["trees"][IA_KEY], p["trees"][PDM_KEY]
        states = {key: worktree_state(p["clones"][key], p["trees"][key], p["pins"][key]) for key in CORES}
        venv_states = {name: venv_state(p["venvs"] / name, p["want"][name]) for name in only}
        for name, st in venv_states.items():
            say(f"{label}/{name}: {STATE_TEXT[st]}")
            if st in REBUILD_STATES and not (opts.rebuild or opts.check):
                raise Stop(f"{label}/{name} は{STATE_TEXT[st]}物です（--rebuild で、 この道具が作った venv だけを作り直します）")
        if opts.check:
            ok = True
            for name, st in venv_states.items():
                if st == "same":
                    bad = checked(name, p["venvs"] / name, ia, pdm, repo, p["release"], make_runner(None),
                                  exact=p["ahead"] == 0, lock={d: v for d, v, _ in p["locks"][name]})
                    say(f"{label}/{name} の確かめ: {'合う' if not bad else '合わない'}")
                    for b in bad:
                        say(f"  {b}")
                    ok = ok and not bad
                elif st in REBUILD_STATES:
                    ok = False
            say("--check なので何も作っていません" + ("" if ok else "（作り直しか直しが要ります）"))
            return 0 if ok else 1
        logdir = case / ".cache" / "make_venvs" / TRY if opts.trial else case / ".cache" / "make_venvs"
        logdir.mkdir(parents=True, exist_ok=True)
        run = make_runner(logdir / f"{datetime.datetime.now():%Y%m%dT%H%M%S}.log")
        say(f"pip の出力: {run.log}")
        for key in CORES:
            if states[key] == "none":
                p["trees"][key].parent.mkdir(parents=True, exist_ok=True)
                git(p["clones"][key], "worktree", "add", "--detach", str(p["trees"][key]), p["pins"][key])
                say(f"作業ツリーを作りました: {p['trees'][key]}")
        # 製品のパッケージの入れ直し: 今の計画と同じ venv のどれかで、 製品のパッケージの記録（版か部品の登録）が clone と
        # 合わなければ、 流す venv のすべてで一緒に入れ直す（editable の記録は 2 つの venv と clone の src/ で分け合い、 片方
        # だけを入れ直すと、 もう片方に版の違う記録が見える）
        problems = {}
        for name in only:
            if venv_states[name] == "same":
                venv_python(p["venvs"], name)
                got = _records(p["venvs"], name, repo, run)
                if got is not None:
                    problems[name] = got
        stale = {name: why for name, (why, fixable) in problems.items() if fixable}
        # --only で外した venv（この道具の印がある物）の記録が clone と合わないまま、 製品のパッケージを入れる（入れ直す・
        # 作る）と、 片方だけが新しくなり、 分け合う記録の版が食い違ったままになる。 入れずに止め、 --only を付けずに流して
        # 2 つの venv で一緒に入れ直す
        if stale or any(venv_states[name] != "same" for name in only):
            for other in VENVS:
                if other not in only and (p["venvs"] / other / MARK).is_file():
                    venv_python(p["venvs"], other)
                    left = _records(p["venvs"], other, repo, run)
                    if left is not None:
                        raise Stop(f"{label}/{other} の製品のパッケージの記録が clone と合いません（{left[0]}）。 --only を"
                                   "付けずに流して、 2 つの venv で一緒に入れ直します")
        for name in only:
            venv = p["venvs"] / name
            if venv_states[name] in REBUILD_STATES:
                remove_venv(venv, p["venvs"])
                say(f"{label}/{name} を消しました（この道具が作った物）")
            if venv_states[name] != "same":
                say(f"{label}/{name} を作ります{'（判定の venv は大きいので数分かかります）' if name == 'ai' else ''}")
                p["venvs"].mkdir(parents=True, exist_ok=True)
                create(name, venv, opts.python, p, ia, pdm, repo, run)
            elif stale:
                why = (problems[name][0] if name in problems
                       else "もう片方の venv の製品のパッケージの記録が clone と合わない（一緒に入れ直す）")
                say(f"{label}/{name}: {why}。 製品のパッケージを入れ直します（依存なしの editable）")
                run(_pip(venv / "bin" / "python") + ["--no-deps", "-e", str(repo)])
            bad = checked(name, venv, ia, pdm, repo, p["release"], run, exact=p["ahead"] == 0,
                          lock={d: v for d, v, _ in p["locks"][name]})
            for b in bad:
                say(f"  合わない: {b}")
            finish(name, venv, p["want"][name], bad)
            say(f"{label}/{name}: 確かめが通りました")
        if "web" in only:
            ensure_link(ia / ".venv", "../../web", dry=False)
        if "ai" in only:
            ensure_link(ia / ".venv-ai", "../../ai", dry=False)
            ensure_link(pdm / ".venv", "../../ai", dry=False)
        say(f"できました。 撮像側の作業ツリー {ia}・PDM の作業ツリー {pdm}（起動の仕方は dev/README.md）。 確かめ直すときは"
            " --check を付けて流します")
        return 0
    except Stop as e:
        print(f"[venvs] 止めます: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
