"""国土地理院のタイルの境目で切れて落ちる建物の割合を、切れていない OpenStreetMap の輪郭から見積もる。
中心がある縮尺16のタイルから、外側の余白(約10m)を越えてはみ出す建物を「落ちる」とみなす。ingest_gsi が数えない条件と同じ。
範囲は香川県を囲む四角。1,000㎡以上の棟数と面積が、公開した kagawa_roofs.csv と一致することも確かめる。
uv run --with numpy --with pandas --with pyarrow --with scipy --with duckdb --with pytz python idea/plan/check/roof_cut.py
"""
import runpy
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[3] / "fabric"
lib = runpy.run_path(str(ROOT / "minami_lib.Notebook/notebook-content.py"))
VERSION = pd.read_csv(ROOT / "results/overture/world_group.csv").version[0]
BBOX = "133.45,34.00,134.45,34.60"
w, s, e, n = BBOX.split(",")
near = f"bbox.xmin <= {e} and bbox.xmax >= {w} and bbox.ymin <= {n} and bbox.ymax >= {s}"
db = duckdb.connect()
db.sql("install httpfs; load httpfs; install spatial; load spatial; set threads=16")
files = [f for f, in db.sql(f"select assets.azure.href from 'https://stac.overturemaps.org/{VERSION}/collections.parquet' where collection = 'building' and {near}").fetchall()]
b = db.sql(f"select ST_AsWKB(geometry)::blob as g from read_parquet({files}) where {near} and sources[1].dataset = 'OpenStreetMap'").df()
xy, k = lib["wkb_coords"]([bytes(g) for g in b.g], 3)
d = lib["measure"](xy, k)

ok = k > 0
first = (np.cumsum(k) - k)[ok]
at = np.column_stack([(xy[:, 0] + 180) / 360, (1 - np.arcsinh(np.tan(np.radians(xy[:, 1]))) / np.pi) / 2]) * 2.0 ** lib["Z"]
lo, hi = (np.full((len(d), 2), np.nan) for _ in range(2))
lo[ok], hi[ok] = np.minimum.reduceat(at, first), np.maximum.reduceat(at, first)
tile = np.column_stack(lib["lonlat_tile"](d.lon.fillna(0), d.lat.fillna(0)))
edge = lib["EDGE"] / 4096
d["cut"] = ((lo <= tile - edge) | (hi >= tile + 1 + edge)).any(1)
d = lib["cut_cells"](d, lib["box_cells"](BBOX))

big = d[d.area >= 1000]
want = pd.read_csv(ROOT / "results/overture/kagawa_roofs.csv").set_index(["cell_y", "cell_x"]).sort_index()
got = big.groupby(["cell_y", "cell_x"]).area.agg(["size", "sum"])
assert got.index.equals(want.index) and (got["size"] == want.buildings).all() and np.allclose(got["sum"], want.area, rtol=1e-6), "kagawa_roofs.csv と違う"
top = big[(big.cell_y == 690) & (big.cell_x == 2674) & big.cut]
print(f"全体 {len(d):,}棟のうち落ちるのは {d.cut.mean():.1%}")
print(f"1,000㎡以上 {len(big):,}棟のうち落ちるのは {big.cut.mean():.1%}、面積では {big.area[big.cut].sum() / big.area.sum():.1%}")
print(f"水島の区画(北緯34.50度、東経133.70度)で落ちるのは {len(top)}棟、{top.area.sum() / 1e4:.1f}万㎡")
