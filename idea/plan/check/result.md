# データの量、計算時間、規約を確かめた結果

2026年12月29日に確かめた。企画は [plan.md](../plan.md)。

| 確かめたこと | 結果 | スクリプト |
|---|---|---|
| 国土地理院の全国ファイル(PMTiles) | 1ファイル16.9GB。建物が入る縮尺16は2,159,185枚、9.05GB | `tiles_index.py` |
| 手元のPC(M3、8コア、16GB)で欠けの向きを全国分測る時間 | 無作為の600枚、24,911棟を1.0秒で処理。全国は1コアで約1時間と推計。ダウンロードは含まない | `tiles_speed.py` |
| 同じ測定に、最寄りの道の判定も加えた時間 | 別の600枚、30,833個の輪郭を1.1秒で処理。全国は1コアで約1時間と推計。輪郭は延べ約0.9〜1億個で、タイルの境目で切れた建物を重ねて数えている | `tiles_speed_road.py` |
| Overture Maps の世界の建物(2026-12-16.0) | 277.7GB。道路は73.1GB。Azure の公開の置き場から、認証なしで読めた | `overture_size.py` |
| Overture の建物のうち、都市の5km四方だけを読む量 | 要る列だけで約43GB(512ファイル中60の目次からの推計) | `overture_prune_city.py` |
| 同じく、北緯30〜45度と南緯25〜50度だけを読む量 | 要る列だけで約58GB(同じ60ファイルからの推計) | `overture_prune_lat.py` |
| 手元の回線で Azure から落とす速さ | 毎秒2.4MB(50秒の計測1回)。350.8GBなら約40時間 | curl |
| 手元のディスクの空き | 102GB | df |
| 日本の町を OpenStreetMap で測っても南に偏るか | 下の表 | `osm_vs_gsi.py` |
| Natural Earth の都市の一覧 | 7,342都市、228の国と地域。日本は69で、下見の町を除くと北緯30〜45度に24しか残らない | — |
| 自衛隊の施設の中にある、欠けのある建物 | 床40〜1000㎡で約2,000棟、40〜300㎡で1,395棟以下。1,395棟には米軍岩国の分を含む。**向きの数字は見ていない** | `sdf_count.py` |

県庁所在地の5km四方、全部の家で数えた南北比(道路の影響は除いていない)。東西比は対照。
| 市 | OpenStreetMap 南北比(東西比) | 国土地理院 南北比(東西比) |
|---|---|---|
| 前橋 | 1.57 (1.20) | 2.59 (1.24) |
| さいたま | 1.87 (1.07) | 2.16 (1.12) |
| 名古屋 | 1.17 (0.98) | 1.19 (0.99) |
| 仙台 | 1.89 (1.09) | 2.06 (1.10) |
| 岡山 | 1.79 (1.04) | 1.90 (1.04) |

熊本も試したが、時間切れで取れなかった。

規約:
- 国土地理院の最適化ベクトルタイルは、国土地理院コンテンツ利用規約(PDL1.0)で使え、出典の明示が要る。基本測量成果ではないので、測量法の申請の対象に入っていない。[説明](https://github.com/gsi-cyberjapan/optimal_bvmap) / [規約](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) / [申請の対象](https://www.gsi.go.jp/LAW/2930-index.html)
- 下見で使った `experimental_bvmap` も同じ規約で、基本測量成果ではない。[説明](https://maps.gsi.go.jp/development/vt_expt.html)
- Overture の建物は ODbL。[説明](https://docs.overturemaps.org/attribution/)
- Fabric の試用版は F4 か F64 で、OneLake は1TBまで、期間は60日。Spark の順番待ちの仕組みは使えない。[試用版](https://github.com/microsoftdocs/fabric-docs/blob/main/docs/fundamentals/fabric-trial.md) / [順番待ち](https://github.com/microsoftdocs/fabric-docs/blob/main/docs/data-engineering/job-queueing-for-fabric-spark.md)
- 国勢調査の500m升目(e-Stat)は、商用利用も加工もできる。出典と、加工したことを書く。第三者が権利を持つ部分は別に確かめる。[規約](https://www.e-stat.go.jp/terms-of-use)(2026年12月30日に確認)
- Natural Earth はパブリックドメインで、許可も出典の表示も要らない。[規約](https://www.naturalearthdata.com/about/terms-of-use/)
- Azure Blob Storage へのショートカットは、認証方式に「匿名」を選べる。[説明](https://github.com/microsoftdocs/fabric-docs/blob/main/docs/onelake/shortcuts/create-blob-shortcut.md) Overture の置き場で動くかは試していない。
- F64 より小さい容量では、Power BI の画面を見る人にも有料か試用のライセンスが要る。[説明](https://github.com/MicrosoftDocs/fabric-docs/blob/main/docs/enterprise/licenses.md)

スクリプトは作業用の一時フォルダで動かしたもの。`tiles_index.py` が作る `z16.json` と `h.json`、Natural Earth の `ne.json` を同じ場所に置いて動かす。
