"""記事の下書き、README.md、idea/plan/result.md の数字が、集計表の数字と合っているかを確かめる。
集計表から作った文が文書にあるかを見る。記事と README.md は、どの文にも入っていない数字が残っていても失敗する。
区画別の棟数、国別の北当て、香川県の正解の表は、ほかの集計表とも比べる。公開表の inf と、記事が参照する画像も確かめる。
uv run --with numpy --with pandas python fabric/tools/check_article.py
"""
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[2]
R = ROOT / "fabric/results"
ART, TOP, RES, RUN, TAB = "article/draft.md", "README.md", "idea/plan/result.md", "fabric/README.md", "fabric/results/README.md"
DOCS = {k: (ROOT / k).read_text() for k in (ART, TOP, RES, RUN, TAB)}
# 時間と読んだ量は、Fabric の実行記録を書き写した result.md の7節の表を元にする
RUNS = {m[1]: (m[2], m[3]) for m in re.finditer(r"^\| (\S+) \| \S+ \| (\S+) \|.*\| ([\d.]+GB) \|$", DOCS[RES], re.M)}

jp = pd.read_csv(R / "gsi/japan_cells.csv")
g = pd.read_csv(R / "gsi/japan_group.csv").set_index(["cells_used", "name"])
every, g = g.loc["全部"], g.loc["400棟以上"]
c = pd.read_csv(R / "gsi/japan_confirm.csv").query("part == '下見に使っていない'").set_index("name")
cap = pd.read_csv(R / "gsi/japan_capitals.csv")
f = pd.read_csv(R / "gsi/japan_foreign.csv").query("foreign_from == 0.1 and roads == 'all'").iloc[0]
b = pd.read_csv(R / "overture/japan_bases.csv").query("size == '40-300'").set_index(["kind", "roads", "place"]).ratio
wc = pd.read_csv(R / "overture/world_cells.csv")
wg = pd.read_csv(R / "overture/world_group.csv").query("cells_used == '全部'").set_index("name")
lat = pd.read_csv(R / "overture/world_latitude.csv").set_index(["lat_band", "place"])
n = pd.read_csv(R / "overture/world_north.csv").set_index(["place", "n"])
nc = pd.read_csv(R / "overture/world_north_countries.csv").set_index("country")
gsi_counts, osm_counts = (pd.read_csv(R / k).set_index(["cell_y", "cell_x"]) for k in ("gsi/japan_counts.csv", "overture/world_counts.csv"))
kagawa_counts, kagawa_group = ({k: pd.read_csv(R / k / f"kagawa_{t}.csv") for k in ("gsi", "overture")} for t in ("counts", "group"))
w = pd.read_csv(R / "overture/world_countries.csv").set_index("country")
w["pull"] = (w.street_ns * w.street_ew) ** 0.5
big = w[w.cells >= 20]
(GSI_VERSION,), (OSM_VERSION,) = (pd.read_csv(R / f).version.unique() for f in ("gsi/japan_group.csv", "overture/world_group.csv"))
JP, KR, HU, AU, NZ, MW, ZM, ZW = (big.loc[k] for k in ("JPN", "KOR", "HUN", "AUS", "NZL", "MWI", "ZMB", "ZWE"))

bp = pd.read_csv(R / "overture/world_borders.csv", keep_default_na=False, na_values=[""]).query("measure == 'ns' and kind == 'border'")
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


def road_split(t):
    """区画別の棟数を合計し、道が北にある家の南北比、道の影響を除いた南北比、道の力を出す"""
    s = t.sum()
    north, south = s.S_N / s.N_N, s.S_S / s.N_S
    return x(north), x((north * south) ** 0.5), x((south / north) ** 0.5)


