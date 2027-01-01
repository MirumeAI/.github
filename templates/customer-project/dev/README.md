# dev/ — 開発の機体だけの設定

開発の機体で、この案件を動かすための設定と命令を置きます。**機体へは配りません**（`setup_customer.sh` は `config/` だけを配る）。

雛形から作った Repository は新しい形（`recipes/case.yaml` がある。`MirumeAI/.github#721`）で始まり、開発の機体の設定は、見本 `machines/dev.example.yaml` を案件のフォルダの `config/<機体の記号>.yaml`（この Repository の外）に写して書きます（`machines/README.md`）。製品のパッケージの起動の命令（`serve`）は、レシピとその設定から組んだ案件の設定を `MIRUME_DEV_CONFIG` で渡し、下の「前の形の置き場」を読みません。開発サーバの組を起こす・止める・確かめる命令は、次の節にあります。

## 開発サーバの組を起こす・止める・確かめる

開発サーバでは、この案件の組（検査の画面と GDM の番号の組）を、製品のパッケージの起動の命令 `<案件の名前> serve` で起こし、端末から切り離して常駐させます。起動の命令は撮像側の Core の起動の土台を通し、門番を通して両 Core を起こします。Core のアプリ（撮像側の `create_app` で組み立てたアプリ・GDM の Web アプリ・`mirumeai-gdm-web`）を uvicorn などに直に渡して起動しません（門番を通らず、ライセンスもログインも効きません）。命令の形と守りの正本は撮像側の `docs/public_api.md` の「製品の起動の土台」、手順と決まりの正本は `MirumeAI/development-docs` の `04_environment/visual_inspection_setup.md`（§7〜§9）と `04_environment/inspection_system_operation.md`（「起動の土台の組を端末から切り離して起こす」「組を進めて起こし直す」）です。

**組を止める・起こす・起こし直す前に人に聞きます。** 開発サーバの組は、ほかの PC からも使われます。Agent（Claude Code など）は、その都度、組と操作を示して組の持ち主に聞き、人が自分で答えてから進めます。当たる操作と聞き方は、`visual_inspection_setup.md` の §9 と、`inspection_system_operation.md` の案件とポートの対応表の後の決まりにあります（ここには写しません）。

下の命令の置き換え字は次のとおりです。

| 置き換え字 | 何か |
|---|---|
| `<案件のフォルダ>` | 案件のフォルダの絶対の道（リンクを解いた道で書き、末に `/` を付けない。`..` を含めず、`//` で始めない） |
| `<機体の記号>` | 開発の機体の設定 `config/<機体の記号>.yaml` の記号（`machine.symbol`） |
| `<検査の画面の番号>`・`<GDM の番号>` | 開発の機体の設定の `ports.ui`・`ports.gdm`（開発サーバでの番号の決め方は `visual_inspection_setup.md` の §7） |

命令は、命令の名前を道で書き下し、括弧の包み・`bash -c`・`eval`・行の継ぎを使わずに 1 行ずつ流します。命令の名前を変数や置換で書くと、git を含まなくても Claude Code のガードが読めない命令として止めます（`inspection_system_operation.md` の「組を進めて起こし直す」の命令の書き方）。

### 用意する物

- 組の venv（`<案件のフォルダ>/.venvs/web`・`.venvs/ai`）に、`versions.yaml` で選んだ版の両 Core と、この製品のパッケージが入っていること（`visual_inspection_setup.md` の §1〜§3）
- 開発の機体の設定 `<案件のフォルダ>/config/<機体の記号>.yaml`（§6。`machines/README.md`）と、そこに書いた作業ルートと重みの置き場（§4・§5）
- レシピ（`recipes/case.yaml`）に、人が決めて書く値が書いてあること。書くまで、組み立て器が断り、`serve` は起動しません（根の `README.md` の「始め方」）
- **人が扱う物**（Agent は置かず、中身も持ち主も権限も変えません）
  - 門番の設定の元 `<案件のフォルダ>/config/gdm_guard_policy.json`（設定の置き場所の直下。Git の外。起動する人の持ち物で `0600` か `0400`）。人が、この Repository の見本 `config/gdm-inspection-engine/gdm_guard_policy.json` から作って置きます。`dev/` には置きません。無い・見本と食い違うと、起動の命令が断ります（`config/README.md` の「門番の設定の見本」）
  - 開発用の公開鍵・デモのライセンスの取り込み・要るときだけ GDM の利用者（最初の管理者）を作る（`visual_inspection_setup.md` の §8。入口から開いて使うだけなら、利用者は要りません。作業者は、管理者が置いた公開鍵を自分の家に写し、組を起こしてから GDM の画面でライセンスを取り込みます）。鍵が無いと、起動の命令は知らせて鍵なしで起こし、GDM の画面は 403 になります

