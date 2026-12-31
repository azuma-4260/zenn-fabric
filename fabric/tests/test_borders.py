"""国境の両側を比べる計算を、shapely と、答えの分かっている国境で確かめる。
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with pytest pytest fabric/tests"""
import math
import runpy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import shapely

BOOK = Path(__file__).parents[1]
lib = runpy.run_path(str(BOOK / "minami_lib.Notebook/notebook-content.py"))
cell = next(c for c in (BOOK / "borders.Notebook/notebook-content.py").read_text().split("# CELL ********************") if "def border_side" in c)
exec(cell, lib)
KX, KY = 111320, 110950


def wiggle(r, n, size):
    """中心のまわりをぎざぎざに一周する、閉じた輪(経度・緯度)"""
    t = np.sort(r.uniform(0, 2 * math.pi, n))
    v = np.array([7.0, 48.0]) + size * r.uniform(0.6, 1.0, n)[:, None] * np.column_stack([np.cos(t) * 1.5, np.sin(t)])
    return np.vstack([v, v[:1]])


@pytest.mark.parametrize("seed", range(4))
def test_side_and_distance_match_shapely(seed):
    r = np.random.default_rng(seed)
    ring = wiggle(r, 60, 0.08)
    lon, lat = 7 + r.uniform(-0.25, 0.25, 4000), 48 + r.uniform(-0.17, 0.17, 4000)
    line, dist, left = lib["border_side"](lon, lat, lib["border_segments"]([[ring]], [0]), far=6000.0)
    o = np.array([lon.mean(), lat.mean()])
    K = np.array([KX * math.cos(math.radians(o[1])), KY])
    P, G = shapely.points((np.column_stack([lon, lat]) - o) * K), shapely.Polygon((ring - o) * K)
    want = shapely.distance(P, G.exterior)
    assert np.array_equal(line == 0, want <= 6000) and 500 < (line == 0).sum() < 4000
    ok = line == 0
    assert np.allclose(dist[ok], want[ok], atol=1e-6)
    # 反時計回りの輪の左は、輪の内側
    assert np.array_equal(left[ok] == 1, shapely.contains(G, P)[ok]) and 200 < left[ok].sum() < ok.sum() - 200


def test_end_of_line_has_no_side():
    seg = lib["border_segments"]([[np.array([(7.0, 48.0), (7.0, 48.01), (7.0, 48.02)])]], [0])
    line, dist, left = lib["border_side"]([6.999, 7.001, 7.001, 7.001], [48.01, 48.01, 48.03, 47.99], seg)
    assert (line == 0).all() and left[0] == 1 and left[1] == 0 and np.isnan(left[2:]).all()


@pytest.mark.parametrize("flip", [False, True])
def test_split_border_is_joined(flip):
    """1つの輪を3本の線に切り、1本の向きを逆にしても、輪の内と外を正しく分ける"""
    r = np.random.default_rng(7)
    ring = wiggle(r, 60, 0.08)
    cut = [ring[:21], ring[20:41], ring[40:]]
    if flip:
        cut[1] = cut[1][::-1]
    lon, lat = 7 + r.uniform(-0.2, 0.2, 4000), 48 + r.uniform(-0.13, 0.13, 4000)
    line, _, left = lib["border_side"](lon, lat, lib["border_segments"]([[c] for c in cut], [3, 3, 3]))
    inside = shapely.contains(shapely.Polygon(ring), shapely.points(lon, lat))
    # 線を逆にすると、左右も逆になる。輪の頂点に近い所で距離の測り方がわずかに違うので、線から離れた点で比べる
    want = inside ^ (flip & (line == 1))
    far = shapely.distance(shapely.points(lon, lat), shapely.LineString(ring)) > 1e-4
    assert not np.isnan(left).any() and np.array_equal(left[far] == 1, want[far])


