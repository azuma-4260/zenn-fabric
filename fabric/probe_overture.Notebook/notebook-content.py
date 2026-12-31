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

# PARAMETERS CELL ********************

release = "2026-12-16.0"
bbox = "139.035,36.363,139.088,36.415"  # 西,南,東,北。前橋市役所のまわり約5km四方(下見と同じ中心)
out = "Files/probe/overture.json"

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

import json, os, sys, time, importlib.metadata as md
from pyspark.sql import functions as F

t0 = time.time()
w, s, e, n = map(float, bbox.split(","))
inside = (F.col("bbox.xmax") >= w) & (F.col("bbox.xmin") <= e) & (F.col("bbox.ymax") >= s) & (F.col("bbox.ymin") <= n)
B = spark.read.parquet(*overture_files(release, "buildings", "building"))
R = spark.read.parquet(*overture_files(release, "transportation", "segment"))
t_open = time.time() - t0

t0 = time.time()
b = B.where(inside).select("id", "geometry", F.col("sources")[0]["dataset"].alias("dataset")).toPandas()
t_building = time.time() - t0
t0 = time.time()
r = R.where(inside).select("id", "geometry", "subtype", "class", F.col("sources")[0]["dataset"].alias("dataset")).toPandas()
t_road = time.time() - t0

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

m = measure(*wkb_coords(b.geometry[b.dataset == "OpenStreetMap"].tolist(), 3))
q = m[m.heading.notna() & (m.area <= 300)].copy()
L = r.geometry[(r.dataset == "OpenStreetMap") & (r.subtype == "road") & r["class"].isin(OVERTURE_ROADS)].tolist()
q["road"], q["dist"] = road_angle(q.lon, q.lat, *wkb_coords(L, 2))
q["open_dir"], q["road_dir"] = direction(q.heading), direction(q.road)

conf = spark.sparkContext.getConf()
def ver(p):
    try: return md.version(p)
    except Exception: return None
res = {
    "release": release, "bbox": bbox, "runtime": spark.version, "python": sys.version.split()[0],
    "libs": {p: ver(p) for p in ["numpy", "pandas", "pyarrow", "scipy", "matplotlib"]},
    "driver_cpu": os.cpu_count(), "default_parallelism": spark.sparkContext.defaultParallelism,
    "conf": {k: conf.get(k, None) for k in ["spark.executor.cores", "spark.executor.memory", "spark.driver.cores", "spark.driver.memory", "spark.dynamicAllocation.maxExecutors"]},
    "seconds": {"open": round(t_open, 1), "building": round(t_building, 1), "road": round(t_road, 1)},
    "read_bytes": read_bytes(),
    "building_columns": B.columns, "road_columns": R.columns,
    "building_rows": len(b), "building_dataset": b.dataset.value_counts().to_dict(),
    "road_rows": len(r), "road_class": r["class"].value_counts().to_dict(), "road_dataset": r.dataset.value_counts().to_dict(),
    "notched": len(q), "no_road": int(q.road_dir.isna().sum()),
    "table": q.groupby(["open_dir", q.road_dir.fillna("none")]).size().rename("n").reset_index().to_dict("records"),
}
notebookutils.fs.put(out, json.dumps(res, ensure_ascii=False, indent=1), True)
print(json.dumps(res, ensure_ascii=False)[:3000])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