### 起こす前の照らし

```bash
# この環境の確かめ（読むだけ。動かせるときは終了コード 0）
<案件のフォルダ>/.venvs/web/bin/<案件の名前> doctor
<案件のフォルダ>/.venvs/ai/bin/<案件の名前> doctor --judge-venv

# 起動の照らし（何も書かず、子を起こさない。使われている番号は知らせるだけ。通れば 0、決まりで断れば 78）
<案件のフォルダ>/.venvs/web/bin/<案件の名前> serve --recipes <案件のフォルダ>/customer-<案件の名前>/recipes --machine <案件のフォルダ>/config/<機体の記号>.yaml --config-root <案件のフォルダ>/config --check
```

- `--recipes` には、組の venv が製品のパッケージを読む clone（案件のフォルダの直下の、この Repository の `main` の clone）のレシピを渡します。Issue の作業ツリーは渡しません
- 組が動いている間は、`--check` も「この設定の置き場所の serve の組が動いています」で断ります。組を進めて起こし直すときの、止める前の照らしと順は `inspection_system_operation.md` の「組を進めて起こし直す」です
- 断ったら、起こさずに理由を見ます。門番の設定の元・置き場の持ち主と権限・作業ルートの製品の設定のずれなど、人が決める物・人が直す物は、人に聞きます

### 起こす

```bash
mkdir -p -m 700 <案件のフォルダ>/.cache/serve
cd <案件のフォルダ> && setsid nohup <案件のフォルダ>/.venvs/web/bin/<案件の名前> serve --recipes <案件のフォルダ>/customer-<案件の名前>/recipes --machine <案件のフォルダ>/config/<機体の記号>.yaml --config-root <案件のフォルダ>/config >> <案件のフォルダ>/.cache/serve/$(date +%F).log 2>&1 < /dev/null &
```

- `serve` は、検査の画面と GDM を別の処理として起こし、前に立って見守る命令です。`setsid` と `nohup` で切り離すので、起こした shell・SSH の接続・Claude Code のセッションを閉じても止まりません。tmux の中では起こしません
- 待ち受けは `127.0.0.1` だけです（`--host` で広げません）。ほかの PC からは、開発サーバの LAN の入口か SSH の転送で開きます（`inspection_system_operation.md` の「ほかの PC から開く」）
- 出力は `<案件のフォルダ>/.cache/serve/<日付>.log` に足して書きます。子のログは `<案件のフォルダ>/.state/serve/logs/`、起動の記録は `<案件のフォルダ>/.state/serve/runs/` です（起動の土台が作る置き場）。中身には案件の値と道が入りうるので、GitHub・報告・引き継ぎに写しません
- 見張り役は無いので、落ちた組はひとりでには起き直りません。起こし直すのは人か、人に聞いてから Agent です（聞くときは、出力とログで分かった落ちた理由を添え、起こし直しを繰り返しません）。開発サーバを起こし直した後に組を起こすのは、組の持ち主です（`visual_inspection_setup.md` の §9）

### 確かめる

```bash
# 動いているか（値は出さない。「動いています（組 …・PID …）」か「止まっています」）
<案件のフォルダ>/.venvs/web/bin/<案件の名前> status --config-root <案件のフォルダ>/config

# 検査の画面と GDM が同じ案件で動いているか（"state":"ready" と、gdm_profile がこの案件の名前）
curl -s http://127.0.0.1:<検査の画面の番号>/api/system/gdm; echo

# 起動の記録（新しい物が頭）と、serve の出力
ls -t <案件のフォルダ>/.state/serve/runs/
tail -n 50 <案件のフォルダ>/.cache/serve/$(date +%F).log
```

