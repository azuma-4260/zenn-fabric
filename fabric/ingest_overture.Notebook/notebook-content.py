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

# Overture Maps の建物を、OneLake のショートカット越しに読んで測る。元が OpenStreetMap の建物だけを使う。

# PARAMETERS CELL ********************

region = "kagawa"
bbox = "133.45,34.00,134.45,34.60"  # 西,南,東,北。空なら全世界
release = "2026-12-16.0"
big_from = ""  # この面積(m2)以上の建物は、欠けが無くても1棟1行で残す。空なら、欠けのある建物だけを残す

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

cells, keep = box_cells(bbox), float(big_from or "inf")
b = spark.read.parquet(*overture_files(release, "buildings", "building")).where("sources[0].dataset = 'OpenStreetMap'")
if bbox:
    w, s, e, n = (float(v) for v in bbox.split(","))
    b = b.where(f"bbox.xmax >= {w} AND bbox.xmin <= {e} AND bbox.ymax >= {s} AND bbox.ymin <= {n}")


def work(it):
    for d in it:
        yield measure_overture(d, cells, keep)


save(b.select("geometry").mapInPandas(work, MEASURED), "stg_building", "overture", release, big_from=big_from)
log_run("ingest_overture", release)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
