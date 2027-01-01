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

# 「1棟1行」の途中の表から、四角い建物も含めた広い建物を区画ごとに数える。家の向きとは別の仕事(太陽光パネルを置く屋根の候補探し)に、同じ流れを使う例。

# PARAMETERS CELL ********************

region = "kagawa_roofs"
bbox = ""
maps = "gsi,overture"  # 数える地図。取り込みのときに big_from を渡しておく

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

from pyspark.sql import functions as F

for source in [m for m in ("gsi", "overture") if m in maps]:
    b = spark.table("stg_building").where(f"region = '{region}' AND source = '{source}'")
    if b.isEmpty():
        print(source, "この範囲には建物が無いので省く")  # 海外の国土地理院。前の結果は stop_if_empty が消してある
        continue
    run = run_of(source, "building")
    version_of(source, "building", "stg_building")
    # 面積の下限は、取り込みが表に残した値だけを使う。ここで別の値を選べると、取り込みで捨てた建物に気づかずに数えてしまう
    big_from = b.select("big_from").first()[0]
    if not big_from:
        raise ValueError(f"{region} の {source} は、四角い建物を残さずに取り込んである。big_from を渡して取り込みから動かし直す")
    rows = b.where(F.col("area") >= float(big_from)).groupBy("cell_y", "cell_x").agg(F.count("*").alias("buildings"), F.sum("area").alias("area"), F.max("area").alias("largest"), F.lit(float(big_from)).alias("big_from"))
    save(rows, "roof_stats", **run)
    d = spark.table("roof_stats").where(f"region = '{region}' AND source = '{source}'").orderBy(F.desc("area")).toPandas().drop(columns=["region", *run])
    export(d, "roofs", run)
    print(source, len(d), "区画", int(d.buildings.sum()), "棟", d.head(10).to_string(), sep="\n")
    log_run("roofs", run["version"], source=source, big_from=big_from, cells=len(d), buildings=int(d.buildings.sum()), area=round(d.area.sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
