# Fabric で動かすもの

建物の輪郭から「どちら側に開いた形か」を測り、区画ごとの南北比を出す。何をどう数えるかは [method.md](../idea/plan/method.md)、データの版と出典は [data.md](../idea/plan/data.md) にある。

## 流れ
```mermaid
flowchart LR
  A[国土地理院<br>PMTiles] -->|必要なタイルだけ保存| B[ingest_gsi]
  C[Overture Maps<br>Azure の公開の置き場] -->|OneLake ショートカット<br>写しを作らない| D[ingest_overture]
  C -->|道路| E
  B --> S[(stg_building<br>stg_road)]
  D --> S
  S --> E[join_roads]
  E --> F[(building<br>1棟1行)]
  F --> G[aggregate]
  G --> H[(cell_stats<br>1区画1行)]
  G --> I[(group_stats<br>まとめ)]
```
パイプライン `minami` が、国土地理院、Overture の順に、取り込みから集計までを通す。

| もの | 役目 |
|---|---|
| `minami_lib` | 計算の本体。ほかのノートブックが `%run` で読み込む。Fabric に標準で入っているライブラリだけを使う |
| `ingest_gsi` | 国土地理院のタイルを、必要な範囲だけ約32MBのかたまりでレイクハウスに置き、測る。取得済みのかたまりは取り直さない |
| `ingest_overture` | Overture の建物をショートカット越しに読んで測る |
| `join_roads` | 建物に最寄りの道の方角を付ける |
| `aggregate` | 棟数、比、95%区間を出し、CSV も書く |
| `confirm` | 下見に使っていない場所だけで、太陽の力と道の力を計算し直す |
| `bases` | 米軍基地と自衛隊の施設の中と外を比べる |
| `foreign` | 外国人の多い地域を、同じ市区町村のほかの地域と比べる |
| `north` | 家の形だけで北を当てる |
| `lookup` | 緯度と経度を入れると、その場所の南北比と2つの力を答える |
| `probe_overture` | 小さい範囲を1回読み、つながるかと速さを確かめる |

## パイプラインに渡す値
| 名前 | 例 | 意味 |
|---|---|---|
| `region` | `kagawa` | 結果に付ける名前。同じ名前で動かすと、その分だけを入れ替える |
| `bbox` | `133.45,34.00,134.45,34.60` | 西,南,東,北。0.05度の倍数にする。空なら全部 |
| `release` | `2026-12-16.0` | Overture の版 |
| `maps` | `gsi,overture` | 使う地図 |
| `extra` | `no` | `yes` なら、全国と全世界が済んだ後の追加検証(`confirm`、`bases`、`foreign`、`north`)も続けて動かす |
| `min_ns` | `0` | 南か北に開いた建物がこれより少ない区画は、道を探さず落とす |

## 自分のワークスペースで動かす
1. Fabric の試用版を始め、ワークスペースとレイクハウス `minami` を作る(レイクハウスのスキーマは無しにする)。
2. レイクハウスの `Files` に、Azure Blob Storage のショートカットを作る。
   - 接続先: `https://overturemapswestus2.blob.core.windows.net/release`。**コンテナの `release` まで書く**。アカウントだけだと、匿名の接続テストに失敗する。
   - 認証: 匿名。名前: `overture_release`。
3. ワークスペースの設定 → Data Engineering/Science → Spark 設定 → 高コンカレンシーで、「パイプラインで複数のノートブックを実行する」を有効にする。全工程が1つの Spark セッションを使い回す。
4. 手元で `uv tool install ms-fabric-cli` と `fab auth login` を行う。
5. [fx.py](tools/fx.py) の `WS`(ワークスペースの番号)と `LH`(レイクハウスの番号)、[make_pipeline.py](tools/make_pipeline.py) の `WS`、各ノートブックの先頭にある番号を自分のものに替える。
6. 取り込んで動かす。
   ```sh
   python3 fabric/tools/make_pipeline.py
   uv run --with ms-fabric-cli python fabric/tools/fx.py deploy minami_lib ingest_gsi ingest_overture join_roads aggregate
   uv run --with ms-fabric-cli python fabric/tools/fx.py deploy minami
   uv run --with ms-fabric-cli python fabric/tools/fx.py run minami
   ```

Overture の版は最長60日で公開が終わる。`release` には公開中の版を渡す。

## つまずいた所
- **ショートカットのフォルダを Spark で開くと、一覧が終わらない。** Overture の置き場は階層つき(ADLS Gen2)で、Blob 型のショートカットではフォルダの中に自分自身が見えた。ADLS Gen2 型のショートカットは、匿名の接続では作れなかった。そこで、ファイル名だけを公開の置き場の一覧から取り、中身はショートカットから読んでいる。
- **パイプラインの2本目のノートブックが、毎回 HTTP 430 で断られた。** 試用版の F4 で使える Spark は最大16 vCore で、標準の構成では1本で使い切る。前のノートブックの片付けが終わる前に次が始まるのが原因だった。上の設定と、各工程に付けた同じセッションタグ(`minami`)で、1つのセッションを使い回すと通った。
- **shapely も、ベクトルタイルを読むライブラリも、標準の環境には入っていない。** 追加せずに済むよう、必要な計算は numpy と scipy だけで書いた。

## テスト
下見の実装、shapely、シミュレーションと突き合わせる。
```sh
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with pytest pytest fabric/tests
```
手元で同じ範囲を測るときは [local_run.py](tools/local_run.py) を使う。

## 記事の材料

Fabric の `aggregate` ノートブックは、建物が開いた方角と最寄りの道の方角ごとに棟数を数え、区画別・全体の集計をレイクハウスの `cell_stats` と `group_stats` に保存する。`north` ノートブックは、区画ごとに見る軒数を変えて正答率を計算し、`north` 表に保存する。どちらも結果を `Files/export/` に CSV で書き出す。

手元のPCでは、書き出した CSV から次の表と図を作る。

| 命令 | 作るもの |
|---|---|
| `fx.py get Files/export/名前.csv 手元/名前.csv` | Fabric が書き出した CSV の写し |
| `summarize.py 手元のフォルダ` | `*_cells.csv` から国別・緯度別の集計表を作る。`*_north.csv` の区画別の正答率は、日本、海外の北半球、海外の南半球に分けてまとめる |
| `figures.py` | [results/](results/README.md) の集計表から `figures/` の図を作る |
| `check_article.py` | [記事の下書き](../article/draft.md) の数字が集計表と合っているかの確認 |

国別・緯度別の集計では、`summarize.py` が道の側と反対側に開いた家の割合（`to_road`、`from_road`）と、南北と東西それぞれの道の力（`street_ns`、`street_ew`）も計算する。

記事に載せた国別の北当ては、書き出した `world_overture_north.csv` から `n = 300` の行を選び、国コード（`country`）ごとに正答率（`south`）の中央値を求めた。
