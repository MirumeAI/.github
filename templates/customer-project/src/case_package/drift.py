"""作業ルートの製品の設定のずれを直す命令 `<案件の名前> draft`・`overwrite` の骨組み。

決まり（MirumeAI/development-docs の `03_customer_development/recipes_and_machines.md` の「組み立て器の決まり」）は、
作業ルートの製品の設定とレシピのずれを、 作業ルートの値から作ったレシピの下書きでの書き戻し（Pull Request で `recipes/` に
戻す）か、 人が名指しした上書きで直す。 共通の部分（守って読む・比べる・下書きの照らし・控えと上書き）は、 撮像側の Core の
組み立ての部品 `mirumeai_gdm_inspection_engine.recipe_assembly` の `draft`・`product_files` が持つ。 ここには命令の形と
呼ぶ順だけを書き、 部品の確かめを写さない（口の正本は撮像側の `docs/public_api.md` の「組み立ての部品」）。

    <案件の名前> draft --machine <機体の設定> --product <製品>
    <案件の名前> overwrite --recipes <Repository>/recipes --machine <機体の設定> --config-root <設定の置き場所>
                           [--venvs <venv の置き場>] [--product <製品> ...] [--check]

- `draft`: 機体の設定の作業ルートの製品の設定から、 レシピ `recipes/products/<製品>.yaml` の下書きを標準出力に出す
  （読むだけ。 作業ルートにも Repository にも書かない。 出す先は人が決める）。 レシピに書けないので入れなかった鍵の名前は
  標準エラーに出す。 組が動いている間も流せる
- `overwrite`: 開発の機体（`kind: dev`）だけで流す（雛形の起動の命令が受け持つのも開発の機体だけ。 据え付けた機体の上書きは、
  配置の決まりに従う配置の操作で、 人が行う）。 引数は `serve` と同じ物（待ち受けの `--host` は要らない）に、 名指しする製品を
  足す。 先に案件の組み立て器（`assembly.assemble`）を何も書かずに流して照らし（設定の置き場所と作業ルートと Repository の
  重なり・案件だけの照らし・書いたと確かめられない設定・判定の venv に問う照らし）、 部品の `product_files` を何も書かずに
  流して、 名指しの上書きの後に残るずれ（鍵の道だけ）と、 上書きする物を出す
  - 判定の venv に問う照らし（撮像側の `docs/public_api.md` の「組み立ての部品」の「判定の venv に問う照らし」。 撮像側
    v0.28.0 から。 MirumeAI/.github#699）: 組み立て器に渡す物（`AssembleRequest`）に、 起動の土台が `serve` で渡す物と同じ
    判定の venv の python（`ai_python`）を、 何も書かずに流すときも渡す。 venv の置き場は `--venvs`（`serve` と同じ物を
    渡す。 既定も `serve` と同じく、 `--recipes` の親〔顧客 Repository〕の親〔案件のフォルダ〕の `.venvs`）で、 判定の venv は
    その下の `ai`（development-docs の `03_customer_development/customer_repository_structure.md` の `.venvs/ai`）。 部品は
    書く前に判定側の表に問い（判定側で足した群の名指しも、 問うた表で照らす）、 問えない（判定の venv が無いなど）ときは
    1、 食い違いは 78 で止まる（受けの表に落ちない）。 venv の置き場の守り（置き場の照らし）は起動の土台の `serve` の物で、
    ここには写さない
  - `--check`: ここで終わる（何も書かない。 組が動いている間も流せる）。 名指しは要らない。 書いたと確かめられない設定と、
    名指しの上書きの後に残るずれが無いとき 0、 あれば 78（`serve` が止まる物）
  - `--check` が無いとき: 名指しした製品（`--product`。 1 つ以上）だけを部品に渡して上書きさせ（無いファイルは作る）、
    上書きした物と控え（設定の置き場所の `backups/<時刻>/` の下）を出す。 名指しした製品のファイルが上書きできない形
    （リンク・普通でないファイル・読めないファイル）なら、 何も書かずに 78 で断る
- 上書きは、 組を止めてから流す（動いている組の GDM が、 前の値で書き直しうる）。 撮像側の公開の面に、 組が動いているかを
  返す口が無いので、 この命令は照らさない（止めるのは `stop`）
- 終了コードは起動の土台と同じ形: 0 = できた／1 = 書けない・書いたと確かめられない・判定の venv に問えない／2 = 命令の形が
  違う／78 = 決まりで断った
- `overwrite` は値を出さない（ずれは鍵の道だけ）。 `draft` の下書きは値そのもので、 GitHub・報告・引き継ぎに写さない
  （書き戻すのは、 この Repository の Pull Request の `recipes/` の差）
- 案件の組み立て器が製品のレシピの読み方を変えたら（`assembly.assemble` で読む製品を絞るなど）、 ここで部品に渡す製品も
  同じに合わせる
- `cli.py` は、 この 2 つの命令のときだけ、 このモジュールを読み込む（`doctor` は Core を読み込まない）。 Core の内部は
  import しない。 使うのは組み立ての部品と起動の土台の公開の名前だけ（`tests/product/test_no_core_import.py`）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mirumeai_gdm_inspection_engine import product_launch
from mirumeai_gdm_inspection_engine import recipe_assembly as ra

from case_package import assembly
from case_package.cli import PROG

#: 上書きの命令を流す機体の種類（雛形の起動の命令が受け持つのも開発の機体だけ。 据え付けた機体の上書きは、 配置の決まりに
#: 従う配置の操作で、 人が行う）
OVERWRITE_KINDS = ("dev",)
#: venv の置き場の既定の名前（`serve` の `--venvs` の既定と同じ: `--recipes` の親〔顧客 Repository〕の親〔案件のフォルダ〕の下）
#: と、 置き場からの判定の venv の python の道（起動の土台が組み立て器に `ai_python` で渡す物と同じ）
VENVS_DIR = ".venvs"
AI_PYTHON = ("ai", "bin", "python")
#: 終了コード（起動の土台と同じ形）
OK, FAILED, USAGE, REFUSED = 0, 1, 2, 78


def _say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _yaml_text(doc: dict) -> "str | None":
    """下書きの YAML の字（錨と別名を使わない。 部品の YAML の読み方は錨と別名を断る）。 PyYAML が無ければ None。"""
    try:
        import yaml                             # 製品のパッケージの依存（`pyproject.toml`）
    except ImportError:
        return None

    class _Dumper(yaml.SafeDumper):
        def ignore_aliases(self, data) -> bool:
            return True

    return yaml.dump(doc, Dumper=_Dumper, allow_unicode=True, sort_keys=False, default_flow_style=False)


def draft(args: argparse.Namespace) -> int:
    """下書きを標準出力に出す（読むだけ）。"""
    machine = ra.load_machine(Path(args.machine).absolute())
    got = ra.draft(machine.work_root, args.product)
    text = _yaml_text(got.doc)
    if text is None:
        _say("[draft] 止めます: PyYAML が要ります（製品のパッケージの依存）")
        return FAILED
    sys.stdout.write(text)
    sys.stdout.flush()
    if got.left_out:
        _say("[draft] レシピに書けないので入れなかった鍵: " + ", ".join(got.left_out))
    return OK


def overwrite(args: argparse.Namespace) -> int:
    """照らしてから、 名指しした製品だけを上書きする（`--check` は何も書かない）。"""
    tag = "[overwrite --check]" if args.check else "[overwrite]"
    names = tuple(dict.fromkeys(args.product or ()))
    if not args.check and not names:
        _say(f"{tag} 止めます: 上書きする製品を --product で名指ししてください（見るだけなら --check）")
        return USAGE
    recipes = Path(args.recipes).absolute()
    machine_path = Path(args.machine).absolute()
    config_root = Path(args.config_root).absolute()
    venvs = Path(args.venvs).absolute() if args.venvs else recipes.parent.parent / VENVS_DIR
    machine = ra.load_machine(machine_path)
    if machine.kind not in OVERWRITE_KINDS:
        raise ra.RecipeError(f"機体の設定の種類が {machine.kind} です。 上書きの命令は開発の機体（kind: dev）だけで流します"
                             "（据え付けた機体の上書きは、 配置の決まりに従う配置の操作で、 人が行います）")
    # 案件の組み立て器を何も書かずに流す（設定の置き場所と作業ルートと Repository の重なり・案件だけの照らし・書いたと
    # 確かめられない設定・判定の venv に問う照らし〔serve と同じ判定の venv の python を渡す。 #699〕。 断れば、 ここで止まる）
    req = product_launch.AssembleRequest(repo=recipes.parent, recipes=recipes, machine_path=machine_path,
                                         config_root=config_root, machine=machine.for_launch(), dry=True,
                                         ai_python=venvs.joinpath(*AI_PYTHON))
    got = assembly.assemble(req)
    products = ra.load_products(recipes)
    named = [p for p in products if p.name in names]
    # 名指しの上書きの後に残るずれ（ほかの製品と、 上書きできない形のファイル）と、 上書きする物（何も書かない）
    left = ra.product_files(machine.work_root, products, dry=True, overwrite=names, backup_root=config_root)
    for rel in got.foreign:
        print(f"{tag} 書いたと確かめられない設定（設定の置き場所。 serve が止まる）: {rel}")
    for rel, keys in left.drift.items():
        print(f"{tag} ずれ（上書きしない。 serve が止まる）: {rel}: {', '.join(keys)}")
    if args.check:
        for rel in left.overwritten:
            print(f"{tag} 上書きする: {rel}")
        if got.foreign or left.drift:
            return REFUSED
        print(f"{tag} OK")
        return OK
    stuck = ra.product_files(machine.work_root, named, dry=True, overwrite=names, backup_root=config_root).drift
    if stuck:
        _say(f"{tag} 止めます: 名指しした製品の次のファイルは、 上書きできない形です（何も書いていません。 中身を確かめて"
             "動かすのは人）: " + ", ".join(stuck))
        return REFUSED
    done = ra.product_files(machine.work_root, named, dry=False, overwrite=names, backup_root=config_root)
    for rel in done.written:
        print(f"{tag} 作った: {rel}")
    for rel in done.overwritten:
        print(f"{tag} 上書きした: {rel}")
    for path in done.backups:
        print(f"{tag} 控え: {path}")
    if not (done.written or done.overwritten):
        print(f"{tag} 名指しした製品に、 上書きする物はありませんでした")
    return OK


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=PROG, description="作業ルートの製品の設定のずれを直す命令")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("draft", help="作業ルートの値からレシピの下書きを標準出力に出す（読むだけ）")
    d.add_argument("--machine", required=True, help="機体の設定（作業ルートを読む）")
    d.add_argument("--product", required=True, help="製品の名前")
    d.set_defaults(run=draft)
    o = sub.add_parser("overwrite", help="人が名指しした製品だけを、 レシピの値で上書きする（開発の機体だけ）")
    o.add_argument("--recipes", required=True)
    o.add_argument("--machine", required=True)
    o.add_argument("--config-root", required=True, help="設定の置き場所（控えを置く）")
    o.add_argument("--venvs", default=None,
                   help="venv の置き場（serve と同じ物。 既定も同じ。 その判定の venv で、 組み立ての部品が判定側の表に問う）")
    o.add_argument("--product", action="append", help="上書きする製品（人が名指しした物。 繰り返して並べる）")
    o.add_argument("--check", action="store_true", help="見るだけ（何も書かない）")
    o.set_defaults(run=overwrite)
    return p


def main(argv: "list[str]") -> int:
    """`draft`・`overwrite` を流す（`argv` は命令の名前から）。"""
    try:
        args = _parser().parse_args(list(argv))
    except SystemExit as e:
        return int(e.code or 0)
    tag = f"[{args.command}]"
    try:
        return args.run(args)
    except ra.RecipeError as e:
        _say(f"{tag} 止めます: {e}")
        return REFUSED
    except ra.AssemblyError as e:
        _say(f"{tag} 止めます: {e}")
        return FAILED
    except OSError as e:
        _say(f"{tag} 止めます: {type(e).__name__}: {e}")
        return FAILED
