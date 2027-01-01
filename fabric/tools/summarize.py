"""Fabric が書き出した Files/export/*.csv から、記事に使う軽い集計表を fabric/results に作る。
uv run --with numpy --with pandas --with pyarrow --with scipy python fabric/tools/summarize.py 書き出した CSV のフォルダ
"""
import ast
import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
lib = runpy.run_path(str(ROOT / "minami_lib.Notebook/notebook-content.py"))
src = Path(sys.argv[1])
C = lib["COUNTS"]
KEEP = ["cell_y", "cell_x", "lat", "lon", "country", "country_ja", "lat_band", "n_all", "n_house", "notched", "ns_all", "ns_all_lo", "ns_all_hi", "ns_all_n",
        "ew_all", "ns_side", "ns_side_lo", "ns_side_hi", "ns_side_n", "sun", "sun_lo", "sun_hi", "street", "street_lo", "street_hi"]
nb = (ROOT / "confirm.Notebook/notebook-content.py").read_text()
at = nb.index("PILOT = [")
PILOT = ast.literal_eval(nb[at + 8:nb.index("\n]", at) + 2])


def in_pilot(c):
    """当初の下見に重なる区画なら 1。confirm ノートブックと同じ式"""
    seen, k = np.zeros(len(c), bool), lib["CELL"]
    for _, _, w, s, e, n in PILOT:
        seen |= ((c.cell_x < e * k) & (c.cell_x + 1 > w * k) & (c.cell_y < n * k) & (c.cell_y + 1 > s * k)).to_numpy()
    return seen.astype(int)


def pull(c, times=2000):
    """道の側に開く力を、南北の家と東西の家から別々に出す。区間は区画を選び直して出す"""
    s = c[C].to_numpy(float)
    at = {k: i for i, k in enumerate(C)}
    w = np.random.default_rng(1).multinomial(len(c), np.full(len(c), 1 / len(c)), size=times) @ s if len(c) > 1 else None
    out = {}
    for name, (a, b, p, q) in {"street_ns": ("S_S", "N_S", "N_N", "S_N"), "street_ew": ("E_E", "W_E", "W_W", "E_W")}.items():
        f = lambda t: np.sqrt(t[..., at[a]] * t[..., at[p]] / (t[..., at[b]] * t[..., at[q]]))
        with np.errstate(divide="ignore", invalid="ignore"):
            t = s.sum(0)
            out[name] = float(f(t)) if all(t[at[k]] for k in (a, b, p, q)) else np.nan
            if w is not None and not np.isnan(out[name]):
                out[name + "_lo"], out[name + "_hi"] = np.nanquantile(f(w), [0.025, 0.975])
    t = c[C].sum()
    known = t[[k for k in C if k[-1] != "X"]].sum()
    out["to_road"] = sum(t[f"{d}_{d}"] for d in "ENWS") / known
    out["from_road"] = sum(t[f"{d}_{e}"] for d, e in ("EW", "WE", "NS", "SN")) / known
    return out


def table(c, by):
    rows = []
    for k, d in c.groupby(by):
        g = lib["group_stats"](d).set_index("name")
        r = dict(zip(by, k if isinstance(k, tuple) else (k,))) | {"cells": len(d), "houses_ns": int(d.ns_all_n.sum()), "notched": d.notched.median()}
        for n in ("ns_all", "ns_side", "ew_side", "sun"):
            r |= {n: g.ratio[n], n + "_lo": g.lo[n], n + "_hi": g.hi[n], n + "_median": g["median"][n]}
        rows.append(r | pull(d))
    return pd.DataFrame(rows)


def short(v):
    """有効数字4桁。丸めたために1倍ちょうどになる値は、1倍より上か下かが分かるように丸めない"""
    s = f"{v:.4g}"
    return str(float(v)) if float(s) == 1 != v else s


def write(d, *path):
    p = ROOT.joinpath("results", *path)
    p.parent.mkdir(parents=True, exist_ok=True)
    d.replace([np.inf, -np.inf], np.nan).to_csv(p, index=False, float_format=short if len(d) > 1000 else "%.7g")
    print(p.relative_to(ROOT), len(d), f"{p.stat().st_size / 1e6:.2f}MB")


