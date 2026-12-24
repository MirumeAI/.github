#!/usr/bin/env python3
"""Release と Deployment の記録が形式どおりか確かめる。

「版が存在する」ことと「この機体へ配置した」ことは別の事実なので、
別の記録として残す（形式の正本は `MirumeAI/development-docs` の
`03_customer_development/release_and_deployment.md`）。

    release/<System Release ID>.yaml     現場へ投入できる組合せ
    deployment/<site>-<line>-<日付>.yaml 配置した事実

**項目の有無だけでなく、 記録どうしの食い違いを見る。** どれも「書いて
あるのに使えない」形の壊れ方で、 必要になった瞬間まで気づけない。

    deployed_release  に書いた版が release/ に無い
    rollback_release  に書いた版が無い（**戻せない**）
    rollback_release  が deployed_release と同じ（戻す先が今の版）
    release_id        がファイル名と違う（どちらが正しいか分からない）

根の `versions.yaml`（案件が次の System Release で使う Core の組合せ。選択だけ）も
見る。schema 3 は形を確かめ、schema 1 は古い形として読むだけにする（P1-04）。
schema 3 の Core の節の鍵は `gdm_inspection_engine`（撮像側）・`gdm_inspection`（GDM）。
`repository:` は GDM の名前（`MirumeAI/GDM-inspection-engine`・`MirumeAI/GDM-inspection`）。
PDM→GDM の名前替えの互換の期間に受けた schema 2（前の鍵 `image_acquisition_pdm`・`pdm`）と
前の Repository の名前は、 段 6 で外した（#281。 development-docs#687。 書けば止める）。
schema 4 は、 製品が使う Core の組（`core_set`）を宣言し、 その組の Core の節だけを書く（#317）。
外観検査の組 `inspection` は schema 3 と同じ節と照らし、 マシンビジョンの組 `machine_vision` は
`gdm_machine_vision`（`MirumeAI/GDM-machine-vision`）と `gdm_machine_vision_engine`（`MirumeAI/GDM-machine-vision-engine`）の
節（撮像側の lock に当たる物は無い）。 engine の節は無くてよく、 無ければ未選択として読んで知らせる。 engine だけを選ぶのは
断る（#351）。

    versions.yaml     schema_version が字のままの版の数字でない（YAML が同じ数と読む別の書き方も。 #276）
                      写しの道具の strict の読み方で読めない行がある（引用符・`?` の鍵・流れの形・
                      複数行の値・違う字下げ・同じ鍵の 2 度書きなど。 古い形の 1 も。 #306）
                      schema 3 で、 撮像側の Core の起動の土台（launch_base/cores.py の _LINE）の読み方で
                      読めない行がある（引用符で囲んだ値・`:` の後の 2 つ以上の空白・行の終わりの空白など。
                      strict の読み方は受けるが、 起動の土台は組を起こす前に断る。 #538）
                      選択のほかの項目（配置・検証・移行の経緯。 前の鍵も）がある
                      tag と commit の片方だけ・形の違う値（未選択は両方 null）
                      撮像側を選ばずに PDM だけを選んでいる
                      配布物の束の hash（sha256sums_sha256）・本体の wheel の sha256（wheel_sha256）が
                      64 桁の小文字の 16 進でない・未選択の Core に書いてある（#204。どちらも任意）
                      約束の配布物の在る版（v0.25.0 から）を選んだ外観検査の Core に sha256sums_sha256 が無い
                      （その版では必須。 正本の検査が製品の job に入れる約束の配布物を、 この値から照らす。 #648）

根の `versions.dev.yaml`（任意。開発中に使う Core の commit）も見る（#153）。
**System Release は参照しない**ので、 開発の版は配置に流れない。 Core の鍵は versions.yaml の
schema 3 と同じ `gdm_inspection_engine`・`gdm_inspection`（段 6 で前の鍵から替えた。 前の鍵
`image_acquisition_pdm`・`pdm` は、 黙って読み飛ばさずに断る。 #281）。 同じ dir の versions.yaml が
schema 4 なら、 その組（core_set）の Core の鍵だけを受ける（マシンビジョンの組は `gdm_machine_vision`・
`gdm_machine_vision_engine`。 形の版は 1 のまま。 #351）。

    versions.dev.yaml Core ごとの 40 桁の commit のほかの項目・形の違う値がある
                      schema_version が字のままの 1 でない（#276）
                      写しの道具の strict の読み方で読めない行がある（字下げした行も。 #306）
    release/          software.versions_ref が versions.yaml でない

`versions.dev.yaml` の 1 ファイルだけを、 同じ決まりで確かめる入口もある（#166）。 ほかの記録は
見ない。 呼び手は次の 2 つ:

  ・顧客案件の起動の道具は、 決まりを写さずに、 案件の中のこの script の写しをこの入口で呼ぶ
    （決まりの文書の形。 写しの照合が正本とのずれを止める。 写しを消すまで。 #166・#406）
  ・撮像側の Core（MirumeAI/GDM-inspection-engine）の検査の job `dev-pins-canonical` が、 正本の
    main のこの入口を、 下の起動の土台の写しと比べるために呼ぶ（Core の中でこの入口を名指しして
    流すのは、 今はこの job だけ）

撮像側の Core の製品の起動の土台（`mirumeai_gdm_inspection_engine/launch_base/`）は、 この入口を
呼ばず、 決まりを写して自分で読む（`cores.parse_dev_pins`。 製品の Repository の中のコードを
流さないため。 MirumeAI/GDM-inspection-engine#1028。 #406 の利用者の決定 3）。 その写しは、
`dev-pins-canonical` が、 同じファイルの並び（受ける形と断る形）で正本の main のこの入口と答えを
比べ、 撮像側の試験に凍らせた答え（`tests/control/test_dev_pins.py` の `FROZEN`）とも比べる。
正本と答えが違うのは、 隣の versions.yaml が schema 4 でマシンビジョンの組を宣言するときだけ
（土台は隣を読まず、 外観検査の組の鍵だけを受ける。 撮像側の試験が並べる）。
**この入口の決まり（`_check_versions_dev` の受ける鍵・形の版・行の形と字の扱い・値の形と、 下の
終了コードと出力の形）を変えると、 撮像側の `dev-pins-canonical` が落ちる。** 変えるときは、
撮像側の読み手と凍らせた答えを直す Pull Request を同じ時に出す（撮像側の main の検査が、 次の
Pull Request まで落ちたままにならないように）。

    python3 release_record_check.py --dev-pin <versions.dev.yaml の道>

    0  形どおり。 標準出力に `<Core の鍵>=<40 桁の commit>`（鍵は `gdm_inspection_engine`・
       `gdm_inspection`。 #281 で前の鍵から替えた）を、 書いてある Core だけ
       （撮像側・PDM の順に）1 行ずつ出す。 この入口を呼ぶ起動の道具はこの値を使い、 自分で
       読まない（YAML の読み方の違いで、 確かめた値と使う値が分かれないように。 自分で読む
       起動の土台は、 分かれないことを上の比べが照らす）
    1  形が違う・ファイルが無い（標準出力には何も出さない。 理由は標準エラー）
    2  使い方の違い・PyYAML が無い（確かめられなかった）

開発の機体だけの設定（根の `dev/`。 撮像側の `MIRUME_DEV_CONFIG` に渡す `dev/config/`）も、
System Release と配置の記録から指さない（#156）。 配る道具は `config/` だけを配るので、
指すと、 機体に無い設定を据え付けに使うことになる。

    release/・deployment/  この Repository の `dev/` の道・`./dev`・前にほかの道がある `dev/config`・
                          `MIRUME_DEV_CONFIG` を、 鍵か値に書いている（`/dev/video0` のような
                          機器の道は見ない。 出すのは欄だけで、 値と決まりの外の鍵は出さない）

Core の写しの道を `CORE_ROOT_GDM_INSPECTION_ENGINE`・`CORE_ROOT_GDM_INSPECTION` に渡した
ときだけ、タグが注釈つきで書いた commit を指すことと、PDM の行が撮像側のタグの
commit にある `gdm_inspection.lock.json` と同じことと、 `versions.yaml` に書いた配布物の hash が
Core の記録 `releases/vX.Y.Z.json`（写しの `origin/main`、 無ければ `HEAD` から読む）と、 GDM は撮像側の
lock とも同じことも照らす（記録が無い・違うときは止める。 #246。 CI は Private の Core を読めない
ので、手元の確かめで渡す）。 前の名前の変数（`CORE_ROOT_IMAGE_ACQUISITION_PDM`・`CORE_ROOT_PDM`。
段 6 で替えた。 #281）を渡すと、 黙って照らさずに進めずに止める。

`deployment/` の schema 2（P1-05）は機体ごとの記録の並びで見る。 記録の ID は
`<機体の記号>-<通し番号 4 桁>` で、 通し番号は 1 から抜けも重なりも無く、
`supersedes` は前の記録を指す。 **今の状態は機体ごとに通し番号が一番大きい記録**で、
ファイルの更新日時では決めない。 LEGACY は `observed`、 ACTIVE は `deployed_release`・
`rollback_to`・`config_commit`・`artifacts`・`model_sha256` を持ち、 結果の欄
（`smoke_test`・`verified`）は持たない（結果は検証の記録にだけ書く）。

System Release の記録（P1-07）は、 採用したモデルの版（`<案件の記号>-M<年>.<月>.<番号>`）と、
学習用・評価用の Dataset（`DS-<案件の記号>-v<番号>`・`DS-<案件の記号>-eval-v<番号>`）の
それぞれに、 ファイルの数・大きさ・manifest の sha256 を持つ（データそのものは置き場に置き、
Git にはどのデータかだけを書く）。 案件の記号は `release_id` と同じでなければならない
（別の案件の物を混ぜない）。

System Release の記録には、 その版で顧客に渡した納品書類を、 任意の節（`delivered_documents`）に書ける
（development-docs#970 の利用者の選択 8-A・13-A・14-A。 #502）。 人が渡した zip（docx・PDF・`sha256.txt`）ごとに、
文書の名前・版・渡した zip の sha256 を 1 つ持つ。 値は人が測り、 人が Pull Request の Branch に commit する。
**置き場の道は書かない**ので、 決まりの外の鍵と、 名前の中の道の区切りを断る。 形だけを照らし、 値は出さない。
節の無い記録は今までどおり通す。 この節は、 下の基準と比べる照らしの「書き換えた System Release」に入らない
（製品のパッケージとレシピと機体の設定の commit だけで見分ける。 配置に使った System Release にも後から足せる）。
顧客 Repository の `releases/`（マシンビジョンの製品のパッケージの記録 `releases/vX.Y.Z.json`）は読まない
（この道具の照らしの外）。

    delivered_documents  並びでない・空・項目に決まりの外の鍵がある・名前が 1 行の文字でない（道の区切り
                         `/`・`\\` と制御の字を含む・前後に空白がある）・版が 1 以上の整数でない・zip の sha256 が
                         64 桁の小文字の 16 進でない・同じ名前と版の項目が 2 つある

`validation/` の検証の記録（P1-05）は、 項目と全体の結果の食い違い・指す先の無い
記録・`supersedes` の枝分かれを止め、 対象 × 手順の ID ごとの状態（一番新しい記録が
PASS なら VERIFIED、 FAIL なら FAILED、 PARTIAL なら NOT VERIFIED）を出す。

顧客 Repository の新しい形（根に `recipes/case.yaml` がある。 混入の検査と同じ見分け。 #173）では、
System Release に製品のパッケージ（`product_package`: 名前・版・wheel の sha256）を載せ、 使った
レシピと機体の設定の commit は `inspection.config_commit`（40 桁）にする。 製品のパッケージのある
System Release を配った `ACTIVE` の配置の記録は、 作業ルートの製品の設定とレシピのずれ
（`recipe_drift`: 比べたレシピの commit と、 製品ごとのずれた鍵の名前。 **値は書かない**）を持ち、
`artifacts` にその wheel を持つ。 前の記録と同じ System Release の `ACTIVE` の記録（ずれの確かめ）は、
配置の欄を前の記録と同じにする。

    product_package   新しい形で足す・書き換える System Release に無い・前の形で書いた・形が違う
    recipe_drift      製品のパッケージのある System Release を配った ACTIVE の記録に無い・ほかの記録にある・形が違う
    artifacts         製品のパッケージの wheel（名前・版・sha256）が無い
    ずれの確かめ      rollback_to・config_commit・artifacts・model_sha256 が前の記録と違う
    戻した記録        rolled_back_from が前の記録でない・戻す前の記録と同じ System Release を配っている
                      （ずれの確かめの照らしを逃れない）
    schema 1          製品のパッケージのある System Release を schema 1 の記録で配った

**ずれを残したまま、 次の System Release を作らない。** `--base-ref <基準の commit>` を渡すと、
新しい形では基準の木と比べて、 次を照らす。

    足した・書き換えた System Release
                      基準に無かった `release/` の記録と、 製品のパッケージかレシピと機体の設定の commit
                      （`inspection.config_commit`）を変えた記録ごとに、 製品のパッケージがあり、 製品の
                      パッケージのある System Release を配って今 ACTIVE の機体のすべてで、 一番新しい記録が、
                      その commit と比べたずれ無し（`products: {}`）で、 基準にあること（ずれの確かめは、
                      System Release を足す Pull Request より前に、 配置の記録の Pull Request で入れる）。
                      その System Release そのものを配った記録（例外の配置の手順 4）は外す（そのずれは次で
                      照らす）。 System Release は名前（拡張子を除く）で見分け、 基準の配置の記録が配った
                      System Release のこの 2 つは変えない
    配置の記録        基準にあった記録を書き換えない・消さない（足すだけ。 記録が 1 つも無くても比べる）
    足した記録        `recipe_drift.products` の製品が、 この案件のレシピ（`recipes/products/`）の製品。
                      System Release を足す・書き換える Pull Request に足せるのは、 その System Release を
                      配った ACTIVE の記録だけ（人が確かめていない記録で、 機体を照らしから外さない）

足した後の記録を止めない（起きた配置の記録を止めない）ため、 照らすのは足した・書き換えた
System Release だけ。 `--base-ref` が無ければ照らさず、 そう出す。 基準を読めなければ、 合格と言わず
2 を返す（ほかに誤りがあれば 1）。 前の形（`recipes/case.yaml` が無い）では、 基準を読まない。

どれも無い Repository では何もしない（Core や platform）。
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

#: 知っている形式の版。 **知らない値は黙って受け付けない。**
#: 項目を増やすときは、 ここと正本の文書を同じ Change で直す。
SCHEMA_VERSIONS = (1,)

#: `release/<id>.yaml` の必須項目。 `節: (鍵, ...)`
RELEASE_FIELDS = {
    None: ("schema_version", "release_id"),
    # Core の版。 **versions.yaml の内容は写さず参照する**
    #   （写すと二重管理になり、 片方を直しても効かない）。
    "software": ("versions_ref", "versions_commit"),
    "inspection": ("version", "model_sha256", "model_files", "model_bytes",
                   "config_commit", "calibration"),
    "dataset": ("training", "evaluation"),
    "runtime": ("os", "python"),
    "hardware": ("cameras",),
    "validation": ("report", "acceptance", "smoke_test"),
}

#: `deployment/<name>.yaml` の必須項目。
DEPLOYMENT_FIELDS = {
    None: ("schema_version", "deployed_at", "deployed_release",
           "rollback_release"),
    "target": ("site", "line"),
    "smoke_test": ("result", "checked"),
    "verified": ("release_hash_matches_manifest", "operator"),
}

SMOKE_RESULTS = ("PASS", "FAIL")

#: `versions.yaml` の知っている形式。 1 は古い形として読むだけ（選択を確かめない）。 Core の選択を確かめるのは 3 だけ
#: （PDM→GDM の名前替えの互換の期間に受けた 2 は、 段 6 で外した。 #281。 development-docs#687）。
VERSIONS_SCHEMAS = (1, 3, 4)
#: Core の節の鍵（撮像側・PDM の順）と、 `repository:` に書く Repository。 **選択のほかの項目は書かない**（配置は
#: deployment/、 検証は validation/、移行の経緯は Issue）。 鍵は道具の中の Core の名前で、 `versions.dev.yaml` の鍵・
#: `--dev-pin` の出力・Core の写しを渡す環境の変数（CORE_ROOT_ENV）にも使う。 写しの道具（dev/make_venvs.py・
#: deploy/bundle/install_venvs.py）の CORES の鍵と同じ（その試験が並べて照らす）
VERSIONS_CORES = {
    "gdm_inspection_engine": "MirumeAI/GDM-inspection-engine",
    "gdm_inspection": "MirumeAI/GDM-inspection",
}
#: `versions.yaml` の schema 4 の Core の組（`core_set`）→ その組の Core の節の鍵と Repository（#317）。 製品が使う Core の
#: 組を宣言し、 組の節だけを書く。 外観検査の組は schema 3 と同じ節と照らし（撮像側の lock）。 マシンビジョンの組は
#: GDM-machine-vision と GDM-machine-vision-engine の 2 つで、 lock に当たる物は無い（タグ・commit と、 任意の配布物の hash を
#: Core の記録と照らす）。 engine の節は無くてよく、 無ければ engine 未選択として読んで知らせる（engine の節を足す前に書いた
#: 案件の検査を落とさない。 #351）。 engine だけを選ぶのは断る（engine は GDM-machine-vision 無しで動かない）。
#: versions.dev.yaml が受ける Core の鍵は、 同じ dir の versions.yaml の組で決める（_dev_cores。 #351）。 据え付けの道具
#: （deploy/bundle/install_venvs.py）は schema 3 の外観検査の組だけを扱う。 開発の venv の道具（dev/make_venvs.py）は、
#: schema 3 と、 schema 4 のマシンビジョンの組を扱う
CORE_SETS = {
    "inspection": VERSIONS_CORES,
    "machine_vision": {"gdm_machine_vision": "MirumeAI/GDM-machine-vision",
                       "gdm_machine_vision_engine": "MirumeAI/GDM-machine-vision-engine"},
}
#: 組の中で、 節が無くてよい Core（無ければ未選択として読み、 知らせる。 #351）
OPTIONAL_CORES = ("gdm_machine_vision_engine",)
#: 組の中で、 ほかの Core を選ばずに選べない Core（鍵 → 先に選ぶ Core。 #351）
NEEDS_CORE = {"gdm_machine_vision_engine": "gdm_machine_vision"}
#: 段 6 で替えた前の Core の鍵（versions.yaml の schema 2・versions.dev.yaml の前の鍵。 #281）。 受けず、 書いてあれば
#: 新しい鍵を知らせて止める（黙って読み飛ばさない）
FORMER_KEYS = ("image_acquisition_pdm", "pdm")
#: 開発中に使う Core の commit を置くファイル（任意。#153）。 **System Release は
#: versions.yaml だけを参照する**（下の `VERSIONS_REF`）ので、 ここの版は配置に流れない。
VERSIONS_DEV = "versions.dev.yaml"
#: System Release が参照してよい Core の組合せのファイル
VERSIONS_REF = "versions.yaml"
#: `versions.dev.yaml` の知っている形式
VERSIONS_DEV_SCHEMAS = (1,)
#: 開発の機体だけの設定への参照（#156）。 混入の検査の S4（`customer_isolation_check._DEV_REF`）と同じ形:
#: この Repository の `dev/` の道（`./`・`../` で始まるものも）・`./dev` そのもの・前にほかの道がある
#: `dev/config`（配置先の絶対の道。 末尾の `/` が無くても）・`MIRUME_DEV_CONFIG`。
_DEV_REF = re.compile(r"(?<![A-Za-z0-9_./-])(?:\.\.?/){0,16}dev/|(?<![A-Za-z0-9_./-])\.\.?/dev(?![A-Za-z0-9_./-])"
                      r"|(?<![A-Za-z0-9_.-])dev/config(?![A-Za-z0-9_-])"
                      r"|(?<![A-Za-z0-9_])MIRUME_DEV_CONFIG(?![A-Za-z0-9_])")
#: 撮像側の commit にある、 GDM の組合せの lock のファイルの名前（前の名前 `pdm.lock.json` は段 6 で外した。 #281）
IA_LOCK = "gdm_inspection.lock.json"
#: lock の中の GDM の節の名前（新しい名前 → 前の名前）。 名前替えの段 2 で、 撮像側は v0.24.0 から新しい名前で書く
#: （MirumeAI/development-docs#1226 の表 N13）。 新しい名前を先に、 無ければ前の名前を読み、 両方あって中身が違えば止める（#589）
IA_LOCK_SECTIONS = ("gdm_inspection", "pdm")
#: 手元の確かめで Core の写しの道を渡す環境の変数。
CORE_ROOT_ENV = {
    "gdm_inspection_engine": "CORE_ROOT_GDM_INSPECTION_ENGINE",
    "gdm_inspection": "CORE_ROOT_GDM_INSPECTION",
    "gdm_machine_vision": "CORE_ROOT_GDM_MACHINE_VISION",
    "gdm_machine_vision_engine": "CORE_ROOT_GDM_MACHINE_VISION_ENGINE",
}
#: 段 6 で替えた前の変数の名前（#281）。 渡してあれば、 黙って照らさずに進めずに止める
FORMER_CORE_ROOT_ENV = ("CORE_ROOT_IMAGE_ACQUISITION_PDM", "CORE_ROOT_PDM")
TAG_RE = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
SHA_RE = re.compile(r"[0-9a-f]{40}")
HEX64_RE = re.compile(r"[0-9a-f]{64}")
#: `versions.yaml` の Core の節に書ける、 配布物の hash（任意。 #204。 development-docs#392 の 2026-11-22 の選択 2-a）。
#: `sha256sums_sha256` は配布物の束の `SHA256SUMS` の sha256、 `wheel_sha256` は本体の wheel の sha256（どちらも Core の
#: 記録 `releases/vX.Y.Z.json` と撮像側の lock の同じ名前の鍵と同じ値。 そこから写す）。 据え付けの入れ方が、 束と wheel を
#: この値と照らしてから、 index を使わずに入れる（無い・違うときは入れずに止める）
VERSIONS_HASHES = ("sha256sums_sha256", "wheel_sha256")
#: 約束の配布物（Core の公開の面の型だけを持つ小さな wheel）の在る最初の版と、 その版から `sha256sums_sha256` を必須にする
#: Core の節の鍵（外観検査の組の 2 つ。 両 Core の束に `contract/` が在るのは v0.25.0 から。 #648。 MirumeAI/.github#648 の
#: 2026-12-25 の利用者の決定 58-4-a）。 正本の検査（run_required_verification.py）が、 製品の job に入れる約束の配布物を、 この
#: 値 → 束の SHA256SUMS → wheel の順に照らす（錨が無いと照らせない）。 版は正本の検査の道具の CONTRACT_SINCE と同じ（試験が
#: 照らす）。 これより前の版と、 マシンビジョンの組の Core は今までどおり任意
CONTRACT_SINCE = (0, 25, 0)
CONTRACT_KEYS = ("gdm_inspection_engine", "gdm_inspection")

#: 配置の記録 schema 2 の機体の記号（中立。 IP・製造番号・装置名を書かない）と記録の ID。
MACHINE_RE = re.compile(r"[A-Z][A-Z0-9]{1,7}")
RECORD_ID_RE = re.compile(r"([A-Z][A-Z0-9]{1,7})-([0-9]{4})")
DEPLOY_STATUSES = ("LEGACY", "ACTIVE", "RETIRED")
#: 検証の記録。
VR_ID_RE = re.compile(r"VR-[A-Z0-9]+-[0-9]{4}-[0-9]{3}")
VR_SCOPES = ("product", "system", "deployment")
VR_ENVIRONMENTS = ("real-machine", "bench", "ci")
VR_RESULTS = ("PASS", "FAIL", "PARTIAL")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: System Release の ID と、 中のモデルの版・Dataset の ID（P1-07）。 どれも同じ案件の記号を持つ。
RELEASE_ID_RE = re.compile(r"([A-Z0-9]+)-R[0-9]{4}\.[0-9]{2}\.[0-9]+")
MODEL_VERSION_RE = re.compile(r"([A-Z0-9]+)-M[0-9]{4}\.[0-9]{2}\.[0-9]+")
DATASET_ID_RE = {"training": re.compile(r"DS-([A-Z0-9]+)-v[0-9]+"),
                 "evaluation": re.compile(r"DS-([A-Z0-9]+)-eval-v[0-9]+")}
DATASET_FIELDS = ("id", "files", "bytes", "manifest_sha256")
#: 顧客 Repository の新しい形の印（根に置く。 混入の検査と同じ見分け。 MirumeAI/development-docs#392）。
CASE_FILE = "recipes/case.yaml"
#: System Release の製品のパッケージ（新しい形。 #173）。 決まりの外の鍵は書かない。
PACKAGE_FIELDS = ("name", "version", "wheel_sha256")
#: 配布の名前（PEP 508 の名前の形）。 比べるときは PEP 503 の形（小文字・`-`）にそろえる。
PACKAGE_NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
#: 渡した納品書類（System Release の任意の節。 #502。 development-docs#970 の 14-A）。 人が渡した zip ごとに 1 つ。
#: **置き場の道は書かない**ので、 決まりの外の鍵は書かない。
DELIVERED = "delivered_documents"
DELIVERED_FIELDS = ("name", "version", "zip_sha256")
#: 文書の名前に書けない字（道の区切り・制御の字・行の区切りの字・BOM）。 名前は 1 行の文字で、 道にしない。
_DOC_NAME_BAD = re.compile("[/\\\\\\x00-\\x1f\\x7f-\\x9f\\u2028\\u2029\\ufeff]")
#: 配置の記録のずれ（#173）。 比べたレシピの commit と、 製品ごとのずれた鍵の名前（値は書かない）。
DRIFT_FIELDS = ("compared_commit", "products")
#: ずれた鍵の名前。 `.` で区切り、 各段は文字か `_` で始まる（後ろに `[番号]` を付けてよい）。
#: `=`・空白・数で始まる段を断り、 値を書いた形を通さない。
DRIFT_KEY_RE = re.compile(r"[^\W\d][\w-]*(?:\[[0-9]+\])*(?:\.[^\W\d][\w-]*(?:\[[0-9]+\])*)*")
#: 製品の名前（`recipes/products/<製品の名前>.yaml` のファイルの名前にできる形）。
_PRODUCT_BAD = re.compile(r"[/\\\x00-\x1f\x7f]|^\.|^$")
#: 基準の commit（混入の検査の `--base-ref` と同じ形。 オプションと取り違えない）。
_HEX_REF = re.compile(r"[0-9a-f]{7,40}")
#: 前の記録と同じ System Release の ACTIVE の記録（ずれの確かめ）が、 前の記録と同じにする欄。
SAME_STATE_FIELDS = ("rollback_to", "config_commit", "artifacts", "model_sha256")
#: 出力にそのまま出す欄の名前（記録の決まった鍵）。 ほかは `<*>`（記録に書いた任意の名前を出さない。 #156）。
#: 製品の名前（`recipe_drift.products` の下の鍵）は出さない。
_SHOWN_KEYS = frozenset(
    {k for spec in (RELEASE_FIELDS, DEPLOYMENT_FIELDS) for sec, keys in spec.items()
     for k in ((sec,) if sec else ()) + keys}
    | set(DATASET_FIELDS) | set(PACKAGE_FIELDS) | set(DRIFT_FIELDS) | {DELIVERED} | set(DELIVERED_FIELDS)
    | {"record_id", "machine", "sequence", "supersedes", "status", "recorded_by", "role", "account",
       "observed", "deployed_release", "rollback_to", "rolled_back_from", "config_commit", "artifacts",
       "name", "version", "sha256", "model_sha256", "release_hash_matches_manifest", "operator",
       "product_package", "recipe_drift"})
#: 知らせの文で言う決まった形（**値は出さない**。 欄に道などを書いても、 出力に出さない）。
FORMS = {"release_id": "<案件の記号>-R<年>.<月 2 桁>.<番号>",
         "inspection.version": "<案件の記号>-M<年>.<月 2 桁>.<番号>",
         "dataset.training.id": "DS-<案件の記号>-v<番号>",
         "dataset.evaluation.id": "DS-<案件の記号>-eval-v<番号>"}


def _records(d: Path) -> list:
    """記録ファイル。 **README.md は記録ではない。**"""
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir()
                  if p.is_file() and p.suffix in (".yaml", ".yml"))


def _load(p: Path, errors: list, yaml):
    try:
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as e:                                  # noqa: BLE001
        errors.append(f"{p.name}: 読めません（{type(e).__name__}）")
        return None
    if not isinstance(d, dict):
        errors.append(f"{p.name}: 中身が辞書ではありません")
        return None
    return d


def _check_fields(name: str, data: dict, spec: dict, errors: list) -> None:
    for section, keys in spec.items():
        if section is None:
            for k in keys:
                if data.get(k) in (None, ""):
                    errors.append(f"{name}: {k} がありません")
            continue
        node = data.get(section)
        if not isinstance(node, dict):
            errors.append(f"{name}: {section} の節がありません")
            continue
        for k in keys:
            if node.get(k) in (None, ""):
                errors.append(f"{name}: {section}.{k} がありません")


def _is_version(v, known: tuple) -> bool:
    """形式の版（`schema_version`）が、 知っている版のどれかの整数か。 **真偽・小数・文字は受けない**（`True == 1`・
    `1.0 == 1` が成り立つので、 等しいかだけで照らすと `true`・`1.0` を版 1 として通す。 #230）。"""
    return isinstance(v, int) and not isinstance(v, bool) and v in known