def wide_ci(t, roads, km=100, times=20000):
    """約 km 四方のまとまりを単位に選び直した、南北比の95%区間"""
    y = np.floor((t.cell_y + 0.5) / 20 * 110.95 / km)
    x_km = (t.cell_x + 0.5) / 20 * 111.32 * np.cos(np.radians((y + 0.5) * km / 110.95))
    south, north = (t[[f"{side}_{r}" for r in roads]].sum(axis=1).groupby([y, np.floor(x_km / km)]).sum().to_numpy(float) for side in "SN")
    draw = np.random.default_rng(1).multinomial(len(south), np.full(len(south), 1 / len(south)), size=times)
    lo, hi = np.quantile((draw @ south) / (draw @ north), [0.025, 0.975])
    return f"{half_up(lo, 2)}〜{half_up(hi, 2)}"


def no_road(t):
    """向きを測れた家のうち、25m以内に道が無い家の割合"""
    s = t[[k for k in t.columns if re.fullmatch("[ENWS]_[ENWSX]", k)]].sum()
    return p(s[[k for k in s.index if k[-1] == "X"]].sum() / s.sum())


def ratios(t):
    """棟数の表から、*_confirm.csv にある8つの比の(分子, 分母)を出す"""
    pick = {"ns_all": ("S", "N", "ENWSX"), "ew_all": ("E", "W", "ENWSX"), "ns_side": ("S", "N", "EW"), "ew_side": ("E", "W", "NS")} | {f"ns_{r.lower()}": ("S", "N", r) for r in "ENWS"}
    return {k: tuple(t[[f"{side}_{r}" for r in roads]].sum(axis=1) for side in (a, b)) for k, (a, b, roads) in pick.items()}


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


def looked_up(lat, lon):
    """記事の lookup の入力例と出力例。値が表と合えば記事の文をそのまま返し、合わなければ表から作った文を返す。
    lookup は丸める前の値から表示するので、有効数字4桁の表とは、最後の桁の丸め方だけが違うことがある"""
    y, x_ = int(np.floor(float(lat) * 20)), int(np.floor(float(lon) * 20))
    one, line, want = "{:.2f}倍({:.2f}〜{:.2f})", f'lat = "{lat}"\nlon = "{lon}"\n```\n\n出力の例\n\n```text\n', []
    for t, name in ((jp, f"japan 国土地理院 {GSI_VERSION}"), (wc, f"world OpenStreetMap {OSM_VERSION}")):
        c = t[(t.cell_y == y) & (t.cell_x == x_)].iloc[0]
        want += [c[k + end] for k in ("ns_all", "ns_side", "sun", "street") for end in ("", "_lo", "_hi")]
        line += f"{name} 北緯{y / 20:.2f}〜{(y + 1) / 20:.2f} 東経{x_ / 20:.2f}〜{(x_ + 1) / 20:.2f}\n  南北比 {one}  道が東か西の家だけ {one}  {c.ns_all_n}棟\n  道の影響を除いた南北比 {one}  道の力 {one}\n"
    m = re.search(re.escape(line).replace(re.escape("{:.2f}"), r"(\d+\.\d\d)"), DOCS[ART])
    return m[0] if m and np.allclose([float(v) for v in m.groups()], want, rtol=0, atol=0.0055) else line.format(*want)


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
wide_all, wide_north = wide_ci(gsi_flat, "ENWSX"), wide_ci(gsi_flat[gsi_flat.pilot == 0], "N")
# 道だけに従う家と、道に関係なく南北に開く家が混ざった町。道が北の家を N に合わせたとき、道が南の家がいくつになるか
side = c.ratio["ns_side"]
pull_n, pull_s, mixed_s = side / N, S / side, side + side / N - 1
one = pd.read_csv(R / "overture/japan_bases_each.csv").query("kind == 'us' and place == 'in' and house").set_index("name")[["south", "north"]]
two = one.loc[["嘉手納飛行場", "キャンプ瑞慶覧"]]
assert set(one.sum(axis=1).nlargest(2).index) == set(two.index)
rest = one.drop(two.index).sum()