def test_shared_border_of_two_pairs_is_undecided():
    """違う国の組が同じ線を持つ所では、線の並び順によらず側を決めない"""
    a, b = np.array([(7.0, 48.0), (7.0, 48.1)]), np.array([(7.0, 48.0), (7.0, 48.1), (7.0, 48.3)])
    for lines in ([[a], [b]], [[b], [a]]):
        _, _, left = lib["border_side"]([7.01, 7.01], [48.05, 48.2], lib["border_segments"](lines, [0, 1]))
        assert np.isnan(left[0]) and left[1] == 0
    assert not np.isnan(lib["border_side"]([7.01], [48.05], lib["border_segments"]([[a], [a]], [0, 0]))[2]).any()


def test_nearest_of_two_borders():
    seg = lib["border_segments"]([[np.array([(x, 47.9), (x, 48.1)])] for x in (7.0, 7.1)], [0, 1])
    line, _, left = lib["border_side"]([6.99, 7.04, 7.06, 7.11], [48.0] * 4, seg)
    assert line.tolist() == [0, 0, 1, 1] and left.tolist() == [1, 0, 1, 0]


def test_place_gets_every_border_it_needs():
    """0.25度のまとまりに配られた線分だけで測っても、全部の線分で測ったのと同じ結果になる"""
    r = np.random.default_rng(8)
    seg = lib["border_segments"]([[np.cumsum(np.vstack([[6 + r.random(), 60 + r.random()], r.normal(0, 0.08, (12, 2))]), axis=0)] for _ in range(5)], range(5))
    lon, lat = 6 + r.uniform(-0.5, 1.5, 3000), 60 + r.uniform(-0.5, 1.5, 3000)
    k = pd.DataFrame({"place_y": np.floor(lat * 4).astype(int), "place_x": np.floor(lon * 4).astype(int)})
    near = lib["segments_near"](seg, k.drop_duplicates())
    found = 0
    for key, d in k.groupby(["place_y", "place_x"]):
        x, y = lon[d.index], lat[d.index]
        want = lib["border_side"](x, y, seg)
        got = lib["border_side"](x, y, seg[near[key]]) if key in near else (np.full(len(d), -1), np.full(len(d), np.nan), np.full(len(d), np.nan))
        assert all(np.array_equal(g, w, equal_nan=True) for g, w in zip(got, want))
        found += (want[0] >= 0).sum()
    assert 500 < found < 2900


def test_reads_both_kinds_of_lines():
    a, b = [(0.0, 1.0), (2.0, 3.0), (4.0, 5.0)], [(6.0, 7.0), (8.0, 9.0)]
    got = lib["wkb_lines"](shapely.to_wkb(shapely.MultiLineString([a, b])))
    assert [g.tolist() for g in got] == [[list(p) for p in a], [list(p) for p in b]]
    assert lib["wkb_lines"](shapely.to_wkb(shapely.LineString(a)))[0].tolist() == [list(p) for p in a]