#: 一番上の `schema_version` の鍵の行（字下げ・引用符・`?` の鍵を除く）。 `:` の前の空白も拾って 2 度書きに数え、 照らす行では
#: 断る（写しの道具の strict_line と同じ。 #305 の Reviewer B の MINOR 3）。 値の側は注釈を含む字のまま
_TOP_SCHEMA_LINE = re.compile(r"schema_version([ \t]*):(.*)")


def _literal_version(text: str, v) -> bool:
    """`schema_version` を、 YAML の読み（`_is_version` で照らした整数 `v`）に加えて字のままでも照らす: 一番上の
    `schema_version:` の行が 1 つだけで、 その値（注釈と空白を外した字）が版の数字そのもの（`str(v)`）か。

    YAML は `0x3`・`+3`・`03`・`3_`・`!!int 3` などを整数の 3 と読むが、 写しの道具（dev/make_venvs.py・
    deploy/bundle/install_venvs.py）は字のままの数字しか受けず、 これらで止まる。 記録の検査が受けて道具が止める
    食い違いを無くす（#276）。 同じ鍵を 2 度書いた（YAML は黙って後の値を読む）・流れの形・引用符や `?` の鍵で書いた
    ときも、 道具と同じく受けない。"""
    found = [m for line in text.splitlines() if (m := _TOP_SCHEMA_LINE.fullmatch(line))]
    if len(found) != 1 or found[0].group(1):
        return False
    value = found[0].group(2)
    if value.find(" #") >= 0:
        value = value[:value.find(" #")]
    return value.strip(" \t") == str(v)


