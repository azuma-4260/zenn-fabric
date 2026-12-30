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

# 「1棟1行」の表から、区画ごとの棟数、南北比、東西比、95%区間、太陽の力と道の力を出す。表に保存し、同じ内容の CSV も Files/export に置く。

# PARAMETERS CELL ********************

region = "kagawa"
bbox = "133.45,34.00,134.45,34.60"
source = "overture"  # overture か gsi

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
b = spark.table("building").where(here).where(F.col("area") <= HOUSE)
version = b.select("version").first()[0]
part = lambda v, c: F.greatest(F.lit(0), F.least(F.lit(BLOCKS - 1), F.floor((F.col(v) * CELL - F.col(c)) * BLOCKS)))
w = b.withColumn("block", (part("lat", "cell_y") * BLOCKS + part("lon", "cell_x")).cast("int")) \
    .withColumn("k", F.concat("open_dir", F.lit("_"), F.coalesce("road_dir", F.lit("X")))) \
    .groupBy("cell_y", "cell_x", "block").pivot("k", COUNTS).count().fillna(0)
c = cell_stats(w.toPandas())
c = c.merge(b.groupBy("cell_y", "cell_x").agg(F.avg("lon").alias("lon"), F.avg("lat").alias("lat")).toPandas(), on=["cell_y", "cell_x"])
p = "/lakehouse/default/Files/ref/ne_10m_admin_0_countries_jpn_v5.1.2.geojson"
if not os.path.exists(p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    urllib.request.urlretrieve(COUNTRIES, p)
c = pd.concat([c, country_of(c.lon, c.lat, json.load(open(p)))], axis=1)
c["lat_band"] = lat_band(c.lat)
n = spark.table("stg_building").where(here).where("heading is null").groupBy("cell_y", "cell_x") \
    .agg(*[F.sum(k).alias(k) for k in ("n_all", "n_house", "n_lost")]).toPandas()
c = n.merge(c, on=["cell_y", "cell_x"], how="left")
for k in COUNTS + [f"{r}_n" for r in RATIOS]:
    c[k] = c[k].fillna(0).astype("int64")
c["notched"] = c[COUNTS].sum(axis=1) / c.n_house.where(c.n_house > 0)
c["enough"] = c.ns_all_n >= MIN_NS
c = c.sort_values(["cell_y", "cell_x"]).reset_index(drop=True)
g = pd.concat([group_stats(c[c.enough]).assign(cells_used="400棟以上"), group_stats(c).assign(cells_used="全部")])
save(spark.createDataFrame(c), "cell_stats", source, version)
save(spark.createDataFrame(g), "group_stats", source, version)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
c.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_cells.csv", index=False)
g.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_group.csv", index=False)
print(c[COUNTS].sum().to_dict(), c[["n_all", "n_house", "n_lost"]].sum().to_dict())
print(g.to_string())
log_run("aggregate", version, source=source, cells=len(c), enough=int(c.enough.sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
