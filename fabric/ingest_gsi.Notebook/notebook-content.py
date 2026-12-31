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

# 国土地理院のベクトルタイル(PMTiles)を取り込み、建物を測る。
# 元のファイルは16.9GBある。必要な範囲の縮尺16のタイルだけを、約32MBのかたまりに分けてレイクハウスに置く。同じ版のかたまりがすでにあれば取り直さない。

# PARAMETERS CELL ********************

region = "kagawa"
bbox = "133.45,34.00,134.45,34.60"  # 西,南,東,北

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

import os
from concurrent.futures import ThreadPoolExecutor
from pyspark.sql import functions as F

URL = "https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles"
CHUNK = 32 << 20
SAME = 4  # 国土地理院のサーバーに同時につなぐ数


def fetch(a, n):
    for i in range(5):
        try:
            q = urllib.request.Request(URL, headers={"Range": f"bytes={a}-{a + n - 1}"})
            b = urllib.request.urlopen(q, timeout=120).read()
            if len(b) == n:
                return b
        except OSError:
            pass
        time.sleep(2 ** i)
    raise RuntimeError(f"{a} から {n} バイトを取れない")


r = urllib.request.urlopen(urllib.request.Request(URL, method="HEAD"), timeout=60)
version = r.headers["ETag"].strip('"')
h = struct.unpack("<8Q", fetch(8, 64))  # 目次の位置と長さ
root = pm_dir(fetch(h[0], h[1]))
leaf = fetch(h[4], h[5])
z0, z1 = int(zxy_id(0, 0)), int(zxy_id(0, 0)) + 4 ** Z
ids, run, size, off = root
last = np.concatenate([ids[1:], [np.iinfo(np.int64).max]])
D = [pm_dir(leaf[off[i]:off[i] + size[i]]) for i in np.flatnonzero((run == 0) & (last > z0) & (ids < z1))]
ids, run, size, off = (np.concatenate(x) for x in zip(*D))
k = (ids >= z0) & (ids < z1) & (run == 1)
ids, size, off = ids[k], size[k], off[k]
print(version, "縮尺16のタイル", len(ids), round(size.sum() / 1e9, 2), "GB")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

x0, y0, x1, y1 = box_cells(bbox)
n = 1 << Z
lon = np.arange(n + 1) / n * 360 - 180
lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * np.arange(n + 1) / n))))
if bbox:
    # 範囲の端の区画にかかるタイルも入れ、1枚ずつ広げる
    ix = np.flatnonzero((lon[1:] >= x0 / CELL) & (lon[:-1] <= x1 / CELL))
    iy = np.flatnonzero((lat[:-1] >= y0 / CELL) & (lat[1:] <= y1 / CELL))
    gx, gy = np.meshgrid(np.arange(ix[0] - 1, ix[-1] + 2), np.arange(iy[0] - 1, iy[-1] + 2))
    tile = pd.DataFrame({"x": gx.ravel(), "y": gy.ravel()})
    tile["id"] = zxy_id(tile.x, tile.y)
    e = pd.DataFrame({"id": ids, "size": size, "off": off}).merge(tile, on="id")
else:
    e = pd.DataFrame({"id": ids, "size": size, "off": off})
    e["x"], e["y"] = id_xy(e.id)
if len(e) == 0:
    none = spark.createDataFrame([], MEASURED)
    save(none, "stg_building", "gsi", version)  # 初めての実行でも、次のノートブックが読む表を作っておく
    log_run("ingest_gsi", version, tiles=0)
    stop_if_empty(none, "gsi")
e["chunk"] = e["off"] // CHUNK
whole = pd.DataFrame({"chunk": off // CHUNK, "a": off, "b": off + size}).groupby("chunk").agg(a=("a", "min"), b=("b", "max"))
e = e.join(whole, on="chunk")
folder = f"Files/gsi/{version}/z16"
os.makedirs(f"/lakehouse/default/{folder}", exist_ok=True)


def land(c):
    p = f"/lakehouse/default/{folder}/{c.Index:05d}.bin"
    m = int(c.b - c.a)
    if os.path.exists(p) and os.path.getsize(p) == m:
        return 0
    with open(p, "wb") as f:
        f.write(fetch(h[6] + int(c.a), m))
    return m


need = whole.loc[sorted(e.chunk.unique())]
with ThreadPoolExecutor(SAME) as pool:
    got = sum(pool.map(land, need.itertuples()))
t_land = time.time() - T0
print("タイル", len(e), "かたまり", len(need), "新しく取った量", round(got / 1e6), "MB", round(t_land), "秒")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

cells = box_cells(bbox)
index = spark.createDataFrame(e.assign(at=e["off"] - e["a"])[["chunk", "at", "size", "x", "y"]]) \
    .groupBy("chunk").agg(F.collect_list(F.struct("at", "size", "x", "y")).alias("tiles"))
files = spark.createDataFrame([(int(c), f"{folder}/{c:05d}.bin") for c in need.index], "chunk long, path string")
SCHEMA = MEASURED + ", geometry binary"


def work(it):
    for d in it:
        for c in d.itertuples():
            m, r = measure_gsi([(c.content[t["at"]:t["at"] + t["size"]], t["x"], t["y"]) for t in c.tiles], cells)
            yield pd.concat([m, r], ignore_index=True).reindex(columns=[s.split()[0] for s in SCHEMA.split(", ")])


raw = spark.read.format("binaryFile").load([f"{folder}/{c:05d}.bin" for c in need.index]) \
    .withColumn("chunk", F.regexp_extract("path", r"(\d+)\.bin$", 1).cast("long")).select("chunk", "content")
spark.conf.set("spark.sql.execution.arrow.maxRecordsPerBatch", 1)
out = raw.join(F.broadcast(index), "chunk").repartition(min(len(need), 256), "chunk").mapInPandas(work, SCHEMA)
stage = f"Files/stage/gsi/{region}"
out.write.mode("overwrite").parquet(stage)
spark.conf.unset("spark.sql.execution.arrow.maxRecordsPerBatch")
s = spark.read.parquet(stage)
save(s.where("geometry is null").drop("geometry"), "stg_building", "gsi", version)
save(s.where("geometry is not null").select("cell_y", "cell_x", "geometry"), "stg_road", "gsi", version)
notebookutils.fs.rm(stage, True)
log_run("ingest_gsi", version, tiles=len(e), landed_bytes=got, landed_seconds=round(t_land))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
