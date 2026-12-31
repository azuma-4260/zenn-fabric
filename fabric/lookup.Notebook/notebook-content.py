# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "32256594-b56f-43f2-ab05-5c200f32cfc4",
# META       "default_lakehouse_name": "minami",
# META       "default_lakehouse_workspace_id": "61b96a79-5765-43b4-8894-ae27ff1bc0c9"
# META     }
# META   }
# META }

# MARKDOWN ********************

# 緯度と経度を入れると、その場所の約5km四方で、家がどちらに開いているかを答える。先に `aggregate` まで動かしておく。同じ区画に複数の実行結果があれば、`region` と地図の名前を付けて表示する。

# PARAMETERS CELL ********************

lat = "35.0116"   # 京都市役所のあたり
lon = "135.7681"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

%run minami_lib

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

y, x = int(cell_of(float(lat))), int(cell_of(float(lon)))
r = spark.table("cell_stats").where(f"cell_y = {y} AND cell_x = {x}").toPandas()
if len(r) == 0:
    print("この区画には、測れた建物がありません")
for c in r.itertuples():
    print(c.region, {"gsi": "国土地理院", "overture": "OpenStreetMap"}[c.source], c.version, f"北緯{y / CELL:.2f}〜{(y + 1) / CELL:.2f} 東経{x / CELL:.2f}〜{(x + 1) / CELL:.2f}")
    if c.ns_all_n < MIN_NS:
        print(f"  南か北に開いた建物が{c.ns_all_n}棟しか無いので、分からない")
        continue
    f = lambda k: "分からない" if np.isnan(getattr(c, k)) else f"{getattr(c, k):.2f}倍({getattr(c, k + '_lo'):.2f}〜{getattr(c, k + '_hi'):.2f})"
    print(f"  南北比 {f('ns_all')}  道が東か西の家だけ {f('ns_side')}  {c.ns_all_n}棟")
    print(f"  道の影響を除いた南北比 {f('sun')}  道の力 {f('street')}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
