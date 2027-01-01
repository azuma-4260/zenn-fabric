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

# CELL ********************

import numpy as np
import pandas as pd
import pyarrow as pa
from scipy.spatial import cKDTree

KY = 110950.0          # 緯度1度の長さ(m)
KX = 111320.0          # 赤道での経度1度の長さ(m)
CELL = 20              # 1度を20に割る = 0.05度の区画
AREA = (40.0, 1000.0)  # 測る面積の範囲(m2)。集計では300m2までを使い、基地の比較だけ1000m2まで使う
FILL = (0.65, 0.93)    # 外側の長方形を埋める割合
MIN_SHIFT = 0.15       # 長方形の中心と建物の重心のずれ(m)。これより小さければ欠けの向きは決めない
ROAD_MAX = 25.0        # 建物の中心から道までの距離の上限(m)
DIRS = np.array(["E", "N", "W", "S"])


def direction(deg):
    """東を0度とする反時計回りの角度を、45度ずつの4方位にする。NaN は None"""
    deg = np.asarray(deg, dtype=float)
    ok = np.isfinite(deg)
    i = np.floor((np.where(ok, deg, 0.0) + 45.0) / 90.0).astype(int) % 4
    return np.where(ok, DIRS[i], None)


def notch_batch(P):
    """P は (棟, 頂点, 2) の閉じた輪郭(m)。元の輪郭の辺(長さ1m以上)に沿った最小長方形で、
    面積、埋める割合、欠けた側の角度、長方形の中心を返す。閉じた輪郭が6点未満は角度を NaN にする"""
    x, y = P[..., 0], P[..., 1]
    k = x[:, :-1] * y[:, 1:] - x[:, 1:] * y[:, :-1]
    a = k.sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        cx = ((x[:, :-1] + x[:, 1:]) * k).sum(1) / (3 * a)
        cy = ((y[:, :-1] + y[:, 1:]) * k).sum(1) / (3 * a)
        area = np.abs(a) / 2
        dx, dy = np.diff(x, axis=1), np.diff(y, axis=1)
        L = np.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        s = ux[:, :, None] * x[:, None, :] + uy[:, :, None] * y[:, None, :]
        t = ux[:, :, None] * y[:, None, :] - uy[:, :, None] * x[:, None, :]
        s0, s1, t0, t1 = s.min(2), s.max(2), t.min(2), t.max(2)
        R = np.where(L < 1, np.inf, (s1 - s0) * (t1 - t0))
        # 面積が同じ長方形が2つあるとき、計算誤差で選ぶ辺が変わらないように、先の辺を選ぶ
        i = np.argmax(R <= R.min(1, keepdims=True) + 1e-6, axis=1)
        j = np.arange(len(P))
        sc, tc = (s0 + s1)[j, i] / 2, (t0 + t1)[j, i] / 2
        rx, ry = sc * ux[j, i] - tc * uy[j, i], sc * uy[j, i] + tc * ux[j, i]
        ex, ey = rx - cx, ry - cy
        fill = area / R[j, i]
        ok = (area >= AREA[0]) & (area <= AREA[1]) & (fill >= FILL[0]) & (fill <= FILL[1])
        ok &= (np.hypot(ex, ey) >= MIN_SHIFT) & (P.shape[1] >= 6)
        heading = np.where(ok, np.degrees(np.arctan2(ey, ex)), np.nan)
        # 建物の位置は長方形の中心にする。重心や頂点の平均は、欠けの位置によって南北にずれ、最寄りの道の選ばれ方を偏らせる
        ok = np.isfinite(rx) & np.isfinite(ry)
        rx, ry = np.where(ok, rx, cx), np.where(ok, ry, cy)
    return area, fill, heading, rx, ry


def wkb_coords(col, kind):
    """WKB の列から座標を取り出す。kind=3 は Polygon の外側の輪郭、2 は LineString。
    全部の座標をつないだ (点, 2) の配列と、1行ごとの点の数を返す。違う種類の図形は0点にする"""
    arr = pa.array(col, pa.binary())
    off = np.frombuffer(arr.buffers()[1], np.int32)[: len(arr) + 1].astype(np.int64)
    data = np.frombuffer(arr.buffers()[2], np.uint8)
    start, size = off[:-1], np.diff(off)
    u32 = lambda at: data[at[:, None] + np.arange(4)].copy().view("<u4")[:, 0].astype(np.int64)
    head = 13 if kind == 3 else 9
    n = np.zeros(len(arr), dtype=np.int64)
    i = np.flatnonzero(size > head)
    i = i[(data[start[i]] == 1) & (u32(start[i] + 1) == kind)]
    n[i] = u32(start[i] + head - 4)
    nb = n * 16
    at = np.repeat(start + head - np.concatenate([[0], np.cumsum(nb)[:-1]]), nb) + np.arange(nb.sum())
    return data[at].view("<f8").reshape(-1, 2), n


