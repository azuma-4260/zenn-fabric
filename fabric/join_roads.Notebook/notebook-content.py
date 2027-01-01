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

# 欠けのある建物に最寄りの道の方角を付け、「1棟1行」の表 building を作る。地図の種類にかかわらず同じ列になる。

# PARAMETERS CELL ********************

region = "kagawa"
bbox = "133.45,34.00,134.45,34.60"
release = "2026-12-16.0"
source = "overture"  # overture か gsi
min_ns = "0"         # 南か北に開いた建物がこの数より少ない区画は、道を探さず落とす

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
b = spark.table("stg_building").where(here).where("heading is not null")
stop_if_empty(source)
version = version_of(source, "stg_building", *(["stg_road"] if source == "gsi" else []))
if source == "overture":
    assert version == release, f"建物は {version}、道は {release}"
ns = F.sum(F.pmod(F.floor((F.col("heading") + 45.0) / 90.0).cast("int"), F.lit(4)).isin(1, 3).cast("int") * (F.col("area") <= HOUSE).cast("int"))
keep = b.groupBy("cell_y", "cell_x").agg(ns.alias("ns")).where(f"ns >= {int(min_ns)}").select("cell_y", "cell_x").cache()
print("区画", keep.count())
b = b.join(F.broadcast(keep), ["cell_y", "cell_x"]).select([c.split()[0] for c in MEASURED.split(", ")][:7])

if source == "gsi":
    r = spark.table("stg_road").where(here).select("cell_y", "cell_x", "geometry")
else:
    r = spark.read.parquet(*overture_files(release, "transportation", "segment")).where("sources[0].dataset = 'OpenStreetMap'").where(F.col("subtype") == "road").where(F.col("class").isin(OVERTURE_ROADS))
    if bbox:
        w, s, e, n = (float(v) for v in bbox.split(","))
        r = r.where(f"bbox.xmax >= {w - .01} AND bbox.xmin <= {e + .01} AND bbox.ymax >= {s - .01} AND bbox.ymin <= {n + .01}")

    def spread(it):
        for d in it:
            yield road_cells(d)

    r = r.select("geometry").mapInPandas(spread, "cell_y int, cell_x int, geometry binary")
r = r.join(F.broadcast(keep), ["cell_y", "cell_x"])
k = ["cell_y", "cell_x"]
out = b.groupBy(k).cogroup(r.groupBy(k)).applyInPandas(join_road_or_none, BUILDING)
stamp = {"min_ns": int(min_ns), "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
save(out, "building", source, version, **stamp)
log_run("join_roads", version, source=source, **stamp, cells=keep.count(), buildings=spark.table("building").where(here).count())

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
