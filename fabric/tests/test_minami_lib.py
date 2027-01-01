"""測り方の本体を、別の実装(下見の notch.py と shapely)と突き合わせる。
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with pytest pytest fabric/tests"""
import math
import runpy
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely
import shapely.affinity

ROOT = Path(__file__).parents[2]
lib = runpy.run_path(str(ROOT / "fabric/minami_lib.Notebook/notebook-content.py"))
sys.path.insert(0, str(ROOT / "idea/peek2"))
import notch  # noqa: E402

KX, KY = 111320, 110950


def houses(n, seed):
    """L字やコの字を回して、世界のいろいろな場所に置く"""
    r = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        w, h, a, b = r.uniform(6, 20), r.uniform(6, 20), r.uniform(1, 5), r.uniform(1, 5)
        p = np.array([(0, 0), (w, 0), (w, h - b), (w - a, h - b), (w - a, h), (0, h), (0, 0)])
        if r.random() < 0.3:
            p = np.array([(0, 0), (w, 0), (w, h), (w * 0.7, h), (w * 0.7, h - b), (w * 0.3, h - b), (w * 0.3, h), (0, h), (0, 0)])
        t = r.uniform(0, 2 * math.pi)
        p = p @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]])
        lon, lat = r.uniform(-179, 179), r.uniform(-60, 70)
        out.append([(lon + x / (KX * math.cos(math.radians(lat))), lat + y / KY) for x, y in p.tolist()])
        out[-1][-1] = out[-1][0]
    return out


def measure(rings):
    wkb = [shapely.to_wkb(shapely.Polygon(g)) for g in rings]
    return lib["measure"](*lib["wkb_coords"](wkb, 3))


def test_notch_matches_pilot():
    G = houses(5000, 1)
    d = measure(G)
    seen = 0
    for i, g in enumerate(G):
        k = KX * math.cos(math.radians(g[0][1]))
        want = notch.notch([((x - g[0][0]) * k, (y - g[0][1]) * KY) for x, y in g])
        got = d.heading[i] if d.area[i] <= 300 else math.nan
        assert (want is None) == math.isnan(got)
        if want is not None:
            seen += 1
            assert abs((got - want + 180) % 360 - 180) < 1e-3
    assert seen > 2000


@pytest.mark.parametrize("cut,want", [("SE", None), ("S", "S"), ("N", "N"), ("E", "E"), ("W", "W")])
def test_open_side(cut, want):
    """南の辺の真ん中がへこんだコの字は「南」。角が欠けたL字は境目なので None 以外の隣り合う方角になる"""
    u = [(0, 0), (4, 0), (4, 4), (8, 4), (8, 0), (12, 0), (12, 10), (0, 10), (0, 0)]
    turn = {"S": 0, "E": 90, "N": 180, "W": 270}
    if cut in turn:
        p = shapely.affinity.rotate(shapely.Polygon(u), turn[cut], origin=(0, 0))
    else:
        p = shapely.Polygon([(0, 0), (8, 0), (8, 4), (12, 4), (12, 10), (0, 10), (0, 0)])
    k = KX * math.cos(math.radians(35))
    d = measure([[(139 + x / k, 35 + y / KY) for x, y in p.exterior.coords]])
    got = lib["direction"](d.heading)[0]
    assert got == want if want else got in ("S", "E")


def test_direction_edges():
    assert lib["direction"]([-45, 45, 135, -135, 180, -180, math.nan]).tolist() == ["E", "N", "W", "S", "W", "W", None]


def test_other_geometry_is_skipped():
    P = shapely.Polygon([(0, 0), (1, 0), (1, 1), (0, 0)])
    col = [shapely.to_wkb(g) for g in (shapely.Point(0, 0), P, shapely.MultiPolygon([P]), P)]
    xy, n = lib["wkb_coords"](col, 3)
    assert n.tolist() == [0, 4, 0, 4] and len(xy) == 8


