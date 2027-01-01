"""記事の下書き、README.md、idea/plan/result.md の数字が、集計表の数字と合っているかを確かめる。
集計表から作った文(WANT)が文書にあるかを見る。WANT にも、理由を付けた例外(KNOWN、NOT_RESULT)にも入っていない数字が残っていても失敗する。
数字を1つずつ書き換えたときに見逃さないことは、fabric/tests/test_check_article.py で確かめる。
区画別の棟数、国別の北当て、香川県の正解の表は、ほかの集計表とも比べる。公開表の inf と、記事が参照する画像も確かめる。
uv run --with numpy --with pandas python fabric/tools/check_article.py
"""
import re
import runpy
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[2]
R = ROOT / "fabric/results"
ART, TOP, RES, RUN, TAB = "article/draft.md", "README.md", "idea/plan/result.md", "fabric/README.md", "fabric/results/README.md"
WIDE = runpy.run_path(str(ROOT / "fabric/tools/wide.py"))
DOCS = {k: (ROOT / k).read_text() for k in (ART, TOP, RES, RUN, TAB)}
# 集計表に無い、Fabric の実行記録の数字。3つの文書は、どれもここの値と照合する
RUN_LOG = [
    "| 香川県 | 両方 | 8分46秒 | 86秒+94秒 | 22秒+56秒 | 22秒+17秒 | 2.2GB |",
    "| 日本全国 | 国土地理院 | 28分 | 24分 | 2分 | 35秒 | 15.8GB |",
    "| 全世界 | Overture | 85分 | 56分 | 21分 | 5分 | 222GB |",
]
RUNS = {k: (time, gb) for k, _, time, *_, gb in (row.strip("| ").split(" | ") for row in RUN_LOG)}
OSM_READ, GSI_READ = 714_325_983, 69_640_616  # 読んだ建物の棟数

jp = pd.read_csv(R / "gsi/japan_cells.csv")
g = pd.read_csv(R / "gsi/japan_group.csv").set_index(["cells_used", "name"])
every, g = g.loc["全部"], g.loc["400棟以上"]
c = pd.read_csv(R / "gsi/japan_confirm.csv").query("part == '下見に使っていない'").set_index("name")
cap = pd.read_csv(R / "gsi/japan_capitals.csv")
foreign = pd.read_csv(R / "gsi/japan_foreign.csv").query("foreign_from == 0.1").set_index("roads")
by_mesh = foreign.loc["all"]  # 升目を単位に選び直した区間
# 文書に載せる区間は、市区町村を単位に選び直したもの
foreign = foreign.assign(**{k + end: foreign[f"{k}town_{end}"] for k in ("", "mate_", "rr_") for end in ("lo", "hi")})
f = foreign.loc["all"]
assert f.rr_lo < 1 < f.rr_hi and foreign.rr_hi["side"] < 1, "比の比の区間は、全部の家では1倍をまたぎ、道が東か西の家だけでは1倍より小さい"
overlap = pd.read_csv(R / "gsi/japan_confirm.csv").query("part == '下見に重なる'").set_index("name")
bases = pd.read_csv(R / "overture/japan_bases.csv").set_index(["size", "kind", "roads", "place"])
b = bases.ratio["40-300"]
wc = pd.read_csv(R / "overture/world_cells.csv")
wg, wg400 = (pd.read_csv(R / "overture/world_group.csv").query("cells_used == @used").set_index("name") for used in ("全部", "400棟以上"))
lat = pd.read_csv(R / "overture/world_latitude.csv").set_index(["lat_band", "place"])
n = pd.read_csv(R / "overture/world_north.csv").set_index(["place", "n"])
n_gsi = pd.read_csv(R / "gsi/japan_north.csv").set_index("n")
nc = pd.read_csv(R / "overture/world_north_countries.csv").set_index("country")
gsi_counts, osm_counts = (pd.read_csv(R / k).set_index(["cell_y", "cell_x"]) for k in ("gsi/japan_counts.csv", "overture/world_counts.csv"))
kagawa_counts, kagawa_group = ({k: pd.read_csv(R / k / f"kagawa_{t}.csv") for k in ("gsi", "overture")} for t in ("counts", "group"))
roofs, roofs_osm = (pd.read_csv(R / k / "kagawa_roofs.csv").set_index(["cell_y", "cell_x"]) for k in ("gsi", "overture"))
w = pd.read_csv(R / "overture/world_countries.csv").set_index("country")
w["pull"] = (w.street_ns * w.street_ew) ** 0.5
big = w[w.cells >= 20]
(GSI_VERSION,), (OSM_VERSION,) = (pd.read_csv(R / f).version.unique() for f in ("gsi/japan_group.csv", "overture/world_group.csv"))
JP, KR, HU, AU, NZ, MW, ZM, ZW = (big.loc[k] for k in ("JPN", "KOR", "HUN", "AUS", "NZL", "MWI", "ZMB", "ZWE"))

border_all = pd.read_csv(R / "overture/world_borders.csv", keep_default_na=False, na_values=[""])
bp = border_all.query("measure == 'ns' and kind == 'border'")
bs = pd.read_csv(R / "overture/world_borders_summary.csv").set_index(["measure", "kind"])


def half_up(v, places):
    """0.825 を 0.83 にする四捨五入。Python の書式は、2進数の誤差で 0.82 になることがある"""
    return Decimal(f"{v:.6g}").quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


def x(v):
    return f"{half_up(v, 2)}倍"


def p(v):
    return f"{half_up(v * 100, 0)}%"


def man(v):
    oku, rest = divmod(int(v), 10**8)
    return f"{oku}億" * (oku > 0) + f"{half_up(rest / 1e4, 0):,}万棟"


def ci(t, name):
    """比と95%区間。t は name の行に ratio、lo、hi がある表"""
    return f"{x(t.ratio[name])}({half_up(t.lo[name], 2)}〜{half_up(t.hi[name], 2)})"


def table(head, *rows):
    """見出しから最後の行までの文。列や行を入れ替えると、数字の意味が変わるので、表はまとめて照合する"""
    return "\n".join([head, f"|{'---|' * (head.count('|') - 1)}", *rows]) + "\n\n"


def ci_n(t):
    """全部の家の南北比、95%区間、棟数。t は *_group.csv の表"""
    return f"{ci(t, 'ns_all')[:-1]}、{man(t.n['ns_all'])})"


def road_split(t):
    """区画別の棟数を合計し、道が北にある家の南北比、道が北の家と南の家で平均した南北比、道の力を出す"""
    s = t.sum()
    north, south = s.S_N / s.N_N, s.S_S / s.N_S
    return x(north), x((north * south) ** 0.5), x((south / north) ** 0.5)


def ns(roads, tail=""):
    """棟数の表から、道の方角が roads にある家の南北比を出す関数。tail は列の名前の末尾"""
    return lambda t: t[[f"S_{r}{tail}" for r in roads]].sum(axis=t.ndim - 1) / t[[f"N_{r}{tail}" for r in roads]].sum(axis=t.ndim - 1)


def wide_ci(t, value, km=100, times=20000):
    """約 km 四方のまとまりを単位に選び直した95%区間の両端。value は、棟数の表から行ごとの値を出す関数"""
    s = t.groupby(WIDE["block"](t, km)).sum().astype(float)
    draw = np.random.default_rng(1).multinomial(len(s), np.full(len(s), 1 / len(s)), size=times)
    return np.quantile(value(pd.DataFrame(draw @ s.to_numpy(), columns=s.columns)), [0.025, 0.975])


def span(ends):
    return "〜".join(str(half_up(v, 2)) for v in ends)


def no_road(t):
    """向きを測れた家のうち、25m以内に道が無い家の割合"""
    s = t[[k for k in t.columns if re.fullmatch("[ENWS]_[ENWSX]", k)]].sum()
    return s[[k for k in s.index if k[-1] == "X"]].sum() / s.sum()


def ratios(t):
    """棟数の表から、*_confirm.csv にある8つの比の(分子, 分母)を出す"""
    return {k: tuple(t[[f"{side}_{r}" for r in roads]].sum(axis=1) for side in (a, b)) for k, (a, b, roads) in WIDE["PICK"].items()}


def bad_counts(name, counts, cells, confirm):
    """棟数の表が、区画別の表と *_confirm.csv に合わない所を返す"""
    if list(counts.index) != list(zip(cells.cell_y, cells.cell_x)):
        return [f"{name}: 区画の並びが区画別の表と違う"]
    out, r = [], ratios(counts)
    for k in ("ns_all", "ew_all", "ns_side"):
        a, b = (v.to_numpy(float) for v in r[k])
        have = (a > 0) & (b > 0)
        off = have != cells[k].notna().to_numpy()
        # 区画別の表は有効数字4桁なので、丸めの分だけは違ってよい
        off[have] |= ~(abs(a[have] / b[have] / cells[k].to_numpy()[have] - 1) <= 5.1e-4)
        if off.any():
            out.append(f"{name}: {k} が区画別の表と違う区画が{off.sum()}")
    for pilot, part in ((0, "下見に使っていない"), (1, "下見に重なる")):
        d = confirm[confirm.part == part].set_index("name")
        for k, v in r.items():
            a, b = (int(s[counts.pilot == pilot].sum()) for s in v)
            if a + b != d.n[k] or not abs(a / b / d.ratio[k] - 1) <= 1e-6:
                out.append(f"{name}: 「{part}」の {k} が confirm の表と違う")
    return out


def bad_kagawa(name, counts, group, public):
    """香川県の正解の表が、全国・全世界の表と、まとめの比に合わない所を返す"""
    counts, out = counts.set_index(["cell_y", "cell_x"]).sort_index(), []
    box = public.query("2669 <= cell_x <= 2688 and 680 <= cell_y <= 691").sort_index()
    enough = counts[counts[[f"{side}_{r}" for side in "SN" for r in "ENWSX"]].sum(axis=1) >= 400]
    if not enough.equals(box):
        out.append(f"{name}: 400棟以上の区画の棟数が、全国・全世界の表と違う")
    for used, t in (("400棟以上", enough), ("全部", counts)):
        d = group[group.cells_used == used].set_index("name")
        total = {k: [int(s.sum()) for s in v] for k, v in ratios(t).items()}
        want = {k: (a / b, a + b) for k, (a, b) in total.items()}
        (north, n_n), (south, n_s) = want["ns_n"], want["ns_s"]
        want |= {"sun": ((north * south) ** 0.5, n_n + n_s), "street": ((south / north) ** 0.5, n_n + n_s)}
        for k, (ratio, houses) in want.items():
            r = d.loc[k]
            if houses != r.n or len(t) != r.cells or not abs(ratio / r.ratio - 1) <= 1e-6 or not r.lo <= r.ratio <= r.hi:
                out.append(f"{name}: 「{used}」の {k} がまとめの表と違う")
    return out


def bad_images(text):
    """記事が参照する画像と、images/minami に置いた画像の食い違いを返す。大きさの上限は Zenn の決まり。
    図を Zenn の画面から載せて、リポジトリの画像を1枚も参照しない記事では調べない"""
    used = set(re.findall(r"!\[[^\]]*\]\((/[^)\s]+)[^)]*\)", text))
    if not used:
        return []
    have = {f"/{f.relative_to(ROOT)}": f for f in (ROOT / "images/minami").glob("[!.]*")}
    out = [f"{ART}: 画像が無い「{k}」" for k in sorted(used - have.keys())] + [f"images/minami: 記事が使っていない「{k}」" for k in sorted(have.keys() - used)]
    return out + [f"images/minami: Zenn に載せられない「{k}」" for k, f in have.items() if not f.read_bytes().startswith(b"\x89PNG") or f.stat().st_size > 3e6]


