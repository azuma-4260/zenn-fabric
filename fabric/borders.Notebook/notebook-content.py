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
SEGMENT = ["line", "ax", "ay", "bx", "by", "px", "py", "nx", "ny", "pair"]  # px, py は1つ前、nx, ny は1つ後の線分の向き。pair は国の組の番号


def border_segments(lines, pairs):
    """国境の線(線ごとの、点の列の並び)と、線ごとの国の組の番号から、線分の表を作る。
    別々の線でも、同じ国の組の線の端が2つだけ出会う点では、つながっているとみなす。それ以外の端では、前後の向きを NaN にする"""
    parts = [(i, v[np.concatenate([[True], (v[1:] != v[:-1]).any(1)])]) for i, line in enumerate(lines) for v in line if len(v)]
    parts = [(i, v) for i, v in parts if len(v) > 1]
    ends = {}
    for k, (i, v) in enumerate(parts):
        ends.setdefault((pairs[i], *v[0]), []).append((k, v[1] - v[0]))
        ends.setdefault((pairs[i], *v[-1]), []).append((k, v[-2] - v[-1]))
    out = []
    for k, (i, v) in enumerate(parts):
        d = np.diff(v, axis=0)

        def beyond(point, own):
            """この端から、つながる相手の線へ出ていく向き"""
            meet = ends[(pairs[i], *point)]
            if len(meet) != 2:
                return np.full(2, np.nan)
            other = [away for m, away in meet if m != k]
            return other[0] if other else own  # 1本の線が閉じた輪なら、自分の反対の端

        before, after = -beyond(v[0], v[-2] - v[-1]), beyond(v[-1], v[1] - v[0])
        n = len(d)
        out.append(np.column_stack([np.full(n, i), v[:-1], v[1:], np.vstack([before, d[:-1]]), np.vstack([d[1:], after]), np.full(n, pairs[i])]))
    return np.concatenate(out)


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
    線の端が一番近い建物と、違う国の組の線が同じ距離にある建物は、側が決まらないので、左側かどうかを NaN にする。far より遠い建物の番号は -1"""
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
        first = np.concatenate([[True], i[j][1:] != i[j][:-1]])
        best = np.repeat(j[first], np.diff(np.append(np.flatnonzero(first), len(j))))
        tie = (d[j] <= d[best] + 1e-6) & (seg[c[j], 9] != seg[c[best], 9])
        tie = np.logical_or.reduceat(tie, np.flatnonzero(first))
        j = j[first]
        i, c, u, d, side = i[j], c[j], u[j], d[j], cross(v[c[j]], r[j])
        # 一番近い所が折れ目なら、線分1本の左右では決まらない。左に折れる角の外側は右、右に折れる角の外側は左
        turn = np.where(u == 1, cross(v[c], after[c]), np.where(u == 0, cross(before[c], v[c]), 0.0))
        side = np.where(turn == 0, side, -turn)
        ok = d <= far
        line[i[ok]], dist[i[ok]] = seg[c[ok], 0].astype(int), d[ok]
        left[i[ok]] = np.where(np.isnan(turn) | tie, np.nan, side > 0)[ok]
    return line, dist, left


def segments_near(S, places):
    """線分を、両側の帯(20km)に届く 0.25度のまとまりすべてに配る。places にあるまとまりだけを残し、{まとまり: 線分の行番号} を返す"""
    lat = np.abs(S[:, [2, 4]]).max(1)
    pad = np.column_stack([2 * BAND / (KX * np.cos(np.radians(np.minimum(lat + 1, 89)))), np.full(len(S), 2 * BAND / KY)])
    lo = np.floor((np.minimum(S[:, 1:3], S[:, 3:5]) - pad) * PLACE).astype(int)
    hi = np.floor((np.maximum(S[:, 1:3], S[:, 3:5]) + pad) * PLACE).astype(int)
    w, h = (hi - lo + 1).T
    n = w * h
    i = np.repeat(np.arange(len(S)), n)
    j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    T = pd.DataFrame({"place_y": lo[i, 1] + j // w[i], "place_x": lo[i, 0] + j % w[i], "i": i}).merge(places, on=["place_y", "place_x"])
    return {k: v.to_numpy() for k, v in T.groupby(["place_y", "place_x"]).i}


PULL = [("S_S", "N_S"), ("N_N", "S_N"), ("E_E", "W_E"), ("W_W", "E_W")]  # 道の側と反対側。道が南、北、東、西の順
SPLIT = {"ns": [(["S_E", "S_W"], ["N_E", "N_W"])], "ew": [(["E_N", "E_S"], ["W_N", "W_S"])], "pull": [([p], [q]) for p, q in PULL]}


def compare(a, b, times=2000, seed=1):
    """a と b は、まとまりを行、COUNTS を列とする棟数の表。測り方ごとに1行を返す。両側に建物があるまとまりだけを使う。
    diff は、同じまとまりどうしで比べた「a の比 ÷ b の比」(マンテル・ヘンツェル)。道の力は、4つの道の方角の比から出した値の4乗根"""
    rows = []
    for name, split in SPLIT.items():
        A, B = (np.stack([np.stack([t[up].sum(axis=1), t[down].sum(axis=1)], axis=1) for up, down in split], axis=2).astype(float) for t in (a, b))
        A, B = (pd.DataFrame(v.reshape(len(v), 2 * len(split)), index=t.index) for v, t in ((A, a), (B, b)))
        A, B = A[A.sum(axis=1) > 0], B[B.sum(axis=1) > 0]
        both = A.index.intersection(B.index)
        A, B = (v.loc[both].to_numpy().reshape(len(both), 2, len(split)) for v in (A, B))
        row = {"measure": name, "places": len(both), "n_a": int(A.sum()), "n_b": int(B.sum())}
        if min(row["n_a"], row["n_b"]) >= MIN_NS:
            with np.errstate(divide="ignore", invalid="ignore"):
                each = lambda t: np.exp(np.log(t[0] / t[1]).mean())
                n = A.sum(1) + B.sum(1)
                up, down = (np.where(n > 0, A[:, i] * B[:, 1 - i] / n, 0.0) for i in (0, 1))
                mean = lambda w: np.log((w @ up) / (w @ down)).mean(-1)
                row |= {"ratio_a": each(A.sum(0)), "ratio_b": each(B.sum(0)), "diff": np.exp(mean(np.ones(len(both))))}
                if len(both) >= MIN_PLACES:
                    draw = np.random.default_rng(seed).multinomial(len(both), np.full(len(both), 1 / len(both)), size=times)
                    row["lo"], row["hi"] = np.exp(np.nanquantile(mean(draw), [0.025, 0.975]))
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
    95%区間が1倍を外れた組の数、偶然のばらつきの分を引いた離れ方(1倍からのずれの、対数での二乗平均の平方根)"""
    x = np.abs(np.log(r["diff"].to_numpy()))
    if len(x) == 0:
        return {"pairs": 0}
    draw = np.median(x[np.random.default_rng(seed).integers(0, len(x), (times, len(x)))], axis=1)
    se = (np.log(r.hi) - np.log(r.lo)).to_numpy() / 3.92
    ok = np.isfinite(se)
    return {"pairs": len(x), "median": np.exp(np.median(x)), "lo": np.exp(np.quantile(draw, 0.025)), "hi": np.exp(np.quantile(draw, 0.975)),
            "off_one": int(((r.lo > 1) | (r.hi < 1)).sum()), "with_interval": int(ok.sum()),
            "beyond_noise": np.exp(np.sqrt(max(0.0, (x[ok] ** 2 - se[ok] ** 2).mean()))) if ok.any() else np.nan}


