#!/usr/bin/env python3
"""**顧客リポジトリの設定に、 別の案件の値が混ざっていないか**を、 その案件
自身の宣言（リポジトリの根の `customer-profile.yaml`）と照らして確かめる。

起きたこと: 顧客リポジトリの最初の登録で、 撮像側の別のブランチの設定を
そのまま写した。 別の案件の本番の構成のファイルが 1 つと、 別の案件の PLC の
表（`plc.enabled` は false）が入った。 混ざったのは名前ではなく値なので、
当時の名前の検査では見つからなかった（今の `customer_data_check.py` は現場の IP と
シリアルらしい並びだけを見て、 顧客 Repository では流さない）。 配る道具は知らない
名前のファイルを黙って配らず、 PLC を使わない案件は PLC の表を読まないので、
据え付けの確かめ（`--dry-run`）も通った。

**「この案件にあってよいもの」を案件自身が宣言し、 それ以外を落とす。** ほかの
顧客の値も secret も使わない。 PR の CI で、 読むだけの権限で動かせる。

    python scripts/ci/customer_isolation_check.py                  # CI_ROOT か今のフォルダ
    python scripts/ci/customer_isolation_check.py --root <顧客リポジトリ>
    python scripts/ci/customer_isolation_check.py --base-ref <基準の commit>  # 宣言の増減も出す
    python scripts/ci/customer_isolation_check.py --report-only    # 混入の疑いがあっても 0 で終える

終了コード（CI ではどちらも不合格。 記録の最後の行で区別できる）:

    0  合格
    1  混入の疑い（宣言の外の値・ファイル・構成）
    2  宣言・設定・検査の誤り（宣言が無い・読めない・資格情報らしい鍵がある、
       設定の JSON が読めない、 PyYAML が無い など）。 **照らせないときは
       合格にしない**

見るもの:

    層 1  決まった場所から識別子を取り出して、 宣言と照らす（カメラの IP と
          製造番号、 PLC の宛先と番地、 トリガ）。 補いとして、 決まった場所の
          外の IPv4 と `trig_` で始まる語も照らす（JSON の鍵と値、 .txt の中、
          ファイルの名前）
    S1    config/ の下は、 Core が読む決まった名前と、 宣言した追加のファイルだけ
          （説明の .md と空の .gitkeep は除く）。 撮像側の置き場は決まった 4 つと、
          面ごとの `<面>.json`・`<面>__region*.json`。 PDM の置き場は、 面ごとの
          設定の置き場（ファイルの名前が宣言の面か。 S3）と `align_reference.txt`。
          `defaults/` は Core の既定の置き場なので、 宣言しても許さない
    S2    PLC・NAS・AI を使うかが宣言と同じか。 PLC を使わないなら `plc` は
          `{"enabled": false}` だけ。 `nas.enabled` を書いていなければ、 照らさずに
          そう言う（推測しない）
    S3    構成の名前（`_profile`）・検査の性質（`flow` か `inspection`）・カメラ・面が
          宣言の中か
    S4    deploy/ と versions.yaml が触れる設定のファイル（`config/...` の道。 `./`・
          `../` で始まるものも含む。 それと `config` で始まる `.json` の名前）が、
          実在して許されているか。 開発の機体だけの設定（この Repository の `dev/` の道・
          `./dev`・前にほかの道がある `dev/config`・`MIRUME_DEV_CONFIG` の名前）を指して
          いないか（**機体へ届かない設定を据え付けに使わせない**。 #156。 名前は、 直前が
          環境から外す形〔`env` の `-u`・`unset` など〕のときのほかは、 どこに書いても断る。
          行を `\\` で続けた命令は 1 つにつないで照らす。 deploy/ の説明の .md は照らさない）。 deploy/ の
          中の値と、 説明の .md の中の値は **参考として出すだけ**（強制するかは、
          既存の案件で報告だけの形で流した結果を見て決める）
    S5    記録（deployment/・validation/。 P1-05 の配置の記録・検証の記録と、 手順と証拠の
          ファイル）。 **記録には値を書かない**ので、 宣言に無い IPv4 と `trig_` で始まる
          語は不合格。 参考だけにするのは雛形の 3 つの README.md の中だけで、 手順と証拠の
          .md も照らす。 鍵 `version` の値（package の版）は IPv4 とみなさない。 空でない
          .gitkeep も照らす。 下のリンクは読まずに断る。 検証の記録の
          ID の案件の記号（`validation/VR-<記号>-<年>-<連番>.yaml`）が、 記録どうしと、
          `release/` の System Release の ID の記号（`<記号>-R<年>.<月>.<番号>.yaml`）と同じか
          （宣言には案件の記号の欄が無いので、 同じ Repository の記録どうしで照らす）
    S6    開発の機体だけの設定（`dev/config/`。 #156）。 置けるのは撮像側の
          `dev/config/gdm-inspection-engine/<名前>.json` と、 説明の .md と空の .gitkeep だけ。
          機体へは配らないが、 案件の値が入るので、 撮像側の設定と同じに照らす（層 1・S2・
          S3）。 ただし S2 は、 宣言で使うものを開発の機体で切る（`enabled: false`）のは
          許す。 開発の機体では主の設定として読まれるので、 plc・nas・ai の節を書いたら、
          enabled を true か false で書く（無いのも断る）。 dev/config/ の外の dev/ は照らさない。 下のリンクは読まずに断る
          **前の形で主の設定 `config/gdm-inspection-engine/config.json` が無く、 `config/` に説明（.md と
          空の .gitkeep）のほかが無い**（据え付けの計画が無く、 開発の機体だけの設定だけを置く案件。 #182）
          ときは、 ここに置いた設定のそれぞれを主の設定の代わりに照らす（plc・nas・ai の節と、 flow か
          inspection の一方が無ければ止める。 宣言で使うものを切るのは、 PLC も含めて許す）。 `config/` に
          説明のほかがある・代わりにできる設定が無い（置き場の途中がリンクのときも）なら、 照らす
          相手が無いので止める（終了コード 2）。 検査する作業ツリーに Git の外の主の設定があるときも
          止める（新しい clone で流す Required Verification には無い。 Git に入らないので混入の道でない）。
          前の形で、 根に config/・dev/ の大文字小文字の書き違いの置き場があれば、 範囲の外なので止める
    D     納品書類と社内向けの技術仕様書の置き場（docs/。 development-docs#931 の人の決定 2-a。 納品書類の
          作業場所 docs/マニュアル_仕様書/ と技術仕様書の置き場 docs/技術仕様書/ が、 どちらも docs/ の下に
          入る。 #436）。 原稿と素材には案件の値が入り、 どの案件でも同じ形で作るので、 ほかの案件から写す
          道になる。 記録（S5）と同じく、 宣言に無い IPv4 と `trig_` で始まる語は不合格（説明の .md・README.md
          も同じ。 参考にしない）。 鍵
          `version` の値は IPv4 とみなさない（地の文の 4 つの数の版〔`v1.2.0.3` など〕は IPv4 とみなして
          落とす。 S5 と同じ。 直し方は、 この案件の宛先なら宣言に足し、 版なら `version: 1.2.0.3` の鍵の形で
          書く）。 docs/ の下のすべての文字のファイル（.md・.yaml・.txt・.svg・組み立ての道具の .py・.sh
          など）を読む。 画像（.svg を除く）・PDF・Word・Excel・PowerPoint・zip と Office の一時のファイル
          （作業場所の .gitignore の正本 `docs/マニュアル_仕様書/.gitignore` が外す形。 技術仕様書の置き場の正本
          `docs/技術仕様書/.gitignore` は許す物を並べる形で、 md・py などのほかを外す）は、 文字でないので
          照らせず、 読まない。 文字の形（.md・.yaml・.txt・.json・.csv・.py・.sh・.svg・.html・.xml など
          `DOCS_TEXT_FORMS` と、 拡張子の無い名前・点で始まる名前）は、 中身に NUL があっても文字として読む
          （NUL を入れて照らしを外す道にしない）。 ほかの形で中身の初めの 8000 バイトに NUL があるもの（字形・
          .odt・動画など。 Git が文字でないとみなすのと同じ）は、 大きさによらず 1 MiB ずつ読んで照らし（区切りで
          切るので IP と trig_ の語は切れない。 大きさの上限で止めず、 上限を超えても照らす。 所見の行は「-」）、
          当たらなければ参考として数える。 中身に NUL のあるファイルは、 UTF-8 として読んだ字に加え、 NUL を除いた
          字と、 UTF-16 の BOM があれば UTF-16 として読み直した字も照らす（#399）。 読まなかったものは、 名前を伏せて数を参考として出す（不合格に
          しない。 作業場所の .gitignore が外す形は Git から外すのが決まり）。 Git の根では Git に入っている
          （.gitignore で外れていない）ものを、 Git でない根では .gitignore で外れるものも数える。 下のリンクと、
          下の submodule（gitlink。 add していない入れ子の Repository も）は、 読まずに断る（中は別の
          Repository で照らせない。 #399）。 大きすぎる・読めない文字のファイルは、 ほかの置き場と同じに止める
          （終了コード 2）。 ファイルの名前は照らさない。 新しい形でも前の形でも同じに照らし、 docs/ が無ければ
          何もしない。 根に docs/ の大文字小文字の書き違いの置き場（`Docs/`・`DOCS/` など）があれば、 照らす
          範囲の外なので止める（終了コード 2。 config/・dev/ の書き違いと同じ。 docs/ は新しい形でも照らすので、
          新しい形でも止める。 #399）
    E     評価の記録の置き場（evaluation/。 #404。 2026-12-17 の利用者の決定 2）。 記録には機体の IP・ほかの案件の値を
          書かない決まりで、 どの案件でも同じ型で書くので、 ほかの案件から写す道になる。 D と同じ関数で、 同じに照らす
          （宣言に無い IPv4 と `trig_` で始まる語は不合格・置き場の説明の README.md も照らす・鍵 `version` の値は IPv4 と
          みなさない・読まない形は数を参考に出す・下のリンクと submodule は読まずに断る・根の `Evaluation/` などの書き違いの
          置き場は止める。 所見の符号の頭だけが E）。 記録の型は別の検査（`evaluation_record_check.py`）が照らす

置き場の名前は、 両 Core の v0.10.0 からの新しい名前（`config/gdm-inspection-engine/`・`config/gdm-inspection/`・
`dev/config/gdm-inspection-engine/`・門番の設定 `gdm_guard_policy.json`）で書く。 PDM→GDM の名前替えの互換の期間に
受けた前の名前の置き場（`config/image-acquisition/`・`config/pdm/`・`dev/config/image-acquisition/`）は、 段 6 で外した
（#281。 development-docs#687）。 前の名前の置き場が 1 つでも在れば、 前の名前だけでも新しい名前と混ざっていても、
照らさずに止める（終了コード 2。 `layout`。 配る道具が黙って配らない置き場に設定を置かない）。 前の名前の門番の設定
`pdm_guard_policy.json` は、 撮像側の置き場の決まりの外のファイル（S1）。

新しい形（`recipes/case.yaml` がある Repository。 #171）では、 レシピ（`recipes/`）と機体の
設定（`machines/`）にも、 同じ照らしを当てる（当て先の正本は development-docs の
`03_customer_development/recipes_and_machines.md` の「混入の検査と宣言」）。 前の形の撮像側の
設定 `config/gdm-inspection-engine/config.json` は無くてよい（あれば、 前の形と同じに照らす）。
**前の形（`recipes/case.yaml` が無い）の照らしは変えない**（`recipes/`・`machines/` は照らさない）。 ただし、
`recipes/case.yaml` が無いのに `machines/`・`recipes/products/` にファイルがある（説明の .md と空の .gitkeep を
除く）か、 `recipes/case.yml` のような書き違いがあれば、 照らせないので止める（終了コード 2）。

    層 1  `machines/<記号>.yaml` の `profile` の、 カメラの IP と製造番号・PLC の宛先。
          `recipes/case.yaml` の `profile` の、 PLC の番地とトリガ・`shot` のトリガ（どちらの
          `profile` も、 撮像側の案件の設定と同じに照らす）。 補いは recipes/・machines/ の
          すべてのファイル（profile の外の `ports`・`extra_origins` なども。 説明の .md は参考）
    S1    置けるのは `recipes/case.yaml`・`recipes/products/<宣言した製品>.yaml`・
          `machines/<記号>.yaml`（見本 `machines/dev.example.yaml` も）・移る間の
          `recipes/capture/<名前>.json`・説明の .md・空の .gitkeep・宣言した追加のファイルだけ
    S2・S3  `recipes/case.yaml` の `profile`（plc・nas・ai の enabled、 flow か inspection、
          カメラの役、 面）と `case.name`（構成の名前として `project.profiles` と照らす）
    S4    前の形と同じ照らしに加えて、 `versions.dev.yaml`（versions.yaml では注釈の行を除く）・
          見本 `machines/dev.example.yaml`・Git に無い `machines/<…>.yaml` を指していないか（どれも
          前にほかの道があっても）
    製品  `recipes/products/` のファイルの名前と `product` が宣言（`products`）の中か
    R     レシピに書かない鍵（`case.yaml` の `profile` の、 機体だけの鍵・開発の機体だけが
          書ける鍵・組み立て器が組む鍵。 `paths`・`plc.address` はそのものを、 値の型によらず。
          製品の「レシピに書かない鍵」）。 `judge.opt_level` が `auto` なのに、 見本帳づくりが
          決める照合の型の 6 つがある
    M     Git にある `machine.kind` が `dev` の機体の設定（見本を除く）。 機体の設定の `profile` の、
          機体に書けない鍵。 見本の `machine.kind` が `dev` でない。 見本の中の IPv4・製造番号・
          `/path/to/` で始まらない絶対の道。 見本の `profile.demo`（デモの宣言。 値によらず。 #375）
    照らす鍵の上の段（`camera` とその役・`nas`、 機体の設定では `plc`・`plc.address`・`paths` も）が
    対応表でなければ、 照らせないので止める
    YAML は、 宣言と同じく別名（`*`）・`<<`・同じ鍵の重複・文字でない鍵・知らない型を断る

一般の値は宣言しなくてよい: `127.` と `255.` で始まるもの、 `0.0.0.0`、
Core の鍵 `trig_bit`・`trig_ready`。 **文書用の網（192.0.2.x など）は除かない。**
見本の値で試験をするので、 除くと試験が何も確かめなくなる。

**見つけた値は出力しない。** 出すのは種類・ファイル・行・欄だけ。 欄の中の
決まっていない名前は `<*>`、 ファイルの道の中の決まっていない名前は
`<伏せ#n>`（1 回の実行の中で、 同じ名前に同じ番号）。 CI の記録は外から
見えることがあるので、 その案件自身の値も記録に広げない。

**宣言の増え方**: `--base-ref` を渡すと、 基準の commit の宣言と比べて、
種類ごとの増減の **数だけ** を出す。 増えていれば `PROFILE EXPANSION DETECTED`。
設定と宣言の両方へ同じ誤った値を足すと、 照合では見つからない。 その形を
レビューで目立たせるためのもので、 これだけでは不合格にしない（CI では、 決まった
文だけを注意 `::warning::` としても出す）。

**PR の中身は、 データとして読むだけで実行しない。** 使う git の命令は
`ls-files` と `cat-file` だけ。 宣言は、 文字でない鍵・別名（`*`）・同じ鍵の重複・
資格情報らしい鍵と値を断り、 大きさの上限を超えるものは読まない。 設定の JSON と
レシピ・機体の設定の YAML も同じ鍵の重複を断る（後に書いた値だけが読まれ、 先の値が
照らされずに残る）。

**これは事故を止める検査で、 悪意のある変更を止める境界ではない。** PR の CI は
PR の側の workflow で動くので、 PR はこの検査を外せる。 宣言の変更はレビューで見る。

PyYAML が要る（`python -m pip install pyyaml`）。 無ければ終了コード 2 で止める。
"""
from __future__ import annotations

import argparse
import bisect
import codecs
import ipaddress
import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import basic_checks                                        # noqa: E402

#: 宣言のファイル（顧客リポジトリの根）。
PROFILE = "customer-profile.yaml"
#: 知っている宣言の形。 **知らない値は黙って受け付けない。**
SCHEMA_VERSIONS = (1,)

EXIT_PASS, EXIT_VIOLATION, EXIT_ERROR = 0, 1, 2

#: 大きさの上限。 宣言は人が読む大きさで足りる。 設定は機械チェックの上限と同じ。
MAX_PROFILE_BYTES = 256 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
#: 入れ子の深さの上限（深すぎる宣言・設定で止まらないように）。
MAX_DEPTH = 64
#: 宣言の 1 つの文字列の長さの上限。
MAX_TEXT = 512
#: 網で許すときの、 いちばん広い網と、 網の数の上限。 これを超える宣言は断る。
MIN_PREFIX = 24
MAX_NETWORKS = 32
#: 出力する所見の行の上限（数は必ず全部出す）。
MAX_SHOWN = 200

