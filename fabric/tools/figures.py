"""fabric/results の集計表から、記事の図を images/minami に作る。
uv run --with numpy --with pandas --with matplotlib python fabric/tools/figures.py [図の名前...]
"""
import json
import sys
import urllib.request
from pathlib import Path

import matplotlib as mpl
import matplotlib.font_manager
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Wedge

from check_article import both, gsi_flat, gsi_over_osm, ns, wide_ci

ROOT = Path(__file__).parents[1]
R, OUT = ROOT / "results", ROOT.parent / "images/minami"
OUT.mkdir(parents=True, exist_ok=True)
INK, SUB, GRID, GRAY = "#191919", "#666666", "#e4e4e4", "#b9b9b9"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
DIV = LinearSegmentedColormap.from_list("div", ["#0e3d7e", "#257de0", "#84b9f3", "#e6e6e6", "#f5a3a0", "#dc3c3d", "#8e1b1f"])
mpl.rcParams.update({"font.family": next(([f] for f in ("Hiragino Sans", "Noto Sans CJK JP", "Yu Gothic") if f in mpl.font_manager.get_font_names()), ["sans-serif"]), "font.size": 11, "text.color": INK, "axes.labelcolor": SUB, "xtick.color": SUB, "ytick.color": SUB,
                     "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False, "axes.unicode_minus": False, "savefig.dpi": 200, "figure.facecolor": "white"})
VERSION = {k: pd.read_csv(R / f"{k}_group.csv").version[0] for k in ("gsi/japan", "overture/world")}
# 集計表に残る国土地理院の版は ETag なので、配布元の最終更新日に直す。新しい版は idea/plan/data.md の1節で確かめて足す
GSI_DATE = {"8f362ed1d08130b73c6936bc72d0fc76-2015": "2026年11月26日"}
if VERSION["gsi/japan"] not in GSI_DATE:
    sys.exit(f"国土地理院の版 {VERSION['gsi/japan']} の最終更新日が分からない。figures.py の GSI_DATE に足す")
GSI = f"出典:国土地理院ウェブサイト(https://github.com/gsi-cyberjapan/optimal_bvmap)\n国土地理院 最適化ベクトルタイル({GSI_DATE[VERSION['gsi/japan']]}版)を加工して作成"
OSM = f"© OpenStreetMap contributors, Overture Maps Foundation({VERSION['overture/world']}、ODbL)を加工して作成"
NE = "国の境目: Made with Natural Earth"


def coast():
    p = Path.home() / ".cache/minami/ne_50m_coastline_v5.1.2.geojson"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_50m_coastline.geojson", p)
    L = []
    for f in json.load(open(p))["features"]:
        g = f["geometry"]
        L += [np.array(c) for c in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]])]
    return LineCollection(L, colors="#a8a8a8", linewidths=0.4, zorder=1)


def head(fig, title, sub, source, top=0.97):
    fig.text(0.02, top, title, fontsize=15, weight="bold", va="top")
    fig.text(0.02, top - 0.42 / fig.get_figheight(), sub, fontsize=10, color=SUB, va="top", linespacing=1.5)
    fig.text(0.02, 0.012, source, fontsize=7.5, color=SUB, va="bottom", linespacing=1.5)


def ratio_axis(ax, ticks, axis="x"):
    a = ax.xaxis if axis == "x" else ax.yaxis
    (ax.set_xscale if axis == "x" else ax.set_yscale)("log")
    a.set_major_locator(mpl.ticker.FixedLocator(ticks))
    a.set_major_formatter(lambda v, _: f"{v:g}倍")
    a.set_minor_locator(mpl.ticker.NullLocator())
    ax.grid(axis=axis, color=GRID, lw=0.7)
    ax.set_axisbelow(True)


def scale(fig, box, label):
    norm = Normalize(-2, 2)
    b = fig.colorbar(mpl.cm.ScalarMappable(norm, DIV), cax=fig.add_axes(box), orientation="horizontal", ticks=[-2, -1, 0, 1, 2])
    b.ax.set_xticklabels(["北が4倍", "2倍", "同じ", "2倍", "南が4倍"], fontsize=8)
    b.outline.set_visible(False)
    b.ax.set_title(label, fontsize=8.5, color=SUB, loc="left")
    return norm