def summary(P):
    """組ごとの表を、測り方と選び方ごとに1行にまとめる"""
    border, inside, places = P.kind == "border", P.kind == "inside", P.places >= MIN_PLACES
    similar = np.maximum(P.notched_a, P.notched_b) <= 2 * np.minimum(P.notched_a, P.notched_b)
    use = {"border": border, "border_similar": border & similar, "border20": P.kind == "border20", "inside": inside, "border_places": border & places, "inside_places": inside & places}
    # 本物の国境と、両国の偽の国境が3つともそろう組。比べる国をそろえるため
    key = [P.a, P.b, P.measure]
    matched = (border.groupby(key).transform("sum") == 1) & (inside.groupby(key).transform("sum") == 2)
    use |= {"border_matched": border & matched, "inside_matched": inside & matched}
    rows = []
    for m in SPLIT:
        for kind, k in use.items():
            d = P[k & (P.measure == m)]
            row = {"measure": m, "kind": kind} | spread(d)
            if m == "ns" and kind.startswith("border"):
                e = d[d.deep_a.notna() & d.deep_b.notna()]
                row |= {"with_deep": len(e), "same_way_as_deep": int(((e["diff"] > 1) == (e.deep_a > e.deep_b)).sum())}
            rows.append(row)
    return pd.DataFrame(rows)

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
    .select("id", "country", "subtype", F.coalesce(F.col("names.common")["ja"], F.col("names.primary")).alias("name")).toPandas().set_index("id")
