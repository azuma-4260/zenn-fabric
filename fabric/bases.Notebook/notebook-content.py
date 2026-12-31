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

# 米軍基地と自衛隊の施設の、中と外(1.5km以内)で南北比を比べる。輪郭は Overture の土地利用(元は OpenStreetMap)、建物は国土地理院。

# PARAMETERS CELL ********************

region = "japan"
bbox = ""
source = "gsi"
release = "2026-12-16.0"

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
M = spark.read.parquet(*overture_files(release, "base", "land_use")).where("subtype = 'military'").where("sources[0].dataset = 'OpenStreetMap'") \
    .where("bbox.xmin > 122 AND bbox.xmax < 154 AND bbox.ymin > 20 AND bbox.ymax < 46") \
    .select("id", F.col("names.primary").alias("name"), "class", "geometry").toPandas().sort_values("id").reset_index(drop=True)
M["kind"] = base_kind(M.name)
M["rings"] = [wkb_rings(bytes(g)) for g in M.geometry]
M = M[M.rings.map(len) > 0].reset_index(drop=True)
near, inside = {}, {}
for i, m in enumerate(M.itertuples()):
    v = np.concatenate(m.rings)
    pad = 0.02 if m.kind != "other" else 0
    x0, y0 = cell_of(v.min(0) - pad)
    x1, y1 = cell_of(v.max(0) + pad)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            near.setdefault((y, x), []).append(i)
near = {k: v for k, v in near.items() if any(M.kind[i] != "other" for i in v)}
shape = {i: (M.kind[i], M.rings[i]) for v in near.values() for i in v}
cells = spark.createDataFrame([(int(y), int(x)) for y, x in near], "cell_y int, cell_x int")
print(len(M), M.kind.value_counts().to_dict(), "区画", len(near))
share = spark.sparkContext.broadcast((near, shape))


def work(d):
    near, shape = share.value
    k = int(d.cell_y.iloc[0]), int(d.cell_x.iloc[0])
    b, w = place(d.lon, d.lat, [(i, *shape[i]) for i in near[k]])
    d = d.assign(base=b, place=w)[lambda t: t.place.notna()]
    d["block"] = np.floor(d.lat * CELL * BLOCKS).astype(int) * 100000 + np.floor(d.lon * CELL * BLOCKS).astype(int)
    d["house"] = d.area <= HOUSE
    d["road_dir"] = d.road_dir.fillna("X")
    return d.groupby(["base", "place", "block", "house", "open_dir", "road_dir"]).size().rename("n").reset_index()


b = spark.table("building").where(here)
version = b.select("version").first()[0]
r = b.join(F.broadcast(cells), ["cell_y", "cell_x"]).select("cell_y", "cell_x", "lon", "lat", "area", "open_dir", "road_dir") \
    .groupBy("cell_y", "cell_x").applyInPandas(work, "base int, place string, block long, house boolean, open_dir string, road_dir string, n long").toPandas()
r["kind"], r["name"] = r.base.map(M.kind), r.base.map(M.name)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

def pick(d, roads):
    d = d[d.road_dir.isin(list(roads)) & d.open_dir.isin(["S", "N"])]
    return d.pivot_table(index="block", columns="open_dir", values="n", aggfunc="sum", fill_value=0).reindex(columns=["S", "N"], fill_value=0)


rows, each = [], []
for kind in ("us", "sdf"):
    for size, houses in (("40-300", [True]), ("40-1000", [True, False])):
        for roads, rd in (("all", "ENWSX"), ("side", "EW"), ("none", "X")):
            for pl in ("in", "out"):
                d = r[(r.kind == kind) & (r.place == pl) & r.house.isin(houses)]
                t = pick(d, rd)
                q, lo, hi = boot_ratio(t.S, t.N)
                drop = [boot_ratio(*pick(d[d.name != nm], rd)[["S", "N"]].to_numpy().T, times=1)[0] for nm in d.name.unique()] if pl == "in" else [np.nan]
                rows.append({"kind": kind, "size": size, "roads": roads, "place": pl, "south": int(t.S.sum()), "north": int(t.N.sum()), "ratio": q, "lo": lo, "hi": hi,
                             "facilities": d.name.nunique(), "drop_one_min": np.nanmin(drop + [np.inf]), "drop_one_max": np.nanmax(drop + [-np.inf]),
                             "no_road": float(d[d.road_dir == "X"].n.sum() / max(1, d.n.sum())), "houses": int(d.n.sum())})
t = r[r.open_dir.isin(["S", "N"])].assign(side=lambda d: d.road_dir.isin(["E", "W"]))
for k, d in t.groupby(["kind", "name", "place", "house"]):
    c = lambda q: int(q.n.sum())
    each.append(dict(zip(["kind", "name", "place", "house"], k)) | {"south": c(d[d.open_dir == "S"]), "north": c(d[d.open_dir == "N"]), "south_side": c(d[d.side & (d.open_dir == "S")]), "north_side": c(d[d.side & (d.open_dir == "N")])})
R, E = pd.DataFrame(rows), pd.DataFrame(each)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
R.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_bases.csv", index=False)
E.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_bases_each.csv", index=False)
print(R.to_string())
print("共用", int(r[r.place == "shared"].n.sum()))
log_run("bases", f"{version} / {release}", facilities={k: int(v) for k, v in M.kind.value_counts().items()}, shared=int(r[r.place == "shared"].n.sum()))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
