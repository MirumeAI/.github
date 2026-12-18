---
description: 顧客からの変更要求を対象Componentと実装分類の二段階で判断する
argument-hint: [顧客要求の内容]
---

顧客要求「$ARGUMENTS」を、MirumeAI の二段階ルールで分類してください。
判断根拠を示し、結論を断定できない場合は Architecture Review とします。

## Step 1 対象Component

外観検査の案件（`GDM-inspection` + `GDM-inspection-engine` + 顧客 Repository）では、次の表から選ぶ。

| 対象 | 判断の目安 |
|---|---|
| `GDM-inspection` | Platform、Web、UI、システム管理、製品・検査管理（前の名前 `PDM`） |
| `GDM-inspection-engine` | Camera撮像、検査実行、判定、Hardware 実行連携（前の名前 `Image-Acquisition-PDM`） |
| `Both` | 二つの Core または Core 間契約に変更が必要 |
| `Customer only` | Core を変えず顧客固有差分だけで対応（設定・記録・製品アプリ。製品アプリは Core の公開の面の範囲だけ） |

マシンビジョンの案件（`GDM-machine-vision` + `GDM-machine-vision-engine` + 顧客 Repository）では、次の表から選ぶ。

| 対象 | 判断の目安 |
|---|---|
| `GDM-machine-vision` | 判定の部品と、モデルを作る画面（画面の Step1 判定領域・Step2 判定モデル・Step3 オフラインテスト） |
| `GDM-machine-vision-engine` | 起動・機体の設定とポート・トップ画面・リアルタイムの流れ（画像を受ける → 判定 → 結果を出す）・過去の判定結果の画面 |
| `Both` | この 2 つの Core または Core 間の契約に変更が必要 |
| `Customer only` | Core を変えず顧客固有差分だけで対応 |

どちらの組でも、2 つの Core の責務境界は未確定です。コードを確認せずに断定せず、不明なら Architecture Review とする。

## Step 2 実装分類

```
設定値だけの変更か
  ├─ YES → Config
  └─ NO
       ↓
  顧客名を除いても一般製品機能として成立するか
       ├─ YES → Core / Core + Config（案件のセッションは Core を変えない。不具合は Core の Issue、ほかは顧客 Repository で作って改善依頼）
       └─ NO
            ↓
       特定顧客・PLC・設備・API 依存か
            ├─ YES → Plugin・Adapter 候補
            └─ NO  → Architecture Review
```

`Core`・`Core + Config` でも、案件のセッションは Core を変えない（Core の clone・作業ツリー・commit・Pull Request を作らない。Core を変えるのはプラットフォームのセッションだけ。2026-12-15 の利用者の決定。development-docs#1064）。Core の不具合は、Core の Issue（Bug。顧客の名前と値を除いた再現の手順）を作ってプラットフォームのセッションに知らせる。足りない差し込みの口は、development-docs に改善依頼の Issue を書き、その Issue を Architecture Review にして人に決定を頼み、プラットフォームのセッションに知らせる。共通機能の不足は、まず顧客 Repository の製品のパッケージに作り、development-docs に改善依頼を書く。Core を直す・足す・Core へ移すのは、プラットフォームのセッション（development-docs の `01_getting_started/development_standard.md` の 5 章、`03_customer_development/customer_specific_development.md` の「Core」）。

`Plugin・Adapter` 候補の差し込む仕組みは、Python の entry points の群にそろえると決めた（development-docs#392）。今ある群は GDM-inspection（前の名前 PDM）の追加の照合 `mirumeai_gdm_inspection.extra_checks`・切り出しの方式 `mirumeai_gdm_inspection.extract_methods`・製品の画面と API `mirumeai_gdm_inspection.web_extensions`（GDM の Web アプリに門番の内側で足す。MirumeAI/PDM#815）の 3 つで、撮像側には無い。群の頭 `mirumeai_gdm_inspection.` は GDM-inspection の `v0.10.0` からの新しい名前で、前の頭 `mirumeai_pdm.` は使わない（名前替えの段 6 で受けを外した〔GDM-inspection の `v0.11.0`。前の頭の群にだけ登録した部品は止まる〕。正本の道具は宣言の前の頭の群を止める。development-docs#687）。群の名前と部品の形は各 Core の `docs/public_api.md` に書く。群を足すときは、具体の要求で Architecture Review をする。差し込む部品は、顧客 Repository の製品のパッケージ（新しい形の `src/`）に置く。

製品アプリ（起動・製品画面・API・Adapter）は顧客 Repository に置き、両 Core の `docs/public_api.md` の公開の面と入口だけを使う。Core の内部は、公開の面や入口ができた後も直に import しない（development-docs の `03_customer_development/customer_specific_development.md` の「顧客 Repository での開発」「Core の入口」）。