def cells(ax, d, col, norm, size, alpha=1):
    o = d.sort_values(col, key=lambda v: np.log2(v).abs())
    ax.scatter(o.cell_x / 20 + 0.025, o.cell_y / 20 + 0.025, c=np.log2(o[col]), cmap=DIV, norm=norm, s=size, marker="s", linewidths=0, zorder=2, alpha=alpha)


def outside(d, *axes):
    """値はあるのに、どの地図の範囲にも入らず、描かれない区画"""
    x, y = d.cell_x / 20 + 0.025, d.cell_y / 20 + 0.025
    return d[~np.any([x.between(*a.get_xlim()) & y.between(*a.get_ylim()) for a in axes], axis=0)]


def method():
    """どちらに開いた形かを決める手順。形は説明用の絵で、実在の家ではない"""
    fig = plt.figure(figsize=(11.5, 5))
    head(fig, "「どちらに開いた家か」は、輪郭を囲む長方形の、空いている側で決める",
         "上が北。矢印は、建物の重心から長方形の中心へ向かう。真南から左右45度まで(薄い橙)に入れば「南に開いた家」。東、北、西も同じ幅で分ける\n数えるのは、面積40〜300㎡、長方形の65〜93%を埋め、2点が15cm以上離れ、頂点が5個以上の建物。用途は問わない",
         "形は説明のための絵で、実在の家ではない。凹みがあるかどうかは条件に入れていないので、右から2番目のような形も数える")
    shapes = (("L字 → 南に開いている", [(0, 0), (6, 0), (6, 2.6), (12, 2.6), (12, 10), (0, 10)]), ("コの字 → 南に開いている", [(0, 0), (4, 0), (4, 4), (8, 4), (8, 0), (12, 0), (12, 10), (0, 10)]),
              ("凹みの無い五角形 → 南に開いている", [(0, 2.5), (8, 0), (12, 0), (12, 10), (0, 10)]), ("頂点が4個の四角形 → 数えない", [(0, 0), (12, 0), (12, 10), (0, 10)]))
    for i, (name, p) in enumerate(shapes):
        ax = fig.add_axes([0.02 + i * 0.245, 0.08, 0.225, 0.62])
        q = np.array(p + p[:1], float)
        k = q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1]
        c = ((q[:-1] + q[1:]) * k[:, None]).sum(0) / (3 * k.sum())
        ax.fill(*q.T, color="#cce3fd", ec=BLUE, lw=2)
        ax.plot([0, 12, 12, 0, 0], [0, 0, 10, 10, 0], "--", color=SUB, lw=1)
        if i < 3:
            ax.add_patch(Wedge(c, 8.2, 225, 315, color=ORANGE, alpha=0.16, lw=0))
            m, v = np.array([6, 5]), np.array([6, 5]) - c
            v = v / np.hypot(*v)
            ax.annotate("", c + v * 7.2, c, arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.5, shrinkA=0, shrinkB=0))
            ax.plot(*c, "o", color=BLUE, ms=8, mec="white", mew=1.5, zorder=5)
            ax.plot(*m, "s", color=ORANGE, ms=7, mec="white", mew=1.5, zorder=5)
            if i == 0:
                ax.text(c[0] - 0.5, c[1] + 0.7, "建物の重心", fontsize=9, ha="right")
                ax.text(m[0] + 0.7, m[1] - 0.2, "長方形の中心", fontsize=9, va="center")
        ax.set_title(name, fontsize=11, loc="left")
        ax.set(xlim=(-0.6, 12.6), ylim=(-3.4, 10.6), aspect=1)
        ax.axis("off")
    return fig