def test_nearest_road_matches_shapely():
    r = np.random.default_rng(3)
    lon, lat = 139.7 + r.uniform(0, 0.01, 3000), 35.7 + r.uniform(0, 0.01, 3000)
    lines = [np.cumsum(np.vstack([[139.7 + r.uniform(0, 0.01), 35.7 + r.uniform(0, 0.01)], r.normal(0, 4e-4, (r.integers(1, 6), 2))]), axis=0) for _ in range(150)]
    ang, dist = lib["road_angle"](lon, lat, *lib["wkb_coords"]([shapely.to_wkb(shapely.LineString(l)) for l in lines], 2))
    o = np.array([139.7, 35.7])
    K = np.array([KX * math.cos(math.radians(35.7)), KY])
    L = shapely.MultiLineString([(l - o) * K for l in lines])
    P = shapely.points((np.column_stack([lon, lat]) - o) * K)
    want = shapely.distance(P, L)
    assert np.array_equal(np.isnan(dist), want > 25) and 500 < np.isfinite(dist).sum() < 2900
    ok = want <= 25
    assert np.allclose(dist[ok], want[ok], atol=1e-6)
    end = shapely.get_coordinates(P[ok]) + dist[ok, None] * np.column_stack([np.cos(np.radians(ang[ok])), np.sin(np.radians(ang[ok]))])
    assert shapely.distance(shapely.points(end), L).max() < 1e-6


def test_tile_number_round_trip():
    r = np.random.default_rng(5)
    x, y = r.integers(0, 65536, 2000), r.integers(0, 65536, 2000)
    assert [a.tolist() for a in lib["id_xy"](lib["zxy_id"](x, y))] == [x.tolist(), y.tolist()]


def test_road_reaches_neighbour_cells():
    """区画の境目のすぐ東を通る道は、西の区画の家からも見える"""
    import pandas as pd
    road = shapely.to_wkb(shapely.LineString([(139.05005, 35.01), (139.05005, 35.02)]))
    r = lib["road_cells"](pd.DataFrame({"geometry": [road]}))
    assert sorted(r.cell_x) == [2780, 2781] and set(r.cell_y) == {700}


