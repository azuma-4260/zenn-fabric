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
run = run_of(source, "building")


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

from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components


def compare_pairs(s, n, mate, low, town, times=2000, seed=1):
    """外国人の多い升目1つと、その相手の升目を足したものを1組にして比べる。s と n は、南と北に開いた棟数。
    mate は組ごとの相手の番号の並び、low は相手の候補の(南、北)の棟数。どちらかに南北の棟数が無い組は、両側から外す。
    相手の比は、外国人の多い升目の棟数で重みを付けて、場所の分布をそろえる。
    95%区間は2通り。lo と hi は組を、town_lo と town_hi は市区町村を単位に選び直す。同じ相手を使う市区町村は、まとめて1つと数える"""
    s, n, low, town = np.asarray(s, float), np.asarray(n, float), np.asarray(low, float).reshape(-1, 2), np.asarray(town)
    pair, j = np.repeat(np.arange(len(mate)), [len(c) for c in mate]), np.array([i for c in mate for i in c], int)
    south, north = (np.bincount(pair, low[j, k], len(mate)) for k in (0, 1))
    ok = (s + n > 0) & (south + north > 0)
    use = ok[pair] & (low[j].sum(1) > 0)  # 比に効いている相手だけを数える
    pair, j, used = pair[use], j[use], pd.Series(j[use]).value_counts()
    # 組を、市区町村と相手の升目の両方につなぐ。つながった組は、まとめて選び直す
    a = np.concatenate([pair, np.flatnonzero(ok)])
    b = len(mate) + np.concatenate([j, len(low) + pd.factorize(town[ok])[0]])
    size = len(mate) + len(low) + len(mate)
    unit = connected_components(coo_array((np.ones(len(a)), (a, b)), shape=(size, size)), directed=False)[1][:len(mate)][ok]
    s, n, p = s[ok], n[ok], south[ok] / (south + north)[ok]
    t = np.column_stack([s, n, (s + n) * p, (s + n) * (1 - p)])

    def ratios(v):
        with np.errstate(divide="ignore", invalid="ignore"):
            many, few = v[..., 0] / v[..., 1], v[..., 2] / v[..., 3]
            return {"ratio": many, "mate_ratio": few, "ratio_of_ratio": many / few}

    by_unit = pd.DataFrame(t).groupby(unit).sum().to_numpy()
    out = {"meshes": len(t), "dropped": int((~ok).sum()), "town_units": len(by_unit), "largest_unit": by_unit[:, :2].sum(1).max() / t[:, :2].sum() if len(t) else np.nan,
           "mates": len(used), "mates_reused": int((used > 1).sum()), "mate_most_used": max(used, default=0), "houses": int(t[:, :2].sum())} | ratios(t.sum(0))
    for name, u in (("", t), ("town_", by_unit)):
        draw = ratios(np.random.default_rng(seed).multinomial(len(u), np.full(len(u), 1 / len(u)), size=times) @ u) if len(u) else None
        for k, of in (("ratio", ""), ("mate_ratio", "mate_"), ("ratio_of_ratio", "rr_")):
            out[f"{of}{name}lo"], out[f"{of}{name}hi"] = np.nanquantile(draw[k], [0.025, 0.975]) if draw else (np.nan, np.nan)
    return ok, out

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
    ok = np.array([len(c) > 0 for c in mate], bool)
    G, mate = H[ok], [c for c in mate if c]
    town = np.array([sorted(t)[0] for t in G.towns])  # 市区町村をまたぐ升目は、番号の小さいほうに入れる
    for roads, (s, n, j) in {"all": ("s", "n", 0), "side": ("s_side", "n_side", 2)}.items():
        used, r = compare_pairs(G[s], G[n], mate, L[:, j:j + 2], town)
        rows.append({"foreign_from": th, "roads": roads, "no_mate": int((~ok).sum()), "towns": len({k for t in G.towns[used] for k in t})} | r)
    if th == 0.10:
        top = pd.Series([name[sorted(t)[0]] for t in G.towns]).value_counts().head(20)
R = pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)
export(R, "foreign", run)
print(R.to_string())
print(top.to_dict())
log_run("foreign", run["version"], meshes=len(d), top={k: int(v) for k, v in top.items()})

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
