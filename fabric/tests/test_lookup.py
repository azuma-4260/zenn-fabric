"""lookup ノートブックが表示する文を確かめる。Spark の代わりに、公開した集計表の行を渡す。
uv run --with numpy --with pandas --with pyarrow --with scipy --with shapely --with pytest pytest fabric/tests"""
import re
import runpy
from pathlib import Path

import pandas as pd
import pytest

BOOK = Path(__file__).parents[1]
CELLS = (BOOK / "lookup.Notebook/notebook-content.py").read_text().split("# CELL ********************")
WORLD = pd.read_csv(BOOK / "results/overture/world_cells.csv").assign(region="world", source="overture", version="2026-12-16.0")


class Spark:
    """spark.table(...).where("cell_y = 1 AND cell_x = 2").toPandas() だけに答える"""

    def __init__(self, rows):
        self.rows = rows

    def table(self, name):
        assert name == "cell_stats"
        return self

    def where(self, cond):
        y, x = re.fullmatch(r"cell_y = (-?\d+) AND cell_x = (-?\d+)", cond).groups()
        return Spark(self.rows[(self.rows.cell_y == int(y)) & (self.rows.cell_x == int(x))])

    def toPandas(self):
        return self.rows


def lookup(capsys, lat, lon, rows=WORLD):
    """%run minami_lib の後のセルを、そのまま動かして、出た文を返す"""
    book = runpy.run_path(str(BOOK / "minami_lib.Notebook/notebook-content.py"))
    book |= {"lat": str(lat), "lon": str(lon), "spark": Spark(rows)}
    after = next(i for i, c in enumerate(CELLS) if "%run minami_lib" in c) + 1
    for c in CELLS[after:]:
        exec(c, book)
    return capsys.readouterr().out


@pytest.mark.parametrize("lat, lon, place", [
    (35.0116, 135.7681, "北緯35.00〜35.05 東経135.75〜135.80"),   # 京都市
    (-36.8485, 174.7633, "南緯36.80〜36.85 東経174.75〜174.80"),  # オークランド
    (51.5074, -0.1278, "北緯51.50〜51.55 西経0.10〜0.15"),        # ロンドン
    (-23.5505, -46.6333, "南緯23.55〜23.60 西経46.60〜46.65"),    # サンパウロ
])
def test_says_which_hemisphere(capsys, lat, lon, place):
    row = WORLD.iloc[:1].assign(cell_y=int(lat * 20 // 1), cell_x=int(lon * 20 // 1))
    assert lookup(capsys, lat, lon, row).splitlines()[0] == f"world OpenStreetMap 2026-12-16.0 {place}"


@pytest.mark.parametrize("v, place", [(-1, "南緯0.00〜0.05 西経0.00〜0.05"), (0, "北緯0.00〜0.05 東経0.00〜0.05")])
def test_cells_next_to_zero(capsys, v, place):
    row = WORLD.iloc[:1].assign(cell_y=v, cell_x=v)
    assert lookup(capsys, (v + 0.5) / 20, (v + 0.5) / 20, row).splitlines()[0].endswith(" " + place)


def test_ratio_without_interval(capsys):
    """比は出るのに、区間だけ計算できない区画が、公開した表に実際にある"""
    rows = WORLD[WORLD.ns_side.notna() & WORLD.ns_side_lo.isna()]
    assert len(rows)
    for r in rows.itertuples():
        out = lookup(capsys, (r.cell_y + 0.5) / 20, (r.cell_x + 0.5) / 20)
        assert "nan" not in out
        assert f"道が東か西の家だけ {r.ns_side:.2f}倍(95%区間は計算できない)" in out
        assert f"南北比 {r.ns_all:.2f}倍({r.ns_all_lo:.2f}〜{r.ns_all_hi:.2f})" in out


@pytest.mark.parametrize("end", ["ns_all_lo", "ns_all_hi"])
def test_half_an_interval_is_no_interval(capsys, end):
    row = WORLD.iloc[:1].assign(cell_y=700, cell_x=2715, **{end: float("nan")})
    assert f"南北比 {row.ns_all.iloc[0]:.2f}倍(95%区間は計算できない)" in lookup(capsys, 35.01, 135.76, row)


def test_ratio_that_cannot_be_made(capsys):
    r = WORLD[WORLD.ns_side.isna()].iloc[0]
    out = lookup(capsys, (r.cell_y + 0.5) / 20, (r.cell_x + 0.5) / 20)
    assert "nan" not in out and "道が東か西の家だけ 分からない" in out


def test_empty_and_sparse_cells(capsys):
    assert lookup(capsys, 0.01, -150) == "この区画には、測れた建物がありません\n"
    row = WORLD.iloc[:1].assign(cell_y=700, cell_x=2715, ns_all_n=399)
    assert lookup(capsys, 35.01, 135.76, row).endswith("南か北に開いた建物が399棟しか無いので、分からない\n")