def ci_country(r, name):
    return f"{x(r[name])}({half_up(r[name + '_lo'], 2)}〜{half_up(r[name + '_hi'], 2)})"


def roof_rows(*names):
    """応用例の表。国土地理院の面積が大きい順に、names の数だけ並べる"""
    one = lambda r: f"{int(r.buildings)}棟、{half_up(r.area / 1e4, 1)}万㎡"
    return table("| 区画の南西の角 | 国土地理院 | OpenStreetMap |", *(f"| 北緯{y / 20:.2f}度、東経{x_ / 20:.2f}度({name}) | {one(r)} | {one(roofs_osm.loc[y, x_])} |"
                 for name, ((y, x_), r) in zip(names, roofs.nlargest(len(names), "area").iterrows())))


def looked_up(text, lat, lon):
    """記事の lookup の入力例と出力例。値が表と合えば記事の文をそのまま返し、合わなければ表から作った文を返す。
    lookup は丸める前の値から表示する。表は有効数字4桁なので、丸める前の値がありうる範囲の両端の表示を許す"""
    y, x_ = int(np.floor(float(lat) * 20)), int(np.floor(float(lon) * 20))
    one, line, want = "{:.2f}倍({:.2f}〜{:.2f})", f'lat = "{lat}"\nlon = "{lon}"\n```\n\n出力の例\n\n```text\n', []
    for t, name in ((jp, f"japan 国土地理院 {GSI_VERSION}"), (wc, f"world OpenStreetMap {OSM_VERSION}")):
        c = t[(t.cell_y == y) & (t.cell_x == x_)].iloc[0]
        want += [c[k + end] for k in ("ns_all", "ns_side", "sun", "street") for end in ("", "_lo", "_hi")]
        line += f"{name} 北緯{y / 20:.2f}〜{(y + 1) / 20:.2f} 東経{x_ / 20:.2f}〜{(x_ + 1) / 20:.2f}\n  南北比 {one}  道が東か西の家だけ {one}  {c.ns_all_n}棟\n  道が北の家と南の家で平均した南北比 {one}  道の力 {one}\n"
    m = re.search(re.escape(line).replace(re.escape("{:.2f}"), r"(\d+\.\d\d)"), text)
    half = [0.5 * 10.0 ** (np.floor(np.log10(v)) - 3) for v in want]
    return m[0] if m and all(s in (str(half_up(v - h, 2)), str(half_up(v + h, 2))) for s, v, h in zip(m.groups(), want, half)) else line.format(*want)


# 香川県で試す手順に書いた正解
kagawa_n = f"{sum(int(t[[k for k in t.columns if '_' in k and k[0] in 'ENWS']].to_numpy().sum()) for t in kagawa_counts.values()):,}棟"
city_hall = [t.set_index(["cell_y", "cell_x"]).loc[(686, 2680)] for t in (jp, wc)]

# 国内
cells, all_cells, unseen = f"{len(jp):,}区画", f"{int(every.cells['ns_all']):,}区画", f"{int(c.cells['ns_all']):,}区画"
share = p((jp.ns_all > 1).mean())
top6 = jp.ns_all.nlargest(6)
N, S, E, W = (c.ratio[k] for k in ("ns_n", "ns_s", "ns_e", "ns_w"))
under, under_ci = int((cap.ns_n < 1).sum()), int((cap.ns_n_hi < 1).sum())
# 向きを測れた棟数。どの建物も、南北か東西のどちらか1つに数えている
osm_n, gsi_n = wg.n["ns_all"] + wg.n["ew_all"], every.n["ns_all"] + every.n["ew_all"]
# 先に試した香川県の周りのうち、下見に重ならず残っている区画
around = gsi_counts.query("2669 <= cell_x <= 2688 and 680 <= cell_y <= 691")
left = around[around.pilot == 0]
kagawa, kagawa_left = len(around), len(left)
no_kagawa_n, no_kagawa_sun, no_kagawa_street = road_split(gsi_counts[gsi_counts.pilot == 0].drop(left.index))
# 国土地理院と OpenStreetMap の両方で400棟以上ある区画。棟数は国土地理院のもの
same = gsi_counts[gsi_counts.index.isin(osm_counts.index)]
same_n, same_sun, same_street = road_split(same)

gsi_flat = gsi_counts.reset_index()
wide_all, wide_north = span(wide_ci(gsi_flat, ns("ENWSX"))), span(wide_ci(gsi_flat[gsi_flat.pilot == 0], ns("N")))
# 両方の地図で測れた区画の棟数。OpenStreetMap の列には _osm を付ける
both = same.join(osm_counts, suffixes=("", "_osm"))
gsi_over_osm = lambda t: ns("N")(t) / ns("N", "_osm")(t)
same_wide, same_osm_wide, maps_wide = (span(wide_ci(both.reset_index(), v)) for v in (ns("N"), ns("N", "_osm"), gsi_over_osm))
unseen_both = both[both.pilot == 0]
seen_n, seen_osm_n = (x(v(unseen_both.sum())) for v in (ns("N"), ns("N", "_osm")))
seen_wide, seen_osm_wide = (wide_ci(unseen_both.reset_index(), v) for v in (ns("N"), ns("N", "_osm")))
assert all(lo < 1 < hi for lo, hi in (seen_wide, seen_osm_wide)), "下見を除いても、道が北にある家の区間は1倍をまたぐ"
same_osm_n, maps_apart = x(ns("N", "_osm")(both.sum())), x(gsi_over_osm(both.sum()))
# 道だけに従う家と、道に関係なく南北に開く家が混ざった町。道が北の家を N に合わせたとき、道が南の家がいくつになるか
side = c.ratio["ns_side"]
pull_n, pull_s, mixed_s = side / N, S / side, side + side / N - 1
base_each = pd.read_csv(R / "overture/japan_bases_each.csv").query("house")
one = base_each.query("kind == 'us' and place == 'in'").set_index("name")[["south", "north"]]
two = one.loc[["嘉手納飛行場", "キャンプ瑞慶覧"]]
assert set(one.sum(axis=1).nlargest(2).index) == set(two.index)
rest = one.drop(two.index).sum()


def base_pairs(kind, times=2000):
    """同じ施設の中と周りを組にした、中の南北比 ÷ 周りの南北比。国境の比較と同じ、マンテル・ヘンツェルの方法でまとめる。
    施設の数、比、施設を選び直した95%区間を返す"""
    t = base_each[base_each.kind == kind].pivot(index="name", columns="place", values=["south", "north"]).fillna(0)
    t = t[(t.south + t.north > 0).all(axis=1)]
    houses = t.sum(axis=1)
    s = np.column_stack([t.south["in"] * t.north["out"] / houses, t.north["in"] * t.south["out"] / houses])
    draw = np.random.default_rng(1).multinomial(len(s), np.full(len(s), 1 / len(s)), size=times) @ s
    return len(s), s[:, 0].sum() / s[:, 1].sum(), np.quantile(draw[:, 0] / draw[:, 1], [0.025, 0.975])


(us_bases, us_pair, us_wide), (sdf_bases, sdf_pair, sdf_wide) = base_pairs("us"), base_pairs("sdf")

# 世界
osm_flat = osm_counts.reset_index().assign(country=wc.country, lat_band=wc.lat_band, side_n=wc.ns_side_n)
few = p((osm_flat.side_n[wc.ns_side.notna()] < 400).mean())
abroad = osm_flat[osm_flat.country != "JPN"]
from_us = {k: p(d.side_n[d.country == "USA"].sum() / d.side_n.sum()) for k, d in abroad.groupby("lat_band")}
s35 = abroad[abroad.lat_band == "S35"]
from_anz = p(s35.side_n[s35.country.isin(["AUS", "NZL"])].sum() / s35.side_n.sum())
no_us = {k: x((d.S_E + d.S_W).sum() / (d.N_E + d.N_W).sum()) for k, d in abroad[abroad.country != "USA"].groupby("lat_band")}
no_road_jp, no_road_abroad, no_road_bands = (p(no_road(t)) for t in (osm_flat[osm_flat.country == "JPN"], abroad, abroad[abroad.lat_band.isin(["N30", "N35", "N40", "S35"])]))
osm_cells, osm_north = f"{int(JP.cells):,}区画", x(JP.sun / JP.street_ns)
rank = int((big.ns_side > JP.ns_side).sum()) + 1
countries = f"{len(big)}の国と地域"
opposite = int(((big.ns_side - 1) * (big.sun - 1) < 0).sum())
corr = f"{big.street_ns.rank().corr(big.street_ew.rank()):.2f}"
africa = wc[wc.country.isin(["MWI", "ZMB", "ZWE"])].groupby("country").lat.agg(["min", "max"])
assert africa["max"].max() < 0, "3か国の区画は、すべて南半球にある"
assert sorted(big.index[(big.pull >= 1.4) & (big.sun >= 1.4)]) == ["JPN", "KOR", "MWI"]
assert sorted(big.index[(big.street_ns >= 1.4) & (big.sun >= 1.4)]) == ["JPN", "MWI"]
# 約100km四方のまとまりで出した区間と、日本の区画を家の多さで分けた表(wide.py が作る)
cw = pd.read_csv(R / "overture/world_countries_wide.csv").set_index("country").loc[big.index]
lw = pd.read_csv(R / "overture/world_latitude_wide.csv").set_index(["lat_band", "place"])
dens, dens_osm = (pd.read_csv(R / k / "japan_density.csv").set_index("quarter") for k in ("gsi", "overture"))
assert all(cw.ns_side_lo[k] < cw.ns_side_hi["JPN"] and cw.ns_side_hi[k] > cw.ns_side_lo["JPN"] for k in ("AFG", "SWE", "KOR", "ROU", "SRB", "BGR", "MDA")), "記事と結果に挙げた国の95%区間は、日本と重なる"
assert cw.index[cw.ns_side_lo > cw.ns_side_hi["JPN"]].tolist() == ["HUN", "SVK"], "日本より95%区間ごと高いのは2か国"
have_ci = cw[cw.ns_side_lo.notna()]
narrow = big.loc[have_ci.index]
far_ns, far_ew = (np.log(big[k]).abs() for k in ("ns_side", "ew_side"))
more_ew, ew_rank = int((far_ew > far_ns).sum()), int((far_ew < far_ew["JPN"]).sum()) + 1
assert cw.ew_over_ns_lo["ZMB"] > 1 and cw.ew_over_ns["MWI"] > 1 > cw.ew_over_ns_lo["MWI"] and cw.ew_over_ns["ZWE"] < 1 < cw.ew_over_ns_hi["ZWE"], "西と南のどちらに大きく偏るかは、ザンビアだけ区間でも決まる"
assert lw.countries["N30", "ほか"] == lw.countries["N35", "ほか"], "国の数は2つの緯度で同じ"
assert dens_osm.ns_n_hi[4] < 1 and (cw.blocks[["KOR", "SVK", "ZWE"]] < 10).all()
assert dens.ns_n_lo[4] < 1 < dens.ns_n_hi[4] and lw.ns_side_lo["N30", "ほか"] < 1 < lw.ns_side_hi["N30", "ほか"], "区間が1倍をまたぐと書いた2つ"
assert (dens.sun > 1.5).all() and dens.street.is_monotonic_increasing and dens_osm.ns_n.is_monotonic_decreasing
# 家が一番少ない組と一番多い組の両方がある、約100km四方のまとまりの中での比較
unseen_cells = gsi_flat[gsi_flat.pilot == 0]
q_, block_ = WIDE["quarter"](unseen_cells), WIDE["block"](unseen_cells)
few_q, many_q = (unseen_cells[q_ == k].groupby(block_[q_ == k])[WIDE["COUNTS"]].sum() for k in (1, 4))
near = few_q.index.intersection(many_q.index)
few_r, many_r = (WIDE["ratios"](t.loc[near].to_numpy(float)) for t in (few_q, many_q))
street_up, north_down = int((many_r["street"] > few_r["street"]).sum()), int((many_r["ns_n"] < few_r["ns_n"]).sum())
# 国土地理院の全区画に重みを付けて、家の多さの分布だけを、OpenStreetMap にもある場所にそろえる(棟数で20等分)
ns_n_ = gsi_counts[[k for k in WIDE["COUNTS"] if k[0] in "SN"]].sum(axis=1)
order = ns_n_.sort_values(kind="stable")
twenty = ((order.cumsum() - order / 2) / order.sum() * 20).astype(int).reindex(ns_n_.index)
weight = ns_n_[same.index].groupby(twenty[same.index]).sum() / ns_n_.groupby(twenty).sum()
like_osm_n, like_osm_sun, like_osm_street = road_split(gsi_counts[WIDE["COUNTS"]].mul(twenty.map(weight).fillna(0), axis=0))
# 面積と条件を変えて数え直した表
th, th_osm = (pd.read_csv(R / k / "japan_thresholds.csv").set_index("limit") for k in ("gsi", "overture"))
th_counts = {k: pd.read_csv(R / k / "japan_thresholds_counts.csv") for k in ("gsi", "overture")}
LIMITS = (("40-300", "今の条件(40〜300㎡)"), ("40-80", "40〜80㎡"), ("80-150", "80〜150㎡"), ("150-300", "150〜300㎡"), ("300-1000", "300〜1,000㎡"), ("fill85", "長方形を埋める割合を85%以下に"), ("road12", "道までの距離を12m以内に"), ("diagonal", "方角の境目から15度以内だけ"))
SIZES = LIMITS[1:5]
big_gsi, big_osm = (t[t.limit == "300-1000"].set_index(["cell_y", "cell_x"])[WIDE["COUNTS"]] for t in th_counts.values())
big_same, big_same_osm = (WIDE["wide"](t.loc[same.index].reset_index(), ["ns_all"]) for t in (big_gsi, big_osm))
big_rest = WIDE["wide"](big_gsi.drop(same.index).reset_index(), ["ns_all"])
assert big_rest["ns_all_lo"] > 1, "国土地理院だけで400棟以上ある区画では、300㎡を超える建物も区間ごと南に偏る"
with_big = (gsi_counts[WIDE["COUNTS"]].sum() + big_gsi.sum())