認証とライセンスの門番を外さず、迂回しない。GDM 側の製品の API と画面は門番の内側に置く。門番の入口を開く・`allow_ports` を広げる変更は、守りの境として人の判断が要る（development-docs の `03_customer_development/platform_evolution.md` の 2 章・3 章）。

マシンビジョンの案件は、今は門番を付けず、2 つの Core の画面は `127.0.0.1` と、Tailscale の口に結び付けたその機体の Tailscale の番地（engine の機体の設定で渡したときだけ）だけで待ち受け、Host と Origin を守る。この 2 つの外で待ち受けられるようにする変更（全ての口・LAN の番地・ほかの口。コード・起動の引数・機体の設定・環境変数のどれでも）、Tailscale の口への結び付けと番地・口の確かめを外す・緩める変更、Host と Origin の守りを緩める変更は、`Config` に見えても守りの境として人の判断が要る。Core を変えずに中継や転送で画面を出す形（Tailscale の番地の上で出すものも含む。Host を書き換える reverse proxy・ほかの PC から使える転送・どの端末の `tailscale serve`/`funnel` など）と、tailnet の外の端末がその番地に届くようにする設定（subnet router の経路など）も同じ扱い。Tailscale の番地で待ち受けを始めること・tailnet に端末や人を足す・共有する・ACL を広げることは、画面を操作できる人を増やすので、案件の責任者が決める（development-docs の `04_environment/inspection_system_operation.md` の「マシンビジョンの実機 PC」）。今ある製品のパッケージは凍結していて、新しい変更と Product Release を入れない。凍結した物に直しが要るとき（試験が落ちた・秘密や混入の是正など）と、凍結を解くのは人の決定（同じ `platform_evolution.md` の 10 章）。

公開の面に無いものが要るときは、Core の内部を使わずに、development-docs に改善依頼の Issue を書く（title は `[Feature] 改善依頼: <要約>`。顧客の名前と値を書かない形で、Core か共通の側に渡せる文にする。顧客 Repository の Issue には新しく書かない。前の形の一覧の文書〔`docs/core_requests.md`〕は新しく書かず、あれば残りを、顧客の名前と値を除いて development-docs の改善依頼の Issue に移して消す）。分類と受け持ちは development-docs の `03_customer_development/platform_evolution.md` の 4 章のとおり（改善依頼の Issue を書くのは B・C・E・F）:

- Core の共通の不具合（A）は、案件のセッションが Core の Issue（Bug。顧客の名前と値を除いた再現の手順）を作ってプラットフォームのセッションに知らせ、プラットフォームのセッションが Core で直して全部の Repository まで通す（2 つの Core にまたがるときは下の出力の 4）
- 拡張の入口の不足（C）と責任の境の見直し（E）は、改善依頼の Issue を Architecture Review にして人に決定を頼む（問い・選べる形・おすすめを Issue の本文に、人の決定をコメントに書き、ファイルにしない）。C で決まった差し込みの口は、プラットフォームのセッションが Core に足し、全部の Repository まで通す
- 共通機能の不足（B）と、雛形・共通の開発環境・決まりへの改善（F）は、プラットフォームのセッションが汎用化の見直しで Core・`MirumeAI/.github`・development-docs へ移す。案件のセッションは待たずに、顧客 Repository の製品のパッケージで作って進める
- 顧客固有（D）は顧客 Repository で作る
- 守りの穴（定義は development-docs の `01_getting_started/development_standard.md` の 5 章。並びはそこを読み、ここには写さない）は改善依頼を待たず、すぐ人とプラットフォームのセッションに知らせる

写しの同期と各案件の受けの直しは、変えたセッションが全部の顧客 Repository まで通し、版を選び直す時期は development-docs の `03_customer_development/platform_evolution.md` の 5 章の「更新の時期」のとおり各製品が選ぶ（development-docs の `CLAUDE.md` の「受け持ち」と、`01_getting_started/development_standard.md` の 5 章・7 章）。

## 出力