#: 写しの道具（dev/make_venvs.py・deploy/bundle/install_venvs.py）の strict の読み方（strict_text・strict_line）と同じ形の
#: 鍵・値・断る字（#306。 変えるときは 3 つを揃える。 試験が、 道具がある Repository で、 1 行の照らしと、 下の
#: `_strict_problem` のファイル全体の決まり〔字下げのタブ・字下げした行・2 度書き・読み飛ばす行〕を並べて照らす。
#: #328）。 記録の検査は、 雛形から作る案件に dev/ が無いので、 道具を読み込まずに同じ形を持つ
_STRICT_KEY = re.compile(r"[a-z0-9_]+")
_STRICT_VALUE = re.compile(r"""(?:(?:"[A-Za-z0-9_./+~-]*"|'[A-Za-z0-9_./+~-]*'|[A-Za-z0-9_./+~-]+)(?: +#.*)?|#.*)?""")
_STRICT_CHARS = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f\\u2028\\u2029\\ufeff]")


def _strict_line(name: str, n: int, line: str, section: "str | None", heads: tuple) -> "str | None":
    """写しの道具の strict_line と同じ照らしの 1 行（空の行と注釈の行は除く）。 合わなければその理由、 合えば None。"""
    if line.rstrip(" ") in ("---", "...") or line.startswith(("--- ", "... ")):
        return f"{name} の {n} 行目: 文書の区切りの印（`---`・`...`）は書けません（1 つのファイルに 1 つの文書だけ）"
    if not line.startswith(" "):
        body = line
    elif line.startswith("  ") and line[2:3] not in (" ", "\t") and section is not None:
        body = line[2:]
    else:
        return f"{name} の {n} 行目: 字下げは 2 つの空白で書いてください（一番上の鍵の下の 1 段だけ）"
    key, sep, rest = body.partition(":")
    if not (sep and _STRICT_KEY.fullmatch(key)):
        return (f"{name} の {n} 行目: 鍵は字のまま（英小文字・数字・_ の後にすぐ `:`）で書いてください"
                "（引用符・`?`・タグ・アンカー・エスケープ・`:` の前の空白・`%` の指示を使わない）")
    value = rest.strip(" ")
    if (rest and not rest.startswith(" ")) or not _STRICT_VALUE.fullmatch(value):
        return (f"{name} の {n} 行目: 値は `:` の後に空白を置き、 1 行で、 字のまま（英数字と _ . / + ~ -）か同じ行で閉じた"
                "引用符で書いてください（流れの形・複数行・アンカー・タグを使わない）")
    if body is line and key in heads and value and not value.startswith("#"):
        return f"{name} の {n} 行目: {key} の節の見出しの行には、 値を書かないでください（注釈だけ）"
    return None


