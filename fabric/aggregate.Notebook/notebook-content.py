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

# 「1棟1行」の表から、区画ごとの棟数、南北比、東西比、95%区間、道が北の家と南の家で平均した南北比と道の力を出す。表に保存し、同じ内容の CSV も Files/export に置く。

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
stop_if_empty(source)
b = spark.table("building").where(here).where(F.col("area") <= HOUSE)
if b.isEmpty():
    raise ValueError("最寄りの道を探した建物が1棟も無いので集計できない。min_ns を 0 にするか、範囲を広げる")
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
stg = spark.table("stg_building").where(here)
n = stg.where("heading is null").groupBy("cell_y", "cell_x") \
    .agg(*[F.sum(k).alias(k) for k in ("n_all", "n_house", "n_lost")]).toPandas()
idx = F.pmod(F.floor((F.col("heading") + 45.0) / 90.0).cast("int"), F.lit(4))
stg_dir = stg.where("heading is not null").where(F.col("area") <= HOUSE).groupBy("cell_y", "cell_x") \
    .agg(*[F.sum((idx == i).cast("long")).alias(f"stg_{d}") for i, d in enumerate("ENWS")]).toPandas()
c = n.merge(c, on=["cell_y", "cell_x"], how="left").merge(stg_dir, on=["cell_y", "cell_x"], how="left")
joined = c["ns_all_n"].notna()
for k in COUNTS + [f"{r}_n" for r in RATIOS] + ["stg_E", "stg_N", "stg_W", "stg_S"]:
    c[k] = c[k].fillna(0).astype("int64")
stg_notched = c.stg_E + c.stg_N + c.stg_W + c.stg_S
skipped = (~joined) & (stg_notched > 0)
if skipped.any():
    s, nn, ee, ww = c.loc[skipped, "stg_S"], c.loc[skipped, "stg_N"], c.loc[skipped, "stg_E"], c.loc[skipped, "stg_W"]
    c.loc[skipped, "ns_all_n"] = s + nn
    c.loc[skipped, "ew_all_n"] = ee + ww
    with np.errstate(divide="ignore", invalid="ignore"):
        c.loc[skipped, "ns_all"] = np.where((s > 0) & (nn > 0), s / nn, np.nan)
        c.loc[skipped, "ew_all"] = np.where((ee > 0) & (ww > 0), ee / ww, np.nan)
c["notched"] = stg_notched / c.n_house.where(c.n_house > 0)
c["enough"] = c.ns_all_n >= MIN_NS
assert not (c.enough & skipped).any(), "min_ns が MIN_NS より大きく、400棟以上の区画に道が付いていない"
c = c.sort_values(["cell_y", "cell_x"]).reset_index(drop=True)
g_enough = group_stats(c[c.enough]).assign(cells_used="400棟以上")
if skipped.any():
    # min_ns で道の結び付けを省いた区画があるため、「全部」では道を使わない南北比・東西比だけを出す
    g_all = group_stats_counts(c, {"ns_all": (c.stg_S, c.stg_N), "ew_all": (c.stg_E, c.stg_W)}).assign(cells_used="全部")
else:
    g_all = group_stats(c).assign(cells_used="全部")
g = pd.concat([g_enough, g_all], ignore_index=True)
c_out = c.drop(columns=["stg_E", "stg_N", "stg_W", "stg_S"])
save(spark.createDataFrame(c_out), "cell_stats", source, version)
save(spark.createDataFrame(g), "group_stats", source, version)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
c_out.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_cells.csv", index=False)
g.assign(version=version).to_csv(f"/lakehouse/default/Files/export/{region}_{source}_group.csv", index=False)
print(c_out[COUNTS].sum().to_dict(), c_out[["n_all", "n_house", "n_lost"]].sum().to_dict())
print(g.to_string())
log_run("aggregate", version, source=source, cells=len(c_out), enough=int(c_out.enough.sum()),
        dropped_cells=int((~c_out.enough).sum()), dropped_ns=int(c_out.loc[~c_out.enough, "ns_all_n"].sum()), roads_skipped=int(skipped.sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
