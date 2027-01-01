# 使うデータの版、利用条件、出典の書き方

規約の原文は2026年12月30日に各サイトで読み直した(issue #3)。応募条件の原文は [criteria.md](criteria.md)、データの量や速さは [check/result.md](check/result.md)。

## 1. 一覧
| データ | 使い道 | 版と取得元 | 規約 | 応募条件 |
|---|---|---|---|---|
| Overture Maps の建物 | 日本と世界の比較 | `2026-12-16.0`、`theme=buildings/type=building`(`sources[0].dataset = 'OpenStreetMap'`)。Azure の公開の置き場 `overturemapswestus2` | [ODbL](https://docs.overturemaps.org/attribution/) | 使える |
| Overture Maps の道路 | 最寄りの道の方角 | 同じ版、`theme=transportation/type=segment`(`sources[0].dataset = 'OpenStreetMap'`) | [ODbL](https://docs.overturemaps.org/attribution/) | 使える |
| 国土地理院 最適化ベクトルタイル | 日本の中の測定 | [`optimal_bvmap-v1.pmtiles`](https://github.com/gsi-cyberjapan/optimal_bvmap)。16,900,460,966バイト、最終更新 2026年11月26日、ETag `8f362ed1d08130b73c6936bc72d0fc76-2015` | [国土地理院コンテンツ利用規約(PDL1.0)](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) | 使える(公式ページの「地理院タイル」) |
| OpenStreetMap の施設の輪郭 | 米軍基地と自衛隊の施設の中と外を分ける | Overture の同じ版 `2026-12-16.0`、`theme=base/type=land_use`(`subtype=military`、`sources[0].dataset = 'OpenStreetMap'`)。別には取得していない | [ODbL](https://docs.overturemaps.org/attribution/) | 使える |
| Overture Maps の国境の線 | 国境の両側の比較 | 同じ版、`theme=divisions/type=division_boundary`(`subtype=country`、`class=land`)。国の名前は `type=division` | [ODbL](https://docs.overturemaps.org/attribution/) | 使える |
| 2020年国勢調査 500mメッシュ | 外国人の多い地域を決める | e-Stat 統計地理情報システム、統計表 `T001101` | [e-Stat 利用規約](https://www.e-stat.go.jp/terms-of-use) | 使える |
| 市区町村別メッシュ・コード一覧 | 外国人の多い地域と、同じ市区町村の相手を選ぶ | 総務省統計局、令和2年10月1日現在。[公開ページ](https://www.stat.go.jp/data/mesh/m_itiran.html) | [統計局の利用ルール(PDL1.0 に準拠)](https://www.stat.go.jp/info/riyou.html) | 使える |
| Natural Earth の国の境目と海岸線 | 区画がどの国かを決める。地図の図に線を引く | v5.1.2([GitHub の置き場](https://github.com/nvkelso/natural-earth-vector))。国の境目は `ne_10m_admin_0_countries_jpn`(日本の立場の版)、海岸線は `ne_50m_coastline` | [パブリックドメイン](https://www.naturalearthdata.com/about/terms-of-use/) | 使える |

- どのデータも、非商用に限るもの、商用利用に事前の相談・許可・通知が要るもの、スクレイピングで集めたもの、個人情報には当たらない。
- **Overture の公開期間は最長60日**([公式の説明](https://docs.overturemaps.org/release-calendar/))。使う版は、おおむね2027年2月中旬に公開の置き場から消える。次の版は2027年1月20日の予定で、応募の締切より後になる。記事には「版の番号を新しいものに替えて動かす」と書き、この版の集計表は自分で公開する。
- 国土地理院のファイルは同じ名前のまま更新される。ETag が変わったら別の版として扱う。
- **Overture の `sources` 確認(2026-12-16.0)**: `transportation/segment`(`subtype = 'road'`、対象6種)の全世界を調べたところ、OpenStreetMap が 202,656,449件、TomTom が 322,328件(0.16%)、複数ソース混在が 0件だった。`base/land_use`(`subtype = 'military'`、日本の範囲)は 5,924件すべてが OpenStreetMap のみだった。TomTom 由来を含めないよう、`ingest_overture` に加えて `join_roads`・`bases`・`local_run.py`・`probe_overture` も `sources[0].dataset = 'OpenStreetMap'` で絞る形にそろえた。
- **国境の線の `sources` 確認(2026-12-16.0)**: `divisions` には geoBoundaries など、OpenStreetMap ではない出典(CC BY 4.0)のデータも入りうる。陸の国境374本はすべて OpenStreetMap だけだった。このうち47本は `is_disputed` が付いた線(国どうしが争っている国境と、境が不明で推定した国境)で、比較から外す。`type=division` から使うのは、国の符号と名前だけ。

### Overture の次の版を使うとき
`sources` の1件ごとに、どの部分の出典かを示す `property` がある。`""` は地物の全体、`/geometry` は形だけの出典([公式の定義](https://github.com/overturemaps/schema/blob/main/packages/overture-schema-common/src/overture/schema/common/sources.py))。`/geometry` が別にあれば、形の出典は全体の出典と違うことがある。

ノートブックは `sources[0]` だけを見て OpenStreetMap のものを選ぶ。先頭が全体の出典とは限らない。`2026-12-16.0` の香川の範囲(東経133.45〜134.45度、北緯34.0〜34.6度)でも、道路の23,647件は先頭が `/routes`(路線名)の出典だった。この範囲の建物、道路、施設の輪郭に、`/geometry` の出典は無かった。

版を替えたら、取り込む前に次を確かめる。

1. `%run minami_lib` の後で次を動かし、3つとも0件になることを見る。数えるのは、ノートブックが選ぶもののうち、全体と形の出典がどれも OpenStreetMap だとは確かめられない地物。別のデータの名前があるもののほか、名前が空のものや、全体の出典が無いものも入る。

   ```python
   release = "新しい版の番号"
   sure = """coalesce(exists(sources, s -> s.property = '')
       AND forall(sources, s -> NOT (s.property = '' OR s.property LIKE '/geometry%') OR s.dataset <=> 'OpenStreetMap'), false)"""
   for theme, kind, where in (("buildings", "building", "true"), ("transportation", "segment", f"subtype = 'road' AND class IN {tuple(OVERTURE_ROADS)}"), ("base", "land_use", "subtype = 'military'")):
       d = spark.read.parquet(*overture_files(release, theme, kind)).where(where).where("sources[0].dataset = 'OpenStreetMap'")
       print(kind, d.where(f"NOT {sure}").count())
   ```

2. 0件でなければ、`ingest_overture`、`join_roads`、`bases`、`probe_overture`、`local_run.py`、`outlines.py` の絞り込みに、上の `sure` と同じ意味の条件を足して、その地物を外す。`local_run.py` は Python、`outlines.py` は DuckDB なので、それぞれの書き方に直す。外さずに使うなら、その出典の規約を確かめ、1節と2節の表、図の出典に足す。

`borders` は `sources` のすべてが OpenStreetMap の線だけを使うので、この確認は要らない。この式は、香川の範囲の実データ(3つとも0件)と、出典を別のデータにしたり、名前を空にしたり、全体の出典を消したりした作り物の行(見つかる)で、手元の Spark 3.5 を使って確かめた。Fabric では動かしておらず、全世界の建物の `/geometry` も調べていない。

## 2. 記事と図に書く出典
記事の末尾に全部を書き、地図の図には、その図で使ったものを図の中か説明に書く。

| データ | 書き方 |
|---|---|
| Overture / OpenStreetMap | `© OpenStreetMap contributors, Overture Maps Foundation`。ODbL で提供されていると分かるように、https://www.openstreetmap.org/copyright へのリンクを付ける |
| 国土地理院 | `出典:国土地理院ウェブサイト(https://github.com/gsi-cyberjapan/optimal_bvmap)`、加えて `国土地理院 最適化ベクトルタイルを加工して作成` |
| 国勢調査 | `出典:「令和2年国勢調査 地域メッシュ統計」(総務省統計局)、政府統計の総合窓口(e-Stat)(https://www.e-stat.go.jp/)`、加えて `「令和2年国勢調査 地域メッシュ統計」(総務省統計局)を加工して作成` |
| 市区町村別メッシュ・コード一覧 | `「市区町村別メッシュ・コード一覧」(総務省統計局)(https://www.stat.go.jp/data/mesh/m_itiran.html)を加工して作成` |
| Natural Earth | 義務は無いが `Made with Natural Earth` と書く |

国土地理院と国勢調査は、加工したことを書き、国が作ったように見せないことが条件になっている。

## 3. 公開してよいもの
使える条件は、リポジトリの [LICENSE](../../LICENSE) に種類ごとに書いた。

| 公開するもの | 条件 | 判断 |
|---|---|---|
| ノートブック、パイプラインの定義 | 自分で書いたもの | 公開する |
| 記事の図 | 出典を付ける | 公開する |
| 区画ごとの集計表(Overture 由来) | OpenStreetMap を加工したデータの配布に当たりうるので、ODbL で公開すると明記し、ライセンスへリンクする | 公開する |
| 区画ごとの集計表(国土地理院 由来) | 出典と加工したことを書く | 公開する。Overture 由来の表とは別のファイルにする |
| 外国人の多い地域の集計表 | 国土地理院の条件に加え、国勢調査と市区町村別メッシュ・コード一覧の出典を書く | 集計した数字だけを公開する |
| 基地と施設の集計表 | 施設の輪郭が Overture 由来なので ODbL にする。建物は国土地理院のデータなので、その出典と加工したことも書く | 集計した数字だけを公開する。施設ごとの棟数(`japan_bases_each.csv`)は、記事の「931棟のうち538棟」を計算し直すのに要るので公開する |
| 「1棟1行」の表 | 量が大きく、記事には要らない | 公開しない。作る手順を公開する |

## 4. 確認できていないこと
- 国土地理院の規約には「第三者が権利を持つものは利用者が確かめる」とある。建築物と道路の中に該当するものがあるという表示は見つかっていないが、無いとも書かれていない。
- 区画ごとの集計表が ODbL の「派生データベース」と「作成された著作物」のどちらに当たるかは、解釈が分かれうる。厳しいほうに合わせて ODbL で公開する。
