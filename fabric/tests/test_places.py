"""国別・緯度別のまとめと、四角い建物も残す値(big_from)を確かめる"""
import runpy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FABRIC = Path(__file__).parents[1]
lib = runpy.run_path(str(FABRIC / "minami_lib.Notebook/notebook-content.py"))
R = FABRIC / "results"


def published(source, region):
    """公開した区画別の棟数と区画別の表から、place_stats に渡す表を作る"""
    k = ["cell_y", "cell_x"]
    c = pd.read_csv(R / source / f"{region}_counts.csv").merge(pd.read_csv(R / source / f"{region}_cells.csv"), on=k, validate="1:1")
    return c.assign(place=np.where(c.country == "JPN", "日本", "ほか"))


@pytest.mark.parametrize("source, region, table, keys, picked", [
    ("overture", "world", "world_countries", ["country"], ["JPN", "GBR", "HUN", "NAM"]),
    ("overture", "world", "world_latitude", ["lat_band", "place"], [("N35", "日本"), ("S35", "ほか")]),
    ("gsi", "japan", "japan_latitude", ["lat_band", "place"], [("N35", "日本"), ("N20", "日本")]),
])
def test_place_stats_reproduce_published_tables(source, region, table, keys, picked):
    """比と区間が、公開した国別・緯度別の表と合う。行の並びが変わっても同じ値になる"""
    c = published(source, region)
    want = pd.read_csv(R / source / f"{table}.csv").set_index(keys)
    for key in picked:
        d = c[(c[keys] == (list(key) if isinstance(key, tuple) else key)).all(axis=1)]
        got = lib["place_stats"](d.sample(frac=1, random_state=0)).iloc[0]
        assert list(got.index) == lib["PLACE"] == [k for k in want if k != "country_ja"]
        have = want.loc[key, lib["PLACE"]].astype(float)
        # 区画ごとの値の中央値だけは、公開した区画別の表が有効数字4桁なので、丸めの分だけ違ってよい。ew_side は区画別の表に無い
        rough = [k for k in lib["PLACE"] if k.endswith("_median") and k != "ew_side_median"] + ["notched"]
        exact = [k for k in lib["PLACE"] if k not in rough + ["ew_side_median"]]
        np.testing.assert_allclose(got[exact].astype(float), have[exact], rtol=1e-6)
        np.testing.assert_allclose(got[rough].astype(float), have[rough], rtol=1e-3)


def test_place_stats_leaves_unknown_values_empty():
    """1区画だけの国では区間を、道の方角が1つも分からない国では道の力を、空欄にする"""
    c = published("overture", "world").head(1)
    one = lib["place_stats"](c).iloc[0]
    assert one.cells == 1 and one.ns_all > 0 and np.isnan([one.ns_all_lo, one.street_ns_lo, one.street_ew_hi]).all()
    roadless = lib["place_stats"](c.assign(**{k: 0 for k in lib["COUNTS"] if k[-1] != "X"})).iloc[0]
    assert np.isnan(roadless[["street_ns", "street_ew", "to_road", "from_road"]].astype(float)).all()


def box(w, h):
    """高松市役所の近くに置いた、幅 w、奥行き h(m)の四角い建物の輪郭"""
    x, y = w / (lib["KX"] * np.cos(np.radians(34.34))), h / lib["KY"]
    return np.array([[0, 0], [x, 0], [x, y], [0, y], [0, 0]]) + [134.04, 34.34]


def test_big_from_keeps_rectangles_without_changing_the_counts():
    """big_from を渡すと四角い建物が1棟1行で残る。区画ごとの棟数と、欠けのある建物の行は変わらない"""
    notch = np.array([[0, 0], [12, 0], [12, 5], [5, 5], [5, 12], [0, 12], [0, 0]]) / [lib["KX"] * np.cos(np.radians(34.34)), lib["KY"]] + [134.045, 34.345]
    shapes = [box(10, 10), box(40, 24.9), box(40, 25.1), box(100, 50), notch]
    d = lib["measure"](np.concatenate(shapes), np.array([len(s) for s in shapes]))
    d = lib["cut_cells"](d, lib["box_cells"]("134.00,34.30,134.05,34.35"))
    small, big = lib["pack"](d), lib["pack"](d, big_from=1000.0)
    n = ["n_all", "n_house", "n_lost"]
    assert small[n].sum().tolist() == big[n].sum().tolist() == [5, 2, 0]
    pd.testing.assert_frame_equal(small[small.heading.notna()].reset_index(drop=True), big[big.heading.notna()].reset_index(drop=True))
    assert small.area.notna().sum() == 1
    assert sorted(big.area[big.area >= 1000].round(-1)) == [1000, 5000]


def test_cell_stats_can_be_split_by_cell():
    """README に書いた対策。区画ごとに分けて計算しても、1か所に集めて計算したときと同じ値になる"""
    rng = np.random.default_rng(0)
    w = pd.DataFrame(rng.integers(0, 30, (600, 20)), columns=lib["COUNTS"]).assign(cell_y=np.repeat(range(6), 100), cell_x=2700, block=np.tile(range(100), 6))
    each = pd.concat([lib["cell_stats"](d) for _, d in w.groupby(["cell_y", "cell_x"])], ignore_index=True)
    pd.testing.assert_frame_equal(lib["cell_stats"](w), each)