#: 撮像側（GDM-inspection-engine）の設定の置き場。 配る道具（撮像側の
#: `scripts/setup_customer.sh`）が読む名前だけを許す。 ほかの名前は、 配る道具が
#: **黙って配らない**ので、 置いてあっても誰も気づかない。
IA_DIR = "config/gdm-inspection-engine/"
IA_MAIN = IA_DIR + "config.json"
IA_FIXED = ("config.json", "gdm_guard_policy.json", "recipe.json", "machine.json")
#: 学習・評価側（GDM-inspection）の設定の置き場。 配る道具は、 ここの .json と .txt を同じ
#: 並びのまま配る（`defaults/` と `.` で始まるものは配らない）。 **配られても、
#: PDM が読む名前とは限らない**ので、 許すのは PDM が読む決まった名前だけ。
PDM_DIR = "config/gdm-inspection/"
PDM_SUFFIXES = (".json", ".txt")
#: 面ごとの設定の置き場。 ファイルの名前は `<面>` か `<面>__region...`。 面は、
#: 面の名前か、 その末尾の `_<数字>` を落とした基の名前（配る道具と同じ）。
PDM_FACE_DIRS = ("adaptive_mask", "align", "bbox_acquire", "good_pool", "region_split")
#: PDM の置き場の根にある、 決まった名前（基準のロット）。
PDM_FIXED = ("align_reference.txt",)
#: S6 の、 開発の機体だけの設定の置き場（#156）。 撮像側の `MIRUME_DEV_CONFIG` に渡す。
#: 配る道具（`setup_customer.sh`）は `config/` だけを配るので、 機体へ届かない。
DEV_DIR = "dev/config/"
DEV_IA_DIR = DEV_DIR + "gdm-inspection-engine/"
#: 段 6 で外した、 前の名前の設定の置き場（#281。 development-docs#687。 互換の期間〔#270〕は前の名前の形も照らした）。
#: 1 つでも在れば照らさずに止める（`use_layout`。 両 Core は新しい名前の置き場だけを読み、 配る道具は前の名前の置き場を
#: 黙って配らない。 新しい名前と混ざっていれば、 どちらを配るかも決められない）
FORMER_PLACES = ("config/image-acquisition/", "config/pdm/", "dev/config/image-acquisition/")


def use_layout(root: Path) -> None:
    """root の顧客 Repository の置き場の形を照らす。 前の名前の置き場（FORMER_PLACES。 リンクも在ると数える）が在れば
    Stop（`layout`）。"""
    have = [d for d in FORMER_PLACES if os.path.lexists(root / d.rstrip("/"))]
    if have:
        raise Stop("layout", "設定の置き場に、 前の名前の置き場（" + "・".join(have) + "）があります。 前の名前の置き場は段 6 で"
                   "外しました（両 Core は読まず、 配る道具は配らない）。 新しい名前の置き場（" + "・".join(
                       (IA_DIR, PDM_DIR, DEV_IA_DIR)) + "）へ移します")

#: 新しい形の置き場（#171）。 形の正本は development-docs の `03_customer_development/recipes_and_machines.md`。
#: **`recipes/case.yaml` があれば新しい形**として照らす（無ければ前の形のまま。 recipes/・machines/ は照らさない）。
NEW_DIRS = ("recipes", "machines")
NEW_PREFIXES = ("recipes/", "machines/")
CASE = "recipes/case.yaml"
PRODUCTS_DIR = "recipes/products/"
#: 移る間だけ置いてよい、 前の形の撮像の条件の記録（撮像側の `docs/capture_conditions.md`）。
CAPTURE_DIR = "recipes/capture/"
#: 開発の機体の設定の見本（Git に置いてよい、 ただ 1 つの `kind: dev` のファイル。 値を入れない）。
DEV_EXAMPLE = "machines/dev.example.yaml"
MACHINE_KINDS = ("installed", "shown", "dev")
#: 宣言した追加のファイルを置いてよい置き場。
EXTRA_DIRS = ("config/", *NEW_PREFIXES)
#: `recipes/case.yaml` の `profile` に書かない鍵。 カメラの役ごとの、 機体だけの鍵（`serial_number`・
#: `ip_address`・`device_index`）と、 開発の機体だけが書ける鍵（`folder`・`loop`。 `sdk` は値が `file` のとき）。
CASE_CAMERA_KEYS = ("serial_number", "ip_address", "device_index", "folder", "loop")
#: 同じく、 組み立て器が組む鍵（`profile` の根）。 `paths` は、 下の鍵が `paths.work`（組み立て器が組む）も含めて
#: すべて書かない鍵なので、 **`paths` そのものを断る**（値の型によらず。 字や一覧で書いても当たる）。
#: 撮像側の組み立て器が書く新しい名前（`model_dir`・`model_dir_master`）と、 前の形の案件が使う前の名前の両方。
CASE_ASSEMBLED = ("model_dir", "model_dir_master", "pdm_dir", "pdm_dir_master")
#: 同じく、 そのほかの機体だけの鍵（`profile` の下の道）。 PLC の宛先は `plc.address` そのものを断る
#: （下の `host`・`port` は機体だけの鍵。 字で書いても当たるように、 値の型によらず）。
CASE_MACHINE_PATHS = (("plc", "address"), ("nas", "mount_path"))
#: `recipes/case.yaml` の `profile` で、 対応表でなければ止める上の段（字や一覧で書くと、 下の鍵を照らせない）。
#: `camera` の役ごとの値も対応表（か空）でなければ止める。
CASE_SHAPES = (("camera",), ("nas",))
#: 機体の設定（`machines/<記号>.yaml`）の `profile` に書ける鍵（正本の「機体だけの鍵」「機体で上書きできる鍵」）。
#: 根の鍵・カメラの役ごとの鍵・道の決まった鍵。 `paths` の下は `paths.work` を除くすべて。
MACHINE_ROOT_KEYS = ("camera", "plc", "nas", "paths", "ai_workers")
MACHINE_CAMERA_KEYS = ("serial_number", "ip_address", "device_index", "rotate", "exposure_time", "gain",
                       "apply_settings")
MACHINE_PATHS = (("plc", "address"), ("plc", "address", "host"), ("plc", "address", "port"),
                 ("nas", "mount_path"), ("nas", "keep_back_days"))
#: `kind: dev` の機体の設定（と見本）だけが書ける鍵（「開発の機体だけが書ける鍵」。 `sdk` は値が `file` のとき）。
DEV_CAMERA_KEYS = ("folder", "loop")
#: 同じく、 `profile` の根の鍵（デモの宣言。 撮像側の開発サーバの入口のデモの列〔`offered`。 MirumeAI/GDM-inspection-engine#884〕と、
#: 写真を中央だけ配る見方〔`view`。 MirumeAI/GDM-inspection-engine#895〕・デモの開き方で判定する面〔`faces`。
#: MirumeAI/GDM-inspection-engine#959。 #416〕）。 下に書けるのは `DEV_PATHS` だけ。 レシピ
#: （`recipes/case.yaml`）には書かない（全部の機体に効くので）。 `offered`・`view` の値は照らさない（値の決まりは撮像側と
#: 各案件の組み立て器）。 `faces` は、 面の名前（文字）の並びの形と、 各要素を宣言の面と照らす（#416。 撮像側も面の名前の並び
#: だけを受ける）。 **見本（`DEV_EXAMPLE`）には書かない**（値によらず `M-example-demo`。 見本を写して開発の機体の設定を作ると、
#: 人が決めずに宣言が入るため。 #375。 2026-12-19 の利用者の決定 a）。
DEV_ROOT_KEYS = ("demo",)
DEV_PATHS = (("demo", "offered"), ("demo", "view"), ("demo", "faces"))
#: 機体の設定の `profile` で、 対応表でなければ止める上の段。
MACHINE_SHAPES = (("camera",), ("plc",), ("plc", "address"), ("nas",), ("paths",), ("demo",))
#: 製品のレシピ（`recipes/products/<製品>.yaml`）に書かない鍵。 作業ルートの撮像の条件のファイルの根の鍵で、
#: レシピでは根か `capture` の下に来るもの。
PRODUCT_TOP_KEYS = ("name", "save_name", "verified", "extract_mark", "updated_at", "extract_history",
                    "extract_history_broken")
#: 同じく、 道で決まるもの。
PRODUCT_PATHS = frozenset({
    ("extract", "_meta"), ("judge", "_meta"), ("extract", "sam", "device"), ("judge", "device"),
    ("judge", "threshold"), ("judge", "threshold_bank_at"), ("judge", "dino_scale"),
    ("judge", "print_fields_geom"), ("judge", "print_fields_sig")})
#: `judge.opt_level` が `auto` のとき、 見本帳づくりが選んで書く照合の型（PDM の `OPT_PROFILE_KEYS`）。
OPT_PROFILE_KEYS = ("match", "window_radius", "edge_margin", "method", "layers", "top_percent")
#: 見本の道の形（値の代わりに置く道）。
PLACEHOLDER_ROOT = "/path/to"

#: S4 で読む、 根の決まった名前（deploy/ の下のほかに）。
S4_FILES = ("versions.yaml",)
#: S5 の記録の置き場（P1-05）。
RECORD_DIRS = ("deployment/", "validation/")
_VR_FILE = re.compile(r"VR-([A-Z0-9]+)-[0-9]{4}-[0-9]{3}\.ya?ml")
_SR_FILE = re.compile(r"(.+)-R[0-9]{4}\.[0-9]{2}\.[0-9]+\.ya?ml")
#: S5 で参考だけにする説明（雛形の README）。 **手順と証拠の .md は、 値を書かない決まりなので照らす。**
RECORD_NOTES = ("deployment/README.md", "validation/README.md", "validation/protocols/README.md")
#: 記録の中の版（鍵 `version` の値）。 4 つの数を点でつないだ package の版（NVIDIA の部品など）は
#: IPv4 と同じ形なので、 S5 では IPv4 とみなさない（棚卸しの記録の package の版。 鍵が version のときだけ）。
_RECORD_VERSION = re.compile(r"(?<![A-Za-z0-9_-])(version[\"']?[ \t]*:[ \t]*)([\"']?)"
                             r"[0-9][0-9A-Za-z.+!_-]*\2")
#: D の、 納品書類と社内向けの技術仕様書の置き場（development-docs#931 の人の決定 2-a。 #436）。 下のすべてのファイルを照らす。
DOCS = "docs"
#: E の、 評価の記録の置き場（MirumeAI/.github#404。 2026-12-17 の利用者の決定 2）。 D と同じ照らし方で、 下のすべての
#: ファイルを照らす（同じ関数を通す。 所見の符号の頭だけが違う）。
EVAL = "evaluation"
#: D・E の置き場と、 所見の符号の頭
TEXT_AREAS = ((DOCS, "D"), (EVAL, "E"))
#: D で読まないファイルの形（大文字と小文字を問わない）。 作業場所の .gitignore の正本（この Repository の
#: `docs/マニュアル_仕様書/.gitignore`）が外す拡張子から、 文字の形（DOCS_TEXT_SUFFIXES）を除いた物（画像・PDF・Word・
#: Excel・PowerPoint・zip）。 文字でないので照らせない。 Git に入れても読まない（数を参考として出す）。 .gitignore の形を
#: 変えたら、 ここも同じ変更で直す（試験が比べる）。 社内向けの技術仕様書の置き場の正本（`docs/技術仕様書/.gitignore`。 #436）は
#: 許す物を並べる形で、 通す形（md・py と、 その .gitignore と、 素材/images/ の下の README.md）がどれも D の読む文字の形で
#: あることを試験が照らす
DOCS_SKIP_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif", ".avif", ".jfif",
    ".emf", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".docm", ".dotx", ".dotm",
    ".xlsm", ".xlsb", ".xltx", ".pptm", ".potx", ".ppsx", ".zip")
#: 同じく、 Office が開いている間に作る一時のファイル（名前の始め）。
DOCS_SKIP_PREFIX = "~$"
#: 作業場所の .gitignore が外すが、 文字なので D が読む形（SVG は XML の文字。 Git に入れたら照らす）。
DOCS_TEXT_SUFFIXES = (".svg",)


#: D で、 中身が文字でないか（NUL があるか）を見る初めの大きさ（Git が文字でないとみなすのと同じ 8000 バイト）。
DOCS_SNIFF_BYTES = 8000
#: D で、 中身に NUL があっても文字として読む形（大文字と小文字を問わない。 拡張子の無い名前と、 点で始まる名前
#: 〔`.gitignore`・`.gitkeep` など〕も）。 NUL を 1 バイト入れて照らしを外す道にしない（#399 の Reviewer B の MAJOR 1）
DOCS_TEXT_FORMS = (
    ".md", ".markdown", ".txt", ".yaml", ".yml", ".json", ".csv", ".tsv", ".toml", ".ini", ".cfg", ".conf",
    ".py", ".sh", ".bat", ".ps1", ".svg", ".html", ".htm", ".css", ".js", ".xml", ".rst", ".tex", ".log")


def _text_area(rel: str) -> "str | None":
    """D・E の置き場（docs/・evaluation/）の下の物か、 置き場そのものなら、 所見の符号の頭（`D`・`E`）。"""
    for top, area in TEXT_AREAS:
        if rel == top or rel.startswith(top + "/"):
            return area
    return None


def _docs_skipped(name: str) -> bool:
    """D で読まないファイルか（画像・PDF・Office の資料・zip と、 Office の一時のファイル）。"""
    return name.startswith(DOCS_SKIP_PREFIX) or name.lower().endswith(DOCS_SKIP_SUFFIXES)


def _docs_text_form(name: str) -> bool:
    """D で、 中身によらず文字として読む形か（DOCS_TEXT_FORMS・拡張子の無い名前・点で始まる名前）。"""
    low = name.lower()
    return low.startswith(".") or "." not in low or low.endswith(DOCS_TEXT_FORMS)


#: D で、 文字でないファイルを少しずつ読む大きさ（全体を一度にメモリに載せない。 大きさの上限を超えても照らす。 #399）。
DOCS_CHUNK_BYTES = 1024 * 1024
#: 少しずつ読むときに、 区切り（IP と trig_ の語に入らない字）を探す終わりの側の長さ（字）。 区切りから後ろは次に回す。
DOCS_CARRY_CHARS = 64 * 1024
#: 終わりの側に区切りが無い（長い語の並び）ときに、 次にも重ねて照らす長さ（字）。 IP（網の `/<数>` も）より長い。
DOCS_OVERLAP_CHARS = 256
#: IP（網の `/<数>` も）と trig_ の語に入らない字。 ここで切れば、 照らしの結果は全体を一度に読んだのと同じ。
_DOCS_SEP = re.compile(r"[^A-Za-z0-9_./]")


class _DocsStream:
    """D の、 少しずつ読んだ字の流れを、 区切りで切って `scan` に渡す（IP と trig_ の語を、 切る所で分けない）。"""

    def __init__(self, scan) -> None:
        self.scan, self.carry = scan, ""

    def feed(self, text: str, final: bool) -> None:
        buf = self.carry + text
        if final:
            self.scan(buf)
            self.carry = ""
            return
        m = _DOCS_SEP.search(buf[-DOCS_CARRY_CHARS:][::-1])
        if m is not None:
            i = len(buf) - m.start() - 1            # 終わりに近い区切り。 区切りから後ろを次に回す
            seg, self.carry = buf[:i], buf[i:]
        else:
            # 終わりの側に区切りが無い（長い語の並び）。 全部を照らし、 終わりの側を次にも重ねて照らす（見落とさない側。
            # 語の途中で切れた所が、 宣言に無い語として出ることはある）
            seg, self.carry = buf, buf[-DOCS_OVERLAP_CHARS:]
        self.scan(seg)


def _docs_texts(root: Path, rel: str) -> "list[str]":
    """D で照らす字（大きさの上限は `_read` と同じ）。 UTF-8 として読んだ字（今までの読み方）に加え、 中身に NUL が
    あれば、 NUL を除いた字と、 UTF-16 の BOM があれば UTF-16 として読み直した字も照らす（#399 の Reviewer B の
    MAJOR 1。 NUL を入れても値を隠せない。 UTF-16 の文字も照らす）。 行の区切りは変えないので、 行の番号は合う。"""
    text = _read(root, rel)
    if "\0" not in text:
        return [text]
    out = [text, text.replace("\0", "")]
    try:
        raw = (root / rel).read_bytes()
    except OSError:
        raise Stop("config-read", "ファイルを読めません", rel) from None
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        out.append(raw.decode("utf-16", "replace"))
    return out


def _docs_binary(root: Path, rel: str) -> bool:
    """D で、 中身が文字でないか（初めの DOCS_SNIFF_BYTES に NUL がある。 字形・.odt・動画など、 読まない並びに
    無い形。 #399）。 大きさの上限より前に、 初めの部分だけを読んで決める（大きな動画などで止めない）。"""
    try:
        with open(root / rel, "rb") as fh:
            return b"\0" in fh.read(DOCS_SNIFF_BYTES)
    except OSError:
        raise Stop("config-read", "ファイルを読めません", rel) from None


#: Core の PLC の表の鍵（トリガごとの信号の名前）。 名前ではない。 **一覧で持つ**
#: （道の形で信号とみなすと、 信号の位置に置いた別の案件の名前を見逃す）。 Core が
#: `trig_` で始まる信号を足したら、 ここも同じ変更で足す（足さないと所見が出て気づける）。
CORE_TRIG_KEYS = frozenset({"trig_bit", "trig_ready"})
#: 宣言に置いてはいけない鍵（資格情報）。 大文字と小文字、 `_` や `-` を除いて比べる。
CREDENTIAL_WORDS = ("password", "passwd", "passphrase", "secret", "token",
                    "credential", "privatekey", "apikey", "accesskey")

#: 出力にそのまま出す欄の名前（この検査が読む Core の設定の鍵）。 ほかは `<*>`。
SHOWN_KEYS = frozenset({
    "_profile", "flow", "inspection", "camera", "shot", "face_dict", "plc", "nas",
    "ai", "enabled", "address", "host", "port", "ip_address", "serial_number",
    "triggers", "shot_request", "data", "start", "end", "bit", *CORE_TRIG_KEYS,
    # 新しい形のレシピと機体の設定の決まった鍵（#171）
    "schema_version", "case", "name", "profile", "product", "capture", "extract", "judge",
    "opt_level", "sam", "machine", "kind", "symbol", "work_root", "weights_root", "ports",
    "extra_origins", "paths", "dataset", "work", "mount_path", "device_index", "sdk", "folder",
    "loop", *DEV_ROOT_KEYS, *(p[-1] for p in DEV_PATHS), *CASE_ASSEMBLED, *PRODUCT_TOP_KEYS, *OPT_PROFILE_KEYS,
    *(p[-1] for p in PRODUCT_PATHS)})