def counts(c):
    return c[["cell_y", "cell_x"]].assign(pilot=in_pilot(c)).join(c[C])


# 取り忘れや版の違いがあれば、公開表を1つも書き換えないうちに止める
THRESHOLDS = {k: pd.read_csv(src / f"{'_'.join(k)}_thresholds.csv") for k in (("japan", "gsi"), ("world", "overture"))}
for k, t in THRESHOLDS.items():
    v = set(t.version) | set(pd.read_csv(src / f"{'_'.join(k)}_group.csv").version)
    if len(v) > 1:
        sys.exit(f"{'_'.join(k)}_thresholds.csv: 条件を変えた数え直しと集計で地図の版が違う {v}。thresholds も動かし直す")

# 読者が最初に試す香川県の正解。400棟に満たない区画も残す
for source in ("gsi", "overture"):
    write(counts(pd.read_csv(src / f"kagawa_{source}_cells.csv")), source, "kagawa_counts.csv")
    write(pd.read_csv(src / f"kagawa_{source}_group.csv"), source, "kagawa_group.csv")

for region, source in (("japan", "gsi"), ("world", "overture")):
    c = pd.read_csv(src / f"{region}_{source}_cells.csv", low_memory=False)
    c = c[c.enough].copy()
    c["lat"], c["lon"] = c.lat.round(3), c.lon.round(3)
    k = c[KEEP].copy()
    k[["lat", "lon"]] = k[["lat", "lon"]].astype(str)
    write(k, source, f"{region}_cells.csv")
    write(counts(c), source, f"{region}_counts.csv")
    write(pd.read_csv(src / f"{region}_{source}_group.csv"), source, f"{region}_group.csv")
    c["place"] = np.where(c.country == "JPN", "日本", "ほか")
    write(table(c, ["lat_band", "place"]), source, f"{region}_latitude.csv")
    if region == "world":
        write(table(c, ["country", "country_ja"]).sort_values("cells", ascending=False), source, "world_countries.csv")
    for t in ("confirm", "capitals", "bases", "bases_each", "foreign", "borders", "borders_summary", "borders_counts", "borders_run"):
        f = src / f"{region}_{source}_{t}.csv"
        if f.exists():
            # 国の符号の NA(ナミビア)を空欄と読み違えない
            write(pd.read_csv(f, keep_default_na=False, na_values=[""]), "overture" if t.startswith("bases") else source, f"{region}_{t}.csv")
    write(THRESHOLDS[region, source].drop(columns="version"), source, "japan_thresholds_counts.csv")
    f = src / f"{region}_{source}_north.csv"
    if f.exists():
        n = pd.read_csv(f)
        v = set(n.version) | set(pd.read_csv(src / f"{region}_{source}_group.csv").version)
        if len(v) > 1:
            sys.exit(f"{f.name}: 北当てと集計で地図の版が違う {v}。追加検証(extra=yes)も動かし直す")
        if region == "world":
            by = n[n.n == 300].groupby(["country", "country_ja"])
            by = by.agg(cells=("south", "size"), south_median=("south", "median"), sunny_median=("sunny", "median")).reset_index()
            write(by.sort_values("cells", ascending=False, kind="stable"), source, "world_north_countries.csv")
        n["place"] = np.where(n.country == "JPN", "日本", np.where(n.cell_y >= 0, "海外の北半球", "海外の南半球"))
        # 日本とほぼ同じ緯度の海外。「海外の北半球」の一部なので、行を写して足す
        n = pd.concat([n, n[(n.country != "JPN") & n.lat_band.isin(["N30", "N35", "N40"])].assign(place="海外の北緯30〜45度")])
        q = lambda p: lambda s: s.quantile(p)
        write(n.groupby(["place", "n"]).agg(cells=("south", "size"), short=("south", lambda s: s.isna().sum()), south_median=("south", "median"), south_q25=("south", q(.25)), south_q75=("south", q(.75)),
                                            south_over90=("south", lambda s: (s >= .9).sum()), sunny_median=("sunny", "median"), sunny_over90=("sunny", lambda s: (s >= .9).sum())).reset_index(), source, f"{region}_north.csv")
