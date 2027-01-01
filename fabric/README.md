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
  S -->|全部の棟数| G
  W[Natural Earth<br>国の境目] --> G
  S -->|big_from を渡したとき| V[roofs] --> Z[(roof_stats<br>広い屋根)]
  G --> H[(cell_stats<br>1区画1行)]
  G --> I[(group_stats<br>まとめ)]
  F --> X[confirm・bases・foreign]
  C -->|施設の輪郭| X
  H --> X
  Q[国勢調査・市区町村の一覧<br>総務省統計局] --> X
  F --> N[north]
  H --> N --> R[(north<br>区画別の北当て)]
  H --> Y[countries]
  R --> Y --> T[(country_stats・latitude_stats<br>north_country_stats)]
  H -->|写しを作らない| J[minami_cells<br>表定義]
  J --> K[minami_map<br>Power BI の画面]
```
パイプライン `minami` が、国土地理院、Overture の順に、取り込みから集計までを通す。`extra=yes` を渡すと、`confirm` から `countries` までの追加検証とまとめも動かす。

| もの | 役目 |
|---|---|
| `minami_lib` | 計算の本体。ほかのノートブックが `%run` で読み込む。Fabric に標準で入っているライブラリだけを使う |
| `ingest_gsi` | 国土地理院のタイルを、必要な範囲だけ約32MBのかたまりでレイクハウスに置き、測る。取得済みのかたまりは取り直さない。取っている途中で地図が別の版に替わったら、失敗して止まる |
| `ingest_overture` | Overture の建物をショートカット越しに読んで測る |
| `join_roads` | 建物に最寄りの道の方角を付ける |
| `aggregate` | 棟数、比、95%区間を出し、CSV も書く |
| `confirm` | 当初の下見に重なる区画を除き、道が北の家と南の家で平均した南北比と道の力を計算し直す |
| `bases` | 米軍基地と自衛隊の施設の中と外を比べる |
| `foreign` | 外国人の多い地域を、同じ市区町村のほかの地域と比べる |
| `north` | 家の形だけで北を当てる |
| `countries` | `cell_stats` と `north` を、国別(`country_stats`)、緯度別(`latitude_stats`)、国別の北当て(`north_country_stats`)にまとめ、CSV も書く。国や緯度の帯ごとに Spark が分担する |
| `roofs` | 四角い建物も含めた広い建物を、区画ごとに数える(`roof_stats`)。[ほかの仕事に使う例](#ほかの仕事に使う例) |
| `borders` | 陸の国境の両側を比べる。パイプラインには入れておらず、全世界の集計の後に1本で動かす |
| `thresholds` | 面積の帯や数える条件を変えて、日本の区画を数え直す。これもパイプラインには入れておらず、全国か全世界の集計の後に1本で動かす |
| `lookup` | 緯度と経度を入れると、その場所の南北比、道が北の家と南の家で平均した南北比、道の力を答える |
| `minami_cells` | Power BI の表定義(セマンティックモデル)。`cell_stats` を Direct Lake で直接読み、画面に出す比を棟数から計算する |
| `minami_map` | Power BI の画面(レポート)。世界地図か日本地図から場所を選ぶと、その場所の値が出る |
| `probe_overture` | 小さい範囲を1回読み、つながるかと速さを確かめる |

## パイプラインに渡す値
| 名前 | 例 | 意味 |
|---|---|---|
| `region` | `kagawa` | 結果に付ける名前。同じ名前と地図で動かすと、版が違っても、その分の結果を入れ替える。前の版の結果を残して比べたいときは、別の名前を付ける |
| `bbox` | `133.45,34.00,134.45,34.60` | 西,南,東,北。0.05度の倍数にする。空なら全部。順番が違えば失敗する |
| `release` | `2026-12-16.0` | Overture の版 |
| `maps` | `gsi,overture` | 使う地図。空にすると、地図の取り込みから集計までを省く。国土地理院の地図(`gsi`)は日本にしか無いので、海外の範囲では `overture` だけにする。`gsi` を付けたままでも失敗はせず、その分を省いて `overture` へ進む。このとき、同じ `region` に残っていた `gsi` の建物、道路、集計の結果は消える。追加検証の結果は、範囲や版を変えて動かし直したときと同じで、`extra=yes` でもう一度動かすまで前のものが残る。前のものが混ざったままだと、`summarize.py` が公開する表を書き換えずに止まる |
| `extra` | `no` | `yes` なら、全国と全世界が済んだ後の追加検証(全国と全世界の `confirm`、`north`、`countries`、全国の `bases` と `foreign`)も続けて動かす |
| `min_ns` | `0` | 南か北に開いた建物がこの数より少ない区画では、最寄りの道を探さない。道を使わない全体の比には、その区画も含める。どの区画もこの数に届かないと集計が失敗するので、狭い範囲では `0` にする |
| `big_from` | 空 | 面積(㎡)。値を渡すと、この面積以上の建物を四角い建物も含めて残し、`roofs` が区画ごとに数える。家の向きの集計は変わらない。空なら `roofs` は動かない |

## 自分のワークスペースで動かす
1. Fabric の試用版を始め、ワークスペースとレイクハウス `minami` を作る(レイクハウスのスキーマは無しにする)。
2. レイクハウスの `Files` に、Azure Blob Storage のショートカットを作る。
   - 接続先: `https://overturemapswestus2.blob.core.windows.net/release`。**コンテナの `release` まで書く**。アカウントだけだと、匿名の接続テストに失敗する。
   - 認証: 匿名。名前: `overture_release`。