#: 出力にそのまま出すファイルの道の部品。 ほかは `<伏せ#n>`。
SHOWN_PARTS = frozenset({
    # 前の名前の置き場と門番の設定（段 6 で外した。 #281）も、 止めるときと決まりの外の所見の道で名前を出す
    "config", "image-acquisition", "pdm", "pdm_guard_policy.json", "gdm-inspection-engine", "gdm-inspection",
    "gdm_guard_policy.json", "deploy",
    "defaults", "versions.yaml", "dev", PROFILE, "README.md", ".gitkeep", *IA_FIXED, *PDM_FACE_DIRS, *PDM_FIXED,
    *NEW_DIRS, "products", "capture", "case.yaml", "dev.example.yaml", DOCS, "マニュアル_仕様書", EVAL})
SHOWN_SUFFIXES = (".json", ".txt", ".md", ".yaml", ".yml", ".service", ".sh",
                  ".py", ".conf", ".ini", ".toml", ".cfg", ".env")

#: 所見の種類。 `NG [<符号>] <説明>` の形で出す（試験は符号で見る）。 説明の中の `{PDM_DIR}`・`{DEV_IA_DIR}` は、
#: 出すときに置き場の名前に替える（`_place_names`。 #277）。
WHAT = {
    "S1-file": "決まりの外の設定のファイル（Core が読む名前でも、 宣言した追加のファイルでもない）",
    "S1-link": "config/ の下のリンク（読まずに断る）",
    "S1-defaults": "{PDM_DIR}defaults/ は Core が配る既定の置き場（案件の値を置かない）",
    "S2-plc": 'PLC を使わない宣言なのに、 plc が {"enabled": false} だけではない（PLC の表が残っている）',
    "S2-plc-enabled": "PLC を使う宣言なのに、 plc.enabled が true ではない",
    "S2-nas": "nas.enabled が宣言（capabilities.nas）と違う",
    "S2-ai": "ai.enabled が宣言（capabilities.ai）と違う",
    "S3-profile": "宣言に無い構成の名前（_profile。 新しい形では recipes/case.yaml の case.name も）",
    "S3-flow": "検査の性質（flow か inspection）が宣言（project）と違う",
    "S3-camera": "宣言に無いカメラの id",
    "S3-face": "宣言に無い面の名前（face_dict の鍵）",
    "S3-face-file": "宣言に無い面の名前の、 面ごとの設定のファイル",
    "S4-missing": "参照している設定のファイルが無い",
    "S4-not-allowed": "参照している設定のファイルが、 許されていない",
    "S4-link": "deploy/ か versions.yaml がリンク（読まずに断る）",
    "S4-dev": "deploy/ か versions.yaml が、 開発の機体だけの設定（dev/config/・MIRUME_DEV_CONFIG。 新しい形では"
              " versions.dev.yaml・見本 machines/dev.example.yaml・Git に無い machines/ の設定も）を指している",
    "S6-file": "dev/config/ の決まりの外のファイル（置けるのは {DEV_IA_DIR}<名前>.json だけ）",
    "S6-link": "dev/ か dev/config/ の下のリンク（読まずに断る）",
    "S6-enabled": "開発の機体だけの設定の plc・nas・ai の節の enabled が true か false で書かれていない（開発の機体では主の設定として読まれる）",
    "S5-endpoint": "記録（deployment/・validation/）の中の、 宣言に無い IP（記録には値を書かない）",
    "S5-name": "記録（deployment/・validation/）の中の、 宣言に無いトリガ・面の名前らしき語",
    "S5-link": "deployment/ か validation/ の下のリンク（読まずに断る）",
    "S5-project-code": "検証の記録の ID の案件の記号が、 ほかの検証の記録か release/ の System Release の ID の記号と違う",
    "L1-endpoint": "宣言に無い宛先（IP・host）",
    "L1-serial": "宣言に無い製造番号",
    "L1-plc-endpoint": "宣言に無い PLC の宛先",
    "L1-plc-address": "宣言に無い PLC の番地",
    "L1-trigger": "宣言に無いトリガの識別子",
    "L1-name": "宣言に無いトリガ・面の名前らしき語",
    # 新しい形（recipes/case.yaml がある Repository。 #171）
    "S1-new-file": "recipes/・machines/ の決まりの外のファイル（置けるのは case.yaml・宣言した製品の products/<名前>.yaml・"
                   "machines/<記号>.yaml・移る間の recipes/capture/<名前>.json・宣言した追加のファイル）",
    "S1-new-link": "recipes/・machines/ の下のリンク（読まずに断る）",
    "S3-product": "宣言（products）に無い製品の名前（recipes/products/ のファイルの名前か product）",
    "R-key": "レシピに書かない鍵（機体だけの鍵・開発の機体だけが書ける鍵・組み立て器が組む鍵・製品のレシピに書かない鍵）",
    "R-opt": "judge.opt_level が auto なのに、 見本帳づくりが決める照合の型（match・window_radius・edge_margin・"
             "method・layers・top_percent）がある",
    "M-dev": "Git にある開発の機体の設定（machine.kind が dev。 Git に置けるのは見本 machines/dev.example.yaml だけ）",
    "M-key": "機体の設定の profile に、 機体に書けない鍵（書けるのは機体だけの鍵・機体で上書きできる鍵と、"
             " kind: dev のときの開発の機体だけが書ける鍵）",
    "M-example-kind": "見本 machines/dev.example.yaml の machine.kind が dev でない（machine が無いときも）",
    "M-example-endpoint": "見本 machines/dev.example.yaml の中の IPv4（見本には値を入れない）",
    "M-example-serial": "見本 machines/dev.example.yaml の中の製造番号（見本には値を入れない）",
    "M-example-path": "見本 machines/dev.example.yaml の中の、 /path/to/ で始まらない絶対の道",
    "M-example-demo": "見本 machines/dev.example.yaml の中のデモの宣言（profile.demo。 offered が false でも空でも。"
                      " 見本には書かず、 見せてよいと人が決めた案件の開発の機体の設定だけが書く）",
    # 納品書類と社内向けの技術仕様書の置き場（docs/。 development-docs#931。 #436）
    "D-endpoint": "納品書類と技術仕様書の置き場（docs/）の原稿・素材の中の、 宣言に無い IP（ほかの案件の値が入っていないか）",
    "D-name": "納品書類と技術仕様書の置き場（docs/）の原稿・素材の中の、 宣言に無いトリガ・面の名前らしき語",
    "D-link": "docs/ の下のリンク（読まずに断る）",
    "D-submodule": "docs/ の下の submodule・入れ子の Repository（中は別の Repository で照らせないので断る）",
    # 評価の記録の置き場（evaluation/。 MirumeAI/.github#404）
    "E-endpoint": "評価の記録（evaluation/）の中の、 宣言に無い IP（記録には機体の IP を書かない。 ほかの案件の値が入っていないか）",
    "E-name": "評価の記録（evaluation/）の中の、 宣言に無いトリガ・面の名前らしき語",
    "E-link": "evaluation/ の下のリンク（読まずに断る）",
    "E-submodule": "evaluation/ の下の submodule・入れ子の Repository（中は別の Repository で照らせないので断る）",
}
#: 参考として出すもの（不合格にしない）。 deploy/ と、 説明の .md の中の値。
NOTE = {
    "note-endpoint": "宣言に無い IP らしきもの（deploy/ か説明の .md の中。 参考）",
    "note-name": "宣言に無いトリガ・面の名前らしき語（deploy/ か説明の .md の中。 参考）",
    "D-unread": "docs/ の、 読まない形のファイル（文字でないので照らしていない。 参考）",
    "E-unread": "evaluation/ の、 読まない形のファイル（文字でないので照らしていない。 参考）",
}

_A = "A-Za-z0-9_"
#: IPv4 らしき並び。 後ろに `/<数>` があれば網（`/1/...` のような URL の道は網とみなさない）。
#: 5 つ以上の数の並び（版の番号など）は拾わない。
_IPV4 = re.compile(r"(?<![0-9.])((?:[0-9]{1,3}\.){3}[0-9]{1,3})"
                   r"(?:/([0-9]{1,2})(?![0-9/]))?(?!\.?[0-9])")
_TRIG = re.compile(rf"(?<![{_A}])trig_[{_A}]*[A-Za-z0-9]")
#: deploy/ と versions.yaml の中の、 設定のファイルへの参照（道と、 config で始まる名前）。
#: `./` や `../` で始まる道は、 この Repository の中の `config/...` として照らす。 前に
#: ほかの道がある道（配置先の絶対の道など）は、 この Repository の道とみなさない。
#: 長さに上限を置く（Unicode の字をはさんだ長い行でも、 時間が 2 乗で増えないように。
#: 前を見る文字の組は英数字だけにして、 日本語のすぐ後ろの参照も拾う）。
_REF_PATH = re.compile(
    rf"(?<![{_A}./-])(?:\.\.?/){{0,16}}(config/[\w./-]{{0,256}}?\.(?:json|txt))"
    rf"(?![{_A}-]|\.[{_A}])")
_REF_NAME = re.compile(
    rf"(?<![{_A}./-])config(?:\.[\w-]{{1,64}}){{0,8}}\.json(?![{_A}-]|\.[{_A}])")
#: deploy/ と versions.yaml の中の、 開発の機体だけの設定（S4。 #156）。 道は記録の検査
#: （`release_record_check._DEV_REF`）と同じ形: この Repository の `dev/` の道（`./`・`../` で
#: 始まるものも）・`./dev` そのもの・前にほかの道がある `dev/config`（配置先の絶対の道。 末尾の
#: `/` が無くても）。 `/dev/video0` のような機器の道は拾わない。
_DEV_REF = re.compile(rf"(?<![{_A}./-])(?:\.\.?/){{0,16}}dev/|(?<![{_A}./-])\.\.?/dev(?![{_A}./-])"
                      rf"|(?<![{_A}.-])dev/config(?![{_A}-])")
#: `MIRUME_DEV_CONFIG` の名前。 **どこに書いても拾い、 直前が環境から外す形（下）のときだけ拾わない**
#: （渡す形は systemd・compose・docker・シェル・Python と多く、 一覧で拾うと抜ける）。
_DEV_NAME = re.compile(rf"(?<![{_A}])MIRUME_DEV_CONFIG(?![{_A}])")
#: 環境から外す形（名前の直前）。 製品の起動が開発の設定を持ち込まないための守りなので、 断らない:
#: `env` コマンドの `-u`・`--unset`（`env` に渡す `-u` だけを並べた行も。 `env` の無いほかの `-u`・別の `-u` の
#: 引数の `-u` はみなさない）・`unset`・`UnsetEnvironment=`
#: （どれも `=` の値の中のものはみなさない）・
#: 文の始めの `<辞書>.pop(`（値を使う `x = d.pop(` はみなさない）・`del <辞書>[`。 名前の前の、
#: **最後の区切り（`;`・`&`・`|`）の後ろだけ**を見る（`del x; os.environ[...] = ...` を外す形とみなさない）。
_DEV_UNSET = (
    re.compile(rf"(?<![{_A}.=-])env(?:[ \t][^;&|]*)?[ \t](?<!-u[ \t])(?<!--unset[ \t])"
               rf"(?:-u[ \t]+|--unset[= \t])[\"']?$"),
    # `env` に渡す `-u` だけを並べた行（配列や、 行を分けた引数の並び）
    re.compile(rf"^[ \t]*(?:[\"']?(?:-u|--unset)[\"']?(?:=|[ \t]+)[\"']?[{_A}]{{1,64}}[\"']?[ \t]+){{0,64}}"
               rf"[\"']?(?:-u|--unset)[\"']?(?:=|[ \t]+)[\"']?$"),
    re.compile(rf"(?<![{_A}=-])unset[ \t]+(?:-?[{_A}]{{1,64}}[ \t]+){{0,32}}[\"']?$"),
    re.compile(rf"(?<![{_A}=])UnsetEnvironment=(?:[{_A}]{{1,64}}[ \t]+){{0,32}}[\"']?$"),
    re.compile(rf"^[ \t]*[{_A}.]{{1,128}}\.pop\([ \t]*[\"']?$"),
    re.compile(rf"(?<![{_A}])del[ \t]+[{_A}.]{{1,64}}\[[ \t]*[\"']?$"),
)
#: 外す形を探す、 名前の前の長さ（長い行で時間が増えすぎないように）。
_DEV_UNSET_SPAN = 2400


def _dev_unset(before: str) -> bool:
    """名前の直前が、 環境から外す形か。"""
    i = max(before.rfind(c) for c in ";&|")
    seg = before[i + 1:]
    return any(rx.search(seg) for rx in _DEV_UNSET)


def _dev_ref(line: str) -> bool:
    """1 行が、 開発の機体だけの設定を指すか（S4）。"""
    if _DEV_REF.search(line):
        return True
    return any(not _dev_unset(line[max(0, m.start() - _DEV_UNSET_SPAN):m.start()])
               for m in _DEV_NAME.finditer(line))
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                   r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
_HEX_REF = re.compile(r"[0-9a-f]{7,40}")
_JSON_SCALAR = re.compile(
    r'"(?:[^"\\]|\\.)*"|-?Infinity|NaN|true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')
#: S4（新しい形。 #171）: 開発の固定 `versions.dev.yaml`（前にほかの道があっても）。
_DEV_PIN = re.compile(rf"(?<![{_A}.-])versions\.dev\.ya?ml(?![{_A}-]|\.[{_A}])")
#: S4（新しい形）: 機体の設定への参照。 **前にほかの道があっても拾う**（`./`・`../`・`%h/<…>/`・`${REPO}/` など。
#: 配置先の Repository の道も、 この Repository の `machines/` を指す。 `_DEV_REF` の `dev/config` と同じ）。
#: Git に無ければ Git の外の設定を、 見本 `machines/dev.example.yaml` なら開発の機体の設定の見本を指している。
_MACHINE_REF = re.compile(
    rf"(?<![{_A}.-])(machines/[\w./-]{{0,256}}?\.ya?ml)(?![{_A}-]|\.[{_A}])")
#: 見本の中の、 絶対の道（POSIX の `/`・Windows のドライブ・`\\` で始まるもの）。
_ABS_PATH = re.compile(r"/|\\|[A-Za-z]:[\\/]")


class Stop(Exception):
    """照らせないので止める（終了コード 2）。

    **文に値を入れない**（符号と決まった言葉と行だけ）。 ファイルは `rel` で渡し、
    出すときに道を伏せる。
    """

    def __init__(self, code: str, message: str, rel: "str | None" = None) -> None:
        super().__init__(code)
        self.code, self.message, self.rel = code, message, rel


class Finding:
    """所見 1 つ。 **値を持たない**（道と欄は、 出すときに伏せる）。"""

    __slots__ = ("code", "rel", "line", "field")

    def __init__(self, code: str, rel: str, line: "int | None" = None,
                 field: "tuple | None" = None) -> None:
        self.code, self.rel, self.line, self.field = code, rel, line, field

    def key(self) -> tuple:
        return (self.rel, self.line or 0, self.code, _field_text(self.field))


# ---------------------------------------------------------------- 宣言

#: 宣言の種類（宣言の増減もこの単位で数える）。
CATEGORIES = (
    "project.profiles", "equipment.cameras", "equipment.cameras.ip",
    "equipment.cameras.serial", "endpoints", "endpoints.network",
    "plc.endpoints", "plc.addresses", "triggers", "faces", "products",
    "config_files.extra", "extensions")

_TOP_KEYS = ("schema_version", "project", "capabilities", "equipment", "endpoints",
             "plc", "triggers", "faces", "products", "config_files", "extensions")
#: 誤りの文に出してよい、 宣言の決まった鍵（知らない鍵は出さない）。
_SCHEMA_WORDS = frozenset(_TOP_KEYS) | {"flow", "inspection", "profiles", "nas", "ai",
                                        "cameras", "id", "ip", "serial", "network",
                                        "reason", "addresses", "extra", "path"}


class Profile:
    """宣言を読んだもの。 種類ごとの値の集まり（比べる形に直したもの）。"""

    def __init__(self) -> None:
        #: 検査の性質。 Core と同じく `flow`（見本の組み合わせの名前）か
        #: `inspection`（軸ごと）のどちらか一方。
        self.flow: "str | None" = None
        self.inspection: "dict | None" = None
        self.caps: "dict[str, bool]" = {}
        self.sets: "dict[str, set]" = {k: set() for k in CATEGORIES}
        self.networks: "list[ipaddress.IPv4Network]" = []

    def __getitem__(self, name: str) -> set:
        return self.sets[name]

    def endpoints(self) -> set:
        """宛先として許すもの（ちょうどの値）。 PLC の宛先の host も含む。"""
        return (self["equipment.cameras.ip"] | self["endpoints"]
                | {e.rsplit(":", 1)[0] for e in self["plc.endpoints"]})

    def names(self) -> set:
        """`trig_` で始まる語として許すもの（トリガ・面と、 その基の名前）。"""
        n = self["triggers"] | self["faces"]
        return n | {_base(x) for x in n}

    def face_names(self) -> set:
        """面ごとの設定のファイルの名前として許すもの（面と、 その基の名前）。"""
        return self["faces"] | {_base(x) for x in self["faces"]}


def _base(name: str) -> str:
    """基の面の名前（末尾の `_<数字>` を落とす。 配る道具と PDM と同じ）。"""
    return re.sub(r"_[0-9]+$", "", name)


