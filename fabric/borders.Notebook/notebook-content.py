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

# 陸の国境の両側で、家の開く側を比べる。国境の線は Overture の divisions(元は OpenStreetMap)、建物は世界集計の「1棟1行」の表。比べ方は idea/plan/method.md の6節。

# PARAMETERS CELL ********************

region = "world"
bbox = ""
source = "overture"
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

BAND = 10_000.0  # 比べる帯の幅(m)
PLACE = 4        # 1度を4に割る = 0.25度のまとまり。この中どうしで両側を比べる
MIN_PLACES = 5   # まとまりがこれより少ない組は区間を出さない。選び直しの区間が狭く出すぎる
LINES = "line int, ax double, ay double, bx double, by double, px double, py double, nx double, ny double"


def border_segments(line, parts):
    """1本の国境(点の列の並び)を、線分の表にする。p と n は1つ前と1つ後の線分の向き。端では NaN、閉じた輪ではつながる"""
    out = []
    for v in parts:
        v = v[np.concatenate([[True], (v[1:] != v[:-1]).any(1)])]
        if len(v) < 2:
            continue
        d = np.diff(v, axis=0)
        gap = np.full((1, 2), np.nan)
        ring = (v[0] == v[-1]).all()
        out.append(np.hstack([np.full((len(d), 1), line), v[:-1], v[1:], np.vstack([d[-1:] if ring else gap, d[:-1]]), np.vstack([d[1:], d[:1] if ring else gap])]))
    return np.concatenate(out) if out else np.zeros((0, 9))


def wkb_lines(b):
    """LineString か MultiLineString の WKB から、点の列を全部取り出す"""
    b = bytes(b)
    kind, at, many = int.from_bytes(b[1:5], "little"), 0, 1
    assert b[0] == 1 and kind in (2, 5), f"線ではない図形 {kind}"
    if kind == 5:
        many, at = int.from_bytes(b[5:9], "little"), 9
    out = []
    for _ in range(many):
        n = int.from_bytes(b[at + 5:at + 9], "little")
        out.append(np.frombuffer(b, "<f8", 2 * n, at + 9).reshape(-1, 2))
        at += 9 + 16 * n
    return out


