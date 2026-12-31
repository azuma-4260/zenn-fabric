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

# 2020年国勢調査の500m升目で、外国人が10%以上の地域と、同じ市区町村の5%未満の地域の南北比を比べる。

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

import csv
import io
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pyspark.sql import functions as F

here = f"region = '{region}' AND source = '{source}'"
b = spark.table("building").where(here).where(F.col("area") <= HOUSE)
version = b.select("version").first()[0]


@F.pandas_udf("long")
def mesh(lon: pd.Series, lat: pd.Series) -> pd.Series:
    return pd.Series(mesh_code(lon, lat))


cnt = lambda o, side: F.sum(((F.col("open_dir") == o) & (F.col("road_dir").isin("E", "W") if side else F.lit(True))).cast("int"))
m = b.withColumn("mesh", mesh("lon", "lat")).groupBy("mesh").agg(F.count("*").alias("houses"), cnt("S", False).alias("s"), cnt("N", False).alias("n"),
    cnt("S", True).alias("s_side"), cnt("N", True).alias("n_side")).fillna(0).toPandas()
folder = "/lakehouse/default/Files/estat"
os.makedirs(folder, exist_ok=True)


def land(name, url):
    p = f"{folder}/{name}"
    if not os.path.exists(p):
        for i in range(4):
            try:
                q = urllib.request.Request(url, headers={"User-Agent": "mesh-census-reader/1.0"})
                d = urllib.request.urlopen(q, timeout=60).read()
                break
            except OSError as e:
                if getattr(e, "code", 0) == 404:
                    d = b""
                    break
                time.sleep(2 ** i)
        else:
            raise RuntimeError(url)
        open(p, "wb").write(d)
    return open(p, "rb").read()


def census(k):
    """1次メッシュ1つ分の (升目, 人口, 外国人)"""
    d = land(f"T001101_{k}.zip", f"https://www.e-stat.go.jp/gis/statmap-search/data?statsId=T001101&code={k}&downloadType=2")
    if d[:2] != b"PK":
        return []
    z = zipfile.ZipFile(io.BytesIO(d))
    t = list(csv.reader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.startswith("tbl"))), encoding="cp932", errors="replace")))
    a, f = t[0].index("T001101001"), t[0].index("T001101031")
    assert "総数" in t[1][a] and "外国人" in t[1][f]
    num = lambda s: int(s) if s.strip().isdigit() else 0
    return [(int(r[0]), num(r[a]), num(r[f])) for r in t[2:] if len(r) > f]


def towns(p):
    d = land(f"mesh_{p:02d}.csv", f"https://www.stat.go.jp/data/mesh/csv/{p:02d}.csv").decode("cp932", "replace")
    return [(int(r[2]), r[0], r[1]) for r in list(csv.reader(io.StringIO(d)))[1:] if len(r) > 2 and r[2].strip().isdigit()]


first = sorted({int(v) for v in m.mesh // 100000})
with ThreadPoolExecutor(3) as pool:
    P = pd.DataFrame([r for x in pool.map(census, first) for r in x], columns=["mesh", "people", "foreign"])
    T = pd.DataFrame([r for x in pool.map(towns, range(1, 48)) for r in x], columns=["km", "town", "town_name"])
print("1次メッシュ", len(first), "升目", len(P), "市区町村の行", len(T))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

d = P[P.people >= 500].merge(m, on="mesh")
d["rate"] = d.foreign / d.people
of = T.groupby("km").town.agg(set).to_dict()
name = T.drop_duplicates("town").set_index("town").town_name.to_dict()
d["towns"] = [of.get(k, set()) for k in d.mesh // 10]
low = d[d.rate < 0.05].reset_index(drop=True)
by = defaultdict(list)
for i, t in enumerate(low.towns):
    for k in t:
        by[k].append(i)
rows, pairs = [], []
L = low[["s", "n", "s_side", "n_side"]].to_numpy(float)
for th in (0.10, 0.05, 0.15):
    H = d[d.rate >= th]
    mate = []
    for h in H.itertuples():
        c = sorted({i for k in h.towns for i in by[k]}, key=lambda i: (abs(low.houses[i] - h.houses), low.mesh[i]))[:3]
        mate.append(c)
    ok = np.array([len(c) > 0 for c in mate])
    G, mate = H[ok], [c for c in mate if c]
    for roads, (s, n, j) in {"all": ("s", "n", 0), "side": ("s_side", "n_side", 2)}.items():
        a, e = G[s].to_numpy(float), G[n].to_numpy(float)
        q = np.array([L[c][:, j:j + 2].sum(0) for c in mate])
        w = np.where(q.sum(1) > 0, a + e, 0)
        p = np.divide(q[:, 0], q.sum(1), out=np.zeros(len(q)), where=q.sum(1) > 0)
        draw = np.random.default_rng(1).multinomial(len(a), np.full(len(a), 1 / len(a)), size=2000)
        x = draw @ (w * p) / (draw @ w)
        hi, lo = (draw @ a) / (draw @ e), x / (1 - x)
        x0 = (w * p).sum() / w.sum()
        ci = lambda v: [float(k) for k in np.nanquantile(v, [0.025, 0.975])]
        rows.append({"foreign_from": th, "roads": roads, "meshes": len(G), "no_mate": int((~ok).sum()), "towns": len({k for t in G.towns for k in t}), "houses": int(a.sum() + e.sum()),
                     "ratio": a.sum() / e.sum(), "lo": ci(hi)[0], "hi": ci(hi)[1], "mate_ratio": x0 / (1 - x0), "mate_lo": ci(lo)[0], "mate_hi": ci(lo)[1],
                     "ratio_of_ratio": (a.sum() / e.sum()) / (x0 / (1 - x0)), "rr_lo": ci(hi / lo)[0], "rr_hi": ci(hi / lo)[1]})
    if th == 0.10:
        top = pd.Series([name[sorted(t)[0]] for t in G.towns]).value_counts().head(20)
R = pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
R.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_foreign.csv", index=False)
print(R.to_string())
print(top.to_dict())
log_run("foreign", version, meshes=len(d), top={k: int(v) for k, v in top.items()})

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