def japan():
    d = pd.read_csv(R / "gsi/japan_cells.csv")
    g = pd.read_csv(R / "gsi/japan_group.csv").set_index(["cells_used", "name"])
    every = g.loc["全部", "ns_all"]
    fig = plt.figure(figsize=(8, 8.9))
    norm = scale(fig, [0.56, 0.155, 0.38, 0.017], "南に開いた家 ÷ 北に開いた家")
    ax = fig.add_axes([0.02, 0.08, 0.96, 0.746])
    ax.add_collection(coast())
    cells(ax, d, "ns_all", norm, 3.2)
    ax.set(xlim=(128.3, 146.2), ylim=(30.1, 45.7), aspect=1 / np.cos(np.radians(37)))
    ax.axis("off")
    o = fig.add_axes([0.06, 0.59, 0.24, 0.18])
    o.add_collection(coast())
    cells(o, d, "ns_all", norm, 5)
    o.set(xlim=(127.5, 128.4), ylim=(26.0, 26.95), aspect=1.12, xticks=[], yticks=[])
    o.set_title("沖縄本島", fontsize=9, color=SUB, loc="left")
    for s in o.spines.values():
        s.set(visible=True, color=GRID)
    head(fig, f"日本の家は、南に開いた形が北の{g.ratio['400棟以上', 'ns_all']:.2f}倍ある",
         f"約5km四方の区画ごとの南北比。南か北に開いた建物が400棟以上ある{len(d):,}区画\nそのうち{(d.ns_all > 1).mean():.0%}で、南が北より多い。400棟に満たない区画も含めた{int(every.cells):,}区画の合計では{every.ratio:.2f}倍\n点の無い所は、400棟に満たない区画か、日本の外\n先島諸島と奄美群島の{len(outside(d, ax, o))}区画は、集計に入れたが、図の範囲の外にある", f"{GSI}\n海岸線: Made with Natural Earth")
    return fig


def road():
    d = pd.read_csv(R / "gsi/japan_confirm.csv").query("part == '下見に使っていない'").set_index("name")
    wide = {r: wide_ci(gsi_flat[gsi_flat.pilot == 0], ns(r)) for r in "ENWS"}
    same = {k: (v(both.sum()), *wide_ci(both.reset_index(), v)) for k, v in (("国土地理院", ns("N")), ("OpenStreetMap", ns("N", "_osm")))}
    fig = plt.figure(figsize=(8, 5.9))
    head(fig, "国土地理院の地図の合計では、道が北でも南に開いた家のほうが多い",
         f"最寄りの道の方角ごとの南北比。当初の下見に重ならない{int(d.cells['ns_all']):,}区画の合計。( )は棟数\n濃い線は、約100km四方のまとまりを単位に選び直した95%区間\n両方の地図で400棟以上ある{len(both):,}区画(下見の{int(both.pilot.sum())}区画も含む)にそろえると、道が北の家は\n"
         + "、".join(f"{k} {a:.2f}倍({lo:.2f}〜{hi:.2f})" for k, (a, lo, hi) in same.items()) + "\nどちらの区間も1倍をまたぐ。国土地理院の値は OpenStreetMap の{:.2f}倍({:.2f}〜{:.2f})".format(gsi_over_osm(both.sum()), *wide_ci(both.reset_index(), gsi_over_osm)), f"{GSI}\n注記の OpenStreetMap の値: {OSM}")
    ax = fig.add_axes([0.2, 0.198, 0.74, 0.454])
    for y, (k, n) in enumerate((("ns_n", "道が北"), ("ns_e", "道が東"), ("ns_w", "道が西"), ("ns_s", "道が南"))):
        lo, hi = wide[k[-1].upper()]
        ax.plot([1, d.ratio[k]], [y, y], color=BLUE, lw=2, alpha=0.35)
        ax.plot([lo, hi], [y, y], color=BLUE, lw=4, solid_capstyle="round")
        ax.plot(d.ratio[k], y, "o", color=BLUE, ms=10, mec="white", mew=2)
        ax.text(hi * 1.04, y, f"{d.ratio[k]:.2f}倍({d.n[k] / 1e4:,.0f}万棟)", va="center", fontsize=10)
        ax.text(0.93, y, n, ha="right", va="center", fontsize=11)
    ax.axvline(1, color=SUB, lw=1)
    ratio_axis(ax, [1, 1.5, 2, 2.5, 3])
    ax.set(xlim=(0.95, 3.5), ylim=(3.6, -0.6), yticks=[], xlabel="南に開いた家 ÷ 北に開いた家")
    ax.spines["left"].set_visible(False)
    return fig


