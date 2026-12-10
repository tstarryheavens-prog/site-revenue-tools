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

### 4. Orphan linker (`orphans`)
孤立ページ（入リンク0件）へ、どこからリンクを張ればよいかを提案します。同じセクションの兄弟ページを優先し、残りは入リンクの強いページから選びます（1ページへの挿入は上限あり）。

```bash
# 提案だけ（サイトマップ対象）
site-revenue-tools orphans https://example.com/sitemap.xml --json-out plan.json
# ローカルHTMLなら適用も可能（</body> 直前に「関連ページ」navを冪等に挿入）
site-revenue-tools orphans ./dist --apply
```

再実行しても同じリンクは重複しません。適用はローカルディレクトリのみ、リモートサイトは提案のみです。

## GA4 / Search Console fetch (optional)

```bash
pip install '.[analytics]'   # google-auth + requests

site-revenue-tools fetch-gsc --credentials sa.json \
  --site https://example.com/ --days 28 --json-out reports/gsc.json

site-revenue-tools fetch-ga4 --credentials sa.json \
  --property 123456789 --days 28 --json-out reports/ga4.json
```

One-time setup (per Google account):

1. Google Cloud: create/select a project, enable **Google Analytics Data API**
   and **Search Console API**, create a service account, download its JSON key.
2. Search Console: add the service-account email to each property
   (Settings → Users and permissions → Full user).
3. GA4: add the service-account email to each property
   (Admin → Property access management → Viewer). The numeric property ID is
   under Admin → Property settings (not the `G-...` measurement ID).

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