# 世界
osm_flat = osm_counts.reset_index().assign(country=wc.country, lat_band=wc.lat_band, side_n=wc.ns_side_n)
few = p((osm_flat.side_n[wc.ns_side.notna()] < 400).mean())
abroad = osm_flat[osm_flat.country != "JPN"]
from_us = {k: p(d.side_n[d.country == "USA"].sum() / d.side_n.sum()) for k, d in abroad.groupby("lat_band")}
s35 = abroad[abroad.lat_band == "S35"]
from_anz = p(s35.side_n[s35.country.isin(["AUS", "NZL"])].sum() / s35.side_n.sum())
no_us = {k: x((d.S_E + d.S_W).sum() / (d.N_E + d.N_W).sum()) for k, d in abroad[abroad.country != "USA"].groupby("lat_band")}
no_road_jp, no_road_abroad, no_road_bands = no_road(osm_flat[osm_flat.country == "JPN"]), no_road(abroad), no_road(abroad[abroad.lat_band.isin(["N30", "N35", "N40", "S35"])])
assert all(big.ns_side_lo[k] < JP.ns_side_hi and big.ns_side_hi[k] > JP.ns_side_lo for k in ("KOR", "ROU", "SRB", "BGR", "MDA")), "記事と結果に挙げた国の95%区間は、日本と重なる"
osm_cells, osm_north = f"{int(JP.cells):,}区画", x(JP.sun / JP.street_ns)
rank = int((big.ns_side > JP.ns_side).sum()) + 1
countries = f"{len(big)}の国と地域"
opposite = int(((big.ns_side > 1) != (big.sun > 1)).sum())
corr = f"{big.street_ns.rank().corr(big.street_ew.rank()):.2f}"
africa = wc[wc.country.isin(["MWI", "ZMB", "ZWE"])].groupby("country").lat.agg(["min", "max"])
assert africa["max"].max() < 0, "3か国の区画は、すべて南半球にある"
assert sorted(big.index[(big.pull >= 1.4) & (big.sun >= 1.4)]) == ["JPN", "KOR", "MWI"]
assert sorted(big.index[(big.street_ns >= 1.4) & (big.sun >= 1.4)]) == ["JPN", "MWI"]
BANDS = (("N30", "北緯30〜35度"), ("N35", "北緯35〜40度"), ("N40", "北緯40〜45度"))
ROADS = (("JPN", "日本"), ("GBR", "イギリス"), ("DEU", "ドイツ"))