def _norm_ipv4(s: str) -> "str | None":
    parts = s.split(".")
    if len(parts) != 4 or not all(p.isascii() and p.isdigit() and len(p) <= 3
                                  for p in parts):
        return None
    nums = [int(p) for p in parts]
    return None if any(n > 255 for n in nums) else ".".join(map(str, nums))


def _norm_host(s: str) -> "str | None":
    """IPv4 か host 名を、 比べる形に直す。 どちらでもなければ None。"""
    if re.fullmatch(r"[0-9.]+", s):
        return _norm_ipv4(s)
    return s.lower() if len(s) <= 253 and _HOST.fullmatch(s) else None


def _norm_endpoint(s: str) -> "str | None":
    """`host:port`（port は 1〜65535）を、 比べる形に直す。"""
    host, sep, port = s.rpartition(":")
    if not sep or not (port.isascii() and port.isdigit()) or not 0 < int(port) < 65536:
        return None
    h = _norm_host(host)
    return None if h is None else f"{h}:{int(port)}"


def _generic_ip(ip: str) -> bool:
    """宣言しなくてよい IP（ループバック・すべての宛先・網の形の値）。 文書用の網は含めない。"""
    return ip.startswith(("127.", "255.")) or ip == "0.0.0.0"


def _credential_key(key: str) -> bool:
    k = re.sub(r"[^a-z0-9]", "", key.lower())
    return any(w in k for w in CREDENTIAL_WORDS)


def _secret_value(value: str) -> bool:
    """資格情報らしい値（機械チェックの秘密情報の形と、 秘密鍵の見出し）。"""
    if "PRIVATE KEY" in value.upper():
        return True
    return any(p.search(value) for _, p in basic_checks.SECRET_PATTERNS)


def _yaml():
    """**PyYAML を暗黙の前提にしない。** 無ければ止める（合格にしない）。"""
    try:
        import yaml
    except ImportError:
        raise Stop("yaml-missing",
                   "PyYAML が無いので宣言を読めません。 `python -m pip install pyyaml`"
                   " を実行してください") from None
    return yaml


def _compose(text: str, yaml) -> "tuple[object, dict]":
    """宣言を読む。 別名・`<<`・同じ鍵の重複・資格情報らしい鍵と値を断る。

    戻り値は (値, 道ごとの行)。 道は鍵と番号の組（例: `("endpoints", 2)`）。
    """
    class _Loader(yaml.SafeLoader):
        def compose_node(self, parent, index):                     # noqa: N802
            if self.check_event(yaml.AliasEvent):
                line = self.peek_event().start_mark.line + 1
                raise Stop("profile-yaml", f"別名（*）は使えません（{line} 行目）")
            return super().compose_node(parent, index)

    try:
        loader = _Loader(text)              # 使えない文字（制御文字など）はここで断られる
    except yaml.YAMLError:
        raise Stop("profile-yaml", "宣言を YAML として読めません（使えない文字があります）") from None
    try:
        node = loader.get_single_node()
        if node is None:
            raise Stop("profile-schema", "宣言が空です")
        lines: "dict[tuple, int]" = {}
        _inspect(node, (), lines, yaml, 0)
        data = loader.construct_document(node)
    except Stop:
        raise
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        where = f"（{mark.line + 1} 行目あたり）" if mark is not None else ""
        raise Stop("profile-yaml", f"宣言を YAML として読めません{where}") from None
    except RecursionError:
        raise Stop("profile-yaml", "宣言の入れ子が深すぎます") from None
    finally:
        loader.dispose()
    return data, lines


def _inspect(node, path: tuple, lines: dict, yaml, depth: int) -> None:
    """node の木をたどって、 形の誤りと資格情報を探す（値は出さない）。"""
    if depth > MAX_DEPTH:
        raise Stop("profile-yaml", "宣言の入れ子が深すぎます")
    line = node.start_mark.line + 1
    lines.setdefault(path, line)
    if isinstance(node, yaml.MappingNode):
        seen = set()
        for k, v in node.value:
            kl = k.start_mark.line + 1
            if k.tag == "tag:yaml.org,2002:merge":
                raise Stop("profile-yaml", f"`<<` は使えません（{kl} 行目）")
            # **鍵は文字だけ。** 数や真偽の鍵は、 誤りの文の場所の欄に値として出てしまう
            # （製造番号や番地を鍵として書き誤ったときなど）。
            if not isinstance(k, yaml.ScalarNode) or k.tag != "tag:yaml.org,2002:str":
                raise Stop("profile-yaml", f"鍵は文字にしてください（{kl} 行目）")
            if _credential_key(k.value) or _secret_value(k.value):
                raise Stop("profile-credential",
                           f"資格情報らしい鍵があります（{kl} 行目）。 宣言に資格情報を"
                           "書かないでください（宣言は識別子だけを持つ）")
            if k.value in seen:
                raise Stop("profile-yaml", f"同じ鍵が 2 回あります（{kl} 行目）")
            seen.add(k.value)
            lines.setdefault(path + (k.value,), kl)
            _inspect(v, path + (k.value,), lines, yaml, depth + 1)
    elif isinstance(node, yaml.SequenceNode):
        for i, item in enumerate(node.value):
            _inspect(item, path + (i,), lines, yaml, depth + 1)
    elif _secret_value(node.value):
        raise Stop("profile-credential",
                   f"資格情報らしい値があります（{line} 行目）。 宣言に資格情報を書かないでください")


def parse_profile(text: str, yaml) -> Profile:
    """宣言を読んで確かめる。 誤りは `Stop`（文に値を入れない）。"""
    data, lines = _compose(text, yaml)

    def bad(path: tuple, what: str) -> NoReturn:
        line = lines.get(path)
        raise Stop("profile-schema",
                   f"{_schema_path(path)}: {what}" + (f"（{line} 行目）" if line else ""))

    def mapping(path: tuple, v, keys: tuple, required: tuple = ()) -> dict:
        if not isinstance(v, dict):
            bad(path, "対応表（鍵: 値）にしてください")
        for k in v:
            if k not in keys:
                # 文字でない鍵は読み込みで断っている。 念のため、 ここでも文字にして伏せる
                bad(path + (k if isinstance(k, str) else "<*>",), "知らない鍵です")
        for k in required:
            if k not in v:
                bad(path, f"{k} がありません")
        return v

    def listed(path: tuple, v) -> list:
        if v is None:
            return []
        if not isinstance(v, list):
            bad(path, "一覧（- で始まる行）にしてください")
        return v

    def text_(path: tuple, v) -> str:
        # YAML では、 引用符の無い数や true・false は文字にならない（先頭の 0 も消える）
        if isinstance(v, bool):
            bad(path, "true・false として読まれています。 文字なら引用符で囲んでください")
        if isinstance(v, (int, float)):
            bad(path, "数として読まれています。 文字なら引用符で囲んでください")
        if not isinstance(v, str) or not v.strip():
            bad(path, "空でない文字にしてください")
        if len(v) > MAX_TEXT or any(ord(c) < 0x20 or ord(c) == 0x7F for c in v):
            bad(path, "長すぎるか、 制御文字を含みます")
        return v

    def add(cat: str, path: tuple, value: str) -> None:
        if value in p[cat]:
            bad(path, "同じものが 2 回あります")
        p[cat].add(value)

    def texts(cat: str, path: tuple, v, norm=None, what: str = "") -> None:
        for i, item in enumerate(listed(path, v)):
            s = text_(path + (i,), item)
            if norm is not None:
                s = norm(s)
                if s is None:
                    bad(path + (i,), what)
            add(cat, path + (i,), s)

    p = Profile()
    top = mapping((), data, _TOP_KEYS, ("schema_version", "project", "capabilities"))
    sv = top["schema_version"]
    # 真偽でない整数の、 知っている版だけ（`True == 1`・`1.0 == 1` が成り立つので、 等しいかだけで照らさない。 MirumeAI/.github#300）
    if not (isinstance(sv, int) and not isinstance(sv, bool) and sv in SCHEMA_VERSIONS):
        bad(("schema_version",), "知らない形です（知っているのは "
            + ", ".join(map(str, SCHEMA_VERSIONS)) + "）")

    proj = mapping(("project",), top["project"], ("flow", "inspection", "profiles"))
    if ("flow" in proj) == ("inspection" in proj):
        bad(("project",), "flow か inspection のどちらか一方を書いてください（Core と同じ決まり）")
    if "flow" in proj:
        p.flow = text_(("project", "flow"), proj["flow"])
    else:
        ins = proj["inspection"]
        if not isinstance(ins, dict) or not ins:
            bad(("project", "inspection"), "軸ごとの対応表にしてください")
        for k, v in ins.items():
            if not isinstance(v, bool):
                text_(("project", "inspection", k), v)
        p.inspection = dict(ins)
    texts("project.profiles", ("project", "profiles"), proj.get("profiles"))

    caps = mapping(("capabilities",), top["capabilities"], ("plc", "nas", "ai"),
                   ("plc", "nas", "ai"))
    for k in ("plc", "nas", "ai"):
        if not isinstance(caps[k], bool):
            bad(("capabilities", k), "true か false にしてください（推測しません）")
        p.caps[k] = caps[k]

    eq = mapping(("equipment",), top.get("equipment") or {}, ("cameras",))
    for i, c in enumerate(listed(("equipment", "cameras"), eq.get("cameras"))):
        at = ("equipment", "cameras", i)
        c = mapping(at, c, ("id", "ip", "serial"), ("id",))
        add("equipment.cameras", at + ("id",), text_(at + ("id",), c["id"]))
        if c.get("ip") is not None:
            ip = _norm_ipv4(text_(at + ("ip",), c["ip"]))
            if ip is None:
                bad(at + ("ip",), "ちょうどの IPv4 にしてください（網は endpoints に書く）")
            p["equipment.cameras.ip"].add(ip)
        if c.get("serial") is not None:
            add("equipment.cameras.serial", at + ("serial",), text_(at + ("serial",), c["serial"]))

    for i, e in enumerate(listed(("endpoints",), top.get("endpoints"))):
        at = ("endpoints", i)
        if isinstance(e, dict):
            # **網で許すのは、 本当に要るときだけ。** 理由を書かせ、 広すぎる網は断る。
            m = mapping(at, e, ("network", "reason"), ("network", "reason"))
            text_(at + ("reason",), m["reason"])
            try:
                net = ipaddress.IPv4Network(text_(at + ("network",), m["network"]))
            except ValueError:
                bad(at + ("network",), "IPv4 の網（例: 192.0.2.0/28。 端の数は 0）にしてください")
            if net.prefixlen < MIN_PREFIX:
                bad(at + ("network",), f"網が広すぎます（/{MIN_PREFIX} か、それより狭くしてください）")
            if len(p.networks) >= MAX_NETWORKS:
                bad(at, f"網は {MAX_NETWORKS} 個までにしてください（ちょうどの値で書く）")
            add("endpoints.network", at + ("network",), str(net))
            p.networks.append(net)
            continue
        s = text_(at, e)
        if "/" in s:
            bad(at, "網は network: と reason: の対応表で書いてください")
        h = _norm_host(s)
        if h is None:
            bad(at, "ちょうどの IPv4 か host 名にしてください")
        add("endpoints", at, h)

    plc = mapping(("plc",), top.get("plc") or {}, ("endpoints", "addresses"))
    texts("plc.endpoints", ("plc", "endpoints"), plc.get("endpoints"),
          _norm_endpoint, "host:port の形にしてください")
    texts("plc.addresses", ("plc", "addresses"), plc.get("addresses"))
    if not p.caps["plc"] and (p["plc.endpoints"] or p["plc.addresses"]):
        bad(("plc",), "capabilities.plc が false なのに、 PLC の宛先か番地があります")

    texts("triggers", ("triggers",), top.get("triggers"))
    texts("faces", ("faces",), top.get("faces"))
    # 製品の名前（新しい形の recipes/products/ のファイルの名前と product。 #171）
    texts("products", ("products",), top.get("products"))
    texts("extensions", ("extensions",), top.get("extensions"))

    cf = mapping(("config_files",), top.get("config_files") or {}, ("extra",))
    for i, x in enumerate(listed(("config_files", "extra"), cf.get("extra"))):
        at = ("config_files", "extra", i)
        x = mapping(at, x, ("path", "reason"), ("path", "reason"))
        text_(at + ("reason",), x["reason"])
        path = text_(at + ("path",), x["path"])
        if (posixpath.normpath(path) != path or not path.startswith(EXTRA_DIRS)
                or "\\" in path or ".." in path.split("/")):
            bad(at + ("path",), "config/ か、 新しい形の recipes/・machines/ の下の、 そのままの道"
                "（.. や // を使わない）にしてください")
        if path.startswith(PDM_DIR + "defaults/"):
            bad(at + ("path",), f"{PDM_DIR}defaults/ は Core の既定の置き場なので、 宣言できません")
        add("config_files.extra", at + ("path",), path)
    return p


def _schema_path(path: tuple) -> str:
    """宣言の中の場所。 **鍵は宣言の決まった名前だけを出す**（知らない鍵は出さない）。"""
    out = []
    for x in path:
        if isinstance(x, int):
            out.append(f"[{x}]")
        else:
            out.append(("." if out else "") + (x if x in _SCHEMA_WORDS else "<*>"))
    return "".join(out) or "（宣言の全体）"


# ---------------------------------------------------------------- 設定のファイル


#: 根の置き場のうち、 大文字小文字の書き違い（`Config/`・`DEV/`・`Docs/`・`Evaluation/` など）も見る物（#182。 docs は #399。
#: evaluation は #404）。
_CASE_TOPS = ("config", "dev", DOCS, EVAL)


#: git の pathspec の印の扱いを変える環境の変数（一覧を引くときは外す。 #182）。
_PATHSPEC_ENV = ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS",
                 "GIT_ICASE_PATHSPECS")


def _is_case_stray(top: str) -> bool:
    return top.lower() in _CASE_TOPS and top not in _CASE_TOPS


def list_files(root: Path) -> "list[str]":
    """config/・deploy/・deployment/・validation/・dev/・versions.yaml・docs/・evaluation/ と、 新しい形の recipes/・machines/ の、
    追跡しているもの + まだ add していない新しいもの（.gitignore で外れる物は載らない）。

    git のリポジトリでなければ、 フォルダをたどる（リンクはたどらず、 一覧に載せて断る）。
    """
    return list_files_and_strays(root)[0]


def list_files_and_strays(root: Path) -> tuple:
    """`(list_files の一覧, 根の config・dev・docs・evaluation の大文字小文字の書き違いの名前)`（#182。 docs は #399。
    evaluation は #404）。

    書き違いは、 同じ `git ls-files` の呼び出しで、 config・dev・docs・evaluation の pathspec に大文字小文字を問わない
    印（`:(icase)`）を付けて引く（呼び出しの数を増やさない）。 Git でなければ、 根の名前を見る。
    """
    specs = (":(icase)config", "deploy", "deployment", "validation", ":(icase)dev",
             "versions.yaml", ":(icase)" + DOCS, ":(icase)" + EVAL) + NEW_DIRS
    if (root / ".git").exists():
        # pathspec の印の扱いを変える環境の変数（`GIT_LITERAL_PATHSPECS` など）を外す。 残すと `:(icase)` が
        # 効かず、 config/・dev/ が一覧に載らずに黙って通る（#182 の Reviewer B の所見）
        env = {k: v for k, v in os.environ.items() if k not in _PATHSPEC_ENV}
        seen: "set[bytes]" = set()
        for extra in ((), ("--others", "--exclude-standard")):
            r = subprocess.run(["git", "ls-files", "-z", *extra, "--", *specs],
                               cwd=root, capture_output=True, env=env)
            if r.returncode != 0:
                raise Stop("git", "git の一覧を読めません")
            seen.update(raw for raw in r.stdout.split(b"\0") if raw)
        files, strays = [], set()
        for rel in (os.fsdecode(raw) for raw in seen):
            top = rel.split("/", 1)[0]
            if _is_case_stray(top):
                strays.add(top)
            else:
                files.append(rel)
        return sorted(files), sorted(strays)
    strays = sorted(n for n in os.listdir(root) if _is_case_stray(n))
    out = ["versions.yaml"] if os.path.lexists(root / "versions.yaml") else []
    for top in ("config", "deploy", "deployment", "validation", "dev", DOCS, EVAL) + NEW_DIRS:
        if os.path.islink(root / top):
            out.append(top)                  # 根の外を読まない
            continue
        for d, dirs, files in os.walk(root / top):
            rel_d = Path(d).relative_to(root).as_posix()
            links = [n for n in dirs if os.path.islink(os.path.join(d, n))]
            out.extend(f"{rel_d}/{n}" for n in links + files)
            dirs[:] = [n for n in dirs if n not in links]
    return sorted(out), strays


def _read(root: Path, rel: str) -> str:
    p = root / rel
    try:
        if p.stat().st_size > MAX_FILE_BYTES:
            raise Stop("config-size", "大きすぎて読めません", rel)
        return p.read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        raise Stop("config-read", "ファイルを読めません", rel) from None


class _Pairs(list):
    """JSON の対応表を、 鍵の重複も含めて並びのまま持つ。"""


