"""外国人の多い地域の比較を、答えの分かっている升目で確かめる。ノートブックの計算の部分を、そのまま動かす"""
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

BOOK = Path(__file__).parents[1] / "foreign.Notebook/notebook-content.py"


def run(meshes):
    """meshes は (市区町村, 外国人の割合, 南, 北, 南(道が東西), 北(道が東西)) の並び。書き出す表のうち、外国人10%以上の行を返す"""
    d = pd.DataFrame(meshes, columns=["town", "rate", "s", "n", "s_side", "n_side"])
    d["km"] = np.arange(len(d)) + 53390000
    d["mesh"] = d.km * 10 + 1
    got = {}
    g = {"np": np, "pd": pd, "defaultdict": defaultdict, "run": {"version": "v"}, "log_run": lambda *a, **k: None, "export": lambda df, name, run: got.update({name: df}),
         "P": pd.DataFrame({"mesh": d.mesh, "people": 1000, "foreign": (d.rate * 1000).astype(int)}), "T": d[["km", "town"]].assign(town_name=d.town),
         "m": d[["mesh", "s", "n", "s_side", "n_side"]].assign(houses=100)}
    cells = [c.split("# METADATA")[0] for c in BOOK.read_text().split("# CELL ********************")]
    for c in cells:
        if "def compare_pairs" in c or "export(R" in c:
            exec(c, g)
    return got["foreign"].query("foreign_from == 0.1").set_index("roads")


# 道が東か西の家だけで数えると、町 B の相手には南北の家が無い。町 C は、外国人の多い升目のほうに無い
TOWNS = [("A", 0.2, 30, 10, 30, 10), ("A", 0, 20, 20, 20, 20),
         ("B", 0.2, 100, 10, 100, 1), ("B", 0, 50, 10, 0, 0),
         ("C", 0.2, 10, 10, 0, 0), ("C", 0, 10, 10, 90, 10)]


def test_pair_without_houses_is_dropped_from_both_sides():
    """片側に南北の棟数が無い組は、両側から外れる。残った町 A だけで比べる"""
    r = run(TOWNS).loc["side"]
    assert np.isclose([r.ratio, r.mate_ratio, r.ratio_of_ratio], [3, 1, 3]).all()
    assert (r.meshes, r.dropped, r.towns, r.houses, r.mates) == (1, 2, 1, 40, 1)


def test_pairs_with_houses_are_all_used():
    """どの組にも南北の棟数があれば、全部使う。相手の比は、外国人の多い升目の棟数(40、110、20)で重みを付ける"""
    r = run(TOWNS).loc["all"]
    south = (40 * 1 / 2 + 110 * 5 / 6 + 20 * 1 / 2) / 170
    assert np.isclose([r.ratio, r.mate_ratio], [140 / 30, south / (1 - south)]).all()
    assert (r.meshes, r.dropped, r.houses) == (3, 0, 170)


def test_town_interval_does_not_shrink_with_copies():
    """同じ相手を使う升目が町の中に増えても、分かることは増えない。市区町村の区間は変わらず、升目の区間だけが狭くなる"""
    low = [(f"T{i:02d}", 0, 50 + i, 50, 50 + i, 50) for i in range(12)]
    high = [(f"T{i:02d}", 0.2, 40 + 10 * i, 50, 40 + 10 * i, 50) for i in range(12)]
    a, b = run(low + high).loc["all"], run(low + high * 9).loc["all"]
    for k in ("", "mate_", "rr_"):
        width = lambda r, unit: np.log(r[f"{k}{unit}hi"] / r[f"{k}{unit}lo"])
        assert np.isclose(width(a, "town_"), width(b, "town_"))
        assert width(b, "") < width(b, "town_") / 2
    assert (b.town_units, b.mates, b.mates_reused, b.mate_most_used) == (12, 12, 12, 9)
