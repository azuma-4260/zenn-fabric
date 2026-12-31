"""Fabric と同じ範囲・同じ版を手元のPCで測り、「1棟1行」の表と区画ごとの棟数を書き出す。
Fabric の出力は使わない。元のファイルは公開元から直接読む。

uv run --with numpy --with pandas --with pyarrow --with scipy --with pmtiles python fabric/tools/local_run.py gsi 出力フォルダ
Overture を使う場合は `gsi` を `overture` に替える。範囲を変える場合は、出力フォルダの後に西,南,東,北を渡す。
Overture の版を変える場合は、範囲の後に版を渡す。渡さなければ、公開した集計表と同じ版を使う。
"""
import io
import runpy
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

lib = runpy.run_path(str(Path(__file__).parents[1] / "minami_lib.Notebook/notebook-content.py"))
GSI = "https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles"
kind, out = sys.argv[1], Path(sys.argv[2])
bbox = sys.argv[3] if len(sys.argv) > 3 else "133.45,34.00,134.45,34.60"
RELEASE = sys.argv[4] if len(sys.argv) > 4 else pd.read_csv(Path(__file__).parents[1] / "results/overture/world_group.csv").version[0]
cells = lib["box_cells"](bbox)
W, S, E, N = (float(v) for v in bbox.split(","))
out.mkdir(parents=True, exist_ok=True)
got = [0]


def fetch(url, a, n):
    for i in range(6):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"Range": f"bytes={a}-{a + n - 1}"}), timeout=60).read()
            if len(b) == n:
                got[0] += n
                return b
        except OSError:
            time.sleep(2 ** i)
    raise RuntimeError(url)


class Remote(io.RawIOBase):
    """範囲を指定して読む、離れた場所のファイル"""

    def __init__(self, url):
        self.url, self.at = url, 0
        self.size = int(urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60).headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, n, how=0):
        self.at = [0, self.at, self.size][how] + n
        return self.at

    def read(self, n=-1):
        n = min(self.size - self.at, n if n >= 0 else self.size)
        b = fetch(self.url, self.at, n) if n else b""
        self.at += n
        return b


def footer(url):
    p = out / "footer" / url.rsplit("/", 1)[1]
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        f = Remote(url)
        n = int.from_bytes(fetch(url, f.size - 8, 4), "little")
        p.write_bytes(b"PAR1" + fetch(url, f.size - 8 - n, n + 8))
    return pq.read_metadata(p)


def overture(theme, typ, cols, pad):
    """範囲に重なる行グループだけを読む"""
    urls = [f.replace("Files/overture_release", lib["OVERTURE"]) for f in lib["overture_files"](RELEASE, theme, typ)]

    def one(u):
        m, parts = footer(u), []
        for i in range(m.num_row_groups):
            g = m.row_group(i)
            s = {g.column(j).path_in_schema: g.column(j).statistics for j in range(g.num_columns) if g.column(j).path_in_schema.startswith("bbox.")}
            if s["bbox.xmax"].max >= W - pad and s["bbox.xmin"].min <= E + pad and s["bbox.ymax"].max >= S - pad and s["bbox.ymin"].min <= N + pad:
                parts.append(i)
        if not parts:
            return None
        t = pq.ParquetFile(Remote(u), metadata=m).read_row_groups(parts, columns=cols + ["bbox"])
        b = pa.compute.struct_field
        k = [b(t["bbox"], c).to_numpy() for c in ("xmin", "xmax", "ymin", "ymax")]
        return t.filter((k[1] >= W - pad) & (k[0] <= E + pad) & (k[3] >= S - pad) & (k[2] <= N + pad)).to_pandas()

    with ThreadPoolExecutor(8) as p:
        return pd.concat([d for d in p.map(one, urls) if d is not None], ignore_index=True)


def gsi_blobs():
    r = urllib.request.urlopen(urllib.request.Request(GSI, method="HEAD"), timeout=60)
    print("版", r.headers["ETag"])
    from pmtiles.tile import deserialize_directory, deserialize_header
    h = deserialize_header(fetch(GSI, 0, 16384)[:127])
    root = deserialize_directory(fetch(GSI, h["root_offset"], h["root_length"]))
    n = 65536
    ty = lambda la: (1 - np.arcsinh(np.tan(np.radians(la))) / np.pi) / 2 * n
    T = [(x, y) for x in range(int((W + 180) / 360 * n) - 1, int((E + 180) / 360 * n) + 2) for y in range(int(ty(N)) - 1, int(ty(S)) + 2)]
    ids = np.array([e.tile_id for e in root])
    tid = lib["zxy_id"]([t[0] for t in T], [t[1] for t in T])
    leaf = {i: {e.tile_id: e for e in deserialize_directory(fetch(GSI, h["leaf_directory_offset"] + root[i].offset, root[i].length))}
            for i in np.unique(np.searchsorted(ids, tid, "right") - 1)}
    J = [(leaf[i][t], x, y) for t, i, (x, y) in zip(tid.tolist(), np.searchsorted(ids, tid, "right") - 1, T) if t in leaf[i]]
    if not J:
        sys.exit("この範囲には国土地理院のタイルが無い")
    J.sort(key=lambda j: j[0].offset)
    # 隣り合うタイルをまとめて取り、サーバーへの要求を減らす
    G = [[J[0]]]
    for j in J[1:]:
        a = G[-1]
        if j[0].offset + j[0].length - a[0][0].offset < 8 << 20 and j[0].offset - (a[-1][0].offset + a[-1][0].length) < 1 << 18:
            a.append(j)
        else:
            G.append([j])

    def one(a):
        o = a[0][0].offset
        b = fetch(GSI, h["tile_data_offset"] + o, a[-1][0].offset + a[-1][0].length - o)
        return [(b[e.offset - o:e.offset - o + e.length], x, y) for e, x, y in a]

    with ThreadPoolExecutor(4) as p:
        return [t for a in p.map(one, G) for t in a]


t0 = time.time()
if kind == "overture":
    b = overture("buildings", "building", ["geometry", "sources"], 0)
    m = lib["measure_overture"](b[[s[0]["dataset"] == "OpenStreetMap" for s in b.sources]], cells)
    r = overture("transportation", "segment", ["geometry", "subtype", "class", "sources"], 0.01)
    r = lib["road_cells"](r[(r.subtype == "road") & r["class"].isin(lib["OVERTURE_ROADS"]) & [s[0]["dataset"] == "OpenStreetMap" for s in r.sources]].reset_index(drop=True))
else:
    m, r = lib["measure_gsi"](gsi_blobs(), cells)
t1 = time.time()
q = m[m.heading.notna()]
R = dict(list(r.groupby(["cell_y", "cell_x"])))
d = pd.concat([lib["join_road"](g, R.get(k, r[:0])) for k, g in q.groupby(["cell_y", "cell_x"])], ignore_index=True)
d.to_parquet(out / f"building_{kind}.parquet")
m[m.heading.isna()].groupby(["cell_y", "cell_x"])[["n_all", "n_house", "n_lost"]].sum().reset_index().to_csv(out / f"cell_{kind}.csv", index=False)
print(kind, "棟", len(d), "建物", m[["n_all", "n_house", "n_lost"]].sum().to_dict(), "道なし", int(d.road_dir.isna().sum()),
      f"取得と測定 {t1 - t0:.0f}秒 道の結び付け {time.time() - t1:.0f}秒 取得量 {got[0] / 1e6:.0f}MB")