class JsonDoc:
    """設定の JSON 1 つ。 構造（dict）と、 鍵と値の 1 つずつの行。"""

    def __init__(self, rel: str, text: str) -> None:
        self.rel = rel
        try:
            self.data = json.loads(text)
            pairs = json.loads(text, object_pairs_hook=_Pairs)
        except json.JSONDecodeError as e:
            raise Stop("config-json", f"設定の JSON を読めません（{e.lineno} 行目）", rel) from None
        except RecursionError:
            raise Stop("config-json", "設定の JSON の入れ子が深すぎます", rel) from None
        nl = [m.start() for m in re.finditer("\n", text)]
        it = iter([(m.group(0), bisect.bisect_left(nl, m.start()) + 1)
                   for m in _JSON_SCALAR.finditer(text)])
        #: (種類, 道, 値, 行)。 種類は "key" か "value"。 道は鍵と番号の組。
        self.entries: "list[tuple[str, tuple, object, int | None]]" = []
        aligned = self._walk(pairs, (), it, 0) and next(it, None) is None
        if not aligned:
            # 行を取り違えるくらいなら、 行を出さない（値の照合はそのまま行う）。
            self.entries = [(k, p, v, None) for k, p, v, _ in self.entries]

    def _walk(self, node, path: tuple, it, depth: int) -> bool:
        """並びのまま鍵と値を並べ、 字句の列と行を合わせる。 合わなければ False。"""
        if depth > MAX_DEPTH:
            raise Stop("config-json", "設定の JSON の入れ子が深すぎます", self.rel)
        ok = True
        if isinstance(node, _Pairs):
            seen = set()
            for k, v in node:
                tok = next(it, None)
                ok = ok and tok is not None and tok[0].startswith('"')
                # **同じ鍵を断る。** 読まれるのは後に書いた値だけで、 先の値（別の案件の
                # 表など）が照らされずに残る（宣言の YAML と同じ決まり）。
                if k in seen:
                    at = f"（{tok[1]} 行目）" if ok and tok else ""
                    raise Stop("config-json", f"同じ鍵が 2 回あります{at}", self.rel)
                seen.add(k)
                self.entries.append(("key", path + (k,), k, tok[1] if tok else None))
                ok = self._walk(v, path + (k,), it, depth + 1) and ok
        elif isinstance(node, list):
            for i, v in enumerate(node):
                ok = self._walk(v, path + (i,), it, depth + 1) and ok
        else:
            tok = next(it, None)
            ok = tok is not None and tok[0].startswith('"') == isinstance(node, str)
            self.entries.append(("value", path, node, tok[1] if tok else None))
        return ok

    def line(self, kind: str, path: tuple) -> "int | None":
        for k, p, _, ln in self.entries:
            if k == kind and p == path:
                return ln
        return None


_YAML_TAG = "tag:yaml.org,2002:"
#: レシピと機体の設定の YAML で受け付ける型。 ほか（`!!binary`・`!!set`・`!!omap` など）は断る。
_YAML_SCALARS = frozenset(_YAML_TAG + t for t in ("str", "int", "float", "bool", "null", "timestamp"))
#: 書いたままの字で照らす型（YAML 1.1 では、 先頭が 0 の数が 8 進として読まれ、 宣言の製造番号や番地と食い違う）。
_YAML_AS_WRITTEN = frozenset(_YAML_TAG + t for t in ("int", "float", "timestamp"))


class YamlDoc:
    """レシピと機体の設定の YAML 1 つ（新しい形。 #171）。 `JsonDoc` と同じ形（構造と、 鍵と値の 1 つずつの行）。

    宣言と同じく、 別名（`*`）・`<<`・同じ鍵の重複・文字でない鍵を断る（後に書いた値だけが読まれて先の値が
    照らされずに残る形と、 鍵に書いた値が欄に出る形を作らない）。 知らない型も断る。 数と日付の値は、
    `entries` には書いたままの字で持つ（`data` は読んだ型のまま）。
    """

    def __init__(self, rel: str, text: str, yaml) -> None:
        self.rel = rel
        #: (種類, 道, 値, 行)。 `JsonDoc.entries` と同じ。
        self.entries: "list[tuple[str, tuple, object, int | None]]" = []
        try:
            loader = yaml.SafeLoader(text)           # 使えない文字（制御文字など）はここで断られる
        except yaml.YAMLError:
            raise Stop("config-yaml", "設定の YAML を読めません（使えない文字があります）", rel) from None
        try:
            node = loader.get_single_node()
            if node is None:
                raise Stop("config-yaml", "設定の YAML が空です", rel)
            self._walk(node, (), 0, set(), loader, yaml)
            self.data = loader.construct_document(node)
        except Stop:
            raise
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
            where = f"（{mark.line + 1} 行目あたり）" if mark is not None else ""
            raise Stop("config-yaml", f"設定の YAML を読めません{where}", rel) from None
        except (ValueError, RecursionError):
            raise Stop("config-yaml", "設定の YAML を読めません（値の形か入れ子の深さ）", rel) from None
        finally:
            loader.dispose()

    def _walk(self, node, path: tuple, depth: int, visited: set, loader, yaml) -> None:
        """node の木をたどって、 形を確かめ、 鍵と値を並べる（値は出さない）。"""
        line = node.start_mark.line + 1
        if depth > MAX_DEPTH:
            raise Stop("config-yaml", "設定の YAML の入れ子が深すぎます", self.rel)
        # 別名は、 指した先と同じ node になる（2 度目に来たら別名）
        if id(node) in visited:
            raise Stop("config-yaml", f"別名（*）は使えません（{line} 行目）", self.rel)
        visited.add(id(node))
        if isinstance(node, yaml.MappingNode):
            if node.tag != _YAML_TAG + "map":
                raise Stop("config-yaml", f"使えない型です（{line} 行目）", self.rel)
            names: "set[str]" = set()
            for kn, vn in node.value:
                at = kn.start_mark.line + 1
                if kn.tag == _YAML_TAG + "merge":
                    raise Stop("config-yaml", f"`<<` は使えません（{at} 行目）", self.rel)
                if not isinstance(kn, yaml.ScalarNode) or kn.tag != _YAML_TAG + "str":
                    raise Stop("config-yaml", f"鍵は文字にしてください（{at} 行目）", self.rel)
                if kn.value in names:
                    raise Stop("config-yaml", f"同じ鍵が 2 回あります（{at} 行目）", self.rel)
                names.add(kn.value)
                self.entries.append(("key", path + (kn.value,), kn.value, at))
                self._walk(vn, path + (kn.value,), depth + 1, visited, loader, yaml)
        elif isinstance(node, yaml.SequenceNode):
            if node.tag != _YAML_TAG + "seq":
                raise Stop("config-yaml", f"使えない型です（{line} 行目）", self.rel)
            for i, item in enumerate(node.value):
                self._walk(item, path + (i,), depth + 1, visited, loader, yaml)
        else:
            if node.tag not in _YAML_SCALARS:
                raise Stop("config-yaml", f"使えない型です（{line} 行目）", self.rel)
            value = node.value if node.tag in _YAML_AS_WRITTEN else loader.construct_object(node)
            self.entries.append(("value", path, value, line))

    line = JsonDoc.line


class _View:
    """設定の中の 1 つの節（新しい形の `profile`）を、 撮像側の案件の設定と同じに照らすための見え方。

    道は節の中の道。 所見の欄には、 照らす側（`Checker._at`）が節の道を前に足す。
    """

    def __init__(self, doc, at: tuple) -> None:
        n = len(at)
        self.rel, self.data = doc.rel, _get(doc.data, at)
        self.entries = [(k, p[n:], v, ln) for k, p, v, ln in doc.entries if len(p) > n and p[:n] == at]

    line = JsonDoc.line


def _case_forbidden(path: tuple, data) -> bool:
    """`recipes/case.yaml` の鍵が、 `profile` に書かない鍵か（機体だけの鍵・開発の機体だけが書ける鍵・
    組み立て器が組む鍵）。 **鍵があれば断る**（値が空でも、 値の型によらず。 値が Git に入る前に止める）。"""
    if len(path) < 2 or path[0] != "profile":
        return False
    p = path[1:]
    if p[0] in DEV_ROOT_KEYS:
        return True                                      # 開発の機体だけが書ける鍵（下の鍵も）
    if len(p) == 1:
        return p[0] in CASE_ASSEMBLED or p[0] == "paths"
    if p[0] == "camera" and len(p) == 3:
        return p[2] in CASE_CAMERA_KEYS or (p[2] == "sdk" and _get(data, path) == "file")
    return p in CASE_MACHINE_PATHS


def _machine_allowed(p: tuple, value, dev: bool) -> bool:
    """機体の設定の `profile` の鍵（`profile` の下の道）が、 機体に書ける鍵か。 **一覧に無い鍵は通さない**。"""
    if p[0] in DEV_ROOT_KEYS:
        return dev and (len(p) == 1 or p in DEV_PATHS)  # 開発の機体だけ。 下は決まった鍵だけ
    if len(p) == 1:
        return p[0] in MACHINE_ROOT_KEYS
    if p[0] == "camera":
        if len(p) == 2:
            return True                                  # 役（名前は S3 で照らす）
        if len(p) != 3:
            return False
        if p[2] in MACHINE_CAMERA_KEYS:
            return True
        return dev and (p[2] in DEV_CAMERA_KEYS or (p[2] == "sdk" and value == "file"))
    if p[0] == "paths":
        return len(p) == 2 and p[1] != "work"            # paths.work は組み立て器が組む
    return p in MACHINE_PATHS


def _stray_new_place(root: Path, rel: str) -> bool:
    """`recipes/case.yaml` が無いのに、 新しい形にしか無いファイルか（`machines/`・`recipes/products/` の中身と、
    `recipes/case.yml` のような case.yaml の書き違い）。 説明の .md と空の .gitkeep は除く。"""
    parts, p = rel.split("/"), root / rel
    if parts[-1].endswith(".md") or (parts[-1] == ".gitkeep" and not os.path.islink(p)
                                     and p.is_file() and p.stat().st_size == 0):
        return False
    if parts[0] == "machines" or parts[:2] == ["recipes", "products"]:
        return True
    return len(parts) >= 2 and parts[0] == "recipes" and parts[1].casefold().split(".")[0] == "case"


def _product_forbidden(path: tuple) -> bool:
    """製品のレシピの鍵が、 「レシピに書かない鍵」か。"""
    if path in PRODUCT_PATHS:
        return True
    top = path[1:] if path[:1] == ("capture",) else path
    return len(top) == 1 and top[0] in PRODUCT_TOP_KEYS


def _placeholder_path(value: str) -> bool:
    """見本の道が、 値の代わりの形（`/path/to/...`）か。 `..` で外へ出る道は、 その形とみなさない。"""
    n = posixpath.normpath(value)
    return n == PLACEHOLDER_ROOT or n.startswith(PLACEHOLDER_ROOT + "/")


#: 撮像側の案件の設定らしいものの鍵。 PDM の置き場では、 撮像側にしか無い鍵だけで見る
#: （PDM の `camera` などの節を、 撮像側の設定と取り違えない）。
_IA_KEYS = ("camera", "shot", "face_dict", "plc")
_IA_ONLY_KEYS = ("_profile", "face_dict", "plc")


def _is_ia_config(rel: str, data) -> bool:
    """撮像側の案件の設定らしいもの（決まった場所の照合と S2・S3 を当てる）。

    撮像側の置き場の外へ写した構成も見る（PDM の置き場に置いたものも）。 開発の機体だけの
    設定（S6）は、 撮像側の案件の設定そのもの（対応表でなければ照らせないので止める）。
    """
    if rel == IA_MAIN or rel.startswith(DEV_IA_DIR):
        return True
    if not isinstance(data, dict):
        return False
    keys = _IA_ONLY_KEYS if rel.startswith(PDM_DIR) else _IA_KEYS
    return any(k in data for k in keys)


def _is_trigger_entry(v) -> bool:
    """`shot_request` の中の 1 つが、 トリガの項目か（信号の集まり）。

    信号は `{"bit": .., "data": ..}`、 トリガの項目は信号の集まり
    （`{"<信号>": {"bit": .., "data": ..}, ..}`）。 **信号の名前の一覧を持たない**
    （Core の内部の名前を写すと、 Core を直したときに食い違う）。
    """
    return (isinstance(v, dict) and bool(v) and "bit" not in v and "data" not in v
            and all(isinstance(x, dict) for x in v.values()))


def _scalar_text(v) -> "str | None":
    """照らす値の文字（数や小数で書かれた番号・番地も文字にして、 素通りさせない）。
    空や真偽は None。"""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return str(v)
    return v if isinstance(v, str) and v else None


def _get(data, path: tuple):
    for k in path:
        if isinstance(data, dict) and k in data:
            data = data[k]
        elif isinstance(data, list) and isinstance(k, int) and k < len(data):
            data = data[k]
        else:
            return None
    return data


