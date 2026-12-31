"""「欠けのある建物」に、凹みの無い形や住宅でない建物がどれだけ混ざり、南北比がどう変わるかを、少数の区画で確かめる。
区画は、公開した区画別の表から、国ごとに乱数の種1で選ぶ。凹みは、輪郭が凸包の何割を欠いているかで見る。
条件を満たす直角のL字は、凸包の3.6%以上を必ず欠くので、3.6%に届かない形を「凹みがほとんど無い」とする。
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with duckdb --with pytz --with pmtiles python idea/plan/check/notch_shape.py [gsi か、JPN などの国の符号] [区画の数]
"""
import functools
import gzip
import json
import runpy
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

ROOT = Path(__file__).parents[3] / "fabric"
lib = runpy.run_path(str(ROOT / "minami_lib.Notebook/notebook-content.py"))
RELEASE = pd.read_csv(ROOT / "results/overture/world_group.csv").version[0]
GSI = "https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles"
DENT = 0.035 / 0.965  # 外側の長方形の93%を埋める直角のL字が、凸包に対して欠く割合
HOMES = ["residential", "house", "detached", "apartments", "terrace", "semidetached_house", "bungalow", "farm", "dwelling_house", "static_caravan", "cabin", "dormitory"]


def shapes(xy, n):
    """輪郭ごとの測った値と、凸包に対して欠けている割合"""
    d = lib["measure"](xy, n)
    d["dent"] = np.nan
    start = np.cumsum(n) - n
    for i in np.flatnonzero(d.heading.notna()):
        p = (xy[start[i]:start[i] + n[i]] - xy[start[i]]) * [np.cos(np.radians(xy[start[i], 1])) * lib["KX"], lib["KY"]]
        g = shapely.Polygon(p)
        d.loc[i, "dent"] = 1 - g.area / g.convex_hull.area
    return d


def overture(cells):
    import duckdb
    files = sorted(f.replace("Files/overture_release", lib["OVERTURE"]) for f in lib["overture_files"](RELEASE, "buildings", "building"))
    # 公開の目録には、全体の範囲に続けて、ファイルごとの範囲が番号の順に入っている。重なるファイルだけを読む
    boxes = json.load(urllib.request.urlopen(f"https://stac.overturemaps.org/{RELEASE}/buildings/building/collection.json", timeout=60))["extent"]["spatial"]["bbox"][1:]
    assert len(boxes) == len(files), "目録とファイルの数が違う"
    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET parquet_metadata_cache=true; SET threads=16")

    def one(cell):
        y, x = cell
        w, s = x / 20, y / 20
        near = [f for f, (a, b, c, d) in zip(files, boxes) if c >= w and a <= w + 0.05 and d >= s and b <= s + 0.05]
        t = con.cursor().execute("""SELECT ST_AsWKB(geometry) g, subtype, "class" c FROM read_parquet(?) WHERE bbox.xmax >= ? AND bbox.xmin <= ? AND bbox.ymax >= ? AND bbox.ymin <= ?
                           AND sources[1].dataset = 'OpenStreetMap'""", [near, w, w + 0.05, s, s + 0.05]).df()
        d = shapes(*lib["wkb_coords"]([bytes(g) for g in t.g], 3))
        d["home"] = np.where(t.subtype.isna() & t.c.isna(), "用途が書かれていない", np.where((t.subtype == "residential") | t.c.isin(HOMES), "住宅", "住宅以外"))
        return d[(lib["cell_of"](d.lat.fillna(-90)) == y) & (lib["cell_of"](d.lon.fillna(-180)) == x)]

    with ThreadPoolExecutor(4) as p:
        return pd.concat(p.map(one, cells), ignore_index=True)


def gsi(cells):
    from pmtiles.reader import Reader

    @functools.lru_cache(None)
    def get(a, n):
        return urllib.request.urlopen(urllib.request.Request(GSI, headers={"Range": f"bytes={a}-{a + n - 1}"}), timeout=60).read()

    def one(t):
        blob = Reader(get).get(lib["Z"], *t)
        xy, n, _ = lib["mvt_layer"](gzip.decompress(blob), "BldA") if blob else (0, [], 0)
        if not len(n):
            return None
        f = np.cumsum(n) - n
        cut = (np.minimum.reduceat(xy, f).min(1) <= -lib["EDGE"]) | (np.maximum.reduceat(xy, f).max(1) >= 4096 + lib["EDGE"])
        d = shapes(lib["tile_lonlat"](xy, *t), n)
        tx, ty = lib["lonlat_tile"](d.lon.fillna(0), d.lat.fillna(0))
        return d[(tx == t[0]) & (ty == t[1]) & ~cut]

    out = []
    for y, x in cells:
        (x0, x1), (y1, y0) = lib["lonlat_tile"]([x / 20, (x + 1) / 20], [y / 20, (y + 1) / 20])
        get(0, 16384)
        with ThreadPoolExecutor(4) as p:
            d = pd.concat([d for d in p.map(one, [(i, j) for i in range(x0, x1 + 1) for j in range(y0, y1 + 1)]) if d is not None])
        out.append(d[(lib["cell_of"](d.lat.fillna(-90)) == y) & (lib["cell_of"](d.lon.fillna(-180)) == x)])
    return pd.concat(out, ignore_index=True)


who, k = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4
t = pd.read_csv(ROOT / ("results/gsi/japan_cells.csv" if who == "gsi" else "results/overture/world_cells.csv"))
t = (t if who == "gsi" else t[t.country == who]).sample(k, random_state=1)
d = (gsi if who == "gsi" else overture)(list(zip(t.cell_y, t.cell_x)))
d = d[d.heading.notna() & (d.area <= lib["HOUSE"])]
d["side"] = lib["direction"](d.heading)


def say(name, q):
    s, n = ((q.side == v).sum() for v in "SN")
    print(f"{who} {name}: {len(q):,}棟({len(q) / len(d):.1%}) 南{s:,} 北{n:,} 南北比 {s / n if n else np.nan:.2f}")


here = d[d.side.isin(["S", "N"])]
mine, public = here.groupby([lib["cell_of"](here.lat), lib["cell_of"](here.lon)]).size().to_dict(), t.set_index(["cell_y", "cell_x"]).ns_all_n.to_dict()
if mine != public:
    sys.exit(f"{who}: 南か北に開いた棟数が公開表と違う区画がある。ここ {mine}、公開表 {public}")
print(who, "南か北に開いた棟数は、どの区画も公開表と同じ", public)
say("全部", d)
say("凹みがある", d[d.dent >= DENT])
say("凹みがほとんど無い", d[d.dent < DENT])
if "home" in d:
    for h, q in d.groupby("home"):
        say(h, q)