def world():
    d = pd.read_csv(R / "overture/world_cells.csv")
    d = d[d.ns_side.notna()]
    few = d.ns_side_n < 400
    s35 = d[d.lat_band == "S35"].groupby("country").ns_side_n.sum()
    fig = plt.figure(figsize=(11, 6.55))
    norm = scale(fig, [0.05, 0.2885, 0.2, 0.018], "南に開いた家 ÷ 北に開いた家")
    ax = fig.add_axes([0, 0.06, 1, 0.765], zorder=-1)
    ax.add_collection(coast())
    cells(ax, d[few], "ns_side", norm, 1.1, 0.4)
    cells(ax, d[~few], "ns_side", norm, 1.1)
    ax.set(xlim=(-170, 180), ylim=(-56, 72), aspect=1.2)
    ax.axis("off")
    far = outside(d, ax)
    head(fig, "南に開く家が多いのは、日本だけではない。南緯35〜40度では北に開く",
         f"最寄りの道が東か西にある家だけで数えた南北比。南か北に開いた家が、道の方角を問わず400棟以上ある区画のうち、比を出せた{len(d):,}区画\n薄い色は、道が東か西の家に絞ると400棟に満たない区画(全体の{few.mean():.0%})。1区画ごとの値は不確かなので、広い範囲の傾向を見る\n"
         f"点の無い所は、この条件に合わず、図の対象外。家が無いとも、偏りが無いとも限らない。{'、'.join(far.country_ja.unique())}の{len(far)}区画は、図の範囲の外にある", f"{OSM}\n海岸線: Made with Natural Earth", 0.975)
    ax.text(110, -52, f"南緯35〜40度で数えた家の{s35[['AUS', 'NZL']].sum() / s35.sum():.0%}は、\nオーストラリアとニュージーランドにある", fontsize=8.5, color=SUB, ha="right", va="bottom", linespacing=1.4, bbox=dict(color="white", pad=1))
    return fig


LABELS = {"日本": (8, -13), "大韓民国": (8, 4), "ドイツ": (-8, 8), "イギリス": (8, -4), "ハンガリー": (8, 4), "フランス": (-14, 8), "アメリカ合衆国": (24, 30), "オーストラリア": (16, -32), "ニュージーランド": (8, -4), "デンマーク": (8, 4),
          "インドネシア": (8, -4), "マラウイ": (8, -5), "ザンビア": (8, 2), "ジンバブエ": (8, 4), "オランダ": (8, -12), "スウェーデン": (8, 2), "ベルギー": (-10, 2), "インド": (-16, -14), "アフガニスタン": (-8, 2), "タイ王国": (8, -4), "イスラエル": (-8, -4)}
WIDEST = 2.3  # 国ごとの図の右端。ここを超える国は、右端に値を書く