def _strict_problem(name: str, text: str, heads: tuple, nested: bool) -> "str | None":
    """`versions.yaml`（nested が真。 一番上の鍵と、 その下に 2 つの空白で字下げした 1 段）・`versions.dev.yaml`（nested が偽。
    一番上の鍵だけ）を、 写しの道具と同じ strict の読み方で照らす（#306。 #305 の Reviewer A・B の Backlog）。 合わなければ
    最初の理由、 合えば None。

    記録の検査は YAML の読み手で読むので、 字のままの照らしだけでは、 YAML では文字列の中になる行（複数行の引用符の値の
    中の `schema_version: 1` など）や、 YAML が同じ鍵と読む別の書き方（引用符の鍵）を見分けられず、 道具が止める
    ファイルを受けうる（古い形の 1 として、 選択を確かめずに受けるなど）。 道具と同じ行の形だけを受け、 同じ鍵の 2 度書き
    （YAML は黙って後の値を読む）も断って、 受ける形を道具と揃える。 照らすのは行の形と鍵の重なりだけで、 鍵と値の
    意味は YAML で読んだ中身で照らす（道具の版の照らしは、 道具ごとの決まり）。"""
    bad = _STRICT_CHARS.search(text)
    if bad:
        n = text.count("\n", 0, bad.start()) + 1
        return f"{name} の {n} 行目: 使えない字（U+{ord(bad.group()):04X}。 制御の字・行の区切りの字・BOM）があります"
    section = None
    keys: dict = {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip(" ") or line.lstrip(" ").startswith("#"):
            continue
        if not nested and line[0].isspace():
            return f"{name} の {n} 行目: 字下げした行は書けません（一番上の鍵と値だけ）"
        if "\t" in line[:len(line) - len(line.lstrip(" ")) + 1]:
            return f"{name} の {n} 行目: 字下げにタブがあります"
        why = _strict_line(name, n, line, section if nested else None, heads)
        if why:
            return why
        key = line.strip(" ").partition(":")[0]
        if not line.startswith(" "):
            if key in keys:
                return f"{name} に {key} が 2 つあります"
            section, keys[key] = key, set()
            continue
        if key in keys[section]:
            return f"{name} の {section} の節に {key} が 2 つあります"
        keys[section].add(key)
    return None


#: versions.yaml の節の見出しになる鍵（値を書かない行。 どの形の版の Core の鍵も、 段 6 で外した前の鍵も）
_VERSIONS_HEADS = tuple(dict.fromkeys([*VERSIONS_CORES, *(k for c in CORE_SETS.values() for k in c), *FORMER_KEYS]))

#: 撮像側の Core の製品の起動の土台（`mirumeai_gdm_inspection_engine/launch_base/cores.py` の `read_versions` の `_LINE`。
#: v0.19.0 と同じ字）が、 形の版 3 の versions.yaml の行（空白だけの行と注釈の行のほか）に求める形: 一番上の鍵か、 2 つの空白で
#: 字下げした 1 段。 鍵は英小文字か `_` で始まる。 値は**引用符で囲まない字のまま**で、 `:` の後の空白は 1 つ。 後ろには空白と
#: 注釈だけを置ける（行の終わりの空白は置けない）。 strict の読み方（`_strict_line`。 写しの道具と同じ）は、 同じ行で閉じた
#: 引用符の値・`:` の後の 2 つ以上の空白・行の終わりの空白も受けるが、 起動の土台は断り、 組を起こす前の照らしで初めて
#: 止まった（#538）。 起動の土台を緩めず、 この検査が同じ形を求める（開発の venv の道具の `--release` の `LAUNCH_LINE` と同じ
#: 字。 試験が比べる）。 起動の土台は形の版 3 のほかを断るので、 照らすのは形の版 3 だけ
_LAUNCH_LINE = re.compile(r"(?P<indent>(?:  )?)(?P<key>[a-z_][a-z0-9_]*):(?: (?P<value>[A-Za-z0-9_./+~-]+))?(?: +#.*)?")


def _launch_problem(name: str, text: str) -> "str | None":
    """形の版 3 の versions.yaml の行を、 撮像側の Core の起動の土台の読み方（`_LAUNCH_LINE`）で照らす。 読み飛ばす行は起動の
    土台と同じ（空白だけの行と、 前に ASCII の空白を置いてよい注釈の行）。 合わなければ最初の理由、 合えば None。"""
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip(" ").startswith("#"):
            continue
        if not _LAUNCH_LINE.fullmatch(line):
            return (f"{name} の {n} 行目: 撮像側の Core の起動の土台が読めない形です（値は引用符で囲まずに字のまま書き、"
                    " `:` の後の空白は 1 つにし、 行の終わりに空白を置かない。 起動の土台は、 組を起こす前の照らしで止まる。 #538）")
    return None


def _count(v, least: int) -> bool:
    """ファイルの数・大きさ（整数。 真偽は数として読まない）。"""
    return isinstance(v, int) and not isinstance(v, bool) and v >= least


def _sha256_ok(v) -> bool:
    """manifest の sha256（64 桁の小文字の 16 進。 数として読まれた値は、 先頭の 0 が消えうるので不可）。"""
    return isinstance(v, str) and bool(HEX64_RE.fullmatch(v))


def _same_code(name: str, label: str, value, rx, code, errors: list) -> None:
    """名前の形と、 案件の記号が System Release と同じか。"""
    if value in (None, ""):
        return                                  # 無いことは _check_fields が言う
    m = rx.fullmatch(str(value))
    if not m:
        errors.append(f"{name}: {label} が決まった形（{FORMS[label]}）ではありません")
    elif code and m.group(1) != code:
        errors.append(f"{name}: {label} の案件の記号が release_id と違います（別の案件の物を混ぜない）")


def _check_release_data(name: str, d: dict, errors: list) -> None:
    """採用したモデルと Dataset の版・数・大きさ・manifest の sha256（P1-07）。"""
    rid = d.get("release_id")
    m = RELEASE_ID_RE.fullmatch(str(rid or ""))
    if rid not in (None, "") and not m:
        # **形が違うと案件の記号を取り出せず、 下の照らしが黙って外れる。** そこで記録ごと止める
        errors.append(f"{name}: release_id が決まった形（{FORMS['release_id']}）ではありません"
                      "（案件の記号を照らせない）")
    code = m.group(1) if m else None
    ins = d.get("inspection")
    if isinstance(ins, dict):
        _same_code(name, "inspection.version", ins.get("version"), MODEL_VERSION_RE, code, errors)
        if ins.get("model_sha256") not in (None, "") and not _sha256_ok(ins.get("model_sha256")):
            errors.append(f"{name}: inspection.model_sha256 は 64 桁の小文字の 16 進を引用符で囲んで書いてください")
        for k, least in (("model_files", 1), ("model_bytes", 0)):
            if ins.get(k) not in (None, "") and not _count(ins.get(k), least):
                errors.append(f"{name}: inspection.{k} は {least} 以上の整数にしてください")
    ds = d.get("dataset")
    if not isinstance(ds, dict):
        return
    if "manifest_sha256" in ds:
        errors.append(f"{name}: dataset.manifest_sha256 は使いません（学習用・評価用のそれぞれに書く）")
    for k, rx in DATASET_ID_RE.items():
        node = ds.get(k)
        if node in (None, ""):
            continue
        if not isinstance(node, dict):
            errors.append(f"{name}: dataset.{k} は {'・'.join(DATASET_FIELDS)} を持つ形にしてください")
            continue
        for f in DATASET_FIELDS:
            if node.get(f) in (None, ""):
                errors.append(f"{name}: dataset.{k}.{f} がありません")
        _same_code(name, f"dataset.{k}.id", node.get("id"), rx, code, errors)
        for f, least in (("files", 1), ("bytes", 0)):
            if node.get(f) not in (None, "") and not _count(node.get(f), least):
                errors.append(f"{name}: dataset.{k}.{f} は {least} 以上の整数にしてください")
        if node.get("manifest_sha256") not in (None, "") and not _sha256_ok(node.get("manifest_sha256")):
            errors.append(f"{name}: dataset.{k}.manifest_sha256 は 64 桁の小文字の 16 進を引用符で囲んで書いてください")


def _package_of(release) -> "dict | None":
    """System Release の製品のパッケージ（無い・形の違う System Release は None）。"""
    pkg = release.get("product_package") if isinstance(release, dict) else None
    return pkg if isinstance(pkg, dict) else None


def _norm_name(name: str) -> str:
    """配布の名前を PEP 503 の形にそろえる（`My_Pkg` と `my-pkg` は同じ配布）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def _check_product_package(name: str, d: dict, new_form: bool, errors: list) -> None:
    """System Release の製品のパッケージ（#173）。 要るかは、 足した System Release で見る（`_check_added_releases`）。"""
    if "product_package" not in d:
        return
    pkg = d.get("product_package")
    if not new_form:
        errors.append(f"{name}: product_package は、新しい形（{CASE_FILE} がある Repository）の System Release にだけ書きます")
        return
    if not isinstance(pkg, dict):
        errors.append(f"{name}: product_package は {'・'.join(PACKAGE_FIELDS)} を持つ形にしてください")
        return
    if set(pkg) - set(PACKAGE_FIELDS):
        errors.append(f"{name}: product_package に決まりの外の鍵があります（書けるのは {'・'.join(PACKAGE_FIELDS)}）")
    n, v = pkg.get("name"), pkg.get("version")
    if not (isinstance(n, str) and PACKAGE_NAME_RE.fullmatch(n)):
        errors.append(f"{name}: product_package.name は配布の名前（英数字と . _ -）にしてください")
    if not (isinstance(v, str) and v.strip() == v and v):
        errors.append(f"{name}: product_package.version は版を引用符で囲んだ文字にしてください（数として読まれると 1.10 が 1.1 になる）")
    if not _sha256_ok(pkg.get("wheel_sha256")):
        errors.append(f"{name}: product_package.wheel_sha256 は wheel の 64 桁の小文字の 16 進を引用符で囲んで書いてください")
    # 組み立て器が使うレシピと機体の設定の commit。 ずれの確かめの compared_commit と同じ形で比べる
    ins = d.get("inspection")
    cc = ins.get("config_commit") if isinstance(ins, dict) else None
    if cc not in (None, "") and not (isinstance(cc, str) and SHA_RE.fullmatch(cc)):
        errors.append(f"{name}: 製品のパッケージのある System Release の inspection.config_commit は、"
                      "レシピと機体の設定の 40 桁の commit SHA にします")


def _check_delivered(name: str, d: dict, errors: list) -> None:
    """渡した納品書類（任意の節。 #502）。 形だけを照らし、 **値は出さない**（文書の名前に案件の言葉が入りうる）。

    節の無い記録は照らさない（今までどおり通す）。 前の形と新しい形のどちらの System Release にも書ける。
    """
    if DELIVERED not in d:
        return
    fields = "・".join(DELIVERED_FIELDS)
    docs = d.get(DELIVERED)
    if not (isinstance(docs, list) and docs):
        errors.append(f"{name}: {DELIVERED} は、渡した zip ごとに {fields} を持つ項目の並びにしてください"
                      "（渡した物が無ければ節を書かない）")
        return
    seen: set = set()
    for i, doc in enumerate(docs):
        at = f"{DELIVERED}[{i}]"
        if not isinstance(doc, dict):
            errors.append(f"{name}: {at} は {fields} を持つ形にしてください")
            continue
        if set(doc) - set(DELIVERED_FIELDS):
            errors.append(f"{name}: {at} に決まりの外の鍵があります（書けるのは {fields}。置き場の道は書かない）")
        n, v = doc.get("name"), doc.get("version")
        name_ok = isinstance(n, str) and bool(n) and n.strip() == n and not _DOC_NAME_BAD.search(n)
        if not name_ok:
            errors.append(f"{name}: {at}.name は文書の名前（1 行の文字。道の区切りの / と \\ を書かない）にしてください")
        if not _count(v, 1):
            errors.append(f"{name}: {at}.version は文書の版（第<版>版の数。1 以上の整数）にしてください")
        if not _sha256_ok(doc.get("zip_sha256")):
            errors.append(f"{name}: {at}.zip_sha256 は渡した zip の 64 桁の小文字の 16 進を引用符で囲んで書いてください")
        if name_ok and _count(v, 1):
            if (n, v) in seen:
                errors.append(f"{name}: {at} と同じ文書の名前と版の項目が、前にもあります（渡した版ごとに 1 つ）")
            seen.add((n, v))


def _check_drift(name: str, v, errors: list) -> None:
    """配置の記録のずれ（#173）。 **値は書かない**ので、 鍵の名前の形だけを受ける。 製品の名前と鍵の名前は出さない。"""
    if not (isinstance(v, dict) and set(v) == set(DRIFT_FIELDS)):
        errors.append(f"{name}: recipe_drift は {'・'.join(DRIFT_FIELDS)} だけを持つ形にします（ずれが無ければ products: {{}}）")
        return
    cc = v.get("compared_commit")
    if not (isinstance(cc, str) and SHA_RE.fullmatch(cc)):
        errors.append(f"{name}: recipe_drift.compared_commit は、比べたレシピの 40 桁の commit SHA にします")
    prods = v.get("products")
    if not isinstance(prods, dict):
        errors.append(f"{name}: recipe_drift.products は、ずれた製品ごとの鍵の名前の対応にします（ずれが無ければ {{}}）")
        return
    for p, keys in prods.items():
        if not isinstance(p, str) or _PRODUCT_BAD.search(p):
            errors.append(f"{name}: recipe_drift.products の製品の名前が、ファイルの名前にできる形ではありません")
        if not (isinstance(keys, list) and keys
                and all(isinstance(k, str) and DRIFT_KEY_RE.fullmatch(k) for k in keys)
                and len(set(keys)) == len(keys)):
            errors.append(f"{name}: recipe_drift.products.<*> は、ずれた鍵の名前（例 judge.threshold。値は書かない）の"
                          "重ならない並びにします（ずれの無い製品は書かない）")


def _dev_refs(name: str, node, errors: list, at: str = "") -> None:
    """System Release と配置の記録が、 開発の機体だけの設定を指していないか（#156）。

    鍵も値も見る。 **値は出さない**（どの欄かだけ。 決まった鍵のほかは `<*>`）。 当たった鍵の
    下は見ない（鍵が出力に出ないように）。
    """
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str) and _DEV_REF.search(k):
                errors.append(f"{name}: {at or '根'} の鍵が、開発の機体だけの設定"
                              "（dev/・MIRUME_DEV_CONFIG）を指しています（機体へ配る設定だけを指す）")
                continue
            shown = str(k) if k in _SHOWN_KEYS else "<*>"
            _dev_refs(name, v, errors, f"{at}.{shown}" if at else shown)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _dev_refs(name, v, errors, f"{at}[{i}]")
    elif isinstance(node, str) and _DEV_REF.search(node):
        errors.append(f"{name}: {at or '根'} が、開発の機体だけの設定"
                      "（dev/・MIRUME_DEV_CONFIG）を指しています（機体へ配る設定だけを指す）")


def _check_schema(name: str, data: dict, errors: list) -> None:
    v = data.get("schema_version")
    if v is not None and not _is_version(v, SCHEMA_VERSIONS):
        errors.append(
            f"{name}: schema_version の {v!r} は知らない形式です"
            f"（知っているのは {', '.join(map(str, SCHEMA_VERSIONS))}）")


def _git(root: str, *args: str) -> "str | None":
    r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


#: Core の記録（Product Release の後に Core の main へ置く。 タグの commit には、 その版の記録はまだ無い）
CORE_RECORD = "releases/{tag}.json"
#: Core の記録を読む写しの ref（Core の main。 無い写しでは HEAD）
CORE_RECORD_REFS = ("refs/remotes/origin/main", "HEAD")