def below_small(large, small):
    """300㎡を超える建物が400棟以上あるまとまりの数と、そのうち南北比が300㎡以下の建物より小さい数、1倍より小さい数"""
    a, b = (t.groupby(WIDE["block"](t.reset_index()))[WIDE["COUNTS"]].sum() for t in (large, small.loc[large.index]))
    use = a[[k for k in a if k[0] in "SN"]].sum(axis=1) >= 400
    a, b = (WIDE["ratios"](t[use].to_numpy(float))["ns_all"] for t in (a, b))
    return len(a), int((a < b).sum()), int((a < 1).sum())


near_gsi, near_osm = below_small(big_gsi, gsi_counts), below_small(big_osm, osm_counts)
assert near_gsi[0] == near_gsi[1] and near_osm[0] == near_osm[1], "どのまとまりでも、300㎡を超える建物のほうが南北比が小さい"
assert th.ns_all_lo["300-1000"] < 1 < th.ns_all_hi["300-1000"] and th_osm.ns_all_hi["300-1000"] < 1 and big_same["ns_all_hi"] < 1 and big_same_osm["ns_all_hi"] < 1, "300㎡を超える建物の区間が1倍をまたぐのは、国土地理院の全区画だけ"
assert all(t.ns_all_lo[[k for k, _ in LIMITS if k != "300-1000"]].min() > 1 for t in (th, th_osm)), "300㎡までは、どの条件でも区間ごと1倍より上"
assert all(t.ns_all["80-150"] == t.ns_all[[k for k, _ in SIZES]].max() for t in (th, th_osm)), "一番強いのは80〜150㎡"
assert all(th.ns_n_lo[k] < 1 < th.ns_n_hi[k] for k in ("road12", "diagonal")) and th.ns_n_hi["40-80"] < 1 and th_osm.ns_n_hi["40-80"] < 1
# ハンガリー
hu = osm_flat[osm_flat.country == "HUN"]
hu_ns = (hu.S_E + hu.S_W) / (hu.N_E + hu.N_W)
hu_block = WIDE["block"](hu)
hu_big = hu.side_n.groupby(hu_block).sum()
hu_rest = hu[hu_block != hu_big.idxmax()]
hu_rest_ns, hu_big_share = (hu_rest.S_E + hu_rest.S_W).sum() / (hu_rest.N_E + hu_rest.N_W).sum(), p(hu_big.max() / hu_big.sum())
assert (hu_ns > 1).all()
HU_N, HU_E, HU_W, HU_S = (x(WIDE["ratios"](hu[WIDE["COUNTS"]].sum().to_numpy(float))[f"ns_{k}"]) for k in "news")
outline = pd.read_csv(R / "overture/hungary_outlines.csv")
# 南半球の中緯度の内訳
s30, s40 = (abroad[abroad.lat_band == k] for k in ("S30", "S40"))
s30_by = s30.groupby("country")[["S_E", "S_W", "N_E", "N_W"]].sum()
s30_ns = ((s30_by.S_E + s30_by.S_W) / (s30_by.N_E + s30_by.N_W))[s30.groupby("country").size() >= 10]
assert sorted(s30_ns.index) == ["ARG", "AUS", "BRA", "CHL", "ZAF"]
s30_au, s40_anz = p(s30.side_n[s30.country == "AUS"].sum() / s30.side_n.sum()), p(s40.side_n[s40.country.isin(["AUS", "NZL"])].sum() / s40.side_n.sum())


def density_table(t, unit, head):
    return table(head, *(f"| {r.n_min:,}〜{r.n_max:,}{unit} | {r.cells:,} | {' | '.join(ci_country(r._asdict(), k) for k in ('ns_n', 'sun', 'street'))} |" for r in t.itertuples()))


def limits_table(t):
    return table("| 数えた建物 | 南か北に開いた棟数 | 南北比 | 東西比 | 道が北の家の南北比 | 道が北の家と南の家で平均した南北比 | 道の力 |",
                 *(f"| {name} | {man(r.n)} | {' | '.join(ci_country(r, k) for k in ('ns_all', 'ew_all', 'ns_n', 'sun', 'street'))} |" for k, name in LIMITS for r in [t.loc[k]]))


def both_ways(*names):
    """国ごとの南北比と東西比の表。区間は約100km四方のまとまりで出したもの"""
    return table("| 国 | 南北比 | 東西比 |", *(f"| {name} | {ci_country(cw.loc[k], 'ns_side')} | {ci_country(cw.loc[k], 'ew_side')} |" for k, name in names))


def pair(k):
    return f"{x(cw.ns_side[k])}と{x(cw.ew_side[k])}"


BANDS = (("N30", "北緯30〜35度"), ("N35", "北緯35〜40度"), ("N40", "北緯40〜45度"))
WEST = (("HUN", "ハンガリー"), ("SVK", "スロバキア"), ("AFG", "アフガニスタン"), ("SWE", "スウェーデン"), ("ROU", "ルーマニア"), ("KOR", "韓国"), ("JPN", "日本"), ("DNK", "デンマーク"), ("ZMB", "ザンビア"), ("ZWE", "ジンバブエ"), ("MWI", "マラウイ"))
DENSITY_HEAD = "| 1区画の棟数 | 区画 | 道が北の家の南北比 | 道が北の家と南の家で平均した南北比 | 道の力 |"
outline_ns = [hu_ns[(hu.cell_y == r.cell_y) & (hu.cell_x == r.cell_x)].iloc[0] for r in outline.drop_duplicates("place").itertuples()]
ROADS = (("JPN", "日本"), ("GBR", "イギリス"), ("DEU", "ドイツ"))

# 北当て
PLACES = ("日本", "海外の北半球", "海外の北緯30〜45度")
hit = {(who, m): p(n.south_median[who, m]) for who in PLACES for m in (10, 100, 300, 1000)}
over = {who: (int(n.south_over90[who, 300]), int(n.cells[who, 300])) for who in PLACES}
short = {who: int(n.short[who, 1000]) for who in PLACES}
over_share = {who: p(a / b) for who, (a, b) in over.items()}
MID = "海外の北緯30〜45度"
mid = abroad[abroad.lat_band.isin(["N30", "N35", "N40"])]
assert len(mid) == over[MID][1], "北当ての表の北緯30〜45度は、区画別の表の同じ緯度の海外と同じ区画"
mid_us, jp_mid = p((mid.country == "USA").mean()), int(osm_flat[osm_flat.country == "JPN"].lat_band.isin(["N30", "N35", "N40"]).sum())
in_mid = f"うち北緯30〜45度では{hit[MID, 300]}"
hit_in = nc.south_median.map(p)
osm_jp = wc[wc.country == "JPN"]
notch_gsi, notch_osm = ((d.notched * d.n_house).sum() / d.n_house.sum() for d in (jp, osm_jp))
walk = "、".join(f"約{round(300 / v / 50) * 50}軒" for v in (notch_gsi, notch_osm))


def ci_border(m, kind):
    s = bs.loc[(m, kind)]
    return f"{x(s['median'])}({half_up(s.lo, 2)}〜{half_up(s.hi, 2)})、{int(s.pairs)}組"


def off_border(m, kind):
    s = bs.loc[(m, kind)]
    return f"{int(s.with_interval)}組のうち{int(s.off_one)}組"


bc = pd.read_csv(R / "overture/world_borders_counts.csv", keep_default_na=False).query("band == 0")
side_ns = bc.assign(n=bc[["S_E", "S_W", "N_E", "N_W"]].sum(axis=1)).groupby(["a", "b", "side"]).n.sum().unstack().dropna()
enough = int((side_ns.min(axis=1) >= 400).sum())
br = pd.read_csv(R / "overture/world_borders_run.csv").iloc[0]


def border_extra(measure, times=2000):
    """本物の国境の差が、両国の偽の国境の差の平均より何倍大きいか。差は、1倍からの離れ方(向きは問わない)を対数で測る。
    組の数、1倍より大きい組の数、中央値、組を選び直した95%区間、ドイツが入る組の数を返す"""
    t = border_all[border_all.measure == measure].assign(far=lambda d: np.log(d["diff"]).abs()).set_index(["a", "b"])
    fake = t[t.kind == "inside"].far.groupby(level=["a", "b"]).agg(["mean", "size"]).query("size == 2")["mean"]
    extra = (t[t.kind == "border"].far - fake).dropna()
    germany = sum("DE" in pair for pair in extra.index)
    extra = extra.to_numpy()
    draw = np.median(extra[np.random.default_rng(1).integers(0, len(extra), (times, len(extra)))], axis=1)
    return len(extra), int((extra > 0).sum()), np.exp(np.median(extra)), np.exp(np.quantile(draw, [0.025, 0.975])), germany


