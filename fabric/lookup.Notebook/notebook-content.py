# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "{{minami.Lakehouse}}",
# META       "default_lakehouse_name": "minami",
# META       "default_lakehouse_workspace_id": "{{workspace}}"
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

def side(v, plus, minus):
    """区画の番号を、北緯と南緯、東経と西経を分けた範囲にする"""
    return f"{plus}{v / CELL:.2f}〜{(v + 1) / CELL:.2f}" if v >= 0 else f"{minus}{-(v + 1) / CELL:.2f}〜{-v / CELL:.2f}"


def ratio(v, lo, hi):
    if np.isnan(v):
        return "分からない"
    return f"{v:.2f}倍(" + ("95%区間は計算できない" if np.isnan(lo) or np.isnan(hi) else f"{lo:.2f}〜{hi:.2f}") + ")"


y, x = int(cell_of(float(lat))), int(cell_of(float(lon)))
r = spark.table("cell_stats").where(f"cell_y = {y} AND cell_x = {x}").toPandas()
if len(r) == 0:
    print("この区画には、測れた建物がありません")
for c in r.itertuples():
    print(c.region, {"gsi": "国土地理院", "overture": "OpenStreetMap"}[c.source], c.version, side(y, "北緯", "南緯"), side(x, "東経", "西経"))
    if c.ns_all_n < MIN_NS:
        print(f"  南か北に開いた建物が{c.ns_all_n}棟しか無いので、分からない")
        continue
    f = lambda k: ratio(*(getattr(c, k + end) for end in ("", "_lo", "_hi")))
    print(f"  南北比 {f('ns_all')}  道が東か西の家だけ {f('ns_side')}  {c.ns_all_n}棟")
    print(f"  道が北の家と南の家で平均した南北比 {f('sun')}  道の力 {f('street')}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