class Checker:
    """1 つのリポジトリを照らす。"""

    def __init__(self, root: Path, prof: Profile) -> None:
        self.root, self.prof = root, prof
        self.findings: "list[Finding]" = []
        self.notes: "list[Finding]" = []
        #: D で読まなかった読まない形のファイル（参考。 #395。 Git の根では .gitignore で外れていない物、
        #: Git でない根では外れる物も。 #399）。
        self.unread: "list[Finding]" = []
        #: 根が Git の作業ツリーか（一覧を Git から引いたか。 参考の文を替える。 #399）。 `run` で決める。
        self.in_git = True
        #: 書いていないので照らさなかったもの（推測しない）。 (能力の名前, ファイル)
        self.skipped: "list[tuple[str, str]]" = []
        self.used: "dict[str, set]" = {k: set() for k in CATEGORIES}
        self.files: "list[str]" = []
        self.allowed: "set[str]" = set()
        self.counts = {"config": 0, "refs": 0, "records": 0, "dev": 0, "new": 0, "docs": 0, "evaluation": 0}
        #: 新しい形（`recipes/case.yaml` がある。 #171）か。 `run` で決める。
        self.new_form = False
        #: 前の形で主の設定が無いとき、 主の設定の代わりに照らす開発の機体だけの設定（#182）。 `run` で決める。
        self.dev_main: "list[str]" = []
        #: 所見の欄の前に足す道（新しい形の `profile` の中を、 撮像側の設定と同じに照らすとき）。
        self._at: tuple = ()
        self._endpoints = prof.endpoints()
        self._names = prof.names()
        self._faces = prof.face_names()

    def add(self, code: str, rel: str, line=None, field=None) -> None:
        if field is not None and self._at:
            field = self._at + tuple(field)
        self.findings.append(Finding(code, rel, line, field))

    def member(self, cat: str, value: str, code: str, rel: str, line, path) -> None:
        """`value` が宣言の `cat` にあるか。 無ければ所見。"""
        if value in self.prof[cat]:
            self.used[cat].add(value)
        else:
            self.add(code, rel, line, path)

    # ---- 層 1 の照合

    def endpoint_ok(self, raw: str, prefix: "str | None" = None) -> bool:
        """IPv4 か host 名（`prefix` があれば網）が、 宣言の宛先か一般の値か。"""
        ip = _norm_ipv4(raw)
        if ip is None:
            h = _norm_host(raw)
            return h is not None and self._use_endpoint(h)
        if _generic_ip(ip):
            return True
        if prefix is not None:
            try:
                net = ipaddress.IPv4Network(f"{ip}/{prefix}", strict=False)
            except ValueError:
                return False
            # 端の数が 0 なら網。 `192.0.2.10/24` のような書き方は、 その IP として照らす
            if str(net.network_address) == ip and net.prefixlen < 32:
                hit = [n for n in self.prof.networks if net.subnet_of(n)]
                self.used["endpoints.network"].update(str(n) for n in hit)
                return bool(hit)
        if self._use_endpoint(ip):
            return True
        hit = [n for n in self.prof.networks if ipaddress.IPv4Address(ip) in n]
        self.used["endpoints.network"].update(str(n) for n in hit)
        return bool(hit)

    def _use_endpoint(self, h: str) -> bool:
        if h not in self._endpoints:
            return False
        for cat in ("equipment.cameras.ip", "endpoints"):
            if h in self.prof[cat]:
                self.used[cat].add(h)
        self.used["plc.endpoints"].update(
            e for e in self.prof["plc.endpoints"] if e.rsplit(":", 1)[0] == h)
        return True

    def name_ok(self, token: str) -> bool:
        """`trig_` で始まる語が、 宣言したトリガ・面か。 `<名>__region...` は前半を見る
        （`__` の後ろが region で始まるときだけ。 `<名>__<別の名前>` は通さない）。"""
        if token in CORE_TRIG_KEYS:
            return True
        head, sep, rest = token.partition("__")
        for t in ((token, head) if sep and rest.startswith("region") else (token,)):
            if t in self._names:
                for cat in ("triggers", "faces"):
                    self.used[cat].update(x for x in self.prof[cat] if t in (x, _base(x)))
                return True
        return False

    def generic(self, rel: str, kind: str, path: tuple, value, line,
                code_ip: str, code_name: str, sink: "list[Finding]") -> None:
        """決まった場所の外を照らす（補い）: IPv4 と `trig_` で始まる語。 鍵も値も見る。"""
        if not isinstance(value, str):
            return
        for m in _IPV4.finditer(value):
            if not self.endpoint_ok(m.group(1), m.group(2)):
                sink.append(Finding(code_ip, rel, line, path))
        for m in _TRIG.finditer(value):
            if not self.name_ok(m.group(0)):
                sink.append(Finding(code_name, rel, line, path))

    # ---- S1: config/ の下のファイル

    def s1(self, rel: str) -> "str | None":
        """許されないなら所見の符号。 許されるなら None。 **知らないものは黙って通さない。**"""
        name = rel.rsplit("/", 1)[-1]
        if os.path.islink(self.root / rel):
            return "S1-link"
        if name == ".gitkeep":
            return None if (self.root / rel).stat().st_size == 0 else "S1-file"
        if name.endswith(".md"):
            return None
        if rel.startswith(PDM_DIR + "defaults/"):
            return "S1-defaults"                         # 宣言しても許さない
        if rel in self.prof["config_files.extra"]:
            self.used["config_files.extra"].add(rel)
            return None
        if rel.startswith(IA_DIR) and "/" not in rel[len(IA_DIR):]:
            if name in IA_FIXED:
                return None
            if name.endswith(".json") and self._face_file_name(name[:-len(".json")]):
                return None
            return "S1-file"
        if rel.startswith(PDM_DIR):
            parts = rel[len(PDM_DIR):].split("/")
            if any(part.startswith(".") for part in parts):
                return "S1-file"                         # 配る道具が黙って飛ばす
            if not rel.endswith(PDM_SUFFIXES):
                return "S1-file"                         # 配る道具が配らない
            if len(parts) == 1 and parts[0] in PDM_FIXED:
                return None
            if parts[0] in PDM_FACE_DIRS:
                return None                              # 名前は S3 で照らす
        return "S1-file"                                 # 決まった置き場の外

    def _face_file_name(self, stem: str) -> bool:
        """面ごとの設定のファイルの名前（`<面>` か `<面>__region...`）が宣言の面か。"""
        nm, sep, rest = stem.partition("__")
        if nm not in self._faces or (sep and not rest.startswith("region")):
            return False
        self.used["faces"].update(x for x in self.prof["faces"] if nm in (x, _base(x)))
        return True

    # ---- S6: dev/config/ の下のファイル（#156）

    def s6(self, rel: str) -> "str | None":
        """許されないなら所見の符号。 許されるなら None。 **知らないものは黙って通さない。**"""
        name = rel.rsplit("/", 1)[-1]
        if os.path.islink(self.root / rel):
            return "S6-link"
        if name == ".gitkeep":
            return None if (self.root / rel).stat().st_size == 0 else "S6-file"
        if name.endswith(".md"):
            return None
        rest = rel[len(DEV_IA_DIR):] if rel.startswith(DEV_IA_DIR) else "/"
        if "/" not in rest and name.endswith(".json") and not name.startswith("."):
            return None
        return "S6-file"

    # ---- 前の形で主の設定が無いとき（#182）

    def _old_config_absent(self) -> bool:
        """前の形の主の設定の置き場 `config/` に、 説明（.md と空の .gitkeep）のほかが無いか。

        **迷う形は「ある」とみなす**（リンク・Git の外の主の設定も）。 据え付けの設定を書きかけた・
        消し忘れた形を、 開発の機体だけの設定で代えて通さない。
        """
        root = self.root
        if os.path.lexists(root / IA_MAIN):
            return False        # Git の外（.gitignore など）の主の設定も、 あるとみなす
        for rel in self.files:
            if rel != "config" and not rel.startswith("config/"):
                continue
            p, name = root / rel, rel.rsplit("/", 1)[-1]
            if os.path.islink(p) or not (name.endswith(".md")
                                         or (name == ".gitkeep" and p.stat().st_size == 0)):
                return False
        return True

    def _dev_mains(self) -> "list[str]":
        """主の設定の代わりに照らす、 開発の機体だけの設定（S6 で置いてよい
        `DEV_IA_DIR` の `<名前>.json`。 置いてあるものすべて）。

        置き場の途中（`dev`・`dev/config`・`DEV_IA_DIR`）がリンクなら、 代わりにしない
        （Git の一覧にあるファイルを、 リンクの先で読まない）。
        """
        root = self.root
        if any(os.path.islink(root / d) for d in ("dev", DEV_DIR[:-1], DEV_IA_DIR[:-1])):
            return []
        return [rel for rel in self.files
                if rel.startswith(DEV_IA_DIR) and rel.endswith(".json")
                and self.s6(rel) is None and (root / rel).is_file()]

    # ---- S2・S3（撮像側の案件の設定）

    def ia_config(self, rel: str, doc: JsonDoc, main: bool) -> None:
        d, prof = doc.data, self.prof
        if not isinstance(d, dict):
            raise Stop("config-field", "設定の全体が対応表ではありません", rel)
        # 開発の機体だけの設定（S6）は、 宣言で使うものを切ってよい（PLC・NAS の無い開発の機体）。
        # 前の形で主の設定が無く、 主の設定の代わりに照らすとき（#182。 `main` が真）も同じ
        dev = rel.startswith(DEV_IA_DIR)
        why = ("開発の機体では主の設定として読まれ、 主の設定の代わりに照らしています" if dev
               else "Core の配る道具も止める形です")

        # S2: 使うかどうか。 **書いていないものを推測しない。** 主の設定で、 Core の
        # 配る道具も止める形（節が無い、 plc.enabled・ai.enabled が真偽でない）は 2 で止める。
        for cap in ("plc", "nas", "ai"):
            if cap not in d and not main:
                continue
            sec = d.get(cap)
            enabled = sec.get("enabled") if isinstance(sec, dict) else None
            line = doc.line("key", (cap,))
            if main and cap not in d:
                raise Stop("config-field", f"{cap} の節がありません（{why}）", rel)
            if dev and not isinstance(enabled, bool):
                # 開発の機体では主の設定として読まれる。 真偽でない値を照らさずに通さない
                self.add("S6-enabled", rel, doc.line("value", (cap, "enabled")) or line, (cap, "enabled"))
                continue
            if main and cap != "nas" and not isinstance(enabled, bool):
                raise Stop("config-field", f"{cap}.enabled を true か false で書いてください"
                           "（Core の配る道具も止める形です）", rel)
            if cap == "plc":
                if not prof.caps["plc"]:
                    # **PLC を使わない案件に、 PLC の表を残さない**（起きたことの 2 つ目）。
                    if not (isinstance(sec, dict) and list(sec) == ["enabled"]
                            and sec["enabled"] is False):
                        self.add("S2-plc", rel, line, ("plc",))
                elif main and not dev and enabled is not True:
                    self.add("S2-plc-enabled", rel, line, ("plc", "enabled"))
            elif not isinstance(enabled, bool):
                self.skipped.append((cap, rel))          # 照らさずに、 そう言う
            elif enabled is not prof.caps[cap] and not (dev and enabled is False):
                self.add(f"S2-{cap}", rel, doc.line("value", (cap, "enabled")) or line,
                         (cap, "enabled"))

        # S3: 構成の名前と、 検査の性質（Core と同じく flow か inspection のどちらか一方）
        if "_profile" in d:
            v = d["_profile"]
            if isinstance(v, str) and v in prof["project.profiles"]:
                self.used["project.profiles"].add(v)
            else:
                self.add("S3-profile", rel, doc.line("value", ("_profile",)), ("_profile",))
        has_flow, has_ins = "flow" in d, "inspection" in d
        if main and has_flow == has_ins:
            raise Stop("config-field", f"flow か inspection のどちらか一方を書いてください（{why}）", rel)
        if has_flow and d["flow"] != prof.flow:
            self.add("S3-flow", rel, doc.line("value", ("flow",))
                     or doc.line("key", ("flow",)), ("flow",))
        if has_ins and d["inspection"] != prof.inspection:
            self.add("S3-flow", rel, doc.line("key", ("inspection",)), ("inspection",))

        self._plc_endpoint(rel, doc)

    def _plc_endpoint(self, rel: str, doc) -> None:
        """層 1: PLC の宛先（host と port の組で照らす。 ほかの鍵の値は補いで照らす）。"""
        prof = self.prof
        addr = _get(doc.data, ("plc", "address"))
        if isinstance(addr, dict) and addr:
            host, port = addr.get("host"), addr.get("port")
            e = (_norm_endpoint(f"{host}:{port}") if isinstance(host, str)
                 and isinstance(port, int) and not isinstance(port, bool) else None)
            if e is not None and e in prof["plc.endpoints"]:
                self.used["plc.endpoints"].add(e)
            else:
                self.add("L1-plc-endpoint", rel, doc.line("key", ("plc", "address")),
                         ("plc", "address"))

    # ---- 層 1（鍵と値を 1 つずつ）

    def entries(self, rel: str, doc: JsonDoc) -> None:
        """決まった場所は決まった種類で照らし、 ほかは補いで照らす。"""
        ia = _is_ia_config(rel, doc.data)
        for kind, path, value, line in doc.entries:
            if ia and self._known(rel, doc, kind, path, value, line):
                continue
            self.generic(rel, kind, path, value, line, "L1-endpoint", "L1-name",
                         self.findings)

    def _known(self, rel: str, doc: JsonDoc, kind: str, path: tuple, value, line) -> bool:
        """決まった場所なら照らして True。 決まった場所でなければ False。"""
        n, head = len(path), (path[0] if path else None)
        # S3: カメラの id（camera と shot の鍵）、 面の名前（face_dict の鍵）
        if kind == "key" and n == 2 and head in ("camera", "shot"):
            self.member("equipment.cameras", path[1], "S3-camera", rel, line, path)
            return True
        if kind == "key" and n == 2 and head == "face_dict":
            self.member("faces", path[1], "S3-face", rel, line, path)
            return True
        if kind == "value" and path == ("_profile",):
            return True                                  # S3 で照らした
        # 層 1: カメラの宛先と製造番号
        if kind == "value" and n == 3 and head == "camera" and path[2] == "ip_address":
            if isinstance(value, str) and value and not self.endpoint_ok(value):
                self.add("L1-endpoint", rel, line, path)
            return True
        if kind == "value" and n == 3 and head == "camera" and path[2] == "serial_number":
            s = _scalar_text(value)
            if s is not None:
                self.member("equipment.cameras.serial", s, "L1-serial", rel, line, path)
            return True
        # 層 1: トリガ（`triggers` の一覧と、 PLC の `shot_request` の項目）
        if (kind == "value" and n >= 2 and path[-2] == "triggers"
                and isinstance(path[-1], int) and isinstance(value, str)):
            self.member("triggers", value, "L1-trigger", rel, line, path)
            return True
        if head != "plc":
            return False
        if (kind == "key" and n >= 3 and path[-2] == "shot_request"
                and _is_trigger_entry(_get(doc.data, path))):
            self.member("triggers", path[-1], "L1-trigger", rel, line, path)
            return True
        # 層 1: PLC の宛先（ia_config で host と port の組を照らした）と番地
        if kind == "value" and n == 3 and path[1] == "address" and path[2] in ("host", "port"):
            return True
        if kind == "value" and isinstance(path[-1], str) and path[-1] in ("data", "start", "end"):
            s = _scalar_text(value)
            if s is not None:
                self.member("plc.addresses", s, "L1-plc-address", rel, line, path)
            return True
        return False

    # ---- S4: deploy/ と versions.yaml が触れる設定のファイル

    def refs(self, rel: str, text: str) -> None:
        by_name: "dict[str, list[str]]" = {}
        for f in self.files:
            if f.startswith("config/"):
                by_name.setdefault(f.rsplit("/", 1)[-1], []).append(f)
        for i, ln in enumerate(text.splitlines(), 1):
            for m in _REF_PATH.finditer(ln):
                self.counts["refs"] += 1
                target = posixpath.normpath(m.group(1))
                if not target.startswith("config/"):
                    self.add("S4-not-allowed", rel, i)
                elif target not in self.files:
                    self.add("S4-missing", rel, i)
                elif target not in self.allowed:
                    self.add("S4-not-allowed", rel, i)
            for m in _REF_NAME.finditer(ln):
                self.counts["refs"] += 1
                found = by_name.get(m.group(0), [])
                if not found:
                    self.add("S4-missing", rel, i)
                elif not any(f in self.allowed for f in found):
                    self.add("S4-not-allowed", rel, i)
        # 開発の機体だけの設定は、 行を `\` で続けた命令を 1 つにつないで照らす（`env \` の続きの
        # 行の `-u` を、 `env` の無い `-u` とみなさない）。 所見の行は命令の始めの行
        cmd, start = "", 0
        for i, ln in enumerate(text.splitlines(), 1):
            start = start or i
            if ln.rstrip().endswith("\\"):
                cmd += ln.rstrip()[:-1] + " "
                continue
            if _dev_ref(cmd + ln):
                self.add("S4-dev", rel, start)
            cmd, start = "", 0
        if cmd and _dev_ref(cmd):
            self.add("S4-dev", rel, start)

    def text_lines(self, rel: str, text: str, code_ip: str, code_name: str,
                   sink: "list[Finding]") -> None:
        for i, ln in enumerate(text.splitlines(), 1):
            self.generic(rel, "value", (), ln, i, code_ip, code_name, sink)

    # ---- 新しい形: recipes/ と machines/（#171）

    def s1_new(self, rel: str) -> "str | None":
        """S1（新しい置き場）。 許されないなら所見の符号。 **知らないものは黙って通さない。**"""
        name, parts = rel.rsplit("/", 1)[-1], rel.split("/")
        if os.path.islink(self.root / rel):
            return "S1-new-link"
        if name == ".gitkeep":
            return None if (self.root / rel).stat().st_size == 0 else "S1-new-file"
        if name.endswith(".md") or rel == CASE:
            return None
        plain = not name.startswith(".")
        if len(parts) == 3 and rel.startswith(PRODUCTS_DIR) and name.endswith(".yaml") and plain:
            # 製品の名前: ファイルの名前は製品の名前のまま（宣言した追加のファイルにしても許さない）
            stem = name[:-len(".yaml")]
            if stem in self.prof["products"]:
                self.used["products"].add(stem)
                return None
            return "S3-product"
        if len(parts) == 2 and parts[0] == "machines" and name.endswith(".yaml") and plain:
            return None
        if len(parts) == 3 and rel.startswith(CAPTURE_DIR) and name.endswith(".json") and plain:
            return None
        if rel in self.prof["config_files.extra"]:
            self.used["config_files.extra"].add(rel)
            return None
        return "S1-new-file"

    def new_places(self, docs: "dict[str, JsonDoc]") -> None:
        """新しい置き場のファイルを 1 つずつ照らす（JSON は `docs` に足し、 前の形の設定と同じに照らす）。"""
        root, yaml = self.root, _yaml()
        for rel in self.files:
            if rel not in NEW_DIRS and not rel.startswith(NEW_PREFIXES):
                continue
            code = self.s1_new(rel)
            if code is not None:
                self.add(code, rel)
            p, name = root / rel, rel.rsplit("/", 1)[-1]
            if code == "S1-new-link" or not p.is_file() or (name == ".gitkeep" and code is None):
                continue
            text = _read(root, rel)
            if name.endswith(".md"):
                # **参考だけ**: 説明の中の値（前の形の config/ の説明の .md と同じ）
                self.text_lines(rel, text, "note-endpoint", "note-name", self.notes)
                continue
            self.counts["new"] += 1
            # 層 1（補い）: ファイルの名前の中の `trig_` で始まる語（製品の名前・機体の記号は案件が決める）
            for part in rel.split("/")[1:]:
                if any(not self.name_ok(m.group(0)) for m in _TRIG.finditer(part)):
                    self.add("L1-name", rel)
            if name.endswith(".json"):
                docs[rel] = JsonDoc(rel, text)
            elif name.endswith((".yaml", ".yml")):
                self.new_yaml(rel, YamlDoc(rel, text, yaml))
            else:
                self.text_lines(rel, text, "L1-endpoint", "L1-name", self.findings)

    def new_yaml(self, rel: str, doc: YamlDoc) -> None:
        """レシピと機体の設定の YAML。 置き場で決まる照らしと、 層 1 を当てる。"""
        if not isinstance(doc.data, dict):
            raise Stop("config-field", "設定の全体が対応表ではありません", rel)
        parts = rel.split("/")
        view = None
        if rel == CASE:
            view = self.case_doc(rel, doc)
        elif len(parts) == 3 and rel.startswith(PRODUCTS_DIR) and rel.endswith(".yaml"):
            self.product_doc(rel, doc)
        elif len(parts) == 2 and parts[0] == "machines" and rel.endswith(".yaml"):
            view = self.machine_doc(rel, doc)
        # 層 1: `profile` の中は撮像側の案件の設定と同じ決まった場所で照らし、 ほかは補いで照らす
        for kind, path, value, line in doc.entries:
            if view is not None and len(path) > 1 and path[0] == "profile":
                self._at = ("profile",)
                try:
                    if self._known(rel, view, kind, path[1:], value, line):
                        continue
                finally:
                    self._at = ()
            self.generic(rel, kind, path, value, line, "L1-endpoint", "L1-name", self.findings)

    def _section(self, rel: str, doc: YamlDoc, key: str, required: bool) -> None:
        v = doc.data.get(key)
        if (required or v is not None) and not isinstance(v, dict):
            raise Stop("config-field", f"{key} を対応表で書いてください（照らせないので、 合格にしません）", rel)

    def _shape(self, rel: str, prof, keys: tuple) -> None:
        """照らす鍵の上の段が対応表か（字や一覧で書くと、 下の鍵を照らせない。 照らせないので合格にしない）。
        カメラの役ごとの値も見る（空はよい）。 欄の決まっていない名前は伏せる。"""
        bad = [k for k in keys if _get(prof, k) is not None and not isinstance(_get(prof, k), dict)]
        cams = _get(prof, ("camera",))
        if isinstance(cams, dict):
            bad += [("camera", r) for r, v in cams.items() if v is not None and not isinstance(v, dict)]
        if bad:
            raise Stop("config-field", f"profile.{_field_text(bad[0])} を対応表で書いてください"
                       "（照らせないので、 合格にしません）", rel)

    def case_doc(self, rel: str, doc: YamlDoc) -> _View:
        """`recipes/case.yaml`: S2・S3（`profile` を撮像側の主の設定と同じに）と、 レシピに書かない鍵。"""
        self._section(rel, doc, "case", True)
        self._section(rel, doc, "profile", True)
        self._shape(rel, doc.data["profile"], CASE_SHAPES)
        name = doc.data["case"].get("name")
        if not isinstance(name, str) or not name:
            raise Stop("config-field", "case.name を空でない文字で書いてください（照らす相手が無いので、"
                       " 合格にしません）", rel)
        # S3: 案件の名前（撮像側の案件の設定の名前と `_profile` になる）
        if name in self.prof["project.profiles"]:
            self.used["project.profiles"].add(name)
        else:
            self.add("S3-profile", rel, doc.line("value", ("case", "name")), ("case", "name"))
        view = _View(doc, ("profile",))
        self._at = ("profile",)
        try:
            self.ia_config(rel, view, True)
        finally:
            self._at = ()
        for kind, path, _, line in doc.entries:
            if kind == "key" and _case_forbidden(path, doc.data):
                self.add("R-key", rel, line, path)
        return view

    def product_doc(self, rel: str, doc: YamlDoc) -> None:
        """`recipes/products/<製品>.yaml`: 製品の名前・レシピに書かない鍵・見本帳づくりが決める照合の型。"""
        for key in ("capture", "extract", "judge"):
            self._section(rel, doc, key, False)
        d = doc.data
        if "product" in d:
            s = _scalar_text(d["product"])
            if s is not None and s in self.prof["products"]:
                self.used["products"].add(s)
            else:
                self.add("S3-product", rel, doc.line("value", ("product",))
                         or doc.line("key", ("product",)), ("product",))
        for kind, path, _, line in doc.entries:
            if kind == "key" and _product_forbidden(path):
                self.add("R-key", rel, line, path)
        judge = d.get("judge") or {}
        if judge.get("opt_level") == "auto":
            for k in OPT_PROFILE_KEYS:
                if k in judge:
                    self.add("R-opt", rel, doc.line("key", ("judge", k)), ("judge", k))

    def machine_doc(self, rel: str, doc: YamlDoc) -> _View:
        """`machines/<記号>.yaml`: Git にある開発の機体の設定・機体に書けない鍵・見本の値とデモの宣言。 PLC の宛先（層 1）。"""
        self._section(rel, doc, "profile", False)
        self._shape(rel, doc.data.get("profile"), MACHINE_SHAPES)
        m = doc.data.get("machine")
        kind = m.get("kind") if isinstance(m, dict) else None
        if rel == DEV_EXAMPLE:
            if kind != "dev":
                # 見本は開発の機体の設定の見本（違う kind の見本を写すと、 開発の機体の守りが外れる）
                self.add("M-example-kind", rel, doc.line("value", ("machine", "kind"))
                         or doc.line("key", ("machine",)), ("machine", "kind"))
        else:
            if not isinstance(kind, str) or kind not in MACHINE_KINDS:
                raise Stop("config-field", "machine.kind を installed・shown・dev のどれかで書いてください"
                           "（照らせないので、 合格にしません）", rel)
            if kind == "dev":
                # **開発の機体の設定は Git に置かない**（見本を除く。 開発の機体の守り）
                self.add("M-dev", rel, doc.line("value", ("machine", "kind")), ("machine", "kind"))
        # 機体に書けるのは、 機体だけの鍵・機体で上書きできる鍵（開発の機体と見本は、 開発の機体だけが書ける鍵も）
        dev = rel == DEV_EXAMPLE or kind == "dev"
        # **見本にはデモの宣言（profile.demo）を書かない**（値によらず。 `offered: false`・空・下の鍵だけでも）。 見本を写して
        # 開発の機体の設定を作ると、 人が決めずに宣言が入るため（#375。 2026-12-19 の利用者の決定 a）。 見本でない開発の機体の
        # 設定は今のまま、 デモの宣言を書ける（Git にあれば、 宣言によらず M-dev）
        if rel == DEV_EXAMPLE and "demo" in (doc.data.get("profile") or {}):
            self.add("M-example-demo", rel, doc.line("key", ("profile", "demo")), ("profile", "demo"))
        for k, path, _, line in doc.entries:
            if (k == "key" and len(path) > 1 and path[0] == "profile"
                    and not _machine_allowed(path[1:], _get(doc.data, path), dev)):
                self.add("M-key", rel, line, path)
        # デモで判定する面（profile.demo.faces）は面の名前（文字）の並び（撮像側も、 この形だけを受ける）。 並びでない・
        # 文字でない要素があれば、 要素を照らせないので止める（#416 の 2 回目の Reviewer B の MINOR 1）。 開発の機体だけが
        # 書ける鍵を書ける機体（開発の機体と見本）だけで見る（据え付けた機体と顧客に見せる機体では、 鍵そのものが M-key。
        # 見本では、 鍵そのものが上の M-example-demo）
        faces = _get(doc.data, ("profile", "demo", "faces"))
        if dev and faces is not None and (not isinstance(faces, list)
                                          or any(not isinstance(x, str) for x in faces)):
            raise Stop("config-field", "profile.demo.faces を面の名前（文字）の並びで書いてください"
                       "（照らせないので、 合格にしません）", rel)
        # 各要素は面の名前なので、 face_dict の鍵と同じく宣言の faces で照らす（#416 の Reviewer B の MINOR）
        for k, path, value, line in doc.entries:
            if (k == "value" and len(path) == 4 and path[:3] == ("profile", "demo", "faces")
                    and isinstance(path[3], int) and isinstance(value, str)):
                self.member("faces", value, "S3-face", rel, line, path)
        view = _View(doc, ("profile",))
        self._at = ("profile",)
        try:
            self._plc_endpoint(rel, view)
        finally:
            self._at = ()
        if rel == DEV_EXAMPLE:
            self.example(rel, doc)
        return view

    def example(self, rel: str, doc: YamlDoc) -> None:
        """見本には値を入れない: IPv4（一般の値も）・製造番号・`/path/to/` で始まらない絶対の道を断る。"""
        for kind, path, value, line in doc.entries:
            if kind == "key" and value == "serial_number" and _get(doc.data, path) not in (None, ""):
                self.add("M-example-serial", rel, line, path)
            if not isinstance(value, str):
                continue
            if _IPV4.search(value):
                self.add("M-example-endpoint", rel, line, path)
            if kind == "value" and _ABS_PATH.match(value) and not _placeholder_path(value):
                self.add("M-example-path", rel, line, path)

    def refs_new(self, rel: str, text: str) -> None:
        """S4（新しい形）: deploy/ と versions.yaml が、 開発の固定・見本・Git の外の機体の設定を指さない。"""
        for i, ln in enumerate(text.splitlines(), 1):
            if rel in S4_FILES and ln.lstrip().startswith("#"):
                continue        # versions.yaml の注釈（雛形が、 書かない先として versions.dev.yaml を名指す）
            bad = bool(_DEV_PIN.search(ln))
            for m in _MACHINE_REF.finditer(ln):
                target = posixpath.normpath(m.group(1))
                if target.startswith("machines/") and (target == DEV_EXAMPLE or target not in self.files):
                    bad = True
            if bad:
                self.add("S4-dev", rel, i)

    # ---- 全体

    def run(self) -> None:
        root = self.root
        listed, case_strays = list_files_and_strays(root)
        self.files = [f for f in listed if os.path.lexists(root / f)]
        self.in_git = (root / ".git").exists()
        # 根の docs/ の大文字小文字の書き違い（`Docs/`・`DOCS/` など。 #399）。 D は新しい形でも前の形でも
        # 照らすので、 どちらの形でも、 照らす範囲の外に原稿を置いたまま合格にしない（config/・dev/ と同じ止め方）
        docs_strays = [n for n in case_strays if n.lower() == DOCS]
        if docs_strays:
            raise Stop("config-missing", "根に docs/ の書き違い（大文字小文字）に見える置き場が"
                       f" {len(docs_strays)} つあります。 照らす範囲の外なので、 合格にしません")
        # 根の evaluation/ の書き違い（`Evaluation/` など。 #404）。 E も D と同じく、 どちらの形でも止める
        eval_strays = [n for n in case_strays if n.lower() == EVAL]
        if eval_strays:
            raise Stop("config-missing", "根に evaluation/ の書き違い（大文字小文字）に見える置き場が"
                       f" {len(eval_strays)} つあります。 照らす範囲の外なので、 合格にしません")
        case_strays = [n for n in case_strays if n.lower() not in (DOCS, EVAL)]
        # **新しい形**（#171）: recipes/case.yaml があれば、 レシピと機体の設定を照らす。 前の形の主の設定は
        # 無くてよい（あれば前の形と同じに照らす。 移る間は両方ある）
        self.new_form = CASE in self.files or os.path.lexists(root / CASE)
        if not self.new_form and any(_stray_new_place(root, f) for f in self.files):
            # 新しい置き場があるのに case.yaml が無い（書き違い・置き忘れ）。 前の形として照らすと、
            # recipes/・machines/ を照らさずに通してしまう
            raise Stop("config-missing", f"{CASE} がありません。 新しい形の置き場（machines/・recipes/products/、"
                       " または case.yaml の書き違い）にファイルがあるのに照らせないので、 合格にしません")
        case = root / CASE
        if self.new_form and (CASE not in self.files or os.path.islink(root / "recipes")
                              or os.path.islink(case) or not case.is_file()):
            raise Stop("config-missing", f"{CASE} を読めません（リンク・ファイルでない・Git の外。"
                       " 照らす相手が無いので、 合格にしません）")
        if not self.new_form:
            # 前の形の置き場の、 大文字小文字の書き違い（`Config/`・`DEV/` など。 #182）。 照らす範囲の外に
            # 設定を置いたまま、 小文字の置き場で照らして合格にしない
            stray = case_strays
            if stray:
                raise Stop("config-missing", "根に config/・dev/ の書き違い（大文字小文字）に見える置き場が"
                           f" {len(stray)} つあります。 照らす範囲の外なので、 合格にしません")
        main = root / IA_MAIN
        if not self.new_form and (IA_MAIN not in self.files or os.path.islink(main) or not main.is_file()):
            # 前の形で主の設定が無い（#182）。 据え付けの計画が無く、 開発の機体だけの設定だけを置く案件は、
            # その設定を主の設定の代わりに照らす。 config/ に説明のほかがある・代わりにできる設定が無いなら止める
            absent = self._old_config_absent()
            self.dev_main = self._dev_mains() if absent else []
            if not self.dev_main:
                why = ("置いてよい形（" + DEV_IA_DIR + "<名前>.json。 置き場の途中がリンクでない）の"
                       "開発の機体だけの設定も無い" if absent
                       else "config/ に説明のほかのファイルがあるので、 開発の機体だけの設定で代えない")
                raise Stop("config-missing",
                           f"{IA_MAIN} がありません（{why}。 照らす相手が無いので、 合格にしません）")
        docs: "dict[str, JsonDoc]" = {}
        for rel in self.files:
            if not rel.startswith("config/"):
                continue
            code = self.s1(rel)
            if code is None:
                self.allowed.add(rel)
            else:
                self.add(code, rel)
            name = rel.rsplit("/", 1)[-1]
            if code == "S1-link" or not (root / rel).is_file() or name == ".gitkeep":
                continue
            if name.endswith(".md"):
                # **参考だけ**: 説明の中の値（別の Repository から写すと、 説明にも値が入る）
                self.text_lines(rel, _read(root, rel), "note-endpoint", "note-name", self.notes)
                continue
            self.counts["config"] += 1
            parts = rel.split("/")
            if rel.startswith(PDM_DIR) and len(parts) >= 4 and parts[2] in PDM_FACE_DIRS:
                # S3: 面ごとの設定のファイルの名前（置き場の中にフォルダは作らない）
                if len(parts) != 4 or not self._face_file_name(parts[3].rsplit(".", 1)[0]):
                    self.add("S3-face-file", rel)
            elif not (rel.startswith(IA_DIR) and code is None):
                # 層 1（補い）: ファイルの名前の中の `trig_` で始まる語
                for part in parts[1:]:
                    if any(not self.name_ok(m.group(0)) for m in _TRIG.finditer(part)):
                        self.add("L1-name", rel)
            if name.endswith(".json"):
                docs[rel] = JsonDoc(rel, _read(root, rel))
            elif name.endswith(".txt") or rel in self.prof["config_files.extra"]:
                # NUL を含んでも読む（NUL で中身を照らさせないようにしない）
                self.text_lines(rel, _read(root, rel), "L1-endpoint", "L1-name", self.findings)
        # ---- S6: 開発の機体だけの設定（#156）。 機体へ配らないが、 案件の値が入るので照らす。
        # dev/ そのもの・dev/config そのもののリンクも見る（根の外を読まない）
        for rel in self.files:
            if rel not in ("dev", DEV_DIR[:-1]) and not rel.startswith(DEV_DIR):
                continue
            code = self.s6(rel)
            if code is not None:
                self.add(code, rel)
            name = rel.rsplit("/", 1)[-1]
            if code == "S6-link" or not (root / rel).is_file() or name == ".gitkeep":
                continue
            if name.endswith(".md"):
                self.text_lines(rel, _read(root, rel), "note-endpoint", "note-name", self.notes)
                continue
            self.counts["dev"] += 1
            # 層 1（補い）: ファイルの名前の中の `trig_` で始まる語（名前は案件が決める）
            for part in rel.split("/")[2:]:
                if any(not self.name_ok(m.group(0)) for m in _TRIG.finditer(part)):
                    self.add("L1-name", rel)
            if name.endswith(".json"):
                docs[rel] = JsonDoc(rel, _read(root, rel))
            else:
                self.text_lines(rel, _read(root, rel), "L1-endpoint", "L1-name", self.findings)
        # ---- 新しい形: レシピ（recipes/）と機体の設定（machines/）。 #171
        if self.new_form:
            self.new_places(docs)
        for rel, doc in docs.items():
            if _is_ia_config(rel, doc.data):
                self.ia_config(rel, doc, rel == IA_MAIN or rel in self.dev_main)
            self.entries(rel, doc)
        for rel in self.files:
            if not (rel in S4_FILES or rel == "deploy" or rel.startswith("deploy/")):
                continue
            p = root / rel
            if os.path.islink(p):
                self.add("S4-link", rel)
                continue
            if not p.is_file():
                continue
            text = _read(root, rel)
            if not rel.endswith(".md"):
                self.refs(rel, text)
                if self.new_form:
                    self.refs_new(rel, text)
            if rel.startswith("deploy/"):
                # **参考だけ**（不合格にしない）。 強制するかは、 既存の案件の結果を見て決める。
                self.text_lines(rel, text, "note-endpoint", "note-name", self.notes)
        # ---- S5: 記録。 **記録には値を書かない**（P1-05）ので、 宣言に無い値は不合格
        for rel in self.files:
            if not rel.startswith(RECORD_DIRS) and rel not in ("deployment", "validation"):
                continue
            p = root / rel
            if os.path.islink(p):
                self.add("S5-link", rel)
                continue
            if not p.is_file() or (rel.endswith("/.gitkeep") and p.stat().st_size == 0):
                continue
            self.counts["records"] += 1
            text = _read(root, rel)
            if rel in RECORD_NOTES:
                # **参考だけ**: 置き場の説明（雛形の README）。 手順と証拠の .md は記録と同じに照らす
                self.text_lines(rel, text, "note-endpoint", "note-name", self.notes)
            else:
                # 版（鍵 version の値）は IPv4 とみなさない。 行は変えないので、 行の番号はそのまま
                self.text_lines(rel, _RECORD_VERSION.sub(r"\1\2v\2", text),
                                "S5-endpoint", "S5-name", self.findings)
        self.record_codes()
        self.delivery_docs()

    def delivery_docs(self) -> None:
        """D: 納品書類と社内向けの技術仕様書の置き場（docs/。 development-docs#931。 #436）。 原稿と素材の中の、 宣言に無い
        IPv4 と `trig_` の語は不合格（記録〔S5〕と同じ照らし。 説明の .md も参考にしない）。 画像・PDF・Office の資料・zip は読まない
        （数を参考に出す）。 文字の形でなく中身の初めに NUL のあるファイルは、 大きさによらず少しずつ読んで照らし、
        当たらなければ数を参考に出す。 リンクと submodule は断る。
        E: 評価の記録の置き場（evaluation/。 #404）も、 同じ照らし方で照らす（所見の符号の頭が E）。"""
        root = self.root
        for rel in self.files:
            area = _text_area(rel)
            if area is None:
                continue
            p = root / rel
            if os.path.islink(p):
                self.add(f"{area}-link", rel)
                continue
            if p.is_dir():
                # Git の一覧に載るフォルダは、 submodule（gitlink）か、 add していない入れ子の Repository
                # （`--others` が `<道>/` で出す）。 中は別の Repository で照らせないので、 黙って飛ばさずに断る（#399）
                self.add(f"{area}-submodule", rel.rstrip("/"))
                continue
            name = rel.rsplit("/", 1)[-1]
            if not p.is_file() or (name == ".gitkeep" and p.stat().st_size == 0):
                continue
            if _docs_skipped(name):
                # 読まない（文字でない）。 黙って飛ばさず、 参考として数を出す（作業場所では Git に入れない形）
                self.unread.append(Finding(f"{area}-unread", rel))
                continue
            # 文字の形でなく、 中身の初めに NUL がある（字形・.odt・動画など、 並びに無い文字でない形。 #399）。
            # 文字の形（.md・.yaml など）は、 NUL があっても今までどおり文字として照らす（Reviewer B の MAJOR 1）
            binary = not _docs_text_form(name) and _docs_binary(root, rel)
            before = len(self.findings)
            if binary:
                # 文字でないファイルは、 大きさによらず少しずつ読んで照らす（上限で止めず、 上限を超えても照らしの外に
                # 出さない。 #399 の Reviewer B の 2 回目の MINOR 1）
                self.docs_stream(rel, area)
            else:
                for text in _docs_texts(root, rel):
                    # 版（鍵 version の値）は IPv4 とみなさない（S5 と同じ。 行は変えないので、 行の番号はそのまま）
                    self.text_lines(rel, _RECORD_VERSION.sub(r"\1\2v\2", text), f"{area}-endpoint", f"{area}-name",
                                    self.findings)
            if binary and len(self.findings) == before:
                # 文字でないファイルの中に、 宣言に無い値は見つからなかった。 照らしきれた形ではないので参考に数える
                self.unread.append(Finding(f"{area}-unread", rel))
                continue
            self.counts["docs" if area == "D" else "evaluation"] += 1

    def docs_stream(self, rel: str, area: str) -> None:
        """D の、 文字でないファイル（文字の形でなく、 初めに NUL がある）を、 大きさによらず DOCS_CHUNK_BYTES ずつ読んで
        照らす（全体を一度にメモリに載せない。 #399 の Reviewer B の 2 回目の MINOR 1: 上限を超えるまで埋めて照らしを
        外させない）。 照らす字は `_docs_texts` と同じ 3 つ（UTF-8・NUL を除いた字・UTF-16 の BOM があれば UTF-16 の字）。
        行の番号は出さない（「-」）。"""
        def scan(text: str) -> None:
            self.generic(rel, "value", (), _RECORD_VERSION.sub(r"\1\2v\2", text), None, f"{area}-endpoint",
                         f"{area}-name", self.findings)

        def utf8():
            return codecs.getincrementaldecoder("utf-8-sig")("replace")

        try:
            with open(self.root / rel, "rb") as fh:
                bom = fh.read(2)
                fh.seek(0)
                streams = [(utf8(), lambda b: b, _DocsStream(scan)),
                           (utf8(), lambda b: b.replace(b"\0", b""), _DocsStream(scan))]
                if bom in (b"\xff\xfe", b"\xfe\xff"):
                    streams.append((codecs.getincrementaldecoder("utf-16")("replace"), lambda b: b, _DocsStream(scan)))
                while True:
                    chunk = fh.read(DOCS_CHUNK_BYTES)
                    final = not chunk
                    for dec, pre, stream in streams:
                        stream.feed(dec.decode(pre(chunk), final), final)
                    if final:
                        break
        except OSError:
            raise Stop("config-read", "ファイルを読めません", rel) from None

    def record_codes(self) -> None:
        """S5: 検証の記録の ID の案件の記号が、 記録どうしと release/ の System Release の記号と同じか。"""
        vr: "dict[str, list[str]]" = {}
        for rel in self.files:
            parts = rel.split("/")
            m = _VR_FILE.fullmatch(parts[-1]) if len(parts) == 2 and parts[0] == "validation" else None
            if m:
                vr.setdefault(m.group(1), []).append(rel)
        if not vr:
            return
        sr = set()
        rel_dir = self.root / "release"
        if rel_dir.is_dir() and not os.path.islink(rel_dir):
            for n in os.listdir(rel_dir):
                m = _SR_FILE.fullmatch(n)
                if m:
                    sr.add(m.group(1))
        # **別の案件の記録を写すと、 記号が混ざる。** どれが正しいか分からないので、 合わないものを全部出す
        for code, rels in sorted(vr.items()):
            if (sr and code not in sr) or (not sr and len(vr) > 1) or len(sr) > 1:
                for rel in rels:
                    self.add("S5-project-code", rel)