extra = {m: border_extra(m) for m in ("ns", "ew", "pull")}
assert all(k == bs.pairs[m, "border_matched"] and lo < 1 < hi for m, (k, _, _, (lo, hi), _) in extra.items()), "組は「国をそろえた組」と同じで、どの区間も1倍をまたぐ"
nsb, few_border = bs.loc[("ns", "border")], int((bp.places < 5).sum())
borders = [
    *(table(head, *(f"| {name}の差 | {ci_border(m, 'border' + used)} | {ci_border(m, 'inside' + used)} |" for m, name in (("ns", "南北比"), ("ew", "東西比"), ("pull", "道の力")))) for head, used in (("| | 本物の国境 | 偽の国境 |", ""), ("| 国をそろえた組 | 本物の国境 | 偽の国境 |", "_matched"))),
    "国をそろえた{}組で、本物の国境の差から、両国の偽の国境の差の平均を、対数で引いた。南北比の上乗せの中央値は{}({})で、1倍より大きいのは{}組。".format(extra["ns"][0], x(extra["ns"][2]), span(extra["ns"][3]), extra["ns"][1]),
    "東西比は{}組で{}({})、道の力は{}組で{}({})。どれも95%区間が1倍をまたぐ".format(*(v for m in ("ew", "pull") for v in (extra[m][0], x(extra[m][2]), span(extra[m][3])))),
    f"南北比の{extra['ns'][0]}組のうち{extra['ns'][4]}組にドイツが入り、1組ごとの値のばらつきも",
    f"国境から20km以内の家は{half_up(br.near / 1e4, 0)}万棟で、争いのある国境に近い{half_up(br.disputed / 1e4, 0)}万棟と、どちらの側か決まらない{half_up(br.undecided / 1e4, 0)}万棟は除いた",
    f"{int(nsb.with_deep)}組のうち{int(nsb.same_way_as_deep)}組で同じ", f"南北比の差は{x(bs['median']['ns', 'border_similar'])}、東西比の差は{x(bs['median']['ew', 'border_similar'])}で", f"両側とも20km以内に広げると{x(bs['median']['ns', 'border20'])}と{x(bs['median']['ew', 'border20'])}。",
    "| 国境 | 南北比 | 同じ場所どうしの比の比 |\n|---|---|---|\n| ベルギー / オランダ |", *(f"| {r.a_ja} / {r.b_ja} | {x(r.ratio_a)} / {x(r.ratio_b)} | {x(r['diff'])}({half_up(r.lo, 2)}〜{half_up(r.hi, 2)}) |" for _, r in bp[bp.places >= 5].iterrows()), f"5か所以上ある{int((bp.places >= 5).sum())}組の南北比",
    f"外れたのは{off_border('ns', 'border')}で", f"偽の国境では{off_border('ns', 'inside')}。", f"本物で{x(nsb.beyond_noise)}、偽物で{x(bs.beyond_noise['ns', 'inside'])}になる", f"本物で{off_border('ew', 'border')}、偽物で{off_border('ew', 'inside')}が外れ", f"差は{x(bs.beyond_noise['ew', 'border'])}と{x(bs.beyond_noise['ew', 'inside'])}になる",
    f"10km以内の家が両側とも400棟以上ある組は{enough}あったが、{enough - len(bp)}組は同じ場所に", f"1か所しか無い組が{int((bp.places == 1).sum())}つあり", f"{len(bp)}のうち{few_border}を占める",
]
# 結果(result.md)だけに書いた数字
spot = jp.loc[top6.index]
spot_lat = "〜".join(sorted({f"{v:.1f}" for v in (spot.lat.min(), spot.lat.max())}))
gsi_few, osm_few = (int(t.n["ns_all"] - u.n["ns_all"]) for t, u in ((every, g), (wg, wg400)))
cap_mid = cap[["ns_all", "ns_side", "ns_n", "sun", "street"]].median().map(x)
IN_US, IN_SDF, OUT_US, OUT_SDF = ("us", "all", "in"), ("sdf", "all", "in"), ("us", "all", "out"), ("sdf", "all", "out")
top_countries = big.replace({"country_ja": {"大韓民国": "韓国"}}).nlargest(6, "ns_side").set_index("country_ja").ns_side
small, large = bases.loc["40-300"], bases.loc["40-1000"]
NORTH = [n_gsi, *(n.loc[k] for k in (*PLACES, "海外の南半球"))]
same_place = (f"国土地理院で{same_n}({same_wide})、OpenStreetMap で{same_osm_n}({same_osm_wide})", f"OpenStreetMap の{maps_apart}({maps_wide})")
result = [
    f"ほかの地域より{p(1 - f.ratio_of_ratio)}ほど小さいが、95%区間は1倍をまたぐ",
    # 1節
    f"国土地理院の建物{GSI_READ:,}棟を読み", f"400棟以上ある{cells}、{man(g.n['ns_all'])}の合計", f"区画ごとの中央値は{x(g['median']['ns_all'])}。", f"北海道の内陸({'、'.join(map(x, jp.ns_all.nsmallest(2)))})など",
    f"(北緯{spot_lat}度、東経{spot.lon.min():.1f}〜{spot.lon.max():.1f}度)で、{half_up(top6.min(), 1)}〜{half_up(top6.max(), 1)}倍。", f"含めた全{all_cells}で", f"、{cells}で{half_up(no_road(gsi_flat) * 100, 1)}%。",
    f"400棟に満たない区画は{int(every.cells['ns_all']) - len(jp):,}あり、南か北に開いた建物{man(gsi_few)}を落とした", f"{len(cap)}都道府県の県庁所在地を下見と",
    f"{int((cap.ns_all > 1).sum())}市すべてで南が多く、中央値は{cap_mid.ns_all}、道が東か西の家だけで{cap_mid.ns_side}(", f"最大は{cap.city[cap.ns_all.idxmax()]}、最小は{cap.city[cap.ns_all.idxmin()]}で",
    f"国土地理院の{cells}\n" + limits_table(th), f"OpenStreetMap の日本の{osm_cells}\n" + limits_table(th_osm),
    f"**300㎡までの3つの帯では、どちらの地図でも南に偏る。300〜1,000㎡の建物では、合計すると南への偏りが見えない。** 国土地理院では{ci_country(th.loc['300-1000'], 'ns_all')}で、95%区間が1倍をまたぐ。OpenStreetMap では{ci_country(th_osm.loc['300-1000'], 'ns_all')}で、区間の全体が1倍より小さい",
    f"**300〜1,000㎡の建物がどちらに開くかは、場所で変わる**(結果を見た後に足した比べ方)。両方の地図で400棟以上ある{len(same):,}区画にそろえると、国土地理院で{ci_country(big_same, 'ns_all')}、OpenStreetMap で{ci_country(big_same_osm, 'ns_all')}となり、2つの地図の差は縮む。国土地理院だけで400棟以上ある残りの{big_rest['cells']:,}区画では{ci_country(big_rest, 'ns_all')}で、南に開いた建物のほうが多い。国土地理院の{x(th.ns_all['300-1000'])}は、この2つを合わせた値",
    f"300〜1,000㎡で南か北に開いた建物が400棟以上ある約100km四方のまとまりは、国土地理院で{near_gsi[0]}、OpenStreetMap で{near_osm[0]}ある。そのすべてで、300〜1,000㎡の建物のほうが300㎡以下の建物より南北比が小さい。ただし、300〜1,000㎡の南北比が1倍を下回るのは、国土地理院で{near_gsi[2]}、OpenStreetMap で{near_osm[2]}にとどまる",
    "施設の周りの300〜1,000㎡の建物は、米軍基地で{}、自衛隊の施設で{}だった。この「北に開く」".format(*(x((bases.south["40-1000", *k] - bases.south["40-300", *k]) / (bases.north["40-1000", *k] - bases.north["40-300", *k])) for k in (OUT_US, OUT_SDF))),
    f"300〜1,000㎡の建物も足すと、国土地理院の{x(g.ratio['ns_all'])}は{x(ns('ENWSX')(with_big))}になる", f"長方形を埋める割合と方角の境目の条件を変えても、南北比は国土地理院で{x(th.ns_all['fill85'])}と{x(th.ns_all['diagonal'])}、OpenStreetMap で{x(th_osm.ns_all['fill85'])}と{x(th_osm.ns_all['diagonal'])}で、南への偏りは残る",
    "道の力は、3つの条件のどれを変えるかで、国土地理院で{}〜{}、OpenStreetMap で{}〜{}と動く。1倍より大きいことは変わらない".format(*(f(t.street[["fill85", "road12", "diagonal"]]) for t in (th, th_osm) for f in (lambda v: half_up(v.min(), 2), lambda v: x(v.max())))),
    f"国土地理院の地図で道が北にある家は、12m以内にすると{ci_country(th.loc['road12'], 'ns_n')}、方角の境目に近い建物だけにすると{ci_country(th.loc['diagonal'], 'ns_n')}で、どちらも95%区間が1倍をまたぐ。", f"40〜80㎡の建物では、道が北にある家は国土地理院で{x(th.ns_n['40-80'])}、OpenStreetMap で{x(th_osm.ns_n['40-80'])}と、北に開いた家のほうが多い",
    f"同じ{cells}でも、300〜1,000㎡の建物に限ると{x(th.ns_all['300-1000'])}で、南への偏りは見えない",
    # 2節
    f"米軍基地の周り)に重なる区画を除いた{unseen}の合計。", f"下見に重なる{int(overlap.cells['sun'])}区画では{x(overlap.ratio['sun'])}と{x(overlap.ratio['street'])}。", f"OpenStreetMap の日本({osm_cells})では", f"国土地理院の地図で測った{len(cap)}の県庁所在地",
    f"測り直した{len(cap)}市の中央値は、道が北で{cap_mid.ns_n}、道が北の家と南の家で平均した南北比{cap_mid.sun}、道の力{cap_mid.street}。", f"同じ{x(side)}を当てはめると", f"南北に{half_up(side, 2)}対1で開く", f"道が北の家を{x(N)}に合わせると", f"√(N×S) は{x(side)}より",
    # 3節
    f"全世界を{RUNS['全世界'][0]}で処理", f"OpenStreetMap から来た建物{OSM_READ:,}棟を読み", f"400棟以上ある{len(wc):,}区画、{len(w)}の国と地域が", f"400棟に満たない区画は{int(wg.cells['ns_all']) - len(wc):,}あり、南か北に開いた建物{man(osm_few)}({osm_few:,}棟)を落とした",
    f"落とした区画を含めた全{int(wg.cells['ns_all']):,}区画の南北比は{ci_n(wg)}で、400棟以上の{len(wc):,}区画は{ci_n(wg400)}だった", f"上は{'、'.join(name + str(half_up(v, 2)) for name, v in top_countries.items())}など",
    f"区間を出せた{len(have_ci)}の国と地域のうち、95%区間が1倍より上にあるのは{int((have_ci.ns_side_lo > 1).sum())}、下にあるのは{int((have_ci.ns_side_hi < 1).sum())}。", f"同じ{len(narrow)}のうち{int((narrow.ns_side_lo > 1).sum())}と{int((narrow.ns_side_hi < 1).sum())}だった。", f"{countries}の順位の相関は",
    f"{int((big[['street_ns', 'street_ew']] < 1).all(axis=1).sum())}か国は両方とも1倍より下、{int((big[['street_ns', 'street_ew']] > 1).all(axis=1).sum())}か国は両方とも1倍より上",
    f"{countries}のうち日本、韓国、マラウイだけ", f"(区画ごとの値の中央値)は、20区画以上ある国だけでも{int(big.notched.min() * 10) / 10}〜{int(big.notched.max() * 10) / 10}台と違う", f"ハンガリーの{HU.ns_side:.0f}倍前後",
    # 4節
    table("| 場所 | 南北比 | 南か北に開いた棟数 |", *(f"| {name} | {ci(small, k)} | {int(small.south[k] + small.north[k]):,} |" for name, k in (("米軍基地の中", IN_US), ("その周り1.5km", OUT_US), ("自衛隊の施設の中", IN_SDF), ("その周り1.5km", OUT_SDF)))),
    *(f"{name}の中は{half_up(small.drop_one_min[k], 2)}〜{x(small.drop_one_max[k])}" for name, k in (("米軍基地", IN_US), ("自衛隊の施設", IN_SDF))), f"300〜1,000㎡を足しても、{x(large.ratio[IN_US])}と{x(large.ratio[IN_SDF])}。",
    f"米軍で{p(small.no_road[IN_US])}、自衛隊で{p(small.no_road[IN_SDF])}の建物が", "(中が{}棟と{}棟)".format(*(int(small.south[k, "side", "in"] + small.north[k, "side", "in"]) for k in ("us", "sdf"))),
    *(f"{name}は中{ci(small, (k, 'none', 'in'))}と外{ci(small, (k, 'none', 'out'))}" for name, k in (("米軍基地", "us"), ("自衛隊の施設", "sdf"))),
    f"中の南北比は周りの南北比の、米軍基地({us_bases}施設)で{x(us_pair)}({span(us_wide)})、自衛隊の施設({sdf_bases}施設)で{x(sdf_pair)}({span(sdf_wide)})",
    # 5節
    f"10%以上の{int(f.meshes)}升目({int(f.towns)}市区町村)", f"2020年国勢調査の外国人の割合で地域を分け、国土地理院の地図(2026年11月の版)で南北比を比べた。その差は{half_up((1 - f.ratio_of_ratio) * 100, 0)}〜{p(1 - foreign.ratio_of_ratio['side'])}で",
    "全部の家では95%区間が1倍をまたぐので、差があるとは言い切れない。道が東か西の家だけでは、区間の全体が1倍より小さい", f"まとめて1つと数えるので、全部の家では{int(f.town_units)}単位になる",
    f"全部の家で{int(f.dropped)}組、道が東か西の家だけで{int(foreign.dropped['side'])}組を、両側から外した", f"全部の家で相手に使った{int(f.mates):,}升目のうち{int(f.mates_reused)}は2つ以上の組で使っていて、多いものは{int(f.mate_most_used)}組で使っている", f"升目を単位にすると、全部の家の比の比は{half_up(by_mesh.rr_lo, 3)}〜{half_up(by_mesh.rr_hi, 3)}になる",
    table("| | 外国人10%以上 | 同じ市区町村の5%未満 | 比の比 |", *(f"| {name} | {ci(foreign, k)} | {x(r.mate_ratio)}({half_up(r.mate_lo, 2)}〜{half_up(r.mate_hi, 2)}) | {half_up(r.ratio_of_ratio, d)}({half_up(r.rr_lo, d)}〜{half_up(r.rr_hi, d)}) |" for name, k, d in (("全部の家", "all", 3), ("道が東か西の家だけ", "side", 2)) for r in [foreign.loc[k]])),
    # 6節
    table("| 選んだ軒数 | 日本(国土地理院、{:,}区画) | 日本(OpenStreetMap、{:,}区画) | 海外の北半球({:,}区画) | うち北緯30〜45度({:,}区画) | 海外の南半球({:,}区画) |".format(*(int(t.cells[300]) for t in NORTH)),
          *(f"| {m:,} | {' | '.join(p(t.south_median[m]) for t in NORTH)} |" for m in (10, 100, 300, 1000))),
    "300軒で9割以上当たる区画は、日本(OpenStreetMap)で{}、海外の北半球で{}、うち北緯30〜45度で{}。".format(*over_share.values()), f"日本の{over['日本'][1]:,}区画のうち{jp_mid:,}が入る北緯30〜45度", f"海外のこの緯度の区画は、{mid_us}がアメリカ",
    "日本の国土地理院で{:,}、OpenStreetMap で{:,}、海外の北半球で{:,}、うち北緯30〜45度で{:,}、南半球で{:,}。".format(*(int(t.short[1000]) for t in NORTH)), f"300軒で{p(NORTH[4].sunny_median[300])}にしか",
    f"日本でも300軒で9割に届かない区画が、国土地理院で{len(jp):,}のうち{len(jp) - int(n_gsi.south_over90[300]):,}({p(1 - n_gsi.south_over90[300] / len(jp))})ある",
    # 8節
    f"ベルギーとフランスは下の端が{half_up(bp.set_index(['a', 'b']).lo['BE', 'FR'], 3)}倍", f"国境でも{x(HU.ns_side)}という",
]

