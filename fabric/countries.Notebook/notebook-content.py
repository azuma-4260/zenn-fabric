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

# 区画の表 cell_stats と、北当ての表 north を、国別と緯度別にまとめる。国や緯度の帯ごとに Spark が分担して、比と95%区間を出す。

# PARAMETERS CELL ********************

region = "world"
bbox = ""
source = "overture"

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

here = f"region = '{region}' AND source = '{source}'"
run = run_of(source, "cell_stats", "north")
c = spark.table("cell_stats").where(here).where("enough").withColumn("place", F.when(F.col("country") == "JPN", "日本").otherwise("ほか"))
PLACE_TYPES = ", ".join(f"{k} {'long' if k in ('cells', 'houses_ns') else 'double'}" for k in PLACE)


def by(*keys):
    """keys の値が同じ区画を1行にまとめる"""
    one = lambda key, d: place_stats(d).assign(**dict(zip(keys, key)))
    return c.groupBy(*keys).applyInPandas(one, ", ".join(f"{k} string" for k in keys) + ", " + PLACE_TYPES)


names = ["country", "country_ja"]
hits = spark.table("north").where(here).where("n = 300").join(c.select("cell_y", "cell_x", *names), ["cell_y", "cell_x"])
for table, name, rows, order in (
    ("country_stats", "countries", by(*names), [F.desc("cells"), "country"]),
    ("latitude_stats", "latitude", by("lat_band", "place"), ["lat_band", "place"]),
    ("north_country_stats", "north_countries", hits.groupBy(*names).agg(F.count("*").alias("cells"), F.median("south").alias("south_median"), F.median("sunny").alias("sunny_median")), [F.desc("cells"), "country"]),
):
    save(rows, table, **run)
    d = spark.table(table).where(here).orderBy(*order).toPandas().drop(columns=["region", *run])
    export(d, name, run)
    print(table, len(d), d.head(10).to_string(), sep="\n")
log_run("countries", run["version"], source=source, cells=c.count())

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