def border_side(lon, lat, seg, far=2 * BAND):
    """一番近い国境の線の番号、距離(m)、線の向きに対して左側かどうか(1か0)。
    far より遠い建物と、線の端が一番近くて側が決まらない建物は、左側かどうかを NaN にする"""
    lon, lat, seg = np.asarray(lon, float), np.asarray(lat, float), np.asarray(seg, float)
    line, dist, left = np.full(len(lon), -1), np.full(len(lon), np.nan), np.full(len(lon), np.nan)
    if len(lon) == 0 or len(seg) == 0:
        return line, dist, left
    o = np.array([lon.mean(), lat.mean()])
    K = np.array([KX * np.cos(np.radians(o[1])), KY])
    p, a, b = (np.column_stack([lon, lat]) - o) * K, (seg[:, 1:3] - o) * K, (seg[:, 3:5] - o) * K
    v, before, after = b - a, seg[:, 5:7] * K, seg[:, 7:9] * K
    # 線を200m以下の間隔の点に置き換えて候補を拾い、候補の線だけ正確な距離を計算する
    k = np.ceil(np.hypot(v[:, 0], v[:, 1]) / 200).astype(int).clip(1) + 1
    s = np.repeat(np.arange(len(a)), k)
    f = (np.arange(k.sum()) - np.repeat(np.cumsum(k) - k, k)) / np.repeat(k - 1, k)
    tree = cKDTree(a[s] + f[:, None] * v[s])
    near = tree.query(p, distance_upper_bound=far + 101)[0]
    cross = lambda m, n: m[:, 0] * n[:, 1] - m[:, 1] * n[:, 0]
    for g in np.array_split(np.flatnonzero(np.isfinite(near)), len(p) // 50_000 + 1):
        if len(g) == 0:
            continue
        hit = tree.query_ball_point(p[g], near[g] + 101)
        m = np.fromiter(map(len, hit), int, len(hit))
        i, c = np.repeat(g, m), s[np.concatenate(hit).astype(int)]
        r = p[i] - a[c]
        u = np.clip((r * v[c]).sum(1) / (v[c] ** 2).sum(1), 0, 1)
        d = np.hypot(*(r - u[:, None] * v[c]).T)
        j = np.lexsort((c, d, i))
        j = j[np.concatenate([[True], i[j][1:] != i[j][:-1]])]
        i, c, u, d, side = i[j], c[j], u[j], d[j], cross(v[c[j]], r[j])
        # 一番近い所が折れ目なら、線分1本の左右では決まらない。左に折れる角の外側は右、右に折れる角の外側は左
        turn = np.where(u == 1, cross(v[c], after[c]), np.where(u == 0, cross(before[c], v[c]), 0.0))
        side = np.where(turn == 0, side, -turn)
        ok = d <= far
        line[i[ok]], dist[i[ok]] = seg[c[ok], 0].astype(int), d[ok]
        left[i[ok]] = np.where(np.isnan(turn), np.nan, side > 0)[ok]
    return line, dist, left


def same_place_ratio(a, b):
    """a と b は、まとまりごとの (分子, 分母)。同じまとまりどうしで比べた「a の比 ÷ b の比」と95%区間"""
    n = a.sum(1) + b.sum(1)
    return boot_ratio(a[:, 0] * b[:, 1] / n, a[:, 1] * b[:, 0] / n)


def road_pull(t):
    """道の力の対数。南北の家と東西の家から出した値の幾何平均。列は PULL の順"""
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log(t[..., 0] * t[..., 1] / (t[..., 2] * t[..., 3]) * t[..., 4] * t[..., 5] / (t[..., 6] * t[..., 7])) / 4


PULL = ["S_S", "N_N", "S_N", "N_S", "E_E", "W_W", "E_W", "W_E"]
MEASURES = {"ns": (["S_E", "S_W"], ["N_E", "N_W"]), "ew": (["E_N", "E_S"], ["W_N", "W_S"])}


def compare(a, b, times=2000, seed=1):
    """a と b は、まとまりを行、COUNTS を列とする棟数の表。測り方ごとに1行を返す。両側に建物があるまとまりだけを使う"""
    rows = []
    for name in ("ns", "ew", "pull"):
        if name == "pull":
            A, B = a[PULL], b[PULL]
        else:
            up, down = MEASURES[name]
            A, B = (pd.DataFrame({0: t[up].sum(axis=1), 1: t[down].sum(axis=1)}) for t in (a, b))
        A, B = A[A.sum(axis=1) > 0], B[B.sum(axis=1) > 0]
        both = A.index.intersection(B.index)
        A, B = A.loc[both].to_numpy(float), B.loc[both].to_numpy(float)
        row = {"measure": name, "places": len(both), "n_a": int(A.sum()), "n_b": int(B.sum())}
        if min(row["n_a"], row["n_b"]) >= MIN_NS:
            if name == "pull":
                w = np.random.default_rng(seed).multinomial(len(both), np.full(len(both), 1 / len(both)), size=times)
                la, lb = road_pull(A.sum(0)), road_pull(B.sum(0))
                d = road_pull(w @ A) - road_pull(w @ B)
                row |= {"ratio_a": np.exp(la), "ratio_b": np.exp(lb), "diff": np.exp(la - lb)}
                row["lo"], row["hi"] = np.exp(np.nanquantile(d, [0.025, 0.975]))
            else:
                with np.errstate(divide="ignore"):
                    row |= {"ratio_a": A[:, 0].sum() / A[:, 1].sum(), "ratio_b": B[:, 0].sum() / B[:, 1].sum()}
                row["diff"], row["lo"], row["hi"] = same_place_ratio(A, B)
            if len(both) < MIN_PLACES:
                row["lo"] = row["hi"] = np.nan
        rows.append(row)
    k = ["ratio_a", "ratio_b", "diff", "lo", "hi"]
    d = pd.DataFrame(rows, columns=["measure", "places", "n_a", "n_b"] + k)
    d[k] = d[k].astype(float).replace([np.inf, -np.inf, 0.0], np.nan)
    return d


def border_pairs(t):
    """t は place, a, b, side("a"か"b"), band(0か1), COUNTS の表。国の組ごとに、本物の国境と偽の国境で比べる。
    border: 両側の10km以内どうし。border20: 両側の20km以内どうし。inside: 同じ国の中の、10km以内(ratio_a)と10〜20km(ratio_b)"""
    out = []
    for (a, b), d in t.groupby(["a", "b"]):
        get = lambda side, bands: d[(d.side == side) & d.band.isin(bands)].groupby("place")[COUNTS].sum()
        for kind, country, x, y in (("border", "", get("a", [0]), get("b", [0])), ("border20", "", get("a", [0, 1]), get("b", [0, 1])),
                                    ("inside", a, get("a", [0]), get("a", [1])), ("inside", b, get("b", [0]), get("b", [1]))):
            out.append(compare(x, y).assign(kind=kind, a=a, b=b, country=country))
    r = pd.concat(out, ignore_index=True)
    return r[r["diff"].notna()][["kind", "a", "b", "country"] + list(r.columns[:-4])].reset_index(drop=True)


def spread(r, times=2000, seed=1):
    """組ごとの差の大きさをまとめる。1倍からの離れ方の中央値と、その95%区間(組を選び直す)、
    95%区間が1倍を外れた組の数、偶然のばらつきの分を引いた離れ方(標準偏差)"""
    x = np.abs(np.log(r["diff"].to_numpy()))
    if len(x) == 0:
        return {"pairs": 0}
    draw = np.median(x[np.random.default_rng(seed).integers(0, len(x), (times, len(x)))], axis=1)
    se = (np.log(r.hi) - np.log(r.lo)).to_numpy() / 3.92
    ok = np.isfinite(se)
    return {"pairs": len(x), "median": np.exp(np.median(x)), "lo": np.exp(np.quantile(draw, 0.025)), "hi": np.exp(np.quantile(draw, 0.975)),
            "off_one": int(((r.lo > 1) | (r.hi < 1)).sum()), "with_interval": int(ok.sum()),
            "beyond_noise": np.exp(np.sqrt(max(0.0, (x[ok] ** 2 - se[ok] ** 2).mean()))) if ok.any() else np.nan}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import functions as F

here = f"region = '{region}' AND source = '{source}'"
D = spark.read.parquet(*overture_files(release, "divisions", "division_boundary")).where("subtype = 'country' AND class = 'land'") \
    .where("forall(sources, s -> s.dataset = 'OpenStreetMap')").select("id", "division_ids", "is_disputed", "geometry").toPandas().sort_values("id").reset_index(drop=True)
ids = sorted({i for v in D.division_ids for i in v})
name = spark.read.parquet(*overture_files(release, "divisions", "division")).where(F.col("id").isin(ids)) \
    .select("id", "country", F.coalesce(F.col("names.common")["ja"], F.col("names.primary")).alias("name")).toPandas().set_index("id")
assert len(name) == len(ids), "国境の線にある国の番号が、国の一覧に無い"
D["left"], D["right"] = (D.division_ids.str[i].map(name.country) for i in (0, 1))
S = pd.DataFrame(np.concatenate([border_segments(i, wkb_lines(g)) for i, g in enumerate(D.geometry)]), columns=[c.split()[0] for c in LINES.split(", ")]).astype({"line": "int32"})
print("国境の線", len(D), "争いあり", int(D.is_disputed.sum()), "線分", len(S))

# 線分を、20km以内に届く 0.25度のまとまりすべてに配る。建物のあるまとまりだけを残す
b = spark.table("building").where(here).where(F.col("area") <= HOUSE)
version = b.select("version").first()[0]
assert version == release, f"建物は {version}、国境は {release}"
for k, v in (("place_y", "lat"), ("place_x", "lon")):
    b = b.withColumn(k, F.floor(F.col(v) * PLACE).cast("int"))
places = b.select("place_y", "place_x").distinct().toPandas()
pad_y = 2 * BAND / KY
pad_x = 2 * BAND / (KX * np.cos(np.radians(np.minimum(np.maximum(S.ay.abs(), S.by.abs()) + 1, 89))))
y0, y1 = (np.floor((f(S.ay, S.by) + d) * PLACE).astype(int) for f, d in ((np.minimum, -pad_y), (np.maximum, pad_y)))
x0, x1 = (np.floor((f(S.ax, S.bx) + d) * PLACE).astype(int) for f, d in ((np.minimum, -pad_x), (np.maximum, pad_x)))
n = ((y1 - y0 + 1) * (x1 - x0 + 1)).to_numpy()
i = np.repeat(np.arange(len(S)), n)
j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
wide = (x1 - x0 + 1).to_numpy()[i]
T = pd.DataFrame({"place_y": y0.to_numpy()[i] + j // wide, "place_x": x0.to_numpy()[i] + j % wide, "i": i}).merge(places, on=["place_y", "place_x"])
near = {k: v.to_numpy() for k, v in T.groupby(["place_y", "place_x"]).i}
print("国境の近くのまとまり", len(near), "配った線分", len(T))
cells = spark.createDataFrame([(int(y), int(x)) for y, x in near], "place_y int, place_x int")
share = spark.sparkContext.broadcast((near, S.to_numpy(float)))
KEY = ["place_y", "place_x", "cell_y", "cell_x", "line", "is_left", "band", "open_dir", "road_dir"]


def work(d):
    near, seg = share.value
    line, dist, left = border_side(d.lon, d.lat, seg[near[int(d.place_y.iloc[0]), int(d.place_x.iloc[0])]])
    d = d.assign(line=line, is_left=pd.Series(left, d.index).fillna(-1).astype(int), band=np.where(line < 0, -1, np.where(dist <= BAND, 0, 1)), road_dir=d.road_dir.fillna("X"))
    return d.groupby(KEY).size().rename("n").reset_index()


r = b.join(F.broadcast(cells), ["place_y", "place_x"]).select("place_y", "place_x", "cell_y", "cell_x", "lon", "lat", "open_dir", "road_dir") \
    .groupBy("place_y", "place_x").applyInPandas(work, "place_y int, place_x int, cell_y int, cell_x int, line int, is_left int, band int, open_dir string, road_dir string, n long").toPandas()
close = r[r.band >= 0]
disputed = close.line.map(D.is_disputed).astype(bool)
counts = {"near": int(close.n.sum()), "disputed": int(close[disputed].n.sum()), "line_end": int(close[~disputed & (close.is_left < 0)].n.sum())}
print("国境から20km以内の建物", counts)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

u = close[~disputed & (close.is_left >= 0)].copy()
L, R = u.line.map(D.left), u.line.map(D.right)
u = u[(L != R)].assign(own=np.where(u.is_left == 1, L, R), other=np.where(u.is_left == 1, R, L))
u["a"], u["b"] = np.minimum(u.own.astype(str), u.other.astype(str)), np.maximum(u.own.astype(str), u.other.astype(str))
u["side"], u["place"] = np.where(u.own == u.a, "a", "b"), u.place_y * 10000 + u.place_x
u["k"] = u.open_dir + "_" + u.road_dir
t = u.pivot_table(index=["place", "a", "b", "side", "band"], columns="k", values="n", aggfunc="sum", fill_value=0).reindex(columns=COUNTS, fill_value=0).reset_index()
P = border_pairs(t)

# 欠けのある建物の割合。向きを測った建物の9割以上が、片側の10km以内にある区画だけで出す
c = spark.table("cell_stats").where(here).where("enough").select("cell_y", "cell_x", "country", "n_house", *COUNTS).toPandas()
c["measured"] = c[COUNTS].sum(axis=1)
q = u[u.band == 0].groupby(["cell_y", "cell_x", "a", "b", "side"]).n.sum().reset_index().merge(c, on=["cell_y", "cell_x"])
q = q[q.n >= 0.9 * q.measured].groupby(["a", "b", "side"])[["measured", "n_house"]].sum()
q = (q.measured / q.n_house).unstack("side").reindex(columns=["a", "b"])
P = P.merge(q.rename(columns={"a": "notched_a", "b": "notched_b"}).reset_index(), on=["a", "b"], how="left")
P.loc[P.kind == "inside", ["notched_a", "notched_b"]] = np.nan

# 国の奥(国境から20km以内の建物を1棟も含まない区画)の南北比。国の符号は Natural Earth の対応で2文字にそろえる
geo = json.load(open("/lakehouse/default/Files/ref/ne_10m_admin_0_countries_jpn_v5.1.2.geojson"))
two = {f["properties"]["ADM0_A3"]: f["properties"]["ISO_A2_EH"] for f in geo["features"]}
deep = c.merge(close[["cell_y", "cell_x"]].drop_duplicates(), on=["cell_y", "cell_x"], how="left", indicator=True).query("_merge == 'left_only'")
deep = deep.assign(two=deep.country.map(two)).groupby("two")[COUNTS].sum()
deep["s"], deep["n"] = (deep[v].sum(axis=1) for v in MEASURES["ns"])
deep = deep[deep.s + deep.n >= MIN_NS]
deep = (deep.s / deep.n).replace([np.inf, 0], np.nan)
ns = P.kind.isin(["border", "border20"]) & (P.measure == "ns")
P["deep_a"], P["deep_b"] = P.a.map(deep).where(ns), P.b.map(deep).where(ns)
ja = name.drop_duplicates("country").set_index("country").name
P.insert(3, "a_ja", P.a.map(ja))
P.insert(4, "b_ja", P.b.map(ja))

similar = np.maximum(P.notched_a, P.notched_b) <= 2 * np.minimum(P.notched_a, P.notched_b)
rows = []
for m in ("ns", "ew", "pull"):
    for kind, use in (("border", P.kind == "border"), ("border_similar", (P.kind == "border") & similar), ("border20", P.kind == "border20"), ("inside", P.kind == "inside"),
                      ("border_places", (P.kind == "border") & (P.places >= MIN_PLACES)), ("inside_places", (P.kind == "inside") & (P.places >= MIN_PLACES))):
        d = P[use & (P.measure == m)]
        row = {"measure": m, "kind": kind} | spread(d)
        if m == "ns" and kind.startswith("border"):
            e = d[d.deep_a.notna() & d.deep_b.notna()]
            row |= {"with_deep": len(e), "same_way_as_deep": int(((e["diff"] > 1) == (e.deep_a > e.deep_b)).sum())}
        rows.append(row)
G = pd.DataFrame(rows)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
P.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders.csv", index=False)
G.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders_summary.csv", index=False)
t.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders_counts.csv", index=False)
print(G.to_string())
log_run("borders", version, lines=len(D), pairs=int(((P.kind == "border") & (P.measure == "ns")).sum()), **counts)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