def town(seed, cells=60, south=1.5, pull=1.4, lump=0.0):
    """道が北の家と南の家で平均した南北比 south と道の力 pull が分かっている町を作る。lump は、同じ向きの家が固まる強さ"""
    import pandas as pd
    r = np.random.default_rng(seed)
    n = cells * 1500
    cy, cx, b = np.repeat(np.arange(700, 700 + cells), 1500), np.full(n, 2780), r.integers(0, 100, n)
    road = r.choice(list("ENWS"), n)
    push = np.exp(r.normal(0, lump, (cells, 100)))[cy - 700, b] if lump else 1
    w = {"S": south * push * np.where(road == "S", pull, 1), "N": np.where(road == "N", pull, 1.0), "E": np.where(road == "E", pull, 1.0), "W": np.where(road == "W", pull, 1.0)}
    P = np.column_stack([w[k] * np.ones(n) for k in "SNEW"])
    o = np.array(list("SNEW"))[(r.random((n, 1)) > np.cumsum(P / P.sum(1, keepdims=True), axis=1)).sum(1).clip(0, 3)]
    return pd.DataFrame({"cell_y": cy, "cell_x": cx, "lat": (cy + (b // 10 + 0.5) / 10) / 20, "lon": (cx + (b % 10 + 0.5) / 10) / 20, "area": 100.0, "open_dir": o, "road_dir": road})


def test_known_forces_are_recovered():
    c = lib["cell_stats"](lib["block_counts"](town(1)))
    g = lib["group_stats"](c).set_index("name")
    assert abs(g.ratio["sun"] - 1.5) < 0.06 and abs(g.ratio["street"] - 1.4) < 0.06 and abs(g.ratio["ew_all"] - 1) < 0.04
    assert c[lib["COUNTS"]].to_numpy().sum() == 60 * 1500


@pytest.mark.parametrize("lump", [0.0, 0.5])
def test_interval_covers_truth(lump):
    """同じ向きの家が固まっていても、95%区間がおおむね95%の割合で正しい値を含む"""
    hit = tot = 0
    for s in range(6):
        d = town(10 + s, 100, 1.0, 1.0, lump)
        c = lib["cell_stats"](lib["block_counts"](d))
        # 固まりの強さがあるときの真の比は、大量に作って求める
        true = 1.0 if not lump else TRUE.setdefault(lump, _true(lump))
        hit += ((c.ns_all_lo <= true) & (c.ns_all_hi >= true)).sum()
        tot += len(c)
    assert 0.92 < hit / tot < 0.98, hit / tot


TRUE = {}


def _true(lump):
    p = np.exp(np.random.default_rng(0).normal(0, lump, 2_000_000))
    return (p / (p + 3)).mean() / (1 / (p + 3)).mean()


def test_zero_counts_give_no_ratio():
    d = town(2, 1).query("open_dir != 'N'")
    c = lib["cell_stats"](lib["block_counts"](d))
    assert math.isnan(c.ns_all[0]) and math.isnan(c.sun[0]) and c.ns_all_n[0] > 0 and c.ew_all[0] > 0


@pytest.mark.parametrize("none", ["N", "S"])
def test_zero_counts_give_no_ratio_in_totals(none):
    """北か南に開いた家が1棟も無い国では、まとめの表の比が inf や0ではなく空欄になる"""
    c = lib["cell_stats"](lib["block_counts"](town(2, 3).query("open_dir != @none")))
    s, n = lib["_pick"](c, "ns_all")
    for g in (lib["group_stats"](c), lib["group_stats_counts"](c, {"ns_all": (s, n)})):
        g = g.set_index("name")
        assert g.n["ns_all"] > 0 and g.loc["ns_all", ["ratio", "lo", "hi"]].isna().all()
        assert not np.isinf(g.select_dtypes("number").to_numpy()).any()
        assert "sun" not in g.index or g.loc["sun", ["ratio", "lo", "hi"]].isna().all()


def test_bases_drop_one_is_blank_outside():
    """施設を1つずつ抜いた範囲は中だけで出す。周りでは inf ではなく空欄になる"""
    import pandas as pd
    nb = (ROOT / "fabric/bases.Notebook/notebook-content.py").read_text()
    cell = nb[nb.index("def pick(d, roads):"):nb.index('t = r[r.open_dir.isin(["S", "N"])]')]
    r = pd.DataFrame([(kind, name, pl, b, True, o, "E", n) for kind in ("us", "sdf") for pl in ("in", "out") for b, name in enumerate("ABC") for o, n in (("S", 10 + b), ("N", 8))],
                     columns=["kind", "name", "place", "block", "house", "open_dir", "road_dir", "n"])
    ns = dict(lib) | {"r": r}
    exec(cell, ns)
    t = pd.DataFrame(ns["rows"]).query("roads == 'all'").set_index("place")
    assert np.allclose(t.loc["in", "drop_one_min"], 21 / 16) and np.allclose(t.loc["in", "drop_one_max"], 23 / 16)
    assert t.loc["out", ["drop_one_min", "drop_one_max"]].isna().all(axis=None)


def guess(heading, y=700):
    import pandas as pd
    return lib["north_guess"](pd.DataFrame({"cell_y": y, "cell_x": 2780, "heading": heading})).set_index("n")


def test_north_guess():
    r = np.random.default_rng(4)
    even = guess(r.uniform(-180, 180, 5000))
    assert abs(even.south[10] - 0.25) < 0.06          # 偏りが無ければ、でたらめと同じ
    south = guess(np.concatenate([np.full(700, -90.0), r.uniform(-180, 180, 1300)]))
    assert south.south[1000] == 1 and south.south[10] < south.south[100]
    down_under = guess(np.concatenate([np.full(700, 90.0), r.uniform(-180, 180, 1300)]), y=-700)
    assert down_under.south[1000] == 0 and down_under.sunny[1000] == 1
    few = guess(r.uniform(-180, 180, 150))
    assert few.south.notna().tolist() == [True, True, False, False]


def test_place_matches_shapely():
    r = np.random.default_rng(6)
    lon, lat = 139 + r.uniform(0, 0.08, 4000), 35 + r.uniform(0, 0.06, 4000)
    us = shapely.Polygon([(139.02, 35.02), (139.04, 35.02), (139.045, 35.04), (139.02, 35.035)], [[(139.03, 35.025), (139.035, 35.025), (139.035, 35.03), (139.03, 35.03)]])
    sdf = shapely.box(139.035, 35.02, 139.05, 35.03)
    other = shapely.MultiPolygon([shapely.box(139.0, 35.05, 139.01, 35.06), shapely.box(139.012, 35.03, 139.018, 35.04)])
    base, where = lib["place"](lon, lat, [(i, k, lib["wkb_rings"](shapely.to_wkb(g))) for i, (k, g) in enumerate((("us", us), ("sdf", sdf), ("other", other)))])
    P = shapely.points(lon, lat)
    a, b, c = (shapely.contains(g, P) for g in (us, sdf, other))
    assert np.array_equal(where == "in", a ^ b) and np.array_equal(where == "shared", a & b)
    o = np.array([lon.mean(), lat.mean()])
    K = np.array([KX * math.cos(math.radians(o[1])), KY])
    flat = lambda g: shapely.transform(g, lambda v: (v - o) * K)
    d = np.minimum(*(shapely.distance(flat(shapely.boundary(g)), flat(P)) for g in (us, sdf)))
    out = (d <= 1500) & ~(a | b | c)
    assert out.sum() > 500 and ((where == "out") != out).sum() <= 3   # 輪郭を点で置き換えた分のずれ
    assert set(base[where == "in"]) == {0, 1}


def test_base_names():
    assert lib["base_kind"](["航空自衛隊三沢基地", "キャンプ・コートニー", "JGSDF Camp Itazuma", "旧米軍相模総合補給廠返還地", "饗庭野演習場", None]).tolist() == ["sdf", "us", "sdf", "other", "other", "other"]
    # 除く言葉は日本語だけ。英語の Training では除かない(method.md の6節)
    assert lib["base_kind"](["Combined Arms Training Center Camp Fuji", "北部訓練場 (米軍)"]).tolist() == ["us", "other"]


def test_mesh_code_matches_pilot():
    r = np.random.default_rng(7)
    src = (ROOT / "idea/derive/foreign.py").read_text()
    ns = {}
    exec(src[src.index("def mesh("):src.index("D={")], ns)
    lon, lat = r.uniform(123, 145, 500), r.uniform(24, 45, 500)
    assert [str(v) for v in lib["mesh_code"](lon, lat)] == [ns["mesh"](a, b) for a, b in zip(lat, lon)]


@pytest.mark.parametrize("seed", [1, 2, 3, 8])
@pytest.mark.parametrize("roads_run", ["東西", "南北"])
def test_road_side_is_not_biased_by_the_notch(seed, roads_run):
    """欠けの向きと道が無関係な町では、道の力は1倍になる。
    建物の位置を頂点の平均にすると、欠けた側へ寄って見かけの力が出る(下見の失敗)。範囲は記事に書いた値"""
    r = np.random.default_rng(seed)
    k, rings = KX * math.cos(math.radians(35)), []
    turn = (lambda q: q) if roads_run == "東西" else (lambda q: q[:, ::-1])
    for i in range(12000):
        w, h, a, b = r.uniform(8, 14), r.uniform(8, 14), r.uniform(2, 5), r.uniform(2, 5)
        p = np.array([(0, 0), (w, 0), (w, h - b), (w - a, h - b), (w - a, h), (0, h), (0, 0)]) - (w / 2, h / 2)
        t = r.uniform(0, 2 * math.pi)
        p = p @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) + (i % 100 * 40, i // 100 * 30 + r.uniform(-4, 4))
        rings.append([(139 + x / k, 35 + y / KY) for x, y in turn(p).tolist()])
        rings[-1][-1] = rings[-1][0]
    d = measure(rings)
    lines = (turn(np.array([(-900.0, y * 30 + 15), (5500.0, y * 30 + 15)])) for y in range(-1, 121))
    roads = [shapely.to_wkb(shapely.LineString([(139 + x / k, 35 + y / KY) for x, y in line.tolist()])) for line in lines]
    a, b = "SN" if roads_run == "東西" else "EW"

    def force(x, y):
        rd, od = lib["direction"](lib["road_angle"](x, y, *lib["wkb_coords"](roads, 2))[0]), lib["direction"](d.heading)
        n = lambda side, road: ((od == side) & (rd == road)).sum()
        return math.sqrt(n(a, a) / n(b, a) / (n(a, b) / n(b, b)))

    corners = np.array([np.mean(g[:-1], axis=0) for g in rings])
    assert 0.97 <= round(force(d.lon, d.lat), 2) <= 1.01
    assert 1.43 <= round(force(*corners.T), 2) <= 1.49


def test_quadrilateral_under_6_points_is_skipped():
    """頂点が4つ(閉じた輪郭が5点)の台形は、埋める割合が65〜93%でも角度を出さない"""
    trap = np.array([[(0, 0), (12, 0), (10, 10), (0, 10), (0, 0)]], dtype=float)
    area, fill, heading, _, _ = lib["notch_batch"](trap)
    assert 40 <= area[0] <= 300 and 0.65 <= fill[0] <= 0.93
    assert math.isnan(heading[0])


def test_convex_pentagon_is_counted():
    """凹みの有無は条件に入れていない。角を1つ落とした五角形も、空いた側に開いた建物として数える。記事の図 0_method.png の3番目の形"""
    shape = [(0, 2.5), (8, 0), (12, 0), (12, 10), (0, 10), (0, 2.5)]
    assert shapely.Polygon(shape).equals(shapely.Polygon(shape).convex_hull)
    area, fill, heading, _, _ = lib["notch_batch"](np.array([shape], dtype=float))
    assert area[0] == pytest.approx(110) and fill[0] == pytest.approx(110 / 120)
    assert lib["direction"](heading)[0] == "S"


def test_short_edge_under_1m_is_ignored():
    """長さ1m未満の辺は外接長方形の向きの候補に使わない"""
    # 12x10 の L 字の角に 0.5m の斜めの面取りを入れても、軸に平行な長方形(面積120)が選ばれる
    p = np.array([[(0, 0), (11.6, 0), (12, 0.3), (12, 6), (7, 6), (7, 10), (0, 10), (0, 0)]], dtype=float)
    area, fill, heading, _, _ = lib["notch_batch"](p)
    assert abs(area[0] / fill[0] - 120.0) < 1e-6 and math.isfinite(heading[0])


def test_orthogonal_shapes_match_shapely_mbr_and_concave_diff_is_edge_aligned():
    """直角のL字・コの字では shapely の最小外接長方形と一致し、凹みのある非直交多角形では元の辺に沿った最小長方形を選ぶ"""
    for pts in (
        [(0, 0), (12, 0), (12, 4), (6, 4), (6, 10), (0, 10), (0, 0)],
        [(0, 0), (4, 0), (4, 4), (8, 4), (8, 0), (12, 0), (12, 10), (0, 10), (0, 0)],
    ):
        arr = np.array([pts], dtype=float)
        area, fill, heading, rx, ry = lib["notch_batch"](arr)
        mrr = shapely.minimum_rotated_rectangle(shapely.Polygon(pts))
        assert abs(area[0] / fill[0] - mrr.area) < 1e-6
        assert abs(rx[0] - mrr.centroid.x) < 1e-6 and abs(ry[0] - mrr.centroid.y) < 1e-6
        assert math.isfinite(heading[0])

    # 階段状にずれた輪郭では、凸包の斜め辺を使う shapely より面積が大きいが、元の辺に沿う長方形を選ぶ
    concave = [(0, 0), (4, 0), (4, 3), (8, 3), (8, 6), (12, 6), (12, 10), (8, 10), (8, 7), (4, 7), (4, 4), (0, 4), (0, 0)]
    area, fill, _, _, _ = lib["notch_batch"](np.array([concave], dtype=float))
    edge_rect = area[0] / fill[0]
    mrr_area = shapely.minimum_rotated_rectangle(shapely.Polygon(concave)).area
    assert abs(edge_rect - 120.0) < 1e-6 and mrr_area < edge_rect - 10.0


def test_group_stats_counts_matches_group_stats():
    """道を使わない全体集計(group_stats_counts)が、同じデータで group_stats の ns_all / ew_all と一致する"""
    c = lib["cell_stats"](lib["block_counts"](town(1)))
    g1 = lib["group_stats"](c).set_index("name")
    s, n = lib["_pick"](c, "ns_all")
    e, w = lib["_pick"](c, "ew_all")
    g2 = lib["group_stats_counts"](c, {"ns_all": (s, n), "ew_all": (e, w)}).set_index("name")
    assert list(g2.index) == ["ns_all", "ew_all"]
    for k in ("ns_all", "ew_all"):
        assert g2.cells[k] == g1.cells[k] and g2.n[k] == g1.n[k]
        assert g2.cells_over_1[k] == g1.cells_over_1[k] and g2.cells_with_ratio[k] == g1.cells_with_ratio[k]
        assert abs(g2.ratio[k] - g1.ratio[k]) < 1e-12
        assert abs(g2["median"][k] - g1["median"][k]) < 1e-12
        assert abs(g2.lo[k] - g1.lo[k]) < 0.01 and abs(g2.hi[k] - g1.hi[k]) < 0.01


def test_group_stats_does_not_depend_on_chunks():
    """小分けにして選び直しても、選んだ回数の表を一度に作ったときと同じ値になる"""
    import pandas as pd
    r = np.random.default_rng(9)
    c = pd.DataFrame(r.integers(0, 50, (25_000, 20)), columns=lib["COUNTS"])  # 800回ずつに分かれる
    got = lib["group_stats"](c).set_index("name")
    draw = np.random.default_rng(1).multinomial(len(c), np.full(len(c), 1 / len(c)), size=2000)
    for k in ("ns_all", "ew_side"):
        a, b = lib["_pick"](c, k)
        assert got.loc[k, ["lo", "hi"]].tolist() == np.exp(np.quantile(np.log((draw @ a) / (draw @ b)), [0.025, 0.975])).tolist()


@pytest.mark.parametrize("bbox", ["34.00,133.45,34.60,134.45", "134.45,34.00,133.45,34.60", "133.45,34.60,134.45,34.00"])
def test_box_in_wrong_order_is_rejected(bbox):
    with pytest.raises(ValueError, match="西,南,東,北"):
        lib["box_cells"](bbox)