def _verify_hashes(key: str, tag: str, commit: str, want: dict, root: str, errors: list) -> "str | None":
    """`versions.yaml` の Core の節に書いた配布物の hash を、 Core の記録 `releases/<tag>.json` の同じ名前の鍵と照らす
    （#246）。 記録は写しの Core の main（`origin/main`。 無ければ `HEAD`）から読む。 記録が無い・読めない・タグか
    commit が選択と違う・hash が違うときは止める。 hash を書いていない Core では記録を求めない（hash は任意）。
    全部が合ったときだけ、 読んだ ref を返す（止めたときは None）。"""
    ref = next((r for r in CORE_RECORD_REFS if _git(root, "rev-parse", "-q", "--verify", f"{r}^{{commit}}")), None)
    path = CORE_RECORD.format(tag=tag)
    text = _git(root, "show", f"{ref}:{path}") if ref else None
    if text is None:
        errors.append(f"versions.yaml: {key} に {'・'.join(want)} を書いたのに、 Core の写しの"
                      f" {ref or 'origin/main・HEAD'} に記録 {path} がありません（写しの main を取り直してから流してください）")
        return None
    try:
        rec = json.loads(text)
    except ValueError:
        rec = None
    if not isinstance(rec, dict):
        errors.append(f"versions.yaml: Core の写しの {ref} の記録 {path} を読めません")
        return None
    if rec.get("tag") != tag or rec.get("commit") != commit:
        errors.append(f"versions.yaml: Core の写しの {ref} の記録 {path} のタグか commit が、 {key} の選択と違います")
        return None
    bad = [h for h, v in want.items() if rec.get(h) != v]
    for h in bad:
        errors.append(f"versions.yaml: {key}.{h} が Core の記録 {path} の {h} と違います（記録から写す）")
    return None if bad else ref


def _locked_gdm(text: str) -> "tuple[object, bool]":
    """撮像側の lock の文から GDM の節を取る（新しい名前を先に、 無ければ前の名前。 `IA_LOCK_SECTIONS`）。

    返すのは (節, 食い違い)。 読めない・節が無いときの節は None（呼び手が「読めません」で止める）。 両方の名前の節が
    あって中身が違えば、 食い違いを真にする（どちらを信じるか決められない。 同じ中身なら通す）。
    """
    try:
        data = json.loads(text)
    except ValueError:
        return None, False
    if not isinstance(data, dict):
        return None, False
    found = [data[k] for k in IA_LOCK_SECTIONS if k in data]
    if not found:
        return None, False
    if any(f != found[0] for f in found[1:]):
        return None, True
    return found[0], False


def _verify_cores(chosen: dict, roots: dict, errors: list, hashes: "dict | None" = None) -> dict:
    """Core の写しで、 タグ・commit と、 PDM の行と撮像側の lock を照らす。 chosen と roots の鍵は Core の節の鍵
    （VERSIONS_CORES の鍵）。 hashes は Core の節の鍵 → `versions.yaml` に書いた配布物の hash（形の合う物だけ）で、
    タグと commit が合った Core について、 Core の記録と（GDM は、 撮像側の lock がその鍵を持つときは lock とも）照らす
    （#246）。 hash の照らしが全部合った Core の節の鍵 → 記録を読んだ ref を返す（知らせの行に使う。 止めた Core は入れない）。"""
    hashes = hashes or {}
    matched: dict = {}
    for key, (tag, commit) in chosen.items():
        root = roots[key]
        if _git(root, "cat-file", "-t", f"refs/tags/{tag}") != "tag":
            errors.append(f"versions.yaml: {key} の {tag} が Core の写しに注釈つきの"
                          "タグとしてありません（タグを取り直してから流してください）")
        elif _git(root, "rev-parse", f"refs/tags/{tag}^{{commit}}") != commit:
            errors.append(f"versions.yaml: {key}.commit が {tag} の指す commit と違います")
        elif hashes.get(key):
            ref = _verify_hashes(key, tag, commit, hashes[key], root, errors)
            if ref:
                matched[key] = ref
    ia = chosen.get("gdm_inspection_engine")
    if not ia:
        matched.pop("gdm_inspection", None)
        return matched
    # **組合せの正本は撮像側のタグの commit にある lock。** ここは写しなので、
    #   lock が無いタグでは組合せを確かめられない（前の名前 pdm.lock.json は読まない。 #281）
    text = _git(roots["gdm_inspection_engine"], "show", f"{ia[1]}:{IA_LOCK}")
    if text is None:
        errors.append(f"versions.yaml: 撮像側の {ia[0]} の commit に {IA_LOCK} が無く、"
                      "組合せを確かめられません")
        matched.pop("gdm_inspection", None)
        return matched
    lock, mixed = _locked_gdm(text)
    if mixed:
        errors.append(f"versions.yaml: 撮像側の {ia[0]} の {IA_LOCK} の GDM の節が、 新しい名前 "
                      f"{IA_LOCK_SECTIONS[0]} と前の名前 {IA_LOCK_SECTIONS[1]} で違います")
        matched.pop("gdm_inspection", None)
        return matched
    if not isinstance(lock, dict):
        errors.append(f"versions.yaml: 撮像側の {ia[0]} の {IA_LOCK} を読めません")
        matched.pop("gdm_inspection", None)
        return matched
    pdm = chosen.get("gdm_inspection")
    if pdm and (pdm[0] != lock.get("tag") or pdm[1] != lock.get("commit")):
        errors.append(f"versions.yaml: gdm_inspection の行が撮像側の {ia[0]} の {IA_LOCK}"
                      f"（{lock.get('tag')}）と違います")
        matched.pop("gdm_inspection", None)
        return matched
    # GDM の配布物の hash は、 組合せの正本の lock の同じ名前の鍵とも照らす（lock がその鍵を持つとき。 #246）
    if not pdm:
        return matched
    for h, v in (hashes.get("gdm_inspection") or {}).items():
        if h in lock and lock[h] != v:
            errors.append(f"versions.yaml: gdm_inspection.{h} が撮像側の {ia[0]} の {IA_LOCK} の {h} と違います")
            matched.pop("gdm_inspection", None)
    return matched


def _dev_cores(p: Path, yaml) -> dict:
    """versions.dev.yaml（p）が受ける Core の鍵。 同じ dir の versions.yaml が schema 4 で、 知っている組（core_set）を書いて
    いればその組の鍵、 そのほか（versions.yaml が無い・読めない・schema 3）は外観検査の組の鍵（VERSIONS_CORES。 #351。
    versions.yaml の形の誤りは、 その検査が知らせる）。"""
    v = p.parent / VERSIONS_REF
    try:
        d = yaml.safe_load(v.read_text(encoding="utf-8")) if v.is_file() else None
    except (OSError, ValueError, yaml.YAMLError):
        d = None
    core_set = d.get("core_set") if isinstance(d, dict) else None
    if isinstance(d, dict) and _is_version(d.get("schema_version"), (4,)) and isinstance(core_set, str) and core_set in CORE_SETS:
        return CORE_SETS[core_set]
    return VERSIONS_CORES


def _check_versions_dev(p: Path, errors: list, notes: list, yaml) -> "dict | None":
    """開発中の固定。 Core ごとの 40 桁の commit だけを持つ（#153）。 受ける Core の鍵は、 同じ dir の versions.yaml の組で
    決める（_dev_cores。 #351）。 読んだ中身を返す（読めなければ None）。 撮像側の Core の起動の土台が、 この決まりを写して
    自分で読む（頭の説明の `--dev-pin` の段落。 変えるときは、 撮像側の読み手と凍らせた答えを直す Pull Request も出す）。"""
    cores_ok = _dev_cores(p, yaml)
    d = _load(p, errors, yaml)
    if d is None:
        return None
    if not _is_version(d.get("schema_version"), VERSIONS_DEV_SCHEMAS):
        errors.append(f"{VERSIONS_DEV}: schema_version は"
                      f" {', '.join(map(str, VERSIONS_DEV_SCHEMAS))} です")
    elif not _literal_version(p.read_text(encoding="utf-8"), d["schema_version"]):
        errors.append(f"{VERSIONS_DEV}: schema_version は、 一番上の行に 1 度だけ、 字のままの {d['schema_version']} で"
                      f"書きます（YAML が同じ数と読む別の書き方〔0x1・+1・!!int など〕は、 開発の venv の道具が読みません。 #276）")
    else:
        why = _strict_problem(VERSIONS_DEV, p.read_text(encoding="utf-8"), (), nested=False)
        if why:
            errors.append(f"{why}（開発の venv の道具と同じ読み方で読めないので受けません。 #306）")
    unknown = sorted(str(k) for k in d if k not in ("schema_version", *cores_ok))
    if unknown:
        # 段 6 で替えた前の鍵は受けない（黙って読み飛ばすと、 起動の道具が versions.yaml の版に落ちる。 #281）。 versions.yaml
        # の組の鍵でない Core の鍵も受けない（#351）
        others = sorted(k for k in unknown if any(k in c for c in CORE_SETS.values()))
        hint = f"（{'・'.join(others)} は versions.yaml の Core の組の鍵ではありません）" if others else ""
        errors.append(f"{VERSIONS_DEV}: Core の commit のほかの項目があります（{', '.join(unknown)}）{hint}"
                      f"{_former_keys_hint(unknown)}")
    cores = [k for k in cores_ok if k in d]
    if not cores:
        errors.append(f"{VERSIONS_DEV}: Core の commit がありません")
    for key in cores:
        if not (isinstance(d[key], str) and SHA_RE.fullmatch(d[key])):
            errors.append(f"{VERSIONS_DEV}: {key} は 40 桁の commit SHA にします")
    notes.append(f"{VERSIONS_DEV}: 開発中の固定（System Release と配置には使えません）")
    return d


def _former_keys_hint(keys: list) -> str:
    """前の Core の鍵（FORMER_KEYS）を書いたときに添える文（無ければ空）。"""
    if not any(k in FORMER_KEYS for k in keys):
        return ""
    return ("。 前の鍵 " + "・".join(FORMER_KEYS) + " は段 6 で外しました（Core の鍵は "
            + "・".join(VERSIONS_CORES) + "）")