def countries():
    d = pd.read_csv(R / "overture/world_countries.csv").query("cells >= 20").copy()
    d["pull"] = np.sqrt(d.street_ns * d.street_ew)
    south = pd.read_csv(R / "overture/world_cells.csv").groupby("country").cell_y.agg(lambda y: (y < 0).mean() > 0.5)
    fig = plt.figure(figsize=(9, 7.8))
    head(fig, "日本の家は南にも道の側にも開く。イギリスやドイツの家は道の反対側に開く",
         f"20区画以上ある{len(d)}の国と地域。点の大きさは区画の数。緑は、区画の半分より多くが南半球にある国\n縦軸は、道が北の家の南北比と、道が南の家の南北比の平均\n道が家を引く力が北と南で同じで、ほかの条件もそろえば、道の影響はこの平均で打ち消し合う\n横軸の道の力は、南北に開いた家と東西に開いた家から出した値の平均。どちらの平均も幾何平均\n右端の矢印の国は、道の力が{WIDEST:g}倍を超えて図に収まらないので、値を書いた", OSM)
    ax = fig.add_axes([0.1, 0.12, 0.87, 0.65])
    far, d = d[d.pull > WIDEST], d[d.pull <= WIDEST]
    s = 14 + 3.2 * np.sqrt(d.cells)
    jp = d.country == "JPN"
    ax.scatter(d.pull[~jp], d.sun[~jp], s=s[~jp], color=np.where(d.country[~jp].map(south), AQUA, GRAY), edgecolor="white", lw=1)
    ax.scatter(d.pull[jp], d.sun[jp], s=s[jp], color=ORANGE, edgecolor="white", lw=1.5, zorder=3)
    for r in d.itertuples():
        if r.country_ja in LABELS:
            x, y = LABELS[r.country_ja]
            ax.annotate({"大韓民国": "韓国", "アメリカ合衆国": "アメリカ", "タイ王国": "タイ"}.get(r.country_ja, r.country_ja), (r.pull, r.sun), (x, y), textcoords="offset points", fontsize=10,
                        weight="bold" if r.country == "JPN" else "normal", ha="left" if x > 0 else "right", arrowprops=dict(arrowstyle="-", color=SUB, lw=0.7, shrinkA=0, shrinkB=3) if abs(x) > 14 else None)
    for r in far.itertuples():
        ax.annotate(f"{r.country_ja} {r.pull:.2f}倍", (WIDEST, r.sun), (-22, 0), textcoords="offset points", fontsize=10, ha="right", va="center", arrowprops=dict(arrowstyle="-|>", color=GRAY, lw=1.5, shrinkA=2, shrinkB=0))
    ax.axhline(1, color=SUB, lw=1)
    ax.axvline(1, color=SUB, lw=1)
    ratio_axis(ax, [0.4, 0.5, 0.7, 1, 1.4, 2])
    ratio_axis(ax, [0.7, 1, 1.4, 2], "y")
    ax.set(xlim=(0.27, WIDEST), xlabel="← 道の反対側に開く      道の力      道の側に開く →", ylabel="← 北に開く      道が北の家と南の家で平均した南北比      南に開く →")
    return fig


def bases():
    d = pd.read_csv(R / "overture/japan_bases.csv")
    fig = plt.figure(figsize=(8.4, 5))
    head(fig, "米軍基地の中も、自衛隊の施設の中も、南への偏りが見えない",
         "施設の中と、輪郭から1.5km以内の南北比。40〜300㎡の建物、道の条件はそろえていない\n( )は南か北に開いた棟数。線は95%区間", f"建物の{GSI}\n施設の輪郭: {OSM}")
    ax = fig.add_axes([0.26, 0.232, 0.68, 0.509])
    q = d[(d["size"] == "40-300") & (d.roads == "all")].set_index(["kind", "place"])
    for y, (k, p, n) in zip((0, 1, 2.6, 3.6), (("us", "in", "米軍基地の中"), ("us", "out", "その周り"), ("sdf", "in", "自衛隊の施設の中"), ("sdf", "out", "その周り"))):
        r, c = q.loc[(k, p)], ORANGE if p == "in" else BLUE
        ax.plot([r.lo, r.hi], [y, y], color=c, lw=3, solid_capstyle="round")
        ax.plot(r.ratio, y, "o", color=c, ms=10, mec="white", mew=2)
        ax.text(r.hi * 1.03, y, f"{r.ratio:.2f}倍({int(r.south + r.north):,}棟)", va="center", fontsize=10)
        ax.text(0.76, y, n, ha="right", va="center", fontsize=11)
    ax.axvline(1, color=SUB, lw=1)
    ratio_axis(ax, [0.8, 1, 1.25, 1.5, 2])
    ax.set(xlim=(0.78, 2.5), ylim=(4.2, -0.6), yticks=[], xlabel="南に開いた家 ÷ 北に開いた家")
    ax.spines["left"].set_visible(False)
    return fig