WANT = {
    ART: [
        f"OpenStreetMap の建物 {man(OSM_READ)}", f"国土地理院の地図の **{man(GSI_READ)}", f"この記事で使った `{OSM_VERSION}`", f"Overture Maps `{OSM_VERSION}`", f"{len(cap)}都道府県の県庁所在地", f"南と北に{half_up(side, 2)}対1で開く",
        f"それぞれ{man(osm_n)}と{man(gsi_n)}",
        f"国土地理院の地図で日本を測ると、南に開いた形の家が、北に開いた家の **{x(g.ratio['ns_all'])}**ありました", f"400棟以上ある{cells}を合計した値です。この{cells}の{share}で", f"含めた{all_cells}の合計では、{x(every.ratio['ns_all'])}です",
        f"400棟以上ある{cells}を合計すると、南北比は{x(g.ratio['ns_all'])}(95%区間 {half_up(g.lo['ns_all'], 2)}〜{half_up(g.hi['ns_all'], 2)})", f"東西比は{x(g.ratio['ew_all'])}",
        f"含めた{all_cells}の合計では、南北比は{ci(every, 'ns_all')}", f"{half_up(top6.min(), 1)}〜{half_up(top6.max(), 1)}倍でした",
        table(f"| 建物の面積 | 国土地理院({cells}) | OpenStreetMap({osm_cells}) |", *(f"| {name} | {ci_country(th.loc[k], 'ns_all')} | {ci_country(th_osm.loc[k], 'ns_all')} |" for k, name in SIZES)),
        f"300㎡までは、どの大きさでも南に偏っています。300〜1,000㎡では、国土地理院の95%区間が1倍をまたぎ、OpenStreetMap では北に開いた建物のほうが多く", f"300〜1,000㎡の建物も足すと、国土地理院の{x(g.ratio['ns_all'])}は{x(ns('ENWSX')(with_big))}になります",
        f"両方の地図で400棟以上ある{len(same):,}区画にそろえると、300〜1,000㎡の南北比は、国土地理院で{ci_country(big_same, 'ns_all')}、OpenStreetMap で{ci_country(big_same_osm, 'ns_all')}となり、どちらも北に開いた建物のほうが多くなります。一方、国土地理院だけで400棟以上ある残りの{big_rest['cells']:,}区画では{ci_country(big_rest, 'ns_all')}で、南に開いた建物のほうが多くなります。国土地理院の{x(th.ns_all['300-1000'])}は、この2つを合わせた値",
        f"国土地理院の地図で、300〜1,000㎡の建物が400棟以上ある約100km四方のまとまりは{near_gsi[0]}あります。そのすべてで、300〜1,000㎡の建物のほうが、300㎡以下の建物より南北比が小さく",
        f"国土地理院の同じ{cells}で変えてみました。建物が長方形を埋める割合の上限を93%から85%に下げると{x(th.ns_all['fill85'])}でした。矢印の向きが、北東や南西など方角の境目から15度以内にある、紛らわしい建物だけを数えると{x(th.ns_all['diagonal'])}です。どちらでも、南への偏りは残りました",
        f"この上限を12mに縮め、それより遠い道は無いものとして計算し直しました。使ったのは、下見の区画も含めた国土地理院の{cells}です。道が北の家と南の家で平均した南北比は{x(th.sun['40-300'])}から{x(th.sun['road12'])}に、道の力は{x(th.street['40-300'])}から{x(th.street['road12'])}に上がりました。道が北にある家の南北比は、{x(th.ns_n['40-300'])}から{ci_country(th.loc['road12'], 'ns_n')}に下がり、95%区間が1倍をまたぎます",
        f"先ほどの{cells}から", f"除いた**{unseen}**です", f"道が北で{x(N)}、東{x(E)}、西{x(W)}、南{x(S)}", f"道が南にある家では、{x(S)}に", f"国土地理院の地図でこの{unseen}を合計",
        f"**道が北の家と南の家で平均した南北比** = √(N × S) = {x(c.ratio['sun'])}", f"**道の力** = √(S ÷ N) = {x(c.ratio['street'])}", f"国土地理院と OpenStreetMap の両方で400棟以上ある{len(same):,}区画にそろえると、道が北にある家の南北比は、{same_place[0]}でした", f"この{len(same):,}区画には、先ほど除いた下見の{int(both.pilot.sum())}区画も入っています。それを除いた{len(unseen_both):,}区画でも{seen_n}と{seen_osm_n}で", f"国土地理院の値は {same_place[1]}あり", f"道が東か西にある家でも、南北比は{x(E)}と{x(W)}ある", f"図の4つの値と、{x(c.ratio['sun'])}、{x(c.ratio['street'])}は", f"{unseen}のうち{kagawa_left}区画",
        f"道が北の家と南の家で平均した南北比は{x(JP.sun)}、道の力は{x(JP.street_ns)}で", f"OpenStreetMap で400棟以上を測れたのは{osm_cells}だけ", f"道が北にある家の南北比は{under}か所で1倍を下回りました", f"小さいのは{under_ci}か所です",
        f"米軍基地の中{x(b['us', 'all', 'in'])}、その周り{x(b['us', 'all', 'out'])}、自衛隊の施設の中{x(b['sdf', 'all', 'in'])}、その周り{x(b['sdf', 'all', 'out'])}",
        f"米軍は中{x(b['us', 'none', 'in'])}と外{x(b['us', 'none', 'out'])}、自衛隊は中{x(b['sdf', 'none', 'in'])}と外{x(b['sdf', 'none', 'out'])}",
        f"{int(f.meshes)}の地域", "欠けのある建物の数が近いものを3つまで選びました", "使うのは、南か北に開いた家が400棟以上ある、約5km四方の区画だけです", "南か北に開いた家が400棟以上ある区画での、正答率の中央値", f"外国人の多い地域が{x(f.ratio)}、相手が{x(f.mate_ratio)}です",
        table("| 緯度 | 日本 | 同じ緯度のほかの国 |", *(f"| {name} | {ci_country(lw.loc[(k, '日本')], 'ns_side')} | {ci_country(lw.loc[(k, 'ほか')], 'ns_side')} |" for k, name in BANDS), f"| 南緯35〜40度 | — | {ci_country(lw.loc[('S35', 'ほか')], 'ns_side')} |"), f"南緯35〜40度では{x(lat.ns_side['S35', 'ほか'])}です",
        f"20区画以上ある{countries}", f"オーストラリア({x(AU.ns_side)})やニュージーランド({x(NZ.ns_side)})",
        f"ハンガリーは表の計算で{x(HU.ns_side)}、縦軸で{x(HU.sun)}、オーストラリアは{x(AU.ns_side)}と{x(AU.sun)}",
        f"南北の家で{x(JP.street_ns)}、東西の家で{x(JP.street_ew)}なので、平均は{x(JP.pull)}",
        table("| 国 | 道の側に開いた家 | 道の反対側に開いた家 |", *(f"| {name} | {p(w.to_road[k])} | {p(w.from_road[k])} |" for k, name in ROADS)), f"{countries}の順位がほぼ同じでした(順位相関{corr})",
        f"{countries}のうち日本、韓国、マラウイだけ", f"韓国は{x(KR.street_ns)}に下がり", f"マラウイは南緯{-africa['max']['MWI']:.0f}〜{-africa['min']['MWI']:.0f}度", f"平均した南北比は{x(MW.sun)}でした", f"ジンバブエ({x(ZW.sun)})とザンビア({x(ZM.sun)})",
        f"OpenStreetMap を使い、南か北に開いた家が400棟以上ある{osm_cells}で、欠けのある家を無作為に300軒ずつ選ぶと、正答率の中央値は{hit['日本', 300]}、9割以上当たる区画は{over_share['日本']}でした。同じことを海外の北半球でやると、中央値は{hit['海外の北半球', 300]}です。日本とほぼ同じ北緯30〜45度に絞ると{hit[MID, 300]}で", f"日本は300軒で{hit['日本', 300]}、海外の北半球は{round(n.loc['海外の北半球'].south_median.mean() * 10) * 10}%前後",
        table("| 選んだ軒数 | 日本 | 海外の北半球 | うち北緯30〜45度 | でたらめ |", *(f"| {m:,}軒 | {bold}{hit['日本', m]}{bold} | {hit['海外の北半球', m]} | {hit[MID, m]} | 25% |" for m, bold in ((10, ""), (100, ""), (300, "**"), (1000, ""))), f"| 300軒で9割以上当たる区画 | {' | '.join(over_share.values())} | — |"),
        "日本では{1:,}のうち{0:,}({2})、海外の北半球では{4:,}のうち{3:,}({5})".format(*over["日本"], over_share["日本"], *over["海外の北半球"], over_share["海外の北半球"]),
        f"{hit['日本', 300]}は真ん中の区画の値で、どの区画でも{hit['日本', 300]}当たるわけではありません", f"ほぼすべて入る北緯30〜45度だけの値も足しました。この緯度の{over[MID][1]:,}区画のうち{mid_us}はアメリカ",
        f"日本では{osm_cells}のうち{short['日本']}、海外の北半球では{over['海外の北半球'][1]:,}区画のうち{short['海外の北半球']:,}、そのうち北緯30〜45度では{over[MID][1]:,}区画のうち{short[MID]:,}です",
        f"韓国({hit_in['KOR']})やハンガリー({hit_in['HUN']})", f"イギリスは{hit_in['GBR']}、アメリカは{hit_in['USA']}", f"ニュージーランドでは{hit_in['NZL']}",
        f"国土地理院の地図では約{p(notch_gsi)}、OpenStreetMap の日本では約{p(notch_osm)}", f"それぞれ{walk}を見る計算", f"南北比が{x(c.ratio['ns_side'])}で、この平均の{x(c.ratio['sun'])}とは",
        f"{cells}を約100km四方のまとまりごとに選び直すと、{x(g.ratio['ns_all'])}の95%区間は{wide_all}倍に", f"多く**なりました({x(N)}。約100km四方のまとまりで選び直した95%区間は{wide_north}倍)",
        f"道が東か西にある家の南北比{x(side)}が", f"北にあれば{half_up(pull_n, 2)}分の1に下げ、南にあれば{x(pull_s)}に", f"もとの南北比が{x(side)}ではない", f"道が北の家が{x(N)}になるように混ぜると、道が南の家は{x(mixed_s)}になる計算です。実際の{x(S)}に近い", f"√(N × S) は{x(side)}よりも1倍に近づきます。{x(c.ratio['sun'])}は、",
        f"中の南北比は、米軍で周りの{x(us_pair)}、自衛隊で{x(sdf_pair)}でした", "これは、2020年の国勢調査で分けた別々の地域を、国土地理院の今の地図で比べた差です",
        f"米軍基地の中で南か北に開いていた{int(one.to_numpy().sum())}棟のうち、{int(two.to_numpy().sum())}棟は", f"除いた{int(rest.sum())}棟でも{x(rest.south / rest.north)}で",
        f"割ると{half_up(f.ratio_of_ratio, 3)}倍(95%区間 {half_up(f.rr_lo, 3)}〜{half_up(f.rr_hi, 3)})で、外国人の多い地域のほうが約{p(1 - f.ratio_of_ratio)}小さいだけでした。区間は1倍をまたぐので、差があるとは言い切れません",
        f"北緯30〜35度では使った家の{from_us['N30']}、35〜40度では{from_us['N35']}がアメリカの家です", f"アメリカを除くと{no_us['N30']}と{no_us['N35']}に", f"南緯35〜40度では、{from_anz}がオーストラリアとニュージーランドの家です", f"日本では{no_road_jp}、表と同じ緯度のほかの国では{no_road_bands}が", f"南か北に開いた家は、{few}の区画で400棟に",
        f"**{kagawa_n}で食い違いは0**", lambda text: looked_up(text, "35.0116", "135.7681"), f"全国の{x(g.ratio['ns_all'])}ほどは",
        table("| 範囲 | 時間 | Spark が読んだ量 |", *(f"| {name} | {b}{RUNS[k][0]}{b} | {RUNS[k][1]} |" for k, name, b in (("香川県", "香川県(2つの地図)", ""), ("日本全国", "日本全国(国土地理院)", ""), ("全世界", "全世界(OpenStreetMap)", "**")))), f"Spark が読んだ量は{RUNS['全世界'][1]}で",
        f"描かれるのは、{len(wc):,}区画のうち1万点だけです",
        roof_rows("倉敷市の水島", "高松市の東側", "坂出市と宇多津町のあたり"), f"国土地理院の{roofs.buildings.sum():,}棟に対して{roofs_osm.buildings.sum():,}棟でした",
        f"{len(w)}の国と地域の比と95%区間", f"道を付けた{len(wc):,}区画でも{-(-len(wc) // 100)}万行を超えません",
        f"```text\n南北比 {x(city_hall[0].ns_all)}  {int(city_hall[0].ns_all_n)}棟\n```",
        f"ハンガリーが{x(HU.ns_side)}で一番高く、韓国は{x(KR.ns_side)}、日本は{x(JP.ns_side)}です", f"日本は{rank}番目ですが", f"イギリスの{x(big.street_ns['GBR'])}(南北の家)や{x(big.street_ew['GBR'])}(東西の家)",
        f"南緯35〜40度では、**北**に開きます。ただし、そこで数えた家の{from_anz}は、オーストラリアとニュージーランド", f"同じ場所だけを合計すると、道の力は{same_street}で、OpenStreetMap と同じ値になりました。一方、道が北の家と南の家で平均した南北比は{same_sun}で、OpenStreetMap との差は残りました",
        f"{len(unseen_cells):,}区画を、南か北に開いた家の少ない順に", density_table(dens, "棟", "| 1区画の家の数 | 区画の数 | 道が北にある家の南北比 | 道が北の家と南の家で平均した南北比 | 道の力 |"),
        f"一番多い組では、道が北にある家の南北比が{x(dens.ns_n[4])}になり、北に開いた家のほうが多くなりました。ただし、95%区間は1倍をまたぐ", "北緯30〜35度のほかの国は、95%区間が1倍をまたぐ", "東西比(東に開いた家の数 ÷ 西に開いた家の数)も並べました。こちらは、道が北か南にある家だけで数えます", "ザンビアでは、西への偏りのほうが南への偏りより大きくなりました。マラウイも同じですが、差が小さく、95%区間ではどちらとも言えません", "スウェーデンやデンマークの家は、南だけでなく西にも大きく開いて", "道が東か西にある家では南に、道が北か南にある家では道の反対側に、開いた家が多い", f"この組の家の{p(dens.largest_block[4])}は、東京の周りの", f"まとまりは、{len(near)}ありました。同じまとまりの中で2つの組を比べると、{street_up}のすべてで、多い組のほうが道の力が大きく",
        f"それぞれの緯度で10区画以上ある{int(lw.countries['N30', 'ほか'])}ずつの国と地域を選び、中央値を取ると、{x(lw.country_median['N30', 'ほか'])}と{x(lw.country_median['N35', 'ほか'])}でした",
        both_ways(*((k, name) for k, name in WEST if k not in ("SVK", "AFG", "ROU"))), f"東西比の{x(cw.ew_side['ZMB'])}は、西に開いた家が東の2倍", f"大きい国と地域は、{len(big)}のうち{more_ew}あります", f"日本は、南北に{x(JP.ns_side)}偏っているのに、東西は{x(JP.ew_side)}です。東西の偏りの小ささは{len(big)}のうち{ew_rank}番目", f"スロバキア({pair('SVK')})やルーマニア({pair('ROU')})も",
        f"ハンガリーの{x(HU.ns_side)}は、一部の町だけの値ではありません。{len(hu)}区画のすべてで1倍を超え、{p((hu_ns > 3).mean())}の区画では3倍を", f"数えた家の{hu_big_share}は、首都ブダペスト", f"そこを除くと、{x(hu_rest_ns)}に上がります", f"道が北にある家は{HU_N}、東は{HU_E}、西は{HU_W}でした。道が南にある家だけは{HU_S}で、北に",
    ],
    TOP: [
        f"OpenStreetMap の建物{half_up(OSM_READ / 1e8, 1)}億棟)を{RUNS['全世界'][0]}で処理",
        f"400棟以上ある{cells}の合計で{x(g.ratio['ns_all'])}。その{share}で", f"含めた{all_cells}では{x(every.ratio['ns_all'])}", f"同じ{cells}でも、300〜1,000㎡の建物に限ると{x(th.ns_all['300-1000'])}で、南への偏りは見えない", f"除いた{unseen}を合計すると、道が南にある家は{x(S)}、道が北にある家でも{x(N)}", f"両方の地図で測れた{len(same):,}区画にそろえると、道が北にある家は{same_place[0]}", f"道が東か西にある家も{x(E)}と{x(W)}で",
        f"米軍基地の中{x(b['us', 'all', 'in'])}、自衛隊の施設の中{x(b['sdf', 'all', 'in'])}。周りは{half_up(b['us', 'all', 'out'], 1)}〜{half_up(b['sdf', 'all', 'out'], 1)}倍", f"{x(f.ratio)}。同じ市区町村のほかの地域は{x(f.mate_ratio)}",
        f"日本{x(lat.ns_side['N35', '日本'])}、ほかの国{x(lat.ns_side['N35', 'ほか'])}。南緯35〜40度では{x(lat.ns_side['S35', 'ほか'])}", f"ハンガリーは{x(HU.ns_side)}。", f"一番多い組では道が北にある家が{x(dens.ns_n[4])}になる(95%区間は{half_up(dens.ns_n_lo[4], 2)}〜{x(dens.ns_n_hi[4])})", f"南緯35〜40度で数えた家の{from_anz}はオーストラリアとニュージーランドの家で、北に開く", f"日本の東西比は{x(JP.ew_side)} |",
        f"無作為に300軒選ぶと、日本では{hit['日本', 300]}、海外の北半球では{hit['海外の北半球', 300]}、{in_mid}当たる", f"日本で9割以上当たる区画は{over_share['日本']}", f"日本の家は道の側に({p(w.to_road['JPN'])}対{p(w.from_road['JPN'])})、イギリスの家は道の反対側に({p(w.from_road['GBR'])}対{p(w.to_road['GBR'])})開く",
    ],
    RUN: [f"| {name} | {ci_country(r, 'ns_all')} | {int(r.ns_all_n):,}棟 |" for name, r in zip(("国土地理院", "OpenStreetMap"), city_hall)],
    TAB: [f"合計すると、{kagawa_n}になる"],
    RES: [
        *borders, *result,
        f"400棟以上ある{cells}の合計で{x(g.ratio['ns_all'])}。その{share}で南が北より多い", f"含めた{all_cells}では{x(every.ratio['ns_all'])}", f"除いた{unseen}を合計すると、道が北にある家でも、南に開いた家のほうが多い({x(N)})", f"無作為に300軒選ぶと、日本では{hit['日本', 300]}当たる。海外の北半球では{hit['海外の北半球', 300]}、{in_mid}(", f"日本で9割以上当たる区画は{over_share['日本']}",
        f"{int(osm_n):,}棟の向き", f"{int(gsi_n):,}棟の向き", table("| | 全部の家 | 道が東か西の家だけ |", f"| 南北比 | {ci(g, 'ns_all')} | {ci(g, 'ns_side')} |", f"| 東西比 | {ci(g, 'ew_all')} | {ci(g, 'ew_side')}※道が北か南の家だけ |"), f"落とした区画を含めた全{all_cells}の南北比は{ci_n(every)}",
        table("| 最寄りの道 | 南北比 |", f"| 北 | {ci(c, 'ns_n')} |", f"| 東 | {x(E)} |", f"| 西 | {x(W)} |", f"| 南 | {ci(c, 'ns_s')} |"), f"道が北の家と南の家で平均した南北比は{ci(c, 'sun')}、道の力は{ci(c, 'street')}", f"道が北の家と南の家で平均した南北比が1倍を超える区画は{int(c.cells_over_1['sun']):,}({p(c.cells_over_1['sun'] / c.cells['sun'])})",
        f"95%区間が1倍より上にある区画は{(jp.ns_all_lo > 1).sum():,}、下にある区画は{(jp.ns_all_hi < 1).sum()}。",
        f"この{kagawa_left}区画も除くと、道が北の家と南の家で平均した南北比は{no_kagawa_sun}、道の力は{no_kagawa_street}、道が北にある家は{no_kagawa_n}で", f"両方の地図で400棟以上ある{len(same):,}区画にそろえた比較", f"道が北にある家は、{same_place[0]}で", f"国土地理院の値は {same_place[1]}ある", f"{len(same):,}区画のうち{int(both.pilot.sum())}は下見に重なるが、それを除いた{len(unseen_both):,}区画でも{seen_n}({span(seen_wide)})と{seen_osm_n}({span(seen_osm_wide)})で", f"上の{len(same):,}区画にそろえると、道が北の家と南の家で平均した南北比{same_sun}、道の力{same_street}になる",
        "国ごとの300軒の中央値: " + "、".join(name + hit_in[k] for k, name in (("HUN", "ハンガリー"), ("KOR", "韓国"), ("DEU", "ドイツ"), ("FRA", "フランス"), ("GBR", "イギリス"), ("USA", "アメリカ"), ("NZL", "ニュージーランド"))) + "。",
        f"ニュージーランドだけなら{p(nc.sunny_median['NZL'])}、オーストラリアは{p(nc.sunny_median['AUS'])}。",
        f"400棟以上の区画が{kagawa}あり、そのうち{kagawa_left}が{unseen}に", f"道が北の家と南の家で平均した南北比{x(JP.sun)}、道の力{x(JP.street_ns)}で", f"道が北にある家は{osm_north}", f"道が北にある家の南北比が1倍を下回るのは{under}か所", f"小さいのは{under_ci}か所({'、'.join(cap.city[cap.ns_n_hi < 1])})",
        f"南北比({x(c.ratio['ns_side'])})は、道が北の家と南の家で平均した南北比({x(c.ratio['sun'])})と合わない", f"道が北なら{x(c.ratio['ns_side'] / N)}、南なら{x(S / c.ratio['ns_side'])}",
        table("| 緯度 | 日本 | 同じ緯度のほかの国 | ほかの国の中央値 | 東西比(日本) | 東西比(ほかの国) |", *("| {} | {} | {} | {}({}か国) | {} | {} |".format(name, japan("ns_side"), ci_country(r, "ns_side"), x(r.country_median), int(r.countries), japan("ew_side"), ci_country(r, "ew_side"))
              for k, name in (*BANDS, ("S30", "南緯30〜35度"), ("S35", "南緯35〜40度"), ("S40", "南緯40〜45度")) for r in [lw.loc[(k, "ほか")]] for japan in [lambda m, k=k: ci_country(lw.loc[(k, "日本")], m) if (k, "日本") in lw.index else "—"])),
        f"南緯40〜45度も、{s40_anz}がオーストラリアとニュージーランド", f"南緯30〜35度はオーストラリアが{s30_au}で、10区画以上ある{len(s30_ns)}か国", f"1倍より小さい({half_up(s30_ns.min(), 2)}〜{x(s30_ns.max())})",
        f"南緯35〜40度では北に開くが、そこで数えた家の{from_anz}は",
        f"1区画の棟数の分布だけを同じ場所にそろえると、道が北にある家は{like_osm_n}、道の力は{like_osm_street}になり、OpenStreetMap との差は小さくなる。道が北の家と南の家で平均した南北比は{like_osm_sun}で、棟数の分布や場所をそろえても、OpenStreetMap の{x(JP.sun)}との差は残る", f"国土地理院の全{cells}に重み",
        f"国土地理院の{unseen}(下見に重なる区画を除く)\n" + density_table(dens, "", DENSITY_HEAD), f"OpenStreetMap の日本の{osm_cells}\n" + density_table(dens_osm, "", DENSITY_HEAD),
        f"道が北の家が{x(dens.ns_n[4])}で、{int(dens.cells[4])}区画のうち{int(dens.cells_north_under_1[4])}({p(dens.cells_north_under_1[4] / dens.cells[4])})で1倍を", f"まとまりで見ると、{int(dens.blocks[4])}のうち1倍を下回るのは{int(dens.blocks_north_under_1[4])}で、組の棟数の{p(dens.largest_block[4])}は東京", f"OpenStreetMap では95%区間の全体が1倍より小さいが、棟数の{p(dens_osm.largest_block[4])}が1つのまとまり", "まとまりが10に満たない国(韓国、スロバキア、ジンバブエなど)の区間は、まだ狭め",
        f"両方があるまとまりは{len(near)}あり、同じまとまりの中で比べると、道の力は{street_up}のすべてで", f"道が北の家の南北比は、{north_down}で多い組のほうが小さい",
        both_ways(*WEST), f"{len(big)}の国と地域のうち{more_ew}で、東西の偏りのほうが南北より大きい。95%区間でもそう言えるのは{int((cw.ew_over_ns_lo > 1).sum())}。東西の偏りが南北の何倍かは、" + "、".join(name + ci_country(cw.loc[k], "ew_over_ns") for k, name in (("ZMB", "ザンビア"), ("MWI", "マラウイ"), ("ZWE", "ジンバブエ"))) + "。西への偏りのほうが大きいと言えるのは、3か国のうちザンビアだけ", "東西比は、道が北か南にある家だけで数える", "**南に開くマラウイ、ザンビア、ジンバブエと、スウェーデン、デンマークは、西にも大きく開いている。**", "ただし、95%区間は1倍をまたぐ。約100km四方の", "北緯30〜35度の「ほかの国」は、95%区間が1倍をまたぎ、国の中央値は1倍より小さい", f"測れた{len(hu)}区画のすべてで", f"日本の東西比は{x(JP.ew_side)}で、南北の{x(JP.ns_side)}より", f"東西の偏りの小ささは{len(big)}のうち{ew_rank}番目",
        f"### ハンガリーの{x(HU.ns_side)}(", f"- {len(hu)}区画のすべてで1倍を超え、{p((hu_ns > 3).mean())}で3倍を超える。区画ごとの中央値は{x(hu_ns.median())}。", f"数えた家の{hu_big_share}は、ブダペスト", f"そこを除くと{x(hu_rest_ns)}に", f"道が北{HU_N}、東{HU_E}、西{HU_W}、南{HU_S}。", "3/4の区画({})を取り".format("、".join(x(v) for v in outline_ns)),
        f"{countries}で、日本は南北比が{rank}番目({x(JP.ns_side)})", f"道が北の家と南の家で平均した南北比では{int((big.sun > JP.sun).sum()) + 1}番目({x(JP.sun)})", f"オーストラリア{x(AU.ns_side)}、ニュージーランド{x(NZ.ns_side)}", "、".join(f"{name}{ci_country(cw.loc[k], 'sun')}" for k, name in (("ZWE", "ジンバブエ"), ("ZMB", "ザンビア"), ("MWI", "マラウイ"))),
        f"南緯{-africa['max'].max():.0f}〜{-africa['min'].min():.0f}度", f"順位の相関は{corr}", table("| 国 | 道の力(南北の家 / 東西の家) | 道の側に開いた家 | 道の反対側に開いた家 |", *(f"| {name} | {half_up(w.street_ns[k], 2)} / {x(w.street_ew[k])} | {p(w.to_road[k])} | {p(w.from_road[k])} |" for k, name in (("JPN", "日本"), ("KOR", "韓国"), ("IDN", "インドネシア"), ("USA", "アメリカ"), ("DEU", "ドイツ"), ("GBR", "イギリス")))),
        f"日本は{x(JP.pull)}", f"ハンガリーは{x(HU.ns_side)}と{x(HU.sun)}、オーストラリアは{x(AU.ns_side)}と{x(AU.sun)}", f"{countries}のうち{opposite}では", f"マラウイは{x(MW.sun)}と{x(MW.pull)}で", f"韓国は{x(KR.street_ns)}なので",
        f"400棟以上の区画の合計で、国土地理院が{p(notch_gsi)}、OpenStreetMap の日本が{p(notch_osm)}", walk,
        f"全部の家の{x(g.ratio['ns_all'])}は{wide_all}倍に", f"{x(N)}も、約100km四方のまとまりで選び直すと、95%区間は{wide_north}倍に", f"道が南の家は{x(mixed_s)}になる計算で、実際の{x(S)}に",
        f"北緯30〜35度の{from_us['N30']}、35〜40度の{from_us['N35']}がアメリカ、南緯35〜40度の{from_anz}がオーストラリアとニュージーランドの家", f"北緯30〜35度は{no_us['N30']}、35〜40度は{no_us['N35']}になる", f"OpenStreetMap の日本で{no_road_jp}、海外全体で{no_road_abroad}。", f"海外に限ると{no_road_bands}。", f"{few}の区画で400棟に",
        f"米軍基地の中の{int(one.to_numpy().sum())}棟のうち{int(two.to_numpy().sum())}棟は", f"除いた{int(rest.sum())}棟でも{x(rest.south / rest.north)}で", f"{half_up(f.ratio_of_ratio, 3)}({half_up(f.rr_lo, 3)}〜{half_up(f.rr_hi, 3)})",
    ],
}
# 集計表と照合できない数字。文書ごとに、理由と、そのまま書いてあるはずの言い回し。書き換えれば「使われていない例外」か「照合していない数字」になる
COUNTED = "数える条件、区間の決まり、比べる基準"
WORDS = "物や理由を数える言葉と、名前の一部"
PILOT = "下見と、測り方を直す前の試し。集計表は今の測り方の結果だけなので、照合できない"
RECORD = "実行記録、地図の大きさ、日付"
PROBE = "途中の計算や確かめで出た数字。元の表を公開していないので、照合できない"
ROUNDED = "lookup が出した文の写し。集計表との照合に加えて固定する。区間の下の端は表では4桁に丸めた1.225で、1.22と1.23を見分けられない"
COMMON = ["400棟", "1倍", "約5km四方"]
SHAPE = ["40〜300㎡", "65〜93%", "15cm以上", "頂点が5個以上"]
KNOWN = {
    ART: {
        COUNTED: [*COMMON, "95%区間", "でたらめに答えたときの25%", "25m", *SHAPE, "長さ1m以上", "300軒で9割以上当たった区画", "左右45度まで", "5%未満の地域", "300㎡以下", "人口500人以上", "500m四方", "10%以上住む", "どちらも1.4倍以上",
                  "45度以内", "1,000回ずつ", "1,000軒の行では", "1,000軒に満たない", "300軒は、欠けのある", "300軒で9割以上", "300軒の中央値を国ごとに", "約100km四方", "4つに分け", "どの組でも1.5倍を", "東の2倍", "開いた方角4つ×道の方角5つ", "300㎡という上限", "なぜ300㎡にした", "### 300㎡を超えると、南への偏りが見えなくなる", "300㎡以下の偏り", "最寄りの道は、25m以内にある", "約500m四方ごと", "1区画で最大100行", "道の力は1倍になるはず", "1,000㎡は例として", "約500m四方のタイル"],
        WORDS: ["1棟ごとに一番近い道", "1台に集まるのは", "で1台(ドライバ)に", "1か所なら確かめられる",
                "FX_WAIT=1200", "lat, lon = 34.3428, 134.0466", "math.floor(v * 20)", "south / north:.2f", "7億棟の建物の地図", "課題が2つ", "、2つの地図を", "次の4つをすべて", "頂点が4個だけで", "頂点が4個だけの", "角を1つ落とした五角形", "頂点が1個多く", "次の2つが", "外で1本ずつ", "1つは、道が家を引く力", "もう1つは、道が北の家", "決まりは2つあります。1つは建物の", "もう1つは、外国人", "6つの区画", "説明の1つは、2種類の家", "本当に2種類の家", "の2か所に", "この2か所を", "1つの組織", "同じまとまりの中で2つの組", "3か所の家の輪郭", "輪郭も3か所", "1/4、半分、3/4", "この3か国の家は", "次の3つに", "2つを平均", "1年の大半", "1か所ずつ", "1棟1行", "1本の Data Pipeline", "の1つ目は",
                "1行目には", "点を1つ押す", "1区画ごとの色", "3つのことが", "1つの表に", "もう1つの仕組み", "計算の本体は1つ", "1つのセッション", "ADLS Gen2", "2本目が", "ノートブック1本", "F4", "1棟ずつ", "令和2年", "次の2か所", "順に3区画", "理由の1つは、こうした", "2つの地図は、描かれて"],
        PILOT: ["日本の「道の力」は1.64倍", "香川県を測ると1.11倍"],
        RECORD: ["350.8GB", "277.7GB", "約173GB", "172.9GB", "0.5GB", "約40時間", "費用は0円", "HTTP 430", "最長60日", "2027年2月中旬", "全世界の分は1分ほど",
                 "region=kagawa_roofs bbox=133.45,34.00,134.45,34.60 \\\n  maps=gsi,overture release=2026-12-16.0 big_from=1000"],
        ROUNDED: ["南北比 1.28倍(1.22〜1.34)"],
        PROBE: ["乱数で4区画ずつ", "形は3〜7%で、これを除いても南北比の変化は0.07以下", "食い違いが0", "100タイル、80,104個", "全体では0.7%ですが、1,000㎡以上に限ると18%、面積では35%", "境目にかかる46棟だけで100万㎡", "12,000棟を置いた", "4回ずつ",
                "| 家の位置の決め方 | 架空の町で出た道の力 |\n|---|---|\n| 輪郭の頂点の平均(下見) | 1.43〜1.49倍 |\n| 長方形の中心(この記事) | 0.97〜1.01倍 |"],
    },
    TOP: {
        COUNTED: [*COMMON, *SHAPE, "北緯35〜40度で", "でたらめなら25%"],
        WORDS: ["F4", "もう一度1を", "9枚の図", "下見の記録1", "下見の記録2", "12〜50字", "`7_power_bi.png`"],
        RECORD: ["2027年1月11日 23時59分", "2026年12月30日", "費用は0円", "350.8GB", "2027年1月1日時点"],
    },
    RES: {
        COUNTED: [*COMMON, "95%区間", "同じ5km四方", "約100km四方", "でたらめなら25%", "25m以内", *SHAPE, "同じ市区町村で5%未満", "20区画以上ある", "1.4倍以上", "1.4倍をわずかに", "4つの緯度(北緯30〜45度、南緯35〜40度)", "45度以内", "1,000回くり返した", "1,000軒に足りず、1,000軒の行", "300軒はそれぞれ", "近い順に300軒",
                  "国境から10km以内の家を、0.25度のまとまり", "偽の国境(10km以内の帯と、10〜20kmの帯)", "国境から20km以内の家を含まない", "0.05度", "0.005度四方", "2倍を超えて違う", "5か所に満たない",
                  "4つに分けた", "どの組でも1.5倍を", "1区画の棟数の分布", "道を1つずつそろえて", "その緯度に10区画以上ある国と地域ごと", "南緯30〜45度では", "まとまりが5つ以上", "300㎡という上限", "なぜ300㎡を選んだ", "300㎡以下の偏り", "40〜300㎡の建物を数えて"],
        WORDS: ["F4", "2つの地図で場所をそろえる", "`2_road.png`", "上位6区画", "説明の1つ", "この2つ", "2つの値", "3か国の区画", "1年の大半", "1つずつ抜いて", "1つの施設", "1つの組織", "上の2つの表", "1か所に数棟", "キャンプ瑞慶覧の2か所", "この2か所を除いた", "パイプライン1回", "追加検証5つ", "1本ずつ", "本物の国境と、両国の偽の国境が3つともそろう", "理由は2つ", "1つは、東西比", "もう1つは", "1つの町", "`3_world.png`", "`4_countries.png`", "`8_hungary.png`", "が1つのまとまりに", "の1つのまとまりに", "輪郭を3か所で", "1/4、半分、3/4", "取り出した3区画", "1か所が高い値"],
        PILOT: ["(下見は1.88倍)", "道が北なら0.97倍"],
        RECORD: [table("| 範囲 | 地図 | 全体 | 取り込みと測定 | 道の結び付け | 集計 | Spark が読んだ量 |", *RUN_LOG), "2026年12月30日", "2026年12月31日", "2020年に外国人が", "費用は0円", "8.7GBを62秒", "(16分)", "2分27秒", "4.3GB"],
        "文の中で式を示した例": ["北に0.55倍と偏っていて、どの建物も同じ1.74倍だけ南へ寄せられていても、大きな建物は0.96倍に見える"],
        PROBE: ["区画で8.6%、", "5〜8か所の組では、95%のはずの区間が83〜90%", "3〜10kmで99.8%、10〜20kmで100%", "1km以内では67%"],
    },
}
# 結果の数字ではなく、書き換えても照合が失敗しなくてよい所
NOT_RESULT = {
    "リンク先と URL。画像があるかは bad_images が見る": r"\]\([^)\s、。]*\)|https?://[A-Za-z0-9_./#%?=&~:+-]+",
    "issue の番号": r"issue #\d+",
    "節と箇条書きの番号": r"^## [1-9]\.(?= )|(?<!\d)[1-9]節|^(?:\| )?[1-9]\.(?= )",
}
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def bad_text(doc, text):
    """文書の数字が集計表と合わない所と、照合していない数字を返す"""
    phrases = [s(text) if callable(s) else s for s in WANT[doc]]
    out = [f"{doc}: 集計表では「{s}」" for s in phrases if s not in text]
    if doc not in KNOWN:
        return out
    known, used = [s for group in KNOWN[doc].values() for s in group], set()
    out += [f"{doc}: 使われていない例外「{s}」" for s in known if s not in text]
    for pattern in [*map(re.escape, phrases + known), *NOT_RESULT.values()]:
        for m in re.finditer(pattern, text, re.M):
            used.update(range(*m.span()))
    return out + [f"{doc}:{text[:m.start()].count(chr(10)) + 1}: 照合していない数字「{m[0]}」" for m in NUMBER.finditer(text) if not used.issuperset(range(*m.span()))]