# 北当て
hit = {(who, m): p(n.south_median[who, m]) for who in ("日本", "海外の北半球") for m in (10, 100, 300, 1000)}
over = {who: (int(n.south_over90[who, 300]), int(n.cells[who, 300])) for who in ("日本", "海外の北半球")}
short = {who: int(n.short[who, 1000]) for who in ("日本", "海外の北半球")}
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
nsb, few_border = bs.loc[("ns", "border")], int((bp.places < 5).sum())
borders = [
    *(f"| {name}の差 | {ci_border(m, 'border')} | {ci_border(m, 'inside')} |" for m, name in (("ns", "南北比"), ("ew", "東西比"), ("pull", "道の力"))),
    *(f"| {name}の差 | {ci_border(m, 'border_matched')} | {ci_border(m, 'inside_matched')} |" for m, name in (("ns", "南北比"), ("ew", "東西比"), ("pull", "道の力"))),
    f"家は{half_up(br.near / 1e4, 0)}万棟で、争いのある国境に近い{half_up(br.disputed / 1e4, 0)}万棟と、どちらの側か決まらない{half_up(br.undecided / 1e4, 0)}万棟は",
    f"{int(nsb.with_deep)}組のうち{int(nsb.same_way_as_deep)}組で同じ", f"南北比の差は{x(bs['median']['ns', 'border_similar'])}、東西比の差は{x(bs['median']['ew', 'border_similar'])}で", f"広げると{x(bs['median']['ns', 'border20'])}と{x(bs['median']['ew', 'border20'])}。",
    *(f"| {r.a_ja} / {r.b_ja} | {x(r.ratio_a)} / {x(r.ratio_b)} | {x(r['diff'])}({half_up(r.lo, 2)}〜{half_up(r.hi, 2)}) |" for _, r in bp[bp.places >= 5].iterrows()), f"5か所以上ある{int((bp.places >= 5).sum())}組の",
    f"外れたのは{off_border('ns', 'border')}で", f"偽の国境では{off_border('ns', 'inside')}。", f"本物で{x(nsb.beyond_noise)}、偽物で{x(bs.beyond_noise['ns', 'inside'])}になる", f"本物で{off_border('ew', 'border')}、偽物で{off_border('ew', 'inside')}が外れ", f"差は{x(bs.beyond_noise['ew', 'border'])}と{x(bs.beyond_noise['ew', 'inside'])}になる",
    f"400棟以上ある組は{enough}あったが、{enough - len(bp)}組は同じ場所に", f"1か所しか無い組が{int((bp.places == 1).sum())}つあり", f"{len(bp)}のうち{few_border}を占める",
]
WANT = {
    ART: [
        f"それぞれ{man(osm_n)}と{man(gsi_n)}",
        f"北に開いた家の **{x(g.ratio['ns_all'])}**ありました", f"400棟以上ある{cells}を合計した値です。この{cells}の{share}で", f"含めた{all_cells}の合計では、{x(every.ratio['ns_all'])}です",
        f"400棟以上ある{cells}を合計すると、南北比は{x(g.ratio['ns_all'])}(95%区間 {half_up(g.lo['ns_all'], 2)}〜{half_up(g.hi['ns_all'], 2)})", f"東西比は{x(g.ratio['ew_all'])}",
        f"含めた{all_cells}の合計では、南北比は{ci(every, 'ns_all')}", f"{half_up(top6.min(), 1)}〜{half_up(top6.max(), 1)}倍でした",
        f"先ほどの{cells}から", f"除いた**{unseen}**です", f"道が北で{x(N)}、東{x(E)}、西{x(W)}、南{x(S)}", f"道が南にある家では、{x(S)}に", f"この{unseen}を合計",
        f"√(N × S) = {x(c.ratio['sun'])}", f"√(S ÷ N) = {x(c.ratio['street'])}", f"図の4つの値と、{x(c.ratio['sun'])}、{x(c.ratio['street'])}は", f"{unseen}のうち{kagawa_left}区画",
        f"道の影響を除いた南北比は{x(JP.sun)}、道の力は{x(JP.street_ns)}で", f"南北比も{osm_north}で", f"測れたのは{osm_cells}だけ", f"{under}か所で1倍を下回りました", f"小さいのは{under_ci}か所です",
        f"米軍基地の中{x(b['us', 'all', 'in'])}、その周り{x(b['us', 'all', 'out'])}、自衛隊の施設の中{x(b['sdf', 'all', 'in'])}、その周り{x(b['sdf', 'all', 'out'])}",
        f"米軍は中{x(b['us', 'none', 'in'])}と外{x(b['us', 'none', 'out'])}、自衛隊は中{x(b['sdf', 'none', 'in'])}と外{x(b['sdf', 'none', 'out'])}",
        f"{int(f.meshes)}の地域", f"外国人の多い地域が{x(f.ratio)}、相手が{x(f.mate_ratio)}です",
        *(f"| {name} | {x(lat.ns_side[k, '日本'])} | {x(lat.ns_side[k, 'ほか'])} |" for k, name in BANDS), f"| 南緯35〜40度 | — | {x(lat.ns_side['S35', 'ほか'])} |", f"南緯35〜40度では{x(lat.ns_side['S35', 'ほか'])}です",
        f"20区画以上ある{countries}", f"オーストラリア({x(AU.ns_side)})やニュージーランド({x(NZ.ns_side)})",
        f"ハンガリーは表の計算で{x(HU.ns_side)}、縦軸で{x(HU.sun)}、オーストラリアは{x(AU.ns_side)}と{x(AU.sun)}",
        f"南北の家で{x(JP.street_ns)}、東西の家で{x(JP.street_ew)}なので、平均は{x(JP.pull)}",
        *(f"| {name} | {p(w.to_road[k])} | {p(w.from_road[k])} |" for k, name in ROADS), f"{countries}の順位がほぼ同じでした(順位相関{corr})",
        f"{countries}のうち日本、韓国、マラウイだけ", f"韓国は{x(KR.street_ns)}に下がり", f"南緯{-africa['max']['MWI']:.0f}〜{-africa['min']['MWI']:.0f}度", f"北に開いた家の{x(MW.sun)}ありました", f"ジンバブエ({x(ZW.sun)})とザンビア({x(ZM.sun)})",
        f"正答率は{hit['日本', 300]}でした。同じことを海外の北半球でやると{hit['海外の北半球', 300]}です", f"日本は300軒で{hit['日本', 300]}、海外の北半球は30%前後",
        *(f"| {m:,}軒 | {bold}{hit['日本', m]}{bold} | {hit['海外の北半球', m]} | 25% |" for m, bold in ((10, ""), (100, ""), (300, "**"), (1000, ""))),
        "日本では{1:,}のうち{0:,}({2})、海外の北半球では{4:,}のうち{3:,}({5})".format(*over["日本"], p(over["日本"][0] / over["日本"][1]), *over["海外の北半球"], p(over["海外の北半球"][0] / over["海外の北半球"][1])),
        f"日本では{osm_cells}のうち{short['日本']}、海外の北半球では{over['海外の北半球'][1]:,}区画のうち{short['海外の北半球']:,}です",
        f"韓国({hit_in['KOR']})やハンガリー({hit_in['HUN']})", f"イギリスは{hit_in['GBR']}、アメリカは{hit_in['USA']}", f"ニュージーランドでは{hit_in['NZL']}",
        f"約{p(notch_gsi)}、OpenStreetMap の日本では約{p(notch_osm)}", f"それぞれ{walk}を見る計算", f"南北比が{x(c.ratio['ns_side'])}で、この計算の{x(c.ratio['sun'])}とは",
        f"{cells}を約100km四方のまとまりごとに選び直すと、{x(g.ratio['ns_all'])}の95%区間は{wide_all}倍に", f"多く**なりました({x(N)}。約100km四方のまとまりで選び直した95%区間は{wide_north}倍)",
        f"道が東か西にある家の南北比{x(side)}が", f"北にあれば{half_up(pull_n, 2)}分の1に下げ、南にあれば{x(pull_s)}に", f"もとの南北比が{x(side)}ではない", f"道が北の家が{x(N)}になるように混ぜると、道が南の家は{x(mixed_s)}になる計算です。実際の{x(S)}に近い", f"√(N × S) は{x(side)}よりも1倍に近づきます。{x(c.ratio['sun'])}は、",
        f"開いていた{int(one.to_numpy().sum())}棟のうち、{int(two.to_numpy().sum())}棟は", f"除いた{int(rest.sum())}棟では{x(rest.south / rest.north)}でした",
        f"割ると{half_up(f.ratio_of_ratio, 3)}倍(95%区間 {half_up(f.rr_lo, 3)}〜{half_up(f.rr_hi, 3)})で、外国人の多い地域のほうが約{p(1 - f.ratio_of_ratio)}小さい",
        f"北緯30〜35度では使った家の{from_us['N30']}、35〜40度では{from_us['N35']}が", f"アメリカを除くと{no_us['N30']}と{no_us['N35']}に", f"南緯35〜40度では、{from_anz}が", f"日本では{no_road_jp}、表と同じ緯度のほかの国では{no_road_bands}が", f"南か北に開いた家は、{few}の区画で400棟に",
        f"**{kagawa_n}で食い違いは0**", looked_up("35.0116", "135.7681"), f"全国の{x(g.ratio['ns_all'])}ほどは",
        *(f"| {name} | {b}{RUNS[k][0]}{b} | {RUNS[k][1]} |" for k, name, b in (("香川県", "香川県(2つの地図)", ""), ("日本全国", "日本全国(国土地理院)", ""), ("全世界", "全世界(OpenStreetMap)", "**"))), f"Spark が読んだ量は{RUNS['全世界'][1]}で",
        f"描かれるのは、{len(wc):,}区画のうち1万点だけです",
        f"ハンガリーが{x(HU.ns_side)}で一番高く、韓国は{x(KR.ns_side)}、日本は{x(JP.ns_side)}です", f"日本は{rank}番目ですが", f"イギリスの{x(big.street_ns['GBR'])}(南北の家)や{x(big.street_ew['GBR'])}(東西の家)",
    ],
    TOP: [
        f"400棟以上ある{cells}の合計で{x(g.ratio['ns_all'])}。その{share}で", f"含めた{all_cells}では{x(every.ratio['ns_all'])}", f"除いた{unseen}を合計すると、道が南にある家は{x(S)}、道が北にある家でも{x(N)}", f"道が北にある家は{osm_north}",
        f"米軍基地の中{x(b['us', 'all', 'in'])}、自衛隊の施設の中{x(b['sdf', 'all', 'in'])}。周りは{half_up(b['us', 'all', 'out'], 1)}〜{half_up(b['sdf', 'all', 'out'], 1)}倍", f"{x(f.ratio)}。同じ市区町村のほかの地域は{x(f.mate_ratio)}",
        f"日本{x(lat.ns_side['N35', '日本'])}、ほかの国{x(lat.ns_side['N35', 'ほか'])}。南緯35〜40度では{x(lat.ns_side['S35', 'ほか'])}", f"ハンガリーは{x(HU.ns_side)}",
        f"無作為に300軒選ぶと、日本では{hit['日本', 300]}、海外の北半球では{hit['海外の北半球', 300]}", f"道の側に({p(w.to_road['JPN'])}対{p(w.from_road['JPN'])})", f"道の反対側に({p(w.from_road['GBR'])}対{p(w.to_road['GBR'])})",
    ],
    RUN: [f"| {name} | {ci_country(r, 'ns_all')} | {int(r.ns_all_n):,}棟 |" for name, r in zip(("国土地理院", "OpenStreetMap"), city_hall)],
    TAB: [f"合計すると、{kagawa_n}になる"],
    RES: [
        *borders,
        f"400棟以上ある{cells}の合計で{x(g.ratio['ns_all'])}。その{share}で", f"含めた{all_cells}では{x(every.ratio['ns_all'])}", f"除いた{unseen}を合計すると、道が北にある家でも、南に開いた家のほうが多い({x(N)})", f"無作為に300軒選ぶと、日本では{hit['日本', 300]}当たる。海外の北半球では{hit['海外の北半球', 300]}",
        f"{int(osm_n):,}棟の向き", f"{int(gsi_n):,}棟の向き", f"| 南北比 | {ci(g, 'ns_all')} | {ci(g, 'ns_side')} |", f"| 東西比 | {ci(g, 'ew_all')} | {ci(g, 'ew_side')}", f"{x(every.ratio['ns_all'])}({half_up(every.lo['ns_all'], 2)}〜{half_up(every.hi['ns_all'], 2)}、{man(every.n['ns_all'])})",
        f"| 北 | {ci(c, 'ns_n')} |", f"| 東 | {x(E)} |", f"| 西 | {x(W)} |", f"| 南 | {ci(c, 'ns_s')} |", f"道の影響を除いた南北比は{ci(c, 'sun')}、道の力は{ci(c, 'street')}", f"{int(c.cells_over_1['sun']):,}({p(c.cells_over_1['sun'] / c.cells['sun'])})",
        f"95%区間が1倍より上にある区画は{(jp.ns_all_lo > 1).sum():,}、下にある区画は{(jp.ns_all_hi < 1).sum()}。",
        f"この{kagawa_left}区画も除くと、道の影響を除いた南北比は{no_kagawa_sun}、道の力は{no_kagawa_street}、道が北にある家は{no_kagawa_n}で", f"両方の地図で400棟以上ある{len(same):,}区画)と、道が北にある家は{same_n}、道の影響を除いた南北比{same_sun}、道の力{same_street}になる",
        "国ごとの300軒の中央値: " + "、".join(name + hit_in[k] for k, name in (("HUN", "ハンガリー"), ("KOR", "韓国"), ("DEU", "ドイツ"), ("FRA", "フランス"), ("GBR", "イギリス"), ("USA", "アメリカ"), ("NZL", "ニュージーランド"))) + "。",
        f"ニュージーランドだけなら{p(nc.sunny_median['NZL'])}、オーストラリアは{p(nc.sunny_median['AUS'])}。",
        f"{kagawa}あり、そのうち{kagawa_left}が{unseen}に", f"道の影響を除いた南北比{x(JP.sun)}、道の力{x(JP.street_ns)}で", f"道が北にある家は{osm_north}", f"下回るのは{under}か所", f"小さいのは{under_ci}か所({'、'.join(cap.city[cap.ns_n_hi < 1])})",
        f"南北比({x(c.ratio['ns_side'])})は、道の影響を除いた南北比({x(c.ratio['sun'])})と合わない", f"道が北なら{x(c.ratio['ns_side'] / N)}、南なら{x(S / c.ratio['ns_side'])}",
        *(f"| {name} | {ci_country(lat.loc[(k, '日本')], 'ns_side')} | {ci_country(lat.loc[(k, 'ほか')], 'ns_side')} |" for k, name in BANDS), *(f"| {name} | — | {ci_country(lat.loc[(k, 'ほか')], 'ns_side')} |" for k, name in (("S30", "南緯30〜35度"), ("S35", "南緯35〜40度"), ("S40", "南緯40〜45度"))),
        f"{countries}で、日本は南北比が{rank}番目({x(JP.ns_side)})", f"{int((big.sun > JP.sun).sum()) + 1}番目({x(JP.sun)})", f"オーストラリア{x(AU.ns_side)}、ニュージーランド{x(NZ.ns_side)}", f"ジンバブエ{ci_country(ZW, 'sun')}、ザンビア{ci_country(ZM, 'sun')}、マラウイ{ci_country(MW, 'sun')}",
        f"南緯{-africa['max'].max():.0f}〜{-africa['min'].min():.0f}度", f"順位の相関は{corr}", *(f"| {name} | {half_up(w.street_ns[k], 2)} / {x(w.street_ew[k])} | {p(w.to_road[k])} | {p(w.from_road[k])} |" for k, name in (*ROADS, ("KOR", "韓国"), ("IDN", "インドネシア"), ("USA", "アメリカ"))),
        f"日本は{x(JP.pull)}", f"ハンガリーは{x(HU.ns_side)}と{x(HU.sun)}、オーストラリアは{x(AU.ns_side)}と{x(AU.sun)}", f"{countries}のうち{opposite}では", f"マラウイは{x(MW.sun)}と{x(MW.pull)}で", f"韓国は{x(KR.street_ns)}なので",
        f"国土地理院が{p(notch_gsi)}、OpenStreetMap の日本が{p(notch_osm)}", walk,
        f"全部の家の{x(g.ratio['ns_all'])}は{wide_all}倍に", f"{x(N)}も、約100km四方のまとまりで選び直すと、95%区間は{wide_north}倍に", f"道が南の家は{x(mixed_s)}になる計算で、実際の{x(S)}に",
        f"北緯30〜35度の{from_us['N30']}、35〜40度の{from_us['N35']}がアメリカ、南緯35〜40度の{from_anz}が", f"北緯30〜35度は{no_us['N30']}、35〜40度は{no_us['N35']}になる", f"日本で{no_road_jp}、海外全体で{no_road_abroad}。", f"海外に限ると{no_road_bands}。", f"{few}の区画で400棟に",
        f"{int(one.to_numpy().sum())}棟のうち{int(two.to_numpy().sum())}棟は", f"除いた{int(rest.sum())}棟では{x(rest.south / rest.north)}", f"{half_up(f.ratio_of_ratio, 3)}({half_up(f.rr_lo, 3)}〜{half_up(f.rr_hi, 3)})",
    ],
}
# 集計表に無い数字。読んだ棟数、条件や目安の数字、実行記録から書いたもの
KNOWN = {
    ART: ["7億棟の建物の地図", "400棟", "OpenStreetMap の建物 7億1,433万棟", "国土地理院の地図の **6,964万棟**", "無作為に300軒選ぶと", "でたらめに答えると25%", "1倍なら偏りなし", "1倍より大きければ", "1倍をわずかに", "全体が1倍より", "95%区間の", "約5km四方を1か所ずつ", "1か所だけ、試した後", "10%以上住む", "どちらも1.4倍以上",
          "差が45度以内", "1,000軒の行では", "1,000軒に満たない", "300軒は、欠けのある", "近い順に300軒", "300軒で9割以上", "300軒ほど、1か所に固まらない", 
          "「道の力」は1.64倍", "香川県を測ると1.11倍", "ほぼ1倍になる", "1倍からは離れています", "この95%区間は、", "キャンプ瑞慶覧の2か所に", "この2か所を", "2か所の影響を", "外国人が5%未満", "350.8GBあり", "350.8GBの地図は、", "350.8GBの地図に", "建物の地図は277.7GB", "輪郭の列は約173GB", "読んだ172.9GB", "読んだ量は0.5GB", "1区画ごとの色", "ルーマニアとは95%区間が", "12,000棟を置き", "道の力は0.97〜1.01倍でした", "区画ごとの比と95%区間", "道の力が1.43〜1.49倍も"],
    TOP: ["400棟", "1倍なら偏りなし", "北緯35〜40度で", "でたらめなら25%", "OpenStreetMap の建物7.1億棟", "350.8GBあり"],
}
NUMBER = re.compile(r"\d[\d,.]*(?:倍|%|億棟|万棟|区画|軒|度|番目|か所|GB|か国|の国|の地域)|\d[\d,]{2,}棟")