3. ワークスペースの設定 → Data Engineering/Science → Spark 設定 → 高コンカレンシーで、「パイプラインで複数のノートブックを実行する」を有効にする。全工程が1つの Spark セッションを使い回す。
4. Python 3.11以上を使う。リポジトリのルートで `uv tool install ms-fabric-cli` を実行し、`fab auth login` で Fabric にサインインする。
5. リポジトリ直下の [config.toml](../config.toml) を `config.local.toml` という名前で写し、`id` に自分のワークスペースの ID を書く。ID は、Fabric でワークスペースを開いたときの URL の `/groups/` に続く値。ほかのファイルは直さなくてよい。`fx.py deploy` が、ノートブックやパイプラインの `{{workspace}}` と `{{minami.Lakehouse}}` を、このワークスペースの ID と、`minami` という名前のレイクハウスの ID に置き換えて取り込む。
6. 先に `borders` と `thresholds` を除く13本のノートブックを取り込み、次にパイプラインを取り込む。2回目の `deploy` は、先に作ったノートブックの ID をパイプラインの定義に埋める。

   ```sh
   uv run --with ms-fabric-cli python fabric/tools/fx.py deploy \
     minami_lib ingest_gsi ingest_overture join_roads aggregate \
     confirm bases foreign north countries roofs lookup probe_overture
   uv run --with ms-fabric-cli python fabric/tools/fx.py deploy minami
   ```

### 香川で試す