def _check_versions(p: Path, errors: list, notes: list, yaml) -> None:
    d = _load(p, errors, yaml)
    if d is None:
        return
    v = d.get("schema_version")
    if _is_version(v, VERSIONS_SCHEMAS) and not _literal_version(p.read_text(encoding="utf-8"), v):
        # 古い形の 1 も同じ（別の書き方の 1 を、 選択を確かめない古い形として通さない。 #230・#276）
        errors.append(f"versions.yaml: schema_version は、 一番上の行に 1 度だけ、 字のままの {v} で書きます"
                      f"（YAML が同じ数と読む別の書き方〔0x{v}・+{v}・!!int など〕は、 写しの道具が読みません。 #276）")
        return
    # 行の形を、 写しの道具と同じ strict の読み方で照らす（古い形の 1 も。 YAML では文字列の中の行で字のままの照らしを
    # 通し、 選択を確かめない古い形として受けない。 #306）
    why = _strict_problem("versions.yaml", p.read_text(encoding="utf-8"), _VERSIONS_HEADS, nested=True)
    if why:
        errors.append(f"{why}（写しの道具と同じ読み方で読めないので受けません。 #306）")
        return
    if _is_version(v, (1,)):
        notes.append("versions.yaml: schema_version 1（古い形。 Core の選択は確かめない）")
        return
    if not _is_version(v, VERSIONS_SCHEMAS):
        hint = ("。 schema 2（前の鍵 " + "・".join(FORMER_KEYS) + "）は段 6 で外しました（schema 3 の鍵 "
                + "・".join(VERSIONS_CORES) + " で書く）") if _is_version(v, (2,)) else ""
        errors.append(f"versions.yaml: schema_version の {v!r} は知らない形式です"
                      f"（知っているのは {', '.join(map(str, VERSIONS_SCHEMAS))}）{hint}")
        return
    if _is_version(v, (3,)):
        # 起動の土台が読む形の版 3 は、 起動の土台の行の形も求める（strict の読み方より狭い。 #538）。 YAML の読みは strict の
        # 照らしを通って道具と同じなので、 ほかの照らしは続けて、 直す所をまとめて出す
        why = _launch_problem("versions.yaml", p.read_text(encoding="utf-8"))
        if why:
            errors.append(why)
    cores, top = VERSIONS_CORES, ("schema_version",)
    if _is_version(v, (4,)):
        core_set = d.get("core_set")
        if not (isinstance(core_set, str) and core_set in CORE_SETS):
            errors.append(f"versions.yaml: schema 4 は core_set に Core の組（{' / '.join(CORE_SETS)}）を書きます")
            return
        cores, top = CORE_SETS[core_set], ("schema_version", "core_set")
    elif "core_set" in d:
        errors.append("versions.yaml: core_set は schema 4 だけに書きます")
    extra = sorted(str(k) for k in d if k not in (*top, *cores))
    if extra:
        others = sorted(k for k in extra if any(k in c for c in CORE_SETS.values()))
        hint = (f"（{'・'.join(others)} はこの Core の組の節ではありません）" if others else "")
        errors.append(f"versions.yaml: 選択のほかの項目があります（{', '.join(extra)}）。"
                      f" 配置・検証・移行の経緯は書きません{hint}{_former_keys_hint(extra)}")
    chosen, chosen_hashes = {}, {}
    for key, repo in cores.items():
        node = d.get(key)
        if node is None and key in OPTIONAL_CORES and key not in d:
            notes.append(f"versions.yaml: {key} の節がありません（未選択として読みます。 選ぶときは節を足す。 #351）")
            continue
        if not isinstance(node, dict):
            errors.append(f"versions.yaml: {key} の節がありません")
            continue
        unknown = sorted(str(k) for k in node if k not in ("repository", "tag", "commit", *VERSIONS_HASHES))
        if unknown:
            errors.append(f"versions.yaml: {key} に知らない項目があります（{', '.join(unknown)}）")
        if node.get("repository") != repo:
            errors.append(f"versions.yaml: {key}.repository は {repo} です")
        tag, commit = node.get("tag"), node.get("commit")
        hashes = [h for h in VERSIONS_HASHES if h in node]
        for h in hashes:
            if not _sha256_ok(node[h]):
                errors.append(f"versions.yaml: {key}.{h} は 64 桁の小文字の 16 進の sha256 にします")
        if tag is None and commit is None:
            if hashes:
                errors.append(f"versions.yaml: 未選択の {key} に {'・'.join(hashes)} は書けません"
                              "（選んだ Core の配布物の hash だけを書く）")
            continue                                     # 未選択
        # **片方だけ・形の違う値を黙って受け付けない。**
        if not (isinstance(tag, str) and TAG_RE.fullmatch(tag)):
            errors.append(f"versions.yaml: {key}.tag は Product Release のタグ（vX.Y.Z）に"
                          "します（未選択なら tag と commit の両方を null）")
        elif not (isinstance(commit, str) and SHA_RE.fullmatch(commit)):
            errors.append(f"versions.yaml: {key}.commit は 40 桁の commit SHA にします"
                          "（未選択なら tag と commit の両方を null）")
        else:
            chosen[key] = (tag, commit)
            chosen_hashes[key] = {h: node[h] for h in hashes if _sha256_ok(node[h])}
            # 約束の配布物の在る版は、 束の SHA256SUMS の sha256 が要る（照らしの錨。 #648 の決定 58-4-a）
            if (key in CONTRACT_KEYS and tuple(int(x) for x in tag[1:].split(".")) >= CONTRACT_SINCE
                    and "sha256sums_sha256" not in node):
                errors.append(f"versions.yaml: {key} の {tag} は約束の配布物の在る版"
                              f"（v{'.'.join(map(str, CONTRACT_SINCE))} から）なので、 sha256sums_sha256（Product Release の"
                              f"束の SHA256SUMS の sha256。 Core の記録 releases/{tag}.json から写す）を書きます（正本の検査が、"
                              " 製品の試験に入れる約束の配布物をこの値から照らす。 #648）")
    for key, first in NEEDS_CORE.items():
        if key in chosen and first not in chosen:
            errors.append(f"versions.yaml: {first} を選ばずに {key} だけを選べません（{key} は {first} 無しで動きません。 #351）")
    if "gdm_inspection" in chosen and "gdm_inspection_engine" not in chosen:
        errors.append("versions.yaml: 撮像側を選ばずに PDM だけを選べません"
                      f"（PDM は撮像側のタグの {IA_LOCK} に従います）")
    if not chosen:
        notes.append("versions.yaml: 未選択")
        return
    names = "・".join(f"{k} {t}" for k, (t, _) in chosen.items())
    # 撮像側の lock は外観検査の組だけ（マシンビジョンの組に lock は無い。 #317）
    what = "タグ・commit・lock" if "gdm_inspection_engine" in chosen else "タグ・commit"
    # 段 6 で替えた前の変数の名前で Core の写しを渡したら、 黙って照らさずに進めない（#281）
    former = [n for n in FORMER_CORE_ROOT_ENV if os.environ.get(n)]
    if former:
        errors.append(f"versions.yaml: Core の写しを前の名前の変数（{'・'.join(former)}）で渡しています。 段 6 で"
                      f" {'・'.join(CORE_ROOT_ENV.values())} に替えました（前の名前の変数は読みません）")
        return
    roots = {k: os.environ.get(CORE_ROOT_ENV[k], "") for k in chosen}
    if not all(roots.values()):
        notes.append(f"versions.yaml: {names}（{what} は Core の写しを"
                     f" {'・'.join(CORE_ROOT_ENV[k] for k in chosen)} に渡したときだけ照らす）")
        return
    before = len(errors)
    matched = _verify_cores(chosen, roots, errors, chosen_hashes)
    if len(errors) == before:
        # 照らして合ったときだけ言う（lock を読めない・タグが無いときに「照らした」と言わない。 #272）
        notes.append(f"versions.yaml: {names}（{what} を Core の写しで照らした）")
    # hash は照らして合った Core だけを出す（止めた Core は出さない）。 記録を読んだ ref も出す（HEAD を読んだかが見える。 #246）
    for k, ref in matched.items():
        notes.append(f"versions.yaml: {k} の配布物の hash（{'・'.join(chosen_hashes[k])}）を Core の記録（{ref}）と照らした（#246）")


def _person(name: str, d: dict, key: str, errors: list) -> None:
    v = d.get(key)
    if not (isinstance(v, dict) and v.get("role") and v.get("account")):
        errors.append(f"{name}: {key} に role と account を書きます（人）")


def _earlier(rid, machine: str, seq: int, by_id: dict) -> bool:
    """同じ機体の、 前の記録の ID か。"""
    m = RECORD_ID_RE.fullmatch(str(rid)) if rid else None
    return bool(m) and m.group(1) == machine and int(m.group(2)) < seq and rid in by_id


def _latest(by_id: dict) -> dict:
    """機体の記号 → その機体の一番新しい記録（**今の状態は、 通し番号が一番大きい記録**）。"""
    out: dict = {}
    for d in by_id.values():
        m = d.get("machine")
        if m not in out or d.get("sequence", 0) > out[m].get("sequence", 0):
            out[m] = d
    return out


def _check_deployments_v2(recs: list, known_ids: set, errors: list, notes: list,
                          releases: "dict | None" = None) -> dict:
    """配置の記録 schema 2。 機体ごとの並びを確かめ、 記録の ID → 中身を返す。

    `releases` は System Release の ID → 中身。 製品のパッケージのある System Release を配った記録の、
    ずれ（`recipe_drift`）と wheel を照らすのに使う（#173）。
    """
    releases = releases or {}
    by_id, by_machine = {}, {}
    for p, d in recs:
        name = p.name
        m, seq = d.get("machine"), d.get("sequence")
        if not (isinstance(m, str) and MACHINE_RE.fullmatch(m)):
            errors.append(f"{name}: machine は中立の機体の記号（例 M01。 英大文字で始まる英大文字と数字の 2〜8 字）にします")
            continue
        if not (isinstance(seq, int) and not isinstance(seq, bool) and seq >= 1):
            errors.append(f"{name}: sequence は 1 から数える整数にします")
            continue
        rid = f"{m}-{seq:04d}"
        if d.get("record_id") != rid:
            errors.append(f"{name}: record_id は {rid}（machine と sequence から決まる）にします")
            continue
        if p.stem != rid:
            errors.append(f"{name}: ファイル名は record_id と同じ {rid}.yaml にします")
        want = None if seq == 1 else f"{m}-{seq - 1:04d}"
        if d.get("supersedes") != want:
            errors.append(f"{name}: supersedes は {want or 'null（その機体の最初の記録）'} にします")
        if d.get("status") not in DEPLOY_STATUSES:
            errors.append(f"{name}: status は {' / '.join(DEPLOY_STATUSES)} のどれかにします")
        _person(name, d, "recorded_by", errors)
        for k in ("smoke_test", "verified"):
            if k in d:
                errors.append(f"{name}: schema 2 の配置の記録に {k} は書きません（結果は validation/ の検証の記録にだけ書く）")
        by_id[rid] = d
        by_machine.setdefault(m, []).append(seq)
    # **今の状態は機体ごとに sequence が一番大きい記録。** 抜けがあると、 どれが今か分からない
    for m, seqs in sorted(by_machine.items()):
        if sorted(seqs) != list(range(1, len(seqs) + 1)):
            errors.append(f"deployment/: 機体 {m} の記録の通し番号に抜けがあります（1 から {max(seqs)} までのうち {len(seqs)} 件）")
    for rid, d in sorted(by_id.items()):
        name, st, m, seq = f"{rid}.yaml", d.get("status"), d.get("machine"), d.get("sequence")
        rb = d.get("rolled_back_from")
        if rb is not None and not _earlier(rb, m, seq, by_id):
            errors.append(f"{name}: rolled_back_from は同じ機体の前の記録の ID にします")
        if st == "LEGACY":
            if not (isinstance(d.get("observed"), dict) and d.get("observed")):
                errors.append(f"{name}: LEGACY の記録には observed（棚卸しで見た状態）を書きます")
        elif st == "ACTIVE":
            rel = d.get("deployed_release")
            if not rel or str(rel) not in known_ids:
                errors.append(f"{name}: deployed_release が release/ にありません")
            # **戻せる先を必ず書く。** LEGACY の状態へ戻すときも、 その記録を指す
            if not _earlier(d.get("rollback_to"), m, seq, by_id):
                errors.append(f"{name}: rollback_to は同じ機体の前の記録の ID にします（戻せる先）")
            cc = d.get("config_commit")
            if not (isinstance(cc, str) and SHA_RE.fullmatch(cc)):
                errors.append(f"{name}: config_commit は 40 桁の commit SHA にします")
            arts = d.get("artifacts")
            if not (isinstance(arts, list) and arts and all(
                    isinstance(a, dict) and a.get("name") and a.get("version") not in (None, "")
                    and isinstance(a.get("sha256"), str) and HEX64_RE.fullmatch(a["sha256"]) for a in arts)):
                errors.append(f"{name}: artifacts は name・version・sha256（64 桁）の並びにします")
            ms = d.get("model_sha256")
            if not (isinstance(ms, str) and HEX64_RE.fullmatch(ms)):
                errors.append(f"{name}: model_sha256 は 64 桁の sha256 にします")
            pkg = _package_of(releases.get(str(rel))) if rel else None
            if pkg is not None:
                # **前の記録と同じ System Release のまま書いた記録（ずれの確かめ）は、 配置を変えない。**
                #   戻せる先が今の状態を指したり、 配った物が黙って変わったりしないように、 前の記録と同じにする
                #   （前の形の記録には当てない。 前の形の扱いは変えない）
                prev = by_id.get(f"{m}-{seq - 1:04d}")
                if (isinstance(prev, dict) and prev.get("status") == "ACTIVE"
                        and prev.get("deployed_release") == rel and rb is None):
                    for k in SAME_STATE_FIELDS:
                        if d.get(k) != prev.get(k):
                            errors.append(f"{name}: 前の記録と同じ System Release の記録（ずれの確かめ）は、{k} を前の"
                                          "記録と同じにします（配置を変えたときは、配った記録として書く）")
                # **戻した記録は、 戻す前と違う System Release を配る。** 同じ System Release への「戻し」で、
                #   ずれの確かめの照らし（配置を変えない）を逃れない
                if rb is not None and rb != f"{m}-{seq - 1:04d}":
                    errors.append(f"{name}: 製品のパッケージのある System Release を配って戻した記録の rolled_back_from は、"
                                  "前の記録（supersedes）にします（今の状態から戻す）")
                before = by_id.get(str(rb)) if rb is not None else None
                if isinstance(before, dict) and before.get("deployed_release") == rel:
                    errors.append(f"{name}: 戻した記録（rolled_back_from）は、戻す前の記録と違う System Release を配ります"
                                  "（同じ System Release なら、ずれの確かめとして書く）")
                # 製品のパッケージのある System Release を配った記録は、 組み立て器が見たずれと、 その wheel を持つ
                if "recipe_drift" not in d:
                    errors.append(f"{name}: 製品のパッケージのある System Release を配った記録には recipe_drift を書きます"
                                  "（ずれが無ければ products: {}）")
                else:
                    _check_drift(name, d.get("recipe_drift"), errors)
                want = (_norm_name(str(pkg.get("name", ""))), str(pkg.get("version", "")), pkg.get("wheel_sha256"))
                if isinstance(arts, list) and not any(
                        isinstance(a, dict) and (_norm_name(str(a.get("name", ""))), str(a.get("version", "")),
                                                 a.get("sha256")) == want for a in arts):
                    errors.append(f"{name}: artifacts に、配った System Release の製品のパッケージの wheel"
                                  "（product_package の name・version・wheel_sha256）がありません")
                continue
            if not rel or str(rel) not in known_ids:
                continue                            # 配った System Release が無いことは、 上で言った
        if "recipe_drift" in d:
            errors.append(f"{name}: recipe_drift は、製品のパッケージのある System Release を配った ACTIVE の記録にだけ書きます")
    if any("recipe_drift" in d for d in by_id.values()):
        latest = _latest(by_id)
        drifted = sorted(m for m, d in latest.items() if d.get("status") == "ACTIVE"
                         and isinstance(d.get("recipe_drift"), dict) and d["recipe_drift"].get("products"))
        notes.append(f"ずれ（recipe_drift）: 一番新しい記録にずれが残る機体 {len(drifted)} 台"
                     + (f"（{'・'.join(drifted)}）" if drifted else ""))
    if by_machine:
        latest = [by_id.get(f"{m}-{max(s):04d}") or {} for m, s in sorted(by_machine.items())]
        notes.append(f"配置の記録（schema 2）: 機体 {len(latest)} 台・今の状態 " + "・".join(
            f"{s} {sum(1 for d in latest if d.get('status') == s)}" for s in DEPLOY_STATUSES))
    return by_id


