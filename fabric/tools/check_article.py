"""記事の下書きの数字が、集計表の数字と合っているかを確かめる。
uv run --with pandas python fabric/tools/check_article.py
"""
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[2]
R = ROOT / "fabric/results"
text = (ROOT / "article/draft.md").read_text()
jp = pd.read_csv(R / "gsi/japan_cells.csv")
g = pd.read_csv(R / "gsi/japan_group.csv").query("cells_used == '400棟以上'").set_index("name")
c = pd.read_csv(R / "gsi/japan_confirm.csv").query("part == '下見に使っていない'").set_index("name")
b = pd.read_csv(R / "overture/japan_bases.csv").query("size == '40-300'").set_index(["kind", "roads", "place"]).ratio
f = pd.read_csv(R / "gsi/japan_foreign.csv").query("foreign_from == 0.1 and roads == 'all'").iloc[0]
lat = pd.read_csv(R / "overture/world_latitude.csv").set_index(["lat_band", "place"]).ns_side
w = pd.read_csv(R / "overture/world_countries.csv").set_index("country")
big = w[w.cells >= 20]
pull = (big.street_ns * big.street_ew) ** 0.5
n = pd.read_csv(R / "overture/world_north.csv").set_index(["place", "n"])


def half_up(v, places):
    """0.825 を 0.83 にする四捨五入。Python の書式は、2進数の誤差で 0.82 になることがある"""
    return Decimal(f"{v:.6g}").quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


x, p = (lambda v: f"{half_up(v, 2)}倍"), (lambda v: f"{half_up(v * 100, 0)}%")
want = {
    "全国": x(g.ratio["ns_all"]), "全国の区間": f"{g.lo['ns_all']:.2f}〜{g.hi['ns_all']:.2f}", "東西比": x(g.ratio["ew_all"]), "南が多い区画": p((jp.ns_all > 1).mean()),
    "道が北": f"({x(c.ratio['ns_n'])})", "道が南": x(c.ratio["ns_s"]), "太陽": f"= {x(c.ratio['sun'])}", "道": f"= {x(c.ratio['street'])}", "未使用の区画": f"{int(c.cells['sun']):,}区画",
    "基地": f"米軍は中{x(b['us', 'none', 'in'])}と外{x(b['us', 'none', 'out'])}、自衛隊は中{x(b['sdf', 'none', 'in'])}と外{x(b['sdf', 'none', 'out'])}",
    "基地の図": f"米軍基地の中{x(b['us', 'all', 'in'])}、その周り{x(b['us', 'all', 'out'])}、自衛隊の施設の中{x(b['sdf', 'all', 'in'])}、その周り{x(b['sdf', 'all', 'out'])}",
    "外国人": f"南北比は{x(f.ratio)}で、同じ市区町村のほかの地域は{x(f.mate_ratio)}", "升目": f"{int(f.meshes)}の地域",
    **{k: f"| {name} | {x(lat[k, '日本'])} | {x(lat[k, 'ほか'])} |" for k, name in (("N30", "北緯30〜35度"), ("N35", "北緯35〜40度"), ("N40", "北緯40〜45度"))}, "S35": f"| 南緯35〜40度 | — | {x(lat['S35', 'ほか'])} |",
    "国の数": f"{len(big)}の国と地域", "日本の順位": f"日本は{int((big.ns_side > big.ns_side['JPN']).sum()) + 1}番目", "ハンガリー": x(w.ns_side["HUN"]), "韓国": x(w.ns_side["KOR"]),
    **{k: f"| {name} | {p(w.to_road[k])} | {p(w.from_road[k])} |" for k, name in (("JPN", "日本"), ("GBR", "イギリス"), ("DEU", "ドイツ"))},
    "順位相関": f"順位相関{big.street_ns.rank().corr(big.street_ew.rank()):.2f}", "両方1.4": f"{len(big)}か国のうち日本、韓国、マラウイだけ",
    **{f"{k}軒": f"{p(n.south_median['日本', k])}" for k in (10, 100, 300, 1000)}, **{f"海外{k}軒": f"| {p(n.south_median['海外の北半球', k])} | 25% |" for k in (10, 100, 300, 1000)},
    "9割の区画": f"1,590のうち{int(n.south_over90['日本', 300]):,}", "9割の区画(海外)": f"24,955のうち{int(n.south_over90['海外の北半球', 300]):,}",
}
bad = {k: v for k, v in want.items() if v not in text}
both = sorted(big.index[(pull >= 1.4) & (big.sun >= 1.4)])
assert both == ["JPN", "KOR", "MWI"], both
print("確かめた数字", len(want), "合わないもの", bad or "なし")
raise SystemExit(bool(bad))