以下の例の `2026-12-16.0` は、本集計で使った Overture の版。公開期間は最長60日。この版の公開が終わっていたら、`release` を公開中の版に替える。香川、全世界、追加検証、国境の比較(`borders`)のすべてに同じ版を渡す。[Overture のリリース一覧](https://docs.overturemaps.org/release-calendar/)

```sh
FX_WAIT=900 uv run --with ms-fabric-cli python fabric/tools/fx.py run minami \
  region=kagawa bbox=133.45,34.00,134.45,34.60 maps=gsi,overture release=2026-12-16.0 min_ns=0 extra=no
```

`Completed` と表示されたら、高松市役所付近を検索する。

```sh
FX_WAIT=900 uv run --with ms-fabric-cli python fabric/tools/fx.py run lookup lat=34.3428 lon=134.0466
```

試用容量で集計の直後に `lookup` を実行すると、集計用の Spark セッションがまだ容量を使っていて、HTTP 430 で失敗することがある。その場合は、Fabric の **Monitor** で集計用の Spark セッションが終わったことを確認してから、同じ `run lookup` コマンドをもう一度実行する。

検索結果は Fabric で `lookup` の実行履歴を開き、この実行の標準出力で確認する。結果の先頭に `kagawa` と地図の名前が表示される。同じ区画を別の `region` でも集計していれば、その結果も表示される。

同じ版の地図を使っていれば、高松市役所付近の南北比は次の値になる。

| 地図 | 南北比(95%区間) | 南か北に開いた棟数 |
|---|---|---|
| 国土地理院 | 1.50倍(1.40〜1.60) | 5,720棟 |
| OpenStreetMap | 1.00倍(0.86〜1.17) | 1,211棟 |

範囲全体の答え合わせには、[国土地理院](results/gsi/kagawa_group.csv)と [OpenStreetMap](results/overture/kagawa_group.csv) の `kagawa_group.csv` を使う。Fabric が書き出した表を次の命令で取り、`cells_used` と `name` が同じ行の `n` と `ratio` を比べる。国土地理院の地図は同じ場所のまま更新され、Overture の古い版は公開が終わるので、版が違えば値も変わる。

```sh
uv run --with ms-fabric-cli python fabric/tools/fx.py get Files/export/kagawa_gsi_group.csv kagawa_gsi_group.csv
uv run --with ms-fabric-cli python fabric/tools/fx.py get Files/export/kagawa_overture_group.csv kagawa_overture_group.csv
```

### 全国・全世界・追加検証を実行する

全国では `min_ns=0` で、棟数が少ない区画でも道を探す。`bbox=''` にすると、範囲を絞らずに処理する。

```sh
FX_WAIT=3600 uv run --with ms-fabric-cli python fabric/tools/fx.py run minami \
  region=japan bbox='' maps=gsi min_ns=0 extra=no
```

全世界では `min_ns=400` で、南か北に開いた建物が400棟未満の区画では道を探す処理を省く。

```sh
FX_WAIT=7200 uv run --with ms-fabric-cli python fabric/tools/fx.py run minami \
  region=world bbox='' maps=overture release=2026-12-16.0 min_ns=400 extra=no
```

全国と全世界の両方が `Completed` になったら、`maps=''` と `extra=yes` を指定する。保存済みの建物表を使って追加検証だけを動かす。

```sh
FX_WAIT=3600 uv run --with ms-fabric-cli python fabric/tools/fx.py run minami \
  maps='' release=2026-12-16.0 extra=yes
```

### Power BI の画面を作る

全国と全世界の両方が `Completed` になったら、表定義と画面をこの順に取り込む。どちらも試用版の中に作られ、追加の費用はかからない。

```sh
uv run --with ms-fabric-cli python fabric/tools/fx.py deploy minami_cells minami_map
uv run --with ms-fabric-cli --with pandas python fabric/tools/check_map.py
```

- 画面の文や並びを変えるときは、`minami_map.Report/` ではなく [make_report.py](tools/make_report.py) を直し、`python3 fabric/tools/make_report.py` で作り直してから取り込む。
- `check_map.py` は、画面と同じ絞り込みで表定義に問い合わせ、公開した集計表と合うかを確かめる。地図の版が違えば、値も変わる。
- 画面は Fabric のワークスペースで `minami_map` を開く。何が見えるかと、ほかの人が見るための条件は「[Power BI の画面](#power-bi-の画面)」に書いた。

### 国境の両側を比べる

全世界の集計が `Completed` になった後に動かす。`borders` は全世界の表を読み、実行の記録(`run_log`)に1行を足す。ほかの表は書き換えない。試用版の F4 では約2分かかった。パイプラインの直後は、`lookup` と同じように HTTP 430 で失敗することがある。その場合も、集計用の Spark セッションが終わってから動かし直す。

```sh
uv run --with ms-fabric-cli python fabric/tools/fx.py deploy borders
FX_WAIT=1500 uv run --with ms-fabric-cli python fabric/tools/fx.py run borders release=2026-12-16.0
```

結果は `Files/export/` の `world_overture_borders.csv`(組ごと)、`world_overture_borders_summary.csv`(まとめ)、`world_overture_borders_counts.csv`(棟数)、`world_overture_borders_run.csv`(使った線と建物の数)に出る。

### 面積と条件を変えて数え直す

全国と全世界の集計が `Completed` になった後に動かす。保存済みの建物表と区画の表を読み、実行の記録(`run_log`)に1行を足す。ほかの表は書き換えない。試用版の F4 では、どちらの地図も約1分半かかった。1回目の直後は Spark の枠が空いておらず、2回目が HTTP 430 で断られることがある。1分ほど待って、もう一度動かす。

```sh
uv run --with ms-fabric-cli python fabric/tools/fx.py deploy thresholds
FX_WAIT=600 uv run --with ms-fabric-cli python fabric/tools/fx.py run thresholds region=japan source=gsi
FX_WAIT=600 uv run --with ms-fabric-cli python fabric/tools/fx.py run thresholds region=world source=overture
```

結果は `Files/export/` の `japan_gsi_thresholds.csv` と `world_overture_thresholds.csv` に出る。中身は、条件と区画ごとの棟数。世界の集計(`region=world`)から動かしても、数えるのは日本の区画だけ。公開する表を作る `summarize.py` は、この2つも必ず読む。取り方は「[記事の材料](#記事の材料)」に書いた。

### ほかの仕事に使う例

太陽光パネルを置く候補として、広い屋根の多い場所を探す例。`big_from` に面積(㎡)を渡すと、その面積以上の建物を、四角い建物も含めて `stg_building` に1棟1行で残し、`roofs` が区画ごとに数える。

```sh
FX_WAIT=1200 uv run --with ms-fabric-cli python fabric/tools/fx.py run minami \
  region=kagawa_roofs bbox=133.45,34.00,134.45,34.60 maps=gsi,overture release=2026-12-16.0 min_ns=0 extra=no big_from=1000
```

- 結果は `roof_stats` 表と、`Files/export/` の `kagawa_roofs_gsi_roofs.csv`、`kagawa_roofs_overture_roofs.csv` に出る。答え合わせには、[国土地理院](results/gsi/kagawa_roofs.csv)と [OpenStreetMap](results/overture/kagawa_roofs.csv) の表を使う。
- 面積の下限は、取り込みが `stg_building` の `big_from` の列に残し、`roofs` はその値で数える。下限を変えるときは、取り込みから動かし直す。
- 向きを測れる建物が1棟も無い狭い範囲では、屋根があっても `aggregate` が失敗して `roofs` まで進まない。範囲を広げる。
- `region` は、家の向きの集計とは別の名前にする。同じ名前にすると、前の結果を入れ替える。
- 国土地理院の地図では、約500m四方のタイルの境目で切れた建物を数えない。広い建物ほど落ちやすいので、候補の一覧として使う前に、切れた輪郭をつなぐ処理が要る。落ちる割合の見積もりは [fabric.md](../idea/plan/check/fabric.md) に書いた。
- 別の数え方をしたいときは、[roofs](roofs.Notebook/notebook-content.py) の集計を書き換える。1棟ごとの `lon`、`lat`、`area` が `stg_building` にある。最寄りの道は、欠けのある建物にしか付かない。

### 範囲を広げるときの限界

建物を読む、測る、数えるところは Spark が分担する。ノートブックの中で `toPandas()` を使う所だけは、表を1台(ドライバ)に集める。

| ノートブック | 1台に集める表 | 行の数を決めるもの |
|---|---|---|
| `aggregate` | 約500m四方ごとの棟数と、区画ごとの棟数 | 道を付けた区画の数×最大100行と、建物がある区画の数 |
| `confirm`、`thresholds`、`north`、`countries`、`roofs` | 区画、国、緯度の帯ごとの結果 | 区画の数(`thresholds` は条件の数、`north` は軒数の種類を掛けた数)、国の数 |
| `foreign` | 500m升目ごとの棟数と国勢調査 | 日本の升目の数 |
| `bases`、`borders` | 施設ごと、国境の近くのまとまりごとの棟数 | 施設と国境の数 |

どれも、建物の数ではなく場所の数で決まる。建物を1棟ずつ1台に集めるのは、小さい範囲で試すための `probe_overture` だけ。全世界でも試用版の F4 に収まった。区画を細かくすると、一番先に詰まるのは `aggregate` と見ている。そのときの直し方は次のとおりで、Fabric ではまだ試していない。

- `cell_stats(w.toPandas())` を、`w.groupBy("cell_y", "cell_x").applyInPandas(cell_stats, 列の型)` に替える。区画どうしは別々に計算できる。分けても同じ値になることは、[テスト](tests/test_places.py)で確かめた。`countries` は、国別のまとめを同じ方法で分担している。
- その後の `group_stats` には、1区画1行になった表だけを集める。

### 実行の続きを待つ

`fx.py run` と `fx.py wait` は、手元で待つ秒数を `FX_WAIT` から読み取る。指定しなければ50秒で待つのをやめる。`NotStarted` や `InProgress` で終了したときも、Fabric 側の実行はそのまま続く。

最初の `job` 行に出た実行 ID を `job_id` に入れて、同じ実行を待つ。`lookup` を待つときは、`wait` の後の名前も `lookup` に替える。

```sh
job_id='ここに実行 ID を入れる'
FX_WAIT=1800 uv run --with ms-fabric-cli python fabric/tools/fx.py wait minami "$job_id"
```

## Power BI の画面

![世界地図のページ。右に、選んだ場所の南北比、95%区間、数えた家の数が並ぶ](../images/minami/7_power_bi.png)

![日本地図のページ](../images/power-bi/japan.png)

世界の画像: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), Overture Maps Foundation(`2026-12-16.0`、[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/))を加工して作成。日本の画像: 出典:国土地理院ウェブサイト(https://github.com/gsi-cyberjapan/optimal_bvmap)。国土地理院 最適化ベクトルタイルを加工して作成。国の境目はどちらも Made with Natural Earth。

| ページ | 地図 | 点の色にした値 |
|---|---|---|
| 世界 | OpenStreetMap(`region = world`、`source = overture`) | 最寄りの道が東か西にある家だけの南北比。記事の世界地図と同じ |
| 日本 | 国土地理院(`region = japan`、`source = gsi`) | 全部の家の南北比。記事の日本地図と同じ |

- 点を1つ押すと、右側の値がその区画のものに替わる。世界のページでは、国や地域でも絞れる。何も選ばないと、載っている区画の合計が出る。
- 載せたのは、南か北に開いた家が400棟以上ある区画だけ(世界29,595、日本4,451)。
- 比は、選んだ場所の棟数を合計してから割る。95%区間は区画ごとに計算してあるので、1区画を選んだときだけ出る。
- 地図は、横を経度、縦を緯度にした散布図で描いている。散布図に描ける点は[1万個まで](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-data-points)なので、世界全体では29,595区画のうち1万点だけが描かれる。Overture `2026-12-16.0` の集計では、区画が一番多いアメリカ(7,215)で絞っても全部の点が出た。フランス(3,493)と日本(1,590)でも確かめた。省かれるのは点だけで、右側の値は全区画から計算する。
- 点の色は、丸める前の値で決める。1.00倍と表示される区画でも、わずかに1倍を超えれば赤、下回れば青になる。
- 右下の「地図の版」は、集計表に残した版の番号。別の版で集計し直すと、ここも替わる。
- Azure Maps の地図は使っていない。このワークスペース(Japan West)では「データを地域の外で処理できる」というテナントの設定を管理者が有効にしないと表示されず、設定は変えなかったため。

### 見るための条件
2026年12月31日に公式の文書で確かめた。ほかの人のアカウントで開く確認は、まだしていない。

| 見る人 | 要るもの |
|---|---|
| ワークスペースの持ち主 | Power BI の Pro、Premium Per User(PPU)、個人用の試用のどれか。Fabric の試用を始めると、PPU が無い人には[個人用の試用も付く](https://learn.microsoft.com/en-us/fabric/fundamentals/fabric-trial) |
| 持ち主が招いた人 | 上と同じライセンス。容量が [F64 より小さいと、見るだけの人にも要る](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)(この試用版は F4)。加えて、レポートと表定義を読む権限と、レイクハウスの表を読む権限。ワークスペースの[閲覧者の役割だけでは、レイクハウスの表を読めない](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-security-integration)。`ReadAll` を付けると `building` などほかの表も読めるようになるので、画面だけを見せるなら、OneLake のセキュリティの役割で `cell_stats` だけを読めるようにする。組織の外の人には、管理者が外部への共有を許し、その人がゲストとしてサインインすることも要る |
| 記事の読者 | 持ち主の画面は開けない。上の手順で、自分のワークスペースに同じ画面を作る。作らない人は、記事の図と[集計表](results/README.md)を見る |

- 試用は60日で終わる。終わると、レイクハウスを読めなくなるので画面も使えない。
- サインインしなくても見られるようにする「[Web に公開](https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-publish-to-web)」は使っていない。公開すると誰でも開けるようになるので、使うときは書き手の確認を取る。画面に出していない列まで読めるようになる。持ち主の Pro か PPU、表定義を編集する権限、レポートを再共有する権限、管理者の許可が要る。公式の文書は、見る人の権限で表を読む(シングル サインオンの)表定義を対象外としている。`minami_cells` は今この形なので、使うには読み込みに使うアカウントを固定する必要がありそうだが、試していない。

## つまずいた所
- **ショートカットのフォルダを Spark で開くと、一覧が終わらない。** Overture の置き場は階層つき(ADLS Gen2)で、Blob 型のショートカットではフォルダの中に自分自身が見えた。ADLS Gen2 型のショートカットは、匿名の接続では作れなかった。そこで、ファイル名だけを公開の置き場の一覧から取り、中身はショートカットから読んでいる。
- **パイプラインの2本目のノートブックが、毎回 HTTP 430 で断られた。** 試用版の F4 で使える Spark は最大16 vCore で、標準の構成では1本で使い切る。前のノートブックの片付けが終わる前に次が始まるのが原因だった。上の設定と、各工程に付けた同じセッションタグ(`minami`)で、1つのセッションを使い回すと通った。
- **Power BI の表定義は、取り込んだだけでは使えない。** 問い合わせると「メジャーが無い」と断られた。`fx.py deploy` は、表定義を取り込んだ後に続けて読み込み(refresh)まで行う。
- **shapely も、ベクトルタイルを読むライブラリも、標準の環境には入っていない。** 追加せずに済むよう、必要な計算は numpy と scipy だけで書いた。

## テスト
下見の実装、shapely、シミュレーションと突き合わせる。
```sh
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with pytest pytest fabric/tests
```
手元で国土地理院のデータを試すには、[local_run.py](tools/local_run.py) に高松市役所付近の1区画を渡す。`local-gsi/` に建物ごとの Parquet と区画ごとの CSV ができる。Overture では、範囲の後に版を渡せる。渡さなければ、公開した集計表と同じ版を使う。

```sh
uv run --with numpy --with pandas --with pyarrow --with scipy --with pmtiles \
  python fabric/tools/local_run.py gsi local-gsi 134.00,34.30,134.05,34.35
```

## 記事の材料

Fabric の `aggregate` ノートブックは、建物が開いた方角と最寄りの道の方角ごとに棟数を数え、区画別・全体の集計をレイクハウスの `cell_stats` と `group_stats` に保存する。`north` ノートブックは、区画ごとに見る軒数を変えて正答率を計算し、`north` 表に保存する。`countries` ノートブックは、この2つの表を国別と緯度別にまとめる。どれも結果を `Files/export/` に CSV で書き出す。

`Files/export/` の CSV には、どの実行の結果かの印として、`region`、地図(`source`)、地図の版(`version`)、`min_ns`、`join_roads` が建物の表を作った時刻(`built`、世界標準時)の列が付く。基地の2つの表には、施設の輪郭に使った Overture の版(`release`)も付く。

`summarize.py` は、公開に要る CSV が1つでも欠けているか、この印がそろっていなければ、公開する表を1つも書き換えずに止まり、どの CSV が原因かを表示する。そろえる条件は次のとおり。

- 同じ `region` と地図の CSV は、`built` が同じ。取り込みから動かし直したら、`extra=yes` の追加検証、`borders`、`thresholds` も動かし直す。
- 同じ地図の CSV は、香川も全国・全世界も `version` が同じ。基地の `release` も、全世界の Overture の版と同じ。
- `min_ns` は上の手順のとおり、全世界が `400`、ほかが `0`。
- [ほかの仕事に使う例](#ほかの仕事に使う例)の結果(`kagawa_roofs`)も公開するので、香川を `big_from=1000` でも動かしておく。

この印を付ける前のノートブックで作った建物の表には、`min_ns` と `built` が入っていない。公開する表を作り直すときは、香川、全国、全世界のパイプラインと、`extra=yes`、`borders`、`thresholds` を動かし直す。

次の命令で、公開に要る CSV を全部取り、公開する表を作り直して、記事の数字と照合する。途中で失敗したら、そこで止まる。前に取った `export/` が残っていると始まらないので、先に名前を変えるか消す。

```sh
(
set -e
mkdir export
for f in {kagawa_gsi,kagawa_overture}_{cells,group} kagawa_roofs_{gsi,overture}_roofs \
  japan_gsi_{cells,group,north,latitude,confirm,capitals,bases,bases_each,foreign,thresholds} \
  world_overture_{cells,group,north,latitude,countries,north_countries,confirm,borders,borders_summary,borders_counts,borders_run,thresholds}; do
  uv run --with ms-fabric-cli python fabric/tools/fx.py get "Files/export/$f.csv" "export/$f.csv"
done
uv run --with numpy --with pandas --with pyarrow --with scipy python fabric/tools/summarize.py export
uv run --with numpy --with pandas --with pyarrow --with scipy python fabric/tools/wide.py
uv run --with numpy --with pandas --with pyarrow --with scipy --with duckdb python fabric/tools/outlines.py
uv run --with numpy --with pandas python fabric/tools/check_article.py
)
```

地図の版を替えると集計の値も変わるので、最後の `check_article.py` は、記事と結果の数字を直すまで失敗する。

手元のPCでは、書き出した CSV から次の表と図を作る。

| 命令 | 作るもの |
|---|---|
| `fx.py get Files/export/名前.csv 手元/名前.csv` | Fabric が書き出した CSV の写し |
| `summarize.py 手元のフォルダ` | 香川、全国、全世界の `*_cells.csv` から、開いた方角と道の方角ごとの棟数の表を作る。`*_north.csv` の区画別の正答率は、日本、海外の北半球、海外の南半球に分けてまとめる。海外の北半球のうち、北緯30〜45度だけの値も出す。国別・緯度別の表(`*_countries.csv`、`*_latitude.csv`、`*_north_countries.csv`)、広い屋根の表(`kagawa_roofs.csv`)、国境の両側の表、条件を変えた棟数の表は、Fabric が書き出したものをそのまま写す |
| `wide.py` | [results/](results/README.md) の区画別の棟数から、約100km四方のまとまりで出した国別・緯度別の95%区間と、日本の区画を家の多さで分けた表、面積と条件を変えて数え直した比の表を作る。`summarize.py` を動かし直したら、続けて動かす |
| `outlines.py` | 公開中の Overture の地図から、ハンガリーの3か所の家の輪郭を取り出す。`duckdb` を使う。Overture の版を替えたら、`summarize.py` に続けて動かす |
| `figures.py` | [results/](results/README.md) の集計表から [images/minami/](../images/minami) の図を作る。図に書く地図の版は、`world_group.csv` と `japan_group.csv` の `version` 列から取る。国土地理院の版は ETag なので、`figures.py` の `GSI_DATE` で最終更新日に直す。表に無い ETag なら、図を作らずに止まる |
| `check_article.py` | [記事の下書き](../article/draft.md)、[README.md](../README.md)、[結果](../idea/plan/result.md) の数字が、集計表と合っているかの確認。照合していない数字が残っていても失敗する。集計表に無い数字は、理由を付けて `KNOWN` に入れる。公開表の `inf` と、記事が参照する画像も確かめる |

国別・緯度別の表では、`countries` が道の側と反対側に開いた家の割合（`to_road`、`from_road`）と、南北と東西それぞれの道の力（`street_ns`、`street_ew`）も計算する。

国別の北当て（`world_north_countries.csv`）は、`north` 表から `n = 300` の行を選び、国（`country`）ごとに、正答率（`south` と `sunny`）の中央値を求めたもの。
