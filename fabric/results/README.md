# 集計表

[summarize.py](../tools/summarize.py) が作る。何を数えたかは [method.md](../../idea/plan/method.md) にある。区画別の表は南か北に開いた建物が400棟以上ある区画だけを使う。まとめの表(`*_group.csv`)の「全部」行は400棟未満の区画も含めた合計で、世界集計(`world_group.csv`)では400棟未満の区画で道の結び付けを省いているため、道を使わない `ns_all` と `ew_all` だけを載せている。

| フォルダ | 元の地図 | 使うときの条件 |
|---|---|---|
| `gsi/` | 国土地理院 最適化ベクトルタイル(ETag `8f362ed1d08130b73c6936bc72d0fc76-2015`)を加工して作成。`japan_foreign.csv` は「令和2年国勢調査 地域メッシュ統計」と[「市区町村別メッシュ・コード一覧」](https://www.stat.go.jp/data/mesh/m_itiran.html)(どちらも総務省統計局)も加工して作成 | 出典:国土地理院ウェブサイト(https://github.com/gsi-cyberjapan/optimal_bvmap)、政府統計の総合窓口(e-Stat)(https://www.e-stat.go.jp/) |
| `overture/` | Overture Maps `2026-12-16.0` のうち、元が OpenStreetMap の建物と道路、施設の輪郭 | © OpenStreetMap contributors, Overture Maps Foundation。[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) で公開する。`japan_bases*.csv` の建物は国土地理院 |

国の境目は Natural Earth(日本の立場の版、v5.1.2)。

| 列 | 意味 |
|---|---|
| `ns_all` / `ns_side` | 南北比。全部の家 / 道が東か西にある家だけ |
| `ew_all` / `ew_side` | 東西比。全部の家 / 道が北か南にある家だけ |
| `sun` | 道の影響を除いた南北比 = √(道が北の家の南北比 × 道が南の家の南北比)。1倍より大きければ南に、小さければ北に偏る。南半球でも同じ式で、太陽の側に開くと1倍より小さくなる |
| `street` | 道の力 = √(道が南の家の南北比 ÷ 道が北の家の南北比) |
| `street_ns` / `street_ew` | 道の力を、南北に開いた家 / 東西に開いた家だけで出したもの。`street_ns` は `street` と同じ式。国ごとの図の道の力は、2つの幾何平均 |
| `part` | `下見に使っていない` は、当初の下見に重なる区画を除いた合計。先に試した香川県の周りは除いていない |
| `to_road` / `from_road` | 道の側 / 道の反対側に開いた家の割合 |
| `_lo` `_hi` | 95%区間 |
| `_n` | 比に使った棟数 |
| `_median` | 区画ごとの値の中央値 |
| `notched` | 欠けのある建物 ÷ 40〜300㎡の建物 |