# ---------------------------------------------------------------- 出力


def _field_text(field: "tuple | None") -> str:
    """欄の場所。 **決まった鍵だけを出す**（ほかの鍵は値かもしれないので `<*>`）。"""
    if not field:
        return "-"
    out = []
    for x in field:
        if isinstance(x, int):
            out.append(f"[{x}]")
        else:
            out.append(("." if out else "") + (x if x in SHOWN_KEYS else "<*>"))
    return "".join(out)


class Masks:
    """ファイルの道の中の、 決まっていない名前を伏せる（1 回の実行の中で同じ名前に同じ番号）。"""

    def __init__(self) -> None:
        self.n: "dict[str, int]" = {}

    def _mark(self, s: str) -> str:
        if s not in self.n:
            self.n[s] = len(self.n) + 1
        return f"<伏せ#{self.n[s]}>"

    def path(self, rel: str) -> str:
        parts = rel.split("/")
        out = []
        for i, part in enumerate(parts):
            if part in SHOWN_PARTS:
                out.append(part)
                continue
            stem, dot, ext = part.rpartition(".")
            if i == len(parts) - 1 and dot and stem and ("." + ext).lower() in SHOWN_SUFFIXES:
                out.append(self._mark(stem) + "." + ext)
            else:
                out.append(self._mark(part))
        return "/".join(out)