def measure(xy, n):
    """閉じた輪郭(経度・緯度)を測る。xy は全部の輪郭の点をつないだもの、n は輪郭ごとの点の数。1輪郭1行"""
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    out = np.full((len(n), 5), np.nan)
    for m in np.unique(n):
        if m < 4:
            continue
        g = np.flatnonzero(n == m)
        for c in np.array_split(g, len(g) * m * m // 20_000_000 + 1):
            P = xy[start[c][:, None] + np.arange(m)]
            o = P[:, :1, :]
            K = np.stack([KX * np.cos(np.radians(o[..., 1])), np.full(o.shape[:2], KY)], axis=-1)
            area, fill, h, rx, ry = notch_batch((P - o) * K)
            out[c] = np.stack([area, fill, h, o[:, 0, 0] + rx / K[:, 0, 0], o[:, 0, 1] + ry / KY], axis=1)
    return pd.DataFrame(out, columns=["area", "fill", "heading", "lon", "lat"])


def cell_of(deg):
    return np.floor(np.asarray(deg) * CELL).astype("int32")


def road_angle(lon, lat, xy, n):
    """建物の中心から、一番近い道の一番近い点への角度と距離(m)。25m以内に道が無ければ NaN。
    xy と n は道の線の座標(wkb_coords の戻り値)"""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    ang, dist = np.full(len(lon), np.nan), np.full(len(lon), np.nan)
    line = np.repeat(np.arange(len(n)), n)
    if len(lon) == 0 or len(line) < 2:
        return ang, dist
    o = np.floor([lon.min() * CELL, lat.min() * CELL]) / CELL
    K = np.array([KX * np.cos(np.radians(o[1])), KY])
    p, q = (np.column_stack([lon, lat]) - o) * K, (xy - o) * K
    e = (line[:-1] == line[1:]) & (q[:-1] != q[1:]).any(1)
    a, v = q[:-1][e], (q[1:] - q[:-1])[e]
    lo, hi = p.min(0) - ROAD_MAX, p.max(0) + ROAD_MAX
    near = ((np.maximum(a, a + v) >= lo) & (np.minimum(a, a + v) <= hi)).all(1)
    a, v = a[near], v[near]
    if len(a) == 0:
        return ang, dist
    # 線を20m以下の間隔の点に置き換えて候補を拾い、候補の線だけ正確な距離を計算する
    k = np.ceil(np.hypot(v[:, 0], v[:, 1]) / 20).astype(int) + 1
    s = np.repeat(np.arange(len(a)), k)
    f = (np.arange(k.sum()) - np.repeat(np.cumsum(k) - k, k)) / np.repeat(k - 1, k)
    hit = cKDTree(a[s] + f[:, None] * v[s]).query_ball_point(p, ROAD_MAX + 10.01)
    m = np.fromiter(map(len, hit), int, len(hit))
    if m.sum() == 0:
        return ang, dist
    b, s = np.repeat(np.arange(len(p)), m), s[np.concatenate([h for h in hit if h]).astype(int)]
    u = np.clip(((p[b] - a[s]) * v[s]).sum(1) / (v[s] ** 2).sum(1), 0, 1)
    r = a[s] + u[:, None] * v[s] - p[b]
    d = np.hypot(r[:, 0], r[:, 1])
    j = np.lexsort((s, d, b))
    j = j[np.concatenate([[True], b[j][1:] != b[j][:-1]])]
    j = j[d[j] <= ROAD_MAX]
    dist[b[j]] = d[j]
    ang[b[j]] = np.where(d[j] > 0.01, np.degrees(np.arctan2(r[j, 1], r[j, 0])), np.nan)
    return ang, dist

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# 国土地理院のベクトルタイル(PMTiles)を、標準で入っているライブラリだけで読む
import gzip
import struct

Z = 16
EDGE = 80  # タイルの外側の余白(4096分の80)。ここまで届いた輪郭は切れているとみなす
GSI_ROADS = [2701, 2702, 2703]  # 道路の通常部、雪覆い、橋・高架


def varints(b):
    """つながった可変長整数を全部ほどく"""
    a = np.frombuffer(b, np.uint8)
    end = np.flatnonzero(a < 128)
    if len(end) == 0:
        return np.zeros(0, np.int64), end
    first = np.concatenate([[0], end[:-1] + 1])
    shift = 7 * (np.arange(len(a)) - np.repeat(first, end - first + 1))
    return np.add.reduceat((a & 127).astype(np.int64) << shift, first), end


def pb(b):
    """protobuf の1段分を (番号, 値) の並びで返す。値は整数か bytes"""
    i, n = 0, len(b)

    def num(i):
        v = s = 0
        while True:
            c = b[i]
            v |= (c & 127) << s
            i += 1
            if c < 128:
                return v, i
            s += 7

    while i < n:
        k, i = num(i)
        t = k & 7
        if t == 0:
            v, i = num(i)
        elif t == 2:
            m, i = num(i)
            v, i = b[i:i + m], i + m
        else:
            m = 8 if t == 1 else 4
            v, i = b[i:i + m], i + m
        yield k >> 3, v


def mvt_layer(tile, name):
    """ベクトルタイルから1つの層を読む。線や輪郭ごとに、種類コードと座標(タイル内の整数)を返す。
    輪郭は外側だけを、終点を始点に戻して返す"""
    empty = np.zeros((0, 2), np.int64), np.zeros(0, np.int64), np.zeros(0, np.int64)
    for no, L in pb(tile):
        if no != 3:
            continue
        F, keys, vals, nm = [], [], [], None
        for k, v in pb(L):
            if k == 1:
                nm = v.decode()
                if nm != name:
                    break
            elif k == 2:
                F.append(v)
            elif k == 3:
                keys.append(v)
            elif k == 4:
                vals.append(next((x for j, x in pb(v) if j in (4, 5)), None))
            elif k == 5 and v != 4096:
                raise ValueError(f"extent {v}")
        if nm != name or not F:
            continue
        kc = keys.index(b"vt_code")
        geo, code, typ = [], [], []
        for f in F:
            d = dict(pb(f))
            tg = varints(d.get(2, b""))[0].tolist()
            code.append(next((vals[tg[i + 1]] for i in range(0, len(tg), 2) if tg[i] == kc), -1))
            geo.append(d.get(4, b""))
            typ.append(d.get(3, 0))
        v, end = varints(b"".join(geo))
        size = np.cumsum([len(g) for g in geo])
        stop = np.searchsorted(end, size)
        ptr = np.concatenate([[0], stop[:-1]])
        code, typ = np.array(code), np.array(typ)
        zz = (v >> 1) ^ -(v & 1)
        cur, act = np.zeros((len(F), 2), np.int64), np.flatnonzero((typ >= 2) & (ptr < stop))
        XY, N, C = [], [], []
        while len(act):
            # 1周で、まだ残っている地物の線や輪郭を1本ずつ進める
            p = ptr[act]
            assert (v[p] == 9).all() and (v[p + 3] & 7 == 2).all()
            k = v[p + 3] >> 3
            head = np.repeat(np.cumsum(k + 1) - k - 1, k + 1)
            j = np.arange((k + 1).sum()) - head
            at = np.repeat(p, k + 1) + np.where(j == 0, 1, 2 + 2 * j)
            d = np.column_stack([zz[at], zz[at + 1]])
            f = np.cumsum(k + 1) - k - 1
            d[f] += cur[act]
            c = np.cumsum(d, axis=0)
            c -= np.repeat(np.concatenate([[[0, 0]], c[f[1:] - 1]]), k + 1, axis=0)
            cur[act] = c[f + k]
            poly = typ[act] == 3
            ptr[act] = p + 4 + 2 * k + poly
            XY.append((c, k + 1, poly))
            C.append(code[act])
            act = act[ptr[act] < stop[act]]
        xs, ns, cs = [], [], []
        for (c, m, poly), q in zip(XY, C):
            f = np.cumsum(m) - m
            if poly.any():
                # 輪郭を閉じる
                m2 = m + poly
                g = np.repeat(np.cumsum(m2) - m2, m2)
                o = np.arange(m2.sum()) - g
                idx = np.repeat(f, m2) + np.where(o == np.repeat(m, m2), 0, o)
                c, m, f = c[idx], m2, np.cumsum(m2) - m2
                w = np.zeros(len(c), np.int64)
                w[:-1] = c[:-1, 0] * c[1:, 1] - c[1:, 0] * c[:-1, 1]
                w[f + m - 1] = 0
                keep = ~poly | (np.add.reduceat(w, f) > 0)
                c, m, q = c[np.repeat(keep, m)], m[keep], q[keep]
            xs.append(c), ns.append(m), cs.append(q)
        return np.concatenate(xs), np.concatenate(ns), np.concatenate(cs)
    return empty


def tile_lonlat(xy, x, y):
    n = 2.0 ** Z
    lon = (x + xy[:, 0] / 4096) / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + xy[:, 1] / 4096) / n))))
    return np.column_stack([lon, lat])