def north():
    d = pd.read_csv(R / "overture/world_north.csv")
    jp = d.set_index(["place", "n"]).loc[("日本", 300)]
    gsi = pd.read_csv(R / "gsi/japan_north.csv").set_index("n").loc[300]
    fig = plt.figure(figsize=(8, 6.05))
    head(fig, "日本では、家の多い区画なら、たいてい家の形だけで北が分かる",
         "南か北に開いた家が400棟以上ある、約5km四方の区画だけで試した。欠けのある家を区画の全体から無作為に選び、\n開いた方角の平均を「南」と答えたときの正答率(区画の中央値)。45度以内を当たりとした\n"
         f"日本で、300軒で9割以上当たる区画は{jp.south_over90 / jp.cells:.0%}({int(jp.cells):,}のうち{int(jp.south_over90):,})。国土地理院の地図では{gsi.south_over90 / gsi.cells:.0%}\n1,000軒は、欠けのある家が足りない区画を除く", f"{OSM}\n注記の国土地理院の値の{GSI}")
    ax = fig.add_axes([0.09, 0.204, 0.62, 0.508])
    for who, c in (("日本", ORANGE), ("海外の北半球", BLUE), ("海外の北緯30〜45度", "#84b9f3"), ("海外の南半球", AQUA)):
        q = d[d.place == who].sort_values("n")
        ax.plot(q.n, q.south_median * 100, color=c, lw=2, marker="o", ms=8, mec="white", mew=1.5)
        ax.text(1120, q.south_median.iloc[-1] * 100 + (1.5 if who == "海外の北半球" else -3.5 if who == "海外の北緯30〜45度" else 0), who, va="center", fontsize=10)
    ax.axhline(25, color=SUB, lw=1)
    ax.text(1300, 24.6, "でたらめに答えたとき 25%", va="center", fontsize=9, color=SUB)
    ax.set_xscale("log")
    ax.set(xticks=[10, 100, 300, 1000], ylim=(0, 104), xlabel="選んだ家の数(欠けのある家だけ)")
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}軒")
    ax.xaxis.set_minor_locator(mpl.ticker.NullLocator())
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="y", color=GRID, lw=0.7)
    return fig


def hungary():
    """場所の選び方は outlines.py に書いた"""
    d = pd.read_csv(R / "overture/hungary_outlines.csv")
    w = pd.read_csv(R / "overture/world_cells.csv").set_index(["cell_y", "cell_x"])
    fig = plt.figure(figsize=(10, 7))
    head(fig, "ハンガリーの3か所の輪郭。L字の家が、道に沿って並んでいる",
         "上が北。ハンガリーの168区画を南北比(道が東か西にある家)の順に並べ、下から1/4、半分、3/4の区画を選んだ\nそれぞれ、向きを測れた家が一番多い、東西約400m、南北約550mの範囲\n灰色は、四角い建物と、大きさなどが条件に合わない建物。線は、最寄りの道を決めるのに使った道路", OSM)
    for i, ((_, y, x, south, west), q) in enumerate(d.groupby(["place", "cell_y", "cell_x", "south", "west"])):
        ax = fig.add_axes([0.02 + i * 0.327, 0.09, 0.306, 0.64])
        for r in q.itertuples():
            p = np.array([v.split(" ") for v in r.lon_lat.split(";")], float)
            if r.kind == "road":
                ax.plot(*p.T, color="#8a8a8a", lw=1.6, zorder=1)
            else:
                ax.fill(*p.T, color={"S": ORANGE, "N": BLUE, "E": AQUA, "W": AQUA}.get(r.open_dir, "#dcdcdc"), lw=0, zorder=2)
        ax.set(xlim=(west, west + 0.005), ylim=(south, south + 0.005), aspect=1 / np.cos(np.radians(south)), xticks=[], yticks=[])
        for v in ax.spines.values():
            v.set(visible=True, color=GRID)
        ax.set_title(f"北緯{south:.3f}度 東経{west:.3f}度\n周りの約5km四方の南北比 {w.ns_side[y, x]:.2f}倍", fontsize=9, color=SUB, loc="left")
    for i, (c, name) in enumerate(((ORANGE, "南に開いた家"), (BLUE, "北に開いた家"), (AQUA, "東か西に開いた家"))):
        fig.text(0.02 + i * 0.14, 0.055, "■", color=c, fontsize=11)
        fig.text(0.038 + i * 0.14, 0.057, name, fontsize=9)
    return fig


ALL = {"0_method": method, "1_japan": japan, "2_road": road, "3_world": world, "4_countries": countries, "5_bases": bases, "6_north": north, "8_hungary": hungary}
for k in sys.argv[1:] or ALL:
    f = ALL[k]()
    f.savefig(OUT / f"{k}.png")
    plt.close(f)
    print(k)
