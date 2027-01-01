"""条件を変えて数え直すノートブックの、建物の選び方を確かめる。式は Spark と pandas で同じ意味になる書き方だけを使う"""
import ast
from pathlib import Path

import numpy as np
import pandas as pd

text = (Path(__file__).parents[1] / "thresholds.Notebook/notebook-content.py").read_text()
at = text.index("LIMITS = {")
LIMITS = eval(compile(ast.parse(text[at + 9:text.index("\n}", at) + 2].strip(), mode="eval"), "LIMITS", "eval"), {"ROAD_MAX": 25.0})
SIZES = ["40-80", "80-150", "150-300", "300-1000"]


def test_sizes_split_every_building_once():
    """40〜1,000㎡の建物は、境目ちょうどでも、4つの帯のどれか1つだけに入る"""
    d = pd.DataFrame({"area": [40, 79.99, 80, 149.99, 150, 300, 300.01, 1000]})
    assert [[k for k in SIZES if i in d.query(LIMITS[k][0]).index] for i in d.index] == [[k] for k in SIZES for _ in range(2)]


def test_diagonal_is_within_15_degrees_of_a_boundary():
    d = pd.DataFrame({"heading": np.arange(-180, 180.5, 0.5), "area": 100.0})
    near = [min(abs((h - b + 180) % 360 - 180) for b in (-135, -45, 45, 135)) <= 15 for h in d.heading]
    assert np.array_equal(d.index.isin(d.query(LIMITS["diagonal"][0]).index), near) and sum(near) == 4 * 61
    assert d.assign(area=301.0).query(LIMITS["diagonal"][0]).empty


def test_fill_and_road_limits():
    d = pd.DataFrame({"area": [100, 100, 301], "fill": [0.85, 0.86, 0.7]})
    assert d.query(LIMITS["fill85"][0]).index.tolist() == [0]
    assert d.query(LIMITS["road12"][0]).index.tolist() == [0, 1] and LIMITS["road12"][1] == 12
    assert {far for k, (_, far) in LIMITS.items() if k != "road12"} == {25}
