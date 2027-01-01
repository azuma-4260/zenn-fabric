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
big_from = "1000"  # この面積(m2)以上の建物を数える。取り込みにも同じ値を渡しておく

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

b = spark.table("stg_building").where(f"region = '{region}'")
for source in sorted(r.source for r in b.select("source").distinct().collect()):
    run = run_of(source, "building")
    version_of(source, "building", "stg_building")
    rows = b.where(F.col("source") == source).where(F.col("area") >= float(big_from)).groupBy("cell_y", "cell_x").agg(F.count("*").alias("buildings"), F.sum("area").alias("area"), F.max("area").alias("largest"))
    save(rows, "roof_stats", **run)
    d = spark.table("roof_stats").where(f"region = '{region}' AND source = '{source}'").orderBy(F.desc("area")).toPandas().drop(columns=["region", *run])
    export(d.assign(big_from=float(big_from)), "roofs", run)
    print(source, len(d), "区画", int(d.buildings.sum()), "棟", d.head(10).to_string(), sep="\n")
    log_run("roofs", run["version"], source=source, big_from=float(big_from), cells=len(d), buildings=int(d.buildings.sum()), area=round(d.area.sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