def bad_tables():
    """公開した集計表どうしの食い違いを返す"""
    out = bad_counts("japan_counts.csv", gsi_counts, jp, pd.read_csv(R / "gsi/japan_confirm.csv")) + bad_counts("world_counts.csv", osm_counts, wc, pd.read_csv(R / "overture/world_confirm.csv"))
    for k, public in (("gsi", gsi_counts), ("overture", osm_counts)):
        out += bad_kagawa(f"{k}/kagawa_counts.csv", kagawa_counts[k], kagawa_group[k], public)
    out += [f"{t.relative_to(R)}: inf がある" for t in sorted(R.rglob("*.csv")) if np.isinf(pd.read_csv(t).select_dtypes("number")).any(axis=None)]
    out += [f"{k}/kagawa_roofs.csv: 記事に書いた1,000㎡以上の表ではない" for k, t in (("gsi", roofs), ("overture", roofs_osm)) if (t.big_from != 1000).any()]
    for k, t, public in (("gsi", th_counts["gsi"], gsi_counts), ("overture", th_counts["overture"], osm_counts[(wc.country == "JPN").to_numpy()])):
        by = {name: d.set_index(["cell_y", "cell_x"])[WIDE["COUNTS"]] for name, d in t.groupby("limit")}
        now = public[WIDE["COUNTS"]]
        if any(not d.index.equals(now.index) for d in by.values()):
            out.append(f"{k}/japan_thresholds_counts.csv: 区画の並びが、区画別の棟数の日本の区画と違う")
            continue
        if not (by["40-80"] + by["80-150"] + by["150-300"]).equals(now):
            out.append(f"{k}/japan_thresholds_counts.csv: 300㎡までの3つの帯の合計が、区画別の棟数と違う")
        side = lambda d: pd.DataFrame({s: d[[c for c in d if c[0] == s]].sum(axis=1) for s in "ENWS"})
        with_road = [c for c in now if c[-1] != "X"]
        if not side(by["road12"]).equals(side(now)) or (by["road12"] > now)[with_road].any(axis=None) or any((by[n] > now).any(axis=None) for n in ("fill85", "diagonal")):
            out.append(f"{k}/japan_thresholds_counts.csv: 条件を絞った棟数が、区画別の棟数と合わない")
    for k, d in WIDE["tables"]().items():
        have, names = pd.read_csv(R / k), [c for c in d if not pd.api.types.is_numeric_dtype(d[c])]
        if list(have) != list(d) or have[names].to_numpy().tolist() != d[names].to_numpy().tolist() or not np.allclose(have.drop(columns=names), d.drop(columns=names), rtol=1e-6, equal_nan=True):
            out.append(f"{k}: 区画別の棟数から計算し直した値と違う。wide.py を動かし直す")
    at = hu.assign(ratio=hu_ns).sort_values(["ratio", "cell_y", "cell_x"]).iloc[[round(q * (len(hu) - 1)) for q in (0.25, 0.5, 0.75)]]
    if outline.drop_duplicates("place")[["cell_y", "cell_x"]].to_numpy().tolist() != at[["cell_y", "cell_x"]].to_numpy().tolist():
        out.append("hungary_outlines.csv: 南北比の順で1/4、半分、3/4の区画と違う")
    if not nc.cells.sort_index().equals(w.cells.sort_index()):
        out.append("world_north_countries.csv: 国ごとの区画の数が world_countries.csv と違う")
    if (nc.south_median["JPN"], nc.sunny_median["JPN"]) != (n.south_median["日本", 300], n.sunny_median["日本", 300]):
        out.append("world_north_countries.csv: 日本の正答率が world_north.csv と違う")
    return out


if __name__ == "__main__":
    bad = bad_tables() + bad_images(DOCS[ART]) + [s for doc, text in DOCS.items() for s in bad_text(doc, text)]
    print("照合した文", sum(map(len, WANT.values())), "合わないもの", *(bad or ["なし"]), sep="\n" if bad else " ")
    raise SystemExit(bool(bad))