def houses(r, place, n, south, east, pull):
    """n 棟。南:北 = south:1、東:西 = east:1 で開き、道のある側には pull 倍、反対側には 1/pull 倍開きやすい"""
    row = dict.fromkeys(lib["COUNTS"], 0)
    for road in "ENWS":
        p = np.array([east, 1.0, 1.0, south])
        i = "ENWS".index(road)
        p[i] *= pull
        p[(i + 2) % 4] /= pull
        for o, k in zip("ENWS", r.multinomial(n // 4, p / p.sum())):
            row[f"{o}_{road}"] = k
    return {"place": place, **row}


def table(r, south_a, south_b, pull_a=1.0, pull_b=1.0):
    """南北比、東西比、道の力が場所(北へ行くほど大きい)で変わり、a の家は北に、b の家は南に多い国境"""
    rows = []
    for place in range(40):
        here = 1 + place / 20
        for side, south, pull, n in (("a", south_a, pull_a, 200 + 40 * place), ("b", south_b, pull_b, 1800 - 40 * place)):
            for band in (0, 1):
                rows.append({"a": "AA", "b": "BB", "side": side, "band": band} | houses(r, place, n, here * south, here, pull * here ** 0.5))
    return pd.DataFrame(rows)


def test_place_is_not_mistaken_for_country():
    """国で差が無ければ、両側で建物の多い場所がずれていても1倍になる。単純に足した比はずれる"""
    near = [table(np.random.default_rng(s), 1.0, 1.0).query("band == 0").set_index("place") for s in range(20)]
    P = pd.concat([lib["compare"](*(t.loc[t.side == k, lib["COUNTS"]] for k in "ab")) for t in near])
    for m in ("ns", "ew", "pull"):
        d = P[P.measure == m]
        assert (d.ratio_a / d.ratio_b).mean() > 1.15 and abs(np.log(d["diff"]).mean()) < 0.02
        assert ((d.lo < 1) & (d.hi > 1)).mean() >= 0.8


def test_known_difference_is_recovered():
    """国境では南北比1.5倍、道の力4倍の差、東西比は差なし。30回作り、平均が合い、95%区間がおよそ95%の回で当たる"""
    got = [lib["border_pairs"](table(np.random.default_rng(s), 1.5, 1.0, 1.6, 0.8)) for s in range(30)]
    P = pd.concat(got)
    for kind, measure, true in (("border", "ns", 1.5), ("border", "ew", 1.0), ("border", "pull", 4.0), ("inside", "ns", 1.0)):
        d = P[(P.kind == kind) & (P.measure == measure)]
        assert abs(np.log(d["diff"]).mean() - math.log(true)) < 0.02
        assert ((d.lo < true) & (d.hi > true)).mean() >= 0.85


def test_few_houses_are_left_out():
    t = table(np.random.default_rng(3), 1.0, 1.0)
    t.loc[t.side == "b", lib["COUNTS"]] //= 100
    assert "border" not in set(lib["border_pairs"](t).kind)


def test_spread_separates_noise_from_difference():
    r = np.random.default_rng(4)
    se = np.full(300, 0.1)
    for true, low, high in ((0.0, 1.0, 1.06), (0.3, 1.27, 1.44)):
        x = r.normal(0, true, 300) + r.normal(0, se)
        s = lib["spread"](pd.DataFrame({"diff": np.exp(x), "lo": np.exp(x - 1.96 * se), "hi": np.exp(x + 1.96 * se)}))
        assert low <= s["beyond_noise"] <= high and s["lo"] < s["median"] < s["hi"]


def test_no_interval_from_few_places():
    t = table(np.random.default_rng(5), 1.0, 1.0)
    for n, known in ((4, False), (5, True)):
        d = lib["border_pairs"](t[t.place >= 40 - n]).query("kind == 'border'")
        assert (d.places == n).all() and d["diff"].notna().all() and (d.lo.notna() == known).all() and (d.hi.notna() == known).all()


def test_public_tables_can_be_recomputed():
    """公開した棟数の表から計算し直すと、公開した比と区間、まとめの表と一致する"""
    R = BOOK / "results/overture"
    want = pd.read_csv(R / "world_borders.csv", keep_default_na=False, na_values=[""])
    got = lib["border_pairs"](pd.read_csv(R / "world_borders_counts.csv", keep_default_na=False))
    k = ["kind", "a", "b", "country", "measure", "places", "n_a", "n_b"]
    assert len(got) == len(want) and (got[k] == want[k].fillna("")).all(axis=None)
    k = ["ratio_a", "ratio_b", "diff", "lo", "hi"]
    assert np.allclose(got[k], want[k], rtol=1e-5, equal_nan=True)
    k = ["notched_a", "notched_b", "deep_a", "deep_b"]
    summary = lib["summary"](got.join(want[k]))
    public = pd.read_csv(R / "world_borders_summary.csv")
    assert (summary[["measure", "kind"]] == public[["measure", "kind"]]).all(axis=None)
    assert np.allclose(summary.drop(columns=["measure", "kind"]).astype(float), public.drop(columns=["measure", "kind"]).astype(float), rtol=1e-5, equal_nan=True)
