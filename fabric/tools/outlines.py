"""ハンガリーの家の輪郭を、公開元の地図から3か所だけ取り出す。fabric/results/overture/hungary_outlines.csv を作る。
場所は手で選ばない。ハンガリーの区画を南北比(道が東か西の家だけ)の順に並べ、下から1/4、半分、3/4の区画を取る。
その区画の中で、向きを測れた家が一番多い0.005度四方(東西約400m、南北約550m)を使う。
取り出す前に、同じ計算で数えた区画の棟数が world_counts.csv と一致することを確かめる。
uv run --with numpy --with pandas --with pyarrow --with scipy --with duckdb python fabric/tools/outlines.py
"""
import runpy
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
lib = runpy.run_path(str(ROOT / "minami_lib.Notebook/notebook-content.py"))
R, C, CELL = ROOT / "results/overture", lib["COUNTS"], lib["CELL"]
VERSION = pd.read_csv(R / "world_group.csv").version[0]
db = duckdb.connect()
db.sql("install httpfs; load httpfs; install spatial; load spatial; set threads=32")


def read(kind, y, x, pad, where=""):
    """区画に重なる図形。ファイルごとの範囲が書いてある公式の索引で、読むファイルを絞る"""
    w, s, e, n = x / CELL - pad, y / CELL - pad, (x + 1) / CELL + pad, (y + 1) / CELL + pad
    near = f"bbox.xmin < {e} and bbox.xmax > {w} and bbox.ymin < {n} and bbox.ymax > {s}"
    files = db.sql(f"select assets.azure.href from 'https://stac.overturemaps.org/{VERSION}/collections.parquet' where collection = '{kind}' and {near}").fetchall()
    d = db.sql(f"select ST_AsWKB(geometry)::blob as geometry from read_parquet({[f for f, in files]}) where {near} and sources[1].dataset = 'OpenStreetMap' {where}").df()
    return d.assign(geometry=d.geometry.map(bytes))


def text(xy):
    return ";".join(f"{lon:.6f} {lat:.6f}" for lon, lat in xy)


h = pd.read_csv(R / "world_counts.csv")[pd.read_csv(R / "world_cells.csv", usecols=["country"]).country == "HUN"]
h = h.assign(ratio=(h.S_E + h.S_W) / (h.N_E + h.N_W)).sort_values(["ratio", "cell_y", "cell_x"]).reset_index(drop=True)
rows = []
for place, q in enumerate((0.25, 0.5, 0.75), 1):
    want = h.loc[round(q * (len(h) - 1))]
    y, x = int(want.cell_y), int(want.cell_x)
    b = read("building", y, x, 0)
    d = lib["measure"](*lib["wkb_coords"](b.geometry.tolist(), 3)).join(b)
    d = lib["cut_cells"](d, (x, y, x + 1, y + 1))
    roads = read("segment", y, x, 0.01, f"and subtype = 'road' and class in {tuple(lib['OVERTURE_ROADS'])}")
    near = lib["road_cells"](roads).query("cell_y == @y and cell_x == @x")
    house = lib["join_road"](d[d.heading.notna()], near)
    house = house[house.area <= lib["HOUSE"]]
    got = (house.open_dir + "_" + house.road_dir.fillna("X")).value_counts().reindex(C, fill_value=0)
    if (got != want[C].astype(int)).any():
        sys.exit(f"区画 {y},{x} の棟数が world_counts.csv と違う")
    d = d.join(house[["open_dir", "road_dir"]])
    block = [np.floor((d[k] * CELL - v) * lib["BLOCKS"]).astype(int) for k, v in (("lat", y), ("lon", x))]
    by, bx = d[d.open_dir.notna()].groupby(block).size().idxmax()
    south, west = (y + by / lib["BLOCKS"]) / CELL, (x + bx / lib["BLOCKS"]) / CELL
    at = {"place": place, "cell_y": y, "cell_x": x, "south": round(south, 3), "west": round(west, 3)}
    for r in d[(block[0] == by) & (block[1] == bx)].itertuples():
        rows.append(at | {"kind": "building", "open_dir": r.open_dir, "road_dir": r.road_dir, "lon_lat": text(lib["wkb_coords"]([r.geometry], 3)[0])})
    for g in near.geometry:
        xy = lib["wkb_coords"]([g], 2)[0]
        if (xy.max(0) >= (west, south)).all() and (xy.min(0) <= (west + 0.005, south + 0.005)).all():
            rows.append(at | {"kind": "road", "lon_lat": text(xy)})
    print(place, y, x, f"南北比{want.ratio:.2f}倍 {len(house)}棟が公開表と一致", at, flush=True)
pd.DataFrame(rows).to_csv(R / "hungary_outlines.csv", index=False)