- 起きた直後は、まだ答えないことがあります。少し待ってから流し直します
- 起動の記録で、両 Core の入れ方と版が `versions.yaml` の選びと合うことを見ます
- 製品の画面を足した案件（レシピの `profile.web_extensions` の名指し）は、製品の画面が GDM の番号に出て門番を通ります。その道を GDM の番号でログインせずに開き、401（ログインが要る）が返ることも見ます（`curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<GDM の番号>/<製品の画面の道>`）
- 入口から GDM の画面を開くと、使えるライセンスが無い間はライセンスの画面が出ます。持ち主の秘密を置いた組では、入口の利用者がログイン済みに扱われ、初回設定の画面は出ません。初回設定の画面（GDM の `/auth/setup`。最初の管理者を作る）へ送られるのは、入口を通らずに開いて、利用者がまだいないときです。どちらも上の「人が扱う物」です（`visual_inspection_setup.md` の §8 の「GDM の利用者と最初の管理者」）。初回設定で作れるかは、組が選んだ撮像側の版（`versions.yaml`）と、持ち主の秘密を置いた組かで、次の 2 つに分かれます（撮像側 `v0.34.0` の変更。`MirumeAI/GDM-inspection-engine#1515`）
  - 持ち主の秘密を置いていない組と、撮像側 `v0.34.0` より前の版を選んだ組: 今のまま、送られた初回設定の画面で作れます
  - 持ち主の秘密を置いた組で、撮像側 `v0.34.0` からの版を選んだ組: 作れるのは、入口を通った管理者だけです。入口から開いた GDM のタブで `/auth/setup` を開いて作ります。入口を通らずに開くと、初回設定の画面へは送られますが、作る欄の無い画面に理由が出て（403）、作れません。秘密を読めない組も秘密を置いた組と数えるので、人が秘密を直すまで作れません（入口から開いた GDM のタブで `/auth/setup` を開く形は、前の版の組と秘密の無い組でも作れます）

### 止める

```bash
# この設定の置き場所の serve の組だけに止める合図を送り、止まるのを待つ（先に人に聞く）
<案件のフォルダ>/.venvs/web/bin/<案件の名前> stop --config-root <案件のフォルダ>/config
```

- `pkill` など、同じ利用者のほかの組にも当たる止め方は使いません
- 止めた後に、`status` が「止まっています」と出ること、検査の画面と GDM の番号に答えが無いことを見ます

## 前の形の置き場

下の置き場は、前の形の起動（撮像側の開発の設定を直に `MIRUME_DEV_CONFIG` に渡す形）の物です。

```
dev/config/gdm-inspection-engine/<案件の名前>.json   撮像側の開発の設定（MIRUME_DEV_CONFIG に、このファイルの絶対の道を渡す）
```

- ファイルの名前（拡張子を除く）は案件の名前にします（Core が案件を引く鍵）
- 置き場の名前は、撮像側の `v0.10.0` からの新しい名前です。前の名前 `dev/config/image-acquisition/` は使いません（混入の検査が止める。`config/README.md` と同じ）
- 混入の検査が `config/` と同じに照らします。`dev/config/` に置けるのは上のファイルと説明の `.md` だけです
- `MIRUME_DEV_CONFIG` は開発の機体だけで使います（据え付けた機体の起動は `INSPECTION_CONFIG`）

## 置かないもの

- 出荷・据え付けに使う設定（`config/` に置く）
- `deploy/`・`versions.yaml`・`release/`・`deployment/` から `dev/` と `MIRUME_DEV_CONFIG` を指す書き方（検査が断る）
- 門番の設定の元（設定の置き場所の直下に人が置く。上の「用意する物」）
- 顧客データ（画像を含む）、画像・Dataset・モデルと Model Weight の本体、Credential、パスワード、ライセンスファイル、ほかの案件の値

正本: `MirumeAI/development-docs` の `03_customer_development/customer_isolation_check.md`（S4・S6）