def _vr_order(vid: str) -> tuple:
    _, _, year, seq = vid.split("-")
    return int(year), int(seq)


def _check_verifications(recs: list, root: Path, known_ids: set, deployments: dict,
                         errors: list, notes: list) -> None:
    """検証の記録。 結果は検証の記録にだけ書き、 状態は対象 × 手順の ID ごとに一番新しい記録で決まる。"""
    by_id = {}
    for p, d in recs:
        name = p.name
        vid = d.get("verification_id")
        if not (isinstance(vid, str) and VR_ID_RE.fullmatch(vid)):
            errors.append(f"{name}: verification_id は VR-<案件の記号>-<年 4 桁>-<連番 3 桁> にします")
            continue
        if p.stem != vid:
            errors.append(f"{name}: ファイル名は verification_id と同じ {vid}.yaml にします")
        if not _is_version(d.get("schema_version"), (1,)):
            errors.append(f"{name}: schema_version は 1 にします")
            continue
        scope, tgt, key = d.get("scope"), d.get("target"), None
        if scope not in VR_SCOPES:
            errors.append(f"{name}: scope は {' / '.join(VR_SCOPES)} のどれかにします")
        elif not isinstance(tgt, dict):
            errors.append(f"{name}: target の節がありません")
        elif scope == "deployment":
            dep = tgt.get("deployment")
            if dep not in deployments:
                errors.append(f"{name}: target.deployment が deployment/ の schema 2 の記録にありません")
            elif d.get("machine") != deployments[dep].get("machine"):
                errors.append(f"{name}: machine が配置の記録の機体と違います")
            else:
                key = f"deployment:{dep}"
        elif scope == "system":
            sr = tgt.get("system_release")
            if not sr or str(sr) not in known_ids:
                errors.append(f"{name}: target.system_release が release/ にありません")
            else:
                key = f"system:{sr}"
        else:
            pr = tgt.get("product")
            if not (isinstance(pr, dict) and pr.get("name") and isinstance(pr.get("tag"), str)
                    and TAG_RE.fullmatch(pr["tag"]) and isinstance(pr.get("commit"), str)
                    and SHA_RE.fullmatch(pr["commit"])):
                errors.append(f"{name}: target.product に name・tag（vX.Y.Z）・commit（40 桁）を書きます")
            else:
                key = f"product:{pr['name']}@{pr['tag']}"
        proto = d.get("protocol")
        if not (isinstance(proto, dict) and proto.get("id") and proto.get("version") not in (None, "")):
            errors.append(f"{name}: protocol に id と version を書きます（手順は validation/protocols/）")
            key = None
        if d.get("environment") not in VR_ENVIRONMENTS:
            errors.append(f"{name}: environment は {' / '.join(VR_ENVIRONMENTS)} のどれかにします")
        dt = d.get("date")
        if not (isinstance(dt, datetime.date) or (isinstance(dt, str) and DATE_RE.fullmatch(dt))):
            errors.append(f"{name}: date は YYYY-MM-DD にします")
        _person(name, d, "verifier", errors)
        res, cases = d.get("result"), d.get("cases")
        if res not in VR_RESULTS:
            errors.append(f"{name}: result は {' / '.join(VR_RESULTS)} のどれかにします")
        if not (isinstance(cases, list) and cases and all(
                isinstance(c, dict) and c.get("id") and c.get("result") in VR_RESULTS for c in cases)):
            errors.append(f"{name}: cases は id と result（{' / '.join(VR_RESULTS)}）の並びにします")
        elif res in VR_RESULTS:
            # **項目と全体の結果を食い違わせない。** 「たぶん大丈夫」を通さない
            rs = {c["result"] for c in cases}
            want = "FAIL" if "FAIL" in rs else ("PARTIAL" if "PARTIAL" in rs else "PASS")
            if res != want:
                errors.append(f"{name}: result が項目の結果と合いません（項目からは {want}）")
        ev = d.get("evidence")
        if not isinstance(ev, list):
            errors.append(f"{name}: evidence は並びにします（無ければ []）")
        else:
            for e in ev:
                ok = False
                if isinstance(e, dict) and e.get("type") == "file" and isinstance(e.get("path"), str):
                    pp = PurePosixPath(e["path"])
                    ok = not pp.is_absolute() and ".." not in pp.parts and (root / e["path"]).is_file()
                elif isinstance(e, dict) and e.get("type") == "storage":
                    ok = bool(e.get("id")) and isinstance(e.get("sha256"), str) and bool(HEX64_RE.fullmatch(e["sha256"]))
                if not ok:
                    errors.append(f"{name}: evidence は type: file（この Repository の中にあるファイルの道）か"
                                  " type: storage（id と 64 桁の sha256）にします")
                    break
        if key:
            by_id[vid] = (key, str(proto["id"]), d.get("supersedes"), res)
    # **supersedes は、 同じ対象と手順の ID の、 前の番号の記録だけ。** 枝分かれを許さない
    replaced = {}
    for vid, (key, pid, sup, _) in sorted(by_id.items()):
        if sup is None:
            continue
        if not (isinstance(sup, str) and sup in by_id and by_id[sup][:2] == (key, pid)
                and _vr_order(sup) < _vr_order(vid)):
            errors.append(f"{vid}.yaml: supersedes は同じ対象と手順の ID の、 前の番号の検証の記録にします")
        elif sup in replaced:
            errors.append(f"{vid}.yaml: {sup} を置き換える記録が 2 つあります（{replaced[sup]} と）")
        else:
            replaced[sup] = vid
    heads = {}
    for vid, (key, pid, _, _) in sorted(by_id.items()):
        if vid in replaced:
            continue
        if (key, pid) in heads:
            errors.append(f"{vid}.yaml: 同じ対象と手順の ID に、 置き換えられていない記録が 2 つあります（{heads[(key, pid)]} と）")
        heads[(key, pid)] = vid
    if heads:
        states = [{"PASS": "VERIFIED", "FAIL": "FAILED"}.get(by_id[v][3], "NOT VERIFIED") for v in heads.values()]
        notes.append(f"検証の記録: 対象 × 手順 {len(heads)} 組・" + "・".join(
            f"{s} {states.count(s)}" for s in ("VERIFIED", "FAILED", "NOT VERIFIED")))


def _base_tree(root: Path, base: str) -> "dict | None":
    """基準の commit にあった `release/`・`deployment/` の直下のファイル（名前 → blob の id）。 読めなければ None。

    **PR の中身を実行しない。** 読むのは git の中の基準の木だけ（`ls-tree`）。
    """
    try:
        ok = subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{base}^{{commit}}"],
                            capture_output=True)
        if ok.returncode != 0:
            return None
        r = subprocess.run(["git", "-C", str(root), "ls-tree", "-z", f"{base}^{{commit}}",
                            "--", "release/", "deployment/"], capture_output=True)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    out: dict = {"release": {}, "deployment": {}}
    for ent in r.stdout.split(b"\0"):
        meta, _, path = ent.partition(b"\t")
        parts = meta.split()
        p = PurePosixPath(path.decode("utf-8", "surrogateescape"))
        if len(parts) == 3 and parts[1] == b"blob" and len(p.parts) == 2 and p.parts[0] in out:
            out[p.parts[0]][p.name] = parts[2].decode("ascii")
    return out


def _blob_id(data: bytes, like: str) -> str:
    """git の blob の id（基準の id と同じ hash の形で。 sha1 は 40 桁、 sha256 は 64 桁）。"""
    h = hashlib.sha256() if len(like) == 64 else hashlib.sha1()  # noqa: S324  git の object の id
    h.update(b"blob %d\0" % len(data) + data)
    return h.hexdigest()


