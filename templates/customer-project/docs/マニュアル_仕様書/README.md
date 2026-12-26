# docs/マニュアル_仕様書/ — 納品書類の作業場所

<案件の題名> の顧客に渡す文書（仕様書・操作マニュアルなど）を作る場所です。原稿と素材（Markdown）・撮影の一覧と、作り方によっては組み立ての道具を置きます。顧客に渡す完成版そのものは置きません。

## 作り方の正本

- 文書の種類・読む人・置き場: `MirumeAI/development-docs` の `03_customer_development/case_documents.md`（案件の文書の種類と置き場）と、`customer_repository_structure.md`（目標構造）の `docs/` の行
- 書き方（版・言い切りの範囲・画面の文の引用・用語集）と組み立ての道具: スキル `mirumeai-docs`（正本は development-docs の `.claude/skills/mirumeai-docs/`。この案件の分は、この Repository の `.claude/skills/mirumeai-docs/`）
- 外観検査の案件の道具と作業の流れ: スキル `mirumeai-docs` の正本の製品の分（`products/gdm-inspection-engine/references/product_docs.md`。共通の入口 `build_doc.py` に `--product gdm-inspection-engine` を渡して重ねる）。ほかの事業の案件は、種類と置き場の表のその行の「作り方の正本」

## Git に入れない物

このフォルダの `.gitignore` が、下の作業場所（`前の形/` など）も含めて次を外します（外す形の全部は `.gitignore` に並べてあります）。

- 画像（png・jpg・svg・heic など。拡張子の大文字と小文字を問わない）・PDF・zip
- Word・Excel・PowerPoint の資料（docx・xlsx・pptx と、マクロ付き・古い形・型の形）と、Office の一時のファイル（`~$` で始まる）
- `素材/images/` の下の物（`README.md` と `撮影の一覧.yaml` のほか）
- `完成版/` の下の物（`README.md` のほか）と、`持ち出し/`

`.gitignore` の正本は `MirumeAI/.github` の同じ道で、写しの照合が正本と比べます。ここで直さず、この案件だけで外す物は根の `.gitignore` に足します。`.gitignore` は、まだ追跡していないファイルだけを外します。外した物を `git add -f` で入れません。

顧客のデータ（画像を含む）と資格情報は、外した物の中にあっても、Issue・Pull Request の本文とコメント・Release の添付・commit の文・CI の記録と、Agent の報告と引き継ぎに載せません（正本は development-docs の `03_customer_development/data_and_models.md`）。組み立ての間の一時の物は、案件のフォルダの `.cache/docs-build/` に置きます（目標構造の「`.cache/` に置いてよい物と消す時機」）。

Git に入る原稿・素材・組み立ての道具（文字のファイル）は、顧客の間の混入の検査が、根の `customer-profile.yaml`（この案件の宣言）と照らします。宣言に無い IP と `trig_` で始まる語は不合格です。ほかの案件の原稿と素材を写しません（正本は development-docs の `03_customer_development/customer_isolation_check.md`）。

## この案件の形

作る文書・フォルダの並び・組み立ての道具の置き場は、作業場所を作るときにここへ書きます。
