# site-revenue-tools

Revenue-lifting tools for content sites. Python 3.10+, standard library only, no dependencies.

対象：運営サイトの収益を上げるための最小ツール群。

## Tools

### 1. AdSense checker (`adsense`)
サイトのトップページと `ads.txt` を取得し、収益化の前提条件を機械判定します。

- `ads.txt` の形式（`google.com, pub-XXXX, DIRECT, f08c47fec0942fa0`）の検証
- ページ内の `ca-pub-XXXX` と `adsbygoogle` スクリプトの有無
- publisher ID の不一致（ads.txt とページ間で別ID＝収益の取りこぼし）

```bash
site-revenue-tools adsense https://example.com --pub ca-pub-0000000000000000
site-revenue-tools adsense https://example.com https://example.org --json-out report.json
```

判定は `ok / warn / fail`。ID不一致と ads.txt 不在は `fail`、スクリプト不在は `warn`（自動広告運用のサイトもあるため）。

### 2. Internal-link auditor (`links`)
サイトマップ（またはローカルHTMLディレクトリ）からページ一覧と内部リンクを受け取り、

- 孤立ページ（入リンク0件）＝検索エンジンにも読者にも辿れないページ
- 壊れた内部リンク候補（リンク先がサイト内に存在しない）
- 入リンクの少ない危険ページTOP

を出力します。孤立ページへの「次に読む記事」編成が内部リンク自動編成の第一歩です。

```bash
site-revenue-tools links https://example.com/sitemap.xml --limit 100
site-revenue-tools links ./dist --json-out links.json
```

### 3. Experiment ledger (`ledger`)
タイトル／サムネイル／広告配置などの実験の勝敗を記録し、バリアント別の勝率を集計します。
「直感で最適化」から「台帳で最適化」へ移るための最小記録形式（JSONL、追記のみ）。

```bash
site-revenue-tools ledger add --kind title --name A --metric ctr --value 0.032 --note "数字入り"
site-revenue-tools ledger add --kind title --name B --metric ctr --value 0.021
site-revenue-tools ledger summary   # バリアント別 平均/勝敗
```

## Install

```bash
pip install .
# or run without installing:
PYTHONPATH=src python3 -m site_revenue_tools.cli adsense https://example.com
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License
MIT
