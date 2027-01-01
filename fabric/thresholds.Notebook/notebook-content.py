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

# 面積の帯と、数える条件のしきい値を変えて、日本の区画の棟数を数え直す。「1棟1行」の表だけを読み、取り込みと道の結び付けはやり直さない。数え方は idea/plan/method.md の1節。

# PARAMETERS CELL ********************

region = "japan"
bbox = ""
source = "gsi"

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

# 名前: (残す建物, 最寄りの道までの距離の上限 m)。上限より遠い道は「道なし」にする。
# 「今の条件」は、40〜80、80〜150、150〜300 の3つを足したもの
LIMITS = {
    "40-80": ("area < 80", ROAD_MAX),
    "80-150": ("area >= 80 and area < 150", ROAD_MAX),
    "150-300": ("area >= 150 and area <= 300", ROAD_MAX),
    "300-1000": ("area > 300", ROAD_MAX),
    "fill85": ("area <= 300 and fill <= 0.85", ROAD_MAX),
    "road12": ("area <= 300", 12.0),
    # heading は -180〜180度。4方位の境目(45度、135度など)から15度以内
    "diagonal": ("area <= 300 and (heading + 180) % 90 >= 30 and (heading + 180) % 90 <= 60", ROAD_MAX),
}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import functions as F

here = f"region = '{region}' AND source = '{source}'"
k = ["cell_y", "cell_x"]
cells = spark.table("cell_stats").where(here).where("enough AND country = 'JPN'").select(*k, *COUNTS, "version").toPandas().sort_values(k)
version, cells = cells.version.iloc[0], cells.set_index(k)[COUNTS]
b = spark.table("building").where(here).join(F.broadcast(spark.createDataFrame(cells.index.to_frame(index=False))), k)
assert [r.version for r in b.select("version").distinct().collect()] == [version], "建物の表と区画の表で、地図の版が違う"
parts = {}
for name, (keep, far) in LIMITS.items():
    road = F.when(F.col("road_m") <= far, F.col("road_dir"))
    w = b.where(keep).withColumn("k", F.concat("open_dir", F.lit("_"), F.coalesce(road, F.lit("X")))).groupBy(k).pivot("k", COUNTS).count().toPandas()
    parts[name] = w.set_index(k).reindex(cells.index)[COUNTS].fillna(0).astype("int64")
assert (parts["40-80"] + parts["80-150"] + parts["150-300"]).equals(cells), "3つの帯の合計が、区画の表の棟数と違う"
out = pd.concat(parts, names=["limit"]).reset_index()
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
out.assign(version=version).to_csv(f"/lakehouse/default/Files/export/{region}_{source}_thresholds.csv", index=False)
g = pd.concat([group_stats(v.reset_index()).assign(limit=n) for n, v in ({"今の条件": cells} | parts).items()])
print(g.pivot(index="limit", columns="name", values="ratio").loc[["今の条件", *LIMITS]].round(4).to_string())
log_run("thresholds", version, source=source, cells=len(cells), buildings=int(out[COUNTS].to_numpy().sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