assert len(name) == len(ids), "国境の線にある国の番号が、国の一覧に無い"
D["left"], D["right"] = (D.division_ids.str[i].map(name.country) for i in (0, 1))
S = border_segments([wkb_lines(g) for g in D.geometry], pd.factorize(D.division_ids.map(lambda v: tuple(sorted(v))))[0])
print("国境の線", len(D), "争いあり", int(D.is_disputed.sum()), "線分", len(S))

b = spark.table("building").where(here).where(F.col("area") <= HOUSE)
version = b.select("version").first()[0]
assert version == release, f"建物は {version}、国境は {release}"
for k, v in (("place_y", "lat"), ("place_x", "lon")):
    b = b.withColumn(k, F.floor(F.col(v) * PLACE).cast("int"))
places = b.select("place_y", "place_x").distinct().toPandas()
near = segments_near(S, places)
print("国境の近くのまとまり", len(near), "配った線分", sum(map(len, near.values())))
cells = spark.createDataFrame([(int(y), int(x)) for y, x in near], "place_y int, place_x int")
share = spark.sparkContext.broadcast((near, S))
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
counts = {"near": int(close.n.sum()), "disputed": int(close[disputed].n.sum()), "undecided": int(close[~disputed & (close.is_left < 0)].n.sum())}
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
deep["s"], deep["n"] = (deep[v].sum(axis=1) for v in SPLIT["ns"][0])
deep = deep[deep.s + deep.n >= MIN_NS]
deep = (deep.s / deep.n).replace([np.inf, 0], np.nan)
ns = P.kind.isin(["border", "border20"]) & (P.measure == "ns")
P["deep_a"], P["deep_b"] = P.a.map(deep).where(ns), P.b.map(deep).where(ns)
# 1つの符号に複数の地域が入ることがある(MA のモロッコと西サハラ)ので、国の名前を先に取る
ja = name.assign(part=name.subtype != "country").sort_values(["part", "name"]).drop_duplicates("country").set_index("country").name
P.insert(3, "a_ja", P.a.map(ja))
P.insert(4, "b_ja", P.b.map(ja))

G = summary(P)
os.makedirs("/lakehouse/default/Files/export", exist_ok=True)
P.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders.csv", index=False)
G.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders_summary.csv", index=False)
t.to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders_counts.csv", index=False)
print(G.to_string())
pd.DataFrame([{"lines": len(D), "disputed_lines": int(D.is_disputed.sum()), "segments": len(S)} | counts]).to_csv(f"/lakehouse/default/Files/export/{region}_{source}_borders_run.csv", index=False)
log_run("borders", version, lines=len(D), pairs=int(((P.kind == "border") & (P.measure == "ns")).sum()), **counts)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