def lonlat_tile(lon, lat):
    n = 2.0 ** Z
    lat = np.radians(np.asarray(lat, float))
    return np.floor((np.asarray(lon, float) + 180) / 360 * n).astype(int), np.floor((1 - np.arcsinh(np.tan(lat)) / np.pi) / 2 * n).astype(int)


def gsi_tile(blob, x, y):
    """1タイルの建物(1輪郭1行)と道(線の座標)を返す。
    whole は、切れておらず、中心がこのタイルの中にあること。lost は、切れた残りの中心がこのタイルの中にあること"""
    tile = gzip.decompress(blob)
    c, n, code = mvt_layer(tile, "BldA")
    if len(n):
        f = np.cumsum(n) - n
        cut = (np.minimum.reduceat(c, f).min(1) <= -EDGE) | (np.maximum.reduceat(c, f).max(1) >= 4096 + EDGE)
        b = measure(tile_lonlat(c, x, y), n)
        tx, ty = lonlat_tile(b.lon.fillna(0), b.lat.fillna(0))
        here = (tx == x) & (ty == y)
        b["code"], b["whole"], b["lost"] = code, here & ~cut, here & cut
        # 下見は、タイルの境目に触れた輪郭を捨てていた
        b["pilot"] = (np.minimum.reduceat(c, f).min(1) > 0) & (np.maximum.reduceat(c, f).max(1) < 4096)
    else:
        b = None
    c, n, code = mvt_layer(tile, "RdCL")
    keep = np.isin(code, GSI_ROADS)
    return b, tile_lonlat(c[np.repeat(keep, n)], x, y), n[keep]


def line_wkb(xy, n):
    e = np.cumsum(n)
    raw = xy.astype("<f8").tobytes()
    return [struct.pack("<BII", 1, 2, k) + raw[16 * (j - k):16 * j] for j, k in zip(e.tolist(), n.tolist())]


def zxy_id(x, y, z=Z):
    """PMTiles のタイル番号(ヒルベルト曲線の順)"""
    x, y = np.array(x, np.int64), np.array(y, np.int64)
    d, s = np.zeros_like(x), 1 << (z - 1)
    while s:
        rx, ry = ((x & s) > 0).astype(np.int64), ((y & s) > 0).astype(np.int64)
        d += s * s * ((3 * rx) ^ ry)
        flip = (ry == 0) & (rx == 1)
        x, y = np.where(flip, s - 1 - (x & (s - 1)), x & (s - 1)), np.where(flip, s - 1 - (y & (s - 1)), y & (s - 1))
        x, y = np.where(ry == 0, y, x), np.where(ry == 0, x, y)
        s >>= 1
    return d + ((1 << 2 * z) - 1) // 3