def _base_blob(root: Path, oid: str) -> "bytes | None":
    try:
        r = subprocess.run(["git", "-C", str(root), "cat-file", "blob", oid], capture_output=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def _release_key(d) -> tuple:
    """ずれの照らしが頼る System Release の欄（製品のパッケージと、 レシピと機体の設定の commit）。"""
    if not isinstance(d, dict):
        return (None, None)
    ins = d.get("inspection")
    return (json.dumps(d.get("product_package"), sort_keys=True, default=str),
            ins.get("config_commit") if isinstance(ins, dict) else None)


def _check_against_base(root: Path, tree: dict, rel_by_file: dict, dep_by_name: dict,
                        releases: dict, by_id: dict, errors: list, notes: list, yaml) -> None:
    """基準の commit と比べる照らし（新しい形。 #173）。

    - **配置の記録は足すだけ**: 基準にあった記録を書き換えない・消さない（ずれの記録を書き換えて逃れない）
    - **足した記録の製品の名前**: `recipe_drift.products` の製品は、 この案件のレシピ（`recipes/products/`）の製品
    - **足した・書き換えた System Release**: 製品のパッケージか、 レシピと機体の設定の commit を変えた System Release も、
      足した物と同じに照らす（まだ配っていない System Release を作り直して逃れない）。 System Release は名前（拡張子を
      除く）で見分ける。 基準の配置の記録が配った System Release のこの 2 つは変えない
    - **System Release を足す・書き換える Pull Request に足せる配置の記録**は、 その System Release を配った記録だけ
      （例外の配置の手順 4）。 ずれの確かめや、 機体の状態を変える記録（RETIRED など）は、 前の Pull Request で入れる
      （人が確かめていない記録で、 機体を照らしから外さない）
    """
    dep_dir, base_deps = root / "deployment", tree["deployment"]
    for name, oid in sorted(base_deps.items()):
        if PurePosixPath(name).suffix not in (".yaml", ".yml"):
            continue
        p = dep_dir / name
        if p.is_symlink() or not p.is_file() or _blob_id(p.read_bytes(), oid) != oid:
            errors.append(f"deployment/{name}: 配置の記録は足すだけです（基準にあった記録を書き換えた・消した。"
                          "新しい出来事は新しい記録にする）")
    # 基準の配置の記録（書き換えていれば上で断った）が配った System Release
    base_deployed = {str(d.get("deployed_release")) for n, d in dep_by_name.items()
                     if n in base_deps and d.get("deployed_release")}
    added_deps = [(n, d) for n, d in sorted(dep_by_name.items()) if n not in base_deps]
    pdir = root / "recipes" / "products"
    products = {p.stem for p in pdir.iterdir() if p.suffix == ".yaml"} if pdir.is_dir() else set()
    for n, d in added_deps:
        drift = d.get("recipe_drift")
        if not isinstance(drift, dict) or not isinstance(drift.get("products"), dict):
            continue
        if any(str(x) not in products for x in drift["products"]):
            errors.append(f"{n}: recipe_drift.products に、この案件のレシピ（recipes/products/）に無い製品の名前が"
                          "あります（名前は出しません）")
    base_rel = {PurePosixPath(n).stem: (n, oid) for n, oid in tree["release"].items()
                if PurePosixPath(n).suffix in (".yaml", ".yml")}
    changed = []
    for name, d in sorted(rel_by_file.items()):
        stem = PurePosixPath(name).stem
        hit = base_rel.get(stem)
        if hit is None:
            changed.append((name, d))
            continue
        bname, oid = hit
        if bname == name and _blob_id((root / "release" / name).read_bytes(), oid) == oid:
            continue
        old_raw = _base_blob(root, oid)
        try:
            old = yaml.safe_load(old_raw.decode("utf-8")) if old_raw is not None else None
        except Exception:                                   # noqa: BLE001  読めない基準は、 変えた物として照らす
            old = None
        if _release_key(old) == _release_key(d):
            continue
        if stem in base_deployed or str(d.get("release_id")) in base_deployed:
            errors.append(f"{name}: 配置に使った System Release の product_package・inspection.config_commit は"
                          "変えません（変えるなら新しい System Release を作る）")
        changed.append((name, d))
    if changed:
        ids = {str(d.get("release_id")) for _, d in changed}
        for n, d in added_deps:
            if not (_is_version(d.get("schema_version"), (2,)) and d.get("status") == "ACTIVE"
                    and str(d.get("deployed_release")) in ids):
                errors.append(f"{n}: System Release を足す・書き換える Pull Request に足せる配置の記録は、その System Release を"
                              "配った記録だけです（ずれの確かめや、機体の状態を変える記録は、前の Pull Request で入れる）")
    _check_added_releases(changed, releases, by_id, set(base_deps), errors)
    notes.append(f"足した・書き換えた System Release の照らし: {len(changed)} 件")


def _check_added_releases(added: list, releases: dict, by_id: dict, base_deps: set, errors: list) -> None:
    """足した・書き換えた System Release（新しい形）ごとに、 製品のパッケージと、 機体のずれ無しを照らす（#173）。

    **ずれを残したまま、 次の System Release を作らない。** 製品のパッケージのある System Release を
    配って今 ACTIVE の機体のすべてで、 一番新しい記録が、 足す System Release のレシピと機体の設定の
    commit（`inspection.config_commit`）と比べた、 ずれ無しの記録でなければならない。 その記録は、
    System Release を足す Pull Request より前に入っていること（基準にあること。 配置の記録の
    Pull Request で人が確かめる）。
    """
    latest = _latest(by_id)
    for name, d in added:
        if _package_of(d) is None:
            errors.append(f"{name}: 新しい形で足す・書き換える System Release には product_package（製品のパッケージ）を書きます")
            continue
        ins = d.get("inspection")
        cc = ins.get("config_commit") if isinstance(ins, dict) else None
        for m, rec in sorted(latest.items()):
            if rec.get("status") != "ACTIVE" or _package_of(releases.get(str(rec.get("deployed_release")))) is None:
                continue                    # 前の形の機体は、 移すときに人が照らす（ここでは見ない）
            if str(rec.get("deployed_release")) == str(d.get("release_id")):
                continue                    # この System Release そのものを配った記録（例外の配置の手順 4）。 そのずれは次で照らす
            drift = rec.get("recipe_drift")
            rid = rec.get("record_id")
            if not (isinstance(drift, dict) and isinstance(cc, str) and SHA_RE.fullmatch(cc)
                    and drift.get("compared_commit") == cc and drift.get("products") == {}):
                errors.append(f"{name}: 機体 {m} の一番新しい配置の記録（{rid}）が、この System Release の"
                              " inspection.config_commit と比べた、ずれの無い記録ではありません（ずれを書き戻すか、人が"
                              "名指しして上書きし、ずれの確かめの記録を足してから System Release を作る）")
            elif not ({f"{rid}.yaml", f"{rid}.yml"} & base_deps):
                errors.append(f"{name}: 機体 {m} の一番新しい配置の記録（{rid}）が、この Pull Request で足した記録です"
                              "（ずれの確かめは、System Release を足す Pull Request より前に、配置の記録の Pull Request で入れる）")


USAGE = ("使い方: release_record_check.py [--base-ref <基準の commit>]\n"
         "        release_record_check.py --dev-pin <versions.dev.yaml の道>")
DEV_PIN_USAGE = USAGE


def dev_pin(args: list) -> int:
    """`versions.dev.yaml` の 1 ファイルだけを、 記録の検査と同じ決まり（`_check_versions_dev`）で確かめる（#166）。

    **形どおりのときだけ値を出す。** 違えば標準出力に何も出さないので、 呼ぶ側は
    終了コードを見ずに読んでも、 確かめていない値を使わない。
    """
    if len(args) != 1 or not args[0] or args[0].startswith("-"):
        print(DEV_PIN_USAGE, file=sys.stderr)
        return 2
    p = Path(args[0])
    if not p.is_file():
        print(f"NG: {p.name or args[0]} がありません（ファイルの道を渡してください）", file=sys.stderr)
        return 1
    try:
        import yaml
    except ImportError:
        print("PyYAML が無いので確かめられません。"
              " `python -m pip install pyyaml` を実行してください。", file=sys.stderr)
        return 2
    errors: list = []
    notes: list = []
    d = _check_versions_dev(p, errors, notes, yaml)
    if errors or d is None:
        print(f"NG: {len(errors)} 件", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        print("\n  形式は MirumeAI/development-docs の"
              " 03_customer_development/release_and_deployment.md を"
              "参照してください。", file=sys.stderr)
        return 1
    # 確かめた中身そのもの（読み直さない）。 決まりを通った値は 40 桁の 16 進だけ（改行や空白を含まない）
    for key in _dev_cores(p, yaml):
        if key in d:
            print(f"{key}={d[key]}")
    for n in notes:
        print(n, file=sys.stderr)
    print(f"OK: {p.name} は形どおりです", file=sys.stderr)
    return 0


def main(argv: "list | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--dev-pin":
        return dev_pin(args[1:])
    base = None
    if len(args) == 2 and args[0] == "--base-ref" and _HEX_REF.fullmatch(args[1]):
        base = args[1]
    elif args:
        # **知らない引数で、 黙ってすべての記録の検査へ進まない**（基準は commit の 16 進 7〜40 字だけ）
        print(USAGE, file=sys.stderr)
        return 2
    root = Path(os.environ.get("CI_ROOT", ".")).resolve()
    rel_dir, dep_dir = root / "release", root / "deployment"
    versions = root / "versions.yaml"
    versions_dev = root / VERSIONS_DEV
    val_dir = root / "validation"
    releases, deployments = _records(rel_dir), _records(dep_dir)
    verifications = _records(val_dir)
    # 新しい形の印（リンクやフォルダでも、 在れば新しい形として扱う。 形の誤りは混入の検査が止める）
    case = root / CASE_FILE
    new_form = case.exists() or case.is_symlink()
    # 新しい形で基準があるときは、 記録が 1 つも無くても基準と比べる（記録と versions.yaml を全部消して
    #   「足すだけ」を逃れない）。 下の「何もしません」「記録がまだありません」に入らない
    against_base = new_form and base is not None

    if (not rel_dir.is_dir() and not dep_dir.is_dir() and not val_dir.is_dir()
            and not versions.is_file() and not versions_dev.is_file() and not against_base):
        print("release/・deployment/・validation/・versions.yaml が無いので何もしません。")
        return 0

    # **検査できないのに OK と言わない。**
    #   記録が無ければ何もしないが、 記録があるのに読めないときは
    #   「合格」ではなく「確かめられなかった」と返す。
    try:
        import yaml
    except ImportError:
        if (not releases and not deployments and not verifications and not versions.is_file()
                and not versions_dev.is_file() and not against_base):
            print("記録がまだありません。")
            return 0
        print("PyYAML が無いので記録を検査できません。"
              " `python -m pip install pyyaml` を実行してください。",
              file=sys.stderr)
        return 2

    errors: list = []
    notes: list = []
    unchecked: list = []
    known_ids = set()
    rel_by_id: dict = {}
    rel_by_file: dict = {}

    if versions.is_file():
        _check_versions(versions, errors, notes, yaml)
    if versions_dev.is_file():
        _check_versions_dev(versions_dev, errors, notes, yaml)

    for p in releases:
        d = _load(p, errors, yaml)
        if d is None:
            continue
        _check_schema(p.name, d, errors)
        _check_fields(p.name, d, RELEASE_FIELDS, errors)
        _check_release_data(p.name, d, errors)
        _check_product_package(p.name, d, new_form, errors)
        _check_delivered(p.name, d, errors)
        _dev_refs(p.name, d, errors)
        rel_by_file[p.name] = d
        # **System Release は versions.yaml だけを参照する**（#153）。 開発中の固定
        # （versions.dev.yaml）や別のファイルを指すと、 タグの無い版が配置に流れる。
        sw = d.get("software")
        ref = sw.get("versions_ref") if isinstance(sw, dict) else None
        if ref not in (None, "") and ref != VERSIONS_REF:
            errors.append(f"{p.name}: software.versions_ref は {VERSIONS_REF} です")
        rid = d.get("release_id")
        if rid:
            known_ids.add(str(rid))
            rel_by_id[str(rid)] = d
            # **ファイル名と ID が違うと、 どちらが正しいか分からなくなる。**
            if str(rid) != p.stem:
                errors.append(
                    f"{p.name}: release_id が {rid!r} でファイル名と違います"
                    f"（ファイル名は {p.stem!r}）")

    dep2: list = []
    dep_by_name: dict = {}          # 読めた配置の記録（ファイルの名前 → 中身。 基準と比べるのに使う）
    for p in deployments:
        d = _load(p, errors, yaml)
        if d is None:
            continue
        _dev_refs(p.name, d, errors)
        dep_by_name[p.name] = d
        if _is_version(d.get("schema_version"), (2,)):
            # **schema 2（P1-05）は機体ごとの記録の並びで見る**（下でまとめて）
            dep2.append((p, d))
            continue
        _check_schema(p.name, d, errors)
        _check_fields(p.name, d, DEPLOYMENT_FIELDS, errors)

        dep, rb = d.get("deployed_release"), d.get("rollback_release")
        # 製品のパッケージのある System Release は、 ずれと wheel を残す schema 2 で配る（#173）
        if dep and _package_of(rel_by_id.get(str(dep))) is not None:
            errors.append(f"{p.name}: 製品のパッケージのある System Release を配った記録は schema 2 で書きます"
                          "（ずれ〔recipe_drift〕と wheel を残す）")
        # **書いた版が実在すること。** 無い版を指していると、 必要になった
        #   瞬間に「戻せない」と分かる。
        for label, v in (("deployed_release", dep), ("rollback_release", rb)):
            if v and str(v) not in known_ids:
                errors.append(
                    f"{p.name}: {label} の {v!r} が release/ にありません")
        # **戻す先が今の版では、 戻せていない。**
        if dep and rb and str(dep) == str(rb):
            errors.append(
                f"{p.name}: rollback_release が deployed_release と同じです"
                "（戻す先が今の版になっています）")

        st = d.get("smoke_test")
        if isinstance(st, dict):
            r = st.get("result")
            if r is not None and str(r) not in SMOKE_RESULTS:
                errors.append(
                    f"{p.name}: smoke_test.result の {r!r} は"
                    f" {' / '.join(SMOKE_RESULTS)} のどちらかにしてください")

    by_record = _check_deployments_v2(dep2, known_ids, errors, notes, rel_by_id)
    # **ずれを残したまま、 次の System Release を作らない**（#173）。 照らすのは、 この Pull Request で
    #   足した・書き換えた System Release だけ（足した後の配置の記録を止めない）。 配置の記録は足すだけ。
    #   どれも基準の commit と比べるので、 基準が要る
    if new_form and base is None and (rel_by_file or deployments):
        notes.append("基準と比べる照らし（足した・書き換えた System Release・配置の記録の書き換え）: "
                     "していません（--base-ref がありません）")
    elif against_base:
        # 記録が 1 つも無くても比べる（基準の記録を全部消して「足すだけ」を逃れない）
        tree = _base_tree(root, base)
        if tree is None:
            unchecked.append("基準の commit を読めないので、この Pull Request で足した・書き換えた System Release と、"
                             "配置の記録の書き換えを見分けられません（ずれ無しを確かめていません）")
        else:
            _check_against_base(root, tree, rel_by_file, dep_by_name, rel_by_id, by_record, errors, notes, yaml)
    vrs = []
    for p in verifications:
        d = _load(p, errors, yaml)
        if d is not None:
            vrs.append((p, d))
    _check_verifications(vrs, root, known_ids, by_record, errors, notes)

    print(f"検査: release {len(releases)} 件 / deployment {len(deployments)} 件"
          f" / validation {len(verifications)} 件")
    for n in notes:
        print(n)
    if errors:
        print(f"\nNG: {len(errors)} 件", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        print("\n  形式は MirumeAI/development-docs の"
              " 03_customer_development/release_and_deployment.md を"
              "参照してください。", file=sys.stderr)
        for u in unchecked:
            print(f"  確かめていません: {u}", file=sys.stderr)
        return 1
    if unchecked:
        # **確かめられなかったのに OK と言わない**
        for u in unchecked:
            print(f"確かめられません: {u}", file=sys.stderr)
        return 2
    print("OK: 記録は形式どおりです")
    return 0


if __name__ == "__main__":
    sys.exit(main())