bad = bad_counts("japan_counts.csv", gsi_counts, jp, pd.read_csv(R / "gsi/japan_confirm.csv")) + bad_counts("world_counts.csv", osm_counts, wc, pd.read_csv(R / "overture/world_confirm.csv"))
for k, public in (("gsi", gsi_counts), ("overture", osm_counts)):
    bad += bad_kagawa(f"{k}/kagawa_counts.csv", kagawa_counts[k], kagawa_group[k], public)
bad += [f"{t.relative_to(R)}: inf がある" for t in sorted(R.rglob("*.csv")) if np.isinf(pd.read_csv(t).select_dtypes("number")).any(axis=None)]
bad += bad_images(DOCS[ART])
if not nc.cells.sort_index().equals(w.cells.sort_index()):
    bad.append("world_north_countries.csv: 国ごとの区画の数が world_countries.csv と違う")
if (nc.south_median["JPN"], nc.sunny_median["JPN"]) != (n.south_median["日本", 300], n.sunny_median["日本", 300]):
    bad.append("world_north_countries.csv: 日本の正答率が world_north.csv と違う")
for doc, phrases in WANT.items():
    text, used = DOCS[doc], set()
    bad += [f"{doc}: 集計表では「{s}」" for s in phrases if s not in text]
    if doc in KNOWN:
        bad += [f"{doc}: 使われていない例外「{s}」" for s in KNOWN[doc] if s not in text]
        for s in phrases + KNOWN[doc]:
            for m in re.finditer(re.escape(s), text):
                used.update(range(*m.span()))
        bad += [f"{doc}:{text[:m.start()].count(chr(10)) + 1}: 照合していない数字「{m[0]}」" for m in NUMBER.finditer(text) if not used.issuperset(range(*m.span()))]
print("照合した文", sum(map(len, WANT.values())), "合わないもの", *(bad or ["なし"]), sep="\n" if bad else " ")
raise SystemExit(bool(bad))