def id_xy(i, z=Z):
    """zxy_id の逆"""
    t = np.array(i, np.int64) - ((1 << 2 * z) - 1) // 3
    x, y = np.zeros_like(t), np.zeros_like(t)
    s = 1
    while s < 1 << z:
        rx = 1 & (t // 2)
        ry = 1 & (t ^ rx)
        f = (ry == 0) & (rx == 1)
        x, y = np.where(f, s - 1 - x, x), np.where(f, s - 1 - y, y)
        x, y = np.where(ry == 0, y, x), np.where(ry == 0, x, y)
        x, y, t, s = x + s * rx, y + s * ry, t // 4, s * 2
    return x, y


def pm_dir(b):
    """PMTiles の目次1つを (番号, 続く枚数, 長さ, 位置) の配列にする"""
    v = varints(gzip.decompress(b))[0]
    n = int(v[0])
    ids, run, size, off = np.cumsum(v[1:n + 1]), v[n + 1:2 * n + 1], v[2 * n + 1:3 * n + 1], v[3 * n + 1:4 * n + 1].copy()
    for i in np.flatnonzero(off == 0):
        off[i] = off[i - 1] + size[i - 1]
    return ids, run, size, off - 1


def fetch_part(url, etag, a, n):
    """url の a バイト目から n バイトを取る。初めに見た ETag と違えば、ファイルが別の版に替わったとみて、取り直さずに止める"""
    for i in range(5):
        try:
            q = urllib.request.Request(url, headers={"Range": f"bytes={a}-{a + n - 1}"})
            with urllib.request.urlopen(q, timeout=120) as r:
                if r.headers["ETag"] != etag:
                    raise RuntimeError(f"取り込みの途中で地図の版が {etag} から {r.headers['ETag']} に替わった。初めから動かし直す")
                b = r.read(n + 1)
            if len(b) == n:
                return b
        except OSError:
            pass
        time.sleep(2 ** i)
    raise RuntimeError(f"{a} から {n} バイトを取れない")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import re
import urllib.request

OVERTURE = "https://overturemapswestus2.blob.core.windows.net/release"
OVERTURE_ROADS = ["residential", "unclassified", "living_street", "tertiary", "secondary", "primary"]


def overture_files(release, theme, kind):
    """ショートカットの中のファイル名の一覧。
    Overture の置き場は階層つき(ADLS Gen2)なので、Blob 型のショートカットでフォルダを開くと、中に自分自身が見えて
    Spark が一覧をたどり終えられない。名前は公開の置き場から取り、中身はショートカットから読む"""
    u = f"{OVERTURE}?restype=container&comp=list&maxresults=5000&prefix={release}/theme={theme}/type={kind}/"
    t = urllib.request.urlopen(u, timeout=60).read().decode()
    assert "<NextMarker>" not in t, "一覧が1回で終わらない"
    f = re.findall(r"<Name>([^<]+\.parquet)</Name>", t)
    assert f, f"{release} が見つからない。公開は最長60日なので、新しい版を指定する"
    return [f"Files/overture_release/{n}" for n in f]

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# 1かたまりの表を受け取って表を返す関数。Fabric では Spark が分担して呼び、手元の照合では直接呼ぶ
HOUSE = 300.0       # 集計に使う建物の面積の上限(m2)
BLOCKS = 10         # 区画の1辺を10に分けたまとまり(約500m)。95%区間の計算に使う
MEASURED = "cell_y int, cell_x int, lon double, lat double, area double, fill double, heading double, n_all long, n_house long, n_lost long"
BUILDING = "cell_y int, cell_x int, lon double, lat double, area double, fill double, heading double, open_dir string, road_deg double, road_m double, road_dir string"


def box_cells(bbox):
    """"西,南,東,北" を、区画の番号の範囲 (x0, y0, x1, y1) にする。x1 と y1 は含まない。空なら全世界"""
    if not bbox:
        return -180 * CELL, -90 * CELL, 180 * CELL, 90 * CELL
    w, s, e, n = (float(v) for v in bbox.split(","))
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError(f"bbox は 西,南,東,北 の順に書く: {bbox}")
    return tuple(round(v * CELL) for v in (w, s, e, n))


def cut_cells(d, cells):
    d = d[d.lon.notna()].copy()
    d["cell_y"], d["cell_x"] = cell_of(d.lat), cell_of(d.lon)
    x0, y0, x1, y1 = cells
    return d[(d.cell_x >= x0) & (d.cell_x < x1) & (d.cell_y >= y0) & (d.cell_y < y1)]


def pack(d, whole=None, lost=None, big_from=np.inf):
    """欠けのある建物は1棟1行、それ以外は区画ごとの棟数だけにする。
    big_from を渡すと、その面積(m2)以上の建物は、欠けが無くても1棟1行で残す。四角い建物では heading が空になる"""
    cols = [c.split()[0] for c in MEASURED.split(", ")]
    whole = np.ones(len(d), bool) if whole is None else whole
    lost = np.zeros(len(d), bool) if lost is None else lost
    n = pd.DataFrame({"cell_y": d.cell_y, "cell_x": d.cell_x, "n_all": whole, "n_lost": lost,
                      "n_house": whole & (d.area >= AREA[0]) & (d.area <= HOUSE)})
    n = n.groupby(["cell_y", "cell_x"], as_index=False).sum()
    q = d[whole & (d.heading.notna() | (d.area >= big_from))]
    out = pd.concat([q, n], ignore_index=True).reindex(columns=cols)
    for c in ("n_all", "n_house", "n_lost"):
        out[c] = out[c].astype("Int64")
    return out


def measure_overture(d, cells, big_from=np.inf):
    """geometry(WKB)の表 → 測った表"""
    return pack(cut_cells(measure(*wkb_coords(d.geometry.tolist(), 3)), cells), big_from=big_from)


def measure_gsi(blobs, cells, big_from=np.inf):
    """(タイルの中身, x, y) の並び → 測った表と、道の表(区画ごと)"""
    B, R = [], []
    for blob, x, y in blobs:
        b, xy, n = gsi_tile(blob, x, y)
        if b is not None:
            B.append(b)
        if len(n):
            R.append((xy, n))
    empty = pd.DataFrame(columns=["lon", "lat", "area", "fill", "heading", "whole", "lost"])
    b = cut_cells(pd.concat(B, ignore_index=True) if B else empty, cells)
    r = pd.DataFrame({"geometry": [w for xy, n in R for w in line_wkb(xy, n)]})
    return pack(b, b.whole.to_numpy(bool), b.lost.to_numpy(bool), big_from), road_cells(r)


def road_cells(r):
    """道の線を、近く(0.001度以内)を通る区画すべてに配る"""
    if len(r) == 0:
        return pd.DataFrame({"cell_y": pd.Series(dtype="int32"), "cell_x": pd.Series(dtype="int32"), "geometry": pd.Series(dtype=object)})
    xy, n = wkb_coords(r.geometry.tolist(), 2)
    g = r.geometry.to_numpy()[n > 0]
    f = (np.cumsum(n) - n)[n > 0]
    a, b = cell_of(np.minimum.reduceat(xy, f) - 0.001), cell_of(np.maximum.reduceat(xy, f) + 0.001)
    nx, ny = b[:, 0] - a[:, 0] + 1, b[:, 1] - a[:, 1] + 1
    k = nx * ny
    i = np.repeat(np.arange(len(g)), k)
    j = np.arange(k.sum()) - np.repeat(np.cumsum(k) - k, k)
    return pd.DataFrame({"cell_y": a[i, 1] + j // nx[i], "cell_x": a[i, 0] + j % nx[i], "geometry": g[i]}).astype({"cell_y": "int32", "cell_x": "int32"})


def join_road_or_none(b, r):
    """道だけがあって建物が無い区画では、何も返さない"""
    if len(b) == 0:
        return pd.DataFrame(columns=[c.split()[0] for c in BUILDING.split(", ")])
    return join_road(b, r)


def join_road(b, r):
    """1区画分の、欠けのある建物と道 → 1棟1行の表"""
    b = b.copy()
    b["road_deg"], b["road_m"] = road_angle(b.lon, b.lat, *wkb_coords(r.geometry.tolist(), 2)) if len(r) else (np.nan, np.nan)
    b["open_dir"], b["road_dir"] = direction(b.heading), direction(b.road_deg)
    return b[[c.split()[0] for c in BUILDING.split(", ")]]

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# 棟数から比と95%区間を出す
MIN_NS = 400  # 南か北に開いた建物がこれより少ない区画は、場所どうしの比較に使わない
# 名前: (分子の開いた側, 分母の開いた側, 道の方角)。X は25m以内に道が無い建物
RATIOS = {
    "ns_all": ("S", "N", "ENWSX"), "ew_all": ("E", "W", "ENWSX"),
    "ns_side": ("S", "N", "EW"), "ew_side": ("E", "W", "NS"),
    "ns_n": ("S", "N", "N"), "ns_e": ("S", "N", "E"), "ns_s": ("S", "N", "S"), "ns_w": ("S", "N", "W"),
}
COUNTS = [f"{o}_{r}" for o in "ENWS" for r in "ENWSX"]  # 開いた側_道の方角


def _pick(w, name):
    a, b, roads = RATIOS[name]
    return w[[f"{a}_{r}" for r in roads]].sum(axis=1).to_numpy(float), w[[f"{b}_{r}" for r in roads]].sum(axis=1).to_numpy(float)


def block_counts(d):
    """1棟1行の表 → 区画とまとまりごとの棟数。Fabric では同じことを Spark で行う"""
    d = d[d.area <= HOUSE]
    by = np.floor((d.lat * CELL - d.cell_y) * BLOCKS).clip(0, BLOCKS - 1).astype(int)
    bx = np.floor((d.lon * CELL - d.cell_x) * BLOCKS).clip(0, BLOCKS - 1).astype(int)
    k = d.open_dir + "_" + d.road_dir.fillna("X")
    w = pd.crosstab([d.cell_y, d.cell_x, (by * BLOCKS + bx).rename("block")], k)
    return w.reindex(columns=COUNTS, fill_value=0).reset_index()


def cell_stats(w):
    """区画ごとの比、95%区間、道が北の家と南の家で平均した南北比と道の力。区間は、まとまりごとのばらつきから出す"""
    g, keys = pd.factorize(pd.MultiIndex.from_frame(w[["cell_y", "cell_x"]]))
    m = len(keys)
    add = lambda v: np.bincount(g, v, m)
    out = pd.DataFrame({"cell_y": [k[0] for k in keys], "cell_x": [k[1] for k in keys]})
    out[COUNTS] = np.column_stack([add(w[c]) for c in COUNTS]).astype("int64")
    part = {}

    def put(name, est, dev, used):
        blocks = add(used.astype(float))
        var = np.where(blocks >= 2, blocks / (blocks - 1) * add(dev ** 2), np.nan)
        out[name], out[name + "_lo"], out[name + "_hi"] = (np.exp(est + z * np.sqrt(var)) if z else np.exp(est) for z in (0, -1.96, 1.96))

    with np.errstate(divide="ignore", invalid="ignore"):
        for name in RATIOS:
            a, b = _pick(w, name)
            A, B = add(a), add(b)
            ok = (A > 0) & (B > 0)
            est = np.where(ok, np.log(A / B), np.nan)
            dev = np.where(ok[g], a / A[g] - b / B[g], 0)
            part[name] = est, dev, a + b > 0
            out[name + "_n"] = (A + B).astype("int64")
            put(name, est, dev, a + b > 0)
        (en, dn, un), (es, ds, us) = part["ns_n"], part["ns_s"]
        put("sun", (en + es) / 2, (dn + ds) / 2, un | us)
        put("street", (es - en) / 2, (ds - dn) / 2, un | us)
    return out.replace([np.inf, -np.inf], np.nan)


def group_stats(c, times=2000, seed=1):
    """区画の表をひとまとめにした比。95%区間は、区画を単位に選び直して出す"""
    T = {n: np.column_stack(_pick(c, n)) for n in RATIOS}
    draw = {}
    if len(c) > 1:
        # 選んだ回数の表は(回, 区画)の大きさで、全世界では約21GBになる。約160MBずつ作って足す。乱数の順は、一度に作るときと同じ
        rng, p, t = np.random.default_rng(seed), np.full(len(c), 1 / len(c)), np.hstack(list(T.values()))
        step = max(1, 20_000_000 // len(c))
        w = np.concatenate([rng.multinomial(len(c), p, size=min(step, times - i)) @ t for i in range(0, times, step)])
        draw = {n: w[:, 2 * i:2 * i + 2] for i, n in enumerate(T)}
    rows, logs = [], {}
    with np.errstate(divide="ignore", invalid="ignore"):
        for n, t in T.items():
            s = t.sum(0)
            logs[n] = np.log(s[0] / s[1]) if s.all() else np.nan, np.log(draw[n][:, 0] / draw[n][:, 1]) if draw else None, int(s.sum())
        n, s = logs["ns_n"], logs["ns_s"]
        for k, f in (("sun", 1), ("street", -1)):
            logs[k] = (s[0] + f * n[0]) / 2, (s[1] + f * n[1]) / 2 if draw else None, n[2] + s[2]
    for k, (e, d, m) in logs.items():
        lo, hi = (np.nan, np.nan) if d is None or np.isnan(e) else np.exp(np.nanquantile(d, [0.025, 0.975]))
        v = c[k].dropna() if k in c else pd.Series(dtype=float)
        rows.append({"name": k, "cells": len(c), "n": m, "ratio": np.exp(e), "lo": lo, "hi": hi, "median": v.median(), "cells_over_1": int((v > 1).sum()), "cells_with_ratio": len(v)})
    return pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)


def group_stats_counts(c, pairs, times=2000, seed=1):
    """区画ごとの(分子, 分母)の配列から、group_stats と同じ形の表を出す。道の方角を使わない全体集計に使う"""
    m_cells = len(c)
    arrs = {k: (np.asarray(a, float), np.asarray(b, float)) for k, (a, b) in pairs.items()}
    draws = {k: np.empty(times) for k in arrs}
    if m_cells > 1:
        rng = np.random.default_rng(seed)
        with np.errstate(divide="ignore", invalid="ignore"):
            for i in range(times):
                idx = rng.integers(0, m_cells, size=m_cells)
                for k, (a, b) in arrs.items():
                    draws[k][i] = np.log(a[idx].sum() / b[idx].sum())
    rows = []
    with np.errstate(divide="ignore", invalid="ignore"):
        for k, (a, b) in arrs.items():
            sa, sb = a.sum(), b.sum()
            e = np.log(sa / sb) if sa and sb else np.nan
            lo, hi = (np.nan, np.nan) if m_cells <= 1 or np.isnan(e) else np.exp(np.nanquantile(draws[k], [0.025, 0.975]))
            v = c[k].dropna() if k in c else pd.Series(dtype=float)
            rows.append({"name": k, "cells": m_cells, "n": int(sa + sb), "ratio": np.exp(e), "lo": lo, "hi": hi, "median": v.median(), "cells_over_1": int((v > 1).sum()), "cells_with_ratio": len(v)})
    return pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)


PLACE = ["cells", "houses_ns", "notched", *(k + end for k in ("ns_all", "ns_side", "ew_side", "sun") for end in ("", "_lo", "_hi", "_median")),
         *(k + end for k in ("street_ns", "street_ew") for end in ("", "_lo", "_hi")), "to_road", "from_road"]


def street_pull(c, times=2000, seed=1):
    """道の側に開く力を、南北に開いた家と東西に開いた家から別々に出す。区間は区画を選び直して出す"""
    s, at, out = c[COUNTS].to_numpy(float), {k: i for i, k in enumerate(COUNTS)}, {}
    w = np.random.default_rng(seed).multinomial(len(c), np.full(len(c), 1 / len(c)), size=times) @ s if len(c) > 1 else None
    for name, used in {"street_ns": ("S_S", "N_S", "N_N", "S_N"), "street_ew": ("E_E", "W_E", "W_W", "E_W")}.items():
        a, b, p, q = (at[k] for k in used)
        f = lambda t: np.sqrt(t[..., a] * t[..., p] / (t[..., b] * t[..., q]))
        t = s.sum(0)
        if t[[a, b, p, q]].all():
            out[name] = f(t)
            if w is not None:
                with np.errstate(divide="ignore", invalid="ignore"):
                    out[name + "_lo"], out[name + "_hi"] = np.nanquantile(f(w), [0.025, 0.975])
    return out


def place_stats(c):
    """区画の表を1つの国や緯度の帯にまとめた1行。cell_stats の列がある表を渡す"""
    c = c.sort_values(["cell_y", "cell_x"])  # 行の並びが変わっても、選び直す区画が変わらないようにする
    g, t = group_stats(c).set_index("name"), c[COUNTS].sum()
    r = {"cells": len(c), "houses_ns": int(c.ns_all_n.sum()), "notched": c.notched.median()} | street_pull(c)
    for k in ("ns_all", "ns_side", "ew_side", "sun"):
        r |= {k: g.ratio[k], k + "_lo": g.lo[k], k + "_hi": g.hi[k], k + "_median": g["median"][k]}
    known = t[[k for k in COUNTS if k[-1] != "X"]].sum()
    for k, sides in (("to_road", ("E_E", "N_N", "W_W", "S_S")), ("from_road", ("E_W", "W_E", "N_S", "S_N"))):
        r[k] = t[list(sides)].sum() / known if known else np.nan
    return pd.DataFrame([r]).reindex(columns=PLACE).replace([np.inf, -np.inf], np.nan)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

COUNTRIES = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/f1890d9f152c896d250a77557a5751a93d494776/geojson/ne_10m_admin_0_countries_jpn.geojson"


def in_ring(x, y, ring):
    """点が輪の中にあるか(半直線が辺をまたぐ回数)"""
    a, b = ring[:-1], ring[1:]
    r = np.zeros(len(x), bool)
    for i in range(0, len(x), 2000):
        px, py = x[i:i + 2000, None], y[i:i + 2000, None]
        up = (a[:, 1] > py) != (b[:, 1] > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (b[:, 0] - a[:, 0]) * (py - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0]
        r[i:i + 2000] = (up & (px < at)).sum(1) % 2 == 1
    return r


def country_of(lon, lat, geojson):
    """国の符号、日本語の名前、大陸。海の上に出た点は、国境や海岸線の一番近い頂点の国にする"""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    hit = np.full(len(lon), -1)
    V, I, P = [], [], []
    for i, f in enumerate(geojson["features"]):
        g = f["geometry"]
        P.append([f["properties"][k] for k in ("ADM0_A3", "NAME_JA", "CONTINENT")])
        for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            rings = [np.array(r, float)[:, :2] for r in poly]
            o = rings[0]
            k = np.flatnonzero((hit < 0) & (lon >= o[:, 0].min()) & (lon <= o[:, 0].max()) & (lat >= o[:, 1].min()) & (lat <= o[:, 1].max()))
            if len(k):
                inside = np.logical_xor.reduce([in_ring(lon[k], lat[k], r) for r in rings])
                hit[k[inside]] = i
            V.append(o)
            I.append(np.full(len(o), i))
    k = np.flatnonzero(hit < 0)
    if len(k):
        ball = lambda x, y: np.column_stack([np.cos(np.radians(y)) * np.cos(np.radians(x)), np.cos(np.radians(y)) * np.sin(np.radians(x)), np.sin(np.radians(y))])
        v = np.concatenate(V)
        hit[k] = np.concatenate(I)[cKDTree(ball(v[:, 0], v[:, 1])).query(ball(lon[k], lat[k]))[1]]
    return pd.DataFrame([P[i] for i in hit], columns=["country", "country_ja", "continent"])


def lat_band(lat):
    """赤道からの角度を5度ごとに区切る。N35 は北緯35度以上40度未満"""
    b = np.floor(np.abs(lat) / 5).astype(int) * 5
    return np.where(np.asarray(lat) >= 0, "N", "S") + pd.Series(b).map("{:02d}".format).to_numpy()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

GUESS = [10, 100, 300, 1000]  # 見る軒数


def north_guess(d, times=1000):
    """1区画の開いた方角から n 軒を選び、平均した方角を「南」と答える。45度以内で当たる割合を返す。
    n が違っても同じ並べ替えの先頭から取るので、同じ家を2回選ばない"""
    y, x = int(d.cell_y.iloc[0]), int(d.cell_x.iloc[0])
    h = np.sort(d.heading.to_numpy())  # 行の並びが変わっても、選ばれる家が変わらないようにする
    rng = np.random.default_rng([1, y + 90 * CELL, x + 180 * CELL])
    v = np.column_stack([np.cos(np.radians(h)), np.sin(np.radians(h))])
    ns = [n for n in GUESS if n <= len(h)]
    hit = np.zeros((len(ns), 2))
    for _ in range(times if ns else 0):
        s = np.cumsum(v[rng.permutation(len(h))[:ns[-1]]], axis=0)[np.array(ns) - 1]
        # 45度以内 = 南北の成分が東西の成分より大きい
        hit[:, 0] += -s[:, 1] >= np.abs(s[:, 0])
        hit[:, 1] += s[:, 1] >= np.abs(s[:, 0])
    p = dict(zip(ns, hit / times))
    sunny = 0 if y >= 0 else 1
    return pd.DataFrame([{"cell_y": y, "cell_x": x, "houses": len(h), "n": n, "south": p[n][0] if n in p else np.nan, "sunny": p[n][sunny] if n in p else np.nan} for n in GUESS])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# 追加検証(基地と自衛隊の施設、外国人の多い地域)で使う関数
US = "米軍|米海軍|米空軍|米国|在日米軍|キャンプ|Camp|Yokota|嘉手納|普天間|牧港|トリイ通信|奥間|辺野古|ホワイト・ビーチ|横田基地|三沢飛行場|厚木海軍|横須賀海軍"
SDF = "自衛隊|駐屯地|分屯|JGSDF|JASDF|JMSDF"
NOT_BASE = "返還|旧|演習場|射爆撃場|射撃場|訓練|官舎"
AROUND = 1500.0  # 「外」とみなす距離(m)


def base_kind(names):
    """施設の名前から、米軍(us)、自衛隊(sdf)、どちらでもない(other)に分ける"""
    n = pd.Series(names, dtype=object).fillna("").astype(str)
    sdf = n.str.contains(SDF)
    k = np.where(sdf, "sdf", np.where(n.str.contains(US), "us", "other"))
    return np.where(n.str.contains(NOT_BASE), "other", k)


def place(lon, lat, bases):
    """建物が施設の中か外かを決める。bases は (番号, 種類, 輪郭の並び)。1つの施設の輪郭は、外側が複数でも穴があってもよい。
    中: 種類が1つだけの施設の内側。shared: 米軍と自衛隊の両方の内側。外: どの軍事施設の中でもなく、米軍か自衛隊の輪郭から1.5km以内"""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    o = np.array([lon.mean(), lat.mean()])
    K = np.array([KX * np.cos(np.radians(o[1])), KY])
    p = (np.column_stack([lon, lat]) - o) * K
    base, where = np.full(len(p), -1), np.full(len(p), None, dtype=object)
    held = {k: np.zeros(len(p), bool) for k in ("us", "sdf", "other")}
    pts, owner = [], []
    for i, kind, rings in bases:
        R = [(np.asarray(r, float) - o) * K for r in rings]
        inside = np.logical_xor.reduce([in_ring(p[:, 0], p[:, 1], r) for r in R])
        held[kind] |= inside
        if kind == "other":
            continue
        base[inside & (base < 0)] = i
        for r in R:
            v = np.diff(r, axis=0)
            m = np.ceil(np.hypot(v[:, 0], v[:, 1]) / 25).astype(int).clip(1)
            j = np.repeat(np.arange(len(v)), m)
            q = r[j] + ((np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m)) / np.repeat(m, m))[:, None] * v[j]
            pts.append(q)
            owner.append(np.full(len(q), i))
    if pts:
        d, j = cKDTree(np.concatenate(pts)).query(p, distance_upper_bound=AROUND)
        out = np.isfinite(d) & ~(held["us"] | held["sdf"] | held["other"])
        base[out] = np.concatenate(owner)[j[out]]
        where[out] = "out"
    where[held["us"] ^ held["sdf"]] = "in"
    where[held["us"] & held["sdf"]] = "shared"
    return base, where


def wkb_rings(b):
    """Polygon か MultiPolygon の WKB から輪郭を全部取り出す"""
    at = 0

    def u32():
        nonlocal at
        at += 4
        return int.from_bytes(b[at - 4:at], "little")

    def poly():
        nonlocal at
        at += 5
        out = []
        for _ in range(u32()):
            n = u32()
            out.append(np.frombuffer(b, "<f8", 2 * n, at).reshape(-1, 2))
            at += 16 * n
        return out

    kind = int.from_bytes(b[1:5], "little")
    if kind == 3:
        return poly()
    if kind != 6:
        return []
    at = 5
    return [r for _ in range(u32()) for r in poly()]


def mesh_code(lon, lat):
    """500m升目(2分の1地域メッシュ)の番号"""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    a, b = lat * 1.5, lon - 100
    p, u = np.floor(a), np.floor(b)
    a, b = (a - p) * 8, (b - u) * 8
    q, v = np.floor(a), np.floor(b)
    a, b = (a - q) * 10, (b - v) * 10
    r, w = np.floor(a), np.floor(b)
    s, x = np.floor((a - r) * 2), np.floor((b - w) * 2)
    return (((((p * 100 + u) * 10 + q) * 10 + v) * 10 + r) * 10 + w).astype(np.int64) * 10 + (s * 2 + x + 1).astype(np.int64)


def boot_ratio(a, b, times=2000, seed=1):
    """まとまりごとの分子と分母から、合計の比と95%区間"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.sum() == 0 or b.sum() == 0:
        return np.nan, np.nan, np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.random.default_rng(seed).multinomial(len(a), np.full(len(a), 1 / len(a)), size=times)
        d = (w @ a) / (w @ b)
    return a.sum() / b.sum(), *np.nanquantile(d[np.isfinite(d)], [0.025, 0.975])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Fabric の中だけで使う関数。region と bbox は呼び出す側のノートブックで決める
import json
import os
import time

T0 = time.time()
EXPORT = "/lakehouse/default/Files/export"

def read_bytes():
    """このセッションで Spark がこれまでに読んだ量"""
    s = spark.sparkContext._jsc.sc().statusStore().executorList(False)
    return int(sum(s.apply(i).totalInputBytes() for i in range(s.size())))


R0 = read_bytes() if "spark" in globals() else 0  # パイプラインではセッションを共有するので、始まりの値を引く


def log_run(step, version, **more):
    row = [(region, step, version, bbox, float(time.time() - T0), read_bytes() - R0, json.dumps(more, ensure_ascii=False))]
    spark.createDataFrame(row, "region string, step string, version string, bbox string, seconds double, read_bytes long, detail string") \
        .withColumn("at", F.current_timestamp()).write.mode("append").saveAsTable("run_log")
    print(row)


def save(df, table, source, version, **stamp):
    """同じ範囲・同じ地図の行だけを入れ替える。何度動かしても同じ結果になる"""
    from delta.tables import DeltaTable
    stamp = {"region": region, "source": source, "version": version} | stamp
    df = df.select(*[F.lit(v).cast("int" if k == "min_ns" else "string").alias(k) for k, v in stamp.items()], "*")
    w = df.write.format("delta").partitionBy("region", "source").mode("overwrite")
    # 前の実行が途中で失敗すると、名前だけで中身の無い表が残る。Delta の表として読めるときだけ、一部を入れ替える
    if DeltaTable.isDeltaTable(spark, f"Tables/{table}"):
        w = w.option("replaceWhere", f"region = '{region}' AND source = '{source}'").option("mergeSchema", "true")
    w.save(f"Tables/{table}")


def version_of(source, *tables):
    """この範囲と地図の行が、どの版の地図のものか。取り込みが途中で失敗すると、表ごとに版が違うことがある。そのときは止める"""
    rows = {t: spark.table(t).where(f"region = '{region}' AND source = '{source}'").select("version").first() for t in tables}
    versions = {t: r["version"] for t, r in rows.items() if r is not None}  # 道が1本も無い範囲では、道の表が空になる
    if len(set(versions.values())) != 1:
        raise ValueError(f"表ごとに地図の版が違う。取り込みから動かし直す: {versions}")
    return versions[tables[0]]


def run_of(source, *tables):
    """この範囲と地図の結果が、どの実行のものか。地図の版、min_ns、join_roads が建物の表を作った時刻で見分ける。
    tables の中に別の実行の結果が混ざっていれば止める。印を付ける前に作った行では、min_ns と built が None になる。
    計算に使う表より先に呼ぶ。後に呼ぶと、その間に表が入れ替わったとき、古い値に新しい印が付く"""
    runs = {}
    for t in tables:
        r = spark.table(t).where(f"region = '{region}' AND source = '{source}'").select("version", "min_ns", "built").first()
        if r is None:
            raise ValueError(f"{t} に {region} の {source} の結果が無い")
        runs[t] = r.asDict()
    run = runs[tables[0]]
    if any(r != run for r in runs.values()):
        raise ValueError(f"別の実行の結果が混ざっている。join_roads と aggregate を続けて動かし直す: {runs}")
    return {"source": source} | run


def export(df, table, run):
    """公開する表のもとになる CSV を書く。取り忘れや動かし忘れを summarize.py が見つけられるように、どの実行の結果かを前の列に付ける。
    書き終えてから名前を付け替えるので、途中で失敗しても、書きかけの CSV は残らない"""
    os.makedirs(EXPORT, exist_ok=True)
    df = df.reset_index(drop=True)
    pd.concat([pd.DataFrame({"region": region} | run, index=df.index), df], axis=1).to_csv(f"{EXPORT}/writing.tmp", index=False)
    os.replace(f"{EXPORT}/writing.tmp", f"{EXPORT}/{region}_{run['source']}_{table}.csv")


def stop_if_empty(source):
    """取り込んだ建物が1棟も無ければ、ここでノートブックを終える。
    国土地理院の地図は日本にしか無いので、海外の範囲では0棟になる。同じ名前の前の結果を消して正常に終わり、次の地図へ進ませる。
    Overture は全世界にあるので、0棟なら範囲の間違いとみて失敗させる"""
    if not spark.table("stg_building").where(f"region = '{region}' AND source = '{source}'").isEmpty():
        return
    if source != "gsi":
        raise ValueError(f"この範囲に建物が無い: {region} {bbox}")
    from delta.tables import DeltaTable
    for t in ("stg_building", "stg_road", "building", "cell_stats", "group_stats", "roof_stats"):
        if DeltaTable.isDeltaTable(spark, f"Tables/{t}"):
            DeltaTable.forPath(spark, f"Tables/{t}").delete(f"region = '{region}' AND source = '{source}'")
    for k in ("cells", "group", "roofs"):
        p = f"{EXPORT}/{region}_{source}_{k}.csv"
        if os.path.exists(p):
            os.remove(p)
    end = f"国土地理院の地図には、この範囲の建物が無いので省いた: {region} {bbox}"
    print(end)
    notebookutils.notebook.exit(end)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