def _place_names(text: str) -> str:
    """知らせの文の中の置き場の名前の印（`{PDM_DIR}`・`{DEV_IA_DIR}`）を、 置き場の名前に替える（#277。 置き場の名前を
    1 か所に持つ）。 **出す文だけを替え、 照らし方は替えない。**"""
    return text.replace("{PDM_DIR}", PDM_DIR).replace("{DEV_IA_DIR}", DEV_IA_DIR)


def _show(f: Finding, masks: Masks, label: str, what: dict) -> str:
    line = "-" if f.line is None else str(f.line)
    return (f"{label} [{f.code}] {_place_names(what[f.code])}  file={masks.path(f.rel)}"
            f"  line={line}  field={_field_text(f.field)}")


def _unique(items: "list[Finding]") -> "list[Finding]":
    seen, out = set(), []
    for f in sorted(items, key=Finding.key):
        if f.key() not in seen:
            seen.add(f.key())
            out.append(f)
    return out


# ---------------------------------------------------------------- 宣言の増え方


def _git(root: Path, *args: str) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(["git", *args], cwd=root, capture_output=True)


def expansion(root: Path, base: "str | None", head: Profile, yaml) -> "list[str]":
    """基準の commit の宣言と比べた、 種類ごとの増減の **数だけ**。

    **PR の中身を実行しない。** 読むのは git の中の基準の宣言だけ（`cat-file`）。
    取れなければ「比べていません」と言い、 これだけで不合格にはしない。 基準に宣言があるが
    今の決まりで読めない（新しい顧客 Repository の値の無い初期形・大きすぎる・ファイルでない
    など）ときは、 空の宣言と比べて、 すべてを増えたものとして数える（初めて値を書く
    Pull Request でも知らせを出す。 #54）。
    """
    if base is None:
        return ["宣言の増減: 比べていません（--base-ref がありません）"]
    try:
        if _git(root, "cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
            return ["宣言の増減: 比べていません（基準の commit が手元にありません）"]
        spec = f"{base}:./{PROFILE}"
        old, unreadable = None, False
        if _git(root, "cat-file", "-e", spec).returncode == 0:
            size = _git(root, "cat-file", "-s", spec)
            blob = None
            if size.returncode == 0 and int(size.stdout.strip() or 0) <= MAX_PROFILE_BYTES:
                blob = _git(root, "cat-file", "blob", spec)
            if blob is None or blob.returncode != 0:
                unreadable = True   # 大きすぎる・ファイルでない（フォルダなど）も、 空の宣言と比べる
            else:
                try:
                    old = parse_profile(blob.stdout.decode("utf-8-sig"), yaml)
                except Exception:  # noqa: BLE001  値の無い初期形・形の誤り・使えない文字など
                    unreadable = True   # 空の宣言と比べる（すべてを増えたものとして数え、 知らせを出す）
    except Exception:  # noqa: BLE001  git を使えないなど。 比べないだけ（照合の結果は変えない）
        return ["宣言の増減: 比べていません（基準の宣言を取り出せません）"]

    out = [f"宣言の増減（基準 {base[:12]} と比べた数。 値は出しません）:"]
    grew = old is None
    if unreadable:
        out.append("  基準の宣言は、 今の決まりでは読めません（値の無い初期形・大きすぎる・ファイルでないなど）。"
                   " 空の宣言と比べて、 すべてを増えたものとして数えます")
    elif old is None:
        out.append("  基準には宣言がありません（この変更で作られました）。"
                   " すべてを増えたものとして数えます")
    changed = False
    for cat in CATEGORIES:
        before = set() if old is None else old[cat]
        added, removed = len(head[cat] - before), len(before - head[cat])
        if added or removed:
            out.append(f"  {cat}: +{added} / -{removed}")
            changed, grew = True, grew or added > 0
    for k in ("plc", "nas", "ai"):
        b = None if old is None else old.caps[k]
        if b != head.caps[k]:
            out.append(f"  capabilities.{k}: {_tf(b)} → {_tf(head.caps[k])}")
            changed, grew = True, grew or head.caps[k] is True
    if old is not None and (old.flow, old.inspection) != (head.flow, head.inspection):
        # 検査の性質を変えると、 別の案件の構成も通りうる（増えたものとして目立たせる）
        out.append("  project の検査の性質（flow・inspection）: 変わりました（値は出しません）")
        changed = grew = True
    if not changed:
        out.append("  変化なし")
    if grew:
        out.append("PROFILE EXPANSION DETECTED（宣言が増えています。 増えた値が本当にこの"
                   "案件のものかを、 レビューで確かめてください。 これだけでは不合格にしません）")
    return out


def _tf(v: "bool | None") -> str:
    return "（なし）" if v is None else ("true" if v else "false")


# ---------------------------------------------------------------- 入口

RESULT_ERROR = ("結果: ERROR（終了コード 2: 宣言・設定・検査の誤り。 照らせていないので"
                "合格にしません）")


class _Parser(argparse.ArgumentParser):
    """引数の誤りの文に、 渡された値を入れない。"""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        print("ERROR [usage] 引数が正しくありません（--help で使い方を見る）")
        print(RESULT_ERROR)
        self.exit(EXIT_ERROR)


def _load_profile(root: Path, yaml) -> Profile:
    p = root / PROFILE
    if os.path.islink(p):
        raise Stop("profile-missing", f"{PROFILE} がリンクです（読みません）")
    if not p.is_file():
        raise Stop("profile-missing",
                   f"{PROFILE} がありません。 この検査を有効にしたリポジトリでは、 根に"
                   "この案件の宣言が要ります（書き方は MirumeAI/.github の scripts/ci/README.md）")
    if p.stat().st_size > MAX_PROFILE_BYTES:
        raise Stop("profile-yaml", f"{PROFILE} が大きすぎます（{MAX_PROFILE_BYTES // 1024} KB まで）")
    try:
        text = p.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Stop("profile-yaml", f"{PROFILE} が UTF-8 ではありません") from None
    return parse_profile(text, yaml)


def _summary(prof: Profile) -> str:
    s = prof.sets
    return ("宣言: カメラ {}・宛先 {}・網 {}・PLC の宛先 {}・番地 {}・トリガ {}・面 {}・"
            "製品 {}・追加のファイル {}（PLC={} NAS={} AI={}）").format(
        len(s["equipment.cameras"]), len(s["endpoints"]), len(s["endpoints.network"]),
        len(s["plc.endpoints"]), len(s["plc.addresses"]), len(s["triggers"]),
        len(s["faces"]), len(s["products"]), len(s["config_files.extra"]),
        _tf(prof.caps["plc"]), _tf(prof.caps["nas"]), _tf(prof.caps["ai"]))


def run(root: Path, base: "str | None", report_only: bool) -> int:
    masks = Masks()
    print(f"{PROFILE} と照らします（設定を読むだけ。 値は出しません）")
    try:
        if base is not None and not _HEX_REF.fullmatch(base):
            raise Stop("usage", "--base-ref は commit の 16 進（7〜40 字）だけを受け付けます")
        if not root.is_dir():
            raise Stop("usage", "--root がフォルダではありません")
        yaml = _yaml()
        use_layout(root)
        prof = _load_profile(root, yaml)
        print(_summary(prof))
        ck = Checker(root, prof)
        ck.run()
    except Stop as e:
        where = "" if e.rel is None else f"  file={masks.path(e.rel)}"
        print(f"ERROR [{e.code}] {e.message}{where}")
        print(RESULT_ERROR)
        return EXIT_ERROR

    found, notes = _unique(ck.findings), _unique(ck.notes)
    if ck.new_form:
        print(f"新しい形（{CASE} がある）として、 レシピと機体の設定も照らしました")
    if ck.dev_main:
        print(f"前の形で {IA_MAIN} が無いので、 開発の機体だけの設定（{DEV_IA_DIR} のファイル"
              f" {len(ck.dev_main)}）を主の設定の代わりに照らしました")
    print(f"検査: config/ の設定のファイル {ck.counts['config']}"
          f"・deploy/ と versions.yaml の中の設定のファイルへの参照 {ck.counts['refs']}"
          f"・記録（deployment/・validation/）のファイル {ck.counts['records']}"
          f"・開発の機体だけの設定（dev/config/）のファイル {ck.counts['dev']}"
          + (f"・レシピと機体の設定（recipes/・machines/）のファイル {ck.counts['new']}"
             if ck.new_form else "")
          + f"・納品書類と技術仕様書の置き場（docs/）の原稿と素材のファイル {ck.counts['docs']}"
          + f"・評価の記録（evaluation/）のファイル {ck.counts['evaluation']}")
    for f in found[:MAX_SHOWN]:
        print(_show(f, masks, "NG", WHAT))
    if len(found) > MAX_SHOWN:
        print(f"  ほか {len(found) - MAX_SHOWN} か所（出力を省きました）")
    if found:
        by: "dict[str, int]" = {}
        for f in found:
            by[f.code] = by.get(f.code, 0) + 1
        print("内訳: " + "・".join(f"{k} {v}" for k, v in sorted(by.items())))

    unused = [(cat, len(prof[cat] - ck.used[cat])) for cat in CATEGORIES
              if cat != "extensions" and prof[cat] - ck.used[cat]]
    if unused:
        print("注意: 宣言して使っていないもの（落としません。 要らなければ宣言から消す）: "
              + "・".join(f"{c} {n}" for c, n in unused))
    for cap, rel in sorted(set(ck.skipped)):
        print(f"注意: {cap}.enabled が true か false で書かれていないので、 使うかどうかを"
              f"宣言と照らしていません（推測しません）  file={masks.path(rel)}")
    if notes:
        print(f"参考（強制しません。 deploy/ と説明の .md（記録の置き場では雛形の README.md）の"
              f"中の値を照らした結果 {len(notes)} か所）:")
        for f in notes[:MAX_SHOWN]:
            print("  " + _show(f, masks, "参考", NOTE))
    unread = _unique(ck.unread)
    if unread:
        # 読まない形（文字でない）なので照らしていない。 不合格にしない（#395。 名前は伏せる）。 Git でない根では
        # .gitignore で外れる物も一覧に載るので、 「Git に入った」とは言わない（#399）
        kinds = ("画像・PDF・Office の資料・zip・~$ で始まる物と、 中身の初めに NUL のある文字でない物〔字形・"
                 "動画など〕。 文字でないので照らしていません")
        if ck.in_git:
            print(f"参考（強制しません）: 納品書類と技術仕様書の置き場（docs/）と評価の記録（evaluation/）の、 Git に入った"
                  "読まない形の"
                  f"ファイル {len(unread)}"
                  f"（{kinds}。 作業場所の .gitignore が外す形は Git から外し、 ほかも要らなければ外します）:")
        else:
            print(f"参考（強制しません）: 納品書類と技術仕様書の置き場（docs/）と評価の記録（evaluation/）の、 読まない形の"
                  "ファイル"
                  f" {len(unread)}"
                  f"（Git でない根なので、 .gitignore で外れる物も数えています。 {kinds}）:")
        for f in unread[:MAX_SHOWN]:
            print("  " + _show(f, masks, "参考", NOTE))

    lines = expansion(root, base, prof, yaml)
    for ln in lines:
        print(ln)
    if os.environ.get("GITHUB_ACTIONS") == "true" \
            and any(ln.startswith("PROFILE EXPANSION DETECTED") for ln in lines):
        # PR の画面でも目立たせる（決まった文だけ。 値は入れない）
        print("::warning title=customer-profile.yaml::PROFILE EXPANSION DETECTED"
              "（宣言が増えています。 増えた値がこの案件のものかをレビューで確かめてください）")

    if not found:
        print("結果: PASS（終了コード 0）")
        return EXIT_PASS
    print("  値は出していません。 手元でファイルの該当の行を開いて確かめ、 この案件の値で"
          "なければ消し、 この案件の値なら customer-profile.yaml に宣言してください。")
    if any(f.code in ("S5-endpoint", "D-endpoint", "E-endpoint") for f in found):
        # 地の文の 4 つの数の版も IPv4 の形（#395。 記録・docs/・evaluation/ では、 鍵 version の値だけを版とみなす）
        print("  4 つの数の版（v1.2.0.3 など）を IP とみなしたときは、 版を `version: 1.2.0.3` の鍵の形で"
              "書きます（記録・docs/・evaluation/ では、 鍵 version の値を IP とみなしません）。")
    if report_only:
        print(f"結果: REPORT ONLY（混入の疑い {len(found)} か所。 --report-only なので"
              "終了コード 0）")
        return EXIT_PASS
    print(f"結果: FAIL（終了コード 1: 別の案件の値・ファイル・構成が混ざっている疑い"
          f" {len(found)} か所）")
    return EXIT_VIOLATION


def main(argv: "list[str] | None" = None) -> int:
    ap = _Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", metavar="DIR",
                    help="顧客リポジトリ（既定は環境変数 CI_ROOT、 無ければ今のフォルダ）")
    ap.add_argument("--base-ref", metavar="SHA",
                    help="宣言の増減を比べる基準の commit（16 進）")
    ap.add_argument("--report-only", action="store_true",
                    help="混入の疑いを出しても終了コード 0 にする（誤りは 2 のまま）")
    a = ap.parse_args(argv)
    root = Path(a.root or os.environ.get("CI_ROOT") or ".")
    try:
        return run(root.resolve(), a.base_ref, a.report_only)
    except Exception:  # noqa: BLE001  予期しない誤りでも、 場所・中身・例外の文を出さない
        print("ERROR [internal] 予期しない誤りで止まりました（場所と中身は出しません）")
        print(RESULT_ERROR)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