1. 対象Component と判断根拠
2. 実装分類と判断根拠
3. 確認すべきコード・設定の場所（製品アプリに置くときは、使う公開の面の項目）
4. `Both` の場合（案件から `Both` になるのは、両 Core にまたがる不具合か、両 Core に差し込みの口が要るときだけ。ほかは顧客 Repository で作り、改善依頼にする）: 案件のセッションが作る最初の Issue（不具合は、不具合が見えた側の Core の Issue。差し込みの口は development-docs の改善依頼の Issue を Architecture Review に。どちらも対象Component を `Both` と書く）・各 Core の Pull Request（プラットフォームのセッションが出す）・各 Core の Product Release（タグは人が打つ）・顧客 Repository の `versions.yaml` で選ぶ組合せ（撮像側の lock と合うことを確かめる。版を選び直すのは顧客 Repository の Issue）の構成案。最初の Issue が Core の Issue（不具合）のとき、もう一方の Core にも Issue が要るのは、その Core 単独で意味のある変更になり他の顧客にも影響する場合と、Core の公開 Interface を変える場合（Architecture Review の対象）だけで、プラットフォームのセッションが作る（development-docs の `03_customer_development/customer_specific_development.md` の「Bothの場合」）
   - マシンビジョンの案件の `Both`（`GDM-machine-vision` と `GDM-machine-vision-engine`）は、最初の Issue・各 Core の Pull Request・もう一方の Core の Issue は上と同じで、Product Release と `versions.yaml` の代わりに次の構成案にする: 両方の merge の後、Product Release を待たずに、その変更を含む 2 つの Core の commit を顧客 Repository の Issue で `versions.dev.yaml` に選ぶ（鍵は `gdm_machine_vision`・`gdm_machine_vision_engine`。engine の Product Release の決まりはまだ無いので、`versions.yaml` の engine の節は未選択のままにし、engine に打ったタグを Product Release と扱わない。GDM-machine-vision の Product Release を出すときは決まりのとおりで、タグは人が打つ。撮像側の lock に当たる物は無い）・実機 PC の組が editable で読む 2 つの clone をその commit に合わせ、組の venv を入れ直すこと（その都度、組と操作を示して人に聞いてから）。実機 PC の 2 つの Core の clone・作業ツリーと `versions.dev.yaml` を置く・変える人は、development-docs#1064 の決定の外で今のまま（決めるまで管理者だけ）。この実機 PC を、Core のソースと `versions.dev.yaml` を置いたまま顧客に見せる機体・据え付けた機体として使わない（同じ文書の「Bothの場合」の「マシンビジョンの案件の Both」、`04_environment/inspection_system_operation.md` の「マシンビジョンの実機 PC」、`03_customer_development/customer_repository_structure.md` の「マシンビジョンの案件の例外」）
5. Core へ還元すべき共通機能があるか。次のどれかに当たれば、development-docs に改善依頼の Issue（`[Feature] 改善依頼: <要約>`）を書く: 2 件目の案件でも同じものが要る・System Release を作るときの見直しで上げられると分かった。Core の内部を直に使わないと作れないときは、差し込みの口を足す Architecture Review を改善依頼の Issue で頼む。Core へ移すのはプラットフォームのセッションの汎用化の見直しで、その Pull Request では、顧客の値が Core に入らないことを、各 Core の混入の検査と作成者（Reviewer B を立てたときは Reviewer B も）で確かめる（同じ文書の「Coreへの還元」）
6. Architecture Review が必要なら、決めるべき論点の一覧（Issue の本文に問い・選べる形・おすすめを書き、人の決定はコメントで受ける。ファイルにしない）

## 禁止事項に該当しないか確認する

- Core Source 全体のコピー
- 案件のセッションが Core を変えること（Core の clone・作業ツリー・commit・Pull Request を作ること。不具合は Core の Issue、足りない差し込みの口は改善依頼で知らせる。development-docs#1064）
- Core 内の顧客名による `if` 分岐
- Core に顧客を特定する名前（会社の名前とそのほかの呼び名、顧客 Repository の名前）を書くこと（Core は一般的な名前で実装する。部品の語のような一般の語は使ってよい。development-docs の `03_customer_development/customer_specific_development.md` の基本原則の 12）
- Core Repository に顧客別の長期 Branch を新しく作ること（今ある長期 Branch は LEGACY として移行まで残す。入れてよいのは動いている機体の不具合と安全の直しだけで、プラットフォームのセッションが Pull Request で入れて `main` にも戻す〔Core から外した案件の部品の所は、`main` の代わりに顧客 Repository の製品のパッケージへ〕。新しい機能は `main` に入れる。名前の変更・削除・作り直しはしない〔人が使い終えたと決めた物は、人が先端を注釈つきのタグで残してから消す。Agent は消さず、タグも打たない〕。merge はいつも人の判断の後。同じ文書の「今ある長期Branch（LEGACY）」）
- 顧客 Repository のコードから Core の内部を直に import すること
- 製品アプリが認証とライセンスの門番を外す・迂回すること
- 顧客固有 Patch を恒久的に放置すること
- GDM-inspection / GDM-inspection-engine（前の名前 PDM / Image-Acquisition-PDM）の Version が不明な状態。マシンビジョンの案件は GDM-machine-vision / GDM-machine-vision-engine の Version が不明な状態（開発の間は 2 つの Core の commit を `versions.dev.yaml` で選ぶ。engine の Product Release の決まりができるまで、`versions.yaml` の engine の節は未選択のまま。development-docs の `03_customer_development/customer_specific_development.md` の「マシンビジョンの Core（形の版 4）」）
