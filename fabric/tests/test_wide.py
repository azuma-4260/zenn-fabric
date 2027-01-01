"""約100km四方のまとまりで出す区間と、家の多さで分ける計算を確かめる"""
import runpy
from pathlib import Path

import numpy as np
import pandas as pd

lib = runpy.run_path(str(Path(__file__).parents[1] / "tools/wide.py"))
wide, block, quarter, density, COUNTS = (lib[k] for k in ("wide", "block", "quarter", "density", "COUNTS"))


def town(places, ratio, cells=16, n=1000):
    """約200kmおきに町を places か所作る。町は1つのまとまりに収まり、中の cells 区画は、どれも南北比が ratio[町]"""
    rows = []
    for i in range(places):
        for j in range(cells):
            south = round(n * ratio[i] / (1 + ratio[i]))
            rows.append({"cell_y": 2 + j // 4, "cell_x": i * 36 + 2 + j % 4, **dict.fromkeys(COUNTS, 10), "S_E": south, "N_E": n - south, "S_W": 0, "N_W": 0})
    return pd.DataFrame(rows)


def test_block_is_about_100km():
    """どの緯度でも、一番大きいまとまりの縦と横が100kmに近い"""
    for lat in (0, 35, -45, 60):
        t = pd.DataFrame([(lat * 20 + y, x) for y in range(60) for x in range(200)], columns=["cell_y", "cell_x"])
        t["km_y"], t["km_x"], t["block"] = t.cell_y / 20 * 110.95, t.cell_x / 20 * 111.32 * np.cos(np.radians(t.cell_y / 20)), block(t)
        tall, wide_ = t.groupby("block").km_y.agg(np.ptp).max(), t.groupby(["block", "cell_y"]).km_x.agg(np.ptp).max()
        assert 90 < tall < 103 and 90 < wide_ < 103


def test_interval_follows_places_not_cells():
    """町の中の区画がどれも同じ値なら、区画を増やしても、分かることは増えない。区間は狭くならない"""
    ratio = [1.0, 1.2, 1.5, 1.9, 2.4, 3.0]
    a, b = (wide(town(6, ratio, cells), ["ns_side"]) for cells in (1, 16))
    assert a["blocks"] == b["blocks"] == 6
    assert np.isclose(a["ns_side_lo"], b["ns_side_lo"], rtol=0.01) and np.isclose(a["ns_side_hi"], b["ns_side_hi"], rtol=0.01)
    assert 1.0 < b["ns_side_lo"] < b["ns_side"] < b["ns_side_hi"] < 3.0


def test_few_places_have_no_interval():
    """4か所しか無ければ、比だけを返し、区間は出さない"""
    r = wide(town(4, [2.0] * 4), ["ns_side"])
    assert np.isclose(r["ns_side"], 2, rtol=0.01) and np.isnan(r["ns_side_lo"]) and np.isnan(r["ns_side_hi"])
    r = wide(town(5, [1.0, 1.5, 2.0, 2.5, 3.0]), ["ns_side"])
    assert 1 < r["ns_side_lo"] < r["ns_side"] < r["ns_side_hi"] < 3


def test_zero_houses_give_blank():
    """北に開いた家が1棟も無ければ、inf ではなく空欄になる"""
    r = wide(town(6, [2.0] * 6).assign(N_E=0), ["ns_side"])
    assert np.isnan([r["ns_side"], r["ns_side_lo"], r["ns_side_hi"]]).all()
    t = town(6, [2.0] * 6)
    t.loc[t.cell_x > 36, "N_E"] = 0
    r = wide(t, ["ns_side"])
    assert r["ns_side"] > 2 and np.isnan([r["ns_side_lo"], r["ns_side_hi"]]).all(), "選び直した中に、北が0棟の回が混ざる"


def test_ratios_use_the_right_roads():
    """南北比は道が東か西の家だけ、東西比は道が北か南の家だけで数える。ew_over_ns は、向きを問わず偏りの大きさを比べる"""
    n = dict.fromkeys(COUNTS, 1000) | {"S_E": 20, "S_W": 40, "N_E": 10, "N_W": 10, "E_N": 10, "E_S": 10, "W_N": 40, "W_S": 20}
    r = lib["ratios"](np.array([n[k] for k in COUNTS], float))
    assert np.isclose(r["ns_side"], 3) and np.isclose(r["ew_side"], 1 / 3) and np.isclose(r["ew_over_ns"], 1)


def test_country_median_weighs_countries_equally():
    """国の中央値は、区画の多い国に引かれない。10区画に満たない国は入れない"""
    t = pd.concat([town(1, [r], cells).assign(country=k) for k, r, cells in (("A", 1.0, 16), ("B", 2.0, 10), ("C", 3.0, 12), ("D", 9.0, 9))], ignore_index=True)
    r = lib["latitude"](t.assign(lat_band="N00")).iloc[0]
    assert (r.countries, r.countries_over_1) == (3, 2) and np.isclose(r.country_median, 2, rtol=0.01)


def test_quarters_have_equal_houses():
    """1区画の棟数が少ない順に分かれ、組の棟数の合計はほぼ同じになる。行の並びには左右されない"""
    t = town(10, [1.5] * 10)
    t["S_E"] = np.random.default_rng(0).integers(200, 5000, len(t))
    n = t[[k for k in COUNTS if k[0] in "SN"]].sum(axis=1)
    q = quarter(t)
    assert (abs(n.groupby(q).sum() / n.sum() - 0.25) < 0.02).all()
    assert (n.groupby(q).max().to_numpy()[:-1] <= n.groupby(q).min().to_numpy()[1:]).all()
    assert quarter(t.sample(frac=1, random_state=1)).sort_index().equals(q)
    # 棟数 10、20、30、40 を順に積むと、それぞれの真ん中は 5、20、45、80。合計100の4等分は25ごと
    few = pd.DataFrame({"cell_y": 0, "cell_x": range(4), **dict.fromkeys(COUNTS, 0), "S_X": [10, 20, 30, 40]})
    assert quarter(few).tolist() == [1, 1, 2, 4]


def test_thresholds_add_up_to_the_current_rule():
    """今の条件の行は、300㎡までの3つの帯だけの合計になる。300㎡を超える建物は入らない"""
    size = {"40-80": 1.0, "80-150": 3.0, "150-300": 2.0, "300-1000": 0.5}
    r = lib["thresholds"](pd.concat([town(6, [v] * 6).assign(limit=k) for k, v in size.items()], ignore_index=True)).set_index("limit")
    assert list(r.index) == ["40-300", *size] and r.n["40-300"] == r.n[["40-80", "80-150", "150-300"]].sum()
    assert np.allclose(r.ns_side[list(size)], list(size.values()), rtol=0.01)
    assert np.isclose(r.ns_side["40-300"], (1 / 2 + 3 / 4 + 2 / 3) / (1 / 2 + 1 / 4 + 1 / 3), rtol=0.01)


def test_density_finds_known_road_pull():
    """家の多い区画だけ、道の側に2倍開きやすい町を作ると、道の力は多い組だけ2倍になり、南北比は変わらない"""
    few, many = town(20, [1.0] * 20), town(20, [1.0] * 20, cells=2)
    few[["S_N", "N_N", "S_S", "N_S"]] = 150, 100, 150, 100
    many[["S_N", "N_N", "S_S", "N_S"]] = 1500, 2000, 3000, 1000
    many["cell_y"] += 200
    d = density(pd.concat([few, many], ignore_index=True)).set_index("quarter")
    assert np.allclose(d.street[[1, 4]], [1, 2]) and np.allclose(d.sun[[1, 4]], 1.5)
    assert d.blocks_north_under_1[4] == d.blocks[4] and d.blocks_north_under_1[1] == 0 and np.isclose(d.largest_block[4], 1 / d.blocks[4], rtol=0.1)
    assert d.cells_north_under_1[4] == d.cells[4] and d.cells_north_under_1[1] == 0
